"""Offline test of the index loader: tiny index files and fake embeddings, so no gateway call is needed."""

import json

import numpy as np
import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from remit_agent import config, retrievers

DIM = 32
RECORDS = [
    {"id": 0, "text": "Intraday nomination deadline is 45 minutes before delivery.",
     "metadata": {"doc_source": "swissgrid_bg_v3_11", "page": 28}},
    {"id": 1, "text": "Alpiq total installed capacity was 5,616 MW at 31 December 2025.",
     "metadata": {"doc_source": "alpiq_ar_2025", "page": 18}},
    {"id": 2, "text": "Inside information is information of a precise nature not made public.",
     "metadata": {"doc_source": "remit_reg_consolidated_2024", "page": 3}},
]


@pytest.fixture
def tiny_index(tmp_path, monkeypatch):
    fake = DeterministicFakeEmbedding(size=DIM)
    (tmp_path / "chunks.jsonl").write_text("\n".join(json.dumps(r) for r in RECORDS), encoding="utf-8")
    np.save(tmp_path / "vectors.npy", np.asarray(fake.embed_documents([r["text"] for r in RECORDS]), dtype=np.float32))
    monkeypatch.setattr(config, "INDEX_DIR", tmp_path)
    monkeypatch.setattr(config, "EMBED_DIMENSIONS", DIM)
    monkeypatch.setattr(retrievers, "embedding_model", lambda: fake)
    retrievers.get_vector_store.cache_clear()
    retrievers._bm25_index.cache_clear()
    yield
    retrievers.get_vector_store.cache_clear()
    retrievers._bm25_index.cache_clear()


def test_retrieve_returns_documents_with_metadata(tiny_index):
    hits = retrievers.retrieve(RECORDS[1]["text"], k=1)
    assert len(hits) == 1
    assert hits[0].page_content == RECORDS[1]["text"]
    assert hits[0].metadata["doc_source"] == "alpiq_ar_2025"
    assert hits[0].metadata["page"] == 18


def test_store_is_built_once(tiny_index):
    assert retrievers.get_vector_store() is retrievers.get_vector_store()


def test_missing_index_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "INDEX_DIR", tmp_path)
    retrievers.get_vector_store.cache_clear()
    with pytest.raises(FileNotFoundError, match="build_index"):
        retrievers.get_vector_store()
    retrievers.get_vector_store.cache_clear()


def test_bm25_finds_exact_terms_and_hybrid_returns_them(tiny_index):
    top = retrievers._bm25_top("installed capacity 5,616 MW", 3)
    assert top[0].metadata["page"] == 18
    assert any(d.metadata["page"] == 18 for d in retrievers.retrieve_hybrid("installed capacity 5,616 MW", k=2))


def test_loading_the_index_makes_no_embedding_call(tmp_path, monkeypatch):
    """Start-up must work with the gateway unreachable: no embedding call until a question is asked."""
    fake = DeterministicFakeEmbedding(size=DIM)
    (tmp_path / "chunks.jsonl").write_text("\n".join(json.dumps(r) for r in RECORDS), encoding="utf-8")
    np.save(tmp_path / "vectors.npy", np.asarray(fake.embed_documents([r["text"] for r in RECORDS]), dtype=np.float32))

    class Unreachable:
        def embed_documents(self, texts):
            raise ConnectionError("gateway unreachable")

        def embed_query(self, text):
            raise ConnectionError("gateway unreachable")

    monkeypatch.setattr(config, "INDEX_DIR", tmp_path)
    monkeypatch.setattr(config, "EMBED_DIMENSIONS", DIM)
    monkeypatch.setattr(retrievers, "embedding_model", lambda: Unreachable())
    retrievers.get_vector_store.cache_clear()
    assert retrievers.get_vector_store() is not None
    retrievers.get_vector_store.cache_clear()
