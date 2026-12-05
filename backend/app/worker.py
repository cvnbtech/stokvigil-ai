"""
StokVigil Standalone Market-Hours Tick Worker (Phase 5).
Provides continuous WebSocket tick ingestion and sub-millisecond RAM caching during Indian trading hours.
Flushes shared state to the Supabase UNLOGGED table (public.market_memory_cache) every 2 seconds.
Runs strictly between 09:14 AM IST and 03:31 PM IST on NSE/BSE trading days to conserve 75% of compute hours,
operating 100% within Google Cloud Run and Supabase free-tier limits.
"""

import asyncio
import logging
import os
import signal
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional

# Ensure project root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.config import settings
from app.db_pool import get_db_pool, close_db_pool
from app.market_cache import market_cache
from app.engine.ticker_stream import ticker_manager
from app.core.dependencies import get_market_session_status

logger = logging.getLogger("stokvigil.worker")
IST = ZoneInfo("Asia/Kolkata")


def is_market_hours_ist(now: Optional[datetime] = None) -> bool:
    """
    Checks if current time in IST is within active market monitoring hours:
    Monday through Friday, 09:14 AM IST to 03:31 PM IST.
    """
    now_ist = now or datetime.now(IST)
    if now_ist.weekday() >= 5:  # Saturday = 5, Sunday = 6
        return False
    current_time_minutes = now_ist.hour * 60 + now_ist.minute
    start_minutes = 9 * 60 + 14   # 09:14 AM IST (pre-market buffer)
    end_minutes = 15 * 60 + 31   # 03:31 PM IST (post-market settlement buffer)
    return start_minutes <= current_time_minutes <= end_minutes


