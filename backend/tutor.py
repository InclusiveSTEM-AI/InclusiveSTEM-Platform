"""Document-grounded AI tutor.

Design principles:
* Retrieval uses the elements already produced by pipeline.process_pdf. No
  document is re-extracted and no external vector database is required.
* The LLM is optional. With no key (or on any API failure) the tutor falls back
  to extractive local retrieval. It never claims that extractive output is an
  LLM answer.
* Sources include the page and element id, so a student can locate the evidence.
* Answers that are not supported by document excerpts are labelled as general
  knowledge or withheld.
* Follow-up questions use recent conversation turns for retrieval and, when an
  LLM is configured, as chat history.
"""
from __future__ import annotations

import ast
import math
import re
from collections import Counter

import learn
import llm
import pipeline
import quiz

import contextvars

# Optional semantic retriever injected per request by inclusive.services.rag (hybrid with BM25 below).
VECTOR_RETRIEVER = contextvars.ContextVar("vector_retriever", default=None)

MODES = ("standard", "simple", "detail", "steps", "hint", "example", "practice", "check")
MODE_LABELS = {
    "standard": "Explain",
    "simple": "Simpler",
    "detail": "More detail",
    "steps": "Step by step",
    "hint": "Give a hint",
    "example": "Give an example",
    "practice": "Practice question",
    "check": "Check my answer",
}
STOP = set(pipeline.STOP) | {
    "about", "explain", "tell", "show", "give", "want", "learn", "please", "could",
    "would", "should", "does", "document", "pdf", "topic", "mean", "means", "using",
}
VAGUE = {"it", "that", "this", "these", "those", "more", "detail", "simpler", "simple",
         "again", "example", "hint", "why", "how", "continue", "explain", "answer", "one"}
GRAPH_WORDS = {"graph", "chart", "plot", "axis", "trend", "data", "points"}
TABLE_WORDS = {"table", "row", "column", "cell", "values"}
EQUATION_WORDS = {"equation", "formula", "solve", "calculate", "value", "equals"}
DIAGRAM_WORDS = {"diagram", "figure", "circuit", "label", "flowchart", "part"}
TYPE_BOOSTS = {
    "equation": EQUATION_WORDS,
    "table": TABLE_WORDS,
    "graph": GRAPH_WORDS,
    "diagram": DIAGRAM_WORDS,
}

SYMBOL_WORDS = {
    "voltage": "V", "potential difference": "V", "current": "I", "resistance": "R",
    "force": "F", "mass": "m", "acceleration": "a", "energy": "E", "power": "P",
    "probability": "P", "time": "t", "distance": "d", "velocity": "v", "speed": "v",
    "frequency": "f", "wavelength": "λ", "area": "A", "volume": "V", "density": "ρ",
}
UNIT_NAMES = {
    "V": "volts", "A": "amperes", "Ω": "ohms", "ohm": "ohms", "ohms": "ohms",
    "N": "newtons", "J": "joules", "W": "watts", "Hz": "hertz", "m": "metres",
    "cm": "centimetres", "s": "seconds", "kg": "kilograms", "g": "grams",
}

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("’", "'")).strip()


def _terms(text: str) -> list[str]:
    words = re.findall(r"[a-z][a-z0-9']+", (text or "").lower().replace("’", "'"))
    out = []
    for word in words:
        if len(word) < 2 or word in STOP:
            continue
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


def _looks_heading(element: dict) -> bool:
    if element.get("type") != "text":
        return False
    src = _norm(element.get("source", ""))
    if not src or len(src) > 90 or src.endswith((".", "?", "!", ":")):
        return False
    if "=" in src or src.count("\n") > 0:
        return False
    return len(src.split()) <= 12


def _section_map(doc: dict) -> dict:
    """Assign each element to the nearest preceding heading-like text block."""
    current = "Document start"
    mapping = {}
    for element in doc.get("elements", []):
        if _looks_heading(element):
            current = _norm(element.get("source", ""))[:90]
        mapping[element["id"]] = current
    return mapping


