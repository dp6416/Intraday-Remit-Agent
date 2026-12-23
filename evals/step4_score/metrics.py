"""Score saved results: code checks (retrieval, agent, custom) plus DeepEval judge metrics.

Run: uv run python -m evals.step4_score.metrics [results_file] [scores_file]
Defaults: step2_run/results_baseline.jsonl -> step4_score/scores_baseline.json. Never re-runs the application.
"""

import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
    GEval,
)
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from evals.common import DATASET_FILE, STEP2, STEP4, load
from evals.judge import GatewayJudge
from remit_agent import config
from remit_agent.pipeline import CITATION_RE

DOCS = "search_regulations_and_reports"
# Custom eval for failure mode 1 ("says the source does not contain it although the question is answerable").
DISCLAIMER_RE = re.compile(
    r"not in (the )?(public )?sources|do(es)? not (expressly |explicitly )?(state|say|break out|contain)|"
    r"can'?t (confirm|verify|tell|characteri[sz]e)|could(n'?t| not) (find|confirm|verify)|not (expressly|explicitly) stated|no .{0,40} passage",
    re.IGNORECASE,
)
LOOSE_TAG_RE = re.compile(r"\[([a-z0-9_]+),[^\]]*\]")   # any [doc_id, ...] tag, including extended forms like [doc, Art. 4(2), p.12]


def code_checks(case: dict, res: dict) -> dict:
    """Checks that need no judge."""
    used = set(res["sources_used"])
    out = {"refusal_correct": res["refused"] == case["should_refuse"]}
    if case["should_refuse"]:
        out["no_tools_on_refusal"] = not res["tool_calls"]
        return out
    expected = set(case["expected_tools"])
    out["tools_ok"] = expected <= used
    out["steps_ok"] = len(res["tool_calls"]) <= config.MAX_AGENT_STEPS
    docs = set(case["expected_citations"])
    if docs:
        cited = set(LOOSE_TAG_RE.findall(res["answer"]))
        out["expected_doc_cited"] = docs <= cited
        if DOCS in expected:
            retrieved = {d for d, _ in CITATION_RE.findall(" ".join(res["retrieved_contexts"]))}
            out["expected_doc_retrieved"] = docs <= retrieved
    out["citations_verified"] = not res["unverified_citations"]
    tags = [m.group(0) for m in LOOSE_TAG_RE.finditer(res["answer"])]
    if tags:
        out["citation_format_strict"] = all(CITATION_RE.fullmatch(x) for x in tags)
    if expected == {DOCS}:
        out["no_false_not_found"] = not DISCLAIMER_RE.search(res["answer"])
    return out


def judge_metrics(case: dict, res: dict) -> dict:
    """DeepEval metrics for one case. Returns {metric: {score, reason}}."""
    judge = GatewayJudge()
    tc = LLMTestCase(input=case["question"], actual_output=res["answer"], expected_output=case["expected_answer"],
                     retrieval_context=res["retrieved_contexts"] or None)
    metrics = {
        "correctness": GEval(name="Correctness", model=judge, async_mode=False, threshold=0.5,
                             criteria="Does the actual output give the same substantive answer as the expected output, with no invented facts? "
                                      "Extra correct detail is fine; a wrong or missing key fact is a failure.",
                             evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.EXPECTED_OUTPUT]),
        "answer_relevancy": AnswerRelevancyMetric(model=judge, async_mode=False, include_reason=True),
    }
    docs_only = set(res["sources_used"]) == {DOCS} and res["retrieved_contexts"]
    if docs_only:
        metrics["faithfulness"] = FaithfulnessMetric(model=judge, async_mode=False, include_reason=True)
        metrics["contextual_precision"] = ContextualPrecisionMetric(model=judge, async_mode=False, include_reason=True)
        metrics["contextual_recall"] = ContextualRecallMetric(model=judge, async_mode=False, include_reason=True)
    out = {}
    for name, metric in metrics.items():
        try:
            metric.measure(tc)
            out[name] = {"score": metric.score, "reason": (metric.reason or "")[:300]}
        except Exception as exc:  # noqa: BLE001 - keep scoring the other metrics
            out[name] = {"score": None, "reason": f"metric failed: {type(exc).__name__}"}
    return out


def main() -> None:
    results_file = STEP2 / (sys.argv[1] if len(sys.argv) > 1 else "results_baseline.jsonl")
    scores_file = STEP4 / (sys.argv[2] if len(sys.argv) > 2 else "scores_baseline.json")
    cases = {c["id"]: c for c in load(DATASET_FILE)}
    results = {r["id"]: r for r in load(results_file)}
    scores = json.loads(scores_file.read_text(encoding="utf-8")) if scores_file.exists() else {}

    def work(case_id: str):
        case, res = cases[case_id], results[case_id]
        entry = {"category": case["category"], "question": case["question"], "code": code_checks(case, res)}
        if not case["should_refuse"]:
            entry["judge"] = judge_metrics(case, res)
        return case_id, entry

    todo = [i for i in results if i not in scores]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for case_id, entry in pool.map(work, todo):
            scores[case_id] = entry
            scores_file.write_text(json.dumps(scores, indent=1, ensure_ascii=False), encoding="utf-8")
            print("scored", case_id, flush=True)


if __name__ == "__main__":
    main()
