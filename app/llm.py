import json
import os
import threading
import urllib.error
import urllib.request

from app import azure, hosting

BUSY = threading.Lock()
PREFERRED = ("qwen2.5:7b", "llama3.2:3b")


class ModelUnavailable(Exception):
    pass


def host():
    return os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")


def _call(path, body=None, timeout=300):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(host() + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with opener.open(request, timeout=timeout) as response:
            return json.loads(response.read())
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise ModelUnavailable("The AI model did not respond. Open the Ollama app, then try again.") from error


def model():
    if azure.available():
        return azure.deployment()
    if hosting.public():
        raise ModelUnavailable("AI answers are not available on this website.")
    installed = [m["name"] for m in _call("/api/tags", timeout=5).get("models", [])]
    wanted = os.environ.get("EXAM_MODEL")
    for name in ([wanted] if wanted else PREFERRED):
        if name in installed:
            return name
    raise ModelUnavailable(f"No model found. Run: ollama pull {wanted or PREFERRED[1]}")


def chat(system, user, schema=None):
    name = model()
    if azure.available():
        azure.spend()
        try:
            return azure.complete(system, user, schema), name
        except urllib.error.HTTPError as error:
            print("AZURE", error.code, error.read()[:300].decode(errors="replace"), flush=True)
            busy = "The AI is busy. Try again in a minute." if error.code == 429 else "The AI could not answer. Try again later."
            raise ModelUnavailable(busy) from error
        except azure.FAILURES as error:
            print("AZURE", type(error).__name__, flush=True)
            raise ModelUnavailable("The AI could not be reached. Try again.") from error
    body = {
        "model": name,
        "stream": False,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {"temperature": 0.2 if schema is None else 0.5, "num_ctx": 4096},
    }
    if schema:
        body["format"] = schema
    with BUSY:
        reply = _call("/api/chat", body)
    return reply.get("message", {}).get("content", "").strip(), name
