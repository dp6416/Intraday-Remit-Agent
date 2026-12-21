"""FastAPI app with /health, /chat and the static frontend, run as a Vercel function."""

import sys
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from remit_agent import config
from remit_agent.agent import build_agent
from remit_agent.retrievers import get_vector_store
from remit_agent.schemas import ChatRequest, ChatResponse
from remit_agent.tools import search_regulations_and_reports

TOOLS = [search_regulations_and_reports]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the index and build the agent once, before the first request.

    If something fails, the server still starts, so /health can say why (agent_ready: false).
    """
    app.state.agent = None
    app.state.startup_error = None
    try:
        get_vector_store()
        app.state.agent = build_agent(tools=TOOLS)
    except Exception as exc:  # noqa: BLE001 - start anyway so /health can report the reason
        app.state.startup_error = f"{type(exc).__name__}: {exc}"
        print(f"[remit_agent] not ready: {app.state.startup_error}", file=sys.stderr)
    yield   # always yield, otherwise the server never starts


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
    return {"status": "ok", "agent_ready": app.state.agent is not None, "startup_error": app.state.startup_error}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Answer one question. The browser sends its recent history; the server keeps nothing."""
    if app.state.agent is None:
        raise HTTPException(status_code=503, detail="The agent is not ready. Check /health.")
    messages = [m.model_dump() for m in request.history] + [{"role": "user", "content": request.message}]
    started = time.perf_counter()
    try:
        result = app.state.agent.invoke({"messages": messages})
    except Exception as exc:
        # Log the detail on the server; never send internals (URLs, keys) back to the client.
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
