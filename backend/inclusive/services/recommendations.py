"""Rule-based next-step recommendations built from stored mastery data (deterministic, explainable)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models
from . import mastery

REFRESH_DAYS = 14


def _pct(x):
    return f"{round(x * 100)}%"


def generate(db: Session, user_id: int, document_id: str | None = None, save: bool = True) -> list[dict]:
    rows = mastery.mastery_rows(db, user_id, document_id)
    cq = select(models.Concept)
    if document_id:
        cq = cq.where(models.Concept.document_id == document_id)
    concepts = db.scalars(cq).all()
    practised = {r["concept_id"] for r in rows}
    recs: list[dict] = []
    weak = [r for r in rows if r["state"] == "needs_revision"]
    improving = [r for r in rows if r["trend"] == "improving" and r["state"] != "mastered"]
    if improving:
        r = improving[0]
        text = f"Your performance in {r['concept']} is improving (recent accuracy {_pct(r['recent_accuracy'])})."
        if weak and weak[0]["concept_id"] != r["concept_id"]:
            w = weak[0]
            diff = mastery.difficulty_for(w)
            text += f" You still need more practice with {w['concept']} (recent accuracy {_pct(w['recent_accuracy'] or 0)}). Recommended next step: 5 {diff} questions on {w['concept']}."
            recs.append({"kind": "revise", "concept_id": w["concept_id"], "message": text, "params": {"count": 5, "difficulty": diff}})
        else:
            diff = "advanced" if r["recent_accuracy"] >= .8 else "intermediate"
            recs.append({"kind": "practice", "concept_id": r["concept_id"], "message": text + f" Recommended next step: 5 {diff} questions.", "params": {"count": 5, "difficulty": diff}})
    elif weak:
        w = weak[0]; diff = mastery.difficulty_for(w)
        recs.append({"kind": "revise", "concept_id": w["concept_id"], "params": {"count": 5, "difficulty": diff},
                     "message": f"{w['concept']} needs revision: {w['correct']} of {w['correct'] + w['incorrect']} answers correct"
                                f"{', ' + str(w['skipped']) + ' skipped' if w['skipped'] else ''}. Recommended next step: review it in Learn Mode, then 5 {diff} questions."})
    for r in rows:
        if r["state"] == "mastered" and r["last_attempted"]:
            last = datetime.fromisoformat(r["last_attempted"])
            last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - last > timedelta(days=REFRESH_DAYS):
                recs.append({"kind": "revise", "concept_id": r["concept_id"], "params": {"count": 3, "difficulty": "intermediate"},
                             "message": f"You mastered {r['concept']}, but it has been over {REFRESH_DAYS} days. A quick 3-question refresher will help it stick."})
                break
    fresh = [c for c in concepts if c.id not in practised]
    if fresh and not weak:
        recs.append({"kind": "start", "concept_id": fresh[0].id, "params": {"count": 5, "difficulty": "beginner"},
                     "message": f"You have not practised {fresh[0].name} yet. Recommended next step: 5 beginner questions."})
    if rows and not recs:
        top = rows[-1]
        recs.append({"kind": "advance", "concept_id": top["concept_id"], "params": {"count": 5, "difficulty": "advanced"},
                     "message": f"You are doing well in {top['concept']} (mastery {top['mastery_score']:.0f}/100). Try 5 advanced questions."})
    if not rows and not recs:
        recs.append({"kind": "start", "concept_id": None, "params": {}, "message": "Open or upload a document, then start with its Learn Mode and a short practice set."})
    if save:
        db.execute(delete(models.Recommendation).where(models.Recommendation.user_id == user_id))
        for r in recs:
            db.add(models.Recommendation(user_id=user_id, concept_id=r["concept_id"], kind=r["kind"], message=r["message"], params=r["params"]))
        db.commit()
    return recs
