import pytest

from remit_agent.corpus import build_corpus

REQUIRED_KEYS = {
    "doc_source",
    "publication_year",
    "authority",
    "page",
    "section_heading",
    "chunk_id",
}


@pytest.fixture(scope="module")
def docs():
    """Build the corpus once for all tests in this file (it takes several seconds)."""
    return build_corpus()


def test_metadata_and_swissgrid_pages(docs):
    assert docs, "Expected non-empty corpus"

    for doc in docs:
        assert REQUIRED_KEYS.issubset(doc.metadata.keys())

    swissgrid_pages = {
        doc.metadata["page"]
        for doc in docs
        if doc.metadata["doc_source"] == "swissgrid_bg_v3_11"
    }
    assert any(28 <= page <= 31 for page in swissgrid_pages)


def test_curated_capacity_table(docs):
    table_docs = [
        doc
        for doc in docs
        if doc.metadata["doc_source"] == "alpiq_ar_2025"
        and doc.metadata["page"] == 18
        and "5,616" in doc.page_content
    ]
    assert table_docs


def test_page_offsets(docs):
    capacity_docs = [
        doc
        for doc in docs
        if doc.metadata["doc_source"] == "alpiq_ar_2025" and "5,616" in doc.page_content
    ]
    assert any(doc.metadata["page"] == 18 for doc in capacity_docs)

    intraday_docs = [
        doc
        for doc in docs
        if doc.metadata["doc_source"] == "swissgrid_bg_v3_11"
        and "Intraday process" in doc.page_content
    ]
    assert intraday_docs
    assert any(28 <= doc.metadata["page"] <= 31 for doc in intraday_docs)


def test_running_headers_are_removed(docs):
    assert not any("02011R1227" in doc.page_content for doc in docs)
    assert not any("Technical Balance Group Regulations 28/60" in doc.page_content for doc in docs)
