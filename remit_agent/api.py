"""FastAPI app with /health, /chat and the static frontend, run as a Vercel function."""

import sys
import time
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from remit_agent import config
from remit_agent.agent import build_agent
from remit_agent.retrievers import get_vector_store
from remit_agent.schemas import ChatRequest, ChatResponse
from remit_agent.tools import search_regulations_and_reports

TOOLS = [search_regulations_and_reports]


@lru_cache(maxsize=1)
def get_agent():
    """Load the index and build the agent once per process (once per Vercel cold start).

    Built lazily on first use, so it works whether or not the host runs the lifespan event.
    """
    get_vector_store()
    return build_agent(tools=TOOLS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Warm up when running locally. A failure here is not fatal: /health reports it and /chat answers 503."""
    try:
        get_agent()
    except Exception as exc:  # noqa: BLE001 - start anyway so /health can report the reason
        print(f"[remit_agent] warm-up failed: {type(exc).__name__}", file=sys.stderr)
    yield


app = FastAPI(title="Intraday REMIT Agent", version="0.1.0", lifespan=lifespan)


def _extract_answer(result: dict) -> str:
    """The last message is the answer. Some models return a list of content blocks instead of a string."""
    content = result["messages"][-1].content
    if isinstance(content, list):
        return "".join(block.get("text", "") if isinstance(block, dict) else str(block) for block in content)
    return content


def _tools_used(result: dict) -> list[str]:
    """Names of the tools called, in order, without repeats."""
    names = [m.name for m in result["messages"] if getattr(m, "type", "") == "tool"]
    return list(dict.fromkeys(names))


@app.get("/health")
def health() -> dict:
    try:
        get_agent()
    except Exception as exc:  # noqa: BLE001 - report the reason instead of failing
        return {"status": "ok", "agent_ready": False, "startup_error": f"{type(exc).__name__}: {exc}"}
    return {"status": "ok", "agent_ready": True, "startup_error": None}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Answer one question. The browser sends its recent history; the server keeps nothing."""
    try:
        agent = get_agent()
    except Exception as exc:
        print(f"[remit_agent] agent not ready: {type(exc).__name__}", file=sys.stderr)
        raise HTTPException(status_code=503, detail="The agent is not ready. Check /health.") from exc
    messages = [m.model_dump() for m in request.history] + [{"role": "user", "content": request.message}]
    started = time.perf_counter()
    try:
        result = agent.invoke({"messages": messages})
    except Exception as exc:
        # Log only the error type; never send internals (URLs, keys) back to the client.
        print(f"[remit_agent] request failed: {type(exc).__name__}", file=sys.stderr)
        raise HTTPException(status_code=500, detail="The agent could not complete the request.") from exc
    return ChatResponse(
        answer=_extract_answer(result),
        sources_used=_tools_used(result),
        elapsed_s=round(time.perf_counter() - started, 3),
    )


@app.get("/")
def frontend() -> FileResponse:
    """Serve the single-page frontend."""
    return FileResponse(config.FRONTEND_DIR / "index.html")
