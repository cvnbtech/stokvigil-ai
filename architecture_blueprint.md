# STOKVIGIL AI: MASTER ARCHITECTURE & SPECIFICATION BLUEPRINT
**Document Classification:** Master Architecture Specification  
**System Identity:** StokVigil AI (`com.app.stokvigil`)  
**Domain:** Non-Advisory Institutional Quantitative Equity Surveillance & Demat Risk Engine  
**Regulatory Compliance:** SEBI Research Analyst (RA) 2014 & Investment Adviser (IA) 2013 Non-Advisory Mandates  
**Target Markets:** National Stock Exchange of India (NSE) & Bombay Stock Exchange (BSE)  
**Supported Brokers:** ICICI Direct Breeze Connect (`icici`), Dhan HQ Open API v2 (`dhan`), Angel One SmartAPI (`angelone`), Zerodha Kite Connect v3 (`zerodha`) *(full parity across backend adapters, daily EQ/NFO Scrip Master resolution, Next.js Web Portal & Flutter Mobile)*  
**Specification Version:** 2026.12 (Verified Against Codebase)  

---

## 1. Executive Overview & Domain Philosophy

StokVigil AI is a multi-tenant quantitative equity surveillance, institutional OMS execution, options analytics, and automated Demat portfolio risk management platform engineered for the Indian financial markets (NSE, BSE & NFO).

### Core Architectural & Business Philosophy
1. **Non-Advisory Quantitative Intelligence:** StokVigil AI never issues speculative "stock tips", guaranteed price targets, or subjective buy/sell recommendations. Every signal is derived deterministically from Camarilla pivot geometry, VWAP statistical dispersion, Wyckoff Volume Spread Analysis (VSA), NSE delivery bhavcopies, and derivatives Open Interest (OI) dynamics. All targets and protective stops are designated as **Mathematical Volatility Benchmarks (`1.5x / 2.5x ATR`)**.
2. **Immutable Mathematical Sovereignty:** Large Language Models (`gemini-3.5-flash-lite` -> `gemini-2.0-flash` -> `gemini-1.5-flash` via `google-genai`) are strictly prohibited from calculating, modifying, or inventing numerical price levels, stop-losses, position sizes, or confluence scores. Python computes 100% of numerical state first; Gemini acts purely as a qualitative contextual synthesizer for active Tier-1 catalysts (`check_has_active_catalyst()`).
3. **Pure Master App Publisher Model & Multi-Broker Parity:** Retail users never register developer portals or manage API secrets. Master developer keys (such as `ICICI_MASTER_APP_KEY` and `ICICI_MASTER_SECRET_KEY`) reside exclusively in backend environment variables; users authenticate across `icici`, `dhan`, `angelone`, and `zerodha` from both Web & Mobile via daily broker OAuth / session tokens encrypted in Fernet AES-256.
4. **Zero-Cost RAM-Speed Infrastructure & Cross-Pod PG Bus:** By pairing in-process Python RAM (`market_cache.py`, `OmsTriggerIndex` `<0.05ms` matching, `_QUOTE_CACHE` 2,000 FIFO) with a PostgreSQL `UNLOGGED` table (`public.market_memory_cache`), `asyncpg LISTEN/NOTIFY` (`PostgresTickBus` on `stokvigil_ticks`), `GZipMiddleware(minimum_size=1024)`, single-RTT `GET /api/v1/bootstrap`, and HTTP/2 `httpx.Client` pooling (`http_pool.py`), StokVigil delivers sub-5ms streaming and instant startup with `$0.00` Redis spend.
5. **Asymmetric Capital Defense, OCO Brackets & Paper Sandbox:** Portfolio positions follow the 5-state lifecycle (`CAPITAL_PRESERVATION_EXIT`, `DEFENSIVE_TRIM_ALERT`, `TRAILING_SL_ALERT`, `ACCUMULATE_WATCH`, `HOLD_STEADY`) alongside an institutional **OMS** (`trade_orders`), **OCO Target+SL Brackets**, **Multi-Leg Baskets**, **Max Daily Loss Breaker**, and a **₹2,00,000 Virtual Paper Trading Sandbox** (`paper_positions`).
6. **Real-Time Native Streaming (<5ms Dispatch):** Live ticks flow from `TickerStreamManager` (Breeze WS, Dhan HQ v2 binary WS, Angel SmartWS v2) through `OmsTriggerIndex` (offloading trailing ratchets/triggers to `_OMS_ASYNC_EXECUTOR` without blocking WS reader threads) and `TickBroadcaster` (`loop.call_soon_threadsafe(...)`) + `PostgresTickBus` to `WS /ws/quotes` (primary) and `GET /api/stocks/stream` (SSE fallback), with `150ms` frame coalescing on Next.js and Flutter.
7. **Microstructure, Option Chain BSM & AST Rule Automation:** Enforces **Veto Filter #6 (Illiquidity & Bid-Ask Spread Gatekeeper)**, computes **1-Day 95% Parametric Overnight VaR**, evaluates live **Option Chain + Black-Scholes-Merton Greeks/Payoffs** (`options_analytics.py`), and executes zero-`eval` **Safe AST Custom Rules & TradingView Webhooks** (`rule_engine.py`).
8. **Beginner Parity, Mobile Biometrics & Regulatory Gatekeeping:** Both Next.js (Desktop 3-Pane + `B`/`S`/`C`/`Esc` hotkeys, `[⚡ Prop Desk | 🔰 Beginner]`) and Flutter (Native `CustomPainter` charts, `local_auth` biometric order gate, persistent `http.Client`, Dual View Mode) preserve plain-English translations and enforce the mandatory 6-section SEBI T&C gate (`profiles.tnc_accepted`).

---

## 2. Full-Stack Layered Topology

> [!TIP]
> **Interactive Architecture Visualizer**: Open [`stokvigil_architecture.html`](stokvigil_architecture.html) in a browser to interactively toggle between the Full-Stack Market Engine and Notification Architecture views.

### 2.1 Full-Stack End-to-End Market Engine

<p align="center">
  <img src="./docs/assets/stokvigil_fullstack_engine.svg" alt="StokVigil AI Full-Stack Market Engine Architecture" width="100%" />
</p>

### 2.2 Multi-User Notification Architecture

<p align="center">
  <img src="./docs/assets/stokvigil_notification_architecture.svg" alt="StokVigil AI Multi-User Notification Architecture" width="100%" />
</p>

### 2.3 Six-Tier Layered Topology Specification

