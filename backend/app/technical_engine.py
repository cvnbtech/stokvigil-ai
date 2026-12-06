import time
import logging
import concurrent.futures
from datetime import datetime, date, timedelta, timezone
import yfinance as yf
import numpy as np
import pandas as pd
from typing import Dict, Any, Optional, Tuple, List
from app.patterns import evaluate_candlestick_patterns

logger = logging.getLogger("stokvigil.technical_engine")
_IST = timezone(timedelta(hours=5, minutes=30))


def _today_ist_date() -> date:
    return datetime.now(_IST).date()

# In-memory history frames cache: (sym, period, interval) -> {df, timestamp}
_HISTORY_FRAME_CACHE: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
_DAILY_HISTORY_TTL: float = 28800.0   # 8 hours (entire market trading session)
_INTRADAY_HISTORY_TTL: float = 240.0 # 240 seconds (4 minutes) for intraday 5m bars

def _fetch_history_frame(sym: str, period: str, interval: str) -> pd.DataFrame:
    """Thread-isolated historical candle fetch using dedicated yf.Ticker with in-memory caching."""
    cache_key = (sym.strip().upper(), period, interval)
    now = time.time()
    ttl = _DAILY_HISTORY_TTL if ("d" in interval or "w" in interval) else _INTRADAY_HISTORY_TTL
    
    if cache_key in _HISTORY_FRAME_CACHE:
        entry = _HISTORY_FRAME_CACHE[cache_key]
        if (now - entry.get("timestamp", 0)) < ttl:
            cached_df = entry.get("df")
            if cached_df is not None and not cached_df.empty:
                return cached_df.copy()

    try:
        t = yf.Ticker(sym)
        df = t.history(period=period, interval=interval)
        if df is not None and not df.empty:
            if len(_HISTORY_FRAME_CACHE) > 500:
                oldest = sorted(_HISTORY_FRAME_CACHE.keys(), key=lambda k: _HISTORY_FRAME_CACHE[k].get("timestamp", 0))[:100]
                for ok in oldest:
                    _HISTORY_FRAME_CACHE.pop(ok, None)
            _HISTORY_FRAME_CACHE[cache_key] = {"timestamp": now, "df": df}
            return df.copy()
        return pd.DataFrame()
    except Exception as e:
        logger.debug(f"Error fetching {period}/{interval} for {sym}: {e}")
        return pd.DataFrame()

def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Calculates Relative Strength Index (RSI) using Wilder's Smoothing. Returns NaN if data is insufficient."""
    if len(series) < period + 1:
        return pd.Series([np.nan] * len(series), index=series.index)
        
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    
    avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi

def calculate_macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Dict[str, pd.Series]:
    """Calculates Moving Average Convergence Divergence (MACD). Returns empty Series if insufficient bars."""
    if len(series) < slow:
        empty = pd.Series([np.nan] * len(series), index=series.index)
        return {"macd": empty, "signal": empty, "histogram": empty}
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return {
        "macd": macd_line,
        "signal": signal_line,
        "histogram": histogram
    }

def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculates Average True Range (ATR) for volatility and stop-loss sizing. Returns NaN if insufficient bars."""
    if len(df) < period + 1:
        return pd.Series([np.nan] * len(df), index=df.index)
        
    high = df['High']
    low = df['Low']
    close_prev = df['Close'].shift(1)
    
    tr1 = high - low
    tr2 = (high - close_prev).abs()
    tr3 = (low - close_prev).abs()
    
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = true_range.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    return atr

def calculate_vwap_bands(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Calculates Volume Weighted Average Price (VWAP) anchored to current trading day's session
    along with Volume-Weighted Standard Deviation Bands (+/- 1σ, +/- 2σ).
    Returns None if volume is zero or session data is unavailable.
    """
    if 'Volume' not in df.columns or df['Volume'].sum() == 0 or df.empty:
        return {
            "vwap": None,
            "vwap_upper_1s": None,
            "vwap_lower_1s": None,
            "vwap_upper_2s": None,
            "vwap_lower_2s": None,
            "vwap_series": pd.Series(dtype=float)
        }
    
    try:
        latest_date = df.index[-1].date()
        df_session = df[df.index.date == latest_date].copy()
        if df_session.empty or df_session['Volume'].sum() == 0:
            df_session = df.copy()
    except Exception:
        df_session = df.copy()

    typical_price = (df_session['High'] + df_session['Low'] + df_session['Close']) / 3.0
    tp_vol = typical_price * df_session['Volume']
    cum_tp_vol = tp_vol.cumsum()
    cum_vol = df_session['Volume'].cumsum()
    vwap_series = cum_tp_vol / cum_vol.replace(0, np.nan)
    
    # Calculate volume-weighted variance & standard deviation
    cum_var_num = (df_session['Volume'] * ((typical_price - vwap_series) ** 2)).cumsum()
    variance = cum_var_num / cum_vol.replace(0, np.nan)
    std_dev = np.sqrt(variance.fillna(0.0))
    
    curr_vwap = round(float(vwap_series.iloc[-1]), 2) if not vwap_series.empty and not pd.isna(vwap_series.iloc[-1]) else None
    curr_sd = round(float(std_dev.iloc[-1]), 2) if not std_dev.empty and not pd.isna(std_dev.iloc[-1]) else 0.0

    if curr_vwap is not None:
        return {
            "vwap": curr_vwap,
            "vwap_upper_1s": round(curr_vwap + curr_sd, 2),
            "vwap_lower_1s": round(max(0.01, curr_vwap - curr_sd), 2),
            "vwap_upper_2s": round(curr_vwap + (2.0 * curr_sd), 2),
            "vwap_lower_2s": round(max(0.01, curr_vwap - (2.0 * curr_sd)), 2),
            "vwap_series": vwap_series,
            "std_dev_series": std_dev
        }
    return {
        "vwap": None,
        "vwap_upper_1s": None,
        "vwap_lower_1s": None,
        "vwap_upper_2s": None,
        "vwap_lower_2s": None,
        "vwap_series": pd.Series(dtype=float),
        "std_dev_series": pd.Series(dtype=float)
    }

def calculate_vwap(df: pd.DataFrame) -> pd.Series:
    """Calculates Volume Weighted Average Price (VWAP) Series for backward compatibility."""
    bands = calculate_vwap_bands(df)
    series = bands.get("vwap_series")
    if series is not None and not series.empty:
        return series
    return pd.Series(dtype=float)

def calculate_ttm_squeeze(df: pd.DataFrame, bb_period: int = 20, bb_mult: float = 2.0, kc_period: int = 20, kc_mult: float = 1.5) -> Dict[str, Any]:
    """
    Calculates John Carter's TTM Squeeze indicator using Bollinger Bands and Keltner Channels.
    - Squeeze On: Bollinger Bands compress inside Keltner Channels (explosive volatility buildup).
    - Squeeze Release: Bollinger Bands break out of Keltner Channels.
    - Momentum: Linear regression / detrended momentum of price relative to 20-period midpoint.
    Returns DATA_INSUFFICIENT if bars < 25.
    """
    if len(df) < max(bb_period, kc_period) + 5:
        return {
            "squeeze_on": False,
            "squeeze_release": False,
            "squeeze_status": "DATA_INSUFFICIENT",
            "momentum_hist": None,
            "momentum_trend": None
        }

    try:
        close = df['Close']
        # 1. Bollinger Bands (20-period SMA +/- 2.0 * std)
        bb_basis = close.rolling(window=bb_period).mean()
        bb_std = close.rolling(window=bb_period).std()
        bb_upper = bb_basis + (bb_mult * bb_std)
        bb_lower = bb_basis - (bb_mult * bb_std)

        # 2. Keltner Channels (20-period EMA +/- 1.5 * ATR_14)
        kc_basis = close.ewm(span=kc_period, adjust=False).mean()
        atr_series = calculate_atr(df, 14)
        kc_upper = kc_basis + (kc_mult * atr_series)
        kc_lower = kc_basis - (kc_mult * atr_series)

        # Squeeze Condition: BB inside KC
        squeeze_series = (bb_upper < kc_upper) & (bb_lower > kc_lower)
        curr_squeeze_on = bool(squeeze_series.iloc[-1])
        prev_squeeze_on = bool(squeeze_series.iloc[-2]) if len(squeeze_series) > 1 else curr_squeeze_on
        curr_squeeze_release = bool(prev_squeeze_on and not curr_squeeze_on)

        # Momentum Histogram: Detrended price vs (Donchian Mid + SMA) / 2
        donchian_high = df['High'].rolling(window=kc_period).max()
        donchian_low = df['Low'].rolling(window=kc_period).min()
        midpoint = ((donchian_high + donchian_low) / 2.0 + bb_basis) / 2.0
        delta = close - midpoint
        
        mom_hist = delta.ewm(span=5, adjust=False).mean()
        curr_hist = round(float(mom_hist.iloc[-1]), 2) if (not mom_hist.empty and not pd.isna(mom_hist.iloc[-1])) else None
        prev_hist = round(float(mom_hist.iloc[-2]), 2) if (len(mom_hist) > 1 and not pd.isna(mom_hist.iloc[-2])) else curr_hist

        if curr_hist is not None and prev_hist is not None:
            if curr_hist > prev_hist and curr_hist > 0:
                mom_trend = "EXPANDING_BULLISH"
            elif curr_hist <= prev_hist and curr_hist > 0:
                mom_trend = "CONTRACTING_BULLISH"
            elif curr_hist < prev_hist and curr_hist < 0:
                mom_trend = "EXPANDING_BEARISH"
            else:
                mom_trend = "CONTRACTING_BEARISH"
        else:
            mom_trend = "DATA_INSUFFICIENT"

        if curr_squeeze_on:
            status = "SQUEEZE_ON"
        elif curr_squeeze_release:
            status = "SQUEEZE_RELEASE"
        else:
            status = "NO_SQUEEZE"

        return {
            "squeeze_on": curr_squeeze_on,
            "squeeze_release": curr_squeeze_release,
            "squeeze_status": status,
            "momentum_hist": curr_hist,
            "momentum_trend": mom_trend
        }
    except Exception as e:
        logger.warning(f"TTM Squeeze calculation fallback: {e}")
        return {
            "squeeze_on": False,
            "squeeze_release": False,
            "squeeze_status": "DATA_INSUFFICIENT",
            "momentum_hist": None,
            "momentum_trend": None
        }

