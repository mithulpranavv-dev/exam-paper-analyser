import json
import random
import re

from app import llm, notes, store

SCHEMA = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "correct": {"type": "string"},
        "wrong": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
        "why": {"type": "string"},
    },
    "required": ["question", "correct", "wrong", "why"],
}


def _path(slug):
    return store.subject_dir(slug) / "mcq.json"


def load(slug):
    path = _path(slug)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _save(slug, bank):
    _path(slug).write_text(json.dumps(bank), encoding="utf-8")


def validate(raw):
    try:
        data = json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", raw).strip())
        question = data["question"].strip()
        options = [data["correct"].strip(), *[w.strip() for w in data["wrong"]]]
        why = data["why"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    options = [re.sub(r"^\(?[A-Da-d][).:]\s+", "", o) for o in options]
    if len(question) < 8 or len(options) != 4 or not all(options) or len({o.lower() for o in options}) != 4:
        return None
    if any(o.lower() in ("all of the above", "none of the above") for o in options):
        return None
    return {"question": question, "options": options, "why": why}


def present(item):
    order = list(range(4))
    random.shuffle(order)
    return {
        "id": item["id"], "topic_id": item["topic_id"], "question": item["question"], "why": item["why"],
        "options": [item["options"][i] for i in order], "answer": order.index(0), "from_notes": item["from_notes"],
    }


def next_question(slug, topic, seen):
    stored = [q for q in load(slug) if q["topic_id"] == topic["id"] and not q.get("hidden")]
    fresh = [q for q in stored if q["id"] not in seen]
    if fresh:
        return present(random.choice(fresh))
    past = [q["text"] for q in store.load(slug)["questions"] if q.get("topic") == topic["id"]][:5]
    found = notes.search(slug, " ".join([topic["name"], *past]), limit=2)
    context = "\n\n".join(c["text"] for c in found) or "No notes cover this topic."
    avoid = [q["question"] for q in load(slug) if q["topic_id"] == topic["id"]][-8:]
    system = "You write one multiple choice question for university revision. Exactly one option is correct. The three wrong options are plausible but clearly wrong. Give a one sentence reason."
    user = f"Topic: {topic['name']}\nPast exam questions: {past}\nNotes:\n{context}\nDo not repeat these: {avoid}"
    for _ in range(3):
        reply, _name = llm.chat(system, user, SCHEMA)
        item = validate(reply)
        if item and item["question"] not in avoid:
            with store.LOCK:
                bank = load(slug)
                item.update(id=max((q["id"] for q in bank), default=0) + 1, topic_id=topic["id"], from_notes=bool(found))
                _save(slug, bank + [item])
            return present(item)
    raise llm.ModelUnavailable("The model could not write a good question for this topic. Try again.")


def report(slug, item_id):
    with store.LOCK:
        bank = load(slug)
        item = next((q for q in bank if q["id"] == item_id), None)
        if item is None:
            raise KeyError("No such question")
        item["hidden"] = True
        _save(slug, bank)
