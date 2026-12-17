---
type: component
title: RAG and reports
description: Chroma index derived from SQLite, the conversational assistant with per-session memory, and the LangGraph agent that writes the thematic report.
tags: [rag, chroma, ollama, langgraph, reports]
sources:
  - id: s1
    resource: backend/rag/indexing.py
  - id: s2
    resource: backend/rag/retrieve.py
  - id: s3
    resource: backend/rag/agent.py
  - id: s4
    resource: backend/rag/summary_agent.py
  - id: s5
    resource: backend/system/reports.py
  - id: s6
    resource: config/ai.yaml.example
  - id: s7
    resource: examples/report_261206_0915.md
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# Index
SQLite is the source of truth; Chroma is a derived index that can be dropped and rebuilt. Each sync takes the most recent articles (up to `rag.index_limit`), splits the long ones into chunks, embeds them with the configured embedding model and removes the chunks of articles that left SQLite. Its state (`pending`, last attempt, last success, last error) is stored in SQLite and shown in Santé; a failed sync stays `pending` and is retried by the next run[^s1][^s6].

# Assistant
`POST /api/assistant` runs a small LangGraph graph[^s3]:
1. **Query plan**: the chat model (or `query_model` if set) turns the question into a search query and optional filters on category, source, key, priority and date, all checked against the catalogue[^s2].
2. **Retrieval**: `candidate_k` chunks by similarity, at most one per article, cut to `final_k`[^s2][^s6].
3. **Answer**: the chat model answers from the numbered sources and returns them with the answer. Memory is per session id, in process (`InMemorySaver`), limited to `session_message_limit` messages (a caller can pass its own `message_limit`), and lost on restart[^s3].

An unreachable inference server makes the route answer `503`. The [Telegram bot](/procedures/telegram-bot.md) calls the same `answer` function in process, without the route.

# Report
The report agent reads only SQLite, after storage[^s4]:
1. **Signals**: every new P0 signal and at most `summary.top_n` new P1 signals of the enabled sources.
2. **Plan**: the chat model groups them into at most 4 themes with a structured output; if that fails, a fallback groups them by category (`planning_mode: fallback`). Number 5 is always `Autre` for what is left.
3. **Sections**: one chat-model call per theme, with citations `[n – P0]` / `[n – P1]` linked to a source list.
4. **Compose**: the sections are merged with `config/report_template.md` into `report_YYMMDD_HHMM.md`; the latest one is served by `/api/summary`[^s4][^s5].

A fictitious example of the output: `examples/report_261206_0915.md`[^s7]. Writing a section needs the model, so without an inference server the report fails and the error is recorded on the run.

# See also
- [Collection pipeline](/components/collection-pipeline.md)
- [Telegram bot](/procedures/telegram-bot.md)

[^s1]: `sync_index`, `index_status`, `split_article`.
[^s2]: `_query_plan`, `retrieve`.
[^s3]: `_build_graph`, `answer`.
[^s4]: `_new_priority_signals`, `_plan_node`, `_fallback_plan`, `_draft_node`, `_compose_node`.
[^s5]: `REPORT_NAME`.
[^s6]: `rag`, `assistant.rag`, `summary.top_n`.
[^s7]: Five sections, seven fictitious signals.
