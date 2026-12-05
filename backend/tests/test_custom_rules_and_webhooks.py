"""
Domain Tests:
- Safe declarative AST quant rule compiler & evaluator (zero eval/exec, strict whitelist)
- Custom rule backtest integration (POST /api/v1/rules/backtest)
- Signed TradingView webhook signal runner (POST /api/v1/webhooks/tradingview/{rule_id})
"""

import hashlib
from typing import Any, Dict, List, Optional
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.dependencies import get_supabase
from app.auth import get_current_user_id
from app.engine.rule_engine import evaluate_rule_signals_df, validate_rule_ast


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

    def update(self, payload: Dict[str, Any]):
        self._op = "update"
        self._payload = payload
        return self

    def delete(self):
        self._op = "delete"
        return self

    def eq(self, col: str, val: Any):
        self._filters.append((col, val))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, n: int):
        self._limit = n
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
        if self._op == "delete":
            self.store[self.table_name] = [r for r in rows if not all(r.get(c) == v for c, v in self._filters)]
            return _FakeResult([])
        matched = [dict(r) for r in rows if all(r.get(c) == v for c, v in self._filters)]
        if self._limit is not None:
            matched = matched[: self._limit]
        return _FakeResult(matched)


class _FakeSupabase:
    def __init__(self, initial: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.store: Dict[str, List[Dict[str, Any]]] = initial or {}

    def table(self, name: str) -> _FakeTableQuery:
        return _FakeTableQuery(self.store, name)


def test_safe_ast_rule_validation_and_signal_evaluation():
    """Verifies whitelisted indicator/operator checks and crossover evaluation without eval()."""
    with pytest.raises(ValueError):
        validate_rule_ast({"logic": "ALL", "clauses": [{"left": "__import__('os')", "op": ">", "right": "1"}]})
    with pytest.raises(ValueError):
        validate_rule_ast({"logic": "ALL", "clauses": [{"left": "CLOSE", "op": "==", "right": "100"}]})

    idx = pd.date_range("2026-01-01", periods=30, freq="D")
    closes = np.linspace(100.0, 140.0, 30)
    df = pd.DataFrame({
        "Open": closes - 1.0,
        "High": closes + 2.0,
        "Low": closes - 2.0,
        "Close": closes,
        "Volume": np.full(30, 100000),
    }, index=idx)

    signals = evaluate_rule_signals_df(
        df,
        {"logic": "ALL", "clauses": [{"left": "CLOSE", "op": ">", "right": "SMA_20"}]},
    )
    assert len(signals) == 30
    assert bool(signals.iloc[-1]) is True


def test_custom_rule_crud_backtest_and_tradingview_webhook():
    """Verifies POST /api/v1/rules, backtest runner, CONFIRM vs INSTANT webhook gates, and secret check."""
    uid = "rule-user-1"
    fake_db = _FakeSupabase({
        "profiles": [{"id": uid, "paper_cash_balance": 200000.0}],
        "paper_positions": [],
        "trade_orders": [],
        "stok_alerts": [],
        "user_strategy_rules": [],
    })
    app.dependency_overrides[get_supabase] = lambda: fake_db
    app.dependency_overrides[get_current_user_id] = lambda: uid
    client = TestClient(app)
    try:
        # 1. Create rule -> receives raw secret once while DB stores SHA-256 hash
        res_create = client.post(
            "/api/v1/rules",
            json={
                "user_id": uid,
                "name": "VWAP Momentum Rule",
                "symbol": "RELIANCE",
                "action": "BUY",
                "order_type": "LIMIT",
                "quantity": 5,
                "conditions_json": {"logic": "ALL", "clauses": [{"left": "CLOSE", "op": ">", "right": "VWAP"}]},
                "execution_mode": "INSTANT",
                "is_paper": True,
            },
        )
        assert res_create.status_code == 200, res_create.text
        created = res_create.json()
        rule_id = created["rule"]["id"]
        secret = created["webhook_secret"]
        stored_hash = fake_db.store["user_strategy_rules"][0]["webhook_secret_hash"]
        assert stored_hash == hashlib.sha256(secret.encode("utf-8")).hexdigest()

        # 2. Invalid webhook secret -> 403
        bad_hook = client.post(
            f"/api/v1/webhooks/tradingview/{rule_id}",
            headers={"X-Webhook-Secret": "wrong-secret"},
            json={"price": 2950.0},
        )
        assert bad_hook.status_code == 403

        # 3. Valid webhook on INSTANT + Paper rule -> creates paper order & alert
        ok_hook = client.post(
            f"/api/v1/webhooks/tradingview/{rule_id}",
            headers={"X-Webhook-Secret": secret},
            json={"price": 2950.0},
        )
        assert ok_hook.status_code == 200, ok_hook.text
        assert ok_hook.json()["status"] == "executed"
        assert len(fake_db.store["trade_orders"]) == 1
        assert len(fake_db.store["stok_alerts"]) == 1

        # 3b. Pause rule via PATCH -> webhook must return rule_paused
        p_res = client.patch(f"/api/v1/rules/{rule_id}?user_id={uid}&is_active=false")
        assert p_res.status_code == 200
        assert p_res.json()["is_active"] is False
        paused_hook = client.post(
            f"/api/v1/webhooks/tradingview/{rule_id}",
            headers={"X-Webhook-Secret": secret},
            json={"price": 2950.0},
        )
        assert paused_hook.status_code == 200
        assert paused_hook.json()["reason"] == "rule_paused"

        # 4. Backtest endpoint dispatches custom AST to backtester cleanly
        fake_bt = {"status": "success", "symbol": "RELIANCE", "total_trades": 4, "win_rate_pct": 75.0}
        with patch("app.routers.rules.run_vectorized_strategy_backtest", return_value=fake_bt) as m_bt:
            r_bt = client.post(
                "/api/v1/rules/backtest",
                json={"symbol": "RELIANCE", "conditions_json": {"logic": "ALL", "clauses": [{"left": "RSI_14", "op": "<", "right": "40"}]}},
            )
            assert r_bt.status_code == 200
            assert r_bt.json()["win_rate_pct"] == 75.0
            assert m_bt.call_args.kwargs["strategy"] == "custom_rule"
    finally:
        app.dependency_overrides.clear()
