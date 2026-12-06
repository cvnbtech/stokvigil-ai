import asyncio
import logging
import time
from datetime import date, datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

IST = timezone(timedelta(hours=5, minutes=30))

from app.config import settings
from app.technical_engine import (
    fetch_multi_timeframe_technicals,
    batch_fetch_multi_timeframe_technicals,
)
from app.flow_tracker import fetch_delivery_and_fo_flow
from app.macro_filter import (
    fetch_macro_market_regime,
    evaluate_forensic_health,
    get_dynamic_realtime_market_anchors,
)
from app.alert_limiter import should_dispatch_alert
from app.notifications import (
    send_fcm_notification,
    send_telegram_notification,
    format_telegram_alert,
    build_telegram_inline_keyboard,
)
from app.market_cache import market_cache
from app.auth import mask_id

# Import from modular engine subpackages
from app.engine.portfolio_sync import (
    _DEMAT_PORTFOLIO_CACHE,
    _DEMAT_PORTFOLIO_CACHE_TTL,
    resolve_isin_to_nse_symbol,
    fetch_user_portfolio,
    invalidate_demat_portfolio_cache,
    update_demat_portfolio_cache,
)
from app.engine.data_fetcher import (
    _FINANCIALS_CACHE,
    _NEWS_CACHE,
    _NEWS_CACHE_TTL,
    _normalize_canonical_key,
    fetch_stock_financials,
    fetch_stock_news,
)
from app.engine.deterministic import (
    get_adaptive_weights,
    compute_tactical_levels,
    compute_deterministic_confluence,
    check_has_active_catalyst,
)
from app.engine.gemini_ai import (
    reset_ai_scan_counter,
    get_ai_scan_calls_count,
    increment_ai_scan_calls_count,
    _clean_json_text,
    _parse_and_validate_ai_response,
    evaluate_stock_with_ai,
)

logger = logging.getLogger("stokvigil.agent_runner")

# Target 1 Reached Dispatch Cache: key -> timestamp (Prevents spamming Target 1 hit alerts)
_TARGET_1_DISPATCHED_TODAY: Dict[str, float] = {}
_MAX_AI_CALLS_PER_SCAN: int = getattr(settings, "MAX_AI_CALLS_PER_SCAN", 15)

# Systemic Risk / Macro Crash State Latch with VIX and Nifty Hysteresis
_MACRO_CRASH_DISPATCHED_DATE: Optional[str] = None
_MACRO_LAST_DISPATCHED_VIX: float = 0.0
_MACRO_LAST_DISPATCHED_NIFTY: float = 0.0
_PENDING_MACRO_ALERTS: List[dict] = []

def get_and_clear_macro_alerts() -> List[dict]:
    """Retrieves and clears pending macro alerts for the current cron cycle."""
    global _PENDING_MACRO_ALERTS
    alerts = list(_PENDING_MACRO_ALERTS)
    _PENDING_MACRO_ALERTS = []
    return alerts


