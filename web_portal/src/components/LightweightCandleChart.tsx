"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  createChart,
  IChartApi,
  LineStyle,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  ISeriesApi,
  IPriceLine,
} from "lightweight-charts";

interface CandleItem {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
  vwap?: number | null;
  chandelier_sl?: number | null;
}

interface CamarillaLevels {
  h5?: number;
  h4: number;
  h3: number;
  l3: number;
  l4: number;
  l5?: number;
}

interface CrosshairData {
  time: any;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
  volume?: number;
}

interface LightweightCandleChartProps {
  symbol: string;
  initialInterval?: string;
  backendUrl?: string;
  onClose?: () => void;
  isMaximized?: boolean;
  onToggleMaximize?: () => void;
}

function createCamarillaPriceLines(
  series: ISeriesApi<"Candlestick">,
  cam: CamarillaLevels
): IPriceLine[] {
  if (!cam || cam.h4 <= 0) return [];
  const lines: IPriceLine[] = [];

  // H5: Target 2 / Ultra Breakout Expansion (Close + Range * 1.1)
  if (cam.h5 && cam.h5 > 0) {
    lines.push(
      series.createPriceLine({
        price: cam.h5,
        color: "#a855f7",
        lineWidth: 1,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: `H5 Expansion (₹${cam.h5})`,
      })
    );
  }

  // H4: Primary Institutional Breakout Level (Close + Range * 0.55)
  lines.push(
    series.createPriceLine({
      price: cam.h4,
      color: "#FB923C",
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: `H4 Breakout (₹${cam.h4})`,
    })
  );

  // H3: Range Resistance / Tactical Target 1 (Close + Range * 0.275)
  lines.push(
    series.createPriceLine({
      price: cam.h3,
      color: "#34D399",
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      axisLabelVisible: true,
      title: `H3 Tactical Res 1 (₹${cam.h3})`,
    })
  );

  // L3: Liquidity Floor / Mean-Reversion Demand (Close - Range * 0.275)
  lines.push(
    series.createPriceLine({
      price: cam.l3,
      color: "#FACC15",
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      axisLabelVisible: true,
      title: `L3 Liquidity (₹${cam.l3})`,
    })
  );

  // L4: Hard Protective Stop-Loss / Breakdown Floor (Close - Range * 0.55)
  lines.push(
    series.createPriceLine({
      price: cam.l4,
      color: "#FB7185",
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: `L4 Hard SL (₹${cam.l4})`,
    })
  );

  // L5: Capitulation Floor (Close - Range * 1.1)
  if (cam.l5 && cam.l5 > 0) {
    lines.push(
      series.createPriceLine({
        price: cam.l5,
        color: "#dc2626",
        lineWidth: 1,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: `L5 Capitulation (₹${cam.l5})`,
      })
    );
  }

  return lines;
}

