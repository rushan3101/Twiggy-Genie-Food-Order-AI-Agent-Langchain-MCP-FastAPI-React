import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedSession, get_current_session
from app.database import Conversation, checkpointer_manager, get_db
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    MessageOut,
)

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


def _extract_message_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def _require_owned_conversation(db: Session, thread_id: str, user_id: str) -> Conversation:
    conv = db.get(Conversation, thread_id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{thread_id}' not found.",
        )
    if conv.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this conversation.",
        )
    return conv


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate | None = None,
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    title = (payload.title if payload and payload.title else "New conversation").strip()
    conv = Conversation(
        thread_id=f"THR_{uuid.uuid4().hex[:16].upper()}",
        user_id=session.user_id,
        title=title or "New conversation",
        created_at=now,
        updated_at=now,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == session.user_id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    return list(rows)


@router.get("/{thread_id}", response_model=ConversationDetailOut)
async def get_conversation_detail(
    thread_id: str,
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    conv = _require_owned_conversation(db, thread_id, session.user_id)
    messages: list[MessageOut] = []
    pending_approval = None

    cp = checkpointer_manager.checkpointer
    if cp is not None:
        tuple_data = await cp.aget_tuple({"configurable": {"thread_id": thread_id}})
        if tuple_data is not None:
            channel_values = tuple_data.checkpoint.get("channel_values", {}) or {}
            for msg in channel_values.get("messages", []) or []:
                msg_type = getattr(msg, "type", "")
                if msg_type in {"human", "ai"}:
                    text = _extract_message_text(getattr(msg, "content", "")).strip()
                    if text:
                        messages.append(
                            MessageOut(
                                role="user" if msg_type == "human" else "assistant",
                                content=text,
                            )
                        )
            # Surface any pending HITL interrupt stored in checkpoint writes
            for _task_id, channel, value in getattr(tuple_data, "pending_writes", None) or []:
                if channel == "__interrupt__" and value:
                    intr = value[0] if isinstance(value, (list, tuple)) else value
                    pending_approval = getattr(intr, "value", intr)

    return ConversationDetailOut(
        thread_id=conv.thread_id,
        user_id=conv.user_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=messages,
        pending_approval=pending_approval if isinstance(pending_approval, dict) else None,
    )


@router.delete("/{thread_id}")
async def delete_conversation(
    thread_id: str,
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    conv = _require_owned_conversation(db, thread_id, session.user_id)
    db.delete(conv)
    db.commit()

    cp = checkpointer_manager.checkpointer
    if cp is not None and hasattr(cp, "adelete_thread"):
        try:
            await cp.adelete_thread(thread_id)
        except Exception:
            pass

    return {"message": f"Conversation '{thread_id}' deleted.", "thread_id": thread_id}
