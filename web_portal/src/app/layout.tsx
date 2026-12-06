import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "StokVigil AI — Institutional Equity Surveillance",
  description: "Quantitative Equity Surveillance & Automated Demat Risk Engine",
  manifest: "/manifest.json",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet" />
        <link rel="icon" href="/favicon.ico" sizes="any" />
        <link rel="icon" type="image/svg+xml" href="/app_icon.svg" />
        <link rel="apple-touch-icon" href="/apple-touch-icon.png" />
        <link rel="manifest" href="/manifest.json" />
        <meta name="theme-color" content="#F97316" />
        <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
      </head>
      <body className="ambient-glass-scene" style={{ backgroundColor: '#0E0D0C', color: '#FAF7F2', fontFamily: "'Inter', sans-serif", minHeight: '100vh' }}>
        {children}
      </body>
    </html>
  );
}
