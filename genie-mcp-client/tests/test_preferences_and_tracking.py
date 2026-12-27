import json
import uuid

import pytest

from app.services import streaming_service
from app.services.preference_service import (
    extract_preferences_from_orders,
    format_preference_context,
)
from app.services.prompt import format_user_profile_context
from tests.conftest import register_and_get_token


def test_format_user_profile_context_safe_and_includes_city():
    profile = {
        "name": "Rushan",
        "city": "Delhi",
        "address": "Connaught Place",
        "diet": "veg",
        "allergens": ["peanut", "dairy"],
        "default_budget": 500,
        "token": "SHOULD_NEVER_LEAK",
        "email": "private@example.com",
    }
    ctx = format_user_profile_context(profile)
    assert "City: Delhi" in ctx
    assert "near me" in ctx.lower()
    assert "Diet: veg" in ctx
    assert "peanut, dairy" in ctx
    assert "₹500" in ctx
    assert "SHOULD_NEVER_LEAK" not in ctx
    assert "private@example.com" not in ctx
    assert format_user_profile_context(None) == ""


def test_extract_preferences_from_order_history():
    orders = [
        {
            "restaurant_name": "Chaat Hub 1",
            "total_amount": 343,
            "items": [{"dish_name_snapshot": "Mysore Masala Dosa", "quantity": 1}],
        },
        {
            "restaurant_name": "Chaat Hub 1",
            "total_amount": 572,
            "items": [
                {"dish_name_snapshot": "Mysore Masala Dosa", "quantity": 1},
                {"dish_name_snapshot": "Idli Sambar", "quantity": 1},
            ],
        },
    ]
    prefs = extract_preferences_from_orders(orders)
    assert prefs["order_count"] == 2
    assert prefs["favourite_restaurants"][0]["name"] == "Chaat Hub 1"
    assert prefs["favourite_restaurants"][0]["orders"] == 2
    assert prefs["frequent_dishes"][0]["name"] == "Mysore Masala Dosa"
    assert prefs["typical_spend_range"] == {"min": 343, "max": 572}
    ctx = format_preference_context(prefs)
    assert "Chaat Hub 1" in ctx
    assert "Mysore Masala Dosa" in ctx


def test_extract_preferences_empty_orders():
    prefs = extract_preferences_from_orders([])
    assert prefs["order_count"] == 0
    assert format_preference_context(prefs) == ""


@pytest.mark.asyncio
async def test_live_order_tracking_sse_emits_changes_and_stops_at_delivered(monkeypatch):
    statuses = iter(["PLACED", "PLACED", "PREPARING", "DELIVERED"])

    async def fake_call_mcp(_token, tool_name, arguments):
        assert tool_name == "track_order"
        st = next(statuses)
        return {
            "ok": True,
            "order_id": arguments["order_id"],
            "status": st,
            "estimated_delivery_minutes": 20,
            "updated_at": "2026-12-27T15:00:00Z",
            "can_cancel": st == "PLACED",
        }

    monkeypatch.setattr(streaming_service, "call_mcp_tool_by_name", fake_call_mcp)

    class FakeRequest:
        async def is_disconnected(self):
            return False

    events = []
    async for frame in streaming_service.stream_order_tracking(
        user_commerce_token="tok",
        order_id="ORD_TEST123",
        request=FakeRequest(),
        poll_interval_seconds=0.01,
    ):
        for line in frame.strip().splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

    # Duplicate PLACED must be deduplicated; stream must terminate at DELIVERED
    assert [e["status"] for e in events] == ["PLACED", "PREPARING", "DELIVERED"]
