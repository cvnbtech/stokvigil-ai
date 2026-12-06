import json
import struct
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from pydantic import ValidationError
from starlette.requests import Request

from app.accuracy_verifier import verify_single_alert
from app.backtester import (
    calculate_indian_market_friction,
    run_portfolio_walk_forward_backtest,
)
from app.brokers.angel_adapter import AngelBrokerAdapter
from app.brokers.dhan_adapter import DhanBrokerAdapter
from app.brokers.icici_adapter import IciciBrokerAdapter
from app.brokers.registry import build_broker_creds_payload
from app.brokers.zerodha_adapter import ZerodhaBrokerAdapter
from app.config import Settings
from app.core.rate_limiter import _extract_client_ip
from app.engine.deterministic import compute_deterministic_confluence
from app.engine.oms_trailing_engine import compute_portfolio_heat, compute_ratcheted_sl_l
from app.engine.options_analytics import (
    black_scholes_greeks,
    resolve_option_lot_size,
    solve_implied_volatility,
)
from app.engine.paper_trading import (
    DEFAULT_PAPER_CASH,
    _compute_leg_friction,
    execute_paper_order,
)
from app.engine.tick_strategy_evaluator import (
    _TICK_EVAL_COOLDOWN,
    evaluate_paper_triggers_on_tick,
)
from app.flow_tracker import _OPTION_CHAIN_CACHE, fetch_nse_option_chain
from app.routers.orders import _activate_pending_oco_bracket, _create_oco_bracket_legs, _reconcile_oco_partner
from app.schemas.orders import BasketLegOrder, PlaceOrderRequest
from app.vault import CryptoVault, _TEST_FALLBACK_KEY
from tests.test_oms_paper_and_portfolio_backtester import _FakeSupabase


def test_accuracy_verifier_prevents_same_day_lookback_bias():
    now_iso = datetime.now(timezone.utc).isoformat()
    dates = pd.date_range(end=datetime.now(timezone.utc) - timedelta(days=1), periods=10, freq="D")
    df = pd.DataFrame(
        {
            "Open": [100.0] * 10,
            "High": [120.0] * 10,
            "Low": [95.0] * 10,
            "Close": [110.0] * 10,
        },
        index=dates,
    )
    res = verify_single_alert(
        {
            "id": "a1",
            "symbol": "RELIANCE",
            "created_at": now_iso,
            "metrics_snapshot": {"entry_price": 100.0, "target_1": 115.0, "stop_loss": 90.0},
        },
        df,
    )
    assert res["outcome"] == "PENDING_CANDLE_DATA"


def test_max_pain_chooses_minimum_writer_payout_strike():
    # Heavy OI at 24000 CE and 24000 PE -> settlement at 24000 minimizes writer payout
    _OPTION_CHAIN_CACHE.clear()
    raw_chain = {
        "records": {
            "expiryDates": ["27-Mar-2026"],
            "underlyingValue": 24000.0,
            "data": [
                {"expiryDate": "27-Mar-2026", "strikePrice": 23800, "CE": {"openInterest": 10}, "PE": {"openInterest": 10}},
                {"expiryDate": "27-Mar-2026", "strikePrice": 24000, "CE": {"openInterest": 50000}, "PE": {"openInterest": 50000}},
                {"expiryDate": "27-Mar-2026", "strikePrice": 24200, "CE": {"openInterest": 10}, "PE": {"openInterest": 10}},
            ],
        }
    }
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = raw_chain
    mock_sess = MagicMock()
    mock_sess.get.return_value = mock_resp
    with patch("app.flow_tracker._get_nse_session", return_value=mock_sess):
        res = fetch_nse_option_chain("NIFTY")
    assert res is not None
    assert res["max_pain_strike"] == 24000.0


def test_options_iv_solver_and_dynamic_lot_size():
    bsm = black_scholes_greeks(spot=24000.0, strike=24000.0, days_to_expiry=14.0, iv_pct=18.5, option_type="CE")
    solved_iv = solve_implied_volatility(
        market_price=bsm["theoretical_price"],
        spot=24000.0,
        strike=24000.0,
        days_to_expiry=14.0,
        option_type="CE",
    )
    assert solved_iv is not None
    assert abs(solved_iv - 18.5) < 0.1

    from app.engine import security_master as sm
    sm._FNO_LOT_SIZES["NIFTY"] = 65
    from app.engine import options_analytics as oa
    oa._DYNAMIC_LOT_CACHE.pop("NIFTY", None)
    assert resolve_option_lot_size("NIFTY") == 65