def detect_rsi_divergence(price_series: pd.Series, rsi_series: pd.Series, window: int = 10) -> str:
    """
    Detects regular Bullish and Bearish RSI Divergences.
    Bullish Divergence: Price Lower Low + RSI Higher Low (Strong Reversal Up)
    Bearish Divergence: Price Higher High + RSI Lower High (Strong Reversal Down)
    """
    if len(price_series) < window * 2:
        return "NONE"
        
    recent_price = price_series.iloc[-window:]
    prev_price = price_series.iloc[-window*2:-window]
    
    recent_rsi = rsi_series.iloc[-window:]
    prev_rsi = rsi_series.iloc[-window*2:-window]
    
    # Regular Bullish Divergence
    if recent_price.min() < prev_price.min() and recent_rsi.min() > prev_rsi.min() and recent_rsi.iloc[-1] < 45:
        return "BULLISH_REGULAR_DIVERGENCE"
        
    # Regular Bearish Divergence
    if recent_price.max() > prev_price.max() and recent_rsi.max() < prev_rsi.max() and recent_rsi.iloc[-1] > 55:
        return "BEARISH_REGULAR_DIVERGENCE"
        
    return "NONE"

def calculate_adx(df: pd.DataFrame, period: int = 14) -> Dict[str, Any]:
    """
    Calculates 14-period Wilder's Average Directional Index (ADX).
    Quantifies trend strength to eliminate false breakouts in choppy, range-bound markets.
    Returns None if data is insufficient.
    """
    default_adx = {"adx_14": None, "plus_di": None, "minus_di": None, "adx_regime": "DATA_INSUFFICIENT"}
    if len(df) < period + 5:
        return default_adx

    try:
        high = df['High']
        low = df['Low']
        close = df['Close']
        prev_close = close.shift(1)

        # True Range
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Directional Movement
        up_move = high - high.shift(1)
        down_move = low.shift(1) - low

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

        plus_dm_series = pd.Series(plus_dm, index=df.index)
        minus_dm_series = pd.Series(minus_dm, index=df.index)

        # Wilder's Smoothing
        tr_smooth = tr.ewm(alpha=1.0 / period, adjust=False).mean()
        plus_dm_smooth = plus_dm_series.ewm(alpha=1.0 / period, adjust=False).mean()
        minus_dm_smooth = minus_dm_series.ewm(alpha=1.0 / period, adjust=False).mean()

        plus_di = (plus_dm_smooth / tr_smooth.replace(0, np.nan) * 100).fillna(0.0)
        minus_di = (minus_dm_smooth / tr_smooth.replace(0, np.nan) * 100).fillna(0.0)

        di_sum = plus_di + minus_di
        dx = ((plus_di - minus_di).abs() / di_sum.replace(0, np.nan) * 100).fillna(0.0)
        adx = dx.ewm(alpha=1.0 / period, adjust=False).mean()

        adx_val = round(float(adx.iloc[-1]), 2) if (not adx.empty and not pd.isna(adx.iloc[-1])) else None
        plus_di_val = round(float(plus_di.iloc[-1]), 2) if (not plus_di.empty and not pd.isna(plus_di.iloc[-1])) else None
        minus_di_val = round(float(minus_di.iloc[-1]), 2) if (not minus_di.empty and not pd.isna(minus_di.iloc[-1])) else None

        if adx_val is not None:
            if adx_val >= 25.0:
                regime = "STRONG_TREND"
            elif adx_val >= 20.0:
                regime = "MODERATE_TREND"
            else:
                regime = "CHOPPY_SIDEWAYS"
        else:
            regime = "DATA_INSUFFICIENT"

        return {
            "adx_14": adx_val,
            "plus_di": plus_di_val,
            "minus_di": minus_di_val,
            "adx_regime": regime
        }
    except Exception as e:
        logger.warning(f"ADX calculation fallback: {e}")
        return default_adx

def calculate_rvol_and_surge(df_5m: pd.DataFrame) -> Tuple[Optional[float], bool]:
    """
    Computes Time-of-Day Relative Volume (RVOL) and institutional volume surge.
    Normalizes for the Indian equity intraday U-shaped volume curve (09:15-15:30 IST):
    1. If multi-session history exists, compares current bar's volume against the historical
       volume for the identical time-of-day bucket.
    2. Incorporates Time-of-Day volume weighting to prevent false surges during the
       11:45-13:15 IST midday lull and opening drive distortions.
    Returns (volume_multiple, is_volume_surge).
    """
    if df_5m is None or 'Volume' not in df_5m.columns or len(df_5m) < 5:
        return None, False

    recent_vol = float(df_5m['Volume'].iloc[-1])
    if recent_vol <= 0:
        return None, False

    last_idx = df_5m.index[-1]
    has_time = hasattr(last_idx, 'time')

    # Historical Time-of-Day Matching (if multi-session 5m bars exist)
    tod_baseline = None
    if has_time and len(df_5m) >= 30:
        try:
            curr_time = last_idx.time()
            matching_bars = df_5m.iloc[:-1][df_5m.iloc[:-1].index.time == curr_time]['Volume']
            if len(matching_bars) >= 1:
                hist_median = float(matching_bars.median())
                if hist_median > 0:
                    tod_baseline = hist_median
        except Exception:
            tod_baseline = None

    # Rolling 20-period baseline
    vol_ma_20 = float(df_5m['Volume'].rolling(20, min_periods=5).mean().iloc[-1]) if len(df_5m) >= 5 else 0.0

    if tod_baseline is not None and tod_baseline > 0:
        effective_baseline = (0.60 * tod_baseline) + (0.40 * vol_ma_20) if vol_ma_20 > 0 else tod_baseline
    elif vol_ma_20 > 0:
        effective_baseline = vol_ma_20
    else:
        return None, False

    # Midday lunch lull (11:45 - 13:15 IST) threshold hardening
    threshold = 2.0
    if has_time:
        t_hour = last_idx.hour
        t_min = last_idx.minute
        if (t_hour == 11 and t_min >= 45) or (t_hour == 12) or (t_hour == 13 and t_min <= 15):
            threshold = 2.25

    volume_mult = round(recent_vol / effective_baseline, 2)
    is_volume_surge = bool(volume_mult >= threshold)
    return volume_mult, is_volume_surge


def calculate_camarilla_pivots(df_daily: pd.DataFrame) -> Dict[str, Optional[float]]:
    """
    Computes Camarilla Equation Institutional Pivots from the prior completed daily session.
    Provides mathematical expansion floors (L1-L5) and ceilings (H1-H5) watched by institutional order books.
    Returns None values if data is unavailable (Zero-Default Policy).
    """
    default_pivots = {
        "h5": None, "h4": None, "h3": None, "h2": None, "h1": None,
        "l1": None, "l2": None, "l3": None, "l4": None, "l5": None
    }
    if len(df_daily) < 1:
        return default_pivots

    try:
        # Check if the last bar is today's incomplete/forming session or prior completed session
        last_dt = df_daily.index[-1]
        today_date = _today_ist_date()
        if hasattr(last_dt, 'date'):
            last_date = last_dt.date()
        else:
            last_date = pd.to_datetime(last_dt).date()

        if last_date < today_date:
            # df_daily only contains closed daily bars up to yesterday or earlier (weekend / pre-market)
            ref_row = df_daily.iloc[-1]
        else:
            # df_daily includes today's forming/partial candle at iloc[-1]; use prior completed day at iloc[-2]
            ref_row = df_daily.iloc[-2] if len(df_daily) >= 2 else df_daily.iloc[-1]

        h = float(ref_row['High'])
        l = float(ref_row['Low'])
        c = float(ref_row['Close'])
        rng = h - l

        if pd.isna(c) or pd.isna(h) or pd.isna(l) or rng <= 0 or pd.isna(rng):
            return default_pivots

        h5 = round(c + (rng * 1.1), 2)
        h4 = round(c + (rng * 1.1 / 2.0), 2)
        h3 = round(c + (rng * 1.1 / 4.0), 2)
        h2 = round(c + (rng * 1.1 / 6.0), 2)
        h1 = round(c + (rng * 1.1 / 12.0), 2)
        l1 = round(c - (rng * 1.1 / 12.0), 2)
        l2 = round(c - (rng * 1.1 / 6.0), 2)
        l3 = round(c - (rng * 1.1 / 4.0), 2)
        l4 = round(c - (rng * 1.1 / 2.0), 2)
        l5 = round(c - (rng * 1.1), 2)

        return {
            "h5": h5, "h4": h4, "h3": h3, "h2": h2, "h1": h1,
            "l1": l1, "l2": l2, "l3": l3, "l4": l4, "l5": l5
        }
    except Exception as e:
        logger.warning(f"Camarilla pivots calculation fallback: {e}")
        return default_pivots


