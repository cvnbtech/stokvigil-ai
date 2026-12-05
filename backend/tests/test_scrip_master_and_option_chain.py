"""
Domain Tests:
- Dhan HQ CSV & Angel SmartAPI JSON Scrip Master auto-resolution (Equity & NFO Option Strikes)
- DhanBrokerAdapter & AngelBrokerAdapter automatic token injection in place_order
- Live NSE Option Chain endpoint (GET /api/market/options/chain)
- Multi-leg Strategy Basket execution (POST /api/v1/orders/basket) with shared basket_id & SEBI SL-M ban
"""

import json
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.core.dependencies import get_supabase
from app.auth import get_current_user_id
from app.engine.security_master import (
    index_dhan_scrip_master_csv,
    index_angel_scrip_master_json,
    resolve_dhan_security_id,
    resolve_angel_symbol_token,
)
from app.brokers.dhan_adapter import DhanBrokerAdapter
from app.brokers.angel_adapter import AngelBrokerAdapter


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

    def select(self, *_args, **_kwargs):
        self._op = "select"
        return self

    def insert(self, payload: Dict[str, Any]):
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: Dict[str, Any]):
        self._op = "update"
        self._payload = payload
        return self

    def eq(self, col: str, val: Any):
        self._filters.append((col, val))
        return self

    def execute(self):
        rows = self.store.setdefault(self.table_name, [])
        if self._op == "insert":
            rec = dict(self._payload)
            rows.append(rec)
            return _FakeResult([dict(rec)])
        if self._op == "update":
            updated = []
            for r in rows:
                if all(r.get(c) == v for c, v in self._filters):
                    r.update(self._payload)
                    updated.append(dict(r))
            return _FakeResult(updated)
        matched = [dict(r) for r in rows if all(r.get(c) == v for c, v in self._filters)]
        return _FakeResult(matched)


class _FakeSupabase:
    def __init__(self, initial: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.store: Dict[str, List[Dict[str, Any]]] = initial or {}

    def table(self, name: str) -> _FakeTableQuery:
        return _FakeTableQuery(self.store, name)


def test_dhan_and_angel_scrip_master_token_resolution():
    """Verifies CSV/JSON scrip master indexing and automatic securityId / symboltoken resolution."""
    sample_csv = (
        "SEM_EXM_EXCH_ID,SEM_INSTRUMENT_NAME,SEM_SMST_SECURITY_ID,SEM_TRADING_SYMBOL,SEM_CUSTOM_SYMBOL,SEM_EXPIRY_DATE,SEM_STRIKE_PRICE,SEM_OPTION_TYPE\n"
        "NSE,EQUITY,2885,RELIANCE-EQ,RELIANCE,,,\n"
        "NSE,OPTIDX,44123,NIFTY-10DEC2026-24500-CE,NIFTY 10 DEC 24500 CE,2026-12-10,24500,CE\n"
    )
    sample_json = json.dumps([
        {"token": "2885", "symbol": "RELIANCE-EQ", "name": "RELIANCE", "exch_seg": "NSE", "lotsize": "1"},
        {"token": "55109", "symbol": "NIFTY10DEC2624500CE", "name": "NIFTY", "exch_seg": "NFO", "instrumenttype": "OPTIDX", "expiry": "10DEC2026", "strike": "2450000", "lotsize": "75"},
    ])

    assert index_dhan_scrip_master_csv(sample_csv) >= 2
    assert index_angel_scrip_master_json(sample_json) >= 2

    with patch("app.engine.security_master.init_broker_scrip_masters", return_value=True):
        assert resolve_dhan_security_id("RELIANCE", exchange="NSE", segment="EQ") == "2885"
        assert resolve_dhan_security_id("NIFTY", segment="FNO", expiry="2026-12-10", strike=24500, option_type="CE") == "44123"

        angel_eq = resolve_angel_symbol_token("RELIANCE", exchange="NSE")
        assert angel_eq is not None and angel_eq["token"] == "2885" and angel_eq["symbol"] == "RELIANCE-EQ"
        angel_fno = resolve_angel_symbol_token("NIFTY", exchange="NFO", expiry="10DEC2026", strike=24500, option_type="CE")
        assert angel_fno is not None and angel_fno["token"] == "55109"

        # Adapters must automatically inject resolved securityId / symboltoken
        mock_http = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"orderId": "DHAN-FNO-1", "orderStatus": "TRANSIT", "status": True, "data": {"orderid": "ANG-FNO-1"}}
        mock_http.post.return_value = mock_resp

        with patch("app.brokers.dhan_adapter.get_broker_http_client", return_value=mock_http):
            dhan = DhanBrokerAdapter()
            dhan.place_order(
                {"access_token": "tok", "client_id": "cid"},
                {"stock_code": "NIFTY", "exchange_code": "NFO", "action": "buy", "order_type": "limit", "quantity": 75, "price": 120.0, "expiry": "2026-12-10", "strike": 24500, "option_type": "CE"},
            )
            sent_dhan = mock_http.post.call_args.kwargs["json"]
            assert sent_dhan["securityId"] == "44123"
            assert sent_dhan["exchangeSegment"] == "NSE_FNO"

            dhan.fetch_quote_depth({"access_token": "tok", "client_id": "cid"}, "RELIANCE", "NSE")
            depth_dhan = mock_http.post.call_args.kwargs["json"]
            assert depth_dhan["NSE_EQ"] == ["2885"]

        with patch("app.brokers.angel_adapter.get_broker_http_client", return_value=mock_http):
            angel = AngelBrokerAdapter()
            angel.place_order(
                {"session_token": "jwt", "api_key": "k"},
                {"stock_code": "NIFTY", "exchange_code": "NFO", "action": "buy", "order_type": "limit", "quantity": 75, "price": 120.0, "expiry": "10DEC2026", "strike": 24500, "option_type": "CE"},
            )
            sent_angel = mock_http.post.call_args.kwargs["json"]
            assert sent_angel["symboltoken"] == "55109"
            assert sent_angel["tradingsymbol"] == "NIFTY10DEC2624500CE"

            angel.fetch_quote_depth({"session_token": "jwt", "api_key": "k"}, "RELIANCE", "NSE")
            depth_angel = mock_http.post.call_args.kwargs["json"]
            assert depth_angel["exchangeTokens"]["NSE"] == ["2885"]