def chunk_document(doc: dict) -> list[dict]:
    """Chunk the existing extracted elements (not a second extraction pass)."""
    sections = _section_map(doc)
    chunks = []
    for element in doc.get("elements", []):
        rep = element.get("rep") or {}
        source = _norm(element.get("source", ""))
        kind = element.get("type", "text")
        if not source and not rep.get("detailed"):
            continue
        if kind == "text":
            pieces = [_norm(s) for s in SENT_SPLIT.split(source) if _norm(s)]
            current = ""
            for piece in pieces:
                if current and len(current) + len(piece) > 430:
                    chunks.append({
                        "id": f"c{len(chunks) + 1}", "element_id": element["id"],
                        "page": element.get("page"), "section": sections.get(element["id"], "Document start"),
                        "type": kind, "text": current,
                    })
                    current = ""
                current = (current + " " + piece).strip()
            if current:
                chunks.append({
                    "id": f"c{len(chunks) + 1}", "element_id": element["id"],
                    "page": element.get("page"), "section": sections.get(element["id"], "Document start"),
                    "type": kind, "text": current,
                })
        else:
            extra = rep.get("detailed") or rep.get("short") or ""
            text = source
            if extra and _norm(extra).lower() != source.lower():
                text = (source + ". " + _norm(extra)).strip()
            chunks.append({
                "id": f"c{len(chunks) + 1}", "element_id": element["id"],
                "page": element.get("page"), "section": sections.get(element["id"], "Document start"),
                "type": kind, "text": text[:1400],
            })
    return chunks


def _previous_questions(history: list[dict], limit: int = 3) -> str:
    questions = [m.get("text", "") for m in (history or []) if m.get("role") == "user"]
    return " ".join(questions[-limit:])


def retrieve(doc: dict, question: str, history: list[dict] | None = None, top_k: int = 4) -> tuple[list[dict], list[str]]:
    """Small BM25-style lexical retriever over document chunks."""
    chunks = chunk_document(doc)
    if not chunks:
        return [], []
    q_terms = _terms(question)
    previous = _previous_questions(history or [])
    if len(set(q_terms)) < 3 or any(word in VAGUE for word in _terms(question)):
        q_terms += _terms(previous)
    q_terms = list(dict.fromkeys(q_terms))
    if not q_terms:
        return [], []

    tokenised = [Counter(_terms(c["text"] + " " + c.get("section", ""))) for c in chunks]
    n = len(chunks)
    avg_len = sum(sum(c.values()) for c in tokenised) / n or 1
    df = Counter()
    for counter in tokenised:
        df.update(set(counter))
    # Small-document floor: with only a handful of chunks a term found in most of them gets an IDF near zero and a
    # genuine match would fall under the cutoff. The floor keeps real term matches retrievable.
    idf = {term: max(0.5, math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))) for term in df}
    question_lower = question.lower()
    doc_terms = set(_terms(doc.get("name", "")))
    scored = []
    for chunk, counter in zip(chunks, tokenised):
        length = sum(counter.values()) or 1
        score = 0.0
        for term in q_terms:
            freq = counter.get(term, 0)
            if not freq:
                continue
            score += idf.get(term, 0) * (freq * 2.5) / (freq + 1.5 * (0.25 + 0.75 * length / avg_len))
        matched = score > 0
        # small boosts for explicit content-type requests and exact phrases
        for kind, words in TYPE_BOOSTS.items():
            if chunk["type"] == kind and any(word in question_lower for word in words):
                score += 2.0
        if chunk.get("section") and _norm(chunk["section"]).lower() in question_lower:
            score += 1.5
        if matched:  # the document-name boost may only reorder chunks that already matched the question
            score += 0.3 * sum(1 for term in doc_terms if term in counter)
        if score > 0:
            scored.append((score, chunk))
    scored.sort(key=lambda pair: -pair[0])
    if not scored:
        return _merge_vector([], chunks, question, top_k), q_terms
    cutoff = max(0.3, scored[0][0] * 0.22)
    selected = [chunk for score, chunk in scored[:top_k] if score >= cutoff]
    return _merge_vector(selected, chunks, question, top_k), q_terms


