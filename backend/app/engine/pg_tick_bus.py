"""
StokVigil AI — Zero-Cost PostgreSQL LISTEN/NOTIFY Multi-Worker Tick Bus ($0.00).
Synchronizes live ticks across Cloud Run / uvicorn replicas using existing PostgreSQL
(asyncpg) LISTEN/NOTIFY on channel 'stokvigil_ticks' with zero Redis cost.
When DATABASE_URL is absent or ENVIRONMENT=='test', operates safely as a local no-op.
"""

import asyncio
import json
import logging
from typing import Any, Callable, Dict, Optional
from uuid import uuid4

from app.config import settings

try:
    import asyncpg
except ImportError:
    asyncpg = None

logger = logging.getLogger("stokvigil.engine.pg_tick_bus")

PG_TICK_CHANNEL = "stokvigil_ticks"


class PostgresTickBus:
    """Zero-cost multi-worker pub/sub using asyncpg LISTEN/NOTIFY."""

    def __init__(self) -> None:
        self.instance_id: str = str(uuid4())[:12]
        self._listen_conn: Optional[Any] = None
        self._running: bool = False
        self._on_remote_tick: Optional[Callable[[str, Dict[str, Any]], None]] = None

    @property
    def is_listening(self) -> bool:
        return self._running and self._listen_conn is not None

    def handle_notification_payload(self, payload_text: str) -> bool:
        """
        Parses a JSON NOTIFY payload, drops echo notifications originated by this
        process, and dispatches remote ticks to the registered local callback.
        """
        try:
            data = json.loads(payload_text)
            if not isinstance(data, dict):
                return False
            if data.get("src") == self.instance_id:
                return False
            sym = str(data.get("symbol") or "").strip().upper()
            tick = data.get("tick")
            if not sym or not isinstance(tick, dict):
                return False
            if self._on_remote_tick:
                self._on_remote_tick(sym, tick)
            return True
        except Exception as e:
            logger.debug(f"PG tick notification parse note: {e}")
            return False

    async def publish_tick(self, symbol: str, tick_data: Dict[str, Any]) -> bool:
        """Publishes a lightweight tick envelope to PostgreSQL NOTIFY."""
        if settings.ENVIRONMENT == "test" or not settings.DATABASE_URL:
            return False
        try:
            from app.db_pool import get_db_pool

            pool = await get_db_pool()
            if not pool:
                return False
            envelope = json.dumps({
                "src": self.instance_id,
                "symbol": symbol,
                "tick": tick_data,
            }, default=str)
            # PostgreSQL NOTIFY max payload is 8000 bytes; drop oversized payloads safely
            if len(envelope) > 7500:
                return False
            async with pool.acquire() as conn:
                await conn.execute("SELECT pg_notify($1, $2)", PG_TICK_CHANNEL, envelope)
            return True
        except Exception as e:
            logger.debug(f"PG tick notify note: {e}")
            return False

    async def start(self, on_remote_tick: Callable[[str, Dict[str, Any]], None]) -> bool:
        """Opens a dedicated non-pooled direct connection for LISTEN when DATABASE_URL is set."""
        self._on_remote_tick = on_remote_tick
        if settings.ENVIRONMENT == "test" or asyncpg is None:
            return False
        raw_url = str(getattr(settings, "DATABASE_URL", "") or "").strip().strip('"').strip("'")
        if not raw_url:
            return False
        if raw_url.startswith("postgres://"):
            raw_url = "postgresql://" + raw_url[len("postgres://"):]
        try:
            self._listen_conn = await asyncpg.connect(raw_url, statement_cache_size=0, timeout=5.0)
            await self._listen_conn.add_listener(
                PG_TICK_CHANNEL,
                lambda _conn, _pid, _ch, payload: self.handle_notification_payload(payload),
            )
            self._running = True
            logger.info("✅ Zero-cost PostgreSQL LISTEN/NOTIFY tick bus active.")
            return True
        except Exception as e:
            logger.debug(f"PG LISTEN/NOTIFY bus unavailable (operating single-node RAM): {e}")
            self._listen_conn = None
            self._running = False
            return False

    async def stop(self) -> None:
        self._running = False
        if self._listen_conn is not None:
            try:
                await self._listen_conn.close()
            except Exception:
                pass
            self._listen_conn = None


pg_tick_bus = PostgresTickBus()
