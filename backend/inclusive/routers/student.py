"""Student dashboard (real stored activity), mastery, assignments, activity log, enrolled courses."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..deps import current_user
from ..services import mastery, recommendations
from .common import can_view

router = APIRouter(prefix="/api/student", tags=["student"])


class Activity(BaseModel):
    kind: str = Field(pattern="^(learn|lab|tutor|audio|compare)$")
    document_id: str | None = Field(default=None, max_length=16)
    detail: dict = {}


def _utc(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


@router.post("/activity")
def log_activity(body: Activity, user=Depends(current_user), db: Session = Depends(get_db)):
    db.add(models.LearningActivity(user_id=user.id, kind=body.kind, document_id=body.document_id, detail=body.detail)); db.commit()
    return {"ok": True}


@router.get("/mastery")
def my_mastery(document_id: str | None = None, user=Depends(current_user), db: Session = Depends(get_db)):
    return mastery_rows_with_state(db, user.id, document_id)


def mastery_rows_with_state(db, uid, document_id=None):
    rows = mastery.mastery_rows(db, uid, document_id)
    return {"concepts": rows, "method": "See docs/adaptive-learning.md: weighted, recency-decayed accuracy with a shrinkage constant; no language model is used."}


@router.get("/dashboard")
def dashboard(document_id: str | None = None, user=Depends(current_user), db: Session = Depends(get_db)):
    aq = select(models.PracticeAttempt).where(models.PracticeAttempt.user_id == user.id).order_by(models.PracticeAttempt.created_at)
    if document_id:
        aq = aq.where(models.PracticeAttempt.document_id == document_id)
    attempts = db.scalars(aq).all()
    answered = [a for a in attempts if not a.skipped]
    correct = sum(bool(a.correct) for a in answered)
    by_day: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for a in answered:
        d = _utc(a.created_at).date().isoformat(); by_day[d][0] += int(bool(a.correct)); by_day[d][1] += 1
    trend = [{"date": d, "accuracy": round(c / n, 3), "answered": n} for d, (c, n) in sorted(by_day.items())]
    rows = mastery.mastery_rows(db, user.id, document_id)
    states = {s: [r for r in rows if r["state"] == s] for s in ("mastered", "learning", "needs_revision")}
    acts = db.scalars(select(models.LearningActivity).where(models.LearningActivity.user_id == user.id)
                      .order_by(models.LearningActivity.created_at.desc()).limit(25)).all()
    last_doc = next((a.document_id for a in acts if a.document_id), None)
    cur_id = document_id or last_doc
    cur = db.get(models.Document, cur_id) if cur_id else None
    if cur and not can_view(db, user, cur):
        cur = None
    week = datetime.now(timezone.utc) - timedelta(days=7)
    return {
        "current_document": {"id": cur.id, "name": cur.name, "domain": cur.domain} if cur else None,
        "totals": {"attempted": len(attempts), "answered": len(answered), "correct": correct, "incorrect": len(answered) - correct,
                   "skipped": len(attempts) - len(answered), "accuracy": round(correct / len(answered), 3) if answered else None},
        "accuracy_trend": trend,
        "concepts": {"mastered": states["mastered"], "learning": states["learning"], "needs_revision": states["needs_revision"],
                     "total_studied": len(rows)},
        "recent_activity": [{"kind": a.kind, "document_id": a.document_id, "detail": a.detail, "at": a.created_at.isoformat()} for a in acts],
        "active_days_last_7": len({_utc(a.created_at).date() for a in db.scalars(select(models.LearningActivity).where(
            models.LearningActivity.user_id == user.id, models.LearningActivity.created_at >= week))}),
        "recommendations": recommendations.generate(db, user.id, document_id),
    }


@router.get("/assignments")
def my_assignments(user=Depends(current_user), db: Session = Depends(get_db)):
    q = (select(models.AssignmentSubmission, models.Assignment).join(models.Assignment, models.Assignment.id == models.AssignmentSubmission.assignment_id)
         .where(models.AssignmentSubmission.student_id == user.id).order_by(models.Assignment.due_date))
    out = []
    for s, a in db.execute(q).all():
        c = db.get(models.Concept, a.concept_id) if a.concept_id else None
        out.append({"id": a.id, "title": a.title, "kind": a.kind, "difficulty": a.difficulty, "note": a.note, "concept_id": a.concept_id,
                    "concept": c.name if c else None, "document_id": c.document_id if c else None, "due_date": a.due_date.isoformat() if a.due_date else None,
                    "target_questions": a.target_questions, "status": s.status, "attempts": s.attempts, "correct": s.correct})
    return out


@router.get("/courses")
def my_courses(user=Depends(current_user), db: Session = Depends(get_db)):
    q = select(models.Course).join(models.Enrollment, models.Enrollment.course_id == models.Course.id).where(models.Enrollment.user_id == user.id)
    return [{"id": c.id, "title": c.title, "description": c.description, "is_demo": c.is_demo} for c in db.scalars(q)]