def _merge_vector(lexical: list[dict], chunks: list[dict], question: str, top_k: int) -> list[dict]:
    """Reciprocal-rank fusion of lexical hits with vector hits (when a retriever is active)."""
    fn = VECTOR_RETRIEVER.get()
    if fn is None:
        return lexical
    try:
        vec = fn(question, top_k)  # list of chunk ids, best first
    except Exception:
        return lexical
    by_id = {c["id"]: c for c in chunks}
    score: dict[str, float] = {}
    for rank, c in enumerate(lexical):
        score[c["id"]] = score.get(c["id"], 0) + 1 / (60 + rank)
    for rank, cid in enumerate(vec):
        if cid in by_id:
            score[cid] = score.get(cid, 0) + 1 / (60 + rank)
    ranked = sorted(score, key=lambda k: -score[k])
    return [by_id[k] for k in ranked[:top_k]]


def _source(chunk: dict, index: int) -> dict:
    text = _norm(chunk.get("text", ""))
    return {
        "id": f"S{index}",
        "element_id": chunk.get("element_id"),
        "page": chunk.get("page"),
        "section": chunk.get("section"),
        "type": chunk.get("type"),
        "excerpt": text[:360] + ("…" if len(text) > 360 else ""),
    }


def _sentence_candidates(chunks: list[dict], terms: list[str]) -> list[dict]:
    out = []
    seen = set()
    term_set = set(terms)
    for chunk in chunks:
        for sentence in (_norm(s) for s in SENT_SPLIT.split(chunk["text"]) if _norm(s)):
            if len(sentence) < 8:
                continue
            key = sentence.lower()
            if key in seen:
                continue
            seen.add(key)
            overlap = len(term_set & set(_terms(sentence)))
            out.append({"sentence": sentence, "chunk": chunk, "overlap": overlap})
    out.sort(key=lambda item: (-item["overlap"], item["chunk"].get("page") or 0))
    return out


# ---------------------------------------------------------------- numerical solving
def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _safe_ast(expr: str) -> ast.AST:
    cleaned = (expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
               .replace("≈", "=").strip())
    return ast.parse(cleaned, mode="eval").body


def _eval(node: ast.AST, values: dict[str, float]) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in values:
            raise ValueError(f"Missing value for {node.id}")
        return float(values[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _eval(node.operand, values)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, values), _eval(node.right, values)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right
    raise ValueError("Unsupported expression")


def _symbol_names(doc: dict) -> dict[str, str]:
    """Map a human name (voltage) to the document's symbol (V), when available."""
    mapping = dict(SYMBOL_WORDS)
    text = " ".join(_norm(e.get("source", "")) for e in doc.get("elements", []))
    for name, symbol in re.findall(r"\b([A-Za-z][A-Za-z \-]{1,28})\s*\(\s*([A-Za-z])\s*\)", text):
        clean = name.strip().lower()
        if clean and clean not in {"figure", "table", "eq", "equation"}:
            mapping.setdefault(clean, symbol)
    return mapping


def _unit_for(doc: dict, symbol: str, names: dict[str, str]) -> str | None:
    text = " ".join(_norm(e.get("source", "")) for e in doc.get("elements", []))
    for name, sym in names.items():
        if sym != symbol:
            continue
        match = re.search(rf"\b{re.escape(name)}\s*\(\s*([^)]+)\)", text, re.I)
        if match:
            unit = match.group(1).strip()
            if unit in UNIT_NAMES and unit == symbol:
                return UNIT_NAMES[unit]
            return UNIT_NAMES.get(unit, unit)
        if name in UNIT_NAMES:
            return UNIT_NAMES[name]
    return UNIT_NAMES.get(symbol)


def _fmt_num(value: float) -> str:
    if not math.isfinite(value):
        return "undefined"
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.4f}".rstrip("0").rstrip(".")


