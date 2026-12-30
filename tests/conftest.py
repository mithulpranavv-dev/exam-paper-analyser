import pytest

from app import sample, store


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("EXAM_DATA", str(tmp_path / "private"))
    monkeypatch.delenv("EXAM_SHARE", raising=False)
    return tmp_path


@pytest.fixture
def topics():
    return [{"id": f"t{i}", "unit": unit, "unit_title": str(unit), "name": name} for i, (unit, name) in enumerate(sample.topics())]


@pytest.fixture
def questions(topics):
    ids = {t["name"]: t["id"] for t in topics}
    number = iter(range(1, 1000))
    return [
        {"id": next(number), "year": year, "marks": row["marks"], "topic": ids[row["topic"]], "text": row["text"]}
        for year, rows in sample.papers().items()
        for row in rows
    ]


@pytest.fixture
def loaded(data):
    sample.create()
    store.read_folder(sample.SLUG)
    return sample.SLUG
