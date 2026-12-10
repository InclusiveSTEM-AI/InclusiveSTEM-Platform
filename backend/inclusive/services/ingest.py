"""Document ingestion: validate -> detect PDF type -> extract/OCR -> segment -> classify -> understand
-> verify -> score. Every stage is recorded on the Document row so the UI can show real status.

Nothing here fabricates output: when OCR or a vision model is unavailable the page/element is flagged
with a clear status and routed to human review."""
from __future__ import annotations

import re
import statistics
import time
import uuid
from pathlib import Path

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

import learn
import pipeline
from .. import models
from ..config import env_int, settings
from ..providers import ocr as ocr_mod, vision
from ..providers.base import ProviderUnavailable
from . import diagrams, equations, graphs, tables
from .events import log_event

STAGES = ["validating", "detecting_type", "extracting", "classifying", "understanding", "verifying", "scoring", "processed"]
LOW_OCR = 70.0   # engine-reported confidence below this triggers human review
MIN_TEXT_CHARS = 30


class UploadError(ValueError):
    """User-facing validation failure."""


def validate_upload(data: bytes, name: str) -> int:
    """Return page count or raise UploadError with a message safe to show the user."""
    if not name or not name.lower().endswith(".pdf"):
        raise UploadError("Only PDF files are supported. Please choose a file ending in .pdf.")
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise UploadError(f"The file is larger than the {settings.max_upload_mb} MB upload limit.")
    if not data.lstrip()[:5] == b"%PDF-":
        raise UploadError("This file does not look like a PDF (missing PDF header).")
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise UploadError("The PDF could not be opened. It may be damaged.")
    if pdf.needs_pass:
        raise UploadError("The PDF is password-protected. Remove the password and upload it again.")
    if pdf.page_count == 0:
        raise UploadError("The PDF has no pages.")
    if pdf.page_count > settings.max_pdf_pages:
        raise UploadError(f"The PDF has {pdf.page_count} pages; the limit is {settings.max_pdf_pages}.")
    return pdf.page_count


def safe_filename(name: str) -> str:
    base = Path(name or "document.pdf").name
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base)[:120]
    return base or "document.pdf"


def page_kind(chars: int, visual: dict) -> str:
    if chars >= MIN_TEXT_CHARS:
        return "mixed" if visual["image_coverage"] >= 0.6 and chars < 200 else "text"
    if visual["image_coverage"] >= 0.3:
        return "scanned"
    return "blank"


def _set_stage(db: Session, doc: models.Document, stage: str):
    doc.stage = stage
    doc.status = "processed" if stage == "processed" else "processing"
    db.commit()


