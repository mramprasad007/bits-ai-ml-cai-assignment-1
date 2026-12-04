"""L6 vector index: sentence-transformer embeddings + FAISS exact inner-product search.

* Embeddings: sentence-transformers/all-MiniLM-L6-v2 (384-d, runs on CPU, no API cost). Vectors are
  L2-normalised, so inner product == cosine similarity.
* Index: faiss.IndexFlatIP (exact search). The corpus is ~155 chunks, so exact search costs well under a
  millisecond and needs no approximate-search tuning.
* The index is persisted to data/index/ together with the chunk list and the catalogue hash; it is rebuilt
  automatically when the catalogue file or the embedding model changes.

Owner: Keerthi Lokesh Sai Arjun (2025aa05722)
"""

from __future__ import annotations

import json
import logging
import os
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

# The app only needs PyTorch. If TensorFlow / Keras 3 is also installed, transformers tries to import it and fails
# ("Keras 3 is not yet supported"), so the TensorFlow and Flax backends are switched off before transformers loads.
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("USE_FLAX", "0")
# The tokenizer's Rust thread pool warns ("process just got forked ... Disabling parallelism") whenever the process
# forks after an encode(), e.g. when the HTTP client inspects the platform before an LLM call. Query encoding is a
# single short sentence, so parallel tokenisation brings nothing; switching it off up front silences the warning.
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

# Import order matters on macOS: torch and faiss-cpu each bundle their own OpenMP runtime (libomp). Loading faiss
# first and torch second crashes the process with a segmentation fault (exit 139) on the first encode() call.
# Loading torch (via sentence-transformers) first and faiss second is stable - see docs/CHALLENGES.md.
import torch  # noqa: F401,E402  (must stay above "import faiss")
import faiss  # noqa: E402

from advisor.retrieval.ingest import Chunk, build_chunks, catalogue_hash, load_catalogue

log = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def get_embedder(model_name: str):
    from sentence_transformers import SentenceTransformer  # imported lazily: slow import
    return SentenceTransformer(model_name, device="cpu")


def embed(texts: list[str], model_name: str) -> np.ndarray:
    vecs = get_embedder(model_name).encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vecs, dtype="float32")


class VectorIndex:
    def __init__(self, chunks: list[Chunk], index, model_name: str):
        self.chunks = chunks
        self.index = index
        self.model_name = model_name
        self.by_product: dict[str, list[int]] = {}
        for i, c in enumerate(chunks):
            self.by_product.setdefault(c.product_id, []).append(i)

    # ------------------------------------------------------------------ build / persist
    @classmethod
    def build(cls, catalogue_path: Path, model_name: str) -> "VectorIndex":
        chunks = build_chunks(load_catalogue(catalogue_path))
        t0 = time.perf_counter()
        vecs = embed([c.text for c in chunks], model_name)
        index = faiss.IndexFlatIP(vecs.shape[1])
        index.add(vecs)
        log.info("built index: %d chunks, dim=%d, %.2fs", len(chunks), vecs.shape[1], time.perf_counter() - t0)
        return cls(chunks, index, model_name)

    def save(self, index_dir: Path, catalogue_path: Path) -> None:
        index_dir.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(index_dir / "chunks.faiss"))
        (index_dir / "chunks.json").write_text(json.dumps([c.to_dict() for c in self.chunks], indent=1))
        (index_dir / "meta.json").write_text(json.dumps({
            "model": self.model_name, "catalogue_sha256_16": catalogue_hash(catalogue_path),
            "n_chunks": len(self.chunks), "dim": self.index.d,
        }, indent=1))

    @classmethod
    def load_or_build(cls, index_dir: Path, catalogue_path: Path, model_name: str) -> "VectorIndex":
        meta_path = index_dir / "meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if meta.get("model") == model_name and meta.get("catalogue_sha256_16") == catalogue_hash(catalogue_path):
                chunks = [Chunk(**d) for d in json.loads((index_dir / "chunks.json").read_text())]
                return cls(chunks, faiss.read_index(str(index_dir / "chunks.faiss")), model_name)
            log.info("catalogue or model changed - rebuilding index")
        vi = cls.build(catalogue_path, model_name)
        vi.save(index_dir, catalogue_path)
        return vi

    # ------------------------------------------------------------------ query
    def search(self, query: str, k: int) -> list[tuple[Chunk, float]]:
        q = embed([query], self.model_name)
        scores, idx = self.index.search(q, min(k, self.index.ntotal))
        return [(self.chunks[i], float(s)) for s, i in zip(scores[0], idx[0]) if i >= 0]

    def score_product_chunks(self, query: str, product_ids: list[str]) -> list[tuple[Chunk, float]]:
        """Similarity of the query to every chunk of the given products (used for follow-up questions)."""
        q = embed([query], self.model_name)[0]
        out = []
        for pid in product_ids:
            for i in self.by_product.get(pid, []):
                vec = self.index.reconstruct(i)
                out.append((self.chunks[i], float(np.dot(q, vec))))
        return sorted(out, key=lambda x: -x[1])