```mermaid
flowchart TD
    classDef client fill:#0C1E38,stroke:#38BDF8,stroke-width:2px,color:#E2E8F0;
    classDef gateway fill:#131B2E,stroke:#818CF8,stroke-width:2px,color:#E2E8F0;
    classDef app fill:#0A1E24,stroke:#00F5FF,stroke-width:2px,color:#E2E8F0;
    classDef quant fill:#042618,stroke:#00FF88,stroke-width:2px,color:#E2E8F0;
    classDef state fill:#261404,stroke:#FFB800,stroke-width:2px,color:#E2E8F0;
    classDef exec fill:#2A0A18,stroke:#FB7185,stroke-width:2px,color:#E2E8F0;

    subgraph TIER1 ["Tier 1: Presentation & Client Applications"]
        WEB["Next.js 16.3 Web Portal<br/>(React 19, Tailwind CSS, Desktop 3-Pane + B/S/C/Esc Hotkeys)<br/>Lightweight Charts v5 | DepthLadder | Options BSM | Rule Builder"]:::client
        MOBILE["Flutter Mobile App (com.app.stokvigil)<br/>(Dart 3.2+, CustomPainter Native Charts, Persistent http.Client)<br/>Biometric local_auth | Multi-Broker Auth | Options BSM | Orders"]:::client
    end

    subgraph TIER2 ["Tier 2: Ingress, Security & Cryptographic Vault"]
        INGRESS["Vercel / Cloud Run / Render Ingress<br/>(HTTPS / WSS Termination & GZipMiddleware 1KB+)"]:::gateway
        AUTH_GUARD["JWT Bearer Auth & Zero-Trust IDOR Guard<br/>(get_current_user_id & Single-RTT /api/v1/bootstrap)"]:::gateway
        RATE_LIMIT["Sliding Window Rate Limiter<br/>(120 req/60s | 10,000 Buckets | 60s JWT Cache)"]:::gateway
        VAULT["Fernet AES-256 Vault (vault.py)<br/>(ENCRYPTION_KEY + PBKDF2HMAC SHA-256 Fallback)"]:::gateway
    end

    subgraph TIER3 ["Tier 3: FastAPI Backend & Daemon Orchestration"]
        FASTAPI["FastAPI Async ASGI App (SafeJSONResponse + GZip)<br/>Lifespan Manager | NaN/Inf Sanitizer | HTTP/2 http_pool"]:::app
        ROUTERS["Modular API Routers<br/>/auth | /stocks (+/depth) | /orders (+/basket,/paper) | /market (+/options) | /rules | /cron"]:::app
        SCANNER["5-Min Multi-Tenant Surveillance (agent_runner.py)<br/>(Deduplicated Universe Precompute + Portfolio & Rule Eval)"]:::app
        TICK_WORKER["MarketTickWorker (worker.py) & TickerStreamManager<br/>(2.0s RAM Flush | 60s Order Reconciler | 12h Scrip Master Sync)"]:::app
    end

    subgraph TIER4 ["Tier 4: Quantitative Confluence, Options & Sovereign AI"]
        MATH_CORE["Vectorized Quantitative Engine (50-Stock Chunks)<br/>Camarilla H1-H5/L1-L5 | VWAP ±1σ/±2σ | TTM Squeeze<br/>Location Candlesticks | RVOL | 4-Quadrant OI | BSM Options"]:::quant
        VETO_GATE["12 Hard Institutional Vetoes (15 Rules) & Safe AST Rule Engine<br/>200 EMA | Breadth ADR | Lunch 3.0x | Sector Drag | Earnings<br/>Crude | Short Buildup | MACD | MFI | Illiquidity | Rules"]:::quant
        DEMAT_GUARDIAN["5-State Demat Guardian & 1D 95% Overnight VaR<br/>CAPITAL_PRESERVATION | DEFENSIVE_TRIM | TRAILING_SL<br/>ACCUMULATE_WATCH | HOLD_STEADY"]:::quant
        GEMINI_AI["Gemini 3.5 Flash Lite (google-genai SDK)<br/>Mathematical Sovereignty (Zero Price Math)<br/>&lt;untrusted_external_news&gt; Isolation | Catalyst-Gated"]:::quant
    end

    subgraph TIER5 ["Tier 5: Ultra-Low Latency State & Persistence"]
        RAM_CACHE["Tier-1 Process RAM & O(1) OMS Index<br/>(MarketCacheManager | OmsTriggerIndex <0.05ms | 2,000 FIFO)"]:::state
        UNLOGGED_DB["Tier-2 UNLOGGED Table & Cross-Pod PG Bus<br/>(market_memory_cache + PostgresTickBus LISTEN/NOTIFY)"]:::state
        PGBOUNCER["PgBouncer Pool (Port 6543, Transaction Mode)<br/>statement_cache_size=0 | Advisory Lock 987654321"]:::state
        SUPABASE_PG["Supabase PostgreSQL 15+ Core Store (Consolidated Schema)<br/>InitPlan (SELECT auth.uid()) RLS<br/>profiles | user_credentials | watchlists | stok_alerts | trade_orders | paper_positions | user_strategy_rules | user_devices | cron_locks"]:::state
    end

    subgraph TIER6 ["Tier 6: Multi-Broker OMS Execution & Dispatch"]
        SEBI_ENGINE["SEBI OMS, OCO Brackets, Baskets & ₹2L Paper Sandbox<br/>SL-M Banned (SL-L Enforced) | Max Daily Loss Breaker<br/>Tick Snap (₹0.05/₹0.01) | Circuit & 0.40% Spread Collar"]:::exec
        BROKER_APIS["BrokerRegistry & HTTP/2 Pool + MarketDataRouter<br/>ICICI Breeze | Dhan HQ v2 (+Scrip CSV) | Angel SmartAPI (+Scrip) | Zerodha Kite (+Instruments)<br/>TrueData Failover & Signed Webhook Postbacks"]:::exec
        DISPATCH_ENGINE["Async Notification & Broadcaster Layer<br/>TickBroadcaster (call_soon_threadsafe) + WS /ws/quotes (150ms Batch)<br/>Telegram HTTP/2 (25 msg/s) | FCM Push"]:::exec
        EXCHANGES["Indian Capital Market Infrastructure<br/>NSE, BSE & NFO Matching Engines | NSDL & CDSL"]:::exec
    end

    WEB & MOBILE -->|"WSS / HTTPS + GZip"| INGRESS
    INGRESS --> AUTH_GUARD
    AUTH_GUARD --> RATE_LIMIT
    RATE_LIMIT --> FASTAPI

    FASTAPI --> ROUTERS
    ROUTERS --> VAULT
    ROUTERS --> SCANNER
    SCANNER --> MATH_CORE
    TICK_WORKER <-->|"In-Process RAM (<0.05ms OMS)"| RAM_CACHE
    RAM_CACHE <-->|"2.0s Flush + asyncpg NOTIFY"| UNLOGGED_DB

    MATH_CORE --> VETO_GATE
    VETO_GATE --> DEMAT_GUARDIAN
    DEMAT_GUARDIAN -- "Active Catalysts" --> GEMINI_AI
    DEMAT_GUARDIAN --> DISPATCH_ENGINE
    GEMINI_AI -- "Qualitative Narrative" --> DISPATCH_ENGINE

    ROUTERS & SCANNER <-->|"Port 6543"| PGBOUNCER
    PGBOUNCER <--> SUPABASE_PG

    ROUTERS -->|"SL-L / OCO / Basket / Paper"| SEBI_ENGINE
    SEBI_ENGINE --> BROKER_APIS
    BROKER_APIS -->|"HTTP/2 + Scrip Master"| EXCHANGES
    DISPATCH_ENGINE -->|"WS / SSE / Telegram / FCM / Realtime"| WEB & MOBILE
```

### 2.4 Full-Stack Layer Responsibility Matrix

| Tier | Components & Technologies | Protocols & Ports | Key Architectural Guarantees |
| :--- | :--- | :--- | :--- |
| **Tier 1: Presentation** | **Next.js 16.3 App Router** (`React 19`, `Tailwind CSS 3.4`, `lightweight-charts 5.2`, `DepthLadder`)<br/>**Flutter Mobile** (`Dart >=3.2`, `NativeCandlestickChart CustomPainter`, `local_auth`, persistent `http.Client`) | HTTPS (443), WSS (443), SSE (`text/event-stream`) | Desktop 3-Pane terminal (`B`/`S`/`C`/`Esc` hotkeys), native 60 FPS mobile charts, `OptionsPayoffView`/`Screen`, `OrdersLedger`, `BacktestView`/`Screen` (+ AST Rule Builder & Saved Rules drawer), `150ms` WS coalescing, Dual View Mode, and 6-section SEBI T&C gate. |
| **Tier 2: Ingress & Security** | **FastAPI Middleware** (`GZipMiddleware` 1KB+), `SafeJSONResponse`, **Fernet AES-256 Vault**, Supabase JWT Auth, `SlidingWindowRateLimiter` | HTTPS (443) | Strict IDOR guard (`verify_user_access`), single-RTT `GET /api/v1/bootstrap`, `120 req/60s` sliding-window throttling (10,000 buckets, 60s JWT cache), HSTS/`X-Frame-Options: DENY`/`nosniff`, HMAC postbacks, and fail-closed `ENCRYPTION_KEY`. |
| **Tier 3: App Server & Daemons** | **FastAPI ASGI / Uvicorn**, HTTP/2 `http_pool.py`, `MarketDataRouter`, `MarketTickWorker` (`worker.py`), `TickerStreamManager` | HTTP/1.1 & HTTP/2, WS, SSE | `OmsTriggerIndex` (`_OMS_ASYNC_EXECUTOR`), `TickBroadcaster` (`loop.call_soon_threadsafe`), 5-min scan (`Semaphore(10)`/`Semaphore(20)`), `2.0s` RAM-to-DB flush, `60s` order reconciler, and `12h` Dhan/Angel Scrip Master sync. |
| **Tier 4: Quant Math & AI** | **Vectorized NumPy & Pandas** (50-stock chunks), `options_analytics.py` (BSM), `rule_engine.py` (AST), **Google Gemini** (`gemini-3.5-flash-lite`) | In-Memory, HTTPS | Camarilla `H1–H5`/`L1–L5`, Location-Anchored Candlesticks, 4-Quadrant F&O OI, Live Option Chain + BSM Greeks, 12 Institutional Vetoes (15 Rules), Safe AST custom rules, 1D 95% Overnight VaR, and strict Mathematical Sovereignty (catalyst-gated). |
| **Tier 5: State & Persistence** | **RAM Caches & `OmsTriggerIndex`** + **Supabase `UNLOGGED` Table** (`market_memory_cache`) + **`PostgresTickBus`** (`asyncpg LISTEN/NOTIFY`), **PgBouncer + PostgreSQL 15+** | PostgreSQL Wire (Port 6543), REST | `<0.05ms` RAM trigger index, WAL-bypassed `UNLOGGED` cross-pod state + `stokvigil_ticks` `LISTEN/NOTIFY` bus, `statement_cache_size=0`, advisory lock `987654321`, consolidated SQL schema (`0001_stokvigil_complete_schema.sql`), and `(SELECT auth.uid())` InitPlan RLS. |
| **Tier 6: Execution & Dispatch** | **OMS Engine** (`orders.py`, `oms_trailing_engine.py`, `paper_trading.py`), **BrokerRegistry** (`icici`, `dhan`, `angelone`, `zerodha`), **Telegram HTTP/2 & FCM** | HTTP/2, REST, WS | Mandatory SEBI `SL-L` enforcement (`SL-M` banned), OCO brackets, multi-leg baskets, `₹2L` Paper Sandbox, Max Daily Loss breaker, tick snapping (`₹0.05`/`₹0.01`), circuit & `0.40%` spread checks, CNC/MIS routing, idempotency, `25 msg/s` Telegram & 45m cooldown. |

