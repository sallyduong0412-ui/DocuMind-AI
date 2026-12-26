"""Step 3 – embeddings + semantic search.

Two interchangeable back-ends behind one class:
  * "tfidf" (default): scikit-learn character n-gram TF-IDF. No download,
    works offline, handles Vietnamese diacritics. Good enough for the demo.
  * "e5": sentence-transformers + intfloat/multilingual-e5-small (MIT), stored
    in a FAISS index when faiss is installed. Set DOCUMIND_EMBEDDINGS=e5.
Both return cosine similarity in [0, 1].
"""
from __future__ import annotations

import os

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .models import Chunk


class Retriever:
    def __init__(self, chunks: list[Chunk], backend: str | None = None):
        self.chunks = chunks
        self.backend = (backend or os.getenv("DOCUMIND_EMBEDDINGS", "tfidf")).lower()
        self._faiss = None
        texts = [f"{c.section}. {c.text}" for c in chunks] or [""]
        if self.backend == "e5":
            try:
                self._init_e5(texts)
                return
            except Exception as exc:  # missing package or model download failed
                print(f"[retrieval] e5 unavailable ({exc}); falling back to TF-IDF")
                self.backend = "tfidf"
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.matrix = self.vec.fit_transform(texts)

    # --- e5 back-end -------------------------------------------------------
    def _init_e5(self, texts: list[str]) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer("intfloat/multilingual-e5-small")
        emb = self.model.encode([f"passage: {t}" for t in texts], normalize_embeddings=True)
        self.emb = np.asarray(emb, dtype="float32")
        try:
            import faiss

            self._faiss = faiss.IndexFlatIP(self.emb.shape[1])
            self._faiss.add(self.emb)
        except ImportError:
            self._faiss = None

    def _encode_query(self, q: str) -> np.ndarray:
        if self.backend == "e5":
            return np.asarray(self.model.encode([f"query: {q}"], normalize_embeddings=True), dtype="float32")
        return self.vec.transform([q])

    # --- public API --------------------------------------------------------
    def search(self, query: str, k: int = 4, doc_ids: set[str] | None = None) -> list[tuple[Chunk, float]]:
        if not self.chunks:
            return []
        qv = self._encode_query(query)
        if self.backend == "e5":
            scores = (self.emb @ qv[0]).ravel()
        else:
            scores = (self.matrix @ qv.T).toarray().ravel()
        order = np.argsort(-scores)
        out = []
        for i in order:
            c = self.chunks[int(i)]
            if doc_ids and c.doc_id not in doc_ids:
                continue
            out.append((c, float(scores[int(i)])))
            if len(out) >= k:
                break
        return out

    def similarity(self, a: str, b: str) -> float:
        if self.backend == "e5":
            ea = self._encode_query(a)[0]
            eb = self._encode_query(b)[0]
            return float(ea @ eb)
        m = self.vec.transform([a, b])
        return float((m[0] @ m[1].T).toarray()[0, 0])
