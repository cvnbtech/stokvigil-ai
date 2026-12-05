"""
Phase F Comprehensive Tests:
- Broker Margin & Capital Utilization Preview (/api/brokers/{broker_id}/margin-preview) + Buy-Hedge-First Baskets
- Open-Risk Portfolio Heat Cap (compute_portfolio_heat, entry gate, exit exemption)
- Signal-to-Fill Slippage Telemetry (compute_order_slippage, summarize_order_slippage, postback & GET /api/v1/orders)
- Zerodha Kite Adapter (BrokerRegistry activation, OAuth checksum, Scrip Master CSV, SL-M ban, DOM depth, Margin API)
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.dependencies import get_supabase
from app.auth import get_current_user_id
from app.brokers import get_broker, list_supported_brokers
from app.brokers.zerodha_adapter import ZerodhaBrokerAdapter
from app.engine.oms_trailing_engine import (
    compute_order_slippage,
    compute_portfolio_heat,
    summarize_order_slippage,
)
from app.engine.security_master import (
    index_zerodha_instruments_csv,
    resolve_zerodha_instrument,
    resolve_zerodha_by_token,
)
from app.vault import vault


class _FakeResult:
    def __init__(self, data: Any):
        self.data = data


class _FakeQuery:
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
            if op == "eq" and rv != v:
                return False
            if op == "in" and rv not in v:
                return False
            if op == "gt":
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
            rec.setdefault("created_at", datetime.now(timezone.utc).isoformat())
            rec.setdefault("updated_at", datetime.now(timezone.utc).isoformat())
            rows.append(rec)
            return _FakeResult([dict(rec)])
        if self._op == "upsert":
            rec = dict(self._payload)
            uid = rec.get("user_id")
            replaced = False
            for idx, r in enumerate(rows):
                if uid and r.get("user_id") == uid:
                    r.update(rec)
                    rows[idx] = r
                    replaced = True
                    break
            if not replaced:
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
            "profiles": [
                {
                    "id": "user-f",
                    "paper_cash_balance": 200000.0,
                    "max_daily_loss_inr": 10000.0,
                    "max_portfolio_heat_pct": 5.0,
                    "trading_capital_inr": 200000.0,
                }
            ],
            "trade_orders": [],
            "paper_positions": [],
            "user_credentials": [],
        }

    def table(self, name: str):
        return _FakeQuery(self.store, name)


@pytest.fixture
def fake_db():
    return _FakeSupabase()


@pytest.fixture
def client(fake_db):
    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: "user-f"
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────
# 1. Broker Margin Preview & Buy-Hedge-First Baskets
# ─────────────────────────────────────────────────────────────
def test_margin_preview_paper_and_buy_hedge_first_basket(client, fake_db):
    # Paper Bull Call Spread margin preview (hedge benefit applied)
    resp = client.post(
        "/api/brokers/paper/margin-preview",
        json={
            "user_id": "user-f",
            "is_paper": True,
            "legs": [
                {"symbol": "NIFTY", "exchange": "NFO", "action": "SELL", "order_type": "LIMIT", "quantity": 75, "price": 90.0, "strike": 24800.0, "option_type": "CE", "product": "margin"},
                {"symbol": "NIFTY", "exchange": "NFO", "action": "BUY", "order_type": "LIMIT", "quantity": 75, "price": 180.0, "strike": 24500.0, "option_type": "CE", "product": "margin"},
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["hedge_benefit_inr"] > 0
    assert data["final_margin_inr"] < data["initial_margin_inr"]
    assert data["available_cash_inr"] == 200000.0
    assert data["sufficient_funds"] is True

    # Buy-Hedge-First sorting in basket execution: even if SELL leg is sent first, BUY executes first
    with patch("app.routers.orders.execute_paper_order") as mock_paper:
        mock_paper.return_value = {"status": "success", "order_id": "oid-1", "broker_order_id": "P-1", "order_status": "FILLED", "fill_price": 150.0}
        b_resp = client.post(
            "/api/v1/orders/basket",
            json={
                "user_id": "user-f",
                "is_paper": True,
                "strategy_name": "Bearish Put Spread",
                "hedge_first": True,
                "legs": [
                    {"symbol": "NIFTY", "exchange": "NFO", "action": "SELL", "order_type": "LIMIT", "quantity": 75, "price": 80.0, "strike": 24000.0, "option_type": "PE", "product": "margin"},
                    {"symbol": "NIFTY", "exchange": "NFO", "action": "BUY", "order_type": "LIMIT", "quantity": 75, "price": 150.0, "strike": 24300.0, "option_type": "PE", "product": "margin"},
                ],
            },
        )
    assert b_resp.status_code == 200
    legs_out = b_resp.json()["legs"]
    assert [l["action"] for l in legs_out] == ["BUY", "SELL"]


# ─────────────────────────────────────────────────────────────
# 2. Portfolio Heat Cap (Blocks Excess Open Risk, Permits Exits)
# ─────────────────────────────────────────────────────────────
def test_portfolio_heat_cap_blocks_excess_risk_and_allows_exit(client, fake_db):
    # Candidate BUY with risk (1000 - 800) * 80 = ₹16,000 -> 8.0% of ₹2,00,000 > 5.0% cap
    heat = compute_portfolio_heat(
        fake_db,
        "user-f",
        candidate_order={"symbol": "INFY", "action": "BUY", "quantity": 80, "entry_price": 1000.0, "stop_loss_price": 800.0},
    )
    assert heat["projected_heat_pct"] == 8.0
    assert heat["breached"] is True

    # Endpoint enforces 403 block on excessive open risk
    resp = client.post(
        "/api/v1/orders/place",
        json={
            "user_id": "user-f",
            "symbol": "INFY",
            "action": "BUY",
            "order_type": "LIMIT",
            "quantity": 80,
            "price": 1000.0,
            "stop_loss_price": 800.0,
            "is_paper": True,
        },
    )
    assert resp.status_code == 403
    assert "Portfolio Heat Cap" in resp.json()["detail"]

    # Selling an existing holding (risk reduction) is NEVER blocked even when heat is high
    fake_db.store["paper_positions"].append({"user_id": "user-f", "symbol": "INFY", "quantity": 100, "average_buy_price": 1000.0})
    fake_db.store["trade_orders"].append({"user_id": "user-f", "symbol": "INFY", "trigger_price": 850.0, "status": "TRIGGER_PENDING"})
    exit_heat = compute_portfolio_heat(
        fake_db,
        "user-f",
        candidate_order={"symbol": "INFY", "action": "SELL", "quantity": 100, "entry_price": 980.0},
    )
    assert exit_heat["breached"] is False


# ─────────────────────────────────────────────────────────────
# 3. Signal-to-Fill Slippage Telemetry
# ─────────────────────────────────────────────────────────────
def test_slippage_computation_postback_and_orders_summary(client, fake_db):
    # Directional arithmetic check
    diff_buy, bps_buy = compute_order_slippage("BUY", 1000.0, 1002.0)
    assert diff_buy == 2.0
    assert bps_buy == 20.0

    # Price improvement on SELL (filled above intended sell price -> negative adverse slippage)
    diff_sell, bps_sell = compute_order_slippage("SELL", 1000.0, 1001.5)
    assert diff_sell == -1.5
    assert bps_sell == -15.0

    fake_db.store["trade_orders"].append({
        "id": "ord-slip-1",
        "user_id": "user-f",
        "broker_id": "zerodha",
        "broker_order_id": "ZRD-9991",
        "symbol": "TCS",
        "action": "BUY",
        "order_type": "LIMIT",
        "product": "cash",
        "quantity": 10,
        "price": 4000.0,
        "intended_price": 4000.0,
        "status": "OPEN",
        "is_paper": False,
    })

    # Postback arrives with fill at ₹4004.0 (+10.0 bps slippage)
    pb_resp = client.post(
        "/api/brokers/zerodha/postback",
        json={"order_id": "ZRD-9991", "status": "COMPLETE", "filled_quantity": 10, "average_price": 4004.0},
    )
    assert pb_resp.status_code == 200
    assert fake_db.store["trade_orders"][0]["slippage_bps"] == 10.0

    list_resp = client.get("/api/v1/orders?user_id=user-f")
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert payload["slippage_summary"]["filled_count"] == 1
    assert payload["slippage_summary"]["avg_slippage_bps"] == 10.0
    assert payload["slippage_summary"]["by_broker"]["zerodha"]["total_slippage_inr"] == 40.0


# ─────────────────────────────────────────────────────────────
# 4. Zerodha Kite Activation, Scrip Master & Adapter Mechanics
# ─────────────────────────────────────────────────────────────
def test_zerodha_registry_scrip_master_and_adapter(fake_db):
    catalog = list_supported_brokers()
    zerodha_entry = next((b for b in catalog if b["id"] == "zerodha"), None)
    assert zerodha_entry is not None
    assert zerodha_entry["status"] == "active"

    adapter = get_broker("zerodha")
    assert isinstance(adapter, ZerodhaBrokerAdapter)

    # Instruments CSV indexing for EQ & NFO
    csv_sample = (
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "738561,2885,RELIANCE,RELIANCE,0,,0,0.05,1,EQ,NSE,NSE\n"
        "12345678,48225,NIFTY26DEC24500CE,NIFTY,0,2026-12-31,24500,0.05,75,CE,NFO-OPT,NFO\n"
    )
    indexed = index_zerodha_instruments_csv(csv_sample)
    assert indexed >= 2
    eq = resolve_zerodha_instrument("RELIANCE", exchange="NSE")
    assert eq is not None and eq["instrument_token"] == "738561"
    opt = resolve_zerodha_instrument("NIFTY", exchange="NFO", expiry="2026-12-31", strike=24500, option_type="CE")
    assert opt is not None and opt["tradingsymbol"] == "NIFTY26DEC24500CE"
    assert resolve_zerodha_by_token("738561")["tradingsymbol"] == "RELIANCE"

    # Strict SEBI SL-M Ban
    with pytest.raises(ValueError, match="SL-M"):
        adapter.place_order({"session_token": "tok", "api_key": "k"}, {"stock_code": "RELIANCE", "order_type": "SL-M", "quantity": 1})

    # Request token exchange + encrypted vault persistence
    mock_http = MagicMock()
    mock_http.post.return_value = MagicMock(status_code=200, json=lambda: {"status": "success", "data": {"access_token": "kite-access-tok-123"}})
    with patch("app.brokers.zerodha_adapter.get_broker_http_client", return_value=mock_http):
        saved = adapter.save_credentials(fake_db, vault, "user-f", "request_token=reqtok99", api_key="kitekey", secret_key="kitesecret")
    assert saved["broker"] == "zerodha"
    assert vault.decrypt(fake_db.store["user_credentials"][0]["encrypted_session_token"]) == "kite-access-tok-123"

    # Mocked Kite basket margin API
    mock_http.post.return_value = MagicMock(
        status_code=200,
        json=lambda: {"status": "success", "data": {"initial": {"total": 110000.0}, "final": {"total": 34500.0}, "orders": []}},
    )
    with patch("app.brokers.zerodha_adapter.get_broker_http_client", return_value=mock_http):
        margin = adapter.calculate_basket_margin(
            {"session_token": "kite-access-tok-123", "api_key": "kitekey"},
            [{"symbol": "NIFTY", "exchange": "NFO", "action": "BUY", "quantity": 75, "price": 150.0, "strike": 24500, "option_type": "CE"}],
        )
    assert margin["source"] == "zerodha_kite_api"
    assert margin["final_margin_inr"] == 34500.0
    assert margin["hedge_benefit_inr"] == 75500.0
