from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, Text, create_engine, select, text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from prompt_files import read_prompt
from language_guidance import INSTRUCTION_KEYS
from model_catalog import (
    DEFAULT_COST_THRESHOLD_USD,
    _config_md_keys,
    _resolve_api_key,
    categorize_tier,
    get_cost_threshold,
    make_model_entry,
    seed_models_if_empty,
    serialize_model,
    sync_all_providers,
)
from llm_gateway import (
    ArtifactStore,
    check_and_download_batch,
    setup_logger,
    submit_translation_batch,
    translation_system_prompt,
)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(300))
    source_language: Mapped[str] = mapped_column(String(40), default="und")
    source_filename: Mapped[str] = mapped_column(String(500), default="")
    source_path: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    target_language: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(160))
    effort: Mapped[str] = mapped_column(String(20), default="")
    prompt: Mapped[str] = mapped_column(Text, default="")
    pages: Mapped[list] = mapped_column(JSON, default=list)
    judge_models: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="planned")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    occurred_precision: Mapped[str] = mapped_column(String(20), default="unknown")
    workflow_order: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Page(Base):
    __tablename__ = "pages"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    pdf_page_number: Mapped[int] = mapped_column(Integer)
    page_type: Mapped[str] = mapped_column(String(80), default="unknown")
    page_quality: Mapped[str] = mapped_column(String(40), default="")
    image_path: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    page_ids: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="planned")
    estimate_usd: Mapped[float] = mapped_column(Numeric(14, 6), default=0)
    incurred_usd: Mapped[float] = mapped_column(Numeric(14, 6), default=0)


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[str] = mapped_column(String(36), index=True)
    page_id: Mapped[str] = mapped_column(String(80))
    issue: Mapped[str] = mapped_column(Text)
    original: Mapped[str] = mapped_column(Text, default="")
    suggestion: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(String(30), default="open")
    amendment: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class Credential(Base):
    __tablename__ = "credentials"
    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    encrypted_key: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Ledger(Base):
    __tablename__ = "cost_ledger"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[str] = mapped_column(String(36), index=True)
    amount_usd: Mapped[float] = mapped_column(Numeric(14, 8))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class BatchPlan(Base):
    """Persisted manifest of every production batch for a book, built after benchmarking and before translation."""
    __tablename__ = "batch_plans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    start_page: Mapped[int] = mapped_column(Integer)
    end_page: Mapped[int] = mapped_column(Integer)
    pages_per_request: Mapped[int] = mapped_column(Integer, default=5)
    requests_per_batch: Mapped[int] = mapped_column(Integer, default=2)
    model: Mapped[str] = mapped_column(String(160), default="claude-opus-5-6")
    effort: Mapped[str] = mapped_column(String(20), default="high")
    review_model: Mapped[str] = mapped_column(String(160), default="gemini-4-carbon")
    review_effort: Mapped[str] = mapped_column(String(20), default="medium")
    local_batch_id: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class TranslationLayer(Base):
    """A language added to the book. It is translated batch by batch from the batch grid."""
    __tablename__ = "translation_layers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(80))
    source_layer: Mapped[str] = mapped_column(String(30), default="modern_turkish")
    model: Mapped[str] = mapped_column(String(160))
    effort: Mapped[str] = mapped_column(String(20), default="high")
    translation_style: Mapped[str] = mapped_column(String(20), default="balanced")
    custom_prompt: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Translation(Base):
    """A new-language translation derived from existing translated text (no scans are read)."""
    __tablename__ = "translations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(80))
    source_layer: Mapped[str] = mapped_column(String(30), default="modern_turkish")
    provider: Mapped[str] = mapped_column(String(40), default="")
    model: Mapped[str] = mapped_column(String(160))
    effort: Mapped[str] = mapped_column(String(20), default="high")
    local_id: Mapped[str] = mapped_column(String(40), default="")
    provider_batch_id: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(30), default="planned")
    start_page: Mapped[int] = mapped_column(Integer)
    end_page: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(14, 6), default=0)
    requests_json: Mapped[list] = mapped_column(JSON, default=list)
    error_message: Mapped[str] = mapped_column(Text, default="")
    request_archive: Mapped[dict] = mapped_column(JSON, default=dict)
    response_archive: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TranslationPage(Base):
    __tablename__ = "translation_pages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    translation_id: Mapped[str] = mapped_column(ForeignKey("translations.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    language: Mapped[str] = mapped_column(String(10), index=True)
    page_id: Mapped[str] = mapped_column(String(80))
    texts: Mapped[dict] = mapped_column(JSON, default=dict)
    proper_names: Mapped[list] = mapped_column(JSON, default=list)


class BenchmarkSnapshot(Base):
    __tablename__ = "benchmark_snapshots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(160))
    api_model: Mapped[str] = mapped_column(String(160))
    effort: Mapped[str] = mapped_column(String(40), default="high")
    pages: Mapped[list] = mapped_column(JSON, default=list)
    mean_score: Mapped[float] = mapped_column(Numeric(6, 2))
    judge_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    prose_accuracy: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    poetry_accuracy: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    translation_cost_usd: Mapped[float] = mapped_column(Numeric(14, 8), default=0)
    evaluation_cost_usd: Mapped[float] = mapped_column(Numeric(14, 8), default=0)
    total_cost_usd: Mapped[float] = mapped_column(Numeric(14, 8), default=0)
    details: Mapped[dict] = mapped_column(JSON, default=dict)


engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg://studio:studio@127.0.0.1:5432/studio"), pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE IF EXISTS projects ADD COLUMN IF NOT EXISTS source_filename VARCHAR(500) NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS projects ADD COLUMN IF NOT EXISTS source_path TEXT NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS runs ADD COLUMN IF NOT EXISTS judge_models JSON NOT NULL DEFAULT '[]'"))
    conn.execute(text("ALTER TABLE IF EXISTS runs ADD COLUMN IF NOT EXISTS effort VARCHAR(20) NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS runs ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMPTZ"))
    conn.execute(text("ALTER TABLE IF EXISTS runs ADD COLUMN IF NOT EXISTS occurred_precision VARCHAR(20) NOT NULL DEFAULT 'unknown'"))
    conn.execute(text("ALTER TABLE IF EXISTS runs ADD COLUMN IF NOT EXISTS workflow_order INTEGER"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS provider VARCHAR(40) NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS provider_batch_id VARCHAR(200) NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS requests_json JSON NOT NULL DEFAULT '[]'"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS error_message TEXT NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS request_archive JSON NOT NULL DEFAULT '{}'"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS response_archive JSON NOT NULL DEFAULT '{}'"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS submitted_at TIMESTAMPTZ"))
    conn.execute(text("ALTER TABLE IF EXISTS translations ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ"))
    conn.execute(text("ALTER TABLE IF EXISTS translation_layers ADD COLUMN IF NOT EXISTS translation_style VARCHAR(20) NOT NULL DEFAULT 'balanced'"))
    conn.execute(text("ALTER TABLE IF EXISTS translation_layers ADD COLUMN IF NOT EXISTS custom_prompt TEXT NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE IF EXISTS translation_pages ADD COLUMN IF NOT EXISTS proper_names JSON NOT NULL DEFAULT '[]'"))
Base.metadata.create_all(engine)
ModelEntry = make_model_entry(Base)
Base.metadata.create_all(engine)
seed_models_if_empty(Session, ModelEntry)
DATA = Path(os.getenv("DATA_DIR", "/data")); DATA.mkdir(parents=True, exist_ok=True)
ARCHIVE = Path(os.getenv("LLM_ARCHIVE_DIR", "/archive")); ARCHIVE.mkdir(parents=True, exist_ok=True)
ARCHIVE_STORE = ArtifactStore(ARCHIVE)
LLM_LOGGER = setup_logger(DATA)


def archive_page_image(project_id: str, page_number: int, source_path: str | Path) -> str:
    """Persist a page scan in the shared block archive and return its stable key."""
    source = Path(source_path)
    if not source.is_file():
        return ""
    rel_path = f"books/{project_id}/pages/p{page_number:05d}{source.suffix.lower() or '.png'}"
    ARCHIVE_STORE.save_bytes(rel_path, source.read_bytes())
    return f"archive://{rel_path}"


def page_image_file(image_path: str) -> Path | None:
    """Resolve local legacy paths and archive keys to a readable scan file."""
    if image_path.startswith("archive://"):
        rel_path = image_path.removeprefix("archive://").replace("\\", "/")
        path = (ARCHIVE / rel_path).resolve()
        if ARCHIVE.resolve() not in path.parents:
            return None
        return path
    return Path(image_path)


