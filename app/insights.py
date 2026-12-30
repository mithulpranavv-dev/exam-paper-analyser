from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.match import words

SIMILAR = 0.6


def repeated(questions):
    if len(questions) < 2:
        return []
    try:
        matrix = TfidfVectorizer(analyzer=words).fit_transform([q["text"] for q in questions])
    except ValueError:
        return []
    scores = cosine_similarity(matrix)
    taken = set()
    groups = []
    for i in range(len(questions)):
        if i in taken:
            continue
        members = [i] + [j for j in range(i + 1, len(questions)) if j not in taken and scores[i, j] >= SIMILAR]
        taken.update(members)
        years = sorted({questions[m]["year"] for m in members})
        if len(years) > 1:
            groups.append({"text": questions[i]["text"], "years": years, "topic": questions[i].get("topic")})
    return sorted(groups, key=lambda g: (-len(g["years"]), -g["years"][-1]))
