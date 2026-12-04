"""Department-level summaries using downloaded ADM1 polygons."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import shapely
from shapely.geometry import shape

ROOT=Path(__file__).resolve().parents[2]
INPUT=ROOT/"data_processed/cleaned/firms_modis_cleaned.parquet"
ADM1=ROOT/"data_processed/integrated/sources/boundaries/geoBoundaries-BOL-ADM1.geojson"
OUT=ROOT/"reports"
FIG=ROOT/"figures"

def main():
    OUT.mkdir(parents=True,exist_ok=True); FIG.mkdir(parents=True,exist_ok=True)
    data=pd.read_parquet(INPUT)
    data=data[data.source_file.eq("fire_archive_M-C61_853824.csv")].copy()
    data["type0"]=(data["type"]==0)
    gj=json.loads(ADM1.read_text(encoding="utf-8"))
    rows=[]
    for feature in gj["features"]:
        props=feature["properties"]
        polygon=shape(feature["geometry"])
        mask=shapely.intersects_xy(polygon,data.longitude.to_numpy(),data.latitude.to_numpy())
        inside=data.loc[mask]
        veg=inside[inside.type0]
        rows.append({"department":props["shapeName"],"department_code":props.get("shapeISO"),
          "all_modis_records":int(len(inside)),"presumed_vegetation_records_type0":int(len(veg)),
          "type1_volcano_records":int((inside["type"]==1).sum()),
          "type2_static_source_records":int((inside["type"]==2).sum()),
          "frp_sum_type0_mw_records":float(veg.frp.sum()),"terra_type0":int((veg.satellite=="Terra").sum()),
          "aqua_type0":int((veg.satellite=="Aqua").sum())})
    frame=pd.DataFrame(rows).sort_values("presumed_vegetation_records_type0",ascending=False)
    frame["share_of_type0_records_pct"]=(frame.presumed_vegetation_records_type0/frame.presumed_vegetation_records_type0.sum()*100).round(3)
    frame.to_csv(OUT/"department_detection_summary.csv",index=False)
    fig,ax=plt.subplots(figsize=(8,4.8))
    ordered=frame.sort_values("presumed_vegetation_records_type0")
    ax.barh(ordered.department,ordered.presumed_vegetation_records_type0,color="#7b2434")
    ax.set(xlabel="Registros MODIS de tipo 0",ylabel="Departamento",
      title="Detecciones históricas de fuego de vegetación presunto por departamento")
    ax.grid(axis="x",alpha=.2); fig.tight_layout(); fig.savefig(FIG/"department_detections.png",dpi=180); plt.close(fig)
    print(frame.to_string(index=False))

if __name__=="__main__":main()
