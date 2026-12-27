import json
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.services.agent_service import build_genie_agent
from app.services.streaming_service import stream_agent_execution


class ScriptedToolCallingModel(BaseChatModel):
    """Deterministic fake chat model for testing LangChain create_agent + HITL."""

    responses: list[AIMessage]
    call_index: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted-fake"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        msg = self.responses[min(self.call_index, len(self.responses) - 1)]
        self.call_index += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])


def _parse_sse_frames(frames: list[str]) -> list[tuple[str, dict]]:
    parsed = []
    for frame in frames:
        ev = ""
        data = {}
        for line in frame.strip().splitlines():
            if line.startswith("event: "):
                ev = line[7:].strip()
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        if ev:
            parsed.append((ev, data))
    return parsed


@pytest.mark.asyncio
async def test_hitl_approve_executes_place_order():
    placed_calls = []

    @tool
    def search_restaurants(city: str) -> dict:
        """Search restaurants."""
        return {"ok": True, "items": [{"id": "R001", "name": "Chaat Hub 1"}]}

    @tool
    def place_order(confirmation_id: str) -> dict:
        """Place confirmed order."""
        placed_calls.append(confirmation_id)
        return {"ok": True, "id": "ORD_HITL_1", "status": "PLACED"}

    model = ScriptedToolCallingModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc_1", "name": "place_order", "args": {"confirmation_id": "CONF_ABC"}}
                ],
            ),
            AIMessage(content="Your order ORD_HITL_1 has been placed!"),
        ]
    )

    agent = await build_genie_agent(
        tools=[search_restaurants, place_order],
        checkpointer=MemorySaver(),
        model=model,
    )

    # First turn must pause on place_order and emit approval_required
    frames_1 = [
        f
        async for f in stream_agent_execution(
            agent=agent,
            input_payload={"messages": [{"role": "user", "content": "Place the order"}]},
            thread_id="THR_HITL_APPROVE",
        )
    ]
    events_1 = _parse_sse_frames(frames_1)
    assert any(ev == "approval_required" and data["tool"] == "place_order" for ev, data in events_1)
    assert placed_calls == []  # MUST NOT execute before approval!

    # Resume with approve -> executes place_order
    frames_2 = [
        f
        async for f in stream_agent_execution(
            agent=agent,
            input_payload=Command(resume={"decisions": [{"type": "approve"}]}),
            thread_id="THR_HITL_APPROVE",
        )
    ]
    events_2 = _parse_sse_frames(frames_2)
    assert placed_calls == ["CONF_ABC"]
    assert any(ev == "tool_result" and data["tool"] == "place_order" for ev, data in events_2)
    assert any(ev == "final" for ev, _ in events_2)


@pytest.mark.asyncio
async def test_hitl_reject_blocks_place_order():
    placed_calls = []

    @tool
    def place_order(confirmation_id: str) -> dict:
        """Place confirmed order."""
        placed_calls.append(confirmation_id)
        return {"ok": True, "id": "ORD_SHOULD_NOT_EXIST", "status": "PLACED"}

    model = ScriptedToolCallingModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc_2", "name": "place_order", "args": {"confirmation_id": "CONF_REJ"}}
                ],
            ),
            AIMessage(content="Okay, I cancelled placing the order."),
        ]
    )

    agent = await build_genie_agent(
        tools=[place_order],
        checkpointer=MemorySaver(),
        model=model,
    )

    frames_1 = [
        f
        async for f in stream_agent_execution(
            agent=agent,
            input_payload={"messages": [{"role": "user", "content": "Place it"}]},
            thread_id="THR_HITL_REJECT",
        )
    ]
    events_1 = _parse_sse_frames(frames_1)
    assert any(ev == "approval_required" for ev, _ in events_1)
    assert placed_calls == []

    frames_2 = [
        f
        async for f in stream_agent_execution(
            agent=agent,
            input_payload=Command(
                resume={"decisions": [{"type": "reject", "message": "User changed their mind."}]}
            ),
            thread_id="THR_HITL_REJECT",
        )
    ]
    events_2 = _parse_sse_frames(frames_2)
    assert placed_calls == []  # MUST remain unexecuted!
    assert any(ev == "final" for ev, _ in events_2)
