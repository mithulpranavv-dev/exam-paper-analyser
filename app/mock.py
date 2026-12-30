import random


def paper(ranked, seed=None):
    rng = random.Random(seed)
    pool = []
    count = len(ranked)
    for index, topic in enumerate(ranked):
        for question in topic["questions"]:
            pool.append({**question, "topic_name": topic["name"], "unit": topic["unit"], "weight": (count - index) / count + 0.25})
    years = [q["year"] for q in pool if q.get("marks")]
    if not years:
        return {"pattern_year": None, "total": 0, "questions": []}
    latest = max(years)
    pattern = [q for q in pool if q["year"] == latest and q.get("marks")]
    pattern.sort(key=lambda q: (q["marks"], q["unit"], q["id"]))
    chosen, texts, per_unit = [], set(), {}
    for slot in pattern:
        options = [q for q in pool if q.get("marks") == slot["marks"] and q["text"].lower() not in texts]
        if not options:
            continue
        same_unit = [q for q in options if q["unit"] == slot["unit"]] or options
        pick = max(same_unit, key=lambda q: rng.random() ** (1 / q["weight"]))
        texts.add(pick["text"].lower())
        per_unit[pick["unit"]] = per_unit.get(pick["unit"], 0) + 1
        chosen.append({k: pick[k] for k in ("id", "text", "year", "marks", "unit", "topic", "topic_name")})
    return {"pattern_year": latest, "total": sum(q["marks"] for q in chosen), "questions": chosen}
