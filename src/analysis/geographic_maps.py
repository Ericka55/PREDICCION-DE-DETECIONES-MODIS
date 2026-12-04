"""Country-boundary maps of historical MODIS detections, never risk surfaces."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
import numpy as np
import pandas as pd
from shapely.geometry import shape, Point

ROOT=Path(__file__).resolve().parents[2]
BOUNDARY=ROOT/"data_processed/integrated/sources/boundaries"
INPUT=ROOT/"data_processed/cleaned/firms_modis_cleaned.parquet"
FIG=ROOT/"figures"

def add_geojson_boundaries(ax, path, color="black", linewidth=.6):
    gj=json.loads(path.read_text(encoding="utf-8"))
    for feature in gj["features"]:
        geom=shape(feature["geometry"])
        polys=list(geom.geoms) if geom.geom_type=="MultiPolygon" else [geom]
        for poly in polys:
            x,y=poly.exterior.xy
            ax.plot(x,y,color=color,linewidth=linewidth,zorder=4)

def main():
    FIG.mkdir(parents=True,exist_ok=True)
    d=pd.read_parquet(INPUT)
    d=d[d.source_file.eq("fire_archive_M-C61_853824.csv") & d["type"].eq(0)]
    gj=json.loads((BOUNDARY/"geoBoundaries-BOL-ADM0.geojson").read_text(encoding="utf-8"))
    country=shape(gj["features"][0]["geometry"])
    # Aggregate into 0.1 degree bins and retain only bins whose centers are inside Bolivia.
    d["lat_bin"]=np.floor(d.latitude*10)/10
    d["lon_bin"]=np.floor(d.longitude*10)/10
    grouped=d.groupby(["lon_bin","lat_bin"],as_index=False).agg(
        detections=("frp","size"),frp_sum=("frp","sum"))
    polys=[]; counts=[]; frps=[]
    for row in grouped.itertuples():
        x,y=row.lon_bin,row.lat_bin
        if country.contains(Point(x+.05,y+.05)):
            polys.append([(x,y),(x+.1,y),(x+.1,y+.1),(x,y+.1)])
            counts.append(row.detections); frps.append(row.frp_sum)
    for vals,caption,out,cmap in [
        (counts,"Detecciones MODIS tipo 0 (celdas 0,1°)","historical_detection_density_bolivia.png","YlOrRd"),
        (frps,"FRP sumada de registros MODIS tipo 0 (celdas 0,1°)","historical_frp_bolivia.png","inferno")]:
        fig,ax=plt.subplots(figsize=(7.5,8))
        collection=PolyCollection(polys,array=np.asarray(vals),cmap=cmap,edgecolors="none")
        ax.add_collection(collection)
        add_geojson_boundaries(ax,BOUNDARY/"geoBoundaries-BOL-ADM0.geojson",linewidth=.9)
        add_geojson_boundaries(ax,BOUNDARY/"geoBoundaries-BOL-ADM1.geojson",color="#555555",linewidth=.35)
        ax.set(xlim=(-70.5,-57.2),ylim=(-23.1,-9.3),xlabel="Longitud",ylabel="Latitud",title=caption,aspect="equal")
        ax.grid(alpha=.15); fig.colorbar(collection,ax=ax,shrink=.7,label="Registros" if vals is counts else "FRP sumada")
        fig.tight_layout(); fig.savefig(FIG/out,dpi=200); plt.close(fig)
    print(f"Mapped {len(polys)} occupied bins within national boundary.")

if __name__=="__main__":main()
