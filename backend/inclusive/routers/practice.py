"""Adaptive practice: questions, server-side checking, attempts, mastery, recommendations."""
from __future__ import annotations

import random

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..deps import current_user
from ..services import mastery, questions, recommendations
from .common import get_ready_doc

router = APIRouter(prefix="/api/practice", tags=["practice"])
DIFFS = ("beginner", "intermediate", "advanced")


class Attempt(BaseModel):
    question_id: int
    chosen: int | None = None
    text: str | None = Field(default=None, max_length=500)
    skipped: bool = False
    hints_used: int = Field(default=0, ge=0, le=10)
    context: str = Field(default="practice", pattern="^(practice|pretest|posttest|assignment)$")
    assignment_id: int | None = None


@router.get("/{doc_id}")
def session(doc_id: str, difficulty: str = Query("auto", pattern="^(auto|beginner|intermediate|advanced)$"), concept_id: int | None = None,
            count: int = Query(5, ge=1, le=20), user=Depends(current_user), db: Session = Depends(get_db)):
    doc = get_ready_doc(db, user, doc_id)
    questions.sync(db, doc)
    rows = {r["concept_id"]: r for r in mastery.mastery_rows(db, user.id, doc.id)}
    qs = db.scalars(select(models.Question).where(models.Question.document_id == doc.id)).all()
    if not qs:
        return {"doc_id": doc.id, "questions": [], "note": "This document did not contain enough content to generate practice questions.", "adaptive": None}
    answered = set(db.scalars(select(models.PracticeAttempt.question_ref).where(models.PracticeAttempt.user_id == user.id,
                                                                                models.PracticeAttempt.document_id == doc.id)))
    # Target concept: explicit, else the weakest practised concept, else the first unpractised one.
    target, why = concept_id, "You chose this concept."
    if not target:
        weak = [r for r in rows.values() if r["state"] != "mastered"]
        if weak:
            target = min(weak, key=lambda r: r["mastery_score"])["concept_id"]
            why = "This is your weakest concept so far (lowest mastery score)."
        else:
            unpractised = [q.concept_id for q in qs if q.concept_id not in rows]
            target = unpractised[0] if unpractised else None
            why = "You have not practised this concept yet." if unpractised else "All practised concepts are mastered; mixing concepts for revision."
    level = difficulty if difficulty != "auto" else mastery.difficulty_for(rows.get(target))
    pool = [q for q in qs if (target is None or q.concept_id == target)]
    pool = [q for q in pool if q.difficulty == level] or pool or qs
    fresh = [q for q in pool if str(q.id) not in answered] or pool          # prefer unseen questions
    random.Random(f"{user.id}-{doc.id}-{len(answered)}").shuffle(fresh)
    chosen = fresh[:count]
    if len(chosen) < count:  # top up from other levels/concepts
        extra = [q for q in qs if q not in chosen and str(q.id) not in answered][: count - len(chosen)]
        chosen += extra
    names = {c.id: c.name for c in db.scalars(select(models.Concept).where(models.Concept.document_id == doc.id))}
    return {"doc_id": doc.id, "difficulty": level, "difficulty_mode": "auto" if difficulty == "auto" else "chosen",
            "adaptive": {"concept_id": target, "concept": names.get(target), "reason": why,
                         "rule": "Next difficulty comes from your recent accuracy on the concept: below 50% beginner, below 80% intermediate, otherwise advanced. Skipped questions are not counted as wrong."},
            "questions": [{**questions.public(q), "concept": names.get(q.concept_id)} for q in chosen],
            "mastery": list(rows.values())}


@router.post("/hint/{question_id}")
def hint(question_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    q = db.get(models.Question, question_id)
    if not q:
        raise HTTPException(404, "Question not found.")
    get_ready_doc(db, user, q.document_id)
    return {"hint": q.hint or "No hint is available for this question."}


@router.post("/attempt")
def attempt(body: Attempt, user=Depends(current_user), db: Session = Depends(get_db)):
    q = db.get(models.Question, body.question_id)
    if not q:
        raise HTTPException(404, "Question not found.")
    get_ready_doc(db, user, q.document_id)
    correct = None
    if not body.skipped:
        try:
            correct = questions.grade(q, body.chosen, body.text)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    att = mastery.record_attempt(db, user, concept_id=q.concept_id, document_id=q.document_id, question_ref=str(q.id), difficulty=q.difficulty,
                                 correct=correct, skipped=body.skipped, hints_used=body.hints_used, context=body.context,
                                 assignment_id=body.assignment_id)
    rows = {r["concept_id"]: r for r in mastery.mastery_rows(db, user.id, q.document_id)}
    return {"recorded": {"id": att.id, "correct": correct, "skipped": body.skipped},
            "correct": correct, "correct_answer": q.correct_answer, "explanation": q.explanation, "accessible_explanation": q.accessible_explanation,
            "hint": q.hint, "mastery": rows.get(q.concept_id), "recommendations": recommendations.generate(db, user.id, q.document_id)}
