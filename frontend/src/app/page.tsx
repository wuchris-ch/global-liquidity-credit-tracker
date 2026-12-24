"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useGLCIData, useIndexData, useSeriesData } from "@/hooks/use-series-data";
import { useRegimeHistory } from "@/hooks/use-regime-history";
import { useBacktestData } from "@/hooks/use-backtest-data";
import { useFlowsData } from "@/hooks/use-flows-data";
import { useGLCITrust } from "@/hooks/use-glci-trust";
import { useAhead, useCrypto, useDrivers, useFedWatch, useMacro } from "@/hooks/use-documents";
import { AtAGlance } from "@/components/at-a-glance";
import { ComingUp } from "@/components/coming-up";
import { Disclosure } from "@/components/disclosure";
import { GlciChart } from "@/components/glci-chart";
import { ChartSection } from "@/components/chart-section";
import { RangeTabs } from "@/components/range-tabs";
import { RegimeStamp, regimeLabel } from "@/components/regime-stamp";
import { Sparkline } from "@/components/sparkline";
import { DataLoadError } from "@/components/data-load-error";
import { getDateRange, type TimeRange } from "@/lib/utils";
import { formatShortDate, getFreshnessStatus } from "@/lib/data-status";
import {
  buildChangeItems,
  compactDollars,
  currentRegimeStanding,
  invalidationSentence,
  ordinal,
  standingSentence,
  verdictHeadline,
  type ChangeItem,
  type ChangeSpec,
} from "@/lib/brief";
import type { DataPoint, GLCITrustResponse } from "@/lib/api";

const VITALS_RANGE = getDateRange("6m");

function latestOf(data: DataPoint[]): number | null {
  return data.length ? data[data.length - 1].value : null;
}

function deltaOverDays(data: DataPoint[], days: number): number | null {
  if (data.length < 2) return null;
  const latest = data[data.length - 1];
  const cutoff = new Date(latest.date);
  cutoff.setDate(cutoff.getDate() - days);
  const target = cutoff.toISOString().slice(0, 10);
  for (let i = data.length - 1; i >= 0; i--) {
    if (data[i].date <= target) return latest.value - data[i].value;
  }
  return null;
}

const DIRECTION_GLYPH: Record<ChangeItem["direction"], { glyph: string; className: string }> = {
  supportive: { glyph: "▲", className: "text-positive" },
  restrictive: { glyph: "▼", className: "text-negative" },
  flat: { glyph: "•", className: "text-muted-foreground" },
};

function componentList(items: string[]): string {
  const shown = items.slice(0, 3).map((item) => item.replaceAll("_", " "));
  const remainder = items.length - shown.length;
  return remainder > 0 ? `${shown.join(", ")} and ${remainder} more` : shown.join(", ");
}

type SignalRevision = NonNullable<
  GLCITrustResponse["snapshots"]["latest_signal_revision"]
>;

function revisionSummary(signalDate: string | null | undefined, revision: SignalRevision): string {
  const { first_glci: first, latest_glci: latest } = revision;
  const parts = [
    `The ${formatShortDate(signalDate)} reading has been recalculated ${revision.vintage_count - 1} times${
      first != null && latest != null ? `, moving from ${first.toFixed(1)} to ${latest.toFixed(1)}` : ""
    }.`,
  ];
  if (revision.regime_changed && revision.latest_regime) {
    parts.push(`Its label changed along the way and now reads ${regimeLabel(revision.latest_regime)}.`);
  } else if (revision.regime_changed === false && revision.latest_regime) {
    parts.push(`Its label has stayed ${regimeLabel(revision.latest_regime)}.`);
  }
  return parts.join(" ");
}

interface VitalProps {
  label: string;
  value: string | null;
  delta: string | null;
  deltaGood: boolean | null;
  spark: number[];
}

function Vital({ label, value, delta, deltaGood, spark }: VitalProps) {
  return (
    <div className="flex flex-col gap-1.5 border-t border-border pt-3">
      <span className="text-xs font-medium tracking-wide text-muted-foreground">{label}</span>
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-mono text-lg tabular-nums">{value ?? "–"}</span>
        {delta && (
          <span
            className={`font-mono text-xs tabular-nums ${
              deltaGood == null ? "text-muted-foreground" : deltaGood ? "text-positive" : "text-negative"
            }`}
          >
            {delta}
          </span>
        )}
      </div>
      {spark.length > 1 && <Sparkline values={spark} width={120} height={22} stroke="var(--chart-3)" />}
    </div>
  );
}

