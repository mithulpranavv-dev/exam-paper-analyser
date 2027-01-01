import ast
import hashlib
import json
import math
import operator
import re

from app import llm, notes, store

MATHS_RE = re.compile(r"\b(calculate|compute|solve|evaluate|derive|prove|integrate|differentiate the function|find the (value|number|average|probability|total|determinant|eigen))\b|\d+\s*[-+*/^=]\s*\d+", re.I)
DIAGRAM_RE = re.compile(r"\b(draw|diagram|sketch|flow ?chart|architecture|block diagram|schematic|graph of)\b", re.I)
OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod,
}
FUNCTIONS = {"sqrt": math.sqrt, "log": math.log, "log2": math.log2, "log10": math.log10, "exp": math.exp}
SYSTEM = (
    "You help a student revise for a university exam. Answer in plain English. "
    "Use the notes when they cover the question. Do not invent facts, page numbers or sources. "
    "If you are unsure, say so."
)


def kinds(text):
    found = []
    if MATHS_RE.search(text):
        found.append("maths")
    if DIAGRAM_RE.search(text):
        found.append("diagram")
    return found


def _value(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 10**6):
            raise ValueError("Too large")
        return OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_value(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and len(node.args) == 1 and not node.keywords:
        return FUNCTIONS[node.func.id](_value(node.args[0]))
    raise ValueError("Not plain arithmetic")


def check_arithmetic(line):
    if line.count("=") != 1:
        return None
    left, right = line.split("=")
    try:
        sides = [_value(ast.parse(side.strip().replace("^", "**").replace("×", "*"), mode="eval").body) for side in (left, right)]
        return bool(math.isclose(sides[0], sides[1], rel_tol=1e-3, abs_tol=5e-3))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None


def split_reply(reply):
    text, steps, checks = [], [], []
    for line in reply.splitlines():
        bare = line.strip().strip("*`- ")
        if bare.upper().startswith("CHECK:"):
            checks.append(bare[6:].strip(" *`"))
        elif bare.upper().startswith("FLOW:"):
            parts = [p.strip(" *`[]") for p in re.split(r"->|→", bare[5:])]
            steps += [(a, b) for a, b in zip(parts, parts[1:]) if a and b]
        else:
            text.append(line)
    results = [{"line": c, "ok": check_arithmetic(c)} for c in checks[:10]]
    return "\n".join(text).strip(), steps[:20], results


def _cache_path(slug):
    return store.subject_dir(slug) / "answers.json"


def _cache(slug):
    path = _cache_path(slug)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _find(slug, question_id):
    question = next((q for q in store.load(slug)["questions"] if q["id"] == question_id), None)
    if question is None:
        raise KeyError("No such question")
    return question


def _style(question, style):
    if style == "auto":
        return "short" if (question.get("marks") or 13) <= 3 else "long"
    return style


def _key(question, style):
    return hashlib.sha256(f"{question['text']}|{style}".encode()).hexdigest()[:20]


def _write(slug, cache):
    path = _cache_path(slug)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(cache), encoding="utf-8")
    temporary.replace(path)


def save_own(slug, question_id, style, text):
    question = _find(slug, question_id)
    style = _style(question, style)
    text = text.strip()
    if not text:
        raise ValueError("Write the answer first")
    with store.LOCK:
        cache = _cache(slug)
        key = _key(question, style)
        old = cache.get(key, {})
        result = {
            "answer": text, "style": style, "kinds": kinds(question["text"]), "flow": old.get("flow", []), "checks": [],
            "model": old.get("model", "written by you"), "from_notes": old.get("from_notes", False), "pages": old.get("pages", []), "checked": True,
        }
        cache[key] = result
        _write(slug, cache)
    return result


def saved(slug):
    cache = _cache(slug)
    found = {}
    for question in store.load(slug)["questions"]:
        options = [cache.get(_key(question, style)) for style in (_style(question, "auto"), "short", "long")]
        options = [o for o in options if o]
        if options:
            best = next((o for o in options if o.get("checked")), options[0])
            found[question["id"]] = {"answer": best["answer"], "checked": bool(best.get("checked"))}
    return found


def forget_unchecked(slug):
    with store.LOCK:
        kept = {k: {**v, "pages": []} for k, v in _cache(slug).items() if v.get("checked")}
        _write(slug, kept)


def ask(slug, text):
    found = notes.search(slug, text)
    if not found:
        reply, name = llm.chat(SYSTEM + " No notes are given, so answer from general knowledge of the subject. Keep it short.", f"Subject: {slug.replace('-', ' ')}\n\nQuestion: {text}")
        if not reply:
            raise llm.ModelUnavailable("The model gave an empty answer. Try again.")
        return {"found": False, "answer": reply, "model": name, "pages": []}
    context = "\n\n".join(f"[Note {i + 1}]\n{c['text']}" for i, c in enumerate(found))
    reply, name = llm.chat(SYSTEM + " Answer only from the notes. If they do not contain the answer, say so.", f"Notes:\n{context}\n\nQuestion: {text}")
    if not reply:
        raise llm.ModelUnavailable("The model gave an empty answer. Try again.")
    return {"found": True, "answer": reply, "model": name, "pages": _pages(found)}


def _pages(found):
    return [{"id": c["id"], "file": c["file"], "page": c["page"], "picture": not c["file"].lower().endswith(".txt")} for c in found]


def answer(slug, question_id, style="auto", again=False):
    question = _find(slug, question_id)
    style = _style(question, style)
    key = _key(question, style)
    cached = _cache(slug).get(key)
    if cached and not again:
        return cached
    found = notes.search(slug, question["text"])
    kind = kinds(question["text"])
    rules = ["Write 2 to 4 sentences." if style == "short" else "Write a full exam answer with short headings and numbered points, about 250 to 400 words."]
    if "maths" in kind:
        rules.append("Show every step. Then for each important calculation add its own line in the form CHECK: 3*(4+5) = 27 using numbers only.")
    if "diagram" in kind:
        rules.append("Then describe the diagram as lines in the form FLOW: first box -> second box, with short box names.")
    context = "\n\n".join(f"[Note {i + 1}]\n{c['text']}" for i, c in enumerate(found)) or "No notes cover this question."
    reply, name = llm.chat(SYSTEM + " " + " ".join(rules), f"Notes:\n{context}\n\nQuestion: {question['text']}")
    text, steps, checks = split_reply(reply)
    if not text:
        raise llm.ModelUnavailable("The model gave an empty answer. Try again.")
    result = {
        "answer": text, "style": style, "kinds": kind, "flow": steps, "checks": checks, "model": name,
        "from_notes": bool(found),
        "pages": _pages(found),
    }
    with store.LOCK:
        cache = _cache(slug)
        cache[key] = result
        _write(slug, cache)
    return result
