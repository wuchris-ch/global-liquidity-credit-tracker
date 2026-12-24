# Global Liquidity Tracker

[![CI](https://github.com/wuchris-ch/global-liquidity-credit-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/wuchris-ch/global-liquidity-credit-tracker/actions/workflows/ci.yml)
[![Data pipeline](https://github.com/wuchris-ch/global-liquidity-credit-tracker/actions/workflows/update-data.yml/badge.svg)](https://github.com/wuchris-ch/global-liquidity-credit-tracker/actions/workflows/update-data.yml)

Track global liquidity and credit metrics from central banks, BIS, World Bank, and market data sources.

**Docs:** [Methodology & formulas](docs/METHODOLOGY.md) · [Market flows and sector rotation](docs/MARKET_FLOWS.md) · [Data sources](docs/SOURCES.md) · [Operations runbook](docs/OPERATIONS.md) · [Sample output](docs/SAMPLE_OUTPUT.md) · [Claim → evidence map](docs/PROOF.md)

## Live application

**[global-liquidity-credit-tracker.vercel.app](https://global-liquidity-credit-tracker.vercel.app)**

The frontend combines a daily research note with an economic release laboratory:

- [Today](https://global-liquidity-credit-tracker.vercel.app/), the short version: whether money is easy or tight, what is driving it, what the Fed is doing, what comes next, and the dates that usually move markets
- [The Fed](https://global-liquidity-credit-tracker.vercel.app/fed), the rate path markets expect, where liquidity goes if the Treasury hits its cash targets, reserve management purchases, where net liquidity came from, news, and what changed in the policy statement, with [money market charts](https://global-liquidity-credit-tracker.vercel.app/plumbing)
- [Macro](https://global-liquidity-credit-tracker.vercel.app/macro), money and central banks in the US, China, Europe and Japan, and 28 things from reverse repo to the yen with what each is doing to Bitcoin, Ether, Zcash, Ethena, stocks and gold, plus [the liquidity index](https://global-liquidity-credit-tracker.vercel.app/glci)
- [Markets](https://global-liquidity-credit-tracker.vercel.app/flows), every asset ranked against its own history, who is crowded, sector rotation, a [stress test](https://global-liquidity-credit-tracker.vercel.app/stress) for any portfolio, and [what history says](https://global-liquidity-credit-tracker.vercel.app/playbook) about returns after loose and tight money
- [Crypto](https://global-liquidity-credit-tracker.vercel.app/crypto), a trend check for Bitcoin, Ether, Zcash and Ethena, what moves each coin, the distance to ENA buybacks, on-chain data, and the ideas that were tested and dropped
- [Explore](https://global-liquidity-credit-tracker.vercel.app/explorer), compare any series as growth, actual values, yearly change or distance from normal, with shareable links and CSV
- [Research](https://global-liquidity-credit-tracker.vercel.app/research/lab), follow releases, study revisions, save typed comparisons and independently replay their source evidence

(Old routes `/risk`, `/track-record`, `/liquidity`, `/spreads` redirect to the merged pages.)

## Release laboratory

The [laboratory](https://global-liquidity-credit-tracker.vercel.app/research/lab) follows payrolls, industrial production and real GDP growth from provider calendars into immutable source captures. Its release inbox distinguishes scheduled dates, archived revisions, pending captures and verification holds. The scheduled publisher retains complete snapshots and reconciles missed runs.

The main study compares every monthly payroll estimate in 2023 and 2024 with its revised value at a fixed September 11, 2026 information date. Explore reference levels, see how revisions to both input months change reported growth, inspect all 24 observations, and examine uncertainty using consecutive-month resampling. The [Research Atlas](https://global-liquidity-credit-tracker.vercel.app/research/atlas) adds three focused release histories.

A public notebook turns a supported research prompt into an inspectable typed recipe. Saved and shared recipes pin their publication, series, observation range, information dates and reference level. Each result includes exact source-input citations and a downloadable replay manifest. A standalone Python verifier checks the raw response hashes and recomputes the result offline.

The laboratory runs on the existing Vercel and GitHub Pages deployment. Public calculations run in the browser, and saved recipes use browser storage. [Methods, architecture and operations](docs/platform/RELEASE_LAB.md) describe the source contracts, recovery procedure and measured workload.

## Architecture

Static-first architecture with a scheduled data pipeline:

| Layer | Stack | Hosting |
|-------|-------|---------|
| **Frontend** | Next.js, React, Tailwind, shadcn/ui, Recharts | Vercel |
| **Data Pipeline** | Python, pandas, statsmodels, scipy | GitHub Actions (scheduled) |
| **Data Storage** | Pre-computed JSON | GitHub Pages |
| **Data Sources** | FRED, Federal Reserve, New York Fed, U.S. Treasury, CFTC, BIS, World Bank, Yahoo Finance, Coinbase, Hyperliquid, State Street, OCC, DefiLlama, ZecHub | External APIs and sponsor files |

**How it works:**
1. GitHub Actions runs every 12 hours.
2. Python scripts fetch data from all sources and compute indices (GLCI, Fed Net Liquidity, risk metrics, backtest track record, etc.).
3. Results are exported as static JSON and published to GitHub Pages.
4. Frontend fetches pre-built JSON instantly, no backend computation at request time.

All dashboard pages display data freshness indicators showing when the data was last updated. If the pipeline hasn't run recently or an upstream source is lagging, the freshness status will reflect that.

> **Important:** Do not delete the `gh-pages` branch! It stores the pre-computed JSON data served by GitHub Pages. Deleting it will break the production frontend. The branch is protected, but if you must modify branch settings, ensure `gh-pages` remains intact.

## Quick Start

```bash
# Install dependencies (incl. pytest/dev tools)
pip install -e ".[dev]"

# Verify the install without any API keys
python cli.py smoke

# Run the frontend against the published production data
cd frontend && npm install && npm run dev
```

The frontend will be available at http://localhost:3000. With
`NEXT_PUBLIC_DATA_BASE_URL` set (see `frontend/.env.example`) it reads the
pre-computed JSON from GitHub Pages, with no local backend. To fetch and
compute data yourself, add a free FRED API key:

```bash
cp .env.example .env   # add FRED_API_KEY
python cli.py fetch --series fed_total_assets sofr --save
python cli.py compute --index fed_net_liquidity
python cli.py backtest --save
```

## Testing & Verification

Everything below runs offline (no API keys, no network):

```bash
make test    # 280+ unit tests: transforms, GLCI factor model, Sharpe/regime
             # metrics, backtest timing controls, export validation, and
             # shell-syntax checks on the GitHub Actions workflows
make smoke   # config integrity + numerics + local artifact validation
```

Network smoke against the published site:

```bash
make smoke-live   # validates the live GitHub Pages JSON and its freshness
```

CI runs the test suite and smoke checks on every push
([`ci.yml`](.github/workflows/ci.yml)), and the scheduled pipeline runs them
again as a gate before anything is published to `gh-pages`
([`update-data.yml`](.github/workflows/update-data.yml)).

## Data Sources

| Source | Data | API |
|--------|------|-----|
| FRED | US macro, CB balance sheets, spreads | Free API key required |
| BIS | Credit to non-financial sector | FRED mirror (same free key) |
| World Bank | Credit-to-GDP ratios | REST (no key) |
| NY Fed | SOFR, repo operations | REST (no key) |
| Yahoo Finance | Asset and sector ETF prices, Fed funds futures | yfinance and chart endpoint (no key) |
| Coinbase | Ether price, backup for Bitcoin | REST (no key) |
| U.S. Treasury | Daily cash balance, debt limit, borrowing plans | Fiscal Data and press feed (no key) |
| CFTC | How large funds are positioned in futures | Public reporting (no key) |
| Hyperliquid | Crypto funding rates | REST (no key) |
| State Street | Select Sector SPDR NAV, shares, net assets | Sponsor workbooks (no key) |
| OCC | Cleared sector ETF call/put activity | Volume Query (no key) |
| Federal Reserve | News, FOMC statements | Public feeds (no key) |
| DefiLlama | Stablecoins, USDe, Ethena fees and yield | REST (no key) |
| ZecHub | Shielded and total Zcash supply | Files on GitHub (no key) |

## Configured Series

### Central Bank Balance Sheets
- `fed_total_assets` - Federal Reserve Total Assets (weekly)
- `ecb_total_assets` - ECB Total Assets (weekly)
- `boj_total_assets` - Bank of Japan Total Assets (monthly)
- `pboc_total_assets` - People's Bank of China Total Assets (monthly)

### Funding Rates
- `sofr` - Secured Overnight Financing Rate (daily)
- `fed_funds_rate` - Effective Fed Funds Rate (daily)
- `euro_short_term_rate` - Euro Short-Term Rate (daily)

### Monetary Aggregates
- `us_m2`, `eu_m3`, `china_m2`, `japan_m2`

### Credit Spreads
- `ted_spread` - TED Spread (discontinued; historical context only)
- `ice_bofa_us_high_yield_spread` - US HY Spread
- `ice_bofa_us_ig_spread` - US IG Spread

### BIS Credit Data
- `bis_credit_us`, `bis_credit_eu`, `bis_credit_cn`, `bis_credit_jp`

### Exchange Rates & Inflation (for normalization)
- `fx_eurusd`, `fx_usdjpy`, `fx_gbpusd`, `fx_usdcny` - Major FX pairs
- `us_cpi`, `eu_hicp`, `jp_cpi` - Inflation indices

### Asset Prices (for the Flows page, Playbook and Risk dashboards)
- `sp500_price` - S&P 500 Index (Yahoo Finance, FRED as backup)
- `nasdaq100` - Nasdaq-100 Index (FRED)
- `semis_price` - Semiconductor ETF (SMH), AI-hardware proxy
- `russell2000_price` - Russell 2000 ETF (IWM)
- `gold_price` - Gold ETF (GLD)
- `silver_price` - Silver ETF (SLV)
- `bitcoin_price` - Bitcoin (Yahoo Finance, Coinbase as backup)
- `ethereum_price` - Ethereum (Coinbase, Yahoo Finance as backup)
- `zcash_price` - Zcash (Yahoo Finance, ZEC-USD)
- `ena_price` - Ethena (Yahoo Finance, ENA-USD)
- `long_bond_price` - 20+ Year Treasury Bond ETF (TLT)

## Composite Indices

### Fed Net Liquidity
```
Fed Total Assets - Treasury General Account - Reverse Repo
```
A widely-used indicator of USD liquidity conditions. Every part is read on the same Wednesday.

### USD Credit Stress
Weighted z-score average of US high-yield OAS (weight 1.0) and investment-grade
OAS (weight 0.5). The API ID remains `usd_funding_stress` for compatibility.
The discontinued TED spread is retained only as historical source data and is
not a live composite or GLCI component.

### Global CB Assets
Sum of major central bank balance sheets (USD-normalized).

### Global Liquidity & Credit Index (GLCI)
Tri-pillar composite index combining:
- **Liquidity** (40%): Fed net liquidity, ECB and Bank of Japan assets, US M2
- **Credit** (35%): Bank credit, consumer credit, BIS credit data
- **Stress** (25%, inverted): Corporate bond spreads, bank funding spread, VIX

All three pillars are required. If any pillar cannot be fitted, the update
fails before saving or publishing instead of redistributing its weight. Pillar
scores are standardized to a common unit-variance scale before the fixed
40/35/25 weights are applied. The production factor fit enforces configured
loading signs. Wrong-direction features receive zero loading and are disclosed;
distinct-source, exclusion-share, and source-concentration gates prevent a
pillar from collapsing onto one input.
The pillar weights are explicit policy choices, not return-fitted calibration.

Regime classification: tight starts below -1 standard deviation from the two-year
average and loose above +1. A label ends once the reading falls back inside half
a standard deviation. Rows without a finite z-score during burn-in remain
unclassified.

The history is point-in-time. Each past reading uses values as published by that
week, from FRED's release archive, and a model fitted only on earlier weeks. It
starts in December 2005. Append-only publication snapshots preserve what the
model said on each run.

Each input enters on its real release delay, for example 165 days after quarter
end for BIS credit. Critical FRED inputs can carry metadata contracts so a source
identity or unit change fails closed.

## Risk by Regime Dashboard

The Risk by Regime dashboard shows how different asset classes perform under various GLCI liquidity regimes.

**Metrics computed:**
- Sharpe ratios (overall and by regime)
- Annualized returns and volatility
- Maximum drawdown
- Weekly correlation with GLCI level changes
- Rolling one-year Sharpe ratio time series (252 trading days or 365 crypto days)

**Assets tracked:**
- Large Cap Equities: S&P 500, Nasdaq 100
- AI Trade: Semiconductors (SMH)
- Small Cap Equities: IWM
- Commodities: Gold, Silver
- Crypto: Bitcoin, Ethereum, Zcash, Ethena
- Fixed Income: Long Treasuries (TLT)

## Flows and Sector Rotation

The Flows page shows where liquidity-sensitive prices are leading by ranking
destinations (AI/semis, megacap tech, crypto, gold, small caps, long Treasuries,
broad equities) by how unusual their trailing 13-week return is against their own
trailing three-year history.

**Methodology (`src/indicators/flows.py`):**
- Prices collapse to weekly (Friday) closes; crypto's seven-day data and
  equities' five-day data land on the same grid
- Flow score = current 13-week return as a z-score against the asset's own
  trailing 156 weeks of overlapping 13-week returns (so a volatile asset has to
  rally harder to rank)
- 52-week correlation of weekly returns with weekly GLCI changes measures how
  liquidity-sensitive each destination has recently been
- Headline pair: bitcoin / SMH ratio, indexed to 100 three years back, i.e.
  "crypto priced in the AI trade"

This is a price gauge. It does not measure money moving between assets.

The same page separately ranks all 11 Select Sector SPDRs using a price-only
cross-sectional score: 65% medium-term excess-return percentile versus SPY and
35% risk-adjusted absolute-trend percentile. It also shows split-adjusted
State Street net issuance estimates and OCC cleared call/put activity. Those
two context layers do not change the rank. OCC data does not expose aggressor
side or open/close position, so it is never labeled directional options flow.
The full formulas, source review, failure policy, and limitations are in
[`docs/MARKET_FLOWS.md`](docs/MARKET_FLOWS.md).

## Track Record Dashboard

The Track Record dashboard backtests the GLCI regime classifier against forward asset returns to measure its predictive value.

**Methodology:**
- The same rolling 104-week regime thresholds used by the live index, with a 20-week minimum
- Friday-to-Friday data grid, next-week entry, and 4, 13, and 26-week forward return horizons
- Compares GLCI regime classifier against an NFCI baseline
- Paired moving-block 95% confidence intervals over the full weekly row sequence
- Benjamini-Yekutieli q-values over the complete classifier x asset x regime x horizon family
- A forward-only outcome record based on the first immutable publication for each signal date

Both the index history and its labels use only information available at the time.
A shuffled-timing test then slides the whole regime history against returns and
asks how often chance does as well. No asset passes it. NFCI retains an expanding
52-week classifier as an independent baseline.

**Metrics shown:**
- Hit rate and median forward return within each reconstructed regime
- Edge: regime-subgroup hit rate minus the unconditional hit rate
- Subgroup hit-rate CIs and paired edge CIs computed separately in each resample
- Bootstrap edge standard errors and explicitly labeled approximate p-values
- An edge is highlighted only when its q-value clears the published 10% FDR threshold, the historical inputs are point-in-time, and the primary classifier has at least 260 classified weeks with 20 observations in every regime

The observed live record waits until after each signal's recorded computation
time to start its return clock and withholds regime-conditioned summaries until
20 outcomes have matured for the same asset, horizon, and published regime. It
is intentionally marked as collecting evidence while the immutable ledger is
young. Signals are immutable; adjusted entry and exit prices are still
recomputed from the current price history until a separate outcome ledger is
added.

## Project Structure

```
global_liquidity_tracker/
├── config/
│   └── series.yml              # Series and index definitions
├── src/
│   ├── data_sources/           # API clients, including State Street and OCC market data
│   ├── etl/                    # Data fetching and storage
│   └── indicators/
│       ├── glci.py             # GLCI index computation
│       ├── realtime.py         # Point-in-time inputs and weekly refits
│       ├── drivers.py          # How much each input moved the index
│       ├── fed_watch.py        # Fed purchases, net liquidity split, news
│       ├── crypto.py           # Zcash, Ethena and stablecoins
│       ├── risk_metrics.py     # Risk by Regime metrics
│       ├── backtest.py         # Track Record rolling-regime backtest
│       ├── sector_rotation.py  # Sector prices, ETF issuance, options activity
│       ├── dynamic_factor.py   # DFM latent factor extraction
│       ├── factors.py          # Feature engineering (FX, real, GDP scaling)
│       ├── transforms.py       # Data transforms (zscore, growth, impulse, gap)
│       └── aggregator.py       # Index aggregation dispatcher
├── data/
│   ├── raw/                    # Raw fetched data (parquet)
│   └── curated/                # Computed indices (parquet + JSON)
├── docs/                       # Methodology, sources, proof map, samples
├── tests/                      # Offline test suite (pytest): calculations + workflow syntax
├── scripts/
│   ├── update_data.py          # Scheduled fetch + compute
│   ├── export_to_json.py       # Static JSON export + validation
│   └── smoke.py                # No-key smoke checks (config/numerics/artifacts)
├── frontend/                   # Next.js dashboard
├── cli.py                      # Command-line interface
└── pyproject.toml
```

## CLI Usage

```bash
# List available series
python cli.py list series

# List available indices
python cli.py list indices

# Fetch specific series
python cli.py fetch --series fed_total_assets sofr us_m2 --save

# Fetch all FRED series
python cli.py fetch --source fred --save

# Compute an index
python cli.py compute --index fed_net_liquidity --save

# Show series data
python cli.py show fed_total_assets --tail 30

# Compute risk metrics
python -c "from src.indicators.risk_metrics import compute_risk_metrics; compute_risk_metrics(save=True)"

# Compute backtest track record (production rolling regime classifier)
python cli.py backtest --save
```

## Adding New Series

Edit `config/series.yml`:

```yaml
series:
  my_new_series:
    source: fred           # fred, bis, worldbank, nyfed, yfinance, defillama, zechub
    source_id: SERIES_ID   # Source-specific ID
    country: US
    frequency: weekly      # daily, weekly, monthly, quarterly, annual
    type: stock            # stock, rate, ratio, spread, price
    unit: millions_usd
    description: "My new series description"
```

## Adding New Indices

```yaml
indices:
  my_custom_index:
    description: "My custom composite index"
    frequency: weekly
    method: arithmetic     # arithmetic, zscore_average, sum_normalized, weighted_average
    components:
      - series: series_1
        operation: add
        weight: 1.0
      - series: series_2
        operation: subtract
        weight: 1.0
```

## Learnings

### Why I moved away from Render

The original architecture used a **Render backend** running FastAPI to serve data on-demand:

```
User Request → Vercel Frontend → Render Backend (Python) → Fetch from APIs → Compute → Return JSON
```

**Problems with this approach:**

1. **Cold starts are brutal.** Render's free tier spins down after 15 minutes of inactivity. First request after idle would take 30-60+ seconds while the container spun up, dependencies loaded, and data was fetched/computed.

2. **Every request re-computed everything.** Even with caching, computing indices like GLCI (which involves fetching from multiple APIs, resampling, factor models, etc.) took 10-20 seconds per request.

3. **Unreliable for a dashboard.** Users expect dashboards to load instantly. Waiting a minute for charts to appear is a terrible experience.

4. **Cost creep.** To avoid cold starts, you need a paid tier with "always on" instances. For a side project, that's unnecessary spend.

### Why the new architecture is better

The new architecture **pre-computes everything on a schedule**:

```
GitHub Actions (every 12h) → Fetch + Compute → Export JSON → GitHub Pages (static)
User Request → Vercel Frontend → GitHub Pages (static JSON) → Instant response
```

**Benefits:**

1. **Instant loads.** JSON is pre-built and served from GitHub Pages CDN. No computation at request time.

2. **Free forever.** GitHub Actions (free for public repos), GitHub Pages (free), Vercel (free hobby tier). No payment info required.

3. **Simpler mental model.** Data updates on a schedule. Frontend is just a static site that fetches JSON. No server to manage.

4. **Resilient.** If an API is down during the scheduled run, you still have the previous data. Users aren't blocked by upstream failures.

5. **Scalable.** Static files scale infinitely. Whether 1 user or 10,000, GitHub Pages handles it.

**Trade-off:** Data is only as fresh as the last scheduled run (every 12 hours). For a macro liquidity tracker where most series update daily/weekly, this is perfectly fine.

### Key design principle

> **Do expensive work once, serve cheap results many times.**

If your data doesn't change on every request, don't compute it on every request. Pre-compute, cache aggressively, and serve static assets whenever possible.

---

## Deployment

### Static pipeline (GitHub Actions + GitHub Pages + static frontend)

For a free, low-maintenance setup, the app can publish precomputed JSON to a `gh-pages`
branch and serve a static frontend (Vercel or GitHub Pages) without any external storage.

> Quick sanity: the scheduled job runs every 12h and publishes to `gh-pages`; the frontend reads from `latest/` on GitHub Pages.

1) Set secrets in GitHub:
   - `FRED_API_KEY` (for fetching data)
   - `GITHUB_TOKEN` is provided automatically by GitHub Actions.

2) GitHub Actions (`.github/workflows/update-data.yml`) runs every 12h:
   - `python scripts/update_data.py` (fetch + indices + GLCI publication snapshot)
   - `python - <<'PY' ... compute_risk_metrics(save=True)` (Risk metrics)
   - `python - <<'PY' ... compute_backtest(save=True)` (Track record backtest)
   - `python scripts/export_to_json.py --output data/export/latest --snapshot` (API-shaped JSON)
   - Publishes `latest/`, a few daily snapshots, and the durable GLCI vintage ledger to `gh-pages` with recoverable commit history.

3) Frontend configuration:
   - Point to static JSON: `NEXT_PUBLIC_DATA_BASE_URL=https://<user>.github.io/<repo>/latest`
   - Local/dev API fallback still works via `NEXT_PUBLIC_API_URL`.

4) Artifacts structure (relative to the published root):
   - `latest/api/series/index.json`, `latest/api/series/{id}/index.json`, `latest/api/series/{id}/latest/index.json`
   - `latest/api/indices/index.json`, `latest/api/indices/{id}/index.json`
   - `latest/api/glci/index.json`, `latest/api/glci/latest/index.json`, `latest/api/glci/pillars/index.json`, `latest/api/glci/trust/index.json`, `latest/api/glci/freshness/index.json`, `latest/api/glci/regime-history/index.json`, `latest/api/glci/drivers/index.json`
   - `latest/api/fed/index.json`, `latest/api/crypto/index.json`
   - `latest/api/risk/index.json`, `latest/api/risk/{asset_id}/index.json`
   - `latest/api/backtest/track_record/index.json`
   - Snapshots mirror the same layout under `snapshots/YYYY-MM-DD/`.

### Local development (optional live backend)

For local development, you can still run the FastAPI server:

```bash
uvicorn src.api:app --reload --port 8000
```

Then set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `frontend/.env.local` to fetch from the live backend instead of static JSON.
