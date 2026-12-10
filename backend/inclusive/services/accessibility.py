"""Accessibility Adaptation Engine.

A student has an Accessibility Profile: any combination of needs plus explicit overrides. This module is
the single place that turns it into concrete behaviour (display, text, audio, captions, diagrams,
equations, content density, focus, interaction). The frontend consumes the result; it contains no copy
of this logic. Needs are preferences, not diagnoses, and combine additively (the most supportive value wins).
"""
from __future__ import annotations

CATALOG = {
    "visual": {"label": "Visual", "needs": {
        "blindness": "Blind / screen reader", "low_vision": "Low vision", "high_contrast": "High contrast", "large_text": "Large text",
        "zoom": "Zoom / magnification", "audio_descriptions": "Audio descriptions", "screen_reader": "Screen-reader optimised content",
        "tactile_diagrams": "Tactile-ready diagrams"}},
    "hearing": {"label": "Hearing", "needs": {
        "captions": "Captions for all audio", "transcripts": "Transcripts", "visual_notifications": "Visual notifications", "text_first": "Text-first communication"}},
    "speech": {"label": "Speech / communication", "needs": {
        "typed_interaction": "Typed interaction", "quick_actions": "Quick action buttons", "speech_to_text": "Optional speech-to-text",
        "communication_shortcuts": "Communication shortcuts"}},
    "motor": {"label": "Motor", "needs": {
        "keyboard_first": "Keyboard-first navigation", "large_controls": "Large controls", "reduced_precision": "Reduced precision requirements",
        "no_drag": "No drag-only interaction", "voice_commands": "Optional voice commands"}},
    "reading": {"label": "Reading / dyslexia", "needs": {
        "simplified_language": "Simplified language", "increased_spacing": "Increased spacing", "read_aloud": "Read aloud",
        "sentence_highlighting": "Sentence highlighting", "chunked_content": "Chunked content", "reduced_clutter": "Reduced visual clutter"}},
    "cognitive": {"label": "Cognitive / learning", "needs": {
        "focus_mode": "Focus mode", "one_concept": "One concept at a time", "step_by_step": "Step-by-step explanations",
        "hints": "Hints", "repetition": "Repetition", "reduced_density": "Reduced information density"}},
}
ALL_NEEDS = {k for c in CATALOG.values() for k in c["needs"]}

DEFAULTS = {
    "display": {"theme": "light", "contrast": "normal", "font_scale": 1.0, "line_height": 1.5, "letter_spacing": 0.0,
                "word_spacing": 0.0, "zoom_controls": False, "reduce_clutter": False, "reduced_motion": False},
    "text": {"simplified": False, "chunking": "full", "show_original_beside_simplified": True, "density": "normal"},
    "audio": {"read_aloud": False, "auto_announce": False, "rate": 1.0, "describe_visuals": False, "sentence_highlight": False},
    "captions": {"show": False, "transcripts": False, "visual_notifications": False},
    "equations": {"mode": "both"},          # latex | spoken | both
    "graphs": {"mode": "chart_and_description"},  # chart_and_description | description | description_and_sonification
    "diagrams": {"mode": "visual_and_description"},  # visual_and_description | description | tactile_and_description
    "tables": {"mode": "visual"},           # visual | accessible_linear
    "learning": {"focus_mode": False, "one_concept_at_a_time": False, "step_by_step": False, "show_hints": False,
                 "repeat_key_points": False, "questions_per_page": 5},
    "interaction": {"keyboard_first": False, "large_targets": False, "reduced_precision": False, "no_drag": False,
                    "voice_commands": False, "speech_input": False, "quick_actions": False, "typed_first": False},
    "representations": ["text", "equation_latex", "table", "graph_description", "diagram_description"],
}


