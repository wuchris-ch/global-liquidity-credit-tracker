import type { DataPoint } from "@/lib/api";

export type SeriesView = "indexed" | "actual" | "yearly" | "history";

const DAY = 86_400_000;
const YEAR = 365 * DAY;
/** Years of extra data each view needs before the first point it can draw. */
export const VIEW_LEAD_YEARS: Record<SeriesView, number> = {
  indexed: 0,
  actual: 0,
  yearly: 1.3,
  history: 2,
};
/** Quarterly data has eight readings in two years, so ask for most of them. */
const MIN_HISTORY = 7;

const UNITS: Record<string, { scale: number; prefix?: string; suffix?: string }> = {
  usd: { scale: 1, prefix: "$" },
  millions_usd: { scale: 1e6, prefix: "$" },
  billions_usd: { scale: 1e9, prefix: "$" },
  millions_eur: { scale: 1e6, prefix: "€" },
  hundred_millions_jpy: { scale: 1e8, prefix: "¥" },
  hundred_millions_cny: { scale: 1e8, prefix: "CN¥" },
  billions_cny: { scale: 1e9, prefix: "CN¥" },
  jpy_per_usd: { scale: 1, prefix: "¥" },
  percent: { scale: 1, suffix: "%" },
  zec: { scale: 1, suffix: " ZEC" },
};

export function formatUnit(value: number, unit: string | undefined): string {
  const { scale, prefix = "", suffix = "" } = UNITS[unit ?? ""] ?? { scale: 1 };
  const size = Math.abs(value * scale);
  const text = new Intl.NumberFormat("en-US", {
    notation: size >= 10_000 ? "compact" : "standard",
    maximumFractionDigits: size >= 10_000 ? 2 : size >= 100 ? 0 : size >= 1 ? 2 : 4,
  }).format(size);
  return `${value < 0 && Number(text) !== 0 ? "−" : ""}${prefix}${text}${suffix}`;
}

/** Turn raw readings into the chosen view, keeping only dates from `start`. */
export function viewSeries(
  points: DataPoint[],
  view: SeriesView,
  start: string,
  unit?: string
): DataPoint[] {
  const shown = points.filter((point) => point.date >= start);
  if (view === "actual") return shown;
  if (view === "indexed") {
    const base = shown.find((point) => point.value !== 0)?.value;
    return base ? shown.map(({ date, value }) => ({ date, value: (value / base) * 100 })) : [];
  }

  const times = points.map((point) => Date.parse(point.date));
  const result: DataPoint[] = [];
  let from = 0;
  let sum = 0;
  let squares = 0;
  for (let i = 0; i < points.length; i++) {
    const { date, value } = points[i];
    if (view === "yearly") {
      while (from + 1 < i && times[from + 1] <= times[i] - YEAR) from++;
      const age = times[i] - times[from];
      if (date < start || age < YEAR || age > YEAR + 100 * DAY) continue;
      const before = points[from].value;
      // A rate changes by points. Everything else changes by percent.
      if (unit === "percent") result.push({ date, value: value - before });
      else if (before !== 0) result.push({ date, value: (value / before - 1) * 100 });
      continue;
    }
    sum += value;
    squares += value * value;
    while (times[from] < times[i] - 2 * YEAR) {
      sum -= points[from].value;
      squares -= points[from].value ** 2;
      from++;
    }
    const count = i - from + 1;
    if (date < start || count < MIN_HISTORY) continue;
    const mean = sum / count;
    const spread = Math.sqrt(Math.max(0, squares / count - mean * mean));
    if (spread > Math.abs(mean) * 1e-9) result.push({ date, value: (value - mean) / spread });
  }
  return result;
}
