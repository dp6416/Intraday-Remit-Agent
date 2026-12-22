## What This Is
`remit_agent` is a stateless, read-only Intraday Power Dispatch & REMIT Compliance Copilot for Swiss and European power markets (Swissgrid balance-group rules, REMIT, public Alpiq reports, ENTSO-E market data, and filtered energy news). It exposes a FastAPI service (run locally; the Vercel files are kept but unused because the model gateway is company-network only) and a CLI for research queries, enforcing fail-closed input guardrails, grounded citations, and strict non-execution boundaries before returning responses.

## Architecture
Requests move through the pipeline in this order:

`guard` → `memory` → `agent` → `tools` → `citation gate`

* **Entrypoints & hosting:** `api/index.py` and `vercel.json` are the unused Vercel entrypoint; `remit_agent/api.py` hosts the FastAPI app; `remit_agent/__main__.py` (or package CLI module) runs the CLI.
* **Core modules (under `remit_agent/`):** `config.py` (settings), `models.py` (LLM/guard model factories), `guardrails.py` (`GuardDecision`, fail-closed `classify_input`), `memory.py` (`remember_preference` tool, preferences block), `agent.py` (system prompt, `build_agent`), `pipeline.py` (`answer()`: guard, preferences, agent, citation gate, timing line), `schemas.py`, `tools.py` (`@tool` definitions), `market_data.py` (ENTSO-E client and cache; never name a file `entsoe.py`), `retrievers.py` (in-memory Qdrant from the prebuilt index), `corpus.py` (sources, page offsets, chunking).
* **Offline build & scripts:** `scripts/build_index.py` builds the committed retrieval index.
* **Import layering rule:** Files import only from earlier files in the dependency order—never create circular or upward imports from lower layers into higher layers.

## Commands
* **Install:** `uv sync`
* **Run the API:** `uv run uvicorn remit_agent.api:app --port 8000`
* **Run the CLI:** `uv run python -m remit_agent`
* **Tests (offline):** `uv run pytest`
* **Live checks (need the gateway):** `uv run python -m scripts.check_guard`, `uv run python -m scripts.check_retrieval`
* **Lint:** `uv run ruff check .`

## Environment
Document variable names (never values) in `.env.example` and `README.md`, and configure them locally in `.env`:

* `LLM_MODEL`, `LLM_API_BASE`, `OPENAI_API_KEY` (gateway), `EMBED_MODEL`, `EMBED_DIMENSIONS`, optional `GUARD_MODEL`
* `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGSMITH_ENDPOINT`
* `ENTSOE_API_TOKEN`
* `TAVILY_API_KEY`
* Limits such as `ENTSOE_CACHE_TTL_S`, `MAX_TOOL_CHARS` and `TOP_K` are constants in `config.py`, not environment variables.

## Conventions
* **Citations:** Format grounded document citations as `[doc_source, p.N]`.
* **Tool output caps:** Cap tool outputs at `MAX_TOOL_CHARS` (and wrap untrusted web search output in data delimiters such as `<web_results>...</web_results>`).
* **Secrets & logging:** Never print, log, or include API tokens, credentials, or authenticated request URLs in errors, summaries, or responses.
* **Adding tools:** Add new tools in `remit_agent/tools.py` with structured arguments and a careful docstring explaining scope, formats, latency/caching behavior, and boundaries.
* **Configuration:** Keep settings only in `config.py` (do not scatter `os.getenv` calls or hardcoded thresholds across modules).

## Gotchas
* **Offline index:** The retrieval index is built offline by `scripts/build_index.py` and committed to the repo; re-run it whenever chunking or the embedding model changes.
* **Stateless server:** The server is stateless—never store per-user session state or user data in a global variable.
* **ENTSO-E latency & cache scope:** ENTSO-E calls can be slow (4 to 60 s observed), and the in-memory cache is per process (not shared across workers).
* **Gateway:** keys expire about daily (401 `Expired Key`). The guard fails closed, so an expired key makes every question return a refusal.
* **Temperature:** the gateway requires `TEMPERATURE=1`.
* **Client-side memory:** Conversation memory lives in the browser, not on the server.

## Do Not
* Commit `.env` or any secrets/tokens.
* Add execution, order-submission, bidding, or nomination-sending tools (the agent is read-only by design).
* Invent prices, flows, outage notices, citations, or compliance facts when data is missing or
