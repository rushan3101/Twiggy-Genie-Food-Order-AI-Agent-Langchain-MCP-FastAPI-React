from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import checkpointer_manager
from app.routers import auth, chat, conversations, orders

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await checkpointer_manager.start()
    try:
        yield
    finally:
        await checkpointer_manager.stop()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Twiggy Genie AI Agent Backend. Authenticates users through the Commerce API, "
        "connects to the remote FastMCP server via Streamable HTTP using per-user Bearer tokens, "
        "orchestrates a LangChain `create_agent` powered by Gemini 3.5 Flash Lite with "
        "Human-in-the-Loop approval on `place_order`, persists checkpoints in the `agent` schema, "
        "and streams chat & live order tracking over Server-Sent Events (SSE)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(orders.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "model": settings.gemini_model,
        "mcp_server_url": settings.mcp_server_url,
        "checkpoint_schema": settings.db_schema,
        "langsmith_tracing": settings.langsmith_tracing_enabled,
        "langsmith_project": settings.langsmith_project if settings.langsmith_tracing_enabled else None,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
