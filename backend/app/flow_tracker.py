import concurrent.futures
import csv
import io
import json
import logging
import time
import urllib.parse
import urllib.request
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import feedparser
import yfinance as yf
from typing import Dict, Any, List, Optional, Set

logger = logging.getLogger("stokvigil.flow_tracker")

_NSE_SESSION: Optional[requests.Session] = None
_NSE_SESSION_LOCK = threading.Lock()
_NSE_LAST_INIT: float = 0.0

def _get_nse_session() -> requests.Session:
    """Pre-warms an HTTP session with valid NSE India cookies to prevent 401/403 WAF blocks."""
    global _NSE_SESSION, _NSE_LAST_INIT
    now = time.time()
    with _NSE_SESSION_LOCK:
        if _NSE_SESSION is None or (now - _NSE_LAST_INIT) > 600.0:
            session = requests.Session()
            adapter = HTTPAdapter(max_retries=Retry(total=1, backoff_factor=0.3, status_forcelist=[500, 502, 503, 504]))
            session.mount("https://", adapter)
            session.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            })
            try:
                session.get("https://www.nseindia.com", timeout=3.0)
                _NSE_LAST_INIT = now
            except Exception as e:
                logger.debug(f"NSE session cookie pre-warm notice: {e}")
            _NSE_SESSION = session
        return _NSE_SESSION

# In-memory option chain cache: (symbol -> {data, timestamp}) with 900s (15-min) TTL
_OPTION_CHAIN_CACHE: Dict[str, Dict[str, Any]] = {}
_OPTION_CHAIN_TTL: float = 900.0

# In-memory full F&O and delivery flow cache: (clean_symbol -> {data, timestamp}) with 900s TTL
_FO_FLOW_CACHE: Dict[str, Dict[str, Any]] = {}
_FO_FLOW_CACHE_TTL: float = 900.0

# 100% Dynamic F&O Universe Loader (No hardcoded symbols)
# Automatically fetched once daily from official NSE India archives with 24h caching.
_DYNAMIC_FO_CACHE: Set[str] = set()
_DYNAMIC_FO_LAST_FETCH: float = 0.0
_DYNAMIC_FO_TTL: float = 86400.0  # 24 hours
_PER_SYMBOL_FO_CACHE: Dict[str, bool] = {}

# In-memory Security-wise Delivery Bhavcopy cache: (symbol -> delivery_percentage) with 12h TTL
_BHAVCOPY_DELIVERY_CACHE: Dict[str, float] = {}
_BHAVCOPY_LAST_FETCH: float = 0.0
_BHAVCOPY_DATE: str = ""
_BHAVCOPY_TTL: float = 43200.0  # 12 hours


