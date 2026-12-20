import os
from dotenv import load_dotenv
load_dotenv()


def _require(name:str) -> str:
    value=os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing env var: {name} (see .env example)")
    return value


# --- Required from .env ---
LLM_MODEL = _require("LLM_MODEL") 
LLM_API_BASE = _require("LLM_API_BASE")
OPENAI_API_KEY = _require("OPENAI_API_KEY")
EMBED_MODEL = _require("EMBED_MODEL")
EMBED_DIMENSIONS = int(_require("EMBED_DIMENSIONS"))
TAVILY_API_KEY = _require("TAVILY_API_KEY")


# --- Optional: defaults to the main model ---
GUARD_MODEL = os.environ.get("GUARD_MODEL", LLM_MODEL)
ENTSOE_API_TOKEN=os.environ.get("ENTSOE_API_TOKEN")

# --- Tunables (starting points, set your own and log them in DECISIONS.md) ---
TOP_K = 4
MAX_HISTORY_MESSAGES = 10
MAX_AGENT_STEPS = 6