class MarketTickWorker:
    """
    Standalone Market-Hours Tick Worker Orchestrator.
    Manages cold-start hydration, WebSocket lifecycle, periodic database flush, and graceful termination.
    """
    def __init__(
        self,
        flush_interval_seconds: float = 2.0,
        warm_interval_seconds: float = 20.0,
        enforce_market_hours: bool = True,
    ):
        self.flush_interval = flush_interval_seconds
        self.warm_interval = warm_interval_seconds
        self.enforce_market_hours = enforce_market_hours
        self._running = False
        self._shutdown_event = asyncio.Event()

    async def _warm_active_quotes(self) -> int:
        """
        Refreshes active watchlist/Demat symbols in background so live user quote/portfolio
        endpoints read directly from Tier-1 RAM / Tier-2 UNLOGGED cache without Yahoo round-trips.
        Skips symbols that received a real-time broker WebSocket tick within warm_interval.
        """
        try:
            symbols: set[str] = set(ticker_manager._symbol_to_users_map.keys())
            try:
                from app.db_pool import fetch_all
                rows = await fetch_all("SELECT DISTINCT UPPER(TRIM(symbol)) AS symbol FROM user_watchlists WHERE symbol IS NOT NULL")
                if rows:
                    for r in rows:
                        raw_s = str(r.get("symbol") or "").replace(".NS", "").replace(".BO", "").strip().upper()
                        if raw_s:
                            symbols.add(raw_s)
            except Exception:
                pass

            if not symbols:
                return 0

            now = time.time()
            stale_symbols = []
            for sym in symbols:
                pack = market_cache.get_stock(sym, max_age_seconds=int(max(60.0, self.warm_interval * 3)))
                last_tick = float(pack.get("last_tick_time", 0.0) or 0.0) if isinstance(pack, dict) else 0.0
                if not pack or (now - last_tick) >= self.warm_interval:
                    stale_symbols.append(sym)

            if not stale_symbols:
                return 0

            from app.routers.stocks import _fetch_single_stock_quote
            from app.engine.tick_broadcaster import tick_broadcaster

            def _fetch_batch(batch_syms: list[str]) -> list[dict]:
                out = []
                for s in batch_syms:
                    try:
                        q = _fetch_single_stock_quote(s)
                        if q and q.get("price"):
                            out.append(q)
                    except Exception:
                        continue
                return out

            quotes = await asyncio.to_thread(_fetch_batch, stale_symbols[:100])
            updated = 0
            for q in quotes:
                clean_s = str(q.get("clean_symbol") or q.get("symbol") or "").strip().upper()
                price = float(q.get("price") or 0.0)
                if clean_s and price > 0:
                    market_cache.update_live_tick(
                        symbol=clean_s,
                        ltp=price,
                        high=q.get("day_high"),
                        low=q.get("day_low"),
                    )
                    tick_broadcaster.broadcast_tick(clean_s, {
                        "price": price,
                        "change_pct": q.get("change_pct"),
                        "is_positive": q.get("is_positive"),
                        "day_high": q.get("day_high"),
                        "day_low": q.get("day_low"),
                    })
                    updated += 1
            return updated
        except Exception as warm_err:
            logger.debug(f"Background quote warming note: {warm_err}")
            return 0

    async def initialize(self) -> bool:
        """Initializes database pool and hydrates in-memory cache from Supabase unlogged table."""
        logger.info("Initializing StokVigil Standalone Market Tick Worker...")

        # Initialize DB Pool
        try:
            pool = await get_db_pool()
            if pool:
                logger.info("Database pool established successfully.")
        except Exception as db_err:
            logger.warning(f"Note on initial db pool connection: {db_err}")

        # Hydrate RAM cache from unlogged table
        try:
            hydrated = await market_cache.async_hydrate_all_from_db(max_age_seconds=600)
            logger.info(f"Cold-start hydration completed: {hydrated} stocks restored into RAM.")
        except Exception as hyd_err:
            logger.warning(f"Cold-start hydration note: {hyd_err}")

        return True

    async def run(self, force: bool = False):
        """Main execution loop for market hours tick surveillance."""
        self._running = True
        logger.info("🚀 StokVigil Market Tick Worker loop starting.")

        now_ist = datetime.now(IST)
        if self.enforce_market_hours and not force and not is_market_hours_ist(now_ist):
            logger.info(
                f"⏰ Current IST time ({now_ist.strftime('%H:%M:%S')}) is outside market hours (09:14 - 15:31 IST). "
                "Tick worker entering standby to preserve free-tier compute."
            )
            return

        # Start broker WebSocket stream
        try:
            connected = await ticker_manager.start()
            if connected:
                logger.info("Live WebSocket stream connected and listening for market ticks.")
            else:
                logger.info("Live WebSocket stream in standby mode (monitoring with internal cache).")
        except Exception as stream_err:
            logger.error(f"Error starting ticker stream: {stream_err}")

        last_flush_time = time.time()
        last_warm_time = time.time()
        last_log_time = time.time()
        last_reconcile_time = time.time()
        last_scrip_master_sync = 0.0

        while self._running and not self._shutdown_event.is_set():
            try:
                await asyncio.sleep(self.flush_interval)

                # Periodic database flush to sync multi-container state
                now = time.time()
                if (now - last_scrip_master_sync) >= 43200.0:
                    try:
                        from app.config import settings as _cfg
                        if _cfg.ENVIRONMENT != "test":
                            from app.engine.security_master import init_broker_scrip_masters
                            await asyncio.to_thread(init_broker_scrip_masters, True)
                    except Exception as sm_err:
                        logger.debug(f"Daily scrip master refresh note: {sm_err}")
                    last_scrip_master_sync = now
                if (now - last_flush_time) >= self.flush_interval:
                    flushed = await market_cache.async_flush_ram_to_db()
                    if flushed > 0:
                        logger.debug(f"Flushed {flushed} updated ticks to Supabase unlogged table.")
                    last_flush_time = now

                # Periodic background quote warming & standby promotion
                if (now - last_warm_time) >= self.warm_interval:
                    if not getattr(ticker_manager, "_is_stream_connected", False):
                        try:
                            await ticker_manager.ensure_connected()
                        except Exception:
                            pass
                    await self._warm_active_quotes()
                    last_warm_time = now

                # Telemetry heartbeat + 60s order-book reconciliation fallback
                if (now - last_log_time) >= 60.0:
                    stats = ticker_manager.get_stats()
                    cached_count = len(market_cache.get_all_cached_symbols())
                    logger.info(
                        f"📊 [Worker Telemetry] Tracked Symbols: {cached_count} | "
                        f"Subscribed: {stats['subscribed_symbols_count']} | "
                        f"Ticks Ingested: {stats['ticks_processed']}"
                    )
                    last_log_time = now

                if (now - last_reconcile_time) >= 60.0:
                    try:
                        from app.config import settings as _cfg
                        if _cfg.ENVIRONMENT != "test" and _cfg.SUPABASE_URL and _cfg.SUPABASE_SERVICE_ROLE_KEY:
                            from app.core.dependencies import get_supabase
                            from app.routers.orders import reconcile_open_orders_for_worker
                            from app.engine.oms_trigger_index import oms_trigger_index
                            db_cli = get_supabase()
                            await asyncio.to_thread(reconcile_open_orders_for_worker, db_cli)
                            await asyncio.to_thread(oms_trigger_index.refresh_from_db, db_cli)
                    except Exception as rec_err:
                        logger.debug(f"Worker order-book reconcile note: {rec_err}")
                    last_reconcile_time = now

                # Check if market hours have concluded
                if self.enforce_market_hours and not force and not is_market_hours_ist():
                    logger.info("🏁 Market trading session concluded (15:31 IST). Commencing orderly shutdown.")
                    break

            except asyncio.CancelledError:
                break
            except Exception as loop_err:
                logger.error(f"Error in tick worker loop: {loop_err}")

        await self.shutdown()

    async def shutdown(self):
        """Flushes remaining RAM state and terminates background tasks cleanly."""
        if not self._running:
            return
        logger.info("Initiating graceful shutdown of Market Tick Worker...")
        self._running = False
        self._shutdown_event.set()

        # Stop WebSocket Stream
        try:
            ticker_manager.stop()
            logger.info("WebSocket ticker stream disconnected.")
        except Exception as e:
            logger.debug(f"Note on ticker_manager stop: {e}")

        # Final RAM flush to unlogged table
        try:
            flushed = await market_cache.async_flush_ram_to_db()
            logger.info(f"Final flush completed: {flushed} symbols persisted to Supabase.")
        except Exception as flush_err:
            logger.debug(f"Final flush note: {flush_err}")

        # Close database pool
        try:
            await close_db_pool()
            logger.info("Database pool closed cleanly.")
        except Exception as db_err:
            logger.debug(f"Note on db pool close: {db_err}")

        logger.info("✅ StokVigil Market Tick Worker stopped cleanly.")


async def main():
    """CLI entrypoint."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    force_run = "--force" in sys.argv
    worker = MarketTickWorker(enforce_market_hours=not force_run)

    # Register OS signal handlers for graceful container termination (Cloud Run SIGTERM)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.create_task(worker.shutdown()))
        except NotImplementedError:
            # Signal handling on Windows
            pass

    await worker.initialize()
    await worker.run(force=force_run)


if __name__ == "__main__":
    asyncio.run(main())