app = FastAPI(title="Book Translation Studio API", version="0.1.0")
LOCAL_UI_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:8000", "http://127.0.0.1:8000"}
app.add_middleware(CORSMiddleware, allow_origins=sorted(LOCAL_UI_ORIGINS), allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def require_local_ui_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in LOCAL_UI_ORIGINS:
        return JSONResponse({"detail": "This local API only accepts changes from the local Studio UI."}, status_code=403)
    return await call_next(request)


class ProjectIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    source_language: str = "und"


MODEL_CATALOG = [
    {"id": "claude-opus-5-6", "label": "Claude Opus 5.6", "provider": "anthropic", "default_effort": "high"},
    {"id": "claude-fable-5-2", "label": "Claude Fable 5.2", "provider": "anthropic", "default_effort": "high"},
    {"id": "gemini-4-carbon", "label": "Gemini Carbon", "provider": "google", "default_effort": "medium"},
    {"id": "gemini-4-neon", "label": "Gemini Neon", "provider": "google", "default_effort": "high"},
    {"id": "gpt-6.3-astra", "label": "GPT-6.3 Astra", "provider": "openai", "default_effort": "high"},
    {"id": "gpt-6.2-sol", "label": "GPT-6.2 Sol", "provider": "openai", "default_effort": "high"},
]
PROVIDER_BY_MODEL = {m["id"]: m["provider"] for m in MODEL_CATALOG}
EFFORTS = ["low", "medium", "high"]
DEFAULT_TRANSLATION = {"model": "claude-opus-5-6", "effort": "high"}
DEFAULT_REVIEW = {"model": "gemini-4-carbon", "effort": "medium"}
DEFAULT_MAX_BENCHMARK_CONFIGS = 5
MODEL_IDS = {m["id"] for m in MODEL_CATALOG}


def db_models() -> list[dict]:
    with Session() as db:
        rows = db.scalars(select(ModelEntry).order_by(ModelEntry.provider, ModelEntry.cost_tier, ModelEntry.label)).all()
        return [serialize_model(m) for m in rows]


def default_effort(model: str) -> str:
    with Session() as db:
        row = db.get(ModelEntry, model)
        if row:
            return row.default_effort
    return next((m["default_effort"] for m in MODEL_CATALOG if m["id"] == model), "high")


def provider_for_model(model: str) -> str:
    with Session() as db:
        row = db.get(ModelEntry, model)
        if row:
            return row.provider
    return PROVIDER_BY_MODEL.get(model, "anthropic")


def check_effort(model: str, effort: str) -> str:
    effort = effort or default_effort(model)
    if effort not in EFFORTS: raise HTTPException(422, f"Reasoning effort must be one of {', '.join(EFFORTS)}")
    return effort


def max_benchmark_configs() -> int:
    with Session() as db:
        row = db.get(AppSetting, "max_benchmark_configs")
        try: return max(1, int(row.value)) if row else DEFAULT_MAX_BENCHMARK_CONFIGS
        except ValueError: return DEFAULT_MAX_BENCHMARK_CONFIGS


class ModelConfig(BaseModel):
    model: str
    effort: str = ""


class AppSettingsIn(BaseModel):
    max_benchmark_configs: int = Field(ge=1, le=50)


class LanguageInstructionUpdate(BaseModel):
    key: str
    enabled: bool
    text: str = Field(max_length=20000)


class RunIn(BaseModel):
    kind: str = Field(pattern="^(benchmark|translation|review)$")
    model: str
    effort: str = ""
    configs: list[ModelConfig] = Field(default_factory=list)
    judge_efforts: dict[str, str] = Field(default_factory=dict)
    target_language: str = ""
    prompt: str = ""
    pages: list[str]
    pages_per_request: int = Field(default=1, ge=1, le=50)
    requests_per_batch: int = Field(default=10, ge=1, le=100)
    estimate_usd: float = Field(default=0, ge=0)
    judge_models: list[str] = Field(default_factory=list, max_length=3)


class LaunchIn(BaseModel):
    batch_ids: list[str]
    max_spend_usd: float = Field(ge=0)


class PilotReviewIn(BaseModel):
    model: str = DEFAULT_REVIEW["model"]
    effort: str = DEFAULT_REVIEW["effort"]


class BatchPlanIn(BaseModel):
    total_pages: int | None = Field(default=None, ge=1)
    pages_per_request: int = Field(default=5, ge=1, le=20)
    requests_per_batch: int = Field(default=2, ge=1, le=20)
    model: str = DEFAULT_TRANSLATION["model"]
    effort: str = DEFAULT_TRANSLATION["effort"]
    review_model: str = DEFAULT_REVIEW["model"]
    review_effort: str = DEFAULT_REVIEW["effort"]


class LayerIn(BaseModel):
    language: str = Field(pattern="^[a-z]{2,8}$")
    label: str = Field(min_length=2, max_length=80)
    source_layer: str = "modern_turkish"
    model: str = DEFAULT_TRANSLATION["model"]
    effort: str = DEFAULT_TRANSLATION["effort"]
    translation_style: str = Field(default="balanced", pattern="^(faithful|balanced|natural|custom)$")
    custom_prompt: str = Field(default="", max_length=12000)


class LayerTranslateIn(BaseModel):
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)


class PilotPlanIn(BaseModel):
    model: str = DEFAULT_TRANSLATION["model"]
    effort: str = DEFAULT_TRANSLATION["effort"]
    pages_per_request: int = Field(default=5, ge=1, le=20)
    requests_per_batch: int = Field(default=2, ge=1, le=20)


class CredentialIn(BaseModel):
    provider: str = Field(pattern="^(anthropic|google|openai)$")
    api_key: str = Field(min_length=8)


@app.get("/api/health")
def health(): return {"status": "ok"}


@app.post("/api/projects")
def create_project(data: ProjectIn):
    with Session.begin() as db:
        p = Project(title=data.title, source_language=data.source_language); db.add(p); db.flush()
        return {"id": p.id, "title": p.title, "source_language": p.source_language}


@app.get("/api/projects")
def list_projects():
    with Session() as db:
        projects = db.scalars(select(Project).order_by(Project.created_at.desc())).all()
        result=[]
        for p in projects:
            cost=float(db.scalar(select(__import__('sqlalchemy').func.coalesce(__import__('sqlalchemy').func.sum(Ledger.amount_usd),0)).where(Ledger.project_id==p.id)) or 0)
            result.append({"id":p.id,"title":p.title,"source_language":p.source_language,"cost_usd":cost,"uploaded":bool(p.source_path) or db.scalar(select(func.count()).select_from(Page).where(Page.project_id==p.id))>0,"source_filename":p.source_filename})
        return result


@app.post("/api/projects/{project_id}/upload")
async def upload(project_id: str, file: UploadFile = File(...)):
    with Session.begin() as db:
        project=db.get(Project, project_id)
        if not project: raise HTTPException(404, "Project not found")
        has_pages=db.scalar(select(func.count()).select_from(Page).where(Page.project_id==project_id))
        if project.source_path or has_pages: raise HTTPException(409, "A source book is already registered for this project. Create a new project to upload another book.")
    safe_name = Path(file.filename or "book.bin").name
    dest = DATA / project_id; dest.mkdir(exist_ok=True)
    target = dest / f"{uuid.uuid4()}-{safe_name}"
    target.write_bytes(await file.read())
    with Session.begin() as db:
        project=db.get(Project,project_id)
        if project.source_path: target.unlink(missing_ok=True); raise HTTPException(409,"A source book has already been uploaded.")
        project.source_filename=safe_name;project.source_path=str(target)
    return {"filename": safe_name, "stored": str(target), "message": "Source saved. Page extraction adapter is not configured yet."}


@app.post("/api/projects/{project_id}/runs")
def plan_run(project_id: str, data: RunIn):
    if len(set(data.judge_models)) != len(data.judge_models): raise HTTPException(422,"Judge model selections must be unique")
    if data.kind != "benchmark" and data.judge_models: raise HTTPException(422,"Judge models are only available for benchmark evaluation")
    candidates=[(c.model,check_effort(c.model,c.effort)) for c in data.configs] or [(data.model,check_effort(data.model,data.effort))]
    if data.kind != "benchmark" and len(candidates)>1: raise HTTPException(422,"Only benchmarks can compare several configurations")
    limit=max_benchmark_configs()
    if data.kind=="benchmark" and len(candidates)>limit: raise HTTPException(422,f"A benchmark may compare at most {limit} configurations")
    if len(set(candidates))!=len(candidates): raise HTTPException(422,"Benchmark configurations must be unique (model + reasoning effort)")
    with Session.begin() as db:
        if not db.get(Project, project_id): raise HTTPException(404, "Project not found")
        configs=[(data.kind,m,e,data.estimate_usd) for m,e in candidates]
        if data.kind=="benchmark": configs.extend(("evaluation",j,check_effort(j,data.judge_efforts.get(j,"")),data.estimate_usd) for j in data.judge_models)
        result=[]
        groups=[data.pages[i:i+data.pages_per_request] for i in range(0,len(data.pages),data.pages_per_request)]
        for kind,model,effort,estimate in configs:
            run=Run(project_id=project_id,kind=kind,model=model,effort=effort,target_language=data.target_language,prompt=data.prompt,pages=data.pages,judge_models=data.judge_models)
            db.add(run); db.flush()
            for i in range(0,len(groups),data.requests_per_batch): db.add(Batch(run_id=run.id,page_ids=[p for group in groups[i:i+data.requests_per_batch] for p in group],estimate_usd=estimate))
            db.flush(); batches=db.scalars(select(Batch).where(Batch.run_id==run.id)).all()
            result.extend({"id":b.id,"kind":kind,"model":model,"effort":effort,"pages":b.page_ids,"estimate_usd":float(b.estimate_usd)} for b in batches)
        return {"batches":result,"judge_count":len(data.judge_models)}


