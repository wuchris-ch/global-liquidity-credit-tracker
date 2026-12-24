"use client";

import Link from "next/link";
import { ChartSection } from "@/components/chart-section";
import { DataLoadError } from "@/components/data-load-error";
import { PaperLineChart } from "@/components/paper-line-chart";
import { useBacktestData } from "@/hooks/use-backtest-data";
import { useCrypto, useFedWatch } from "@/hooks/use-documents";
import type { CoinView, RegimeGap } from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import {
  coinSentences,
  ethenaRevenueSentence,
  ethenaSentence,
  evidenceLabel,
  percent,
  shieldedSentence,
  stablecoinSentence,
} from "@/lib/insights";
import { signed } from "@/lib/brief";

const RETURNS = [
  { key: "1", label: "1 week" },
  { key: "4", label: "4 weeks" },
  { key: "13", label: "13 weeks" },
  { key: "52", label: "1 year" },
];
const LINKS = [
  { key: "net_liquidity", label: "Fed net liquidity" },
  { key: "stablecoins", label: "Stablecoin supply" },
  { key: "glci", label: "The liquidity index" },
  { key: "shielded", label: "Shielded Zcash" },
] as const;

function price(value: number): string {
  return `$${value.toLocaleString("en-US", { maximumFractionDigits: value < 1 ? 4 : 2 })}`;
}

function strength(value: number): string {
  const size = Math.abs(value);
  if (size < 0.2) return "no clear link";
  const word = size < 0.5 ? "weak" : size < 0.7 ? "moderate" : "strong";
  return `${word}, ${value > 0 ? "same direction" : "opposite direction"}`;
}

interface TestRow extends RegimeGap {
  signal: string;
}

