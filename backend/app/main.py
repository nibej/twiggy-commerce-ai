
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.core.database import engine
from app.core.config import settings

from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.orders import router as orders_router
from app.api.order_simulator import router as simulator_router
from app.api.restaurants import router as restaurants_router

from fastapi.middleware.cors import CORSMiddleware
from app.api.genie import router as genie_router

from app.mcp.server import mcp


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the MCP session manager when FastAPI starts.
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://twiggy-commerce-ai.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    genie_router,
    prefix="/api",
    tags=["Genie AI"],
)


# Existing REST API routes
app.include_router(
    auth_router,
    prefix="/api",
    tags=["Authentication & Profile"],
)

app.include_router(
    cart_router,
    prefix="/api",
    tags=["Shopping Cart"],
)

app.include_router(
    orders_router,
    prefix="/api",
    tags=["Orders"],
)

app.include_router(
    simulator_router,
    prefix="/api",
    tags=["Order Simulator"],
)

app.include_router(
    restaurants_router,
    prefix="/api",
    tags=["Restaurants"],
)


# MCP endpoint using Streamable HTTP
app.mount(
    "/mcp",
    mcp.streamable_http_app(),
)


@app.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }


@app.get("/health/db", tags=["system"])
def database_health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    return {
        "status": "ok",
        "database": "connected",
    }
