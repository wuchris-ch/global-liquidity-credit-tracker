import type { AheadCalendar, LiquidityPath } from "@/lib/api";
import { formatScheduledDate } from "@/lib/data-status";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-3 pl-3 text-right align-baseline font-mono text-sm tabular-nums whitespace-nowrap sm:pl-6";
const SHOWN = 9;

interface Row {
  date: string;
  name: string;
  note: string | null;
  url: string | null;
  sp500?: number;
  bitcoin?: number;
}

function rowsOf(calendar: AheadCalendar, liquidity?: LiquidityPath | null): Row[] {
  const rows: Row[] = calendar.events.map((event) => ({
    date: event.date,
    name: event.name,
    note: event.note,
    url: event.url,
    sp500: event.typical?.sp500?.ratio,
    bitcoin: event.typical?.bitcoin?.ratio,
  }));
  const last = rows.at(-1)?.date ?? "";
  for (const step of liquidity?.steps ?? []) {
    if (step.date > last) continue;
    rows.push({
      date: step.date,
      name:
        step.kind === "peak"
          ? `Treasury cash expected to peak near $${step.treasury_cash.toLocaleString("en-US")} billion`
          : `Treasury aims to hold $${step.treasury_cash.toLocaleString("en-US")} billion in cash`,
      note: `${step.change >= 0 ? "Adds" : "Takes out"} about $${Math.abs(step.change)} billion of liquidity.`,
      url: liquidity?.plan.url ?? null,
    });
  }
  return rows.sort((a, b) => a.date.localeCompare(b.date)).slice(0, SHOWN);
}

function times(ratio: number | undefined): string {
  return ratio == null ? "" : `${ratio.toFixed(1)}×`;
}

/** Dates that can move markets, and how much they usually do. */
export function ComingUp({ calendar, liquidity }: { calendar: AheadCalendar; liquidity?: LiquidityPath | null }) {
  const rows = rowsOf(calendar, liquidity);
  if (!rows.length) return null;
  const strong = (ratio: number | undefined) => (ratio != null && ratio >= 1.2 ? "font-semibold" : "text-muted-foreground");
  return (
    <section className="mt-8" aria-label="Coming up">
      <h2 className="text-sm font-semibold tracking-tight">Coming up</h2>
      <table className="mt-3 w-full border-collapse">
        <thead>
          <tr className="border-b border-border">
            <th className={`${HEAD} w-14 text-left sm:w-20`}>Date</th>
            <th className={`${HEAD} text-left`}>What</th>
            <th className={`${HEAD} pl-3 text-right sm:pl-6`}>S&amp;P 500</th>
            <th className={`${HEAD} pl-3 text-right sm:pl-6`}>Bitcoin</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.date}-${row.name}`} className="border-b border-border/60">
              <td className="whitespace-nowrap py-3 pr-2 align-baseline font-mono text-xs text-muted-foreground">
                {formatScheduledDate(row.date)}
              </td>
              <td className="py-3 align-baseline font-serif text-[1.0625rem] leading-snug">
                {row.url ? (
                  <a href={row.url} className="underline-offset-4 hover:underline">
                    {row.name}
                  </a>
                ) : (
                  row.name
                )}
                {row.note && <span className="mt-0.5 block text-[0.9375rem] text-muted-foreground">{row.note}</span>}
              </td>
              <td className={`${FIGURE} ${strong(row.sp500)}`}>{times(row.sp500)}</td>
              <td className={`${FIGURE} ${strong(row.bitcoin)}`}>{times(row.bitcoin)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Size of the usual move that day against an ordinary weekday, up or down, since 2021. An ordinary day moves the
        S&amp;P 500 by {(calendar.quiet.sp500 * 100).toFixed(1)}% and Bitcoin by {(calendar.quiet.bitcoin * 100).toFixed(1)}%.
      </p>
    </section>
  );
}
