"use client";

import { useMemo, useSyncExternalStore } from "react";
import { DataLoadError } from "@/components/data-load-error";
import { Disclosure } from "@/components/disclosure";
import { useAhead } from "@/hooks/use-documents";
import type { StressAsset, StressView } from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import { percent } from "@/lib/insights";
import { CASH, EXAMPLE, parseAmounts, portfolioRisk, portfolioStore, type Amounts } from "@/lib/portfolio";
import { cn } from "@/lib/utils";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-3 text-right font-mono tabular-nums whitespace-nowrap sm:pl-5";

function dollars(value: number): string {
  return `${value < -0.5 ? "−" : ""}$${Math.abs(Math.round(value)).toLocaleString("en-US")}`;
}

function monthYear(date: string): string {
  return new Date(`${date.slice(0, 7)}-15`).toLocaleDateString("en-US", { month: "short", year: "numeric" });
}

/** Sizes that lose the same amount are easier to compare than percentages. */
function sizeFor(asset: StressAsset, loss: number): string {
  const size = loss / Math.abs(asset.bad);
  return dollars(size >= 1000 ? Math.round(size / 50) * 50 : Math.round(size / 10) * 10);
}

function RangeTable({ assets }: { assets: StressAsset[] }) {
  const low = Math.min(...assets.map((asset) => asset.bad));
  const high = Math.max(...assets.map((asset) => asset.high));
  const place = (value: number) => ((value - low) / (high - low)) * 100;
  return (
    <table className="mt-5 w-full border-collapse text-xs sm:text-sm">
      <thead>
        <tr className="border-b border-border align-bottom">
          <th className={`${HEAD} pr-3 text-left`}>Asset</th>
          <th className={`${HEAD} hidden w-[38%] text-left sm:table-cell`}>
            <span className="sr-only">Range</span>
          </th>
          <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Normal month</th>
          <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Bad month</th>
          <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Size that risks $100</th>
        </tr>
      </thead>
      <tbody>
        {assets.map((asset) => (
          <tr key={asset.id} className="border-b border-border/60">
            <td className="py-2.5 pr-3">{asset.name}</td>
            <td className="hidden py-2.5 align-middle sm:table-cell">
              <span aria-hidden="true" className="relative block h-4 w-full">
                <span className="absolute top-0 h-4 w-px bg-border" style={{ left: `${place(0)}%` }} />
                <span
                  className="absolute top-1/2 h-px bg-negative/60"
                  style={{ left: `${place(asset.bad)}%`, width: `${place(asset.low) - place(asset.bad)}%` }}
                />
                <span
                  className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-sm bg-primary/70"
                  style={{ left: `${place(asset.low)}%`, width: `${place(asset.high) - place(asset.low)}%` }}
                />
              </span>
            </td>
            <td className={FIGURE}>
              {percent(asset.low)} to {percent(asset.high)}
            </td>
            <td className={`${FIGURE} text-negative`}>{percent(asset.bad)}</td>
            <td className={FIGURE}>{sizeFor(asset, 100)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Portfolio({ view }: { view: StressView }) {
  const raw = useSyncExternalStore(portfolioStore.subscribe, portfolioStore.read, () => null);
  const saved = useMemo(() => parseAmounts(raw), [raw]);
  const amounts = saved ?? EXAMPLE;
  const result = useMemo(() => portfolioRisk(view, amounts), [view, amounts]);
  const change = (id: string, text: string) => {
    const value = Number(text.replace(/[^\d.]/g, ""));
    const next: Amounts = { ...amounts, [id]: Number.isFinite(value) ? value : 0 };
    portfolioStore.write(next);
  };
  const rows = [...view.assets.map(({ id, name }) => ({ id, name })), { id: CASH, name: "Cash" }];
  const share = result ? result.badMonth / result.total : 0;

  return (
    <div className="mt-5 grid gap-8 lg:grid-cols-12 lg:gap-10">
      <div className="lg:col-span-4">
        <div className="flex items-baseline justify-between gap-4 border-b border-border pb-2">
          <span className="text-xs font-medium tracking-wide text-muted-foreground">
            {saved ? "Your amounts" : "Example amounts"}
          </span>
          <button
            type="button"
            onClick={() => portfolioStore.write(saved ? null : {})}
            className="text-xs text-primary underline-offset-4 hover:underline"
          >
            {saved ? "Back to the example" : "Clear and enter mine"}
          </button>
        </div>
        <ul>
          {rows.map(({ id, name }) => (
            <li key={id} className="flex items-center justify-between gap-4 border-b border-border/60">
              <label htmlFor={`amount-${id}`} className="py-2 text-sm">
                {name}
              </label>
              <span className="flex items-center font-mono text-sm tabular-nums">
                <span aria-hidden="true" className="text-muted-foreground">
                  $
                </span>
                <input
                  id={`amount-${id}`}
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="0"
                  value={amounts[id] ? amounts[id].toLocaleString("en-US") : ""}
                  onChange={(event) => change(id, event.target.value)}
                  className="w-24 bg-transparent py-2 text-right outline-none focus:bg-muted"
                />
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
          Amounts stay in this browser and are never sent anywhere.
        </p>
      </div>

      <div className="lg:col-span-8" aria-live="polite">
        {!result ? (
          <p className="font-serif text-[1.0625rem] italic text-muted-foreground">Enter an amount to see the risk.</p>
        ) : (
          <>
            <p className="font-serif text-2xl font-medium leading-snug tracking-tight">
              {result.badMonth > 0
                ? `A bad month could take ${dollars(result.badMonth)} of ${dollars(result.total)}, or ${Math.round(share * 100)}%.`
                : `${dollars(result.total)} in cash carries no market risk.`}
            </p>
            {result.largest && (
              <p className="mt-3 max-w-[65ch] font-serif text-[1.0625rem] leading-relaxed">
                {result.largest.name} is {Math.round(result.largest.money * 100)}% of the money and{" "}
                {Math.round(result.largest.risk * 100)}% of the risk. Together these holdings behave like{" "}
                {result.bets < 1.05 ? "one bet" : `${result.bets.toFixed(1)} separate bets`}.
              </p>
            )}
            <table className="mt-5 w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className={`${HEAD} text-left`}>If this happened again</th>
                  <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Change</th>
                  <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Share</th>
                </tr>
              </thead>
              <tbody>
                {result.shocks.map((shock) => (
                  <tr key={shock.name} className="border-b border-border/60">
                    <td className="py-2.5 pr-3">
                      {shock.name}
                      <span className="text-muted-foreground">, {monthYear(shock.start)}</span>
                      <span className="block font-serif text-[0.875rem] leading-snug text-muted-foreground">{shock.why}</span>
                    </td>
                    <td className={cn(FIGURE, "align-baseline", shock.change < 0 ? "text-negative" : "text-positive")}>
                      {shock.change > 0.5 ? "+" : ""}
                      {dollars(shock.change)}
                      {shock.estimated && <span aria-label=", partly estimated">*</span>}
                    </td>
                    <td className={`${FIGURE} align-baseline`}>{percent(shock.change / result.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {result.shocks.some((shock) => shock.estimated) && (
              <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
                * Includes an estimate for coins that did not exist yet, from how they usually move with Bitcoin.
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function ShockTable({ view }: { view: StressView }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[46rem] border-collapse text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-border align-bottom">
            <th className={`${HEAD} pr-3 text-left`}>Shock</th>
            {view.assets.map((asset) => (
              <th key={asset.id} className={`${HEAD} pl-3 text-right`}>
                {asset.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {view.shocks.map((shock) => (
            <tr key={shock.name} className="border-b border-border/60">
              <td className="py-2.5 pr-3">
                {shock.name}
                <span className="block text-[0.6875rem] text-muted-foreground">
                  {formatShortDate(shock.start)} to {formatShortDate(shock.end)}
                </span>
              </td>
              {view.assets.map((asset) => {
                const move = shock.moves[asset.id];
                return (
                  <td
                    key={asset.id}
                    className={cn(
                      "py-2.5 pl-3 text-right font-mono tabular-nums",
                      move && move.move <= -0.2 && "text-negative",
                      move?.estimated && "italic"
                    )}
                  >
                    {move ? `${percent(move.move)}${move.estimated ? "*" : ""}` : "–"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
        * Estimated from how the coin usually moves with Bitcoin, because it did not exist yet.
      </p>
    </div>
  );
}

export default function StressPage() {
  const { data, error, isLoading, refetch } = useAhead();
  const view = data?.stress;

  if (error || (data && !view)) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8">
        <DataLoadError title="The stress test could not be loaded" onRetry={() => refetch()} />
      </div>
    );
  }
  if (isLoading || !view) {
    return (
      <div className="mx-auto w-full max-w-6xl animate-pulse space-y-6 px-4 py-14 sm:px-8" aria-label="Loading the stress test">
        <div className="h-12 w-3/4 rounded bg-muted" />
        <div className="h-72 w-full rounded bg-muted" />
      </div>
    );
  }

  const worst = view.assets.reduce((a, b) => (b.bad < a.bad ? b : a));
  const stocks = view.assets.find((asset) => asset.id === "sp500_price") ?? view.assets[0];
  const checked = view.assets.filter((asset) => asset.inside != null).map((asset) => asset.inside as number);

  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-8">
      <section className="pt-10 sm:pt-14">
        <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">
          Stress test · Prices to {formatShortDate(view.as_of)}
        </span>
        <h1 className="mt-4 max-w-4xl font-serif text-4xl font-medium leading-[1.08] tracking-tight sm:text-5xl">
          A bad month now means {percent(stocks.bad)} for the S&amp;P 500 and {percent(worst.bad)} for {worst.name}.
        </h1>
        <p className="mt-5 max-w-[70ch] font-serif text-lg leading-relaxed text-muted-foreground sm:text-xl">
          Enter what you hold to see how much a bad month or a repeat of a past shock could cost.
        </p>
      </section>

      <div className="rule mt-10" />
      <section className="mt-8">
        <h2 className="text-sm font-semibold tracking-tight">Test a portfolio</h2>
        <Portfolio view={view} />
      </section>

      <div className="rule mt-10" />
      <section className="mt-8">
        <h2 className="text-sm font-semibold tracking-tight">How far each asset can move in a month</h2>
        <p className="mt-0.5 max-w-[70ch] font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
          Eight months in ten should land in the normal range. One in twenty should be worse than the bad month.
        </p>
        <RangeTable assets={view.assets} />
        <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
          Set by how much each price has been moving lately and how its past months turned out at that pace.
          {checked.length > 0 &&
            ` Checked with earlier data only, ${Math.round(Math.min(...checked) * 100)}% to ${Math.round(Math.max(...checked) * 100)}% of months since 2020 landed inside.`}
        </p>
      </section>

      <div className="mt-10">
        <Disclosure title="Every asset in every shock" summary="What each one did in the seven shocks used above.">
          <ShockTable view={view} />
        </Disclosure>
      </div>
    </div>
  );
}
