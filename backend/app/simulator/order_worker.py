"""DB-backed background simulator that advances order statuses over time.

State machine:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED

Because `next_status_at` is persisted in the database on every Order row,
in-flight orders resume progressing automatically after server restarts.
"""

import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models.order import (
    ACTIVE_SIMULATOR_STATUSES,
    NEXT_STATUS_MAP,
    Order,
    OrderStatus,
)

logger = logging.getLogger(__name__)


def advance_due_orders(db: Session, now: datetime | None = None) -> int:
    """Advance all orders whose `next_status_at` has passed. Returns count updated."""
    settings = get_settings()
    current_time = now or datetime.now(timezone.utc)

    stmt = select(Order).where(
        Order.status.in_(ACTIVE_SIMULATOR_STATUSES),
        Order.next_status_at.is_not(None),
        Order.next_status_at <= current_time,
    )
    due_orders = db.scalars(stmt).all()
    if not due_orders:
        return 0

    updated = 0
    for order in due_orders:
        next_status = NEXT_STATUS_MAP.get(order.status)
        if not next_status:
            order.next_status_at = None
            continue
        order.status = next_status
        order.updated_at = current_time
        if next_status == OrderStatus.DELIVERED.value:
            order.next_status_at = None
        else:
            order.next_status_at = current_time + timedelta(
                seconds=settings.order_status_step_seconds
            )
        updated += 1

    if updated:
        db.commit()
        logger.debug("Order simulator advanced %d order(s).", updated)
    return updated


class OrderSimulatorWorker:
    """Lightweight daemon thread polling the DB for due order transitions."""

    def __init__(self, poll_interval_seconds: float = 2.0) -> None:
        self._poll_interval = max(0.5, poll_interval_seconds)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="twiggy-order-simulator",
            daemon=True,
        )
        self._thread.start()
        logger.info("Order simulator worker started (poll interval: %.1fs).", self._poll_interval)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        logger.info("Order simulator worker stopped.")

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                with SessionLocal() as db:
                    advance_due_orders(db)
            except Exception:
                logger.exception("Error in order simulator tick.")
            self._stop_event.wait(self._poll_interval)
