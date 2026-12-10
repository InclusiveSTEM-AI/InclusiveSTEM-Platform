import sys
import json

sys.path.insert(0, "backend")

from inclusive.providers import math_ocr as m
from inclusive.providers.base import Status

m.status = lambda force=False: Status(
    name="math-ocr",
    kind="math_ocr",
    available=True,
    engine="mock",
    reason="",
    setup=""
)

cases = [
    ("x + 5 = 10", "0.95"),
    ("sin(x)", "0.8"),
    ("x^2 + 5*x + 6", "NaN"),
    ("sqrt(a^2+b^2)", "Infinity"),
    ("2 + 3", "-0.5"),
    ("x^2 = 25", "1.5"),
]

for expr, conf in cases:
    m.vision.describe = lambda *a, e=expr, c=conf, **k: json.dumps({
        "latex": "",
        "plain_text": e,
        "confidence": c,
        "notes": ""
    })

    try:
        result = m.recognize(b"mock-png")
        print(
            expr,
            "| OK:", result["ok"],
            "| CONF:", result["confidence"],
            "| SPOKEN:", result["spoken"],
            "| REVIEW:", result["needs_review"]
        )
    except Exception as error:
        print(expr, "| ERROR:", type(error).__name__, str(error))