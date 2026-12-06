"use client";
import React, { useState } from "react";
import { C } from "./ui/DesignTokens";

interface OrdersLedgerViewProps {
  orders: any[];
  paperPortfolio: any | null;
  slippageSummary?: any | null;
  portfolioHeat?: any | null;
  onBack: () => void;
  onRefresh: () => void;
  onModifyOrder: (orderId: string, price: number, triggerPrice?: number) => Promise<boolean>;
  onCancelOrder: (orderId: string) => Promise<boolean>;
  onResetPaper: () => Promise<void>;
}

export default function OrdersLedgerView({
  orders,
  paperPortfolio,
  slippageSummary,
  portfolioHeat,
  onBack,
  onRefresh,
  onModifyOrder,
  onCancelOrder,
  onResetPaper,
}: OrdersLedgerViewProps) {
  const [filterMode, setFilterMode] = useState<"ALL" | "LIVE" | "PAPER">("ALL");
  const [editingOrderId, setEditingOrderId] = useState<string | null>(null);
  const [editPrice, setEditPrice] = useState("");
  const [editTrigger, setEditTrigger] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const filtered = orders.filter((o) => {
    if (filterMode === "LIVE") return !o.is_paper;
    if (filterMode === "PAPER") return Boolean(o.is_paper);
    return true;
  });

  const startEdit = (o: any) => {
    setEditingOrderId(o.id);
    setEditPrice(String(o.price || ""));
    setEditTrigger(String(o.trigger_price || ""));
  };

  const submitEdit = async (orderId: string) => {
    const p = parseFloat(editPrice);
    const t = parseFloat(editTrigger);
    if (!(p > 0)) return;
    setBusyId(orderId);
    await onModifyOrder(orderId, p, !isNaN(t) && t > 0 ? t : undefined);
    setBusyId(null);
    setEditingOrderId(null);
  };

  return (
    <div className="anim-fadeup" style={{ display: "flex", flexDirection: "column", gap: 14, paddingBottom: 24 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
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
            <div style={{ fontSize: 16, fontWeight: 900, color: C.white }}>Orders & Paper OMS</div>
            <div style={{ fontSize: 10.5, color: C.gray2 }}>Live broker order book & Paper Sandbox ledger</div>
          </div>
        </div>
        <button
          onClick={onRefresh}
          style={{
            background: "rgba(249,115,22,0.12)", border: `1px solid ${C.borderCyan}`,
            color: C.cyan, borderRadius: 10, padding: "6px 10px", fontSize: 11, fontWeight: 800, cursor: "pointer",
          }}
        >
          ↻ Sync
        </button>
      </div>

      {/* Paper Portfolio & Open-Risk Heat Cards */}
      {(paperPortfolio || portfolioHeat) && (
        <div style={{ display: "grid", gridTemplateColumns: paperPortfolio && portfolioHeat ? "repeat(auto-fit, minmax(220px, 1fr))" : "1fr", gap: 10 }}>
          {paperPortfolio && (
            <div style={{
              background: "linear-gradient(135deg, rgba(250,204,21,0.12), rgba(249,115,22,0.08))",
              border: `1px solid ${C.borderViolet}`, borderRadius: 16, padding: 14,
              display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap",
            }}>
              <div>
                <div style={{ fontSize: 10, fontWeight: 800, color: "#c4b5fd", textTransform: "uppercase" }}>
                  🧪 Paper Sandbox Capital
                </div>
                <div style={{ fontSize: 18, fontWeight: 900, color: C.white, marginTop: 2 }}>
                  ₹{Number(paperPortfolio.total_portfolio_value || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                </div>
                <div style={{ fontSize: 10.5, color: C.gray1, marginTop: 2 }}>
                  Cash: ₹{Number(paperPortfolio.paper_cash_balance || 0).toLocaleString("en-IN")} • Open Positions: {(paperPortfolio.holdings || []).length}
                </div>
              </div>
              <button
                onClick={onResetPaper}
                style={{
                  background: "rgba(239,68,68,0.12)", border: "1px solid rgba(239,68,68,0.4)",
                  color: C.rose, borderRadius: 10, padding: "7px 11px", fontSize: 10.5, fontWeight: 800, cursor: "pointer",
                }}
              >
                Reset ₹2L Sandbox
              </button>
            </div>
          )}

          {portfolioHeat && (
            <div style={{
              background: C.bgCard,
              border: `1px solid ${portfolioHeat.breached ? "rgba(239,68,68,0.5)" : "rgba(245,158,11,0.35)"}`,
              borderRadius: 16, padding: 14, display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 6,
            }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 10, fontWeight: 800, color: C.amber, textTransform: "uppercase" }}>
                  🔥 Open-Risk Portfolio Heat
                </span>
                <span style={{ fontSize: 11, fontWeight: 900, color: portfolioHeat.breached ? C.rose : C.white }}>
                  {Number(portfolioHeat.current_heat_pct || 0).toFixed(2)}% / {portfolioHeat.max_portfolio_heat_pct ?? "--"}% Cap
                </span>
              </div>
              <div style={{ width: "100%", height: 6, borderRadius: 4, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                <div style={{
                  width: `${Math.min(100, ((Number(portfolioHeat.current_heat_pct || 0) / Math.max(0.1, Number(portfolioHeat.max_portfolio_heat_pct || 5))) * 100))}%`,
                  height: "100%",
                  background: portfolioHeat.breached ? C.rose : Number(portfolioHeat.current_heat_pct || 0) > (Number(portfolioHeat.max_portfolio_heat_pct || 5) * 0.8) ? C.amber : C.emerald,
                }} />
              </div>
              <div style={{ fontSize: 10.5, color: C.gray1 }}>
                Open SL Risk: <b>₹{Number(portfolioHeat.current_open_risk_inr || 0).toLocaleString("en-IN")}</b> on ₹{Number(portfolioHeat.capital_base_inr || 0).toLocaleString("en-IN")} base
              </div>
            </div>
          )}
        </div>
      )}

      {/* Signal-to-Fill Slippage Telemetry Strip */}
      {slippageSummary && Number(slippageSummary.filled_count || 0) > 0 && (
        <div style={{
          background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 14, padding: 12,
          display: "flex", flexDirection: "column", gap: 6,
        }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
            <span style={{ fontSize: 10.5, fontWeight: 800, color: C.cyan }}>
              📉 Signal-to-Fill Execution Slippage ({slippageSummary.filled_count} Fills)
            </span>
            <span style={{
              fontSize: 11, fontWeight: 900,
              color: Number(slippageSummary.avg_slippage_bps || 0) <= 0 ? C.emerald : C.amber,
            }}>
              Avg: {Number(slippageSummary.avg_slippage_bps || 0) > 0 ? "+" : ""}{Number(slippageSummary.avg_slippage_bps || 0).toFixed(2)} bps
              {" "}• Total: {Number(slippageSummary.total_slippage_inr || 0) > 0 ? "+" : ""}₹{Number(slippageSummary.total_slippage_inr || 0).toFixed(2)}
            </span>
          </div>
          {slippageSummary.by_broker && Object.keys(slippageSummary.by_broker).length > 0 && (
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {Object.entries(slippageSummary.by_broker).map(([bId, stat]: [string, any]) => (
                <span key={bId} style={{
                  fontSize: 9.5, fontWeight: 800, padding: "3px 8px", borderRadius: 8,
                  background: "rgba(255,255,255,0.04)", border: `1px solid ${C.border}`, color: C.gray1,
                }}>
                  {bId.toUpperCase()}: {Number(stat.avg_slippage_bps || 0) > 0 ? "+" : ""}{Number(stat.avg_slippage_bps || 0).toFixed(1)} bps ({stat.count})
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Filter Pills */}
      <div style={{ display: "flex", gap: 6 }}>
        {(["ALL", "LIVE", "PAPER"] as const).map((m) => (
          <button
            key={m}
            onClick={() => setFilterMode(m)}
            style={{
              flex: 1, padding: "7px 0", borderRadius: 10, fontSize: 11, fontWeight: 800, cursor: "pointer",
              background: filterMode === m ? "rgba(249,115,22,0.16)" : C.bgCard,
              color: filterMode === m ? C.cyan : C.gray2,
              border: `1px solid ${filterMode === m ? C.borderCyan : C.border}`,
            }}
          >
            {m === "ALL" ? `All (${orders.length})` : m === "LIVE" ? "⚡ Live Demat" : "🧪 Paper"}
          </button>
        ))}
      </div>

      {/* Orders List */}
      {filtered.length === 0 ? (
        <div style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 16, padding: 24, textAlign: "center", color: C.gray2, fontSize: 12 }}>
          No orders recorded yet. Place a Live or Paper order to inspect OMS lifecycle tracking.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {filtered.map((o) => {
            const isActive = ["PENDING", "OPEN", "TRIGGER_PENDING", "PARTIAL"].includes(String(o.status || "").toUpperCase());
            const isEditing = editingOrderId === o.id;
            return (
              <div key={o.id} style={{ background: C.bgCard, border: `1px solid ${C.border}`, borderRadius: 14, padding: 12 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{
                      fontSize: 10, fontWeight: 900, padding: "2px 6px", borderRadius: 6,
                      background: o.action === "BUY" ? "rgba(16,185,129,0.16)" : "rgba(239,68,68,0.16)",
                      color: o.action === "BUY" ? C.emerald : C.rose,
                    }}>
                      {o.action}
                    </span>
                    <span style={{ fontSize: 13.5, fontWeight: 900, color: C.white }}>{o.symbol}</span>
                    <span style={{ fontSize: 10, color: C.gray2 }}>{o.is_paper ? "🧪 PAPER" : `⚡ ${String(o.broker_id || "").toUpperCase()}`}</span>
                    {o.basket_id && (
                      <span style={{ fontSize: 9.5, fontWeight: 800, padding: "1px 6px", borderRadius: 6, background: "rgba(250,204,21,0.18)", color: "#FDE68A" }}>
                        🧺 BASKET
                      </span>
                    )}
                  </div>
                  <span style={{
                    fontSize: 10, fontWeight: 800, padding: "2px 8px", borderRadius: 8,
                    background: o.status === "FILLED" ? "rgba(16,185,129,0.15)" : (o.status === "CANCELLED" || o.status === "REJECTED" ? "rgba(239,68,68,0.15)" : "rgba(245,158,11,0.15)"),
                    color: o.status === "FILLED" ? C.emerald : (o.status === "CANCELLED" || o.status === "REJECTED" ? C.rose : C.amber),
                  }}>
                    {o.status}
                  </span>
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: C.gray1, marginTop: 8 }}>
                  <span>Qty: <b>{o.quantity}</b> • {o.order_type} ({o.product})</span>
                  <span>
                    {o.price > 0 ? `₹${Number(o.price).toFixed(2)}` : "MKT"}
                    {o.trigger_price ? ` • Trig: ₹${Number(o.trigger_price).toFixed(2)}` : ""}
                    {o.average_fill_price ? ` • Fill: ₹${Number(o.average_fill_price).toFixed(2)}` : ""}
                  </span>
                </div>

                {o.slippage_bps != null && (
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 5 }}>
                    <span style={{
                      fontSize: 9.5, fontWeight: 800, padding: "2px 7px", borderRadius: 6,
                      background: Number(o.slippage_bps) <= 0 ? "rgba(16,185,129,0.14)" : "rgba(245,158,11,0.14)",
                      color: Number(o.slippage_bps) <= 0 ? C.emerald : C.amber,
                    }}>
                      {Number(o.slippage_bps) <= 0 ? "⚡ Price Improvement" : "📉 Slippage"}: {Number(o.slippage_bps) > 0 ? "+" : ""}{Number(o.slippage_bps).toFixed(2)} bps
                    </span>
                  </div>
                )}

                {o.auto_trail_sl && (
                  <div style={{ fontSize: 10, color: C.cyan, fontWeight: 700, marginTop: 4 }}>
                    🛡️ Server-Side Auto Trailing SL-L Active
                  </div>
                )}

                {isEditing ? (
                  <div style={{ display: "flex", gap: 6, marginTop: 10, flexWrap: "wrap" }}>
                    <input
                      type="number"
                      value={editPrice}
                      onChange={(e) => setEditPrice(e.target.value)}
                      placeholder="Limit ₹"
                      style={{ flex: 1, minWidth: 80, background: "#141210", border: `1px solid ${C.borderCyan}`, borderRadius: 8, padding: "6px 8px", color: C.white, fontSize: 11 }}
                    />
                    {o.order_type === "SL-L" && (
                      <input
                        type="number"
                        value={editTrigger}
                        onChange={(e) => setEditTrigger(e.target.value)}
                        placeholder="Trigger ₹"
                        style={{ flex: 1, minWidth: 80, background: "#141210", border: `1px solid ${C.amber}`, borderRadius: 8, padding: "6px 8px", color: C.amber, fontSize: 11 }}
                      />
                    )}
                    <button
                      disabled={busyId === o.id}
                      onClick={() => submitEdit(o.id)}
                      style={{ background: C.cyan, color: "#141210", border: "none", borderRadius: 8, padding: "6px 10px", fontSize: 11, fontWeight: 900, cursor: "pointer" }}
                    >
                      Save
                    </button>
                    <button
                      onClick={() => setEditingOrderId(null)}
                      style={{ background: C.bgCard2, color: C.gray1, border: `1px solid ${C.border}`, borderRadius: 8, padding: "6px 10px", fontSize: 11, cursor: "pointer" }}
                    >
                      Cancel
                    </button>
                  </div>
                ) : isActive && (
                  <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                    <button
                      onClick={() => startEdit(o)}
                      style={{ flex: 1, background: "rgba(249,115,22,0.1)", border: `1px solid ${C.borderCyan}`, color: C.cyan, borderRadius: 8, padding: "6px 8px", fontSize: 10.5, fontWeight: 800, cursor: "pointer" }}
                    >
                      ✏️ Modify {o.order_type}
                    </button>
                    <button
                      disabled={busyId === o.id}
                      onClick={async () => { setBusyId(o.id); await onCancelOrder(o.id); setBusyId(null); }}
                      style={{ flex: 1, background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.4)", color: C.rose, borderRadius: 8, padding: "6px 8px", fontSize: 10.5, fontWeight: 800, cursor: "pointer" }}
                    >
                      ✕ Cancel Order
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
