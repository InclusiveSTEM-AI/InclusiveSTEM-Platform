"""Deterministic concept mastery. No language model is involved anywhere in this module.

For one student and one concept, consider the answered (non-skipped) attempts in time order:

  credit      = 1.0 correct, 0.6 correct but a hint was used, 0.0 incorrect
  weight w    = difficulty_weight * 0.85 ** (number of later attempts)      (recent attempts count more)
                difficulty_weight: beginner 1.0, intermediate 1.5, advanced 2.0
  mastery     = 100 * sum(w * credit) / (sum(w) + K),  K = 1.5 (K shrinks scores that rest on little evidence)
  recent_acc  = share of the last 5 answered attempts that were correct
  trend       = last 3 answered vs the 3 before them (needs >= 4 answered): +/-0.20 accuracy => improving/declining
  state       = mastered        if mastery >= 80, answered >= 5 and recent_acc >= 0.8
                needs_revision  if answered >= 3 and (mastery < 40 or recent_acc < 0.5),
                                or >= 4 events with more than half skipped
                learning        otherwise
Skipped questions never count as wrong answers; they are tracked separately.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models

DIFF_W = {"beginner": 1.0, "intermediate": 1.5, "advanced": 2.0}
DIFF_N = {"beginner": 1, "intermediate": 2, "advanced": 3}
DECAY, K = 0.85, 1.5


def score_attempts(attempts: list) -> dict:
    """Pure function over attempt-like objects (correct, skipped, hints_used, difficulty), oldest first."""
    answered = [a for a in attempts if not a.skipped and a.correct is not None]
    n_skip = sum(1 for a in attempts if a.skipped)
    if not answered:
        return {"attempts": len(attempts), "correct": 0, "incorrect": 0, "skipped": n_skip, "recent_accuracy": None,
                "avg_difficulty": None, "mastery_score": 0.0, "state": "needs_revision" if len(attempts) >= 4 and n_skip / len(attempts) > .5 else "learning",
                "trend": "new"}
    num = den = 0.0
    last = len(answered) - 1
    for i, a in enumerate(answered):
        w = DIFF_W.get(a.difficulty, 1.0) * DECAY ** (last - i)
        credit = 0.0 if not a.correct else (0.6 if (a.hints_used or 0) > 0 else 1.0)
        num += w * credit; den += w
    mastery = round(100 * num / (den + K), 1)
    recent = answered[-5:]
    recent_acc = round(sum(bool(a.correct) for a in recent) / len(recent), 3)
    trend = "new"
    if len(answered) >= 4:
        r3 = answered[-3:]; p3 = answered[-6:-3] or answered[:1]
        d = sum(bool(a.correct) for a in r3) / len(r3) - sum(bool(a.correct) for a in p3) / len(p3)
        trend = "improving" if d >= .2 else "declining" if d <= -.2 else "steady"
    state = "learning"
    if mastery >= 80 and len(answered) >= 5 and recent_acc >= .8:
        state = "mastered"
    elif (len(answered) >= 3 and (mastery < 40 or recent_acc < .5)) or (len(attempts) >= 4 and n_skip / len(attempts) > .5):
        state = "needs_revision"
    return {"attempts": len(attempts), "correct": sum(bool(a.correct) for a in answered),
            "incorrect": sum(a.correct is False for a in answered), "skipped": n_skip, "recent_accuracy": recent_acc,
            "avg_difficulty": round(sum(DIFF_N.get(a.difficulty, 1) for a in answered) / len(answered), 2),
            "mastery_score": mastery, "state": state, "trend": trend}


def recompute(db: Session, user_id: int, concept_id: int) -> models.ConceptMastery:
    rows = db.scalars(select(models.PracticeAttempt).where(models.PracticeAttempt.user_id == user_id,
                      models.PracticeAttempt.concept_id == concept_id).order_by(models.PracticeAttempt.created_at, models.PracticeAttempt.id)).all()
    m = db.scalar(select(models.ConceptMastery).where(models.ConceptMastery.user_id == user_id, models.ConceptMastery.concept_id == concept_id))
    if not m:
        m = models.ConceptMastery(user_id=user_id, concept_id=concept_id); db.add(m)
    for k, v in score_attempts(rows).items():
        setattr(m, k, v)
    m.last_attempted = rows[-1].created_at if rows else None
    return m


def record_attempt(db: Session, user: models.User, *, concept_id: int | None, document_id: str | None, question_ref: str,
                   difficulty: str, correct: bool | None, skipped: bool, hints_used: int = 0, context: str = "practice",
                   assignment_id: int | None = None) -> models.PracticeAttempt:
    att = models.PracticeAttempt(user_id=user.id, document_id=document_id, concept_id=concept_id, question_ref=question_ref,
                                 difficulty=difficulty if difficulty in DIFF_W else "beginner", correct=None if skipped else bool(correct),
                                 skipped=skipped, hints_used=max(0, int(hints_used or 0)), context=context, assignment_id=assignment_id)
    db.add(att); db.flush()
    if concept_id:
        recompute(db, user.id, concept_id)
    db.add(models.LearningActivity(user_id=user.id, kind="practice", document_id=document_id,
                                   detail={"concept_id": concept_id, "correct": att.correct, "skipped": skipped, "difficulty": att.difficulty, "context": context}))
    if assignment_id:
        sub = db.scalar(select(models.AssignmentSubmission).where(models.AssignmentSubmission.assignment_id == assignment_id,
                                                                  models.AssignmentSubmission.student_id == user.id))
        a = db.get(models.Assignment, assignment_id)
        if sub and a and not skipped:
            sub.attempts += 1; sub.correct += int(bool(correct))
            sub.status = "completed" if sub.attempts >= a.target_questions else "in_progress"
            if sub.status == "completed" and not sub.completed_at:
                sub.completed_at = datetime.now(timezone.utc)
    db.commit()
    return att


def mastery_rows(db: Session, user_id: int, document_id: str | None = None) -> list[dict]:
    q = select(models.ConceptMastery, models.Concept).join(models.Concept, models.Concept.id == models.ConceptMastery.concept_id).where(models.ConceptMastery.user_id == user_id)
    if document_id:
        q = q.where(models.Concept.document_id == document_id)
    out = []
    for m, c in db.execute(q).all():
        out.append({"concept_id": c.id, "concept": c.name, "document_id": c.document_id, "attempts": m.attempts, "correct": m.correct,
                    "incorrect": m.incorrect, "skipped": m.skipped, "recent_accuracy": m.recent_accuracy, "avg_difficulty": m.avg_difficulty,
                    "mastery_score": m.mastery_score, "state": m.state, "trend": m.trend,
                    "last_attempted": m.last_attempted.isoformat() if m.last_attempted else None})
    return sorted(out, key=lambda r: r["mastery_score"])


def difficulty_for(row: dict | None) -> str:
    """Next difficulty for a concept, from its mastery row (None = never practised)."""
    if not row or row["recent_accuracy"] is None:
        return "beginner"
    acc = row["recent_accuracy"]
    return "beginner" if acc < .5 else "intermediate" if acc < .8 else "advanced"
