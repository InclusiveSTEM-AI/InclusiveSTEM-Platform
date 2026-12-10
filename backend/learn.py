"""Learn Mode: turns the elements extracted by pipeline.py into a structured, teacher-style lesson.

Rule-based and document-grounded. No LLM, no network, no new storage.
Every item carries an `origin` so the student (and reviewers) can tell where it came from:
  document - taken from the uploaded document's own text or extracted elements
  derived  - computed from document data (e.g. trend of the listed graph points, atom counts)
  general  - general educational wording that is NOT from the document (glossary, how to read a graph)
  review   - a description edited by a human reviewer in the Review tab
When the document does not say something, the lesson says so instead of filling the gap.
"""
import re
from collections import Counter

import pipeline

NO_IMPORTANCE = "The uploaded document does not provide enough information to explain the broader importance of this topic."
NO_VAR = "The uploaded document does not define this variable."

# ---- general educational glossary (origin: general). Only shown when the term literally occurs in the document. ----
GLOSSARY = {
    "any": {"proportional": "Two quantities are proportional when they change together by the same factor: if one doubles, the other doubles too."},
    "physics": {
        "voltage": "The electrical push that drives current around a circuit. It is measured in volts (V).",
        "current": "The flow of electric charge through a material. It is measured in amperes (A).",
        "resistance": "How strongly a material opposes the flow of current. It is measured in ohms.",
        "conductor": "A material that lets electric current flow through it easily.",
        "resistor": "A component that deliberately opposes the flow of current in a circuit.",
        "battery": "A device that provides the voltage that pushes current around a circuit.",
        "force": "A push or a pull acting on an object.",
        "energy": "The capacity to do work or cause change."},
    "mathematics": {
        "hypotenuse": "The longest side of a right triangle. It is the side opposite the right angle.",
        "right triangle": "A triangle that has one angle of exactly 90 degrees.",
        "theorem": "A statement that has been proved to be true.",
        "algebra": "Mathematics that uses letters to stand for unknown or changing numbers.",
        "angle": "The amount of turn between two lines that meet at a point."},
    "chemistry": {
        "molecule": "Two or more atoms joined together.",
        "reaction": "A process in which substances change into different substances.",
        "acid": "A substance that releases hydrogen ions when dissolved in water.",
        "atom": "The smallest unit of an element."},
    "biology": {
        "cell": "The basic building block of living things.",
        "nucleus": "The part of a cell that holds its genetic material.",
        "membrane": "A thin layer around a cell that controls what enters and leaves.",
        "mitochondria": "Parts of a cell that release usable energy from food.",
        "genetic material": "The instructions, such as DNA, that tell a cell how to work."},
    "computer_science": {
        "algorithm": "A step-by-step procedure for solving a problem.",
        "loop": "A way of repeating a set of instructions until a condition is met.",
        "flowchart": "A diagram that shows the steps of a process as boxes joined by arrows.",
        "variable": "A named place in a program that stores a value."},
    "general_science": {
        "hypothesis": "A testable idea that proposes an explanation for something.",
        "experiment": "A controlled test used to check whether a hypothesis holds."}}
FORMULAS = {"H2": "hydrogen", "O2": "oxygen", "H2O": "water", "CO2": "carbon dioxide", "N2": "nitrogen",
            "NaCl": "sodium chloride", "CH4": "methane", "NH3": "ammonia", "HCl": "hydrochloric acid",
            "CO": "carbon monoxide", "O3": "ozone", "H2SO4": "sulfuric acid", "NaOH": "sodium hydroxide",
            "C6H12O6": "glucose"}

# ---- patterns ----
DEF = re.compile(r"^(?P<term>[A-Z][\w'’\-]*(?:\s+[\w'’\-]+){0,4}?)\s+(?P<verb>states that|is defined as|are defined as|is called|"
                 r"are called|refers to|means|is known as|are known as|is an?|is the)\s+(?P<rest>.+?)\.?$")
PRONOUN = {"it", "this", "that", "these", "those", "there", "here", "we", "they", "he", "she", "you", "which"}
PURPOSE = re.compile(r"\b(important|used (?:to|in|for)|is used|are used|allows?|enables?|helps?|applications?|essential|useful|purpose|in order to)\b", re.I)
PREREQ = re.compile(r"\b(assum\w+|recall|prerequisites?|before (?:you|we|studying|learning|reading)|familiar with|you should know|previously|already know)\b", re.I)
SEQ = re.compile(r"^(first|second|third|next|then|after that|finally|lastly)\b,?\s*", re.I)
SEQ_SPLIT = re.compile(r",?\s+(?:and\s+)?(?:then|next|finally|after that)\s+", re.I)
CONFUSE = re.compile(r"\b(unlike|whereas|in contrast|not the same as|do not confuse|don't confuse|differs? from|different from|"
                     r"rather than|instead of|should not be confused)\b", re.I)
