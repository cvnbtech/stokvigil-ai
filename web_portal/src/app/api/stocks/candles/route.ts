import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

const candleCache = new Map<string, { data: any; timestamp: number }>();
const CACHE_TTL_MS = 15000; // 15 seconds
const SYMBOL_REGEX = /^[A-Z0-9_.\-&^]{1,25}$/;
const ALLOWED_INTERVALS = new Set(["1m", "2m", "5m", "15m", "30m", "60m", "1h", "1d", "1wk", "1mo"]);
const ALLOWED_PERIODS = new Set(["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "max"]);

function sanitizeUpstreamError(status: number, rawBody: string): string {
  const trimmed = (rawBody || "").trim();
  if (!trimmed || /^<!doctype|^<html/i.test(trimmed)) {
    if (status === 503) {
      return "Market backend is waking up on Cloud Run (HTTP 503). Please tap Retry in a few seconds.";
    }
    if (status === 502 || status === 504) {
      return `Market backend gateway timeout (HTTP ${status}). Please tap Retry.`;
    }
    return `Market backend returned HTTP ${status}.`;
  }
  const cleanText = trimmed.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
  return `Python backend returned HTTP ${status}: ${cleanText.slice(0, 220)}`;
}

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const symbol = (searchParams.get("symbol") || "").trim().toUpperCase();
  const interval = (searchParams.get("interval") || "5m").trim();
  const period = (searchParams.get("period") || "5d").trim();

  if (!symbol || !SYMBOL_REGEX.test(symbol)) {
    return NextResponse.json({ error: "Invalid or missing symbol parameter." }, { status: 400 });
  }
  if (!ALLOWED_INTERVALS.has(interval)) {
    return NextResponse.json({ error: "Unsupported candle interval." }, { status: 400 });
  }
  if (!ALLOWED_PERIODS.has(period)) {
    return NextResponse.json({ error: "Unsupported candle period." }, { status: 400 });
  }

  const cacheKey = `${symbol}:${interval}:${period}`;
  const now = Date.now();
  const cached = candleCache.get(cacheKey);
  if (cached && now - cached.timestamp < CACHE_TTL_MS) {
    return NextResponse.json(cached.data, {
      headers: { "X-Cache": "HIT", "Cache-Control": "public, max-age=15, stale-while-revalidate=30" },
    });
  }

  // Pure Backend Proxy: Routes strictly and solely to the Python FastAPI backend engine.
  const backendBase = (
    process.env.STOKVIGIL_BACKEND_URL ||
    process.env.NEXT_PUBLIC_BACKEND_URL ||
    "http://localhost:8000"
  ).replace(/\/+$/, "");

  const backendUrl = `${backendBase}/api/stocks/candles?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}&period=${encodeURIComponent(period)}`;

  let lastStatus = 502;
  let lastBody = "";
  let lastErrMsg = "";

  // Retry transient Cloud Run cold-start 502/503/504 responses cleanly
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const backendRes = await fetch(backendUrl, {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(9000),
      });

      if (backendRes.ok) {
        const data = await backendRes.json();
        if (data && data.candles && data.candles.length > 0) {
          candleCache.set(cacheKey, { data, timestamp: Date.now() });
          return NextResponse.json(data, {
            headers: { "X-Cache": "MISS-BACKEND", "Cache-Control": "public, max-age=15, stale-while-revalidate=30" },
          });
        }
        return NextResponse.json(data, { status: backendRes.status });
      }

      lastStatus = backendRes.status;
      lastBody = await backendRes.text().catch(() => "");

      if (![502, 503, 504].includes(lastStatus) || attempt === 2) {
        break;
      }
    } catch (backendErr: any) {
      lastErrMsg = backendErr?.message || "Connection refused";
      if (attempt === 2) {
        return NextResponse.json(
          {
            error: "Market data backend is temporarily unreachable. Please retry in a few seconds.",
            symbol,
            interval,
            period,
            candles: [],
            camarilla: null,
          },
          { status: 502 }
        );
      }
    }
    await new Promise((r) => setTimeout(r, 1500));
  }

  return NextResponse.json(
    {
      error: sanitizeUpstreamError(lastStatus, lastBody),
      symbol,
      interval,
      period,
      candles: [],
      camarilla: null,
    },
    { status: lastStatus }
  );
}
