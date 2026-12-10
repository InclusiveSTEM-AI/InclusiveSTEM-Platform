"""InclusiveSTEM AI API application."""
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

import content_classifier
from inclusive import APP_NAME, FULL_TITLE, TAGLINE, VERSION
from inclusive.config import env_bool, settings
from inclusive.db import SessionLocal, init_db
from inclusive.deps import current_user
from inclusive.providers import registry
from inclusive.routers import (math_ocr, accessibility, admin, auth, documents, practice, research, review, student, teacher, tutor, voice)
from inclusive.seed import bootstrap_admin, ensure_roles, seed_demo
from inclusive.services.events import log_event

log = logging.getLogger("inclusivestem")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        ensure_roles(db)
        made = bootstrap_admin(db)
        if made:
            log.info("bootstrap admin created: %s", made)
        if env_bool("SEED_DEMO", False):
            seed_demo(db)
    finally:
        db.close()
    yield


app = FastAPI(title=APP_NAME, version=VERSION, description=FULL_TITLE, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"], allow_credentials=False)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    body = detail if isinstance(detail, dict) else {"detail": detail}
    if isinstance(detail, dict):
        body = {"detail": detail.get("message", "Request failed."), **detail}
    return JSONResponse(body, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    return JSONResponse({"detail": f"Please check your input{': ' + field if field else ''}. {first.get('msg', '')}".strip()}, status_code=422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    db = SessionLocal()
    try:
        log_event(db, "error", "api", f"unhandled error on {request.method} {request.url.path}", {"error": f"{type(exc).__name__}: {exc}"[:500]})
    finally:
        db.close()
    return JSONResponse({"detail": "Something went wrong on the server. The problem has been logged. Please try again."}, status_code=500)


for r in (auth.router, accessibility.router, documents.router, practice.router, student.router, tutor.router, review.router,
          teacher.router, admin.router, research.router, voice.router, math_ocr.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    """Public, minimal. Detailed model/system status requires an admin (GET /api/admin/system)."""
    return {"status": "ok", "app": APP_NAME, "tagline": TAGLINE, "version": VERSION}


@app.get("/api/capabilities")
def capabilities(user=Depends(current_user)):
    """What AI components are actually available right now (any signed-in user)."""
    return {"models": registry.all_status(), "classifier": content_classifier.status(),
            "note": "Features whose model is unavailable show a clear status and a fallback; nothing is simulated."}