EXAMPLE = re.compile(r"^\s*(worked example|solved example|example|for example|e\.g\.|problem|solution|consider|suppose)\b", re.I)
IMPORTANT = re.compile(r"\b(must|always|never|important|key|note|remember|law|theorem|rule|formula|defined)\b", re.I)
WHY = re.compile(r"\b(so that|in order to|because)\b.+$", re.I)
LEAD = {"the", "a", "an", "in", "on", "of", "for", "at", "to", "when", "if", "each", "every", "this", "these", "those", "there"}
STOP = {"the", "a", "an", "is", "are", "was", "were", "be", "states", "that", "which", "with", "to", "of", "in", "on", "by", "for", "from", "and",
        "or", "as", "at", "into", "until", "when", "if", "can", "will", "may", "should", "must", "has", "have", "had"}


# ---------------------------------------------------------------- small helpers
def sentences(text):
    t = re.sub(r"\s+", " ", text).strip()
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(])", t) if s.strip()]


def short(s, n=140):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:") + "..."


def cap(s):
    return s[:1].upper() + s[1:]


def num(x):
    return f"{x:g}"


def is_num(c):
    return bool(re.fullmatch(r"-?\d+(?:\.\d+)?", c.strip()))


def label_unit(lbl):
    m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", lbl or "")
    return (m.group(1).strip(), m.group(2).strip()) if m else ((lbl or "").strip(), None)


def subject(s):
    words = re.findall(r"[A-Za-z][\w'’\-]*", s)
    i = 0
    while i < len(words) and words[i].lower() in LEAD:
        i += 1
    out = []
    for j, w in enumerate(words[i:]):
        if w.lower() in STOP or (j >= 1 and w.islower() and w.endswith("s") and not w.endswith("ss")):
            break
        out.append(w)
        if len(out) == 3:
            break
    return cap(" ".join(out)) if out else "Key idea"


def mentions(text, terms):
    return any(re.search(rf"\b{re.escape(t)}s?\b", text, re.I) for t in terms if t)


def item(text, origin="document", **kw):
    return {"text": text, "origin": origin, **kw}


# ---------------------------------------------------------------- math helpers
def _split_top(e, ops):
    parts, depth, cur = [], 0, ""
    for ch in e:
        depth += ch in "([" ; depth -= ch in ")]"
        if depth == 0 and ch in ops and cur.strip():
            parts.append(cur); cur = ""
        else:
            cur += ch
    return parts + [cur] if parts else [e]


def _power(e):
    m = re.fullmatch(r"\s*(\w+)\s*\^\s*(\w+)\s*", e)
    if not m:
        return None
    b, p = m.groups()
    return f"{b} squared" if p == "2" else f"{b} cubed" if p == "3" else f"{b} to the power of {p}"


def speak(src, domain=""):
    s = re.sub(r"(\w)\^2\b", r"\1 squared", src)
    s = re.sub(r"(\w)\^3\b", r"\1 cubed", s)
    s = pipeline.speak_math(s)
    if domain == "chemistry":
        s = " ".join(re.sub(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])|(?<=[A-Z])(?=[A-Z])", " ", t)
                     if re.fullmatch(r"\d*(?:[A-Z][a-z]?\d*)+", t) else t for t in s.split())
    return s


def phrase(e, domain=""):
    """Plain-words reading of an expression, e.g. 'I * R' -> 'the product of I and R'."""
    e = e.strip()
    while e.startswith("(") and e.endswith(")") and len(_split_top(e[1:-1], "+-*×/")) >= 1 and e.count("(") == 1:
        e = e[1:-1].strip()
    for ops, word, exact in (("+", "the sum of", False), ("-", "the difference of", True), ("*×", "the product of", False), ("/", "divided by", True)):
        p = _split_top(e, ops)
        if len(p) > 1:
            if exact and len(p) != 2:
                return speak(e, domain)
            a = [phrase(x, domain) for x in p]
            return f"{a[0]} divided by {a[1]}" if word == "divided by" else f"{word} " + (" and ".join(a) if len(a) == 2 else ", ".join(a[:-1]) + f", and {a[-1]}")
    return _power(e) or speak(e, domain)


def atoms(term):
    m = re.fullmatch(r"\s*(\d*)\s*((?:[A-Z][a-z]?\d*)+)\s*", term)
    if not m:
        return None
    k, cnt = int(m.group(1) or 1), Counter()
    for el, n in re.findall(r"([A-Z][a-z]?)(\d*)", m.group(2)):
        cnt[el] += k * int(n or 1)
    return cnt


def atom_balance(src):
    sides = re.split(r"=|→|->|⇌", src)
    if len(sides) != 2:
        return None
    tot = []
    for side in sides:
        c = Counter()
        for t in side.split("+"):
            a = atoms(t)
            if a is None:
                return None
            c.update(a)
        tot.append(c)
    els = sorted(set(tot[0]) | set(tot[1]))
    return els, tot[0], tot[1]


