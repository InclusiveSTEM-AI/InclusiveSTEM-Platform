"""Grounded tutor: hybrid RAG retrieval + the existing tutor, with strict grounding for document questions."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

import tutor
from .. import models
from . import ingest, rag

DOC_SPECIFIC = re.compile(r"\b(this|the|in the|according to the)\s+(document|pdf|text|passage|page|figure|graph|table|diagram|chapter|paper|worksheet)\b|\bon page \d+|\bthe author\b", re.I)
EXTRA_MODES = {"explain_equation": "equation", "explain_graph": "graph", "explain_diagram": "diagram"}
REFUSAL = ("I could not find support for that in this document, so I will not guess. Try rephrasing with terms from the document, "
           "or open the Content Explorer to look at the extracted content.")


def ask(db: Session, user: models.User, doc: models.Document, question: str, mode: str = "standard",
        element_id: str | None = None, conversation_id: int | None = None) -> dict:
    question = (question or "").strip()[:2000]
    if not question:
        raise ValueError("Please type or say a question.")
    kind = EXTRA_MODES.get(mode)
    if kind:
        mode = "standard"
        if not element_id:
            element_id = next((e.id for e in doc.elements if e.type == kind), None)
            if not element_id:
                return {"answer": f"This document has no {kind} to explain.", "sources": [], "grounded": False, "mode": mode,
                        "support": {"status": "FAILED", "detail": f"No {kind} was extracted from this document."}, "provider": "none",
                        "conversation_id": conversation_id, "retrieval": None, "llm_used": False, "demo_mode": True}
    conv = db.get(models.TutorConversation, conversation_id) if conversation_id else None
    if conv and (conv.user_id != user.id or conv.document_id != doc.id):
        conv = None
    if not conv:
        conv = models.TutorConversation(user_id=user.id, document_id=doc.id); db.add(conv); db.flush()
    history = [{"role": "user" if m.role == "user" else "tutor", "text": m.content} for m in conv.messages[-8:]]
    legacy = ingest.doc_to_legacy(doc)
    with rag.use_vectors(db, doc) as info:
        result = tutor.answer_tutor(legacy, question, mode, history, element_id)
    if not result.get("sources") and DOC_SPECIFIC.search(question):
        result.update(answer=REFUSAL, grounded=False, support={"status": "FAILED", "grounded": False, "needs_review": False,
                      "detail": "A document-specific question had no supporting passage, so no answer was given."})
    for s in result.get("sources", []):
        loc = f"Page {s.get('page')}" if s.get("page") else "Page unknown"
        s["label"] = f"Source: {doc.name}, {loc}" + (f", section “{s['section']}”" if s.get("section") and s["section"] != "Document start" else "")
    result["retrieval"] = {"method": "hybrid BM25 + vector" if info["active"] else "BM25 only", **info}
    result["conversation_id"] = conv.id
    db.add(models.TutorMessage(conversation_id=conv.id, role="user", content=question, mode=mode))
    db.add(models.TutorMessage(conversation_id=conv.id, role="tutor", content=result["answer"], mode=mode, sources=result.get("sources", []),
                               support=result.get("support", {}), provider=result.get("provider")))
    db.add(models.LearningActivity(user_id=user.id, kind="tutor", document_id=doc.id, detail={"mode": mode, "grounded": bool(result.get("sources"))}))
    db.commit()
    return result
