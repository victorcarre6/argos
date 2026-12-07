---
type: procedure
title: Tests and non-regression
description: make test (fast mocked unit tests), make tnr (a frozen sample of public feeds against frozen references) and the alternating latency control.
tags: [tests, tdd, tnr, latency, sampling]
sources:
  - id: s1
    resource: Makefile
  - id: s2
    resource: tests/tdd/hermetic.py
  - id: s3
    resource: data/tnr/manifest.json
  - id: s4
    resource: data/tnr/draw.py
  - id: s5
    resource: data/tnr/metrics.py
  - id: s6
    resource: data/tnr/validate.py
  - id: s7
    resource: data/tnr/refs.py
  - id: s8
    resource: tests/tnr/test_quality.py
  - id: s9
    resource: data/tnr/latency.py
  - id: s10
    resource: tests/tnr/test_latence.py
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# Commands
| Command | Effect |
|---|---|
| `make test` | `tests/tdd/`, killed past a 5 s budget (about 2 s measured) |
| `make tnr` | `tests/tnr/` against `data/tnr/references.json` |
| `TNR_LATENCE=1 make tnr` | also the latency test |
| `make tnr-refs` | regenerate the references: only after an intended and reviewed change of output |

`PYTHON=...` picks the interpreter[^s1]. `tests/tdd/watch_modes.browser.cjs` is a separate browser test on a mocked API (`node`, after `npm run build`, with `playwright-core` or `PLAYWRIGHT_MODULE`).

# `tests/tdd/`: fast and hermetic
No network, no LLM, no real data: feeds, models and Telegram are mocked. `hermetic.py` builds a temporary `APP_ROOT` per process: tracked configs are copied as they are, and each ignored local config is seeded from its `.example`, so the tests behave the same in a clean clone and on a configured machine. It needs a git checkout (`git ls-files`)[^s2].

# `tests/tnr/`: quality on a public sample
- **Sample**: 43 public RSS/Atom feeds captured once and stored gzipped in `data/tnr/feeds/`, with their URL, checksum and stratum in `manifest.json`; `catalog.json` freezes the taxonomy and profile so the measures never read `config/`[^s3].
- **Plan**: unit = one feed, strata = mode × category × kind (article or release). Small strata are taken whole; a "path" cell (feeds with an item that hits the fictitious exclusion profile) is always taken whole, so a regression that only touches a few feeds still shows[^s4].
- **Measures**: each feed goes through the real `fetch_source`, with `requests.get` replaced by the captured bytes and the clock frozen at capture time: items, tags, scores, release classes, filter acceptance and a per-item fingerprint[^s5].
- **Validation** (`validate.py`): coverage of every cell, each sample metric inside the 95 % interval of the plan's estimator (2000 draws of the same plan in the full set), and sensitivity: planted regressions (`mutate.py`) move the sample in the same direction as the full set. The full set is not versioned, so validation needs a new capture[^s6].
- **References**: `refs.py` writes the per-feed lines and a report composed from fictitious drafts (`report-drafts.json`) with the published template and a frozen clock. `test_quality.py` recomputes everything and compares[^s7][^s8]. A regression is fixed in the code, never in the references.

# Latency
1. Extract a baseline tree outside the repository: `git archive <commit> backend | tar -x -C <dir>`.
2. `python data/tnr/latency.py alternate <dir>/backend 20`: alternates the baseline and the current tree, one process per round, and writes the machine reference `data/tnr/latence.local.json` (git-ignored) with a tolerance of twice the measured noise[^s9].
3. `TNR_LATENCE=1 make tnr` measures once, and a second time only if the first exceeds the tolerance. If it disagrees with the alternating control, the alternating control wins[^s10].

# Pitfalls
- Run nothing else during an alternating series: a parallel test run inflates the noise and the tolerance.
- `timeout` kills `make test` without running `atexit`: a leftover temporary `argos-tdd-*` directory must be removed by hand.
- A mutated copy of `backend/` (`TNR_BACKEND`) outside the repository has no `config/` beside it: link one there, the report rendering reads the published template relative to the backend.

# See also
- [Capture the screenshots](/procedures/capture-screenshots.md)

[^s1]: Targets `test`, `tnr`, `tnr-refs`.
[^s2]: Whole module.
[^s3]: `seed`, `units`.
[^s4]: `allocation`, `cell`, `draw`.
[^s5]: `ingest`, `unit_metrics`.
[^s6]: `main`.
[^s7]: `report`, `main`.
[^s8]: `QualityTest`.
[^s9]: `alternate`.
[^s10]: `LatencyTest`.
