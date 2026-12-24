# Methodology

Formal definitions of every computed quantity in the tracker, with pointers
to the implementing code. All computations live in `src/indicators/` and are
covered by the test suite in `tests/`.

## Notation

- `x_t` — value of a series at time *t* (weekly unless stated otherwise)
- `μ`, `σ` — mean and standard deviation over the stated window
- All z-scores use the sample standard deviation (ddof = 1, pandas default)

---

## 1. Fed Net Liquidity

**Code:** `_fetch_derived` in [`src/etl/fetcher.py`](../src/etl/fetcher.py), configured as `fed_net_liquidity_level` in [`config/series.yml`](../config/series.yml)

```
NetLiquidity_t = WALCL_t − WDTGAL_t − 1000 · RRPONTSYD_t
```

| Term | FRED ID | Unit |
|------|---------|------|
| Fed Total Assets | WALCL | millions USD, Wednesday level |
| Treasury General Account | WDTGAL | millions USD, Wednesday level |
| Overnight Reverse Repo | RRPONTSYD | **billions** USD (hence the ×1000), same Wednesday |

Every part is read on the Wednesday of the Fed's balance sheet. WTREGEN is a
weekly average, and subtracting it from a Wednesday level misstated net
liquidity by up to $216 billion. The index, the Fed page, the charts and the
`fed_net_liquidity` endpoint all use this one series. Asserted by
`test_fed_net_liquidity_unit_conversion`,
`test_every_page_shares_one_net_liquidity` and
`test_reverse_repo_is_read_on_the_balance_sheet_date`.

Because this is an identity, each change splits exactly into money the Fed
added or withdrew (bills, notes and bonds, mortgage securities, lending, other
assets) and cash that moved between the Treasury account, reverse repo and bank
reserves. [`src/indicators/fed_watch.py`](../src/indicators/fed_watch.py)
publishes that split over 1, 4, 13 and 52 weeks.

## 2. USD Credit Stress

**Code:** `_compute_zscore_average` in [`src/indicators/aggregator.py`](../src/indicators/aggregator.py)

Weighted average of rolling z-scores (252-day window, min 20 obs):

```
Stress_t = Σ_i w_i · z_i,t / Σ_i w_i
z_i,t   = (x_i,t − μ_i,[t−252,t]) / σ_i,[t−252,t]
```

Components: ICE BofA HY OAS (w=1) and ICE BofA IG OAS (w=0.5). The API ID
remains `usd_funding_stress` for compatibility. TED is discontinued and is
retained as historical source data only; it is not part of this live composite
or the GLCI stress pillar.

## 3. Global Liquidity & Credit Index (GLCI)

**Code:** [`src/indicators/glci.py`](../src/indicators/glci.py),
[`src/indicators/dynamic_factor.py`](../src/indicators/dynamic_factor.py),
[`src/indicators/factors.py`](../src/indicators/factors.py)

The GLCI is a tri-pillar latent-factor composite computed at weekly frequency.

| Pillar | Weight | Inputs |
|--------|--------|--------|
| Liquidity | 40% | Fed net liquidity, ECB assets, Bank of Japan assets, US M2 |
| Credit | 35% | US bank credit, bank loans, consumer credit, commercial paper, BIS private credit for the US, euro area, China and Japan |
| Stress, inverted | 25% | Baa and Aaa corporate spreads over the 10-year Treasury, financial commercial paper over Treasury bills, VIX |

FRED serves only three rolling years of the ICE BofA spreads, which had limited
the index to about 137 weeks. The Moody's spreads go back decades, so the index
now runs from December 2005. NFCI is left out because it is the benchmark in
the backtest. Policy rates are left out because they describe the price of
money rather than stress.

### 3.1 Pillar construction

For each pillar *p* ∈ {liquidity, credit, stress}:

1. **Feature matrix.** Each component series is resampled to weekly,
   transformed per the pillar config (z-score with 104-week window and/or
   52-week growth rate), and component-sign-adjusted so its expected loading
   is positive (every liquidity input enters with sign +1). A pillar-level economic sign is applied only
   after factor extraction.
