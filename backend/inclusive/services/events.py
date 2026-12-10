"""Safe system-event logging: user-facing messages stay generic, technical detail is stored here."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from .. import models

log = logging.getLogger("inclusivestem")


def log_event(db: Session, level: str, category: str, message: str, detail: dict | None = None, user_id: int | None = None):
    try:
        db.add(models.SystemEvent(level=level, category=category, message=message[:2000],
                                  detail=detail or {}, user_id=user_id))
        db.commit()
    except Exception:  # logging must never break a request
        db.rollback()
        log.exception("could not store system event")
    getattr(log, "error" if level == "error" else "warning" if level == "warning" else "info")("%s: %s", category, message)
