---
type: component
title: Collection pipeline
description: One collection run — fetch, profile filter, score, tags, dedup and storage in SQLite, then the RAG index, the report and the Telegram summary.
tags: [collection, rss, sqlite, scoring, dedup]
sources:
  - id: s1
    resource: backend/feeds/collection.py
  - id: s2
    resource: backend/feeds/releases.py
  - id: s3
    resource: config/sources.yml
  - id: s4
    resource: config/profile.yaml.example
  - id: s5
    resource: backend/system/configuration.py
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# Trigger
A run starts from `POST /api/refresh` (button **Collecter** in Flux, or a systemd timer with `?trigger=systemd`). Only one run executes at a time; its progress is published per stage (`fetch`, `storage`, `embedding`, `summary`, `telegram`) and every run is recorded with its trigger, status and result[^s1].

`POST /api/collection/resolve` (button **Resolve** in Santé, panel *Services IA*) replays only step 7 on the stored signals, without fetching: use it after the inference server was unreachable during a run. It shares the single-run guard with collections and is recorded with the trigger `resolve` ("Reprise")[^s1].

# Steps
1. **Fetch**: up to 6 sources in parallel. Each source records its health (HTTP status, latency, item count, last error); a failing source adds an error to the run and does not stop it[^s1].
2. **Profile filter**: before storage, the optional `filter` block of the profile (`include_tags`, `include_keywords`, `exclude_tags`, `exclude_keywords`) decides whether an item is kept. One inclusion is enough, exclusions win, empty lists accept everything; keywords are matched on title and summary, case-insensitively. Rejected items are not stored[^s1][^s4][^s5].
3. **Tags**: a taxonomy tag applies when one of its aliases appears as a whole word in the title or summary; source tags are added as forced tags[^s1][^s3].
4. **Score** (0–100): relevance (10 per tag, plus the profile interests, minus 30 for a profile exclusion, capped at 60) + priority points (P0 35, P1 25, P2 12, P3 0) + freshness (up to 15, half-life of half the maximum age)[^s1].
5. **Releases**: items tagged `releases` get an importance (`major`, `minor`, `patch`, `prerelease`, …) and a reason[^s2].
6. **Storage**: an item is identified by its normalised URL. A new item whose weighted title/summary similarity with a stored one reaches 0.90 is kept as a duplicate of it; then items older than `storage.retention_days` are purged and scores recomputed[^s1].
7. **AI outputs**: the RAG index sync, the report and the Telegram summary, in that order. Each one catches its own failure and adds it to the run errors, so a missing inference server never loses the stored signals[^s1]. See [RAG and reports](/components/rag-and-reports.md).

# See also
- [Watch modes](/concepts/watch-modes.md)
- [Scheduling](/procedures/scheduling.md)

[^s1]: `collect`, `resolve`, `fetch_source`, `_score`, `_persist_articles`, `_prune_articles`, `_refresh_ai_outputs`.
[^s2]: `release_classification`, `classify_release`.
[^s3]: `tags`, `categories[].sources[].tags`, `storage.retention_days`.
[^s4]: `filter`, `interests`, `exclude`.
[^s5]: Profile validation.
