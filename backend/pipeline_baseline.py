"""Rule-based prototype: Understand -> Classify -> Route -> Convert -> Verify -> Review.

The rule-based classification path remains the default. content_classifier.py
adds optional XGBoost inference; it is used only when a model marked
production_ready is present, otherwise the rules stay active.
"""
import re, time, uuid, os, json, urllib.request

try:
    import fitz  # PyMuPDF
except ImportError:  # graceful fallback
    fitz = None

try:
    import content_classifier
except Exception:  # the ML module must never prevent the rule-based app from starting
    content_classifier = None

SPOKEN = {"=": " equals ", "+": " plus ", "-": " minus ", "*": " times ", "×": " times ",
          "/": " divided by ", "^": " to the power of ", "Ω": " ohms", "≈": " approximately equals "}
DOMAINS = {"physics": "voltage current force energy", "mathematics": "triangle angle algebra",
           "chemistry": "molecule reaction acid", "biology": "cell membrane nucleus",
           "computer_science": "algorithm flowchart loop", "general_science": "hypothesis experiment"}


def classify(block: str) -> str:
    t = block.strip()
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    lower = t.lower()

        # Ignore textbook headers/reprint notices.
    if re.match(r"(?i)^reprint\s+\d{4}[-–]\d{2}$", t):
        return "text"

        # ---------------------------------------------------------
    # 1. GRAPH
    # ---------------------------------------------------------
    graph_caption = re.match(
        r"(?i)^(figure|fig\.?)\s*\d+.*",
        t
    )

    if graph_caption:
        if any(word in lower for word in [
            "graph",
            "plot",
            "x-axis",
            "y-axis",
            "versus",
            " vs ",
            "variation"
        ]):
            return "graph"

    if len(lines) <= 3:
        if re.search(
            r"(?i)\b(graph of|graph showing|plot of|plot showing)\b",
            t
        ):
            return "graph"

    
    # ---------------------------------------------------------
    # 2. DIAGRAM
    # ---------------------------------------------------------
    diagram_caption = re.match(
        r"(?i)^(figure|fig\.?|diagram|circuit)\s*\d*",
        t
    )

    if diagram_caption:
        if not any(word in lower for word in
                   ["graph", "plot", "x-axis", "y-axis",
                    "versus", " vs ", "variation"]):
            return "diagram"

    if any(word in lower for word in
           ["schematic diagram", "block diagram",
            "flowchart", "illustration of"]):
        return "diagram"

    # ---------------------------------------------------------
    # 3. TABLE
    # ---------------------------------------------------------
    # A table caption by itself is a table.
    if re.match(r"(?i)^table\s+\d+(\.\d+)*\s*$", t):
        return "table"

    # Captions such as:
    # TABLE 5.1 THE DIPOLE ANALOGY
    if re.match(r"(?i)^table\s+\d+(\.\d+)*\s+.+$", t):
        return "table"

    # Pipe-separated rows are strong table evidence.
    if len(lines) >= 3:
        pipe_lines = sum("|" in line for line in lines)

        if pipe_lines >= 2:
            return "table"

    # Textbook tables are sometimes extracted one cell/row per line.
    # Require several column/header keywords together rather than
    # merely seeing the word "table" in a paragraph.
    table_headers = [
        "physical quantity",
        "symbol",
        "nature",
        "dimensions",
        "units",
        "remarks",
        "property",
        "value",
    ]

    header_matches = sum(
        1 for word in table_headers
        if word in lower
    )

    if len(lines) >= 4 and header_matches >= 3:
        return "table"

    # ---------------------------------------------------------
    # 4. EQUATION
    # ---------------------------------------------------------
    if len(lines) == 1:
        compact = re.sub(r"\s+", " ", t)

        # Normal equation containing "=".
        if (
            re.search(r"[A-Za-z0-9)]\s*=\s*[A-Za-z0-9(]", compact)
            and len(compact) < 180
            and not compact.endswith(".")
        ):
            return "equation"

        # Mathematical operators/symbols.
        if (
            re.search(r"[=+\-*/^√×÷≤≥∝∫ΣΔμλπ]", compact)
            and re.search(r"\d|[A-Za-z]", compact)
            and len(compact) < 120
            and not compact.endswith(".")
        ):
            words = compact.split()

            if len(words) <= 20:
                return "equation"

    # Multi-line equations.
    if len(lines) <= 4:
        math_lines = 0

        for line in lines:
            if (
                re.search(r"=", line)
                and re.search(r"\d|[A-Za-z]", line)
                and len(line) < 120
            ):
                math_lines += 1

        if math_lines >= 2:
            return "equation"

    # ---------------------------------------------------------
    # 5. DEFAULT
    # ---------------------------------------------------------
    return "text"
