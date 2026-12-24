import { Disclosure } from "@/components/disclosure";
import type { BuybackPath, CoinView, TrendRow } from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import study from "@/lib/driver-study.json";
import { percent } from "@/lib/insights";
import { cn } from "@/lib/utils";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-2 text-right font-mono tabular-nums whitespace-nowrap sm:pl-5";
/** Shared moves in greys, so the coin's own share stands out. */
const LAYER_COLORS = [70, 50, 32, 18].map(
  (strength) => `color-mix(in oklch, var(--foreground) ${strength}%, var(--background))`
);

function price(value: number): string {
  return `$${value.toLocaleString("en-US", {
    minimumFractionDigits: value < 1 ? 4 : value < 1000 ? 2 : 0,
    maximumFractionDigits: value < 1 ? 4 : value < 1000 ? 2 : 0,
  })}`;
}

function monthYear(date: string): string {
  return new Date(date).toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
}

/** Each coin against its own price 28 days ago, and what following that has done. */
export function TrendCheck({ rows }: { rows: TrendRow[] }) {
  const live = rows.some((row) => row.live);
  return (
    <section className="mt-8">
      <h2 className="font-serif text-2xl font-medium tracking-tight">Trend check</h2>
      <p className="mt-3 max-w-[70ch] font-serif text-[1.0625rem] leading-relaxed">
        Hold a coin while it closes above its price 28 days ago, otherwise hold cash. Of more than {study.ideas}{" "}
        crypto ideas tested for this site, it is the only one that kept helping across hundreds of coins, and it
        helps by limiting losses.
      </p>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border align-bottom">
              <th className={`${HEAD} pr-2 text-left`}>Coin</th>
              <th className={`${HEAD} hidden pl-5 text-right sm:table-cell`}>Last close</th>
              <th className={`${HEAD} hidden pl-5 text-right sm:table-cell`}>28 days ago</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-5`}>Trend</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-5`}>$1 became</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-5`}>Worst fall</th>
              {live && <th className={`${HEAD} pl-2 text-right sm:pl-5`}>Since Dec 24</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b border-border/60 align-baseline">
                <td className="py-2.5 pr-2">
                  {row.name}
                  <span className="block text-[0.6875rem] text-muted-foreground">from {monthYear(row.start)}</span>
                </td>
                <td className={`${FIGURE} hidden sm:table-cell`}>{price(row.price)}</td>
                <td className={`${FIGURE} hidden sm:table-cell`}>{price(row.earlier_price)}</td>
                <td className="whitespace-nowrap py-2.5 pl-2 text-right sm:pl-5">
                  <span className={cn("font-medium", row.up ? "text-positive" : "text-negative")}>
                    {row.up ? "Up" : "Down"}
                  </span>
                  <span className="block text-[0.6875rem] text-muted-foreground">
                    since {formatShortDate(row.since)}
                  </span>
                </td>
                <td className={FIGURE}>
                  {`$${row.rule.multiple.toFixed(row.rule.multiple < 10 ? 2 : 0)}`}
                  <span className="block text-[0.6875rem] text-muted-foreground">
                    holding {`$${row.hold.multiple.toFixed(row.hold.multiple < 10 ? 2 : 0)}`}
                  </span>
                </td>
                <td className={FIGURE}>
                  {percent(row.rule.worst_fall)}
                  <span className="block text-[0.6875rem] text-muted-foreground">
                    holding {percent(row.hold.worst_fall)}
                  </span>
                </td>
                {live && (
                  <td className={FIGURE}>
                    {percent(row.live?.rule)}
                    <span className="block text-[0.6875rem] text-muted-foreground">
                      holding {percent(row.live?.hold)}
                    </span>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Trades at the next day&apos;s close and pays 0.13% each time. Across coins with a Binance spot market, the
        worst fall was smaller for {study.trend.before.smaller_fall}% of {study.trend.before.coins} coins in 2020
        to 2024 and {study.trend.after.smaller_fall}% of {study.trend.after.coins} since. The typical coin turned
        $1 into {study.trend.after.rule} since 2025, against {study.trend.after.hold} for holding.
      </p>
    </section>
  );
}

/** Whose moves a coin shares, as one bar. */
export function MoveShares({ coin }: { coin: CoinView }) {
  if (!coin.moves) return null;
  const { layers, own } = coin.moves;
  const parts = [
    ...layers.map((layer, index) => ({ ...layer, color: LAYER_COLORS[index % LAYER_COLORS.length] })),
    { label: `${coin.name} on its own`, share: own, color: "var(--primary)" },
  ];
  return (
    <div>
      <h3 className="text-sm font-semibold tracking-tight">What moves {coin.name}</h3>
      <div aria-hidden="true" className="mt-4 flex h-3 w-full gap-px overflow-hidden rounded-sm">
        {parts.map((part) => (
          <span key={part.label} style={{ width: `${part.share * 100}%`, backgroundColor: part.color }} />
        ))}
      </div>
      <table className="mt-3 w-full border-collapse text-sm">
        <tbody>
          {parts.map((part) => (
            <tr key={part.label} className="border-b border-border/60">
              <td className="py-2 pr-4">
                <span
                  aria-hidden="true"
                  className="mr-2 inline-block h-2 w-2 rounded-full"
                  style={{ backgroundColor: part.color }}
                />
                {part.label}
              </td>
              <td className="py-2 text-right font-mono tabular-nums">{Math.round(part.share * 100)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
        Share of weekly price swings over {coin.moves.weeks} weeks. Each row counts only what the rows above miss.
      </p>
    </div>
  );
}

function band({ low, high }: BuybackPath["bands"][number]): string {
  if (low == null) return "Less than bills";
  if (high == null) return `More than ${low} points above`;
  return `${low} to ${high} points above`;
}

/** Distance to the USDe supply that starts ENA buybacks, and what has made USDe grow. */
export function Buybacks({ path }: { path: BuybackPath }) {
  const now = path.bands.find((item) => item.now);
  return (
    <div className="mt-10 grid gap-10 lg:grid-cols-2">
      <div>
        <h3 className="text-sm font-semibold tracking-tight">
          {path.share_now ? "ENA buybacks are on" : "When do ENA buybacks start?"}
        </h3>
        <div className="mt-3 space-y-3 font-serif text-[1.0625rem] leading-relaxed">
          <p>
            {path.share_now
              ? `Ethena now spends ${path.share_now}% of protocol revenue on buying ENA. `
              : `Ethena will spend ${path.next_share}% of protocol revenue on buying ENA once USDe supply averages $${path.next_billions} billion over 14 days. `}
            The average is ${path.average_billions.toFixed(1)} billion
            {path.growth_needed != null &&
              (path.share_now
                ? `, and the share rises to ${path.next_share}% at $${path.next_billions} billion`
                : `, so supply has to grow ${Math.round(path.growth_needed * 100)}%`)}
            .
          </p>
          <p>
            Staked USDe pays {Math.abs(path.gap).toFixed(1)} points {path.gap >= 0 ? "more" : "less"} than Treasury
            bills.
            {now &&
              ` At gaps like this, supply has typically ${now.median >= 0 ? "grown" : "shrunk"} ${Math.abs(now.median * 100).toFixed(0)}% over the next four weeks.`}
          </p>
        </div>
        <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
          <a
            href="https://gov.ethenafoundation.com/t/ethena-s-july-september-2026-governance-update/857"
            className="underline underline-offset-4"
          >
            Ethena governance
          </a>
          . The share rises to 20% at $20 billion.
        </p>
      </div>
      <div>
        <h3 className="text-sm font-semibold tracking-tight">What makes USDe grow</h3>
        <table className="mt-3 w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className={`${HEAD} pr-3 text-left`}>Staked USDe yield against bills</th>
              <th className={`${HEAD} pl-3 text-right`}>Supply, next 4 weeks</th>
              <th className={`${HEAD} pl-3 text-right`}>Grew</th>
            </tr>
          </thead>
          <tbody>
            {path.bands.map((item) => (
              <tr
                key={String(item.low)}
                className={cn("border-b border-border/60", item.now && "bg-muted/40 font-medium")}
              >
                <td className="py-2.5 pr-3">
                  {band(item)}
                  {item.now && <span className="text-muted-foreground"> (now)</span>}
                </td>
                <td className={cn(FIGURE, item.median >= 0 ? "text-positive" : "text-negative")}>
                  {percent(item.median)}
                </td>
                <td className={FIGURE}>{Math.round(item.grew * 100)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
          Middle result and share of days, since {monthYear(path.since)}. DefiLlama and Federal Reserve.
        </p>
      </div>
    </div>
  );
}

/** Ideas that were tested and left off the page. */
export function DroppedIdeas() {
  return (
    <Disclosure
      title="What was tested and dropped"
      summary="Flows, funding, unlocks, on-chain value and more, with the scores."
    >
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border align-bottom">
              <th className={`${HEAD} pr-3 text-left`}>Idea</th>
              <th className={`${HEAD} pl-3 text-right`}>2020 to 2024</th>
              <th className={`${HEAD} pl-3 text-right`}>Since 2025</th>
              <th className={`${HEAD} pl-4 text-left sm:pl-8`}>Result</th>
            </tr>
          </thead>
          <tbody>
            {study.dropped.map((row) => (
              <tr key={row.idea} className="border-b border-border/60 align-baseline">
                <td className="py-2.5 pr-3">{row.idea}</td>
                <td className={FIGURE}>{row.before ?? "–"}</td>
                <td className={FIGURE}>{row.after ?? "–"}</td>
                <td className="min-w-[10rem] py-2.5 pl-4 text-muted-foreground sm:pl-8">{row.result}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Scores are Sharpe ratios after costs, where 1 is good and 0 is nothing. Each idea was picked on 2020 to 2024
        and only the best were run on later data. Tested {formatShortDate(study.tested)}, 2026.
      </p>
    </Disclosure>
  );
}
