import json

import pytest
from fastapi.testclient import TestClient

from app import answers, llm, mcq
from app.server import app

GOOD = json.dumps({"question": "What does paging avoid?", "correct": "External fragmentation", "wrong": ["Page faults", "Thrashing", "Context switches"], "why": "Frames are fixed size."})
REPLY = "Paging splits memory into frames.\nCHECK: 2^10 = 1024\nCHECK: 3*4 = 13\nFLOW: CPU -> TLB -> Page table"


@pytest.fixture
def client(data, monkeypatch):
    calls = []

    def fake(system, user, schema=None):
        calls.append(user)
        return (GOOD if schema else REPLY), "test-model"

    monkeypatch.setattr(llm, "chat", fake)
    client = TestClient(app)
    client.calls = calls
    client.post("/api/subjects/os/upload", data={"kind": "syllabus"}, files=[("files", ("s.txt", b"Unit 1: Memory\nPaging; Thrashing"))])
    client.post("/api/subjects/os/upload", data={"kind": "paper", "year": 2024}, files=[("files", ("p.txt", b"1. Calculate the page count and draw the paging diagram. (13 marks)"))])
    return client


def test_arithmetic_check_is_safe():
    assert answers.check_arithmetic("sqrt(16) + 2 = 6") is True
    assert answers.check_arithmetic("3*4 = 13") is False
    assert answers.check_arithmetic("__import__('os').system('ls') = 0") is None
    assert answers.check_arithmetic("9**999999 = 1") is None


def test_answer_uses_notes_and_is_saved(client):
    client.post("/api/subjects/os/notes", files=[("files", ("unit1.txt", b"Paging divides memory into frames and uses a page table for the page count."))])
    result = client.post("/api/subjects/os/questions/1/answer", json={}).json()
    assert result["from_notes"] and result["kinds"] == ["maths", "diagram"] and result["style"] == "long"
    assert [c["ok"] for c in result["checks"]] == [True, False]
    assert result["flow"] == [["CPU", "TLB"], ["TLB", "Page table"]]
    assert "CHECK" not in result["answer"] and "page table" in client.calls[-1]
    client.post("/api/subjects/os/questions/1/answer", json={})
    assert len(client.calls) == 1


def test_answer_without_notes_is_labelled(client):
    assert client.post("/api/subjects/os/questions/1/answer", json={}).json()["from_notes"] is False


def test_note_page_picture(client, tmp_path):
    from app import sample

    path = tmp_path / "n.pdf"
    sample.write_pdf(path, ["Paging diagram page count and page table notes for revision"])
    client.post("/api/subjects/os/notes", files=[("files", ("n.pdf", path.read_bytes()))])
    page = client.post("/api/subjects/os/questions/1/answer", json={}).json()["pages"][0]
    reply = client.get(f"/api/subjects/os/notes/page/{page['id']}")
    assert reply.status_code == 200 and reply.content.startswith(b"\x89PNG")
    assert client.get("/api/subjects/os/notes/page/99").status_code == 404


def test_mcq_marks_the_right_option_and_can_be_reported(client):
    topic = client.get("/api/subjects/os").json()["topics"][0]["id"]
    first = client.post("/api/subjects/os/mcq", json={"topic": topic}).json()
    assert first["options"][first["answer"]] == "External fragmentation"
    again = client.post("/api/subjects/os/mcq", json={"topic": topic}).json()
    assert again["id"] == first["id"] and len(client.calls) == 1
    client.post(f"/api/subjects/os/mcq/{first['id']}/report")
    assert mcq.load("os")[0]["hidden"]


@pytest.mark.parametrize("raw", ["not json", "{}", json.dumps({"question": "Which is it?", "correct": "A", "wrong": ["A", "B", "C"], "why": ""})])
def test_bad_mcq_is_rejected(raw):
    assert mcq.validate(raw) is None


def test_no_model_gives_clear_message(data, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1")
    status = TestClient(app).get("/api/model").json()
    assert status["ready"] is False and "Ollama" in status["message"]


def test_share_mode(client, monkeypatch):
    monkeypatch.setenv("EXAM_SHARE", "1")
    assert client.post("/api/subjects/os/questions/1/answer", json={"again": True}).status_code == 200
    assert client.post("/api/subjects/os/notes", files=[("files", ("x.txt", b"x"))]).status_code == 403
    assert client.delete("/api/subjects/os/notes").status_code == 403


def test_own_answer_is_kept(client):
    saved = client.put("/api/subjects/os/questions/1/answer", json={"answer": "My checked answer", "style": "long"}).json()
    assert saved["checked"] and client.post("/api/subjects/os/questions/1/answer", json={}).json()["answer"] == "My checked answer"
    assert not client.calls
    client.delete("/api/subjects/os/notes")
    assert client.get("/api/subjects/os/answers").json()["1"] == {"answer": "My checked answer", "checked": True}


def test_ask_says_when_the_answer_is_not_from_notes(client):
    general = client.post("/api/subjects/os/ask", json={"question": "What is paging?"}).json()
    assert general["found"] is False and general["answer"] and general["pages"] == []
    assert client.calls
    client.post("/api/subjects/os/notes", files=[("files", ("n.txt", b"Paging divides memory into frames."))])
    assert client.post("/api/subjects/os/ask", json={"question": "What is paging?"}).json()["found"] is True


def test_mock_follows_latest_pattern(client):
    client.post("/api/subjects/os/upload", data={"kind": "paper", "year": 2025}, files=[("files", ("p.txt", b"1. What is thrashing? (2 marks)\n2. Explain paging in detail. (13 marks)"))])
    paper = client.post("/api/subjects/os/mock").json()
    assert paper["pattern_year"] == 2025 and sorted(q["marks"] for q in paper["questions"]) == [2, 13] and paper["total"] == 15
    assert len({q["text"] for q in paper["questions"]}) == 2


def test_share_mode_cannot_edit_answers(client, monkeypatch):
    monkeypatch.setenv("EXAM_SHARE", "1")
    assert client.put("/api/subjects/os/questions/1/answer", json={"answer": "x", "style": "long"}).status_code == 403
    assert client.post("/api/subjects/os/mock").status_code == 200
    assert client.post("/api/subjects/os/ask", json={"question": "paging"}).status_code == 200
