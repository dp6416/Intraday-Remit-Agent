"""Run the application on every dataset case and save the raw results (resumable).

Run: uv run python -m evals.step2_run.run [results_file]      default: results_baseline.jsonl (saved next to this file)
"""

import json
import sys
import time
import uuid

from evals.common import DATASET_FILE, STEP2
from remit_agent.pipeline import answer

DATASET = DATASET_FILE


def main() -> None:
    out = STEP2 / (sys.argv[1] if len(sys.argv) > 1 else "results_baseline.jsonl")
    done = {json.loads(line)["id"] for line in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()
    cases = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    for case in cases:
        if case["id"] in done:
            continue
        run_id = str(uuid.uuid4())
        started = time.perf_counter()
        try: #use answer function to 
            r = answer(case["question"], case["history"], case["preferences"], langsmith_extra={"run_id": run_id})
            rec = {"answer": r.answer, "refused": r.refused, "sensitive": r.sensitive, "sources_used": r.sources_used,
                   "retrieved_contexts": r.retrieved_contexts, "tool_calls": r.tool_calls,
                   "unverified_citations": r.unverified_citations, "new_preferences": r.new_preferences, "error": None}
        except Exception as exc:  # noqa: BLE001 - record the failure and continue with the next case
            rec = {"answer": "", "refused": False, "sensitive": False, "sources_used": [], "retrieved_contexts": [],
                   "tool_calls": [], "unverified_citations": [], "new_preferences": [], "error": type(exc).__name__}
        rec |= {"id": case["id"], "trace_id": run_id, "elapsed_s": round(time.perf_counter() - started, 2)}
        with out.open("a", encoding="utf-8") as f:
            row = {"id": case["id"], "category": case["category"], "question": case["question"]} | rec   # identifying fields first
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{case['id']} {rec['elapsed_s']}s refused={rec['refused']} tools={rec['sources_used']} err={rec['error']}", flush=True)


if __name__ == "__main__":
    main()
