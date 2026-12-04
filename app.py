"""Dashboard local for weekly MODIS detection estimates (not wildfire risk)."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.collections import PolyCollection
import numpy as np
import pandas as pd
import streamlit as st
from shapely.geometry import box, shape
from presentation import render_presentation


ROOT = Path(__file__).resolve().parent
PANEL_PATH = ROOT / "data_processed/modeling/weekly_detection_panel.parquet"
SUMMARY_PATH = ROOT / "reports/modeling_summary.json"
BOUNDARY_PATH = ROOT / "data_processed/integrated/sources/boundaries/geoBoundaries-BOL-ADM0.geojson"
FEATURES = [
    "latitude", "longitude", "week_sin", "week_cos", "year",
    "detections_1w", "detections_4w", "detections_12w", "frp_4w", "frp_max_4w",
    "terra_4w", "aqua_4w", "temperature_c", "precipitation_mm", "relative_humidity_pct",
    *[f"landcover_{code}_fraction" for code in [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100]],
]

st.set_page_config(page_title="Fuego observado · Bolivia", page_icon="🌿", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp { background: #f5f7f5; }
h1, h2, h3 { font-family: 'Manrope', sans-serif; color: #183b32; }
.hero { padding: 1.45rem 1.7rem; border-radius: 20px; color: white;
 background: linear-gradient(115deg,#174d3f 0%,#28765b 62%,#a1b96a 140%); margin-bottom: 1rem; }
.hero h1 { color: white; margin: 0; font-size: 2rem; }
.hero p { color: #e3f0e6; margin: .45rem 0 0; font-size: 1rem; }
.note { background: #fff7e5; border-left: 4px solid #e0a536; padding: .85rem 1rem;
 border-radius: 8px; color: #59451e; margin: .5rem 0 1rem; }
.small-muted { color: #62716b; font-size: .9rem; }
div[data-testid="stMetric"] { background: white; border: 1px solid #e3e9e4;
 padding: 15px 18px; border-radius: 14px; box-shadow: 0 2px 10px #153c2c0a; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner="Cargando el panel semanal...")
def load_data():
    panel = pd.read_parquet(PANEL_PATH)
    panel["week"] = pd.to_datetime(panel["week"])
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    boundary_json = json.loads(BOUNDARY_PATH.read_text(encoding="utf-8"))
    boundary = shape(boundary_json["features"][0]["geometry"])
    return panel, summary, boundary


@st.cache_resource(show_spinner="Preparando el modelo seleccionado...")
def load_model(name: str):
    return joblib.load(ROOT / "models" / f"{name}.joblib")


def make_map(rows: pd.DataFrame, boundary, probability_column="probability"):
    polys, values = [], []
    # Cell geometry is reconstructed from the panel grid centers: 0.5 x 0.625 degrees.
    for row in rows.itertuples():
        cell = box(row.longitude - 0.3125, row.latitude - 0.25,
                   row.longitude + 0.3125, row.latitude + 0.25).intersection(boundary)
        parts = list(cell.geoms) if cell.geom_type == "MultiPolygon" else [cell]
        for part in parts:
            if part.geom_type == "Polygon" and part.area > 0:
                polys.append(np.asarray(part.exterior.coords))
                values.append(getattr(row, probability_column))
    fig, ax = plt.subplots(figsize=(10, 8), facecolor="#ffffff")
    ax.set_facecolor("#f7faf7")
    collection = PolyCollection(polys, array=np.asarray(values), cmap="YlOrRd",
                                norm=Normalize(vmin=0, vmax=1),
                                edgecolors="#ffffff", linewidths=.35)
    ax.add_collection(collection)
    parts = list(boundary.geoms) if boundary.geom_type == "MultiPolygon" else [boundary]
    for part in parts:
        x, y = part.exterior.xy
        ax.plot(x, y, color="#345b4b", linewidth=1.1)
    ax.set_xlim(-70.5, -57.2); ax.set_ylim(-23.1, -9.3)
    ax.set_aspect("equal"); ax.set_xlabel("Longitud"); ax.set_ylabel("Latitud")
    ax.grid(alpha=.16, linestyle=":")
    cb = fig.colorbar(collection, ax=ax, fraction=.035, pad=.03)
    cb.set_label("Probabilidad estimada de registrar una detección")
    fig.tight_layout()
    return fig


def main():
    for required in [PANEL_PATH, SUMMARY_PATH, BOUNDARY_PATH]:
        if not required.exists():
            st.error(f"No encuentro {required.relative_to(ROOT)}. Ejecuta primero el flujo de preparación del proyecto.")
            st.stop()

    panel, summary, boundary = load_data()
    model_name = summary["selected_model"]
    weeks = sorted(panel["week"].drop_duplicates())

    view = st.sidebar.radio("Abrir vista", ["Presentacion para explicar", "Consultar predicciones", "Proyeccion experimental 2027"], index=0)
    if view == "Presentacion para explicar":
        render_presentation(ROOT, panel, model_name)
        st.stop()

    if view == "Proyeccion experimental 2027":
        projection_path = ROOT / "data_processed/modeling/projection_2027.csv"
        if not projection_path.exists():
            st.markdown("## Proyeccion experimental para 2027")
            st.warning("Primero genera el archivo de proyeccion ejecutando en la terminal: `python src/models/project_2027.py`.")
            st.info("Este modulo usa promedios climaticos historicos y variables estacionales. No conoce el clima ni las detecciones reales de 2027.")
            st.stop()
        projection = pd.read_csv(projection_path, parse_dates=["target_week"])
        st.markdown("## Proyeccion experimental de detecciones MODIS para 2027")
        st.markdown("<div class='note'><b>Escenario orientativo:</b> usa estacionalidad, cobertura del suelo y promedios climaticos historicos por celda. No utiliza clima observado de 2027 ni predice incendios confirmados.</div>", unsafe_allow_html=True)
        target_weeks = sorted(projection.target_week.unique())
        target_week = st.selectbox("Semana objetivo de 2027", target_weeks,
                                   format_func=lambda d: pd.Timestamp(d).strftime("Semana del %d/%m/%Y"))
        rows = projection.loc[projection.target_week.eq(pd.Timestamp(target_week))].copy()
        rows["probability"] = rows.probability_recorded_detection
        c1, c2, c3 = st.columns(3)
        c1.metric("Celdas", f"{len(rows):,}")
        c2.metric("Score medio", f"{rows.probability.mean():.1%}")
        c3.metric("Score maximo", f"{rows.probability.max():.1%}")
        left, right = st.columns([1.4, 1])
        with left:
            st.pyplot(make_map(rows, boundary), use_container_width=True)
        with right:
            top = rows.nlargest(12, "probability")[["cell_id", "latitude", "longitude", "probability"]].copy()
            top["probability"] = top.probability.map(lambda value: f"{value:.1%}")
            st.dataframe(top, hide_index=True, use_container_width=True)
        st.download_button("Descargar proyeccion 2027 completa", projection.to_csv(index=False).encode("utf-8-sig"),
                           file_name="proyeccion_detecciones_MODIS_2027.csv", mime="text/csv")
        st.caption("Los valores son scores estimados bajo supuestos climatologicos. No deben interpretarse como probabilidades calibradas de incendio ni como una alerta.")
        st.stop()

    st.markdown("""
    <div class="hero">
      <h1>Actividad de fuego observada</h1>
      <p>Explora la probabilidad de que FIRMS registre una detección MODIS por celda durante la semana siguiente.</p>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("<div class='note'><b>Lectura responsable:</b> esto estima registros satelitales, no incendios confirmados ni riesgo de incendio. Un valor bajo no significa que no haya fuego.</div>", unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("## Configurar consulta")
        st.caption(f"Modelo seleccionado: **{model_name.replace('_', ' ').title()}**")
        selected_week = st.selectbox(
            "Semana con predictores disponibles",
            weeks,
            index=len(weeks) - 1,
            format_func=lambda d: pd.Timestamp(d).strftime("Semana del %d/%m/%Y"),
            help="La predicción corresponde a los siete días inmediatamente posteriores.",
        )
        show_observed = st.checkbox("Mostrar resultado observado (solo retrospectivo)", value=False,
                                    help="Actívalo para comparar con el registro FIRMS ya incluido en el panel.")
        st.divider()
        st.markdown("**Cobertura disponible**")
        st.caption(f"Predictores semanales: {weeks[0]:%d/%m/%Y} a {weeks[-1]:%d/%m/%Y}")
        st.caption("353 celdas · malla de 0,5° × 0,625° · horizonte de 7 días")

    base = panel.loc[panel.week == pd.Timestamp(selected_week)].copy()
    if base.empty:
        st.warning("No hay datos para esa semana.")
        st.stop()
    base["week_sin"] = np.sin(2 * np.pi * base.week_of_year / 52.1775)
    base["week_cos"] = np.cos(2 * np.pi * base.week_of_year / 52.1775)
    model = load_model(model_name)
    # Always use the exact training schema saved in the fitted pipeline. The
    # panel does not store every derived feature (for example week_sin/cos),
    # and the training script may filter those out before fitting.
    fitted_features = getattr(model, "feature_names_in_", None)
    if fitted_features is None and hasattr(model, "named_steps"):
        fitted_features = getattr(model.named_steps.get("impute"), "feature_names_in_", None)
    if fitted_features is None:
        st.error("No pude recuperar del modelo las variables usadas durante el entrenamiento.")
        st.stop()
    fitted_features = list(fitted_features)
    missing_features = [name for name in fitted_features if name not in base.columns]
    if missing_features:
        st.error(f"Faltan variables requeridas por el modelo: {', '.join(missing_features)}")
        st.stop()
    base["probability"] = model.predict_proba(base.loc[:, fitted_features])[:, 1]
    target_start = pd.Timestamp(selected_week) + pd.Timedelta(days=7)
    base["prediction_week"] = target_start
    base["category"] = pd.cut(base.probability, [-0.001, .25, .5, .75, 1.001],
                               labels=["Menor", "Media", "Elevada", "Más elevada"])

    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    fecha_es = f"{target_start.day} de {meses[target_start.month - 1]} de {target_start.year}"
    st.markdown(f"### Estimación para la semana del {fecha_es}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Celdas evaluadas", f"{len(base):,}")
    c2.metric("Probabilidad media", f"{base.probability.mean():.1%}")
    c3.metric("Celdas ≥ 50%", f"{(base.probability >= .5).sum():,}")
    c4.metric("Máxima probabilidad", f"{base.probability.max():.1%}")

    left, right = st.columns([1.5, 1])
    with left:
        st.markdown("#### Mapa por celda")
        st.pyplot(make_map(base, boundary), use_container_width=True)
    with right:
        st.markdown("#### Celdas con mayor probabilidad")
        top = base.sort_values("probability", ascending=False).head(12).copy()
        top["probability"] = top.probability.map(lambda x: f"{x:.1%}")
        top = top.rename(columns={"cell_id": "Celda", "latitude": "Lat.", "longitude": "Lon.",
                                 "probability": "Prob.", "detections_4w": "Det. 4 sem."})
        st.dataframe(top[["Celda", "Lat.", "Lon.", "Prob.", "Det. 4 sem."]],
                     hide_index=True, use_container_width=True)
        st.markdown("#### Distribución de probabilidades")
        hist, bins = np.histogram(base.probability, bins=np.linspace(0, 1, 11))
        hist_df = pd.DataFrame({"Rango de probabilidad": [f"{bins[i]:.0%}–{bins[i+1]:.0%}" for i in range(10)],
                                "Celdas": hist})
        st.bar_chart(hist_df.set_index("Rango de probabilidad"), color="#3b8061", height=220)

    if show_observed:
        observed = base.target_detected_next_week
        st.markdown("#### Comparación retrospectiva")
        st.info(f"En el panel histórico, {int(observed.sum())} de {len(observed)} celdas tuvieron al menos una detección registrada en esa semana ({observed.mean():.1%}). Este dato sirve para evaluación retrospectiva; no estaba disponible al momento de emitir una predicción operativa.")

    st.markdown("#### Descargar resultados")
    export_cols = ["prediction_week", "cell_id", "latitude", "longitude", "probability", "category",
                   "detections_1w", "detections_4w", "detections_12w", "temperature_c",
                   "precipitation_mm", "relative_humidity_pct"]
    csv = base[export_cols].to_csv(index=False).encode("utf-8-sig")
    st.download_button("Descargar predicciones CSV", csv,
                       file_name=f"predicciones_detecciones_{target_start:%Y%m%d}.csv",
                       mime="text/csv", type="primary")
    st.caption("Categorías visuales orientativas: menor <25%, media 25–50%, elevada 50–75%, más elevada ≥75%. La probabilidad estima el registro de detecciones en una celda-semana, no la probabilidad de incendio.")

    st.divider()
    with st.expander("Que hace el proyecto y donde esta en el codigo", expanded=True):
        st.markdown("""
        **Pregunta del modelo:** dada una celda y una semana con datos, estima la probabilidad de que FIRMS registre al menos una deteccion MODIS tipo 0 en esa celda durante los siete dias siguientes.

        **Variables que usa**

        | Grupo | Variables | Que representan |
        |---|---|---|
        | Ubicacion y tiempo | latitud, longitud, ano, seno/coseno de semana | Posicion geografica y estacionalidad |
        | Historial | detecciones de 1, 4 y 12 semanas; FRP suma/maximo de 4 semanas; conteos Terra/Aqua | Actividad MODIS registrada recientemente |
        | Clima NASA POWER | temperatura, precipitacion y humedad relativa semanal | Condiciones ambientales agregadas a la celda |
        | ESA WorldCover 2021 | fraccion de 11 clases de cobertura | Composicion de cobertura del suelo por celda |

        **Recorrido del codigo**

        1. `src/preprocessing/process_firms.py`, linea 37 en adelante: limpia y normaliza los CSV FIRMS.
        2. `src/data/download_sources.py`, lineas 22–71: obtiene limites y meteorologia; `src/data/extract_worldcover.py`, linea 27 en adelante: resume las clases WorldCover.
        3. `src/features/build_model_table.py`, lineas 88–109: agrega a celdas-semana, construye variables historicas y etiqueta la semana siguiente.
        4. `src/models/train_evaluate.py`, lineas 25–29 y 31 en adelante: define variables, compara modelos y guarda metricas; lineas 90–91 elige el ganador por AP de validacion.
        5. `app.py`, lineas 122–157: recibe la semana, selecciona las variables guardadas en el estimador y ejecuta `predict_proba` por celda.
        6. `src/analysis/prediction_map.py`, linea 25 en adelante: genera el mapa retrospectivo del periodo de prueba; no es el mapa dinamico de esta consulta.

        **Importante:** el cero de la etiqueta significa que el archivo no contiene una deteccion para esa celda-semana. No confirma ausencia de fuego. La prediccion es de registros MODIS, no de incendios confirmados ni de riesgo.
        """)

    with st.expander("Figuras del proyecto: que muestran y como se obtuvieron"):
        st.markdown("Las imagenes de abajo son resultados guardados en `figures/`. La figura dinamica de arriba se dibuja con las probabilidades calculadas para la semana seleccionada.")
        figure_cards = [
            ("historical_detection_density_bolivia.png", "Detecciones historicas dentro de Bolivia. `src/analysis/geographic_maps.py`: agrupa los puntos FIRMS tipo 0 en celdas de 0,1 grados y los recorta al limite nacional."),
            ("historical_frp_bolivia.png", "Suma de FRP por celda historica. Mismo script; suma la potencia radiativa reportada por deteccion."),
            ("monthly_detections.png", "Registros MODIS por mes y archivo. `src/analysis/exploratory.py`: conteo mensual separado por archivo de origen."),
            ("frp_brightness.png", "Distribucion de FRP y temperatura de brillo. `src/analysis/exploratory.py`: histogramas que limitan el eje al percentil 99 para hacer visible la distribucion principal."),
            ("feature_importance.png", "Variables mas influyentes para Random Forest. `src/models/train_evaluate.py`: importancia nativa del modelo; es asociacion predictiva, no causalidad."),
            ("model_curves_test.png", "Curvas ROC y Precision-Recall de los tres modelos en el conjunto temporal de prueba. `src/models/train_evaluate.py`."),
            ("calibration_test.png", "Probabilidad predicha frente a frecuencia observada en grupos de prueba. `src/models/train_evaluate.py`; evalua la etiqueta de deteccion, no riesgo de incendio."),
            ("heldout_detection_probability_test.png", "Mapa agregado del periodo de prueba. `src/analysis/prediction_map.py`: promedia predicciones y observaciones por celda; no es una prediccion para la semana elegida arriba."),
            ("department_detections.png", "Conteos historicos por departamento. `src/analysis/department_statistics.py`: asigna los puntos a limites ADM1 y cuenta registros tipo 0."),
        ]
        for start in range(0, len(figure_cards), 3):
            cols = st.columns(3)
            for col, (filename, caption) in zip(cols, figure_cards[start:start + 3]):
                path = ROOT / "figures" / filename
                with col:
                    if path.exists():
                        st.image(str(path), use_container_width=True)
                        st.caption(caption)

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
                st.image(annotated, caption="Imagen anotada por el YOLO local", use_container_width=True)
                st.write(f"Objetos detectados: {len(result.boxes)}")
                if len(result.boxes):
                    table = []
                    for item in result.boxes:
                        class_id = int(item.cls.item())
                        table.append({"Clase": result.names[class_id], "Confianza YOLO": float(item.conf.item())})
                    st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True)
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
