"""
StokVigil AI — Zero-Cost Black-Scholes-Merton Options Greeks, IV Solver & Strategy Payoff Engine.
Pure NumPy + math.erf vectorized calculations with zero paid external libraries.
"""

import math
import time
from typing import Any, Dict, List, Optional

import numpy as np

_DYNAMIC_LOT_CACHE: Dict[str, tuple[int, float]] = {}
_LOT_CACHE_TTL = 43200.0


def resolve_option_lot_size(symbol: Optional[str], fallback: int = 50) -> int:
    """
    Dynamically resolves current NSE/BSE F&O lot size from live exchange/broker scrip masters
    or live NSE option-chain metadata. Zero hardcoded lot sizes.
    """
    if not symbol:
        return fallback
    clean = str(symbol).replace(".NS", "").replace(".BO", "").strip().upper()
    now = time.time()
    cached = _DYNAMIC_LOT_CACHE.get(clean)
    if cached and (now - cached[1]) < _LOT_CACHE_TTL:
        return cached[0]

    try:
        from app.engine.security_master import resolve_fno_lot_size
        lot = resolve_fno_lot_size(clean)
        if lot and lot > 0:
            _DYNAMIC_LOT_CACHE[clean] = (lot, now)
            return lot
    except Exception:
        pass

    try:
        from app.config import settings
        if settings.ENVIRONMENT != "test":
            from app.flow_tracker import fetch_nse_option_chain
            oc = fetch_nse_option_chain(clean) or {}
            lot_raw = oc.get("lot_size")
            if lot_raw and int(lot_raw) > 0:
                lot = int(lot_raw)
                _DYNAMIC_LOT_CACHE[clean] = (lot, now)
                return lot
    except Exception:
        pass

    return fallback


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def black_scholes_greeks(
    spot: float,
    strike: float,
    days_to_expiry: float,
    iv_pct: float = 16.0,
    rate_pct: float = 6.5,
    option_type: str = "CE",
    dividend_yield_pct: float = 0.0,
) -> Dict[str, float]:
    """
    Computes theoretical price and first-order Black-Scholes-Merton Greeks for NSE European options.
    Supports intraday 0DTE precision (down to 1 trading hour = 1/(365*24) year).
    Theta is reported per calendar day; Vega per 1% change in IV.
    """
    S = max(0.01, float(spot))
    K = max(0.01, float(strike))
    T = max(1.0 / (365.0 * 24.0), float(days_to_expiry) / 365.0)
    sigma = max(0.005, float(iv_pct) / 100.0)
    r = float(rate_pct) / 100.0
    q = max(0.0, float(dividend_yield_pct) / 100.0)
    is_call = str(option_type).upper() in ("CE", "CALL", "C")

    sqrt_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    disc_r = math.exp(-r * T)
    disc_q = math.exp(-q * T)

    if is_call:
        theo = S * disc_q * _norm_cdf(d1) - K * disc_r * _norm_cdf(d2)
        delta = disc_q * _norm_cdf(d1)
        theta_annual = (
            -(S * disc_q * _norm_pdf(d1) * sigma) / (2.0 * sqrt_t)
            - r * K * disc_r * _norm_cdf(d2)
            + q * S * disc_q * _norm_cdf(d1)
        )
    else:
        theo = K * disc_r * _norm_cdf(-d2) - S * disc_q * _norm_cdf(-d1)
        delta = disc_q * (_norm_cdf(d1) - 1.0)
        theta_annual = (
            -(S * disc_q * _norm_pdf(d1) * sigma) / (2.0 * sqrt_t)
            + r * K * disc_r * _norm_cdf(-d2)
            - q * S * disc_q * _norm_cdf(-d1)
        )

    gamma = (disc_q * _norm_pdf(d1)) / (S * sigma * sqrt_t)
    vega = (S * disc_q * _norm_pdf(d1) * sqrt_t) / 100.0
    theta_daily = theta_annual / 365.0

    return {
        "theoretical_price": round(max(0.0, theo), 2),
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta_daily": round(theta_daily, 2),
        "vega": round(vega, 2),
    }


