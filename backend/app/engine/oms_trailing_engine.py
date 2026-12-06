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
    is_fno: bool = False,
) -> Optional[Dict[str, float]]:
    """
    Computes an improved protective SL-L trigger and limit price.
    - SELL SL-L (long protection): candidate = LTP - mult*ATR, ratchets STRICTLY UPWARD.
    - BUY SL-L (short protection): candidate = LTP + mult*ATR, ratchets STRICTLY DOWNWARD.
    """
    if current_ltp <= 0 or atr <= 0:
        return None

    act = action.upper()
    if act == "SELL":
        candidate_trig = snap_to_exchange_tick(
            current_ltp - (trail_multiplier * atr),
            is_fno=is_fno,
            dynamic=True,
        )
        min_step = 0.05 if (is_fno or candidate_trig >= 250.0) else 0.01
        if candidate_trig <= (current_trigger + min_step):
            return None
        buffer = max(min_step * 2, round(candidate_trig * 0.002, 2))
        candidate_limit = snap_to_exchange_tick(
            max(min_step, candidate_trig - buffer),
            is_fno=is_fno,
            dynamic=True,
        )
        return {"trigger_price": candidate_trig, "price": candidate_limit}

    if act == "BUY":
        candidate_trig = snap_to_exchange_tick(
            current_ltp + (trail_multiplier * atr),
            is_fno=is_fno,
            dynamic=True,
        )
        min_step = 0.05 if (is_fno or candidate_trig >= 250.0) else 0.01
        if current_trigger <= 0 or candidate_trig >= (current_trigger - min_step):
            return None
        buffer = max(min_step * 2, round(candidate_trig * 0.002, 2))
        candidate_limit = snap_to_exchange_tick(
            candidate_trig + buffer,
            is_fno=is_fno,
            dynamic=True,
        )
        return {"trigger_price": candidate_trig, "price": candidate_limit}

    return None


