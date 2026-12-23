"""FastAPI app with /health, /chat and the static frontend, run as a Vercel function."""

import sys
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from remit_agent import config
from remit_agent.models import embedding_model
from remit_agent.pipeline import answer, get_agent
from remit_agent.schemas import ChatRequest, ChatResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Warm up when running locally. A failure here is not fatal: /health reports it and /chat answers 503."""
    try:
        get_agent()
    except Exception as exc:  # noqa: BLE001 - start anyway so /health can report the reason
        print(f"[remit_agent] warm-up failed: {type(exc).__name__}", file=sys.stderr)
    yield


_gateway_cache: tuple[float, bool] = (0.0, True)


def _gateway_reachable() -> bool:
    """Quick check that the model gateway answers at all (any HTTP status counts). The result is cached for 30 s."""
    global _gateway_cache
    checked_at, ok = _gateway_cache
    if checked_at and time.monotonic() - checked_at < 30:
        return ok
    try:
        httpx.get(config.LLM_API_BASE, timeout=config.GATEWAY_CHECK_TIMEOUT_S)
        ok = True
    except Exception:  # noqa: BLE001 - any failure to connect means the gateway is not reachable from here
        ok = False
    _gateway_cache = (time.monotonic(), ok)
    return ok


app = FastAPI(title="Intraday REMIT Agent", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    try:
        get_agent()
    except Exception as exc:  # noqa: BLE001 - report the reason instead of failing
        return {"status": "ok", "agent_ready": False, "startup_error": f"{type(exc).__name__}: {exc}"}
    return {"status": "ok", "agent_ready": True, "startup_error": None}


@app.get("/health/deep")
def health_deep() -> dict:
    """Diagnostic: one tiny embedding call to the gateway. Delete before the final submission."""
    started = time.perf_counter()
    try:
        embedding_model().embed_query("ping")
        return {"gateway": "ok", "elapsed_s": round(time.perf_counter() - started, 2)}
    except Exception as exc:  # noqa: BLE001 - report the type only, never the message (it can contain URLs)
        return {
            "gateway": "error",
            "type": type(exc).__name__,
            "status": getattr(exc, "status_code", None),
            "elapsed_s": round(time.perf_counter() - started, 2),
        }


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Answer one question. The browser sends its recent history and preferences; the server keeps nothing."""
    try:
        get_agent()
    except Exception as exc:
        print(f"[remit_agent] agent not ready: {type(exc).__name__}", file=sys.stderr)
        raise HTTPException(status_code=503, detail="The agent is not ready. Check /health.") from exc
    if not _gateway_reachable():
        raise HTTPException(
            status_code=503,
            detail="The model gateway is not reachable from this deployment. It is only available on the company network, "
                   "so this public page cannot answer questions. Run the app locally or watch the demo video.",
        )
    try:
        result = answer(request.message, [m.model_dump() for m in request.history], request.preferences)
    except Exception as exc:
        # Log only the error type; never send internals (URLs, keys) back to the client.
        print(f"[remit_agent] request failed: {type(exc).__name__} status={getattr(exc, 'status_code', None)}", file=sys.stderr)
        raise HTTPException(status_code=500, detail="The agent could not complete the request.") from exc
    return ChatResponse(
        answer=result.answer,
        refused=result.refused,
        sensitive=result.sensitive,
        sources_used=result.sources_used,
        elapsed_s=result.elapsed_s,
        new_preferences=result.new_preferences,
    )


@app.get("/")
def frontend() -> FileResponse:
    """Serve the single-page frontend."""
    return FileResponse(config.FRONTEND_DIR / "index.html")
