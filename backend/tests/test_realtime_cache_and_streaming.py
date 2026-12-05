"""
StokVigil AI — Phase A (Lightning Speed & Streaming) Test Suite.
Validates bounded cache eviction, batch Tier-2 hydration, SafeJSONResponse serialization,
TickBroadcaster incremental symbol diffs, WS unsubscribe/ping, LiveTickerStreamManager
standby-to-connected promotion & credential failover, and worker quote warming.
"""

from datetime import datetime, timezone
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.responses import SafeJSONResponse
from app.engine.tick_broadcaster import tick_broadcaster
from app.engine.ticker_stream import ticker_manager
from app.main import app
from app.market_cache import market_cache
from app.worker import MarketTickWorker


@pytest.fixture(autouse=True)
def reset_phase_a_state():
    market_cache.clear()
    tick_broadcaster.clear()
    ticker_manager._is_running = False
    ticker_manager._is_stream_connected = False
    ticker_manager._last_connect_attempt_ts = 0.0
    ticker_manager._subscribed_symbols.clear()
    ticker_manager._symbol_to_users_map.clear()
    ticker_manager._user_holdings_map.clear()
    yield
    market_cache.clear()
    tick_broadcaster.clear()
    ticker_manager._is_running = False
    ticker_manager._is_stream_connected = False
    ticker_manager._last_connect_attempt_ts = 0.0


def test_market_cache_bounded_eviction():
    """MarketCacheManager enforces _max_size (2,000) with LRU/FIFO eviction."""
    orig_max = market_cache._max_size
    try:
        market_cache._max_size = 3
        market_cache.set_stock("SYM1", {"current_price": 100.0})
        market_cache.set_stock("SYM2", {"current_price": 200.0})
        market_cache.set_stock("SYM3", {"current_price": 300.0})
        # Touch SYM1 so SYM2 becomes least-recently used
        assert market_cache.get_stock("SYM1")["current_price"] == 100.0
        # Adding SYM4 should evict SYM2
        market_cache.set_stock("SYM4", {"current_price": 400.0})

        assert len(market_cache._cache) == 3
        assert market_cache.get_stock("SYM2") is None
        assert market_cache.get_stock("SYM1") is not None
        assert market_cache.get_stock("SYM3") is not None
        assert market_cache.get_stock("SYM4") is not None
        assert market_cache.get_stats()["evictions"] >= 1
    finally:
        market_cache._max_size = orig_max


@pytest.mark.asyncio
async def test_market_cache_async_get_multiple_stocks_batch():
    """async_get_multiple_stocks batches Tier-2 lookups into one query for misses."""
    market_cache.set_stock("RELIANCE", {"symbol": "RELIANCE", "current_price": 2500.0})
    now_iso = datetime.now(timezone.utc).isoformat()
    mock_rows = [
        {"key": "TCS", "value": {"symbol": "TCS", "current_price": 3900.0}, "updated_at": now_iso},
        {"key": "INFY", "value": {"symbol": "INFY", "current_price": 1750.0}, "updated_at": now_iso},
    ]

    with patch("app.db_pool.fetch_all", new_callable=AsyncMock, return_value=mock_rows) as mock_fetch:
        res = await market_cache.async_get_multiple_stocks(["RELIANCE", "TCS", "INFY"], max_age_seconds=900)
        assert mock_fetch.call_count == 1
        assert res["RELIANCE"]["current_price"] == 2500.0
        assert res["TCS"]["current_price"] == 3900.0
        assert res["INFY"]["current_price"] == 1750.0
        assert market_cache.get_stock("TCS")["current_price"] == 3900.0


def test_safe_json_response_sanitizes_nan_and_inf():
    """SafeJSONResponse converts NaN/Inf/-Inf to JSON null without crashing."""
    resp = SafeJSONResponse(content={"price": 100.5, "bad": float("nan"), "inf": float("inf")})
    parsed = json.loads(resp.body.decode("utf-8"))
    assert parsed["price"] == 100.5
    assert parsed["bad"] is None
    assert parsed["inf"] is None


