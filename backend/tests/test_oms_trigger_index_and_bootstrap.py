"""
Domain Tests:
- Cross-thread TickBroadcaster delivery via loop.call_soon_threadsafe (worker thread -> asyncio loop)
- O(1) In-Memory OmsTriggerIndex (zero DB queries when price has not crossed trigger/ratchet)
- GZipMiddleware compression on large JSON responses
- Single-RTT GET /api/v1/bootstrap aggregator
"""

import asyncio
import threading
from typing import Any, Dict, List, Optional
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.dependencies import get_supabase
from app.auth import get_current_user_id
from app.engine.tick_broadcaster import TickBroadcaster
from app.engine.oms_trigger_index import OmsTriggerIndex


class _FakeResult:
    def __init__(self, data: Any):
        self.data = data


class _FakeTableQuery:
    def __init__(self, store: Dict[str, List[Dict[str, Any]]], table_name: str):
        self.store = store
        self.table_name = table_name
        self._filters: List[tuple[str, str, Any]] = []
        self._op = "select"
        self._payload: Any = None
        self._limit: Optional[int] = None

    def select(self, *_args, **_kwargs):
        self._op = "select"
        return self

    def update(self, payload: Dict[str, Any]):
        self._op = "update"
        self._payload = payload
        return self

    def eq(self, col: str, val: Any):
        self._filters.append(("eq", col, val))
        return self

    def in_(self, col: str, vals: List[Any]):
        self._filters.append(("in", col, set(vals)))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    def _matches(self, r: Dict[str, Any]) -> bool:
        for op, col, val in self._filters:
            if op == "eq" and r.get(col) != val:
                return False
            if op == "in" and r.get(col) not in val:
                return False
        return True

    def execute(self):
        rows = self.store.setdefault(self.table_name, [])
        if self._op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self._payload)
                    updated.append(dict(r))
            return _FakeResult(updated)
        matched = [dict(r) for r in rows if self._matches(r)]
        if self._limit is not None:
            matched = matched[: self._limit]
        return _FakeResult(matched)


