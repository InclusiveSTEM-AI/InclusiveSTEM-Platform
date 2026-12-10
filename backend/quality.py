"""Document-level quality checks for the accessibility pipeline.

Checks distinguish four outcomes honestly:
  PASS          - the available evidence satisfies the check
  WARNING       - something is uncertain or incomplete and should be reviewed
  FAILED        - a required output is missing or malformed
  NOT_EVALUATED - the information needed to judge the check is not available

The existing heuristic "confidence" value is NOT a calibrated probability and is
never described as one. AI answer grounding is checked per answer by tutor.py;
the document report shows that this check is not evaluated globally.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

PASS = "PASS"
WARNING = "WARNING"
FAILED = "FAILED"
NOT_EVALUATED = "NOT_EVALUATED"
STATUSES = (PASS, WARNING, FAILED, NOT_EVALUATED)


def normalise_status(value) -> str:
    text = str(value or "").upper()
    if text in ("REVIEW", "WARN", "WARNING"):
        return WARNING
    if text in ("PASS", "PASSED", "OK"):
        return PASS
    if text in ("FAIL", "FAILED", "ERROR"):
        return FAILED
    if text in ("NOT_EVALUATED", "N/A", "NA", "SKIPPED"):
        return NOT_EVALUATED
    return NOT_EVALUATED


def _check(check_id: str, title: str, status: str, detail: str, element_ids: list[str] | None = None) -> dict:
    return {
        "id": check_id,
        "title": title,
        "status": status if status in STATUSES else NOT_EVALUATED,
        "detail": detail,
        "element_ids": element_ids or [],
    }


def _equation_issues(source: str) -> list[tuple[str, str]]:
    text = (source or "").strip()
    if not text:
        return [(FAILED, "Equation block is empty.")]
    issues = []
    if not re.search(r"[=≈]", text):
        issues.append((FAILED, "No equals sign was found, so this is not a readable equation."))
    if text.count("(") != text.count(")"):
        issues.append((WARNING, "Parentheses are unbalanced."))
    if re.search(r"(?:\+|-|\*|×|/|÷|\^)\s*$", text):
        issues.append((WARNING, "The equation ends with an operator."))
    if re.search(r"[?]{2,}|\uFFFD", text):
        issues.append((FAILED, "Placeholder or replacement characters suggest a failed extraction."))
    if re.search(r"==|=\s*=", text):
        issues.append((WARNING, "Repeated equals signs may indicate a malformed equation."))
    if len(re.findall(r"[A-Za-z]", text)) == 0 and len(re.findall(r"\d", text)) == 0:
        issues.append((FAILED, "The equation contains no letters or digits."))
    return issues


def _table_issues(rows: list[list[str]]) -> list[tuple[str, str]]:
    if not rows:
        return [(FAILED, "The table has no rows.")]
    if len(rows) < 2:
        return [(WARNING, "The table has a header but no data rows.")]
    width = len(rows[0])
    issues = []
    for index, row in enumerate(rows[1:], 2):
        if len(row) != width:
            issues.append((WARNING, f"Row {index} has {len(row)} cells but the header has {width}."))
        if any(not str(cell).strip() for cell in row):
            issues.append((WARNING, f"Row {index} contains an empty cell."))
    if issues:
        # Keep the report readable when many rows have the same problem.
        unique = list(dict.fromkeys(issues))
        return unique[:6]
    return []


HEADER_SYMBOLS = {
    "voltage": "V", "potential difference": "V", "current": "I", "resistance": "R",
    "force": "F", "mass": "m", "acceleration": "a", "probability": "P",
}


def _header_symbol(header: str, allowed: set[str]) -> str | None:
    text = header or ""
    name = re.split(r"\(", text)[0].strip().lower()
    by_name = HEADER_SYMBOLS.get(name)
    match = re.search(r"\(\s*([A-Za-z]+)\s*\)", text)
    token = match.group(1) if match else None
    for candidate in (by_name, token):
        if candidate and candidate in allowed:
            return candidate
    return None


def _numeric_consistency(doc: dict) -> tuple[str, str, list[str]]:
    """Check a common V/I/R table when the document contains Ohm's law."""
    equations = [e for e in doc.get("elements", []) if e.get("type") == "equation"]
    ohm = next((e for e in equations if re.fullmatch(r"\s*V\s*=\s*I\s*[*×]\s*R\s*", e.get("source", ""))), None)
    if not ohm:
        return NOT_EVALUATED, "No supported numerical relationship was available to cross-check.", []
    problems, flagged_ids, checked_ids = [], [], []
    checked = 0
    allowed = {"V", "I", "R"}
    for table in (e for e in doc.get("elements", []) if e.get("type") == "table"):
        rows = (table.get("rep") or {}).get("table") or []
        if len(rows) < 2:
            continue
        headers = rows[0]
        indexes = {}
        for i, header in enumerate(headers):
            symbol = _header_symbol(header, allowed)
            if symbol and symbol not in indexes:
                indexes[symbol] = i
        if len(indexes) != 3:
            continue
        checked_ids.append(table.get("id"))
        for row_number, row in enumerate(rows[1:], 2):
            try:
                voltage = float(row[indexes["V"]])
                current = float(row[indexes["I"]])
                resistance = float(row[indexes["R"]])
            except (ValueError, TypeError, IndexError):
                continue
            if current == 0:
                problems.append(f"Row {row_number} has zero current, so resistance cannot be cross-checked.")
                flagged_ids.append(table.get("id"))
                continue
            computed = voltage / current
            checked += 1
            if abs(computed - resistance) > max(0.05, abs(resistance) * 0.05):
                problems.append(
                    f"Row {row_number}: V/I gives {computed:.3g} but the table lists resistance {resistance:g}."
                )
                flagged_ids.append(table.get("id"))
    if checked == 0:
        return NOT_EVALUATED, "An Ohm's law equation exists, but no table with V, I and R columns could be cross-checked.", checked_ids
    if problems:
        return WARNING, "Numerical cross-check found a possible inconsistency. " + " ".join(problems[:4]), list(dict.fromkeys(flagged_ids))[:4]
    return PASS, f"Voltage divided by current matched the listed resistance within 5% in {checked} table row(s).", list(dict.fromkeys(checked_ids))[:4]