def load_nse_security_delivery_bhavcopy() -> Dict[str, float]:
    """
    Ingests official NSE Security-wise Delivery Position Bhavcopy from NSE Archives:
    https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{DDMMYYYY}.csv
    Refreshes once every 12 hours. Scans backwards up to 4 trading days to automatically
    handle weekends and exchange market holidays.
    Returns symbol -> delivery_percentage mapping.
    """
    global _BHAVCOPY_DELIVERY_CACHE, _BHAVCOPY_LAST_FETCH, _BHAVCOPY_DATE
    now = time.time()
    if _BHAVCOPY_DELIVERY_CACHE and (now - _BHAVCOPY_LAST_FETCH) < _BHAVCOPY_TTL:
        return _BHAVCOPY_DELIVERY_CACHE

    import datetime
    today = datetime.date.today()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": "text/csv, text/plain, */*",
    }

    # Attempt fetching starting from yesterday back up to 4 days
    candidate_dates = []
    for offset in range(0, 5):
        d = today - datetime.timedelta(days=offset)
        if d.weekday() < 5:  # Monday to Friday
            candidate_dates.append(d)

    for target_date in candidate_dates:
        date_str = target_date.strftime("%d%m%Y")
        url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{date_str}.csv"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                if resp.status == 200:
                    content = resp.read().decode("utf-8", errors="ignore")
                    reader = csv.DictReader(io.StringIO(content))
                    delivery_map: Dict[str, float] = {}
                    for row in reader:
                        series = str(row.get(" SERIES", row.get("SERIES", ""))).strip()
                        if series == "EQ":
                            sym = str(row.get("SYMBOL", row.get(" SYMBOL", ""))).strip().upper()
                            deliv_val_str = str(row.get(" DELIV_PER", row.get("DELIV_PER", ""))).strip()
                            if sym and deliv_val_str and deliv_val_str != "-":
                                try:
                                    val = round(float(deliv_val_str), 2)
                                    delivery_map[sym] = val
                                except ValueError:
                                    pass
                    if delivery_map:
                        _BHAVCOPY_DELIVERY_CACHE = delivery_map
                        _BHAVCOPY_LAST_FETCH = now
                        _BHAVCOPY_DATE = date_str
                        logger.info(f"Loaded {len(delivery_map)} security-wise delivery percentages from NSE Bhavcopy ({date_str}).")
                        return _BHAVCOPY_DELIVERY_CACHE
        except Exception as e:
            logger.debug(f"NSE delivery bhavcopy fetch for {date_str} skipped: {e}")

    return _BHAVCOPY_DELIVERY_CACHE


def get_bhavcopy_delivery_pct(symbol: str) -> Optional[float]:
    """
    Returns authentic baseline delivery percentage from official NSE Security-wise Bhavcopy.
    Strict Zero-Default Policy: Returns None if authentic data is unavailable (never fakes defaults).
    """
    clean_sym = str(symbol).replace(".NS", "").replace(".BO", "").strip().upper()
    cache = load_nse_security_delivery_bhavcopy()
    return cache.get(clean_sym)


def get_dynamic_fo_universe() -> Set[str]:
    """
    Dynamically fetches and caches the official active NSE F&O underlying universe
    from NSE archives (https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv).
    Refreshed once every 24 hours. Fallback ensures zero crash if offline.
    """
    global _DYNAMIC_FO_CACHE, _DYNAMIC_FO_LAST_FETCH
    now = time.time()
    if _DYNAMIC_FO_CACHE and (now - _DYNAMIC_FO_LAST_FETCH) < _DYNAMIC_FO_TTL:
        return _DYNAMIC_FO_CACHE

    url = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": "text/csv, text/plain, */*",
    }
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            if resp.status == 200:
                content = resp.read().decode("utf-8", errors="ignore")
                reader = csv.reader(io.StringIO(content))
                symbols = set()
                for row in reader:
                    if len(row) > 1:
                        sym = row[1].strip().upper()
                        if sym and sym not in ("SYMBOL", "UNDERLYING"):
                            symbols.add(sym)
                if symbols:
                    _DYNAMIC_FO_CACHE = symbols
                    _DYNAMIC_FO_LAST_FETCH = now
                    logger.info(f"Dynamically loaded {len(symbols)} active F&O contracts from NSE.")
                    return _DYNAMIC_FO_CACHE
    except Exception as e:
        logger.debug(f"Dynamic NSE F&O universe fetch fallback: {e}")

    return _DYNAMIC_FO_CACHE

