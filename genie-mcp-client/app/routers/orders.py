from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.auth import AuthenticatedSession, get_current_session
from app.services.mcp_service import MCPConnectionError, call_mcp_tool_by_name
from app.services.streaming_service import stream_order_tracking

router = APIRouter(prefix="/api", tags=["Orders & Cart"])


@router.get("/orders")
async def list_orders(
    limit: int = Query(default=25, ge=1, le=50),
    session: AuthenticatedSession = Depends(get_current_session),
):
    """Fetch authenticated user's order history via the remote `get_order_history` MCP tool."""
    try:
        result = await call_mcp_tool_by_name(
            session.commerce_token,
            "get_order_history",
            {"limit": limit},
        )
    except MCPConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    if result.get("ok") is False:
        raise HTTPException(
            status_code=int(result.get("status_code") or status.HTTP_502_BAD_GATEWAY),
            detail=str(result.get("error") or "Failed to load orders."),
        )
    return result.get("orders", [])


@router.get("/cart")
async def get_cart(session: AuthenticatedSession = Depends(get_current_session)):
    """Fetch authenticated user's current cart via the remote `view_cart` MCP tool."""
    try:
        result = await call_mcp_tool_by_name(session.commerce_token, "view_cart", {})
    except MCPConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    if result.get("ok") is False:
        raise HTTPException(
            status_code=int(result.get("status_code") or status.HTTP_502_BAD_GATEWAY),
            detail=str(result.get("error") or "Failed to load cart."),
        )
    return result


@router.get("/orders/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    session: AuthenticatedSession = Depends(get_current_session),
):
    """Stream live order status updates via SSE using the remote `track_order` MCP tool."""
    return StreamingResponse(
        stream_order_tracking(
            user_commerce_token=session.commerce_token,
            order_id=order_id.strip(),
            request=request,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
