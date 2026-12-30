from typing import Literal

from pydantic import BaseModel, Field

from app import answers, hosting, store


class Unit(BaseModel):
    unit: int = Field(ge=0, le=50)
    title: str = Field(max_length=200)
    topics: list[str] = Field(max_length=hosting.MAX_TOPICS)


class Question(BaseModel):
    id: int = Field(ge=0, le=1_000_000)
    year: int = Field(ge=1990, le=2100)
    number: str | int | None = None
    text: str = Field(min_length=1, max_length=2000)
    marks: int | None = Field(None, ge=0, le=100)
    unit: int | None = None
    unit_from: str | None = Field(None, max_length=20)
    conf: float = 100.0
    source: str | None = Field(None, max_length=20)
    page: int | None = None
    file: str | None = Field(None, max_length=20)
    reviewed: bool = False
    topic_fixed: bool = False
    topic: str | None = Field(None, max_length=20)
    score: float | None = None
    weak_match: bool = False


class Answer(BaseModel):
    answer: str = Field(min_length=1, max_length=8000)
    style: Literal["short", "long"]


class Subject(BaseModel):
    slug: str = Field(min_length=1, max_length=60)
    units: list[Unit] = Field(max_length=20)
    questions: list[Question] = Field(max_length=hosting.MAX_QUESTIONS)
    exam_date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    answers: dict[str, Answer] = Field(default_factory=dict, max_length=hosting.MAX_QUESTIONS)


def export(slug):
    state = store.load(slug)
    cache = answers._cache(slug)
    return {
        "slug": slug, "units": state["units"], "questions": state["questions"], "exam_date": state.get("exam_date"),
        "answers": {k: {"answer": v["answer"], "style": v["style"]} for k, v in cache.items() if v.get("checked")},
    }


def restore(subject):
    slug = store.slugify(subject.slug)
    with store.LOCK:
        folder = store.subject_dir(slug)
        current = store.load(slug)
        if current["units"] or current["questions"]:
            return False
        if not folder.exists() and sum(not s["synthetic"] for s in store.list_subjects()) >= hosting.MAX_SUBJECTS:
            return False
        if sum(len(u.topics) for u in subject.units) > hosting.MAX_TOPICS:
            raise ValueError("Too many topics")
        (folder / "papers").mkdir(parents=True, exist_ok=True)
        questions = [q.model_dump() for q in subject.questions]
        state = {
            "units": [u.model_dump() for u in subject.units], "questions": questions, "files": {}, "problems": [],
            "next_id": max((q["id"] for q in questions), default=0) + 1, "exam_date": subject.exam_date,
        }
        store.save(slug, state)
        cache = {
            k: {**v.model_dump(), "kinds": [], "flow": [], "checks": [], "model": "written by you", "from_notes": False, "pages": [], "checked": True}
            for k, v in subject.answers.items()
        }
        if cache:
            answers._write(slug, cache)
    return True
