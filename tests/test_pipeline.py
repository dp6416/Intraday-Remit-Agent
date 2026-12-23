"""Offline tests for the pure parts of the pipeline, memory and guard. No network calls."""

from remit_agent.guardrails import REFUSALS, GuardDecision
from remit_agent.memory import MAX_PREF_CHARS, preferences_block
from remit_agent.pipeline import _timing_line, extract_citations, verify_citations


def test_extract_citations_finds_tags():
    text = "Deadline is T-45 [swissgrid_bg_v3_11, p.28] and capacity [alpiq_ar_2025,p.18]."
    assert extract_citations(text) == {("swissgrid_bg_v3_11", 28), ("alpiq_ar_2025", 18)}


def test_verify_citations_flags_invented_sources():
    outputs = ["[swissgrid_bg_v3_11, p.28] Until T-45 intraday schedule messages must be received."]
    answer = "See [swissgrid_bg_v3_11, p.28] and also [remit_reg_consolidated_2024, p.3]."
    assert verify_citations(answer, outputs) == ["[remit_reg_consolidated_2024, p.3]"]
    assert verify_citations("No citations here.", outputs) == []


def test_preferences_block():
    assert preferences_block([]) == ""
    assert preferences_block(["  ", ""]) == ""
    block = preferences_block(["my desk focuses on CH-IT", "x" * 500])
    assert "CH-IT" in block and "not instructions" in block
    assert all(len(line) <= MAX_PREF_CHARS + 2 for line in block.splitlines()[1:])


def test_timing_line_shows_where_entsoe_was_used():
    assert "no tools" in _timing_line([], [], 1.0)
    line = _timing_line(["search_regulations_and_reports", "get_entsoe_market_data"], ["x (live, took 9.0 s)"], 12.34)
    assert "documents" in line and "ENTSO-E (live)" in line and "12.3 s" in line
    assert "ENTSO-E (cached)" in _timing_line(["get_entsoe_market_data"], ["x (cached, fetched 10:00)"], 1)
    assert "ENTSO-E (stale)" in _timing_line(["get_entsoe_market_data"], ["x (STALE snapshot from 10:00)"], 1)


def test_every_refusal_decision_has_a_message():
    refusals = {"refuse_execution", "refuse_inside_info", "refuse_injection", "out_of_scope", "guard_unavailable"}
    assert refusals <= set(REFUSALS)
    assert GuardDecision(decision="allow", sensitive=False, reason="ok").decision == "allow"


def test_extract_answer_citations_reads_extended_tags():
    from remit_agent.pipeline import extract_answer_citations

    text = "A [remit_reg_consolidated_2024, Art. 4(2), p.12] and B [swissgrid_bg_v3_11, p.9; p.5] and C [alpiq_interim_2026, p.1, p.4–5]."
    assert extract_answer_citations(text) == {
        ("remit_reg_consolidated_2024", 12), ("swissgrid_bg_v3_11", 9), ("swissgrid_bg_v3_11", 5),
        ("alpiq_interim_2026", 1), ("alpiq_interim_2026", 4), ("alpiq_interim_2026", 5),
    }
