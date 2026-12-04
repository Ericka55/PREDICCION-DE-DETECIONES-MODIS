# Fuentes de datos y plan para fortalecer la estimacion de actividad de fuego

Fecha de consulta de fuentes: 3 de diciembre de 2026.

## Estado de los datos que ya estan en el proyecto

- `DATASET/fire_archive_M-C61_853824.csv`: 547.700 registros; 1 de noviembre de 2020 a 31 de agosto de 2026. Se observaron versiones 6.03 y 61.03 en el campo de version. Antes de ampliar el historial hay que conservar y documentar esta diferencia de producto.
- `DATASET/fire_nrt_M-C61_853824.csv`: datos NRT del 1 de septiembre al 19 de noviembre de 2026. El NRT no tiene el campo `type` usado para excluir fuentes estaticas en la serie historica, por lo que no se debe mezclar automaticamente con las etiquetas de entrenamiento.
- El panel semanal utilizado para entrenar cubre del 2 de noviembre de 2020 al 24 de agosto de 2026, 304 semanas y 353 celdas.
- NASA POWER aporta temperatura, precipitacion y humedad relativa para las 353 celdas, en el periodo disponible del panel.
- Ya existen limites de Bolivia y de sus departamentos (ADM0/ADM1), y una composicion de cobertura ESA WorldCover 2021 por celda.

## Fuentes que conviene incorporar