### 2.5 Operational Dataflow Loops

1. **Real-Time Tick Streaming, PG Bus & O(1) OMS Ratcheting:**  
   `Breeze / Dhan v2 / Angel SmartWS v2` ➔ `TickerStreamManager.on_tick_received()` ➔ `OmsTriggerIndex` (`<0.05ms` RAM check ➔ async `_OMS_ASYNC_EXECUTOR` trailing ratchet / paper fill) + `market_cache.update_live_tick()` + `TickBroadcaster.broadcast_tick()` (`loop.call_soon_threadsafe`) + `PostgresTickBus` (`asyncpg NOTIFY stokvigil_ticks`) ➔ `WS /ws/quotes` & `GET /api/stocks/stream` ➔ `150ms` coalesced Web & Flutter UI updates.
2. **5-Minute Multi-Tenant Surveillance & Rule Webhook Pipeline:**  
   `GitHub Actions` / `POST /api/v1/webhooks/tradingview/{rule_id}` ➔ Step 1: Deduplicated watchlist + NIFTY 50 union precompute in RAM/UNLOGGED cache ➔ Step 2: Per-user Demat, watchlist & active `user_strategy_rules` evaluation + 12 Hard Vetoes (15 Rules) + Overnight VaR ➔ Gemini qualitative narrative (active catalysts only) ➔ `stok_alerts` + FCM + Telegram (45m anti-fatigue) or Paper/Live rule order routing.
3. **Institutional OMS Execution (Single SL-L, OCO Brackets, Baskets & Paper Sandbox):**  
   `Client TradeOrderModal` (Desktop hotkeys / Mobile biometric `local_auth`) ➔ `POST /api/v1/orders/place` or `/basket` (`Bearer JWT` + `X-Idempotency-Key`) ➔ `SL-M` ban, `max_daily_loss_inr` circuit breaker, Circuit Freeze & `0.40%` Spread Collar ➔ Dynamic Tick Snap (`₹0.05` / `₹0.01`) ➔ Virtual Paper Sandbox (`paper_positions` + `paper_cash_balance`) OR Live `BrokerAdapter` (auto-resolved Dhan/Angel EQ & NFO Scrip Master) ➔ `trade_orders` (+ OCO partner linkage), `OmsTriggerIndex` upsert, signed broker postback (`/api/brokers/{broker_id}/postback`), and `60s` reconciler.

---

## 3. Database Schema, Security & Cryptographic Architecture

### 3.1 Cryptographic Storage (`backend/app/vault.py`)
* **Cipher:** AES-256-CBC + HMAC-SHA256 via `cryptography.fernet.Fernet`, configured by `ENCRYPTION_KEY`.
* **Key Derivation:** If `ENCRYPTION_KEY` is not already a 44-character base64 Fernet key ending in `=`, `CryptoVault` derives a 32-byte key via `PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=b'stokvigil_vault_salt_2026', iterations=100_000)`.
* **Production Fail-Closed Rule:** In `ENVIRONMENT` in `("production", "prod")`, a missing, weak, or non-Fernet `ENCRYPTION_KEY` raises `RuntimeError` at startup, and plaintext/PBKDF2 fallback is disabled.
* **Zero-Plaintext Logging (`backend/app/auth.py`):** `SensitiveDataFilter` + `mask_id()` + `mask_telegram_token()` scrub tokens, keys, and UUIDs from application logs.

### 3.2 Row Level Security (RLS) & Credential Hardening
* **InitPlan Optimization (`20261021_optimize_rls_initplan.sql`):** All client-facing RLS policies evaluate `(SELECT auth.uid()) = user_id` (or `id`) so PostgreSQL caches the auth UID once per query as an `InitPlan` rather than scanning row-by-row.
* **Strict Credential Lockdown (`20261107_harden_user_credentials_rls.sql`):** All client `SELECT/INSERT/UPDATE/DELETE` RLS policies on `public.user_credentials` are dropped, and table privileges are explicitly revoked from `anon` and `authenticated`:
  ```sql
  REVOKE ALL ON TABLE public.user_credentials FROM anon;
  REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLE public.user_credentials FROM authenticated;
  GRANT ALL ON TABLE public.user_credentials TO service_role;
  ```
  Client apps query connection status solely through backend `GET /api/user/credentials` (which reads `user_credentials` via the `service_role` client without ever returning decrypted secrets).
* **PgBouncer Connection Pool (`backend/app/db_pool.py`):** Uses `asyncpg` on port `6543` (`min_size=1`, `max_size=10`, `command_timeout=10.0`, `statement_cache_size=0`, `max_inactive_connection_lifetime=180.0`) with automatic Supabase REST fallback if `DATABASE_URL` is unconfigured.

### 3.3 Authoritative Table & Enum Specifications (Net Migration State)

#### Enum: `catalyst_type_enum`
`'BLOCK_DEAL'`, `'EARNINGS_BEAT'`, `'DEBT_CHANGE'`, `'PRICE_BREAKOUT'`, `'NEWS_CATALYST'`, `'VOLUME_SURGE'`, `'TECHNICAL_BREAKOUT'`, `'TRAILING_STOP_TRIGGER'`, `'CUSTOM_RULE_WEBHOOK'`

#### `public.profiles`
*(Protected by `BEFORE UPDATE` trigger `protect_profile_privileged_columns` in `20261210` preventing non-`service_role` edits to `paper_cash_balance`, `max_daily_loss_inr`, `max_portfolio_heat_pct`, `trading_capital_inr`, `role`, `is_admin`.)*
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE` | Supabase Auth User ID (auto-populated by `handle_new_user` trigger) |
| `email` | `TEXT` | `NOT NULL` | User email address |
| `fcm_device_token` | `TEXT` | `NULL` | Firebase Cloud Messaging registration token |
| `fcm_enabled` | `BOOLEAN` | `DEFAULT FALSE` | Mobile push alert toggle |
| `telegram_chat_id` | `TEXT` | `NULL` | Linked Telegram chat identifier |
| `telegram_enabled` | `BOOLEAN` | `DEFAULT FALSE` | Telegram alert toggle |
| `alert_sensitivity` | `TEXT` | `DEFAULT 'HIGH'`, `CHECK IN ('HIGH', 'ALL', 'FII')` | Alert dispatch threshold mode |
| `execution_mode` | `TEXT` | `DEFAULT 'CONFIRM'` *(migration)* / `'INSTANT'` *(bootstrap)*, `CHECK IN ('INSTANT', 'CONFIRM')` | Preferred order workflow mode |
| `tnc_accepted` | `BOOLEAN` | `DEFAULT TRUE` | SEBI risk disclosure acceptance flag |
| `tnc_accepted_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Timestamp of T&C acceptance |
| `demat_auto_sync` | `BOOLEAN` | `DEFAULT FALSE` | Auto-sync Demat holdings into watchlist |
| `paper_cash_balance` | `NUMERIC(14,2)` | `NOT NULL DEFAULT 200000.00` | Virtual Paper Trading Sandbox cash balance (₹2,00,000) |
| `max_daily_loss_inr` | `NUMERIC(12,2)` | `DEFAULT NULL` | Pre-trade OMS daily realized loss circuit breaker threshold |
| `max_portfolio_heat_pct` | `NUMERIC(5,2)` | `DEFAULT 5.0` | Maximum open-risk portfolio heat cap (%) |
| `trading_capital_inr` | `NUMERIC(14,2)` | `DEFAULT NULL` | Capital base for portfolio heat calculation |
| `role` / `is_admin` | `TEXT` / `BOOLEAN` | `'user'` / `FALSE` | Privilege columns (`20261210`) |
| `created_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Last update timestamp |

#### `public.user_credentials` *(Service Role Only)*
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Credential row ID |
| `user_id` | `UUID` | `NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE` | Owning user |
| `broker_id` | `TEXT` | `DEFAULT 'icici'` | Adapter identifier (`icici`, `dhan`, `angelone`, `zerodha`) |
| `encrypted_app_key` | `TEXT` | `NULL` | Optional Fernet-encrypted user client ID / API key |
| `encrypted_secret_key` | `TEXT` | `NULL` | Optional legacy Fernet-encrypted secret |
| `encrypted_session_token` | `TEXT` | `NOT NULL` | Daily Fernet-encrypted broker session/access token |
| `token_date` | `DATE` | `NOT NULL DEFAULT CURRENT_DATE` | IST date token was issued |
| `created_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Update timestamp |

