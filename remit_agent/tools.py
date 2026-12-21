"""The agent tools: document search, ENTSO-E market data and live news search."""

from langchain.tools import tool
from remit_agent import config
from remit_agent.retrievers import retrieve

def format_hits(hits) -> str:
    max_tool_char = config.MAX_TOOL_CHARS
    blocks = []

    for hit in hits:
        if isinstance(hit, dict):
            meta = hit.get("metadata") or {}
            text = hit.get("text") or hit.get("page_content") or ""
        else:
            meta = getattr(hit, "metadata", None) or {}
            text = getattr(hit, "page_content", "") or ""

        source = meta.get("doc_source", "unknown")
        page = meta.get("page", "?")
        heading = meta.get("section_heading", "")
        blocks.append(f"{source} - {page} - {heading}\n {text[:max_tool_char]}")

    return "\n".join(blocks)


@tool
def search_regulations_and_reports(query: str) -> str:
    """Search the local corpus of Alpiq reports, Swissgrid rules, and REMIT documents.

    Use for:
    - Alpiq filings (2025 Annual Report, 2026 Interim Report): installed capacity,
      generation mix, asset upgrades, financial highlights, and outlook.
    - Consolidated REMIT Regulation (2024): binding EU definitions, prohibitions,
      inside-information disclosure duties, and reporting/PPAET obligations.
    - ACER REMIT Guidance 6.1: non-binding interpretation, outage disclosure tests,
      market-abuse examples, and compliance guidance.
    - Swissgrid Technical BG Regulations V3.11: balance-group schedule rules,
      intraday nomination processes by border, and message formats.

    Do not use for:
    - Live or historical market prices, cross-border flows, or real-time outages
      (use ENTSO-E or web search).
    - Breaking news or post-cutoff notices.

    Rules & query tips:
    - Pass specific English terms, article numbers, or section names.
    - Prefer 2026 Interim Report over 2025 Annual Report when dated facts conflict.
    - Cite the REMIT Regulation for binding obligations and ACER Guidance for
      non-binding interpretation.
      -Search in English
    """
    return format_hits(retrieve(query))