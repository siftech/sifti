"""Choropleth maps: regions colored by a value, on a map that follows the
page's light or dark theme.

    from sifti.geo import ChoroplethMap, MapLayer

    ChoroplethMap(
        [MapLayer(frame, locations="country", color="mentions")],
        title="Mentions by country",
    )

sifti ships country boundaries from Natural Earth (public domain):
"countries" (1:50m, 240 countries, small states included) and
"countries-coarse" (1:110m, 177, for overviews), each keyed by ISO 3166-1
alpha-3 in "properties.ISO3166-1-Alpha-3". Apps register finer boundaries:

    register_geojson("districts", "data/geo/districts.geojson",
                     featureidkey="properties.shapeID")
    register_geojson("districts", "data/geo/districts/")  # one file per shard

Layers draw in order, each with its own color scale, so districts can sit
over their countries. Each layer's boundaries are trimmed to the locations it
shows, since the boundaries travel to the browser inside the figure.
"""

from __future__ import annotations

import copy
import json
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from ._optional import require

COUNTRY_KEY = "properties.ISO3166-1-Alpha-3"


@dataclass(frozen=True)
class _Source:
    path: Path | None  # None: one of sifti's own
    featureidkey: str
    packaged: str | None = None


_SOURCES: dict[str, _Source] = {
    "countries": _Source(None, COUNTRY_KEY, "countries.geojson"),
    "countries-coarse": _Source(None, COUNTRY_KEY, "countries-coarse.geojson"),
}
_LOADED: dict[tuple[str, str], dict[str, Any]] = {}
_LOADING = threading.Lock()


def register_geojson(
    name: str,
    source: str | Path,
    *,
    featureidkey: str = COUNTRY_KEY,
) -> None:
    """Offer boundaries under `name`, for the whole app: a GeoJSON file, or a
    folder of them, one per shard ("UKR.geojson": Ukraine's districts), read
    only as maps ask for them. featureidkey: where a feature's id is, as
    Plotly names it ("properties.shapeID"). Read on first use, then kept."""
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"no boundaries at {path}")
    _SOURCES[name] = _Source(path, featureidkey)
    with _LOADING:  # a source replaced: forget what was read from the old one
        for key in [key for key in _LOADED if key[0] == name]:
            del _LOADED[key]


