"""Reads the source PDFs page by page, cleans and chunks them, and attaches citation metadata."""

import re
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from remit_agent import config


@dataclass
class SourceSpec:
    path: Path               # the PDF, or the curated .txt
    doc_source: str          # citation id, e.g. "swissgrid_bg_v3_11" (used in [doc_source, p.N] tags)
    publication_year: int
    authority: str           # "statute" | "guidance" | "report" | "tso_rules"
    first_page: int          # PRINTED page numbers (what a human reads)
    last_page: int
    page_offset: int = 0     # PDF page minus printed page: the two Alpiq reports = 1, the others = 0


SOURCES: list[SourceSpec] = [
    SourceSpec(
        path=config.RAW_DIR / "ACER_REMIT_Guidance_6.1_2024.pdf",
        doc_source="acer_remit_guidance_6_1",
        publication_year=2024,
        authority="guidance",
        first_page=12,       # the Introduction; pages 1-11 are cover, contents and preface
        last_page=137,
        page_offset=0,
    ),
    SourceSpec(
        path=config.RAW_DIR / "Alpiq_Annual_Report_2025.pdf",
        doc_source="alpiq_ar_2025",
        publication_year=2025,
        authority="report",
        first_page=5,        # Key Moments and About us
        last_page=17,        # page 18 (the capacity table) comes from the curated file below
        page_offset=1,
    ),
    SourceSpec(
        path=config.CURATED_DIR / "alpiq_capacity_table_2025.txt",
        doc_source="alpiq_ar_2025",
        publication_year=2025,
        authority="report",
        first_page=18,       # the table is on printed page 18 of the annual report
        last_page=18,
        page_offset=0,       # not used for .txt files
    ),
    SourceSpec(
        path=config.RAW_DIR / "alpiq_interim_report_2026_en.pdf",
        doc_source="alpiq_interim_2026",
        publication_year=2026,
        authority="report",
        first_page=1,        # key figures, financial review, outlook
        last_page=8,         # pages 9-18 are financial statements and publishing details
        page_offset=1,
    ),
    SourceSpec(
        path=config.RAW_DIR / "REMIT_Regulation_consolidated_2024-11-08.pdf",
        doc_source="remit_reg_consolidated_2024",
        publication_year=2024,
        authority="statute",
        first_page=1,
        last_page=44,
        page_offset=0,
    ),
    SourceSpec(
        path=config.RAW_DIR / "Swissgrid Technical BG Regulations V3.11 (EN).pdf",
        doc_source="swissgrid_bg_v3_11",
        publication_year=2026,   # "Version 3.11 of 01.01.2026"
        authority="tso_rules",
        first_page=1,
        last_page=60,
        page_offset=0,
    ),
]

# Running headers and footers that repeat on every page. They are noise, so clean_text() removes them.
_RUNNING_HEADER_RES = [
    re.compile(r"^02011R1227\b.*\d+$"),                                          # consolidated REMIT Regulation
    re.compile(r"^Alpiq (?:Annual|Interim) Report \d{4}(?: [A-Za-z ]+)? \d+$"),  # both Alpiq reports
    re.compile(r"^Technical Balance Group Regulations \d+/\d+$"),                # Swissgrid V3.11
    re.compile(r"^A C E R G U I D A N C E\b.*$"),                                # ACER Guidance page header
    re.compile(r"(?i)^page \d+ of \d+$"),                                        # ACER "Page 40 of 137"
]

# Section headings, one pattern per document (checked against one cleaned line at a time).
_HEADING_RES = {
    "remit_reg_consolidated_2024": re.compile(r"^Article\s+\d+[a-z]?(?:\s+[A-Z][^.;:()]{0,80})?$"),
    "swissgrid_bg_v3_11": re.compile(r"^\d{1,2}(?:\.\d+)*\s+[A-Z][a-z](?!.*\s\d+$)"),
    "acer_remit_guidance_6_1": re.compile(
        r"^(?:1\. Introduction|2\. REMIT scope|3\. Application of the definition"
        r"|4\. Application of the obligation to disclose|5\. Prohibition of insider trading"
        r"|6\. Prohibitions of market manipulation|7\. Application of the obligation on the"
        r"|8\. Registration of market participants|9\. Application of the obligations of persons"
        r"|10\. REMIT compliance)"
    ),
}

_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=config.CHUNK_SIZE_CHARS,
    chunk_overlap=config.CHUNK_OVERLAP_CHARS,
)


