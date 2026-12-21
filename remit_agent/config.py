import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _require(name:str) -> str:
    value=os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing env var: {name} (see .env.example)")
    return value


# --- Required from .env ---
LLM_MODEL = _require("LLM_MODEL") 
LLM_API_BASE = _require("LLM_API_BASE")
OPENAI_API_KEY = _require("OPENAI_API_KEY")
TEMPERATURE = 1
EMBED_MODEL = _require("EMBED_MODEL")
EMBED_DIMENSIONS = int(_require("EMBED_DIMENSIONS"))
TAVILY_API_KEY = _require("TAVILY_API_KEY")


# --- Optional: defaults to the main model ---
GUARD_MODEL = os.environ.get("GUARD_MODEL", LLM_MODEL)
ENTSOE_API_TOKEN = os.environ.get("ENTSOE_API_TOKEN")  # optional: the ENTSO-E tool reports "not configured" if None

# --- Tunables (starting points, set your own and log them in DECISIONS.md) ---
TOP_K = 4
MAX_HISTORY_MESSAGES = 10
MAX_AGENT_STEPS = 6

# --- Directories ---


ROOT_DIR =Path(__file__).resolve().parents[1]
RAW_DIR = ROOT_DIR/"data"/"raw"
CURATED_DIR = ROOT_DIR/"data"/"curated"
FRONTEND_DIR = ROOT_DIR/"frontend"
INDEX_DIR = ROOT_DIR/"data"/"index"
COLLECTION_NAME = "intraday_remit"

# --- Chunking ---
CHUNK_SIZE_CHARS = 1800
CHUNK_OVERLAP_CHARS = 240

# --- Output limitations ---
MAX_TOOL_CHARS = 8000   # room for TOP_K chunks of about 1800 characters plus their tags

ENTSOE_CACHE_TTL_S = 600 #seconds response is cached

TAVILY_DOMAINS: list[str] = []  # Phase 7: fill with trusted domains; an empty list means unrestricted
MAX_MESSAGE_CHARS = 1000 

TIMEZONE = "Europe/Zurich"

