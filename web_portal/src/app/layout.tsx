import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "StokVigil AI — Institutional Equity Surveillance",
  description: "Quantitative Equity Surveillance & Automated Demat Risk Engine",
  manifest: "/manifest.json?v=3",
  icons: {
    icon: [
      { url: "/app_icon.svg?v=3", type: "image/svg+xml" },
      { url: "/favicon.ico?v=3", sizes: "any" },
      { url: "/icon-192.png?v=3", sizes: "192x192", type: "image/png" },
    ],
    shortcut: "/favicon.ico?v=3",
    apple: [{ url: "/apple-touch-icon.png?v=3", sizes: "180x180", type: "image/png" }],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet" />
        <meta name="theme-color" content="#F97316" />
        <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
      </head>
      <body className="ambient-glass-scene" style={{ backgroundColor: '#0E0D0C', color: '#FAF7F2', fontFamily: "'Inter', sans-serif", minHeight: '100vh' }}>
        {children}
      </body>
    </html>
  );
}
