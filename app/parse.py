import re

ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
UNIT_RE = re.compile(r"^\s*(?:unit|module)\s*[-–—:.]?\s*(\d{1,2}|[ivl|!]{1,4})(?![A-Za-z0-9])\s*[-–—:.)]?\s*(.*)$", re.I)
PART_RE = re.compile(r"^\s*(?:part|section)\s*[-–—]?\s*[a-e]\b", re.I)
EACH_RE = re.compile(r"(\d{1,2})\s*[x×*]\s*(\d{1,2})\s*=\s*\d{1,3}")
NUMBER_RE = re.compile(r"^\s*(?:q(?:uestion)?\s*\.?\s*)?(\d{1,2})\s*(?:[.)](?!\d)|:)\s*(.*)$", re.I)
SUB_RE = re.compile(r"^\s*(?:\(\s*([a-d]|ii|i)\s*\)|([a-d])\))\s*(.*)$", re.I)
MARK_PATTERNS = [
    re.compile(r"[\[({]\s*(\d{1,2})\s*(?:marks?|m)?\s*[\])}]\s*\.?\s*$", re.I),
    re.compile(r"[-–—:]?\s*\b(\d{1,2})\s*marks?\b\s*\.?\s*$", re.I),
]
SKIP_RE = re.compile(
    r"^\s*(answer (all|any)|time\s*:|max(imum)?\.?\s*marks|reg(ister)?\.?\s*no|page\s+\d|\*+|-{3,}|end of|synthetic sample|semester|b\.?\s?tech|course code|subject code)",
    re.I,
)
OR_RE = re.compile(r"^\s*[\[(]?\s*or\s*[\])]?\s*$", re.I)


def roman_value(token):
    token = token.lower()
    if token.isdigit():
        return int(token)
    return ROMAN.get(re.sub(r"[l|!]", "i", token))


def take_marks(text):
    for pattern in MARK_PATTERNS:
        match = pattern.search(text)
        if match and 1 <= int(match.group(1)) <= 20:
            return text[: match.start()].rstrip(" -–—:"), int(match.group(1))
    return text, None


def parse_questions(lines, year):
    questions = []
    current = None
    unit = None
    default_marks = None
    stem = ""
    stem_number = None

    def close():
        nonlocal current
        if current:
            text = " ".join(current.pop("parts")).strip()
            if len(re.findall(r"[A-Za-z]{2,}", text)) >= 2:
                current["text"] = text
                questions.append(current)
        current = None

    def start(number, text, line):
        nonlocal current
        close()
        text, marks = take_marks(text)
        current = {
            "year": year,
            "number": number,
            "parts": [text] if text else [],
            "marks": marks if marks is not None else default_marks,
            "marks_from": "question" if marks is not None else ("section" if default_marks else None),
            "unit": unit,
            "unit_from": "heading" if unit else None,
            "conf": line["conf"],
            "source": line["source"],
            "page": line["page"],
        }

    for line in lines:
        text = line["text"]
        unit_match = UNIT_RE.match(text)
        if unit_match and roman_value(unit_match.group(1)):
            close()
            unit = roman_value(unit_match.group(1))
            continue
        each = EACH_RE.search(text)
        if PART_RE.match(text) or (each and not NUMBER_RE.match(text)):
            close()
            default_marks = None
            if each:
                default_marks = int(each.group(2))
            else:
                _, marks = take_marks(text)
                default_marks = marks
            continue
        if OR_RE.match(text):
            close()
            continue
        if SKIP_RE.match(text):
            close()
            continue
        number_match = NUMBER_RE.match(text)
        if number_match:
            number = number_match.group(1)
            body = number_match.group(2)
            sub = SUB_RE.match(body)
            stem_number = number
            if sub:
                stem = ""
                start(number + (sub.group(1) or sub.group(2)).lower(), sub.group(3), line)
            else:
                stem = body
                start(number, body, line)
            continue
        sub_match = SUB_RE.match(text)
        if sub_match and stem_number:
            label = (sub_match.group(1) or sub_match.group(2)).lower()
            if current and current["number"] == stem_number and len(" ".join(current["parts"]).split()) < 5:
                current = None
            start(stem_number + label, sub_match.group(3), line)
            continue
        if current:
            body, marks = take_marks(text)
            if marks is not None:
                current["marks"] = marks
                current["marks_from"] = "question"
            if body:
                current["parts"].append(body)
            current["conf"] = min(current["conf"], line["conf"])
    close()
    return questions


def parse_syllabus(lines):
    units = []
    current = None
    buffer = []

    def flush():
        if current is None:
            return
        joined = " ".join(buffer)
        joined = re.sub(r"\b\d{1,2}\s*(hours|hrs|periods)\b", " ", joined, flags=re.I)
        pieces = re.split(r";|•|·|\s[-–—]\s|–|—|\.(?=\s+[A-Z])|,(?![^()]*\))", joined)
        seen = set()
        for piece in pieces:
            topic = piece.strip(" .:-,")
            if len(topic) >= 3 and re.search(r"[A-Za-z]{2}", topic) and topic.lower() not in seen:
                seen.add(topic.lower())
                current["topics"].append(topic)
        buffer.clear()

    for line in lines:
        text = line["text"]
        match = UNIT_RE.match(text)
        if match and roman_value(match.group(1)):
            flush()
            title = re.sub(r"\(?\b\d{1,2}\s*(hours|hrs|periods)\b\)?", "", match.group(2), flags=re.I).strip(" .:-")
            number = roman_value(match.group(1))
            current = {"unit": number, "title": title or f"Unit {number}", "topics": []}
            units.append(current)
            continue
        if current is not None:
            if re.match(r"^\s*(text\s*books?|references?|course outcomes?|total\b)", text, re.I):
                flush()
                current = None
                continue
            if buffer and buffer[-1].endswith("-"):
                buffer[-1] = buffer[-1][:-1] + text
            else:
                buffer.append(text)
    flush()
    return [u for u in units if u["topics"]]


def topics_from_units(units):
    topics = []
    for unit in units:
        for index, name in enumerate(unit["topics"], 1):
            topics.append({"id": f"u{unit['unit']}t{index}", "unit": unit["unit"], "unit_title": unit["title"], "name": name})
    return topics


def syllabus_text(units):
    return "\n".join(f"Unit {u['unit']}: {u['title']}\n" + "; ".join(u["topics"]) for u in units)
