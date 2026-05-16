"""Markdown wiki filesystem layout."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path


SUPER_WIKI = "super::"


@dataclass(frozen=True)
class WikiProfile:
    purpose: str = ""
    scope: str = ""
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    preferred_pages: list[str] = field(default_factory=list)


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


def ensure_wiki_files(wikis_dir: Path, wiki_ref: str, profile: WikiProfile | None = None) -> Path:
    root = wiki_path(wikis_dir, wiki_ref)
    pages = root / "pages"
    pages.mkdir(parents=True, exist_ok=True)

    _write_if_missing(root / "what.md", _what_template(wiki_ref, profile or WikiProfile()))
    _write_if_missing(root / "index.md", _index_template(wiki_ref))
    _write_if_missing(root / "log.md", f"# {wiki_ref} Log\n\n")
    _write_if_missing(root / "pages" / "overview.md", _overview_template(wiki_ref))
    for page in (profile or WikiProfile()).preferred_pages:
        normalized = _page_path(page)
        _write_if_missing(root / normalized, f"# {_title_from_page(normalized)}\n\n")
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


def _what_template(wiki_ref: str, profile: WikiProfile) -> str:
    if wiki_ref == SUPER_WIKI:
        default_purpose = (
            "Maintain a very compact global companion memory across all sessions."
        )
        default_scope = (
            "Global companion wiki. Learn durable user preferences, recurring "
            "workflows, cross-tool conventions, and high-confidence facts across all sessions."
        )
    else:
        default_purpose = "Maintain durable knowledge for this wiki."
        default_scope = (
            "User-defined wiki. Maintain durable knowledge for this wiki's declared "
            "scope, roots, and related sessions."
        )
    purpose = profile.purpose or default_purpose
    scope = profile.scope or default_scope
    include = profile.include or ["Durable facts", "Preferences", "Workflows", "Conventions"]
    exclude = profile.exclude or ["Raw transcript dumps", "One-off noise", "Low-confidence guesses"]
    preferred_pages = profile.preferred_pages or _default_pages(wiki_ref)

    return f"""# What: {wiki_ref}

## Purpose

{purpose}

## Scope

{scope}

## Include

{_markdown_list(include)}

## Exclude

{_markdown_list(exclude)}

## Preferred Pages

{_markdown_list(preferred_pages)}

## Ingest Rules

- Preserve raw memories in Redis; do not rewrite source transcripts.
- Promote only durable facts, preferences, workflows, conventions, and recurring corrections.
- Keep source memory IDs or source paths attached to important claims.

## Distillation Rules

- Write knowledge to the most specific wiki where it belongs.
- Use parent wikis only for reusable patterns that apply beyond one project.
- Use `super::` only for durable user preferences and a brief current-focus note.
- Prefer updating topic pages over creating a catch-all page.
- Keep source memory IDs attached to claims when possible.

## Parent Promotion Rules

- Promote to parent wikis when the memory teaches a reusable pattern.
- Do not promote project-only implementation details to parent wikis.
- Promote to `super::` sparingly and keep entries short.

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


def _markdown_list(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def _default_pages(wiki_ref: str) -> list[str]:
    if wiki_ref == SUPER_WIKI:
        return ["pages/recent-focus.md", "pages/preferences.md", "pages/workflows.md"]
    return [
        "pages/overview.md",
        "pages/architecture.md",
        "pages/workflows.md",
        "pages/preferences.md",
        "pages/open-questions.md",
    ]


def _page_path(page: str) -> Path:
    path = Path(page.strip())
    if path.suffix != ".md":
        path = path.with_suffix(".md")
    if not str(path).startswith("pages/") and path.name not in {"what.md", "index.md", "log.md"}:
        path = Path("pages") / path
    return path


def _title_from_page(path: Path) -> str:
    return path.stem.replace("-", " ").replace("_", " ").title()
