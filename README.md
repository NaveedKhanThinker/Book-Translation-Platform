# Book Translation Studio

Self-contained local web studio for digitizing, translating, reviewing, and previewing historical and multilingual books. Built with **FastAPI**, **PostgreSQL**, **Vite / vanilla JS**, and a pure-Python HTTPS **LLM Batch Gateway** (`app/llm_gateway.py`) — **no provider SDKs** and **no agent frameworks**.

See [architecture.md](architecture.md) and the [ADR index](adr/README.md) for the broader design decisions.

---

## Local setup

Run the Python API and Vite frontend natively so reloads and debugging work smoothly. Docker is only needed for PostgreSQL, Temporal, and MinIO.

### Prerequisites
- **Docker Desktop**
- **Python 3.10+**
- **Node.js 20+** and `npm`

### 1. Configure environment
Copy `.env.example` to `.env` inside `book-translation-platform/` and set `CREDENTIAL_ENCRYPTION_KEY`:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Key environment variables:
- `DATABASE_URL` — PostgreSQL connection string (default: `postgresql+psycopg://studio:studio@127.0.0.1:5432/studio`).
- `CREDENTIAL_ENCRYPTION_KEY` — Fernet key used to encrypt API keys stored via **Settings**.
- `DATA_DIR` — Local directory for uploaded files and structured logs (`studio.log`).
- `LLM_ARCHIVE_DIR` — Block-storage directory for immutable archived LLM requests, raw provider responses, and errors (ADR 0014).

