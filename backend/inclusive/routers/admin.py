"""Administration: users, roles, documents, courses, processing statistics, errors, model status, storage, configuration."""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import APP_NAME, VERSION, models
from ..config import settings
from ..db import engine, get_db
from ..deps import admin_only
from ..providers import registry
from ..security import hash_password, password_problem
from ..services import rag
from ..services.events import log_event
from .auth import public_user

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserCreate(BaseModel):
    email: str = Field(max_length=254)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=200)
    role: str = Field(pattern="^(student|teacher|reviewer|admin)$")


class UserPatch(BaseModel):
    role: str | None = Field(default=None, pattern="^(student|teacher|reviewer|admin)$")
    is_active: bool | None = None
    display_name: str | None = Field(default=None, max_length=120)


class CoursePatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    teacher_id: int | None = None


class ConfigPatch(BaseModel):
    allow_signup: bool | None = None
    max_upload_mb: int | None = Field(default=None, ge=1, le=200)
    max_pdf_pages: int | None = Field(default=None, ge=1, le=1000)


def _folder_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


@router.get("/users")
def users(user=Depends(admin_only), db: Session = Depends(get_db)):
    out = []
    for u in db.scalars(select(models.User).order_by(models.User.id)):
        p = db.scalar(select(models.AccessibilityProfile).where(models.AccessibilityProfile.user_id == u.id))
        out.append({**public_user(u), "is_active": u.is_active, "last_login": u.last_login.isoformat() if u.last_login else None,
                    "accessibility_needs_selected": len(p.needs) if p else 0})  # count only: no detail for admins either
    return out


