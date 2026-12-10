"""Adaptive practice built on the existing document quiz generator.

This module does not invent a new question bank. It reuses quiz.build_quiz(doc)
and:
  * assigns a transparent difficulty to each existing question type,
  * adds a hint before the answer is revealed,
  * adds one optional advanced numerical question derived from an equation and
    numeric table that are both present in the document,
  * chooses a difficulty using the simple rule in progress.recommend(), unless
    the student explicitly overrides it.

No claim of scientific validation is made for this adaptive rule.
"""
from __future__ import annotations

import copy
import math
import re

import learn
import progress
import quiz

DIFFICULTIES = progress.DIFFICULTIES


def _base_difficulty(question: dict) -> str:
    if question.get("basis") == "general" or question.get("type") == "fill":
        return "beginner"
    if question.get("type") == "concept":
        return "advanced"
    if question.get("type") in ("mcq", "truefalse"):
        return "intermediate"
    return "intermediate"


def _hint(question: dict) -> str:
    kind = question.get("type")
    basis = question.get("basis")
    if basis == "general":
        return "This is a general glossary question, not a statement from the uploaded document."
    if kind == "fill":
        return "The missing word is a key term defined in the document. Review the Key concepts section in Learn Mode if you are unsure."
    if kind == "truefalse":
        return "Compare the statement with the graph or table description in Learn Mode. Look for direction words such as increasing or decreasing."
    if kind == "concept":
        return "Include the main idea from the document's definition. You can reveal the document's model answer after trying."
    return "Find where this term is defined in the document, then compare the options carefully."


