"""Signup, login, logout, profile."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..deps import current_user
from ..db import get_db
from ..security import (create_token, hash_password, password_problem, throttle, verify_password)
from ..services.events import log_event

router = APIRouter(prefix="/api/auth", tags=["auth"])
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


class Signup(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    display_name: str = Field(min_length=1, max_length=120)


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    current_password: str | None = None
    new_password: str | None = None


def public_user(u: models.User) -> dict:
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role,
            "is_demo": u.is_demo, "created_at": u.created_at.isoformat() if u.created_at else None}


def _issue(db: Session, user: models.User) -> dict:
    token, jti, exp = create_token(user.id, user.role)
    db.add(models.AuthSession(id=jti, user_id=user.id, expires_at=exp))
    user.last_login = datetime.now(timezone.utc)
    db.commit()
    return {"token": token, "token_type": "bearer", "expires_at": exp.isoformat(), "user": public_user(user)}


@router.post("/signup", status_code=201)
def signup(body: Signup, db: Session = Depends(get_db)):
    if not settings.allow_signup:
        raise HTTPException(403, "Self-registration is turned off. Ask an administrator for an account.")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Please enter a valid email address.")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = models.User(email=email, display_name=body.display_name.strip(),
                       password_hash=hash_password(body.password), role="student")  # role is never client-chosen
    user.profile = models.AccessibilityProfile(needs=[], preferences={})
    db.add(user)
    db.commit()
    return _issue(db, user)


@router.post("/login")
def login(body: Login, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    key = f"{email}|{request.client.host if request.client else '-'}"
    if throttle.blocked(key):
        raise HTTPException(429, "Too many failed sign-in attempts. Please wait a few minutes and try again.")
    user = db.scalar(select(models.User).where(models.User.email == email))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        throttle.fail(key)
        raise HTTPException(401, "Email or password is incorrect.")
    throttle.reset(key)
    return _issue(db, user)


@router.post("/logout")
def logout(request: Request, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    sess = db.get(models.AuthSession, request.state.jti)
    if sess:
        sess.revoked = True
        db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: models.User = Depends(current_user)):
    return public_user(user)


@router.patch("/me")
def update_me(body: ProfileUpdate, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    if body.display_name:
        user.display_name = body.display_name.strip()
    if body.new_password:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise HTTPException(403, "Current password is incorrect.")
        problem = password_problem(body.new_password)
        if problem:
            raise HTTPException(422, problem)
        user.password_hash = hash_password(body.new_password)
        log_event(db, "info", "auth", "password changed", user_id=user.id)
    db.commit()
    return public_user(user)
