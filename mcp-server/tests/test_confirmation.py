from tests.conftest import get_eval_token, mcp_rpc, parse_tool_result


def test_full_order_preview_place_track_cancel_flow(mcp_client):
    token = get_eval_token(diet="veg", allergens=[], city="Bengaluru", budget=500)

    # Add D0001
    added = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
        )
    )
    assert added["ok"] is True

    # Preview order -> generates confirmation ID
    preview = parse_tool_result(
        mcp_rpc(mcp_client, token, "tools/call", params={"name": "preview_order", "arguments": {}})
    )
    assert preview["ok"] is True
    assert preview["confirmation_id"].startswith("CONF_")
    assert preview["total"] == 343

    # Fake confirmation ID rejected
    bad_place = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={"name": "place_order", "arguments": {"confirmation_id": "CONF_INVALID"}},
        )
    )
    assert bad_place["ok"] is False
    assert bad_place["status_code"] == 404

    # Empty confirmation ID rejected before calling Commerce API
    empty_place = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={"name": "place_order", "arguments": {"confirmation_id": "   "}},
        )
    )
    assert empty_place["ok"] is False

    # Valid confirmation places order
    placed = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={
                "name": "place_order",
                "arguments": {"confirmation_id": preview["confirmation_id"]},
            },
        )
    )
    assert placed["ok"] is True
    assert placed["status"] == "PLACED"
    order_id = placed["id"]

    # Track order returns actual status
    tracked = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={"name": "track_order", "arguments": {"order_id": order_id}},
        )
    )
    assert tracked["ok"] is True
    assert tracked["status"] == "PLACED"
    assert tracked["can_cancel"] is True

    # Cancel eligible order succeeds
    cancelled = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={"name": "cancel_order", "arguments": {"order_id": order_id}},
        )
    )
    assert cancelled["ok"] is True
    assert cancelled["status"] == "CANCELLED"

    # Second cancel rejected
    second_cancel = parse_tool_result(
        mcp_rpc(
            mcp_client,
            token,
            "tools/call",
            params={"name": "cancel_order", "arguments": {"order_id": order_id}},
        )
    )
    assert second_cancel["ok"] is False
    assert second_cancel["status_code"] == 409
