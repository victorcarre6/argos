# AGENTS.md — Argos

Instructions for coding agents (Codex, Claude Code, …) working on this repository. `CLAUDE.md` imports this file.

**If `AGENTS.local.md` exists at the repository root, read it first**: it holds the instructions specific to one machine or deployment (paths, hosts, deploy steps). It is git-ignored and must never be committed or copied into a versioned file. Claude Code loads it through `CLAUDE.local.md`, also git-ignored.

## Project

Self-hosted RSS/Atom watch platform. It collects, tags, scores and deduplicates signals, writes thematic reports (optionally delivered by a Telegram bot) and answers questions over the corpus with a local RAG assistant backed by an Ollama-compatible server. Two isolated watch modes (AI and cybersecurity) share the backend, each with its own configuration and data. Flask backend, SQLite as the source of truth, Chroma as a derived vector index, React + Vite SPA served by nginx on port 1207.

## Layout

- `backend/`: Flask API split by domain (`feeds`, `system`, `rag`); keep `backend/app.py` minimal.
- `web/`: React + Vite SPA, served by nginx.
- `config/`, `config/cyber/`: sources, taxonomy, prompts, views, AI and Telegram settings per mode. Files that hold machine values are git-ignored and published as `*.example`.
- `systemd/`: example units for scheduled collection and log shipping.
- `tests/tdd/`: fast unit tests, mocked (no network, no LLM, no real data); `tests/tnr/`: non-regression on the public feed sample in `data/tnr/`.
- `data/`: runtime state (SQLite, Chroma, reports), git-ignored except the `data/tnr/` sample.
- `docs/wiki/`: the **canonical** project wiki (OKF, English, generic), target of `/project-wiki`. Read the relevant pages before a change; record durable knowledge there after it.
- `scripts/capture.py`: replays the README screenshots on a simulated API (`$PLAYWRIGHT_VENV/bin/python scripts/capture.py`).
- `lab/` (optional, git-ignored): local notes and tooling of one setup; never required to build or test.

## Commands

```bash
docker compose up -d --build                    # api, api-cyber and web containers
curl --fail http://127.0.0.1:1207/api/health    # health check
make test                                       # tests/tdd/, killed past a measured time budget
make tnr                                        # tests/tnr/: sample metrics and report rendering vs frozen references
make tnr-refs                                   # regenerate the frozen references: explicit only, never to make a change pass
TNR_LATENCE=1 make tnr                          # also check ingestion latency against the machine reference
python data/tnr/latency.py alternate <frozen backend dir> [rounds]   # alternating latency control, writes that reference
ruff check backend tests && black --check backend tests
cd web && npx oxlint && npm run build
```

`make` accepts `PYTHON=...` to pick the interpreter.

## Data rules

- The SQLite database, the Chroma index and generated reports are personal runtime data: never read them to write docs, never copy them, never use them as fixtures.
- Test data is fictitious or public only: `data/tnr/` holds a frozen sample of public feeds with fictitious report drafts.
- Hosts, IPs, personal paths, chat ids and tokens go in git-ignored files (`.env`, `*.local.*`, the non-example config files), never in versioned files.

## Working rules

- Read the existing code and the relevant wiki pages before changing anything; state the assumptions that change the solution; ask when an ambiguity blocks.
- Define an observable result; for several steps, a short plan with one check per step.
- Minimal change: no speculative feature, no single-use abstraction, no adjacent refactor. Every changed line traces back to the request.
- Keep the HTTP contracts under `/api/*` and the Compose service names (`api`, `api-cyber`, `web`).
- A behaviour change starts with a test in `tests/tdd/`; run `make test`, `make tnr`, Ruff, Black, Oxlint and the web build before calling it done.
- A test is never deleted: move it to an archive with the name of its successor or the reason.
- Report the checks actually run and their limits; never invent a measurement.

## Code style

- Follow the existing style. One intent per line, named intermediate values, no repeated sub-expression.
- A helper only when it has at least two callers; no boolean parameter that switches between two behaviours.
- Logical blocks separated by a blank line and a short lower-case comment; no comment on a trivial body. Open questions as explicit `TODO:`.
- Logs: build the message in a variable, then pass it to the call.