2. **Factor extraction.** The production `method="auto"` path uses a
   one-factor, sign-constrained PCA model. The first principal component
   initializes the common score, then Ridge regression (`α = 0.1`) shrinks
   the loadings. Coefficient bounds enforce each input's configured economic
   direction. The factor and loadings are solved jointly until convergence. A
   component that moves against the fitted factor receives zero loading and is
   disclosed in `constraint_excluded_features`; it cannot silently reverse the
   pillar. Plain PCA and DFM remain explicit diagnostic options, but their
   output must pass the same post-fit loading audit.
3. **Orientation and scale.** Factor scores and loadings share one global
   orientation (factor up = oriented components up). After the three factors
   are restricted to their common history, each is standardized to mean zero
   and unit variance before the 40/35/25 weights are applied. This keeps
   estimator scale from changing the effective pillar weights. Asserted by
   `tests/test_dynamic_factor.py` sign-constraint tests.

BIS quarterly and World Bank annual periods are dated at period end. Inside the
feature matrix, every configured monthly, quarterly, or annual observation is
also normalized to its period end before it can reach a signal. This prevents
first-of-period source labels, including FRED monthly labels, from making an
end-of-period value appear early. It establishes the earliest possible
availability, not the source's actual historical release timestamp.

A configured `availability_lag_days` then moves an observation onto its release
clock. The lags are measured from FRED's release archive, for example 9 days for
bank credit, 38 for consumer credit and 165 for BIS credit. Annual World Bank
credit-to-GDP series remain available for context but are not GLCI inputs.
Critical FRED inputs may also declare a `source_contract`; a title, unit, or
frequency mismatch fails the fetch.
W-FRI labels are emitted only after the Friday period is complete. A pipeline
run on Friday uses the prior Friday; the new Friday becomes eligible on
Saturday, preventing a Thursday observation from acquiring a future close date.

### 3.2 Composite

```
GLCI_raw,t = Σ_p w_p · f_p,t        w = {liquidity: 0.40, credit: 0.35, stress: 0.25}
```

These are fixed policy weights, not weights calibrated or optimized against
asset returns. Requests for dynamic weight optimization are rejected rather
than silently ignored.

The stress factor enters **inverted** (pillar sign -1: higher stress lowers the
index). The composite is then normalized to mean 100, stdev
10:

```
GLCI_t = 100 + 10 · (GLCI_raw,t − μ) / σ
```

All three configured pillars are required. If any pillar cannot be computed,
the run fails before a partial or reweighted composite can be saved or
published.

Each fitted pillar must retain at least two distinct source series, may exclude
at most 50% of its fitted features through binding sign constraints, and may
assign at most 60% of absolute loading mass to one source series. The run fails
if any gate is breached. Metadata reports the exclusions, exclusion share, and
source-level loading shares.

### 3.3 Regime classification

A rolling z-score of the composite (104-week window) sets the label. A label
starts beyond one standard deviation and ends only once the reading falls back
inside half of one:

```
enter tight when z_t < −1, leave when z_t ≥ −0.5
enter loose when z_t > +1, leave when z_t ≤ +0.5
otherwise neutral
```

The wider exit stops the label from flipping on small moves. The median spell
lengthened from three weeks to eight.

Rows without a finite z-score, including the rolling-window burn-in, remain
unclassified rather than being treated as neutral observations.

The dashboard also reports 4-week momentum and a heuristic boundary-pressure
score based on distance to the nearest threshold and the z-score trend
(`compute_regime_probability` in
[`src/indicators/transforms.py`](../src/indicators/transforms.py)). Despite the
legacy field name `prob_regime_change`, this is not a calibrated probability.

### 3.4 Real-time history

**Code:** [`src/indicators/realtime.py`](../src/indicators/realtime.py),
[`src/etl/vintages.py`](../src/etl/vintages.py)

Each past reading is rebuilt from what was knowable on that Friday:

1. FRED's release archive (ALFRED) supplies the value of each input as published
   by that date, so later revisions are invisible.
2. Where the archive starts later than the series, which affects older ECB, Bank
   of Japan and BIS data, the usual publication delay is assumed. Against the
   true archive since September 2018 that assumption gives a 0.9994 correlation
   and the same label in 98.4% of weeks.