class ModelPatchIn(BaseModel):
    cost_tier: str | None = Field(default=None, pattern="^(cheaper|expensive|unknown)$")
    input_cost_per_million: float | None = Field(default=None, ge=0)
    output_cost_per_million: float | None = Field(default=None, ge=0)
    enabled_primary: bool | None = None
    enabled_secondary: bool | None = None
    default_effort: str | None = Field(default=None, pattern="^(low|medium|high)$")


class ThresholdIn(BaseModel):
    threshold_usd: float = Field(gt=0, le=1000)


@app.get("/api/catalog")
def catalog():
    with Session() as db:
        sync_row = db.get(AppSetting, "last_catalog_sync")
        summary_row = db.get(AppSetting, "last_catalog_sync_summary")
        last_sync = sync_row.value if sync_row else None
        last_summary = json.loads(summary_row.value) if summary_row and summary_row.value else None
    return {
        "models": db_models(),
        "efforts": EFFORTS,
        "defaults": {"translation": DEFAULT_TRANSLATION, "review": DEFAULT_REVIEW},
        "max_benchmark_configs": max_benchmark_configs(),
        "cost_tier_threshold_usd": get_cost_threshold(Session, AppSetting),
        "last_catalog_sync": last_sync,
        "last_catalog_sync_summary": last_summary,
    }


@app.get("/api/models")
def list_models():
    return catalog()


@app.post("/api/models/sync")
def trigger_model_sync():
    """Fetch models from Anthropic, Google Gemini, and OpenAI APIs and re-categorize tiers."""
    summary = sync_all_providers(Session, ModelEntry, AppSetting, Credential)
    return {"summary": summary, **catalog()}


@app.put("/api/models/threshold")
def update_cost_threshold(data: ThresholdIn):
    with Session.begin() as db:
        row = db.get(AppSetting, "cost_tier_threshold_usd")
        if row:
            row.value = str(data.threshold_usd)
        else:
            db.add(AppSetting(key="cost_tier_threshold_usd", value=str(data.threshold_usd)))
        for m in db.scalars(select(ModelEntry)).all():
            if m.input_cost_per_million is not None and m.output_cost_per_million is not None:
                m.cost_tier = categorize_tier(m.id, m.input_cost_per_million, m.output_cost_per_million, data.threshold_usd)
    return catalog()


@app.patch("/api/models/{model_id}")
def update_model(model_id: str, data: ModelPatchIn):
    threshold = get_cost_threshold(Session, AppSetting)
    with Session.begin() as db:
        m = db.get(ModelEntry, model_id)
        if not m:
            raise HTTPException(404, "Model not found")
        if data.input_cost_per_million is not None:
            m.input_cost_per_million = data.input_cost_per_million
        if data.output_cost_per_million is not None:
            m.output_cost_per_million = data.output_cost_per_million
        if data.cost_tier is not None:
            m.cost_tier = data.cost_tier
        elif data.input_cost_per_million is not None or data.output_cost_per_million is not None:
            m.cost_tier = categorize_tier(m.id, m.input_cost_per_million, m.output_cost_per_million, threshold)
        if data.enabled_primary is not None:
            m.enabled_primary = data.enabled_primary
        if data.enabled_secondary is not None:
            m.enabled_secondary = data.enabled_secondary
        if data.default_effort is not None:
            m.default_effort = data.default_effort
        db.flush()
        return serialize_model(m)


@app.get("/api/settings/app")
def get_app_settings():
    return {"max_benchmark_configs":max_benchmark_configs(),"default_max_benchmark_configs":DEFAULT_MAX_BENCHMARK_CONFIGS}


@app.put("/api/settings/app")
def save_app_settings(data: AppSettingsIn):
    with Session.begin() as db:
        row=db.get(AppSetting,"max_benchmark_configs")
        if row: row.value=str(data.max_benchmark_configs)
        else: db.add(AppSetting(key="max_benchmark_configs",value=str(data.max_benchmark_configs)))
    return get_app_settings()


@app.get("/api/settings/language-instructions")
def get_language_instructions():
    with Session() as db:
        row = db.get(AppSetting, "language_instructions")
        settings = json.loads(row.value) if row and row.value else {}
    enabled = set(settings.get("enabled", []))
    overrides = settings.get("overrides", {})
    return [{"key": key, "original": read_prompt(key), "text": overrides.get(key, read_prompt(key)),
             "enabled": key in enabled} for key in INSTRUCTION_KEYS]


@app.put("/api/settings/language-instructions")
def save_language_instruction(data: LanguageInstructionUpdate):
    if data.key not in INSTRUCTION_KEYS: raise HTTPException(404, "Language instruction not found")
    with Session.begin() as db:
        row = db.get(AppSetting, "language_instructions")
        settings = json.loads(row.value) if row and row.value else {}
        enabled = set(settings.get("enabled", []))
        overrides = settings.get("overrides", {})
        if data.enabled: enabled.add(data.key)
        else: enabled.discard(data.key)
        original = read_prompt(data.key)
        if data.text.strip() == original:
            overrides.pop(data.key, None)
        else:
            overrides[data.key] = data.text.strip()
        value = json.dumps({"enabled": sorted(enabled), "overrides": overrides}, ensure_ascii=False)
        if row: row.value = value
        else: db.add(AppSetting(key="language_instructions", value=value))
    return {"key": data.key, "enabled": data.enabled, "text": data.text.strip()}


@app.post("/api/settings/language-instructions/{key}/reset")
def reset_language_instruction(key: str):
    if key not in INSTRUCTION_KEYS: raise HTTPException(404, "Language instruction not found")
    with Session.begin() as db:
        row = db.get(AppSetting, "language_instructions")
        settings = json.loads(row.value) if row and row.value else {}
        settings.setdefault("overrides", {}).pop(key, None)
        value = json.dumps(settings, ensure_ascii=False)
        if row: row.value = value
        else: db.add(AppSetting(key="language_instructions", value=value))
    return {"key": key, "text": read_prompt(key)}


@app.post("/api/projects/{project_id}/launch")
def launch(project_id: str, data: LaunchIn):
    # Fail closed until a native batch adapter and durable worker are configured.
    with Session.begin() as db:
        rows=db.scalars(select(Batch).where(Batch.id.in_(data.batch_ids))).all()
        if not rows or any(db.get(Run,b.run_id).project_id != project_id for b in rows): raise HTTPException(404,"Batches not found in this project")
        total=sum(float(b.estimate_usd) for b in rows)
        if total > data.max_spend_usd: raise HTTPException(409,f"Estimate ${total:.4f} exceeds approved ceiling")
        raise HTTPException(501,"No native provider batch worker is configured. No paid requests were submitted.")


@app.get("/api/projects/{project_id}/runs")
def project_runs(project_id: str):
    with Session() as db:
        if not db.get(Project,project_id): raise HTTPException(404,"Project not found")
        out=[]
        for r in db.scalars(select(Run).where(Run.project_id==project_id).order_by(Run.created_at.desc())).all():
            batches=db.scalars(select(Batch).where(Batch.run_id==r.id)).all()
            out.append({"id":r.id,"kind":r.kind,"model":r.model,"effort":r.effort,"target_language":r.target_language,"judge_models":r.judge_models,"status":r.status,"created_at":r.created_at.isoformat(),"occurred_at":r.occurred_at.isoformat() if r.occurred_at else None,"occurred_precision":r.occurred_precision,"workflow_order":r.workflow_order,"pages":r.pages,"batches":[{"id":b.id,"pages":b.page_ids,"status":b.status,"estimate_usd":float(b.estimate_usd),"incurred_usd":float(b.incurred_usd)} for b in batches]})
        return out


PILOT_CLI_DIR = Path(__file__).resolve().parents[2] / "asikpasazade-benchmark"
PILOT_WORKSPACE = PILOT_CLI_DIR / "digitization-run-pilot"
PILOT_PYTHON = PILOT_CLI_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PILOT_LOCK = threading.Lock()


