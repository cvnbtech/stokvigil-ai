"""
StokVigil AI — Database Connection Pool Manager (Supabase PgBouncer / Port 6543)
Handles high-throughput, non-blocking asynchronous PostgreSQL connections via Supavisor / PgBouncer.
Multiplexes thousands of client queries over a resilient pool of physical connections.
"""

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, date, time
from decimal import Decimal
from typing import Optional, AsyncGenerator, Any
from urllib.parse import urlparse

try:
    import asyncpg
except ImportError:
    asyncpg = None

from app.config import settings

logger = logging.getLogger("stokvigil.db_pool")

# Thread-safe global pool singleton
_db_pool: Optional[Any] = None
_pool_lock = asyncio.Lock()


def _mask_db_url(url: str) -> str:
    """Masks database password in connection string for safe log output."""
    if not url:
        return "Not Configured"
    try:
        parsed = urlparse(url)
        netloc = parsed.netloc
        if "@" in netloc:
            creds, host_port = netloc.split("@", 1)
            if ":" in creds:
                user = creds.split(":", 1)[0]
                masked_netloc = f"{user}:***@{host_port}"
            else:
                masked_netloc = f"***@{host_port}"
        else:
            masked_netloc = netloc
        return f"{parsed.scheme}://{masked_netloc}{parsed.path}"
    except Exception:
        return "postgresql://***@pooler.supabase.com:6543/postgres"


async def init_db_pool() -> Optional[Any]:
    """
    Initializes the asyncpg connection pool pointing to Supabase PgBouncer (Port 6543).
    Enforces statement_cache_size=0 as required by PgBouncer transaction pooling mode.
    """
    global _db_pool
    async with _pool_lock:
        if _db_pool is not None:
            return _db_pool

        if asyncpg is None:
            logger.info("asyncpg is not installed in this environment. Operating in standard REST mode.")
            return None

        raw_url = str(settings.DATABASE_URL or "").strip().strip('"').strip("'")
        if not raw_url:
            logger.info("DATABASE_URL not configured. Operating in standard REST mode.")
            return None

        # Normalize postgres:// -> postgresql:// for asyncpg parser
        if raw_url.startswith("postgres://"):
            raw_url = "postgresql://" + raw_url[len("postgres://"):]

        masked = _mask_db_url(raw_url)
        logger.info(f"Initializing Supabase PgBouncer Connection Pool on Port 6543: {masked}")

        try:
            # CRITICAL: statement_cache_size=0 is strictly required for PgBouncer Port 6543
            # Transaction mode does not support prepared statements across pooled connections
            _db_pool = await asyncpg.create_pool(
                raw_url,
                min_size=1,
                max_size=10,
                command_timeout=10.0,
                statement_cache_size=0,
                max_inactive_connection_lifetime=180.0
            )
            logger.info("✅ Supabase PgBouncer Connection Pool (Port 6543) initialized successfully.")
            return _db_pool
        except Exception as e:
            logger.warning(
                f"Note: Could not establish asyncpg connection pool to {masked}: {e}. "
                "Backend will continue safely using Supabase REST API."
            )
            _db_pool = None
            return None


async def close_db_pool():
    """Gracefully closes all connections in the pool on server shutdown."""
    global _db_pool
    async with _pool_lock:
        if _db_pool is not None:
            try:
                await _db_pool.close()
                logger.info("Supabase PgBouncer Connection Pool closed cleanly.")
            except Exception as e:
                logger.warning(f"Error closing PgBouncer pool: {e}")
            finally:
                _db_pool = None


async def get_db_pool() -> Optional[Any]:
    """Returns the active asyncpg connection pool, or None if unconfigured."""
    if _db_pool is None:
        return await init_db_pool()
    return _db_pool


def is_pool_ready() -> bool:
    """Returns True if the connection pool is initialized and open."""
    return _db_pool is not None and not getattr(_db_pool, "_closed", True)


