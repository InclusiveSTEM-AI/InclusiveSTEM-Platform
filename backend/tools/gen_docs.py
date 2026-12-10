"""Regenerate docs/api.md and docs/database.md from the code (so they cannot drift).   python tools/gen_docs.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
DOCS = Path(__file__).resolve().parents[2] / "docs"


def access(path: str, method: str) -> str:
    if path in ("/api/health", "/api/auth/signup", "/api/auth/login"):
        return "public"
    if path.startswith("/api/admin"):
        return "admin"
    if path.startswith("/api/review"):
        return "reviewer, admin"
    if path.startswith("/api/teacher"):
        return "teacher, admin"
    if path.startswith("/api/research"):
        return "admin" if method in ("POST", "DELETE") else "admin, teacher, reviewer"
    if path.startswith("/api/student") or path.startswith("/api/practice") or path.startswith("/api/accessibility"):
        return "signed in (own data)"
    return "signed in (document-scoped)"


def api_md() -> str:
    import main
    rows = []
    for r in main.app.routes:
        if getattr(r, "path", "").startswith("/api"):
            for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                doc = (r.endpoint.__doc__ or "").strip().splitlines()
                rows.append((r.path, m, access(r.path, m), doc[0] if doc else r.endpoint.__name__.replace("_", " ")))
    rows.sort()
    out = ["# API reference", "",
           "Generated from the code by `python backend/tools/gen_docs.py`. Interactive docs: `http://localhost:8000/docs` while the backend runs.", "",
           "## Authentication", "",
           "Send `Authorization: Bearer <token>` (returned by `POST /api/auth/login` or `/signup`). Permissions are enforced on the server for every call; "
           "the role is read from the database, not from the token. Binary downloads (images, audio, exports) are fetched with the same header.", "",
           "Errors are JSON `{\"detail\": \"human-readable message\"}`; technical detail is written to the system-event log (visible to admins), never returned. "
           "Typical statuses: 401 not signed in, 403 role not allowed, 404 not found *or not yours*, 409 document not ready, 422 invalid input, 503 optional model unavailable (with setup help).", "",
           "## Access column", "",
           "*signed in (own data)*: you only ever see your own records. *signed in (document-scoped)*: you need access to the document (owner, enrolled in its course, a demo document, or reviewer/admin).", "",
           "| Method | Path | Access | Purpose |", "|---|---|---|---|"]
    out += [f"| {m} | `{p}` | {a} | {d} |" for p, m, a, d in rows]
    out += ["", "## Processing stages", "", "`GET /api/documents/{id}/status` reports `stage`, one of: `uploaded, validating, detecting_type, extracting, classifying, understanding, verifying, scoring, processed` (or `failed` with a user-facing `error`).", ""]
    return "\n".join(out)


def db_md() -> str:
    from inclusive import models  # noqa: F401
    from inclusive.db import Base
    out = ["# Database schema", "",
           "Generated from the SQLAlchemy models (`backend/inclusive/models.py`) by `python backend/tools/gen_docs.py`. "
           "SQLite is used for development (`data/inclusivestem.db`); set `DATABASE_URL` for PostgreSQL. Tables are created at start-up (`init_db`); "
           "there is no migration tool yet, so schema changes need a new database or a manual migration (see Limitations in the README).", "",
           "JSON columns are used only for free-form payloads (a model's structured output, a list of checks, the selected accessibility needs). Everything queried or aggregated is a real column.", ""]
    for t in Base.metadata.sorted_tables:
        out += [f"## `{t.name}`", "", "| Column | Type | Notes |", "|---|---|---|"]
        for c in t.columns:
            notes = []
            if c.primary_key: notes.append("primary key")
            if c.foreign_keys: notes.append("FK → " + ", ".join(f"`{f.target_fullname}`" for f in c.foreign_keys))
            if c.unique: notes.append("unique")
            if c.index: notes.append("indexed")
            if not c.nullable and not c.primary_key: notes.append("required")
            out.append(f"| `{c.name}` | {c.type} | {', '.join(notes)} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    (DOCS / "api.md").write_text(api_md(), encoding="utf-8")
    (DOCS / "database.md").write_text(db_md(), encoding="utf-8")
    print("wrote docs/api.md and docs/database.md")
