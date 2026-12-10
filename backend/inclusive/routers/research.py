"""Research dashboard: every number is computed from stored data or imported evaluation results.
Missing evidence is reported as 'Evaluation data not available', never as a placeholder number."""
from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..deps import admin_only, require_roles
from ..services import mastery
from .review import review_stats

router = APIRouter(prefix="/api/research", tags=["research"])
viewer = require_roles("admin", "teacher", "reviewer")
NA = "Evaluation data not available"
GROUPS = ("ocr", "classification", "equations", "tables", "graphs", "diagrams", "rag", "accessibility", "learning")


class EvalRow(BaseModel):
    group: str = Field(pattern="^(ocr|classification|equations|tables|graphs|diagrams|rag|accessibility|learning)$")
    metric: str = Field(max_length=60)
    value: float
    n: int | None = Field(default=None, ge=0)
    dataset: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=1000)


class EvalImport(BaseModel):
    results: list[EvalRow] = Field(min_length=1, max_length=500)


def _evals(db: Session) -> dict:
    out = defaultdict(list)
    for r in db.scalars(select(models.EvaluationResult).order_by(models.EvaluationResult.id)):
        out[r.group].append({"metric": r.metric, "value": r.value, "n": r.n, "dataset": r.dataset, "notes": r.notes, "imported_at": r.created_at.isoformat()})
    return out


@router.get("/metrics")
def metrics(include_demo: bool = Query(False), user=Depends(viewer), db: Session = Depends(get_db)):
    demo_users = {u.id for u in db.scalars(select(models.User).where(models.User.is_demo == True))}  # noqa: E712
    docs = [d for d in db.scalars(select(models.Document)) if include_demo or not d.is_demo]
    done = [d for d in docs if d.status == "processed"]
    ids = {d.id for d in done}
    pages = [p for p in db.scalars(select(models.DocumentPage)) if p.document_id in ids]
    els = [e for e in db.scalars(select(models.ContentElement)) if e.document_id in ids]
    ev = _evals(db)

    processing = {"documents_processed": len(done), "pages_processed": sum(d.pages for d in done),
                  "ocr_pages": sum(p.kind == "scanned" and p.ocr_status == "done" for p in pages),
                  "ocr_pages_failed_or_unavailable": sum(p.kind == "scanned" and p.ocr_status != "done" for p in pages),
                  "average_processing_seconds": round(sum(d.seconds for d in done) / len(done), 2) if done else None,
                  "documents_failed": sum(d.status == "failed" for d in docs)}

    # accessibility conversion
    flagged = [e for e in els if e.status == "REVIEW"]
    rs = review_stats(db)
    accessibility = {"elements": len(els), "converted_without_review": sum(e.status == "PASS" for e in els),
                     "successful_conversion_rate": round(sum(e.status == "PASS" or e.review in ("approved", "edited") for e in els) / len(els), 4) if els else None,
                     "review_required_percentage": round(100 * len(flagged) / len(els), 1) if els else None,
                     "human_correction_rate": rs["human_correction_rate"], "human_correction_definition": rs["definition"],
                     "reviewed_items": rs["resolved"]}

    # RAG (computed proxies only; retrieval accuracy needs a labelled set)
    msgs = [m for m in db.scalars(select(models.TutorMessage).where(models.TutorMessage.role == "tutor"))]
    indexed_docs = {r for (r,) in db.execute(select(models.EmbeddingMetadata.document_id).distinct())}
    textual = [e for e in els if e.type != "image" and e.document_id in indexed_docs]
    indexed_el = {x for (x,) in db.execute(select(models.EmbeddingMetadata.element_id).distinct())}
    rag = {"tutor_answers": len(msgs), "answers_with_cited_source": sum(bool(m.sources) for m in msgs),
           "groundedness_proxy": round(sum(bool(m.sources) for m in msgs) / len(msgs), 4) if msgs else None,
           "groundedness_note": "Share of tutor answers that cited at least one retrieved source. This is a proxy for groundedness, not a factual-accuracy measure.",
           "source_coverage": round(sum(e.id in indexed_el for e in textual) / len(textual), 4) if textual else None,
           "retrieval_accuracy": ev["rag"] and next((r for r in ev["rag"] if "precision" in r["metric"] or "hit" in r["metric"]), None) or NA}

    # learning: pre/post from real attempts, non-demo learners only
    q = select(models.PracticeAttempt).where(models.PracticeAttempt.skipped == False)  # noqa: E712
    per = defaultdict(lambda: {"pretest": [0, 0], "posttest": [0, 0]})
    for a in db.scalars(q):
        if (not include_demo and a.user_id in demo_users) or a.context not in ("pretest", "posttest"):
            continue
        per[a.user_id][a.context][1] += 1; per[a.user_id][a.context][0] += int(bool(a.correct))
    pairs = [(v["pretest"][0] / v["pretest"][1], v["posttest"][0] / v["posttest"][1]) for v in per.values() if v["pretest"][1] and v["posttest"][1]]
    rows = []
    for m in db.scalars(select(models.ConceptMastery)):
        if include_demo or m.user_id not in demo_users:
            rows.append(m)
    learning = {"learners_with_pre_and_post": len(pairs),
                "pre_test_mean_accuracy": round(sum(p for p, _ in pairs) / len(pairs), 4) if pairs else NA,
                "post_test_mean_accuracy": round(sum(p for _, p in pairs) / len(pairs), 4) if pairs else NA,
                "mean_improvement": round(sum(b - a for a, b in pairs) / len(pairs), 4) if pairs else NA,
                "mastery_distribution": {s: sum(m.state == s for m in rows) for s in ("mastered", "learning", "needs_revision")},
                "mean_mastery_score": round(sum(m.mastery_score for m in rows) / len(rows), 1) if rows else NA,
                "note": "Pre/post figures use attempts recorded in the pre-test and post-test contexts only. A handful of learners is not evidence of effectiveness."}

    def imported(group):
        return ev[group] or NA
    return {"demo_data_included": include_demo,
            "excluded_demo": {"documents": sum(d.is_demo for d in db.scalars(select(models.Document))) if not include_demo else 0},
            "document_processing": processing,
            "content_understanding": {g: imported(g) for g in ("classification", "equations", "tables", "graphs", "diagrams")} | {"ocr": imported("ocr")},
            "rag": rag, "accessibility": accessibility, "learning": learning,
            "imported_accessibility_evaluation": imported("accessibility"), "imported_learning_evaluation": imported("learning"),
            "note": "Computed from stored data. Accuracy figures for OCR, classification, equations, tables, graphs, diagrams and retrieval appear only after an evaluation run is imported (docs/evaluation.md)."}


@router.get("/evaluation")
def list_eval(user=Depends(viewer), db: Session = Depends(get_db)):
    return dict(_evals(db))


@router.post("/evaluation/import", status_code=201)
def import_eval(body: EvalImport, user=Depends(admin_only), db: Session = Depends(get_db)):
    for r in body.results:
        db.add(models.EvaluationResult(group=r.group, metric=r.metric, value=r.value, n=r.n, dataset=r.dataset, notes=r.notes, imported_by=user.id))
    db.commit()
    return {"imported": len(body.results)}


@router.delete("/evaluation")
def clear_eval(group: str | None = None, user=Depends(admin_only), db: Session = Depends(get_db)):
    if group and group not in GROUPS:
        raise HTTPException(422, "Unknown evaluation group.")
    q = select(models.EvaluationResult)
    if group:
        q = q.where(models.EvaluationResult.group == group)
    n = 0
    for r in db.scalars(q):
        db.delete(r); n += 1
    db.commit()
    return {"deleted": n}