def pilot_project(project_id: str) -> Project:
    with Session() as db:
        project = db.get(Project, project_id)
        if not project: raise HTTPException(404, "Project not found")
        imported_runs=db.scalar(select(func.count()).select_from(Run).where(Run.project_id == project_id, Run.prompt.like("Imported historical pilot run%")))
        if project.source_filename != "Asikpasazade_Tevarih-i_Al-i_Osman_IA.pdf" or not imported_runs:
            raise HTTPException(409, "The local Opus pilot workflow is available only for the imported Âşıkpaşazâde book.")
        if not PILOT_PYTHON.is_file() or not PILOT_WORKSPACE.is_dir():
            raise HTTPException(503, "The local pilot pipeline is unavailable on this server.")
        return project


def pilot_manifests() -> list[dict]:
    manifests = []
    for path in sorted((PILOT_WORKSPACE / "batches").glob("batch-*/manifest.json")):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if re.fullmatch(r"batch-\d{4,}", value.get("local_batch_id", "")):
                manifests.append(value)
        except (ValueError, OSError):
            continue
    return manifests


def pdf_page_count(project: Project) -> int | None:
    path = PILOT_CLI_DIR.parent / project.source_filename
    try:
        r = subprocess.run([str(PILOT_PYTHON), "-c", "import sys,fitz;print(len(fitz.open(sys.argv[1])))", str(path)],
                           capture_output=True, text=True, timeout=60, check=False)
        return int(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError, OSError, subprocess.TimeoutExpired):
        return None


def rebuild_batch_plan(project_id: str, total_pages: int, data: BatchPlanIn, manifests: list[dict]) -> None:
    """Keep slots already started locally, regenerate every unstarted slot after them."""
    model = data.model; effort = check_effort(model, data.effort)
    rmodel = data.review_model; reffort = check_effort(rmodel, data.review_effort)
    if model not in MODEL_IDS or rmodel not in MODEL_IDS: raise HTTPException(422, "Unknown model")
    with Session.begin() as db:
        slots = db.scalars(select(BatchPlan).where(BatchPlan.project_id == project_id)).all()
        kept = [x for x in slots if x.local_batch_id]
        for x in slots:
            if not x.local_batch_id: db.delete(x)
        db.flush()
        known = {x.local_batch_id for x in kept}
        for m in manifests:
            if m["local_batch_id"] in known or not m.get("start_pdf_page"): continue
            kept.append(BatchPlan(project_id=project_id, seq=0, start_page=int(m["start_pdf_page"]), end_page=int(m["end_pdf_page"]),
                pages_per_request=int(m.get("pages_per_request") or data.pages_per_request), requests_per_batch=int(m.get("requests_per_batch") or data.requests_per_batch),
                model=m.get("model") or model, effort=m.get("effort") or effort, review_model=rmodel, review_effort=reffort, local_batch_id=m["local_batch_id"]))
            db.add(kept[-1])
        start = max((x.end_page for x in kept), default=0) + 1
        new = []
        while start <= total_pages:
            end = min(start + data.pages_per_request * data.requests_per_batch - 1, total_pages)
            slot = BatchPlan(project_id=project_id, seq=0, start_page=start, end_page=end, pages_per_request=data.pages_per_request,
                requests_per_batch=data.requests_per_batch, model=model, effort=effort, review_model=rmodel, review_effort=reffort)
            db.add(slot); new.append(slot); start = end + 1
        for i, x in enumerate(sorted(kept + new, key=lambda x: x.start_page), 1): x.seq = i


def batch_plan_rows(project_id: str, manifests: list[dict]) -> list[dict]:
    by_id = {m["local_batch_id"]: m for m in manifests}
    with Session() as db:
        slots = db.scalars(select(BatchPlan).where(BatchPlan.project_id == project_id).order_by(BatchPlan.seq)).all()
        return [{"seq":x.seq,"start_page":x.start_page,"end_page":x.end_page,"pages_per_request":x.pages_per_request,"requests_per_batch":x.requests_per_batch,
                 "model":x.model,"effort":x.effort,"review_model":x.review_model,"review_effort":x.review_effort,"local_batch_id":x.local_batch_id,
                 "status":by_id.get(x.local_batch_id,{}).get("status","not_started") if x.local_batch_id else "not_started"} for x in slots]


def ensure_batch_plan(project_id: str, manifests: list[dict]) -> None:
    """Backfill the book manifest for projects seeded from the pilot run that predate persisted plans."""
    with Session() as db:
        if db.scalar(select(func.count()).select_from(BatchPlan).where(BatchPlan.project_id == project_id)): return
        project = db.get(Project, project_id)
    total = pdf_page_count(project)
    if total: rebuild_batch_plan(project_id, total, BatchPlanIn(), manifests)


def pilot_workflow_state(project_id: str) -> dict:
    pilot_project(project_id)
    manifests = pilot_manifests()
    ensure_batch_plan(project_id, manifests)
    validated_pages = {int(page) for m in manifests for request in m.get("requests", [])
                       if request.get("status") == "validated" for page in request.get("expected_pages", [])}
    next_start = 1
    while next_start in validated_pages: next_start += 1
    active = next((m for m in reversed(manifests) if m.get("status") != "validated" and
                   any(int(page) not in validated_pages for request in m.get("requests", [])
                       for page in request.get("expected_pages", []))), None)
    next_number = max((int(m["local_batch_id"].split("-")[1]) for m in manifests), default=0) + 1
    def summary(m: dict) -> dict:
        return {"id":m["local_batch_id"],"status":m.get("status"),"start_page":m.get("start_pdf_page"),"end_page":m.get("end_pdf_page"),"pages_per_request":m.get("pages_per_request"),"requests_per_batch":m.get("requests_per_batch"),"model":m.get("model"),"effort":m.get("effort"),"max_output_tokens":m.get("max_output_tokens"),"requests":[{"id":r.get("custom_id"),"pages":r.get("expected_pages"),"status":r.get("status")} for r in m.get("requests", [])],"provider_batch_id":m.get("provider_batch_id"),"incomplete_requests":m.get("incomplete_custom_ids", [])}
    return {"available":True,"cli_directory":str(PILOT_CLI_DIR),"next_start_page":next_start,"next_batch_id":f"batch-{next_number:04d}","active_batch":summary(active) if active else None,"batches":[summary(m) for m in manifests],"plan":batch_plan_rows(project_id, manifests)}


def pilot_cli(*args: str) -> str:
    child_env=os.environ.copy()
    md_keys=_config_md_keys()
    with Session() as db:
        for provider, env_name in (("anthropic", "ANTHROPIC_API_KEY"), ("google", "GEMINI_API_KEY"), ("openai", "OPENAI_API_KEY")):
            credential = db.get(Credential, provider)
            if credential:
                encryption_key = os.getenv("CREDENTIAL_ENCRYPTION_KEY")
                if not encryption_key: raise HTTPException(503, f"The saved {provider} key cannot be decrypted by this server.")
                child_env[env_name] = Fernet(encryption_key.encode()).decrypt(credential.encrypted_key.encode()).decode()
            elif not child_env.get(env_name) and md_keys.get(provider):
                child_env[env_name] = md_keys[provider]
    try:
        result = subprocess.run([str(PILOT_PYTHON), "-m", "src.cli", *args, "--workspace", str(PILOT_WORKSPACE)],
                                cwd=PILOT_CLI_DIR, env=child_env, capture_output=True, text=True, timeout=180, check=False)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Pipeline command timed out. Inspect the local manifest before trying again.")
    if result.returncode:
        err_text = (result.stderr or result.stdout or "").strip()
        try:
            with (DATA / "pilot_cli.log").open("a", encoding="utf-8") as fh:
                fh.write(f"\n[{datetime.now(timezone.utc).isoformat()}] {' '.join(args)}\n{err_text}\n")
        except OSError:
            pass
        last_line = err_text.splitlines()[-1][:240] if err_text else "Unknown pipeline error"
        raise HTTPException(409, f"Pipeline failed: {last_line}")
    return result.stdout.strip()


@app.get("/api/projects/{project_id}/pilot-workflow")
def get_pilot_workflow(project_id: str):
    return pilot_workflow_state(project_id)


@app.post("/api/projects/{project_id}/pilot-workflow/plan")
def plan_pilot_batch(project_id: str, data: PilotPlanIn):
    with Session() as db:
        entry = db.get(ModelEntry, data.model)
        if not entry or not entry.enabled_primary:
            raise HTTPException(422, "Selected model is not enabled for primary translation in Models settings.")
    if not data.model.startswith("claude-"): raise HTTPException(422,"Translation pilot batches use an Anthropic Claude model.")
    effort=check_effort(data.model,data.effort)
    with PILOT_LOCK:
        project = pilot_project(project_id)
        before = pilot_workflow_state(project_id)
        if before["active_batch"]:
            raise HTTPException(409, f"Finish or inspect {before['active_batch']['id']} before planning another batch.")
        pilot_cli("plan", "--start-page", str(before["next_start_page"]),
                  "--pages-per-request", str(data.pages_per_request),
                  "--requests-per-batch", str(data.requests_per_batch),
                  "--model", data.model, "--effort", effort,
                  "--source-pdf", str(PILOT_CLI_DIR.parent / project.source_filename))
        plan = before["plan"]
        total = max((x["end_page"] for x in plan), default=0) or (pdf_page_count(project) or 0)
        rebuild_batch_plan(project_id, total, BatchPlanIn(pages_per_request=data.pages_per_request, requests_per_batch=data.requests_per_batch,
            model=data.model, effort=effort), pilot_manifests())
        return pilot_workflow_state(project_id)