def classify_content(block: str, features=None):
    """Return (label, diagnostic). Uses XGBoost only when a valid model is loaded.

    Diagnostic output records the selected method and a fallback reason. A rule
    label is never presented as a calibrated probability.
    """
    rule = classify(block)
    if content_classifier is None:
        return rule, {"method": "rules", "label": rule, "fallback_reason": "ML module unavailable; rule-based classifier used."}
    try:
        feats = features if features is not None else content_classifier.extract_features(block)
        prediction = content_classifier.predict(feats)
    except RuntimeError as exc:
        return rule, {
            "method": "rules", "label": rule,
            "fallback_reason": str(exc),
            "note": "Rule-based classification is active.",
        }
    if prediction.get("accepted"):
        return prediction["label"], {
            "method": "xgboost",
            "label": prediction["label"],
            "model_score": prediction["score"],
            "threshold": prediction["threshold"],
            "score_note": prediction.get("score_note"),
            "fallback_reason": None,
        }
    return rule, {
        "method": "rules",
        "label": rule,
        "model_label": prediction.get("label"),
        "model_score": prediction.get("score"),
        "threshold": prediction.get("threshold"),
        "fallback_reason": "XGBoost model score was below the configured threshold, so the rule-based label was used.",
        "score_note": prediction.get("score_note"),
    }


def to_latex(t):
    s = t.replace("×", r"\times ").replace("Ω", r"\Omega ").replace("≈", r"\approx ")
    return re.sub(r"(\w+)\^(\w+)", r"\1^{\2}", s)


def speak_math(t):
    for k, v in SPOKEN.items():
        t = t.replace(k, v)
    return re.sub(r"\s+", " ", t).strip()


def convert(kind, src):
    if kind == "equation":
        sp = speak_math(src)
        return {"latex": to_latex(src), "short": f"Equation: {sp}.",
                "detailed": f"The equation reads: {sp}. Each letter is a quantity; the equals sign relates both sides."}
    if kind == "table":
        rows = [[c.strip() for c in l.split("|")] for l in src.splitlines() if l.strip()]
        head, body = rows[0], rows[1:]
        desc = f"Table with {len(body)} rows and {len(head)} columns: {', '.join(head)}."
        det = desc + " " + " ".join(f"Row {i+1}: " + ", ".join(f"{h} {v}" for h, v in zip(head, r)) + "." for i, r in enumerate(body))
        return {"table": rows, "short": desc, "detailed": det}
    if kind == "graph":
        ax = re.search(r"x-axis:\s*([^;]+);\s*y-axis:\s*([^;.]+)", src, re.I)
        pts = [(float(a), float(b)) for a, b in re.findall(r"\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", src)]
        xl, yl = (ax.group(1).strip(), ax.group(2).strip()) if ax else (None, None)
        trend = "unknown"
        if len(pts) >= 2:
            trend = "increasing" if pts[-1][1] > pts[0][1] else "decreasing" if pts[-1][1] < pts[0][1] else "flat"
        short = f"Graph of {yl or 'y'} versus {xl or 'x'}; trend {trend}."
        det = short + (f" {len(pts)} points, from {pts[0]} to {pts[-1]}." if pts else " No data points could be extracted.")
        return {"axes": {"x": xl, "y": yl}, "data": pts, "trend": trend, "svg": tactile_svg(pts),
                "short": short, "detailed": det}
    if kind == "diagram":
        caption = re.sub(r"\s+", " ", src)
        labels = re.findall(r"(?i)labels?:\s*([^.]+)", src)
        return {"labels": [x.strip() for x in labels[0].split(",")] if labels else [],
                "short": f"Diagram: {caption[:120]}", "detailed": f"Diagram description from caption: {caption}"}
    return {"short": src[:160], "detailed": src}


