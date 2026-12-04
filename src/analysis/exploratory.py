"""Exploratory summaries and figures for FIRMS detections (not fire-risk maps)."""
from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "data_processed" / "cleaned" / "firms_modis_cleaned.parquet"
FIG = ROOT / "figures"
REPORT = ROOT / "reports"


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(INPUT)
    d["month"] = d.acq_date.dt.to_period("M").astype(str)
    monthly = d.groupby(["month", "source_file"], as_index=False).size()
    monthly.to_csv(REPORT / "monthly_detections.csv", index=False)
    fig, ax = plt.subplots(figsize=(12, 4.8))
    for name, group in monthly.groupby("source_file"):
        ax.plot(group.month, group["size"], marker=".", linewidth=1, label=name)
    ticks = list(range(0, len(sorted(monthly.month.unique())), 6))
    labels = sorted(monthly.month.unique())
    ax.set_xticks(ticks, [labels[i] for i in ticks], rotation=45, ha="right")
    ax.set(title="Detecciones MODIS por mes y archivo", ylabel="Registros", xlabel="Mes")
    ax.legend(fontsize=8); ax.grid(alpha=.2); fig.tight_layout()
    fig.savefig(FIG / "monthly_detections.png", dpi=180); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, col, label in zip(axes, ["frp", "brightness"], ["FRP", "Brightness"]):
        vals = d[col].dropna()
        ax.hist(vals.clip(upper=vals.quantile(.99)), bins=60, color="#7b2434", alpha=.85)
        ax.set(title=f"{label} (hasta p99)", xlabel=label, ylabel="Frecuencia")
        ax.grid(alpha=.15)
    fig.tight_layout(); fig.savefig(FIG / "frp_brightness.png", dpi=180); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 8))
    sample = d.sample(min(100000, len(d)), random_state=42)
    ax.scatter(sample.longitude, sample.latitude, s=1, alpha=.12, c=sample.frp, cmap="inferno", rasterized=True)
    ax.set(xlim=(-70, -57), ylim=(-23, -9), xlabel="Longitud", ylabel="Latitud", title="Detecciones históricas MODIS (muestra; FRP)")
    ax.grid(alpha=.2); fig.tight_layout(); fig.savefig(FIG / "historical_detections_bbox.png", dpi=180); plt.close(fig)

    stats = {"records": int(len(d)), "monthly_rows": int(len(monthly)), "by_satellite": d.groupby("satellite").size().to_dict(), "by_file": d.groupby("source_file").size().to_dict(), "frp": d.frp.describe(percentiles=[.5,.9,.95,.99]).to_dict(), "brightness": d.brightness.describe(percentiles=[.5,.9,.95,.99]).to_dict(), "note": "Spatial figure uses an approximate bounding box and is a detection plot, not a validated administrative map or risk map."}
    (REPORT / "descriptive_statistics.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps({"figures": ["monthly_detections.png", "frp_brightness.png", "historical_detections_bbox.png"], "records": len(d)}))


if __name__ == "__main__":
    main()
