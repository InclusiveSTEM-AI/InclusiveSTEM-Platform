"""Accessibility reviewer workflow: queue, approve / edit / regenerate / unresolved, with a full audit trail."""
from __future__ import annotations

from datetime import datetime, timezone

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import pipeline
from .. import models
from ..db import get_db
from ..deps import reviewer_up
from ..providers import vision
from ..providers.base import ProviderUnavailable
from ..services import ingest, scoring

router = APIRouter(prefix="/api/review", tags=["review"])


class Action(BaseModel):
    action: str = Field(pattern="^(approve|edit|regenerate|unresolved)$")
    description: str | None = Field(default=None, max_length=5000)
    source: str | None = Field(default=None, max_length=5000)
    latex: str | None = Field(default=None, max_length=1000)
    table: list[list[str]] | None = None
    note: str = Field(default="", max_length=1000)


def _item(db: Session, i: models.ReviewItem) -> dict:
    e = db.get(models.ContentElement, i.element_id) if i.element_id else None
    doc = db.get(models.Document, i.document_id)
    return {"id": i.id, "document_id": i.document_id, "document_name": doc.name if doc else None, "element_id": i.element_id,
            "page": i.page, "review_type": i.review_type, "reason": i.reason, "status": i.status, "original": i.original,
            "corrected": i.corrected, "reviewer_id": i.reviewer_id, "created_at": i.created_at.isoformat(),
            "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
            "element": {"type": e.type, "source": e.source, "rep": e.rep, "checks": e.checks, "origin": e.origin,
                        "ocr_confidence": e.ocr_confidence, "has_image": bool(e.bbox)} if e else None}


@router.get("/queue")
def queue(status: str = Query("pending", pattern="^(pending|approved|edited|unresolved|all)$"), review_type: str | None = None,
          document_id: str | None = None, limit: int = Query(100, le=500), user=Depends(reviewer_up), db: Session = Depends(get_db)):
    q = select(models.ReviewItem).order_by(models.ReviewItem.created_at, models.ReviewItem.id).limit(limit)
    if status != "all":
        q = q.where(models.ReviewItem.status == status)
    if review_type:
        q = q.where(models.ReviewItem.review_type == review_type)
    if document_id:
        q = q.where(models.ReviewItem.document_id == document_id)
    return [_item(db, i) for i in db.scalars(q)]


@router.get("/stats")
def stats(user=Depends(reviewer_up), db: Session = Depends(get_db)):
    return review_stats(db)


def review_stats(db: Session) -> dict:
    by_status = dict(db.execute(select(models.ReviewItem.status, func.count()).group_by(models.ReviewItem.status)).all())
    by_type = {t: {"total": n} for t, n in db.execute(select(models.ReviewItem.review_type, func.count()).group_by(models.ReviewItem.review_type)).all()}
    for t, s, n in db.execute(select(models.ReviewItem.review_type, models.ReviewItem.status, func.count()).group_by(models.ReviewItem.review_type, models.ReviewItem.status)).all():
        by_type[t][s] = n
    ok, edited = by_status.get("approved", 0), by_status.get("edited", 0)
    resolved = ok + edited
    return {"by_status": by_status, "by_type": by_type, "resolved": resolved,
            "human_correction_rate": round(edited / resolved, 4) if resolved else None,
            "definition": "human correction rate = items a reviewer edited / items a reviewer approved or edited (unresolved and pending excluded).",
            "total_items": sum(by_status.values())}


@router.get("/items/{item_id}")
def get_item(item_id: int, user=Depends(reviewer_up), db: Session = Depends(get_db)):
    i = db.get(models.ReviewItem, item_id)
    if not i:
        raise HTTPException(404, "Review item not found.")
    out = _item(db, i)
    out["history"] = [{"id": a.id, "action": a.action, "reviewer_id": a.reviewer_id, "note": a.note, "created_at": a.created_at.isoformat(),
                       "before": a.before, "after": a.after} for a in db.scalars(select(models.ReviewAction).where(models.ReviewAction.item_id == i.id).order_by(models.ReviewAction.id))]
    return out


def _regenerate(db: Session, doc: models.Document, e: models.ContentElement):
    """Re-run conversion/verification from the stored source (or the vision model for figures)."""
    if e.type == "image" or e.origin == "vision":
        if not e.bbox:
            raise HTTPException(422, "This figure has no stored location to analyse again.")
        pdf = pymupdf.open(doc.stored_path)
        pg = pdf[e.page - 1]
        try:
            fresh = ingest.visual_element(doc.id, e.page, 0, pg.get_pixmap(dpi=150, clip=pymupdf.Rect(e.bbox)).tobytes("png"), e.bbox)
        except ProviderUnavailable as exc:
            raise HTTPException(503, f"The vision model is not available: {exc}")
    else:
        fresh = ingest.make_element(doc.id, e.page, 0, e.type, e.source, features=e.features, classification=e.classification,
                                    origin=e.origin, ocr_conf=e.ocr_confidence, bbox=e.bbox, role=e.role)
    e.type, e.rep, e.checks = fresh["type"], fresh["rep"], fresh["checks"]
    e.confidence, e.status = fresh["confidence"], fresh["status"]
    e.review = "regenerated" if fresh["status"] == "REVIEW" else "not_required"


@router.post("/items/{item_id}/action")
def act(item_id: int, body: Action, user=Depends(reviewer_up), db: Session = Depends(get_db)):
    item = db.get(models.ReviewItem, item_id)
    if not item:
        raise HTTPException(404, "Review item not found.")
    e = db.get(models.ContentElement, item.element_id) if item.element_id else None
    doc = db.get(models.Document, item.document_id)
    if not e or not doc:
        raise HTTPException(409, "The reviewed content no longer exists.")
    before = {"source": e.source, "rep": e.rep, "review": e.review}
    after = None
    if body.action == "approve":
        e.review, item.status = "approved", "approved"
    elif body.action == "unresolved":
        e.review, item.status = "unresolved", "unresolved"
    elif body.action == "edit":
        if not any([body.description, body.source, body.latex, body.table]):
            raise HTTPException(422, "Provide a corrected description, source text, LaTeX or table to save an edit.")
        rep = dict(e.rep or {})
        if body.source is not None:
            e.source = body.source.strip()
            if e.type in ("equation", "table", "graph", "diagram", "text"):
                fresh = pipeline.convert(e.type, e.source); fresh.update({k: v for k, v in rep.items() if k not in fresh})
                rep = {**rep, **fresh}
        if body.table:
            rep["table"] = body.table
        if body.latex:
            rep["latex"] = body.latex
        if body.description:
            rep["short"] = rep["detailed"] = body.description.strip()
        e.rep = rep
        e.review, item.status = "edited", "edited"
        after = {"source": e.source, "rep": rep}
        item.corrected = after
    elif body.action == "regenerate":
        _regenerate(db, doc, e)
        after = {"source": e.source, "rep": e.rep}
    item.reviewer_id = user.id
    if body.action != "regenerate":
        item.resolved_at = datetime.now(timezone.utc)
    db.add(models.ReviewAction(item_id=item.id, reviewer_id=user.id, action=body.action, before=before, after=after, note=body.note))
    db.add(models.LearningActivity(user_id=user.id, kind="review", document_id=doc.id, detail={"item": item.id, "action": body.action}))
    db.commit()
    scoring.build_report(db, db.get(models.Document, doc.id))
    return _item(db, item)