#### `public.user_watchlists`
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Watchlist row ID |
| `user_id` | `UUID` | `NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE` | Owning user |
| `symbol` | `TEXT` | `NOT NULL` | Canonical symbol (`.NS` stripped; `.BO` preserved) |
| `isin` | `VARCHAR(12)` | `NULL` | Depository ISIN primary anchor (`INE...` / `INF...`) |
| `company_name` | `TEXT` | `NULL` | Resolved company name |
| `average_buy_price` | `NUMERIC` | `NULL` | Demat average buy cost basis |
| `quantity` | `INTEGER` | `NULL` | Demat share count held |
| `is_auto_synced` | `BOOLEAN` | `DEFAULT FALSE` | `TRUE` if auto-synced from Demat; `FALSE` if manual |
| `last_synced_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Last Demat reconciliation timestamp |
| `created_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Creation timestamp |
* **Unique Constraints (`20261021_add_isin_and_deduplicate_watchlists.sql`):** `uq_user_watchlists_user_isin UNIQUE (user_id, isin)` and partial unique index `uq_user_watchlists_user_canonical_symbol ON (user_id, UPPER(TRIM(REPLACE(symbol, '.NS', '')))) WHERE isin IS NULL`.

#### `public.stok_alerts`
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Alert UUID |
| `user_id` | `UUID` | `NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE` | Target user |
| `symbol` | `TEXT` | `NOT NULL` | Canonical stock symbol |
| `alert_title` | `TEXT` | `NOT NULL` | Alert headline |
| `catalyst_type` | `catalyst_type_enum` | `NOT NULL` | Catalyst classification enum |
| `impact_score` | `INTEGER` | `CHECK (impact_score BETWEEN 1 AND 100)` | Quantitative confluence score (`1–100`) |
| `factual_reasons` | `TEXT[]` | `NOT NULL DEFAULT '{}'` | Deterministic audit bullet list |
| `metrics_snapshot` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | Immutable metrics, tactical levels, VSA, and VaR snapshot |
| `sent_via_fcm` | `BOOLEAN` | `DEFAULT FALSE` | FCM dispatch status |
| `sent_via_telegram` | `BOOLEAN` | `DEFAULT FALSE` | Telegram dispatch status |
| `created_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Emission timestamp (pruned after 30 days by `pg_cron`) |

#### `public.fii_dii_flows`
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Flow record UUID |
| `trade_date` | `DATE` | `NOT NULL UNIQUE` | NSE trading date |
| `fii_buy_cr` / `fii_sell_cr` / `fii_net_cr` | `NUMERIC` | `DEFAULT 0` | FII/FPI cash market turnover (₹ Cr) |
| `dii_buy_cr` / `dii_sell_cr` / `dii_net_cr` | `NUMERIC` | `DEFAULT 0` | DII cash market turnover (₹ Cr) |
| `combined_net_cr` | `NUMERIC` | `DEFAULT 0` | `FII Net + DII Net` (₹ Cr) |
| `sentiment_bias` | `TEXT` | `NULL` | Classified institutional flow regime |
| `created_at` | `TIMESTAMPTZ` | `DEFAULT NOW()` | Creation timestamp |

#### `public.market_memory_cache` (`UNLOGGED`, RLS `TO service_role` only in `20261210`)
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `key` | `TEXT` | `PRIMARY KEY` | Cache key (`stock:<SYMBOL>`) |
| `value` | `JSONB` | `NOT NULL` | Serialized indicators, levels, and live tick snapshot |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Last RAM-to-DB flush timestamp |

#### `public.trade_orders` (`20261206` + `20261207` + `20261208` + `20261209` + `20261210`)
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Persistent OMS order UUID |
| `user_id` | `UUID` | `NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE` | Owning trader (InitPlan RLS `SELECT`) |
| `broker_id` / `broker_order_id` | `TEXT` | `broker_id DEFAULT 'icici'` | Executing adapter & exchange/broker reference (indexed via `idx_trade_orders_broker_oid`) |
| `idempotency_key` | `TEXT` | `UNIQUE (user_id, idempotency_key) WHERE NOT NULL` | Financial deduplication lock |
| `symbol` / `exchange` / `action` | `TEXT` | `action IN ('BUY', 'SELL')` | Target instrument & order side |
| `order_type` / `product` | `TEXT` | `order_type IN ('MARKET', 'LIMIT', 'SL-L')`, `product IN ('cash', 'margin')` | Execution type (`SL-M` strictly disallowed) & product |
| `quantity` / `filled_quantity` | `INTEGER` | `quantity > 0` | Requested & filled share quantities |
| `price` / `intended_price` / `trigger_price` / `average_fill_price` | `NUMERIC(12,2)` | — | Snapped limit/intended/trigger & realized fill price (`slippage_bps` telemetry) |
| `status` | `TEXT` | `'PENDING' \| 'PENDING_ENTRY' \| 'OPEN' \| 'TRIGGER_PENDING' \| 'PARTIAL' \| 'FILLED' \| 'CANCELLED' \| 'REJECTED'` | Reconciled OMS lifecycle state |
| `is_paper` / `auto_trail_sl` | `BOOLEAN` | `DEFAULT FALSE` | Paper sandbox flag & O(1) trailing SL toggle |
| `parent_order_id` / `oco_partner_order_id` / `basket_id` | `UUID` | FK / nullable | Entry parent, OCO partner leg & multi-leg basket grouping |
| `bracket_role` | `TEXT` | `CHECK IN ('ENTRY', 'TARGET', 'STOP_LOSS')` | OCO bracket leg classification |
| `trailing_sl_rule` / `broker_raw_response` | `JSONB` | `NULL` | Trailing ratchet state & raw broker audit payload |
| `last_reconciled_at` | `TIMESTAMPTZ` | `NULL` | Last 60s reconciler verification timestamp |

#### `public.paper_positions` (`20261206`)
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Virtual position UUID |
| `user_id` / `symbol` / `exchange` | `UUID` / `TEXT` | `UNIQUE (user_id, symbol)` | User & symbol key (InitPlan RLS `SELECT`) |
| `quantity` / `average_buy_price` / `realized_pnl` | `INTEGER` / `NUMERIC` | Defaults `0` | Virtual ₹2,00,000 Sandbox open shares, cost basis & MTM P&L |

#### `public.user_strategy_rules` (`20261208`)
| Column | Type | Constraints / Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Custom rule UUID (also routes `/api/v1/webhooks/tradingview/{rule_id}`) |
| `user_id` | `UUID` | `NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE` | Owning user (`ALL` InitPlan RLS) |
| `name` / `symbol` / `exchange` | `TEXT` | `exchange DEFAULT 'NSE'` | Strategy rule label & target scrip |
| `action` / `order_type` / `quantity` / `product` | `TEXT` / `INTEGER` | `action IN ('BUY','SELL')`, `order_type IN ('LIMIT','SL-L','MARKET')` | Auto/confirm order specification (`SL-M` excluded) |
| `conditions_json` | `JSONB` | `DEFAULT '{"logic":"ALL","clauses":[]}'` | Safe AST structured condition tree (zero `eval()`) |
| `webhook_secret_hash` / `execution_mode` | `TEXT` | `execution_mode IN ('CONFIRM','INSTANT')` | Hashed TradingView webhook secret & confirmation mode |
| `is_paper` / `is_active` / `last_triggered_at` | `BOOLEAN` / `TIMESTAMPTZ` | `is_paper DEFAULT TRUE`, `is_active DEFAULT TRUE` | Paper vs live mode, active toggle & cooldown tracking |

#### `public.user_devices` & `public.cron_locks` (`20261210`)
* **`public.user_devices`**: Multi-device FCM registration (`id`, `user_id`, `device_token`, `platform`, `created_at`, `updated_at`).
* **`public.cron_locks` (`service_role` only)**: Lease-based distributed lock table (`lock_id`, `owner_id`, `expires_at`) safe over PgBouncer Transaction Pooling (`:6543`).

---

## 4. Dual-Tier Market Cache, O(1) OMS RAM & Cross-Pod PG Streaming

```
[ Live Breeze / Dhan v2 / Angel SmartWS Tick / 50-Stock Vectorized Scan ]
                                   |
          +------------------------+------------------------+
          v                                                 v
