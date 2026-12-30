import os
import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

COMMAND_WORDS = {
    "explain", "describe", "discuss", "define", "what", "write", "detail", "neat", "diagram", "example",
    "examples", "compare", "differentiate", "list", "state", "illustrate", "briefly", "short", "note",
    "notes", "give", "suitable", "various", "different", "following", "consider", "system", "systems",
}
STOP = set(ENGLISH_STOP_WORDS) | COMMAND_WORDS
LOW_SCORE = 0.12
LOW_MARGIN = 0.02


def stem(word):
    for suffix in ("ations", "ation", "ings", "ing", "ies", "es", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def words(text):
    tokens = [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]
    return tokens + [" ".join(pair) for pair in zip(tokens, tokens[1:])]


def _embedder():
    if os.environ.get("EXAM_EMBED") != "1":
        return None
    from fastembed import TextEmbedding

    model = TextEmbedding("BAAI/bge-small-en-v1.5")
    return lambda texts: list(model.embed(texts))


class TopicMatcher:
    def __init__(self, topics, embedder=None):
        self.topics = topics
        names = [t["name"] for t in topics]
        self.word = TfidfVectorizer(analyzer=words)
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        self.word_matrix = self.word.fit_transform(names)
        self.char_matrix = self.char.fit_transform(names)
        self.embedder = embedder if embedder is not None else _embedder()
        self.embedded = self.embedder(names) if self.embedder else None

    def scores(self, text):
        word = cosine_similarity(self.word.transform([text]), self.word_matrix)[0]
        char = cosine_similarity(self.char.transform([text]), self.char_matrix)[0]
        score = 0.65 * word + 0.35 * char
        if self.embedder:
            dense = cosine_similarity(self.embedder([text]), self.embedded)[0]
            score = 0.5 * score + 0.5 * dense
        return score

    def match(self, text, unit=None):
        score = self.scores(text)
        allowed = [i for i, t in enumerate(self.topics) if unit is None or t["unit"] == unit]
        if not allowed:
            allowed = list(range(len(self.topics)))
        ranked = sorted(allowed, key=lambda i: -score[i])
        best = ranked[0]
        value = float(score[best])
        margin = value - float(score[ranked[1]]) if len(ranked) > 1 else value
        if value < 0.04:
            return None, round(value, 3), True
        return self.topics[best]["id"], round(value, 3), value < LOW_SCORE or margin < LOW_MARGIN
