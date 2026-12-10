"""Bootstrap and (optional) clearly-labelled DEVELOPMENT demo data.

  python -m inclusive.seed          # create roles, bootstrap admin from env, add demo users/course/sample document

Demo accounts have is_demo=True and are excluded from research metrics by default. They exist only so a
developer can see every role; no activity, scores or analytics are fabricated for them."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .config import ROOT
from .db import SessionLocal, init_db
from .security import hash_password

ROLE_DESC = {"student": "Learns with documents, tutor and practice", "teacher": "Manages courses, assignments and class analytics",
             "reviewer": "Verifies generated accessible content", "admin": "Manages users, system and research data"}
DEMO_USERS = [("student@demo.inclusivestem.test", "Demo Student", "student"), ("teacher@demo.inclusivestem.test", "Demo Teacher", "teacher"),
              ("reviewer@demo.inclusivestem.test", "Demo Reviewer", "reviewer"), ("admin@demo.inclusivestem.test", "Demo Admin", "admin")]


def ensure_roles(db: Session):
    for name, desc in ROLE_DESC.items():
        if not db.get(models.Role, name):
            db.add(models.Role(name=name, description=desc))
    db.commit()


def bootstrap_admin(db: Session) -> str | None:
    """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD when no admin exists. Returns the email if created."""
    email, pw = os.environ.get("ADMIN_EMAIL", "").strip().lower(), os.environ.get("ADMIN_PASSWORD", "")
    if not email or not pw or db.scalar(select(models.User).where(models.User.role == "admin")):
        return None
    u = models.User(email=email, display_name="Administrator", password_hash=hash_password(pw), role="admin")
    u.profile = models.AccessibilityProfile(needs=[], preferences={})
    db.add(u); db.commit()
    return email


def seed_demo(db: Session, with_document: bool = True) -> dict:
    pw = os.environ.get("DEMO_PASSWORD", "Demo-Pass-2026")
    users = {}
    for email, name, role in DEMO_USERS:
        u = db.scalar(select(models.User).where(models.User.email == email))
        if not u:
            u = models.User(email=email, display_name=name, password_hash=hash_password(pw), role=role, is_demo=True)
            u.profile = models.AccessibilityProfile(needs=[], preferences={})
            db.add(u); db.flush()
        users[role] = u
    course = db.scalar(select(models.Course).where(models.Course.title == "Introductory Physics (DEMO)"))
    if not course:
        course = models.Course(title="Introductory Physics (DEMO)", description="Development demo course. Not real class data.",
                               teacher_id=users["teacher"].id, is_demo=True)
        db.add(course); db.flush()
    if not db.scalar(select(models.Enrollment).where(models.Enrollment.course_id == course.id, models.Enrollment.user_id == users["student"].id)):
        db.add(models.Enrollment(course_id=course.id, user_id=users["student"].id))
    db.commit()
    doc_id = None
    sample = ROOT / "data" / "sample_pdfs" / "physics_ohms_law.pdf"
    if with_document and sample.exists() and not db.scalar(select(models.Document).where(models.Document.course_id == course.id)):
        from .services import ingest, questions
        d = ingest.create_document(db, sample.read_bytes(), "physics_ohms_law.pdf", users["teacher"].id, course.id, demo=True)
        ingest.process_document(d.id)
        db.expire_all()  # processing used its own session; reload the row
        d = db.get(models.Document, d.id)
        if d.status == "processed":
            questions.sync(db, d)
        doc_id = d.id
    return {"password": pw, "accounts": [e for e, _, _ in DEMO_USERS], "course_id": course.id, "document_id": doc_id}


def main():
    init_db()
    db = SessionLocal()
    try:
        ensure_roles(db)
        made = bootstrap_admin(db)
        if made:
            print("Created admin:", made)
        info = seed_demo(db)
        print("Demo accounts (DEVELOPMENT ONLY):", ", ".join(info["accounts"]))
        print("Demo password:", info["password"], "(set DEMO_PASSWORD to change; never use demo accounts in production)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