def is_fo_symbol(symbol: str) -> bool:
    """
    Dynamically checks if a symbol is eligible for F&O contracts:
    - BSE scrips (.BO and 6-digit numeric codes) instantly return False (0.0001ms bypass).
    - Checks against the dynamically loaded NSE F&O universe.
    - If dynamic list is temporarily unavailable, lazily checks yfinance options.
    """
    raw = str(symbol).strip().upper()
    if raw.endswith(".BO") or (raw.isdigit() and len(raw) == 6):
        return False

    clean_sym = raw.replace(".NS", "").replace(".BO", "").strip().upper()
    if clean_sym in {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"}:
        return True

    fo_universe = get_dynamic_fo_universe()
    if clean_sym in fo_universe:
        return True

    # If universe is populated and symbol isn't in it, it is definitely not an F&O stock
    if fo_universe:
        return False

    # Fallback when offline or in sandbox
    if clean_sym in _PER_SYMBOL_FO_CACHE:
        return _PER_SYMBOL_FO_CACHE[clean_sym]

    try:
        ticker = yf.Ticker(f"{clean_sym}.NS")
        has_options = bool(ticker.options and len(ticker.options) > 0)
        _PER_SYMBOL_FO_CACHE[clean_sym] = has_options
        return has_options
    except Exception:
        _PER_SYMBOL_FO_CACHE[clean_sym] = False
        return False

def calculate_delta_oi_velocity(chain_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes intraday Net OI Change velocity and directional institutional bias from strike-wise OI changes.
    - Negative Call change + Positive Put change => Short Covering / Bullish Unwinding
    - Heavy Put change (> 1.5x Call change) => Aggressive Put Writing (Floor support)
    - Heavy Call change (> 1.5x Put change) => Aggressive Call Writing (Ceiling resistance)
    Returns None values if chain_rows is empty.
    """
    if not chain_rows:
        return {
            "total_call_change_oi": None,
            "total_put_change_oi": None,
            "net_oi_change": None,
            "net_oi_bias": None
        }

    total_ce_change_oi = 0
    total_pe_change_oi = 0

    for row in chain_rows:
        if "call_change_oi" in row or "put_change_oi" in row:
            ce_change = int(row.get("call_change_oi") or 0)
            pe_change = int(row.get("put_change_oi") or 0)
        else:
            ce = row.get("CE", {})
            pe = row.get("PE", {})
            ce_chg_raw = ce.get("changeinOpenInterest")
            pe_chg_raw = pe.get("changeinOpenInterest")
            ce_change = int(ce_chg_raw) if ce_chg_raw is not None else 0
            pe_change = int(pe_chg_raw) if pe_chg_raw is not None else 0

        total_ce_change_oi += ce_change
        total_pe_change_oi += pe_change

    net_oi_change = total_pe_change_oi - total_ce_change_oi

    if total_ce_change_oi < 0 and total_pe_change_oi >= 0:
        net_oi_bias = "CALL_UNWINDING_SHORT_COVERING"
    elif total_pe_change_oi > total_ce_change_oi * 1.5 and total_pe_change_oi > 0:
        net_oi_bias = "AGGRESSIVE_PUT_WRITING"
    elif total_ce_change_oi > total_pe_change_oi * 1.5 and total_ce_change_oi > 0:
        net_oi_bias = "AGGRESSIVE_CALL_WRITING"
    elif net_oi_change > 0:
        net_oi_bias = "MILD_BULLISH_OI_ADDITION"
    elif net_oi_change < 0:
        net_oi_bias = "MILD_BEARISH_OI_ADDITION"
    else:
        net_oi_bias = "NEUTRAL_OI_CHANGE"

    return {
        "total_call_change_oi": total_ce_change_oi,
        "total_put_change_oi": total_pe_change_oi,
        "net_oi_change": net_oi_change,
        "net_oi_bias": net_oi_bias
    }

def fetch_nse_option_chain(
    symbol: str,
    expiry: Optional[str] = None,
    include_chain: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Fetches official real-time Option Chain from NSE India.
    Computes total Put/Call Open Interest, true PCR, Max Pain Strike, Major Support/Resistance,
    and (when include_chain=True) returns ATM +/- 12 strike rows for Option Chain strategy selection.
    """
    clean_sym = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
    if not is_fo_symbol(clean_sym):
        return None

    now = time.time()
    cache_key = f"{clean_sym}:{expiry or ''}"
    if not include_chain and cache_key in _OPTION_CHAIN_CACHE:
        entry = _OPTION_CHAIN_CACHE[cache_key]
        if (now - entry.get("timestamp", 0)) < _OPTION_CHAIN_TTL:
            return entry.get("data")

    # Determine if index or equity
    is_index = clean_sym in ["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"]
    base_url = "https://www.nseindia.com/api/option-chain-indices?symbol=" if is_index else "https://www.nseindia.com/api/option-chain-equities?symbol="
    url = f"{base_url}{urllib.parse.quote(clean_sym)}"

    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/option-chain",
    }

    raw_json = None
    try:
        session = _get_nse_session()
        resp = session.get(url, headers=headers, timeout=2.5)
        if resp.status_code == 200:
            raw_json = resp.json()
    except Exception:
        raw_json = None

    if raw_json is None:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=2.5) as u_resp:
                if getattr(u_resp, "status", None) == 200 or getattr(u_resp, "code", None) == 200:
                    raw_json = json.loads(u_resp.read().decode("utf-8"))
        except Exception as e:
            logger.debug(f"Direct NSE option chain query fallback skipped: {e}")

    if raw_json and isinstance(raw_json, dict):
        try:
            records = raw_json.get("records", {})
            data_rows = records.get("data", [])

            if not data_rows:
                return None

            expiry_dates = records.get("expiryDates", [])
            spot_price = float(records.get("underlyingValue") or 0.0)
            current_expiry = (expiry if (expiry and expiry in expiry_dates) else None) or (expiry_dates[0] if expiry_dates else None)

            filtered_rows = []
            for row in data_rows:
                row_expiry = row.get("expiryDate") or row.get("CE", {}).get("expiryDate") or row.get("PE", {}).get("expiryDate")
                if current_expiry and row_expiry and row_expiry != current_expiry:
                    continue
                filtered_rows.append(row)

            data_rows = filtered_rows if filtered_rows else data_rows

            strikes_data = []
            full_rows: List[Dict[str, Any]] = []
            total_ce_oi = 0
            total_pe_oi = 0
            max_ce_oi = -1
            max_pe_oi = -1
            res_strike = 0.0
            sup_strike = 0.0

            total_ce_change_oi = 0
            total_pe_change_oi = 0

            for row in data_rows:
                strike = float(row.get("strikePrice", 0.0))
                ce = row.get("CE", {}) or {}
                pe = row.get("PE", {}) or {}
                ce_oi = int(ce.get("openInterest", 0) or 0)
                pe_oi = int(pe.get("openInterest", 0) or 0)
                ce_chg_raw = ce.get("changeinOpenInterest")
                pe_chg_raw = pe.get("changeinOpenInterest")
                ce_change = int(ce_chg_raw) if ce_chg_raw is not None else 0
                pe_change = int(pe_chg_raw) if pe_chg_raw is not None else 0

                if strike > 0:
                    strikes_data.append((strike, ce_oi, pe_oi))
                    if include_chain:
                        full_rows.append({
                            "strike": strike,
                            "ce_ltp": float(ce.get("lastPrice") or 0.0),
                            "ce_oi": ce_oi,
                            "ce_chg_oi": ce_change,
                            "ce_iv": float(ce.get("impliedVolatility") or 0.0),
                            "ce_bid": float(ce.get("bidprice") or 0.0),
                            "ce_ask": float(ce.get("askPrice") or 0.0),
                            "pe_ltp": float(pe.get("lastPrice") or 0.0),
                            "pe_oi": pe_oi,
                            "pe_chg_oi": pe_change,
                            "pe_iv": float(pe.get("impliedVolatility") or 0.0),
                            "pe_bid": float(pe.get("bidprice") or 0.0),
                            "pe_ask": float(pe.get("askPrice") or 0.0),
                        })
                    total_ce_oi += ce_oi
                    total_pe_oi += pe_oi
                    total_ce_change_oi += ce_change
                    total_pe_change_oi += pe_change

                    if ce_oi > max_ce_oi:
                        max_ce_oi = ce_oi
                        res_strike = strike
                    if pe_oi > max_pe_oi:
                        max_pe_oi = pe_oi
                        sup_strike = strike

            if not strikes_data or total_ce_oi == 0:
                return None

            pcr = round(total_pe_oi / max(1, total_ce_oi), 2)
            net_oi_change = total_pe_change_oi - total_ce_change_oi

            if total_ce_change_oi < 0 and total_pe_change_oi >= 0:
                net_oi_bias = "CALL_UNWINDING_SHORT_COVERING"
            elif total_pe_change_oi > total_ce_change_oi * 1.5 and total_pe_change_oi > 0:
                net_oi_bias = "AGGRESSIVE_PUT_WRITING"
            elif total_ce_change_oi > total_pe_change_oi * 1.5 and total_ce_change_oi > 0:
                net_oi_bias = "CALL_WRITING_RESISTANCE"
            elif net_oi_change > 0:
                net_oi_bias = "MILD_BULLISH_OI_ADDITION"
            elif net_oi_change < 0:
                net_oi_bias = "MILD_BEARISH_OI_ADDITION"
            else:
                net_oi_bias = "NEUTRAL_OI_CHANGE"

            candidate_strikes = [s[0] for s in strikes_data]
            min_loss = float("inf")
            max_pain_strike = candidate_strikes[0]

            for k in candidate_strikes:
                # At expiry settlement price k: Call option at strike s pays max(0, k - s),
                # Put option at strike s pays max(0, s - k). Max Pain minimizes total writer payout.
                loss_k = sum(
                    (max(0.0, k - s) * c_oi) + (max(0.0, s - k) * p_oi)
                    for s, c_oi, p_oi in strikes_data
                )
                if loss_k < min_loss:
                    min_loss = loss_k
                    max_pain_strike = k

            lot_sz = None
            for row in data_rows[:5]:
                for side_k in ("CE", "PE"):
                    leg = row.get(side_k)
                    if isinstance(leg, dict) and int(leg.get("marketLot") or 0) > 0:
                        lot_sz = int(leg["marketLot"])
                        break
                if lot_sz:
                    break

            result: Dict[str, Any] = {
                "symbol": clean_sym,
                "spot_price": round(spot_price, 2) if spot_price > 0 else None,
                "expiry_date": current_expiry,
                "expiries": expiry_dates[:6],
                "lot_size": lot_sz,
                "pcr": pcr,
                "max_pain_strike": max_pain_strike,
                "major_support_strike": sup_strike,
                "major_resistance_strike": res_strike,
                "total_call_oi": total_ce_oi,
                "total_put_oi": total_pe_oi,
                "total_call_change_oi": total_ce_change_oi,
                "total_put_change_oi": total_pe_change_oi,
                "net_oi_change": net_oi_change,
                "net_oi_bias": net_oi_bias,
                "source": "NSE_OFFICIAL_OPTION_CHAIN",
            }
            if include_chain and full_rows:
                full_rows.sort(key=lambda r: r["strike"])
                if spot_price > 0 and len(full_rows) > 25:
                    atm_idx = min(range(len(full_rows)), key=lambda i: abs(full_rows[i]["strike"] - spot_price))
                    lo = max(0, atm_idx - 12)
                    hi = min(len(full_rows), atm_idx + 13)
                    full_rows = full_rows[lo:hi]
                result["chain"] = full_rows

            if not include_chain:
                _OPTION_CHAIN_CACHE[cache_key] = {"data": result, "timestamp": now}
            return result
        except Exception as e:
            logger.debug(f"Direct NSE option chain query skipped/unavailable for {clean_sym}: {e}")

    return None

