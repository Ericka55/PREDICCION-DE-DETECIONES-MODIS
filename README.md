# Estimación de detecciones MODIS de actividad de fuego en Bolivia

Proyecto reproducible en desarrollo. La variable objetivo actual es la **probabilidad de registrar una detección MODIS en una celda y semana futuras**. No estima incendios forestales confirmados ni ausencia real de fuego.

## Datos y resultados

- DATASET/: CSV originales (solo lectura).
- data_processed/cleaned/: Parquet normalizado.
- data_processed/integrated/sources/: límites administrativos y caché NASA POWER.
- data_processed/modeling/: panel semanal y probabilidades de modelos.
- src/: scripts de procesamiento, descarga, análisis, características y modelos.
- reports/: informes, tablas y registros de procedencia.
- figures/: figuras descriptivas, mapas históricos y evaluación.
- models/: modelos ajustados serializados.

## Reproducción

Instalar dependencias desde la raíz y luego ejecutar:

    python -m pip install -r requirements.txt
    python src/preprocessing/process_firms.py
    python src/analysis/exploratory.py
    python src/data/download_sources.py
    python src/data/extract_worldcover.py
    python src/features/build_model_table.py
    python src/analysis/geographic_maps.py
    python src/analysis/department_statistics.py
    python src/models/train_evaluate.py
    python src/analysis/prediction_map.py
    python src/models/project_2027.py
    python src/reporting/build_article.py

Para repetir el análisis con la versión de las fuentes incluida en el repositorio, usa los límites, la caché de NASA POWER y el CSV de WorldCover guardados. En esa ejecución se omiten `download_sources.py` y `extract_worldcover.py`, que consultan servicios externos.

## Interfaz de predicciones

Instala las dependencias y desde la carpeta del proyecto ejecuta:

    streamlit run app.py

La vista **Explorar** abre el atlas histórico con mapa y serie semanal. **Predicción semanal** permite elegir la semana objetivo, comparar con el registro histórico y descargar el CSV. La selección inicial usa los datos de la semana del 24 de agosto de 2026 para estimar la del 31 de agosto de 2026. **Escenario 2027** muestra los puntajes por semana y la curva estacional basada en promedios meteorológicos del histórico.

El selector de departamento se mantiene al cambiar de vista. El mapa recorta las celdas en los límites administrativos ADM1. Los puntajes y conteos de cada celda representan toda su superficie, incluidas las partes que cruzan a otro departamento.

La casilla de comparación observada se usa para análisis retrospectivo. La semana predictora del 24 de agosto sigue disponible, con la etiqueta del 31 de agosto al 6 de septiembre sin asignar porque el histórico termina el 31 de agosto. La interfaz y sus probabilidades describen registros MODIS.

La vista histórica incluye el informe del estudio. El panel YOLO de la vista semanal puede cotejar una inferencia de imagen con el puntaje de la celda más cercana cuando se dispone de un peso entrenado `models/yolo_fire.pt` y de la dependencia opcional instalada con `python -m pip install -r requirements-yolo.txt`. La confianza visual de YOLO y el puntaje semanal se muestran por separado.

La descarga de NASA POWER usa un caché por celda. Si una solicitud falla, el script registra el error y se puede volver a ejecutar para reintentar las celdas que faltan. WorldCover se lee por ventanas COG remotas y se resume a porcentajes por celda; no se descargan los mosaicos nacionales. Para la reproducibilidad, conservar source_register.json, model_table_metadata.json, métricas, hiperparámetros y las versiones de paquetes.

## Límites metodológicos

Los archivos FIRMS contienen detecciones positivas y no informan, por celda, cuántas observaciones satelitales despejadas pudieron detectar fuego. Por tanto, el cero de la etiqueta significa “sin detección en el archivo”, no “sin incendio”. Las métricas se deben interpretar como predicción de registros de detección. No publicar probabilidades como mapa de riesgo de incendios.

El archivo NRT queda fuera del entrenamiento histórico. NASA indica que los datos NRT se reemplazan por productos estándar cuando estos se procesan; mezclar ambas versiones puede introducir cambios de producto. La cobertura temporal también presenta días sin registros, que no se equiparan automáticamente con falta de observación ni con cero incendios.

NASA POWER entrega estimaciones ambientales en una malla espacial más gruesa que MODIS; se agregan a semana y se asocian a celdas alineadas a 0,5° x 0,625°. WorldCover aporta porcentajes de sus clases basado en el mapa anual de 2021; se asume estático durante el periodo, lo que no refleja cambios posteriores de cobertura.

## Resultados de esta ejecución

El protocolo conserva únicamente etiquetas de semanas completas y deja una semana de separación entre los bloques de ajuste y evaluación. El modelo se elige por precisión promedio (AP) en validación. El ajuste y la búsqueda de hiperparámetros de la evaluación espacial usan exclusivamente celdas occidentales.

Los resultados están en `reports/model_metrics.csv`, `reports/baseline_metrics.csv` y `reports/geographic_holdout_metrics.csv`. Las referencias son persistencia de la detección y frecuencia histórica nacional por semana del año, calculada con el entrenamiento. El escenario 2027 registra una prueba retrospectiva independiente de su ajuste final en `reports/projection_2027.json`. Las versiones del entorno usado se registran en `reports/environment_versions.json`.

El piloto mensual de MapBiomas y CHIRPS se documenta en `reports/mapbiomas_chirps_test_validation.md`. Los dos CSV piloto corresponden a una celda y un mes. Para construir la serie mensual, `src/features/build_burned_area_panel.py` requiere las exportaciones anuales descritas en `reports/fuentes_y_plan_de_datos.md`.
