"""Small local markdown search for wiki pages."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from codecomp.config import CodecompConfig
from codecomp.wiki.files import iter_wiki_markdown, wiki_path


@dataclass(frozen=True)
class WikiSearchResult:
    wiki: str
    path: str
    excerpt: str


def search_wiki_files(
    config: CodecompConfig,
    query: str,
    *,
    wikis: list[str],
    limit: int = 10,
) -> list[WikiSearchResult]:
    needle = query.casefold()
    results: list[WikiSearchResult] = []
    for wiki in wikis:
        root = wiki_path(config.wikis_dir, wiki)
        if not root.exists():
            continue
        for path in iter_wiki_markdown(config.wikis_dir, wiki):
            text = path.read_text(encoding="utf-8")
            if needle not in text.casefold():
                continue
            results.append(
                WikiSearchResult(
                    wiki=wiki,
                    path=str(path.relative_to(root)),
                    excerpt=_excerpt(text, needle),
                )
            )
            if len(results) >= limit:
                return results
    return results


def _excerpt(text: str, needle: str) -> str:
    folded = text.casefold()
    idx = folded.find(needle)
    if idx < 0:
        return text[:240]
    start = max(0, idx - 120)
    end = min(len(text), idx + len(needle) + 120)
    return text[start:end].strip()