@app.get("/api/projects/{project_id}/batch-plan")
def get_batch_plan(project_id: str):
    state = pilot_workflow_state(project_id)
    return {"plan": state["plan"], "total_pages": max((x["end_page"] for x in state["plan"]), default=0)}


@app.post("/api/projects/{project_id}/batch-plan")
def build_batch_plan(project_id: str, data: BatchPlanIn):
    """Rebuild the manifest of unstarted batches. Batches already planned locally are never altered."""
    with PILOT_LOCK:
        project = pilot_project(project_id)
        total = data.total_pages or pdf_page_count(project)
        if not total: raise HTTPException(422, "Total page count is unknown; provide total_pages.")
        rebuild_batch_plan(project_id, total, data, pilot_manifests())
        return get_batch_plan(project_id)


@app.post("/api/projects/{project_id}/pilot-workflow/{batch_id}/submit")
def submit_pilot_batch(project_id: str, batch_id: str):
    with PILOT_LOCK:
        pilot_project(project_id)
        manifest = next((m for m in pilot_manifests() if m.get("local_batch_id") == batch_id), None)
        if not manifest: raise HTTPException(404, "Pilot batch not found")
        if manifest.get("status") != "planned": raise HTTPException(409, "Only a planned batch can be submitted.")
        pilot_cli("submit", batch_id)
        return pilot_workflow_state(project_id)


@app.post("/api/projects/{project_id}/pilot-workflow/{batch_id}/review")
def review_pilot_batch(project_id: str, batch_id: str, data: PilotReviewIn):
    if data.model not in MODEL_IDS: raise HTTPException(422,"Unknown review model")
    effort=check_effort(data.model,data.effort)
    with PILOT_LOCK:
        pilot_project(project_id)
        manifest = next((m for m in pilot_manifests() if m.get("local_batch_id") == batch_id), None)
        if not manifest: raise HTTPException(404, "Pilot batch not found")
        if manifest.get("status") != "validated": raise HTTPException(409, "Review requires a validated translation batch.")
        return {"output":pilot_cli("review","--batch-id",batch_id,"--model",data.model,"--effort",effort),"workflow":pilot_workflow_state(project_id)}


@app.post("/api/projects/{project_id}/pilot-workflow/{batch_id}/status")
def check_pilot_batch(project_id: str, batch_id: str):
    pilot_project(project_id)
    manifest = next((m for m in pilot_manifests() if m.get("local_batch_id") == batch_id), None)
    if not manifest: raise HTTPException(404, "Pilot batch not found")
    return {"output":pilot_cli("status", batch_id),"workflow":pilot_workflow_state(project_id)}


@app.post("/api/projects/{project_id}/pilot-workflow/{batch_id}/download")
def download_pilot_batch(project_id: str, batch_id: str):
    with PILOT_LOCK:
        pilot_project(project_id)
        manifest = next((m for m in pilot_manifests() if m.get("local_batch_id") == batch_id), None)
        if not manifest: raise HTTPException(404, "Pilot batch not found")
        pilot_cli("download", batch_id)
        manifest = next(m for m in pilot_manifests() if m.get("local_batch_id") == batch_id)
        page_ids = [f"p{n:05d}" for n in range(int(manifest["start_pdf_page"]), int(manifest["end_pdf_page"]) + 1)]
        usage = [r.get("usage") or {} for r in manifest.get("requests", [])]
        cost = sum(float(u.get("estimated_cost_usd", 0)) for u in usage)
        marker = f"Local CLI batch {batch_id}"
        with Session.begin() as db:
            run = db.scalar(select(Run).where(Run.project_id == project_id, Run.prompt == marker))
            if not run:
                run = Run(project_id=project_id, kind="translation", model=manifest["model"], effort=manifest.get("effort", ""),
                          target_language="ota-Arab + ota-Latn + tr-Latn", prompt=marker, pages=page_ids,
                          occurred_at=datetime.fromisoformat(manifest["created_at"]), occurred_precision="timestamp")
                db.add(run); db.flush()
            run.status = manifest["status"]
            batch = db.scalar(select(Batch).where(Batch.run_id == run.id))
            if not batch:
                batch = Batch(run_id=run.id, page_ids=page_ids)
                db.add(batch); db.flush()
            batch.status = manifest["status"]
            batch.incurred_usd = cost
            ledger = db.scalar(select(Ledger).where(Ledger.batch_id == batch.id))
            if not ledger:
                ledger = Ledger(project_id=project_id, batch_id=batch.id)
                db.add(ledger)
            ledger.amount_usd = cost
            ledger.input_tokens = sum(int(u.get("input_tokens", 0)) for u in usage)
            ledger.output_tokens = sum(int(u.get("output_tokens_including_thinking", 0)) for u in usage)
            for request in manifest.get("requests", []):
                if request.get("status") != "validated": continue
                for relative in request.get("page_files", []):
                    payload = json.loads((PILOT_WORKSPACE / "batches" / batch_id / relative).read_text(encoding="utf-8"))
                    number = int(payload["pdf_page_number"])
                    page_id = f"p{number:05d}"
                    existing = db.get(Page, page_id)
                    if existing and existing.project_id != project_id:
                        raise HTTPException(409, f"Page ID {page_id} belongs to another project")
                    if not existing:
                        db.add(Page(id=page_id, project_id=project_id, pdf_page_number=number,
                                    page_type=payload.get("page_type", "unknown"), page_quality=payload.get("page_quality", ""),
                                    image_path=archive_page_image(project_id, number, PILOT_WORKSPACE / "inputs" / f"p{number:05d}.png"), content=payload))
        return pilot_workflow_state(project_id)


BUILTIN_LAYERS = [
    {"id": "ottoman_arabic", "label": "Ottoman Turkish (Arabic script)", "rtl": True, "builtin": True},
    {"id": "ottoman_latin", "label": "Ottoman Turkish (Latin transliteration)", "rtl": False, "builtin": True},
    {"id": "modern_turkish", "label": "Modern Turkish", "rtl": False, "builtin": True},
]
RTL_LANGUAGES = {"ur", "ar", "fa", "ps", "sd", "he"}


def layer_folder(language: str, local_id: str) -> Path:
    return PILOT_WORKSPACE / "translations" / language / local_id


def sync_translation(project_id: str, translation_id: str) -> Translation:
    """Import validated text from the local manifest into the database and refresh status and cost."""
    with Session.begin() as db:
        t = db.get(Translation, translation_id)
        if not t or t.project_id != project_id: raise HTTPException(404, "Translation not found")
        folder = layer_folder(t.language, t.local_id)
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        t.status = manifest.get("status", t.status)
        imported = 0
        for request in manifest.get("requests", []):
            if request.get("status") != "validated": continue
            texts = json.loads((folder / request["text_file"]).read_text(encoding="utf-8"))
            for number, blocks in texts.items():
                page_id = f"p{int(number):05d}"
                row = db.scalar(select(TranslationPage).where(TranslationPage.translation_id == t.id, TranslationPage.page_id == page_id))
                if row: row.texts = blocks
                else: db.add(TranslationPage(translation_id=t.id, project_id=project_id, language=t.language, page_id=page_id, texts=blocks))
                imported += 1
        t.page_count = db.scalar(select(func.count()).select_from(TranslationPage).where(TranslationPage.translation_id == t.id)) or 0
        cost = sum(float((r.get("usage") or {}).get("estimated_cost_usd", 0)) for r in manifest.get("requests", []))
        if cost:
            t.cost_usd = cost
            marker = f"Derived translation {t.id}"
            run = db.scalar(select(Run).where(Run.project_id == project_id, Run.prompt == marker))
            if not run:
                run = Run(project_id=project_id, kind="derived", model=t.model, effort=t.effort, target_language=t.language, prompt=marker, pages=[], status=t.status)
                db.add(run); db.flush()
            run.status = t.status
            batch = db.scalar(select(Batch).where(Batch.run_id == run.id))
            if not batch:
                batch = Batch(run_id=run.id, page_ids=[]); db.add(batch); db.flush()
            batch.status = t.status; batch.incurred_usd = cost
            ledger = db.scalar(select(Ledger).where(Ledger.batch_id == batch.id))
            if not ledger:
                ledger = Ledger(project_id=project_id, batch_id=batch.id); db.add(ledger)
            ledger.amount_usd = cost
        db.flush()
        return t


