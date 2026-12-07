"""Cartography shared by the historical and prediction views."""
from pathlib import Path
import json

import altair as alt
import pandas as pd
import streamlit as st
from shapely.geometry import MultiPolygon, box, mapping, shape
from shapely.geometry.polygon import orient

NATIONAL = "Toda Bolivia"
SCORE_COLORS = ["#fee9b2", "#eeab51", "#c75b37", "#7e2549"]


def vega_geometry(area):
    # D3's spherical projection expects clockwise exterior rings.
    if area.geom_type == "MultiPolygon":
        area = MultiPolygon([orient(part, sign=-1) for part in area.geoms])
    elif area.geom_type == "Polygon":
        area = orient(area, sign=-1)
    return mapping(area)


@st.cache_data(show_spinner=False)
def load_boundaries(directory: Path):
    def features(level):
        path = directory / f"geoBoundaries-BOL-{level}.geojson"
        return json.loads(path.read_text(encoding="utf-8"))["features"]

    country = shape(features("ADM0")[0]["geometry"])
    departments = {item["properties"]["shapeName"]: shape(item["geometry"])
                   for item in features("ADM1")}
    return country, departments


@st.cache_data(show_spinner=False)
def map_geometry(grid_path: Path, boundary_path: Path, department: str):
    country, departments = load_boundaries(boundary_path)
    region = country if department == NATIONAL else departments[department].intersection(country)
    outlines = departments if department == NATIONAL else {department: region}
    borders = [
        {"type": "Feature", "geometry": vega_geometry(area.simplify(.012)), "properties": {"name": name}}
        for name, area in outlines.items()
    ]
    cells = {}
    for row in pd.read_csv(grid_path).itertuples(index=False):
        clipped = box(row.west, row.south, row.east, row.north).intersection(region)
        polygons = [clipped] if clipped.geom_type == "Polygon" else [
            part for part in getattr(clipped, "geoms", ()) if part.geom_type == "Polygon"
        ]
        if not polygons:
            continue
        for polygon in polygons:
            if polygon.area <= 0:
                continue
            cells.setdefault(row.cell_id, []).append(vega_geometry(polygon.simplify(.008)))
    return cells, borders


def cell_map(rows, geometry, value, label, *, scores=False):
    cells, borders = geometry
    records = [
        {"type": "Feature", "geometry": polygon,
         "properties": {"cell": row.cell_id, "value": float(getattr(row, value))}}
        for row in rows.itertuples(index=False)
        for polygon in cells.get(row.cell_id, ())
    ]
    scale = (alt.Scale(domain=[0, .33, .67, 1], range=SCORE_COLORS) if scores
             else alt.Scale(type="sqrt", scheme="yelloworangered"))
    chart = alt.Chart(alt.Data(values=records)).mark_geoshape(
        stroke="#463745", strokeWidth=.23,
    ).encode(
        color=alt.Color("properties.value:Q", title=label, scale=scale,
                        legend=alt.Legend(orient="bottom", format=".0%" if scores else ",.0f")),
        tooltip=[alt.Tooltip("properties.cell:N", title="Celda"),
                 alt.Tooltip("properties.value:Q", title=label, format=".1%" if scores else ",.0f")],
    )
    outline = alt.Chart(alt.Data(values=borders)).mark_geoshape(
        filled=False, stroke="#716778", strokeWidth=.95,
    )
    return (chart + outline).project(type="mercator").properties(height=430)