def tactile_svg(pts):
    """Tactile-ready digital representation (prototype; NOT physically validated)."""
    if len(pts) < 2:
        return ""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    sx = lambda x: 20 + 260 * (x - min(xs)) / ((max(xs) - min(xs)) or 1)
    sy = lambda y: 180 - 160 * (y - min(ys)) / ((max(ys) - min(ys)) or 1)
    line = " ".join(f"{sx(x):.0f},{sy(y):.0f}" for x, y in pts)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200"><path d="M20 20V180H280" fill="none" stroke="#000" stroke-width="4"/>'
            f'<polyline points="{line}" fill="none" stroke="#000" stroke-width="3"/></svg>')


def verify(kind, src, rep):
    """Return (checks, heuristic confidence).

    Check statuses are PASS, WARNING, FAILED or NOT_EVALUATED. Confidence is a
    heuristic ratio used for the existing review workflow; it is NOT a calibrated
    probability or an accuracy score.
    """
    checks = []

    def add(name, status, detail=""):
        checks.append({"check": name, "status": status, "detail": detail})

    described = bool(rep.get("short") or rep.get("detailed"))
    add("Representation generated", "PASS" if described else "FAILED",
        "An accessible description was generated." if described else "No accessible description was generated.")
    if kind == "equation":
        add("LaTeX available", "PASS" if rep.get("latex") else "WARNING",
            "A LaTeX form was produced." if rep.get("latex") else "No LaTeX form was produced.")
        valid = bool(re.search(r"[=≈]", src or ""))
        add("Equation structure", "PASS" if valid else "FAILED",
            "An equals sign was found." if valid else "The block has no equals sign.")
    if kind == "table":
        rows = rep.get("table") or []
        n = len(rows[0]) if rows else 0
        add("Row/column count", "PASS" if len(rows) > 1 else "WARNING",
            f"{len(rows)} row(s), {n} column(s)." if rows else "No rows were extracted.")
        add("Consistent columns", "PASS" if rows and all(len(r) == n for r in rows) else "WARNING",
            "All rows have the same number of cells." if rows and all(len(r) == n for r in rows) else "Some rows have a different number of cells.")
        empty = any(not str(cell).strip() for row in rows[1:] for cell in row)
        add("No empty table cells", "WARNING" if empty else "PASS" if rows else "NOT_EVALUATED",
            "At least one data cell is empty." if empty else "No empty data cells were found." if rows else "No table data.")
    if kind == "graph":
        axes = rep.get("axes") or {}
        add("Axis information", "PASS" if axes.get("x") and axes.get("y") else "WARNING",
            "Both axes are labelled." if axes.get("x") and axes.get("y") else "One or both axes are missing from the extracted caption.")
        points = rep.get("data") or []
        add("Data extracted", "PASS" if len(points) >= 2 else "WARNING",
            f"{len(points)} data point(s) extracted." if points else "No data points could be extracted.")
    if kind == "diagram":
        labels = rep.get("labels") or []
        add("Labels detected", "PASS" if labels else "WARNING",
            f"{len(labels)} label(s) detected." if labels else "No labels were detected; a human description is needed.")
    if kind == "text":
        content = bool((src or "").strip())
        add("Content retained", "PASS" if content else "FAILED",
            "The source text is non-empty." if content else "The source text is empty.")

    evaluated = [c for c in checks if c["status"] != "NOT_EVALUATED"]
    confidence = round(sum(c["status"] == "PASS" for c in evaluated) / len(evaluated), 2) if evaluated else 0.0
    return checks, confidence


def build_element(doc_id, page, i, kind, src, features=None, classification=None):
    rep = convert(kind, src)
    checks, conf = verify(kind, src, rep)
    needs = any(c["status"] != "PASS" for c in checks)
    if classification is None:
        classification = {"method": "rule-based", "label": kind}
    return {"id": f"{doc_id}-p{page}-e{i}", "page": page, "type": kind, "source": src.strip(), "rep": rep,
            "checks": checks, "confidence": conf, "status": "REVIEW" if needs else "PASS",
            "review": "pending" if needs else "not_required",
            "classification": classification, "features": features or {}}


