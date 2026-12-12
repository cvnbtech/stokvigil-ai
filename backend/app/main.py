import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import settings
from app.db_pool import init_db_pool, close_db_pool, get_db_pool
from app.notifications import (
    start_telegram_worker,
    stop_telegram_worker,
    close_telegram_client,
)
from app.engine.ticker_stream import ticker_manager
from app.core.dependencies import get_supabase
from app.core.responses import SafeJSONResponse
from app.routers import (
    orders as orders_router,
    stocks as stocks_router,
    market as market_router,
    auth as auth_router,
    cron as cron_router,
    rules as rules_router,
)

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("APILogger").setLevel(logging.WARNING)
logger = logging.getLogger("stokvigil.main")

# ==========================================
# APPLICATION LIFESPAN CONTEXT MANAGER
# ==========================================

async def _deferred_bootstrap() -> None:
    """Initializes DB pool, tick bus, cache hydration, and OMS index after HTTP port is ready."""
    await init_db_pool()
    try:
        from app.engine.tick_broadcaster import tick_broadcaster
        tick_broadcaster.set_main_loop(asyncio.get_running_loop())
    except Exception:
        pass
    try:
        from app.engine.pg_tick_bus import pg_tick_bus
        from app.engine.tick_broadcaster import tick_broadcaster
        await pg_tick_bus.start(lambda sym, tick: tick_broadcaster.broadcast_tick(sym, tick, emit_pg=False))
    except Exception as pg_err:
        logger.debug(f"Note on PG tick bus startup: {pg_err}")
    try:
        from app.market_cache import market_cache
        await asyncio.wait_for(market_cache.async_hydrate_all_from_db(max_age_seconds=900), timeout=3.0)
    except Exception as hyd_err:
        logger.debug(f"Note on cold-start cache hydration: {hyd_err}")
    try:
        if settings.ENVIRONMENT != "test" and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
            from app.engine.oms_trigger_index import oms_trigger_index
            await asyncio.to_thread(oms_trigger_index.refresh_from_db, get_supabase())
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manages application startup and shutdown lifecycle gracefully.
    Binds the HTTP server immediately for 0.1 vCPU / 512 MB free tiers and
    defers DB pool, cache hydration, and ticker stream warm-up to background tasks.
    """
    start_telegram_worker()
    bootstrap_task = asyncio.create_task(_deferred_bootstrap())
    ticker_task = asyncio.create_task(ticker_manager.start())
    yield
    ticker_manager.stop()
    for bg_task in (ticker_task, bootstrap_task):
        bg_task.cancel()
        try:
            await bg_task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
    try:
        from app.engine.pg_tick_bus import pg_tick_bus
        await pg_tick_bus.stop()
    except Exception:
        pass
    await stop_telegram_worker()
    await close_db_pool()
    await close_telegram_client()
    try:
        from app.brokers.http_pool import close_broker_http_client
        close_broker_http_client()
    except Exception:
        pass
    try:
        from app.routers.stocks import shutdown_quote_executor
        shutdown_quote_executor()
    except Exception as e:
        logger.debug(f"Note on shutting down quote executor: {e}")


# ==========================================
# FASTAPI APPLICATION ORCHESTRATOR
# ==========================================

app = FastAPI(
    title="StokVigil AI Engine API",
    description="Multi-Tenant Market Intelligence & Factual Alert Platform",
    version="1.0.0",
    default_response_class=SafeJSONResponse,
    lifespan=lifespan,
)

# Defensive HTTP Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled server error on %s %s: %s", request.method, request.url.path, exc)
        raise
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# Compression & CORS Setup - Whitelisted Origins
app.add_middleware(GZipMiddleware, minimum_size=1024)
_cors_origins = settings.allowed_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=("*" not in _cors_origins and bool(_cors_origins)),
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Register Modular Routers
app.include_router(auth_router.router)
app.include_router(orders_router.router)
app.include_router(stocks_router.router)
app.include_router(market_router.router)
app.include_router(cron_router.router)
app.include_router(rules_router.router)


# ==========================================
# HEALTH & TELEMETRY ENDPOINTS
# ==========================================

@app.get("/healthz")
def healthz():
    """Zero-dependency instant readiness probe for 0.1 vCPU / 512 MB free-tier containers."""
    return {"status": "ok"}


@app.get("/")
def health_check():
    """Root heartbeat check returning platform operational status."""
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "package_id": settings.PACKAGE_ID,
        "mode": "Pure Intelligence & Factual Alerts (Non-Advisory)",
        "security": "JWT_Shielded_v1",
    }



@app.get("/chart")
def redirect_to_chart(symbol: str = "NIFTY 50", exchange: str = "NSE"):
    """
    Seamless redirect handler for Telegram deep links if called on the backend.
    Redirects directly to the official StokVigil Web Portal chart.
    """
    clean_sym = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
    ex = exchange.strip().upper()
    portal_base = (getattr(settings, "WEB_PORTAL_URL", None) or "").strip().rstrip('/')
    target_url = f"{portal_base}/chart?symbol={clean_sym}&exchange={ex}" if portal_base else f"/chart?symbol={clean_sym}&exchange={ex}"
    return RedirectResponse(url=target_url, status_code=307)


@app.get("/api/health/db")
async def get_db_health():
    """
    Health check verifying the status of the Supabase Connection Pool (PgBouncer Port 6543)
    and underlying database connectivity.
    """
    try:
        pool = await get_db_pool()
        if pool is None:
            return {
                "status": "ready",
                "pooler_active": False,
                "driver": "supabase-rest",
                "message": "Operating via Supabase REST API (DATABASE_URL unconfigured or using fallback).",
            }
        async with pool.acquire() as conn:
            val = await conn.fetchval("SELECT 1")
        return {
            "status": "healthy",
            "pooler_active": True,
            "pooler": "pgbouncer-6543",
            "test_query": val,
            "max_size": pool.get_max_size(),
            "min_size": pool.get_min_size(),
            "idle_size": pool.get_idle_size(),
        }
    except Exception as e:
        logger.warning(f"Database health check query failed: {e}")
        return {
            "status": "degraded",
            "pooler_active": False,
            "error": "Database connectivity degraded." if settings.is_production else str(e),
            "fallback": "supabase-rest",
        }
