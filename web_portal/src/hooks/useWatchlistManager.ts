"use client";
import { useState, useCallback, useRef, useEffect } from "react";
import { BACKEND_URL, supabase } from "../components/ui/DesignTokens";

export const clientQuoteCache: Record<string, any> = {};

export function getCachedClientQuote(symbol: string): any {
  const clean = symbol.replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
  return clientQuoteCache[clean] || clientQuoteCache[symbol.trim().toUpperCase()];
}

export function isIndianMarketOpen(): boolean {
  try {
    const now = new Date();
    const istString = now.toLocaleString("en-US", { timeZone: "Asia/Kolkata" });
    const istDate = new Date(istString);
    const day = istDate.getDay(); // 0 is Sunday, 6 is Saturday
    if (day === 0 || day === 6) return false;

    const hours = istDate.getHours();
    const minutes = istDate.getMinutes();
    const currentMins = hours * 60 + minutes;

    const marketOpen = 9 * 60 + 15;   // 09:15 AM IST
    const marketClose = 15 * 60 + 30; // 03:30 PM IST
    return currentMins >= marketOpen && currentMins <= marketClose;
  } catch {
    return true; // Graceful fallback
  }
}

interface UseWatchlistManagerProps {
  userId?: string;
  extraStreamSymbols?: string[];
  onTickReceived?: (tick: any) => void;
}

