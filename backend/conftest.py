import io
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    """Isolated data dir + database + fast password hashing + no external model services."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PASSWORD_HASH_ITERATIONS", "1000")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-unit-tests-only-0123456789")
    monkeypatch.setenv("OCR_ENGINE", "tesseract")
    for k in ("LLM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_BASE_URL", "VISION_MODEL", "EMBEDDING_MODEL", "ADMIN_EMAIL", "ADMIN_PASSWORD", "SEED_DEMO"):
        monkeypatch.delenv(k, raising=False)
    from inclusive import db
    from inclusive.providers import embedding, vision
    db.configure(f"sqlite:///{tmp_path / 'test.db'}")
    embedding.reset()
    vision._CACHE.update(t=0.0)
    from inclusive.security import throttle
    throttle.fails.clear()
    yield tmp_path


@pytest.fixture()
def client(app_env):
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as c:
        yield c


PASSWORD = "Test-Pass-123"


@pytest.fixture()
def make_user(client):
    """make_user(role) -> auth headers. Non-student roles are created directly in the DB (admin-assigned)."""
    from inclusive import models
    from inclusive.db import SessionLocal
    from inclusive.security import hash_password
    counter = {"n": 0}

    def _make(role="student", email=None):
        counter["n"] += 1
        email = email or f"{role}{counter['n']}@test.example"
        if role == "student":
            r = client.post("/api/auth/signup", json={"email": email, "password": PASSWORD, "display_name": f"Test {role}"})
            assert r.status_code == 201, r.text
        else:
            db = SessionLocal()
            u = models.User(email=email, display_name=f"Test {role}", password_hash=hash_password(PASSWORD), role=role)
            u.profile = models.AccessibilityProfile(needs=[], preferences={})
            db.add(u); db.commit(); db.close()
        r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        h = {"Authorization": "Bearer " + r.json()["token"]}
        return h
    return _make


def sample_pdf(name="physics_ohms_law"):
    p = Path(__file__).parent.parent / "data" / "sample_pdfs" / f"{name}.pdf"
    if not p.exists():
        pytest.skip("sample PDFs missing: run `python make_sample.py` in backend/")
    return p.read_bytes()


def scanned_pdf_from(data: bytes, dpi=200) -> bytes:
    """Rasterise every page of a PDF into an image-only PDF (a genuine 'scanned' document)."""
    import pymupdf
    src, out = pymupdf.open(stream=data, filetype="pdf"), pymupdf.open()
    for page in src:
        png = page.get_pixmap(dpi=dpi).tobytes("png")
        np_ = out.new_page(width=page.rect.width, height=page.rect.height)
        np_.insert_image(np_.rect, stream=png)
    return out.tobytes()


def upload(client, headers, data, name="doc.pdf", **form):
    r = client.post("/api/documents", files={"file": (name, io.BytesIO(data), "application/pdf")}, data=form, headers=headers)
    return r


@pytest.fixture()
def processed_doc(client, make_user):
    """A processed sample document owned by a fresh student."""
    h = make_user("student")
    r = upload(client, h, sample_pdf(), "physics_ohms_law.pdf")
    assert r.status_code == 202, r.text
    doc = client.get(f"/api/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "processed", doc
    return h, doc
