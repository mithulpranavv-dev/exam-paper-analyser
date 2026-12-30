import hashlib
import json
import re
import threading
from pathlib import Path

from app import hosting, ingest
from app.match import TopicMatcher
from app.parse import parse_questions, parse_syllabus, syllabus_text, topics_from_units

class SpaceLock:
    def __init__(self):
        self.guard = threading.Lock()
        self.locks = {}

    def current(self):
        with self.guard:
            return self.locks.setdefault(str(data_dir()), threading.RLock())

    def __enter__(self):
        self.current().acquire()

    def __exit__(self, *error):
        self.current().release()


LOCK = SpaceLock()
YEAR_RE = re.compile(r"^((?:19|20)\d{2})(?:[ _-][A-Za-z0-9]+)*$")
LOW_CONFIDENCE = 75


def data_dir():
    return hosting.SPACE.get() or hosting.root()


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]
    if not slug:
        raise ValueError("Subject name needs letters or numbers")
    return slug


def subject_dir(slug):
    if slug != slugify(slug):
        raise ValueError("Bad subject name")
    return data_dir() / slug


def list_subjects():
    root = data_dir()
    if not root.exists():
        return []
    return [
        {"slug": p.name, "synthetic": (p / "SYNTHETIC").exists(), "exam_date": load(p.name).get("exam_date")}
        for p in sorted(root.iterdir())
        if p.is_dir() and p.name == re.sub(r"[^a-z0-9-]", "", p.name)
    ]


def load(slug):
    path = subject_dir(slug) / "state.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"units": [], "questions": [], "files": {}, "problems": [], "next_id": 1}


def save(slug, state):
    path = subject_dir(slug) / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=1), encoding="utf-8")
    temporary.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def flags(question):
    found = []
    text = question["text"]
    if question.get("reviewed"):
        return found
    if question.get("conf", 100) < LOW_CONFIDENCE:
        found.append("Hard to read scan")
    if not question.get("marks"):
        found.append("Marks missing")
    if not question.get("unit"):
        found.append("Unit missing")
    if not question.get("topic"):
        found.append("No topic matched")
    elif question.get("weak_match"):
        found.append("Topic match unsure")
    if len(text.split()) < 3 or len(re.findall(r"[^A-Za-z0-9\s.,;:()'\"?!/+=%&-]", text)) > 3:
        found.append("Text looks broken")
    return found


def assign(question, matcher, topics):
    heading = question["unit"] if question.get("unit_from") == "heading" else None
    topic, score, weak = matcher.match(question["text"], heading)
    question["topic"] = topic
    question["score"] = score
    question["weak_match"] = weak
    if heading is None:
        lookup = {t["id"]: t["unit"] for t in topics}
        question["unit"] = lookup.get(topic)
        question["unit_from"] = "topic" if topic else None


def rematch(state):
    topics = topics_from_units(state["units"])
    if not topics:
        for question in state["questions"]:
            question["topic"] = None
        return
    matcher = TopicMatcher(topics)
    for question in state["questions"]:
        if question.get("topic_fixed") and any(t["id"] == question["topic"] for t in topics):
            continue
        question["topic_fixed"] = False
        assign(question, matcher, topics)


def read_folder(slug, force=False):
    with LOCK:
        folder = subject_dir(slug)
        state = load(slug)
        if force:
            state = {**state, "questions": [], "files": {}, "units": []}
        state["problems"] = []
        syllabus = sorted(p for p in folder.glob("syllabus*") if p.suffix.lower() in ingest.ALLOWED_TYPES)
        if syllabus and not state["units"]:
            try:
                lines = [line for p in syllabus for line in ingest.read_file(p)]
                state["units"] = parse_syllabus(lines)
                if not state["units"]:
                    state["problems"].append("No units found in the syllabus. Type it in under Add papers.")
            except Exception as error:
                state["problems"].append(f"Could not read the syllabus: {type(error).__name__}")
        papers = folder / "papers"
        present = sorted(p for p in papers.glob("*") if p.suffix.lower() in ingest.ALLOWED_TYPES) if papers.exists() else []
        years = {}
        for path in present:
            match = YEAR_RE.match(path.stem)
            if match:
                years.setdefault(match.group(1), []).append(path)
            else:
                state["problems"].append(f"{path.name}: the file name must start with the year, like 2024.pdf")
        for year, paths in years.items():
            fingerprint = "-".join(digest(p) for p in paths)
            known = state["files"].get(year)
            if known and known["hash"] == fingerprint:
                continue
            try:
                lines = [line for p in paths for line in ingest.read_file(p)]
                found = parse_questions(lines, int(year))
                if hosting.public():
                    others = sum(q.get("file") != year for q in state["questions"])
                    found = found[: max(0, hosting.MAX_QUESTIONS - others)]
            except Exception as error:
                state["problems"].append(f"{', '.join(p.name for p in paths)}: could not be read ({type(error).__name__})")
                continue
            state["questions"] = [q for q in state["questions"] if q.get("file") != year]
            for question in found:
                question.update(id=state["next_id"], file=year, reviewed=False, topic_fixed=False)
                state["next_id"] += 1
                state["questions"].append(question)
            state["files"][year] = {"hash": fingerprint, "questions": len(found)}
        for name, info in state["files"].items():
            if info["questions"] == 0:
                state["problems"].append(f"{name}: no questions found. Try a clearer scan, or add them by hand.")
        if hosting.public() and sum(len(u["topics"]) for u in state["units"]) > hosting.MAX_TOPICS:
            state["units"] = []
            state["problems"].append(f"The syllabus has more than {hosting.MAX_TOPICS} topics. Shorten it and upload again.")
        rematch(state)
        save(slug, state)
        if hosting.public():
            for path in [*syllabus, *present]:
                path.unlink(missing_ok=True)
        return state