export function useWatchlistManager({ userId, extraStreamSymbols = [], onTickReceived }: UseWatchlistManagerProps) {
  const [watchlist, setWatchlist] = useState<any[]>([]);
  const [ticker, setTicker] = useState("");
  const [tickerSuggestions, setTickerSuggestions] = useState<any[]>([]);
  const [flashMap, setFlashMap] = useState<Record<string, "up" | "down">>({});
  const [isStreamActive, setIsStreamActive] = useState<boolean>(false);
  const searchTimerRef = useRef<NodeJS.Timeout | null>(null);
  const flashTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const watchlistRef = useRef<any[]>([]);
  watchlistRef.current = watchlist;
  const eventSourceRef = useRef<EventSource | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const tickBufferRef = useRef<Map<string, any>>(new Map());
  const flushTimerRef = useRef<NodeJS.Timeout | null>(null);
  const isStreamActiveRef = useRef<boolean>(false);
  const activeStreamKeyRef = useRef<string>("");
  const onTickReceivedRef = useRef<((tick: any) => void) | undefined>(onTickReceived);
  onTickReceivedRef.current = onTickReceived;
  const flashTimersRef = useRef<Record<string, NodeJS.Timeout>>({});

  const loadWatchlistData = useCallback(async (uid: string) => {
    if (supabase) {
      try {
        const { data } = await supabase
          .from('user_watchlists')
          .select('id, user_id, symbol, isin, company_name, average_buy_price, quantity, is_auto_synced, last_synced_at, created_at')
          .eq('user_id', uid)
          .order('created_at', { ascending: false });
        if (data && data.length > 0) {
          const mapWatchlistItems = (rawItems: any[], quotesMap: Record<string, any>) => {
            return rawItems.map((w: any) => {
              const rawSym = (w.symbol || "").toUpperCase();
              const cleanSym = rawSym.replace(/\.(BO|NS)$/i, "").trim();
              const q = quotesMap[cleanSym] || quotesMap[rawSym] || getCachedClientQuote(cleanSym) || {};
              const price = q.price !== undefined ? q.price : 0;
              const rawChg = q.change_pct;
              const chgPct = typeof rawChg === "number" ? rawChg : (rawChg != null ? parseFloat(rawChg) : null);
              const isPos = chgPct != null ? chgPct >= 0 : true;
              const exch = q.exchange || (rawSym.endsWith(".BO") ? "BSE" : "NSE");
              const hasRealPrice = price > 0;
              const hasActiveSignal = hasRealPrice && q.signal && q.signal !== "--" && q.signal !== "MONITORING" && q.signal !== "HOLD";
              const signal = hasActiveSignal ? q.signal : "--";
              const signalType = (hasActiveSignal && q.signal_type) ? q.signal_type : "none";
              const target = (hasActiveSignal && q.target && q.target !== "--" && q.target !== "₹0") ? (String(q.target).startsWith("₹") ? q.target : `₹${q.target}`) : "--";
              const sl = (hasActiveSignal && q.stop_loss && q.stop_loss !== "--" && q.stop_loss !== "₹0") ? (String(q.stop_loss).startsWith("₹") ? q.stop_loss : `₹${q.stop_loss}`) : "--";

              return {
                id: w.id,
                symbol: cleanSym,
                fullSymbol: rawSym,
                exchange: exch,
                name: q.name || cleanSym,
                auto: w.is_auto_synced || false,
                price,
                chg: (hasRealPrice && chgPct != null) ? `${isPos ? "+" : ""}${chgPct.toFixed(2)}%` : "--",
                isPositive: isPos,
                signal,
                signalType,
                target,
                sl,
                trailing_sl: (hasActiveSignal && q.trailing_sl) ? q.trailing_sl : null,
                isCircuitLocked: Boolean(q.is_circuit_locked),
                circuitLockType: q.circuit_lock_type || null,
                camarilla_levels: q.camarilla_levels || null,
                camarilla_open_type: q.camarilla_open_type || null,
                camarilla_cluster: q.camarilla_cluster || null,
                candlestick_patterns: q.candlestick_patterns || null,
                derivatives: q.derivatives || null,
                sector_rs: q.sector_rs || null,
                event_risk: q.event_risk || null,
                liquidity_info: q.liquidity_info || null,
                overnight_risk: q.overnight_risk || null,
              };
            });
          };

          // Step 1: Render immediately from SWR memory cache (< 2ms)
          setWatchlist(mapWatchlistItems(data, clientQuoteCache));

          // Step 2: Fetch fresh quotes from Next.js API route in background
          const symbols = data.map((w: any) => (w.symbol || "").toUpperCase());
          try {
            const res = await fetch(`/api/stocks/quotes?symbols=${encodeURIComponent(symbols.join(','))}`, {
              signal: AbortSignal.timeout(3500)
            });
            if (res.ok) {
              const qData = await res.json();
              const freshQuotes = qData.quotes || {};
              for (const [k, v] of Object.entries(freshQuotes)) {
                if (v && typeof v === "object") {
                  clientQuoteCache[k] = v;
                  const cleanK = k.replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
                  if (cleanK) clientQuoteCache[cleanK] = v;
                }
              }
              // Smooth in-place state update
              setWatchlist(mapWatchlistItems(data, clientQuoteCache));
            }
          } catch (qErr) {
            console.debug("Background quote refresh note:", qErr);
          }
          return;
        }
      } catch (e) {
        console.warn("Watchlist fetch error:", e);
      }
    }
    setWatchlist([]);
  }, []);

  const handleStockChange = (val: string) => {
    setTicker(val);
    if (searchTimerRef.current) clearTimeout(searchTimerRef.current);
    const q = val.trim();
    if (q.length < 2) {
      setTickerSuggestions([]);
      return;
    }
    searchTimerRef.current = setTimeout(async () => {
      try {
        const res = await fetch(`${BACKEND_URL}/api/stocks/search?q=${encodeURIComponent(q)}`);
        if (res.ok) {
          const data = await res.json();
          setTickerSuggestions(data.stocks || []);
        }
      } catch (e) {
        console.warn("Dynamic stock search error:", e);
      }
    }, 300);
  };

  const addStock = async (explicitSym?: string, explicitName?: string, buyPrice?: number, quantity?: number) => {
    const raw = (explicitSym || ticker).trim().toUpperCase();
    if (!raw) return;

    let isValid = false;
    let isTimeout = false;
    let stockName = explicitName || raw;

    if (raw.length < 2) {
      alert(`⚠️ '${raw}' is too short. Please enter a valid NSE or BSE stock symbol.`);
      return;
    }

    let livePrice = 0;

    let validatedIsin: string | undefined = undefined;

    try {
      const res = await fetch(`${BACKEND_URL}/api/stocks/validate?symbol=${encodeURIComponent(raw)}`, {
        signal: AbortSignal.timeout(30000)
      });
      if (res.ok) {
        const valData = await res.json();
        if (valData.is_valid === true) {
          isValid = true;
          if (valData.name) stockName = valData.name;
          if (valData.price) livePrice = Number(valData.price);
          if (valData.isin) validatedIsin = String(valData.isin).trim().toUpperCase();
        } else if (valData.is_timeout) {
          isTimeout = true;
        }
      }
    } catch (e: any) {
      if (e?.name === 'TimeoutError' || e?.name === 'AbortError') {
        isTimeout = true;
      }
      console.warn("Stock validation error:", e);
      isValid = false;
    }

    if (isTimeout) {
      alert(`⏳ Connection to exchange timed out for '${raw}'. Please check your connection and try again.`);
      return;
    }

    if (!isValid) {
      alert(`⚠️ '${raw}' is not a recognized or actively traded stock on NSE or BSE.\n\nPlease select from the live search suggestions.`);
      return;
    }

    setTickerSuggestions([]);
    setTicker("");

    const isBse = raw.toUpperCase().endsWith('.BO') || /^\d{6}$/.test(raw.trim());
    let cleanRaw = raw.trim().toUpperCase();
    if (cleanRaw.endsWith('.NS')) {
      cleanRaw = cleanRaw.replace(/\.NS$/i, "").trim();
    }
    // Universal Canonical Suffix Rule: NSE bare, BSE preserves .BO or 6-digit scrip
    const dbSymbol = isBse ? (cleanRaw.endsWith('.BO') || /^\d{6}$/.test(cleanRaw) ? cleanRaw : `${cleanRaw}.BO`) : cleanRaw;
    const displaySymbol = cleanRaw.replace(/\.BO$/i, "").trim();

    if (userId && supabase) {
      setWatchlist(prev => [
        {
          id: Date.now().toString(),
          symbol: displaySymbol,
          fullSymbol: dbSymbol,
          exchange: isBse ? 'BSE' : 'NSE',
          name: stockName && stockName !== raw ? stockName : displaySymbol,
          auto: false,
          price: livePrice,
          chg: "--",
          isPositive: true,
          signal: "--",
          signalType: "none",
          target: "--",
          sl: "--"
        },
        ...prev.filter(p => p.symbol !== displaySymbol && p.fullSymbol !== dbSymbol)
      ]);

      const payload: any = {
        user_id: userId,
        symbol: dbSymbol,
        is_auto_synced: false
      };
      if (validatedIsin) payload.isin = validatedIsin;
      if (stockName) payload.company_name = stockName;
      if (buyPrice && buyPrice > 0) payload.average_buy_price = Number(buyPrice);
      if (quantity && quantity > 0) payload.quantity = Number(quantity);

      const conflictTarget = validatedIsin ? 'user_id,isin' : 'user_id,symbol';
      try {
        await supabase.from('user_watchlists').upsert(payload, { onConflict: conflictTarget });
      } catch {
        await supabase.from('user_watchlists').upsert(payload, { onConflict: 'user_id,symbol' });
      }
      loadWatchlistData(userId);
    } else {
      setWatchlist(prev => [
        {
          id: Date.now().toString(),
          symbol: displaySymbol,
          fullSymbol: dbSymbol,
          exchange: isBse ? 'BSE' : 'NSE',
          name: stockName && stockName !== raw ? stockName : displaySymbol,
          auto: false,
          price: livePrice,
          chg: "--",
          isPositive: true,
          signal: "--",
          signalType: "none",
          target: "--",
          sl: "--"
        },
        ...prev.filter(p => p.symbol !== displaySymbol && p.fullSymbol !== dbSymbol)
      ]);
    }
  };

  const removeTicker = async (id: string) => {
    setWatchlist(prev => prev.filter(w => w.id !== id));
    if (userId && supabase) {
      await supabase.from('user_watchlists').delete().eq('id', id);
    }
  };

  const refreshQuotesOnly = useCallback(async () => {
    const currentList = watchlistRef.current;
    if (!currentList || currentList.length === 0) return;

    const symbols = currentList
      .map((w: any) => (w.fullSymbol || w.symbol || "").toUpperCase())
      .filter((s: string) => s.length > 0);
    if (symbols.length === 0) return;

    try {
      const res = await fetch(`/api/stocks/quotes?symbols=${encodeURIComponent(symbols.join(','))}`, {
        signal: AbortSignal.timeout(4000)
      });
      if (res.ok) {
        const qData = await res.json();
        const freshQuotes = qData.quotes || {};
        const newFlashMap: Record<string, "up" | "down"> = {};

        for (const [k, v] of Object.entries(freshQuotes)) {
          if (v && typeof v === "object") {
            const cleanK = k.replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
            const prevQ = clientQuoteCache[cleanK] || clientQuoteCache[k];
            const oldPrice = prevQ?.price ? Number(prevQ.price) : 0;
            const newPrice = (v as any).price ? Number((v as any).price) : 0;

            if (oldPrice > 0 && newPrice > 0 && oldPrice !== newPrice) {
              newFlashMap[cleanK] = newPrice > oldPrice ? "up" : "down";
            }

            clientQuoteCache[k] = v;
            if (cleanK) clientQuoteCache[cleanK] = v;
          }
        }

        setWatchlist(prev => prev.map(item => {
          const cleanSym = (item.symbol || "").toUpperCase();
          const fullSym = (item.fullSymbol || cleanSym).toUpperCase();
          const q = freshQuotes[cleanSym] || freshQuotes[fullSym] || clientQuoteCache[cleanSym] || {};
          const price = q.price !== undefined ? q.price : item.price;
          const rawChg = q.change_pct !== undefined ? q.change_pct : null;
          const chgPct = typeof rawChg === "number" ? rawChg : (rawChg != null ? parseFloat(rawChg) : null);
          const isPos = chgPct != null ? chgPct >= 0 : item.isPositive;
          const hasRealPrice = price > 0;
          const hasActiveSignal = hasRealPrice && q.signal && q.signal !== "--" && q.signal !== "MONITORING" && q.signal !== "HOLD";
          const signal = hasActiveSignal ? q.signal : item.signal;
          const signalType = (hasActiveSignal && q.signal_type) ? q.signal_type : item.signalType;
          const target = (hasActiveSignal && q.target && q.target !== "--" && q.target !== "₹0")
            ? (String(q.target).startsWith("₹") ? q.target : `₹${q.target}`)
            : item.target;
          const sl = (hasActiveSignal && q.stop_loss && q.stop_loss !== "--" && q.stop_loss !== "₹0")
            ? (String(q.stop_loss).startsWith("₹") ? q.stop_loss : `₹${q.stop_loss}`)
            : item.sl;

          return {
            ...item,
            price,
            chg: (hasRealPrice && chgPct != null) ? `${isPos ? "+" : ""}${chgPct.toFixed(2)}%` : item.chg,
            isPositive: isPos,
            signal,
            signalType,
            target,
            sl,
            trailing_sl: (hasActiveSignal && q.trailing_sl) ? q.trailing_sl : item.trailing_sl,
            isCircuitLocked: q.is_circuit_locked !== undefined ? Boolean(q.is_circuit_locked) : item.isCircuitLocked,
            circuitLockType: q.circuit_lock_type !== undefined ? q.circuit_lock_type : item.circuitLockType,
            camarilla_levels: q.camarilla_levels !== undefined ? q.camarilla_levels : item.camarilla_levels,
            camarilla_open_type: q.camarilla_open_type !== undefined ? q.camarilla_open_type : item.camarilla_open_type,
            camarilla_cluster: q.camarilla_cluster !== undefined ? q.camarilla_cluster : item.camarilla_cluster,
            candlestick_patterns: q.candlestick_patterns !== undefined ? q.candlestick_patterns : item.candlestick_patterns,
            derivatives: q.derivatives !== undefined ? q.derivatives : item.derivatives,
            sector_rs: q.sector_rs !== undefined ? q.sector_rs : item.sector_rs,
            event_risk: q.event_risk !== undefined ? q.event_risk : item.event_risk,
            liquidity_info: q.liquidity_info !== undefined ? q.liquidity_info : item.liquidity_info,
            overnight_risk: q.overnight_risk !== undefined ? q.overnight_risk : item.overnight_risk,
          };
        }));

        if (Object.keys(newFlashMap).length > 0) {
          setFlashMap(newFlashMap);
          if (flashTimeoutRef.current) clearTimeout(flashTimeoutRef.current);
          flashTimeoutRef.current = setTimeout(() => {
            setFlashMap({});
          }, 1200);
        }
      }
    } catch (e) {
      console.debug("Background auto-refresh note:", e);
    }
  }, []);

  const sortedWatchlistSymbols = Array.from(new Set(
    [
      ...watchlist.map(item => (item.fullSymbol || item.symbol || "").trim().toUpperCase()),
      ...extraStreamSymbols.map(s => String(s || "").trim().toUpperCase())
    ].filter(Boolean)
  )).sort();
  const streamSymbolsKey = sortedWatchlistSymbols.join(",");

  // Institutional Live WS /ws/quotes + 150ms Coalescing (with transparent SSE Fallback)
  useEffect(() => {
    if (!userId || typeof window === "undefined") return;

    const closeAllStreams = () => {
      if (wsRef.current) {
        try { wsRef.current.close(); } catch {}
        wsRef.current = null;
      }
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      if (flushTimerRef.current) {
        clearTimeout(flushTimerRef.current);
        flushTimerRef.current = null;
      }
      tickBufferRef.current.clear();
      isStreamActiveRef.current = false;
      setIsStreamActive(false);
      activeStreamKeyRef.current = "";
    };

    if (!streamSymbolsKey) {
      closeAllStreams();
      return;
    }

    // Incremental WS subscription diff without reconnecting!
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      if (activeStreamKeyRef.current !== streamSymbolsKey) {
        try {
          wsRef.current.send(JSON.stringify({ action: "subscribe", symbols: sortedWatchlistSymbols }));
          activeStreamKeyRef.current = streamSymbolsKey;
        } catch {}
      }
      return;
    }

    if (eventSourceRef.current && activeStreamKeyRef.current === streamSymbolsKey) {
      return;
    }

    let cancelled = false;
    let pingTimer: NodeJS.Timeout | null = null;

    const flushTickBuffer = () => {
      flushTimerRef.current = null;
      if (tickBufferRef.current.size === 0) return;
      const batch = Array.from(tickBufferRef.current.values());
      tickBufferRef.current.clear();

      const bySym = new Map<string, any>();
      const nextFlashes: Record<string, "up" | "down"> = {};

      for (const tick of batch) {
        const cleanSym = String(tick.symbol || "").replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
        const rawSym = String(tick.symbol || "").trim().toUpperCase();
        if (!cleanSym) continue;
        onTickReceivedRef.current?.(tick);

        const newPrice = Number(tick.price || 0);
        const prevQ = clientQuoteCache[cleanSym] || clientQuoteCache[rawSym];
        const oldPrice = prevQ?.price ? Number(prevQ.price) : 0;

        if (oldPrice > 0 && newPrice > 0 && oldPrice !== newPrice) {
          const dir: "up" | "down" = newPrice > oldPrice ? "up" : "down";
          nextFlashes[cleanSym] = dir;
          nextFlashes[rawSym] = dir;
          if (flashTimersRef.current[cleanSym]) clearTimeout(flashTimersRef.current[cleanSym]);
          flashTimersRef.current[cleanSym] = setTimeout(() => {
            setFlashMap(prev => {
              const copy = { ...prev };
              delete copy[cleanSym];
              delete copy[rawSym];
              return copy;
            });
          }, 800);
        }

        const updatedQ = { ...(prevQ || {}), ...tick, price: newPrice > 0 ? newPrice : oldPrice };
        clientQuoteCache[cleanSym] = updatedQ;
        clientQuoteCache[rawSym] = updatedQ;
        bySym.set(cleanSym, updatedQ);
        bySym.set(rawSym, updatedQ);
      }

      if (Object.keys(nextFlashes).length > 0) {
        setFlashMap(prev => ({ ...prev, ...nextFlashes }));
      }

      if (bySym.size > 0) {
        setWatchlist(prev => prev.map(item => {
          const itemClean = (item.symbol || "").toUpperCase();
          const itemFull = (item.fullSymbol || itemClean).toUpperCase();
          const tick = bySym.get(itemClean) || bySym.get(itemFull);
          if (!tick) return item;

          const price = Number(tick.price || 0) > 0 ? Number(tick.price) : item.price;
          const rawChg = tick.change_pct;
          const chgPct = typeof rawChg === "number" ? rawChg : (rawChg != null ? parseFloat(rawChg) : null);
          const isPos = chgPct != null ? chgPct >= 0 : item.isPositive;

          return {
            ...item,
            price,
            chg: (price > 0 && chgPct != null) ? `${isPos ? "+" : ""}${chgPct.toFixed(2)}%` : item.chg,
            isPositive: isPos,
            day_high: tick.day_high ?? item.day_high,
            day_low: tick.day_low ?? item.day_low,
            isCircuitLocked: tick.is_circuit_locked !== undefined ? Boolean(tick.is_circuit_locked) : item.isCircuitLocked,
            circuitLockType: tick.circuit_lock_type !== undefined ? tick.circuit_lock_type : item.circuitLockType,
            liquidity_info: tick.liquidity_info !== undefined ? tick.liquidity_info : item.liquidity_info,
            overnight_risk: tick.overnight_risk !== undefined ? tick.overnight_risk : item.overnight_risk,
          };
        }));
      }
    };

    const enqueueTick = (tick: any) => {
      if (!tick || !tick.symbol) return;
      const cleanSym = String(tick.symbol).replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
      if (!cleanSym) return;
      tickBufferRef.current.set(cleanSym, tick);
      if (!flushTimerRef.current) {
        flushTimerRef.current = setTimeout(flushTickBuffer, 150);
      }
    };

    const startSseFallback = () => {
      if (cancelled || typeof EventSource === "undefined") return;
      const streamUrl = `/api/stocks/stream?symbols=${encodeURIComponent(streamSymbolsKey)}`;
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
      const es = new EventSource(streamUrl);
      eventSourceRef.current = es;
      activeStreamKeyRef.current = streamSymbolsKey;

      es.onopen = () => {
        isStreamActiveRef.current = true;
        setIsStreamActive(true);
      };
      es.addEventListener("tick", (e: MessageEvent) => {
        try { enqueueTick(JSON.parse(e.data)); } catch {}
      });
      es.addEventListener("snapshot", (e: MessageEvent) => {
        try {
          const snaps = JSON.parse(e.data);
          if (Array.isArray(snaps)) snaps.forEach(enqueueTick);
        } catch {}
      });
      es.onerror = () => {
        isStreamActiveRef.current = false;
        setIsStreamActive(false);
      };
    };

    const connectTimer = setTimeout(async () => {
      if (cancelled) return;
      let resolvedBackend = BACKEND_URL;
      if (!resolvedBackend) {
        try {
          const cfgRes = await fetch("/api/runtime-config", { signal: AbortSignal.timeout(1500) });
          if (cfgRes.ok) {
            const cfg = await cfgRes.json();
            if (cfg?.backendUrl) resolvedBackend = String(cfg.backendUrl).replace(/\/+$/, "");
          }
        } catch {}
      }
      if (cancelled) return;
      const wsBase = resolvedBackend
        ? resolvedBackend.replace(/^http/i, "ws").replace(/\/+$/, "")
        : `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}`;

      if (typeof WebSocket === "undefined" || !wsBase.startsWith("ws")) {
        startSseFallback();
        return;
      }

      try {
        let opened = false;
        const ws = new WebSocket(`${wsBase}/ws/quotes`);
        wsRef.current = ws;
        activeStreamKeyRef.current = streamSymbolsKey;

        ws.onopen = () => {
          opened = true;
          isStreamActiveRef.current = true;
          setIsStreamActive(true);
          ws.send(JSON.stringify({ action: "subscribe", symbols: sortedWatchlistSymbols }));
          pingTimer = setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) {
              try { ws.send(JSON.stringify({ action: "ping" })); } catch {}
            }
          }, 25000);
        };

        ws.onmessage = (e: MessageEvent) => {
          try {
            const msg = JSON.parse(e.data);
            if (msg?.event === "tick" && msg.data) enqueueTick(msg.data);
          } catch {}
        };

        ws.onerror = () => {
          if (!opened) {
            try { ws.close(); } catch {}
            wsRef.current = null;
            startSseFallback();
          }
        };

        ws.onclose = () => {
          if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
          if (wsRef.current === ws) wsRef.current = null;
          isStreamActiveRef.current = false;
          setIsStreamActive(false);
          if (!opened && !cancelled) startSseFallback();
        };
      } catch {
        startSseFallback();
      }
    }, 350);

    return () => {
      cancelled = true;
      clearTimeout(connectTimer);
      if (pingTimer) clearInterval(pingTimer);
      Object.values(flashTimersRef.current).forEach(t => clearTimeout(t));
      flashTimersRef.current = {};
    };
  }, [userId, streamSymbolsKey]);

  // Clean up WS & EventSource on user logout or hook unmount
  useEffect(() => {
    return () => {
      if (wsRef.current) {
        try { wsRef.current.close(); } catch {}
        wsRef.current = null;
      }
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      if (flushTimerRef.current) {
        clearTimeout(flushTimerRef.current);
        flushTimerRef.current = null;
      }
      isStreamActiveRef.current = false;
      setIsStreamActive(false);
      activeStreamKeyRef.current = "";
    };
  }, [userId]);

  // Market-Aware Background Auto-Refresh Fallback
  useEffect(() => {
    if (!userId) return;

    let timer: NodeJS.Timeout | null = null;

    const scheduleNextPoll = () => {
      const isOpen = isIndianMarketOpen();
      // If live SSE stream is active, poll infrequently (120s) as a background safety check.
      // If SSE is inactive/offline, poll every 30s during market hours, 300s off-market.
      const delay = isStreamActiveRef.current ? 120000 : (isOpen ? 30000 : 300000);

      timer = setTimeout(() => {
        if (typeof document === "undefined" || document.visibilityState !== "hidden") {
          refreshQuotesOnly();
        }
        scheduleNextPoll();
      }, delay);
    };

    scheduleNextPoll();

    return () => {
      if (timer) clearTimeout(timer);
    };
  }, [userId, refreshQuotesOnly]);

  const hydrateWatchlistFromBootstrap = useCallback(async (rawData: any[]) => {
    if (!Array.isArray(rawData) || rawData.length === 0) {
      setWatchlist([]);
      return;
    }
    const buildItems = (items: any[], qMap: Record<string, any>) =>
      items.map((w: any) => {
        const rawSym = (w.symbol || "").toUpperCase();
        const cleanSym = rawSym.replace(/\.(BO|NS)$/i, "").trim();
        const q = qMap[cleanSym] || qMap[rawSym] || getCachedClientQuote(cleanSym) || {};
        const price = q.price !== undefined ? q.price : 0;
        const rawChg = q.change_pct;
        const chgPct = typeof rawChg === "number" ? rawChg : (rawChg != null ? parseFloat(rawChg) : null);
        const isPos = chgPct != null ? chgPct >= 0 : true;
        const exch = q.exchange || (rawSym.endsWith(".BO") ? "BSE" : "NSE");
        const hasRealPrice = price > 0;
        const hasActiveSignal = hasRealPrice && q.signal && q.signal !== "--" && q.signal !== "MONITORING" && q.signal !== "HOLD";
        return {
          id: w.id,
          symbol: cleanSym,
          fullSymbol: rawSym,
          exchange: exch,
          name: q.name || cleanSym,
          auto: w.is_auto_synced || false,
          price,
          chg: (hasRealPrice && chgPct != null) ? `${isPos ? "+" : ""}${chgPct.toFixed(2)}%` : "--",
          isPositive: isPos,
          signal: hasActiveSignal ? q.signal : "--",
          signalType: (hasActiveSignal && q.signal_type) ? q.signal_type : "none",
          target: (hasActiveSignal && q.target && q.target !== "--" && q.target !== "₹0") ? (String(q.target).startsWith("₹") ? q.target : `₹${q.target}`) : "--",
          sl: (hasActiveSignal && q.stop_loss && q.stop_loss !== "--" && q.stop_loss !== "₹0") ? (String(q.stop_loss).startsWith("₹") ? q.stop_loss : `₹${q.stop_loss}`) : "--",
          trailing_sl: (hasActiveSignal && q.trailing_sl) ? q.trailing_sl : null,
          isCircuitLocked: Boolean(q.is_circuit_locked),
          circuitLockType: q.circuit_lock_type || null,
          camarilla_levels: q.camarilla_levels || null,
          derivatives: q.derivatives || null,
          sector_rs: q.sector_rs || null,
          event_risk: q.event_risk || null,
          liquidity_info: q.liquidity_info || null,
          overnight_risk: q.overnight_risk || null,
        };
      });

    setWatchlist(buildItems(rawData, clientQuoteCache));
    const symbols = rawData.map((w: any) => (w.symbol || "").toUpperCase()).filter(Boolean);
    if (symbols.length === 0) return;
    try {
      const res = await fetch(`/api/stocks/quotes?symbols=${encodeURIComponent(symbols.join(","))}`, {
        signal: AbortSignal.timeout(3500),
      });
      if (res.ok) {
        const qData = await res.json();
        const freshQuotes = qData.quotes || {};
        for (const [k, v] of Object.entries(freshQuotes)) {
          if (v && typeof v === "object") {
            clientQuoteCache[k] = v;
            const cleanK = k.replace(/\.(BO|NS)$/i, "").trim().toUpperCase();
            if (cleanK) clientQuoteCache[cleanK] = v;
          }
        }
        setWatchlist(buildItems(rawData, clientQuoteCache));
      }
    } catch {}
  }, []);

  return {
    watchlist, setWatchlist,
    ticker, setTicker,
    tickerSuggestions, setTickerSuggestions,
    handleStockChange,
    addStock,
    removeTicker,
    loadWatchlistData,
    hydrateWatchlistFromBootstrap,
    refreshQuotesOnly,
    flashMap,
    isStreamActive
  };
}