def translation_view(t: Translation) -> dict:
    return {
        "id": t.id, "language": t.language, "label": t.label, "source_layer": t.source_layer,
        "provider": t.provider, "model": t.model, "effort": t.effort, "provider_batch_id": t.provider_batch_id,
        "status": t.status, "start_page": t.start_page, "end_page": t.end_page, "page_count": t.page_count,
        "cost_usd": float(t.cost_usd), "error_message": t.error_message,
        "request_archive": t.request_archive or {}, "response_archive": t.response_archive or {},
        "created_at": t.created_at.isoformat(),
        "submitted_at": t.submitted_at.isoformat() if t.submitted_at else None,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
    }


def layer_view(x: TranslationLayer) -> dict:
    return {"language": x.language, "label": x.label, "source_layer": x.source_layer, "model": x.model, "effort": x.effort,
            "translation_style": x.translation_style, "custom_prompt": x.custom_prompt}


@app.get("/api/projects/{project_id}/translations")
def list_translations(project_id: str):
    """Everything previewable (built-in layers + added languages), the added-language settings, and per-batch translation runs."""
    with Session() as db:
        if not db.get(Project, project_id): raise HTTPException(404, "Project not found")
        runs = db.scalars(select(Translation).where(Translation.project_id == project_id).order_by(Translation.created_at)).all()
        plans = db.scalars(select(TranslationLayer).where(TranslationLayer.project_id == project_id).order_by(TranslationLayer.created_at)).all()
        layers = []
        for x in plans:
            pages = db.scalar(select(func.count(func.distinct(TranslationPage.page_id))).where(TranslationPage.project_id == project_id, TranslationPage.language == x.language)) or 0
            layers.append({"id": x.language, "label": x.label, "rtl": x.language in RTL_LANGUAGES, "builtin": False, "pages": pages})
        return {"layers": BUILTIN_LAYERS + layers, "layer_plans": [layer_view(x) for x in plans], "translations": [translation_view(t) for t in runs]}


@app.post("/api/projects/{project_id}/translation-layers")
def add_translation_layer(project_id: str, data: LayerIn):
    """Add a language to the book. Free: it only adds a column to the batch grid."""
    effort = check_effort(data.model, data.effort)
    if data.translation_style == "custom" and not data.custom_prompt.strip():
        raise HTTPException(422, "Enter a custom translation prompt.")
    with Session() as db:
        entry = db.get(ModelEntry, data.model)
        if not entry:
            raise HTTPException(422, "Unknown translation model.")
        if not entry.enabled_secondary:
            raise HTTPException(422, f"{entry.label} is disabled for secondary translations in Models settings.")
    if data.language in {l["id"] for l in BUILTIN_LAYERS}: raise HTTPException(422, "That is a built-in layer.")
    with Session.begin() as db:
        if not db.get(Project, project_id): raise HTTPException(404, "Project not found")
        if db.scalar(select(TranslationLayer).where(TranslationLayer.project_id == project_id, TranslationLayer.language == data.language)):
            raise HTTPException(409, "That language was already added.")
        known = {l["id"] for l in BUILTIN_LAYERS} | set(db.scalars(select(TranslationLayer.language).where(TranslationLayer.project_id == project_id)).all())
        if data.source_layer not in known or data.source_layer == data.language: raise HTTPException(422, "Choose an existing language to translate from.")
        x = TranslationLayer(project_id=project_id, language=data.language, label=data.label, source_layer=data.source_layer,
                             model=data.model, effort=effort, translation_style=data.translation_style,
                             custom_prompt=data.custom_prompt.strip() if data.translation_style == "custom" else "")
        db.add(x); db.flush()
        return layer_view(x)


@app.put("/api/projects/{project_id}/translation-layers/{language}")
def update_translation_layer(project_id: str, language: str, data: LayerIn):
    if data.language != language: raise HTTPException(422, "Language code cannot be changed.")
    if data.translation_style == "custom" and not data.custom_prompt.strip():
        raise HTTPException(422, "Enter a custom translation prompt.")
    effort = check_effort(data.model, data.effort)
    with Session.begin() as db:
        layer = db.scalar(select(TranslationLayer).where(TranslationLayer.project_id == project_id, TranslationLayer.language == language))
        if not layer: raise HTTPException(404, "Language not found")
        model = db.get(ModelEntry, data.model)
        if not model or not model.enabled_secondary: raise HTTPException(422, "Choose an enabled secondary translation model.")
        known = {l["id"] for l in BUILTIN_LAYERS} | set(db.scalars(select(TranslationLayer.language).where(TranslationLayer.project_id == project_id)).all())
        if data.source_layer not in known or data.source_layer == language: raise HTTPException(422, "Choose an existing source language.")
        layer.label, layer.source_layer, layer.model, layer.effort = data.label, data.source_layer, data.model, effort
        layer.translation_style = data.translation_style
        layer.custom_prompt = data.custom_prompt.strip() if data.translation_style == "custom" else ""
        return layer_view(layer)


def source_texts(db, project_id: str, layer_id: str, pages: list) -> tuple[dict, str]:
    """Return {page_id: {block_id: text}} for the source language, and its display label."""
    builtin = next((l for l in BUILTIN_LAYERS if l["id"] == layer_id), None)
    if builtin:
        out = {pg.id: {b["block_id"]: b.get(layer_id, "") for b in (pg.content or {}).get("content_blocks", []) if str(b.get(layer_id, "")).strip()} for pg in pages}
        return out, builtin["label"]
    label = db.scalar(select(TranslationLayer.label).where(TranslationLayer.project_id == project_id, TranslationLayer.language == layer_id)) or layer_id
    out = current_translation_texts(db, project_id, layer_id)
    return out, label


def current_translation_pages(db, project_id: str, language: str) -> dict:
    """Use the newest completed run for each page; retain older text during a retry."""
    runs = db.scalars(select(Translation).where(
        Translation.project_id == project_id, Translation.language == language,
        Translation.status.in_(["validated", "partial"]),
    ).order_by(Translation.created_at.desc(), Translation.id.desc())).all()
    result = {}
    for status in ("validated", "partial"):
        for run in runs:
            if run.status != status: continue
            for page in db.scalars(select(TranslationPage).where(TranslationPage.translation_id == run.id)).all():
                result.setdefault(page.page_id, page)
    return result


def current_translation_texts(db, project_id: str, language: str) -> dict:
    return {page_id: page.texts for page_id, page in current_translation_pages(db, project_id, language).items()}


_ENV_BY_PROVIDER = {"anthropic": "ANTHROPIC_API_KEY", "google": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}
_TRANSLATION_LOCK = threading.Lock()


def _record_translation_ledger(db, project_id: str, t: Translation, cost: float, in_tok: int, out_tok: int) -> None:
    if cost <= 0:
        return
    marker = f"Derived translation {t.id}"
    run = db.scalar(select(Run).where(Run.project_id == project_id, Run.prompt == marker))
    if not run:
        run = Run(project_id=project_id, kind="derived", model=t.model, effort=t.effort, target_language=t.language, prompt=marker, pages=[], status=t.status)
        db.add(run); db.flush()
    run.status = t.status
    batch = db.scalar(select(Batch).where(Batch.run_id == run.id))
    if not batch:
        batch = Batch(run_id=run.id, page_ids=[]); db.add(batch); db.flush()
    batch.status = t.status; batch.incurred_usd = cost
    ledger = db.scalar(select(Ledger).where(Ledger.batch_id == batch.id))
    if not ledger:
        ledger = Ledger(project_id=project_id, batch_id=batch.id); db.add(ledger)
    ledger.amount_usd = cost; ledger.input_tokens = in_tok; ledger.output_tokens = out_tok


def _compile_translation_requests(db, project_id: str, layer: TranslationLayer, t: Translation) -> tuple[list[dict], str]:
    pages = db.scalars(select(Page).where(Page.project_id == project_id, Page.pdf_page_number >= t.start_page,
                                          Page.pdf_page_number <= t.end_page).order_by(Page.pdf_page_number)).all()
    if not pages:
        raise HTTPException(409, "This batch has no stored pages yet. Translate the batch first.")
    texts, source_label = source_texts(db, project_id, layer.source_layer, pages)
    missing = [pg.pdf_page_number for pg in pages if not texts.get(pg.id)]
    if missing:
        raise HTTPException(409, f"{source_label} text is not available for PDF page(s) {', '.join(map(str, missing[:5]))}. Translate those into {source_label} first.")
    slot = db.scalar(select(BatchPlan).where(BatchPlan.project_id == project_id, BatchPlan.start_page == t.start_page, BatchPlan.end_page == t.end_page))
    per_request = slot.pages_per_request if slot else 5
    requests = []
    request_prompt = read_prompt("request").format(source_label=source_label, target_label=layer.label)
    for i in range(0, len(pages), per_request):
        chunk = pages[i:i + per_request]
        payload, expected = [], {}
        for pg in chunk:
            ids = list(texts[pg.id].keys()); types = {b["block_id"]: b.get("type") for b in (pg.content or {}).get("content_blocks", [])}
            expected[str(pg.pdf_page_number)] = ids
            payload.append({"pdf_page_number": pg.pdf_page_number, "printed_page_label": (pg.content or {}).get("printed_page_label"),
                            "content_blocks": [{"block_id": b, "type": types.get(b), "text": texts[pg.id][b]} for b in ids]})
        first, last = chunk[0].pdf_page_number, chunk[-1].pdf_page_number
        requests.append({
            "custom_id": f"{t.language}-{t.id[:8]}-p{first:05d}-p{last:05d}",
            "expected_pages": [pg.pdf_page_number for pg in chunk],
            "expected_blocks": expected,
            "user_prompt": (
                request_prompt + "\n"
                + json.dumps({"pages": payload}, ensure_ascii=False)
            ),
        })
    return requests, source_label


