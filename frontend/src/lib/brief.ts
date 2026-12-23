/**
 * Deterministic prose generation for the morning brief.
 *
 * Every sentence on the Today page is a pure function of the published JSON:
 * same data in, same words out. No model, no randomness.
 */
import type {
  DataPoint,
  GLCIPillar,
  GLCIResponse,
  Regime,
  RegimeHistory,
} from "@/lib/api";

// ---------------------------------------------------------------------------
// Formatting helpers
// ---------------------------------------------------------------------------

export function ordinal(n: number): string {
  const rem10 = n % 10;
  const rem100 = n % 100;
  if (rem10 === 1 && rem100 !== 11) return `${n}st`;
  if (rem10 === 2 && rem100 !== 12) return `${n}nd`;
  if (rem10 === 3 && rem100 !== 13) return `${n}rd`;
  return `${n}th`;
}

export function signed(value: number, decimals = 2): string {
  const fixed = Math.abs(value).toFixed(decimals);
  if (Number(fixed) === 0) return fixed;
  return value >= 0 ? `+${fixed}` : `−${fixed}`;
}

/** "$5.92T", "−$48B" from a base-currency value. */
export function compactDollars(value: number, decimals = 2): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "−" : "";
  if (abs >= 1e12) return `${sign}$${(abs / 1e12).toFixed(decimals)}T`;
  if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(0)}B`;
  if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(0)}M`;
  return `${sign}$${abs.toFixed(0)}`;
}

// ---------------------------------------------------------------------------
// Regime standing
// ---------------------------------------------------------------------------

export interface RegimeStanding {
  regime: Regime;
  /** ISO date the current regime began. */
  since: string | null;
  /** Whole weeks the regime has been in place (>= 1). */
  weeks: number;
}

export function currentRegimeStanding(
  history: RegimeHistory | null,
  fallbackRegime: Regime,
  asOf: string
): RegimeStanding {
  const periods = history?.periods ?? [];
  const last = periods[periods.length - 1];
  if (!last) return { regime: fallbackRegime, since: null, weeks: 1 };

  const regime = (last.regime as Regime) ?? fallbackRegime;
  const start = new Date(last.start).getTime();
  const end = new Date(asOf).getTime();
  const weeks = Math.max(1, Math.round((end - start) / (7 * 24 * 3600 * 1000)) + 1);
  return { regime, since: last.start, weeks };
}

// ---------------------------------------------------------------------------
// Verdict headline
// ---------------------------------------------------------------------------

export type Momentum = "building" | "fading" | "steady";

/** Momentum is the 4-week change in the index (mean 100, sd 10). */
export function momentumDirection(momentum: number): Momentum {
  if (momentum > 0.5) return "building";
  if (momentum < -0.5) return "fading";
  return "steady";
}

const HEADLINES: Record<Regime, Record<Momentum, string>> = {
  loose: {
    building: "Liquidity is loose and getting easier.",
    steady: "Liquidity is loose and stable.",
    fading: "Liquidity is loose, but weakening.",
  },
  neutral: {
    building: "Conditions are neutral and improving.",
    steady: "Conditions are neutral and stable.",
    fading: "Conditions are neutral and softening.",
  },
  tight: {
    building: "Conditions are tight, but easing at the margin.",
    steady: "Liquidity is tight and stable.",
    fading: "Liquidity is tight and getting tighter.",
  },
};

export function verdictHeadline(regime: Regime, momentum: number, value?: number): string {
  // The regime compares with two years and 100 marks the full-history average.
  // When they disagree, say both.
  if (value != null && regime === "loose" && value < 97.5) {
    return "Money is easier than it has been, but not yet easy.";
  }
  if (value != null && regime === "tight" && value > 102.5) {
    return "Money is tighter than it has been, but not yet tight.";
  }
  return HEADLINES[regime][momentumDirection(momentum)];
}

/**
 * State the observable condition that would invalidate the current regime read.
 * A regime starts beyond a weekly z-score of 1 and ends once it falls back to 0.5.
 */
