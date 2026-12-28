from pathlib import Path

import branca
import folium
import geopandas as gpd
import streamlit as st

from streamlit_folium import st_folium

st.set_page_config(
    page_title="streamlit-folium documentation: Dynamic Drill Down",
    page_icon=":mag:",
    layout="wide",
)

"# Dynamic Drill Down -- Click on a state"

st.subheader(
    "Use `bounds` and `feature_group_to_add` to go from states to counties to census "
    "tracts without re-rendering the map."
)


@st.cache_resource
def load_levels() -> list[gpd.GeoDataFrame]:
    regions = gpd.read_parquet(Path(__file__).parent / "us_income.parquet")
    return [level for _, level in regions.groupby("level")]


# The tabs come first on the page, but they need the function below
tabs = st.container()

"### How it works"
"Both tabs use this function. Copy it to your app, and change it as you like."

with st.echo():

    def drill_down(key, m, **options):
        """Show a drill-down on the map `m`. The options are passed to folium.GeoJson"""
        # One GeoDataFrame per level: states, counties and census tracts. Each region
        # has an "id", and the id of the region it belongs to as "parent".
        levels = load_levels()

        # The ids of the selected regions, for example ["06", "06037"] for California
        # and Los Angeles County. It is empty when all the states are shown.
        path = st.session_state.setdefault(f"{key}_path", [])
        # How many times the selection has changed
        moves = st.session_state.setdefault(f"{key}_moves", 0)

        def go_to(new_path):
            st.session_state[f"{key}_path"] = new_path
            st.session_state[f"{key}_moves"] += 1

        def on_click():
            clicked = st.session_state[key]["last_active_drawing"]
            if not clicked:
                return
            # The properties are the columns of the GeoDataFrame
            region = clicked["properties"]
            level = region["level"]
            # Ignore the last level, and regions that aren't in the current selection
            if level < len(levels) - 1 and region["parent"] in ["", *path]:
                go_to([*path[:level], region["id"]])

        # Follow the path to find the regions to show and the area to fly to. Without
        # a selection, show the contiguous states.
        regions = levels[0]
        south, west, north, east = 24.5, -124.8, 49.4, -66.9
        buttons = st.container(horizontal=True)
        buttons.button("Reset", key=f"{key}_reset", on_click=go_to, args=[[]])
        for i, region_id in enumerate(path, start=1):
            selected = regions[regions["id"] == region_id]
            west, south, east, north = selected.total_bounds.tolist()
            buttons.button(
                selected["name"].item(),
                key=f"{key}_level_{i}",
                on_click=go_to,
                args=[path[:i]],
            )
            regions = levels[i][levels[i]["parent"] == region_id]

        # The map must be the same on every rerun, otherwise it is re-rendered. That is
        # why the regions go in a feature group. With their own pane, they also stay
        # sharp while the map is flying.
        folium.map.CustomPane("regions", pointer_events=True).add_to(m)
        fg = folium.FeatureGroup(name="Regions")
        folium.GeoJson(regions, pane="regions", **options).add_to(fg)

        st_folium(
            m,
            key=key,
            feature_group_to_add=fg,
            # The map flies when the bounds change. This tiny shift makes them different
            # every time, so that "Reset" also works if the user has moved the map.
            bounds=[[south + moves * 1e-9, west], [north, east]],
            use_container_width=True,
            height=600,
            # Only rerun the app after a click, and not when the map moves. The count
            # makes it possible to click on the same region again.
            returned_objects=["last_active_drawing", "last_object_clicked_count"],
            on_change=on_click,
        )


# Only the open tab is run, because a map can't find its size in a hidden tab
default, customized = tabs.tabs(["Default", "Customized"], on_change="rerun")

default.write(
    "The basic version. Click on a state to see its counties, and on a county to see "
    "its census tracts."
)
customized.write(
    "An example of how to customize it. It uses the same function, but the map is dark, "
    "the colors show if the income is below or above the U.S. median, and the tooltip "
    "has labels. The other states also stay on the map, so you can go straight from "
    "one to another."
)

if default.open:
    with default, st.echo(code_location="below"):
        colormap = branca.colormap.linear.YlGnBu_09.scale(40_000, 160_000, max_labels=4)
        colormap.caption = "Median household income ($)"
        colormap.width = 300

        def style(feature):
            income = feature["properties"]["value"]
            return {
                "fillColor": colormap(income) if income else "lightgrey",
                "fillOpacity": 0.8,
                "color": "grey",
                "weight": 0.5,
            }

        m = folium.Map(tiles="Esri.WorldGrayCanvas")
        colormap.add_to(m)
        drill_down(
            "default",
            m,
            style_function=style,
            highlight_function=lambda _: {"weight": 2.5},
            tooltip=folium.GeoJsonTooltip(["name", "label", "note"], labels=False),
        )

if customized.open:
    with customized, st.echo(code_location="below"):
        # A dark map, with the regions in orange or blue if their income is below or
        # above the national median. The other states stay on the map, so that you can
        # go from one to another without going back.
        colormap = branca.colormap.LinearColormap(
            ["orange", "#444444", "deepskyblue"],
            index=[40_000, 80_734, 120_000],
            vmin=40_000,
            vmax=120_000,
            tick_labels=[40_000, 80_000],
            text_color="white",
            caption="Compared to the U.S. median ($)",
        )
        colormap.width = 300

        def dark_style(feature):
            income = feature["properties"]["value"]
            return {
                "fillColor": colormap(income) if income else "black",
                "fillOpacity": 0.7,
                "color": "black",
                "weight": 0.5,
            }

        m = folium.Map(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/"
            "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            attr="Tiles &copy; Esri",
        )
        colormap.add_to(m)
        folium.GeoJson(
            load_levels()[0],
            style_function=lambda _: {
                "fillColor": "#444444",
                "fillOpacity": 0.7,
                "color": "grey",
                "weight": 0.5,
            },
            highlight_function=lambda _: {"color": "white", "weight": 2},
        ).add_to(m)

        drill_down(
            "customized",
            m,
            style_function=dark_style,
            highlight_function=lambda _: {"color": "white", "weight": 2},
            tooltip=folium.GeoJsonTooltip(
                ["name", "label", "note"],
                aliases=["Region", "Income", "Comparison"],
            ),
        )

st.caption(
    "Source: U.S. Census Bureau, American Community Survey 5-year estimates, 2020-2024"
)
