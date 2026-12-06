<div align="center">

# ⚡ StokVigil AI
### Institutional Quantitative Equity Surveillance & Automated Demat Risk Engine

**Stop gambling on speculative tips. Trade alongside institutional order flow with mathematical certainty.**

[![Architecture](https://img.shields.io/badge/Architecture-4--Pillar%20Confluence-00E5FF?style=for-the-badge&logo=diagramsdotnet&logoColor=white)](#-full-stack-system-architecture)
[![Streaming](https://img.shields.io/badge/Real--Time-WS%20%2B%20SSE%20%3C5ms-FF6D00?style=for-the-badge&logo=fastapi&logoColor=white)](#7--real-time-native-streaming-architecture-5ms-cross-pod-latency)
[![Backend](https://img.shields.io/badge/FastAPI-Python%203.11+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](#-tech-stack)
[![Web](https://img.shields.io/badge/Next.js%2016-App%20Router-black?style=for-the-badge&logo=next.js&logoColor=white)](#-tech-stack)
[![Mobile](https://img.shields.io/badge/Flutter-Dart%203.2+-02569B?style=for-the-badge&logo=flutter&logoColor=white)](#-tech-stack)
[![Database](https://img.shields.io/badge/Supabase-PostgreSQL%2015+-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](#-tech-stack)
[![Compliance](https://img.shields.io/badge/SEBI-Non--Advisory%20Mandate-2E7D32?style=for-the-badge&logo=checkmarx&logoColor=white)](#-regulatory-disclaimer)

[Explore Features](#-key-features) • [Real-Time Streaming](#7--real-time-native-streaming-architecture-5ms-cross-pod-latency) • [Full-Stack Architecture](#-full-stack-system-architecture) • [Live Flow](#-sequence-diagram) • [Quickstart Guide](#-installation-steps) • [Audit Ledger](#6--100-transparent-audited-accuracy-ledger)

</div>

---

## 🎯 Purpose & Goal: Why StokVigil AI?

> According to SEBI's official study on Indian capital markets, **over 93% of active retail intraday traders and derivative market participants suffer consistent net losses**.

The retail market is plagued by three fatal pitfalls:
1. **Unverified Stock "Tips" & Social Hype:** Retail capital gets lured into chasing speculative rumors and unverified signals right when institutional operators are offloading inventory.
2. **The "Averaging Down" Trap:** When a trade goes into loss, emotional retail investors buy more shares of falling stocks, magnifying drawdowns until their Demat accounts are devastated.
3. **Execution Traps & Liquidity Fakeouts:** Midday liquidity lulls (11:30–13:30 IST) are notorious for false breakouts. Furthermore, using Stop-Loss Market (SL-M) orders exposes traders to violent freak-trade slippage.

### 🛡️ The StokVigil Edge: Institutional Mathematics Over Emotions

**StokVigil AI (`com.app.stokvigil`)** transforms retail Demat accounts into disciplined institutional desks using deterministic Python math, real-time delivery/derivatives order flow, and automated risk enforcement:

| Retail Trader Reality | The StokVigil Institutional Superpower |
| :--- | :--- |
| **Guesses support and resistance** using subjective trendlines. | **Calculates static Camarilla Pivots ($H_1 \dots H_5 / L_1 \dots L_5$)** and Volume-Weighted Average Price (VWAP) $\pm 1\sigma / \pm 2\sigma$ statistical bands. |
| **Averages down** on losing positions, compounding capital erosion. | **Enforces the 5-State Portfolio Lifecycle:** Triggers `CAPITAL_PRESERVATION_EXIT` on $L_4$ breaks or $\le -3.5\%$ P&L, and restricts `ACCUMULATE_WATCH` strictly to profitable positions ($\ge 0\%$ P&L). |
| **Gets trapped in false midday breakouts** during institutional lunch lulls. | **Activates the 11:30–13:30 IST Lunch-Hour Trap Blocker:** Demands a 3.0x RVOL hurdle to confirm valid momentum. |
| **Blind to big-money operations** and institutional distribution. | **Parses official NSE delivery bhavcopies & front-month option chains:** Evaluates Wyckoff Close Location Quotient (CLQ), PCR, Max Pain, and 4-quadrant futures OI. |
| **Vulnerable to broker API leaks & developer key hassles.** | **Pure Master App Publisher Model:** Zero developer account setup for users. Authenticate securely via daily broker session tokens encrypted in a Fernet AES-256 vault. |

---

## 🌟 Key Features

### 1. 📐 Mathematical Surveillance Engine
* **Full Camarilla Equation Expansion ($H_1 \dots H_5$ & $L_1 \dots L_5$):** Volatility boundaries computed from prior completed bar Range (`High - Low`): $H_5$ Expansion, $H_4$ Breakout Trigger, $H_3$ Mean Reversion, $L_3$ Floor, $L_4$ Hard Breakdown Stop, and $L_5$ Capitulation.
* **Multi-Timeframe (MTF) Pivot Clustering:** Checks alignment between Daily $H_4/L_4$ and Weekly (`W-FRI`) $H_3/H_4/L_3/L_4$ levels within $\pm 0.35\%$.
* **5-Type Camarilla Opening Engine:** Classifies morning opens into `OPEN_INSIDE_VALUE`, `OPEN_ABOVE_H4_BREAKOUT`, `OPEN_BELOW_L4_BREAKDOWN`, `OPEN_IN_UPPER_TRAP_ZONE`, or `OPEN_IN_LOWER_TRAP_ZONE`.
* **Location-Anchored Candlestick Morphology & Wick Rejection:** Detects Hammers/Pinbars, Shooting Stars, Bullish/Bearish Engulfing, Morning Stars, Inside Bars, and NR7 compression. Requires patterns to anchor within $\le 0.65\%$ of institutional zones (`VWAP`, $L_3/L_4$, $H_3/H_4$, 50/200 EMA, prior High/Low) and flags upper wick rejection ($\ge 40\%$ upper shadow with $CLQ \le 0.50$).
* **VWAP Statistical Dispersion Bands:** Session-anchored VWAP with $\pm 1\sigma$ and $\pm 2\sigma$ bands to spot overbought exhaustion and value zones.
* **John Carter's TTM Squeeze:** Tracks Bollinger Band (20 SMA, $2.0\sigma$) compression inside Keltner Channels (20 EMA, 1.5 ATR-14), smoothed via 5-period EMA momentum.
* **Time-of-Day RVOL & Midday Hardening:** Compares live cumulative volume to historical minute-matched volume (`0.60 * tod_median + 0.40 * vol_ma_20`), raising surge thresholds to 2.25x (`11:45–13:15 IST`) and enforcing a hard 3.0x RVOL Lunch-Hour Trap Blocker (`11:30–13:30 IST`).
* **Wyckoff Volume Spread Analysis (VSA):** Evaluates Close Location Quotient ($CLQ = \frac{\text{Close} - \text{Low}}{\text{High} - \text{Low}}$) alongside NSE delivery bhavcopy percentages (`sec_bhavdata_full_*.csv`) to distinguish `SMART_MONEY_ABSORPTION` from `OPERATOR_CHURN_TRAP`.

### 2. 📊 Institutional Derivatives & Microstructure Engine
* **4-Quadrant Open Interest (OI) Dynamics:** Classifies underlying futures flow (`|price_chg| >= 0.25%` and `|oi_chg| >= 1.5%`):
  - `LONG_BUILDUP` ($\Delta \text{Price} > 0, \Delta \text{OI} > 0$): High accumulation conviction (+10 pts).
  - `SHORT_COVERING` ($\Delta \text{Price} > 0, \Delta \text{OI} < 0$): Fragile squeeze (+3 pts).
  - `SHORT_BUILDUP` ($\Delta \text{Price} < 0, \Delta \text{OI} > 0$): Aggressive shorting (-12 pts, hard BUY veto).
  - `LONG_UNWINDING` ($\Delta \text{Price} < 0, \Delta \text{OI} < 0$): Liquidation (-10 pts, triggers Demat `DEFENSIVE_TRIM_ALERT`).
* **Front-Month Option Chain & Black-Scholes-Merton Engine (`options_analytics.py`):** Evaluates Put-Call Ratio (PCR), writer-payout-minimized Max Pain strike, major call/put OI support/resistance walls, live multi-strike Option Chain IV/Bid/Ask (`GET /api/market/options/chain`), theoretical BSM Greeks ($\Delta, \Gamma, \Theta, \text{Vega}$), Newton-Raphson/bisection IV solver, dynamic NSE/BSE F&O lot-size resolution (`resolve_option_lot_size` via live scrip masters & NSE `marketLot`), multi-leg strategy payoff curves (`POST /api/market/options/payoff`), and atomic multi-leg basket execution (`POST /api/v1/orders/basket`).

### 3. 🌐 Macro Gatekeeper, Custom Rule Builder & Event Risk Shields
* **Top-Down Sector Gatekeeper:** Inspects parent sector index alignment (`ind_nifty*list.csv`); vetoes individual stock breakouts when the sector is negative and dragging $< -0.40\%$ vs NIFTY 50.
* **Forward Corporate Earnings 48-Hour Lockout Shield:** Vetoes new long breakouts within `0..2` days of scheduled corporate earnings (`corporate_calendar.py`).
* **Brent Crude Oil Commodity Shock Veto:** Detects overnight Brent crude (`BZ=F`) surges $\ge 3.0\%$ (and penalizes margin-sensitive sectors at $\ge 2.5\%$).
* **Adaptive Market Regime Switcher:** Shifts between **Breakout Hunting** ($\text{ADX} \ge 25$) and **Mean-Reversion** ($\text{ADX} < 20, \text{VIX} < 14.5$), vetoing breakout chasing on low RVOL while permitting `CAMARILLA_L3_BOUNCE` setups.
* **Zero-Eval AST Custom Rule Builder & TradingView Webhooks (`rule_engine.py`, `routers/rules.py`):** Build safe declarative strategies (e.g., `RSI(14) < 35 AND Close > VWAP`), backtest them with identical vectorized math (`POST /api/v1/rules/backtest`), manage saved rules via a drawer (`GET/PATCH/DELETE /api/v1/rules`), and ingest external TradingView alerts (`POST /api/v1/webhooks/tradingview/{rule_id}`).

### 4. 💼 5-State Demat Portfolio Risk Lifecycle & ₹2,00,000 Paper Sandbox
Connected Demat holdings (**ICICI Direct Breeze**, **Dhan HQ v2**, **Angel One SmartAPI**, and **Zerodha Kite**—all selectable across both Next.js Web and Flutter Mobile, backed by automated daily ICICI/Dhan/Angel/Zerodha EQ & NFO Scrip Master resolution) plus the built-in **₹2,00,000 Paper Trading Sandbox** (`paper_trading.py` with resting `OPEN` `LIMIT` fills, CNC short rejection, MIS short tracking, and leg-specific statutory charges) are monitored continuously:
* 🔴 **`CAPITAL_PRESERVATION_EXIT`:** Triggered when P&L reaches $\le -3.5\%$ or price suffers a severe breakdown / $L_4$ breach.
* 🟡 **`DEFENSIVE_TRIM_ALERT`:** Triggered by institutional block dumps, multiday breakdowns, VWAP weakness ($\le -0.8\%$ below VWAP with $< 3\%$ P&L), or derivatives `LONG_UNWINDING`.
* 🟢 **`TRAILING_SL_ALERT`:** Activated on strong profit runs ($\ge 5.0\%$ P&L with 15m RSI $> 72$) alongside Chandelier ATR trailing stops ($2.0\times$ ATR high-beta / $1.5\times$ ATR standard) and O(1) RAM trailing SL-L ratchets (`oms_trailing_engine.py`).
* 🔵 **`ACCUMULATE_WATCH`:** Permits pyramiding strictly on winning positions ($\ge 0\%$ P&L) with `BUY_WATCH` confluence $\ge 72$.
* ⚪ **`HOLD_STEADY`:** Normal trend progression within tolerance bounds.

### 5. ⚖️ Institutional OMS & SEBI-Compliant Execution Guardrails
* **Mandatory Stop-Loss Limit (SL-L) & Deferred OCO Bracket Routing:** `SL-M` / `STOPLOSS_MARKET` orders are strictly blocked at schema validation and broker adapter layers to eliminate freak-trade slippage. Both Next.js Web (`TradeOrderModal.tsx` + Desktop hotkeys `B`/`S`/`C`/`Esc`) and Flutter Mobile (`TradeOrderModal` + biometric `local_auth` verification) support `MARKET | LIMIT | SL-L`, **OCO Target + Stop-Loss Brackets** (deferred as `PENDING_ENTRY` until parent entry fills), **Multi-Leg Baskets** (`POST /api/v1/orders/basket` with hedge-failure short abort), and **Paper Mode Simulation**.
* **Dynamic Exchange Tick Snapping (NSE/CMTR/62326):** Automatically snaps prices and triggers to `₹0.05` (price $\ge ₹250.00$ and F&O) or `₹0.01` (cash $< ₹250.00$).
* **Pre-Trade Circuit Freeze, Spread Collar & Daily Loss Breaker:** Blocks `BUY` orders on Upper Circuit, `SELL` orders on Lower Circuit, `MARKET` orders when live bid-ask spread exceeds `0.40%`, and halts new risk-increasing entries when realized losses breach `profiles.max_daily_loss_inr`.
* **Dynamic CNC vs. MIS Short Detection & 15:15 IST Auto-Square-Off:** Selling unheld shares automatically routes as Intraday Margin (`margin` / MIS) with a statutory SEBI notice, and `worker.py` runs an automated `15:15 IST` MIS square-off sweep (against a dynamically fetched NSE trading holiday calendar from `nseindia.com/api/holiday-master`).
* **Financial-Grade Idempotency, Broker Postbacks & 60s Reconciler:** Prevents duplicate orders via `X-Idempotency-Key` (120s TTL) or automatic request fingerprinting (15s TTL), ingests broker webhooks (`POST /api/brokers/{broker_id}/postback`), reconciles open orders every `60s` in `worker.py`, and tracks live executions in `OrdersLedgerView` / `OrdersLedgerSheet`.

### 6. 📜 100% Transparent Audited Accuracy Ledger
Every emitted alert is stored in `public.stok_alerts` with an immutable `metrics_snapshot`. `accuracy_verifier.py` evaluates subsequent OHLCV candles via `/api/market/accuracy-ledger` and `/api/user/accuracy-stats` to measure Target 1 hit rates, Stop-Loss defenses, +1.0R trailing ratchets, realized R-multiples, and overnight gap slippage.

### 7. ⚡ Real-Time Native Streaming Architecture (<5ms Cross-Pod Latency)
* **WebSocket Primary + SSE Fallback + 150ms Frame Coalescing:** Low-latency tick fanout via `WS /ws/quotes` (with 5-level `DepthLadder` DOM via `GET /api/stocks/{symbol}/depth`) and `GET /api/stocks/stream` (SSE fallback). Both Next.js and Flutter batch UI tick commits on `150ms` timers for butter-smooth 60 FPS rendering.
* **Zero-Redis In-Memory OMS & Cross-Pod PG Bus:** `OmsTriggerIndex` (`engine/oms_trigger_index.py`) evaluates SL-L/trailing ratchets in `<0.05ms` RAM (`_OMS_ASYNC_EXECUTOR`) with zero blocking DB queries on broker WS threads. `TickBroadcaster` (`engine/tick_broadcaster.py`) dispatches ticks cross-thread via `loop.call_soon_threadsafe(...)`, while `PostgresTickBus` (`engine/pg_tick_bus.py`) bridges multi-worker pods over `asyncpg LISTEN/NOTIFY` (`stokvigil_ticks`).
* **Lightning Client Transport & Instant Boot:** FastAPI applies `GZipMiddleware(minimum_size=1024)`, single-RTT `GET /api/v1/bootstrap` initialization, persistent HTTP/2 `httpx.Client` pooling (`brokers/http_pool.py`), `MarketDataRouter` (`broker -> TrueData -> Yahoo` failover), persistent Flutter `ApiService._httpClient`, and native `CustomPainter` mobile candlestick charts (`native_candlestick_chart.dart`).

### 8. 🛡️ Institutional Accuracy Engine & Overnight VaR
* **Veto Filter #6 (Bid-Ask Spread & Illiquidity Gatekeeper):** Vetoed `BUY_WATCH` $\to$ `HOLD_NEUTRAL` when turnover or spread fails exchange safety limits:
  - **NSE:** Minimum turnover **₹5.0 Crore**, max bid-ask spread **0.25%**.
  - **BSE:** Minimum turnover **₹2.0 Crore**, max bid-ask spread **0.40%**.
* **1-Day 95% Parametric Overnight Value-at-Risk (VaR) Engine:**
  - Flags elevated overnight gap risk (`has_gap_risk = True`) when **India VIX $\ge 17.50$** or estimated VaR $\ge 2.5\%$:
    $$\text{Estimated VaR \%} = 1.65 \times \text{clamp}(\beta, 0.5, 3.0) \times \frac{\text{India VIX}}{15.87}$$
  - Surfaced directly on Demat holdings and quote payloads (`overnight_risk`) to warn against overnight gap-down exposure.

### 9. 🔄 Demat Sold Stock Auto-Reconciliation
* **Automatic Holding Lifecycle Purge:** When broker Demat holdings sync via `portfolio_sync.py`, any `is_auto_synced = TRUE` watchlist entry whose shares reach `0` or disappear from the broker portfolio is automatically removed, while user-curated manual entries (`is_auto_synced = FALSE`) are preserved.

### 10. 🔰 Beginner Parity Layer: Dual View Mode (`[⚡ Prop Desk | 🔰 Beginner]`)
* **Segmented View Mode Toggle:** Available in both Next.js Web Portal (`localStorage` persisted) and Flutter Mobile (`WatchlistScreen`).
* **⚡ Prop Desk Mode:** Displays Camarilla $H_1\text{–}H_5 / L_1\text{–}L_5$, VWAP $\pm 2\sigma$, Wyckoff CLQ, RVOL, Chandelier ATR SL, F&O OI, and 1D 95% Overnight VaR.
* **🔰 Beginner Mode:** Translates quant terms into plain English (`Profit Goal`, `Safety Exit`, `Profit Lock`, `Cut Risk & Exit`, `Take Partial Profit`, `⚠️ Hard to Sell (Thin Liquidity)`, `⚠️ High Overnight Risk`).

### 11. ⚖️ Mandatory SEBI Compliance & Legal Disclosures
* Mandatory 6-section scrollable legal Terms & Conditions gate (`TncModal` / `TermsConditionsModal`) before account sign-in/onboarding, persisted on `profiles.tnc_accepted`.
* Embedded SEBI (Research Analysts) Regulations, 2014 & SEBI (Investment Advisers) Regulations, 2013 disclosures across Watchlist and Portfolio surfaces.

---

## 🏗️ Full-Stack System Architecture

StokVigil AI is structured as a decoupled 6-tier architecture engineered for deterministic execution, zero user-side developer credentials, and free-tier cloud viability.

> [!TIP]
> **Interactive Architecture Visualizer**: Open [`stokvigil_architecture.html`](stokvigil_architecture.html) in your browser to inspect the interactive diagrams.

### 1. Full-Stack End-to-End Market Engine

<p align="center">
  <img src="./docs/assets/stokvigil_fullstack_engine.svg" alt="StokVigil AI Full-Stack Market Engine Architecture" width="100%" />
</p>

### 2. Multi-User Notification Architecture

<p align="center">
  <img src="./docs/assets/stokvigil_notification_architecture.svg" alt="StokVigil AI Multi-User Notification Architecture" width="100%" />
</p>

### 3. Six-Tier Layered Topology Specification

```mermaid
flowchart TD
    classDef client fill:#0C1E38,stroke:#38BDF8,stroke-width:2px,color:#E2E8F0;
    classDef gateway fill:#131B2E,stroke:#818CF8,stroke-width:2px,color:#E2E8F0;
    classDef app fill:#0A1E24,stroke:#00F5FF,stroke-width:2px,color:#E2E8F0;
    classDef quant fill:#042618,stroke:#00FF88,stroke-width:2px,color:#E2E8F0;
    classDef state fill:#261404,stroke:#FFB800,stroke-width:2px,color:#E2E8F0;
    classDef exec fill:#2A0A18,stroke:#FB7185,stroke-width:2px,color:#E2E8F0;

    subgraph TIER1 ["Tier 1: Presentation & Client Applications"]
        WEB["Next.js 16.3 Web Portal<br/>(React 19, Tailwind CSS, Desktop 3-Pane + B/S/C Hotkeys)<br/>Lightweight Charts v5 | DepthLadder | Options BSM | Rule Builder"]:::client
        MOBILE["Flutter Mobile App (com.app.stokvigil)<br/>(Dart 3.2+, CustomPainter Native Charts, Persistent http.Client)<br/>Biometric local_auth | Multi-Broker OAuth | Options BSM | Orders"]:::client
    end

    subgraph TIER2 ["Tier 2: Ingress, Security & Cryptographic Vault"]
        INGRESS["Vercel / Cloud Run / Render Ingress<br/>(HTTPS / WSS Termination & GZipMiddleware)"]:::gateway
        AUTH_GUARD["JWT Bearer Auth & Zero-Trust IDOR Guard<br/>(get_current_user_id & Single-RTT /api/v1/bootstrap)"]:::gateway
        RATE_LIMIT["Sliding Window Rate Limiter<br/>(120 req/60s | 10,000 Buckets | 60s JWT Cache)"]:::gateway
        VAULT["Fernet AES-256 Vault (vault.py)<br/>(ENCRYPTION_KEY + PBKDF2HMAC SHA-256)"]:::gateway
    end

    subgraph TIER3 ["Tier 3: FastAPI Backend & Daemon Orchestration"]
        FASTAPI["FastAPI Async ASGI Application<br/>Lifespan Manager | SafeJSONResponse | GZip (1KB+)"]:::app
        ROUTERS["REST & Streaming Routers<br/>/auth | /stocks (+/depth) | /orders (+/basket,/paper) | /market (+/options) | /rules | /cron"]:::app
        SCANNER["5-Min Multi-Tenant Surveillance (agent_runner.py)<br/>(Deduplicated Precompute + Portfolio & Rule Evaluators)"]:::app
        TICK_WORKER["MarketTickWorker (worker.py) & TickerStreamManager<br/>(2.0s RAM Flush | 60s Order Reconciler | 12h Scrip Master Sync)"]:::app
    end

    subgraph TIER4 ["Tier 4: Quantitative Confluence, Options & Sovereign AI"]
        MATH_CORE["Vectorized Quantitative Engine (50-Stock Chunks)<br/>Camarilla H1-H5/L1-L5 | VWAP ±1σ/±2σ | TTM Squeeze<br/>Location Candlesticks | RVOL | 4-Quadrant OI | BSM Options"]:::quant
        VETO_GATE["11 Hard Vetoes & Safe AST Rule Engine<br/>200 EMA | Breadth ADR | Lunch 3.0x | Sector Drag | Earnings<br/>Crude | Short Buildup | MACD | MFI | Illiquidity | Rules"]:::quant
        DEMAT_GUARDIAN["5-State Demat Guardian & 1D 95% Overnight VaR<br/>CAPITAL_PRESERVATION | DEFENSIVE_TRIM | TRAILING_SL<br/>ACCUMULATE_WATCH | HOLD_STEADY"]:::quant
        GEMINI_AI["Gemini 3.5 Flash Lite (google-genai SDK)<br/>Strict Mathematical Sovereignty (Zero Price Math)<br/>&lt;untrusted_external_news&gt; Isolation | 15 Calls/Scan Cap"]:::quant
    end

    subgraph TIER5 ["Tier 5: Ultra-Low Latency State & Persistence"]
        RAM_CACHE["Tier-1 Process RAM & O(1) OMS Index<br/>(MarketCacheManager | OmsTriggerIndex <0.05ms | 2,000 FIFO)"]:::state
        UNLOGGED_DB["Tier-2 UNLOGGED Table & Cross-Pod Bus<br/>(market_memory_cache + PostgresTickBus LISTEN/NOTIFY)"]:::state
        PGBOUNCER["PgBouncer Pool (Port 6543, Transaction Mode)<br/>statement_cache_size=0 | Advisory Lock 987654321"]:::state
        SUPABASE_PG["Supabase PostgreSQL 15+ Core Store (15 Migrations)<br/>InitPlan (SELECT auth.uid()) RLS<br/>profiles | user_credentials | watchlists | stok_alerts | trade_orders | paper_positions | user_strategy_rules"]:::state
    end

    subgraph TIER6 ["Tier 6: Multi-Broker OMS Execution & Dispatch"]
        SEBI_ENGINE["SEBI OMS, OCO Brackets, Baskets & ₹2L Paper Sandbox<br/>SL-M Banned (SL-L Enforced) | Max Daily Loss Breaker<br/>Tick Snap (₹0.05/₹0.01) | Circuit & 0.40% Spread Collar"]:::exec
        BROKER_APIS["BrokerRegistry & HTTP/2 http_pool + MarketDataRouter<br/>ICICI Breeze | Dhan HQ v2 | Angel One SmartAPI<br/>Daily EQ & NFO Scrip Master Auto-Resolve + Webhooks"]:::exec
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
    DEMAT_GUARDIAN -- "Active Catalysts (<=15/scan)" --> GEMINI_AI
    DEMAT_GUARDIAN --> DISPATCH_ENGINE
    GEMINI_AI -- "Qualitative Narrative" --> DISPATCH_ENGINE

    ROUTERS & SCANNER <-->|"Port 6543"| PGBOUNCER
    PGBOUNCER <--> SUPABASE_PG

    ROUTERS -->|"SL-L / OCO / Basket / Paper"| SEBI_ENGINE
    SEBI_ENGINE --> BROKER_APIS
    BROKER_APIS -->|"HTTP/2 + Scrip Master"| EXCHANGES
    DISPATCH_ENGINE -->|"WS / SSE / Telegram / FCM / Realtime"| WEB & MOBILE
```

---

## ⚡ Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Cron as GitHub Actions / TradingView Webhook
    participant Agent as FastAPI Engine & OMS
    participant Cache as Dual-Tier Cache + OmsTriggerIndex + PgBus
    participant Tech as Technical & BSM Engine (1,672 LOC)
    participant Flow as Flow, Options & Scrip Master
    participant Confluence as Confluence + 11 Vetoes + AST Rules
    participant Gemini as Gemini 3.5 Flash Lite
    participant DB as Supabase PostgreSQL
    participant Notif as Telegram / FCM / WS Broadcaster
    participant Client as Next.js Web / Flutter Native App
    participant Broker as Broker Gateway (Breeze/Dhan/Angel)

    Cron->>Agent: POST /api/cron/multi-user-scan or /api/v1/webhooks/tradingview/{id}
    activate Agent
    Agent->>DB: Acquire Advisory Lock (987654321) & Load Watchlists / Active Rules
    DB-->>Agent: Deduplicated Symbols & AST Strategy Rules

    rect rgb(20, 30, 45)
        note over Agent,Tech: Step 1: Pre-compute Deduplicated Universe & Scrip Master
        Agent->>Cache: Hydrate Process RAM, UNLOGGED Cache & OmsTriggerIndex
        Cache-->>Agent: Cached Indicators, Live Ticks & O(1) Trigger Map
        Agent->>Tech: Batch Vectorized Indicators (50-Stock Chunks) & BSM Greeks
        Tech-->>Agent: Camarilla H1-H5/L1-L5, VWAP ±2σ, TTM Squeeze, RVOL
        Agent->>Flow: Fetch NSE Bhavcopy, Live Option Chain (OI/IV) & Dhan/Angel Scrip IDs
        Flow-->>Agent: Wyckoff CLQ, PCR, Max Pain, IV Smile & 4-Quadrant OI
    end

    rect rgb(30, 45, 30)
        note over Agent,Confluence: Step 2: 11 Vetoes, VaR & Custom Rule Evaluation
        Agent->>Confluence: Check 11 Hard Vetoes, AST Rules & 1D 95% Overnight VaR
        Confluence-->>Agent: 5-State Demat Lifecycle & Paper/Live Rule Signals
    end

    alt Active Tier-1 Catalyst Detected (Quota < 15 Calls/Scan)
        Agent->>Gemini: Synthesize Qualitative Narrative (<untrusted_external_news>)
        Gemini-->>Agent: Qualitative Rationale (Numbers Locked by Python)
    else Quiet Symbol or Quota Reached
        Agent->>Agent: Generate Deterministic Fact-Based Template
    end

    Agent->>DB: Persist Snapshot to public.stok_alerts
    Agent->>Notif: Broadcast Ticks via call_soon_threadsafe + asyncpg NOTIFY -> /ws/quotes (150ms)
    Notif->>Client: WS Live Ticks / Telegram Rich HTML / FCM Push / Supabase Realtime
    deactivate Agent

    opt Trader Executes Single SL-L, OCO Bracket, Multi-Leg Basket or Paper Order
        Client->>Agent: POST /api/v1/orders/place or /basket (Bearer JWT + X-Idempotency-Key)
        activate Agent
        Agent->>Agent: Reject SL-M | Check Max Daily Loss Breaker & 0.40% Spread Collar
        Agent->>Agent: Snap Tick (₹0.05/₹0.01) | Route Paper Ledger OR Live Scrip Master
        Agent->>Broker: HTTP/2 Order via BrokerAdapter (+ Postback / 60s Reconciler)
        Broker-->>Agent: Order Reference ID & OCO Bracket Partner Sync
        Agent->>Cache: Upsert OmsTriggerIndex for <0.05ms Trailing SL-L Ratchets
        Agent-->>Client: Confirmation in OrdersLedger & Post-Sell Watchlist Sync
        deactivate Agent
    end
```

---

## 💻 Tech Stack

| Layer | Technologies | Role in StokVigil AI |
| :--- | :--- | :--- |
| **Backend Runtime** | **Python 3.11+, FastAPI, Uvicorn, HTTP/2 `httpx`** | Async ASGI service with `GZipMiddleware(1KB+)`, `GET /api/v1/bootstrap`, HTTP/2 broker pooling (`http_pool.py`), and WS/SSE streams. |
| **Database & Auth** | **Supabase (PostgreSQL 15+)** | Auth + PostgreSQL with InitPlan `(SELECT auth.uid())` RLS, `pg_cron` pruning, Realtime alerts, `trade_orders`, `paper_positions`, and `user_strategy_rules`. |
| **Connection Pooling & Tick Bus** | **PgBouncer (`6543`) + `asyncpg LISTEN/NOTIFY`** | `asyncpg` pool (`statement_cache_size=0`), advisory lock `987654321`, and cross-pod `PostgresTickBus` (`pg_tick_bus.py`). |
| **Market Memory & OMS RAM** | **Dual-Tier Cache (`RAM` + `UNLOGGED`) + `OmsTriggerIndex`** | `<0.05ms` O(1) RAM OMS triggers & 2,000 FIFO quotes backed by `public.market_memory_cache` (`<0.80ms`, zero Redis). |
| **Data Encryption** | **Fernet AES-256 Vault** | Encrypts daily broker tokens via `ENCRYPTION_KEY` (with PBKDF2HMAC SHA-256 derivation fallback). |
| **Quantitative, BSM & Rules** | **NumPy, Pandas, Python `ast`** | Vectorized Camarilla, VWAP, TTM Squeeze, ADX/RSI/RVOL, 1D VaR, BSM Option Chain/Greeks, Walk-Forward Backtest & Safe AST Rule Engine. |
| **AI Tier** | **Google Gemini (`gemini-3.5-flash-lite`)** | `google-genai` SDK qualitative catalyst synthesizer with `2.0-flash` / `1.5-flash` fallbacks. |
| **Notification Engine** | **Telegram Bot API (HTTP/2) & FCM** | `25 msg/s` leaky-bucket Telegram queue + Firebase Admin high-priority mobile push alerts. |
| **Web Portal** | **Next.js 16.3 (App Router), React 19, Tailwind CSS** | Desktop 3-Pane terminal (`B`/`S`/`C`/`Esc` hotkeys), `lightweight-charts 5.2`, `DepthLadder`, `OptionsPayoffView`, `OrdersLedgerView`, `Rule Builder`, `BacktestView`. |
| **Mobile Application** | **Flutter (`3.22.x` CI, Dart `>=3.2.0`), Provider** | Cross-platform client (`com.app.stokvigil`) with native `CustomPainter` charts, persistent `http.Client`, `local_auth` biometrics, Option Chain/BSM, Orders & Rules. |
| **Broker & Data Gateways** | **ICICI Breeze, Dhan HQ v2, Angel One SmartAPI, Zerodha Kite (+ TrueData)** | Live multi-broker auth (Web & Mobile), daily EQ/NFO Scrip Master resolver (`security_master.py`), `MarketDataRouter`, margin preview, and signed postback webhooks. |

---

## 📂 Repository Directory Structure

```
stokvigil-ai/
├── backend/                                # FastAPI Backend Service
│   ├── app/
│   │   ├── brokers/                        # Broker Adapter Pattern & HTTP/2 Pool
│   │   │   ├── base.py                     # BaseBrokerAdapter Abstract Base Class
│   │   │   ├── registry.py                 # BrokerRegistry (icici, dhan, angelone, zerodha)
│   │   │   ├── http_pool.py                # Shared HTTP/2 httpx.Client keep-alive pool
│   │   │   ├── icici_adapter.py            # ICICI Direct Breeze Connect + Live WS
│   │   │   ├── dhan_adapter.py             # Dhan HQ Open API v2 + Binary WS + Scrip CSV
│   │   │   ├── angel_adapter.py            # Angel One SmartAPI + SmartWS v2 + Scrip JSON
│   │   │   └── zerodha_adapter.py          # Zerodha Kite Connect v3 + Binary WS + Instruments CSV
│   │   ├── core/                           # Application Core Utilities
│   │   │   ├── dependencies.py             # Supabase client, market hours & IST helpers
│   │   │   ├── rate_limiter.py             # Memory-bounded Sliding Window rate limiter
│   │   │   └── responses.py                # SafeJSONResponse (NaN/Inf -> JSON null)
│   │   ├── data/                           # Local Security Master NSE/BSE/NFO CSV/JSON caches
│   │   ├── engine/                         # Quantitative Strategy, OMS & Streaming Engines
│   │   │   ├── data_fetcher.py             # Yahoo fundamentals & Google News RSS caches
│   │   │   ├── deterministic.py            # 4-Pillar Confluence, 11 Vetoes, VaR & 5-State Risk
│   │   │   ├── gemini_ai.py                # Gemini SDK pipeline with Mathematical Sovereignty
│   │   │   ├── market_data_provider.py     # MarketDataRouter (Broker -> TrueData -> Yahoo)
│   │   │   ├── oms_trailing_engine.py      # Dynamic SL-L trailing ratchet step evaluator
│   │   │   ├── oms_trigger_index.py        # O(1) RAM SL-L/trigger index (<0.05ms matching)
│   │   │   ├── options_analytics.py        # Live Option Chain, BSM Greeks & Multi-Leg Payoff
│   │   │   ├── paper_trading.py            # ₹2,00,000 Virtual Paper Sandbox & MTM ledger
│   │   │   ├── pg_tick_bus.py              # Zero-Redis asyncpg LISTEN/NOTIFY tick bus
│   │   │   ├── portfolio_sync.py           # Demat holdings, cost-basis & sold-stock purge
│   │   │   ├── rule_engine.py              # Safe AST Custom Rule Engine & Backtest evaluator
│   │   │   ├── security_master.py          # O(1) RAM ISIN & Dhan/Angel EQ/NFO Scrip Resolver
│   │   │   ├── tick_broadcaster.py         # Cross-thread loop.call_soon_threadsafe fanout
│   │   │   ├── tick_strategy_evaluator.py  # Real-time intraday H4/L4 breach & rule evaluator
│   │   │   └── ticker_stream.py            # Unified Broker WS manager & async OMS executor
│   │   ├── routers/                        # FastAPI Modular Routers
│   │   │   ├── auth.py                     # Bootstrap, profiles, multi-broker credentials, portfolio
│   │   │   ├── cron.py                     # Automated market scans & Telegram webhook
│   │   │   ├── market.py                   # Backtester, Portfolio Backtest, Options Chain/Payoff, Ledger
│   │   │   ├── orders.py                   # Single/OCO/Basket SL-L OMS, Paper Sandbox & Postbacks
│   │   │   ├── rules.py                    # Custom AST Rules CRUD, Backtest & TradingView Webhooks
│   │   │   └── stocks.py                   # Search, validate, quotes, 5-level depth, WS/SSE & candles
│   │   ├── schemas/                        # Pydantic v2 Models, Baskets, Rules & Tick Snapping
│   │   ├── accuracy_verifier.py            # Historical OHLCV alert outcome & slippage verifier
│   │   ├── agent_runner.py                 # Multi-tenant 5-minute surveillance engine
│   │   ├── alert_limiter.py                # 45-minute anti-fatigue cooldown manager
│   │   ├── auth.py                         # JWT verification, IDOR guards & log masking
│   │   ├── backtester.py                   # Vectorized single & walk-forward portfolio backtester
│   │   ├── config.py                       # Pydantic BaseSettings environment loader
│   │   ├── corporate_calendar.py           # 48-hour corporate earnings lockout shield
│   │   ├── db_pool.py                      # PgBouncer asyncpg connection pool manager
│   │   ├── derivatives_tracker.py          # 4-Quadrant Futures Open Interest (OI) engine
│   │   ├── fii_dii_tracker.py              # NSE FII/DII cash turnover tracker
│   │   ├── flow_tracker.py                 # NSE delivery bhavcopy & front-month option chain
│   │   ├── macro_filter.py                 # Sector gatekeeper, Brent crude, VIX & ADR breadth
│   │   ├── maintenance.py                  # 30-day historical stok_alerts pruning helper
│   │   ├── market_cache.py                 # Dual-Tier RAM / UNLOGGED Table Manager
│   │   ├── notifications.py                # Telegram HTTP/2 (25 msg/s) & FCM Notifier
│   │   ├── patterns.py                     # Location-anchored candlesticks & wick rejection
│   │   ├── technical_engine.py             # 1,672-line vectorized technical indicator engine
│   │   ├── vault.py                        # Fernet AES-256 cryptographic vault
│   │   └── worker.py                       # 09:14-15:31 IST tick flush, 15:15 MIS square-off, 60s reconciler & 12h scrip sync
│   ├── scripts/                            # Backfill & ISIN deduplication CLI script
│   ├── tests/                              # Pytest Suite (49 test files)
│   ├── supabase_rls_setup.sql              # Consolidated SQL bootstrap reference
│   ├── requirements.txt                    # Python runtime dependencies
│   ├── Dockerfile                          # Cloud Run container definition
│   ├── cloudrun.sh                         # Google Cloud Run deployment script (asia-south1)
│   └── render.yaml                         # Render deployment manifest (singapore)
├── supabase/
│   └── migrations/                         # 17 sequential SQL migrations (Aug - Dec 2026)
├── .github/workflows/                      # 5-min cron, morning/pre/post briefs & APK build
├── web_portal/                             # Next.js 16.3 Web Portal
│   ├── src/
│   │   ├── app/                            # App Router (/, /chart, /transparency, /callback, /api/runtime-config)
│   │   ├── components/                     # Charts, DepthLadder, OptionsPayoffView, OrdersLedgerView, BacktestView, Modals
│   │   └── hooks/                          # Auth, Portfolio, Watchlist & Alerts Hooks
│   ├── package.json                        # Node dependencies (next 16.3, react 19)
│   └── tailwind.config.js                  # Custom dark-theme styling
├── mobile_app/                             # Flutter Cross-Platform Mobile Client
│   ├── lib/
│   │   ├── config/                         # Dark Cyan-Violet terminal theme
│   │   ├── models/                         # Dart financial, broker & profile models
│   │   ├── providers/                      # WatchlistProvider & AlertsProvider
│   │   ├── screens/                        # Dashboard, Alerts, Watchlist, Chart, Backtest, OptionsPayoff, Audit
│   │   ├── services/                       # Persistent ApiService, SupabaseService, FcmService
│   │   └── widgets/                        # NativeCandlestickChart, OrdersLedgerSheet, TradeOrderModal, Radar
│   └── pubspec.yaml                        # Flutter package configuration
├── docs/assets/                            # Architecture SVG diagrams
├── stokvigil_architecture.html             # Interactive HTML Architecture Visualizer
├── architecture_blueprint.md               # Master System Architecture Specification
├── STOKVIGIL_MASTER_PROMPT.md              # Master Business & Architectural System Prompt
└── README.md                               # Project Documentation (This File)
```

---

## 📋 Prerequisites

| Tool | Version | Purpose |
| :--- | :--- | :--- |
| **Python** | `3.11.x` or `3.12.x` | Backend runtime & vectorized mathematical computation. |
| **Node.js** | `18.18+` or `20.x` | Next.js 16.3 Web Portal runtime. |
| **Flutter SDK** | `3.22.x+` (Dart `>=3.2.0 <4.0.0`) | Cross-platform mobile development for Android & iOS. |
| **Supabase Account** | PostgreSQL 15+ | Managed PostgreSQL database, Auth, Realtime, and `pg_cron`. |
| **Git** | `2.40+` | Source code version control. |

---

## 🚀 Installation Steps

### Step 1: Clone the Repository
```bash
git clone https://github.com/your-org/stokvigil-ai.git
cd stokvigil-ai
```

### Step 2: Initialize the Database (Supabase)
1. Open your **Supabase Dashboard → SQL Editor**.
2. Apply all 16 sequential migrations in [`supabase/migrations/`](file:///g:/stokvigil-ai/supabase/migrations/) in chronological order (`20260809_init_stokvigil.sql` through `20261209_portfolio_heat_and_slippage.sql`). *(Note: [`backend/supabase_rls_setup.sql`](file:///g:/stokvigil-ai/backend/supabase_rls_setup.sql) is an earlier bootstrap helper and should be followed by the later migrations for `fii_dii_flows`, `market_memory_cache`, ISIN watchlists, credential hardening, `trade_orders`, `paper_positions`, `user_strategy_rules`, and `max_portfolio_heat_pct` / `slippage_bps`.)*

### Step 3: Configure and Install the Backend
```bash
cd backend

# Create and activate Python virtual environment
python -m venv .venv

# On Windows:
.venv\Scripts\activate
# On macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Copy environment template
cp ../.env.example .env
```

Populate `backend/.env` (matching `app/config.py` and `.env.example`):
```ini
ENVIRONMENT=development
PORT=8000

# Supabase Credentials
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=eyJhbGciOi...
SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOi...
DATABASE_URL=postgresql://postgres.your-project:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres?pgbouncer=true

# Cryptographic Vault Key (Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
ENCRYPTION_KEY=your-generated-base64-key

# AI Context Synthesis
GEMINI_API_KEY=AIzaSy...

# Notifications & Deep Links
TELEGRAM_BOT_TOKEN=123456789:ABCdef...
TELEGRAM_WEBHOOK_SECRET=your-telegram-webhook-secret
WEB_PORTAL_URL=http://localhost:3000
FIREBASE_CREDENTIALS_JSON=

# Security Secrets
CRON_SECRET_KEY=stokvigil-cron-super-secret-key-2026
ADMIN_SECRET_KEY=stokvigil-admin-super-secret-key-2026
BROKER_POSTBACK_SECRET=your-broker-postback-hmac-secret
ALLOWED_ORIGINS=http://localhost:3000

# Market Data Routing (broker | truedata | yahoo; TrueDataProvider is currently a stub returning None -> falls back to Broker/Yahoo)
MARKET_DATA_PROVIDER=broker
TRUEDATA_API_KEY=

# Broker Master Credentials (Publisher Model)
ICICI_MASTER_APP_KEY=your-icici-master-app-key
ICICI_MASTER_SECRET_KEY=your-icici-master-secret-key
ZERODHA_MASTER_API_KEY=your-zerodha-kite-api-key
ZERODHA_MASTER_API_SECRET=your-zerodha-kite-api-secret
ANGELONE_MASTER_API_KEY=your-angelone-smartapi-key
```

### Step 4: Configure and Install the Web Portal
```bash
cd ../web_portal
npm install
```

Create `web_portal/.env.local`:
```ini
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=eyJhbGciOi...
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
STOKVIGIL_BACKEND_URL=http://localhost:8000
```

### Step 5: Configure the Mobile Application
```bash
cd ../mobile_app
flutter pub get
```
Pass `--dart-define=SUPABASE_URL=... --dart-define=SUPABASE_ANON_KEY=... --dart-define=BACKEND_URL=...` when running/building release builds (see `.github/workflows/build_apk.yml`).

---

## 🏃 Running the Application

### 1. Start the FastAPI Backend
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
* **Swagger API Documentation:** `http://localhost:8000/docs`
* **Root Health Check:** `http://localhost:8000/`
* **Database Pool Health:** `http://localhost:8000/api/health/db`

### 2. Start the Real-Time Market Tick Worker
```bash
cd backend
python -m app.worker
```
*Streams live ticks and syncs process RAM to `public.market_memory_cache` every 2.0 seconds during market hours (`09:14–15:31 IST`, Mon–Fri).*

### 3. Launch the Next.js Web Portal
```bash
cd web_portal
npm run dev
```
*Access the portal at `http://localhost:3000`.*

### 4. Launch the Flutter Mobile App
```bash
cd mobile_app
flutter devices
flutter run --dart-define=SUPABASE_URL=... --dart-define=SUPABASE_ANON_KEY=... --dart-define=BACKEND_URL=http://10.0.2.2:8000
```

### 5. Simulate Scheduled Cron Surveillance Pipelines
```bash
# Trigger 08:50 AM IST Morning Broker Token Reminder
curl -X POST "http://localhost:8000/api/cron/morning-token-reminder" \
  -H "X-Cron-Secret: stokvigil-cron-super-secret-key-2026"

# Trigger 09:00 AM IST Pre-Market War Room Briefing
curl -X POST "http://localhost:8000/api/cron/pre-market-briefing" \
  -H "X-Cron-Secret: stokvigil-cron-super-secret-key-2026"

# Trigger 5-Minute Multi-Tenant Surveillance Scan
curl -X POST "http://localhost:8000/api/cron/multi-user-scan" \
  -H "X-Cron-Secret: stokvigil-cron-super-secret-key-2026"

# Trigger 03:45 PM IST Post-Market Summary
curl -X POST "http://localhost:8000/api/cron/post-market-summary" \
  -H "X-Cron-Secret: stokvigil-cron-super-secret-key-2026"
```

---

## 🧪 Testing

StokVigil AI maintains a comprehensive Pytest suite (`49 test files`) covering financial mathematics, security/IDOR/vault rules, broker OMS/OCO/baskets, Option Chain & BSM pricing, AST custom rules, and real-time WS/PG streaming:

```bash
cd backend

# 1. Run the complete test suite
pytest tests/

# 2. Test Technical Engine, Camarilla Formulas & Batch Ingestion
pytest tests/test_camarilla_mtf_and_levels.py tests/test_batch_technical_ingestion.py

# 3. Test 4-Pillar Confluence, 11 Vetoes & Wyckoff VSA
pytest tests/test_gatekeeper_and_vsa.py tests/test_time_of_day_filter.py tests/test_sector_gatekeeper.py

# 4. Test Broker Adapters, Scrip Master, OMS/OCO/Baskets, Margin Preview, Heat Cap, Slippage, Zerodha & Audit Verification
pytest tests/test_broker_adapters.py tests/test_scrip_master_and_option_chain.py tests/test_oms_paper_and_portfolio_backtester.py tests/test_oco_reconciler_depth_and_options.py tests/test_phase_f_margin_heat_slippage_zerodha.py tests/test_financial_trade_flaws.py tests/test_audit_fixes_verification.py

# 5. Test Institutional Liquidity Gatekeeper, 1D Overnight VaR & Custom AST Rule Webhooks
pytest tests/test_liquidity_gatekeeper_and_var.py tests/test_sector_sizing_and_backtester.py tests/test_custom_rules_and_webhooks.py

# 6. Test Demat Sold Stock Auto-Reconciliation & Portfolio Lifecycle
pytest tests/test_watchlist_auto_sync_reconciliation.py tests/test_portfolio_lifecycle_alerts.py

# 7. Test Native Real-Time WS/SSE, TickBroadcaster, OmsTriggerIndex, Bootstrap & Worker Streaming
pytest tests/test_stocks_stream_sse.py tests/test_tick_broadcaster.py tests/test_websocket_pool_and_coalescing.py tests/test_oms_trigger_index_and_bootstrap.py tests/test_websocket_ticker_stream.py tests/test_worker.py tests/test_realtime_cache_and_streaming.py

# 8. Test Dual-Tier Market Cache & Accuracy Verifier
pytest tests/test_market_cache.py tests/test_accuracy_verifier.py
```

### Client Validations
```bash
# Web Portal TypeScript & Production Build Validation
cd web_portal
npx tsc --noEmit
npm run build

# Mobile Application Static Analysis
cd ../mobile_app
flutter analyze
```

---

## 🤝 Contributor Guidelines

We welcome contributions from quantitative developers, backend engineers, and financial analysts!

### Engineering Mandates
1. **Mathematical Sovereignty Rule:** LLMs must **NEVER** calculate prices, stop losses, position sizes, or numerical scores. All math must be deterministic and vectorized via NumPy/Pandas.
2. **Zero-Default Policy:** Never inject arbitrary default prices (e.g., `₹0` or `100.0`) when market data is unavailable. Always return `None` or `DATA_UNAVAILABLE`.
3. **InitPlan RLS Enforcement:** Client-facing Supabase RLS policies must ALWAYS use `(SELECT auth.uid()) = user_id` to guarantee InitPlan query caching.
4. **Documentation Integrity:** Preserve all existing comments, docstrings, and financial formulas across source files.
5. **Defensive Asynchrony:** Offload CPU-heavy mathematical computations (backtesting, batch indicators) using `asyncio.to_thread` or `ThreadPoolExecutor`.

### Git & PR Workflow
```bash
# 1. Create a feature branch
git checkout -b feature/order-flow-absorption-tuning

# 2. Commit using Conventional Commits
git commit -m "feat(flow): tune Wyckoff CLQ threshold for high-beta stocks"

# 3. Verify all tests pass
pytest tests/

# 4. Push and create a Pull Request
git push origin feature/order-flow-absorption-tuning
```

---

## ⚖️ Regulatory Disclaimer

> [!WARNING]
> **SEBI Non-Advisory Regulatory Disclosure:**  
> StokVigil AI (`com.app.stokvigil`) is a quantitative financial technology research and surveillance engine. It is **NOT** a registered Investment Adviser (IA) or Research Analyst (RA) with the Securities and Exchange Board of India (SEBI).  
> 
> * **No Financial Advice:** The information, alerts, technical calculations, and Camarilla pivot levels surfaced by this application are algorithmic volatility benchmarks based on publicly available market information and mathematical formulas. They do not constitute investment advice, financial recommendations, or price guarantees.
> * **Risk of Capital Loss:** Equities and derivative products are subject to market risks. Past backtested or ledger-verified performance is no guarantee of future results. Users are advised to exercise independent discretion and consult certified financial planners before deploying capital.

---

<div align="center">
Built with precision for the Indian Financial Markets 🇮🇳
</div>
