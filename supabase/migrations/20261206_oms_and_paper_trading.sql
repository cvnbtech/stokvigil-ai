-- Migration: OMS Trade Orders, Paper Trading Positions & Risk Guardrails
-- Date: 2026-12-06
-- Compliance: InitPlan RLS using (SELECT auth.uid()) = user_id for O(1) per-query auth evaluation

-- 1. Persistent Order Management System (OMS) Ledger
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
    trigger_price NUMERIC(12, 2),
    average_fill_price NUMERIC(12, 2),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        status IN ('PENDING', 'OPEN', 'TRIGGER_PENDING', 'PARTIAL', 'FILLED', 'CANCELLED', 'REJECTED')
    ),
    is_paper BOOLEAN NOT NULL DEFAULT FALSE,
    auto_trail_sl BOOLEAN NOT NULL DEFAULT FALSE,
    parent_order_id UUID REFERENCES public.trade_orders(id) ON DELETE SET NULL,
    trailing_sl_rule JSONB,
    broker_raw_response JSONB,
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

-- 2. Paper Trading Virtual Positions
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

-- 3. Profile Virtual Cash & Daily Loss Guardrail Columns
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS paper_cash_balance NUMERIC(14, 2) NOT NULL DEFAULT 200000.00,
    ADD COLUMN IF NOT EXISTS max_daily_loss_inr NUMERIC(12, 2) DEFAULT NULL;

-- 4. Enable Row Level Security (InitPlan Optimized)
ALTER TABLE public.trade_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.paper_positions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own trade_orders" ON public.trade_orders;
CREATE POLICY "Users can view own trade_orders" ON public.trade_orders
    FOR SELECT USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on trade_orders" ON public.trade_orders;
CREATE POLICY "Service role full access on trade_orders" ON public.trade_orders
    FOR ALL USING (auth.jwt() ->> 'role' = 'service_role');

DROP POLICY IF EXISTS "Users can view own paper_positions" ON public.paper_positions;
CREATE POLICY "Users can view own paper_positions" ON public.paper_positions
    FOR SELECT USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS "Service role full access on paper_positions" ON public.paper_positions;
CREATE POLICY "Service role full access on paper_positions" ON public.paper_positions
    FOR ALL USING (auth.jwt() ->> 'role' = 'service_role');
