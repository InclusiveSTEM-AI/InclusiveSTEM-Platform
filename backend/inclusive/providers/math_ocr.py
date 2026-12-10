
"""Mathematical OCR using the configured vision-language provider.

The provider recognizes equations from image bytes and validates the
returned expression using the existing SymPy equation analyzer.
"""
from __future__ import annotations

import json
import math
import re

from . import vision
from .base import ProviderUnavailable, Status
from .ocr import get_ocr
from ..services import equations


MATH_PROMPT = """
You are a mathematical OCR system for STEM educational documents.

Read the mathematical equation or standalone mathematical expression visible in the supplied image.

Return JSON only, using this exact structure:
{
  "latex": "",
  "plain_text": "",
  "confidence": 0.0,
  "notes": ""
}

Rules:
1. Transcribe only mathematics actually visible in the image.
2. Preserve the original mathematical meaning and symbols.
3. Use valid LaTeX in the latex field.
4. Use plain ASCII mathematical notation in plain_text.
5. Do not solve, simplify, or modify the equation.
6. Never guess unreadable symbols. If uncertain, explain this in notes.
7. Confidence must be a number between 0 and 1.
"""


def status(force: bool = False) -> Status:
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
        "ok": bool(analysis["ok"] and confidence >= 0.85),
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


def recognize(png: bytes) -> dict:
    """Recognize an equation image and verify its plain-text expression."""
    if not isinstance(png, bytes) or not png:
        raise ValueError("A non-empty PNG image is required.")

    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG image: file signature not recognized.")

    st = status()
    if not st.available:
        raise ProviderUnavailable(
            f"Mathematical OCR is unavailable. {st.reason} {st.setup}".strip()
        )

    if not vision.status().available:
        return _recognize_with_tesseract(png)

    raw = vision.describe(png, MATH_PROMPT, max_tokens=500)

    # Extract JSON safely from a possible Markdown-wrapped response.
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise ProviderUnavailable(
            "The vision model did not return valid mathematical OCR JSON."
        )

    try:
        result = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise ProviderUnavailable(
            "The mathematical OCR response contains malformed JSON."
        ) from exc

    latex = str(result.get("latex") or "").strip()
    plain = str(result.get("plain_text") or "").strip()
    notes = str(result.get("notes") or "").strip()

    try:
        confidence = float(result.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0

    if not math.isfinite(confidence):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    if not plain:
        raise ProviderUnavailable(
            "The model did not recognize a usable mathematical expression."
        )

    # SymPy checks the recognized expression; it does not verify the
    # visual transcription against the original image.
    analysis = (
        equations.analyse(plain)
        if "=" in plain
        else equations.analyse_expression(plain)
    )

    checks = [{
        "check": "Mathematical OCR transcription",
        "status": "WARNING",
        "detail": "Image transcription is model-generated and requires visual human review."
    }]

    checks.append({
        "check": "Mathematical OCR confidence",
        "status": "PASS" if confidence >= 0.85 else "WARNING",
        "detail": f"Model-reported confidence: {confidence:.0%}."
    })

    checks.append({
        "check": "SymPy mathematical verification",
        "status": "PASS" if analysis["ok"] else "WARNING",
        "detail": (
            "The recognized expression was parsed by SymPy."
            if analysis["ok"]
            else f"SymPy could not verify the expression: {analysis['error']}"
        )
    })

    if notes:
        checks.append({
            "check": "OCR recognition notes",
            "status": "WARNING",
            "detail": notes[:300]
        })

    return {
        "ok": analysis["ok"],
        "latex": latex or analysis["latex"],
        "plain_text": plain,
        "confidence": confidence,
        "symbols": analysis.get("symbols", []),
        "spoken": analysis.get("spoken") or (equations.spoken(plain) if "=" in plain else plain),
        "analysis": analysis,
        "checks": checks,
        "needs_review": True,
        "notes": notes,
    }