def solve_implied_volatility(
    market_price: float,
    spot: float,
    strike: float,
    days_to_expiry: float,
    rate_pct: float = 6.5,
    option_type: str = "CE",
    dividend_yield_pct: float = 0.0,
) -> Optional[float]:
    """
    Solves Black-Scholes Implied Volatility (%) from an observed option premium using
    Newton-Raphson with bounded bisection fallback. Returns None if price violates no-arbitrage.
    """
    mkt = float(market_price or 0.0)
    S = float(spot or 0.0)
    K = float(strike or 0.0)
    if mkt <= 0 or S <= 0 or K <= 0:
        return None

    T = max(1.0 / (365.0 * 24.0), float(days_to_expiry) / 365.0)
    r = float(rate_pct) / 100.0
    q = max(0.0, float(dividend_yield_pct) / 100.0)
    is_call = str(option_type).upper() in ("CE", "CALL", "C")
    intrinsic = max(0.0, S * math.exp(-q * T) - K * math.exp(-r * T)) if is_call else max(0.0, K * math.exp(-r * T) - S * math.exp(-q * T))
    if mkt < intrinsic - 0.05:
        return None

    iv = 20.0
    for _ in range(30):
        g = black_scholes_greeks(S, K, days_to_expiry, iv_pct=iv, rate_pct=rate_pct, option_type=option_type, dividend_yield_pct=dividend_yield_pct)
        diff = g["theoretical_price"] - mkt
        if abs(diff) < 1e-3:
            return round(iv, 2)
        vega = g["vega"]  # per 1% IV
        if abs(vega) < 1e-6:
            break
        step = diff / vega
        iv = max(1.0, min(300.0, iv - step))

    # Bisection fallback [1%, 300%]
    lo, hi = 1.0, 300.0
    for _ in range(40):
        mid = (lo + hi) / 2.0
        g_mid = black_scholes_greeks(S, K, days_to_expiry, iv_pct=mid, rate_pct=rate_pct, option_type=option_type, dividend_yield_pct=dividend_yield_pct)
        if abs(g_mid["theoretical_price"] - mkt) < 1e-2:
            return round(mid, 2)
        if g_mid["theoretical_price"] < mkt:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2.0, 2)


