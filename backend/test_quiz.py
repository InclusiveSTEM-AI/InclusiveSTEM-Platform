import json
import pipeline as p
import quiz
from test_learn import mk, OHM


def build(blocks, domain="physics"):
    return quiz.build_quiz(mk(blocks, domain))


def test_quiz_is_json_serialisable_and_grounded():
    q = build(OHM)
    json.dumps(q)
    assert q["count"] == len(q["questions"]) >= 3
    for item in q["questions"]:
        assert item["id"] and item["type"] in ("mcq", "truefalse", "fill", "concept")
        assert item["basis"] in ("document", "derived", "general")
        assert item["prompt"] and item["explanation"]


def test_choice_answers_point_to_a_real_option():
    for item in build(OHM)["questions"]:
        if item["type"] in ("mcq", "truefalse"):
            assert 0 <= item["answer"] < len(item["options"])
            assert len(item["options"]) == len(set(item["options"]))  # no duplicate options


def test_truefalse_has_both_true_and_false():
    tfs = [i["answer"] for i in build(OHM)["questions"] if i["type"] == "truefalse"]
    assert 0 in tfs and 1 in tfs  # the data trend gives a true and a flipped-false question


def test_fill_answer_is_a_term_from_the_document():
    fills = [i for i in build(OHM)["questions"] if i["type"] == "fill"]
    assert fills and fills[0]["answer"].lower() in OHM[1].lower()
    assert "________" in fills[0]["prompt"]


def test_open_question_shows_document_model_answer_not_invented():
    concepts = [i for i in build(OHM)["questions"] if i["type"] == "concept"]
    assert concepts and all(c["model_answer"] for c in concepts)
    assert any(c["model_answer"] in " ".join(OHM) for c in concepts)


def test_glossary_question_is_labelled_general():
    gen = [i for i in build(OHM)["questions"] if i["basis"] == "general"]
    assert gen and all(i["type"] == "mcq" for i in gen)


def test_empty_document_returns_no_questions_without_crashing():
    q = quiz.build_quiz({"id": "x", "name": "empty.pdf", "domain": "general_science", "pages": 1, "elements": []})
    assert q["count"] == 0 and q["questions"] == []