def public_view(slug):
    state = load(slug)
    topics = topics_from_units(state["units"])
    questions = [{**q, "flags": flags(q)} for q in state["questions"]]
    questions.sort(key=lambda q: (-q["year"], q["id"]))
    return {
        "slug": slug,
        "synthetic": (subject_dir(slug) / "SYNTHETIC").exists(),
        "syllabus_text": syllabus_text(state["units"]),
        "exam_date": state.get("exam_date"),
        "topics": topics,
        "years": sorted({q["year"] for q in questions}),
        "questions": questions,
        "problems": state["problems"],
    }


def set_syllabus(slug, text):
    with LOCK:
        state = load(slug)
        lines = [{"text": t.strip(), "conf": 100.0, "page": 1, "source": "text"} for t in text.splitlines() if t.strip()]
        units = parse_syllabus(lines)
        if hosting.public() and sum(len(u["topics"]) for u in units) > hosting.MAX_TOPICS:
            raise ValueError(f"Use at most {hosting.MAX_TOPICS} topics")
        if not units:
            raise ValueError("Start each unit with a line like 'Unit 1: Title', then list its topics")
        state["units"] = units
        for question in state["questions"]:
            question["topic_fixed"] = False
        rematch(state)
        save(slug, state)


def set_exam_date(slug, value):
    with LOCK:
        state = load(slug)
        state["exam_date"] = value
        save(slug, state)


def edit_question(slug, question_id, changes):
    with LOCK:
        state = load(slug)
        topics = topics_from_units(state["units"])
        question = next((q for q in state["questions"] if q["id"] == question_id), None)
        if question is None:
            raise KeyError("No such question")
        for field in ("text", "marks", "year"):
            if changes.get(field) is not None:
                question[field] = changes[field]
        chosen = changes.get("topic")
        if chosen:
            topic = next((t for t in topics if t["id"] == chosen), None)
            if topic is None:
                raise ValueError("No such topic")
            question.update(topic=chosen, unit=topic["unit"], unit_from="user", topic_fixed=True, weak_match=False)
        elif changes.get("text") is not None and topics:
            question["topic_fixed"] = False
            assign(question, TopicMatcher(topics), topics)
        question["reviewed"] = True
        save(slug, state)


def add_question(slug, data):
    with LOCK:
        state = load(slug)
        topics = topics_from_units(state["units"])
        topic = next((t for t in topics if t["id"] == data.get("topic")), None)
        question = {
            "id": state["next_id"], "year": data["year"], "number": "added", "text": data["text"],
            "marks": data.get("marks"), "unit": None, "unit_from": None, "conf": 100.0, "source": "typed",
            "page": 1, "file": None, "reviewed": True, "topic_fixed": False,
        }
        if topic:
            question.update(topic=topic["id"], unit=topic["unit"], unit_from="user", topic_fixed=True, weak_match=False, score=None)
        elif topics:
            assign(question, TopicMatcher(topics), topics)
        if hosting.public() and len(state["questions"]) >= hosting.MAX_QUESTIONS:
            raise ValueError("This subject has too many questions")
        state["next_id"] += 1
        state["questions"].append(question)
        save(slug, state)


def delete_question(slug, question_id):
    with LOCK:
        state = load(slug)
        remaining = [q for q in state["questions"] if q["id"] != question_id]
        if len(remaining) == len(state["questions"]):
            raise KeyError("No such question")
        state["questions"] = remaining
        save(slug, state)


def delete_year(slug, year):
    with LOCK:
        state = load(slug)
        remaining = [q for q in state["questions"] if q["year"] != year]
        stem = str(year)
        files = [p for p in (subject_dir(slug) / "papers").glob(f"{stem}*") if (m := YEAR_RE.match(p.stem)) and m.group(1) == stem]
        if len(remaining) == len(state["questions"]) and not files:
            raise KeyError("No paper for that year")
        for path in files:
            path.unlink()
        state["questions"] = remaining
        state["files"].pop(stem, None)
        state["problems"] = []
        save(slug, state)
