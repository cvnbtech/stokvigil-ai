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


def _resolve_live_paper_price(
    symbol: str,
    requested_price: Optional[float],
    allow_requested_fallback: bool = True,
) -> float:
    """Resolves authentic market price from RAM cache or quote fetcher; never invents fake ₹0 prices."""
    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    pack = market_cache.get_stock(clean_sym) or market_cache.get_stock(symbol)
    if pack:
        p = pack.get("current_price") or (pack.get("technicals") or {}).get("current_price")
        if p and float(p) > 0:
            return round(float(p), 2)
    try:
        from app.routers.stocks import _fetch_single_stock_quote
        q = _fetch_single_stock_quote(symbol)
        if q and q.get("price") and float(q["price"]) > 0:
            return round(float(q["price"]), 2)
    except Exception:
        pass
    if allow_requested_fallback and requested_price and float(requested_price) > 0:
        return round(float(requested_price), 2)
    return 0.0


def _compute_leg_friction(fill_price: float, quantity: int, action: str, product: str) -> float:
    """
    Allocates statutory Indian charges to the exact leg that legally incurs them:
    - BUY pays stamp duty (+ 50% STT if delivery) + 50% round-trip brokerage/exchange/SEBI/GST/slippage.
    - SELL pays DP charges + sell-side STT (all STT for intraday MIS) + 50% round-trip fees/slippage.
    """
    is_delivery = product.lower() == "cash"
    friction = calculate_indian_market_friction(
        entry_price=fill_price,
        exit_price=fill_price,
        quantity=quantity,
        is_delivery=is_delivery,
    )
    shared_half = (
        float(friction.get("brokerage", 0.0))
        + float(friction.get("exchange_charges", 0.0))
        + float(friction.get("gst", 0.0))
        + float(friction.get("sebi_charges", 0.0))
        + float(friction.get("slippage_cost", 0.0))
    ) / 2.0
    if action.upper() == "BUY":
        stt_leg = (float(friction.get("stt", 0.0)) / 2.0) if is_delivery else 0.0
        stamp_leg = float(friction.get("stamp_duty", 0.0))
        return round(shared_half + stt_leg + stamp_leg, 2)
    stt_leg = (float(friction.get("stt", 0.0)) / 2.0) if is_delivery else float(friction.get("stt", 0.0))
    dp_leg = float(friction.get("dp_charges", 0.0))
    return round(shared_half + stt_leg + dp_leg, 2)


