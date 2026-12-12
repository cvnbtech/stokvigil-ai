"use client";
import React, { useState, useRef, useEffect } from "react";
import { C, HoldingItem, BACKEND_URL } from "../components/ui/DesignTokens";
import { TradingAILogo, DraggableVerticalCanvas, GlassOrbButton, AmbientGlassBackdrop } from "../components/ui/UiAtoms";
import AuthScreen from "../components/auth/AuthScreen";
import HomeTab from "../components/tabs/HomeTab";
import dynamic from "next/dynamic";

const AlertsTab = dynamic(() => import("../components/tabs/AlertsTab"), { ssr: false });
const WatchlistTab = dynamic(() => import("../components/tabs/WatchlistTab"), { ssr: false });
const SettingsTab = dynamic(() => import("../components/tabs/SettingsTab"), { ssr: false });

import { useAuthSession } from "../hooks/useAuthSession";
import { usePortfolioMetrics } from "../hooks/usePortfolioMetrics";
import { useWatchlistManager } from "../hooks/useWatchlistManager";
import { useAlertsManager } from "../hooks/useAlertsManager";

const LightweightCandleChart = dynamic(
  () => import("../components/LightweightCandleChart"),
  { ssr: false, loading: () => <div className="h-64 flex items-center justify-center text-slate-500 font-mono text-xs">Loading Chart Engine...</div> }
);
const BacktestView = dynamic(() => import("../components/BacktestView"), { ssr: false });
const AuditLedgerView = dynamic(() => import("../components/AuditLedgerView"), { ssr: false });
const OrdersLedgerView = dynamic(() => import("../components/OrdersLedgerView"), { ssr: false });
const OptionsPayoffView = dynamic(() => import("../components/OptionsPayoffView"), { ssr: false });
const DepthLadder = dynamic(() => import("../components/ui/DepthLadder"), { ssr: false });
const TradeOrderModal = dynamic(() => import("../components/modals/TradeOrderModal"), { ssr: false });
const StockDetailModal = dynamic(() => import("../components/modals/StockDetailModal"), { ssr: false });
const IciciKeyModal = dynamic(() => import("../components/modals/IciciKeyModal"), { ssr: false });
const PasswordModal = dynamic(() => import("../components/modals/PasswordModal"), { ssr: false });
const DeleteAccountModal = dynamic(() => import("../components/modals/DeleteAccountModal"), { ssr: false });
const ShareAlphaCardModal = dynamic(() => import("../components/ShareAlphaCardModal"), { ssr: false });

