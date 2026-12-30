from datetime import date

import pytest

from app import rank
from app.plan import quiz, study_plan


def test_frequency_counts_past_questions(topics):
    history = [{"year": 2020, "marks": 2, "topic": "t3"}, {"year": 2021, "marks": 2, "topic": "t3"}, {"year": 2021, "marks": 13, "topic": "t1"}]
    assert rank.top_ids(topics, rank.frequency_scores(topics, history), 2) == ["t3", "t1"]


def test_evaluate_uses_marks():
    hidden = [{"topic": "a", "marks": 13}, {"topic": "b", "marks": 2}]
    assert rank.evaluate(["a"], hidden) == {"marks_coverage": round(13 / 15, 4), "hit_rate": 1.0}


def test_too_few_years(topics, questions):
    two = [q for q in questions if q["year"] <= 2021]
    result = rank.backtest(topics, two)
    assert not result["model_is_better"] and not result["runs"]
    assert rank.ranking(topics, two)["method"] == "frequency"


@pytest.mark.parametrize("model_value,base_value,better", [([9, 9, 9], [5, 5, 5], True), ([9, 9, 4], [5, 5, 5], False), ([5, 5, 5], [5, 5, 5], False)])
def test_verdict_rule(topics, questions, monkeypatch, model_value, base_value, better):
    runs = iter([{"year": y, "k": 8, "model": {"marks_coverage": m / 10}, "frequency": {"marks_coverage": b / 10}} for y, m, b in zip((1, 2, 3), model_value, base_value)])
    monkeypatch.setattr(rank, "backtest_year", lambda *a: next(runs, None))
    result = rank.backtest(topics, questions)
    assert result["model_is_better"] is better
    assert ("NOT" in result["verdict"]) is not better


def test_ranking_keeps_every_topic(topics, questions):
    result = rank.ranking(topics, questions)
    assert sorted(t["id"] for t in result["topics"]) == sorted(t["id"] for t in topics)


@pytest.mark.parametrize("days", [1, 2, 3, 7, 30, 180])
def test_plan_covers_whole_syllabus(topics, questions, days):
    ranked = rank.ranking(topics, questions)["topics"]
    plan = study_plan(ranked, days, today=date(2027, 1, 1))
    assert len(plan) == days
    assert {t for day in plan if day["kind"] == "study" for t in day["topics"]} == {t["id"] for t in topics}
    assert all(day["topics"] for day in plan)


def test_plan_skips_done_topics(topics, questions):
    ranked = rank.ranking(topics, questions)["topics"]
    first = ranked[0]["id"]
    assert first not in study_plan(ranked, 10, done=[first])[0]["topics"]
    assert study_plan(ranked, 5, done=[t["id"] for t in ranked])


def test_quiz_has_no_repeats(topics, questions):
    chosen = quiz(rank.ranking(topics, questions)["topics"], 10, seed=1)
    assert len(chosen) == 10 == len({q["id"] for q in chosen})
