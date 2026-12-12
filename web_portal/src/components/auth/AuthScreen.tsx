"use client";
import React from "react";
import { C } from "../ui/DesignTokens";
import {
  TradingAILogo,
  Input,
  Btn,
  Divider,
  TncModal,
  AmbientGlassBackdrop,
  VisibilityOutlinedIcon,
  VisibilityOffOutlinedIcon,
} from "../ui/UiAtoms";

interface AuthScreenProps {
  authTab: "signin" | "signup";
  setAuthTab: (tab: "signin" | "signup") => void;
  doGoogleOAuth: () => void;
  name: string;
  setName: (v: string) => void;
  email: string;
  setEmail: (v: string) => void;
  password: string;
  setPassword: (v: string) => void;
  showAuthPassword: boolean;
  setShowAuthPassword: React.Dispatch<React.SetStateAction<boolean>>;
  setShowForgotModal: (show: boolean) => void;
  tncAccepted: boolean;
  setTncAccepted: (accepted: boolean) => void;
  showTnc: boolean;
  setShowTnc: (show: boolean) => void;
  authError: string | null;
  authSuccess: string | null;
  doAuth: () => void;
  loading: boolean;
  onTryDemo?: () => void;
}

const SHOWCASE_PILLARS = [
  {
    icon: "📐",
    title: "4-Pillar Quant & 12 Hard Vetoes",
    desc: "Camarilla H1–H5 / L1–L5, VWAP ±2σ, Wyckoff CLQ & 11:30–13:30 IST Lunch-Hour Trap Blocker.",
    accent: C.cyan,
  },
  {
    icon: "🛡️",
    title: "Asymmetric Demat Capital Guard",
    desc: "5-State portfolio defense, SL-L OCO brackets (SL-M banned), and 1D 95% Overnight VaR.",
    accent: C.emerald,
  },
  {
    icon: "⚡",
    title: "₹2,00,000 Sandbox & Multi-Broker",
    desc: "Zero-risk paper desk or 1-tap session sync across ICICI Breeze, Dhan HQ, Angel One & Zerodha.",
    accent: C.gold,
  },
];

