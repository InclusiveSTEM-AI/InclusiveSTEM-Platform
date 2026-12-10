"""Shared access rules for documents."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models


def enrolled_course_ids(db: Session, user_id: int) -> set[int]:
    return set(db.scalars(select(models.Enrollment.course_id).where(models.Enrollment.user_id == user_id)))


def teaching_course_ids(db: Session, user: models.User) -> set[int]:
    q = select(models.Course.id)
    if user.role != "admin":
        q = q.where(models.Course.teacher_id == user.id)
    return set(db.scalars(q))


def can_view(db: Session, user: models.User, doc: models.Document) -> bool:
    if user.role in ("admin", "reviewer"):
        return True
    if doc.owner_id == user.id or doc.is_demo:
        return True
    if doc.course_id:
        if user.role == "teacher":
            return doc.course_id in teaching_course_ids(db, user)
        return doc.course_id in enrolled_course_ids(db, user.id)
    return False


def get_doc(db: Session, user: models.User, doc_id: str) -> models.Document:
    doc = db.get(models.Document, doc_id)
    if not doc or not can_view(db, user, doc):  # same answer for missing and forbidden: no existence leak
        raise HTTPException(404, "Document not found.")
    return doc


def get_ready_doc(db: Session, user: models.User, doc_id: str) -> models.Document:
    doc = get_doc(db, user, doc_id)
    if doc.status == "failed":
        raise HTTPException(409, doc.error or "This document could not be processed.")
    if doc.status != "processed":
        raise HTTPException(409, f"This document is still being processed (stage: {doc.stage}). Please try again shortly.")
    return doc


def element_dict(e: models.ContentElement) -> dict:
    return {"id": e.id, "page": e.page, "type": e.type, "role": e.role, "origin": e.origin, "source": e.source, "rep": e.rep,
            "checks": e.checks, "confidence": e.confidence, "ocr_confidence": e.ocr_confidence, "status": e.status,
            "review": e.review, "classification": e.classification, "concept_id": e.concept_id, "bbox": e.bbox}


def doc_summary(d: models.Document, n_elements: int | None = None) -> dict:
    return {"id": d.id, "name": d.name, "domain": d.domain, "pages": d.pages, "status": d.status, "stage": d.stage,
            "pdf_type": d.pdf_type, "error": d.error, "is_demo": d.is_demo, "course_id": d.course_id, "owner_id": d.owner_id,
            "created_at": d.created_at.isoformat() if d.created_at else None, "seconds": d.seconds,
            "elements": n_elements if n_elements is not None else len(d.elements)}
