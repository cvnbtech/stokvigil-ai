"use client";

import React, { useState, useEffect } from "react";
import { supabase } from "./ui/DesignTokens";

export interface BacktestTrade {
  entry_date: string;
  exit_date: string;
  type: string;
  entry_price: number;
  exit_price: number;
  quantity: number;
  pnl: number;
  return_pct: number;
  exit_reason: string;
  bars_held: number;
}

export interface BacktestEquityPoint {
  date: string;
  equity: number;
}

export interface BacktestResult {
  status: string;
  symbol: string;
  resolved_ticker: string;
  period: string;
  interval: string;
  strategy: string;
  initial_capital: number;
  final_capital: number;
  total_pnl: number;
  total_return_pct: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate_pct: number;
  target_1_hit_rate_pct: number;
  profit_factor: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  average_trade_return_pct: number;
  average_holding_period_bars: number;
  recent_trades: BacktestTrade[];
  equity_curve: BacktestEquityPoint[];
  disclaimer: string;
}

interface BacktestViewProps {
  backendUrl?: string;
  initialSymbol?: string;
  onBack?: () => void;
  authToken?: string;
  userId?: string;
}

export interface PortfolioFold {
  fold: number;
  label: string;
  trades: number;
  win_rate_pct: number;
  net_pnl: number;
  sharpe_ratio: number;
}

export interface PortfolioBacktestResult {
  status: string;
  symbols_tested: string[];
  period: string;
  interval: string;
  strategy: string;
  initial_capital: number;
  final_capital: number;
  total_pnl: number;
  portfolio_return_pct: number;
  total_trades: number;
  avg_win_rate_pct: number;
  avg_sharpe_ratio: number;
  nifty_benchmark_return_pct: number | null;
  alpha_vs_nifty_pct: number | null;
  monte_carlo_dd_p50_pct: number;
  monte_carlo_dd_p95_pct: number;
  walk_forward_folds: PortfolioFold[];
  equity_curve?: BacktestEquityPoint[];
  disclaimer: string;
}

const C = {
  bg: "#141210",
  card: "rgba(255,255,255,0.045)",
  cardHover: "rgba(255,255,255,0.08)",
  cyan: "#F97316",
  borderCyan: "rgba(249,115,22,0.3)",
  emerald: "#10B981",
  borderEmerald: "rgba(16,185,129,0.3)",
  rose: "#EF4444",
  borderRose: "rgba(239,68,68,0.3)",
  amber: "#F59E0B",
  violet: "#FACC15",
  white: "#FAF7F2",
  gray1: "#DBD4CA",
  gray2: "#B5ACA0",
  border: "rgba(255,244,228,0.14)",
};