# ---------------------------------------------------------------- lesson context
class Ctx:
    def __init__(self, doc):
        self.doc, self.els, self.domain = doc, doc["elements"], doc.get("domain", "")
        self.idx = {e["id"]: i for i, e in enumerate(self.els)}
        first = self.els[0] if self.els else None
        s = first["source"].strip() if first and first["type"] == "text" else ""
        self.title_id = first["id"] if s and len(s) <= 80 and "\n" not in s and not s.endswith((".", ":")) and len(s.split()) <= 10 else None
        stem = re.sub(r"\.pdf$", "", doc.get("name", "Untitled"), flags=re.I).replace("_", " ").replace("-", " ").strip()
        self.topic = re.sub(r"\s+", " ", s) if self.title_id else cap(stem)
        self.body = [{"s": s, "id": e["id"], "page": e["page"]} for e in self.els
                     if e["type"] == "text" and e["id"] != self.title_id for s in sentences(e["source"])]
        self.text = " ".join(b["s"] for b in self.body)
        self.gloss = {**GLOSSARY["any"], **GLOSSARY.get(self.domain, {})}

    def of(self, kind):
        return [e for e in self.els if e["type"] == kind]

    def prev_sentence(self, e):
        i = self.idx[e["id"]]
        p = self.els[i - 1] if i else None
        if p and p["type"] == "text" and p["id"] != self.title_id and p["page"] == e["page"]:
            ss = sentences(p["source"])
            return ss[-1] if ss else None
        return None

    def next_nontext(self, eid):
        i = self.idx[eid]
        n = self.els[i + 1] if i + 1 < len(self.els) else None
        return n if n and n["type"] != "text" and n["page"] == self.els[i]["page"] else None

    def brief(self, e):
        r, k = e["rep"], e["type"]
        if k == "equation":
            return f"the equation {speak(e['source'], self.domain)}"
        if k == "graph":
            return f"the graph of {r['axes']['y'] or 'y'} versus {r['axes']['x'] or 'x'}"
        if k == "table":
            return f"a table with columns {', '.join(r['table'][0])}"
        return f"the figure \"{short(re.sub(r'\s+', ' ', e['source']).split('. Labels')[0], 90)}\""

    def plain_words(self, text):
        return [{"term": t, "meaning": m, "origin": "general"} for t, m in self.gloss.items() if mentions(text, [t])]

    def review_note(self, e):
        return e.get("status") == "REVIEW" and e.get("review") not in ("approved", "edited")

    def human_text(self, e):
        return item(f"Reviewer-edited description: {e['rep']['detailed']}", "review") if e.get("review") == "edited" else None


# ---------------------------------------------------------------- sections
def concepts_of(L):
    out, seen = [], set()
    for b in L.body:
        m = DEF.match(b["s"])
        if not m or m.group("term").split()[0].lower() in PRONOUN or len(m.group("term").split()) > 5:
            continue
        name = cap(re.sub(r"^(the|a|an)\s+", "", m.group("term"), flags=re.I))
        if name.lower() not in seen:
            seen.add(name.lower()); out.append({"name": name, "sentence": b["s"], "id": b["id"]})
    if len(out) < 3:  # no/few explicit definitions: fall back to the document's statements
        for b in L.body:
            name = subject(b["s"])
            if name.lower() not in seen and len(out) < 6 and b["s"] not in {c["sentence"] for c in out}:
                seen.add(name.lower()); out.append({"name": name, "sentence": b["s"], "id": b["id"]})
    for c in out:
        words = c["name"].split()
        c["terms"] = [c["name"]] + ([words[-1]] if len(words[-1]) >= 4 and len(words) > 1 else [])
    return out


def purpose_for(L, c):
    return next((b["s"] for b in L.body if PURPOSE.search(b["s"]) and mentions(b["s"], c["terms"])), None)


def key_concepts(L, cons):
    res = []
    for i, c in enumerate(cons):
        why = purpose_for(L, c)
        nxt = L.next_nontext(c["id"])
        rel = next((e for e in L.els if e["type"] != "text" and mentions(e["source"], c["terms"])), None) or nxt
        if rel:
            conn = f"The document links this to {L.brief(rel)}."
        elif i + 1 < len(cons):
            conn = f"In the document this is followed by {cons[i + 1]['name']}."
        else:
            conn = "The document does not state how this connects to other ideas."
        res.append({"name": c["name"], "simple_meaning": c["sentence"], "origin": "document",
                    "why_it_matters": why or "The document does not say why this matters.",
                    "connection": conn, "plain_words": L.plain_words(c["sentence"])})
    return res