+-----------------------------------+   +-----------------------------------+
| In-Memory O(1) OmsTriggerIndex    |   | TickBroadcaster & PostgresTickBus |
| - <0.05ms SL-L & trail match      |   | - loop.call_soon_threadsafe()     |
| - Zero blocking DB calls on WS    |   | - asyncpg LISTEN/NOTIFY channel   |
| - Offloads hits to Async Executor |   |   "stokvigil_ticks" across pods   |
+-----------------------------------+   +-----------------------------------+
          |
          v  (Tier-1 RAM caches: MarketCacheManager 900s + _QUOTE_CACHE 2,000 FIFO)
+---------------------------------------------------------------------------+
| Tier 2: Supabase UNLOGGED Table (public.market_memory_cache)              |
| - Flushed every 2.0s during 09:14–15:31 IST by MarketTickWorker           |
| - 60s Order Reconciler + 12h Dhan/Angel EQ & NFO Scrip Master refresh     |
+---------------------------------------------------------------------------+
```

### Native Streaming, Compression & Client Performance Optimizations
* **FastAPI WebSocket (`WS /ws/quotes`) & SSE (`GET /api/stocks/stream`):** Powered by `TickBroadcaster` (`engine/tick_broadcaster.py`), which records subscriber `(queue, event_loop)` pairs (`maxsize=100`, drop-oldest) and wakes async consumers cross-thread via `loop.call_soon_threadsafe(...)`. Multi-worker deployments synchronize via `PostgresTickBus` (`engine/pg_tick_bus.py`) over `asyncpg LISTEN/NOTIFY` (`stokvigil_ticks`).
* **Transport Speed & Cold-Start Optimizations:**
  * `GZipMiddleware(minimum_size=1024)` in `main.py` compresses candles, backtest curves, portfolios, and accuracy ledgers by ~70–85%.
  * `GET /api/v1/bootstrap` hydrates profile, credentials, watchlist quotes, alerts, and FII/DII flows in a single round-trip.
  * `brokers/http_pool.py` shares a persistent HTTP/2 `httpx.Client` pool across Yahoo & broker REST adapters; Yahoo multi-exchange probes run with short-circuiting.
  * `engine/market_data_provider.py` (`MarketDataRouter`) routes market data cleanly across `broker -> TrueData -> Yahoo` providers.
* **Next.js & Flutter Client Coalescing:** Web (`useWatchlistManager.ts`) and Flutter (`WatchlistProvider` + persistent `ApiService._httpClient`) batch WebSocket ticks every `150ms` for smooth 60 FPS updates, fall back to SSE `/api/stocks/stream` + adaptive polling (`120s / 30s / 300s`), and subscribe to Supabase Realtime for `stok_alerts`. Flutter renders interactive charts natively via `CustomPainter` (`NativeCandlestickChart`) without WebView overhead.

---

## 5. Quantitative Technical Engine (Verified Formulas)

All indicator math in `backend/app/technical_engine.py` (1,677 lines) runs vectorized over NumPy/Pandas in **50-stock chunks** (`max_workers=4` download, `max_workers=8` compute), with `_HISTORY_FRAME_CACHE` (max 500 entries, 8h daily / 4m intraday TTL).

### 5.1 Camarilla Pivot Equations (Prior Completed Bar)
Calculated from prior completed daily bar (and `W-FRI` weekly bar for MTF clustering):
$$\text{Range} = \text{High}_{D-1} - \text{Low}_{D-1}$$
$$H_5 = C_{D-1} + (\text{Range} \times 1.1), \quad H_4 = C_{D-1} + \left(\text{Range} \times \frac{1.1}{2}\right), \quad H_3 = C_{D-1} + \left(\text{Range} \times \frac{1.1}{4}\right)$$
$$L_3 = C_{D-1} - \left(\text{Range} \times \frac{1.1}{4}\right), \quad L_4 = C_{D-1} - \left(\text{Range} \times \frac{1.1}{2}\right), \quad L_5 = C_{D-1} - (\text{Range} \times 1.1)$$
*(Also computes `H1/L1` via `1.1/12` and `H2/L2` via `1.1/6`.)*
* **MTF Pivot Clustering (`detect_camarilla_pivot_clustering`):** Flags alignment when Daily `H4` is within `<= 0.35%` of Weekly `H4`/`H3`, or Daily `L4` is within `<= 0.35%` of Weekly `L4`/`L3`.
* **5-Type Camarilla Opening Engine (`classify_camarilla_open`):** `OPEN_ABOVE_H4_BREAKOUT`, `OPEN_BELOW_L4_BREAKDOWN`, `OPEN_INSIDE_VALUE`, `OPEN_IN_UPPER_TRAP_ZONE`, `OPEN_IN_LOWER_TRAP_ZONE`.

### 5.2 Location-Anchored Candlesticks & Wick Rejection (`backend/app/patterns.py`)
* **Patterns:** `INSIDE_BAR`, `NR7_COMPRESSION`, `BULLISH_HAMMER_PINBAR` (+6), `BEARISH_SHOOTING_STAR` (-6), `BULLISH_ENGULFING` (+7), `BEARISH_ENGULFING` (-7), `BULLISH_MORNING_STAR` (+8).
* **Location Anchoring:** Bullish patterns require `Low` within `<= 0.65%` of `{vwap, l3, l4, ema200, ema50, prior_low}`; bearish patterns require `High` within `<= 0.65%` of `{h3, h4, vwap, ema200, prior_high}`. Unanchored candles are flagged `is_unanchored_churn = True` with zero score boost.
* **Upper Wick Rejection:** `upper_wick_ratio = (High - max(Open, Close)) / (High - Low)`. If `>= 0.40` with `CLQ <= 0.50`, flags seller rejection (`<= 0.45` in `deterministic.py` hard-vetoes breakouts).

### 5.3 Volume-Weighted Average Price (VWAP) & Statistical Bands
$$\text{TP}_t = \frac{H_t + L_t + C_t}{3}, \quad \text{VWAP} = \frac{\sum (\text{TP}_t \times V_t)}{\sum V_t}, \quad \sigma_{\text{VWAP}} = \sqrt{\frac{\sum V_t (\text{TP}_t - \text{VWAP})^2}{\sum V_t}}$$
Outputs session-anchored `vwap`, `±1σ`, and `±2σ` bands (`vwap_lower_2s` clamped `>= 0.01`).

### 5.4 John Carter TTM Squeeze, RVOL & Core Oscillators
* **TTM Squeeze (`calculate_ttm_squeeze`):** BB(`20 SMA ± 2.0σ`) inside KC(`20 EMA ± 1.5 ATR_14`); momentum smoothed via 5-period EMA of `Close - ((DonchianMid_20 + SMA_20) / 2)`.
* **Time-of-Day RVOL (`calculate_rvol_and_surge`):** `effective_baseline = 0.60 * tod_median + 0.40 * vol_ma_20`. Surge threshold is `2.0x` standard and `2.25x` (`11:45–13:15 IST`) in `technical_engine.py`, while `deterministic.py` enforces a hard `3.0x` RVOL hurdle across `11:30–13:30 IST`.
* **Additional Signals:** Wilder `RSI(14)` across `5m/15m/1d` + 10-bar RSI Divergence, `MACD(12, 26, 9)`, Wilder `ADX(14)` (`>= 25` strong trend, `< 20` choppy), 20-bar Relative Strength vs NIFTY 50, 15m ORB, Circuit Freeze Lock (`|H - L| < 1e-4` & `|chg| >= 1.90%`), and Wyckoff `CLQ = (Close - Low) / (High - Low)`.

### 5.5 NSE Derivatives OI, Option Chain & Bhavcopy Flow
* **`derivatives_tracker.py` (300s cache):** Classifies futures 4-quadrant dynamics when `|price_chg| >= 0.25%` and `|oi_chg| >= 1.5%`: `LONG_BUILDUP` (`+10`), `SHORT_COVERING` (`+3`), `SHORT_BUILDUP` (`-12`, hard BUY veto), `LONG_UNWINDING` (`-10`, triggers Demat `DEFENSIVE_TRIM_ALERT`).
* **`flow_tracker.py` (900s cache):** Filters NSE Option Chain to front-month expiry (`expiryDates[0]`) for PCR, Max Pain, and strike walls; parses NSE delivery bhavcopy (`sec_bhavdata_full_*.csv`, 12h cache) for `SMART_MONEY_ABSORPTION` vs `OPERATOR_CHURN_TRAP`.

---

## 6. Adaptive 4-Pillar Confluence Engine & Hard Institutional Vetoes

`backend/app/engine/deterministic.py` computes a `0–100` composite confluence score by renormalizing weights across available (non-missing) pillars:

| Analytical Pillar | `BALANCED_NORMAL` | `HIGH_VOLATILITY_DEFENSIVE` (`VIX > 16.5` or `ADR < 0.8` or missing) | `BULL_MOMENTUM` (`ADR >= 1.2` and `VIX <= 14.5`) |
| :--- | :---: | :---: | :---: |
| **Technical Momentum** | 30% | 15% | 40% |
| **Order Flow & Derivatives** | 25% | 35% | 30% |
| **Fundamentals & Forensics** | 25% | 35% | 15% |
| **Catalysts & Sentiment** | 20% | 15% | 15% |

* **Initial Thresholds:** `BUY_WATCH` if `confluence_score >= 72` (or `CAMARILLA_L3_BOUNCE` in range regime); `SELL_WATCH` if `directional_score <= 40` or `confluence_score <= 38`.

### 6.1 The Hard Institutional Vetoes (`BUY_WATCH` ➔ `HOLD_NEUTRAL`)
1. **Macro Trend, Volatility, Breadth & Sector Laggard Veto:** Below Daily 200 EMA, `allow_breakout_trades = False` (`VIX > 24`), `ADR < 0.60`, or `sector_rs <= -3.5`.
2. **VWAP `+2σ` Exhaustion Trap:** `price > vwap_upper_2s` and `rsi_15m >= 76.0`.
3. **Camarilla Gap-Up Fade / Unclosed Candle:** Opening gap `>= 1.0%` near/above `H4` fading below `H4`/VWAP, `ORB_UPPER_WICK_REJECTION`, or unclosed 15m candle.
4. **Market Regime Switcher:** Range-bound regime (`ADX < 20`, `VIX < 14.5`, `RVOL < 2.2`) vetoes breakout chasing while allowing `CAMARILLA_L3_BOUNCE`.
5. **Upper Wick Seller Rejection:** `upper_wick_ratio >= 0.40` with `CLQ <= 0.45`, or `BEARISH_SHOOTING_STAR`.
6. **Forward Corporate Earnings 48-Hour Lockout:** `0 <= days_to_earnings <= 2` (`corporate_calendar.py`).
7. **Brent Crude Commodity Shock:** Overnight Brent surge `>= 3.0%` (`>= 2.5%` penalizes margin-sensitive sectors like Paints/Auto/OMCs/Aviation).
8. **Top-Down Sector Drag Gatekeeper:** Parent sector index negative and lagging Nifty by `< -0.40%`.
9. **Derivatives Short Buildup Veto:** `SHORT_BUILDUP` futures flow strictly blocks long entries.
10. **Lunch-Hour Trap Blocker (`11:30–13:30 IST`):** Blocks breakout entries unless `RVOL >= 3.0x`.
11. **Veto Filter #6 — Bid-Ask Spread & Illiquidity Gatekeeper:** Rejects thin scrips (`turnover < ₹5.0 Cr` or `spread > 0.25%` NSE; `turnover < ₹2.0 Cr` or `spread > 0.40%` BSE).

*(Note: Macro Uptrend `> 200 EMA` also vetoes false `SELL_WATCH`/`CAPITAL_PRESERVATION_EXIT` alerts unless confirmed by severe breakdown, block dump, `directional_score <= 40`, or market distribution `ADR < 0.80` / `Nifty <= -0.50%`.)*

### 6.2 5-State Demat Portfolio Risk Lifecycle & Overnight VaR
* 🔴 **`CAPITAL_PRESERVATION_EXIT`:** `pnl <= -3.5%` or severe breakdown / `L4` break.
* 🟡 **`DEFENSIVE_TRIM_ALERT`:** Institutional block dump, multiday breakdown, `price < VWAP & <= -0.8% & pnl < 3.0%`, or `LONG_UNWINDING`.
* 🟢 **`TRAILING_SL_ALERT`:** `pnl >= 5.0% & rsi_15m > 72.0` with Chandelier ATR trailing stop (`2.0x` ATR if high-beta, `1.5x` ATR standard).
* 🔵 **`ACCUMULATE_WATCH`:** `BUY_WATCH & score >= 72 & pnl >= 0.0%` (strict anti-averaging-down enforcement).
* ⚪ **`HOLD_STEADY`:** Healthy trend within volatility bands.
* **High-Beta Buffers (`compute_tactical_levels`):** Applies `0.25 * ATR` buffer on high-beta/event days (`VIX >= 18`, `beta >= 1.25`, `IER >= 1.25`, or event day) vs `0.10 * ATR` standard.
* **1-Day 95% Parametric Overnight VaR:**
  $$\text{Estimated VaR \%} = 1.65 \times \text{clamp}(\beta, 0.5, 3.0) \times \frac{\text{India VIX}}{15.87}$$
  Returned as `overnight_risk` (`has_gap_risk`, `estimated_var_pct`, `india_vix`, `stock_beta`, `guidance`) whenever `VIX >= 17.5` or `estimated_var_pct >= 2.5%`.

### 6.3 Demat Auto-Sync & Sold Stock Reconciliation (`engine/portfolio_sync.py`)
* Syncs Demat holdings (`average_buy_price`, `quantity`, `isin`, `company_name`) into `user_watchlists` (`is_auto_synced = TRUE`).
* Automatically deletes stale `is_auto_synced = TRUE` rows when holdings are fully exited (`quantity == 0` or absent), while preserving user-curated manual watchlist rows (`is_auto_synced = FALSE`).

---

## 7. Broker Adapters, Institutional OMS, SEBI Guardrails & Client Parity

### 7.1 Broker Adapter Subsystem, HTTP/2 Pool & Scrip Master (`backend/app/brokers/`, `engine/security_master.py`)
* **`BaseBrokerAdapter` (`base.py`):** Common interface for `get_login_url()`, `save_credentials()`, `fetch_holdings()`, `fetch_quote_depth()`, `fetch_funds()`, `calculate_basket_margin()`, `place_order()`, `modify_order()`, `cancel_order()`, `fetch_order_book()`, `validate_session()`, and live streaming hooks.
* **`BrokerRegistry` (`registry.py`) & `http_pool.py`:** Registers active adapters `icici` (`IciciBrokerAdapter`), `dhan` (`DhanBrokerAdapter`), `angelone` (`AngelBrokerAdapter`), and `zerodha` (`ZerodhaBrokerAdapter`), sharing persistent HTTP/2 `httpx.Client` connections via `http_pool.py` alongside `MarketDataRouter` (`broker -> truedata -> yahoo`). Remaining placeholder: `upstox`.
* **Automated Daily Scrip Master Resolver (`security_master.py`):** Loads ICICI codes (`EQUITY_L.csv` + `SecurityMaster.zip`), Dhan CSV Security IDs (`EQ` & `NFO`), Angel One JSON instrument tokens (`EQ` & `NFO`), and Zerodha Kite `instruments` CSV tokens (`EQ` & `NFO`) in O(1) RAM with scheduled `12h` refreshes inside `worker.py`.
* **Active Adapters:**
  * `icici_adapter.py`: ICICI Breeze Connect (`BreezeConnect`), Master App Publisher keys, live WebSocket tick streaming, 5-level DOM depth, funds, Demat + NSE/BSE tradebook average price sync, and OMS orders.
  * `dhan_adapter.py`: Dhan HQ API v2 (`https://api.dhan.co/v2`), Dhan binary WebSocket v2 + automated CSV Scrip ID lookup, 5-level DOM depth, margin calculator + fundlimit, holdings, order book, and `STOP_LOSS`/`LIMIT`/`MARKET` orders with explicit `SL-M` ban.
  * `angel_adapter.py`: Angel One SmartAPI (`https://apiconnect.angelbroking.com`), SmartWS v2 binary quotes + automated JSON Scrip Token lookup, 5-level DOM depth, batch margin + RMS funds, holdings, order book, and orders with explicit `SL-M` ban.
  * `zerodha_adapter.py`: Zerodha Kite Connect v3 (`https://api.kite.trade`), SHA-256 `request_token` exchange + direct `access_token` vaulting, KiteTicker binary WebSocket, automated instruments CSV token resolution, 5-level `/quote` depth, `/margins/baskets` SPAN+Exposure preview, `/user/margins`, holdings, order book, and orders with explicit `SL-M` ban.

