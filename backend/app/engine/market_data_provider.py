"""
StokVigil AI — Authorized Market Data Provider Abstraction (Phase C.1).
Prioritizes active broker L1/L2 feeds (ICICI Breeze / Dhan HQ) or optional TrueData vendor hooks,
with seamless fallback to Yahoo/NSE when no live broker session is active.
"""

import logging
from abc import ABC, abstractmethod
from datetime import date
from typing import Dict, Any, Optional

from app.config import settings

logger = logging.getLogger("stokvigil.engine.market_data_provider")


class BaseMarketDataProvider(ABC):
    """Unified interface for L1/L2 equity quotes and market depth."""

    provider_name: str = "base"

    @abstractmethod
    def fetch_quote_with_depth(
        self,
        symbol: str,
        exchange: str = "NSE",
        decrypted_creds: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Fetches live price, day high/low, turnover_cr, and bid-ask spread."""
        pass


class BrokerMarketDataProvider(BaseMarketDataProvider):
    """Fetches authentic L1 quotes & bid-ask depth using an active broker adapter."""

    provider_name: str = "broker"

    def _get_active_session(self) -> Optional[tuple[str, Dict[str, str]]]:
        """Resolves today's active broker session from database vault if available."""
        try:
            if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY or settings.ENVIRONMENT == "test":
                return None
            from app.core.dependencies import get_supabase
            from app.vault import vault

            db = get_supabase()
            today_str = str(date.today())
            res = (
                db.table("user_credentials")
                .select("broker_id, encrypted_session_token, encrypted_app_key")
                .eq("token_date", today_str)
                .order("updated_at", desc=True)
                .limit(3)
                .execute()
            )
            rows = getattr(res, "data", None) or []
            for row in rows:
                raw_tok = row.get("encrypted_session_token")
                if not raw_tok:
                    continue
                session_tok = vault.decrypt(raw_tok)
                if not session_tok:
                    continue
                b_id = row.get("broker_id") or "icici"
                raw_app = row.get("encrypted_app_key")
                dec_app = vault.decrypt(raw_app) if raw_app else ""
                fallback_key = (
                    settings.ZERODHA_MASTER_API_KEY
                    if str(b_id).lower() == "zerodha"
                    else (settings.ANGELONE_MASTER_API_KEY if str(b_id).lower() == "angelone" else settings.ICICI_MASTER_APP_KEY)
                )
                return b_id, {
                    "app_key": dec_app or (fallback_key or ""),
                    "api_key": dec_app or (fallback_key or ""),
                    "secret_key": (
                        settings.ZERODHA_MASTER_API_SECRET
                        if str(b_id).lower() == "zerodha"
                        else (settings.ICICI_MASTER_SECRET_KEY or "")
                    ),
                    "session_token": session_tok,
                    "access_token": session_tok,
                    "client_id": dec_app,
                }
        except Exception as e:
            logger.debug(f"BrokerMarketDataProvider session lookup note: {e}")
        return None

    def fetch_quote_with_depth(
        self,
        symbol: str,
        exchange: str = "NSE",
        decrypted_creds: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        from app.brokers import get_broker

        if decrypted_creds:
            broker_id = decrypted_creds.get("broker_id") or "icici"
            adapter = get_broker(broker_id)
            return adapter.fetch_quote_depth(decrypted_creds, symbol, exchange=exchange)

        session_info = self._get_active_session()
        if not session_info:
            return None
        b_id, creds = session_info
        adapter = get_broker(b_id)
        return adapter.fetch_quote_depth(creds, symbol, exchange=exchange)


class TrueDataProvider(BaseMarketDataProvider):
    """Optional institutional vendor feed hook (activated when MARKET_DATA_PROVIDER=truedata)."""

    provider_name: str = "truedata"

    def fetch_quote_with_depth(
        self,
        symbol: str,
        exchange: str = "NSE",
        decrypted_creds: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        api_key = getattr(settings, "TRUEDATA_API_KEY", None)
        if not api_key:
            return None
        # Hook reserved for authorized TrueData REST/WS integration
        return None


class YahooNseFallbackProvider(BaseMarketDataProvider):
    """Fallback provider delegating to StokVigil's pooled Yahoo Finance / NSE cache layer."""

    provider_name: str = "yahoo"

    def fetch_quote_with_depth(
        self,
        symbol: str,
        exchange: str = "NSE",
        decrypted_creds: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        from app.routers.stocks import _fetch_single_stock_quote
        return _fetch_single_stock_quote(symbol)


class MarketDataRouter:
    """Routes quote & depth queries across Broker -> TrueData -> Yahoo/NSE fallback."""

    def __init__(self):
        self.broker_provider = BrokerMarketDataProvider()
        self.truedata_provider = TrueDataProvider()
        self.fallback_provider = YahooNseFallbackProvider()

    def fetch_quote_with_depth(
        self,
        symbol: str,
        exchange: str = "NSE",
        decrypted_creds: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        mode = str(getattr(settings, "MARKET_DATA_PROVIDER", "broker") or "broker").strip().lower()
        if mode == "auto":
            mode = "broker"

        if mode == "truedata":
            td_res = self.truedata_provider.fetch_quote_with_depth(symbol, exchange=exchange)
            if td_res:
                return td_res

        if mode in ("broker", "truedata"):
            broker_res = self.broker_provider.fetch_quote_with_depth(
                symbol, exchange=exchange, decrypted_creds=decrypted_creds
            )
            if broker_res:
                return broker_res

        return self.fallback_provider.fetch_quote_with_depth(symbol, exchange=exchange)


market_data_provider = MarketDataRouter()