def _text_blocks(page) -> list[dict]:
    """Native text blocks with a font-size signal for heading detection."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        lines, sizes, bold = [], [], False
        for ln in b["lines"]:
            txt = "".join(s["text"] for s in ln["spans"]).strip()
            if txt:
                lines.append(txt)
            for s in ln["spans"]:
                if s["text"].strip():
                    sizes.append(s["size"]); bold = bold or bool(s["flags"] & 16)
        if lines:
            out.append({"text": "\n".join(lines), "bbox": [round(v, 1) for v in b["bbox"]], "size": max(sizes),
                        "bold": bold, "lines": len(lines)})
    return out


def _inside(inner, outer, pad=2.0) -> bool:
    cx, cy = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    return outer[0] - pad <= cx <= outer[2] + pad and outer[1] - pad <= cy <= outer[3] + pad


def _find_tables(page) -> list[dict]:
    found = []
    try:
        for t in page.find_tables().tables:
            rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in t.extract()]
            rows = [r for r in rows if any(r)]
            if len(rows) >= 2 and len(rows[0]) >= 2:
                found.append({"bbox": [round(v, 1) for v in t.bbox], "text": "\n".join(" | ".join(r) for r in rows)})
    except Exception:
        pass
    return found


def _visual_regions(page, scanned: bool) -> list[list[float]]:
    """Embedded images and clustered vector drawings large enough to be figures."""
    area = float(page.rect.width * page.rect.height)
    regions = []
    if not scanned:  # on a scanned page the image IS the page
        try:
            for info in page.get_image_info():
                r = pymupdf.Rect(info["bbox"]) & page.rect
                if not r.is_empty and r.width * r.height > 0.02 * area:
                    regions.append(list(r))
        except Exception:
            pass
        try:
            for r in page.cluster_drawings():
                r = pymupdf.Rect(r) & page.rect
                if r.width * r.height > 0.04 * area and r.width > 60 and r.height > 60:
                    if not any(pymupdf.Rect(x).intersects(r) for x in regions):
                        regions.append(list(r))
        except Exception:
            pass
    return [[round(v, 1) for v in r] for r in regions]


def _png(page, clip=None, dpi=150) -> bytes:
    return page.get_pixmap(dpi=dpi, clip=clip).tobytes("png")


def _finalise(el: dict) -> dict:
    """Recompute status/confidence from the full check list (statuses PASS|WARNING|FAILED|NOT_EVALUATED)."""
    ev = [c for c in el["checks"] if c["status"] != "NOT_EVALUATED"]
    el["confidence"] = round(sum(c["status"] == "PASS" for c in ev) / len(ev), 2) if ev else 0.0
    needs = any(c["status"] in ("WARNING", "FAILED") for c in el["checks"])
    el["status"] = "REVIEW" if needs else "PASS"
    el["review"] = "pending" if needs else "not_required"
    return el


def make_element(doc_id: str, page: int, idx: int, kind: str, src: str, *, features=None, classification=None,
                 origin="text", ocr_conf=None, bbox=None, role=None) -> dict:
    el = pipeline.build_element(doc_id, page, idx, kind, src, features or {}, classification)
    rep, extra = el["rep"], []
    if kind == "equation":
        extra = equations.enrich(rep, src)["checks"]
    elif kind == "graph":
        extra = graphs.enrich(rep)
    elif kind == "table":
        tables.enrich(rep)
    elif kind == "diagram":
        diagrams.enrich(rep)
    el["checks"] += extra
    if origin == "ocr" and ocr_conf is not None:
        low = ocr_conf < LOW_OCR
        el["checks"].append({"check": "OCR confidence", "status": "WARNING" if low else "PASS",
                             "detail": f"Engine-reported confidence {ocr_conf:.0f}/100" + (" is below the review threshold." if low else ".")})
    el.update(origin=origin, ocr_confidence=ocr_conf, bbox=bbox, role=role)
    return _finalise(el)


def visual_element(doc_id, page, idx, png: bytes, bbox) -> dict:
    """A figure region. Uses the vision model when available; otherwise an honest placeholder for human review."""
    base = dict(origin="vision", bbox=bbox, features={})
    try:
        info = vision.analyse_figure(png)
    except ProviderUnavailable as exc:
        el = {"id": f"{doc_id}-p{page}-e{idx}", "page": page, "type": "image", "source": f"[Figure on page {page}]",
              "rep": {"short": f"Figure on page {page}. No automatic description is available.",
                      "detailed": f"Figure on page {page}. No automatic description is available because the vision model is not available ({exc}). A human description is required."},
              "checks": [{"check": "Vision description", "status": "WARNING", "detail": "No vision model produced a description; human review required."}],
              "classification": {"method": "region-detection", "label": "image"}, "role": None,
              "ocr_confidence": None, **base}
        return _finalise(el)
    kind = info.get("kind") if info.get("kind") in ("graph", "diagram") else "image"
    summary = (info.get("summary") or "").strip()
    series = [s for s in info.get("series") or [] if isinstance(s, dict)]
    pts = [(float(p[0]), float(p[1])) for p in (series[0].get("points") if series else []) or [] if isinstance(p, (list, tuple)) and len(p) == 2]
    ax = {"x": info.get("x_axis") or None, "y": info.get("y_axis") or None}
    if kind == "graph":
        rep = {"axes": ax, "data": pts, "trend": "unknown", "title": info.get("title"), "units": info.get("units"),
               "svg": pipeline.tactile_svg(pts), "short": f"Graph: {info.get('title') or 'untitled'}. {summary}".strip(), "detailed": summary}
        extra = graphs.enrich(rep)
    elif kind == "diagram":
        labels = [str(c) for c in info.get("components") or []]
        rep = {"labels": labels, "relations_text": info.get("relationships") or [], "short": f"Diagram: {summary[:120]}",
               "detailed": f"{summary} Relationships: {'; '.join(map(str, info.get('relationships') or [])) or 'not stated'}."}
        diagrams.enrich(rep); extra = []
    else:
        rep = {"short": summary[:140] or f"Figure on page {page}.", "detailed": summary or f"Figure on page {page}."}
        extra = []
    el = {"id": f"{doc_id}-p{page}-e{idx}", "page": page, "type": kind, "source": summary or f"[Figure on page {page}]",
          "rep": rep, "checks": [{"check": "Vision output parsed", "status": "PASS", "detail": f"Structured output from {vision.status().engine}."}] + extra
          + [{"check": "Vision-derived values verified", "status": "WARNING",
              "detail": "Values were read by a vision model and are unverified until a human reviewer approves them."}],
          "classification": {"method": "vision", "label": kind, "model": vision.status().engine}, "ocr_confidence": None, "role": None, **base}
    return _finalise(el)


def extract(pdf, doc_id: str, progress=lambda s: None) -> dict:
    """Run the full extraction on an open PDF. Returns pages/elements/diagnostics (no DB access)."""
    provider = ocr_mod.get_ocr()
    dpi = env_int("OCR_DPI", 250)
    pages, els = [], []
    diag = {"pages_with_images": 0, "pages_without_text": 0, "images_total": 0, "drawings_total": 0, "ocr_needed": False,
            "ocr_engine": None, "ocr_pages": 0, "ocr_failed_pages": 0, "ocr_note": "No page needed OCR.", "figures_detected": 0,
            "tables_detected_native": 0}
    progress("detecting_type")
    plans = []
    for pn, page in enumerate(pdf, 1):
        visual = pipeline._page_visual_stats(page)
        chars = len(page.get_text().strip())
        plans.append((pn, page, visual, chars, page_kind(chars, visual)))
    sizes = [b["size"] for _, pg, _, _, k in plans if k in ("text", "mixed") for b in _text_blocks(pg) if b["lines"] > 2]
    body = statistics.median(sizes) if sizes else None
    progress("extracting")
    for pn, page, visual, chars, kind in plans:
        diag["pages_with_images"] += bool(visual["image_count"])
        diag["images_total"] += visual["image_count"]
        diag["drawings_total"] += visual["drawing_count"]
        rec = {"page_number": pn, "kind": kind, "text_chars": chars, "image_count": visual["image_count"], "ocr_status": "not_needed",
               "ocr_engine": None, "ocr_confidence": None, "ocr_note": None, "needs_review": False}
        feats = {**visual}
        if kind == "blank":
            diag["pages_without_text"] += 1
            rec["ocr_note"] = "No selectable text and no page image; the page appears blank."
        elif kind == "scanned":
            diag["pages_without_text"] += 1
            diag["ocr_needed"] = True
            try:
                blocks = provider.recognize(_png(page, dpi=dpi))
                scale = 72.0 / dpi
                confs = [b["confidence"] for b in blocks]
                rec.update(ocr_status="done", ocr_engine=provider.engine, ocr_confidence=round(statistics.mean(confs), 1) if confs else None)
                diag["ocr_pages"] += 1; diag["ocr_engine"] = provider.engine
                if not blocks:
                    rec.update(ocr_status="failed", ocr_note="OCR ran but found no text on this scanned page.", needs_review=True)
                    diag["ocr_failed_pages"] += 1
                for b in blocks:
                    bbox = [round(v * scale, 1) for v in b["bbox"]]
                    k, cls = pipeline.classify_content(b["text"], feats)
                    els.append(make_element(doc_id, pn, len(els) + 1, k, b["text"], features=feats, classification=cls, origin="ocr",
                                            ocr_conf=b["confidence"], bbox=bbox, role="heading" if b["is_heading"] else None))
                if rec["ocr_confidence"] is not None and rec["ocr_confidence"] < LOW_OCR:
                    rec["needs_review"] = True
            except ProviderUnavailable as exc:
                rec.update(ocr_status="unavailable", ocr_engine=provider.engine, ocr_note=str(exc)[:400], needs_review=True)
                diag["ocr_failed_pages"] += 1
                diag["ocr_note"] = "OCR was required but is unavailable: " + str(exc)[:300]
                els.append(_finalise({"id": f"{doc_id}-p{pn}-e{len(els) + 1}", "page": pn, "type": "image", "source": f"[Scanned page {pn}: text not extracted]",
                                      "rep": {"short": f"Scanned page {pn}; text could not be extracted.",
                                              "detailed": f"Scanned page {pn}. OCR is not available, so no text was extracted. See the setup notes in the model status."},
                                      "checks": [{"check": "OCR", "status": "FAILED", "detail": "OCR engine unavailable; the page content is not accessible yet."}],
                                      "classification": {"method": "page-type", "label": "image"}, "origin": "ocr", "ocr_confidence": None,
                                      "bbox": [0, 0, round(page.rect.width, 1), round(page.rect.height, 1)], "role": None, "features": feats}))
            except Exception as exc:  # unexpected engine failure: never silent
                rec.update(ocr_status="failed", ocr_engine=provider.engine, ocr_note=f"OCR failed: {type(exc).__name__}", needs_review=True)
                diag["ocr_failed_pages"] += 1
                diag["ocr_note"] = f"OCR failed on page {pn}: {type(exc).__name__}"
        else:  # text or mixed
            tbls = _find_tables(page)
            diag["tables_detected_native"] += len(tbls)
            for b in _text_blocks(page):
                if any(_inside(b["bbox"], t["bbox"]) for t in tbls):
                    continue
                w, h = b["bbox"][2] - b["bbox"][0], b["bbox"][3] - b["bbox"][1]
                f = {**feats, "aspect_ratio": round(w / h, 4) if h else 0.0, "block_area": round(w * h, 3)}
                k, cls = pipeline.classify_content(b["text"], f)
                heading = bool(body and b["lines"] <= 2 and len(b["text"]) <= 120 and (b["size"] >= body * 1.2 or (b["bold"] and b["size"] >= body)))
                els.append(make_element(doc_id, pn, len(els) + 1, k, b["text"], features=f, classification=cls,
                                        bbox=b["bbox"], role="heading" if heading else None))
            for t in tbls:
                els.append(make_element(doc_id, pn, len(els) + 1, "table", t["text"], features=feats,
                                        classification={"method": "pymupdf-find_tables", "label": "table"}, bbox=t["bbox"]))
        for region in _visual_regions(page, kind == "scanned"):
            # Skip regions already explained by a caption-classified graph/diagram on this page that sits just below.
            diag["figures_detected"] += 1
            els.append(visual_element(doc_id, pn, len(els) + 1, _png(page, clip=pymupdf.Rect(region)), region))
        pages.append(rec)
    # reading order within a page: top-to-bottom, left-to-right (PyMuPDF/OCR order is kept for equal positions)
    els.sort(key=lambda e: (e["page"], round((e.get("bbox") or [0, 0])[1] / 8), (e.get("bbox") or [0, 0])[0]))
    return {"pages": pages, "elements": els, "diagnostics": diag}


def _kind_of_doc(pages: list[dict]) -> str:
    kinds = {p["kind"] for p in pages}
    if kinds <= {"blank"}:
        return "empty"
    has_scan, has_text = "scanned" in kinds, bool(kinds & {"text", "mixed"})
    return "mixed" if has_scan and has_text else "scanned" if has_scan else "text"


def doc_to_legacy(doc: models.Document) -> dict:
    """The dict shape the original rule-based modules (learn, quiz, practice, tutor, quality) expect."""
    return {"id": doc.id, "name": doc.name, "domain": doc.domain, "pages": doc.pages, "seconds": doc.seconds,
            "demo": doc.is_demo, "diagnostics": doc.diagnostics or {},
            "elements": [{"id": e.id, "page": e.page, "type": e.type, "source": e.source, "rep": e.rep or {},
                          "checks": e.checks or [], "confidence": e.confidence, "status": e.status, "review": e.review,
                          "classification": e.classification or {}, "features": e.features or {}, "role": e.role,
                          "origin": e.origin, "ocr_confidence": e.ocr_confidence, "bbox": e.bbox} for e in doc.elements]}


REVIEW_TYPES = ("equation", "table", "graph", "diagram")


def review_type_for(el: dict) -> str:
    for c in el["checks"]:
        if c["check"] in ("OCR confidence", "OCR") and c["status"] in ("WARNING", "FAILED"):
            return "ocr"
    return el["type"] if el["type"] in REVIEW_TYPES else "accessibility_description"


def persist(db: Session, doc: models.Document, result: dict, started: float):
    """Write pages/elements/concepts/review items for a processed document."""
    doc.pages_rel = [models.DocumentPage(**p) for p in result["pages"]]
    doc.pdf_type = _kind_of_doc(result["pages"])
    alltext = " ".join(e["source"] for e in result["elements"]).lower()
    doc.domain = (max(pipeline.DOMAINS, key=lambda d: sum(w in alltext for w in pipeline.DOMAINS[d].split()))
                  if alltext.strip() else "general_science")
    doc.elements = [models.ContentElement(
        id=e["id"], document_id=doc.id, page=e["page"], ordinal=i, type=e["type"], role=e.get("role"), origin=e.get("origin", "text"),
        source=e["source"], rep=e["rep"], checks=e["checks"], confidence=e["confidence"], ocr_confidence=e.get("ocr_confidence"),
        status=e["status"], review=e["review"], classification=e.get("classification") or {}, features=e.get("features") or {},
        bbox=e.get("bbox")) for i, e in enumerate(result["elements"])]
    doc.diagnostics = result["diagnostics"]
    db.flush()
    _extract_concepts(db, doc)
    for el in doc.elements:
        if el.status == "REVIEW":
            first_bad = next((c for c in el.checks if c["status"] in ("WARNING", "FAILED")), None)
            db.add(models.ReviewItem(document_id=doc.id, element_id=el.id, page=el.page,
                                     review_type=review_type_for({"type": el.type, "checks": el.checks}),
                                     reason=(f"{first_bad['check']}: {first_bad.get('detail', '')}" if first_bad else "Flagged for review")[:500],
                                     original={"source": el.source, "rep": el.rep}))
    doc.seconds = round(time.time() - started, 2)
    db.commit()


def _extract_concepts(db: Session, doc: models.Document):
    legacy = doc_to_legacy(doc)
    names: list[str] = []
    try:
        lesson = learn.build_lesson(legacy)
        names = [c["name"] for c in lesson.get("concepts", []) if c.get("name")][:12]
        topic = lesson.get("topic")
        if topic and topic not in names:
            names.insert(0, topic)
    except Exception as exc:
        log_event(db, "warning", "concepts", "concept extraction failed", {"doc": doc.id, "error": type(exc).__name__})
    if not names:
        names = [doc.name.rsplit(".", 1)[0][:100]]
    rows = {}
    for n in dict.fromkeys(names):
        c = models.Concept(name=n[:120], domain=doc.domain, document_id=doc.id, course_id=doc.course_id)
        db.add(c); rows[n.lower()] = c
    db.flush()
    for el in doc.elements:
        low = (el.source or "").lower()
        hit = next((c for k, c in rows.items() if k in low), None)
        if hit:
            el.concept_id = hit.id


def process_document(doc_id: str):
    """Background task entry point. Uses its own DB session; records errors instead of raising."""
    from ..db import SessionLocal
    db = SessionLocal()
    try:
        doc = db.get(models.Document, doc_id)
        started = time.time()
        try:
            _set_stage(db, doc, "validating")
            data = Path(doc.stored_path).read_bytes()
            validate_upload(data, doc.name)
            pdf = pymupdf.open(stream=data, filetype="pdf")
            doc.pages = pdf.page_count
            result = extract(pdf, doc.id, progress=lambda s: _set_stage(db, doc, s))
            if all(p["kind"] == "blank" for p in result["pages"]):
                raise UploadError("The PDF has no selectable text and no page images, so there is nothing to process.")
            _set_stage(db, doc, "understanding")
            persist(db, doc, result, started)
            _set_stage(db, doc, "verifying")
            from . import scoring
            scoring.build_report(db, doc)
            _set_stage(db, doc, "processed")
            if (doc.diagnostics or {}).get("ocr_failed_pages"):
                log_event(db, "warning", "ocr", "OCR problem during processing", {"doc": doc.id, "note": doc.diagnostics.get("ocr_note")})
        except UploadError as exc:
            db.rollback(); doc = db.get(models.Document, doc_id)
            doc.status, doc.stage, doc.error = "failed", "failed", str(exc)
            db.commit()
            log_event(db, "warning", "processing", "document rejected", {"doc": doc_id, "error": str(exc)})
        except Exception as exc:
            db.rollback(); doc = db.get(models.Document, doc_id)
            doc.status, doc.stage = "failed", "failed"
            doc.error = "The document could not be processed. The technical details were logged for administrators."
            db.commit()
            log_event(db, "error", "processing", "unexpected processing failure", {"doc": doc_id, "error": f"{type(exc).__name__}: {exc}"[:500]})
    finally:
        db.close()


def create_document(db: Session, data: bytes, name: str, owner_id: int | None, course_id: int | None = None, demo=False) -> models.Document:
    """Validate, store safely, and create the Document row (processing runs separately)."""
    pages = validate_upload(data, name)
    doc_id = uuid.uuid4().hex[:10]
    folder = settings.upload_dir / doc_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "source.pdf"           # server-chosen filename: user input never forms a path
    path.write_bytes(data)
    doc = models.Document(id=doc_id, owner_id=owner_id, course_id=course_id, name=safe_filename(name), status="uploaded", stage="uploaded",
                          pages=pages, size_bytes=len(data), stored_path=str(path), is_demo=demo)
    db.add(doc); db.commit()
    return doc