### 7.2 Institutional OMS, Portfolio Heat, Margin Preview & Slippage (`routers/orders.py`, `oms_trailing_engine.py`, `paper_trading.py`)
1. **Strict `SL-M` Ban & Buy-Hedge-First Basket Execution:** `SL-M` / `STOPLOSS_MARKET` rejected in `PlaceOrderRequest` and broker adapters. `POST /api/brokers/{broker_id}/margin-preview` calculates unhedged vs hedged SPAN+Exposure margin and capital utilization %; `POST /api/v1/orders/basket` defaults `hedge_first=True` so `BUY` hedge legs execute before `SELL` short legs.
2. **Open-Risk Portfolio Heat Cap (`max_portfolio_heat_pct`) & Daily Loss Breaker:** `compute_portfolio_heat()` sums `|Entry - SL| * Qty` across active positions/stops against `trading_capital_inr` (blocking new risk-increasing entries over the cap, while always permitting risk-reducing exits) alongside `max_daily_loss_inr`.
3. **O(1) RAM Trailing SL Engine (`oms_trigger_index.py`, `oms_trailing_engine.py`):** Evaluates incoming ticks in `<0.05ms` RAM (`_OMS_ASYNC_EXECUTOR`) and ratchets trailing `SL-L` orders (`auto_trail_sl`) without blocking broker WS reader threads.
4. **Virtual Paper Trading Sandbox (`paper_trading.py`) & Signal-to-Fill Slippage Telemetry:** Simulates execution and friction on `public.paper_positions` (`₹2,00,000` default); tracks `intended_price` vs `average_fill_price` (`slippage_bps`) across Paper, postbacks, and `60s` reconciler with per-broker aggregates in `GET /api/v1/orders`.
5. **Circuit & Liquidity Collar, CNC/MIS, Idempotency, Deferred OCO & 15:15 MIS Square-Off:** Blocks `BUY` on `UPPER_CIRCUIT`, `SELL` on `LOWER_CIRCUIT`, and `MARKET` orders when `bid_ask_spread_pct > 0.40%`; auto-detects unheld short `margin` (MIS) warnings; deduplicates via `X-Idempotency-Key` (`120s` / `15s` auto fingerprint); defers OCO exit legs (`PENDING_ENTRY`) until parent entry fills; accepts `X-Postback-Secret` broker postbacks; reconciles open broker orders + OCO cancellations every `60s`; and executes a `15:15 IST` MIS auto-square-off sweep in `worker.py` (using dynamic NSE holiday schedules from `nseindia.com/api/holiday-master`).

