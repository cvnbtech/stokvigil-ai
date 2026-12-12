"use client";
import React, { useEffect, useState } from "react";
import { C, BACKEND_URL } from "./DesignTokens";

interface DepthLevel {
  price: number;
  quantity: number;
  orders?: number;
}

interface DepthLadderProps {
  symbol: string;
  exchange?: string;
  authHeaders?: Record<string, string>;
  onSelectPrice?: (price: number, side: "BUY" | "SELL") => void;
}

export default function DepthLadder({
  symbol,
  exchange = "NSE",
  authHeaders,
  onSelectPrice,
}: DepthLadderProps) {
  const [bids, setBids] = useState<DepthLevel[]>([]);
  const [asks, setAsks] = useState<DepthLevel[]>([]);
  const [spreadPct, setSpreadPct] = useState<number | null>(null);
  const [depthSource, setDepthSource] = useState<string>("");
  const [statusMsg, setStatusMsg] = useState<string>("Loading L1/L2 depth...");

  const cleanSym = (symbol || "").replace(/\.(NS|BO)$/i, "").trim().toUpperCase();

  useEffect(() => {
    if (!cleanSym) return;
    let alive = true;
    const base = (BACKEND_URL || "").replace(/\/+$/, "");

    const fetchDepth = async () => {
      try {
        const res = await fetch(
          `${base}/api/stocks/${encodeURIComponent(cleanSym)}/depth?exchange=${encodeURIComponent(exchange)}`,
          authHeaders ? { headers: authHeaders } : undefined
        );
        if (!res.ok) {
          if (alive) setStatusMsg("Live L1/L2 depth unavailable.");
          return;
        }
        const d = await res.json();
        if (!alive) return;
        if (d.status === "success") {
          setBids(Array.isArray(d.bids) ? d.bids : []);
          setAsks(Array.isArray(d.asks) ? d.asks : []);
          setSpreadPct(typeof d.bid_ask_spread_pct === "number" ? d.bid_ask_spread_pct : null);
          setDepthSource(d.depth_source || "BROKER_L2");
          setStatusMsg("");
        } else {
          setBids([]);
          setAsks([]);
          setStatusMsg(d.message || "Connect broker session for live L1/L2 order book depth.");
        }
      } catch {
        if (alive) setStatusMsg("Depth feed offline.");
      }
    };

    fetchDepth();
    const timer = setInterval(fetchDepth, 8000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [cleanSym, exchange]);

  const maxQty = Math.max(
    1,
    ...bids.map((b) => Number(b.quantity || 0)),
    ...asks.map((a) => Number(a.quantity || 0))
  );
  const rows = Math.max(bids.length, asks.length);

  return (
    <div className="glass-card" style={{ borderRadius: 16, padding: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <span style={{ fontSize: 9.5, fontWeight: 900, color: C.gold, letterSpacing: "0.05em" }}>
          L2 MARKET DEPTH {depthSource ? `(${depthSource})` : ""}
        </span>
        {spreadPct !== null && (
          <span style={{ fontSize: 9.5, fontWeight: 800, color: spreadPct > 0.4 ? C.rose : C.emerald }}>
            Spread {spreadPct.toFixed(2)}%
          </span>
        )}
      </div>

      {rows === 0 ? (
        <div style={{ fontSize: 10, color: C.gray2, padding: "4px 0" }}>
          {statusMsg}
        </div>
      ) : (
        <div className="tabular-nums" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", fontSize: 10, color: C.gray2, fontWeight: 800 }}>
            <span>BID QTY</span>
            <span style={{ textAlign: "right", paddingRight: 6 }}>BID ₹</span>
            <span style={{ paddingLeft: 6 }}>ASK ₹</span>
            <span style={{ textAlign: "right" }}>ASK QTY</span>
          </div>
          {Array.from({ length: rows }).map((_, i) => {
            const b = bids[i];
            const a = asks[i];
            const bPct = b ? Math.min(100, (b.quantity / maxQty) * 100) : 0;
            const aPct = a ? Math.min(100, (a.quantity / maxQty) * 100) : 0;
            return (
              <div
                key={`dom-${i}`}
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
                  fontSize: 10.5,
                  fontWeight: 700,
                  alignItems: "center",
                  padding: "2px 0",
                }}
              >
                <span style={{ color: C.emerald, background: `linear-gradient(90deg, rgba(16,185,129,0.16) ${bPct}%, transparent ${bPct}%)`, paddingLeft: 4, borderRadius: 3 }}>
                  {b ? b.quantity.toLocaleString("en-IN") : "--"}
                </span>
                <span
                  onClick={() => b && onSelectPrice?.(b.price, "BUY")}
                  style={{ textAlign: "right", paddingRight: 6, color: C.emerald, cursor: b && onSelectPrice ? "pointer" : "default" }}
                >
                  {b ? `₹${b.price.toFixed(2)}` : "--"}
                </span>
                <span
                  onClick={() => a && onSelectPrice?.(a.price, "SELL")}
                  style={{ paddingLeft: 6, color: C.rose, cursor: a && onSelectPrice ? "pointer" : "default" }}
                >
                  {a ? `₹${a.price.toFixed(2)}` : "--"}
                </span>
                <span style={{ textAlign: "right", color: C.rose, background: `linear-gradient(270deg, rgba(239,68,68,0.16) ${aPct}%, transparent ${aPct}%)`, paddingRight: 4, borderRadius: 3 }}>
                  {a ? a.quantity.toLocaleString("en-IN") : "--"}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