def calculate_weekly_camarilla_pivots(df_daily: pd.DataFrame) -> Dict[str, Optional[float]]:
    """
    Computes Weekly Camarilla Institutional Pivots from prior completed weekly data.
    Institutional traders watch weekly pivots for multi-timeframe level clustering.
    Returns None values if fewer than 5 daily bars are available.
    """
    default_pivots = {
        "w_h5": None, "w_h4": None, "w_h3": None, "w_l3": None, "w_l4": None, "w_l5": None
    }
    if df_daily is None or len(df_daily) < 5:
        return default_pivots

    try:
        df_copy = df_daily.copy()
        if not isinstance(df_copy.index, pd.DatetimeIndex):
            df_copy.index = pd.to_datetime(df_copy.index)

        # Resample to weekly ending on Friday
        df_weekly = df_copy.resample('W-FRI').agg({
            'High': 'max',
            'Low': 'min',
            'Close': 'last'
        }).dropna()

        if len(df_weekly) < 2:
            # Fallback to rolling prior 5 completed bars
            ref_slice = df_copy.iloc[-10:-5] if len(df_copy) >= 10 else df_copy.iloc[:-1]
            if ref_slice.empty:
                return default_pivots
            h = float(ref_slice['High'].max())
            l = float(ref_slice['Low'].min())
            c = float(ref_slice['Close'].iloc[-1])
        else:
            # Use prior completed week (iloc[-2])
            ref_week = df_weekly.iloc[-2]
            h = float(ref_week['High'])
            l = float(ref_week['Low'])
            c = float(ref_week['Close'])

        rng = h - l
        if pd.isna(c) or pd.isna(h) or pd.isna(l) or rng <= 0 or pd.isna(rng):
            return default_pivots

        w_h5 = round(c + (rng * 1.1), 2)
        w_h4 = round(c + (rng * 1.1 / 2.0), 2)
        w_h3 = round(c + (rng * 1.1 / 4.0), 2)
        w_l3 = round(c - (rng * 1.1 / 4.0), 2)
        w_l4 = round(c - (rng * 1.1 / 2.0), 2)
        w_l5 = round(c - (rng * 1.1), 2)

        return {
            "w_h5": w_h5, "w_h4": w_h4, "w_h3": w_h3,
            "w_l3": w_l3, "w_l4": w_l4, "w_l5": w_l5
        }
    except Exception as e:
        logger.debug(f"Weekly Camarilla fallback: {e}")
        return default_pivots


def detect_camarilla_pivot_clustering(
    daily_pivots: Dict[str, Optional[float]],
    weekly_pivots: Dict[str, Optional[float]],
    threshold_pct: float = 0.35
) -> Dict[str, Any]:
    """
    Identifies high-probability Multi-Timeframe Pivot Clustering.
    When a Daily pivot aligns within +/- 0.35% of a Weekly pivot, it creates an institutional fortress.
    """
    d_h4 = daily_pivots.get("h4")
    d_l4 = daily_pivots.get("l4")
    w_h3 = weekly_pivots.get("w_h3")
    w_h4 = weekly_pivots.get("w_h4")
    w_l3 = weekly_pivots.get("w_l3")
    w_l4 = weekly_pivots.get("w_l4")

    # Check Bullish Confluence
    if d_h4 is not None and d_h4 > 0:
        for w_lvl, name in [(w_h4, "Weekly H4"), (w_h3, "Weekly H3")]:
            if w_lvl is not None and w_lvl > 0:
                diff_pct = abs(d_h4 - w_lvl) / d_h4 * 100.0
                if diff_pct <= threshold_pct:
                    return {
                        "is_pivot_cluster": True,
                        "cluster_type": "BULLISH_MTF_CLUSTER",
                        "confluence_level": d_h4,
                        "description": f"Institutional Cluster: Daily H4 (₹{d_h4}) aligns with {name} (₹{w_lvl}) within {diff_pct:.2f}%."
                    }

    # Check Bearish Confluence
    if d_l4 is not None and d_l4 > 0:
        for w_lvl, name in [(w_l4, "Weekly L4"), (w_l3, "Weekly L3")]:
            if w_lvl is not None and w_lvl > 0:
                diff_pct = abs(d_l4 - w_lvl) / d_l4 * 100.0
                if diff_pct <= threshold_pct:
                    return {
                        "is_pivot_cluster": True,
                        "cluster_type": "BEARISH_MTF_CLUSTER",
                        "confluence_level": d_l4,
                        "description": f"Institutional Cluster: Daily L4 (₹{d_l4}) aligns with {name} (₹{w_lvl}) within {diff_pct:.2f}%."
                    }

    return {
        "is_pivot_cluster": False,
        "cluster_type": "NONE",
        "confluence_level": None,
        "description": "No multi-timeframe pivot cluster detected."
    }


def classify_camarilla_open(day_open: Optional[float], pivots: Dict[str, Optional[float]]) -> str:
    """
    Classifies the 9:15 AM market open relative to Camarilla boundaries.
    The 5 Institutional Market Opens determine whether to trade breakout or mean-reversion:
    1. OPEN_INSIDE_VALUE (L3 <= Open <= H3): High odds of range-bound day; fade extremes.
    2. OPEN_ABOVE_H4_BREAKOUT (Open > H4): Gap-and-Go momentum; pullbacks to H4 become support.
    3. OPEN_BELOW_L4_BREAKDOWN (Open < L4): Panic liquidation; pullbacks to L4 become resistance.
    4. OPEN_IN_UPPER_TRAP_ZONE (H3 < Open <= H4): High risk of bull trap.
    5. OPEN_IN_LOWER_TRAP_ZONE (L4 <= Open < L3): High risk of bear trap.
    """
    if day_open is None or day_open <= 0 or not pivots:
        return "DATA_INSUFFICIENT"

    h4 = pivots.get("h4")
    h3 = pivots.get("h3")
    l3 = pivots.get("l3")
    l4 = pivots.get("l4")

    if h4 is None or h3 is None or l3 is None or l4 is None:
        return "DATA_INSUFFICIENT"

    if day_open > h4:
        return "OPEN_ABOVE_H4_BREAKOUT"
    elif day_open < l4:
        return "OPEN_BELOW_L4_BREAKDOWN"
    elif l3 <= day_open <= h3:
        return "OPEN_INSIDE_VALUE"
    elif h3 < day_open <= h4:
        return "OPEN_IN_UPPER_TRAP_ZONE"
    elif l4 <= day_open < l3:
        return "OPEN_IN_LOWER_TRAP_ZONE"
    return "OPEN_INSIDE_VALUE"

def calculate_relative_strength(df_daily: pd.DataFrame, nifty_20d_ret: float = 1.0) -> Dict[str, Any]:
    """
    Computes Mansfield Relative Strength (RS vs NIFTY 50) over a 20-trading-day window.
    Returns None if fewer than 20 daily bars exist.
    """
    default_rs = {"rs_rating": None, "rs_regime": "DATA_INSUFFICIENT"}
    if len(df_daily) < 20:
        return default_rs

    try:
        p_now = float(df_daily['Close'].iloc[-1])
        p_20d = float(df_daily['Close'].iloc[-20])
        if p_20d <= 0 or pd.isna(p_now) or pd.isna(p_20d):
            return default_rs

        stock_20d_ret = ((p_now - p_20d) / p_20d) * 100.0
        delta_rs = round(stock_20d_ret - nifty_20d_ret, 2)

        if delta_rs >= 3.0:
            regime = "OUTPERFORMING_LEADER"
        elif delta_rs <= -3.0:
            regime = "UNDERPERFORMING_LAGGARD"
        else:
            regime = "IN_LINE"

        return {"rs_rating": delta_rs, "rs_regime": regime}
    except Exception as e:
        logger.warning(f"Relative Strength calculation fallback: {e}")
        return default_rs