@app.post("/api/projects/{project_id}/translation-layers/{language}/translate")
def translate_batch(project_id: str, language: str, data: LayerTranslateIn):
    """Submit a secondary-language translation batch via the self-contained LLM Batch Gateway.
    No CLI, no provider SDKs, no dependency on external pilot folders. State is persisted in PostgreSQL
    and full request/response payloads are archived on block storage (`LLM_ARCHIVE_DIR`)."""
    if data.end_page < data.start_page:
        raise HTTPException(422, "End page must not precede start page")
    with _TRANSLATION_LOCK:
        md_keys = _config_md_keys()
        with Session.begin() as db:
            if not db.get(Project, project_id):
                raise HTTPException(404, "Project not found")
            layer = db.scalar(select(TranslationLayer).where(TranslationLayer.project_id == project_id, TranslationLayer.language == language))
            if not layer:
                raise HTTPException(404, "Language has not been added to this book")
            active_run = db.scalar(select(Translation).where(
                Translation.project_id == project_id, Translation.language == language,
                Translation.start_page == data.start_page, Translation.end_page == data.end_page,
                Translation.status == "submitted",
            ))
            if active_run:
                raise HTTPException(409, "This batch is already being translated. Wait for completion and use Check & import.")
            t = Translation(
                project_id=project_id, language=language, label=layer.label, source_layer=layer.source_layer,
                provider=provider_for_model(layer.model), model=layer.model, effort=layer.effort,
                start_page=data.start_page, end_page=data.end_page, page_count=0, status="planned",
            )
            db.add(t); db.flush()
            t.local_id = f"{language}-{t.id[:8]}"
            provider = t.provider or provider_for_model(layer.model)
            t.provider = provider
            requests, source_label = _compile_translation_requests(db, project_id, layer, t)
            t.requests_json = [{"custom_id": r["custom_id"], "expected_pages": r["expected_pages"], "expected_blocks": r["expected_blocks"]} for r in requests]
            api_key = _resolve_api_key(provider, _ENV_BY_PROVIDER.get(provider, ""), db, Credential, md_keys)
            tid, archive_prefix = t.id, f"{project_id}/translations/{t.id}"
            model, effort, target_label = layer.model, layer.effort, layer.label
            instruction_row = db.get(AppSetting, "language_instructions")
            instruction_settings = json.loads(instruction_row.value) if instruction_row and instruction_row.value else {}
        try:
            outcome = submit_translation_batch(
                store=ARCHIVE_STORE, logger=LLM_LOGGER, archive_prefix=archive_prefix,
                provider=provider, model=model, effort=effort, api_key=api_key,
                system_prompt=translation_system_prompt(
                    source_label, target_label, layer.translation_style, layer.custom_prompt,
                    source_layer=layer.source_layer, target_language=layer.language,
                    language_instructions_enabled=instruction_settings.get("enabled", []),
                    language_instruction_overrides=instruction_settings.get("overrides", {}),
                ), requests=requests,
            )
        except Exception as exc:
            with Session.begin() as db:
                t = db.get(Translation, tid)
                if t:
                    t.error_message = str(exc)[:1000]
            raise HTTPException(409, f"Translation submission failed: {str(exc)[:300]}")
        with Session.begin() as db:
            t = db.get(Translation, tid)
            t.provider_batch_id = outcome["provider_batch_id"]
            t.status = "submitted"
            t.error_message = ""
            t.request_archive = outcome["request_artifact"]
            t.submitted_at = datetime.now(timezone.utc)
            db.flush()
            return translation_view(t)


@app.get("/api/projects/{project_id}/translations/{language}/texts")
def translation_texts(project_id: str, language: str):
    with Session() as db:
        return current_translation_texts(db, project_id, language)


@app.get("/api/projects/{project_id}/translations/{language}/proper-names")
def translation_proper_names(project_id: str, language: str):
    with Session() as db:
        if not db.get(Project, project_id): raise HTTPException(404, "Project not found")
        return {page_id: page.proper_names or [] for page_id, page in current_translation_pages(db, project_id, language).items()}


@app.post("/api/projects/{project_id}/translations/check-all")
def check_all_translations(project_id: str):
    """Poll every submitted secondary-translation batch for this project and import any completed results."""
    with Session() as db:
        if not db.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        pending = [
            t.id for t in db.scalars(
                select(Translation).where(
                    Translation.project_id == project_id,
                    Translation.status == "submitted",
                    Translation.provider_batch_id != "",
                )
            ).all()
        ]
    imported = 0
    still_running = 0
    errors: list[str] = []
    for tid in pending:
        try:
            res = download_translation_layer(project_id, tid)
            if res.get("imported"):
                imported += 1
            elif res.get("translation") and res["translation"].get("status") == "failed":
                errors.append(res["translation"].get("error_message") or f"{tid[:8]} failed")
            else:
                still_running += 1
        except Exception as exc:
            errors.append(str(exc)[:180])
    return {"checked": len(pending), "imported": imported, "still_running": still_running, "errors": errors}


@app.post("/api/projects/{project_id}/translations/{translation_id}/submit")
def submit_translation_layer(project_id: str, translation_id: str):
    with Session() as db:
        t = db.get(Translation, translation_id)
        if not t or t.project_id != project_id:
            raise HTTPException(404, "Translation not found")
        if t.status != "planned":
            raise HTTPException(409, "Only a planned translation can be submitted.")
        return translate_batch(project_id, t.language, LayerTranslateIn(start_page=t.start_page, end_page=t.end_page))


@app.post("/api/projects/{project_id}/translations/{translation_id}/download")
def download_translation_layer(project_id: str, translation_id: str):
    with _TRANSLATION_LOCK:
        md_keys = _config_md_keys()
        with Session() as db:
            t = db.get(Translation, translation_id)
            if not t or t.project_id != project_id:
                raise HTTPException(404, "Translation not found")
            if not t.provider_batch_id:
                raise HTTPException(409, "This translation has not been submitted to a provider batch yet.")
            provider = t.provider or provider_for_model(t.model)
            api_key = _resolve_api_key(provider, _ENV_BY_PROVIDER.get(provider, ""), db, Credential, md_keys)
            entry = db.get(ModelEntry, t.model)
            std_in = entry.input_cost_per_million if entry else None
            std_out = entry.output_cost_per_million if entry else None
            batch_id, expected_requests, archive_prefix = t.provider_batch_id, t.requests_json or [], f"{project_id}/translations/{t.id}"
        try:
            outcome = check_and_download_batch(
                store=ARCHIVE_STORE, logger=LLM_LOGGER, archive_prefix=archive_prefix,
                provider=provider, provider_batch_id=batch_id, api_key=api_key,
                expected_requests=expected_requests, std_in_price=std_in, std_out_price=std_out,
            )
        except Exception as exc:
            LLM_LOGGER.error("poll_download_failed translation_id=%s error=%s", translation_id, exc)
            raise HTTPException(409, f"Could not check batch status: {str(exc)[:300]}")
        if not outcome.get("imported") and outcome.get("status") not in ("failed",):
            return {"provider_state": outcome["state"], "imported": False, "translation": None}
        with Session.begin() as db:
            t = db.get(Translation, translation_id)
            t.status = outcome["status"]
            t.response_archive = outcome.get("response_artifact") or t.response_archive
            t.error_message = "; ".join(outcome.get("errors", []))[:1000]
            t.completed_at = datetime.now(timezone.utc)
            for page_id, blocks in outcome.get("pages", {}).items():
                row = db.scalar(select(TranslationPage).where(TranslationPage.translation_id == t.id, TranslationPage.page_id == page_id))
                if row:
                    row.texts = blocks
                    row.proper_names = outcome.get("proper_names", {}).get(page_id, [])
                else:
                    db.add(TranslationPage(translation_id=t.id, project_id=project_id, language=t.language, page_id=page_id,
                                           texts=blocks, proper_names=outcome.get("proper_names", {}).get(page_id, [])))
            db.flush()
            t.page_count = db.scalar(select(func.count()).select_from(TranslationPage).where(TranslationPage.translation_id == t.id)) or 0
            cost = float(outcome.get("cost_usd", 0.0))
            if cost:
                t.cost_usd = cost
                _record_translation_ledger(db, project_id, t, cost, outcome.get("input_tokens", 0), outcome.get("output_tokens", 0))
            db.flush()
            return {"provider_state": outcome["state"], "imported": outcome.get("imported", False), "translation": translation_view(t)}


