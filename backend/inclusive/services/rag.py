"""RAG: chunk -> metadata -> embeddings -> vector store (FAISS, numpy fallback) -> retrieval for the tutor."""
from __future__ import annotations

import contextlib
import hashlib
import json

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import tutor
from .. import models
from ..config import settings
from ..providers import embedding
from . import ingest

try:
    import faiss  # type: ignore
except Exception:  # FAISS is optional; numpy cosine search is the fallback
    faiss = None


def _dir():
    p = settings.data_dir / "vectors"
    p.mkdir(parents=True, exist_ok=True)
    return p


def store_kind() -> str:
    return "faiss-flatip" if faiss is not None else "numpy-cosine"


def _digest(chunks) -> str:
    return hashlib.sha256(json.dumps([(c["id"], c["text"]) for c in chunks]).encode()).hexdigest()


def ensure_index(db: Session, doc: models.Document) -> dict:
    """Build (or rebuild when content changed, e.g. after a human correction) the vector index."""
    legacy = ingest.doc_to_legacy(doc)
    chunks = tutor.chunk_document(legacy)
    emb = embedding.get_embedder()
    meta_path = _dir() / f"{doc.id}.json"
    digest = _digest(chunks) + emb.name
    if meta_path.exists() and (_dir() / f"{doc.id}.npy").exists():
        if json.loads(meta_path.read_text()).get("digest") == digest:
            return {"chunks": len(chunks), "rebuilt": False, "provider": emb.name}
    if not chunks:
        return {"chunks": 0, "rebuilt": False, "provider": emb.name}
    vecs = emb.embed([c["text"] for c in chunks])
    np.save(_dir() / f"{doc.id}.npy", vecs)
    meta_path.write_text(json.dumps({"digest": digest, "ids": [c["id"] for c in chunks], "provider": emb.name}))
    concept_by_el = {e.id: (e.concept_id) for e in doc.elements}
    names = {c.id: c.name for c in db.scalars(select(models.Concept).where(models.Concept.document_id == doc.id))}
    db.execute(delete(models.EmbeddingMetadata).where(models.EmbeddingMetadata.document_id == doc.id))
    for i, c in enumerate(chunks):
        db.add(models.EmbeddingMetadata(document_id=doc.id, chunk_id=c["id"], element_id=c["element_id"], page=c["page"] or 0,
                                        section=(c.get("section") or "")[:200], content_type=c["type"],
                                        concept=names.get(concept_by_el.get(c["element_id"]), ""), text=c["text"],
                                        provider=emb.name, dim=int(vecs.shape[1]), vector_index=i))
    db.commit()
    return {"chunks": len(chunks), "rebuilt": True, "provider": emb.name}


def min_similarity() -> float:
    """Minimum cosine similarity for a vector hit. Measured on the sample documents: supported questions score
    0.29-0.77 with the hashing embedder, unsupported ones about 0.10. Semantic models are noisier, so 0.45."""
    import os
    if os.environ.get("RAG_MIN_SCORE"):
        return float(os.environ["RAG_MIN_SCORE"])
    return 0.2 if isinstance(embedding.get_embedder(), embedding.HashingEmbedder) else 0.45


def search(doc_id: str, query: str, top_k: int = 4, min_score: float | None = None) -> list[tuple[str, float]]:
    meta_path, npy = _dir() / f"{doc_id}.json", _dir() / f"{doc_id}.npy"
    if not meta_path.exists() or not npy.exists():
        return []
    min_score = min_similarity() if min_score is None else min_score
    ids = json.loads(meta_path.read_text())["ids"]
    vecs = np.load(npy)
    q = embedding.get_embedder().embed([query])
    if faiss is not None:
        index = faiss.IndexFlatIP(vecs.shape[1]); index.add(vecs)
        scores, idx = index.search(q, min(top_k, len(ids)))
        pairs = [(ids[i], float(s)) for s, i in zip(scores[0], idx[0]) if i >= 0]
    else:
        sims = (vecs @ q[0]); order = np.argsort(-sims)[:top_k]
        pairs = [(ids[i], float(sims[i])) for i in order]
    return [(i, s) for i, s in pairs if s >= min_score]


@contextlib.contextmanager
def use_vectors(db: Session, doc: models.Document):
    """Activate hybrid retrieval for tutor calls made inside the context."""
    info = {"active": False, "store": store_kind(), "provider": embedding.get_embedder().name}
    try:
        info.update(ensure_index(db, doc)); info["active"] = True
    except Exception as exc:
        info["error"] = type(exc).__name__
    token = tutor.VECTOR_RETRIEVER.set((lambda q, k: [i for i, _ in search(doc.id, q, k)]) if info["active"] else None)
    try:
        yield info
    finally:
        tutor.VECTOR_RETRIEVER.reset(token)


def status() -> dict:
    e = embedding.get_embedder()
    return {"vector_store": store_kind(), "embedding_provider": e.name,
            "semantic": not isinstance(e, embedding.HashingEmbedder),
            "note": "" if not isinstance(e, embedding.HashingEmbedder) else
            "Using the lexical hashing embedder. Install sentence-transformers and set EMBEDDING_MODEL (e.g. BAAI/bge-small-en-v1.5) for semantic retrieval."}
