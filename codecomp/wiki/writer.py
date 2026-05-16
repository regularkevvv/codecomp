"""Write distilled knowledge into markdown wiki artifacts."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from codecomp.config import CodecompConfig
from codecomp.wiki.files import ensure_wiki_files, wiki_path


def write_distillation(
    config: CodecompConfig,
    *,
    wiki_ref: str,
    markdown: str,
    memory_ids: list[str],
) -> dict[str, str]:
    root = ensure_wiki_files(config.wikis_dir, wiki_ref)
    page = root / "pages" / "distilled.md"
    log = root / "log.md"
    index = root / "index.md"
    timestamp = datetime.now(UTC).isoformat()

    entry = f"\n\n## Distillation Run: {timestamp}\n\n{markdown.strip()}\n"
    entry += "\n### Source Memory IDs\n\n"
    entry += "\n".join(f"- `{memory_id}`" for memory_id in memory_ids)
    entry += "\n"

    with page.open("a", encoding="utf-8") as handle:
        if page.stat().st_size == 0:
            handle.write(f"# {wiki_ref} Distilled Knowledge\n")
        handle.write(entry)

    with log.open("a", encoding="utf-8") as handle:
        handle.write(
            f"## [{timestamp[:10]}] distill | {wiki_ref} | {len(memory_ids)} memories\n\n"
        )
        handle.write(f"- Page: `pages/distilled.md`\n")
        handle.write(f"- Source memories: {len(memory_ids)}\n\n")

    _ensure_index_link(index)

    return {
        "root": str(root),
        "page": str(page),
        "log": str(log),
        "index": str(index),
    }


def _ensure_index_link(index: Path) -> None:
    text = index.read_text(encoding="utf-8") if index.exists() else ""
    link = "- [Distilled Knowledge](pages/distilled.md)"
    if link in text:
        return
    if not text.endswith("\n"):
        text += "\n"
    index.write_text(text + f"{link}\n", encoding="utf-8")