@app.get("/api/projects/{project_id}/benchmarks")
def project_benchmarks(project_id: str):
    with Session() as db:
        if not db.get(Project,project_id): raise HTTPException(404,"Project not found")
        return [{"model":b.model,"api_model":b.api_model,"effort":b.effort,"pages":b.pages,"mean_score":float(b.mean_score),"judge_scores":b.judge_scores,"prose_accuracy":float(b.prose_accuracy) if b.prose_accuracy is not None else None,"poetry_accuracy":float(b.poetry_accuracy) if b.poetry_accuracy is not None else None,"translation_cost_usd":float(b.translation_cost_usd),"evaluation_cost_usd":float(b.evaluation_cost_usd),"total_cost_usd":float(b.total_cost_usd),"details":b.details} for b in db.scalars(select(BenchmarkSnapshot).where(BenchmarkSnapshot.project_id==project_id).order_by(BenchmarkSnapshot.mean_score.desc())).all()]


@app.get("/api/projects/{project_id}/pages")
def project_pages(project_id: str):
    with Session() as db:
        if not db.get(Project,project_id): raise HTTPException(404,"Project not found")
        return [{"id":p.id,"pdf_page_number":p.pdf_page_number,"page_type":p.page_type,"page_quality":p.page_quality,"image_available":bool(p.image_path),"content":p.content} for p in db.scalars(select(Page).where(Page.project_id==project_id).order_by(Page.pdf_page_number)).all()]


@app.get("/api/projects/{project_id}/pages/{page_id}/image")
def page_image(project_id: str, page_id: str):
    with Session() as db:
        p=db.get(Page,page_id)
        if not p or p.project_id != project_id or not p.image_path: raise HTTPException(404,"Page image not found")
        path = page_image_file(p.image_path)
        if not path or not path.is_file(): raise HTTPException(404,"Page image not found")
        return FileResponse(path, media_type="image/png")


@app.put("/api/settings/credentials")
def save_credential(data: CredentialIn):
    key=os.getenv("CREDENTIAL_ENCRYPTION_KEY")
    if not key: raise HTTPException(503,"Set CREDENTIAL_ENCRYPTION_KEY in local .env before saving provider keys")
    encrypted=Fernet(key.encode()).encrypt(data.api_key.encode()).decode()
    with Session.begin() as db:
        row=db.get(Credential,data.provider)
        if row: row.encrypted_key=encrypted;row.updated_at=datetime.now(timezone.utc)
        else: db.add(Credential(provider=data.provider,encrypted_key=encrypted))
    return {"provider":data.provider,"saved":True,"masked":"••••"+data.api_key[-4:]}


@app.get("/api/settings/credentials")
def list_credentials():
    with Session() as db:
        return [{"provider":c.provider,"configured":True,"updated_at":c.updated_at.isoformat()} for c in db.scalars(select(Credential)).all()]


@app.get("/api/projects/{project_id}/costs")
def costs(project_id: str):
    with Session() as db:
        if not db.get(Project,project_id): raise HTTPException(404,"Project not found")
        rows=db.scalars(select(Ledger).where(Ledger.project_id==project_id)).all()
        breakdown={"benchmark":0.0,"evaluation":0.0,"translation":0.0,"secondary_translation":0.0,"review":0.0,"other":0.0}
        entries=[]
        for item in rows:
            batch=db.get(Batch,item.batch_id); run=db.get(Run,batch.run_id) if batch else None
            category="secondary_translation" if run and run.kind == "derived" else run.kind if run and run.kind in breakdown else "other"
            amount=float(item.amount_usd);breakdown[category]+=amount
            entries.append({"batch_id":item.batch_id,"category":category,"model":run.model if run else "unknown","amount_usd":amount,"input_tokens":item.input_tokens,"output_tokens":item.output_tokens})
        return {"project_id":project_id,"incurred_usd":sum(breakdown.values()),"by_category":breakdown,"entries":entries}


@app.get("/api/portfolio/costs")
def portfolio_costs():
    with Session() as db:
        rows=db.scalars(select(Ledger)).all()
        return {"incurred_usd":sum(float(x.amount_usd) for x in rows),"by_project":{p.id:sum(float(x.amount_usd) for x in rows if x.project_id==p.id) for p in db.scalars(select(Project)).all()}}


@app.get("/api/cost-explorer")
def cost_explorer():
    """Portfolio ledger detail for interactive cost breakdowns."""
    with Session() as db:
        projects = {p.id: p for p in db.scalars(select(Project)).all()}
        batches = {b.id: b for b in db.scalars(select(Batch)).all()}
        runs = {r.id: r for r in db.scalars(select(Run)).all()}
        translations = {t.id: t for t in db.scalars(select(Translation)).all()}
        entries = []
        for item in db.scalars(select(Ledger).order_by(Ledger.created_at.desc(), Ledger.id.desc())).all():
            batch = batches.get(item.batch_id)
            run = runs.get(batch.run_id) if batch else None
            translation = translations.get(run.prompt.removeprefix("Derived translation ")) if run and run.prompt.startswith("Derived translation ") else None
            kind = run.kind if run else "other"
            category = "secondary_translation" if kind == "derived" else kind if kind in {"benchmark", "evaluation", "translation", "review"} else "other"
            entries.append({
                "id": item.id, "project_id": item.project_id,
                "project_title": projects[item.project_id].title if item.project_id in projects else "Unknown project",
                "batch_id": item.batch_id, "run_id": run.id if run else None,
                "translation_id": translation.id if translation else None,
                "category": category, "language": translation.language if translation else (run.target_language if run else ""),
                "model": run.model if run else "unknown", "effort": run.effort if run else "",
                "status": translation.status if translation else (run.status if run else ""),
                "start_page": translation.start_page if translation else None,
                "end_page": translation.end_page if translation else None,
                "pages": batch.page_ids if batch else [],
                "amount_usd": float(item.amount_usd), "input_tokens": item.input_tokens,
                "output_tokens": item.output_tokens, "recorded_at": item.created_at.isoformat(),
            })
        return {"total_usd": sum(e["amount_usd"] for e in entries),
                "projects": [{"id": p.id, "title": p.title} for p in projects.values()], "entries": entries}


@app.post("/api/projects/{project_id}/findings")
def add_finding(project_id: str, data: dict):
    with Session.begin() as db:
        if not db.get(Project,project_id): raise HTTPException(404,"Project not found")
        f=Finding(project_id=project_id,batch_id=data["batch_id"],page_id=data["page_id"],issue=data["issue"],original=data.get("original",""),suggestion=data.get("suggestion",""));db.add(f);db.flush();return {"id":f.id}


@app.get("/api/projects/{project_id}/findings")
def findings(project_id: str):
    with Session() as db:
        return [{"id":f.id,"batch_id":f.batch_id,"page_id":f.page_id,"issue":f.issue,"original":f.original,"suggestion":f.suggestion,"decision":f.decision,"amendment":f.amendment,"detail":f.detail} for f in db.scalars(select(Finding).where(Finding.project_id==project_id)).all()]


@app.patch("/api/findings/{finding_id}")
def decide_finding(finding_id: str, data: dict):
    with Session.begin() as db:
        f=db.get(Finding,finding_id)
        if not f: raise HTTPException(404,"Finding not found")
        if data.get("decision") not in {"accepted","rejected","amended","open"}: raise HTTPException(400,"Invalid decision")
        f.decision=data["decision"];f.amendment=data.get("amendment",f.amendment);return {"id":f.id,"decision":f.decision}


def _poll_submitted_translations_loop() -> None:
    """Background daemon that polls submitted secondary translation batches every 60s."""
    import time
    time.sleep(5)
    while True:
        try:
            with Session() as db:
                pending = [
                    (t.project_id, t.id)
                    for t in db.scalars(select(Translation).where(Translation.status == "submitted", Translation.provider_batch_id != "")).all()
                ]
            for project_id, translation_id in pending:
                try:
                    download_translation_layer(project_id, translation_id)
                except Exception as exc:
                    LLM_LOGGER.warning("auto_poll_failed translation_id=%s error=%s", translation_id, exc)
        except Exception as exc:
            LLM_LOGGER.warning("auto_poll_loop_error error=%s", exc)
        time.sleep(60)


threading.Thread(target=_poll_submitted_translations_loop, name="translation-batch-poller", daemon=True).start()
