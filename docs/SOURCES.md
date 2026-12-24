# Data Sources

Every series the pipeline ingests, where it comes from, and how it is
accessed. Client implementations live in `src/data_sources/`; the series →
source mapping is [`config/series.yml`](../config/series.yml).

## Access summary

| Source | Client | Auth | Rate limits | Used for |
|--------|--------|------|-------------|----------|
| [FRED](https://fred.stlouisfed.org/docs/api/fred/) | `fred.py` (fredapi) | free API key (`FRED_API_KEY`) | 120 req/min | US macro, CB balance sheets, spreads, rates, S&P 500 |
| [BIS SDMX](https://stats.bis.org/api-doc/v1/) | `bis.py` | none | be polite | Credit to non-financial sector (quarterly) |
| [World Bank](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) | `worldbank.py` | none | none documented | Credit-to-GDP ratios (annual) |
| [NY Fed Markets API](https://markets.newyorkfed.org/static/docs/markets-api.html) | `nyfed.py` | none | none documented | SOFR, repo operations |
| [Yahoo Finance via yfinance](https://ranaroussi.github.io/yfinance/) | `yfinance_client.py` | none | unofficial; best-effort research use | Adjusted ETF and crypto prices |
| [Coinbase Exchange](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles) | `coinbase.py` | none | 300 candles a request | Ether price, backup for Bitcoin |
| Fed funds futures, Yahoo chart endpoint | `ahead.py` | none | unofficial | Expected path of the Fed's rate |
| [CFTC public reporting](https://publicreporting.cftc.gov/) | `ahead.py` | none | none documented | Futures positions of large funds |
| [Hyperliquid](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api) | `ahead.py` | none | none documented | Funding for Bitcoin, Zcash and Ethena |
| Release dates | `ahead.py`, `config/ahead.yml` | FRED key | none documented | FRED release calendar, BEA schedule, Fed meeting calendar, and the [OMB schedule for 2027](https://statspolicy.gov/assets/fcsm/files/docs/OMB_pfei_schedule_release_dates_cy2027.pdf) |
| [State Street Investment Management](https://www.ssga.com/us/en/intermediary/etfs/state-street-communication-services-select-sector-spdr-etf-xlc) | `state_street.py` | none | sponsor workbook availability | Select Sector SPDR NAV, shares outstanding, and net assets |
| [Federal Reserve](https://www.federalreserve.gov/feeds/feeds.htm) | `fed_policy.py` | none | none documented | News feeds and FOMC statements |
| [New York Fed operations](https://www.newyorkfed.org/markets/domestic-market-operations/monetary-policy-implementation/treasury-securities/treasury-securities-operational-details) | `fed_policy.py` | none | none documented | Bill purchase plan and results |
| [DefiLlama](https://defillama.com/docs/api) | `defillama.py` | none | free tier | Stablecoin and USDe supply, staked USDe yield, Ethena fees and revenue |
| [ECB Data Portal](https://data.ecb.europa.eu/help/api/overview) | `world_money.py` | none | none documented | Euro area M3 |
| [Bank of Japan time series](https://www.stat-search.boj.or.jp/index_en.html) | `world_money.py` | none | none documented | Japan M2 |
| [Eastmoney](https://data.eastmoney.com/cjsj/hbgyl.html) | `world_money.py` | none | unofficial | China M2, as released by the People's Bank of China |
| [BIS central bank assets](https://data.bis.org/topics/CBTA) | `world_money.py` | none | bulk file | People's Bank of China balance sheet |
| [Treasury Fiscal Data](https://fiscaldata.treasury.gov/api-documentation/) | `world_money.py`, `money_map.py`, `ahead.py` | none | none documented | Bill share, buybacks, federal debt, daily cash balance, debt limit |
| [Treasury borrowing estimates](https://home.treasury.gov/news/press-releases/sb0675) | `ahead.py`, `config/ahead.yml` | none | press feed | Cash balance targets |
| [ZecHub](https://github.com/ZecHub/zechub-wiki) | `zechub.py` | none | files on GitHub, MIT license | Shielded and total Zcash supply |
| [OCC Volume Query](https://marketdata.theocc.com/volume-query) | `occ.py` | none | public batch endpoint | Cleared sector ETF options activity |

## Series inventory

### Central bank balance sheets (FRED, liquidity pillar)

| Series ID | FRED ID | Frequency | Notes |
|-----------|---------|-----------|-------|
| `fed_total_assets` | WALCL | weekly | millions USD |
| `fed_treasury_general_account` | WDTGAL | weekly | millions USD, Wednesday level |
| `fed_reverse_repo` | RRPONTSYD | daily | **billions** USD, converted ×1000 in the net-liquidity formula |
| `fed_reserve_balances` | WRBWFRBL | weekly | millions USD |
| `ecb_total_assets` | ECBASSETSW | weekly | millions EUR |
| `boj_total_assets` | JPNASSETS | monthly | 100 million JPY; title, units, and frequency are contract-checked before use |
| `pboc_total_assets` | BIS WS_CBTA, China | monthly | billions CNY; about two months behind |
| `us_gdp` | GDP | quarterly | billions USD, annual rate; scales Fed purchases on the Fed page |
| `us_money_market_funds` | MMMFFAQ027S | quarterly | millions USD |

The "Where is the money going?" section also reads, without storing a series:
fund histories for SOXX, IBIT and ETHA (BlackRock product pages) and GLD (State
Street), federal debt held by the public (Treasury Fiscal Data, Debt to the
Penny), and company cash flow statements (Yahoo Finance, unofficial).

### Funding rates & stress (FRED)

| Series ID | FRED ID | Frequency |
|-----------|---------|-----------|
| `sofr` | SOFR | daily |
| `fed_funds_rate` | DFF | daily |
| `euro_short_term_rate` | ECBESTRVOLWGTTRMDMNRT | daily |
| `ted_spread` | TEDRATE | daily (discontinued in 2022; historical context only, not a live model component) |
| `ice_bofa_us_high_yield_spread` | BAMLH0A0HYM2 | daily |
| `ice_bofa_us_ig_spread` | BAMLC0A0CM | daily |
| `vix` | VIXCLS | daily |
| `nfci` | NFCI | weekly (also the backtest baseline classifier) |
| `treasury_3m` | DGS3MO | daily (risk-free rate for Sharpe ratios) |
| `treasury_2y` / `treasury_10y` | DGS2 / DGS10 | daily |

The live GLCI stress pillar uses the Baa and Aaa corporate spreads
(`corporate_baa_spread`, `corporate_aaa_spread`), financial commercial paper over
Treasury bills (`cp_funding_spread`) and VIX. The separate USD Credit Stress
composite uses HY OAS (weight 1.0) and IG OAS (weight 0.5); its API ID remains
`usd_funding_stress` for compatibility.

### Money & credit (FRED + BIS + World Bank)

| Series ID | Source ID | Frequency |
|-----------|-----------|-----------|
| `us_m2` | M2SL | monthly |
| `eu_m3` | ECB `BSI.M.U2.Y.V.M30.X.1.U2.2300.Z01.E` | monthly |
| `china_m2` | People's Bank of China release, read from Eastmoney | monthly |
| `japan_m2` | Bank of Japan `MD02` / `MAM1NAM2M2MO` | monthly |
| `treasury_bill_share` | Treasury Monthly Statement of the Public Debt, table 1 | monthly |
| `treasury_buybacks` | Treasury buyback operations, running total | weekly |
| `us_bank_credit_total` | TOTBKCR | weekly |
| `us_bank_loans_leases` | TOTLL | weekly |
| `us_consumer_credit` | TOTALSL | monthly |
| `us_commercial_paper` | COMPOUT | weekly |
| `bis_credit_us/eu/cn/jp` | `CRDQ{cc}APABIS` (FRED mirror of BIS `Q.{cc}.P.A.M.XDC.A`) | quarterly; enters 165 days after period end |
| `wb_credit_gdp_us/eu/cn/jp` | FS.AST.PRVT.GD.ZS (World Bank) | annual; Explorer/context only, not a predictive GLCI input |

### FX & inflation (FRED, normalization)

`fx_eurusd` (DEXUSEU), `fx_usdjpy` (DEXJPUS), `fx_gbpusd` (DEXUSUK),
`fx_usdcny` (DEXCHUS) — daily; `us_cpi` (CPIAUCSL), `eu_hicp`
(CP0000EZ19M086NEST), `jp_cpi` (JPNCPIALLMINMEI) — monthly.

### Macro page (FRED and Yahoo)

| Series ID | Source ID | Frequency |
|-----------|-----------|-----------|
| `dollar_index` | DTWEXBGS | daily |
| `real_yield_10y` / `breakeven_10y` | DFII10 / T10YIE | daily |
| `term_premium_10y` | THREEFYTP10 | daily |
| `japan_10y` | IRLTLT01JPM156N | monthly |
| `oil_price` | DCOILWTICO | daily |
| `copper_price` / `gold_futures` | HG=F / GC=F (Yahoo) | daily |
| `bond_volatility` | ^MOVE (Yahoo) | daily; used in the page, raw series not published |

### Fed outlook (FRED)

| Series ID | FRED ID | Frequency |
|-----------|---------|-----------|
| `core_cpi` | CPILFESL | monthly |
| `unemployment_rate` | UNRATE | monthly |
| `fed_rate_projection` | FEDTARMD | median of Fed officials' year-end projections |

### Asset prices (risk & track-record dashboards)

| Series ID | Source | Ticker/ID |
|-----------|--------|-----------|
| `sp500_price` | Yahoo, FRED as backup | ^GSPC, SP500 |
| `russell2000_price` | Yahoo | IWM |
| `gold_price` | Yahoo | GLD |
| `silver_price` | Yahoo | SLV |
| `bitcoin_price` | Yahoo, Coinbase as backup | BTC-USD |
| `ethereum_price` | Coinbase, Yahoo as backup | ETH-USD |
| `zcash_price` | Yahoo | ZEC-USD |
| `ena_price` | Yahoo | ENA-USD |
| `monero_price` / `dash_price` | Yahoo | XMR-USD, DASH-USD |
| `aave_price` / `lido_price` | Yahoo | AAVE-USD, LDO-USD |
| `long_bond_price` | Yahoo | TLT |

FRED's Coinbase series (CBBTCUSD, CBETHUSD) are not used. Against Coinbase and
Yahoo they filed about 312 of 355 matched days in 2025 one day early, along with
120 days in 2024 and 46 in 2026.

### Sector rotation and market-flow evidence

Sources in this section were checked on **2026-07-14**.

| Evidence | Primary source | Used fields | Limitation |
|----------|----------------|-------------|------------|
| Select Sector SPDR net issuance | State Street [NAV-history workbook](https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-xlc.xlsx) and [product page](https://www.ssga.com/us/en/intermediary/etfs/state-street-communication-services-select-sector-spdr-etf-xlc) | Date, NAV, shares outstanding, total net assets | Current sponsor workbook, not a point-in-time archive; covers one ETF family |
| Sector price rotation | [Yahoo Finance via yfinance](https://github.com/ranaroussi/yfinance) | Adjusted close for SPY and 11 sector ETFs | Unofficial source; complete cross-section is required and failures stop the score |
| Sector options activity | OCC [Volume Query](https://marketdata.theocc.com/volume-query) and [batch documentation](https://www.theocc.com/market-data/market-data-reports/other-market-data-info/batch-processing/volume-query-batch-processing) | Account-side call and put quantities by underlying and option root | Cleared activity only; no aggressor direction or open/close position |

State Street workbook URLs follow the same official ticker pattern as the XLC
example. They supply fund issuance inputs only. They are not used as a fallback
for price ranking because NAV histories are not dividend-adjusted total-return
series.

The `yfinance` project states that it is not affiliated with or vetted by
Yahoo, is intended for research and education, and directs users to Yahoo's
terms for rights to downloaded data. Its README describes the Yahoo Finance
API as intended for personal use. Treat the data as best-effort research input,
not as a licensed redistribution feed, and review usage rights before
commercial use or redistribution.

OCC reports contract activity, not a directional options-flow signal. Cboe's
licensed [Open-Close Volume Summary](https://datashop.cboe.com/cboe-options-open-close-volume-summary)
provides buy/sell and open/close classifications for Cboe exchanges, but its
page states that the dataset is proprietary, raw data is licensed for internal
use, and external distribution of derived data requires additional fees and
approval. This project does not ingest it.

Full definitions and source boundaries are in
[MARKET_FLOWS.md](MARKET_FLOWS.md).

## Failure handling

The scheduled pipeline **fails closed**: if any production-critical series
(the `priority_series` list in
[`scripts/update_data.py`](../scripts/update_data.py)) cannot be fetched, the
run aborts *before* exporting, so the previously published data stays live on
GitHub Pages rather than being replaced with gaps. Export completeness is
additionally enforced by `--require-production` in
[`scripts/export_to_json.py`](../scripts/export_to_json.py) and by the smoke
gate in the workflow.

Each dashboard page shows per-series freshness (`api/glci/freshness`);
sources that publish on a lag (BIS quarterly, World Bank annual) are expected
to show as older without being errors.