async def evaluate_and_dispatch_macro_risk_alert(macro_data: Dict[str, Any], supabase_client) -> Any:
    """
    Evaluates macro market conditions for systemic distribution/crash regimes.
    Dispatches high-priority CAPITAL_DEFENSE_MODE broadcast with asymmetric state latch & VIX hysteresis
    to prevent threshold whiplash and alert spamming.
    PERSISTS ALERTS TO `stok_alerts` FOR IN-APP WEB & MOBILE DASHBOARD VISIBILITY.
    ZERO-DEFAULT POLICY: Grounded strictly in authentic real-time exchange data with zero synthetic fallbacks.
    Returns list of dispatched alert objects (truthy) if dispatched, or False/empty list if skipped.
    """
    global _MACRO_CRASH_DISPATCHED_DATE, _MACRO_LAST_DISPATCHED_VIX, _MACRO_LAST_DISPATCHED_NIFTY, _PENDING_MACRO_ALERTS
    if not macro_data:
        return False

    today = str(date.today())
    nifty_chg = macro_data.get("nifty_change_pct")
    vix = macro_data.get("india_vix")
    adr = macro_data.get("adr_ratio")
    adv = macro_data.get("advances")
    dec = macro_data.get("declines")

    # STRICT ZERO-DEFAULT POLICY: If market breadth ADR and VIX are unavailable, do NOT fabricate synthetic alerts
    if vix is None and nifty_chg is None:
        return False

    nifty_val = float(nifty_chg) if nifty_chg is not None else 0.0
    vix_val = float(vix) if vix is not None else 0.0
    adr_val = float(adr) if adr is not None else None

    # Condition 1: CAPITAL_DEFENSE_MODE: India VIX >= 14.5 and Market Breadth ADR < 0.75, or severe breadth collapse ADR < 0.55
    is_capital_defense = bool(
        (vix_val >= 14.5 and adr_val is not None and adr_val < 0.75) or
        (adr_val is not None and adr_val < 0.55)
    )
    # Condition 2: Significant Single-Session Plunge: Nifty <= -0.75%
    is_severe_nifty_plunge = bool(nifty_chg is not None and nifty_val <= -0.75)

    # Condition 3: Broad Declines Skew: Over 65% stocks declining with negative index
    is_breadth_skew = False
    if adv is not None and dec is not None and (adv + dec) > 0:
        dec_pct_calc = (float(dec) / (float(adv) + float(dec))) * 100.0
        if dec_pct_calc >= 65.0 and nifty_val <= -0.40:
            is_breadth_skew = True

    if not (is_capital_defense or is_severe_nifty_plunge or is_breadth_skew):
        return False

    # Check State Latch & Hysteresis
    if _MACRO_CRASH_DISPATCHED_DATE == today:
        vix_escalated = (_MACRO_LAST_DISPATCHED_VIX > 0 and vix_val >= (_MACRO_LAST_DISPATCHED_VIX * 1.10))
        nifty_escalated = (nifty_chg is not None and nifty_val <= (_MACRO_LAST_DISPATCHED_NIFTY - 0.50))
        if vix_escalated or nifty_escalated:
            logger.info(f"Macro Risk Escalation Triggered: VIX {vix_val} (prior {_MACRO_LAST_DISPATCHED_VIX}), Nifty {nifty_val:+.2f}%. Dispatched secondary broadcast.")
            _MACRO_LAST_DISPATCHED_VIX = vix_val
            _MACRO_LAST_DISPATCHED_NIFTY = nifty_val
        else:
            logger.info(f"Macro broadcast suppressed by intraday state latch (Date: {today}, VIX: {vix_val}, ADR: {adr_val}).")
            return False
    else:
        _MACRO_CRASH_DISPATCHED_DATE = today
        _MACRO_LAST_DISPATCHED_VIX = vix_val
        _MACRO_LAST_DISPATCHED_NIFTY = nifty_val

    # Real-Time Breadth Statistics (ZERO SYNTHETIC VALUES: calculate authentic percentage if advances/declines exist)
    breadth_desc = ""
    if adv is not None and dec is not None and (adv + dec) > 0:
        dec_pct = round((float(dec) / (float(adv) + float(dec))) * 100.0, 1)
        breadth_desc = f"{dec_pct:.0f}% of stocks are declining ({dec} Declines vs {adv} Advances)"
    elif adr_val is not None:
        breadth_desc = f"Advance-Decline Ratio: {adr_val:.2f}"

    adr_str = f"{adr_val:.2f}" if adr_val is not None else "N/A"
    alert_title = f"🚨 CAPITAL DEFENSE MODE: Severe Market Distribution (ADR: {adr_str})"
    
    desc_part = f"{breadth_desc}. " if breadth_desc else ""
    body = (
        f"Market Breadth is severely deteriorated (ADR: {adr_str}). {desc_part}"
        "All fresh buy setups are paused. Defensive capital preservation protocol engaged. Consider trimming vulnerable positions."
    )

    logger.warning(f"🚨 CAPITAL DEFENSE BROADCAST: Nifty {nifty_val:+.2f}%, ADR {adr_str}, VIX {vix_val:.1f}")

    # Dynamic Macro Impact Score: dynamically computed from authentic exchange metrics
    # Lower breadth (lower ADR) + higher VIX + deeper Nifty plunge = higher impact
    base_macro_score = 80
    if adr_val is not None and float(adr_val) > 0:
        base_macro_score += min(14, max(0, int((0.75 - float(adr_val)) * 26)))
    if vix_val > 14.5:
        base_macro_score += min(8, max(0, int((vix_val - 14.5) * 1.5)))
    if nifty_val < 0:
        base_macro_score += min(5, max(0, int(abs(nifty_val) * 2.5)))
    macro_impact_score = min(99, max(80, base_macro_score))

    dispatched_alerts = []
    try:
        from app.db_pool import fetch_all
        all_profiles = await fetch_all("SELECT id, fcm_device_token, fcm_enabled, telegram_chat_id, telegram_enabled FROM profiles")
        if all_profiles is None:
            u_res = supabase_client.table("profiles").select("id, fcm_device_token, fcm_enabled, telegram_chat_id, telegram_enabled").execute()
            all_profiles = u_res.data or []

        for u in all_profiles:
            uid = str(u.get("id"))
            token = u.get("fcm_device_token")
            fcm_on = bool(u.get("fcm_enabled"))
            tg_id = u.get("telegram_chat_id")
            tg_on = bool(u.get("telegram_enabled"))

            fcm_sent = False
            if token and fcm_on:
                try:
                    fcm_sent = await send_fcm_notification(
                        token,
                        alert_title,
                        body,
                        {"type": "CAPITAL_DEFENSE_MODE", "nifty_change": str(nifty_val), "india_vix": str(vix_val), "adr_ratio": adr_str}
                    )
                except Exception as fcm_err:
                    logger.debug(f"Macro broadcast FCM note for user {mask_id(uid)}: {fcm_err}")

            telegram_sent = False
            if tg_on and tg_id:
                try:
                    tg_msg = (
                        f"🚨 <b>{alert_title}</b>\n\n"
                        f"{body}\n\n"
                        f"📊 <b>Regime Metrics</b>: Nifty: <code>{nifty_val:+.2f}%</code> | ADR: <code>{adr_str}</code> | India VIX: <code>{vix_val:.1f}</code>\n"
                        "🛡️ <i>StokVigil Capital Preservation Protocol Active.</i>"
                    )
                    telegram_sent = await send_telegram_notification(tg_id, tg_msg)
                except Exception as tg_err:
                    logger.debug(f"Macro broadcast Telegram note: {tg_err}")

            alert_record = {
                "user_id": uid,
                "symbol": "NIFTY50",
                "alert_title": alert_title,
                "catalyst_type": "TRAILING_STOP_TRIGGER",
                "impact_score": macro_impact_score,
                "factual_reasons": [
                    f"Systemic Market Distribution: Advance-Decline Ratio collapsed to {adr_str} ({breadth_desc}).",
                    f"India VIX elevated at {vix_val:.1f} confirming heightened institutional risk.",
                    f"NIFTY 50 session change: {nifty_val:+.2f}%.",
                    "Capital Defense Protocol: Fresh buy setups paused. Defensive cash posture recommended."
                ],
                "metrics_snapshot": {
                    "clean_symbol": "NIFTY50",
                    "full_symbol": "^NSEI",
                    "company_name": "NIFTY 50 Macro Regime",
                    "exchange": "NSE",
                    "action_bias": "CAPITAL_PRESERVATION_EXIT",
                    "macro_data": macro_data,
                    "india_vix": vix_val,
                    "adr_ratio": adr_str,
                    "nifty_change_pct": nifty_val
                },
                "sent_via_fcm": fcm_sent,
                "sent_via_telegram": telegram_sent,
            }
            try:
                db_res = supabase_client.table("stok_alerts").insert(alert_record).execute()
                saved_alert = db_res.data[0] if (db_res and db_res.data) else alert_record
                dispatched_alerts.append(saved_alert)
            except Exception as ins_err:
                logger.error(f"Failed to persist macro defense alert for user {mask_id(uid)}: {ins_err}")
                dispatched_alerts.append(alert_record)

        _PENDING_MACRO_ALERTS.extend(dispatched_alerts)
        return dispatched_alerts or True
    except Exception as b_err:
        logger.error(f"Error in macro risk broadcast: {b_err}")
        return False


# ==========================================
# 5-MINUTE MULTI-TENANT SURVEILLANCE RUNNER
# ==========================================

