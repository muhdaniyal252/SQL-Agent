# SQL Agent MVP Implementation Plan (Updated)

SQL Agent is an AI-powered assistant designed to enable non-technical business users to query databases using natural language. It supports dynamic database connections for any standard relational database (RDBMS), retrieves relevant schema metadata (with RAG for large schemas), holds a multi-turn conversation, and executes queries safely using different LLMs (Gemini, Claude, GPT).

---

## 1. Problem Statement & Solution

### The Problem
* **Accessibility Gap**: Non-technical stakeholders cannot write SQL to retrieve insights, creating dependency on analysts.
* **Database Fragmentation**: Organizations use various databases (PostgreSQL, SQLite, MySQL, Oracle, SQL Server); a rigid, single-database agent is not viable.
* **Scale Variance**: Databases range from tiny (few tables/columns) to massive ERP structures (hundreds of tables, thousands of columns).

### The Solution
A general, multi-RDBMS database agent that:
* Prompts the user to enter a database connection string when starting a session and holds it **server-side** under an opaque session id (never returned to the browser in any form).
* Dynamically inspects the target database dialect and schema size.
* Automatically decides whether to inject the full schema (for small databases) or use semantic Schema RAG (for large databases).
* Holds a **multi-turn conversation**: follow-up questions reuse prior turns for context ("now break that down by region").
* Allows analysts to "Teach the Agent" by saving verified question-to-SQL examples, which are retrieved via semantic search and injected into LLM prompts as few-shot guides.
* Validates queries (SELECT-only), runs them either automatically or behind a per-session **approval gate**, and streams large datasets back as files or pageable previews.
* Uses the LLM to automatically determine the best data visualization format (charts, axes) and renders it on the fly.
* Logs every query for audit, and caches repeated queries to cut cost and latency.
* Supports customizable LLMs (Gemini, GPT, Claude).

### Explicitly Out of Scope (delegated to the database)
* **RBAC and column-level masking are NOT handled by the agent.** Because the user supplies their own connection string at session start, all row/column permissions are enforced by the target database under that credential. If a user is not permitted to see certain data, the database itself rejects or hides it. The agent does not attempt to re-implement database access control.

---

## 2. Technical Stack

| Layer | Technology | Rationale |
| :--- | :--- | :--- |
| **Frontend** | React (Vite) + Vanilla CSS | Chat-centric, dark-themed console: a **large results panel** (paginated grid + chart) alongside a **small conversational chat** for the dialogue, plus a connection manager, schema view, export options, and a SQL editor. |
| **SQL Editor** | CodeMirror or Monaco Editor | Lightweight browser editor for syntax-highlighted SQL query tweaking and execution. |
| **Visualizations** | Recharts or Chart.js | Renders dynamic line, bar, pie, and scatter charts automatically based on metadata. |
| **Backend** | FastAPI (Python) | High performance, supports asynchronous background tasks, and features rich drivers for diverse databases. |
| **ORM / Database Engine** | SQLAlchemy (Dynamic engines) | Allows dynamic connection string parsing and metadata inspection for SQLite, Postgres, MySQL, Oracle, MSSQL, etc. |
| **Session & Encryption** | Cryptography (Fernet) + server-side session store | Connection strings are encrypted and held **server-side**, keyed by an opaque session id. |
| **LLM Provider Layer** | LiteLLM / Native Clients | Seamless execution of SQL generation and explanation prompts using **Gemini**, **GPT**, and **Claude**. |
| **Embeddings** | `sentence-transformers` (local, default) with a pluggable provider-embedding option | Powers Schema RAG and the few-shot example store without a mandatory paid API call. |
| **Schema & Example Index**| ChromaDB or FAISS (Local/InMemory) | Vectors to index database structures (Schema RAG) and store user-corrected SQL example pairs (Few-Shot Prompting). |
| **SQL Parsing & Security**| SQLGlot | For AST-based query validation. Verifies query safety and forces SELECT-only access irrespective of database dialect. |
| **Metadata / Audit DB** | SQLite (default) / Postgres | Persists audit log of queries and the query result cache. |

