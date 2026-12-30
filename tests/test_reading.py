import shutil

import pytest

from app import sample, store
from app.parse import parse_questions, parse_syllabus, topics_from_units

needs_ocr = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")


def lines(*texts, conf=100.0):
    return [{"text": t, "conf": conf, "page": 1, "source": "text"} for t in texts]


def test_question_formats():
    found = parse_questions(
        lines(
            "Time: 3 Hours Max. Marks: 100",
            "PART A (10 x 2 = 20 marks)",
            "1. Define a process.",
            "2) What is a thread? [3]",
            "PART B",
            "11. (a) Explain paging with a diagram. (13 marks)",
            "(OR)",
            "(b) Explain segmentation with a segment",
            "table and an example. 13 Marks",
            "UNIT Ill",
            "12. Compare two schedulers. (16)",
        ),
        2024,
    )
    assert [q["number"] for q in found] == ["1", "2", "11a", "11b", "12"]
    assert [q["marks"] for q in found] == [2, 3, 13, 13, 16]
    assert found[-1]["unit"] == 3
    assert found[3]["text"].endswith("table and an example.")


def test_syllabus():
    units = parse_syllabus(lines("UNIT I - Basics (9 hours)", "Sets; Relations, Functions", "Unit 2: Graphs", "Trees – Shortest paths.", "TEXT BOOKS", "Someone; A Book"))
    assert [u["title"] for u in units] == ["Basics", "Graphs"]
    assert units[0]["topics"] == ["Sets", "Relations", "Functions"]
    assert units[1]["topics"] == ["Trees", "Shortest paths"]


@needs_ocr
def test_sample_including_scan_and_photo(loaded):
    view = store.public_view(loaded)
    assert len(view["topics"]) == 20
    for year, rows in sample.papers().items():
        read = [q for q in view["questions"] if q["year"] == year]
        assert len(read) == len(rows)
        assert sorted(q["marks"] for q in read) == sorted(r["marks"] for r in rows)
    assert view["synthetic"]
    assert topics_from_units(store.load(loaded)["units"])


@needs_ocr
def test_fixes_survive_a_second_read(loaded):
    question = store.load(loaded)["questions"][0]
    store.edit_question(loaded, question["id"], {"text": "My corrected question about paging", "topic": "u3t1"})
    store.read_folder(loaded)
    kept = next(q for q in store.load(loaded)["questions"] if q["id"] == question["id"])
    assert kept["text"] == "My corrected question about paging" and kept["topic"] == "u3t1"
    assert store.flags(kept) == []


def test_bad_file_is_reported(data):
    folder = store.subject_dir("demo") / "papers"
    folder.mkdir(parents=True)
    (folder / "2024.pdf").write_bytes(b"not a pdf")
    (folder / "final.txt").write_text("1. Something (2)")
    problems = " ".join(store.read_folder("demo")["problems"])
    assert "2024.pdf" in problems and "final.txt" in problems


def test_pages_of_one_year_are_read_together(data):
    folder = store.subject_dir("demo") / "papers"
    folder.mkdir(parents=True)
    (folder / "2024_01.txt").write_text("PART B (5 x 13 = 65 marks)\n11. Explain the working of a paging")
    (folder / "2024_02.txt").write_text("system with a neat diagram.")
    found = store.read_folder("demo")["questions"]
    assert len(found) == 1 and found[0]["marks"] == 13 and found[0]["text"].endswith("diagram.")


@needs_ocr
def test_heic_photo(data):
    from app import ingest

    ingest_image = sample.scan_image(["1. Explain paging with a diagram. (13 marks)"], False, 1)
    path = data / "page.heic"
    ingest_image.convert("RGB").save(path)
    assert "paging" in " ".join(line["text"] for line in ingest.read_file(path))
