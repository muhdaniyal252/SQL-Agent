# SQL Agent

**Ask your database questions in plain English. Get accurate SQL, live results, and an auto-generated chart — for any relational database, without writing a line of SQL.**

---

## Table of Contents

- [Executive Summary (for business leaders)](#executive-summary-for-business-leaders)
- [What it does](#what-it-does)
- [Quick start (one command)](#quick-start-one-command)
- [Sample databases](#sample-databases)
- [Connecting a database](#connecting-a-database)
- [Feature reference](#feature-reference)
- [Architecture](#architecture)
- [Request flow](#request-flow)
- [API reference](#api-reference)
- [Security model](#security-model)
- [Configuration](#configuration)
- [Local development](#local-development)
- [Project layout](#project-layout)
- [Operations cheat-sheet](#operations-cheat-sheet)
- [Scope & limitations](#scope--limitations)
- [Roadmap](#roadmap)
- [Disclaimer](#disclaimer)

---

## Executive Summary (for business leaders)

### The problem
Most business decisions depend on data that lives in databases only a handful of analysts can query. Every "quick question" — *What was revenue by region last quarter? Which customers are churning?* — becomes a ticket in a queue. The result is a recurring bottleneck: **slow time-to-insight, overloaded data teams, and decisions made on stale or partial information.**

### The solution
SQL Agent is an AI assistant that lets **any non-technical stakeholder query data in plain English**. It connects to your existing databases, understands their structure, writes the SQL, runs it safely, and returns the answer as a readable explanation, an interactive table, and an automatically chosen chart — all in a conversational interface.

### Business value
| Outcome | How SQL Agent delivers it |
| :-- | :-- |
| **Faster decisions** | Self-service answers in seconds instead of days waiting on an analyst. |
| **Freed-up data teams** | Routine, repetitive report requests are handled by the agent, not people. |
| **Democratized data access** | Anyone who can type a question can explore data — no SQL skills required. |
| **Works with what you already have** | Connects dynamically to PostgreSQL, MySQL, Oracle, SQLite, and more — no migration. |
| **Gets smarter over time** | Analysts can "Teach the Agent" verified queries, so accuracy improves with use. |

### Built-in trust & safety
- **Read-only by design** — every generated query is validated to be a `SELECT`; writes, deletes, and schema changes are blocked automatically.
- **Your database stays in control of access** — the agent uses your existing database credentials, so each user only ever sees what your database already permits.
- **Credentials never exposed** — connection details are encrypted server-side and never sent back to the browser.
- **Full audit trail** — every question, generated query, and result is logged.

### Status
A complete, working end-to-end product: containerized backend + frontend, multi-database support, conversational UI, automatic charts, Schema RAG for large databases, and a one-command deployment. Verified live against sample databases with real LLM-generated queries.

---

## What it does

- **Natural-language querying** — type a question, get the SQL, the data, and an explanation.
- **Any relational database** — dynamic connection to any SQLAlchemy-supported RDBMS (SQLite, PostgreSQL, MySQL, Oracle, …).
- **Scales to large schemas** — small databases get their full schema fed to the model; large ones (100s of tables) use **Schema RAG** to retrieve only the relevant tables.
- **Conversational / multi-turn** — follow-ups like *"now break that down by month"* use prior context.
- **Automatic visualization (free-hand)** — the model composes a full **Plotly** figure spec (any trace type: line, bar, histogram, box, pie, scatter, heatmap, …) and the UI renders it as an interactive chart.
- **Interactive SQL editor** — view, edit, and re-run the generated SQL; safety checks reapply.
- **Teach the Agent** — save verified `(question → SQL)` pairs that are retrieved as few-shot examples for future questions.
- **Configurable execution gate** — auto-run, or review-and-approve SQL before it executes.
- **Multi-LLM** — Gemini, OpenAI (GPT), or Anthropic (Claude), swappable per session.
- **Query caching + audit logging** — repeated queries skip the database; every query is recorded.

---

## Quick start (one command)

1. Add at least one LLM API key in [backend/.env](backend/.env):
   ```env
   OPENAI_API_KEY=sk-...
   # and/or GEMINI_API_KEY / ANTHROPIC_API_KEY
   DEFAULT_PROVIDER=openai
   DEFAULT_MODEL=gpt-4o-mini
   ```
2. Start everything:
   ```bash
   docker compose up --build
   ```
3. Open the app: **http://localhost:3000**
   - Backend API docs (optional): http://localhost:8000/docs

The frontend (nginx) proxies `/api` to the backend container, so you only ever talk to `localhost:3000`.

> **Note:** `env_file` is read when a container is **created**. After editing `backend/.env`, run `docker compose up -d --force-recreate backend` — a plain `restart` does **not** reload it.

---

## Sample databases

Two ready-to-seed SQLite databases are included so you can try the full flow without your own data:

| DB | Tables | Demonstrates |
| :-- | :-- | :-- |
| `small.db` | 10 (e-commerce) | Full-schema injection mode |
| `large.db` | 100 (enterprise ERP) | Schema RAG mode (> threshold) |

Seed them into the backend's data volume:

```bash
docker compose run --rm backend python scripts/seed_data.py
```

Then connect with these URLs (also one-click chips in the connection modal):

```
sqlite:////app/data/small.db      # 10 tables
sqlite:////app/data/large.db      # 100 tables
```

Locally (no Docker) the script writes to `$DATA_DIR` (default `./data`):

```bash
cd backend && python scripts/seed_data.py        # add --force to overwrite
```

Data notes:
- **Dates are relative to today** (a rolling ~2-year window up to the current date), so relative-time questions like *"sales last month"* or *"this quarter"* always have data.
- **`small.db`** is dense: ~600 orders, 200 customers, 80 products, plus reviews, payments, and shipments — great for monthly-revenue, top-customer, share-by-status (pie), and rating queries.
- **`large.db`** has 100 tables with ~150–400 rows each, enough for time-series and breakdown queries while exercising Schema RAG.

> **Re-seeding:** the seed script is baked into the backend image. If you edit `scripts/seed_data.py`, run `docker compose build backend` **before** re-seeding, then `docker compose up -d --force-recreate backend` so the backend drops cached engines and reads the new files.

---

## Connecting a database

Enter a SQLAlchemy connection URL in the connection modal:

| Database | Connection string |
| :-- | :-- |
| SQLite | `sqlite:////app/data/small.db` (absolute path inside the backend container) |
| PostgreSQL | `postgresql+psycopg2://user:pass@host:5432/dbname` |
| MySQL | `mysql+pymysql://user:pass@host:3306/dbname` |
| Oracle | `oracle+oracledb://user:pass@host:1521/?service_name=ORCLPDB1` |

> Drivers bundled in the backend image: SQLite (built-in), PostgreSQL (`psycopg2`), MySQL (`pymysql`), Oracle (`oracledb`). MSSQL requires adding a driver (`pyodbc` + system ODBC, or `pymssql`).

---

## Feature reference

### How charts appear (free-hand via Plotly)
1. On each query the LLM composes a **Plotly figure spec**: `{ traces: [{ type, mode, x, y, ... }], layout: { title, xaxis_title, ... } }`. It can pick **any Plotly trace type** (scatter/line, bar, grouped/stacked bar, histogram, box, violin, pie, scatter, heatmap, area, …) — not a fixed menu.
2. Crucially, the model does **not** see the result data, so data fields (`x`, `y`, `values`, `labels`, …) hold the **result column names** as strings — the model never fabricates data arrays (safe, no code execution).
3. The backend forwards the spec untouched (`chart`, or `null` when no chart fits).
4. The frontend ([ChartVisualization.jsx](frontend/src/components/ChartVisualization.jsx)) **binds** each column-name reference to the actual array from the result rows, applies a dark theme, and renders an interactive chart with `react-plotly.js` (hover, zoom, legend toggle). Invalid specs fall back to the table.
5. The chart lives under the **Chart** tab of the results panel (the **Results** grid is shown first). If `chart` is `null`, the tab shows "No chart recommended."

> Example: *"Show the share of orders by status as a pie chart"* → `{type:"pie", labels:"status", values:"total_orders"}`; *"distribution of product prices"* → `{type:"histogram", x:"price"}`.

### Schema grounding: full vs RAG
- Databases with **≤ `SCHEMA_RAG_THRESHOLD`** tables (default 15): the full schema DDL is injected into the prompt.
- Larger databases: each table is embedded into a local vector index, and only the **top-K most relevant tables** to the question are retrieved and injected. A background scheduler re-indexes schemas older than `SCHEMA_SYNC_DAYS`; a **Sync Schema** button forces it immediately.

### Teach the Agent (few-shot learning)
When a user/analyst edits SQL and runs it successfully, **Teach Agent** stores the `(question, SQL)` pair in a per-connection vector namespace. Future questions retrieve the closest verified examples and inject them into the prompt — teaching the model your terminology and join logic.

### Self-correction
If a generated query fails at execution, the database error is fed back to the LLM for **one** corrective retry before the failure surfaces to the user.

### Caching policy (query cached, data always live)
The cache stores the **generated SQL** (the NL→SQL result), **not** result data. So a repeated question **skips the LLM** but the SQL is **always re-executed live** against the database — results are never stale, even if the underlying data changed.
- Cache key = `connection + normalized question + conversation-history fingerprint`. Including the history fingerprint means a cached query is only reused when the conversation context that produced it is identical, so follow-ups never get the wrong SQL.
- Cached SQL is **re-validated** (SELECT-only) before reuse; `/api/sync` invalidates it when the schema changes.
- The UI shows **"query reused (live data)"** when the SQL came from cache — never a "cached results" badge.

---

## Architecture

```
┌──────────────────────────────┐         ┌─────────────────────────────────────────────┐
│  Frontend (React + Vite)      │         │  Backend (FastAPI)                            │
│  served by nginx              │ ─/api─▶ │                                               │
│                               │         │  core/    session store + Fernet encryption  │
│  • Connection modal           │         │  db/      dynamic SQLAlchemy engines,         │
│  • Schema browser (sidebar)   │         │           introspection, execution           │
│  • Large results panel        │         │  sql/     SQLGlot SELECT-only validation      │
│      (grid + chart + SQL)     │         │  llm/     LiteLLM (Gemini/GPT/Claude) +       │
│  • Small conversational chat  │         │           prompt templates                   │
│                               │         │  rag/     ChromaDB schema index + few-shot    │
│                               │         │  services/ conversation, orchestration,       │
│                               │         │            schema-sync scheduler              │
│                               │         │  store/   SQLite metadata DB (audit + cache)  │
└──────────────────────────────┘         └─────────────────────────────────────────────┘
            :3000                                            :8000
                                          Vector index + metadata DB persisted in a volume
```

### Backend modules (`backend/app/`)
| Module | Responsibility |
| :-- | :-- |
| `core/config.py` | Central settings (env-overridable). |
| `core/session.py` | Server-side session store; Fernet-encrypts connection strings; issues opaque `session_id`s. |
| `core/logging_config.py` | Logging with a credential-redaction filter. |
| `db/db_manager.py` | Dynamic engine creation/caching, schema introspection, query execution (no row cap). |
| `sql/safety.py` | AST-based `SELECT`-only validation via SQLGlot. |
| `llm/provider.py` | Multi-provider LLM calls through LiteLLM; JSON parsing. |
| `llm/prompts.py` | System + user prompt assembly (schema, examples, history, correction). |
| `rag/vector_client.py` | Shared ChromaDB persistent client. |
| `rag/schema_indexer.py` | Full-vs-RAG decision, schema embedding/retrieval, staleness tracking. |
| `rag/example_store.py` | Few-shot verified `(question, SQL)` storage and semantic retrieval. |
| `services/conversation.py` | In-memory multi-turn history per `conversation_id`. |
| `services/query_service.py` | Orchestrates the whole NL→SQL→execute pipeline. |
| `services/scheduler.py` | APScheduler job that re-indexes stale schemas. |
| `store/metadata_db.py` | SQLite audit log + SQL (query) cache. |
| `api/schemas.py`, `api/routes.py` | Pydantic models and HTTP endpoints. |
| `main.py` | App wiring, CORS, lifespan (DB init + scheduler). |

### Frontend components (`frontend/src/`)
| File | Responsibility |
| :-- | :-- |
| `App.jsx` | State + orchestration of connect/query/execute/teach/sync. |
| `api.js` | Thin fetch client (relative `/api` URLs). |
| `components/ConnectionModal.jsx` | Connection string, provider/model, approval-gate toggle, sample chips. |
| `components/SchemaBrowser.jsx` | Sidebar: connection status, table/column tree, Sync/Disconnect. |
| `components/ChatPanel.jsx` | Small conversational chat + example prompts. |
| `components/ResultsPanel.jsx` | Large panel with Results / Chart / SQL tabs, approval banner, Teach Agent. |
| `components/ResultsGrid.jsx` | Paginated table + CSV export. |
| `components/ChartVisualization.jsx` | Interactive Plotly renderer; binds the LLM's `chart` spec column-refs to result arrays (`react-plotly.js`). |

A full sequence diagram of the flow lives in [implementation_plan.md](implementation_plan.md).

---

## Request flow

1. **Connect** (`POST /api/connect`) — connectivity tested, dialect + schema inspected, connection string encrypted and stored server-side; only an opaque `session_id` returns to the browser. Large schemas are pre-indexed for RAG.
2. **Ask** (`POST /api/query`) — resolve session → retrieve few-shot examples → build schema context (full or RAG) → add conversation history → obtain SQL: **reuse cached SQL** for this question/context if present, otherwise the LLM generates `{sql, explanation, chart}` and the SQL is cached.
3. **Validate** — SQLGlot enforces a single read-only `SELECT` (also re-validated on cache reuse).
4. **Gate** — if the session's approval gate is on, the SQL is returned for review (no execution yet); otherwise it auto-runs.
5. **Execute** — the SQL runs **live** every time (results are never cached); a DB error triggers one LLM self-correction retry. Full results stream back (no row cap).
6. **Record** — the turn is added to conversation memory and an audit entry is written.
7. **Render** — results grid + interactive Plotly chart in the large panel; the chat shows the explanation.

---

## API reference

Base path: `/api` (proxied by the frontend; direct at `http://localhost:8000`).

| Method & path | Purpose | Key fields |
| :-- | :-- | :-- |
| `POST /connect` | Validate + open a session | `connection_string`, `provider?`, `model?`, `approval_gate?` → `session_id`, `dialect`, `table_count`, `schema_mode`, `tables` |
| `POST /query` | NL → SQL (+ execute if no gate) | `session_id`, `question`, `conversation_id?`, `provider?`, `model?` → `sql`, `explanation`, `chart`, `data?`, `sql_cached`, `pending_approval` |
| `POST /execute` | Run a (validated) SQL string | `session_id`, `sql`, `question?`, `conversation_id?` → `sql`, `data` |
| `POST /examples` | Teach the Agent | `session_id`, `question`, `sql` |
| `GET /examples` | List verified examples | `session_id` |
| `POST /sync` | Force schema re-index | `session_id` |
| `POST /settings` | Update provider/model/gate | `session_id`, `provider?`, `model?`, `approval_gate?` |
| `GET /audit` | Recent audit entries | `session_id`, `limit?` |
| `DELETE /session/{id}` | Disconnect/clear session | — |
| `GET /health` | Liveness | — |

---

## Security model

- **Credential encryption** — a transient Fernet key is generated at process start (held only in RAM). Connection strings are encrypted and kept in a server-side store; the browser receives only a random `session_id`.
- **Read-only enforcement** — `sql/safety.py` parses every query and rejects anything that isn't a single `SELECT` (no `INSERT/UPDATE/DELETE/DDL`, no stacked statements).
- **Access control delegated to the database** — the agent connects with the user's own credentials, so row/column permissions are enforced by the database itself. The agent does **not** implement its own RBAC or column masking by design.
- **No credential logging** — a logging filter redacts passwords from any log line.
- **Audit trail** — every query (question, SQL, status, row count, provider/model) is persisted.

---

## Configuration

All settings live in [backend/.env](backend/.env) (template: [backend/.env.example](backend/.env.example)).

| Variable | Default | Meaning |
| :-- | :-- | :-- |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | — | LLM keys (set the one(s) you use). |
| `DEFAULT_PROVIDER` / `DEFAULT_MODEL` | `openai` / `gpt-4o-mini` | Default LLM. |
| `DATA_DIR` | `/app/data` | Where the metadata DB + Chroma index live. |
| `CORS_ORIGINS` | `*` | Allowed origins. |
| `SCHEMA_RAG_THRESHOLD` | `15` | Table count above which Schema RAG activates. |
| `SCHEMA_RAG_TOP_K` | `8` | Tables retrieved in RAG mode. |
| `SCHEMA_SYNC_DAYS` | `7` | Staleness threshold for cached schema indexes. |
| `SCHEMA_SYNC_INTERVAL_HOURS` | `6` | How often the scheduler checks for stale schemas. |
| `EXAMPLE_TOP_K` | `3` | Few-shot examples injected per query. |
| `MAX_HISTORY_TURNS` | `8` | Conversation turns kept for context. |
| `CACHE_ENABLED` | `true` | SQL (query) caching — reuses generated SQL; results are always live. |

---

## Local development

**Backend**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload                        # http://localhost:8000
```

**Frontend**
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (proxies /api to localhost:8000)
```

---

## Project layout

```
sql_Agent/
├── backend/
│   ├── app/
│   │   ├── core/        # config, session/encryption, logging
│   │   ├── db/          # db_manager
│   │   ├── sql/         # safety (SQLGlot)
│   │   ├── llm/         # provider (LiteLLM) + prompts
│   │   ├── rag/         # vector client, schema_indexer, example_store
│   │   ├── services/    # conversation, query_service, scheduler
│   │   ├── store/       # metadata_db (audit + cache)
│   │   ├── api/         # schemas + routes
│   │   └── main.py
│   ├── scripts/seed_data.py   # sample DB generator
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env(.example)
├── frontend/
│   ├── src/
│   │   ├── components/  # ConnectionModal, SchemaBrowser, ChatPanel,
│   │   │                #   ResultsPanel, ResultsGrid, ChartVisualization
│   │   ├── App.jsx, api.js, main.jsx, styles.css
│   ├── Dockerfile, nginx.conf, vite.config.js
├── docker-compose.yml
├── implementation_plan.md     # design doc + sequence diagram
└── README.md
```

---

## Operations cheat-sheet

```bash
docker compose up --build              # build + run (foreground)
docker compose up -d                   # run detached
docker compose up -d --force-recreate backend   # reload backend/.env changes
docker compose logs -f backend         # tail backend logs
docker compose run --rm backend python scripts/seed_data.py   # seed samples
docker compose down                    # stop (keeps the data volume)
docker compose down -v                 # stop + wipe seeded data/index
```

---

## Scope & limitations

- **RBAC / column masking** are intentionally out of scope — enforced by the connected database via the supplied credentials.
- **No row limits** — full result sets are returned (e.g. financial statements must be complete); very large results are paged in the grid and exportable as CSV.
- **Sessions are in-memory** — a backend restart invalidates sessions; users reconnect (credentials are never persisted).
- **First query in a fresh container is slower** — ChromaDB downloads its embedding model on first use.
- **MSSQL** needs an extra driver to be added.

---

## Roadmap

The product is feature-complete for the documented scope. Natural extensions:
- Persistent sessions (e.g. Redis) surviving restarts.
- Distinct-value sampling for low-cardinality columns (prevents the model guessing values that don't exist).
- Streaming / file export for very large result sets.
- Saved dashboards from frequent queries.
- MSSQL driver out of the box.

---

## Disclaimer

This project was produced with the assistance of AI tools across its lifecycle:

- The original **idea was polished using GPT**.
- The **implementation plan was developed through Antigravity**.
- The **implementation was completed through Claude Code**.

All AI-generated content was reviewed and integrated into the working system documented above.
