"""Shared paths and helpers for the eval steps. The order of the steps is explained in evals/README.md."""

import json
from pathlib import Path

EVALS = Path(__file__).parent
STEP1 = EVALS / "step1_dataset"
STEP2 = EVALS / "step2_run"
STEP3 = EVALS / "step3_error_analysis"
STEP4 = EVALS / "step4_score"
STEP5 = EVALS / "step5_judge_validation"
STEP6 = EVALS / "step6_compare"
DATASET_FILE = STEP1 / "dataset.jsonl"


def load(path: Path) -> list[dict]:
    """Read a .jsonl file into a list of dicts."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
