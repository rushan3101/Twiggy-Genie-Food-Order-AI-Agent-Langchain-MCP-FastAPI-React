"""Server-Sent Events (SSE) formatting and streaming helpers for chat, HITL resume, and live order tracking."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Request
from langgraph.types import Command

from app.config import get_settings
from app.services.mcp_service import (
    MCPConnectionError,
    call_mcp_tool_by_name,
    parse_mcp_tool_output,
)

TERMINAL_ORDER_STATUSES = {"DELIVERED", "CANCELLED"}


def format_sse(event: str, data: dict[str, Any]) -> str:
    """Format a single SSE frame."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            if isinstance(part, str):
                chunks.append(part)
            elif isinstance(part, dict) and part.get("type") == "text":
                chunks.append(str(part.get("text", "")))
        return "".join(chunks)
    return ""


def _sanitize_tool_result(raw: Any) -> dict[str, Any]:
    parsed = parse_mcp_tool_output(raw)
    if isinstance(parsed, dict):
        return {
            k: v
            for k, v in parsed.items()
            if k not in {"token", "access_token", "authorization"}
        }
    return {"summary": str(raw)[:500]}


def _serialize_interrupt(interrupt_obj: Any) -> dict[str, Any]:
    value = getattr(interrupt_obj, "value", interrupt_obj)
    if isinstance(value, dict):
        return value
    return {"details": str(value)}


async def stream_agent_execution(
    *,
    agent: Any,
    input_payload: dict[str, Any] | Command,
    thread_id: str,
    request: Request | None = None,
) -> AsyncIterator[str]:
    """Stream LangGraph agent execution as typed SSE events.

    Events emitted: `message`, `tool_start`, `tool_result`, `approval_required`,
    `final`, and `error`. Never exposes tokens, system prompts, or stack traces.
    """
    config = {"configurable": {"thread_id": thread_id}}
    final_parts: list[str] = []
    emitted_approval = False

    try:
        async for event in agent.astream_events(input_payload, config=config, version="v2"):
            if request is not None and await request.is_disconnected():
                return

            kind = event.get("event")
            name = event.get("name", "")
            data = event.get("data", {})

            if kind == "on_chat_model_stream":
                chunk = data.get("chunk")
                text = _extract_text(getattr(chunk, "content", ""))
                if text:
                    final_parts.append(text)
                    yield format_sse("message", {"content": text})

            elif kind == "on_tool_start":
                tool_input = data.get("input", {})
                safe_args = (
                    {k: v for k, v in tool_input.items() if k.lower() not in {"token", "authorization"}}
                    if isinstance(tool_input, dict)
                    else {}
                )
                yield format_sse("tool_start", {"tool": name, "args": safe_args})

            elif kind == "on_tool_end":
                output = data.get("output")
                content = getattr(output, "content", output)
                safe_output = _sanitize_tool_result(content)
                status_val = "error" if safe_output.get("ok") is False else "success"
                yield format_sse(
                    "tool_result",
                    {"tool": name, "status": status_val, "result": safe_output},
                )

        # Inspect persisted graph state for pending HITL interrupts
        state = await agent.aget_state(config)
        interrupts = []
        for task in getattr(state, "tasks", ()) or ():
            for intr in getattr(task, "interrupts", ()) or ():
                interrupts.append(intr)

        if interrupts:
            emitted_approval = True
            pending_payload = _serialize_interrupt(interrupts[0])
            yield format_sse(
                "approval_required",
                {
                    "thread_id": thread_id,
                    "tool": "place_order",
                    "action_requests": pending_payload.get("action_requests", []),
                    "review_configs": pending_payload.get("review_configs", []),
                    "message": "Explicit approval required before placing this order.",
                },
            )
        else:
            final_text = "".join(final_parts).strip()
            if not final_text:
                # Fallback to last AI message in state if model did not stream chunks
                messages = (getattr(state, "values", {}) or {}).get("messages", [])
                for msg in reversed(messages):
                    if getattr(msg, "type", "") == "ai":
                        final_text = _extract_text(getattr(msg, "content", "")).strip()
                        if final_text:
                            break
            yield format_sse("final", {"content": final_text})

    except Exception as exc:
        err_msg = str(exc) if isinstance(exc, MCPConnectionError) else "An error occurred while processing your request."
        yield format_sse("error", {"error": err_msg})
    finally:
        if emitted_approval:
            # Explicit marker omitted; frontend waits on approval_required
            pass


async def stream_order_tracking(
    *,
    user_commerce_token: str,
    order_id: str,
    request: Request,
    poll_interval_seconds: float | None = None,
) -> AsyncIterator[str]:
    """Poll the remote `track_order` MCP tool and emit SSE events on status changes."""
    interval = poll_interval_seconds or get_settings().order_track_poll_interval_seconds
    last_status: str | None = None

    while True:
        if await request.is_disconnected():
            return

        try:
            result = await call_mcp_tool_by_name(
                user_commerce_token,
                "track_order",
                {"order_id": order_id},
            )
        except MCPConnectionError as exc:
            yield format_sse("error", {"error": str(exc)})
            return

        if result.get("ok") is False:
            yield format_sse(
                "error",
                {
                    "error": result.get("error", "Unable to track order."),
                    "status_code": result.get("status_code"),
                },
            )
            return

        current_status = result.get("status")
        if current_status != last_status:
            last_status = current_status
            yield format_sse(
                "order_status",
                {
                    "order_id": result.get("order_id", order_id),
                    "status": current_status,
                    "estimated_delivery_minutes": result.get("estimated_delivery_minutes"),
                    "updated_at": result.get("updated_at"),
                    "can_cancel": result.get("can_cancel"),
                },
            )

        if current_status in TERMINAL_ORDER_STATUSES:
            return

        await asyncio.sleep(max(0.2, interval))
