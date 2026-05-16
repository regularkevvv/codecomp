"""Markdown wiki filesystem layout."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Iterator


SUPER_WIKI = "super::"


def wiki_parts(wiki_ref: str) -> list[str]:
    normalized = wiki_ref.strip()
    if normalized == SUPER_WIKI:
        return ["super"]
    return [part for part in normalized.split("::") if part]


def wiki_path(wikis_dir: Path, wiki_ref: str) -> Path:
    path = wikis_dir
    for part in wiki_parts(wiki_ref):
        path = path / part
    return path


def ensure_wiki_files(wikis_dir: Path, wiki_ref: str) -> Path:
    root = wiki_path(wikis_dir, wiki_ref)
    pages = root / "pages"
    pages.mkdir(parents=True, exist_ok=True)

    _write_if_missing(root / "what.md", _what_template(wiki_ref))
    _write_if_missing(root / "index.md", _index_template(wiki_ref))
    _write_if_missing(root / "log.md", f"# {wiki_ref} Log\n\n")
    _write_if_missing(root / "pages" / "overview.md", _overview_template(wiki_ref))
    return root


def iter_wiki_markdown(wikis_dir: Path, wiki_ref: str) -> Iterator[Path]:
    """Yield markdown pages owned by exactly one wiki.

    Child wikis are stored in nested folders, so a plain recursive walk from a
    parent wiki would accidentally include child wiki pages. A wiki owns its
    root markdown files and everything under its `pages/` directory.
    """

    root = wiki_path(wikis_dir, wiki_ref)
    if not root.exists():
        return
    for path in sorted(root.glob("*.md")):
        yield path
    pages = root / "pages"
    if pages.exists():
        yield from sorted(pages.rglob("*.md"))


def _write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.write_text(content, encoding="utf-8")


def _what_template(wiki_ref: str) -> str:
    if wiki_ref == SUPER_WIKI:
        scope = (
            "Global companion wiki. Learn durable user preferences, recurring "
            "workflows, cross-tool conventions, and high-confidence facts across all sessions."
        )
    else:
        scope = (
            "User-defined wiki. Maintain durable knowledge for this wiki's declared "
            "scope, roots, and related sessions."
        )

    return f"""# What: {wiki_ref}

## Scope

{scope}

## Ingest Rules

- Preserve raw memories in Redis; do not rewrite source transcripts.
- Promote only durable facts, preferences, workflows, conventions, and recurring corrections.
- Keep source memory IDs or source paths attached to important claims.

## Query Rules

- Prefer this wiki's specific knowledge before broader parent wikis.
- Mention uncertainty when evidence is sparse or contradictory.
- Use raw memory lookup when the markdown wiki does not contain enough evidence.

## Lint Rules

- Deduplicate repeated claims.
- Resolve contradictions with source evidence.
- Mark stale claims as superseded instead of silently deleting useful history.
- Keep `index.md` and `log.md` current after edits.
"""


def _index_template(wiki_ref: str) -> str:
    return f"""# {wiki_ref} Index

## Pages

- [Overview](pages/overview.md)

## Query Hints

- Ask for preferences, project conventions, workflows, repeated fixes, and unresolved contradictions.
"""


def _overview_template(wiki_ref: str) -> str:
    return f"""# {wiki_ref} Overview

This page is maintained by Codecomp distillation runs.
"""
