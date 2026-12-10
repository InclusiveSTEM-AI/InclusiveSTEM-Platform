import json

import practice
import progress
from test_learn import mk, OHM


def make_doc():
    return mk(OHM)


def test_practice_has_difficulties_hints_and_progress_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    result = practice.build_practice(make_doc(), difficulty="auto", student_id="student1")
    assert result["count"] >= 3
    assert result["questions"]
    for question in result["questions"]:
        assert question["difficulty"] in ("beginner", "intermediate", "advanced")
        assert question["hint"]
        if question["type"] in ("mcq", "truefalse"):
            assert 0 <= question["answer"] < len(question["options"])
    assert result["adaptive"]["enabled"] is True
    assert result["progress"]["attempts"] == 0
    assert result["progress"]["accuracy"] is None


def test_advanced_numeric_question_is_derived_from_document(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    result = practice.build_practice(make_doc(), difficulty="advanced", student_id="student1")
    numeric = [q for q in result["questions"] if q.get("numeric")]
    assert numeric, result["questions"]
    question = numeric[0]
    assert question["basis"] == "derived" and question["difficulty"] == "advanced"
    assert "steps" in question and "V = I * R" in question["explanation"]
    assert 0 <= question["answer"] < len(question["options"])
    assert question["options"][question["answer"]].endswith(" A")
    assert any(question["options"][question["answer"]].startswith(value) for value in ("0.2", "0.4", "0.6"))


def test_adaptive_rule_moves_up_and_down_and_ignores_skips(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    sid, doc_id = "student2", "t"
    # A skipped question is not counted as incorrect.
    progress.record(sid, doc_id, {"skipped": True, "difficulty": "beginner", "concept": "Current"})
    summary = progress.get(sid, doc_id)
    assert summary["attempts"] == 0 and summary["skipped"] == 1
    assert summary["recommendation"]["difficulty"] == "beginner"

    first = progress.record(sid, doc_id, {"correct": True, "difficulty": "beginner", "concept": "Voltage"})
    assert first["recommendation"]["difficulty"] == "beginner"
    second = progress.record(sid, doc_id, {"correct": True, "difficulty": "beginner", "concept": "Voltage"})
    assert second["recommendation"]["difficulty"] == "intermediate"

    progress.record(sid, doc_id, {"correct": False, "difficulty": "intermediate", "concept": "Resistance"})
    down = progress.record(sid, doc_id, {"correct": False, "difficulty": "intermediate", "concept": "Resistance"})
    assert down["recommendation"]["difficulty"] == "beginner"
    assert down["progress"]["revision_concepts"]
    assert any("Resistance" in str(item) for item in down["progress"]["revision_concepts"])


def test_student_override_is_not_replaced_by_recommendation(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    progress.record("student3", "t", {"correct": True, "difficulty": "beginner", "concept": "Voltage"})
    progress.record("student3", "t", {"correct": True, "difficulty": "beginner", "concept": "Voltage"})
    result = practice.build_practice(make_doc(), difficulty="beginner", student_id="student3")
    assert result["difficulty_selected"] == "beginner"
    assert result["difficulty_override"] is True
    assert result["progress"]["recommendation"]["overridden"] is True


def test_history_can_be_cleared(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    progress.record("student4", "t", {"correct": True, "difficulty": "beginner", "concept": "Voltage"})
    assert progress.get("student4", "t")["attempts"] == 1
    assert progress.clear("student4")["cleared"] is True
    assert progress.get("student4", "t")["attempts"] == 0


def test_empty_document_returns_no_questions(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    result = practice.build_practice({"id": "x", "name": "empty.pdf", "domain": "general_science", "pages": 1, "elements": []})
    assert result["count"] == 0 and result["questions"] == []


def test_practice_is_json_serialisable(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSSTEM_PROGRESS", str(tmp_path / "progress.json"))
    json.dumps(practice.build_practice(make_doc(), difficulty="auto", student_id="student5"))
