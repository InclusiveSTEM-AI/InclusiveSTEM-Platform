"""Provider contracts. Application code depends on these, never on a concrete model."""
from __future__ import annotations

from dataclasses import dataclass, field


class ProviderUnavailable(RuntimeError):
    """Raised when a model/engine is not installed or not reachable. Always carries setup help."""


@dataclass
class Status:
    name: str
    kind: str
    available: bool
    engine: str = ""
    reason: str = ""
    setup: str = ""
    extra: dict = field(default_factory=dict)

    def dict(self):
        return {"name": self.name, "kind": self.kind, "available": self.available, "engine": self.engine,
                "reason": self.reason, "setup": self.setup, **self.extra}
