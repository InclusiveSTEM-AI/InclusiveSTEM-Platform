import json
import pipeline as p
import learn

OHM = ["Ohm's Law", "Ohm's Law states that current through a conductor is proportional to voltage.", "V = I * R",
       "Voltage (V) | Current (A) | Resistance (ohm)\n2 | 0.2 | 10\n4 | 0.4 | 10\n6 | 0.6 | 10",
       "Figure 1: Graph of Current vs Voltage. x-axis: Voltage (V); y-axis: Current (A); data: (2,0.2),(4,0.4),(6,0.6)",
       "Figure 2: Circuit diagram of a battery and resistor. Labels: battery, resistor, ammeter"]


def mk(blocks, domain="physics", name="doc.pdf"):
    """Same path as pipeline.process_pdf: classify each block, then build_element."""
    els = [p.build_element("t", 1, i + 1, p.classify(b), b) for i, b in enumerate(blocks)]
    return {"id": "t", "name": name, "domain": domain, "pages": 1, "elements": els, "seconds": 0, "demo": False}


def ids(lesson):
    return [s["id"] for s in lesson["sections"]]


def test_full_lesson_is_json_serialisable_and_ordered():
    les = learn.build_lesson(mk(OHM))
    json.dumps(les)
    assert les["topic"] == "Ohm's Law"
    order = ids(les)
    assert order == sorted(order, key=["overview", "importance", "prerequisites", "concepts", "concept_lessons", "steps", "equations",
                                       "graphs", "tables", "diagrams", "examples", "common_confusions", "important_points",
                                       "quick_revision", "takeaways"].index)
    assert {"equations", "graphs", "tables", "diagrams", "takeaways"} <= set(order)


def test_empty_sections_are_omitted_not_faked():
    les = learn.build_lesson(mk(OHM))
    assert "steps" not in ids(les) and "examples" not in ids(les) and "common_confusions" not in ids(les)
    assert {o["id"] for o in les["omitted"]} >= {"steps", "examples", "common_confusions"}


def test_importance_not_invented():
    les = learn.build_lesson(mk(OHM))
    assert les["importance"][0]["text"] == learn.NO_IMPORTANCE


def test_undefined_variables_are_said_to_be_undefined():
    eq = learn.build_lesson(mk(OHM))["equations"][0]
    assert eq["spoken"] == "V equals I times R"
    assert [v["symbol"] for v in eq["variables"]] == ["V", "I", "R"]
    assert all(v["definition"] is None and v["note"] == learn.NO_VAR for v in eq["variables"])
    assert "Voltage (V)" in eq["variables"][0]["hint"] and "does not explicitly define" in eq["variables"][0]["hint"]


def test_variable_defined_in_text_is_used():
    d = mk(["Force", "Newton's second law relates force and motion.", "F = m * a", "Here F is the net force on the object."])
    v = {x["symbol"]: x for x in learn.build_lesson(d)["equations"][0]["variables"]}
    assert v["F"]["definition"] == "net force on the object" and v["m"]["definition"] is None


def test_graph_description_uses_only_given_data():
    g = learn.build_lesson(mk(OHM))["graphs"][0]
    text = " ".join(g["description"])
    assert "horizontal axis represents Voltage" in text and "measured in V" in text
    assert "increasing trend" in text and "straight line" in text
    assert "Current divided by Voltage is 0.1 at every listed point" in text
    assert "largest Current is 0.6" in text


def test_graph_without_points_is_honest():
    d = mk(["Figure 1: Graph of I vs V."])
    g = learn.build_lesson(d)["graphs"][0]
    assert "No data points could be extracted" in " ".join(g["description"]) and g["flagged"]


def test_table_patterns_are_computed():
    t = learn.build_lesson(mk(OHM))["tables"][0]
    text = " ".join(t["description"])
    assert "3 rows and 3 columns" in text and "Resistance is 10 in every row" in text
    assert "Voltage increases from 2 to 6" in text and "Current divided by Voltage is 0.1 in every row" in text


def test_diagram_does_not_invent_layout():
    dg = learn.build_lesson(mk(OHM))["diagrams"][0]
    text = " ".join(dg["description"])
    assert "battery, resistor, ammeter" in text and "does not say where the parts are placed" in text
    assert "above" not in text.lower() and "left" not in text.lower()


def test_chemistry_spoken_and_balance_check():
    d = mk(["Water formation", "Hydrogen reacts with oxygen to form water.", "2H2 + O2 = 2H2O"], domain="chemistry")
    eq = learn.build_lesson(d)["equations"][0]
    assert eq["spoken"] == "2 H 2 plus O 2 equals 2 H 2 O"
    assert "balanced" in eq["check"] and "H: 4 on the left, 4 on the right" in eq["check"]


def test_pythagoras_spoken_and_structure():
    d = mk(["Pythagorean Theorem", "In a right triangle the squares of the legs sum to the square of the hypotenuse.", "a^2 + b^2 = c^2"], "mathematics")
    eq = learn.build_lesson(d)["equations"][0]
    assert eq["spoken"] == "a squared plus b squared equals c squared"
    assert "the sum of a squared and b squared" in eq["what_it_says"]
    names = [c["name"] for c in learn.build_lesson(d)["concepts"]]
    assert names == ["Right triangle"]