---

## 3. Project Flow & Architecture

Below is the updated connection, conversation, execution, and visualization flow:

```mermaid
sequenceDiagram
    autonumber
    actor User as Business User
    participant FE as React Frontend
    participant BE as FastAPI Backend
    participant Sess as Server Session Store
    participant Cache as Query Cache + Audit DB
    participant VectorDB as Vector Store (ChromaDB)
    participant LLM as LLM (Gemini/GPT/Claude)
    participant DB as Target Database (SQLite/Postgres/Oracle)

    Note over User, FE: Step 1: Secure Connection
    User->>FE: Enters connection string & LLM configs
    FE->>BE: POST /api/connect { connection_string }
    BE->>BE: Encrypt connection string (Fernet)
    BE->>Sess: Store encrypted string, return opaque session_id
    BE->>DB: Try connection & test query
    BE-->>FE: Return Connection Success + session_id

    Note over User, FE: Step 2: Conversational Query & Few-Shot Injection
    User->>FE: Ask question ("Monthly revenue comparison")
    FE->>BE: POST /api/query { question, session_id, conversation_id, provider, model }
    BE->>Sess: Resolve session_id -> decrypt connection string

    BE->>VectorDB: Semantic lookup on verified examples for current connection
    VectorDB-->>BE: Top-3 relevant question/SQL examples

    BE->>LLM: Send question + conversation history + schema + few-shot examples
    LLM-->>BE: Returns SQL + Explanation + Recommended Chart Config (JSON)
    BE->>BE: Validate SQL (SELECT-only via SQLGlot)

    alt Approval gate ON (per-session setting)
        BE-->>FE: Return SQL + explanation (await user approval)
        User->>FE: Reviews / edits SQL, clicks Run
        FE->>BE: POST /api/execute { sql, session_id }
    end

    Note over BE, DB: SQL now exists -> cache keyed by (conn, normalized SQL)
    BE->>Cache: Check cache for identical (conn, normalized SQL)
    alt Cache hit
        Cache-->>BE: Cached result set
    else Cache miss
        BE->>DB: Run query
        opt DB error
            DB-->>BE: Error
            BE->>LLM: Send error for one corrective retry
            LLM-->>BE: Corrected SQL
            BE->>DB: Re-run corrected query
        end
        DB-->>BE: Return data (streamed/paged, no row cap)
        BE->>Cache: Store result
    end
    BE->>Cache: Write audit log entry
    BE-->>FE: Return { data, sql, explanation, chart_config }

    Note over FE, User: Step 3: Interactive Rendering
    FE->>FE: Parse chart_config & render dynamic Recharts chart
    FE->>User: Large results panel (grid + chart) + chat reply in small panel
```

---

## 4. Key Architectural Updates & Concerns Addressed

### Server-Side Session & Credential Handling
* The backend generates a secure symmetric key (`Fernet`) at startup, held only in server RAM.
* On `POST /api/connect`, the connection string is validated, encrypted, and stored in a **server-side session store** keyed by a randomly generated opaque `session_id`.
* The frontend only ever holds the `session_id` — never the credentials or any encrypted form of them. This minimizes the XSS blast radius.
* The backend resolves `session_id` → decrypts the connection string on demand for each query.
* Sessions are in-memory for the MVP (a server restart invalidates sessions and requires reconnect); this is acceptable and explicit.

### Multi-Turn Conversation
* Queries are conversational. Each `/api/query` carries a `conversation_id`; the backend keeps recent turns (questions, generated SQL, brief result summaries) and injects them into the LLM prompt so follow-ups resolve naturally.
* Conversation history is trimmed/summarized to stay within token budgets for long sessions.

### Configurable Execution Gate (per session)
* A per-session setting controls behavior:
  * **Auto-run**: generate SQL, validate, execute, and return results in one round trip.
  * **Approve-then-run**: generate and return SQL + explanation first; the user reviews/edits in the SQL editor and explicitly triggers `/api/execute`.