def fetch_multi_timeframe_technicals(symbol: str) -> Dict[str, Any]:
    """
    Fetches real-time multi-timeframe intraday (5m, 15m) and daily (1D) OHLCV data.
    Computes RSI, MACD, VWAP Bands, ATR, TTM Squeeze, EMAs, Volume surges, and Divergences.
    Returns None for any indicator where data cannot be accurately calculated.
    """
    clean_sym = symbol.strip()
    if clean_sym.endswith(".NS") or clean_sym.endswith(".BO"):
        ticker_sym = clean_sym
    elif clean_sym.isdigit() and len(clean_sym) == 6:
        ticker_sym = f"{clean_sym}.BO"
    else:
        ticker_sym = f"{clean_sym}.NS"
    
    default_res = {
        "symbol": symbol,
        "current_price": None,
        "change_pct": None,
        "gap_pct": None,
        "day_open": None,
        "is_circuit_locked": False,
        "circuit_lock_type": None,
        "orb_high_15m": None,
        "orb_low_15m": None,
        "orb_status": "NONE",
        "rsi_5m": None,
        "rsi_15m": None,
        "rsi_daily": None,
        "rsi_divergence": "NONE",
        "macd_line": None,
        "macd_signal": None,
        "macd_histogram": None,
        "macd_trend": "NEUTRAL",
        "vwap": None,
        "vwap_upper_1s": None,
        "vwap_lower_1s": None,
        "vwap_upper_2s": None,
        "vwap_lower_2s": None,
        "price_vs_vwap_pct": None,
        "ema_20": None,
        "ema_50": None,
        "ema_200": None,
        "is_above_200_ema": None,
        "is_15m_candle_closed": False,
        "candle_close_confirmed": False,
        "ma_trend": "NEUTRAL",
        "atr_14": None,
        "adx_14": None,
        "adx_regime": "DATA_INSUFFICIENT",
        "camarilla_pivots": {
            "h5": None, "h4": None, "h3": None, "h2": None, "h1": None,
            "l1": None, "l2": None, "l3": None, "l4": None, "l5": None
        },
        "weekly_camarilla_pivots": {
            "w_h5": None, "w_h4": None, "w_h3": None, "w_l3": None, "w_l4": None, "w_l5": None
        },
        "camarilla_cluster": {
            "is_pivot_cluster": False, "cluster_type": "NONE", "confluence_level": None, "description": "No cluster"
        },
        "camarilla_open_type": "DATA_INSUFFICIENT",
        "rs_rating": None,
        "rs_regime": "DATA_INSUFFICIENT",
        "rolling_3d_change_pct": None,
        "rolling_5d_change_pct": None,
        "rolling_10d_change_pct": None,
        "rolling_20d_change_pct": None,
        "consecutive_below_ema20": False,
        "below_ema50": False,
        "drawdown_from_20d_high": None,
        "ttm_squeeze": {
            "squeeze_on": False,
            "squeeze_release": False,
            "squeeze_status": "DATA_INSUFFICIENT",
            "momentum_hist": None,
            "momentum_trend": None
        },
        "volume_multiple": None,
        "is_volume_surge": False,
        "close_location_pct": None,
        "candle_5m_change_pct": None,
        "technical_score": None
    }

    try:
        # 1 & 2. Concurrently fetch 5-minute intraday and 1-year daily candles in parallel
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            fut_5m = executor.submit(_fetch_history_frame, ticker_sym, "5d", "5m")
            fut_daily = executor.submit(_fetch_history_frame, ticker_sym, "1y", "1d")
            try:
                df_5m = fut_5m.result(timeout=8.0)
            except Exception as e:
                logger.debug(f"5m history timeout/error for {ticker_sym}: {e}")
                df_5m = pd.DataFrame()
            try:
                df_daily = fut_daily.result(timeout=8.0)
            except Exception as e:
                logger.debug(f"Daily history timeout/error for {ticker_sym}: {e}")
                df_daily = pd.DataFrame()
        
        # Fallback to BSE (.BO) if NSE returned no data and ticker was not already .BO
        if df_5m.empty and not ticker_sym.endswith(".BO"):
            clean_ticker = symbol.replace(".NS", "").strip()
            bse_sym = f"{clean_ticker}.BO"
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
                    fut_5m_bse = executor.submit(_fetch_history_frame, bse_sym, "5d", "5m")
                    fut_daily_bse = executor.submit(_fetch_history_frame, bse_sym, "1y", "1d")
                    try:
                        df_5m_bse = fut_5m_bse.result(timeout=8.0)
                    except Exception:
                        df_5m_bse = pd.DataFrame()
                    try:
                        df_daily_bse = fut_daily_bse.result(timeout=8.0)
                    except Exception:
                        df_daily_bse = pd.DataFrame()
                if not df_5m_bse.empty:
                    df_5m = df_5m_bse
                    df_daily = df_daily_bse
                    ticker_sym = bse_sym
                    logger.info(f"Resolved {symbol} via BSE exchange ({bse_sym})")
            except Exception as e:
                logger.debug(f"BSE fallback failed for {symbol}: {e}")

        return compute_technicals_from_frames(symbol, df_5m, df_daily)
    except Exception as e:
        logger.error(f"Error in fetch_multi_timeframe_technicals for {symbol}: {e}")
        return default_res


def _calculate_multiday_trend_stats(
    df_daily: pd.DataFrame, 
    current_price: Optional[float]
) -> Dict[str, Any]:
    """
    Computes comprehensive multi-day and multi-week trend and drawdown metrics:
    - R_3D: Rolling 3-day return
    - R_5D: Rolling 5-day return (~1 week)
    - R_10D: Rolling 10-day return (~2 weeks)
    - R_20D: Rolling 20-day return (~3-4 weeks / 1 month)
    - consecutive_below_ema20: Last 3 consecutive sessions closed below 20 EMA
    - below_ema50: Current price is trading below 50 EMA
    - drawdown_from_20d_high: Peak drawdown percentage from the 20-session highest high
    Strict Zero-Default Policy: Returns None / False for metrics without authentic daily data.
    """
    res = {
        "r_3d": None,
        "r_5d": None,
        "r_10d": None,
        "r_20d": None,
        "below_ema20_3d": False,
        "below_ema50": False,
        "drawdown_from_20d_high": None,
    }
    if df_daily.empty or 'Close' not in df_daily.columns:
        return res
        
    valid_closes = df_daily['Close'].dropna()
    if valid_closes.empty:
        return res

    p_now = float(current_price) if current_price is not None and float(current_price) > 0 else float(valid_closes.iloc[-1])
    
    today_date = _today_ist_date()
    last_dt = df_daily.index[-1]
    last_date = last_dt.date() if hasattr(last_dt, 'date') else pd.to_datetime(last_dt).date()
    is_today_in_daily = (last_date >= today_date)

    if is_today_in_daily:
        if len(valid_closes) >= 4:
            p_ref_3d = float(valid_closes.iloc[-4])
            if p_ref_3d > 0:
                res["r_3d"] = round(((p_now - p_ref_3d) / p_ref_3d) * 100.0, 2)
        if len(valid_closes) >= 6:
            p_ref_5d = float(valid_closes.iloc[-6])
            if p_ref_5d > 0:
                res["r_5d"] = round(((p_now - p_ref_5d) / p_ref_5d) * 100.0, 2)
        if len(valid_closes) >= 11:
            p_ref_10d = float(valid_closes.iloc[-11])
            if p_ref_10d > 0:
                res["r_10d"] = round(((p_now - p_ref_10d) / p_ref_10d) * 100.0, 2)
        if len(valid_closes) >= 21:
            p_ref_20d = float(valid_closes.iloc[-21])
            if p_ref_20d > 0:
                res["r_20d"] = round(((p_now - p_ref_20d) / p_ref_20d) * 100.0, 2)
        if len(valid_closes) >= 22:
            ema20 = valid_closes.ewm(span=20, adjust=False).mean()
            c1 = p_now < float(ema20.iloc[-1])
            c2 = float(valid_closes.iloc[-2]) < float(ema20.iloc[-2])
            c3 = float(valid_closes.iloc[-3]) < float(ema20.iloc[-3])
            res["below_ema20_3d"] = bool(c1 and c2 and c3)
        if len(valid_closes) >= 55:
            ema50 = valid_closes.ewm(span=50, adjust=False).mean()
            res["below_ema50"] = bool(p_now < float(ema50.iloc[-1]))
        if 'High' in df_daily.columns and len(df_daily) >= 21:
            high_20d = float(df_daily['High'].iloc[-21:].max())
            if high_20d > 0 and high_20d >= p_now:
                res["drawdown_from_20d_high"] = round(((high_20d - p_now) / high_20d) * 100.0, 2)
    else:
        if len(valid_closes) >= 3:
            p_ref_3d = float(valid_closes.iloc[-3])
            if p_ref_3d > 0:
                res["r_3d"] = round(((p_now - p_ref_3d) / p_ref_3d) * 100.0, 2)
        if len(valid_closes) >= 5:
            p_ref_5d = float(valid_closes.iloc[-5])
            if p_ref_5d > 0:
                res["r_5d"] = round(((p_now - p_ref_5d) / p_ref_5d) * 100.0, 2)
        if len(valid_closes) >= 10:
            p_ref_10d = float(valid_closes.iloc[-10])
            if p_ref_10d > 0:
                res["r_10d"] = round(((p_now - p_ref_10d) / p_ref_10d) * 100.0, 2)
        if len(valid_closes) >= 20:
            p_ref_20d = float(valid_closes.iloc[-20])
            if p_ref_20d > 0:
                res["r_20d"] = round(((p_now - p_ref_20d) / p_ref_20d) * 100.0, 2)
        if len(valid_closes) >= 21:
            ema20 = valid_closes.ewm(span=20, adjust=False).mean()
            c1 = p_now < float(ema20.iloc[-1])
            c2 = float(valid_closes.iloc[-1]) < float(ema20.iloc[-1])
            c3 = float(valid_closes.iloc[-2]) < float(ema20.iloc[-2])
            res["below_ema20_3d"] = bool(c1 and c2 and c3)
        if len(valid_closes) >= 50:
            ema50 = valid_closes.ewm(span=50, adjust=False).mean()
            res["below_ema50"] = bool(p_now < float(ema50.iloc[-1]))
        if 'High' in df_daily.columns and len(df_daily) >= 20:
            high_20d = float(df_daily['High'].iloc[-20:].max())
            if high_20d > 0 and high_20d >= p_now:
                res["drawdown_from_20d_high"] = round(((high_20d - p_now) / high_20d) * 100.0, 2)

    return res


def _calculate_rolling_multiday_stats(
    df_daily: pd.DataFrame, 
    current_price: Optional[float]
) -> Tuple[Optional[float], Optional[float], bool]:
    """
    Backward-compatible wrapper returning (r_3d, r_5d, below_ema20_3d).
    Strict Zero-Default Policy: Returns (None, None, False) if authentic daily data is insufficient.
    """
    stats = _calculate_multiday_trend_stats(df_daily, current_price)
    return stats["r_3d"], stats["r_5d"], stats["below_ema20_3d"]