3. The factor model is refitted each week on earlier weeks only, after a
   104-week minimum.

Labels built this way match labels built with hindsight only 73% of the time,
which is why the backtest uses the real-time history.

[`src/indicators/drivers.py`](../src/indicators/drivers.py) splits each change in
the index exactly across its inputs. Any remainder comes from the weekly refit
and is published as `refit`.

Each scheduled computation also appends the published state to a snapshot
ledger, keyed by computation time and signal date. Records carry a
`model_version`, and only records from the current model are scored.

## 4. Risk by Regime

**Code:** [`src/indicators/risk_metrics.py`](../src/indicators/risk_metrics.py)

Daily asset returns `r_t = P_t / P_{t−1} − 1` are merged with the GLCI regime
(as-of backward join: each day gets the most recent weekly regime) and the
3-month T-bill rate (DGS3MO) as the risk-free rate. Let `N_a` be the asset's
observation clock: 252 for trading-day assets and 365 for calendar-daily crypto.
The annual T-bill rate is de-annualized by `N_a`.

For the full sample and for each regime bucket with > 20 observations:

```
Sharpe      = mean(r_t − rf_t) / std(r_t − rf_t) · √N_a
AnnReturn   = mean(r_t) · N_a · 100
AnnVol      = std(r_t) · √N_a · 100
MaxDrawdown = min_t (P_t − max_{s≤t} P_s) / max_{s≤t} P_s · 100
```

Rolling Sharpe uses one year on the same clock: 252 observations for
trading-day assets and 365 for crypto. Correlation with GLCI is computed on a
common W-FRI grid between weekly asset returns and weekly GLCI level changes,
with at least 20 aligned weeks; unavailable correlations remain null rather
than being reported as zero. The Sharpe calculation has an epsilon guard
(σ < 1e-12 → 0) so constant series do not produce astronomically large ratios
(`tests/test_risk_metrics.py::test_zero_volatility_returns_zero`).

Assets: S&P 500, Nasdaq 100, Semiconductors (SMH), small caps (IWM),
Gold (GLD), Silver (SLV), Bitcoin, Ethereum, Zcash, Ethena, long Treasuries (TLT).
Bitcoin, Zcash and Ethena come from Yahoo Finance and Ethereum from Coinbase.

## 5. Track Record backtest

**Code:** [`src/indicators/backtest.py`](../src/indicators/backtest.py)

Tests whether the GLCI regime has predictive value for forward returns,
against an NFCI-based classifier (inverted to match orientation) and the
unconditional base rate.

### 5.1 Production classifier

The backtest classifies the real-time GLCI history with the same **rolling
104-week window** used by the live index:

```
z_t = (x_t − μ_{[t−103,t]}) / σ_{[t−103,t]}
```

The first 19 observations are unclassified, and the first label is emitted at
20 observations, matching the production minimum. Conditional on a fixed GLCI
input series, changing later composite observations does not change earlier
classifications. NFCI retains an expanding 52-week classifier as an independent
baseline.

The GLCI history itself is point-in-time (section 3.4), so neither the readings
nor the labels use later information.

### 5.2 Forward returns and statistics

GLCI observations and asset prices are placed on a Friday weekly grid. Every
GLCI Friday must be present; missing index weeks fail the backtest rather than
being filled with synthetic carried values. A regime observed at week `t` is
entered on the next weekly bar, then held for horizons `h` in {4, 13, 26}
calendar weeks:

```
fwd_{t,h} = P_{t+1+h} / P_{t+1} - 1
```

The one-week execution lag prevents using the same weekly close both to form a
signal and to enter the hypothetical position.

Per asset × classifier × regime × horizon (min 20 observations):

- **median**, **p25/p75** of forward returns
- **hit rate** = share of positive forward returns
- **edge** = hit rate − unconditional base rate at the same horizon, over the
  same weeks for which that classifier emits a regime

### 5.3 Confidence intervals

Forward returns at overlapping horizons are strongly autocorrelated, so a
plain row bootstrap would understate uncertainty. CIs use a **paired moving
block bootstrap** (block size = horizon, 5,000 iterations, seeded RNG for
reproducibility):

