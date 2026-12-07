# Argos

A **self-hosted RSS/Atom watch platform**. It collects feeds, then tags, scores and deduplicates the signals in SQLite. It writes thematic reports, optionally delivered by a Telegram bot, and answers questions over the corpus with a **local RAG assistant** backed by an Ollama-compatible server.

Two isolated watch modes, AI and cybersecurity, share the same code with their own configuration, data and schedule. Everything runs on your host: no cloud service is needed. The repository holds no personal or private data: the test sample is public feeds with fictitious report drafts.

![Home view](docs/screenshots/home-dark.png)

---

## Infrastructure

- **To run it**: Docker with Compose. The web container listens on **:1207**.
- **To build and test it**: Python 3.12, Node.js 22 and npm, GNU `make` and `timeout` (coreutils).
- **To regenerate the screenshots** (optional): Python 3 and Playwright with its Chromium, in a dedicated virtualenv.

Optional integrations, each one off unless configured:

| Integration | Needs | Without it |
|---|---|---|
| Ollama-compatible server | `embedding.url` and `assistant.url` in `config/ai.yaml` | collection and scoring still run; the assistant answers `503`; the RAG index and the report fail and their errors are recorded on the run |
| Telegram bot | a bot token in `.env`, `enabled: true` and `chat_ids` in `config/telegram.yaml` | reports stay in the web app; the Assistants view shows the bot as disabled |
| Scheduled collection | the systemd units in `systemd/` on the host | collect from the web app (**Collecter**) or `POST /api/refresh` |
| Log shipping | a mounted network share and the `argos-ship-logs` user timer | logs stay on the local disk, in `data/logs/` and `data-cyber/logs/` |

### Quick start

```bash
# local configuration (git-ignored): start from the templates, before the first up
for dir in config config/cyber; do
  for name in ai.yaml telegram.yaml profile.yaml report_template.md; do
    cp "$dir/$name.example" "$dir/$name"
  done
done
cp .env.example .env              # bot tokens (optional), home link (optional)

docker compose up -d --build      # http://localhost:1207
curl --fail http://127.0.0.1:1207/api/health
docker compose logs -f api
```

Point `config/ai.yaml` (and `config/cyber/ai.yaml`) at your Ollama-compatible server, then pull the embedding and chat models it names. Keep `data/` and `data-cyber/` between rebuilds: they hold the SQLite database, the Chroma index and the reports.

For development, with the same local configuration:

```bash
pip install -r backend/requirements.txt
PYTHONPATH=backend python -m flask --app app run --host 127.0.0.1 --port 8000
npm --prefix web ci
npm --prefix web run dev          # Vite proxies /api to Flask
```

---

## Logic

**Backend (`backend/`)**: a Flask API split by domain. `app.py` only registers the blueprints.

- `feeds/`: fetches the sources concurrently, filters them through the search profile, scores, tags and deduplicates them, then stores them in SQLite. It also classifies release notes and serves the articles, feedback and saved views.
- `rag/`: keeps a Chroma index derived from SQLite, runs the conversational assistant with citations, and runs the report agent (LangGraph). The agent plans the themes, writes one section per theme and composes the Markdown report.
- `system/`: configuration files and their API, health of the app and the sources, collection runs, reports, Telegram delivery and logs.

Each collection runs the same pipeline: fetch → SQLite (score, tags, dedup) → Chroma index → thematic report → Telegram summary. A failing step is recorded on the run and does not stop the steps that do not depend on it ([collection pipeline](docs/wiki/components/collection-pipeline.md)).

**SQLite is the source of truth**; Chroma can be rebuilt from it at any time ([RAG and reports](docs/wiki/components/rag-and-reports.md)).

**Frontend (`web/`)**: a React + Vite SPA served by nginx, which also proxies `/api/*` to `api` and `/api/cyber/*` to `api-cyber`. Views: Homepage, Flux (signals with filters and saved views), Assistants, Data Analysis (feedback statistics), Santé (health) and Config (sources and YAML).

**Watch modes**: the switch in the header opens the same views on the other backend. Each mode has its own configuration directory, data volume, timer and bot ([watch modes](docs/wiki/concepts/watch-modes.md)).

| | AI | Cybersecurity |
|---|---|---|
| Compose service | `api` | `api-cyber` |
| Public API | `/api/*` | `/api/cyber/*` |
| Configuration | `config/` | `config/cyber/` |
| SQLite, Chroma, reports, logs | `data/` | `data-cyber/` |
| Daily collection (host time) | 09:15 | 10:15 |
| Bot token in `.env` | `TELEGRAM_BOT_TOKEN` | `CYBER_TELEGRAM_BOT_TOKEN` |

---

## Diagrams

**Network**: everything goes through the web container; only the inference server and the feeds are outside.

```mermaid
flowchart LR
  user([User]) --> web["web: nginx :1207"]
  web -- "/api/*" --> api["api: Flask :8000"]
  web -- "/api/cyber/*" --> cyber["api-cyber: Flask :8000"]
  api --> ollama["Ollama-compatible server :11434"]
  cyber --> ollama
  api --> feeds[("RSS/Atom feeds")]
  cyber --> feeds
  api -.->|optional| telegram["Telegram Bot API"]
  cyber -.->|optional| telegram
  timer["systemd timer (host)"] -- "POST /api/refresh" --> web
```

