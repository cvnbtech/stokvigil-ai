import logging
from typing import Dict, Any, List, Optional
from app.brokers.base import BaseBrokerAdapter
from app.brokers.icici_adapter import IciciBrokerAdapter
from app.brokers.dhan_adapter import DhanBrokerAdapter
from app.brokers.angel_adapter import AngelBrokerAdapter
from app.brokers.zerodha_adapter import ZerodhaBrokerAdapter

logger = logging.getLogger("stokvigil.brokers.registry")


class BrokerRegistry:
    """
    Central Registry for Broker Adapters.
    Provides dynamic broker discovery and instantiation.
    Supports ICICI Direct, Dhan HQ, Angel One SmartAPI, Zerodha Kite, and extensible adapters.
    """
    def __init__(self):
        self._adapters: Dict[str, BaseBrokerAdapter] = {}
        # Pre-register default active adapters
        self.register_broker(IciciBrokerAdapter())
        self.register_broker(DhanBrokerAdapter())
        self.register_broker(AngelBrokerAdapter())
        self.register_broker(ZerodhaBrokerAdapter())

    def register_broker(self, adapter: BaseBrokerAdapter) -> None:
        self._adapters[adapter.broker_id.lower()] = adapter
        logger.info(f"Registered broker adapter: '{adapter.broker_id}' ({adapter.display_name})")

    def get_broker(self, broker_id: Optional[str] = "icici") -> BaseBrokerAdapter:
        clean_id = str(broker_id or "icici").lower().strip()
        if clean_id in self._adapters:
            return self._adapters[clean_id]
        logger.warning(f"Broker '{clean_id}' not found in registry. Defaulting to 'icici'.")
        return self._adapters["icici"]

    def list_brokers(self) -> List[Dict[str, Any]]:
        """
        Returns catalog of supported brokers for frontend discovery and selection UI.
        """
        descriptions = {
            "icici": "Connect via ICICI Direct User ID & OTP in 10s",
            "dhan": "Connect via Dhan HQ Client ID & 24h Access Token",
            "angelone": "Connect via Angel One SmartAPI TOTP / JWT Token",
            "zerodha": "Connect via Zerodha Kite OAuth2 login",
        }
        catalog = []
        # Active adapters
        for b_id, adapter in self._adapters.items():
            catalog.append({
                "id": adapter.broker_id,
                "name": adapter.display_name,
                "status": "active" if adapter.is_active else "inactive",
                "auth_type": adapter.auth_type,
                "login_url": adapter.get_login_url(),
                "description": descriptions.get(adapter.broker_id.lower(), f"Connect via {adapter.display_name}")
            })

        # Planned / Upcoming broker placeholders for UI badging
        upcoming = [
            {
                "id": "zerodha",
                "name": "Zerodha Kite",
                "status": "coming_soon",
                "auth_type": "oauth",
                "login_url": "",
                "description": "Kite Connect OAuth2 integration"
            },
            {
                "id": "angelone",
                "name": "Angel One",
                "status": "coming_soon",
                "auth_type": "totp",
                "login_url": "",
                "description": "SmartAPI TOTP integration"
            },
            {
                "id": "upstox",
                "name": "Upstox",
                "status": "coming_soon",
                "auth_type": "oauth",
                "login_url": "",
                "description": "Upstox API integration"
            }
        ]

        active_ids = {c["id"] for c in catalog}
        for up in upcoming:
            if up["id"] not in active_ids:
                catalog.append(up)

        return catalog


# Singleton Registry Instance
broker_registry = BrokerRegistry()


def get_broker(broker_id: Optional[str] = "icici") -> BaseBrokerAdapter:
    return broker_registry.get_broker(broker_id)


def list_supported_brokers() -> List[Dict[str, Any]]:
    return broker_registry.list_brokers()


def build_broker_creds_payload(broker_id: str, session_token: str, decrypted_app: str) -> Dict[str, str]:
    """Decodes stored app_key (plain string or Angel JSON bundle) and merges server master keys."""
    import json
    from app.config import settings

    b_low = str(broker_id or "icici").lower()
    raw_app = (decrypted_app or "").strip()
    client_val = raw_app
    app_val = raw_app
    feed_val = ""
    if raw_app.startswith("{") and raw_app.endswith("}"):
        try:
            bundle = json.loads(raw_app)
            if isinstance(bundle, dict):
                client_val = str(bundle.get("client_code") or bundle.get("client_id") or "")
                app_val = str(bundle.get("api_key") or bundle.get("app_key") or "")
                feed_val = str(bundle.get("feed_token") or "")
        except Exception:
            pass

    fallback_app = (
        (settings.ZERODHA_MASTER_API_KEY or "")
        if b_low == "zerodha"
        else ((settings.ANGELONE_MASTER_API_KEY or "") if b_low == "angelone" else (settings.ICICI_MASTER_APP_KEY or ""))
    ).strip().strip('"').strip("'")
    fallback_secret = (
        (settings.ZERODHA_MASTER_API_SECRET or "")
        if b_low == "zerodha"
        else (settings.ICICI_MASTER_SECRET_KEY or "")
    ).strip().strip('"').strip("'")
    eff_app = app_val or fallback_app
    return {
        "app_key": eff_app,
        "api_key": eff_app,
        "secret_key": fallback_secret,
        "session_token": session_token,
        "access_token": session_token,
        "client_id": client_val or eff_app,
        "client_code": client_val or eff_app,
        "feed_token": feed_val,
    }