def _page_visual_stats(page):
    """Collect page-level visual features once per page for feature engineering."""
    images = []
    try:
        images = page.get_images(full=True)
    except Exception:
        images = []
    drawings = []
    try:
        drawings = page.get_drawings()
    except Exception:
        drawings = []
    page_area = max(1.0, float(page.rect.width * page.rect.height))
    image_area = 0.0
    for image in images:
        try:
            bbox = page.get_image_bbox(image)
            rect = bbox & page.rect
            if not rect.is_empty:
                image_area += max(0.0, float(rect.width * rect.height))
        except Exception:
            continue
    line_items = 0
    for drawing in drawings:
        for item in drawing.get("items", []):
            if item and item[0] in ("l", "re", "qu", "c"):
                line_items += 1
    return {
        "image_count": len(images),
        "drawing_count": len(drawings),
        "line_drawing_count": line_items,
        "image_coverage": round(min(1.0, image_area / page_area), 4),
    }


def process_pdf(data: bytes, name: str):
    if fitz is None:
        raise RuntimeError("PyMuPDF not installed")
    t0, doc_id, els = time.time(), uuid.uuid4().hex[:6], []
    pdf = fitz.open(stream=data, filetype="pdf")
    diagnostics = {
        "pages_with_images": 0,
        "pages_without_text": 0,
        "images_total": 0,
        "drawings_total": 0,
        "ocr_needed": False,
        "ocr_note": "OCR is not implemented in this MVP. Pages without selectable text are flagged for review.",
    }
    for pn, page in enumerate(pdf, 1):
        visual = _page_visual_stats(page)
        blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
        if visual["image_count"]:
            diagnostics["pages_with_images"] += 1
        diagnostics["images_total"] += visual["image_count"]
        diagnostics["drawings_total"] += visual["drawing_count"]
        if not blocks:
            diagnostics["pages_without_text"] += 1
            if visual["image_count"]:
                diagnostics["ocr_needed"] = True
        for b in blocks:
            width, height = max(0.0, b[2] - b[0]), max(0.0, b[3] - b[1])
            features = {
                **visual,
                "aspect_ratio": round(width / height, 4) if height else 0.0,
                "block_area": round(width * height, 3),
            }
            kind, classification = classify_content(b[4], features)
            els.append(build_element(doc_id, pn, len(els) + 1, kind, b[4], features, classification))
    alltext = " ".join(e["source"] for e in els).lower()
    domain = max(DOMAINS, key=lambda d: sum(w in alltext for w in DOMAINS[d].split())) if alltext.strip() else "general_science"
    if content_classifier is not None:
        try:
            diagnostics["classifier"] = content_classifier.status()
        except Exception as exc:
            diagnostics["classifier"] = {"method": "rules", "available": False, "reason": f"Classifier diagnostics failed: {exc}"}
    else:
        diagnostics["classifier"] = {"method": "rules", "available": False, "reason": "ML module unavailable."}
    if diagnostics["pages_without_text"] and not diagnostics["ocr_needed"]:
        diagnostics["ocr_note"] = "Some pages had no selectable text blocks; check whether they contain content that was missed."
    return {"id": doc_id, "name": name, "domain": domain, "pages": len(pdf), "elements": els,
            "seconds": round(time.time() - t0, 2), "demo": False, "diagnostics": diagnostics}


STOP = set(("the a an of to in on at is are was were be been being and or but if then that this these those it "
            "its as by for with from into about over under can could will would should shall may might must do does "
            "did done has have had having not no nor yes you your yours we our ours they their theirs he she his her "
            "hers them him me my mine us i am so such also more most very just only than too there here which who whom "
            "whose when where why how what whatever some any each every both few many much between within without").split())


def _keywords(text):
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in STOP}


def _sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [s.strip() for s in parts if len(s.strip()) > 2]


LEAD = re.compile(r"^(i want to |i would like to |i'd like to |can you |could you |please |lets |let us |tell me about "
                  r"|tell me |explain to me |explain |teach me |teach |what is |what are |what's |whats |describe "
                  r"|give me |show me |define |summari[sz]e |go over |talk about |learn about |learn |about )+", re.I)


def _strip_lead(q):
    prev = None
    while q != prev:
        prev = q
        q = LEAD.sub("", q.strip())
    return q.strip()