def concept_lessons(L, cons):
    res = []
    for i, c in enumerate(cons):
        more = [b["s"] for b in L.body if b["s"] != c["sentence"] and mentions(b["s"], c["terms"])][:3]
        start = L.idx[c["id"]]
        stop = next((L.idx[n["id"]] for n in cons[i + 1:] if L.idx[n["id"]] > start), len(L.els))
        follows = [e for e in L.els[start + 1:stop] if e["type"] != "text"]
        why = purpose_for(L, c)
        res.append({
            "name": c["name"], "position": f"Concept {i + 1} of {len(cons)}",
            "what_it_means": c["sentence"], "plain_words": L.plain_words(c["sentence"]),
            "how_it_works": more or ["The document does not describe how this works in more detail in words."],
            "then_shown": [{"kind": e["type"], "text": L.brief(e), "section": e["type"] + "s"} for e in follows],
            "why_used": why or "The document does not say why this is used.",
            "next": (f"Next concept: {cons[i + 1]['name']}." if i + 1 < len(cons) else "This is the last concept in the document.")})
    return res


def prerequisites(L):
    out = [item(b["s"]) for b in L.body if PREREQ.search(b["s"])]
    for kind, txt in (("equation", "Reading an equation: letters stand for quantities, and the equals sign says both sides have the same value."),
                      ("table", "Reading a table: rows run across, columns run down, and each cell sits where a row and a column meet."),
                      ("graph", "Reading a graph: the horizontal axis (x) and the vertical axis (y) each show one quantity.")):
        if L.of(kind):
            out.append(item(txt + f" (Needed because this document contains {'an' if kind == 'equation' else 'a'} {kind}.)", "general"))
    vocab = L.plain_words(L.text + " " + " ".join(e["source"] for e in L.els if e["type"] != "text"))
    out += [item(f"{cap(v['term'])}: {v['meaning']}", "general") for v in vocab[:8]]
    return out


def steps_of(L):
    steps = []
    for e in L.of("text"):
        if e["id"] == L.title_id:
            continue
        cur, found = None, []
        for ln in (l.strip() for l in e["source"].splitlines() if l.strip()):
            m = re.match(r"^(?:step\s*)?(\d+)[.):\-]\s*(.+)$", ln, re.I)
            if m:
                cur = m.group(2); found.append(cur)
            elif cur is not None:
                found[-1] += " " + ln
        if len(found) < 2:
            found = [SEQ.sub("", s) for s in sentences(e["source"]) if SEQ.match(s)]
        if len(found) < 2:
            for s in sentences(e["source"]):
                p = SEQ_SPLIT.split(SEQ.sub("", s, count=1) if s.lower().startswith("first") else s)
                if len(p) >= 3 or (len(p) == 2 and s.lower().startswith("first")):
                    found += [x.strip(" ,.") for x in p]
        steps += [(None, t, "document", e["id"]) for t in found if t]
    if not steps:  # flowchart-style diagrams: stages listed in the caption's label order
        for e in L.of("diagram"):
            cap_txt = e["source"].lower()
            if e["rep"]["labels"] and re.search(r"flow ?chart|process|cycle|pipeline", cap_txt):
                for lb in e["rep"]["labels"]:
                    rel = next((b["s"] for b in L.body if mentions(b["s"], [lb])), None)
                    steps.append((f"Stage: {lb}", f"The flowchart has a stage labelled '{lb}'. " + (f"Related text in the document: {rel}" if rel else "The document names this stage but does not explain it."), "document", e["id"]))
    res = []
    for i, (title, t, org, eid) in enumerate(steps, 1):
        m = WHY.search(t)
        res.append({"step": i, "title": title or cap(" ".join(t.split()[:6]).rstrip(",;:.")), "explanation": cap(t.rstrip(".") + "."),
                    "why": m.group(0) if m else "The document does not say why this step happens.", "origin": org, "source_id": eid})
    return res


def variables_of(L, e):
    src = e["source"]
    if L.domain == "chemistry" and atom_balance(src):
        terms = [re.sub(r"^\s*\d+\s*", "", t).strip() for t in re.split(r"=|→|->|⇌|\+", src)]
        return [{"symbol": t, "definition": (f"{FORMULAS[t]} (standard formula; the document {'mentions' if mentions(L.text, [FORMULAS[t]]) else 'does not mention'} this substance by name)" if t in FORMULAS else None),
                 "origin": "general" if t in FORMULAS else None, "note": None if t in FORMULAS else "The uploaded document does not name this substance."} for t in dict.fromkeys(terms) if t]
    syms = [t for t in dict.fromkeys(re.findall(r"[A-Za-z]+\d*", src)) if len(re.sub(r"\d", "", t)) == 1
            or t.lower() not in {"sin", "cos", "tan", "log", "ln", "exp", "sqrt"} and len(t) > 1]
    out = []
    for s in syms:
        d = None
        for b in L.body:
            m = (re.search(rf"\b(?:where|let|here)\s+{re.escape(s)}\s+(?:is|are|denotes|represents|stands for|be)\s+(.+?)(?:[,;.]|$)", b["s"])
                 or re.search(rf"\b{re.escape(s)}\s+(?:is|denotes|represents|stands for|means)\s+(?:the\s+)?(.+?)(?:[,;.]|$)", b["s"])
                 or re.search(rf"(?:the\s+)?([a-z][a-z\- ]{{2,30}}?)\s*\(\s*{re.escape(s)}\s*\)", b["s"]))
            if m:
                d = {"definition": m.group(1).strip(), "sentence": b["s"]}; break
        hint = None
        if not d:
            for t in L.of("table") + L.of("graph"):
                labels = t["rep"]["table"][0] if t["type"] == "table" else [t["rep"]["axes"]["x"] or "", t["rep"]["axes"]["y"] or ""]
                lb = next((x for x in labels if re.search(rf"\(\s*{re.escape(s)}\s*\)\s*$", x or "")), None)
                if lb:
                    hint = f"A {t['type']} label reads \"{lb}\". It may be related, but the document does not explicitly define {s} as this variable."; break
        out.append({"symbol": s, "definition": d["definition"] if d else None, "origin": "document" if d else None,
                    "note": None if d else NO_VAR, "hint": hint})
    return out


