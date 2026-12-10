"""EmbeddingProvider: BGE/Qwen via sentence-transformers when configured; otherwise a lexical hashing embedder.

The hashing embedder is NOT a semantic model; it is a deterministic bag-of-words (uni+bigram) projection that
keeps retrieval functional with no downloads. Responses label which provider produced each retrieval."""
from __future__ import annotations

import os
import numpy as np

from .base import Status


class HashingEmbedder:
    name = "hashing-lexical"
    dim = 1024

    def __init__(self):
        from sklearn.feature_extraction.text import HashingVectorizer
        self.v = HashingVectorizer(n_features=self.dim, alternate_sign=False, norm="l2", ngram_range=(1, 2),
                                   stop_words="english", lowercase=True)

    def embed(self, texts: list[str]) -> np.ndarray:
        return self.v.transform(texts).toarray().astype("float32")


class SentenceTransformerEmbedder:
    def __init__(self, model: str):
        from sentence_transformers import SentenceTransformer
        self.m = SentenceTransformer(model)
        self.name = model
        self.dim = self.m.get_sentence_embedding_dimension()

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.m.encode(texts, normalize_embeddings=True), dtype="float32")


_inst = None
_note = ""


def get_embedder():
    global _inst, _note
    want = os.environ.get("EMBEDDING_MODEL", "").strip()
    if _inst is not None and (not want or _inst.name == want):
        return _inst
    if want:
        try:
            _inst = SentenceTransformerEmbedder(want); _note = ""
            return _inst
        except Exception as exc:
            _note = f"EMBEDDING_MODEL={want} could not be loaded ({type(exc).__name__}); using the lexical hashing fallback."
    _inst = HashingEmbedder()
    return _inst


def reset():
    global _inst
    _inst = None


def status() -> Status:
    e = get_embedder()
    semantic = not isinstance(e, HashingEmbedder)
    return Status("embeddings", "embedding", True, e.name, _note,
                  "" if semantic else "For semantic retrieval: pip install sentence-transformers and set EMBEDDING_MODEL=BAAI/bge-small-en-v1.5",
                  {"semantic": semantic, "dim": e.dim})
