# Operations Runbook

How data gets to production, how to force a refresh, and how to verify what is
actually being served. For formulas and methodology see
[METHODOLOGY.md](METHODOLOGY.md) and
[MARKET_FLOWS.md](MARKET_FLOWS.md).

## How a change reaches the site

There are two independent deploy paths, and both must run for a data-affecting
change to appear:

1. **Code** (frontend and pipeline): merging to `main` triggers a Vercel deploy
   of the frontend. This does **not** recompute any data.
2. **Data**: the `update-data.yml` workflow fetches sources, recomputes all
   indices, and publishes a normal commit with static JSON to the `gh-pages` branch. It runs
   every 12 hours on a schedule, or on demand.

The practical consequence: after merging a PR that adds or changes a series,
the site keeps serving the previous JSON until the next pipeline run. Trigger
one manually:

```bash
gh workflow run update-data.yml
gh run watch        # or: gh run list --workflow=update-data.yml
```

## Caching: why the site can lag a publish by up to 10 minutes

GitHub Pages serves the JSON with `cache-control: max-age=600`, so both the
CDN edge and the visitor's browser may hold a pre-publish payload for up to
10 minutes. The frontend revalidates its cached copies on load
(`cache: "no-cache"` in `frontend/src/lib/api.ts`), but third-party curls and
the CDN itself still honor the TTL. To see the truly current payload, bust the
cache:

```bash
curl -s "https://wuchris-ch.github.io/global-liquidity-credit-tracker/latest/api/glci/index.json?cb=$(date +%s)" | head -c 400
```

## Endpoint layout

Static JSON lives under `latest/` on `gh-pages` and mirrors the API routes,
with one directory per endpoint containing `index.json`:

| Page | Endpoint |
|------|----------|
| Today, Macro (liquidity index) | `/api/glci/index.json`, `/api/glci/latest/index.json`, `/api/glci/pillars/index.json`, `/api/glci/trust/index.json`, `/api/glci/drivers/index.json`, `/api/glci/freshness/index.json` |
| The Fed | `/api/fed/index.json` |
| The Fed, money market charts | `/api/series/fed_net_liquidity_level/index.json` etc. |
| Markets, what is leading | `/api/flows/index.json` |
| Markets, what history says | `/api/backtest/track_record/index.json`, `/api/risk/index.json` |
| Macro (full picture) | `/api/macro/index.json` |
| Crypto | `/api/crypto/index.json` |
| Stress test, and the forward-looking parts of Today, The Fed and Markets | `/api/ahead/index.json` |
| Explore | `/api/series/index.json`, `/api/series/{id}/index.json` |

Note the backtest path: it is `/api/backtest/track_record/index.json`, not
`/api/backtest/index.json` (which 404s).

## Adding a new asset

1. `config/series.yml`: register the series. Crypto comes from Yahoo via
   `yfinance`, or from Coinbase via `coinbase`. FRED's Coinbase series filed many days
   from late 2024 to early 2026 one day early, so do not use them.
2. `src/indicators/risk_metrics.py`: add to `ASSET_CONFIG` (drives the risk
   dashboard and the Playbook backtest).
3. `src/indicators/flows.py`: add to `FLOW_DESTINATIONS` (drives Flows).
4. `scripts/update_data.py`: add to `asset_series`.
5. `src/series_catalog.py`: add to `GROUPS` so Explore lists it in the right place.
6. Optional prose: `frontend/src/lib/flows-brief.ts` (`PROSE_NAMES`).

The frontend renders asset lists dynamically, so no UI changes are needed.
After merging, run the data workflow (see above).

## Verifying a publish

```bash
# Offline checks against a local export
python scripts/smoke.py

# Live checks against the published gh-pages JSON
python scripts/smoke.py --live
```

### Backup sources and last good copies

A series can list `fallbacks` in `config/series.yml`. They are tried in order when
the primary source fails. If every route fails, the pipeline uses the last good
copy from `SOURCE_CACHE_DIR`, which the workflow keeps between runs with
`actions/cache`. A copy is used only while the next release is not overdue. The
Index page shows which inputs came from a backup or a saved copy.

The Fed, Crypto, Macro and forward-looking files are optional. If one cannot be computed, the workflow
republishes its last version. Losing a small coin-specific source, such as
ZecHub, drops only that section.

`/api/ahead/index.json` has five blocks (rates, liquidity, calendar, crowding,
stress). Each one is optional, and the site hides a block that is missing.
[`config/ahead.yml`](../config/ahead.yml) holds the parts no feed supplies. Update it when:

- the statistics agencies publish next year's CPI and jobs dates
- a one-off event is worth adding. Events drop off after their date.
- the Treasury announces new cash targets, about once a quarter. The press feed is
  read first, so this matters only if the announcement leaves the feed before a run.

The pipeline aborts before publishing if any production-critical series fails
to fetch, so a bad upstream day leaves the last good publish intact. Asset
prices (gold, crypto, ETFs) are best effort: a failed fetch skips that asset
and prints a warning in the run log instead of blocking the publish. The new
11-sector payload is stricter: complete adjusted prices, State Street fund
histories, and OCC activity summaries are required by the static export gate.
If any sector is missing or mislabeled, the workflow stops before publication
and retains the last good JSON.
All three configured GLCI pillars are also required. A pillar-model failure
aborts before save or publication; the pipeline never substitutes a partial,
reweighted composite.

`scripts/update_data.py` also computes the GLCI and appends its latest state to
`data/curated/indices/glci_vintages.parquet`. Snapshot identity includes both
the computation timestamp and signal date, so a later revision of the same
signal date is retained rather than replacing the earlier publication. The
workflow restores that ledger from `gh-pages/state/`, verifies its row count
against the prior trust payload, and refuses to publish if established state is
missing or regresses. The first publish is the only automatic bootstrap.

The inline bash in the workflows (including that restore step) is itself
syntax-checked offline by `tests/test_workflows.py`, so a YAML indentation
mistake in a `run:` block fails `make test` instead of the next scheduled run.

## When the pipeline fails

A failed run opens an issue titled "Data pipeline is failing", assigned to the
repository owner, naming the failed step and the last successful publish. Later
failures update the same issue, and the next successful run closes it.

GitHub disables a schedule after 60 days without repository activity.
Successful publishes count as activity, so this only happens after a long
outage. Fix the cause, then turn the schedule back on:

```bash
gh workflow enable update-data.yml
gh workflow run update-data.yml
```

Python comes from `uv`, which installs the version in `.python-version`. Do not
go back to an exact `actions/setup-python` pin: that build has to exist for
whatever image `ubuntu-latest` points at, and its absence on Ubuntu 26.04 is
what stopped publishing in October 2026.

## Things that will break production

- Deleting the `gh-pages` branch. It holds every published payload; the
  frontend reads it directly.
- Renaming endpoint directories without updating `frontend/src/lib/api.ts`.
- Removing a priority series from `config/series.yml` while
  `scripts/update_data.py` still lists it: the publish gate will fail every
  scheduled run until they agree.