def equations_of(L):
    res = []
    for e in L.of("equation"):
        src, dom = e["source"], L.domain
        sides = re.split(r"[=≈]", src, maxsplit=1)
        parts = ["Structure: the expression has an equals sign, so the two sides are treated as having the same value."]
        interp = None
        if len(sides) == 2:
            lhs, rhs = sides[0].strip(), sides[1].strip()
            parts = [f"Structure: {phrase(lhs, dom)} equals {phrase(rhs, dom)}."]
            for ops, key in (("*×", "product"), ("/", "quotient"), ("+", "sum")):
                p = _split_top(rhs, ops)
                if len(p) == 2 and not (key == "sum" and dom == "chemistry"):
                    a, b = phrase(p[0], dom), phrase(p[1], dom)
                    interp = {"product": f"{speak(lhs, dom)} depends on both {a} and {b}. If one of them stays the same and the other increases, {speak(lhs, dom)} increases (for positive values).",
                              "quotient": f"{speak(lhs, dom)} increases when {a} increases and decreases when {b} increases (for positive values).",
                              "sum": f"{speak(lhs, dom)} grows when either {a} or {b} grows and the other stays the same."}[key]
                    break
        prev = L.prev_sentence(e)
        bal = atom_balance(src) if dom == "chemistry" else None
        check = None
        if bal:
            els, l, r = bal
            check = "Atom count check (computed from the equation): " + "; ".join(f"{x}: {l[x]} on the left, {r[x]} on the right" for x in els) + \
                    (". The counts match, so the equation is balanced." if l == r else ". The counts do not match, so the equation is not balanced as written.")
        chain = [c.strip() for c in re.split(r"=", src)] if src.count("=") >= 2 else []
        res.append({"id": e["id"], "page": e["page"], "source": src, "latex": e["rep"]["latex"], "spoken": speak(src, dom),
                    "variables": variables_of(L, e), "what_it_says": " ".join(parts),
                    "context": (f"The document introduces this equation right after: \"{prev}\"" if prev else "The document gives no sentence directly before this equation to explain it."),
                    "interpretation": interp, "interpretation_origin": "general" if interp else None,
                    "check": check, "check_origin": "derived" if check else None,
                    "worked_steps": ([f"Stage {i + 1}: {speak(c, dom)}" for i, c in enumerate(chain)] if chain else []),
                    "chem_note": ("General note: numbers in front of a formula show how many units of that substance take part." if bal else None),
                    "human": L.human_text(e), "flagged": L.review_note(e)})
    return res


