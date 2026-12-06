"""
StokVigil AI — Safe Declarative Quantitative Rule AST Compiler & Evaluator.
Strictly evaluates whitelisted technical indicators & operators using vectorized pandas Series,
with zero eval()/exec() execution and identical parity between Backtesting & Live Alerting.
"""

import math
from typing import Any, Dict, List, Union
import numpy as np
import pandas as pd

ALLOWED_INDICATORS = {
    "CLOSE", "OPEN", "HIGH", "LOW", "VOLUME",
    "SMA_20", "SMA_50", "EMA_20", "RSI_14", "ATR_14",
    "VWAP", "CAM_H3", "CAM_H4", "CAM_L3", "CAM_L4",
}

ALLOWED_OPERATORS = {">", "<", ">=", "<=", "CROSSES_ABOVE", "CROSSES_BELOW"}


def compute_rule_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Computes whitelisted rule indicator columns cleanly onto an OHLCV DataFrame."""
    work = df.copy()
    close = work["Close"].astype(float)
    high = work["High"].astype(float)
    low = work["Low"].astype(float)
    vol = work["Volume"].astype(float) if "Volume" in work.columns else pd.Series(0.0, index=work.index)

    work["CLOSE"] = close
    work["OPEN"] = work["Open"].astype(float)
    work["HIGH"] = high
    work["LOW"] = low
    work["VOLUME"] = vol

    work["SMA_20"] = close.rolling(20, min_periods=1).mean()
    work["SMA_50"] = close.rolling(50, min_periods=1).mean()
    work["EMA_20"] = close.ewm(span=20, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean().replace(0.0, np.nan)
    rs = gain / loss
    work["RSI_14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    work["ATR_14"] = tr.ewm(alpha=1.0 / 14.0, min_periods=1, adjust=False).mean()

    tp = (high + low + close) / 3.0
    tp_vol = tp * vol
    if isinstance(work.index, pd.DatetimeIndex):
        session_dates = work.index.date
        cum_tp_vol = tp_vol.groupby(session_dates).cumsum()
        cum_vol = vol.groupby(session_dates).cumsum().replace(0.0, np.nan)
    else:
        cum_tp_vol = tp_vol.cumsum()
        cum_vol = vol.cumsum().replace(0.0, np.nan)
    work["VWAP"] = (cum_tp_vol / cum_vol).fillna(close)

    prev_h = high.shift(1).fillna(high)
    prev_l = low.shift(1).fillna(low)
    prev_c = close.shift(1).fillna(close)
    rng = (prev_h - prev_l).clip(lower=0.0)
    work["CAM_H3"] = prev_c + rng * (1.1 / 4.0)
    work["CAM_H4"] = prev_c + rng * (1.1 / 2.0)
    work["CAM_L3"] = prev_c - rng * (1.1 / 4.0)
    work["CAM_L4"] = prev_c - rng * (1.1 / 2.0)
    return work


def _resolve_operand(feat: pd.DataFrame, operand: Union[str, int, float]) -> pd.Series:
    if isinstance(operand, (int, float)):
        return pd.Series(float(operand), index=feat.index)
    key = str(operand).strip().upper()
    if key in ALLOWED_INDICATORS and key in feat.columns:
        return feat[key].astype(float)
    try:
        return pd.Series(float(key), index=feat.index)
    except ValueError as exc:
        raise ValueError(f"Unsupported indicator or numeric literal in rule: {operand}") from exc


def validate_rule_ast(conditions: Dict[str, Any]) -> Dict[str, Any]:
    """Validates rule AST schema, whitelisted indicators, and whitelisted operators."""
    if not isinstance(conditions, dict):
        raise ValueError("Rule conditions must be a JSON object.")
    logic = str(conditions.get("logic") or "ALL").strip().upper()
    if logic not in ("ALL", "ANY"):
        raise ValueError("Rule logic must be 'ALL' or 'ANY'.")
    clauses = conditions.get("clauses")
    if not isinstance(clauses, list) or len(clauses) == 0 or len(clauses) > 10:
        raise ValueError("Rule must contain between 1 and 10 clauses.")

    norm_clauses: List[Dict[str, Any]] = []
    for cl in clauses:
        if not isinstance(cl, dict):
            raise ValueError("Each clause must be an object.")
        lhs = str(cl.get("left") or "").strip().upper()
        op = str(cl.get("op") or "").strip().upper()
        rhs = cl.get("right")
        if lhs not in ALLOWED_INDICATORS:
            raise ValueError(f"Indicator '{lhs}' is not permitted.")
        if op not in ALLOWED_OPERATORS:
            raise ValueError(f"Operator '{op}' is not permitted.")
        if rhs is None:
            raise ValueError("Clause 'right' operand is required.")
        if isinstance(rhs, (int, float)):
            if not math.isfinite(float(rhs)):
                raise ValueError("Clause 'right' numeric value must be finite.")
        elif isinstance(rhs, str) and rhs.strip().upper() not in ALLOWED_INDICATORS:
            val = float(rhs.strip())
            if not math.isfinite(val):
                raise ValueError("Clause 'right' numeric value must be finite.")
        norm_clauses.append({"left": lhs, "op": op, "right": rhs})

    return {"logic": logic, "clauses": norm_clauses}


def evaluate_rule_signals_df(df: pd.DataFrame, conditions: Dict[str, Any]) -> pd.Series:
    """Evaluates validated AST clauses into a boolean pandas Series aligned with `df.index`."""
    clean_ast = validate_rule_ast(conditions)
    if df is None or df.empty:
        return pd.Series([], dtype=bool)
    feat = compute_rule_feature_frame(df)

    masks: List[pd.Series] = []
    for cl in clean_ast["clauses"]:
        lhs_s = _resolve_operand(feat, cl["left"])
        rhs_s = _resolve_operand(feat, cl["right"])
        op = cl["op"]

        if op == ">":
            m = lhs_s > rhs_s
        elif op == "<":
            m = lhs_s < rhs_s
        elif op == ">=":
            m = lhs_s >= rhs_s
        elif op == "<=":
            m = lhs_s <= rhs_s
        elif op == "CROSSES_ABOVE":
            m = (lhs_s.shift(1) <= rhs_s.shift(1)) & (lhs_s > rhs_s)
        elif op == "CROSSES_BELOW":
            m = (lhs_s.shift(1) >= rhs_s.shift(1)) & (lhs_s < rhs_s)
        else:
            m = pd.Series(False, index=feat.index)
        masks.append(m.fillna(False))

    combined = masks[0]
    for m in masks[1:]:
        combined = (combined & m) if clean_ast["logic"] == "ALL" else (combined | m)
    return combined.fillna(False)