def solve_numeric(doc: dict, question: str) -> dict | None:
    """Solve a simple one-unknown problem using an equation *from the document*.

    This deliberately supports only simple relationships (one unknown, + - * /
    and integer powers). It is transparent: the steps are returned so a student
    can check the arithmetic. If the document has no suitable equation, returns
    None rather than inventing one.
    """
    elements = [e for e in doc.get("elements", []) if e.get("type") == "equation"]
    if not elements:
        return None
    names = _symbol_names(doc)
    assignments: dict[str, float] = {}
    for symbol, value in re.findall(r"\b([A-Za-z])\s*=\s*(-?\d+(?:\.\d+)?)", question):
        assignments[symbol] = float(value)
    for symbol, value in re.findall(r"\b([A-Za-z])\s+(?:is|equals)\s*(-?\d+(?:\.\d+)?)", question):
        assignments[symbol] = float(value)
    for name, value in re.findall(r"\b([A-Za-z][A-Za-z \-]{2,28}?)\s*(?:is|=|of)\s*(-?\d+(?:\.\d+)?)", question, re.I):
        symbol = names.get(name.strip().lower())
        if symbol:
            assignments[symbol] = float(value)

    requested = set(re.findall(r"(?:what is|find|calculate|solve for|compute)\s+([A-Za-z])\b", question, re.I))
    for word, symbol in names.items():
        if re.search(rf"\b{re.escape(word)}\b", question, re.I):
            requested.add(symbol)

    for element in elements:
        source = _norm(element.get("source", ""))
        if source.count("=") != 1:
            continue
        left, right = [part.strip() for part in source.split("=", 1)]
        try:
            lhs_ast, rhs_ast = _safe_ast(left), _safe_ast(right)
        except (SyntaxError, ValueError):
            continue
        symbols = {name for name in (lhs_ast, rhs_ast) for name in _names(name)}
        if not symbols:
            continue
        candidates = [s for s in symbols if s not in assignments]
        unknown = None
        for symbol in candidates:
            if symbol in requested:
                unknown = symbol
                break
        if unknown is None and len(candidates) == 1:
            unknown = candidates[0]
        if unknown is None or unknown in assignments:
            continue

        result = None
        solution_formula = None
        try:
            lhs_names, rhs_names = _names(lhs_ast), _names(rhs_ast)
            if unknown not in lhs_names and unknown not in rhs_names:
                continue
            if isinstance(lhs_ast, ast.Name) and lhs_ast.id == unknown and unknown not in rhs_names:
                result = _eval(rhs_ast, assignments)
                solution_formula = f"{unknown} = {left.split('=', 1)[1].strip()}"
            elif isinstance(rhs_ast, ast.Name) and rhs_ast.id == unknown and unknown not in lhs_names:
                result = _eval(lhs_ast, assignments)
                solution_formula = f"{unknown} = {left.strip()}"
            elif isinstance(lhs_ast, ast.Name) and lhs_ast.id in assignments and unknown in rhs_names:
                if isinstance(rhs_ast, ast.BinOp):
                    left_names = _names(rhs_ast.left)
                    right_names = _names(rhs_ast.right)
                    op = rhs_ast.op
                    if unknown in left_names and unknown not in right_names:
                        other = _eval(rhs_ast.right, assignments)
                        if isinstance(op, ast.Mult):
                            result, formula = assignments[lhs_ast.id] / other, f"{unknown} = {lhs_ast.id} / {_expr_text(rhs_ast.right)}"
                        elif isinstance(op, ast.Div):
                            result, formula = assignments[lhs_ast.id] * other, f"{unknown} = {lhs_ast.id} × {_expr_text(rhs_ast.right)}"
                        elif isinstance(op, ast.Add):
                            result, formula = assignments[lhs_ast.id] - other, f"{unknown} = {lhs_ast.id} − {_expr_text(rhs_ast.right)}"
                        elif isinstance(op, ast.Sub):
                            result, formula = assignments[lhs_ast.id] + other, f"{unknown} = {lhs_ast.id} + {_expr_text(rhs_ast.right)}"
                        elif isinstance(op, ast.Pow):
                            result, formula = assignments[lhs_ast.id] ** (1 / other), f"{unknown} = {lhs_ast.id} to the power of 1/{_expr_text(rhs_ast.right)}"
                        solution_formula = formula
                    elif unknown in right_names and unknown not in left_names:
                        other = _eval(rhs_ast.left, assignments)
                        if isinstance(op, ast.Mult):
                            result, formula = assignments[lhs_ast.id] / other, f"{unknown} = {lhs_ast.id} / {_expr_text(rhs_ast.left)}"
                        elif isinstance(op, ast.Div):
                            result, formula = other / assignments[lhs_ast.id], f"{unknown} = {_expr_text(rhs_ast.left)} / {lhs_ast.id}"
                        elif isinstance(op, ast.Add):
                            result, formula = assignments[lhs_ast.id] - other, f"{unknown} = {lhs_ast.id} − {_expr_text(rhs_ast.left)}"
                        elif isinstance(op, ast.Sub):
                            result, formula = other - assignments[lhs_ast.id], f"{unknown} = {_expr_text(rhs_ast.left)} − {lhs_ast.id}"
                        solution_formula = formula
            elif isinstance(lhs_ast, ast.Name) and lhs_ast.id == unknown and not rhs_names:
                result = _eval(rhs_ast, assignments)
        except (ValueError, ZeroDivisionError, OverflowError):
            result = None
        if result is None or not math.isfinite(result):
            continue

        unit = _unit_for(doc, unknown, names)
        givens = ", ".join(f"{symbol} = {_fmt_num(value)}" for symbol, value in sorted(assignments.items()) if symbol in symbols)
        rearranged = solution_formula or f"{unknown} = {_fmt_num(result)}"
        steps = [
            f"Start from the equation given in the document: {source}.",
            f"Use the values provided in the question: {givens}.",
            f"Solve for {unknown}: {rearranged}.",
            f"Substitute and calculate: {unknown} = {_fmt_num(result)}" + (f" {unit}" if unit else "") + ".",
        ]
        return {
            "equation": source, "unknown": unknown, "givens": assignments,
            "result": result, "display": _fmt_num(result), "unit": unit,
            "steps": steps, "element_id": element.get("id"), "page": element.get("page"),
        }
    return None


