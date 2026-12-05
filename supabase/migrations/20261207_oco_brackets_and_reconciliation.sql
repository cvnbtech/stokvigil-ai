-- Migration: OCO Bracket Linkage & Broker Order-Book Reconciliation
-- Date: 2026-12-07

ALTER TABLE public.trade_orders
    ADD COLUMN IF NOT EXISTS oco_partner_order_id UUID REFERENCES public.trade_orders(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS bracket_role TEXT CHECK (bracket_role IN ('ENTRY', 'TARGET', 'STOP_LOSS')),
    ADD COLUMN IF NOT EXISTS last_reconciled_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_trade_orders_reconcile
    ON public.trade_orders (broker_id, status, updated_at)
    WHERE is_paper = FALSE AND status IN ('PENDING', 'OPEN', 'TRIGGER_PENDING', 'PARTIAL');

CREATE INDEX IF NOT EXISTS idx_trade_orders_oco_partner
    ON public.trade_orders (oco_partner_order_id)
    WHERE oco_partner_order_id IS NOT NULL;
