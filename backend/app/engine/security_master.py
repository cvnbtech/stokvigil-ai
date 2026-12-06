"""
StokVigil AI — Institutional Security Master Engine
Maintains an authoritative in-memory directory of all Indian equities (NSE & BSE)
bridged by their immutable depository primary key: ISIN (International Securities Identification Number).
Resolves ICICI Direct proprietary broker codes (INFTEC, HDFBAN, LARTOU, STABAN, TATMOT),
BSE 6-digit scrips (500325, 500570, 500209), and exchange tickers dynamically at runtime
with sub-millisecond O(1) latency in CPU RAM.
ZERO hardcoded static mapping dictionaries.
"""

import os
import csv
import io
import time
import logging
import urllib.request
import zipfile
import threading
from typing import Dict, Any, Optional, List

logger = logging.getLogger("stokvigil.engine.security_master")

# Local cache paths
_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
_NSE_CACHE_FILE = os.path.join(_DATA_DIR, "security_master_nse.csv")
_ICICI_NSE_CACHE_FILE = os.path.join(_DATA_DIR, "security_master_icici_nse.txt")
_ICICI_BSE_CACHE_FILE = os.path.join(_DATA_DIR, "security_master_icici_bse.txt")
_CACHE_TTL_SECONDS = 86400.0 * 3.0  # 3 days

# Global in-memory security directory
_ISIN_TO_SECURITY: Dict[str, Dict[str, Any]] = {}
_SYMBOL_TO_ISIN: Dict[str, str] = {}
_MASTER_LOCK = threading.Lock()
_MASTER_INITIALIZED = False


def is_valid_isin(code: str) -> bool:
    """Validates 12-character Indian depository ISIN format (INE... or INF... or IN9...)."""
    if not code or not isinstance(code, str):
        return False
    clean = code.strip().upper()
    return len(clean) == 12 and (clean.startswith("INE") or clean.startswith("INF") or clean.startswith("IN9"))


def register_dynamic_security(
    identifier: str,
    isin: str,
    canonical_symbol: str,
    company_name: Optional[str] = None,
    exchange: str = "NSE"
) -> None:
    """
    Dynamically registers any stock, broker proprietary code, or BSE scrip into the in-memory master at runtime.
    Thread-safe and 100% dynamic without static hardcoding.
    """
    global _ISIN_TO_SECURITY, _SYMBOL_TO_ISIN
    if not isin or not is_valid_isin(isin):
        return

    clean_isin = str(isin).strip().upper()
    clean_sym = str(canonical_symbol or "").strip().upper().replace(".NS", "").replace(".BO", "")
    clean_id = str(identifier or "").strip().upper().replace(".NS", "").replace(".BO", "")
    clean_exch = "BSE" if (exchange and str(exchange).upper() == "BSE") or (clean_id.isdigit() and len(clean_id) == 6) or clean_sym.endswith(".BO") else "NSE"

    with _MASTER_LOCK:
        existing = _ISIN_TO_SECURITY.get(clean_isin)
        final_sym = clean_sym or (existing["symbol"] if existing else clean_id)
        final_name = company_name or (existing.get("company_name") if existing else final_sym)

        _ISIN_TO_SECURITY[clean_isin] = {
            "isin": clean_isin,
            "symbol": final_sym,
            "company_name": final_name,
            "exchange": clean_exch,
            "series": "EQ"
        }

        if clean_id:
            _SYMBOL_TO_ISIN[clean_id] = clean_isin
            suffix = ".BO" if clean_exch == "BSE" else ".NS"
            _SYMBOL_TO_ISIN[f"{clean_id}{suffix}"] = clean_isin

        if final_sym:
            _SYMBOL_TO_ISIN[final_sym] = clean_isin
            suffix = ".BO" if clean_exch == "BSE" else ".NS"
            _SYMBOL_TO_ISIN[f"{final_sym}{suffix}"] = clean_isin


