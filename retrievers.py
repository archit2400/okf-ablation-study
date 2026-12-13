"""retrievers.py - lexical retrievers used by Mode A (no API needed).

rank(question, docs, method="bm25", strip_links=False, k=2) -> list of file names

method      "tfidf" (cosine over TF-IDF vectors) or "bm25" (Okapi BM25, k1=1.5, b=0.75)
strip_links if True, the appended 'Related: [x](x.md)' line is NOT indexed
            (the model still sees the full file). This removes the effect of link
            syntax repeating a neighbour's name, so retrieval depends on content only.
"""
import re
from collections import Counter
from math import log

TOKEN = re.compile(r"\b\w\w+\b")          # same tokens as scikit-learn's default


def tokens(text):
    return TOKEN.findall(text.lower())


def for_index(text, strip_links=False):
    """Text that gets indexed (what the model SEES is never changed)."""
    if strip_links:
        text = re.sub(r"\n\nRelated: .*$", "", text)
    return text


def bm25_scores(question, texts, k1=1.5, b=0.75):
    docs = [tokens(t) for t in texts]
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / n
    df = Counter(term for d in docs for term in set(d))
    scores = []
    for d in docs:
        tf, score = Counter(d), 0.0
        for term in set(tokens(question)):
            if term not in tf:
                continue
            idf = log((n - df[term] + 0.5) / (df[term] + 0.5) + 1)
            score += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * len(d) / avgdl))
        scores.append(score)
    return scores


def tfidf_scores(question, texts):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    vec = TfidfVectorizer()
    matrix = vec.fit_transform(texts)
    return list(cosine_similarity(vec.transform([question]), matrix)[0])


def rank(question, docs, method="bm25", strip_links=False, k=2):
    names = list(docs)
    texts = [for_index(docs[n], strip_links) for n in names]
    scores = bm25_scores(question, texts) if method == "bm25" else tfidf_scores(question, texts)
    order = sorted(range(len(names)), key=lambda i: scores[i], reverse=True)
    return [names[i] for i in order[:k]]