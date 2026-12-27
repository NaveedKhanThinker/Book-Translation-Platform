"""Self-contained LLM Batch Gateway (ADR 0014).

- No provider SDKs and no CLI subprocesses — pure Python stdlib HTTPS.
- Saves every compiled request and raw provider response/error to block storage
  (`LLM_ARCHIVE_DIR`) with SHA-256 hash and byte length.
- Emits structured logs to stdout and `DATA_DIR/studio.log`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from prompt_files import read_prompt

BATCH_DISCOUNT = 0.5


def setup_logger(data_dir: Path) -> logging.Logger:
    logger = logging.getLogger("studio.llm")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(data_dir / "studio.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except OSError:
        pass
    return logger


class ArtifactStore:
    """Immutable block-storage writer for LLM requests, responses, and errors."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, rel_path: str, payload: bytes) -> dict[str, Any]:
        target = (self.root / rel_path).resolve()
        if self.root.resolve() not in target.parents:
            raise ValueError("Invalid archive path")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        return {
            "path": rel_path.replace("\\", "/"),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "bytes": len(payload),
        }

    def save_json(self, rel_path: str, obj: Any) -> dict[str, Any]:
        return self.save_bytes(rel_path, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))

    def save_text(self, rel_path: str, text: str) -> dict[str, Any]:
        return self.save_bytes(rel_path, text.encode("utf-8"))


