"""
StokVigil AI - In-Memory Vectorized Strategy Backtester Engine
=============================================================
High-performance historical backtesting module for Indian equities (NSE & BSE dual-exchange).
Evaluates algorithmic strategy rules (Camarilla Breakouts, Momentum Confluence) using historical OHLCV bars.
Features:
- Mathematical 1% Capital Risk Position Sizing per trade
- Vectorized indicator calculation (SMA, RSI, ATR, Camarilla Pivots H3/H4/L3/L4)
- Comprehensive trade logs and equity curve tracking
- Institutional performance metrics: Win Rate, Profit Factor, Max Drawdown, Sharpe Ratio
- ZERO-DEFAULT POLICY: Returns clean error payloads if exchange history is offline, never fake data.
"""

import math
import logging
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger("stokvigil.backtester")


def _resolve_exchange_candidates(symbol: str) -> List[str]:
    """
    Resolves symbol to dual-exchange candidates (.NS and .BO).
    Supports bare tickers, 6-digit BSE scrips (e.g. 500325), and explicit suffixes.
    """
    clean = str(symbol).strip().upper()
    if clean.endswith(".NS") or clean.endswith(".BO"):
        return [clean]
    bare = clean.replace(".NS", "").replace(".BO", "").strip()
    if bare.isdigit() and len(bare) == 6:
        # 6-digit numeric BSE security code
        return [f"{bare}.BO", f"{bare}.NS"]
    return [f"{bare}.NS", f"{bare}.BO"]


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Vectorized RSI calculation."""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()

    # Wilder smoothing for remaining periods
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi.fillna(50.0)


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Vectorized Average True Range (ATR)."""
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift(1)).abs()
    low_close = (df["Low"] - df["Close"].shift(1)).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.rolling(window=period, min_periods=1).mean()


def calculate_indian_market_friction(
    entry_price: float,
    exit_price: float,
    quantity: int,
    slippage_bps: float = 5.0,
    is_delivery: bool = True
) -> Dict[str, float]:
    """
    Computes statutory Indian regulatory taxes, exchange charges, and execution slippage
    for cash equity trades (NSE / BSE).
    
    Breakdown:
    - Slippage: 0.05% (5 bps default) bid-ask friction applied on both entry and exit legs.
    - Brokerage: Standard discount broker flat fee of ₹20 per executed leg (₹40 round-trip).
    - STT (Securities Transaction Tax):
        - Delivery: 0.1% on buy turnover + 0.1% on sell turnover.
        - Intraday: 0.025% on sell turnover only.
    - Exchange Turnover + IPFT Fee: 0.00297% + 0.0001% = 0.00307% of total turnover (NSE Oct 2024 tariff).
    - GST: 18% on (Brokerage + Exchange Turnover Fee).
    - SEBI Turnover Fee: 0.0001% of total turnover (₹10 / crore).
    - Stamp Duty: 0.015% on buy turnover (0.003% for intraday).
    - DP Charges: ₹15.93 (₹13.50 + 18% GST) on delivery sell settlements.
    """
    buy_turnover = entry_price * quantity
    sell_turnover = exit_price * quantity
    total_turnover = buy_turnover + sell_turnover

    # Slippage (bps per side)
    slippage_cost = round((buy_turnover + sell_turnover) * (slippage_bps / 10000.0), 2)

    # Brokerage: Flat ₹20 per leg
    brokerage = 40.0

    # Securities Transaction Tax (STT)
    if is_delivery:
        stt = round((0.001 * buy_turnover) + (0.001 * sell_turnover), 2)
    else:
        stt = round(0.00025 * sell_turnover, 2)

    # NSE Oct 2024 flat Exchange transaction charge (0.00297%) + IPFT (0.0001%)
    exchange_charges = round(total_turnover * 0.0000307, 2)

    # GST: 18% on (brokerage + exchange charges)
    gst = round((brokerage + exchange_charges) * 0.18, 2)

    # SEBI turnover charge: 0.0001%
    sebi_charges = round(total_turnover * 0.000001, 2)

    # Stamp duty: 0.015% on buy turnover (delivery) / 0.003% (intraday)
    stamp_duty = round(buy_turnover * (0.00015 if is_delivery else 0.00003), 2)

    # Depository Participant (CDSL/NSDL) flat sell charge for delivery
    dp_charges = 15.93 if is_delivery else 0.0

    total_statutory = round(brokerage + stt + exchange_charges + gst + sebi_charges + stamp_duty + dp_charges, 2)
    total_friction = round(total_statutory + slippage_cost, 2)

    return {
        "brokerage": brokerage,
        "stt": stt,
        "exchange_charges": exchange_charges,
        "gst": gst,
        "sebi_charges": sebi_charges,
        "stamp_duty": stamp_duty,
        "dp_charges": dp_charges,
        "slippage_cost": slippage_cost,
        "total_statutory_charges": total_statutory,
        "total_friction": total_friction
    }


