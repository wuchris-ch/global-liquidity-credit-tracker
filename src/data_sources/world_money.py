"""Money supply and debt figures that FRED does not carry, from their publishers (no key)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd

from .base import BaseClient
from .http import retrying_session


ECB_URL = "https://data-api.ecb.europa.eu/service/data/BSI/M.U2.Y.V.M30.X.1.U2.2300.Z01.E"
BOJ_URL = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
# Republishes the People's Bank of China release, which has no download of its own.
EASTMONEY_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
BIS_BANKS_URL = "https://data.bis.org/static/bulk/WS_CBTA_csv_col.zip"
TREASURY_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"


class WorldMoneyClient(BaseClient):
    """Read one of a fixed set of official series, addressed by name.

    Monthly observations carry the first day of their month, as on FRED.
    """

    source_name = "world_money"

    def __init__(self, cache_path: Path | None = None) -> None:
        super().__init__(cache_path)
        self.session = retrying_session()
        self.session.headers["User-Agent"] = "Mozilla/5.0"
        self.readers = {
            "euro_m3": self._euro_m3,
            "japan_m2": self._japan_m2,
            "china_m2": self._china_m2,
            "pboc_assets": self._pboc_assets,
            "bill_share": self._bill_share,
            "buybacks": self._buybacks,
        }

    def get_series(
        self,
        series_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        if series_id not in self.readers:
            raise ValueError(f"Unknown world money series: {series_id}")
        series = self.readers[series_id]().dropna().sort_index()
        if series.empty:
            raise ValueError(f"No observations for {series_id}")
        series = series[start_date:end_date]
        return self._standardize_output(
            pd.DataFrame({"date": series.index, "value": series.to_numpy(dtype=float)}), series_id
        )

    def _get(self, url: str, **params):
        response = self.session.get(url, params=params, timeout=90)
        response.raise_for_status()
        return response

    def _euro_m3(self) -> pd.Series:
        """Millions of euros, seasonally adjusted."""
        frame = pd.read_csv(io.StringIO(self._get(ECB_URL, format="csvdata").text))
        return pd.Series(frame["OBS_VALUE"].to_numpy(), index=pd.to_datetime(frame["TIME_PERIOD"]))

    def _japan_m2(self) -> pd.Series:
        """Hundreds of millions of yen, average over the month."""
        result = self._get(
            BOJ_URL, format="json", lang="en", db="MD02", code="MAM1NAM2M2MO", startDate="200304"
        ).json()["RESULTSET"][0]["VALUES"]
        dates = pd.to_datetime([str(date) for date in result["SURVEY_DATES"]], format="%Y%m")
        return pd.Series(pd.to_numeric(pd.Series(result["VALUES"])).to_numpy(), index=dates)

    def _china_m2(self) -> pd.Series:
        """Hundreds of millions of yuan."""
        rows, page, pages = [], 1, 1
        while page <= pages:
            result = self._get(
                EASTMONEY_URL,
                columns="REPORT_DATE,BASIC_CURRENCY",
                sortColumns="REPORT_DATE",
                sortTypes=-1,
                pageSize=100,
                pageNumber=page,
                reportName="RPT_ECONOMY_CURRENCY_SUPPLY",
            ).json()["result"]
            rows += result["data"]
            pages = result["pages"]
            page += 1
        dates = pd.to_datetime([row["REPORT_DATE"][:10] for row in rows])
        return pd.Series([row["BASIC_CURRENCY"] for row in rows], index=dates, dtype=float)

    def _pboc_assets(self) -> pd.Series:
        """Billions of yuan, from the BIS table of central bank balance sheets."""
        archive = zipfile.ZipFile(io.BytesIO(self._get(BIS_BANKS_URL).content))
        frame = pd.read_csv(archive.open(archive.namelist()[0]), dtype=str)
        rows = frame[
            (frame["FREQ"] == "M")
            & (frame["REF_AREA"] == "CN")
            & (frame["UNIT_MEASURE"] == "XDC")
            & (frame["TRANSFORMATION"] == "B")
        ]
        if len(rows) != 1:
            raise ValueError(f"Expected one BIS series for China, found {len(rows)}")
        months = [name for name in frame.columns if len(name) == 7 and name[4] == "-" and name[5:].isdigit()]
        return pd.Series(pd.to_numeric(rows.iloc[0][months]).to_numpy(), index=pd.to_datetime(months))

    def _treasury(self, table: str, **params) -> pd.DataFrame:
        rows, page, pages = [], 1, 1
        while page <= pages:
            result = self._get(
                TREASURY_URL + table, **params, **{"page[size]": 5000, "page[number]": page}
            ).json()
            rows += result["data"]
            pages = result["meta"]["total-pages"]
            page += 1
        return pd.DataFrame(rows)

    def _bill_share(self) -> pd.Series:
        """Bills as a percent of marketable Treasury debt held by the public."""
        frame = self._treasury(
            "v1/debt/mspd/mspd_table_1",
            fields="record_date,security_type_desc,security_class_desc,debt_held_public_mil_amt",
            filter="record_date:gte:2003-01-01",
        )
        amount = pd.to_numeric(frame["debt_held_public_mil_amt"], errors="coerce")
        date = pd.to_datetime(frame["record_date"]).dt.to_period("M").dt.start_time
        named = lambda text: (  # noqa: E731
            frame["security_type_desc"].str.contains(text, case=False)
            | frame["security_class_desc"].str.contains(text, case=False)
        )
        bills = amount[frame["security_class_desc"].str.strip() == "Bills"].groupby(date).sum()
        return bills / amount[named("Total Marketable")].groupby(date).max() * 100

    def _buybacks(self) -> pd.Series:
        """Millions of dollars of its own debt the Treasury has bought back so far."""
        frame = self._treasury(
            "v1/accounting/od/buybacks_operations", fields="settlement_date,total_par_amt_accepted"
        )
        amount = pd.to_numeric(frame["total_par_amt_accepted"], errors="coerce") / 1e6
        settled = pd.to_datetime(frame["settlement_date"], errors="coerce")
        return amount.groupby(settled).sum().sort_index().cumsum()