def test_news_polarity_prevents_negative_earnings_crash_bullish_score():
    tech = {
        "current_price": 106.0,
        "rsi_14": 55.0,
        "ema_20": 104.0,
        "ema_50": 102.0,
        "ema_200": 95.0,
        "atr_14": 2.0,
        "vwap": 105.0,
        "volume_multiple": 1.2,
    }
    res = compute_deterministic_confluence(
        symbol="TESTSTOCK",
        technicals=tech,
        flow_data={},
        macro_data={"india_vix": 14.0, "nifty_trend": "BULLISH"},
        forensics={},
        financials={},
        news_items=[{"title": "TESTSTOCK Q3 net profit crashes 60% amid margin collapse"}],
    )
    assert res.get("catalyst_category") != "EARNINGS_BEAT"
    assert res.get("confluence_score", 0) < 82


def test_backtester_friction_and_portfolio_concurrency():
    fr = calculate_indian_market_friction(1000.0, 1000.0, 10, is_delivery=True)
    assert fr["dp_charges"] == 15.93
    assert fr["exchange_charges"] == round(20000.0 * 0.0000307, 2)

    dates = pd.date_range("2026-01-01", periods=90, freq="B")
    base = [100.0 + (i % 10) * 1.5 for i in range(90)]
    mock_df = pd.DataFrame(
        {
            "Open": base,
            "High": [x + 2.5 for x in base],
            "Low": [x - 2.0 for x in base],
            "Close": [x + 1.0 for x in base],
            "Volume": [1500000] * 90,
        },
        index=dates,
    )
    mock_ticker = MagicMock()
    mock_ticker.history.return_value = mock_df
    with patch("app.backtester.yf.Ticker", return_value=mock_ticker):
        res = run_portfolio_walk_forward_backtest(
            symbols=["INFY", "TCS", "RELIANCE", "SBIN"],
            period="1y",
            interval="1d",
            initial_capital=100000.0,
            max_concurrent_positions=2,
            walk_forward_splits=3,
        )
    assert res["status"] == "success"
    assert len(res["walk_forward_folds"]) == 3


def test_paper_trading_resting_limit_delivery_short_block_and_oco_target():
    fake_db = _FakeSupabase()
    _TICK_EVAL_COOLDOWN.clear()

    # Non-marketable BUY LIMIT at 900 when LTP is 1000 must rest as OPEN
    with patch("app.engine.paper_trading._resolve_live_paper_price", return_value=1000.0):
        rest_res = execute_paper_order(
            db=fake_db,
            user_id="u1",
            symbol="RELIANCE",
            exchange="NSE",
            action="BUY",
            order_type="LIMIT",
            product="cash",
            quantity=10,
            price=900.0,
        )
    assert rest_res["status"] == "success"
    assert rest_res["order_status"] == "OPEN"
    assert fake_db.store["profiles"][0]["paper_cash_balance"] == DEFAULT_PAPER_CASH

    # Delivery SELL without holdings must be rejected
    with patch("app.engine.paper_trading._resolve_live_paper_price", return_value=1000.0):
        short_cash = execute_paper_order(
            db=fake_db,
            user_id="u1",
            symbol="RELIANCE",
            exchange="NSE",
            action="SELL",
            order_type="MARKET",
            product="cash",
            quantity=5,
            price=1000.0,
        )
    assert short_cash["status"] == "error"

    # Tick dropping to 900 fills resting BUY LIMIT
    with patch("app.engine.paper_trading._resolve_live_paper_price", return_value=900.0):
        fills = evaluate_paper_triggers_on_tick(fake_db, "RELIANCE", 900.0)
    assert fills == 1
    assert fake_db.store["paper_positions"][0]["quantity"] == 10

    # Leg-specific friction: BUY has stamp duty, SELL has DP charges
    buy_f = _compute_leg_friction(1000.0, 10, "BUY", "cash")
    sell_f = _compute_leg_friction(1000.0, 10, "SELL", "cash")
    assert sell_f > buy_f


def test_oms_short_ratchet_and_market_heat_check():
    r = compute_ratcheted_sl_l(current_ltp=950.0, current_trigger=990.0, atr=10.0, action="BUY", is_fno=True)
    assert r is not None
    assert r["trigger_price"] < 990.0
    assert r["price"] >= r["trigger_price"]

    fake_db = _FakeSupabase()
    fake_db.store["profiles"][0]["max_portfolio_heat_pct"] = 1.0
    fake_db.store["profiles"][0]["trading_capital_inr"] = 100000.0
    with patch("app.market_cache.market_cache.get_stock", return_value={"current_price": 5000.0}):
        heat = compute_portfolio_heat(
            fake_db,
            "user-1",
            candidate_order={"symbol": "INFY", "action": "BUY", "quantity": 50, "entry_price": 0.0},
        )
    assert heat["breached"] is True