@router.post("/users", status_code=201)
def create_user(body: UserCreate, user=Depends(admin_only), db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    u = models.User(email=email, display_name=body.display_name.strip(), password_hash=hash_password(body.password), role=body.role)
    u.profile = models.AccessibilityProfile(needs=[], preferences={})
    db.add(u); db.commit()
    log_event(db, "info", "admin", f"user created with role {body.role}", {"user": u.id}, user.id)
    return public_user(u)


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, user=Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(models.User, uid)
    if not u:
        raise HTTPException(404, "User not found.")
    if uid == user.id and (body.role not in (None, "admin") or body.is_active is False):
        raise HTTPException(409, "You cannot remove your own admin access or deactivate yourself.")
    if body.role: u.role = body.role
    if body.is_active is not None: u.is_active = body.is_active
    if body.display_name: u.display_name = body.display_name.strip()
    if body.is_active is False or body.role:  # revoke sessions so a role change/deactivation takes effect immediately
        for s in db.scalars(select(models.AuthSession).where(models.AuthSession.user_id == uid)):
            s.revoked = True
    db.commit()
    log_event(db, "info", "admin", "user updated", {"user": uid, "role": body.role, "active": body.is_active}, user.id)
    return public_user(u)


@router.get("/documents")
def documents(user=Depends(admin_only), db: Session = Depends(get_db)):
    owners = {u.id: u.display_name for u in db.scalars(select(models.User))}
    return [{"id": d.id, "name": d.name, "owner": owners.get(d.owner_id), "status": d.status, "stage": d.stage, "pdf_type": d.pdf_type, "pages": d.pages,
             "size_bytes": d.size_bytes, "course_id": d.course_id, "error": d.error, "is_demo": d.is_demo, "seconds": d.seconds,
             "created_at": d.created_at.isoformat()} for d in db.scalars(select(models.Document).order_by(models.Document.created_at.desc()))]


@router.get("/courses")
def courses(user=Depends(admin_only), db: Session = Depends(get_db)):
    return [{"id": c.id, "title": c.title, "description": c.description, "teacher_id": c.teacher_id, "is_demo": c.is_demo,
             "students": db.scalar(select(func.count()).select_from(models.Enrollment).where(models.Enrollment.course_id == c.id))}
            for c in db.scalars(select(models.Course))]


@router.patch("/courses/{cid}")
def patch_course(cid: int, body: CoursePatch, user=Depends(admin_only), db: Session = Depends(get_db)):
    c = db.get(models.Course, cid)
    if not c:
        raise HTTPException(404, "Course not found.")
    for k in ("title", "description", "teacher_id"):
        v = getattr(body, k)
        if v is not None: setattr(c, k, v)
    db.commit()
    return {"id": c.id, "title": c.title}


@router.delete("/courses/{cid}")
def delete_course(cid: int, user=Depends(admin_only), db: Session = Depends(get_db)):
    c = db.get(models.Course, cid)
    if not c:
        raise HTTPException(404, "Course not found.")
    db.delete(c); db.commit()
    log_event(db, "info", "admin", "course deleted", {"course": cid}, user.id)
    return {"ok": True}


@router.get("/processing")
def processing(user=Depends(admin_only), db: Session = Depends(get_db)):
    docs = db.scalars(select(models.Document)).all()
    done = [d for d in docs if d.status == "processed"]
    pages = db.scalars(select(models.DocumentPage)).all()
    return {"documents": len(docs), "by_status": {s: sum(d.status == s for d in docs) for s in ("uploaded", "processing", "processed", "failed")},
            "by_pdf_type": {t: sum(d.pdf_type == t for d in done) for t in ("text", "scanned", "mixed", "empty")},
            "pages_processed": sum(d.pages for d in done), "ocr_pages": sum(p.kind == "scanned" and p.ocr_status == "done" for p in pages),
            "ocr_failed_pages": sum(p.kind == "scanned" and p.ocr_status != "done" for p in pages),
            "average_seconds": round(sum(d.seconds for d in done) / len(done), 2) if done else None,
            "review_queue": dict(db.execute(select(models.ReviewItem.status, func.count()).group_by(models.ReviewItem.status)).all())}


@router.get("/errors")
def errors(level: str = Query("all", pattern="^(all|warning|error)$"), limit: int = Query(100, le=500), user=Depends(admin_only), db: Session = Depends(get_db)):
    q = select(models.SystemEvent).order_by(models.SystemEvent.id.desc()).limit(limit)
    q = q.where(models.SystemEvent.level == level) if level != "all" else q.where(models.SystemEvent.level.in_(("warning", "error")))
    return [{"id": e.id, "level": e.level, "category": e.category, "message": e.message, "detail": e.detail, "at": e.created_at.isoformat()} for e in db.scalars(q)]


@router.get("/system")
def system(user=Depends(admin_only), db: Session = Depends(get_db)):
    try:
        db.execute(select(1)); db_ok = True
    except Exception:
        db_ok = False
    total, used, free = shutil.disk_usage(settings.data_dir)
    return {"app": APP_NAME, "version": VERSION, "database": {"ok": db_ok, "dialect": engine().dialect.name},
            "models": registry.all_status(), "rag": rag.status(),
            "storage": {"uploads_bytes": _folder_bytes(settings.upload_dir), "vectors_bytes": _folder_bytes(settings.data_dir / "vectors"),
                        "audio_bytes": _folder_bytes(settings.data_dir / "audio"), "disk_free_bytes": free, "disk_total_bytes": total},
            "counts": {"users": db.scalar(select(func.count()).select_from(models.User)), "documents": db.scalar(select(func.count()).select_from(models.Document)),
                       "attempts": db.scalar(select(func.count()).select_from(models.PracticeAttempt))}}


@router.get("/models")
def model_status(user=Depends(admin_only)):
    return registry.all_status()


@router.get("/config")
def get_config(user=Depends(admin_only)):
    return {"editable": {"allow_signup": settings.allow_signup, "max_upload_mb": settings.max_upload_mb, "max_pdf_pages": settings.max_pdf_pages},
            "read_only": {"database": engine().dialect.name, "token_hours": settings.token_hours, "cors_origins": settings.cors_origins},
            "note": "Secrets are never shown. Model and key settings are environment variables (see docs/setup.md)."}


@router.patch("/config")
def patch_config(body: ConfigPatch, user=Depends(admin_only), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_none=True).items():
        settings.set_runtime(k, v)
    log_event(db, "info", "admin", "configuration changed", body.model_dump(exclude_none=True), user.id)
    return get_config(user)