def _check_daily_loss_cap(db: Any, user_id: str) -> bool:
    """Returns True if user has not breached their configured max_daily_loss_inr (across paper + live fills)."""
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

        # Also incorporate today's closed live broker order P&L (is_paper == False)
        live_realized_today = 0.0
        try:
            ord_res = (
                db.table("trade_orders")
                .select("symbol, action, filled_quantity, quantity, average_fill_price, price, is_paper, status, updated_at, created_at")
                .eq("user_id", user_id)
                .eq("is_paper", False)
                .eq("status", "FILLED")
                .execute()
            )
            by_sym: Dict[str, Dict[str, float]] = {}
            for o in (getattr(ord_res, "data", None) or []):
                ts = str(o.get("updated_at") or o.get("created_at") or "")
                if ts and not ts.startswith(today_iso):
                    continue
                sym = str(o.get("symbol") or "").upper()
                qty = int(o.get("filled_quantity") or o.get("quantity") or 0)
                px = float(o.get("average_fill_price") or o.get("price") or 0.0)
                act = str(o.get("action") or "").upper()
                if not sym or qty <= 0 or px <= 0:
                    continue
                b = by_sym.setdefault(sym, {"b_qty": 0.0, "b_val": 0.0, "s_qty": 0.0, "s_val": 0.0})
                if act == "BUY":
                    b["b_qty"] += qty
                    b["b_val"] += qty * px
                elif act == "SELL":
                    b["s_qty"] += qty
                    b["s_val"] += qty * px
            for b in by_sym.values():
                matched = min(b["b_qty"], b["s_qty"])
                if matched > 0 and b["b_qty"] > 0 and b["s_qty"] > 0:
                    b_avg = b["b_val"] / b["b_qty"]
                    s_avg = b["s_val"] / b["s_qty"]
                    live_realized_today += (s_avg - b_avg) * matched
        except Exception:
            pass

        return (realized_today + live_realized_today) > -abs(max_loss)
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

        # Note: never block protective SL-L tightening on daily loss cap (tightening REDUCES risk).
        curr_trig = float(order.get("trigger_price") or 0.0)
        rule = order.get("trailing_sl_rule") or {}
        mult = float(rule.get("atr_multiplier") or 1.5)
        exch = str(order.get("exchange") or "NSE").upper()
        ratchet = compute_ratcheted_sl_l(
            current_ltp=ltp,
            current_trigger=curr_trig,
            atr=atr,
            action=str(order.get("action") or "SELL"),
            trail_multiplier=mult,
            is_fno=(exch in ("NFO", "BFO")),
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
                from app.engine.oms_trigger_index import oms_trigger_index
                oms_trigger_index.upsert_order({**order, "trigger_price": ratchet["trigger_price"], "price": ratchet["price"]})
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
            from app.brokers.registry import build_broker_creds_payload
            creds_payload = build_broker_creds_payload(b_id, dec_tok, dec_app)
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
                from app.engine.oms_trigger_index import oms_trigger_index
                oms_trigger_index.upsert_order({**order, "trigger_price": ratchet["trigger_price"], "price": ratchet["price"]})
                ratcheted_count += 1
        except Exception as mod_err:
            logger.debug(f"Live SL-L ratchet note for {order_id}: {mod_err}")

    return ratcheted_count


def compute_order_slippage(
    action: str,
    intended_price: Optional[float],
    average_fill_price: Optional[float],
) -> tuple[Optional[float], Optional[float]]:
    """
    Computes directional execution slippage in INR/share and basis points (bps).
    Positive = adverse slippage; negative = price improvement.
    """
    if not intended_price or not average_fill_price:
        return None, None
    imp = float(intended_price)
    fill = float(average_fill_price)
    if imp <= 0 or fill <= 0:
        return None, None
    act = str(action or "BUY").upper()
    diff = (fill - imp) if act == "BUY" else (imp - fill)
    bps = round((diff / imp) * 10000.0, 2)
    return round(diff, 4), bps


def summarize_order_slippage(orders: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregates signal-to-fill slippage telemetry overall and by broker."""
    by_broker: Dict[str, Dict[str, Any]] = {}
    total_inr = 0.0
    bps_samples: List[float] = []

    for o in orders or []:
        st = str(o.get("status") or "").upper()
        if st not in ("FILLED", "PARTIAL"):
            continue
        intended = o.get("intended_price") or o.get("trigger_price") or o.get("price")
        fill = o.get("average_fill_price")
        diff_per_share, bps = compute_order_slippage(str(o.get("action") or "BUY"), intended, fill)
        if bps is None:
            stored_bps = o.get("slippage_bps")
            if stored_bps is None:
                continue
            bps = float(stored_bps)
            diff_per_share = 0.0
        qty = max(1, int(o.get("filled_quantity") or o.get("quantity") or 1))
        slip_inr = round((diff_per_share or 0.0) * qty, 2)
        total_inr += slip_inr
        bps_samples.append(bps)
        b_id = str(o.get("broker_id") or ("paper" if o.get("is_paper") else "icici")).lower()
        b_stat = by_broker.setdefault(b_id, {"count": 0, "bps_sum": 0.0, "total_slippage_inr": 0.0})
        b_stat["count"] += 1
        b_stat["bps_sum"] += bps
        b_stat["total_slippage_inr"] = round(b_stat["total_slippage_inr"] + slip_inr, 2)

    formatted_brokers = {
        k: {
            "count": v["count"],
            "avg_slippage_bps": round(v["bps_sum"] / max(1, v["count"]), 2),
            "total_slippage_inr": v["total_slippage_inr"],
        }
        for k, v in by_broker.items()
    }
    return {
        "filled_count": len(bps_samples),
        "avg_slippage_bps": round(sum(bps_samples) / len(bps_samples), 2) if bps_samples else 0.0,
        "total_slippage_inr": round(total_inr, 2),
        "by_broker": formatted_brokers,
    }


def compute_portfolio_heat(
    db: Any,
    user_id: str,
    candidate_order: Optional[Dict[str, Any]] = None,
    default_sl_pct: float = 0.03,
) -> Dict[str, Any]:
    """
    Computes Total Open Risk ("Portfolio Heat") = Sum(|Entry - SL| * Qty) / Capital Base.
    Complements realized max_daily_loss_inr by gating correlated pre-loss exposure.
    """
    max_heat_pct: Optional[float] = 5.0
    capital_base = 200000.0
    try:
        prof = db.table("profiles").select(
            "max_portfolio_heat_pct, trading_capital_inr, paper_cash_balance"
        ).eq("id", user_id).execute()
        prows = getattr(prof, "data", None) or []
        if prows:
            pr = prows[0]
            if pr.get("max_portfolio_heat_pct") is not None:
                max_heat_pct = float(pr["max_portfolio_heat_pct"])
            if pr.get("trading_capital_inr") is not None and float(pr["trading_capital_inr"]) > 0:
                capital_base = float(pr["trading_capital_inr"])
            elif pr.get("paper_cash_balance") is not None:
                capital_base = max(10000.0, float(pr["paper_cash_balance"]))
    except Exception:
        pass

    # Active open SL-L protective orders keyed by symbol
    sl_by_symbol: Dict[str, float] = {}
    try:
        ord_res = (
            db.table("trade_orders")
            .select("symbol, trigger_price, price, order_type, status")
            .eq("user_id", user_id)
            .in_("status", ["OPEN", "TRIGGER_PENDING", "PENDING", "PARTIAL"])
            .execute()
        )
        for o in (getattr(ord_res, "data", None) or []):
            sym_k = str(o.get("symbol") or "").upper()
            trig = float(o.get("trigger_price") or 0.0)
            if sym_k and trig > 0:
                sl_by_symbol[sym_k] = max(sl_by_symbol.get(sym_k, 0.0), trig)
    except Exception:
        pass

    current_open_risk = 0.0
    pos_qty_by_symbol: Dict[str, int] = {}
    pos_val = 0.0
    try:
        p_res = db.table("paper_positions").select("symbol, quantity, average_buy_price").eq("user_id", user_id).execute()
        for p in (getattr(p_res, "data", None) or []):
            qty = int(p.get("quantity") or 0)
            avg_p = float(p.get("average_buy_price") or 0.0)
            if qty == 0 or avg_p <= 0:
                continue
            sym_k = str(p.get("symbol") or "").upper()
            pos_qty_by_symbol[sym_k] = pos_qty_by_symbol.get(sym_k, 0) + qty
            abs_qty = abs(qty)
            pos_val += abs_qty * avg_p
            sl_p = sl_by_symbol.get(sym_k)
            if qty > 0:
                risk_per_share = max(0.0, avg_p - sl_p) if (sl_p and sl_p < avg_p) else (avg_p * default_sl_pct)
            else:
                risk_per_share = max(0.0, sl_p - avg_p) if (sl_p and sl_p > avg_p) else (avg_p * default_sl_pct)
            current_open_risk += risk_per_share * abs_qty
    except Exception:
        pass

    # Include today's active unclosed live orders (is_paper == False) so real trades contribute to heat
    try:
        today_iso = str(date.today())
        live_res = (
            db.table("trade_orders")
            .select("symbol, action, filled_quantity, quantity, average_fill_price, price, is_paper, status, updated_at, created_at")
            .eq("user_id", user_id)
            .eq("is_paper", False)
            .eq("status", "FILLED")
            .execute()
        )
        live_net: Dict[str, Dict[str, float]] = {}
        for lo in (getattr(live_res, "data", None) or []):
            ts = str(lo.get("updated_at") or lo.get("created_at") or "")
            if ts and not ts.startswith(today_iso):
                continue
            sym_k = str(lo.get("symbol") or "").upper()
            l_qty = int(lo.get("filled_quantity") or lo.get("quantity") or 0)
            l_px = float(lo.get("average_fill_price") or lo.get("price") or 0.0)
            l_act = str(lo.get("action") or "").upper()
            if not sym_k or l_qty <= 0 or l_px <= 0:
                continue
            d = live_net.setdefault(sym_k, {"qty": 0.0, "val": 0.0})
            if l_act == "BUY":
                d["qty"] += l_qty
                d["val"] += l_qty * l_px
            elif l_act == "SELL":
                d["qty"] -= l_qty
                d["val"] -= l_qty * l_px
        for sym_k, d in live_net.items():
            net_q = int(d["qty"])
            if net_q == 0:
                continue
            pos_qty_by_symbol[sym_k] = pos_qty_by_symbol.get(sym_k, 0) + net_q
            avg_px = abs(d["val"] / net_q)
            abs_q = abs(net_q)
            pos_val += abs_q * avg_px
            sl_p = sl_by_symbol.get(sym_k)
            if net_q > 0:
                risk_ps = max(0.0, avg_px - sl_p) if (sl_p and sl_p < avg_px) else (avg_px * default_sl_pct)
            else:
                risk_ps = max(0.0, sl_p - avg_px) if (sl_p and sl_p > avg_px) else (avg_px * default_sl_pct)
            current_open_risk += risk_ps * abs_q
    except Exception:
        pass

    if pos_val > 0 and capital_base == 200000.0:
        capital_base = max(capital_base, pos_val)

    # Candidate incremental risk (never charge exits reducing existing holdings)
    candidate_risk = 0.0
    is_exit = False
    if candidate_order:
        c_act = str(candidate_order.get("action") or "BUY").upper()
        c_sym = str(candidate_order.get("symbol") or "").upper().replace(".NS", "").replace(".BO", "").strip()
        c_qty = max(0, int(candidate_order.get("quantity") or 0))
        c_entry = float(candidate_order.get("entry_price") or candidate_order.get("price") or 0.0)
        if c_entry <= 0 and c_sym:
            try:
                from app.market_cache import market_cache
                pack = market_cache.get_stock(c_sym)
                if pack:
                    c_entry = float(pack.get("current_price") or (pack.get("technicals") or {}).get("current_price") or 0.0)
            except Exception:
                pass
        c_sl = float(candidate_order.get("stop_loss_price") or candidate_order.get("trigger_price") or 0.0)
        existing_net = pos_qty_by_symbol.get(c_sym, 0)
        if (c_act == "SELL" and existing_net > 0) or (c_act == "BUY" and existing_net < 0):
            is_exit = True
        elif c_entry > 0 and c_qty > 0:
            per_share = abs(c_entry - c_sl) if c_sl > 0 else (c_entry * default_sl_pct)
            candidate_risk = per_share * c_qty

    projected_risk = current_open_risk + candidate_risk
    current_heat_pct = round((current_open_risk / max(1.0, capital_base)) * 100.0, 2)
    projected_heat_pct = round((projected_risk / max(1.0, capital_base)) * 100.0, 2)
    cap_enabled = max_heat_pct is not None and max_heat_pct > 0
    breached = bool(cap_enabled and not is_exit and candidate_risk > 0 and projected_heat_pct > float(max_heat_pct or 0.0))

    return {
        "current_open_risk_inr": round(current_open_risk, 2),
        "projected_open_risk_inr": round(projected_risk, 2),
        "capital_base_inr": round(capital_base, 2),
        "current_heat_pct": current_heat_pct,
        "projected_heat_pct": projected_heat_pct,
        "max_portfolio_heat_pct": round(float(max_heat_pct), 2) if cap_enabled else None,
        "breached": breached,
        "is_exit": is_exit,
    }