def _parse_nse_csv(csv_content: str):
    """Parses official NSE EQUITY_L.csv content into global memory dictionaries."""
    global _ISIN_TO_SECURITY, _SYMBOL_TO_ISIN
    if not csv_content:
        return
    reader = csv.DictReader(io.StringIO(csv_content))
    if not reader.fieldnames:
        return

    clean_fields = [f.strip().strip('"') for f in reader.fieldnames]
    reader.fieldnames = clean_fields

    for row in reader:
        sym = str(row.get("SYMBOL", "")).strip().strip('"').upper()
        isin = str(row.get("ISIN NUMBER", "")).strip().strip('"').upper()
        name = str(row.get("NAME OF COMPANY", "")).strip().strip('"')
        series = str(row.get("SERIES", "")).strip().strip('"').upper()

        if isin and is_valid_isin(isin) and sym:
            # Prefer EQ series or first occurrence
            if isin not in _ISIN_TO_SECURITY or series == "EQ":
                _ISIN_TO_SECURITY[isin] = {
                    "isin": isin,
                    "symbol": sym,
                    "company_name": name,
                    "exchange": "NSE",
                    "series": series
                }
            if sym not in _SYMBOL_TO_ISIN or series == "EQ":
                _SYMBOL_TO_ISIN[sym] = isin
                _SYMBOL_TO_ISIN[f"{sym}.NS"] = isin


def _parse_icici_scrip_masters(nse_text: str = "", bse_text: str = ""):
    """
    Parses official ICICI Direct Breeze security masters (NSE & BSE) dynamically into RAM.
    Maps ICICI proprietary codes (ShortName) and BSE 6-digit scrips (ScripCode) directly to official ISINs.
    """
    global _ISIN_TO_SECURITY, _SYMBOL_TO_ISIN

    # 1. Parse ICICI NSE Scrip Master
    if nse_text:
        reader_nse = csv.DictReader(io.StringIO(nse_text))
        if reader_nse.fieldnames:
            reader_nse.fieldnames = [f.strip().strip('"') for f in reader_nse.fieldnames]
            for row in reader_nse:
                isin = str(row.get("ISINCode", "")).strip().strip('"').upper()
                short_code = str(row.get("ShortName", "")).strip().strip('"').upper()
                exch_code = str(row.get("ExchangeCode", "")).strip().strip('"').upper()
                name = str(row.get("CompanyName", "")).strip().strip('"')

                if isin and is_valid_isin(isin):
                    existing = _ISIN_TO_SECURITY.get(isin)
                    primary_sym = existing["symbol"] if existing else (exch_code or short_code)
                    company_name = existing["company_name"] if existing and existing.get("company_name") else name

                    _ISIN_TO_SECURITY[isin] = {
                        "isin": isin,
                        "symbol": primary_sym,
                        "company_name": company_name,
                        "exchange": "NSE",
                        "series": "EQ"
                    }
                    if short_code:
                        _SYMBOL_TO_ISIN[short_code] = isin
                        _SYMBOL_TO_ISIN[f"{short_code}.NS"] = isin
                    if exch_code:
                        _SYMBOL_TO_ISIN[exch_code] = isin
                        _SYMBOL_TO_ISIN[f"{exch_code}.NS"] = isin

    # 2. Parse ICICI BSE Scrip Master
    if bse_text:
        reader_bse = csv.DictReader(io.StringIO(bse_text))
        if reader_bse.fieldnames:
            reader_bse.fieldnames = [f.strip().strip('"') for f in reader_bse.fieldnames]
            for row in reader_bse:
                isin = str(row.get("ISINCode", "")).strip().strip('"').upper()
                scrip_code = str(row.get("ScripCode", "")).strip().strip('"')
                scrip_id = str(row.get("ScripID", "")).strip().strip('"').upper()
                exch_code = str(row.get("ExchangeCode", "")).strip().strip('"').upper()
                short_code = str(row.get("ShortName", "")).strip().strip('"').upper()
                name = str(row.get("CompanyName", "")).strip().strip('"')

                if isin and is_valid_isin(isin):
                    if isin not in _ISIN_TO_SECURITY:
                        sym = scrip_id or exch_code or scrip_code
                        _ISIN_TO_SECURITY[isin] = {
                            "isin": isin,
                            "symbol": sym,
                            "company_name": name,
                            "exchange": "BSE",
                            "series": "EQ"
                        }
                    if scrip_code and scrip_code.isdigit():
                        _SYMBOL_TO_ISIN[scrip_code] = isin
                        _SYMBOL_TO_ISIN[f"{scrip_code}.BO"] = isin
                    if scrip_id:
                        _SYMBOL_TO_ISIN[scrip_id] = isin
                        _SYMBOL_TO_ISIN[f"{scrip_id}.BO"] = isin
                    if exch_code and exch_code != scrip_id:
                        _SYMBOL_TO_ISIN[exch_code] = isin
                        _SYMBOL_TO_ISIN[f"{exch_code}.BO"] = isin
                    if short_code:
                        _SYMBOL_TO_ISIN[short_code] = isin