**Flow**: one collection run, from the feeds to the outputs.

```mermaid
flowchart LR
  sources["config/sources.yml"] --> fetch["fetch + profile filter"]
  fetch --> store["SQLite: score, tags, dedup"]
  store --> index["Chroma index"]
  store --> plan["report plan: P0 + top P1"]
  plan --> sections["sections written by the LLM"]
  sections --> report["Markdown report"]
  report --> bot["Telegram summary"]
  index --> assistant["RAG assistant"]
  store --> ui["web views"]
  report --> ui
```

**Tree**: the repository.

```mermaid
flowchart TD
  root["argos/"] --> backend["backend/<br/>feeds, rag, system"]
  root --> web["web/<br/>React SPA, nginx.conf"]
  root --> config["config/<br/>AI mode; cyber/ for the other"]
  root --> systemd["systemd/<br/>timers, log shipper"]
  root --> tests["tests/"]
  root --> data["data/tnr/<br/>public feed sample + frozen refs"]
  root --> docs["docs/"]
  root --> examples["examples/<br/>fictitious report"]
  root --> scripts["scripts/<br/>screenshot capture"]
  tests --> tdd["tdd/<br/>unit tests"]
  tests --> tnr["tnr/<br/>non-regression"]
  docs --> wiki["wiki/<br/>canonical project wiki"]
  docs --> shots["screenshots/"]
```

---

## Tests

```bash
pip install -r backend/requirements.txt ruff black
make test                               # tests/tdd/: fast mocked unit tests, under a time budget
make tnr                                # tests/tnr/: public feed sample vs frozen references
ruff check backend tests && black --check backend tests
cd web && npx oxlint && npm run build   # lint, type check and production build
```

- No test needs the network, an LLM or real data: `tests/tdd/` mocks them, and `data/tnr/` holds a frozen sample of **43 public feeds** with fictitious report drafts.
- `make tnr-refs` regenerates the frozen references, only after an intended and reviewed change of output.
- An optional latency check compares ingestion with a frozen tree (`python data/tnr/latency.py alternate <frozen backend dir>`, then `TNR_LATENCE=1 make tnr`).

Details: [docs/wiki/procedures/tests-and-non-regression.md](docs/wiki/procedures/tests-and-non-regression.md).

---

## Screenshots

Captured by `scripts/capture.py` on a simulated API with fictitious data, in dark and light themes ([procedure](docs/wiki/procedures/capture-screenshots.md)).

| Flux | Assistants |
|---|---|
| ![Flux](docs/screenshots/watch-dark.png) | ![Assistants](docs/screenshots/assistant-dark.png) |
| **Data Analysis** | **Santé** |
| ![Data Analysis](docs/screenshots/analysis-dark.png) | ![Santé](docs/screenshots/health-dark.png) |

Also: [config](docs/screenshots/config-dark.png). Light theme: [home](docs/screenshots/home-light.png), [flux](docs/screenshots/watch-light.png), [assistants](docs/screenshots/assistant-light.png), [data analysis](docs/screenshots/analysis-light.png), [santé](docs/screenshots/health-light.png), [config](docs/screenshots/config-light.png). Sample report: [examples/report_261206_0915.md](examples/report_261206_0915.md).

---

## Adapting it

- **Sources and taxonomy**: `config/sources.yml` (categories, feeds, priorities P0–P3, tags, retention), also editable in Config → Sources.
- **Relevance**: `config/profile.yaml` (interests, exclusions, ingestion filters, preferred report axes) and `config/prompt.yaml` (assistant and report prompts).
- **Models**: `config/ai.yaml` (server URL, embedding and chat models, retrieval sizes, `summary.top_n`).
- **Report layout**: `config/report_template.md`; Telegram wording in `config/telegram.yaml` and the optional `config/sentences.yaml`.
- **Another watch mode**: copy the `api-cyber` service in `docker-compose.yml`, its `location` in `web/nginx.conf` and its timer in `systemd/`, with a new configuration directory and data volume.
- **Schedule and logs**: `systemd/*.timer` ([scheduling](docs/wiki/procedures/scheduling.md)), `ARGOS_LOG_SHARE` for the log destination ([log shipping](docs/wiki/procedures/log-shipping.md)).
- **Home link**: set `VITE_HOME_URL` in `.env` to show a link to your home page in the header (build time).
- **Every change**: start with a test in `tests/tdd/`, run `make test`, `make tnr`, Ruff, Black, Oxlint and the web build; rerun `scripts/capture.py` after a visible change.

Project knowledge for humans and coding agents: [docs/wiki/index.md](docs/wiki/index.md) and [AGENTS.md](AGENTS.md).

---

## Prompt after cloning

Run a coding agent at the repository root with:

```text
Read AGENTS.md and docs/wiki/index.md. Create the local configuration from the *.example files, install backend/requirements.txt, run make test, make tnr and the web build (cd web && npm ci && npm run build), and report the results. Then explain which files I must change to watch my own feeds with my own models, without editing anything yet.
```

---

## License

MIT — see [LICENSE](LICENSE).
