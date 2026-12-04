"""Experimental 2027 outlook using historical seasonal climate normals.

This is a scenario-style estimate of recorded MODIS detections, not a fire forecast.
It deliberately excludes recent detection/FRP features that are unavailable in 2027.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
PANEL_PATH = ROOT / "data_processed/modeling/weekly_detection_panel.parquet"
OUT_DIR = ROOT / "data_processed/modeling"
MODELS_DIR = ROOT / "models"
REPORTS_DIR = ROOT / "reports"
FEATURES = [
    "latitude", "longitude", "week_sin", "week_cos",
    "temperature_c", "precipitation_mm", "relative_humidity_pct",
    *[f"landcover_{code}_fraction" for code in [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100]],
]
WEATHER = ["temperature_c", "precipitation_mm", "relative_humidity_pct"]


def main() -> None:
    panel = pd.read_parquet(PANEL_PATH)
    panel["week"] = pd.to_datetime(panel["week"])
    panel["week_of_year"] = panel.week.dt.isocalendar().week.astype(int)
    panel["week_sin"] = np.sin(2 * np.pi * panel.week_of_year / 52.1775)
    panel["week_cos"] = np.cos(2 * np.pi * panel.week_of_year / 52.1775)
    available = [name for name in FEATURES if name in panel.columns]
    landcover = [name for name in available if name.startswith("landcover_")]
    available_weather = [name for name in WEATHER if name in available]
    if not landcover or len(available_weather) != len(WEATHER):
        raise RuntimeError("Faltan variables de WorldCover o clima en weekly_detection_panel.parquet.")

    # The normal for a week-of-year is calculated only from the historical panel.
    cell_week = panel.groupby(["cell_id", "week_of_year"], as_index=False)[WEATHER].mean()
    normals = cell_week.groupby("cell_id", as_index=False)[WEATHER].mean()
    # Prefer a cell's own observations for each season; fill missing seasonal values
    # with its overall historical mean, then with the national weekly climatology.
    seasonal = panel.groupby(["cell_id", "week_of_year"], as_index=False)[WEATHER].mean()
    national = panel.groupby("week_of_year")[WEATHER].mean()

    training = panel.dropna(subset=["target_detected_next_week"]).copy()
    training = training[training.target_detected_next_week.isin([0, 1])]
    training = training.merge(seasonal, on=["cell_id", "week_of_year"], how="left", suffixes=("", "_normal"))
    training = training.merge(normals, on="cell_id", how="left", suffixes=("", "_annual"))
    for name in WEATHER:
        training[name] = training[f"{name}_normal"].fillna(training[f"{name}_annual"])
        training[name] = training[name].fillna(training.week_of_year.map(national[name]))
    training_features = [name for name in available if name in training.columns]
    model = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("model", RandomForestClassifier(
            n_estimators=300, max_depth=14, min_samples_leaf=10,
            class_weight="balanced_subsample", n_jobs=-1, random_state=42,
        )),
    ])
    model.fit(training[training_features], training.target_detected_next_week.astype(int))

    # Each row represents a target week in 2027. Calendar and climate inputs are
    # seasonal historical normals; no future observations are implied.
    cells = panel.sort_values("week").groupby("cell_id", as_index=False).tail(1)
    target_weeks = pd.date_range("2027-01-04", "2027-12-27", freq="W-MON")
    rows = []
    for target_week in target_weeks:
        predictor_week = target_week - pd.Timedelta(days=7)
        week_of_year = int(predictor_week.isocalendar().week)
        frame = cells[["cell_id", "latitude", "longitude", *landcover]].copy()
        frame["week_sin"] = np.sin(2 * np.pi * week_of_year / 52.1775)
        frame["week_cos"] = np.cos(2 * np.pi * week_of_year / 52.1775)
        lookup = seasonal[seasonal.week_of_year.eq(week_of_year)].drop(columns="week_of_year")
        frame = frame.merge(lookup, on="cell_id", how="left")
        normal_lookup = normals.rename(columns={name: f"{name}_annual" for name in WEATHER})
        frame = frame.merge(normal_lookup, on="cell_id", how="left")
        for name in WEATHER:
            frame[name] = frame[name].fillna(frame[f"{name}_annual"])
            frame[name] = frame[name].fillna(national[name].get(week_of_year, np.nan))
        frame["target_week"] = target_week
        frame["probability_recorded_detection"] = model.predict_proba(frame[training_features])[:, 1]
        rows.append(frame[["target_week", "cell_id", "latitude", "longitude", "probability_recorded_detection"]])

    forecast = pd.concat(rows, ignore_index=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    output = OUT_DIR / "projection_2027.csv"
    forecast.to_csv(output, index=False)
    joblib.dump(model, MODELS_DIR / "seasonal_outlook_2027.joblib")
    metadata = {
        "projection_year": 2027,
        "target": "estimated probability of at least one recorded MODIS detection in a cell-week",
        "weather_assumption": "historical seasonal mean by cell and week-of-year from available panel; missing cells filled with historical averages",
        "historical_data_through": str(panel.week.max().date()),
        "features": training_features,
        "limitations": [
            "scenario-style estimate, not a validated operational forecast",
            "no observed 2027 weather or fire detections are available",
            "recent detection history and FRP are excluded because they are unknown for 2027",
            "target is MODIS recorded detection, not confirmed wildfire or fire risk",
            "FIRMS data do not include cell-level satellite observation opportunity",
        ],
        "output_csv": str(output.relative_to(ROOT)),
    }
    (REPORTS_DIR / "projection_2027.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Proyección guardada en: {output}")
    print(f"Semanas: {len(target_weeks)}; celdas: {forecast.cell_id.nunique()}; filas: {len(forecast)}")


if __name__ == "__main__":
    main()