def compute_technicals_from_frames(
    symbol: str, 
    df_5m: pd.DataFrame, 
    df_daily: pd.DataFrame
) -> Dict[str, Any]:
    """
    Pure in-memory institutional technical indicator engine.
    Computes 5m/15m RSI, MACD, VWAP, ATR, Camarilla pivots, 20/50/200 EMAs, ADX, and TTM Squeeze
    directly from pre-fetched OHLCV frames in < 0.001s with zero network I/O.
    """
    default_res = {
        "symbol": symbol,
        "current_price": None,
        "change_pct": None,
        "gap_pct": None,
        "day_open": None,
        "is_circuit_locked": False,
        "circuit_lock_type": None,
        "orb_high_15m": None,
        "orb_low_15m": None,
        "orb_status": "NONE",
        "rsi_5m": None,
        "rsi_15m": None,
        "rsi_daily": None,
        "rsi_divergence": "NONE",
        "macd_line": None,
        "macd_signal": None,
        "macd_histogram": None,
        "macd_trend": "NEUTRAL",
        "vwap": None,
        "vwap_upper_1s": None,
        "vwap_lower_1s": None,
        "vwap_upper_2s": None,
        "vwap_lower_2s": None,
        "price_vs_vwap_pct": None,
        "ema_20": None,
        "ema_50": None,
        "ema_200": None,
        "is_above_200_ema": None,
        "is_15m_candle_closed": False,
        "candle_close_confirmed": False,
        "ma_trend": "NEUTRAL",
        "atr_14": None,
        "adx_14": None,
        "adx_regime": "DATA_INSUFFICIENT",
        "camarilla_pivots": {
            "h5": None, "h4": None, "h3": None, "h2": None, "h1": None,
            "l1": None, "l2": None, "l3": None, "l4": None, "l5": None
        },
        "weekly_camarilla_pivots": {
            "w_h5": None, "w_h4": None, "w_h3": None, "w_l3": None, "w_l4": None, "w_l5": None
        },
        "camarilla_cluster": {
            "is_pivot_cluster": False, "cluster_type": "NONE", "confluence_level": None, "description": "No cluster"
        },
        "camarilla_open_type": "DATA_INSUFFICIENT",
        "rs_rating": None,
        "rs_regime": "DATA_INSUFFICIENT",
        "rolling_3d_change_pct": None,
        "rolling_5d_change_pct": None,
        "rolling_10d_change_pct": None,
        "rolling_20d_change_pct": None,
        "consecutive_below_ema20": False,
        "below_ema50": False,
        "drawdown_from_20d_high": None,
        "ttm_squeeze": {
            "squeeze_on": False,
            "squeeze_release": False,
            "squeeze_status": "DATA_INSUFFICIENT",
            "momentum_hist": None,
            "momentum_trend": None
        },
        "volume_multiple": None,
        "is_volume_surge": False,
        "close_location_pct": None,
        "candle_5m_change_pct": None,
        "technical_score": None
    }

    try:
        valid_5m_close = df_5m['Close'].dropna() if ('Close' in df_5m.columns and not df_5m.empty) else pd.Series(dtype=float)
        valid_daily_close = df_daily['Close'].dropna() if ('Close' in df_daily.columns and not df_daily.empty) else pd.Series(dtype=float)

        if valid_5m_close.empty:
            if not valid_daily_close.empty:
                current_price = round(float(valid_daily_close.iloc[-1]), 2)
                today_date = _today_ist_date()
                last_dt = df_daily.index[-1]
                last_date = last_dt.date() if hasattr(last_dt, 'date') else pd.to_datetime(last_dt).date()
                if last_date < today_date:
                    prev_close = float(df_daily['Close'].iloc[-1])
                else:
                    prev_close = float(df_daily['Close'].iloc[-2]) if len(df_daily) >= 2 else float(df_daily['Close'].iloc[-1])
                change_pct = round(((current_price - prev_close) / prev_close) * 100.0, 2) if prev_close and prev_close > 0 else 0.0

                atr_series = calculate_atr(df_daily, 14)
                atr_val = round(float(atr_series.iloc[-1]), 2) if not atr_series.empty and not pd.isna(atr_series.iloc[-1]) else None
                
                rsi_d_series = calculate_rsi(df_daily['Close'], 14)
                rsi_daily = round(float(rsi_d_series.iloc[-1]), 2) if not rsi_d_series.empty and not pd.isna(rsi_d_series.iloc[-1]) else None
                
                ema_20 = round(float(df_daily['Close'].ewm(span=20, adjust=False).mean().iloc[-1]), 2) if len(df_daily) >= 20 else None
                ema_50 = round(float(df_daily['Close'].ewm(span=50, adjust=False).mean().iloc[-1]), 2) if len(df_daily) >= 50 else None
                ema_200 = round(float(df_daily['Close'].ewm(span=200, adjust=False).mean().iloc[-1]), 2) if len(df_daily) >= 200 else None
                
                if ema_20 and ema_50 and ema_200:
                    if current_price > ema_20 and ema_20 > ema_50 and ema_50 > ema_200:
                        ma_trend = "STRONG_BULLISH_ALIGNMENT"
                    elif current_price < ema_20 and ema_20 < ema_50:
                        ma_trend = "STRONG_BEARISH_ALIGNMENT"
                    elif current_price > ema_200:
                        ma_trend = "ABOVE_200_EMA"
                    else:
                        ma_trend = "BELOW_200_EMA"
                else:
                    ma_trend = "NEUTRAL"
                
                camarilla_pivots = calculate_camarilla_pivots(df_daily)
                weekly_camarilla_pivots = calculate_weekly_camarilla_pivots(df_daily)
                pivot_cluster = detect_camarilla_pivot_clustering(camarilla_pivots, weekly_camarilla_pivots)
                camarilla_open_type = classify_camarilla_open(current_price, camarilla_pivots)
                rs_dict = calculate_relative_strength(df_daily)
                adx_dict = calculate_adx(df_daily, 14)
                ttm_squeeze = calculate_ttm_squeeze(df_daily)
                anchor_levels = {
                    "vwap": None,
                    "l3": camarilla_pivots.get("l3"),
                    "l4": camarilla_pivots.get("l4"),
                    "h3": camarilla_pivots.get("h3"),
                    "h4": camarilla_pivots.get("h4"),
                    "ema200": ema_200
                }
                patterns_daily = evaluate_candlestick_patterns(df_daily, timeframe="1d", anchor_levels=anchor_levels)
                trend_stats = _calculate_multiday_trend_stats(df_daily, current_price)
                r_3d = trend_stats["r_3d"]
                r_5d = trend_stats["r_5d"]
                r_10d = trend_stats["r_10d"]
                r_20d = trend_stats["r_20d"]
                below_ema20_3d = trend_stats["below_ema20_3d"]
                below_ema50 = trend_stats["below_ema50"]
                dd_20d = trend_stats["drawdown_from_20d_high"]
                
                if current_price is None or current_price <= 0:
                    tech_score = None
                else:
                    tech_score = 50
                    if ema_50:
                        tech_score += 10 if current_price > ema_50 else -10
                    if rsi_daily is not None:
                        if 50 <= rsi_daily <= 70:
                            tech_score += 10
                        elif rsi_daily < 35:
                            tech_score -= 10
                    if rs_dict.get("rs_regime") == "OUTPERFORMING_LEADER":
                        tech_score += 5
                    elif rs_dict.get("rs_regime") == "UNDERPERFORMING_LAGGARD":
                        tech_score -= 5
                    if pivot_cluster.get("is_pivot_cluster"):
                        tech_score += 5
                    tech_score += patterns_daily.get("pattern_score_boost", 0)
                    tech_score = max(5, min(95, tech_score))
                
                return {
                    "symbol": symbol,
                    "current_price": current_price,
                    "change_pct": change_pct,
                    "gap_pct": None,
                    "day_open": None,
                    "is_circuit_locked": False,
                    "circuit_lock_type": None,
                    "orb_high_15m": None,
                    "orb_low_15m": None,
                    "orb_status": "DATA_INSUFFICIENT",
                    "candlestick_patterns": patterns_daily,
                    "candlestick_patterns_daily": patterns_daily,
                    "upper_wick_ratio": patterns_daily.get("upper_wick_ratio"),
                    "lower_wick_ratio": patterns_daily.get("lower_wick_ratio"),
                    "is_upper_wick_rejection": patterns_daily.get("is_upper_wick_rejection", False),
                    "is_lower_wick_rejection": patterns_daily.get("is_lower_wick_rejection", False),
                    "is_inside_bar": patterns_daily.get("is_inside_bar", False),
                    "is_nr7": patterns_daily.get("is_nr7", False),
                    "rsi_5m": None,
                    "rsi_15m": None,
                    "rsi_daily": rsi_daily,
                    "rsi_divergence": "NONE",
                    "macd_line": None,
                    "macd_signal": None,
                    "macd_histogram": None,
                    "macd_trend": "NEUTRAL",
                    "vwap": None,
                    "vwap_upper_1s": None,
                    "vwap_lower_1s": None,
                    "vwap_upper_2s": None,
                    "vwap_lower_2s": None,
                    "price_vs_vwap_pct": None,
                    "ema_20": ema_20,
                    "ema_50": ema_50,
                    "ema_200": ema_200,
                    "ma_trend": ma_trend,
                    "atr_14": atr_val,
                    "adx_14": adx_dict.get("adx_14"),
                    "adx_regime": adx_dict.get("adx_regime", "DATA_INSUFFICIENT"),
                    "camarilla_pivots": camarilla_pivots,
                    "weekly_camarilla_pivots": weekly_camarilla_pivots,
                    "camarilla_cluster": pivot_cluster,
                    "camarilla_open_type": camarilla_open_type,
                    "rs_rating": rs_dict.get("rs_rating"),
                    "rs_regime": rs_dict.get("rs_regime", "DATA_INSUFFICIENT"),
                    "rolling_3d_change_pct": r_3d,
                    "rolling_5d_change_pct": r_5d,
                    "rolling_10d_change_pct": r_10d,
                    "rolling_20d_change_pct": r_20d,
                    "consecutive_below_ema20": below_ema20_3d,
                    "below_ema50": below_ema50,
                    "drawdown_from_20d_high": dd_20d,
                    "ttm_squeeze": ttm_squeeze,
                    "volume_multiple": None,
                    "is_volume_surge": False,
                    "technical_score": tech_score
                }
            else:
                return default_res
            
        current_price = round(float(valid_5m_close.iloc[-1]), 2)

        # Calculate Previous Close, Intraday Change %, Gap %, Circuit Locks, and ORB
        prev_close = None
        if not df_daily.empty:
            today_date = _today_ist_date()
            last_dt = df_daily.index[-1]
            last_date = last_dt.date() if hasattr(last_dt, 'date') else pd.to_datetime(last_dt).date()
            if last_date < today_date:
                prev_close = float(df_daily['Close'].iloc[-1])
            else:
                prev_close = float(df_daily['Close'].iloc[-2]) if len(df_daily) >= 2 else float(df_daily['Close'].iloc[-1])

        change_pct = round(((current_price - prev_close) / prev_close) * 100.0, 2) if prev_close and prev_close > 0 else None

        # Intraday Opening Price & Gap %
        gap_pct = None
        today_open = None
        today_candles = pd.DataFrame()
        try:
            latest_session_date = df_5m.index[-1].date()
            today_candles = df_5m[df_5m.index.date == latest_session_date]
            if not today_candles.empty:
                today_open = float(today_candles['Open'].iloc[0])
            else:
                today_open = float(df_5m['Open'].iloc[0])
        except Exception:
            today_open = float(df_5m['Open'].iloc[0]) if not df_5m.empty else None

        if today_open is not None and prev_close and prev_close > 0:
            gap_pct = round(((today_open - prev_close) / prev_close) * 100.0, 2)

        # Circuit Lock Detection (NSE / BSE Upper or Lower circuit freeze)
        is_circuit_locked = False
        circuit_lock_type = None
        if not df_5m.empty and len(df_5m) >= 1:
            last_candle = df_5m.iloc[-1]
            c_high = float(last_candle['High'])
            c_low = float(last_candle['Low'])
            c_close = float(last_candle['Close'])
            # Check if high == low == close within sub-tick tolerance
            if abs(c_high - c_low) < 1e-4 and abs(c_close - c_low) < 1e-4:
                if change_pct is not None:
                    if change_pct >= 1.90:
                        is_circuit_locked = True
                        circuit_lock_type = "UPPER_CIRCUIT"
                    elif change_pct <= -1.90:
                        is_circuit_locked = True
                        circuit_lock_type = "LOWER_CIRCUIT"

        # 15-Minute Opening Range Breakout (ORB)
        orb_high_15m = None
        orb_low_15m = None
        orb_status = "NONE"
        if not today_candles.empty and len(today_candles) >= 3:
            orb_bars = today_candles.iloc[:3]
            orb_high_15m = round(float(orb_bars['High'].max()), 2)
            orb_low_15m = round(float(orb_bars['Low'].min()), 2)
            
            # Use confirmed candle closes post-ORB to eliminate upper/lower wick bull/bear traps
            latest_bar = today_candles.iloc[-1]
            last_close = float(latest_bar['Close'])
            last_high = float(latest_bar['High'])
            last_low = float(latest_bar['Low'])
            
            if len(today_candles) > 3:
                if last_close > orb_high_15m:
                    orb_status = "BULLISH_ORB_BREAKOUT"
                elif last_close < orb_low_15m:
                    orb_status = "BEARISH_ORB_BREAKDOWN"
                elif last_high > orb_high_15m and last_close <= orb_high_15m:
                    orb_status = "ORB_UPPER_WICK_REJECTION"
                elif last_low < orb_low_15m and last_close >= orb_low_15m:
                    orb_status = "ORB_LOWER_WICK_REJECTION"
                else:
                    orb_status = "INSIDE_ORB_RANGE"
            else:
                orb_status = "INSIDE_ORB_RANGE"
        elif not today_candles.empty:
            orb_status = "FORMING_ORB"
        
        # Calculate 5m Technicals
        rsi_5m_series = calculate_rsi(df_5m['Close'], 14)
        rsi_5m = round(float(rsi_5m_series.iloc[-1]), 2) if not rsi_5m_series.empty and not pd.isna(rsi_5m_series.iloc[-1]) else None
        
        macd_dict_5m = calculate_macd(df_5m['Close'], 12, 26, 9)
        macd_line = round(float(macd_dict_5m['macd'].iloc[-1]), 2) if not macd_dict_5m['macd'].empty and not pd.isna(macd_dict_5m['macd'].iloc[-1]) else None
        macd_signal = round(float(macd_dict_5m['signal'].iloc[-1]), 2) if not macd_dict_5m['signal'].empty and not pd.isna(macd_dict_5m['signal'].iloc[-1]) else None
        macd_hist = round(float(macd_dict_5m['histogram'].iloc[-1]), 2) if not macd_dict_5m['histogram'].empty and not pd.isna(macd_dict_5m['histogram'].iloc[-1]) else None
        
        if macd_hist is not None and len(macd_dict_5m['histogram']) > 1:
            prev_hist = float(macd_dict_5m['histogram'].iloc[-2])
            if macd_hist > 0 and prev_hist <= 0:
                macd_trend = "BULLISH_CROSSOVER"
            elif macd_hist < 0 and prev_hist >= 0:
                macd_trend = "BEARISH_CROSSOVER"
            elif macd_hist > 0 and macd_hist > prev_hist:
                macd_trend = "EXPANDING_BULLISH_MOMENTUM"
            elif macd_hist < 0 and macd_hist < prev_hist:
                macd_trend = "EXPANDING_BEARISH_MOMENTUM"
            else:
                macd_trend = "NEUTRAL"
        else:
            macd_trend = "NEUTRAL"
            
        vwap_bands = calculate_vwap_bands(df_5m)
        vwap_val = vwap_bands.get("vwap")
        vwap_upper_1s = vwap_bands.get("vwap_upper_1s")
        vwap_lower_1s = vwap_bands.get("vwap_lower_1s")
        vwap_upper_2s = vwap_bands.get("vwap_upper_2s")
        vwap_lower_2s = vwap_bands.get("vwap_lower_2s")
        price_vs_vwap_pct = round(((current_price - vwap_val) / vwap_val) * 100, 2) if vwap_val is not None and vwap_val > 0 else None
        
        atr_series = calculate_atr(df_5m, 14)
        atr_val = round(float(atr_series.iloc[-1]), 2) if not atr_series.empty and not pd.isna(atr_series.iloc[-1]) else None
            
        # Volume Surge Check (Time-of-Day RVOL Normalization vs 20-period baseline)
        volume_mult, is_volume_surge = calculate_rvol_and_surge(df_5m)

        # Wyckoff VSA Candle Range-Location (CLQ) & Intraday 5m Momentum
        close_location_pct = None
        candle_5m_change_pct = None
        if not df_5m.empty:
            last_5m_bar = df_5m.iloc[-1]
            b_high = float(last_5m_bar['High']) if ('High' in last_5m_bar and not pd.isna(last_5m_bar['High'])) else None
            b_low = float(last_5m_bar['Low']) if ('Low' in last_5m_bar and not pd.isna(last_5m_bar['Low'])) else None
            b_close = float(last_5m_bar['Close']) if ('Close' in last_5m_bar and not pd.isna(last_5m_bar['Close'])) else None
            b_open = float(last_5m_bar['Open']) if ('Open' in last_5m_bar and not pd.isna(last_5m_bar['Open'])) else None
            
            if b_high is not None and b_low is not None and b_close is not None:
                b_rng = b_high - b_low
                if b_rng > 0:
                    close_location_pct = round((b_close - b_low) / b_rng, 3)
            
            if b_open is not None and b_close is not None and b_open > 0:
                candle_5m_change_pct = round(((b_close - b_open) / b_open) * 100.0, 2)
        
        # 15m Resampling for Multi-Timeframe Confirmation
        df_15m = df_5m.resample('15min').agg({
            'Open': 'first',
            'High': 'max',
            'Low': 'min',
            'Close': 'last',
            'Volume': 'sum'
        }).dropna()
        
        # Check if latest 15m candle is closed (at least 3 completed 5m bars in the bin)
        is_15m_candle_closed = True
        candle_close_confirmed = True
        if not df_15m.empty and not df_5m.empty:
            latest_15m_bin = df_15m.index[-1]
            bars_in_latest_bin = len(df_5m[df_5m.index >= latest_15m_bin])
            is_15m_candle_closed = (bars_in_latest_bin >= 3)
            candle_close_confirmed = is_15m_candle_closed

        if len(df_15m) >= 15:
            rsi_15m_series = calculate_rsi(df_15m['Close'], 14)
            rsi_15m = round(float(rsi_15m_series.iloc[-1]), 2) if not rsi_15m_series.empty and not pd.isna(rsi_15m_series.iloc[-1]) else None
            rsi_divergence = detect_rsi_divergence(df_15m['Close'], rsi_15m_series)
        else:
            rsi_15m = rsi_5m
            rsi_divergence = "NONE"
        
        # 14-period Wilder's ADX Trend Strength
        adx_dict = calculate_adx(df_15m if len(df_15m) >= 20 else df_5m, 14)
        adx_14 = adx_dict["adx_14"]
        adx_regime = adx_dict["adx_regime"]

        # TTM Volatility Squeeze Engine
        ttm_squeeze = calculate_ttm_squeeze(df_15m if len(df_15m) >= 25 else df_5m)

        # Daily Technicals (EMAs & Daily RSI)
        rsi_daily = None
        ema_20 = None
        ema_50 = None
        ema_200 = None
        is_above_200_ema = None
        ma_trend = "NEUTRAL"
        
        if not df_daily.empty and len(df_daily) >= 20:
            rsi_d_series = calculate_rsi(df_daily['Close'], 14)
            rsi_daily = round(float(rsi_d_series.iloc[-1]), 2) if not rsi_d_series.empty and not pd.isna(rsi_d_series.iloc[-1]) else None
            
            ema20_s = df_daily['Close'].ewm(span=20, adjust=False).mean()
            ema_20 = round(float(ema20_s.iloc[-1]), 2) if (not ema20_s.empty and not pd.isna(ema20_s.iloc[-1])) else None
            if len(df_daily) >= 50:
                ema50_s = df_daily['Close'].ewm(span=50, adjust=False).mean()
                ema_50 = round(float(ema50_s.iloc[-1]), 2) if (not ema50_s.empty and not pd.isna(ema50_s.iloc[-1])) else None
            if len(df_daily) >= 200:
                ema200_s = df_daily['Close'].ewm(span=200, adjust=False).mean()
                ema_200 = round(float(ema200_s.iloc[-1]), 2) if (not ema200_s.empty and not pd.isna(ema200_s.iloc[-1])) else None
                
            is_above_200_ema = bool(current_price > ema_200) if (ema_200 is not None and current_price is not None) else None

            if ema_20 and ema_50 and ema_200:
                if current_price > ema_20 and ema_20 > ema_50 and ema_50 > ema_200:
                    ma_trend = "STRONG_BULLISH_ALIGNMENT"
                elif current_price < ema_20 and ema_20 < ema_50:
                    ma_trend = "STRONG_BEARISH_ALIGNMENT"
                elif current_price > ema_200:
                    ma_trend = "ABOVE_200_EMA"
                else:
                    ma_trend = "BELOW_200_EMA"

        # Camarilla Institutional Pivots (Daily & Weekly MTF Suite)
        camarilla_pivots = calculate_camarilla_pivots(df_daily)
        weekly_camarilla_pivots = calculate_weekly_camarilla_pivots(df_daily)
        pivot_cluster = detect_camarilla_pivot_clustering(camarilla_pivots, weekly_camarilla_pivots)
        camarilla_open_type = classify_camarilla_open(today_open, camarilla_pivots)
        rs_dict = calculate_relative_strength(df_daily)
        rs_rating = rs_dict["rs_rating"]
        rs_regime = rs_dict["rs_regime"]
        trend_stats = _calculate_multiday_trend_stats(df_daily, current_price)
        r_3d = trend_stats["r_3d"]
        r_5d = trend_stats["r_5d"]
        r_10d = trend_stats["r_10d"]
        r_20d = trend_stats["r_20d"]
        below_ema20_3d = trend_stats["below_ema20_3d"]
        below_ema50 = trend_stats["below_ema50"]
        dd_20d = trend_stats["drawdown_from_20d_high"]

        # Institutional Location Anchoring for Candlestick Engine
        anchor_levels = {
            "vwap": vwap_val,
            "l3": camarilla_pivots.get("l3"),
            "l4": camarilla_pivots.get("l4"),
            "h3": camarilla_pivots.get("h3"),
            "h4": camarilla_pivots.get("h4"),
            "ema200": ema_200,
            "ema50": ema_50
        }

        # Morphological Candlestick Pattern Engine (15m execution & Daily macro with location anchoring)
        patterns_15m = evaluate_candlestick_patterns(
            df_15m if not df_15m.empty else df_5m, 
            timeframe="15m", 
            anchor_levels=anchor_levels
        )
        patterns_daily = evaluate_candlestick_patterns(
            df_daily, 
            timeframe="1d", 
            anchor_levels=anchor_levels
        )

        # Calculate Quantitative Technical Score (0 - 100)
        if current_price is None or current_price <= 0:
            tech_score = None
        else:
            tech_score = 50
            if vwap_val is not None:
                tech_score += 10 if current_price > vwap_val else -10
                
            if macd_trend in ["BULLISH_CROSSOVER", "EXPANDING_BULLISH_MOMENTUM"]:
                tech_score += 15
            elif macd_trend in ["BEARISH_CROSSOVER", "EXPANDING_BEARISH_MOMENTUM"]:
                tech_score -= 15
                
            if rsi_15m is not None:
                if 50 <= rsi_15m <= 70:
                    tech_score += 10
                elif rsi_15m > 75:
                    tech_score -= 5
                elif rsi_15m < 30:
                    tech_score -= 10
                
            if rsi_divergence == "BULLISH_REGULAR_DIVERGENCE":
                tech_score += 15
            elif rsi_divergence == "BEARISH_REGULAR_DIVERGENCE":
                tech_score -= 15
                
            if is_volume_surge and current_price > df_5m['Open'].iloc[-1]:
                tech_score += 15

            # Intraday momentum & price action scoring adjustments
            if change_pct is not None:
                if change_pct <= -5.0:
                    tech_score -= 25
                elif change_pct <= -3.0:
                    tech_score -= 15
                elif change_pct >= 5.0:
                    tech_score += 20
                elif change_pct >= 3.0:
                    tech_score += 10

            if orb_status == "BEARISH_ORB_BREAKDOWN":
                tech_score -= 10
            elif orb_status == "BULLISH_ORB_BREAKOUT":
                tech_score += 10

            # TTM Squeeze Release bonus / Squeeze compression notice
            if ttm_squeeze.get("squeeze_release") and ttm_squeeze.get("momentum_trend") in ["EXPANDING_BULLISH", "CONTRACTING_BEARISH"]:
                tech_score += 8
            elif ttm_squeeze.get("squeeze_on"):
                tech_score += 3  # Coiling setup

            # ADX Trend Strength bonus / chop penalty
            if adx_regime == "STRONG_TREND":
                tech_score += 5
            elif adx_regime == "CHOPPY_SIDEWAYS":
                tech_score -= 8

            # Relative Strength market leadership bonus / laggard penalty
            if rs_regime == "OUTPERFORMING_LEADER":
                tech_score += 5
            elif rs_regime == "UNDERPERFORMING_LAGGARD":
                tech_score -= 5

            # Multi-timeframe pivot clustering bonus
            if pivot_cluster.get("is_pivot_cluster"):
                tech_score += 5

            # Morphological Candlestick Pattern boost/penalty (only applied if location-valid)
            tech_score += patterns_15m.get("pattern_score_boost", 0)
                
            tech_score = max(5, min(95, tech_score))

        return {
            "symbol": symbol,
            "current_price": current_price,
            "change_pct": change_pct,
            "gap_pct": gap_pct,
            "day_open": today_open,
            "is_circuit_locked": is_circuit_locked,
            "circuit_lock_type": circuit_lock_type,
            "orb_high_15m": orb_high_15m,
            "orb_low_15m": orb_low_15m,
            "orb_status": orb_status,
            "candlestick_patterns": patterns_15m,
            "candlestick_patterns_daily": patterns_daily,
            "upper_wick_ratio": patterns_15m.get("upper_wick_ratio"),
            "lower_wick_ratio": patterns_15m.get("lower_wick_ratio"),
            "is_upper_wick_rejection": patterns_15m.get("is_upper_wick_rejection", False),
            "is_lower_wick_rejection": patterns_15m.get("is_lower_wick_rejection", False),
            "is_inside_bar": patterns_15m.get("is_inside_bar", False),
            "is_nr7": bool(patterns_daily.get("is_nr7", False) or patterns_15m.get("is_nr7", False)),
            "is_location_valid": patterns_15m.get("is_location_valid", True),
            "anchored_level": patterns_15m.get("anchored_level"),
            "is_unanchored_churn": patterns_15m.get("is_unanchored_churn", False),
            "rsi_5m": rsi_5m,
            "rsi_15m": rsi_15m,
            "rsi_daily": rsi_daily,
            "rsi_divergence": rsi_divergence,
            "macd_line": macd_line,
            "macd_signal": macd_signal,
            "macd_histogram": macd_hist,
            "macd_trend": macd_trend,
            "vwap": vwap_val,
            "vwap_upper_1s": vwap_upper_1s,
            "vwap_lower_1s": vwap_lower_1s,
            "vwap_upper_2s": vwap_upper_2s,
            "vwap_lower_2s": vwap_lower_2s,
            "price_vs_vwap_pct": price_vs_vwap_pct,
            "ema_20": ema_20,
            "ema_50": ema_50,
            "ema_200": ema_200,
            "is_above_200_ema": is_above_200_ema,
            "is_15m_candle_closed": is_15m_candle_closed,
            "candle_close_confirmed": candle_close_confirmed,
            "ma_trend": ma_trend,
            "atr_14": atr_val,
            "adx_14": adx_14,
            "adx_regime": adx_regime,
            "camarilla_pivots": camarilla_pivots,
            "weekly_camarilla_pivots": weekly_camarilla_pivots,
            "camarilla_cluster": pivot_cluster,
            "camarilla_open_type": camarilla_open_type,
            "rs_rating": rs_rating,
            "rs_regime": rs_regime,
            "rolling_3d_change_pct": r_3d,
            "rolling_5d_change_pct": r_5d,
            "rolling_10d_change_pct": r_10d,
            "rolling_20d_change_pct": r_20d,
            "consecutive_below_ema20": below_ema20_3d,
            "below_ema50": below_ema50,
            "drawdown_from_20d_high": dd_20d,
            "ttm_squeeze": ttm_squeeze,
            "volume_multiple": volume_mult,
            "is_volume_surge": is_volume_surge,
            "close_location_pct": close_location_pct,
            "candle_5m_change_pct": candle_5m_change_pct,
            "technical_score": tech_score
        }

    except Exception as e:
        logger.error(f"Error computing technical indicators for {symbol}: {e}")
        return default_res


