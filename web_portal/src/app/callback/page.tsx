"use client";

import React, { useEffect, Suspense } from "react";
import { useSearchParams } from "next/navigation";

function CallbackForwarder() {
  const searchParams = useSearchParams();

  useEffect(() => {
    let apisession = "";
    let requestToken = "";
    const inspect = (params: URLSearchParams) => {
      for (const [k, v] of params.entries()) {
        const low = k.toLowerCase();
        if (!apisession && low === "apisession" && v.trim()) apisession = v.trim();
        if (!requestToken && low === "request_token" && v.trim()) requestToken = v.trim();
      }
    };
    if (searchParams) inspect(new URLSearchParams(searchParams.toString()));

    if ((!apisession && !requestToken) && typeof window !== "undefined") {
      inspect(new URLSearchParams(window.location.search));
      if (!apisession && !requestToken) {
        inspect(new URLSearchParams(window.location.hash.replace(/^#/, "")));
      }
    }

    if (apisession) {
      try {
        sessionStorage.setItem("stokvigil_pending_apisession", apisession);
      } catch (_) {}
    } else if (requestToken) {
      try {
        sessionStorage.setItem("stokvigil_pending_apisession", requestToken);
      } catch (_) {}
    }

    const tokenVal = apisession || requestToken;
    const target = tokenVal
      ? `/api/auth/icici-callback?apisession=${encodeURIComponent(tokenVal)}`
      : `/api/auth/icici-callback`;
    window.location.replace(target);
  }, [searchParams]);

  return (
    <div
      className="ambient-glass-scene"
      style={{
        minHeight: "100vh",
        color: "#FACC15",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: "'Inter', sans-serif",
        fontWeight: 800,
      }}
    >
      Redirecting to StokVigil ICICI Breeze Authentication Handler...
    </div>
  );
}

export default function CallbackPage() {
  return (
    <Suspense
      fallback={
        <div
          className="ambient-glass-scene"
          style={{
            minHeight: "100vh",
            color: "#FACC15",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontFamily: "sans-serif",
          }}
        >
          Loading...
        </div>
      }
    >
      <CallbackForwarder />
    </Suspense>
  );
}
