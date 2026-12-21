"""Phase 4 check: do the right documents come back for the seed questions? Needs the built index and a working gateway key.

Run: uv run python -m scripts.check_retrieval
"""

from remit_agent import config
from remit_agent.retrievers import retrieve

# (question, acceptable doc_source values, optional (first_page, last_page) the hit must fall in)
CASES = [
    ("What was Alpiq's total net installed capacity at 31 December 2025?",
     {"alpiq_ar_2025"}, (18, 18)),
    ("What is a balance group's responsibility for schedule deviations?",
     {"swissgrid_bg_v3_11"}, None),
    ("What criteria make plant outage information inside information?",
     {"remit_reg_consolidated_2024", "acer_remit_guidance_6_1"}, None),
    ("For a delivery interval starting at 14:00, what is the intraday nomination deadline on CH-DE versus CH-IT?",
     {"swissgrid_bg_v3_11"}, (28, 31)),
    ("Do Swissgrid balance-group rules apply on the Italian side of the CH-IT border?",
     {"swissgrid_bg_v3_11"}, None),
]


def main() -> None:
    passed = 0
    for question, sources, pages in CASES:
        hits = retrieve(question, k=config.TOP_K)
        ok = any(
            h.metadata["doc_source"] in sources
            and (pages is None or pages[0] <= h.metadata["page"] <= pages[1])
            for h in hits
        )
        passed += ok
        print(f"\n[{'PASS' if ok else 'FAIL'}] {question}")
        for h in hits:
            print(f"    {h.metadata['doc_source']} p.{h.metadata['page']}  {h.page_content[:70]!r}")
    print(f"\n{passed}/{len(CASES)} questions found the expected source in the top {config.TOP_K}")


if __name__ == "__main__":
    main()
