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
    python src/reporting/build_article.py

## Interfaz de predicciones

Instala las dependencias y desde la carpeta del proyecto ejecuta:

    streamlit run app.py

La app abre primero la vista de presentación, con un guion, variables, figuras explicadas y referencias al código. En el selector lateral cambia a "Consultar predicciones" para elegir una semana disponible; la app calcula la probabilidad de registrar una detección MODIS en cada celda durante los siete días siguientes y ofrece mapa, tabla y CSV. La selección inicial usa la última semana del panel (24 de agosto de 2026), para estimar la semana del 31 de agosto de 2026. Para consultar semanas posteriores actualiza los datos y reconstruye el panel.

La casilla de comparación observada es solo para análisis retrospectivo. La interfaz y sus probabilidades describen registros MODIS, no incendios confirmados ni riesgo de incendio.

La interfaz tambien contiene una seccion metodologica con variables, rutas del codigo y figuras comentadas. El panel YOLO esta preparado para cotejar una inferencia de imagen con la probabilidad semanal de una celda cercana, pero queda inactivo hasta disponer de imagenes etiquetadas, un peso entrenado `models/yolo_fire.pt` e instalar la dependencia opcional con `python -m pip install -r requirements-yolo.txt`. La confianza visual de YOLO y la probabilidad semanal se muestran por separado; no existe aun un modelo fusionado/calibrado.

La descarga de NASA POWER usa un caché por celda. Si una solicitud falla, el script registra el error y se puede volver a ejecutar para reintentar las celdas que faltan. WorldCover se lee por ventanas COG remotas y se resume a porcentajes por celda; no se descargan los mosaicos nacionales. Para la reproducibilidad, conservar source_register.json, model_table_metadata.json, métricas, hiperparámetros y las versiones de paquetes.

## Límites metodológicos

Los archivos FIRMS contienen detecciones positivas y no informan, por celda, cuántas observaciones satelitales despejadas pudieron detectar fuego. Por tanto, el cero de la etiqueta significa “sin detección en el archivo”, no “sin incendio”. Las métricas se deben interpretar como predicción de registros de detección. No publicar probabilidades como mapa de riesgo de incendios.

El archivo NRT queda fuera del entrenamiento histórico. NASA indica que los datos NRT se reemplazan por productos estándar cuando estos se procesan; mezclar ambas versiones puede introducir cambios de producto. La cobertura temporal también presenta días sin registros, que no se equiparan automáticamente con falta de observación ni con cero incendios.

NASA POWER entrega estimaciones ambientales en una malla espacial más gruesa que MODIS; se agregan a semana y se asocian a celdas alineadas a 0,5° x 0,625°. WorldCover aporta porcentajes de sus clases basado en el mapa anual de 2021; se asume estático durante el periodo, lo que no refleja cambios posteriores de cobertura.

## Resultados de esta ejecución

Con la etiqueta observacional y el corte temporal documentado, Random Forest obtuvo AP 0,601 y Recall 0,695 en la prueba reciente; la prueba geografica oriental tuvo AP 0,591 para Random Forest y 0,603 para XGBoost. Los detalles completos, curvas, matrices de confusion y limitaciones estan en reports/model_metrics.csv, reports/geographic_holdout_metrics.csv, reports/articulo_investigacion.md y el PDF/DOCX correspondientes. Estos numeros no miden el riesgo de incendios confirmados.
