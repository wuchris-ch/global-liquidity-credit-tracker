/** Sentences for the Fed, crypto and driver sections. Same data in, same words out. */
import type { CoinView, CryptoResponse, DriversResponse, RegimeGap, TrendRow } from "@/lib/api";
import { signed } from "@/lib/brief";

type DriverInput = DriversResponse["windows"][string]["inputs"][number];

/** "+$42B" from a value in billions. */
export function flowDollars(billions: number): string {
  const size = Math.abs(billions);
  const text = size >= 1000 ? `$${(size / 1000).toFixed(2)}T` : `$${size.toFixed(size < 10 ? 1 : 0)}B`;
  if (size < 0.05) return "$0B";
  return `${billions > 0 ? "+" : "−"}${text}`;
}

export function percent(value: number | null | undefined, decimals = 0): string {
  if (value == null) return "–";
  return `${signed(value * 100, decimals)}%`;
}

function list(items: string[]): string {
  if (items.length < 2) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/** "lower stock volatility (VIX)". Stress inputs lift the index by falling. */
function driverName(item: DriverInput): string {
  const label = item.label.replace(/^(Stock|Bank funding)/, (word) => word.toLowerCase());
  if (item.pillar !== "stress") return label;
  return `${item.points > 0 ? "lower" : "higher"} ${label}`;
}

/** The short answer to "What is driving it?" */
export function driverAnswer(drivers: DriversResponse | undefined): string | null {
  const window = drivers?.windows["4"];
  if (!window) return null;
  if (Math.abs(window.index_change) < 0.5) return "Little has changed in four weeks.";
  const up = window.index_change > 0;
  const lead = [...window.inputs].sort((a, b) => (up ? b.points - a.points : a.points - b.points))[0];
  const share = lead.points / window.index_change;
  return `${share >= 0.5 ? "Mostly" : "Led by"} ${driverName(lead)}.`;
}

/** Name the inputs behind the index's four-week move. */
export function driversSentence(drivers: DriversResponse | undefined): string | null {
  const window = drivers?.windows["4"];
  if (!window) return null;
  const up = window.inputs.filter((item) => item.points >= 0.5).slice(0, 2);
  const down = window.inputs.filter((item) => item.points <= -0.5).slice(0, 2);
  const name = (item: DriverInput) => `${driverName(item)} at ${signed(item.points, 1)}`;
  const move = Math.abs(window.index_change);
  const lead =
    move < 0.5
      ? "The index is little changed over four weeks."
      : `The index ${window.index_change > 0 ? "rose" : "fell"} ${move.toFixed(1)} points over four weeks.`;
  const parts = [lead];
  if (up.length) parts.push(`The biggest lift came from ${list(up.map(name))}.`);
  if (down.length) parts.push(`The biggest drag came from ${list(down.map(name))}.`);
  return parts.join(" ");
}

export function evidenceLabel(gap: Pick<RegimeGap, "supported" | "q_value" | "p_value">): string {
  if (gap.p_value == null || gap.q_value == null) return "Too little data";
  if (gap.supported) return "Holds up";
  return gap.q_value <= 0.25 ? "Just misses" : "No evidence";
}

function move(change: number): string {
  return `${change >= 0 ? "up" : "down"} ${Math.abs(change * 100).toFixed(0)}%`;
}

export function coinSentences(coin: CoinView): string[] {
  const sentences: string[] = [];
  const { "1": week, "13": quarter } = coin.returns;
  if (week != null && quarter != null) {
    sentences.push(
      `${coin.name} is ${move(week)} this week and ${move(quarter)} over 13 weeks. It sits ${Math.abs(coin.drawdown * 100).toFixed(0)}% below its peak.`
    );
  }
  const split = coin.bitcoin;
  if (split) {
    const own = split.own_move_13w;
    const implied = split.bitcoin_implied_13w;
    sentences.push(
      `It usually moves ${split.beta.toFixed(1)} times as much as Bitcoin. Bitcoin alone would have meant ${percent(implied)} over the last 13 full weeks. ${coin.symbol} returned ${percent(split.move_13w)}, so it ${Math.abs(own) < 0.05 ? "did about what Bitcoin implied" : own > 0 ? "held up better than Bitcoin implied" : "did worse than Bitcoin implied"}.`
    );
  }
  if (!coin.enough_history_to_test) {
    sentences.push(
      `With ${coin.weeks} weeks of trading, there is not enough history to test whether liquidity predicts it.`
    );
  }
  return sentences;
}

/** "Ethena is in an uptrend. Bitcoin, Ether and Zcash are not." */
export function trendHeadline(rows: TrendRow[] | undefined): string | null {
  if (!rows?.length) return null;
  const up = rows.filter((row) => row.up).map((row) => row.name);
  const down = rows.filter((row) => !row.up).map((row) => row.name);
  const verb = (names: string[]) => (names.length === 1 ? "is" : "are");
  if (!up.length) return `${list(down)} ${verb(down)} all in downtrends.`;
  const lead = `${list(up)} ${verb(up)} in ${up.length === 1 ? "an uptrend" : "uptrends"}.`;
  return down.length ? `${lead} ${list(down)} ${verb(down)} not.` : lead;
}

/** Whether private use of Zcash is growing, and whether the price agrees. */
export function shieldedSentence(
  shielded: NonNullable<CryptoResponse["zcash"]["shielded"]>,
  priceChange: number | undefined
): string {
  const year = shielded.change_52w;
  const holding = `Private addresses hold ${(shielded.coins / 1e6).toFixed(2)} million ZEC, ${(shielded.share * 100).toFixed(0)}% of all coins.`;
  const trend =
    Math.abs(year) < 0.01
      ? "That is unchanged from a year ago."
      : `That is ${move(year)} from a year ago.`;
  if (priceChange == null || Math.abs(priceChange) < 0.1) return `${holding} ${trend}`;
  const reading =
    priceChange > 0
      ? year > 0.01
        ? "Price and private use have risen together."
        : `The price is ${move(priceChange)} over the same year, so the rally has not come with more private use.`
      : year > 0.01
        ? "Private use has grown while the price fell."
        : "Price and private use have both slipped.";
  return `${holding} ${trend} ${reading}`;
}

export function ethenaRevenueSentence(
  revenue: NonNullable<CryptoResponse["ethena"]["revenue"]>
): string {
  const millions = (value: number) => `$${(value / 1e6).toFixed(1)} million`;
  const change = revenue.kept_previous_30d ? revenue.kept_30d / revenue.kept_previous_30d - 1 : null;
  return `Ethena collected ${millions(revenue.fees_30d)} in fees over 30 days and kept ${millions(revenue.kept_30d)} after paying holders${
    change == null ? "" : `, ${move(change)} from the 30 days before`
  }. What it keeps is the part that can benefit ENA.`;
}

export function ethenaSentence(ethena: CryptoResponse["ethena"]): string {
  const { usde } = ethena;
  const trend =
    Math.abs(usde.change_13w) < 0.03 ? "flat" : usde.change_13w > 0 ? "growing" : "shrinking";
  const premium = ethena.yield_over_bills;
  const reading =
    premium >= 3
      ? "Leverage demand is strong."
      : premium >= 0
        ? "That small premium points to modest demand for leverage."
        : "Holders earn less than Treasury bills, which gives them a reason to leave.";
  return `USDe supply is ${trend} at $${usde.billions.toFixed(1)} billion, ${Math.abs(usde.from_peak * 100).toFixed(0)}% below its peak. Staked USDe yields ${ethena.yield_30d.toFixed(1)}% against ${ethena.bill_rate.toFixed(1)}% on Treasury bills. ${reading}`;
}

export function stablecoinSentence(
  supply: CryptoResponse["stablecoins"],
  withMeaning = true
): string {
  const change = supply.change_13w;
  const verb = Math.abs(change) < 0.01 ? "is flat" : change > 0 ? "grew" : "shrank";
  const amount = Math.abs(change) < 0.01 ? "" : ` ${Math.abs(change * 100).toFixed(1)}%`;
  const meaning =
    Math.abs(change) < 0.01
      ? "Little new money is entering or leaving crypto."
      : change > 0
        ? "New dollars are entering crypto."
        : "Dollars are leaving crypto.";
  return `Dollar stablecoin supply ${verb}${amount} over 13 weeks to $${supply.billions.toFixed(0)} billion.${withMeaning ? ` ${meaning}` : ""}`;
}
