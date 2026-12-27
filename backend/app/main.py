from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db
from app.models import (  # noqa: F401 - register all ORM models
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    UserProfile,
)
from app.routers import auth, cart, orders, restaurants
from app.simulator.order_worker import OrderSimulatorWorker

settings = get_settings()
simulator_worker = OrderSimulatorWorker(
    poll_interval_seconds=settings.simulator_poll_interval_seconds
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.enable_order_simulator:
        simulator_worker.start()
    try:
        yield
    finally:
        if settings.enable_order_simulator:
            simulator_worker.stop()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Independent FastAPI Commerce API for Twiggy Genie. "
        "Handles authentication, user dietary profiles, restaurants & menus, "
        "cart management with server-side guardrails, two-step order confirmation, "
        "and order lifecycle tracking."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(restaurants.router)
app.include_router(cart.router)
app.include_router(orders.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": settings.app_name, "version": settings.app_version}
