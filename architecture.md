# AI Book Digitization, Translation and Evaluation Studio

## Product and technical architecture

**Decision records:** [ADR index](adr/README.md) · **Diagrams:** [System architecture](diagrams/system-architecture.svg), [AI workflow](diagrams/ai-workflow.svg), [Book lifecycle](diagrams/book-lifecycle.svg), [Review and correction](diagrams/review-correction.svg), [Usage and cost](diagrams/usage-and-cost.svg)

![System architecture](diagrams/system-architecture.svg)

**Design status:** Living architecture document — reflects the implemented local studio (`FastAPI` + `PostgreSQL` + `Vite` + pure-HTTPS `llm_gateway.py`) alongside planned target capabilities.  
**Scope:** A reusable web application for historical and multilingual books, from benchmark design to published digital editions.

## 1. Product vision

Build a general-purpose studio in which a user creates a separate project for each book, selects source and target languages, designs a fair benchmark, compares AI models and reasoning configurations, chooses a production strategy, translates the book in batches, reviews the results, resolves findings and exports a digital edition. Every operation should be accessible through the UI, including API credential setup, prompt management, cost estimation, submission, monitoring, selective retry and approval. Costs belong to their book project, while an authorized portfolio view sums costs across projects.

The existing Âşıkpaşazâde project establishes the starting point. It benchmarked nine configurations with three judges, selected Opus high and Carbon medium, processed 30 consecutive pages in three batches, produced three aligned textual representations, and delivered a navigable HTML review report. The current code has a working digitization and review pipeline, a structured audit trail and a separate Urdu plan/submission stage. The new product should generalize those capabilities and complete the downstream translation lifecycle.

The fundamental product distinction is between **a book, its source pages, a benchmark, a production workflow and a versioned edition**. A book may have multiple benchmarks, different translation strategies for different languages, several model configurations and multiple versions of the final text. The system needs to retain all of that history.

### Design principles

| Principle | Product implication |
|---|---|
| Source fidelity | Original files, page positions, scan hashes and source evidence are preserved. |
| Reproducibility | Every benchmark freezes selected pages, prompts, rubric, model identifiers, settings and prices. |
| Model independence | Providers and models are configured through a registry and adapters. The application can compare and combine them. |
| Language independence | Source language, script, representation, target language, reviewer explanation language and UI locale are explicit and independent. |
| Operator control | A user selects each paid benchmark, translation, review and retry operation. Optional automation can be enabled by policy for a particular project. |
| Auditability | Raw responses, validated records, provenance, usage, scores and corrections remain traceable to the original request. |
| Cost awareness | Every operation has a preflight estimate, usage ledger and an adjustable budget. |
| Project isolation | Each book project owns its runs, artifacts, budgets and costs; portfolio totals aggregate authorized projects without merging their ledgers. |
| Batch-first execution | Benchmark candidates, translation and model-based review use provider batch APIs exclusively; batch scheduling is a user choice. |
| Scholarly review | Review findings and suggested corrections are evidence for a decision. Accepted corrections create a new text version. |

## 2. Recommended technical stack

I recommend a modular application with one Python backend, separate worker processes and a dedicated web frontend. The existing pipeline can become a shared application package rather than being rewritten into another language.

| Layer | Recommended technology | Responsibility |
|---|---|---|
| Frontend | Vite + modular vanilla JS *(target: Next.js / React / TypeScript)* | Project workspace, batch grid, book preview, models config, benchmark planner and findings review |
| UI components | Custom responsive CSS *(target: Tailwind / shadcn/ui)* | Dense comparison tables, color-coded sidebar status, modals, RTL Nastaliq book preview |
| Document viewer | Built-in pinned/zoomable scan viewer *(target: PDF.js)* | Scan comparison alongside aligned text layers and review findings |
| API and domain logic | FastAPI + Pydantic | Typed REST API, configuration, validation and reusable services |
| Persistence | PostgreSQL + SQLAlchemy *(target: Alembic migrations)* | Relational entities, batch plans, model catalog, translation layers, findings, JSONB metadata and cost ledger |
| File storage | Local disk *(target: S3-compatible / MinIO)* | Source PDFs, rendered pages and exports |
| LLM I/O archive | Block-backed persistent volume (`LLM_ARCHIVE_DIR`) via `ArtifactStore` (`app/llm_gateway.py`) | Immutable assembled requests, raw provider batch responses and errors with SHA-256 hashes |
| Durable orchestration | PostgreSQL state + background poller thread *(target: Temporal)* | Long-running asynchronous batch polling, recovery across restarts and operator signals |
| LLM Gateway | Pure Python stdlib HTTPS (`app/llm_gateway.py`) | Self-contained OpenAI, Anthropic and Google Batch APIs, response archiving, structured logging (`studio.log`) and 50% batch cost accounting — **no provider SDKs, no CLI, no agent frameworks** |
| Model catalog | `app/model_catalog.py` + `model_catalog` table | Curated registry with standard & Batch (50%) pricing, cost-tier categorization, per-task primary/secondary toggles and on-demand LLM refresh (add/update only) |
| Authentication | OIDC-compatible identity provider | Accounts, workspaces, role membership and sessions |
| Secret storage | Cloud KMS-backed secret manager or Vault; encrypted local secret store in development | Bring-your-own API keys and credential versioning |
| Observability | OpenTelemetry, structured logs and metrics | Correlation across API calls, workflow activity, provider jobs, latency, failures and cost |
| Deployment | Docker Compose locally; managed containers, PostgreSQL, object storage and Temporal for hosted use | Development, reproducible deployment and independent scaling of workers |

