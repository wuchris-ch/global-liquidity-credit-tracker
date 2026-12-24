"use client";

import { useEffect, useRef } from "react";
import { ChartSection } from "@/components/chart-section";
import { PaperLineChart } from "@/components/paper-line-chart";
import type { PrintingView } from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import { signed } from "@/lib/brief";
import { percent } from "@/lib/insights";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-2 sm:pl-4 text-right font-mono tabular-nums whitespace-nowrap";
const KIND = { large: "Large program", small: "Small purchases", shrink: "Holdings shrinking" } as const;

function tone(value: number | null): string {
  if (value == null) return "text-muted-foreground";
  return value > 0 ? "text-positive" : "text-negative";
}

function years({ start, end }: { start: string; end: string | null }): string {
  const from = start.slice(0, 4);
  if (!end) return `${from} to now`;
  const to = end.slice(0, 4);
  return from === to ? from : `${from} to ${to}`;
}

function Check({ check }: { check: PrintingView["check"] }) {
  const total = check.items.length;
  return (
    <div>
      <h3 className="text-sm font-semibold tracking-tight">Is today&apos;s buying a large program?</h3>
      <p className="mt-0.5 font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
        It matches {check.matches} of {total}. All four large programs matched all {total}.
      </p>
      <table className="mt-3 w-full border-collapse text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-border">
            <th className={`${HEAD} pr-3 text-left`}>Mark</th>
            <th className={`${HEAD} pl-2 text-right`}>Large programs</th>
            <th className={`${HEAD} pl-2 text-right`}>Now</th>
            <th className={`${HEAD} pl-2 text-right`}>Match</th>
          </tr>
        </thead>
        <tbody>
          {check.items.map((item) => (
            <tr key={item.id} className="border-b border-border/60 align-baseline">
              <td className="py-2.5 pr-3">{item.label}</td>
              <td className="py-2.5 pl-2 text-right text-muted-foreground">{item.large}</td>
              <td className="py-2.5 pl-2 text-right">{item.now}</td>
              <td className={`py-2.5 pl-2 text-right font-medium ${item.match ? "text-positive" : "text-muted-foreground"}`}>
                {item.match ? "Yes" : "No"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
        Last 13 weeks of Fed holdings, through {formatShortDate(check.as_of)}.
      </p>
    </div>
  );
}

function Programs({ programs }: { programs: PrintingView["programs"] }) {
  return (
    <div>
      <h3 className="text-sm font-semibold tracking-tight">What markets did in each phase</h3>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border align-bottom">
              <th className={`${HEAD} pr-2 text-left`}>Phase</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>Fed holdings, share of GDP</th>
              <th className={`${HEAD} hidden pl-4 text-left md:table-cell`}>Bought</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>S&amp;P 500</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>Per year</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-4`}>Bitcoin</th>
              <th className={`${HEAD} hidden pl-4 text-right sm:table-cell`}>10-year yield</th>
            </tr>
          </thead>
          <tbody>
            {programs.map((row) => (
              <tr
                key={row.id}
                className={`border-b border-border/60 align-baseline ${row.end ? "" : "bg-muted/40 font-medium"}`}
              >
                <td className="py-2.5 pr-2">
                  {row.name} <span className="whitespace-nowrap text-muted-foreground">{years(row)}</span>
                  <span className="block text-[0.6875rem] font-normal text-muted-foreground">{KIND[row.kind]}</span>
                </td>
                <td className={FIGURE}>{percent(row.gdp_pct / 100, 1)}</td>
                <td className="hidden py-2.5 pl-4 text-muted-foreground md:table-cell">{row.bought ?? "–"}</td>
                <td className={`${FIGURE} ${tone(row.sp500)}`}>{percent(row.sp500)}</td>
                <td className={`${FIGURE} ${tone(row.sp500_year)}`}>{percent(row.sp500_year)}</td>
                <td className={`${FIGURE} ${tone(row.bitcoin)}`}>{percent(row.bitcoin)}</td>
                <td className={`${FIGURE} hidden text-muted-foreground sm:table-cell`}>
                  {row.ten_year_start.toFixed(1)}% to {row.ten_year_end.toFixed(1)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Prices run from the first close after each announcement, without dividends. Fed holdings
        are the change in Treasuries and mortgage securities over the phase.
      </p>
    </div>
  );
}

/** Past Fed programs, what markets did, and whether today's buying is that kind. */
export function PrintingSection({ view, children }: { view: PrintingView; children: React.ReactNode }) {
  const { large, link } = view;
  const section = useRef<HTMLElement>(null);
  // The section arrives with the data, after the browser has looked for the link target.
  useEffect(() => {
    if (window.location.hash === "#printing") section.current?.scrollIntoView();
  }, []);
  const split = link.levels_before > 0.5 && link.levels_after < 0;
  return (
    <section ref={section} id="printing" className="mt-8 scroll-mt-24">
      <h2 className="text-sm font-semibold tracking-tight">Does money printing lift markets?</h2>
      <p className="mt-3 max-w-[34ch] font-serif text-2xl leading-snug tracking-tight sm:max-w-[44ch]">
        {view.brief.headline}
      </p>
      <div className="mt-3 max-w-[70ch] space-y-3 font-serif text-[1.0625rem] leading-relaxed text-muted-foreground">
        {view.brief.sentences.map((sentence) => (
          <p key={sentence}>{sentence}</p>
        ))}
      </div>

      <div className="mt-8 grid gap-10 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <Check check={view.check} />
        </div>
        <ChartSection
          className="lg:col-span-7"
          title="Fed assets and the S&P 500"
          reading={
            split
              ? "They rose together until 2022. Since then Fed assets have shrunk and stocks have kept rising."
              : "Both start at 1 in November 2008."
          }
          source="Times their November 2008 level. Shaded periods are the large programs. Federal Reserve and Yahoo Finance."
        >
          <PaperLineChart
            data={view.history}
            lines={[
              { key: "sp500", name: "S&P 500", color: "var(--primary)" },
              { key: "fed", name: "Fed assets", color: "var(--chart-1)" },
            ]}
            bands={view.programs.flatMap((row) =>
              row.kind === "large" && row.end ? [{ start: row.start, end: row.end }] : []
            )}
            format={(value) => `${value.toFixed(1)}x`}
          />
        </ChartSection>
      </div>

      <div className="mt-10">
        <Programs programs={view.programs} />
      </div>

      <div className="mt-10 grid gap-10 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <h3 className="text-sm font-semibold tracking-tight">Can you trade it?</h3>
          <div className="mt-3 space-y-3 font-serif text-[1.0625rem] leading-relaxed">
            <p>
              The announcement of a large program is the usable signal. There have been{" "}
              {large.programs} since 2008, and the gains above start at the first close after each one.
              The checklist turns to Yes once new buying shows up in Fed data.
            </p>
            <p>
              Smaller changes say little. Over 13 weeks, moves in Fed assets and the S&amp;P 500 have a
              correlation of {signed(link.same_quarter, 2)}, and {signed(link.next_quarter, 2)} with
              the 13 weeks that follow. Monthly purchase amounts are published ahead, so prices
              already reflect them.
            </p>
          </div>
        </div>
        <div className="lg:col-span-7">
          <h3 className="text-sm font-semibold tracking-tight">Have smaller changes predicted returns?</h3>
          {children}
        </div>
      </div>
    </section>
  );
}
