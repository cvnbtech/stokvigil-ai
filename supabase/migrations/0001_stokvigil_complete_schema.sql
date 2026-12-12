-- ==============================================================================
-- STOKVIGIL AI — CONSOLIDATED & IDEMPOTENT DATABASE SCHEMA
-- Target: Supabase PostgreSQL 15+ (with PgBouncer Transaction Pooling on :6543)
-- Includes: All 11 tables, enums, indexes, InitPlan RLS, triggers, and pg_cron
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. ENUM: catalyst_type_enum
-- ------------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'catalyst_type_enum') THEN
        CREATE TYPE catalyst_type_enum AS ENUM (
            'BLOCK_DEAL',
            'EARNINGS_BEAT',
            'DEBT_CHANGE',
            'PRICE_BREAKOUT',
            'NEWS_CATALYST',
            'VOLUME_SURGE',
            'TECHNICAL_BREAKOUT',
            'TRAILING_STOP_TRIGGER',
            'CUSTOM_RULE_WEBHOOK'
        );
    ELSE
        ALTER TYPE catalyst_type_enum ADD VALUE IF NOT EXISTS 'VOLUME_SURGE';
        ALTER TYPE catalyst_type_enum ADD VALUE IF NOT EXISTS 'TECHNICAL_BREAKOUT';
        ALTER TYPE catalyst_type_enum ADD VALUE IF NOT EXISTS 'TRAILING_STOP_TRIGGER';
        ALTER TYPE catalyst_type_enum ADD VALUE IF NOT EXISTS 'CUSTOM_RULE_WEBHOOK';
    END IF;
END $$;

-- ------------------------------------------------------------------------------
-- 2. TABLE: public.profiles
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    fcm_device_token TEXT DEFAULT NULL,
    fcm_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    telegram_chat_id TEXT DEFAULT NULL,
    telegram_enabled BOOLEAN DEFAULT FALSE,
    alert_sensitivity TEXT DEFAULT 'HIGH',
    execution_mode TEXT DEFAULT 'CONFIRM',
    tnc_accepted BOOLEAN DEFAULT TRUE,
    tnc_accepted_at TIMESTAMPTZ DEFAULT NOW(),
    demat_auto_sync BOOLEAN DEFAULT FALSE,
    paper_cash_balance NUMERIC(14, 2) NOT NULL DEFAULT 200000.00,
    max_daily_loss_inr NUMERIC(12, 2) DEFAULT NULL,
    max_portfolio_heat_pct NUMERIC(5, 2) DEFAULT 5.00,
    trading_capital_inr NUMERIC(14, 2) DEFAULT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_profiles_telegram
    ON public.profiles (telegram_chat_id)
    WHERE telegram_enabled = TRUE;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view their own profile" ON public.profiles;
CREATE POLICY "Users can view their own profile"
    ON public.profiles FOR SELECT
    USING ((SELECT auth.uid()) = id);

DROP POLICY IF EXISTS "Users can update their own profile" ON public.profiles;
CREATE POLICY "Users can update their own profile"
    ON public.profiles FOR UPDATE
    USING ((SELECT auth.uid()) = id);

DROP POLICY IF EXISTS "Service role full access on profiles" ON public.profiles;
CREATE POLICY "Service role full access on profiles"
    ON public.profiles FOR ALL
    USING (auth.jwt() ->> 'role' = 'service_role');

-- Auto-create profile row on auth.users signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.profiles (id, email, created_at)
    VALUES (NEW.id, NEW.email, NOW())
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_new_user();

-- Protect server-controlled & privileged profile columns from client self-modification
CREATE OR REPLACE FUNCTION public.protect_profile_privileged_columns()
RETURNS TRIGGER AS $$
BEGIN
    IF (auth.jwt() ->> 'role') IS DISTINCT FROM 'service_role'
       AND current_user NOT IN ('service_role', 'postgres', 'supabase_admin') THEN
        NEW.paper_cash_balance := OLD.paper_cash_balance;
        NEW.max_daily_loss_inr := OLD.max_daily_loss_inr;
        NEW.max_portfolio_heat_pct := OLD.max_portfolio_heat_pct;
        NEW.trading_capital_inr := OLD.trading_capital_inr;
        NEW.role := OLD.role;
        NEW.is_admin := OLD.is_admin;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS trg_protect_profile_privileged_columns ON public.profiles;
CREATE TRIGGER trg_protect_profile_privileged_columns
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW
    EXECUTE FUNCTION public.protect_profile_privileged_columns();

-- ------------------------------------------------------------------------------
-- 3. TABLE: public.user_credentials (Service Role Only — Fernet AES-256 Vault)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_credentials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE UNIQUE,
    broker_id TEXT DEFAULT 'icici',
    encrypted_app_key TEXT,
    encrypted_secret_key TEXT,
    encrypted_session_token TEXT NOT NULL,
    token_date DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_credentials_date
    ON public.user_credentials (token_date);

