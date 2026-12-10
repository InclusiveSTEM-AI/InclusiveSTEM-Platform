"""Teacher dashboard: courses, class overview, topic analytics, assignments, student progress."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..deps import teacher_up
from ..services import mastery
from .common import teaching_course_ids

router = APIRouter(prefix="/api/teacher", tags=["teacher"])


class CourseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class EnrollIn(BaseModel):
    email: str = Field(max_length=254)


class AssignmentIn(BaseModel):
    kind: str = Field(pattern="^(concept|practice|revision)$")
    concept_id: int | None = None
    title: str | None = Field(default=None, max_length=200)
    difficulty: str = Field(default="intermediate", pattern="^(beginner|intermediate|advanced)$")
    due_date: datetime | None = None
    note: str = Field(default="", max_length=1000)
    target_questions: int = Field(default=5, ge=1, le=30)


def _course(db, user, course_id) -> models.Course:
    c = db.get(models.Course, course_id)
    if not c or course_id not in teaching_course_ids(db, user):
        raise HTTPException(404, "Course not found.")
    return c


def _students(db, course_id) -> list[models.User]:
    return list(db.scalars(select(models.User).join(models.Enrollment, models.Enrollment.user_id == models.User.id)
                           .where(models.Enrollment.course_id == course_id, models.User.role == "student").order_by(models.User.display_name)))


def _course_concepts(db, course_id) -> list[models.Concept]:
    docs = select(models.Document.id).where(models.Document.course_id == course_id)
    return list(db.scalars(select(models.Concept).where((models.Concept.course_id == course_id) | (models.Concept.document_id.in_(docs)))))


@router.get("/courses")
def courses(user=Depends(teacher_up), db: Session = Depends(get_db)):
    ids = teaching_course_ids(db, user)
    return [{"id": c.id, "title": c.title, "description": c.description, "is_demo": c.is_demo, "students": len(_students(db, c.id))}
            for c in db.scalars(select(models.Course).where(models.Course.id.in_(ids)))] if ids else []


@router.post("/courses", status_code=201)
def create_course(body: CourseIn, user=Depends(teacher_up), db: Session = Depends(get_db)):
    c = models.Course(title=body.title.strip(), description=body.description, teacher_id=user.id); db.add(c); db.commit()
    return {"id": c.id, "title": c.title}


@router.post("/courses/{course_id}/enroll")
def enroll(course_id: int, body: EnrollIn, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    s = db.scalar(select(models.User).where(models.User.email == body.email.strip().lower(), models.User.role == "student"))
    if not s:
        raise HTTPException(404, "No student account with that email.")
    if not db.scalar(select(models.Enrollment).where(models.Enrollment.course_id == course_id, models.Enrollment.user_id == s.id)):
        db.add(models.Enrollment(course_id=course_id, user_id=s.id))
        for a in db.scalars(select(models.Assignment).where(models.Assignment.course_id == course_id)):
            db.add(models.AssignmentSubmission(assignment_id=a.id, student_id=s.id))
        db.commit()
    return {"ok": True, "student": s.display_name}


def _student_stats(db, student_ids, concept_ids):
    """attempts per student restricted to the course's concepts."""
    out = {sid: {"attempted": 0, "answered": 0, "correct": 0, "skipped": 0} for sid in student_ids}
    if not student_ids or not concept_ids:
        return out
    for a in db.scalars(select(models.PracticeAttempt).where(models.PracticeAttempt.user_id.in_(student_ids), models.PracticeAttempt.concept_id.in_(concept_ids))):
        o = out[a.user_id]; o["attempted"] += 1
        if a.skipped: o["skipped"] += 1
        else: o["answered"] += 1; o["correct"] += int(bool(a.correct))
    return out