export default function LightweightCandleChart({
  symbol,
  initialInterval = "5m",
  backendUrl = "",
  onClose,
  isMaximized = false,
  onToggleMaximize,
}: LightweightCandleChartProps) {
  const chartContainerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const resizeObserverRef = useRef<ResizeObserver | null>(null);

  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const vwapSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const slSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const camarillaLinesRef = useRef<IPriceLine[]>([]);

  const [interval, setInterval] = useState(initialInterval);
  const [retryNonce, setRetryNonce] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [camarilla, setCamarilla] = useState<CamarillaLevels | null>(null);
  const [lastPrice, setLastPrice] = useState<number | null>(null);
  const [priceChange, setPriceChange] = useState<number>(0);
  const [crosshair, setCrosshair] = useState<CrosshairData | null>(null);

  // Indicator Toggles
  const [showCamarilla, setShowCamarilla] = useState(true);
  const [showVwap, setShowVwap] = useState(true);
  const [showChandelier, setShowChandelier] = useState(true);
  const [showVolume, setShowVolume] = useState(true);

  // Re-apply visibility when toggles change
  useEffect(() => {
    if (volumeSeriesRef.current) {
      volumeSeriesRef.current.applyOptions({ visible: showVolume });
    }
    if (vwapSeriesRef.current) {
      vwapSeriesRef.current.applyOptions({ visible: showVwap });
    }
    if (slSeriesRef.current) {
      slSeriesRef.current.applyOptions({ visible: showChandelier });
    }
    if (candleSeriesRef.current) {
      if (!showCamarilla) {
        camarillaLinesRef.current.forEach((line) => {
          try {
            candleSeriesRef.current?.removePriceLine(line);
          } catch (_) {}
        });
        camarillaLinesRef.current = [];
      } else if (camarilla && camarillaLinesRef.current.length === 0 && camarilla.h4 > 0) {
        camarillaLinesRef.current = createCamarillaPriceLines(candleSeriesRef.current, camarilla);
      }
    }
  }, [showCamarilla, showVwap, showChandelier, showVolume, camarilla]);

  // Handle Resize & Fullscreen Dimension Adjustment
  useEffect(() => {
    if (chartContainerRef.current && chartRef.current) {
      const targetHeight = isMaximized ? Math.max(320, Math.min(680, window.innerHeight - 240)) : 380;
      chartRef.current.applyOptions({
        width: chartContainerRef.current.clientWidth,
        height: targetHeight,
      });
      chartRef.current.timeScale().fitContent();
    }
  }, [isMaximized]);

  // Fetch Chart Data & Initialize TradingView
  useEffect(() => {
    let isMounted = true;
    setLoading(true);
    setError(null);
    setCrosshair(null);

    const fetchChartData = async () => {
      try {
        const cleanSym = symbol.trim().toUpperCase();
        const period = interval === "1d" ? "1y" : "5d";
        
        // Pure Backend Ingestion: Routes strictly to the Python FastAPI backend engine via /api/stocks/candles
        const res = await fetch(
          `/api/stocks/candles?symbol=${encodeURIComponent(cleanSym)}&interval=${interval}&period=${period}`,
          { cache: "no-store", signal: AbortSignal.timeout(15000) }
        );

        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          const rawMsg = String(errData?.error || `Failed to load candle data from Python backend (HTTP ${res.status}).`);
          const cleanMsg = rawMsg.includes("<html")
            ? "Market backend is waking up on Cloud Run (HTTP 503). Tap Retry in a few seconds."
            : rawMsg;
          throw new Error(cleanMsg);
        }
        const data = await res.json();
        if (!isMounted) return;

        const candles: CandleItem[] = data.candles || [];
        if (candles.length === 0) {
          setError(data.error || `No intraday bar data available from Python backend for ${cleanSym}.`);
          setLoading(false);
          return;
        }

        setCamarilla(data.camarilla || null);
        const lastBar = candles[candles.length - 1];
        const firstBar = candles[0];
        setLastPrice(lastBar.close);
        const diff = lastBar.close - firstBar.open;
        setPriceChange(diff);

        // Initialize Lightweight Charts
        if (chartContainerRef.current) {
          if (chartRef.current) {
            chartRef.current.remove();
            chartRef.current = null;
          }

          const targetHeight = isMaximized ? Math.max(320, Math.min(680, window.innerHeight - 240)) : 380;
          const chart = createChart(chartContainerRef.current, {
            localization: {
              locale: "en-IN",
              dateFormat: "dd MMM yyyy",
              timeFormatter: (timestamp: number) => {
                const date = new Date(timestamp * 1000);
                return date.toLocaleTimeString("en-IN", {
                  timeZone: "Asia/Kolkata",
                  hour: "2-digit",
                  minute: "2-digit",
                  hour12: false,
                });
              },
            },
            layout: {
              background: { color: "#141210" },
              textColor: "#B8B0A6",
              fontSize: 11,
              attributionLogo: false,
            },
            grid: {
              vertLines: { color: "rgba(255, 240, 220, 0.04)" },
              horzLines: { color: "rgba(255, 240, 220, 0.04)" },
            },
            timeScale: {
              borderColor: "rgba(255, 255, 255, 0.1)",
              timeVisible: true,
              secondsVisible: false,
              fixLeftEdge: true,
              fixRightEdge: true,
              tickMarkFormatter: (time: any) => {
                const ts = typeof time === "number" ? time : time?.timestamp || 0;
                if (!ts) return "";
                const date = new Date(ts * 1000);
                if (interval === "1d") {
                  return date.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short" });
                }
                return date.toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });
              },
            },
            crosshair: {
              vertLine: { color: "#F97316", width: 1, style: LineStyle.Dashed },
              horzLine: { color: "#F97316", width: 1, style: LineStyle.Dashed },
            },
            rightPriceScale: {
              borderColor: "rgba(255, 255, 255, 0.1)",
              scaleMargins: { top: 0.1, bottom: 0.15 },
              alignLabels: true,
            },
            width: chartContainerRef.current.clientWidth,
            height: targetHeight,
          });

          chartRef.current = chart;

          // 1. Candlestick Series
          const candleSeries = chart.addSeries(CandlestickSeries, {
            upColor: "#10b981",
            downColor: "#f43f5e",
            borderUpColor: "#10b981",
            borderDownColor: "#f43f5e",
            wickUpColor: "#10b981",
            wickDownColor: "#f43f5e",
          });
          candleSeriesRef.current = candleSeries;

          candleSeries.setData(
            candles.map((c) => ({
              time: c.time as any,
              open: c.open,
              high: c.high,
              low: c.low,
              close: c.close,
            }))
          );

          // 2. Volume Series
          const volumeSeries = chart.addSeries(HistogramSeries, {
            color: "rgba(249, 115, 22, 0.25)",
            priceFormat: { type: "volume" },
            priceScaleId: "",
          });
          volumeSeriesRef.current = volumeSeries;
          volumeSeries.priceScale().applyOptions({
            scaleMargins: { top: 0.82, bottom: 0 },
          });
          volumeSeries.setData(
            candles.map((c) => ({
              time: c.time as any,
              value: c.volume || 0,
              color: c.close >= c.open ? "rgba(52, 211, 153, 0.28)" : "rgba(251, 113, 133, 0.28)",
            }))
          );
          volumeSeries.applyOptions({ visible: showVolume });

          // 3. VWAP Line Series
          const vwapData = candles
            .filter((c) => c.vwap !== null && c.vwap !== undefined)
            .map((c) => ({ time: c.time as any, value: c.vwap as number }));
          if (vwapData.length > 0) {
            const vwapSeries = chart.addSeries(LineSeries, {
              color: "#F97316",
              lineWidth: 2,
              title: "VWAP",
            });
            vwapSeriesRef.current = vwapSeries;
            vwapSeries.setData(vwapData);
            vwapSeries.applyOptions({ visible: showVwap });
          }

          // 4. Chandelier Trailing Stop Line Series
          const slData = candles
            .filter((c) => c.chandelier_sl !== null && c.chandelier_sl !== undefined)
            .map((c) => ({ time: c.time as any, value: c.chandelier_sl as number }));
          if (slData.length > 0) {
            const slSeries = chart.addSeries(LineSeries, {
              color: "#f59e0b",
              lineWidth: 1,
              lineStyle: LineStyle.Dotted,
              title: "Chandelier SL",
            });
            slSeriesRef.current = slSeries;
            slSeries.setData(slData);
            slSeries.applyOptions({ visible: showChandelier });
          }

          // 5. Overlaid Camarilla Equation Price Lines
          const cam = data.camarilla;
          camarillaLinesRef.current = [];
          if (cam && showCamarilla) {
            camarillaLinesRef.current = createCamarillaPriceLines(candleSeries, cam);
          }

          // 6. Crosshair Movement Subscriber for Live OHLC HUD
          chart.subscribeCrosshairMove((param) => {
            if (!param || !param.time || !param.seriesData) {
              setCrosshair(null);
              return;
            }
            const cData: any = param.seriesData.get(candleSeries);
            if (cData) {
              const vData: any = volumeSeries ? param.seriesData.get(volumeSeries) : null;
              setCrosshair({
                time: param.time,
                open: cData.open,
                high: cData.high,
                low: cData.low,
                close: cData.close,
                volume: vData?.value,
              });
            }
          });

          chart.timeScale().fitContent();

          // Dynamic ResizeObserver for exact window and container resolution
          if (resizeObserverRef.current) {
            resizeObserverRef.current.disconnect();
          }
          const ro = new ResizeObserver((entries) => {
            for (const entry of entries) {
              const cr = entry.contentRect;
              if (cr.width > 20 && cr.height > 20 && chartRef.current) {
                chartRef.current.applyOptions({
                  width: Math.floor(cr.width),
                  height: Math.floor(cr.height),
                });
              }
            }
          });
          ro.observe(chartContainerRef.current);
          resizeObserverRef.current = ro;

          setLoading(false);
        }
      } catch (err: any) {
        if (isMounted) {
          setError(err.message || "Failed to load chart.");
          setLoading(false);
        }
      }
    };

    fetchChartData();

    return () => {
      isMounted = false;
      if (resizeObserverRef.current) {
        resizeObserverRef.current.disconnect();
        resizeObserverRef.current = null;
      }
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
      }
    };
  }, [symbol, interval, backendUrl, retryNonce]);

  const targetCanvasHeight = isMaximized ? Math.max(520, (typeof window !== "undefined" ? window.innerHeight : 800) - 240) : 380;

  return (
    <div
      className="glass-shell"
      style={{
        background: "rgba(24, 21, 19, 0.82)",
        border: "1.5px solid rgba(255, 240, 220, 0.18)",
        borderRadius: 24,
        padding: 18,
        boxShadow: "inset 0 1px 0 rgba(255, 240, 220, 0.28), 0 24px 60px rgba(0, 0, 0, 0.72)",
        display: "flex",
        flexDirection: "column",
        gap: 10,
        width: "100%",
        transition: "all 0.2s ease",
      }}
    >
      {/* Top Header: Symbol, Price, Controls, Maximize, Close */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          {/* SV StokVigil Logo Badge */}
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 5,
              background: "linear-gradient(135deg, rgba(250, 204, 21, 0.18) 0%, rgba(249, 115, 22, 0.22) 100%)",
              border: "1px solid rgba(249, 115, 22, 0.42)",
              borderRadius: 999,
              padding: "3px 9px",
              boxShadow: "0 0 12px rgba(249, 115, 22, 0.2)",
            }}
          >
            <span style={{ fontSize: 11, fontWeight: 900, color: "#FACC15", letterSpacing: 0.5 }}>SV</span>
            <span style={{ fontSize: 9, fontWeight: 700, color: "#FAF7F2", letterSpacing: 0.8 }}>STOKVIGIL</span>
          </div>
          <span style={{ fontSize: 20, fontWeight: 900, color: "#FAF7F2" }}>{symbol}</span>
          {lastPrice !== null && lastPrice > 0 ? (
            <span className="tabular-nums" style={{ fontSize: 16, fontWeight: 800, color: priceChange >= 0 ? "#34D399" : "#FB7185" }}>
              ₹{lastPrice.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
              <span style={{ fontSize: 11, marginLeft: 6, fontWeight: 600 }}>
                ({priceChange >= 0 ? "+" : ""}{priceChange.toFixed(2)})
              </span>
            </span>
          ) : (
            <span style={{ fontSize: 14, fontWeight: 600, color: "#837B72" }}>--</span>
          )}
        </div>

        {/* Timeframe Selectors, Maximize & Close */}
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {["1m", "5m", "15m", "1h", "1d"].map((tf) => (
            <button
              key={tf}
              onClick={() => setInterval(tf)}
              style={{
                background: interval === tf ? "rgba(249, 115, 22, 0.24)" : "rgba(255, 255, 255, 0.04)",
                color: interval === tf ? "#FACC15" : "#B8B0A6",
                border: `1px solid ${interval === tf ? "rgba(249, 115, 22, 0.48)" : "rgba(255, 240, 220, 0.12)"}`,
                borderRadius: 999,
                padding: "4px 9px",
                fontSize: 10.5,
                fontWeight: 700,
                cursor: "pointer",
              }}
            >
              {tf.toUpperCase()}
            </button>
          ))}

          {onToggleMaximize && (
            <button
              onClick={onToggleMaximize}
              title={isMaximized ? "Restore Window" : "Maximize Full Screen"}
              style={{
                background: isMaximized ? "rgba(249, 115, 22, 0.25)" : "rgba(255, 255, 255, 0.05)",
                border: `1px solid ${isMaximized ? "#F97316" : "rgba(255, 240, 220, 0.14)"}`,
                borderRadius: 999,
                width: 28,
                height: 28,
                color: isMaximized ? "#FACC15" : "#B8B0A6",
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 14,
                marginLeft: 4,
              }}
            >
              {isMaximized ? "🗗" : "⛶"}
            </button>
          )}

          {onClose && (
            <button
              onClick={onClose}
              title="Close Chart"
              style={{
                background: "rgba(255, 255, 255, 0.05)",
                border: "1px solid rgba(255, 240, 220, 0.14)",
                borderRadius: 999,
                width: 28,
                height: 28,
                color: "#B8B0A6",
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 14,
                marginLeft: 4,
              }}
            >
              ✕
            </button>
          )}
        </div>
      </div>

      {/* Live Crosshair OHLC HUD */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 12,
          fontSize: 11,
          color: "#B8B0A6",
          background: "rgba(255, 255, 255, 0.04)",
          padding: "6px 12px",
          borderRadius: 12,
          border: "1px solid rgba(255, 240, 220, 0.1)",
          flexWrap: "wrap",
        }}
      >
        <span style={{ color: "#837B72", fontWeight: 700 }}>
          {crosshair ? "CROSSHAIR:" : "LATEST:"}
        </span>
        {crosshair?.time && (
          <span style={{ color: "#FACC15", fontWeight: 800 }}>
            {(() => {
              const ts = typeof crosshair.time === "number" ? crosshair.time : (crosshair.time as any)?.timestamp;
              if (!ts) return "";
              const d = new Date(ts * 1000);
              return (
                d.toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false }) +
                " IST"
              );
            })()}
          </span>
        )}
        <span>
          O: <strong style={{ color: "#FAF7F2" }}>₹{crosshair?.open?.toFixed(2) ?? "--"}</strong>
        </span>
        <span>
          H: <strong style={{ color: "#34D399" }}>₹{crosshair?.high?.toFixed(2) ?? "--"}</strong>
        </span>
        <span>
          L: <strong style={{ color: "#FB7185" }}>₹{crosshair?.low?.toFixed(2) ?? "--"}</strong>
        </span>
        <span>
          C: <strong style={{ color: "#FACC15" }}>₹{crosshair?.close?.toFixed(2) ?? lastPrice?.toFixed(2) ?? "--"}</strong>
        </span>
        {crosshair?.volume !== undefined && (
          <span>
            Vol:{" "}
            <strong style={{ color: "#FB923C" }}>
              {crosshair.volume >= 1000000
                ? `${(crosshair.volume / 1000000).toFixed(2)}M`
                : crosshair.volume >= 1000
                ? `${(crosshair.volume / 1000).toFixed(1)}K`
                : crosshair.volume}
            </strong>
          </span>
        )}
      </div>

      {/* Indicator Toggles Bar */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          fontSize: 10,
          color: "#B8B0A6",
          flexWrap: "wrap",
        }}
      >
        {[
          { label: "Camarilla Pivots", active: showCamarilla, toggle: () => setShowCamarilla(!showCamarilla), color: "#FB923C" },
          { label: "VWAP", active: showVwap, toggle: () => setShowVwap(!showVwap), color: "#F97316" },
          { label: "Chandelier SL", active: showChandelier, toggle: () => setShowChandelier(!showChandelier), color: "#FACC15" },
          { label: "Volume", active: showVolume, toggle: () => setShowVolume(!showVolume), color: "#34D399" },
        ].map((ind) => (
          <button
            key={ind.label}
            onClick={ind.toggle}
            style={{
              background: ind.active ? `${ind.color}20` : "rgba(255, 255, 255, 0.03)",
              border: `1px solid ${ind.active ? ind.color : "rgba(255, 240, 220, 0.1)"}`,
              color: ind.active ? "#FAF7F2" : "#837B72",
              borderRadius: 999,
              padding: "3px 9px",
              fontSize: 10,
              fontWeight: 700,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 5,
            }}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                background: ind.active ? ind.color : "#837B72",
              }}
            />
            {ind.label}
          </button>
        ))}

        {camarilla && camarilla.h4 > 0 && showCamarilla && (
          <span className="tabular-nums" style={{ fontSize: 10, color: "#B5ACA0", marginLeft: "auto", display: "flex", flexWrap: "wrap", gap: "6px", alignItems: "center" }}>
            {camarilla.h5 != null && camarilla.h5 > 0 && (
              <span style={{ color: "#FACC15" }}>H5: ₹{camarilla.h5}</span>
            )}
            <span style={{ color: "#FB923C" }}>H4: ₹{camarilla.h4}</span>
            <span style={{ color: "#34D399" }}>H3: ₹{camarilla.h3}</span>
            <span style={{ color: "#FACC15" }}>L3: ₹{camarilla.l3}</span>
            <span style={{ color: "#FB7185" }}>L4: ₹{camarilla.l4}</span>
            {camarilla.l5 != null && camarilla.l5 > 0 && (
              <span style={{ color: "#EF4444" }}>L5: ₹{camarilla.l5}</span>
            )}
          </span>
        )}
      </div>

      {/* Chart Canvas Area */}
      <div style={{ position: "relative", width: "100%", height: targetCanvasHeight, minHeight: 360, overflow: "hidden", borderRadius: 14, border: "1px solid rgba(255, 240, 220, 0.1)" }}>
        {/* StokVigil SV Background Watermark */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            pointerEvents: "none",
            zIndex: 1,
            userSelect: "none",
            opacity: 0.05,
          }}
        >
          <div style={{ fontSize: 80, fontWeight: 900, letterSpacing: 6, color: "#FACC15", lineHeight: 1 }}>SV</div>
          <div style={{ fontSize: 13, fontWeight: 800, letterSpacing: 8, color: "#FAF7F2", marginTop: 4 }}>STOKVIGIL AI</div>
        </div>



        {loading && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 10,
              background: "rgba(20, 18, 16, 0.85)",
              zIndex: 10,
            }}
          >
            <div
              style={{
                width: 28,
                height: 28,
                borderRadius: "50%",
                border: "2px solid #F97316",
                borderTopColor: "transparent",
                animation: "spin 1s linear infinite",
              }}
            />
            <div style={{ fontSize: 11, color: "#B8B0A6" }}>Loading Institutional Candles & Pivots...</div>
          </div>
        )}

        {error ? (
          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 12,
              color: "#FB7185",
              fontSize: 12.5,
              fontWeight: 600,
              padding: 24,
              textAlign: "center",
            }}
          >
            <div style={{ maxWidth: 420, lineHeight: 1.5 }}>{error}</div>
            <button
              onClick={() => setRetryNonce((n) => n + 1)}
              style={{
                background: "linear-gradient(135deg, #FACC15, #F97316)",
                color: "#0E0D0C",
                border: "1px solid rgba(255,250,240,0.45)",
                borderRadius: 999,
                padding: "7px 16px",
                fontSize: 11.5,
                fontWeight: 800,
                cursor: "pointer",
              }}
            >
              ↻ Retry Chart
            </button>
          </div>
        ) : (
          <>
            <style jsx global>{`
              div[ref] a[href*="tradingview"],
              a[href*="tradingview"],
              [class*="tv-attr"],
              [id*="tv-attr"] {
                display: none !important;
                visibility: hidden !important;
                opacity: 0 !important;
                pointer-events: none !important;
              }
            `}</style>
            <div ref={chartContainerRef} style={{ width: "100%", height: targetCanvasHeight }} />
          </>
        )}
      </div>
    </div>
  );
}