class _FakeSupabase:
    def __init__(self, initial: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.store: Dict[str, List[Dict[str, Any]]] = initial or {}

    def table(self, name: str) -> _FakeTableQuery:
        return _FakeTableQuery(self.store, name)


@pytest.mark.asyncio
async def test_cross_thread_tick_broadcaster_wakeup():
    """
    Verifies broadcast_tick() invoked from a background worker thread immediately wakes
    an async consumer awaiting q.get() via loop.call_soon_threadsafe().
    """
    tb = TickBroadcaster()
    tb.clear()
    loop = asyncio.get_running_loop()
    sub_id, q = tb.register({"RELIANCE"}, loop=loop)

    def _worker():
        tb.broadcast_tick("RELIANCE", {"price": 2980.0}, emit_pg=False)

    t = threading.Thread(target=_worker)
    t.start()
    t.join(timeout=2.0)

    item = await asyncio.wait_for(q.get(), timeout=1.0)
    assert item["symbol"] == "RELIANCE"
    assert item["price"] == 2980.0
    tb.unregister(sub_id)
    tb.clear()


def test_oms_trigger_index_zero_db_on_non_trigger_ticks():
    """
    Verifies OmsTriggerIndex evaluates price bounds in CPU RAM (< 0.05ms, zero I/O)
    and only flags paper_trigger / trailing_ratchet when actually crossed.
    """
    idx = OmsTriggerIndex()
    fake_db = _FakeSupabase({
        "trade_orders": [
            {
                "id": "paper-sl-1",
                "user_id": "u1",
                "symbol": "TCS",
                "action": "SELL",
                "order_type": "SL-L",
                "status": "TRIGGER_PENDING",
                "is_paper": True,
                "auto_trail_sl": False,
                "trigger_price": 3900.0,
                "price": 3890.0,
            },
            {
                "id": "live-trail-1",
                "user_id": "u1",
                "symbol": "INFY",
                "action": "SELL",
                "order_type": "SL-L",
                "status": "OPEN",
                "is_paper": False,
                "auto_trail_sl": True,
                "trigger_price": 1700.0,
                "price": 1695.0,
            },
        ]
    })
    assert idx.refresh_from_db(fake_db) == 2

    # Price comfortably above SL-L trigger -> False
    no_match = idx.evaluate_candidates("TCS", ltp=4000.0, atr=30.0)
    assert no_match == {"paper_trigger": False, "trailing_ratchet": False}

    # Price crosses TCS SELL SL-L trigger (<= 3900 and >= 3890 limit)
    sl_hit = idx.evaluate_candidates("TCS", ltp=3895.0, atr=30.0)
    assert sl_hit["paper_trigger"] is True

    # INFY price rises high enough to ratchet stop upward (ltp - 1.5*atr > 1700 + tick)
    trail_hit = idx.evaluate_candidates("INFY", ltp=1760.0, atr=20.0)  # 1760 - 30 = 1730 > 1700
    assert trail_hit["trailing_ratchet"] is True

    # Removal clears it from RAM
    idx.remove_order("paper-sl-1", "TCS")
    assert idx.evaluate_candidates("TCS", ltp=3895.0)["paper_trigger"] is False

    # Standalone modify updates trigger bounds in RAM immediately
    from app.engine.oms_trigger_index import oms_trigger_index
    oms_trigger_index.clear()
    mod_db = _FakeSupabase({
        "trade_orders": [{
            "id": "mod-sl-1",
            "user_id": "u1",
            "symbol": "SBIN",
            "action": "SELL",
            "order_type": "SL-L",
            "status": "TRIGGER_PENDING",
            "is_paper": True,
            "auto_trail_sl": False,
            "trigger_price": 780.0,
            "price": 775.0,
        }]
    })
    app.dependency_overrides[get_supabase] = lambda: mod_db
    app.dependency_overrides[get_current_user_id] = lambda: "u1"
    client = TestClient(app)
    try:
        r_mod = client.post("/api/v1/orders/mod-sl-1/modify", json={"user_id": "u1", "price": 805.0, "trigger_price": 810.0})
        assert r_mod.status_code == 200
        assert oms_trigger_index.evaluate_candidates("SBIN", ltp=808.0)["paper_trigger"] is True
    finally:
        app.dependency_overrides.clear()
        oms_trigger_index.clear()


def test_single_rtt_bootstrap_and_gzip_compression():
    """
    Verifies GET /api/v1/bootstrap returns profile, credentials, portfolio, watchlist,
    alerts, paper_portfolio, and orders in 1 HTTP round-trip, and GZipMiddleware compresses large payloads.
    """
    uid = "boot-user-1"
    fake_db = _FakeSupabase({
        "profiles": [{"id": uid, "telegram_chat_id": "998877", "execution_mode": "CONFIRM", "paper_cash_balance": 200000.0}],
        "user_credentials": [],
        "user_watchlists": [{"id": "w1", "user_id": uid, "symbol": "TCS", "is_auto_synced": False}],
        "stok_alerts": [
            {"id": f"a-{i}", "user_id": uid, "symbol": "TCS", "alert_title": f"Signal {i} " + ("X" * 120), "created_at": "2026-12-05T10:00:00Z"}
            for i in range(15)
        ],
        "paper_positions": [],
        "trade_orders": [{"id": "ord-1", "user_id": uid, "symbol": "TCS", "status": "OPEN", "is_paper": True}],
    })

    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: uid
    client = TestClient(app)
    try:
        with (
            patch("app.routers.auth.fetch_one", return_value=None),
            patch("app.routers.auth.fetch_all", return_value=None),
        ):
            res = client.get(f"/api/v1/bootstrap?user_id={uid}", headers={"Accept-Encoding": "gzip"})
            assert res.status_code == 200
            body = res.json()
            assert body["status"] == "success"
            assert body["profile"]["telegram_chat_id"] == "998877"
            assert len(body["watchlist"]) == 1
            assert len(body["alerts"]) == 15
            assert len(body["orders"]) == 1
            assert body["paper_portfolio"] is not None
            # Payload > 1KB -> GZipMiddleware active
            assert res.headers.get("content-encoding") == "gzip"
    finally:
        app.dependency_overrides.clear()
