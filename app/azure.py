import contextvars
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request

from app import hosting

USER = contextvars.ContextVar("user", default=None)
ADULT = contextvars.ContextVar("adult", default=False)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GUARD = threading.Lock()
used = {}


class SignInNeeded(Exception):
    pass


class LimitReached(Exception):
    pass


def gemini():
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def provider():
    return "Google Gemini" if gemini() else "Microsoft Azure"


def configured():
    return gemini() or all(os.environ.get(name) for name in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_KEY", "AZURE_OPENAI_DEPLOYMENT"))


def deployment():
    if gemini():
        return os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
    return os.environ["AZURE_OPENAI_DEPLOYMENT"]


def available():
    if not configured():
        return False
    return not hosting.public() or os.environ.get("EXAM_AUTH") == "azure"


def user_from(headers):
    if os.environ.get("EXAM_AUTH") != "azure":
        return None
    identity = headers.get("x-ms-client-principal-id", "")
    provider = headers.get("x-ms-client-principal-idp", "")
    return hashlib.sha256(f"{provider}:{identity}".encode()).hexdigest()[:24] if identity else None


def require_user():
    if hosting.public() and not USER.get():
        raise SignInNeeded("Sign in with Google or Microsoft to use AI features.")
    if hosting.public() and gemini() and not ADULT.get():
        raise SignInNeeded("Tick \"I am 18 or older\" at the top to use AI features.")


def _limit(name, fallback):
    try:
        return int(os.environ.get(name, fallback))
    except ValueError:
        return fallback


def spend():
    if not hosting.public():
        return
    require_user()
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with GUARD:
        for key in [k for k in used if k[0] != today]:
            del used[key]
        mine = used.get((today, USER.get()), 0)
        everyone = used.get((today, "*"), 0)
        if mine >= _limit("AI_DAILY_PER_USER", 30):
            raise LimitReached("You have used today's AI limit. It resets at 5:30 am India time.")
        if everyone >= _limit("AI_DAILY_TOTAL", 300):
            raise LimitReached("The site has used today's AI limit. Try again tomorrow.")
        used[(today, USER.get())] = mine + 1
        used[(today, "*")] = everyone + 1


def complete(system, user, schema):
    if schema:
        system += " Reply only with a JSON object with these keys: " + ", ".join(schema["required"]) + ". 'wrong' is a list of three strings."
    body = {
        "model": deployment(),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens" if gemini() else "max_completion_tokens": _limit("AI_MAX_TOKENS", 4000),
    }
    if schema:
        body["response_format"] = {"type": "json_object"}
    if gemini():
        url, key = GEMINI_URL, os.environ["GEMINI_API_KEY"]
    else:
        endpoint = os.environ["AZURE_OPENAI_ENDPOINT"].strip().rstrip("/").removesuffix("/openai/v1")
        url, key = f"{endpoint}/openai/v1/chat/completions", os.environ["AZURE_OPENAI_KEY"]
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key.strip()}"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        reply = json.loads(response.read())
    return (reply["choices"][0]["message"].get("content") or "").strip()


FAILURES = (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError)
