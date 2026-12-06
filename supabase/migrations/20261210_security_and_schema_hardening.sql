-- ==============================================================================
-- StokVigil AI Migration: 20261210_security_and_schema_hardening.sql
-- Fixes RLS security gaps, missing columns/tables/indexes/enum values, and
-- adds PgBouncer-safe distributed cron locking.
-- ==============================================================================

-- 1. Lock down public.market_memory_cache strictly to service_role / postgres
ALTER TABLE public.market_memory_cache ENABLE ROW LEVEL SECURITY;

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

-- 2. Add missing profile columns referenced by backend code
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS fcm_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user',
    ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;

-- 3. Protect server-controlled & privileged profile columns from direct client self-modification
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

-- 4. Create public.user_devices if missing (used by delete_user_account)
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

-- 5. Add missing index on trade_orders for broker postback reconciliation
CREATE INDEX IF NOT EXISTS idx_trade_orders_broker_oid
    ON public.trade_orders (broker_id, broker_order_id)
    WHERE broker_order_id IS NOT NULL;

-- 6. Extend catalyst_type_enum with CUSTOM_RULE_WEBHOOK (idempotent)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'catalyst_type_enum') THEN
        BEGIN
            ALTER TYPE catalyst_type_enum ADD VALUE IF NOT EXISTS 'CUSTOM_RULE_WEBHOOK';
        EXCEPTION WHEN duplicate_object THEN
            NULL;
        END;
    END IF;
END $$;

-- 7. PgBouncer-safe distributed cron lock table (replaces session advisory locks on port 6543)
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
