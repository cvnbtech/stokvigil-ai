"use client";
import React, { useState, useEffect } from "react";
import { C } from "../ui/DesignTokens";
import { Input, Btn } from "../ui/UiAtoms";
import { IciciDirectLogo, ZerodhaLogo, AngelOneLogo, DhanHqLogo } from "../ui/BrokerLogos";

interface IciciKeyModalProps {
  onClose: () => void;
  sessionTok: string;
  setSessionTok: (val: string) => void;
  keySaved: boolean;
  keySaving: boolean;
  saveKey: (overrideToken?: string, overrideMeta?: { clientId?: string; apiKey?: string; broker?: string }) => void;
  loginUrl?: string;
  selectedBroker?: string;
  setSelectedBroker?: (b: string) => void;
  onSelectBroker?: (b: string) => void;
}

export default function IciciKeyModal({
  onClose,
  sessionTok,
  setSessionTok,
  keySaved,
  keySaving,
  saveKey,
  loginUrl,
  selectedBroker = "icici",
  setSelectedBroker,
  onSelectBroker,
}: IciciKeyModalProps) {
  const [activeTab, setActiveTab] = useState<string>(selectedBroker || "icici");
  const [clientId, setClientId] = useState<string>("");
  const [apiKey, setApiKey] = useState<string>("");
  const [copySuccess, setCopySuccess] = useState(false);

  useEffect(() => {
    setActiveTab(selectedBroker || "icici");
  }, [selectedBroker]);

  const handleBrokerSelect = (brokerId: string) => {
    setActiveTab(brokerId);
    setSelectedBroker?.(brokerId);
    onSelectBroker?.(brokerId);
  };

  const handlePasteClipboard = async () => {
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard) {
        const text = await navigator.clipboard.readText();
        if (text) {
          let clean = text.trim();
          if (clean.includes("apisession=")) {
            clean = clean.split("apisession=")[1].split("&")[0];
          } else if (clean.includes("request_token=")) {
            clean = clean.split("request_token=")[1].split("&")[0];
          }
          setSessionTok(decodeURIComponent(clean));
          setCopySuccess(true);
          setTimeout(() => setCopySuccess(false), 2000);
        }
      }
    } catch (_) {}
  };

  const isIcici = activeTab === "icici";
  const isDhan = activeTab === "dhan";
  const isAngel = activeTab === "angelone";
  const isZerodha = activeTab === "zerodha";
  const isIciciUrlReady = Boolean(loginUrl && loginUrl.includes("api_key=") && !loginUrl.endsWith("api_key="));
  const canSubmit = Boolean(sessionTok.trim()) && (!isDhan || Boolean(clientId.trim())) && !keySaving;

  return (
    <div style={{
      position: "fixed", inset: 0,
      background: "rgba(6,8,18,0.92)", backdropFilter: "blur(16px)",
      display: "flex", alignItems: "center", justifyContent: "center",
      padding: 20, zIndex: 50,
    }}>
      <div className="anim-fadeup" style={{
        width: "100%", maxWidth: 460, background: C.bgCard,
        border: `1px solid ${C.borderCyan}`, borderRadius: 24, padding: "24px 22px",
        boxShadow: "0 20px 40px rgba(0,0,0,0.6)",
      }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
          <div>
            <div style={{ fontSize: 16, fontWeight: 900, color: C.white, display: "flex", alignItems: "center", gap: 8 }}>
              <span>⚡ Connect Demat Broker</span>
            </div>
            <div style={{ fontSize: 11, color: C.gray1, marginTop: 3 }}>
              {isIcici ? "Institutional Master App Model • 1-Tap Daily OAuth" : "Encrypted AES-256 Session Vault • Daily Broker Auth"}
            </div>
          </div>
          <button
            onClick={onClose}
            style={{ background: "rgba(255,255,255,0.06)", border: "none", color: C.gray1, width: 28, height: 28, borderRadius: 14, fontSize: 14, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}
          >
            ✕
          </button>
        </div>

        {/* Multi-Broker Switcher Tabs */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 6, marginBottom: 18, background: "rgba(255,255,255,0.03)", padding: 4, borderRadius: 12 }}>
          <button
            type="button"
            onClick={() => handleBrokerSelect("icici")}
            style={{
              padding: "8px 6px", borderRadius: 8, border: "none",
              background: isIcici ? "rgba(6,182,212,0.16)" : "transparent",
              color: isIcici ? C.cyan : C.gray1,
              fontSize: 10.5, fontWeight: 800, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4,
            }}
          >
            <IciciDirectLogo size={16} />
            <span>ICICI</span>
          </button>

          <button
            type="button"
            onClick={() => handleBrokerSelect("dhan")}
            style={{
              padding: "8px 6px", borderRadius: 8, border: "none",
              background: isDhan ? "rgba(16,185,129,0.16)" : "transparent",
              color: isDhan ? C.emerald : C.gray1,
              fontSize: 10.5, fontWeight: 800, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4,
            }}
          >
            <DhanHqLogo size={16} />
            <span>Dhan HQ</span>
          </button>

          <button
            type="button"
            onClick={() => handleBrokerSelect("angelone")}
            style={{
              padding: "8px 6px", borderRadius: 8, border: "none",
              background: isAngel ? "rgba(245,158,11,0.16)" : "transparent",
              color: isAngel ? C.amber : C.gray1,
              fontSize: 10.5, fontWeight: 800, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4,
            }}
          >
            <AngelOneLogo size={16} />
            <span>Angel One</span>
          </button>

          <button
            type="button"
            onClick={() => handleBrokerSelect("zerodha")}
            style={{
              padding: "8px 6px", borderRadius: 8, border: "none",
              background: isZerodha ? "rgba(56,189,248,0.16)" : "transparent",
              color: isZerodha ? "#38BDF8" : C.gray1,
              fontSize: 10.5, fontWeight: 800, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4,
            }}
          >
            <ZerodhaLogo size={16} />
            <span>Zerodha</span>
          </button>
        </div>

        {keySaved && (
          <div style={{ background: "rgba(16,185,129,0.12)", border: `1px solid rgba(16,185,129,0.3)`, borderRadius: 12, padding: "10px 14px", fontSize: 12, color: C.emerald, fontWeight: 800, marginBottom: 14 }}>
            ✅ Demat Connected & Encrypted (AES-256)! Syncing holdings...
          </div>
        )}

        {/* Step 1: Official Broker Portal Login */}
        <div style={{
          background: "rgba(6,182,212,0.04)", border: "1px solid rgba(6,182,212,0.2)",
          borderRadius: 14, padding: "12px 14px", marginBottom: 14,
        }}>
          <div style={{ fontSize: 11, fontWeight: 900, color: C.cyan, textTransform: "uppercase", letterSpacing: "0.5px", marginBottom: 4 }}>
            Step 1: Authenticate with {isIcici ? "ICICI Direct" : isDhan ? "Dhan HQ" : isZerodha ? "Zerodha Kite" : "Angel One SmartAPI"}
          </div>
          <div style={{ fontSize: 11, color: C.gray1, lineHeight: 1.4, marginBottom: 10 }}>
            {isIcici && "Opens official ICICI login. Upon redirect, StokVigil auto-captures your session token."}
            {isDhan && "Sign in to web.dhan.co -> My Profile -> DhanHQ Trading APIs to copy your Client ID & Access Token."}
            {isAngel && "Authenticate via SmartAPI Publisher Login using your Angel One Client Code, MPIN & TOTP."}
            {isZerodha && "Authenticate via Kite Connect v3 OAuth and paste your request_token or daily access_token."}
          </div>
          <button
            type="button"
            onClick={() => {
              if (isIcici && !isIciciUrlReady) {
                alert("⚠️ Broker login URL is still loading from the server, or ICICI_MASTER_APP_KEY is unconfigured.");
                return;
              }
              const fallbackUrl = isDhan
                ? "https://login.dhan.co/"
                : isAngel
                  ? "https://smartapi.angelbroking.com/publisher-login"
                  : isZerodha
                    ? (loginUrl && loginUrl.includes("kite.zerodha.com") ? loginUrl : "https://kite.zerodha.com/connect/login?v=3")
                    : loginUrl;
              if (fallbackUrl) window.open(fallbackUrl, "_blank");
            }}
            style={{
              width: "100%", background: "rgba(6,182,212,0.12)", border: `1.5px solid ${C.borderCyan}`,
              borderRadius: 10, padding: "10px 14px", color: C.cyan, fontSize: 12, fontWeight: 900, cursor: "pointer",
              display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
            }}
          >
            {isIcici ? <IciciDirectLogo size={18} /> : isDhan ? <DhanHqLogo size={18} /> : isZerodha ? <ZerodhaLogo size={18} /> : <AngelOneLogo size={18} />}
            <span>{isIcici ? (isIciciUrlReady ? "1-Click ICICI Direct Login" : "Connecting to Broker Login...") : isDhan ? "Open Dhan HQ Portal" : isZerodha ? "Open Zerodha Kite OAuth" : "Open Angel One SmartAPI Login"}</span>
            <span style={{ fontSize: 11 }}>↗</span>
          </button>
        </div>

        {/* Step 2: Credentials Fields */}
        <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 16 }}>
          {(isDhan || isAngel) && (
            <Input
              label={isDhan ? "Dhan Client ID" : "Angel One Client Code"}
              value={clientId}
              onChange={setClientId}
              placeholder={isDhan ? "Enter 10-digit Dhan Client ID" : "Enter Angel One Client Code"}
            />
          )}
          {(isAngel || isZerodha) && (
            <Input
              label={isZerodha ? "Kite API Key (Optional if Master Key configured)" : "SmartAPI Key"}
              value={apiKey}
              onChange={setApiKey}
              placeholder={isZerodha ? "Enter Kite Connect api_key (if self-hosted)" : "Enter SmartAPI Key (X-PrivateKey)"}
            />
          )}
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
              <span style={{ fontSize: 11, fontWeight: 900, color: C.white, textTransform: "uppercase" }}>
                Step 2: {isDhan ? "Access Token" : isAngel ? "SmartAPI JWT Token" : isZerodha ? "Kite Request / Access Token" : "Session Token"}
              </span>
              <button
                type="button"
                onClick={handlePasteClipboard}
                style={{ background: "none", border: "none", color: copySuccess ? C.emerald : C.cyan, fontSize: 11, fontWeight: 800, cursor: "pointer", display: "flex", alignItems: "center", gap: 4, padding: 0 }}
              >
                📋 {copySuccess ? "Pasted!" : "Paste from Clipboard"}
              </button>
            </div>
            <Input
              label={isDhan ? "Dhan Access Token" : isAngel ? "JWT Token" : isZerodha ? "Kite Token" : "Session Token"}
              value={sessionTok}
              onChange={setSessionTok}
              placeholder={isIcici ? "Paste your session token (apisession) here" : isZerodha ? "Paste request_token=... or daily access_token" : "Paste your daily broker token here"}
            />
          </div>
        </div>

        {/* Primary CTA Button */}
        <Btn
          variant="primary"
          onClick={() => saveKey(undefined, { clientId: clientId.trim(), apiKey: apiKey.trim(), broker: activeTab })}
          disabled={!canSubmit}
          style={{
            width: "100%", padding: "12px 16px", borderRadius: 14,
            background: "linear-gradient(90deg, #00B4D8 0%, #0284C7 35%, #6366F1 70%, #8B5CF6 100%)",
            boxShadow: !canSubmit ? "0 4px 14px rgba(6,182,212,0.15)" : "0 8px 24px rgba(6,182,212,0.35)",
            opacity: !canSubmit ? 0.45 : 1,
            cursor: !canSubmit ? "not-allowed" : "pointer",
            transition: "all 0.2s ease"
          }}
        >
          {keySaving ? "⏳ Connecting & Syncing Demat..." : `🔐 Connect ${isIcici ? "ICICI" : isDhan ? "Dhan HQ" : isZerodha ? "Zerodha Kite" : "Angel One"} & Sync Holdings`}
        </Btn>

        {/* Compliance Footer */}
        <div style={{ textAlign: "center", fontSize: 10, color: C.gray1, marginTop: 14, lineHeight: 1.4 }}>
          🛡️ Non-Advisory Surveillance • AES-256 Vault Encrypted • Zero Plaintext Storage
        </div>
      </div>
    </div>
  );
}
