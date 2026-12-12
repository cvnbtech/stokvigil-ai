"use client";
import React from "react";
import { C, HoldingItem } from "../ui/DesignTokens";
import { SignalBadge } from "../ui/UiAtoms";
import { isIndianMarketOpen } from "../../hooks/useWatchlistManager";

interface WatchlistTabProps {
  watchlist: any[];
  holdings: HoldingItem[];
  dematAutoSync: boolean;
  toggleDematAutoSync: (enabled: boolean) => void;
  ticker: string;
  handleStockChange: (val: string) => void;
  tickerSuggestions: any[];
  setTickerSuggestions: React.Dispatch<React.SetStateAction<any[]>>;
  addStock: (symbolToAdd?: string, nameToAdd?: string) => void;
  removeTicker: (id: string) => void;
  onOpenTradeModal: (stock: { symbol: string; price: number; type: "BUY" | "SELL"; target: string; sl: string; qty?: number; isCircuitLocked?: boolean; circuitLockType?: string | null }) => void;
  flashMap?: Record<string, "up" | "down">;
  isStreamActive?: boolean;
}

export default function WatchlistTab({
  watchlist,
  holdings,
  dematAutoSync,
  toggleDematAutoSync,
  ticker,
  handleStockChange,
  tickerSuggestions,
  setTickerSuggestions,
  addStock,
  removeTicker,
  onOpenTradeModal,
  flashMap,
  isStreamActive = false,
}: WatchlistTabProps) {
  const [viewMode, setViewMode] = React.useState<"institutional" | "simplified">("simplified");

  React.useEffect(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("stokvigil_watchlist_view_mode");
      if (saved === "institutional" || saved === "simplified") {
        setViewMode(saved);
      }
    }
  }, []);

  const handleModeChange = (mode: "institutional" | "simplified") => {
    setViewMode(mode);
    if (typeof window !== "undefined") {
      localStorage.setItem("stokvigil_watchlist_view_mode", mode);
    }
  };

  const getDisplaySignal = (rawSignal?: string): string => {
    if (!rawSignal || rawSignal === "--" || rawSignal === "HOLD" || rawSignal === "MONITORING" || rawSignal === "HOLD_NEUTRAL") {
      return viewMode === "simplified" ? "⏸️ Hold & Monitor" : (rawSignal || "--");
    }
    if (viewMode === "institutional") return rawSignal;
    const s = rawSignal.toUpperCase();
    if (s.includes("STRONG BUY") || s.includes("STRONG_BUY")) return "🚀 Strong Breakout";
    if (s.includes("BUY")) return "🎯 Dip Buy Zone";
    if (s.includes("CAPITAL PRESERVATION") || s.includes("CAPITAL_PRESERVATION") || s.includes("STOP LOSS") || s.includes("STOP_LOSS") || s.includes("CUT RISK")) {
      return "🚨 Cut Risk & Exit";
    }
    if (s.includes("DEFENSIVE TRIM") || s.includes("DEFENSIVE_TRIM") || s.includes("TRIM")) return "⚠️ Take Partial Profit";
    if (s.includes("SELL")) return "🔻 Institutional Sell";
    return rawSignal;
  };

  return (
    <div className="anim-fadeup" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Header Info */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
        <div>
          <div style={{ fontSize: 16, fontWeight: 900, color: C.white, display: "flex", alignItems: "center", gap: 8 }}>
            <span>Watchlist</span>
            <span style={{
              background: "rgba(249,115,22,0.12)", border: `1px solid ${C.borderCyan}`,
              color: C.cyan, borderRadius: 20, padding: "2px 8px", fontSize: 10, fontWeight: 800
            }}>
              {watchlist.length} Stocks
            </span>
          </div>
          <div style={{ fontSize: 10.5, color: C.gray2, marginTop: 2 }}>
            Real-time market feed • Auto-synced with Connected Demat
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          {/* Dual View Mode Toggle */}
          <div style={{
            display: "inline-flex",
            background: "rgba(255,255,255,0.04)",
            border: `1px solid ${C.border}`,
            borderRadius: 10,
            padding: 2,
            gap: 2
          }}>
            <button
              onClick={() => handleModeChange("simplified")}
              style={{
                background: viewMode === "simplified" ? "rgba(249,115,22,0.2)" : "transparent",
                border: viewMode === "simplified" ? `1px solid ${C.borderCyan}` : "1px solid transparent",
                color: viewMode === "simplified" ? C.cyan : C.gray2,
                borderRadius: 8,
                padding: "3px 9px",
                fontSize: 10.5,
                fontWeight: 800,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 4
              }}
              title="Beginner mode: plain English guidance cards, clear goals, safety exits"
            >
              🔰 Beginner
            </button>
            <button
              onClick={() => handleModeChange("institutional")}
              style={{
                background: viewMode === "institutional" ? "rgba(168,85,247,0.2)" : "transparent",
                border: viewMode === "institutional" ? `1px solid rgba(168,85,247,0.4)` : "1px solid transparent",
                color: viewMode === "institutional" ? "#c084fc" : C.gray2,
                borderRadius: 8,
                padding: "3px 9px",
                fontSize: 10.5,
                fontWeight: 800,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 4
              }}
              title="Prop Desk mode: quantitative microstructure, Camarilla H5-L5 pivots, Long Buildups"
            >
              ⚡ Prop Desk
            </button>
          </div>
          {(() => {
            const isMarketOpen = isIndianMarketOpen();
            return (
              <div style={{
                display: "inline-flex", alignItems: "center", gap: 6,
                background: isMarketOpen ? "rgba(16,185,129,0.08)" : "rgba(245,158,11,0.08)",
                border: `1px solid ${isMarketOpen ? "rgba(16,185,129,0.25)" : "rgba(245,158,11,0.25)"}`,
                borderRadius: 20, padding: "4px 10px", fontSize: 10, fontWeight: 800,
                color: isMarketOpen ? C.emerald : C.amber
              }}>
                <span style={{
                  width: 7, height: 7, borderRadius: "50%",
                  backgroundColor: isMarketOpen ? C.emerald : C.amber,
                  boxShadow: `0 0 8px ${isMarketOpen ? C.emerald : C.amber}`,
                  display: "inline-block"
                }} />
                <span>{isMarketOpen ? (isStreamActive ? "⚡ LIVE STREAM" : "⏱️ 30s POLL") : "MARKET CLOSED (EOD)"}</span>
              </div>
            );
          })()}
        </div>
      </div>

      {/* Enhanced Ticker Search & Add Bar */}
      <div style={{ position: "relative" }}>
        <div style={{ display: "flex", gap: 8 }}>
          <div style={{
            flex: 1, position: "relative", display: "flex", alignItems: "center",
            background: C.bgCard, border: `1.5px solid ${C.borderCyan}`, borderRadius: 14,
            boxShadow: "0 4px 12px rgba(249,115,22,0.06)"
          }}>
            <span style={{ position: "absolute", left: 12, fontSize: 14, color: C.cyan }}>🔍</span>
            <input
              value={ticker}
              onChange={e => handleStockChange(e.target.value)}
              onKeyDown={e => e.key === "Enter" && addStock()}
              placeholder="Search NSE/BSE symbol or security code..."
              style={{
                width: "100%", background: "none", border: "none",
                padding: "11px 14px 11px 36px", fontSize: 12.5, fontWeight: 700,
                color: C.white, outline: "none", fontFamily: "Inter, sans-serif",
                textTransform: "uppercase",
              }}
            />
          </div>
          <button
            onClick={() => addStock()}
            style={{
              background: `linear-gradient(135deg, ${C.cyan}, ${C.violet})`,
              border: "none", borderRadius: 14, padding: "0 18px",
              color: C.inkDark, fontSize: 12.5, cursor: "pointer", fontWeight: 900,
              display: "flex", alignItems: "center", gap: 6,
              boxShadow: "0 4px 14px rgba(249,115,22,0.3)",
              whiteSpace: "nowrap"
            }}
          >
            <span style={{ fontSize: 16 }}>+</span>
            <span>Add Stock</span>
          </button>
        </div>

        {/* 3-Option Suggestion Dropdown */}
        {tickerSuggestions.length > 0 && ticker.trim().length > 0 && (
          <div style={{
            marginTop: 8,
            background: "rgba(24,21,19,0.78)",
            border: `1.5px solid ${C.borderCyan}`,
            borderRadius: 14,
            padding: "8px 10px",
            boxShadow: "0 10px 25px rgba(249,115,22,0.18)",
            display: "flex",
            flexDirection: "column",
            gap: 4
          }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "2px 6px 6px" }}>
              <span style={{ fontSize: 10, fontWeight: 800, color: C.cyan, letterSpacing: "0.5px" }}>
                SUGGESTED NSE/BSE STOCKS (CLICK TO ADD)
              </span>
              <button
                onClick={() => setTickerSuggestions([])}
                style={{ background: "none", border: "none", color: C.gray2, cursor: "pointer", fontSize: 12 }}
              >
                ✕
              </button>
            </div>
            {tickerSuggestions.map((sug) => (
              <div
                key={sug.symbol}
                onClick={() => addStock(sug.symbol, sug.name)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "7px 10px",
                  borderRadius: 10,
                  background: "rgba(255,255,255,0.03)",
                  cursor: "pointer",
                  transition: "background 0.2s ease"
                }}
                onMouseEnter={e => e.currentTarget.style.background = "rgba(249,115,22,0.1)"}
                onMouseLeave={e => e.currentTarget.style.background = "rgba(255,255,255,0.03)"}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{
                    background: "rgba(249,115,22,0.15)",
                    border: `1px solid ${C.borderCyan}`,
                    borderRadius: 6,
                    padding: "2px 7px",
                    fontSize: 11.5,
                    fontWeight: 900,
                    color: C.white
                  }}>
                    {sug.symbol}
                  </span>
                  <div>
                    <div style={{ fontSize: 12, fontWeight: 700, color: C.white }}>{sug.name}</div>
                    <div style={{ fontSize: 10, color: C.gray2 }}>{sug.sector}</div>
                  </div>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    addStock(sug.symbol, sug.name);
                  }}
                  style={{
                    background: `linear-gradient(135deg, ${C.cyan}, ${C.violet})`,
                    border: "none",
                    borderRadius: 8,
                    padding: "4px 10px",
                    color: "#fff",
                    fontSize: 11,
                    fontWeight: 800,
                    cursor: "pointer"
                  }}
                >
                  + Add
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* DEMAT AUTO-SYNC WATCHLIST CARD */}
      <div style={{
        background: "linear-gradient(135deg, rgba(249,115,22,0.08) 0%, rgba(24,21,19,0.78) 100%)",
        border: "1px solid rgba(249,115,22,0.25)",
        borderRadius: 16,
        padding: "14px 18px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        boxShadow: "0 4px 20px rgba(0,0,0,0.3)"
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{
            width: 36, height: 36, borderRadius: 10,
            background: "rgba(249,115,22,0.12)", border: "1px solid rgba(249,115,22,0.3)",
            display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18
          }}>
            📊
          </div>
          <div>
            <div style={{ fontSize: 13, fontWeight: 900, color: C.white }}>Demat Auto-Sync Watchlist</div>
            <div style={{ fontSize: 11, color: C.gray2, marginTop: 2 }}>Automatically import & monitor active demat stocks</div>
          </div>
        </div>
        <label style={{ position: "relative", display: "inline-block", width: 44, height: 24, cursor: "pointer", flexShrink: 0 }}>
          <input
            type="checkbox"
            checked={dematAutoSync}
            onChange={(e) => toggleDematAutoSync(e.target.checked)}
            style={{ opacity: 0, width: 0, height: 0 }}
          />
          <span style={{
            position: "absolute", cursor: "pointer", top: 0, left: 0, right: 0, bottom: 0,
            backgroundColor: dematAutoSync ? C.cyan : "rgba(255,255,255,0.12)",
            borderRadius: 24, transition: "0.25s",
            border: `1px solid ${dematAutoSync ? C.cyan : C.border}`
          }}>
            <span style={{
              position: "absolute", content: '""', height: 18, width: 18, left: dematAutoSync ? 22 : 3, bottom: 2,
              backgroundColor: "#fff", borderRadius: "50%", transition: "0.25s",
              boxShadow: "0 2px 4px rgba(0,0,0,0.3)"
            }} />
          </span>
        </label>
      </div>

      {/* Watchlist Cards Stack */}
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {(() => {
          const holdingItems: any[] = holdings.map(h => {
            const cleanSym = (h.clean_symbol || h.symbol).replace(/\.(BO|NS)$/i, '').trim();
            const exch = h.exchange || (h.symbol.endsWith(".BO") ? "BSE" : "NSE");
            const properName = h.name && h.name !== h.symbol && !h.name.endsWith(".BO") ? h.name : cleanSym;
            const rawChg = h.changePct != null ? h.changePct : h.pnlPct;
            const numChg = typeof rawChg === "number" ? rawChg : (rawChg != null ? parseFloat(rawChg) : null);
            const isChgPos = numChg != null ? numChg >= 0 : true;
            const formattedChg = (h.price && h.price > 0 && numChg != null)
              ? `${isChgPos ? "+" : ""}${numChg.toFixed(2)}%`
              : "--";
            return {
              id: `demat-${cleanSym}`,
              symbol: cleanSym,
              fullSymbol: h.full_symbol || h.symbol,
              name: properName,
              exchange: exch,
              auto: true,
              price: h.price || 0,
              chg: formattedChg,
              isPositive: isChgPos,
              signal: (h.price && h.price > 0 && h.signal && h.signal !== "--" && h.signal !== "MONITORING" && h.signal !== "HOLD") ? h.signal : "--",
              signalType: (h.price && h.price > 0 && h.signalType && h.signal !== "HOLD" && h.signal !== "MONITORING") ? h.signalType : "none",
              target: (h.price && h.price > 0 && h.signal && h.signal !== "--" && h.signal !== "HOLD" && h.signal !== "MONITORING" && h.target && h.target !== "--") ? h.target : "--",
              sl: (h.price && h.price > 0 && h.signal && h.signal !== "--" && h.signal !== "HOLD" && h.signal !== "MONITORING" && h.sl && h.sl !== "--") ? h.sl : "--",
              trailing_sl: h.trailing_sl || null,
              candlestick_patterns: h.candlestick_patterns || null,
              derivatives: h.derivatives || null,
              camarilla_open_type: h.camarilla_open_type || null,
              event_risk: h.event_risk || null,
              sector_rs: h.sector_rs || null,
              liquidity_info: h.liquidity_info || null,
              overnight_risk: h.overnight_risk || null,
            };
          });

          const combinedList = [...watchlist];
          if (dematAutoSync) {
            for (const dh of holdingItems) {
              if (!combinedList.some(w => w.symbol.toUpperCase() === dh.symbol.toUpperCase())) {
                combinedList.push(dh);
              }
            }
          }

          const displayedWatchlist = dematAutoSync
            ? combinedList
            : combinedList.filter(item => !item.auto);

          if (displayedWatchlist.length === 0) {
            return (
              <div style={{
                background: C.bgCard, border: `1px solid ${C.border}`,
                borderRadius: 18, padding: "36px 20px", textAlign: "center",
                display: "flex", flexDirection: "column", alignItems: "center", gap: 12,
              }}>
                <div style={{
                  width: 52, height: 52, borderRadius: 16,
                  background: "rgba(249,115,22,0.1)", border: `1px solid ${C.borderCyan}`,
                  display: "flex", alignItems: "center", justifyContent: "center", fontSize: 24
                }}>
                  📌
                </div>
                <div>
                  <div style={{ fontSize: 15, fontWeight: 800, color: C.white }}>No Stocks in Watchlist</div>
                  <div style={{ fontSize: 11.5, color: C.gray1, marginTop: 4, lineHeight: 1.4, maxWidth: 300 }}>
                    {dematAutoSync
                      ? "Search and add any NSE/BSE stock symbol above to monitor high-impact catalysts and automated signals."
                      : "Demat auto-sync is paused. Add custom stocks above or enable auto-sync to view demat holdings."}
                  </div>
                </div>
              </div>
            );
          }

          return displayedWatchlist.map(item => {
            const chgStr = String(item.chg || "").trim();
            const isNegative = chgStr.startsWith("-") || item.isPositive === false;
            const isPos = !isNegative && Boolean(item.isPositive);
            return (
            <div key={item.id} style={{
              background: "linear-gradient(145deg, rgba(24,21,19,0.78) 0%, rgba(255,255,255,0.065) 100%)",
              border: `1px solid ${C.border}`,
              borderRadius: 16, padding: "14px 16px",
              display: "flex", flexDirection: "column", gap: 10,
              boxShadow: "0 4px 16px rgba(0,0,0,0.3)",
              transition: "all 0.2s ease"
            }}>
              {/* Top Symbol Row */}
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10, flex: 1, minWidth: 0 }}>
                  <div style={{
                    width: 38, height: 38, borderRadius: 11, flexShrink: 0,
                    background: item.price > 0 ? (isPos ? "rgba(16,185,129,0.12)" : "rgba(239,68,68,0.12)") : "rgba(255,255,255,0.04)",
                    border: `1.5px solid ${item.price > 0 ? (isPos ? "rgba(16,185,129,0.35)" : "rgba(239,68,68,0.35)") : C.border}`,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    fontSize: 11, fontWeight: 900, color: item.price > 0 ? (isPos ? C.emerald : C.rose) : C.gray2,
                  }}>
                    {item.symbol.replace(/\.(BO|NS)$/i, '').slice(0, 2)}
                  </div>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
                      <span style={{ fontSize: 14, fontWeight: 900, color: C.white }}>
                        {item.symbol.replace(/\.(BO|NS)$/i, '')}
                      </span>
                      <span style={{
                        fontSize: 10, fontWeight: 800,
                        color: (item.exchange === "BSE" || item.symbol.endsWith(".BO")) ? C.amber : C.cyan,
                        background: (item.exchange === "BSE" || item.symbol.endsWith(".BO")) ? "rgba(245,158,11,0.12)" : "rgba(249,115,22,0.12)",
                        border: `1px solid ${(item.exchange === "BSE" || item.symbol.endsWith(".BO")) ? "rgba(245,158,11,0.3)" : "rgba(249,115,22,0.3)"}`,
                        borderRadius: 4, padding: "1px 5px",
                      }}>
                        {item.exchange || (item.symbol.endsWith(".BO") ? "BSE" : "NSE")}
                      </span>
                      <span style={{
                        fontSize: 10, fontWeight: 700,
                        color: item.auto ? C.cyan : C.gray2,
                        background: item.auto ? "rgba(249,115,22,0.1)" : "rgba(255,255,255,0.05)",
                        borderRadius: 4, padding: "1px 5px", border: `1px solid ${item.auto ? "rgba(249,115,22,0.25)" : C.border}`
                      }}>
                        {item.auto ? "📊 Demat Auto-Sync" : "📌 Custom"}
                      </span>
                      {item.is_high_beta && (
                        <span style={{
                          fontSize: 10, fontWeight: 800,
                          color: C.amber,
                          background: "rgba(245,158,11,0.14)",
                          border: "1px solid rgba(245,158,11,0.35)",
                          borderRadius: 4, padding: "1px 5px",
                        }}>
                          ⚡ High Beta Buffer
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: 11, color: C.gray2, marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {item.name && !item.name.endsWith('.BO') ? item.name : item.symbol.replace(/\.(BO|NS)$/i, '')}
                    </div>
                  </div>
                </div>

                {/* Price & Change Pill with Realtime Tick Flash */}
                {(() => {
                  const flash = flashMap?.[item.symbol] || flashMap?.[item.fullSymbol];
                  const isFlashUp = flash === "up";
                  const isFlashDown = flash === "down";
                  return (
                    <div style={{
                      textAlign: "right",
                      padding: "4px 8px",
                      borderRadius: 8,
                      border: isFlashUp ? "1px solid rgba(16,185,129,0.7)" : (isFlashDown ? "1px solid rgba(239,68,68,0.7)" : "1px solid transparent"),
                      background: isFlashUp ? "rgba(16,185,129,0.18)" : (isFlashDown ? "rgba(239,68,68,0.18)" : "transparent"),
                      boxShadow: isFlashUp ? "0 0 12px rgba(16,185,129,0.35)" : (isFlashDown ? "0 0 12px rgba(239,68,68,0.35)" : "none"),
                      transition: "all 0.35s ease",
                    }}>
                      <div className="tabular-nums" style={{
                        fontSize: 14, fontWeight: 900,
                        color: isFlashUp ? C.emerald : (isFlashDown ? C.rose : C.white),
                        transition: "color 0.35s ease",
                      }}>
                        {item.price > 0 ? `₹${item.price.toLocaleString("en-IN", { minimumFractionDigits: 2 })}` : "--"}
                      </div>
                      <div style={{
                        fontSize: 10.5, fontWeight: 800,
                        color: item.price > 0 ? (isPos ? C.emerald : C.rose) : C.gray2,
                        display: "inline-flex", alignItems: "center", gap: 3, marginTop: 2
                      }}>
                        {item.price > 0 ? `${isPos ? "▲" : "▼"} ${item.chg}` : "--"}
                      </div>
                    </div>
                  );
                })()}
              </div>

              {/* Institutional & Beginner Microstructure Badges */}
              {item.price > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 4, marginBottom: 4 }}>
                  {item.candlestick_patterns?.pattern_label && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 700,
                      color: item.candlestick_patterns.primary_pattern?.includes("BULLISH") || item.candlestick_patterns.primary_pattern?.includes("HAMMER") ? C.emerald : item.candlestick_patterns.primary_pattern?.includes("BEARISH") || item.candlestick_patterns.primary_pattern?.includes("SHOOTING") ? C.rose : C.cyan,
                      background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.08)",
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      {viewMode === "simplified"
                        ? (item.candlestick_patterns.primary_pattern?.includes("BULLISH") || item.candlestick_patterns.primary_pattern?.includes("HAMMER")
                            ? "🟢 Buyers Stepping In"
                            : item.candlestick_patterns.primary_pattern?.includes("BEARISH") || item.candlestick_patterns.primary_pattern?.includes("SHOOTING")
                              ? "🔴 Sellers Pushing Down"
                              : `🕯️ ${item.candlestick_patterns.pattern_label}`)
                        : `🕯️ ${item.candlestick_patterns.pattern_label}`}
                    </span>
                  )}
                  {item.derivatives?.fo_oi_status && item.derivatives.fo_oi_status !== "CASH_EQUITY" && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 800,
                      color: item.derivatives.fo_oi_status === "LONG_BUILDUP" ? C.emerald : item.derivatives.fo_oi_status === "SHORT_BUILDUP" ? C.rose : C.cyan,
                      background: item.derivatives.fo_oi_status === "LONG_BUILDUP" ? "rgba(16,185,129,0.1)" : item.derivatives.fo_oi_status === "SHORT_BUILDUP" ? "rgba(244,63,94,0.1)" : "rgba(249,115,22,0.1)",
                      border: `1px solid ${item.derivatives.fo_oi_status === "LONG_BUILDUP" ? "rgba(16,185,129,0.25)" : item.derivatives.fo_oi_status === "SHORT_BUILDUP" ? "rgba(244,63,94,0.25)" : "rgba(249,115,22,0.25)"}`,
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      {viewMode === "simplified"
                        ? (item.derivatives.fo_oi_status === "LONG_BUILDUP" ? "🌊 Big Institutional Inflow" :
                           item.derivatives.fo_oi_status === "SHORT_BUILDUP" ? "🔻 Institutional Selling" :
                           item.derivatives.fo_oi_status === "SHORT_COVERING" ? "💨 Short Covering Surge" :
                           item.derivatives.fo_oi_status === "LONG_UNWINDING" ? "📉 Long Unwinding" :
                           `📊 ${item.derivatives.fo_oi_status.replace(/_/g, " ")}`)
                        : `📊 ${item.derivatives.fo_oi_status.replace(/_/g, " ")}`}
                    </span>
                  )}
                  {item.camarilla_open_type && item.camarilla_open_type !== "DATA_INSUFFICIENT" && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 700,
                      color: item.camarilla_open_type.includes("ABOVE_H4") ? "#a855f7" : item.camarilla_open_type.includes("BELOW_L4") ? C.rose : C.gray1,
                      background: "rgba(255,255,255,0.02)", border: "1px solid rgba(255,255,255,0.06)",
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      {viewMode === "simplified"
                        ? (item.camarilla_open_type.includes("ABOVE_H4") ? "⚡ Opening Breakout Push" :
                           item.camarilla_open_type.includes("BELOW_L4") ? "⚠️ Opening Breakdown Risk" :
                           `🌅 ${item.camarilla_open_type.replace(/_/g, " ")}`)
                        : `🌅 ${item.camarilla_open_type.replace(/_/g, " ")}`}
                    </span>
                  )}
                  {item.event_risk?.has_imminent_event_risk && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 800, color: C.amber,
                      background: "rgba(245,158,11,0.1)", border: "1px solid rgba(245,158,11,0.3)",
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      {viewMode === "simplified"
                        ? `🛡️ Earnings in ${item.event_risk.days_to_earnings}d (High Volatility)`
                        : `🛡️ Earnings in ${item.event_risk.days_to_earnings}d`}
                    </span>
                  )}
                  {item.sector_rs?.sector_rs_regime === "SECTOR_LEADER" && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 800, color: C.cyan,
                      background: "rgba(249,115,22,0.1)", border: "1px solid rgba(249,115,22,0.25)",
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      {viewMode === "simplified" ? "👑 Top Sector Leader" : "🚀 Leader"}
                    </span>
                  )}
                  {item.overnight_risk?.has_gap_risk && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 800, color: C.rose,
                      background: "rgba(239,68,68,0.12)", border: "1px solid rgba(239,68,68,0.35)",
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      ⚠️ {viewMode === "simplified"
                        ? `High Gap Risk (Est. -${item.overnight_risk.estimated_var_pct || 2.5}%)`
                        : `Overnight VaR (95%): -${item.overnight_risk.estimated_var_pct || 2.5}%`}
                    </span>
                  )}
                  {item.liquidity_info?.is_illiquid && (
                    <span style={{
                      fontSize: 9.5, fontWeight: 800, color: C.amber,
                      background: "rgba(245,158,11,0.12)", border: "1px solid rgba(245,158,11,0.35)",
                      borderRadius: 4, padding: "1px 5px"
                    }}>
                      💧 {viewMode === "simplified" ? "Thin Volume / Slippage Risk" : `Illiquid (₹${item.liquidity_info.turnover_cr || '<2'} Cr)`}
                    </span>
                  )}
                </div>
              )}

              {/* Bottom Action & Signal Ribbon */}
              <div style={{
                display: "flex", alignItems: "center", justifyContent: "space-between",
                paddingTop: 8, borderTop: `1px solid ${C.border}`, marginTop: 2
              }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  <SignalBadge signal={getDisplaySignal(item.signal)} type={item.signalType || "none"} />
                  <span style={{ fontSize: 10, color: C.gray2 }}>
                    {viewMode === "simplified" ? "Profit Goal: " : "Target: "}
                    <b style={{ color: item.target && item.target !== "--" ? (item.target === "CUT RISK" ? C.rose : C.emerald) : C.gray2 }}>
                      {item.target || "--"}
                    </b>
                  </span>
                  <span style={{ fontSize: 10, color: C.gray2 }}>
                    {viewMode === "simplified" ? "Safety Exit: " : "SL: "}
                    <b style={{ color: item.sl && item.sl !== "--" ? C.rose : C.gray2 }}>
                      {item.sl || "--"}
                    </b>
                  </span>
                  {item.price > 0 && item.signal && item.signal !== "--" && item.trailing_sl && item.target !== "CUT RISK" && !item.signal?.includes("STOP LOSS") && (
                    <span style={{ fontSize: 10, color: C.gray2 }}>
                      {viewMode === "simplified" ? "Profit Lock: " : "Trail: "}
                      <b style={{ color: C.cyan }}>{item.trailing_sl}</b>
                    </span>
                  )}
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  {(() => {
                    const isExitOrSell = item.signalType === "sell" || item.signalType === "danger" || item.signal?.includes("EXIT") || item.signal?.includes("STOP LOSS") || item.signal?.includes("DEFENSIVE TRIM") || item.signal?.includes("TRIM");
                    const isDisabled = !item.price || item.price <= 0;
                    return (
                      <button
                        disabled={isDisabled}
                        onClick={() => onOpenTradeModal({
                          symbol: item.symbol,
                          price: item.price,
                          type: isExitOrSell ? "SELL" : "BUY",
                          target: item.target && item.target !== "--" ? item.target : "--",
                          sl: item.sl && item.sl !== "--" ? item.sl : "--",
                          qty: 10,
                          isCircuitLocked: item.isCircuitLocked,
                          circuitLockType: item.circuitLockType
                        })}
                        style={{
                          background: isDisabled ? "rgba(255,255,255,0.04)" : (isExitOrSell ? "rgba(239,68,68,0.12)" : "rgba(16,185,129,0.12)"),
                          border: `1px solid ${isDisabled ? C.border : (isExitOrSell ? C.rose : C.emerald)}`,
                          borderRadius: 8, padding: "5px 10px",
                          fontSize: 11, fontWeight: 800,
                          color: isDisabled ? C.gray2 : (isExitOrSell ? C.rose : C.emerald),
                          cursor: isDisabled ? "not-allowed" : "pointer"
                        }}
                      >
                        ⚡ {isExitOrSell ? (item.signal?.includes("TRIM") ? (viewMode === "simplified" ? "Take Profit" : "Trim Order") : (viewMode === "simplified" ? "Safety Exit" : "Exit Order")) : (viewMode === "simplified" ? "Buy Stock" : "Trade Order")}
                      </button>
                    );
                  })()}

                  <button
                    onClick={() => removeTicker(item.id)}
                    title="Remove stock from watchlist"
                    style={{
                      background: "rgba(239,68,68,0.08)", border: "1px solid rgba(239,68,68,0.25)",
                      borderRadius: 8, width: 30, height: 30, color: C.rose, cursor: "pointer",
                      display: "flex", alignItems: "center", justifyContent: "center",
                      transition: "all 0.2s ease"
                    }}
                  >
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                      <path d="M3 6H5H21" stroke={C.rose} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      <path d="M8 6V4C8 3.46957 8.21071 2.96086 8.58579 2.58579C8.96086 2.21071 9.46957 2 10 2H14C14.5304 2 15.0391 2.21071 15.4142 2.58579C15.7893 2.96086 16 3.46957 16 4V6M19 6V20C19 20.5304 18.7893 21.0391 18.4142 21.4142C18.0391 21.7893 17.5304 22 17 22H7C6.46957 22 5.96086 21.7893 5.58579 21.4142C5.21071 21.0391 5 20.5304 5 20V6H19Z" stroke={C.rose} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </button>
                </div>
              </div>
            </div>
          );
        });
      })()}
      </div>

      {/* SEBI Mandatory Regulatory Compliance Banner */}
      <div style={{
        display: "flex",
        flexDirection: "column",
        gap: 6,
        padding: "14px 16px",
        background: "rgba(245,158,11,0.03)",
        border: "1px solid rgba(245,158,11,0.22)",
        borderRadius: 14,
        marginTop: 6
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ fontSize: 14 }}>⚠️</span>
          <span style={{ fontSize: 11, fontWeight: 900, color: C.amber, letterSpacing: "0.4px" }}>
            SEBI MANDATORY REGULATORY DISCLOSURE &amp; RISK WARNING
          </span>
        </div>
        <div style={{ fontSize: 10.2, color: C.gray2, lineHeight: 1.55 }}>
          StokVigil AI provides automated algorithmic decision-support tools and mathematical volatility analytics (Camarilla pivots, 1.5x ATR bands, derivatives open-interest metrics) solely for real-time portfolio surveillance. StokVigil AI is <b>NOT</b> a SEBI-registered Investment Adviser (IA) or Research Analyst (RA). These algorithmic markers, price targets, and stop-loss levels are mathematical simulations and do <b>NOT</b> constitute investment advice, financial planning, or a guarantee of returns. Trading in equities, derivatives (F&amp;O), and high-beta assets carries substantial risk of capital loss. Users must consult a certified SEBI-registered financial adviser before executing trades. Past performance is not indicative of future results.
        </div>
      </div>
    </div>
  );
}
