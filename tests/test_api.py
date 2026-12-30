import pytest
from fastapi.testclient import TestClient

from app import feedback
from app.server import app

SYLLABUS = b"Unit 1: Memory\nPaging; Segmentation; Thrashing"


@pytest.fixture
def client(data):
    return TestClient(app)


def upload(client):
    client.post("/api/subjects/My OS/upload", data={"kind": "syllabus"}, files=[("files", ("s.txt", SYLLABUS))])
    for year in (2022, 2023, 2024):
        paper = f"1. Explain paging in detail. (13 marks)\n2. What is thrashing? (2 marks)".encode()
        assert client.post("/api/subjects/my-os/upload", data={"kind": "paper", "year": year}, files=[("files", ("p.txt", paper))]).status_code == 200


def test_full_flow(client):
    upload(client)
    view = client.get("/api/subjects/my-os").json()
    assert len(view["questions"]) == 6 and view["ranking"]["topics"]
    assert client.post("/api/subjects/my-os/plan", json={"days": 4}).status_code == 200
    assert client.post("/api/subjects/my-os/quiz", json={}).json()["questions"]
    first = view["questions"][0]["id"]
    assert client.patch(f"/api/subjects/my-os/questions/{first}", json={"marks": 8}).status_code == 200
    assert client.delete(f"/api/subjects/my-os/questions/{first}").status_code == 200
    assert client.delete(f"/api/subjects/my-os/questions/{first}").status_code == 404


def test_reupload_replaces_the_year(client):
    upload(client)
    client.post("/api/subjects/my-os/upload", data={"kind": "paper", "year": 2024}, files=[("files", ("p.txt", b"1. Explain segmentation in detail. (13 marks)"))])
    assert len([q for q in client.get("/api/subjects/my-os").json()["questions"] if q["year"] == 2024]) == 1


def test_share_mode_is_read_only(client, monkeypatch):
    upload(client)
    monkeypatch.setenv("EXAM_SHARE", "1")
    assert client.delete("/api/subjects/my-os/questions/1").status_code == 403
    assert client.post("/api/subjects/my-os/upload", data={"kind": "syllabus"}, files=[("files", ("s.txt", SYLLABUS))]).status_code == 403
    assert client.post("/api/subjects/my-os/plan", json={"days": 3}).status_code == 200
    assert client.post("/api/feedback", json={"rating": 4, "useful": "yes"}).status_code == 200


def test_bad_requests(client):
    assert client.get("/api/subjects/nope").status_code == 404
    assert client.get("/api/subjects/..%2F..").status_code in (400, 404)
    assert client.post("/api/subjects/x/upload", data={"kind": "paper"}, files=[("files", ("p.exe", b"x"))]).status_code == 400
    assert client.post("/api/feedback", json={"rating": 9, "useful": "yes"}).status_code == 422
    assert client.post("/api/feedback", json={"rating": 3, "useful": "yes"}, headers={"origin": "http://evil.example"}).status_code == 403


def test_feedback_stores_no_personal_data(client):
    client.post("/api/feedback", json={"rating": 5, "useful": "yes", "comment": "mail a.b@c.com or call +91 98765 43210"})
    entry = feedback.entries()[0]
    assert set(entry) == {"date", "rating", "useful", "comment"}
    assert "@" not in entry["comment"] and "98765" not in entry["comment"]


def test_many_subjects_and_removal(client):
    for name in ("Operating Systems", "Data Structures", "DBMS", "Networks"):
        assert client.post("/api/subjects", json={"name": name}).status_code == 200
    assert len(client.get("/api/subjects").json()["subjects"]) == 4
    assert client.post("/api/subjects", json={"name": "DBMS"}).status_code == 400
    assert client.delete("/api/subjects/dbms").status_code == 200
    assert len(client.get("/api/subjects").json()["subjects"]) == 3


def test_remove_one_year(client):
    upload(client)
    assert client.delete("/api/subjects/my-os/years/2023").status_code == 200
    assert client.get("/api/subjects/my-os").json()["years"] == [2022, 2024]
    client.post("/api/subjects/my-os/read")
    assert client.get("/api/subjects/my-os").json()["years"] == [2022, 2024]
    assert client.delete("/api/subjects/my-os/years/2023").status_code == 404


def test_share_mode_cannot_create_or_delete(client, monkeypatch):
    upload(client)
    monkeypatch.setenv("EXAM_SHARE", "1")
    assert client.post("/api/subjects", json={"name": "x"}).status_code == 403
    assert client.delete("/api/subjects/my-os").status_code == 403
    assert client.delete("/api/subjects/my-os/years/2022").status_code == 403


def test_repeated_questions(client):
    upload(client)
    repeats = client.get("/api/subjects/my-os").json()["repeats"]
    assert repeats and repeats[0]["years"] == [2022, 2023, 2024]


def test_classmates_receive_exam_date(client, monkeypatch):
    upload(client)
    assert client.put("/api/subjects/my-os/exam-date", json={"date": "2027-01-09"}).status_code == 200
    assert client.put("/api/subjects/my-os/exam-date", json={"date": "soon"}).status_code == 422
    client.post("/api/subjects/my-os/read?force=true")
    monkeypatch.setenv("EXAM_SHARE", "1")
    assert client.get("/api/subjects/my-os").json()["exam_date"] == "2027-01-09"
    assert client.get("/api/subjects").json()["subjects"][0]["exam_date"] == "2027-01-09"
    assert client.put("/api/subjects/my-os/exam-date", json={"date": None}).status_code == 403