1. Keep the full Friday row sequence between the first and last finite forward
   return. Internal missing-return and unclassified weeks remain in place.
2. Resample blocks of `h` contiguous calendar rows with replacement and
   concatenate them to the original sequence length.
3. Within each draw, compute the regime-subgroup median and hit rate. Compute
   the unconditional hit rate from the same sampled rows that have a finite
   label for that classifier, then compute the paired edge as subgroup hit
   rate minus unconditional hit rate.
4. Discard a cell's draw when it contains fewer than 20 finite subgroup
   observations. Report a CI only when at least 4,000 of 5,000 draws are
   finite, using their 2.5th and 97.5th percentiles.

This preserves weekly adjacency before regime filtering. The hit-rate CI is a
subgroup interval and the edge CI is a separate paired interval. These nominal
intervals are retained for estimation context, but are not used by the product
to declare support across a table containing many comparisons.

### 5.4 Multiple-testing control

For every cell with enough finite bootstrap draws, the sample standard
deviation of the paired edge draws is reported as the bootstrap standard error.
A two-sided normal approximation converts the point edge and that standard
error to a p-value. This approximation is disclosed in the payload rather than
presented as an exact finite-sample test.

All finite p-values across classifier x asset x regime x horizon form one
family. The Benjamini-Yekutieli procedure adjusts that complete family at a
10% false-discovery-rate threshold. It is deliberately conservative because
the horizons, regimes, assets, and classifiers are dependent. The product
calls an edge supported only when its adjusted q-value is at or below 0.10;
otherwise the result remains descriptive even when its nominal 95% interval
excludes zero.

A q-value is necessary but not sufficient for the product's supported label.
The historical input must be point-in-time, and the primary GLCI classifier
must have at least 260 classified weekly observations and at least 20
observations in each of tight, neutral, and loose. Until every policy check
passes, q-values remain visible but all directional claims are marked
descriptive. The five-year weekly floor is an explicit model-governance
minimum; it is not represented as proof that the sample contains a complete
liquidity or business cycle.

Implementation and deterministic null, effect, and multiplicity tests are in
[`src/indicators/backtest.py`](../src/indicators/backtest.py) and
[`tests/test_backtest.py`](../tests/test_backtest.py).

### 5.5 Shuffled-timing test

Regimes last months and prices trend for years, so a few long episodes can line
up by chance. For each asset and horizon the test slides the whole regime
history against returns, which keeps both patterns and breaks only their timing.
The p-value is the share of alignments whose loose-minus-tight gap is at least
as large as the real one. The same 10% Benjamini-Yekutieli control applies
across each family. This is the verdict shown on the site, and it is stricter
than the bootstrap intervals above.

Three families are tested separately: the index on ten assets, Fed liquidity
signals on six assets (`fed_watch.py`), and stablecoin and shielded Zcash growth
on crypto (`crypto.py`).

### 5.6 Observed live record

The backtest payload also contains a forward-only record sourced from the
append-only publication ledger. For each weekly signal date it selects the
earliest recorded `computed_at` vintage. Entry is the first complete W-FRI bar
whose date is strictly after that computation date; exit is exactly 4, 13, or
26 weekly bars later. No reconstructed pre-ledger signal is admitted.

Issued, matured, pending, and unavailable outcomes are reported separately.
The evidence unit is asset x horizon x published regime. Regime-conditioned
return summaries remain null until at least 20 outcomes mature in that exact
cell; all-signal counts are operational context, not evidence that the regime
classifier predicts returns. The clock is forward-safe because signals are
fixed before evaluated outcomes. Realized returns are still recomputed from
the current adjusted-price files, however, rather than read from an immutable
outcome ledger. The record therefore does not make source or outcome history
vintage-complete, and it begins with the introduction of the signal ledger
rather than backfilling simulated history.

## 6. Price leadership (liquidity-sensitive destinations)

**Code:** [`src/indicators/flows.py`](../src/indicators/flows.py)

