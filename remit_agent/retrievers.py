"""Loads the prebuilt index into an in-memory Qdrant and retrieves the top chunks for a query."""

import json
import math
import re
from collections import Counter
from functools import lru_cache

import numpy as np
from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams

from remit_agent import config
from remit_agent.models import embedding_model


@lru_cache(maxsize=1)
def get_vector_store() -> QdrantVectorStore:
    """Load the prebuilt index into an in-memory Qdrant. No embedding calls happen here.

    The first call reads data/index/ and builds the store; later calls return the same store,
    so the index is loaded once per process (once per cold start on Vercel), never per request.
    """
    chunks_path = config.INDEX_DIR / "chunks.jsonl"
    vectors_path = config.INDEX_DIR / "vectors.npy"
    if not chunks_path.exists() or not vectors_path.exists():
        raise FileNotFoundError(
            f"Index files not found in {config.INDEX_DIR}. Build them with: uv run python -m scripts.build_index"
        )

    records = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    vectors = np.load(vectors_path)
    if len(records) != len(vectors):
        raise ValueError(f"Index mismatch: {len(records)} chunks but {len(vectors)} vectors. Rebuild the index.")
    if vectors.shape[1] != config.EMBED_DIMENSIONS:
        raise ValueError(
            f"Index vectors have {vectors.shape[1]} dimensions, config.EMBED_DIMENSIONS is {config.EMBED_DIMENSIONS}. "
            "Rebuild the index after changing the embedding model."
        )

    client = QdrantClient(":memory:")
    client.create_collection(
        collection_name=config.COLLECTION_NAME,
        vectors_config=VectorParams(size=config.EMBED_DIMENSIONS, distance=Distance.COSINE),
    )
    # langchain-qdrant reads the text from payload["page_content"] and the metadata from payload["metadata"].
    points = [
        PointStruct(
            id=record["id"],
            vector=vectors[i].tolist(),
            payload={"page_content": record["text"], "metadata": record["metadata"]},
        )
        for i, record in enumerate(records)
    ]
    client.upsert(collection_name=config.COLLECTION_NAME, points=points)

    return QdrantVectorStore(
        client=client,
        collection_name=config.COLLECTION_NAME,
        embedding=embedding_model(),   # only used to embed the user's question at query time
        validate_embeddings=False,         # the default makes one embedding call at start-up, which fails or hangs when the
        validate_collection_config=False,  # gateway is unreachable; the index was built with the same model and size
    )


_TOKEN_RE = re.compile(r"\w+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@lru_cache(maxsize=1)
def _bm25_index() -> tuple[list[dict], list[Counter], list[int], dict[str, int], float]:
    """Tokenise every chunk once: records, term counts, lengths, document frequency, average length."""
    lines = (config.INDEX_DIR / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    counts = [Counter(_tokens(r["text"])) for r in records]
    lengths = [sum(c.values()) for c in counts]
    df: Counter = Counter()
    for c in counts:
        df.update(c.keys())
    return records, counts, lengths, dict(df), sum(lengths) / len(lengths)


def _bm25_top(query: str, n: int, k1: float = 1.5, b: float = 0.75) -> list[Document]:
    """Keyword ranking (BM25): rewards exact terms such as article numbers, 'A01' or 'T-45' that embeddings blur."""
    records, counts, lengths, df, avg_len = _bm25_index()
    terms = set(_tokens(query))
    scores = []
    for i, c in enumerate(counts):
        s = 0.0
        for t in terms:
            if t in c:
                idf = math.log(1 + (len(records) - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * c[t] * (k1 + 1) / (c[t] + k1 * (1 - b + b * lengths[i] / avg_len))
        scores.append(s)
    top = sorted(range(len(records)), key=lambda i: scores[i], reverse=True)[:n]
    return [Document(page_content=records[i]["text"], metadata=records[i]["metadata"]) for i in top if scores[i] > 0]


def retrieve_hybrid(query: str, k: int = config.TOP_K) -> list[Document]:
    """Fuse the dense ranking and the BM25 ranking with reciprocal rank fusion."""
    rankings = [get_vector_store().similarity_search(query, k=config.HYBRID_CANDIDATES), _bm25_top(query, config.HYBRID_CANDIDATES)]
    fused: dict[str, float] = {}
    docs: dict[str, Document] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking):
            fused[doc.page_content] = fused.get(doc.page_content, 0.0) + 1.0 / (config.RRF_K + rank + 1)
            docs[doc.page_content] = doc
    return [docs[key] for key in sorted(fused, key=fused.get, reverse=True)[:k]]


def retrieve(query: str, k: int = config.TOP_K) -> list[Document]:
    """Return the top-k chunks for the query, dense only or hybrid depending on config.RETRIEVAL_MODE."""
    if config.RETRIEVAL_MODE == "hybrid":
        return retrieve_hybrid(query, k)
    return get_vector_store().similarity_search(query, k=k)


def retrieve_with_scores(query: str, k: int = config.TOP_K) -> list[tuple[Document, float]]:
    """Same search, but also return each chunk's similarity score (useful for debugging)."""
    return get_vector_store().similarity_search_with_score(query, k=k)
