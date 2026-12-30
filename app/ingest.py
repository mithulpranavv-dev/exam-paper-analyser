import io
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageOps

from app import hosting

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".heic", ".webp", ".tif", ".tiff"}
ALLOWED_TYPES = IMAGE_TYPES | {".pdf", ".txt"}
MAX_PAGES = 40
Image.MAX_IMAGE_PIXELS = 120_000_000


def _line(text, confidence, page, source):
    return {"text": " ".join(text.split()), "conf": confidence, "page": page, "source": source}


def _prepare(image):
    image = ImageOps.exif_transpose(image).convert("L")
    image = ImageOps.autocontrast(image, cutoff=1)
    longest = max(image.size)
    target = min(max(longest, 2200), 3500)
    if longest != target:
        scale = target / longest
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)
    return image


def ocr_image(image, page=1):
    data = pytesseract.image_to_data(_prepare(image), config="--psm 4", output_type=pytesseract.Output.DICT, timeout=300)
    groups = {}
    for i, word in enumerate(data["text"]):
        if not word.strip() or float(data["conf"][i]) < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        groups.setdefault(key, []).append((word, float(data["conf"][i])))
    lines = []
    for words in groups.values():
        text = " ".join(w for w, _ in words)
        confidence = sum(c for _, c in words) / len(words)
        lines.append(_line(text, round(confidence, 1), page, "ocr"))
    return lines


def _shrink_early(image):
    jpeg = image.format in ("JPEG", "MPO")
    if image.width * image.height > (hosting.MAX_JPEG_PIXELS if jpeg else hosting.MAX_PIXELS):
        raise ValueError("Photo is too large")
    longest = max(image.size)
    if jpeg and longest > 3500:
        image.draft("L", (image.width * 3500 // longest, image.height * 3500 // longest))


def read_pdf(path):
    document = pdfium.PdfDocument(str(path))
    lines = []
    try:
        for index in range(min(len(document), hosting.MAX_PAGES if hosting.public() else MAX_PAGES)):
            page = document[index]
            text = page.get_textpage().get_text_range()
            if len(text.strip()) >= 40:
                lines += [_line(t, 100.0, index + 1, "text") for t in text.splitlines() if t.strip()]
            else:
                image = page.render(scale=min(300 / 72, 3500 / max(page.get_size()))).to_pil()
                lines += ocr_image(image, index + 1)
    finally:
        document.close()
    return lines


def read_file(path):
    if not hosting.public():
        return _read(path)
    with hosting.OCR:
        return _read(path)[: hosting.MAX_LINES]


def _read(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(path)
    if suffix in IMAGE_TYPES:
        with Image.open(io.BytesIO(path.read_bytes())) as image:
            if hosting.public():
                _shrink_early(image)
            return ocr_image(image)
    if suffix == ".txt":
        text = path.read_text(encoding="utf-8", errors="replace")
        return [_line(t, 100.0, 1, "text") for t in text.splitlines() if t.strip()]
    raise ValueError(f"Unsupported file type: {suffix}")
