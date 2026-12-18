from __future__ import annotations

import html
from typing import TYPE_CHECKING, Sequence

import branca
import folium
import streamlit as st
from branca.element import Element, Figure, MacroElement
from jinja2 import Template

import streamlit_folium

if TYPE_CHECKING:
    import geopandas as gpd

CSS = """
<style>
    .leaflet-container { font-family: "Source Sans Pro", system-ui, sans-serif; }
    .leaflet-interactive:focus { outline: none; }
    /* Overlap the tiles a bit, to hide the gaps at fractional zoom levels */
    .leaflet-container img.leaflet-tile {
        width: 256.5px !important; height: 256.5px !important;
        mix-blend-mode: normal !important;
    }
    .drill-down-legend, .leaflet-tooltip.drill-down-tooltip {
        background: white; border: none; border-radius: 8px; color: #1d2b3a;
        box-shadow: 0 2px 12px rgb(20 40 60 / 20%);
        font-family: "Source Sans Pro", system-ui, sans-serif;
    }
    .drill-down-legend {
        position: fixed; left: 12px; bottom: 12px; z-index: 1000; width: 200px;
        padding: 10px 14px; font-size: 12px;
    }
    .drill-down-legend i {
        display: block; height: 8px; margin: 6px 0 4px; border-radius: 4px;
    }
    .drill-down-legend span + span { float: right; }
    .leaflet-tooltip.drill-down-tooltip { padding: 10px 14px; }
    .leaflet-tooltip.drill-down-tooltip::before { display: none; }
    .drill-down-tooltip td { padding: 0; font-size: 12px; color: #6b7a89; }
    .drill-down-tooltip tr:nth-child(1) td {
        font-size: 15px; font-weight: 600; color: #1d2b3a;
    }
    .drill-down-tooltip tr:nth-child(3) td {
        padding-top: 6px; font-size: 22px; font-weight: 700; color: #1d2b3a;
    }
</style>
"""


class _ShowLevel(MacroElement):
    """Update the legend and fly to the bounds, without animation the first time

    Leaflet only redraws the shapes when it lands. Until then it stretches the ones it
    drew at the zoom level where it took off, so small regions would look blurry. That
    is why the new regions, which have their own pane, are drawn at the final zoom
    level before taking off.
    """

    _template = Template("""
        {% macro script(this, kwargs) %}
        // st_folium adds the new regions to the map right after running this
        // Number of resets: {{ this.resets }}
        queueMicrotask(() => {
            const legend = document.querySelector(".drill-down-legend");
            if (legend) legend.innerHTML = {{ this.legend | tojson }};
            const map = window.map;
            const bounds = {{ this.bounds | tojson }};
            const options = {padding: [20, 20], duration: 0.6};
            if (!map.drillDownReady) {
                map.fitBounds(bounds, {...options, animate: false});
                map.drillDownReady = true;
                return;
            }
            // Visit the destination and come back, all before the browser paints
            const center = map.getCenter();
            const zoom = map.getZoom();
            const layers = [];
            map.eachLayer((layer) => {
                if (layer instanceof L.Renderer || layer instanceof L.GridLayer) {
                    layers.push(layer);
                }
            });
            const isNew = (layer) => layer.options.pane === "drill-down";
            const pause = (layer) => map.off(layer.getEvents(), layer);
            const resume = (layer) => map.on(layer.getEvents(), layer);
            layers.filter((layer) => !isNew(layer)).forEach(pause);
            map.fitBounds(bounds, {...options, animate: false});
            layers.filter(isNew).forEach(pause);
            map.setView(center, zoom, {animate: false});
            layers.forEach(resume);
            map.flyToBounds(bounds, options);
        });
        {% endmacro %}
    """)

    def __init__(self, bounds: list[list[float]], legend: str, resets: int):
        super().__init__()
        # It makes the script different after a reset, so that it always runs again
        self.resets = resets
        self.bounds = bounds
        self.legend = legend