def test_order_schemas_and_deferred_oco_lifecycle():
    # Allow .NS suffix & reject inverted SL-L
    req = PlaceOrderRequest(user_id="u1", symbol="RELIANCE.NS", action="BUY", order_type="MARKET", quantity=1)
    assert req.symbol == "RELIANCE.NS"

    with pytest.raises(ValidationError):
        PlaceOrderRequest(user_id="u1", symbol="TCS", action="SELL", order_type="SL-L", quantity=1, price=105.0, trigger_price=100.0)

    with pytest.raises(ValidationError):
        BasketLegOrder(symbol="NIFTY", exchange="NFO", action="SELL", order_type="SL-L", quantity=75, price=120.0, trigger_price=110.0)

    # Deferred OCO legs stay PENDING_ENTRY when parent is OPEN, then activate on fill
    fake_db = _FakeSupabase()
    parent_id = "parent-1"
    fake_db.store["trade_orders"].append({"id": parent_id, "user_id": "u1", "symbol": "TCS", "exchange": "NSE", "is_paper": True, "status": "OPEN"})
    oco = _create_oco_bracket_legs(
        db=fake_db,
        user_id="u1",
        parent_order_id=parent_id,
        symbol="TCS",
        exchange="NSE",
        entry_action="BUY",
        product="cash",
        quantity=5,
        target_price=4000.0,
        stop_loss_price=3800.0,
        is_paper=True,
        parent_status="OPEN",
    )
    assert oco["deferred_until_fill"] is True
    legs = [o for o in fake_db.store["trade_orders"] if o.get("parent_order_id") == parent_id]
    assert all(l["status"] == "PENDING_ENTRY" for l in legs)

    act_count = _activate_pending_oco_bracket(fake_db, fake_db.store["trade_orders"][0])
    assert act_count == 2

    # _reconcile_oco_partner must NOT mark CANCELLED if live cancel fails
    live_tgt = {"id": "lt1", "user_id": "u1", "is_paper": False, "broker_order_id": "BRK1", "status": "OPEN", "symbol": "TCS", "exchange": "NSE", "oco_partner_order_id": "ls1"}
    live_sl = {"id": "ls1", "user_id": "u1", "is_paper": False, "broker_order_id": "BRK2", "status": "TRIGGER_PENDING", "symbol": "TCS", "exchange": "NSE", "oco_partner_order_id": "lt1"}
    fake_db.store["trade_orders"].extend([live_tgt, live_sl])
    mock_adapter = MagicMock()
    mock_adapter.cancel_order.return_value = {"status": "error", "message": "Network down"}
    with patch("app.routers.orders._load_user_broker_context", return_value=(mock_adapter, {}, "icici")):
        assert _reconcile_oco_partner(fake_db, live_tgt) is False
    assert live_sl["status"] == "TRIGGER_PENDING"


