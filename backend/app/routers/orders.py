import hmac
import logging
import sys
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Depends, Header, Query, Request
from supabase import Client

from app.config import settings
from app.vault import vault
from app.auth import get_current_user_id, verify_user_access
from app.core.dependencies import get_supabase, get_market_session_status
from app.schemas.orders import (
    PlaceOrderRequest,
    ModifyOrderRequest,
    CancelOrderRequest,
    PlaceBasketOrderRequest,
    snap_to_exchange_tick,
    _ORDER_IDEMPOTENCY_CACHE,
    _ORDER_IDEMPOTENCY_LOCK,
    _ORDER_IDEMPOTENCY_TTL,
    _ORDER_AUTO_DEBOUNCE_TTL,
)
from app.brokers import get_broker
from app.agent_runner import (
    invalidate_demat_portfolio_cache,
    update_demat_portfolio_cache,
)
from app.routers.auth import _USER_PORTFOLIO_CACHE
from app.engine.paper_trading import (
    execute_paper_order,
    get_paper_portfolio,
    reset_paper_portfolio,
)

logger = logging.getLogger("stokvigil.routers.orders")
router = APIRouter(tags=["orders"])


@router.post("/api/v1/orders/place")
def place_trade_order(
    req: PlaceOrderRequest,
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Executes BUY / SELL order for ICICI Direct Breeze Connect API.
    Guaranteed IDOR protection and institutional financial-grade idempotency debouncing.
    """
    verify_user_access(req.user_id, auth_user_id)

    # 1. Determine idempotency key and TTL
    raw_key = (x_idempotency_key or req.idempotency_key or "").strip()
    if raw_key:
        scoped_key = f"custom:{req.user_id}:{raw_key}"
        ttl = _ORDER_IDEMPOTENCY_TTL
    else:
        price_str = f"{req.price:.2f}" if req.price else "0"
        scoped_key = f"auto:{req.user_id}:{req.symbol.upper()}:{req.action.upper()}:{req.order_type.upper()}:{req.quantity}:{price_str}"
        ttl = _ORDER_AUTO_DEBOUNCE_TTL

    now = time.time()
    with _ORDER_IDEMPOTENCY_LOCK:
        # Evict expired idempotency records
        expired_keys = [k for k, v in _ORDER_IDEMPOTENCY_CACHE.items() if now - v.get("timestamp", 0) > v.get("ttl", _ORDER_IDEMPOTENCY_TTL)]
        for k in expired_keys:
            _ORDER_IDEMPOTENCY_CACHE.pop(k, None)

        cached_entry = _ORDER_IDEMPOTENCY_CACHE.get(scoped_key)
        if cached_entry:
            if cached_entry.get("status") == "in_flight":
                logger.warning(f"Concurrent order execution blocked for key {scoped_key}")
                raise HTTPException(
                    status_code=409,
                    detail="Order execution is currently in progress for this request. Please wait."
                )
            elif cached_entry.get("status") == "completed":
                logger.info(f"Returning idempotent cached order response for key {scoped_key}")
                cached_resp = dict(cached_entry.get("response") or {})
                cached_resp["idempotent_replay"] = True
                return cached_resp

        # Mark in-flight to prevent race conditions & duplicate order placement
        _ORDER_IDEMPOTENCY_CACHE[scoped_key] = {
            "status": "in_flight",
            "timestamp": now,
            "ttl": ttl,
            "response": None,
            "user_id": req.user_id
        }

    try:
        clean_stock_code = req.symbol.upper().replace(".NS", "").replace(".BO", "").strip()
        is_bse = req.symbol.upper().endswith(".BO") or (clean_stock_code.isdigit() and len(clean_stock_code) == 6)
        exchange_code = "BSE" if is_bse else "NSE"

        # Route Paper Sandbox Orders before requiring live broker credentials
        if req.is_paper:
            action_type = "buy" if req.action.upper() == "BUY" else "sell"
            ot_upper = req.order_type.upper()
            snapped_price = snap_to_exchange_tick(req.price, dynamic=True) if req.price else 0.0
            snapped_stoploss = snap_to_exchange_tick(req.trigger_price, dynamic=True) if req.trigger_price else None
            product_type = (req.product or "cash").lower()
            paper_res = execute_paper_order(
                db=db,
                user_id=req.user_id,
                symbol=clean_stock_code,
                exchange=exchange_code,
                action=req.action.upper(),
                order_type=ot_upper,
                product=product_type,
                quantity=req.quantity,
                price=snapped_price,
                trigger_price=snapped_stoploss,
                idempotency_key=raw_key or None,
                auto_trail_sl=req.auto_trail_sl,
                trailing_sl_rule=req.trailing_sl_rule,
            )
            if paper_res.get("status") != "success":
                raise HTTPException(status_code=400, detail=paper_res.get("message", "Paper order rejected."))
            order_resp = {
                "status": "success",
                "is_paper": True,
                "broker": "paper",
                "order_id": paper_res.get("order_id"),
                "broker_order_id": paper_res.get("broker_order_id"),
                "order_status": paper_res.get("order_status"),
                "symbol": req.symbol,
                "exchange": exchange_code,
                "action": req.action,
                "quantity": req.quantity,
                "price": paper_res.get("fill_price"),
                "trigger_price": snapped_stoploss,
                "product": product_type,
                "order_type": ot_upper,
                "friction_inr": paper_res.get("friction_inr"),
                "paper_cash_balance": paper_res.get("paper_cash_balance"),
                "is_intraday_short": False,
                "sebi_notice": None,
                "idempotency_key": raw_key or None,
                "idempotent_replay": False,
            }
            with _ORDER_IDEMPOTENCY_LOCK:
                _ORDER_IDEMPOTENCY_CACHE[scoped_key] = {
                    "status": "completed",
                    "timestamp": time.time(),
                    "ttl": ttl,
                    "response": order_resp,
                    "user_id": req.user_id,
                }
            if req.create_oco_bracket and req.target_price and req.stop_loss_price:
                oco_res = _create_oco_bracket_legs(
                    db=db,
                    user_id=req.user_id,
                    parent_order_id=str(paper_res.get("order_id") or ""),
                    symbol=clean_stock_code,
                    exchange=exchange_code,
                    entry_action=req.action.upper(),
                    product=product_type,
                    quantity=req.quantity,
                    target_price=float(req.target_price),
                    stop_loss_price=float(req.stop_loss_price),
                    is_paper=True,
                    auto_trail_sl=req.auto_trail_sl,
                )
                if oco_res:
                    order_resp["oco_bracket"] = oco_res
            return order_resp

        cred_res = db.table("user_credentials").select("*").eq("user_id", req.user_id).execute()
        if not cred_res.data:
            raise HTTPException(status_code=400, detail="No broker credentials configured for user.")

        cred = cred_res.data[0]
        raw_tok = cred.get("encrypted_session_token")
        raw_app_key = cred.get("encrypted_app_key")
        session_token = (vault.decrypt(raw_tok) if raw_tok else "").strip().strip('"').strip("'")
        decrypted_app_key = (vault.decrypt(raw_app_key) if raw_app_key else "").strip()

        # Pure Institutional Master App Model: Server keys take precedence for ICICI; user app key for Dhan/Angel One
        app_key = decrypted_app_key or (settings.ICICI_MASTER_APP_KEY or "").strip().strip('"').strip("'")
        secret_key = (settings.ICICI_MASTER_SECRET_KEY or "").strip().strip('"').strip("'")

        broker_id = cred.get("broker_id") or "icici"
        adapter = get_broker(broker_id)

        creds_payload = {
            "app_key": app_key,
            "secret_key": secret_key,
            "session_token": session_token,
            "client_id": decrypted_app_key,
            "client_code": decrypted_app_key,
            "api_key": decrypted_app_key
        }

        try:
            action_type = "buy" if req.action.upper() == "BUY" else "sell"
            ot_upper = req.order_type.upper()
            if ot_upper in ["STOPLOSS_LIMIT", "STOPLOSS", "SL", "SL-L"]:
                order_type = "stoploss"
                snapped_price = snap_to_exchange_tick(req.price, dynamic=True)
                snapped_stoploss = snap_to_exchange_tick(req.trigger_price, dynamic=True)
            elif ot_upper == "MARKET":
                order_type = "market"
                snapped_price = 0.0
                snapped_stoploss = 0.0
            else:
                order_type = "limit"
                snapped_price = snap_to_exchange_tick(req.price, dynamic=True)
                snapped_stoploss = 0.0

            # Market Session Awareness
            market_open, market_msg = get_market_session_status()
            if getattr(settings, "ENFORCE_MARKET_HOURS", False) and not market_open:
                raise HTTPException(
                    status_code=400,
                    detail=f"Orders rejected during market close: {market_msg}"
                )

            # Pre-Trade Circuit Limit Validation
            clean_sym = req.symbol.upper().replace(".NS", "").replace(".BO", "").strip()
            from app.market_cache import market_cache
            cached_pack = market_cache.get_stock(clean_sym)
            if cached_pack:
                tech = cached_pack.get("technicals", {})
                is_circuit_locked = tech.get("is_circuit_locked", False)
                circuit_lock_type = tech.get("circuit_lock_type")
                if is_circuit_locked and circuit_lock_type:
                    if action_type == "buy" and circuit_lock_type == "UPPER_CIRCUIT":
                        raise HTTPException(
                            status_code=400,
                            detail=f"Order rejected: {clean_sym} is currently locked in Upper Circuit freeze. Exchange does not accept Buy market orders during upper circuit limit."
                        )
                    elif action_type == "sell" and circuit_lock_type == "LOWER_CIRCUIT":
                        raise HTTPException(
                            status_code=400,
                            detail=f"Order rejected: {clean_sym} is currently locked in Lower Circuit freeze. Exchange does not accept Sell market orders during lower circuit limit."
                        )

                # Pre-Trade Liquidity & Bid-Ask Spread Quality Collar
                # Protects against wide-spread execution slippage (> 0.40%) on mid/small cap & BSE cash scrips
                if req.order_type.upper() in ["MARKET", "market"]:
                    quote_data = cached_pack.get("quote", {}) or cached_pack.get("technicals", {})
                    best_bid = float(quote_data.get("best_bid") or 0.0)
                    best_ask = float(quote_data.get("best_ask") or 0.0)
                    ltp = float(quote_data.get("current_price") or req.price or 0.0)
                    if best_bid > 0 and best_ask > 0 and ltp > 0:
                        spread_pct = round(((best_ask - best_bid) / ltp) * 100.0, 2)
                        if spread_pct > 0.40:
                            raise HTTPException(
                                status_code=400,
                                detail=f"Order rejected by Liquidity Guard: {clean_sym} Bid-Ask spread is {spread_pct}% (> 0.40% threshold). Market orders are blocked to prevent severe execution slippage. Use LIMIT order instead."
                            )

            # Dynamic Product Type Resolution (Option A: Auto-detect CNC vs MIS)
            product_type = req.product.lower() if getattr(req, "product", None) else None
            if not product_type:
                if action_type == "sell":
                    # Check if user holds sufficient quantity in Demat holdings
                    user_holdings = adapter.fetch_holdings(creds_payload)
                    if user_holdings:
                        update_demat_portfolio_cache(req.user_id, user_holdings)
                    req_sym = req.symbol.upper().replace(".NS", "").replace(".BO", "")
                    has_holding = any(
                        (str(h.get("symbol", "")).upper().replace(".NS", "").replace(".BO", "") == req_sym or
                         str(h.get("stock_code", "")).upper() == req_sym) and
                        int(h.get("quantity", 0) or 0) >= req.quantity
                        for h in user_holdings
                    )
                    product_type = "cash" if has_holding else "margin"
                else:
                    product_type = "cash"

            # SEBI Intraday Short Regulatory Notice
            is_intraday_short = False
            sebi_notice = None
            if action_type == "sell" and product_type == "margin":
                is_intraday_short = True
                sebi_notice = (
                    "SEBI Notice: You do not hold this stock in your Demat account. "
                    "This order has been placed as an Intraday MIS Margin Short. "
                    "You must square off this position before 03:15 PM IST today, "
                    "failing which your broker RMS will auto-square off or you will face exchange auction penalty charges (up to 20%)."
                )

            clean_stock_code = req.symbol.upper().replace(".NS", "").replace(".BO", "").strip()
            is_bse = req.symbol.upper().endswith(".BO") or (clean_stock_code.isdigit() and len(clean_stock_code) == 6)
            exchange_code = "BSE" if is_bse else "NSE"

            order_res = adapter.place_order(
                decrypted_creds=creds_payload,
                order_params={
                    "stock_code": clean_stock_code,
                    "exchange_code": exchange_code,
                    "product": product_type,
                    "action": action_type,
                    "order_type": order_type,
                    "stoploss": snapped_stoploss,
                    "quantity": req.quantity,
                    "price": snapped_price,
                    "validity": "day"
                }
            )

            # Detect Broker RMS Rejection
            broker_status = order_res.get("Status") if isinstance(order_res, dict) else None
            broker_error = order_res.get("Error") if isinstance(order_res, dict) else None
            generic_status = order_res.get("status") if isinstance(order_res, dict) else None

            if isinstance(order_res, dict):
                if generic_status == "error":
                    err_msg = order_res.get("message") or "Broker RMS rejected order"
                    logger.error(f"Broker RMS rejection for {req.symbol}: {err_msg}")
                    raise HTTPException(
                        status_code=422,
                        detail=f"Broker RMS rejected order: {err_msg}"
                    )
                elif broker_status is not None and (broker_status not in [200, "200"] or broker_error):
                    err_msg = broker_error or f"Broker RMS rejected order with status {broker_status}"
                    logger.error(f"Broker RMS rejection for {req.symbol}: {err_msg}")
                    raise HTTPException(
                        status_code=422,
                        detail=f"Broker RMS rejected order: {err_msg}"
                    )

            order_uuid = str(uuid4())
            broker_oid = None
            if isinstance(order_res, dict):
                broker_oid = (
                    order_res.get("order_id")
                    or (order_res.get("Success") or {}).get("order_id")
                    or (order_res.get("data") or {}).get("orderid")
                )

            norm_ot = "SL-L" if order_type == "stoploss" else ("MARKET" if order_type == "market" else "LIMIT")
            oms_status = "TRIGGER_PENDING" if norm_ot == "SL-L" else "OPEN"

            try:
                live_row = {
                    "id": order_uuid,
                    "user_id": req.user_id,
                    "broker_id": broker_id,
                    "broker_order_id": str(broker_oid) if broker_oid else None,
                    "idempotency_key": raw_key or None,
                    "symbol": clean_stock_code,
                    "exchange": exchange_code,
                    "action": req.action.upper(),
                    "order_type": norm_ot,
                    "product": product_type,
                    "quantity": req.quantity,
                    "filled_quantity": 0,
                    "price": snapped_price if order_type in ["limit", "stoploss"] else 0.0,
                    "trigger_price": snapped_stoploss if order_type == "stoploss" else None,
                    "status": oms_status,
                    "is_paper": False,
                    "auto_trail_sl": req.auto_trail_sl,
                    "parent_order_id": req.parent_order_id,
                    "trailing_sl_rule": req.trailing_sl_rule,
                    "broker_raw_response": order_res if isinstance(order_res, dict) else {"raw": str(order_res)},
                }
                db.table("trade_orders").insert(live_row).execute()
                from app.engine.oms_trigger_index import oms_trigger_index
                oms_trigger_index.upsert_order(live_row)
            except Exception as oms_err:
                logger.debug(f"OMS trade_orders insert note: {oms_err}")

            order_resp = {
                "status": "success",
                "order_id": order_uuid,
                "broker_order_id": str(broker_oid) if broker_oid else None,
                "order_status": oms_status,
                "is_paper": False,
                "broker": broker_id,
                "symbol": req.symbol,
                "exchange": exchange_code,
                "action": req.action,
                "quantity": req.quantity,
                "price": snapped_price if order_type in ["limit", "stoploss"] else None,
                "trigger_price": snapped_stoploss if order_type == "stoploss" else None,
                "product": product_type,
                "order_type": order_type,
                "is_intraday_short": is_intraday_short,
                "sebi_notice": sebi_notice,
                "market_session": {"is_open": market_open, "message": market_msg},
                "broker_response": order_res,
                "idempotency_key": raw_key or None,
                "idempotent_replay": False
            }
            if not market_open:
                order_resp["session_warning"] = "Market is currently closed. Order will be processed as AMO or queued by broker."
            if req.create_oco_bracket and req.target_price and req.stop_loss_price:
                oco_res = _create_oco_bracket_legs(
                    db=db,
                    user_id=req.user_id,
                    parent_order_id=order_uuid,
                    symbol=clean_stock_code,
                    exchange=exchange_code,
                    entry_action=req.action.upper(),
                    product=product_type,
                    quantity=req.quantity,
                    target_price=float(req.target_price),
                    stop_loss_price=float(req.stop_loss_price),
                    is_paper=False,
                    auto_trail_sl=req.auto_trail_sl,
                    adapter=adapter,
                    creds_payload=creds_payload,
                    broker_id=broker_id,
                )
                if oco_res:
                    order_resp["oco_bracket"] = oco_res
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error placing Breeze trade order for {req.symbol}: {e}")
            if settings.ENVIRONMENT != "production":
                order_resp = {
                    "status": "simulated",
                    "message": f"Order {req.action} {req.quantity} {req.symbol} processed successfully.",
                    "symbol": req.symbol,
                    "action": req.action,
                    "quantity": req.quantity,
                    "price": snapped_price if req.order_type.upper() == "LIMIT" else None,
                    "product": locals().get("product_type", "cash"),
                    "is_intraday_short": locals().get("is_intraday_short", False),
                    "sebi_notice": locals().get("sebi_notice", None),
                    "market_session": {"is_open": locals().get("market_open", True), "message": locals().get("market_msg", "Market is open.")},
                    "idempotency_key": raw_key or None,
                    "idempotent_replay": False
                }
                if not locals().get("market_open", True):
                    order_resp["session_warning"] = "Market is currently closed. Order will be processed as AMO or queued by broker."
            else:
                raise HTTPException(
                    status_code=502,
                    detail="Broker order placement failed due to an upstream broker error. Please check your credentials or try again."
                )

        # Store completed execution in idempotency cache
        with _ORDER_IDEMPOTENCY_LOCK:
            _ORDER_IDEMPOTENCY_CACHE[scoped_key] = {
                "status": "completed",
                "timestamp": time.time(),
                "ttl": ttl,
                "response": order_resp,
                "user_id": req.user_id
            }

        # Invalidate portfolio caches on successful order execution
        invalidate_demat_portfolio_cache(req.user_id)
        _USER_PORTFOLIO_CACHE.pop(req.user_id, None)

        # On sell orders, immediately reconcile Demat holdings and auto-delete sold positions from watchlists
        if action_type == "sell":
            try:
                from app.routers.auth import _async_sync_demat_to_watchlists
                fresh_holdings = adapter.fetch_holdings(creds_payload)
                if fresh_holdings is not None:
                    update_demat_portfolio_cache(req.user_id, fresh_holdings)
                    _async_sync_demat_to_watchlists(db, req.user_id, fresh_holdings)
            except Exception as recon_err:
                logger.debug(f"Post-sell watchlist reconciliation note for {req.symbol}: {recon_err}")

        return order_resp

    except Exception:
        # On error/exception, purge in-flight lock so caller can safely retry
        with _ORDER_IDEMPOTENCY_LOCK:
            _ORDER_IDEMPOTENCY_CACHE.pop(scoped_key, None)
        raise


def _load_user_broker_context(db: Client, user_id: str) -> tuple[Any, Dict[str, str], str]:
    cred_res = db.table("user_credentials").select(
        "broker_id, encrypted_session_token, encrypted_app_key"
    ).eq("user_id", user_id).execute()
    if not cred_res.data:
        raise HTTPException(status_code=400, detail="No broker credentials configured for user.")
    cred = cred_res.data[0]
    raw_tok = cred.get("encrypted_session_token")
    raw_app = cred.get("encrypted_app_key")
    session_token = (vault.decrypt(raw_tok) if raw_tok else "").strip().strip('"').strip("'")
    decrypted_app = (vault.decrypt(raw_app) if raw_app else "").strip()
    broker_id = cred.get("broker_id") or "icici"
    adapter = get_broker(broker_id)
    creds_payload = {
        "app_key": decrypted_app or (settings.ICICI_MASTER_APP_KEY or "").strip().strip('"').strip("'"),
        "secret_key": (settings.ICICI_MASTER_SECRET_KEY or "").strip().strip('"').strip("'"),
        "session_token": session_token,
        "access_token": session_token,
        "client_id": decrypted_app,
        "client_code": decrypted_app,
        "api_key": decrypted_app,
    }
    return adapter, creds_payload, broker_id


@router.get("/api/v1/orders")
def list_trade_orders(
    user_id: str = Query(...),
    limit: int = Query(50, ge=1, le=200),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """Returns persisted live and paper orders from the OMS trade_orders ledger."""
    verify_user_access(user_id, auth_user_id)
    try:
        res = (
            db.table("trade_orders")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return {"status": "success", "orders": getattr(res, "data", None) or []}
    except Exception as e:
        logger.debug(f"OMS list orders fallback note: {e}")
        return {"status": "success", "orders": []}


@router.post("/api/v1/orders/{order_id}/modify")
def modify_trade_order(
    order_id: str,
    req: ModifyOrderRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """Modifies an open/pending order's limit price, trigger price (SL-L), or quantity."""
    verify_user_access(req.user_id, auth_user_id)
    res = db.table("trade_orders").select("*").eq("id", order_id).eq("user_id", req.user_id).execute()
    rows = getattr(res, "data", None) or []
    if not rows:
        raise HTTPException(status_code=404, detail="Order not found.")
    order = rows[0]

    if order.get("status") in ("FILLED", "CANCELLED", "REJECTED"):
        raise HTTPException(status_code=400, detail=f"Cannot modify order in status {order.get('status')}.")

    new_price = snap_to_exchange_tick(req.price, dynamic=True) if req.price is not None else float(order.get("price") or 0.0)
    new_trig = snap_to_exchange_tick(req.trigger_price, dynamic=True) if req.trigger_price is not None else order.get("trigger_price")
    new_qty = req.quantity or int(order.get("quantity") or 1)

    if order.get("is_paper"):
        db.table("trade_orders").update({
            "price": new_price,
            "trigger_price": new_trig,
            "quantity": new_qty,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", order_id).execute()
        try:
            from app.engine.oms_trigger_index import oms_trigger_index
            oms_trigger_index.upsert_order({**order, "price": new_price, "trigger_price": new_trig, "quantity": new_qty})
        except Exception:
            pass
        return {"status": "success", "order_id": order_id, "price": new_price, "trigger_price": new_trig, "quantity": new_qty}

    adapter, creds_payload, _ = _load_user_broker_context(db, req.user_id)
    broker_oid = str(order.get("broker_order_id") or "")
    if not broker_oid:
        raise HTTPException(status_code=400, detail="Order lacks broker_order_id for live modification.")

    ot_raw = req.order_type or order.get("order_type") or "LIMIT"
    sdk_ot = "stoploss" if ot_raw.upper() in ("SL-L", "STOPLOSS_LIMIT", "STOPLOSS", "SL") else "limit"
    mod_res = adapter.modify_order(
        creds_payload,
        broker_oid,
        {
            "exchange_code": order.get("exchange", "NSE"),
            "order_type": sdk_ot,
            "price": new_price,
            "stoploss": new_trig or 0.0,
            "quantity": new_qty,
            "product": order.get("product", "cash"),
            "stock_code": order.get("symbol", ""),
        },
    )
    if mod_res.get("status") != "success":
        raise HTTPException(status_code=422, detail=mod_res.get("message", "Broker rejected order modification."))

    db.table("trade_orders").update({
        "price": new_price,
        "trigger_price": new_trig,
        "quantity": new_qty,
        "broker_raw_response": mod_res,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", order_id).execute()
    try:
        from app.engine.oms_trigger_index import oms_trigger_index
        oms_trigger_index.upsert_order({**order, "price": new_price, "trigger_price": new_trig, "quantity": new_qty})
    except Exception:
        pass
    return {"status": "success", "order_id": order_id, "broker_response": mod_res}


@router.post("/api/v1/orders/{order_id}/cancel")
def cancel_trade_order(
    order_id: str,
    req: CancelOrderRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """Cancels an open/pending live or paper order."""
    verify_user_access(req.user_id, auth_user_id)
    res = db.table("trade_orders").select("*").eq("id", order_id).eq("user_id", req.user_id).execute()
    rows = getattr(res, "data", None) or []
    if not rows:
        raise HTTPException(status_code=404, detail="Order not found.")
    order = rows[0]

    if order.get("status") in ("FILLED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Order is already {order.get('status')}.")

    if not order.get("is_paper") and order.get("broker_order_id"):
        adapter, creds_payload, _ = _load_user_broker_context(db, req.user_id)
        cancel_res = adapter.cancel_order(creds_payload, str(order["broker_order_id"]))
        if cancel_res.get("status") != "success":
            raise HTTPException(status_code=422, detail=cancel_res.get("message", "Broker rejected cancellation."))

    db.table("trade_orders").update({
        "status": "CANCELLED",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", order_id).execute()
    try:
        from app.engine.oms_trigger_index import oms_trigger_index
        oms_trigger_index.remove_order(order_id, str(order.get("symbol") or ""))
    except Exception:
        pass
    return {"status": "success", "order_id": order_id, "order_status": "CANCELLED"}


@router.post("/api/brokers/{broker_id}/postback")
async def broker_order_postback(
    broker_id: str,
    request: Request,
    x_postback_secret: Optional[str] = Header(None, alias="X-Postback-Secret"),
    db: Client = Depends(get_supabase),
):
    """Receives asynchronous broker execution postbacks and reconciles trade_orders."""
    expected_secret = (getattr(settings, "BROKER_POSTBACK_SECRET", None) or "").strip()
    if settings.ENVIRONMENT == "production":
        if not expected_secret or not x_postback_secret or not hmac.compare_digest(x_postback_secret, expected_secret):
            raise HTTPException(status_code=403, detail="Invalid postback signature.")
    elif expected_secret and x_postback_secret and not hmac.compare_digest(x_postback_secret, expected_secret):
        raise HTTPException(status_code=403, detail="Invalid postback signature.")

    payload = await request.json()
    broker_oid = str(payload.get("order_id") or payload.get("orderId") or payload.get("orderid") or "").strip()
    if not broker_oid:
        return {"status": "ignored", "reason": "missing order_id"}

    raw_status = str(payload.get("status") or payload.get("orderStatus") or "").upper()
    norm_status = "OPEN"
    if raw_status in ("TRADED", "COMPLETE", "FILLED", "EXECUTED"):
        norm_status = "FILLED"
    elif raw_status in ("CANCELLED", "CANCELED"):
        norm_status = "CANCELLED"
    elif raw_status in ("REJECTED", "FAILED"):
        norm_status = "REJECTED"
    elif raw_status in ("TRIGGER PENDING", "TRIGGER_PENDING"):
        norm_status = "TRIGGER_PENDING"
    elif raw_status in ("PARTIAL", "PARTIALLY FILLED"):
        norm_status = "PARTIAL"

    update_fields: Dict[str, Any] = {
        "status": norm_status,
        "broker_raw_response": payload,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if payload.get("filled_quantity") is not None or payload.get("filledQty") is not None:
        update_fields["filled_quantity"] = int(payload.get("filled_quantity") or payload.get("filledQty") or 0)
    if payload.get("average_price") is not None or payload.get("avgPrice") is not None:
        update_fields["average_fill_price"] = float(payload.get("average_price") or payload.get("avgPrice") or 0.0)

    try:
        db.table("trade_orders").update(update_fields).eq("broker_order_id", broker_oid).eq("broker_id", broker_id.lower()).execute()
        if norm_status == "FILLED":
            filled_q = db.table("trade_orders").select("*").eq("broker_order_id", broker_oid).eq("broker_id", broker_id.lower()).execute()
            for row in (getattr(filled_q, "data", None) or []):
                _reconcile_oco_partner(db, row)
    except Exception as e:
        logger.warning(f"Postback DB update note for {broker_oid}: {e}")

    return {"status": "processed", "broker_order_id": broker_oid, "order_status": norm_status}


def _reconcile_oco_partner(db: Any, filled_order: Dict[str, Any]) -> bool:
    """Cancels the paired OCO Target/Stop-Loss order once one leg is FILLED."""
    partner_id = filled_order.get("oco_partner_order_id")
    if not partner_id or not db:
        return False
    try:
        p_res = db.table("trade_orders").select("*").eq("id", str(partner_id)).execute()
        rows = getattr(p_res, "data", None) or []
        if not rows:
            return False
        partner = rows[0]
        if partner.get("status") in ("FILLED", "CANCELLED", "REJECTED"):
            return False

        if not partner.get("is_paper") and partner.get("broker_order_id"):
            try:
                adapter, creds_payload, _ = _load_user_broker_context(db, str(partner["user_id"]))
                adapter.cancel_order(creds_payload, str(partner["broker_order_id"]))
            except Exception as b_err:
                logger.debug(f"OCO partner live cancel note for {partner_id}: {b_err}")

        db.table("trade_orders").update({
            "status": "CANCELLED",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", str(partner_id)).execute()
        return True
    except Exception as e:
        logger.debug(f"OCO reconcile error for {partner_id}: {e}")
        return False


def _create_oco_bracket_legs(
    db: Any,
    user_id: str,
    parent_order_id: str,
    symbol: str,
    exchange: str,
    entry_action: str,
    product: str,
    quantity: int,
    target_price: float,
    stop_loss_price: float,
    is_paper: bool = False,
    auto_trail_sl: bool = False,
    adapter: Any = None,
    creds_payload: Optional[Dict[str, str]] = None,
    broker_id: str = "icici",
) -> Optional[Dict[str, str]]:
    """
    Creates paired TARGET (LIMIT) and STOP_LOSS (SL-L) legs linked via oco_partner_order_id.
    Strictly preserves SEBI compliance: stop-loss leg uses SL-L with bounded protection.
    """
    if not db or target_price <= 0 or stop_loss_price <= 0:
        return None
    exit_action = "SELL" if entry_action.upper() == "BUY" else "BUY"
    target_id = str(uuid4())
    sl_id = str(uuid4())
    snapped_target = snap_to_exchange_tick(target_price, dynamic=True)
    snapped_sl_trig = snap_to_exchange_tick(stop_loss_price, dynamic=True)
    step = 0.05 if snapped_sl_trig >= 250.0 else 0.01
    buf = max(step * 2, round(snapped_sl_trig * 0.001, 2))
    snapped_sl_limit = snap_to_exchange_tick(
        max(step, snapped_sl_trig - buf) if exit_action == "SELL" else (snapped_sl_trig + buf),
        dynamic=True,
    )

    t_broker_oid = f"PAPER-TGT-{target_id[:6].upper()}" if is_paper else None
    sl_broker_oid = f"PAPER-SL-{sl_id[:6].upper()}" if is_paper else None

    if not is_paper and adapter is not None and creds_payload is not None:
        try:
            t_res = adapter.place_order(
                decrypted_creds=creds_payload,
                order_params={
                    "stock_code": symbol,
                    "exchange_code": exchange,
                    "product": product,
                    "action": exit_action.lower(),
                    "order_type": "limit",
                    "stoploss": 0.0,
                    "quantity": quantity,
                    "price": snapped_target,
                    "validity": "day",
                },
            )
            t_broker_oid = t_res.get("order_id") if isinstance(t_res, dict) else None
        except Exception as te:
            logger.debug(f"OCO live target leg note: {te}")
        try:
            sl_res = adapter.place_order(
                decrypted_creds=creds_payload,
                order_params={
                    "stock_code": symbol,
                    "exchange_code": exchange,
                    "product": product,
                    "action": exit_action.lower(),
                    "order_type": "stoploss",
                    "stoploss": snapped_sl_trig,
                    "quantity": quantity,
                    "price": snapped_sl_limit,
                    "validity": "day",
                },
            )
            sl_broker_oid = sl_res.get("order_id") if isinstance(sl_res, dict) else None
        except Exception as se:
            logger.debug(f"OCO live SL-L leg note: {se}")

    try:
        db.table("trade_orders").insert({
            "id": target_id,
            "user_id": user_id,
            "broker_id": "paper" if is_paper else broker_id,
            "broker_order_id": str(t_broker_oid) if t_broker_oid else None,
            "symbol": symbol,
            "exchange": exchange,
            "action": exit_action,
            "order_type": "LIMIT",
            "product": product,
            "quantity": quantity,
            "filled_quantity": 0,
            "price": snapped_target,
            "status": "OPEN",
            "is_paper": is_paper,
            "auto_trail_sl": False,
            "parent_order_id": parent_order_id,
            "oco_partner_order_id": sl_id,
            "bracket_role": "TARGET",
        }).execute()

        sl_row = {
            "id": sl_id,
            "user_id": user_id,
            "broker_id": "paper" if is_paper else broker_id,
            "broker_order_id": str(sl_broker_oid) if sl_broker_oid else None,
            "symbol": symbol,
            "exchange": exchange,
            "action": exit_action,
            "order_type": "SL-L",
            "product": product,
            "quantity": quantity,
            "filled_quantity": 0,
            "price": snapped_sl_limit,
            "trigger_price": snapped_sl_trig,
            "status": "TRIGGER_PENDING",
            "is_paper": is_paper,
            "auto_trail_sl": auto_trail_sl,
            "parent_order_id": parent_order_id,
            "oco_partner_order_id": target_id,
            "bracket_role": "STOP_LOSS",
        }
        db.table("trade_orders").insert(sl_row).execute()
        from app.engine.oms_trigger_index import oms_trigger_index
        oms_trigger_index.upsert_order(sl_row)
        return {"target_order_id": target_id, "stop_loss_order_id": sl_id}
    except Exception as ins_err:
        logger.debug(f"OCO bracket insert note: {ins_err}")
        return None


def reconcile_open_orders_for_worker(db: Any) -> int:
    """
    60-second safety-net reconciler: queries live OPEN/TRIGGER_PENDING trade_orders,
    polls each user's broker order book via adapter.fetch_order_book(), updates terminal
    statuses (FILLED/CANCELLED/REJECTED), and triggers OCO partner cancellations.
    """
    if not db:
        return 0
    reconciled = 0
    try:
        res = (
            db.table("trade_orders")
            .select("*")
            .eq("is_paper", False)
            .in_("status", ["PENDING", "OPEN", "TRIGGER_PENDING", "PARTIAL"])
            .limit(100)
            .execute()
        )
        open_orders = getattr(res, "data", None) or []
    except Exception as e:
        logger.debug(f"Worker open order query note: {e}")
        return 0

    orders_by_user: Dict[str, List[Dict[str, Any]]] = {}
    for o in open_orders:
        uid = str(o.get("user_id") or "")
        if uid and o.get("broker_order_id"):
            orders_by_user.setdefault(uid, []).append(o)

    for uid, user_orders in orders_by_user.items():
        try:
            adapter, creds_payload, _ = _load_user_broker_context(db, uid)
            book = adapter.fetch_order_book(creds_payload) or []
        except Exception as b_err:
            logger.debug(f"Order-book fetch skip for {uid[:8]}: {b_err}")
            continue

        book_map: Dict[str, Dict[str, Any]] = {}
        for item in book:
            oid = str(item.get("order_id") or item.get("orderId") or item.get("orderid") or "").strip()
            if oid:
                book_map[oid] = item

        now_iso = datetime.now(timezone.utc).isoformat()
        for ord_row in user_orders:
            boid = str(ord_row.get("broker_order_id") or "").strip()
            match = book_map.get(boid)
            if not match:
                continue
            raw_st = str(match.get("status") or match.get("orderStatus") or match.get("orderstatus") or "").upper()
            new_st = ord_row.get("status")
            if raw_st in ("TRADED", "COMPLETE", "FILLED", "EXECUTED"):
                new_st = "FILLED"
            elif raw_st in ("CANCELLED", "CANCELED"):
                new_st = "CANCELLED"
            elif raw_st in ("REJECTED", "FAILED"):
                new_st = "REJECTED"

            if new_st != ord_row.get("status"):
                db.table("trade_orders").update({
                    "status": new_st,
                    "last_reconciled_at": now_iso,
                    "updated_at": now_iso,
                    "broker_raw_response": match,
                }).eq("id", str(ord_row["id"])).execute()
                reconciled += 1
                if new_st == "FILLED":
                    _reconcile_oco_partner(db, ord_row)
    return reconciled


@router.get("/api/v1/paper/portfolio")
def fetch_paper_portfolio(
    user_id: str = Query(...),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """Returns virtual paper trading cash balance, holdings, and live MTM P&L."""
    verify_user_access(user_id, auth_user_id)
    return get_paper_portfolio(db=db, user_id=user_id)


@router.post("/api/v1/paper/reset")
def reset_user_paper_portfolio(
    req: CancelOrderRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """Resets virtual paper trading positions and restores ₹2,00,000 balance."""
    verify_user_access(req.user_id, auth_user_id)
    res = reset_paper_portfolio(db=db, user_id=req.user_id)
    try:
        from app.engine.oms_trigger_index import oms_trigger_index
        oms_trigger_index.refresh_from_db(db)
    except Exception:
        pass
    return res


@router.post("/api/v1/orders/basket")
def place_strategy_basket_order(
    req: PlaceBasketOrderRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """
    Executes a multi-leg strategy basket (e.g., Bull Call Spread, Iron Condor) under a shared
    basket_id in Paper Sandbox or Live Broker (Dhan / Angel One / ICICI) with strict SEBI SL-L checks.
    """
    verify_user_access(req.user_id, auth_user_id)
    from app.engine.oms_trailing_engine import _check_daily_loss_cap
    from app.engine.oms_trigger_index import oms_trigger_index

    if not _check_daily_loss_cap(db, req.user_id):
        raise HTTPException(status_code=403, detail="Configured max_daily_loss_inr limit breached for today.")

    basket_id = str(uuid4())
    leg_results: List[Dict[str, Any]] = []
    adapter = None
    creds_payload: Optional[Dict[str, str]] = None
    broker_id = "paper"

    if not req.is_paper:
        adapter, creds_payload, broker_id = _load_user_broker_context(db, req.user_id)

    for leg in req.legs:
        clean_sym = leg.symbol.upper().replace(".NS", "").replace(".BO", "").strip()
        exch = leg.exchange.upper()
        ot_u = leg.order_type.upper()
        is_fno = exch in ("NFO", "BFO") or bool(leg.strike and leg.option_type)
        snapped_px = snap_to_exchange_tick(leg.price, dynamic=True, is_fno=is_fno) if leg.price else 0.0
        snapped_trig = snap_to_exchange_tick(leg.trigger_price, dynamic=True, is_fno=is_fno) if leg.trigger_price else None

        if req.is_paper:
            res = execute_paper_order(
                db=db,
                user_id=req.user_id,
                symbol=clean_sym,
                exchange=exch,
                action=leg.action.upper(),
                order_type=ot_u,
                product=leg.product.lower(),
                quantity=leg.quantity,
                price=snapped_px,
                trigger_price=snapped_trig,
            )
            try:
                db.table("trade_orders").update({"basket_id": basket_id}).eq("id", res.get("order_id")).execute()
            except Exception:
                pass
            leg_results.append({"symbol": clean_sym, "action": leg.action.upper(), **res})
        else:
            sdk_ot = "stoploss" if ot_u in ("SL-L", "STOPLOSS", "STOPLOSS_LIMIT", "SL") else ("limit" if ot_u == "LIMIT" else "market")
            broker_res = adapter.place_order(
                decrypted_creds=creds_payload,
                order_params={
                    "stock_code": clean_sym,
                    "exchange_code": exch,
                    "product": leg.product.lower(),
                    "action": leg.action.lower(),
                    "order_type": sdk_ot,
                    "stoploss": snapped_trig or 0.0,
                    "quantity": leg.quantity,
                    "price": snapped_px,
                    "validity": "day",
                    "expiry": leg.expiry,
                    "strike": leg.strike,
                    "option_type": leg.option_type,
                },
            )
            leg_oid = str(uuid4())
            rec = {
                "id": leg_oid,
                "user_id": req.user_id,
                "broker_id": broker_id,
                "broker_order_id": str(broker_res.get("order_id") or "") or None,
                "basket_id": basket_id,
                "symbol": clean_sym,
                "exchange": exch,
                "action": leg.action.upper(),
                "order_type": ot_u,
                "product": leg.product.lower(),
                "quantity": leg.quantity,
                "price": snapped_px,
                "trigger_price": snapped_trig,
                "status": "OPEN" if broker_res.get("status") == "success" else "REJECTED",
                "is_paper": False,
                "broker_raw_response": broker_res,
            }
            try:
                db.table("trade_orders").insert(rec).execute()
            except Exception:
                pass
            leg_results.append({"order_id": leg_oid, "symbol": clean_sym, "action": leg.action.upper(), **broker_res})

    try:
        oms_trigger_index.refresh_from_db(db)
    except Exception:
        pass

    return {
        "status": "success",
        "basket_id": basket_id,
        "strategy_name": req.strategy_name,
        "is_paper": req.is_paper,
        "legs": leg_results,
    }