def st_drill_down(
    levels: Sequence[gpd.GeoDataFrame],
    value: str,
    *,
    key: str = "drill_down",
    id: str = "id",
    parent: str = "parent",
    name: str = "name",
    label: str | None = None,
    tooltip: Sequence[str] = (),
    title: str | None = None,
    root: str = "All",
    value_format: str = "{:,.0f}",
    colors: Sequence[str] = ("#ffffd9", "#41b6c4", "#081d58"),
    tiles: str | folium.TileLayer | None = "Esri.WorldGrayCanvas",
    bounds: Sequence[Sequence[float]] | None = None,
    height: int = 600,
) -> list[str]:
    """Display a choropleth map that zooms in to the regions you click on.

    Click on a region to see the regions inside of it, on a grey region to jump
    to it, or on the names above the map to go back. The reset button goes back to the
    initial view, also after panning or zooming. The map is never re-rendered.

    It requires geopandas, streamlit 1.48 or newer, and folium 0.15.1 or newer.

    Parameters
    ----------
    levels: list of GeoDataFrame
        One GeoDataFrame per level, from the largest regions to the smallest. For
        example states, counties and census tracts.
    value: str
        The column that sets the color. The scale adapts to the regions on the map.
    key: str
        A key that uniquely identifies this map.
    id: str
        The column that identifies a region. It must be unique within its level.
    parent: str
        The column with the id of the region above. It isn't used in the first level.
    name: str
        The column with the name of the region.
    label: str or None
        A column with text to show in the tooltip instead of the formatted value.
    tooltip: list of str
        More columns to add at the bottom of the tooltip.
    title: str or None
        The title of the legend. By default, the name of the value column.
    root: str
        The name of the whole map, used to go back to the first level.
    value_format: str
        The format of the values, for example "${:,.0f}".
    colors: list of str
        The colors of the scale, from the lowest value to the highest.
    tiles: str, folium.TileLayer or None
        The background map.
    bounds: list of list of float or None
        The initial view, as [[south, west], [north, east]]. By default, it shows all
        the regions. Use it if some of them are far away from the others.
    height: int
        The height of the map in pixels.

    Returns
    -------
    list of str
        The ids of the selected regions, from the first level down. It is empty if
        nothing is selected.
    """
    # The map needs latitudes and longitudes
    levels = [
        regions.to_crs("EPSG:4326")
        if regions.crs and regions.crs.is_projected
        else regions
        for regions in levels
    ]

    path_key, resets_key = f"{key}_path", f"{key}_resets"
    path: list[str] = st.session_state.setdefault(path_key, [])

    def children(level: int, region: str) -> gpd.GeoDataFrame:
        return levels[level][levels[level][parent] == region]

    def get_bounds(regions: gpd.GeoDataFrame) -> list[list[float]]:
        west, south, east, north = regions.total_bounds.tolist()
        return [[south, west], [north, east]]

    def layer(
        regions: gpd.GeoDataFrame,
        level: int,
        place: str,
        colormap: branca.colormap.ColorMap | None = None,
    ) -> folium.GeoJson:
        """The regions in color, or greyed out if there is no colormap"""
        # Short names, so that they can't clash with the columns of the data
        data = regions[[id, name, regions.geometry.name]].copy()
        data.columns = ["id", "name", data.geometry.name]
        data["level"], data["place"] = level, place
        fields = ["name", "place"]
        if colormap:
            data["value"] = regions[value]
            if label:
                labels = regions[label]
            else:
                labels = regions[value].map(value_format.format, na_action="ignore")
            data["label"] = labels.fillna("No data")
            fields.append("label")
            for i, column in enumerate(tooltip):
                data[f"tooltip_{i}"] = regions[column]
                fields.append(f"tooltip_{i}")

        def style(feature: dict) -> dict:
            number = feature["properties"].get("value")
            if colormap is None:
                fill, opacity = "#ececec", 1.0
            else:
                fill = "#d9d9d9" if number is None else colormap(number)
                opacity = 0.85
            return {
                "fillColor": fill,
                "fillOpacity": opacity,
                "color": "#8a9694" if colormap else "#bdbdbd",
                "weight": 0.8 if len(regions) < 500 else 0.4,
            }

        return folium.GeoJson(
            data.to_json(na="null", drop_id=True),
            style_function=style,
            highlight_function=lambda _: {"weight": 2.5, "color": "#222222"},
            tooltip=folium.GeoJsonTooltip(
                fields, labels=False, class_name="drill-down-tooltip"
            ),
            pane="drill-down" if colormap else "overlayPane",
        )

    def on_click() -> None:
        clicked = (st.session_state[key] or {}).get("last_active_drawing")
        if not clicked:
            return
        level, region = clicked["properties"]["level"], clicked["properties"]["id"]
        if level + 1 < len(levels) and len(children(level + 1, region)):
            # A grey region replaces the part of the path from its level on
            st.session_state[path_key] = [*path[:level], region]

    def go_back(level: int) -> None:
        st.session_state[path_key] = path[:level]

    def reset() -> None:
        st.session_state[path_key] = []
        st.session_state[resets_key] = st.session_state.get(resets_key, 0) + 1

    # The map only has the first level, greyed out, so it is the same on every rerun
    m = folium.Map(tiles=tiles, zoom_snap=0.25)
    figure = m.get_root()
    assert isinstance(figure, Figure)
    figure.header.add_child(Element(CSS))
    figure.html.add_child(Element('<div class="drill-down-legend"></div>'))
    folium.map.CustomPane("drill-down", z_index=450, pointer_events=True).add_to(m)
    layer(levels[0], 0, root).add_to(m)

    # Everything that depends on the selection is in a feature group
    fg = folium.FeatureGroup(name="Drill down")
    names = [root]
    shown = levels[0]
    if bounds is None:
        view = get_bounds(shown)
    else:
        view = [[float(degrees) for degrees in corner] for corner in bounds]
    for level, region in enumerate(path):
        selected = shown[shown[id] == region]
        if selected.empty:
            # The data has changed, and the region isn't there anymore
            path = st.session_state[path_key] = path[:level]
            break
        if level:
            layer(shown, level, ", ".join(names[:0:-1])).add_to(fg)
        names.append(str(selected[name].iloc[0]))
        view = get_bounds(selected)
        shown = children(level + 1, region)

    low, high = shown[value].min(), shown[value].max()
    legend = f"<b>{html.escape(title or value)}</b>"
    if shown[value].notna().any():
        colormap = branca.colormap.LinearColormap(
            list(colors), vmin=low, vmax=high if high > low else low + 1
        )
        legend += (
            f'<i style="background: linear-gradient(to right, {", ".join(colors)})"></i>'
            f"<span>{value_format.format(low)}</span>"
            f"<span>{value_format.format(high)}</span>"
        )
    else:
        colormap = branca.colormap.LinearColormap(list(colors))
    place = ", ".join(names[:0:-1]) or root
    layer(shown, len(path), place, colormap).add_to(fg)
    _ShowLevel(view, legend, st.session_state.get(resets_key, 0)).add_to(fg)

    with st.container(horizontal=True):
        with st.container(horizontal=True):
            for level, text in enumerate(names):
                st.button(
                    text,
                    key=f"{key}_level_{level}",
                    type="tertiary",
                    icon=":material/chevron_right:" if level else ":material/public:",
                    disabled=level == len(path),
                    on_click=go_back,
                    args=[level],
                )
        st.button(
            "Reset",
            key=f"{key}_reset",
            type="tertiary",
            icon=":material/restart_alt:",
            on_click=reset,
        )

    streamlit_folium.st_folium(
        m,
        key=key,
        height=height,
        use_container_width=True,
        feature_group_to_add=fg,
        # Only clicks rerun the app. The count changes on every click, even when the
        # same region is clicked twice.
        returned_objects=["last_active_drawing", "last_object_clicked_count"],
        on_change=on_click,
    )
    return path
