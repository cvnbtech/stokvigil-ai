"use client";
import { useState, useEffect, useCallback, useRef } from "react";
import { HoldingItem, BACKEND_URL, supabase } from "../components/ui/DesignTokens";

interface UsePortfolioMetricsProps {
  getAuthHeaders: () => Promise<Record<string, string>>;
  userId?: string;
  onDematSynced?: (uid: string) => void;
}

export function usePortfolioMetrics({ getAuthHeaders, userId, onDematSynced }: UsePortfolioMetricsProps) {
  const onDematSyncedRef = useRef(onDematSynced);
  onDematSyncedRef.current = onDematSynced;
  const [holdings, setHoldings] = useState<HoldingItem[]>([]);
  const [totalValue, setTotalValue] = useState(0);
  const [totalInvested, setTotalInvested] = useState(0);
  const [totalPnl, setTotalPnl] = useState(0);
  const [totalPnlPct, setTotalPnlPct] = useState(0);
  const totalInvestedRef = useRef(0);
  totalInvestedRef.current = totalInvested;
  const [isPortfolioVisible, setIsPortfolioVisible] = useState(false);

  const [hasCredentials, setHasCredentials] = useState(false);
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [selectedBroker, setSelectedBroker] = useState<string>("icici");
  const [connectedBroker, setConnectedBroker] = useState<string>("icici");
  const [brokerLoginUrl, setBrokerLoginUrl] = useState<string>("");
  const [sessionTok, setSessionTok] = useState("");
  const [keySaved, setKeySaved] = useState(false);
  const [keySaving, setKeySaving] = useState(false);

  const [paperPortfolio, setPaperPortfolio] = useState<any | null>(null);
  const [tradeOrders, setTradeOrders] = useState<any[]>([]);
  const [slippageSummary, setSlippageSummary] = useState<any | null>(null);
  const [portfolioHeat, setPortfolioHeat] = useState<any | null>(null);
  const [maxDailyLossInr, setMaxDailyLossInr] = useState<number | null>(null);
  const [maxPortfolioHeatPct, setMaxPortfolioHeatPct] = useState<number>(5.0);
  const [tradingCapitalInr, setTradingCapitalInr] = useState<number | null>(null);

  const [dematAutoSync, setDematAutoSync] = useState(false);
  const [fcmEnabled, setFcmEnabled] = useState(false);
  const [telegramChatId, setTelegramChatId] = useState("");
  const [telegramEnabled, setTelegramEnabled] = useState(true);
  const [telegramSaved, setTelegramSaved] = useState(false);
  const [alertSensitivity, setAlertSensitivity] = useState<"HIGH" | "ALL" | "FII">("HIGH");
  const [executionMode, setExecutionMode] = useState<"INSTANT" | "CONFIRM">("INSTANT");

  const loadPortfolioData = useCallback(async (uid: string) => {
    const todayStr = new Date().toISOString().split("T")[0];
    let portfolioLoaded = false;
    try {
      const headers = await getAuthHeaders();
      const credRes = await fetch(`/api/user/credentials?user_id=${uid}`, { headers });
      if (credRes.ok) {
        const credData = await credRes.json();
        if (credData.has_credentials) {
          const isTokenValidToday = Boolean(credData.token_date === todayStr);
          if (isTokenValidToday) setHasCredentials(true);
          if (credData.broker) setConnectedBroker(String(credData.broker).toLowerCase());
        }
        if (credData.login_url) {
          setBrokerLoginUrl(credData.login_url);
        }
      }

      const res = await fetch(`/api/user/portfolio?user_id=${uid}`, { headers });
      if (res.ok) {
        const data = await res.json();
        const isTokenValidToday = Boolean(data.has_credentials && data.token_date === todayStr);
        if (isTokenValidToday) setHasCredentials(true);
        setTotalValue(data.total_portfolio_value || 0);
        setTotalInvested(data.total_investment_value || 0);
        setTotalPnl(data.total_pnl || 0);
        setTotalPnlPct(data.total_pnl_percent || 0);
        if (data.holdings && data.holdings.length > 0) {
          setHoldings(data.holdings.map((h: any) => {
            const cleanSym = (h.clean_symbol || h.symbol || "").replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
            const exch = h.exchange || ((h.full_symbol || h.symbol || "").toUpperCase().endsWith(".BO") ? "BSE" : "NSE");
            const displayName = h.name && h.name !== h.symbol && !h.name.endsWith(".BO") ? h.name : cleanSym;
            return {
              symbol: cleanSym,
              clean_symbol: cleanSym,
              full_symbol: h.full_symbol || h.symbol,
              name: displayName,
              exchange: exch,
              qty: h.quantity,
              avg: h.avg_price,
              price: h.current_price,
              pnl: h.pnl,
              pnlPct: h.pnl_percent,
              changePct: h.change_pct != null ? h.change_pct : null,
              dayHigh: h.day_high != null ? h.day_high : null,
              dayLow: h.day_low != null ? h.day_low : null,
              high52: h.high_52 != null ? h.high_52 : null,
              sector: `${exch} Equity`,
              signal: h.signal || null,
              signalType: h.signal_type || null,
              target: h.target ? (String(h.target).startsWith("₹") ? h.target : `₹${h.target}`) : "--",
              sl: h.stop_loss ? (String(h.stop_loss).startsWith("₹") ? h.stop_loss : `₹${h.stop_loss}`) : "--",
            };
          }));
          portfolioLoaded = true;

          // Auto-sync Demat holdings into user_watchlists table (Universal Canonical Suffix Rule + ISIN)
          if (supabase && uid) {
            try {
              const activeSymbols = new Set<string>();
              const activeIsins = new Set<string>();

              for (const h of data.holdings) {
                const rawSym = (h.symbol || h.clean_symbol || "").trim().toUpperCase();
                if (!rawSym) continue;
                const isBse = rawSym.endsWith(".BO") || (h.exchange && String(h.exchange).toUpperCase() === "BSE") || (/^\d{6}$/.test(rawSym));
                let cleanS = rawSym;
                if (cleanS.endsWith(".NS")) {
                  cleanS = cleanS.replace(/\.NS$/i, "").trim();
                }
                if (isBse && !cleanS.endsWith(".BO") && !/^\d{6}$/.test(cleanS)) {
                  cleanS = `${cleanS}.BO`;
                }
                if (cleanS) {
                  activeSymbols.add(cleanS.toUpperCase());
                  activeSymbols.add(rawSym.toUpperCase());
                  activeSymbols.add(cleanS.replace(/\.(BO|NS)$/i, "").toUpperCase());
                  if (h.isin) activeIsins.add(String(h.isin).trim().toUpperCase());

                  const payload: any = {
                    user_id: uid,
                    symbol: cleanS,
                    is_auto_synced: true,
                  };
                  if (h.isin) payload.isin = h.isin;
                  if (h.name || h.company_name) payload.company_name = h.name || h.company_name;
                  if (h.average_price && Number(h.average_price) > 0) payload.average_buy_price = Number(h.average_price);
                  if (h.quantity && Number(h.quantity) > 0) payload.quantity = Math.round(Number(h.quantity));

                  const conflictTarget = h.isin ? 'user_id,isin' : 'user_id,symbol';
                  try {
                    await supabase.from('user_watchlists').upsert(payload, { onConflict: conflictTarget });
                  } catch {
                    await supabase.from('user_watchlists').upsert(payload, { onConflict: 'user_id,symbol' });
                  }
                }
              }

              // Option A Lifecycle Reconciliation:
              // Purge auto-synced holdings that have been completely sold (quantity reaches 0 or omitted by broker).
              // Preserves manually added watchlist items (is_auto_synced: false).
              const { data: existingAutoRows } = await supabase
                .from('user_watchlists')
                .select('id, symbol, isin')
                .eq('user_id', uid)
                .eq('is_auto_synced', true);

              if (existingAutoRows && existingAutoRows.length > 0) {
                const staleIds = existingAutoRows
                  .filter((r: any) => {
                    const sym = String(r.symbol || "").trim().toUpperCase();
                    const baseSym = sym.replace(/\.(BO|NS)$/i, "");
                    const isin = String(r.isin || "").trim().toUpperCase();
                    const isActive = activeSymbols.has(sym) || activeSymbols.has(baseSym) || (isin && activeIsins.has(isin));
                    return !isActive;
                  })
                  .map((r: any) => r.id);

                if (staleIds.length > 0) {
                  await supabase.from('user_watchlists').delete().in('id', staleIds);
                  console.info(`Auto-deleted ${staleIds.length} completely sold holdings from watchlist.`);
                }
              }

              onDematSyncedRef.current?.(uid);
            } catch (err) {
              console.warn("Error auto-syncing demat holdings to watchlists:", err);
            }
          }
        }
      }
    } catch (e) {
      console.warn("Portfolio fetch fallback:", e);
    }

    if (!portfolioLoaded) {
      setHoldings([]);
      setTotalValue(0);
      setTotalInvested(0);
      setTotalPnl(0);
      setTotalPnlPct(0);
    }
  }, [getAuthHeaders]);

  const loadProfileData = useCallback(async (uid: string) => {
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(`/api/user/profile?user_id=${uid}`, { headers });
      if (res.ok) {
        const d = await res.json();
        const p = d.profile || {};
        if (p.telegram_chat_id) setTelegramChatId(p.telegram_chat_id);
        if (p.telegram_enabled !== undefined) setTelegramEnabled(p.telegram_enabled);
        if (p.alert_sensitivity) setAlertSensitivity(p.alert_sensitivity);
        if (p.execution_mode) setExecutionMode(p.execution_mode);
        if (p.demat_auto_sync !== undefined) setDematAutoSync(p.demat_auto_sync);
        if (p.fcm_enabled !== undefined) setFcmEnabled(p.fcm_enabled);
        if (p.max_daily_loss_inr !== undefined) setMaxDailyLossInr(p.max_daily_loss_inr != null ? Number(p.max_daily_loss_inr) : null);
        if (p.max_portfolio_heat_pct !== undefined && p.max_portfolio_heat_pct != null) setMaxPortfolioHeatPct(Number(p.max_portfolio_heat_pct));
        if (p.trading_capital_inr !== undefined) setTradingCapitalInr(p.trading_capital_inr != null ? Number(p.trading_capital_inr) : null);
      }
    } catch (e) {
      console.warn("Could not load user profile:", e);
    }
  }, [getAuthHeaders]);

  const updatePreference = async (key: string, val: any) => {
    if (!userId) return;
    if (supabase) {
      try {
        await supabase.from('profiles').update({ [key]: val, updated_at: new Date().toISOString() }).eq('id', userId);
      } catch (e) {
        console.warn("Update profile preference in Supabase error:", e);
      }
    }
    try {
      const headers = await getAuthHeaders();
      await fetch(`${BACKEND_URL}/api/auth/register-device`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          user_id: userId,
          [key]: val,
        })
      });
    } catch (e) {
      console.warn("Update profile preference via API error:", e);
    }
  };

  const toggleDematAutoSync = async (val: boolean) => {
    setDematAutoSync(val);
    if (typeof window !== "undefined") {
      localStorage.setItem("stokvigil_demat_auto_sync", String(val));
    }
    await updatePreference("demat_auto_sync", val);
    if (val && userId) {
      loadPortfolioData(userId);
    }
  };

  const toggleFcm = async (val: boolean) => {
    setFcmEnabled(val);
    if (val && typeof window !== "undefined" && "Notification" in window) {
      if (Notification.permission === "default") {
        try {
          await Notification.requestPermission();
        } catch (e) {
          console.warn("Notification permission request error:", e);
        }
      }
    }
    await updatePreference("fcm_enabled", val);
  };

  const fetchBrokerLoginUrl = useCallback(async (brokerId: string) => {
    try {
      const headers = await getAuthHeaders();
      const base = BACKEND_URL ? BACKEND_URL.replace(/\/+$/, '') : '';
      let res = await fetch(`${base}/api/broker/${brokerId}/login-url`, { headers });
      if (!res.ok && base) {
        res = await fetch(`/api/broker/${brokerId}/login-url`, { headers });
      }
      if (res.ok) {
        const d = await res.json();
        if (d.login_url) setBrokerLoginUrl(d.login_url);
      }
    } catch (err) {
      console.warn("Could not load broker login URL:", err);
    }
  }, [getAuthHeaders]);

  const openKeyModal = useCallback(async (brokerOverride?: string) => {
    const targetBroker = brokerOverride || selectedBroker || "icici";
    if (brokerOverride) setSelectedBroker(brokerOverride);
    setShowKeyModal(true);
    let uid = userId;
    if (!uid && supabase) {
      try {
        const { data: { session } } = await supabase.auth.getSession();
        uid = session?.user?.id;
      } catch (_) {}
    }
    if (uid) {
      loadPortfolioData(uid);
    }
    await fetchBrokerLoginUrl(targetBroker);
  }, [userId, selectedBroker, loadPortfolioData, fetchBrokerLoginUrl]);

  const loadPaperPortfolio = useCallback(async (uid: string) => {
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(`${BACKEND_URL}/api/v1/paper/portfolio?user_id=${uid}`, { headers });
      if (res.ok) {
        const d = await res.json();
        setPaperPortfolio(d);
        if (d.portfolio_heat) setPortfolioHeat(d.portfolio_heat);
      }
    } catch (e) {
      console.debug("Paper portfolio fetch note:", e);
    }
  }, [getAuthHeaders]);

  const resetPaperPortfolio = useCallback(async (uid: string) => {
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(`${BACKEND_URL}/api/v1/paper/reset`, {
        method: "POST",
        headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: uid }),
      });
      if (res.ok) {
        await loadPaperPortfolio(uid);
      }
    } catch (e) {
      console.warn("Reset paper portfolio error:", e);
    }
  }, [getAuthHeaders, loadPaperPortfolio]);

  const loadTradeOrders = useCallback(async (uid: string) => {
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(`${BACKEND_URL}/api/v1/orders?user_id=${uid}`, { headers });
      if (res.ok) {
        const d = await res.json();
        setTradeOrders(d.orders || []);
        if (d.slippage_summary) setSlippageSummary(d.slippage_summary);
        if (d.portfolio_heat) setPortfolioHeat(d.portfolio_heat);
      }
    } catch (e) {
      console.debug("Trade orders fetch note:", e);
    }
  }, [getAuthHeaders]);

  const modifyTradeOrder = useCallback(async (uid: string, orderId: string, price: number, triggerPrice?: number) => {
    const headers = await getAuthHeaders();
    const res = await fetch(`${BACKEND_URL}/api/v1/orders/${orderId}/modify`, {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id: uid,
        price,
        ...(triggerPrice && triggerPrice > 0 ? { trigger_price: triggerPrice } : {}),
      }),
    });
    if (res.ok) {
      await loadTradeOrders(uid);
      return true;
    }
    return false;
  }, [getAuthHeaders, loadTradeOrders]);

  const cancelTradeOrder = useCallback(async (uid: string, orderId: string) => {
    const headers = await getAuthHeaders();
    const res = await fetch(`${BACKEND_URL}/api/v1/orders/${orderId}/cancel`, {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: uid }),
    });
    if (res.ok) {
      await loadTradeOrders(uid);
      return true;
    }
    return false;
  }, [getAuthHeaders, loadTradeOrders]);

  const saveKey = useCallback(async (
    overrideToken?: string,
    overrideMeta?: { clientId?: string; apiKey?: string; broker?: string }
  ): Promise<boolean> => {
    setKeySaving(true);
    const cleanSessionTok = (overrideToken !== undefined ? overrideToken : sessionTok).trim();
    const targetBroker = overrideMeta?.broker || selectedBroker || "icici";
    if (!cleanSessionTok) {
      setKeySaving(false);
      return false;
    }

    let currentUserId = userId;
    if (!currentUserId && supabase) {
      try {
        const { data: { session } } = await supabase.auth.getSession();
        currentUserId = session?.user?.id;
      } catch (_) {}
    }

    if (currentUserId) {
      let saved = false;
      try {
        const headers = await getAuthHeaders();
        const res = await fetch(`/api/user/credentials`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            user_id: currentUserId,
            session_token: cleanSessionTok,
            broker: targetBroker,
            ...(overrideMeta?.clientId ? { client_id: overrideMeta.clientId } : {}),
            ...(overrideMeta?.apiKey ? { api_key: overrideMeta.apiKey } : {}),
          })
        });
        if (res.ok) {
          saved = true;
          setHasCredentials(true);
          setConnectedBroker(targetBroker);
        } else {
          const errData = await res.json().catch(() => ({}));
          console.error("Failed to save credentials via backend vault:", errData);
        }
      } catch (e) {
        console.warn("Backend save key error:", e);
      }

      setKeySaving(false);
      if (saved) {
        setKeySaved(true);
        setShowKeyModal(false);
        setSessionTok("");
        loadPortfolioData(currentUserId);
        setTimeout(() => setKeySaved(false), 3000);
        return true;
      } else {
        if (overrideToken === undefined) {
          alert("Failed to securely save broker session credentials via server vault. Please verify your connection and try again.");
        }
        return false;
      }
    } else {
      setKeySaving(false);
      return false;
    }
  }, [sessionTok, selectedBroker, userId, getAuthHeaders, loadPortfolioData]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const savedAutoSync = localStorage.getItem("stokvigil_demat_auto_sync");
      if (savedAutoSync !== null) setDematAutoSync(savedAutoSync === "true");
    }
  }, []);

  const applyTickToHoldings = useCallback((tick: any) => {
    if (!tick || !tick.symbol) return;
    const rawSym = String(tick.symbol).trim().toUpperCase();
    const cleanSym = rawSym.replace(/\.(BO|NS)$/i, "").trim();
    const newPrice = Number(tick.price || 0);
    if (!cleanSym || !(newPrice > 0)) return;

    setHoldings((prev) => {
      if (!prev || prev.length === 0) return prev;
      let changed = false;
      let nextTotalValue = 0;
      let nextTotalInvested = 0;

      const updated = prev.map((h) => {
        const hClean = String(h.clean_symbol || h.symbol || "").replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
        const hFull = String(h.full_symbol || h.symbol || "").trim().toUpperCase();
        const qty = Number(h.qty || 0);
        const avg = Number(h.avg || 0);

        if (hClean === cleanSym || hFull === rawSym || hFull === cleanSym) {
          changed = true;
          const posVal = Number((newPrice * qty).toFixed(2));
          const invVal = avg > 0 ? avg * qty : 0;
          const pnl = avg > 0 ? Number((posVal - invVal).toFixed(2)) : h.pnl;
          const pnlPct = avg > 0 ? Number((((newPrice - avg) / avg) * 100).toFixed(2)) : h.pnlPct;
          nextTotalValue += posVal;
          nextTotalInvested += invVal;
          return {
            ...h,
            price: Number(newPrice.toFixed(2)),
            pnl,
            pnlPct,
            changePct: tick.change_pct !== undefined && tick.change_pct !== null ? Number(tick.change_pct) : h.changePct,
            dayHigh: tick.day_high !== undefined && tick.day_high !== null ? Number(tick.day_high) : h.dayHigh,
            dayLow: tick.day_low !== undefined && tick.day_low !== null ? Number(tick.day_low) : h.dayLow,
          };
        }

        nextTotalValue += Number(h.price || 0) * qty;
        nextTotalInvested += avg > 0 ? avg * qty : 0;
        return h;
      });

      if (!changed) return prev;

      const effectiveInvested = nextTotalInvested > 0 ? nextTotalInvested : totalInvestedRef.current;
      const roundedVal = Number(nextTotalValue.toFixed(2));
      setTotalValue(roundedVal);
      if (effectiveInvested > 0) {
        const roundedPnl = Number((roundedVal - effectiveInvested).toFixed(2));
        setTotalPnl(roundedPnl);
        setTotalPnlPct(Number(((roundedPnl / effectiveInvested) * 100).toFixed(2)));
      }
      return updated;
    });
  }, []);

  const hydrateFromBootstrap = useCallback((boot: any) => {
    if (!boot || typeof boot !== "object") return;
    const todayStr = new Date().toISOString().split("T")[0];
    const credData = boot.credentials || {};
    if (credData.has_credentials && credData.token_date === todayStr) {
      setHasCredentials(true);
    }
    if (credData.broker) setConnectedBroker(String(credData.broker).toLowerCase());
    if (credData.login_url) setBrokerLoginUrl(credData.login_url);

    const pData = boot.portfolio || {};
    if (pData.has_credentials && pData.token_date === todayStr) {
      setHasCredentials(true);
    }
    setTotalValue(pData.total_portfolio_value || 0);
    setTotalInvested(pData.total_investment_value || 0);
    setTotalPnl(pData.total_pnl || 0);
    setTotalPnlPct(pData.total_pnl_percent || 0);
    if (Array.isArray(pData.holdings)) {
      setHoldings(pData.holdings.map((h: any) => {
        const cleanSym = (h.clean_symbol || h.symbol || "").replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
        const exch = h.exchange || ((h.full_symbol || h.symbol || "").toUpperCase().endsWith(".BO") ? "BSE" : "NSE");
        const displayName = h.name && h.name !== h.symbol && !h.name.endsWith(".BO") ? h.name : cleanSym;
        return {
          symbol: cleanSym,
          clean_symbol: cleanSym,
          full_symbol: h.full_symbol || h.symbol,
          name: displayName,
          exchange: exch,
          qty: h.quantity,
          avg: h.avg_price,
          price: h.current_price,
          pnl: h.pnl,
          pnlPct: h.pnl_percent,
          changePct: h.change_pct != null ? h.change_pct : null,
          dayHigh: h.day_high != null ? h.day_high : null,
          dayLow: h.day_low != null ? h.day_low : null,
          high52: h.high_52 != null ? h.high_52 : null,
          sector: `${exch} Equity`,
          signal: h.signal || null,
          signalType: h.signal_type || null,
          target: h.target ? (String(h.target).startsWith("₹") ? h.target : `₹${h.target}`) : "--",
          sl: h.stop_loss ? (String(h.stop_loss).startsWith("₹") ? h.stop_loss : `₹${h.stop_loss}`) : "--",
        };
      }));
    }

    const p = boot.profile || {};
    if (p.telegram_chat_id) setTelegramChatId(p.telegram_chat_id);
    if (p.telegram_enabled !== undefined) setTelegramEnabled(p.telegram_enabled);
    if (p.alert_sensitivity) setAlertSensitivity(p.alert_sensitivity);
    if (p.execution_mode) setExecutionMode(p.execution_mode);
    if (p.demat_auto_sync !== undefined) setDematAutoSync(p.demat_auto_sync);
    if (p.fcm_enabled !== undefined) setFcmEnabled(p.fcm_enabled);
    if (p.max_daily_loss_inr !== undefined) setMaxDailyLossInr(p.max_daily_loss_inr != null ? Number(p.max_daily_loss_inr) : null);
    if (p.max_portfolio_heat_pct !== undefined && p.max_portfolio_heat_pct != null) setMaxPortfolioHeatPct(Number(p.max_portfolio_heat_pct));
    if (p.trading_capital_inr !== undefined) setTradingCapitalInr(p.trading_capital_inr != null ? Number(p.trading_capital_inr) : null);

    if (boot.paper_portfolio) {
      setPaperPortfolio(boot.paper_portfolio);
      if (boot.paper_portfolio.portfolio_heat) setPortfolioHeat(boot.paper_portfolio.portfolio_heat);
    }
    if (Array.isArray(boot.orders)) setTradeOrders(boot.orders);
  }, []);

  return {
    holdings, setHoldings,
    totalValue, setTotalValue,
    totalInvested, setTotalInvested,
    totalPnl, setTotalPnl,
    totalPnlPct, setTotalPnlPct,
    isPortfolioVisible, setIsPortfolioVisible,
    hasCredentials, setHasCredentials,
    showKeyModal, setShowKeyModal,
    selectedBroker, setSelectedBroker,
    connectedBroker,
    brokerLoginUrl, setBrokerLoginUrl,
    fetchBrokerLoginUrl,
    sessionTok, setSessionTok,
    keySaved, setKeySaved,
    keySaving, setKeySaving,
    dematAutoSync, setDematAutoSync,
    fcmEnabled, setFcmEnabled,
    telegramChatId, setTelegramChatId,
    telegramEnabled, setTelegramEnabled,
    telegramSaved, setTelegramSaved,
    alertSensitivity, setAlertSensitivity,
    executionMode, setExecutionMode,
    paperPortfolio,
    tradeOrders,
    slippageSummary,
    portfolioHeat,
    maxDailyLossInr,
    maxPortfolioHeatPct,
    tradingCapitalInr,
    loadPortfolioData,
    loadProfileData,
    loadPaperPortfolio,
    resetPaperPortfolio,
    loadTradeOrders,
    modifyTradeOrder,
    cancelTradeOrder,
    hydrateFromBootstrap,
    updatePreference,
    toggleDematAutoSync,
    toggleFcm,
    openKeyModal,
    saveKey,
    applyTickToHoldings
  };
}
