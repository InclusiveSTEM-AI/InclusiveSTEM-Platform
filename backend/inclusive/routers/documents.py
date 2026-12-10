"""Documents: upload (background processing with stage status), listing, content, images, exports, report."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import learn
import quality
import quiz
from .. import models
from ..config import ROOT, settings
from ..db import get_db
from ..deps import current_user
from ..services import graphs, ingest, scoring, tables
from ..services.events import log_event
from .common import can_view, doc_summary, element_dict, get_doc, get_ready_doc, teaching_course_ids

router = APIRouter(prefix="/api", tags=["documents"])
SAMPLES = ROOT / "data" / "sample_pdfs"


def _friendly(stem):
    return stem.replace("_", " ").replace("-", " ").strip().title()


def _samples():
    out = []
    if SAMPLES.exists():
        for p in sorted(SAMPLES.rglob("*.pdf")):
            subject = p.parent.name if p.parent != SAMPLES else "general"
            out.append({"id": p.stem, "title": _friendly(p.stem), "subject": _friendly(subject), "file": p})
    return out


@router.post("/documents", status_code=202)
async def upload(background: BackgroundTasks, file: UploadFile = File(...), course_id: int | None = Form(None),
                 user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)  # never read more than the limit + 1 byte
    if course_id is not None:
        if user.role == "student" or (user.role == "teacher" and course_id not in teaching_course_ids(db, user)):
            raise HTTPException(403, "You cannot add documents to that course.")
    try:
        doc = ingest.create_document(db, data, file.filename or "document.pdf", user.id, course_id)
    except ingest.UploadError as exc:
        raise HTTPException(413 if "larger than" in str(exc) else 422, str(exc))
    db.add(models.LearningActivity(user_id=user.id, kind="upload", document_id=doc.id, detail={"name": doc.name}))
    db.commit()
    background.add_task(ingest.process_document, doc.id)
    return doc_summary(doc, 0)


@router.get("/samples")
def samples(user: models.User = Depends(current_user)):
    return {"available": True, "samples": [{k: s[k] for k in ("id", "title", "subject")} for s in _samples()],
            "note": "Synthetic demonstration PDFs, processed by the same pipeline as an uploaded PDF and marked as demo data."}


@router.post("/samples/{sample_id}", status_code=202)
def load_sample(sample_id: str, background: BackgroundTasks, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    s = next((s for s in _samples() if s["id"] == sample_id), None)
    if not s:
        raise HTTPException(404, "Sample not found. Run 'python make_sample.py' in the backend folder to generate the demo PDFs.")
    doc = ingest.create_document(db, Path(s["file"]).read_bytes(), s["id"] + ".pdf", user.id, demo=True)
    background.add_task(ingest.process_document, doc.id)
    return doc_summary(doc, 0)


@router.get("/documents")
def list_documents(user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    docs = db.scalars(select(models.Document).order_by(models.Document.created_at.desc())).all()
    counts = dict(db.execute(select(models.ContentElement.document_id, func.count()).group_by(models.ContentElement.document_id)).all())
    return [doc_summary(d, counts.get(d.id, 0)) for d in docs if can_view(db, user, d)]


@router.get("/documents/{doc_id}/status")
def doc_status(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_doc(db, user, doc_id)
    return {"id": d.id, "status": d.status, "stage": d.stage, "stages": ingest.STAGES, "error": d.error, "pdf_type": d.pdf_type}


@router.get("/documents/{doc_id}")
def get_document(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_doc(db, user, doc_id)
    legacy = ingest.doc_to_legacy(d)
    return {**doc_summary(d), **legacy, "element_count": len(d.elements), "pages_info": [
        {"page": p.page_number, "kind": p.kind, "ocr_status": p.ocr_status, "ocr_engine": p.ocr_engine, "ocr_confidence": p.ocr_confidence,
         "ocr_note": p.ocr_note, "needs_review": p.needs_review} for p in d.pages_rel]}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_doc(db, user, doc_id)
    if user.role != "admin" and d.owner_id != user.id:
        raise HTTPException(403, "Only the owner or an administrator can delete this document.")
    folder = Path(d.stored_path).parent if d.stored_path else None
    db.delete(d); db.commit()
    if folder and folder.exists() and folder.parent == settings.upload_dir:
        for f in folder.glob("*"):
            f.unlink(missing_ok=True)
        folder.rmdir()
    for ext in ("npy", "json"):
        (settings.data_dir / "vectors" / f"{doc_id}.{ext}").unlink(missing_ok=True)
    return {"ok": True}


def _pdf(d: models.Document):
    if not d.stored_path or not Path(d.stored_path).exists():
        raise HTTPException(404, "The original file is no longer stored.")
    return pymupdf.open(d.stored_path)


@router.get("/documents/{doc_id}/pages/{n}/image")
def page_image(doc_id: str, n: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_doc(db, user, doc_id)
    pdf = _pdf(d)
    if n < 1 or n > pdf.page_count:
        raise HTTPException(404, "Page not found.")
    return Response(pdf[n - 1].get_pixmap(dpi=110).tobytes("png"), media_type="image/png")


def _element(db, user, doc_id, eid):
    d = get_doc(db, user, doc_id)
    e = db.get(models.ContentElement, eid)
    if not e or e.document_id != d.id:
        raise HTTPException(404, "Element not found.")
    return d, e


@router.get("/documents/{doc_id}/elements/{eid}/image")
def element_image(doc_id: str, eid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d, e = _element(db, user, doc_id, eid)
    if not e.bbox:
        raise HTTPException(404, "This element has no recorded location.")
    pg = _pdf(d)[e.page - 1]
    clip = pymupdf.Rect(e.bbox) + (-4, -4, 4, 4)
    return Response(pg.get_pixmap(dpi=130, clip=clip & pg.rect).tobytes("png"), media_type="image/png")


@router.get("/documents/{doc_id}/elements/{eid}")
def element_detail(doc_id: str, eid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    return element_dict(_element(db, user, doc_id, eid)[1])


@router.get("/documents/{doc_id}/elements/{eid}/table")
def table_export(doc_id: str, eid: str, format: str = "csv", user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    _, e = _element(db, user, doc_id, eid)
    rows = (e.rep or {}).get("table")
    if e.type != "table" or not rows:
        raise HTTPException(404, "This element is not an extracted table.")
    if format == "html":
        return Response(tables.to_html(rows, f"Table from page {e.page}"), media_type="text/html")
    return Response(tables.to_csv(rows), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="table-{eid}.csv"'})


@router.get("/documents/{doc_id}/elements/{eid}/sonify")
def sonify(doc_id: str, eid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    _, e = _element(db, user, doc_id, eid)
    pts = [tuple(p) for p in (e.rep or {}).get("data") or []]
    if e.type != "graph" or len(pts) < 2:
        raise HTTPException(422, "Sonification needs extracted graph data points. None were extracted for this graph.")
    return Response(graphs.sonify_wav(pts), media_type="audio/wav")


@router.get("/documents/{doc_id}/elements/{eid}/svg")
def tactile(doc_id: str, eid: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    _, e = _element(db, user, doc_id, eid)
    svg = (e.rep or {}).get("svg")
    if not svg:
        raise HTTPException(404, "No tactile-ready SVG could be generated for this element.")
    return Response(svg, media_type="image/svg+xml", headers={"Content-Disposition": f'attachment; filename="tactile-{eid}.svg"'})


@router.get("/documents/{doc_id}/report")
def report(doc_id: str, format: str = "json", user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_ready_doc(db, user, doc_id)
    r = scoring.build_report(db, d)
    if format == "html":
        return Response(scoring.report_html(r), media_type="text/html", headers={"Content-Disposition": f'attachment; filename="accessibility-report-{d.id}.html"'})
    if format == "download":
        return Response(json.dumps(r, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="accessibility-report-{d.id}.json"'})
    return r


# ---- legacy rule-based views kept (now authenticated and document-scoped) ----
@router.get("/learn/{doc_id}")
def learn_mode(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_ready_doc(db, user, doc_id)
    db.add(models.LearningActivity(user_id=user.id, kind="learn", document_id=d.id)); db.commit()
    return learn.build_lesson(ingest.doc_to_legacy(d))


@router.get("/quiz/{doc_id}")
def quiz_mode(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    return quiz.build_quiz(ingest.doc_to_legacy(get_ready_doc(db, user, doc_id)))


@router.get("/quality/{doc_id}")
def quality_report(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    return quality.document_report(ingest.doc_to_legacy(get_ready_doc(db, user, doc_id)))


@router.get("/documents/{doc_id}/concepts")
def doc_concepts(doc_id: str, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_doc(db, user, doc_id)
    return [{"id": c.id, "name": c.name} for c in db.scalars(select(models.Concept).where(models.Concept.document_id == d.id).order_by(models.Concept.name))]
