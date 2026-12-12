"use client";
import React, { useState } from "react";
import { C, BACKEND_URL, supabase } from "./ui/DesignTokens";

interface OptionLeg {
  option_type: "CE" | "PE";
  action: "BUY" | "SELL";
  strike: number;
  premium?: number;
  lots: number;
  lot_size: number;
  iv_pct: number;
  expiry?: string;
}

interface OptionsPayoffViewProps {
  onBack: () => void;
  userId?: string;
  connectedBroker?: string;
  getAuthHeaders?: () => Promise<Record<string, string>>;
  onBasketPlaced?: () => void;
}

export default function OptionsPayoffView({
  onBack,
  userId,
  connectedBroker = "icici",
  getAuthHeaders,
  onBasketPlaced,
}: OptionsPayoffViewProps) {
  const [underlying, setUnderlying] = useState<string>("NIFTY");
  const [spot, setSpot] = useState<number>(24500);
  const [daysToExpiry, setDaysToExpiry] = useState<number>(7);
  const [selectedExpiry, setSelectedExpiry] = useState<string>("");
  const [chainData, setChainData] = useState<any | null>(null);
  const [chainLoading, setChainLoading] = useState(false);

  const [legs, setLegs] = useState<OptionLeg[]>([
    { option_type: "CE", action: "BUY", strike: 24500, lots: 1, lot_size: 75, iv_pct: 14 },
    { option_type: "CE", action: "SELL", strike: 24800, lots: 1, lot_size: 75, iv_pct: 14 },
  ]);
  const [loading, setLoading] = useState(false);
  const [marginLoading, setMarginLoading] = useState(false);
  const [marginPreview, setMarginPreview] = useState<any | null>(null);
  const [basketBusy, setBasketBusy] = useState(false);
  const [basketIsPaper, setBasketIsPaper] = useState(true);
  const [basketMsg, setBasketMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);

  const resolveHeaders = async (): Promise<Record<string, string>> => {
    if (getAuthHeaders) return getAuthHeaders();
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (supabase) {
      const { data } = await supabase.auth.getSession();
      if (data?.session?.access_token) {
        headers["Authorization"] = `Bearer ${data.session.access_token}`;
      }
    }
    return headers;
  };

  const applyPreset = (preset: "bull_call" | "iron_condor" | "long_call") => {
    const s = Math.round(spot / 100) * 100;
    if (preset === "long_call") {
      setLegs([{ option_type: "CE", action: "BUY", strike: s, lots: 1, lot_size: 75, iv_pct: 14 }]);
    } else if (preset === "bull_call") {
      setLegs([
        { option_type: "CE", action: "BUY", strike: s, lots: 1, lot_size: 75, iv_pct: 14 },
        { option_type: "CE", action: "SELL", strike: s + 300, lots: 1, lot_size: 75, iv_pct: 14 },
      ]);
    } else {
      setLegs([
        { option_type: "PE", action: "SELL", strike: s - 200, lots: 1, lot_size: 75, iv_pct: 15 },
        { option_type: "PE", action: "BUY", strike: s - 400, lots: 1, lot_size: 75, iv_pct: 15 },
        { option_type: "CE", action: "SELL", strike: s + 200, lots: 1, lot_size: 75, iv_pct: 14 },
        { option_type: "CE", action: "BUY", strike: s + 400, lots: 1, lot_size: 75, iv_pct: 14 },
      ]);
    }
  };

  const loadOptionChain = async (exp?: string) => {
    setChainLoading(true);
    setError(null);
    try {
      const q = new URLSearchParams({ symbol: underlying.trim().toUpperCase() || "NIFTY" });
      if (exp) q.set("expiry", exp);
      const res = await fetch(`${BACKEND_URL}/api/market/options/chain?${q.toString()}`);
      if (res.ok) {
        const d = await res.json();
        setChainData(d);
        if (d.spot_price > 0) setSpot(Number(d.spot_price));
        if (d.expiry_date) setSelectedExpiry(String(d.expiry_date));
        if (d.status !== "success") {
          setError(d.message || "Live NSE option chain unavailable right now.");
        }
      }
    } catch (e: any) {
      setError(e.message || "Failed to load option chain.");
    } finally {
      setChainLoading(false);
    }
  };

  const addLegFromChain = (strike: number, opt: "CE" | "PE", action: "BUY" | "SELL", ltp: number, iv: number) => {
    const lotSz = underlying === "BANKNIFTY" ? 15 : 75;
    setLegs((prev) => [
      ...prev.slice(-11),
      {
        option_type: opt,
        action,
        strike,
        premium: ltp > 0 ? ltp : undefined,
        lots: 1,
        lot_size: lotSz,
        iv_pct: iv > 1 ? iv : 14,
        expiry: selectedExpiry || undefined,
      },
    ]);
  };

  const previewMargin = async (legsSnapshot: OptionLeg[] = legs, isPaperOverride?: boolean) => {
    if (!userId || legsSnapshot.length === 0) return;
    setMarginLoading(true);
    try {
      const headers = await resolveHeaders();
      const usePaper = isPaperOverride ?? basketIsPaper;
      const targetBroker = usePaper ? "paper" : (connectedBroker || "icici");
      const res = await fetch(`${BACKEND_URL}/api/brokers/${encodeURIComponent(targetBroker)}/margin-preview`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          user_id: userId,
          is_paper: usePaper,
          legs: legsSnapshot.map((l) => ({
            symbol: underlying.trim().toUpperCase() || "NIFTY",
            exchange: "NFO",
            action: l.action,
            order_type: "LIMIT",
            quantity: Math.max(1, l.lots * l.lot_size),
            price: l.premium && l.premium > 0 ? l.premium : 100.0,
            product: "margin",
            expiry: l.expiry || selectedExpiry || undefined,
            strike: l.strike,
            option_type: l.option_type,
          })),
        }),
      });
      if (res.ok) {
        setMarginPreview(await res.json());
      }
    } catch (_) {
    } finally {
      setMarginLoading(false);
    }
  };

  const evaluatePayoff = async () => {
    setLoading(true);
    setError(null);
    setBasketMsg(null);
    try {
      const headers = await resolveHeaders();
      const res = await fetch(`${BACKEND_URL}/api/market/options/payoff`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          spot,
          days_to_expiry: daysToExpiry,
          rate_pct: 6.5,
          legs: legs.map((l) => ({ ...l, expiry_days: daysToExpiry })),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || `Payoff calculation failed (${res.status})`);
      }
      setResult(await res.json());
      previewMargin(legs);
    } catch (e: any) {
      setError(e.message || "Failed to evaluate F&O payoff.");
    } finally {
      setLoading(false);
    }
  };

  const executeStrategyBasket = async () => {
    if (!userId) {
      setError("Sign in required before executing a strategy basket.");
      return;
    }
    setBasketBusy(true);
    setError(null);
    setBasketMsg(null);
    try {
      const headers = await resolveHeaders();
      const res = await fetch(`${BACKEND_URL}/api/v1/orders/basket`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          user_id: userId,
          is_paper: basketIsPaper,
          strategy_name: `${underlying} Multi-Leg (${legs.length}L)`,
          legs: legs.map((l) => ({
            symbol: underlying.trim().toUpperCase() || "NIFTY",
            exchange: "NFO",
            action: l.action,
            order_type: "LIMIT",
            quantity: Math.max(1, l.lots * l.lot_size),
            price: l.premium && l.premium > 0 ? l.premium : 100.0,
            product: "margin",
            expiry: l.expiry || selectedExpiry || undefined,
            strike: l.strike,
            option_type: l.option_type,
          })),
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(body?.detail || `Basket failed (${res.status})`);
      }
      setBasketMsg(
        `Basket ${String(body.basket_id || "").slice(0, 8)} placed (${legs.length} legs • ${basketIsPaper ? "Paper Sandbox" : "Live Broker"})`
      );
      onBasketPlaced?.();
    } catch (e: any) {
      setError(e.message || "Failed to execute strategy basket.");
    } finally {
      setBasketBusy(false);
    }
  };

  const renderChart = () => {
    const curve: any[] = result?.payoff_curve || [];
    if (curve.length < 2) return null;
    const vals = curve.flatMap((c) => [c.expiry_pnl, c.t0_pnl]);
    const minY = Math.min(...vals, 0);
    const maxY = Math.max(...vals, 1);
    const rangeY = maxY - minY || 1;
    const w = 520;
    const h = 160;
    const pad = 16;
    const zeroY = h - pad - ((0 - minY) / rangeY) * (h - 2 * pad);

    const toPts = (key: "expiry_pnl" | "t0_pnl") =>
      curve
        .map((pt, i) => {
          const x = pad + (i / (curve.length - 1)) * (w - 2 * pad);
          const y = h - pad - ((pt[key] - minY) / rangeY) * (h - 2 * pad);
          return `${i === 0 ? "M" : "L"} ${x.toFixed(1)},${y.toFixed(1)}`;
        })
        .join(" ");

    return (
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: "100%", height: 165, display: "block" }}>
        <line x1={pad} y1={zeroY} x2={w - pad} y2={zeroY} stroke="rgba(255,255,255,0.2)" strokeDasharray="4 4" />
        <path d={toPts("expiry_pnl")} fill="none" stroke={C.emerald} strokeWidth={2.2} />
        <path d={toPts("t0_pnl")} fill="none" stroke={C.cyan} strokeWidth={1.6} strokeDasharray="3 3" />
      </svg>
    );
  };

  return (
    <div className="anim-fadeup" style={{ display: "flex", flexDirection: "column", gap: 14, paddingBottom: 24 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <button
          onClick={onBack}
          style={{
            background: C.bgCard2, border: `1px solid ${C.border}`, color: C.white,
            borderRadius: 10, padding: "6px 10px", fontSize: 12, fontWeight: 800, cursor: "pointer",
          }}
        >
          ← Back
        </button>
        <div>
          <div style={{ fontSize: 16, fontWeight: 900, color: C.white }}>📐 F&O Option Chain, Payoff & Baskets</div>
          <div style={{ fontSize: 10.5, color: C.gray2 }}>Live NSE chain, Black-Scholes Greeks & multi-leg LIMIT basket orders</div>
        </div>
      </div>

      {/* Live NSE Option Chain Loader */}
      <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 14, padding: 12, display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <input
            value={underlying}
            onChange={(e) => setUnderlying(e.target.value.toUpperCase())}
            placeholder="NIFTY / BANKNIFTY / RELIANCE"
            style={{ flex: 1, minWidth: 120, background: "#141210", border: `1px solid ${C.border}`, borderRadius: 8, padding: "7px 10px", color: C.white, fontSize: 12, fontWeight: 800 }}
          />
          {Array.isArray(chainData?.expiries) && chainData.expiries.length > 0 && (
            <select
              value={selectedExpiry}
              onChange={(e) => { setSelectedExpiry(e.target.value); loadOptionChain(e.target.value); }}
              style={{ background: "#141210", color: C.white, border: `1px solid ${C.border}`, borderRadius: 8, padding: "7px 8px", fontSize: 11, fontWeight: 700 }}
            >
              {chainData.expiries.map((ex: string) => (
                <option key={ex} value={ex}>{ex}</option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => loadOptionChain(selectedExpiry || undefined)}
            disabled={chainLoading}
            style={{ background: "rgba(250,204,21,0.22)", border: `1px solid ${C.borderViolet}`, color: "#FDE68A", borderRadius: 8, padding: "7px 12px", fontSize: 11, fontWeight: 800, cursor: "pointer" }}
          >
            {chainLoading ? "Loading Chain..." : "📊 Load Live Chain"}
          </button>
        </div>

        {chainData?.status === "success" && Array.isArray(chainData.chain) && (
          <div>
            <div style={{ fontSize: 10, color: C.gray1, marginBottom: 6 }}>
              PCR: <b style={{ color: C.cyan }}>{chainData.pcr}</b> • Max Pain: <b style={{ color: C.amber }}>₹{chainData.max_pain_strike}</b> • Tap <b>B/S</b> to stage leg
            </div>
            <div style={{ maxHeight: 190, overflowY: "auto", border: `1px solid ${C.border}`, borderRadius: 8 }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 10.5 }}>
                <thead>
                  <tr style={{ background: "#141210", color: C.gray2 }}>
                    <th style={{ padding: 5, textAlign: "left" }}>CE LTP (OI)</th>
                    <th style={{ padding: 5, textAlign: "center" }}>STRIKE</th>
                    <th style={{ padding: 5, textAlign: "right" }}>PE LTP (OI)</th>
                  </tr>
                </thead>
                <tbody>
                  {chainData.chain.map((row: any) => (
                    <tr key={row.strike} style={{ borderTop: `1px solid ${C.border}` }}>
                      <td style={{ padding: 5 }}>
                        <span style={{ color: C.white, fontWeight: 800 }}>₹{row.ce_ltp}</span>{" "}
                        <button type="button" onClick={() => addLegFromChain(row.strike, "CE", "BUY", row.ce_ltp, row.ce_iv)} style={{ marginLeft: 4, background: "rgba(16,185,129,0.2)", color: C.emerald, border: "none", borderRadius: 4, padding: "1px 5px", fontSize: 9.5, cursor: "pointer" }}>B</button>
                        <button type="button" onClick={() => addLegFromChain(row.strike, "CE", "SELL", row.ce_ltp, row.ce_iv)} style={{ marginLeft: 3, background: "rgba(239,68,68,0.2)", color: C.rose, border: "none", borderRadius: 4, padding: "1px 5px", fontSize: 9.5, cursor: "pointer" }}>S</button>
                      </td>
                      <td style={{ padding: 5, textAlign: "center", fontWeight: 900, color: C.cyan }}>{row.strike}</td>
                      <td style={{ padding: 5, textAlign: "right" }}>
                        <button type="button" onClick={() => addLegFromChain(row.strike, "PE", "BUY", row.pe_ltp, row.pe_iv)} style={{ marginRight: 3, background: "rgba(16,185,129,0.2)", color: C.emerald, border: "none", borderRadius: 4, padding: "1px 5px", fontSize: 9.5, cursor: "pointer" }}>B</button>
                        <button type="button" onClick={() => addLegFromChain(row.strike, "PE", "SELL", row.pe_ltp, row.pe_iv)} style={{ marginRight: 4, background: "rgba(239,68,68,0.2)", color: C.rose, border: "none", borderRadius: 4, padding: "1px 5px", fontSize: 9.5, cursor: "pointer" }}>S</button>
                        <span style={{ color: C.white, fontWeight: 800 }}>₹{row.pe_ltp}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 14, padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <button type="button" onClick={() => applyPreset("long_call")} style={{ background: C.bgCard2, border: `1px solid ${C.border}`, color: C.cyan, borderRadius: 8, padding: "5px 10px", fontSize: 10.5, fontWeight: 800, cursor: "pointer" }}>
            Long Call
          </button>
          <button type="button" onClick={() => applyPreset("bull_call")} style={{ background: C.bgCard2, border: `1px solid ${C.border}`, color: C.cyan, borderRadius: 8, padding: "5px 10px", fontSize: 10.5, fontWeight: 800, cursor: "pointer" }}>
            Bull Call Spread
          </button>
          <button type="button" onClick={() => applyPreset("iron_condor")} style={{ background: C.bgCard2, border: `1px solid ${C.border}`, color: "#FDE68A", borderRadius: 8, padding: "5px 10px", fontSize: 10.5, fontWeight: 800, cursor: "pointer" }}>
            Iron Condor
          </button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          <div>
            <label style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>SPOT PRICE</label>
            <input type="number" value={spot} onChange={(e) => setSpot(Number(e.target.value) || 24500)} style={{ width: "100%", background: "#141210", border: `1px solid ${C.border}`, borderRadius: 8, padding: "7px 10px", color: C.white, fontSize: 12, fontWeight: 800 }} />
          </div>
          <div>
            <label style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>DTE (DAYS TO EXPIRY)</label>
            <input type="number" value={daysToExpiry} onChange={(e) => setDaysToExpiry(Number(e.target.value) || 7)} style={{ width: "100%", background: "#141210", border: `1px solid ${C.border}`, borderRadius: 8, padding: "7px 10px", color: C.white, fontSize: 12, fontWeight: 800 }} />
          </div>
        </div>

        {legs.map((leg, idx) => (
          <div key={idx} style={{ display: "grid", gridTemplateColumns: "0.9fr 0.8fr 1.1fr 0.8fr auto", gap: 6, background: "#141210", padding: 8, borderRadius: 10, border: `1px solid ${C.border}`, alignItems: "center" }}>
            <select value={leg.action} onChange={(e) => setLegs(legs.map((l, i) => i === idx ? { ...l, action: e.target.value as "BUY" | "SELL" } : l))} style={{ width: "100%", minWidth: 0, background: "#1E1915", color: C.white, border: `1px solid ${C.border}`, borderRadius: 6, fontSize: 11, fontWeight: 800, padding: "5px" }}>
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
            </select>
            <select value={leg.option_type} onChange={(e) => setLegs(legs.map((l, i) => i === idx ? { ...l, option_type: e.target.value as "CE" | "PE" } : l))} style={{ width: "100%", minWidth: 0, background: "#1E1915", color: C.white, border: `1px solid ${C.border}`, borderRadius: 6, fontSize: 11, fontWeight: 800, padding: "5px" }}>
              <option value="CE">CE</option>
              <option value="PE">PE</option>
            </select>
            <input type="number" value={leg.strike} onChange={(e) => setLegs(legs.map((l, i) => i === idx ? { ...l, strike: Number(e.target.value) || 0 } : l))} style={{ width: "100%", minWidth: 0, background: "#1E1915", color: C.white, border: `1px solid ${C.border}`, borderRadius: 6, fontSize: 11, fontWeight: 800, padding: "5px 7px" }} />
            <input type="number" min={1} value={leg.lots} onChange={(e) => setLegs(legs.map((l, i) => i === idx ? { ...l, lots: Number(e.target.value) || 1 } : l))} style={{ width: "100%", minWidth: 0, background: "#1E1915", color: C.white, border: `1px solid ${C.border}`, borderRadius: 6, fontSize: 11, fontWeight: 800, padding: "5px 7px" }} />
            {legs.length > 1 && (
              <button type="button" onClick={() => setLegs(legs.filter((_, i) => i !== idx))} style={{ background: "transparent", border: "none", color: C.rose, fontWeight: 900, cursor: "pointer", fontSize: 12 }}>✕</button>
            )}
          </div>
        ))}

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button onClick={evaluatePayoff} disabled={loading} style={{ flex: 1, minWidth: 140, background: C.cyan, color: "#000", border: "none", borderRadius: 10, padding: "9px 0", fontSize: 12, fontWeight: 900, cursor: "pointer" }}>
            {loading ? "Computing Greeks..." : "⚡ Calculate Payoff & Margin"}
          </button>
          <button type="button" onClick={() => previewMargin(legs)} disabled={marginLoading || legs.length === 0} style={{ background: "rgba(245,158,11,0.14)", border: `1px solid rgba(245,158,11,0.45)`, color: C.amber, borderRadius: 10, padding: "9px 10px", fontSize: 11, fontWeight: 800, cursor: "pointer" }}>
            {marginLoading ? "Checking..." : "💰 Margin Preview"}
          </button>
          <button type="button" onClick={() => { const next = !basketIsPaper; setBasketIsPaper(next); previewMargin(legs, next); }} style={{ background: C.bgCard2, border: `1px solid ${C.border}`, color: basketIsPaper ? "#FDE68A" : C.emerald, borderRadius: 10, padding: "9px 10px", fontSize: 11, fontWeight: 800, cursor: "pointer" }}>
            {basketIsPaper ? "🧪 Paper" : "⚡ Live"}
          </button>
          <button type="button" onClick={executeStrategyBasket} disabled={basketBusy || legs.length === 0} style={{ flex: 1, minWidth: 140, background: "rgba(16,185,129,0.18)", border: `1px solid ${C.emerald}`, color: C.emerald, borderRadius: 10, padding: "9px 0", fontSize: 12, fontWeight: 900, cursor: "pointer" }}>
            {basketBusy ? "Sending Basket..." : `🧺 Execute ${legs.length}-Leg Basket`}
          </button>
        </div>
      </div>

      {marginPreview && marginPreview.status === "success" && (
        <div style={{
          background: C.bgCard,
          border: `1px solid ${marginPreview.sufficient_funds === false ? "rgba(239,68,68,0.5)" : "rgba(245,158,11,0.4)"}`,
          borderRadius: 14, padding: 12, display: "flex", flexDirection: "column", gap: 6,
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
            <span style={{ fontSize: 10, fontWeight: 900, color: C.amber, textTransform: "uppercase" }}>
              💰 Broker Margin Preview ({String(marginPreview.broker_id || "").toUpperCase()} • Buy-Hedge-First)
            </span>
            {marginPreview.utilization_pct != null && (
              <span style={{ fontSize: 10.5, fontWeight: 900, color: marginPreview.sufficient_funds === false ? C.rose : C.emerald }}>
                Capital Util: {marginPreview.utilization_pct}% {marginPreview.sufficient_funds === false ? "⚠ Insufficient" : "✓ Ready"}
              </span>
            )}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
            <div>
              <div style={{ fontSize: 9, color: C.gray2, fontWeight: 700 }}>FINAL MARGIN</div>
              <div style={{ fontSize: 13, fontWeight: 900, color: C.white }}>₹{Number(marginPreview.final_margin_inr || 0).toLocaleString("en-IN")}</div>
            </div>
            <div>
              <div style={{ fontSize: 9, color: C.gray2, fontWeight: 700 }}>HEDGE BENEFIT</div>
              <div style={{ fontSize: 13, fontWeight: 900, color: C.emerald }}>-₹{Number(marginPreview.hedge_benefit_inr || 0).toLocaleString("en-IN")}</div>
            </div>
            <div>
              <div style={{ fontSize: 9, color: C.gray2, fontWeight: 700 }}>UNHEDGED / AVAIL</div>
              <div style={{ fontSize: 11.5, fontWeight: 800, color: C.gray1 }}>
                ₹{Number(marginPreview.initial_margin_inr || 0).toLocaleString("en-IN")}
                {marginPreview.available_cash_inr != null ? ` / ₹${Number(marginPreview.available_cash_inr).toLocaleString("en-IN")}` : ""}
              </div>
            </div>
          </div>
        </div>
      )}

      {basketMsg && (
        <div style={{ background: "rgba(16,185,129,0.12)", border: `1px solid ${C.emerald}`, borderRadius: 10, padding: 10, fontSize: 11, color: C.emerald, fontWeight: 700 }}>
          {basketMsg}
        </div>
      )}

      {error && (
        <div style={{ background: "rgba(239,68,68,0.12)", border: `1px solid ${C.rose}`, borderRadius: 10, padding: 10, fontSize: 11, color: C.rose }}>
          {error}
        </div>
      )}

      {result && result.status === "success" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 12, padding: 10 }}>
              <div style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>MAX PROFIT / MAX LOSS</div>
              <div style={{ fontSize: 13, fontWeight: 900, color: C.emerald, marginTop: 2 }}>
                +₹{Number(result.max_profit || 0).toLocaleString("en-IN")} / <span style={{ color: C.rose }}>₹{Number(result.max_loss || 0).toLocaleString("en-IN")}</span>
              </div>
            </div>
            <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 12, padding: 10 }}>
              <div style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>EST. MARGIN & BREAKEVENS</div>
              <div style={{ fontSize: 13, fontWeight: 900, color: C.amber, marginTop: 2 }}>
                ₹{Number(result.estimated_margin_inr || 0).toLocaleString("en-IN")}
              </div>
              <div style={{ fontSize: 9.5, color: C.gray1 }}>
                BE: {(result.breakevens || []).join(", ") || "--"}
              </div>
            </div>
          </div>

          <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 12, padding: 12 }}>
            <div style={{ fontSize: 10, color: C.gray1, fontWeight: 800, marginBottom: 6 }}>
              EXPIRY (GREEN) vs T+0 (CYAN) PAYOFF • Δ {result.net_greeks?.delta} • Θ {result.net_greeks?.theta_daily} • ν {result.net_greeks?.vega}
            </div>
            {renderChart()}
          </div>
        </div>
      )}

      <div style={{ fontSize: 10, color: C.gray2, textAlign: "center", lineHeight: 1.45, paddingTop: 4 }}>
        ⚖️ Analytical BSM Payoff Tool only — Not SEBI-registered investment advice. Verify live option chain liquidity and SPAN margin with your broker before placing F&amp;O orders.
      </div>
    </div>
  );
}