export default function App() {
  // Navigation & View State
  const [tab, setTab] = useState<"home" | "alerts" | "watchlist" | "settings" | "ledger" | "backtest" | "orders" | "options">("home");
  const [backtestSymbol, setBacktestSymbol] = useState<string>("");
  const [fiiDiiFlows, setFiiDiiFlows] = useState<any | null>(null);
  const [isDesktop, setIsDesktop] = useState<boolean>(false);
  const [brokerAuthToast, setBrokerAuthToast] = useState<string | null>(null);

  // Charting & Modal Interaction State
  const [selectedStock, setSelectedStock] = useState<HoldingItem | null>(null);
  const [inspectorStock, setInspectorStock] = useState<HoldingItem | null>(null);
  const [chartingSymbol, setChartingSymbol] = useState<string | null>(null);
  const [isChartMaximized, setIsChartMaximized] = useState<boolean>(false);

  // Trade Execution Modal State
  const [showTradeModal, setShowTradeModal] = useState(false);
  const [tradeData, setTradeData] = useState<{ symbol: string; price: number; type: "BUY" | "SELL"; target: string; sl: string; isCircuitLocked?: boolean; circuitLockType?: string | null } | null>(null);
  const [orderQty, setOrderQty] = useState(10);
  const [orderType, setOrderType] = useState<"LIMIT" | "SL-L" | "MARKET">("LIMIT");
  const [orderSent, setOrderSent] = useState(false);
  const [orderSending, setOrderSending] = useState(false);
  const [limitPrice, setLimitPrice] = useState<string>("");
  const [targetPriceInput, setTargetPriceInput] = useState<string>("");
  const [stopLossPriceInput, setStopLossPriceInput] = useState<string>("");
  const [isPaperMode, setIsPaperMode] = useState<boolean>(false);
  const [isDemoMode, setIsDemoMode] = useState<boolean>(false);
  const [autoTrailSl, setAutoTrailSl] = useState<boolean>(false);

  const DEMO_HOLDINGS: HoldingItem[] = [
    {
      symbol: "RELIANCE.NS",
      clean_symbol: "RELIANCE",
      name: "Reliance Industries Ltd",
      qty: 25,
      avg: 2890,
      price: 2984.5,
      pnl: 2362.5,
      pnlPct: 3.27,
      changePct: 1.42,
      dayHigh: 2998,
      dayLow: 2935,
      high52: 3217,
      sector: "Energy",
      signal: "STRONG_BUY",
      signalType: "strong_buy",
      target: "₹3,090",
      sl: "₹2,910",
      confluence_score: 86,
    },
    {
      symbol: "TCS.NS",
      clean_symbol: "TCS",
      name: "Tata Consultancy Services",
      qty: 12,
      avg: 3980,
      price: 4112.0,
      pnl: 1584.0,
      pnlPct: 3.32,
      changePct: 0.94,
      dayHigh: 4135,
      dayLow: 4065,
      high52: 4592,
      sector: "IT",
      signal: "BUY",
      signalType: "buy",
      target: "₹4,240",
      sl: "₹4,015",
      confluence_score: 79,
    },
    {
      symbol: "HDFCBANK.NS",
      clean_symbol: "HDFCBANK",
      name: "HDFC Bank Ltd",
      qty: 40,
      avg: 1645,
      price: 1698.2,
      pnl: 2128.0,
      pnlPct: 3.23,
      changePct: 1.18,
      dayHigh: 1705,
      dayLow: 1670,
      high52: 1794,
      sector: "Banking",
      signal: "HOLD",
      signalType: "hold",
      target: "₹1,760",
      sl: "₹1,655",
      confluence_score: 74,
    },
  ];

  // Upstream callbacks via refs to prevent circular hook closures
  const loadUserDataRef = useRef<(uid: string) => void>(null!);
  const handleSignedOutRef = useRef<() => void>(null!);
  const applyPortfolioTickRef = useRef<(tick: any) => void>(null!);
  const [holdingStreamSymbols, setHoldingStreamSymbols] = useState<string[]>([]);

  // 1. Auth & User Profile Session
  const auth = useAuthSession({
    onSessionLoaded: (uid) => {
      loadUserDataRef.current?.(uid);
    },
    onSignedOut: () => {
      handleSignedOutRef.current?.();
    }
  });

  // 2. Watchlist Manager
  const watchlist = useWatchlistManager({
    userId: auth.user?.id,
    extraStreamSymbols: holdingStreamSymbols,
    onTickReceived: (tick) => {
      applyPortfolioTickRef.current?.(tick);
    }
  });

  // 3. Alerts Manager
  const alerts = useAlertsManager({
    userId: auth.user?.id
  });

  // 4. Portfolio & Demat Broker Metrics
  const portfolio = usePortfolioMetrics({
    getAuthHeaders: auth.getAuthHeaders,
    userId: auth.user?.id,
    onDematSynced: (uid) => {
      watchlist.loadWatchlistData(uid);
    }
  });

  applyPortfolioTickRef.current = portfolio.applyTickToHoldings;

  useEffect(() => {
    const syms = portfolio.holdings
      .map((h) => (h.full_symbol || h.symbol || "").trim().toUpperCase())
      .filter(Boolean);
    const nextKey = Array.from(new Set(syms)).sort().join(",");
    setHoldingStreamSymbols((prev) => (prev.join(",") === nextKey ? prev : (nextKey ? nextKey.split(",") : [])));
  }, [portfolio.holdings]);

  // Wire callbacks — single-RTT /api/v1/bootstrap aggregator with clean fallback
  loadUserDataRef.current = async (uid: string) => {
    try {
      const headers = await auth.getAuthHeaders();
      const res = await fetch(`/api/v1/bootstrap?user_id=${encodeURIComponent(uid)}`, {
        headers,
        signal: AbortSignal.timeout(8000),
      });
      if (res.ok) {
        const boot = await res.json();
        if (boot?.status === "success") {
          portfolio.hydrateFromBootstrap(boot);
          alerts.hydrateAlertsFromBootstrap(boot.alerts || []);
          watchlist.hydrateWatchlistFromBootstrap(boot.watchlist || []);
          return;
        }
      }
    } catch {}

    portfolio.loadPortfolioData(uid);
    alerts.loadAlertsData(uid);
    watchlist.loadWatchlistData(uid);
    portfolio.loadProfileData(uid);
    portfolio.loadPaperPortfolio(uid);
    portfolio.loadTradeOrders(uid);
  };

  handleSignedOutRef.current = () => {
    portfolio.setHoldings([]);
    portfolio.setTotalValue(0);
    portfolio.setTotalInvested(0);
    portfolio.setTotalPnl(0);
    portfolio.setTotalPnlPct(0);
    alerts.setAlerts([]);
    watchlist.setWatchlist([]);
  };

  // Responsive Terminal Breakpoint (>= 1024px 3-pane desktop vs <= 430px mobile frame)
  useEffect(() => {
    if (typeof window === "undefined") return;
    const mq = window.matchMedia("(min-width: 1024px)");
    const update = () => setIsDesktop(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  // Auto-capture broker OAuth ?apisession= query param or stashed sessionStorage token
  useEffect(() => {
    if (!auth.user?.id || typeof window === "undefined") return;
    const urlParams = new URLSearchParams(window.location.search);
    const urlSession = urlParams.get("apisession") || urlParams.get("request_token");
    const stashed = sessionStorage.getItem("stokvigil_pending_apisession");
    const captured = urlSession || stashed;
    if (!captured) return;

    sessionStorage.removeItem("stokvigil_pending_apisession");
    if (urlSession) {
      urlParams.delete("apisession");
      urlParams.delete("request_token");
      const cleanQuery = urlParams.toString();
      const nextUrl = `${window.location.pathname}${cleanQuery ? `?${cleanQuery}` : ""}${window.location.hash}`;
      window.history.replaceState({}, "", nextUrl);
    }

    (async () => {
      await portfolio.saveKey(captured);
      setBrokerAuthToast("⚡ Broker session captured & encrypted automatically.");
      setTimeout(() => setBrokerAuthToast(null), 5000);
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auth.user?.id]);

  // Initial Market FII/DII Data
  useEffect(() => {
    const fetchFiiDii = async () => {
      try {
        const res = await fetch(`${BACKEND_URL}/api/market/fii-dii-flows`);
        if (res.ok) {
          const data = await res.json();
          setFiiDiiFlows(data);
        }
      } catch (e) {
        console.debug("FII/DII fetch error", e);
      }
    };
    fetchFiiDii();
  }, []);

  // Desktop Keyboard Hotkeys (B: Buy, S: Sell, C: Chart, Esc: Close)
  useEffect(() => {
    if (typeof window === "undefined") return;
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (target?.isContentEditable || auth.screen === "auth") return;

      const key = e.key.toLowerCase();
      if (key === "escape") {
        setShowTradeModal(false);
        setSelectedStock(null);
        setChartingSymbol(null);
        return;
      }

      const active = inspectorStock || selectedStock || portfolio.holdings[0];
      if (!active || !isDesktop) return;

      if (key === "b" || key === "s") {
        e.preventDefault();
        setTradeData({
          symbol: active.symbol,
          price: active.price,
          type: key === "b" ? "BUY" : "SELL",
          target: active.target && active.target !== "--" ? active.target : "--",
          sl: active.sl && active.sl !== "--" ? active.sl : "--",
        });
        setLimitPrice(active.price > 0 ? active.price.toFixed(2) : "0");
        setOrderQty(active.qty || 10);
        setShowTradeModal(true);
      } else if (key === "c") {
        e.preventDefault();
        setChartingSymbol(active.clean_symbol || active.symbol);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [auth.screen, isDesktop, inspectorStock, selectedStock, portfolio.holdings]);

  // Trade Execution Handler
  const executeTrade = async () => {
    if (!tradeData) return;
    setOrderSending(true);
    if (auth.user?.id) {
      try {
        const headers = await auth.getAuthHeaders();
        const idempotencyKey = `${auth.user.id}-${tradeData.symbol}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        const res = await fetch(`${BACKEND_URL}/api/v1/orders/place`, {
          method: "POST",
          headers: {
            ...headers,
            "X-Idempotency-Key": idempotencyKey
          },
          body: JSON.stringify({
            user_id: auth.user.id,
            symbol: tradeData.symbol,
            action: tradeData.type,
            order_type: orderType,
            quantity: orderQty,
            price: (orderType === "LIMIT" || orderType === "SL-L") ? parseFloat(limitPrice) || 0.0 : 0.0,
            trigger_price: orderType === "SL-L" ? parseFloat(stopLossPriceInput) || 0.0 : undefined,
            target_price: (parseFloat(targetPriceInput) || 0) > 0 ? parseFloat(targetPriceInput) : undefined,
            stop_loss_price: (parseFloat(stopLossPriceInput) || 0) > 0 ? parseFloat(stopLossPriceInput) : undefined,
            create_oco_bracket: orderType !== "SL-L" && (parseFloat(targetPriceInput) || 0) > 0 && (parseFloat(stopLossPriceInput) || 0) > 0,
            is_paper: isPaperMode,
            auto_trail_sl: orderType === "SL-L" ? autoTrailSl : false,
            idempotency_key: idempotencyKey
          })
        });
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          const errMsg = errData.detail || errData.message || `Order rejected (HTTP ${res.status})`;
          alert(`⚠️ Order Rejection: ${errMsg}`);
          setOrderSending(false);
          return;
        }
        portfolio.loadTradeOrders(auth.user.id);
        if (isPaperMode) portfolio.loadPaperPortfolio(auth.user.id);
      } catch (e: any) {
        console.warn("Trade order execution:", e);
        alert(`❌ Network / Server Error: ${e.message || "Failed to place order."}`);
        setOrderSending(false);
        return;
      }
    }
    setOrderSending(false);
    setOrderSent(true);
  };

  const handlePlaceOrderFromStock = (stock: HoldingItem) => {
    const isSell = stock.signalType === "sell";
    const cleanTarget = (stock.target && stock.target !== "--") ? stock.target.replace(/[^\d.]/g, "") : "";
    const cleanSl = (stock.sl && stock.sl !== "--") ? stock.sl.replace(/[^\d.]/g, "") : "";
    setTradeData({
      symbol: stock.symbol,
      price: stock.price,
      type: isSell ? "SELL" : "BUY",
      target: stock.target && stock.target !== "--" ? stock.target : "--",
      sl: stock.sl && stock.sl !== "--" ? stock.sl : "--",
      isCircuitLocked: (stock as any).isCircuitLocked,
      circuitLockType: (stock as any).circuitLockType,
    });
    setTargetPriceInput(cleanTarget);
    setStopLossPriceInput(cleanSl);
    setOrderQty(stock.qty || 10);
    setLimitPrice(stock.price > 0 ? stock.price.toFixed(2) : "0");
    setShowTradeModal(true);
    setSelectedStock(null);
  };

  const handleOpenTradeModalFromWatchlist = (stock: { symbol: string; price: number; type: "BUY" | "SELL"; target: string; sl: string; qty?: number; isCircuitLocked?: boolean; circuitLockType?: string | null }) => {
    const cleanTarget = (stock.target && stock.target !== "--") ? stock.target.replace(/[^\d.]/g, "") : "";
    const cleanSl = (stock.sl && stock.sl !== "--") ? stock.sl.replace(/[^\d.]/g, "") : "";
    setTradeData({
      symbol: stock.symbol,
      price: stock.price,
      type: stock.type,
      target: stock.target && stock.target !== "--" ? stock.target : "--",
      sl: stock.sl && stock.sl !== "--" ? stock.sl : "--",
      isCircuitLocked: stock.isCircuitLocked,
      circuitLockType: stock.circuitLockType,
    });
    setTargetPriceInput(cleanTarget);
    setStopLossPriceInput(cleanSl);
    setOrderQty(stock.qty || 10);
    setLimitPrice(stock.price > 0 ? stock.price.toFixed(2) : "0");
    setShowTradeModal(true);
  };

  // ─────────────────────────────────────────────
  // AUTHENTICATION SCREEN
  // ─────────────────────────────────────────────
  if (auth.screen === "auth" && !isDemoMode) {
    return (
      <AuthScreen
        authTab={auth.authTab}
        setAuthTab={auth.setAuthTab}
        doGoogleOAuth={auth.doGoogleOAuth}
        name={auth.name}
        setName={auth.setName}
        email={auth.email}
        setEmail={auth.setEmail}
        password={auth.password}
        setPassword={auth.setPassword}
        showAuthPassword={auth.showAuthPassword}
        setShowAuthPassword={auth.setShowAuthPassword}
        setShowForgotModal={auth.setShowForgotModal}
        tncAccepted={auth.tncAccepted}
        setTncAccepted={auth.setTncAccepted}
        showTnc={auth.showTnc}
        setShowTnc={auth.setShowTnc}
        authError={auth.authError}
        authSuccess={auth.authSuccess}
        doAuth={auth.doAuth}
        loading={auth.loading}
        onTryDemo={() => {
          setIsDemoMode(true);
          setIsPaperMode(true);
          portfolio.setIsPortfolioVisible(true);
        }}
      />
    );
  }

  // ─────────────────────────────────────────────
  // MAIN AUTHENTICATED APP VIEW
  // ─────────────────────────────────────────────
  const rootStyle: React.CSSProperties = {
    minHeight: "100vh",
    position: "relative",
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    justifyContent: "center",
    padding: isDesktop ? "14px 18px" : "0",
    gap: isDesktop ? 14 : 0,
  };

  const phoneStyle: React.CSSProperties = {
    width: "100%",
    maxWidth: isDesktop ? 1420 : 440,
    height: isDesktop ? "calc(100dvh - 96px)" : "100dvh",
    maxHeight: isDesktop ? "calc(100dvh - 96px)" : "100dvh",
    borderRadius: isDesktop ? 30 : 0,
    display: "flex",
    flexDirection: "column",
    position: "relative",
    overflow: "hidden",
  };

  const navH = 66;
  const activeInspector: HoldingItem | null = inspectorStock || selectedStock || portfolio.holdings[0] || null;

  const NavItem = ({ id, label, icon }: { id: typeof tab; label: string; icon: (active: boolean, color: string) => React.ReactNode }) => {
    const isActive = tab === id;
    const color = isActive ? "#0E0D0C" : C.gray1;
    return (
      <button onClick={() => setTab(id)} style={{
        flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 3,
        background: "none", border: "none", cursor: "pointer", padding: "4px 0",
        transition: "all 0.2s cubic-bezier(0.16,1,0.3,1)",
      }}>
        <div style={{
          width: 36, height: 32, borderRadius: 999,
          background: isActive ? C.cyan : "transparent",
          boxShadow: isActive ? `0 0 18px ${C.amberGlow}` : "none",
          display: "flex", alignItems: "center", justifyContent: "center",
          transition: "all 0.2s cubic-bezier(0.16,1,0.3,1)",
        }}>
          {icon(isActive, color)}
        </div>
        <span style={{ fontSize: 10, fontWeight: isActive ? 800 : 600, color: isActive ? C.white : C.gray2, letterSpacing: "0.02em" }}>{label}</span>
      </button>
    );
  };

  const centerTabContent = (
    <DraggableVerticalCanvas className="no-scrollbar" style={{ flex: 1, overflowY: "auto", padding: isDesktop ? (tab === "home" ? "18px 22px 22px" : "4px 6px 20px") : "16px 16px 20px" }}>
      {/* HOME PORTFOLIO TAB */}
      {tab === "home" && (
        <HomeTab
          user={isDemoMode ? { name: "Guest Trader", email: "demo@stokvigil.ai" } : auth.user}
          fiiDiiFlows={fiiDiiFlows}
          isPortfolioVisible={portfolio.isPortfolioVisible}
          setIsPortfolioVisible={portfolio.setIsPortfolioVisible}
          totalValue={isDemoMode ? 206074.5 : portfolio.totalValue}
          totalInvested={isDemoMode ? 200000 : portfolio.totalInvested}
          totalPnl={isDemoMode ? 6074.5 : portfolio.totalPnl}
          totalPnlPct={isDemoMode ? 3.04 : portfolio.totalPnlPct}
          hasCredentials={portfolio.hasCredentials}
          holdings={isDemoMode ? DEMO_HOLDINGS : portfolio.holdings}
          watchlist={watchlist.watchlist}
          alerts={alerts.alerts}
          paperPortfolio={isDemoMode ? { total_portfolio_value: 206074.5, paper_cash_balance: 200000, total_pnl: 6074.5, total_pnl_percent: 3.04, holdings: DEMO_HOLDINGS.map(h => ({ symbol: h.symbol, quantity: h.qty, avg_price: h.avg, current_price: h.price, pnl: h.pnl, pnl_percent: h.pnlPct, exchange: "NSE" })) } : portfolio.paperPortfolio}
          portfolioHeat={isDemoMode ? { heat_pct: 14 } : portfolio.portfolioHeat}
          activeStock={activeInspector || (isDemoMode ? DEMO_HOLDINGS[0] : null)}
          isPaperMode={isPaperMode}
          onSelectInspector={(stock) => setInspectorStock(stock)}
          onQuickTrade={(stock, side, mode, paper) => {
            setOrderType(mode || "LIMIT");
            setIsPaperMode(Boolean(paper));
            handleOpenTradeModalFromWatchlist({
              symbol: stock.symbol,
              price: stock.price,
              type: side,
              target: stock.target || "--",
              sl: stock.sl || "--",
              qty: stock.qty || 10,
            });
          }}
          onOpenChart={(sym) => setChartingSymbol(sym)}
          onViewAllSignals={() => setTab("alerts")}
          openKeyModal={() => portfolio.openKeyModal()}
          setSelectedStock={(stock) => {
            if (isDesktop) setInspectorStock(stock);
            setSelectedStock(stock);
          }}
        />
      )}

      {/* ALERTS TAB WITH FILTER PILLS */}
      {tab === "alerts" && (
        <AlertsTab
          alerts={alerts.alerts}
          alertFilter={alerts.alertFilter}
          setAlertFilter={alerts.setAlertFilter}
          setTab={setTab}
          expandedRadarId={alerts.expandedRadarId}
          setExpandedRadarId={alerts.setExpandedRadarId}
          setChartingSymbol={setChartingSymbol}
          setSharingAlert={alerts.setSharingAlert}
        />
      )}

      {/* WATCHLIST TAB */}
      {tab === "watchlist" && (
        <WatchlistTab
          watchlist={watchlist.watchlist}
          holdings={portfolio.holdings}
          dematAutoSync={portfolio.dematAutoSync}
          toggleDematAutoSync={portfolio.toggleDematAutoSync}
          ticker={watchlist.ticker}
          handleStockChange={watchlist.handleStockChange}
          tickerSuggestions={watchlist.tickerSuggestions}
          setTickerSuggestions={watchlist.setTickerSuggestions}
          addStock={watchlist.addStock}
          removeTicker={watchlist.removeTicker}
          onOpenTradeModal={handleOpenTradeModalFromWatchlist}
          flashMap={watchlist.flashMap}
          isStreamActive={watchlist.isStreamActive}
        />
      )}

      {/* SETTINGS TAB */}
      {tab === "settings" && (
        <SettingsTab
          user={auth.user}
          openKeyModal={() => portfolio.openKeyModal()}
          executionMode={portfolio.executionMode}
          setExecutionMode={portfolio.setExecutionMode}
          updatePreference={portfolio.updatePreference}
          telegramChatId={portfolio.telegramChatId}
          setTelegramChatId={portfolio.setTelegramChatId}
          telegramSaved={portfolio.telegramSaved}
          setTelegramSaved={portfolio.setTelegramSaved}
          setTelegramEnabled={portfolio.setTelegramEnabled}
          alertSensitivity={portfolio.alertSensitivity}
          setAlertSensitivity={portfolio.setAlertSensitivity}
          fcmEnabled={portfolio.fcmEnabled}
          toggleFcm={portfolio.toggleFcm}
          setForgotEmail={auth.setForgotEmail}
          setShowForgotModal={auth.setShowForgotModal}
          setDeleteConfirmText={auth.setDeleteConfirmText}
          setShowDeleteModal={auth.setShowDeleteModal}
          doSignOut={auth.doSignOut}
          onOpenLedger={() => setTab("ledger")}
          onOpenBacktest={() => setTab("backtest")}
          onOpenOrders={() => {
            if (auth.user?.id) {
              portfolio.loadTradeOrders(auth.user.id);
              portfolio.loadPaperPortfolio(auth.user.id);
            }
            setTab("orders");
          }}
          onOpenOptionsPayoff={() => setTab("options")}
          connectedBroker={portfolio.connectedBroker}
          maxDailyLossInr={portfolio.maxDailyLossInr}
          maxPortfolioHeatPct={portfolio.maxPortfolioHeatPct}
          tradingCapitalInr={portfolio.tradingCapitalInr}
        />
      )}

      {/* OPTIONS PAYOFF & GREEKS TAB */}
      {tab === "options" && (
        <OptionsPayoffView
          onBack={() => setTab("settings")}
          userId={auth.user?.id}
          connectedBroker={portfolio.connectedBroker}
          getAuthHeaders={auth.getAuthHeaders}
          onBasketPlaced={() => {
            if (auth.user?.id) portfolio.loadTradeOrders(auth.user.id);
          }}
        />
      )}

      {/* ORDERS & PAPER SANDBOX OMS TAB */}
      {tab === "orders" && (
        <OrdersLedgerView
          orders={portfolio.tradeOrders}
          paperPortfolio={portfolio.paperPortfolio}
          slippageSummary={portfolio.slippageSummary}
          portfolioHeat={portfolio.portfolioHeat}
          onBack={() => setTab("settings")}
          onRefresh={() => {
            if (auth.user?.id) {
              portfolio.loadTradeOrders(auth.user.id);
              portfolio.loadPaperPortfolio(auth.user.id);
            }
          }}
          onModifyOrder={(orderId, price, triggerPrice) =>
            auth.user?.id ? portfolio.modifyTradeOrder(auth.user.id, orderId, price, triggerPrice) : Promise.resolve(false)
          }
          onCancelOrder={(orderId) =>
            auth.user?.id ? portfolio.cancelTradeOrder(auth.user.id, orderId) : Promise.resolve(false)
          }
          onResetPaper={() =>
            auth.user?.id ? portfolio.resetPaperPortfolio(auth.user.id) : Promise.resolve()
          }
        />
      )}

      {/* AUDIT LEDGER TAB */}
      {tab === "ledger" && (
        <div className="anim-fadeup" style={{ paddingBottom: 24 }}>
          <AuditLedgerView onBack={() => setTab("settings")} />
        </div>
      )}

      {/* STRATEGY BACKTESTER TAB */}
      {tab === "backtest" && (
        <div className="anim-fadeup" style={{ paddingBottom: 24 }}>
          <BacktestView initialSymbol={backtestSymbol} onBack={() => setTab("settings")} authToken={auth.authToken} userId={auth.user?.id} />
        </div>
      )}
    </DraggableVerticalCanvas>
  );

  const desktopDockTabs: Array<{ id: typeof tab; label: string; icon: React.ReactNode }> = [
    {
      id: "home",
      label: "StokVigil Desk",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="3" width="7" height="7" rx="1.8" />
          <rect x="14" y="3" width="7" height="7" rx="1.8" />
          <rect x="3" y="14" width="7" height="7" rx="1.8" />
          <rect x="14" y="14" width="7" height="7" rx="1.8" />
        </svg>
      ),
    },
    {
      id: "alerts",
      label: "Alerts & Signals",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </svg>
      ),
    },
    {
      id: "watchlist",
      label: "Watchlist & Radar",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <path d="M3 17l6-6 4 4 8-8" />
          <path d="M17 7h4v4" />
        </svg>
      ),
    },
    {
      id: "orders",
      label: "Orders & Practice Trades",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <rect x="5" y="4" width="14" height="17" rx="2" />
          <path d="M9 9h6M9 13h6M9 17h4" />
        </svg>
      ),
    },
    {
      id: "backtest",
      label: "Backtest & Rules",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <path d="M9 3h6M10 3v5l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3" />
        </svg>
      ),
    },
    {
      id: "options",
      label: "F&O Payoff",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <path d="M3 18c4-8 7-12 9-12s5 4 9 12" />
          <path d="M3 12h18" strokeDasharray="3 3" />
        </svg>
      ),
    },
    {
      id: "ledger",
      label: "Audit Ledger",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      ),
    },
    {
      id: "settings",
      label: "Settings",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.08a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.08a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      ),
    },
  ];

  return (
    <div className="ambient-glass-scene" style={rootStyle}>
      <AmbientGlassBackdrop />
      {/* Detached Floating Top Command Bar (Desktop Web App) */}
      {isDesktop && (
        <div className="glass-pill" style={{
          width: "100%",
          maxWidth: 1360,
          borderRadius: 999,
          padding: "7px 16px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 14,
          position: "relative",
          zIndex: 40,
        }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, paddingRight: 6 }}>
              <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#FB7185" }} />
              <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#FACC15" }} />
              <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#34D399" }} />
            </div>
            <TradingAILogo size={28} />
            <div style={{ fontWeight: 900, fontSize: 14, color: C.white, letterSpacing: "-0.3px" }}>
              StokVigil <span style={{ background: `linear-gradient(135deg, ${C.gold}, ${C.cyan})`, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>Desk</span>
            </div>
          </div>

          <button
            onClick={() => setTab("watchlist")}
            style={{
              flex: 1, maxWidth: 380,
              background: "rgba(255,248,238,0.07)", border: `1px solid ${C.border}`,
              borderRadius: 999, padding: "6px 14px",
              display: "flex", alignItems: "center", justifyContent: "space-between",
              color: C.gray1, fontSize: 11.5, fontWeight: 600, cursor: "pointer",
            }}
          >
            <span>app.stokvigil.ai</span>
            <span style={{ fontSize: 10, fontWeight: 800, color: C.gold, background: "rgba(250,204,21,0.14)", borderRadius: 999, padding: "2px 8px" }}>
              {isPaperMode ? "₹2L PAPER" : "NSE LIVE"}
            </span>
          </button>

          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <button onClick={() => {
              if (isDemoMode) {
                setIsDemoMode(false);
                auth.setScreen("auth");
                return;
              }
              portfolio.openKeyModal();
            }} title={isDemoMode ? "Exit Demo & Sign In for Live Demat" : portfolio.hasCredentials ? "Real-time broker feed connected" : "Running on fallback feed. Click to connect broker."} style={{
              background: isDemoMode ? "rgba(250,204,21,0.16)" : portfolio.hasCredentials ? "rgba(52,211,153,0.14)" : "rgba(249,115,22,0.16)",
              border: `1px solid ${isDemoMode ? C.borderGold : portfolio.hasCredentials ? "rgba(52,211,153,0.38)" : C.borderCyan}`,
              borderRadius: 999, padding: "5px 12px",
              color: isDemoMode ? C.gold : portfolio.hasCredentials ? C.emerald : C.gold,
              fontSize: 11, fontWeight: 800, cursor: "pointer",
              display: "flex", alignItems: "center", gap: 6,
            }}>
              <span style={{ width: 6, height: 6, borderRadius: "50%", background: isDemoMode ? C.gold : portfolio.hasCredentials ? C.emerald : C.cyan }} />
              {isDemoMode ? "Demo Mode · Sign In" : portfolio.hasCredentials ? `${portfolio.connectedBroker?.toUpperCase() || "LIVE"}` : "Connect Broker"}
            </button>
            <button
              onClick={() => { setIsDemoMode(false); auth.doSignOut(); }}
              title={isDemoMode ? "Exit Demo" : "Sign Out"}
              style={{
                background: "rgba(251,113,133,0.12)", border: "1px solid rgba(251,113,133,0.32)",
                borderRadius: 999, width: 30, height: 30, color: C.rose, cursor: "pointer",
                display: "flex", alignItems: "center", justifyContent: "center",
              }}
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
                <path d="M9 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V5C3 4.46957 3.21071 3.96086 3.58579 3.58579C3.96086 3.21071 4.46957 3 5 3H9" stroke={C.rose} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
                <path d="M16 17L21 12L16 7" stroke={C.rose} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
                <path d="M21 12H9" stroke={C.rose} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </button>
          </div>
        </div>
      )}

      <div style={{ width: "100%", maxWidth: isDesktop ? 1420 : 440, display: "flex", alignItems: "center", gap: isDesktop ? 16 : 0, position: "relative", zIndex: 1 }}>
        {/* Detached Floating Vertical Pill Dock (Desktop Left Sidebar) */}
        {isDesktop && (
          <aside className="glass-pill" style={{
            borderRadius: 999,
            padding: "12px 8px",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
            flexShrink: 0,
            zIndex: 35,
          }}>
            {desktopDockTabs.map((item) => {
              const active = tab === item.id;
              return (
                <GlassOrbButton
                  key={item.id}
                  title={item.label}
                  active={active}
                  size={40}
                  onClick={() => {
                    if (item.id === "orders" && auth.user?.id) {
                      portfolio.loadTradeOrders(auth.user.id);
                      portfolio.loadPaperPortfolio(auth.user.id);
                    }
                    setTab(item.id);
                  }}
                  icon={item.icon}
                />
              );
            })}
          </aside>
        )}

      <div className={isDesktop ? "glass-shell" : ""} style={phoneStyle}>
        {/* Mobile Sticky Frosted Header */}
        {!isDesktop && (
          <div className="glass-pill" style={{
            position: "sticky", top: 0, zIndex: 40, height: 60,
            borderRadius: "0 0 22px 22px", borderTop: "none",
            display: "flex", alignItems: "center", justifyContent: "space-between",
            padding: "0 16px",
          }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <TradingAILogo size={34} />
              <div>
                <div style={{ fontWeight: 900, fontSize: 15, color: C.white, letterSpacing: "-0.3px" }}>
                  StokVigil <span style={{ background: `linear-gradient(135deg, ${C.gold}, ${C.cyan})`, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>AI</span>
                </div>
                <div className="pulse-live" style={{ display: "flex", alignItems: "center", gap: 5, marginTop: 1 }}>
                  <div style={{ width: 6, height: 6, borderRadius: "50%", background: C.emerald, boxShadow: `0 0 8px ${C.emerald}` }} />
                  <span style={{ fontSize: 9.5, color: C.emerald, fontWeight: 800 }}>NSE/BSE LIVE</span>
                </div>
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <button onClick={() => portfolio.openKeyModal()} style={{
                background: portfolio.hasCredentials ? "rgba(52,211,153,0.14)" : "rgba(249,115,22,0.14)",
                border: `1px solid ${portfolio.hasCredentials ? "rgba(52,211,153,0.35)" : C.borderCyan}`,
                borderRadius: 999, padding: "5px 10px",
                color: portfolio.hasCredentials ? C.emerald : C.gold,
                fontSize: 10.5, fontWeight: 800, cursor: "pointer",
              }}>
                {portfolio.hasCredentials ? (portfolio.connectedBroker?.toUpperCase() || "LIVE") : "Connect"}
              </button>
              <button
                onClick={() => { setIsDemoMode(false); auth.doSignOut(); }}
                title="Sign Out"
                style={{
                  background: "rgba(251,113,133,0.12)", border: "1px solid rgba(251,113,133,0.3)",
                  borderRadius: 999, width: 30, height: 30, color: C.rose, cursor: "pointer",
                  display: "flex", alignItems: "center", justifyContent: "center",
                }}
              >
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
                  <path d="M9 21H5C4.46957 21 3.96086 20.7893 3.58579 20.4142C3.21071 20.0391 3 19.5304 3 19V5C3 4.46957 3.21071 3.96086 3.58579 3.58579C3.96086 3.21071 4.46957 3 5 3H9" stroke={C.rose} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
                  <path d="M16 17L21 12L16 7" stroke={C.rose} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
                  <path d="M21 12H9" stroke={C.rose} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
              </button>
            </div>
          </div>
        )}

        {/* Broker OAuth Auto-Capture Confirmation Toast */}
        {brokerAuthToast && (
          <div style={{
            background: "rgba(52,211,153,0.16)",
            borderBottom: "1px solid rgba(52,211,153,0.4)",
            color: C.emerald,
            fontSize: 11.5,
            fontWeight: 800,
            padding: "7px 16px",
            textAlign: "center",
          }}>
            {brokerAuthToast}
          </div>
        )}

        {/* Responsive Workspace: Sample-1 Bento Desk on Home OR 3-Pane Terminal on Analytical Tabs */}
        {isDesktop ? (
          tab === "home" ? (
            <div className="custom-scroll" style={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflowY: "auto" }}>
              {centerTabContent}
            </div>
          ) : (
            <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "260px minmax(0, 1fr) 330px", gridTemplateRows: "minmax(0, 1fr)", gap: 14, padding: "16px 18px", overflow: "hidden" }}>
            {/* Left Rail: Live Market & Holdings Quick Switcher */}
            <div className="custom-scroll glass-card" style={{ minHeight: 0, borderRadius: 24, padding: 12, overflowY: "auto", display: "flex", flexDirection: "column", gap: 9 }}>
              <div style={{ fontSize: 10.5, fontWeight: 900, color: C.gray2, letterSpacing: "0.06em", padding: "2px 4px", flexShrink: 0 }}>
                LIVE WATCHLIST & HOLDINGS
              </div>
              {portfolio.holdings.map((h) => (
                <div
                  key={`rail-h-${h.symbol}`}
                  onClick={() => setInspectorStock(h)}
                  style={{
                    background: activeInspector?.symbol === h.symbol ? "rgba(249,115,22,0.16)" : "rgba(255,255,255,0.03)",
                    border: `1px solid ${activeInspector?.symbol === h.symbol ? C.borderCyan : C.border}`,
                    borderRadius: 14,
                    padding: "9px 11px",
                    cursor: "pointer",
                    boxShadow: activeInspector?.symbol === h.symbol ? `0 0 18px rgba(249,115,22,0.18)` : "none",
                  }}
                >
                  <div className="tabular-nums" style={{ display: "flex", justifyContent: "space-between", fontSize: 12, fontWeight: 800, color: C.white }}>
                    <span>{h.clean_symbol || h.symbol}</span>
                    <span>₹{Number(h.price || 0).toLocaleString("en-IN")}</span>
                  </div>
                  <div className="tabular-nums" style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: (h.changePct ?? h.pnlPct ?? 0) >= 0 ? C.emerald : C.rose, marginTop: 2 }}>
                    <span>Qty {h.qty}</span>
                    <span>{(h.changePct ?? h.pnlPct ?? 0) >= 0 ? "+" : ""}{(h.changePct ?? h.pnlPct ?? 0).toFixed(2)}%</span>
                  </div>
                </div>
              ))}
              {watchlist.watchlist.map((w: any) => (
                <div
                  key={`rail-w-${w.symbol}`}
                  onClick={() => {
                    const sym = (w.symbol || "").replace(/\.(NS|BO)$/i, "");
                    setInspectorStock({
                      symbol: w.symbol,
                      clean_symbol: sym,
                      name: w.name || sym,
                      qty: 0,
                      avg: w.price || 0,
                      price: w.price || 0,
                      pnl: 0,
                      pnlPct: w.change || 0,
                      changePct: w.change || 0,
                      dayHigh: w.dayHigh ?? null,
                      dayLow: w.dayLow ?? null,
                      high52: null,
                      signal: w.signal || "HOLD",
                      signalType: w.signalType || "neutral",
                      target: w.target || "--",
                      sl: w.sl || "--",
                      sector: "NSE/BSE",
                    });
                  }}
                  style={{
                    background: "rgba(255,255,255,0.025)",
                    border: `1px solid ${C.border}`,
                    borderRadius: 14,
                    padding: "8px 11px",
                    cursor: "pointer",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 800, color: C.white, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{(w.symbol || "").replace(/\.(NS|BO)$/i, "")}</div>
                    <div style={{ fontSize: 10, color: C.gray2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{w.signal || "MONITOR"}</div>
                  </div>
                  <div className="tabular-nums" style={{ textAlign: "right", flexShrink: 0 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 800, color: C.white }}>₹{Number(w.price || 0).toLocaleString("en-IN")}</div>
                    <div style={{ fontSize: 10, color: (w.change || 0) >= 0 ? C.emerald : C.rose }}>
                      {(w.change || 0) >= 0 ? "+" : ""}{Number(w.change || 0).toFixed(2)}%
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Center Stage */}
            <div style={{ minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden" }}>
              {centerTabContent}
            </div>

            {/* Right Rail: Live Stock Inspector + 4 Circular Action Orbs */}
            <div className="custom-scroll glass-card" style={{ minHeight: 0, borderRadius: 24, padding: 14, overflowY: "auto", display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ fontSize: 10.5, fontWeight: 900, color: C.gray2, letterSpacing: "0.06em" }}>
                STOCK INSPECTOR & EXECUTION
              </div>
              {activeInspector ? (
                <>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div style={{ fontSize: 17, fontWeight: 900, color: C.white, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{activeInspector.clean_symbol || activeInspector.symbol}</div>
                      <div style={{ fontSize: 10.5, color: C.gray1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{activeInspector.name}</div>
                    </div>
                    <div className="tabular-nums" style={{ textAlign: "right", flexShrink: 0 }}>
                      <div style={{ fontSize: 17, fontWeight: 900, color: C.white }}>₹{Number(activeInspector.price || 0).toLocaleString("en-IN")}</div>
                      <div style={{ fontSize: 10.5, fontWeight: 800, color: (activeInspector.changePct ?? activeInspector.pnlPct ?? 0) >= 0 ? C.emerald : C.rose }}>
                        {(activeInspector.changePct ?? activeInspector.pnlPct ?? 0) >= 0 ? "+" : ""}{(activeInspector.changePct ?? activeInspector.pnlPct ?? 0).toFixed(2)}%
                      </div>
                    </div>
                  </div>

                  {/* 4 Circular Glass Quick-Action Orbs (Buy / Sell / SL-L / Paper) */}
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 6, padding: "4px 0" }}>
                    <GlassOrbButton
                      label="Buy"
                      accentColor={C.emerald}
                      icon={<span style={{ fontSize: 13, fontWeight: 900 }}>B</span>}
                      onClick={() => {
                        setOrderType("LIMIT");
                        setIsPaperMode(false);
                        handleOpenTradeModalFromWatchlist({
                          symbol: activeInspector.symbol,
                          price: activeInspector.price,
                          type: "BUY",
                          target: activeInspector.target || "--",
                          sl: activeInspector.sl || "--",
                          qty: activeInspector.qty || 10,
                        });
                      }}
                    />
                    <GlassOrbButton
                      label="Sell"
                      accentColor={C.rose}
                      icon={<span style={{ fontSize: 13, fontWeight: 900 }}>S</span>}
                      onClick={() => {
                        setOrderType("LIMIT");
                        setIsPaperMode(false);
                        handleOpenTradeModalFromWatchlist({
                          symbol: activeInspector.symbol,
                          price: activeInspector.price,
                          type: "SELL",
                          target: activeInspector.target || "--",
                          sl: activeInspector.sl || "--",
                          qty: activeInspector.qty || 10,
                        });
                      }}
                    />
                    <GlassOrbButton
                      label="SL-L"
                      accentColor={C.gold}
                      icon={<span style={{ fontSize: 11, fontWeight: 900 }}>SL</span>}
                      onClick={() => {
                        setOrderType("SL-L");
                        handlePlaceOrderFromStock(activeInspector);
                      }}
                    />
                    <GlassOrbButton
                      label="Paper"
                      accentColor={C.white}
                      icon={<span style={{ fontSize: 11, fontWeight: 900 }}>₹2L</span>}
                      onClick={() => {
                        setIsPaperMode(true);
                        handlePlaceOrderFromStock(activeInspector);
                      }}
                    />
                  </div>

                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <div className="glass-card" style={{ borderRadius: 14, padding: 10 }}>
                      <div style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>TARGET</div>
                      <div className="tabular-nums" style={{ fontSize: 13, fontWeight: 900, color: C.emerald }}>{activeInspector.target || "--"}</div>
                    </div>
                    <div className="glass-card" style={{ borderRadius: 14, padding: 10 }}>
                      <div style={{ fontSize: 9.5, color: C.gray2, fontWeight: 800 }}>STOP LOSS (SL-L)</div>
                      <div className="tabular-nums" style={{ fontSize: 13, fontWeight: 900, color: C.rose }}>{activeInspector.sl || "--"}</div>
                    </div>
                  </div>
                  <DepthLadder
                    symbol={activeInspector.clean_symbol || activeInspector.symbol}
                    exchange={activeInspector.exchange || "NSE"}
                    onSelectPrice={(price, side) => {
                      setTradeData({
                        symbol: activeInspector.symbol,
                        price,
                        type: side,
                        target: activeInspector.target && activeInspector.target !== "--" ? activeInspector.target : "--",
                        sl: activeInspector.sl && activeInspector.sl !== "--" ? activeInspector.sl : "--",
                      });
                      setOrderType("LIMIT");
                      setLimitPrice(price.toFixed(2));
                      setOrderQty(activeInspector.qty || 10);
                      setShowTradeModal(true);
                    }}
                  />
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <button
                      onClick={() => handlePlaceOrderFromStock(activeInspector)}
                      style={{
                        background: C.heroGradient,
                        color: C.inkDark, border: "1px solid rgba(255,255,255,0.38)", borderRadius: 999, padding: "11px 14px",
                        fontSize: 12.5, fontWeight: 900, cursor: "pointer",
                        boxShadow: `inset 0 1px 0 rgba(255,255,255,0.55), 0 8px 22px ${C.amberGlow}`,
                      }}
                    >
                      Place Protected Order
                    </button>
                    <button
                      onClick={() => setChartingSymbol(activeInspector.clean_symbol || activeInspector.symbol)}
                      className="glass-card"
                      style={{
                        color: C.white, borderRadius: 999, padding: "9px 12px", fontSize: 12, fontWeight: 800, cursor: "pointer",
                      }}
                    >
                      Open Lightweight Chart
                    </button>
                    <button
                      onClick={() => {
                        setBacktestSymbol(activeInspector.clean_symbol || activeInspector.symbol);
                        setTab("backtest");
                      }}
                      style={{
                        background: "rgba(250,204,21,0.12)", color: C.gold, border: `1px solid ${C.borderGold}`,
                        borderRadius: 999, padding: "9px 12px", fontSize: 12, fontWeight: 800, cursor: "pointer",
                      }}
                    >
                      Replay in Backtester
                    </button>
                  </div>
                  <div style={{ fontSize: 9.5, color: C.gray2, textAlign: "center", paddingTop: 2 }}>
                    Hotkeys: <b>[B]</b> Buy • <b>[S]</b> Sell • <b>[C]</b> Chart • <b>[Esc]</b> Close
                  </div>
                </>
              ) : (
                <div style={{ fontSize: 11.5, color: C.gray2 }}>Select any holding or watchlist symbol on the left rail to inspect Risk & Execution controls.</div>
              )}
            </div>
          </div>
          )
        ) : (
          centerTabContent
        )}

        {/* Detached Floating Bottom Pill Navigation (Mobile / Narrow Viewports) */}
        {!isDesktop && (
          <div style={{ position: "sticky", bottom: 10, zIndex: 40, padding: "0 12px 10px" }}>
            <div className="glass-pill" style={{
              height: navH,
              borderRadius: 999,
              display: "flex", alignItems: "stretch",
              padding: "0 8px",
            }}>
              <NavItem
                id="home"
                label="Home"
                icon={(_active, color) => (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                    <path d="M4 19V14M9 19V9M14 19V12M19 19V5" stroke={color} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/>
                    <line x1="2" y1="21" x2="22" y2="21" stroke={color} strokeWidth="2" strokeLinecap="round"/>
                  </svg>
                )}
              />
              <NavItem
                id="alerts"
                label="Alerts"
                icon={(_active, color) => (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                    <path d="M12 22C13.1 22 14 21.1 14 20H10C10 21.1 10.9 22 12 22ZM18 16V11C18 7.93 16.37 5.36 13.5 4.68V4C13.5 3.17 12.83 2.5 12 2.5C11.17 2.5 10.5 3.17 10.5 4V4.68C7.64 5.36 6 7.92 6 11V16L4 18V19H20V18L18 16Z" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  </svg>
                )}
              />
              <NavItem
                id="watchlist"
                label="Watchlist"
                icon={(_active, color) => (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                    <path d="M8 6H21M8 12H21M8 18H21M3 6H3.01M3 12H3.01M3 18H3.01" stroke={color} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/>
                  </svg>
                )}
              />
              <NavItem
                id="orders"
                label="Orders"
                icon={(_active, color) => (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                    <path d="M9 5H7C5.89543 5 5 5.89543 5 7V19C5 20.1046 5.89543 21 7 21H17C18.1046 21 19 20.1046 19 19V7C19 5.89543 18.1046 5 17 5H15M9 5C9 6.10457 9.89543 7 11 7H13C14.1046 7 15 6.10457 15 5M9 5C9 3.89543 9.89543 3 11 3H13C14.1046 3 15 3.89543 15 5M9 12H15M9 16H13" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                  </svg>
                )}
              />
              <NavItem
                id="settings"
                label="Settings"
                icon={(_active, color) => (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                    <path d="M12.22 2H11.78C11.13 2 10.6 2.45 10.5 3.09L10.28 4.54C9.69 4.79 9.14 5.12 8.64 5.51L7.22 4.96C6.6 4.72 5.9 4.97 5.58 5.53L5.36 5.91C5.04 6.47 5.17 7.19 5.67 7.6L6.78 8.52C6.66 9.12 6.6 9.74 6.6 10.37C6.6 11 6.66 11.62 6.78 12.22L5.67 13.14C5.17 13.55 5.04 14.27 5.36 14.83L5.58 15.21C5.9 15.77 6.6 16.02 7.22 15.78L8.64 15.23C9.14 15.62 9.69 15.95 10.28 16.2L10.5 17.65C10.6 18.29 11.13 18.74 11.78 18.74H12.22C12.87 18.74 13.4 18.29 13.5 17.65L13.72 16.2C14.31 15.95 14.86 15.62 15.36 15.23L16.78 15.78C17.4 16.02 18.1 15.77 18.42 15.21L18.64 14.83C18.96 14.27 18.83 13.55 18.33 13.14L17.22 12.22C17.34 11.62 17.4 11 17.4 10.37C17.4 9.74 17.34 9.12 17.22 8.52L18.33 7.6C18.83 7.19 18.96 6.47 18.64 5.91L18.42 5.53C18.1 4.97 17.4 4.72 16.78 4.96L15.36 5.51C14.86 5.12 14.31 4.79 13.72 4.54L13.5 3.09C13.4 2.45 12.87 2 12.22 2Z" stroke={color} strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"/>
                    <circle cx="12" cy="10.37" r="3" stroke={color} strokeWidth="1.9"/>
                  </svg>
                )}
              />
            </div>
          </div>
        )}

        {/* STOCK DETAIL MODAL */}
        {selectedStock && (
          <StockDetailModal
            selectedStock={selectedStock}
            onClose={() => setSelectedStock(null)}
            onPlaceOrder={handlePlaceOrderFromStock}
            onOpenBacktest={(sym) => {
              setBacktestSymbol(sym);
              setTab("backtest");
            }}
            getAuthHeaders={auth.getAuthHeaders}
          />
        )}

        {/* ICICI / MULTI-BROKER KEY SETUP MODAL */}
        {portfolio.showKeyModal && (
          <IciciKeyModal
            onClose={() => portfolio.setShowKeyModal(false)}
            sessionTok={portfolio.sessionTok}
            setSessionTok={portfolio.setSessionTok}
            keySaved={portfolio.keySaved}
            keySaving={portfolio.keySaving}
            saveKey={portfolio.saveKey}
            loginUrl={portfolio.brokerLoginUrl}
            selectedBroker={portfolio.selectedBroker}
            setSelectedBroker={portfolio.setSelectedBroker}
            onSelectBroker={portfolio.fetchBrokerLoginUrl}
          />
        )}

        {/* INTERACTIVE TRADE ORDER PLACEMENT MODAL */}
        {showTradeModal && tradeData && (
          <TradeOrderModal
            tradeData={tradeData}
            orderQty={orderQty}
            setOrderQty={setOrderQty}
            orderType={orderType}
            setOrderType={setOrderType}
            limitPrice={limitPrice}
            setLimitPrice={setLimitPrice}
            targetPriceInput={targetPriceInput}
            setTargetPriceInput={setTargetPriceInput}
            stopLossPriceInput={stopLossPriceInput}
            setStopLossPriceInput={setStopLossPriceInput}
            orderSending={orderSending}
            orderSent={orderSent}
            isPaperMode={isPaperMode}
            setIsPaperMode={setIsPaperMode}
            isDemoMode={isDemoMode}
            autoTrailSl={autoTrailSl}
            setAutoTrailSl={setAutoTrailSl}
            connectedBroker={portfolio.connectedBroker}
            portfolioHeat={portfolio.portfolioHeat}
            onClose={() => { setShowTradeModal(false); setOrderSent(false); }}
            onExecute={executeTrade}
          />
        )}

        {/* GLOBAL FORGOT / CHANGE PASSWORD MODAL */}
        {auth.showForgotModal && (
          <PasswordModal
            user={auth.user}
            onClose={() => {
              auth.setShowForgotModal(false);
              auth.setForgotSent(false);
              auth.setNewPasswordDone(false);
              auth.setNewPassword("");
              auth.setNewPasswordError(null);
            }}
            forgotEmail={auth.forgotEmail}
            setForgotEmail={auth.setForgotEmail}
            forgotSent={auth.forgotSent}
            setForgotSent={auth.setForgotSent}
            forgotLoading={auth.forgotLoading}
            setForgotLoading={auth.setForgotLoading}
            newPassword={auth.newPassword}
            setNewPassword={auth.setNewPassword}
            newPasswordDone={auth.newPasswordDone}
            setNewPasswordDone={auth.setNewPasswordDone}
            newPasswordLoading={auth.newPasswordLoading}
            setNewPasswordLoading={auth.setNewPasswordLoading}
            newPasswordError={auth.newPasswordError}
            setNewPasswordError={auth.setNewPasswordError}
            showNewPassword={auth.showNewPassword}
            setShowNewPassword={auth.setShowNewPassword}
          />
        )}

        {/* GLOBAL DELETE ACCOUNT MODAL */}
        {auth.showDeleteModal && (
          <DeleteAccountModal
            onClose={() => auth.setShowDeleteModal(false)}
            deleteConfirmText={auth.deleteConfirmText}
            setDeleteConfirmText={auth.setDeleteConfirmText}
            doDeleteAccount={auth.doDeleteAccount}
            isDeletingAccount={auth.isDeletingAccount}
          />
        )}

        {/* PHASE 1: 1-TAP SHAREABLE ALPHA CARD MODAL */}
        {alerts.sharingAlert && (
          <ShareAlphaCardModal
            alert={alerts.sharingAlert}
            onClose={() => alerts.setSharingAlert(null)}
          />
        )}

            {/* PHASE 2: IN-APP LIGHTWEIGHT CANDLESTICK CHART MODAL */}
        {chartingSymbol && (
          <div style={{
            position: "fixed",
            inset: 0,
            background: "rgba(10, 9, 8, 0.85)",
            backdropFilter: "blur(22px)",
            zIndex: 9999,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: isChartMaximized ? 10 : 16,
          }}>
            <div style={{
              maxWidth: isChartMaximized ? "96vw" : 780,
              width: "100%",
              transition: "all 0.25s ease",
            }}>
              <LightweightCandleChart
                symbol={chartingSymbol}
                backendUrl={BACKEND_URL}
                isMaximized={isChartMaximized}
                onToggleMaximize={() => setIsChartMaximized(!isChartMaximized)}
                onClose={() => {
                  setChartingSymbol(null);
                  setIsChartMaximized(false);
                }}
              />
            </div>
          </div>
        )}
      </div>
      </div>
    </div>
  );
}