API keys are resolved in order:
1. Encrypted keys saved in **Settings** (PostgreSQL)
2. Environment variables (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`)
3. Optional gitignored `config.md` in the parent repository root

### 2. Start infrastructure
```powershell
docker compose up -d
```
- **MinIO console:** `http://localhost:9001`
- **Temporal UI:** `http://localhost:8088`

### 3. Start backend & frontend
Open two PowerShell windows in `book-translation-platform/`:

```powershell
# Window 1 — FastAPI backend (http://127.0.0.1:8000, docs at /docs)
.\start-backend.ps1

# Window 2 — Vite dev server (http://localhost:5173)
.\start-frontend.ps1
```

On startup, the backend automatically:
- Creates/migrates PostgreSQL tables (`projects`, `runs`, `pages`, `batches`, `batch_plans`, `findings`, `credentials`, `cost_ledger`, `benchmark_snapshots`, `app_settings`, `model_catalog`, `translation_layers`, `translation_pages`, `translations`).
- Seeds the curated **13-model catalog** (Anthropic, OpenAI, Google) with **standard** and **Batch API (50%)** pricing without deleting any existing models.
- Starts a background poller thread that checks every `submitted` secondary-translation batch **5 seconds after startup**, then every **60 seconds**, automatically archiving raw responses and importing completed pages into PostgreSQL.

### 4. (Optional) Import the 30-page Âşıkpaşazâde pilot
In a third PowerShell window:

```powershell
.\.venv\Scripts\Activate.ps1
python .\import_pilot.py
```

Imports all 30 page JSON records and scans, the 3 Opus digitization batches, 3 Carbon review batches, review findings, costs, and 7 pre-pilot API-key benchmark snapshots. Safe to rerun; pass `--force` to replace an existing seed project. For projects imported before historical ordering was added, run `python .\backfill_run_history.py`.

Stop infrastructure with `docker compose down` (add `-v` only if you want to wipe local volumes).

---

## Screens & current features

| Screen | What it does |
|---|---|
| **Library** | Create book projects, inspect per-book and portfolio incurred costs, open a project. |
| **Book** | Page-by-page reader with pinned/zoomable scan viewer, aligned text layers (Ottoman Arabic, Latin transliteration, modern Turkish), and Carbon review findings. **Sidebar page index is color-coded by status** (`Open` amber with count badge, `Accepted` green, `Amended` blue, `Rejected` red, `None` neutral). **Decided findings (`accepted`, `rejected`, `amended`) collapse automatically** with a `Show ▾` toggle. |
| **Preview** | Renders the stored page JSON as a continuous book (up to 40 pages per view) in any single layer or side-by-side comparison. Handles headings, poetry line breaks, footnotes, marginalia, RTL Nastaliq fonts, text size, page furniture toggle, and standalone **HTML export** (no AI). |
| **Benchmarks** | Compares benchmark snapshots and includes a **Plan a benchmark** form with model + reasoning-effort pickers (up to a configurable max, default **5**, editable in **Settings → Benchmarks**) and judge effort controls. |
| **Batches** | Full **batch manifest & grid** persisted in `batch_plans` (34 batches covering PDF 1–337 for the imported pilot), showing pages stored, translation status, AI review status, human review progress, open findings, cost, and next-step actions. Click **Pages ▾** to open color-coded page chips into a batch-scoped reader with `← Batches` and `Next needing decision`. Includes **Add a new language from existing translation** (modal asking for source layer, target language, AI model, reasoning effort, with a **cheaper-model suggestion** when an expensive model is chosen; secondary translations are **not** AI-reviewed). In-progress batches lock as disabled **`Translating…`** and auto-poll in the background; use **`Check N in progress`** in the header for an immediate check of all running batches. |
| **Cost Explorer** | Portfolio spend from the cost ledger, with project and cost-type charts, a recorded-spend timeline, filters, and drilldowns by language, model, translation run, and batch. Prior retranslation attempts remain visible as separate cost entries. |
| **Models** | Separate configuration screen for the curated **model registry** (Anthropic, OpenAI, Google). Displays **Batch API pricing (50% of standard)**, cost tier (`cheaper` / `expensive` / `unknown`) against a configurable batch output threshold (default `$5.00/1M`), default reasoning effort, and independent **Primary** / **Secondary** enable toggles. Includes **Refresh via LLM now** (calls an available API key for a single combined JSON registry; **only adds/updates, never removes** existing models). |
| **Settings** | Encrypted BYOK provider credentials (`anthropic`, `google`, `openai`) and configurable benchmark max-configuration limit. |

---

## Optional all-in-Docker run

```powershell
docker compose -f docker-compose.yml -f docker-compose.full.yml up --build
```

UI: `http://localhost:3000` · API docs: `http://localhost:8000/docs`.

---

## Current implementation boundary

- **Secondary-language translations** (`app/llm_gateway.py`) are fully decoupled from `asikpasazade-benchmark` — pure Python stdlib HTTPS, **no CLI**, **no provider SDKs**, state in PostgreSQL, full request/response/error archives on block storage (`LLM_ARCHIVE_DIR`), structured logs in `DATA_DIR/studio.log`, and automatic background polling.
- **Primary digitization / pilot bridge** for the imported Âşıkpaşazâde book still uses the local Python Opus batch pipeline (`asikpasazade-benchmark`). Generalized PDF extraction and primary batch execution for arbitrary new books (via `llm_gateway.py`) are pending; `/launch` returns HTTP 501.
- Authentication, Alembic migrations, S3/MinIO object-store adapter, and applying accepted corrections back into versioned text remain to implement. Run locally on a trusted machine.

## Editing AI instructions

The backend reads UTF-8 Markdown from [app/prompts](app/prompts) when preparing each new batch or model registry refresh. Local edits apply on the next request. Rebuild the API image for Docker deployments.

- [translation.md](app/prompts/translation.md) introduces the task. Keep `{source_label}`, `{target_label}` and `{direction}` in this template. [request.md](app/prompts/request.md) uses the two language labels before the source data.
- [styles](app/prompts/styles) contains the three presets. Custom instructions come from the language settings saved in PostgreSQL.
- [spelling.md](app/prompts/spelling.md) introduces the selected [source](app/prompts/sources), [target](app/prompts/targets) and [language pair](app/prompts/pairs) guidance. Turkish and Ottoman Turkish share the Turkish pair examples.
- [output-contract.md](app/prompts/output-contract.md) contains the fixed page, block and proper name requirements. Keep its JSON example consistent with the response parser.
- [model-registry.md](app/prompts/model-registry.md) supplies the model catalog refresh instructions.

## Project structure

- `app/main.py` — FastAPI API, SQLAlchemy models, batch plan, secondary-translation endpoints, and background poller.
- `app/llm_gateway.py` — Self-contained pure-HTTPS Batch API gateway (OpenAI, Anthropic, Google), `ArtifactStore`, and structured logger.
- `app/model_catalog.py` — Curated model registry, batch (50%) cost-tier categorization, and on-demand LLM registry refresh.
- `app/requirements.txt` — Backend dependencies (no LangGraph, no provider SDKs).
- `web/` — Vite frontend (`app.js`, `jobs.js`, `jobs_controller.js`, `preview.js`, `models.js`, `model_picker.js`, `styles.css`).
- `docker-compose.yml` / `docker-compose.full.yml` — Local infrastructure and optional full container stack.
- `start-backend.ps1` / `start-frontend.ps1` — Native local dev scripts.
- `import_pilot.py` / `backfill_run_history.py` — Pilot seed and history utilities.
- `diagrams/` — Editable SVG generator and architecture diagrams.
- `adr/` — Architecture decision records.
