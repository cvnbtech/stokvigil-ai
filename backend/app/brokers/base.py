from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta

_IST = timezone(timedelta(hours=5, minutes=30))


class BaseBrokerAdapter(ABC):
    """
    Abstract Base Class for Broker Integrations.
    Follows the Strategy/Adapter pattern to allow seamless addition of future brokers
    (e.g., Zerodha Kite, Angel One SmartAPI, Upstox, Groww, HSBC InvestDirect)
    without modifying core trading logic, models, or database schemas.
    """
    broker_id: str
    display_name: str
    is_active: bool = True
    auth_type: str = "session_token"  # "session_token", "oauth_redirect", "totp"

    @abstractmethod
    def get_login_url(self, redirect_uri: Optional[str] = None) -> str:
        """
        Returns the official broker login URL configured with institutional Master API Keys.
        Retail customers log in directly via their regular credentials (User ID + Password + OTP).
        """
        pass

    @abstractmethod
    def save_credentials(
        self,
        db: Any,
        vault: Any,
        user_id: str,
        session_token: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Securely encrypts credentials and stores them in the Supabase vault.
        """
        pass

    @abstractmethod
    def fetch_holdings(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        """
        Fetches holdings from the broker and normalizes them into StokVigil's internal format:
        [
            {
                "symbol": "TCS",
                "stock_code": "TCS",
                "quantity": 10,
                "average_price": 3800.0
            }
        ]
        """
        pass

    @abstractmethod
    def place_order(
        self,
        decrypted_creds: Dict[str, str],
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Translates standardized order parameters into the broker-specific API/SDK call.
        """
        pass

    def validate_session(self, token_date: str) -> bool:
        """
        Validates if the session token is active for today per SEBI daily expiration rules (IST date).
        """
        return str(token_date).strip() == str(datetime.now(_IST).date())

    def start_ticker_stream(
        self,
        decrypted_creds: Dict[str, str],
        symbols: List[str],
        on_tick_callback: Any
    ) -> bool:
        """
        Starts a persistent WebSocket ticker feed for the requested symbols.
        Returns True if the connection and subscriptions are established, False otherwise.
        """
        return False

    def subscribe_symbols(self, symbols: List[str]) -> bool:
        """
        Dynamically subscribes additional symbols to the existing active WebSocket stream.
        """
        return False

    def stop_ticker_stream(self) -> None:
        """
        Gracefully terminates the persistent WebSocket connection.
        """
        pass

    def get_order_status(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        """Fetches status for a specific broker order ID."""
        return {"status": "unsupported", "broker_order_id": broker_order_id}

    def fetch_order_book(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        """Fetches today's broker order book normalized to StokVigil OMS schema."""
        return []

    def modify_order(
        self,
        decrypted_creds: Dict[str, str],
        broker_order_id: str,
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Modifies an open/pending broker order (limit/trigger/quantity). SL-M strictly banned."""
        return {"status": "error", "message": f"Order modification not supported on {self.display_name}."}

    def cancel_order(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        """Cancels an open/pending broker order."""
        return {"status": "error", "message": f"Order cancellation not supported on {self.display_name}."}

    def fetch_quote_depth(self, decrypted_creds: Dict[str, str], symbol: str, exchange: str = "NSE") -> Optional[Dict[str, Any]]:
        """Optional broker L1/L2 quote & bid-ask depth fetcher."""
        return None

    def fetch_funds(self, decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        """Fetches available cash / margin limit from broker RMS."""
        return {"status": "unsupported", "available_cash_inr": None}

    @staticmethod
    def _estimate_basket_margin_fallback(
        legs: List[Dict[str, Any]],
        source: str = "analytical_estimator",
    ) -> Dict[str, Any]:
        """
        Deterministic fallback estimator for multi-leg equity/F&O baskets when a broker
        margin endpoint is unavailable or running in Paper Sandbox.
        Long options require premium; short legs require exposure/SPAN proxy minus hedge credit.
        """
        initial_total = 0.0
        buy_protection = 0.0
        sell_gross = 0.0
        leg_margins: List[Dict[str, Any]] = []

        for leg in legs or []:
            qty = max(1, int(leg.get("quantity") or 1))
            px = max(0.0, float(leg.get("price") or leg.get("premium") or 0.0))
            strike = float(leg.get("strike") or 0.0)
            is_opt = bool(leg.get("option_type")) or str(leg.get("exchange") or "").upper() in ("NFO", "BFO")
            act = str(leg.get("action") or "BUY").upper()
            if act == "BUY":
                m = round(px * qty, 2)
                buy_protection += (strike * qty * 0.08) if is_opt and strike > 0 else m * 0.25
            else:
                notional = (strike if strike > 0 else px) * qty
                m = round((notional * 0.14) if is_opt else (notional * 0.22), 2)
                sell_gross += m
            initial_total += m
            leg_margins.append({
                "symbol": leg.get("symbol"),
                "action": act,
                "estimated_margin_inr": round(m, 2),
            })

        hedge_credit = min(sell_gross * 0.55, buy_protection) if (sell_gross > 0 and buy_protection > 0) else 0.0
        final_total = round(max(0.0, initial_total - hedge_credit), 2)
        return {
            "status": "success",
            "source": source,
            "initial_margin_inr": round(initial_total, 2),
            "final_margin_inr": final_total,
            "hedge_benefit_inr": round(max(0.0, initial_total - final_total), 2),
            "leg_margins": leg_margins,
        }

    def calculate_basket_margin(
        self,
        decrypted_creds: Dict[str, str],
        legs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Computes combined SPAN + Exposure margin for a multi-leg basket."""
        return self._estimate_basket_margin_fallback(legs, source=f"{self.broker_id}_estimator")
