/** Sentences for the Fed, crypto and driver sections. Same data in, same words out. */
import type { CoinView, CryptoResponse, DriversResponse, RegimeGap } from "@/lib/api";
import { signed } from "@/lib/brief";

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

/** Name the inputs behind the index's four-week move. */
export function driversSentence(drivers: DriversResponse | undefined, weeks = "4"): string | null {
  const window = drivers?.windows[weeks];
  if (!window) return null;
  const up = window.inputs.filter((item) => item.points >= 0.5).slice(0, 2);
  const down = window.inputs.filter((item) => item.points <= -0.5).slice(0, 2);
  const name = (item: { label: string; points: number }) => `${item.label} (${signed(item.points, 1)})`;
  const move = Math.abs(window.index_change);
  const lead =
    move < 0.5
      ? `The index is little changed over ${weeks} weeks.`
      : `The index ${window.index_change > 0 ? "rose" : "fell"} ${move.toFixed(1)} points over ${weeks} weeks.`;
  const parts = [lead];
  if (up.length) parts.push(`The biggest lift came from ${list(up.map(name))}.`);
  if (down.length) parts.push(`The biggest drag came from ${list(down.map(name))}.`);
  return parts.join(" ");
}

export function evidenceLabel(gap: Pick<RegimeGap, "supported" | "q_value" | "p_value">): string {
  if (gap.p_value == null || gap.q_value == null) return "Too little data";
  if (gap.supported) return "Holds up";
  return gap.q_value <= 0.25 ? "Close, not proven" : "No evidence";
}

export function coinSentences(coin: CoinView): string[] {
  const sentences: string[] = [];
  const quarter = coin.returns["13"];
  if (quarter != null) {
    sentences.push(
      `${coin.name} is ${quarter >= 0 ? "up" : "down"} ${Math.abs(quarter * 100).toFixed(0)}% over 13 weeks and sits ${Math.abs(coin.drawdown * 100).toFixed(0)}% below its peak.`
    );
  }
  const split = coin.bitcoin;
  if (split) {
    const own = split.own_move_13w;
    const implied = split.bitcoin_implied_13w;
    sentences.push(
      `It usually moves ${split.beta.toFixed(1)} times as much as Bitcoin, which explains ${Math.round(split.variance_explained * 100)}% of its weekly swings. Bitcoin alone would have meant ${percent(implied)} over the last 13 full weeks. ${coin.symbol} returned ${percent(split.move_13w)}, so it ${Math.abs(own) < 0.05 ? "did about what Bitcoin implied" : own > 0 ? "held up better than Bitcoin implied" : "did worse than Bitcoin implied"}.`
    );
  }
  if (!coin.enough_history_to_test) {
    sentences.push(
      `With ${coin.weeks} weeks of trading, there is not enough history to test whether liquidity predicts it.`
    );
  }
  return sentences;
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

export function stablecoinSentence(supply: CryptoResponse["stablecoins"]): string {
  const change = supply.change_13w;
  const verb = Math.abs(change) < 0.01 ? "is flat" : change > 0 ? "grew" : "shrank";
  const amount = Math.abs(change) < 0.01 ? "" : ` ${Math.abs(change * 100).toFixed(1)}%`;
  const meaning =
    Math.abs(change) < 0.01
      ? "Little new money is entering or leaving crypto."
      : change > 0
        ? "New dollars are entering crypto."
        : "Dollars are leaving crypto.";
  return `Dollar stablecoin supply ${verb}${amount} over 13 weeks to $${supply.billions.toFixed(0)} billion. ${meaning}`;
}