* Safety validation (SELECT-only) is applied identically in both modes and to any user-edited SQL.

### SQL Safety & Self-Correction
* **SELECT-only enforcement** via SQLGlot AST inspection, dialect-agnostic; multiple statements and write constructs are rejected.
* **Self-correction loop**: if execution fails with a DB error, the error is fed back to the LLM for **one** corrective retry before surfacing the failure to the user.
* **No row limits**: full result sets are returned (some queries, e.g. financial statements, are only meaningful complete). Large results are handled by **streaming / file export and pageable previews**, not truncation.

### Query Caching & Audit Logging
* **Cache**: results of repeated identical queries (keyed by connection + normalized SQL) are cached to reduce cost and latency.
* **Audit log**: every query is persisted to the metadata DB with user/session, timestamp, question, generated SQL, execution status, and row count. Plaintext credentials are never logged.

### Few-Shot SQL Example Store ("Teach the Agent")
* **Motivation**: LLMs write more accurate SQL for complex schemas when given relevant `(Question, Verified SQL)` pairs.
* **Storage**: a local vector index namespace keyed by the hash of the connection string. When a user/analyst edits SQL and runs it successfully, **"Teach Agent"** saves the pair; the question is embedded and stored in ChromaDB.
* **Retrieval**: on each query, up to 3 semantically closest examples are injected into the LLM prompt.

### Schema Scaling & Autonomous Synchronization
* The agent injects the full schema for small databases and switches to **Schema RAG** above a configurable size threshold (`SCHEMA_RAG_THRESHOLD`).
* **Autonomous Sync Scheduler**: a background task re-checks schemas; `SCHEMA_SYNC_DAYS` (default `7`) sets the staleness threshold for cached/indexed schemas.
* **Manual Sync Trigger**: a **"Sync Schema"** button forces immediate re-indexing.

### Interactive SQL Editor
* The results tab integrates a code editor (CodeMirror / `@uiw/react-textarea-code-editor`) for modifying and executing SQL. Edited queries pass the same safety checks.

### Automated Visualization Mapping
* The LLM returns a structured JSON visualization spec alongside the SQL:
  ```json
  {
    "sql": "SELECT date, SUM(amount) AS revenue FROM ...",
    "explanation": "Here is your monthly revenue...",
    "visualization": {
      "recommended_chart": "line",
      "x_axis": "date",
      "y_axis": "revenue",
      "title": "Monthly Revenue Trend"
    }
  }
  ```
* The frontend reads the `visualization` object and renders the corresponding `Recharts` graph (Line, Bar, Pie, Area) automatically.

### NL-Input UX
* **Example prompts/templates** are surfaced to guide non-technical users into good first questions.
* The interface is **chat-centric**: a large panel shows results (grid + chart); a smaller conversational chat carries the back-and-forth dialogue.

---

## 5. Modular Structure & Build Phases

Code is organized into `/backend` and `/frontend`, with the backend split into clear, swappable layers.

```
backend/
  api/          # FastAPI routers only (connect, query, execute, examples, sync)
  core/         # config, session store, Fernet key mgmt, logging
  db/           # db_manager: dynamic engines, introspection, execution
  llm/          # provider abstraction (LiteLLM) + prompt templates
  rag/          # schema_indexer + example_store (shared embedding client)
  sql/          # SQLGlot safety/validation, self-correction helper
  services/     # orchestration tying llm + rag + db + sql together
  store/        # metadata/audit DB + query cache
```

### Phases (each independently testable)
* **Phase 1 — Vertical slice**: SQLite + Postgres; server-side session connect; full-schema injection; conversational `/api/query`; SELECT-only validation; configurable execution gate; results grid + explanation; audit logging. *(No RAG, viz, teach-agent, or cache yet.)*
* **Phase 2**: Schema RAG (size threshold), "Teach the Agent" few-shot store, self-correction loop, query cache.
* **Phase 3**: Auto-visualization, interactive SQL editor, sync scheduler, additional dialects (MySQL/Oracle/MSSQL).
* **Phase 4**: Streaming/file export for very large results, polish, hardening.

