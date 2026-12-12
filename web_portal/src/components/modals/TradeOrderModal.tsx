"use client";
import React from "react";
import { C } from "../ui/DesignTokens";
import { Btn } from "../ui/UiAtoms";

export interface TradeModalData {
  symbol: string;
  price: number;
  type: "BUY" | "SELL";
  target: string;
  sl: string;
  isCircuitLocked?: boolean;
  circuitLockType?: string | null;
}

interface TradeOrderModalProps {
  tradeData: TradeModalData;
  orderQty: number;
  setOrderQty: React.Dispatch<React.SetStateAction<number>>;
  orderType: "LIMIT" | "SL-L" | "MARKET";
  setOrderType: (t: "LIMIT" | "SL-L" | "MARKET") => void;
  limitPrice: string;
  setLimitPrice: (p: string) => void;
  targetPriceInput: string;
  setTargetPriceInput: (p: string) => void;
  stopLossPriceInput: string;
  setStopLossPriceInput: (p: string) => void;
  orderSending: boolean;
  orderSent: boolean;
  isPaperMode?: boolean;
  setIsPaperMode?: (p: boolean) => void;
  isDemoMode?: boolean;
  autoTrailSl?: boolean;
  setAutoTrailSl?: (a: boolean) => void;
  connectedBroker?: string;
  portfolioHeat?: any | null;
  onClose: () => void;
  onExecute: () => void;
}