def graphs_of(L):
    res = []
    for e in L.of("graph"):
        r = e["rep"]; ax = r["axes"]; pts = [list(p) for p in r["data"]]
        xn, xu = label_unit(ax["x"]); yn, yu = label_unit(ax["y"])
        cap_txt = re.sub(r"\s+", " ", e["source"].split(";")[0].split(". x-axis")[0]).strip()
        low = e["source"].lower()
        kind = next((k for k in ("bar", "scatter", "line", "histogram", "pie") if re.search(rf"\b{k}\b", low)), None)
        d = [f"The document captions this figure: {cap_txt}.",
             (f"Graph type: {kind} graph." if kind else "Graph type: not stated in the document; it is described here from its data points.")]
        d.append(f"The horizontal axis represents {xn}" + (f", measured in {xu}." if xu else ".") if xn else "The document does not label the horizontal axis.")
        d.append(f"The vertical axis represents {yn}" + (f", measured in {yu}." if yu else ".") if yn else "The document does not label the vertical axis.")
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        trend_text = None
        if len(pts) >= 2:
            X, Y = xn or "x", yn or "y"
            spoken = "; ".join(f"when {X} is {num(x)}, {Y} is {num(y)}" for x, y in pts[:8]) + (f"; and {len(pts) - 8} more points" if len(pts) > 8 else "")
            d.append(f"The document gives {len(pts)} data points: {spoken}.")
            ups = [b > a for a, b in zip(ys, ys[1:])]; downs = [b < a for a, b in zip(ys, ys[1:])]
            n0 = len(d)
            if all(ups):
                d.append(f"The graph shows an increasing trend. As {X} increases, {Y} increases at every listed point.")
            elif all(downs):
                d.append(f"The graph shows a decreasing trend. As {X} increases, {Y} decreases at every listed point.")
            elif not any(ups) and not any(downs):
                d.append(f"{Y} stays the same across all listed points, so the graph is flat.")
            else:
                d.append(f"{Y} goes up and down across the listed points; overall it is {r['trend']} from the first point to the last.")
            trend_text = d[n0]
            sl = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(pts, pts[1:]) if b[0] != a[0]]
            if len(sl) == len(pts) - 1 and max(sl) - min(sl) <= 1e-9 * max(1, abs(max(sl))):
                d.append(f"The points lie on a straight line: every increase of {num(pts[1][0] - pts[0][0])} in {X} goes with a change of {num(pts[1][1] - pts[0][1])} in {Y}.")
            if all(x != 0 for x in xs):
                rat = [y / x for x, y in pts]
                if max(rat) - min(rat) <= 1e-9 * max(1, abs(max(rat))):
                    d.append(f"{Y} divided by {X} is {num(round(rat[0], 10))} at every listed point.")
            hi, lo = max(pts, key=lambda p: p[1]), min(pts, key=lambda p: p[1])
            d.append(f"Among the listed points, the largest {Y} is {num(hi[1])} (at {X} = {num(hi[0])}) and the smallest is {num(lo[1])} (at {X} = {num(lo[0])}).")
        else:
            d.append("No data points could be extracted, so exact values, trend, maximum and minimum cannot be described. This graph needs human review.")
        rel = next((b["s"] for b in L.body if xn and yn and mentions(b["s"], [xn.split()[0]]) and mentions(b["s"], [yn.split()[0]])), None)
        if rel:
            d.append(f"Related statement in the document text: \"{rel}\"")
        res.append({"id": e["id"], "page": e["page"], "title": f"Graph of {yn or 'y'} versus {xn or 'x'}", "type": kind or "not stated",
                    "x_axis": {"label": xn, "unit": xu}, "y_axis": {"label": yn, "unit": yu}, "points": pts, "trend": r["trend"], "trend_text": trend_text,
                    "description": d, "human": L.human_text(e), "flagged": L.review_note(e)})
    return res


def tables_of(L):
    res = []
    for e in L.of("table"):
        rows = e["rep"]["table"]; n = len(rows[0]); body = [(r + [""] * n)[:n] for r in rows[1:]]
        heads = [label_unit(h) for h in rows[0]]
        d = [f"This table has {len(body)} rows and {n} columns."]
        prev = L.prev_sentence(e)
        d.append("The document gives this table no title or caption, so what it represents is described only from its column names." if not prev
                 else f"The sentence before the table in the document is: \"{prev}\"")
        for i, (h, u) in enumerate(heads, 1):
            d.append(f"Column {i} is {h}" + (f", measured in {u}." if u else "."))
        d.append("Each row is one set of values, one value per column. The document does not say what a row stands for beyond that.")
        for i, r in enumerate(body[:6], 1):
            d.append(f"Row {i}: " + ", ".join(f"{h} is {v}" for (h, _), v in zip(heads, r)) + ".")
        if len(body) > 6:
            d.append(f"There are {len(body) - 6} more rows.")
        cols = [[r[j] for r in body] for j in range(n)]
        numeric = [j for j in range(n) if body and all(is_num(c) for c in cols[j])]
        vals = {j: [float(c) for c in cols[j]] for j in numeric}
        p0 = len(d)
        for j in numeric:
            v, h = vals[j], heads[j][0]
            if len(v) >= 2:
                d.append(f"{h} is {num(v[0])} in every row." if len(set(v)) == 1 else
                         f"{h} increases from {num(v[0])} to {num(v[-1])} down the rows." if all(b > a for a, b in zip(v, v[1:])) else
                         f"{h} decreases from {num(v[0])} to {num(v[-1])} down the rows." if all(b < a for a, b in zip(v, v[1:])) else
                         f"{h} goes up and down between rows.")
        pairs = 0
        for a in numeric:
            for b in numeric:
                if a < b and len(set(vals[a])) > 1 and len(set(vals[b])) > 1 and pairs < 3 and 0 not in vals[a] + vals[b]:
                    ra = [y / x for x, y in zip(vals[a], vals[b])]
                    if max(ra) - min(ra) <= 1e-9 * max(1, abs(max(ra))):
                        d.append(f"{heads[b][0]} divided by {heads[a][0]} is {num(round(ra[0], 10))} in every row."); pairs += 1
        res.append({"id": e["id"], "page": e["page"], "title": f"Table with columns {', '.join(h for h, _ in heads)}", "header": rows[0], "rows": body,
                    "patterns": d[p0:], "description": d, "human": L.human_text(e), "flagged": L.review_note(e)})
    return res