def test_process_and_example_extracted_from_text():
    d = mk(["Bubble sort", "A sorting algorithm is a procedure that puts items in order.",
            "1. Compare two neighbouring items.\n2. Swap them if they are in the wrong order so that larger items move right.\n3. Repeat until no swaps happen.",
            "Example: sort 3, 1, 2. First 3 and 1 swap. Then 3 and 2 swap. The list is 1, 2, 3."], "computer_science")
    les = learn.build_lesson(d)
    assert [s["title"] for s in les["steps"]][0].startswith("Compare two")
    assert "so that larger items move right" in les["steps"][1]["why"]
    assert les["steps"][0]["why"] == "The document does not say why this step happens."
    assert les["examples"] and les["examples"][0]["steps"][0].startswith("Step 1: Example")
    assert les["concepts"][0]["name"] == "Sorting algorithm"


def test_flowchart_labels_become_stages_without_claiming_flow():
    d = mk(["Linear Search", "The algorithm checks each item in a loop until the target is found.",
            "Figure 1: Diagram of a flowchart. Labels: start, compare, found, end"], "computer_science")
    les = learn.build_lesson(d)
    assert [s["title"] for s in les["steps"]][:2] == ["Stage: start", "Stage: compare"]
    assert "does not state the arrows" in " ".join(les["diagrams"][0]["description"])
    assert any(w["term"] == "algorithm" and w["origin"] == "general" for w in les["concepts"][0]["plain_words"])


def test_purpose_confusion_and_prerequisite_cues():
    d = mk(["Diodes", "A diode is a component that lets current flow one way.", "Diodes are used in power supplies to convert AC to DC.",
            "Unlike a resistor, a diode does not obey a straight-line rule.", "Recall that current is the flow of charge."], "physics")
    les = learn.build_lesson(d)
    assert "used in power supplies" in les["importance"][0]["text"]
    assert les["common_confusions"] and "Unlike a resistor" in les["common_confusions"][0]["text"]
    assert any("Recall that current" in x["text"] and x["origin"] == "document" for x in les["prerequisites"])


def test_text_only_document_and_no_title():
    les = learn.build_lesson(mk(["The cell membrane controls what enters the cell. It is made of lipids."], "biology", "biology_cell.pdf"))
    assert les["topic"] == "Biology cell"
    assert "equations" not in ids(les) and "concepts" in ids(les)


def test_empty_document_does_not_crash():
    les = learn.build_lesson({"id": "x", "name": "empty.pdf", "domain": "general_science", "pages": 1, "elements": []})
    assert les["topic"] == "Empty" and les["sections"]


def test_human_edited_description_and_review_flag_are_surfaced():
    d = mk(OHM[:1] + [OHM[4].split(";")[0]])  # graph with no data -> REVIEW
    g = learn.build_lesson(d)["graphs"][0]
    assert g["flagged"]
    d["elements"][1]["review"] = "edited"; d["elements"][1]["rep"]["detailed"] = "Reviewer text."
    g = learn.build_lesson(d)["graphs"][0]
    assert g["human"]["text"].endswith("Reviewer text.") and g["human"]["origin"] == "review" and not g["flagged"]


def test_all_sample_style_docs_build():
    docs = {"mathematics": ["Pythagorean Theorem", "In a right triangle the squares of the legs sum to the square of the hypotenuse.", "a^2 + b^2 = c^2",
                            "Figure 1: Diagram of a right triangle. Labels: side a, side b, hypotenuse c"],
            "biology": ["The Cell", "The nucleus stores genetic material inside the cell.", "Figure 1: Diagram of an animal cell. Labels: nucleus, membrane, mitochondria"],
            "general_science": ["Scientific Method", "A hypothesis is tested with an experiment and revised.",
                                "Figure 1: Graph of Plant Height vs Days. x-axis: Days; y-axis: Height (cm); data: (1,2),(5,6),(10,12)"]}
    for dom, blocks in docs.items():
        les = learn.build_lesson(mk(blocks, dom))
        json.dumps(les)
        assert les["summary_speak"] and les["takeaways"]


def test_classify_accepts_exponent_equations():
    assert p.classify("a^2 + b^2 = c^2") == "equation" and p.classify("V = I * R") == "equation"
    assert p.classify("Figure 1: Diagram of a right triangle. Labels: a, b") == "diagram"


def test_speech_has_no_placeholder_leaks_and_labels_are_numbered():
    les = learn.build_lesson(mk(OHM))
    for s in les["sections"]:
        assert "None" not in s["speak"] and '"' not in s["speak"], s["id"]
    sp = {s["id"]: s["speak"] for s in les["sections"]}
    assert "Graph 1: Graph of Current versus Voltage." in sp["graphs"] and "Equation 1: V equals I times R." in sp["equations"]
    assert sp["importance"].startswith("Why is this topic important? The uploaded document")   # single item is not numbered
    assert "Variables:" in sp["equations"] and "does not define this variable" in sp["equations"]