def geojson(
    name: str,
    ids: Iterable[Any] | None = None,
    *,
    shards: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Registered boundaries, as GeoJSON: all of them, or (ids) only the
    features with those ids. For a folder, `shards` names the files to read
    (all, without it). The result is the caller's to change."""
    source = _source(name)
    if source.path is not None and source.path.is_dir():
        names = (
            sorted(shards)
            if shards is not None
            else sorted(p.stem for p in source.path.glob("*.geojson"))
        )
        features = [
            feature for shard in names for feature in _read(name, shard)["features"]
        ]
        data = {"type": "FeatureCollection", "features": features}
    else:
        data = _read(name, "")
    if ids is None:
        return copy.deepcopy(data)
    return filter_geojson(data, source.featureidkey.split(".")[-1], ids)


def filter_geojson(data: Mapping[str, Any], key: str, values: Iterable[Any]) -> dict:
    """GeoJSON with only the features whose property `key` is among `values`
    (a copy: the original is unchanged)."""
    wanted = {str(value) for value in values}
    return {
        **{field: value for field, value in data.items() if field != "features"},
        "features": [
            copy.deepcopy(feature)
            for feature in data["features"]
            if str(feature.get("properties", {}).get(key)) in wanted
        ],
    }


def featureidkey_of(name: str) -> str:
    """Where registered boundaries keep their features' ids."""
    return _source(name).featureidkey


def _source(name: str) -> _Source:
    try:
        return _SOURCES[name]
    except KeyError:
        known = ", ".join(_SOURCES)
        raise KeyError(f"no boundaries named {name!r} (have: {known})") from None


def _read(name: str, shard: str) -> dict[str, Any]:
    """One file of boundaries, read once per process."""
    key = (name, shard)
    with _LOADING:
        if key not in _LOADED:
            source = _source(name)
            if source.packaged:
                text = resources.files("sifti").joinpath("geodata", source.packaged)
                _LOADED[key] = json.loads(text.read_text(encoding="utf-8"))
            else:
                path = source.path / f"{shard}.geojson" if shard else source.path
                _LOADED[key] = json.loads(Path(path).read_text(encoding="utf-8"))
        return _LOADED[key]


# ------------------------------------------------------------------- maps


@dataclass(frozen=True)
class MapLayer:
    """One layer of a choropleth map: a frame's rows colored on boundaries.

    locations: the column holding each row's region id (matching the
    boundaries' featureidkey). color: the column of values. geojson: the
    boundaries' registered name (or GeoJSON itself, with featureidkey).
    shards: for boundaries in a folder, which files to read. scale: a sifti
    color scale (sifti.theme: DEFAULT_SCALE, ...). range_color: (low, high)
    for the scale. opacity: the fill's. showscale: the color bar (default:
    only on the top layer). hover_name: a column shown on hover.
    """

    frame: Any
    locations: str
    color: str
    geojson: Any = "countries"
    featureidkey: str | None = None
    shards: Sequence[str] | None = None
    scale: Any = None
    range_color: tuple[float, float] | None = None
    opacity: float = 0.7
    showscale: bool | None = None
    colorbar_title: str | None = None
    hover_name: str | None = None


def choropleth_figure(
    layers: Sequence[MapLayer],
    *,
    center: Mapping[str, float] | None = None,
    zoom: float | None = None,
    map_style: str | None = None,
    theme: Any = None,
) -> Any:
    """A Plotly figure of the layers, drawn in order (the last on top), each
    with its own color scale. map_style: Plotly's ("carto-positron", ...;
    default: light or dark as the theme is)."""
    go = require("plotly.graph_objects", extra="charts")
    from .theme import DEFAULT_SCALE, contrast_ratio, current_theme

    app = current_theme(theme).app
    dark = contrast_ratio(app.background, "#ffffff") > contrast_ratio(
        app.background,
        "#000000",
    )
    figure = go.Figure()
    for index, layer in enumerate(layers):
        if isinstance(layer.geojson, str):
            key = layer.featureidkey or featureidkey_of(layer.geojson)
            ids = layer.frame[layer.locations].dropna().unique()
            boundaries = geojson(layer.geojson, ids, shards=layer.shards)
        else:
            key = layer.featureidkey or COUNTRY_KEY
            ids = layer.frame[layer.locations].dropna().unique()
            boundaries = filter_geojson(layer.geojson, key.split(".")[-1], ids)
        on_top = index == len(layers) - 1
        trace: dict[str, Any] = {
            "geojson": boundaries,
            "featureidkey": key,
            "locations": layer.frame[layer.locations],
            "z": layer.frame[layer.color],
            "colorscale": _plotly_scale(layer.scale or DEFAULT_SCALE),
            "marker": {"opacity": layer.opacity, "line": {"width": 0.5}},
            "showscale": on_top if layer.showscale is None else layer.showscale,
            "colorbar": {"title": {"text": layer.colorbar_title or layer.color}},
        }
        if layer.range_color is not None:
            trace["zmin"], trace["zmax"] = layer.range_color
        if layer.hover_name is not None:
            trace["text"] = layer.frame[layer.hover_name]
        figure.add_trace(go.Choroplethmap(**trace))
    style = map_style or ("carto-darkmatter" if dark else "carto-positron")
    map_options: dict[str, Any] = {"style": style}
    if center is not None:
        map_options["center"] = dict(center)
    if zoom is not None:
        map_options["zoom"] = zoom
    figure.update_layout(
        map=map_options,
        margin={"l": 0, "r": 0, "t": 0, "b": 0, "pad": 4},
        autosize=True,
    )
    return figure


def ChoroplethMap(  # noqa: N802  (a component, named like one)
    layers: Sequence[MapLayer],
    *,
    center: Mapping[str, float] | None = None,
    zoom: float | None = None,
    map_style: str | None = None,
    theme: Any = None,
    **options: Any,
) -> Any:
    """A choropleth map on a page: the layers' figure (choropleth_figure),
    in a WebGraph panel. Other keyword arguments (title, description, h, w,
    papered, id, ...) reach WebGraph.

    Arguments: layers: the MapLayers, drawn in order, the last on top; center: where the
    map centers, {"lat": ..., "lon": ...} (default: Plotly's, the whole world); zoom:
    the map's zoom (default: Plotly's, the whole world); map_style: Plotly's map style
    ("carto-positron", ..., default: light or dark as the theme is).
    """
    from .dash import WebGraph

    figure = choropleth_figure(
        layers,
        center=center,
        zoom=zoom,
        map_style=map_style,
        theme=theme,
    )
    return WebGraph(figure, theme=theme, interactive=True, **options)


def _plotly_scale(scale: Any) -> list[list[Any]]:
    """A sifti color scale ((position, color) stops) as Plotly's."""
    from .theme import color_at

    stops = sorted(float(position) for position, _ in scale)
    if len(stops) == 1:
        color = color_at(stops[0], scale)
        return [[0.0, color], [1.0, color]]
    # Plotly blends in RGB; sample sifti's (OKLab) blend finely to keep it,
    # across whatever range the scale's stops span.
    low, high = stops[0], stops[-1]
    return [
        [step / 20, color_at(low + (high - low) * step / 20, scale)]
        for step in range(21)
    ]