| Prioridad | Datos | Para que sirven | Acceso y observaciones |
|---|---|---|---|
| 1 | Archivo historico NASA FIRMS MODIS y, con cuidado, VIIRS | Ampliar las etiquetas de detecciones observadas y comprobar temporadas distintas. | [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/). El archivo MODIS comienza en 2000; la descarga historica/API puede requerir una cuenta y MAP_KEY. Mantener sensores/productos identificados y evaluar cambios de version. |
| 2 | MapBiomas Bolivia Fuego, area quemada mensual | Crear un objetivo mensual de superficie quemada, distinto a contar focos termicos. | [Assets de MapBiomas Bolivia en GEE](https://bolivia.mapbiomas.org/downloads/assets-en-google-earth-engine/): Coleccion 1, producto `Area quemada mensual`, serie 1995-2025. Requiere una cuenta de Google Earth Engine para exportar el asset. Es una opcion fuerte para redefinir el articulo. |
| 3 | Precipitacion CHIRPS v3 | Crear lluvia acumulada y anomalias antecedente con historia desde 1981. | [Climate Hazards Center](https://www.chc.ucsb.edu/data/chirps3) y [repositorio de datos](https://data.chc.ucsb.edu/products/CHIRPS/v3.0/). Resolucion 0,05 grados; elegir pentad y producto final, recortar Bolivia y descargar 1995-2025 para empezar. No descargar los GeoTIFF diarios globales completos. |
| 4 | MapBiomas Bolivia, cobertura anual | Sustituir WorldCover 2021 fijo por cobertura y cambio anual. | [Cobertura MapBiomas](https://bolivia.mapbiomas.org/iniciativas-y-productos/cobertura-y-uso-del-suelo/cobertura/) y [assets GEE](https://bolivia.mapbiomas.org/downloads/assets-en-google-earth-engine/). La Coleccion 4 cubre 1985-2025; el GeoTIFF directo esta temporalmente suspendido, por lo que se accede por GEE. |
| 5 | Pronostico meteorologico operativo | Para prediccion semanal futura, alimentar el modelo con lluvia, temperatura, humedad y viento pronosticados para el horizonte, no con promedios inventados. | [CHIRPS-GEFS](https://www.chc.ucsb.edu/data/chirps-gefs) publica lluvia pronosticada de 1 a 16 dias. [ECMWF](https://www.ecmwf.int/en/forecasts/documentation-and-support) ofrece rangos distintos, incluyendo subsemanal y estacional; lo estacional informa tendencias agregadas, no el tiempo diario exacto de todo 2027. |
| 6 | Terreno y factores humanos | Mejorar la ubicacion de areas susceptibles: elevacion/pendiente, caminos, poblacion, actividad agropecuaria y cambio de bosque. | Incorporar solo capas con fecha, licencia y escala documentadas; probar cada grupo en validacion temporal antes de conservarlo. Los limites ADM1 ya estan descargados para resumir por departamento. |

## Como responder el articulo

Conviene presentar dos tareas separadas:

1. **Opcion recomendada para un articulo mas distinguible:** estudiar el area quemada mensual por celda/departamento con MapBiomas Fuego (1995-2025), lluvia antecedente CHIRPS y cobertura anual MapBiomas. Entrenar con anos anteriores y reservar anos completos al final para prueba. La etiqueta seria superficie/cicatriz mapeada, no deteccion de foco.
2. **Comparacion complementaria:** mantener el modelo semanal FIRMS como un objetivo separado y no mezclarlo con area quemada. Esto permite estudiar si un modelo de detecciones sirve para monitorear, y si el modelo de area quemada describe mejor impactos ya ocurridos.
3. **Perspectiva futura:** generar un pronostico semanal solo cuando haya pronostico meteorologico disponible para el horizonte y archivar las entradas antes de observar el resultado. Para 2027 anual, dar una perspectiva de temporada con incertidumbre; no afirmar que una celda concreta tendra un incendio en una fecha precisa. Los promedios historicos del modulo `project_2027.py` son una climatologia experimental, no una evaluacion de pronostico.

Para que el resultado sea defendible, comparar contra una climatologia simple y contra persistencia, reportar Average Precision junto con Precision-Recall, calibracion y desempeno por ano/departamento; separar siempre deteccion satelital, area quemada e incendio confirmado. Los ceros FIRMS significan que no hay deteccion registrada, no prueban ausencia de fuego.

## Articulos relacionados

1. **Bustillo Sanchez, Tonini, Mapelli y Fiorucci (2021), “Spatial Assessment of Wildfires Susceptibility in Santa Cruz (Bolivia) Using Random Forest”, Geosciences 11(5), 224.** Estudia susceptibilidad espacial en Santa Cruz con areas quemadas MODIS de 2010-2019, factores de topografia, ecorregiones y cobertura; utiliza Random Forest y separa 2017-2019 para evaluacion. Es el antecedente boliviano revisado por pares mas cercano para los mapas espaciales. No es un pronostico semanal nacional. [Articulo y DOI](https://doi.org/10.3390/geosciences11050224).

2. **Cuellar Flores (2026), “Predicting next-week VIIRS fire detections in Bolivia: a reproducible benchmark with temporal and geographic evaluation”, preprint de arXiv.** Es el antecedente mas parecido a la pregunta semanal nacional: VIIRS, celdas, siguiente semana, comparacion temporal/geografica y calibracion. Informa LightGBM calibrado con AP 0,323 en prueba temporal 2023-2025 frente a climatologia 0,167; el propio trabajo aclara que predice detecciones satelitales y no incendios individuales. Es un preprint, no asumirlo como revisado por pares ni copiar sus metricas como resultados de este proyecto. [Preprint](https://arxiv.org/abs/2611.08539) y [repositorio de codigo/datos](https://github.com/Cupesi/bolivia-fire).

3. **Cotrina Ruiz y Rodriguez-Montellano (2025), “Transformacion de los patrones de incendios forestales en Bolivia (2001-2024): un analisis multitemporal con datos satelitales”, Acta Nova.** Aporta contexto nacional de patrones temporales, departamentos y cobertura afectada mediante area quemada MODIS y MapBiomas; es analisis multitemporal, no un modelo predictivo semanal. [Articulo](https://doi.org/10.35319/acta.nova.2025132).

4. **“Global data-driven prediction of fire activity” (Nature Communications, 2025).** Referencia metodologica global sobre estimar actividad de fuego desde MODIS integrando clima, combustible y factores de ignicion. [Articulo](https://www.nature.com/articles/s41467-025-58097-7).

## Nota sobre adquisicion desde este entorno

La conexion directa desde la terminal de este entorno no pudo conectarse al repositorio UCSB en la comprobacion de acceso. Por ello esta nota registra enlaces y pasos de adquisicion, pero no afirma que se haya descargado CHIRPS, MapBiomas ni nuevos archivos FIRMS. FIRMS requiere una MAP_KEY gratuita para consultar su API; los assets de MapBiomas requieren una cuenta GEE. La pagina de descarga GeoTIFF de MapBiomas indica que esa funcion esta temporalmente suspendida y recomienda los assets GEE.

## Exportar el asset de fuego mensual que proporciono el usuario

Asset de entrada: `projects/mapbiomas-public/assets/bolivia/fire/collection1/mapbiomas_bolivia_fire_collection1_monthly_burned_v1`.

El asset verificado por el usuario tiene 31 bandas anuales, `burned_monthly_1995` a `burned_monthly_2025`; cada píxel almacena el mes de quema (1–12). El script `src/data/export_mapbiomas_burned_monthly.js` está ahora en modo diagnóstico: reconstruye los 353 polígonos de celda desde sus límites, los recorta con ADM0, asigna departamento por mayor intersección y compara enero, julio y diciembre de 2025 a la escala nativa (~30 m) y a 1 km. Imprime resultados nacionales y por celda, área de unión/posible solapamiento y controles de límites. No crea tareas de exportación.

### Pasos para ejecutar el diagnóstico en GEE

1. Abrir `https://code.earthengine.google.com/` e iniciar sesion con una cuenta habilitada para Earth Engine.
2. Los assets ya cargados para este proyecto son `projects/agrovista-500702/assets/power_grid_cells`, `projects/agrovista-500702/assets/geoBoundaries-BOL-ADM0` y `projects/agrovista-500702/assets/geoBoundaries-BOL-ADM1`; sus IDs están configurados en el script.
3. Abrir el archivo en Code Editor y pulsar **Run**. Revisar en **Console** la proyección/escala y que haya 353 celdas y 9 departamentos.
4. Para enero, julio y diciembre de 2025, comparar hectáreas nativas y aproximadas a 1 km, tanto a nivel nacional como por celda. Contrastar la suma por celdas con el total nacional y revisar las celdas que excedan su propia superficie.
5. No crear exportaciones históricas hasta revisar esos diagnósticos y documentar las diferencias observadas. Una vez integrados, los valores son área quemada observada, no un pronóstico de incendios futuros.

El diagnóstico de GEE no se ha ejecutado desde este entorno. La comprobación local solo confirmó la sintaxis JavaScript; no produce cifras de superficie ni valida el resultado geoespacial. No hay CSV exportados todavía.