function BriefSkeleton() {
  return (
    <div className="animate-pulse space-y-6" aria-label="Loading the brief">
      <div className="h-4 w-48 rounded bg-muted" />
      <div className="h-12 w-3/4 rounded bg-muted" />
      <div className="space-y-2">
        <div className="h-5 w-full max-w-2xl rounded bg-muted" />
        <div className="h-5 w-2/3 max-w-xl rounded bg-muted" />
      </div>
      <div className="h-72 w-full rounded bg-muted" />
    </div>
  );
}

export default function TodayPage() {
  const [chartRange, setChartRange] = useState<TimeRange>("2y");
  const chartDates = useMemo(() => getDateRange(chartRange), [chartRange]);

  const glci = useGLCIData({ start: chartDates.start, end: chartDates.end });
  const history = useRegimeHistory();
  const backtest = useBacktestData();
  const flows = useFlowsData();
  const trust = useGLCITrust();
  const fed = useFedWatch();
  const drivers = useDrivers();
  const crypto = useCrypto();
  const macro = useMacro();
  const ahead = useAhead();

  const netLiquidity = useSeriesData("fed_net_liquidity_level", VITALS_RANGE);
  const rrp = useSeriesData("fed_reverse_repo", VITALS_RANGE);
  const tga = useSeriesData("fed_treasury_general_account", VITALS_RANGE);
  const hySpread = useSeriesData("ice_bofa_us_high_yield_spread", VITALS_RANGE);
  const repoSpread = useSeriesData("sofr_iorb_spread", VITALS_RANGE);
  const stress = useIndexData("usd_funding_stress", VITALS_RANGE);

  const standing = useMemo(
    () =>
      glci.data
        ? currentRegimeStanding(history.data, glci.data.regime, glci.data.date)
        : null,
    [history.data, glci.data]
  );

  const changes = useMemo(() => {
    const specs: ChangeSpec[] = [
      { label: "Net liquidity", data: netLiquidity.data, scale: 1e6, unit: "usd", goodWhen: "up", flatBelow: 2e9 },
      { label: "Reverse repo balances", data: rrp.data, scale: 1e9, unit: "usd", goodWhen: "down", flatBelow: 1e10 },
      { label: "The Treasury cash account", data: tga.data, scale: 1e6, unit: "usd", goodWhen: "down", flatBelow: 2e9 },
      { label: "High-yield bond spreads", data: hySpread.data, scale: 100, unit: "bps", goodWhen: "down", flatBelow: 4 },
      { label: "The gap between repo rates and the Fed's reserve rate", data: repoSpread.data, scale: 100, unit: "bps", goodWhen: "down", flatBelow: 2 },
      { label: "Credit stress", data: stress.data, unit: "index", goodWhen: "down", flatBelow: 0.15 },
    ];
    return buildChangeItems(specs);
  }, [netLiquidity.data, rrp.data, tga.data, hySpread.data, repoSpread.data, stress.data]);

  const freshness = glci.data ? getFreshnessStatus(glci.data.date) : null;
  const isStale = freshness?.tone === "stale" || freshness?.tone === "old";

  if (glci.error) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8">
        <DataLoadError title="The brief could not be loaded" onRetry={glci.refetch} />
      </div>
    );
  }

  if (glci.isLoading || !glci.data || !standing) {
    return (
      <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-8">
        <BriefSkeleton />
      </div>
    );
  }

  const g = glci.data;
  const topChanges = changes.slice(0, 4);
  const dataQuality = trust.data?.data_quality;
  const missingComponents = dataQuality?.missing_components ?? [];
  const staleComponents = dataQuality?.stale_components ?? [];
  const excludedComponents = dataQuality?.excluded_components ?? [];
  const failedPillars = dataQuality?.failed_pillars ?? [];
  const integrityIssues = [
    failedPillars.length > 0 ? `Not computed: ${componentList(failedPillars)}.` : null,
    staleComponents.length > 0 ? `Late: ${componentList(staleComponents)}.` : null,
    missingComponents.length > 0 ? `Missing: ${componentList(missingComponents)}.` : null,
    excludedComponents.length > 0 ? `Given no weight: ${componentList(excludedComponents)}.` : null,
  ].filter((issue): issue is string => issue !== null);
  const snapshotSummary = trust.data?.snapshots;
  const uniqueSignalDates = snapshotSummary?.unique_signal_dates;
  const latestSignalRevision = snapshotSummary?.latest_signal_revision;
  const reconstructedHistory = trust.data?.point_in_time !== true;

  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-16 sm:px-8">
      {/* The verdict */}
      <section className="pt-10 sm:pt-14">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted-foreground">
            Data through {formatShortDate(g.date)}
          </span>
          <RegimeStamp regime={g.regime} detail={`${ordinal(standing.weeks)} week`} />
        </div>
        <h1 className="mt-4 max-w-4xl font-serif text-4xl font-medium leading-[1.08] tracking-tight sm:text-5xl">
          {verdictHeadline(g.regime, g.momentum, g.value)}
        </h1>
        <p className="mt-5 max-w-[70ch] font-serif text-lg leading-relaxed text-muted-foreground sm:text-xl">
          {standingSentence(g, standing)}
        </p>
        {isStale && (
          <p role="alert" className="mt-4 max-w-[70ch] border-y border-negative py-3 font-serif text-negative">
            This page is out of date. The latest reading is from {formatShortDate(g.date)}, so treat
            everything here as history until the data updates.
          </p>
        )}
      </section>

      <section className="mt-10" aria-label="At a glance">
        <AtAGlance
          drivers={drivers.data}
          fed={fed.data}
          flows={flows.data}
          crypto={crypto.data}
          macro={macro.data}
          ahead={ahead.data}
          backtest={backtest.data}
        />
      </section>

      {ahead.data?.calendar && (
        <ComingUp calendar={ahead.data.calendar} liquidity={ahead.data.liquidity} />
      )}

      {/* The index */}
      <ChartSection
        className="mt-10"
        title="Global Liquidity & Credit Index"
        reading="Higher is easier. Green bands were called loose at the time and red bands tight. 100 is the long-run average."
        source="Weekly. Central bank money 40%, private credit 35%, calm funding markets 25%."
        control={<RangeTabs value={chartRange} onChange={setChartRange} ranges={["1y", "2y", "5y", "10y", "all"]} />}
      >
        <GlciChart data={g.data} periods={history.data?.periods} height={320} />
      </ChartSection>

      {/* This week */}
      <div className="rule mt-10" />
      <section className="mt-8 grid gap-10 lg:grid-cols-12" aria-label="This week">
        <div className="lg:col-span-7">
          <h2 className="text-sm font-semibold tracking-tight">What changed this week</h2>
          {topChanges.length === 0 ? (
            <p className="mt-3 font-serif text-[0.9375rem] italic text-muted-foreground">
              Not enough recent data to summarize the week.
            </p>
          ) : (
            <ul className="mt-4 space-y-3">
              {topChanges.map((item) => {
                const mark = DIRECTION_GLYPH[item.direction];
                return (
                  <li key={item.label} className="flex items-baseline gap-3">
                    <span aria-hidden="true" className={`font-mono text-[0.625rem] ${mark.className}`}>
                      {mark.glyph}
                    </span>
                    <span className="font-serif text-[1.0625rem] leading-snug">{item.text}</span>
                  </li>
                );
              })}
            </ul>
          )}
          <p className="mt-4 font-mono text-[0.6875rem] text-muted-foreground/80">
            ▲ makes money easier · ▼ makes it tighter
          </p>
          <h2 className="mt-8 text-sm font-semibold tracking-tight">What would change the label</h2>
          <p className="mt-3 max-w-[60ch] font-serif text-[1.0625rem] leading-relaxed">
            {invalidationSentence(g)}
          </p>
        </div>
        {fed.data && (
          <aside className="border-t border-border pt-7 lg:col-span-5 lg:border-l lg:border-t-0 lg:pl-8 lg:pt-0">
            <div className="flex items-baseline justify-between gap-4">
              <h2 className="text-sm font-semibold tracking-tight">Latest from the Fed</h2>
              <Link href="/fed" className="shrink-0 text-sm text-primary underline-offset-4 hover:underline">
                All news →
              </Link>
            </div>
            <ul className="mt-4 space-y-3">
              {fed.data.news.slice(0, 5).map((item) => (
                <li key={`${item.url}-${item.title}`}>
                  <span className="font-mono text-[0.6875rem] text-muted-foreground">
                    {formatShortDate(item.date)}
                  </span>
                  <a href={item.url} className="block font-serif leading-snug underline-offset-4 hover:underline">
                    {item.title}
                  </a>
                </li>
              ))}
            </ul>
          </aside>
        )}
      </section>

      {/* Vitals */}
      <div className="rule mt-10" />
      <section className="mt-8" aria-label="Key numbers">
        <div className="flex items-baseline justify-between">
          <h2 className="text-sm font-semibold tracking-tight">Key numbers, with the change this week</h2>
          <Link
            href="/plumbing"
            className="shrink-0 text-sm text-primary underline-offset-4 hover:underline"
          >
            See the charts →
          </Link>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-x-8 gap-y-5 sm:grid-cols-3 lg:grid-cols-6">
          <Vital
            label="Net liquidity"
            value={latestOf(netLiquidity.data) != null ? compactDollars(latestOf(netLiquidity.data)! * 1e6) : null}
            delta={(() => { const d = deltaOverDays(netLiquidity.data, 7); return d != null ? `${d >= 0 ? "+" : "−"}${compactDollars(Math.abs(d) * 1e6)}` : null; })()}
            deltaGood={(() => { const d = deltaOverDays(netLiquidity.data, 7); return d != null ? d >= 0 : null; })()}
            spark={netLiquidity.data.map((d) => d.value)}
          />
          <Vital
            label="Reverse repo"
            value={latestOf(rrp.data) != null ? compactDollars(latestOf(rrp.data)! * 1e9) : null}
            delta={(() => { const d = deltaOverDays(rrp.data, 7); return d != null ? `${d >= 0 ? "+" : "−"}${compactDollars(Math.abs(d) * 1e9)}` : null; })()}
            deltaGood={(() => { const d = deltaOverDays(rrp.data, 7); return d != null ? d <= 0 : null; })()}
            spark={rrp.data.map((d) => d.value)}
          />
          <Vital
            label="Treasury account"
            value={latestOf(tga.data) != null ? compactDollars(latestOf(tga.data)! * 1e6) : null}
            delta={(() => { const d = deltaOverDays(tga.data, 7); return d != null ? `${d >= 0 ? "+" : "−"}${compactDollars(Math.abs(d) * 1e6)}` : null; })()}
            deltaGood={(() => { const d = deltaOverDays(tga.data, 7); return d != null ? d <= 0 : null; })()}
            spark={tga.data.map((d) => d.value)}
          />
          <Vital
            label="High-yield spread"
            value={latestOf(hySpread.data) != null ? `${Math.round(latestOf(hySpread.data)! * 100)}bp` : null}
            delta={(() => { const d = deltaOverDays(hySpread.data, 7); return d != null ? `${d >= 0 ? "+" : "−"}${Math.abs(Math.round(d * 100))}bp` : null; })()}
            deltaGood={(() => { const d = deltaOverDays(hySpread.data, 7); return d != null ? d <= 0 : null; })()}
            spark={hySpread.data.map((d) => d.value)}
          />
          <Vital
            label="Repo above Fed rate"
            value={latestOf(repoSpread.data) != null ? `${Math.round(latestOf(repoSpread.data)! * 100)}bp` : null}
            delta={(() => { const d = deltaOverDays(repoSpread.data, 7); return d != null ? `${d >= 0 ? "+" : "−"}${Math.abs(Math.round(d * 100))}bp` : null; })()}
            deltaGood={(() => { const d = deltaOverDays(repoSpread.data, 7); return d != null ? d <= 0 : null; })()}
            spark={repoSpread.data.map((d) => d.value)}
          />
          <Vital
            label="Credit stress"
            value={(() => { const v = latestOf(stress.data); return v != null ? `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}σ` : null; })()}
            delta={(() => { const d = deltaOverDays(stress.data, 7); return d != null ? `${d >= 0 ? "+" : "−"}${Math.abs(d).toFixed(2)}` : null; })()}
            deltaGood={(() => { const d = deltaOverDays(stress.data, 7); return d != null ? d <= 0 : null; })()}
            spark={stress.data.map((d) => d.value)}
          />
        </div>
      </section>

      <div className="mt-12">
        <Disclosure
          title="How reliable is this?"
          summary={
            integrityIssues.length > 0 && (staleComponents.length > 0 || missingComponents.length > 0)
              ? "Some inputs are late or missing."
              : "Every input is current. Past readings use only what was known at the time."
          }
        >
        <div className="max-w-[80ch] space-y-3 font-serif text-[1.0625rem] leading-relaxed">
          {dataQuality && dataQuality.total_components > 0 && (
            <p>
              {dataQuality.loaded_components} of {dataQuality.total_components} inputs loaded on the last
              update.
              {uniqueSignalDates ? ` The site has saved what it said for ${uniqueSignalDates} separate weeks, so later revisions can be checked.` : ""}
            </p>
          )}
          {integrityIssues.length > 0 && <p className="text-negative">{integrityIssues.join(" ")}</p>}
          <p>
            {reconstructedHistory
              ? "Past readings use today's data, so later revisions can change old values and labels."
              : "Each past reading uses only data published by that week and a model fitted on earlier weeks, so later revisions do not rewrite it."}
          </p>
          {latestSignalRevision && latestSignalRevision.vintage_count > 1 && (
            <p>{revisionSummary(snapshotSummary?.latest_signal_date, latestSignalRevision)}</p>
          )}
        </div>
        </Disclosure>
      </div>
    </div>
  );
}
