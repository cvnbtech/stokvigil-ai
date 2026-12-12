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

// Smoked Amber & Gold Liquid Glass Theme (True Optical Glass Tokens)
export const C = {
  bg:           "#0D0B0A",
  bgCard:       "rgba(32, 28, 24, 0.34)",
  bgCard2:      "rgba(255, 250, 240, 0.07)",
  glassShell:   "rgba(28, 24, 21, 0.32)",
  glassCard:    "rgba(255, 248, 238, 0.075)",
  glassCardHi:  "rgba(255, 248, 238, 0.13)",
  border:       "rgba(255, 244, 228, 0.22)",
  rimSpec:      "rgba(255, 250, 240, 0.46)",
  borderCyan:   "rgba(249, 115, 22, 0.50)",
  borderViolet: "rgba(250, 204, 21, 0.42)",
  borderAmber:  "rgba(249, 115, 22, 0.50)",
  borderGold:   "rgba(250, 204, 21, 0.42)",
  cyan:         "#F97316",
  amberPrimary: "#F97316",
  violet:       "#FACC15",
  gold:         "#FACC15",
  amberGlow:    "rgba(249, 115, 22, 0.48)",
  heroGradient: "linear-gradient(135deg, #FDE047 0%, #FB923C 48%, #EA580C 100%)",
  emerald:      "#34D399",
  rose:         "#FB7185",
  amber:        "#F59E0B",
  white:        "#FAF7F2",
  inkDark:      "#0E0D0C",
  gray1:        "#DBD4CA",
  gray2:        "#B5ACA0",
  gray3:        "#27221E",
};

export const TABULAR_NUMS_STYLE: React.CSSProperties = {
  fontVariantNumeric: "tabular-nums",
};

export const GLASS_CARD_STYLE: React.CSSProperties = {
  background: "linear-gradient(135deg, rgba(255, 248, 238, 0.11) 0%, rgba(255, 248, 238, 0.04) 55%, rgba(20, 17, 15, 0.18) 100%)",
  backdropFilter: "blur(28px) saturate(185%)",
  WebkitBackdropFilter: "blur(28px) saturate(185%)",
  border: `1px solid rgba(255, 244, 228, 0.22)`,
  boxShadow: `inset 1px 1px 0 rgba(255, 250, 240, 0.36), inset -1px -1px 0 rgba(255, 255, 255, 0.06), 0 18px 40px -14px rgba(0,0,0,0.55)`,
};

export const GLASS_SHELL_STYLE: React.CSSProperties = {
  background: "linear-gradient(135deg, rgba(255, 248, 238, 0.11) 0%, rgba(34, 29, 25, 0.32) 48%, rgba(16, 14, 12, 0.42) 100%)",
  backdropFilter: "blur(40px) saturate(195%)",
  WebkitBackdropFilter: "blur(40px) saturate(195%)",
  border: `1.5px solid rgba(255, 244, 228, 0.28)`,
  boxShadow: `inset 1.5px 1.5px 0 rgba(255, 250, 240, 0.48), inset -1px -1px 0 rgba(255, 255, 255, 0.08), 0 36px 80px -16px rgba(0,0,0,0.72)`,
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
