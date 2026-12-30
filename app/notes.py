import io
import json

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app import ingest, store
from app.match import words

CHUNK = 1500
RELEVANT = 0.08


def folder(slug):
    return store.subject_dir(slug) / "notes"


def load(slug):
    path = store.subject_dir(slug) / "notes.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def index(slug):
    chunks = []
    problems = []
    source = folder(slug)
    for path in sorted(source.glob("*")) if source.exists() else []:
        try:
            pages = {}
            for line in ingest.read_file(path):
                pages.setdefault(line["page"], []).append(line["text"])
        except Exception:
            problems.append(path.name)
            continue
        for page, lines in pages.items():
            text = "\n".join(lines)
            for start in range(0, len(text), CHUNK):
                chunks.append({"file": path.name, "page": page, "text": text[start : start + CHUNK]})
    (store.subject_dir(slug) / "notes.json").write_text(json.dumps(chunks), encoding="utf-8")
    return chunks, problems


def search(slug, query, limit=3):
    chunks = load(slug)
    if not chunks:
        return []
    try:
        vectoriser = TfidfVectorizer(analyzer=words)
        matrix = vectoriser.fit_transform([c["text"] for c in chunks])
    except ValueError:
        return []
    scores = cosine_similarity(vectoriser.transform([query]), matrix)[0]
    order = sorted(range(len(chunks)), key=lambda i: -scores[i])[:limit]
    return [{**chunks[i], "id": i} for i in order if scores[i] >= RELEVANT]


def page_image(slug, chunk_id):
    chunks = load(slug)
    if not 0 <= chunk_id < len(chunks):
        raise KeyError("No such page")
    chunk = chunks[chunk_id]
    path = folder(slug) / chunk["file"]
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        document = pdfium.PdfDocument(str(path))
        try:
            image = document[chunk["page"] - 1].render(scale=1.6).to_pil()
        finally:
            document.close()
    elif suffix in ingest.IMAGE_TYPES:
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
        image.thumbnail((1400, 1800))
    else:
        raise KeyError("This note has no page picture")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
