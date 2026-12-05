-- Phase E Migration: Multi-Leg Basket Grouping & Custom Quant Rules / Webhook Runner
-- Zero Redis, Zero Client DB, Strict Supabase InitPlan RLS

-- 1. Link multi-leg option / strategy orders under a shared basket_id
ALTER TABLE public.trade_orders
  ADD COLUMN IF NOT EXISTS basket_id UUID NULL;

CREATE INDEX IF NOT EXISTS idx_trade_orders_basket_id
  ON public.trade_orders(basket_id)
  WHERE basket_id IS NOT NULL;

-- 2. User-defined quantitative strategy rules & TradingView webhook endpoints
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
  ON public.user_strategy_rules(user_id, is_active);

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
