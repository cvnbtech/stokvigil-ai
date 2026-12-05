import re
from typing import Optional, List, Any, Dict, Union
from pydantic import BaseModel, Field

class BacktestRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=25)
    period: Optional[str] = "1y"
    interval: Optional[str] = "1d"
    strategy: Optional[str] = "camarilla_breakout"
    capital: Optional[float] = 200000.0
    risk_budget: Optional[float] = 2000.0
    slippage_bps: Optional[float] = 5.0


class PortfolioBacktestRequest(BaseModel):
    symbols: List[str] = Field(..., min_length=1, max_length=30)
    period: Optional[str] = "1y"
    interval: Optional[str] = "1d"
    strategy: Optional[str] = "camarilla_breakout"
    capital: Optional[float] = Field(default=200000.0, gt=0.0)
    max_concurrent_positions: Optional[int] = Field(default=5, ge=1, le=20)
    walk_forward_splits: Optional[int] = Field(default=3, ge=2, le=6)
    risk_pct: Optional[float] = Field(default=0.01, gt=0.0, le=0.05)
    slippage_bps: Optional[float] = Field(default=5.0, ge=0.0, le=50.0)


class OptionLegInput(BaseModel):
    option_type: str = Field(..., pattern=r'^(CE|PE|CALL|PUT|ce|pe|call|put)$')
    action: str = Field(..., pattern=r'^(BUY|SELL|buy|sell)$')
    strike: float = Field(..., gt=0.0)
    premium: Optional[float] = Field(default=None, ge=0.0)
    lots: int = Field(default=1, ge=1, le=500)
    lot_size: int = Field(default=50, ge=1, le=10000)
    iv_pct: Optional[float] = Field(default=16.0, gt=0.1, le=300.0)
    expiry_days: Optional[float] = Field(default=7.0, gt=0.0, le=365.0)


class OptionsPayoffRequest(BaseModel):
    spot: float = Field(..., gt=0.0)
    legs: List[OptionLegInput] = Field(..., min_length=1, max_length=12)
    days_to_expiry: float = Field(default=7.0, gt=0.0, le=365.0)
    rate_pct: float = Field(default=6.5, ge=0.0, le=20.0)


class CreateCustomRuleRequest(BaseModel):
    user_id: str
    name: str = Field(..., min_length=1, max_length=64)
    symbol: str = Field(..., min_length=1, max_length=25)
    exchange: str = Field(default="NSE", pattern=r'^(NSE|BSE|NFO|nse|bse|nfo)$')
    action: str = Field(default="BUY", pattern=r'^(BUY|SELL|buy|sell)$')
    order_type: str = Field(default="LIMIT", pattern=r'^(LIMIT|SL-L|MARKET|limit|sl-l|market|SL-M|STOPLOSS_MARKET)$')
    quantity: int = Field(default=1, gt=0, le=100000)
    product: str = Field(default="cash", pattern=r'^(cash|margin|CASH|MARGIN)$')
    conditions_json: Dict[str, Any]
    execution_mode: str = Field(default="CONFIRM", pattern=r'^(CONFIRM|INSTANT|confirm|instant)$')
    is_paper: bool = True


class CustomRuleBacktestRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=25)
    period: Optional[str] = "1y"
    interval: Optional[str] = "1d"
    capital: Optional[float] = Field(default=200000.0, gt=0.0)
    risk_budget: Optional[float] = Field(default=2000.0, gt=0.0)
    slippage_bps: Optional[float] = Field(default=5.0, ge=0.0, le=50.0)
    conditions_json: Dict[str, Any]
