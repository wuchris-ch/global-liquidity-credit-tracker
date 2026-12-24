"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartSection } from "@/components/chart-section";
import { LiquidityAhead, RateExpectations } from "@/components/fed-outlook";
import { DataLoadError } from "@/components/data-load-error";
import { Disclosure } from "@/components/disclosure";
import { PaperLineChart } from "@/components/paper-line-chart";
import { PrintingSection } from "@/components/printing-section";
import { useAhead, useFedWatch } from "@/hooks/use-documents";
import type { FedWatchResponse } from "@/lib/api";
import {
  AXIS_LINE,
  AXIS_TICK,
  GRID_PROPS,
  TOOLTIP_LABEL_STYLE,
  TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatScheduledDate, formatShortDate } from "@/lib/data-status";
import { evidenceLabel, flowDollars, percent } from "@/lib/insights";

const WINDOWS = [
  { key: "1", label: "1 week" },
  { key: "4", label: "4 weeks" },
  { key: "13", label: "13 weeks" },
  { key: "52", label: "1 year" },
];

const KIND_LABEL = { policy: "Policy", speech: "Speech", operations: "Operations" } as const;
const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-2 sm:pl-4 text-right font-mono tabular-nums whitespace-nowrap";

function tone(value: number): string {
  if (Math.abs(value) < 0.05) return "text-muted-foreground";
  return value > 0 ? "text-positive" : "text-negative";
}