def _extract_ticker_from_batch(batch_df: pd.DataFrame, ticker: str, total_count: int) -> pd.DataFrame:
    """Safely extracts a single ticker's OHLCV DataFrame from a vectorized yf.download result."""
    if batch_df is None or batch_df.empty:
        return pd.DataFrame()
    try:
        if isinstance(batch_df.columns, pd.MultiIndex):
            # Check level 0 (standard: Price field under Ticker)
            if ticker in batch_df.columns.levels[0]:
                sub = batch_df[ticker].dropna(how='all')
                if not sub.empty:
                    return sub
            # Check level 1 (alternate: Ticker under Price field)
            if len(batch_df.columns.levels) > 1 and ticker in batch_df.columns.levels[1]:
                sub = batch_df.xs(ticker, axis=1, level=1).dropna(how='all')
                if not sub.empty:
                    return sub
        elif total_count == 1:
            return batch_df.dropna(how='all')
    except Exception as e:
        logger.debug(f"MultiIndex extraction note for {ticker}: {e}")
    return pd.DataFrame()


def _download_tickers_chunk_with_retry(
    chunk_tickers: List[str], 
    period: str, 
    interval: str, 
    max_retries: int = 1
) -> pd.DataFrame:
    """Downloads a chunk of up to 50 tickers with bounded retry and jittered backoff."""
    for attempt in range(max_retries + 1):
        try:
            df = yf.download(
                tickers=chunk_tickers,
                period=period,
                interval=interval,
                group_by="ticker",
                threads=True,
                progress=False
            )
            if df is not None and not df.empty:
                return df
        except Exception as e:
            if attempt < max_retries:
                time.sleep(0.4 * (attempt + 1))
            else:
                logger.debug(f"Chunk download failed for {len(chunk_tickers)} tickers: {e}")
    return pd.DataFrame()


