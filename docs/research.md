# Research Notes: Developer Session Working Memory

## Goal

Build a working-memory system for developer-agent sessions across Claude Code, Codex, Cursor, OpenCode, and future tools. The system should use Cognee for graph/vector memory, borrow Letta Code's durable preference-learning patterns, and implement Karpathy's LLM wiki pattern so knowledge compounds into maintained markdown artifacts instead of being re-derived from raw transcripts on every query.

## Source Material

- `~/dev/codesamples/cognee`
  - Primary memory substrate candidate.
  - Relevant modules: `remember`, `recall`, `improve`, `memify`, `global_context_index`, session cache, skills, skill improvement.
- `~/dev/codesamples/letta-code`
  - Main inspiration for durable developer preferences.
  - Relevant modules: git-backed memory filesystem, reflection transcript pipeline, memory tools, system prompt recompilation.
- `~/dev/codesamples/codex`
  - Codex session format and persistence reference.
  - Relevant modules: rollout recorder, session index, rollout policy, protocol session metadata.
- `~/dev/codesamples/opencode`
  - OpenCode storage reference.
  - Relevant modules: XDG storage, session/message/part tables, session message schemas.
- Karpathy LLM Wiki gist
  - Pattern: raw immutable sources, LLM-maintained markdown wiki, schema/instructions document, ingest/query/lint operations, `index.md`, `log.md`.

## Key Patterns From Cognee

Cognee already has the right building blocks for a developer memory backend:

- `remember()` accepts both raw blobs and typed memory entries. The typed entries are especially relevant: `QAEntry`, `TraceEntry`, `FeedbackEntry`, and `SkillRunEntry`.
- Session cache and graph memory are intentionally separate. Session memory is fast and local to a conversation; graph memory is permanent and queryable.
- `improve(session_ids=[...])` bridges cached sessions into the permanent graph by applying feedback weights, persisting Q&A, persisting trace feedback, running graph enrichment, optionally building a global context index, then syncing graph knowledge back into session cache.
- The global context index is a hierarchical summary layer over `TextSummary` nodes. It clusters text summaries into bucket summaries, creates a root summary, stores `SUMMARIZED_IN` edges, and can prepend retrieval context with:
  - `World summary`
  - `Relevant areas`
- Cognee's skill learning loop is a good template for preference learning:
  - Ingest `SKILL.md` files as graph-backed `Skill` nodes.
  - Record `SkillRunEntry` outcomes with success scores, tool traces, and error evidence.
  - Generate `SkillImprovementProposal` records from failed/low-scoring runs.
  - Apply proposals only after explicit review.

Implication for this project: use Cognee as the graph/vector execution layer, but do not expose raw Cognee concepts as the product model. Normalize all tool transcripts into a developer-session event model first, then feed selected artifacts into Cognee.

## Key Patterns From Letta Code

Letta Code's strongest idea is not just "memory", but a durable memory filesystem:

- Memory lives in a git repo under an agent-scoped directory, roughly `~/.letta/agents/{agent_id}/memory`.
- Files under `system/` are projected back into the parent agent's system prompt. Other files can exist as external memory and skills.
- Every memory file is markdown with required frontmatter, especially `description`.
- Memory writes are first-class tools:
  - `memory` supports create, replace, insert, delete, rename, and description updates.
  - `memory_apply_patch` supports patch-style bulk edits constrained to the memory directory.
  - Writes are committed and synced through git, giving audit history and conflict handling.
- `/remember` is handled by injecting a system reminder into the primary agent. It asks the agent to identify what to remember, choose/create the right memory block, update it, and briefly confirm.
- Automatic reflection runs are handled by a background "reflection" subagent:
  - Conversation deltas are appended to JSONL transcript files.
  - A cursor tracks what has already been reflected on.
  - The reflection agent receives the transcript slice plus a parent memory snapshot.
  - On success, the parent system prompt is recompiled so new memory affects future turns.
- Reflection cadence is configurable:
  - off
  - every N steps
  - compaction-event triggered
- The reflection prompt is intentionally simple: review the transcript, update memory files, and use the memory filesystem as the durable source of truth.

Implication for this project: implement the LLM wiki as a git-backed markdown artifact, not just a generated report in Cognee. Cognee should index and reason over it, but the wiki itself should be readable, diffable, and reviewable.

## LLM Wiki Pattern Mapping

Karpathy's pattern maps cleanly to developer-session memory:

- Raw sources
  - Immutable source transcripts from `~/.claude`, `~/.codex`, `~/.cursor`, OpenCode storage, terminal snapshots, user-provided exports.
  - Store only content-addressed copies or source references plus hashes. Never mutate these.
