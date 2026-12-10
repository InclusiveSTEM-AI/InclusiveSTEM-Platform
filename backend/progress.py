"""Local learning-history storage for adaptive practice.

The project already stores processed documents in a local JSON file, so this
module extends the same approach rather than adding a database. Data is keyed by
an anonymous client-generated student id. No names, diagnoses, disability
categories or health data are stored. Only question attempts and topic labels
from the uploaded document are kept, and the student can clear them.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
DEFAULT_STORE = BACKEND.parent / "outputs" / "progress.json"
_LOCK = threading.RLock()
DIFFICULTIES = ("beginner", "intermediate", "advanced")
STATUS_ATTEMPTS_LIMIT = 500


def _store_path() -> Path:
    explicit = os.getenv("ACCESSSTEM_PROGRESS", "").strip()
    return Path(explicit) if explicit else DEFAULT_STORE


def _safe_id(value: str, label: str = "student id") -> str:
    clean = re.sub(r"[^A-Za-z0-9_\-]", "", str(value or ""))[:80]
    if not clean:
        raise ValueError(f"A valid {label} is required.")
    return clean


def _safe_doc(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]", "", str(value or ""))[:80]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _empty() -> dict:
    return {"version": 1, "updated": _now(), "students": {}}


def _load() -> dict:
    path = _store_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("students"), dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return _empty()


def _save(data: dict) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated"] = _now()
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(path)


def _doc_stats(data: dict, student_id: str, doc_id: str) -> dict:
    student = data.setdefault("students", {}).setdefault(student_id, {"updated": _now(), "docs": {}})
    doc = student.setdefault("docs", {}).setdefault(doc_id, {
        "attempts": 0, "correct": 0, "skipped": 0,
        "by_concept": {}, "by_difficulty": {}, "last_results": [],
        "last_difficulty": None, "history": [],
    })
    # tolerate older/partial records
    doc.setdefault("attempts", 0)
    doc.setdefault("correct", 0)
    doc.setdefault("skipped", 0)
    doc.setdefault("by_concept", {})
    doc.setdefault("by_difficulty", {})
    doc.setdefault("last_results", [])
    doc.setdefault("last_difficulty", None)
    doc.setdefault("history", [])
    return doc


def recommend(attempts: list[dict], current: str | None = None, overridden: bool = False) -> dict:
    """Transparent adaptive rule. Skips/unanswered attempts are ignored.

    * Two most recent answered questions correct in a row -> move up one level.
    * Two most recent answered questions incorrect in a row -> move down one level.
    * Otherwise stay at the current difficulty.
    """
    current = current if current in DIFFICULTIES else "beginner"
    if overridden:
        return {
            "difficulty": current,
            "reason": "The student chose this difficulty; the recommendation was not applied.",
            "overridden": True,
        }
    answered = [a for a in attempts if not a.get("skipped")]
    recent = answered[-2:]
    if len(recent) == 2 and all(a.get("correct") for a in recent):
        index = DIFFICULTIES.index(current)
        if index < len(DIFFICULTIES) - 1:
            new = DIFFICULTIES[index + 1]
            return {
                "difficulty": new,
                "reason": "The last two answered questions were correct, so the next difficulty is one level higher.",
                "overridden": False,
            }
        return {"difficulty": current, "reason": "The last two answers were correct; the student is already at the highest difficulty.", "overridden": False}
    if len(recent) == 2 and not any(a.get("correct") for a in recent):
        index = DIFFICULTIES.index(current)
        if index > 0:
            new = DIFFICULTIES[index - 1]
            return {
                "difficulty": new,
                "reason": "The last two answered questions were incorrect, so the next difficulty is one level lower with simpler support.",
                "overridden": False,
            }
        return {"difficulty": current, "reason": "The last two answers were incorrect; the student is already at the easiest difficulty, so extra hints and revision are suggested.", "overridden": False}
    return {
        "difficulty": current,
        "reason": "Not enough consecutive correct or incorrect answers to change difficulty (or the pattern is mixed). Skipped questions are not counted.",
        "overridden": False,
    }


def record(student_id: str, doc_id: str, attempt: dict) -> dict:
    student_id, doc_id = _safe_id(student_id), _safe_doc(doc_id)
    if not doc_id:
        raise ValueError("A document id is required.")
    skipped = bool(attempt.get("skipped"))
    correct = None if skipped else bool(attempt.get("correct"))
    difficulty = attempt.get("difficulty") if attempt.get("difficulty") in DIFFICULTIES else "beginner"
    concept = re.sub(r"\s+", " ", str(attempt.get("concept") or "General"))[:80]
    with _LOCK:
        data = _load()
        doc = _doc_stats(data, student_id, doc_id)
        entry = {
            "question_id": re.sub(r"[^A-Za-z0-9_\-]", "", str(attempt.get("question_id") or ""))[:80],
            "correct": correct,
            "skipped": skipped,
            "difficulty": difficulty,
            "concept": concept,
            "type": str(attempt.get("type") or "")[:30],
            "at": _now(),
        }
        doc["history"].append(entry)
        doc["history"] = doc["history"][-STATUS_ATTEMPTS_LIMIT:]
        doc["last_difficulty"] = difficulty
        diff = doc["by_difficulty"].setdefault(difficulty, {"attempts": 0, "correct": 0, "skipped": 0})
        if skipped:
            doc["skipped"] += 1
            diff["skipped"] += 1
        else:
            doc["attempts"] += 1
            diff["attempts"] += 1
            if correct:
                doc["correct"] += 1
                diff["correct"] += 1
            doc["last_results"] = (doc["last_results"] + [bool(correct)])[-6:]
            trend = doc["by_concept"].setdefault(concept, {"attempts": 0, "correct": 0, "skipped": 0})
            trend["attempts"] += 1
            if correct:
                trend["correct"] += 1
        doc["updated"] = _now()
        data["students"][student_id]["updated"] = _now()
        recommendation = recommend(doc["history"], difficulty, overridden=False)
        _save(data)
        return {
            "recorded": entry,
            "progress": _summary(doc),
            "recommendation": recommendation,
        }


def _summary(doc: dict | None, override: bool = False, requested: str | None = None) -> dict:
    doc = doc or {}
    attempts = int(doc.get("attempts", 0))
    correct = int(doc.get("correct", 0))
    revision = []
    for concept, stats in (doc.get("by_concept") or {}).items():
        missed = max(0, int(stats.get("attempts", 0)) - int(stats.get("correct", 0)))
        if missed:
            revision.append({
                "concept": concept,
                "missed": missed,
                "attempts": int(stats.get("attempts", 0)),
                "correct": int(stats.get("correct", 0)),
            })
    revision.sort(key=lambda item: (-item["missed"], item["concept"]))
    recommendation = recommend(doc.get("history") or [], doc.get("last_difficulty"), overridden=override)
    if override and requested in DIFFICULTIES:
        recommendation = {
            "difficulty": requested,
            "reason": "The student chose this difficulty; the recommendation is shown but not applied.",
            "overridden": True,
        }
    return {
        "attempts": attempts,
        "correct": correct,
        "skipped": int(doc.get("skipped", 0)),
        "accuracy": round(correct / attempts, 3) if attempts else None,
        "by_concept": doc.get("by_concept") or {},
        "by_difficulty": doc.get("by_difficulty") or {},
        "revision_concepts": revision[:8],
        "last_difficulty": doc.get("last_difficulty"),
        "recommendation": recommendation,
        "note": "Accuracy is shown only when at least one question has been answered. Skipped questions are not counted as incorrect.",
    }


def get(student_id: str, doc_id: str | None = None, requested_difficulty: str | None = None) -> dict:
    student_id = _safe_id(student_id)
    with _LOCK:
        data = _load()
        student = data.get("students", {}).get(student_id, {})
        if doc_id:
            doc_id = _safe_doc(doc_id)
            doc = (student.get("docs") or {}).get(doc_id)
            summary = _summary(doc, override=requested_difficulty in DIFFICULTIES, requested=requested_difficulty)
            return {"student_id": student_id, "doc_id": doc_id, **summary, "has_history": bool(doc)}
        docs = {}
        for key, doc in (student.get("docs") or {}).items():
            docs[key] = _summary(doc)
        total_attempts = sum(item["attempts"] for item in docs.values())
        total_correct = sum(item["correct"] for item in docs.values())
        return {
            "student_id": student_id,
            "documents": docs,
            "attempts": total_attempts,
            "correct": total_correct,
            "skipped": sum(item["skipped"] for item in docs.values()),
            "accuracy": round(total_correct / total_attempts, 3) if total_attempts else None,
            "note": "Stored locally in outputs/progress.json. No disability or health information is stored.",
        }


def clear(student_id: str, doc_id: str | None = None) -> dict:
    student_id = _safe_id(student_id)
    with _LOCK:
        data = _load()
        if doc_id:
            doc_id = _safe_doc(doc_id)
            student = data.get("students", {}).get(student_id, {})
            removed = bool((student.get("docs") or {}).pop(doc_id, None))
            if student:
                student["updated"] = _now()
        else:
            removed = bool(data.get("students", {}).pop(student_id, None))
        _save(data)
        return {"cleared": removed, "student_id": student_id, "doc_id": doc_id}


def recommendations_for(doc: dict, summary: dict) -> list[dict]:
    """Document-grounded actions for concepts that need revision. No content is generated."""
    concepts = {item.get("concept") for item in summary.get("revision_concepts", [])}
    out = []
    if not concepts:
        return [{
            "concept": None,
            "action": "Continue with the recommended difficulty, or ask the tutor for a new explanation of any topic.",
            "kind": "general",
        }]
    lesson = None
    try:
        import learn
        lesson = learn.build_lesson(doc)
    except Exception:
        lesson = None
    examples = lesson.get("examples", []) if lesson else []
    for concept in list(concepts)[:5]:
        action = {
            "concept": concept,
            "kind": "tutor",
            "action": f"Ask the AI Tutor: “Explain {concept} in simpler language.”",
        }
        matching_example = next((ex for ex in examples if concept.lower() in (ex.get("title", "") + " " + " ".join(ex.get("steps", []))).lower()), None)
        if matching_example:
            action["example"] = matching_example.get("title")
            action["action"] += f" Then review the document example “{matching_example.get('title')}”."
        out.append(action)
    return out
