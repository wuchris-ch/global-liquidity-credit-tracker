"use client";

import { ChartSection } from "@/components/chart-section";
import { DataLoadError } from "@/components/data-load-error";
import { MacroLinks } from "@/components/macro-links";
import { PaperLineChart } from "@/components/paper-line-chart";
import { useMacro } from "@/hooks/use-documents";
import type { MacroResponse } from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import { percent } from "@/lib/insights";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-2 text-right font-mono tabular-nums whitespace-nowrap sm:pl-4";

function tone(value: number | null): string {
  if (value == null || Math.abs(value) < 0.0005) return "text-muted-foreground";
  return value > 0 ? "text-positive" : "text-negative";
}

function trillions(value: number): string {
  return `$${value.toFixed(1)}T`;
}

const dollars = (value: number) =>
  `$${value.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 })}`;

function month(date: string): string {
  return new Date(date).toLocaleDateString("en-US", { month: "long", timeZone: "UTC" });
}

function WorldMoney({ world }: { world: MacroResponse["world"] }) {
  const { money, bank } = world.totals;
  const oldest = (field: "money" | "bank") => month(world.areas.map((area) => area[field].as_of).sort()[0]);
  return (
    <section className="mt-8 grid gap-10 lg:grid-cols-12">
      <div className="lg:col-span-6">
        <h2 className="font-serif text-2xl font-medium tracking-tight">World money</h2>
        <table className="mt-4 w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border align-bottom">
              <th className={`${HEAD} pr-2 text-left`}>Where</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>Cash and deposits</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>In a year</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>Central bank</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>In a year</th>
            </tr>
          </thead>
          <tbody>
            {world.areas.map((area) => (
              <tr key={area.id} className="border-b border-border/60">
                <td className="py-2.5 pr-2">{area.name}</td>
                <td className={FIGURE}>{trillions(area.money.usd_tn)}</td>
                <td className={`${FIGURE} ${tone(area.money.year)}`}>{percent(area.money.year, 1)}</td>
                <td className={FIGURE}>{trillions(area.bank.usd_tn)}</td>
                <td className={`${FIGURE} ${tone(area.bank.year)}`}>{percent(area.bank.year, 1)}</td>
              </tr>
            ))}
            <tr className="border-b border-border/60 bg-muted/40 font-medium">
              <td className="py-2.5 pr-2">Total</td>
              <td className={FIGURE}>{trillions(money.usd_tn)}</td>
              <td className={`${FIGURE} ${tone(money.year_fixed)}`}>{percent(money.year_fixed, 1)}</td>
              <td className={FIGURE}>{trillions(bank.usd_tn)}</td>
              <td className={`${FIGURE} ${tone(bank.year_fixed)}`}>{percent(bank.year_fixed, 1)}</td>
            </tr>
          </tbody>
        </table>
        <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
          Growth is in each area&apos;s own currency. The oldest deposit figure is for {oldest("money")} and the
          oldest central bank figure is for {oldest("bank")}.
        </p>
      </div>
      <ChartSection
        className="lg:col-span-6"
        title="World money, growth over a year"
        reading={`Exchange rates cause about ${Math.round(world.currency_share * 100)}% of the quarterly swings in the dollar total.`}
        source="Federal Reserve, ECB, Bank of Japan, People's Bank of China and BIS."
      >
        <PaperLineChart
          data={world.history}
          lines={[
            { key: "actual", name: "In dollars", color: "var(--primary)" },
            { key: "fixed", name: "Currencies held fixed", color: "var(--chart-1)" },
          ]}
          format={(value) => `${value < 0 ? "−" : ""}${Math.abs(value).toFixed(0)}%`}
          zeroLine
        />
      </ChartSection>
    </section>
  );
}