export default function AuthScreen({
  authTab,
  setAuthTab,
  doGoogleOAuth,
  name,
  setName,
  email,
  setEmail,
  password,
  setPassword,
  showAuthPassword,
  setShowAuthPassword,
  setShowForgotModal,
  tncAccepted,
  setTncAccepted,
  showTnc,
  setShowTnc,
  authError,
  authSuccess,
  doAuth,
  loading,
  onTryDemo,
}: AuthScreenProps) {
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !loading && tncAccepted) {
      doAuth();
    }
  };

  return (
    <div
      className="ambient-glass-scene custom-scroll"
      style={{
        minHeight: "100dvh",
        position: "relative",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "24px 16px",
        overflowY: "auto",
      }}
    >
      <AmbientGlassBackdrop />

      <div
        className="glass-shell anim-fadeup"
        style={{
          width: "100%",
          maxWidth: 980,
          borderRadius: 30,
          position: "relative",
          zIndex: 1,
          padding: "28px 26px",
        }}
      >
        <div className="auth-split-grid">
          {/* LEFT SHOWCASE COLUMN (Desktop >= 960px) */}
          <div
            className="auth-showcase"
            style={{
              display: "flex",
              flexDirection: "column",
              gap: 20,
              padding: "8px 8px 8px 4px",
              minWidth: 0,
            }}
          >
            {/* Status Pill */}
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "5px 12px",
                  borderRadius: 999,
                  background: "rgba(52, 211, 153, 0.12)",
                  border: "1px solid rgba(52, 211, 153, 0.35)",
                  fontSize: 10.5,
                  fontWeight: 800,
                  color: C.emerald,
                  letterSpacing: "0.05em",
                }}
              >
                <span
                  style={{
                    width: 6,
                    height: 6,
                    borderRadius: "50%",
                    background: C.emerald,
                    boxShadow: "0 0 8px #34D399",
                  }}
                />
                NSE · BSE · NFO SURVEILLANCE DESK
              </span>
              <span
                className="glass-card"
                style={{
                  padding: "5px 10px",
                  borderRadius: 999,
                  fontSize: 10.5,
                  fontWeight: 700,
                  color: C.gold,
                }}
              >
                SEBI Non-Advisory Engine
              </span>
            </div>

            {/* Editorial Headline */}
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <TradingAILogo size={46} />
                <div style={{ fontSize: 28, fontWeight: 900, color: C.white, letterSpacing: "-0.6px" }}>
                  StokVigil{" "}
                  <span
                    style={{
                      background: `linear-gradient(135deg, ${C.gold}, ${C.cyan})`,
                      WebkitBackgroundClip: "text",
                      WebkitTextFillColor: "transparent",
                    }}
                  >
                    AI
                  </span>
                </div>
              </div>
              <h1
                style={{
                  fontSize: 30,
                  fontWeight: 900,
                  lineHeight: 1.15,
                  letterSpacing: "-0.025em",
                  color: C.white,
                  marginTop: 4,
                }}
              >
                Institutional Math.{" "}
                <span
                  style={{
                    background: `linear-gradient(135deg, ${C.gold} 0%, ${C.cyan} 100%)`,
                    WebkitBackgroundClip: "text",
                    WebkitTextFillColor: "transparent",
                  }}
                >
                  Zero Speculative Tips.
                </span>
              </h1>
              <p style={{ fontSize: 13, lineHeight: 1.55, color: C.gray1, maxWidth: 440 }}>
                Transform your watchlist and Demat holdings into a disciplined quantitative desk powered by
                deterministic order-flow math and automated capital defense.
              </p>
            </div>

            {/* 3 Feature Cards */}
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {SHOWCASE_PILLARS.map((item) => (
                <div
                  key={item.title}
                  className="glass-card"
                  style={{
                    borderRadius: 16,
                    padding: "12px 14px",
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 12,
                  }}
                >
                  <div
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: 10,
                      flexShrink: 0,
                      background: "rgba(255, 248, 238, 0.08)",
                      border: `1px solid ${C.border}`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: 16,
                    }}
                  >
                    {item.icon}
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 12.5, fontWeight: 800, color: item.accent }}>
                      {item.title}
                    </div>
                    <div style={{ fontSize: 11.5, color: C.gray1, lineHeight: 1.45, marginTop: 2 }}>
                      {item.desc}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Bottom Broker Strip */}
            <div style={{ fontSize: 11, color: C.gray2, fontWeight: 600, paddingTop: 2 }}>
              Direct Session Sync:{" "}
              <span style={{ color: C.white, fontWeight: 700 }}>
                ICICI Breeze · Dhan HQ · Angel One · Zerodha Kite
              </span>
            </div>
          </div>

          {/* RIGHT AUTHENTICATION CARD */}
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              gap: 16,
              minWidth: 0,
              width: "100%",
              maxWidth: 430,
              margin: "0 auto",
            }}
          >
            {/* Mobile-only Brand Header */}
            <div
              className="lg:hidden"
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 8,
                marginBottom: 2,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <TradingAILogo size={40} />
                <div style={{ fontSize: 24, fontWeight: 900, color: C.white, letterSpacing: "-0.5px" }}>
                  StokVigil{" "}
                  <span
                    style={{
                      background: `linear-gradient(135deg, ${C.gold}, ${C.cyan})`,
                      WebkitBackgroundClip: "text",
                      WebkitTextFillColor: "transparent",
                    }}
                  >
                    AI
                  </span>
                </div>
              </div>
              <div style={{ fontSize: 11.5, color: C.gold, fontWeight: 800, textAlign: "center" }}>
                Quantitative Signals &amp; Risk Guard for NSE/BSE
              </div>
            </div>

            <div
              onKeyDown={handleKeyDown}
              className="glass-card"
              style={{
                borderRadius: 24,
                padding: "22px 20px",
                display: "flex",
                flexDirection: "column",
                gap: 15,
              }}
            >
              {/* Header */}
              <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                <div style={{ fontSize: 17, fontWeight: 900, color: C.white }}>
                  {authTab === "signin" ? "Welcome back, Trader" : "Create your Desk Account"}
                </div>
                <div style={{ fontSize: 11.5, color: C.gray2 }}>
                  {authTab === "signin"
                    ? "Sign in to access live confluence, OMS & paper sandbox."
                    : "Start with ₹2,00,000 virtual capital or connect your Demat."}
                </div>
              </div>

              {/* Mode Toggle */}
              <div
                style={{
                  display: "flex",
                  background: "rgba(14,13,12,0.72)",
                  borderRadius: 999,
                  padding: 4,
                  border: `1px solid ${C.border}`,
                }}
              >
                {(["signin", "signup"] as const).map((t) => {
                  const active = authTab === t;
                  return (
                    <button
                      type="button"
                      key={t}
                      onClick={() => setAuthTab(t)}
                      style={{
                        flex: 1,
                        padding: "9px 0",
                        borderRadius: 999,
                        border: "none",
                        cursor: "pointer",
                        fontSize: 12,
                        fontWeight: 900,
                        background: active ? C.heroGradient : "transparent",
                        color: active ? C.inkDark : C.gray1,
                        boxShadow: active ? `0 4px 14px ${C.amberGlow}` : "none",
                        transition: "all 0.2s cubic-bezier(0.16,1,0.3,1)",
                      }}
                    >
                      {t === "signin" ? "Sign In" : "Create Account"}
                    </button>
                  );
                })}
              </div>

              {/* Google OAuth Button */}
              <button
                type="button"
                onClick={doGoogleOAuth}
                style={{
                  width: "100%",
                  background: "#FAF7F2",
                  borderRadius: 14,
                  padding: "11px 16px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: 10,
                  border: "1px solid rgba(255,255,255,0.6)",
                  cursor: "pointer",
                  fontWeight: 800,
                  fontSize: 13,
                  color: "#141210",
                  boxShadow: "0 4px 16px rgba(0,0,0,0.35)",
                  transition: "transform 0.15s ease",
                }}
              >
                <svg width="18" height="18" viewBox="0 0 24 24">
                  <path
                    fill="#4285F4"
                    d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                  />
                  <path
                    fill="#34A853"
                    d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                  />
                  <path
                    fill="#EA4335"
                    d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                  />
                </svg>
                Continue with Google
              </button>

              <Divider label="or continue with email" />

              {/* Form Inputs */}
              {authTab === "signup" && (
                <Input label="Full Name" value={name} onChange={setName} placeholder="e.g. Aravind Rao" />
              )}
              <Input
                label="Email Address"
                type="email"
                value={email}
                onChange={setEmail}
                placeholder="trader@domain.com"
              />
              <Input
                label="Password"
                type={showAuthPassword ? "text" : "password"}
                value={password}
                onChange={setPassword}
                placeholder="••••••••"
                rightAction={
                  <button
                    type="button"
                    onClick={() => setShowAuthPassword((v) => !v)}
                    style={{
                      background: "none",
                      border: "none",
                      color: C.cyan,
                      fontSize: 10.5,
                      fontWeight: 800,
                      cursor: "pointer",
                      display: "flex",
                      alignItems: "center",
                      gap: 4,
                      padding: 0,
                    }}
                  >
                    {showAuthPassword ? (
                      <VisibilityOffOutlinedIcon size={14} color={C.cyan} />
                    ) : (
                      <VisibilityOutlinedIcon size={14} color={C.cyan} />
                    )}
                    <span>{showAuthPassword ? "Hide" : "Show"}</span>
                  </button>
                }
              />

              {authTab === "signin" && (
                <div style={{ display: "flex", justifyContent: "flex-end", marginTop: -4 }}>
                  <button
                    type="button"
                    onClick={() => setShowForgotModal(true)}
                    style={{
                      background: "none",
                      border: "none",
                      color: C.cyan,
                      fontSize: 11.5,
                      fontWeight: 700,
                      cursor: "pointer",
                      padding: 0,
                    }}
                  >
                    Forgot Password?
                  </button>
                </div>
              )}

              {/* Terms & Conditions Consent Box */}
              <div
                onClick={() => {
                  if (!tncAccepted) {
                    setShowTnc(true);
                  }
                }}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 12,
                  padding: "11px 13px",
                  background: tncAccepted ? "rgba(52,211,153,0.10)" : "rgba(249,115,22,0.08)",
                  border: `1.5px solid ${tncAccepted ? "rgba(52,211,153,0.38)" : C.borderCyan}`,
                  borderRadius: 14,
                  cursor: tncAccepted ? "default" : "pointer",
                  transition: "all 0.2s cubic-bezier(0.16,1,0.3,1)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                  <div
                    style={{
                      width: 22,
                      height: 22,
                      borderRadius: 7,
                      border: tncAccepted ? `2px solid ${C.emerald}` : `2px solid ${C.cyan}`,
                      background: tncAccepted ? C.emerald : "transparent",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      color: tncAccepted ? C.inkDark : "transparent",
                      fontWeight: 900,
                      fontSize: 13,
                      boxShadow: tncAccepted
                        ? "0 0 10px rgba(52,211,153,0.4)"
                        : "0 0 8px rgba(249,115,22,0.22)",
                      flexShrink: 0,
                      transition: "all 0.2s ease",
                    }}
                  >
                    ✓
                  </div>

                  <div style={{ fontSize: 11.5, color: C.white, fontWeight: 600, lineHeight: 1.35 }}>
                    {tncAccepted ? (
                      <span style={{ color: C.emerald, fontWeight: 700 }}>
                        I have read and accepted the{" "}
                        <span
                          onClick={(e) => {
                            e.stopPropagation();
                            setShowTnc(true);
                          }}
                          style={{ textDecoration: "underline", cursor: "pointer" }}
                        >
                          Terms &amp; Conditions
                        </span>
                      </span>
                    ) : (
                      <span>
                        I agree to the{" "}
                        <span
                          onClick={(e) => {
                            e.stopPropagation();
                            setShowTnc(true);
                          }}
                          style={{ color: C.cyan, textDecoration: "underline", fontWeight: 800, cursor: "pointer" }}
                        >
                          Terms &amp; Conditions
                        </span>
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Error and Success Feedback */}
              {authError && (
                <div
                  style={{
                    background: "rgba(251,113,133,0.12)",
                    border: "1px solid rgba(251,113,133,0.38)",
                    borderRadius: 12,
                    padding: "10px 14px",
                    color: C.rose,
                    fontSize: 12,
                    fontWeight: 700,
                    lineHeight: 1.4,
                  }}
                >
                  ⚠️ {authError}
                </div>
              )}
              {authSuccess && (
                <div
                  style={{
                    background: "rgba(52,211,153,0.12)",
                    border: "1px solid rgba(52,211,153,0.38)",
                    borderRadius: 12,
                    padding: "10px 14px",
                    color: C.emerald,
                    fontSize: 12,
                    fontWeight: 700,
                    lineHeight: 1.4,
                  }}
                >
                  {authSuccess}
                </div>
              )}

              {/* Submit CTA */}
              <Btn variant="primary" onClick={doAuth} disabled={loading || !tncAccepted}>
                {loading
                  ? "Authenticating…"
                  : !tncAccepted
                    ? authTab === "signin"
                      ? "🔒 Sign In to StokVigil"
                      : "🔒 Create Account"
                    : authTab === "signin"
                      ? "Sign In to StokVigil →"
                      : "Create Account →"}
              </Btn>

              {onTryDemo && (
                <button
                  type="button"
                  onClick={onTryDemo}
                  className="glass-card"
                  style={{
                    width: "100%",
                    borderRadius: 14,
                    padding: "11px 14px",
                    color: C.gold,
                    border: `1px solid ${C.borderGold}`,
                    fontSize: 12,
                    fontWeight: 800,
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 8,
                  }}
                >
                  <span>✨ Try Live ₹2L Practice Demo (No Sign-Up)</span>
                </button>
              )}
            </div>

            {/* Mobile-only footer */}
            <div className="lg:hidden" style={{ textAlign: "center", fontSize: 10.5, color: C.gray2, fontWeight: 600 }}>
              Supports <span style={{ color: C.white, fontWeight: 700 }}>ICICI Breeze · Dhan HQ · Angel One · Zerodha Kite</span>
            </div>
          </div>
        </div>
      </div>

      {showTnc && (
        <TncModal
          onAccept={() => {
            setTncAccepted(true);
            setShowTnc(false);
          }}
          onClose={() => setShowTnc(false)}
        />
      )}
    </div>
  );
}
