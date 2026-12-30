import numpy as np
from sklearn.linear_model import LogisticRegression

DECAY = 0.7
MIN_HISTORY_YEARS = 2
MIN_BACKTEST_YEARS = 3
MARGIN = 0.05


def usable(questions, topics):
    ids = {t["id"] for t in topics}
    return [q for q in questions if q.get("topic") in ids]


def features(topics, history):
    years = sorted({q["year"] for q in history})
    span = len(years)
    weight = {y: DECAY ** (span - 1 - i) for i, y in enumerate(years)}
    total_weight = sum(weight.values()) or 1.0
    year_marks = {y: sum(q.get("marks") or 1 for q in history if q["year"] == y) or 1 for y in years}
    by_topic = {t["id"]: [] for t in topics}
    for q in history:
        by_topic[q["topic"]].append(q)
    unit_share = {}
    for unit in {t["unit"] for t in topics}:
        members = [t["id"] for t in topics if t["unit"] == unit]
        marks = sum(q.get("marks") or 1 for m in members for q in by_topic[m])
        unit_share[unit] = marks / (sum(year_marks.values()) or 1) / len(members)
    rows = []
    for topic in topics:
        asked = by_topic[topic["id"]]
        seen = {q["year"] for q in asked}
        last_gap = span - max(years.index(y) for y in seen) if seen else span + 1
        rows.append(
            [
                len(seen) / span,
                sum(weight[y] for y in seen) / total_weight,
                sum(weight[y] * sum(q.get("marks") or 1 for q in asked if q["year"] == y) / year_marks[y] for y in years) / total_weight,
                last_gap / (span + 1),
                1.0 if years[-1] in seen else 0.0,
                unit_share[topic["unit"]],
            ]
        )
    return np.array(rows)


def frequency_scores(topics, history):
    scores = []
    for order, topic in enumerate(topics):
        asked = [q for q in history if q["topic"] == topic["id"]]
        marks = sum(q.get("marks") or 1 for q in asked)
        scores.append(len(asked) + marks / 10000 - order / 10_000_000)
    return np.array(scores)


def model_scores(topics, questions, target_year):
    history = [q for q in questions if q["year"] < target_year]
    years = sorted({q["year"] for q in history})
    if len(years) < MIN_HISTORY_YEARS:
        return None
    rows, labels = [], []
    for year in years[1:]:
        earlier = [q for q in history if q["year"] < year]
        present = {q["topic"] for q in history if q["year"] == year}
        rows.append(features(topics, earlier))
        labels += [1 if t["id"] in present else 0 for t in topics]
    if len(set(labels)) < 2:
        return None
    model = LogisticRegression(max_iter=1000)
    model.fit(np.vstack(rows), labels)
    return model.predict_proba(features(topics, history))[:, 1]


def top_ids(topics, scores, k):
    order = sorted(range(len(topics)), key=lambda i: (-scores[i], i))
    return [topics[i]["id"] for i in order[:k]]


def evaluate(top, hidden):
    total = sum(q.get("marks") or 1 for q in hidden)
    covered = sum(q.get("marks") or 1 for q in hidden if q["topic"] in top)
    present = {q["topic"] for q in hidden}
    return {
        "marks_coverage": round(covered / total, 4) if total else 0.0,
        "hit_rate": round(len(present & set(top)) / len(top), 4) if top else 0.0,
    }


def default_k(topics):
    return max(1, min(len(topics), round(len(topics) * 0.4)))


def backtest_year(topics, questions, year, k=None):
    questions = usable(questions, topics)
    k = k or default_k(topics)
    history = [q for q in questions if q["year"] < year]
    hidden = [q for q in questions if q["year"] == year]
    if not hidden:
        return None
    model = model_scores(topics, history, year)
    if model is None:
        return None
    model_top = top_ids(topics, model, k)
    base_top = top_ids(topics, frequency_scores(topics, history), k)
    return {
        "year": year,
        "k": k,
        "train_years": sorted({q["year"] for q in history}),
        "model": evaluate(model_top, hidden),
        "frequency": evaluate(base_top, hidden),
        "model_top": model_top,
        "frequency_top": base_top,
        "actual": sorted({q["topic"] for q in hidden}),
    }


def backtest(topics, questions, k=None):
    years = sorted({q["year"] for q in usable(questions, topics)})
    runs = [r for r in (backtest_year(topics, questions, y, k) for y in years) if r]
    if not runs:
        return {"runs": [], "model_is_better": False, "verdict": "Not enough papers to test. Add at least 3 years of papers."}
    model = float(np.mean([r["model"]["marks_coverage"] for r in runs]))
    base = float(np.mean([r["frequency"]["marks_coverage"] for r in runs]))
    wins = sum(r["model"]["marks_coverage"] > r["frequency"]["marks_coverage"] for r in runs)
    losses = sum(r["model"]["marks_coverage"] < r["frequency"]["marks_coverage"] for r in runs)
    better = len(runs) >= MIN_BACKTEST_YEARS and model - base > MARGIN and wins > 0 and losses == 0
    numbers = f"Average marks covered by the top {runs[0]['k']} topics: model {model:.0%}, simple frequency counting {base:.0%}, over {len(runs)} hidden year(s)."
    if len(runs) < MIN_BACKTEST_YEARS:
        verdict = f"Too few years to say the model is better, so frequency counting is used. {numbers}"
    elif better:
        verdict = f"The model did better than frequency counting on these papers. This is a small test, not proof. {numbers}"
    else:
        verdict = f"The model is NOT clearly better than simple frequency counting here, so frequency counting is used. It won {wins} and lost {losses} hidden year(s). {numbers}"
    return {
        "runs": runs,
        "model_mean": round(model, 4),
        "frequency_mean": round(base, 4),
        "wins": wins,
        "losses": losses,
        "model_is_better": better,
        "verdict": verdict,
    }


def ranking(topics, questions):
    questions = usable(questions, topics)
    result = backtest(topics, questions)
    years = sorted({q["year"] for q in questions})
    scores = None
    method = "frequency"
    if result["model_is_better"]:
        scores = model_scores(topics, questions, years[-1] + 1)
        method = "model"
    if scores is None:
        scores = frequency_scores(topics, questions)
        method = "frequency"
    order = top_ids(topics, scores, len(topics))
    lookup = {t["id"]: t for t in topics}
    ranked = []
    for position, topic_id in enumerate(order, 1):
        asked = sorted((q for q in questions if q["topic"] == topic_id), key=lambda q: -q["year"])
        seen = sorted({q["year"] for q in asked})
        if asked:
            reason = f"Asked in {len(seen)} of {len(years)} papers, {sum(q.get('marks') or 0 for q in asked)} marks in total, last in {seen[-1]}."
        else:
            reason = "Not asked in these papers. It is still in the syllabus, so revise it."
        ranked.append({**lookup[topic_id], "rank": position, "reason": reason, "questions": asked})
    return {"method": method, "topics": ranked, "backtest": result}
