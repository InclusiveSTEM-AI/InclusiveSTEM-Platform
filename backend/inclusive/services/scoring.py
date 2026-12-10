"""Accessibility Quality Score and the document accessibility report.

Transparent method (also documented in docs/accessibility.md). Every component is 0-100 and comes from
stored processing results; a component with no evidence is null ("not applicable"), never a made-up number.

  text_extraction = % of non-blank pages that produced at least one text-bearing element
  ocr             = mean engine-reported OCR confidence over scanned pages (a failed/unavailable page counts as 0)
  equations       = % of equation elements whose checks all passed or that a human approved/edited
  tables, graphs, diagrams = same rule for each element type
  verification    = % of all elements that passed automatic checks or were human-resolved

  overall = weighted mean over the components that apply, weights renormalised:
  text .25, ocr .15, equations .15, tables .15, graphs .10, diagrams .10, verification .10
"""
from __future__ import annotations

import html
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models

WEIGHTS = {"text_extraction": .25, "ocr": .15, "equations": .15, "tables": .15, "graphs": .10, "diagrams": .10, "verification": .10}
TYPE_COMPONENT = {"equation": "equations", "table": "tables", "graph": "graphs", "diagram": "diagrams"}
HUMAN_OK = ("approved", "edited")


def _ok(el) -> bool:
    return el.status == "PASS" or el.review in HUMAN_OK


def compute(doc: models.Document) -> dict:
    comps: dict[str, float | None] = {k: None for k in WEIGHTS}
    counts = {k: {"total": 0, "ok": 0} for k in WEIGHTS}
    live = [p for p in doc.pages_rel if p.kind != "blank"]
    if live:
        with_text = {e.page for e in doc.elements if e.type != "image" and (e.source or "").strip()}
        counts["text_extraction"] = {"total": len(live), "ok": sum(p.page_number in with_text for p in live)}
        comps["text_extraction"] = round(100 * counts["text_extraction"]["ok"] / len(live), 1)
    scanned = [p for p in doc.pages_rel if p.kind == "scanned"]
    if scanned:
        vals = [(p.ocr_confidence or 0.0) if p.ocr_status == "done" else 0.0 for p in scanned]
        comps["ocr"] = round(sum(vals) / len(vals), 1)
        counts["ocr"] = {"total": len(scanned), "ok": sum(p.ocr_status == "done" for p in scanned)}
    for e in doc.elements:
        comp = TYPE_COMPONENT.get(e.type)
        if comp:
            counts[comp]["total"] += 1; counts[comp]["ok"] += _ok(e)
    for k in TYPE_COMPONENT.values():
        if counts[k]["total"]:
            comps[k] = round(100 * counts[k]["ok"] / counts[k]["total"], 1)
    if doc.elements:
        counts["verification"] = {"total": len(doc.elements), "ok": sum(_ok(e) for e in doc.elements)}
        comps["verification"] = round(100 * counts["verification"]["ok"] / len(doc.elements), 1)
    used = {k: v for k, v in comps.items() if v is not None}
    wsum = sum(WEIGHTS[k] for k in used)
    overall = round(sum(WEIGHTS[k] * v for k, v in used.items()) / wsum, 1) if wsum else None
    return {"overall": overall, "components": comps, "evidence": counts, "weights": WEIGHTS}


def build_report(db: Session, doc: models.Document) -> dict:
    score = compute(doc)
    types = Counter(e.type for e in doc.elements)
    checks = Counter(c["status"] for e in doc.elements for c in e.checks)
    by_type: dict[str, list[float]] = {}
    for e in doc.elements:
        by_type.setdefault(e.type, []).append(e.confidence)
    ocr_pages = [p for p in doc.pages_rel if p.kind == "scanned"]
    pending = [e for e in doc.elements if e.status == "REVIEW" and e.review == "pending"]
    report = {
        "document": {"id": doc.id, "name": doc.name, "pages": doc.pages, "pdf_type": doc.pdf_type, "domain": doc.domain,
                     "processing_seconds": doc.seconds, "demo": doc.is_demo},
        "extracted_text_characters": sum(len(e.source or "") for e in doc.elements if e.type != "image"),
        "ocr": {"required_pages": [p.page_number for p in ocr_pages],
                "completed_pages": [p.page_number for p in ocr_pages if p.ocr_status == "done"],
                "failed_or_unavailable_pages": [p.page_number for p in ocr_pages if p.ocr_status != "done"],
                "engine": (doc.diagnostics or {}).get("ocr_engine"),
                "mean_confidence": (round(sum(p.ocr_confidence for p in ocr_pages if p.ocr_confidence is not None)
                                          / max(1, sum(p.ocr_confidence is not None for p in ocr_pages)), 1) if ocr_pages else None)},
        "detected": {"equations": types.get("equation", 0), "tables": types.get("table", 0), "graphs": types.get("graph", 0),
                     "diagrams": types.get("diagram", 0), "images_without_description": types.get("image", 0),
                     "text_blocks": types.get("text", 0)},
        "verification": {"checks": dict(checks), "elements_passed": sum(e.status == "PASS" for e in doc.elements),
                         "elements_flagged": sum(e.status == "REVIEW" for e in doc.elements),
                         "human_resolved": sum(e.review in HUMAN_OK for e in doc.elements)},
        "needs_human_review": [{"element_id": e.id, "page": e.page, "type": e.type,
                                "reason": next((f"{c['check']}: {c.get('detail', '')}" for c in e.checks if c["status"] in ("WARNING", "FAILED")), "")}
                               for e in pending],
        "confidence": {t: round(sum(v) / len(v), 2) for t, v in by_type.items()},
        "confidence_note": "Element confidence is the share of automatic checks passed (a heuristic), not a calibrated probability. OCR confidence is the engine's own estimate.",
        "score": score,
        "score_method": "See docs/accessibility.md. Components without evidence are null and excluded from the weighted mean.",
    }
    row = db.scalar(select(models.AccessibilityReport).where(models.AccessibilityReport.document_id == doc.id))
    if row:
        row.data, row.overall_score = report, score["overall"]
    else:
        db.add(models.AccessibilityReport(document_id=doc.id, data=report, overall_score=score["overall"]))
    db.commit()
    return report


def report_html(r: dict) -> str:
    e = html.escape
    d, s = r["document"], r["score"]
    rows = "".join(f"<tr><th scope='row'>{e(k.replace('_', ' ').title())}</th><td>{'n/a' if v is None else v}</td></tr>" for k, v in s["components"].items())
    review = "".join(f"<li>Page {i['page']}, {e(i['type'])} ({e(i['element_id'])}): {e(i['reason'])}</li>" for i in r["needs_human_review"]) or "<li>None</li>"
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Accessibility report</title></head><body>"
            f"<h1>Accessibility report: {e(d['name'])}</h1><p>InclusiveSTEM AI. {d['pages']} pages, PDF type {e(d['pdf_type'])}.</p>"
            f"<h2>Accessibility Quality Score: {'n/a' if s['overall'] is None else str(s['overall']) + '/100'}</h2>"
            f"<table><caption>Score breakdown</caption><thead><tr><th scope='col'>Component</th><th scope='col'>Score</th></tr></thead><tbody>{rows}</tbody></table>"
            f"<h2>Detected content</h2><p>{', '.join(f'{k}: {v}' for k, v in r['detected'].items())}</p>"
            f"<h2>Items needing human review</h2><ul>{review}</ul><p>{e(r['confidence_note'])}</p></body></html>")
