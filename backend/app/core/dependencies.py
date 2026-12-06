import hmac
import json
import logging
import os
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, Optional, Tuple
from fastapi import HTTPException
from supabase import create_client, Client
from app.config import settings

logger = logging.getLogger("stokvigil.dependencies")

# Supabase Service Role Singleton Client (High-Performance HTTP Keep-Alive Connection Pool)
_supabase_client: Optional[Client] = None

def get_supabase() -> Client:
    """Returns the singleton Supabase client with service-role privileges."""
    global _supabase_client
    if _supabase_client is None:
        _supabase_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
    return _supabase_client


def verify_cron_secret(x_cron_secret: Optional[str]) -> None:
    """
    Validates X-Cron-Secret header using constant-time comparison (hmac.compare_digest).
    In production mode, enforces that CRON_SECRET_KEY is configured and not the public placeholder.
    """
    expected = settings.active_cron_secret
    if settings.is_production:
        if not expected or expected == "stokvigil_cron_default_secret_2026":
            logger.critical("FATAL: CRON_SECRET_KEY is unconfigured or using default placeholder in production.")
            raise HTTPException(
                status_code=503,
                detail="Cron service is unconfigured in production mode."
            )
    incoming = (x_cron_secret or "").strip().strip('"').strip("'")
    if not incoming or not expected or not hmac.compare_digest(incoming, expected):
        logger.warning("Unauthorized cron trigger attempt blocked.")
        raise HTTPException(
            status_code=403,
            detail="Unauthorized cron trigger: Invalid or missing X-Cron-Secret header."
        )


_HOLIDAY_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "nse_holidays.json"
)
_HOLIDAY_MEM_CACHE: Dict[str, str] = {}
_HOLIDAY_CACHE_TS: float = 0.0
_HOLIDAY_TTL_SEC = 86400.0


def get_nse_trading_holidays(force_refresh: bool = False) -> Dict[str, str]:
    """
    Dynamically fetches and caches official NSE Trading Holidays (YYYY-MM-DD -> Description)
    from NSE's holiday-master API with 24h disk & RAM caching. Zero hardcoded dates.
    """
    global _HOLIDAY_MEM_CACHE, _HOLIDAY_CACHE_TS
    now = time.time()
    if not force_refresh and _HOLIDAY_MEM_CACHE and (now - _HOLIDAY_CACHE_TS) < _HOLIDAY_TTL_SEC:
        return _HOLIDAY_MEM_CACHE

    if not force_refresh and os.path.exists(_HOLIDAY_CACHE_FILE):
        try:
            if (now - os.path.getmtime(_HOLIDAY_CACHE_FILE)) < _HOLIDAY_TTL_SEC:
                with open(_HOLIDAY_CACHE_FILE, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                if isinstance(cached, dict) and cached:
                    _HOLIDAY_MEM_CACHE = cached
                    _HOLIDAY_CACHE_TS = now
                    return _HOLIDAY_MEM_CACHE
        except Exception:
            pass

    if settings.ENVIRONMENT == "test":
        return _HOLIDAY_MEM_CACHE

    parsed: Dict[str, str] = {}
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.nseindia.com/resources/exchange-communication-holidays",
        }
        with httpx.Client(headers=headers, timeout=6.0, follow_redirects=True) as client:
            client.get("https://www.nseindia.com")
            resp = client.get("https://www.nseindia.com/api/holiday-master?type=trading")
            if resp.status_code == 200:
                body = resp.json() or {}
                for seg in ("CM", "FO"):
                    for row in (body.get(seg) or []):
                        raw_dt = str(row.get("tradingDate") or "").strip()
                        desc = str(row.get("description") or "NSE Trading Holiday").strip()
                        for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y"):
                            try:
                                iso = datetime.strptime(raw_dt, fmt).strftime("%Y-%m-%d")
                                parsed[iso] = desc
                                break
                            except Exception:
                                continue
    except Exception as e:
        logger.debug(f"Live NSE holiday fetch note: {e}")

    if parsed:
        _HOLIDAY_MEM_CACHE = parsed
        _HOLIDAY_CACHE_TS = now
        try:
            os.makedirs(os.path.dirname(_HOLIDAY_CACHE_FILE), exist_ok=True)
            with open(_HOLIDAY_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(parsed, f)
        except Exception:
            pass
    elif os.path.exists(_HOLIDAY_CACHE_FILE):
        try:
            with open(_HOLIDAY_CACHE_FILE, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if isinstance(cached, dict):
                _HOLIDAY_MEM_CACHE = cached
                _HOLIDAY_CACHE_TS = now
        except Exception:
            pass

    return _HOLIDAY_MEM_CACHE


def get_market_session_status() -> Tuple[bool, str]:
    """
    Checks if current time is within standard Indian market hours (09:15 to 15:30 IST, Monday-Friday)
    excluding dynamically fetched NSE declared market holidays.
    Returns (is_open: bool, message: str).
    """
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(ist_tz)
    # Weekday: 0 = Mon, 4 = Fri, 5 = Sat, 6 = Sun
    if now_ist.weekday() >= 5:
        return False, "Market is closed today (Weekend). Regular trading hours are Mon-Fri, 09:15 AM - 03:30 PM IST."
    today_iso = now_ist.strftime("%Y-%m-%d")
    holidays = get_nse_trading_holidays()
    if today_iso in holidays:
        return False, f"Market is closed today (NSE Holiday: {holidays[today_iso]})."
    
    market_open = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)
    
    if now_ist < market_open:
        return False, f"Market is pre-open. Regular market trading opens at 09:15 AM IST (Current IST: {now_ist.strftime('%H:%M:%S')})."
    if now_ist > market_close:
        return False, f"Market is closed. Regular market hours ended at 03:30 PM IST (Current IST: {now_ist.strftime('%H:%M:%S')})."
    
    return True, "Market is open."


def is_indian_market_open() -> bool:
    """
    Checks if Indian stock exchanges (NSE & BSE) are currently open for regular trading.
    Regular trading hours: Monday through Friday, 09:15 AM to 03:30 PM IST.
    """
    is_open, _ = get_market_session_status()
    return is_open