function MoneySignal({ signal }: { signal: NonNullable<MacroResponse["signal"]> }) {
  const state = signal.growing ? "growing" : "shrinking";
  return (
    <section className="mt-8">
      <h2 className="font-serif text-2xl font-medium tracking-tight">Does world money lead Bitcoin?</h2>
      <p className="mt-3 max-w-[70ch] font-serif text-[1.0625rem] leading-relaxed">
        In dollars, world money has been {state} since {formatShortDate(signal.since)}. Bitcoin has done worse
        in the 13 weeks after a shrinking reading. {signal.reading}
      </p>
      <div className="mt-6 grid gap-10 lg:grid-cols-12">
        <ChartSection
          className="lg:col-span-7"
          title="Bitcoin, shaded while world money was shrinking"
          source={`Weekly, each step up the scale is ten times the price. World money as published, through ${formatShortDate(signal.as_of)}.`}
        >
          <PaperLineChart
            data={signal.history}
            lines={[{ key: "bitcoin", name: "Bitcoin", color: "var(--primary)" }]}
            bands={signal.shrinking}
            format={dollars}
            height={320}
            log
          />
        </ChartSection>
        <div className="space-y-10 lg:col-span-5">
          <div>
            <h3 className="text-sm font-semibold tracking-tight">Next 13 weeks, middle result</h3>
            <table className="mt-3 w-full border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-border align-bottom">
                  <th className={`${HEAD} pr-2 text-left`}>Asset</th>
                  <th className={`${HEAD} pl-3 text-right`}>After growing</th>
                  <th className={`${HEAD} pl-3 text-right`}>After shrinking</th>
                </tr>
              </thead>
              <tbody>
                {signal.after.map((row) => (
                  <tr key={row.id} className="border-b border-border/60">
                    <td className="py-2.5 pr-2">{row.name}</td>
                    {[row.growing, row.shrinking].map((result, index) => (
                      <td key={index} className={FIGURE}>
                        <span className={tone(result.median)}>{percent(result.median)}</span>
                        <span className="block text-[0.6875rem] text-muted-foreground">
                          rose {Math.round(result.up * 100)}% of the time
                        </span>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      <h3 className="mt-8 text-sm font-semibold tracking-tight">Bitcoin by year</h3>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className={`${HEAD} sticky left-0 bg-background pr-3 text-left`}>Held</th>
              {signal.years.map((row) => (
                <th key={row.year} className={`${HEAD} pl-3 text-right`}>{row.year}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(["hold", "rule"] as const).map((key) => (
              <tr key={key} className="border-b border-border/60">
                <td className="sticky left-0 bg-background py-2.5 pr-3 sm:whitespace-nowrap">
                  {key === "hold" ? "All the time" : "Only while money grew"}
                </td>
                {signal.years.map((row) => (
                  <td key={row.year} className={`${FIGURE} ${tone(row[key])}`}>{percent(row[key])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
        Trades happen one week after each reading and cost 0.13%. {signal.years.at(-1)?.year} runs through{" "}
        {formatShortDate(signal.as_of)}.
      </p>
    </section>
  );
}

export default function MacroPage() {
  const { data, error, isLoading, refetch } = useMacro();

  if (error) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8">
        <DataLoadError title="The macro page could not be loaded" onRetry={() => refetch()} />
      </div>
    );
  }
  if (isLoading || !data) {
    return (
      <div className="mx-auto w-full max-w-6xl animate-pulse space-y-6 px-4 py-14 sm:px-8" aria-label="Loading the macro page">
        <div className="h-12 w-3/4 rounded bg-muted" />
        <div className="h-72 w-full rounded bg-muted" />
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-8">
      <section className="pt-10 sm:pt-14">
        <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">
          Macro · 13 weeks to {formatShortDate(data.as_of)}
        </span>
        <h1 className="mt-4 max-w-4xl font-serif text-4xl font-medium leading-[1.08] tracking-tight sm:text-5xl">
          {data.brief.headline}
        </h1>
        <div className="mt-5 max-w-[70ch] space-y-3 font-serif text-lg leading-relaxed text-muted-foreground">
          {data.brief.sentences.map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
        </div>
      </section>
      <div className="rule mt-10" />
      <WorldMoney world={data.world} />
      <div className="rule mt-10" />
      <MacroLinks macro={data} />
      {data.signal && (
        <>
          <div className="rule mt-10" />
          <MoneySignal signal={data.signal} />
        </>
      )}
    </div>
  );
}