def _http_json(method: str, url: str, headers: dict[str, str], body: dict[str, Any] | None = None, timeout: int = 60) -> Any:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req_headers = {"Accept": "application/json", **headers}
    if data is not None:
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def _http_text(url: str, headers: dict[str, str], timeout: int = 120) -> str:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def _http_multipart_upload(url: str, headers: dict[str, str], fields: dict[str, str], file_field: str, filename: str, content: bytes, content_type: str = "application/jsonl", timeout: int = 120) -> dict[str, Any]:
    boundary = f"----studio-{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8") + content + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    req = urllib.request.Request(
        url,
        data=body,
        headers={**headers, "Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def translation_system_prompt(source_label: str, target_label: str, style: str = "balanced", custom_prompt: str = "",
                              *, source_layer: str = "", target_language: str = "",
                              language_instructions_enabled: list[str] | None = None,
                              language_instruction_overrides: dict[str, str] | None = None) -> str:
    if style == "custom":
        direction = custom_prompt.strip()
    else:
        preset = style if style in {"faithful", "natural", "balanced"} else "balanced"
        direction = read_prompt(f"styles/{preset}")
    intro = read_prompt("translation").format(
        source_label=source_label, target_label=target_label, direction=direction,
    )
    # Language-specific Markdown guidance is retained for later reactivation.
    from language_guidance import language_guidance
    guidance = language_guidance(source_layer, target_language, language_instructions_enabled, language_instruction_overrides)
    return intro + "\n\n" + guidance + read_prompt("output-contract")


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


def _estimate_batch_cost(input_tokens: int, output_tokens: int, std_in: float | None, std_out: float | None) -> float:
    in_rate = float(std_in) * BATCH_DISCOUNT if std_in is not None else 0.0
    out_rate = float(std_out) * BATCH_DISCOUNT if std_out is not None else 0.0
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def submit_translation_batch(
    *,
    store: ArtifactStore,
    logger: logging.Logger,
    archive_prefix: str,
    provider: str,
    model: str,
    effort: str,
    api_key: str,
    system_prompt: str,
    requests: list[dict[str, Any]],
    max_output_tokens: int = 25000,
) -> dict[str, Any]:
    """Compile request payload, archive it to block storage, and submit to the native batch API."""
    if not api_key:
        raise RuntimeError(f"Missing API key for provider '{provider}'. Save it in Settings or config.md.")

    stamp = _ts()
    if provider == "openai":
        lines = [
            {
                "custom_id": item["custom_id"],
                "method": "POST",
                "url": "/v1/chat/completions",
                "body": {
                    "model": model,
                    "reasoning_effort": effort,
                    "max_completion_tokens": max_output_tokens,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": item["user_prompt"]},
                    ],
                },
            }
            for item in requests
        ]
        jsonl = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in lines)
        req_art = store.save_text(f"{archive_prefix}/request.{stamp}.jsonl", jsonl)
        logger.info("submit_batch provider=openai model=%s effort=%s requests=%d archive=%s sha256=%s", model, effort, len(requests), req_art["path"], req_art["sha256"][:12])
        auth = {"Authorization": f"Bearer {api_key}"}
        try:
            uploaded = _http_multipart_upload(
                "https://api.openai.com/v1/files", auth, {"purpose": "batch"}, "file", "batch_input.jsonl", jsonl.encode("utf-8")
            )
            job = _http_json(
                "POST",
                "https://api.openai.com/v1/batches",
                auth,
                {"input_file_id": uploaded["id"], "endpoint": "/v1/chat/completions", "completion_window": "24h"},
            )
        except Exception as exc:
            err_art = store.save_json(f"{archive_prefix}/submit_error.{stamp}.json", {"provider": provider, "error": str(exc)})
            logger.error("submit_batch_failed provider=openai error=%s archive=%s", exc, err_art["path"])
            raise
        sub_art = store.save_json(f"{archive_prefix}/submit_response.{stamp}.json", job)
        logger.info("submit_batch_ok provider=openai batch_id=%s status=%s", job.get("id"), job.get("status"))
        return {"provider_batch_id": job["id"], "status": "submitted", "request_artifact": req_art, "submit_artifact": sub_art}

    if provider == "anthropic":
        payload = {
            "requests": [
                {
                    "custom_id": item["custom_id"],
                    "params": {
                        "model": model,
                        "max_tokens": max_output_tokens,
                        "system": system_prompt,
                        "output_config": {"effort": effort},
                        "messages": [{"role": "user", "content": item["user_prompt"]}],
                    },
                }
                for item in requests
            ]
        }
        req_art = store.save_json(f"{archive_prefix}/request.{stamp}.json", payload)
        logger.info("submit_batch provider=anthropic model=%s effort=%s requests=%d archive=%s sha256=%s", model, effort, len(requests), req_art["path"], req_art["sha256"][:12])
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        try:
            job = _http_json("POST", "https://api.anthropic.com/v1/messages/batches", headers, payload)
        except Exception as exc:
            err_art = store.save_json(f"{archive_prefix}/submit_error.{stamp}.json", {"provider": provider, "error": str(exc)})
            logger.error("submit_batch_failed provider=anthropic error=%s archive=%s", exc, err_art["path"])
            raise
        sub_art = store.save_json(f"{archive_prefix}/submit_response.{stamp}.json", job)
        logger.info("submit_batch_ok provider=anthropic batch_id=%s status=%s", job.get("id"), job.get("processing_status"))
        return {"provider_batch_id": job["id"], "status": "submitted", "request_artifact": req_art, "submit_artifact": sub_art}

    if provider == "google":
        payload = {
            "batch": {
                "display_name": archive_prefix.replace("/", "-")[:80],
                "input_config": {
                    "requests": {
                        "requests": [
                            {
                                "request": {
                                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                                    "contents": [{"role": "user", "parts": [{"text": item["user_prompt"]}]}],
                                    "generationConfig": {
                                        "maxOutputTokens": max_output_tokens,
                                        "thinkingConfig": {"thinkingLevel": effort.upper()},
                                    },
                                },
                                "metadata": {"key": item["custom_id"]},
                            }
                            for item in requests
                        ]
                    }
                },
            }
        }
        req_art = store.save_json(f"{archive_prefix}/request.{stamp}.json", payload)
        logger.info("submit_batch provider=google model=%s effort=%s requests=%d archive=%s sha256=%s", model, effort, len(requests), req_art["path"], req_art["sha256"][:12])
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchGenerateContent?key={api_key}"
        try:
            job = _http_json("POST", url, {}, payload)
        except Exception as exc:
            err_art = store.save_json(f"{archive_prefix}/submit_error.{stamp}.json", {"provider": provider, "error": str(exc)})
            logger.error("submit_batch_failed provider=google error=%s archive=%s", exc, err_art["path"])
            raise
        sub_art = store.save_json(f"{archive_prefix}/submit_response.{stamp}.json", job)
        batch_name = job.get("name", "")
        logger.info("submit_batch_ok provider=google batch_id=%s", batch_name)
        return {"provider_batch_id": batch_name, "status": "submitted", "request_artifact": req_art, "submit_artifact": sub_art}

    raise ValueError(f"Unsupported provider: {provider}")


