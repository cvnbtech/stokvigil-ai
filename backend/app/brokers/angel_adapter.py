import json
import logging
import struct
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Callable

import httpx

from app.brokers.base import BaseBrokerAdapter
from app.brokers.http_pool import get_broker_http_client

logger = logging.getLogger("stokvigil.brokers.angelone")
_IST = timezone(timedelta(hours=5, minutes=30))


class AngelBrokerAdapter(BaseBrokerAdapter):
    """
    Angel One SmartAPI Broker Adapter.
    Uses persistent HTTP/2 httpx connection pooling and supports SmartWebSocket v2 streaming.
    """
    broker_id: str = "angelone"
    display_name: str = "Angel One"
    is_active: bool = True
    auth_type: str = "totp"

    BASE_URL: str = "https://apiconnect.angelbroking.com"
    WS_URL: str = "wss://smartapisocket.angelone.in/smart-stream"

    def __init__(self) -> None:
        self._ws_active: bool = False
        self._ws_stop_event = threading.Event()
        self._ws_thread: Optional[threading.Thread] = None
        self._on_tick_cb: Optional[Callable[[Any], None]] = None
        self._subscribed_symbols: List[str] = []
        self._active_ws: Any = None
        self._ws_creds: Dict[str, str] = {}
        self._token_to_sym: Dict[str, str] = {}

    def get_login_url(self, redirect_uri: Optional[str] = None) -> str:
        return "https://smartapi.angelbroking.com/publisher-login"

    def save_credentials(
        self,
        db: Any,
        vault: Any,
        user_id: str,
        session_token: str,
        **kwargs
    ) -> Dict[str, Any]:
        clean_token = session_token.strip()
        client_code = str(kwargs.get("client_code") or kwargs.get("client_id") or "").strip()
        api_key = str(kwargs.get("api_key") or "").strip()
        feed_token = str(kwargs.get("feed_token") or "").strip()
        today_str = str(datetime.now(_IST).date())

        encrypted_token = vault.encrypt(clean_token)
        fields_present = [x for x in (client_code, api_key, feed_token) if x]
        if len(fields_present) > 1 or feed_token:
            bundle = json.dumps({
                "client_code": client_code,
                "api_key": api_key,
                "feed_token": feed_token,
            })
            encrypted_app = vault.encrypt(bundle)
        elif client_code or api_key:
            encrypted_app = vault.encrypt(client_code or api_key)
        else:
            encrypted_app = None

        payload = {
            "user_id": user_id,
            "broker_id": self.broker_id,
            "encrypted_session_token": encrypted_token,
            "encrypted_app_key": encrypted_app,
            "token_date": today_str,
            "updated_at": "now()"
        }

        try:
            db.table("user_credentials").upsert(payload, on_conflict="user_id").execute()
        except Exception as e:
            from app.auth import mask_id
            logger.warning(f"Note on upserting Angel One credentials for user {mask_id(user_id)}: {e}")
            db.table("user_credentials").update(payload).eq("user_id", user_id).execute()

        return {
            "status": "success",
            "message": "Angel One SmartAPI Token saved & encrypted successfully.",
            "token_date": today_str,
            "broker": self.broker_id
        }

    def _angel_headers(self, decrypted_creds: Dict[str, str]) -> Dict[str, str]:
        jwt_token = (decrypted_creds.get("session_token") or decrypted_creds.get("jwt_token") or "").strip()
        api_key = (decrypted_creds.get("api_key") or decrypted_creds.get("app_key") or "").strip()
        return {
            "Authorization": f"Bearer {jwt_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": "127.0.0.1",
            "X-ClientPublicIP": "127.0.0.1",
            "X-MACAddress": "MAC",
            "X-PrivateKey": api_key or "smartapi_default",
        }

    def fetch_holdings(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        headers = self._angel_headers(decrypted_creds)
        if headers["Authorization"] == "Bearer ":
            logger.warning("Missing Angel One JWT token for holdings fetch.")
            return []

        url = f"{self.BASE_URL}/rest/secure/angelbroking/portfolio/v1/getAllHolding"
        try:
            client = get_broker_http_client()
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                raw_data = resp.json()
                holdings_list = []
                if isinstance(raw_data, dict):
                    data_field = raw_data.get("data")
                    if isinstance(data_field, dict):
                        holdings_list = data_field.get("holdings", [])
                    elif isinstance(data_field, list):
                        holdings_list = data_field
                elif isinstance(raw_data, list):
                    holdings_list = raw_data

                normalized: List[Dict[str, Any]] = []
                for h in holdings_list:
                    sym = str(h.get("tradingsymbol") or h.get("symbolname") or "").strip().upper()
                    if not sym:
                        continue
                    clean_s = sym.replace("-EQ", "").replace(".NS", "").replace(".BO", "").strip().upper()
                    exch = str(h.get("exchange", "NSE")).upper()
                    exch = "BSE" if ("BSE" in exch or clean_s.isdigit()) else "NSE"

                    qty = float(h.get("totalholdingqty") or h.get("quantity") or 0.0)
                    avg_p = float(h.get("averageprice") or h.get("avgprice") or 0.0)
                    curr_p = float(h.get("ltp") or h.get("close") or 0.0)
                    curr_val = qty * curr_p
                    pnl = qty * (curr_p - avg_p) if avg_p > 0 else float(h.get("profitandloss", 0.0))
                    pnl_pct = round(((curr_p - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else float(h.get("pnlpercentage", 0.0))

                    normalized.append({
                        "symbol": clean_s,
                        "clean_symbol": clean_s,
                        "stock_code": clean_s,
                        "exchange": exch,
                        "quantity": qty,
                        "average_price": avg_p,
                        "current_price": curr_p,
                        "current_value": curr_val,
                        "pnl": round(pnl, 2),
                        "pnl_percent": pnl_pct,
                        "broker": self.broker_id
                    })
                return normalized
        except Exception as e:
            logger.error(f"Error fetching Angel One holdings: {e}")
        return []

    def place_order(
        self,
        decrypted_creds: Dict[str, str],
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        headers = self._angel_headers(decrypted_creds)
        if headers["Authorization"] == "Bearer ":
            return {"status": "error", "message": "Missing Angel One JWT token."}

        req_order_type = str(order_params.get("order_type", "LIMIT")).upper()
        if req_order_type in ["SL-M", "STOP_LOSS_MARKET", "STOPLOSS_MARKET"]:
            raise ValueError(
                "SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are banned by SEBI on equity & options. "
                "You must specify a Limit Price using STOPLOSS_LIMIT."
            )

        angel_order_type = "LIMIT"
        if req_order_type in ["STOP_LOSS", "SL", "SL-L", "STOPLOSS", "STOPLOSS_LIMIT"]:
            angel_order_type = "STOPLOSS_LIMIT"
        elif req_order_type == "MARKET":
            angel_order_type = "MARKET"

        action = str(order_params.get("action", "BUY")).upper()
        trans_type = "BUY" if action == "BUY" else "SELL"
        exch_code = str(order_params.get("exchange_code", "NSE")).upper()
        prod = str(order_params.get("product", "cash")).lower()
        if exch_code in ("NFO", "BFO", "MCX", "CDS"):
            product_type = "INTRADAY" if prod in ["intraday", "mis", "margin"] else "CARRYFORWARD"
        else:
            product_type = "INTRADAY" if prod in ["intraday", "mis", "margin"] else "DELIVERY"

        trading_sym = str(order_params.get("stock_code", ""))
        sym_tok = str(order_params.get("symbol_token") or "").strip()
        if not sym_tok:
            try:
                from app.engine.security_master import resolve_angel_symbol_token
                resolved = resolve_angel_symbol_token(
                    trading_sym,
                    exchange=exch_code,
                    expiry=order_params.get("expiry"),
                    strike=order_params.get("strike"),
                    option_type=order_params.get("option_type"),
                )
                if resolved:
                    sym_tok = resolved.get("token", "")
                    trading_sym = resolved.get("symbol", trading_sym)
            except Exception:
                pass

        angel_payload = {
            "variety": "NORMAL",
            "tradingsymbol": trading_sym,
            "symboltoken": sym_tok,
            "transactiontype": trans_type,
            "exchange": exch_code,
            "ordertype": angel_order_type,
            "producttype": product_type,
            "duration": "DAY",
            "price": str(order_params.get("price", "0")),
            "triggerprice": str(order_params.get("stoploss", "0")),
            "quantity": str(int(order_params.get("quantity", 1)))
        }

        try:
            client = get_broker_http_client()
            resp = client.post(
                f"{self.BASE_URL}/rest/secure/angelbroking/order/v1/placeOrder",
                json=angel_payload,
                headers=headers,
            )
            resp.raise_for_status()
            resp_json = resp.json()
            return {
                "status": "success" if resp_json.get("status") else "error",
                "broker": self.broker_id,
                "order_id": resp_json.get("data", {}).get("orderid"),
                "message": resp_json.get("message", "Order submitted"),
                "raw_response": resp_json
            }
        except httpx.HTTPStatusError as http_err:
            err_body = http_err.response.text if http_err.response is not None else str(http_err)
            logger.error(f"Angel One order placement HTTP error {http_err.response.status_code}: {err_body}")
            return {
                "status": "error",
                "broker": self.broker_id,
                "error_code": http_err.response.status_code,
                "message": err_body
            }
        except Exception as e:
            logger.error(f"Angel One order placement failed: {e}")
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def fetch_order_book(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        headers = self._angel_headers(decrypted_creds)
        if headers["Authorization"] == "Bearer ":
            return []
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/rest/secure/angelbroking/order/v1/getOrderBook", headers=headers)
            resp.raise_for_status()
            data = resp.json()
            rows = data.get("data", []) if isinstance(data, dict) else []
            return rows if isinstance(rows, list) else []
        except Exception as e:
            logger.debug(f"Angel One order book note: {e}")
            return []

    def modify_order(
        self,
        decrypted_creds: Dict[str, str],
        broker_order_id: str,
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        req_ot = str(order_params.get("order_type", "LIMIT")).upper()
        if req_ot in ["SL-M", "STOP_LOSS_MARKET", "STOPLOSS_MARKET"]:
            raise ValueError("SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are banned by SEBI.")
        headers = self._angel_headers(decrypted_creds)
        if headers["Authorization"] == "Bearer ":
            return {"status": "error", "message": "Missing Angel One JWT token."}
        angel_ot = "STOPLOSS_LIMIT" if req_ot in ["STOP_LOSS", "SL", "SL-L", "STOPLOSS", "STOPLOSS_LIMIT"] else "LIMIT"
        exch_code = str(order_params.get("exchange_code", "NSE")).upper()
        prod_raw = str(order_params.get("product", "cash")).lower()
        if exch_code in ("NFO", "BFO", "MCX", "CDS"):
            angel_prod = "INTRADAY" if prod_raw in ["intraday", "mis", "margin"] else "CARRYFORWARD"
        else:
            angel_prod = "INTRADAY" if prod_raw in ["intraday", "mis", "margin"] else "DELIVERY"

        trading_sym = str(order_params.get("stock_code", ""))
        sym_tok = str(order_params.get("symbol_token") or "").strip()
        if not sym_tok and trading_sym:
            try:
                from app.engine.security_master import resolve_angel_symbol_token
                resolved = resolve_angel_symbol_token(trading_sym, exchange=exch_code)
                if resolved:
                    sym_tok = str(resolved.get("token") or "")
                    trading_sym = str(resolved.get("symbol") or trading_sym)
            except Exception:
                pass

        payload = {
            "variety": "NORMAL",
            "orderid": broker_order_id,
            "ordertype": angel_ot,
            "producttype": angel_prod,
            "duration": "DAY",
            "price": str(order_params.get("price", "0")),
            "triggerprice": str(order_params.get("stoploss", "0")),
            "quantity": str(int(order_params.get("quantity", 1))),
            "tradingsymbol": trading_sym,
            "symboltoken": sym_tok,
            "exchange": exch_code,
        }
        try:
            client = get_broker_http_client()
            resp = client.post(
                f"{self.BASE_URL}/rest/secure/angelbroking/order/v1/modifyOrder",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            return {"status": "success" if data.get("status") else "error", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": data}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def cancel_order(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        headers = self._angel_headers(decrypted_creds)
        if headers["Authorization"] == "Bearer ":
            return {"status": "error", "message": "Missing Angel One JWT token."}
        payload = {"variety": "NORMAL", "orderid": broker_order_id}
        try:
            client = get_broker_http_client()
            resp = client.post(
                f"{self.BASE_URL}/rest/secure/angelbroking/order/v1/cancelOrder",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            return {"status": "success" if data.get("status") else "error", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": data}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def _resolve_token(self, clean_sym: str, exch: str, decrypted_creds: Dict[str, str]) -> str:
        explicit = str(decrypted_creds.get("symbol_token") or "").strip()
        if explicit:
            self._token_to_sym[explicit] = clean_sym
            return explicit
        try:
            from app.engine.security_master import resolve_angel_symbol_token
            resolved = resolve_angel_symbol_token(clean_sym, exchange=exch)
            if resolved and resolved.get("token"):
                tok = str(resolved["token"])
                self._token_to_sym[tok] = clean_sym
                return tok
        except Exception:
            pass
        return clean_sym

    def fetch_quote_depth(
        self,
        decrypted_creds: Dict[str, str],
        symbol: str,
        exchange: str = "NSE",
    ) -> Optional[Dict[str, Any]]:
        """Fetches L1 + 5-level DOM depth from Angel SmartAPI /market/v1/quote."""
        headers = self._angel_headers(decrypted_creds)
        if headers["Authorization"] == "Bearer ":
            return None
        clean_s = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
        exch_u = exchange.upper()
        tok = self._resolve_token(clean_s, exch_u, decrypted_creds)
        payload = {"mode": "FULL", "exchangeTokens": {exch_u: [tok]}}
        try:
            client = get_broker_http_client()
            resp = client.post(
                f"{self.BASE_URL}/rest/secure/angelbroking/market/v1/quote/",
                json=payload,
                headers=headers,
            )
            if resp.status_code != 200:
                return None
            body = resp.json()
            fetched = ((body.get("data") or {}).get("fetched") or [])
            if not fetched:
                return None
            q = fetched[0]
            ltp = float(q.get("ltp") or 0.0)
            if ltp <= 0:
                return None
            depth = q.get("depth") or {}
            bids = [
                {
                    "price": round(float(lvl.get("price") or 0.0), 2),
                    "quantity": int(lvl.get("quantity") or 0),
                    "orders": int(lvl.get("orders") or 0),
                }
                for lvl in (depth.get("buy") or [])[:5]
                if float(lvl.get("price") or 0.0) > 0
            ]
            asks = [
                {
                    "price": round(float(lvl.get("price") or 0.0), 2),
                    "quantity": int(lvl.get("quantity") or 0),
                    "orders": int(lvl.get("orders") or 0),
                }
                for lvl in (depth.get("sell") or [])[:5]
                if float(lvl.get("price") or 0.0) > 0
            ]
            best_bid = bids[0]["price"] if bids else None
            best_ask = asks[0]["price"] if asks else None
            spread_pct = round(((best_ask - best_bid) / ltp) * 100.0, 3) if (best_bid and best_ask and best_ask >= best_bid) else None
            vol = int(q.get("tradeVolume") or 0)
            return {
                "symbol": clean_s,
                "exchange": exch_u,
                "price": round(ltp, 2),
                "day_high": float(q.get("high") or ltp),
                "day_low": float(q.get("low") or ltp),
                "prev_close": float(q.get("close") or ltp),
                "volume": vol,
                "turnover_cr": round((ltp * vol) / 1e7, 2) if vol > 0 else None,
                "best_bid": best_bid,
                "best_ask": best_ask,
                "bid_ask_spread_pct": spread_pct,
                "bids": bids,
                "asks": asks,
                "depth_source": "ANGEL_SMARTAPI_L2",
            }
        except Exception as e:
            logger.debug(f"Angel One quote depth note for {symbol}: {e}")
            return None

    def _parse_angel_binary_packet(self, payload: bytes) -> Optional[Dict[str, Any]]:
        """Decodes Angel SmartWebSocket v2 little-endian binary tick packets (Mode 1/2/3)."""
        if not isinstance(payload, (bytes, bytearray)) or len(payload) < 51:
            return None
        try:
            token_raw = payload[2:27].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
            raw_ltp = struct.unpack("<q", payload[43:51])[0]
            if not token_raw or raw_ltp <= 0:
                return None
            ltp_val = round(raw_ltp / 100.0, 2)
            sym = self._token_to_sym.get(token_raw, token_raw)
            tick: Dict[str, Any] = {"stock_code": sym, "last": ltp_val}
            if len(payload) >= 123:
                vol = struct.unpack("<q", payload[67:75])[0]
                high = struct.unpack("<q", payload[99:107])[0]
                low = struct.unpack("<q", payload[107:115])[0]
                tick["volume"] = max(0, int(vol))
                if high > 0:
                    tick["high"] = round(high / 100.0, 2)
                if low > 0:
                    tick["low"] = round(low / 100.0, 2)
            return tick
        except Exception:
            return None

    @staticmethod
    def _parse_angel_ws_packet(raw_packet: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Normalizes SmartWebSocket v2 decoded JSON payload into StokVigil tick format."""
        if not isinstance(raw_packet, dict):
            return None
        sym = str(raw_packet.get("trading_symbol") or raw_packet.get("symbol") or raw_packet.get("token") or "").strip().upper().replace("-EQ", "")
        raw_ltp = raw_packet.get("last_traded_price") or raw_packet.get("ltp")
        if not sym or raw_ltp is None:
            return None
        # SmartWebSocket v2 encodes paise * 100 when integer
        ltp_val = float(raw_ltp) / 100.0 if isinstance(raw_ltp, int) else float(raw_ltp)
        return {
            "stock_code": sym,
            "last": round(ltp_val, 2),
            "high": float(raw_packet.get("high_price_of_the_day") or ltp_val),
            "low": float(raw_packet.get("low_price_of_the_day") or ltp_val),
            "volume": int(raw_packet.get("volume_trade_for_the_day") or 0),
        }

    def _build_angel_sub_msg(self, symbols: List[str], decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        tokens_nse = []
        tokens_bse = []
        for s in symbols[:50]:
            clean = str(s).replace(".NS", "").replace(".BO", "").strip().upper()
            is_bse = str(s).upper().endswith(".BO")
            tok = self._resolve_token(clean, "BSE" if is_bse else "NSE", decrypted_creds)
            if is_bse:
                tokens_bse.append(tok)
            else:
                tokens_nse.append(tok)
        token_list = []
        if tokens_nse:
            token_list.append({"exchangeType": 1, "tokens": tokens_nse})
        if tokens_bse:
            token_list.append({"exchangeType": 3, "tokens": tokens_bse})
        return {
            "correlationID": "stokvigil_smartws",
            "action": 1,
            "params": {"mode": 2, "tokenList": token_list},
        }

    def start_ticker_stream(
        self,
        decrypted_creds: Dict[str, str],
        symbols: List[str],
        on_tick_callback: Callable[[Any], None],
    ) -> bool:
        jwt_token = (decrypted_creds.get("session_token") or decrypted_creds.get("jwt_token") or "").strip()
        api_key = (decrypted_creds.get("api_key") or decrypted_creds.get("app_key") or "").strip()
        client_code = (decrypted_creds.get("client_id") or decrypted_creds.get("client_code") or "").strip()
        feed_token = (decrypted_creds.get("feed_token") or "").strip()
        if not (jwt_token and api_key and client_code and feed_token):
            return False

        self._on_tick_cb = on_tick_callback
        self._subscribed_symbols = list(symbols or [])
        self._ws_creds = dict(decrypted_creds)
        self._ws_stop_event.clear()

        try:
            import websockets.sync.client as ws_sync  # noqa: F401
        except Exception:
            logger.debug("websockets.sync not available; Angel One stream using fallback.")
            return False

        def _runner():
            import websockets.sync.client as ws_client
            ws_headers = {
                "Authorization": f"Bearer {jwt_token}",
                "x-api-key": api_key,
                "x-client-code": client_code,
                "x-feed-token": feed_token,
            }
            try:
                with ws_client.connect(self.WS_URL, additional_headers=ws_headers, open_timeout=5) as ws:
                    self._active_ws = ws
                    self._ws_active = True
                    sub_msg = self._build_angel_sub_msg(self._subscribed_symbols, decrypted_creds)
                    ws.send(json.dumps(sub_msg))
                    while not self._ws_stop_event.is_set():
                        try:
                            msg = ws.recv(timeout=2.0)
                        except TimeoutError:
                            continue
                        if isinstance(msg, (bytes, bytearray)):
                            parsed = self._parse_angel_binary_packet(msg)
                            if parsed and self._on_tick_cb:
                                self._on_tick_cb(parsed)
                        elif isinstance(msg, str) and msg != "pong" and msg.strip():
                            parsed = self._parse_angel_ws_packet(json.loads(msg))
                            if parsed and self._on_tick_cb:
                                self._on_tick_cb(parsed)
            except Exception as e:
                logger.debug(f"Angel SmartWebSocket stream ended: {e}")
            finally:
                self._active_ws = None
                self._ws_active = False

        self._ws_thread = threading.Thread(target=_runner, daemon=True, name="angel-ws-feed")
        self._ws_thread.start()
        self._ws_active = True
        return True

    def subscribe_symbols(self, symbols: List[str]) -> bool:
        added = []
        for s in symbols or []:
            if s not in self._subscribed_symbols:
                self._subscribed_symbols.append(s)
                added.append(s)
        ws = getattr(self, "_active_ws", None)
        if added and ws is not None:
            try:
                ws.send(json.dumps(self._build_angel_sub_msg(added, self._ws_creds)))
                return True
            except Exception as e:
                logger.debug(f"Angel live subscribe note: {e}")
        return bool(added)

    def stop_ticker_stream(self) -> None:
        self._ws_stop_event.set()
        self._ws_active = False

    def fetch_funds(self, decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        headers = self._angel_headers(decrypted_creds)
        if headers.get("Authorization") == "Bearer ":
            return {"status": "error", "available_cash_inr": None}
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/rest/secure/angelbroking/user/v1/getRMS", headers=headers, timeout=6.0)
            if resp.status_code == 200:
                data = (resp.json() or {}).get("data") or {}
                cash = float(data.get("availablecash") or data.get("net") or 0.0)
                return {"status": "success", "available_cash_inr": round(cash, 2), "raw_response": data}
        except Exception as e:
            logger.debug(f"Angel One fetch_funds note: {e}")
        return {"status": "error", "available_cash_inr": None}

    def calculate_basket_margin(
        self,
        decrypted_creds: Dict[str, str],
        legs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        headers = self._angel_headers(decrypted_creds)
        if headers.get("Authorization") == "Bearer " or not legs:
            return self._estimate_basket_margin_fallback(legs, source="angel_estimator")
        try:
            positions = []
            for leg in legs:
                exch = str(leg.get("exchange") or "NFO").upper()
                sym = str(leg.get("symbol") or "").upper()
                tok = self._resolve_token(sym, exch, decrypted_creds)
                positions.append({
                    "exchange": exch,
                    "qty": int(leg.get("quantity") or 1),
                    "price": float(leg.get("price") or 0.0),
                    "productType": "INTRADAY" if str(leg.get("product") or "margin").lower() == "margin" else "DELIVERY",
                    "token": str(tok),
                    "tradeType": str(leg.get("action") or "BUY").upper(),
                })
            client = get_broker_http_client()
            resp = client.post(
                f"{self.BASE_URL}/rest/secure/angelbroking/margin/v1/batch",
                headers=headers,
                json={"positions": positions},
                timeout=6.0,
            )
            if resp.status_code == 200:
                body = resp.json() or {}
                data = body.get("data") or {}
                total_m = float(data.get("totalMarginRequired") or 0.0)
                if total_m > 0:
                    est = self._estimate_basket_margin_fallback(legs, source="angel_batch_api")
                    initial_m = max(total_m, est["initial_margin_inr"])
                    return {
                        "status": "success",
                        "source": "angel_batch_api",
                        "initial_margin_inr": round(initial_m, 2),
                        "final_margin_inr": round(total_m, 2),
                        "hedge_benefit_inr": round(max(0.0, initial_m - total_m), 2),
                        "leg_margins": data.get("marginComponents") or [],
                    }
        except Exception as e:
            logger.debug(f"Angel One calculate_basket_margin note: {e}")
        return self._estimate_basket_margin_fallback(legs, source="angel_estimator")
