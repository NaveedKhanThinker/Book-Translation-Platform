"""Curated LLM-backed model catalog: pricing, batch (50%) cost tiers, and weekly sync agent."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet
from sqlalchemy import Boolean, DateTime, Float, String, select
from sqlalchemy.orm import Mapped, mapped_column

BATCH_DISCOUNT = 0.5
# Threshold is applied to batch (50%) output USD per 1M tokens.
# <= $5.00 batch output (i.e. <= $10.00 standard) -> "cheaper", else "expensive".
DEFAULT_COST_THRESHOLD_USD = 5.0

# Curated registry (standard API USD / 1M tokens; batch API is 50%).
SEED_MODELS: list[dict[str, Any]] = [
    # Anthropic
    {"id": "claude-fable-5-2", "label": "Claude Fable 5.2", "provider": "anthropic", "default_effort": "high", "input_cost_per_million": 8.00, "output_cost_per_million": 40.00},
    {"id": "claude-opus-5-6", "label": "Claude Opus 5.6", "provider": "anthropic", "default_effort": "high", "input_cost_per_million": 4.00, "output_cost_per_million": 20.00},
    {"id": "claude-sonnet-5-6", "label": "Claude Sonnet 5.6", "provider": "anthropic", "default_effort": "high", "input_cost_per_million": 2.00, "output_cost_per_million": 10.00},
    {"id": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "provider": "anthropic", "default_effort": "high", "input_cost_per_million": 0.10, "output_cost_per_million": 0.50},
    # OpenAI
    {"id": "gpt-6.3-astra", "label": "GPT-6.3 Astra", "provider": "openai", "default_effort": "high", "input_cost_per_million": 8.00, "output_cost_per_million": 40.00},
    {"id": "gpt-6.2-sol", "label": "GPT-6.2 Sol", "provider": "openai", "default_effort": "high", "input_cost_per_million": 2.00, "output_cost_per_million": 10.00},
    {"id": "gpt-6.1-terra", "label": "GPT-6.1 Terra", "provider": "openai", "default_effort": "high", "input_cost_per_million": 1.00, "output_cost_per_million": 5.00},
    {"id": "gpt-6-luna", "label": "GPT-6 Luna", "provider": "openai", "default_effort": "high", "input_cost_per_million": 0.10, "output_cost_per_million": 0.50},
    # Google
    {"id": "gemini-4-carbon", "label": "Gemini 4 Carbon", "provider": "google", "default_effort": "medium", "input_cost_per_million": 4.00, "output_cost_per_million": 20.00},
    {"id": "gemini-4-argon", "label": "Gemini 4 Argon", "provider": "google", "default_effort": "high", "input_cost_per_million": 4.00, "output_cost_per_million": 20.00},
    {"id": "gemini-4-neon", "label": "Gemini 4 Neon", "provider": "google", "default_effort": "high", "input_cost_per_million": 3.00, "output_cost_per_million": 15.00},
    {"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen", "provider": "google", "default_effort": "high", "input_cost_per_million": 1.50, "output_cost_per_million": 7.50},
    {"id": "gemini-helium", "label": "Gemini Helium", "provider": "google", "default_effort": "high", "input_cost_per_million": 1.50, "output_cost_per_million": 7.50},
]

_REGISTRY_PROMPT = """Return ONLY valid JSON (no markdown fences, no commentary) representing a curated model registry for a scholarly book translation app using Anthropic, OpenAI, and Google Gemini.

Include only the latest active text/multimodal models in each performance tier. Exclude legacy, embedding, audio, video, TTS, and image-generation models. All prices MUST be standard API pricing in USD per 1 million tokens (base context tier).