def _visual_checks(doc: dict) -> tuple[str, str, list[str]]:
    ids, problems = [], []
    for element in doc.get("elements", []):
        if element.get("type") not in ("graph", "diagram"):
            continue
        rep = element.get("rep") or {}
        ids.append(element.get("id"))
        if not (rep.get("short") or rep.get("detailed")):
            problems.append(f"{element.get('id')} has no text description.")
        if element.get("type") == "diagram" and not rep.get("labels"):
            problems.append(f"{element.get('id')} lists no labelled parts.")
        if element.get("type") == "graph" and len(rep.get("data") or []) < 2:
            problems.append(f"{element.get('id')} has fewer than two extracted data points.")
    if not ids:
        return NOT_EVALUATED, "The document contains no graph or diagram elements to check.", []
    if problems:
        return WARNING, "Some visual elements need a description or human review. " + " ".join(problems[:6]), ids
    return PASS, f"All {len(ids)} graph/diagram element(s) have a text description; labels and data availability were checked.", ids


def _ocr_check(doc: dict) -> tuple[str, str]:
    diagnostics = doc.get("diagnostics") or {}
    if "ocr_needed" not in diagnostics:
        return NOT_EVALUATED, "This document was processed before OCR diagnostics were recorded. Re-upload it to evaluate this check."
    if diagnostics.get("ocr_needed"):
        if any((e.get("source") or "").strip() for e in doc.get("elements", [])):
            return WARNING, "Some pages appear to contain images without selectable text. OCR is not implemented, so those pages may be incomplete."
        return FAILED, "No selectable text was extracted and OCR is not implemented. A human must use another tool to recover the content."
    return PASS, "No pages with image-only content were detected. OCR was not required for this document."


def _classification_check(doc: dict) -> tuple[str, str]:
    elements = doc.get("elements", [])
    xgb = [e for e in elements if (e.get("classification") or {}).get("method") == "xgboost"]
    rules = [e for e in elements if (e.get("classification") or {}).get("method") in (None, "rules", "rule-based")]
    if xgb:
        low = [e for e in xgb if float((e.get("classification") or {}).get("model_score") or 0) < float((e.get("classification") or {}).get("threshold") or 0.55)]
        if low:
            return WARNING, f"{len(low)} element(s) were predicted by XGBoost below the configured score threshold; the rule-based fallback or human review is needed."
        return PASS, f"XGBoost inference was used for {len(xgb)} element(s); model scores are not calibrated probabilities."
    if rules:
        return NOT_EVALUATED, ("No production XGBoost model was loaded, so the rule-based classifier was used. "
                               "Rule labels are not probabilities, so classification confidence cannot be evaluated numerically.")
    return NOT_EVALUATED, "No classification method was recorded for these elements."


