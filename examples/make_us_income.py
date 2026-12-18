"""Create pages/us_income.parquet, the data of the "dynamic drill down" page

The boundaries and the median household income (American Community Survey 5-year
estimates, 2020-2024) are published by the U.S. Census Bureau.

Run it with `uv run examples/make_us_income.py`. It downloads about 40 MB.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
import shapely

CENSUS = "https://www2.census.gov"
BOUNDARIES = CENSUS + "/geo/tiger/GENZ2024/shp/cb_2024_us_{}_5m.zip"
INCOME = (
    CENSUS + "/programs-surveys/acs/summary_file/2024/table-based-SF/data/"
    "5YRData/acsdt5y2024-b19013.dat"
)
TERRITORIES = ["60", "66", "69", "72", "78"]


def download(url: str) -> BytesIO:
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    return BytesIO(response.content)


def clean(xy: np.ndarray) -> np.ndarray:
    # 4 decimals are about 10 meters
    xy = xy.round(4)
    # Some islands of Alaska are on the other side of the date line. Keep them together.
    xy[:, 0] -= np.where(xy[:, 0] > 0, 360, 0)
    return xy


def format_income(income: float) -> str:
    if pd.isna(income):
        return "No data"
    # The Census Bureau doesn't publish exact values outside of this range
    if income > 250_000:
        return "$250,000+"
    return f"${income:,.0f}" if income >= 2_500 else "Under $2,500"


def compare(income: float, national: float) -> str:
    if pd.isna(income):
        return "No estimate available"
    percent = round((income / national - 1) * 100, 2)
    if percent == 0:
        return "Same as the U.S. median"
    arrow, word = ("▲", "above") if percent > 0 else ("▼", "below")
    over = "over " if income > 250_000 or income < 2_500 else ""
    return f"{arrow} {over}{abs(percent):.2f}% {word} the U.S. median"


def main() -> None:
    income = pd.read_csv(download(INCOME), sep="|", index_col="GEO_ID")["B19013_E001"]
    # Negative values mean that there is no estimate
    income = income.where(income >= 0)
    national = income["0100000US"]

    levels = []
    for level, level_name in enumerate(["state", "county", "tract"]):
        regions = gpd.read_file(download(BOUNDARIES.format(level_name)))
        regions = regions[~regions["STATEFP"].isin(TERRITORIES)]
        regions = regions.sort_values("GEOID")
        value = regions["GEOIDFQ"].map(income)
        if level_name == "state":
            # The states are always on the map, so keep them light
            regions["geometry"] = regions.simplify_coverage(0.002)
        levels.append(
            gpd.GeoDataFrame(
                {
                    "level": level,
                    # GEOIDs are nested: Los Angeles County is 06037, in California, 06
                    "id": regions["GEOID"],
                    "parent": regions["GEOID"].str[: [0, 2, 5][level]],
                    "name": regions["NAME" if level_name == "state" else "NAMELSAD"],
                    "label": value.map(format_income),
                    "note": value.map(lambda v: compare(v, national)),
                    "value": value.clip(2_500, 250_000),
                },
                geometry=shapely.transform(regions.geometry, clean),
                crs=regions.crs,
            )
        )

    pd.concat(levels).to_parquet(
        Path(__file__).parent / "pages" / "us_income.parquet",
        index=False,
        compression="brotli",
        compression_level=11,
    )


if __name__ == "__main__":
    main()
