import json
import re
import threading
from datetime import date
from pathlib import Path

from app import hosting

LOCK = threading.Lock()

MAX_ENTRIES = 2000


def scrub(text):
    text = re.sub(r"\S+@\S+", "[removed]", text)
    text = re.sub(r"\+?\d[\d\s-]{7,}\d", "[removed]", text)
    return text.strip()[:500]


def path():
    return hosting.root().parent / "feedback.jsonl"


def entries():
    if not path().exists():
        return []
    return [json.loads(line) for line in path().read_text(encoding="utf-8").splitlines() if line.strip()]


def add(rating, useful, comment):
    with LOCK:
        if len(entries()) >= MAX_ENTRIES:
            raise ValueError("Feedback box is full")
        record = {"date": date.today().isoformat(), "rating": rating, "useful": useful, "comment": scrub(comment)}
        path().parent.mkdir(parents=True, exist_ok=True)
        with path().open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        if hosting.public():
            print("FEEDBACK", json.dumps(record), flush=True)
