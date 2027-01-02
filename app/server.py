import datetime
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import answers, azure, backup, feedback, hosting, ingest, llm, mcq, mock, notes, store
from app.insights import repeated
from app.plan import quiz, study_plan
from app.rank import backtest_year, ranking

STATIC = Path(__file__).parent / "static"
CARD = Path(__file__).parent.parent / "docs"
MAX_UPLOAD = 25 * 1024 * 1024


@asynccontextmanager
async def lifespan(_):
    if hosting.public():
        hosting.prepare()
    yield


app = FastAPI(title="Exam Paper Analyser", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/card", StaticFiles(directory=CARD, html=True), name="card")


def shared():
    return os.environ.get("EXAM_SHARE") == "1"


def limit_reached(request, folder, token, client):
    path = request.url.path
    if request.method in ("GET", "HEAD", "DELETE"):
        return None
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        return 411, "Upload size is missing"
    if int(length) > hosting.MAX_REQUEST:
        return 413, "That upload is too large. Send fewer files at once."
    if path == "/api/feedback":
        return None if hosting.allow(f"feedback:{client}", 20) else (429, "Too much feedback. Try later.")
    if path.endswith(("/upload", "/read")) and not hosting.allow(f"upload:{token}", 60):
        return 429, "Too many uploads. Try again in an hour."
    if not hosting.allow(f"write:{token}", 1200):
        return 429, "Too many requests. Slow down and try again."
    if hosting.used(folder) > hosting.MAX_SPACE_BYTES:
        return 413, "Your space is full. Delete a subject first."
    return None


def full(slug):
    if hosting.public() and not store.subject_dir(slug).is_dir() and sum(not s["synthetic"] for s in store.list_subjects()) >= hosting.MAX_SUBJECTS:
        raise HTTPException(400, f"You can keep {hosting.MAX_SUBJECTS} subjects here. Delete one first.")


def no_notes():
    if not hosting.public():
        return
    if not azure.available():
        raise HTTPException(404, "Notes and AI answers are not available on this website")
    azure.require_user()


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        path = request.url.path
        open_to_classmates = request.method == "POST" and (path == "/api/feedback" or path.endswith(("/plan", "/quiz", "/answer", "/mcq", "/report", "/mock", "/ask")))
        if shared() and not open_to_classmates:
            return JSONResponse({"detail": "Read-only in share mode"}, status_code=403)
    token = None
    path = request.url.path
    if hosting.public() and path.startswith("/api/") and path != "/api/health":
        client = request.client.host if request.client else "unknown"
        token = hosting.open_space(request.cookies.get(hosting.COOKIE), client)
        if token is None:
            return JSONResponse({"detail": "The site is busy. Try again in an hour."}, status_code=503)
        folder = hosting.spaces() / token
        refusal = limit_reached(request, folder, token, client)
        if refusal:
            return JSONResponse({"detail": refusal[1]}, status_code=refusal[0])
        hosting.SPACE.set(folder)
        azure.USER.set(azure.user_from(request.headers))
        azure.ADULT.set(request.cookies.get("adult") == "1")
    response = await call_next(request)
    if token:
        response.set_cookie(hosting.COOKIE, token, max_age=hosting.TTL, httponly=True, samesite="lax", secure=request.url.scheme == "https")
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
    return response


@app.exception_handler(ValueError)
async def bad_value(request, error):
    return JSONResponse({"detail": str(error)}, status_code=400)


@app.exception_handler(KeyError)
async def missing(request, error):
    return JSONResponse({"detail": str(error.args[0])}, status_code=404)


def max_file():
    return hosting.MAX_FILE if hosting.public() else MAX_UPLOAD


def existing(slug):
    if not store.subject_dir(slug).is_dir():
        raise HTTPException(404, "No such subject")
    return slug


class NewSubject(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class Syllabus(BaseModel):
    text: str = Field(max_length=20000)


class ExamDate(BaseModel):
    date: datetime.date | None = None


class Edit(BaseModel):
    text: str | None = Field(None, min_length=3, max_length=2000)
    marks: int | None = Field(None, ge=1, le=20)
    year: int | None = Field(None, ge=1990, le=2100)
    topic: str | None = None


class NewQuestion(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    year: int = Field(ge=1990, le=2100)
    marks: int | None = Field(None, ge=1, le=20)
    topic: str | None = None


class PlanRequest(BaseModel):
    days: int = Field(ge=1, le=180)
    shaky: list[str] = Field(default_factory=list, max_length=500)
    done: list[str] = Field(default_factory=list, max_length=500)


class AnswerRequest(BaseModel):
    style: Literal["auto", "short", "long"] = "auto"
    again: bool = False


class OwnAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=8000)
    style: Literal["short", "long"]


class Doubt(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class McqRequest(BaseModel):
    topic: str = Field(max_length=20)
    seen: list[int] = Field(default_factory=list, max_length=500)


class QuizRequest(BaseModel):
    size: int = Field(8, ge=1, le=20)
    shaky: list[str] = Field(default_factory=list, max_length=500)


class Feedback(BaseModel):
    rating: int = Field(ge=1, le=5)
    useful: Literal["yes", "partly", "no"]
    comment: str = Field("", max_length=500)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/subjects")
def subjects():
    return {
        "subjects": store.list_subjects(), "share": shared(), "public": hosting.public(),
        "ai": not hosting.public() or azure.available(), "signed": azure.USER.get() is not None,
        "provider": azure.provider(),
    }


@app.post("/api/subjects")
def new_subject(body: NewSubject):
    slug = store.slugify(body.name)
    folder = store.subject_dir(slug)
    if folder.exists():
        raise HTTPException(400, "That subject already exists")
    full(slug)
    (folder / "papers").mkdir(parents=True)
    return {"slug": slug}


@app.delete("/api/subjects/{slug}")
def remove_subject(slug: str):
    existing(slug)
    with store.LOCK:
        shutil.rmtree(store.subject_dir(slug))
    return {"ok": True}


@app.delete("/api/subjects/{slug}/years/{year}")
def remove_year(slug: str, year: int):
    existing(slug)
    store.delete_year(slug, year)
    return {"ok": True}


@app.get("/api/subjects/{slug}")
def subject(slug: str):
    existing(slug)
    view = store.public_view(slug)
    result = ranking(view["topics"], view["questions"]) if view["topics"] else None
    view["ranking"] = result
    view["repeats"] = repeated(view["questions"])
    return view


@app.get("/api/subjects/{slug}/backtest/{year}")
def hidden_year(slug: str, year: int):
    existing(slug)
    view = store.public_view(slug)
    result = backtest_year(view["topics"], view["questions"], year) if view["topics"] else None
    if result is None:
        raise HTTPException(400, "Need at least 2 earlier years to test this year")
    return result


@app.post("/api/subjects/{slug}/upload")
def upload(slug: str, files: list[UploadFile] = File(...), kind: str = Form(...), year: int | None = Form(None)):
    slug = store.slugify(slug)
    if kind not in ("syllabus", "paper"):
        raise HTTPException(400, "Unknown upload kind")
    if kind == "paper" and not (year and 1990 <= year <= 2100):
        raise HTTPException(400, "Give the year of the paper")
    if len(files) > 12:
        raise HTTPException(400, "Upload at most 12 files at once")
    folder = store.subject_dir(slug)
    target = folder / "papers" if kind == "paper" else folder
    prepared = []
    for item in files:
        suffix = Path(item.filename or "").suffix.lower()
        if suffix not in ingest.ALLOWED_TYPES:
            raise HTTPException(400, "Use PDF, photo or text files")
        data = item.file.read(max_file() + 1)
        if len(data) > max_file():
            raise HTTPException(413, f"Each file must be under {max_file() // (1024 * 1024)} MB")
        prepared.append((suffix, data))
    full(slug)
    target.mkdir(parents=True, exist_ok=True)
    stem = str(year) if kind == "paper" else "syllabus"
    for old in list(target.glob(f"{stem}.*")) + list(target.glob(f"{stem}_*")):
        old.unlink()
    for index, (suffix, data) in enumerate(prepared, 1):
        name = f"{stem}{suffix}" if len(prepared) == 1 else f"{stem}_{index:02d}{suffix}"
        (target / name).write_bytes(data)
    with store.LOCK:
        state = store.load(slug)
        if kind == "syllabus":
            state["units"] = []
            for question in state["questions"]:
                question["topic_fixed"] = False
        else:
            state["questions"] = [q for q in state["questions"] if q.get("file") != stem]
            state["files"].pop(stem, None)
        store.save(slug, state)
    store.read_folder(slug)
    return {"slug": slug}


@app.post("/api/subjects/{slug}/read")
def read(slug: str, force: bool = False):
    existing(slug)
    store.read_folder(slug, force and not hosting.public())
    return {"ok": True}


@app.put("/api/subjects/{slug}/syllabus")
def syllabus(slug: str, body: Syllabus):
    existing(slug)
    store.set_syllabus(slug, body.text)
    return {"ok": True}


@app.put("/api/subjects/{slug}/exam-date")
def exam_date(slug: str, body: ExamDate):
    existing(slug)
    store.set_exam_date(slug, body.date.isoformat() if body.date else None)
    return {"ok": True}


@app.post("/api/subjects/{slug}/questions")
def create(slug: str, body: NewQuestion):
    existing(slug)
    store.add_question(slug, body.model_dump())
    return {"ok": True}


@app.patch("/api/subjects/{slug}/questions/{question_id}")
def change(slug: str, question_id: int, body: Edit):
    existing(slug)
    store.edit_question(slug, question_id, body.model_dump())
    return {"ok": True}


@app.delete("/api/subjects/{slug}/questions/{question_id}")
def remove(slug: str, question_id: int):
    existing(slug)
    store.delete_question(slug, question_id)
    return {"ok": True}


def ranked_topics(slug):
    view = store.public_view(existing(slug))
    if not view["topics"]:
        raise HTTPException(400, "Add the syllabus first")
    return ranking(view["topics"], view["questions"])["topics"]


@app.post("/api/subjects/{slug}/plan")
def plan(slug: str, body: PlanRequest):
    return {"days": study_plan(ranked_topics(slug), body.days, body.shaky, body.done)}


@app.post("/api/subjects/{slug}/quiz")
def make_quiz(slug: str, body: QuizRequest):
    return {"questions": quiz(ranked_topics(slug), body.size, body.shaky)}


@app.exception_handler(llm.ModelUnavailable)
async def no_model(request, error):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(azure.SignInNeeded)
async def sign_in(request, error):
    return JSONResponse({"detail": str(error)}, status_code=401)


@app.exception_handler(azure.LimitReached)
async def over_limit(request, error):
    return JSONResponse({"detail": str(error)}, status_code=429)


@app.get("/api/model")
def model_status():
    try:
        return {"ready": True, "model": llm.model()}
    except llm.ModelUnavailable as error:
        return {"ready": False, "message": str(error)}


@app.post("/api/subjects/{slug}/questions/{question_id}/answer")
def get_answer(slug: str, question_id: int, body: AnswerRequest):
    existing(slug)
    return answers.answer(slug, question_id, body.style, body.again and not shared())


@app.put("/api/subjects/{slug}/questions/{question_id}/answer")
def save_answer(slug: str, question_id: int, body: OwnAnswer):
    existing(slug)
    return answers.save_own(slug, question_id, body.style, body.answer)


@app.get("/api/subjects/{slug}/answers")
def saved_answers(slug: str):
    existing(slug)
    return answers.saved(slug)


@app.post("/api/subjects/{slug}/ask")
def ask_notes(slug: str, body: Doubt):
    no_notes()
    existing(slug)
    return answers.ask(slug, body.question)


@app.post("/api/subjects/{slug}/mock")
def mock_paper(slug: str):
    return mock.paper(ranked_topics(slug))


@app.post("/api/subjects/{slug}/mcq")
def next_mcq(slug: str, body: McqRequest):
    topic = next((t for t in ranked_topics(slug) if t["id"] == body.topic), None)
    if topic is None:
        raise HTTPException(404, "No such topic")
    return mcq.next_question(slug, topic, set(body.seen))


@app.post("/api/subjects/{slug}/mcq/{item_id}/report")
def report_mcq(slug: str, item_id: int):
    existing(slug)
    mcq.report(slug, item_id)
    return {"ok": True}


@app.get("/api/subjects/{slug}/notes")
def list_notes(slug: str):
    existing(slug)
    return {"files": sorted({c["file"] for c in notes.load(slug)})}


@app.post("/api/subjects/{slug}/notes")
def add_notes(slug: str, files: list[UploadFile] = File(...)):
    no_notes()
    existing(slug)
    if len(files) > 12:
        raise HTTPException(400, "Upload at most 12 files at once")
    prepared = []
    for item in files:
        name = Path(item.filename or "")
        suffix = name.suffix.lower()
        if suffix not in ingest.ALLOWED_TYPES:
            raise HTTPException(400, "Use PDF, photo or text files")
        data = item.file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Each file must be under 25 MB")
        prepared.append((store.slugify(name.stem) + suffix, data))
    target = notes.folder(slug)
    target.mkdir(parents=True, exist_ok=True)
    for name, data in prepared:
        (target / name).write_bytes(data)
    _, problems = notes.index(slug)
    return {"files": sorted({c["file"] for c in notes.load(slug)}), "problems": problems}


@app.delete("/api/subjects/{slug}/notes")
def remove_notes(slug: str):
    existing(slug)
    shutil.rmtree(notes.folder(slug), ignore_errors=True)
    notes.index(slug)
    answers.forget_unchecked(slug)
    return {"ok": True}


@app.get("/api/subjects/{slug}/notes/page/{chunk_id}")
def note_page(slug: str, chunk_id: int):
    existing(slug)
    return Response(notes.page_image(slug, chunk_id), media_type="image/png")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/subjects/{slug}/backup")
def take_backup(slug: str):
    existing(slug)
    return backup.export(slug)


@app.post("/api/restore")
def put_back(body: backup.Subject):
    return {"restored": backup.restore(body)}


@app.delete("/api/workspace")
def forget_me():
    if not hosting.public():
        raise HTTPException(404, "Not available")
    shutil.rmtree(store.data_dir(), ignore_errors=True)
    return {"ok": True}


@app.post("/api/feedback")
def give_feedback(body: Feedback):
    feedback.add(body.rating, body.useful, body.comment)
    return {"ok": True}
