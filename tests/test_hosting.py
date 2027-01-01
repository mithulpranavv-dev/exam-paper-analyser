import json
import os
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app import azure, hosting, mcq, sample, server

SYLLABUS = "Unit 1: Processes\nCPU scheduling algorithms; Threads"


@pytest.fixture
def site(data, monkeypatch):
    monkeypatch.setenv("EXAM_PUBLIC", "1")
    hosting.hits.clear()
    with TestClient(server.app) as first:
        yield first, TestClient(server.app)


def make(client, name):
    assert client.post("/api/subjects", json={"name": name}).status_code == 200


def names(client):
    return [s["slug"] for s in client.get("/api/subjects").json()["subjects"]]


def test_visitors_cannot_see_or_delete_each_other(site):
    first, second = site
    make(first, "DBMS")
    assert names(first) == ["dbms", sample.SLUG]
    assert names(second) == [sample.SLUG]
    assert second.get("/api/subjects/dbms").status_code == 404
    assert second.delete("/api/subjects/dbms").status_code == 404
    assert "dbms" in names(first)


def test_forged_cookie_cannot_escape(site):
    first, _ = site
    first.cookies.set(hosting.COOKIE, "../../template")
    make(first, "DBMS")
    assert not (hosting.template() / "dbms").exists()


def test_uploaded_files_are_removed_after_reading(site):
    first, _ = site
    files = {"files": ("p.txt", b"1. Explain CPU scheduling algorithms. (13 marks)", "text/plain")}
    assert first.post("/api/subjects/os/upload", files=files, data={"kind": "paper", "year": "2024"}).status_code == 200
    assert len(first.get("/api/subjects/os").json()["questions"]) == 1
    assert not list(hosting.spaces().glob("*/os/papers/*"))


def test_backup_restores_after_the_server_forgets(site):
    first, _ = site
    make(first, "OS")
    first.put("/api/subjects/os/syllabus", json={"text": SYLLABUS})
    first.put("/api/subjects/os/exam-date", json={"date": "2027-01-09"})
    first.post("/api/subjects/os/questions", json={"text": "Explain CPU scheduling algorithms", "year": 2024, "marks": 13})
    copy = first.get("/api/subjects/os/backup").json()
    assert first.delete("/api/workspace").status_code == 200
    assert names(first) == [sample.SLUG]
    assert first.post("/api/restore", json=copy).json() == {"restored": True}
    again = first.get("/api/subjects/os").json()
    assert again["exam_date"] == "2027-01-09"
    assert [q["text"] for q in again["questions"]] == ["Explain CPU scheduling algorithms"]
    assert first.post("/api/restore", json=copy).json() == {"restored": False}
    assert first.post("/api/restore", json={**copy, "slug": "x", "units": "bad"}).status_code == 422


def test_limits(site, monkeypatch):
    first, _ = site
    for number in range(hosting.MAX_SUBJECTS):
        make(first, f"s{number}")
    assert first.post("/api/subjects", json={"name": "extra"}).status_code == 400
    files = {"files": ("p.txt", b"text", "text/plain")}
    assert first.post("/api/subjects/other/upload", files=files, data={"kind": "paper", "year": "2024"}).status_code == 400
    monkeypatch.setattr(hosting, "MAX_FILE", 1024 * 1024)
    big = {"files": ("p.txt", b"x" * (2 * 1024 * 1024), "text/plain")}
    assert first.post("/api/subjects/s0/upload", files=big, data={"kind": "paper", "year": "2024"}).status_code == 413


def test_no_ai_on_the_website(site):
    first, _ = site
    assert first.get("/api/model").json()["ready"] is False
    assert first.post(f"/api/subjects/{sample.SLUG}/ask", json={"question": "what is paging"}).status_code == 404
    assert first.post(f"/api/subjects/{sample.SLUG}/notes", files={"files": ("n.txt", b"x", "text/plain")}).status_code == 404


