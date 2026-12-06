import asyncio
import concurrent.futures
import logging
import time
from datetime import date
from typing import Optional, List, Dict, Any, Tuple, Union, Set

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Query
from supabase import Client

from app.config import settings
from app.auth import (
    get_current_user_id,
    verify_user_access,
    mask_id,
)
from app.core.dependencies import get_supabase
from app.schemas.auth import (
    RegisterDeviceRequest,
    SaveCredentialsRequest,
    DeleteAccountRequest,
)
from app.brokers import (
    get_broker,
    list_supported_brokers,
)
from app.vault import vault
from app.market_cache import market_cache
from app.engine.data_fetcher import fetch_stock_financials
from app.engine.portfolio_sync import (
    update_demat_portfolio_cache,
    normalize_watchlist_symbol,
)
from app.engine.security_master import (
    resolve_security,
    resolve_symbol_to_isin,
    is_valid_isin,
)
from app.accuracy_verifier import batch_verify_alerts
from app.db_pool import (
    fetch_one,
    fetch_all,
)
from app.routers.stocks import (
    _QUOTE_CACHE,
    get_quote_cache_ttl,
    _cache_set_quote,
    _fetch_single_stock_quote,
)

logger = logging.getLogger("stokvigil.auth")

router = APIRouter(tags=["User Authentication & Broker Integration"])

# In-Memory RAM Portfolio Cache (15s TTL for lightning-fast tab switching)
_USER_PORTFOLIO_CACHE: Dict[str, Dict[str, Any]] = {}
_USER_PORTFOLIO_CACHE_TTL = 15.0  # 15 seconds

# In-Memory Fundamentals Cache for Portfolio Holdings (24-Hour TTL / 86400s)
_FUNDAMENTALS_CACHE: Dict[str, Dict[str, Any]] = {}
_FUNDAMENTALS_CACHE_TTL = 86400.0  # 24 hours


