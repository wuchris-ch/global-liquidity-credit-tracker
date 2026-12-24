import type { StressView } from "@/lib/api";

export type Amounts = Record<string, number>;

export const CASH = "cash";
export const EXAMPLE: Amounts = {
  sp500_price: 5000,
  gold_price: 1000,
  bitcoin_price: 2000,
  zcash_price: 1000,
  ena_price: 1000,
};

export interface PortfolioRisk {
  total: number;
  /** Loss in a month that only one in twenty is worse than, as a positive number. */
  badMonth: number;
  /** How many unrelated bets of equal size would carry the same risk. */
  bets: number;
  largest: { name: string; risk: number; money: number } | null;
  shocks: { name: string; why: string; start: string; change: number; estimated: boolean }[];
}

/**
 * Combine holdings using each asset's own bad month and the correlations between them.
 * Holdings that move together add up. Holdings that do not partly cancel.
 */
export function portfolioRisk(view: StressView, amounts: Amounts): PortfolioRisk | null {
  const held = view.assets.map((asset) => Math.max(0, amounts[asset.id] ?? 0));
  const total = held.reduce((sum, amount) => sum + amount, 0) + Math.max(0, amounts[CASH] ?? 0);
  if (total <= 0) return null;
  const risk = view.assets.map((asset, index) => held[index] * Math.abs(asset.bad));
  const joint = risk.map((own, row) => own * risk.reduce((sum, other, col) => sum + other * view.correlation[row][col], 0));
  const variance = Math.max(0, joint.reduce((sum, value) => sum + value, 0));
  const alone = risk.reduce((sum, value) => sum + value, 0);
  const top = joint.indexOf(Math.max(...joint));
  return {
    total,
    badMonth: Math.sqrt(variance),
    bets: variance > 0 ? alone ** 2 / variance : 0,
    largest:
      variance > 0
        ? { name: view.assets[top].name, risk: joint[top] / variance, money: held[top] / total }
        : null,
    shocks: view.shocks.map((shock) => {
      let change = 0;
      let estimated = false;
      view.assets.forEach((asset, index) => {
        const move = shock.moves[asset.id];
        if (!move || held[index] === 0) return;
        change += held[index] * move.move;
        estimated = estimated || move.estimated;
      });
      return { name: shock.name, why: shock.why, start: shock.start, change, estimated };
    }),
  };
}

const KEY = "stress-portfolio";
const listeners = new Set<() => void>();
let memory: string | null = null;

/** The reader's amounts, kept in this browser only. */
export const portfolioStore = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  read(): string | null {
    try {
      return window.localStorage.getItem(KEY) ?? memory;
    } catch {
      return memory;
    }
  },
  write(amounts: Amounts | null) {
    memory = amounts ? JSON.stringify(amounts) : null;
    try {
      if (memory) window.localStorage.setItem(KEY, memory);
      else window.localStorage.removeItem(KEY);
    } catch {
      // Private browsing can block storage. The amounts still work until the page closes.
    }
    listeners.forEach((listener) => listener());
  },
};

export function parseAmounts(raw: string | null): Amounts | null {
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== "object" || value === null) return null;
    return Object.fromEntries(
      Object.entries(value).filter((entry): entry is [string, number] => Number.isFinite(entry[1]) && entry[1] >= 0)
    );
  } catch {
    return null;
  }
}
