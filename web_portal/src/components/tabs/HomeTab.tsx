"use client";
import React, { useEffect, useMemo, useState } from "react";
import { BACKEND_URL, C, HoldingItem } from "../ui/DesignTokens";
import {
  GlassOrbButton,
  SafetyRingGauge,
  VisibilityOutlinedIcon,
  VisibilityOffOutlinedIcon,
} from "../ui/UiAtoms";

interface CandleBar {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  vwap?: number | null;
}

interface HomeTabProps {
  user: { id?: string; name: string; email: string } | null;
  fiiDiiFlows: any | null;
  isPortfolioVisible: boolean;
  setIsPortfolioVisible: React.Dispatch<React.SetStateAction<boolean>>;
  totalValue: number;
  totalInvested: number;
  totalPnl: number;
  totalPnlPct: number;
  hasCredentials: boolean;
  holdings: HoldingItem[];
  watchlist?: any[];
  alerts?: any[];
  paperPortfolio?: any | null;
  portfolioHeat?: any | null;
  activeStock?: HoldingItem | null;
  isPaperMode?: boolean;
  onSelectInspector?: (stock: HoldingItem) => void;
  onQuickTrade?: (stock: HoldingItem, side: "BUY" | "SELL", mode?: "LIMIT" | "SL-L", paper?: boolean) => void;
  onOpenChart?: (symbol: string) => void;
  onViewAllSignals?: () => void;
  openKeyModal: () => void;
  setSelectedStock: (stock: HoldingItem) => void;
}

