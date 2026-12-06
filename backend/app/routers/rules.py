"""
StokVigil AI — Custom Quant Strategy Rule Builder & TradingView Webhook Signal Runner.
Enforces zero-eval JSON AST evaluation, InitPlan user isolation, and safe webhook HMAC/secret checks.
"""

import hashlib
import hmac
import logging
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from supabase import Client

from app.auth import get_current_user_id, verify_user_access
from app.backtester import run_vectorized_strategy_backtest
from app.core.dependencies import get_supabase
from app.core.rate_limiter import check_rate_limit
from app.engine.paper_trading import execute_paper_order
from app.engine.rule_engine import validate_rule_ast
from app.schemas.market import CreateCustomRuleRequest, CustomRuleBacktestRequest

logger = logging.getLogger("stokvigil.routers.rules")
router = APIRouter(tags=["rules"])

_WEBHOOK_REPLAY_CACHE: Dict[str, float] = {}
_WEBHOOK_REPLAY_LOCK = threading.Lock()
_WEBHOOK_REPLAY_TTL = 60.0
_WEBHOOK_REPLAY_MAX_SIZE = 5000


def _hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


@router.get("/api/v1/rules")
def list_custom_rules(
    user_id: str = Query(...),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    verify_user_access(user_id, auth_user_id)
    try:
        res = (
            db.table("user_strategy_rules")
            .select("id, user_id, name, symbol, exchange, action, order_type, quantity, product, conditions_json, execution_mode, is_paper, is_active, last_triggered_at, created_at")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(50)
            .execute()
        )
        return {"status": "success", "rules": getattr(res, "data", None) or []}
    except Exception as e:
        logger.debug(f"Custom rules fetch note: {e}")
        return {"status": "success", "rules": []}


@router.post("/api/v1/rules")
def create_custom_rule(
    req: CreateCustomRuleRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    verify_user_access(req.user_id, auth_user_id)
    try:
        clean_ast = validate_rule_ast(req.conditions_json)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    ot = req.order_type.upper()
    if ot in ("SL-M", "STOPLOSS_MARKET"):
        raise HTTPException(status_code=400, detail="SEBI COMPLIANCE: SL-M orders are banned.")

    raw_secret = f"sv_{secrets.token_urlsafe(24)}"
    rule_id = str(uuid4())
    clean_sym = req.symbol.upper().replace(".NS", "").replace(".BO", "").strip()

    row = {
        "id": rule_id,
        "user_id": req.user_id,
        "name": req.name.strip(),
        "symbol": clean_sym,
        "exchange": req.exchange.upper(),
        "action": req.action.upper(),
        "order_type": ot,
        "quantity": req.quantity,
        "product": req.product.lower(),
        "conditions_json": clean_ast,
        "webhook_secret_hash": _hash_secret(raw_secret),
        "execution_mode": req.execution_mode.upper(),
        "is_paper": bool(req.is_paper),
        "is_active": True,
    }
    try:
        db.table("user_strategy_rules").insert(row).execute()
    except Exception as e:
        logger.error(f"Error inserting custom rule: {e}")
        raise HTTPException(status_code=500, detail="Unable to persist custom rule.")

    return {
        "status": "success",
        "rule": {k: v for k, v in row.items() if k != "webhook_secret_hash"},
        "webhook_secret": raw_secret,
        "webhook_path": f"/api/v1/webhooks/tradingview/{rule_id}",
    }


@router.patch("/api/v1/rules/{rule_id}")
def toggle_custom_rule(
    rule_id: str,
    user_id: str = Query(...),
    is_active: bool = Query(...),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    verify_user_access(user_id, auth_user_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    db.table("user_strategy_rules").update({
        "is_active": bool(is_active),
        "updated_at": now_iso,
    }).eq("id", rule_id).eq("user_id", user_id).execute()
    return {"status": "success", "rule_id": rule_id, "is_active": bool(is_active)}


@router.delete("/api/v1/rules/{rule_id}")
def delete_custom_rule(
    rule_id: str,
    user_id: str = Query(...),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    verify_user_access(user_id, auth_user_id)
    db.table("user_strategy_rules").delete().eq("id", rule_id).eq("user_id", user_id).execute()
    return {"status": "success", "deleted_rule_id": rule_id}


@router.post("/api/v1/rules/backtest", dependencies=[Depends(check_rate_limit)])
def backtest_custom_rule(
    req: CustomRuleBacktestRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
):
    if not auth_user_id:
        raise HTTPException(status_code=401, detail="Authentication required.")
    try:
        clean_ast = validate_rule_ast(req.conditions_json)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    result = run_vectorized_strategy_backtest(
        symbol=req.symbol.strip().upper(),
        period=req.period or "1y",
        interval=req.interval or "1d",
        strategy="custom_rule",
        initial_capital=req.capital or 200000.0,
        risk_budget=req.risk_budget or 2000.0,
        slippage_bps=req.slippage_bps or 5.0,
        custom_conditions=clean_ast,
    )
    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("message", "Backtest data unavailable"))
    return result


@router.post("/api/v1/webhooks/tradingview/{rule_id}", dependencies=[Depends(check_rate_limit)])
async def receive_tradingview_webhook(
    rule_id: str,
    request: Request,
    x_webhook_secret: Optional[str] = Header(None, alias="X-Webhook-Secret"),
    db: Client = Depends(get_supabase),
):
    """
    Receives authenticated external TradingView/JSON signal webhooks for a user_strategy_rule.
    Enforces constant-time secret verification, CONFIRM vs INSTANT safety gate, and SEBI SL-L compliance.
    """
    try:
        raw_body: Any = await request.json()
    except Exception:
        raw_body = {}
    if not isinstance(raw_body, dict):
        raise HTTPException(status_code=400, detail="Webhook payload must be a JSON object.")
    payload: Dict[str, Any] = raw_body

    provided_secret = (x_webhook_secret or str(payload.get("secret") or "")).strip()
    if not provided_secret:
        raise HTTPException(status_code=401, detail="Missing webhook secret.")

    res = db.table("user_strategy_rules").select("*").eq("id", rule_id).execute()
    rows = getattr(res, "data", None) or []
    if not rows:
        raise HTTPException(status_code=404, detail="Strategy rule not found.")
    rule = rows[0]

    expected_hash = str(rule.get("webhook_secret_hash") or "")
    if not expected_hash or not hmac.compare_digest(_hash_secret(provided_secret), expected_hash):
        raise HTTPException(status_code=403, detail="Invalid webhook secret.")

    if not rule.get("is_active", True):
        return {"status": "ignored", "reason": "rule_paused", "rule_id": rule_id}

    sym = str(payload.get("symbol") or rule.get("symbol") or "").upper().replace(".NS", "").replace(".BO", "").strip()
    if not sym or len(sym) > 25:
        raise HTTPException(status_code=400, detail="Invalid symbol in webhook payload.")
    act = str(payload.get("action") or rule.get("action") or "BUY").upper().strip()
    if act not in ("BUY", "SELL"):
        raise HTTPException(status_code=400, detail="Webhook action must be BUY or SELL.")
    try:
        qty = int(payload.get("quantity") if payload.get("quantity") is not None else (rule.get("quantity") or 1))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Webhook quantity must be a positive integer.")
    if qty <= 0 or qty > 100000:
        raise HTTPException(status_code=400, detail="Webhook quantity must be between 1 and 100000.")

    ot = str(payload.get("order_type") or rule.get("order_type") or "LIMIT").upper()
    if ot in ("SL-M", "STOPLOSS_MARKET"):
        raise HTTPException(status_code=400, detail="SEBI COMPLIANCE: SL-M webhook orders rejected.")
    if ot not in ("MARKET", "LIMIT", "SL-L", "SL", "STOPLOSS", "STOPLOSS_LIMIT"):
        raise HTTPException(status_code=400, detail="Unsupported order_type in webhook payload.")

    replay_key = f"{rule_id}:{sym}:{act}:{qty}"
    now_ts = time.time()
    with _WEBHOOK_REPLAY_LOCK:
        expired = [k for k, ts in _WEBHOOK_REPLAY_CACHE.items() if (now_ts - ts) >= _WEBHOOK_REPLAY_TTL]
        for k in expired:
            _WEBHOOK_REPLAY_CACHE.pop(k, None)
        if len(_WEBHOOK_REPLAY_CACHE) >= _WEBHOOK_REPLAY_MAX_SIZE:
            oldest = sorted(_WEBHOOK_REPLAY_CACHE.items(), key=lambda item: item[1])[:1000]
            for ok, _ in oldest:
                _WEBHOOK_REPLAY_CACHE.pop(ok, None)
        if replay_key in _WEBHOOK_REPLAY_CACHE:
            return {"status": "ignored", "reason": "duplicate_replay_window", "rule_id": rule_id}
        _WEBHOOK_REPLAY_CACHE[replay_key] = now_ts

    from app.schemas.orders import snap_to_exchange_tick
    raw_px = float(payload.get("price") or 0.0)
    if raw_px <= 0:
        from app.market_cache import market_cache
        pack = market_cache.get_stock(sym) or {}
        raw_px = float(pack.get("current_price") or 0.0)
    ref_price = snap_to_exchange_tick(raw_px, dynamic=True) if raw_px > 0 else 0.0

    now_iso = datetime.now(timezone.utc).isoformat()
    db.table("user_strategy_rules").update({"last_triggered_at": now_iso, "updated_at": now_iso}).eq("id", rule_id).execute()

    exec_mode = str(rule.get("execution_mode") or "CONFIRM").upper()
    user_id = str(rule["user_id"])

    # Log signal event cleanly in stok_alerts matching Postgres schema
    try:
        db.table("stok_alerts").insert({
            "user_id": user_id,
            "symbol": sym,
            "alert_title": f"Webhook Signal: {rule.get('name')} ({act} {sym})",
            "catalyst_type": "CUSTOM_RULE_WEBHOOK",
            "impact_score": 85,
            "factual_reasons": [f"Triggered {rule.get('name')} via TradingView webhook ({exec_mode})."],
            "metrics_snapshot": {"price": ref_price, "action": act, "quantity": qty, "rule_id": rule_id, "action_bias": "BUY_WATCH" if act == "BUY" else "SELL_WATCH"},
        }).execute()
    except Exception:
        pass

    if exec_mode != "INSTANT" or not rule.get("is_paper", True):
        return {
            "status": "staged_for_confirmation",
            "rule_id": rule_id,
            "symbol": sym,
            "action": act,
            "quantity": qty,
            "price": ref_price,
            "execution_mode": exec_mode,
        }

    # Automated instant Paper Sandbox fill respecting 0.05/0.01 rounding & risk caps
    if ref_price <= 0:
        return {"status": "staged_for_confirmation", "reason": "missing_reference_price", "rule_id": rule_id}

    from app.engine.oms_trailing_engine import _check_daily_loss_cap, compute_portfolio_heat
    if not _check_daily_loss_cap(db, user_id):
        raise HTTPException(status_code=403, detail="Configured max_daily_loss_inr limit breached for today.")
    heat_check = compute_portfolio_heat(
        db=db,
        user_id=user_id,
        candidate_order={"symbol": sym, "action": act, "quantity": qty, "entry_price": ref_price},
    )
    if heat_check.get("breached"):
        raise HTTPException(status_code=403, detail="Order blocked by Portfolio Heat Cap.")

    paper_res = execute_paper_order(
        db=db,
        user_id=user_id,
        symbol=sym,
        exchange=str(rule.get("exchange") or "NSE").upper(),
        action=act,
        order_type="MARKET" if ot == "MARKET" else "LIMIT",
        product=str(rule.get("product") or "cash").lower(),
        quantity=qty,
        price=ref_price,
    )
    return {"status": "executed", "rule_id": rule_id, "order": paper_res}