def init_security_master(force_refresh: bool = False) -> bool:
    """
    Initializes the in-memory Security Master dynamically at runtime.
    Loads from local disk cache if fresh; otherwise downloads live from official NSE archives
    and ICICI Direct SecurityMaster CDN.
    Executes in <0.2s from disk cache. ZERO static hardcoding.
    """
    global _MASTER_INITIALIZED
    with _MASTER_LOCK:
        if _MASTER_INITIALIZED and not force_refresh:
            return True

        os.makedirs(_DATA_DIR, exist_ok=True)
        now = time.time()
        nse_csv_content = ""
        icici_nse_text = ""
        icici_bse_text = ""

        # 1. Try local disk cache
        if not force_refresh and os.path.exists(_NSE_CACHE_FILE):
            try:
                mtime = os.path.getmtime(_NSE_CACHE_FILE)
                if (now - mtime) < _CACHE_TTL_SECONDS:
                    with open(_NSE_CACHE_FILE, "r", encoding="utf-8", errors="ignore") as f:
                        nse_csv_content = f.read()
                    if os.path.exists(_ICICI_NSE_CACHE_FILE):
                        with open(_ICICI_NSE_CACHE_FILE, "r", encoding="utf-8", errors="ignore") as f:
                            icici_nse_text = f.read()
                    if os.path.exists(_ICICI_BSE_CACHE_FILE):
                        with open(_ICICI_BSE_CACHE_FILE, "r", encoding="utf-8", errors="ignore") as f:
                            icici_bse_text = f.read()
                    
                    if nse_csv_content and len(nse_csv_content) > 1000:
                        _parse_nse_csv(nse_csv_content)
                        _parse_icici_scrip_masters(icici_nse_text, icici_bse_text)
                        _MASTER_INITIALIZED = True
                        logger.info(f"✅ Security Master loaded from disk cache: {len(_ISIN_TO_SECURITY)} unique ISINs, {len(_SYMBOL_TO_ISIN)} symbol mappings.")
                        return True
            except Exception as read_err:
                logger.warning(f"Error reading local security master cache: {read_err}")

        # 2. Download official NSE EQUITY_L.csv
        url_nse = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
            "Accept": "text/csv, text/plain, */*",
        }
        try:
            req = urllib.request.Request(url_nse, headers=headers)
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                if resp.status == 200:
                    nse_csv_content = resp.read().decode("utf-8", errors="ignore")
                    if nse_csv_content and "ISIN NUMBER" in nse_csv_content:
                        with open(_NSE_CACHE_FILE, "w", encoding="utf-8") as f:
                            f.write(nse_csv_content)
        except Exception as net_err:
            logger.warning(f"Note on live NSE security master download: {net_err}")

        # 3. Download official ICICI Direct SecurityMaster.zip
        url_icici = "https://directlink.icicidirect.com/NewSecurityMaster/SecurityMaster.zip"
        try:
            req_icici = urllib.request.Request(url_icici, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req_icici, timeout=10.0) as resp:
                if resp.status == 200:
                    zf = zipfile.ZipFile(io.BytesIO(resp.read()))
                    if "NSEScripMaster.txt" in zf.namelist():
                        icici_nse_text = zf.read("NSEScripMaster.txt").decode("utf-8", errors="ignore")
                        with open(_ICICI_NSE_CACHE_FILE, "w", encoding="utf-8") as f:
                            f.write(icici_nse_text)
                    if "BSEScripMaster.txt" in zf.namelist():
                        icici_bse_text = zf.read("BSEScripMaster.txt").decode("utf-8", errors="ignore")
                        with open(_ICICI_BSE_CACHE_FILE, "w", encoding="utf-8") as f:
                            f.write(icici_bse_text)
        except Exception as icici_err:
            logger.warning(f"Note on live ICICI security master download: {icici_err}")

        # 4. Parse downloaded / fallback content
        if nse_csv_content:
            _parse_nse_csv(nse_csv_content)
        elif os.path.exists(_NSE_CACHE_FILE):
            try:
                with open(_NSE_CACHE_FILE, "r", encoding="utf-8", errors="ignore") as f:
                    _parse_nse_csv(f.read())
            except Exception:
                pass

        if icici_nse_text or icici_bse_text:
            _parse_icici_scrip_masters(icici_nse_text, icici_bse_text)
        else:
            if os.path.exists(_ICICI_NSE_CACHE_FILE) and os.path.exists(_ICICI_BSE_CACHE_FILE):
                try:
                    with open(_ICICI_NSE_CACHE_FILE, "r", encoding="utf-8", errors="ignore") as fn, \
                         open(_ICICI_BSE_CACHE_FILE, "r", encoding="utf-8", errors="ignore") as fb:
                        _parse_icici_scrip_masters(fn.read(), fb.read())
                except Exception:
                    pass

        _MASTER_INITIALIZED = True
        logger.info(f"✅ Security Master dynamically initialized: {len(_ISIN_TO_SECURITY)} unique ISINs, {len(_SYMBOL_TO_ISIN)} symbol mappings.")
        return True