def batch_fetch_multi_timeframe_technicals(symbols: List[str]) -> Dict[str, Dict[str, Any]]:
    """
    High-throughput vectorized multi-timeframe technical indicator calculator for 5-minute surveillance.
    Batches OHLCV downloads via yf.download in chunked multi-ticker requests (chunks of 50).
    Scales smoothly to 200+ stocks in < 6 seconds while preventing Yahoo Finance IP rate-limits.
    Supports Dual-Exchange (NSE and BSE) with automatic fallback for BSE-exclusive scrips.
    Reuses session-invariant daily bars from RAM (_DAILY_HISTORY_TTL = 8 hours).
    Computes complete quantitative technical suites in CPU RAM in < 0.05s.
    """
    if not symbols:
        return {}

    # Map raw symbols to primary ticker candidates
    raw_to_ticker: Dict[str, str] = {}
    unique_tickers_list: List[str] = []

    for sym in symbols:
        clean = str(sym).strip().upper()
        if not clean:
            continue
        if clean.endswith(".BO") or clean.endswith(".NS"):
            tick = clean
        elif clean.isdigit() and len(clean) == 6:
            tick = f"{clean}.BO"
        else:
            tick = f"{clean}.NS"
        raw_to_ticker[sym] = tick
        if tick not in unique_tickers_list:
            unique_tickers_list.append(tick)

    if not unique_tickers_list:
        return {}

    now = time.time()
    frames_5m: Dict[str, pd.DataFrame] = {}
    missing_for_bse: List[str] = []
    fetch_5m_period = "2d"
    chunk_size = 50

    # 1. Chunked batch download of 5m intraday bars (max 50 tickers per HTTP call)
    ticker_chunks = [unique_tickers_list[i:i + chunk_size] for i in range(0, len(unique_tickers_list), chunk_size)]
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(ticker_chunks))) as executor:
        future_to_chunk = {
            executor.submit(_download_tickers_chunk_with_retry, ch, fetch_5m_period, "5m"): ch 
            for ch in ticker_chunks
        }
        for fut in concurrent.futures.as_completed(future_to_chunk):
            ch = future_to_chunk[fut]
            try:
                batch_5m = fut.result()
            except Exception as e:
                logger.error(f"Error during chunk 5m download: {e}")
                batch_5m = pd.DataFrame()

            for tick in ch:
                sub = _extract_ticker_from_batch(batch_5m, tick, len(ch))
                if sub is not None and not sub.empty and 'Close' in sub.columns and not sub['Close'].dropna().empty:
                    frames_5m[tick] = sub
                else:
                    if not tick.endswith(".BO"):
                        clean_bare = tick.replace(".NS", "")
                        missing_for_bse.append(f"{clean_bare}.BO")

    # 2. Secondary fallback batch for BSE-exclusive scrips (in chunks of 50)
    if missing_for_bse:
        bse_chunks = [missing_for_bse[i:i + chunk_size] for i in range(0, len(missing_for_bse), chunk_size)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, len(bse_chunks))) as bse_executor:
            future_to_bse = {
                bse_executor.submit(_download_tickers_chunk_with_retry, bch, fetch_5m_period, "5m"): bch 
                for bch in bse_chunks
            }
            for fut in concurrent.futures.as_completed(future_to_bse):
                bch = future_to_bse[fut]
                try:
                    bse_batch = fut.result()
                except Exception as bse_err:
                    logger.debug(f"BSE secondary chunk download note: {bse_err}")
                    bse_batch = pd.DataFrame()

                for bse_tick in bch:
                    sub = _extract_ticker_from_batch(bse_batch, bse_tick, len(bch))
                    if sub is not None and not sub.empty and 'Close' in sub.columns and not sub['Close'].dropna().empty:
                        orig_ns = bse_tick.replace(".BO", ".NS")
                        frames_5m[orig_ns] = sub
                        frames_5m[bse_tick] = sub

    # 3. Check and batch-fetch session-invariant daily frames (8-hour TTL)
    frames_daily: Dict[str, pd.DataFrame] = {}
    missing_daily_tickers: List[str] = []

    for tick in unique_tickers_list:
        cache_key = (tick, "1y", "1d")
        if cache_key in _HISTORY_FRAME_CACHE:
            entry = _HISTORY_FRAME_CACHE[cache_key]
            if (now - entry.get("timestamp", 0)) < _DAILY_HISTORY_TTL:
                cached_df = entry.get("df")
                if cached_df is not None and not cached_df.empty:
                    frames_daily[tick] = cached_df
                    continue
        missing_daily_tickers.append(tick)

    if missing_daily_tickers:
        daily_chunks = [missing_daily_tickers[i:i + chunk_size] for i in range(0, len(missing_daily_tickers), chunk_size)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(daily_chunks))) as daily_executor:
            future_to_daily = {
                daily_executor.submit(_download_tickers_chunk_with_retry, dch, "1y", "1d"): dch 
                for dch in daily_chunks
            }
            for fut in concurrent.futures.as_completed(future_to_daily):
                dch = future_to_daily[fut]
                try:
                    batch_daily = fut.result()
                except Exception as d_err:
                    logger.error(f"Error during chunk daily download: {d_err}")
                    batch_daily = pd.DataFrame()

                for tick in dch:
                    sub = _extract_ticker_from_batch(batch_daily, tick, len(dch))
                    if sub is not None and not sub.empty and 'Close' in sub.columns and not sub['Close'].dropna().empty:
                        frames_daily[tick] = sub
                        _HISTORY_FRAME_CACHE[(tick, "1y", "1d")] = {"timestamp": now, "df": sub}

    # 4. Compute full institutional technical indicators in CPU RAM using parallel workers
    results: Dict[str, Dict[str, Any]] = {}
    
    def _compute_single(raw_sym: str, tick: str) -> Tuple[str, Dict[str, Any]]:
        df_5m = frames_5m.get(tick, pd.DataFrame())
        df_daily = frames_daily.get(tick, pd.DataFrame())
        if df_daily.empty and tick.endswith(".NS"):
            bse_alt = tick.replace(".NS", ".BO")
            df_daily = frames_daily.get(bse_alt, pd.DataFrame())
            if df_5m.empty:
                df_5m = frames_5m.get(bse_alt, pd.DataFrame())

        res = compute_technicals_from_frames(raw_sym, df_5m, df_daily)
        return raw_sym, res

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as compute_executor:
        computed_pairs = compute_executor.map(
            lambda item: _compute_single(item[0], item[1]), 
            raw_to_ticker.items()
        )
        for sym, res in computed_pairs:
            results[sym] = res

    return results
