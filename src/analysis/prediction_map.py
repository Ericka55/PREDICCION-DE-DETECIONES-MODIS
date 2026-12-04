"""Map spatial averages of held-out predictions for detection records, not wildfire risk."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
import numpy as np
import pandas as pd
from shapely.geometry import box, shape

ROOT=Path(__file__).resolve().parents[2]
PANEL=ROOT/"data_processed/modeling/model_predictions.parquet"
CELLS=ROOT/"data_processed/integrated/sources/power_grid_cells.csv"
BOUND=ROOT/"data_processed/integrated/sources/boundaries"
SUMMARY=ROOT/"reports/modeling_summary.json"
FIG=ROOT/"figures"

def outlines(geom,output):
    parts=list(geom.geoms) if geom.geom_type=="MultiPolygon" else [geom]
    for p in parts:
        x,y=p.exterior.xy
        output.append((x,y))

def main():
    FIG.mkdir(parents=True,exist_ok=True)
    summary=json.loads(SUMMARY.read_text(encoding="utf-8"))
    winner=summary["selected_model"]
    pred=pd.read_parquet(PANEL)
    pred=pred[(pred.model==winner)&(pred.split=="test")]
    scores=pred.groupby("cell_id",as_index=False).agg(
        predicted_detection_probability=("probability_recorded_detection","mean"),
        observed_detection_frequency=("observed_detection_next_week","mean"),test_weeks=("week","nunique"))
    cells=pd.read_csv(CELLS).merge(scores,on="cell_id",how="left")
    adm0=json.loads((BOUND/"geoBoundaries-BOL-ADM0.geojson").read_text(encoding="utf-8"))
    adm1=json.loads((BOUND/"geoBoundaries-BOL-ADM1.geojson").read_text(encoding="utf-8"))
    country=shape(adm0["features"][0]["geometry"])
    boundary_lines=[]
    for f in adm1["features"]: outlines(shape(f["geometry"]),boundary_lines)
    panels=[]
    for field,title,cmap in [
      ("predicted_detection_probability","Probabilidad predicha","YlOrRd"),
      ("observed_detection_frequency","Frecuencia observada","Blues")]:
        polylist=[]; values=[]
        for r in cells.itertuples():
            if pd.isna(getattr(r,field)): continue
            geom=box(r.west,r.south,r.east,r.north).intersection(country)
            parts=list(geom.geoms) if geom.geom_type=="MultiPolygon" else [geom]
            for part in parts:
                if part.geom_type=="Polygon" and part.area>0:
                    polylist.append(np.asarray(part.exterior.coords)); values.append(getattr(r,field))
        panels.append((polylist,values,title,cmap))
    fig,axes=plt.subplots(1,2,figsize=(12,7))
    for ax,(polys,values,title,cmap) in zip(axes,panels):
        collection=PolyCollection(polys,array=np.asarray(values),cmap=cmap,edgecolors="white",linewidths=.1)
        ax.add_collection(collection)
        for x,y in boundary_lines: ax.plot(x,y,color="#555555",linewidth=.3,zorder=4)
        ax.set(xlim=(-70.5,-57.2),ylim=(-23.1,-9.3),xlabel="Longitud",ylabel="Latitud",title=title,aspect="equal")
        fig.colorbar(collection,ax=ax,shrink=.72,label="Fracción")
        ax.grid(alpha=.12)
    fig.suptitle("Actividad de fuego detectada: predicción frente a observación en el conjunto temporal de prueba",fontsize=12)
    fig.tight_layout(); fig.savefig(FIG/"heldout_detection_probability_test.png",dpi=200); plt.close(fig)
    scores.to_csv(ROOT/"reports"/"heldout_spatial_detection_summary.csv",index=False)
    print(json.dumps({"model":winner,"test_start":pred.week.min().strftime("%Y-%m-%d"),"test_end":pred.week.max().strftime("%Y-%m-%d"),"mapped_cells":len(scores)}))

if __name__=="__main__":main()
