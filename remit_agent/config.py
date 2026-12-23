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
LLM_TIMEOUT_S = 25      # fail fast: Vercel stops a function after maxDuration, so a hanging call must not eat all of it
LLM_MAX_RETRIES = 1
EMBED_MODEL = _require("EMBED_MODEL")
EMBED_DIMENSIONS = int(_require("EMBED_DIMENSIONS"))
TAVILY_API_KEY = _require("TAVILY_API_KEY")


# --- Optional: defaults to the main model ---
GUARD_MODEL = os.environ.get("GUARD_MODEL", LLM_MODEL)
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", LLM_MODEL)   # eval judge (Task 5); set a different model to avoid self-preference
ENTSOE_API_TOKEN = os.environ.get("ENTSOE_API_TOKEN")  # optional: the ENTSO-E tool reports "not configured" if None

# --- Tunables (starting points, set your own and log them in DECISIONS.md) ---
TOP_K = 4
GATEWAY_CHECK_TIMEOUT_S = 3   # how long /chat waits to see whether the model gateway answers at all
RETRIEVAL_MODE = os.environ.get("RETRIEVAL_MODE", "hybrid")   # "dense" (Task 5 baseline) or "hybrid" (BM25 + dense, Task 6)
HYBRID_CANDIDATES = 20   # candidates taken from each ranker before fusion
RRF_K = 60               # reciprocal rank fusion constant
HARNESS_V2 = os.environ.get("HARNESS_V2", "1") == "1"   # Task 6: exact citation tags in the prompt, gate reads extended tags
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
ENTSOE_TIMEOUT_S = 30   # per request; ENTSO-E took 4-16 s on 18 Dec and timed out at 15 s on 21 Dec

TAVILY_DOMAINS: list[str] = [
    "entsoe.eu",
    "swissgrid.ch",
    "acer.europa.eu",
    "alpiq.com",
    "montelnews.com",
    "montel.energy",
    "argusmedia.com",
    "icis.com",
]  # Phase 7: fill with trusted domains; an empty list means unrestricted
MAX_MESSAGE_CHARS = 1000 

TIMEZONE = "Europe/Zurich"

