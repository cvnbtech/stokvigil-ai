"""
StokVigil AI — Zero-Cost In-Memory O(1) OMS Trigger & Trailing SL-L Index.
Maintains active pending SL-L orders in CPU RAM so LiveTickerStreamManager.on_tick_received()
never executes synchronous Supabase HTTPS queries on every tick burst.
"""

import logging
import threading
import time
from collections import defaultdict
from typing import Any, Dict, List

from app.engine.oms_trailing_engine import compute_ratcheted_sl_l

logger = logging.getLogger("stokvigil.engine.oms_trigger_index")


class OmsTriggerIndex:
    """Thread-safe in-memory index of active SL-L triggers and auto-trailing orders."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._orders_by_symbol: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
        self._cooldowns: Dict[str, float] = {}
        self._hydrated: bool = False

    def clear(self) -> None:
        with self._lock:
            self._orders_by_symbol.clear()
            self._cooldowns.clear()
            self._hydrated = False

    def upsert_order(self, order: Dict[str, Any]) -> None:
        """Adds or updates an active SL-L order in RAM; removes terminal orders."""
        oid = str(order.get("id") or "").strip()
        sym = str(order.get("symbol") or "").replace(".NS", "").replace(".BO", "").strip().upper()
        if not oid or not sym:
            return
        status = str(order.get("status") or "").upper()
        otype = str(order.get("order_type") or "").upper()
        is_trail = bool(order.get("auto_trail_sl", False))
        is_paper = bool(order.get("is_paper", False))
        is_paper_trigger = is_paper and (
            (otype == "SL-L" and status == "TRIGGER_PENDING")
            or (otype == "LIMIT" and status == "OPEN")
        )
        is_trail_candidate = is_trail and otype == "SL-L" and status in ("OPEN", "TRIGGER_PENDING")

        with self._lock:
            if not (is_paper_trigger or is_trail_candidate):
                sym_map = self._orders_by_symbol.get(sym)
                if sym_map:
                    sym_map.pop(oid, None)
                return
            self._orders_by_symbol[sym][oid] = dict(order)
            self._hydrated = True

    def remove_order(self, order_id: str, symbol: str = "") -> None:
        oid = str(order_id or "").strip()
        if not oid:
            return
        clean_sym = str(symbol or "").replace(".NS", "").replace(".BO", "").strip().upper()
        with self._lock:
            if clean_sym and clean_sym in self._orders_by_symbol:
                self._orders_by_symbol[clean_sym].pop(oid, None)
            else:
                for m in self._orders_by_symbol.values():
                    m.pop(oid, None)

    def refresh_from_db(self, db: Any) -> int:
        """Synchronizes RAM index with DB once every 60s inside background worker."""
        if not db:
            return 0
        try:
            res = (
                db.table("trade_orders")
                .select(
                    "id, user_id, broker_id, broker_order_id, symbol, exchange, action, "
                    "order_type, product, quantity, price, trigger_price, status, is_paper, "
                    "auto_trail_sl, oco_partner_order_id"
                )
                .in_("status", ["OPEN", "TRIGGER_PENDING"])
                .in_("order_type", ["SL-L", "LIMIT"])
                .limit(500)
                .execute()
            )
            rows = getattr(res, "data", None) or []
        except Exception as e:
            logger.debug(f"OMS trigger index refresh note: {e}")
            return 0

        new_map: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
        count = 0
        for r in rows:
            sym = str(r.get("symbol") or "").replace(".NS", "").replace(".BO", "").strip().upper()
            oid = str(r.get("id") or "").strip()
            if not sym or not oid:
                continue
            otype = str(r.get("order_type") or "").upper()
            st = str(r.get("status") or "").upper()
            is_paper_active = bool(r.get("is_paper")) and (
                (otype == "SL-L" and st == "TRIGGER_PENDING")
                or (otype == "LIMIT" and st == "OPEN")
            )
            is_trail_active = bool(r.get("auto_trail_sl")) and otype == "SL-L"
            if is_paper_active or is_trail_active:
                new_map[sym][oid] = dict(r)
                count += 1

        with self._lock:
            self._orders_by_symbol = new_map
            self._hydrated = True
        return count

    def evaluate_candidates(self, symbol: str, ltp: float, atr: float = 0.0) -> Dict[str, bool]:
        """
        Microsecond-scale O(1) RAM check on every incoming tick.
        Returns flags telling the caller whether async DB paper trigger evaluation
        or trailing ratchet evaluation is actually warranted for `symbol`.
        Zero network or DB calls inside this method.
        """
        if ltp <= 0:
            return {"paper_trigger": False, "trailing_ratchet": False}
        clean_sym = symbol.replace(".NS", "").replace(".BO", "").strip().upper()

        with self._lock:
            # If index hasn't been hydrated yet in this process, allow cooldown-guarded fallback check once
            if not self._hydrated:
                now = time.time()
                if (now - self._cooldowns.get(f"fallback:{clean_sym}", 0.0)) < 30.0:
                    return {"paper_trigger": False, "trailing_ratchet": False}
                self._cooldowns[f"fallback:{clean_sym}"] = now
                return {"paper_trigger": True, "trailing_ratchet": atr > 0}

            orders = list((self._orders_by_symbol.get(clean_sym) or {}).values())

        if not orders:
            return {"paper_trigger": False, "trailing_ratchet": False}

        need_paper = False
        need_trail = False
        now = time.time()

        for o in orders:
            trig = float(o.get("trigger_price") or 0.0)
            limit_px = float(o.get("price") or 0.0)
            act = str(o.get("action") or "SELL").upper()
            otype = str(o.get("order_type") or "SL-L").upper()
            st = str(o.get("status") or "").upper()

            if o.get("is_paper"):
                if otype == "SL-L" and st == "TRIGGER_PENDING" and trig > 0:
                    if act == "SELL" and ltp <= trig and (limit_px <= 0 or ltp >= limit_px):
                        need_paper = True
                    elif act == "BUY" and ltp >= trig and (limit_px <= 0 or ltp <= limit_px):
                        need_paper = True
                elif otype == "LIMIT" and st == "OPEN" and limit_px > 0:
                    if act == "SELL" and ltp >= limit_px:
                        need_paper = True
                    elif act == "BUY" and ltp <= limit_px:
                        need_paper = True

            if o.get("auto_trail_sl") and otype == "SL-L" and atr > 0 and trig > 0:
                last_t = self._cooldowns.get(f"trail:{o.get('id')}", 0.0)
                if (now - last_t) >= 30.0 and compute_ratcheted_sl_l(ltp, trig, atr, action=act) is not None:
                    self._cooldowns[f"trail:{o.get('id')}"] = now
                    need_trail = True

        return {"paper_trigger": need_paper, "trailing_ratchet": need_trail}

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            total_orders = sum(len(v) for v in self._orders_by_symbol.values())
            return {
                "hydrated": self._hydrated,
                "tracked_symbols": len(self._orders_by_symbol),
                "active_trigger_orders": total_orders,
            }


oms_trigger_index = OmsTriggerIndex()
