"""
StokVigil AI — Event-Driven Tick Strategy & Paper Trigger Evaluator.
Evaluates incoming live ticks without waiting for the 5-minute cron sweep:
1. Fills triggered Paper Sandbox SL-L orders immediately when live LTP crosses trigger_price.
2. Cancels OCO partner orders on fill.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

logger = logging.getLogger("stokvigil.engine.tick_strategy")

_TICK_EVAL_COOLDOWN: Dict[str, float] = {}
_TICK_EVAL_COOLDOWN_SEC = 5.0


def evaluate_paper_triggers_on_tick(db: Any, symbol: str, ltp: float) -> int:
    """
    Checks TRIGGER_PENDING Paper Sandbox SL-L orders for `symbol` against live `ltp`.
    When triggered:
    - SELL SL-L triggers if ltp <= trigger_price (and ltp >= price or fills near trigger)
    - BUY SL-L triggers if ltp >= trigger_price
    Updates order to FILLED, updates paper_positions/cash, and cancels any OCO partner.
    """
    if not db or ltp <= 0:
        return 0

    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    now = time.time()
    if (now - _TICK_EVAL_COOLDOWN.get(clean_sym, 0.0)) < _TICK_EVAL_COOLDOWN_SEC:
        return 0
    _TICK_EVAL_COOLDOWN[clean_sym] = now

    filled_count = 0
    try:
        res = (
            db.table("trade_orders")
            .select("*")
            .eq("symbol", clean_sym)
            .eq("is_paper", True)
            .eq("order_type", "SL-L")
            .eq("status", "TRIGGER_PENDING")
            .execute()
        )
        pending: List[Dict[str, Any]] = getattr(res, "data", None) or []
    except Exception as e:
        logger.debug(f"Paper SL-L trigger query note for {clean_sym}: {e}")
        return 0

    for order in pending:
        trig = float(order.get("trigger_price") or 0.0)
        limit_px = float(order.get("price") or 0.0)
        act = str(order.get("action") or "SELL").upper()
        if trig <= 0:
            continue

        should_trigger = False
        if act == "SELL" and ltp <= trig:
            # SEBI SL-L fill check: fills down to limit_px (never worse than limit protection)
            should_trigger = limit_px <= 0 or ltp >= limit_px
        elif act == "BUY" and ltp >= trig:
            should_trigger = limit_px <= 0 or ltp <= limit_px

        if not should_trigger:
            continue

        order_id = str(order.get("id") or "")
        user_id = str(order.get("user_id") or "")
        qty = int(order.get("quantity") or 0)
        if not order_id or qty <= 0:
            continue

        fill_px = round(ltp, 2)
        intended_ref = float(order.get("intended_price") or order.get("trigger_price") or order.get("price") or fill_px)
        from app.engine.oms_trailing_engine import compute_order_slippage
        _, slip_bps = compute_order_slippage(act, intended_ref, fill_px)
        try:
            db.table("trade_orders").update({
                "status": "FILLED",
                "filled_quantity": qty,
                "average_fill_price": fill_px,
                "slippage_bps": slip_bps,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("id", order_id).execute()
            filled_count += 1

            # Update paper cash & positions cleanly
            from app.engine.paper_trading import settle_triggered_paper_fill
            settle_triggered_paper_fill(
                db=db,
                user_id=user_id,
                symbol=clean_sym,
                action=act,
                quantity=qty,
                fill_price=fill_px,
                product=str(order.get("product") or "cash"),
            )

            # Auto-cancel OCO partner if paired
            partner_id = order.get("oco_partner_order_id")
            if partner_id:
                db.table("trade_orders").update({
                    "status": "CANCELLED",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", str(partner_id)).execute()
        except Exception as fill_err:
            logger.debug(f"Paper SL-L fill settle error for {order_id}: {fill_err}")

    return filled_count
