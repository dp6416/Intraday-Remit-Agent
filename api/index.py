"""Vercel entry point: exposes the FastAPI `app` from the remit_agent package."""

import sys
from pathlib import Path

# Make sure the repo root (the folder that holds remit_agent/) is importable inside the Vercel function.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from remit_agent.api import app  # noqa: F401  (Vercel looks for a module-level object named `app`)
