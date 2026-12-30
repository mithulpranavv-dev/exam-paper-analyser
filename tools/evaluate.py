import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import sample, store
from app.match import TopicMatcher
from app.parse import topics_from_units
from app.rank import backtest

ROOT = Path(__file__).resolve().parent.parent


def reading_scores(state, topics, truth):
    names = {t["id"]: t["name"] for t in topics}
    matcher = TopicMatcher(topics)
    total = dict(questions=0, found=0, marks=0, unit=0, topic=0, topic_without_unit_heading=0)
    for year, rows in truth.items():
        read = {q["number"]: q for q in state["questions"] if q["year"] == year}
        for number, row in enumerate(rows, 1):
            total["questions"] += 1
            question = read.get(str(number))
            if question:
                total["found"] += 1
                total["marks"] += question["marks"] == row["marks"]
                total["unit"] += question["unit"] == row["unit"]
                total["topic"] += names.get(question["topic"]) == row["topic"]
                total["topic_without_unit_heading"] += names.get(matcher.match(question["text"])[0]) == row["topic"]
    return total


def true_label_runs(topics, seeds):
    ids = {t["name"]: t["id"] for t in topics}
    outcomes = []
    for seed in seeds:
        questions = [
            {"year": year, "marks": row["marks"], "topic": ids[row["topic"]]}
            for year, rows in sample.papers(seed).items()
            for row in rows
        ]
        outcomes.append(backtest(topics, questions))
    return {
        "seeds": len(outcomes),
        "model_mean": round(float(np.mean([o["model_mean"] for o in outcomes])), 4),
        "frequency_mean": round(float(np.mean([o["frequency_mean"] for o in outcomes])), 4),
        "seeds_where_model_counted_as_better": sum(o["model_is_better"] for o in outcomes),
    }


def main():
    sample.create()
    state = store.read_folder(sample.SLUG, force=True)
    topics = topics_from_units(state["units"])
    result = {
        "data": "synthetic, made up by app/sample.py",
        "reading_and_matching": reading_scores(state, topics, sample.papers()),
        "backtest_on_read_papers": backtest(topics, state["questions"]),
        "backtest_on_true_labels_same_papers": true_label_runs(topics, [7]),
        "backtest_on_true_labels_50_random_datasets": true_label_runs(topics, range(100, 150)),
    }
    for run in result["backtest_on_read_papers"]["runs"]:
        for key in ("model_top", "frequency_top", "actual"):
            run.pop(key)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "evaluation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "backtest_on_read_papers"}, indent=2))
    print(result["backtest_on_read_papers"]["verdict"])


if __name__ == "__main__":
    main()