---

## 6. Backend Components

#### [NEW] backend/requirements.txt
* Core: `fastapi`, `uvicorn`, `sqlalchemy`, `pydantic`, `sqlglot`, `cryptography`, `apscheduler`.
* LLM & Vector Store: `litellm`, `google-genai`, `openai`, `anthropic`, `chromadb`, `sentence-transformers`.
* Database Drivers: `pymysql`, `psycopg2-binary`.

#### [NEW] backend/core/config.py
* Central settings: `SCHEMA_SYNC_DAYS`, `SCHEMA_RAG_THRESHOLD`, default LLM/provider, cache settings.

#### [NEW] backend/core/session.py
* Fernet key generation on startup; server-side session store; `create_session`, `resolve_session` (decrypt on demand).

#### [NEW] backend/store/audit.py & backend/store/cache.py
* Audit log writer (query, session, timestamp, SQL, status, row count) and query result cache (connection + normalized SQL key).

#### [NEW] backend/db/db_manager.py
* Dynamic SQLAlchemy engine creation, connection caching, connection testing.
* Metadata extraction (tables, columns, types, foreign keys); query execution with streaming.

#### [NEW] backend/sql/safety.py
* SQLGlot SELECT-only validation; rejects writes/multiple statements; self-correction retry helper.

#### [NEW] backend/llm/provider.py & backend/llm/prompts.py
* LiteLLM-based provider abstraction; prompt templates assembling schema + few-shot examples + conversation history + visualization spec instruction.

#### [NEW] backend/rag/schema_indexer.py & backend/rag/example_store.py
* Embeds/retrieves schemas for connection hashes in RAG mode; manages verified `(question, SQL)` example pairs via semantic search.

#### [NEW] backend/services/query_service.py
* Orchestrates: resolve session → cache check → few-shot lookup → schema context → LLM call → validation → (gate) → execution + self-correct → cache + audit.

#### [NEW] backend/api/main.py (routers)
* `POST /api/connect`: validate connection string, create server-side session, return `session_id`.
* `POST /api/sync`: force manual schema re-indexing.
* `POST /api/query`: conversational NL-to-SQL; returns SQL/explanation (and data if auto-run).
* `POST /api/execute`: run a SQL string after safety validation.
* `POST /api/examples`: save a corrected `(question, sql)` pair for few-shot.

---

## 7. Frontend Components

#### [MODIFY] frontend/src/App.jsx
* **DB Connection Modal** at startup; stores the returned `session_id`.
* **Chat-centric layout**: large results panel (paginated grid + chart) + small conversational chat panel.
* **Schema browser** with a **Sync Schema** button.
* **SQL Tab** with interactive editor for manual edits + execution.
* **Execution-gate toggle** (auto-run vs approve-then-run) per session.
* **"Teach Agent"** button to save the current query as a verified example.
* **Example prompts/templates** surfaced for first-time users.

#### [NEW] frontend/src/components/ChartVisualization.jsx
* Selects and renders the correct chart (Bar, Line, Pie, Area) from the LLM's `visualization` JSON.

---

## 8. Verification Plan

### Automated Tests
* Session store: `session_id` is opaque and credentials are never returned to the client; restart invalidates sessions.
* SQL safety: write/multi-statement queries are rejected across dialects.
* Self-correction: a deliberately broken query triggers exactly one corrective retry.
* Few-shot: semantic lookup returns the expected matched examples.
* Cache & audit: repeated query hits cache; every query produces an audit record with no plaintext credentials.

### Manual Verification
* Enter credentials; confirm via server logs/DB that the plaintext connection string is never logged or persisted unencrypted.
* Run a multi-turn conversation (e.g. ask a question, then "break it down by month") and confirm context carries over.
* Toggle the execution gate and confirm approve-then-run behavior.
* Write a SQL correction, click "Teach Agent", re-ask a similar question, and verify the corrected example is used.