def test_websocket_quotes_ping_subscribe_and_unsubscribe():
    """WS /ws/quotes supports ping, subscribe snapshot, and unsubscribe frames."""
    market_cache.set_stock("INFY", {
        "symbol": "INFY",
        "current_price": 1820.0,
        "day_high": 1835.0,
        "day_low": 1800.0,
        "technicals": {"change_pct": 1.1},
    })
    client = TestClient(app)
    with client.websocket_connect("/ws/quotes") as ws:
        ws.send_text(json.dumps({"action": "ping"}))
        pong = json.loads(ws.receive_text())
        assert pong["event"] == "pong"

        ws.send_text(json.dumps({"action": "subscribe", "symbols": ["INFY"]}))
        snap = json.loads(ws.receive_text())
        assert snap["event"] == "tick"
        assert snap["data"]["symbol"] == "INFY"
        assert snap["data"]["price"] == 1820.0

        ws.send_text(json.dumps({"action": "unsubscribe", "symbols": ["INFY"]}))
        ws.send_text(json.dumps({"action": "ping"}))
        pong2 = json.loads(ws.receive_text())
        assert pong2["event"] == "pong"


@pytest.mark.asyncio
async def test_ticker_stream_standby_latch_promotes_and_fails_over():
    """
    LiveTickerStreamManager enters standby when no tokens exist, then promotes to active
    upon ensure_connected() / start() with failover across candidate credential rows.
    """
    with patch("app.db_pool.fetch_all", new_callable=AsyncMock, return_value=[]):
        connected = await ticker_manager.start()
        assert connected is False
        assert ticker_manager._is_running is True
        assert ticker_manager._is_stream_connected is False

    mock_adapter_fail = MagicMock()
    mock_adapter_fail.start_ticker_stream.return_value = False
    mock_adapter_ok = MagicMock()
    mock_adapter_ok.start_ticker_stream.return_value = True

    def mock_get_broker(bid):
        return mock_adapter_fail if bid == "dhan" else mock_adapter_ok

    cred_rows = [
        {"broker_id": "dhan", "encrypted_session_token": "tok1", "encrypted_app_key": ""},
        {"broker_id": "icici", "encrypted_session_token": "tok2", "encrypted_app_key": ""},
    ]

    async def fake_fetch_all(query, *args):
        if "user_watchlists" in query:
            return [{"symbol": "RELIANCE"}]
        if "user_credentials" in query:
            return cred_rows
        return []

    with patch("app.db_pool.fetch_all", side_effect=fake_fetch_all), \
         patch("app.vault.vault.decrypt", side_effect=lambda x: f"dec_{x}"), \
         patch("app.engine.ticker_stream.get_broker", side_effect=mock_get_broker):
        promoted = await ticker_manager.ensure_connected()
        assert promoted is True
        assert ticker_manager._is_stream_connected is True
        assert ticker_manager._active_broker_id == "icici"
        assert "RELIANCE" in ticker_manager._subscribed_symbols


@pytest.mark.asyncio
async def test_worker_warm_active_quotes_skips_fresh_and_warms_stale():
    """MarketTickWorker._warm_active_quotes skips fresh WS ticks and warms stale symbols."""
    # Fresh symbol (recent tick)
    market_cache.update_live_tick("RELIANCE", ltp=2500.0)
    sub_id, q = tick_broadcaster.register({"TCS"})

    worker = MarketTickWorker(flush_interval_seconds=0.1, warm_interval_seconds=20.0, enforce_market_hours=False)

    async def fake_fetch_all(query, *args):
        return [{"symbol": "RELIANCE"}, {"symbol": "TCS"}]

    def fake_quote(sym):
        if sym == "TCS":
            return {"clean_symbol": "TCS", "price": 4050.0, "change_pct": 1.2, "is_positive": True, "day_high": 4060.0, "day_low": 4010.0}
        raise AssertionError(f"Should not fetch fresh symbol {sym}")

    with patch("app.db_pool.fetch_all", side_effect=fake_fetch_all), \
         patch("app.routers.stocks._fetch_single_stock_quote", side_effect=fake_quote):
        updated = await worker._warm_active_quotes()
        assert updated == 1
        assert market_cache.get_stock("TCS")["current_price"] == 4050.0
        tick_msg = q.get_nowait()
        assert tick_msg["symbol"] == "TCS"
        assert tick_msg["price"] == 4050.0

    tick_broadcaster.unregister(sub_id)