function CoinSection({
  coin,
  tests,
  children,
}: {
  coin: CoinView;
  tests: TestRow[];
  children?: React.ReactNode;
}) {
  return (
    <section className="mt-8">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 className="font-serif text-2xl font-medium tracking-tight">{coin.name}</h2>
        <span className="font-mono text-sm tabular-nums">{price(coin.price)}</span>
        <span className="font-mono text-xs text-muted-foreground">
          {coin.symbol} · {formatShortDate(coin.date)}
        </span>
      </div>
      <div className="mt-6 grid gap-10 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <div className="space-y-3 font-serif text-[1.0625rem] leading-relaxed">
            {coinSentences(coin).map((sentence) => (
              <p key={sentence}>{sentence}</p>
            ))}
          </div>
          <dl className="mt-6 grid grid-cols-4 gap-4 border-t border-border pt-3">
            {RETURNS.map(({ key, label }) => (
              <div key={key}>
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="mt-1 font-mono tabular-nums">{percent(coin.returns[key])}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="lg:col-span-6">
          <ChartSection
            title={`${coin.name} price`}
            source={`Yahoo Finance, weekly closes and the latest price. Trading since ${formatShortDate(coin.history_start)}.`}
          >
            <PaperLineChart
              data={coin.data}
              lines={[{ key: "value", name: coin.symbol, color: "var(--primary)" }]}
              format={price}
              height={220}
            />
          </ChartSection>
        </div>
      </div>

      {children}

      <div className="mt-10 grid gap-10 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <h3 className="text-sm font-semibold tracking-tight">What it has moved with</h3>
          <table className="mt-3 w-full border-collapse text-sm">
            <tbody>
              {LINKS.filter(({ key }) => key !== "shielded" || coin.id === "zcash_price").map(({ key, label }) => {
                const link = coin.correlation_13w[key];
                return (
                  <tr key={key} className="border-b border-border">
                    <td className="py-2.5 pr-4">{label}</td>
                    <td className="py-2.5 text-right font-mono tabular-nums">
                      {link ? signed(link.value) : "–"}
                    </td>
                    <td className="py-2.5 pl-4 text-right text-muted-foreground">
                      {link ? strength(link.value) : "too little data"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
            Correlation of 13-week changes over two years. That is about eight separate quarters, so
            these describe the recent past only.
          </p>
          <Link
            href={`/macro#links-${coin.name.toLowerCase()}`}
            className="mt-3 inline-block text-sm text-primary underline-offset-4 hover:underline"
          >
            See how rates, the dollar and world money link to {coin.name} →
          </Link>
        </div>
        <div className="lg:col-span-6">
          <h3 className="text-sm font-semibold tracking-tight">Has anything predicted it?</h3>
          {!coin.enough_history_to_test || tests.length === 0 ? (
            <p className="mt-3 font-serif text-[1.0625rem] leading-relaxed">
              {coin.enough_history_to_test
                ? "Test results are unavailable right now."
                : `Not testable yet. ${coin.name} began trading on ${formatShortDate(coin.history_start)}, which covers too few liquidity cycles.`}
            </p>
          ) : (
            <>
              <table className="mt-3 w-full border-collapse text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted-foreground">
                    <th className="py-2 pr-4 text-left font-medium">Next 13 weeks, average</th>
                    <th className="py-2 pl-3 text-right font-medium">After high</th>
                    <th className="py-2 pl-3 text-right font-medium">After low</th>
                    <th className="py-2 pl-3 text-right font-medium">Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {tests.map((test) => (
                    <tr key={test.signal} className="border-b border-border">
                      <td className="py-2.5 pr-4">{test.signal}</td>
                      <td className="py-2.5 pl-3 text-right font-mono tabular-nums">
                        {percent(test.mean_loose)}
                      </td>
                      <td className="py-2.5 pl-3 text-right font-mono tabular-nums">
                        {percent(test.mean_tight)}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pl-3 text-right text-muted-foreground">
                        {evidenceLabel(test)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
                Averages are pulled up by a few very large rallies.{" "}
                <Link href="/fed" className="underline underline-offset-4">
                  How the tests work
                </Link>
              </p>
            </>
          )}
        </div>
      </div>
    </section>
  );
}

export default function CryptoPage() {
  const { data, error, isLoading, refetch } = useCrypto();
  const fed = useFedWatch();
  const backtest = useBacktestData();

  if (error) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8">
        <DataLoadError title="The crypto page could not be loaded" onRetry={() => refetch()} />
      </div>
    );
  }
  if (isLoading || !data) {
    return (
      <div className="mx-auto w-full max-w-6xl animate-pulse space-y-6 px-4 py-14 sm:px-8" aria-label="Loading the crypto page">
        <div className="h-12 w-3/4 rounded bg-muted" />
        <div className="h-72 w-full rounded bg-muted" />
      </div>
    );
  }

  const testsFor = (id: string): TestRow[] => {
    const rows: TestRow[] = [data.signals, fed.data?.signals].flatMap((tests) =>
      (tests?.results ?? [])
        .filter((row) => row.asset_id === id && row.horizon === 13 && row.gap != null)
        .map((row) => ({ ...row, signal: tests?.labels[row.signal] ?? row.signal }))
    );
    const index = backtest.data?.assets.find((asset) => asset.id === id)?.regime_gaps?.["13"];
    return index?.gap != null ? [{ ...index, signal: "The liquidity index" }, ...rows] : rows;
  };
  const supplyMove = data.stablecoins.change_13w;
  const headline =
    Math.abs(supplyMove) < 0.01
      ? "Crypto's dollar supply is standing still."
      : supplyMove > 0
        ? "Dollars are flowing into crypto."
        : "Dollars are leaving crypto.";

  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-8">
      <section className="pt-10 sm:pt-14">
        <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">
          Crypto · Data through {formatShortDate(data.stablecoins.date)}
        </span>
        <h1 className="mt-4 max-w-4xl font-serif text-4xl font-medium leading-[1.08] tracking-tight sm:text-5xl">
          {headline}
        </h1>
        <p className="mt-5 max-w-[70ch] font-serif text-lg leading-relaxed text-muted-foreground">
          {stablecoinSentence(data.stablecoins, false)} {fed.data?.brief.headline}
        </p>
      </section>

      {data.assets.map((coin) => (
        <div key={coin.id}>
          <div className="rule mt-10" />
          <CoinSection coin={coin} tests={testsFor(coin.id)}>
          {coin.id === "zcash_price" && data.zcash.shielded && (
            <div className="mt-10 grid gap-10 lg:grid-cols-2">
              <div>
                <h3 className="text-sm font-semibold tracking-tight">Is Zcash being used privately?</h3>
                <p className="mt-3 font-serif text-[1.0625rem] leading-relaxed">
                  {shieldedSentence(data.zcash.shielded, coin.returns["52"])}
                </p>
              </div>
              <ChartSection
                title="Share of all Zcash in private addresses"
                source={`ZecHub, weekly. Data through ${formatShortDate(data.zcash.shielded.date)}.`}
              >
                <PaperLineChart
                  data={data.zcash.shielded.data}
                  lines={[{ key: "value", name: "Shielded", color: "var(--primary)" }]}
                  format={(value) => `${value.toFixed(0)}%`}
                  height={220}
                />
              </ChartSection>
            </div>
          )}
          {coin.id === "ena_price" && (
            <div className="mt-10 grid gap-10 lg:grid-cols-2">
              <div>
                <h3 className="text-sm font-semibold tracking-tight">What is behind ENA?</h3>
                <p className="mt-3 font-serif text-[1.0625rem] leading-relaxed">
                  {ethenaSentence(data.ethena)}
                </p>
                {data.ethena.revenue && (
                  <p className="mt-3 font-serif text-[1.0625rem] leading-relaxed">
                    {ethenaRevenueSentence(data.ethena.revenue)}
                  </p>
                )}
                {data.ethena.price_supply_correlation && (
                  <p className="mt-3 font-serif text-[1.0625rem] leading-relaxed">
                    ENA&apos;s four-week moves have a {signed(data.ethena.price_supply_correlation.value)}{" "}
                    correlation with USDe growth over the last two years.
                  </p>
                )}
              </div>
              <ChartSection title="Supply of USDe, the Ethena dollar" source="DefiLlama, weekly, billions of dollars.">
                <PaperLineChart
                  data={data.ethena.usde.data}
                  lines={[{ key: "value", name: "USDe", color: "var(--primary)" }]}
                  format={(value) => `$${value.toFixed(1)}B`}
                  height={220}
                />
              </ChartSection>
            </div>
          )}
          </CoinSection>
        </div>
      ))}

      <div className="rule mt-10" />
      <ChartSection
        className="mt-8"
        title="Dollar stablecoins in circulation"
        reading="The closest thing crypto has to its own money supply."
        source="DefiLlama, weekly, billions of dollars."
      >
        <PaperLineChart
          data={data.stablecoins.data}
          lines={[{ key: "value", name: "Stablecoins", color: "var(--primary)" }]}
          format={(value) => `$${Math.round(value)}B`}
        />
      </ChartSection>
    </div>
  );
}