def adapt(needs: list[str] | None, preferences: dict | None = None) -> dict:
    """Deterministic profile -> configuration. Unknown needs are ignored (and reported)."""
    import copy
    needs = [n for n in dict.fromkeys(needs or []) if n in ALL_NEEDS]
    n = set(needs)
    c = copy.deepcopy(DEFAULTS)
    reps = []
    d, t, a, cap, eq, gr, dg, tb, lr, it = (c[k] for k in ("display", "text", "audio", "captions", "equations", "graphs", "diagrams", "tables", "learning", "interaction"))

    if "low_vision" in n:
        d["font_scale"] = max(d["font_scale"], 1.4); d["contrast"] = "high"; d["zoom_controls"] = True; it["large_targets"] = True
    if "high_contrast" in n:
        d["contrast"] = "high"
    if "large_text" in n:
        d["font_scale"] = max(d["font_scale"], 1.5)
    if "zoom" in n:
        d["zoom_controls"] = True; d["font_scale"] = max(d["font_scale"], 1.25)
    if "blindness" in n or "screen_reader" in n:
        a.update(auto_announce=True, describe_visuals=True); gr["mode"] = "description_and_sonification"
        dg["mode"] = "description"; tb["mode"] = "accessible_linear"; eq["mode"] = "spoken"; it["keyboard_first"] = True
        reps += ["spoken_equation", "audio", "graph_description", "diagram_description", "accessible_table"]
        if "blindness" in n:
            a["read_aloud"] = True
    if "audio_descriptions" in n:
        a["describe_visuals"] = True; reps += ["audio", "graph_description", "diagram_description"]
    if "tactile_diagrams" in n:
        dg["mode"] = "tactile_and_description" if dg["mode"] != "description" else "tactile_and_description"; reps += ["tactile_svg"]

    if "captions" in n:
        cap["show"] = True
    if "transcripts" in n:
        cap["transcripts"] = True; cap["show"] = True
    if "visual_notifications" in n:
        cap["visual_notifications"] = True
    if "text_first" in n:
        a["read_aloud"] = False; a["auto_announce"] = False; cap["show"] = True; reps += ["text"]

    if "typed_interaction" in n:
        it["typed_first"] = True; it["speech_input"] = False
    if "quick_actions" in n or "communication_shortcuts" in n:
        it["quick_actions"] = True
    if "speech_to_text" in n:
        it["speech_input"] = True

    if "keyboard_first" in n:
        it["keyboard_first"] = True
    if "large_controls" in n:
        it["large_targets"] = True
    if "reduced_precision" in n:
        it["reduced_precision"] = True; it["large_targets"] = True
    if "no_drag" in n:
        it["no_drag"] = True
    if "voice_commands" in n:
        it["voice_commands"] = True

    if "simplified_language" in n:
        t["simplified"] = True; reps += ["simplified_text"]
    if "increased_spacing" in n:
        d["line_height"] = max(d["line_height"], 1.9); d["letter_spacing"] = max(d["letter_spacing"], 0.05); d["word_spacing"] = 0.12
    if "read_aloud" in n:
        a["read_aloud"] = True; reps += ["audio"]
    if "sentence_highlighting" in n:
        a["sentence_highlight"] = True; a["read_aloud"] = True
    if "chunked_content" in n:
        t["chunking"] = "sections"
    if "reduced_clutter" in n:
        d["reduce_clutter"] = True; d["reduced_motion"] = True

    if "focus_mode" in n:
        lr["focus_mode"] = True; d["reduce_clutter"] = True
    if "one_concept" in n:
        lr["one_concept_at_a_time"] = True; t["chunking"] = "single"; lr["questions_per_page"] = 1
    if "step_by_step" in n:
        lr["step_by_step"] = True
    if "hints" in n:
        lr["show_hints"] = True
    if "repetition" in n:
        lr["repeat_key_points"] = True
    if "reduced_density" in n:
        t["density"] = "low"; d["reduce_clutter"] = True
        if t["chunking"] == "full":
            t["chunking"] = "sections"

    base = [r for r in DEFAULTS["representations"] if not (r == "equation_latex" and "spoken_equation" in reps)]
    reps = reps + [r for r in base if r not in reps]
    c["representations"] = list(dict.fromkeys(reps))

    # explicit overrides always win, but only for known keys
    clean = {}
    for sec, vals in (preferences or {}).items():
        if sec in c and isinstance(vals, dict):
            for k, v in vals.items():
                if k in c[sec] and type(v) == type(c[sec][k]):
                    c[sec][k] = v; clean.setdefault(sec, {})[k] = v
    d["font_scale"] = min(3.0, max(0.8, float(d["font_scale"])))
    a["rate"] = min(2.0, max(0.5, float(a["rate"])))
    return {"needs": needs, "config": c, "overrides_applied": clean}


def validate_needs(needs: list[str]) -> tuple[list[str], list[str]]:
    good = [n for n in dict.fromkeys(needs) if n in ALL_NEEDS]
    return good, [n for n in dict.fromkeys(needs) if n not in ALL_NEEDS]