def test_live_option_chain_endpoint_and_strategy_basket_order():
    """Verifies GET /api/market/options/chain and POST /api/v1/orders/basket + SEBI SL-M ban."""
    fake_chain = {
        "symbol": "NIFTY",
        "spot_price": 24520.0,
        "expiry_date": "10-Dec-2026",
        "expiries": ["10-Dec-2026", "17-Dec-2026"],
        "pcr": 1.12,
        "max_pain_strike": 24500.0,
        "chain": [
            {"strike": 24500.0, "ce_ltp": 185.5, "ce_oi": 520000, "ce_iv": 13.8, "pe_ltp": 152.0, "pe_oi": 610000, "pe_iv": 14.2},
            {"strike": 24800.0, "ce_ltp": 64.0, "ce_oi": 780000, "ce_iv": 13.5, "pe_ltp": 340.0, "pe_oi": 190000, "pe_iv": 14.5},
        ],
    }

    uid = "basket-user-1"
    fake_db = _FakeSupabase({
        "profiles": [{"id": uid, "paper_cash_balance": 200000.0}],
        "paper_positions": [],
        "trade_orders": [],
    })
    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: uid
    client = TestClient(app)
    try:
        with patch("app.flow_tracker.fetch_nse_option_chain", return_value=fake_chain):
            r_chain = client.get("/api/market/options/chain?symbol=NIFTY")
            assert r_chain.status_code == 200
            c_body = r_chain.json()
            assert c_body["status"] == "success"
            assert c_body["pcr"] == 1.12
            assert len(c_body["chain"]) == 2

        # SEBI compliance: SL-M leg inside basket must be rejected cleanly with 422
        r_bad = client.post(
            "/api/v1/orders/basket",
            json={
                "user_id": uid,
                "is_paper": True,
                "legs": [{"symbol": "NIFTY", "exchange": "NFO", "action": "BUY", "order_type": "SL-M", "quantity": 75, "price": 100.0}],
            },
        )
        assert r_bad.status_code == 422

        # Valid 2-leg Bull Call Spread basket
        r_ok = client.post(
            "/api/v1/orders/basket",
            json={
                "user_id": uid,
                "is_paper": True,
                "strategy_name": "NIFTY Bull Call",
                "legs": [
                    {"symbol": "NIFTY", "exchange": "NFO", "action": "BUY", "order_type": "LIMIT", "quantity": 75, "price": 185.5, "strike": 24500.0, "option_type": "CE"},
                    {"symbol": "NIFTY", "exchange": "NFO", "action": "SELL", "order_type": "LIMIT", "quantity": 75, "price": 64.0, "strike": 24800.0, "option_type": "CE"},
                ],
            },
        )
        assert r_ok.status_code == 200, r_ok.text
        b_body = r_ok.json()
        assert b_body["status"] == "success"
        bid = b_body["basket_id"]
        assert len(b_body["legs"]) == 2
        assert all(o.get("basket_id") == bid for o in fake_db.store["trade_orders"])
    finally:
        app.dependency_overrides.clear()
