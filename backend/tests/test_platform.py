import io

import pytest
from conftest import sample_pdf, upload


def course_setup(client, make_user, share=False):
    teacher = make_user("teacher")
    student = make_user("student")
    cid = client.post("/api/teacher/courses", json={"title": "Physics 101"}, headers=teacher).json()["id"]
    me = client.get("/api/auth/me", headers=student).json()
    client.post(f"/api/teacher/courses/{cid}/enroll", json={"email": me["email"]}, headers=teacher)
    client.put("/api/accessibility/profile", json={"needs": ["low_vision", "dyslexia_bogus"[:0] or "simplified_language"], "share_with_teachers": share}, headers=student)
    r = upload(client, teacher, sample_pdf(), "physics.pdf", course_id=str(cid))
    return teacher, student, cid, r.json()["id"], me


def test_course_documents_visible_to_enrolled_students_only(client, make_user):
    teacher, student, cid, doc_id, _ = course_setup(client, make_user)
    assert client.get(f"/api/documents/{doc_id}", headers=student).status_code == 200
    assert client.get(f"/api/documents/{doc_id}", headers=make_user("student")).status_code == 404
    assert client.get(f"/api/documents/{doc_id}", headers=make_user("teacher")).status_code == 404     # other teacher
    assert upload(client, student, sample_pdf(), course_id=str(cid)).status_code == 403                 # students cannot add to courses


def test_teacher_cannot_touch_other_teachers_course(client, make_user):
    teacher, _, cid, _, _ = course_setup(client, make_user)
    other = make_user("teacher")
    for path in ("overview", "topics", "students", "assignments"):
        assert client.get(f"/api/teacher/courses/{cid}/{path}", headers=other).status_code == 404
    assert client.post(f"/api/teacher/courses/{cid}/assignments", json={"kind": "practice"}, headers=other).status_code == 404
    assert client.get(f"/api/teacher/courses/{cid}/overview", headers=make_user("admin")).status_code == 200


def test_class_analytics_come_from_real_attempts(client, make_user):
    teacher, student, cid, doc_id, me = course_setup(client, make_user)
    ov = client.get(f"/api/teacher/courses/{cid}/overview", headers=teacher).json()
    assert ov["students"] == 1 and ov["average_accuracy"] is None and ov["answered"] == 0       # no activity -> no invented accuracy
    qs = client.get(f"/api/practice/{doc_id}", params={"count": 6, "difficulty": "beginner"}, headers=student).json()["questions"]
    from inclusive import models
    from inclusive.db import SessionLocal
    db = SessionLocal()
    for q in qs[:4]:
        row = db.get(models.Question, q["id"])
        wrong = {"chosen": (row.options.index(row.correct_answer) + 1) % len(row.options)} if row.options else {"text": "zzz"}
        client.post("/api/practice/attempt", json={"question_id": q["id"], **wrong}, headers=student)
    db.close()
    ov = client.get(f"/api/teacher/courses/{cid}/overview", headers=teacher).json()
    assert ov["answered"] == 4 and ov["average_accuracy"] == 0.0 and ov["active_learners_7d"] == 1
    topics = client.get(f"/api/teacher/courses/{cid}/topics", headers=teacher).json()
    assert topics["most_difficult"] and topics["common_mistakes"] and topics["common_mistakes"][0]["incorrect_answers"] >= 1
    studs = client.get(f"/api/teacher/courses/{cid}/students", headers=teacher).json()
    assert studs[0]["attempts"] == 4 and studs[0]["accuracy"] == 0.0


def test_accessibility_details_only_shared_with_consent(client, make_user):
    teacher, student, cid, _, me = course_setup(client, make_user, share=False)
    d = client.get(f"/api/teacher/courses/{cid}/students/{me['id']}", headers=teacher).json()
    assert d["accessibility_support"] is None and d["accessibility_note"] == "Not shared by the student."
    assert "accessibility" not in client.get(f"/api/teacher/courses/{cid}/students", headers=teacher).text
    client.put("/api/accessibility/profile", json={"needs": ["simplified_language"], "share_with_teachers": True}, headers=student)
    d = client.get(f"/api/teacher/courses/{cid}/students/{me['id']}", headers=teacher).json()
    assert d["accessibility_support"] == ["simplified_language"]