def doc_context(doc, limit=6000):
    """Readable text of the whole document, used to ground the answer."""
    parts = []
    for e in doc.get("elements", []):
        src = (e.get("source") or "").strip()
        if src:
            parts.append(src)
    return "\n".join(parts)[:limit]


def _local_answer(doc, question, element_id=None):
    """Keyword/sentence retrieval over the document. No network needed."""
    els = doc["elements"]
    if element_id:
        e = next((x for x in els if x["id"] == element_id), None)
        if e:
            return f"[{e['type']}] {e['rep']['detailed']}"
    q = question.lower()
    qk = _keywords(_strip_lead(q))
    for kind in ("equation", "graph", "table", "diagram"):
        if kind in q:
            hits = [e for e in els if e["type"] == kind]
            if hits:
                return " ".join(f"[{e['id']}] {e['rep']['detailed']}" for e in hits[:2])
    if "summar" in q or "overview" in q or "simple" in q:
        return " ".join(e["rep"]["short"] for e in els[:6]) or "No content could be extracted from this document."
    # Rank sentences by keyword overlap; prefer prose over tables/captions for explanations.
    scored = []
    for e in els:
        weight = 1.0 if e["type"] == "text" else 0.45
        for s in _sentences(e["source"]):
            sk = _keywords(s)
            if not sk:
                continue
            overlap = len(qk & sk)
            if overlap:
                scored.append((weight * (overlap + overlap / len(sk)), s))
    scored.sort(key=lambda x: -x[0])
    picked, seen = [], set()
    for _, s in scored:
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        picked.append(s if s.endswith((".", "!", "?")) else s + ".")
        if len(picked) >= 3:
            break
    if picked:
        return " ".join(picked)
    # Nothing matched: offer the document's own opening as orientation rather than a dead end.
    intro = next((e["source"].strip() for e in els if e["type"] == "text" and e["source"].strip()), "")
    if intro:
        return ("I could not find that specific point in the document. Here is what the document is about: "
                + _sentences(intro)[0])
    return "I could not find that in the document, and the document has no readable text to draw from."


def _llm_answer(doc, question):
    """Optional LLM layer, enabled only when an API key is configured. Returns None if unavailable/failed."""
    key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return None
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if not provider:
        provider = "anthropic" if (os.getenv("ANTHROPIC_API_KEY") and not os.getenv("OPENAI_API_KEY")) else "openai"
    context = doc_context(doc)
    system = ("You are a knowledgeable, friendly STEM tutor helping a visually impaired student, like a helpful AI "
              "assistant. Answer the student's question clearly, accurately and completely using your own knowledge. "
              "If the DOCUMENT CONTENT below is relevant, use it and stay consistent with its data; otherwise just "
              "answer from general knowledge. Always give a direct, well-explained answer - never refuse or say the "
              "document does not contain it. Use a few clear sentences (a bit more for complex topics), in plain prose "
              "suitable for text-to-speech: no markdown, no bullet points, no code fences, no special symbols.")
    user = f"DOCUMENT CONTENT (may be empty or only partly relevant):\n{context}\n\nSTUDENT QUESTION: {question}"
    try:
        if provider == "anthropic":
            return _call_anthropic(key, system, user)
        return _call_openai(key, system, user)
    except Exception:
        return None  # fall back to the local answer on any error


def _call_openai(key, system, user):
    base = (os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    body = {"model": model, "temperature": 0.2, "max_tokens": 400,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    return (data["choices"][0]["message"]["content"] or "").strip() or None


def _call_anthropic(key, system, user):
    base = (os.getenv("LLM_BASE_URL") or "https://api.anthropic.com").rstrip("/")
    model = os.getenv("LLM_MODEL", "claude-3-5-haiku-latest")
    body = {"model": model, "max_tokens": 400, "system": system,
            "messages": [{"role": "user", "content": user}]}
    req = urllib.request.Request(base + "/v1/messages", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-api-key": key,
                                          "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    return "".join(b.get("text", "") for b in data.get("content", [])).strip() or None


def answer(doc, question, element_id=None):
    """Answer a question about the document. Uses an LLM when configured, else a local retrieval fallback."""
    if not element_id:
        llm = _llm_answer(doc, question)
        if llm:
            return llm
    return _local_answer(doc, question, element_id)