def _fmt(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _unit(header: str) -> tuple[str, str | None]:
    match = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", header or "")
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return (header or "").strip(), None


HEADER_NAMES = {
    "voltage": "V", "potential difference": "V", "current": "I", "resistance": "R",
    "force": "F", "mass": "m", "acceleration": "a", "probability": "P", "time": "t",
    "distance": "d", "speed": "v", "velocity": "v", "frequency": "f", "energy": "E",
}


def _header_symbol(header: str, allowed: set[str] | None = None) -> str | None:
    """Map a table header such as 'Current (A)' to the equation's symbol 'I'.

    The unit in parentheses is not always the equation symbol (A is the unit for
    current, while Ohm's law uses I). We therefore try the header name first,
    then the parenthesised token, and only accept symbols present in the
    equation being used.
    """
    text = header or ""
    name = re.split(r"\(", text)[0].strip().lower()
    by_name = HEADER_NAMES.get(name) or HEADER_NAMES.get(name.split()[-1] if name else "")
    match = re.search(r"\(\s*([A-Za-z]+)\s*\)", text)
    token = match.group(1) if match else None
    candidates = [by_name, token]
    for candidate in candidates:
        if candidate and (allowed is None or candidate in allowed):
            return candidate
    return None


def _numeric_question(doc: dict) -> dict | None:
    """Build one advanced numerical MCQ from a document equation + numeric table."""
    tables = [e for e in doc.get("elements", []) if e.get("type") == "table" and (e.get("rep") or {}).get("table")]
    if not tables:
        return None
    for element in doc.get("elements", []):
        if element.get("type") != "equation":
            continue
        source = re.sub(r"\s+", " ", element.get("source", "")).replace("×", "*").replace("÷", "/")
        match = re.fullmatch(r"\s*([A-Za-z])\s*=\s*([A-Za-z])\s*([*/])\s*([A-Za-z])\s*", source)
        if not match:
            continue
        target, left, op, right = match.groups()
        for table in tables:
            rows = (table.get("rep") or {}).get("table") or []
            if len(rows) < 2:
                continue
            headers = rows[0]
            allowed = {target, left, right}
            by_symbol = {symbol: i for i, h in enumerate(headers) if (symbol := _header_symbol(h, allowed))}
            if not all(s in by_symbol for s in allowed):
                continue
            for row in rows[1:]:
                try:
                    values = {s: float(row[by_symbol[s]]) for s in (target, left, right)}
                except (ValueError, TypeError, IndexError):
                    continue
                computed = values[left] * values[right] if op == "*" else values[left] / values[right] if values[right] else None
                if computed is None or abs(computed - values[target]) > max(1e-6, abs(values[target]) * 0.02):
                    continue
                # Use one operand as the unknown (prefer the first, usually the "middle" quantity).
                unknown = left
                known_other = right
                if op == "*":
                    answer = values[target] / values[known_other] if values[known_other] else None
                else:
                    answer = values[target] * values[known_other]
                if answer is None or not math.isfinite(answer):
                    continue
                target_name, target_unit = _unit(headers[by_symbol[target]])
                other_name, other_unit = _unit(headers[by_symbol[known_other]])
                unknown_name, unknown_unit = _unit(headers[by_symbol[unknown]])
                if not all((target_name, other_name, unknown_name)):
                    continue
                unit_text = f" {unknown_unit}" if unknown_unit else ""
                target_text = f" {target_unit}" if target_unit else ""
                other_text = f" {other_unit}" if other_unit else ""
                correct = f"{_fmt(answer)}{unit_text}"
                distractors = []
                # other values in the same column are plausible but wrong
                for other_row in rows[1:]:
                    try:
                        value = _fmt(float(other_row[by_symbol[unknown]]))
                    except (ValueError, TypeError, IndexError):
                        continue
                    option = value + unit_text
                    if option != correct and option not in distractors:
                        distractors.append(option)
                # dimensionally plausible arithmetic errors
                for wrong in (
                    values[target] * values[known_other],
                    values[target] + values[known_other],
                    values[known_other] / values[target] if values[target] else None,
                ):
                    if wrong is None or not math.isfinite(wrong):
                        continue
                    option = f"{_fmt(wrong)}{unit_text}"
                    if option != correct and option not in distractors:
                        distractors.append(option)
                options = [correct] + distractors[:3]
                if len(options) < 2:
                    continue
                # Keep a stable order that is not "correct always first" after the first render.
                ordered = options[1:] + [options[0]]
                answer_index = ordered.index(correct)
                equation = element.get("source", "").strip()
                steps = [
                    f"Start from the document's equation: {equation}.",
                    f"The document's table gives {target_name} ({target}) = {_fmt(values[target])}{target_text} and "
                    f"{other_name} ({known_other}) = {_fmt(values[known_other])}{other_text}.",
                    (f"Rearrange for {unknown_name} ({unknown}): {unknown} = {target} ÷ {known_other}."
                     if op == "*" else f"Rearrange for {unknown_name} ({unknown}): {unknown} = {known_other} × {target}."),
                    f"Substitute the table values: {_fmt(values[target])} ÷ {_fmt(values[known_other])} = {_fmt(answer)}."
                    if op == "*" else f"{_fmt(values[known_other])} × {_fmt(values[target])} = {_fmt(answer)}.",
                    f"So {unknown_name} ({unknown}) = {_fmt(answer)}{unit_text}.",
                ]
                return {
                    "id": f"num-{element.get('id')}-{table.get('id')}",
                    "type": "mcq",
                    "prompt": (f"Using the document's equation {equation} and its table, what is "
                               f"{unknown_name.lower()} ({unknown}) when {target_name.lower()} ({target}) is "
                               f"{_fmt(values[target])}{target_text} and {other_name.lower()} ({known_other}) is "
                               f"{_fmt(values[known_other])}{other_text}?"),
                    "options": ordered,
                    "answer": answer_index,
                    "explanation": " ".join(steps),
                    "steps": steps,
                    "hint": (f"Use the equation {equation}. Rearrange it for {unknown_name.lower()}, then substitute "
                             f"{_fmt(values[target])} and {_fmt(values[known_other])} from the table."),
                    "basis": "derived",
                    "concept": unknown_name,
                    "difficulty": "advanced",
                    "source_page": table.get("page"),
                    "source_element": table.get("id"),
                    "numeric": True,
                }
    return None


def _decorate(question: dict) -> dict:
    item = copy.deepcopy(question)
    item["difficulty"] = item.get("difficulty") or _base_difficulty(item)
    item["hint"] = item.get("hint") or _hint(item)
    item["source_page"] = item.get("source_page") or item.get("page")
    return item


def _order_for(target: str) -> list[str]:
    index = DIFFICULTIES.index(target)
    others = [d for d in DIFFICULTIES if d != target]
    # Prefer the nearest level first, then the further one.
    others.sort(key=lambda d: abs(DIFFICULTIES.index(d) - index))
    return [target] + others


def question_bank(doc: dict) -> list[dict]:
    """Every generated question for a document (rule-based quiz + numerical question), with difficulty and hint."""
    questions = [_decorate(q) for q in quiz.build_quiz(doc).get("questions", [])]
    numeric = _numeric_question(doc)
    if numeric:
        questions.append(_decorate(numeric))
    return questions


def build_practice(
    doc: dict,
    difficulty: str = "auto",
    student_id: str | None = None,
    topic: str | None = None,
) -> dict:
    base = quiz.build_quiz(doc)
    questions = [_decorate(q) for q in base.get("questions", [])]
    numeric = _numeric_question(doc)
    if numeric:
        questions.append(_decorate(numeric))

    topic = re.sub(r"\s+", " ", (topic or "")).strip()
    topic_terms = {w for w in re.findall(r"[a-z]{3,}", topic.lower()) if w not in {"the", "and", "for", "with", "about"}}
    topic_note = None
    if topic_terms:
        filtered = [q for q in questions if topic_terms & set(re.findall(r"[a-z]{3,}", (q.get("prompt", "") + " " + q.get("concept", "")).lower()))]
        if filtered:
            questions = filtered
            topic_note = f"Filtered practice questions by the topic “{topic}”."
        else:
            topic_note = f"No question matched the topic “{topic}”; showing questions from across the document instead."

    requested = difficulty if difficulty in DIFFICULTIES else "auto"
    override = requested in DIFFICULTIES
    selected = requested if override else "beginner"
    reason = "Starting at beginner difficulty because there is no previous history for this document."
    stats = None
    if student_id:
        try:
            stats = progress.get(student_id, doc["id"], requested_difficulty=requested if override else None)
            if not override:
                selected = stats.get("recommendation", {}).get("difficulty", "beginner")
                reason = stats.get("recommendation", {}).get("reason", reason)
        except ValueError:
            stats = None
    elif not override:
        selected = "intermediate"
        reason = "No anonymous student id was supplied, so this session starts at intermediate difficulty. You can override it."

    counts = {d: sum(q["difficulty"] == d for q in questions) for d in DIFFICULTIES}
    chosen = [q for q in questions if q["difficulty"] == selected]
    filled = False
    if len(chosen) < 3:
        for level in _order_for(selected)[1:]:
            extra = [q for q in questions if q["difficulty"] == level and q not in chosen]
            chosen.extend(extra)
            filled = bool(extra)
            if len(chosen) >= 3:
                break
    chosen = chosen[:8]
    if not chosen:
        chosen = questions[:8]
    if not questions:
        session_note = "This document did not contain enough content to generate practice questions."
    else:
        session_note = ("Practice questions are generated from this document by rules. The adaptive step is a simple, "
                        "transparent streak rule, not a scientifically validated learner model.")
    if filled:
        session_note += f" Fewer than three questions were available at {selected} level, so nearby levels were included."
    if topic_note:
        session_note += " " + topic_note

    if stats:
        recommendations = progress.recommendations_for(doc, stats)
    else:
        recommendations = []
    return {
        "doc_id": doc["id"],
        "topic": base.get("topic"),
        "difficulty_requested": requested,
        "difficulty_selected": selected,
        "difficulty_override": override,
        "adaptive": {
            "enabled": not override,
            "reason": reason,
            "counts": counts,
            "stats": stats,
            "rule": "Two answered questions correct in a row moves up one level; two incorrect in a row moves down one level. Skipped questions are not counted. The student can always choose a difficulty.",
        },
        "questions": chosen,
        "count": len(chosen),
        "available_counts": counts,
        "progress": stats,
        "recommendations": recommendations,
        "note": session_note,
        "topic_filter": topic or None,
    }