### 7.3 Client Feature Parity Notes
* **Web Portal (`web_portal`):** `Next.js 16.3` / `React 19` Desktop 3-Pane terminal (`B`/`S`/`C`/`Esc` hotkeys, lazy-loaded tabs, `/api/runtime-config`, single-RTT `/api/v1/bootstrap`, `150ms` WS coalescing) featuring `LightweightCandleChart`, `DepthLadder`, `OptionsPayoffView`, `OrdersLedgerView`, `ConfluenceRadar`, `BacktestView` (Single + Walk-Forward + Safe AST Custom Rule Builder & Saved Rules drawer), `AuditLedgerView`, `ShareAlphaCardModal` (1080×1080 PNG), `IciciKeyModal` (ICICI/Dhan/Angel/Zerodha), `TradeOrderModal` (Live + Paper + OCO), and `localStorage` Dual View Mode (`[⚡ Prop Desk | 🔰 Beginner]`).
* **Flutter Mobile (`mobile_app`):** Native `CustomPainter` charts (`NativeCandlestickChart`, zero WebView overhead), persistent `ApiService._httpClient`, `150ms` WS coalescing, biometric `local_auth` order confirmation, `StockDetailBottomSheet` (`DepthLadder` 5-level DOM), `OrdersLedgerSheet`, `OptionsPayoffScreen` (Live Option Chain + BSM Greeks + Basket Execution), `BacktestScreen` (Single + Walk-Forward + Single-Clause AST Rule Builder + Saved Rules drawer), `IciciCredentialsScreen` (ICICI/Dhan/Angel/Zerodha), `AuditLedgerScreen`, `FcmService`, and `Beginner`/`Prop Desk` toggle.

---

## 8. AI Sovereignty, Options BSM, AST Rules, Notifications & Auditability

### 8.1 Gemini AI Sovereignty (`backend/app/engine/gemini_ai.py`)
* Calls `google-genai` (`gemini-3.5-flash-lite` -> `gemini-2.0-flash` -> `gemini-1.5-flash`).
* Invoked **only** when `check_has_active_catalyst()` passes.
* External news titles are sanitized and isolated inside `<untrusted_external_news>` XML blocks.

### 8.2 Option Chain BSM Analytics & Safe AST Rule Engine (`options_analytics.py`, `rule_engine.py`)
* **Option Chain & BSM Payoff Engine (`engine/options_analytics.py`):** Serves live broker/NSE Option Chain IV/OI/Bid/Ask (`GET /api/market/options/chain`) with writer-payout-minimized Max Pain and dynamic F&O lot-size resolution (`resolve_fno_lot_size` + live NSE `marketLot`), and computes multi-leg BSM Greeks ($\Delta, \Gamma, \Theta, \text{Vega}$), Newton-Raphson/bisection IV solver, payoff curves, breakevens, and max profit/loss (`POST /api/market/options/payoff`), feeding one-click multi-leg execution (`POST /api/v1/orders/basket`).
* **Zero-`eval()` AST Custom Rule Builder (`engine/rule_engine.py`, `routers/rules.py`):** Evaluates structured JSON condition trees safely against deterministic indicators (`RSI`, `VWAP`, `EMA`, `ADX`, `RVOL`, `CLQ`, Camarilla pivots), runs historical simulations (`POST /api/v1/rules/backtest`), persists rules in `public.user_strategy_rules`, and triggers live/paper evaluations from both 5-minute scans and TradingView webhooks (`POST /api/v1/webhooks/tradingview/{rule_id}`).

### 8.3 Notification Delivery & Anti-Fatigue (`notifications.py`, `alert_limiter.py`)
* **Telegram Bot:** Persistent `httpx.AsyncClient(http2=True)` with `25 msg/s` (`0.04s` interval) leaky-bucket background queue and HTTP `429` retry backoff; chart deep links route to `{WEB_PORTAL_URL}/chart`.
* **Firebase Cloud Messaging (FCM):** High-priority push delivery on channel `stokvigil_high_priority_alerts`.
* **45-Minute Cooldown (`2700s`):** Per `(user_id, symbol)` throttling, bypassed immediately for Tier-1 catalysts, critical Demat defense states, `impact_score >= 88`, or directional bias flips.

### 8.4 Audited Accuracy Ledger & Vectorized Backtester
* **`accuracy_verifier.py` (`/api/market/accuracy-ledger`, `/api/user/accuracy-stats`):** Evaluates subsequent OHLCV bars (`15m` candles for alerts `<= 55` days old; no lookback bias on empty post-alert bars) for `TARGET_1_REACHED`, `STOP_LOSS_DEFENDED`, `OPEN_MONITORING`, +1.0R trailing ratchets, `signed_realized_r`, and overnight gap slippage.
* **`backtester.py` (`/api/market/backtest`, `/api/market/portfolio-backtest`):** Simulates `camarilla_breakout`, `confluence_trend`, and chronological walk-forward multi-symbol portfolios (`max_concurrent_positions`, IS->OOS `atr_sl_mult` optimization, 1,000-run Monte Carlo DD) with Indian market friction (slippage bps, ₹40 flat brokerage, STT, `0.00307%` NSE fees, GST, SEBI charges, stamp duty, and `₹15.93` delivery DP charges).

---

## 9. Scheduled Pipelines & Automated Cron Timings (IST, Mon–Fri)

| Timing (IST) | Trigger / Workflow | Target / Action |
| :--- | :--- | :--- |
| **08:30 AM** (`03:00 UTC`) | Supabase `pg_cron` (`stokvigil_daily_alert_prune`) | Executes `public.prune_historical_stok_alerts(30)` daily. |
| **08:50 AM** (`03:20 UTC`) | `.github/workflows/morning_token_reminder.yml` | `POST /api/cron/morning-token-reminder` — reminds expired broker sessions & pre-syncs valid Demat portfolios. |
| **09:00 AM** (`03:30 UTC`) | `.github/workflows/pre_market_war_room.yml` | `POST /api/cron/pre-market-briefing` — computes GIFT Nifty/global cues/Brent crude/FII-DII, dispatches brief, and triggers 30-day alert pruning. |
| **09:14 AM – 03:31 PM** | `python -m app.worker` (`MarketTickWorker`) | Streams live ticks, runs O(1) `OmsTriggerIndex`, flushes RAM to `market_memory_cache` (`2.0s`), reconciles open orders/OCO brackets (`60s`), and refreshes Dhan/Angel Scrip Masters (`12h`). |
| **09:15 AM – 03:30 PM** | `.github/workflows/5min_cron.yml` (Every 5 min) | `POST /api/cron/multi-user-scan` — executes deduplicated RAM precompute + multi-tenant portfolio/watchlist/custom-rule evaluation. |
| **03:45 PM** (`10:15 UTC`) | `.github/workflows/post_market_summary.yml` | `POST /api/cron/post-market-summary` — dispatches closing regime, sector leaders/laggards, FII/DII flows, and audited accuracy scorecard. |