export function invalidationSentence(
  glci: Pick<GLCIResponse, "regime" | "zscore">
): string {
  const size = Math.abs(glci.zscore).toFixed(1);
  const side = glci.zscore >= 0 ? "above" : "below";
  const now = `The index is ${size} standard deviations ${side} its two-year average.`;

  if (glci.regime === "loose") {
    return `${now} It goes back to neutral once that falls to 0.5.`;
  }
  if (glci.regime === "tight") {
    return `${now} It goes back to neutral once that shrinks to 0.5.`;
  }
  return `${now} It turns loose above +1 and tight below −1.`;
}

/** Place the index against its whole history, where 100 is the average. */
export function longRunSentence(value: number): string {
  const gap = value - 100;
  const reading = value.toFixed(1);
  if (Math.abs(gap) < 2.5) return `Against its full history it is close to average at ${reading}.`;
  const size = Math.abs(gap) >= 10 ? "well" : "somewhat";
  return `Against its full history it is ${size} ${gap > 0 ? "above" : "below"} average at ${reading}, where 100 is normal.`;
}

/**
 * "The index is 0.2 standard deviations above its two-year average, in the
 * neutral band for a 7th week."
 */
export function standingSentence(
  glci: Pick<GLCIResponse, "value" | "zscore" | "regime">,
  standing: RegimeStanding
): string {
  const sigma = Math.abs(glci.zscore).toFixed(1);
  const side = glci.zscore >= 0 ? "above" : "below";
  const band =
    glci.regime === "neutral" ? "the neutral band" : `${glci.regime} territory`;
  const tenure =
    standing.weeks === 1 ? "its first week" : `a ${ordinal(standing.weeks)} week`;
  return `The index is ${sigma} standard deviations ${side} its two-year average, in ${band} for ${tenure}. ${longRunSentence(glci.value)}`;
}

// ---------------------------------------------------------------------------
// Pillar attribution
// ---------------------------------------------------------------------------

interface PillarPhrases {
  positive: string;
  negative: string;
}

/** Plain-language phrasing per pillar. Values are post-sign: stress is already inverted. */
const PILLAR_PHRASES: Record<string, PillarPhrases> = {
  liquidity: {
    positive: "central-bank liquidity supports the index",
    negative: "central-bank liquidity drags on the index",
  },
  credit: {
    positive: "credit growth supports the index",
    negative: "credit growth drags on the index",
  },
  stress: {
    positive: "calm funding markets support the index",
    negative: "funding stress drags on the index",
  },
};

/**
 * One sentence ranking pillar contributions, largest absolute first:
 * "Central-bank liquidity is the main drag (−1.34); credit growth is adding
 * +0.18 and funding stress is subtracting 0.70."
 */
export function attributionSentence(pillars: GLCIPillar[]): string {
  if (!pillars.length) return "";
  const ranked = [...pillars].sort(
    (a, b) => Math.abs(b.contribution) - Math.abs(a.contribution)
  );

  const phrase = (p: GLCIPillar, lead: boolean): string => {
    const phrases = PILLAR_PHRASES[p.name] ?? {
      positive: `${p.name} supports the index`,
      negative: `${p.name} drags on the index`,
    };
    const base = p.contribution >= 0 ? phrases.positive : phrases.negative;
    const amount =
      p.contribution >= 0
        ? `(${signed(p.contribution)})`
        : `(${signed(p.contribution)})`;
    const text = `${base} ${amount}`;
    return lead ? text.charAt(0).toUpperCase() + text.slice(1) : text;
  };

  const [first, ...rest] = ranked;
  if (!rest.length) return `${phrase(first, true)}.`;
  const tail = rest.map((p) => phrase(p, false)).join(" and ");
  return `${phrase(first, true)}, while ${tail}.`;
}

// ---------------------------------------------------------------------------
// What changed
// ---------------------------------------------------------------------------

export type ChangeDirection = "supportive" | "restrictive" | "flat";

export interface ChangeItem {
  label: string;
  text: string;
  direction: ChangeDirection;
  /** Absolute salience used for ordering. */
  salience: number;
}