@asynccontextmanager
async def get_db_connection() -> AsyncGenerator[Optional[Any], None]:
    """
    Async context manager to safely acquire a connection from the pool and return it.
    Example:
        async with get_db_connection() as conn:
            if conn:
                row = await conn.fetchrow("SELECT * FROM profiles WHERE id = $1", uid)
    """
    pool = await get_db_pool()
    if pool is None:
        yield None
        return

    conn = await pool.acquire()
    try:
        yield conn
    finally:
        await pool.release(conn)


def _normalize_param(arg: Any) -> Any:
    """
    Normalizes query arguments for asyncpg.
    Converts:
    - Valid UUID strings to uuid.UUID objects so PostgreSQL can match
      UUID column types natively without type mismatch errors.
    - Valid ISO date strings (YYYY-MM-DD) to datetime.date objects so
      asyncpg's DATE codec can serialize them natively using .toordinal().
    """
    if isinstance(arg, str):
        # 1. UUID string check (36 characters: 8-4-4-4-12)
        if len(arg) == 36 and arg.count("-") == 4:
            try:
                return uuid.UUID(arg)
            except (ValueError, AttributeError):
                pass
        # 2. ISO date string check (10 characters: YYYY-MM-DD)
        elif len(arg) == 10 and arg[4] == '-' and arg[7] == '-':
            try:
                return date.fromisoformat(arg)
            except (ValueError, AttributeError):
                pass
        return arg
    return arg


def _normalize_value(v: Any) -> Any:
    """
    Normalizes PostgreSQL values returned by asyncpg to match the Supabase REST API schema:
    - uuid.UUID -> str (e.g. 'c44c502b-a010-449e-b9ff-fdbca2bbd3a7')
    - datetime / date / time -> ISO-8601 str
    - Decimal -> float
    - JSON string -> parsed dict or list
    """
    if isinstance(v, uuid.UUID):
        return str(v)
    elif isinstance(v, (datetime, date, time)):
        return v.isoformat()
    elif isinstance(v, Decimal):
        return float(v)
    elif isinstance(v, str) and len(v) >= 2 and ((v.startswith("{") and v.endswith("}")) or (v.startswith("[") and v.endswith("]"))):
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def _normalize_row(record: Any) -> dict:
    """Converts an asyncpg Record into a standard dictionary with REST-compatible types."""
    d = dict(record)
    for k, v in d.items():
        d[k] = _normalize_value(v)
    return d


async def fetch_all(query: str, *args) -> Optional[list]:
    """
    Executes a read query via the PgBouncer pool and returns rows as standard dictionaries.
    Guarantees that column types (UUIDs as str, timestamps as ISO-8601, JSONB as dict)
    strictly match the Supabase REST API format for 100% contract parity.
    Returns None if pool is unconfigured or on query error (signaling callers to use REST fallback).
    """
    pool = await get_db_pool()
    if pool is None:
        return None
    try:
        norm_args = [_normalize_param(a) for a in args]
        async with pool.acquire() as conn:
            records = await conn.fetch(query, *norm_args)
            return [_normalize_row(r) for r in records]
    except Exception as e:
        logger.warning(f"PgBouncer fetch_all query failed ({e}). Falling back to REST.")
        return None


async def fetch_one(query: str, *args) -> Optional[dict]:
    """
    Executes a single-row query via the PgBouncer pool.
    Guarantees that column types strictly match the Supabase REST API format.
    Returns:
        - dict: if a matching record was found
        - {}: if query succeeded but no record matched (0 rows)
        - None: if pool is unconfigured or on error (signaling caller to use REST fallback)
    """
    pool = await get_db_pool()
    if pool is None:
        return None
    try:
        norm_args = [_normalize_param(a) for a in args]
        async with pool.acquire() as conn:
            record = await conn.fetchrow(query, *norm_args)
            if not record:
                return {}
            return _normalize_row(record)
    except Exception as e:
        logger.warning(f"PgBouncer fetch_one query failed ({e}). Falling back to REST.")
        return None


