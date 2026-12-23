/**
 * Deterministic prose for the Flows page: same data in, same words out.
 *
 * The leadership score compares an asset's trailing 13-week return with its own
 * three-year history, so the words rank destinations by how unusual the
 * bid is for each asset, not by raw return.
 */
import type { FlowDestination, FlowsPair } from "@/lib/api";

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------

/** "+57.4%" / "−10.4%", with a true minus sign. */
export function signedPct(value: number | null | undefined, decimals = 1): string {
  if (value == null) return "–";
  const fixed = Math.abs(value * 100).toFixed(decimals);
  return value >= 0 ? `+${fixed}%` : `−${fixed}%`;
}

/** "+2.8σ" / "−0.8σ" price-leadership scores. */
export function signedSigma(value: number | null | undefined): string {
  if (value == null) return "–";
  const fixed = Math.abs(value).toFixed(1);
  return value >= 0 ? `+${fixed}σ` : `−${fixed}σ`;
}

/** "−0.51", with a true minus sign. */
export function signedNum(value: number | null | undefined, decimals = 2): string {
  if (value == null) return "–";
  const fixed = Math.abs(value).toFixed(decimals);
  return value < 0 ? `−${fixed}` : fixed;
}

// ---------------------------------------------------------------------------
// Selection helpers
// ---------------------------------------------------------------------------

function byId(destinations: FlowDestination[], id: string): FlowDestination | null {
  return destinations.find((d) => d.id === id) ?? null;
}

/** Mid-sentence names: lowercase common nouns, intact tickers and acronyms. */
const PROSE_NAMES: Record<string, string> = {
  ai_semis: "semiconductors (SMH)",
  megacap_tech: "the Nasdaq 100",
  bitcoin: "bitcoin",
  ethereum: "ether",
  zcash: "Zcash",
  ethena: "Ethena",
  sp500: "the S&P 500",
  small_caps: "small caps (IWM)",
  gold: "gold",
  long_bonds: "long Treasuries (TLT)",
};

export function proseName(dest: FlowDestination): string {
  return PROSE_NAMES[dest.id] ?? dest.name;
}

