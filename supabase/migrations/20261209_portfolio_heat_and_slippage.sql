-- Phase F Migration: Portfolio Heat Risk Cap & Signal-to-Fill Slippage Telemetry
-- Zero Redis, Zero Client DB, InitPlan RLS preserved

-- 1. Open-Risk Portfolio Heat Cap & Trading Capital Reference on profiles
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS max_portfolio_heat_pct NUMERIC(5, 2) DEFAULT 5.00,
    ADD COLUMN IF NOT EXISTS trading_capital_inr NUMERIC(14, 2) DEFAULT NULL;

-- 2. Signal-to-Fill Execution Slippage Columns on trade_orders
ALTER TABLE public.trade_orders
    ADD COLUMN IF NOT EXISTS intended_price NUMERIC(12, 2) DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS slippage_bps NUMERIC(8, 2) DEFAULT NULL;

CREATE INDEX IF NOT EXISTS idx_trade_orders_filled_slippage
    ON public.trade_orders (user_id, broker_id, updated_at DESC)
    WHERE status IN ('FILLED', 'PARTIAL');
