"""Accessibility profile CRUD and the adaptation engine endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..deps import current_user
from ..services import accessibility as engine

router = APIRouter(prefix="/api/accessibility", tags=["accessibility"])


class ProfileIn(BaseModel):
    needs: list[str] = Field(default_factory=list, max_length=60)
    preferences: dict = Field(default_factory=dict)
    share_with_teachers: bool = False


def _profile(db: Session, user: models.User) -> models.AccessibilityProfile:
    p = db.query(models.AccessibilityProfile).filter_by(user_id=user.id).first()
    if not p:
        p = models.AccessibilityProfile(user_id=user.id, needs=[], preferences={}); db.add(p); db.commit()
    return p


def _out(p: models.AccessibilityProfile) -> dict:
    return {"needs": p.needs, "preferences": p.preferences, "share_with_teachers": p.share_with_teachers,
            **engine.adapt(p.needs, p.preferences), "updated_at": p.updated_at.isoformat() if p.updated_at else None}


@router.get("/catalog")
def catalog():
    return {"categories": [{"id": k, "label": v["label"], "needs": [{"id": n, "label": l} for n, l in v["needs"].items()]} for k, v in engine.CATALOG.items()],
            "note": "These are preferences, not diagnoses. Choose any combination; you can change them at any time."}


@router.get("/profile")
def get_profile(user=Depends(current_user), db: Session = Depends(get_db)):
    return _out(_profile(db, user))


@router.put("/profile")
def put_profile(body: ProfileIn, user=Depends(current_user), db: Session = Depends(get_db)):
    good, bad = engine.validate_needs(body.needs)
    if bad:
        raise HTTPException(422, "Unknown accessibility options: " + ", ".join(bad))
    p = _profile(db, user)
    p.needs, p.preferences, p.share_with_teachers = good, body.preferences, body.share_with_teachers
    db.commit()
    return _out(p)


@router.post("/adapt")
def preview(body: ProfileIn, user=Depends(current_user)):
    """Preview the configuration a set of needs would produce, without saving."""
    good, bad = engine.validate_needs(body.needs)
    return {**engine.adapt(good, body.preferences), "ignored": bad}
