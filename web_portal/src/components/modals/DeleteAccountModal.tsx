"use client";
import React from "react";
import { C } from "../ui/DesignTokens";

interface DeleteAccountModalProps {
  onClose: () => void;
  deleteConfirmText: string;
  setDeleteConfirmText: (val: string) => void;
  doDeleteAccount: () => void;
  isDeletingAccount: boolean;
}

export default function DeleteAccountModal({
  onClose,
  deleteConfirmText,
  setDeleteConfirmText,
  doDeleteAccount,
  isDeletingAccount,
}: DeleteAccountModalProps) {
  return (
    <div style={{
      position: "fixed", inset: 0,
      background: "rgba(10,9,8,0.68)", backdropFilter: "blur(28px)", WebkitBackdropFilter: "blur(28px)",
      display: "flex", alignItems: "center", justifyContent: "center",
      padding: 20, zIndex: 60,
    }}>
      <div className="anim-fadeup glass-shell" style={{
        width: "100%", maxWidth: 400,
        border: `1.5px solid rgba(251,113,133,0.48)`, borderRadius: 24, padding: 22,
        boxShadow: "0 24px 54px rgba(0,0,0,0.72), 0 0 32px rgba(251,113,133,0.12)",
      }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
          <div style={{ fontSize: 15, fontWeight: 900, color: C.white, display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ color: C.rose }}>⚠️</span> Delete Account Permanently?
          </div>
          <button onClick={onClose} style={{ background: "none", border: "none", color: C.gray1, fontSize: 18, cursor: "pointer" }}>✕</button>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ fontSize: 12, color: C.gray1, lineHeight: 1.4 }}>
            This action is permanent and cannot be undone. All of the following will be erased immediately:
          </div>

          <div style={{
            background: "rgba(239,68,68,0.08)", border: "1px solid rgba(239,68,68,0.25)",
            borderRadius: 12, padding: 12, fontSize: 11.5, color: C.gray1, display: "flex", flexDirection: "column", gap: 4
          }}>
            <div>• All personal watchlists and synced stocks</div>
            <div>• Encrypted ICICI Breeze API & Session keys</div>
            <div>• Telegram bot bindings & device tokens</div>
            <div style={{ color: C.rose, fontWeight: 800 }}>• Your login credentials and account identity</div>
          </div>

          <div>
            <div style={{ fontSize: 12, color: C.gray1, marginBottom: 6 }}>
              To confirm, please type <b style={{ color: C.rose }}>DELETE</b> below:
            </div>
            <input
              value={deleteConfirmText}
              onChange={e => setDeleteConfirmText(e.target.value)}
              placeholder="Type DELETE to confirm"
              style={{
                width: "100%", background: "rgba(255,255,255,0.045)", border: `1px solid ${C.border}`,
                borderRadius: 10, padding: "10px 12px", color: C.white, fontSize: 13, fontWeight: 700,
                outline: "none"
              }}
            />
          </div>

          <div style={{ display: "flex", gap: 12, marginTop: 6 }}>
            <button
              onClick={onClose}
              style={{
                flex: 1, height: 44, borderRadius: 12,
                background: "rgba(255,248,238,0.06)", border: "1.2px solid rgba(255,244,228,0.18)",
                color: C.gray1, fontSize: 13.5, fontWeight: 800, cursor: "pointer",
                transition: "all 0.2s ease"
              }}
            >
              Cancel
            </button>
            <button
              onClick={doDeleteAccount}
              disabled={deleteConfirmText.trim() !== "DELETE" || isDeletingAccount}
              style={{
                flex: 1, height: 44, borderRadius: 12,
                background: deleteConfirmText.trim() === "DELETE"
                  ? "linear-gradient(135deg, #EF4444 0%, #DC2626 50%, #B91C1C 100%)"
                  : "#201318",
                border: deleteConfirmText.trim() === "DELETE"
                  ? "1.2px solid #F87171"
                  : "1.2px solid #4A1D24",
                color: deleteConfirmText.trim() === "DELETE" ? "#FFFFFF" : "rgba(251,113,133,0.68)",
                fontSize: 13.5, fontWeight: 900,
                cursor: deleteConfirmText.trim() === "DELETE" ? "pointer" : "not-allowed",
                boxShadow: deleteConfirmText.trim() === "DELETE" ? "0 4px 16px rgba(239,68,68,0.4)" : "none",
                transition: "all 0.2s ease"
              }}
            >
              {isDeletingAccount ? "Deleting…" : "Delete Account"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
