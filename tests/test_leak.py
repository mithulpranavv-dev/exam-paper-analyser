import copy

import numpy as np

from app import rank


def test_hidden_and_later_years_never_change_predictions(topics, questions):
    for year in (2022, 2023, 2024, 2025):
        clean = rank.backtest_year(topics, questions, year)
        poisoned = copy.deepcopy(questions)
        for q in poisoned:
            if q["year"] >= year:
                q["topic"] = topics[-1]["id"]
                q["marks"] = 20
        dirty = rank.backtest_year(topics, poisoned, year)
        assert dirty["model_top"] == clean["model_top"]
        assert dirty["frequency_top"] == clean["frequency_top"]
        assert max(dirty["train_years"]) < year
        assert np.allclose(rank.model_scores(topics, questions, year), rank.model_scores(topics, poisoned, year))


def test_features_and_training_only_see_earlier_years(topics, questions, monkeypatch):
    seen = []
    original = rank.features

    def spy(topic_list, history):
        seen.append(max(q["year"] for q in history))
        return original(topic_list, history)

    monkeypatch.setattr(rank, "features", spy)
    rank.backtest_year(topics, questions, 2024)
    assert seen and max(seen) < 2024


def test_matcher_vocabulary_comes_from_syllabus_only(topics):
    from app.match import TopicMatcher

    matcher = TopicMatcher(topics)
    assert not any("zyzzyva" in term for term in matcher.word.vocabulary_)
    before = dict(matcher.word.vocabulary_)
    matcher.match("zyzzyva paging question")
    assert matcher.word.vocabulary_ == before
