import contextvars
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

SPACE = contextvars.ContextVar("space", default=None)
COOKIE = "space"
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32}$")
TTL = 48 * 3600
EMPTY_TTL = 2 * 3600
MAX_SPACES = 300
MAX_SPACE_BYTES = 40 * 1024 * 1024
MAX_SUBJECTS = 6
MAX_FILE = 8 * 1024 * 1024
MAX_REQUEST = 30 * 1024 * 1024
MAX_PAGES = 15
MAX_PIXELS = 26_000_000
MAX_JPEG_PIXELS = 110_000_000
MAX_LINES = 3000
MAX_QUESTIONS = 600
MAX_TOPICS = 200
MAX_BUCKETS = 10_000
OCR = threading.BoundedSemaphore(1)
GUARD = threading.Lock()
hits = {}


def public():
    return os.environ.get("EXAM_PUBLIC") == "1"


def root():
    return Path(os.environ.get("EXAM_DATA", Path(__file__).resolve().parent.parent / "data" / "private"))


def spaces():
    return root() / "spaces"


def template():
    return root() / "template"


def allow(key, limit, window=3600):
    now = time.time()
    with GUARD:
        if len(hits) > MAX_BUCKETS:
            hits.clear()
        recent = [t for t in hits.get(key, []) if now - t < window]
        if len(recent) >= limit:
            hits[key] = recent
            return False
        hits[key] = recent + [now]
        return True


def empty(folder):
    return not any(p.is_dir() and not (p / "SYNTHETIC").exists() for p in folder.iterdir())


def cleanup(now=None):
    now = now or time.time()
    if not spaces().exists():
        return
    kept, unused = 0, []
    for folder in spaces().iterdir():
        try:
            age = now - folder.stat().st_mtime
            blank = empty(folder)
            if age > (EMPTY_TTL if blank else TTL):
                shutil.rmtree(folder, ignore_errors=True)
                continue
            kept += 1
            if blank:
                unused.append((-age, folder))
        except OSError:
            continue
    for _, folder in sorted(unused)[: max(0, kept - MAX_SPACES + 1)]:
        shutil.rmtree(folder, ignore_errors=True)


def open_space(token, client):
    known = bool(token and TOKEN_RE.match(token))
    if known and (spaces() / token).is_dir():
        os.utime(spaces() / token)
        return token
    if not allow(f"space:{client}", 60):
        return None
    cleanup()
    spaces().mkdir(parents=True, exist_ok=True)
    if sum(1 for _ in spaces().iterdir()) >= MAX_SPACES:
        return None
    token = token if known else secrets.token_urlsafe(24)
    if template().exists():
        shutil.copytree(template(), spaces() / token, dirs_exist_ok=True)
    else:
        (spaces() / token).mkdir(exist_ok=True)
    os.utime(spaces() / token)
    return token


def used(folder):
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def prepare():
    from app import sample, store

    if (template() / sample.SLUG / "state.json").exists():
        return
    token = SPACE.set(template())
    try:
        sample.create()
        store.read_folder(sample.SLUG, force=True)
        shutil.rmtree(store.subject_dir(sample.SLUG) / "papers", ignore_errors=True)
        (store.subject_dir(sample.SLUG) / "papers").mkdir()
    finally:
        SPACE.reset(token)
