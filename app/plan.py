import random
from datetime import date, timedelta


def study_plan(ranked, days_left, shaky=(), done=(), today=None):
    today = today or date.today()
    days_left = max(1, min(int(days_left), 180))
    shaky, done = set(shaky), set(done)
    count = len(ranked)
    weighted = []
    for index, topic in enumerate(ranked):
        weight = 3 if index < count / 3 else 2 if index < 2 * count / 3 else 1
        if topic["id"] in shaky:
            weight += 2
        weighted.append((topic["id"], weight))
    pending = [(t, w) for t, w in weighted if t not in done]
    learning = days_left - 1 if days_left >= 3 else days_left
    days = [[] for _ in range(learning)]
    total = sum(w for _, w in pending)
    used = 0
    for topic_id, weight in pending:
        day = min(learning - 1, int((used + weight / 2) * learning / total))
        days[day].append(topic_id)
        used += weight
    important = [t["id"] for t in ranked if t["id"] in shaky] + [t["id"] for t in ranked if t["id"] not in shaky]
    pointer = 0
    for slot in days:
        if not slot and important:
            slot.append(important[pointer % len(important)])
            pointer += 1
    plan = [
        {"day": i + 1, "date": (today + timedelta(days=i)).isoformat(), "kind": "study", "topics": slot}
        for i, slot in enumerate(days)
    ]
    if learning < days_left:
        size = max(5, round(count * 0.4))
        plan.append(
            {
                "day": days_left,
                "date": (today + timedelta(days=days_left - 1)).isoformat(),
                "kind": "revise",
                "topics": important[:size],
            }
        )
    return plan


def quiz(ranked, size=8, shaky=(), seed=None):
    rng = random.Random(seed)
    shaky = set(shaky)
    pool = []
    count = len(ranked)
    for index, topic in enumerate(ranked):
        weight = (count - index) / count + (1.5 if topic["id"] in shaky else 0)
        for question in topic["questions"]:
            pool.append((rng.random() ** (1 / weight), question, topic))
    pool.sort(key=lambda item: -item[0])
    chosen, per_topic = [], {}
    for _, question, topic in pool:
        if per_topic.get(topic["id"], 0) >= 2:
            continue
        per_topic[topic["id"]] = per_topic.get(topic["id"], 0) + 1
        chosen.append(
            {
                "id": question["id"],
                "text": question["text"],
                "year": question["year"],
                "marks": question.get("marks"),
                "topic_id": topic["id"],
                "topic": topic["name"],
                "unit": topic["unit"],
            }
        )
        if len(chosen) >= size:
            break
    return chosen