---

## 10. Complete Verified API Reference

| Method | Endpoint | Auth / Guard | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/healthz` | None | Zero-dependency container readiness probe (`{"status": "ok"}`). |
| `GET` | `/` | None | Root service heartbeat & non-advisory operational status. |
| `GET` | `/chart` | None | `307` redirect to `{WEB_PORTAL_URL}/chart?symbol=...&exchange=...`. |
| `GET` | `/api/health/db` | None | Verifies PgBouncer (port 6543) pool or Supabase REST fallback status. |
| `GET` | `/api/v1/bootstrap` | Bearer JWT + IDOR | Single-RTT initial state hydration (profile, credentials, quotes, alerts, FII/DII). |
| `GET` | `/api/stocks/search` | Rate Limited | Searches NSE/BSE equities via Yahoo Finance (max 5 results). |
| `GET` | `/api/stocks/validate` | Rate Limited | Validates symbol against ISIN Security Master + Yahoo chart/fast_info. |
| `GET` | `/api/stocks/quotes` | Rate Limited | Batch quotes with Camarilla levels, VWAP, `liquidity_info`, `overnight_risk` (2,000 FIFO cache). |
| `GET` | `/api/stocks/{symbol}/depth` | Rate Limited | 5-level DOM bid/ask market depth ladder (live broker with simulated spread fallback). |
| `GET` | `/api/stocks/stream` | Rate Limited | FastAPI SSE live tick & snapshot stream (`event: snapshot`, `event: tick`, 15s keep-alive). |
| `WS` | `/ws/quotes` | None | Primary low-latency WebSocket ticker stream (`{"action": "subscribe", "symbols": [...]}`). |
| `GET` | `/api/stocks/{symbol}/analysis` | Rate Limited | Full 4-pillar technical, derivatives, flow, forensics, liquidity & overnight risk breakdown. |
| `GET` | `/api/stocks/candles` | Rate Limited | OHLCV candles (`1m/5m/15m/1h/1d`) with VWAP bands, TTM Squeeze, Chandelier SL & Camarilla. |
| `POST` | `/api/v1/orders/place` | Bearer JWT + IDOR | Idempotent single / OCO bracket OMS routing (`SL-M` banned, Daily Loss & Portfolio Heat Caps, Paper/Live). |
| `POST` | `/api/v1/orders/basket` | Bearer JWT + IDOR | Atomic multi-leg basket execution (`basket_id` grouped) with Buy-Hedge-First leg ordering. |
| `POST` | `/api/brokers/{broker_id}/margin-preview` | Bearer JWT + IDOR | Live NSE SPAN + Exposure margin, hedge benefit & capital utilization % preview before basket submit. |
| `GET` | `/api/v1/orders` | Bearer JWT + IDOR | Persistent OMS ledger (`public.trade_orders`), directional `slippage_summary` (`bps`/`₹`) & `portfolio_heat`. |
| `POST` | `/api/v1/orders/{order_id}/modify` | Bearer JWT + IDOR | Modifies pending/trigger order price, trigger_price, or quantity + syncs `OmsTriggerIndex`. |
| `POST` | `/api/v1/orders/{order_id}/cancel` | Bearer JWT + IDOR | Cancels open order across broker/paper ledger + cleans up `OmsTriggerIndex`. |
| `POST` | `/api/brokers/{broker_id}/postback` | HMAC Postback Secret | Ingests broker webhook execution updates and auto-cancels OCO partners. |
| `GET` | `/api/v1/paper/portfolio` | Bearer JWT + IDOR | Fetches virtual ₹2,00,000 Paper Sandbox cash balance, open positions, and MTM P&L. |
| `POST` | `/api/v1/paper/reset` | Bearer JWT + IDOR | Resets virtual paper cash balance (`₹2,00,000`) and clears open paper positions. |
| `GET` | `/api/user/profile` | Bearer JWT + IDOR | Fetches user profile preferences and notification settings. |
| `POST` | `/api/auth/register-device` | Bearer JWT + IDOR | Upserts FCM token, Telegram chat ID, sensitivity, execution mode, Demat sync & T&C. |
| `GET` | `/api/brokers` | None | Lists active (`icici`, `dhan`, `angelone`, `zerodha`) & upcoming (`upstox`) broker adapters. |
| `GET` | `/api/broker/{broker_id}/login-url` | None | Generates broker OAuth/login URL (also aliased at `/api/brokers/{broker_id}/login-url`). |
| `GET` | `/api/user/credentials` | Bearer JWT + IDOR | Checks today's IST broker session validity without returning secrets. |
| `POST` | `/api/user/credentials` | Bearer JWT + IDOR | Encrypts & saves daily broker session token via Fernet vault. |
| `POST` | `/api/user/delete-account` | Bearer JWT + IDOR | Deletes user credentials, watchlists, devices, profile, and Supabase Auth user. |
| `GET` | `/api/user/portfolio` | Bearer JWT + IDOR | Fetches live Demat holdings, cost-basis P&L, fundamentals, and auto-syncs watchlist. |
| `GET` | `/api/user/alerts` | Bearer JWT + IDOR | Fetches user's alert history from `stok_alerts`. |
| `GET` | `/api/user/accuracy-stats` | Bearer JWT + IDOR | Computes verified hit rate and conviction stats over latest 100 user alerts. |
| `GET` | `/api/market/backtest` | Rate Limited + JWT | Vectorized historical strategy backtester (`camarilla_breakout`, `confluence_trend`). |
| `POST` | `/api/market/backtest` | Rate Limited + JWT | POST interface for single-symbol strategy backtesting. |
| `POST` | `/api/market/portfolio-backtest` | Rate Limited + JWT | Multi-symbol Walk-Forward portfolio & sector-sizing backtester. |
| `GET` | `/api/market/options/chain` | Rate Limited | Live multi-strike Option Chain with OI, IV, Bid/Ask, PCR & Max Pain (`options_analytics.py`). |
| `POST` | `/api/market/options/payoff` | Rate Limited | Computes BSM Greeks ($\Delta, \Gamma, \Theta, \text{Vega}$) & multi-leg expiry/target payoff curve. |
| `GET` | `/api/market/fii-dii-flows` | Rate Limited | Daily FII/DII cash turnover & sentiment history (`fii_dii_flows`). |
| `GET` | `/api/market/accuracy-ledger` | Rate Limited | Public audited accuracy ledger across latest 50 alerts (5-min RAM cached). |
| `GET` | `/api/market/cache-stats` | Tiered Admin/Secret | Cache telemetry (`X-Admin-Secret`, `X-Cron-Secret`, or admin JWT unlocks symbol list). |
| `GET` | `/api/v1/rules` | Bearer JWT + IDOR | Lists saved custom AST strategy rules (`public.user_strategy_rules`). |
| `POST` | `/api/v1/rules` | Bearer JWT + IDOR | Creates a custom AST strategy rule + generates webhook secret hash. |
| `PATCH` | `/api/v1/rules/{rule_id}` | Bearer JWT + IDOR | Toggles active status or updates custom strategy rule parameters. |
| `DELETE` | `/api/v1/rules/{rule_id}` | Bearer JWT + IDOR | Deletes a saved custom strategy rule. |
| `POST` | `/api/v1/rules/backtest` | Rate Limited + JWT | Backtests an AST custom condition tree deterministically over OHLCV history. |
| `POST` | `/api/v1/webhooks/tradingview/{rule_id}` | Rate Limited + Secret | Validates webhook secret and executes paper or confirm-mode rule order routing. |
| `POST` | `/api/cron/multi-user-scan` | `X-Cron-Secret` | 5-minute multi-tenant market & custom-rule scan (advisory lock `987654321`). |
| `POST` | `/api/cron/morning-token-reminder` | `X-Cron-Secret` | 08:50 AM IST token expiration reminder & valid Demat pre-sync. |
| `POST` | `/api/cron/pre-market-briefing` | `X-Cron-Secret` | 09:00 AM IST war-room global cues & FII/DII brief + 30d alert pruning. |
| `POST` | `/api/cron/post-market-summary` | `X-Cron-Secret` | 03:45 PM IST closing regime, sector leaderboard & accuracy digest. |
| `POST` | `/api/telegram/webhook` | Webhook Secret | Validates `X-Telegram-Bot-Api-Secret-Token` (`hmac.compare_digest`) & links `/start <USER_ID>`. |
