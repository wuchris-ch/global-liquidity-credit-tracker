import type { Metadata, Viewport } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import { Newsreader } from "next/font/google";
import "./globals.css";
import { Masthead } from "@/components/masthead";
import { QueryProvider } from "@/components/query-provider";

const newsreader = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-newsreader",
});

export const metadata: Metadata = {
  title: "Global Liquidity & Credit",
  description:
    "What the Fed is doing, whether money is easy or tight, and what it has meant for markets and crypto.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  minimumScale: 1,
  maximumScale: 5,
  userScalable: true,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className={`${GeistSans.variable} ${GeistMono.variable} ${newsreader.variable} font-sans antialiased`}
      >
        <QueryProvider>
          <div className="flex min-h-screen flex-col">
            <Masthead />
            <main className="flex-1">{children}</main>
            <footer className="border-t border-border">
              <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-8">
                <p className="font-mono text-xs text-muted-foreground">
                  Sources: Federal Reserve, New York Fed, U.S. Treasury, FRED, BIS, the ECB, the Bank of Japan, Eastmoney, Yahoo Finance,
                  Coinbase, CFTC, Hyperliquid, BlackRock, State Street, OCC, DefiLlama and ZecHub. Updated every 12 hours. Not investment advice.
                </p>
              </div>
            </footer>
          </div>
        </QueryProvider>
      </body>
    </html>
  );
}