ALTER TABLE public.user_credentials ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view their own credentials" ON public.user_credentials;
DROP POLICY IF EXISTS "Users can insert/update their own credentials" ON public.user_credentials;
DROP POLICY IF EXISTS "Users can update existing credentials" ON public.user_credentials;
DROP POLICY IF EXISTS "Service role full access on user_credentials" ON public.user_credentials;

CREATE POLICY "Service role full access on user_credentials"
    ON public.user_credentials FOR ALL
    USING (
        auth.jwt() ->> 'role' = 'service_role'
        OR (SELECT current_user) IN ('service_role', 'postgres')
    );

REVOKE ALL ON TABLE public.user_credentials FROM anon;
REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLE public.user_credentials FROM authenticated;
GRANT ALL ON TABLE public.user_credentials TO service_role;
GRANT ALL ON TABLE public.user_credentials TO postgres;

-- ------------------------------------------------------------------------------
-- 4. TABLE: public.user_watchlists
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_watchlists (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    isin VARCHAR(12) DEFAULT NULL,
    company_name TEXT DEFAULT NULL,
    average_buy_price NUMERIC DEFAULT NULL,
    quantity INTEGER DEFAULT NULL,
    is_auto_synced BOOLEAN DEFAULT FALSE,
    last_synced_at TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_user_watchlists_user_isin UNIQUE (user_id, isin)
);

CREATE INDEX IF NOT EXISTS idx_watchlists_user
    ON public.user_watchlists (user_id);

CREATE INDEX IF NOT EXISTS idx_watchlists_user_auto_sync
    ON public.user_watchlists (user_id, is_auto_synced);

CREATE INDEX IF NOT EXISTS idx_watchlists_isin
    ON public.user_watchlists (isin);

CREATE UNIQUE INDEX IF NOT EXISTS uq_user_watchlists_user_canonical_symbol
    ON public.user_watchlists (user_id, UPPER(TRIM(REPLACE(symbol, '.NS', ''))))
    WHERE isin IS NULL;

ALTER TABLE public.user_watchlists ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can manage their watchlists" ON public.user_watchlists;
CREATE POLICY "Users can manage their watchlists"
    ON public.user_watchlists FOR ALL
    USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on user_watchlists" ON public.user_watchlists;
CREATE POLICY "Service role full access on user_watchlists"
    ON public.user_watchlists FOR ALL
    USING (auth.jwt() ->> 'role' = 'service_role');

