"""Password hashing (PBKDF2-HMAC-SHA256, per-user salt) and signed, revocable tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import jwt

from .config import settings

ALGO = "HS256"


def hash_password(password: str) -> str:
    iterations = settings.password_iterations
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(iterations, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def password_problem(password: str) -> str | None:
    """Return a user-facing reason if the password is too weak, else None."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if password.lower() == password or password.upper() == password or not any(c.isdigit() for c in password):
        return "Password must mix upper and lower case letters and include a digit."
    return None


def create_token(user_id: int, role: str) -> tuple[str, str, datetime]:
    jti = uuid.uuid4().hex
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_hours)
    token = jwt.encode({"sub": str(user_id), "role": role, "jti": jti, "exp": exp}, settings.secret_key, algorithm=ALGO)
    return token, jti, exp


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[ALGO])


class LoginThrottle:
    """Tiny in-memory brute-force guard: 8 failures / 5 minutes per (email, client)."""
    WINDOW, LIMIT = 300, 8

    def __init__(self):
        self.fails: dict[str, list[float]] = {}

    def _prune(self, key):
        cutoff = time.time() - self.WINDOW
        self.fails[key] = [t for t in self.fails.get(key, []) if t > cutoff]

    def blocked(self, key: str) -> bool:
        self._prune(key)
        return len(self.fails[key]) >= self.LIMIT

    def fail(self, key: str):
        self._prune(key)
        self.fails[key].append(time.time())

    def reset(self, key: str):
        self.fails.pop(key, None)


throttle = LoginThrottle()
