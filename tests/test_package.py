from textwrap import dedent

import pytest


def test_map():
    import folium

    from streamlit_folium import _get_map_string

    map = folium.Map()
    map.render()

    leaflet = _get_map_string(map)
    assert (
        dedent(
            """var map_div = L.map(
                "map_div",
                {
                    center: [0.0, 0.0],
                    crs: L.CRS.EPSG3857,"""
        )
        in leaflet
    )

    assert "var tile_layer_div_0 = L.tileLayer(" in leaflet

    assert ".addTo(map_div);" in leaflet


def test_layer_control():
    import folium

    from streamlit_folium import generate_leaflet_string

    map = folium.Map()
    folium.LayerControl().add_to(map)
    map.render()
    leaflet = generate_leaflet_string(map)
    assert "var tile_layer_div_0 = L.tileLayer(" in leaflet
    assert '"openstreetmap" : tile_layer_div_0,' in leaflet


def test_draw_support():
    import folium
    from folium.plugins import Draw

    from streamlit_folium import _get_map_string

    map = folium.Map()
    Draw(export=True).add_to(map)
    map.render()
    leaflet = _get_map_string(map)
    assert "map_div.on(L.Draw.Event.CREATED, function(e) {" in leaflet
    assert "drawnItems.addLayer(layer);" in leaflet

    assert (
        """map_div.on('draw:created', function(e) {
                drawnItems.addLayer(e.layer);
            });"""
        in leaflet
    )

    assert (
        """var draw_control_div_1 = new L.Control.Draw(
                options
            ).addTo( map_div );"""
        in leaflet
    )

    assert "alert" not in leaflet


def test_map_id():
    import folium

    from streamlit_folium import _get_map_string

    map = folium.Map()
    leaflet = _get_map_string(map)
    assert "var map_div = L.map(" in leaflet


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("tiles_2020", "tiles_2021"),
        ("maps/streets-v2/", "maps/satellite/"),
        ("station_1", "station_2"),
        ("T_850", "T_500"),
    ],
)
def test_key_differs_for_different_maps(first, second):
    from streamlit_folium import generate_js_hash

    js = 'L.tileLayer("https://example.com/{}/x.png")'
    assert generate_js_hash(js.format(first)) != generate_js_hash(js.format(second))


@pytest.mark.parametrize(
    "js",
    [
        "var html_{} = 1;",
        'L.tileLayer("https://earthengine.googleapis.com/v1/projects/'
        'earthengine-legacy/maps/{}-{}/tiles/{{z}}/{{x}}/{{y}}")',
    ],
    ids=["folium", "earth_engine"],
)
def test_key_ignores_generated_ids(js):
    from streamlit_folium import generate_js_hash

    first, second = js.format("0a" * 16, "1b" * 16), js.format("2c" * 16, "3d" * 16)
    assert first != second
    assert generate_js_hash(first) == generate_js_hash(second)


@pytest.mark.parametrize("uuid_len", [5, 8])
def test_key_ignores_styler_table_id(uuid_len):
    import folium
    import pandas as pd
    from pandas.io.formats.style import Styler

    from streamlit_folium import _get_map_string, generate_js_hash

    def key():
        table = Styler(pd.DataFrame({"a": [1]}), uuid_len=uuid_len).to_html()
        fmap = folium.Map()
        folium.Marker([0, 0], popup=folium.Popup(table)).add_to(fmap)
        return generate_js_hash(_get_map_string(fmap))

    assert key() == key()


def test_feature_group():
    import folium

    from streamlit_folium import _get_feature_group_string

    fg = folium.FeatureGroup()
    m = folium.Map()

    fg_str = _get_feature_group_string(fg, m)

    assert "var feature_group_feature_group_0 = L.featureGroup(" in fg_str
    assert ".addTo(map_div);" in fg_str


def test_dual_map():
    import folium.plugins

    from streamlit_folium import _get_map_string

    dual_map = folium.plugins.DualMap()
    dual_map.render()
    map_str = _get_map_string(dual_map)

    assert "var map_div = L.map(" in map_str
    assert "var map_div2 = L.map(" in map_str


@pytest.mark.parametrize("layer", ["timestamped_geojson_string", "topojson"])
def test_layer_without_bounds(monkeypatch, layer):
    import json

    import folium
    from folium.plugins import TimestampedGeoJson

    import streamlit_folium as sf

    monkeypatch.setattr(sf, "_component_func", lambda **kwargs: kwargs["default"])

    m = folium.Map()
    if layer == "topojson":
        # "transform" is optional in the TopoJSON specification
        topology = {
            "type": "Topology",
            "objects": {
                "data": {
                    "type": "GeometryCollection",
                    "geometries": [{"type": "Polygon", "arcs": [[0]]}],
                }
            },
            "arcs": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
        }
        folium.TopoJson(topology, "objects.data").add_to(m)
    else:
        data = {"type": "FeatureCollection", "features": []}
        TimestampedGeoJson(json.dumps(data)).add_to(m)

    assert sf.st_folium(m)["bounds"] == {
        "_southWest": {"lat": None, "lng": None},
        "_northEast": {"lat": None, "lng": None},
    }


