
from pathlib import Path

p = Path("backend/inclusive/providers/math_ocr.py")
s = p.read_text(encoding="utf-8")

old_import = "from .base import ProviderUnavailable, Status\n"
assert old_import in s
s = s.replace(
    old_import,
    old_import + "from .ocr import get_ocr\n",
    1
)

old_status = '''def status(force: bool = False) -> Status:
    """Report availability using the existing vision model configuration."""
    st = vision.status(force=force)

    return Status(
        name="math-ocr",
        kind="math_ocr",
        available=st.available,
        engine=st.engine,
        reason=st.reason,
        setup=st.setup,
    )
'''

new_status = '''def status(force: bool = False) -> Status:
    """Report availability of the vision model or lightweight OCR fallback."""
    st = vision.status(force=force)
    if st.available:
        return Status("math-ocr", "math_ocr", True, st.engine)

    ocr_status = get_ocr().status()
    return Status(
        name="math-ocr",
        kind="math_ocr",
        available=ocr_status.available,
        engine=ocr_status.engine,
        reason=ocr_status.reason if not ocr_status.available else
            "Vision model unavailable; using general-purpose Tesseract OCR.",
        setup=ocr_status.setup,
    )


def _recognize_with_tesseract(png: bytes) -> dict:
    """Extract text with Tesseract and validate it with SymPy."""
    blocks = get_ocr().recognize(png)
    plain = " ".join(
        str(block.get("text", "")).strip()
        for block in blocks
        if str(block.get("text", "")).strip()
    ).strip()

    if not plain:
        raise ProviderUnavailable(
            "Tesseract could not extract readable text. Try a clearer, "
            "higher-resolution image with dark symbols on a light background."
        )

    analysis = (
        equations.analyse(plain)
        if "=" in plain
        else equations.analyse_expression(plain)
    )

    confidences = [
        float(block["confidence"])
        for block in blocks
        if block.get("confidence") is not None
    ]
    confidence = (
        max(0.0, min(1.0, sum(confidences) / len(confidences) / 100))
        if confidences else 0.0
    )

    checks = [
        {
            "check": "OCR transcription",
            "status": "WARNING",
            "detail": "Text extracted using general-purpose Tesseract OCR. "
                      "Mathematical symbols may be misread; compare with the original image."
        },
        {
            "check": "OCR confidence",
            "status": "PASS" if confidence >= 0.85 else "WARNING",
            "detail": f"Average Tesseract confidence: {confidence:.0%}."
        },
        {
            "check": "SymPy mathematical verification",
            "status": "PASS" if analysis["ok"] else "WARNING",
            "detail": (
                "The extracted expression was parsed by SymPy."
                if analysis["ok"]
                else f"SymPy could not verify the expression: {analysis['error']}"
            )
        }
    ]

    return {
        "ok": analysis["ok"],
        "latex": analysis.get("latex", ""),
        "plain_text": plain,
        "confidence": confidence,
        "symbols": analysis.get("symbols", []),
        "spoken": analysis.get("spoken") or (
            equations.spoken(plain) if "=" in plain else plain
        ),
        "analysis": analysis,
        "checks": checks,
        "needs_review": True,
        "notes": "Tesseract is general-purpose OCR, not a mathematical vision model. "
                 "Always verify the transcription visually.",
    }
'''

assert old_status in s
s = s.replace(old_status, new_status, 1)

old_check = '''    st = status()
    if not st.available:
        raise ProviderUnavailable(
            f"Mathematical OCR is unavailable. {st.reason} {st.setup}".strip()
        )

    raw = vision.describe(png, MATH_PROMPT, max_tokens=500)
'''

new_check = '''    st = status()
    if not st.available:
        raise ProviderUnavailable(
            f"Mathematical OCR is unavailable. {st.reason} {st.setup}".strip()
        )

    if not vision.status().available:
        return _recognize_with_tesseract(png)

    raw = vision.describe(png, MATH_PROMPT, max_tokens=500)
'''

assert old_check in s
s = s.replace(old_check, new_check, 1)

p.write_text(s, encoding="utf-8")
print("Tesseract Math OCR fallback added successfully.")
