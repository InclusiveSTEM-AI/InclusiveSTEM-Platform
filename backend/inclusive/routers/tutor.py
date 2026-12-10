"""AI Tutor (grounded, RAG) and conversation history."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

import tutor as legacy_tutor
from .. import models
from ..db import get_db
from ..deps import current_user
from ..services import rag, tutor_service
from .common import get_ready_doc

router = APIRouter(prefix="/api", tags=["tutor"])
MODES = list(legacy_tutor.MODES) + ["explain_equation", "explain_graph", "explain_diagram"]


class Ask(BaseModel):
    doc_id: str
    question: str = Field(min_length=1, max_length=2000)
    mode: str = "standard"
    element_id: str | None = None
    conversation_id: int | None = None


@router.get("/tutor/status")
def status(user=Depends(current_user)):
    return {**legacy_tutor.status(), "rag": rag.status(), "modes": MODES + [],
            "quick_actions": ["Explain again", "Make it simpler", "Give an example", "Show steps", "I don't understand"]}


@router.post("/tutor")
def ask(body: Ask, user=Depends(current_user), db: Session = Depends(get_db)):
    doc = get_ready_doc(db, user, body.doc_id)
    if body.mode not in MODES:
        raise HTTPException(422, "Unknown tutor mode.")
    try:
        return tutor_service.ask(db, user, doc, body.question, body.mode, body.element_id, body.conversation_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.post("/chat")  # backward-compatible alias used by Learn Mode
def chat(body: Ask, user=Depends(current_user), db: Session = Depends(get_db)):
    return ask(body, user, db)


@router.get("/tutor/conversations/{doc_id}")
def conversations(doc_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    get_ready_doc(db, user, doc_id)
    convs = db.scalars(select(models.TutorConversation).where(models.TutorConversation.user_id == user.id,
                       models.TutorConversation.document_id == doc_id).order_by(models.TutorConversation.id.desc()).limit(10)).all()
    return [{"id": c.id, "created_at": c.created_at.isoformat(), "messages": [
        {"role": m.role, "content": m.content, "mode": m.mode, "sources": m.sources, "provider": m.provider} for m in c.messages]} for c in convs]
