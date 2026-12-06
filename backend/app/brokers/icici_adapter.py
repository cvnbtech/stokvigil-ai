import logging
import urllib.parse
from datetime import date
from typing import Dict, Any, List, Optional
from app.config import settings
from app.brokers.base import BaseBrokerAdapter
from app.engine.portfolio_sync import fetch_user_portfolio

logger = logging.getLogger("stokvigil.brokers.icici")


class IciciBrokerAdapter(BaseBrokerAdapter):
    """
    ICICI Direct Breeze Connect Broker Adapter.
    Implements institutional Master App Publisher model:
    - End users connect directly using their official ICICI Direct User ID & OTP.
    - Institutional Master App Key & Secret Key are securely managed server-side.
    """
    broker_id: str = "icici"
    display_name: str = "ICICI Direct"
    is_active: bool = True
    auth_type: str = "session_token"

    def get_login_url(self, redirect_uri: Optional[str] = None) -> str:
        master_key = (settings.ICICI_MASTER_APP_KEY or "").strip()
        if not master_key:
            logger.warning(
                "ICICI_MASTER_APP_KEY is unconfigured on the server. "
                "Login URL will be generated without an api_key parameter."
            )
        encoded_key = urllib.parse.quote(master_key)
        return f"https://api.icicidirect.com/apiuser/login?api_key={encoded_key}"

    def save_credentials(
        self,
        db: Any,
        vault: Any,
        user_id: str,
        session_token: str,
        **kwargs
    ) -> Dict[str, Any]:
        clean_tok = session_token.strip()
        if "apisession=" in clean_tok:
            clean_tok = clean_tok.split("apisession=")[1].split("&")[0]
        clean_tok = urllib.parse.unquote(clean_tok).strip()

        # Pure Master App Publisher Model:
        # Developer keys (ICICI_MASTER_APP_KEY, ICICI_MASTER_SECRET_KEY) reside server-side.
        # The database stores strictly the user's daily encrypted session token.
        encrypted_session_token = vault.encrypt(clean_tok)
        today_str = str(date.today())

        payload = {
            "user_id": user_id,
            "encrypted_app_key": None,
            "encrypted_secret_key": None,
            "encrypted_session_token": encrypted_session_token,
            "token_date": today_str,
            "updated_at": "now()"
        }

        try:
            db.table("user_credentials").upsert(payload, on_conflict="user_id").execute()
        except Exception as e:
            err_str = str(e).lower()
            if "not-null" in err_str or "violates not-null" in err_str:
                from app.auth import mask_id
                logger.warning(
                    f"Legacy NOT NULL constraint detected on user_credentials for user {mask_id(user_id)}. "
                    "Populating encrypted master keys for backward compatibility until migration 20260919 is run."
                )
                app_key = str(settings.ICICI_MASTER_APP_KEY or "").strip()
                secret_key = str(settings.ICICI_MASTER_SECRET_KEY or "").strip()
                payload["encrypted_app_key"] = vault.encrypt(app_key)
                payload["encrypted_secret_key"] = vault.encrypt(secret_key)
                db.table("user_credentials").upsert(payload, on_conflict="user_id").execute()
            else:
                from app.auth import mask_id
                logger.error(f"Error upserting credentials for user {mask_id(user_id)}: {e}")
                db.table("user_credentials").update(payload).eq("user_id", user_id).execute()

        return {
            "status": "success",
            "message": "ICICI Breeze Session Token saved & encrypted successfully.",
            "token_date": today_str,
            "broker": self.broker_id
        }

    def fetch_holdings(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        # Master App Publisher Model: server-configured master credentials take precedence over stale legacy keys
        app_key = (settings.ICICI_MASTER_APP_KEY or decrypted_creds.get("app_key") or "").strip().strip('"').strip("'")
        secret_key = (settings.ICICI_MASTER_SECRET_KEY or decrypted_creds.get("secret_key") or "").strip().strip('"').strip("'")
        session_token = (decrypted_creds.get("session_token") or "").strip().strip('"').strip("'")

        if not app_key or not secret_key or not session_token:
            logger.warning("Missing ICICI credentials for portfolio fetch.")
            return []

        return fetch_user_portfolio(app_key, secret_key, session_token)

    def place_order(
        self,
        decrypted_creds: Dict[str, str],
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        req_ot = str(order_params.get("order_type", "limit")).upper()
        if req_ot in ["SL-M", "STOPLOSS_MARKET", "STOP_LOSS_MARKET"]:
            raise ValueError("SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are prohibited. Use SL-L.")

        app_key = (settings.ICICI_MASTER_APP_KEY or decrypted_creds.get("app_key") or "").strip().strip('"').strip("'")
        secret_key = (settings.ICICI_MASTER_SECRET_KEY or decrypted_creds.get("secret_key") or "").strip().strip('"').strip("'")
        session_token = (decrypted_creds.get("session_token") or "").strip().strip('"').strip("'")

        from breeze_connect import BreezeConnect
        breeze = BreezeConnect(api_key=app_key)
        breeze.generate_session(api_secret=secret_key, session_token=session_token)

        place_kwargs: Dict[str, Any] = {
            "stock_code": order_params["stock_code"],
            "exchange_code": order_params["exchange_code"],
            "product": order_params["product"],
            "action": order_params["action"],
            "order_type": order_params["order_type"],
            "stoploss": str(order_params.get("stoploss", "0")),
            "quantity": str(order_params["quantity"]),
            "price": str(order_params.get("price", "0")),
            "validity": order_params.get("validity", "day"),
        }
        if order_params.get("expiry"):
            place_kwargs["expiry_date"] = str(order_params["expiry"])
        if order_params.get("strike"):
            place_kwargs["strike_price"] = str(order_params["strike"])
        if order_params.get("option_type"):
            opt_u = str(order_params["option_type"]).upper()
            place_kwargs["right"] = "call" if opt_u == "CE" else ("put" if opt_u == "PE" else opt_u.lower())
            if str(order_params.get("product", "")).lower() in ("cash", "margin"):
                place_kwargs["product"] = "options"

        order_res = breeze.place_order(**place_kwargs)
        return order_res

    def start_ticker_stream(
        self,
        decrypted_creds: Dict[str, str],
        symbols: List[str],
        on_tick_callback: Any
    ) -> bool:
        """
        Initializes persistent WebSocket stream via ICICI Breeze Connect (breeze.ws_connect()).
        Binds incoming real-time ticks to on_tick_callback.
        """
        app_key = (settings.ICICI_MASTER_APP_KEY or decrypted_creds.get("app_key") or "").strip().strip('"').strip("'")
        secret_key = (settings.ICICI_MASTER_SECRET_KEY or decrypted_creds.get("secret_key") or "").strip().strip('"').strip("'")
        session_token = (decrypted_creds.get("session_token") or "").strip().strip('"').strip("'")

        if not app_key or not secret_key or not session_token:
            logger.warning("Cannot start ICICI WebSocket stream: Incomplete broker credentials.")
            return False

        try:
            from breeze_connect import BreezeConnect
            breeze = BreezeConnect(api_key=app_key)
            breeze.generate_session(api_secret=secret_key, session_token=session_token)

            if not getattr(breeze, "session_key", None):
                logger.warning("ICICI Breeze session generation failed for WebSocket ticker stream.")
                return False

            breeze.on_ticks = on_tick_callback
            breeze.ws_connect()
            self._breeze_ws = breeze
            self._subscribed_codes = set()
            logger.info("✅ ICICI Breeze WebSocket successfully connected.")

            if symbols:
                self.subscribe_symbols(symbols)
            return True
        except Exception as e:
            logger.error(f"Error starting ICICI Breeze WebSocket ticker stream: {e}")
            self._breeze_ws = None
            return False

    def subscribe_symbols(self, symbols: List[str]) -> bool:
        """
        Subscribes a list of symbols to the active ICICI Breeze WebSocket feed.
        """
        breeze = getattr(self, "_breeze_ws", None)
        if not breeze:
            logger.debug("Cannot subscribe symbols: ICICI Breeze WebSocket is not active.")
            return False

        if not hasattr(self, "_subscribed_codes"):
            self._subscribed_codes = set()

        subscribed_count = 0
        for raw_sym in symbols:
            if not raw_sym:
                continue
            clean_sym = str(raw_sym).replace(".NS", "").replace(".BO", "").strip().upper()
            is_bse = str(raw_sym).endswith(".BO") or (clean_sym.isdigit() and len(clean_sym) == 6)
            exchange = "BSE" if is_bse else "NSE"
            code_key = f"{exchange}:{clean_sym}"

            if code_key in self._subscribed_codes:
                continue

            try:
                breeze.subscribe_feeds(
                    exchange_code=exchange,
                    stock_code=clean_sym,
                    product_type="cash"
                )
                self._subscribed_codes.add(code_key)
                subscribed_count += 1
            except Exception as sub_err:
                logger.warning(f"Error subscribing ICICI Breeze feed for {code_key}: {sub_err}")

        if subscribed_count > 0:
            logger.info(f"Subscribed {subscribed_count} new symbols to ICICI Breeze WebSocket.")
        return True

    def stop_ticker_stream(self) -> None:
        """
        Gracefully disconnects ICICI Breeze WebSocket ticker feed.
        """
        breeze = getattr(self, "_breeze_ws", None)
        if breeze:
            try:
                breeze.ws_disconnect()
                logger.info("ICICI Breeze WebSocket successfully disconnected.")
            except Exception as e:
                logger.debug(f"Note on ICICI Breeze ws_disconnect: {e}")
            finally:
                self._breeze_ws = None
                self._subscribed_codes = set()

    def _init_breeze(self, decrypted_creds: Dict[str, str]):
        app_key = (settings.ICICI_MASTER_APP_KEY or decrypted_creds.get("app_key") or "").strip().strip('"').strip("'")
        secret_key = (settings.ICICI_MASTER_SECRET_KEY or decrypted_creds.get("secret_key") or "").strip().strip('"').strip("'")
        session_token = (decrypted_creds.get("session_token") or "").strip().strip('"').strip("'")
        if not app_key or not secret_key or not session_token:
            return None
        from breeze_connect import BreezeConnect
        breeze = BreezeConnect(api_key=app_key)
        breeze.generate_session(api_secret=secret_key, session_token=session_token)
        return breeze

    def get_order_status(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        try:
            breeze = self._init_breeze(decrypted_creds)
            if not breeze:
                return {"status": "error", "message": "Missing ICICI credentials."}
            res = breeze.get_order_detail(exchange_code=exchange_code, order_id=broker_order_id)
            return {"status": "success", "broker": self.broker_id, "raw_response": res}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def fetch_order_book(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        try:
            breeze = self._init_breeze(decrypted_creds)
            if not breeze:
                return []
            today_iso = date.today().strftime("%Y-%m-%dT00:00:00.000Z")
            merged: List[Dict[str, Any]] = []
            seen_ids = set()
            for exch in ("NSE", "BSE", "NFO"):
                try:
                    res = breeze.get_order_list(exchange_code=exch, from_date=today_iso, to_date=today_iso)
                    rows = res.get("Success", []) if isinstance(res, dict) else []
                    if isinstance(rows, list):
                        for r in rows:
                            oid = str(r.get("order_id") or r.get("orderId") or "")
                            if not oid or oid not in seen_ids:
                                if oid:
                                    seen_ids.add(oid)
                                merged.append(r)
                except Exception:
                    continue
            return merged
        except Exception as e:
            logger.debug(f"ICICI order book fetch note: {e}")
            return []

    def modify_order(
        self,
        decrypted_creds: Dict[str, str],
        broker_order_id: str,
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        req_ot = str(order_params.get("order_type", "limit")).upper()
        if req_ot in ["SL-M", "STOPLOSS_MARKET", "STOP_LOSS_MARKET"]:
            raise ValueError("SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are prohibited. Use SL-L.")
        try:
            breeze = self._init_breeze(decrypted_creds)
            if not breeze:
                return {"status": "error", "message": "Missing ICICI credentials."}
            res = breeze.modify_order(
                order_id=broker_order_id,
                exchange_code=order_params.get("exchange_code", "NSE"),
                order_type=order_params.get("order_type", "stoploss"),
                stoploss=str(order_params.get("stoploss", "0")),
                quantity=str(order_params.get("quantity", "1")),
                price=str(order_params.get("price", "0")),
                validity=order_params.get("validity", "day"),
            )
            if isinstance(res, dict) and (res.get("Error") or res.get("Status") not in (None, 200, "200")):
                return {
                    "status": "error",
                    "broker": self.broker_id,
                    "order_id": broker_order_id,
                    "message": res.get("Error") or f"Modify rejected with status {res.get('Status')}",
                    "raw_response": res,
                }
            return {"status": "success", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": res}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def cancel_order(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        try:
            breeze = self._init_breeze(decrypted_creds)
            if not breeze:
                return {"status": "error", "message": "Missing ICICI credentials."}
            res = breeze.cancel_order(exchange_code=exchange_code, order_id=broker_order_id)
            if isinstance(res, dict) and (res.get("Error") or res.get("Status") not in (None, 200, "200")):
                return {
                    "status": "error",
                    "broker": self.broker_id,
                    "order_id": broker_order_id,
                    "message": res.get("Error") or f"Cancel rejected with status {res.get('Status')}",
                    "raw_response": res,
                }
            return {"status": "success", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": res}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def fetch_quote_depth(self, decrypted_creds: Dict[str, str], symbol: str, exchange: str = "NSE") -> Optional[Dict[str, Any]]:
        try:
            breeze = self._init_breeze(decrypted_creds)
            if not breeze:
                return None
            clean_s = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
            res = breeze.get_quotes(stock_code=clean_s, exchange_code=exchange.upper(), product_type="cash")
            rows = res.get("Success", []) if isinstance(res, dict) else []
            if not rows or not isinstance(rows, list):
                return None
            q = rows[0]
            ltp = float(q.get("ltp") or 0.0)
            if ltp <= 0:
                return None
            best_bid = float(q.get("best_bid_price") or 0.0)
            best_ask = float(q.get("best_offer_price") or q.get("best_ask_price") or 0.0)
            best_bid_qty = int(float(q.get("best_bid_quantity") or 0))
            best_ask_qty = int(float(q.get("best_offer_quantity") or q.get("best_ask_quantity") or 0))
            vol = float(q.get("total_quantity_traded") or 0.0)
            spread_pct = round(((best_ask - best_bid) / ltp) * 100.0, 3) if (best_bid > 0 and best_ask > 0 and best_ask >= best_bid) else None
            return {
                "symbol": clean_s,
                "exchange": exchange.upper(),
                "price": round(ltp, 2),
                "day_high": float(q.get("high") or ltp),
                "day_low": float(q.get("low") or ltp),
                "prev_close": float(q.get("previous_close") or ltp),
                "volume": int(vol),
                "turnover_cr": round((ltp * vol) / 1e7, 2) if vol > 0 else None,
                "best_bid": best_bid if best_bid > 0 else None,
                "best_ask": best_ask if best_ask > 0 else None,
                "bid_ask_spread_pct": spread_pct,
                "bids": [{"price": best_bid, "quantity": best_bid_qty, "orders": 1}] if best_bid > 0 else [],
                "asks": [{"price": best_ask, "quantity": best_ask_qty, "orders": 1}] if best_ask > 0 else [],
                "depth_source": "ICICI_BREEZE_L1",
            }
        except Exception as e:
            logger.debug(f"ICICI quote depth note for {symbol}: {e}")
            return None

    def fetch_funds(self, decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        try:
            breeze = self._init_breeze(decrypted_creds)
            if not breeze:
                return {"status": "error", "available_cash_inr": None}
            res = breeze.get_funds()
            data = res.get("Success", {}) if isinstance(res, dict) else {}
            if isinstance(data, list) and data:
                data = data[0]
            if isinstance(data, dict):
                cash = float(data.get("total_bank_balance") or data.get("allocated_equity") or data.get("unallocated_balance") or 0.0)
                return {"status": "success", "available_cash_inr": round(cash, 2), "raw_response": data}
        except Exception as e:
            logger.debug(f"ICICI fetch_funds note: {e}")
        return {"status": "error", "available_cash_inr": None}

    def calculate_basket_margin(
        self,
        decrypted_creds: Dict[str, str],
        legs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        return self._estimate_basket_margin_fallback(legs, source="icici_estimator")