def _expr_text(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Constant):
        return _fmt_num(float(node.value))
    if isinstance(node, ast.BinOp):
        ops = {ast.Add: "+", ast.Sub: "−", ast.Mult: "×", ast.Div: "÷", ast.Pow: "^"}
        return f"({_expr_text(node.left)} {ops.get(type(node.op), '?')} {_expr_text(node.right)})"
    return "?"


# ---------------------------------------------------------------- local answers
def _support(grounded: bool, detail: str, status: str, needs_review: bool = False) -> dict:
    return {"status": status, "detail": detail, "grounded": grounded, "needs_review": needs_review}


def _glossary_answer(question: str) -> tuple[str, str] | None:
    q = question.lower()
    matches = []
    for group in learn.GLOSSARY.values():
        for term, meaning in group.items():
            if re.search(rf"\b{re.escape(term)}s?\b", q):
                matches.append((term, meaning))
    if not matches:
        return None
    unique = list(dict.fromkeys(matches))[:2]
    body = " ".join(f"{term.capitalize()}: {meaning}" for term, meaning in unique)
    return body, "General knowledge (not from this document): "


def _local_answer(doc: dict, question: str, mode: str, history: list[dict], element_id: str | None) -> dict:
    numeric = solve_numeric(doc, question) if mode not in ("practice", "example") else None
    if numeric and not element_id:
        sources = [{
            "id": "S1", "element_id": numeric["element_id"], "page": numeric["page"],
            "section": "Equation", "type": "equation", "excerpt": numeric["equation"],
        }]
        if mode == "hint":
            givens = ", ".join(f"{k} = {v:g}" for k, v in numeric["givens"].items())
            answer = (f"Hint: start from the document's equation {numeric['equation']}. "
                      f"The values you have are {givens}. Rearrange the equation for {numeric['unknown']} "
                      f"instead of guessing the answer, then substitute the values. Try it before asking for the full solution.")
            return {
                "answer": answer, "sources": sources, "grounded": True,
                "support": _support(True, "A hint is based on the document equation; the final answer is not revealed.", "PASS"),
            }
        answer = " ".join(numeric["steps"]) if mode in ("standard", "steps", "detail") else (
            f"{numeric['steps'][0]} {numeric['steps'][-1]}"
        )
        return {
            "answer": answer, "sources": sources, "grounded": True,
            "support": _support(True, "The calculation uses an equation and values found in the question/document.", "PASS"),
            "calculation": numeric,
        }

    chunks, terms = retrieve(doc, question, history)
    if element_id:
        element = next((e for e in doc.get("elements", []) if e.get("id") == element_id), None)
        if element:
            rep = element.get("rep") or {}
            text = rep.get("detailed") or rep.get("short") or element.get("source", "")
            source = {
                "id": "S1", "element_id": element_id, "page": element.get("page"),
                "section": "Selected element", "type": element.get("type"), "excerpt": _norm(text)[:360],
            }
            return {
                "answer": _norm(text), "sources": [source], "grounded": True,
                "support": _support(True, "The answer is the accessible description of the selected element.", "PASS"),
            }

    if mode == "practice":
        qs = quiz.build_quiz(doc).get("questions", [])
        if qs:
            q = qs[0]
            options = ""
            if q["type"] in ("mcq", "truefalse"):
                options = " Options: " + "; ".join(f"{i + 1}. {o}" for i, o in enumerate(q["options"])) + "."
            hint = _hint_for_prompt(q, doc)
            return {
                "answer": f"Practice question: {q['prompt']}{options} {hint} You can answer it in the Practice tab, where progress is saved.",
                "sources": [], "grounded": True,
                "support": _support(True, "The question is generated from the document by the existing quiz generator; no answer is revealed here.", "PASS"),
            }
        return {
            "answer": "This document did not contain enough content to generate a practice question.",
            "sources": [], "grounded": False,
            "support": _support(False, "No questions could be generated from the extracted content.", "NOT_EVALUATED"),
        }

    if chunks:
        candidates = _sentence_candidates(chunks, terms)
        if mode == "hint":
            first = candidates[0] if candidates else None
            source = _source(chunks[0], 1)
            where = f"page {source['page']}" if source.get("page") else "the document"
            hint = (f"Hint: look at {where}. The relevant passage begins with: "
                    f"“{_norm(chunks[0]['text'])[:150]}…” Try to explain that idea in your own words before asking for the answer.")
            if first:
                hint += f" One supporting sentence mentions “{first['sentence'][:120]}…”"
            return {
                "answer": hint, "sources": [source], "grounded": True,
                "support": _support(True, "A hint is based on a retrieved document excerpt; the full answer is not revealed.", "PASS"),
            }
        limit = {"simple": 2, "detail": 5, "example": 3}.get(mode, 3)
        if mode == "example":
            # Prefer passages introduced as an example in the document.
            examples = [c for c in candidates if re.search(r"(?i)\b(example|for instance|worked|suppose)\b", c["sentence"])]
            candidates = examples or candidates
        picked = []
        used_sources = {}
        for candidate in candidates:
            if candidate["sentence"] in [p["sentence"] for p in picked]:
                continue
            picked.append(candidate)
            used_sources[candidate["chunk"]["element_id"]] = candidate["chunk"]
            if len(picked) >= limit:
                break
        body = " ".join(item["sentence"] for item in picked)
        if mode == "example" and not re.search(r"(?i)\bexample\b", body):
            body = "The document does not label a worked example near this passage. Relevant document wording: " + body
        if mode == "simple":
            body = ("Demo mode cannot paraphrase, so here is the most relevant original wording: " + body)
        sources = [_source(chunk, i + 1) for i, chunk in enumerate(list(used_sources.values())[:limit])]
        return {
            "answer": body, "sources": sources, "grounded": True,
            "support": _support(
                True,
                "The answer reuses sentences from the retrieved document excerpts; it is extractive, not generated.",
                "PASS",
            ),
        }

    glossary = _glossary_answer(question)
    if glossary:
        body, prefix = glossary
        return {
            "answer": prefix + body + " No passage in the uploaded document supports a specific answer to this question.",
            "sources": [], "grounded": False,
            "support": _support(False, "The answer comes from the small built-in glossary, not from the uploaded document.", "WARNING"),
        }

    return {
        "answer": ("I could not find supporting information for that question in the uploaded document. "
                   "In demo mode I can only use the document's extracted text and a small built-in glossary, so I will not invent an answer. "
                   "Try rephrasing the question, open Learn Mode for the document's own explanations, or configure an LLM API key for broader general-knowledge tutoring."),
        "sources": [], "grounded": False,
        "support": _support(False, "No supporting document passage was found, so no factual answer was given.", "NOT_EVALUATED"),
    }


