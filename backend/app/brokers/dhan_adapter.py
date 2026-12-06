import json
import logging
import struct
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Callable

import httpx

from app.brokers.base import BaseBrokerAdapter
from app.brokers.http_pool import get_broker_http_client

logger = logging.getLogger("stokvigil.brokers.dhan")
_IST = timezone(timedelta(hours=5, minutes=30))


class DhanBrokerAdapter(BaseBrokerAdapter):
    """
    Dhan HQ Developer API Broker Adapter (v2).
    Uses persistent HTTP/2 httpx connection pooling for sub-100ms REST order/depth routing
    and supports DhanHQ WebSocket Feed v2 ticker streaming.
    """
    broker_id: str = "dhan"
    display_name: str = "Dhan HQ"
    is_active: bool = True
    auth_type: str = "access_token"

    BASE_URL: str = "https://api.dhan.co/v2"
    WS_URL: str = "wss://api-feed.dhan.co"

    def __init__(self) -> None:
        self._ws_active: bool = False
        self._ws_thread: Optional[threading.Thread] = None
        self._ws_stop_event = threading.Event()
        self._on_tick_cb: Optional[Callable[[Any], None]] = None
        self._subscribed_symbols: List[str] = []
        self._active_ws: Any = None
        self._ws_creds: Dict[str, str] = {}
        self._sec_id_to_sym: Dict[str, str] = {}

    def get_login_url(self, redirect_uri: Optional[str] = None) -> str:
        return "https://login.dhan.co/"

    def save_credentials(
        self,
        db: Any,
        vault: Any,
        user_id: str,
        session_token: str,
        **kwargs
    ) -> Dict[str, Any]:
        clean_token = session_token.strip()
        client_id = str(kwargs.get("client_id") or kwargs.get("dhan_client_id") or "").strip()
        today_str = str(date.today())

        encrypted_token = vault.encrypt(clean_token)
        encrypted_client = vault.encrypt(client_id) if client_id else None

        payload = {
            "user_id": user_id,
            "broker_id": self.broker_id,
            "encrypted_session_token": encrypted_token,
            "encrypted_app_key": encrypted_client,
            "token_date": today_str,
            "updated_at": "now()"
        }

        try:
            db.table("user_credentials").upsert(payload, on_conflict="user_id").execute()
        except Exception as e:
            from app.auth import mask_id
            logger.warning(f"Note on upserting Dhan credentials for user {mask_id(user_id)}: {e}")
            db.table("user_credentials").update(payload).eq("user_id", user_id).execute()

        return {
            "status": "success",
            "message": "Dhan HQ Access Token saved & encrypted successfully.",
            "token_date": today_str,
            "broker": self.broker_id
        }

    def _dhan_headers(self, decrypted_creds: Dict[str, str]) -> Dict[str, str]:
        access_token = (decrypted_creds.get("session_token") or decrypted_creds.get("access_token") or "").strip()
        client_id = (decrypted_creds.get("app_key") or decrypted_creds.get("client_id") or "").strip()
        return {
            "access-token": access_token,
            "client-id": client_id,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def fetch_holdings(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"]:
            logger.warning("Missing Dhan access token for holdings fetch.")
            return []

        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/holdings", headers=headers)
            if resp.status_code == 200:
                raw_data = resp.json()
                holdings_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
                normalized: List[Dict[str, Any]] = []
                for h in holdings_list:
                    sym = str(h.get("tradingSymbol") or h.get("securityId") or "").strip().upper()
                    if not sym:
                        continue
                    clean_s = sym.replace(".NS", "").replace(".BO", "").strip().upper()
                    exch_seg = str(h.get("exchangeSegment", "NSE_EQ")).upper()
                    exch = "BSE" if "BSE" in exch_seg or clean_s.isdigit() else "NSE"

                    qty = float(h.get("totalQty") or h.get("quantity") or 0.0)
                    avg_p = float(h.get("avgCostPrice") or h.get("averagePrice") or 0.0)
                    curr_p = float(h.get("lastTradedPrice") or h.get("currentPrice") or 0.0)
                    curr_val = qty * curr_p
                    pnl = qty * (curr_p - avg_p) if avg_p > 0 else 0.0
                    pnl_pct = round(((curr_p - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else 0.0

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
            logger.error(f"Error fetching Dhan holdings: {e}")
        return []

    def place_order(
        self,
        decrypted_creds: Dict[str, str],
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"]:
            return {"status": "error", "message": "Missing Dhan access token."}

        req_order_type = str(order_params.get("order_type", "LIMIT")).upper()
        if req_order_type in ["SL-M", "STOP_LOSS_MARKET", "STOPLOSS_MARKET"]:
            raise ValueError(
                "SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are banned by SEBI on equity & options. "
                "You must specify a Limit Price using STOP_LOSS_LIMIT."
            )

        dhan_order_type = "LIMIT"
        if req_order_type in ["STOP_LOSS", "SL", "SL-L", "STOPLOSS", "STOPLOSS_LIMIT"]:
            dhan_order_type = "STOP_LOSS"
        elif req_order_type == "MARKET":
            dhan_order_type = "MARKET"

        action = str(order_params.get("action", "BUY")).upper()
        trans_type = "BUY" if action == "BUY" else "SELL"
        exch_code = str(order_params.get("exchange_code", "NSE")).upper()
        is_fno = exch_code in ("NFO", "NSE_FNO") or bool(order_params.get("strike") and order_params.get("option_type"))
        if is_fno:
            exchange_segment = "NSE_FNO"
        elif exch_code == "BSE":
            exchange_segment = "BSE_EQ"
        else:
            exchange_segment = "NSE_EQ"
        prod = str(order_params.get("product", "cash")).lower()
        if is_fno:
            product_type = "INTRADAY" if prod in ["intraday", "mis", "margin"] else "MARGIN"
        else:
            product_type = "INTRADAY" if prod in ["intraday", "mis", "margin"] else "CNC"

        sec_id = str(order_params.get("security_id") or "").strip()
        if not sec_id:
            try:
                from app.engine.security_master import resolve_dhan_security_id
                sec_id = resolve_dhan_security_id(
                    str(order_params.get("stock_code", "")),
                    exchange="NFO" if is_fno else exch_code,
                    segment="FNO" if is_fno else "EQ",
                    expiry=order_params.get("expiry"),
                    strike=order_params.get("strike"),
                    option_type=order_params.get("option_type"),
                ) or ""
            except Exception:
                sec_id = ""
        if not sec_id:
            sec_id = str(order_params.get("stock_code", ""))

        dhan_payload = {
            "dhanClientId": headers["client-id"],
            "correlationId": str(order_params.get("correlation_id", f"stok_{int(time.time())}")),
            "transactionType": trans_type,
            "exchangeSegment": exchange_segment,
            "productType": product_type,
            "orderType": dhan_order_type,
            "validity": "DAY",
            "securityId": sec_id,
            "quantity": int(order_params.get("quantity", 1)),
            "price": float(order_params.get("price", 0.0)),
            "triggerPrice": float(order_params.get("stoploss", 0.0))
        }

        try:
            client = get_broker_http_client()
            resp = client.post(f"{self.BASE_URL}/orders", json=dhan_payload, headers=headers)
            resp.raise_for_status()
            resp_json = resp.json()
            return {
                "status": "success",
                "broker": self.broker_id,
                "order_id": resp_json.get("orderId"),
                "order_status": resp_json.get("orderStatus", "TRANSIT"),
                "raw_response": resp_json
            }
        except httpx.HTTPStatusError as http_err:
            err_body = http_err.response.text if http_err.response is not None else str(http_err)
            logger.error(f"Dhan order placement HTTP error {http_err.response.status_code}: {err_body}")
            return {
                "status": "error",
                "broker": self.broker_id,
                "error_code": http_err.response.status_code,
                "message": err_body
            }
        except Exception as e:
            logger.error(f"Dhan order placement failed: {e}")
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def fetch_order_book(self, decrypted_creds: Dict[str, str]) -> List[Dict[str, Any]]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"]:
            return []
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/orders", headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else data.get("data", [])
        except Exception as e:
            logger.debug(f"Dhan order book fetch note: {e}")
            return []

    def get_order_status(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"]:
            return {"status": "error", "message": "Missing Dhan access token."}
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/orders/{broker_order_id}", headers=headers)
            resp.raise_for_status()
            return {"status": "success", "broker": self.broker_id, "raw_response": resp.json()}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def modify_order(
        self,
        decrypted_creds: Dict[str, str],
        broker_order_id: str,
        order_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        req_ot = str(order_params.get("order_type", "LIMIT")).upper()
        if req_ot in ["SL-M", "STOP_LOSS_MARKET", "STOPLOSS_MARKET"]:
            raise ValueError("SEBI COMPLIANCE VIOLATION: Stop-Loss Market (SL-M) orders are banned by SEBI.")
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"]:
            return {"status": "error", "message": "Missing Dhan access token."}
        dhan_ot = "STOP_LOSS" if req_ot in ["STOP_LOSS", "SL", "SL-L", "STOPLOSS", "STOPLOSS_LIMIT"] else "LIMIT"
        payload = {
            "dhanClientId": headers["client-id"],
            "orderId": broker_order_id,
            "orderType": dhan_ot,
            "quantity": int(order_params.get("quantity", 1)),
            "price": float(order_params.get("price", 0.0)),
            "triggerPrice": float(order_params.get("stoploss", 0.0)),
            "validity": "DAY",
        }
        try:
            client = get_broker_http_client()
            resp = client.put(f"{self.BASE_URL}/orders/{broker_order_id}", json=payload, headers=headers)
            resp.raise_for_status()
            return {"status": "success", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": resp.json()}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    def cancel_order(self, decrypted_creds: Dict[str, str], broker_order_id: str, exchange_code: str = "NSE") -> Dict[str, Any]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"]:
            return {"status": "error", "message": "Missing Dhan access token."}
        try:
            client = get_broker_http_client()
            resp = client.delete(f"{self.BASE_URL}/orders/{broker_order_id}", headers=headers)
            resp.raise_for_status()
            return {"status": "success", "broker": self.broker_id, "order_id": broker_order_id, "raw_response": resp.json()}
        except Exception as e:
            return {"status": "error", "broker": self.broker_id, "message": str(e)}

    @staticmethod
    def _resolve_sec_id(clean_sym: str, exch: str, decrypted_creds: Dict[str, str]) -> str:
        explicit = str(decrypted_creds.get("security_id") or "").strip()
        if explicit:
            return explicit
        try:
            from app.engine.security_master import resolve_dhan_security_id
            resolved = resolve_dhan_security_id(
                clean_sym,
                exchange=exch,
                segment="FNO" if exch in ("NFO", "NSE_FNO") else "EQ",
            )
            if resolved:
                return resolved
        except Exception:
            pass
        return clean_sym

    def fetch_quote_depth(
        self,
        decrypted_creds: Dict[str, str],
        symbol: str,
        exchange: str = "NSE",
    ) -> Optional[Dict[str, Any]]:
        """Fetches L1 + 5-level DOM Bid/Ask depth from Dhan v2 /marketfeed/quote."""
        headers = self._dhan_headers(decrypted_creds)
        if not headers["access-token"] or not headers["client-id"]:
            return None
        clean_s = symbol.replace(".NS", "").replace(".BO", "").strip().upper()
        exch_u = exchange.upper()
        seg_key = "BSE_EQ" if exch_u == "BSE" else ("NSE_FNO" if exch_u in ("NFO", "NSE_FNO") else "NSE_EQ")
        sec_id = self._resolve_sec_id(clean_s, exch_u, decrypted_creds)
        payload = {seg_key: [sec_id]}
        try:
            client = get_broker_http_client()
            resp = client.post(f"{self.BASE_URL}/marketfeed/quote", json=payload, headers=headers)
            if resp.status_code != 200:
                return None
            body = resp.json()
            seg_data = ((body.get("data") or {}).get(seg_key) or {})
            entry = seg_data.get(sec_id) or (next(iter(seg_data.values()), None) if isinstance(seg_data, dict) else None)
            if not isinstance(entry, dict):
                return None
            ltp = float(entry.get("last_price") or entry.get("ltp") or 0.0)
            if ltp <= 0:
                return None
            depth = entry.get("depth") or {}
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
            ohlc = entry.get("ohlc") or {}
            vol = int(entry.get("volume") or 0)
            return {
                "symbol": clean_s,
                "exchange": exchange.upper(),
                "price": round(ltp, 2),
                "day_high": float(ohlc.get("high") or ltp),
                "day_low": float(ohlc.get("low") or ltp),
                "prev_close": float(ohlc.get("close") or ltp),
                "volume": vol,
                "turnover_cr": round((ltp * vol) / 1e7, 2) if vol > 0 else None,
                "best_bid": best_bid,
                "best_ask": best_ask,
                "bid_ask_spread_pct": spread_pct,
                "bids": bids,
                "asks": asks,
                "depth_source": "DHAN_HQ_L2",
            }
        except Exception as e:
            logger.debug(f"Dhan quote depth note for {symbol}: {e}")
            return None

    @staticmethod
    def _parse_dhan_ws_packet(raw_packet: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Normalizes Dhan v2 WebSocket JSON/decoded packet into StokVigil tick format."""
        if not isinstance(raw_packet, dict):
            return None
        sym = str(raw_packet.get("trading_symbol") or raw_packet.get("symbol") or raw_packet.get("security_id") or "").strip().upper()
        ltp = raw_packet.get("LTP") or raw_packet.get("last_price") or raw_packet.get("ltp")
        if not sym or ltp is None:
            return None
        return {
            "stock_code": sym,
            "last": float(ltp),
            "high": float(raw_packet.get("high") or ltp),
            "low": float(raw_packet.get("low") or ltp),
            "volume": int(raw_packet.get("volume") or 0),
        }

    def _parse_dhan_binary_packet(self, payload: bytes) -> Optional[Dict[str, Any]]:
        """Decodes Dhan HQ WebSocket v2 little-endian binary Ticker (code 2) / Quote (code 4/8) packets."""
        if not isinstance(payload, (bytes, bytearray)) or len(payload) < 16:
            return None
        try:
            resp_code, _msg_len, _exch_seg, sec_id = struct.unpack("<BHBI", payload[:8])
            ltp = struct.unpack("<f", payload[8:12])[0]
            if ltp <= 0:
                return None
            sec_str = str(sec_id)
            sym = self._sec_id_to_sym.get(sec_str, sec_str)
            tick: Dict[str, Any] = {"stock_code": sym, "last": round(float(ltp), 2)}
            if resp_code in (4, 8) and len(payload) >= 50:
                vol = struct.unpack("<i", payload[22:26])[0]
                high, low = struct.unpack("<ff", payload[42:50])
                tick["volume"] = max(0, int(vol))
                if high > 0:
                    tick["high"] = round(float(high), 2)
                if low > 0:
                    tick["low"] = round(float(low), 2)
            return tick
        except Exception:
            return None

    def _build_sub_payload(self, symbols: List[str], decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        inst_list = []
        for s in symbols[:100]:
            clean = str(s).replace(".NS", "").replace(".BO", "").strip().upper()
            is_bse = str(s).upper().endswith(".BO")
            sec_id = self._resolve_sec_id(clean, "BSE" if is_bse else "NSE", decrypted_creds)
            if sec_id:
                self._sec_id_to_sym[str(sec_id)] = clean
            inst_list.append({
                "ExchangeSegment": "BSE_EQ" if is_bse else "NSE_EQ",
                "SecurityId": sec_id,
            })
        return {
            "RequestCode": 15,
            "InstrumentCount": len(inst_list),
            "InstrumentList": inst_list,
        }

    def start_ticker_stream(
        self,
        decrypted_creds: Dict[str, str],
        symbols: List[str],
        on_tick_callback: Callable[[Any], None],
    ) -> bool:
        access_token = (decrypted_creds.get("session_token") or decrypted_creds.get("access_token") or "").strip()
        client_id = (decrypted_creds.get("app_key") or decrypted_creds.get("client_id") or "").strip()
        if not access_token or not client_id:
            return False
        self._on_tick_cb = on_tick_callback
        self._subscribed_symbols = list(symbols or [])
        self._ws_creds = dict(decrypted_creds)
        self._ws_stop_event.clear()

        try:
            import websockets.sync.client as ws_sync  # noqa: F401
        except Exception:
            logger.debug("websockets.sync not available; Dhan ticker stream staying in REST fallback.")
            return False

        def _runner():
            import websockets.sync.client as ws_client
            ws_uri = f"{self.WS_URL}?version=2&token={access_token}&clientId={client_id}&authType=2"
            try:
                with ws_client.connect(ws_uri, open_timeout=5) as ws:
                    self._active_ws = ws
                    self._ws_active = True
                    req_sub = self._build_sub_payload(self._subscribed_symbols, decrypted_creds)
                    ws.send(json.dumps(req_sub))
                    while not self._ws_stop_event.is_set():
                        try:
                            msg = ws.recv(timeout=2.0)
                        except TimeoutError:
                            continue
                        if isinstance(msg, (bytes, bytearray)):
                            parsed = self._parse_dhan_binary_packet(msg)
                            if parsed and self._on_tick_cb:
                                self._on_tick_cb(parsed)
                        elif isinstance(msg, str) and msg.strip():
                            parsed = self._parse_dhan_ws_packet(json.loads(msg))
                            if parsed and self._on_tick_cb:
                                self._on_tick_cb(parsed)
            except Exception as e:
                logger.debug(f"Dhan WS stream ended: {e}")
            finally:
                self._active_ws = None
                self._ws_active = False

        self._ws_thread = threading.Thread(target=_runner, daemon=True, name="dhan-ws-feed")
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
                ws.send(json.dumps(self._build_sub_payload(added, self._ws_creds)))
                return True
            except Exception as e:
                logger.debug(f"Dhan live subscribe note: {e}")
        return bool(added)

    def stop_ticker_stream(self) -> None:
        self._ws_stop_event.set()
        self._ws_active = False

    def fetch_funds(self, decrypted_creds: Dict[str, str]) -> Dict[str, Any]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers.get("access-token"):
            return {"status": "error", "available_cash_inr": None}
        try:
            client = get_broker_http_client()
            resp = client.get(f"{self.BASE_URL}/fundlimit", headers=headers, timeout=6.0)
            if resp.status_code == 200:
                data = resp.json() or {}
                cash = float(data.get("availabelBalance") or data.get("availableBalance") or data.get("sodLimit") or 0.0)
                return {"status": "success", "available_cash_inr": round(cash, 2), "raw_response": data}
        except Exception as e:
            logger.debug(f"Dhan fetch_funds note: {e}")
        return {"status": "error", "available_cash_inr": None}

    def calculate_basket_margin(
        self,
        decrypted_creds: Dict[str, str],
        legs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        headers = self._dhan_headers(decrypted_creds)
        if not headers.get("access-token") or not legs:
            return self._estimate_basket_margin_fallback(legs, source="dhan_estimator")
        try:
            client = get_broker_http_client()
            leg_margins: List[Dict[str, Any]] = []
            initial_total = 0.0
            for leg in legs:
                exch = str(leg.get("exchange") or "NFO").upper()
                is_fno = exch in ("NFO", "NSE_FNO") or bool(leg.get("strike") and leg.get("option_type"))
                sec_id = self._resolve_sec_id(
                    str(leg.get("symbol") or ""),
                    "NFO" if is_fno else exch,
                    decrypted_creds,
                )
                payload = {
                    "dhanClientId": headers.get("client-id", ""),
                    "exchangeSegment": "NSE_FNO" if is_fno else ("BSE_EQ" if exch == "BSE" else "NSE_EQ"),
                    "transactionType": str(leg.get("action") or "BUY").upper(),
                    "quantity": int(leg.get("quantity") or 1),
                    "productType": "INTRADAY" if str(leg.get("product") or "margin").lower() == "margin" else "CNC",
                    "securityId": sec_id,
                    "price": float(leg.get("price") or 0.0),
                    "triggerPrice": float(leg.get("trigger_price") or 0.0),
                }
                resp = client.post(f"{self.BASE_URL}/margincalculator", headers=headers, json=payload, timeout=5.0)
                if resp.status_code != 200:
                    return self._estimate_basket_margin_fallback(legs, source="dhan_estimator")
                body = resp.json() or {}
                m = float(body.get("totalMargin") or body.get("spanMargin") or 0.0)
                initial_total += m
                leg_margins.append({"symbol": leg.get("symbol"), "action": payload["transactionType"], "estimated_margin_inr": round(m, 2)})

            est = self._estimate_basket_margin_fallback(legs, source="dhan_v2_api")
            # Apply hedge credit if both buy & sell legs exist while reporting Dhan sum as initial
            buy_exist = any(str(l.get("action") or "").upper() == "BUY" for l in legs)
            sell_exist = any(str(l.get("action") or "").upper() == "SELL" for l in legs)
            final_total = min(initial_total, est["final_margin_inr"]) if (buy_exist and sell_exist) else initial_total
            return {
                "status": "success",
                "source": "dhan_v2_api",
                "initial_margin_inr": round(initial_total, 2),
                "final_margin_inr": round(final_total, 2),
                "hedge_benefit_inr": round(max(0.0, initial_total - final_total), 2),
                "leg_margins": leg_margins,
            }
        except Exception as e:
            logger.debug(f"Dhan margin fallback note: {e}")
        return self._estimate_basket_margin_fallback(legs, source="dhan_estimator")
