from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from sqlalchemy.orm import Session

from app.auth import AuthenticatedSession, get_commerce_auth_client, get_current_session
from app.database import Conversation, checkpointer_manager, get_db
from app.schemas.chat import ChatRequest, ChatResumeRequest
from app.services.agent_service import build_genie_agent
from app.services.mcp_service import MCPConnectionError, call_mcp_tool_by_name
from app.services.preference_service import (
    extract_preferences_from_orders,
    format_preference_context,
)
from app.services.prompt import format_user_profile_context
from app.services.streaming_service import format_sse, stream_agent_execution

router = APIRouter(prefix="/api/chat", tags=["Chat & HITL"])


def _verify_thread_owner(db: Session, thread_id: str, user_id: str) -> Conversation:
    conv = db.get(Conversation, thread_id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{thread_id}' not found. Create one via POST /api/conversations.",
        )
    if conv.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this conversation.",
        )
    return conv


async def _load_user_context(user_commerce_token: str) -> str:
    """Build safe system-prompt context from user profile and past order history."""
    parts: list[str] = []
    try:
        profile = await get_commerce_auth_client().get_profile(user_commerce_token)
        profile_ctx = format_user_profile_context(profile)
        if profile_ctx:
            parts.append(profile_ctx)
    except Exception:
        pass

    try:
        res = await call_mcp_tool_by_name(user_commerce_token, "get_order_history", {"limit": 10})
        if res.get("ok") and isinstance(res.get("orders"), list):
            prefs = extract_preferences_from_orders(res["orders"])
            pref_ctx = format_preference_context(prefs)
            if pref_ctx:
                parts.append(pref_ctx)
    except Exception:
        pass

    return "".join(parts)


@router.post("")
async def chat(
    payload: ChatRequest,
    request: Request,
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    conv = _verify_thread_owner(db, payload.thread_id, session.user_id)
    conv.updated_at = datetime.now(timezone.utc)
    if conv.title == "New conversation":
        conv.title = payload.message.strip()[:80]
    db.commit()

    async def event_stream():
        try:
            user_context = await _load_user_context(session.commerce_token)
            agent = await build_genie_agent(
                user_commerce_token=session.commerce_token,
                checkpointer=checkpointer_manager.checkpointer,
                extra_system_context=user_context,
            )
        except MCPConnectionError as exc:
            yield format_sse("error", {"error": str(exc)})
            return
        except RuntimeError as exc:
            yield format_sse("error", {"error": str(exc)})
            return

        async for frame in stream_agent_execution(
            agent=agent,
            input_payload={"messages": [{"role": "user", "content": payload.message}]},
            thread_id=payload.thread_id,
            request=request,
        ):
            yield frame

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/resume")
async def resume_chat(
    payload: ChatResumeRequest,
    request: Request,
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    conv = _verify_thread_owner(db, payload.thread_id, session.user_id)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    if payload.decision == "approve":
        decision_payload = {"decisions": [{"type": "approve"}]}
    else:
        reject_msg = payload.reason or "User rejected placing this order."
        decision_payload = {"decisions": [{"type": "reject", "message": reject_msg}]}

    async def event_stream():
        try:
            user_context = await _load_user_context(session.commerce_token)
            agent = await build_genie_agent(
                user_commerce_token=session.commerce_token,
                checkpointer=checkpointer_manager.checkpointer,
                extra_system_context=user_context,
            )
            state = await agent.aget_state({"configurable": {"thread_id": payload.thread_id}})
            has_interrupt = any(
                getattr(task, "interrupts", ()) for task in (getattr(state, "tasks", ()) or ())
            )
            if not has_interrupt:
                yield format_sse(
                    "error",
                    {"error": "No pending order approval exists for this conversation."},
                )
                return
        except MCPConnectionError as exc:
            yield format_sse("error", {"error": str(exc)})
            return
        except RuntimeError as exc:
            yield format_sse("error", {"error": str(exc)})
            return

        async for frame in stream_agent_execution(
            agent=agent,
            input_payload=Command(resume=decision_payload),
            thread_id=payload.thread_id,
            request=request,
        ):
            yield frame

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
