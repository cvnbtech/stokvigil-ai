"""
StokVigil AI — Paper Trading Sandbox Engine (Phase C.3).
Executes virtual BUY/SELL orders against live market prices with statutory Indian market friction,
persisting virtual positions in public.paper_positions and orders in public.trade_orders.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from uuid import uuid4

from app.backtester import calculate_indian_market_friction
from app.market_cache import market_cache

logger = logging.getLogger("stokvigil.engine.paper_trading")

DEFAULT_PAPER_CASH = 200000.00


def _resolve_live_paper_price(symbol: str, requested_price: Optional[float]) -> float:
    """Resolves authentic market price from RAM cache or quote fetcher; never invents fake ₹0 prices."""
    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    pack = market_cache.get_stock(clean_sym) or market_cache.get_stock(symbol)
    if pack:
        p = pack.get("current_price") or (pack.get("technicals") or {}).get("current_price")
        if p and float(p) > 0:
            return round(float(p), 2)
    if requested_price and float(requested_price) > 0:
        return round(float(requested_price), 2)
    try:
        from app.routers.stocks import _fetch_single_stock_quote
        q = _fetch_single_stock_quote(symbol)
        if q and q.get("price") and float(q["price"]) > 0:
            return round(float(q["price"]), 2)
    except Exception:
        pass
    return 0.0


def execute_paper_order(
    db: Any,
    user_id: str,
    symbol: str,
    exchange: str,
    action: str,
    order_type: str,
    product: str,
    quantity: int,
    price: Optional[float] = 0.0,
    trigger_price: Optional[float] = None,
    idempotency_key: Optional[str] = None,
    auto_trail_sl: bool = False,
    trailing_sl_rule: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Executes a simulated order with full Indian brokerage/STT/stamp-duty friction,
    updating profiles.paper_cash_balance, paper_positions, and trade_orders.
    """
    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    act = action.upper()
    ot_upper = order_type.upper()
    if ot_upper in ["STOPLOSS_LIMIT", "STOPLOSS", "SL", "SL-L"]:
        norm_ot = "SL-L"
    elif ot_upper == "MARKET":
        norm_ot = "MARKET"
    else:
        norm_ot = "LIMIT"

    fill_price = float(price or 0.0) if norm_ot == "LIMIT" and (price or 0) > 0 else _resolve_live_paper_price(symbol, price)
    if fill_price <= 0:
        return {
            "status": "error",
            "message": f"Live market price unavailable for {clean_sym}. Cannot simulate fill under Zero-Default Policy.",
        }

    # Fetch user's current paper cash balance
    cash_balance = DEFAULT_PAPER_CASH
    try:
        prof_res = db.table("profiles").select("paper_cash_balance").eq("id", user_id).execute()
        if prof_res.data and prof_res.data[0].get("paper_cash_balance") is not None:
            cash_balance = float(prof_res.data[0]["paper_cash_balance"])
    except Exception as e:
        logger.debug(f"Paper cash lookup note: {e}")

    # SL-L orders enter as TRIGGER_PENDING until triggered; MARKET/LIMIT fill immediately in sandbox
    is_immediate_fill = norm_ot in ("MARKET", "LIMIT")
    friction = calculate_indian_market_friction(
        entry_price=fill_price,
        exit_price=fill_price,
        quantity=quantity,
        is_delivery=(product.lower() == "cash"),
    )
    half_friction = round(friction["total_friction"] / 2.0, 2)
    turnover = round(fill_price * quantity, 2)

    if is_immediate_fill and act == "BUY":
        required_cash = round(turnover + half_friction, 2)
        if cash_balance < required_cash:
            return {
                "status": "error",
                "message": f"Insufficient paper cash balance (Available: ₹{cash_balance:,.2f}, Required: ₹{required_cash:,.2f}).",
            }
        cash_balance = round(cash_balance - required_cash, 2)

        # Upsert paper position
        pos_qty = quantity
        new_avg = fill_price
        try:
            pos_res = db.table("paper_positions").select("id, quantity, average_buy_price, realized_pnl").eq("user_id", user_id).eq("symbol", clean_sym).execute()
            if pos_res.data:
                existing = pos_res.data[0]
                old_qty = int(existing.get("quantity") or 0)
                old_avg = float(existing.get("average_buy_price") or 0.0)
                pos_qty = old_qty + quantity
                new_avg = round(((old_qty * old_avg) + (quantity * fill_price)) / max(1, pos_qty), 2)
                db.table("paper_positions").update({
                    "quantity": pos_qty,
                    "average_buy_price": new_avg,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", existing["id"]).execute()
            else:
                db.table("paper_positions").insert({
                    "user_id": user_id,
                    "symbol": clean_sym,
                    "exchange": exchange,
                    "quantity": pos_qty,
                    "average_buy_price": new_avg,
                    "realized_pnl": 0.0,
                }).execute()
        except Exception as pos_err:
            logger.debug(f"Paper BUY position update note: {pos_err}")

    elif is_immediate_fill and act == "SELL":
        try:
            pos_res = db.table("paper_positions").select("id, quantity, average_buy_price, realized_pnl").eq("user_id", user_id).eq("symbol", clean_sym).execute()
            if pos_res.data:
                existing = pos_res.data[0]
                old_qty = int(existing.get("quantity") or 0)
                old_avg = float(existing.get("average_buy_price") or 0.0)
                old_realized = float(existing.get("realized_pnl") or 0.0)
                sell_qty = min(quantity, old_qty) if old_qty > 0 else quantity
                trade_realized = round(((fill_price - old_avg) * sell_qty) - half_friction, 2) if old_avg > 0 else round(-half_friction, 2)
                remaining_qty = max(0, old_qty - quantity)
                db.table("paper_positions").update({
                    "quantity": remaining_qty,
                    "realized_pnl": round(old_realized + trade_realized, 2),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", existing["id"]).execute()
            cash_balance = round(cash_balance + max(0.0, turnover - half_friction), 2)
        except Exception as pos_err:
            logger.debug(f"Paper SELL position update note: {pos_err}")

    # Persist updated virtual cash balance
    try:
        db.table("profiles").update({"paper_cash_balance": cash_balance}).eq("id", user_id).execute()
    except Exception as cash_err:
        logger.debug(f"Paper cash update note: {cash_err}")

    order_id = str(uuid4())
    status_val = "FILLED" if is_immediate_fill else "TRIGGER_PENDING"
    intended_px = float(trigger_price or price or fill_price)
    from app.engine.oms_trailing_engine import compute_order_slippage
    _, slip_bps = compute_order_slippage(act, intended_px, fill_price) if is_immediate_fill else (None, None)

    order_row = {
        "id": order_id,
        "user_id": user_id,
        "broker_id": "paper",
        "broker_order_id": f"PAPER-{order_id[:8].upper()}",
        "idempotency_key": idempotency_key,
        "symbol": clean_sym,
        "exchange": exchange,
        "action": act,
        "order_type": norm_ot,
        "product": product.lower(),
        "quantity": quantity,
        "filled_quantity": quantity if is_immediate_fill else 0,
        "price": fill_price,
        "intended_price": round(intended_px, 2) if intended_px > 0 else None,
        "trigger_price": trigger_price,
        "average_fill_price": fill_price if is_immediate_fill else None,
        "slippage_bps": slip_bps,
        "status": status_val,
        "is_paper": True,
        "auto_trail_sl": auto_trail_sl,
        "trailing_sl_rule": trailing_sl_rule,
        "broker_raw_response": {"friction_inr": half_friction, "paper_cash_balance": cash_balance},
    }
    try:
        db.table("trade_orders").insert(order_row).execute()
        from app.engine.oms_trigger_index import oms_trigger_index
        oms_trigger_index.upsert_order(order_row)
    except Exception as ins_err:
        logger.debug(f"Paper trade_orders insert note: {ins_err}")

    return {
        "status": "success",
        "is_paper": True,
        "order_id": order_id,
        "broker": "paper",
        "broker_order_id": order_row["broker_order_id"],
        "order_status": status_val,
        "fill_price": fill_price,
        "friction_inr": half_friction,
        "paper_cash_balance": cash_balance,
    }


def settle_triggered_paper_fill(
    db: Any,
    user_id: str,
    symbol: str,
    action: str,
    quantity: int,
    fill_price: float,
    product: str = "cash",
) -> None:
    """Updates paper_positions and profiles.paper_cash_balance when a pending SL-L triggers."""
    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    act = action.upper()
    cash_balance = DEFAULT_PAPER_CASH
    try:
        prof_res = db.table("profiles").select("paper_cash_balance").eq("id", user_id).execute()
        if prof_res.data and prof_res.data[0].get("paper_cash_balance") is not None:
            cash_balance = float(prof_res.data[0]["paper_cash_balance"])
    except Exception:
        pass

    friction = calculate_indian_market_friction(
        entry_price=fill_price,
        exit_price=fill_price,
        quantity=quantity,
        is_delivery=(product.lower() == "cash"),
    )
    half_friction = round(friction["total_friction"] / 2.0, 2)
    turnover = round(fill_price * quantity, 2)

    try:
        pos_res = db.table("paper_positions").select(
            "id, quantity, average_buy_price, realized_pnl"
        ).eq("user_id", user_id).eq("symbol", clean_sym).execute()
        rows = getattr(pos_res, "data", None) or []
        if act == "SELL":
            if rows:
                ex = rows[0]
                old_qty = int(ex.get("quantity") or 0)
                old_avg = float(ex.get("average_buy_price") or 0.0)
                old_real = float(ex.get("realized_pnl") or 0.0)
                sell_qty = min(quantity, old_qty) if old_qty > 0 else quantity
                trade_real = round(((fill_price - old_avg) * sell_qty) - half_friction, 2) if old_avg > 0 else round(-half_friction, 2)
                db.table("paper_positions").update({
                    "quantity": max(0, old_qty - quantity),
                    "realized_pnl": round(old_real + trade_real, 2),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", ex["id"]).execute()
            cash_balance = round(cash_balance + max(0.0, turnover - half_friction), 2)
        else:
            if rows:
                ex = rows[0]
                old_qty = int(ex.get("quantity") or 0)
                old_avg = float(ex.get("average_buy_price") or 0.0)
                new_qty = old_qty + quantity
                new_avg = round(((old_qty * old_avg) + (quantity * fill_price)) / max(1, new_qty), 2)
                db.table("paper_positions").update({
                    "quantity": new_qty,
                    "average_buy_price": new_avg,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }).eq("id", ex["id"]).execute()
            else:
                db.table("paper_positions").insert({
                    "user_id": user_id,
                    "symbol": clean_sym,
                    "exchange": "NSE",
                    "quantity": quantity,
                    "average_buy_price": fill_price,
                    "realized_pnl": 0.0,
                }).execute()
            cash_balance = round(max(0.0, cash_balance - (turnover + half_friction)), 2)
        db.table("profiles").update({"paper_cash_balance": cash_balance}).eq("id", user_id).execute()
    except Exception as e:
        logger.debug(f"Triggered paper settle note for {clean_sym}: {e}")


def get_paper_portfolio(db: Any, user_id: str) -> Dict[str, Any]:
    """Returns virtual cash balance, open paper positions, and live MTM P&L."""
    cash_balance = DEFAULT_PAPER_CASH
    try:
        prof_res = db.table("profiles").select("paper_cash_balance").eq("id", user_id).execute()
        if prof_res.data and prof_res.data[0].get("paper_cash_balance") is not None:
            cash_balance = float(prof_res.data[0]["paper_cash_balance"])
    except Exception:
        pass

    positions: List[Dict[str, Any]] = []
    try:
        pos_res = db.table("paper_positions").select(
            "id, symbol, exchange, quantity, average_buy_price, realized_pnl, updated_at"
        ).eq("user_id", user_id).gt("quantity", 0).execute()
        rows = getattr(pos_res, "data", None) or []
        for r in rows:
            sym = r["symbol"]
            qty = int(r.get("quantity") or 0)
            avg_p = float(r.get("average_buy_price") or 0.0)
            ltp = _resolve_live_paper_price(sym, avg_p) or avg_p
            curr_val = round(ltp * qty, 2)
            inv_val = round(avg_p * qty, 2)
            pnl = round(curr_val - inv_val, 2)
            pnl_pct = round(((ltp - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else 0.0
            positions.append({
                "symbol": sym,
                "clean_symbol": sym,
                "exchange": r.get("exchange", "NSE"),
                "quantity": qty,
                "avg_price": avg_p,
                "average_price": avg_p,
                "current_price": ltp,
                "current_value": curr_val,
                "pnl": pnl,
                "pnl_percent": pnl_pct,
                "realized_pnl": float(r.get("realized_pnl") or 0.0),
                "is_paper": True,
            })
    except Exception as e:
        logger.debug(f"Paper positions query note: {e}")

    total_holdings_val = round(sum(p["current_value"] for p in positions), 2)
    total_invested = round(sum(p["avg_price"] * p["quantity"] for p in positions), 2)
    total_pnl = round(total_holdings_val - total_invested, 2)
    total_pnl_pct = round((total_pnl / total_invested) * 100.0, 2) if total_invested > 0 else 0.0

    return {
        "is_paper": True,
        "paper_cash_balance": round(cash_balance, 2),
        "total_portfolio_value": round(cash_balance + total_holdings_val, 2),
        "total_holdings_value": total_holdings_val,
        "total_investment_value": total_invested,
        "total_pnl": total_pnl,
        "total_pnl_percent": total_pnl_pct,
        "holdings": positions,
    }


def reset_paper_portfolio(db: Any, user_id: str, starting_cash: float = DEFAULT_PAPER_CASH) -> Dict[str, Any]:
    """Resets user's virtual paper cash balance and clears open paper positions."""
    try:
        db.table("paper_positions").delete().eq("user_id", user_id).execute()
        db.table("profiles").update({"paper_cash_balance": starting_cash}).eq("id", user_id).execute()
    except Exception as e:
        logger.warning(f"Paper portfolio reset note: {e}")
    return {"status": "success", "paper_cash_balance": starting_cash}
