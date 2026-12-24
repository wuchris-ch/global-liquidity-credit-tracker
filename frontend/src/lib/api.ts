/**
 * API client for fetching data from the Python backend.
 */

// Allows pointing the frontend to static JSON (e.g., GitHub Pages) first,
// then falling back to a live API (dev/local).
const API_BASE_URL =
  (process.env.NEXT_PUBLIC_DATA_BASE_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000").replace(/\/$/, "");

const IS_STATIC = Boolean(process.env.NEXT_PUBLIC_DATA_BASE_URL);

/** True when the app reads pre-computed JSON (GitHub Pages) instead of a live API. */
export const isStaticMode = IS_STATIC;

type WithDate = { date: string };

const isInRange = (date: string, start?: string, end?: string) => {
  const t = new Date(date).getTime();
  if (start && new Date(start).getTime() > t) return false;
  if (end && new Date(end).getTime() < t) return false;
  return true;
};

const filterSeries = <T extends WithDate>(
  data: T[],
  start?: string,
  end?: string
): T[] => {
  if (!start && !end) return data;
  return data.filter((d) => isInRange(d.date, start, end));
};

/** Liquidity regime classification used across GLCI and risk endpoints. */
export type Regime = "tight" | "neutral" | "loose";

export interface DataPoint {
  date: string;
  value: number;
  [key: string]: string | number;
}

export interface SeriesInfo {
  id: string;
  name: string;
  source: string;
  category: string;
  frequency: string;
  unit: string;
}

export interface SeriesResponse {
  id: string;
  name: string;
  source: string;
  unit: string;
  data: DataPoint[];
  latest_date?: string | null;
}

export interface IndexResponse {
  id: string;
  name: string;
  description: string;
  data: DataPoint[];
  latest_date?: string | null;
}

export interface LatestValue {
  id: string;
  date: string;
  value: number;
  change: number;
  unit: string;
}

export interface GLCIPillar {
  name: string;
  value: number;
  weight: number;
  contribution: number;
}

export interface GLCIResponse {
  value: number;
  zscore: number;
  regime: Regime;
  regime_code: number;
  date: string;
  momentum: number;
  prob_regime_change: number;
  pillars: GLCIPillar[];
  data: DataPoint[];
  pillar_data: Record<string, DataPoint[]>;
}

export interface GLCILatest {
  date: string;
  value: number;
  zscore: number;
  regime: number;
  regime_label: string;
  momentum: number;
}

export interface GLCIPillarBreakdown {
  date: string;
  pillars: Record<string, {
    value: number;
    weight: number;
    contribution: number;
  }>;
}

export interface DataFreshnessItem {
  series_id: string;
  pillar: string;
  last_date: string;
  days_old: number;
  is_stale: boolean;
  label?: string;
  next_due?: string | null;
  route?: "live" | "mirror" | "last_good" | null;
}

export interface DriversResponse {
  as_of: string;
  windows: Record<string, {
    from: string;
    index_change: number;
    refit: number;
    inputs: { series_id: string; label: string; pillar: string; points: number }[];
  }>;
}

/** Mean forward returns after loose and tight weeks, and whether they differ. */
export interface RegimeGap {
  mean_loose: number | null;
  mean_neutral: number | null;
  mean_tight: number | null;
  gap: number | null;
  ci_low: number | null;
  ci_high: number | null;
  p_value: number | null;
  q_value: number | null;
  supported: boolean;
  n_loose: number;
  n_tight: number;
}

export interface PurchasePeriod {
  start: string;
  end: string;
  reinvestment_bn: number;
  reserve_management_bn: number;
}

export interface FedWatchResponse {
  computed_at: string;
  as_of: string;
  brief: { headline: string; sentences: string[] };
  policy: {
    lower: number;
    upper: number;
    stance: "raising" | "cutting" | "holding";
    last_change_date: string;
    last_change: number;
    change_12m: number;
  };
  purchases: {
    state: string;
    peak_bn?: number;
    total_since_restart_bn?: number;
    current: (PurchasePeriod & { planned_bn: number; bought_bn: number; covers_today: boolean }) | null;
    schedule: PurchasePeriod[];
  };
  balance_sheet: {
    levels: Record<string, number>;
    windows: Record<string, {
      from: string;
      net_liquidity_change: number;
      fed_created: number;
      cash_moved: number;
      reserves_change: number;
      flows: { id: string; label: string; change: number }[];
    }>;
    history: {
      date: string;
      total_assets: number;
      reserves: number;
      treasury_account: number;
      reverse_repo: number;
      net_liquidity: number;
    }[];
  };
  repo: {
    date: string;
    spread_bp: number;
    average_4w_bp: number;
    average_percentile: number;
    since: string;
    data: DataPoint[];
  };
  news: { kind: "policy" | "speech" | "operations"; title: string; summary: string; url: string; date: string }[];
  statement: {
    date: string;
    url: string;
    previous_date: string;
    previous_url: string;
    changes: { before: string | null; after: string | null }[];
    unchanged: number;
  } | null;
  signals: SignalTests;
  /** Missing from data published before this section existed. */
  printing?: PrintingView;
}

interface ProgramReturns {
  since: string;
  programs: number;
  sp500_year: number;
  other_sp500_year: number;
  chance_share: number;
}

export interface PrintingView {
  brief: { headline: string; answer: string; sentences: string[] };
  programs: {
    id: string;
    name: string;
    kind: "large" | "small" | "shrink";
    start: string;
    end: string | null;
    securities_bn: number;
    gdp_pct: number;
    gdp_pct_quarter: number;
    bought: string | null;
    sp500: number;
    sp500_year: number | null;
    bitcoin: number | null;
    ten_year_start: number;
    ten_year_end: number;
  }[];
  large: ProgramReturns;
  large_after_rebounds: ProgramReturns;
  check: {
    as_of: string;
    gdp_pct_quarter: number;
    items: { id: string; label: string; large: string; now: string; match: boolean }[];
    matches: number;
  };
  link: {
    split: string;
    levels_before: number;
    levels_after: number;
    same_quarter: number;
    next_quarter: number;
  };
  history: { date: string; fed: number; sp500: number }[];
}

export interface SignalTests {
  labels: Record<string, string>;
  tests: number;
  alpha: number;
  history_start: string;
  results: (RegimeGap & { signal: string; asset_id: string; asset: string; horizon: number })[];
}

interface SupplyView {
  date: string;
  billions: number;
  change_4w: number;
  change_13w: number;
  from_peak: number;
  peak_billions: number;
  peak_date: string;
  data: DataPoint[];
}

type Correlation = { value: number; weeks: number } | null;

export interface CoinView {
  id: string;
  name: string;
  symbol: string;
  price: number;
  date: string;
  history_start: string;
  weeks: number;
  enough_history_to_test: boolean;
  returns: Record<string, number>;
  drawdown: number;
  peak_date: string;
  volatility_90d: number;
  bitcoin: {
    beta: number;
    variance_explained: number;
    move_13w: number;
    bitcoin_implied_13w: number;
    own_move_13w: number;
  } | null;
  correlation_13w: Record<"net_liquidity" | "stablecoins" | "glci" | "shielded", Correlation>;
  /** Whose weekly moves the coin shares. Missing from older data. */
  moves?: { weeks: number; layers: { label: string; share: number }[]; own: number } | null;
  data: DataPoint[];
}

/** Price against its level 28 days ago, and the record of following that. */
export interface TrendRow {
  id: string;
  name: string;
  date: string;
  price: number;
  earlier_price: number;
  up: boolean;
  since: string;
  start: string;
  rule: { multiple: number; worst_fall: number };
  hold: { multiple: number; worst_fall: number };
  held: number;
  /** Results since the rule went on the site. Null for its first week. */
  live: { start: string; rule: number; hold: number } | null;
}

export interface BuybackPath {
  date: string;
  average_billions: number;
  share_now: number;
  next_billions: number | null;
  next_share: number | null;
  growth_needed: number | null;
  gap: number;
  since: string;
  bands: { low: number | null; high: number | null; median: number; grew: number; days: number; now: boolean }[];
}

export interface CryptoResponse {
  computed_at: string;
  /** Missing from data published before this section existed. */
  trend?: TrendRow[];
  assets: CoinView[];
  stablecoins: SupplyView;
  signals: SignalTests;
  zcash: {
    /** Null when the on-chain source could not be read. */
    shielded: {
      date: string;
      coins: number;
      share: number;
      share_year_ago: number;
      change_4w: number;
      change_13w: number;
      change_52w: number;
      peak_coins: number;
      peak_date: string;
      data: DataPoint[];
    } | null;
  };
  ethena: {
    usde: SupplyView;
    buybacks?: BuybackPath;
    yield_30d: number;
    bill_rate: number;
    yield_over_bills: number;
    price_supply_correlation: Correlation;
    revenue: {
      date: string;
      fees_30d: number;
      fees_previous_30d: number;
      kept_30d: number;
      kept_previous_30d: number;
      kept_1y: number;
    } | null;
  };
}

export interface MacroLink {
  /** Correlation of 13-week changes since 2015. */
  since: number;
  t: number;
  same: number;
  blocks: number;
  lasting: boolean;
  recent: number | null;
  recent_clear: boolean;
}

export interface MacroFactor {
  id: string;
  group: string;
  label: string;
  now: string;
  change: string;
  unusual: boolean;
  links: Record<string, MacroLink | null>;
  push: Record<string, "helps" | "hurts" | "flat" | null>;
}

export interface MacroAsset {
  id: string;
  name: string;
  since: string;
  explained: number | null;
  lasting: number;
  helps: number;
  hurts: number;
  flat: number;
}

interface MoneyTotal {
  usd_tn: number;
  quarter: number;
  year: number;
  quarter_fixed: number;
  year_fixed: number;
}

interface AreaLevel {
  usd_tn: number;
  year: number | null;
  as_of: string;
}

export interface MacroResponse {
  computed_at: string;
  as_of: string;
  brief: { headline: string; sentences: string[] };
  world: {
    areas: { id: string; name: string; money: AreaLevel; bank: AreaLevel }[];
    totals: { money: MoneyTotal; bank: MoneyTotal };
    currency_share: number;
    history: { date: string; actual: number; fixed: number }[];
  };
  signal: {
    growing: boolean;
    change_13w: number;
    since: string;
    as_of: string;
    after: {
      id: string;
      name: string;
      growing: { median: number; up: number };
      shrinking: { median: number; up: number };
    }[];
    years: { year: number; rule: number; hold: number }[];
    reading: string;
    shrinking: { start: string; end: string }[];
    history: { date: string; bitcoin: number }[];
  } | null;
  groups: { id: string; label: string }[];
  assets: MacroAsset[];
  factors: MacroFactor[];
}

export interface RateOutlook {
  as_of: string;
  headline: string;
  sentences: string[];
  current: number;
  next: { date: string; move: number; text: string };
  extreme: { kind: "peak" | "low"; rate: number; month: string; meeting: string; before: Record<string, number> };
  meetings: { date: string; rate: number }[];
  chart: { date: string; now: number; before: number | null; fed: number | null }[];
  comparison_weeks: number | null;
  inflation: { month: string; three_month: number; year: number };
  unemployment: { month: string; now: number; low: number };
  typical_miss: number;
}

export interface LiquidityPath {
  as_of: string;
  headline: string;
  sentences: string[];
  treasury_cash: number;
  net_liquidity: number;
  monthly_buying: number;
  steps: {
    date: string;
    kind: "target" | "peak";
    treasury_cash: number;
    net_liquidity: number;
    change: number;
    from_now: number;
  }[];
  chart: { date: string; actual: number | null; path: number | null }[];
  plan: { announced: string; url: string };
  record: { quarter: string; target: number; actual: number; miss: number; standoff: boolean }[];
  debt_limit: { date: string; billions: number; limit: number; reached: string | null } | null;
}

export interface AheadCalendar {
  events: {
    date: string;
    kind: string;
    name: string;
    url: string;
    note: string | null;
    typical: Record<"sp500" | "bitcoin", { move: number; ratio: number } | null> | null;
  }[];
  quiet: Record<"sp500" | "bitcoin", number>;
}

export interface CrowdingView {
  as_of: string;
  headline: string;
  markets: {
    name: string;
    group: string;
    holder: string;
    date: string;
    net: number;
    rank: number;
    rank_4w_ago: number | null;
    weeks: number;
  }[];
  funding: { name: string; date: string; rate: number; rank: number; days: number }[];
}

export interface StressAsset {
  id: string;
  name: string;
  crypto: boolean;
  price: number;
  low: number;
  high: number;
  bad: number;
  volatility: number;
  inside: number | null;
}

export interface StressView {
  as_of: string;
  assets: StressAsset[];
  correlation: number[][];
  shocks: {
    name: string;
    why: string;
    start: string;
    end: string;
    moves: Record<string, { move: number; estimated: boolean } | null>;
  }[];
}

/** Forward-looking blocks. Each is null when its source failed on the last update. */
export interface AheadResponse {
  computed_at: string;
  rates: RateOutlook | null;
  liquidity: LiquidityPath | null;
  calendar: AheadCalendar | null;
  crowding: CrowdingView | null;
  stress: StressView | null;
}

export interface GLCITrustResponse {
  as_of: string | null;
  historical_mode: string;
  point_in_time: boolean;
  frequency: string;
  snapshots: {
    count: number;
    first_computed_at: string | null;
    last_computed_at: string | null;
    /** Optional until the richer vintage summary reaches every deployment. */
    unique_signal_dates?: number;
    duplicate_vintages?: number;
    first_signal_date?: string | null;
    latest_signal_date?: string | null;
    latest_signal_revision?: {
      vintage_count: number;
      first_glci: number | null;
      latest_glci: number | null;
      glci_change: number | null;
      glci_min: number | null;
      glci_max: number | null;
      first_zscore: number | null;
      latest_zscore: number | null;
      zscore_change: number | null;
      first_regime: Regime | null;
      latest_regime: Regime | null;
      regime_changed: boolean | null;
    } | null;
  };
  data_quality: {
    loaded_components: number;
    total_components: number;
    missing_components: string[];
    stale_components: string[];
    excluded_components?: string[];
    failed_pillars?: string[];
  };
  pillar_stats: Record<string, unknown>;
  model_version?: string | null;
  history_start?: string | null;
}

export interface RegimePeriod {
  regime: string;
  start: string;
  end: string;
}

export interface RegimeHistory {
  periods: RegimePeriod[];
  counts: Record<string, number>;
  current: string | null;
}

// Risk by Regime types
export interface AssetRiskMetrics {
  id: string;
  name: string;
  category: string;
  current_sharpe: number;
  annualized_return: number;
  annualized_volatility: number;
  max_drawdown: number;
  sharpe_by_regime: {
    tight: number | null;
    neutral: number | null;
    loose: number | null;
  };
  return_by_regime: {
    tight: number | null;
    neutral: number | null;
    loose: number | null;
  };
  correlation_with_glci: number | null;
  rolling_sharpe?: DataPoint[];
}

export interface RegimeMatrix {
  assets: string[];
  regimes: string[];
  sharpe_data: (number | null)[][];
  return_data: (number | null)[][];
}

export interface RiskDashboardResponse {
  computed_at: string;
  current_regime: Regime | null;
  assets: AssetRiskMetrics[];
  regime_matrix: RegimeMatrix;
}

// Backtest / Track Record types
export interface BacktestStats {
  median: number | null;
  p25: number | null;
  p75: number | null;
  hit_rate: number | null;
  n: number;
  ci_median_low: number | null;
  ci_median_high: number | null;
  ci_hit_rate_low: number | null;
  ci_hit_rate_high: number | null;
  edge: number | null;
  ci_edge_low: number | null;
  ci_edge_high: number | null;
  edge_standard_error?: number | null;
  /** Normal-approximation p-value from bootstrap standard error, plus adjusted q-value. */
  p_value?: number | null;
  q_value?: number | null;
  /** True only when the edge survives the published FDR procedure. */
  fdr_significant?: boolean | null;
}

export interface BacktestBaseRate {
  median: number | null;
  hit_rate: number | null;
  n: number;
}

export type BacktestHorizon = "4" | "13" | "26";

export interface BacktestAssetResult {
  regime_gaps?: Record<BacktestHorizon, RegimeGap>;
  id: string;
  name: string;
  category: string;
  base_rates: Record<BacktestHorizon, BacktestBaseRate>;
  results: Record<
    string, // classifier: 'glci' | 'nfci'
    Record<
      Regime, // 'tight' | 'neutral' | 'loose'
      Record<BacktestHorizon, BacktestStats>
    >
  >;
}

export interface BacktestTimelineEntry {
  date: string;
  regime: Regime;
  zscore: number | null;
  value: number | null;
}

export interface BacktestClassifierMeta {
  name: string;
  n_per_regime: Partial<Record<Regime, number>>;
  current_regime: Regime | null;
  timeline: BacktestTimelineEntry[];
}

export interface BacktestLiveHorizonStats {
  issued: number;
  matured: number;
  pending: number;
  unavailable: number;
  median: number | null;
  hit_rate: number | null;
  next_maturity_date: string | null;
  status: "collecting" | "reportable";
}

export interface BacktestLiveHorizon extends BacktestLiveHorizonStats {
  by_regime?: Partial<Record<Regime, BacktestLiveHorizonStats>>;
}

export interface BacktestLiveAsset {
  id: string;
  name: string;
  category: string;
  horizons: Record<string, BacktestLiveHorizon>;
}

export interface BacktestLiveEvaluation {
  status: "collecting" | "reportable" | "unavailable";
  methodology: {
    signal_selection: "first_publication_per_signal_date";
    entry_rule: "first_complete_W-FRI_bar_after_computed_at";
    evidence_unit: "asset_horizon_regime";
    source_vintage_complete: false;
    outcome_vintage_complete: false;
    signal_recorded_before_outcome: true;
    min_observations: number;
  };
  ledger: {
    vintage_count: number;
    unique_signal_dates: number;
    duplicate_vintages: number;
    first_signal_date: string | null;
    latest_signal_date: string | null;
  };
  assets: BacktestLiveAsset[];
}

export interface BacktestInference {
  edge_standard_error_method:
    "sample_standard_deviation_of_paired_moving_block_bootstrap_edge_draws";
  p_value_method: "two_sided_normal_approximation_from_bootstrap_standard_error";
  multiple_testing_method: "benjamini_yekutieli";
  multiple_testing_alpha: number;
  multiple_testing_family:
    "all_classifier_asset_regime_horizon_edge_tests_with_finite_p_values";
  tests_in_family: number;
    regime_gap_tests_in_family?: number;
  readiness?: {
    ready: boolean;
    policy: "point_in_time_minimum_history_and_all_regimes";
    classifier: "glci";
    point_in_time_history_required: true;
    point_in_time_history: boolean;
    minimum_classified_weeks: number;
    observed_classified_weeks: number;
    minimum_observations_per_regime: number;
    regime_observations: Record<Regime, number>;
    reasons: string[];
  };
}

export interface BacktestResponse {
  computed_at: string;
  date_range: { start: string; end: string };
  horizons: number[];
  /** Newer payloads publish these fields; optional while static deployments roll forward. */
  frequency?: string;
  entry_lag_weeks?: number;
  historical_mode?: string;
  point_in_time?: boolean;
  regime_threshold_method?: string;
  bootstrap_method?: string;
  bootstrap_iterations?: number;
  min_obs_per_regime?: number;
  inference?: BacktestInference;
  live_evaluation?: BacktestLiveEvaluation;
  classifiers: Record<string, BacktestClassifierMeta>;
  assets: BacktestAssetResult[];
}

// Price leadership (trailing returns relative to each asset's own history)
export interface FlowDestination {
  id: string;
  series_id: string;
  name: string;
  group: string;
  last_date: string;
  ret_4w: number | null;
  ret_13w: number | null;
  ret_26w: number | null;
  /** Current 13w return as a z-score vs the asset's own trailing history. */
  flow_z: number | null;
  glci_corr_52w: number | null;
  spark: DataPoint[];
}

export interface FlowsPair {
  id: string;
  name: string;
  numerator: string;
  denominator: string;
  /** 13w return of the numerator minus the denominator. */
  spread_13w: number | null;
  /** Weekly ratio indexed to 100 at the start of the window. */
  ratio: DataPoint[];
}

export type SectorRotationPhase = "leading" | "weakening" | "improving" | "lagging";
export type SectorFlowConfirmation = "supports" | "diverges" | "neutral";
export type SectorOptionsStatus = "complete" | "partial" | "unavailable" | "disabled";

export interface SectorFundFlow {
  as_of: string;
  aum_usd: number | null;
  flow_1d_usd: number | null;
  flow_5d_usd: number | null;
  flow_20d_usd: number | null;
  flow_5d_pct_aum: number | null;
  flow_20d_pct_aum: number | null;
  flow_20d_z: number | null;
  history_observations: number;
  split_adjustments: number;
}

/** OCC volume is cleared activity only; the source does not identify trade direction. */
export interface SectorOptionsActivity {
  evidence_level: "cleared_activity";
  direction: null;
  trade_side: "unavailable";
  open_close: "unavailable";
  as_of: string;
  week_start: string;
  week_end: string;
  sessions: number;
  call_volume: number;
  put_volume: number;
  total_volume: number;
  put_call_ratio: number | null;
  prior_month_daily_average: number | null;
  activity_ratio: number | null;
  excluded_adjusted_roots: string[];
}

export interface SectorRotationRow {
  id: string;
  ticker: string;
  name: string;
  rank: number;
  price_as_of: string;
  return_21d: number | null;
  return_63d: number | null;
  return_126d: number | null;
  excess_21d: number | null;
  excess_63d: number | null;
  excess_126d: number | null;
  relative_strength: number | null;
  acceleration: number | null;
  absolute_trend: number | null;
  above_200d: boolean;
  phase: SectorRotationPhase;
  price_score: number | null;
  fund_flow: SectorFundFlow;
  options_activity: SectorOptionsActivity | null;
  flow_confirmation: SectorFlowConfirmation;
}

export interface SectorRotationResponse {
  schema_version: string;
  computed_at: string;
  status: "complete" | "partial" | "unavailable";
  signal_status: "descriptive_not_backtested";
  universe: "select_sector_spdr_11";
  benchmark: string;
  price_as_of: string;
  fund_flow_as_of: string;
  options_as_of: string | null;
  price_basis: "yahoo_adjusted_close";
  coverage: {
    expected_sectors: number;
    price: number;
    fund_flows: number;
    options: number;
    complete_price_universe: boolean;
    complete_fund_flow_universe: boolean;
    options_status: SectorOptionsStatus;
    options_errors: Record<string, string>;
  };
  methodology: {
    price_score: string;
    phase: string;
    fund_flow: string;
    flow_z: string;
    options: string;
    score_inputs: string[];
    excluded_from_score: string[];
  };
  sources: {
    fund_flows: {
      provider: string;
      url_template: string;
      point_in_time_history: boolean;
      revision_policy: string;
    };
    prices: {
      provider: string;
      basis: string;
      point_in_time_history: boolean;
    };
    options: {
      provider: string;
      url: string;
      documentation: string;
      evidence_level: "cleared_activity";
      trade_direction: "unavailable";
      open_close: "unavailable";
      standard_roots_only: boolean;
      baseline_month: string | null;
    };
  };
  opportunities: {
    leaders: string[];
    laggards: string[];
    improving: string[];
    strongest_inflows: string[];
    most_active_options: string[];
  };
  sectors: SectorRotationRow[];
}

export interface FlowsResponse {
  computed_at: string;
  as_of: string;
  flow_window_weeks: number;
  flow_history_weeks: number;
  glci_corr_window_weeks: number;
  destinations: FlowDestination[];
  pair: FlowsPair | null;
  /** Optional while static deployments roll forward to the sector-rotation schema. */
  sector_rotation?: SectorRotationResponse | null;
  /** Missing from data published before this section existed. */
  money?: MoneyMap | null;
}

interface MoneySign {
  text: string;
  match: boolean | null;
}

export interface MoneyMap {
  /** The last two full calendar years. Row values are keyed by these and "past". */
  years: string[];
  brief: {
    headline: string;
    short: string | null;
    sentences: string[];
    matches: { previous: number; past: number };
  };
  checks: { id: string; label: string; previous: MoneySign; past: MoneySign }[];
  rows: {
    id: string;
    label: string;
    group: "source" | "use" | "fund" | "price";
    values: Record<string, number | null>;
    as_of: string | null;
  }[];
}

class ApiClient {
  private baseUrl: string;
  private isStatic: boolean;

  constructor(baseUrl: string = API_BASE_URL, isStatic: boolean = IS_STATIC) {
    this.baseUrl = baseUrl;
    this.isStatic = isStatic;
  }

  private buildUrl(endpoint: string): string {
    if (!this.isStatic) {
      return `${this.baseUrl}${endpoint}`;
    }
    // Strip query params; static JSON is full history and we filter client-side.
    const [path] = endpoint.split("?");
    const clean = path.replace(/\/+$/, "");
    return `${this.baseUrl}${clean}/index.json`;
  }

  private async fetch<T>(endpoint: string): Promise<T> {
    const url = this.buildUrl(endpoint);
    // GitHub Pages serves the JSON with max-age=600, which lets a browser
    // show pre-publish data for up to 10 minutes after the pipeline runs.
    // "no-cache" keeps the cached copy but revalidates it (ETag/304), so a
    // reload always reflects the latest publish.
    const response = await fetch(url, { cache: "no-cache" });
    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: "Unknown error" }));
      throw new Error(error.detail || `HTTP ${response.status}`);
    }
    return response.json();
  }

  async listSeries(): Promise<SeriesInfo[]> {
    return this.fetch<SeriesInfo[]>("/api/series");
  }

  async getSeries(
    seriesId: string,
    start?: string,
    end?: string
  ): Promise<SeriesResponse> {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const query = params.toString() ? `?${params.toString()}` : "";
    const result = await this.fetch<SeriesResponse>(`/api/series/${seriesId}${query}`);
    result.latest_date = result.latest_date ?? result.data[result.data.length - 1]?.date ?? null;
    if (this.isStatic) {
      result.data = filterSeries(result.data, start, end);
    }
    return result;
  }

  async getSeriesLatest(seriesId: string): Promise<LatestValue> {
    return this.fetch<LatestValue>(`/api/series/${seriesId}/latest`);
  }

  async listIndices(): Promise<{ id: string; name: string; description: string }[]> {
    return this.fetch("/api/indices");
  }

  async getIndex(
    indexId: string,
    start?: string,
    end?: string
  ): Promise<IndexResponse> {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const query = params.toString() ? `?${params.toString()}` : "";
    const result = await this.fetch<IndexResponse>(`/api/indices/${indexId}${query}`);
    result.latest_date = result.latest_date ?? result.data[result.data.length - 1]?.date ?? null;
    if (this.isStatic) {
      result.data = filterSeries(result.data, start, end);
    }
    return result;
  }

  async getMultipleSeries(
    seriesIds: string[],
    start?: string,
    end?: string
  ): Promise<Record<string, SeriesResponse>> {
    const results: Record<string, SeriesResponse> = {};
    await Promise.all(
      seriesIds.map(async (id) => {
        try {
          results[id] = await this.getSeries(id, start, end);
        } catch (e) {
          console.error(`Failed to fetch ${id}:`, e);
        }
      })
    );
    return results;
  }

  async getGLCI(start?: string, end?: string): Promise<GLCIResponse> {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const query = params.toString() ? `?${params.toString()}` : "";
    const result = await this.fetch<GLCIResponse>(`/api/glci${query}`);
    if (this.isStatic) {
      result.data = filterSeries(result.data, start, end);
      const filteredPillarData: Record<string, DataPoint[]> = {};
      for (const [pillar, series] of Object.entries(result.pillar_data || {})) {
        filteredPillarData[pillar] = filterSeries(series, start, end);
      }
      result.pillar_data = filteredPillarData;
    }
    return result;
  }

  async getGLCILatest(): Promise<GLCILatest> {
    return this.fetch<GLCILatest>("/api/glci/latest");
  }

  async getGLCIPillars(): Promise<GLCIPillarBreakdown> {
    return this.fetch<GLCIPillarBreakdown>("/api/glci/pillars");
  }

  async getGLCIFreshness(): Promise<DataFreshnessItem[]> {
    return this.fetch<DataFreshnessItem[]>("/api/glci/freshness");
  }

  async getDrivers(): Promise<DriversResponse> {
    return this.fetch<DriversResponse>("/api/glci/drivers");
  }

  async getFedWatch(): Promise<FedWatchResponse> {
    return this.fetch<FedWatchResponse>("/api/fed");
  }

  async getCrypto(): Promise<CryptoResponse> {
    return this.fetch<CryptoResponse>("/api/crypto");
  }

  async getMacro(): Promise<MacroResponse> {
    return this.fetch<MacroResponse>("/api/macro");
  }

  async getAhead(): Promise<AheadResponse> {
    return this.fetch<AheadResponse>("/api/ahead");
  }

  async getGLCITrust(): Promise<GLCITrustResponse> {
    return this.fetch<GLCITrustResponse>("/api/glci/trust");
  }

  async getRegimeHistory(start?: string, end?: string): Promise<RegimeHistory> {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const query = params.toString() ? `?${params.toString()}` : "";
    return this.fetch<RegimeHistory>(`/api/glci/regime-history${query}`);
  }

  // Risk by Regime endpoints
  async getRiskMetrics(): Promise<RiskDashboardResponse> {
    return this.fetch<RiskDashboardResponse>("/api/risk");
  }

  async getBacktest(): Promise<BacktestResponse> {
    return this.fetch<BacktestResponse>("/api/backtest/track_record");
  }

  async getFlows(): Promise<FlowsResponse> {
    return this.fetch<FlowsResponse>("/api/flows");
  }

}

const api = new ApiClient();
export default api;