@router.get("/courses/{course_id}/overview")
def overview(course_id: int, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    students = _students(db, course_id)
    sids = [s.id for s in students]
    concepts = _course_concepts(db, course_id); cids = [c.id for c in concepts]
    stats = _student_stats(db, sids, cids)
    answered, correct = sum(v["answered"] for v in stats.values()), sum(v["correct"] for v in stats.values())
    week = datetime.now(timezone.utc) - timedelta(days=7)
    active = {a for a in db.scalars(select(models.LearningActivity.user_id).where(models.LearningActivity.user_id.in_(sids), models.LearningActivity.created_at >= week))} if sids else set()
    rows = list(db.scalars(select(models.ConceptMastery).where(models.ConceptMastery.user_id.in_(sids), models.ConceptMastery.concept_id.in_(cids)))) if sids and cids else []
    names = {c.id: c.name for c in concepts}
    weak = defaultdict(int)
    for r in rows:
        if r.state == "needs_revision": weak[r.concept_id] += 1
    subs = list(db.scalars(select(models.AssignmentSubmission).join(models.Assignment).where(models.Assignment.course_id == course_id))) if sids else []
    return {"students": len(students), "active_learners_7d": len(active), "answered": answered,
            "average_accuracy": round(correct / answered, 3) if answered else None,
            "completed_modules": sum(r.state == "mastered" for r in rows), "completed_assignments": sum(s.status == "completed" for s in subs),
            "assignments_total": len(subs),
            "weak_concepts": sorted(({"concept_id": k, "concept": names.get(k), "students_needing_revision": v} for k, v in weak.items()), key=lambda x: -x["students_needing_revision"])[:8],
            "definitions": {"completed_modules": "Student-concept pairs currently in the 'mastered' state.", "active_learners_7d": "Students with any recorded activity in the last 7 days."}}


@router.get("/courses/{course_id}/topics")
def topics(course_id: int, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    sids = [s.id for s in _students(db, course_id)]
    concepts = _course_concepts(db, course_id); names = {c.id: c.name for c in concepts}
    per = defaultdict(lambda: {"answered": 0, "correct": 0, "students": set()})
    wrong = defaultdict(int)
    if sids and names:
        for a in db.scalars(select(models.PracticeAttempt).where(models.PracticeAttempt.user_id.in_(sids), models.PracticeAttempt.concept_id.in_(list(names)), models.PracticeAttempt.skipped == False)):  # noqa: E712
            p = per[a.concept_id]; p["answered"] += 1; p["correct"] += int(bool(a.correct)); p["students"].add(a.user_id)
            if not a.correct: wrong[a.question_ref] += 1
    topics_ = [{"concept_id": cid, "concept": names[cid], "answered": p["answered"], "accuracy": round(p["correct"] / p["answered"], 3) if p["answered"] else None,
                "students_attempted": len(p["students"])} for cid, p in per.items()]
    mastered = defaultdict(int)
    for r in db.scalars(select(models.ConceptMastery).where(models.ConceptMastery.concept_id.in_(list(names)))) if names else []:
        if r.user_id in sids and r.state == "mastered": mastered[r.concept_id] += 1
    for t in topics_:
        t["completion_rate"] = round(mastered[t["concept_id"]] / len(sids), 3) if sids else None
    mistakes = []
    for ref, n in sorted(wrong.items(), key=lambda x: -x[1])[:6]:
        q = db.get(models.Question, int(ref)) if ref.isdigit() else None
        if q: mistakes.append({"question": q.prompt, "incorrect_answers": n, "concept": names.get(q.concept_id), "correct_answer": q.correct_answer})
    return {"most_difficult": sorted([t for t in topics_ if t["accuracy"] is not None], key=lambda t: t["accuracy"])[:5],
            "topics": sorted(topics_, key=lambda t: t["concept"]), "common_mistakes": mistakes,
            "concepts_without_attempts": [n for cid, n in names.items() if cid not in per]}


@router.get("/courses/{course_id}/students")
def students(course_id: int, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    ss = _students(db, course_id); cids = [c.id for c in _course_concepts(db, course_id)]
    stats = _student_stats(db, [s.id for s in ss], cids)
    out = []
    for s in ss:
        v = stats[s.id]
        rows = [r for r in mastery.mastery_rows(db, s.id) if r["concept_id"] in cids]
        out.append({"id": s.id, "name": s.display_name, "email": s.email, "attempts": v["attempted"], "accuracy": round(v["correct"] / v["answered"], 3) if v["answered"] else None,
                    "mastered": sum(r["state"] == "mastered" for r in rows), "needs_revision": [r["concept"] for r in rows if r["state"] == "needs_revision"]})
    return out


@router.get("/courses/{course_id}/students/{student_id}")
def student_detail(course_id: int, student_id: int, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    if not db.scalar(select(models.Enrollment).where(models.Enrollment.course_id == course_id, models.Enrollment.user_id == student_id)):
        raise HTTPException(404, "Student not found in this course.")
    s = db.get(models.User, student_id); cids = {c.id for c in _course_concepts(db, course_id)}
    rows = [r for r in mastery.mastery_rows(db, student_id) if r["concept_id"] in cids]
    p = db.scalar(select(models.AccessibilityProfile).where(models.AccessibilityProfile.user_id == student_id))
    out = {"id": s.id, "name": s.display_name, "concepts": rows,
           "attempts": sum(r["attempts"] for r in rows), "correct": sum(r["correct"] for r in rows),
           "incorrect": sum(r["incorrect"] for r in rows), "skipped": sum(r["skipped"] for r in rows)}
    # Privacy: needs are shown ONLY if the student opted in, and only as a list of support labels.
    out["accessibility_support"] = p.needs if (p and p.share_with_teachers) else None
    out["accessibility_note"] = ("Shared by the student." if (p and p.share_with_teachers) else "Not shared by the student.")
    return out


@router.get("/courses/{course_id}/assignments")
def list_assignments(course_id: int, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    out = []
    for a in db.scalars(select(models.Assignment).where(models.Assignment.course_id == course_id).order_by(models.Assignment.created_at.desc())):
        subs = list(db.scalars(select(models.AssignmentSubmission).where(models.AssignmentSubmission.assignment_id == a.id)))
        c = db.get(models.Concept, a.concept_id) if a.concept_id else None
        out.append({"id": a.id, "title": a.title, "kind": a.kind, "difficulty": a.difficulty, "concept": c.name if c else None, "concept_id": a.concept_id,
                    "due_date": a.due_date.isoformat() if a.due_date else None, "target_questions": a.target_questions,
                    "assigned": len(subs), "completed": sum(s.status == "completed" for s in subs), "in_progress": sum(s.status == "in_progress" for s in subs)})
    return out


@router.post("/courses/{course_id}/assignments", status_code=201)
def create_assignment(course_id: int, body: AssignmentIn, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    c = db.get(models.Concept, body.concept_id) if body.concept_id else None
    if body.concept_id and not c:
        raise HTTPException(404, "Concept not found.")
    label = {"concept": "Study", "practice": "Practice", "revision": "Revise"}[body.kind]
    a = models.Assignment(course_id=course_id, teacher_id=user.id, concept_id=body.concept_id, kind=body.kind, difficulty=body.difficulty,
                          title=(body.title or f"{label}: {c.name if c else 'course material'}")[:200], note=body.note, due_date=body.due_date,
                          target_questions=body.target_questions)
    db.add(a); db.flush()
    for s in _students(db, course_id):
        db.add(models.AssignmentSubmission(assignment_id=a.id, student_id=s.id))
    db.commit()
    return {"id": a.id, "title": a.title, "assigned_to": len(_students(db, course_id))}


@router.get("/courses/{course_id}/concepts")
def concepts(course_id: int, user=Depends(teacher_up), db: Session = Depends(get_db)):
    _course(db, user, course_id)
    return [{"id": c.id, "name": c.name, "document_id": c.document_id} for c in _course_concepts(db, course_id)]
