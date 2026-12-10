import quality
from test_learn import mk, OHM


def report_for(blocks, domain="physics"):
    return quality.document_report(mk(blocks, domain))


def test_empty_document_fails_extraction_and_does_not_crash():
    report = quality.document_report({"id": "x", "name": "empty.pdf", "pages": 1, "elements": []})
    extraction = next(c for c in report["checks"] if c["id"] == "extraction")
    assert extraction["status"] == "FAILED"
    assert report["summary"]["FAILED"] >= 1


def test_malformed_equation_is_flagged():
    report = report_for(["Title", "V = I * (R"])
    equation_check = next(c for c in report["checks"] if c["id"] == "equations")
    assert equation_check["status"] == "WARNING"


def test_table_with_missing_cell_is_flagged():
    report = report_for(["Title", "A | B | C\n1 | 2 | 3\n4 | 5"])
    table_check = next(c for c in report["checks"] if c["id"] == "tables")
    assert table_check["status"] == "WARNING"


def test_ohm_table_consistency_passes_and_bad_value_warns():
    good = report_for(OHM)
    numeric = next(c for c in good["checks"] if c["id"] == "numerics")
    assert numeric["status"] == "PASS"

    bad = OHM.copy()
    bad[3] = "Voltage (V) | Current (A) | Resistance (ohm)\n2 | 0.2 | 10\n4 | 0.4 | 10\n6 | 0.6 | 99"
    numeric_bad = next(c for c in report_for(bad)["checks"] if c["id"] == "numerics")
    assert numeric_bad["status"] == "WARNING"
    assert "99" in numeric_bad["detail"]


def test_rule_classifier_confidence_is_not_evaluated_as_probability():
    report = report_for(OHM)
    classification = next(c for c in report["checks"] if c["id"] == "classification")
    assert classification["status"] == "NOT_EVALUATED"
    assert "not probabilities" in classification["detail"].lower()


def test_all_statuses_are_in_the_documented_set():
    report = report_for(OHM)
    assert {c["status"] for c in report["checks"]} <= set(quality.STATUSES)
    for element in report["elements"]:
        assert {c["status"] for c in element["checks"]} <= set(quality.STATUSES)


def test_ai_grounding_is_reported_as_not_globally_evaluated():
    report = report_for(OHM)
    ai = next(c for c in report["checks"] if c["id"] == "ai_answers")
    assert ai["status"] == "NOT_EVALUATED"
    assert "per tutor answer" in ai["detail"].lower()
