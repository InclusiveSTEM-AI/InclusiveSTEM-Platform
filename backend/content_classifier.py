"""Optional XGBoost content classifier with a rule-based fallback.

The existing pipeline classifies text blocks with rules. This module adds a
supervised option, but it never invents a model: a trained model is used only
when its metadata file exists and is marked production_ready. Models trained on
the synthetic demo data are explicitly *not* production-ready and are ignored
unless CLASSIFIER_ALLOW_SYNTHETIC=1 is set (useful for testing the pipeline).

Feature extraction is deterministic and shared by training and inference.
Scores returned by XGBoost are model scores, not calibrated probabilities.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
DEFAULT_META = BACKEND / "models" / "content_classifier.meta.json"
DEMO_META = BACKEND / "models" / "demo" / "content_classifier.meta.json"

# Keep this list stable: training stores it, inference checks it.
FEATURE_NAMES = [
    "char_count",
    "word_count",
    "line_count",
    "digit_count",
    "math_symbol_count",
    "operator_count",
    "equals_count",
    "pipe_count",
    "pipe_line_ratio",
    "letter_ratio",
    "uppercase_ratio",
    "punctuation_count",
    "avg_line_length",
    "max_line_length",
    "caption_like",
    "graph_words",
    "diagram_words",
    "table_words",
    "equation_like",
    "short_single_line",
    "aspect_ratio",
    "block_area",
    "image_count",
    "drawing_count",
    "line_drawing_count",
    "image_coverage",
]

ALLOWED_LABELS = ["text", "equation", "table", "graph", "diagram"]

_MATH = set("+-*/=^<>≈≤≥×÷√∑∫πΩµ%")
_OP = set("+-*/=^×÷≈<>≤≥")
_CAPTION = re.compile(r"(?i)^\s*(figure|fig\.?|diagram|table|chart|graph|plot|circuit|flowchart)\b")
_EQUATION = re.compile(r"^[^.\n]{0,90}[A-Za-z0-9)\]]\s*[=≈]\s*[^.\n]{0,90}$")
_GRAPH_WORDS = re.compile(r"(?i)\b(graph|plot|chart|axis|trend|scatter|bar chart|line graph)\b")
_DIAGRAM_WORDS = re.compile(r"(?i)\b(diagram|circuit|flowchart|flow chart|labelled|labeled|labels?)\b")
_TABLE_WORDS = re.compile(r"(?i)\b(table|column|row|header)\b")
_WORD = re.compile(r"[A-Za-z]{2,}")


def _num(value, default=0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def extract_features(source: str, meta: dict | None = None) -> dict:
    """Extract features that are available from extracted blocks and page stats.

    `meta` may contain page/block statistics collected by the PDF pipeline:
    aspect_ratio, block_area, image_count, drawing_count, line_drawing_count,
    image_coverage. Missing values become 0 (unknown), never invented data.
    """
    meta = meta or {}
    text = source or ""
    stripped = text.strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    words = _WORD.findall(text)
    chars = len(text)
    letters = sum(ch.isalpha() for ch in text)
    upper = sum(ch.isupper() for ch in text)
    digits = sum(ch.isdigit() for ch in text)
    math_symbols = sum(ch in _MATH for ch in text)
    operators = sum(ch in _OP for ch in text)
    punct = sum(ch in ".,;:!?()[]{}" for ch in text)
    pipe_lines = sum("|" in line for line in lines)
    return {
        "char_count": float(chars),
        "word_count": float(len(words)),
        "line_count": float(len(lines)),
        "digit_count": float(digits),
        "math_symbol_count": float(math_symbols),
        "operator_count": float(operators),
        "equals_count": float(text.count("=") + text.count("≈")),
        "pipe_count": float(text.count("|")),
        "pipe_line_ratio": float(pipe_lines / len(lines)) if lines else 0.0,
        "letter_ratio": float(letters / chars) if chars else 0.0,
        "uppercase_ratio": float(upper / letters) if letters else 0.0,
        "punctuation_count": float(punct),
        "avg_line_length": float(sum(len(line) for line in lines) / len(lines)) if lines else 0.0,
        "max_line_length": float(max((len(line) for line in lines), default=0)),
        "caption_like": 1.0 if _CAPTION.search(stripped) else 0.0,
        "graph_words": 1.0 if _GRAPH_WORDS.search(text) else 0.0,
        "diagram_words": 1.0 if _DIAGRAM_WORDS.search(text) else 0.0,
        "table_words": 1.0 if _TABLE_WORDS.search(text) else 0.0,
        "equation_like": 1.0 if _EQUATION.match(stripped) else 0.0,
        "short_single_line": 1.0 if len(lines) == 1 and len(stripped) < 90 else 0.0,
        "aspect_ratio": _num(meta.get("aspect_ratio")),
        "block_area": _num(meta.get("block_area")),
        "image_count": _num(meta.get("image_count")),
        "drawing_count": _num(meta.get("drawing_count")),
        "line_drawing_count": _num(meta.get("line_drawing_count")),
        "image_coverage": _num(meta.get("image_coverage")),
    }


def features_from_element(element: dict) -> dict:
    return extract_features(element.get("source", ""), element.get("features") or {})


def vector(features: dict, names: list[str] | None = None) -> list[float]:
    names = names or FEATURE_NAMES
    return [_num(features.get(name)) for name in names]


# ------------------------------------------------------------------ runtime model
_CACHE: dict = {"meta_path": None, "mtime": None, "meta": None, "booster": None, "error": None}


def _meta_path() -> Path:
    explicit = os.getenv("CLASSIFIER_META", "").strip()
    return Path(explicit) if explicit else DEFAULT_META


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


def _read_meta(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _model_file(meta_path: Path, meta: dict) -> Path:
    name = meta.get("model_file", "content_classifier.json")
    candidate = Path(name)
    return candidate if candidate.is_absolute() else meta_path.parent / candidate


def reset_cache() -> None:
    """Used by tests after changing CLASSIFIER_META."""
    _CACHE.update({"meta_path": None, "mtime": None, "meta": None, "booster": None, "error": None})


def _load():
    """Load the model only if it is valid and allowed. Returns (meta, booster) or raises."""
    meta_path = _meta_path()
    try:
        mtime = meta_path.stat().st_mtime
    except OSError as exc:
        raise RuntimeError(f"No classifier metadata at {meta_path}") from exc
    if _CACHE["meta_path"] == str(meta_path) and _CACHE["mtime"] == mtime:
        if _CACHE["error"]:
            raise RuntimeError(_CACHE["error"])
        return _CACHE["meta"], _CACHE["booster"]

    meta = _read_meta(meta_path)
    if not meta:
        msg = "Classifier metadata could not be read."
        _CACHE.update({"meta_path": str(meta_path), "mtime": mtime, "meta": None, "booster": None, "error": msg})
        raise RuntimeError(msg)
    if not meta.get("production_ready") and not _truthy("CLASSIFIER_ALLOW_SYNTHETIC"):
        msg = ("The available classifier was trained on synthetic demo data and is not production-ready. "
               "Set CLASSIFIER_ALLOW_SYNTHETIC=1 only to test inference.")
        _CACHE.update({"meta_path": str(meta_path), "mtime": mtime, "meta": meta, "booster": None, "error": msg})
        raise RuntimeError(msg)
    try:
        import xgboost as xgb  # delayed: the rest of the app works without it
    except ImportError as exc:
        msg = "xgboost is not installed; install requirements.txt to use ML inference."
        _CACHE.update({"meta_path": str(meta_path), "mtime": mtime, "meta": meta, "booster": None, "error": msg})
        raise RuntimeError(msg) from exc
    model_path = _model_file(meta_path, meta)
    if not model_path.exists():
        msg = f"Classifier model file is missing: {model_path.name}"
        _CACHE.update({"meta_path": str(meta_path), "mtime": mtime, "meta": meta, "booster": None, "error": msg})
        raise RuntimeError(msg)
    try:
        booster = xgb.Booster()
        booster.load_model(str(model_path))
    except Exception as exc:  # malformed model, version mismatch, ...
        msg = f"Classifier model could not be loaded: {exc}"
        _CACHE.update({"meta_path": str(meta_path), "mtime": mtime, "meta": meta, "booster": None, "error": msg})
        raise RuntimeError(msg) from exc
    _CACHE.update({"meta_path": str(meta_path), "mtime": mtime, "meta": meta, "booster": booster, "error": None})
    return meta, booster


def predict(features: dict) -> dict:
    """Predict one label. Raises RuntimeError when no valid model is available."""
    meta, booster = _load()
    names = meta.get("features") or FEATURE_NAMES
    classes = meta.get("classes") or ALLOWED_LABELS
    if len(names) != len(FEATURE_NAMES):
        # A model must be used with exactly the features it was trained on.
        raise RuntimeError("Classifier feature configuration does not match this version of the app.")
    try:
        import xgboost as xgb
        matrix = xgb.DMatrix([vector(features, names)], feature_names=names)
        values = booster.predict(matrix)[0]
    except Exception as exc:
        raise RuntimeError(f"Classifier inference failed: {exc}") from exc
    values = [float(v) for v in values]
    best = max(range(len(values)), key=lambda i: values[i])
    score = values[best]
    threshold = float(meta.get("confidence_threshold", 0.55))
    return {
        "label": classes[best],
        "score": round(score, 4),
        "accepted": score >= threshold,
        "threshold": threshold,
        "method": "xgboost",
        "score_note": "Model score, not a calibrated probability.",
    }


def status(refresh: bool = False) -> dict:
    """Expose whether ML inference is active, and why not when it isn't."""
    meta_path = _meta_path()
    demo_path = DEMO_META
    explicit = bool(os.getenv("CLASSIFIER_META", "").strip())
    result = {
        "method": "rules",
        "available": False,
        "reason": "",
        "meta_path": str(meta_path),
        "production_ready": False,
        "training_kind": None,
        "demo_model_present": demo_path.exists(),
        "note": "The rule-based classifier remains active unless a valid production model is loaded.",
    }
    if not meta_path.exists():
        result["reason"] = "No classifier metadata found. Rule-based classification is active."
        return result
    meta = _read_meta(meta_path) or {}
    result.update({
        "production_ready": bool(meta.get("production_ready")),
        "training_kind": meta.get("training_kind"),
        "features": meta.get("features"),
        "classes": meta.get("classes"),
        "trained_at": meta.get("trained_at"),
        "metrics": meta.get("test_metrics"),
        "confidence_threshold": meta.get("confidence_threshold"),
        "warning": meta.get("warning"),
    })
    try:
        _load()
    except RuntimeError as exc:
        result["reason"] = str(exc)
        return result
    result["method"] = "xgboost"
    result["available"] = True
    result["reason"] = "A valid classifier is loaded."
    result["explicit_path"] = explicit
    return result
