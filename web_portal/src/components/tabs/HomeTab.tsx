"use client";
import React from "react";
import { C, HoldingItem } from "../ui/DesignTokens";
import { Card, Badge, SignalBadge, SafetyRingGauge, VisibilityOutlinedIcon, VisibilityOffOutlinedIcon } from "../ui/UiAtoms";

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
  openKeyModal,
  setSelectedStock,
}: HomeTabProps) {
  const safeCount = holdings.filter(
    (h) => !String(h.signal || "").toUpperCase().includes("EXIT") && !String(h.signal || "").toUpperCase().includes("TRIM")
  ).length;
  const safetyPct = holdings.length > 0 ? Math.round((safeCount / holdings.length) * 100) : 100;

  return (
    <div className="anim-fadeup" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Top Greeting + Market Strip */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", justifyContent: "space-between", gap: 10 }}>
        <div>
          <div style={{ fontSize: 12, color: C.gray1, fontWeight: 600 }}>
            {(() => {
              const h = new Date().getHours();
              if (h < 12) return "Good morning";
              if (h < 17) return "Good afternoon";
              return "Good evening";
            })()}
          </div>
          <div style={{ fontSize: 22, fontWeight: 900, color: C.white, letterSpacing: "-0.4px", marginTop: 2 }}>
            {user?.name || "Investor"} Desk
          </div>
        </div>
        <div className="glass-card" style={{ borderRadius: 999, padding: "6px 14px", fontSize: 11, fontWeight: 700, color: C.gray1 }}>
          {hasCredentials ? "Live Broker Stream" : "Delayed / Paper Ready"}
        </div>
      </div>

      {/* 3-Stat Smoked Glass Summary Pill (Sample 1 Top Row) */}
      <div className="glass-card" style={{
        borderRadius: 22, padding: "14px 16px",
        display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 12,
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div className="glass-card" style={{ width: 36, height: 36, borderRadius: 999, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 900, color: C.gold }}>
            ₹
          </div>
          <div>
            <div style={{ fontSize: 10.5, color: C.gray2, fontWeight: 700 }}>Demat Value</div>
            <div className="tabular-nums" style={{ fontSize: 14, fontWeight: 900, color: C.white }}>
              {isPortfolioVisible
                ? (totalValue > 0 ? `₹${totalValue.toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "--")
                : "₹ ••••••"}
            </div>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div className="glass-card" style={{ width: 36, height: 36, borderRadius: 999, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 900, color: totalPnl >= 0 ? C.emerald : C.rose }}>
            {totalPnl >= 0 ? "↗" : "↘"}
          </div>
          <div>
            <div style={{ fontSize: 10.5, color: C.gray2, fontWeight: 700 }}>Unrealized P&L</div>
            <div className="tabular-nums" style={{ fontSize: 14, fontWeight: 900, color: totalValue > 0 ? (totalPnl >= 0 ? C.emerald : C.rose) : C.gray1 }}>
              {isPortfolioVisible
                ? (totalValue > 0 ? `${totalPnl >= 0 ? "+" : "-"}₹${Math.abs(totalPnl).toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "--")
                : "••••••"}
            </div>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div className="glass-card" style={{ width: 36, height: 36, borderRadius: 999, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 900, color: C.cyan }}>
            ⇄
          </div>
          <div>
            <div style={{ fontSize: 10.5, color: C.gray2, fontWeight: 700 }}>FII + DII Net</div>
            <div className="tabular-nums" style={{
              fontSize: 14, fontWeight: 900,
              color: fiiDiiFlows?.combined_net != null ? (fiiDiiFlows.combined_net >= 0 ? C.emerald : C.rose) : C.white,
            }}>
              {fiiDiiFlows?.combined_net != null
                ? `${fiiDiiFlows.combined_net >= 0 ? "+" : ""}₹${Number(fiiDiiFlows.combined_net).toLocaleString("en-IN")} Cr`
                : "--"}
            </div>
          </div>
        </div>
      </div>

      {/* Hero Row: Luminous STOKVIGIL VAULT + Portfolio Safety Donut */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 14 }}>
        {/* Luminous Focal Hero Vault Card */}
        <div className="hero-vault" style={{ borderRadius: 24, padding: 20 }}>
          <div style={{ position: "relative", zIndex: 2 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
              <span style={{ fontSize: 10.5, fontWeight: 900, color: "rgba(255,255,255,0.88)", letterSpacing: "0.1em", textTransform: "uppercase" }}>
                StokVigil Vault
              </span>
              <button
                onClick={() => setIsPortfolioVisible(v => !v)}
                style={{
                  background: "rgba(14,13,12,0.28)",
                  border: "1px solid rgba(255,255,255,0.28)",
                  borderRadius: 999,
                  padding: "4px 10px",
                  color: "#FFFFFF",
                  fontSize: 10.5,
                  fontWeight: 700,
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: 4,
                  backdropFilter: "blur(12px)",
                }}
              >
                {isPortfolioVisible
                  ? <VisibilityOutlinedIcon size={13} color="#FFFFFF" />
                  : <VisibilityOffOutlinedIcon size={13} color="#FFFFFF" />}
                <span>{isPortfolioVisible ? "Hide" : "Show"}</span>
              </button>
            </div>

            <div className="tabular-nums" style={{ fontSize: 32, fontWeight: 900, color: "#FFFFFF", letterSpacing: isPortfolioVisible ? "-0.8px" : "2px", lineHeight: 1.05 }}>
              {isPortfolioVisible
                ? (totalValue > 0 ? `₹${totalValue.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "₹0.00")
                : "₹ • • • • • •"}
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10 }}>
              <span className="tabular-nums" style={{
                background: "rgba(14,13,12,0.3)",
                border: "1px solid rgba(255,255,255,0.24)",
                borderRadius: 999,
                padding: "3px 10px",
                fontSize: 11,
                fontWeight: 800,
                color: "#FFFFFF",
              }}>
                {isPortfolioVisible
                  ? (totalValue > 0 ? `${totalPnlPct >= 0 ? "+" : ""}${totalPnlPct.toFixed(2)}%` : "--")
                  : "•••%"}
              </span>
              <span style={{ fontSize: 11, color: "rgba(255,255,255,0.85)", fontWeight: 600 }}>
                Invested {isPortfolioVisible ? `₹${totalInvested.toLocaleString("en-IN")}` : "₹ ••••••"}
              </span>
            </div>
          </div>
        </div>

        {/* Portfolio Safety & FII/DII Breakdown Card */}
        <div className="glass-card" style={{ borderRadius: 24, padding: 18, display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
            <div>
              <div style={{ fontSize: 13, fontWeight: 900, color: C.white }}>Portfolio Safety</div>
              <div style={{ fontSize: 11, color: C.gray2, marginTop: 2 }}>
                {holdings.length > 0 ? `${safeCount} of ${holdings.length} positions healthy` : "No active risk alerts"}
              </div>
              <div className="tabular-nums" style={{ fontSize: 12.5, fontWeight: 800, color: C.gold, marginTop: 6 }}>
                {holdings.length} Active Holdings
              </div>
            </div>
            <SafetyRingGauge pct={safetyPct} size={68} />
          </div>

          {fiiDiiFlows && fiiDiiFlows.fii != null && fiiDiiFlows.dii != null && (
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, paddingTop: 10, borderTop: `1px solid ${C.border}` }}>
              <div style={{ background: "rgba(255,255,255,0.03)", borderRadius: 12, padding: "7px 10px" }}>
                <div style={{ fontSize: 9.5, color: C.gray2, fontWeight: 700 }}>FII NET</div>
                <div className="tabular-nums" style={{ fontSize: 12, fontWeight: 800, color: fiiDiiFlows.fii.net >= 0 ? C.emerald : C.rose }}>
                  {fiiDiiFlows.fii.net >= 0 ? "+" : ""}₹{Number(fiiDiiFlows.fii.net).toLocaleString("en-IN")} Cr
                </div>
              </div>
              <div style={{ background: "rgba(255,255,255,0.03)", borderRadius: 12, padding: "7px 10px" }}>
                <div style={{ fontSize: 9.5, color: C.gray2, fontWeight: 700 }}>DII NET</div>
                <div className="tabular-nums" style={{ fontSize: 12, fontWeight: 800, color: fiiDiiFlows.dii.net >= 0 ? C.emerald : C.rose }}>
                  {fiiDiiFlows.dii.net >= 0 ? "+" : ""}₹{Number(fiiDiiFlows.dii.net).toLocaleString("en-IN")} Cr
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Active Holdings Header */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingTop: 2 }}>
        <div style={{ fontSize: 14, fontWeight: 900, color: C.white }}>Active Demat Holdings</div>
        <Badge label={`${holdings.length} Stocks`} color="cyan" />
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {holdings.length === 0 ? (
          <Card style={{ padding: "28px 20px", textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
            <div style={{
              width: 48, height: 48, borderRadius: 999,
              background: "rgba(249,115,22,0.14)", border: `1px solid ${C.borderCyan}`,
              display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20, color: C.gold,
            }}>
              ₹
            </div>
            <div>
              <div style={{ fontSize: 14, fontWeight: 800, color: C.white }}>No Holdings Synced Yet</div>
              <div style={{ fontSize: 11.5, color: C.gray1, marginTop: 4, lineHeight: 1.5 }}>
                {hasCredentials
                  ? "Your connected Demat portfolio is empty or sync is in progress."
                  : "Connect your ICICI Direct, Dhan, or Angel One session to view live holdings."}
              </div>
            </div>
            {!hasCredentials && (
              <button
                onClick={openKeyModal}
                style={{
                  background: C.heroGradient,
                  border: "1px solid rgba(255,255,255,0.3)", borderRadius: 999, padding: "10px 20px",
                  color: "#fff", fontSize: 12, fontWeight: 800, cursor: "pointer",
                  boxShadow: `0 8px 20px ${C.amberGlow}`,
                }}
              >
                Connect Broker Session
              </button>
            )}
          </Card>
        ) : (
          holdings.map(h => (
            <Card
              key={h.symbol}
              onClick={() => setSelectedStock(h)}
              style={{
                display: "flex", alignItems: "center", justifyContent: "space-between",
                padding: "14px 16px",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div style={{
                  width: 40, height: 40, borderRadius: 999,
                  background: "rgba(249,115,22,0.12)",
                  border: `1px solid ${C.borderCyan}`,
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 11, fontWeight: 900, color: C.gold,
                }}>{(h.clean_symbol || h.symbol).replace(/\.(BO|NS)$/i, "").slice(0, 2)}</div>
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 800, color: C.white, display: "flex", alignItems: "center", gap: 6 }}>
                    <span style={{ maxWidth: 180, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {h.name && h.name !== h.symbol && !h.name.endsWith(".BO") ? h.name : (h.clean_symbol || h.symbol.replace(/\.(BO|NS)$/i, ""))}
                    </span>
                    <span style={{
                      fontSize: 9, fontWeight: 800,
                      color: (h.exchange === "BSE" || h.symbol.endsWith(".BO")) ? C.amber : C.gold,
                      background: "rgba(250,204,21,0.12)",
                      border: "1px solid rgba(250,204,21,0.28)",
                      borderRadius: 6, padding: "1px 5px", flexShrink: 0,
                    }}>
                      {h.exchange || (h.symbol.endsWith(".BO") ? "BSE" : "NSE")}
                    </span>
                  </div>
                  <div className="tabular-nums" style={{ fontSize: 11, color: C.gray1, marginTop: 2 }}>
                    <span style={{ fontWeight: 700, color: C.gray2, marginRight: 6 }}>
                      {(h.clean_symbol || h.symbol).replace(/\.(BO|NS)$/i, "")}
                    </span>
                    Qty {h.qty} · Avg ₹{h.avg}
                  </div>
                </div>
              </div>
              <div style={{ textAlign: "right", display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
                <div className="tabular-nums" style={{ fontSize: 13.5, fontWeight: 900, color: C.white }}>
                  {h.price && h.price > 0 ? `₹${h.price.toFixed(2)}` : "--"}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span className="tabular-nums" style={{
                    fontSize: 11, fontWeight: 800,
                    color: h.price && h.price > 0 && h.pnlPct != null ? (h.pnlPct >= 0 ? C.emerald : C.rose) : C.gray2,
                  }}>
                    {h.price && h.price > 0 && h.pnlPct != null
                      ? `${h.pnlPct >= 0 ? "+" : ""}${h.pnlPct.toFixed(2)}%`
                      : "--"}
                  </span>
                  <SignalBadge signal={h.price && h.price > 0 && h.signal ? h.signal : "--"} type={h.price && h.price > 0 && h.signal ? h.signalType : "none"} />
                </div>
              </div>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
