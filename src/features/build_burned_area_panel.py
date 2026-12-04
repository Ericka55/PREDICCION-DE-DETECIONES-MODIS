"""Combine annual GEE exports into a monthly MapBiomas/CHIRPS modeling panel.

Blank MapBiomas values remain missing. They are not silently converted to a
no-fire label because the source raster's mask/observation semantics must first
be established for every cell and month.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from shapely.geometry import box, shape


ROOT = Path(__file__).resolve().parents[2]
GRID_PATH = ROOT / "data_processed/integrated/sources/power_grid_cells.csv"
ADM1_PATH = ROOT / "data_processed/integrated/sources/boundaries/geoBoundaries-BOL-ADM1.geojson"
EXPORT_DIR = ROOT / "DATASET/mapbiomas_fire_bolivia"
OUT_DIR = ROOT / "data_processed/modeling"
MONTHS = range(1, 13)


def load_department_geometries() -> list[tuple[str, object]]:
    document = json.loads(ADM1_PATH.read_text(encoding="utf-8"))
    geometries = []
    for feature in document["features"]:
        properties = feature.get("properties", {})
        name = properties.get("shapeName") or properties.get("shapeName_1") or "Sin nombre"
        geometries.append((str(name), shape(feature["geometry"])))
    if len(geometries) != 9:
        raise ValueError(f"Se esperaban 9 departamentos ADM1; se encontraron {len(geometries)}.")
    return geometries


def department_for_cell(row: pd.Series, departments: list[tuple[str, object]]) -> str:
    cell_geometry = box(row.west, row.south, row.east, row.north)
    overlaps = [(name, cell_geometry.intersection(geometry).area) for name, geometry in departments]
    name, area = max(overlaps, key=lambda item: item[1])
    if area <= 0:
        raise ValueError(f"La celda {row.cell_id} no intersecta ningún departamento ADM1.")
    return name


def read_year(year: int, grid: pd.DataFrame) -> pd.DataFrame:
    map_path = EXPORT_DIR / f"mapbiomas_burned_area_cells_{year}.csv"
    rain_path = EXPORT_DIR / f"chirps_precipitation_cells_{year}.csv"
    missing = [str(path) for path in (map_path, rain_path) if not path.exists()]
    if missing:
        raise FileNotFoundError(
            f"Faltan exportaciones del año {year}: " + ", ".join(missing)
        )

    burned = pd.read_csv(map_path)
    rain = pd.read_csv(rain_path)
    map_columns = [f"burned_area_m2_{month:02d}" for month in MONTHS]
    rain_columns = [f"precipitation_mm_{month:02d}" for month in MONTHS]
    for path, frame, required in (
        (map_path, burned, ["cell_id", "year", *map_columns]),
        (rain_path, rain, ["cell_id", "year", *rain_columns]),
    ):
        absent = sorted(set(required) - set(frame.columns))
        if absent:
            raise ValueError(f"{path.name}: faltan columnas {absent}")
        if frame.cell_id.duplicated().any():
            raise ValueError(f"{path.name}: hay cell_id duplicados.")
        if set(frame.cell_id) != set(grid.cell_id):
            absent_cells = sorted(set(grid.cell_id) - set(frame.cell_id))
            extra_cells = sorted(set(frame.cell_id) - set(grid.cell_id))
            raise ValueError(
                f"{path.name}: cobertura de celdas incorrecta; faltan {len(absent_cells)}, "
                f"sobran {len(extra_cells)}."
            )
        if not pd.to_numeric(frame.year, errors="coerce").eq(year).all():
            raise ValueError(f"{path.name}: el año exportado no coincide con {year}.")

    burned = burned[["cell_id", *map_columns]].melt(
        id_vars="cell_id", var_name="month_column", value_name="burned_area_m2"
    )
    burned["month"] = burned.month_column.str[-2:].astype(int)
    burned["burned_area_ha"] = pd.to_numeric(burned.burned_area_m2, errors="coerce") / 10_000
    burned = burned.drop(columns="month_column")

    rain = rain[["cell_id", *rain_columns]].melt(
        id_vars="cell_id", var_name="month_column", value_name="precipitation_mm"
    )
    rain["month"] = rain.month_column.str[-2:].astype(int)
    rain["precipitation_mm"] = pd.to_numeric(rain.precipitation_mm, errors="coerce")
    rain = rain.drop(columns="month_column")

    frame = burned.merge(rain, on=["cell_id", "month"], validate="one_to_one")
    frame["year"] = year
    return frame


def compare_2025_pilot(panel: pd.DataFrame) -> dict[str, object] | None:
    pilot_dir = ROOT / "DATASET/validation_exports"
    map_path = pilot_dir / "mapbiomas_test_lat15_lon16_2025_8.csv"
    rain_path = pilot_dir / "chirps_test_lat15_lon16_2025_8.csv"
    if not (map_path.exists() and rain_path.exists()):
        return None
    map_pilot = pd.read_csv(map_path).iloc[0]
    rain_pilot = pd.read_csv(rain_path).iloc[0]
    actual = panel.loc[
        panel.cell_id.eq("lat15_lon16") & panel.year.eq(2025) & panel.month.eq(8)
    ]
    if len(actual) != 1:
        raise ValueError("No se puede contrastar el piloto: falta la fila lat15_lon16, agosto 2025.")
    row = actual.iloc[0]
    map_delta = abs(float(row.burned_area_ha) - float(map_pilot.burned_area_ha)) if pd.notna(row.burned_area_ha) else None
    rain_delta = abs(float(row.precipitation_mm) - float(rain_pilot.mean_gridcell_precipitation_mm)) if pd.notna(row.precipitation_mm) else None
    result = {
        "cell_id": "lat15_lon16",
        "year": 2025,
        "month": 8,
        "mapbiomas_abs_difference_ha": map_delta,
        "chirps_abs_difference_mm": rain_delta,
        "passed_tolerance": bool(map_delta is not None and rain_delta is not None and map_delta <= 0.01 and rain_delta <= 0.01),
    }
    if not result["passed_tolerance"]:
        raise ValueError(
            "La exportación anual no coincide con el CSV piloto de agosto 2025 "
            f"(MapBiomas Δha={map_delta}, CHIRPS Δmm={rain_delta})."
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-year", type=int, default=1995)
    parser.add_argument("--last-year", type=int, default=2025)
    args = parser.parse_args()
    if args.first_year < 1995 or args.last_year > 2025 or args.first_year > args.last_year:
        raise ValueError("El periodo debe estar dentro de 1995–2025 y first-year <= last-year.")

    grid = pd.read_csv(GRID_PATH)
    required_grid = {"cell_id", "latitude", "longitude", "south", "north", "west", "east"}
    absent_grid = sorted(required_grid - set(grid.columns))
    if absent_grid:
        raise ValueError(f"La cuadrícula no contiene las columnas {absent_grid}.")
    if grid.cell_id.duplicated().any() or len(grid) != 353:
        raise ValueError(f"Se esperaban 353 cell_id únicos; encontrados {grid.cell_id.nunique()}.")

    yearly = [read_year(year, grid) for year in range(args.first_year, args.last_year + 1)]
    panel = pd.concat(yearly, ignore_index=True)
    panel = panel.merge(grid[["cell_id", "latitude", "longitude"]], on="cell_id", validate="many_to_one")
    departments = load_department_geometries()
    department_lookup = {
        row.cell_id: department_for_cell(row, departments)
        for row in grid.itertuples(index=False)
    }
    panel["department"] = panel.cell_id.map(department_lookup)
    panel["month_start"] = pd.to_datetime(
        panel.year.astype(str) + "-" + panel.month.astype(str).str.zfill(2) + "-01"
    )
    panel = panel.sort_values(["cell_id", "month_start"]).reset_index(drop=True)

    grouped = panel.groupby("cell_id", sort=False)
    panel["burned_area_ha_previous_month"] = grouped.burned_area_ha.shift(1)
    panel["burned_area_ha_previous_year_same_month"] = grouped.burned_area_ha.shift(12)
    panel["precipitation_mm_previous_month"] = grouped.precipitation_mm.shift(1)
    panel["precipitation_mm_previous_3_months"] = grouped.precipitation_mm.transform(
        lambda values: values.shift(1).rolling(3, min_periods=3).sum()
    )
    # Forecast label is created only where next month's MapBiomas value exists.
    panel["target_burned_area_ha_next_month"] = grouped.burned_area_ha.shift(-1)
    panel["target_month"] = grouped.month_start.shift(-1)
    panel["target_burned_next_month"] = pd.Series(pd.NA, index=panel.index, dtype="Int8")
    known_target = panel.target_burned_area_ha_next_month.notna()
    panel.loc[known_target, "target_burned_next_month"] = (
        panel.loc[known_target, "target_burned_area_ha_next_month"] > 0
    ).astype("int8")

    pilot_check = compare_2025_pilot(panel) if args.first_year <= 2025 <= args.last_year else None

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUT_DIR / "monthly_burned_area_panel.parquet"
    panel.to_parquet(output, index=False)
    metadata = {
        "period": [args.first_year, args.last_year],
        "cells": int(panel.cell_id.nunique()),
        "rows": int(len(panel)),
        "expected_rows": int(panel.cell_id.nunique() * (args.last_year - args.first_year + 1) * 12),
        "rows_with_mapbiomas_value_pct": float(panel.burned_area_ha.notna().mean() * 100),
        "rows_with_precipitation_pct": float(panel.precipitation_mm.notna().mean() * 100),
        "known_next_month_targets": int(panel.target_burned_next_month.notna().sum()),
        "2025_single_cell_pilot_check": pilot_check,
        "target_semantics": "next cell-month has MapBiomas burned-area value > 0; only assigned when that value is present",
        "critical_mask_caveat": "Blank MapBiomas months remain missing. Do not interpret them as no fire until source mask/coverage semantics are validated.",
        "sources": {
            "burned_area": "MapBiomas Bolivia monthly burned-area asset; native 30 m reduction in GEE",
            "precipitation": "CHIRPS v3 DAILY_RNL; monthly daily precipitation sum, spatial mean per cell",
        },
        "output": str(output.relative_to(ROOT)),
    }
    (OUT_DIR / "monthly_burned_area_panel_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2, ensure_ascii=False))
    print("Panel guardado en:", output)


if __name__ == "__main__":
    main()