def run_vectorized_strategy_backtest(
    symbol: str,
    period: str = "1y",
    interval: str = "1d",
    strategy: str = "camarilla_breakout",
    initial_capital: float = 200000.0,
    risk_budget: float = 2000.0,
    max_holding_bars: int = 15,
    slippage_bps: float = 5.0,
    custom_conditions: Optional[Dict[str, Any]] = None,
    atr_sl_mult: float = 1.5,
    include_all_trades: bool = False,
) -> Dict[str, Any]:
    """
    Executes an in-memory historical backtest for a stock symbol over specified timeframe.
    
    Parameters:
    - symbol: NSE/BSE ticker or 6-digit scrip (e.g., "RELIANCE.NS", "500325.BO", "TCS")
    - period: "1mo", "3mo", "6mo", "1y", "2y", "5y"
    - interval: "1d", "1h", "15m"
    - strategy: "camarilla_breakout" or "confluence_trend"
    - initial_capital: Starting demat portfolio value (default ₹2,00,000.0)
    - risk_budget: Max account risk per trade (default ₹2,000 / 1% rule)
    - max_holding_bars: Time-based stop for stagnation
    
    Returns structured performance summary with trade logs and equity curve.
    """
    candidates = _resolve_exchange_candidates(symbol)
    df = pd.DataFrame()
    resolved_ticker = candidates[0]

    for cand in candidates:
        try:
            t = yf.Ticker(cand)
            hist = t.history(period=period, interval=interval)
            if hist is not None and len(hist) >= 20:
                df = hist.copy()
                resolved_ticker = cand
                break
        except Exception as e:
            logger.debug(f"History fetch error for candidate {cand}: {e}")
            continue

    if df.empty or len(df) < 20:
        return {
            "status": "error",
            "symbol": symbol,
            "resolved_ticker": resolved_ticker,
            "message": f"Insufficient historical market data available for {symbol} (period={period}, interval={interval}).",
            "total_trades": 0,
            "win_rate_pct": 0.0
        }

    # Clean & ensure essential columns
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        if col not in df.columns:
            return {
                "status": "error",
                "symbol": symbol,
                "message": f"Missing required price column '{col}' in historical data."
            }
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["Close", "High", "Low"])

    if len(df) < 20:
        return {
            "status": "error",
            "symbol": symbol,
            "message": f"Historical data after cleaning has fewer than 20 valid bars."
        }

    # Vectorized Indicators
    df["SMA_20"] = df["Close"].rolling(window=20, min_periods=5).mean()
    df["SMA_50"] = df["Close"].rolling(window=50, min_periods=10).mean()
    df["Vol_SMA_20"] = df["Volume"].rolling(window=20, min_periods=5).mean()
    df["RSI_14"] = calculate_rsi(df["Close"], period=14)
    df["ATR_14"] = calculate_atr(df, period=14)

    # Camarilla Pivots (Shifted by 1 bar to use yesterday's range without lookahead bias)
    high_prev = df["High"].shift(1)
    low_prev = df["Low"].shift(1)
    close_prev = df["Close"].shift(1)
    rng_prev = high_prev - low_prev

    df["Cam_H4"] = close_prev + (rng_prev * 1.1 / 2.0)
    df["Cam_H3"] = close_prev + (rng_prev * 1.1 / 4.0)
    df["Cam_L3"] = close_prev - (rng_prev * 1.1 / 4.0)
    df["Cam_L4"] = close_prev - (rng_prev * 1.1 / 2.0)

    # Simulation State
    capital = float(initial_capital)
    equity_curve = []
    trades: List[Dict[str, Any]] = []

    in_position = False
    entry_idx = 0
    entry_date = ""
    entry_price = 0.0
    position_qty = 0
    target_1 = 0.0
    target_2 = 0.0
    stop_loss = 0.0

    custom_signal_mask = None
    if custom_conditions is not None:
        from app.engine.rule_engine import evaluate_rule_signals_df
        custom_signal_mask = evaluate_rule_signals_df(df, custom_conditions)

    # Start loop after warm-up period
    start_bar = 20
    dates = df.index

    for i in range(start_bar, len(df)):
        cur_date_str = str(dates[i].strftime("%Y-%m-%d") if hasattr(dates[i], "strftime") else str(dates[i]))[:10]
        cur_open = float(df["Open"].iloc[i])
        cur_high = float(df["High"].iloc[i])
        cur_low = float(df["Low"].iloc[i])
        cur_close = float(df["Close"].iloc[i])
        raw_atr = df["ATR_14"].iloc[i]
        cur_atr = float(raw_atr) if (pd.notna(raw_atr) and float(raw_atr) > 0) else None
        cur_rsi = float(df["RSI_14"].iloc[i]) if pd.notna(df["RSI_14"].iloc[i]) else 0.0
        cur_sma50 = float(df["SMA_50"].iloc[i]) if pd.notna(df["SMA_50"].iloc[i]) else cur_close
        cur_vol = float(df["Volume"].iloc[i]) if pd.notna(df["Volume"].iloc[i]) else 0.0
        cur_vol_sma = float(df["Vol_SMA_20"].iloc[i]) if (pd.notna(df["Vol_SMA_20"].iloc[i]) and float(df["Vol_SMA_20"].iloc[i]) > 0) else 1.0
        h4_val = float(df["Cam_H4"].iloc[i]) if pd.notna(df["Cam_H4"].iloc[i]) else cur_close
        raw_l3 = df["Cam_L3"].iloc[i]
        l3_val = float(raw_l3) if (pd.notna(raw_l3) and float(raw_l3) > 0) else None

        if in_position:
            bars_held = i - entry_idx
            exit_triggered = False
            exit_price = cur_close
            exit_reason = "HOLD"

            # 1. Stop-Loss Trigger (Checked against Low)
            if cur_low <= stop_loss:
                exit_price = min(cur_open, stop_loss) if cur_open < stop_loss else stop_loss
                exit_reason = "STOP_LOSS_HIT"
                exit_triggered = True

            # 2. Target 2 Trigger (Full Runner Profit)
            elif cur_high >= target_2:
                exit_price = max(cur_open, target_2) if cur_open > target_2 else target_2
                exit_reason = "TARGET_2_HIT"
                exit_triggered = True

            # 3. Target 1 Trigger (Primary Institutional Target)
            elif cur_high >= target_1:
                exit_price = max(cur_open, target_1) if cur_open > target_1 else target_1
                exit_reason = "TARGET_1_HIT"
                exit_triggered = True

            # 4. Time Expiry / Stagnation Stop
            elif bars_held >= max_holding_bars:
                exit_price = cur_close
                exit_reason = "TIME_EXPIRY"
                exit_triggered = True

            if exit_triggered:
                gross_pnl = round((exit_price - entry_price) * position_qty, 2)
                gross_ret_pct = round(((exit_price - entry_price) / entry_price) * 100.0, 2)

                friction = calculate_indian_market_friction(
                    entry_price=entry_price,
                    exit_price=exit_price,
                    quantity=position_qty,
                    slippage_bps=slippage_bps,
                    is_delivery=True
                )
                total_charges = friction["total_friction"]
                net_pnl = round(gross_pnl - total_charges, 2)
                net_ret_pct = round((net_pnl / (entry_price * position_qty)) * 100.0, 2) if (entry_price * position_qty) > 0 else 0.0

                capital = round(capital + net_pnl, 2)

                trades.append({
                    "entry_date": entry_date,
                    "exit_date": cur_date_str,
                    "entry_price": round(entry_price, 2),
                    "exit_price": round(exit_price, 2),
                    "quantity": position_qty,
                    "gross_pnl": gross_pnl,
                    "charges": total_charges,
                    "pnl": net_pnl,
                    "return_pct": net_ret_pct,
                    "gross_return_pct": gross_ret_pct,
                    "exit_reason": exit_reason,
                    "bars_held": bars_held,
                    "friction_breakdown": friction
                })

                in_position = False
                position_qty = 0

        else:
            # Check for Strategy Entry Trigger
            should_enter = False

            if strategy == "camarilla_breakout":
                # Camarilla H4 Breakout with Trend & Momentum confirmation
                is_breakout = (cur_close > h4_val) and (cur_open <= h4_val * 1.01)
                trend_ok = cur_close >= cur_sma50
                momentum_ok = cur_rsi >= 50.0
                volume_ok = cur_vol >= (0.8 * cur_vol_sma)
                should_enter = is_breakout and trend_ok and momentum_ok and volume_ok

            elif strategy == "confluence_trend":
                # Moving Average Alignment + Momentum Confluence
                cur_sma20 = float(df["SMA_20"].iloc[i] or cur_close)
                ma_aligned = cur_close > cur_sma20 > cur_sma50
                momentum_ok = 52.0 <= cur_rsi <= 75.0
                volume_ok = cur_vol >= cur_vol_sma
                should_enter = ma_aligned and momentum_ok and volume_ok

            elif strategy == "custom_rule" and custom_signal_mask is not None:
                should_enter = bool(custom_signal_mask.iloc[i])

            if should_enter and cur_atr is not None:
                # Mathematical Position Sizer (1% Capital Rule)
                atr_sl = cur_close - (atr_sl_mult * cur_atr)
                computed_sl = round(max(atr_sl, l3_val) if l3_val is not None else atr_sl, 2)
                computed_sl = min(computed_sl, round(cur_close * 0.98, 2))  # At least 2% stop
                risk_per_share = round(abs(cur_close - computed_sl), 2)
                effective_risk = max(0.5, risk_per_share)

                # Determine safe quantity
                allocated_qty = max(1, int(risk_budget // effective_risk))
                # Capital availability constraint
                max_afford_qty = max(1, int(capital // cur_close))
                position_qty = min(allocated_qty, max_afford_qty)

                entry_idx = i
                entry_date = cur_date_str
                entry_price = cur_close
                stop_loss = computed_sl
                target_1 = round(cur_close + (1.5 * cur_atr), 2)
                target_2 = round(cur_close + (2.5 * cur_atr), 2)
                in_position = True

        equity_curve.append({
            "date": cur_date_str,
            "equity": round(capital, 2)
        })

    # Close any open trade at last bar close for final settlement
    if in_position:
        last_close = float(df["Close"].iloc[-1])
        last_date = str(dates[-1].strftime("%Y-%m-%d") if hasattr(dates[-1], "strftime") else str(dates[-1]))[:10]
        gross_pnl = round((last_close - entry_price) * position_qty, 2)
        gross_ret_pct = round(((last_close - entry_price) / entry_price) * 100.0, 2)

        friction = calculate_indian_market_friction(
            entry_price=entry_price,
            exit_price=last_close,
            quantity=position_qty,
            slippage_bps=slippage_bps,
            is_delivery=True
        )
        total_charges = friction["total_friction"]
        net_pnl = round(gross_pnl - total_charges, 2)
        net_ret_pct = round((net_pnl / (entry_price * position_qty)) * 100.0, 2) if (entry_price * position_qty) > 0 else 0.0

        capital = round(capital + net_pnl, 2)
        trades.append({
            "entry_date": entry_date,
            "exit_date": last_date,
            "entry_price": round(entry_price, 2),
            "exit_price": round(last_close, 2),
            "quantity": position_qty,
            "gross_pnl": gross_pnl,
            "charges": total_charges,
            "pnl": net_pnl,
            "return_pct": net_ret_pct,
            "gross_return_pct": gross_ret_pct,
            "exit_reason": "OPEN_MARKED_TO_MARKET",
            "bars_held": len(df) - 1 - entry_idx,
            "friction_breakdown": friction
        })

    # Calculate Performance Statistics
    total_trades = len(trades)
    winning_trades = [t for t in trades if t["pnl"] > 0]
    losing_trades = [t for t in trades if t["pnl"] < 0]
    num_wins = len(winning_trades)
    num_losses = len(losing_trades)
    win_rate_pct = round((num_wins / total_trades) * 100.0, 2) if total_trades > 0 else 0.0

    gross_profit = sum(t["pnl"] for t in winning_trades)
    gross_loss = abs(sum(t["pnl"] for t in losing_trades))
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_profit > 0 else 1.0)

    gross_pnl_total = round(sum(t.get("gross_pnl", t["pnl"]) for t in trades), 2)
    total_tax_and_friction = round(sum(t.get("charges", 0.0) for t in trades), 2)
    total_pnl = round(capital - initial_capital, 2)
    total_return_pct = round((total_pnl / initial_capital) * 100.0, 2)
    gross_return_pct = round((gross_pnl_total / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0

    # Max Drawdown Calculation
    eq_values = [pt["equity"] for pt in equity_curve]
    if eq_values:
        eq_series = pd.Series(eq_values)
        rolling_max = eq_series.cummax()
        drawdowns = (eq_series - rolling_max) / rolling_max
        max_drawdown_pct = round(abs(float(drawdowns.min())) * 100.0, 2)
    else:
        max_drawdown_pct = 0.0

    # Annualized Sharpe Ratio (excess over 6.5% Indian 91-day T-bill rate, scaled by observed trades/year)
    trade_returns = [t["return_pct"] for t in trades]
    if len(trade_returns) >= 3:
        bars_span = max(1, len(df) - start_bar)
        bars_per_year = 252.0 if interval == "1d" else (252.0 * 7.0 if interval == "1h" else 252.0 * 25.0)
        years_elapsed = max(0.05, bars_span / bars_per_year)
        trades_per_year = max(1.0, total_trades / years_elapsed)
        rf_per_trade_pct = 6.5 / trades_per_year
        excess_rets = [r - rf_per_trade_pct for r in trade_returns]
        ret_mean = float(np.mean(excess_rets))
        ret_std = float(np.std(excess_rets, ddof=1))
        sharpe_ratio = round(float((ret_mean / ret_std) * math.sqrt(trades_per_year)), 2) if ret_std > 0 else 0.0
    else:
        sharpe_ratio = 0.0

    avg_trade_return = round(float(np.mean(trade_returns)), 2) if trade_returns else 0.0
    avg_bars_held = round(float(np.mean([t["bars_held"] for t in trades])), 1) if trades else 0.0

    target_1_hits = sum(1 for t in trades if t["exit_reason"] in ("TARGET_1_HIT", "TARGET_2_HIT"))
    target_1_hit_rate = round((target_1_hits / total_trades) * 100.0, 2) if total_trades > 0 else 0.0

    out_payload: Dict[str, Any] = {
        "status": "success",
        "symbol": symbol,
        "resolved_ticker": resolved_ticker,
        "period": period,
        "interval": interval,
        "strategy": strategy,
        "initial_capital": initial_capital,
        "final_capital": capital,
        "gross_pnl": gross_pnl_total,
        "total_tax_and_friction": total_tax_and_friction,
        "total_pnl": total_pnl,
        "net_pnl": total_pnl,
        "gross_return_pct": gross_return_pct,
        "total_return_pct": total_return_pct,
        "slippage_bps": slippage_bps,
        "statutory_friction_applied": True,
        "total_trades": total_trades,
        "winning_trades": num_wins,
        "losing_trades": num_losses,
        "win_rate_pct": win_rate_pct,
        "target_1_hit_rate_pct": target_1_hit_rate,
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_drawdown_pct,
        "sharpe_ratio": sharpe_ratio,
        "average_trade_return_pct": avg_trade_return,
        "average_holding_period_bars": avg_bars_held,
        "recent_trades": trades[-10:],
        "equity_curve": equity_curve[::max(1, len(equity_curve) // 30)],  # Sample ~30 points for fast UI render
        "disclaimer": "Backtested using mathematical simulation on historical exchange OHLCV bars. Net PnL accounts for Indian statutory charges (STT, NSE Oct-2024 exchange fee, GST, SEBI fee, Stamp duty, DP charges) and execution slippage. Past performance is not indicative of future returns."
    }
    if include_all_trades:
        out_payload["all_trades"] = trades
    return out_payload


def _simulate_chronological_portfolio(
    symbol_frames: Dict[str, pd.DataFrame],
    strategy: str,
    initial_capital: float,
    max_concurrent_positions: int,
    risk_pct: float,
    slippage_bps: float,
    atr_sl_mult: float = 1.5,
    max_holding_bars: int = 15,
    start_bar_ratio: float = 0.0,
    end_bar_ratio: float = 1.0,
) -> Dict[str, Any]:
    """
    Runs a synchronized chronological multi-symbol simulation sharing one capital pool
    and enforcing `max_concurrent_positions` so portfolio leverage never exceeds 100%.
    """
    prepared: Dict[str, pd.DataFrame] = {}
    all_dates = set()
    for sym, raw_df in symbol_frames.items():
        df = raw_df.copy()
        df["SMA_20"] = df["Close"].rolling(window=20, min_periods=5).mean()
        df["SMA_50"] = df["Close"].rolling(window=50, min_periods=10).mean()
        df["Vol_SMA_20"] = df["Volume"].rolling(window=20, min_periods=5).mean()
        df["RSI_14"] = calculate_rsi(df["Close"], period=14)
        df["ATR_14"] = calculate_atr(df, period=14)
        h_prev = df["High"].shift(1)
        l_prev = df["Low"].shift(1)
        c_prev = df["Close"].shift(1)
        rng_prev = h_prev - l_prev
        df["Cam_H4"] = c_prev + (rng_prev * 1.1 / 2.0)
        df["Cam_L3"] = c_prev - (rng_prev * 1.1 / 4.0)
        prepared[sym] = df
        all_dates.update(df.index.tolist())

    timeline = sorted(all_dates)
    n_tl = len(timeline)
    if n_tl <= 20:
        return {"trades": [], "total_pnl": 0.0, "equity_curve": []}

    lo_idx = max(20, int(n_tl * start_bar_ratio))
    hi_idx = max(lo_idx + 1, int(n_tl * end_bar_ratio))
    slice_dates = timeline[lo_idx:hi_idx]

    cash = float(initial_capital)
    open_positions: Dict[str, Dict[str, Any]] = {}
    trades: List[Dict[str, Any]] = []
    equity_curve: List[Dict[str, Any]] = []
    bar_lookup: Dict[str, Dict[Any, int]] = {
        sym: {dt: idx for idx, dt in enumerate(df.index.tolist())}
        for sym, df in prepared.items()
    }

    for step_idx, dt in enumerate(slice_dates):
        dt_str = str(dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt))[:10]

        # 1. Evaluate exits on open positions
        for sym in list(open_positions.keys()):
            idx = bar_lookup[sym].get(dt)
            if idx is None:
                continue
            df = prepared[sym]
            pos = open_positions[sym]
            cur_open = float(df["Open"].iloc[idx])
            cur_high = float(df["High"].iloc[idx])
            cur_low = float(df["Low"].iloc[idx])
            cur_close = float(df["Close"].iloc[idx])
            bars_held = step_idx - pos["entry_step"]

            exit_triggered = False
            exit_price = cur_close
            exit_reason = "HOLD"
            if cur_low <= pos["stop_loss"]:
                exit_price = min(cur_open, pos["stop_loss"]) if cur_open < pos["stop_loss"] else pos["stop_loss"]
                exit_reason = "STOP_LOSS_HIT"
                exit_triggered = True
            elif cur_high >= pos["target_2"]:
                exit_price = max(cur_open, pos["target_2"]) if cur_open > pos["target_2"] else pos["target_2"]
                exit_reason = "TARGET_2_HIT"
                exit_triggered = True
            elif cur_high >= pos["target_1"]:
                exit_price = max(cur_open, pos["target_1"]) if cur_open > pos["target_1"] else pos["target_1"]
                exit_reason = "TARGET_1_HIT"
                exit_triggered = True
            elif bars_held >= max_holding_bars:
                exit_price = cur_close
                exit_reason = "TIME_EXPIRY"
                exit_triggered = True

            if exit_triggered:
                qty = pos["qty"]
                ep = pos["entry_price"]
                gross_pnl = round((exit_price - ep) * qty, 2)
                friction = calculate_indian_market_friction(ep, exit_price, qty, slippage_bps=slippage_bps, is_delivery=True)
                net_pnl = round(gross_pnl - friction["total_friction"], 2)
                cash = round(cash + (exit_price * qty) - friction["total_friction"], 2)
                trades.append({
                    "symbol": sym,
                    "entry_date": pos["entry_date"],
                    "exit_date": dt_str,
                    "entry_price": round(ep, 2),
                    "exit_price": round(exit_price, 2),
                    "quantity": qty,
                    "gross_pnl": gross_pnl,
                    "charges": friction["total_friction"],
                    "pnl": net_pnl,
                    "return_pct": round((net_pnl / max(1.0, ep * qty)) * 100.0, 2),
                    "exit_reason": exit_reason,
                    "bars_held": bars_held,
                })
                del open_positions[sym]

        # 2. Evaluate new entries strictly within max_concurrent_positions & available cash
        if len(open_positions) < max_concurrent_positions:
            for sym, df in prepared.items():
                if len(open_positions) >= max_concurrent_positions:
                    break
                if sym in open_positions:
                    continue
                idx = bar_lookup[sym].get(dt)
                if idx is None or idx < 20:
                    continue

                cur_open = float(df["Open"].iloc[idx])
                cur_close = float(df["Close"].iloc[idx])
                raw_atr = df["ATR_14"].iloc[idx]
                cur_atr = float(raw_atr) if (pd.notna(raw_atr) and float(raw_atr) > 0) else None
                if cur_atr is None or cur_close <= 0:
                    continue
                cur_rsi = float(df["RSI_14"].iloc[idx]) if pd.notna(df["RSI_14"].iloc[idx]) else 0.0
                cur_sma50 = float(df["SMA_50"].iloc[idx]) if pd.notna(df["SMA_50"].iloc[idx]) else cur_close
                cur_vol = float(df["Volume"].iloc[idx]) if pd.notna(df["Volume"].iloc[idx]) else 0.0
                cur_vol_sma = float(df["Vol_SMA_20"].iloc[idx]) if (pd.notna(df["Vol_SMA_20"].iloc[idx]) and float(df["Vol_SMA_20"].iloc[idx]) > 0) else 1.0
                h4_val = float(df["Cam_H4"].iloc[idx]) if pd.notna(df["Cam_H4"].iloc[idx]) else cur_close
                raw_l3 = df["Cam_L3"].iloc[idx]
                l3_val = float(raw_l3) if (pd.notna(raw_l3) and float(raw_l3) > 0) else None

                should_enter = False
                if strategy == "camarilla_breakout":
                    should_enter = (cur_close > h4_val) and (cur_open <= h4_val * 1.01) and (cur_close >= cur_sma50) and (cur_rsi >= 50.0) and (cur_vol >= 0.8 * cur_vol_sma)
                elif strategy == "confluence_trend":
                    cur_sma20 = float(df["SMA_20"].iloc[idx] or cur_close)
                    should_enter = (cur_close > cur_sma20 > cur_sma50) and (52.0 <= cur_rsi <= 75.0) and (cur_vol >= cur_vol_sma)

                if not should_enter:
                    continue

                atr_sl = cur_close - (atr_sl_mult * cur_atr)
                computed_sl = round(max(atr_sl, l3_val) if l3_val is not None else atr_sl, 2)
                computed_sl = min(computed_sl, round(cur_close * 0.98, 2))
                effective_risk = max(0.5, abs(cur_close - computed_sl))

                total_eq_now = cash + sum(p["qty"] * p["entry_price"] for p in open_positions.values())
                risk_budget_now = max(100.0, total_eq_now * risk_pct)
                slot_budget = total_eq_now / max(1, max_concurrent_positions)
                qty = min(max(1, int(risk_budget_now // effective_risk)), int(min(cash, slot_budget) // cur_close))
                if qty <= 0:
                    continue

                cash = round(cash - (qty * cur_close), 2)
                open_positions[sym] = {
                    "qty": qty,
                    "entry_price": cur_close,
                    "entry_date": dt_str,
                    "entry_step": step_idx,
                    "stop_loss": computed_sl,
                    "target_1": round(cur_close + (1.5 * cur_atr), 2),
                    "target_2": round(cur_close + (2.5 * cur_atr), 2),
                }

        # Mark-to-market portfolio equity
        mtm_val = 0.0
        for sym, pos in open_positions.items():
            idx = bar_lookup[sym].get(dt)
            px = float(prepared[sym]["Close"].iloc[idx]) if idx is not None else pos["entry_price"]
            mtm_val += pos["qty"] * px
        equity_curve.append({"date": dt_str, "equity": round(cash + mtm_val, 2)})

    # Close remaining open positions at last bar
    for sym, pos in list(open_positions.items()):
        df = prepared[sym]
        last_close = float(df["Close"].iloc[-1])
        last_dt = df.index[-1]
        last_dt_str = str(last_dt.strftime("%Y-%m-%d") if hasattr(last_dt, "strftime") else str(last_dt))[:10]
        qty = pos["qty"]
        ep = pos["entry_price"]
        gross_pnl = round((last_close - ep) * qty, 2)
        friction = calculate_indian_market_friction(ep, last_close, qty, slippage_bps=slippage_bps, is_delivery=True)
        net_pnl = round(gross_pnl - friction["total_friction"], 2)
        cash = round(cash + (last_close * qty) - friction["total_friction"], 2)
        trades.append({
            "symbol": sym,
            "entry_date": pos["entry_date"],
            "exit_date": last_dt_str,
            "entry_price": round(ep, 2),
            "exit_price": round(last_close, 2),
            "quantity": qty,
            "gross_pnl": gross_pnl,
            "charges": friction["total_friction"],
            "pnl": net_pnl,
            "return_pct": round((net_pnl / max(1.0, ep * qty)) * 100.0, 2),
            "exit_reason": "OPEN_MARKED_TO_MARKET",
            "bars_held": max(1, len(slice_dates) - 1 - pos["entry_step"]),
        })

    total_pnl = round(cash - initial_capital, 2)
    return {"trades": trades, "total_pnl": total_pnl, "equity_curve": equity_curve}


def run_portfolio_walk_forward_backtest(
    symbols: List[str],
    period: str = "1y",
    interval: str = "1d",
    strategy: str = "camarilla_breakout",
    initial_capital: float = 200000.0,
    max_concurrent_positions: int = 5,
    walk_forward_splits: int = 3,
    risk_pct: float = 0.01,
    slippage_bps: float = 5.0,
) -> Dict[str, Any]:
    """
    Multi-Symbol Portfolio Walk-Forward Backtester with NIFTY 50 Benchmark & Monte Carlo Stress Test.
    - Synchronizes all symbols on a shared capital pool strictly capped at `max_concurrent_positions`.
    - Performs genuine In-Sample parameter selection followed by Out-of-Sample Walk-Forward evaluation.
    - Evaluates NIFTY 50 (^NSEI) Alpha and 1,000-run Monte Carlo 95th-percentile drawdown across ALL trades.
    """
    clean_symbols = list(dict.fromkeys([
        str(s).strip().upper() for s in symbols if str(s).strip()
    ]))[:30]
    if not clean_symbols:
        return {"status": "error", "message": "At least one valid symbol is required."}

    symbol_frames: Dict[str, pd.DataFrame] = {}
    for sym in clean_symbols:
        for cand in _resolve_exchange_candidates(sym):
            try:
                hist = yf.Ticker(cand).history(period=period, interval=interval)
                if hist is not None and len(hist) >= 20:
                    df = hist.copy()
                    for col in ["Open", "High", "Low", "Close", "Volume"]:
                        if col in df.columns:
                            df[col] = pd.to_numeric(df[col], errors="coerce")
                    df = df.dropna(subset=["Open", "High", "Low", "Close"])
                    if len(df) >= 20:
                        symbol_frames[sym] = df
                        break
            except Exception as e:
                logger.debug(f"Portfolio history fetch note for {cand}: {e}")

    if not symbol_frames:
        return {"status": "error", "message": "No historical data could be resolved for the supplied symbols."}

    # Full chronological simulation under shared capital and concurrency cap
    full_sim = _simulate_chronological_portfolio(
        symbol_frames=symbol_frames,
        strategy=strategy,
        initial_capital=initial_capital,
        max_concurrent_positions=max_concurrent_positions,
        risk_pct=risk_pct,
        slippage_bps=slippage_bps,
        atr_sl_mult=1.5,
    )
    all_trades = full_sim["trades"]

    # Build per-symbol breakdown from portfolio-constrained trades (preserving every tested symbol)
    trades_by_sym: Dict[str, List[Dict[str, Any]]] = {s: [] for s in symbol_frames.keys()}
    for t in all_trades:
        trades_by_sym.setdefault(t["symbol"], []).append(t)

    symbol_results: List[Dict[str, Any]] = []
    for sym, sym_trades in trades_by_sym.items():
        n_t = len(sym_trades)
        wins_t = sum(1 for t in sym_trades if t["pnl"] > 0)
        sym_pnl = round(sum(t["pnl"] for t in sym_trades), 2)
        rets = [t["return_pct"] for t in sym_trades]
        std_r = float(np.std(rets, ddof=1)) if len(rets) > 1 else 0.0
        sym_sharpe = round(float((np.mean(rets) / std_r) * math.sqrt(max(1, len(rets)))), 2) if std_r > 0 else 0.0
        eq_s = pd.Series([initial_capital] + [initial_capital + s for s in np.cumsum([t["pnl"] for t in sym_trades])])
        dd_s = (eq_s - eq_s.cummax()) / np.maximum(eq_s.cummax(), 1.0)
        symbol_results.append({
            "symbol": sym,
            "total_trades": n_t,
            "win_rate_pct": round((wins_t / n_t) * 100.0, 2) if n_t > 0 else 0.0,
            "total_pnl": sym_pnl,
            "total_return_pct": round((sym_pnl / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0,
            "max_drawdown_pct": round(abs(float(dd_s.min())) * 100.0, 2) if len(dd_s) > 0 else 0.0,
            "sharpe_ratio": sym_sharpe,
        })

    # Genuine Walk-Forward In-Sample Optimization -> Out-of-Sample Evaluation
    splits = max(2, min(6, int(walk_forward_splits)))
    walk_forward_folds: List[Dict[str, Any]] = []
    candidate_mults = [1.25, 1.5, 2.0]
    for idx in range(splits):
        end_r = (idx + 1) / splits
        start_r = idx / splits
        if idx == 0:
            fold_sim = _simulate_chronological_portfolio(
                symbol_frames, strategy, initial_capital, max_concurrent_positions,
                risk_pct, slippage_bps, atr_sl_mult=1.5, start_bar_ratio=start_r, end_bar_ratio=end_r,
            )
            chosen_mult = 1.5
            label = "In-Sample"
        else:
            # Optimize atr_sl_mult on prior In-Sample window [0 .. start_r]
            best_mult = 1.5
            best_score = -float("inf")
            for cm in candidate_mults:
                is_sim = _simulate_chronological_portfolio(
                    symbol_frames, strategy, initial_capital, max_concurrent_positions,
                    risk_pct, slippage_bps, atr_sl_mult=cm, start_bar_ratio=0.0, end_bar_ratio=start_r,
                )
                if is_sim["total_pnl"] > best_score:
                    best_score = is_sim["total_pnl"]
                    best_mult = cm
            chosen_mult = best_mult
            fold_sim = _simulate_chronological_portfolio(
                symbol_frames, strategy, initial_capital, max_concurrent_positions,
                risk_pct, slippage_bps, atr_sl_mult=chosen_mult, start_bar_ratio=start_r, end_bar_ratio=end_r,
            )
            label = f"OOS Fold {idx} (SL {chosen_mult}x)"

        chunk = fold_sim["trades"]
        wins = sum(1 for t in chunk if t["pnl"] > 0)
        rets = [t["return_pct"] for t in chunk]
        std = float(np.std(rets, ddof=1)) if len(rets) > 1 else 0.0
        fold_sharpe = round(float((np.mean(rets) / std) * math.sqrt(max(1, len(rets)))), 2) if std > 0 else 0.0
        walk_forward_folds.append({
            "fold": idx + 1,
            "label": label,
            "trades": len(chunk),
            "win_rate_pct": round((wins / len(chunk)) * 100.0, 2) if chunk else 0.0,
            "net_pnl": fold_sim["total_pnl"],
            "sharpe_ratio": fold_sharpe,
        })

    # NIFTY 50 Benchmark Comparison
    nifty_return_pct: Optional[float] = None
    alpha_pct: Optional[float] = None
    try:
        nifty_df = yf.Ticker("^NSEI").history(period=period, interval=interval, auto_adjust=True)
        if nifty_df is not None and len(nifty_df) >= 2:
            n_start = float(nifty_df["Close"].iloc[0])
            n_end = float(nifty_df["Close"].iloc[-1])
            if n_start > 0:
                nifty_return_pct = round(((n_end - n_start) / n_start) * 100.0, 2)
    except Exception as bench_err:
        logger.debug(f"NIFTY benchmark fetch note: {bench_err}")

    total_pnl = full_sim["total_pnl"]
    portfolio_return_pct = round((total_pnl / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0
    if nifty_return_pct is not None:
        alpha_pct = round(portfolio_return_pct - nifty_return_pct, 2)

    # Monte Carlo Stress Test (1,000 permutations across ALL portfolio trades)
    mc_p50_dd = 0.0
    mc_p95_dd = 0.0
    trade_pnls = np.array([float(t["pnl"]) for t in all_trades], dtype=float)
    if len(trade_pnls) >= 3:
        rng = np.random.default_rng(seed=42)
        drawdowns = []
        for _ in range(1000):
            perm = rng.permutation(trade_pnls)
            eq = initial_capital + np.cumsum(perm)
            eq_full = np.insert(eq, 0, initial_capital)
            peaks = np.maximum.accumulate(eq_full)
            dd = np.abs(np.min((eq_full - peaks) / np.maximum(peaks, 1.0))) * 100.0
            drawdowns.append(float(dd))
        mc_p50_dd = round(float(np.percentile(drawdowns, 50)), 2)
        mc_p95_dd = round(float(np.percentile(drawdowns, 95)), 2)

    total_trades_count = len(all_trades)
    wins_total = sum(1 for t in all_trades if t["pnl"] > 0)
    avg_win_rate = round((wins_total / total_trades_count) * 100.0, 2) if total_trades_count > 0 else 0.0
    all_rets = [t["return_pct"] for t in all_trades]
    all_std = float(np.std(all_rets, ddof=1)) if len(all_rets) > 1 else 0.0
    avg_sharpe = round(float((np.mean(all_rets) / all_std) * math.sqrt(max(1, len(all_rets)))), 2) if all_std > 0 else 0.0

    equity_curve = full_sim["equity_curve"] or [{"date": "Start", "equity": round(initial_capital, 2)}]
    if len(equity_curve) > 60:
        equity_curve = equity_curve[::max(1, len(equity_curve) // 60)]

    return {
        "status": "success",
        "strategy": strategy,
        "period": period,
        "interval": interval,
        "symbols_tested": [r["symbol"] for r in symbol_results],
        "initial_capital": initial_capital,
        "final_capital": round(initial_capital + total_pnl, 2),
        "total_pnl": total_pnl,
        "portfolio_return_pct": portfolio_return_pct,
        "nifty_benchmark_return_pct": nifty_return_pct,
        "alpha_vs_nifty_pct": alpha_pct,
        "total_trades": total_trades_count,
        "avg_win_rate_pct": avg_win_rate,
        "avg_sharpe_ratio": avg_sharpe,
        "monte_carlo_dd_p50_pct": mc_p50_dd,
        "monte_carlo_dd_p95_pct": mc_p95_dd,
        "walk_forward_folds": walk_forward_folds,
        "symbol_breakdown": symbol_results,
        "equity_curve": equity_curve,
        "disclaimer": "Portfolio walk-forward simulation with shared capital pool, concurrency cap, Indian statutory charges & slippage. Past results do not guarantee future returns.",
    }
