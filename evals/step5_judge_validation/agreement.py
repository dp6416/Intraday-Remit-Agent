"""Compare the judge's correctness verdicts with the hand labels in labels.json (this folder).

Run: uv run python -m evals.step5_judge_validation.agreement
"""

import json

from evals.common import STEP4, STEP5
from evals.step4_score.scorecard import JUDGE_PASS


def main() -> None:
    labels = json.loads((STEP5 / "labels.json").read_text(encoding="utf-8"))
    scores = json.loads((STEP4 / "scores_baseline.json").read_text(encoding="utf-8"))
    rows, agree = [], 0
    for cid, label in labels.items():
        if label not in ("pass", "fail"):
            raise SystemExit(f"label missing or invalid for {cid}")
        score = scores[cid]["judge"]["correctness"]["score"]
        verdict = "pass" if score >= JUDGE_PASS else "fail"
        agree += verdict == label
        rows.append(f"| {cid} | {label} | {verdict} ({score:.2f}) | {'yes' if verdict == label else '**NO**'} |")
    text = "\n".join(["| Case | Hand label | Judge | Agree |", "|---|---|---|---|", *rows, "",
                      f"Agreement: {agree}/{len(labels)} ({100 * agree / len(labels):.0f}%)"])
    (STEP5 / "judge_validation.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
