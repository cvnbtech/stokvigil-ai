"use client";

import React from "react";
import Link from "next/link";
import AuditLedgerView from "../../components/AuditLedgerView";
import { AmbientGlassBackdrop } from "../../components/ui/UiAtoms";

export default function TransparencyPage() {
  return (
    <div
      className="ambient-glass-scene"
      style={{
        minHeight: "100vh",
        position: "relative",
        color: "#FAF7F2",
        fontFamily: "Inter, system-ui, sans-serif",
        padding: "24px 20px 80px 20px",
      }}
    >
      <AmbientGlassBackdrop />
      <div style={{ maxWidth: 1100, margin: "0 auto", display: "flex", flexDirection: "column", gap: 24, position: "relative", zIndex: 1 }}>
        {/* Navigation Bar */}
        <div
          className="glass-pill"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            borderRadius: 999,
            padding: "10px 18px",
          }}
        >
          <Link href="/" style={{ display: "flex", alignItems: "center", gap: 10, textDecoration: "none" }}>
            <div
              style={{
                width: 38,
                height: 38,
                borderRadius: 999,
                background: "linear-gradient(135deg, #FACC15 0%, #F97316 100%)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 16,
                fontWeight: 900,
                color: "#0E0D0C",
              }}
            >
              SV
            </div>
            <div>
              <div style={{ fontSize: 16, fontWeight: 900, color: "#FAF7F2" }}>STOKVIGIL AI</div>
              <div style={{ fontSize: 10, color: "#FACC15", fontWeight: 700, letterSpacing: "0.08em" }}>
                TRANSPARENCY & AUDIT LEDGER
              </div>
            </div>
          </Link>

          <Link
            href="/"
            style={{
              background: "rgba(249, 115, 22, 0.14)",
              border: "1px solid rgba(249, 115, 22, 0.4)",
              color: "#FACC15",
              padding: "8px 16px",
              borderRadius: 999,
              fontSize: 12,
              fontWeight: 800,
              textDecoration: "none",
              display: "flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            ← Back to Terminal
          </Link>
        </div>

        {/* Reusable Audit Ledger View Component */}
        <AuditLedgerView />
      </div>
    </div>
  );
}
