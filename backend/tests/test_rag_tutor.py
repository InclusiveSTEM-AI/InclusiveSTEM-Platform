import numpy as np
import pytest


def test_index_is_built_with_metadata_and_retrieves_relevant_chunk(client, processed_doc):
    h, doc = processed_doc
    from inclusive import models
    from inclusive.db import SessionLocal
    from inclusive.services import rag
    db = SessionLocal()
    d = db.get(models.Document, doc["id"])
    info = rag.ensure_index(db, d)
    assert info["chunks"] > 0 and info["rebuilt"] is True
    assert rag.ensure_index(db, d)["rebuilt"] is False                        # cached until content changes
    meta = db.query(models.EmbeddingMetadata).filter_by(document_id=d.id).all()
    assert meta and all(m.page >= 1 and m.content_type and m.text and m.provider for m in meta)
    hits = rag.search(d.id, "relationship between voltage current and resistance", top_k=3)
    top = db.query(models.EmbeddingMetadata).filter_by(document_id=d.id, chunk_id=hits[0][0]).first()
    assert any(w in top.text.lower() for w in ("voltage", "current", "resistance"))
    db.close()


def test_index_rebuilds_after_content_edit(client, processed_doc):
    h, doc = processed_doc
    from inclusive import models
    from inclusive.db import SessionLocal
    from inclusive.services import rag
    db = SessionLocal(); d = db.get(models.Document, doc["id"])
    rag.ensure_index(db, d)
    el = next(e for e in d.elements if e.type == "text" and e.source.strip())
    el.source = el.source + " Zorblax is a made up edited term."
    db.commit()
    assert rag.ensure_index(db, db.get(models.Document, d.id))["rebuilt"] is True
    db.close()


def test_tutor_cites_sources_with_page_and_label(client, processed_doc):
    h, doc = processed_doc
    r = client.post("/api/tutor", json={"doc_id": doc["id"], "question": "What does Ohm's law state?"}, headers=h).json()
    assert r["answer"] and r["sources"]
    s = r["sources"][0]
    assert s["page"] >= 1 and s["element_id"] and s["label"].startswith("Source: physics_ohms_law.pdf, Page ")
    assert r["retrieval"]["method"] in ("hybrid BM25 + vector", "BM25 only") and r["retrieval"]["provider"]
    assert r["llm_used"] is False and r["demo_mode"] is True                  # honest labelling with no model configured


def test_document_specific_question_without_support_is_refused(client, processed_doc):
    h, doc = processed_doc
    r = client.post("/api/tutor", json={"doc_id": doc["id"], "question": "According to the document, what did the author say about quantum chromodynamics gluons?"}, headers=h).json()
    assert r["support"]["status"] == "FAILED" and "will not guess" in r["answer"]


def test_tutor_modes_and_element_modes(client, processed_doc):
    h, doc = processed_doc
    for mode in ("simple", "detail", "steps", "hint", "example", "practice", "explain_equation", "explain_graph", "explain_diagram"):
        r = client.post("/api/tutor", json={"doc_id": doc["id"], "question": "Explain this", "mode": mode}, headers=h)
        assert r.status_code == 200 and r.json()["answer"], mode
    assert client.post("/api/tutor", json={"doc_id": doc["id"], "question": "x", "mode": "nonsense"}, headers=h).status_code == 422


def test_conversation_is_persisted_and_scoped(client, processed_doc, make_user):
    h, doc = processed_doc
    a = client.post("/api/tutor", json={"doc_id": doc["id"], "question": "What is voltage?"}, headers=h).json()
    b = client.post("/api/tutor", json={"doc_id": doc["id"], "question": "Make it simpler", "mode": "simple", "conversation_id": a["conversation_id"]}, headers=h).json()
    assert a["conversation_id"] == b["conversation_id"]
    conv = client.get(f"/api/tutor/conversations/{doc['id']}", headers=h).json()
    assert len(conv[0]["messages"]) == 4
    assert client.get(f"/api/tutor/conversations/{doc['id']}", headers=make_user("student")).status_code == 404


def test_hashing_embedder_is_honestly_labelled_and_normalised():
    from inclusive.providers import embedding
    e = embedding.get_embedder()
    v = e.embed(["voltage and current", "photosynthesis in plants"])
    assert v.shape[0] == 2 and np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)
    assert embedding.status().extra["semantic"] is False
    assert float(v[0] @ v[0]) > float(v[0] @ v[1])


def _legacy(name, doc_name="x.pdf"):
    import pipeline
    from conftest import sample_pdf
    return pipeline.process_pdf(sample_pdf(name), doc_name)


def test_tiny_document_still_retrieves_single_term_questions():
    import tutor
    r = tutor.answer_tutor(_legacy("biology_cell"), "What does the nucleus do?")
    assert r["sources"] and "genetic" in r["sources"][0]["excerpt"]


def test_document_name_never_creates_a_match_on_its_own():
    import tutor
    d = _legacy("physics_ohms_law", "physics_ohms_law.pdf")      # name words (physics, ohms, law) appear in every chunk
    r = tutor.answer_tutor(d, "What did the author say about quantum gluons?")
    assert r["sources"] == []


def test_local_openai_compatible_server_counts_as_configured_without_a_key(monkeypatch):
    import llm
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1"); monkeypatch.setenv("LLM_MODEL", "qwen2.5:7b-instruct")
    s = llm.status()
    assert s["configured"] and s["model"] == "qwen2.5:7b-instruct"
    monkeypatch.setenv("LLM_BASE_URL", "https://api.example.com/v1")      # remote endpoints still need a real key
    assert not llm.status()["configured"]