Temporal is particularly relevant because provider batches may take hours, and the application must survive browser closure, server restarts and network problems. Its workflow history persists progress and completed operations. [Temporal durable execution](https://docs.temporal.io/durable-execution) and [Python workflow message passing](https://docs.temporal.io/develop/python/workflows/message-passing).

The shared LLM gateway serves semantic tasks directly over standard provider HTTPS APIs without an extra agent framework.

Use PostgreSQL as the application source of truth; Temporal stores execution history. Full LLM requests and responses are archived through the shared artifact service, independent of workflow histories. These responsibilities keep execution and application records distinct. A vector database is optional later for glossary retrieval and cross-page evidence search. The initial implementation can use relational indexes and full-text search. PostgreSQL also supports row-level access policies for workspace isolation. [PostgreSQL row-level security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

### System context

```mermaid
flowchart LR
    U[User / reviewer] --> UI[Next.js web studio]
    UI --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> OBJ[(Object storage)]
    API --> ARCH[(LLM artifact archive)]
    API --> AUTH[Identity / workspace access]
    API --> T[Temporal orchestration]
    T --> W[Python workers]
    W --> DB
    W --> OBJ
    W --> ARCH
    W --> G[LLM Gateway]
    W --> L[LLM gateway]
    G --> L
    L --> A[Provider adapters]
    L --> ARCH
    W --> S[Secret manager]
    A --> C[Anthropic Claude]
    A --> GG[Google Gemini Developer API]
    A --> O[OpenAI API]
    A -. Extension .-> X[Vertex AI / other providers]
    G --> R[Official provider documentation]
    UI <-->|Progress events| API
```

## 3. The user experience

### Navigation and primary screens

The workspace contains the following screens. Each screen is organized around what a user needs to decide and the artifacts that support the decision.

| Screen | Main actions and information |
|---|---|
| Library / portfolio | Create one project per book, upload source files, see each project's progress and cost, plus a total across projects |
| Book workspace | Page-by-page reader with color-coded sidebar status (`Open`, `Accepted`, `Amended`, `Rejected`, `None`), pinned scan viewer, aligned text layers and collapsible decided findings |
| Book preview | Continuous book view (no AI) for any single translation layer or side-by-side comparison, RTL Nastaliq rendering, footnotes, poetry formatting and standalone HTML export |
| Benchmarks | Compare model scores/costs and plan new benchmarks with per-model reasoning effort (configurable max, default 5) |
| Batches & costs | Persisted full-book batch manifest (`batch_plans`), batch grid with page-chip navigation, **Add a new language from existing translation** modal (with cheaper-model warning, no AI review for secondary languages), disabled **`Translating…`** state while pending, and **`Check N in progress`** button |
| Models config | Curated registry with **Batch API (50%)** pricing, cost-tier categorization, independent **Primary** / **Secondary** toggles, and manual **Refresh via LLM now** (never deletes models) |
| Settings | Encrypted BYOK provider credentials and configurable benchmark max-configuration limit |
| Benchmarks | Create a benchmark, choose candidate pages, prompts, rubric, model configurations and judges; preview estimated cost; run and compare |
| Model catalog | Browse providers, models, supported capabilities, reasoning settings, current pricing and history; refresh catalog; add custom deployments |
| Prompt studio | Create, edit, test, compare and version prompts; ask an agent for tailored suggestions |
| Strategy | Select benchmark winners, configure representations, target languages, reviewers, batch sizing, source dependencies and budget |
| Jobs | Plan, submit one, selected or all planned batches; monitor, download, validate and manually retry selected requests; inspect request/response logs and usage |
| Review workspace | Reproduce the pilot HTML reading experience; accept, reject or amend findings; preview and apply corrections individually or in selected batches |
| Edition viewer | Navigate pages, compare text columns, view or hide metadata and findings, edit selected passages, select versions |
| Dashboard / costs | Per-book and portfolio totals; benchmark-derived full-book estimates, completion coverage, live incurred and projected costs by request/batch/stage/model, failed-attempt spend, token and quality trends |
| Exports | Produce Markdown, HTML, JSON/JSONL and Excel; add DOCX/EPUB after the core pipeline works |
| Settings | API keys, available providers, reporting currency, UI locale, agent configuration, budget policies and access controls |

### Project home and review layout

The Library is the portfolio landing page. It lists one project card or row per book with title, source, stage progress, measured incurred spend, pending estimated spend, projected remaining spend and budget status. Its summary sums **measured incurred cost across all projects the signed-in user may view**, with filters by workspace, date, project and provider. A click opens the selected book's isolated workspace; switching books never mixes content, approvals, batches or budget limits.

```text
BOOK PROJECT  ·  Âşıkpaşazâde Tarihi
Source: Ottoman Turkish         Pages: 337      Budget: $___

Progress          Benchmark       Digitization      Reviews       Editions
                  9 candidates    30 / 337          30 / 337      3 layers

[New benchmark]  [Configure workflow]  [Plan next batch]  [Open review]

Jobs awaiting action                 Findings requiring decision
Batch 4 · planned                    10 major findings
Review 3 · validated                 23 unresolved items
```

The edition/review screen preserves the existing HTML report's page slider and grid, original scan, three aligned text representations, page and block metadata, glossary, ambiguous readings, translator notes, quality assessment, severity-coded findings, reviewer evidence and explanation, localized meaning impact and third opinion. Users can collapse the scan, choose two to four columns and adjust font size. It needs full RTL support for Ottoman Arabic script, Urdu, Arabic and Persian independently of the UI language. Language columns and finding explanations remain visible at the same content block when the user scrolls. A finding can compare two passages in the selected review language directly. The same workspace adds editable decisions and a selected-findings action tray; the static HTML remains an export.

```text
┌──────────────┬───────────────────────────────────────────────────────┐
│ Pages  [30]  │ PDF 19  |  Review score 90  |  Open findings 2          │
│ ━━━●━━━━ 337 │ [Scan] [Ottoman Arabic] [Latin] [Turkish] [Urdu] [···] │
│ 1 2 3 ...    │                                                       │
│ Findings     │ Source scan / zoom      Aligned block representations │
│ Major        │                                                       │
│ Language     │ Finding: changed actor in historical statement        │
│ Status       │ Reviewer evidence | candidate | proposed correction  │
│ Glossary     │ Meaning comparison in Urdu                            │
│ Notes        │ [Accept] [Reject] [Uncertain] [Request third opinion] │
│             │ [Amend suggestion] [Preview change] [Apply]            │
│ Selected: 4 │ [Preview selected changes] [Apply selected]            │
└──────────────┴───────────────────────────────────────────────────────┘
```

Page navigation supports a slider, direct page number, chapter navigation and next/previous finding. The viewer shows source PDF position and printed page label separately.

## 4. Complete lifecycle through the UI

![Book lifecycle from preparation to export](diagrams/book-lifecycle.svg)

### Step 1 — Create a book project

Create a distinct project for each book. The `books` record is the project root: it owns source editions and volumes of that book, benchmark revisions, workflow versions, batches, artifacts, reviews, usage and cost estimates. Reusing a credential or catalog model across projects does not combine their ledgers. A user may archive a project without deleting its audit history or changing portfolio totals for the selected reporting period.

1. Upload the source file and enter bibliographic details, edition, volume, author and optional notes.
2. Select source language and script, or request a language/script detection suggestion.
3. Generate page thumbnails and hashes, determine the page count, detect a text layer if present and index page types. The original PDF remains the source artifact.
4. Optional agent-assisted inspection identifies likely chapters, poetry, footnotes, marginalia and difficult scans. The user can edit classifications and the printed page mapping.
5. Define project languages, target representations, review explanation languages, glossary conventions and default cost budget.

The agent can recommend a document strategy such as scanned-image translation, faithful transcription followed by translation, or text-based translation where a verified text exists. The user confirms what constitutes the authoritative source for each workflow.

### Step 2 — Design a benchmark

The benchmark wizard has six tabs.

| Tab | User decisions |
|---|---|
| Pages | Select thumbnails, enter ranges, choose diagnostic pages or accept a stratified sampling suggestion. Mark prose, poetry, footnotes, poor scan, dense pages and continuations. |
| Task | Choose direct translation, transcription, transliteration, modernization, multi-representation digitization, or a text-to-text relay. Select source and target languages. |
| Models | Multi-select batch-capable catalog models; generate model × effort × chunk-size configurations; set temperature or other supported parameters and output ceilings. |
| Prompts | Select a versioned template, paste custom instructions, or ask the prompt agent to draft tailored instructions. |
| Judges | Select one or more reviewers and their efforts; configure weights, rubric, evaluation language, severity rules and prose/poetry metrics. |
| Budget | Preview sample pages, number of requests, predicted token usage, estimated costs by candidate and judge, and uncertainty. Freeze and approve the experiment. |

The application runs all selected model configurations against the same frozen benchmark pages. Parameters can vary only along the dimensions being compared. A benchmark can compare page sizes, output ceilings or different prompts as explicit experimental factors. For a fair model comparison, the source artifact and common task instructions remain identical wherever provider capability permits.

An optional benchmark-planning agent suggests representative pages using page classifications and a selected sample size. The user sees the proposed pages, rationale, any missing categories and the estimation of review effort. A seeded random or stratified selection can be generated reproducibly by deterministic code. Manual selection remains available.

### Step 3 — Execute benchmark candidates and evaluations

1. Freeze the benchmark specification and calculate the request matrix. For example, five pages × nine candidate configurations × three judges yields 45 candidate-page slots and 135 evaluation slots before accounting for chunk grouping.
2. Group requests into native provider batch jobs. Some providers require a single model per batch. The backend handles those constraints automatically and excludes models without a compatible batch API for this task.
3. The user submits one, selected, or all planned benchmark batches. The UI shows queue, provider batch IDs, per-model progress, usage, accumulated cost, stop reasons and invalid outputs as provider results become available.
4. Validated outputs receive anonymized candidate identifiers. Selected judges receive the identical source evidence, the anonymous candidate and the same versioned rubric. They may use an independently selected explanation language.
5. A failed or incomplete candidate remains visible in the benchmark. The user may retry it, retaining both attempts. The scoring policy can count failures as zero and show a separate successful-output-only average.
6. A benchmark can import external model outputs when the user translated pages through another application. Imported records retain their input/page provenance, execution source and unknown costs until measured usage is supplied.
7. The user can add a new candidate or judge after the initial experiment. Existing results and their scoring rules remain frozen; the additional evaluation receives its own run and is included in an updated comparison view.

### Step 4 — Compare and choose models

The result dashboard includes:

- Mean scores across judges, individual judge averages, score spread and independent-judge-only averages.
- Page-specific comparisons, prose-oriented and poetry metrics, note coverage and critical/major findings.
- Completion rate, token-limit failures, latency, cost per successful page, cost including failed attempts and projected full-book spend.
- A quality-versus-cost scatter plot and Pareto comparison. Filters select language, task, model family, reasoning level, judge and benchmark revision.
- An evidence viewer that opens the exact source scan, candidate output and reviewer findings for a selected page.

Once benchmark candidate and judge batch results arrive, the system derives observed input and output tokens **per page** for each model, task, effort, prompt, language, page type and pages-per-request configuration. A multi-page request retains one authoritative request-level charge; a transparent allocation distributes its usage across covered pages for estimation. The full-book projection multiplies representative per-page usage by the remaining page mix, adds measured per-request overhead and review stages, then applies the verified batch price for each selected model. Show sample size, mean/median and range, assumptions, estimated success cost and a separate failure/retry allowance. Recalculate the projection after each production batch using the new measurements; preserve the original benchmark estimate as a historical snapshot.

The strategy recommendation agent reads the published scores and usage aggregates and proposes model/effort combinations under the user's objectives. It may suggest a low-cost provisional configuration and a quality-focused configuration and explain the trade-offs, judge bias and the limits of the sample. Ranking calculations are performed by deterministic code. The agent provides interpretation. A user makes the final selection for each production stage and language.

### Step 5 — Configure a production workflow

The workflow builder is a DAG editor with common templates and editable stage cards. A stage declares its source, target representations or languages, model configuration, prompt version, batch size, validation contract and review policy.

For the Ottoman project, a default workflow is:

```mermaid
flowchart TD
    P[Original scanned pages] --> D[Digitization: Opus high]
    D --> A[Ottoman Arabic script]
    D --> L[Ottoman Latin script]
    D --> T[Modern Turkish]
    P --> R[Review: Carbon medium]
    A --> R
    L --> R
    T --> R
    R --> H[Source-based adjudication]
    H --> V[Approved edition snapshot]
    T --> U[Optional Urdu relay]
    T --> E[Optional English relay]
    P -. Direct translation option .-> U
    U --> Q[Urdu translation review]
    E --> Q2[English translation review]
    V --> X[Edition viewer and exports]
    Q --> X
    Q2 --> X
```

This topology supports the current requirement to translate Urdu from Opus's modern Turkish. The operator may select a validated raw version or an approved corrected version as the relay source. Other workflows can translate directly from the scan, translate an existing digital source, use another pivot language, or generate several representations jointly in one request.

The builder lets users define a separate model per stage and language: for example, Opus high for Ottoman digitization, a different model for Turkish-to-Urdu, and Carbon medium for source review. A production reviewer can use multiple judges if needed. The user can evaluate these stage-specific combinations with dedicated benchmarks. Results from direct translation remain tagged with their task and cannot automatically establish performance on a different relay or digitization task.

### Step 6 — Pilot, estimate and submit production batches

Choose the page scope, number of pages per request, requests per provider batch, maximum concurrent batches and the target stage. Preview request boundaries and provider-specific restrictions. Run a pilot before submitting the full volume. Benchmark-measured tokens per page establish the initial full-book cost estimate; production measurements, failure rates and output quality revise it after every batch. Estimate translation and review separately for each selected language, model, prompt and reasoning configuration, then aggregate them without double-counting a jointly generated response.

The job manager offers **Run this batch**, **Run selected batches** and **Run all planned batches** for both translation and review. The latter two are one explicit authorization for the displayed, frozen batch IDs, page scopes, model configurations, estimated spend and concurrency limit; they do not authorize future or newly planned batches. Temporal submits those provider batches under the selected concurrency limit, tracks each independently and stops launching remaining batches if the approved spend ceiling is reached. A user can pause the local launch queue without assuming that an already submitted provider job can be paused. Review and downstream translation remain separate stages requiring their own batch selection and authorization. Retrying failed requests is always an explicit new batch action.

Each batch row shows planned/queued/submitted/completed requests, result retrieval status, estimated cost, **usage-based cost received so far**, unresolved usage, and a link to the complete request/response trace. A project cost bar shows benchmark spend, production translation spend, review spend, other project agent spend, total incurred, pending estimated spend, projected remainder and remaining approved budget. The UI receives usage-ledger events over Server-Sent Events and refreshes both the book total and authorized portfolio total as results are retrieved and normalized. Some providers release usage only when a batch or result file is complete; before then, the UI labels that amount *pending estimate* rather than claiming it is an actual charge.

### Step 7 — Review, adjudicate and update the edition

![Review decisions and correction application](diagrams/review-correction.svg)

When a translation batch has validated outputs, its row gains **Plan review**. By default, the planner creates one review batch for that translation batch and target language; the user can split it by pages or combine eligible pages while preserving links to every exact translation artifact version. A translation that emits several target languages produces independently selectable review plans per language. The user chooses reviewer model, reasoning setting, review prompt/rubric, review explanation language, pages per request, requests per provider batch and budget. The UI previews request boundaries and cost before submitting through the native provider batch API.

Review batches use the same job controls as translation: **Run this**, **Run selected** or **Run all planned**, with independent concurrency, cost, progress, raw request/response archive, validation and manual retry. Running translation does not automatically start its review. A review can begin for one validated translation batch while other translation batches are still processing. Review requests reference the exact validated candidate version; failed or missing translations are not silently reviewed. Review findings and usage return to that book project and translation batch, and the review workspace opens directly on their pages.

Every review receives an exact candidate artifact version and source reference. For direct source translations, the evidence is the original scan or verified source text. For a relay translation, the system checks the immediate translation source and, when available, also allows a comparison against the original evidence to detect propagated upstream errors.

Findings contain stable IDs, affected page and blocks, source evidence, candidate wording, proposed correction, severity, confidence/uncertainty and optional meaning-impact comparisons. The reviewer UI exposes accept, reject, amend, uncertain, editorial-only and needs-third-opinion decisions. The user can request an additional judge for an individual finding, all major findings or a selected page range. Agent suggestions are saved with provenance.

The decision and application steps are separate. **Accept** selects the reviewer's proposed wording; **amend** opens an editor with the exact passage and suggested wording side by side, saves the user's replacement and optional rationale; **reject** records a reason and preserves the candidate wording. A decision does not silently modify the book. An accepted or amended finding is *ready to apply* until the user invokes **Apply**. The interface shows decided, applied, rejected and unresolved counts separately, with the actor and time for each decision. Decisions can be revised before application; revising an applied correction creates a new decision and another content version rather than erasing history.

An individual Apply previews a before/after diff at the anchored text span, checks the current content version, and creates an immutable new version with an application record. For batch work, users filter findings by book, run, batch, page range, language, severity, issue type and decision status; select specific findings, all visible findings or a saved selection; then choose a bulk decision or **Apply selected**. Bulk accept/reject/amend decisions are previewed as a list and require confirmation of the exact finding IDs. Bulk amend can use one shared rule only when the selected findings contain the same exact term or passage pattern; otherwise the user edits each proposed replacement in the batch tray. Bulk application previews every page diff, counts changed pages and shows downstream impact before the user confirms.

Application is transactional per page: either all selected nonconflicting edits on that page create one new content version or none do. It produces a batch operation summary with applied, skipped and blocked findings. A stale base version, missing anchor, duplicate application or overlapping replacements blocks the affected page and exposes a conflict resolution view; other pages can still succeed. A rejected or unresolved finding is never applied. When several accepted corrections affect the same block, the server orders nonoverlapping spans deterministically and verifies their original text against the base version. The user resolves overlapping suggestions in the editor and previews the combined final passage. Undo is a new version that reverses an application, with audit history intact.

Any dependent relay translations or reviews are marked as potentially stale and listed in an impact report. The user can selectively regenerate those blocks or pages after inspecting cost and context. The original model output, reviewer suggestion, user's amendment, decisions and applied text remain available for comparison. Edition export can select either the original generated version or an approved corrected version.

### Step 8 — Publish and export

Select the languages and representations, approved content version, page scope and whether to include glossary, notes, unresolved readings and review commentary. Generate HTML, Markdown, structured JSON or a normalized benchmark Excel report. Save the export configuration and artifact version so it can be reproduced. Later modules can produce formatted books and searchable editions.

## 5. Flexible language and representation model

Use BCP 47 language tags with explicit script, a separate representation type and a display label. This avoids treating every output as a modern language translation. For example:

| Output | Language/script | Representation kind |
|---|---|---|
| Ottoman original | `ota-Arab` | transcription |
| Ottoman Latin | `ota-Latn` | transliteration |
| Modern Turkish | `tr-Latn` | modernization or translation |
| Urdu | `ur-Arab` | translation |
| English | `en-Latn` | translation |
| Arabic | `ar-Arab` | translation |
| Persian | `fa-Arab` | translation |

A representation may additionally specify editorial conventions, scholarly transliteration scheme, reading level, terminology glossary and treatment of poetry. The user can add a custom language or script with a BCP 47 tag or a project-specific label.

The output schema must avoid fixed fields like `modern_turkish` or `urdu` in its core domain model. A page can have multiple text representations and multiple candidate versions for each. A model invocation may jointly produce multiple configured representations in one response or a single representation. Joint calls retain a combined usage charge. Independent calls provide language-specific usage.

### Review language and translation language are independent

The user selects both the text being reviewed and the language used to explain the finding. For example, a user may review Turkish or Persian text while requesting explanations in Urdu, review an Urdu translation with English explanations, or generate impact comparisons in several languages. Store machine-readable labels, numerical scores and severity values independently from localized prose.

```json
{
  "finding_id": "uuid",
  "page_id": "uuid",
  "block_ids": ["uuid"],
  "candidate_version_id": "uuid",
  "severity": "major",
  "issue_type": "historical_toponym",
  "source_evidence": {"language": "ota-Arab", "text": "...", "position": "line 5"},
  "candidate_wording": {"language": "tr-Latn", "text": "..."},
  "proposed_correction": {"language": "tr-Latn", "text": "..."},
  "explanations": [{"language": "ur-Arab", "text": "..."}],
  "meaning_impacts": [{
    "language": "ur-Arab",
    "original_meaning": "...",
    "proposed_meaning": "...",
    "explanation": "...",
    "level": "material"
  }],
  "status": "open"
}
```

This generalizes the existing `urdu_impact` field. When the user adds a review language after a review is complete, a separate localization operation can produce the explanation from the stored evidence and finding, with its own model provenance and cost. The source evidence and original scores remain stable. A semantic re-review is a separate operation from localizing an explanation.

### Alignment across languages and models

The original OCR/digitization output establishes the approved content block structure or a page-layout segmentation identifies candidate blocks. Subsequent translations reference those stable block IDs. Independent benchmark models may use different boundaries, so store arbitrary candidate blocks and many-to-many alignment records connecting them to source spans. Review evidence therefore supports page number, stable block ID when available, character offsets, scan bounding boxes and source text. Avoid forcing different historical editions into identical block boundaries without a mapping.

## 6. Model catalog and pricing service

The model catalog is a first-class product capability. Provider model IDs, aliases, capabilities, pricing and lifecycle status must be data stored in the database rather than hardcoded constants in prompts or UI.

### Provider configuration and model capabilities

The initial provider adapters should serve the three APIs used in the historical benchmark and production workflow:

| Provider | Discovery | Execution |
|---|---|---|
| Anthropic Claude | Models API, capabilities and limits | Messages and Message Batches API |
| Google Gemini (Google AI Studio / Gemini Developer API) | Models endpoint | GenerateContent and Batch API |
| OpenAI | Models API plus published model documentation | Responses and Batch API where supported |
| Google Cloud Vertex AI | Separate adapter and credential path | Regional models and batch inference where supported |
| Custom / additional providers | Manual registration or provider adapter | Configurable, including imported external outputs |

Google AI Studio API keys are for the Gemini Developer API. Google Cloud Vertex AI is a distinct provider connection if required. OpenAI is included because the original benchmark used OpenAI models. The catalog must avoid duplicating the Gemini Developer API under both Google and Gemini labels.

Official documentation supports discovery endpoints for [Anthropic models](https://platform.claude.com/docs/en/api/models/list), [Gemini models](https://ai.google.dev/api/models) and [OpenAI models](https://platform.openai.com/docs/api-reference/models/list). Native asynchronous interfaces also exist for [Anthropic Message Batches](https://platform.claude.com/docs/en/build-with-claude/batch-processing), [Gemini Batch](https://ai.google.dev/gemini-api/docs/batch-api) and [OpenAI Batch](https://platform.openai.com/docs/guides/batch). The actual models, credentials, limits and supported request types must be checked through the selected adapter.

Store and display at least the following model attributes:

- Provider, exact API model ID, display name, version/snapshot, aliases, release and lifecycle information.
- Modalities, vision/document support, structured output support, token-limit details, reasoning parameters and supported effort values, batch compatibility, model access and relevant request limits.
- Available execution modes, region if applicable, token counting support, and provider-specific parameters.
- User/project availability obtained by checking the user's credential against the provider discovery endpoint. A catalog entry can exist without being available to the current user.

The frontend filters the model picker according to task capabilities. For example, a model needs accessible image input for scanned-page review, while a text-only relay can use a model without vision capability. Unsupported settings are disabled or explained. The adapter maps normalized intent into a supported provider-specific parameter; do not assume that one provider's `high` effort is equivalent to another provider's `high` in reasoning budget or quality.

### Pricing data model

Price entries are immutable versions with fields for model/deployment, currency, execution tier, unit, token or image modality, input, output, cache read/write, thinking billing treatment, context-length thresholds, region, effective interval, official source URL, retrieval timestamp and verification status. Models can have multiple price rules and user-specific negotiated overrides. Use decimal arithmetic and persist the exact price entry or price snapshot used when approving a request.

Public source references for the updater: [Anthropic pricing and batch documentation](https://platform.claude.com/docs/en/build-with-claude/batch-processing), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) and [OpenAI pricing](https://platform.openai.com/pricing/). Store provider-specific rates directly. A blanket batch-discount calculation is only appropriate if the relevant provider and model documentation establishes it for that exact tier.

### Scheduled catalog-update agent

Use an on-demand **Refresh via LLM now** button in the Models UI. It calls an available LLM API to return a combined curated JSON registry and pricing, adding new models without removing existing ones.

```mermaid
flowchart TD
    S[Scheduled or manual refresh] --> F[Fetch official model lists and pricing sources]
    F --> E[Parse structured fields and detect changes]
    E --> A[Agent reviews changed or ambiguous entries with citations]
    A --> V[Validate identifiers, units, currency, limits and effective dates]
    V --> C{Verified change?}
    C -->|Yes| P[Append catalog and price versions]
    C -->|Uncertain| Q[Create pending change for admin review]
    C -->|No change| H[Record refresh result]
    P --> N[Notify users and update new-run estimates]
    Q --> D[Admin accepts, edits or rejects]
    D --> P
```

An official structured discovery response or an unambiguous validated price table can be applied automatically according to the catalog policy. If a pricing source is unavailable, its format has changed or the evidence is ambiguous, preserve the last verified entry, mark it stale and surface the issue. The agent never invents prices or capabilities. All changes include source evidence and an audit record. Retired models remain in historical records but should be disabled for new submissions when the provider confirms their status.

Per-user model availability is refreshed separately using that user's credential through the provider adapter, because global catalog availability and account access differ. Public documentation research does not require a user's secret. If AI-assisted catalog interpretation incurs model usage, record the cost against a configured maintenance credential and budget. A self-hosted deployment may instead let the operator select a key for bounded periodic maintenance.

New estimates use the latest applicable verified batch rates. Approved jobs retain the earlier estimate and price snapshot; the UI flags any newer catalog rate before submission and requires a refreshed preview if the batch has not been launched. Usage-based incurred cost uses the rate applicable to that attempt when known; an invoice reconciliation can correct it later without overwriting the original calculation. The cost dashboard distinguishes a changed **unit price** from a growing **usage total**.

## 7. Bring-your-own API keys and settings

The Settings page has a provider list with one or more credential profiles per workspace. Each connection includes a user-selected name, provider, masked key or secret-reference fingerprint, connection state, last verification time and model access. Add, replace, test, revoke or select a credential from the UI. Users can select different keys for benchmarks, production, reviewer models and optional assistants.

User keys are transmitted over HTTPS and stored server-side with envelope encryption through the selected secret manager. They are decrypted only for provider adapter calls, and never passed into an LLM prompt, returned to the frontend, included in app logs or exported with book artifacts. Secret metadata in PostgreSQL references credential versions in the secret store.

Initial providers are Google Gemini API, Anthropic Claude and OpenAI. If a project requires Google Cloud Vertex AI, add a separate configuration profile for project, region and supported service-account or workload identity credentials. Testing a key should use an account/model discovery call where available and explain any usage associated with an optional paid smoke test.

Support workspace roles such as owner, editor, reviewer and viewer. Owners manage credentials and budgets, editors create runs, reviewers decide findings, and viewers only access approved project data. Use application-level authorization and PostgreSQL row-level isolation for tenant-owned data. Object storage access uses scoped, short-lived download URLs. Enforce per-workspace and per-credential concurrency and spend limits. Worker jobs store credential references and retrieve secrets just before calling the provider.

## 8. Prompt studio and AI-generated prompts

Prompts are versioned assets with an explicit purpose (transcription, translation, transliteration, review, rubric design, adjudication, glossary, explanation localization), compatible task type, default language parameters, author, schema version and version history.

The Prompt Studio supports:

- Built-in templates seeded from the current digitization, review and Urdu prompts. A user can clone, edit and publish a project-specific version.
- Custom instructions, examples, glossary entries, terminology conventions, verse/footnote policies and output format preferences.
- Template variables such as `source_language`, `source_script`, `target_representations`, `target_language`, `review_language`, `glossary`, `page_ids`, `source_artifact`, `rubric` and `context_pages`.
- Prompt preview showing the assembled instructions and approximate input usage. A one-page experiment compares versions without committing to a full benchmark.
- A diff viewer, version notes, rollback, and a freeze action for use in benchmarks and production.

The application owns the required response contract and page/ID preservation instructions. User prompts are composed with that contract, and the preview shows the complete assembled prompt. Custom prompts that require a different output structure can use a supported custom schema, with compatibility checks before entering a structured production workflow. Document content and candidate output are represented as data and remain separate from instructions.

### Prompt-design agent

An agent receives a selected book description, source language and script, desired representations, target languages, reviewer language, optional sample pages, glossary and user preferences. It proposes different prompt components for generation and evaluation. It explains why it added instructions for names, historical concepts, footnotes, poetry, uncertain readings, alignment and readability. The user can amend the draft or request an alternative.

The agent output is structured: draft prompt, rationale, suggested rubric, recommended sample categories, open questions and estimated length. It can recommend model capabilities and batch constraints from the verified catalog. The approved draft becomes a new prompt version. Optional prompt experiments use the same frozen pages and scoring framework as model benchmarks.

## 9. Agentic architecture

Use explicit, narrowly scoped Python application services for reasoning tasks. A generic autonomous agent should not own all book processing. Provider execution, data validation, money accounting, page assembly and database writes use explicit application services.

| Agent | Inputs and tools | Output / decision boundary |
|---|---|---|
| Catalog research agent | Official documentation snapshots, model discovery results, current registry; verified extract/compare tools | Proposed or verified catalog and price changes under policy |
| Book analysis agent | Selected pages, classifications, language/script information | Document profile, probable structure, suggested processing approach |
| Benchmark designer | Page inventory, goal, budget, model capabilities, optional historical benchmark | Candidate sample, configuration matrix, suggested rubric and estimated scope |
| Prompt architect | Book profile, selected languages, glossary, user instructions, output contract | Versioned prompt draft, evaluation prompt and rationale |
| Strategy adviser | Frozen benchmark results, usage, objectives and available models | Model/effort recommendations, cost/quality trade-offs and pilot plan |
| Third-opinion / adjudication agent | Exact source scan, candidate version and a specific reviewer finding | Evidence-based verdict, confidence, proposed decision and optional localized explanation |
| Glossary assistant | Approved glossary, accepted text and reviewed variants | Proposed normalized terminology; user approval before project-wide application |
| Localization agent | Existing finding, evidence and requested explanation language | Linked localized explanation and meaning comparisons |

Agents use a shared interface for `project_id`, task input, output schema, agent model configuration, credential reference, prompt version, run ID, usage record and trace. An agent can use tools that query the project's data, but writes to canonical content go through the application's versioning and approval services. All agent outputs have the same provenance requirements as ordinary translation outputs.

The deterministic workflow handles user-selected operation execution. Workers invoke the shared LLM gateway directly and persist the resulting artifact reference. The outer job state remains in PostgreSQL (and Temporal where used).

**LLM I/O capture is a shared service.** All model calls go through the application's LLM gateway (`llm_gateway.py`) rather than direct provider SDK clients. The gateway records the compiled model input before submission, calls the provider REST API directly, archives the raw provider response or error after retrieval, and writes the usage/cost record.

## 10. Backend and batch orchestration

### Domain modules

```text
apps/
  web/                  # Next.js and TypeScript
  api/                  # FastAPI, resource endpoints, authentication
packages/
  domain/               # typed models, state transitions, validation rules
  document/             # rendering, source assets, page/block structure
  providers/            # Anthropic, Gemini, OpenAI and adapter interface
  catalog/              # models, price versions, verification, synchronization
  benchmarks/          # sample sets, experiments, blind evaluation, analytics
  prompts/             # templates, versions, compilation, output schemas
  workflows/           # stage DAG, execution specifications, job planner
  reviews/             # findings, localized impacts, adjudication, versions
  costs/               # usage normalization, pricing, budget estimates
  exports/             # Markdown, HTML, JSON/JSONL, spreadsheets
workers/
  temporal/            # workflow and activity definitions
  llm_gateway.py       # Pure HTTPS batch gateway and ArtifactStore
infra/
  migrations/         # PostgreSQL schema
  compose/             # local development stack
```

Keep business rules in the shared Python domain/service packages so the existing CLI, web API and worker code use the same validation and cost calculation routines.

### Provider adapter contract

The platform should expose one logical interface and implement vendor-specific transport and request differences inside each provider adapter.

```python
class ProviderAdapter(Protocol):
    def list_models(self, credential_ref) -> list[ModelCapability]: ...
    def validate_config(self, config, task) -> ValidationResult: ...
    def estimate_input_tokens(self, request) -> TokenEstimate: ...
    def submit_batch(self, requests, submission_ref) -> ProviderBatch: ...
    def get_batch_status(self, provider_batch_id) -> BatchStatus: ...
    def get_batch_results(self, provider_batch_id) -> Iterable[ProviderResult]: ...
    def cancel_batch(self, provider_batch_id) -> CancellationResult: ...
    def normalize_usage(self, provider_result) -> UsageRecord: ...
```

The contract declares batch capabilities and returns a typed unsupported-operation result when a model or task has no compatible native batch API. **Benchmark candidate generation, translation and model-based review never fall back to synchronous model calls.** Model-based third opinions and review-explanation localization follow the review batch path as well, even for one finding. Their model pickers exclude unsupported combinations and explain why. Optional non-review agents such as prompt design and catalog research may have a separate execution adapter, but every LLM call still creates request, response, usage and cost records. Provider-specific schemas, batch size limits, retention rules and cancellation behavior remain visible in the planner.

For **every LLM attempt**, persist the exact assembled request payload and provider response, including failed, truncated, refused and retried attempts. Also capture logical request ID, page IDs, batch/provider IDs, attempt number, model/configuration, prompt version, content hashes, timestamps, finish reason, validation outcome and raw usage. Redact credentials and transport authorization headers before storage; encrypt raw artifacts, apply workspace access controls and record retention. Archive full input JSONL, output/error files and responses through the `ArtifactStore` interface on a persistent block-backed volume in the initial deployment, with an S3-compatible implementation available for distributed deployment. PostgreSQL stores immutable artifact URI, hash, size, content type and attempt association. The normalized state records whether a result was complete, truncated, refused, failed, or invalid. A validated request ID has exactly one accepted completed record within that attempt. Retrieve provider output and error files before retention windows expire; missing response or usage remains visibly unresolved rather than inferred as zero cost.

### Lifecycle and manual control

```mermaid
stateDiagram-v2
    [*] --> Planned
    Planned --> AwaitingApproval
    AwaitingApproval --> Submitting: user submits or policy approves
    Submitting --> Submitted: provider ID saved
    Submitting --> SubmissionUncertain: no definitive response
    SubmissionUncertain --> Submitted: reconcile provider ID
    SubmissionUncertain --> NeedsDecision: unresolved
    Submitted --> Processing
    Processing --> Downloading: completed at provider
    Downloading --> Validating
    Validating --> Validated: all requested records valid
    Validating --> Partial: some valid records
    Validating --> NeedsDecision: invalid or truncated output
    Partial --> Planned: create selected retry attempt
    NeedsDecision --> Planned: explicit retry or approved local recovery
    Validated --> [*]
    Processing --> Cancelled: cancellation confirmed
    Processing --> Expired: provider expires job
```

The database exposes status per request and batch; Temporal runs the individual activities. Polling uses provider-neutral timers and resumes from the recorded state on worker restart. Read-only status calls, downloads and internal storage operations can retry safely. A paid submission uses a persisted submission record, a unique logical execution ID and a provider-supported idempotency key where available. Where a provider does not guarantee idempotency, a network timeout after submission enters `SubmissionUncertain` and is reconciled before another paid request can be made. This addresses the duplicate-submission risk in asynchronous workflows.

Successful pages are preserved, and the user can select failed requests for a new attempt. A repairable JSON formatting error may be recovered locally and recorded as a validation-recovery event. Incomplete text and semantic corrections require the appropriate operator decision. The original archived response remains the evidence for downstream audit.

### Event handling and progress

Each material state transition, newly retrieved result and usage-ledger entry creates an application event containing workspace, project, run, batch and request references. Persist an outbox event in the same database transaction as the state or ledger update. The API streams sanitized progress and updated cost aggregates over Server-Sent Events, with a polling fallback. The frontend fetches the latest persisted state after reconnecting; the database, rather than the browser, calculates authoritative totals. Workers are scaled by separate task queues for PDF work, provider I/O, agents and exports.

## 11. PostgreSQL data design

Use relational tables for stable entities and foreign keys. JSONB is suitable for provider-specific data, configurable rubric elements, custom prompt variables, metadata and structured validation errors. Original book binaries and exports use object storage; full LLM I/O artifacts use the configured archive backend and immutable database references. Store timestamps in UTC, with timezone conversion for display.

### Core entities

| Domain | Main tables | Key information and relationships |
|---|---|---|
| Access | `users`, `workspaces`, `memberships`, `credential_profiles`, `credential_versions` | Workspace ownership, roles, provider, secret reference and rotation history |
| Documents | `books`, `source_editions`, `volumes`, `pages`, `page_assets`, `page_classifications` | One book project root, source language/script, edition metadata, absolute page position, printed label, hash, scan location and type |
| Artifacts | `artifacts`, `artifact_versions`, `artifact_dependencies` | Object key, media type, hash, version, originating run and immutable dependency graph |
| Model registry | `providers`, `models`, `model_versions`, `model_capabilities`, `credential_model_access` | Exact model ID, lifecycle, available modes and configurations, account-specific accessibility |
| Pricing | `price_versions`, `price_components`, `price_source_snapshots`, `catalog_sync_runs`, `catalog_change_proposals` | Rates, conditions, validity, verification and source evidence |
| Configuration | `languages`, `representation_specs`, `model_configurations`, `prompt_templates`, `prompt_versions`, `schema_versions`, `rubric_versions` | Language/script, task parameters, immutable prompts/contracts and scoring rules |
| Benchmarks | `benchmarks`, `benchmark_revisions`, `benchmark_pages`, `benchmark_cases`, `benchmark_candidates`, `judge_configs`, `blind_assignments`, `evaluations`, `evaluation_scores` | Frozen scope, candidate/debug mapping, per-judge/page scores and aggregated comparison |
| Production | `workflow_definitions`, `workflow_versions`, `stage_definitions`, `stage_dependencies`, `edition_snapshots` | Configurable stage DAG, chosen model settings, source/target strategy and released edition |
| Execution | `runs`, `batch_launch_groups`, `batches`, `requests`, `request_attempts`, `provider_jobs`, `request_page_targets`, `review_batch_targets`, `llm_io_artifacts`, `validation_events`, `run_events`, `approvals` | Book-scoped approvals and durable state; review batches linked to exact translation output versions; immutable request/response references and retry lineage |
| Content | `source_blocks`, `content_versions`, `content_alignments`, `page_metadata_versions`, `glossary_entries`, `glossary_versions` | Stable source anchors, multiple representations/candidates, notes, ambiguities and glossary |
| Review | `review_runs`, `findings`, `finding_anchors`, `finding_explanations`, `meaning_impacts`, `adjudications`, `correction_applications`, `correction_application_items`, `correction_versions` | Reviewed artifact version, severity, evidence, localized notes, third opinions, user amendments and individual/bulk application results |
| Cost | `usage_records`, `usage_price_snapshots`, `cost_ledger_entries`, `cost_estimates`, `benchmark_page_usage`, `budget_policies`, `budget_reservations`, `reconciliation_records` | Per-attempt token facts, idempotent incurred-cost entries, per-page benchmark measurements, estimates and invoice reconciliation |
| Agents and output | `agent_runs`, `agent_artifacts`, `exports`, `audit_events`, `outbox_events` | Agent model/provenance, generated drafts, exported artifacts and event history |

### Relationships of the main records

```mermaid
erDiagram
    WORKSPACE ||--o{ BOOK : owns
    WORKSPACE ||--o{ CREDENTIAL_PROFILE : configures
    BOOK ||--o{ SOURCE_EDITION : has
    SOURCE_EDITION ||--o{ PAGE : contains
    PAGE ||--o{ SOURCE_BLOCK : anchors
    BOOK ||--o{ BENCHMARK : evaluates
    BENCHMARK ||--o{ BENCHMARK_REVISION : versions
    BENCHMARK_REVISION ||--o{ BENCHMARK_CANDIDATE : selects
    MODEL_VERSION ||--o{ MODEL_CONFIGURATION : configures
    MODEL_VERSION ||--o{ PRICE_VERSION : priced_by
    BOOK ||--o{ WORKFLOW_VERSION : defines
    WORKFLOW_VERSION ||--o{ STAGE_DEFINITION : contains
    STAGE_DEFINITION ||--o{ RUN : executes
    RUN ||--o{ BATCH : groups
    BATCH ||--o{ REQUEST : contains
    REQUEST ||--o{ REQUEST_ATTEMPT : attempts
    REQUEST ||--o{ REVIEW_BATCH_TARGET : reviews
    CONTENT_VERSION ||--o{ REVIEW_BATCH_TARGET : exact_candidate
    REQUEST_ATTEMPT ||--o{ USAGE_RECORD : billed_as
    REQUEST_ATTEMPT ||--o{ ARTIFACT_VERSION : produces
    ARTIFACT_VERSION ||--o{ CONTENT_VERSION : contains
    SOURCE_BLOCK ||--o{ CONTENT_ALIGNMENT : relates
    CONTENT_VERSION ||--o{ CONTENT_ALIGNMENT : aligns
    CONTENT_VERSION ||--o{ FINDING : reviewed_by
    FINDING ||--o{ FINDING_EXPLANATION : explains
    FINDING ||--o{ MEANING_IMPACT : compares
    FINDING ||--o{ ADJUDICATION : decides
    ADJUDICATION ||--o{ CORRECTION_APPLICATION_ITEM : selected_for
    CORRECTION_APPLICATION ||--o{ CORRECTION_APPLICATION_ITEM : contains
    CONTENT_VERSION ||--o{ CORRECTION_APPLICATION : applies_to
```

Key constraints include unique page position within a source edition, immutable prompt and rubric versions, unique provider/request association within an attempt, stable content version lineage, and a reviewed candidate version ID on every finding. Every run, batch, request attempt, usage record, ledger entry, estimate and approval carries the owning `book_id` (project ID) through enforced foreign keys or validated lineage. `review_batch_targets` links each review request to an exact validated translation artifact version and language; no cross-project or stale-version target is accepted. Each adjudication stores its decision, selected or amended replacement, rationale, actor, timestamp and superseded decision ID. An application stores the base content version, selected decision IDs, page-level outcome and new content version; optimistic version checks and idempotency keys prevent accidental reapplication. Judge scores are tied to the exact benchmark rubric version and candidate page. Amounts are stored as decimal values rather than floating-point money. Large source scans and data exports use content hashes to support deduplication and verification.

## 12. API design

The API returns paginated records for all large collections. Operations that start work return a run or job ID immediately, allowing the browser to remain responsive and reconnect to progress.

| Resource / action | Representative endpoint |
|---|---|
| Create book / upload source | `POST /v1/books`, `POST /v1/books/{book_id}/uploads` |
| List book projects / portfolio costs | `GET /v1/books`, `GET /v1/portfolio/costs` |
| View pages and assets | `GET /v1/books/{book_id}/pages`, `GET /v1/pages/{page_id}/asset` |
| Suggest benchmark sample | `POST /v1/books/{book_id}/agents/benchmark-design` |
| Create and freeze benchmark | `POST /v1/benchmarks`, `POST /v1/benchmarks/{id}/freeze` |
| Plan / execute candidate or judge runs | `POST /v1/benchmarks/{id}/plan`, `POST /v1/benchmarks/{id}/runs` |
| View comparison | `GET /v1/benchmarks/{id}/results` |
| Catalog and pricing | `GET /v1/models`, `GET /v1/models/{id}/prices`, `POST /v1/catalog/refresh` |
| Create and test credentials | `POST /v1/credentials`, `POST /v1/credentials/{id}/test` |
| Prompt editor / suggestion | `POST /v1/prompts`, `POST /v1/prompts/{id}/versions`, `POST /v1/agents/prompt-design` |
| Save workflow version | `POST /v1/books/{book_id}/workflows` |
| Plan stage batch | `POST /v1/workflows/{id}/stages/{stage_id}/plans` |
| Plan review of a translation batch | `POST /v1/batches/{id}/review-plans`, `GET /v1/batches/{id}/reviews` |
| Preview, approve and submit | `GET /v1/plans/{id}`, `POST /v1/plans/{id}/submit` |
| Submit selected/all planned batches | `POST /v1/batch-launch-groups`, `GET /v1/batch-launch-groups/{id}` |
| Job status and progress | `GET /v1/runs/{id}`, `GET /v1/runs/{id}/events` |
| Download / validate / retry | `POST /v1/batches/{id}/download`, `POST /v1/batches/{id}/validate`, `POST /v1/batches/{id}/retry` |
| Inspect LLM I/O | `GET /v1/batches/{id}/requests`, `GET /v1/request-attempts/{id}/artifacts` |
| Review or adjudicate | `POST /v1/content-versions/{id}/reviews`, `POST /v1/findings/{id}/adjudications`, `POST /v1/adjudications/bulk` |
| Localize explanation | `POST /v1/findings/{id}/explanations` |
| Preview/apply correction | `POST /v1/correction-applications/preview`, `POST /v1/correction-applications`, `GET /v1/correction-applications/{id}` |
| View aligned content and metadata | `GET /v1/pages/{id}/representations` |
| Cost analytics | `GET /v1/books/{id}/costs`, `GET /v1/batches/{id}/costs`, `GET /v1/benchmarks/{id}/page-usage`, `POST /v1/cost-estimates` |
| Export edition | `POST /v1/books/{id}/exports` |

Paid command endpoints accept an application idempotency key, a frozen plan revision and a budget authorization reference. The server verifies the action is permitted for the workspace, the source versions are available and the estimate remains valid. The UI derives button states from the API state rather than maintaining a competing client-side job lifecycle.

## 13. Evaluation and cost engine

![Benchmark forecasts and cumulative cost ledger](diagrams/usage-and-cost.svg)

Benchmark and production review metrics serve different purposes. Store objective structure and coverage checks alongside judge-assigned scores. Preserve the number of candidate-page slots, actual completed outputs, scores conditional on successful outputs, and a coverage-adjusted score. User-defined rubric components have weights, scales, purpose tags, applicable page categories and JSON validation schemas. A metric for poetry applies only to pages or blocks tagged as verse. Self-review by the same model or family is identified in analytic views.

The cost analyzer calculates usage from each request attempt using the exact configured price components and execution tier; benchmark, translation and review use **batch-tier** pricing. Provider billing semantics matter: some APIs include thinking in output usage, while others report it separately. Normalize them once in the adapter to avoid double-counting. Also preserve cache reads/writes, modality-specific units, billable input/output, tools, credits or unknown charges where relevant. Prompt-design, catalog-research, localization and third-opinion agent calls also enter the same ledger when they use an LLM. Third opinions and review localization use the review batch path; optional non-review agents may use a different tier, which is recorded explicitly. Project-scoped agent work is charged to that book; shared catalog maintenance is shown separately as platform overhead, not silently assigned to a book.

Cost reports distinguish:

- Benchmark translation and multi-judge evaluation expenditure.
- Production digitization, individual target-language translation, review, agent-assisted tasks and explanation localization.
- Successful outputs, unsuccessful/interrupted attempts, explicit retries and local recovery.
- Estimated plan cost, measured usage cost and manually reconciled invoice amount.

### Benchmark-derived full-book estimate

As soon as benchmark batches have usage, calculate input, output, cache and other billable units per successful page **and** per attempted page for each model/task/language/prompt/effort/pages-per-request combination. Use the actual page classifications or lengths to weight the book projection; show a simple per-page average when the rest of the book has not yet been classified. Retain fixed request overhead separately where it can be measured. For multi-page requests, keep provider usage at request level and store an explicitly labeled page allocation method (equal share or page-size-weighted) only for forecasting. Do not claim that allocated page tokens are separately billed facts.

For each configured stage, estimate remaining requests from page count and chunking, forecast billable input/output/cache units from the benchmark sample, and multiply by the selected model's verified batch price components. Add stage estimates across each translation language and review configuration. Show the **success-path estimate** and a separate observed or user-adjustable failure/retry percentage, plus a range reflecting the benchmark sample. If no comparable measured sample exists, label the estimate provisional and show its assumptions. Recompute after every completed production batch from the combined benchmark and production evidence; preserve estimate revisions so the user can see why the full-book forecast moved.

### Incurred-cost ledger and UI updates

On retrieval of each provider result, normalize its usage and write one idempotent cost-ledger entry per request attempt and billable component. Include unsuccessful and retry attempts when the provider reports billable usage. A separate reconciliation entry handles provider-level batch charges or later invoice differences. Sum entries by request, provider batch, launch group, stage, language, model, benchmark and book; never overwrite the raw usage or earlier price snapshot. The API publishes a new aggregate after each committed entry. For providers that release only a complete output file, updates occur when that file is available; while it is pending, show a clearly labeled estimate. An unknown usage amount is **unresolved**, not free. The UI displays `measured incurred + pending estimated + projected unsubmitted`, and lets the user drill from any total to its request/response and pricing evidence.

The portfolio total is a query-time sum of the **same book-scoped ledger entries** for projects the signed-in user may access. The UI shows each book as a separate row and a portfolio subtotal; filtering by period, workspace or provider changes both views consistently. A shared provider credential may serve several books, but it does not create a shared cost bucket. A charge that cannot yet be attributed to one book is held in an explicit unallocated/overhead bucket and excluded from book totals until reconciled; it is still visible in the overall account view. When reporting currencies differ, retain source-currency amounts and show the conversion rate and date used for the displayed portfolio total.

A preflight plan can use official token counting or approximate input estimates, with expected output inferred from comparable measured tasks. Do not multiply an already-discounted batch rate by a second discount. For jointly generated representations, record the combined charge at request level and use a labeled allocation only for per-language forecasting. Before launching the next batch in a selected/all group, compare incurred spend plus conservative reservations for in-flight batches with the approved ceiling; stop launching further batches if the ceiling would be breached and leave already submitted work visible.

For the original case study, the 30-page digitization estimate is $1.954036, and all 30 reviews cost an estimated $1.173140. The latest review prompt with Urdu explanations averaged $0.045451/page over 20 pages. The system should preserve this history and compute future estimates by the selected production specification. It should also show the impact of different page sizes, target languages and review strategies. See the [measured cost report](../asikpasazade-benchmark/digitization-run-pilot/reports/cost_report.json) and [portfolio case study](../asikpasazade-benchmark/Portfolio_Case_Study.md).

## 14. Security, reliability and deployment

For local development, run the frontend and API as native processes with hot reload; run PostgreSQL, local object storage, the persistent LLM archive volume and Temporal in Docker Compose. An optional full-stack Compose file can package the frontend and API for a clean-system deployment preview. Use a local encrypted credential store during development. A hosted deployment can use an encrypted block-backed volume behind a single artifact-writer service, with durable backup and access by all workers through that service; an S3-compatible artifact backend is the scaling option for independently deployed workers. Use managed PostgreSQL, an external secret manager and either managed Temporal or a separately operated Temporal cluster. Deploy the web/API/worker containers independently.

Use per-workspace permission checks on every resource, encrypted transport, sanitized logs and encrypted storage. No agent receives direct access to credential secrets or unrestricted database connections. Each agent's tool calls are constrained to authorized project resources. The catalog agent fetches public allowlisted official sources and validates any extracted text into the catalog contract. Document contents, custom prompts, retrieved web pages and provider responses are all treated according to their purpose when composing model input. Paid calls and canonical content changes go through the explicit application operation interfaces.

Operational metrics include queue depth, provider job duration, error and cancellation rates, requests per minute, first-attempt completion, structural failure rate, token usage, cost versus budget, catalog freshness and export generation time. Back up PostgreSQL, the LLM archive volume and object storage as one recoverable set, and preserve immutable source hashes and raw response artifacts. Select provider-specific retention and data-processing settings in accordance with the user's project requirements, and expose the configured provider/region in the connection profile.

## 15. Implementation approach and delivery roadmap

### Existing code migration

| Existing implementation | New platform destination |
|---|---|
| `src/pdf_processor.py` | Document ingestion and rendering worker |
| `src/api_clients.py` | Provider adapters, credential injection, lifecycle normalization |
| `src/pipeline.py` | Domain services and Temporal workflows/activities |
| `src/validation_service.py` | Task-specific versioned validation contracts |
| `src/storage.py` | PostgreSQL repositories and object-storage artifact service |
| `src/cost_tracker.py` | Generic price-component and usage ledger service |
| `src/cli.py` | Shared API operations and administrative CLI |
| `src/render_report.py` | Edition-report exporter and React viewer design reference |
| `prompts/*.md` and benchmark rubric | Initial prompt catalog and rubric templates |
| Benchmark run folders and pilot JSON | Importable experiment, candidate, review, usage and edition records |

Start by importing the existing benchmark and 30-page pilot, preserving exact models, prompt versions, provider IDs, prices, scans, raw outputs, validated content and third-opinion decisions. This provides a real regression dataset and a project the new UI can display before any new paid processing. The standalone HTML report remains a useful export format.

### Phased delivery

| Phase | Deliverables | Completion criteria |
|---|---|---|
| 1. Foundation | App shell, login/workspaces, PostgreSQL migrations, object storage, source ingestion, page browser, credential settings and initial catalog | Import existing project and view PDF pages; verify available provider models through user-supplied keys |
| 2. Benchmark Studio | Selection wizard, custom prompts and rubric, batch-capable model/effort matrix, frozen revisions, native batch candidate and judge runs, per-page usage and full-book estimate | Reproduce the five-page benchmark through the UI; calculate measured tokens per page and stage-specific full-book cost with assumptions |
| 3. Production workflow | Language/representation configuration, stage DAG, one/selected/all batch launcher, Temporal batch lifecycle, explicit submission, validate/download, retry, book-scoped ledger and portfolio cost UI | Execute a two-request ten-page digitization batch, resume after restart, show every request/response and accumulate per-batch, book and portfolio cost as results arrive |
| 4. Review and edition | Per-translation-batch review planner and one/selected/all review launcher; pilot HTML reading layout, explanation language, findings, localization, third opinion, accept/reject/amend decisions, correction application and exports | Plan and run a Carbon review batch after a selected translation batch, inspect its separate cost and logs, adjudicate and export; repeat for another target language without mixing book projects |
| 5. Model & translation services | On-demand LLM model registry refresh, secondary translation batches via `llm_gateway.py`, and evidence helpers | Refresh curated models/pricing, run text-to-text translations, and compare results |
| 6. Production readiness | Budget policies, authorization isolation, recovery workflows, observability, sharing and deployment hardening | Pass end-to-end functional tests and failure simulations across providers, roles and RTL/LTR languages |

Provide the manual UI path for all core operations before enabling optional automatic execution. Agent support can be added incrementally without changing the underlying request/version schema. The first deployable release should cover the whole lifecycle with English/Urdu/Turkish/Arabic as useful initial language profiles and support custom languages using the generic representation model.

### Acceptance checklist for the platform

- A user can create a separate project for each book, upload a source, configure provider keys and select sample pages entirely through the browser.
- Every attempt and cost belongs to one book project; the Library shows each book's isolated cost and an authorized total across all projects, with shared overhead identified separately.
- A user can choose several models and settings, supply custom prompts or request an AI suggestion, run the benchmark and compare scores, completion and costs on the same frozen sample.
- Benchmark candidate, translation and model-based review runs use native provider batch APIs only; unsupported model/task combinations cannot be submitted.
- After benchmark results arrive, the UI reports measured per-page token usage and a full-book estimate for every selected translation and review configuration, with success cost and failure allowance separated.
- Models, supported capabilities and prices are persisted with version history, account-specific availability and periodic verified refreshes.
- A user can select a source-to-target workflow using any supported language, review explanation language and compatible model combination.
- Production jobs can be explicitly planned, submitted, monitored, retrieved, validated and retried without recreating successful requests. The execution survives a restart.
- A user can launch one, selected or all frozen planned batches with one explicit authorization, see incurred and pending cost for each batch and the book total, and stop new launches at the approved budget limit.
- After a translation batch validates, the user can plan its model-based review and launch one, selected or all review batches with the same preview, budget, progress, cost, logging and manual retry controls used for translation.
- Every LLM attempt retains its sanitized full request and response, provider IDs, raw usage, price snapshot and cost lineage, including failures and retries; the UI updates actual totals when provider usage arrives.
- A user can view original scans, translations, metadata and findings together with efficient sidebar page navigation, configurable columns and RTL support.
- A reviewer can use the pilot HTML's page navigation and evidence layout, request an AI third opinion, accept/reject/amend findings, and preview/apply one or many selected corrections with an auditable result for each page.
- Applying overlapping or stale corrections exposes conflicts without losing successful independent pages; rejected and unresolved findings never change the edition, and affected downstream outputs are identified for regeneration.
- The user can export a selected edition and benchmark report and see complete usage and estimated costs by stage, model, language and request outcome.

## 16. Project references

- [Portfolio case study](../asikpasazade-benchmark/Portfolio_Case_Study.md)
- [Technical strategy](../asikpasazade-benchmark/runs/ur/20261221-01/Technical_Strategy.md)
- [Current Python batch workflow](../asikpasazade-benchmark/README_digitization_pipeline.md)
- [Current manual Urdu stage](../asikpasazade-benchmark/README_urdu_translation.md)
- [Consolidated benchmark](../asikpasazade-benchmark/runs/ur/20261221-01/Asikpasazade_Benchmark_Consolidated.xlsx)
- [Interactive 30-page review report](../asikpasazade-benchmark/digitization-run-pilot/pilot_full_review.html)
- [Measured batch cost ledger](../asikpasazade-benchmark/digitization-run-pilot/reports/cost_report.json)

## Recommended decision

Build the studio as a reusable document AI platform with FastAPI, PostgreSQL, block/object storage, and a pure-HTTPS LLM gateway (`llm_gateway.py`). Prioritize the benchmark-to-edition UI lifecycle, a versioned model and pricing registry, BYOK credentials, and configurable language/prompt workflows. These foundations support new books and model providers without requiring a rewrite of the production pipeline.