Ranks liquidity-sensitive destinations by how unusual their trailing bid is
relative to their own history. All prices collapse to weekly Friday closes
(`resample("W-FRI").last()`), which puts crypto's seven-day calendar and
equities' five-day calendar on the same grid.

Per destination, with weekly closes `P_w`:

```
ret_kw   = P_w / P_{w−k} − 1                      for k ∈ {4, 13, 26}
flow_z   = (R_now − mean(R)) / std(R)
           where R = trailing 156 weeks of overlapping 13-week returns
corr_52w = corr(weekly returns, ΔGLCI) over the trailing 52 weeks
```

`flow_z` normalizes each asset against itself, so a volatile asset must rally
harder to score. It is a relative price-leadership measure, not evidence of
capital flows or simply a ranking of raw returns. A z-score is only emitted with ≥ 52 weeks of
13-week-return history; degenerate dispersion (σ < 1e-12) yields none.
Because consecutive 13-week windows overlap, the score is slow-moving by
construction and readings beyond ±2σ are rare.

The headline pair is bitcoin / SMH (crypto priced in the AI trade), indexed
to 100 at the start of a 156-week window. This is a **bid gauge built from
prices**, not flow-of-funds accounting (Z.1 data is quarterly and lagged);
the page discloses that limitation.

### 6.1 Where the money goes

**Code:** [`src/indicators/money_map.py`](../src/indicators/money_map.py),
[`src/data_sources/money_map.py`](../src/data_sources/money_map.py)

Prices cannot show where money went, because every share bought is also sold.
This section counts what does take in money, in dollars, for the last two
calendar years and the past 52 weeks.

- **Funds.** Daily change in shares outstanding times NAV, from BlackRock (SOXX,
  IBIT, ETHA) and State Street (GLD). Share splits are removed.
- **AI spending and borrowing.** Capital spending and net debt issuance of
  Microsoft, Alphabet, Amazon, Meta and Oracle. Years are fiscal years, by the
  calendar year they end in. The past year is each company's latest 12 months.
- **Government.** Change in federal debt held by the public.
- **Four signs.** AI spending rose, the chip fund took in money, crypto lost
  money, and Bitcoin fell in weeks when chip stocks beat the Nasdaq 100. The last
  is a regression of weekly Bitcoin returns on the Nasdaq 100 and on SMH minus
  the Nasdaq 100, and needs a t-statistic of −2 or lower.

A source that fails uses its last good copy, or drops only its own row.

Tests: `tests/test_money_map.py`, `tests/test_flows.py` (return arithmetic, z-score vs a manual
computation, weekly collapse of seven-day data, missing-series resilience).

## 7. Sector rotation, ETF net issuance, and options activity

**Code:** [`src/indicators/sector_rotation.py`](../src/indicators/sector_rotation.py),
[`src/data_sources/state_street.py`](../src/data_sources/state_street.py), and
[`src/data_sources/occ.py`](../src/data_sources/occ.py)

The sector feature deliberately separates three evidence layers. The rank is
price-only; State Street net issuance and OCC cleared options activity are
context and cannot change the ordering.

For sector adjusted close `P_i`, SPY adjusted close `P_m`, and horizon `h`:

```text
rs_i,h = ln(P_i,t / P_i,t-h) - ln(P_m,t / P_m,t-h)
relative_strength_i = 0.5 * rs_i,63 + 0.5 * rs_i,126
absolute_trend_i = ln(P_i,t / P_i,t-126) / (sigma_i,63 * sqrt(126))
price_score_i = 0.65 * percentile(relative_strength_i)
              + 0.35 * percentile(absolute_trend_i)
```

Complete adjusted-close histories for SPY and all 11 Select Sector SPDRs are
required. Missing or incomplete Yahoo Finance data fails the price computation
closed. Sponsor NAV is not substituted because it is not a dividend-adjusted
total-return series.

Daily Select Sector SPDR issuance uses sponsor-reported NAV and shares
outstanding, with explicit share-split factor `S`:

```text
issuance_usd_i,t = (shares_i,t - S_i,t * shares_i,t-1) * NAV_i,t
```

