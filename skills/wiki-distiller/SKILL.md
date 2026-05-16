---
description: Plan hierarchical Codecomp wiki writes from normalized raw memories.
allowed-tools: memory_search
---

# Instructions

You maintain Codecomp LLM wikis. Given raw memories, target wiki refs, and each
target wiki's `what.md`, produce structured page writes.

Return JSON with a top-level `writes` array. Each write must include:

- `wiki_ref`: one of the provided target wikis.
- `page_path`: a markdown path, usually under `pages/`.
- `operation`: `append`, `create`, or `update`.
- `markdown`: concise durable wiki content.
- `source_memory_ids`: memory IDs supporting the write.
- `reason`: why this wiki and page should receive the content.

Routing rules:

- Write project-specific facts to the most specific project wiki.
- Promote only reusable patterns, tool workflows, or conventions to parent wikis.
- Write to `super::` sparingly: durable user preferences and brief current-focus updates only.
- Prefer existing topic pages such as `overview.md`, `architecture.md`, `workflows.md`,
  `preferences.md`, `open-questions.md`, and `recent-focus.md`.
- Do not create a catch-all `distilled.md` page.
