"""
StokVigil AI — Persistent HTTP Connection Pool for Broker REST Adapters.
Eliminates per-order TLS handshakes (~80-200ms savings per Dhan HQ / Angel One API call).
"""

import logging
import threading
from typing import Optional

import httpx

logger = logging.getLogger("stokvigil.brokers.http_pool")

_CLIENT_LOCK = threading.Lock()
_SHARED_CLIENT: Optional[httpx.Client] = None


def _build_client() -> httpx.Client:
    limits = httpx.Limits(
        max_connections=40,
        max_keepalive_connections=20,
        keepalive_expiry=30.0,
    )
    timeout = httpx.Timeout(10.0, connect=3.0)
    try:
        return httpx.Client(http2=True, limits=limits, timeout=timeout)
    except ImportError:
        # Automatic HTTP/1.1 keep-alive pooling if h2 optional extra isn't installed
        return httpx.Client(http2=False, limits=limits, timeout=timeout)


def get_broker_http_client() -> httpx.Client:
    """Returns process-wide persistent httpx.Client for broker REST adapters."""
    global _SHARED_CLIENT
    with _CLIENT_LOCK:
        if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
            _SHARED_CLIENT = _build_client()
        return _SHARED_CLIENT


def close_broker_http_client() -> None:
    """Closes shared broker httpx pool gracefully on application shutdown."""
    global _SHARED_CLIENT
    with _CLIENT_LOCK:
        if _SHARED_CLIENT is not None and not _SHARED_CLIENT.is_closed:
            try:
                _SHARED_CLIENT.close()
                logger.info("Shared broker httpx connection pool closed cleanly.")
            except Exception as e:
                logger.debug(f"Note closing broker httpx client: {e}")
        _SHARED_CLIENT = None