def load_pages(spec: SourceSpec) -> list[tuple[int, str]]:
    """Return (printed_page_number, text) for printed pages first_page..last_page."""
    suffix = Path(spec.path).suffix.lower()

    if suffix == ".txt":
        text = Path(spec.path).read_text(encoding="utf-8").strip()
        return [(spec.first_page, text)] if text else []

    if suffix == ".pdf":
        reader = PdfReader(spec.path)
        pages: list[tuple[int, str]] = []
        for printed_page in range(spec.first_page, spec.last_page + 1):
            index = printed_page + spec.page_offset - 1   # pypdf counts from 0
            if index >= len(reader.pages):
                raise ValueError(f"{spec.doc_source}: printed page {printed_page} is past the end of the PDF")
            text = (reader.pages[index].extract_text() or "").strip()
            if not text:
                continue
            pages.append((printed_page, text))
        return pages

    raise ValueError(f"{spec.path}: load_pages only handles .pdf and .txt files")


def clean_text(text: str) -> str:
    """Light cleanup only: normalise line breaks, join hyphenated words, drop running headers."""
    if not text:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n")
    normalized = re.sub(r"([A-Za-zÀ-ÖØ-öø-ÿ])-\s*\n\s*([a-zà-öø-ÿ])", r"\1\2", normalized)

    cleaned_lines: list[str] = []
    for raw_line in normalized.split("\n"):
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not line:
            cleaned_lines.append("")
            continue
        if any(pattern.match(line) for pattern in _RUNNING_HEADER_RES):
            continue
        cleaned_lines.append(line)

    return re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned_lines)).strip()


def detect_heading(line_or_text: str, doc_source: str) -> str | None:
    """Return a heading if the text starts a section, else None."""
    if not line_or_text:
        return None
    line = re.sub(r"\s+", " ", line_or_text.splitlines()[0]).strip()
    if not line or len(line) > 160:
        return None
    pattern = _HEADING_RES.get(doc_source)
    if pattern is not None and pattern.match(line):
        return line
    return None


def split_page(page_no: int, text: str, spec: SourceSpec, heading: str) -> list[Document]:
    """Split ONE page's text into chunks; every chunk keeps the page number and metadata."""
    if not text:
        return []
    docs: list[Document] = []
    for chunk in _SPLITTER.split_text(text):
        chunk = chunk.strip()
        if len(chunk) < 80:       # tiny fragments add noise
            continue
        docs.append(
            Document(
                page_content=chunk,
                metadata={
                    "doc_source": spec.doc_source,
                    "publication_year": spec.publication_year,
                    "authority": spec.authority,
                    "page": page_no,
                    "section_heading": heading,
                },
            )
        )
    return docs


def build_corpus(sources: list[SourceSpec] = SOURCES) -> list[Document]:
    """Run every spec through load_pages -> clean_text -> heading tracking -> split_page."""
    corpus: list[Document] = []
    chunk_id = 0

    for spec in sources:
        current_heading = ""
        is_curated_text = Path(spec.path).suffix.lower() == ".txt"

        for page_no, raw_text in load_pages(spec):
            if is_curated_text:
                # Hand-checked text: keep it exactly as typed and as ONE chunk, so the numbers stay together.
                corpus.append(
                    Document(
                        page_content=raw_text,
                        metadata={
                            "doc_source": spec.doc_source,
                            "publication_year": spec.publication_year,
                            "authority": spec.authority,
                            "page": page_no,
                            "section_heading": "Installed capacity and production 2025",
                            "chunk_id": chunk_id,
                        },
                    )
                )
                chunk_id += 1
                continue

            cleaned = clean_text(raw_text)
            if not cleaned:
                continue
            for line in cleaned.splitlines():
                detected = detect_heading(line, spec.doc_source)
                if detected:
                    current_heading = detected
            # Documents without heading patterns (the Alpiq reports) fall back to the page's first line.
            heading = current_heading or cleaned.splitlines()[0][:100]
            for doc in split_page(page_no, cleaned, spec, heading):
                doc.metadata["chunk_id"] = chunk_id
                corpus.append(doc)
                chunk_id += 1

    return corpus


if __name__ == "__main__":
    docs = build_corpus()
    counts: dict[str, int] = {}
    for d in docs:
        src = d.metadata["doc_source"]
        counts[src] = counts.get(src, 0) + 1
    print("Total chunks:", len(docs))
    print("Per doc_source:", counts)
    for sample in docs[:3]:
        print("---")
        print(sample.metadata)
        print(sample.page_content[:200])
