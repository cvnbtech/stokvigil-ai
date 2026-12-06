"""
StokVigil AI — Zerodha Kite Connect v3 Broker Adapter.
Uses shared HTTP/2 httpx keep-alive pooling, supports request_token SHA-256 exchange
and direct access_token sessions, SEBI SL-M ban, 5-level DOM depth, live basket
SPAN + Exposure margin calculation, and KiteTicker binary WebSocket streaming.
"""

import hashlib
import json
import logging
import struct
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Callable

from app.brokers.base import BaseBrokerAdapter
from app.brokers.http_pool import get_broker_http_client
from app.config import settings

logger = logging.getLogger("stokvigil.brokers.zerodha")
_IST = timezone(timedelta(hours=5, minutes=30))


class ZerodhaBrokerAdapter(BaseBrokerAdapter):
    """Zerodha Kite Connect v3 Broker Adapter."""

    broker_id: str = "zerodha"
    display_name: str = "Zerodha Kite"
    is_active: bool = True
    auth_type: str = "oauth"

    BASE_URL: str = "https://api.kite.trade"
    WS_URL: str = "wss://ws.kite.trade"

    def __init__(self) -> None:
        self._ws_active: bool = False
        self._ws_stop_event = threading.Event()
        self._ws_thread: Optional[threading.Thread] = None
        self._on_tick_cb: Optional[Callable[[Any], None]] = None
        self._subscribed_symbols: List[str] = []
        self._active_ws: Any = None

    def get_login_url(self, redirect_uri: Optional[str] = None) -> str:
        api_key = (settings.ZERODHA_MASTER_API_KEY or "").strip()
        if api_key:
            return f"https://kite.zerodha.com/connect/login?v=3&api_key={api_key}"
        return "https://kite.zerodha.com/connect/login?v=3"

    @staticmethod
    def compute_session_checksum(api_key: str, request_token: str, api_secret: str) -> str:
        raw = f"{api_key.strip()}{request_token.strip()}{api_secret.strip()}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _auth_headers(self, decrypted_creds: Dict[str, str]) -> tuple[str, Dict[str, str]]:
        access_token = (
            decrypted_creds.get("session_token")
            or decrypted_creds.get("access_token")
            or ""
        ).strip()
        api_key = (
            decrypted_creds.get("api_key")
            or decrypted_creds.get("app_key")
            or settings.ZERODHA_MASTER_API_KEY
            or ""
        ).strip()
        headers = {
            "X-Kite-Version": "3",
            "Authorization": f"token {api_key}:{access_token}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        return access_token, headers

    def save_credentials(
        self,
        db: Any,
        vault: Any,
        user_id: str,
        session_token: str,
        **kwargs,
    ) -> Dict[str, Any]:
        raw_input = session_token.strip()
        explicit_req_token = "request_token=" in raw_input
        clean_token = raw_input
        if explicit_req_token:
            clean_token = raw_input.split("request_token=", 1)[1].split("&", 1)[0].strip()

        api_key = str(
            kwargs.get("api_key")
            or settings.ZERODHA_MASTER_API_KEY
            or ""
        ).strip()
        api_secret = str(
            kwargs.get("secret_key")
            or settings.ZERODHA_MASTER_API_SECRET
            or ""
        ).strip()
        client_id = str(kwargs.get("client_id") or kwargs.get("client_code") or "").strip()

        # If user pasted a Kite request_token and server holds api_secret, exchange via POST /session/token
        if clean_token and api_key and api_secret and kwargs.get("exchange_request_token", True) and len(clean_token) <= 40:
            exchanged = ""
            try:
                checksum = self.compute_session_checksum(api_key, clean_token, api_secret)
                client = get_broker_http_client()
                resp = client.post(
                    f"{self.BASE_URL}/session/token",
                    headers={"X-Kite-Version": "3"},
                    data={
                        "api_key": api_key,
                        "request_token": clean_token,
                        "checksum": checksum,
                    },
                    timeout=8.0,
                )
                if resp.status_code == 200:
                    body = resp.json()
                    exchanged = ((body.get("data") or {}).get("access_token") or "").strip()
                    if exchanged:
                        clean_token = exchanged
                elif explicit_req_token:
                    return {
                        "status": "error",
                        "message": f"Zerodha Kite request_token exchange failed (HTTP {resp.status_code}). Re-authorize OAuth login.",
                        "broker": self.broker_id,
                    }
            except Exception as exc:
                if explicit_req_token:
                    return {
                        "status": "error",
                        "message": f"Zerodha Kite request_token exchange failed: {exc}",
                        "broker": self.broker_id,
                    }
                logger.debug(f"Kite request_token exchange note (using raw token if direct access_token): {exc}")
            if explicit_req_token and not exchanged:
                return {
                    "status": "error",
                    "message": "Zerodha Kite did not return an access_token during session exchange.",
                    "broker": self.broker_id,
                }

        today_str = str(datetime.now(_IST).date())
        encrypted_token = vault.encrypt(clean_token)
        app_ref = api_key or client_id
        encrypted_app = vault.encrypt(app_ref) if app_ref else None

        payload = {
            "user_id": user_id,
            "broker_id": self.broker_id,
            "encrypted_session_token": encrypted_token,
            "encrypted_app_key": encrypted_app,
            "token_date": today_str,
        }
        db.table("user_credentials").upsert(payload, on_conflict="user_id").execute()
        return {
            "status": "success",
            "message": "Zerodha Kite session encrypted and saved securely.",
            "token_date": today_str,
            "broker": self.broker_id,
        }

    def _resolve_symbol_meta(
        self,
        symbol: str,
        exchange: str = "NSE",
        order_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        params = order_params or {}
        clean = str(symbol or "").replace(".NS", "").replace(".BO", "").strip().upper()
        exch = str(exchange or "NSE").strip().upper()
        try:
            from app.engine.security_master import resolve_zerodha_instrument

            inst = resolve_zerodha_instrument(
                clean,
                exchange=exch,
                expiry=params.get("expiry"),
                strike=params.get("strike"),
                option_type=params.get("option_type"),
            )
            if inst:
                return inst
        except Exception:
            pass
        return {"tradingsymbol": clean, "exchange": exch, "instrument_token": ""}

    def fetch_holdings(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return []
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/portfolio/holdings", headers=headers, timeout=8.0)
            if resp.status_code != 200:
                return []
            raw_list = (resp.json() or {}).get("data") or []
            if not isinstance(raw_list, list):
                return []

            holdings: List[Dict[str, Any]] = []
            for h in raw_list:
                qty = int(float(h.get("quantity") or 0) + float(h.get("t1_quantity") or 0))
                if qty <= 0:
                    continue
                avg_px = float(h.get("average_price") or 0.0)
                sym = str(h.get("tradingsymbol") or "").strip().upper()
                if not sym:
                    continue
                holdings.append({
                    "symbol": sym,
                    "stock_code": sym,
                    "isin": h.get("isin"),
                    "quantity": qty,
                    "average_price": round(avg_px, 2),
                })
            return holdings
        except Exception as e:
            logger.error(f"Zerodha fetch_holdings error: {e}")
            return []

    def fetch_funds(self, decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return {"status": "error", "available_cash_inr": None}
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/user/margins/equity", headers=headers, timeout=6.0)
            if resp.status_code != 200:
                return {"status": "error", "available_cash_inr": None}
            data = (resp.json() or {}).get("data") or {}
            avail = data.get("available") or {}
            cash = float(avail.get("live_balance") or avail.get("cash") or data.get("net") or 0.0)
            return {"status": "success", "available_cash_inr": round(cash, 2), "raw_response": data}
        except Exception as e:
            logger.debug(f"Zerodha fetch_funds note: {e}")
            return {"status": "error", "available_cash_inr": None}

    def calculate_basket_margin(
        self,
        decrypted_creds: Dict[str, str],
        legs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token or not legs:
            return self._estimate_basket_margin_fallback(legs, source="zerodha_estimator")

        kite_legs = []
        for leg in legs:
            meta = self._resolve_symbol_meta(
                str(leg.get("symbol") or ""),
                exchange=str(leg.get("exchange") or "NFO"),
                order_params=leg,
            )
            ot_raw = str(leg.get("order_type") or "LIMIT").upper()
            kite_ot = "SL" if ot_raw in ("SL-L", "STOPLOSS_LIMIT", "STOPLOSS", "SL") else ("MARKET" if ot_raw == "MARKET" else "LIMIT")
            kite_prod = "CNC" if str(leg.get("product") or "margin").lower() == "cash" else "NRML"
            kite_legs.append({
                "exchange": meta.get("exchange") or str(leg.get("exchange") or "NFO").upper(),
                "tradingsymbol": meta.get("tradingsymbol") or str(leg.get("symbol") or "").upper(),
                "transaction_type": str(leg.get("action") or "BUY").upper(),
                "variety": "regular",
                "product": kite_prod,
                "order_type": kite_ot,
                "quantity": int(leg.get("quantity") or 1),
                "price": float(leg.get("price") or 0.0),
                "trigger_price": float(leg.get("trigger_price") or 0.0),
            })

        try:
            client = get_broker_http_client()
            json_headers = {**headers, "Content-Type": "application/json"}
            resp = client.post(
                f"{self.BASE_URL}/margins/baskets?consider_positions=true",
                headers=json_headers,
                json=kite_legs,
                timeout=8.0,
            )
            if resp.status_code == 200:
                data = (resp.json() or {}).get("data") or {}
                initial_total = float((data.get("initial") or {}).get("total") or 0.0)
                final_total = float((data.get("final") or {}).get("total") or initial_total)
                return {
                    "status": "success",
                    "source": "zerodha_kite_api",
                    "initial_margin_inr": round(initial_total, 2),
                    "final_margin_inr": round(final_total, 2),
                    "hedge_benefit_inr": round(max(0.0, initial_total - final_total), 2),
                    "leg_margins": data.get("orders") or [],
                }
        except Exception as e:
            logger.debug(f"Zerodha calculate_basket_margin fallback note: {e}")

        return self._estimate_basket_margin_fallback(legs, source="zerodha_estimator")

    def place_order(
        self,
        decrypted_creds: Dict[str, str],
        order_params: Dict[str, Any],
    ) -> Dict[str, Any]:
        req_ot = str(order_params.get("order_type", "market")).upper()
        if req_ot in ["SL-M", "STOPLOSS_MARKET", "STOP_LOSS_MARKET"]:
            raise ValueError("SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are prohibited. Use SL-L.")

        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return {"status": "error", "message": "Missing Zerodha Kite access token."}

        exch = str(order_params.get("exchange_code", "NSE")).upper()
        meta = self._resolve_symbol_meta(
            str(order_params.get("stock_code", "")),
            exchange=exch,
            order_params=order_params,
        )
        kite_ot = "SL" if req_ot in ["STOPLOSS", "STOPLOSS_LIMIT", "SL-L", "SL"] else ("LIMIT" if req_ot == "LIMIT" else "MARKET")
        prod_raw = str(order_params.get("product", "cash")).lower()
        if exch in ("NSE", "BSE"):
            kite_prod = "CNC" if prod_raw == "cash" else "MIS"
        else:
            kite_prod = "MIS" if prod_raw in ("margin", "intraday", "mis") else "NRML"

        form_data = {
            "tradingsymbol": meta.get("tradingsymbol") or str(order_params.get("stock_code", "")).upper(),
            "exchange": meta.get("exchange") or exch,
            "transaction_type": str(order_params.get("action", "buy")).upper(),
            "order_type": kite_ot,
            "quantity": int(order_params.get("quantity", 1)),
            "product": kite_prod,
            "validity": str(order_params.get("validity", "day")).upper(),
            "price": float(order_params.get("price", 0.0) or 0.0),
            "trigger_price": float(order_params.get("stoploss", 0.0) or 0.0),
        }

        try:
            client = get_broker_http_client()
            resp = client.post(
                f"{self.BASE_URL}/orders/regular",
                headers=headers,
                data=form_data,
                timeout=8.0,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code in (200, 201) and data.get("status") != "error":
                oid = (data.get("data") or {}).get("order_id")
                return {"status": "success", "broker": self.broker_id, "order_id": oid, "raw_response": data}
            return {
                "status": "error",
                "broker": self.broker_id,
                "message": data.get("message") or f"HTTP {resp.status_code}",
                "raw_response": data,
            }
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def modify_order(
        self,
        decrypted_creds: Dict[str, str],
        broker_order_id: str,
        order_params: Dict[str, Any],
    ) -> Dict[str, Any]:
        req_ot = str(order_params.get("order_type", "limit")).upper()
        if req_ot in ["SL-M", "STOPLOSS_MARKET", "STOP_LOSS_MARKET"]:
            raise ValueError("SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are prohibited. Use SL-L.")

        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return {"status": "error", "message": "Missing Zerodha Kite access token."}

        kite_ot = "SL" if req_ot in ["STOPLOSS", "STOPLOSS_LIMIT", "SL-L", "SL"] else "LIMIT"
        form_data = {
            "order_type": kite_ot,
            "quantity": int(order_params.get("quantity", 1)),
            "price": float(order_params.get("price", 0.0) or 0.0),
            "trigger_price": float(order_params.get("stoploss", 0.0) or 0.0),
            "validity": str(order_params.get("validity", "day")).upper(),
        }
        try:
            client = get_broker_http_client()
            resp = client.put(
                f"{self.BASE_URL}/orders/regular/{broker_order_id}",
                headers=headers,
                data=form_data,
                timeout=8.0,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("status") != "error":
                return {"status": "success", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": data}
            return {"status": "error", "broker": self.broker_id, "message": data.get("message") or resp.text}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def cancel_order(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return {"status": "error", "message": "Missing Zerodha Kite access token."}
        try:
            client = get_broker_http_client()
            resp = client.delete(
                f"{self.BASE_URL}/orders/regular/{broker_order_id}",
                headers=headers,
                timeout=8.0,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("status") != "error":
                return {"status": "success", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": data}
            return {"status": "error", "broker": self.broker_id, "message": data.get("message") or resp.text}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def get_order_status(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return {"status": "error", "message": "Missing Zerodha Kite access token."}
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/orders/{broker_order_id}", headers=headers, timeout=6.0)
            data = resp.json() if resp.content else {}
            if resp.status_code == 200:
                return {"status": "success", "broker": self.broker_id, "raw_response": data}
            return {"status": "error", "broker": self.broker_id, "message": data.get("message") or resp.text}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def fetch_order_book(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return []
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/orders", headers=headers, timeout=6.0)
            if resp.status_code != 200:
                return []
            rows = (resp.json() or {}).get("data") or []
            return rows if isinstance(rows, list) else []
        except Exception as e:
            logger.debug(f"Zerodha fetch_order_book note: {e}")
            return []

    def fetch_quote_depth(self, decrypted_creds: Dict[str, str], symbol: str, exchange: str = "NSE") -> Optional[Dict[str, Any]]:
        access_token, headers = self._auth_headers(decrypted_creds)
        if not access_token:
            return None
        clean_s = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
        exch = exchange.upper()
        meta = self._resolve_symbol_meta(clean_s, exchange=exch)
        inst_key = f"{meta.get('exchange') or exch}:{meta.get('tradingsymbol') or clean_s}"
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/quote", headers=headers, params={"i": inst_key}, timeout=4.0)
            if resp.status_code != 200:
                return None
            q = ((resp.json() or {}).get("data") or {}).get(inst_key)
            if not isinstance(q, dict):
                return None
            ltp = float(q.get("last_price") or 0.0)
            if ltp <= 0:
                return None
            ohlc = q.get("ohlc") or {}
            depth = q.get("depth") or {}
            buys = depth.get("buy") or []
            sells = depth.get("sell") or []
            best_bid = float(buys[0].get("price") or 0.0) if buys else 0.0
            best_ask = float(sells[0].get("price") or 0.0) if sells else 0.0
            vol = float(q.get("volume") or 0.0)
            spread_pct = round(((best_ask - best_bid) / ltp) * 100.0, 3) if (best_bid > 0 and best_ask > 0 and best_ask >= best_bid) else None
            return {
                "symbol": clean_s,
                "exchange": exch,
                "price": round(ltp, 2),
                "prev_close": float(ohlc.get("close") or ltp),
                "day_high": float(ohlc.get("high") or ltp),
                "day_low": float(ohlc.get("low") or ltp),
                "best_bid": round(best_bid, 2) if best_bid > 0 else None,
                "best_ask": round(best_ask, 2) if best_ask > 0 else None,
                "bid_ask_spread_pct": spread_pct,
                "volume": int(vol),
                "turnover_cr": round((ltp * vol) / 10_000_000.0, 2) if vol > 0 else None,
                "bids": [{"price": float(b.get("price") or 0), "quantity": int(b.get("quantity") or 0), "orders": int(b.get("orders") or 1)} for b in buys[:5]],
                "asks": [{"price": float(s.get("price") or 0), "quantity": int(s.get("quantity") or 0), "orders": int(s.get("orders") or 1)} for s in sells[:5]],
                "depth_source": "ZERODHA_KITE_L2",
                "source": "zerodha_kite",
            }
        except Exception as e:
            logger.debug(f"Zerodha quote depth note for {symbol}: {e}")
            return None

    def _parse_kite_binary_packet(self, payload: bytes) -> List[Dict[str, Any]]:
        """Decodes standard KiteTicker binary LTP/quote packets."""
        if not payload or len(payload) < 4:
            return []
        try:
            from app.engine.security_master import resolve_zerodha_by_token

            num_packets = struct.unpack(">H", payload[:2])[0]
            offset = 2
            ticks: List[Dict[str, Any]] = []
            for _ in range(num_packets):
                if offset + 2 > len(payload):
                    break
                pkt_len = struct.unpack(">H", payload[offset:offset + 2])[0]
                offset += 2
                if offset + pkt_len > len(payload) or pkt_len < 8:
                    break
                pkt = payload[offset:offset + pkt_len]
                offset += pkt_len
                token, raw_ltp = struct.unpack(">II", pkt[:8])
                meta = resolve_zerodha_by_token(token) or {}
                sym = str(meta.get("tradingsymbol") or token).upper()
                divisor = 100.0
                ltp_val = round(raw_ltp / divisor, 2)
                if ltp_val > 0:
                    tick: Dict[str, Any] = {"stock_code": sym, "last": ltp_val}
                    if pkt_len >= 44:
                        vol = struct.unpack(">I", pkt[16:20])[0]
                        high, low = struct.unpack(">II", pkt[32:40])
                        tick["volume"] = int(vol)
                        tick["high"] = round(high / divisor, 2)
                        tick["low"] = round(low / divisor, 2)
                    ticks.append(tick)
            return ticks
        except Exception:
            return []

    def start_ticker_stream(
        self,
        decrypted_creds: Dict[str, str],
        symbols: List[str],
        on_tick_callback: Callable[[Any], None],
    ) -> bool:
        access_token, _ = self._auth_headers(decrypted_creds)
        api_key = (
            decrypted_creds.get("api_key")
            or decrypted_creds.get("app_key")
            or settings.ZERODHA_MASTER_API_KEY
            or ""
        ).strip()
        if not access_token or not api_key:
            return False

        self._on_tick_cb = on_tick_callback
        self._subscribed_symbols = list(symbols or [])
        self._ws_stop_event.clear()

        try:
            import websockets.sync.client as ws_sync  # noqa: F401
        except Exception:
            logger.debug("websockets.sync not available; Zerodha stream staying in REST fallback.")
            return False

        def _runner():
            import websockets.sync.client as ws_client
            tokens = []
            for s in self._subscribed_symbols[:100]:
                meta = self._resolve_symbol_meta(str(s), exchange="BSE" if str(s).upper().endswith(".BO") else "NSE")
                if str(meta.get("instrument_token") or "").isdigit():
                    tokens.append(int(meta["instrument_token"]))
            if not tokens:
                return

            ws_uri = f"{self.WS_URL}?api_key={api_key}&access_token={access_token}"
            try:
                with ws_client.connect(ws_uri, open_timeout=5) as ws:
                    self._active_ws = ws
                    self._ws_active = True
                    ws.send(json.dumps({"a": "subscribe", "v": tokens}))
                    ws.send(json.dumps({"a": "mode", "v": ["quote", tokens]}))
                    while not self._ws_stop_event.is_set():
                        try:
                            msg = ws.recv(timeout=2.0)
                        except TimeoutError:
                            continue
                        if isinstance(msg, bytes):
                            for parsed in self._parse_kite_binary_packet(msg):
                                if self._on_tick_cb:
                                    self._on_tick_cb(parsed)
            except Exception as e:
                logger.debug(f"Zerodha Kite WS ended: {e}")
            finally:
                self._active_ws = None
                self._ws_active = False

        self._ws_thread = threading.Thread(target=_runner, daemon=True, name="zerodha-ws-feed")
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
            new_tokens = []
            for s in added:
                meta = self._resolve_symbol_meta(str(s), exchange="BSE" if str(s).upper().endswith(".BO") else "NSE")
                if str(meta.get("instrument_token") or "").isdigit():
                    new_tokens.append(int(meta["instrument_token"]))
            if new_tokens:
                try:
                    ws.send(json.dumps({"a": "subscribe", "v": new_tokens}))
                    ws.send(json.dumps({"a": "mode", "v": ["quote", new_tokens]}))
                    return True
                except Exception as e:
                    logger.debug(f"Zerodha live subscribe note: {e}")
        return bool(added)

    def stop_ticker_stream(self) -> None:
        self._ws_stop_event.set()
        self._ws_active = False
