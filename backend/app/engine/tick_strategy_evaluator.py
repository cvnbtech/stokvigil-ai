"""
StokVigil AI — Event-Driven Tick Strategy & Paper Trigger Evaluator.
Evaluates incoming live ticks without waiting for the 5-minute cron sweep:
1. Fills triggered Paper Sandbox SL-L orders immediately when live LTP crosses trigger_price.
2. Cancels OCO partner orders on fill.
"""

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

logger = logging.getLogger("stokvigil.engine.tick_strategy")

_TICK_EVAL_COOLDOWN: Dict[str, float] = {}
_TICK_EVAL_COOLDOWN_SEC = 5.0
_PAPER_FILL_LOCK = threading.Lock()
_INFLIGHT_FILLED_IDS: Set[str] = set()


def evaluate_paper_triggers_on_tick(db: Any, symbol: str, ltp: float) -> int:
    """
    Checks pending Paper Sandbox SL-L (TRIGGER_PENDING) and LIMIT / OCO Target (OPEN) orders
    for `symbol` against live `ltp`.
    When triggered:
    - SELL SL-L triggers if ltp <= trigger_price (within limit protection)
    - BUY SL-L triggers if ltp >= trigger_price (within limit protection)
    - SELL LIMIT fills if ltp >= limit_price
    - BUY LIMIT fills if ltp <= limit_price
    Updates order to FILLED atomically, settles paper_positions/cash, and cancels any OCO partner.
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
            .in_("order_type", ["SL-L", "LIMIT"])
            .in_("status", ["TRIGGER_PENDING", "OPEN"])
            .execute()
        )
        pending: List[Dict[str, Any]] = getattr(res, "data", None) or []
    except Exception as e:
        logger.debug(f"Paper trigger query note for {clean_sym}: {e}")
        return 0

    from app.engine.oms_trailing_engine import compute_order_slippage
    from app.engine.oms_trigger_index import oms_trigger_index
    from app.engine.paper_trading import settle_triggered_paper_fill

    cancelled_partners: Set[str] = set()
    for order in pending:
        order_id = str(order.get("id") or "")
        if not order_id or order_id in cancelled_partners:
            continue
        trig = float(order.get("trigger_price") or 0.0)
        limit_px = float(order.get("price") or 0.0)
        act = str(order.get("action") or "SELL").upper()
        otype = str(order.get("order_type") or "").upper()
        cur_status = str(order.get("status") or "").upper()

        should_trigger = False
        if otype == "SL-L" and cur_status == "TRIGGER_PENDING":
            if trig <= 0:
                continue
            if act == "SELL" and ltp <= trig:
                # SEBI SL-L fill check: fills down to limit_px (never worse than limit protection)
                should_trigger = limit_px <= 0 or ltp >= limit_px
            elif act == "BUY" and ltp >= trig:
                should_trigger = limit_px <= 0 or ltp <= limit_px
        elif otype == "LIMIT" and cur_status == "OPEN":
            if limit_px <= 0:
                continue
            if act == "SELL" and ltp >= limit_px:
                should_trigger = True
            elif act == "BUY" and ltp <= limit_px:
                should_trigger = True

        if not should_trigger:
            continue

        user_id = str(order.get("user_id") or "")
        qty = int(order.get("quantity") or 0)
        if qty <= 0:
            continue

        with _PAPER_FILL_LOCK:
            if order_id in _INFLIGHT_FILLED_IDS or order_id in cancelled_partners:
                continue
            _INFLIGHT_FILLED_IDS.add(order_id)

        fill_px = round(ltp, 2)
        intended_ref = float(order.get("intended_price") or order.get("trigger_price") or order.get("price") or fill_px)
        _, slip_bps = compute_order_slippage(act, intended_ref, fill_px)
        try:
            db.table("trade_orders").update({
                "status": "FILLED",
                "filled_quantity": qty,
                "average_fill_price": fill_px,
                "slippage_bps": slip_bps,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("id", order_id).eq("status", cur_status).execute()
            filled_count += 1
            oms_trigger_index.remove_order(order_id, clean_sym)

            # Update paper cash & positions cleanly
            settle_triggered_paper_fill(
                db=db,
                user_id=user_id,
                symbol=clean_sym,
                action=act,
                quantity=qty,
                fill_price=fill_px,
                product=str(order.get("product") or "cash"),
                exchange=str(order.get("exchange") or "NSE"),
            )

            # Auto-cancel OCO partner if paired
            partner_id = order.get("oco_partner_order_id")
            if partner_id:
                pid = str(partner_id)
                cancelled_partners.add(pid)
                db.table("trade_orders").update({
                    "status": "CANCELLED",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", pid).execute()
                oms_trigger_index.remove_order(pid, clean_sym)

            # Activate any deferred OCO bracket legs waiting on this paper entry order
            try:
                from app.routers.orders import _activate_pending_oco_bracket
                _activate_pending_oco_bracket(db, order)
            except Exception:
                pass
        except Exception as fill_err:
            logger.debug(f"Paper trigger fill settle error for {order_id}: {fill_err}")
        finally:
            with _PAPER_FILL_LOCK:
                _INFLIGHT_FILLED_IDS.discard(order_id)

    return filled_count
