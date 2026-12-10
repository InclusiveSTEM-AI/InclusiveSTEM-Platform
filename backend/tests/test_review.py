import pytest
from conftest import sample_pdf, upload


@pytest.fixture()
def flagged(client, make_user):
    """A document with a deliberately false numeric equation so the pipeline must flag it."""
    import pymupdf
    pdf = pymupdf.open(); pg = pdf.new_page()
    pg.insert_text((72, 80), "Worked check of arithmetic in the lesson text.", fontsize=11)
    pg.insert_text((72, 120), "2 + 3 = 6", fontsize=11)
    pg.insert_text((72, 160), "V = I * R", fontsize=11)
    s = make_user("student")
    d = upload(client, s, pdf.tobytes()).json()["id"]
    return s, d


def test_flagged_content_enters_queue_with_reason(client, flagged, make_user):
    s, d = flagged
    rv = make_user("reviewer")
    q = client.get("/api/review/queue", params={"document_id": d}, headers=rv).json()
    assert len(q) == 1 and q[0]["review_type"] == "equation" and "not equal" in q[0]["reason"] or "FAILED" in str(q[0]["element"]["checks"])
    assert q[0]["status"] == "pending" and q[0]["original"]["source"].startswith("2 + 3")


def test_approve_edit_unresolved_and_audit_trail(client, flagged, make_user):
    s, d = flagged
    rv = make_user("reviewer")
    item = client.get("/api/review/queue", params={"document_id": d}, headers=rv).json()[0]
    # edit requires content
    assert client.post(f"/api/review/items/{item['id']}/action", json={"action": "edit"}, headers=rv).status_code == 422
    r = client.post(f"/api/review/items/{item['id']}/action", json={"action": "edit", "source": "2 + 3 = 5", "note": "source misread"}, headers=rv).json()
    assert r["status"] == "edited" and r["corrected"]["source"] == "2 + 3 = 5" and r["reviewer_id"] and r["resolved_at"]
    hist = client.get(f"/api/review/items/{item['id']}", headers=rv).json()["history"]
    assert hist[0]["action"] == "edit" and hist[0]["before"]["source"] == "2 + 3 = 6" and hist[0]["after"]["source"] == "2 + 3 = 5"
    # element changed for students too
    els = client.get(f"/api/documents/{d}", headers=s).json()["elements"]
    assert any(e["source"] == "2 + 3 = 5" and e["review"] == "edited" for e in els)
    assert client.post(f"/api/review/items/{item['id']}/action", json={"action": "unresolved"}, headers=rv).json()["status"] == "unresolved"
    assert client.post(f"/api/review/items/{item['id']}/action", json={"action": "approve"}, headers=rv).json()["status"] == "approved"
    assert len(client.get(f"/api/review/items/{item['id']}", headers=rv).json()["history"]) == 3
    assert client.post(f"/api/review/items/{item['id']}/action", json={"action": "bogus"}, headers=rv).status_code == 422


def test_regenerate_reruns_conversion(client, flagged, make_user):
    s, d = flagged
    rv = make_user("reviewer")
    item = client.get("/api/review/queue", params={"document_id": d}, headers=rv).json()[0]
    r = client.post(f"/api/review/items/{item['id']}/action", json={"action": "regenerate"}, headers=rv).json()
    assert r["status"] == "pending"                                   # still needs a human decision
    assert r["element"]["rep"]["verification"]["engine"] == "sympy"


def test_human_correction_rate_and_score_update(client, flagged, make_user):
    s, d = flagged
    rv = make_user("reviewer")
    before = client.get(f"/api/documents/{d}/report", headers=s).json()["score"]["components"]["verification"]
    item = client.get("/api/review/queue", params={"document_id": d}, headers=rv).json()[0]
    assert client.get("/api/review/stats", headers=rv).json()["human_correction_rate"] is None     # nothing reviewed yet: no number
    client.post(f"/api/review/items/{item['id']}/action", json={"action": "edit", "source": "2 + 3 = 5"}, headers=rv)
    st = client.get("/api/review/stats", headers=rv).json()
    assert st["human_correction_rate"] == 1.0 and st["resolved"] == 1
    after = client.get(f"/api/documents/{d}/report", headers=s).json()["score"]["components"]["verification"]
    assert after > before


def test_students_cannot_use_reviewer_endpoints(client, flagged):
    s, d = flagged
    assert client.get("/api/review/queue", headers=s).status_code == 403
    assert client.post("/api/review/items/1/action", json={"action": "approve"}, headers=s).status_code == 403