def document_report(doc: dict) -> dict:
    elements = doc.get("elements", [])
    checks = []

    if elements:
        checks.append(_check(
            "extraction", "Extracted content present", PASS,
            f"{len(elements)} content block(s) were extracted from {doc.get('pages', '?')} page(s).",
        ))
    else:
        checks.append(_check(
            "extraction", "Extracted content present", FAILED,
            "No content blocks were extracted. The PDF may be scanned, empty or unsupported.",
        ))

    ocr_status, ocr_detail = _ocr_check(doc)
    checks.append(_check("ocr", "OCR / unsupported document", ocr_status, ocr_detail))

    equation_issues = []
    equation_ids = []
    for element in (e for e in elements if e.get("type") == "equation"):
        for status, detail in _equation_issues(element.get("source", "")):
            equation_issues.append(f"{element.get('id')}: {detail}")
            equation_ids.append(element.get("id"))
    if not any(e.get("type") == "equation" for e in elements):
        checks.append(_check("equations", "Equation validity", NOT_EVALUATED, "The document contains no classified equations.", []))
    elif equation_issues:
        checks.append(_check("equations", "Equation validity", WARNING, " ".join(equation_issues[:6]), equation_ids))
    else:
        checks.append(_check("equations", "Equation validity", PASS, "All classified equations have an equals sign, balanced parentheses and no dangling operators.", [e.get("id") for e in elements if e.get("type") == "equation"]))

    table_ids, table_problems = [], []
    for element in (e for e in elements if e.get("type") == "table"):
        table_ids.append(element.get("id"))
        for status, detail in _table_issues((element.get("rep") or {}).get("table") or []):
            table_problems.append(f"{element.get('id')}: {detail}")
    if not table_ids:
        checks.append(_check("tables", "Table completeness", NOT_EVALUATED, "The document contains no classified tables.", []))
    elif table_problems:
        checks.append(_check("tables", "Table completeness", WARNING, " ".join(table_problems[:6]), table_ids))
    else:
        checks.append(_check("tables", "Table completeness", PASS, "Table rows have consistent cell counts and no empty cells.", table_ids))

    numeric_status, numeric_detail, numeric_ids = _numeric_consistency(doc)
    checks.append(_check("numerics", "Numerical consistency", numeric_status, numeric_detail, numeric_ids))

    visual_status, visual_detail, visual_ids = _visual_checks(doc)
    checks.append(_check("visuals", "Descriptions for visual elements", visual_status, visual_detail, visual_ids))

    classification_status, classification_detail = _classification_check(doc)
    checks.append(_check("classification", "Classification confidence", classification_status, classification_detail))

    checks.append(_check(
        "ai_answers", "AI answer grounding", NOT_EVALUATED,
        "This is checked per tutor answer. Each answer reports whether retrieved document sources supported it; unsupported answers are labelled as general knowledge and flagged.",
    ))
    method = (doc.get("diagnostics") or {}).get("classifier") or {}
    checks.append(_check(
        "classifier_method", "Selected classifier method", PASS,
        f"Selected method: {method.get('method', 'not recorded')}. " +
        (method.get("reason") or "Classification method is recorded in diagnostics."),
    ))

    counts = {status: sum(1 for check in checks if check["status"] == status) for status in STATUSES}
    element_reports = []
    for element in elements:
        element_checks = []
        for item in element.get("checks") or []:
            if isinstance(item, dict):
                element_checks.append({
                    **item,
                    "status": normalise_status(item.get("status")),
                    "detail": item.get("detail", ""),
                })
            else:
                element_checks.append({"check": str(item), "status": NOT_EVALUATED, "detail": "Legacy check entry without structured status."})
        element_reports.append({
            "id": element.get("id"),
            "type": element.get("type"),
            "page": element.get("page"),
            "review": element.get("review"),
            "status": "REVIEW" if any(c["status"] in (WARNING, FAILED) for c in element_checks) else "PASS",
            "heuristic_confidence": element.get("confidence"),
            "checks": element_checks,
        })
    return {
        "doc_id": doc.get("id"),
        "name": doc.get("name"),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {**counts, "elements": len(elements)},
        "checks": checks,
        "elements": element_reports,
        "classifier": method,
        "note": ("Statuses describe checks, not educational effectiveness. The heuristic confidence value is not a calibrated probability. "
                 "Warnings and failures remain available to the existing human-review workflow."),
    }
