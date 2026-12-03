"""sifti.geo: the shipped country boundaries, registering more, trimming,
and choropleth maps."""

import json

import pandas as pd
import pytest

from sifti import geo
from sifti.geo import (
    COUNTRY_KEY,
    MapLayer,
    featureidkey_of,
    filter_geojson,
    geojson,
    register_geojson,
)


@pytest.fixture
def registry():
    """Each test registering boundaries leaves the registry as it was."""
    sources, loaded = dict(geo._SOURCES), dict(geo._LOADED)
    yield
    geo._SOURCES.clear()
    geo._SOURCES.update(sources)
    geo._LOADED.clear()
    geo._LOADED.update(loaded)


def ids(data):
    features = data["features"]
    return [feature["properties"]["ISO3166-1-Alpha-3"] for feature in features]


def test_sifti_ships_natural_earths_countries():
    detailed, coarse = geojson("countries"), geojson("countries-coarse")
    assert len(detailed["features"]) == 240 and len(coarse["features"]) == 177
    assert len(set(ids(detailed))) == 240  # one feature per country
    assert set(ids(coarse)) <= set(ids(detailed))
    assert {"FRA", "NOR", "SGP", "MLT", "KOS"} <= set(ids(detailed))  # "-99"s fixed
    assert not {"SGP", "MLT"} & set(ids(coarse))  # small states: detailed only
    assert featureidkey_of("countries") == COUNTRY_KEY


def test_boundaries_are_trimmed_to_the_regions_a_map_shows():
    trimmed = geojson("countries", ["UKR", "POL", "XXX"])
    assert sorted(ids(trimmed)) == ["POL", "UKR"]  # unknown ids: nothing
    trimmed["features"].clear()  # the caller's to change
    assert len(geojson("countries", ["UKR"])["features"]) == 1
    data = {"type": "FeatureCollection", "features": [{"properties": {"k": 1}}]}
    assert filter_geojson(data, "k", ["1"])["features"] == data["features"]
    assert filter_geojson(data, "k", [2])["features"] == []


def test_apps_register_boundaries_of_their_own(tmp_path, registry):
    def collection(*names):
        return {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "properties": {"shapeID": name}} for name in names
            ],
        }

    single = tmp_path / "districts.geojson"
    single.write_text(json.dumps(collection("UA-30", "UA-46", "PL-MZ")))
    register_geojson("districts", single, featureidkey="properties.shapeID")
    assert featureidkey_of("districts") == "properties.shapeID"
    assert len(geojson("districts", ["UA-30"])["features"]) == 1
    folder = tmp_path / "by-country"
    folder.mkdir()
    (folder / "UKR.geojson").write_text(json.dumps(collection("UA-30", "UA-46")))
    (folder / "POL.geojson").write_text(json.dumps(collection("PL-MZ")))
    register_geojson("shards", folder, featureidkey="properties.shapeID")
    assert len(geojson("shards", shards=["UKR"])["features"]) == 2  # one file read
    assert ("shards", "POL") not in geo._LOADED
    assert len(geojson("shards")["features"]) == 3  # all files, without shards
    with pytest.raises(FileNotFoundError, match="no boundaries at"):
        register_geojson("nowhere", tmp_path / "missing.geojson")
    with pytest.raises(KeyError, match="no boundaries named 'oceans'"):
        geojson("oceans")


def test_sifti_scales_become_plotly_scales_blended_as_sifti_blends():
    from sifti.theme import CONFIDENCE_SCALE, color_at

    plotly_scale = geo._plotly_scale(CONFIDENCE_SCALE)
    assert plotly_scale[0] == [0.0, color_at(0, CONFIDENCE_SCALE)]
    assert plotly_scale[-1] == [1.0, color_at(1, CONFIDENCE_SCALE)]
    assert plotly_scale[10] == [0.5, color_at(0.5, CONFIDENCE_SCALE)]
    stretched = geo._plotly_scale([(10, "#000000"), (20, "#ffffff")])
    assert stretched[0][1] == "#000000" and stretched[-1][1] == "#ffffff"


def test_maps_draw_layers_with_their_own_scales():
    plotly = pytest.importorskip("plotly")
    if not hasattr(plotly, "__version__"):
        pytest.skip("needs the real Plotly")
    countries = pd.DataFrame({"iso": ["UKR", "POL", "DEU"], "mentions": [9, 4, 1]})
    figure = geo.choropleth_figure(
        [
            MapLayer(countries, "iso", "mentions", opacity=0.4),
            MapLayer(countries.head(1), "iso", "mentions", colorbar_title="Ukraine"),
        ],
        zoom=3,
    )
    lower, upper = figure.data
    assert lower.type == "choroplethmap" and len(lower.geojson["features"]) == 3
    assert len(upper.geojson["features"]) == 1  # trimmed to its own rows
    assert not lower.showscale and upper.showscale  # one color bar, on top
    assert figure.layout.map.style == "carto-positron" and figure.layout.map.zoom == 3