def _hint_for_prompt(question: dict, doc: dict) -> str:
    basis = question.get("basis")
    if basis == "general":
        return "Hint: this is a general glossary question, not a passage from the document."
    if question.get("type") == "fill":
        return "Hint: the missing term is defined in the document's Key concepts section."
    if question.get("type") == "truefalse":
        return "Hint: compare the statement with the graph or table description in Learn Mode."
    if question.get("type") == "concept":
        return "Hint: include the key idea from the document's definition, then compare with the model answer."
    return "Hint: find the relevant definition or data description in Learn Mode before choosing."


# ---------------------------------------------------------------- LLM answers
def _llm_system(mode: str) -> str:
    style = {
        "simple": "Use short sentences, everyday words and a small number of steps. Avoid jargon where possible.",
        "detail": "Give a fuller explanation with the relevant detail a student would need, while staying concise.",
        "steps": "Present a clear numbered step-by-step solution. Each step must follow from the previous one.",
        "hint": "Do not reveal the final answer. Give one or two useful hints and point to the relevant section.",
        "example": "Give a concrete example or analogy. Clearly label invented illustrative examples as general knowledge, not document facts.",
        "practice": "Create one practice question with a hint. Do not reveal the answer immediately.",
        "check": "Evaluate the student's answer only against the document excerpts. If the excerpts are insufficient, say so.",
    }.get(mode, "Give a clear, direct explanation with a short conclusion.")
    return (
        "You are InclusiveSTEM AI Tutor, a patient STEM tutor for a student who may be blind, have low vision, "
        "dyslexia, a hearing impairment or a motor disability. You are not a substitute for a teacher and you "
        "must not invent facts, page numbers or document content.\n\n"
        "GROUNDING RULES:\n"
        "1. Document excerpts are supplied as numbered sources. Claims about the uploaded document must be "
        "supported by those excerpts and cited inline as [Source 1], [Source 2], etc.\n"
        "2. If the excerpts do not answer the question, say clearly: 'The uploaded document does not contain "
        "enough information to answer that.' Then, only if you can answer from general knowledge, start a new "
        "paragraph exactly with 'From general knowledge (not from the document):'.\n"
        "3. Never mix document claims and general knowledge in the same sentence without the label.\n"
        "4. Do not claim that the document says something that is absent from the excerpts.\n"
        "5. Do not mention that you are an AI language model in the answer. Keep it useful and friendly.\n\n"
        "ACCESSIBILITY:\n"
        "Answer in plain text suitable for text-to-speech. No markdown tables, no code fences, no emoji and no "
        "special symbols that read badly aloud. Use short paragraphs; numbered steps only when useful. Explain "
        "equations in words as well as symbols. The same answer will be shown as text and read aloud.\n\n"
        f"MODE INSTRUCTION: {style}\n"
    )