The output includes 5-session and 20-session sums and a robust 20-session
issuance z-score against the prior 252 observations. OCC call and put volumes
are labelled cleared activity. They do not expose aggressor side or open/close
position and therefore are not described as directional options flow.

Definitions, split handling, source links, limitations, and the research
survey are in [MARKET_FLOWS.md](MARKET_FLOWS.md). Research sources were checked
on 2026-07-14. The signal remains `descriptive_not_backtested`.

Tests: [`tests/test_sector_rotation.py`](../tests/test_sector_rotation.py)
(source parsing, split-adjusted issuance, robust z-score history, complete
ranking, and proof that fund and options context does not change the score).

---

## 8. The Fed page

**Code:** [`src/indicators/fed_watch.py`](../src/indicators/fed_watch.py),
[`src/data_sources/fed_policy.py`](../src/data_sources/fed_policy.py)

- **Purchases.** The New York Fed's published plan is split into reserve
  management purchases, which add money, and reinvestment, which replaces
  maturing securities. Unknown wording fails the parse instead of reading as
  zero.
- **Statement changes.** The latest two FOMC statements are compared sentence by
  sentence.
- **Repo pressure.** SOFR minus the rate the Fed pays on reserves, with its
  four-week average ranked against readings since 2021.
- **Sentences.** Every sentence is written by rules from the data.
- **Money printing and markets.** [`src/indicators/printing.py`](../src/indicators/printing.py)
  lists every Fed buying and runoff phase since 2008. Returns run from the first
  close after each announcement. The S&P 500's pace inside the large programs is
  compared with all other days, and with 10,000 random placements of periods of
  the same lengths. A second version leaves out the first six months of QE1 and
  Covid QE, which both began in a crash.
- **Is it a large program?** The last 13 weeks of holdings are checked against
  three marks that all four large programs shared. They added at least 1% of GDP
  a quarter, bought mostly bonds and mortgages, and ran with rates at 0.5% or
  lower.

## 9. The Crypto page

**Code:** [`src/indicators/crypto.py`](../src/indicators/crypto.py)

- **Bitcoin share.** Weekly beta is estimated on the year before the latest 13
  weeks, then applied to Bitcoin's move over those weeks. The rest is the coin's
  own move.
- **Shielded Zcash.** Coins in private addresses, as a share of all coins on the
  same day.
- **Ethena.** USDe supply, 30-day staked yield against 3-month Treasury bills,
  30-day protocol fees, and the part Ethena keeps.
- **Ethena is not tested** until it has 260 weeks of prices.

**What drives a coin** ([`src/indicators/coin_drivers.py`](../src/indicators/coin_drivers.py)).

- **Trend check.** A coin is up when its last full daily close is above the close
  28 days earlier. The record holds the coin while it is up and cash otherwise,
  trades at the next day's close and pays 0.13% a trade. A separate live record
  starts on December 24, 2026, the day the rule was published.
- **What moves it.** Adjusted R² of weekly log returns over 104 weeks, adding
  Bitcoin, Ether, similar coins (Monero and Dash, or Aave and Lido), then the
  dollar, oil, the 10-year real yield, breakeven inflation and the Baa spread.
  Each layer gets what it adds to the ones before. The rest is the coin's own.