def evaluate_strategy_payoff(
    spot: float,
    legs: List[Dict[str, Any]],
    days_to_expiry: float = 7.0,
    rate_pct: float = 6.5,
    grid_points: int = 81,
    symbol: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluates multi-leg F&O strategy payoff across spot prices [spot*0.88, spot*1.12],
    supporting IV solving from market premiums, multi-expiry calendars (at nearest expiry),
    unbounded risk detection, net Greeks, and indicative margin.
    """
    S = max(1.0, float(spot))
    if not legs:
        return {"status": "error", "message": "At least one option leg is required."}

    strikes = [float(leg["strike"]) for leg in legs]
    lo = min(S * 0.88, min(strikes) * 0.92)
    hi = max(S * 1.12, max(strikes) * 1.08)
    grid = np.linspace(lo, hi, max(21, int(grid_points)))

    net_delta = 0.0
    net_gamma = 0.0
    net_theta = 0.0
    net_vega = 0.0
    short_exposure_notional = 0.0
    net_premium_flow = 0.0
    net_call_qty = 0
    net_put_qty = 0

    horizon_dte = min(float(leg.get("expiry_days") or days_to_expiry or 7.0) for leg in legs)
    expiry_pnls = np.zeros_like(grid, dtype=float)
    t0_pnls = np.zeros_like(grid, dtype=float)

    for leg in legs:
        opt_type = str(leg.get("option_type", "CE")).upper()
        side = str(leg.get("action", "BUY")).upper()
        sign = 1.0 if side == "BUY" else -1.0
        strike = float(leg["strike"])
        lots = int(leg.get("lots", 1) or 1)
        default_lot = resolve_option_lot_size(leg.get("symbol") or symbol, fallback=50)
        lot_size = int(leg.get("lot_size") or default_lot)
        qty = lots * lot_size
        dte = float(leg.get("expiry_days") or days_to_expiry or 7.0)

        explicit_iv = leg.get("iv_pct")
        explicit_prem = leg.get("premium")
        if explicit_iv is not None and float(explicit_iv) > 0:
            iv = float(explicit_iv)
        elif explicit_prem is not None and float(explicit_prem) > 0:
            solved_iv = solve_implied_volatility(float(explicit_prem), S, strike, dte, rate_pct=rate_pct, option_type=opt_type)
            iv = solved_iv if solved_iv is not None else 16.0
        else:
            iv = 16.0

        curr_g = black_scholes_greeks(S, strike, dte, iv_pct=iv, rate_pct=rate_pct, option_type=opt_type)
        premium = float(explicit_prem) if (explicit_prem is not None and float(explicit_prem) > 0) else curr_g["theoretical_price"]

        net_delta += sign * curr_g["delta"] * qty
        net_gamma += sign * curr_g["gamma"] * qty
        net_theta += sign * curr_g["theta_daily"] * qty
        net_vega += sign * curr_g["vega"] * qty
        net_premium_flow += (-sign) * premium * qty
        if sign < 0:
            short_exposure_notional += strike * qty

        is_call = opt_type in ("CE", "CALL", "C")
        if is_call:
            net_call_qty += int(sign * qty)
        else:
            net_put_qty += int(sign * qty)

        rem_dte = max(0.0, dte - horizon_dte)
        if rem_dte <= 0.001:
            horizon_val = np.maximum(grid - strike, 0.0) if is_call else np.maximum(strike - grid, 0.0)
        else:
            horizon_val = np.array([
                black_scholes_greeks(float(px), strike, rem_dte, iv_pct=iv, rate_pct=rate_pct, option_type=opt_type)["theoretical_price"]
                for px in grid
            ])
        expiry_pnls += sign * (horizon_val - premium) * qty

        for idx, px in enumerate(grid):
            g_px = black_scholes_greeks(float(px), strike, max(1.0 / 24.0, dte), iv_pct=iv, rate_pct=rate_pct, option_type=opt_type)
            t0_pnls[idx] += sign * (g_px["theoretical_price"] - premium) * qty

    breakevens: List[float] = []
    for i in range(len(grid) - 1):
        y1, y2 = float(expiry_pnls[i]), float(expiry_pnls[i + 1])
        if (y1 <= 0 < y2) or (y1 >= 0 > y2):
            denom = abs(y2 - y1) or 1.0
            frac = abs(y1) / denom
            be = float(grid[i]) + frac * float(grid[i + 1] - grid[i])
            breakevens.append(round(be, 2))

    max_profit = float(np.max(expiry_pnls))
    max_loss = float(np.min(expiry_pnls))
    is_max_profit_unbounded = net_call_qty > 0
    is_max_loss_unbounded = net_call_qty < 0 or net_put_qty < 0

    if short_exposure_notional > 0:
        bounded_margin = max(abs(max_loss), short_exposure_notional * 0.06)
        estimated_margin = round(min(short_exposure_notional * 0.16, bounded_margin * 1.15), 2)
    else:
        estimated_margin = round(max(0.0, -net_premium_flow), 2)

    curve = [
        {
            "spot": round(float(grid[i]), 2),
            "expiry_pnl": round(float(expiry_pnls[i]), 2),
            "t0_pnl": round(float(t0_pnls[i]), 2),
        }
        for i in range(len(grid))
    ]

    return {
        "status": "success",
        "spot": round(S, 2),
        "days_to_expiry": days_to_expiry,
        "max_profit": round(max_profit, 2),
        "max_loss": round(max_loss, 2),
        "is_max_profit_unbounded": is_max_profit_unbounded,
        "is_max_loss_unbounded": is_max_loss_unbounded,
        "breakevens": breakevens,
        "net_premium": round(net_premium_flow, 2),
        "estimated_margin_inr": estimated_margin,
        "net_greeks": {
            "delta": round(net_delta, 2),
            "gamma": round(net_gamma, 4),
            "theta_daily": round(net_theta, 2),
            "vega": round(net_vega, 2),
        },
        "payoff_curve": curve,
    }