function returnForWindow(dest: FlowDestination, windowWeeks: number): number | null {
  if (windowWeeks === 4) return dest.ret_4w;
  if (windowWeeks === 26) return dest.ret_26w;
  return dest.ret_13w;
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Destinations with a leadership score, strongest relative bid first. */
export function rankedByFlow(destinations: FlowDestination[]): FlowDestination[] {
  return destinations
    .filter((d) => d.flow_z != null)
    .sort((a, b) => (b.flow_z ?? 0) - (a.flow_z ?? 0));
}

/** The AI-trade and crypto representatives used for the headline contrast. */
function headlinePair(destinations: FlowDestination[]): {
  ai: FlowDestination | null;
  crypto: FlowDestination | null;
} {
  return {
    ai: byId(destinations, "ai_semis") ?? byId(destinations, "megacap_tech"),
    crypto: byId(destinations, "bitcoin") ?? byId(destinations, "ethereum"),
  };
}

// ---------------------------------------------------------------------------
// Headline
// ---------------------------------------------------------------------------

/** Serif headline contrasting the AI trade with crypto. */
export function flowsHeadline(destinations: FlowDestination[]): string {
  const { ai, crypto } = headlinePair(destinations);
  const aiZ = ai?.flow_z ?? null;
  const cryptoZ = crypto?.flow_z ?? null;

  if (aiZ != null && cryptoZ != null) {
    const gap = aiZ - cryptoZ;
    if (gap >= 0.75 && aiZ > 0) return "AI stocks are stronger than crypto.";
    if (gap <= -0.75 && cryptoZ > 0) return "Crypto is stronger than AI stocks.";
    if (aiZ >= 0.75 && cryptoZ >= 0.75) return "AI stocks and crypto are both unusually strong.";
    if (aiZ <= -0.75 && cryptoZ <= -0.75) return "AI stocks and crypto are both unusually weak.";
  }

  const ranked = rankedByFlow(destinations);
  const top = ranked[0];
  const bottom = ranked[ranked.length - 1];
  if (top && bottom && (top.flow_z ?? 0) >= 1 && (bottom.flow_z ?? 0) <= -1) {
    return `${top.name} is unusually strong and ${bottom.name} unusually weak.`;
  }
  if (top && (top.flow_z ?? 0) >= 1) {
    return `${top.name} is unusually strong.`;
  }
  if (bottom && (bottom.flow_z ?? 0) <= -1) {
    return `${bottom.name} is unusually weak.`;
  }
  return "No asset is moving unusually.";
}

// ---------------------------------------------------------------------------
// Lead sentence
// ---------------------------------------------------------------------------

/** Name the strongest and weakest assets against their own histories. */
export function flowsLeadSentence(
  destinations: FlowDestination[],
  windowWeeks: number
): string | null {
  const ranked = rankedByFlow(destinations);
  if (ranked.length < 2) return null;
  const top = ranked[0];
  const bottom = ranked[ranked.length - 1];
  const topReturn = returnForWindow(top, windowWeeks);
  const bottomReturn = returnForWindow(bottom, windowWeeks);

  const standing = (dest: FlowDestination) => {
    const size = Math.abs(dest.flow_z ?? 0);
    const side = (dest.flow_z ?? 0) >= 0 ? "above" : "below";
    return size < 0.5
      ? "close to its own three-year norm"
      : `${size.toFixed(1)} standard deviations ${side} its own three-year norm`;
  };
  return (
    `Over ${windowWeeks} weeks, ${proseName(top)} held up best for its history. It returned ` +
    `${signedPct(topReturn)}, ${standing(top)}. ${capitalize(proseName(bottom))} did worst by that measure, at ` +
    `${signedPct(bottomReturn)}, ${standing(bottom)}.`
  );
}

/** A conditional, forward-looking watch line without treating momentum as a forecast. */
export function flowsWatchSentence(destinations: FlowDestination[]): string | null {
  const ranked = rankedByFlow(destinations);
  if (ranked.length === 0) return null;
  const leaders = ranked.filter((d) => (d.flow_z ?? 0) >= 1).slice(0, 2);
  const weak = [...ranked].reverse().filter((d) => (d.flow_z ?? 0) <= -1).slice(0, 2);
  if (!leaders.length && !weak.length) {
    return "No asset is beyond ±1σ of its own history. Watch for the first to break out.";
  }

  const clauses: string[] = [];
  if (leaders.length) {
    clauses.push(
      `watch whether ${leaders.map(proseName).join(" and ")} ${leaders.length === 1 ? "stays" : "stay"} above +1σ`
    );
  }
  if (weak.length) {
    clauses.push(
      `watch whether ${weak.map(proseName).join(" and ")} ${weak.length === 1 ? "recovers" : "recover"} above −1σ`
    );
  }
  return clauses.map((clause) => `${capitalize(clause)}.`).join(" ");
}

// ---------------------------------------------------------------------------
// Ratio chart reading
// ---------------------------------------------------------------------------

/** Say how the bitcoin and semiconductor ratio has moved over its history. */
export function ratioReading(pair: FlowsPair): string | null {
  if (!pair.ratio.length) return null;
  const first = pair.ratio[0].value;
  const last = pair.ratio[pair.ratio.length - 1].value;
  if (!first) return null;
  const change = last / first - 1;
  const pct = Math.abs(Math.round(change * 100));

  const years = Math.max(1, Math.round(pair.ratio.length / 52));
  const spelled = ["a", "two", "three", "four", "five"][years - 1] ?? String(years);
  const span = years === 1 ? "a year" : `${spelled} years`;

  if (pct < 3) {
    return `The ratio is roughly where it was ${span} ago.`;
  }
  return change < 0
    ? `One bitcoin buys ${pct}% less of the semiconductor ETF than ${span} ago. A falling line means semiconductors are winning.`
    : `One bitcoin buys ${pct}% more of the semiconductor ETF than ${span} ago. A rising line means bitcoin is winning.`;
}
