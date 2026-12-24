import type { CrowdingView } from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import { cn } from "@/lib/utils";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";

function label(rank: number): string {
  if (rank >= 90) return "Very heavy";
  if (rank >= 75) return "Heavy";
  if (rank <= 10) return "Very light";
  if (rank <= 25) return "Light";
  return "Normal";
}

function Track({ rank, before }: { rank: number; before?: number | null }) {
  const extreme = rank >= 90 || rank <= 10;
  return (
    <span aria-hidden="true" className="relative block h-4 w-full">
      <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
      <span className="absolute left-1/2 top-1/2 h-2 w-px -translate-y-1/2 bg-border" />
      {before != null && (
        <span
          className="absolute top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full border border-muted-foreground/50 bg-background"
          style={{ left: `${before}%` }}
        />
      )}
      <span
        className={cn(
          "absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full",
          extreme ? "bg-primary" : "bg-muted-foreground"
        )}
        style={{ left: `${rank}%` }}
      />
    </span>
  );
}

/** How big funds are positioned, each market against its own past three years. */
export function Crowding({ view }: { view: CrowdingView }) {
  return (
    <section id="crowded" className="mt-8 scroll-mt-6">
      <h2 className="text-sm font-semibold tracking-tight">Who is crowded?</h2>
      <p className="mt-3 max-w-3xl font-serif text-2xl font-medium leading-snug tracking-tight">{view.headline}</p>
      <p className="mt-3 max-w-[70ch] font-serif text-[1.0625rem] leading-relaxed text-muted-foreground">
        A crowded trade can fall fast when everyone leaves at once. It is a warning about risk. Betting against the
        crowd was tested on 14 markets since 2006 and has not been reliable.
      </p>
      <table className="mt-5 w-full table-fixed border-collapse text-sm">
        <thead>
          <tr className="border-b border-border">
            <th className={`${HEAD} w-[38%] text-left sm:w-[28%]`}>Market</th>
            <th className={HEAD}>
              <span className="flex justify-between">
                <span>Light</span>
                <span>Heavy</span>
              </span>
            </th>
            <th className={`${HEAD} w-24 pl-4 text-right sm:w-36`}>Against 3 years</th>
          </tr>
        </thead>
        <tbody>
          {view.markets.map((row) => (
            <tr key={row.name} className="border-b border-border/60">
              <td className="py-2.5 pr-3">
                {row.name}
                <span className="block text-[0.6875rem] leading-4 text-muted-foreground">{row.holder}</span>
              </td>
              <td className="px-1.5 py-2.5 align-middle">
                <Track rank={row.rank} before={row.rank_4w_ago} />
              </td>
              <td className="py-2.5 pl-4 text-right align-middle">
                <span className={row.rank >= 90 || row.rank <= 10 ? "font-medium" : "text-muted-foreground"}>
                  {label(row.rank)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Futures bets on a rise minus bets on a fall, as a share of all contracts. The hollow dot is four weeks ago. CFTC,
        positions on {formatShortDate(view.as_of)}.
      </p>
      {view.funding.length > 0 && (
        <div className="mt-8">
          <h3 className="text-sm font-semibold tracking-tight">What crypto traders pay to borrow</h3>
          <p className="mt-0.5 max-w-[70ch] font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
            Yearly cost of a borrowed bet on a rise, averaged over 7 days. A high cost means buyers are stretched.
          </p>
          <table className="mt-3 w-full table-fixed border-collapse text-sm">
            <tbody>
              {view.funding.map((row) => (
                <tr key={row.name} className="border-b border-border/60 first:border-t first:border-t-border">
                  <td className="w-[38%] py-2.5 pr-3 sm:w-[28%]">{row.name}</td>
                  <td className="px-1.5 py-2.5 align-middle">
                    <Track rank={row.rank} />
                  </td>
                  <td className="w-24 py-2.5 pl-4 text-right font-mono tabular-nums sm:w-36">
                    {row.rate < 0 ? "−" : ""}
                    {Math.abs(row.rate * 100).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
            Funding on Hyperliquid against the past {view.funding[0].days} days.
          </p>
        </div>
      )}
    </section>
  );
}
