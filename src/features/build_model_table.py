"""Build a weekly cell panel targeting observed MODIS detections in the next week.

Zero labels mean "no MODIS detection record in this cell-week", not confirmed no fire.
The products contain detections only, not per-cell sensor observation opportunities.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data_processed" / "integrated" / "sources"
OUT = ROOT / "data_processed" / "modeling"
CLEAN = ROOT / "data_processed" / "cleaned" / "firms_modis_cleaned.parquet"

def power_daily():
    weekly_cache = ROOT / "data_processed" / "integrated" / "nasa_power_weekly.parquet"
    if weekly_cache.exists():
        return pd.read_csv(RAW / "power_grid_cells.csv"), pd.read_parquet(weekly_cache)
    cells = pd.read_csv(RAW / "power_grid_cells.csv")
    rows = []
    for _, cell in cells.iterrows():
        path = RAW / "nasa_power_cells" / f"{cell.cell_id}.json"
        if not path.exists():
            continue
        body = json.loads(path.read_text(encoding="utf-8"))
        params = body["properties"]["parameter"]
        for day in params.get("T2M", {}):
            rows.append({"cell_id": cell.cell_id, "date": pd.to_datetime(day),
                         "temperature_c": params["T2M"].get(day),
                         "precipitation_mm": params["PRECTOTCORR"].get(day),
                         "relative_humidity_pct": params["RH2M"].get(day)})
    weather = pd.DataFrame(rows)
    if weather.empty:
        raise RuntimeError("No NASA POWER daily data available; download sources first.")
    for col in ["temperature_c", "precipitation_mm", "relative_humidity_pct"]:
        weather[col] = pd.to_numeric(weather[col], errors="coerce").replace(-999, np.nan)
    weather = weather[(weather.date >= "2020-11-01") & (weather.date <= "2026-08-31")]
    weather["week"] = weather.date.dt.to_period("W-SUN").dt.start_time
    weekly = weather.groupby(["cell_id", "week"], as_index=False).agg(
        temperature_c=("temperature_c", "mean"),
        precipitation_mm=("precipitation_mm", "sum"),
        relative_humidity_pct=("relative_humidity_pct", "mean"),
        weather_days=("date", "nunique"))
    weekly.to_parquet(weekly_cache, index=False)
    return cells, weekly

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cells, weather = power_daily()
    detections = pd.read_parquet(CLEAN)
    detections = detections[detections.source_file.eq("fire_archive_M-C61_853824.csv")].copy()
    archive_end = detections.acq_date.max().normalize()
    all_standard_rows = len(detections)
    boundary_path = RAW / "boundaries" / "geoBoundaries-BOL-ADM0.geojson"
    country_gj = json.loads(boundary_path.read_text(encoding="utf-8"))
    country = shape(country_gj["features"][0]["geometry"])
    in_country = shapely.intersects_xy(country, detections.longitude.to_numpy(), detections.latitude.to_numpy())
    outside_official_boundary = int((~in_country).sum())
    detections = detections.loc[in_country].copy()
    # NASA defines Type 0 as presumed vegetation fire; omit volcano and other static heat sources.
    inside_standard_rows = len(detections)
    detections = detections[detections["type"].eq(0)].copy()
    excluded_nonvegetation = inside_standard_rows - len(detections)
    detections["week"] = detections.acq_date.dt.to_period("W-SUN").dt.start_time
    detections["lat_i"] = np.floor((detections.latitude + 24) / .5).astype(int)
    detections["lon_i"] = np.floor((detections.longitude + 71.25) / .625).astype(int)
    detections["cell_id"] = ("lat" + detections.lat_i.astype(str).str.zfill(2)
                             + "_lon" + detections.lon_i.astype(str).str.zfill(2))
    valid = set(cells.cell_id)
    outside_grid = int((~detections.cell_id.isin(valid)).sum())
    detections = detections[detections.cell_id.isin(valid)]
    observed = detections.groupby(["cell_id", "week"], as_index=False).agg(
        detection_count=("latitude", "size"), frp_sum=("frp", "sum"), frp_max=("frp", "max"),
        brightness_mean=("brightness", "mean"), terra_count=("satellite", lambda x: int((x == "Terra").sum())),
        aqua_count=("satellite", lambda x: int((x == "Aqua").sum())))
    start = pd.Timestamp("2020-11-02")
    end = pd.Timestamp("2026-08-24")
    weeks = pd.date_range(start, end + pd.Timedelta(days=7), freq="W-MON")
    grid = cells[["cell_id", "latitude", "longitude"]].copy()
    grid["key"] = 1
    time = pd.DataFrame({"week": weeks, "key": 1})
    panel = grid.merge(time, on="key").drop(columns="key")
    panel = panel.merge(observed, how="left", on=["cell_id", "week"])
    for c in ["detection_count", "frp_sum", "frp_max", "terra_count", "aqua_count"]:
        panel[c] = panel[c].fillna(0)
    panel = panel.sort_values(["cell_id", "week"])
    # Rolling features use current and earlier completed weeks; the target is next week.
    grouped = panel.groupby("cell_id", sort=False)
    panel["detections_1w"] = panel.detection_count
    panel["detections_4w"] = grouped.detection_count.transform(lambda x: x.rolling(4, min_periods=1).sum())
    panel["detections_12w"] = grouped.detection_count.transform(lambda x: x.rolling(12, min_periods=1).sum())
    panel["frp_4w"] = grouped.frp_sum.transform(lambda x: x.rolling(4, min_periods=1).sum())
    panel["frp_max_4w"] = grouped.frp_max.transform(lambda x: x.rolling(4, min_periods=1).max())
    panel["terra_4w"] = grouped.terra_count.transform(lambda x: x.rolling(4, min_periods=1).sum())
    panel["aqua_4w"] = grouped.aqua_count.transform(lambda x: x.rolling(4, min_periods=1).sum())
    panel["target_count_next_week"] = grouped.detection_count.shift(-1)
    # A target week runs from the following Monday through Sunday.
    panel["target_week_complete"] = panel.week + pd.Timedelta(days=13) <= archive_end
    panel["target_count_next_week"] = panel.target_count_next_week.where(panel.target_week_complete)
    panel["target_detected_next_week"] = (panel.target_count_next_week > 0).astype("Int8")
    panel.loc[~panel.target_week_complete, "target_detected_next_week"] = pd.NA
    panel = panel.merge(weather, how="left", on=["cell_id", "week"])
    landcover_path = ROOT / "data_processed" / "integrated" / "worldcover_2021_cell_features.csv"
    landcover_available = landcover_path.exists()
    if landcover_available:
        landcover = pd.read_csv(landcover_path)
        panel = panel.merge(landcover, how="left", on="cell_id")
    panel["week_of_year"] = panel.week.dt.isocalendar().week.astype(int)
    panel["year"] = panel.week.dt.year
    panel = panel[panel.week <= end].copy()
    panel.to_parquet(OUT / "weekly_detection_panel.parquet", index=False)
    labeled = panel[panel.target_week_complete]
    summary = {
        "archive_last_record_date": str(archive_end.date()),
        "labeled_rows": int(len(labeled)),
        "labeled_weeks": int(labeled.week.nunique()),
        "unlabeled_rows": int(len(panel) - len(labeled)),
        "target": "at least one MODIS record in the next cell-week",
        "negative_semantics": "no MODIS detection record; not confirmed absence of fire",
        "prediction_horizon_days": 7, "spatial_grid_degrees": {"latitude": 0.5, "longitude": 0.625},
        "cells": int(len(cells)), "weeks": int(len(weeks)-1), "rows": int(len(panel)),
        "positive_rows": int(panel.target_detected_next_week.sum()),
        "positive_prevalence": float(labeled.target_detected_next_week.mean()),
        "detections_outside_downloaded_grid": outside_grid,
        "standard_detections_excluded_by_type": excluded_nonvegetation,
        "standard_detections_outside_official_adm0": outside_official_boundary,
        "type_filter": "type == 0 (NASA: presumed vegetation fire); types 1 and 2 excluded; type absent in NRT so NRT is not used",
        "confidence_filter": "none; low, nominal, and high MODIS detections all retained",
        "weather_missing_rows_pct": float(panel[["temperature_c","precipitation_mm","relative_humidity_pct"]].isna().any(axis=1).mean()*100),
        "worldcover_2021_included": landcover_available,
        "worldcover_cells_missing_pct": float(panel.landcover_sample_pixels.isna().mean()*100) if landcover_available else None,
        "weather_source": "NASA POWER Daily API; UTC; current-week weather is aligned to current-week lag predictors; target is next week",
        "warning": "FIRMS files do not include cell-level overpass/clear-sky observation opportunity; labels model recorded detections only and may encode observation gaps."
    }
    (OUT / "model_table_metadata.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))

if __name__ == "__main__":
    main()
