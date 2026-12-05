"""
StokVigil AI — Server-Side OMS Trailing SL-L Ratchet Engine (Phase C.2).
Continuously evaluates active SL-L protective orders with auto_trail_sl=TRUE against live ticks
and ratchets stop-loss trigger & limit prices upward (never downward) using tick snapping and
daily loss caps. Strictly enforces SL-L (SL-M banned under SEBI rules).
"""

import logging
import time
from datetime import date, datetime, timezone
from typing import Dict, Any, Optional, List

from app.brokers import get_broker
from app.config import settings
from app.schemas.orders import snap_to_exchange_tick
from app.vault import vault

logger = logging.getLogger("stokvigil.engine.oms_trailing")

_TRAILING_COOLDOWN: Dict[str, float] = {}
_TRAILING_COOLDOWN_SECONDS = 30.0


def compute_ratcheted_sl_l(
    current_ltp: float,
    current_trigger: float,
    atr: float,
    action: str = "SELL",
    trail_multiplier: float = 1.5,
) -> Optional[Dict[str, float]]:
    """
    Computes an improved protective SL-L trigger and limit price.
    For a protective SELL stop on a long position:
    - Candidate trigger = current_ltp - (trail_multiplier * atr)
    - Must move STRICTLY UPWARD above current_trigger by >= 1 exchange tick.
    - Limit execution price = candidate_trigger - (2 ticks / 0.1% buffer) for fill assurance.
    """
    if current_ltp <= 0 or atr <= 0:
        return None

    act = action.upper()
    if act == "SELL":
        candidate_trig = snap_to_exchange_tick(current_ltp - (trail_multiplier * atr), dynamic=True)
        min_step = 0.05 if candidate_trig >= 250.0 else 0.01
        if candidate_trig <= (current_trigger + min_step):
            return None
        buffer = max(min_step * 2, round(candidate_trig * 0.001, 2))
        candidate_limit = snap_to_exchange_tick(max(min_step, candidate_trig - buffer), dynamic=True)
        return {"trigger_price": candidate_trig, "price": candidate_limit}
    return None


def _check_daily_loss_cap(db: Any, user_id: str) -> bool:
    """Returns True if user has not breached their configured max_daily_loss_inr."""
    try:
        prof = db.table("profiles").select("max_daily_loss_inr").eq("id", user_id).execute()
        rows = getattr(prof, "data", None) or []
        if not rows or rows[0].get("max_daily_loss_inr") is None:
            return True
        max_loss = float(rows[0]["max_daily_loss_inr"])
        if max_loss <= 0:
            return True

        today_iso = str(date.today())
        pos_res = db.table("paper_positions").select("realized_pnl, updated_at").eq("user_id", user_id).execute()
        realized_today = sum(
            float(r.get("realized_pnl") or 0.0)
            for r in (getattr(pos_res, "data", None) or [])
            if str(r.get("updated_at") or "").startswith(today_iso)
        )
        return realized_today > -abs(max_loss)
    except Exception:
        return True


def evaluate_trailing_sl_ratchets(
    db: Any,
    symbol: str,
    ltp: float,
    atr: float,
) -> int:
    """
    Checks active TRIGGER_PENDING/OPEN SL-L orders with auto_trail_sl=TRUE for `symbol`
    and ratchets protective stop-loss levels upward via the broker adapter (or paper ledger).
    Returns number of orders ratcheted.
    """
    if not db or ltp <= 0 or atr <= 0:
        return 0

    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    now = time.time()
    ratcheted_count = 0

    try:
        res = (
            db.table("trade_orders")
            .select("*")
            .eq("symbol", clean_sym)
            .eq("auto_trail_sl", True)
            .eq("order_type", "SL-L")
            .in_("status", ["OPEN", "TRIGGER_PENDING"])
            .execute()
        )
        orders: List[Dict[str, Any]] = getattr(res, "data", None) or []
    except Exception as e:
        logger.debug(f"Trailing SL order query note for {clean_sym}: {e}")
        return 0

    for order in orders:
        order_id = str(order.get("id") or "")
        user_id = str(order.get("user_id") or "")
        if not order_id or not user_id:
            continue

        if (now - _TRAILING_COOLDOWN.get(order_id, 0.0)) < _TRAILING_COOLDOWN_SECONDS:
            continue

        if not _check_daily_loss_cap(db, user_id):
            continue

        curr_trig = float(order.get("trigger_price") or 0.0)
        rule = order.get("trailing_sl_rule") or {}
        mult = float(rule.get("atr_multiplier") or 1.5)
        ratchet = compute_ratcheted_sl_l(
            current_ltp=ltp,
            current_trigger=curr_trig,
            atr=atr,
            action=str(order.get("action") or "SELL"),
            trail_multiplier=mult,
        )
        if not ratchet:
            continue

        _TRAILING_COOLDOWN[order_id] = now

        if order.get("is_paper"):
            try:
                db.table("trade_orders").update({
                    "trigger_price": ratchet["trigger_price"],
                    "price": ratchet["price"],
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", order_id).execute()
                ratcheted_count += 1
            except Exception as pe:
                logger.debug(f"Paper SL-L ratchet update note: {pe}")
            continue

        # Live broker order modification
        try:
            cred_res = db.table("user_credentials").select(
                "broker_id, encrypted_session_token, encrypted_app_key, token_date"
            ).eq("user_id", user_id).execute()
            if not cred_res.data:
                continue
            cred = cred_res.data[0]
            if str(cred.get("token_date") or "") != str(date.today()):
                continue

            b_id = cred.get("broker_id") or order.get("broker_id") or "icici"
            adapter = get_broker(b_id)
            raw_tok = cred.get("encrypted_session_token")
            raw_app = cred.get("encrypted_app_key")
            dec_tok = vault.decrypt(raw_tok) if raw_tok else ""
            dec_app = vault.decrypt(raw_app) if raw_app else ""
            creds_payload = {
                "app_key": dec_app or (settings.ICICI_MASTER_APP_KEY or ""),
                "secret_key": settings.ICICI_MASTER_SECRET_KEY or "",
                "session_token": dec_tok,
                "access_token": dec_tok,
                "client_id": dec_app,
            }
            broker_oid = str(order.get("broker_order_id") or "")
            if not broker_oid:
                continue

            mod_res = adapter.modify_order(
                creds_payload,
                broker_oid,
                {
                    "exchange_code": order.get("exchange", "NSE"),
                    "order_type": "stoploss",
                    "stoploss": ratchet["trigger_price"],
                    "price": ratchet["price"],
                    "quantity": int(order.get("quantity") or 1),
                    "product": order.get("product", "cash"),
                    "stock_code": clean_sym,
                },
            )
            if mod_res.get("status") == "success":
                db.table("trade_orders").update({
                    "trigger_price": ratchet["trigger_price"],
                    "price": ratchet["price"],
                    "broker_raw_response": mod_res,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", order_id).execute()
                ratcheted_count += 1
        except Exception as mod_err:
            logger.debug(f"Live SL-L ratchet note for {order_id}: {mod_err}")

    return ratcheted_count
