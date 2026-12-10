"""Question bank: persists the rule-based question generator's output and grades answers on the server."""
from __future__ import annotations

import hashlib
import random
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

import practice
from .. import models
from . import ingest


def _concept(db: Session, doc: models.Document, name: str) -> models.Concept:
    name = re.sub(r"\s+", " ", name or doc.name)[:120].strip() or "General"
    c = db.scalar(select(models.Concept).where(models.Concept.document_id == doc.id, models.Concept.name == name))
    if not c:
        c = models.Concept(name=name, domain=doc.domain, document_id=doc.id, course_id=doc.course_id)
        db.add(c); db.flush()
    return c


def _accessible(q: dict, correct_text: str) -> str:
    parts = [f"The correct answer is: {correct_text}."]
    if q.get("steps"):
        parts += [f"Step {i}: {s}" for i, s in enumerate(q["steps"], 1)]
    elif q.get("explanation"):
        parts.append(f"Why: {q['explanation']}")
    return " ".join(parts)


def sync(db: Session, doc: models.Document) -> int:
    """Idempotently store the document's gradable questions (open 'concept' questions are self-assessed and excluded)."""
    legacy = ingest.doc_to_legacy(doc)
    have = {q.external_id for q in db.scalars(select(models.Question).where(models.Question.document_id == doc.id))}
    added = 0
    for q in practice.question_bank(legacy):
        if q.get("type") == "concept":
            continue
        ext = str(q.get("id") or hashlib.md5(q["prompt"].encode()).hexdigest()[:8])
        if ext in have:
            continue
        options, answer = list(q.get("options") or []), q.get("answer")
        if q["type"] in ("mcq",) and options:
            correct = options[answer]
            random.Random(ext).shuffle(options)          # the generator puts the answer first; shuffle deterministically
            correct_text = correct
        elif q["type"] == "truefalse":
            correct_text = options[answer]
        else:
            correct_text = str(answer)
        c = _concept(db, doc, q.get("concept") or "")
        db.add(models.Question(document_id=doc.id, concept_id=c.id, external_id=ext, prompt=q["prompt"], qtype=q["type"],
                               difficulty=q.get("difficulty", "intermediate"), options=options, correct_answer=correct_text,
                               explanation=q.get("explanation", ""), accessible_explanation=_accessible(q, correct_text),
                               hint=q.get("hint", ""), is_demo=doc.is_demo))
        added += 1
    db.commit()
    return added


def norm(s) -> str:
    return re.sub(r"[^a-z0-9. ]", "", str(s).lower()).strip()


def grade(q: models.Question, chosen: int | None, text: str | None) -> bool:
    if q.qtype in ("mcq", "truefalse"):
        if chosen is None or not (0 <= chosen < len(q.options)):
            raise ValueError("Choose one of the options.")
        return q.options[chosen] == q.correct_answer
    given = norm(text or "")
    if not given:
        raise ValueError("Please type an answer.")
    want = norm(q.correct_answer)
    return given == want or (len(want) > 3 and want in given)


def public(q: models.Question) -> dict:
    """What the student receives BEFORE answering: no correct answer, no explanation."""
    return {"id": q.id, "prompt": q.prompt, "type": q.qtype, "difficulty": q.difficulty, "options": q.options,
            "concept_id": q.concept_id, "has_hint": bool(q.hint), "document_id": q.document_id}
