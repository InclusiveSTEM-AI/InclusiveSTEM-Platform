"""Rule-based, document-grounded practice questions.

Builds questions ONLY from the uploaded document's own content, reusing the
context and helpers in learn.py so nothing is invented. Every question carries a
`basis` so the student (and reviewers) can tell where it came from:
  document - built from a sentence or definition in the document
  derived  - computed from the document's data (e.g. a table/graph trend)
  general  - uses the general glossary wording (labelled; not from the document)

Open ("concept") questions are NOT auto-graded: they show the document's own
explanation as a model answer for self-checking. If the document does not contain
enough to ask about, fewer questions are returned rather than padding with
invented ones. There is no language model here.
"""
import re

import learn
from learn import Ctx, short, cap

# ---- flip a data statement into a false-but-clearly-derived one ----
FLIP = [("increasing", "decreasing"), ("increases", "decreases"), ("increase", "decrease"),
        ("largest", "smallest"), ("up", "down"), ("grows", "shrinks")]


def _flip(s):
    for a, b in FLIP:
        if re.search(rf"\b{a}\b", s):
            return re.sub(rf"\b{a}\b", b, s, count=1)
        if re.search(rf"\b{b}\b", s):
            return re.sub(rf"\b{b}\b", a, s, count=1)
    return None


def _mcq(prompt, options, correct, explanation, basis, concept=None):
    options = list(dict.fromkeys(options))  # keep order, drop duplicate wordings
    return {"type": "mcq", "prompt": prompt, "options": options, "answer": options.index(correct),
            "explanation": explanation, "basis": basis, "concept": concept}


def _tf(prompt, is_true, explanation, basis, concept=None):
    return {"type": "truefalse", "prompt": prompt, "options": ["True", "False"], "answer": 0 if is_true else 1,
            "explanation": explanation, "basis": basis, "concept": concept}


def build_quiz(doc):
    L = Ctx(doc)
    cons = learn.concepts_of(L)
    grs, tbs = learn.graphs_of(L), learn.tables_of(L)
    qs = []

    # 1. Fill in the blank — hide the concept name inside its own defining sentence.
    for c in cons:
        pat = re.compile(rf"\b{re.escape(c['name'])}\b", re.I)
        if pat.search(c["sentence"]):
            qs.append({"type": "fill", "prompt": pat.sub("________", c["sentence"], count=1),
                       "answer": c["name"], "concept": c["name"], "basis": "document",
                       "explanation": f"The document defines this as: {c['sentence']}"})
            break  # one is enough; keeps the quiz varied

    # 2. Multiple choice — match a concept to its meaning (needs >= 2 concepts).
    if len(cons) >= 2:
        for i, c in enumerate(cons[:4]):
            others = [short(o["sentence"], 90) for o in cons if o["name"] != c["name"]][:3]
            correct = short(c["sentence"], 90)
            options = ([correct] + others)
            if len(options) >= 2:
                qs.append(_mcq(f"Which statement best describes {c['name']}?", options, correct,
                               f"The document states: {c['sentence']}", "document", c["name"]))
            if len(qs) >= 3:
                break

    # 3. Multiple choice — vocabulary from the general glossary (only terms that appear in the document).
    allg = {t: m for g in learn.GLOSSARY.values() for t, m in g.items()}
    present = [(t, m) for t, m in L.gloss.items() if learn.mentions(L.text + " " + " ".join(e["source"] for e in L.els), [t])]
    for t, m in present[:3]:
        distract = [mm for tt, mm in sorted(allg.items()) if mm != m][:3]
        options = [m] + distract
        if len(options) >= 2:
            qs.append(_mcq(f"What does \"{t}\" mean?", options, m,
                           f"General explanation (not taken from this document): {t} — {m}", "general", cap(t)))

    # 4. True/False — from a table or graph trend the document actually contains.
    trend_lines = [g["trend_text"] for g in grs if g.get("trend_text")]
    trend_lines += [p for t in tbs for p in t["patterns"] if re.search(r"increase|decrease|every row", p)]
    for line in trend_lines[:2]:
        qs.append(_tf(f"According to the data in the document: {line}", True,
                      f"This is what the document's data shows: {line}", "derived"))
        flipped = _flip(line)
        if flipped:
            qs.append(_tf(f"According to the data in the document: {flipped}", False,
                          f"That is the opposite of what the data shows. The document's data shows: {line}", "derived"))

    # 5. True/False — a real mismatch between two concepts (clearly false, grounded).
    if len(cons) >= 2:
        a, b = cons[0], cons[1]
        qs.append(_tf(f"According to the document, \"{a['name']}\" means: {short(b['sentence'], 90)}", False,
                      f"That is the meaning of {b['name']}, not {a['name']}. The document says {a['name']}: {a['sentence']}",
                      "document", a["name"]))

    # 6. Open concept question — not auto-graded; model answer comes straight from the document.
    if cons:
        c = cons[0]
        why = learn.purpose_for(L, c)
        if why:
            qs.append({"type": "concept", "prompt": f"In your own words, why is {c['name']} important or where is it used?",
                       "model_answer": why, "basis": "document", "concept": c["name"],
                       "explanation": "Compare your answer with the document's own statement above."})
    main = L.body[0]["s"] if L.body else None
    if main:
        qs.append({"type": "concept", "prompt": f"Explain {L.topic} in your own words.",
                   "model_answer": main, "basis": "document", "concept": L.topic,
                   "explanation": "Compare your answer with the document's main statement above."})

    # give every question a stable id
    for i, q in enumerate(qs, 1):
        q["id"] = f"q{i}"
    concepts = sorted({q["concept"] for q in qs if q.get("concept")})
    return {"doc_id": doc["id"], "topic": L.topic, "questions": qs, "count": len(qs), "concepts": concepts,
            "note": ("Practice questions are generated from the uploaded document by simple rules (no language model). "
                     "Multiple-choice and true/false questions are auto-checked; open questions show the document's own "
                     "answer for you to compare against. Each question is labelled with where it came from.")}
