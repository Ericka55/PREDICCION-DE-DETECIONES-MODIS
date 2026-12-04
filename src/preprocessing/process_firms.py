"""Read-only processing and audit for the supplied NASA FIRMS MODIS CSV files."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "DATASET"
OUT = ROOT / "data_processed" / "cleaned"
REPORTS = ROOT / "reports"


def load_one(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype={"acq_time": "string", "version": "string"})
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    frame["source_file"] = path.name
    frame["acq_date"] = pd.to_datetime(frame["acq_date"], errors="coerce")
    frame["acq_time"] = frame["acq_time"].str.strip().str.zfill(4)
    frame["acq_datetime_utc"] = pd.to_datetime(
        frame["acq_date"].dt.strftime("%Y-%m-%d") + " "
        + frame["acq_time"].str.slice(0, 2) + ":" + frame["acq_time"].str.slice(2, 4),
        errors="coerce", utc=True,
    )
    frame["latitude"] = pd.to_numeric(frame["latitude"], errors="coerce")
    frame["longitude"] = pd.to_numeric(frame["longitude"], errors="coerce")
    for col in ["brightness", "scan", "track", "confidence", "bright_t31", "frp", "type"]:
        if col in frame:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    return frame


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    paths = sorted(DATA.glob("*.csv"))
    if not paths:
        raise FileNotFoundError(f"No CSV files found in {DATA}")
    frames = [load_one(p) for p in paths]
    boundary_path = ROOT / "data_processed" / "integrated" / "sources" / "boundaries" / "geoBoundaries-BOL-ADM0.geojson"
    country = None
    if boundary_path.exists():
        country_gj = json.loads(boundary_path.read_text(encoding="utf-8"))
        country = shape(country_gj["features"][0]["geometry"])
    data = pd.concat(frames, ignore_index=True, sort=False)
    report = {"scope": "supplied FIRMS files; originals not modified", "files": []}
    for path, frame in zip(paths, frames):
        info = {
            "file": path.name, "records": int(len(frame)), "columns": int(len(frame.columns) - 2),
            "source_columns": [c for c in frame.columns if c not in {"source_file", "acq_datetime_utc"}],
            "date_min": str(frame.acq_date.min().date()), "date_max": str(frame.acq_date.max().date()),
            "unique_dates_with_records": int(frame.acq_date.nunique()),
            "missing_days_inside_range": int(len(pd.date_range(frame.acq_date.min(), frame.acq_date.max()).difference(frame.acq_date.dropna().unique()))),
            "missing_pct": {c: round(float(v * 100), 6) for c, v in frame.isna().mean().items()},
            "exact_duplicate_rows": int(frame.duplicated(subset=[c for c in frame.columns if c != "source_file"]).sum()),
            "satellite_counts": frame.satellite.value_counts(dropna=False).to_dict(),
            "instrument_counts": frame.instrument.value_counts(dropna=False).to_dict(),
            "version_counts": frame.version.value_counts(dropna=False).to_dict(),
            "daynight_counts": frame.daynight.value_counts(dropna=False).to_dict(),
            "type_counts": frame["type"].value_counts(dropna=False).to_dict() if "type" in frame else None,
            "type_code_interpretation": ({0: "presumed vegetation fire", 1: "active volcano", 2: "other static land source", 3: "offshore"} if "type" in frame else None),
            "potential_co_located_same_day_repeats_approx_1km": None,
            "confidence_class_counts": ({"low_lt30": int((frame.confidence < 30).sum()), "nominal_30_to_lt80": int(frame.confidence.between(30, 79, inclusive="both").sum()), "high_ge80": int((frame.confidence >= 80).sum())} if "confidence" in frame else None),
            "version_counts_by_year": (pd.crosstab(frame.acq_date.dt.year, frame.version).to_dict() if "version" in frame else None),
            "latitude_range": [float(frame.latitude.min()), float(frame.latitude.max())],
            "longitude_range": [float(frame.longitude.min()), float(frame.longitude.max())],
            "outside_approx_bolivia_bbox": int((~frame.latitude.between(-23, -9) | ~frame.longitude.between(-70, -57)).sum()),
            "outside_official_adm0_boundary": (int((~shapely.intersects_xy(country, frame.longitude.to_numpy(), frame.latitude.to_numpy())).sum()) if country is not None else None),
            "numeric_ranges": {c: [float(frame[c].min()), float(frame[c].max())] for c in ["brightness", "scan", "track", "confidence", "bright_t31", "frp"] if c in frame},
        }
        if {"latitude", "longitude", "acq_date"}.issubset(frame.columns):
            approx = frame.assign(lat_bin=frame.latitude.round(2), lon_bin=frame.longitude.round(2)).groupby(
                ["acq_date", "lat_bin", "lon_bin"], dropna=False).size()
            info["potential_co_located_same_day_repeats_approx_1km"] = {
                "groups_with_multiple_rows": int((approx > 1).sum()),
                "rows_in_those_groups": int(approx[approx > 1].sum()),
                "interpretation": "approximate co-location only; repeat satellite passes and neighboring pixels are legitimate, so none were removed"
            }
        report["files"].append(info)
    report["combined"] = {
        "records": int(len(data)), "columns_union": list(data.columns),
        "exact_duplicate_rows_including_source": int(data.duplicated().sum()),
        "version_by_file": pd.crosstab(data.source_file, data.version).to_dict(),
        "sensor_satellite_counts": pd.crosstab(data.instrument, data.satellite).to_dict(),
        "frp_quantiles": {str(q): float(data.frp.quantile(q)) for q in [0, .25, .5, .75, .95, .99, 1]},
        "brightness_quantiles": {str(q): float(data.brightness.quantile(q)) for q in [0, .25, .5, .75, .95, .99, 1]},
        "confidence_quantiles": {str(q): float(data.confidence.quantile(q)) for q in [0, .25, .5, .75, .95, .99, 1]},
        "by_satellite": data.groupby("satellite", dropna=False).agg(records=("latitude", "size"), mean_frp=("frp", "mean"), median_frp=("frp", "median"), mean_brightness=("brightness", "mean")).reset_index().to_dict("records"),
    }
    data.to_parquet(OUT / "firms_modis_cleaned.parquet", index=False)
    (REPORTS / "data_quality.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps({"cleaned_parquet": str(OUT / "firms_modis_cleaned.parquet"), "quality_report": str(REPORTS / "data_quality.json"), "records": len(data)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
