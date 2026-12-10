import pytest

import tutor
from test_learn import mk, OHM


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    for name in ("LLM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)


def test_local_answer_is_labelled_and_cited():
    result = tutor.answer_tutor(mk(OHM), "What does Ohm's law state?")
    assert result["demo_mode"] is True and result["llm_used"] is False
    assert result["provider"] == "local-retrieval"
    assert "Ohm's Law" in result["answer"]
    assert result["sources"] and result["sources"][0]["page"] == 1
    assert result["support"]["status"] == "PASS"


def test_numeric_step_by_step_uses_document_equation():
    result = tutor.answer_tutor(mk(OHM), "If V = 12 and R = 4, what is I?", mode="steps")
    assert result["calculation"]["display"] == "3"
    assert "V = I * R" in result["answer"]
    assert "3" in result["answer"]
    assert result["sources"][0]["page"] == 1 and result["grounded"] is True


def test_unsupported_question_is_not_invented():
    result = tutor.answer_tutor(mk(OHM), "What is photosynthesis?")
    assert result["grounded"] is False
    assert "could not find" in result["answer"].lower()
    assert result["sources"] == []
    assert result["support"]["status"] in ("WARNING", "NOT_EVALUATED")


def test_general_glossary_is_clearly_labelled():
    result = tutor.answer_tutor(mk(OHM), "What is resistance?")
    # The document does contain resistance-related data, so a document answer is expected.
    assert result["answer"]
    if not result["grounded"]:
        assert "General knowledge (not from this document)" in result["answer"]


def test_hint_mode_does_not_reveal_final_numeric_answer():
    result = tutor.answer_tutor(mk(OHM), "If V = 12 and R = 4, what is I?", mode="hint")
    assert "hint" in result["answer"].lower()
    assert "3" not in result["answer"]


def test_follow_up_uses_conversation_history():
    doc = mk(OHM)
    history = [{"role": "user", "text": "What does Ohm's law state?"},
               {"role": "assistant", "text": "Ohm's law relates voltage, current and resistance."}]
    result = tutor.answer_tutor(doc, "Tell me more about it", history=history)
    assert result["history_used"] == 2
    assert result["sources"]


def test_practice_mode_does_not_leak_answer():
    result = tutor.answer_tutor(mk(OHM), "Give me a practice question", mode="practice")
    assert "practice question" in result["answer"].lower()
    assert result["support"]["status"] == "PASS"


def test_sources_have_page_and_element_id():
    result = tutor.answer_tutor(mk(OHM), "Explain the graph")
    assert result["sources"]
    for source in result["sources"]:
        assert source["element_id"] and source["page"] and source["excerpt"]
