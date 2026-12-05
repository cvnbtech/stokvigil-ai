"""
StokVigil AI — Zero-Cost Black-Scholes-Merton Options Greeks, IV & Strategy Payoff Engine.
Pure NumPy + math.erf vectorized calculations with zero paid external libraries.
"""

import math
from typing import Any, Dict, List, Optional

import numpy as np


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
) -> Dict[str, float]:
    """
    Computes theoretical price and first-order Black-Scholes Greeks for NSE European options.
    Theta is reported per calendar day; Vega per 1% change in IV.
    """
    S = max(0.01, float(spot))
    K = max(0.01, float(strike))
    T = max(1.0 / 365.0, float(days_to_expiry) / 365.0)
    sigma = max(0.01, float(iv_pct) / 100.0)
    r = float(rate_pct) / 100.0
    is_call = str(option_type).upper() in ("CE", "CALL", "C")

    sqrt_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    disc = math.exp(-r * T)

    if is_call:
        theo = S * _norm_cdf(d1) - K * disc * _norm_cdf(d2)
        delta = _norm_cdf(d1)
        theta_annual = -(S * _norm_pdf(d1) * sigma) / (2.0 * sqrt_t) - r * K * disc * _norm_cdf(d2)
    else:
        theo = K * disc * _norm_cdf(-d2) - S * _norm_cdf(-d1)
        delta = _norm_cdf(d1) - 1.0
        theta_annual = -(S * _norm_pdf(d1) * sigma) / (2.0 * sqrt_t) + r * K * disc * _norm_cdf(-d2)

    gamma = _norm_pdf(d1) / (S * sigma * sqrt_t)
    vega = (S * _norm_pdf(d1) * sqrt_t) / 100.0
    theta_daily = theta_annual / 365.0

    return {
        "theoretical_price": round(max(0.0, theo), 2),
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta_daily": round(theta_daily, 2),
        "vega": round(vega, 2),
    }


def evaluate_strategy_payoff(
    spot: float,
    legs: List[Dict[str, Any]],
    days_to_expiry: float = 7.0,
    rate_pct: float = 6.5,
    grid_points: int = 81,
) -> Dict[str, Any]:
    """
    Evaluates multi-leg F&O strategy payoff across spot prices [spot*0.85, spot*1.15],
    returning expiry P&L curve, T+0 theoretical P&L curve, breakevens, net Greeks,
    and indicative SPAN + Exposure margin estimate.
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

    expiry_pnls = np.zeros_like(grid, dtype=float)
    t0_pnls = np.zeros_like(grid, dtype=float)

    for leg in legs:
        opt_type = str(leg.get("option_type", "CE")).upper()
        side = str(leg.get("action", "BUY")).upper()
        sign = 1.0 if side == "BUY" else -1.0
        strike = float(leg["strike"])
        lots = int(leg.get("lots", 1) or 1)
        lot_size = int(leg.get("lot_size", 50) or 50)
        qty = lots * lot_size
        iv = float(leg.get("iv_pct", 16.0) or 16.0)
        dte = float(leg.get("expiry_days") or days_to_expiry or 7.0)

        curr_g = black_scholes_greeks(S, strike, dte, iv_pct=iv, rate_pct=rate_pct, option_type=opt_type)
        premium = float(leg.get("premium") or curr_g["theoretical_price"])

        net_delta += sign * curr_g["delta"] * qty
        net_gamma += sign * curr_g["gamma"] * qty
        net_theta += sign * curr_g["theta_daily"] * qty
        net_vega += sign * curr_g["vega"] * qty
        net_premium_flow += (-sign) * premium * qty  # credit positive if SELL
        if sign < 0:
            short_exposure_notional += strike * qty

        is_call = opt_type in ("CE", "CALL", "C")
        intrinsic = np.maximum(grid - strike, 0.0) if is_call else np.maximum(strike - grid, 0.0)
        expiry_pnls += sign * (intrinsic - premium) * qty

        for idx, px in enumerate(grid):
            g_px = black_scholes_greeks(float(px), strike, max(1.0, dte), iv_pct=iv, rate_pct=rate_pct, option_type=opt_type)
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

    # Indicative NSE SPAN + Exposure margin estimate (~14% short option notional, offset by bounded loss)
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
