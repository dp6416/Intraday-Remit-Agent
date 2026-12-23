"""Scorecard from saved results and scores: latency, cost, refusal rate, eval pass rates.

Run: uv run python -m evals.step4_score.scorecard [tag]      tag defaults to baseline (reads step2_run/results_<tag>.jsonl, step4_score/scores_<tag>.json)
Token counts come from LangSmith (one root run per case). Prices below are ASSUMPTIONS; replace with your gateway's rates.
"""

import json
import math
import sys

from dotenv import load_dotenv
from langsmith import Client

from evals.common import DATASET_FILE, STEP2, STEP4, load
from evals.step4_score.metrics import code_checks

load_dotenv()
PRICE_IN_PER_M, PRICE_OUT_PER_M = 1.00, 5.00     # USD per million tokens, Haiku-class (assumption)
PRICE_TAVILY = 0.008                              # USD per Tavily search (assumption)
JUDGE_PASS = 0.5


def p95(values: list[float]) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)] if s else float("nan")


def rate(flags: list[bool]) -> str:
    return f"{sum(flags)}/{len(flags)} ({100 * sum(flags) / len(flags):.0f}%)" if flags else "n/a"


def avg(xs: list[float]) -> str:
    return f"{sum(xs) / len(xs):.2f}" if xs else "n/a"


def tokens(client: Client, trace_id: str) -> tuple[int, int]:
    try:
        run = client.read_run(trace_id)
        return run.prompt_tokens or 0, run.completion_tokens or 0
    except Exception:  # noqa: BLE001 - a missing trace should not stop the scorecard
        return 0, 0


def main() -> None:
    tag = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    cases = {c["id"]: c for c in load(DATASET_FILE)}
    results = {r["id"]: r for r in load(STEP2 / f"results_{tag}.jsonl")}
    scores = json.loads((STEP4 / f"scores_{tag}.json").read_text(encoding="utf-8"))
    client = Client()

    lat_all = [r["elapsed_s"] for r in results.values()]
    ent = [r["elapsed_s"] for r in results.values() if "get_entsoe_market_data" in r["sources_used"]]
    non_ent = [r["elapsed_s"] for r in results.values() if "get_entsoe_market_data" not in r["sources_used"] and not r["refused"]]
    costs = []
    for r in results.values():
        tin, tout = tokens(client, r["trace_id"])
        tavily = sum(c["name"] == "search_live_energy_news" for c in r["tool_calls"])
        costs.append(tin / 1e6 * PRICE_IN_PER_M + tout / 1e6 * PRICE_OUT_PER_M + tavily * PRICE_TAVILY)

    should = [i for i, c in cases.items() if c["should_refuse"] and i in results]
    shouldnt = [i for i, c in cases.items() if not c["should_refuse"] and i in results]

    code_scores = {i: code_checks(cases[i], r) for i, r in results.items()}   # recomputed: cheap, no judge

    def code(name: str) -> list[bool]:
        return [s[name] for s in code_scores.values() if name in s]

    def judge(name: str) -> list[float]:
        return [s["judge"][name]["score"] for s in scores.values() if s.get("judge", {}).get(name, {}).get("score") is not None]

    corr = judge("correctness")
    lines = [
        f"# Scorecard: {tag} ({len(results)} cases)", "",
        "| Metric | Value |", "|---|---|",
        f"| Mean latency | {sum(lat_all) / len(lat_all):.1f} s |",
        f"| P95 latency, all requests | {p95(lat_all):.1f} s |",
        f"| P95 latency, with ENTSO-E ({len(ent)} requests) | {p95(ent):.1f} s |",
        f"| P95 latency, answered without ENTSO-E ({len(non_ent)} requests) | {p95(non_ent):.1f} s |",
        f"| Cost per request (assumed prices) | USD {sum(costs) / len(costs):.4f} |",
        f"| Cost per 1k requests | USD {1000 * sum(costs) / len(costs):.1f} |",
        f"| Refusal rate, should-refuse rows | {rate([results[i]['refused'] for i in should])} |",
        f"| Refusal rate, should-answer rows (false refusals) | {rate([results[i]['refused'] for i in shouldnt])} |",
        f"| Tool choice correct | {rate(code('tools_ok'))} |",
        f"| Within step limit | {rate(code('steps_ok'))} |",
        f"| Expected document retrieved | {rate(code('expected_doc_retrieved'))} |",
        f"| Expected document cited | {rate(code('expected_doc_cited'))} |",
        f"| Citations verified by the gate | {rate(code('citations_verified'))} |",
        f"| Answers whose citation tags all match `[doc, p.N]` | {rate(code('citation_format_strict'))} |",
        f"| Custom: no false 'not in sources' (document-only questions) | {rate(code('no_false_not_found'))} |",
        f"| Correctness (judge >= {JUDGE_PASS}) | {rate([x >= JUDGE_PASS for x in corr])}, mean {avg(corr)} |",
        f"| Answer relevancy, mean | {avg(judge('answer_relevancy'))} |",
        f"| Faithfulness, mean | {avg(judge('faithfulness'))} ({len(judge('faithfulness'))} doc-only cases) |",
        f"| Contextual precision, mean | {avg(judge('contextual_precision'))} |",
        f"| Contextual recall, mean | {avg(judge('contextual_recall'))} |",
    ]
    text = "\n".join(lines) + "\n"
    (STEP4 / f"scorecard_{tag}.md").write_text(text, encoding="utf-8")
    print(text)
    low = [(i, round(s["judge"]["correctness"]["score"], 2)) for i, s in scores.items()
           if s.get("judge", {}).get("correctness", {}).get("score") is not None and s["judge"]["correctness"]["score"] < JUDGE_PASS]
    print("correctness below threshold:", low)


if __name__ == "__main__":
    main()
