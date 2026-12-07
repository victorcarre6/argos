---
type: concept
title: Watch modes
description: Two isolated watch modes (AI and cybersecurity) on one codebase, separated by service, route prefix, configuration directory, data volume, timer and bot.
tags: [architecture, compose, nginx, configuration]
sources:
  - id: s1
    resource: docker-compose.yml
  - id: s2
    resource: web/nginx.conf
  - id: s3
    resource: web/src/lib/api.ts
  - id: s4
    resource: systemd/argos-cyber-collect.timer
  - id: s5
    resource: tests/tdd/test_watch_modes.py
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# Idea
One backend image runs twice, as `api` and `api-cyber`. Each process mounts its own configuration directory as `/app/config` and its own data directory as `/app/data`, so the code never needs to know which mode it serves[^s1].

| | AI | Cybersecurity |
|---|---|---|
| Compose service | `api` | `api-cyber` |
| Configuration | `config/` | `config/cyber/` |
| Data (SQLite, Chroma, reports, logs) | `data/` | `data-cyber/` |
| Public routes | `/api/*` | `/api/cyber/*` |
| Daily timer | `argos-collect.timer` | `argos-cyber-collect.timer` |
| Bot token (`.env`) | `TELEGRAM_BOT_TOKEN` | `CYBER_TELEGRAM_BOT_TOKEN` |

Both API containers have a 700 MB memory limit[^s1].

# Routing
nginx sends `/api/cyber/` to `api-cyber`, rewriting the prefix to `/api/`, and every other `/api/` path to `api`[^s2]. The SPA reads `?mode=cyber` once at start-up and prefixes every request with it; switching mode changes the URL and reloads the data, and the assistant keeps one session per mode in `localStorage`[^s3].

# Schedule
The cybersecurity timer starts at 10:15, one hour after the AI one; the offset is on start times only, the second run does not wait for the first one to finish[^s4].

# Guarantees
`tests/tdd/test_watch_modes.py` checks that the two services keep separate mounts and tokens, that the cybersecurity run starts one hour after the AI one, and that collection, feedback, reports and purges of one mode never touch the other[^s5]. The browser test `tests/tdd/watch_modes.browser.cjs` checks, on a mocked API, that a page in one mode never calls the other mode's routes.

# See also
- [Collection pipeline](/components/collection-pipeline.md)
- [Scheduling](/procedures/scheduling.md)

[^s1]: Services `api`, `api-cyber`: `volumes`, `environment`, `mem_limit`.
[^s2]: `location ^~ /api/cyber/` and `location /api/`.
[^s3]: `WATCH_MODE`, `apiUrl`.
[^s4]: `OnCalendar`.
[^s5]: Whole module.