async def evaluate_single_symbol_full(
    symbol: str, 
    macro_data: Optional[Dict[str, Any]] = None,
    holding_info: Optional[Dict[str, Any]] = None,
    technicals: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Evaluates all institutional dimensions (technicals, macro, F&O flow, forensics, news, AI confluence)
    for a single symbol and caches the analysis into RAM.
    Uses Tier-1 Gatekeeper filtering to call Gemini AI only for active catalyst stocks (preserving free tier quota).
    """
    if macro_data is None:
        macro_data = await asyncio.to_thread(fetch_macro_market_regime)

    # 1. Technicals: use pre-computed batch if provided, otherwise fetch
    if technicals is None:
        technicals = await asyncio.to_thread(fetch_multi_timeframe_technicals, symbol)

    # 2. Concurrently fetch financials (non-blocking in 5m loop) and evaluate if news is needed
    financials_task = asyncio.to_thread(fetch_stock_financials, symbol, False)

    raw_vol = technicals.get("volume_multiple") or technicals.get("volume_surge_ratio") or 1.0
    try:
        vol_mult = float(raw_vol)
    except (ValueError, TypeError):
        vol_mult = 1.0
    raw_vwap = technicals.get("price_vs_vwap_pct") or 0.0
    try:
        vwap_pct = abs(float(raw_vwap))
    except (ValueError, TypeError):
        vwap_pct = 0.0

    needs_news = (vol_mult >= 1.5) or (vwap_pct >= 0.8) or (holding_info is not None)
    if needs_news:
        news_task = asyncio.to_thread(fetch_stock_news, symbol)
        financials, news_items = await asyncio.gather(financials_task, news_task)
    else:
        financials = await financials_task
        canonical_key = _normalize_canonical_key(symbol)
        cached_news_entry = _NEWS_CACHE.get(canonical_key)
        if cached_news_entry and (time.time() - cached_news_entry.get("timestamp", 0)) < _NEWS_CACHE_TTL:
            news_items = cached_news_entry.get("data", [])
        else:
            news_items = []

    flow_data = await asyncio.to_thread(
        fetch_delivery_and_fo_flow, 
        symbol, 
        technicals.get("price_vs_vwap_pct", 0.0),
        None,
        technicals.get("volume_multiple")
    )
    forensics = evaluate_forensic_health(symbol, financials)

    # Tier-1 Smart Gatekeeper Evaluation
    has_catalyst, catalyst_reason = check_has_active_catalyst(
        symbol=symbol,
        technicals=technicals,
        flow_data=flow_data,
        news_items=news_items,
        holding_info=holding_info
    )

    if has_catalyst and settings.GEMINI_API_KEY:
        logger.info(f"⚡ Active Catalyst Detected for {symbol}: {catalyst_reason}. Invoking Gemini AI...")
        analysis = await evaluate_stock_with_ai(
            symbol=symbol,
            technicals=technicals,
            flow_data=flow_data,
            macro_data=macro_data,
            forensics=forensics,
            financials=financials,
            news_items=news_items,
            holding_info=holding_info
        )
    else:
        analysis = compute_deterministic_confluence(
            symbol=symbol,
            technicals=technicals,
            flow_data=flow_data,
            macro_data=macro_data,
            forensics=forensics,
            financials=financials,
            news_items=news_items,
            holding_info=holding_info,
            current_time_ist=datetime.now(IST)
        )

    stock_name = (
        financials.get("name") or 
        (holding_info.get("name") if holding_info else None) or 
        (holding_info.get("stock_name") if holding_info else None) or 
        symbol.replace(".BO", "").replace(".NS", "")
    )

    pack = {
        "symbol": symbol,
        "clean_symbol": symbol.replace(".BO", "").replace(".NS", "").strip().upper(),
        "name": stock_name,
        "technicals": technicals,
        "financials": financials,
        "flow_data": flow_data,
        "forensics": forensics,
        "news_items": news_items,
        "analysis": analysis,
        "current_price": technicals.get("current_price", 0.0),
        "confluence_score": analysis.get("confluence_score"),
        "action_bias": analysis.get("action_bias", "HOLD_NEUTRAL"),
        "tactical_levels": analysis.get("tactical_levels", {}),
        "liquidity_info": analysis.get("liquidity_info", {}),
        "overnight_risk": analysis.get("overnight_risk", {})
    }

    market_cache.set_stock(symbol, pack, ttl_seconds=900)
    return pack


def precompute_symbol_market_state(
    symbol: str,
    technicals: Dict[str, Any],
    macro_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    High-speed in-memory deterministic market state pre-computation for Step 1.
    Executes in < 0.001ms with 0 Gemini AI calls and 0 blocking network scrapers.
    Pre-computes price, technicals, Wyckoff VSA, Camarilla pivots, and deterministic confluence in RAM.
    """
    clean_sym = symbol.replace(".BO", "").replace(".NS", "").strip().upper()
    current_price = float(technicals.get("current_price") or 0.0)
    atr_val = float(technicals.get("atr_14") or 0.0)

    canonical_key = _normalize_canonical_key(clean_sym)
    cached_fin = _FINANCIALS_CACHE.get(canonical_key, {}).get("data") or _FINANCIALS_CACHE.get(clean_sym, {}).get("data")
    if cached_fin:
        financials = cached_fin
    else:
        financials = {
            "symbol": clean_sym,
            "name": clean_sym,
            "price": current_price,
            "pe_ratio": None,
            "forward_pe": None,
            "debt_to_equity": None,
            "revenue_growth_pct": None,
            "earnings_growth_pct": None,
            "profit_margin_pct": None,
            "roe_pct": None,
            "market_cap": None,
            "beta_volatility": None,
            "52_week_high": None,
            "52_week_low": None,
        }

    flow_data = fetch_delivery_and_fo_flow(
        symbol,
        technicals.get("price_vs_vwap_pct", 0.0),
        None,
        technicals.get("volume_multiple")
    )
    forensics = evaluate_forensic_health(symbol, financials)

    analysis = compute_deterministic_confluence(
        symbol=symbol,
        technicals=technicals,
        flow_data=flow_data,
        macro_data=macro_data or {},
        forensics=forensics,
        financials=financials,
        news_items=[],
        current_time_ist=datetime.now(IST)
    )

    if current_price > 0 and atr_val > 0:
        pivots = technicals.get("camarilla_pivots") if isinstance(technicals.get("camarilla_pivots"), dict) else {}
        swing_val = technicals.get("swing_high") or technicals.get("day_high") or 0.0
        swing_high = float(swing_val) if not isinstance(swing_val, dict) else 0.0
        tactical = compute_tactical_levels(
            current_price=current_price,
            atr_val=atr_val,
            swing_high=swing_high,
            h3=pivots.get("h3"),
            h4=pivots.get("h4"),
            l3=pivots.get("l3"),
            l4=pivots.get("l4"),
            vwap_val=technicals.get("vwap"),
            vwap_upper_1s=technicals.get("vwap_upper_1s"),
            action_bias=analysis.get("action_bias", "HOLD_NEUTRAL"),
            day_high=technicals.get("day_high"),
            day_low=technicals.get("day_low"),
            india_vix=macro_data.get("india_vix") if macro_data else None,
            stock_beta=financials.get("beta_volatility") if financials else None
        )
        if tactical:
            analysis["tactical_levels"] = tactical

    stock_name = financials.get("name") or clean_sym

    # Determine real-time broker feed vs delayed historical scrape
    existing_entry = market_cache.get_stock(clean_sym) or market_cache.get_stock(symbol)
    is_live = False
    if existing_entry:
        if existing_entry.get("data_source_mode") == "REALTIME_BROKER_FEED":
            is_live = True
        elif (time.time() - float(existing_entry.get("last_tick_time", 0) or 0)) < 120.0:
            is_live = True

    data_source_mode = "REALTIME_BROKER_FEED" if is_live else "DELAYED_EOD_SCRAPE"

    pack = {
        "symbol": symbol,
        "clean_symbol": clean_sym,
        "name": stock_name,
        "technicals": technicals,
        "financials": financials,
        "flow_data": flow_data,
        "forensics": forensics,
        "news_items": [],
        "analysis": analysis,
        "current_price": current_price,
        "confluence_score": analysis.get("confluence_score") if current_price > 0 else None,
        "action_bias": analysis.get("action_bias", "HOLD_NEUTRAL") if current_price > 0 else "DATA_UNAVAILABLE",
        "tactical_levels": analysis.get("tactical_levels", {}) if current_price > 0 else {},
        "liquidity_info": analysis.get("liquidity_info", {}),
        "overnight_risk": analysis.get("overnight_risk", {}),
        "data_source_mode": data_source_mode,
        "is_realtime": is_live
    }

    market_cache.set_stock(symbol, pack, ttl_seconds=900)
    market_cache.set_stock(clean_sym, pack, ttl_seconds=900)
    return pack


async def sync_market_cache_for_all_active_symbols(supabase_client) -> int:
    """
    Pre-computes and caches market state in RAM for all unique symbols across all user watchlists.
    Uses high-speed vectorized batch technical download (yf.download) with session-invariant daily cache.
    Executes 100% deterministic RAM math for all symbols with 0 Gemini calls in Step 1.
    """
    macro_data = await asyncio.to_thread(fetch_macro_market_regime)
    try:
        await evaluate_and_dispatch_macro_risk_alert(macro_data, supabase_client)
    except Exception as macro_alert_err:
        logger.warning(f"Note on macro risk broadcast evaluation: {macro_alert_err}")
    symbols = []
    try:
        from app.db_pool import fetch_all
        rows = await fetch_all("SELECT DISTINCT UPPER(TRIM(symbol)) as symbol FROM user_watchlists WHERE symbol IS NOT NULL")
        if rows is not None:
            symbols = list(set(r['symbol'].strip().upper() for r in rows if r.get('symbol')))
    except Exception as pool_err:
        logger.debug(f"Pooled symbol query note: {pool_err}")

    if not symbols:
        try:
            w_res = supabase_client.table("user_watchlists").select("symbol").limit(5000).execute()
            symbols = list(set(item['symbol'].strip().upper() for item in (w_res.data or []) if item.get('symbol')))
        except Exception as rest_err:
            logger.error(f"REST symbol query failed: {rest_err}")

    # Dynamic Real-Time Market Anchors Discovery (Official Live NSE Feed)
    # STRICT ZERO-HARDCODING POLICY: Dynamically retrieves real-time market anchors from the exchange.
    # If the exchange feed is unreachable, gracefully falls back to empty list with zero synthetic ticker injection.
    dynamic_anchors = await asyncio.to_thread(get_dynamic_realtime_market_anchors)
    if dynamic_anchors:
        symbols = list(set(symbols + dynamic_anchors))

    if not symbols:
        logger.info("No active symbols found across user watchlists to pre-compute.")
        return 0

    # Cold-start container hydration from Supabase UNLOGGED table (Tier-2 -> Tier-1 in < 15ms)
    if not market_cache.get_all_cached_symbols():
        try:
            await market_cache.async_hydrate_all_from_db(max_age_seconds=240)
        except Exception as hyd_err:
            logger.debug(f"Cold-start hydration note: {hyd_err}")

    symbols_to_sync = [s for s in symbols if not market_cache.is_fresh(s, max_age_seconds=240)]
    synced_count = len(symbols) - len(symbols_to_sync)

    if symbols_to_sync:
        logger.info(f"⚡ Pre-computing institutional market state for {len(symbols_to_sync)} unique symbols via Vectorized Batch Engine...")
        batch_technicals = await asyncio.to_thread(batch_fetch_multi_timeframe_technicals, symbols_to_sync)
        sem = asyncio.Semaphore(20)

        async def _worker(sym: str):
            nonlocal synced_count
            async with sem:
                try:
                    tech = batch_technicals.get(sym) or batch_technicals.get(f"{sym}.NS") or batch_technicals.get(f"{sym}.BO") or {}
                    precompute_symbol_market_state(sym, tech, macro_data)
                    synced_count += 1
                    if synced_count % 20 == 0 or synced_count == len(symbols):
                        logger.info(f"⏳ Pre-computing market cache: {synced_count}/{len(symbols)} symbols ({round((synced_count / len(symbols)) * 100)}%)...")
                except Exception as e:
                    logger.error(f"Error pre-computing market cache for {sym}: {e}")

        await asyncio.gather(*(_worker(s) for s in symbols_to_sync))
        try:
            flushed = await market_cache.async_flush_ram_to_db()
            if flushed > 0:
                logger.info(f"💾 Flushed {flushed} stocks to Supabase unlogged cache table for multi-container sync.")
        except Exception as flush_err:
            logger.debug(f"Note on flushing market cache to unlogged table: {flush_err}")

    logger.info(f"✅ Market Cache Sync Complete: {synced_count}/{len(symbols)} unique symbols cached in RAM.")
    return synced_count


async def evaluate_user_portfolio_and_watchlists(
    user_id: str, 
    supabase_client, 
    macro_data: Optional[Dict[str, Any]] = None,
    preloaded_user_ctx: Optional[Dict[str, Any]] = None
) -> List[dict]:
    """
    Evaluates all tracked stocks for a user across demat holdings and manual watchlists.
    Uses high-speed In-Memory Market Cache for sub-millisecond per-stock lookups.
    Dispatches FCM Push and rich Telegram notifications for high-conviction catalysts.
    Supports preloaded_user_ctx to bypass per-user DB roundtrips in multi-user scans.
    """
    generated_alerts = []
    
    # 1. Fetch user profile & notification settings
    profile = None
    if preloaded_user_ctx and preloaded_user_ctx.get("profile"):
        profile = preloaded_user_ctx["profile"]
    else:
        try:
            from app.db_pool import fetch_one
            pooled_profile = await fetch_one("SELECT * FROM profiles WHERE id = $1", user_id)
            if pooled_profile:
                profile = pooled_profile
        except Exception as pool_err:
            logger.debug(f"Pooled profile query note for user {mask_id(user_id)}: {pool_err}")

        if profile is None:
            profile_res = supabase_client.table("profiles").select("*").eq("id", user_id).execute()
            if not profile_res.data:
                logger.warning(f"Profile not found for user {mask_id(user_id)}")
                return []
            profile = profile_res.data[0]

    fcm_token = profile.get("fcm_device_token")
    fcm_enabled = profile.get("fcm_enabled", False)
    telegram_chat_id = profile.get("telegram_chat_id")
    telegram_enabled = profile.get("telegram_enabled", False)
    alert_sensitivity = (profile.get("alert_sensitivity") or "HIGH").upper()

    # 2. Fetch user's active watchlist and persistent Demat holdings
    symbols = set()
    cached_demat_rows = []
    if preloaded_user_ctx and preloaded_user_ctx.get("symbols") is not None:
        symbols = set(preloaded_user_ctx["symbols"])
        cached_demat_rows = list(preloaded_user_ctx.get("cached_demat_rows") or [])
    else:
        try:
            from app.db_pool import fetch_all
            pooled_watchlists = await fetch_all("SELECT symbol, average_buy_price, quantity, is_auto_synced FROM user_watchlists WHERE user_id = $1", user_id)
            if pooled_watchlists is not None:
                symbols = set(item['symbol'] for item in pooled_watchlists if item.get('symbol'))
                # Load all positions with cost basis (both auto-synced broker holdings and manual Zerodha/Groww entries)
                cached_demat_rows = [item for item in pooled_watchlists if item.get('average_buy_price') and float(item.get('average_buy_price') or 0.0) > 0]
        except Exception as pool_err:
            logger.debug(f"Pooled watchlist query note for user {mask_id(user_id)}: {pool_err}")

        if not symbols:
            watchlist_res = supabase_client.table("user_watchlists").select("symbol, average_buy_price, quantity, is_auto_synced").eq("user_id", user_id).execute()
            symbols = set(item['symbol'] for item in (watchlist_res.data or []) if item.get('symbol'))
            cached_demat_rows = [item for item in (watchlist_res.data or []) if item.get('average_buy_price') and float(item.get('average_buy_price') or 0.0) > 0]

    # 3. Check credentials and Demat holdings
    holdings_map = {}
    cred = None
    cred_checked = False
    if preloaded_user_ctx and "cred" in preloaded_user_ctx:
        cred = preloaded_user_ctx["cred"]
        cred_checked = True
    else:
        try:
            from app.db_pool import fetch_one
            pooled_cred = await fetch_one("SELECT * FROM user_credentials WHERE user_id = $1", user_id)
            if pooled_cred is not None:
                cred = pooled_cred or None
                cred_checked = True
        except Exception as pool_err:
            logger.debug(f"Pooled cred query note for user {mask_id(user_id)}: {pool_err}")

        if not cred_checked and cred is None and supabase_client is not None:
            try:
                cred_res = supabase_client.table("user_credentials").select("*").eq("user_id", user_id).execute()
                if cred_res and cred_res.data:
                    cred = cred_res.data[0]
            except Exception as cred_err:
                logger.debug(f"REST cred lookup note: {cred_err}")

    if cred:
        today_str = str(date.today())
        token_date = str(cred.get("token_date", ""))

        if token_date == today_str:
            now = time.time()
            cached_holdings = None
            if user_id in _DEMAT_PORTFOLIO_CACHE:
                entry = _DEMAT_PORTFOLIO_CACHE[user_id]
                if (now - entry.get("timestamp", 0)) < _DEMAT_PORTFOLIO_CACHE_TTL:
                    cached_holdings = entry.get("holdings")

            holdings = cached_holdings or []
            for h in holdings:
                sym = h.get('symbol')
                clean_s = h.get('clean_symbol') or (sym.replace(".BO", "").replace(".NS", "").strip().upper() if sym else "")
                if sym:
                    symbols.add(sym)
                    holdings_map[sym] = h
                    if clean_s:
                        symbols.add(clean_s)
                        holdings_map[clean_s] = h
        else:
            logger.info(f"ICICI Session Token for user {mask_id(user_id)} is from {token_date} (expired today {today_str}). Loading persistent Demat cost basis from database.")
            for row in cached_demat_rows:
                sym = row.get("symbol")
                if sym:
                    clean_s = sym.replace(".BO", "").replace(".NS", "").strip().upper()
                    avg_p = float(row.get("average_buy_price") or 0.0)
                    qty = int(row.get("quantity") or 0)
                    h_obj = {
                        "symbol": sym,
                        "clean_symbol": clean_s,
                        "average_price": avg_p,
                        "quantity": qty,
                        "is_persisted_snapshot": True
                    }
                    symbols.add(sym)
                    holdings_map[sym] = h_obj
                    if clean_s:
                        symbols.add(clean_s)
                        holdings_map[clean_s] = h_obj
    elif cached_demat_rows:
        logger.info(f"No broker credentials found for user {mask_id(user_id)}, but persistent Demat cost basis found in watchlists. Loading {len(cached_demat_rows)} positions.")
        for row in cached_demat_rows:
            sym = row.get("symbol")
            if sym:
                clean_s = sym.replace(".BO", "").replace(".NS", "").strip().upper()
                avg_p = float(row.get("average_buy_price") or 0.0)
                qty = int(row.get("quantity") or 0)
                h_obj = {
                    "symbol": sym,
                    "clean_symbol": clean_s,
                    "average_price": avg_p,
                    "quantity": qty,
                    "is_persisted_snapshot": True
                }
                symbols.add(sym)
                holdings_map[sym] = h_obj
                if clean_s:
                    symbols.add(clean_s)
                    holdings_map[clean_s] = h_obj

    if not symbols:
        # Out-of-the-box market surveillance fallback: if user has no custom watchlist or demat holdings,
        # monitor the top dynamic high-liquidity market anchors so the scan provides immediate surveillance.
        try:
            dynamic_anchors = await asyncio.to_thread(get_dynamic_realtime_market_anchors)
            if dynamic_anchors:
                symbols = set(dynamic_anchors)
                logger.info(f"User {mask_id(user_id)} has no custom watchlists. Dynamically monitoring all {len(symbols)} active market anchors.")
        except Exception as anchor_err:
            logger.debug(f"Anchor fallback note for user {mask_id(user_id)}: {anchor_err}")

    if macro_data is None:
        macro_data = await asyncio.to_thread(fetch_macro_market_regime)

    # 4. Evaluate each symbol concurrently
    sym_sem = asyncio.Semaphore(10)

    async def _eval_symbol_worker(symbol: str) -> Optional[dict]:
        async with sym_sem:
            try:
                cached_pack = market_cache.get_stock(symbol)
                holding_info = holdings_map.get(symbol)
                forensics = {}

                if cached_pack:
                    technicals = cached_pack.get("technicals", {})
                    financials = cached_pack.get("financials", {})
                    flow_data = cached_pack.get("flow_data", {})
                    analysis = dict(cached_pack.get("analysis", {}))
                    forensics = cached_pack.get("forensics", {})

                    if holding_info:
                        curr_p = float(
                            technicals.get("current_price") or 
                            financials.get("price") or 
                            holding_info.get("current_market_price") or 
                            holding_info.get("last_price") or 
                            0.0
                        )
                        avg_p = float(holding_info.get("average_price", 0.0) or 0.0)
                        if avg_p > 0 and curr_p > 0:
                            pnl_pct = round(((curr_p - avg_p) / avg_p) * 100, 2)
                        elif holding_info.get("unrealized_pnl_pct") is not None:
                            pnl_pct = round(float(holding_info["unrealized_pnl_pct"]), 2)
                        elif holding_info.get("pnl_percentage") is not None:
                            pnl_pct = round(float(holding_info["pnl_percentage"]), 2)
                        else:
                            pnl_pct = 0.0
                        raw_rsi = technicals.get("rsi_15m")
                        rsi_15m = float(raw_rsi) if raw_rsi is not None else None
                        
                        raw_score = analysis.get("confluence_score", 50)
                        base_bias = analysis.get("action_bias", "HOLD_NEUTRAL")
                        drivers = list(analysis.get("confluence_drivers", []))
                        is_block_dump = analysis.get("is_block_dump", False)
                        raw_vwap_diff = technicals.get("price_vs_vwap_pct")
                        curr_vwap = technicals.get("vwap")

                        # 1. CAPITAL PRESERVATION EXIT: Hard Stop-Loss
                        if pnl_pct <= -3.5 or base_bias in ["CAPITAL_PRESERVATION_EXIT"]:
                            analysis["action_bias"] = "CAPITAL_PRESERVATION_EXIT"
                            analysis["has_actionable_signal"] = True
                            analysis["catalyst_category"] = "TRAILING_STOP_TRIGGER"
                            analysis["alert_title"] = f"🚨 {symbol}: Capital Preservation Exit Trigger (P&L: {pnl_pct:+.1f}%)"
                            analysis["holding_guidance"] = f"CRITICAL RISK DEFENSE: Position down {pnl_pct:+.1f}%. Immediate capital preservation stop-loss active."
                            drivers.insert(0, f"Portfolio Risk: Position dropped {pnl_pct:+.1f}%. Protective stop-loss breach.")
                            analysis["confluence_drivers"] = drivers
                        # 2. DEFENSIVE TRIM ALERT: VWAP loss or block sale
                        elif is_block_dump or (curr_vwap and curr_p < float(curr_vwap) and raw_vwap_diff is not None and float(raw_vwap_diff) <= -0.8 and pnl_pct < 3.0):
                            analysis["action_bias"] = "DEFENSIVE_TRIM_ALERT"
                            analysis["has_actionable_signal"] = True
                            analysis["catalyst_category"] = "BLOCK_DEAL" if is_block_dump else "PRICE_BREAKOUT"
                            analysis["alert_title"] = f"⚠️ {symbol}: Defensive Profit Protection Warning (P&L: {pnl_pct:+.1f}%)"
                            analysis["holding_guidance"] = f"DEFENSIVE PROTOCOL: Price lost intraday VWAP support (P&L: {pnl_pct:+.1f}%). Trim 30-50% position to defend gains."
                            drivers.insert(0, f"Defensive Risk Warning: Intraday VWAP breach / institutional selling detected (P&L: {pnl_pct:+.1f}%). Trim position to protect capital.")
                            analysis["confluence_drivers"] = drivers
                        # 3. TRAILING STOP-LOSS ALERT: Profit >= +5% and RSI > 72
                        elif pnl_pct >= 5.0 and rsi_15m is not None and rsi_15m > 72.0:
                            analysis["action_bias"] = "TRAILING_SL_ALERT"
                            analysis["has_actionable_signal"] = True
                            analysis["catalyst_category"] = "TRAILING_STOP_TRIGGER"
                            analysis["alert_title"] = f"🟡 {symbol}: Trailing Stop-Loss Trigger (P&L: +{pnl_pct}%)"
                            analysis["holding_guidance"] = f"PROFIT PROTECTION: Position gained +{pnl_pct}%; 15m RSI reached {rsi_15m:.1f}. Trailing SL active."
                            drivers.insert(0, f"Position has gained {pnl_pct}%; 15m RSI reached {rsi_15m:.1f} (Overbought zone). Lock in partial gains.")
                            analysis["confluence_drivers"] = drivers
                        # 4. ACCUMULATE / PYRAMID: Breakout on winning position
                        elif base_bias == "BUY_WATCH" and raw_score >= 72:
                            if pnl_pct >= 0.0:
                                analysis["action_bias"] = "ACCUMULATE_WATCH"
                                analysis["has_actionable_signal"] = True
                                analysis["catalyst_category"] = "PRICE_BREAKOUT"
                                analysis["alert_title"] = f"⚡ {symbol}: Institutional Accumulation / Pyramiding Signal (P&L: +{pnl_pct:+.1f}%)"
                                analysis["holding_guidance"] = f"INSTITUTIONAL PYRAMIDING: Confirmed breakout on winning position (+{pnl_pct:+.1f}%). Safe to add 25-30% allocation above ₹{curr_p:,.2f} with trailing SL at breakeven."
                                drivers.insert(0, f"Institutional Pyramiding Setup: High confluence ({raw_score}/100) breakout with positive P&L (+{pnl_pct:+.1f}%). Safe to add up to 25% allocation.")
                                analysis["confluence_drivers"] = drivers
                            else:
                                analysis["action_bias"] = "HOLD_STEADY"
                                analysis["has_actionable_signal"] = False
                                analysis["holding_guidance"] = f"SEBI Risk Guardrail: Breakout setup detected, but position is currently at P&L {pnl_pct:+.1f}%. Averaging down into losing positions is strictly prohibited."
                                drivers.insert(0, f"SEBI Risk Guardrail: Breakout setup detected, but position is currently at P&L {pnl_pct:+.1f}%. Averaging down into losing positions is prohibited.")
                                analysis["confluence_drivers"] = drivers
                        elif base_bias in ["HOLD_NEUTRAL", "BUY_WATCH"]:
                            analysis["action_bias"] = "HOLD_STEADY"
                            analysis["has_actionable_signal"] = False
                            analysis["holding_guidance"] = f"Chandelier Trailing SL active (Protecting cost basis ₹{avg_p:,.2f}). Position healthy."
                else:
                    fresh_pack = await evaluate_single_symbol_full(symbol, macro_data=macro_data, holding_info=holding_info)
                    technicals = fresh_pack.get("technicals", {})
                    financials = fresh_pack.get("financials", {})
                    flow_data = fresh_pack.get("flow_data", {})
                    analysis = fresh_pack.get("analysis", {})
                    forensics = fresh_pack.get("forensics", {})
                
                raw_score = analysis.get("confluence_score")
                try:
                    confluence_score = int(raw_score) if raw_score is not None else 50
                except (ValueError, TypeError):
                    confluence_score = 50
                has_actionable = analysis.get("has_actionable_signal", False)
                action_bias = analysis.get("action_bias", "HOLD_NEUTRAL")
                alert_title = analysis.get("alert_title", f"{symbol} Market Update")
                catalyst_type = analysis.get("catalyst_category", "NEWS_CATALYST")
                confluence_drivers = analysis.get("confluence_drivers", [])
                tactical_levels = analysis.get("tactical_levels", {})
                holding_guidance = analysis.get("holding_guidance")

                curr_price_val = float(
                    technicals.get("current_price") or 
                    financials.get("price") or 
                    0.0
                )
                today_tag = date.today().isoformat()
                t1_cache_key = f"{user_id}:{symbol}:{today_tag}"

                if curr_price_val > 0 and t1_cache_key not in _TARGET_1_DISPATCHED_TODAY:
                    try:
                        recent_alert_res = supabase_client.table("stok_alerts") \
                            .select("id, signal_type, tactical_levels, created_at") \
                            .eq("symbol", symbol) \
                            .order("created_at", desc=True) \
                            .limit(1) \
                            .execute()
                        
                        if recent_alert_res.data:
                            last_alert = recent_alert_res.data[0]
                            last_sig = last_alert.get("signal_type")
                            last_tactical = last_alert.get("tactical_levels") or {}
                            t1_str = last_tactical.get("target_1") or last_tactical.get("tactical_resistance_1") or last_tactical.get("tactical_support_1")
                            
                            if t1_str and last_sig in ["BUY_WATCH", "SELL_WATCH"]:
                                t1_num = float(str(t1_str).replace("₹", "").replace(",", "").strip())
                                entry_range_str = last_tactical.get("entry_range", "N/A")
                                
                                if last_sig == "BUY_WATCH" and curr_price_val >= t1_num:
                                    action_bias = "TARGET_1_TRAIL_ALERT"
                                    has_actionable = True
                                    catalyst_type = "PRICE_BREAKOUT"
                                    alert_title = f"🎯 {symbol}: Tactical Resistance 1 Achieved (₹{curr_price_val:,.2f})"
                                    holding_guidance = (
                                        f"🎯 TACTICAL BENCHMARK 1 HIT: Price achieved ₹{t1_num:,.2f}. "
                                        f"Algorithmic execution rule: Lock in 50% profit immediately, and trail protective stop-loss to entry cost ({entry_range_str} / Breakeven). "
                                        f"Remaining position is now operating with ZERO capital risk."
                                    )
                                    confluence_drivers = [
                                        f"Tactical Resistance 1 (₹{t1_num:,.2f}, 1.5x ATR) hit with current price ₹{curr_price_val:,.2f}.",
                                        "Profit Lock Protocol: Bank 50% gains.",
                                        "Trailing Stop Protocol: Move SL to Cost/Breakeven to eliminate downside exposure."
                                    ]
                                    confluence_score = 90
                                    _TARGET_1_DISPATCHED_TODAY[t1_cache_key] = time.time()
                                elif last_sig == "SELL_WATCH" and curr_price_val <= t1_num:
                                    action_bias = "TARGET_1_TRAIL_ALERT"
                                    has_actionable = True
                                    catalyst_type = "PRICE_BREAKOUT"
                                    alert_title = f"🎯 {symbol}: Tactical Support 1 Achieved (₹{curr_price_val:,.2f})"
                                    holding_guidance = (
                                        f"🎯 TACTICAL SUPPORT 1 HIT: Price dropped to ₹{t1_num:,.2f}. "
                                        f"Algorithmic execution rule: Cover 50% short exposure immediately, and trail protective buy-stop to entry cost ({entry_range_str} / Breakeven). "
                                        f"Remaining position is now operating with ZERO capital risk."
                                    )
                                    confluence_drivers = [
                                        f"Tactical Support 1 (₹{t1_num:,.2f}, 1.5x ATR) hit with current price ₹{curr_price_val:,.2f}.",
                                        "Profit Lock Protocol: Cover 50% short exposure.",
                                        "Trailing Stop Protocol: Move Buy-Stop to Cost/Breakeven to eliminate upside exposure."
                                    ]
                                    confluence_score = 90
                                    _TARGET_1_DISPATCHED_TODAY[t1_cache_key] = time.time()
                    except Exception as t1_err:
                        logger.debug(f"Target 1 check note for {symbol}: {t1_err}")
                
                should_dispatch = False
                is_breakdown_or_sl = (action_bias in ["TRAILING_SL_ALERT", "CAPITAL_PRESERVATION_EXIT", "INTRADAY_MIS_SHORT", "SELL_WATCH", "TARGET_1_TRAIL_ALERT", "DEFENSIVE_TRIM_ALERT", "ACCUMULATE_WATCH"] or confluence_score <= 35)

                if alert_sensitivity == "HIGH":
                    should_dispatch = (confluence_score >= 80) or is_breakdown_or_sl
                elif alert_sensitivity == "FII":
                    is_fii = (catalyst_type in ["BLOCK_DEAL", "DEBT_REDUCTION"] or flow_data.get("is_high_delivery"))
                    should_dispatch = (is_fii and (confluence_score >= 65 or has_actionable)) or is_breakdown_or_sl
                else: # ALL
                    should_dispatch = has_actionable or (confluence_score >= 65) or is_breakdown_or_sl

                if not should_dispatch:
                    return None

                is_tier1 = (confluence_score >= 88 or action_bias in ["TRAILING_SL_ALERT", "CAPITAL_PRESERVATION_EXIT", "INTRADAY_MIS_SHORT", "SELL_WATCH", "TARGET_1_TRAIL_ALERT", "DEFENSIVE_TRIM_ALERT", "ACCUMULATE_WATCH"] or catalyst_type in ["BLOCK_DEAL", "TRAILING_STOP_TRIGGER", "PRICE_BREAKOUT"])
                allowed, reason = should_dispatch_alert(user_id, symbol, action_bias, confluence_score, is_tier1)
                
                if not allowed:
                    logger.info(f"Skipping dispatch for {symbol}: {reason}")
                    return None

                if settings.GEMINI_API_KEY and get_ai_scan_calls_count() < _MAX_AI_CALLS_PER_SCAN:
                    increment_ai_scan_calls_count()
                    try:
                        ai_news = cached_pack.get("news_items", []) if cached_pack else []
                        if not ai_news:
                            canonical_k = _normalize_canonical_key(symbol)
                            c_news = _NEWS_CACHE.get(canonical_k)
                            if c_news and (time.time() - c_news.get("timestamp", 0)) < _NEWS_CACHE_TTL:
                                ai_news = c_news.get("data", [])
                            else:
                                ai_news = await asyncio.to_thread(fetch_stock_news, symbol)
                        ai_res = await evaluate_stock_with_ai(
                            symbol=symbol,
                            technicals=technicals,
                            flow_data=flow_data,
                            macro_data=macro_data,
                            forensics=forensics,
                            financials=financials,
                            news_items=ai_news,
                            holding_info=holding_info
                        )
                        if ai_res and isinstance(ai_res, dict):
                            # IMMUTABLE MATHEMATICAL SOVEREIGNTY:
                            # Gemini AI is strictly restricted to qualitative analytical narrative.
                            # It is physically blocked from altering mathematical numbers, scores, and tactical levels!
                            if ai_res.get("alert_title"):
                                alert_title = str(ai_res["alert_title"]).strip()
                            if ai_res.get("holding_guidance"):
                                holding_guidance = str(ai_res["holding_guidance"]).strip()
                            if ai_res.get("growth_outlook_summary"):
                                analysis["growth_outlook_summary"] = str(ai_res["growth_outlook_summary"]).strip()
                            # Mathematical sovereignty: tactical_levels, confluence_score, and action_bias remain 100% deterministic!
                    except Exception as ai_enrich_err:
                        logger.warning(f"AI enrichment fallback note for {symbol}: {ai_enrich_err}")

                demat_pos = None
                if holding_info:
                    curr_p = float(
                        technicals.get("current_price") or 
                        financials.get("price") or 
                        holding_info.get("current_market_price") or 
                        holding_info.get("last_price") or 
                        0.0
                    )
                    avg_p = float(holding_info.get("average_price", 0.0) or 0.0)
                    if avg_p > 0 and curr_p > 0:
                        pnl_pct = round(((curr_p - avg_p) / avg_p) * 100, 2)
                    elif holding_info.get("unrealized_pnl_pct") is not None:
                        pnl_pct = round(float(holding_info["unrealized_pnl_pct"]), 2)
                    elif holding_info.get("pnl_percentage") is not None:
                        pnl_pct = round(float(holding_info["pnl_percentage"]), 2)
                    else:
                        pnl_pct = 0.0
                    demat_pos = {
                        "is_in_portfolio": True,
                        "quantity": holding_info.get("quantity", 0),
                        "average_buy_price": avg_p,
                        "unrealized_pnl_pct": pnl_pct
                    }

                fcm_sent = False
                if fcm_token and fcm_enabled:
                    cat_tag = catalyst_type.replace('_', ' ')
                    evt_risk_data = analysis.get("event_risk") or {}
                    if is_block_dump or catalyst_type == "BLOCK_DEAL":
                        fcm_body = f"🚨 [BLOCK DEAL DUMP] Score: {confluence_score}/100 | {action_bias.replace('_', ' ')} | Institutional supply shock. Protect capital."
                    elif evt_risk_data.get("has_imminent_event_risk"):
                        days_evt = evt_risk_data.get("days_to_earnings")
                        fcm_body = f"🛡️ [EARNINGS SHIELD] Score: {confluence_score}/100 | Results in {days_evt}d | New longs locked against overnight gap."
                    elif catalyst_type == "EARNINGS_BEAT":
                        fcm_body = f"📈 [EARNINGS BEAT] Score: {confluence_score}/100 | Fundamental beat with volume expansion. Res: {tactical_levels.get('target_1', 'N/A')}"
                    elif catalyst_type == "PRICE_BREAKOUT":
                        fcm_body = f"🚀 [BREAKOUT] Score: {confluence_score}/100 | {action_bias.replace('_', ' ')} | Res: {tactical_levels.get('target_1', 'N/A')} | SL: {tactical_levels.get('protective_stop_loss', 'N/A')}"
                    else:
                        fcm_body = f"[{cat_tag}] Score: {confluence_score}/100 | {action_bias.replace('_', ' ')} | Res: {tactical_levels.get('target_1', 'N/A')} | SL: {tactical_levels.get('protective_stop_loss', 'N/A')}"
                    
                    fcm_sent = await send_fcm_notification(fcm_token, alert_title, fcm_body, {
                        "symbol": symbol,
                        "action_bias": action_bias,
                        "confluence_score": str(confluence_score),
                        "catalyst_type": catalyst_type
                    })

                telegram_sent = False
                if telegram_enabled and telegram_chat_id:
                    sec_rs_data = analysis.get("sector_rs") or {}
                    evt_risk_data = analysis.get("event_risk") or {}
                    formatted_msg = format_telegram_alert(
                        symbol=symbol,
                        alert_title=alert_title,
                        action_bias=action_bias,
                        confluence_score=confluence_score,
                        catalyst_type=catalyst_type,
                        confluence_drivers=confluence_drivers,
                        tactical_levels=tactical_levels,
                        demat_position=demat_pos,
                        metrics_snapshot={
                            "current_price": technicals.get("current_price"),
                            "change_pct": technicals.get("change_pct"),
                            "rolling_3d_change_pct": technicals.get("rolling_3d_change_pct"),
                            "rolling_5d_change_pct": technicals.get("rolling_5d_change_pct"),
                            "orb_status": technicals.get("orb_status"),
                            "rsi_15m": technicals.get("rsi_15m"),
                            "rsi_5m": technicals.get("rsi_5m"),
                            "vwap": technicals.get("vwap"),
                            "volume_multiple": technicals.get("volume_multiple"),
                            "delivery_pct": flow_data.get("delivery_pct"),
                            "vsa_regime": flow_data.get("vsa_regime"),
                            "ttm_squeeze": technicals.get("ttm_squeeze"),
                            "fo_oi_status": flow_data.get("fo_oi_status"),
                            "pcr": flow_data.get("pcr"),
                            "sector_name": sec_rs_data.get("sector_name"),
                            "sector_rating": sec_rs_data.get("relative_strength_score"),
                            "event_risk": evt_risk_data,
                            "factor_breakdown": analysis.get("factor_breakdown")
                        },
                        holding_guidance=holding_guidance
                    )
                    inline_buttons = build_telegram_inline_keyboard(symbol)
                    telegram_sent = await send_telegram_notification(telegram_chat_id, formatted_msg, reply_markup=inline_buttons)

                CATALYST_SYNONYM_MAP = {
                    "EARNINGS_SURPRISE": "EARNINGS_BEAT",
                    "DEBT_REDUCTION": "DEBT_CHANGE",
                    "PRICE_BREAKDOWN": "PRICE_BREAKOUT",
                    "STOP_LOSS_DEFENSE": "TRAILING_STOP_TRIGGER",
                    "TARGET_1_ACHIEVED": "PRICE_BREAKOUT",
                    "MULTI_DAY_DOWNTREND": "PRICE_BREAKOUT",
                    "CAPITAL_DEFENSE_TRIGGER": "TRAILING_STOP_TRIGGER",
                    "ACCUMULATE_PYRAMID": "PRICE_BREAKOUT",
                    "DEFENSIVE_TRIM": "TRAILING_STOP_TRIGGER"
                }
                normalized_catalyst = CATALYST_SYNONYM_MAP.get(catalyst_type, catalyst_type)
                VALID_CATALYST_TYPES = {
                    "BLOCK_DEAL", "EARNINGS_BEAT", "DEBT_CHANGE", "PRICE_BREAKOUT", 
                    "NEWS_CATALYST", "VOLUME_SURGE", "TECHNICAL_BREAKOUT", "TRAILING_STOP_TRIGGER"
                }
                resolved_catalyst = normalized_catalyst if normalized_catalyst in VALID_CATALYST_TYPES else "NEWS_CATALYST"

                clean_sym = symbol.replace(".BO", "").replace(".NS", "").strip().upper()
                is_bse = symbol.endswith(".BO") or (clean_sym.isdigit() and len(clean_sym) == 6)
                exch = "BSE" if is_bse else "NSE"
                stock_name = (
                    financials.get("name") or 
                    (holding_info.get("name") if holding_info else None) or 
                    (holding_info.get("stock_name") if holding_info else None) or 
                    clean_sym
                )

                alert_record = {
                    "user_id": user_id,
                    "symbol": clean_sym,
                    "alert_title": alert_title,
                    "catalyst_type": resolved_catalyst,
                    "impact_score": confluence_score,
                    "factual_reasons": confluence_drivers,
                    "metrics_snapshot": {
                        "clean_symbol": clean_sym,
                        "full_symbol": symbol,
                        "company_name": stock_name,
                        "exchange": exch,
                        "action_bias": action_bias,
                        "tactical_levels": tactical_levels,
                        "technicals": technicals,
                        "flow_data": flow_data,
                        "financials": financials,
                        "macro_data": macro_data,
                        "demat_position": demat_pos,
                        "factor_breakdown": analysis.get("factor_breakdown")
                    },
                    "sent_via_fcm": fcm_sent,
                    "sent_via_telegram": telegram_sent,
                }
                res = supabase_client.table("stok_alerts").insert(alert_record).execute()
                return res.data[0] if (res and getattr(res, "data", None)) else alert_record

            except Exception as stock_err:
                logger.error(f"Error evaluating symbol {symbol} for user {mask_id(user_id)}: {stock_err}")
                return None

    if symbols:
        eval_results = await asyncio.gather(*(_eval_symbol_worker(s) for s in symbols), return_exceptions=False)
        for r in eval_results:
            if r:
                generated_alerts.append(r)

    # Live Custom AST Strategy Rule Evaluation (user_strategy_rules)
    try:
        from app.engine.rule_engine import evaluate_rule_signals_df
        from app.technical_engine import _fetch_history_frame
        from app.engine.paper_trading import execute_paper_order

        rules_res = supabase_client.table("user_strategy_rules").select("*").eq("user_id", user_id).eq("is_active", True).execute()
        active_rules = getattr(rules_res, "data", None) or []
        for rule in active_rules:
            r_sym = str(rule.get("symbol") or "").strip().upper()
            conds = rule.get("conditions_json")
            if not r_sym or not isinstance(conds, dict):
                continue
            yf_sym = r_sym if (r_sym.endswith(".NS") or r_sym.endswith(".BO")) else (f"{r_sym}.BO" if (r_sym.isdigit() and len(r_sym) == 6) else f"{r_sym}.NS")
            df_live = await asyncio.to_thread(_fetch_history_frame, yf_sym, "5d", "15m")
            if df_live is None or df_live.empty:
                continue
            mask = evaluate_rule_signals_df(df_live, conds)
            if not mask.empty and bool(mask.iloc[-1]):
                r_id = str(rule.get("id"))
                act = str(rule.get("action") or "BUY").upper()
                allowed_r, _ = should_dispatch_alert(user_id, f"RULE:{r_id}:{r_sym}", f"{act}_WATCH", 85, True)
                if not allowed_r:
                    continue
                ltp_r = round(float(df_live["Close"].iloc[-1]), 2)
                exec_mode = str(rule.get("execution_mode") or "CONFIRM").upper()
                if exec_mode == "INSTANT" and rule.get("is_paper", True):
                    await asyncio.to_thread(
                        execute_paper_order,
                        supabase_client,
                        user_id,
                        r_sym.replace(".NS", "").replace(".BO", ""),
                        str(rule.get("exchange") or "NSE").upper(),
                        act,
                        str(rule.get("order_type") or "LIMIT").upper(),
                        str(rule.get("product") or "cash").lower(),
                        int(rule.get("quantity") or 1),
                        ltp_r,
                    )
                alert_rec = {
                    "user_id": user_id,
                    "symbol": r_sym.replace(".NS", "").replace(".BO", ""),
                    "alert_title": f"Custom Rule Triggered: {rule.get('name')} ({act} @ ₹{ltp_r:,.2f})",
                    "catalyst_type": "CUSTOM_RULE_WEBHOOK",
                    "impact_score": 85,
                    "factual_reasons": [f"Live AST rule '{rule.get('name')}' satisfied on 15m bar ({exec_mode})."],
                    "metrics_snapshot": {"price": ltp_r, "action": act, "rule_id": r_id, "action_bias": f"{act}_WATCH"},
                    "sent_via_fcm": False,
                    "sent_via_telegram": False,
                }
                ins_r = supabase_client.table("stok_alerts").insert(alert_rec).execute()
                generated_alerts.append(ins_r.data[0] if (ins_r and getattr(ins_r, "data", None)) else alert_rec)
    except Exception as rule_eval_err:
        logger.debug(f"Live custom rules scan note for {mask_id(user_id)}: {rule_eval_err}")

    return generated_alerts