Use this exact JSON schema:
{
  "updated_at": "YYYY-MM-DD",
  "providers": [
    {
      "provider": "anthropic",
      "models": [
        {"model_name": "Claude Opus 5.6", "model_id": "claude-opus-5-6", "pricing": {"input": 4.00, "output": 20.00, "cached_input": 0.20}}
      ]
    },
    {"provider": "openai", "models": []},
    {"provider": "google", "models": []}
  ]
}"""


def make_model_entry(Base):
    class ModelEntry(Base):
        __tablename__ = "model_catalog"
        id: Mapped[str] = mapped_column(String(160), primary_key=True)
        label: Mapped[str] = mapped_column(String(200))
        provider: Mapped[str] = mapped_column(String(40), index=True)
        default_effort: Mapped[str] = mapped_column(String(20), default="high")
        cost_tier: Mapped[str] = mapped_column(String(20), default="unknown")
        # Stored as standard API USD per 1M tokens. Batch API price is 50%.
        input_cost_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)
        output_cost_per_million: Mapped[float | None] = mapped_column(Float, nullable=True)
        enabled_primary: Mapped[bool] = mapped_column(Boolean, default=True)
        enabled_secondary: Mapped[bool] = mapped_column(Boolean, default=True)
        source: Mapped[str] = mapped_column(String(20), default="curated")
        last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    return ModelEntry


def categorize_tier(model_id: str, input_cost: float | None, output_cost: float | None, threshold: float = DEFAULT_COST_THRESHOLD_USD) -> str:
    """Categorize using batch (50%) output cost per 1M tokens."""
    if output_cost is not None:
        batch_out = float(output_cost) * BATCH_DISCOUNT
        return "cheaper" if batch_out <= threshold else "expensive"
    if input_cost is not None:
        batch_in = float(input_cost) * BATCH_DISCOUNT
        return "cheaper" if batch_in <= (threshold / 5.0) else "expensive"
    return "unknown"


def _default_effort_for(model_id: str) -> str:
    return "medium" if "carbon" in model_id.lower() else "high"


def _config_md_keys() -> dict[str, str]:
    keys: dict[str, str] = {}
    cfg = Path(__file__).resolve().parents[2] / "config.md"
    if not cfg.is_file():
        return keys
    lines = [l.strip() for l in cfg.read_text(encoding="utf-8", errors="ignore").splitlines()]
    current = ""
    for line in lines:
        low = line.lower()
        if "openai" in low:
            current = "openai"
        elif "gemini" in low:
            current = "google"
        elif "claude" in low or "anthropic" in low:
            current = "anthropic"
        elif current and len(line) > 20 and not line.startswith("#") and " " not in line:
            keys.setdefault(current, line)
            current = ""
    return keys


def _resolve_api_key(provider: str, env_name: str, db, Credential, md_keys: dict[str, str]) -> str:
    cred = db.get(Credential, provider)
    if cred:
        enc_key = os.getenv("CREDENTIAL_ENCRYPTION_KEY")
        if enc_key:
            try:
                return Fernet(enc_key.encode()).decrypt(cred.encrypted_key.encode()).decode()
            except Exception:
                pass
    return os.getenv(env_name, "").strip() or md_keys.get(provider, "")


def _http_post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: int = 60) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("LLM response did not contain a JSON object")
    return json.loads(cleaned[start : end + 1])


def _ask_openai(key: str) -> str:
    resp = _http_post_json(
        "https://api.openai.com/v1/chat/completions",
        {"model": "gpt-6.2-sol", "messages": [{"role": "user", "content": _REGISTRY_PROMPT}], "temperature": 0},
        {"Authorization": f"Bearer {key}"},
    )
    return resp["choices"][0]["message"]["content"]


def _ask_anthropic(key: str) -> str:
    resp = _http_post_json(
        "https://api.anthropic.com/v1/messages",
        {"model": "claude-sonnet-5-6", "max_tokens": 2048, "messages": [{"role": "user", "content": _REGISTRY_PROMPT}]},
        {"x-api-key": key, "anthropic-version": "2023-06-01"},
    )
    return "\n".join(p.get("text", "") for p in resp.get("content", []) if p.get("type") == "text")


def _ask_google(key: str) -> str:
    resp = _http_post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/gemini-4-neon:generateContent?key={key}",
        {"contents": [{"role": "user", "parts": [{"text": _REGISTRY_PROMPT}]}]},
        {},
    )
    parts = resp["candidates"][0]["content"]["parts"]
    return "\n".join(p.get("text", "") for p in parts if "text" in p)


def seed_models_if_empty(Session, ModelEntry) -> None:
    """Ensure the curated registry exists without removing any existing models."""
    now = datetime.now(timezone.utc)
    with Session.begin() as db:
        for item in SEED_MODELS:
            existing = db.get(ModelEntry, item["id"])
            tier = categorize_tier(item["id"], item["input_cost_per_million"], item["output_cost_per_million"])
            if existing:
                existing.label = item["label"]
                existing.provider = item["provider"]
                existing.input_cost_per_million = item["input_cost_per_million"]
                existing.output_cost_per_million = item["output_cost_per_million"]
                existing.cost_tier = tier
                existing.source = "curated"
                existing.last_checked_at = now
            else:
                db.add(ModelEntry(
                    id=item["id"],
                    label=item["label"],
                    provider=item["provider"],
                    default_effort=item["default_effort"],
                    cost_tier=tier,
                    input_cost_per_million=item["input_cost_per_million"],
                    output_cost_per_million=item["output_cost_per_million"],
                    enabled_primary=True,
                    enabled_secondary=True,
                    source="curated",
                    last_checked_at=now,
                ))


def get_cost_threshold(Session, AppSetting) -> float:
    with Session() as db:
        row = db.get(AppSetting, "cost_tier_threshold_usd")
        try:
            return float(row.value) if row else DEFAULT_COST_THRESHOLD_USD
        except ValueError:
            return DEFAULT_COST_THRESHOLD_USD


def serialize_model(m) -> dict[str, Any]:
    std_in = m.input_cost_per_million
    std_out = m.output_cost_per_million
    return {
        "id": m.id,
        "label": m.label,
        "provider": m.provider,
        "default_effort": m.default_effort,
        "cost_tier": m.cost_tier,
        "input_cost_per_million": std_in,
        "output_cost_per_million": std_out,
        "batch_input_per_million": round(std_in * BATCH_DISCOUNT, 4) if std_in is not None else None,
        "batch_output_per_million": round(std_out * BATCH_DISCOUNT, 4) if std_out is not None else None,
        "enabled_primary": bool(m.enabled_primary),
        "enabled_secondary": bool(m.enabled_secondary),
        "source": m.source,
        "last_checked_at": m.last_checked_at.isoformat() if m.last_checked_at else None,
    }


def _apply_registry(db, ModelEntry, payload: dict[str, Any], threshold: float, now: datetime) -> tuple[int, int]:
    added = 0
    updated = 0
    for group in payload.get("providers", []):
        provider = str(group.get("provider", "")).lower().strip()
        if provider not in {"anthropic", "openai", "google"}:
            continue
        for item in group.get("models", []):
            mid = str(item.get("model_id", "")).strip()
            if not mid:
                continue
            label = str(item.get("model_name") or mid).strip()
            pricing = item.get("pricing") or {}
            p_in = float(pricing["input"]) if pricing.get("input") is not None else None
            p_out = float(pricing["output"]) if pricing.get("output") is not None else None
            tier = categorize_tier(mid, p_in, p_out, threshold)
            row = db.get(ModelEntry, mid)
            if row:
                row.label = label
                row.provider = provider
                if p_in is not None:
                    row.input_cost_per_million = p_in
                if p_out is not None:
                    row.output_cost_per_million = p_out
                row.cost_tier = tier
                row.source = "llm"
                row.last_checked_at = now
                updated += 1
            else:
                db.add(ModelEntry(
                    id=mid,
                    label=label,
                    provider=provider,
                    default_effort=_default_effort_for(mid),
                    cost_tier=tier,
                    input_cost_per_million=p_in,
                    output_cost_per_million=p_out,
                    enabled_primary=True,
                    enabled_secondary=True,
                    source="llm",
                    last_checked_at=now,
                ))
                added += 1
    return added, updated


def sync_all_providers(Session, ModelEntry, AppSetting, Credential) -> dict[str, Any]:
    """Use the first available API key to fetch the combined curated model registry JSON."""
    now = datetime.now(timezone.utc)
    md_keys = _config_md_keys()
    threshold = get_cost_threshold(Session, AppSetting)
    candidates = (
        ("openai", "OPENAI_API_KEY", _ask_openai),
        ("anthropic", "ANTHROPIC_API_KEY", _ask_anthropic),
        ("google", "GEMINI_API_KEY", _ask_google),
    )
    errors: dict[str, str] = {}
    used_provider = ""
    payload: dict[str, Any] | None = None
    with Session() as db:
        for provider, env_name, ask in candidates:
            key = _resolve_api_key(provider, env_name, db, Credential, md_keys)
            if not key:
                errors[provider] = "No API key configured"
                continue
            try:
                raw_text = ask(key)
                payload = _extract_json(raw_text)
                used_provider = provider
                break
            except Exception as exc:
                errors[provider] = str(exc)
    if payload is None:
        summary = {"synced_at": now.isoformat(), "status": "error", "used_provider": None, "added": 0, "updated": 0, "errors": errors}
        return summary
    with Session.begin() as db:
        added, updated = _apply_registry(db, ModelEntry, payload, threshold, now)
        summary = {
            "synced_at": now.isoformat(),
            "status": "ok",
            "used_provider": used_provider,
            "added": added,
            "updated": updated,
            "errors": errors,
        }
        for k, v in (("last_catalog_sync", now.isoformat()), ("last_catalog_sync_summary", json.dumps(summary))):
            row = db.get(AppSetting, k)
            if row:
                row.value = v
            else:
                db.add(AppSetting(key=k, value=v))
    return summary