def _apply_paper_position_fill(
    db: Any,
    user_id: str,
    clean_sym: str,
    exchange: str,
    act: str,
    product: str,
    quantity: int,
    fill_price: float,
) -> Dict[str, Any]:
    """
    Applies a simulated fill across long, short (MIS only), and closing/flipping positions
    with exact capital conservation (no phantom cash on short sells).
    """
    cash_balance = DEFAULT_PAPER_CASH
    try:
        prof_res = db.table("profiles").select("paper_cash_balance").eq("id", user_id).execute()
        if prof_res.data and prof_res.data[0].get("paper_cash_balance") is not None:
            cash_balance = float(prof_res.data[0]["paper_cash_balance"])
    except Exception as e:
        logger.debug(f"Paper cash lookup note: {e}")

    existing = None
    old_qty = 0
    old_avg = 0.0
    old_real = 0.0
    try:
        pos_res = (
            db.table("paper_positions")
            .select("id, quantity, average_buy_price, realized_pnl")
            .eq("user_id", user_id)
            .eq("symbol", clean_sym)
            .execute()
        )
        rows = getattr(pos_res, "data", None) or []
        if rows:
            existing = rows[0]
            old_qty = int(existing.get("quantity") or 0)
            old_avg = float(existing.get("average_buy_price") or 0.0)
            old_real = float(existing.get("realized_pnl") or 0.0)
    except Exception as e:
        logger.debug(f"Paper position lookup note: {e}")

    leg_friction = _compute_leg_friction(fill_price, quantity, act, product)
    is_delivery = product.lower() == "cash"

    if act == "SELL":
        if is_delivery and old_qty < quantity:
            return {
                "status": "error",
                "message": (
                    f"Insufficient paper holdings for delivery SELL of {clean_sym} "
                    f"(Held: {max(0, old_qty)}, Requested: {quantity}). Use Margin (MIS) for intraday shorting."
                ),
            }
        close_long_qty = min(quantity, old_qty) if old_qty > 0 else 0
        open_short_qty = max(0, quantity - close_long_qty)
        # Credit proceeds ONLY for held long shares sold; MIS shorts block 20% margin instead of minting phantom cash
        long_proceeds = round(close_long_qty * fill_price, 2)
        projected_cash = round(cash_balance + long_proceeds - leg_friction, 2)
        if open_short_qty > 0:
            short_margin_req = round(open_short_qty * fill_price * 0.20, 2)
            if projected_cash < short_margin_req:
                return {
                    "status": "error",
                    "message": (
                        f"Insufficient paper margin for short SELL of {clean_sym} "
                        f"(Available after fees: ₹{projected_cash:,.2f}, Required 20% MIS margin: ₹{short_margin_req:,.2f})."
                    ),
                }

        new_qty = old_qty - quantity
        if new_qty > 0:
            new_avg = old_avg
        elif new_qty == 0:
            new_avg = 0.0
        else:
            existing_short_qty = abs(old_qty) if old_qty < 0 else 0
            new_short_total = existing_short_qty + open_short_qty
            new_avg = round(
                ((existing_short_qty * old_avg) + (open_short_qty * fill_price)) / max(1, new_short_total),
                2,
            )

        close_friction = leg_friction if open_short_qty == 0 else round(leg_friction * (close_long_qty / max(1, quantity)), 2)
        trade_real = (
            round(((fill_price - old_avg) * close_long_qty) - close_friction, 2)
            if close_long_qty > 0 and old_avg > 0
            else round(-leg_friction, 2)
        )
        cash_balance = projected_cash
    else:
        cover_short_qty = min(quantity, abs(old_qty)) if old_qty < 0 else 0
        open_long_qty = max(0, quantity - cover_short_qty)
        short_cover_pnl = round((old_avg - fill_price) * cover_short_qty, 2) if cover_short_qty > 0 else 0.0
        long_cost = round(open_long_qty * fill_price, 2)
        projected_cash = round(cash_balance + short_cover_pnl - long_cost - leg_friction, 2)
        if projected_cash < 0:
            required_cash = round(long_cost + leg_friction - short_cover_pnl, 2)
            return {
                "status": "error",
                "message": f"Insufficient paper cash balance (Available: ₹{cash_balance:,.2f}, Required: ₹{required_cash:,.2f}).",
            }

        new_qty = old_qty + quantity
        if new_qty > 0:
            existing_long_qty = old_qty if old_qty > 0 else 0
            new_avg = round(
                ((existing_long_qty * old_avg) + (open_long_qty * fill_price)) / max(1, new_qty),
                2,
            )
        elif new_qty == 0:
            new_avg = 0.0
        else:
            new_avg = old_avg

        cover_friction = leg_friction if open_long_qty == 0 else round(leg_friction * (cover_short_qty / max(1, quantity)), 2)
        trade_real = round(short_cover_pnl - cover_friction, 2) if cover_short_qty > 0 else 0.0
        cash_balance = projected_cash

    try:
        if existing:
            db.table("paper_positions").update({
                "quantity": new_qty,
                "average_buy_price": new_avg,
                "realized_pnl": round(old_real + trade_real, 2),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("id", existing["id"]).execute()
        else:
            db.table("paper_positions").insert({
                "user_id": user_id,
                "symbol": clean_sym,
                "exchange": exchange or "NSE",
                "quantity": new_qty,
                "average_buy_price": new_avg,
                "realized_pnl": round(trade_real, 2),
            }).execute()
    except Exception as pos_err:
        logger.debug(f"Paper {act} position update note: {pos_err}")

    try:
        db.table("profiles").update({"paper_cash_balance": cash_balance}).eq("id", user_id).execute()
    except Exception as cash_err:
        logger.debug(f"Paper cash update note: {cash_err}")

    return {"status": "ok", "cash_balance": cash_balance, "friction_inr": leg_friction}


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
    Resting non-marketable LIMIT orders enter as status='OPEN' and fill when LTP crosses limit price.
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

    try:
        live_ltp = _resolve_live_paper_price(symbol, None, allow_requested_fallback=False)
    except TypeError:
        live_ltp = _resolve_live_paper_price(symbol, None)
    req_px = float(price or 0.0)

    if norm_ot == "LIMIT":
        if req_px <= 0:
            return {
                "status": "error",
                "message": f"LIMIT order requires a positive price for {clean_sym}.",
            }
        if live_ltp > 0:
            # Marketable LIMIT fills immediately at price-improved LTP; non-marketable LIMIT rests as OPEN
            if act == "BUY":
                is_marketable_limit = req_px >= live_ltp
                fill_price = min(req_px, live_ltp) if is_marketable_limit else req_px
            else:
                is_marketable_limit = req_px <= live_ltp
                fill_price = max(req_px, live_ltp) if is_marketable_limit else req_px
        else:
            # Offline test fallback when market_cache & quote API have no price
            is_marketable_limit = True
            fill_price = req_px
    elif norm_ot == "MARKET":
        fill_price = live_ltp if live_ltp > 0 else _resolve_live_paper_price(symbol, price)
        is_marketable_limit = True
    else:
        # SL-L orders enter as TRIGGER_PENDING until LTP crosses trigger_price
        fill_price = req_px if req_px > 0 else live_ltp
        is_marketable_limit = False

    if fill_price <= 0:
        return {
            "status": "error",
            "message": f"Live market price unavailable for {clean_sym}. Cannot simulate fill under Zero-Default Policy.",
        }

    is_immediate_fill = (norm_ot == "MARKET") or (norm_ot == "LIMIT" and is_marketable_limit)
    cash_balance = DEFAULT_PAPER_CASH
    leg_friction = _compute_leg_friction(fill_price, quantity, act, product)

    if is_immediate_fill:
        settle_res = _apply_paper_position_fill(
            db=db,
            user_id=user_id,
            clean_sym=clean_sym,
            exchange=exchange,
            act=act,
            product=product,
            quantity=quantity,
            fill_price=fill_price,
        )
        if settle_res.get("status") == "error":
            return settle_res
        cash_balance = float(settle_res["cash_balance"])
        leg_friction = float(settle_res["friction_inr"])
    else:
        # Still validate funds/holdings upfront for resting OPEN LIMIT / TRIGGER_PENDING SL-L orders
        try:
            prof_res = db.table("profiles").select("paper_cash_balance").eq("id", user_id).execute()
            if prof_res.data and prof_res.data[0].get("paper_cash_balance") is not None:
                cash_balance = float(prof_res.data[0]["paper_cash_balance"])
        except Exception:
            pass
        if act == "BUY":
            needed = round(fill_price * quantity + leg_friction, 2)
            # Only block if flat/long BUY cannot cover cost (short-cover BUY is reducing risk)
            pos_qty = 0
            try:
                p_res = db.table("paper_positions").select("quantity").eq("user_id", user_id).eq("symbol", clean_sym).execute()
                if p_res.data:
                    pos_qty = int(p_res.data[0].get("quantity") or 0)
            except Exception:
                pass
            if pos_qty >= 0 and cash_balance < needed:
                return {
                    "status": "error",
                    "message": f"Insufficient paper cash balance for pending order (Available: ₹{cash_balance:,.2f}, Required: ₹{needed:,.2f}).",
                }

    order_id = str(uuid4())
    status_val = "FILLED" if is_immediate_fill else ("TRIGGER_PENDING" if norm_ot == "SL-L" else "OPEN")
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
        "broker_raw_response": {"friction_inr": leg_friction if is_immediate_fill else 0.0, "paper_cash_balance": cash_balance},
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
        "fill_price": fill_price if is_immediate_fill else None,
        "friction_inr": leg_friction if is_immediate_fill else 0.0,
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
    exchange: str = "NSE",
) -> None:
    """Updates paper_positions and profiles.paper_cash_balance when a pending SL-L or LIMIT fills."""
    clean_sym = symbol.upper().replace(".NS", "").replace(".BO", "").strip()
    _apply_paper_position_fill(
        db=db,
        user_id=user_id,
        clean_sym=clean_sym,
        exchange=exchange,
        act=action.upper(),
        product=product,
        quantity=quantity,
        fill_price=fill_price,
    )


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
    long_holdings_val = 0.0
    short_unrealized_pnl = 0.0
    try:
        pos_res = db.table("paper_positions").select(
            "id, symbol, exchange, quantity, average_buy_price, realized_pnl, updated_at"
        ).eq("user_id", user_id).execute()
        rows = getattr(pos_res, "data", None) or []
        for r in rows:
            sym = r["symbol"]
            qty = int(r.get("quantity") or 0)
            if qty == 0:
                continue
            avg_p = float(r.get("average_buy_price") or 0.0)
            ltp = _resolve_live_paper_price(sym, avg_p) or avg_p
            if qty > 0:
                curr_val = round(ltp * qty, 2)
                inv_val = round(avg_p * qty, 2)
                pnl = round(curr_val - inv_val, 2)
                long_holdings_val += curr_val
            else:
                abs_qty = abs(qty)
                curr_val = round(ltp * abs_qty, 2)
                inv_val = round(avg_p * abs_qty, 2)
                pnl = round((avg_p - ltp) * abs_qty, 2)
                short_unrealized_pnl += pnl
            pnl_pct = round((pnl / inv_val) * 100.0, 2) if inv_val > 0 else 0.0
            positions.append({
                "symbol": sym,
                "clean_symbol": sym,
                "exchange": r.get("exchange", "NSE"),
                "quantity": qty,
                "side": "SHORT" if qty < 0 else "LONG",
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

    total_holdings_val = round(long_holdings_val, 2)
    total_invested = round(sum(p["avg_price"] * abs(p["quantity"]) for p in positions), 2)
    total_pnl = round(sum(p["pnl"] for p in positions), 2)
    total_pnl_pct = round((total_pnl / total_invested) * 100.0, 2) if total_invested > 0 else 0.0

    return {
        "is_paper": True,
        "paper_cash_balance": round(cash_balance, 2),
        "total_portfolio_value": round(cash_balance + total_holdings_val + short_unrealized_pnl, 2),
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