- **ENA buybacks.** The steps come from the
  [September 2026 governance vote](https://gov.ethenafoundation.com/t/ethena-s-july-september-2026-governance-update/857).
  Growth in USDe over the next 28 days is grouped by the 7-day average staked USDe
  yield less the 3-month bill rate. In separate 28-day blocks the two have a
  correlation of 0.53 (34 blocks).
- **Dropped ideas.** Scores are fixed results of tests run on December 24, 2026
  on Binance perpetual futures, including delisted ones, after fees, slippage and
  funding. They are stored in `frontend/src/lib/driver-study.json`.

Tests: `tests/test_coin_drivers.py`.

## 10. The Macro page

**Code:** [`src/indicators/macro_picture.py`](../src/indicators/macro_picture.py),
[`src/data_sources/world_money.py`](../src/data_sources/world_money.py)

**World money** is US M2, euro area M3, China M2 and Japan M2 in dollars. It is
shown twice, at each week's exchange rates and with today's rates applied to
every week. The gap between the two is the effect of the dollar. The share of
quarterly swings caused by exchange rates is one minus the ratio of the two
variances of 13-week log changes since 2015.

**Links.** Each of 28 factors is measured by its 13-week change on a Friday grid,
in logs for amounts and prices and in its own units for yields, spreads, shares
and Fed balances. It is correlated with the asset's log change over the same 13
weeks, since 2015 and over the past 104 weeks.

A link is *lasting* when both hold:

- the sign matches in at least three quarters of separate two-year blocks, with
  at least three blocks of 26 weeks or more
- the slope's t-statistic is above 2, using Newey-West errors with 26 lags

A factor with a lasting link *helps* or *hurts* by the sign of the link times its
latest 13-week change. Moves under a quarter of the factor's standard deviation
count as little change. With 28 factors and 8 assets some links will pass by
chance, so a single borderline link says little.

**Weekly moves explained** is the adjusted R² of weekly log returns on weekly
changes in the dollar, the 10-year real yield, breakeven inflation, the Baa
spread and oil.

**World money and Bitcoin.** The reading is world money in dollars, using only
figures published by that Friday, above or below its level 13 weeks earlier. The
yearly record trades at the following Friday's close and pays 0.13% a trade. The
gap in later returns comes mostly from 2018 and 2022. Without those two years
Bitcoin's median 13-week return after a shrinking reading was about +2%, against
about −5% with them. At fixed exchange rates the link disappears.

A source that fails uses its last good copy. If that is too old, only the rows
that need it are dropped.

Tests: `tests/test_macro_picture.py`.

## 11. Looking ahead

**Code:** [`src/indicators/ahead.py`](../src/indicators/ahead.py),
[`src/data_sources/ahead.py`](../src/data_sources/ahead.py),
[`config/ahead.yml`](../config/ahead.yml)

**Expected Fed rate.** A Fed funds future settles on the average rate over its
month, so 100 minus the price is the expected average. The rate after each meeting
comes from the following month's contract. When another meeting falls early in that
month, the meeting month is split into the days before and after the decision. The chance of a move is the expected change divided by a quarter
point. The peak is the highest monthly average on the curve, dated by the meeting
that gets there. Since 2000 the one-year Treasury has missed the average funds rate
over the following year by 0.37 points on average.

**Liquidity path.** Net liquidity is moved one for one against the Treasury's
announced cash targets, starting from its latest daily balance and the latest
reverse repo, plus reserve management purchases at their current pace. In the 11
quarters since 2022 without a debt limit standoff the balance ended within $43
billion of target. The debt limit date divides the remaining room by the past
year's borrowing pace.

**Calendar.** Each event's average absolute daily move since 2021 is divided by the
average on weekdays with no listed event.

**Crowding.** Net futures positions as a share of open interest, ranked against the
past 156 weeks. Fading funds at extremes, and following asset managers, were tested
over 4 and 13 weeks on 14 markets since 2006. No version had a t-statistic above 2
in both halves, so the page shows positions as context.

**Monthly ranges.** Four-week log moves since each asset began are divided by the
volatility at the time (40-day half-life). The 10th, 90th and 5th percentiles of
those ratios are multiplied by today's volatility. Each year since 2020 is checked
with percentiles from earlier years only.

**Stress test.** Portfolio risk uses each asset's bad month and two years of weekly
correlations. Past shocks apply what each asset did over fixed dates. Coins that
did not exist yet use their two-year beta to Bitcoin and are marked. The number of
separate bets is the squared sum of the individual risks over the portfolio
variance. Amounts stay in the browser's storage.

**Tested and left out.** Sorting months by whether growth and inflation were rising
or falling did no better than shuffled months for the S&P 500, the Nasdaq, long
Treasuries, gold, Bitcoin or chip stocks (p-values from 0.41 to 0.99).

Tests: `tests/test_ahead.py`, `tests/test_coinbase.py`.

## Verification

```bash
make test    # 280+ unit tests over every formula above (offline)
make smoke   # config + numerics + artifact validation (offline)
make smoke-live  # additionally validates the published JSON endpoints
```