def test_broker_fno_mappings_binary_ws_and_security_gates():
    # Dhan NSE_FNO -> MARGIN
    dhan = DhanBrokerAdapter()
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = {"orderId": "D1", "orderStatus": "TRANSIT"}
    mock_cli = MagicMock()
    mock_cli.post.return_value = mock_resp
    with patch("app.brokers.dhan_adapter.get_broker_http_client", return_value=mock_cli):
        dhan.place_order({"session_token": "t", "client_id": "1"}, {"stock_code": "NIFTY", "exchange_code": "NFO", "product": "cash", "order_type": "LIMIT", "price": 100, "quantity": 75})
    assert mock_cli.post.call_args.kwargs["json"]["productType"] == "MARGIN"

    # Angel NFO -> CARRYFORWARD & JSON creds bundle
    angel = AngelBrokerAdapter()
    with patch("app.brokers.angel_adapter.get_broker_http_client", return_value=mock_cli):
        mock_resp.json.return_value = {"status": True, "data": {"orderid": "A1"}}
        angel.place_order({"session_token": "jwt", "api_key": "k"}, {"stock_code": "NIFTY", "exchange_code": "NFO", "product": "cash", "order_type": "LIMIT", "price": 100, "quantity": 75})
    assert mock_cli.post.call_args.kwargs["json"]["producttype"] == "CARRYFORWARD"

    bundle = build_broker_creds_payload("angelone", "jwt", json.dumps({"client_code": "C1", "api_key": "K1", "feed_token": "F1"}))
    assert bundle["client_code"] == "C1" and bundle["api_key"] == "K1" and bundle["feed_token"] == "F1"

    # Angel binary packet decoding
    pkt = bytearray(51)
    pkt[0] = 1
    pkt[2:7] = b"1594\x00"
    struct.pack_into("<q", pkt, 43, 145025)
    parsed_angel = angel._parse_angel_binary_packet(bytes(pkt))
    assert parsed_angel["last"] == 1450.25

    # Zerodha NFO margin -> MIS
    zerodha = ZerodhaBrokerAdapter()
    with patch("app.brokers.zerodha_adapter.get_broker_http_client", return_value=mock_cli):
        mock_resp.json.return_value = {"status": "success", "data": {"order_id": "Z1"}}
        zerodha.place_order({"session_token": "ztok", "api_key": "zk"}, {"stock_code": "NIFTY", "exchange_code": "NFO", "product": "margin", "order_type": "LIMIT", "price": 100, "quantity": 75})
    assert mock_cli.post.call_args.kwargs["data"]["product"] == "MIS"

    # ICICI SL-M ban
    icici = IciciBrokerAdapter()
    with pytest.raises(ValueError, match="SEBI COMPLIANCE VIOLATION"):
        icici.place_order({"session_token": "t"}, {"stock_code": "TCS", "order_type": "SL-M", "quantity": 1})

    # Production vault & XFF rate limiter
    s = Settings(ENVIRONMENT="prod", ENCRYPTION_KEY=_TEST_FALLBACK_KEY, ALLOWED_ORIGINS="")
    assert s.is_production is True
    assert s.allowed_origins_list == []
    with patch("app.vault.settings", s):
        with pytest.raises(RuntimeError):
            CryptoVault()

    from cryptography.fernet import Fernet
    s_real = Settings(ENVIRONMENT="prod", ENCRYPTION_KEY=Fernet.generate_key().decode())
    with patch("app.vault.settings", s_real):
        v = CryptoVault()
        with pytest.raises(ValueError, match="untrusted"):
            v.decrypt("cGxhaW50ZXh0X3Rva2Vu")  # base64("plaintext_token") must fail in prod

    scope = {"type": "http", "client": ("10.0.0.1", 1234), "headers": [(b"x-forwarded-for", b"1.2.3.4, 198.51.100.9, 10.0.0.2")]}
    req = Request(scope)
    assert _extract_client_ip(req) == "198.51.100.9"


def test_postback_hmac_replay_and_terminal_guard():
    import hashlib
    import hmac as _hmac
    from fastapi.testclient import TestClient
    from app.core.dependencies import get_supabase
    from app.main import app

    fake_db = _FakeSupabase()
    fake_db.store["trade_orders"].append({
        "id": "ord-pb-1",
        "user_id": "user-1",
        "broker_id": "icici",
        "broker_order_id": "PB123",
        "symbol": "TCS",
        "exchange": "NSE",
        "action": "BUY",
        "order_type": "LIMIT",
        "price": 3500.0,
        "quantity": 2,
        "status": "OPEN",
        "is_paper": False,
    })

    app.dependency_overrides[get_supabase] = lambda: fake_db
    client = TestClient(app)
    body_bytes = json.dumps({"order_id": "PB123", "status": "COMPLETE", "average_price": 3501.0}).encode()
    try:
        with patch("app.routers.orders.settings") as mock_set:
            mock_set.BROKER_POSTBACK_SECRET = "pb_secret_123"
            mock_set.ENVIRONMENT = "development"
            # Missing signature -> 403
            r_bad = client.post("/api/brokers/icici/postback", content=body_bytes, headers={"Content-Type": "application/json"})
            assert r_bad.status_code == 403

            # Valid HMAC signature -> processed
            sig = _hmac.new(b"pb_secret_123", body_bytes, hashlib.sha256).hexdigest()
            r_ok = client.post(
                "/api/brokers/icici/postback",
                content=body_bytes,
                headers={"Content-Type": "application/json", "X-Postback-Signature": f"sha256={sig}"},
            )
            assert r_ok.status_code == 200
            assert r_ok.json()["order_status"] == "FILLED"

            # Replay same postback -> ignored duplicate
            r_dup = client.post(
                "/api/brokers/icici/postback",
                content=body_bytes,
                headers={"Content-Type": "application/json", "X-Postback-Signature": sig},
            )
            assert r_dup.status_code == 200
            assert r_dup.json()["reason"] == "duplicate_postback"
    finally:
        app.dependency_overrides.pop(get_supabase, None)
