"""answer(): guard, preferences, agent, citation check and result, in the fixed order."""

import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from langgraph.errors import GraphRecursionError
from langsmith import traceable

from remit_agent import config
from remit_agent.agent import build_agent
from remit_agent.guardrails import ADVISORY_BANNER, REFUSALS, classify_input
from remit_agent.memory import preferences_block, remember_preference
from remit_agent.retrievers import get_vector_store
from remit_agent.tools import (
    get_entsoe_market_data,
    search_live_energy_news,
    search_regulations_and_reports,
)

TOOLS = [search_regulations_and_reports, get_entsoe_market_data, search_live_energy_news, remember_preference]
CITATION_RE = re.compile(r"\[([a-z0-9_]+),\s*p\.(\d+)\]")
TAG_RE = re.compile(r"\[([a-z0-9_]+),([^\]]*)\]")   # any [doc_source, ...] tag, including extended forms
PAGE_RE = re.compile(r"p\.\s*(\d+)(?:\s*[–-]\s*(\d+))?")   # p.9, p.4-5 or p.4 to p.5 with an en dash


@dataclass
class AnswerResult:
    answer: str
    refused: bool = False
    sensitive: bool = False
    sources_used: list[str] = field(default_factory=list)          # tool names called
    retrieved_contexts: list[str] = field(default_factory=list)    # text returned by the document tool (Task 5 needs it)
    tool_calls: list[dict] = field(default_factory=list)           # name and arguments of each call (Task 5 needs it)
    unverified_citations: list[str] = field(default_factory=list)
    new_preferences: list[str] = field(default_factory=list)
    elapsed_s: float = 0.0


@lru_cache(maxsize=1)
def get_agent():
    """Load the index and build the agent once per process."""
    get_vector_store()
    return build_agent(tools=TOOLS)


def extract_citations(text: str) -> set[tuple[str, int]]:
    """Every [doc_source, p.N] tag in the text, as (doc_source, page)."""
    return {(doc, int(page)) for doc, page in CITATION_RE.findall(text)}


def extract_answer_citations(text: str) -> set[tuple[str, int]]:
    """Like extract_citations, but also reads extended tags such as [doc, Art. 4(2), p.12] and [doc, p.9; p.5]."""
    found = set()
    for doc, rest in TAG_RE.findall(text):
        for start, end in PAGE_RE.findall(rest):
            first = int(start)
            last = int(end) if end else first
            found |= {(doc, page) for page in range(first, min(last, first + 10) + 1)}
    return found


@traceable(name="citation_gate")
def verify_citations(answer_text: str, tool_outputs: list[str]) -> list[str]:
    """Citations in the answer that do not appear in any tool output (possible invented sources)."""
    available: set[tuple[str, int]] = set()
    for output in tool_outputs:
        available |= extract_citations(output)
    return sorted(f"[{doc}, p.{page}]" for doc, page in (extract_answer_citations(answer_text) if config.HARNESS_V2 else extract_citations(answer_text)) - available)


def _text(content) -> str:
    if isinstance(content, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return content


def _timing_line(tool_names: list[str], tool_outputs: list[str], elapsed_s: float) -> str:
    """For example 'Sources and timing: documents, ENTSO-E (live), 7.4 s', so the user sees where ENTSO-E was used."""
    parts = []
    if "search_regulations_and_reports" in tool_names:
        parts.append("documents")
    if "get_entsoe_market_data" in tool_names:
        joined = " ".join(tool_outputs)
        mode = "stale" if "STALE" in joined else "cached" if "(cached" in joined and "(live" not in joined else "live"
        parts.append(f"ENTSO-E ({mode})")
    if "search_live_energy_news" in tool_names:
        parts.append("Tavily news")
    sources = ", ".join(parts) if parts else "no tools"
    return f"Sources and timing: {sources}, {elapsed_s:.1f} s"


@traceable(name="answer")
def answer(message: str, history: list[dict] | None = None, preferences: list[str] | None = None) -> AnswerResult:
    """One request, in order: guard, preferences and time, agent, citation check, banner and timing."""
    started = time.perf_counter() #start query duartion timer
    history = (history or [])[-config.MAX_HISTORY_MESSAGES:] #history up to limit
    preferences = preferences or [] 

    guard = classify_input(message) #classify the question guardrail
    if guard.decision != "allow":
        text = f"{REFUSALS[guard.decision]}\n\n{ADVISORY_BANNER}"
        return AnswerResult(answer=text, refused=True, sensitive=True, elapsed_s=round(time.perf_counter() - started, 3)) #total elapsed time captured

    now = datetime.now(ZoneInfo(config.TIMEZONE)).strftime("%A %Y-%m-%d %H:%M (%Z)")
    prefix = f"Current time: {now}"
    block = preferences_block(preferences)
    if block:
        prefix += f"\n{block}"
    messages = [*history, {"role": "user", "content": f"{prefix}\n\n{message}"}]

    try:
        result = get_agent().invoke({"messages": messages}, config={"recursion_limit": 2 * config.MAX_AGENT_STEPS + 1}) #agent invoked
    except GraphRecursionError:
        text = "I could not finish within the step limit. Please ask a narrower question."
        return AnswerResult(answer=text, sensitive=guard.sensitive, elapsed_s=round(time.perf_counter() - started, 3))

    msgs = result["messages"]
    final_text = _text(msgs[-1].content)
    tool_calls = [
        {"name": c["name"], "args": c["args"]}
        for m in msgs
        if getattr(m, "type", "") == "ai"
        for c in (m.tool_calls or [])
    ]
    tool_msgs = [m for m in msgs if getattr(m, "type", "") == "tool"]
    tool_outputs = [_text(m.content) for m in tool_msgs]
    contexts = [_text(m.content) for m in tool_msgs if m.name == "search_regulations_and_reports"]
    names = list(dict.fromkeys(m.name for m in tool_msgs))
    new_prefs = [c["args"].get("text", "").strip()[:200] for c in tool_calls if c["name"] == "remember_preference"]

    unverified = verify_citations(final_text, contexts)
    if unverified:
        final_text += f"\n\nNote: these citations could not be verified against the retrieved passages: {', '.join(unverified)}."
    if guard.sensitive:
        final_text += f"\n\n{ADVISORY_BANNER}"
    elapsed = round(time.perf_counter() - started, 3)
    final_text += f"\n\n{_timing_line(names, tool_outputs, elapsed)}"
    print(f"[remit_agent] answered in {elapsed}s tools={names}", file=sys.stderr)

    return AnswerResult(
        answer=final_text,
        sensitive=guard.sensitive,
        sources_used=names,
        retrieved_contexts=contexts,
        tool_calls=tool_calls,
        unverified_citations=unverified,
        new_preferences=[p for p in new_prefs if p],
        elapsed_s=elapsed,
    )