-- ------------------------------------------------------------------------------
-- 5. TABLE: public.stok_alerts
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.stok_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    alert_title TEXT NOT NULL,
    catalyst_type catalyst_type_enum NOT NULL,
    impact_score INTEGER CHECK (impact_score >= 1 AND impact_score <= 100),
    factual_reasons TEXT[] NOT NULL DEFAULT '{}',
    metrics_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    sent_via_fcm BOOLEAN DEFAULT FALSE,
    sent_via_telegram BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_user_date
    ON public.stok_alerts (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_alerts_symbol
    ON public.stok_alerts (symbol);

CREATE INDEX IF NOT EXISTS idx_stok_alerts_created_at
    ON public.stok_alerts (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_stok_alerts_symbol_user
    ON public.stok_alerts (symbol, user_id);

ALTER TABLE public.stok_alerts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view their own alerts" ON public.stok_alerts;
CREATE POLICY "Users can view their own alerts"
    ON public.stok_alerts FOR SELECT
    USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on stok_alerts" ON public.stok_alerts;
CREATE POLICY "Service role full access on stok_alerts"
    ON public.stok_alerts FOR ALL
    USING (auth.jwt() ->> 'role' = 'service_role');

-- Enable Supabase Realtime on stok_alerts if publication exists
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'supabase_realtime') THEN
        BEGIN
            ALTER PUBLICATION supabase_realtime ADD TABLE public.stok_alerts;
        EXCEPTION WHEN duplicate_object THEN
            NULL;
        END;
    END IF;
END $$;

-- ------------------------------------------------------------------------------
-- 6. TABLE: public.fii_dii_flows
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.fii_dii_flows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trade_date DATE UNIQUE NOT NULL,
    fii_buy_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    fii_sell_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    fii_net_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    dii_buy_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    dii_sell_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    dii_net_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    combined_net_cr NUMERIC(12, 2) NOT NULL DEFAULT 0.0,
    sentiment_bias VARCHAR(64) NOT NULL DEFAULT 'NEUTRAL',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fii_dii_trade_date
    ON public.fii_dii_flows (trade_date DESC);

ALTER TABLE public.fii_dii_flows ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Public Read FII DII Flows" ON public.fii_dii_flows;
CREATE POLICY "Public Read FII DII Flows"
    ON public.fii_dii_flows FOR SELECT
    USING (TRUE);

DROP POLICY IF EXISTS "Service role full access on fii_dii_flows" ON public.fii_dii_flows;
CREATE POLICY "Service role full access on fii_dii_flows"
    ON public.fii_dii_flows FOR ALL
    USING (auth.jwt() ->> 'role' = 'service_role');

-- ------------------------------------------------------------------------------
-- 7. TABLE: public.market_memory_cache (UNLOGGED — Service Role Only)
-- ------------------------------------------------------------------------------
CREATE UNLOGGED TABLE IF NOT EXISTS public.market_memory_cache (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_market_memory_cache_key
    ON public.market_memory_cache (key);

ALTER TABLE public.market_memory_cache ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow authenticated users to read market_memory_cache" ON public.market_memory_cache;
DROP POLICY IF EXISTS "Allow service role full access on market_memory_cache" ON public.market_memory_cache;

CREATE POLICY "Allow service role full access on market_memory_cache"
    ON public.market_memory_cache
    FOR ALL
    TO service_role
    USING (TRUE)
    WITH CHECK (TRUE);

REVOKE ALL ON TABLE public.market_memory_cache FROM anon;
REVOKE ALL ON TABLE public.market_memory_cache FROM authenticated;
GRANT ALL ON TABLE public.market_memory_cache TO service_role;
GRANT ALL ON TABLE public.market_memory_cache TO postgres;

-- ------------------------------------------------------------------------------
-- 8. TABLE: public.trade_orders (Institutional OMS, OCO Brackets & Baskets)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.trade_orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    broker_id TEXT NOT NULL DEFAULT 'icici',
    broker_order_id TEXT,
    idempotency_key TEXT,
    symbol TEXT NOT NULL,
    exchange TEXT NOT NULL DEFAULT 'NSE',
    action TEXT NOT NULL CHECK (action IN ('BUY', 'SELL')),
    order_type TEXT NOT NULL CHECK (order_type IN ('MARKET', 'LIMIT', 'SL-L')),
    product TEXT NOT NULL CHECK (product IN ('cash', 'margin')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    filled_quantity INTEGER NOT NULL DEFAULT 0,
    price NUMERIC(12, 2) DEFAULT 0,
    intended_price NUMERIC(12, 2) DEFAULT NULL,
    trigger_price NUMERIC(12, 2),
    average_fill_price NUMERIC(12, 2),
    slippage_bps NUMERIC(8, 2) DEFAULT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING' CONSTRAINT trade_orders_status_check CHECK (
        status IN (
            'PENDING',
            'PENDING_ENTRY',
            'OPEN',
            'TRIGGER_PENDING',
            'PARTIAL',
            'FILLED',
            'CANCELLED',
            'REJECTED'
        )
    ),
    is_paper BOOLEAN NOT NULL DEFAULT FALSE,
    auto_trail_sl BOOLEAN NOT NULL DEFAULT FALSE,
    parent_order_id UUID REFERENCES public.trade_orders(id) ON DELETE SET NULL,
    oco_partner_order_id UUID REFERENCES public.trade_orders(id) ON DELETE SET NULL,
    bracket_role TEXT CHECK (bracket_role IN ('ENTRY', 'TARGET', 'STOP_LOSS')),
    basket_id UUID NULL,
    trailing_sl_rule JSONB,
    broker_raw_response JSONB,
    last_reconciled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trade_orders_user_created
    ON public.trade_orders (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trade_orders_active_trail
    ON public.trade_orders (user_id, symbol, status)
    WHERE auto_trail_sl = TRUE;

CREATE UNIQUE INDEX IF NOT EXISTS uq_trade_orders_user_idempotency
    ON public.trade_orders (user_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_trade_orders_reconcile
    ON public.trade_orders (broker_id, status, updated_at)
    WHERE is_paper = FALSE AND status IN ('PENDING', 'OPEN', 'TRIGGER_PENDING', 'PARTIAL');

CREATE INDEX IF NOT EXISTS idx_trade_orders_oco_partner
    ON public.trade_orders (oco_partner_order_id)
    WHERE oco_partner_order_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_trade_orders_basket_id
    ON public.trade_orders (basket_id)
    WHERE basket_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_trade_orders_filled_slippage
    ON public.trade_orders (user_id, broker_id, updated_at DESC)
    WHERE status IN ('FILLED', 'PARTIAL');

CREATE INDEX IF NOT EXISTS idx_trade_orders_broker_oid
    ON public.trade_orders (broker_id, broker_order_id)
    WHERE broker_order_id IS NOT NULL;

ALTER TABLE public.trade_orders ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own trade_orders" ON public.trade_orders;
CREATE POLICY "Users can view own trade_orders"
    ON public.trade_orders FOR SELECT
    USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on trade_orders" ON public.trade_orders;
CREATE POLICY "Service role full access on trade_orders"
    ON public.trade_orders FOR ALL
    USING (auth.jwt() ->> 'role' = 'service_role');

-- ------------------------------------------------------------------------------
-- 9. TABLE: public.paper_positions (₹2,00,000 Paper Sandbox Ledger)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.paper_positions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    exchange TEXT NOT NULL DEFAULT 'NSE',
    quantity INTEGER NOT NULL DEFAULT 0,
    average_buy_price NUMERIC(12, 2) NOT NULL DEFAULT 0,
    realized_pnl NUMERIC(14, 2) NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, symbol)
);

CREATE INDEX IF NOT EXISTS idx_paper_positions_user
    ON public.paper_positions (user_id);

ALTER TABLE public.paper_positions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own paper_positions" ON public.paper_positions;
CREATE POLICY "Users can view own paper_positions"
    ON public.paper_positions FOR SELECT
    USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on paper_positions" ON public.paper_positions;
CREATE POLICY "Service role full access on paper_positions"
    ON public.paper_positions FOR ALL
    USING (auth.jwt() ->> 'role' = 'service_role');

-- ------------------------------------------------------------------------------
-- 10. TABLE: public.user_strategy_rules (Safe AST Rules & TradingView Webhooks)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_strategy_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    symbol TEXT NOT NULL,
    exchange TEXT NOT NULL DEFAULT 'NSE',
    action TEXT NOT NULL CHECK (action IN ('BUY', 'SELL')),
    order_type TEXT NOT NULL DEFAULT 'LIMIT' CHECK (order_type IN ('LIMIT', 'SL-L', 'MARKET')),
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    product TEXT NOT NULL DEFAULT 'cash',
    conditions_json JSONB NOT NULL DEFAULT '{"logic":"ALL","clauses":[]}'::jsonb,
    webhook_secret_hash TEXT NULL,
    execution_mode TEXT NOT NULL DEFAULT 'CONFIRM' CHECK (execution_mode IN ('CONFIRM', 'INSTANT')),
    is_paper BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_triggered_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_strategy_rules_user_active
    ON public.user_strategy_rules (user_id, is_active);

ALTER TABLE public.user_strategy_rules ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users manage own strategy rules" ON public.user_strategy_rules;
CREATE POLICY "Users manage own strategy rules"
    ON public.user_strategy_rules
    FOR ALL
    USING ((SELECT auth.uid()) = user_id)
    WITH CHECK ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access strategy rules" ON public.user_strategy_rules;
CREATE POLICY "Service role full access strategy rules"
    ON public.user_strategy_rules
    FOR ALL
    TO service_role
    USING (TRUE)
    WITH CHECK (TRUE);

-- ------------------------------------------------------------------------------
-- 11. TABLE: public.user_devices
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_token TEXT NOT NULL,
    platform TEXT DEFAULT 'unknown',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.user_devices ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users manage own user_devices" ON public.user_devices;
CREATE POLICY "Users manage own user_devices"
    ON public.user_devices
    FOR ALL
    USING ((SELECT auth.uid()) = user_id)
    WITH CHECK ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on user_devices" ON public.user_devices;
CREATE POLICY "Service role full access on user_devices"
    ON public.user_devices
    FOR ALL
    TO service_role
    USING (TRUE)
    WITH CHECK (TRUE);

-- ------------------------------------------------------------------------------
-- 12. TABLE: public.cron_locks (PgBouncer-Safe Distributed Cron Lease Table)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cron_locks (
    lock_id BIGINT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);

ALTER TABLE public.cron_locks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.cron_locks FROM anon;
REVOKE ALL ON TABLE public.cron_locks FROM authenticated;
GRANT ALL ON TABLE public.cron_locks TO service_role;
GRANT ALL ON TABLE public.cron_locks TO postgres;

-- ------------------------------------------------------------------------------
-- 13. MAINTENANCE & pg_cron: 30-Day Historical Alert Pruning
-- ------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.prune_historical_stok_alerts(retention_days INTEGER DEFAULT 30)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM public.stok_alerts
    WHERE created_at < (NOW() - (retention_days || ' days')::INTERVAL);
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$;

REVOKE ALL ON FUNCTION public.prune_historical_stok_alerts(INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.prune_historical_stok_alerts(INTEGER) TO service_role;
GRANT EXECUTE ON FUNCTION public.prune_historical_stok_alerts(INTEGER) TO postgres;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        IF EXISTS (SELECT 1 FROM cron.job WHERE jobname = 'stokvigil_daily_alert_prune') THEN
            PERFORM cron.unschedule('stokvigil_daily_alert_prune');
        END IF;
        PERFORM cron.schedule(
            'stokvigil_daily_alert_prune',
            '0 3 * * *',
            'SELECT public.prune_historical_stok_alerts(30);'
        );
    END IF;
END $$;