def _llm_user(question: str, chunks: list[dict], history: list[dict], mode: str) -> str:
    context = []
    for index, chunk in enumerate(chunks, 1):
        context.append(
            f"[Source {index}] Page {chunk.get('page')}; section: {chunk.get('section')}; type: {chunk.get('type')}\n"
            f"{chunk.get('text', '')[:1200]}"
        )
    context_text = "\n\n".join(context) if context else "No relevant document excerpts were retrieved."
    turns = []
    for message in (history or [])[-6:]:
        role = "Student" if message.get("role") == "user" else "Tutor"
        turns.append(f"{role}: {str(message.get('text', ''))[:600]}")
    history_text = "\n".join(turns) if turns else "No previous turns."
    return (
        f"DOCUMENT EXCERPTS:\n{context_text}\n\n"
        f"RECENT CONVERSATION:\n{history_text}\n\n"
        f"STUDENT QUESTION (mode: {mode}):\n{question}"
    )


def _answer_with_llm(doc: dict, question: str, mode: str, history: list[dict], element_id: str | None) -> dict:
    chunks, _ = retrieve(doc, question, history)
    if element_id:
        element = next((e for e in doc.get("elements", []) if e.get("id") == element_id), None)
        if element:
            rep = element.get("rep") or {}
            text = rep.get("detailed") or rep.get("short") or element.get("source", "")
            chunks = [{
                "element_id": element_id, "page": element.get("page"), "section": "Selected element",
                "type": element.get("type"), "text": _norm(text),
            }] + chunks
    try:
        text = llm.complete(_llm_system(mode), _llm_user(question, chunks, history, mode), max_tokens=850)
    except llm.LLMError as exc:
        raise
    sources = [_source(chunk, i + 1) for i, chunk in enumerate(chunks)]
    if not sources and "general knowledge (not from the document)" not in text.lower():
        text = "From general knowledge (not from the document): " + text
    if sources:
        support = _support(
            True,
            "The answer was generated from the retrieved document excerpts shown in the sources. Check the cited passages; generation is not a guarantee of factual accuracy.",
            "PASS",
        )
    else:
        support = _support(
            False,
            "No document excerpt supported this answer, so it was labelled as general knowledge. It needs human review before being treated as document-grounded.",
            "WARNING",
            needs_review=True,
        )
    return {"answer": text, "sources": sources, "grounded": bool(sources), "support": support}


