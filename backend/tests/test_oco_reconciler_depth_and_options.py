"""
Domain Tests:
- 5-Level L1/L2 Bid/Ask Market Depth across Dhan, Angel One, and GET /api/stocks/{symbol}/depth
- OCO Bracket paired TARGET (LIMIT) + STOP_LOSS (SL-L) creation & mutual cancellation on fill
- Event-driven Paper SL-L tick evaluator + 60s safety-net worker open-order reconciler
- Zero-cost Black-Scholes-Merton Greeks, multi-leg payoff grid & POST /api/market/options/payoff
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.core.dependencies import get_supabase
from app.auth import get_current_user_id, get_optional_user_id
from app.brokers.dhan_adapter import DhanBrokerAdapter
from app.brokers.angel_adapter import AngelBrokerAdapter
from app.engine.tick_strategy_evaluator import (
    evaluate_paper_triggers_on_tick,
    _TICK_EVAL_COOLDOWN,
)
from app.engine.options_analytics import black_scholes_greeks, evaluate_strategy_payoff
from app.routers.orders import reconcile_open_orders_for_worker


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

    def insert(self, payload: Dict[str, Any]):
        self._op = "insert"
        self._payload = payload
        return self

    def upsert(self, payload: Dict[str, Any], **_kwargs):
        self._op = "upsert"
        self._payload = payload
        return self

    def update(self, payload: Dict[str, Any]):
        self._op = "update"
        self._payload = payload
        return self

    def delete(self):
        self._op = "delete"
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

    def _matches(self, row: Dict[str, Any]) -> bool:
        for op, col, val in self._filters:
            rv = row.get(col)
            if op == "eq" and rv != val:
                return False
            if op == "in" and rv not in val:
                return False
        return True

    def execute(self):
        rows = self.store.setdefault(self.table_name, [])
        if self._op == "select":
            matched = [dict(r) for r in rows if self._matches(r)]
            if self._limit is not None:
                matched = matched[: self._limit]
            return _FakeResult(matched)
        if self._op == "insert":
            rec = dict(self._payload)
            rows.append(rec)
            return _FakeResult([dict(rec)])
        if self._op == "upsert":
            rec = dict(self._payload)
            rows.append(rec)
            return _FakeResult([dict(rec)])
        if self._op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self._payload)
                    updated.append(dict(r))
            return _FakeResult(updated)
        if self._op == "delete":
            kept = [r for r in rows if not self._matches(r)]
            self.store[self.table_name] = kept
            return _FakeResult([])
        return _FakeResult([])


class _FakeSupabase:
    def __init__(self, initial: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.store: Dict[str, List[Dict[str, Any]]] = initial or {}

    def table(self, name: str) -> _FakeTableQuery:
        return _FakeTableQuery(self.store, name)


def test_five_level_depth_adapters_and_route():
    """Verifies 5-level DOM Bid/Ask depth parsing on Dhan & Angel and /api/stocks/{sym}/depth."""
    mock_http = MagicMock()
    dhan_resp = MagicMock()
    dhan_resp.status_code = 200
    dhan_resp.json.return_value = {
        "data": {
            "NSE_EQ": {
                "TCS": {
                    "last_price": 4000.0,
                    "volume": 100000,
                    "ohlc": {"high": 4020.0, "low": 3980.0, "close": 3990.0},
                    "depth": {
                        "buy": [
                            {"price": 3999.5, "quantity": 50, "orders": 2},
                            {"price": 3999.0, "quantity": 120, "orders": 4},
                        ],
                        "sell": [
                            {"price": 4000.5, "quantity": 75, "orders": 3},
                            {"price": 4001.0, "quantity": 200, "orders": 5},
                        ],
                    },
                }
            }
        }
    }
    mock_http.post.return_value = dhan_resp
    with patch("app.brokers.dhan_adapter.get_broker_http_client", return_value=mock_http):
        dhan = DhanBrokerAdapter()
        d = dhan.fetch_quote_depth({"access_token": "tok", "client_id": "cid"}, "TCS", "NSE")
    assert d is not None
    assert len(d["bids"]) == 2
    assert len(d["asks"]) == 2
    assert d["best_bid"] == 3999.5
    assert d["best_ask"] == 4000.5
    assert d["depth_source"] == "DHAN_HQ_L2"

    angel_resp = MagicMock()
    angel_resp.status_code = 200
    angel_resp.json.return_value = {
        "data": {
            "fetched": [{
                "ltp": 1750.0,
                "high": 1760.0,
                "low": 1740.0,
                "close": 1745.0,
                "tradeVolume": 50000,
                "depth": {
                    "buy": [{"price": 1749.5, "quantity": 40, "orders": 1}],
                    "sell": [{"price": 1750.5, "quantity": 60, "orders": 2}],
                },
            }]
        }
    }
    mock_http.post.return_value = angel_resp
    with patch("app.brokers.angel_adapter.get_broker_http_client", return_value=mock_http):
        angel = AngelBrokerAdapter()
        a = angel.fetch_quote_depth({"session_token": "jwt", "api_key": "k", "client_code": "c"}, "INFY", "NSE")
    assert a is not None
    assert a["best_bid"] == 1749.5
    assert a["best_ask"] == 1750.5
    assert a["depth_source"] == "ANGEL_SMARTAPI_L2"

    # API route test (unavailable fallback vs populated broker depth)
    fake_db = _FakeSupabase()
    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_optional_user_id] = lambda: None
    client = TestClient(app)
    try:
        with patch(
            "app.engine.market_data_provider.market_data_provider.broker_provider.fetch_quote_with_depth",
            return_value=d,
        ):
            r_ok = client.get("/api/stocks/TCS/depth?exchange=NSE")
            assert r_ok.status_code == 200
            body_ok = r_ok.json()
            assert body_ok["status"] == "success"
            assert body_ok["bids"][0]["price"] == 3999.5

        with patch(
            "app.engine.market_data_provider.market_data_provider.broker_provider.fetch_quote_with_depth",
            return_value=None,
        ):
            r_unavail = client.get("/api/stocks/TCS/depth?exchange=NSE")
            assert r_unavail.status_code == 200
            assert r_unavail.json()["status"] == "unavailable"
            assert r_unavail.json()["bids"] == []
    finally:
        app.dependency_overrides.clear()


def test_oco_bracket_creation_and_postback_cancellation():
    """
    Verifies placing an order with create_oco_bracket=True inserts linked TARGET + SL-L legs,
    and filling either leg via postback automatically cancels the OCO partner leg.
    """
    uid = "user-oco-1"
    fake_db = _FakeSupabase({
        "paper_portfolios": [{"user_id": uid, "cash_balance": 500000.0}],
        "paper_positions": [],
        "trade_orders": [],
    })
    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: uid
    client = TestClient(app)
    try:
        res = client.post(
            "/api/v1/orders/place",
            json={
                "user_id": uid,
                "symbol": "RELIANCE",
                "exchange": "NSE",
                "action": "BUY",
                "order_type": "LIMIT",
                "product": "cash",
                "quantity": 10,
                "price": 2900.0,
                "is_paper": True,
                "create_oco_bracket": True,
                "target_price": 3050.0,
                "stop_loss_price": 2840.0,
                "risk_acknowledged": True,
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["oco_bracket"] is not None
        tgt_id = data["oco_bracket"]["target_order_id"]
        sl_id = data["oco_bracket"]["stop_loss_order_id"]

        orders = {o["id"]: o for o in fake_db.store["trade_orders"]}
        assert tgt_id in orders and sl_id in orders
        assert orders[tgt_id]["oco_partner_order_id"] == sl_id
        assert orders[tgt_id]["bracket_role"] == "TARGET"
        assert orders[sl_id]["oco_partner_order_id"] == tgt_id
        assert orders[sl_id]["bracket_role"] == "STOP_LOSS"
        assert orders[sl_id]["order_type"] == "SL-L"  # SEBI compliant

        # Simulate broker postback filling the TARGET leg -> SL leg must auto-cancel
        tgt_broker_oid = orders[tgt_id]["broker_order_id"]
        pb = client.post(
            "/api/brokers/paper/postback",
            json={"order_id": tgt_broker_oid, "status": "TRADED", "filled_quantity": 10, "average_price": 3050.0},
        )
        assert pb.status_code == 200
        assert orders[tgt_id]["status"] == "FILLED"
        assert orders[sl_id]["status"] == "CANCELLED"
    finally:
        app.dependency_overrides.clear()


def test_paper_sl_l_tick_trigger_and_worker_reconciler():
    """
    Verifies:
    1. Event-driven evaluate_paper_triggers_on_tick fills TRIGGER_PENDING Paper SL-L on breach
       and cancels paired TARGET OCO partner.
    2. reconcile_open_orders_for_worker polls broker order book and updates status + OCO partner.
    """
    _TICK_EVAL_COOLDOWN.clear()
    uid = "user-trig-1"
    fake_db = _FakeSupabase({
        "paper_portfolios": [{"user_id": uid, "cash_balance": 200000.0}],
        "paper_positions": [{"user_id": uid, "symbol": "TCS", "product": "cash", "quantity": 5, "average_price": 4000.0}],
        "trade_orders": [
            {
                "id": "ord-tgt-1",
                "user_id": uid,
                "symbol": "TCS",
                "is_paper": True,
                "action": "SELL",
                "order_type": "LIMIT",
                "status": "OPEN",
                "quantity": 5,
                "price": 4200.0,
                "oco_partner_order_id": "ord-sl-1",
            },
            {
                "id": "ord-sl-1",
                "user_id": uid,
                "symbol": "TCS",
                "is_paper": True,
                "action": "SELL",
                "order_type": "SL-L",
                "product": "cash",
                "status": "TRIGGER_PENDING",
                "quantity": 5,
                "trigger_price": 3950.0,
                "price": 3940.0,
                "oco_partner_order_id": "ord-tgt-1",
            },
            {
                "id": "live-ord-1",
                "user_id": "user-live-1",
                "broker_id": "dhan",
                "broker_order_id": "DHAN-OID-77",
                "symbol": "INFY",
                "is_paper": False,
                "status": "OPEN",
                "oco_partner_order_id": "live-partner-2",
            },
            {
                "id": "live-partner-2",
                "user_id": "user-live-1",
                "broker_id": "dhan",
                "broker_order_id": "DHAN-OID-78",
                "symbol": "INFY",
                "is_paper": False,
                "status": "TRIGGER_PENDING",
                "oco_partner_order_id": "live-ord-1",
            },
        ],
    })

    # LTP 3946 <= 3950 trigger and >= 3940 limit -> fills SL-L & cancels ord-tgt-1
    filled = evaluate_paper_triggers_on_tick(fake_db, "TCS", 3946.0)
    assert filled == 1
    by_id = {r["id"]: r for r in fake_db.store["trade_orders"]}
    assert by_id["ord-sl-1"]["status"] == "FILLED"
    assert by_id["ord-tgt-1"]["status"] == "CANCELLED"

    # Now test 60s worker reconciler for live order -> FILLED + cancels live-partner-2
    mock_adapter = MagicMock()
    mock_adapter.fetch_order_book.return_value = [{"order_id": "DHAN-OID-77", "status": "TRADED"}]
    mock_adapter.cancel_order.return_value = {"status": "success"}

    with patch("app.routers.orders._load_user_broker_context", return_value=(mock_adapter, {"token": "x"}, "dhan")):
        reconciled = reconcile_open_orders_for_worker(fake_db)

    assert reconciled == 1
    assert by_id["live-ord-1"]["status"] == "FILLED"
    assert by_id["live-ord-1"].get("last_reconciled_at") is not None
    assert by_id["live-partner-2"]["status"] == "CANCELLED"
    mock_adapter.cancel_order.assert_called_once()


def test_black_scholes_greeks_and_options_payoff_endpoint():
    """Verifies BSM Greeks math sanity, Bull Call Spread bounded payoff, and POST /api/market/options/payoff."""
    ce = black_scholes_greeks(spot=24500.0, strike=24500.0, days_to_expiry=7.0, iv_pct=14.0, option_type="CE")
    pe = black_scholes_greeks(spot=24500.0, strike=24500.0, days_to_expiry=7.0, iv_pct=14.0, option_type="PE")
    assert 0.45 <= ce["delta"] <= 0.60
    assert -0.55 <= pe["delta"] <= -0.40
    assert ce["gamma"] > 0 and ce["vega"] > 0
    assert ce["theta_daily"] < 0
    assert abs((ce["delta"] - pe["delta"]) - 1.0) < 0.01

    strat = evaluate_strategy_payoff(
        spot=24500.0,
        days_to_expiry=7.0,
        legs=[
            {"option_type": "CE", "action": "BUY", "strike": 24500.0, "lots": 1, "lot_size": 75, "iv_pct": 14.0},
            {"option_type": "CE", "action": "SELL", "strike": 24800.0, "lots": 1, "lot_size": 75, "iv_pct": 14.0},
        ],
    )
    assert strat["status"] == "success"
    assert strat["max_profit"] > 0
    assert strat["max_loss"] < 0
    assert len(strat["payoff_curve"]) >= 21
    assert len(strat["breakevens"]) == 1

    app.dependency_overrides[get_current_user_id] = lambda: "user-opt-1"
    client = TestClient(app)
    try:
        resp = client.post(
            "/api/market/options/payoff",
            json={
                "spot": 24500.0,
                "days_to_expiry": 7.0,
                "rate_pct": 6.5,
                "legs": [
                    {"option_type": "CE", "action": "BUY", "strike": 24500.0, "lots": 1, "lot_size": 75, "iv_pct": 14.0},
                    {"option_type": "CE", "action": "SELL", "strike": 24800.0, "lots": 1, "lot_size": 75, "iv_pct": 14.0},
                ],
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "success"
        assert "net_greeks" in body
        assert body["estimated_margin_inr"] >= 0
    finally:
        app.dependency_overrides.clear()
