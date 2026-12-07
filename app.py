"""Interactive local atlas for recorded MODIS detections."""
from pathlib import Path
import json

import altair as alt
import joblib
import numpy as np
import pandas as pd
import streamlit as st

from atlas import NATIONAL, cell_map, load_boundaries, map_geometry
from presentation import render_presentation

ROOT = Path(__file__).resolve().parent
MODELING = ROOT / "data_processed/modeling"
BOUNDARIES = ROOT / "data_processed/integrated/sources/boundaries"
GRID = BOUNDARIES.parent / "power_grid_cells.csv"
PANEL = MODELING / "weekly_detection_panel.parquet"
SUMMARY = ROOT / "reports/modeling_summary.json"
PROJECTION = MODELING / "projection_2027.csv"
PROJECTION_REPORT = ROOT / "reports/projection_2027.json"

st.set_page_config(page_title="Atlas MODIS | Bolivia", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&display=swap');
.stApp { font-family: "Instrument Sans", system-ui, sans-serif; }
[data-testid="stMainBlockContainer"] { max-width: 78rem; padding-top: 2.25rem; }
.stApp h1, .stApp h2, .stApp h3 { font-family: "Instrument Sans", system-ui, sans-serif; }
.stApp h1 { font-size: clamp(2.35rem, 6.4vw, 4.75rem); line-height: 1.04; letter-spacing: -.055em; }
.stApp h3 { letter-spacing: -.025em; }
.st-key-atlas-toolbar { border-bottom: 1px solid color-mix(in srgb, currentColor 20%, transparent); padding-bottom: .75rem; }
[data-testid="stMetric"] { border-top: 2px solid #b8563a; padding-top: .65rem; }
[data-testid="stMetricLabel"] { white-space: normal; }
@media (max-width: 700px) {
  [data-testid="stMainBlockContainer"] { padding: 4rem 1rem 3rem; }
  .st-key-atlas-toolbar [data-testid="stHorizontalBlock"],
  .st-key-atlas-overview [data-testid="stHorizontalBlock"],
  .st-key-atlas-result [data-testid="stHorizontalBlock"] { flex-direction: column; gap: .75rem; }
  .st-key-atlas-toolbar [data-testid="stColumn"],
  .st-key-atlas-overview [data-testid="stColumn"],
  .st-key-atlas-result [data-testid="stColumn"] { width: 100%; min-width: 0; flex: 1 1 auto; }
  [data-testid="stRadio"] [role="radiogroup"] { flex-wrap: wrap; }
}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def read_table(path, modified):
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path, parse_dates=["target_week"])


@st.cache_resource(show_spinner=False)
def load_model(name, modified):
    return joblib.load(ROOT / "models" / f"{name}.joblib")


def week_label(day):
    day = pd.Timestamp(day)
    end = day + pd.Timedelta(days=6)
    return f"{day:%d/%m/%Y} – {end:%d/%m/%Y}"


def result_map(rows, region, geometry):
    with st.container(key="atlas-result"):
        map_column, detail = st.columns([1.7, 1], gap="large")
        with map_column:
            st.subheader(region)
            st.altair_chart(cell_map(rows, geometry, "probability", "Puntaje MODIS", scores=True),
                            width="stretch")
        with detail:
            st.subheader("Celdas destacadas")
            st.metric("Puntaje medio de las celdas", f"{rows.probability.mean():.1%}")
            top = rows.nlargest(10, "probability")[["cell_id", "probability"]].copy()
            top["probability"] = top.probability.map("{:.1%}".format)
            st.dataframe(top.rename(columns={"cell_id": "Celda", "probability": "Puntaje"}),
                         hide_index=True, width="stretch")
    st.caption(f"{len(rows)} celdas visibles. Cada puntaje corresponde a la celda completa, incluso si cruza un límite departamental.")


def render_weekly(panel, region, geometry):
    st.title("Predicción semanal")
    st.markdown("Consulta el puntaje de detección MODIS para los siete días siguientes a una semana con datos.")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    weeks = sorted(panel.week.unique(), reverse=True)
    selected = pd.Timestamp(st.selectbox(
        "Semana objetivo", weeks,
        format_func=lambda day: week_label(pd.Timestamp(day) + pd.Timedelta(days=7)),
    ))
    target = selected + pd.Timedelta(days=7)
    st.caption(f"Datos de entrada del {week_label(selected)}.")
    if selected < pd.Timestamp(summary["test_from"]):
        st.caption("Esta consulta corresponde a una semana anterior al bloque final de prueba.")
    base = panel.loc[panel.week.eq(selected)].copy()
    angle = 2 * np.pi * base.week_of_year / 52.1775
    base["week_sin"], base["week_cos"] = np.sin(angle), np.cos(angle)
    model_name = summary["selected_model"]
    path = ROOT / "models" / f"{model_name}.joblib"
    if not path.exists():
        st.error("Falta el modelo semanal. Ejecuta el entrenamiento antes de consultar.")
        return
    model = load_model(model_name, path.stat().st_mtime_ns)
    features = getattr(model, "feature_names_in_", None)
    if features is None and hasattr(model, "named_steps"):
        features = getattr(model.named_steps.get("impute"), "feature_names_in_", None)
    if features is None or not set(features).issubset(base.columns):
        st.error("El modelo guardado y las columnas del panel semanal requieren una actualización conjunta.")
        return
    base["probability"] = model.predict_proba(base.loc[:, list(features)])[:, 1]
    rows = base.loc[base.cell_id.isin(geometry[0])].copy()
    result_map(rows, region, geometry)
    if st.checkbox("Comparar con el registro histórico"):
        observed = rows.target_detected_next_week.dropna()
        if observed.empty:
            st.info("El archivo histórico no cubre los siete días de esta semana objetivo.")
        else:
            st.info(f"El archivo registra al menos una detección en {int(observed.sum())} de las {len(observed)} celdas consultadas.")
    metrics_path = ROOT / "reports/model_metrics.csv"
    if metrics_path.exists():
        metrics = pd.read_csv(metrics_path)
        test = metrics.loc[metrics.model.eq(model_name) & metrics.split.eq("test")]
        if not test.empty:
            measured = test.iloc[0]
            with st.expander("Qué tan bien anticipa las detecciones"):
                st.markdown(
                    f"En la prueba histórica nacional, con un corte de **{measured.threshold:.0%}**, "
                    f"el modelo marcó aproximadamente **{measured.recall * 100:.0f} de cada 100** "
                    f"casos con detección registrada. Entre los casos que marcó, "
                    f"**{measured.precision * 100:.0f} de cada 100** coincidieron con un registro MODIS. "
                    "Cada caso corresponde a una celda y una semana."
                )
                st.caption("Estas cifras resumen el periodo de prueba nacional. El desempeño puede variar por departamento y semana.")
    rows["prediction_week"] = target
    rows["category"] = pd.cut(rows.probability, [0, .25, .50, .75, np.inf], right=False,
                              labels=["Menor", "Media", "Elevada", "Más elevada"])
    export = ["prediction_week", "cell_id", "latitude", "longitude", "probability", "category",
              "detections_1w", "detections_4w", "detections_12w", "temperature_c",
              "precipitation_mm", "relative_humidity_pct"]
    st.download_button("Descargar consulta semanal", rows[export].to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"modis_semanal_{target:%Y%m%d}.csv", mime="text/csv")
    render_yolo(base, target.strftime("%d/%m/%Y"))


def render_outlook(region, geometry):
    st.title("Escenario 2027")
    st.markdown("¿En qué semanas tenderían a concentrarse las detecciones si 2027 siguiera los patrones climáticos históricos?")
    if not PROJECTION.exists():
        st.warning("Genera el escenario con `python src/models/project_2027.py` para consultar los datos.")
        return
    projection = read_table(PROJECTION, PROJECTION.stat().st_mtime_ns)
    projection = projection.loc[projection.cell_id.isin(geometry[0])].rename(
        columns={"probability_recorded_detection": "probability"})
    weeks = sorted(projection.target_week.unique())
    selected = pd.Timestamp(st.selectbox("Semana de 2027", weeks, format_func=week_label))
    rows = projection.loc[projection.target_week.eq(selected)]
    result_map(rows, region, geometry)

    st.subheader("Cómo cambia el puntaje durante el año")
    profile = projection.groupby("target_week", as_index=False).probability.mean()
    line = alt.Chart(profile).mark_line(color="#bd5d43", strokeWidth=2.5, point=True).encode(
        x=alt.X("target_week:T", title=None, axis=alt.Axis(format="%m/%y")),
        y=alt.Y("probability:Q", title="Puntaje medio",
                scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format=".0%")),
        tooltip=[alt.Tooltip("target_week:T", title="Semana", format="%d/%m/%Y"),
                 alt.Tooltip("probability:Q", title="Puntaje medio", format=".1%")],
    )
    highlight = alt.Chart(profile.loc[profile.target_week.eq(selected)]).mark_rule(
        color="#9c7199", strokeDash=[4, 3], strokeWidth=2,
    ).encode(x="target_week:T")
    st.altair_chart((line + highlight).properties(height=205), width="stretch")
    peak = profile.loc[profile.probability.idxmax()]
    low = profile.loc[profile.probability.idxmin()]
    st.markdown(f"En **{region}**, el puntaje medio alcanza su máximo en la semana del "
                f"**{peak.target_week:%d/%m/%Y}** ({peak.probability:.1%}) y su mínimo en la del "
                f"**{low.target_week:%d/%m/%Y}** ({low.probability:.1%}).")
    st.caption("La línea promedia los puntajes de las celdas visibles. El marcador indica la semana del mapa.")

    with st.expander("Cómo interpretar el escenario", expanded=True):
        st.markdown("""
        **Qué usa.** Promedios históricos semanales de temperatura, lluvia y humedad por celda,
        junto con la época del año, la ubicación y la cobertura del suelo.

        **Qué indica el puntaje.** Un valor alto ubica a esa celda y semana entre las que el modelo
        asocia con más detecciones registradas bajo ese patrón histórico. El valor se muestra
        sin recalibración y el promedio de las celdas sirve para comparar semanas.

        **Qué queda fuera.** El escenario carece de meteorología observada de 2027 y de detecciones
        recientes de ese año. Las condiciones reales de una semana pueden diferir del promedio.
        Este mapa es una referencia estacional para registros MODIS, no una alerta de incendio.
        """)
        if PROJECTION_REPORT.exists():
            backtest = json.loads(PROJECTION_REPORT.read_text(encoding="utf-8")).get("retrospective_test")
            if backtest:
                model_ap = f"{backtest['average_precision']:.3f}".replace(".", ",")
                reference_ap = f"{backtest['seasonal_baseline_average_precision']:.3f}".replace(".", ",")
                st.caption(f"En semanas históricas reservadas, la precisión promedio (AP) del modelo fue {model_ap} "
                           f"y la de la referencia estacional fue {reference_ap}. La AP mide qué tan arriba "
                           "quedan las celdas con detecciones registradas al ordenar los puntajes.")
    export = projection.rename(columns={"probability": "probability_recorded_detection"})
    st.download_button("Descargar escenario de la región", export.to_csv(index=False).encode("utf-8-sig"),
                       file_name="modis_escenario_2027.csv", mime="text/csv")