def test_vector_grid():
    import folium
    from folium.plugins import VectorGridProtobuf

    from streamlit_folium import _get_map_string

    m = folium.Map()
    url = "https://free-{s}.tilehosting.com/data/v3/{z}/{x}/{y}.pbf?token={token}"
    VectorGridProtobuf(url, "test").add_to(m)
    leaflet = _get_map_string(m)
    assert "var vector_grid_protobuf_div_1 = L.vectorGrid.protobuf(" in leaflet


def test_center_default(monkeypatch):
    import folium
    from folium.plugins import DualMap

    import streamlit_folium as sf

    monkeypatch.setattr(sf, "_component_func", lambda **kwargs: kwargs["default"])

    m = folium.Map(location=[45, -122])
    assert sf.st_folium(m)["center"] == {"lat": 45, "lng": -122}
    assert sf.st_folium(m, returned_objects=["center"]) == {
        "center": {"lat": 45, "lng": -122}
    }
    assert sf.st_folium(DualMap())["center"] == {"lat": None, "lng": None}


def test_last_object_clicked_count_default():
    import folium

    import streamlit_folium as sf
    from streamlit_folium import st_folium

    original_component_func = sf._component_func
    captured: dict = {}

    def fake_component_func(**kwargs):
        captured.update(kwargs)
        return kwargs.get("default", {})

    try:
        sf._component_func = fake_component_func
        m = folium.Map(location=[0, 0], zoom_start=1)
        result = st_folium(m, returned_objects=["last_object_clicked_count"])
        assert result["last_object_clicked_count"] is None
        assert "last_object_clicked_count" in captured.get("default", {})
    finally:
        sf._component_func = original_component_func


def test_last_object_clicked_count_not_in_default_when_not_requested():
    import folium

    import streamlit_folium as sf
    from streamlit_folium import st_folium

    original_component_func = sf._component_func
    captured: dict = {}

    def fake_component_func(**kwargs):
        captured.update(kwargs)
        return kwargs.get("default", {})

    try:
        sf._component_func = fake_component_func
        m = folium.Map(location=[0, 0], zoom_start=1)
        result = st_folium(m, returned_objects=["last_object_clicked"])
        assert "last_object_clicked_count" not in result
    finally:
        sf._component_func = original_component_func


def test_geojson_fill_pattern():
    """A pattern used in a style function must survive as a variable reference.

    Folium can't put a live element into the JSON style map, so it substitutes
    the Jinja expression ``{{'<var name>'}}`` and leaves it for the enclosing
    render pass to resolve. We only render each script macro once, so without
    resolving it ourselves the expression reaches the browser verbatim and the
    whole GeoJson layer fails to draw.
    """
    import folium
    from folium.plugins.pattern import StripePattern

    from streamlit_folium import _get_map_string

    map = folium.Map()
    stripes = StripePattern(angle=-45)
    stripes.add_to(map)

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "square"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
                },
            }
        ],
    }
    folium.GeoJson(geojson, style_function=lambda _: {"fillPattern": stripes}).add_to(
        map
    )
    map.render()

    leaflet = _get_map_string(map)

    assert "var stripe_pattern_div_1 = new L.StripePattern(" in leaflet
    assert '"fillPattern": stripe_pattern_div_1' in leaflet
    assert "{{" not in leaflet


@pytest.mark.parametrize("dual", [False, True])
def test_same_map_object_twice(monkeypatch, dual):
    import folium
    import folium.plugins

    import streamlit_folium as sf

    calls = []
    monkeypatch.setattr(sf, "_component_func", lambda **kwargs: calls.append(kwargs))

    m = folium.plugins.DualMap() if dual else folium.Map()
    folium.Marker([0, 0]).add_to(m)
    feature_group = folium.FeatureGroup()
    folium.Marker([1, 1]).add_to(feature_group)
    layer_control = folium.LayerControl()

    for _ in range(3):
        sf.st_folium(m, feature_group_to_add=feature_group, layer_control=layer_control)

    first = calls[0]
    for later in calls[1:]:
        for name in ("key", "script", "header", "html", "feature_group"):
            assert later[name] == first[name], name
        assert later["layer_control"] == first["layer_control"]