def diagrams_of(L):
    res = []
    for e in L.of("diagram"):
        labels = e["rep"]["labels"]; src = re.sub(r"\s+", " ", e["source"])
        capt = re.split(r"(?i)\blabels?:", src)[0].strip(" .")
        d = [f"The document describes this figure as: {capt}."]
        parts = [{"label": lb, "text": next((b["s"] for b in L.body if mentions(b["s"], [lb])), None)} for lb in labels]
        if labels:
            d.append(f"It has {len(labels)} labelled parts, in the order the document lists them: {', '.join(labels)}.")
        else:
            d.append("The document lists no labelled parts for this figure, so its components cannot be described. It needs human review.")
        d.append("The document gives only a caption and a list of labels. It does not say where the parts are placed or how they connect, so positions, directions and connections are not described here, to avoid guessing.")
        if re.search(r"(?i)flow ?chart", src) and labels:
            d.append("Because the caption calls it a flowchart, the labelled parts are its stages; the document does not state the arrows between them.")
        res.append({"id": e["id"], "page": e["page"], "title": short(capt, 80), "description": d, "parts": parts,
                    "human": L.human_text(e), "flagged": L.review_note(e)})
    return res


def examples_of(L):
    res = []
    for e in L.of("text"):
        if EXAMPLE.match(e["source"]):
            ss = sentences(e["source"])
            res.append({"title": short(ss[0], 60), "origin": "document", "source_id": e["id"],
                        "steps": [f"Step {i}: {s}" for i, s in enumerate(ss, 1)]})
    return res


def confusions_of(L):
    return [item(b["s"]) for b in L.body if CONFUSE.search(b["s"])]


def important_of(L, cons, eqs):
    scored = []
    for i, b in enumerate(L.body):
        sc = 3 * bool(DEF.match(b["s"])) + 2 * bool(IMPORTANT.search(b["s"])) + bool(re.search(r"\d", b["s"])) + bool(PURPOSE.search(b["s"]))
        scored.append((-sc, i, b["s"]))
    top = sorted(sorted(scored)[:6], key=lambda t: t[1])
    out = [item(s) for _, _, s in top]
    out += [item(f"Equation to remember: {q['spoken']}.", "derived") for q in eqs[:3]]
    return out[:9]


def build_lesson(doc):
    L = Ctx(doc)
    cons = concepts_of(L)
    kc, cl, steps = key_concepts(L, cons), concept_lessons(L, cons), steps_of(L)
    eqs, grs, tbs, dgs = equations_of(L), graphs_of(L), tables_of(L), diagrams_of(L)
    exs, conf = examples_of(L), confusions_of(L)
    imp_src = [b["s"] for b in L.body if PURPOSE.search(b["s"])][:3]
    counts = [f"{len(x)} {k}{'s' if len(x) != 1 else ''}" for k, x in (("equation", eqs), ("table", tbs), ("graph", grs), ("diagram", dgs)) if x]
    main = L.body[0]["s"] if L.body else None
    overview = " ".join(filter(None, [
        f"In this lesson you will learn about {L.topic}.",
        f"The main idea in the document: {main}" if main else "The document has no running text explaining the topic, so only its figures, tables and equations are described below.",
        f"To help explain it, the document also contains {', '.join(counts[:-1]) + (' and ' if len(counts) > 1 else '') + counts[-1]}." if counts else ""]))
    important = important_of(L, cons, eqs)
    rev = []
    if L.body:
        rev.append({"label": "Topic", "text": f"{L.topic}: {short(main, 120)}"})
    rev += [{"label": "Concept", "text": f"{c['name']}: {short(c['simple_meaning'], 120)}"} for c in kc[:5] if c["simple_meaning"] != main]
    rev += [{"label": "Equation", "text": f"{q['spoken']}. {q['what_it_says']}"} for q in eqs]
    rev += [{"label": "Graph", "text": f"{g['title']}: {g['trend_text'] or 'no data points were extracted, so no trend can be given'}"} for g in grs]
    rev += [{"label": "Table", "text": f"{len(t['rows'])} rows, columns {', '.join(t['header'])}. " + " ".join(t["patterns"][:2])} for t in tbs]
    rev += [{"label": "Diagram", "text": f"{d['title']} (parts: {', '.join(p['label'] for p in d['parts']) or 'none listed'})"} for d in dgs]
    if steps:
        rev.append({"label": "Process", "text": " → ".join(s["title"] for s in steps)})
    take = []
    if main:
        take.append(item(f"Main idea: {main}"))
    take += [item(f"Key equation: {q['spoken']}.", "derived") for q in eqs[:1]]
    take += [item(f"{g['title']}: {g['trend_text']}", "derived") for g in grs[:1] if g["trend_text"]]
    take += [item(f"{d['title']} has {len(d['parts'])} labelled parts.", "derived") for d in dgs[:1] if d["parts"]]
    take += [i for i in important if i["text"] not in {t["text"] for t in take} and i["origin"] == "document"][:max(0, 3 - len(take))]
    take = take[:5]

    secs = [("overview", "What is this topic?", overview), ("importance", "Why is this topic important?", None),
            ("prerequisites", "What you should know first", prerequisites(L)), ("concepts", "Key concepts", kc),
            ("concept_lessons", "Learn step by step, concept by concept", cl), ("steps", "Step-by-step working", steps),
            ("equations", "Equations explained", eqs), ("graphs", "Graphs explained", grs), ("tables", "Tables explained", tbs),
            ("diagrams", "Diagrams explained", dgs), ("examples", "Example from the document", exs),
            ("common_confusions", "Common confusions", conf), ("important_points", "Important points", important),
            ("quick_revision", "Quick revision", rev), ("takeaways", "Final takeaway", take)]
    lesson = {"doc_id": doc["id"], "topic": L.topic, "overview": overview,
              "importance": [item(s) for s in imp_src] or [item(NO_IMPORTANCE, "none")],
              "prerequisites": secs[2][2], "concepts": kc, "concept_lessons": cl, "steps": steps, "equations": eqs, "graphs": grs,
              "tables": tbs, "diagrams": dgs, "examples": exs, "common_confusions": conf, "important_points": important,
              "quick_revision": rev, "takeaways": take}
    sections, omitted = [], []
    for sid, title, _ in secs:
        data = lesson[sid]
        if data:
            sections.append({"id": sid, "title": title, "speak": to_speech(sid, title, data)})
        else:
            omitted.append({"id": sid, "title": title, "reason": "The document has no relevant content for this section."})
    lesson["sections"], lesson["omitted"] = sections, omitted
    lesson["summary_speak"] = " ".join(s["speak"] for s in sections if s["id"] in ("overview", "importance", "concepts", "takeaways"))
    lesson["meta"] = {"method": "Rule-based and document-grounded. No LLM was used.", "elements_used": len(L.els),
                      "flagged_for_review": sum(L.review_note(e) for e in L.els),
                      "limitations": ["Wording of explanations reuses the document's own sentences; the system does not paraphrase.",
                                      "Concept names are found with simple sentence patterns and may be imperfect.",
                                      "General illustrative examples are not generated without a language model.",
                                      "Not evaluated with students; no educational effectiveness is claimed."]}
    return lesson


