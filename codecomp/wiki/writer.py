"""Write distilled knowledge into markdown wiki artifacts."""

from __future__ import annotations

from datetime import UTC, datetime
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from codecomp.config import CodecompConfig
from codecomp.wiki.files import ensure_wiki_files, wiki_path


WikiWriteOperation = Literal["append", "create", "update"]


@dataclass(frozen=True)
class WikiWrite:
    wiki_ref: str
    page_path: str
    operation: WikiWriteOperation
    markdown: str
    source_memory_ids: list[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def apply_wiki_writes(config: CodecompConfig, writes: list[WikiWrite]) -> list[dict[str, str]]:
    results = []
    for write in writes:
        results.append(_apply_wiki_write(config, write))
    return results


def _apply_wiki_write(config: CodecompConfig, write: WikiWrite) -> dict[str, str]:
    root = ensure_wiki_files(config.wikis_dir, write.wiki_ref)
    page = _safe_page_path(root, write.page_path)
    log = root / "log.md"
    index = root / "index.md"
    timestamp = datetime.now(UTC).isoformat()

    body = write.markdown.strip()
    if write.source_memory_ids:
        body += "\n\n### Source Memory IDs\n\n"
        body += "\n".join(f"- `{memory_id}`" for memory_id in write.source_memory_ids)
    if write.reason:
        body += f"\n\n### Write Reason\n\n{write.reason.strip()}\n"

    if write.operation == "update":
        page.write_text(body + "\n", encoding="utf-8")
    else:
        with page.open("a", encoding="utf-8") as handle:
            if page.stat().st_size == 0:
                handle.write(f"# {_title_from_page(page)}\n\n")
            handle.write(f"\n\n## Distillation Update: {timestamp}\n\n{body}\n")

    _append_log(log, timestamp, write, page.relative_to(root))
    _ensure_index_link(index, page.relative_to(root))

    return {
        "wiki": write.wiki_ref,
        "page": str(page),
        "log": str(log),
        "index": str(index),
    }


def write_distillation(
    config: CodecompConfig,
    *,
    wiki_ref: str,
    markdown: str,
    memory_ids: list[str],
) -> dict[str, str]:
    # Backwards-compatible helper for older callers/tests.
    result = apply_wiki_writes(
        config,
        [
            WikiWrite(
                wiki_ref=wiki_ref,
                page_path="pages/overview.md",
                operation="append",
                markdown=markdown,
                source_memory_ids=memory_ids,
                reason="Legacy distillation write.",
            )
        ],
    )[0]
    return {"page": result["page"], "log": result["log"], "index": result["index"]}


def _safe_page_path(root: Path, page_path: str) -> Path:
    candidate = Path(page_path.strip())
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"Unsafe wiki page path: {page_path}")
    if candidate.suffix != ".md":
        candidate = candidate.with_suffix(".md")
    if not str(candidate).startswith("pages/") and candidate.name not in {"what.md", "index.md", "log.md"}:
        candidate = Path("pages") / candidate
    path = root / candidate
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _append_log(log: Path, timestamp: str, write: WikiWrite, relative_page: Path) -> None:
    with log.open("a", encoding="utf-8") as handle:
        handle.write(
            f"## [{timestamp[:10]}] distill | {write.wiki_ref} | {relative_page}\n\n"
        )
        handle.write(f"- Operation: `{write.operation}`\n")
        handle.write(f"- Source memories: {len(write.source_memory_ids)}\n")
        if write.reason:
            handle.write(f"- Reason: {write.reason.strip()}\n")
        handle.write("\n")


def _ensure_index_link(index: Path, relative_page: Path) -> None:
    text = index.read_text(encoding="utf-8") if index.exists() else ""
    title = _title_from_page(relative_page)
    link = f"- [{title}]({relative_page})"
    if link in text:
        return
    if not text.endswith("\n"):
        text += "\n"
    index.write_text(text + f"{link}\n", encoding="utf-8")


def _title_from_page(path: Path) -> str:
    return path.stem.replace("-", " ").replace("_", " ").title()