def ensure_initialized():
    """Ensures security master is populated before any lookup."""
    if not _MASTER_INITIALIZED:
        init_security_master()


def resolve_isin_to_symbol(isin: str) -> Optional[str]:
    """
    Returns official canonical exchange symbol for a given ISIN in <0.0001ms.
    Example: 'INE155A01022' -> 'TATAMOTORS', 'INE002A01018' -> 'RELIANCE'
    """
    if not isin:
        return None
    ensure_initialized()
    clean_isin = str(isin).strip().upper()
    sec = _ISIN_TO_SECURITY.get(clean_isin)
    return sec["symbol"] if sec else None


def resolve_symbol_to_isin(symbol: str) -> Optional[str]:
    """
    Returns official ISIN for any stock symbol, BSE scrip, or ICICI proprietary code.
    Example: 'TATAMOTORS' -> 'INE155A01022', '500325' -> 'INE002A01018', 'INFTEC' -> 'INE009A01021'
    """
    if not symbol:
        return None
    ensure_initialized()
    clean = str(symbol).strip().upper().replace(".NS", "").replace(".BO", "")
    return _SYMBOL_TO_ISIN.get(clean) or _SYMBOL_TO_ISIN.get(str(symbol).strip().upper())


def resolve_security(identifier: str, exchange: Optional[str] = None) -> Dict[str, Any]:
    """
    Universal dynamic security identifier resolver.
    Accepts ISIN, canonical ticker, .NS/.BO ticker, ICICI proprietary broker code, or 6-digit BSE scrip.
    Returns authoritative metadata dictionary:
    {
        "isin": str or None,
        "symbol": str,           # Canonical trading symbol (e.g. 'TATAMOTORS' or 'RELIANCE.BO' or '500325')
        "full_symbol": str,      # Exchange-suffixed ticker (e.g. 'TATAMOTORS.NS' or '500325.BO')
        "company_name": str,     # Legal corporate name
        "exchange": "NSE" | "BSE"
    }
    """
    ensure_initialized()
    raw = str(identifier or "").strip().upper()
    if not raw:
        return {"isin": None, "symbol": "", "full_symbol": "", "company_name": "", "exchange": "NSE"}

    clean_code = raw.replace(".NS", "").replace(".BO", "").strip()
    is_explicit_bse = raw.endswith(".BO") or (exchange and str(exchange).upper() == "BSE") or (clean_code.isdigit() and len(clean_code) == 6)

    # 1. Direct ISIN check
    if is_valid_isin(raw):
        sec = _ISIN_TO_SECURITY.get(raw)
        if sec:
            sym = sec["symbol"]
            is_bse = is_explicit_bse or (sec.get("exchange") == "BSE")
            exch = "BSE" if is_bse else "NSE"
            suffix = ".BO" if is_bse else ".NS"
            out_sym = f"{sym}.BO" if is_bse else sym
            return {
                "isin": raw,
                "symbol": out_sym,
                "full_symbol": f"{sym}{suffix}",
                "company_name": sec.get("company_name", sym),
                "exchange": exch
            }
        return {
            "isin": raw,
            "symbol": f"{raw}.BO" if is_explicit_bse else raw,
            "full_symbol": f"{raw}.BO" if is_explicit_bse else f"{raw}.NS",
            "company_name": raw,
            "exchange": "BSE" if is_explicit_bse else "NSE"
        }

    # 2. Dynamic in-memory lookup across all registered symbols & codes
    matched_isin = _SYMBOL_TO_ISIN.get(clean_code) or _SYMBOL_TO_ISIN.get(raw)
    if matched_isin:
        sec = _ISIN_TO_SECURITY.get(matched_isin, {})
        primary_sym = sec.get("symbol", clean_code)
        exch_val = "BSE" if is_explicit_bse else sec.get("exchange", "NSE")
        suffix = ".BO" if exch_val == "BSE" else ".NS"
        
        # For BSE 6-digit scrips: preserve the scrip code or canonical symbol appropriately
        if clean_code.isdigit() and len(clean_code) == 6:
            out_sym = clean_code
            full_sym = f"{clean_code}.BO"
        elif exch_val == "BSE":
            out_sym = f"{primary_sym}.BO" if not primary_sym.endswith(".BO") else primary_sym
            full_sym = f"{primary_sym}.BO" if not primary_sym.endswith(".BO") else primary_sym
        else:
            out_sym = primary_sym
            full_sym = f"{primary_sym}.NS"

        return {
            "isin": matched_isin,
            "symbol": out_sym,
            "full_symbol": full_sym,
            "company_name": sec.get("company_name", primary_sym),
            "exchange": exch_val
        }

    # 3. Dynamic runtime resolution for unmapped BSE 6-digit scrips or tickers
    if is_explicit_bse:
        bse_sym = clean_code if (clean_code.isdigit() and len(clean_code) == 6) else (clean_code if clean_code.endswith(".BO") else f"{clean_code}.BO")
        return {
            "isin": None,
            "symbol": bse_sym,
            "full_symbol": f"{clean_code}.BO",
            "company_name": clean_code,
            "exchange": "BSE"
        }

    # 4. Fallback for standard NSE equity
    return {
        "isin": None,
        "symbol": clean_code,
        "full_symbol": f"{clean_code}.NS",
        "company_name": clean_code,
        "exchange": "NSE"
    }