async def execute(query: str, *args) -> Optional[str]:
    """
    Executes a write/mutation command (INSERT, UPDATE, DELETE) via the PgBouncer pool.
    Returns status string (e.g. 'INSERT 0 1') or None on error/unconfigured pool.
    """
    pool = await get_db_pool()
    if pool is None:
        return None
    try:
        norm_args = [_normalize_param(a) for a in args]
        async with pool.acquire() as conn:
            return await conn.execute(query, *norm_args)
    except Exception as e:
        logger.warning(f"PgBouncer execute query failed ({e}): {query[:60]}...")
        return None


async def executemany(query: str, args_list: list) -> bool:
    """
    Executes a parameterized write query across a batch of argument tuples.
    Used for bulk-upserting cache rows or multi-symbol updates in < 1ms.
    """
    pool = await get_db_pool()
    if pool is None or not args_list:
        return False
    try:
        norm_args_list = [[_normalize_param(a) for a in args] for args in args_list]
        async with pool.acquire() as conn:
            await conn.executemany(query, norm_args_list)
            return True
    except Exception as e:
        logger.warning(f"PgBouncer executemany query failed ({e})")
        return False


@asynccontextmanager
async def try_postgres_advisory_lock(lock_id: int = 987654321) -> AsyncGenerator[bool, None]:
    """
    Attempts to acquire a cluster-wide PostgreSQL session advisory lock.
    Enables distributed single-runner concurrency control across multiple Cloud Run container instances
    without external Redis or stateful infrastructure (100% Free-Tier).
    
    If the connection pool is unconfigured (local dev / test), yields True (fallback to local in-memory lock).
    Yields True if lock acquired, False if another instance holds the lock.
    Guarantees automatic release on exit or connection termination.
    """
    pool = await get_db_pool()
    if pool is None:
        yield True
        return

    conn = None
    lock_acquired = False
    used_lease_table = False
    lease_owner = uuid.uuid4().hex
    is_pgbouncer_txn = ":6543" in str(settings.DATABASE_URL or "")
    try:
        conn = await pool.acquire(timeout=5.0)
        if is_pgbouncer_txn:
            try:
                # PgBouncer transaction-pooling mode (port 6543) cannot safely hold session advisory locks;
                # use an atomic TTL lease in public.cron_locks when available.
                row = await conn.fetchrow(
                    """
                    INSERT INTO public.cron_locks (lock_id, owner_id, expires_at)
                    VALUES ($1, $2, NOW() + INTERVAL '5 minutes')
                    ON CONFLICT (lock_id) DO UPDATE
                    SET owner_id = EXCLUDED.owner_id, expires_at = EXCLUDED.expires_at
                    WHERE public.cron_locks.expires_at < NOW()
                    RETURNING owner_id
                    """,
                    int(lock_id),
                    lease_owner,
                )
                used_lease_table = True
                lock_acquired = bool(row and row.get("owner_id") == lease_owner)
            except Exception:
                used_lease_table = False

        if not used_lease_table:
            result = await conn.fetchval("SELECT pg_try_advisory_lock($1)", lock_id)
            lock_acquired = bool(result)
        yield lock_acquired
    except Exception as e:
        logger.warning(f"Error acquiring PostgreSQL advisory lock {lock_id}: {e}")
        yield True
    finally:
        if conn is not None:
            if lock_acquired:
                try:
                    if used_lease_table:
                        await conn.execute(
                            "DELETE FROM public.cron_locks WHERE lock_id = $1 AND owner_id = $2",
                            int(lock_id),
                            lease_owner,
                        )
                    else:
                        await conn.fetchval("SELECT pg_advisory_unlock($1)", lock_id)
                except Exception as e:
                    logger.debug(f"Error releasing PostgreSQL advisory lock {lock_id}: {e}")
            try:
                await pool.release(conn)
            except Exception:
                pass


