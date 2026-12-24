import { ChartSection } from "@/components/chart-section";
import { Disclosure } from "@/components/disclosure";
import { PaperLineChart } from "@/components/paper-line-chart";
import type { LiquidityPath, RateOutlook } from "@/lib/api";
import { formatScheduledDate, formatShortDate } from "@/lib/data-status";
import { flowDollars } from "@/lib/insights";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-3 text-right font-mono tabular-nums whitespace-nowrap sm:pl-5";

function Reading({ title, headline, sentences }: { title: string; headline: string; sentences: string[] }) {
  return (
    <div>
      <h2 className="text-sm font-semibold tracking-tight">{title}</h2>
      <p className="mt-3 font-serif text-2xl font-medium leading-snug tracking-tight">{headline}</p>
      <div className="mt-4 max-w-[60ch] space-y-3 font-serif text-[1.0625rem] leading-relaxed">
        {sentences.map((sentence) => (
          <p key={sentence}>{sentence}</p>
        ))}
      </div>
    </div>
  );
}

function monthName(date: string): string {
  return new Date(`${date.slice(0, 7)}-15`).toLocaleDateString("en-US", { month: "short", year: "numeric" });
}

/** The path of the Fed's rate that futures prices imply, meeting by meeting. */
export function RateExpectations({ rates }: { rates: RateOutlook }) {
  const lines = [
    { key: "now", name: "Expected now", color: "var(--primary)" },
    ...(rates.comparison_weeks
      ? [
          {
            key: "before",
            name: rates.comparison_weeks === 13 ? "Expected 3 months ago" : "Expected 4 weeks ago",
            color: "var(--chart-3)",
            dashed: true,
          },
        ]
      : []),
    { key: "fed", name: "Fed officials, year end", color: "var(--foreground)", points: true },
  ];
  return (
    <section id="expected" className="mt-8 scroll-mt-6">
      <div className="grid gap-8 lg:grid-cols-12 lg:gap-10">
        <div className="lg:col-span-5">
          <Reading title="What markets expect from the Fed" headline={rates.headline} sentences={rates.sentences} />
        </div>
        <ChartSection
          className="lg:col-span-7"
          title="Expected Fed rate by month"
          source={`Fed funds futures, closing prices to ${formatShortDate(rates.as_of)}. Since 2000, markets have missed the average rate over the next year by about ${rates.typical_miss} points.`}
        >
          <PaperLineChart data={rates.chart} lines={lines} format={(value) => `${value.toFixed(2)}%`} height={280} />
        </ChartSection>
      </div>
      <div className="mt-8">
        <Disclosure title="Meeting by meeting" summary="The rate expected after each Fed decision.">
          <table className="w-full max-w-xl border-collapse text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className={`${HEAD} text-left`}>Decision</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Rate after</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Change from today</th>
              </tr>
            </thead>
            <tbody>
              {rates.meetings.map((meeting) => {
                const change = meeting.rate - rates.current;
                return (
                  <tr key={meeting.date} className="border-b border-border/60">
                    <td className="py-2.5">{formatScheduledDate(meeting.date)}, {meeting.date.slice(0, 4)}</td>
                    <td className={FIGURE}>{meeting.rate.toFixed(2)}%</td>
                    <td className={FIGURE}>
                      {change >= 0 ? "+" : "−"}
                      {Math.abs(change).toFixed(2)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Disclosure>
      </div>
    </section>
  );
}

/** Net liquidity if the Treasury reaches the cash balances it has announced. */
export function LiquidityAhead({ path, tested }: { path: LiquidityPath; tested?: { supported: number } }) {
  const record = [...path.record].reverse();
  return (
    <section id="ahead" className="mt-8 scroll-mt-6">
      <div className="grid gap-8 lg:grid-cols-12 lg:gap-10">
        <div className="lg:col-span-5">
          <Reading title="Where liquidity is heading" headline={path.headline} sentences={path.sentences} />
        </div>
        <div className="lg:col-span-7">
          <ChartSection
            title="Net liquidity, past year and planned path"
            source={`Treasury borrowing plan of ${formatShortDate(path.plan.announced)}, with the Fed still buying ${flowDollars(path.monthly_buying).replace("+", "")} of bills a month.`}
          >
            <PaperLineChart
              data={path.chart}
              lines={[
                { key: "actual", name: "Actual", color: "var(--primary)" },
                { key: "path", name: "Planned path", color: "var(--primary)", dashed: true, points: true },
              ]}
              format={(value) => `$${(value / 1000).toFixed(2)}T`}
              height={260}
            />
          </ChartSection>
          <table className="mt-5 w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className={`${HEAD} text-left`}>By</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Treasury cash</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Net liquidity</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Change</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-border/60 text-muted-foreground">
                <td className="py-2.5">{formatShortDate(path.as_of)}, now</td>
                <td className={FIGURE}>{`$${path.treasury_cash.toLocaleString("en-US")}B`}</td>
                <td className={FIGURE}>{`$${(path.net_liquidity / 1000).toFixed(2)}T`}</td>
                <td className={FIGURE} />
              </tr>
              {path.steps.map((step) => (
                <tr key={step.date} className="border-b border-border/60">
                  <td className="py-2.5">
                    {formatScheduledDate(step.date)}
                    {step.kind === "peak" && <span className="text-muted-foreground">, expected peak</span>}
                  </td>
                  <td className={FIGURE}>{`$${step.treasury_cash.toLocaleString("en-US")}B`}</td>
                  <td className={FIGURE}>{`$${(step.net_liquidity / 1000).toFixed(2)}T`}</td>
                  <td className={`${FIGURE} ${step.change >= 0 ? "text-positive" : "text-negative"}`}>
                    {flowDollars(step.change)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {tested?.supported === 0 && (
        <p className="mt-6 max-w-[70ch] font-serif text-[1.0625rem] leading-relaxed text-muted-foreground">
          This shows where cash is likely to go. Changes in net liquidity have not reliably predicted returns, as the{" "}
          <a href="#printing" className="underline underline-offset-4">
            tests below
          </a>{" "}
          show.
        </p>
      )}
      <div className="mt-8">
        <Disclosure
          title="How often the Treasury hits its target"
          summary="Every quarter since 2022, with debt limit standoffs marked."
        >
          <table className="w-full max-w-2xl border-collapse text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className={`${HEAD} text-left`}>Quarter end</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Target</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Actual</th>
                <th className={`${HEAD} pl-3 text-right sm:pl-5`}>Miss</th>
              </tr>
            </thead>
            <tbody>
              {record.map((row) => (
                <tr key={row.quarter} className="border-b border-border/60">
                  <td className="py-2">
                    {monthName(row.quarter)}
                    {row.standoff && <span className="text-muted-foreground">, standoff</span>}
                  </td>
                  <td className={`${FIGURE} py-2`}>{`$${row.target}B`}</td>
                  <td className={`${FIGURE} py-2`}>{`$${row.actual}B`}</td>
                  <td className={`${FIGURE} py-2`}>{flowDollars(row.miss)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 max-w-[80ch] font-mono text-[0.6875rem] text-muted-foreground/80">
            Targets are the ones announced about a month into each quarter.{" "}
            <a href={path.plan.url} className="underline underline-offset-4">
              Latest announcement
            </a>
            . Net liquidity is Fed assets minus Treasury cash and reverse repo.
          </p>
        </Disclosure>
      </div>
    </section>
  );
}
