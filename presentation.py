"""Read-aloud project guide and quick reference for the Streamlit app."""
from pathlib import Path
import joblib
import pandas as pd
import streamlit as st


@st.cache_resource(show_spinner="Cargando el modelo para la guia...")
def load_saved_model(model_path: str):
    return joblib.load(model_path)


def render_presentation(root: Path, panel: pd.DataFrame, model_name: str) -> None:
    metrics_path = root / "reports/model_metrics.csv"
    metrics = pd.read_csv(metrics_path) if metrics_path.exists() else pd.DataFrame()
    test = metrics[(metrics.model == model_name) & (metrics.split == "test")]
    valid = metrics[(metrics.model == model_name) & (metrics.split == "validation")]
    ap_test = float(test.iloc[0].pr_auc_average_precision) if len(test) else float("nan")
    recall = float(test.iloc[0].recall) if len(test) else float("nan")
    ap_valid = float(valid.iloc[0].pr_auc_average_precision) if len(valid) else float("nan")
    model = load_saved_model(str(root / "models" / f"{model_name}.joblib"))
    features = list(getattr(model, "feature_names_in_", []))

    st.markdown("""
    <div class="hero"><h1>Detecciones satelitales de actividad de fuego en Bolivia</h1>
    <p>Guia para presentar el proyecto, entender las variables y explicar cada figura.</p></div>
    """, unsafe_allow_html=True)
    st.markdown("<div class='note'><b>Idea central:</b> estimamos si se registrara una deteccion MODIS en la semana siguiente. No afirmamos que vaya a ocurrir un incendio confirmado ni generamos un mapa de riesgo.</div>", unsafe_allow_html=True)
    a, b, c, d = st.columns(4)
    a.metric("Celdas geograficas", f"{panel.cell_id.nunique():,}")
    b.metric("Horizonte", "7 dias")
    c.metric("Modelo elegido", model_name.replace("_", " ").title())
    d.metric("AP en prueba", f"{ap_test:.3f}")

    talk, variables, figures, cheat = st.tabs(["Guion para contar", "Variables", "Figuras y como leerlas", "Codigo y preguntas"])
    with talk:
        st.subheader("Puedes explicarlo asi")
        st.markdown(f"""
        > Nuestro proyecto estudia las detecciones de actividad termica registradas por MODIS y NASA FIRMS en Bolivia. Organizamos el territorio en celdas y los registros en semanas. Para cada celda usamos su historial reciente de detecciones, variables meteorologicas de NASA POWER, cobertura del suelo de ESA WorldCover y su ubicacion. Comparamos regresion logistica, Random Forest y XGBoost con separaciones temporales. Random Forest fue seleccionado por su AP de validacion de aproximadamente **{ap_valid:.3f}**. En el periodo de prueba obtuvo AP de aproximadamente **{ap_test:.3f}** y Recall de **{recall:.3f}**. La salida estima si se registrara una deteccion MODIS en la siguiente semana; no confirma incendios forestales ni ausencia de fuego.
        """)
        st.markdown("#### El recorrido en seis pasos")
        steps = [("01 · Reunir", "Registros FIRMS MODIS de Terra y Aqua."),
                 ("02 · Limpiar", "Estandarizar campos y quitar puntos fuera de Bolivia."),
                 ("03 · Integrar", "Agregar clima POWER, WorldCover y limites administrativos."),
                 ("04 · Construir", "Crear filas celda-semana con historia pasada y etiqueta futura."),
                 ("05 · Comparar", "Evaluar tres clasificadores con cortes temporales."),
                 ("06 · Consultar", "Calcular probabilidades, dibujar el mapa y descargar CSV.")]
        cols = st.columns(3)
        for i, (title, detail) in enumerate(steps):
            with cols[i % 3]:
                st.markdown(f"**{title}**")
                st.caption(detail)
        st.info(f"En el test temporal Random Forest obtuvo AP={ap_test:.3f} y Recall={recall:.3f}. AP en validacion: {ap_valid:.3f}. AP no es porcentaje de exactitud ni probabilidad de incendio.")

    with variables:
        st.subheader("Que informacion recibe el modelo")
        st.write(f"El modelo guardado se entreno con **{len(features)} variables**; la tabla muestra exactamente sus nombres.")
        meanings = {
            "latitude": ("Ubicacion", "Latitud del centro de la celda."),
            "longitude": ("Ubicacion", "Longitud del centro de la celda."),
            "year": ("Tiempo", "Ano calendario de la semana."),
            "detections_1w": ("Historial MODIS", "Registros elegibles de la semana actual."),
            "detections_4w": ("Historial MODIS", "Suma en semana actual y tres previas."),
            "detections_12w": ("Historial MODIS", "Suma de registros de las ultimas 12 semanas."),
            "frp_4w": ("Historial MODIS", "Suma de FRP de cuatro semanas; no es area quemada."),
            "frp_max_4w": ("Historial MODIS", "Mayor FRP semanal dentro de cuatro semanas."),
            "terra_4w": ("Historial MODIS", "Conteo reciente asociado a Terra."),
            "aqua_4w": ("Historial MODIS", "Conteo reciente asociado a Aqua."),
            "temperature_c": ("Clima NASA POWER", "Temperatura semanal media a dos metros."),
            "precipitation_mm": ("Clima NASA POWER", "Precipitacion semanal acumulada."),
            "relative_humidity_pct": ("Clima NASA POWER", "Humedad relativa semanal media."),
        }
        cover = {10:"arboles",20:"matorral",30:"pastizal",40:"cultivo",50:"urbano",60:"suelo desnudo/vegetacion escasa",70:"nieve/hielo",80:"agua",90:"humedal herbaceo",95:"manglar",100:"musgo/liquen"}
        rows = []
        for name in features:
            if name.startswith("landcover_"):
                code = int(name.split("_")[1])
                group, description = "ESA WorldCover 2021", f"Fraccion de la celda con {cover.get(code, 'clase ' + str(code))}."
            else:
                group, description = meanings.get(name, ("Tiempo", name))
            rows.append({"Grupo": group, "Variable": name, "Significado": description})
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        st.caption("Este Random Forest no usa week_sin ni week_cos: no estaban entre las columnas entregadas al estimador durante el entrenamiento.")

    with figures:
        st.subheader("Figuras: que muestran y como se obtuvieron")
        cards = [
            ("historical_detection_density_bolivia.png", "Detecciones historicas", "geographic_maps.py: puntos tipo 0 agrupados en bins de 0,1 grados y recortados al limite nacional."),
            ("historical_frp_bolivia.png", "FRP historica", "geographic_maps.py: suma FRP por bin; no equivale a superficie quemada."),
            ("monthly_detections.png", "Registros por mes", "exploratory.py: conteos por mes y archivo de origen."),
            ("frp_brightness.png", "FRP y brillo", "exploratory.py: histogramas recortados visualmente en el percentil 99."),
            ("feature_importance.png", "Importancia de variables", "train_evaluate.py: importancia nativa; no demuestra causalidad."),
            ("model_curves_test.png", "Comparacion de modelos", "train_evaluate.py: curvas ROC y precision-recall del test."),
            ("calibration_test.png", "Calibracion del score", "train_evaluate.py: score frente a frecuencia observada; no calibra riesgo de incendio."),
            ("heldout_detection_probability_test.png", "Mapa del periodo de prueba", "prediction_map.py: promedia predicciones y observaciones por celda."),
            ("department_detections.png", "Conteos por departamento", "department_statistics.py: asigna puntos a limites ADM1 y cuenta tipo 0."),
        ]
        for start in range(0, len(cards), 2):
            cols = st.columns(2)
            for col, (filename, title, explanation) in zip(cols, cards[start:start + 2]):
                image = root / "figures" / filename
                if image.exists():
                    col.image(str(image), caption=title, use_container_width=True)
                    col.caption(explanation)

    with cheat:
        st.subheader("Ayuda memoria: donde esta el codigo")
        code = [
            {"Etapa": "Limpieza FIRMS", "Archivo": "src/preprocessing/process_firms.py", "Punto": "load_one(): linea 18; main(): linea 37"},
            {"Etapa": "Fuentes externas", "Archivo": "src/data/download_sources.py", "Punto": "download_boundaries(): 22; fetch_cell(): 61"},
            {"Etapa": "Panel y etiqueta", "Archivo": "src/features/build_model_table.py", "Punto": "ventanas: 88-98; target: 99-100"},
            {"Etapa": "Modelos y evaluacion", "Archivo": "src/models/train_evaluate.py", "Punto": "FEATURES: 25-29; cortes: 38-41; seleccion: 90-91"},
            {"Etapa": "Prediccion y mapa", "Archivo": "app.py", "Punto": "semana: 122; predict_proba: 157; make_map(): 66-93"},
        ]
        st.dataframe(pd.DataFrame(code), hide_index=True, use_container_width=True)
        with st.expander("Como se define la etiqueta (build_model_table.py, lineas 99-100)"):
            st.code('panel["target_count_next_week"] = grouped.detection_count.shift(-1)\npanel["target_detected_next_week"] = (panel.target_count_next_week.fillna(0) > 0).astype("int8")', language="python")
            st.caption("La etiqueta vale 1 si hay al menos una deteccion registrada en la semana siguiente.")
        with st.expander("Como se selecciona el modelo (train_evaluate.py, lineas 90-91)"):
            st.code('validation_ap = {r["model"]: float(r["pr_auc_average_precision"]) for r in score_rows if r["split"] == "validation"}\nwinner = max(validation_ap, key=validation_ap.get)', language="python")
            st.caption("El ganador se decide con validacion; el periodo de prueba se reserva para medir el resultado final.")
        with st.expander("Como se genera el mapa de celdas (app.py, make_map)"):
            st.code('collection = PolyCollection(polys, array=np.asarray(values), cmap="YlOrRd", norm=Normalize(vmin=0, vmax=1))\nax.add_collection(collection)', language="python")
            st.caption("Cada poligono representa una celda; el color representa el score del modelo entre 0 y 1.")
        faqs = [
            ("Predice incendios?", "No. Predice si se registrara una deteccion MODIS tipo 0 durante los siete dias siguientes."),
            ("Que significa un cero?", "No hay una deteccion en el archivo para esa celda-semana; no confirma ausencia de fuego."),
            ("AP=0,601 significa 60,1% de aciertos?", "No. AP resume precision-recobrado en varios umbrales; no es accuracy ni riesgo."),
            ("Por que Random Forest?", "Tuvo la mayor AP en validacion; el periodo de prueba se reservo para la evaluacion final."),
            ("Como se dibujo el mapa?", "predict_proba calcula un score por celda; make_map recorta cada celda al limite y colorea el score de 0 a 1."),
            ("Que aporta YOLO?", "Detecta objetos en imagenes. Aun faltan imagenes etiquetadas y un peso models/yolo_fire.pt."),
            ("FRP es area quemada?", "No. Es potencia radiativa por deteccion y no mide directamente superficie quemada."),
        ]
        for question, answer in faqs:
            with st.expander(question):
                st.write(answer)
        st.warning("Limites: la etiqueta es una deteccion, faltan datos de oportunidad de observacion por celda y el NRT no se uso para entrenar porque no tiene Type.")
