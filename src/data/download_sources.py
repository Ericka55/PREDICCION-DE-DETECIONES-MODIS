"""Download official boundary data and NASA POWER weather at a coarse regular grid.

Requests are cached per POWER cell; rerunning skips cached successful cells.
"""
from __future__ import annotations
import json, time
from datetime import date
from pathlib import Path
import pandas as pd
import requests
from shapely.geometry import box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data_processed" / "integrated" / "sources"
POWER_CACHE = RAW / "nasa_power_cells"
START, END = "20201101", "20260831"
BOUNDARY_META = "https://www.geoboundaries.org/api/current/gbOpen/BOL/{level}/"
POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = "T2M,PRECTOTCORR,RH2M"

def download_boundaries(session):
    boundary_dir = RAW / "boundaries"
    boundary_dir.mkdir(parents=True, exist_ok=True)
    records, geometries = [], []
    for level in ("ADM0", "ADM1"):
        response = session.get(BOUNDARY_META.format(level=level), timeout=60)
        response.raise_for_status()
        info = response.json()
        geo_response = session.get(info["gjDownloadURL"], timeout=120)
        geo_response.raise_for_status()
        (boundary_dir / f"geoBoundaries-BOL-{level}.geojson").write_bytes(geo_response.content)
        gj = geo_response.json()
        if level == "ADM0":
            geometries = [shape(feature["geometry"]) for feature in gj["features"]]
        records.append({
            "name": f"geoBoundaries Bolivia {level}", "institution": "geoBoundaries / GeoBolivia",
            "source_url": info["boundarySourceURL"], "metadata_url": BOUNDARY_META.format(level=level),
            "download_url": info["gjDownloadURL"], "spatial_resolution": "vector boundary",
            "temporal_resolution": "static snapshot", "period": info.get("boundaryYearRepresented"),
            "license": info.get("boundaryLicense"), "download_date": date.today().isoformat(),
            "boundary_id": info.get("boundaryID")
        })
    (RAW / "boundary_metadata.json").write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    return unary_union(geometries), records

def make_cells(country):
    cells = []
    lat_edges = [-24 + i * 0.5 for i in range(31)]
    lon_edges = [-71.25 + i * 0.625 for i in range(25)]
    for i in range(len(lat_edges)-1):
        for j in range(len(lon_edges)-1):
            south, north = lat_edges[i], lat_edges[i+1]
            west, east = lon_edges[j], lon_edges[j+1]
            if country.intersects(box(west, south, east, north)):
                cells.append({"cell_id": f"lat{i:02d}_lon{j:02d}", "lat_i": i, "lon_i": j,
                              "south": south, "north": north, "west": west, "east": east,
                              "latitude": (south+north)/2, "longitude": (west+east)/2})
    return cells

def fetch_cell(session, cell):
    params = {"parameters": PARAMETERS, "community": "AG", "longitude": cell["longitude"],
              "latitude": cell["latitude"], "start": START, "end": END, "format": "JSON",
              "time-standard": "UTC"}
    response = session.get(POWER_URL, params=params, timeout=120)
    response.raise_for_status()
    body = response.json()
    if "parameter" not in body.get("properties", {}):
        raise RuntimeError(f"POWER response lacks parameter data for {cell['cell_id']}")
    return body

def main():
    RAW.mkdir(parents=True, exist_ok=True)
    POWER_CACHE.mkdir(parents=True, exist_ok=True)
    prior_register = RAW / "source_register.json"
    preserved_records = []
    if prior_register.exists():
        try:
            preserved_records = [r for r in json.loads(prior_register.read_text(encoding="utf-8"))
                                if r.get("name", "").startswith("ESA WorldCover")]
        except (ValueError, OSError):
            preserved_records = []
    session = requests.Session()
    session.headers.update({"User-Agent": "Bolivia-Fire-Research/1.0"})
    country, boundary_records = download_boundaries(session)
    cells = make_cells(country)
    pd.DataFrame(cells).to_csv(RAW / "power_grid_cells.csv", index=False)
    (RAW / "power_grid_cells.json").write_text(json.dumps(cells, indent=2), encoding="utf-8")
    successful, failures = 0, []
    for n, cell in enumerate(cells, 1):
        target = POWER_CACHE / f"{cell['cell_id']}.json"
        if target.exists() and target.stat().st_size > 100:
            successful += 1
            continue
        try:
            target.write_text(json.dumps(fetch_cell(session, cell)), encoding="utf-8")
            successful += 1
        except Exception as exc:
            failures.append({"cell_id": cell["cell_id"], "error": str(exc)})
        if n % 10 == 0:
            print(f"POWER cells {n}/{len(cells)}; succeeded {successful}; failed {len(failures)}", flush=True)
        time.sleep(0.25)
    records = [{
        "name": "NASA FIRMS MODIS standard archive (provided CSV)", "institution": "NASA LANCE FIRMS",
        "source_url": "https://firms.modaps.eosdis.nasa.gov/download/",
        "variables": "Active fire and thermal anomaly detections; MODIS Terra/Aqua",
        "spatial_resolution": "approximately 1 km nominal pixel; scan and track vary by view angle",
        "temporal_resolution": "daily polar-orbiting overpasses; acquisition time in UTC",
        "period": "2020-11-01 to 2026-08-31", "license": "NASA Earth Science data are openly shared; cite source dataset and retain NASA disclaimer",
        "provided_file": "DATASET/fire_archive_M-C61_853824.csv", "original_download_date": "not recorded in supplied files",
        "versions_observed": ["6.03", "61.03"]
    }, {
        "name": "NASA FIRMS MODIS NRT archive (provided CSV)", "institution": "NASA LANCE FIRMS",
        "source_url": "https://firms.modaps.eosdis.nasa.gov/active_fire/",
        "variables": "Near real-time active fire and thermal anomaly detections; MODIS Terra/Aqua",
        "spatial_resolution": "approximately 1 km nominal pixel; scan and track vary by view angle",
        "temporal_resolution": "daily polar-orbiting overpasses; acquisition time in UTC",
        "period": "2026-09-01 to 2026-11-19", "license": "NASA Earth Science data are openly shared; cite source dataset and retain NASA disclaimer",
        "provided_file": "DATASET/fire_nrt_M-C61_853824.csv", "original_download_date": "not recorded in supplied files",
        "versions_observed": ["6.1NRT"]
    }] + boundary_records + [{
        "name": "NASA POWER Daily Point API", "institution": "NASA Langley Research Center POWER Project",
        "source_url": "https://power.larc.nasa.gov/", "api_url": POWER_URL,
        "variables": PARAMETERS, "spatial_resolution": "0.5 x 0.625 degrees for daily meteorological parameters, per POWER services documentation",
        "temporal_resolution": "daily UTC", "period": "2020-11-01 to 2026-08-31",
        "license": "NASA Earth science open data policy; cite the POWER product and access date",
        "download_date": date.today().isoformat(), "cells_requested": len(cells), "cells_succeeded": successful
    }] + preserved_records
    (RAW / "source_register.json").write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    (RAW / "power_download_errors.json").write_text(json.dumps(failures, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"boundary_files": 2, "power_cells": len(cells), "succeeded": successful, "failed": len(failures)}))

if __name__ == "__main__":
    main()