def answer_tutor(
    doc: dict,
    question: str,
    mode: str = "standard",
    history: list[dict] | None = None,
    element_id: str | None = None,
) -> dict:
    """Answer a question about one processed document. Never raises for API errors."""
    question = _norm(question)
    mode = mode if mode in MODES else "standard"
    history = history or []
    cfg = llm.status()
    result: dict
    warning = None
    llm_used = False
    llm_error = None

    if cfg["configured"]:
        try:
            result = _answer_with_llm(doc, question, mode, history, element_id)
            llm_used = True
        except llm.LLMRateLimited as exc:
            llm_error = str(exc)
            result = _local_answer(doc, question, mode, history, element_id)
        except llm.LLMAuthError as exc:
            llm_error = str(exc)
            result = _local_answer(doc, question, mode, history, element_id)
        except llm.LLMUnavailable as exc:
            llm_error = str(exc)
            result = _local_answer(doc, question, mode, history, element_id)
        except llm.LLMError as exc:
            llm_error = str(exc)
            result = _local_answer(doc, question, mode, history, element_id)
        except Exception as exc:  # defensive: the tutor must still work
            llm_error = f"Unexpected LLM error: {type(exc).__name__}."
            result = _local_answer(doc, question, mode, history, element_id)
        if llm_error:
            warning = f"{llm_error} The answer below uses local document search instead."
    else:
        result = _local_answer(doc, question, mode, history, element_id)

    if llm_used:
        provider = cfg["provider"]
        demo_mode = False
        notice = None
    else:
        provider = "local-retrieval"
        demo_mode = True
        notice = ("Demo mode: no LLM is being used. This answer reuses the document's own wording "
                  "(or the built-in glossary) rather than generating new tutoring language.")
    return {
        **result,
        "mode": mode,
        "mode_label": MODE_LABELS.get(mode, mode),
        "provider": provider,
        "demo_mode": demo_mode,
        "llm_used": llm_used,
        "llm": cfg,
        "history_used": len(history[-6:]),
        "warning": warning,
        "notice": notice,
    }


def status() -> dict:
    info = llm.status()
    return {
        **info,
        "modes": [{"id": key, "label": label} for key, label in MODE_LABELS.items()],
        "retrieval": "Lexical BM25-style search over the existing pipeline's extracted elements; page and element citations are returned.",
        "grounding_policy": "Document claims must cite retrieved sources. Unsupported answers are labelled as general knowledge or withheld.",
    }
