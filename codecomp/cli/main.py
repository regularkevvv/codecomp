"""Codecomp CLI."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
from redis.exceptions import RedisError

from codecomp.ask import answer_text, ask_wiki, compact_ask_result
from codecomp.config import load_config
from codecomp.daemon import DaemonSettings, daemon_status, start_daemon, stop_daemon
from codecomp.distill import distill_wiki
from codecomp.ingest.cursor import IngestionCursorStore
from codecomp.lint import agentic_lint_wiki, lint_wiki
from codecomp.reset import reset_memory
from codecomp.server import run_once
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki import WikiRegistry
from codecomp.wiki.files import WikiProfile, wiki_path
from codecomp.wiki.search import search_wiki_files


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config()

    if args.command == "init":
        config.ensure_dirs()
        record = WikiRegistry(config).init()
        print(f"Initialized Codecomp at {config.home}")
        print(f"Created wiki: {record.ref}")
        print(f"Redis URL: {config.redis.url}")
        return 0

    if args.command == "wiki":
        registry = WikiRegistry(config)
        if args.wiki_command == "create":
            profile = _wiki_profile_from_args(args)
            record = registry.create(
                args.ref,
                root=args.root,
                description=args.description or profile.purpose,
                profile=profile,
            )
            print(json.dumps(_wiki_create_payload(config, record.ref, record.__dict__), indent=2, default=str))
            return 0
        if args.wiki_command == "active":
            cwd = args.cwd or str(Path.cwd())
            print(json.dumps([record.__dict__ for record in registry.active_for_cwd(cwd)], indent=2, default=str))
            return 0
        if args.wiki_command == "list":
            print(json.dumps([record.__dict__ for record in registry.list()], indent=2, default=str))
            return 0

    if args.command == "ingest":
        if args.provider == "all" and args.root:
            parser.error("--root can only be used with a single --provider")
        count = run_once(
            config,
            provider=args.provider,
            root=Path(args.root).expanduser() if args.root else None,
            cwd=args.cwd or str(Path.cwd()),
            limit=args.limit,
        )
        print(f"Ingested {count} normalized memories into Redis")
        return 0

    if args.command == "search":
        if args.search_command == "raw":
            store = RedisRawMemoryStore(config.redis)
            results = store.search(args.query, wiki=args.wiki, provider=args.provider, limit=args.limit)
            print(json.dumps([memory.to_dict() for memory in results], indent=2, default=str))
            return 0
        if args.search_command == "wiki":
            registry = WikiRegistry(config)
            active = [record.ref for record in registry.active_for_cwd(args.cwd or str(Path.cwd()))]
            wikis = [args.wiki] if args.wiki else active
            results = search_wiki_files(config, args.query, wikis=wikis, limit=args.limit)
            print(json.dumps([result.__dict__ for result in results], indent=2, default=str))
            return 0

    if args.command == "ask":
        registry = WikiRegistry(config)
        wiki_refs = [args.wiki] if args.wiki else [
            record.ref for record in registry.active_for_cwd(args.cwd or str(Path.cwd()))
        ]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            results = [
                ask_wiki(config, query=args.query, wiki_ref=wiki_ref, top_k=args.top_k)
                for wiki_ref in wiki_refs
            ]
        if args.verbose:
            print(json.dumps([result.__dict__ for result in results], indent=2, default=str))
        elif args.json:
            print(json.dumps([compact_ask_result(result) for result in results], indent=2, default=str))
        else:
            print(_format_ask_text(results))
        return 0

    if args.command == "lint":
        registry = WikiRegistry(config)
        if args.wiki:
            wiki_refs = [args.wiki]
        else:
            wiki_refs = [record.ref for record in registry.active_for_cwd(args.cwd or str(Path.cwd()))]
        if args.deterministic:
            proposals = []
            for wiki_ref in wiki_refs:
                proposals.extend(proposal.to_dict() for proposal in lint_wiki(config, wiki_ref))
            print(json.dumps(proposals, indent=2, default=str))
            return 0

        def run_agentic_lint():
            return [
                agentic_lint_wiki(
                    config,
                    wiki_ref,
                    model=args.model,
                    max_iterations=args.max_iterations,
                    dry_run=args.dry_run,
                ).to_dict()
                for wiki_ref in wiki_refs
            ]

        if args.verbose:
            results = run_agentic_lint()
        else:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                results = run_agentic_lint()
        print(json.dumps(results, indent=2, default=str))
        return 0

    if args.command == "distill":
        registry = WikiRegistry(config)
        wiki_refs = [args.wiki] if args.wiki else [
            record.ref for record in registry.active_for_cwd(args.cwd or str(Path.cwd()))
        ]
        results = [
            distill_wiki(config, wiki_ref=wiki_ref, limit=args.limit, model=args.model)
            for wiki_ref in wiki_refs
        ]
        print(json.dumps(results, indent=2, default=str))
        return 0

    if args.command == "status":
        registry = WikiRegistry(config)
        store = RedisRawMemoryStore(config.redis)
        try:
            redis_ok = store.ping()
            redis_error = None
            redis_stats = store.stats()
        except RedisError as exc:
            redis_ok = False
            redis_error = str(exc)
            redis_stats = {}

        payload = {
            "home": str(config.home),
            "wikis_dir": str(config.wikis_dir),
            "raw_dir": str(config.raw_dir),
            "state_dir": str(config.state_dir),
            "redis": {
                "url": config.redis.url,
                "instance": config.redis.instance_id,
                "ok": redis_ok,
                "error": redis_error,
                "stats": redis_stats,
            },
            "wikis": [record.__dict__ for record in registry.list()],
            "ingestion_cursors": [
                record.__dict__ for record in IngestionCursorStore(config.ingestion_cursors_path).all()
            ],
        }
        print(json.dumps(payload, indent=2, default=str))
        return 0

    if args.command == "reset-memory":
        if not args.yes:
            parser.error("reset-memory is destructive; rerun with --yes to confirm")
        result = reset_memory(config)
        print(json.dumps(result.__dict__, indent=2, default=str))
        return 0

    if args.command == "daemon":
        if args.daemon_command == "start":
            result = start_daemon(
                config,
                DaemonSettings(
                    cwd=str(Path(args.cwd or Path.cwd()).expanduser().resolve()),
                    provider=args.provider,
                    ingest_interval=args.ingest_interval,
                    distill_interval=args.distill_interval,
                    lint_interval=args.lint_interval,
                    ingest_limit=args.ingest_limit,
                    distill_limit=args.distill_limit,
                    lint_iterations=args.lint_iterations,
                    model=args.model,
                ),
            )
            print(json.dumps(result, indent=2, default=str))
            return 0
        if args.daemon_command == "status":
            print(json.dumps(daemon_status(config).__dict__, indent=2, default=str))
            return 0
        if args.daemon_command == "stop":
            print(json.dumps(stop_daemon(config), indent=2, default=str))
            return 0

    if args.command == "serve":
        if args.provider == "all" and args.root:
            parser.error("--root can only be used with a single --provider")
        ingested = run_once(
            config,
            provider=args.provider,
            root=Path(args.root).expanduser() if args.root else None,
            cwd=args.cwd or str(Path.cwd()),
            limit=args.limit,
        )
        payload = {"ingested": ingested, "distill": []}
        if args.distill:
            registry = WikiRegistry(config)
            wiki_refs = [record.ref for record in registry.list()]
            payload["distill"] = [
                distill_wiki(
                    config,
                    wiki_ref=wiki_ref,
                    limit=args.distill_limit,
                    model=args.model,
                )
                for wiki_ref in wiki_refs
            ]
        print(json.dumps(payload, indent=2, default=str))
        return 0

    parser.print_help()
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="codecomp")
    subcommands = parser.add_subparsers(dest="command")

    subcommands.add_parser("init", help="Initialize ~/.codecomp and the super:: wiki")

    wiki = subcommands.add_parser("wiki", help="Manage wiki registry")
    wiki_subcommands = wiki.add_subparsers(dest="wiki_command", required=True)
    wiki_create = wiki_subcommands.add_parser("create", help="Create or update a wiki")
    wiki_create.add_argument("ref", help="Wiki ref, e.g. coding::codecomp")
    wiki_create.add_argument("--root", help="Filesystem root that activates this wiki")
    wiki_create.add_argument("--description", help="Human-readable wiki description")
    wiki_create.add_argument("--interactive", action="store_true", help="Prompt for what.md fields")
    wiki_create.add_argument("--purpose", help="Purpose to place in what.md")
    wiki_create.add_argument("--scope", help="Scope to place in what.md")
    wiki_create.add_argument("--include", action="append", default=[], help="Topic to include; repeatable")
    wiki_create.add_argument("--exclude", action="append", default=[], help="Topic to exclude; repeatable")
    wiki_create.add_argument(
        "--preferred-page",
        action="append",
        default=[],
        help="Preferred wiki page path; repeatable",
    )
    wiki_active = wiki_subcommands.add_parser("active", help="Show active wikis for a cwd")
    wiki_active.add_argument("--cwd")
    wiki_subcommands.add_parser("list", help="List registered wikis")

    ingest = subcommands.add_parser("ingest", help="Scan provider history into Redis")
    ingest.add_argument("--provider", default="all", choices=["all", "claude", "codex", "cursor", "opencode"])
    ingest.add_argument("--root", help="Override source root for a single provider")
    ingest.add_argument("--cwd", help="Fallback CWD if a provider record has no project context")
    ingest.add_argument("--limit", type=int, help="Maximum normalized events to ingest")

    search = subcommands.add_parser("search", help="Search raw memories or wiki markdown")
    search_subcommands = search.add_subparsers(dest="search_command", required=True)
    raw = search_subcommands.add_parser("raw", help="Search normalized raw memories in Redis")
    raw.add_argument("query")
    raw.add_argument("--wiki")
    raw.add_argument("--provider")
    raw.add_argument("--limit", type=int, default=10)
    wiki_search = search_subcommands.add_parser("wiki", help="Search active wiki markdown")
    wiki_search.add_argument("query")
    wiki_search.add_argument("--wiki")
    wiki_search.add_argument("--cwd")
    wiki_search.add_argument("--limit", type=int, default=10)

    ask = subcommands.add_parser("ask", help="Ask a question using Cognee retrieval first")
    ask.add_argument("query")
    ask.add_argument("--wiki")
    ask.add_argument("--cwd")
    ask.add_argument("--top-k", type=int, default=5)
    ask.add_argument("--json", action="store_true", help="Return compact JSON with evidence counts")
    ask.add_argument("--verbose", action="store_true", help="Return full JSON with wiki/raw evidence")

    lint = subcommands.add_parser("lint", help="Agentically clean active wiki memory")
    lint.add_argument("--wiki")
    lint.add_argument("--cwd")
    lint.add_argument("--model", default="gpt-4.1-mini", help="OpenAI model for lint cleanup")
    lint.add_argument("--max-iterations", type=int, default=2, help="Maximum cleanup loops per wiki")
    lint.add_argument("--dry-run", action="store_true", help="Plan cleanup actions without applying them")
    lint.add_argument("--verbose", action="store_true", help="Show Cognee/OpenAI diagnostic logs")
    lint.add_argument(
        "--deterministic",
        action="store_true",
        help="Run only fast deterministic structural checks without Cognee/LLM cleanup",
    )

    distill = subcommands.add_parser("distill", help="Promote pending Redis memories into Cognee and wiki markdown")
    distill.add_argument("--wiki", help="Wiki ref to distill, e.g. opensource::codecomp")
    distill.add_argument("--cwd", help="Resolve active wikis from this CWD when --wiki is omitted")
    distill.add_argument("--limit", type=int, default=25, help="Maximum pending memories per wiki")
    distill.add_argument("--model", default="gpt-4.1-mini", help="OpenAI model for distillation")

    subcommands.add_parser("status", help="Check storage paths, Redis, wikis, and ingestion cursors")

    reset = subcommands.add_parser("reset-memory", help="Delete Codecomp runtime memory and Redis keys")
    reset.add_argument("--yes", action="store_true", help="Confirm destructive reset")

    daemon = subcommands.add_parser("daemon", help="Manage the background memory daemon")
    daemon_subcommands = daemon.add_subparsers(dest="daemon_command", required=True)
    daemon_start = daemon_subcommands.add_parser("start", help="Start background ingest/distill/lint loop")
    daemon_start.add_argument("--cwd", help="Working directory used to resolve active wikis")
    daemon_start.add_argument("--provider", default="all", choices=["all", "claude", "codex", "cursor", "opencode"])
    daemon_start.add_argument("--ingest-interval", type=int, default=60, help="Seconds between ingest cycles")
    daemon_start.add_argument("--distill-interval", type=int, default=600, help="Seconds between distill cycles")
    daemon_start.add_argument("--lint-interval", type=int, default=3600, help="Seconds between lint cycles")
    daemon_start.add_argument("--ingest-limit", type=int, default=200, help="Maximum memories per ingest cycle")
    daemon_start.add_argument("--distill-limit", type=int, default=50, help="Maximum memories per wiki distill cycle")
    daemon_start.add_argument("--lint-iterations", type=int, default=1, help="Maximum agentic lint loops per wiki")
    daemon_start.add_argument("--model", default="gpt-4.1-mini", help="OpenAI model for distill/lint")
    daemon_subcommands.add_parser("status", help="Show daemon pid, phase, last runs, and log path")
    daemon_subcommands.add_parser("stop", help="Stop the background daemon")

    serve = subcommands.add_parser("serve", help="Run server orchestration")
    serve.add_argument("--provider", default="all", choices=["all", "claude", "codex", "cursor", "opencode"])
    serve.add_argument("--root", help="Override source root for a single provider")
    serve.add_argument("--cwd", help="Fallback CWD if a provider record has no project context")
    serve.add_argument("--limit", type=int, help="Maximum normalized events to ingest")
    serve.add_argument("--distill", action="store_true", help="After ingesting, distill pending memories")
    serve.add_argument("--distill-limit", type=int, default=25, help="Maximum pending memories per wiki")
    serve.add_argument("--model", default="gpt-4.1-mini", help="OpenAI model for distillation")

    return parser


def _wiki_create_payload(config, ref: str, record: dict) -> dict:
    root = wiki_path(config.wikis_dir, ref)
    return {
        **record,
        "paths": {
            "root": str(root),
            "instructions": str(root / "what.md"),
            "index": str(root / "index.md"),
            "log": str(root / "log.md"),
            "pages": str(root / "pages"),
        },
    }


def _format_ask_text(results) -> str:
    chunks = []
    for result in results:
        header = f"[{result.wiki}]"
        body = answer_text(result.answer).strip() or "(no answer)"
        evidence = f"Evidence: {len(result.wiki_hits)} wiki hits, {len(result.raw_hits)} raw hits"
        if result.cognee_error:
            evidence += f"; Cognee error: {result.cognee_error}"
        chunks.append(f"{header}\n{body}\n\n{evidence}")
    return "\n\n---\n\n".join(chunks)


def _wiki_profile_from_args(args) -> WikiProfile:
    if not args.interactive:
        return WikiProfile(
            purpose=args.purpose or "",
            scope=args.scope or "",
            include=args.include or [],
            exclude=args.exclude or [],
            preferred_pages=args.preferred_page or [],
        )

    print(f"Configuring wiki `{args.ref}`. Leave a field blank to use defaults.")
    purpose = args.purpose or input("Purpose: ").strip()
    scope = args.scope or input("Scope: ").strip()
    include = args.include or _split_prompt("Include topics (comma separated): ")
    exclude = args.exclude or _split_prompt("Exclude topics (comma separated): ")
    preferred_pages = args.preferred_page or _split_prompt(
        "Preferred pages (comma separated, e.g. pages/architecture.md): "
    )
    return WikiProfile(
        purpose=purpose,
        scope=scope,
        include=include,
        exclude=exclude,
        preferred_pages=preferred_pages,
    )


def _split_prompt(prompt: str) -> list[str]:
    value = input(prompt).strip()
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


if __name__ == "__main__":
    raise SystemExit(main())