function FlowTable({ sheet }: { sheet: FedWatchResponse["balance_sheet"] }) {
  const windows = WINDOWS.filter(({ key }) => sheet.windows[key]);
  const rows = sheet.windows[windows[0].key].flows.map(({ id, label }) => ({ id, label }));
  const flow = (key: string, id: string) =>
    sheet.windows[key].flows.find((item) => item.id === id)?.change ?? 0;
  const total = (label: string, pick: (key: string) => number, strong = false) => (
    <tr className="border-b border-border">
      <td className={`py-2.5 pr-4 ${strong ? "font-semibold" : "font-medium"}`}>{label}</td>
      {windows.map(({ key }) => (
        <td key={key} className={`${FIGURE} ${strong ? "font-semibold" : ""} ${tone(pick(key))}`}>
          {flowDollars(pick(key))}
        </td>
      ))}
    </tr>
  );
  const line = ({ id, label }: { id: string; label: string }) => (
    <tr key={id} className="border-b border-border/60 text-muted-foreground">
      <td className="py-2 pl-2 pr-2 sm:pl-4 sm:pr-4">{label}</td>
      {windows.map(({ key }) => (
        <td key={key} className={`${FIGURE} py-2`}>{flowDollars(flow(key, id))}</td>
      ))}
    </tr>
  );
  const moved = ["treasury_account", "reverse_repo"];

  return (
    <div className="mt-4 overflow-x-auto">
      <table className="w-full border-collapse text-xs sm:min-w-[34rem] sm:text-sm">
        <thead>
          <tr className="border-b border-border">
            <th className={`${HEAD} pr-4 text-left`}>Effect on liquidity</th>
            {windows.map(({ key, label }) => (
              <th key={key} className={`${HEAD} pl-2 text-right sm:pl-4`}>{label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {total("Created or withdrawn by the Fed", (key) => sheet.windows[key].fed_created)}
          {rows.filter((row) => !moved.includes(row.id)).map(line)}
          {total("Released or absorbed by other accounts", (key) => sheet.windows[key].cash_moved)}
          {rows.filter((row) => moved.includes(row.id)).map(line)}
          {total("Change in net liquidity", (key) => sheet.windows[key].net_liquidity_change, true)}
        </tbody>
      </table>
    </div>
  );
}

function PurchasePlan({ purchases }: { purchases: FedWatchResponse["purchases"] }) {
  const recent = purchases.schedule.filter((period) => period.start >= "2025-12-01");
  const current = purchases.current;
  if (!current || !recent.length) {
    return (
      <p className="mt-4 font-serif italic text-muted-foreground">
        The New York Fed purchase plan could not be read on the last update.
      </p>
    );
  }
  return (
    <ChartSection
      className="mt-8"
      title="Treasury bill purchases by monthly plan"
      reading={`The current plan covers ${formatShortDate(current.start)} to ${formatScheduledDate(current.end)}. The Fed has bought $${current.bought_bn} billion of the $${current.planned_bn} billion planned.`}
      source="New York Fed purchase schedule and operation results. Bars are labeled by plan start date."
    >
      <div className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-[0.6875rem] text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-2.5 w-2.5 bg-[var(--primary)]" />
          New money (reserve management)
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-2.5 w-2.5 bg-[var(--chart-3)] opacity-50" />
          Replacing maturing securities
        </span>
      </div>
      <div className="h-60 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={recent} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid {...GRID_PROPS} />
            <XAxis
              dataKey="start"
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={AXIS_LINE}
              tickFormatter={(value) => formatShortDate(String(value)).replace(/, \d{4}$/, "")}
            />
            <YAxis
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={44}
              tickFormatter={(value) => `$${value}B`}
            />
            <Tooltip
              cursor={{ fill: "var(--border)", opacity: 0.35 }}
              contentStyle={TOOLTIP_STYLE}
              labelStyle={TOOLTIP_LABEL_STYLE}
              labelFormatter={(label) => `Plan from ${formatShortDate(String(label))}`}
              formatter={(value, name) => [`$${value}B`, String(name)]}
            />
            <Bar
              dataKey="reserve_management_bn"
              name="New money"
              stackId="plan"
              fill="var(--primary)"
              isAnimationActive={false}
            />
            <Bar
              dataKey="reinvestment_bn"
              name="Reinvestment"
              stackId="plan"
              fill="var(--chart-3)"
              fillOpacity={0.5}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartSection>
  );
}

function Statement({ statement }: { statement: FedWatchResponse["statement"] }) {
  if (!statement) {
    return (
      <p className="mt-3 font-serif italic text-muted-foreground">
        The two latest statements could not be compared on the last update.
      </p>
    );
  }
  return (
    <>
      <p className="mt-0.5 font-serif text-[0.9375rem] italic text-muted-foreground">
        <a className="underline underline-offset-4" href={statement.url}>
          {formatShortDate(statement.date)}
        </a>{" "}
        against{" "}
        <a className="underline underline-offset-4" href={statement.previous_url}>
          {formatShortDate(statement.previous_date)}
        </a>
        . {statement.unchanged} sentences did not change.
      </p>
      {statement.changes.length === 0 ? (
        <p className="mt-4 font-serif">The wording is identical.</p>
      ) : (
        <ul className="mt-4 divide-y divide-border border-y border-border">
          {statement.changes.map((change, index) => (
            <li key={index} className="space-y-2 py-4 font-serif leading-relaxed">
              {change.before && (
                <p className="text-muted-foreground">
                  <span className="mr-2 font-mono text-[0.6875rem] uppercase tracking-wide">
                    {change.after ? "Before" : "Removed"}
                  </span>
                  {change.before}
                </p>
              )}
              {change.after && (
                <p>
                  <span className="mr-2 font-mono text-[0.6875rem] uppercase tracking-wide text-primary">
                    {change.before ? "Now" : "Added"}
                  </span>
                  {change.after}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function SignalTable({ signals }: { signals: FedWatchResponse["signals"] }) {
  const rows = signals.results.filter((row) => row.horizon === 13 && row.gap != null);
  const supported = signals.results.filter((row) => row.supported);
  const strongest = [...signals.results]
    .filter((row) => row.q_value != null && !row.supported && row.q_value <= 0.25)
    .sort((a, b) => (a.q_value ?? 1) - (b.q_value ?? 1));
  const names = [...new Set(strongest.map((row) => row.asset))];
  return (
    <>
      <p className="mt-3 max-w-[70ch] font-serif text-[1.0625rem] leading-relaxed">
        {supported.length === 0
          ? `None of ${signals.tests} combinations of signal, asset and holding period passes.`
          : `${supported.length} of ${signals.tests} combinations of signal, asset and holding period ${supported.length === 1 ? "passes" : "pass"}.`}
        {names.length > 0 &&
          ` The closest ${names.length === 1 ? "is" : "are"} ${names.join(" and ")}, which narrowly ${names.length === 1 ? "misses" : "miss"} the bar.`}{" "}
        Each test compares returns after liquidity ran unusually high with returns after it ran
        unusually low, then checks how often shuffled timing does as well.
      </p>
      <div className="mt-6">
      <Disclosure title="Every result over the next 13 weeks" summary="Average return after high and after low readings, for each asset.">
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:min-w-[38rem] sm:text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className={`${HEAD} pr-4 text-left`}>Next 13 weeks</th>
              <th className={`${HEAD} pl-4 text-right`}>After high</th>
              <th className={`${HEAD} pl-4 text-right`}>After low</th>
              <th className={`${HEAD} pl-4 text-right`}>Difference</th>
              <th className={`${HEAD} pl-4 text-right`}>Verdict</th>
            </tr>
          </thead>
          {Object.entries(signals.labels).map(([signal, label]) => (
            <tbody key={signal}>
              <tr>
                <th colSpan={5} scope="colgroup" className="pb-1 pt-5 text-left text-sm font-semibold">
                  {label}
                </th>
              </tr>
              {rows
                .filter((row) => row.signal === signal)
                .map((row) => (
                  <tr key={row.asset_id} className="border-b border-border/60">
                    <td className="py-2 pr-4">{row.asset}</td>
                    <td className={`${FIGURE} py-2`}>{percent(row.mean_loose, 1)}</td>
                    <td className={`${FIGURE} py-2`}>{percent(row.mean_tight, 1)}</td>
                    <td className={`${FIGURE} py-2`}>{percent(row.gap, 1)}</td>
                    <td className="py-2 pl-4 text-right text-muted-foreground">{evidenceLabel(row)}</td>
                  </tr>
                ))}
            </tbody>
          ))}
        </table>
      </div>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Weekly since {formatShortDate(signals.history_start)}, or each asset&apos;s first price.
        Signals are 13-week changes, read on the Friday after release and entered a week later. The
        verdict controls false discoveries at {Math.round(signals.alpha * 100)}% across all{" "}
        {signals.tests} tests.
      </p>
      </Disclosure>
      </div>
    </>
  );
}

export default function FedPage() {
  const { data, error, isLoading, refetch } = useFedWatch();
  const ahead = useAhead().data;

  if (error) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8">
        <DataLoadError title="The Fed page could not be loaded" onRetry={() => refetch()} />
      </div>
    );
  }
  if (isLoading || !data) {
    return (
      <div className="mx-auto w-full max-w-6xl animate-pulse space-y-6 px-4 py-14 sm:px-8" aria-label="Loading the Fed page">
        <div className="h-12 w-3/4 rounded bg-muted" />
        <div className="h-24 w-full max-w-2xl rounded bg-muted" />
        <div className="h-72 w-full rounded bg-muted" />
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-8">
      <section className="pt-10 sm:pt-14">
        <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">
          The Fed · Balance sheet through {formatShortDate(data.as_of)}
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

      {ahead?.rates && (
        <>
          <div className="rule mt-10" />
          <RateExpectations rates={ahead.rates} />
        </>
      )}
      {ahead?.liquidity && (
        <>
          <div className="rule mt-10" />
          <LiquidityAhead
            path={ahead.liquidity}
            tested={{ supported: data.signals.results.filter((row) => row.supported).length }}
          />
        </>
      )}

      <div className="rule mt-10" />
      <section className="mt-8">
        <h2 className="text-sm font-semibold tracking-tight">Where the money came from</h2>
        <p className="mt-0.5 max-w-[70ch] font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
          Net liquidity is Fed assets minus the Treasury&apos;s cash account and reverse repo. The
          lines add up to the total.
        </p>
        <FlowTable sheet={data.balance_sheet} />
        <PurchasePlan purchases={data.purchases} />
      </section>

      <div className="rule mt-10" />
      {data.printing ? (
        <PrintingSection view={data.printing}>
          <SignalTable signals={data.signals} />
        </PrintingSection>
      ) : (
        <section className="mt-8">
          <h2 className="text-sm font-semibold tracking-tight">Has Fed liquidity predicted returns?</h2>
          <SignalTable signals={data.signals} />
        </section>
      )}

      <div className="rule mt-10" />
      <div className="mt-8 grid gap-10 lg:grid-cols-12">
        <section className="lg:col-span-6">
          <h2 className="text-sm font-semibold tracking-tight">Latest from the Fed</h2>
          {data.news.length === 0 ? (
            <p className="mt-3 font-serif italic text-muted-foreground">
              No announcements could be read on the last update.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-border border-y border-border">
              {data.news.slice(0, 10).map((item) => (
                <li key={`${item.url}-${item.date}-${item.title}`} className="py-3">
                  <p className="font-mono text-[0.6875rem] text-muted-foreground">
                    {formatShortDate(item.date)} · {KIND_LABEL[item.kind]}
                  </p>
                  <a
                    href={item.url}
                    className="mt-0.5 block font-serif text-[1.0625rem] leading-snug underline-offset-4 hover:underline"
                  >
                    {item.title}
                  </a>
                  {item.kind === "operations" && (
                    <p className="mt-1 font-serif text-sm text-muted-foreground">{item.summary}</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="lg:col-span-6">
          <h2 className="text-sm font-semibold tracking-tight">What changed in the policy statement</h2>
          <Statement statement={data.statement} />
        </section>
      </div>

      <div className="rule mt-10" />
      <div className="mt-8 grid gap-10 lg:grid-cols-2">
        <ChartSection
          title="Net liquidity and bank reserves"
          reading="Reserves are the cash banks hold at the Fed. Net liquidity also counts currency in circulation."
          source="Federal Reserve H.4.1 and FRED. Wednesday levels."
        >
          <PaperLineChart
            data={data.balance_sheet.history}
            lines={[
              { key: "net_liquidity", name: "Net liquidity", color: "var(--primary)" },
              { key: "reserves", name: "Bank reserves", color: "var(--chart-1)" },
            ]}
            format={(value) => `$${(value / 1000).toFixed(1)}T`}
          />
        </ChartSection>
        <ChartSection
          title="Repo pressure"
          reading="Overnight repo rate minus the rate the Fed pays on reserves. Rising values mean cash is harder to find."
          source="SOFR minus interest on reserve balances, daily, basis points."
        >
          <PaperLineChart
            data={data.repo.data}
            lines={[{ key: "value", name: "Spread", color: "var(--primary)" }]}
            format={(value) => `${Math.round(value)}bp`}
            zeroLine
          />
        </ChartSection>
      </div>

    </div>
  );
}
