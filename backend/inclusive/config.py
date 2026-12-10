"""Central configuration. Everything comes from environment variables (optionally a .env file)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def load_dotenv() -> None:
    """Minimal .env loader. Real environment variables take precedence."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def env_int(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


def env_bool(name: str, default: bool = False) -> bool:
    v = env(name, "1" if default else "0").lower()
    return v in ("1", "true", "yes", "on")


RUNTIME_KEYS = {"allow_signup": bool, "max_upload_mb": int, "max_pdf_pages": int}


class Settings:
    """Read lazily so tests can change the environment. Admins may override a few keys at runtime
    (stored in data/runtime_settings.json); everything else comes from environment variables."""

    def _rt(self) -> dict:
        import json
        p = self.data_dir / "runtime_settings.json"
        try:
            return json.loads(p.read_text()) if p.exists() else {}
        except Exception:
            return {}

    def set_runtime(self, key: str, value):
        import json
        if key not in RUNTIME_KEYS or not isinstance(value, RUNTIME_KEYS[key]):
            raise ValueError(f"Setting {key!r} cannot be changed or has the wrong type.")
        data = self._rt(); data[key] = value
        (self.data_dir / "runtime_settings.json").write_text(json.dumps(data))

    @property
    def data_dir(self) -> Path:
        p = Path(env("DATA_DIR", str(ROOT / "data")))
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def upload_dir(self) -> Path:
        p = Path(env("UPLOAD_DIR", str(self.data_dir / "uploads")))
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def database_url(self) -> str:
        return env("DATABASE_URL", f"sqlite:///{(self.data_dir / 'inclusivestem.db').as_posix()}")

    @property
    def secret_key(self) -> str:
        key = env("SECRET_KEY")
        if key:
            return key
        # Development convenience: generate once, keep outside source control (data/ is git-ignored).
        path = self.data_dir / ".secret_key"
        if not path.exists():
            path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        return path.read_text(encoding="utf-8").strip()

    @property
    def token_hours(self) -> int:
        return env_int("TOKEN_HOURS", 12)

    @property
    def password_iterations(self) -> int:
        return env_int("PASSWORD_HASH_ITERATIONS", 310_000)

    @property
    def max_upload_mb(self) -> int:
        return int(self._rt().get("max_upload_mb", env_int("MAX_UPLOAD_MB", 25)))

    @property
    def max_pdf_pages(self) -> int:
        return int(self._rt().get("max_pdf_pages", env_int("MAX_PDF_PAGES", 150)))

    @property
    def cors_origins(self) -> list[str]:
        default = ("http://localhost:5173,http://127.0.0.1:5173,"
                   "http://localhost:4173,http://127.0.0.1:4173")
        return [o.strip() for o in env("CORS_ORIGINS", default).split(",") if o.strip()]

    @property
    def allow_signup(self) -> bool:
        return bool(self._rt().get("allow_signup", env_bool("ALLOW_SIGNUP", True)))


settings = Settings()
