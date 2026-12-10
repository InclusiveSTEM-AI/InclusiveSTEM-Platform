"""FastAPI dependencies: database session, current user, role enforcement (server-side RBAC)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from . import models
from .db import get_db
from .security import decode_token
import jwt


def _token_from(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    # Audio/PDF links opened by the browser cannot send headers; allow ?token= for GET only.
    if request.method == "GET":
        return request.query_params.get("token")
    return None


def current_user(request: Request, db: Session = Depends(get_db)) -> models.User:
    token = _token_from(request)
    if not token:
        raise HTTPException(401, "Please sign in to continue.")
    try:
        claims = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Your session has expired. Please sign in again.")
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session is not valid. Please sign in again.")
    sess = db.get(models.AuthSession, claims.get("jti"))
    exp = sess.expires_at if sess else None
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if not sess or sess.revoked or (exp and exp < datetime.now(timezone.utc)):
        raise HTTPException(401, "This session has ended. Please sign in again.")
    user = db.get(models.User, int(claims["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "This account is not available.")
    request.state.jti = claims["jti"]
    return user


def require_roles(*roles: str):
    """Dependency factory. The role is always read from the database row, never from the token."""
    def checker(user: models.User = Depends(current_user)) -> models.User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have permission to do this.")
        return user
    return checker


student_only = require_roles("student")
teacher_up = require_roles("teacher", "admin")
reviewer_up = require_roles("reviewer", "admin")
admin_only = require_roles("admin")