export default function HomeTab({
  user,
  fiiDiiFlows,
  isPortfolioVisible,
  setIsPortfolioVisible,
  totalValue,
  totalInvested,
  totalPnl,
  totalPnlPct,
  hasCredentials,
  holdings,
  watchlist = [],
  alerts = [],
  paperPortfolio,
  portfolioHeat,
  activeStock,
  isPaperMode = false,
  onSelectInspector,
  onQuickTrade,
  onOpenChart,
  onViewAllSignals,
  openKeyModal,
  setSelectedStock,
}: HomeTabProps) {
  // Paper vs Live portfolio projection (100% backend-driven)
  const paperHoldings: HoldingItem[] = useMemo(() => {
    const raw = (paperPortfolio?.holdings as any[]) || [];
    return raw.map((p: any) => ({
      symbol: p.symbol,
      clean_symbol: (p.symbol || "").replace(/\.(NS|BO)$/i, ""),
      name: p.symbol,
      qty: Number(p.quantity || 0),
      avg: Number(p.avg_price || 0),
      price: Number(p.current_price ?? p.avg_price ?? 0),
      pnl: Number(p.pnl || 0),
      pnlPct: Number(p.pnl_percent || 0),
      changePct: Number(p.pnl_percent || 0),
      dayHigh: null,
      dayLow: null,
      high52: null,
      sector: p.exchange || "NSE",
      signal: "PAPER_POS",
      signalType: Number(p.pnl || 0) >= 0 ? "strong_buy" : "neutral",
      target: "--",
      sl: "--",
      confluence_score: null,
    }));
  }, [paperPortfolio]);

  const effectiveHoldings = isPaperMode ? paperHoldings : holdings;
  const effectiveValue = isPaperMode
    ? Number(paperPortfolio?.total_portfolio_value ?? paperPortfolio?.paper_cash_balance ?? 200000)
    : totalValue;
  const effectiveInvested = isPaperMode
    ? Number(paperPortfolio?.paper_cash_balance ?? 200000)
    : totalInvested;
  const effectivePnl = isPaperMode ? Number(paperPortfolio?.total_pnl ?? 0) : totalPnl;
  const effectivePnlPct = isPaperMode ? Number(paperPortfolio?.total_pnl_percent ?? 0) : totalPnlPct;

  // Compute Portfolio Safety cleanly from live backend portfolioHeat or open positions
  const heatPctRaw = portfolioHeat?.heat_pct ?? paperPortfolio?.portfolio_heat?.heat_pct;
  const safeCount = effectiveHoldings.filter(
    (h) => !String(h.signal || "").toUpperCase().includes("EXIT") && !String(h.signal || "").toUpperCase().includes("TRIM")
  ).length;
  const safetyPct =
    heatPctRaw != null
      ? Math.max(0, Math.min(100, Math.round(100 - Number(heatPctRaw))))
      : effectiveHoldings.length > 0
        ? Math.round((safeCount / effectiveHoldings.length) * 100)
        : 100;

  // Build candidate live feed rows from real holdings, watchlist, or alerts
  const liveRows: HoldingItem[] = useMemo(() => {
    if (effectiveHoldings.length > 0) return effectiveHoldings.slice(0, 4);
    if (watchlist.length > 0) {
      return watchlist.slice(0, 4).map((w: any) => ({
        symbol: w.symbol,
        clean_symbol: (w.symbol || "").replace(/\.(NS|BO)$/i, ""),
        name: w.name || w.symbol,
        qty: 0,
        avg: Number(w.price || 0),
        price: Number(w.price || 0),
        pnl: 0,
        pnlPct: Number(w.change || 0),
        changePct: Number(w.change || 0),
        dayHigh: w.dayHigh ?? null,
        dayLow: w.dayLow ?? null,
        high52: null,
        sector: "NSE",
        signal: w.signal || "HOLD",
        signalType: w.signalType || "neutral",
        target: w.target || "--",
        sl: w.sl || "--",
        confluence_score: w.confluence_score ?? null,
      }));
    }
    return alerts.slice(0, 4).map((a: any) => ({
      symbol: a.symbol,
      clean_symbol: (a.symbol || "").replace(/\.(NS|BO)$/i, ""),
      name: a.company_name || a.symbol,
      qty: 0,
      avg: Number(a.price || 0),
      price: Number(a.price || 0),
      pnl: 0,
      pnlPct: 0,
      changePct: 0,
      dayHigh: null,
      dayLow: null,
      high52: null,
      sector: "NSE",
      signal: a.catalyst || a.signal || "ALERT",
      signalType: "strong_buy",
      target: "--",
      sl: "--",
      confluence_score: typeof a.impact === "number" ? a.impact : a.confluence_score ?? null,
    }));
  }, [effectiveHoldings, watchlist, alerts]);

  const featured: HoldingItem | null = activeStock || liveRows[0] || null;
  const featuredClean = featured
    ? (featured.clean_symbol || featured.symbol).replace(/\.(NS|BO)$/i, "").trim().toUpperCase()
    : "RELIANCE";
  const featuredApiSym = featured?.symbol?.trim().toUpperCase() || featuredClean;

  // Live backend intraday candles + analysis for the featured card
  const [candles, setCandles] = useState<CandleBar[]>([]);
  const [camarilla, setCamarilla] = useState<any>(null);
  const [analysisData, setAnalysisData] = useState<any>(null);
  const [chartLoading, setChartLoading] = useState<boolean>(false);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    const loadFeaturedTelemetry = async () => {
      setChartLoading(true);
      try {
        const candleRes = await fetch(
          `/api/stocks/candles?symbol=${encodeURIComponent(featuredApiSym)}&interval=5m&period=1d`,
          { signal: controller.signal }
        );
        if (candleRes.ok && mounted) {
          const cJson = await candleRes.json();
          setCandles(Array.isArray(cJson?.candles) ? cJson.candles : []);
          setCamarilla(cJson?.camarilla || null);
        } else if (mounted) {
          setCandles([]);
        }
      } catch (_) {
        if (mounted) setCandles([]);
      } finally {
        if (mounted) setChartLoading(false);
      }

      try {
        const base = BACKEND_URL ? BACKEND_URL.replace(/\/+$/, "") : "";
        const anaRes = await fetch(`${base}/api/stocks/${encodeURIComponent(featuredClean)}/analysis`, {
          signal: controller.signal,
        });
        if (anaRes.ok && mounted) {
          const aJson = await anaRes.json();
          setAnalysisData(aJson);
        } else if (mounted) {
          setAnalysisData(null);
        }
      } catch (_) {
        if (mounted) setAnalysisData(null);
      }
    };

    loadFeaturedTelemetry();
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [featuredApiSym, featuredClean]);

  const tech = analysisData?.technicals || {};
  const flow = analysisData?.flow_data || {};
  const ana = analysisData?.analysis || {};

  const confluenceRaw =
    ana.confluence_score ?? analysisData?.confluence_score ?? featured?.confluence_score ?? null;
  const techPct = confluenceRaw != null ? Math.max(0, Math.min(100, Math.round(Number(confluenceRaw)))) : null;
  const vsaText: string = String(
    tech.vsa_signal || flow.oi_buildup || (fiiDiiFlows?.combined_net != null ? (fiiDiiFlows.combined_net >= 0 ? "Net Inflow" : "Net Outflow") : "--")
  );
  const mtfText: string = String(tech.mtf_confluence || ana.action_bias || featured?.signal || "--");

  const lastCandle = candles.length > 0 ? candles[candles.length - 1] : null;
  const displayPrice =
    lastCandle?.close ?? (featured && featured.price > 0 ? Number(featured.price) : null);

  // Build normalized SVG geometry solely from real backend candles
  const chartGeom = useMemo(() => {
    if (candles.length < 2) return null;
    const slice = candles.slice(-48);
    const values: number[] = [];
    slice.forEach((b) => {
      values.push(b.close);
      if (b.vwap != null && b.vwap > 0) values.push(b.vwap);
    });
    const targetRef = camarilla?.h4 ?? camarilla?.h3;
    const stopRef = camarilla?.l3 ?? camarilla?.l4;
    if (typeof targetRef === "number" && targetRef > 0) values.push(targetRef);
    if (typeof stopRef === "number" && stopRef > 0) values.push(stopRef);

    const minV = Math.min(...values);
    const maxV = Math.max(...values);
    const span = Math.max(maxV - minV, 0.01);

    const toX = (i: number) => 20 + (i / (slice.length - 1)) * 420;
    const toY = (v: number) => 122 - ((v - minV) / span) * 94;

    const pricePts = slice.map((b, i) => ({ x: toX(i), y: toY(b.close), val: b.close }));
    const pricePath = pricePts.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");

    const vwapPts = slice
      .map((b, i) => (b.vwap != null && b.vwap > 0 ? { x: toX(i), y: toY(b.vwap) } : null))
      .filter(Boolean) as { x: number; y: number }[];
    const vwapPath =
      vwapPts.length >= 2
        ? vwapPts.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ")
        : null;

    const lastPt = pricePts[pricePts.length - 1];
    const tickIdxs = [0, Math.floor((slice.length - 1) * 0.25), Math.floor((slice.length - 1) * 0.5), Math.floor((slice.length - 1) * 0.75), slice.length - 1];
    const timeLabels = tickIdxs.map((idx) => {
      const ts = slice[idx]?.time;
      if (!ts) return "--:--";
      return new Date(ts * 1000).toLocaleTimeString("en-IN", {
        timeZone: "Asia/Kolkata",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      });
    });

    return {
      pricePath,
      vwapPath,
      lastPt,
      targetY: typeof targetRef === "number" ? toY(targetRef) : 28,
      stopY: typeof stopRef === "number" ? toY(stopRef) : 120,
      targetLabel: typeof targetRef === "number" ? `₹${targetRef}` : featured?.target && featured.target !== "--" ? featured.target : "",
      stopLabel: typeof stopRef === "number" ? `₹${stopRef}` : featured?.sl && featured.sl !== "--" ? featured.sl : "",
      timeLabels,
    };
  }, [candles, camarilla, featured]);

  const initials = (user?.name || "Investor")
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="anim-fadeup desk-bento-grid">
      {/* LEFT / CENTER STAGE */}
      <div style={{ display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
        {/* Desk Title */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
          <h1 style={{ fontSize: 22, fontWeight: 800, color: C.white, letterSpacing: "-0.4px" }}>
            StokVigil Desk
          </h1>
          <button
            onClick={() => setIsPortfolioVisible((v) => !v)}
            className="glass-card"
            style={{
              borderRadius: 999,
              padding: "5px 12px",
              color: C.gray1,
              fontSize: 11,
              fontWeight: 700,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 5,
            }}
          >
            {isPortfolioVisible ? <VisibilityOutlinedIcon size={13} color={C.gray1} /> : <VisibilityOffOutlinedIcon size={13} color={C.gray1} />}
            <span>{isPortfolioVisible ? "Hide Values" : "Show Values"}</span>
          </button>
        </div>

        {/* Responsive 3-Stat Smoked Glass Summary Bar */}
        <div
          className="glass-card desk-stat-strip"
          style={{
            borderRadius: 20,
            padding: "13px 16px",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
            <div className="glass-card" style={{ width: 34, height: 34, borderRadius: 999, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 900, color: C.white, flexShrink: 0 }}>
              ₹
            </div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 10, color: C.gray2, fontWeight: 700 }}>
                {isPaperMode ? "Practice Equity" : "Demat Value"}
              </div>
              <div className="tabular-nums" style={{ fontSize: 13.5, fontWeight: 900, color: C.white, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {isPortfolioVisible
                  ? `₹${effectiveValue.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
                  : "₹ ••••••"}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
            <div className="glass-card" style={{ width: 34, height: 34, borderRadius: 999, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 900, color: effectivePnl >= 0 ? C.emerald : C.rose, flexShrink: 0 }}>
              {effectivePnl >= 0 ? "↗" : "↘"}
            </div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 10, color: C.gray2, fontWeight: 700 }}>
                {isPaperMode ? "Practice P&L" : "Total P&L"}
              </div>
              <div className="tabular-nums" style={{ fontSize: 13.5, fontWeight: 900, color: effectiveValue > 0 ? (effectivePnl >= 0 ? C.emerald : C.rose) : C.white, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {isPortfolioVisible
                  ? effectiveValue > 0 || isPaperMode
                    ? `${effectivePnl >= 0 ? "+" : "-"}₹${Math.abs(effectivePnl).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
                    : "--"
                  : "••••••"}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
            <div className="glass-card" style={{ width: 34, height: 34, borderRadius: 999, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 900, color: C.gold, flexShrink: 0 }}>
              ⇄
            </div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 10, color: C.gray2, fontWeight: 700 }}>Institutional Flow</div>
              <div className="tabular-nums" style={{ fontSize: 13.5, fontWeight: 900, color: fiiDiiFlows?.combined_net != null ? (fiiDiiFlows.combined_net >= 0 ? C.emerald : C.rose) : C.white, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {fiiDiiFlows?.combined_net != null
                  ? `${fiiDiiFlows.combined_net >= 0 ? "+" : ""}₹${Number(fiiDiiFlows.combined_net).toLocaleString("en-IN")} Cr`
                  : "--"}
              </div>
            </div>
          </div>
        </div>

        {/* Signals Header + Chart Deep Link */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8, paddingTop: 2 }}>
          <span style={{ fontSize: 15, fontWeight: 800, color: C.white }}>Signals</span>
          <button
            onClick={() => onOpenChart?.(featuredClean)}
            className="glass-card"
            style={{ borderRadius: 999, padding: "5px 12px", fontSize: 11, fontWeight: 700, color: C.gray1, cursor: "pointer" }}
          >
            {featuredClean} · Full Candles ↗
          </button>
        </div>

        {/* Featured Live Backend Camarilla & VWAP Glass Chart */}
        <div
          className="glass-card"
          onClick={() => onOpenChart?.(featuredClean)}
          style={{ borderRadius: 24, padding: 18, cursor: "pointer", display: "flex", flexDirection: "column", gap: 10 }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
            <div>
              <div style={{ fontSize: 13, fontWeight: 800, color: C.white }}>
                {featuredClean} <span style={{ color: C.gray2, fontWeight: 600 }}>· Key Price Levels &amp; Fair Value</span>
              </div>
              <div style={{ fontSize: 10.5, color: C.gray2, fontWeight: 500, marginTop: 1 }}>
                Key intraday breakout targets &amp; institutional fair-value line
              </div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 11, fontWeight: 700 }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: C.gray1 }}>
                <span style={{ width: 6, height: 6, borderRadius: "50%", background: C.cyan }} /> VWAP
              </span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: C.white }}>
                <span style={{ width: 6, height: 6, borderRadius: "50%", background: C.white }} /> Price
              </span>
            </div>
          </div>

          {chartGeom ? (
            <>
              <svg viewBox="0 0 460 148" style={{ width: "100%", height: 150, overflow: "visible" }}>
                <defs>
                  <filter id="svNodeGlow" x="-40%" y="-40%" width="180%" height="180%">
                    <feGaussianBlur stdDeviation="4" result="blur" />
                    <feMerge>
                      <feMergeNode in="blur" />
                      <feMergeNode in="SourceGraphic" />
                    </feMerge>
                  </filter>
                </defs>
                <line x1="16" y1={chartGeom.targetY} x2="444" y2={chartGeom.targetY} stroke="rgba(255,244,228,0.16)" strokeDasharray="4 4" />
                <text x="18" y={Math.max(12, chartGeom.targetY - 6)} fill="#9A9186" fontSize="10" fontWeight="700">
                  Target {chartGeom.targetLabel}
                </text>
                <line x1="16" y1={chartGeom.stopY} x2="444" y2={chartGeom.stopY} stroke="rgba(255,244,228,0.16)" strokeDasharray="4 4" />
                <text x="18" y={Math.min(144, chartGeom.stopY + 13)} fill="#9A9186" fontSize="10" fontWeight="700">
                  Stop {chartGeom.stopLabel}
                </text>

                {chartGeom.vwapPath && (
                  <path
                    d={chartGeom.vwapPath}
                    fill="none"
                    stroke="#FB923C"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                )}
                <path
                  d={chartGeom.pricePath}
                  fill="none"
                  stroke="#FAF7F2"
                  strokeWidth="2.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <circle cx={chartGeom.lastPt.x} cy={chartGeom.lastPt.y} r="4.8" fill="#FAF7F2" filter="url(#svNodeGlow)" />
                <rect
                  x={Math.min(358, Math.max(18, chartGeom.lastPt.x - 42))}
                  y={Math.max(6, chartGeom.lastPt.y - 32)}
                  width="84"
                  height="22"
                  rx="11"
                  fill="rgba(16,14,12,0.88)"
                  stroke="rgba(255,244,228,0.34)"
                />
                <text
                  x={Math.min(400, Math.max(60, chartGeom.lastPt.x))}
                  y={Math.max(20.5, chartGeom.lastPt.y - 17.5)}
                  textAnchor="middle"
                  fill="#FAF7F2"
                  fontSize="10.5"
                  fontWeight="800"
                >
                  {displayPrice != null ? `₹${displayPrice.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "--"}
                </text>
              </svg>

              <div className="tabular-nums" style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5, color: C.gray2, padding: "0 4px" }}>
                {chartGeom.timeLabels.map((lbl, idx) => (
                  <span key={`${lbl}-${idx}`}>{lbl}</span>
                ))}
              </div>
            </>
          ) : chartLoading ? (
            <div style={{ minHeight: 150, display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 10, padding: "8px 4px" }}>
              <div className="glass-shimmer" style={{ height: 18, width: "36%", borderRadius: 999 }} />
              <div className="glass-shimmer" style={{ height: 94, width: "100%", borderRadius: 16 }} />
              <div className="glass-shimmer" style={{ height: 12, width: "62%", borderRadius: 999 }} />
            </div>
          ) : (
            <div style={{ minHeight: 150, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 6, textAlign: "center", padding: "16px 8px" }}>
              <div className="tabular-nums" style={{ fontSize: 22, fontWeight: 900, color: C.white }}>
                {displayPrice != null ? `₹${displayPrice.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "--"}
              </div>
              <div style={{ fontSize: 11.5, color: C.gray1, fontWeight: 600 }}>
                Live intraday candles for {featuredClean} will appear here. Tap to open full chart.
              </div>
            </div>
          )}
        </div>

        {/* Bottom Twin Glass Bento Cards: Confluence + Portfolio Safety */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 14 }}>
          {/* Confluence Card */}
          <div className="glass-card" style={{ borderRadius: 22, padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <div>
                <span style={{ fontSize: 13.5, fontWeight: 800, color: C.white }} title="Multi-factor AI conviction score combining trend, volume, and institutional flow (0–100)">
                  AI Confluence
                </span>
                <div style={{ fontSize: 10, color: C.gray2, fontWeight: 600 }}>Trend + Volume Conviction</div>
              </div>
              <span className="glass-card" style={{ borderRadius: 999, padding: "2px 8px", fontSize: 9.5, fontWeight: 800, color: C.gray1 }}>
                {featuredClean}
              </span>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div className="glass-card" style={{ borderRadius: 16, padding: "12px 10px", textAlign: "center", minWidth: 0 }}>
                <div className="tabular-nums" style={{ fontSize: 18, fontWeight: 900, color: C.white }}>
                  {techPct != null ? `${techPct}%` : "--"}
                </div>
                <div style={{ height: 4, borderRadius: 99, background: "rgba(255,255,255,0.12)", margin: "8px auto 6px", overflow: "hidden" }}>
                  <div style={{ width: `${techPct ?? 0}%`, height: "100%", borderRadius: 99, background: C.cyan }} />
                </div>
                <div style={{ fontSize: 10, color: C.gray1, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {mtfText !== "--" ? mtfText : "Multi-Timeframe"}
                </div>
              </div>
              <div className="glass-card" style={{ borderRadius: 16, padding: "12px 10px", textAlign: "center", minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 900, color: C.gold, minHeight: 25, display: "flex", alignItems: "center", justifyContent: "center", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {vsaText}
                </div>
                <div style={{ height: 4, borderRadius: 99, background: "rgba(255,255,255,0.12)", margin: "8px auto 6px", overflow: "hidden" }}>
                  <div style={{ width: vsaText !== "--" ? "76%" : "0%", height: "100%", borderRadius: 99, background: C.cyan }} />
                </div>
                <div style={{ fontSize: 10, color: C.gray1, fontWeight: 600 }} title="Volume Spread Analysis & FII/DII Institutional Flow">
                  Smart-Money Flow
                </div>
              </div>
            </div>
          </div>

          {/* Portfolio Safety Card */}
          <div className="glass-card" style={{ borderRadius: 22, padding: 16, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 13.5, fontWeight: 800, color: C.white }}>Portfolio Safety</div>
              <div style={{ fontSize: 10.5, color: safetyPct >= 70 ? C.emerald : safetyPct >= 45 ? C.gold : C.rose, fontWeight: 700 }}>
                {safetyPct >= 70 ? "Capital Guard · Protected" : safetyPct >= 45 ? "Capital Guard · Moderate" : "Capital Guard · Elevated Risk"}
              </div>
              <div className="tabular-nums" style={{ fontSize: 14, fontWeight: 900, color: C.white, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {isPortfolioVisible
                  ? `₹${Math.max(0, effectiveInvested || effectiveValue).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
                  : "₹ ••••••"}
              </div>
              <div style={{ height: 4, borderRadius: 99, background: "rgba(255,255,255,0.12)", overflow: "hidden", marginTop: 2 }}>
                <div style={{ width: `${safetyPct}%`, height: "100%", borderRadius: 99, background: safetyPct >= 70 ? C.emerald : safetyPct >= 45 ? C.cyan : C.rose }} />
              </div>
            </div>
            <SafetyRingGauge pct={safetyPct} size={68} />
          </div>
        </div>
      </div>

      {/* RIGHT COLUMN: PROFILE + 4 ORBS + LUMINOUS VAULT + LIVE SIGNALS */}
      <div className="glass-card" style={{ borderRadius: 26, padding: 18, display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 16 }}>
        {/* Header Icons + Profile */}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
          <div style={{ width: "100%", display: "flex", justifyContent: "space-between", alignItems: "center", color: C.gray1 }}>
            <button onClick={onViewAllSignals} aria-label="View Alerts" style={{ background: "none", border: "none", color: C.gray1, cursor: "pointer", fontSize: 15 }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                <path d="M13.73 21a2 2 0 0 1-3.46 0" />
              </svg>
            </button>
            <button onClick={openKeyModal} aria-label="Connect Demat Broker" style={{ background: "none", border: "none", color: C.gray1, cursor: "pointer", fontSize: 16 }}>•••</button>
          </div>
          <div style={{
            width: 52, height: 52, borderRadius: "50%",
            background: C.heroGradient,
            border: "2px solid rgba(255,250,240,0.65)",
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: 16, fontWeight: 900, color: C.inkDark,
            boxShadow: `0 8px 24px ${C.amberGlow}`,
          }}>
            {initials || "SV"}
          </div>
          <span style={{ background: "rgba(14,13,12,0.55)", border: `1px solid ${C.border}`, borderRadius: 999, padding: "2px 10px", fontSize: 10, fontWeight: 800, color: C.gold }}>
            Pro Desk
          </span>
          <div style={{ fontSize: 14, fontWeight: 800, color: C.white, textAlign: "center" }}>
            {user?.name || "Investor"} <span style={{ color: C.gray2, fontWeight: 600 }}>· {hasCredentials ? "Live" : "Sandbox"}</span>
          </div>
        </div>

        {/* 4 Circular Glass Action Orbs */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 6 }}>
          <GlassOrbButton
            label="Buy"
            accentColor={C.white}
            icon={<span style={{ fontSize: 15, fontWeight: 700 }}>+</span>}
            onClick={() => featured ? onQuickTrade?.(featured, "BUY", "LIMIT", isPaperMode) : onViewAllSignals?.()}
          />
          <GlassOrbButton
            label="Sell"
            accentColor={C.white}
            icon={<span style={{ fontSize: 15, fontWeight: 700 }}>−</span>}
            onClick={() => featured ? onQuickTrade?.(featured, "SELL", "LIMIT", isPaperMode) : onViewAllSignals?.()}
          />
          <GlassOrbButton
            label="Stop-Loss"
            accentColor={C.white}
            icon={<span style={{ fontSize: 10, fontWeight: 900 }}>SL</span>}
            onClick={() => featured ? onQuickTrade?.(featured, "BUY", "SL-L", isPaperMode) : onViewAllSignals?.()}
          />
          <GlassOrbButton
            label="Practice"
            active={isPaperMode}
            icon={<span style={{ fontSize: 10, fontWeight: 900 }}>₹2L</span>}
            onClick={() => featured ? onQuickTrade?.(featured, "BUY", "LIMIT", true) : onViewAllSignals?.()}
          />
        </div>

        {/* Luminous Stacked Hero STOKVIGIL VAULT Card */}
        <div style={{ position: "relative", paddingBottom: 8 }}>
          <div style={{
            position: "absolute", left: 14, right: 14, bottom: 0, height: 22,
            borderRadius: 18, background: "rgba(255,248,238,0.12)", border: `1px solid ${C.border}`,
          }} />
          <div className="hero-vault" style={{ borderRadius: 20, padding: "16px 18px", position: "relative", zIndex: 2 }}>
            <div style={{ position: "relative", zIndex: 2, display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}>
              <span style={{ fontSize: 10.5, fontWeight: 900, letterSpacing: "0.09em", color: "rgba(255,255,255,0.9)" }}>
                STOKVIGIL VAULT
              </span>
              <span style={{ fontSize: 10.5, fontWeight: 800, color: "rgba(255,255,255,0.85)" }}>
                {isPaperMode ? "PRACTICE ₹2L" : "DEMAT"}
              </span>
            </div>
            <div style={{ position: "relative", zIndex: 2, display: "flex", justifyContent: "space-between", alignItems: "flex-end" }}>
              <div>
                <div className="tabular-nums" style={{ fontSize: 22, fontWeight: 900, color: "#FFFFFF", lineHeight: 1.05, textShadow: "0 1px 10px rgba(14,13,12,0.45)" }}>
                  {isPortfolioVisible
                    ? `₹${effectiveValue.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
                    : "₹ ••••••"}
                </div>
                <div style={{ fontSize: 10.5, color: "rgba(255,255,255,0.92)", fontWeight: 600, marginTop: 3 }}>
                  {isPaperMode ? "Practice Capital ₹2L" : hasCredentials ? "Connected Capital" : "Portfolio Value"}
                </div>
              </div>
              <div
                className="tabular-nums"
                style={{
                  fontSize: 11.5,
                  fontWeight: 900,
                  color: isPortfolioVisible ? (effectivePnlPct >= 0 ? C.emerald : C.rose) : "#FFFFFF",
                  background: "rgba(14,13,12,0.58)",
                  border: "1px solid rgba(255,255,255,0.24)",
                  borderRadius: 999,
                  padding: "3px 9px",
                }}
              >
                {isPortfolioVisible ? `${effectivePnlPct >= 0 ? "+" : ""}${effectivePnlPct.toFixed(2)}%` : "•••%"}
              </div>
            </div>
          </div>
        </div>

        {/* Live Signals List */}
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ fontSize: 13.5, fontWeight: 800, color: C.white }}>Live Signals</div>
          {liveRows.length === 0 ? (
            <div className="glass-card" style={{ borderRadius: 16, padding: 14, textAlign: "center", fontSize: 11.5, color: C.gray1 }}>
              Connect a broker or add symbols to stream live signals.
            </div>
          ) : (
            liveRows.slice(0, 3).map((item) => {
              const sym = (item.clean_symbol || item.symbol).replace(/\.(NS|BO)$/i, "");
              const pct = Number(item.changePct ?? item.pnlPct ?? 0);
              return (
                <div
                  key={`sig-${item.symbol}`}
                  onClick={() => {
                    onSelectInspector?.(item);
                    setSelectedStock(item);
                  }}
                  className="glass-card"
                  style={{
                    borderRadius: 16,
                    padding: "10px 12px",
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ fontSize: 12.5, fontWeight: 800, color: C.white, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{sym}</div>
                    <div className="tabular-nums" style={{ fontSize: 10.5, color: C.gray2 }}>
                      {item.price > 0 ? `₹${item.price.toFixed(2)}` : "--"}
                    </div>
                  </div>
                  {item.confluence_score != null ? (
                    <span className="tabular-nums" style={{ background: C.cyan, color: C.inkDark, borderRadius: 999, padding: "3px 10px", fontSize: 10.5, fontWeight: 900, flexShrink: 0 }}>
                      {item.confluence_score}/100
                    </span>
                  ) : (
                    <span className="tabular-nums" style={{ fontSize: 11.5, fontWeight: 800, color: pct >= 0 ? C.emerald : C.rose, flexShrink: 0 }}>
                      {pct >= 0 ? "+" : ""}{pct.toFixed(2)}%
                    </span>
                  )}
                </div>
              );
            })
          )}

          <button
            onClick={onViewAllSignals}
            className="glass-card"
            style={{
              borderRadius: 999,
              padding: "10px 14px",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              color: C.white,
              fontSize: 12,
              fontWeight: 700,
              cursor: "pointer",
              marginTop: 2,
            }}
          >
            <span>View all signals</span>
            <span style={{ width: 22, height: 22, borderRadius: 999, background: "#FFFFFF", color: "#0E0D0C", display: "inline-flex", alignItems: "center", justifyContent: "center", fontWeight: 900, fontSize: 12 }}>
              →
            </span>
          </button>
        </div>
      </div>

      <div style={{ fontSize: 10, color: C.gray2, textAlign: "center", lineHeight: 1.45, padding: "4px 8px" }}>
        ⚖️ StokVigil AI provides quantitative market surveillance &amp; technical telemetry (not SEBI-registered investment advisory). Trade decisions remain solely yours.
      </div>
    </div>
  );
}