# ─────────────────────────────────────────────────────────────────────────────
# Broker EQ & NFO Scrip Master Auto-Resolution (Dhan HQ & Angel One SmartAPI)
# ─────────────────────────────────────────────────────────────────────────────
_DHAN_SCRIP_MASTER_FILE = os.path.join(_DATA_DIR, "scrip_master_dhan.csv")
_ANGEL_SCRIP_MASTER_FILE = os.path.join(_DATA_DIR, "scrip_master_angel.json")
_DHAN_TOKEN_INDEX: Dict[str, str] = {}
_ANGEL_TOKEN_INDEX: Dict[str, Dict[str, str]] = {}
_FNO_LOT_SIZES: Dict[str, int] = {}
_BROKER_MASTER_INIT_TS: float = 0.0
_BROKER_MASTER_TTL_SEC = 86400.0


def _norm_strike_key(strike: Optional[float]) -> str:
    if strike is None:
        return ""
    val = float(strike)
    return str(int(val)) if val.is_integer() else f"{val:.2f}".rstrip("0").rstrip(".")


def _norm_expiry_variants(raw_exp: Optional[str]) -> List[str]:
    """Normalizes expiry dates across ISO (YYYY-MM-DD), Angel (DDMMMYYYY), and DD-MMM-YYYY formats."""
    s = str(raw_exp or "").strip().upper()
    if not s:
        return []
    out = [s]
    from datetime import datetime as _dt
    for fmt in ("%Y-%m-%d", "%d%b%Y", "%d-%b-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = _dt.strptime(s[:19], fmt)
            out.append(dt.strftime("%Y-%m-%d"))
            out.append(dt.strftime("%d%b%Y").upper())
            break
        except Exception:
            continue
    return list(dict.fromkeys(out))


def index_dhan_scrip_master_csv(csv_content: str) -> int:
    """Indexes Dhan v2 CSV rows into O(1) lookup keys for EQ & NFO contracts."""
    global _DHAN_TOKEN_INDEX
    if not csv_content:
        return 0
    count = 0
    reader = csv.DictReader(io.StringIO(csv_content))
    with _MASTER_LOCK:
        for row in reader:
            sym = str(row.get("SEM_TRADING_SYMBOL") or row.get("SEM_CUSTOM_SYMBOL") or "").strip().upper()
            sec_id = str(row.get("SEM_SMST_SECURITY_ID") or "").strip()
            exch = str(row.get("SEM_EXM_EXCH_ID") or "NSE").strip().upper()
            inst = str(row.get("SEM_INSTRUMENT_NAME") or "EQUITY").strip().upper()
            if not sym or not sec_id:
                continue
            bare = sym.split("-")[0].replace(".NS", "").replace(".BO", "").strip()
            if "OPT" in inst:
                exp = str(row.get("SEM_EXPIRY_DATE") or "").strip()[:10]
                strike = str(row.get("SEM_STRIKE_PRICE") or "").strip()
                opt_t = str(row.get("SEM_OPTION_TYPE") or "").strip().upper()
                try:
                    lot_u = int(float(row.get("SEM_LOT_UNITS") or 0))
                    if lot_u > 0 and bare:
                        _FNO_LOT_SIZES[bare] = lot_u
                except Exception:
                    pass
                try:
                    k_strike = _norm_strike_key(float(strike))
                except Exception:
                    k_strike = strike
                if exp and k_strike and opt_t:
                    _DHAN_TOKEN_INDEX[f"NFO:{bare}:{exp}:{k_strike}:{opt_t}"] = sec_id
                _DHAN_TOKEN_INDEX[f"NFO:{sym}"] = sec_id
            else:
                _DHAN_TOKEN_INDEX[f"{exch}:EQ:{bare}"] = sec_id
                _DHAN_TOKEN_INDEX.setdefault(f"EQ:{bare}", sec_id)
            count += 1
    return count


_BROKER_MASTER_TTL_SEC = 43200.0
_ZERODHA_SCRIP_MASTER_FILE = os.path.join(_DATA_DIR, "security_master_zerodha.csv")
_ZERODHA_TOKEN_INDEX: Dict[str, Dict[str, Any]] = {}


def index_zerodha_instruments_csv(csv_content: str) -> int:
    """Indexes Zerodha Kite instruments CSV into O(1) tradingsymbol -> instrument_token map."""
    global _ZERODHA_TOKEN_INDEX
    if not csv_content:
        return 0
    count = 0
    reader = csv.DictReader(io.StringIO(csv_content))
    with _MASTER_LOCK:
        for row in reader:
            norm_row = {str(k or "").strip().lower(): str(v or "").strip() for k, v in row.items()}
            inst_token = norm_row.get("instrument_token") or ""
            tsym = (norm_row.get("tradingsymbol") or "").upper()
            name = (norm_row.get("name") or "").upper()
            exch = (norm_row.get("exchange") or "NSE").upper()
            inst_type = (norm_row.get("instrument_type") or "").upper()
            if not inst_token or not tsym:
                continue
            entry = {
                "instrument_token": inst_token,
                "tradingsymbol": tsym,
                "exchange": exch,
                "lot_size": norm_row.get("lot_size") or "1",
                "tick_size": norm_row.get("tick_size") or "0.05",
            }
            if exch in ("NFO", "BFO") or inst_type in ("CE", "PE", "FUT"):
                exp = (norm_row.get("expiry") or "")[:10]
                k_strike = _norm_strike_key(norm_row.get("strike"))
                try:
                    lot_u = int(float(norm_row.get("lot_size") or 0))
                    if lot_u > 0 and name:
                        _FNO_LOT_SIZES[name] = lot_u
                except Exception:
                    pass
                if name and exp and k_strike and inst_type in ("CE", "PE"):
                    _ZERODHA_TOKEN_INDEX[f"NFO:{name}:{exp}:{k_strike}:{inst_type}"] = entry
                if name and k_strike and inst_type in ("CE", "PE"):
                    _ZERODHA_TOKEN_INDEX.setdefault(f"NFO:{name}::{k_strike}:{inst_type}", entry)
                _ZERODHA_TOKEN_INDEX[f"NFO:{tsym}"] = entry
            else:
                _ZERODHA_TOKEN_INDEX[f"{exch}:EQ:{tsym}"] = entry
                _ZERODHA_TOKEN_INDEX.setdefault(f"EQ:{tsym}", entry)
            _ZERODHA_TOKEN_INDEX[f"TOK:{inst_token}"] = entry
            count += 1
    return count


def index_angel_scrip_master_json(json_content: str) -> int:
    """Indexes Angel SmartAPI JSON rows into O(1) symbol/token lookup keys."""
    global _ANGEL_TOKEN_INDEX
    if not json_content:
        return 0
    import json as _json
    rows = _json.loads(json_content)
    if not isinstance(rows, list):
        return 0
    count = 0
    with _MASTER_LOCK:
        for row in rows:
            if not isinstance(row, dict):
                continue
            tsym = str(row.get("symbol") or "").strip().upper()
            token = str(row.get("token") or "").strip()
            exch_seg = str(row.get("exch_seg") or "NSE").strip().upper()
            name = str(row.get("name") or "").strip().upper()
            if not tsym or not token:
                continue
            entry = {
                "token": token,
                "symbol": tsym,
                "lot_size": str(row.get("lotsize") or "1"),
                "exchange": exch_seg,
            }
            if exch_seg in ("NFO", "BFO") or row.get("instrumenttype") in ("OPTIDX", "OPTSTK", "FUTIDX", "FUTSTK"):
                exp = str(row.get("expiry") or "").strip().upper()
                opt_t = "CE" if tsym.endswith("CE") else ("PE" if tsym.endswith("PE") else "")
                try:
                    lot_u = int(float(row.get("lotsize") or 0))
                    if lot_u > 0 and name:
                        _FNO_LOT_SIZES.setdefault(name, lot_u)
                except Exception:
                    pass
                raw_strike = row.get("strike")
                try:
                    s_val = float(raw_strike)
                    # SmartAPI JSON often encodes strikes * 100 across both index & stock F&O
                    if s_val > 100000:
                        s_val = s_val / 100.0
                    k_strike = _norm_strike_key(s_val)
                except Exception:
                    k_strike = ""
                if name and exp and k_strike and opt_t:
                    for exp_v in _norm_expiry_variants(exp):
                        _ANGEL_TOKEN_INDEX[f"NFO:{name}:{exp_v}:{k_strike}:{opt_t}"] = entry
                if name and k_strike and opt_t:
                    _ANGEL_TOKEN_INDEX.setdefault(f"NFO:{name}::{k_strike}:{opt_t}", entry)
                _ANGEL_TOKEN_INDEX[f"NFO:{tsym}"] = entry
            else:
                bare = tsym.replace("-EQ", "").replace("-BE", "").strip()
                _ANGEL_TOKEN_INDEX[f"{exch_seg}:EQ:{bare}"] = entry
                _ANGEL_TOKEN_INDEX.setdefault(f"EQ:{bare}", entry)
            count += 1
    return count


_LAST_LAZY_FETCH_ATTEMPT: float = 0.0


def init_broker_scrip_masters(force_refresh: bool = False) -> bool:
    """Loads cached Dhan/Angel/Zerodha scrip masters from disk or fetches daily snapshots."""
    global _BROKER_MASTER_INIT_TS, _LAST_LAZY_FETCH_ATTEMPT
    now = time.time()
    if not force_refresh and (_DHAN_TOKEN_INDEX or _ANGEL_TOKEN_INDEX or _ZERODHA_TOKEN_INDEX) and (now - _BROKER_MASTER_INIT_TS) < _BROKER_MASTER_TTL_SEC:
        return True

    os.makedirs(_DATA_DIR, exist_ok=True)
    from app.config import settings
    missing_disk = not (
        os.path.exists(_DHAN_SCRIP_MASTER_FILE)
        and os.path.exists(_ANGEL_SCRIP_MASTER_FILE)
        and os.path.exists(_ZERODHA_SCRIP_MASTER_FILE)
    )
    should_fetch = force_refresh or (missing_disk and (now - _LAST_LAZY_FETCH_ATTEMPT) >= 300.0)
    if settings.ENVIRONMENT != "test" and should_fetch:
        _LAST_LAZY_FETCH_ATTEMPT = now
        try:
            from app.brokers.http_pool import get_broker_http_client
            client = get_broker_http_client()
            d_resp = client.get("https://images.dhan.co/api-data/api-scrip-master.csv", timeout=15.0)
            if d_resp.status_code == 200 and len(d_resp.text) > 1000:
                with open(_DHAN_SCRIP_MASTER_FILE, "w", encoding="utf-8") as f:
                    f.write(d_resp.text)
            a_resp = client.get("https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json", timeout=15.0)
            if a_resp.status_code == 200 and len(a_resp.text) > 1000:
                with open(_ANGEL_SCRIP_MASTER_FILE, "w", encoding="utf-8") as f:
                    f.write(a_resp.text)
            z_resp = client.get("https://api.kite.trade/instruments", timeout=15.0)
            if z_resp.status_code == 200 and len(z_resp.text) > 1000:
                with open(_ZERODHA_SCRIP_MASTER_FILE, "w", encoding="utf-8") as f:
                    f.write(z_resp.text)
        except Exception as net_err:
            logger.debug(f"Broker scrip master fetch skipped: {net_err}")

    if os.path.exists(_DHAN_SCRIP_MASTER_FILE):
        try:
            with open(_DHAN_SCRIP_MASTER_FILE, "r", encoding="utf-8", errors="ignore") as f:
                index_dhan_scrip_master_csv(f.read())
        except Exception:
            pass
    if os.path.exists(_ANGEL_SCRIP_MASTER_FILE):
        try:
            with open(_ANGEL_SCRIP_MASTER_FILE, "r", encoding="utf-8", errors="ignore") as f:
                index_angel_scrip_master_json(f.read())
        except Exception:
            pass
    if os.path.exists(_ZERODHA_SCRIP_MASTER_FILE):
        try:
            with open(_ZERODHA_SCRIP_MASTER_FILE, "r", encoding="utf-8", errors="ignore") as f:
                index_zerodha_instruments_csv(f.read())
        except Exception:
            pass

    _BROKER_MASTER_INIT_TS = now
    return bool(_DHAN_TOKEN_INDEX or _ANGEL_TOKEN_INDEX or _ZERODHA_TOKEN_INDEX)


def resolve_zerodha_instrument(
    symbol: str,
    exchange: str = "NSE",
    expiry: Optional[str] = None,
    strike: Optional[float] = None,
    option_type: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    init_broker_scrip_masters(force_refresh=False)
    clean = str(symbol or "").replace(".NS", "").replace(".BO", "").strip().upper()
    exch = str(exchange or "NSE").strip().upper()
    if exch in ("NFO", "BFO") or (strike and option_type):
        ks = _norm_strike_key(strike)
        opt = str(option_type or "").upper()
        exp = str(expiry or "")[:10]
        return (
            _ZERODHA_TOKEN_INDEX.get(f"NFO:{clean}:{exp}:{ks}:{opt}")
            or _ZERODHA_TOKEN_INDEX.get(f"NFO:{clean}::{ks}:{opt}")
            or _ZERODHA_TOKEN_INDEX.get(f"NFO:{clean}")
        )
    return _ZERODHA_TOKEN_INDEX.get(f"{exch}:EQ:{clean}") or _ZERODHA_TOKEN_INDEX.get(f"EQ:{clean}")


def resolve_zerodha_by_token(instrument_token: Any) -> Optional[Dict[str, Any]]:
    init_broker_scrip_masters(force_refresh=False)
    return _ZERODHA_TOKEN_INDEX.get(f"TOK:{str(instrument_token or '').strip()}")


def resolve_dhan_security_id(
    symbol: str,
    exchange: str = "NSE",
    segment: str = "EQ",
    expiry: Optional[str] = None,
    strike: Optional[float] = None,
    option_type: Optional[str] = None,
) -> Optional[str]:
    init_broker_scrip_masters(force_refresh=False)
    clean = str(symbol or "").replace(".NS", "").replace(".BO", "").strip().upper()
    exch = str(exchange or "NSE").strip().upper()
    if segment.upper() in ("FNO", "NFO") or (strike and option_type):
        ks = _norm_strike_key(strike)
        opt = str(option_type or "").upper()
        exp = str(expiry or "")[:10]
        return (
            _DHAN_TOKEN_INDEX.get(f"NFO:{clean}:{exp}:{ks}:{opt}")
            or _DHAN_TOKEN_INDEX.get(f"NFO:{clean}")
        )
    return _DHAN_TOKEN_INDEX.get(f"{exch}:EQ:{clean}") or _DHAN_TOKEN_INDEX.get(f"EQ:{clean}")


def resolve_angel_symbol_token(
    symbol: str,
    exchange: str = "NSE",
    expiry: Optional[str] = None,
    strike: Optional[float] = None,
    option_type: Optional[str] = None,
) -> Optional[Dict[str, str]]:
    init_broker_scrip_masters(force_refresh=False)
    clean = str(symbol or "").replace("-EQ", "").replace(".NS", "").replace(".BO", "").strip().upper()
    exch = str(exchange or "NSE").strip().upper()
    if exch in ("NFO", "BFO") or (strike and option_type):
        ks = _norm_strike_key(strike)
        opt = str(option_type or "").upper()
        for exp_v in (_norm_expiry_variants(expiry) or [""]):
            hit = _ANGEL_TOKEN_INDEX.get(f"NFO:{clean}:{exp_v}:{ks}:{opt}")
            if hit:
                return hit
        return (
            _ANGEL_TOKEN_INDEX.get(f"NFO:{clean}::{ks}:{opt}")
            or _ANGEL_TOKEN_INDEX.get(f"NFO:{clean}")
        )
    return _ANGEL_TOKEN_INDEX.get(f"{exch}:EQ:{clean}") or _ANGEL_TOKEN_INDEX.get(f"EQ:{clean}")


def resolve_fno_lot_size(symbol: str) -> Optional[int]:
    """Resolves current F&O contract lot size dynamically from loaded exchange/broker scrip masters."""
    clean = str(symbol or "").replace(".NS", "").replace(".BO", "").strip().upper()
    if not clean:
        return None
    init_broker_scrip_masters(force_refresh=False)
    if clean in _FNO_LOT_SIZES and _FNO_LOT_SIZES[clean] > 0:
        return _FNO_LOT_SIZES[clean]
    for idx in (_ZERODHA_TOKEN_INDEX, _ANGEL_TOKEN_INDEX):
        for k, v in idx.items():
            if k.startswith(f"NFO:{clean}:"):
                try:
                    ls = int(float(v.get("lot_size") or 0))
                    if ls > 0:
                        _FNO_LOT_SIZES[clean] = ls
                        return ls
                except Exception:
                    continue
    return None
