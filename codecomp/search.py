"""Shared lightweight search helpers."""

from __future__ import annotations

import re


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "can",
    "does",
    "for",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "this",
    "to",
    "what",
    "when",
    "where",
    "why",
    "with",
    "work",
    "works",
}


def query_terms(query: str) -> list[str]:
    terms = [
        term
        for term in re.findall(r"[a-zA-Z0-9_:-]+", query.casefold())
        if len(term) > 2 and term not in STOPWORDS
    ]
    return terms or [query.casefold()]


def search_score(text: str, query: str) -> int:
    folded = text.casefold()
    exact = query.casefold()
    if exact and exact in folded:
        return 1000 + len(exact)
    terms = query_terms(query)
    return sum(1 for term in terms if term in folded)


def best_match_term(text: str, query: str) -> str:
    folded = text.casefold()
    exact = query.casefold()
    if exact and exact in folded:
        return exact
    for term in query_terms(query):
        if term in folded:
            return term
    return query.casefold()