def test_admin_dashboard_endpoints(client, make_user, processed_doc):
    a = make_user("admin")
    users = client.get("/api/admin/users", headers=a).json()
    assert all("password" not in str(u).lower() for u in users)
    assert all("accessibility_needs_selected" in u and "needs" not in u for u in users)       # admins see counts, not details
    p = client.get("/api/admin/processing", headers=a).json()
    assert p["by_status"]["processed"] == 1 and p["pages_processed"] >= 1 and p["average_seconds"] is not None
    s = client.get("/api/admin/system", headers=a).json()
    assert s["database"]["ok"] and {m["kind"] for m in s["models"]} >= {"ocr", "vision", "text", "embedding", "stt", "tts"}
    assert s["storage"]["uploads_bytes"] > 0 and s["counts"]["documents"] == 1
    assert client.get("/api/admin/documents", headers=a).json()[0]["status"] == "processed"
    cid = client.post("/api/teacher/courses", json={"title": "C"}, headers=a).json()["id"]
    assert client.patch(f"/api/admin/courses/{cid}", json={"title": "Renamed"}, headers=a).status_code == 200
    assert client.delete(f"/api/admin/courses/{cid}", headers=a).status_code == 200


def test_processing_errors_are_logged_and_visible_to_admin(client, make_user):
    import pymupdf
    s, a = make_user("student"), make_user("admin")
    d = pymupdf.open(); d.new_page()
    upload(client, s, d.tobytes())
    errs = client.get("/api/admin/errors", headers=a).json()
    assert any(e["category"] == "processing" for e in errs)


def test_unhandled_errors_do_not_leak_details(client, make_user, monkeypatch):
    from inclusive.routers import student
    def boom(*a, **k): raise RuntimeError("secret internal path /etc/passwd")
    monkeypatch.setattr(student, "mastery_rows_with_state", boom)
    h = make_user("student")
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app, raise_server_exceptions=False)
    r = c.get("/api/student/mastery", headers=h)
    assert r.status_code == 500 and "passwd" not in r.text and "logged" in r.json()["detail"]


def test_research_metrics_do_not_fabricate(client, make_user):
    a = make_user("admin")
    m = client.get("/api/research/metrics", headers=a).json()
    assert m["document_processing"]["documents_processed"] == 0 and m["document_processing"]["average_processing_seconds"] is None
    assert m["content_understanding"]["equations"] == "Evaluation data not available"
    assert m["content_understanding"]["ocr"] == "Evaluation data not available"
    assert m["learning"]["mean_improvement"] == "Evaluation data not available"
    assert m["rag"]["retrieval_accuracy"] == "Evaluation data not available" and m["accessibility"]["human_correction_rate"] is None


def test_research_metrics_use_real_data_and_exclude_demo(client, make_user, processed_doc):
    a = make_user("admin")
    m = client.get("/api/research/metrics", headers=a).json()
    assert m["document_processing"]["documents_processed"] == 1 and m["accessibility"]["elements"] > 0
    h, doc = processed_doc
    client.post("/api/tutor", json={"doc_id": doc["id"], "question": "What does Ohm's law state?"}, headers=h)
    m = client.get("/api/research/metrics", headers=a).json()
    assert m["rag"]["tutor_answers"] == 1 and m["rag"]["groundedness_proxy"] == 1.0 and m["rag"]["source_coverage"] > 0
    # demo documents are excluded unless requested
    s = make_user("student")
    r = client.post("/api/samples/biology_cell", headers=s)
    assert r.status_code == 202
    assert client.get("/api/research/metrics", headers=a).json()["document_processing"]["documents_processed"] == 1
    assert client.get("/api/research/metrics?include_demo=true", headers=a).json()["document_processing"]["documents_processed"] == 2


def test_pre_post_learning_metric_from_attempts(client, make_user, processed_doc):
    a = make_user("admin")
    h, doc = processed_doc
    qs = client.get(f"/api/practice/{doc['id']}", params={"count": 4}, headers=h).json()["questions"]
    for ctx, n in (("pretest", 2), ("posttest", 2)):
        for q in qs[:n]:
            client.post("/api/practice/attempt", json={"question_id": q["id"], "chosen": 0, "text": "x", "context": ctx}, headers=h)
    m = client.get("/api/research/metrics", headers=a).json()["learning"]
    assert m["learners_with_pre_and_post"] == 1 and isinstance(m["pre_test_mean_accuracy"], float) and isinstance(m["mean_improvement"], float)


