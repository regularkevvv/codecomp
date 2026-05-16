"""Provider path/context inference helpers."""

from __future__ import annotations

from pathlib import Path


def infer_cwd_from_source_path(provider: str, source_path: Path) -> str | None:
    """Infer a workspace path from provider storage layout.

    Claude and Cursor both store project transcripts under a folder whose name
    encodes the workspace path, e.g. `Users-kevincastrososa-dev-opensource-codecomp`.
    We use this only when the transcript line itself does not include `cwd`.
    """

    if provider not in {"claude", "cursor"}:
        return None

    parts = source_path.expanduser().parts
    if "projects" not in parts:
        return None
    idx = parts.index("projects")
    if idx + 1 >= len(parts):
        return None
    return decode_project_folder(parts[idx + 1])


def decode_project_folder(project_folder: str) -> str | None:
    if not project_folder:
        return None

    direct_path = Path(project_folder)
    if direct_path.is_absolute():
        return str(direct_path)

    pieces = [piece for piece in project_folder.split("-") if piece]
    if not pieces:
        return None

    candidate = Path("/") / Path(*pieces)
    return str(candidate)
