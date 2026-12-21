"""Loads the prebuilt index into an in-memory Qdrant and retrieves the top chunks for a query."""

import json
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
    )


def retrieve(query: str, k: int = config.TOP_K) -> list[Document]:
    """Dense similarity search: return the top-k chunks, with their metadata, for the query."""
    return get_vector_store().similarity_search(query, k=k)


def retrieve_with_scores(query: str, k: int = config.TOP_K) -> list[tuple[Document, float]]:
    """Same search, but also return each chunk's similarity score (useful for debugging)."""
    return get_vector_store().similarity_search_with_score(query, k=k)
