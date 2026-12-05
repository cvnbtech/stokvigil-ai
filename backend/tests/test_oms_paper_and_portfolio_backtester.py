"""
Phase B & C Comprehensive Tests:
- Multi-broker credentials & device risk preferences
- MarketDataProvider (Broker L1/L2 depth + fallback routing)
- OMS trade_orders lifecycle (place, modify with SL-M ban, cancel, postback reconciliation)
- Trailing SL-L ratchet engine (upward-only, tick-snapping, cooldown, daily loss cap)
- Paper trading sandbox accounting, MTM, and reset
- Multi-symbol portfolio walk-forward backtester + API route
"""

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from unittest.mock import patch, MagicMock

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.dependencies import get_supabase
from app.auth import get_current_user_id
from app.schemas.auth import SaveCredentialsRequest, RegisterDeviceRequest
from app.schemas.orders import ModifyOrderRequest, PlaceOrderRequest
from app.engine.market_data_provider import (
    BrokerMarketDataProvider,
    MarketDataRouter,
    YahooNseFallbackProvider,
)
from app.engine.oms_trailing_engine import (
    compute_ratcheted_sl_l,
    evaluate_trailing_sl_ratchets,
    _check_daily_loss_cap,
    _TRAILING_COOLDOWN,
)
from app.engine.paper_trading import (
    execute_paper_order,
    get_paper_portfolio,
    reset_paper_portfolio,
    DEFAULT_PAPER_CASH,
)
from app.backtester import run_portfolio_walk_forward_backtest


# ─────────────────────────────────────────────────────────────
# In-Memory Fake Supabase Query Builder for Deterministic Tests
# ─────────────────────────────────────────────────────────────
class _FakeResult:
    def __init__(self, data: Any):
        self.data = data


class _FakeTableQuery:
    def __init__(self, store: Dict[str, List[Dict[str, Any]]], table_name: str):
        self.store = store
        self.table_name = table_name
        self._filters: List[tuple[str, Any]] = []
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

    def eq(self, key: str, val: Any):
        self._filters.append(("eq", key, val))
        return self

    def in_(self, key: str, vals: List[Any]):
        self._filters.append(("in", key, list(vals)))
        return self

    def gt(self, key: str, val: Any):
        self._filters.append(("gt", key, val))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    def _matches(self, row: Dict[str, Any]) -> bool:
        for op, k, v in self._filters:
            rv = row.get(k)
            if op == "eq":
                if isinstance(v, bool):
                    if bool(rv) is not v:
                        return False
                elif str(rv) != str(v):
                    return False
            elif op == "in":
                if rv not in v and str(rv) not in [str(x) for x in v]:
                    return False
            elif op == "gt":
                try:
                    if float(rv or 0) <= float(v):
                        return False
                except Exception:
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
            rec.setdefault("id", f"{self.table_name}-{len(rows) + 1}")
            rec.setdefault("created_at", datetime.now(timezone.utc).isoformat())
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
            removed = [r for r in rows if self._matches(r)]
            self.store[self.table_name] = kept
            return _FakeResult(removed)
        return _FakeResult([])


