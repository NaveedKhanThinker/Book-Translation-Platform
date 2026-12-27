"""Load server-owned UTF-8 prompt fragments relative to this module."""
from pathlib import Path

_ROOT = Path(__file__).resolve().parent / "prompts"


def read_prompt(key: str) -> str:
    path = (_ROOT / f"{key}.md").resolve()
    if _ROOT not in path.parents:
        raise ValueError("Invalid prompt path")
    content = path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError(f"Empty prompt file: {path.name}")
    return content
