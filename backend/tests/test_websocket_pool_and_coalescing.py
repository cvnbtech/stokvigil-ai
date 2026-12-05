"""
Domain Tests:
- WebSocket /ws/quotes initial snapshot, live depth fields (best_bid/best_ask), and incremental subscribe
- Persistent HTTP/2-capable httpx.Client connection pool singleton & cleanup
- Dhan HQ & Angel One SmartWebSocket packet parsers
- Zero-cost PostgreSQL LISTEN/NOTIFY PostgresTickBus (echo prevention & remote tick dispatch)
"""

import json
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.market_cache import market_cache
from app.engine.tick_broadcaster import tick_broadcaster
from app.engine.pg_tick_bus import PostgresTickBus
from app.brokers.http_pool import get_broker_http_client, close_broker_http_client
from app.brokers.dhan_adapter import DhanBrokerAdapter
from app.brokers.angel_adapter import AngelBrokerAdapter


def test_ws_quotes_snapshot_depth_fields_and_live_subscribe():
    """
    Verifies WS /ws/quotes streams initial cached snapshot, supports dynamic subscribe,
    and relays live ticks with best_bid, best_ask, bid_ask_spread_pct, and is_realtime.
    """
    market_cache.clear()
    tick_broadcaster.clear()
    market_cache.set_stock("TCS", {
        "symbol": "TCS",
        "current_price": 4000.0,
        "day_high": 4025.0,
        "day_low": 3980.0,
        "live_volume": 250000,
        "best_bid": 3999.5,
        "best_ask": 4000.5,
        "bid_ask_spread_pct": 0.025,
        "is_realtime": True,
        "technicals": {"change_pct": 1.15},
    })

    client = TestClient(app)
    with client.websocket_connect("/ws/quotes") as ws:
        # 1. Subscribe to TCS and receive instant cached snapshot tick with depth fields
        ws.send_json({"action": "subscribe", "symbols": ["TCS"]})
        snap = ws.receive_json()
        assert snap["event"] == "tick"
        tcs_q = snap["data"]
        assert tcs_q["symbol"] == "TCS"
        assert tcs_q["price"] == 4000.0
        assert tcs_q["best_bid"] == 3999.5
        assert tcs_q["best_ask"] == 4000.5
        assert tcs_q["bid_ask_spread_pct"] == 0.025
        assert tcs_q["is_realtime"] is True

        # 2. Heartbeat ping -> pong roundtrip
        ws.send_json({"action": "ping"})
        pong = ws.receive_json()
        assert pong["event"] == "pong"

        # 3. Dynamic incremental subscription + live broadcaster delivery
        ws.send_json({"action": "subscribe", "symbols": ["TCS", "INFY"]})
        # Barrier: wait for TCS snapshot + ping/pong so server updates subscription before broadcast_tick
        sub_snap = ws.receive_json()
        assert sub_snap["data"]["symbol"] == "TCS"
        ws.send_json({"action": "ping"})
        assert ws.receive_json()["event"] == "pong"

        tick_broadcaster.broadcast_tick(
            "INFY",
            {
                "price": 1750.25,
                "day_high": 1760.0,
                "day_low": 1740.0,
                "volume": 120000,
                "best_bid": 1750.0,
                "best_ask": 1750.5,
                "bid_ask_spread_pct": 0.029,
                "is_realtime": True,
            },
            emit_pg=False,
        )
        msg = ws.receive_json()
        assert msg["event"] == "tick"
        assert msg["data"]["symbol"] == "INFY"
        assert msg["data"]["price"] == 1750.25
        assert msg["data"]["best_bid"] == 1750.0
        assert msg["data"]["best_ask"] == 1750.5

    market_cache.clear()
    tick_broadcaster.clear()


def test_http_pool_singleton_and_close():
    """Verifies persistent httpx broker client reuses one instance until explicitly closed."""
    close_broker_http_client()
    c1 = get_broker_http_client()
    c2 = get_broker_http_client()
    assert c1 is c2
    close_broker_http_client()
    c3 = get_broker_http_client()
    assert c3 is not c1
    close_broker_http_client()


def test_dhan_and_angel_ws_packet_parsers():
    """Verifies Dhan v2 and Angel SmartWebSocket v2 tick payload normalization."""
    dhan_tick = DhanBrokerAdapter._parse_dhan_ws_packet({
        "trading_symbol": "RELIANCE",
        "LTP": 2950.5,
        "high": 2975.0,
        "low": 2920.0,
        "volume": 450000,
    })
    assert dhan_tick == {
        "stock_code": "RELIANCE",
        "last": 2950.5,
        "high": 2975.0,
        "low": 2920.0,
        "volume": 450000,
    }
    assert DhanBrokerAdapter._parse_dhan_ws_packet({"symbol": "X"}) is None

    # Angel integer paise*100 decoding (>100000) vs plain decimal
    angel_paise = AngelBrokerAdapter._parse_angel_ws_packet({
        "trading_symbol": "SBIN-EQ",
        "last_traded_price": 825500,  # 8255.00 or scaled paise*100
        "high_price_of_the_day": 8300.0,
        "low_price_of_the_day": 8100.0,
        "volume_trade_for_the_day": 99000,
    })
    assert angel_paise is not None
    assert angel_paise["stock_code"] == "SBIN"
    assert angel_paise["last"] == 8255.0
    assert angel_paise["volume"] == 99000

    angel_plain = AngelBrokerAdapter._parse_angel_ws_packet({
        "symbol": "ITC",
        "ltp": 465.25,
    })
    assert angel_plain is not None
    assert angel_plain["stock_code"] == "ITC"
    assert angel_plain["last"] == 465.25


def test_pg_tick_bus_self_echo_prevention_and_remote_dispatch():
    """
    Verifies PostgresTickBus ignores notifications emitted by the same worker instance_id
    and dispatches ticks from peer workers locally without Redis.
    """
    bus = PostgresTickBus()
    received = []
    bus._on_remote_tick = lambda sym, tick: received.append((sym, tick))

    # Same-instance echo must be ignored
    self_payload = json.dumps({
        "src": bus.instance_id,
        "symbol": "HDFCBANK",
        "tick": {"price": 1700.0},
    })
    assert bus.handle_notification_payload(self_payload) is False
    assert len(received) == 0

    # Remote worker tick must trigger callback cleanly
    remote_payload = json.dumps({
        "src": "peer-replica-99",
        "symbol": "HDFCBANK",
        "tick": {"price": 1705.5, "best_bid": 1705.0, "best_ask": 1705.5},
    })
    assert bus.handle_notification_payload(remote_payload) is True
    assert len(received) == 1
    assert received[0][0] == "HDFCBANK"
    assert received[0][1]["price"] == 1705.5
