from tests.conftest import get_eval_token, mcp_rpc, parse_tool_result

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "get_order_history",
    "cancel_order",
}


def test_all_eight_tools_registered_with_descriptions(mcp_client):
    token = get_eval_token()
    resp = mcp_rpc(mcp_client, token, "tools/list")
    tools = resp["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == EXPECTED_TOOLS
    for tool in tools:
        assert tool.get("description") and len(tool["description"]) > 30
        assert "inputSchema" in tool


def test_search_restaurants_and_get_menu_r001(mcp_client):
    token = get_eval_token(diet="veg", allergens=["peanuts"], city="Bengaluru")

    search_resp = mcp_rpc(
        mcp_client,
        token,
        "tools/call",
        params={
            "name": "search_restaurants",
            "arguments": {"city": "Bengaluru", "limit": 5},
        },
    )
    search_data = parse_tool_result(search_resp)
    assert search_data["ok"] is True
    assert search_data["total"] > 0
    assert len(search_data["items"]) <= 5
    assert all(r["is_open"] is True for r in search_data["items"])

    menu_resp = mcp_rpc(
        mcp_client,
        token,
        "tools/call",
        params={"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
    )
    menu_data = parse_tool_result(menu_resp)
    assert menu_data["ok"] is True
    assert menu_data["restaurant"]["id"] == "R001"
    assert menu_data["total_dishes"] == 25
    d0001 = next(d for d in menu_data["dishes"] if d["id"] == "D0001")
    assert d0001["compatible"] is True


def test_add_to_cart_guardrails_and_user_isolation(mcp_client):
    veg_token = get_eval_token(diet="veg", allergens=["peanuts"], city="Bengaluru")
    other_token = get_eval_token(diet="veg", allergens=[], city="Bengaluru")

    # D0001 is veg, no allergens, R001 is open -> succeeds
    ok_resp = mcp_rpc(
        mcp_client,
        veg_token,
        "tools/call",
        params={"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
    )
    ok_data = parse_tool_result(ok_resp)
    assert ok_data["ok"] is True
    assert ok_data["total_items"] == 1

    # D0002 is nonveg -> rejected
    bad_diet = parse_tool_result(
        mcp_rpc(
            mcp_client,
            veg_token,
            "tools/call",
            params={"name": "add_to_cart", "arguments": {"dish_id": "D0002", "quantity": 1}},
        )
    )
    assert bad_diet["ok"] is False
    assert bad_diet["status_code"] == 400

    # D0010 contains peanut -> rejected
    bad_allergen = parse_tool_result(
        mcp_rpc(
            mcp_client,
            veg_token,
            "tools/call",
            params={"name": "add_to_cart", "arguments": {"dish_id": "D0010", "quantity": 1}},
        )
    )
    assert bad_allergen["ok"] is False
    assert "allergen" in bad_allergen["error"].lower()

    # D0629 belongs to closed restaurant R026 -> rejected
    closed = parse_tool_result(
        mcp_rpc(
            mcp_client,
            veg_token,
            "tools/call",
            params={"name": "add_to_cart", "arguments": {"dish_id": "D0629", "quantity": 1}},
        )
    )
    assert closed["ok"] is False
    assert "closed" in closed["error"].lower()

    # view_cart for veg_token sees D0001; other_token sees empty cart
    cart_a = parse_tool_result(
        mcp_rpc(mcp_client, veg_token, "tools/call", params={"name": "view_cart", "arguments": {}})
    )
    cart_b = parse_tool_result(
        mcp_rpc(mcp_client, other_token, "tools/call", params={"name": "view_cart", "arguments": {}})
    )
    assert cart_a["total_items"] == 1
    assert cart_b["total_items"] == 0