export interface ChangeSpec {
  label: string;
  data: DataPoint[];
  /** Multiply raw values by this to get base units (e.g. 1e6 for millions). */
  scale?: number;
  unit: "usd" | "pct" | "bps" | "index";
  /** Whether an increase is supportive of liquidity ("up") or restrictive ("down"). */
  goodWhen: "up" | "down";
  /** Calendar days to look back for the comparison point. */
  lookbackDays?: number;
  /** Moves smaller than this (in display units) read as "little changed". */
  flatBelow?: number;
}

function valueAt(data: DataPoint[], beforeOrOn: string): DataPoint | null {
  for (let i = data.length - 1; i >= 0; i--) {
    if (data[i].date <= beforeOrOn) return data[i];
  }
  return null;
}

function shiftDays(iso: string, days: number): string {
  const d = new Date(iso);
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

function formatLevel(value: number, unit: ChangeSpec["unit"]): string {
  switch (unit) {
    case "usd":
      return compactDollars(value);
    case "pct":
      return `${value.toFixed(2)}%`;
    case "bps":
      return `${Math.round(value)}bp`;
    case "index": {
      const fixed = Math.abs(value).toFixed(1);
      return value < 0 ? `−${fixed}` : fixed;
    }
  }
}

function formatDelta(delta: number, unit: ChangeSpec["unit"]): string {
  switch (unit) {
    case "usd":
      return compactDollars(Math.abs(delta));
    case "pct":
      return `${Math.abs(delta).toFixed(2)}pp`;
    case "bps":
      return `${Math.abs(Math.round(delta))}bp`;
    case "index":
      return Math.abs(delta).toFixed(1);
  }
}

const VERBS: Record<ChangeSpec["unit"], { up: string; down: string }> = {
  usd: { up: "rose", down: "fell" },
  pct: { up: "rose", down: "eased" },
  bps: { up: "widened", down: "narrowed" },
  index: { up: "rose", down: "fell" },
};

/** The median size of a move over the same window, so series rank fairly. */
function typicalMove(data: DataPoint[], lookback: number): number {
  const moves = data
    .map((point) => {
      const prior = valueAt(data, shiftDays(point.date, lookback));
      return prior ? Math.abs(point.value - prior.value) : null;
    })
    .filter((move): move is number => move !== null)
    .sort((a, b) => a - b);
  return moves[Math.floor(moves.length / 2)] ?? 0;
}

/** "Net liquidity rose $48B over the week to $5.92T." */
export function buildChangeItem(spec: ChangeSpec): ChangeItem | null {
  const scale = spec.scale ?? 1;
  const lookback = spec.lookbackDays ?? 7;
  const data = spec.data;
  if (data.length < 2) return null;

  const latest = data[data.length - 1];
  const prior = valueAt(data, shiftDays(latest.date, lookback));
  if (!prior || prior.date === latest.date) return null;

  const now = latest.value * scale;
  const then = prior.value * scale;
  const delta = now - then;
  const salience = Math.abs(delta) / (typicalMove(data, lookback) * scale || 1);

  const flatBelow = spec.flatBelow ?? 0;
  if (Math.abs(delta) < flatBelow) {
    return {
      label: spec.label,
      text: `${spec.label} little changed at ${formatLevel(now, spec.unit)}.`,
      direction: "flat",
      salience,
    };
  }

  const verb = delta >= 0 ? VERBS[spec.unit].up : VERBS[spec.unit].down;
  const supportive = (delta >= 0) === (spec.goodWhen === "up");
  const window = lookback <= 9 ? "over the week" : `over ${Math.round(lookback / 7)} weeks`;

  return {
    label: spec.label,
    text: `${spec.label} ${verb} ${formatDelta(delta, spec.unit)} ${window} to ${formatLevel(now, spec.unit)}.`,
    direction: supportive ? "supportive" : "restrictive",
    salience,
  };
}

export function buildChangeItems(specs: ChangeSpec[]): ChangeItem[] {
  return specs
    .map(buildChangeItem)
    .filter((item): item is ChangeItem => item !== null)
    .sort((a, b) => {
      // Real moves first (by salience), "little changed" entries last.
      if ((a.direction === "flat") !== (b.direction === "flat")) {
        return a.direction === "flat" ? 1 : -1;
      }
      return b.salience - a.salience;
    });
}
