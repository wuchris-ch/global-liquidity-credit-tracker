import type { BacktestHorizon, BacktestResponse, Regime } from "@/lib/api";

export const PAIRED_BOOTSTRAP_METHOD = "paired_full_calendar_moving_block";
export const PRODUCTION_GLCI_REGIME_METHOD = "rolling_104_period_zscore_sticky";

const HORIZON_PREFERENCE: BacktestHorizon[] = ["13", "4", "26"];

/** The 13-week horizon, or the next one with enough history to report. */
export function selectHorizon(backtest: BacktestResponse | null, regime: Regime): BacktestHorizon {
  return (
    HORIZON_PREFERENCE.find((horizon) =>
      backtest?.assets.some((asset) => {
        const stats = asset.results?.glci?.[regime]?.[horizon];
        return stats?.hit_rate != null && stats.median != null && stats.n > 0;
      })
    ) ?? "13"
  );
}