def check_and_download_batch(
    *,
    store: ArtifactStore,
    logger: logging.Logger,
    archive_prefix: str,
    provider: str,
    provider_batch_id: str,
    api_key: str,
    expected_requests: list[dict[str, Any]],
    std_in_price: float | None,
    std_out_price: float | None,
) -> dict[str, Any]:
    """Poll provider batch status; when complete, archive raw results to block storage and parse blocks."""
    if not api_key:
        raise RuntimeError(f"Missing API key for provider '{provider}'. Save it in Settings or config.md.")
    stamp = _ts()

    raw_results: dict[str, tuple[str, int, int, str]] = {}  # custom_id -> (text, in_tok, out_tok, error)
    if provider == "openai":
        auth = {"Authorization": f"Bearer {api_key}"}
        job = _http_json("GET", f"https://api.openai.com/v1/batches/{provider_batch_id}", auth)
        state = job.get("status", "unknown")
        if state != "completed":
            logger.info("poll_batch provider=openai batch_id=%s state=%s", provider_batch_id, state)
            return {"state": state, "imported": False}
        out_id = job.get("output_file_id")
        if not out_id:
            err_art = store.save_json(f"{archive_prefix}/response_error.{stamp}.json", job)
            logger.error("batch_no_output provider=openai batch_id=%s archive=%s", provider_batch_id, err_art["path"])
            return {"state": state, "imported": False, "error": "Batch completed without an output file."}
        raw_text = _http_text(f"https://api.openai.com/v1/files/{out_id}/content", auth)
        resp_art = store.save_text(f"{archive_prefix}/response.{stamp}.jsonl", raw_text)
        for line in raw_text.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            cid = row.get("custom_id", "")
            body = (row.get("response") or {}).get("body") or {}
            choices = body.get("choices") or []
            text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
            usage = body.get("usage") or {}
            err = str(row.get("error") or "")
            raw_results[cid] = (text, int(usage.get("prompt_tokens", 0) or 0), int(usage.get("completion_tokens", 0) or 0), err)

    elif provider == "anthropic":
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        job = _http_json("GET", f"https://api.anthropic.com/v1/messages/batches/{provider_batch_id}", headers)
        state = job.get("processing_status", "unknown")
        if state != "ended":
            logger.info("poll_batch provider=anthropic batch_id=%s state=%s", provider_batch_id, state)
            return {"state": state, "imported": False}
        raw_text = _http_text(f"https://api.anthropic.com/v1/messages/batches/{provider_batch_id}/results", headers)
        resp_art = store.save_text(f"{archive_prefix}/response.{stamp}.jsonl", raw_text)
        for line in raw_text.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            cid = row.get("custom_id", "")
            result = row.get("result") or {}
            if result.get("type") != "succeeded":
                raw_results[cid] = ("", 0, 0, str(result.get("error") or result.get("type") or "failed"))
                continue
            msg = result.get("message") or {}
            text = "\n".join(p.get("text", "") for p in msg.get("content", []) if isinstance(p, dict) and p.get("type") == "text")
            usage = msg.get("usage") or {}
            raw_results[cid] = (text, int(usage.get("input_tokens", 0) or 0), int(usage.get("output_tokens", 0) or 0), "")

    elif provider == "google":
        job = _http_json("GET", f"https://generativelanguage.googleapis.com/v1beta/{provider_batch_id}?key={api_key}", {})
        meta = job.get("metadata") or {}
        state = meta.get("state") or ("JOB_STATE_SUCCEEDED" if job.get("done") else "running")
        if not job.get("done") and state != "JOB_STATE_SUCCEEDED":
            logger.info("poll_batch provider=google batch_id=%s state=%s", provider_batch_id, state)
            return {"state": state, "imported": False}
        resp_art = store.save_json(f"{archive_prefix}/response.{stamp}.json", job)
        response_obj = job.get("response") or {}
        inlined = ((response_obj.get("inlinedResponses") or {}).get("inlinedResponses")) or []
        for row in inlined:
            cid = (row.get("metadata") or {}).get("key", "")
            r = row.get("response") or {}
            parts = (((r.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
            text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p)
            usage = r.get("usageMetadata") or {}
            in_tok = int(usage.get("promptTokenCount", 0) or 0)
            out_tok = int(usage.get("candidatesTokenCount", 0) or 0) + int(usage.get("thoughtsTokenCount", 0) or 0)
            err = str(row.get("error") or "")
            raw_results[cid] = (text, in_tok, out_tok, err)
    else:
        raise ValueError(f"Unsupported provider: {provider}")

    # Validate & parse each expected request
    parsed_pages: dict[str, dict[str, str]] = {}  # page_id -> {block_id: translation}
    parsed_names: dict[str, list[dict[str, str]]] = {}
    total_in = 0
    total_out = 0
    errors: list[str] = []
    for req in expected_requests:
        cid = req["custom_id"]
        entry = raw_results.get(cid)
        if not entry:
            errors.append(f"{cid}: missing result")
            continue
        text, in_tok, out_tok, err = entry
        total_in += in_tok
        total_out += out_tok
        if err:
            errors.append(f"{cid}: {err}")
            continue
        try:
            value = _extract_json(text)
            by_num = {int(pg["pdf_page_number"]): pg for pg in value.get("pages", [])}
            for num in req["expected_pages"]:
                if int(num) not in by_num:
                    raise ValueError(f"Missing PDF page {num}")
                blocks = {b["block_id"]: b.get("translation") for b in by_num[int(num)].get("content_blocks", [])}
                page_out: dict[str, str] = {}
                for bid in req["expected_blocks"][str(num)]:
                    val = blocks.get(bid)
                    if not isinstance(val, str) or not val.strip():
                        raise ValueError(f"PDF {num}: block {bid} missing translation")
                    page_out[bid] = val
                names = by_num[int(num)].get("proper_names", [])
                if not isinstance(names, list):
                    raise ValueError(f"PDF {num}: proper_names must be an array")
                page_names = []
                for name in names:
                    if not isinstance(name, dict) or not isinstance(name.get("source"), str) or not name["source"].strip() or not isinstance(name.get("target"), str) or not name["target"].strip():
                        raise ValueError(f"PDF {num}: proper_names entries need source and target text")
                    pair = {"source": name["source"].strip(), "target": name["target"].strip()}
                    if pair not in page_names:
                        page_names.append(pair)
                parsed_pages[f"p{int(num):05d}"] = page_out
                parsed_names[f"p{int(num):05d}"] = page_names
        except Exception as exc:
            errors.append(f"{cid}: {exc}")

    cost_usd = _estimate_batch_cost(total_in, total_out, std_in_price, std_out_price)
    status = "partial" if errors and parsed_pages else ("failed" if errors else "validated")
    logger.info(
        "download_batch_done provider=%s batch_id=%s status=%s pages=%d errors=%d cost=%.6f archive=%s",
        provider, provider_batch_id, status, len(parsed_pages), len(errors), cost_usd, resp_art["path"],
    )
    return {
        "state": state,
        "imported": bool(parsed_pages),
        "status": status,
        "pages": parsed_pages,
        "proper_names": parsed_names,
        "input_tokens": total_in,
        "output_tokens": total_out,
        "cost_usd": cost_usd,
        "errors": errors,
        "response_artifact": resp_art,
    }
