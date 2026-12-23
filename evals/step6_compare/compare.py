"""Before/after table and regression check across runs.

Run: uv run python -m evals.step6_compare.compare baseline hybrid hybrid_citefix
"""

import json
import re
import sys

from evals.common import DATASET_FILE, STEP2, STEP4, STEP6, load
from evals.step4_score.metrics import code_checks


def main() -> None:
    tags = sys.argv[1:] or ["baseline", "hybrid", "hybrid_citefix"]
    cases = {c["id"]: c for c in load(DATASET_FILE)}
    rows = {}
    for tag in tags:
        text = (STEP4 / f"scorecard_{tag}.md").read_text(encoding="utf-8")
        rows[tag] = {re.sub(r" \(\d+ requests\)", "", line.split("|")[1].strip()): line.split("|")[2].strip() for line in text.splitlines() if line.startswith("| ") and "---" not in line}
    names = list(rows[tags[0]])
    out = ["| Metric | " + " | ".join(tags) + " |", "|---|" + "---|" * len(tags)]
    out += [f"| {n} | " + " | ".join(rows[t].get(n, "n/a") for t in tags) + " |" for n in names if n != "Metric"]

    base, last = tags[0], tags[-1]
    res = {t: {r["id"]: r for r in load(STEP2 / f"results_{t}.jsonl")} for t in tags}
    sc = {t: json.loads((STEP4 / f"scores_{t}.json").read_text(encoding="utf-8")) for t in tags}
    out += ["", f"## Regression check: {base} vs {last}", "", "| Case | Check | Before | After |", "|---|---|---|---|"]
    for cid, case in cases.items():
        b, a = res[base][cid], res[last][cid]
        cb, ca = code_checks(case, b), code_checks(case, a)
        for name in cb:
            if name in ca and cb[name] != ca[name]:
                out.append(f"| {cid} | {name} | {cb[name]} | {ca[name]} |")
        jb = sc[base].get(cid, {}).get("judge", {}).get("correctness", {}).get("score")
        ja = sc[last].get(cid, {}).get("judge", {}).get("correctness", {}).get("score")
        if jb is not None and ja is not None and abs(ja - jb) >= 0.3:
            out.append(f"| {cid} | judge correctness | {jb:.2f} | {ja:.2f} |")
        if abs(a["elapsed_s"] - b["elapsed_s"]) > 20:
            out.append(f"| {cid} | latency (s) | {b['elapsed_s']} | {a['elapsed_s']} |")
    text = "\n".join(out)
    (STEP6 / "comparison.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
