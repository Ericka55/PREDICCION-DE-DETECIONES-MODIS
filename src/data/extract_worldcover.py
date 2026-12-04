"""Read ESA WorldCover 2021 COG windows remotely and summarize by modeling cell.

The script samples each 0.5 x 0.625 degree cell at about 1 km via COG overviews.
It does not download the 10 m national mosaics.
"""
import json
from datetime import date
from pathlib import Path
import requests
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from shapely.geometry import box, shape, mapping
from shapely.ops import unary_union
from affine import Affine

ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/"data_processed/integrated/sources"
OUT=ROOT/"data_processed/integrated"
GRID_URL="https://esa-worldcover.s3.eu-central-1.amazonaws.com/v100/2020/esa_worldcover_2020_grid.geojson"
TILE_PREFIX="https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_"
CLASSES=[10,20,30,40,50,60,70,80,90,95,100]

def main():
    session=requests.Session()
    grid_response=session.get(GRID_URL,timeout=120); grid_response.raise_for_status()
    tile_grid=grid_response.json()
    country_gj=json.loads((RAW/"boundaries/geoBoundaries-BOL-ADM0.geojson").read_text(encoding="utf-8"))
    country=unary_union([shape(x["geometry"]) for x in country_gj["features"]])
    cells=pd.read_csv(RAW/"power_grid_cells.csv")
    by_tile={}
    for feature in tile_grid["features"]:
        tile_geom=shape(feature["geometry"])
        if not tile_geom.intersects(country): continue
        props=feature["properties"]
        tile=props["ll_tile"]
        for cell in cells.itertuples():
            polygon=box(cell.west,cell.south,cell.east,cell.north).intersection(country).intersection(tile_geom)
            if not polygon.is_empty and polygon.area > 0 and polygon.geom_type in {"Polygon", "MultiPolygon"}:
                by_tile.setdefault(tile,[]).append((cell.cell_id,polygon))
    output=[]
    rasterio_env={"GDAL_DISABLE_READDIR_ON_OPEN":"EMPTY_DIR","CPL_VSIL_CURL_USE_HEAD":"NO",
                  "GDAL_HTTP_MAX_RETRY":"3","GDAL_HTTP_RETRY_DELAY":"2","VSI_CACHE":"TRUE"}
    with rasterio.Env(**rasterio_env):
        for tile,candidates in by_tile.items():
            url=f"/vsicurl/{TILE_PREFIX}{tile}_Map.tif"
            print(f"WorldCover tile {tile}; cells={len(candidates)}",flush=True)
            with rasterio.open(url) as src:
                for cell_id,polygon in candidates:
                    west,south,east,north=polygon.bounds
                    window=from_bounds(west,south,east,north,src.transform).round_offsets().round_lengths()
                    window=window.intersection(rasterio.windows.Window(0,0,src.width,src.height))
                    if window.width<=0 or window.height<=0: continue
                    oh=max(2,int(window.height/100)); ow=max(2,int(window.width/100))
                    arr=src.read(1,window=window,out_shape=(oh,ow),resampling=Resampling.mode,boundless=False)
                    transform=src.window_transform(window)*Affine.scale(window.width/ow,window.height/oh)
                    inside=geometry_mask([mapping(polygon)],out_shape=arr.shape,transform=transform,invert=True,all_touched=True)
                    values=arr[inside]
                    values=values[(values!=0)&np.isin(values,CLASSES)]
                    if not len(values): continue
                    row={"cell_id":cell_id,"landcover_sample_pixels":int(len(values))}
                    for cls in CLASSES:
                        row[f"landcover_{cls}_count"]=int(np.count_nonzero(values==cls))
                    output.append(row)
    result=pd.DataFrame(output).groupby("cell_id",as_index=False).sum()
    for cls in CLASSES:
        result[f"landcover_{cls}_fraction"]=result[f"landcover_{cls}_count"]/result.landcover_sample_pixels
        result.drop(columns=[f"landcover_{cls}_count"],inplace=True)
    target=OUT/"worldcover_2021_cell_features.csv"
    result.to_csv(target,index=False)
    register_path=RAW/"source_register.json"
    register=json.loads(register_path.read_text(encoding="utf-8"))
    register.append({"name":"ESA WorldCover 10 m 2021 v200","institution":"ESA WorldCover consortium",
        "source_url":"https://esa-worldcover.org/en/data-access","tile_grid_url":GRID_URL,
        "access":"AWS Public Dataset; COG range reads; national source tiles were not saved locally",
        "variables":"WorldCover categorical classes 10-100 summarized as sample fractions",
        "spatial_resolution":"10 m source; approximately 1 km mode-resampled sample for cell proportions",
        "temporal_resolution":"single annual map","period":"2021","license":"Creative Commons Attribution 4.0 International",
        "citation":"Zanaga et al. (2022), ESA WorldCover 10 m 2021 v200, https://doi.org/10.5281/zenodo.7254221",
        "download_date":date.today().isoformat(),"cells_with_features":int(result.cell_id.nunique()),
        "local_tiff_download":"No; only COG windows read remotely"})
    register_path.write_text(json.dumps(register,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({"cells":len(result),"features":len(result.columns)-2,"output":str(target)}))

if __name__=="__main__":main()
