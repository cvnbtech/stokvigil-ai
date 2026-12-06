import { createClient, SupabaseClient } from "@supabase/supabase-js";

export const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL || process.env.SUPABASE_URL || "").trim();
export const SUPABASE_ANON_KEY = (process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || process.env.SUPABASE_ANON_KEY || "").trim();
export const BACKEND_URL = (process.env.NEXT_PUBLIC_BACKEND_URL || process.env.STOKVIGIL_BACKEND_URL || "").replace(/\/+$/, "");

export const isSupabaseConfigured = Boolean(
  SUPABASE_URL &&
  !SUPABASE_URL.includes("your-supabase-project") &&
  SUPABASE_ANON_KEY &&
  !SUPABASE_ANON_KEY.includes("dummy") &&
  !SUPABASE_ANON_KEY.includes("your-anon-key")
);

export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(SUPABASE_URL, SUPABASE_ANON_KEY)
  : null;

// Smoked Amber & Gold Liquid Glass Theme (Single Unified Design System)
export const C = {
  bg:           "#0E0D0C",
  bgCard:       "rgba(24, 21, 19, 0.62)",
  bgCard2:      "rgba(255, 255, 255, 0.055)",
  glassShell:   "rgba(24, 21, 19, 0.56)",
  glassCard:    "rgba(255, 255, 255, 0.055)",
  glassCardHi:  "rgba(255, 255, 255, 0.095)",
  border:       "rgba(255, 240, 220, 0.14)",
  rimSpec:      "rgba(255, 240, 220, 0.30)",
  borderCyan:   "rgba(249, 115, 22, 0.42)",
  borderViolet: "rgba(250, 204, 21, 0.36)",
  borderAmber:  "rgba(249, 115, 22, 0.42)",
  borderGold:   "rgba(250, 204, 21, 0.36)",
  cyan:         "#F97316",
  violet:       "#FACC15",
  gold:         "#FACC15",
  amberGlow:    "rgba(249, 115, 22, 0.42)",
  heroGradient: "linear-gradient(135deg, #FACC15 0%, #F97316 48%, #DC2626 100%)",
  emerald:      "#34D399",
  rose:         "#FB7185",
  amber:        "#F59E0B",
  white:        "#FAF7F2",
  gray1:        "#B8B0A6",
  gray2:        "#837B72",
  gray3:        "#27221E",
};

export const GLASS_CARD_STYLE: React.CSSProperties = {
  background: C.glassCard,
  backdropFilter: "blur(24px) saturate(165%)",
  WebkitBackdropFilter: "blur(24px) saturate(165%)",
  border: `1px solid ${C.border}`,
  boxShadow: `inset 0 1px 0 ${C.rimSpec}, 0 16px 38px -14px rgba(0,0,0,0.55)`,
};

export const GLASS_SHELL_STYLE: React.CSSProperties = {
  background: C.glassShell,
  backdropFilter: "blur(34px) saturate(185%)",
  WebkitBackdropFilter: "blur(34px) saturate(185%)",
  border: `1.5px solid ${C.border}`,
  boxShadow: `inset 1px 1.5px 0 ${C.rimSpec}, inset -1px -1px 0 rgba(255,255,255,0.05), 0 32px 72px -18px rgba(0,0,0,0.68)`,
};

export interface HoldingItem {
  symbol: string;
  name?: string;
  exchange?: string;
  clean_symbol?: string;
  full_symbol?: string;
  qty: number;
  avg: number;
  price: number;
  pnl: number;
  pnlPct: number;
  changePct?: number | null;
  dayHigh: number | null;
  dayLow: number | null;
  high52: number | null;
  sector: string;
  signal: string;
  signalType: "strong_buy" | "buy" | "sell" | "hold" | "neutral" | "monitoring" | string;
  target?: string | null;
  sl?: string | null;
  trailing_sl?: string | null;
  confluence_score?: number | null;
  camarilla_levels?: {
    h5?: number | null;
    h4?: number | null;
    h3?: number | null;
    l3?: number | null;
    l4?: number | null;
    l5?: number | null;
  } | null;
  camarilla_open_type?: string | null;
  camarilla_cluster?: {
    is_pivot_cluster?: boolean;
    cluster_type?: string;
    description?: string;
  } | null;
  candlestick_patterns?: {
    primary_pattern?: string;
    pattern_label?: string;
    is_location_valid?: boolean;
    anchored_level?: string;
    upper_wick_ratio?: number;
    lower_wick_ratio?: number;
    is_upper_wick_rejection?: boolean;
    is_lower_wick_rejection?: boolean;
    is_inside_bar?: boolean;
    is_nr7?: boolean;
    is_unanchored_churn?: boolean;
  } | null;
  derivatives?: {
    is_fo_stock?: boolean;
    fo_oi_status?: string;
    pcr?: number | null;
    max_pain?: number | null;
    vsa_regime?: string;
  } | null;
  sector_rs?: {
    sector_name?: string;
    sector_rs_regime?: string;
    sector_rs_rating?: number;
  } | null;
  event_risk?: {
    has_imminent_event_risk?: boolean;
    days_to_earnings?: number;
    event_description?: string;
  } | null;
  liquidity_info?: {
    turnover_cr?: number | null;
    is_illiquid?: boolean;
    min_turnover_threshold_cr?: number;
    bid_ask_spread_pct?: number | null;
    illiquid_reason?: string | null;
  } | null;
  overnight_risk?: {
    has_gap_risk?: boolean;
    estimated_var_pct?: number | null;
    india_vix?: number | null;
    stock_beta?: number | null;
    guidance?: string | null;
  } | null;
}
