import io

import pymupdf
import pytest

from conftest import sample_pdf, scanned_pdf_from, upload
from inclusive.services import ingest


def test_upload_validation_errors(client, make_user, monkeypatch):
    h = make_user("student")
    assert upload(client, h, b"", "a.pdf").status_code == 422
    assert upload(client, h, b"hello world", "a.pdf").status_code == 422                 # no PDF header
    assert upload(client, h, b"%PDF-1.4 garbage", "a.pdf").status_code == 422             # corrupt
    assert upload(client, h, sample_pdf(), "a.txt").status_code == 422                    # wrong extension
    monkeypatch.setenv("MAX_UPLOAD_MB", "0")
    assert upload(client, h, sample_pdf(), "a.pdf").status_code == 413


def test_password_protected_pdf_rejected(client, make_user):
    doc = pymupdf.open(); doc.new_page().insert_text((72, 72), "secret text goes here for the test")
    enc = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    r = upload(client, make_user("student"), enc)
    assert r.status_code == 422 and "password" in r.json()["detail"].lower()


def test_blank_pdf_fails_with_clear_message(client, make_user):
    h = make_user("student")
    d = pymupdf.open(); d.new_page()
    r = upload(client, h, d.tobytes())
    assert r.status_code == 202
    doc = client.get(f"/api/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "failed" and "nothing to process" in doc["error"]
    # features that need content refuse politely instead of crashing
    assert client.get(f"/api/learn/{doc['id']}", headers=h).status_code == 409


def test_text_pdf_pipeline_end_to_end(processed_doc):
    h, doc = processed_doc
    assert doc["pdf_type"] == "text" and doc["pages"] >= 1
    kinds = {e["type"] for e in doc["elements"]}
    assert {"text", "equation", "table", "graph", "diagram"} <= kinds
    assert all(p["ocr_status"] == "not_needed" for p in doc["pages_info"])
    eq = next(e for e in doc["elements"] if e["type"] == "equation")
    assert eq["rep"]["verification"]["engine"] == "sympy" and "I" in eq["rep"]["rearranged"]
    graph = next(e for e in doc["elements"] if e["type"] == "graph")
    assert graph["rep"]["analysis"]["ok"] and graph["rep"]["analysis"]["proportional"]


def test_stage_is_tracked_and_final(client, processed_doc):
    h, doc = processed_doc
    s = client.get(f"/api/documents/{doc['id']}/status", headers=h).json()
    assert s["status"] == "processed" and s["stage"] == "processed" and "extracting" in s["stages"]


def test_page_kind_detection():
    vis = {"image_coverage": 0.0}
    assert ingest.page_kind(500, vis) == "text"
    assert ingest.page_kind(5, {"image_coverage": 0.9}) == "scanned"
    assert ingest.page_kind(5, vis) == "blank"
    assert ingest.page_kind(100, {"image_coverage": 0.9}) == "mixed"


def test_scanned_pdf_is_ocr_routed_and_extracted(client, make_user):
    from inclusive.providers import ocr
    if not ocr.TesseractOCR().status().available:
        pytest.skip("tesseract not installed")
    h = make_user("student")
    r = upload(client, h, scanned_pdf_from(sample_pdf()), "scan.pdf")
    doc = client.get(f"/api/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "processed" and doc["pdf_type"] == "scanned"
    p = doc["pages_info"][0]
    assert p["ocr_status"] == "done" and p["ocr_engine"] == "tesseract" and p["ocr_confidence"] > 50
    text = " ".join(e["source"] for e in doc["elements"]).lower()
    assert "ohm" in text and "voltage" in text
    assert all(e["origin"] == "ocr" and e["ocr_confidence"] is not None for e in doc["elements"] if e["type"] != "image")
    assert doc["diagnostics"]["ocr_needed"] is True
    rep = client.get(f"/api/documents/{doc['id']}/report", headers=h).json()
    assert rep["ocr"]["required_pages"] == [1] and rep["score"]["components"]["ocr"] > 50


def test_ocr_unavailable_is_reported_honestly(client, make_user, monkeypatch):
    from inclusive.providers import ocr
    from inclusive.providers.base import ProviderUnavailable

    class Broken(ocr.OCRProvider):
        engine = "broken"
        def status(self): return ocr.Status("ocr", "ocr", False, "broken", "not installed", "pip install x")
        def recognize(self, png): raise ProviderUnavailable("not installed. pip install x")
    monkeypatch.setattr(ocr, "get_ocr", lambda: Broken())
    h = make_user("student"); rv = make_user("reviewer")
    r = upload(client, h, scanned_pdf_from(sample_pdf()), "scan.pdf")
    doc = client.get(f"/api/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "processed"                       # keeps working, but never pretends
    assert doc["pages_info"][0]["ocr_status"] == "unavailable"
    assert not any(e["origin"] == "ocr" and e["source"].lower().startswith("ohm") for e in doc["elements"])
    assert doc["elements"][0]["status"] == "REVIEW"
    rep = client.get(f"/api/documents/{doc['id']}/report", headers=h).json()
    assert rep["score"]["components"]["ocr"] == 0.0 and rep["ocr"]["failed_or_unavailable_pages"] == [1]
    q = client.get("/api/review/queue", headers=rv).json()
    assert any(i["document_id"] == doc["id"] and i["review_type"] == "ocr" for i in q)


def test_low_ocr_confidence_flags_review():
    el = ingest.make_element("d", 1, 1, "text", "some words", origin="ocr", ocr_conf=40.0)
    assert el["status"] == "REVIEW" and any(c["check"] == "OCR confidence" and c["status"] == "WARNING" for c in el["checks"])
    ok = ingest.make_element("d", 1, 1, "text", "some words", origin="ocr", ocr_conf=95.0)
    assert ok["status"] == "PASS"


def test_native_table_extraction_from_ruled_table(client, make_user):
    doc = pymupdf.open(); pg = doc.new_page()
    pg.insert_text((72, 60), "Measured values for the experiment are listed in the table below.", fontsize=11)
    x0, y0, cw, rh = 72, 100, 100, 24
    rows = [["Voltage", "Current", "Resistance"], ["2", "0.2", "10"], ["4", "0.4", "10"], ["6", "0.6", "10"]]
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            r = pymupdf.Rect(x0 + j * cw, y0 + i * rh, x0 + (j + 1) * cw, y0 + (i + 1) * rh)
            pg.draw_rect(r, color=(0, 0, 0), width=0.8)
            pg.insert_text((r.x0 + 6, r.y0 + 16), cell, fontsize=10)
    h = make_user("student")
    r = upload(client, h, doc.tobytes())
    d = client.get(f"/api/documents/{r.json()['id']}", headers=h).json()
    t = next(e for e in d["elements"] if e["type"] == "table")
    assert t["rep"]["table"][0] == ["Voltage", "Current", "Resistance"] and len(t["rep"]["table"]) == 4
    assert t["classification"]["method"] == "pymupdf-find_tables"
    assert "increases" in t["rep"]["summary"]
    csv = client.get(f"/api/documents/{d['id']}/elements/{t['id']}/table?format=csv", headers=h)
    assert csv.status_code == 200 and "Voltage,Current,Resistance" in csv.text
    html = client.get(f"/api/documents/{d['id']}/elements/{t['id']}/table?format=html", headers=h).text
    assert '<th scope="col">Voltage</th>' in html


def test_figure_without_vision_model_is_flagged_not_described(client, make_user):
    doc = pymupdf.open(); pg = doc.new_page()
    pg.insert_text((72, 60), "A figure follows with experimental results for the class.", fontsize=11)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 150), False); pix.set_rect(pix.irect, (200, 60, 60))
    pg.insert_image(pymupdf.Rect(72, 100, 372, 325), stream=pix.tobytes("png"))
    h = make_user("student")
    d = client.get(f"/api/documents/{upload(client, h, doc.tobytes()).json()['id']}", headers=h).json()
    img = next(e for e in d["elements"] if e["type"] == "image")
    assert img["status"] == "REVIEW" and "No automatic description" in img["rep"]["short"]
    assert img["origin"] == "vision" and img["bbox"]
    assert client.get(f"/api/documents/{d['id']}/elements/{img['id']}/image", headers=h).headers["content-type"] == "image/png"


def test_report_score_is_transparent_and_exportable(client, processed_doc):
    h, doc = processed_doc
    rep = client.get(f"/api/documents/{doc['id']}/report", headers=h).json()
    s = rep["score"]
    used = {k: v for k, v in s["components"].items() if v is not None}
    expected = sum(s["weights"][k] * v for k, v in used.items()) / sum(s["weights"][k] for k in used)
    assert s["overall"] == pytest.approx(expected, abs=0.06)
    assert s["components"]["ocr"] is None                       # no scanned pages -> not applicable, not invented
    assert rep["detected"]["equations"] >= 1
    html = client.get(f"/api/documents/{doc['id']}/report?format=html", headers=h)
    assert "Accessibility Quality Score" in html.text and "attachment" in html.headers["content-disposition"]
    assert client.get(f"/api/documents/{doc['id']}/report?format=download", headers=h).json()["document"]["id"] == doc["id"]


def test_delete_document_owner_only(client, make_user):
    s1, s2 = make_user("student"), make_user("student")
    d = upload(client, s1, sample_pdf()).json()["id"]
    assert client.delete(f"/api/documents/{d}", headers=s2).status_code == 404
    assert client.delete(f"/api/documents/{d}", headers=s1).status_code == 200
    assert client.get(f"/api/documents/{d}", headers=s1).status_code == 404


def test_equation_and_classification_in_pipeline():
    el = ingest.make_element("d", 1, 1, "equation", "2 + 3 = 6")
    assert el["status"] == "REVIEW" and any(c["status"] == "FAILED" for c in el["checks"])
    ok = ingest.make_element("d", 1, 1, "equation", "V = I * R")
    assert ok["status"] == "PASS" and ok["rep"]["latex"] == "V = I R"
    import pipeline
    assert pipeline.classify("V = I * R") == "equation"
    assert pipeline.classify("Figure 1: Graph of Current vs Voltage") == "graph"
