import streamlit as st

st.set_page_config(
    page_title="streamlit-folium documentation: Dynamic Drill Down",
    page_icon=":mag:",
    layout="wide",
)

"# Dynamic Drill Down -- Click on a state"

st.subheader(
    "Use `st_drill_down` to go from states to counties to census tracts without "
    "re-rendering the map. Zoom out to find Alaska and Hawaii."
)

with st.echo(code_location="below"):
    from pathlib import Path

    import geopandas as gpd
    import streamlit as st

    from streamlit_folium import st_drill_down

    @st.cache_resource
    def load_levels():
        # One GeoDataFrame per level. Each region has an id, and the id of its parent.
        regions = gpd.read_parquet(Path(__file__).parent / "us_income.parquet")
        return [level for _, level in regions.groupby("level")]

    st_drill_down(
        load_levels(),
        value="value",
        label="label",
        tooltip=["note"],
        title="Median household income",
        value_format="${:,.0f}",
        root="United States",
        # Start with the contiguous states. Zoom out to see Alaska and Hawaii.
        bounds=[[24.5, -124.8], [49.4, -66.9]],
    )

st.caption(
    "Source: U.S. Census Bureau, American Community Survey 5-year estimates, 2020-2024"
)
