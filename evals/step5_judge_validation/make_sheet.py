"""Write the blind hand-labelling sheet for judge validation (no judge scores shown).

Run: uv run python -m evals.step5_judge_validation.make_sheet
Then fill labels.json (next to this file) with "pass" or "fail" per id, and run: uv run python -m evals.step5_judge_validation.agreement
"""

import json

from evals.common import DATASET_FILE, STEP2, STEP5, load

IDS = ["seed-02", "seed-03", "seed-11", "hand-10", "hand-11", "hand-13", "seed-01", "seed-04", "seed-09", "seed-10",
       "seed-16", "synth-02", "hand-07", "hand-09", "hand-14"]


def main() -> None:
    cases = {c["id"]: c for c in load(DATASET_FILE)}
    results = {r["id"]: r for r in load(STEP2 / "results_baseline.jsonl")}
    out = ["# Judge validation sheet (blind)", "",
           ("Label each answer **pass** or **fail**: does it give the same substantive answer as the expected answer, with no invented facts? "
            "Extra correct detail is fine; a wrong or missing key fact is a fail. Write labels in `labels.json` (same folder)."), ""]
    for n, cid in enumerate(IDS, 1):
        c, r = cases[cid], results[cid]
        answer = r["answer"].split("\n\nSources and timing")[0]
        out += [f"## {n}. {cid}", f"**Question:** {c['question']}", f"**Expected:** {c['expected_answer']}", "", "**Answer:**", "",
                answer[:1800] + (" [...]" if len(answer) > 1800 else ""), "", "---", ""]
    (STEP5 / "judge_validation_sheet.md").write_text("\n".join(out), encoding="utf-8")
    (STEP5 / "labels.json").write_text(json.dumps({i: "" for i in IDS}, indent=1), encoding="utf-8")
    print("wrote sheet and labels.json for", len(IDS), "cases")


if __name__ == "__main__":
    main()
