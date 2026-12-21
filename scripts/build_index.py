"""Build the offline corpus index (chunks.jsonl + vectors.npy) once."""

import json

import numpy as np

from remit_agent import config
from remit_agent.corpus import build_corpus
from remit_agent.models import embedding_model

BATCH_SIZE = 64


def main() -> None:
    docs = build_corpus()
    if not docs:
        raise RuntimeError("build_corpus() returned 0 documents")

    texts = [doc.page_content for doc in docs]
    emb = embedding_model()

    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        vectors.extend(emb.embed_documents(batch))

    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[0] != len(docs):
        raise RuntimeError(f"Unexpected embedding shape: {arr.shape} for {len(docs)} docs")

    index_dir = config.INDEX_DIR
    index_dir.mkdir(parents=True, exist_ok=True)

    chunks_path = index_dir / "chunks.jsonl"
    vectors_path = index_dir / "vectors.npy"

    with chunks_path.open("w", encoding="utf-8") as f:
        for i, doc in enumerate(docs):
            record = {
                "id": i,
                "text": doc.page_content,
                "metadata": doc.metadata,
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    np.save(vectors_path, arr)

    print(f"Indexed {len(docs)} chunks (dim={arr.shape[1]})")
    print(f"  {chunks_path}: {chunks_path.stat().st_size:,} bytes")
    print(f"  {vectors_path}: {vectors_path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()