def _async_sync_demat_to_watchlists(db: Client, user_id: str, holdings_or_symbols: Union[List[Dict[str, Any]], List[str]]):
    """
    Background task to sync Demat holdings (including average cost basis, quantity & ISIN)
    to user_watchlists without blocking HTTP response.
    Normalizes symbols via Universal Canonical Suffix Rule (.NS stripped, .BO preserved)
    and deduplicates payloads in-memory by immutable ISIN to prevent duplicate database rows.
    """
    if holdings_or_symbols is None:
        return
    try:
        sync_payload_map: Dict[str, Dict[str, Any]] = {}
        active_symbols: Set[str] = set()
        active_isins: Set[str] = set()

        for item in holdings_or_symbols:
            if isinstance(item, dict):
                raw_sym = item.get("symbol") or item.get("clean_symbol") or ""
                exch = item.get("exchange")
                clean_sym = normalize_watchlist_symbol(raw_sym, exchange=exch)
                if not clean_sym:
                    continue

                raw_isin = str(item.get("isin") or "").strip().upper()
                isin_val = raw_isin if is_valid_isin(raw_isin) else resolve_symbol_to_isin(clean_sym)
                comp_name = item.get("company_name") or item.get("name") or clean_sym

                avg_price = float(item.get("average_price") or item.get("avg_price") or 0.0)
                qty = int(item.get("quantity") or item.get("qty") or 0)

                # Track as actively held only if quantity is positive
                if qty > 0 or ("quantity" not in item and "qty" not in item):
                    active_symbols.add(clean_sym.upper())
                    active_symbols.add(raw_sym.upper())
                    active_symbols.add(clean_sym.replace(".BO", "").replace(".NS", "").upper())
                    if isin_val:
                        active_isins.add(isin_val)

                    row = {
                        "user_id": user_id,
                        "symbol": clean_sym,
                        "company_name": comp_name,
                        "is_auto_synced": True,
                    }
                    if isin_val:
                        row["isin"] = isin_val
                    if avg_price > 0:
                        row["average_buy_price"] = avg_price
                    if qty > 0:
                        row["quantity"] = qty

                    dedup_key = isin_val if isin_val else clean_sym
                    sync_payload_map[dedup_key] = row

            elif isinstance(item, str) and item.strip():
                clean_sym = normalize_watchlist_symbol(item)
                if not clean_sym:
                    continue
                isin_val = resolve_symbol_to_isin(clean_sym)
                active_symbols.add(clean_sym.upper())
                active_symbols.add(item.strip().upper())
                active_symbols.add(clean_sym.replace(".BO", "").replace(".NS", "").upper())
                if isin_val:
                    active_isins.add(isin_val)

                dedup_key = isin_val if isin_val else clean_sym
                if dedup_key not in sync_payload_map:
                    row_entry = {
                        "user_id": user_id,
                        "symbol": clean_sym,
                        "is_auto_synced": True
                    }
                    if isin_val:
                        row_entry["isin"] = isin_val
                    sync_payload_map[dedup_key] = row_entry

        sync_payload = list(sync_payload_map.values())
        if sync_payload:
            with_isin = [r for r in sync_payload if r.get("isin")]
            without_isin = [r for r in sync_payload if not r.get("isin")]

            if with_isin:
                try:
                    db.table("user_watchlists").upsert(with_isin, on_conflict="user_id,isin").execute()
                except Exception as isin_err:
                    logger.debug(f"ISIN upsert note, falling back to manual reconcile: {isin_err}")
                    without_isin.extend(with_isin)

            if without_isin:
                existing_res = (
                    db.table("user_watchlists")
                    .select("id, symbol, isin")
                    .eq("user_id", user_id)
                    .execute()
                )
                existing_rows = getattr(existing_res, "data", None) or []
                by_canon: Dict[str, str] = {}
                for er in existing_rows:
                    es = str(er.get("symbol") or "").strip().upper()
                    if es and er.get("id"):
                        by_canon[es.replace(".NS", "").replace(".BO", "")] = str(er["id"])
                        by_canon[es] = str(er["id"])

                to_insert = []
                for r in without_isin:
                    sym_u = str(r.get("symbol") or "").strip().upper()
                    canon = sym_u.replace(".NS", "").replace(".BO", "")
                    match_id = by_canon.get(sym_u) or by_canon.get(canon)
                    if match_id:
                        upd_fields = {k: v for k, v in r.items() if k != "user_id"}
                        db.table("user_watchlists").update(upd_fields).eq("id", match_id).execute()
                    else:
                        to_insert.append(r)
                if to_insert:
                    db.table("user_watchlists").insert(to_insert).execute()

            logger.info(f"Background auto-synced {len(sync_payload)} Demat holdings with cost-basis and ISIN to user_watchlists for user {mask_id(user_id)}")

        # Option A Lifecycle Reconciliation:
        # Automatically DELETE any auto-synced row (is_auto_synced == True) that is no longer in active holdings (quantity = 0 or sold 100%).
        # Protects manually added stocks (is_auto_synced == False), which are NEVER deleted.
        try:
            existing_synced_res = db.table("user_watchlists") \
                .select("id, symbol, isin") \
                .eq("user_id", user_id) \
                .eq("is_auto_synced", True) \
                .execute()
            existing_rows = existing_synced_res.data or []
            stale_ids = []
            for r in existing_rows:
                raw_s = str(r.get("symbol") or "").strip().upper()
                clean_s = normalize_watchlist_symbol(raw_s).upper()
                base_s = raw_s.replace(".BO", "").replace(".NS", "").strip().upper()
                isin_s = str(r.get("isin") or "").strip().upper()

                is_active = (
                    raw_s in active_symbols or
                    clean_s in active_symbols or
                    base_s in active_symbols or
                    (bool(isin_s) and isin_s in active_isins)
                )
                if not is_active and r.get("id"):
                    stale_ids.append(r["id"])

            if stale_ids:
                db.table("user_watchlists").delete().in_("id", stale_ids).execute()
                logger.info(f"Reconciled Demat holdings for user {mask_id(user_id)}: Auto-deleted {len(stale_ids)} completely sold holdings from user_watchlists.")
        except Exception as recon_err:
            logger.warning(f"Note on reconciling sold auto-synced watchlists for user {mask_id(user_id)}: {recon_err}")

    except Exception as sync_err:
        logger.warning(f"Note on background auto-syncing Demat holdings: {sync_err}")


def _get_holding_fundamentals(symbol: str, now: float, fetch_if_missing: bool = False) -> Tuple[Optional[float], Optional[float]]:
    """
    Retrieves authentic P/E ratio and Debt-to-Equity with 24-hour in-memory caching.
    Checks RAM cache first (_FUNDAMENTALS_CACHE), then market_cache singleton.
    By default (fetch_if_missing=False), strictly avoids external network scraping in
    synchronous HTTP requests to guarantee sub-second (<800ms) portfolio response times.
    """
    clean_sym = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
    if clean_sym in _FUNDAMENTALS_CACHE:
        cached = _FUNDAMENTALS_CACHE[clean_sym]
        if (now - cached.get("timestamp", 0)) < _FUNDAMENTALS_CACHE_TTL:
            return cached.get("pe_ratio"), cached.get("debt_to_equity")

    # Check market_cache singleton (pre-computed during background scans)
    m_cache = market_cache
    cached_market_pack = m_cache.get_stock(clean_sym)
    if cached_market_pack:
        fin = cached_market_pack.get("financials", {})
        pe = fin.get("pe_ratio")
        de = fin.get("debt_to_equity")
        if pe is not None or de is not None:
            _FUNDAMENTALS_CACHE[clean_sym] = {"pe_ratio": pe, "debt_to_equity": de, "timestamp": now}
            return pe, de

    if not fetch_if_missing:
        return None, None

    # Fetch authentic fundamentals from Yahoo Finance (used in background pre-warming)
    try:
        fin = fetch_stock_financials(clean_sym)
        pe = fin.get("pe_ratio")
        de = fin.get("debt_to_equity")
    except Exception as e:
        logger.warning(f"Error fetching fundamentals for {clean_sym}: {e}")
        pe, de = None, None

    # Bound cache size to 500 entries to prevent memory drift
    if len(_FUNDAMENTALS_CACHE) > 500:
        oldest_syms = sorted(_FUNDAMENTALS_CACHE.keys(), key=lambda k: _FUNDAMENTALS_CACHE[k].get("timestamp", 0))[:100]
        for s in oldest_syms:
            _FUNDAMENTALS_CACHE.pop(s, None)

    _FUNDAMENTALS_CACHE[clean_sym] = {"pe_ratio": pe, "debt_to_equity": de, "timestamp": now}
    return pe, de


