"use client";

import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartSection } from "@/components/chart-section";
import { RangeTabs } from "@/components/range-tabs";
import { useMultipleSeries, useSeriesList } from "@/hooks/use-series-data";
import { signed } from "@/lib/brief";
import {
  AXIS_LINE,
  AXIS_TICK,
  GRID_PROPS,
  TOOLTIP_LABEL_STYLE,
  TOOLTIP_STYLE,
  formatTickDate,
  formatTooltipDate,
} from "@/lib/chart-theme";
import { formatUnit, viewSeries, VIEW_LEAD_YEARS, type SeriesView } from "@/lib/series-views";
import { getDateRange, type TimeRange } from "@/lib/utils";
import type { SeriesInfo } from "@/lib/api";

const SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--pillar-stress)",
  "var(--chart-3)",
  "var(--pillar-credit)",
];
const MAX_SERIES = 5;
const CHART_HEIGHT = 380;
const RANGES: TimeRange[] = ["3m", "1y", "2y", "5y", "10y", "all"];

const VIEWS: { value: SeriesView; label: string; reading: string }[] = [
  {
    value: "indexed",
    label: "Growth",
    reading: "Every line starts at 100, so you can compare how much each has grown.",
  },
  {
    value: "actual",
    label: "Actual values",
    reading: "Real units. When units differ, the first line uses the left axis and the rest use the right.",
  },
  {
    value: "yearly",
    label: "Yearly change",
    reading: "Percent change from a year earlier. Interest rates show the change in percentage points.",
  },
  {
    value: "history",
    label: "How unusual",
    reading: "Distance from each line's own two-year average, in standard deviations. Beyond 2 is rare.",
  },
];

interface State {
  ids: string[];
  view: SeriesView;
  range: TimeRange;
}

const PRESETS: (State & { label: string })[] = [
  { label: "Fed liquidity and stocks", ids: ["fed_net_liquidity_level", "sp500_price"], view: "actual", range: "5y" },
  { label: "Bitcoin and stablecoins", ids: ["bitcoin_price", "stablecoin_supply"], view: "yearly", range: "5y" },
  { label: "Zcash price and private use", ids: ["zcash_price", "zcash_shielded_supply"], view: "actual", range: "2y" },
  { label: "Ethena and USDe", ids: ["ena_price", "usde_supply"], view: "actual", range: "2y" },
  { label: "Money and bank credit growth", ids: ["us_m2", "us_bank_credit_total"], view: "yearly", range: "10y" },
  { label: "Central bank balance sheets", ids: ["fed_total_assets", "ecb_total_assets", "boj_total_assets"], view: "indexed", range: "5y" },
  { label: "Bond spreads", ids: ["ice_bofa_us_high_yield_spread", "ice_bofa_us_ig_spread"], view: "actual", range: "2y" },
];

function readAddress(): State {
  const query = new URLSearchParams(window.location.search);
  const ids = (query.get("series") ?? "").split(",").filter(Boolean).slice(0, MAX_SERIES);
  if (!ids.length) return PRESETS[0];
  return {
    ids,
    view: VIEWS.find((item) => item.value === query.get("view"))?.value ?? "indexed",
    range: RANGES.find((item) => item === query.get("range")) ?? "2y",
  };
}

function viewUnit(view: SeriesView, unit: string | undefined): string | undefined {
  if (view === "actual") return unit;
  return view === "yearly" ? "percent" : undefined;
}

function Dot({ index }: { index: number }) {
  return (
    <span
      aria-hidden="true"
      className="h-2 w-2 shrink-0 rounded-full"
      style={{ backgroundColor: SERIES_COLORS[index] }}
    />
  );
}

