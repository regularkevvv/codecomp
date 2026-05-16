"""Background daemon for Codecomp ingest, distill, and lint cycles."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from codecomp.config import CodecompConfig, load_config
from codecomp.distill import distill_wiki
from codecomp.lint import agentic_lint_wiki
from codecomp.server import run_once
from codecomp.wiki import WikiRegistry


@dataclass(frozen=True)
class DaemonSettings:
    cwd: str
    provider: str = "all"
    ingest_interval: int = 60
    distill_interval: int = 600
    lint_interval: int = 3600
    ingest_limit: int = 200
    distill_limit: int = 50
    lint_iterations: int = 1
    model: str = "gpt-4.1-mini"


@dataclass
class DaemonState:
    running: bool
    pid: int | None
    started_at: str | None = None
    updated_at: str | None = None
    phase: str = "stopped"
    settings: dict[str, Any] = field(default_factory=dict)
    last_ingest: dict[str, Any] | None = None
    last_distill: dict[str, Any] | None = None
    last_lint: dict[str, Any] | None = None
    errors: list[dict[str, Any]] = field(default_factory=list)
    log_path: str | None = None


def start_daemon(config: CodecompConfig, settings: DaemonSettings) -> dict[str, Any]:
    config.ensure_dirs()
    current = daemon_status(config)
    if current.running and current.pid:
        return {
            "started": False,
            "reason": "already_running",
            "status": asdict(current),
        }

    log_path = _log_path(config)
    command = [
        sys.executable,
        "-m",
        "codecomp.daemon",
        "run",
        "--cwd",
        settings.cwd,
        "--provider",
        settings.provider,
        "--ingest-interval",
        str(settings.ingest_interval),
        "--distill-interval",
        str(settings.distill_interval),
        "--lint-interval",
        str(settings.lint_interval),
        "--ingest-limit",
        str(settings.ingest_limit),
        "--distill-limit",
        str(settings.distill_limit),
        "--lint-iterations",
        str(settings.lint_iterations),
        "--model",
        settings.model,
    ]
    with log_path.open("ab") as log_file:
        process = subprocess.Popen(
            command,
            cwd=settings.cwd,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    _pid_path(config).write_text(str(process.pid), encoding="utf-8")
    _write_state(
        config,
        DaemonState(
            running=True,
            pid=process.pid,
            started_at=_now(),
            updated_at=_now(),
            phase="starting",
            settings=asdict(settings),
            log_path=str(log_path),
        ),
    )
    return {"started": True, "pid": process.pid, "log_path": str(log_path)}


def stop_daemon(config: CodecompConfig, *, timeout: float = 10.0) -> dict[str, Any]:
    pid = _read_pid(config)
    if pid is None or not _pid_is_running(pid):
        _cleanup_pid(config)
        state = daemon_status(config)
        state.running = False
        state.phase = "stopped"
        state.updated_at = _now()
        _write_state(config, state)
        return {"stopped": False, "reason": "not_running"}

    os.kill(pid, signal.SIGTERM)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _pid_is_running(pid):
            break
        time.sleep(0.2)
    if _pid_is_running(pid):
        os.kill(pid, signal.SIGKILL)

    _cleanup_pid(config)
    state = daemon_status(config)
    state.running = False
    state.phase = "stopped"
    state.updated_at = _now()
    _write_state(config, state)
    return {"stopped": True, "pid": pid}


def daemon_status(config: CodecompConfig) -> DaemonState:
    state = _read_state(config)
    pid = _read_pid(config)
    running = bool(pid and _pid_is_running(pid))
    if state is None:
        return DaemonState(
            running=running,
            pid=pid if running else None,
            phase="running" if running else "stopped",
            log_path=str(_log_path(config)),
        )
    state.running = running
    state.pid = pid if running else None
    if not running and state.phase != "stopped":
        state.phase = "stale"
    state.log_path = state.log_path or str(_log_path(config))
    return state


def run_daemon(config: CodecompConfig, settings: DaemonSettings) -> None:
    config.ensure_dirs()
    stop_requested = False

    def handle_stop(_signum, _frame):
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    state = DaemonState(
        running=True,
        pid=os.getpid(),
        started_at=_now(),
        updated_at=_now(),
        phase="running",
        settings=asdict(settings),
        log_path=str(_log_path(config)),
    )
    _pid_path(config).write_text(str(os.getpid()), encoding="utf-8")
    _write_state(config, state)
    _log(config, "daemon started")

    next_ingest = 0.0
    next_distill = 0.0
    next_lint = 0.0
    while not stop_requested:
        now = time.time()
        if now >= next_ingest:
            _run_ingest_cycle(config, settings, state)
            next_ingest = now + settings.ingest_interval
        if now >= next_distill:
            _run_distill_cycle(config, settings, state)
            next_distill = now + settings.distill_interval
        if now >= next_lint:
            _run_lint_cycle(config, settings, state)
            next_lint = now + settings.lint_interval
        state.phase = "sleeping"
        state.updated_at = _now()
        _write_state(config, state)
        time.sleep(min(5, settings.ingest_interval, settings.distill_interval, settings.lint_interval))

    state.running = False
    state.phase = "stopped"
    state.updated_at = _now()
    _write_state(config, state)
    _cleanup_pid(config)
    _log(config, "daemon stopped")


def _run_ingest_cycle(config: CodecompConfig, settings: DaemonSettings, state: DaemonState) -> None:
    state.phase = "ingesting"
    state.updated_at = _now()
    _write_state(config, state)
    started = time.time()
    try:
        count = run_once(
            config,
            provider=settings.provider,
            cwd=settings.cwd,
            limit=settings.ingest_limit,
        )
        state.last_ingest = {
            "ok": True,
            "at": _now(),
            "duration_seconds": round(time.time() - started, 2),
            "count": count,
        }
        _log(config, f"ingest ok count={count}")
    except Exception as exc:
        _record_error(config, state, "ingest", exc)


def _run_distill_cycle(config: CodecompConfig, settings: DaemonSettings, state: DaemonState) -> None:
    state.phase = "distilling"
    state.updated_at = _now()
    _write_state(config, state)
    started = time.time()
    results = []
    try:
        for wiki_ref in _registered_wikis(config):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                results.append(
                    distill_wiki(
                        config,
                        wiki_ref=wiki_ref,
                        limit=settings.distill_limit,
                        model=settings.model,
                    )
                )
        state.last_distill = {
            "ok": True,
            "at": _now(),
            "duration_seconds": round(time.time() - started, 2),
            "wikis": len(results),
            "results": _compact_results(results),
        }
        _log(config, f"distill ok wikis={len(results)}")
    except Exception as exc:
        _record_error(config, state, "distill", exc)


def _run_lint_cycle(config: CodecompConfig, settings: DaemonSettings, state: DaemonState) -> None:
    state.phase = "linting"
    state.updated_at = _now()
    _write_state(config, state)
    started = time.time()
    results = []
    try:
        for wiki_ref in _registered_wikis(config):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                results.append(
                    agentic_lint_wiki(
                        config,
                        wiki_ref,
                        model=settings.model,
                        max_iterations=settings.lint_iterations,
                    ).to_dict()
                )
        state.last_lint = {
            "ok": True,
            "at": _now(),
            "duration_seconds": round(time.time() - started, 2),
            "wikis": len(results),
            "results": _compact_results(results),
        }
        _log(config, f"lint ok wikis={len(results)}")
    except Exception as exc:
        _record_error(config, state, "lint", exc)


def _registered_wikis(config: CodecompConfig) -> list[str]:
    return [record.ref for record in WikiRegistry(config).list()]


def _compact_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    compact = []
    for result in results:
        compact.append(
            {
                "wiki": result.get("wiki"),
                "cognee_status": result.get("cognee_status"),
                "cognee_error": result.get("cognee_error"),
                "marked_distilled": result.get("marked_distilled"),
                "actions": len(result.get("actions") or []),
                "applied": len(result.get("applied") or []),
            }
        )
    return compact


def _record_error(config: CodecompConfig, state: DaemonState, phase: str, exc: Exception) -> None:
    error = {"phase": phase, "at": _now(), "error": str(exc)}
    state.errors = [*state.errors[-19:], error]
    state.updated_at = _now()
    _write_state(config, state)
    _log(config, f"{phase} failed: {exc}")


def _pid_is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _read_pid(config: CodecompConfig) -> int | None:
    path = _pid_path(config)
    if not path.exists():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def _cleanup_pid(config: CodecompConfig) -> None:
    with contextlib.suppress(FileNotFoundError):
        _pid_path(config).unlink()


def _read_state(config: CodecompConfig) -> DaemonState | None:
    path = _status_path(config)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return DaemonState(**data)
    except Exception:
        return None


def _write_state(config: CodecompConfig, state: DaemonState) -> None:
    config.ensure_dirs()
    _status_path(config).write_text(json.dumps(asdict(state), indent=2, default=str), encoding="utf-8")


def _log(config: CodecompConfig, message: str) -> None:
    config.ensure_dirs()
    with _log_path(config).open("a", encoding="utf-8") as handle:
        handle.write(f"{_now()} {message}\n")


def _pid_path(config: CodecompConfig) -> Path:
    return config.state_dir / "daemon.pid"


def _status_path(config: CodecompConfig) -> Path:
    return config.state_dir / "daemon.status.json"


def _log_path(config: CodecompConfig) -> Path:
    return config.state_dir / "daemon.log"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m codecomp.daemon")
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser("run")
    run.add_argument("--cwd", required=True)
    run.add_argument("--provider", default="all")
    run.add_argument("--ingest-interval", type=int, default=60)
    run.add_argument("--distill-interval", type=int, default=600)
    run.add_argument("--lint-interval", type=int, default=3600)
    run.add_argument("--ingest-limit", type=int, default=200)
    run.add_argument("--distill-limit", type=int, default=50)
    run.add_argument("--lint-iterations", type=int, default=1)
    run.add_argument("--model", default="gpt-4.1-mini")
    args = parser.parse_args(argv)
    if args.command == "run":
        run_daemon(load_config(), _settings_from_args(args))
        return 0
    return 1


def _settings_from_args(args) -> DaemonSettings:
    return DaemonSettings(
        cwd=args.cwd,
        provider=args.provider,
        ingest_interval=args.ingest_interval,
        distill_interval=args.distill_interval,
        lint_interval=args.lint_interval,
        ingest_limit=args.ingest_limit,
        distill_limit=args.distill_limit,
        lint_iterations=args.lint_iterations,
        model=args.model,
    )


if __name__ == "__main__":
    raise SystemExit(main())