def main():
    for path in (PANEL, SUMMARY, GRID, BOUNDARIES / "geoBoundaries-BOL-ADM0.geojson",
                 BOUNDARIES / "geoBoundaries-BOL-ADM1.geojson"):
        if not path.exists():
            st.error(f"Falta {path.relative_to(ROOT)}. Ejecuta la preparación descrita en el README.")
            return

    _, departments = load_boundaries(BOUNDARIES)
    with st.container(key="atlas-toolbar"):
        navigation, location = st.columns([2, 1], gap="large")
        with navigation:
            view = st.radio("Vista del atlas", ["Explorar", "Predicción semanal", "Escenario 2027"],
                            horizontal=True, label_visibility="collapsed")
        with location:
            region = st.selectbox("Departamento", [NATIONAL, *sorted(departments)])
    geometry = map_geometry(GRID, BOUNDARIES, region)
    if view == "Escenario 2027":
        render_outlook(region, geometry)
        return
    panel = read_table(PANEL, PANEL.stat().st_mtime_ns)
    if view == "Predicción semanal":
        render_weekly(panel, region, geometry)
    else:
        render_presentation(ROOT, panel, region, geometry)


def render_yolo(base, fecha_es):
    with st.expander("Modulo YOLO: deteccion en imagen y cotejo con la estimacion semanal"):
        st.markdown("""
        YOLO analiza una **imagen** y marca objetos o focos que reconoce. El modelo semanal de arriba analiza tablas y estima detecciones para una celda-semana. Para unir ambas evidencias, el usuario carga una imagen, indica las coordenadas que representa y la app coteja las detecciones YOLO con la probabilidad semanal de la celda mas cercana.

        En este proyecto aun faltan imagenes etiquetadas y pesos YOLO entrenados para fuego. Por eso la prediccion semanal funciona, pero no se muestra ninguna deteccion YOLO ficticia. Para habilitar el modulo se necesita un modelo compatible guardado como `models/yolo_fire.pt` y Ultralytics instalado (`pip install -r requirements-yolo.txt`).
        """)
        weights_path = ROOT / "models/yolo_fire.pt"
        image_file = st.file_uploader("Imagen para analizar con el YOLO entrenado", type=["jpg", "jpeg", "png", "tif", "tiff"], key="yolo_image")
        if not weights_path.exists():
            st.info("Estado: falta `models/yolo_fire.pt`. El repositorio tampoco contiene un conjunto de imagenes etiquetadas para entrenarlo.")
        elif image_file is not None:
            try:
                from ultralytics import YOLO
                from PIL import Image
                coord_left, coord_right = st.columns(2)
                image_lat = coord_left.number_input("Latitud central aproximada de la imagen", min_value=-23.0, max_value=-9.0, value=-16.5, step=0.1, format="%.4f")
                image_lon = coord_right.number_input("Longitud central aproximada de la imagen", min_value=-70.0, max_value=-57.0, value=-64.5, step=0.1, format="%.4f")
                image_data = Image.open(image_file).convert("RGB")
                yolo_model = YOLO(str(weights_path))
                result = yolo_model.predict(image_data, verbose=False)[0]
                annotated = result.plot()[:, :, ::-1]
                st.image(annotated, caption="Imagen anotada por el YOLO local", width="stretch")
                st.write(f"Objetos detectados: {len(result.boxes)}")
                if len(result.boxes):
                    table = []
                    for item in result.boxes:
                        class_id = int(item.cls.item())
                        table.append({"Clase": result.names[class_id], "Confianza YOLO": float(item.conf.item())})
                    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
                nearest_index = ((base.latitude - image_lat) ** 2 + (base.longitude - image_lon) ** 2).idxmin()
                nearest = base.loc[nearest_index]
                st.info(f"Estimacion semanal para la celda mas cercana ({nearest.cell_id}, {nearest.latitude:.3f}, {nearest.longitude:.3f}): **{nearest.probability:.1%}** para la semana del {fecha_es}.")
                st.caption("La confianza YOLO corresponde a la imagen y no esta calibrada como probabilidad semanal. La conexion coteja ambas salidas en la misma zona, pero no las combina en un nuevo modelo calibrado. Las coordenadas deben corresponder al centro aproximado de la imagen.")
            except ImportError:
                st.error("Instala Ultralytics con `pip install -r requirements-yolo.txt` para ejecutar el peso local.")
            except Exception as exc:
                st.error(f"No se pudo analizar la imagen con el peso local: {exc}")
        elif weights_path.exists():
            st.caption("Carga una imagen para ejecutar el detector local.")


if __name__ == "__main__":
    main()
