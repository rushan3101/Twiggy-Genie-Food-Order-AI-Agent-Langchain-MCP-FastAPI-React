"""LangChain `create_agent` builder with Gemini 3.5 Flash Lite and HITL middleware."""

from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.tools import BaseTool
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import get_settings
from app.services.mcp_service import load_user_mcp_tools
from app.services.prompt import SYSTEM_PROMPT

# Only `place_order` pauses for explicit Human-in-the-Loop approval.
# Read-only and cart-building tools run without unnecessary interruptions.
HITL_PROTECTED_TOOLS: dict[str, dict[str, list[str]]] = {
    "place_order": {"allowed_decisions": ["approve", "reject"]},
}


def build_gemini_model() -> ChatGoogleGenerativeAI:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Set it in genie-mcp-client/.env."
        )
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0.2,
        streaming=True,
    )


async def build_genie_agent(
    *,
    user_commerce_token: str | None = None,
    tools: list[BaseTool] | None = None,
    checkpointer: Any = None,
    model: Any = None,
    extra_system_context: str = "",
):
    """Build a single-agent Twiggy Genie graph bound to the user's remote MCP tools."""
    resolved_tools = tools if tools is not None else await load_user_mcp_tools(user_commerce_token or "")
    resolved_model = model if model is not None else build_gemini_model()
    full_prompt = SYSTEM_PROMPT + extra_system_context

    return create_agent(
        model=resolved_model,
        tools=resolved_tools,
        system_prompt=full_prompt,
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on=HITL_PROTECTED_TOOLS,
                description_prefix="Order placement requires explicit user approval",
            )
        ],
        checkpointer=checkpointer,
        name="twiggy_genie",
    )
