"""Small local markdown search for wiki pages."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from codecomp.config import CodecompConfig
from codecomp.search import best_match_term, search_score
from codecomp.wiki.files import iter_wiki_markdown, wiki_path


@dataclass(frozen=True)
class WikiSearchResult:
    wiki: str
    path: str
    excerpt: str
    score: int


def search_wiki_files(
    config: CodecompConfig,
    query: str,
    *,
    wikis: list[str],
    limit: int = 10,
) -> list[WikiSearchResult]:
    ranked: list[WikiSearchResult] = []
    for wiki in wikis:
        root = wiki_path(config.wikis_dir, wiki)
        if not root.exists():
            continue
        for path in iter_wiki_markdown(config.wikis_dir, wiki):
            text = path.read_text(encoding="utf-8")
            score = search_score(text, query)
            if score <= 0:
                continue
            relative = str(path.relative_to(root))
            ranked.append(
                WikiSearchResult(
                    wiki=wiki,
                    path=relative,
                    excerpt=_excerpt(text, best_match_term(text, query)),
                    score=score + _content_priority(relative),
                )
            )
    return sorted(ranked, key=lambda result: result.score, reverse=True)[:limit]


def _excerpt(text: str, needle: str) -> str:
    folded = text.casefold()
    idx = folded.find(needle)
    if idx < 0:
        return text[:240]
    start = max(0, idx - 120)
    end = min(len(text), idx + len(needle) + 120)
    return text[start:end].strip()


def _content_priority(relative_path: str) -> int:
    if relative_path.startswith("pages/"):
        return 2
    if relative_path == "what.md":
        return -2
    return 0