export default function BacktestView({
  backendUrl,
  initialSymbol = "",
  onBack,
  authToken,
  userId,
}: BacktestViewProps) {
  const [mode, setMode] = useState<"single" | "portfolio" | "custom">("single");
  const [symbol, setSymbol] = useState(initialSymbol);
  const [portfolioSymbols, setPortfolioSymbols] = useState("RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK");
  const [maxPositions, setMaxPositions] = useState(3);
  const [walkForwardSplits, setWalkForwardSplits] = useState(3);
  const [strategy, setStrategy] = useState("camarilla_breakout");
  const [period, setPeriod] = useState("1y");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [portfolioResult, setPortfolioResult] = useState<PortfolioBacktestResult | null>(null);

  // Custom Quant Rule Builder + TradingView Webhook State
  const [ruleName, setRuleName] = useState("RSI Oversold + VWAP Reclaim");
  const [ruleLogic, setRuleLogic] = useState<"ALL" | "ANY">("ALL");
  const [ruleClauses, setRuleClauses] = useState<Array<{ left: string; op: string; right: string }>>([
    { left: "RSI_14", op: "<", right: "40" },
    { left: "CLOSE", op: ">", right: "VWAP" },
  ]);
  const [ruleExecMode, setRuleExecMode] = useState<"CONFIRM" | "INSTANT">("CONFIRM");
  const [savedWebhookInfo, setSavedWebhookInfo] = useState<{ path: string; secret: string } | null>(null);
  const [savedRules, setSavedRules] = useState<any[]>([]);

  const loadSavedRules = async () => {
    if (!userId) return;
    try {
      const headers = await getRuleAuthHeaders();
      const res = await fetch(`/api/v1/rules?user_id=${encodeURIComponent(userId)}`, { headers });
      if (res.ok) {
        const body = await res.json();
        setSavedRules(Array.isArray(body?.rules) ? body.rules : []);
      }
    } catch {}
  };

  useEffect(() => {
    if (mode === "custom" && userId) {
      loadSavedRules();
    }
  }, [mode, userId]);

  const toggleSavedRule = async (ruleId: string, nextActive: boolean) => {
    if (!userId) return;
    try {
      const headers = await getRuleAuthHeaders();
      const res = await fetch(
        `/api/v1/rules/${encodeURIComponent(ruleId)}?user_id=${encodeURIComponent(userId)}&is_active=${nextActive}`,
        { method: "PATCH", headers }
      );
      if (res.ok) {
        setSavedRules((prev) => prev.map((r) => (r.id === ruleId ? { ...r, is_active: nextActive } : r)));
      }
    } catch {}
  };

  const deleteSavedRule = async (ruleId: string) => {
    if (!userId) return;
    try {
      const headers = await getRuleAuthHeaders();
      const res = await fetch(
        `/api/v1/rules/${encodeURIComponent(ruleId)}?user_id=${encodeURIComponent(userId)}`,
        { method: "DELETE", headers }
      );
      if (res.ok) {
        setSavedRules((prev) => prev.filter((r) => r.id !== ruleId));
      }
    } catch {}
  };

  const getRuleAuthHeaders = async () => {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (authToken) {
      h["Authorization"] = `Bearer ${authToken}`;
    } else if (supabase) {
      try {
        const { data } = await supabase.auth.getSession();
        if (data?.session?.access_token) h["Authorization"] = `Bearer ${data.session.access_token}`;
      } catch {}
    }
    return h;
  };

  const runCustomRuleBacktest = async () => {
    const sym = (symbol || "RELIANCE").trim().toUpperCase();
    setLoading(true);
    setError(null);
    setPortfolioResult(null);
    try {
      const headers = await getRuleAuthHeaders();
      const res = await fetch(`/api/v1/rules/backtest`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          symbol: sym,
          period,
          interval: "1d",
          conditions_json: { logic: ruleLogic, clauses: ruleClauses },
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `Custom rule backtest failed (${res.status})`);
      }
      setResult(await res.json());
    } catch (e: any) {
      setError(e.message || "Failed to execute custom rule backtest.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  const saveCustomRule = async () => {
    if (!userId) {
      setError("Sign in required to save rules & generate TradingView webhooks.");
      return;
    }
    const sym = (symbol || "RELIANCE").trim().toUpperCase();
    setLoading(true);
    setError(null);
    try {
      const headers = await getRuleAuthHeaders();
      const res = await fetch(`/api/v1/rules`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          user_id: userId,
          name: ruleName.trim() || "Custom Rule",
          symbol: sym,
          exchange: "NSE",
          action: "BUY",
          order_type: "LIMIT",
          quantity: 1,
          product: "cash",
          conditions_json: { logic: ruleLogic, clauses: ruleClauses },
          execution_mode: ruleExecMode,
          is_paper: true,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body?.detail || "Unable to save rule");
      setSavedWebhookInfo({
        path: String(body.webhook_path || ""),
        secret: String(body.webhook_secret || ""),
      });
      await loadSavedRules();
    } catch (e: any) {
      setError(e.message || "Unable to persist custom rule.");
    } finally {
      setLoading(false);
    }
  };

  const resolvedBackend =
    backendUrl ||
    process.env.NEXT_PUBLIC_BACKEND_URL ||
    "https://stokvigil-ai.onrender.com";

  const runPortfolioBacktest = async (
    symsText = portfolioSymbols,
    stratToRun = strategy,
    periodToRun = period
  ) => {
    const syms = symsText
      .split(",")
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (syms.length === 0) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (authToken) {
        headers["Authorization"] = `Bearer ${authToken}`;
      } else {
        const { data } = await supabase.auth.getSession();
        if (data?.session?.access_token) {
          headers["Authorization"] = `Bearer ${data.session.access_token}`;
        }
      }

      const res = await fetch(`${resolvedBackend}/api/market/portfolio-backtest`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          symbols: syms,
          period: periodToRun,
          interval: "1d",
          strategy: stratToRun,
          capital: 500000,
          max_concurrent_positions: maxPositions,
          walk_forward_splits: walkForwardSplits,
          risk_pct: 1.0,
          slippage_bps: 10.0,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        if (res.status === 401) {
          throw new Error("Authentication required. Please sign in to run portfolio backtests.");
        }
        throw new Error(errData?.detail || `Portfolio backtest failed (${res.status})`);
      }
      const data: PortfolioBacktestResult = await res.json();
      setPortfolioResult(data);
    } catch (e: any) {
      setError(e.message || "Failed to execute portfolio walk-forward replay.");
      setPortfolioResult(null);
    } finally {
      setLoading(false);
    }
  };

  const runBacktest = async (symToRun = symbol, stratToRun = strategy, periodToRun = period) => {
    if (mode === "portfolio") {
      await runPortfolioBacktest(portfolioSymbols, stratToRun, periodToRun);
      return;
    }
    setPortfolioResult(null);
    if (!symToRun.trim()) return;
    setLoading(true);
    setError(null);

    try {
      const cleanSym = symToRun.trim().toUpperCase();

      let token = authToken;
      if (!token && supabase) {
        try {
          const { data } = await supabase.auth.getSession();
          token = data?.session?.access_token || "";
        } catch (_) {}
      }

      const headers: Record<string, string> = {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      };

      const res = await fetch(
        `${resolvedBackend}/api/market/backtest?symbol=${encodeURIComponent(
          cleanSym
        )}&period=${periodToRun}&strategy=${stratToRun}&capital=200000&risk_budget=2000`,
        { headers }
      );

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        if (res.status === 401) {
          throw new Error("Authentication required. Please sign in to run strategy backtests.");
        }
        throw new Error(errData?.detail || `Backtest failed with status ${res.status}`);
      }

      const data: BacktestResult = await res.json();
      setResult(data);
    } catch (e: any) {
      console.error("Backtest execution error:", e);
      setError(e.message || "Failed to execute backtest. Historical exchange data unavailable.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialSymbol && initialSymbol.trim()) {
      setSymbol(initialSymbol);
      runBacktest(initialSymbol, strategy, period);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialSymbol]);

  // Compute SVG coordinates for Equity Curve
  const renderEquityChart = (
    customCurve?: BacktestEquityPoint[],
    customPnl?: number,
    customInitCap?: number,
    customFinalCap?: number
  ) => {
    const curve = customCurve ?? result?.equity_curve;
    if (!curve || curve.length < 2) return null;
    const initCap = customInitCap ?? result?.initial_capital ?? curve[0]?.equity;
    const finalCap = customFinalCap ?? result?.final_capital ?? curve[curve.length - 1]?.equity;
    const equities = curve.map((p) => p.equity);
    const minEq = Math.min(...equities);
    const maxEq = Math.max(...equities);
    const range = maxEq - minEq || 1;

    const width = 600;
    const height = 180;
    const padding = 20;

    const points = curve.map((pt, i) => {
      const x = padding + (i / (curve.length - 1)) * (width - 2 * padding);
      const y = height - padding - ((pt.equity - minEq) / range) * (height - 2 * padding);
      return { x, y, eq: pt.equity, date: pt.date };
    });

    const pathD = points.reduce((acc, p, i) => `${acc} ${i === 0 ? "M" : "L"} ${p.x},${p.y}`, "");
    const areaD = `${pathD} L ${points[points.length - 1].x},${height - padding} L ${points[0].x},${height - padding} Z`;
    const isProfit = (customPnl ?? result?.total_pnl ?? 0) >= 0;
    const strokeColor = isProfit ? C.emerald : C.rose;

    return (
      <div style={{ width: "100%", overflowX: "auto" }}>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          style={{ width: "100%", height: 180, display: "block" }}
        >
          <defs>
            <linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={strokeColor} stopOpacity="0.3" />
              <stop offset="100%" stopColor={strokeColor} stopOpacity="0.0" />
            </linearGradient>
          </defs>
          {/* Baseline */}
          <line
            x1={padding}
            y1={height - padding}
            x2={width - padding}
            y2={height - padding}
            stroke="rgba(255,255,255,0.1)"
            strokeDasharray="4 4"
          />
          {/* Fill Area */}
          <path d={areaD} fill="url(#eqGrad)" />
          {/* Line */}
          <path
            d={pathD}
            fill="none"
            stroke={strokeColor}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Start and End nodes */}
          {points.length > 0 && (
            <>
              <circle cx={points[0].x} cy={points[0].y} r="4" fill={strokeColor} />
              <circle
                cx={points[points.length - 1].x}
                cy={points[points.length - 1].y}
                r="5"
                fill={strokeColor}
                stroke="#fff"
                strokeWidth="1.5"
              />
            </>
          )}
        </svg>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            fontSize: 10,
            color: C.gray2,
            marginTop: 4,
            padding: "0 8px",
          }}
        >
          <span>Start: ₹{initCap?.toLocaleString("en-IN")}</span>
          <span>End: ₹{finalCap?.toLocaleString("en-IN")}</span>
        </div>
      </div>
    );
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18, width: "100%" }}>
      {/* Header Banner */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {onBack && (
            <button
              onClick={onBack}
              style={{
                background: "rgba(255,255,255,0.06)",
                border: `1px solid ${C.border}`,
                color: C.white,
                borderRadius: 8,
                padding: "6px 12px",
                fontSize: 11,
                fontWeight: 700,
                cursor: "pointer",
              }}
            >
              ← Back
            </button>
          )}
          <div>
            <div style={{ fontSize: 16, fontWeight: 900, color: C.white, display: "flex", alignItems: "center", gap: 6 }}>
              <span>🧪 Strategy Backtester</span>
              <span
                style={{
                  fontSize: 9,
                  background: "rgba(249,115,22,0.15)",
                  color: C.cyan,
                  padding: "2px 6px",
                  borderRadius: 6,
                  fontWeight: 800,
                  border: `1px solid ${C.borderCyan}`,
                }}
              >
                NSE & BSE REPLAY
              </span>
            </div>
            <div style={{ fontSize: 11, color: C.gray1, marginTop: 2 }}>
              Institutional mathematical backtesting on historical exchange bars with 1% capital risk sizing.
            </div>
          </div>
        </div>
      </div>

      {/* Control Panel */}
      <div
        style={{
          background: C.card,
          border: `1px solid ${C.border}`,
          borderRadius: 14,
          padding: 14,
          display: "flex",
          flexDirection: "column",
          gap: 12,
        }}
      >
        {/* Mode Switcher */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6, background: "#141210", padding: 4, borderRadius: 10, border: `1px solid ${C.border}` }}>
          <button
            type="button"
            onClick={() => { setMode("single"); setPortfolioResult(null); setError(null); }}
            style={{
              padding: "7px 8px",
              borderRadius: 8,
              border: "none",
              cursor: "pointer",
              fontSize: 10.5,
              fontWeight: 800,
              background: mode === "single" ? "rgba(249,115,22,0.18)" : "transparent",
              color: mode === "single" ? C.cyan : C.gray2,
            }}
          >
            📈 Single Stock
          </button>
          <button
            type="button"
            onClick={() => { setMode("portfolio"); setResult(null); setError(null); }}
            style={{
              padding: "7px 8px",
              borderRadius: 8,
              border: "none",
              cursor: "pointer",
              fontSize: 10.5,
              fontWeight: 800,
              background: mode === "portfolio" ? "rgba(250,204,21,0.22)" : "transparent",
              color: mode === "portfolio" ? "#FDE68A" : C.gray2,
            }}
          >
            🧭 Walk-Forward
          </button>
          <button
            type="button"
            onClick={() => { setMode("custom"); setPortfolioResult(null); setError(null); }}
            style={{
              padding: "7px 8px",
              borderRadius: 8,
              border: "none",
              cursor: "pointer",
              fontSize: 10.5,
              fontWeight: 800,
              background: mode === "custom" ? "rgba(16,185,129,0.18)" : "transparent",
              color: mode === "custom" ? C.emerald : C.gray2,
            }}
          >
            🛠️ Rule Builder
          </button>
        </div>

        {/* Symbol / Basket / Custom Rule Control */}
        {mode === "custom" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: 8 }}>
              <input
                type="text"
                value={ruleName}
                onChange={(e) => setRuleName(e.target.value)}
                placeholder="Rule Name..."
                style={{ background: "#141210", border: `1px solid ${C.border}`, borderRadius: 8, padding: "7px 10px", color: C.white, fontSize: 12, fontWeight: 700 }}
              />
              <input
                type="text"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                placeholder="RELIANCE / TCS"
                style={{ background: "#141210", border: `1px solid ${C.borderCyan}`, borderRadius: 8, padding: "7px 10px", color: C.white, fontSize: 12, fontWeight: 800 }}
              />
            </div>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>MATCH LOGIC</span>
              <div style={{ display: "flex", gap: 6 }}>
                {(["ALL", "ANY"] as const).map((lg) => (
                  <button
                    key={lg}
                    type="button"
                    onClick={() => setRuleLogic(lg)}
                    style={{
                      padding: "4px 10px", borderRadius: 6, border: `1px solid ${ruleLogic === lg ? C.emerald : C.border}`,
                      background: ruleLogic === lg ? "rgba(16,185,129,0.16)" : "#141210",
                      color: ruleLogic === lg ? C.emerald : C.gray2, fontSize: 10, fontWeight: 800, cursor: "pointer",
                    }}
                  >
                    {lg === "ALL" ? "AND (ALL)" : "OR (ANY)"}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setRuleExecMode(ruleExecMode === "CONFIRM" ? "INSTANT" : "CONFIRM")}
                  style={{
                    padding: "4px 10px", borderRadius: 6, border: `1px solid ${C.border}`,
                    background: "#141210", color: ruleExecMode === "CONFIRM" ? C.cyan : C.amber, fontSize: 10, fontWeight: 800, cursor: "pointer",
                  }}
                >
                  Webhook: {ruleExecMode}
                </button>
              </div>
            </div>

            {ruleClauses.map((cl, idx) => (
              <div key={idx} style={{ display: "grid", gridTemplateColumns: "1.1fr 1fr 1.1fr auto", gap: 6, alignItems: "center" }}>
                <select
                  value={cl.left}
                  onChange={(e) => setRuleClauses(ruleClauses.map((r, i) => i === idx ? { ...r, left: e.target.value } : r))}
                  style={{ width: "100%", minWidth: 0, background: "#141210", border: `1px solid ${C.border}`, color: C.white, borderRadius: 7, padding: "6px", fontSize: 11, fontWeight: 700 }}
                >
                  {["CLOSE", "RSI_14", "SMA_20", "SMA_50", "EMA_20", "VWAP", "CAM_H4", "CAM_H3", "CAM_L3", "CAM_L4"].map((ind) => (
                    <option key={ind} value={ind}>{ind}</option>
                  ))}
                </select>
                <select
                  value={cl.op}
                  onChange={(e) => setRuleClauses(ruleClauses.map((r, i) => i === idx ? { ...r, op: e.target.value } : r))}
                  style={{ width: "100%", minWidth: 0, background: "#141210", border: `1px solid ${C.border}`, color: C.cyan, borderRadius: 7, padding: "6px", fontSize: 11, fontWeight: 800 }}
                >
                  {[">", "<", ">=", "<=", "CROSSES_ABOVE", "CROSSES_BELOW"].map((op) => (
                    <option key={op} value={op}>{op}</option>
                  ))}
                </select>
                <input
                  value={cl.right}
                  onChange={(e) => setRuleClauses(ruleClauses.map((r, i) => i === idx ? { ...r, right: e.target.value.toUpperCase() } : r))}
                  placeholder="Value or Indicator (e.g. 40, VWAP)"
                  style={{ width: "100%", minWidth: 0, background: "#141210", border: `1px solid ${C.border}`, color: C.white, borderRadius: 7, padding: "6px 8px", fontSize: 11, fontWeight: 700 }}
                />
                {ruleClauses.length > 1 && (
                  <button type="button" onClick={() => setRuleClauses(ruleClauses.filter((_, i) => i !== idx))} style={{ background: "transparent", border: "none", color: C.rose, fontWeight: 900, cursor: "pointer" }}>✕</button>
                )}
              </div>
            ))}

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                onClick={() => setRuleClauses([...ruleClauses.slice(0, 9), { left: "CLOSE", op: ">", right: "SMA_20" }])}
                style={{ background: "#141210", border: `1px solid ${C.border}`, color: C.gray1, borderRadius: 8, padding: "7px 10px", fontSize: 10.5, fontWeight: 800, cursor: "pointer" }}
              >
                + Clause
              </button>
              <button
                type="button"
                onClick={runCustomRuleBacktest}
                disabled={loading}
                style={{ flex: 1, background: C.cyan, color: "#000", border: "none", borderRadius: 8, padding: "8px 12px", fontSize: 11, fontWeight: 900, cursor: "pointer" }}
              >
                {loading ? "Backtesting..." : "⚡ Backtest Rule"}
              </button>
              <button
                type="button"
                onClick={saveCustomRule}
                disabled={loading}
                style={{ flex: 1, background: "rgba(16,185,129,0.2)", border: `1px solid ${C.emerald}`, color: C.emerald, borderRadius: 8, padding: "8px 12px", fontSize: 11, fontWeight: 900, cursor: "pointer" }}
              >
                🔗 Save & Generate Webhook
              </button>
            </div>

            {savedWebhookInfo && (
              <div style={{ background: "rgba(249,115,22,0.1)", border: `1px solid ${C.borderCyan}`, borderRadius: 10, padding: 10, fontSize: 10.5, color: C.white }}>
                <div style={{ fontWeight: 900, color: C.cyan }}>TradingView Webhook Ready (Copy Secret Once)</div>
                <div style={{ marginTop: 4, wordBreak: "break-all" }}><b>Endpoint:</b> {savedWebhookInfo.path}</div>
                <div style={{ marginTop: 2, wordBreak: "break-all" }}><b>Header X-Webhook-Secret:</b> {savedWebhookInfo.secret}</div>
              </div>
            )}

            {savedRules.length > 0 && (
              <div style={{ background: "#141210", border: `1px solid ${C.border}`, borderRadius: 10, padding: 10, display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ fontSize: 10, fontWeight: 900, color: C.gray1 }}>SAVED RULES ({savedRules.length})</div>
                {savedRules.map((r: any) => (
                  <div key={r.id} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "6px 8px", borderRadius: 8, background: C.card, border: `1px solid ${C.border}` }}>
                    <div
                      onClick={() => {
                        setRuleName(String(r.name || ""));
                        setSymbol(String(r.symbol || ""));
                        if (r.conditions_json?.logic === "ALL" || r.conditions_json?.logic === "ANY") setRuleLogic(r.conditions_json.logic);
                        if (Array.isArray(r.conditions_json?.clauses) && r.conditions_json.clauses.length > 0) setRuleClauses(r.conditions_json.clauses);
                      }}
                      style={{ flex: 1, cursor: "pointer" }}
                    >
                      <div style={{ fontSize: 11, fontWeight: 800, color: C.white }}>{r.name} • {r.symbol}</div>
                      <div style={{ fontSize: 9.5, color: C.gray2 }}>{r.execution_mode} • {(r.conditions_json?.clauses || []).length} clause(s)</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => toggleSavedRule(r.id, !r.is_active)}
                      style={{
                        padding: "3px 8px", borderRadius: 6, border: "none", cursor: "pointer", fontSize: 9.5, fontWeight: 800,
                        background: r.is_active ? "rgba(16,185,129,0.18)" : "rgba(245,158,11,0.18)",
                        color: r.is_active ? C.emerald : C.amber,
                      }}
                    >
                      {r.is_active ? "Active" : "Paused"}
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteSavedRule(r.id)}
                      style={{ padding: "3px 7px", borderRadius: 6, border: "none", background: "rgba(239,68,68,0.15)", color: C.rose, fontSize: 10, fontWeight: 900, cursor: "pointer" }}
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : mode === "single" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <label style={{ fontSize: 10, color: C.gray2, fontWeight: 800, letterSpacing: "0.05em" }}>
              TICKER SYMBOL OR SECURITY CODE (NSE / BSE)
            </label>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                type="text"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                placeholder="Enter symbol or security code..."
                style={{
                  flex: 1,
                  background: "#141210",
                  border: `1px solid ${C.borderCyan}`,
                  borderRadius: 10,
                  padding: "9px 12px",
                  color: C.white,
                  fontSize: 13,
                  fontWeight: 700,
                  outline: "none",
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") runBacktest(symbol, strategy, period);
                }}
              />
              <button
                onClick={() => runBacktest(symbol, strategy, period)}
                disabled={loading || !symbol.trim()}
                style={{
                  background: loading || !symbol.trim() ? "rgba(249,115,22,0.2)" : "rgba(249,115,22,0.9)",
                  border: "none",
                  borderRadius: 10,
                  padding: "0 18px",
                  color: loading || !symbol.trim() ? C.gray1 : "#000",
                  fontSize: 12,
                  fontWeight: 900,
                  cursor: loading || !symbol.trim() ? "not-allowed" : "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                {loading ? "Replaying..." : "⚡ Run Replay"}
              </button>
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <label style={{ fontSize: 10, color: C.gray2, fontWeight: 800, letterSpacing: "0.05em" }}>
              PORTFOLIO SYMBOLS (COMMA-SEPARATED NSE/BSE BASKET)
            </label>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                type="text"
                value={portfolioSymbols}
                onChange={(e) => setPortfolioSymbols(e.target.value)}
                placeholder="RELIANCE, TCS, HDFCBANK, INFY..."
                style={{
                  flex: 1,
                  background: "#141210",
                  border: `1px solid rgba(250,204,21,0.4)`,
                  borderRadius: 10,
                  padding: "9px 12px",
                  color: C.white,
                  fontSize: 12,
                  fontWeight: 700,
                  outline: "none",
                }}
              />
              <button
                onClick={() => runPortfolioBacktest(portfolioSymbols, strategy, period)}
                disabled={loading || !portfolioSymbols.trim()}
                style={{
                  background: loading || !portfolioSymbols.trim() ? "rgba(250,204,21,0.25)" : "#FACC15",
                  border: "none",
                  borderRadius: 10,
                  padding: "0 16px",
                  color: loading || !portfolioSymbols.trim() ? "#FAF7F2" : "#0E0D0C",
                  fontSize: 12,
                  fontWeight: 900,
                  cursor: loading || !portfolioSymbols.trim() ? "not-allowed" : "pointer",
                  flexShrink: 0,
                }}
              >
                {loading ? "Simulating..." : "🧭 Run Walk-Forward"}
              </button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800, display: "block", marginBottom: 4 }}>
                  MAX CONCURRENT SLOTS ({maxPositions})
                </label>
                <input
                  type="range"
                  min={1}
                  max={8}
                  value={maxPositions}
                  onChange={(e) => setMaxPositions(Number(e.target.value))}
                  style={{ width: "100%", accentColor: "#FACC15" }}
                />
              </div>
              <div>
                <label style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800, display: "block", marginBottom: 4 }}>
                  WALK-FORWARD FOLDS ({walkForwardSplits})
                </label>
                <input
                  type="range"
                  min={2}
                  max={6}
                  value={walkForwardSplits}
                  onChange={(e) => setWalkForwardSplits(Number(e.target.value))}
                  style={{ width: "100%", accentColor: "#FACC15" }}
                />
              </div>
            </div>
          </div>
        )}

        {/* Strategy & Timeframe Selectors */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <div>
            <label style={{ fontSize: 10, color: C.gray2, fontWeight: 800, letterSpacing: "0.05em", display: "block", marginBottom: 4 }}>
              ALGORITHMIC STRATEGY
            </label>
            <select
              value={strategy}
              onChange={(e) => {
                setStrategy(e.target.value);
                if (mode === "portfolio") {
                  runPortfolioBacktest(portfolioSymbols, e.target.value, period);
                } else {
                  runBacktest(symbol, e.target.value, period);
                }
              }}
              style={{
                width: "100%",
                background: "#141210",
                border: `1px solid ${C.border}`,
                borderRadius: 8,
                padding: "8px 10px",
                color: C.white,
                fontSize: 11,
                fontWeight: 700,
                outline: "none",
                cursor: "pointer",
              }}
            >
              <option value="camarilla_breakout">Camarilla H4/L4 Breakout</option>
              <option value="confluence_trend">Multi-TF Confluence Trend</option>
            </select>
          </div>

          <div>
            <label style={{ fontSize: 10, color: C.gray2, fontWeight: 800, letterSpacing: "0.05em", display: "block", marginBottom: 4 }}>
              HISTORICAL TIMEFRAME
            </label>
            <select
              value={period}
              onChange={(e) => {
                setPeriod(e.target.value);
                if (mode === "portfolio") {
                  runPortfolioBacktest(portfolioSymbols, strategy, e.target.value);
                } else {
                  runBacktest(symbol, strategy, e.target.value);
                }
              }}
              style={{
                width: "100%",
                background: "#141210",
                border: `1px solid ${C.border}`,
                borderRadius: 8,
                padding: "8px 10px",
                color: C.white,
                fontSize: 11,
                fontWeight: 700,
                outline: "none",
                cursor: "pointer",
              }}
            >
              <option value="3mo">Last 3 Months</option>
              <option value="6mo">Last 6 Months</option>
              <option value="1y">Last 1 Year (Recommended)</option>
              <option value="2y">Last 2 Years</option>
              <option value="5y">Last 5 Years</option>
            </select>
          </div>
        </div>
      </div>

      {/* Error state */}
      {error && (
        <div
          style={{
            background: "rgba(239,68,68,0.1)",
            border: `1px solid ${C.borderRose}`,
            borderRadius: 12,
            padding: "12px 16px",
            color: C.rose,
            fontSize: 12,
            lineHeight: 1.5,
          }}
        >
          <b>⚠️ Backtest Data Notice:</b> {error}
          <div style={{ fontSize: 10.5, color: C.gray1, marginTop: 4 }}>
            In accordance with our strict Zero-Default policy, we never generate synthetic mock trades. Verify the symbol or try another ticker with active historical liquidity.
          </div>
        </div>
      )}

      {/* Empty State Guidance */}
      {!result && !portfolioResult && !loading && !error && (
        <div
          style={{
            background: C.card,
            border: `1px dashed ${C.border}`,
            borderRadius: 14,
            padding: "36px 20px",
            textAlign: "center",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
          }}
        >
          <span style={{ fontSize: 32 }}>🧪</span>
          <div style={{ fontSize: 14, fontWeight: 900, color: C.white }}>
            Ready to Replay Historical Strategy
          </div>
          <div style={{ fontSize: 11, color: C.gray1, maxWidth: 460, lineHeight: 1.6 }}>
            Enter any active NSE or BSE stock symbol or switch to <b>Portfolio Walk-Forward</b> to run multi-asset backtesting against NIFTY 50 (`^NSEI`) with 1,000-run Monte Carlo drawdown bounds.
          </div>
        </div>
      )}

      {/* Portfolio Walk-Forward Results View */}
      {portfolioResult && portfolioResult.status === "success" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              background: "rgba(250,204,21,0.08)",
              border: "1px solid rgba(250,204,21,0.35)",
              borderRadius: 12,
              padding: "10px 14px",
              flexWrap: "wrap",
              gap: 8,
            }}
          >
            <div>
              <span style={{ fontSize: 12, fontWeight: 900, color: C.white }}>
                {(portfolioResult.symbols_tested || []).join(", ")}
              </span>
              <span style={{ fontSize: 10, color: C.gray1, marginLeft: 8 }}>
                {portfolioResult.period} • {portfolioResult.walk_forward_folds?.length || 0}-Fold Walk-Forward
              </span>
            </div>
            <div style={{ fontSize: 11, fontWeight: 900, color: portfolioResult.total_pnl >= 0 ? C.emerald : C.rose }}>
              {portfolioResult.total_pnl >= 0 ? "+" : ""}₹{portfolioResult.total_pnl.toLocaleString("en-IN")} ({portfolioResult.portfolio_return_pct}%)
            </div>
          </div>

          {/* Primary Portfolio KPIs */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 10 }}>
            <div style={{ background: C.card, border: `1px solid ${C.border}`, borderRadius: 12, padding: 12 }}>
              <span style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>PORTFOLIO vs NIFTY</span>
              <div style={{ fontSize: 17, fontWeight: 900, color: (portfolioResult.alpha_vs_nifty_pct ?? portfolioResult.portfolio_return_pct) >= 0 ? C.emerald : C.rose }}>
                {portfolioResult.alpha_vs_nifty_pct !== null
                  ? `${portfolioResult.alpha_vs_nifty_pct >= 0 ? "+" : ""}${portfolioResult.alpha_vs_nifty_pct}% Alpha`
                  : `${portfolioResult.portfolio_return_pct}% Return`}
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>
                NIFTY: {portfolioResult.nifty_benchmark_return_pct !== null ? `${portfolioResult.nifty_benchmark_return_pct}%` : "N/A"}
              </span>
            </div>

            <div style={{ background: C.card, border: `1px solid ${C.border}`, borderRadius: 12, padding: 12 }}>
              <span style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>SHARPE / WIN RATE</span>
              <div style={{ fontSize: 17, fontWeight: 900, color: C.cyan }}>
                {portfolioResult.avg_sharpe_ratio} • {portfolioResult.avg_win_rate_pct}%
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>
                {portfolioResult.total_trades} total trades
              </span>
            </div>

            <div style={{ background: C.card, border: `1px solid ${C.border}`, borderRadius: 12, padding: 12 }}>
              <span style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>MONTE CARLO P50 / P95 DD</span>
              <div style={{ fontSize: 17, fontWeight: 900, color: C.amber }}>
                -{portfolioResult.monte_carlo_dd_p50_pct}% / -{portfolioResult.monte_carlo_dd_p95_pct}%
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>
                1,000 bootstrap paths
              </span>
            </div>
          </div>

          {/* Equity Curve */}
          {portfolioResult.equity_curve && portfolioResult.equity_curve.length >= 2 && (
            <div style={{ background: C.card, border: `1px solid ${C.border}`, borderRadius: 14, padding: 14 }}>
              <div style={{ fontSize: 11, fontWeight: 800, color: C.gray1, marginBottom: 8 }}>
                PORTFOLIO EQUITY CURVE (₹{portfolioResult.initial_capital.toLocaleString("en-IN")} → ₹{portfolioResult.final_capital.toLocaleString("en-IN")})
              </div>
              {renderEquityChart(
                portfolioResult.equity_curve,
                portfolioResult.total_pnl,
                portfolioResult.initial_capital,
                portfolioResult.final_capital
              )}
            </div>
          )}

          {/* Walk-Forward Fold Breakdown */}
          {portfolioResult.walk_forward_folds.length > 0 && (
            <div style={{ background: C.card, border: `1px solid ${C.border}`, borderRadius: 14, padding: 14 }}>
              <div style={{ fontSize: 11, fontWeight: 800, color: C.gray1, marginBottom: 8 }}>
                OUT-OF-SAMPLE WALK-FORWARD FOLDS
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 8 }}>
                {portfolioResult.walk_forward_folds.map((fold) => (
                  <div key={fold.fold} style={{ background: "#141210", border: `1px solid ${C.border}`, borderRadius: 10, padding: "8px 10px" }}>
                    <div style={{ fontSize: 10, fontWeight: 800, color: C.gray2 }}>{fold.label}</div>
                    <div style={{ fontSize: 14, fontWeight: 900, color: fold.net_pnl >= 0 ? C.emerald : C.rose }}>
                      {fold.net_pnl >= 0 ? "+" : ""}₹{fold.net_pnl.toLocaleString("en-IN")}
                    </div>
                    <div style={{ fontSize: 9, color: C.gray1 }}>
                      {fold.trades} trades • WR {fold.win_rate_pct}% • Sharpe {fold.sharpe_ratio}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div style={{ fontSize: 10, color: C.gray2, lineHeight: 1.5, padding: "8px 10px", background: "rgba(255,255,255,0.02)", borderRadius: 10 }}>
            ⚠️ {portfolioResult.disclaimer}
          </div>
        </div>
      )}

      {/* Results View */}
      {result && result.status === "success" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {/* Resolved Ticker Header */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              background: "rgba(249,115,22,0.06)",
              border: `1px solid ${C.borderCyan}`,
              borderRadius: 12,
              padding: "10px 14px",
            }}
          >
            <div>
              <span style={{ fontSize: 12, fontWeight: 900, color: C.white }}>
                {result.resolved_ticker}
              </span>
              <span style={{ fontSize: 10, color: C.gray1, marginLeft: 8 }}>
                Replay: {result.period} ({result.interval}) • Strategy: {result.strategy === "camarilla_breakout" ? "Camarilla H4/L4 Breakout" : "Confluence Trend"}
              </span>
            </div>
            <div
              style={{
                fontSize: 11,
                fontWeight: 900,
                color: (result.total_pnl ?? 0) >= 0 ? C.emerald : C.rose,
              }}
            >
              {(result.total_pnl ?? 0) >= 0 ? "+" : ""}₹{result.total_pnl?.toLocaleString("en-IN")} ({result.total_return_pct}%)
            </div>
          </div>

          {/* Primary Metric KPI Cards */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
              gap: 10,
            }}
          >
            {/* Win Rate */}
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 12,
                padding: "12px",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>WIN RATE</span>
              <div style={{ fontSize: 18, fontWeight: 900, color: result.win_rate_pct >= 50 ? C.emerald : C.amber }}>
                {result.win_rate_pct}%
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>
                {result.winning_trades} Wins / {result.losing_trades} Losses
              </span>
            </div>

            {/* Profit Factor */}
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 12,
                padding: "12px",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>PROFIT FACTOR</span>
              <div style={{ fontSize: 18, fontWeight: 900, color: result.profit_factor >= 1.5 ? C.emerald : C.cyan }}>
                {result.profit_factor}x
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>Institutional &gt; 1.50</span>
            </div>

            {/* Max Drawdown */}
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 12,
                padding: "12px",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>MAX DRAWDOWN</span>
              <div style={{ fontSize: 18, fontWeight: 900, color: result.max_drawdown_pct <= 10 ? C.emerald : C.rose }}>
                {result.max_drawdown_pct}%
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>Strict Risk Guard</span>
            </div>

            {/* Target 1 Hit Rate */}
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 12,
                padding: "12px",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>TARGET 1 REACHED</span>
              <div style={{ fontSize: 18, fontWeight: 900, color: C.emerald }}>
                {result.target_1_hit_rate_pct}%
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>Tactical Exits</span>
            </div>

            {/* Sharpe Ratio */}
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 12,
                padding: "12px",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>SHARPE RATIO</span>
              <div style={{ fontSize: 18, fontWeight: 900, color: C.violet }}>
                {result.sharpe_ratio}
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>Risk-adjusted alpha</span>
            </div>

            {/* Total Trades */}
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 12,
                padding: "12px",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 10, color: C.gray2, fontWeight: 800 }}>SAMPLE TRADES</span>
              <div style={{ fontSize: 18, fontWeight: 900, color: C.white }}>
                {result.total_trades}
              </div>
              <span style={{ fontSize: 9.5, color: C.gray1 }}>Avg Hold: {result.average_holding_period_bars} bars</span>
            </div>
          </div>

          {/* Visual Equity Curve Chart */}
          <div
            style={{
              background: C.card,
              border: `1px solid ${C.border}`,
              borderRadius: 14,
              padding: 16,
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <span style={{ fontSize: 12, fontWeight: 800, color: C.white }}>
                📈 Simulated Demat Equity Curve
              </span>
              <span style={{ fontSize: 10, color: C.cyan, fontWeight: 700 }}>
                1% Position Risk Budget (₹2,000 max/trade)
              </span>
            </div>
            {renderEquityChart()}
          </div>

          {/* Recent Trades Table */}
          {result.recent_trades && result.recent_trades.length > 0 && (
            <div
              style={{
                background: C.card,
                border: `1px solid ${C.border}`,
                borderRadius: 14,
                padding: 16,
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 800, color: C.white }}>
                📋 Execution Log (Last {result.recent_trades.length} Backtested Trades)
              </div>
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
                  <thead>
                    <tr style={{ borderBottom: `1px solid ${C.border}`, color: C.gray2, textAlign: "left" }}>
                      <th style={{ padding: "6px 8px" }}>Entry</th>
                      <th style={{ padding: "6px 8px" }}>Exit</th>
                      <th style={{ padding: "6px 8px" }}>Side</th>
                      <th style={{ padding: "6px 8px" }}>Entry Price</th>
                      <th style={{ padding: "6px 8px" }}>Exit Price</th>
                      <th style={{ padding: "6px 8px" }}>Qty</th>
                      <th style={{ padding: "6px 8px" }}>PnL (₹)</th>
                      <th style={{ padding: "6px 8px" }}>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.recent_trades.map((t, idx) => {
                      const isWin = t.pnl >= 0;
                      return (
                        <tr
                          key={idx}
                          style={{
                            borderBottom: "1px solid rgba(255,255,255,0.04)",
                            color: C.white,
                          }}
                        >
                          <td style={{ padding: "8px", fontSize: 10.5, color: C.gray1 }}>{t.entry_date}</td>
                          <td style={{ padding: "8px", fontSize: 10.5, color: C.gray1 }}>{t.exit_date}</td>
                          <td style={{ padding: "8px" }}>
                            <span
                              style={{
                                background: t.type === "BUY" ? "rgba(16,185,129,0.15)" : "rgba(239,68,68,0.15)",
                                color: t.type === "BUY" ? C.emerald : C.rose,
                                padding: "2px 6px",
                                borderRadius: 4,
                                fontSize: 9.5,
                                fontWeight: 800,
                              }}
                            >
                              {t.type}
                            </span>
                          </td>
                          <td style={{ padding: "8px" }}>₹{t.entry_price?.toFixed(2)}</td>
                          <td style={{ padding: "8px" }}>₹{t.exit_price?.toFixed(2)}</td>
                          <td style={{ padding: "8px" }}>{t.quantity}</td>
                          <td
                            style={{
                              padding: "8px",
                              fontWeight: 800,
                              color: isWin ? C.emerald : C.rose,
                            }}
                          >
                            {isWin ? "+" : ""}₹{t.pnl?.toFixed(2)} ({t.return_pct}%)
                          </td>
                          <td style={{ padding: "8px", fontSize: 10, color: C.gray1 }}>
                            {t.exit_reason?.replace(/_/g, " ")}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* SEBI / Algorithmic Disclaimer */}
          <div
            style={{
              padding: "10px 14px",
              background: "rgba(255,255,255,0.02)",
              border: `1px solid ${C.border}`,
              borderRadius: 10,
              fontSize: 10,
              color: C.gray2,
              lineHeight: 1.5,
            }}
          >
            🛡️ <b>Quantitative Audit Notice:</b> {result.disclaimer} Simulations incorporate slippage buffer and strict mathematical 1% account risk sizing.
          </div>
        </div>
      )}
    </div>
  );
}