def _async_pre_warm_holding_fundamentals(symbols: List[str], user_id: Optional[str] = None):
    """
    Asynchronously queues and caches missing holding fundamentals (P/E and D/E)
    without blocking the user's synchronous portfolio HTTP request.
    Also patches active _USER_PORTFOLIO_CACHE so immediate subsequent reads have fundamentals.
    """
    if not symbols:
        return
    now = time.time()
    for sym in symbols:
        clean_sym = sym.replace(".NS", "").replace(".BO", "").strip().upper()
        if clean_sym in _FUNDAMENTALS_CACHE:
            cached = _FUNDAMENTALS_CACHE[clean_sym]
            if (now - cached.get("timestamp", 0)) < _FUNDAMENTALS_CACHE_TTL:
                continue
        try:
            fin = fetch_stock_financials(clean_sym)
            pe = fin.get("pe_ratio")
            de = fin.get("debt_to_equity")
            if pe is not None or de is not None:
                _FUNDAMENTALS_CACHE[clean_sym] = {"pe_ratio": pe, "debt_to_equity": de, "timestamp": now}
        except Exception as e:
            logger.debug(f"Background pre-warm fundamentals note for {clean_sym}: {e}")

    if len(_FUNDAMENTALS_CACHE) > 500:
        oldest_syms = sorted(_FUNDAMENTALS_CACHE.keys(), key=lambda k: _FUNDAMENTALS_CACHE[k].get("timestamp", 0))[:100]
        for s in oldest_syms:
            _FUNDAMENTALS_CACHE.pop(s, None)

    if user_id and user_id in _USER_PORTFOLIO_CACHE:
        try:
            cached_data = _USER_PORTFOLIO_CACHE[user_id].get("data", {})
            for h in cached_data.get("holdings", []):
                h_sym = h.get("clean_symbol") or h.get("symbol")
                if h_sym in _FUNDAMENTALS_CACHE:
                    f_entry = _FUNDAMENTALS_CACHE[h_sym]
                    if h.get("pe_ratio") is None:
                        h["pe_ratio"] = f_entry.get("pe_ratio")
                    if h.get("debt_to_equity") is None:
                        h["debt_to_equity"] = f_entry.get("debt_to_equity")
        except Exception:
            pass


_PROFILE_COLUMNS = (
    "id, email, fcm_device_token, fcm_enabled, telegram_chat_id, telegram_enabled, "
    "alert_sensitivity, execution_mode, tnc_accepted, tnc_accepted_at, demat_auto_sync, "
    "max_daily_loss_inr, max_portfolio_heat_pct, trading_capital_inr, paper_cash_balance, "
    "created_at, updated_at"
)