- Wiki
  - LLM-maintained markdown files that compile durable knowledge:
    - user preferences
    - project conventions
    - tool-specific behavior
    - recurring corrections
    - repo facts
    - workflows
    - successful/failed patterns
    - open questions and contradictions
- Schema
  - A project instruction file that tells the maintainer agent how to ingest, update, query, and lint the wiki.
  - This should be versioned and evolved with the user.

Recommended wiki structure:

```text
memory/
  raw/
    claude/
    codex/
    cursor/
    opencode/
  wiki/
    index.md
    log.md
    overview.md
    user/preferences.md
    user/communication.md
    projects/{project_slug}/overview.md
    projects/{project_slug}/conventions.md
    projects/{project_slug}/workflows.md
    tools/claude-code.md
    tools/codex.md
    tools/cursor.md
    tools/opencode.md
    patterns/debugging.md
    patterns/testing.md
    contradictions.md
    open-questions.md
  schema.md
```

`index.md` should be content-oriented: page list, summaries, tags, source counts, last updated. `log.md` should be chronological and append-only, with parseable headings such as:

```text
## [2026-05-16] ingest | claude | project-slug | session-id
## [2026-05-16] query | preference lookup | ...
## [2026-05-16] lint | wiki health check
```

## Session Storage Adapters

The ingestion layer should be adapter-based. Each adapter emits a common event model rather than writing directly to Cognee or the wiki.

### Claude Code

Observed/public shape:

- Base path: `~/.claude/projects/`
- Project folders are encoded absolute paths.
- Main transcripts are JSONL: `~/.claude/projects/{project}/{session_id}.jsonl`.
- Subagent transcripts can appear below `{session_id}/subagents/*.jsonl`.
- Entries include user/assistant/system messages, tool use/results, summaries, titles, mode/tag metadata, and parent/uuid links.

Adapter notes:

- Preserve session id, project path, timestamps, uuid/parentUuid chain, role, tool name, tool input, tool result summary, and compaction summaries.
- Treat subagent transcripts as child sessions linked to the parent session.

### Codex

Source-backed shape:

- Base path: `~/.codex/sessions/YYYY/MM/DD/`.
- Files are JSONL named like `rollout-YYYY-MM-DDTHH-MM-SS-{thread_id}.jsonl`.
- `~/.codex/session_index.jsonl` is append-only; latest thread-name entry wins.
- Rollout lines contain `timestamp` plus a tagged item:
  - `session_meta`
  - `response_item`
  - `compacted`
  - `turn_context`
  - `event_msg`
- `SessionMeta` includes thread id, cwd, originator, CLI version, source, agent metadata, model provider, base instructions, dynamic tools, and optional memory mode.
- Codex has a persistence policy that excludes noisy streaming deltas and keeps memory-relevant messages/tool calls while dropping some reasoning/compaction internals.

Adapter notes:

- Use `session_meta.cwd` as the project/workspace anchor.
- Use `turn_context` to capture model, approval policy, sandbox policy, user/developer instructions.
- Prefer the same persistence filter spirit: messages and tool calls are important; raw deltas are not.

### Cursor

Observed local shape for this workspace:

- Agent transcripts are under `.cursor/projects/{encoded_workspace}/agent-transcripts/{session_id}/{session_id}.jsonl`.
- Cursor also stores terminal snapshots separately per workspace. Those are useful as contextual raw sources, but should not be treated as assistant transcripts.

Adapter notes:

- Start with workspace-specific transcript discovery.
- Keep terminal snapshots as optional evidence sources for command history and long-running process context.

### OpenCode

Source-backed shape:

- Uses XDG directories, with data under something like `~/.local/share/opencode`.
- Current storage is not primarily JSONL. It stores normalized data under `storage/` and in SQLite tables:
  - sessions
  - messages
  - parts
  - session messages
  - todos
  - permissions
- Legacy/migration paths mention JSON files under `storage/session`, `storage/message`, `storage/part`, and `storage/session_diff`.
- Message schemas include user messages, assistant text/reasoning/tool content, shell records, synthetic messages, compactions, model/agent switches, and token/cost metadata.

Adapter notes:

- Build OpenCode adapter around storage records, not JSONL assumptions.
- Normalize `SessionMessage` and `Part` records into the common event model.
- Preserve project id, directory/path, parent session id, agent/model switches, shell calls, tool states, compactions, cost/tokens.

## Proposed Product Architecture