export default function TradeOrderModal({
  tradeData,
  orderQty,
  setOrderQty,
  orderType,
  setOrderType,
  limitPrice,
  setLimitPrice,
  targetPriceInput,
  setTargetPriceInput,
  stopLossPriceInput,
  setStopLossPriceInput,
  orderSending,
  orderSent,
  isPaperMode = false,
  setIsPaperMode,
  isDemoMode = false,
  autoTrailSl = false,
  setAutoTrailSl,
  connectedBroker = "icici",
  portfolioHeat,
  onClose,
  onExecute,
}: TradeOrderModalProps) {
  const brokerLabel = isPaperMode
    ? "Practice Mode (₹2L)"
    : connectedBroker === "zerodha"
      ? "Zerodha Kite"
      : connectedBroker === "dhan"
        ? "Dhan HQ"
        : connectedBroker === "angelone"
          ? "Angel One"
          : "ICICI Breeze";
  return (
    <div style={{
      position: "fixed", inset: 0,
      background: "rgba(10,9,8,0.68)", backdropFilter: "blur(28px)", WebkitBackdropFilter: "blur(28px)",
      display: "flex", alignItems: "center", justifyContent: "center",
      padding: 20, zIndex: 60,
    }}>
      <div className="anim-fadeup glass-shell custom-scroll" style={{
        width: "100%", maxWidth: 400, maxHeight: "90dvh", overflowY: "auto",
        border: `1.5px solid ${tradeData.type === "BUY" ? "rgba(52,211,153,0.45)" : "rgba(251,113,133,0.45)"}`,
        borderRadius: 24, padding: 22,
      }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0, flex: 1 }}>
            <div style={{
              background: tradeData.type === "BUY" ? "rgba(16,185,129,0.2)" : "rgba(239,68,68,0.2)",
              color: tradeData.type === "BUY" ? C.emerald : C.rose,
              border: `1px solid ${tradeData.type === "BUY" ? C.emerald : C.rose}`,
              borderRadius: 10, padding: "4px 10px", fontSize: 12, fontWeight: 900, flexShrink: 0,
            }}>
              {tradeData.type} ORDER
            </div>
            <div style={{ fontSize: 16, fontWeight: 900, color: C.white, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{tradeData.symbol}</div>
          </div>
          <button onClick={onClose} style={{ background: "none", border: "none", color: C.gray1, fontSize: 18, cursor: "pointer", flexShrink: 0 }}>✕</button>
        </div>

        {orderSent ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{
              background: "rgba(16,185,129,0.12)", border: `1px solid rgba(16,185,129,0.4)`,
              borderRadius: 16, padding: 16, textAlign: "center",
            }}>
              <div style={{ fontSize: 28, marginBottom: 6 }}>🎉</div>
              <div style={{ fontSize: 14, fontWeight: 900, color: C.emerald }}>
                {isDemoMode ? "Demo Practice Preview Simulated" : `Order Executed via ${brokerLabel}!`}
              </div>
              <div style={{ fontSize: 11, color: C.gray1, marginTop: 4, lineHeight: 1.5 }}>
                {(() => {
                  const recPx =
                    (orderType === "LIMIT" || orderType === "SL-L") && limitPrice
                      ? parseFloat(limitPrice) || tradeData.price
                      : tradeData.price;
                  return (
                    <>
                      Placed <b>{tradeData.type}</b> ({orderType}) order for <b>{orderQty} shares</b> of {tradeData.symbol} at <b>{recPx > 0 ? `₹${recPx.toFixed(2)}` : "--"}</b> (Total: {recPx > 0 ? `₹${(orderQty * recPx).toLocaleString()}` : "--"}).
                    </>
                  );
                })()}
              </div>
              <div style={{ fontSize: 10, color: isDemoMode ? C.gold : C.cyan, fontWeight: 700, marginTop: 8 }}>
                {isDemoMode
                  ? "ℹ️ Sign-Up required for live broker/paper persistence & Telegram receipts"
                  : "📱 Order status persisted in OMS Ledger"}
              </div>
            </div>
            <Btn variant="primary" onClick={onClose}>
              Done
            </Btn>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {/* Execution Mode Toggle: Live Demat vs Paper Sandbox */}
            {setIsPaperMode && (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, background: "rgba(255,255,255,0.045)", padding: 4, borderRadius: 12, border: `1px solid ${C.border}` }}>
                <button
                  type="button"
                  onClick={() => setIsPaperMode(false)}
                  style={{
                    padding: "7px 8px", borderRadius: 8, border: "none", cursor: "pointer",
                    background: !isPaperMode ? "rgba(249,115,22,0.18)" : "transparent",
                    color: !isPaperMode ? C.cyan : C.gray2,
                    fontSize: 11, fontWeight: 800,
                  }}
                >
                  ⚡ Live Demat
                </button>
                <button
                  type="button"
                  onClick={() => setIsPaperMode(true)}
                  style={{
                    padding: "7px 8px", borderRadius: 8, border: "none", cursor: "pointer",
                    background: isPaperMode ? "rgba(250,204,21,0.22)" : "transparent",
                    color: isPaperMode ? "#c4b5fd" : C.gray2,
                    fontSize: 11, fontWeight: 800,
                  }}
                >
                  🧪 Practice Mode
                </button>
              </div>
            )}

            {/* Pre-Trade Circuit Band Validation Warning */}
            {tradeData.isCircuitLocked && (
              <div style={{
                background: "rgba(239,68,68,0.12)",
                border: "1.5px solid rgba(239,68,68,0.5)",
                borderRadius: 12,
                padding: "10px 12px",
                display: "flex",
                gap: 8,
                alignItems: "flex-start",
              }}>
                <span style={{ fontSize: 16 }}>🛑</span>
                <span style={{ fontSize: 10.5, color: C.rose, lineHeight: 1.4, fontWeight: 700 }}>
                  <b>Circuit Limit Freeze ({tradeData.circuitLockType?.replace("_", " ") || "CIRCUIT LOCKED"}):</b> This scrip is currently frozen at its daily price band. The exchange restricts {tradeData.type === "BUY" ? "buy" : "sell"} orders during circuit lock.
                </span>
              </div>
            )}

            {/* SEBI Intraday MIS Short Regulatory Warning */}
            {tradeData.type === "SELL" && (
              <div style={{
                background: "rgba(245,158,11,0.1)",
                border: "1px solid rgba(245,158,11,0.4)",
                borderRadius: 12,
                padding: "10px 12px",
                display: "flex",
                gap: 8,
                alignItems: "flex-start",
              }}>
                <span style={{ fontSize: 14 }}>⚠️</span>
                <span style={{ fontSize: 10.5, color: "#FCD34D", lineHeight: 1.4, fontWeight: 600 }}>
                  <b>SEBI MIS Notice:</b> If you do not hold this stock in your Demat account, this order will be routed as an intraday short margin trade and must be squared off before 03:15 PM IST to avoid auto-squareoff or exchange auction penalties.
                </span>
              </div>
            )}

            {/* Price & Order Type selector */}
            <div style={{ display: "flex", gap: 6 }}>
              {(["LIMIT", "SL-L", "MARKET"] as const).map(t => (
                <button
                  key={t}
                  onClick={() => setOrderType(t)}
                  style={{
                    flex: 1, padding: "9px 0", borderRadius: 10,
                    fontSize: 11, fontWeight: 800, cursor: "pointer",
                    background: orderType === t ? (t === "SL-L" ? "rgba(245,158,11,0.16)" : "rgba(249,115,22,0.16)") : "rgba(255,255,255,0.045)",
                    color: orderType === t ? (t === "SL-L" ? "#FBBF24" : C.cyan) : C.gray1,
                    border: `1.5px solid ${orderType === t ? (t === "SL-L" ? "#FBBF24" : C.cyan) : C.border}`,
                    transition: "all 0.2s ease",
                  }}
                >
                  {t === "SL-L" ? "STOP-LOSS LIMIT" : `${t} ORDER`}
                </button>
              ))}
            </div>

            {/* Order Type Explanation Cards & Custom Limit Input */}
            {orderType === "SL-L" ? (
              <div style={{ background: "rgba(255,255,255,0.045)", border: "1px solid rgba(245,158,11,0.4)", borderRadius: 14, padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <span style={{ fontSize: 10, color: "#FBBF24", textTransform: "uppercase", fontWeight: 800 }}>🛡️ Trigger Price (Stop-Loss ₹)</span>
                  <span style={{ fontSize: 10, color: C.gray2, fontWeight: 700 }}>Benchmark: {tradeData.sl || "--"}</span>
                </div>
                <input
                  type="number"
                  step="0.05"
                  value={stopLossPriceInput}
                  onChange={e => setStopLossPriceInput(e.target.value)}
                  placeholder={tradeData.sl ? tradeData.sl.replace(/[^0-9.]/g, "") : "Enter trigger price"}
                  style={{
                    background: "#141210", border: "1px solid rgba(245,158,11,0.4)", borderRadius: 10,
                    padding: "10px 14px", fontSize: 15, fontWeight: 800, color: "#FBBF24", outline: "none",
                    width: "100%", fontFamily: "Inter, sans-serif"
                  }}
                />
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 4 }}>
                  <span style={{ fontSize: 10, color: C.cyan, textTransform: "uppercase", fontWeight: 800 }}>Limit Price Cap (₹)</span>
                  <span style={{ fontSize: 10, color: C.gray2, fontWeight: 700 }}>LTP: {tradeData.price > 0 ? `₹${tradeData.price.toFixed(2)}` : "--"}</span>
                </div>
                <input
                  type="number"
                  step="0.05"
                  value={limitPrice}
                  onChange={e => setLimitPrice(e.target.value)}
                  placeholder={tradeData.price > 0 ? tradeData.price.toFixed(2) : "Enter limit price"}
                  style={{
                    background: "#141210", border: `1px solid ${C.borderCyan}`, borderRadius: 10,
                    padding: "10px 14px", fontSize: 15, fontWeight: 800, color: C.cyan, outline: "none",
                    width: "100%", fontFamily: "Inter, sans-serif"
                  }}
                />
                <div style={{ fontSize: 10, color: "#FCD34D", lineHeight: 1.45, background: "rgba(245,158,11,0.06)", borderRadius: 8, padding: 8, marginTop: 2 }}>
                  ⚖️ <b>SEBI Mandatory SL-Limit:</b> When market crosses Trigger Price, order activates strictly with Limit Price barrier to eliminate freak-trade execution slippage.
                </div>
                {setAutoTrailSl && (
                  <label style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 4, cursor: "pointer", background: "rgba(249,115,22,0.08)", borderRadius: 8, padding: "7px 10px", border: `1px solid ${autoTrailSl ? C.borderCyan : C.border}` }}>
                    <span style={{ fontSize: 10.5, fontWeight: 800, color: autoTrailSl ? C.cyan : C.gray1 }}>
                      🛡️ Auto-Trail Stop-Loss (Volatility-Based)
                    </span>
                    <input
                      type="checkbox"
                      checked={autoTrailSl}
                      onChange={(e) => setAutoTrailSl(e.target.checked)}
                    />
                  </label>
                )}
              </div>
            ) : orderType === "LIMIT" ? (
              <div style={{ background: "rgba(255,255,255,0.045)", border: `1px solid ${C.borderCyan}`, borderRadius: 14, padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <span style={{ fontSize: 10, color: C.cyan, textTransform: "uppercase", fontWeight: 800 }}>Custom Limit Price (₹)</span>
                  <span style={{ fontSize: 10, color: C.gray2, fontWeight: 700 }}>LTP: {tradeData.price > 0 ? `₹${tradeData.price.toFixed(2)}` : "--"}</span>
                </div>
                <input
                  type="number"
                  step="0.05"
                  value={limitPrice}
                  onChange={e => setLimitPrice(e.target.value)}
                  placeholder={tradeData.price > 0 ? tradeData.price.toFixed(2) : "Enter limit price"}
                  style={{
                    background: "#141210", border: `1px solid ${C.borderCyan}`, borderRadius: 10,
                    padding: "10px 14px", fontSize: 16, fontWeight: 800, color: C.cyan, outline: "none",
                    width: "100%", fontFamily: "Inter, sans-serif"
                  }}
                />
                <div style={{ fontSize: 10.5, color: C.gray1, lineHeight: 1.45, background: "rgba(249,115,22,0.06)", borderRadius: 8, padding: 8, marginTop: 2 }}>
                  💡 <b>What is a Limit Order?</b> Sets the maximum price ({limitPrice ? `₹${limitPrice}` : (tradeData.price > 0 ? `₹${tradeData.price.toFixed(2)}` : "--")}) you are willing to pay. Triggers <b>only if market price reaches or drops below</b> your limit.
                </div>
              </div>
            ) : (
              <div style={{ background: "rgba(249,115,22,0.06)", border: `1px dashed ${C.borderCyan}`, borderRadius: 12, padding: "10px 12px" }}>
                <div style={{ fontSize: 11, fontWeight: 800, color: C.cyan, marginBottom: 2 }}>⚡ What is a Market Order?</div>
                <div style={{ fontSize: 10.5, color: C.gray1, lineHeight: 1.45 }}>
                  Executes immediately at the best available current market price (LTP: <b>{tradeData.price > 0 ? `₹${tradeData.price.toFixed(2)}` : "--"}</b>). Guarantees instant execution.
                </div>
              </div>
            )}

            {/* 1% Capital Risk Position Sizer (Default ₹2,000 risk budget) */}
            {(() => {
              const execPrice = orderType === "LIMIT" && limitPrice ? parseFloat(limitPrice) || tradeData.price : tradeData.price;
              const parsedSl = parseFloat(stopLossPriceInput) || (tradeData.sl ? parseFloat(tradeData.sl.replace(/[^0-9.]/g, "")) : 0);
              const effectiveSl = parsedSl > 0 ? parsedSl : (tradeData.type === "BUY" ? execPrice * 0.98 : execPrice * 1.02);
              const riskPerShare = Math.max(0.5, Math.abs(execPrice - effectiveSl));
              const safePositionQty = execPrice > 0 ? Math.max(1, Math.floor(2000.0 / riskPerShare)) : 1;
              const capitalAtRisk = Math.round(safePositionQty * riskPerShare);

              if (execPrice <= 0) return null;

              return (
                <div style={{
                  background: "rgba(16,185,129,0.06)",
                  border: "1px dashed rgba(16,185,129,0.4)",
                  borderRadius: 12,
                  padding: "10px 12px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8
                }}>
                  <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                    <div style={{ fontSize: 10, fontWeight: 800, color: C.emerald, textTransform: "uppercase" }}>
                      🛡️ 1% Capital Risk Rule
                    </div>
                    <div style={{ fontSize: 10, color: C.gray1 }}>
                      Max Risk: <b>₹{capitalAtRisk.toLocaleString("en-IN")}</b> (at ₹{effectiveSl.toFixed(2)} SL)
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.preventDefault();
                      setOrderQty(safePositionQty);
                    }}
                    style={{
                      background: "rgba(16,185,129,0.15)",
                      border: "1px solid rgba(16,185,129,0.6)",
                      color: C.emerald,
                      borderRadius: 8,
                      padding: "5px 10px",
                      fontSize: 10.5,
                      fontWeight: 800,
                      cursor: "pointer",
                      whiteSpace: "nowrap"
                    }}
                  >
                    ⚡ Apply Safe: {safePositionQty} Qty
                  </button>
                </div>
              );
            })()}

            {/* Quantity Stepper & Manual Input Control */}
            <div style={{ background: "rgba(255,255,255,0.045)", border: `1px solid ${C.border}`, borderRadius: 14, padding: 14 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
                <span style={{ fontSize: 10, color: C.gray2, textTransform: "uppercase", fontWeight: 700, letterSpacing: "0.05em" }}>Quantity (Shares)</span>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 8, width: "100%" }}>
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    setOrderQty(prev => Math.max(1, prev - 1));
                  }}
                  style={{
                    width: 40, height: 40, flexShrink: 0, borderRadius: 10,
                    background: "rgba(249,115,22,0.1)", border: `1.5px solid ${C.borderCyan}`,
                    color: C.cyan, fontSize: 22, fontWeight: 900, cursor: "pointer",
                    display: "flex", alignItems: "center", justifyContent: "center",
                    lineHeight: 1, padding: 0
                  }}
                >-</button>

                <input
                  type="number"
                  min="1"
                  value={orderQty}
                  onChange={e => {
                    const val = parseInt(e.target.value, 10);
                    setOrderQty(isNaN(val) ? 1 : Math.max(1, val));
                  }}
                  style={{
                    flex: 1, minWidth: 0, textAlign: "center", background: "#141210",
                    border: `1.5px solid ${C.borderCyan}`, borderRadius: 10,
                    padding: "8px 0", color: C.white, fontSize: 22, fontWeight: 900, outline: "none",
                    fontFamily: "Inter, sans-serif"
                  }}
                />

                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    setOrderQty(prev => prev + 1);
                  }}
                  style={{
                    width: 40, height: 40, flexShrink: 0, borderRadius: 10,
                    background: "rgba(249,115,22,0.1)", border: `1.5px solid ${C.borderCyan}`,
                    color: C.cyan, fontSize: 22, fontWeight: 900, cursor: "pointer",
                    display: "flex", alignItems: "center", justifyContent: "center",
                    lineHeight: 1, padding: 0
                  }}
                >+</button>
              </div>
            </div>

            {/* Financial Breakdown & Bracket Order Parameters */}
            <div style={{ background: "rgba(255,255,255,0.045)", border: `1px solid ${C.border}`, borderRadius: 14, padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5 }}>
                <span style={{ color: C.gray1 }}>Execution Price:</span>
                <span style={{ fontWeight: 800, color: C.white }}>₹{orderType === "LIMIT" && limitPrice ? parseFloat(limitPrice).toFixed(2) : tradeData.price.toFixed(2)}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5 }}>
                <span style={{ color: C.gray1 }}>Total Order Value:</span>
                <span style={{ fontWeight: 900, color: C.cyan }}>₹{(orderQty * (orderType === "LIMIT" && limitPrice ? parseFloat(limitPrice) || tradeData.price : tradeData.price)).toLocaleString("en-IN", { maximumFractionDigits: 2 })}</span>
              </div>

              <div style={{ height: 1, background: C.border }} />

              {/* Bracket Order (Target & Stop Loss Input) */}
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ fontSize: 10, color: C.gray2, textTransform: "uppercase", fontWeight: 800, letterSpacing: "0.05em" }}>
                  🛡️ Auto Risk Management (Bracket Order)
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  {/* Target Input */}
                  <div style={{ background: "rgba(16,185,129,0.06)", border: "1px solid rgba(16,185,129,0.3)", borderRadius: 10, padding: 8 }}>
                    <div style={{ fontSize: 9.5, color: C.emerald, textTransform: "uppercase", fontWeight: 800, marginBottom: 4 }}>🎯 Target (₹)</div>
                    <input
                      type="number"
                      value={targetPriceInput}
                      onChange={e => setTargetPriceInput(e.target.value)}
                      placeholder="Optional"
                      style={{
                        background: "#141210", border: "1px solid rgba(16,185,129,0.4)", borderRadius: 6,
                        padding: "4px 8px", fontSize: 13, fontWeight: 800, color: C.emerald, outline: "none",
                        width: "100%", fontFamily: "Inter, sans-serif"
                      }}
                    />
                  </div>

                  {/* Stop Loss Input */}
                  <div style={{ background: "rgba(239,68,68,0.06)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 10, padding: 8 }}>
                    <div style={{ fontSize: 9.5, color: C.rose, textTransform: "uppercase", fontWeight: 800, marginBottom: 4 }}>🛡️ Stop Loss (₹)</div>
                    <input
                      type="number"
                      value={stopLossPriceInput}
                      onChange={e => setStopLossPriceInput(e.target.value)}
                      placeholder="Optional"
                      style={{
                        background: "#141210", border: "1px solid rgba(239,68,68,0.4)", borderRadius: 6,
                        padding: "4px 8px", fontSize: 13, fontWeight: 800, color: C.rose, outline: "none",
                        width: "100%", fontFamily: "Inter, sans-serif"
                      }}
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Submit CTA */}
            {(() => {
              const isCircuitBlocked = Boolean(
                tradeData.isCircuitLocked && (
                  (tradeData.type === "BUY" && tradeData.circuitLockType === "UPPER_CIRCUIT") ||
                  (tradeData.type === "SELL" && tradeData.circuitLockType === "LOWER_CIRCUIT")
                )
              );
              const isInvalidLimit = orderType === "LIMIT" && (!limitPrice || parseFloat(limitPrice) <= 0);
              const parsedSllTrig = parseFloat(stopLossPriceInput);
              const parsedSllLimit = parseFloat(limitPrice);
              const isInvalidSll =
                orderType === "SL-L" &&
                (
                  !(parsedSllTrig > 0) ||
                  !(parsedSllLimit > 0) ||
                  (tradeData.type === "SELL" && parsedSllTrig < parsedSllLimit) ||
                  (tradeData.type === "BUY" && parsedSllTrig > parsedSllLimit)
                );
              const isBtnDisabled = orderSending || isInvalidLimit || isInvalidSll || isCircuitBlocked;

              return (
                <Btn
                  variant={tradeData.type === "BUY" ? "primary" : "danger"}
                  onClick={onExecute}
                  disabled={isBtnDisabled}
                >
                  {isCircuitBlocked
                    ? `⚠️ ${tradeData.circuitLockType?.replace("_", " ")} Active (Order Blocked)`
                    : isInvalidLimit
                    ? "⚠️ Enter a Valid Limit Price"
                    : isInvalidSll
                    ? (tradeData.type === "SELL"
                        ? "⚠️ SELL SL-L requires Trigger ≥ Limit Price"
                        : "⚠️ BUY SL-L requires Trigger ≤ Limit Price")
                    : orderSending
                    ? (isPaperMode ? "🧪 Simulating Paper Fill…" : "⚡ Sending Order to Broker…")
                    : (isPaperMode ? "🧪 Execute Paper Sandbox Order →" : "⚡ Confirm & Send Live Order →")}
                </Btn>
              );
            })()}
          </div>
        )}
      </div>
    </div>
  );
}