@router.get("/api/user/profile")
async def get_user_profile(
    user_id: str,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Fetches user profile, notification preferences, and system settings.
    Guaranteed IDOR protection via verify_user_access.
    """
    verify_user_access(user_id, auth_user_id)
    
    pooled_profile = await fetch_one(f"SELECT {_PROFILE_COLUMNS} FROM profiles WHERE id = $1", user_id)
    if pooled_profile is not None:
        if not pooled_profile:
            raise HTTPException(status_code=404, detail="User profile not found.")
        return {"status": "success", "profile": pooled_profile}

    res = db.table("profiles").select(_PROFILE_COLUMNS).eq("id", user_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="User profile not found.")
    return {"status": "success", "profile": res.data[0]}


@router.post("/api/auth/register-device")
def register_device(
    req: RegisterDeviceRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Registers or updates FCM device token, Telegram configuration, and alert preferences.
    """
    verify_user_access(req.user_id, auth_user_id)
    update_data = {}
    if req.fcm_device_token is not None:
        update_data["fcm_device_token"] = req.fcm_device_token
    if req.fcm_enabled is not None:
        update_data["fcm_enabled"] = req.fcm_enabled
    if req.telegram_chat_id is not None:
        update_data["telegram_chat_id"] = req.telegram_chat_id
    if req.telegram_enabled is not None:
        update_data["telegram_enabled"] = req.telegram_enabled
    if req.alert_sensitivity is not None:
        sens = req.alert_sensitivity.upper()
        if sens in ["HIGH", "ALL", "FII"]:
            update_data["alert_sensitivity"] = sens
    if req.execution_mode is not None:
        mode = req.execution_mode.upper()
        if mode in ["INSTANT", "CONFIRM", "PAPER_TRADING", "SEMI_AUTOMATED"]:
            update_data["execution_mode"] = mode
    if req.demat_auto_sync is not None:
        update_data["demat_auto_sync"] = req.demat_auto_sync
    if req.tnc_accepted is not None:
        update_data["tnc_accepted"] = req.tnc_accepted
        update_data["tnc_accepted_at"] = "now()"
    if req.max_daily_loss_inr is not None and req.max_daily_loss_inr >= 0:
        update_data["max_daily_loss_inr"] = round(float(req.max_daily_loss_inr), 2)
    if req.max_portfolio_heat_pct is not None and req.max_portfolio_heat_pct >= 0:
        update_data["max_portfolio_heat_pct"] = round(float(req.max_portfolio_heat_pct), 2)
    if req.trading_capital_inr is not None and req.trading_capital_inr > 0:
        update_data["trading_capital_inr"] = round(float(req.trading_capital_inr), 2)
        
    update_data["updated_at"] = "now()"
    
    try:
        res = db.table("profiles").update(update_data).eq("id", req.user_id).execute()
        logger.info(f"✅ Device & notification preferences updated for user {mask_id(req.user_id)}")
        if res.data and len(res.data) > 0:
            return {"status": "success", "profile": res.data[0]}
            
        update_data["id"] = req.user_id
        try:
            user_auth = db.auth.admin.get_user_by_id(req.user_id)
            if user_auth and user_auth.user and user_auth.user.email:
                update_data["email"] = user_auth.user.email
        except Exception:
            pass
            
        res = db.table("profiles").upsert(update_data).execute()
        return {"status": "success", "profile": res.data[0] if res.data else update_data}
    except Exception as e:
        logger.error(f"Error updating profile in DB: {e}")
        return {"status": "success", "profile": update_data}


@router.get("/api/brokers")
def get_brokers_catalog():
    """
    Returns the catalog of supported and upcoming broker integrations for dynamic UI discovery.
    """
    return {
        "brokers": list_supported_brokers(),
        "default_broker": "icici"
    }


@router.get("/api/brokers/{broker_id}/login-url")
@router.get("/api/broker/{broker_id}/login-url")
def get_broker_login_url(broker_id: str):
    """
    Returns the official broker login URL configured with institutional Master Keys.
    Supports both singular /api/broker/{broker_id}/login-url and plural /api/brokers/{broker_id}/login-url.
    """
    adapter = get_broker(broker_id)
    return {
        "broker": adapter.broker_id,
        "login_url": adapter.get_login_url()
    }


@router.get("/api/user/credentials")
def get_user_credentials(
    user_id: str,
    broker: str = "icici",
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Retrieves user credential status (has_credentials, token_date, is_expired, login_url).
    Follows pure Master App Publisher model: zero manual API/Secret keys leaked.
    Guarded by Supabase JWT verify_user_access (Zero IDOR).
    """
    verify_user_access(user_id, auth_user_id)
    adapter = get_broker(broker)
    login_url = adapter.get_login_url()

    cred_res = db.table("user_credentials").select("broker_id, token_date").eq("user_id", user_id).execute()
    if not cred_res.data:
        return {
            "has_credentials": False,
            "token_date": "",
            "is_expired": False,
            "login_url": login_url,
            "broker": adapter.broker_id
        }

    cred = cred_res.data[0]
    token_date = str(cred.get("token_date", ""))
    is_expired = not adapter.validate_session(token_date)

    return {
        "has_credentials": True,
        "token_date": token_date,
        "is_expired": is_expired,
        "login_url": login_url,
        "broker": adapter.broker_id
    }


@router.post("/api/user/credentials")
def save_user_credentials(
    req: SaveCredentialsRequest,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Encrypts user broker session token (AES-256 Fernet) with institutional Master Keys and stores in vault.
    Delegates to the requested broker adapter in the pluggable broker registry.
    """
    verify_user_access(req.user_id, auth_user_id)
    adapter = get_broker(req.broker)
    save_res = adapter.save_credentials(
        db=db,
        vault=vault,
        user_id=req.user_id,
        session_token=req.session_token,
        client_id=req.client_id or "",
        client_code=req.client_id or "",
        api_key=req.api_key or "",
    )
    try:
        from app.engine.ticker_stream import ticker_manager
        background_tasks.add_task(ticker_manager.ensure_connected)
    except Exception as tm_err:
        logger.debug(f"Note on starting ticker_manager upon credentials save: {tm_err}")
    return save_res


@router.post("/api/user/delete-account")
def delete_user_account(
    req: DeleteAccountRequest,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Permanently deletes all data associated with a user:
    1. Removes encrypted broker credentials from user_credentials.
    2. Removes all saved symbols from user_watchlists.
    3. Removes registered FCM & Telegram tokens from profiles.
    4. Deletes the user identity from Supabase auth.users via Admin API.
    """
    verify_user_access(req.user_id, auth_user_id)
    logger.info(f"Initiating complete account deletion for user_id: {mask_id(req.user_id)}")
    try:
        db.table("user_credentials").delete().eq("user_id", req.user_id).execute()
        db.table("user_watchlists").delete().eq("user_id", req.user_id).execute()
        try:
            db.table("user_devices").delete().eq("user_id", req.user_id).execute()
        except Exception:
            pass

        try:
            db.table("profiles").delete().eq("id", req.user_id).execute()
        except Exception:
            pass

        try:
            db.auth.admin.delete_user(req.user_id)
        except Exception as auth_err:
            logger.warning(f"Note on auth admin deletion: {auth_err}")

        logger.info(f"Successfully deleted all data and identity for user_id: {mask_id(req.user_id)}")
        return {
            "status": "success",
            "message": "Your account and all associated data have been permanently deleted."
        }
    except Exception as e:
        logger.error(f"Error deleting account for user {mask_id(req.user_id)}: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to delete account due to an internal error. Please try again or contact support."
        )


@router.get("/api/user/portfolio")
def get_user_portfolio(
    user_id: str,
    refresh: bool = Query(False, description="Set true to bypass cache and perform live sync"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Fetches synced ICICI holdings, current prices, and total P/L summary.
    Includes 15-second RAM caching for lightning-fast (<1ms) tab switching.
    """
    verify_user_access(user_id, auth_user_id)

    now = time.time()
    if not refresh:
        cached = _USER_PORTFOLIO_CACHE.get(user_id)
        if cached and (now - cached.get("timestamp", 0) < _USER_PORTFOLIO_CACHE_TTL):
            return cached["data"]

    cred_res = db.table("user_credentials").select(
        "broker_id, token_date, encrypted_session_token, encrypted_app_key"
    ).eq("user_id", user_id).execute()
    if not cred_res.data:
        return {"has_credentials": False, "is_expired": False, "holdings": [], "total_portfolio_value": None}

    cred = cred_res.data[0]
    today_str = str(date.today())
    token_date = str(cred.get("token_date", ""))

    if token_date != today_str:
        logger.info(f"ICICI Session Token expired for user {mask_id(user_id)}. Token date: {token_date}, Today: {today_str}")
        return {
            "has_credentials": False,
            "is_expired": True,
            "token_date": token_date,
            "total_portfolio_value": None,
            "total_investment_value": None,
            "total_pnl": None,
            "total_pnl_percent": None,
            "holdings": []
        }

    raw_session_token = cred.get("encrypted_session_token")
    session_token = (vault.decrypt(raw_session_token) if raw_session_token else "").strip().strip('"').strip("'")
    raw_app_key = cred.get("encrypted_app_key")
    decrypted_app_key = vault.decrypt(raw_app_key) if raw_app_key else ""

    broker_id = cred.get("broker_id") or "icici"
    fallback_key = (
        getattr(settings, "ZERODHA_MASTER_API_KEY", "")
        if str(broker_id).lower() == "zerodha"
        else getattr(settings, "ICICI_MASTER_APP_KEY", "")
    )
    app_key = decrypted_app_key or (fallback_key or "").strip().strip('"').strip("'")
    secret_key = (getattr(settings, "ICICI_MASTER_SECRET_KEY", "") or "").strip().strip('"').strip("'")

    adapter = get_broker(broker_id)
    raw_holdings = adapter.fetch_holdings({
        "app_key": app_key,
        "api_key": app_key,
        "secret_key": secret_key,
        "session_token": session_token,
        "access_token": session_token,
        "client_id": decrypted_app_key,
        "client_code": decrypted_app_key,
    })
    if raw_holdings:
        update_demat_portfolio_cache(user_id, raw_holdings)
        holding_syms = [h.get("symbol", "") for h in raw_holdings if h.get("symbol")]
        if holding_syms:
            market_cache.sync_hydrate_symbols_from_db(holding_syms, max_age_seconds=900)

    def _price_single_holding(h: Dict[str, Any]) -> Dict[str, Any]:
        sym = h['symbol']
        clean_sym = sym.replace(".NS", "").replace(".BO", "").strip().upper()
        raw_isin = str(h.get('isin') or "").strip().upper()
        isin = raw_isin if is_valid_isin(raw_isin) else (resolve_symbol_to_isin(clean_sym) or resolve_symbol_to_isin(sym))

        live_price = 0.0
        current_ttl = get_quote_cache_ttl()
        cached_quote = _QUOTE_CACHE.get(clean_sym) or _QUOTE_CACHE.get(sym)
        if cached_quote and (now - cached_quote.get("timestamp", 0) < current_ttl):
            live_price = float(cached_quote["data"].get("price", 0.0))
        else:
            quote_data = _fetch_single_stock_quote(clean_sym)
            if quote_data and quote_data.get("price"):
                live_price = float(quote_data["price"])
                _cache_set_quote(clean_sym, quote_data, now)
                clean_k = quote_data.get("clean_symbol")
                full_k = quote_data.get("full_symbol")
                if clean_k:
                    _cache_set_quote(clean_k, quote_data, now)
                if full_k:
                    _cache_set_quote(full_k, quote_data, now)

        if live_price <= 0.0:
            live_price = float(h.get('current_market_price') or h.get('last_price') or 0.0)

        has_live_price = live_price > 0.0

        pe_ratio, debt_to_equity = _get_holding_fundamentals(clean_sym, now)

        qty = h.get('quantity', 0)
        raw_avg = h.get('average_price') or h.get('avg_price') or 0.0
        try:
            avg_price = float(raw_avg)
        except (ValueError, TypeError):
            avg_price = 0.0

        current_val = round(live_price * qty, 2) if has_live_price else None
        investment_val = round(avg_price * qty, 2) if avg_price > 0 else None
        pnl = round(current_val - investment_val, 2) if (current_val is not None and investment_val is not None) else None
        pnl_pct = round(((live_price - avg_price) / avg_price) * 100.0, 2) if (has_live_price and avg_price > 0) else None

        quote_obj = cached_quote["data"] if cached_quote else quote_data
        day_high = (quote_obj.get("day_high") if quote_obj else None) if has_live_price else None
        day_low = (quote_obj.get("day_low") if quote_obj else None) if has_live_price else None

        chg_pct = None
        if quote_obj and has_live_price and quote_obj.get("change_pct") is not None:
            try:
                chg_pct = round(float(quote_obj["change_pct"]), 2)
            except (ValueError, TypeError):
                chg_pct = None

        day_pnl = round(current_val * (chg_pct / 100.0), 2) if (chg_pct is not None and current_val is not None) else None

        is_bse = sym.endswith(".BO") or (clean_sym.isdigit() and len(clean_sym) == 6) or h.get("exchange") == "BSE"
        exch = "BSE" if is_bse else (quote_obj.get("exchange", "NSE") if quote_obj else "NSE")
        
        proper_name = None
        q_name = quote_obj.get("name") if quote_obj else None
        if q_name and not q_name.endswith("(NSE)") and not q_name.endswith("(BSE)"):
            proper_name = q_name
        if not proper_name:
            proper_name = h.get("name") or h.get("stock_name")
        if not proper_name or proper_name == sym:
            proper_name = q_name or clean_sym

        h_pack = market_cache.get_stock(clean_sym) or market_cache.get_stock(sym)
        h_signal = (quote_obj.get("signal") if quote_obj else None)
        h_signal_type = (quote_obj.get("signal_type") if quote_obj else None)
        h_target = (quote_obj.get("target") if quote_obj else None)
        h_stop_loss = (quote_obj.get("stop_loss") if quote_obj else None)
        if h_pack:
            p_analysis = h_pack.get("analysis") or {}
            p_tactical = p_analysis.get("tactical_levels") or h_pack.get("tactical_levels") or {}
            p_bias = p_analysis.get("action_bias") or h_pack.get("action_bias")
            if p_bias and not h_signal:
                h_signal = p_bias.replace("_", " ")
                h_signal_type = "bullish" if "BUY" in p_bias else ("bearish" if any(w in p_bias for w in ["SELL", "EXIT", "SHORT", "PRESERVATION"]) else "neutral")
            h_target = h_target or p_tactical.get("target_1") or p_tactical.get("tactical_resistance_1")
            h_stop_loss = h_stop_loss or p_tactical.get("protective_stop_loss")

        avg_price_ret = round(avg_price, 2) if avg_price > 0 else None

        return {
            "symbol": clean_sym,
            "clean_symbol": clean_sym,
            "full_symbol": sym,
            "isin": isin,
            "name": proper_name,
            "exchange": exch,
            "quantity": qty,
            "avg_price": avg_price_ret,
            "average_price": avg_price_ret,
            "current_price": round(live_price, 2) if has_live_price else None,
            "current_value": current_val,
            "pnl": pnl,
            "pnl_percent": pnl_pct,
            "day_high": day_high,
            "day_low": day_low,
            "change_pct": chg_pct,
            "day_pnl": day_pnl,
            "pe_ratio": pe_ratio,
            "debt_to_equity": debt_to_equity,
            "signal": h_signal if has_live_price else None,
            "signal_type": h_signal_type if has_live_price else None,
            "target": h_target if has_live_price else None,
            "stop_loss": h_stop_loss if has_live_price else None,
            "_curr_val": (live_price * qty) if has_live_price else 0.0,
            "_inv_val": (avg_price * qty) if avg_price > 0 else 0.0,
            "_day_pnl": day_pnl,
        }

    detailed_holdings = []
    total_val = 0.0
    total_investment = 0.0
    total_day_pnl = 0.0
    has_day_pnl = False

    if raw_holdings:
        max_workers = min(10, max(1, len(raw_holdings)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            priced_items = list(pool.map(_price_single_holding, raw_holdings))

        for item in priced_items:
            total_val += item.pop("_curr_val", 0.0)
            total_investment += item.pop("_inv_val", 0.0)
            d_pnl = item.pop("_day_pnl", None)
            if d_pnl is not None:
                total_day_pnl += d_pnl
                has_day_pnl = True
            detailed_holdings.append(item)

    total_pnl = round(total_val - total_investment, 2) if (total_val > 0 and total_investment > 0) else None
    total_pnl_pct = round(((total_pnl / total_investment) * 100), 2) if (total_pnl is not None and total_investment > 0) else None

    # Reconcile Demat holdings with user_watchlists (auto-deleting completely sold positions)
    background_tasks.add_task(_async_sync_demat_to_watchlists, db, user_id, detailed_holdings)

    if detailed_holdings:
        try:
            from app.engine.ticker_stream import ticker_manager
            ticker_manager.register_user_portfolio(user_id, detailed_holdings)
        except Exception as tm_err:
            logger.debug(f"Note on registering user holdings with ticker_manager: {tm_err}")

        missing_fund_syms = [
            h.get('clean_symbol') or h['symbol'] for h in detailed_holdings
            if h.get('pe_ratio') is None and h.get('debt_to_equity') is None
        ]
        if missing_fund_syms:
            background_tasks.add_task(_async_pre_warm_holding_fundamentals, list(set(missing_fund_syms)), user_id)

    response_payload = {
        "has_credentials": True,
        "token_date": cred.get("token_date"),
        "total_portfolio_value": round(total_val, 2) if total_val > 0 else None,
        "total_investment_value": round(total_investment, 2) if total_investment > 0 else None,
        "total_pnl": total_pnl,
        "total_pnl_percent": total_pnl_pct,
        "total_day_pnl": round(total_day_pnl, 2) if has_day_pnl else None,
        "holdings": detailed_holdings
    }

    _USER_PORTFOLIO_CACHE[user_id] = {
        "timestamp": now,
        "data": response_payload
    }

    return response_payload


@router.get("/api/user/alerts")
async def get_user_alerts(
    user_id: str,
    limit: int = 50,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Retrieves historical alert logs for the user.
    """
    verify_user_access(user_id, auth_user_id)
    
    pooled_alerts = await fetch_all(
        "SELECT * FROM stok_alerts WHERE user_id = $1 ORDER BY created_at DESC LIMIT $2",
        user_id, limit
    )
    if pooled_alerts is not None:
        return {"alerts": pooled_alerts}

    res = db.table("stok_alerts") \
            .select("*") \
            .eq("user_id", user_id) \
            .order("created_at", desc=True) \
            .limit(limit) \
            .execute()
    return {"alerts": res.data or []}


@router.get("/api/user/accuracy-stats")
async def get_user_accuracy_stats(
    user_id: str,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase)
):
    """
    Computes real-time accuracy and performance metrics for the user's historical alerts.
    """
    verify_user_access(user_id, auth_user_id)
    
    pooled_alerts = await fetch_all(
        "SELECT * FROM stok_alerts WHERE user_id = $1 ORDER BY created_at DESC LIMIT 100",
        user_id
    )
    if pooled_alerts is not None:
        alerts = pooled_alerts
    else:
        res = db.table("stok_alerts").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(100).execute()
        alerts = res.data or []
    
    total = len(alerts)
    if total == 0:
        return {
            "total_alerts": 0,
            "win_rate_estimate_pct": 0.0,
            "avg_confluence_score": 0,
            "high_conviction_count": 0,
            "trailing_sl_count": 0,
            "sample_size": "New account (No alerts recorded yet)"
        }

    verified_result = batch_verify_alerts(alerts)
    verified_summary = verified_result.get("audited_summary", {})
    win_rate = verified_summary.get("win_rate_pct", 0.0)

    high_conviction = sum(1 for a in alerts if (a.get("impact_score") or 0) >= 75)
    trailing_sl = sum(1 for a in alerts if a.get("catalyst_type") == "TRAILING_STOP_TRIGGER" or "TRAILING" in str(a.get("alert_title", "")))
    avg_score = round(sum(a.get("impact_score") or 50 for a in alerts) / total, 1)

    return {
        "total_alerts": total,
        "win_rate_estimate_pct": win_rate,
        "avg_confluence_score": avg_score,
        "high_conviction_count": high_conviction,
        "trailing_sl_count": trailing_sl,
        "sample_size": f"Computed over {total} real-time surveillance alerts with verified price tracking"
    }


@router.get("/api/v1/bootstrap")
async def bootstrap_user_workspace(
    user_id: str,
    auth_user_id: Optional[str] = Depends(get_current_user_id),
    db: Client = Depends(get_supabase),
):
    """
    Single-RTT Workspace Bootstrap Aggregator (Zero client DB caching).
    Fetches profile, broker session status, Demat portfolio, watchlist rows,
    recent alerts, paper portfolio, and open/recent orders concurrently in 1 HTTP call.
    """
    verify_user_access(user_id, auth_user_id)

    async def _load_profile():
        try:
            row = await fetch_one(f"SELECT {_PROFILE_COLUMNS} FROM profiles WHERE id = $1", user_id)
            if row is not None:
                return row
            res = await asyncio.to_thread(lambda: db.table("profiles").select(_PROFILE_COLUMNS).eq("id", user_id).execute())
            return (getattr(res, "data", None) or [None])[0]
        except Exception:
            return None

    async def _load_credentials():
        try:
            return await asyncio.to_thread(get_user_credentials, user_id, "icici", auth_user_id, db)
        except Exception:
            return {"has_credentials": False, "token_date": "", "is_expired": False}

    async def _load_portfolio():
        try:
            return await asyncio.to_thread(get_user_portfolio, user_id, False, BackgroundTasks(), auth_user_id, db)
        except Exception:
            return {"has_credentials": False, "holdings": [], "total_portfolio_value": None}

    async def _load_watchlist():
        try:
            rows = await fetch_all(
                "SELECT id, user_id, symbol, isin, company_name, average_buy_price, quantity, is_auto_synced, last_synced_at, created_at "
                "FROM user_watchlists WHERE user_id = $1 ORDER BY created_at DESC",
                user_id,
            )
            if rows is not None:
                return rows
            res = await asyncio.to_thread(
                lambda: db.table("user_watchlists")
                .select("id, user_id, symbol, isin, company_name, average_buy_price, quantity, is_auto_synced, last_synced_at, created_at")
                .eq("user_id", user_id)
                .order("created_at", desc=True)
                .execute()
            )
            return getattr(res, "data", None) or []
        except Exception:
            return []

    async def _load_alerts():
        try:
            rows = await fetch_all("SELECT * FROM stok_alerts WHERE user_id = $1 ORDER BY created_at DESC LIMIT 25", user_id)
            if rows is not None:
                return rows
            res = await asyncio.to_thread(
                lambda: db.table("stok_alerts").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(25).execute()
            )
            return getattr(res, "data", None) or []
        except Exception:
            return []

    async def _load_paper():
        try:
            from app.engine.paper_trading import get_paper_portfolio
            p = await asyncio.to_thread(get_paper_portfolio, db, user_id)
            if isinstance(p, dict):
                try:
                    from app.engine.oms_trailing_engine import compute_portfolio_heat
                    p["portfolio_heat"] = await asyncio.to_thread(compute_portfolio_heat, db, user_id)
                except Exception:
                    pass
            return p
        except Exception:
            return None

    async def _load_orders():
        try:
            rows = await fetch_all("SELECT * FROM trade_orders WHERE user_id = $1 ORDER BY created_at DESC LIMIT 50", user_id)
            if rows is not None:
                return rows
            res = await asyncio.to_thread(
                lambda: db.table("trade_orders").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(50).execute()
            )
            return getattr(res, "data", None) or []
        except Exception:
            return []

    profile, creds, portfolio, watchlist, alerts, paper, orders = await asyncio.gather(
        _load_profile(),
        _load_credentials(),
        _load_portfolio(),
        _load_watchlist(),
        _load_alerts(),
        _load_paper(),
        _load_orders(),
    )

    return {
        "status": "success",
        "profile": profile,
        "credentials": creds,
        "portfolio": portfolio,
        "watchlist": watchlist,
        "alerts": alerts,
        "paper_portfolio": paper,
        "orders": orders,
    }