def test_old_workspaces_are_removed(site):
    first, _ = site
    make(first, "DBMS")
    folder = next(hosting.spaces().iterdir())
    hosting.cleanup(time.time() + hosting.EMPTY_TTL + 60)
    assert folder.exists()
    old = time.time() - hosting.TTL - 60
    os.utime(folder, (old, old))
    hosting.cleanup()
    assert not folder.exists()


@pytest.fixture
def cloud(site, monkeypatch):
    for name, value in (("EXAM_AUTH", "azure"), ("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com"), ("AZURE_OPENAI_KEY", "k"), ("AZURE_OPENAI_DEPLOYMENT", "small")):
        monkeypatch.setenv(name, value)
    azure.used.clear()
    monkeypatch.setattr(azure, "complete", lambda system, user, schema: "A clear answer.")
    return site


def signed(user):
    return {"x-ms-client-principal-id": user, "x-ms-client-principal-idp": "google"}


def test_ai_needs_sign_in_and_has_a_daily_limit(cloud, monkeypatch):
    first, _ = cloud
    base = f"/api/subjects/{sample.SLUG}"
    ids = [q["id"] for q in first.get(base).json()["questions"]][:4]
    url = lambda i: f"{base}/questions/{ids[i]}/answer"
    assert first.get("/api/subjects").json()["ai"] is True
    assert first.post(url(0), json={}).status_code == 401
    monkeypatch.setenv("AI_DAILY_PER_USER", "2")
    assert first.post(url(0), json={}, headers=signed("a")).status_code == 200
    assert first.post(url(0), json={}, headers=signed("a")).status_code == 200
    assert first.post(url(1), json={}, headers=signed("a")).status_code == 200
    assert first.post(url(2), json={}, headers=signed("a")).status_code == 429
    assert first.post(url(2), json={}, headers=signed("b")).status_code == 200
    monkeypatch.setenv("AI_DAILY_TOTAL", "3")
    assert first.post(url(3), json={}, headers=signed("c")).status_code == 429


def test_sign_in_headers_are_ignored_without_azure_sign_in(cloud, monkeypatch):
    first, _ = cloud
    monkeypatch.delenv("EXAM_AUTH")
    assert first.get("/api/subjects").json()["ai"] is False
    question = first.get(f"/api/subjects/{sample.SLUG}").json()["questions"][0]["id"]
    assert first.post(f"/api/subjects/{sample.SLUG}/questions/{question}/answer", json={}, headers=signed("a")).status_code == 503
    assert first.post(f"/api/subjects/{sample.SLUG}/ask", json={"question": "paging"}, headers=signed("a")).status_code == 404


class Reply:
    def __init__(self, text):
        self.body = json.dumps({"choices": [{"message": {"content": text}}]}).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_gemini_request_shape(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", " secret ")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    sent = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: sent.append(request) or Reply("hello"))
    assert azure.complete("system", "user", {"required": ["question"]}) == "hello"
    body = json.loads(sent[0].data)
    assert sent[0].full_url == azure.GEMINI_URL
    assert sent[0].get_header("Authorization") == "Bearer secret"
    assert body["model"] == "gemini-3.5-flash-lite"
    assert body["max_tokens"] == 4000 and "max_completion_tokens" not in body
    assert body["response_format"] == {"type": "json_object"}


def test_gemini_needs_the_age_tick(cloud, monkeypatch):
    first, _ = cloud
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    question = first.get(f"/api/subjects/{sample.SLUG}").json()["questions"][0]["id"]
    url = f"/api/subjects/{sample.SLUG}/questions/{question}/answer"
    assert first.get("/api/subjects").json()["provider"] == "Google Gemini"
    refused = first.post(url, json={}, headers=signed("a"))
    assert refused.status_code == 401 and "18" in refused.json()["detail"]
    first.cookies.set("adult", "1")
    assert first.post(url, json={}, headers=signed("a")).status_code == 200


def test_quiz_reply_in_a_code_block_is_read():
    raw = '```json\n{"question": "What is paging?", "correct": "a", "wrong": ["b", "c", "d"], "why": "x"}\n```'
    assert mcq.validate(raw)["question"] == "What is paging?"
