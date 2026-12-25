"""Restore historical ordering and source timestamps for imported pilot runs.

Safe to rerun. This updates only the imported Âşıkpaşazâde project and never
replaces pages, findings, costs, or provider responses.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PILOT = REPO / "asikpasazade-benchmark" / "digitization-run-pilot"
TABLES = REPO / "asikpasazade-benchmark" / "runs" / "ur" / "20261221-01" / "tables.json"
sys.path.insert(0, str(HERE / "app"))
from main import Project, Run, Session  # noqa: E402


def first_page(run: Run) -> int:
    return min(int("".join(ch for ch in page if ch.isdigit())) for page in run.pages)


def main() -> None:
    table = json.loads(TABLES.read_text(encoding="utf-8"))
    benchmark_dates = {row[0]: row[6] for row in table["Configurations"][1:]}
    with Session.begin() as db:
        project = db.scalar(select(Project).where(Project.title == "Âşıkpaşazâde Tarihi — 30-page pilot"))
        if not project:
            raise SystemExit("Imported pilot project not found. Run import_pilot.py first.")
        runs = list(db.scalars(select(Run).where(Run.project_id == project.id)))
        imported = [run for run in runs if run.prompt.startswith("Imported historical ")]
        candidates = sorted((run for run in imported if run.kind == "benchmark"), key=lambda run: (run.created_at, run.id))
        evaluations = sorted((run for run in imported if run.kind == "evaluation"), key=lambda run: (run.created_at, run.id))
        if len(candidates) != 7 or len(evaluations) != 7:
            raise SystemExit(f"Expected 7 benchmark translations and 7 evaluations; found {len(candidates)} and {len(evaluations)}.")
        for index, (candidate, evaluation) in enumerate(zip(candidates, evaluations)):
            candidate.workflow_order = index * 2 + 1
            candidate.effort = "medium" if index == 4 else "high"
            evaluation.workflow_order = index * 2 + 2
            if index < 4:
                source_date = benchmark_dates.get(candidate.model)
                if source_date:
                    candidate.occurred_at = datetime.fromisoformat(source_date).replace(tzinfo=timezone.utc)
                    candidate.occurred_precision = "date"
            # Historical judge evaluations have no reliable source timestamp.
            evaluation.occurred_at = None
            evaluation.occurred_precision = "unknown"
        for kind, folder, prefix, offset in (
            ("translation", "batches", "batch", 100),
            ("review", "reviews", "review", 200),
        ):
            stage_runs = sorted((run for run in imported if run.kind == kind), key=first_page)
            if len(stage_runs) != 3:
                raise SystemExit(f"Expected 3 imported {kind} runs; found {len(stage_runs)}.")
            for index, run in enumerate(stage_runs, start=1):
                manifest = json.loads((PILOT / folder / f"{prefix}-{index:04d}" / "manifest.json").read_text(encoding="utf-8"))
                run.workflow_order = offset + index
                run.effort = "high" if kind == "translation" else "medium"
                run.occurred_at = datetime.fromisoformat(manifest["created_at"])
                run.occurred_precision = "timestamp"
        print(f"Updated historical order and source dates for {len(imported)} imported runs in project {project.id}.")


if __name__ == "__main__":
    main()