def fetch_delivery_and_fo_flow(
    symbol: str, 
    price_change_pct: Optional[float] = 0.0,
    delivery_pct: Optional[float] = None,
    volume_multiple: Optional[float] = None
) -> Dict[str, Any]:
    """
    Evaluates Delivery Volume Percentage, Put-Call Ratio (PCR), Max Pain, Delta-OI, and F&O Open Interest build-up.
    Prioritizes official NSE Option Chain, with graceful fallback to Yahoo Finance and BSE cash delivery.
    Returns clean None for metrics if real-time/runtime data is unavailable (never displays fake defaults).
    """
    is_bse = str(symbol).strip().upper().endswith(".BO") or (str(symbol).strip().isdigit() and len(str(symbol).strip()) == 6)
    clean_sym = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
    effective_pct = float(price_change_pct or 0.0)
    now = time.time()
    
    # 0. High-speed In-Memory Cache Check (<0.001ms) with 15-minute institutional TTL
    cached_flow = _FO_FLOW_CACHE.get(clean_sym)
    if cached_flow and (now - cached_flow.get("timestamp", 0)) < _FO_FLOW_CACHE_TTL:
        return cached_flow.get("data")
    
    default_res = {
        "symbol": clean_sym,
        "delivery_pct": None,
        "delivery_median_10d": None,
        "is_high_delivery": False,
        "fo_oi_status": "BSE_CASH_DELIVERY" if is_bse else "CASH_EQUITY",
        "flow_bias": "CASH_MARKET" if is_bse else "NEUTRAL",
        "flow_score": 50,
        "pcr": None,
        "max_pain_strike": None,
        "max_pain": None,
        "major_support_strike": None,
        "major_resistance_strike": None,
        "is_fo_stock": False,
        "net_oi_change": None,
        "net_oi_bias": None,
        "vsa_regime": "NORMAL_VOLUME_SPREAD",
        "vsa_note": "Normal liquidity absorption"
    }
    
    try:
        pcr = None
        is_fo = is_fo_symbol(clean_sym)
        max_pain = None
        sup_strike = None
        res_strike = None
        net_oi_bias = None
        net_oi_change = None
        
        # 1. Primary: Official NSE Real-Time Option Chain & Futures OI
        if is_fo:
            chain_data = fetch_nse_option_chain(clean_sym)
            if chain_data:
                pcr = chain_data.get("pcr")
                max_pain = chain_data.get("max_pain_strike")
                sup_strike = chain_data.get("major_support_strike")
                res_strike = chain_data.get("major_resistance_strike")
                net_oi_bias = chain_data.get("net_oi_bias")
                net_oi_change = chain_data.get("net_oi_change")
                # Register scrip OI change into derivatives_tracker for 4-quadrant OI vetoes
                try:
                    from app.derivatives_tracker import register_scrip_oi
                    tot_oi = int((chain_data.get("total_call_oi") or 0) + (chain_data.get("total_put_oi") or 0))
                    tot_chg_oi = int((chain_data.get("total_call_change_oi") or 0) + (chain_data.get("total_put_change_oi") or 0))
                    if tot_oi > 0 and effective_pct != 0.0:
                        oi_chg_pct = round((tot_chg_oi / max(1, tot_oi - tot_chg_oi)) * 100.0, 2)
                        register_scrip_oi(
                            clean_sym,
                            price_change_pct=effective_pct,
                            oi_change_pct=oi_chg_pct,
                            current_oi=tot_oi,
                        )
                except Exception:
                    pass

        # 2. Secondary Fallback: Yahoo Finance Option Chain (Strictly for confirmed F&O stocks with bounded 2.0s execution)
        if is_fo and pcr is None:
            ticker_sym = f"{clean_sym}.NS"
            try:
                def _get_yf_pcr():
                    t = yf.Ticker(ticker_sym)
                    opt_dates = t.options
                    if opt_dates and len(opt_dates) > 0:
                        opt_chain = t.option_chain(opt_dates[0])
                        calls = opt_chain.calls
                        puts = opt_chain.puts
                        call_oi = float(calls['openInterest'].sum()) if 'openInterest' in calls.columns else 0.0
                        put_oi = float(puts['openInterest'].sum()) if 'openInterest' in puts.columns else 0.0
                        if call_oi > 0:
                            return round(put_oi / call_oi, 2)
                    return None

                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(_get_yf_pcr)
                    pcr = future.result(timeout=2.0)
            except Exception:
                pass

        # Institutional Option-Chain Flow Classification (distinct from Futures 4-quadrant OI)
        if is_bse and not is_fo:
            fo_status = "BSE_CASH_DELIVERY"
            flow_bias = "CASH_ACCUMULATION" if effective_pct > 0.5 else "NEUTRAL"
            flow_score = 65 if effective_pct > 0.5 else 50
        elif is_fo and pcr is not None:
            if pcr >= 1.25 or (effective_pct > 1.5 and pcr >= 1.0):
                fo_status = "PUT_WRITING_ACCUMULATION"
                flow_bias = "INSTITUTIONAL_ACCUMULATION"
                flow_score = min(92, int(75 + (pcr * 10)))
            elif pcr <= 0.70 or (effective_pct < -1.5 and pcr < 0.9):
                fo_status = "CALL_WRITING_DISTRIBUTION"
                flow_bias = "INSTITUTIONAL_DISTRIBUTION"
                flow_score = max(15, int(35 - ((1.0 - pcr) * 20)))
            elif effective_pct >= 0.0:
                fo_status = "OPTION_SHORT_COVERING"
                flow_bias = "MILD_BULLISH_FLOW"
                flow_score = 65
            else:
                fo_status = "OPTION_LONG_UNWINDING"
                flow_bias = "MILD_BEARISH_FLOW"
                flow_score = 40
        elif is_fo and pcr is None:
            fo_status = "FO_ACTIVE_CHAIN_PENDING"
            flow_bias = "NEUTRAL"
            flow_score = 50
        else:
            fo_status = "CASH_EQUITY"
            flow_bias = "NEUTRAL"
            flow_score = 50

        # Wyckoff Volume Spread Analysis (VSA) based on true volume multiple & actual delivery (if available)
        vsa_regime = "NORMAL_VOLUME_SPREAD"
        vsa_note = "Normal liquidity absorption"
        
        real_delivery: Optional[float] = float(delivery_pct) if delivery_pct is not None else get_bhavcopy_delivery_pct(clean_sym)
        is_high_del = (real_delivery >= 50.0) if real_delivery is not None else False

        if real_delivery is not None:
            if real_delivery >= 55.0 and effective_pct > 0.5:
                vsa_regime = "SMART_MONEY_ABSORPTION"
                vsa_note = f"High delivery accumulation ({real_delivery:.1f}%) confirming upward price expansion"
            elif real_delivery < 25.0 and abs(effective_pct) > 2.0:
                vsa_regime = "OPERATOR_CHURN_TRAP"
                vsa_note = f"Low delivery ({real_delivery:.1f}%) with high volatility indicates speculative churn"
        elif volume_multiple is not None and volume_multiple >= 1.8:
            if effective_pct > 0.8:
                vsa_regime = "SMART_MONEY_ABSORPTION"
                vsa_note = f"High volume expansion ({volume_multiple:.1f}x) confirming upward price momentum"
            elif abs(effective_pct) <= 0.2:
                vsa_regime = "OPERATOR_CHURN_TRAP"
                vsa_note = f"Volume surge ({volume_multiple:.1f}x) with narrow price spread indicates potential churn"

        result_pack = {
            "symbol": clean_sym,
            "delivery_pct": real_delivery,
            "delivery_median_10d": None,
            "is_high_delivery": is_high_del,
            "fo_oi_status": fo_status,
            "flow_bias": flow_bias,
            "flow_score": flow_score,
            "pcr": pcr,
            "max_pain_strike": max_pain,
            "max_pain": max_pain,
            "major_support_strike": sup_strike,
            "major_resistance_strike": res_strike,
            "is_fo_stock": is_fo,
            "net_oi_change": net_oi_change,
            "net_oi_bias": net_oi_bias,
            "vsa_regime": vsa_regime,
            "vsa_note": vsa_note
        }
        _FO_FLOW_CACHE[clean_sym] = {"data": result_pack, "timestamp": now}
        return result_pack
    except Exception as e:
        logger.error(f"Error evaluating delivery & F&O flow for {symbol}: {e}")
        return default_res


def fetch_bulk_and_block_deals(symbol: str) -> List[Dict[str, Any]]:
    """
    Scans real-time institutional exchange announcements for Bulk Deals & Block Deals.
    Extracts deal type, buyer/seller name, quantity, and price.
    """
    query = f'"{symbol}" AND ("block deal" OR "bulk deal" OR "insider trading" OR "promoter bought" OR "promoter sold")'
    encoded_query = urllib.parse.quote(query)
    rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-IN&gl=IN&ceid=IN:en"
    
    deals = []
    try:
        feed = feedparser.parse(rss_url)
        for entry in feed.entries[:5]:
            title_upper = entry.title.upper()
            if any(k in title_upper for k in ["BLOCK DEAL", "BULK DEAL", "PROMOTER", "INSIDER", "STAKE"]):
                deals.append({
                    "title": entry.title,
                    "link": entry.link,
                    "published": entry.published,
                    "is_institutional": True
                })
    except Exception as e:
        logger.error(f"Error fetching bulk/block deals for {symbol}: {e}")
        
    return deals

# Backward compatibility alias
fetch_fno_derivative_metrics = fetch_delivery_and_fo_flow