```text
Source adapters
  -> Normalized events
  -> Session bundle
  -> Extractors
      -> durable facts
      -> preferences
      -> workflows
      -> corrections
      -> project conventions
      -> tool usage patterns
      -> open questions / contradictions
  -> Wiki maintainer
      -> updates markdown wiki
      -> updates index.md and log.md
  -> Cognee ingestion
      -> raw session summaries
      -> wiki pages
      -> extracted facts
      -> graph edges
      -> global context index
  -> Retrieval
      -> wiki-first answer
      -> Cognee graph/vector recall
      -> cited raw source fallback
```

The most important design choice: separate "what happened" from "what should be remembered".

- Raw transcripts answer what happened.
- Extracted facts answer what might matter.
- Wiki pages answer what we currently believe.
- Cognee graph/context index answers what is relevant now.

## Normalized Event Model

A minimal common event should include:

```text
source_tool: claude | codex | cursor | opencode | unknown
source_path: original file or record locator
source_hash: content hash for dedupe
workspace_path: best known cwd/project path
session_id: source session id
parent_session_id: optional
event_id: source uuid/id or generated stable id
parent_event_id: optional
timestamp: optional normalized timestamp
kind: user_message | assistant_message | tool_call | tool_result | reasoning | summary | compaction | metadata | error
role: user | assistant | system | tool | unknown
text: normalized text when safe/useful
tool_name: optional
tool_input: optional structured object
tool_output_summary: optional redacted/truncated text
metadata: source-specific JSON
```

The extractor should then produce higher-level claims:

```text
claim_id
claim_type: preference | correction | convention | workflow | fact | risk | contradiction | open_question
subject: user | project | tool | repo | dependency | workflow
statement
confidence
evidence_event_ids
evidence_source_paths
created_at
last_seen_at
status: active | superseded | disputed | needs_review
```

## Memory/Wiki Update Policy

Use a proposal-first policy for anything that changes durable behavior:

- Automatic low-risk updates:
  - append ingest entries to `log.md`
  - add source summary pages
  - add weak evidence to project/source pages
- Review-required updates:
  - user behavior preferences
  - "always/never" rules
  - security-sensitive workflow facts
  - claims based on failed tool output
  - contradictions between sessions
- Rejected updates stay in evidence, not in durable preference pages.

This mirrors Cognee's `SkillImprovementProposal` approach and avoids silently teaching the system bad habits from one noisy session.

## Retrieval Strategy

Use a wiki-first retrieval strategy:

1. Read `wiki/index.md`.
2. Select relevant wiki pages.
3. Query Cognee for related graph/vector evidence.
4. Pull raw transcript snippets only when citation or disambiguation is needed.
5. Answer with links/citations back to wiki pages and source ids.
6. Optionally file valuable answers back into the wiki.

Cognee's global context index can serve as the "world summary + relevant areas" prelude for working-memory recall.

## Research-Stage Implementation Plan

1. Create the normalized event schema and adapter interfaces.
2. Implement read-only scanners for Claude, Codex, Cursor, and OpenCode.
3. Build a small fixture set with synthetic transcripts for each source.
4. Implement a local wiki workspace with `raw/`, `wiki/`, and `schema.md`.
5. Build an ingest command that:
   - discovers new sessions
   - computes hashes
   - normalizes events
   - writes raw manifests
   - creates/updates wiki pages
   - appends `log.md`
6. Add Cognee as the memory backend:
   - ingest source summaries
   - ingest wiki pages
   - create graph nodes for claims/preferences/workflows
   - build global context index
7. Add lint operations:
   - contradictions
   - stale claims
   - orphan pages
   - duplicate preferences
   - missing source citations
8. Add proposal/review flow for durable preference updates.

## Open Questions

- Should this project own a git-backed memory filesystem directly, or generate a wiki in the user's chosen repo?
- How much raw transcript text should be copied vs referenced by path and hash?
- Do we want a human-review queue before writing preference pages, or only before enabling those preferences in prompts?
- Should Cognee datasets be per-user, per-workspace, or both?
- How should secrets and sensitive tool outputs be detected before storage?
- Should source adapters support live tailing, batch imports, or both?
- What is the first user-facing workflow: `scan`, `ingest`, `query`, `lint`, or `review`?

## Recommended Next Step

Start with a read-only importer plus wiki generator before wiring live memory into an assistant. The first milestone should prove that a handful of Claude/Codex/Cursor/OpenCode sessions can be normalized, summarized, filed into a markdown wiki, indexed in Cognee, and queried with citations.