class _FakeSupabase:
    def __init__(self, initial: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.store: Dict[str, List[Dict[str, Any]]] = initial or {
            "profiles": [{"id": "user-1", "paper_cash_balance": DEFAULT_PAPER_CASH, "max_daily_loss_inr": 5000.0}],
            "trade_orders": [],
            "paper_positions": [],
            "user_credentials": [],
        }

    def table(self, name: str):
        return _FakeTableQuery(self.store, name)


# ─────────────────────────────────────────────────────────────
# 1. Schema Validation (Multi-broker & SEBI SL-M Ban)
# ─────────────────────────────────────────────────────────────
def test_schemas_multi_broker_and_slm_ban():
    req = SaveCredentialsRequest(
        user_id="user-1",
        broker="dhan",
        session_token="dhan-jwt-token",
        client_id="1100123456",
        api_key="optional-key",
    )
    assert req.broker == "dhan"
    assert req.client_id == "1100123456"

    dev = RegisterDeviceRequest(
        user_id="user-1",
        execution_mode="PAPER_TRADING",
        max_daily_loss_inr=7500.0,
    )
    assert dev.execution_mode == "PAPER_TRADING"
    assert dev.max_daily_loss_inr == 7500.0

    # PlaceOrderRequest and ModifyOrderRequest strictly ban SL-M / STOPLOSS_MARKET
    with pytest.raises(ValueError):
        PlaceOrderRequest(
            user_id="user-1",
            symbol="RELIANCE",
            action="SELL",
            order_type="SL-M",
            quantity=5,
            price=2900.0,
        )

    with pytest.raises(ValueError):
        ModifyOrderRequest(
            user_id="user-1",
            order_type="STOPLOSS_MARKET",
            price=2900.0,
        )


# ─────────────────────────────────────────────────────────────
# 2. MarketDataProvider Routing (Broker Depth + Yahoo Fallback)
# ─────────────────────────────────────────────────────────────
def test_market_data_router_broker_priority_and_fallback():
    broker_prov = BrokerMarketDataProvider()
    yahoo_prov = YahooNseFallbackProvider()
    router = MarketDataRouter()

    # Mock adapter inside broker provider
    fake_adapter = MagicMock()
    fake_adapter.fetch_quote_depth.return_value = {
        "symbol": "RELIANCE",
        "exchange": "NSE",
        "price": 2950.5,
        "best_bid": 2950.0,
        "best_ask": 2951.0,
        "spread": 1.0,
        "source": "icici_breeze",
    }

    with patch("app.brokers.get_broker", return_value=fake_adapter):
        quote = broker_prov.fetch_quote_with_depth(
            "RELIANCE",
            exchange="NSE",
            decrypted_creds={"broker_id": "icici", "session_token": "tok"},
        )
    assert quote is not None
    assert quote["price"] == 2950.5
    assert quote["best_bid"] == 2950.0

    # Router falls back cleanly to Yahoo when broker returns None
    with patch.object(router.broker_provider, "fetch_quote_with_depth", return_value=None), patch.object(
        yahoo_prov,
        "fetch_quote_with_depth",
        return_value={"symbol": "TCS", "exchange": "NSE", "price": 3910.0, "source": "yahoo_nse_fallback"},
    ):
        router.fallback_provider = yahoo_prov
        out = router.fetch_quote_with_depth("TCS", exchange="NSE")
    assert out is not None
    assert out["price"] == 3910.0

    # MARKET_DATA_PROVIDER="auto" aliases "broker" (prioritizes broker before fallback)
    with patch("app.engine.market_data_provider.settings.MARKET_DATA_PROVIDER", "auto"), patch.object(
        router.broker_provider,
        "fetch_quote_with_depth",
        return_value={"symbol": "RELIANCE", "exchange": "NSE", "price": 2955.0, "source": "dhan_hq"},
    ) as mock_broker:
        auto_out = router.fetch_quote_with_depth("RELIANCE", exchange="NSE")
    assert mock_broker.called
    assert auto_out is not None
    assert auto_out["source"] == "dhan_hq"

    # MARKET_DATA_PROVIDER="yahoo" skips broker and goes straight to fallback
    with patch("app.engine.market_data_provider.settings.MARKET_DATA_PROVIDER", "yahoo"), patch.object(
        router.broker_provider, "fetch_quote_with_depth"
    ) as mock_broker_skip, patch.object(
        router.fallback_provider,
        "fetch_quote_with_depth",
        return_value={"symbol": "INFY", "exchange": "NSE", "price": 1810.0, "source": "yahoo"},
    ):
        yahoo_only_out = router.fetch_quote_with_depth("INFY", exchange="NSE")
    assert not mock_broker_skip.called
    assert yahoo_only_out is not None
    assert yahoo_only_out["price"] == 1810.0


# ─────────────────────────────────────────────────────────────
# 3. Trailing SL-L Ratchet Engine
# ─────────────────────────────────────────────────────────────
def test_compute_ratcheted_sl_l_upward_only_and_cooldown():
    # Move SL-L upward when price rallies well above trigger + 1.5*ATR
    ratchet = compute_ratcheted_sl_l(
        current_ltp=1050.0,
        current_trigger=1000.0,
        atr=15.0,
        action="SELL",
        trail_multiplier=1.5,
    )
    assert ratchet is not None
    # candidate trigger = 1050 - 22.5 = 1027.50, snapped to 0.05
    assert ratchet["trigger_price"] == 1027.5
    assert ratchet["price"] < ratchet["trigger_price"]
    assert round(ratchet["trigger_price"] * 20) == ratchet["trigger_price"] * 20

    # Never ratchet downward when price dips
    no_down = compute_ratcheted_sl_l(
        current_ltp=1010.0,
        current_trigger=1000.0,
        atr=15.0,
        action="SELL",
        trail_multiplier=1.5,
    )
    assert no_down is None

    # End-to-end paper order ratchet with 30s cooldown check
    _TRAILING_COOLDOWN.clear()
    fake_db = _FakeSupabase({
        "profiles": [{"id": "user-1", "max_daily_loss_inr": 5000.0}],
        "paper_positions": [],
        "trade_orders": [
            {
                "id": "ord-trail-1",
                "user_id": "user-1",
                "symbol": "INFY",
                "exchange": "NSE",
                "action": "SELL",
                "order_type": "SL-L",
                "status": "TRIGGER_PENDING",
                "is_paper": True,
                "auto_trail_sl": True,
                "trigger_price": 1500.0,
                "price": 1498.0,
                "quantity": 10,
                "trailing_sl_rule": {"atr_multiplier": 1.5},
            }
        ],
    })
    assert _check_daily_loss_cap(fake_db, "user-1") is True
    count1 = evaluate_trailing_sl_ratchets(fake_db, "INFY", ltp=1560.0, atr=15.0)
    assert count1 == 1
    assert fake_db.store["trade_orders"][0]["trigger_price"] == 1537.5

    # Immediate second tick is suppressed by 30s cooldown
    count2 = evaluate_trailing_sl_ratchets(fake_db, "INFY", ltp=1590.0, atr=15.0)
    assert count2 == 0


# ─────────────────────────────────────────────────────────────
# 4. Paper Trading Sandbox Execution & Reset
# ─────────────────────────────────────────────────────────────
def test_paper_trading_execute_mtm_and_reset():
    fake_db = _FakeSupabase()
    with patch("app.engine.paper_trading._resolve_live_paper_price", return_value=1000.0):
        buy_res = execute_paper_order(
            db=fake_db,
            user_id="user-1",
            symbol="SBIN",
            exchange="NSE",
            action="BUY",
            order_type="MARKET",
            product="cash",
            quantity=10,
            price=1000.0,
        )
    assert buy_res["status"] == "success"
    assert buy_res["is_paper"] is True
    assert len(fake_db.store["paper_positions"]) == 1
    assert fake_db.store["profiles"][0]["paper_cash_balance"] < DEFAULT_PAPER_CASH

    with patch("app.engine.paper_trading._resolve_live_paper_price", return_value=1050.0):
        portfolio = get_paper_portfolio(fake_db, "user-1")
    assert portfolio["holdings"][0]["pnl"] == 500.0
    assert portfolio["total_portfolio_value"] > portfolio["paper_cash_balance"]

    reset_res = reset_paper_portfolio(fake_db, "user-1")
    assert reset_res["status"] == "success"
    assert fake_db.store["paper_positions"] == []
    assert fake_db.store["profiles"][0]["paper_cash_balance"] == DEFAULT_PAPER_CASH


# ─────────────────────────────────────────────────────────────
# 5. OMS HTTP Endpoints (/orders, /modify, /cancel, /postback)
# ─────────────────────────────────────────────────────────────
def test_oms_endpoints_and_postback_reconciliation():
    fake_db = _FakeSupabase({
        "profiles": [{"id": "user-1", "paper_cash_balance": DEFAULT_PAPER_CASH}],
        "paper_positions": [],
        "user_credentials": [],
        "trade_orders": [
            {
                "id": "ord-1",
                "user_id": "user-1",
                "broker_id": "icici",
                "broker_order_id": "BRK-999",
                "symbol": "TCS",
                "exchange": "NSE",
                "action": "SELL",
                "order_type": "SL-L",
                "quantity": 5,
                "price": 3895.0,
                "trigger_price": 3900.0,
                "status": "TRIGGER_PENDING",
                "is_paper": True,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ],
    })

    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: "user-1"
    client = TestClient(app)
    try:
        # List orders
        r_list = client.get("/api/v1/orders?user_id=user-1")
        assert r_list.status_code == 200
        assert len(r_list.json()["orders"]) == 1

        # Reject SL-M modification via Pydantic (SEBI compliance)
        r_bad = client.post(
            "/api/v1/orders/ord-1/modify",
            json={"user_id": "user-1", "order_type": "SL-M", "price": 3910.0},
        )
        assert r_bad.status_code == 422

        # Valid SL-L paper modification
        r_mod = client.post(
            "/api/v1/orders/ord-1/modify",
            json={"user_id": "user-1", "order_type": "SL-L", "price": 3905.0, "trigger_price": 3910.0},
        )
        assert r_mod.status_code == 200
        assert fake_db.store["trade_orders"][0]["trigger_price"] == 3910.0

        # Broker postback reconciliation updates status to FILLED
        r_pb = client.post(
            "/api/brokers/icici/postback",
            json={"order_id": "BRK-999", "status": "TRADED", "filled_quantity": 5, "average_price": 3906.5},
        )
        assert r_pb.status_code == 200
        assert r_pb.json()["order_status"] == "FILLED"
        assert fake_db.store["trade_orders"][0]["status"] == "FILLED"

        # Cancel an already FILLED order fails cleanly with 400
        r_cancel_filled = client.post(
            "/api/v1/orders/ord-1/cancel",
            json={"user_id": "user-1"},
        )
        assert r_cancel_filled.status_code == 400
    finally:
        app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────
# 6. Portfolio Walk-Forward Backtester & Route
# ─────────────────────────────────────────────────────────────
def test_portfolio_walk_forward_backtest_and_route():
    dates = pd.date_range("2025-01-01", periods=180, freq="B")
    base = np.linspace(1000.0, 1250.0, len(dates)) + np.sin(np.arange(len(dates)) * 0.4) * 28.0
    sample_df = pd.DataFrame(
        {
            "Open": base * 0.995,
            "High": base * 1.025,
            "Low": base * 0.975,
            "Close": base,
            "Volume": np.full(len(dates), 250000),
        },
        index=dates,
    )

    with patch("yfinance.Ticker.history", return_value=sample_df):
        out = run_portfolio_walk_forward_backtest(
            symbols=["RELIANCE", "TCS"],
            period="1y",
            interval="1d",
            strategy="camarilla_breakout",
            initial_capital=500000.0,
            walk_forward_splits=3,
        )
    assert out["status"] == "success"
    assert out["symbols_tested"] == ["RELIANCE", "TCS"]
    assert "monte_carlo_dd_p50_pct" in out
    assert "monte_carlo_dd_p95_pct" in out
    assert len(out["equity_curve"]) >= 1

    fake_db = _FakeSupabase()
    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: "user-1"
    client = TestClient(app)
    try:
        with patch("yfinance.Ticker.history", return_value=sample_df):
            res = client.post(
                "/api/market/portfolio-backtest",
                json={"symbols": ["RELIANCE", "TCS"], "period": "1y", "walk_forward_splits": 3},
            )
        assert res.status_code == 200
        assert res.json()["status"] == "success"
    finally:
        app.dependency_overrides.clear()