def to_speech(sid, title, data):
    """Plain, punctuated text for browser text-to-speech. Labels are spoken so the listener knows which part is which."""
    T = lambda s: (lambda t: t if t[-1:] in ".!?:" else t + ".")(str(s).replace('"', "").strip())
    def one(k, x, multi=True):
        if isinstance(x, str):
            return T(x)
        if sid in ("prerequisites", "importance", "common_confusions", "important_points", "takeaways"):
            return (f"{k}. " if multi else "") + T(x["text"])
        if sid == "concepts":
            return " ".join([T(f"Concept {k}: {x['name']}"), T("Simple meaning: " + x["simple_meaning"])] +
                            [T(f"In plain words, {w['term']}: {w['meaning']}") for w in x["plain_words"]] +
                            [T("Why it matters: " + x["why_it_matters"]), T("Connection: " + x["connection"])])
        if sid == "concept_lessons":
            return " ".join([T(f"{x['position']}: {x['name']}"), T("What it means: " + x["what_it_means"])] +
                            [T(f"In plain words, {w['term']}: {w['meaning']}") for w in x["plain_words"]] +
                            [T("How it works: " + " ".join(x["how_it_works"]))] +
                            ([T("After this, the document shows: " + "; ".join(s["text"] for s in x["then_shown"]))] if x["then_shown"] else []) +
                            [T("Why it is used: " + x["why_used"]), T(x["next"])])
        if sid == "steps":
            return T(f"Step {x['step']}: {x['title']}") + " " + T(x["explanation"]) + " " + T("Why: " + x["why"])
        if sid == "equations":
            v = [T(f"{y['symbol']}: {y['definition'] or y['note']}") + (" " + T(y["hint"]) if y.get("hint") else "") for y in x["variables"]]
            return " ".join([T(f"Equation {k}: {x['spoken']}"), T(x["what_it_says"]), T(x["context"])] + ([T("Variables:")] + v if v else []) +
                            [T(y) for y in (x["interpretation"], x["check"], x["chem_note"]) if y] + [T(s) for s in x["worked_steps"]] +
                            ([T(x["human"]["text"])] if x["human"] else []))
        if sid in ("graphs", "tables", "diagrams"):
            return " ".join([T(f"{sid[:-1].capitalize()} {k}: {x['title']}")] + ([T(x["human"]["text"])] if x["human"] else []) + [T(s) for s in x["description"]])
        if sid == "examples":
            return " ".join([T(x["title"])] + [T(s) for s in x["steps"]])
        if sid == "quick_revision":
            return T(f"{x['label']}: {x['text']}")
        return T(str(x))
    body = [data] if isinstance(data, str) else [one(i, x, len(data) > 1) for i, x in enumerate(data, 1)]
    return T(title) + " " + " ".join(body)
