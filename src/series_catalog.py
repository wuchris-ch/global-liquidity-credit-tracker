"""Names and groups used wherever readers pick a series."""

GROUPS = {
    "Central banks": (
        "fed_net_liquidity_level", "fed_total_assets", "fed_treasury_general_account",
        "fed_reverse_repo", "fed_reserve_balances", "ecb_total_assets", "boj_total_assets",
        "pboc_total_assets",
    ),
    "Money and credit": (
        "us_m2", "eu_m3", "china_m2", "japan_m2", "us_bank_credit_total",
        "us_bank_loans_leases", "us_consumer_credit", "us_commercial_paper",
        "bis_credit_us", "bis_credit_eu", "bis_credit_cn", "bis_credit_jp", "us_gdp",
        "us_money_market_funds", "treasury_bill_share", "treasury_buybacks", "core_cpi",
        "unemployment_rate",
    ),
    "Rates and spreads": (
        "sofr", "fed_funds_rate", "euro_short_term_rate", "sofr_iorb_spread",
        "ice_bofa_us_high_yield_spread", "ice_bofa_us_ig_spread", "corporate_baa_spread",
        "corporate_aaa_spread", "cp_funding_spread", "real_yield_10y", "breakeven_10y",
        "term_premium_10y", "japan_10y",
    ),
    "Currencies and commodities": (
        "dollar_index", "fx_usdjpy", "oil_price", "copper_price",
    ),
    "Stocks, bonds and metals": (
        "sp500_price", "nasdaq100", "semis_price", "russell2000_price", "long_bond_price",
        "gold_price", "silver_price",
    ),
    "Crypto": (
        "bitcoin_price", "ethereum_price", "zcash_price", "ena_price", "monero_price",
        "dash_price", "aave_price", "lido_price", "stablecoin_supply",
        "usde_supply", "susde_yield", "zcash_shielded_supply",
    ),
}
_GROUP_OF = {series_id: group for group, ids in GROUPS.items() for series_id in ids}


def series_group(series_id: str) -> str:
    return _GROUP_OF.get(series_id, "Other")


def series_name(series_id: str, config: dict) -> str:
    return config.get("label") or config.get("description") or series_id