def test_evaluation_import_shows_up_and_validates(client, make_user):
    a = make_user("admin")
    bad = client.post("/api/research/evaluation/import", json={"results": [{"group": "nonsense", "metric": "x", "value": 1}]}, headers=a)
    assert bad.status_code == 422
    ok = client.post("/api/research/evaluation/import", json={"results": [{"group": "ocr", "metric": "character_accuracy", "value": 0.91, "n": 120, "dataset": "my-scans-v1"}]}, headers=a)
    assert ok.status_code == 201
    m = client.get("/api/research/metrics", headers=a).json()
    assert m["content_understanding"]["ocr"][0]["value"] == 0.91 and m["content_understanding"]["ocr"][0]["dataset"] == "my-scans-v1"
    assert client.delete("/api/research/evaluation?group=ocr", headers=a).json()["deleted"] == 1


def test_voice_endpoints_degrade_honestly(client, make_user, processed_doc, monkeypatch):
    h, doc = processed_doc
    for k in ("PIPER_MODEL", "PIPER_BIN"):
        monkeypatch.delenv(k, raising=False)
    st = client.get("/api/voice/status", headers=h).json()
    assert st["tts"]["available"] is False and "setup" in st["tts"] and st["stt"]["kind"] == "stt"
    r = client.post("/api/voice/speak", json={"text": "hello", "document_id": doc["id"]}, headers=h)
    assert r.status_code == 503 and r.json()["fallback"] == "browser_tts"
    r = client.post("/api/voice/transcribe", files={"audio": ("a.webm", io.BytesIO(b"123"), "audio/webm")}, headers=h)
    assert r.status_code in (503, 500) and "type" in r.json()["detail"].lower()
    assert client.post("/api/voice/transcribe", files={"audio": ("a.webm", io.BytesIO(b""), "audio/webm")}, headers=h).status_code == 422


def test_voice_commands(client, make_user):
    h = make_user("student")
    cases = {"Open dashboard": "open_dashboard", "next question please": "next_question", "read this page": "read_page",
             "make it simpler": "make_simpler", "explain this": "explain_this", "what is voltage": None}
    for text, intent in cases.items():
        assert client.post("/api/voice/command", json={"text": text}, headers=h).json()["intent"] == intent


def test_tts_audio_is_cached_not_regenerated(client, make_user, processed_doc, monkeypatch):
    h, doc = processed_doc
    from inclusive.providers import speech
    calls = {"n": 0}
    monkeypatch.setattr(speech, "tts_status", lambda: speech.Status("tts", "tts", True, "piper"))
    def fake(text):
        calls["n"] += 1
        return b"RIFF....WAVE", {"engine": "piper", "voice": "test", "duration": 1.0}
    monkeypatch.setattr(speech, "synthesize", fake)
    a = client.post("/api/voice/speak", json={"text": "same text", "document_id": doc["id"]}, headers=h).json()
    b = client.post("/api/voice/speak", json={"text": "same text", "document_id": doc["id"]}, headers=h).json()
    assert a["id"] == b["id"] and calls["n"] == 1
    assert client.get(a["url"], headers=h).content.startswith(b"RIFF")
    lib = client.get("/api/audio", headers=h).json()
    assert lib[0]["engine"] == "piper" and lib[0]["voice"] == "test"
    assert client.get(a["url"], headers=make_user("student")).status_code == 404


def test_seed_demo_is_labelled_and_fabricates_no_activity(client, tmp_path):
    from inclusive import models
    from inclusive.db import SessionLocal
    from inclusive.seed import seed_demo
    db = SessionLocal()
    info = seed_demo(db)
    assert all(u.is_demo for u in db.query(models.User).all()) and info["document_id"]
    assert db.query(models.PracticeAttempt).count() == 0 and db.query(models.ConceptMastery).count() == 0
    c = db.get(models.Course, info["course_id"])
    assert c.is_demo and "DEMO" in c.title
    assert db.query(models.Question).count() > 0 and db.query(models.Concept).count() > 0
    db.close()
