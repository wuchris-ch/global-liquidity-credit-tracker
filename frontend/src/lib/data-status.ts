import { DataPoint } from "@/lib/api";

export type FreshnessTone = "current" | "recent" | "stale" | "old" | "missing";

export interface FreshnessStatus {
  label: string;
  tone: FreshnessTone;
  latestDate: string | null;
}

type LatestDateInput = DataPoint[] | string | null | undefined;

function localDateISO(date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function parseLocalDate(date: string): Date {
  const [year, month, day] = date.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function normalizeDate(value: string | null | undefined): string | null {
  if (!value) return null;
  const [datePart] = value.split("T");
  if (!datePart) return null;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(datePart)) return null;
  const todayISO = localDateISO();
  return datePart > todayISO ? todayISO : datePart;
}

/** A scheduled date, which may lie in the future. */
export function formatScheduledDate(date: string | null | undefined): string {
  if (!date) return "–";
  return parseLocalDate(date.slice(0, 10)).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

function dayDiff(latestDate: string): number {
  const latest = parseLocalDate(latestDate);
  const today = parseLocalDate(localDateISO());
  return Math.max(
    0,
    Math.floor((today.getTime() - latest.getTime()) / (1000 * 60 * 60 * 24))
  );
}

export function formatShortDate(date: string | null | undefined): string {
  const normalized = normalizeDate(date);
  if (!normalized) return "unknown";

  const parsed = parseLocalDate(normalized);
  const now = new Date();
  const sameYear = parsed.getFullYear() === now.getFullYear();

  return parsed.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    ...(sameYear ? {} : { year: "numeric" }),
  });
}

export function getLatestDate(...inputs: LatestDateInput[]): string | null {
  let latest: string | null = null;

  for (const input of inputs) {
    let candidate: string | null = null;

    if (typeof input === "string" || input == null) {
      candidate = normalizeDate(input);
    } else if (Array.isArray(input) && input.length > 0) {
      candidate = normalizeDate(input[input.length - 1]?.date);
    }

    if (candidate && (!latest || candidate > latest)) {
      latest = candidate;
    }
  }

  return latest;
}

export function getFreshnessStatus(latestDate: string | null): FreshnessStatus {
  if (!latestDate) {
    return {
      label: "No data",
      tone: "missing",
      latestDate: null,
    };
  }

  const ageDays = dayDiff(latestDate);
  const tone: FreshnessTone =
    ageDays <= 1
      ? "current"
      : ageDays <= 7
        ? "recent"
        : ageDays <= 30
          ? "stale"
          : "old";

  return {
    label: `${tone === "old" ? "Last data" : "Updated"} ${formatShortDate(latestDate)}`,
    tone,
    latestDate,
  };
}
