"""Lightweight preference extraction from actual MCP `get_order_history` results.

No vector database is used — preferences are computed deterministically from
the user's real past orders returned by the remote MCP server.
"""

from collections import Counter
from typing import Any


def extract_preferences_from_orders(orders: list[dict[str, Any]]) -> dict[str, Any]:
    if not orders:
        return {
            "order_count": 0,
            "favourite_restaurants": [],
            "frequent_dishes": [],
            "typical_spend_range": None,
            "average_order_total": None,
        }

    restaurant_counts: Counter[str] = Counter()
    dish_counts: Counter[str] = Counter()
    totals: list[int] = []

    for order in orders:
        rest_name = order.get("restaurant_name") or order.get("restaurant_id")
        if rest_name:
            restaurant_counts[str(rest_name)] += 1

        total = order.get("total_amount")
        if isinstance(total, (int, float)) and total > 0:
            totals.append(int(total))

        for item in order.get("items") or []:
            dish_name = item.get("dish_name_snapshot") or item.get("dish_name")
            qty = item.get("quantity", 1)
            if dish_name:
                dish_counts[str(dish_name)] += int(qty) if isinstance(qty, int) and qty > 0 else 1

    spend_range = (
        {"min": min(totals), "max": max(totals)} if totals else None
    )
    avg_total = round(sum(totals) / len(totals), 2) if totals else None

    return {
        "order_count": len(orders),
        "favourite_restaurants": [
            {"name": name, "orders": count} for name, count in restaurant_counts.most_common(3)
        ],
        "frequent_dishes": [
            {"name": name, "count": count} for name, count in dish_counts.most_common(5)
        ],
        "typical_spend_range": spend_range,
        "average_order_total": avg_total,
    }


def format_preference_context(prefs: dict[str, Any]) -> str:
    """Format extracted preferences as a compact factual addendum for the agent."""
    if not prefs or prefs.get("order_count", 0) == 0:
        return ""

    parts: list[str] = [
        f"\n\n## User Past Order Summary (from {prefs['order_count']} real order(s))"
    ]
    if prefs.get("favourite_restaurants"):
        rests = ", ".join(f"{r['name']} ({r['orders']}x)" for r in prefs["favourite_restaurants"])
        parts.append(f"- Frequently visited restaurants: {rests}")
    if prefs.get("frequent_dishes"):
        dishes = ", ".join(f"{d['name']} ({d['count']}x)" for d in prefs["frequent_dishes"])
        parts.append(f"- Frequently ordered dishes: {dishes}")
    if prefs.get("typical_spend_range"):
        sr = prefs["typical_spend_range"]
        parts.append(f"- Typical order total range: ₹{sr['min']}–₹{sr['max']} (avg ₹{prefs['average_order_total']})")

    parts.append("Use these naturally only when helpful; do not force them into unrelated replies.")
    return "\n".join(parts)
