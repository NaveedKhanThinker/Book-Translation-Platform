"""Import the existing 30-page Âşıkpaşazâde pilot into a local Studio database."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PILOT = REPO / "asikpasazade-benchmark" / "digitization-run-pilot"
SOURCE_PDF = REPO / "Asikpasazade_Tevarih-i_Al-i_Osman_IA.pdf"
sys.path.insert(0, str(HERE / "app"))
from main import Batch, BenchmarkSnapshot, Finding, Ledger, Page, Project, Run, Session  # noqa: E402


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Replace this seed project and its records")
    args = parser.parse_args()
    cost = read_json(PILOT / "reports" / "cost_report.json")
    benchmark_root = REPO / "asikpasazade-benchmark" / "runs" / "ur" / "20261221-01"
    tables = read_json(benchmark_root / "tables.json")
    title = "Âşıkpaşazâde Tarihi — 30-page pilot"
    with Session.begin() as db:
        project = db.scalar(select(Project).where(Project.title == title))
        if project and not args.force:
            print(f"Pilot already imported as {project.id}; use --force to replace it.")
            return
        if project:
            db.delete(project); db.flush()
        project = Project(title=title, source_language="ota-Arab")
        db.add(project); db.flush()
        project_id = project.id
        source_dir = HERE / "data" / "books" / project_id / "source"
        source_dir.mkdir(parents=True, exist_ok=True)
        source_target = source_dir / SOURCE_PDF.name
        shutil.copy2(SOURCE_PDF, source_target)
        project.source_filename = SOURCE_PDF.name
        project.source_path = str(source_target)

        pages = {}
        for n in range(1, 31):
            page_id = f"p{n:05d}"
            digitization_batch = f"batch-{(n - 1) // 10 + 1:04d}"
            payload = read_json(PILOT / "batches" / digitization_batch / "validated" / f"page_{n:05d}.json")
            image_source = PILOT / "inputs" / f"p{n:05d}.png"
            image_dir = HERE / "data" / "books" / project_id / "pages"
            image_dir.mkdir(parents=True, exist_ok=True)
            image_target = image_dir / image_source.name
            shutil.copy2(image_source, image_target)
            page = Page(id=page_id, project_id=project_id, pdf_page_number=n,
                        page_type=payload.get("page_type", "unknown"), page_quality=payload.get("page_quality", ""),
                        image_path=str(image_target), content=payload)
            db.add(page); pages[n] = page

        cost_by_name = {b["local_batch_id"]: b for b in cost.get("batches", [])}
        all_batches = []
        for stage in ("batches", "reviews"):
            folder = "batches" if stage == "batches" else "reviews"
            names = [f"batch-{i:04d}" for i in range(1, 4)] if stage == "batches" else [f"review-{i:04d}" for i in range(1, 4)]
            kind = "translation" if stage == "batches" else "review"
            model = "claude-opus-5-6" if stage == "batches" else "gemini-4-carbon"
            for name in names:
                manifest_path = PILOT / folder / name / "manifest.json"
                manifest = read_json(manifest_path) if manifest_path.exists() else {}
                ns = list(range((int(name[-4:]) - 1) * 10 + 1, int(name[-4:]) * 10 + 1))
                run = Run(project_id=project_id, kind=kind, target_language="tr-Latn", model=model, effort="high" if kind == "translation" else "medium",
                          prompt="Imported historical pilot run; prompt source and run manifest retained in original repository.", pages=[f"p{x:05d}" for x in ns], status="validated",
                          occurred_at=datetime.fromisoformat(manifest["created_at"]), occurred_precision="timestamp",
                          workflow_order=(100 if kind == "translation" else 200) + int(name[-4:]))
                db.add(run); db.flush()
                batch = Batch(run_id=run.id, page_ids=[f"p{x:05d}" for x in ns], status="validated")
                db.add(batch); db.flush()
                all_batches.append((name, batch, run, ns))
                summary = cost_by_name.get(name)
                if summary:
                    amount = float(summary.get("successful_cost_usd", 0)) + float(summary.get("failed_or_incomplete_cost_usd", 0))
                    batch.estimate_usd = amount; batch.incurred_usd = amount
                    db.add(Ledger(project_id=project_id, batch_id=batch.id, amount_usd=amount,
                                  input_tokens=int(summary.get("input_tokens", 0)),
                                  output_tokens=int(summary.get("output_tokens_including_thinking", 0))))
                if kind == "review":
                    review_root = PILOT / "reviews" / name / "validated"
                    for n in ns:
                        review_file = review_root / f"page_{n:05d}.json"
                        if not review_file.exists(): continue
                        review = read_json(review_file)
                        for item in review.get("findings", []):
                            db.add(Finding(project_id=project_id, batch_id=batch.id, page_id=f"p{n:05d}",
                                           issue=item.get("explanation") or item.get("issue_type") or "Review finding",
                                           original=item.get("candidate_wording", ""),
                                           suggestion=item.get("proposed_correction", ""), detail=item))

        summary_rows = {r[0]: r for r in tables["Summary"][1:]}
        summary_rows.update({r[0]: r for r in tables["External Summary"][1:]})
        three_rows = {r[0]: r for r in tables["Three-Judge Summary"][1:]}
        page_pdfs = {"A":43,"B":119,"C":188,"D":213,"E":257}
        page_scores = tables["Page Scores"]
        ext_scores = tables["External Page Scores"]
        api_configs = [
            ("Carbon", "gemini-4-carbon", "high"), ("Neon", "gemini-4-neon", "high"),
            ("Astra", "gpt-6.3-astra", "high"), ("Sol", "gpt-6.2-sol", "high"),
            ("Carbon medium", "gemini-4-carbon", "medium"),
            ("Claude Opus 5.6 API", "claude-opus-5-6", "high"),
            ("Claude Fable 5.2", "claude-fable-5-2", "high"),
        ]
        benchmark_dates = {r[0]: r[6] for r in tables["Configurations"][1:]}
        for config_index, (label, model, effort) in enumerate(api_configs):
            base = summary_rows.get(label)
            three = three_rows.get(label)
            if not base or not three: continue
            if label in {"Claude Opus 5.6 API", "Claude Fable 5.2"}:
                rows = [r for r in ext_scores[1:] if r[0] == label]
            else:
                rows = [r for r in page_scores[1:] if r[0] == label]
            per_page = [{"judge":r[1],"pdf_page":r[2],"score":r[8],"status":r[12],"major":r[13],"critical":r[14],"notes":r[11]} for r in rows]
            scores = {"Neon":three[1],"Astra":three[2],"Claude Opus 5.6":three[3]}
            translation_cost=float(three[8] or 0)
            judge_costs={"Neon + Astra":float(three[9] or 0),"Claude Opus 5.6":float(three[10] or 0)}
            evaluation_cost=sum(judge_costs.values())
            db.add(BenchmarkSnapshot(project_id=project_id,model=label,api_model=model,effort=effort,
                pages=[{"label":k,"pdf_page":v} for k,v in page_pdfs.items()],mean_score=float(three[4]),
                judge_scores=scores,prose_accuracy=float(three[6]),poetry_accuracy=float(three[7]),
                translation_cost_usd=translation_cost,evaluation_cost_usd=evaluation_cost,
                total_cost_usd=translation_cost+evaluation_cost,
                details={"source":"historical API-key benchmark","page_scores":per_page,"judge_costs_usd":judge_costs,"full_book_translation_estimate_usd":three[12],"source_files":["runs/ur/20261221-01/tables.json","runs/ur/20261221-01/Asikpasazade_Benchmark_Consolidated.xlsx"]}))
            source_date = benchmark_dates.get(model) if label in {"Carbon", "Neon", "Astra", "Sol"} else None
            candidate_run=Run(project_id=project_id,kind="benchmark",model=model,effort=effort,target_language="ur",prompt="Imported historical API-key benchmark; source records preserved in repository.",pages=[f"p{pdf:05d}" for pdf in page_pdfs.values()],status="validated",
                              occurred_at=datetime.fromisoformat(source_date).replace(tzinfo=timezone.utc) if source_date else None,
                              occurred_precision="date" if source_date else "unknown", workflow_order=config_index * 2 + 1)
            db.add(candidate_run);db.flush()
            candidate_batch=Batch(run_id=candidate_run.id,page_ids=candidate_run.pages,status="validated",estimate_usd=translation_cost,incurred_usd=translation_cost)
            db.add(candidate_batch);db.flush()
            db.add(Ledger(project_id=project_id,batch_id=candidate_batch.id,amount_usd=translation_cost))
            eval_run=Run(project_id=project_id,kind="evaluation",model="multi-judge",target_language="ur",prompt="Imported historical benchmark evaluation costs.",pages=candidate_run.pages,status="validated",workflow_order=config_index * 2 + 2)
            db.add(eval_run);db.flush()
            eval_batch=Batch(run_id=eval_run.id,page_ids=candidate_run.pages,status="validated",estimate_usd=evaluation_cost,incurred_usd=evaluation_cost)
            db.add(eval_batch);db.flush()
            db.add(Ledger(project_id=project_id,batch_id=eval_batch.id,amount_usd=evaluation_cost))
        print(f"Imported project {project_id}: {len(pages)} pages, 6 validated batches, {len(cost_by_name)} cost records.")
    print("Source PDF and page scans copied under book-translation-platform/data/books/; validated JSON and review metadata stored in PostgreSQL.")


if __name__ == "__main__": main()
