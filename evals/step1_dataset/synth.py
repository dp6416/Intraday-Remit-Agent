"""Generate synthetic goldens from corpus chunks with the DeepEval Synthesizer. Run once, then review by hand.

Run: uv run python -m evals.step1_dataset.synth
"""

import json
import random

from deepeval.synthesizer import Synthesizer

from evals.common import STEP1
from evals.judge import GatewayJudge
from remit_agent import config

PICKS = {"remit_reg_consolidated_2024": 2, "swissgrid_bg_v3_11": 2, "acer_remit_guidance_6_1": 1, "alpiq_interim_2026": 1} #sample 6 chunks 


def main() -> None:
    rows = [json.loads(line) for line in (config.INDEX_DIR / "chunks.jsonl").read_text(encoding="utf-8").splitlines()] #loads json index rows from index directory
    rng = random.Random(7) #to be able to replicate sampling
    chosen = []
    for doc, n in PICKS.items():
        pool = [r for r in rows if r["metadata"]["doc_source"] == doc and 700 < len(r["text"]) < 2500]
        chosen += rng.sample(pool, n) #sample per the dictionary
    contexts = [[r["text"]] for r in chosen]
    goldens = Synthesizer(model=GatewayJudge(), async_mode=True).generate_goldens_from_contexts(
        contexts=contexts, include_expected_output=True, max_goldens_per_context=1) #gateway judge decides the questions (goldens) based on the contexts provided 
    out = []
    for g, r in zip(goldens, chosen, strict=False):
        out.append({"question": g.input, "expected_answer": g.expected_output,
                    "doc_source": r["metadata"]["doc_source"], "page": r["metadata"]["page"]})
    (STEP1 / "synthetic_raw.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for o in out:
        print(f"[{o['doc_source']} p.{o['page']}] {o['question']}")


if __name__ == "__main__":
    main()