function Explorer() {
  const [{ ids, view, range }, setState] = useState<State>(readAddress);
  const [query, setQuery] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const address = `${window.location.pathname}?series=${ids.join(",")}&view=${view}&range=${range}`;
    window.history.replaceState(window.history.state, "", ids.length ? address : window.location.pathname);
  }, [ids, view, range]);

  const { start, end } = useMemo(() => getDateRange(range), [range]);
  const loadStart = useMemo(() => {
    const date = new Date(start);
    date.setDate(date.getDate() - Math.ceil(VIEW_LEAD_YEARS[view] * 366));
    return date.toISOString().slice(0, 10);
  }, [start, view]);

  const { series: catalog, isLoading: listLoading, error: listError } = useSeriesList();
  const { data: loaded, isLoading: dataLoading } = useMultipleSeries(ids, {
    start: loadStart,
    end,
    enabled: ids.length > 0,
  });
  const byId = useMemo(() => new Map(catalog.map((item) => [item.id, item])), [catalog]);
  const nameOf = (id: string) => byId.get(id)?.name ?? id;

  const leftUnit = viewUnit(view, byId.get(ids[0])?.unit);
  const onRight = (id: string) => viewUnit(view, byId.get(id)?.unit) !== leftUnit;
  const rightUnits = [...new Set(ids.filter(onRight).map((id) => byId.get(id)?.unit))];
  const rightUnit = rightUnits.length === 1 ? rightUnits[0] : undefined;

  const drawn = useMemo(
    () =>
      Object.fromEntries(
        ids.map((id) => [id, viewSeries(loaded[id] ?? [], view, start, byId.get(id)?.unit)])
      ),
    [ids, loaded, view, start, byId]
  );
  const chartData = useMemo(() => {
    const rows = new Map<string, Record<string, string | number>>();
    for (const id of ids) {
      for (const point of drawn[id] ?? []) {
        const row = rows.get(point.date) ?? { date: point.date };
        row[id] = point.value;
        rows.set(point.date, row);
      }
    }
    return [...rows.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }, [ids, drawn]);
  const missing = dataLoading ? [] : ids.filter((id) => !drawn[id]?.length);

  const toggle = useCallback((id: string) => {
    setState((current) => ({
      ...current,
      ids: current.ids.includes(id)
        ? current.ids.filter((item) => item !== id)
        : [...current.ids, id].slice(0, MAX_SERIES),
    }));
  }, []);

  const groups = useMemo(() => {
    const words = query.trim().toLowerCase();
    const result = new Map<string, SeriesInfo[]>();
    for (const item of catalog) {
      if (words && !`${item.name} ${item.id} ${item.category}`.toLowerCase().includes(words)) continue;
      result.set(item.category, [...(result.get(item.category) ?? []), item]);
    }
    return [...result.entries()];
  }, [catalog, query]);

  const downloadCsv = () => {
    const quote = (text: string) => (/[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text);
    const lines = [
      ["date", ...ids.map((id) => quote(nameOf(id)))].join(","),
      ...chartData.map((row) => [row.date, ...ids.map((id) => row[id] ?? "")].join(",")),
    ];
    const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${ids.join("-")}-${view}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };
  const copyLink = () => {
    navigator.clipboard.writeText(window.location.href).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    });
  };

  const pill = (active: boolean) =>
    `rounded-sm px-2 py-1 text-xs transition-colors ${
      active
        ? "bg-foreground text-background"
        : "text-muted-foreground hover:bg-muted hover:text-foreground"
    }`;
  const action = "text-sm text-primary underline-offset-4 hover:underline";
  const figure = "py-2.5 pl-4 text-right font-mono tabular-nums whitespace-nowrap";
  const head = "py-2 pl-4 text-right text-xs font-medium tracking-wide text-muted-foreground";

  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-8">
      <section className="pt-10 sm:pt-14">
        <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">Explore</span>
        <h1 className="mt-4 max-w-4xl font-serif text-4xl font-medium leading-[1.08] tracking-tight sm:text-5xl">
          Compare anything on this site.
        </h1>
        <div className="mt-7 flex flex-wrap gap-2" role="group" aria-label="Ready-made comparisons">
          {PRESETS.map((preset) => {
            const active = preset.ids.join() === ids.join();
            return (
              <button
                key={preset.label}
                type="button"
                aria-pressed={active}
                onClick={() => setState(preset)}
                className={`rounded-sm border px-2.5 py-1.5 text-xs transition-colors ${
                  active ? "border-foreground bg-muted" : "border-border hover:border-foreground/40 hover:bg-muted"
                }`}
              >
                {preset.label}
              </button>
            );
          })}
        </div>
      </section>

      <div className="rule mt-8" />
      <ChartSection
        className="mt-8"
        title={ids.length ? ids.map(nameOf).join(", ") : "Pick a series below"}
        reading={ids.length ? VIEWS.find((item) => item.value === view)?.reading : undefined}
        control={
          <RangeTabs
            value={range}
            onChange={(next) => setState((current) => ({ ...current, range: next }))}
            ranges={RANGES}
          />
        }
      >
        <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-3">
          <div role="group" aria-label="Show as" className="flex flex-wrap items-center gap-1">
            {VIEWS.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={view === item.value}
                onClick={() => setState((current) => ({ ...current, view: item.value }))}
                className={pill(view === item.value)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {ids.map((id, index) => (
              <span
                key={id}
                className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-card px-2 py-1 text-xs"
              >
                <Dot index={index} />
                {nameOf(id)}
                <button
                  type="button"
                  onClick={() => toggle(id)}
                  aria-label={`Remove ${nameOf(id)}`}
                  className="ml-0.5 text-muted-foreground transition-colors hover:text-foreground"
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
        {missing.length > 0 && (
          <p className="mb-2 text-sm text-negative">
            No data in this window for {missing.map(nameOf).join(", ")}.
          </p>
        )}
        {ids.length === 0 ? (
          <p className="py-24 text-center font-serif italic text-muted-foreground">
            Choose a comparison above, or add a series below.
          </p>
        ) : dataLoading ? (
          <div className="animate-pulse rounded bg-muted" style={{ height: CHART_HEIGHT }} aria-label="Loading chart data" />
        ) : (
          <ResponsiveContainer width="100%" height={CHART_HEIGHT}>
            <LineChart data={chartData} margin={{ top: 8, right: ids.some(onRight) ? 0 : 24, left: 0, bottom: 0 }}>
              <CartesianGrid {...GRID_PROPS} />
              <XAxis dataKey="date" tick={AXIS_TICK} tickLine={false} axisLine={AXIS_LINE} tickFormatter={formatTickDate} minTickGap={48} />
              <YAxis
                yAxisId="left"
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={false}
                width={62}
                domain={["auto", "auto"]}
                tickFormatter={(value) => formatUnit(value, leftUnit)}
              />
              {ids.some(onRight) && (
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={false}
                  width={62}
                  domain={["auto", "auto"]}
                  tickFormatter={(value) => formatUnit(value, rightUnit)}
                />
              )}
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={TOOLTIP_LABEL_STYLE}
                labelFormatter={formatTooltipDate}
                formatter={(value, _name, item) => {
                  const id = String(item.dataKey);
                  return [formatUnit(Number(value), viewUnit(view, byId.get(id)?.unit)), nameOf(id)];
                }}
              />
              {(view === "yearly" || view === "history") && (
                <ReferenceLine yAxisId="left" y={0} stroke="var(--muted-foreground)" strokeOpacity={0.5} />
              )}
              {ids.map((id, index) => (
                <Line
                  key={id}
                  yAxisId={onRight(id) ? "right" : "left"}
                  type="linear"
                  dataKey={id}
                  name={nameOf(id)}
                  stroke={SERIES_COLORS[index]}
                  strokeWidth={1.5}
                  dot={false}
                  connectNulls
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        )}
      </ChartSection>

      {ids.length > 0 && !dataLoading && (
        <section className="mt-8" aria-label="Figures for this window">
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <h2 className="text-sm font-semibold tracking-tight">Over this window</h2>
            <div className="flex gap-5">
              <button type="button" onClick={copyLink} className={action}>
                {copied ? "Link copied" : "Copy link to this view"}
              </button>
              <button type="button" onClick={downloadCsv} className={action}>
                Download CSV
              </button>
            </div>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="py-2 pr-4 text-left text-xs font-medium tracking-wide text-muted-foreground">Series</th>
                  <th className={head}>Latest</th>
                  <th className={`${head} hidden sm:table-cell`}>Lowest</th>
                  <th className={`${head} hidden sm:table-cell`}>Highest</th>
                  <th className={head}>Change</th>
                </tr>
              </thead>
              <tbody>
                {ids.map((id, index) => {
                  const unit = byId.get(id)?.unit;
                  const values = (loaded[id] ?? []).filter((point) => point.date >= start).map((point) => point.value);
                  if (!values.length) return null;
                  const first = values[0];
                  const latest = values[values.length - 1];
                  const change =
                    unit === "percent"
                      ? `${signed(latest - first)} points`
                      : first !== 0
                        ? `${signed((latest / first - 1) * 100, 1)}%`
                        : "–";
                  return (
                    <tr key={id} className="border-b border-border">
                      <td className="py-2.5 pr-4">
                        <span className="flex items-center gap-2">
                          <Dot index={index} />
                          {nameOf(id)}
                        </span>
                      </td>
                      <td className={figure}>{formatUnit(latest, unit)}</td>
                      <td className={`${figure} hidden text-muted-foreground sm:table-cell`}>{formatUnit(values.reduce((a, b) => Math.min(a, b)), unit)}</td>
                      <td className={`${figure} hidden text-muted-foreground sm:table-cell`}>{formatUnit(values.reduce((a, b) => Math.max(a, b)), unit)}</td>
                      <td className={figure}>{change}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div className="rule mt-10" />
      <section className="mt-8" aria-label="Series picker">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 className="text-sm font-semibold tracking-tight">Add or remove series</h2>
          <span className="text-xs tabular-nums text-muted-foreground">
            {ids.length} of {MAX_SERIES} used
          </span>
        </div>
        {listError ? (
          <p className="mt-3 text-sm text-negative">The series list could not be loaded.</p>
        ) : listLoading ? (
          <div className="mt-3 h-40 animate-pulse rounded bg-muted" aria-label="Loading the series list" />
        ) : (
          <>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search, for example Zcash or spread"
              aria-label="Search series"
              className="mt-3 w-full max-w-md rounded-sm border border-border bg-card px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/70 focus:outline-none focus:ring-1 focus:ring-primary"
            />
            {groups.length === 0 && (
              <p className="py-6 font-serif italic text-muted-foreground">Nothing matches “{query}”.</p>
            )}
            <div className="mt-5 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">
              {groups.map(([group, items]) => (
                <div key={group}>
                  <h3 className="text-xs font-medium text-muted-foreground">{group}</h3>
                  <ul className="mt-2">
                    {items.map((item) => {
                      const index = ids.indexOf(item.id);
                      return (
                        <li key={item.id}>
                          <button
                            type="button"
                            onClick={() => toggle(item.id)}
                            disabled={index < 0 && ids.length >= MAX_SERIES}
                            aria-pressed={index >= 0}
                            className="flex w-full items-center gap-2 border-b border-border/60 py-2 text-left text-sm transition-colors hover:bg-muted/40 disabled:cursor-not-allowed disabled:opacity-40"
                          >
                            {index >= 0 ? (
                              <Dot index={index} />
                            ) : (
                              <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full border border-border" />
                            )}
                            <span className={index >= 0 ? "font-medium" : ""}>{item.name}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </div>
          </>
        )}
      </section>
    </div>
  );
}

const subscribe = () => () => {};

/** The view lives in the address bar, which only exists in the browser. */
export default function ExplorerPage() {
  const inBrowser = useSyncExternalStore(subscribe, () => true, () => false);
  return inBrowser ? <Explorer /> : <div className="min-h-screen" />;
}
