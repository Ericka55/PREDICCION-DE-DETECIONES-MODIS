# Predicción temporal de detecciones MODIS de actividad de fuego en Bolivia con variables ambientales

**Tipo de estudio:** análisis exploratorio y evaluación de modelos para actividad de fuego detectada.  
**Alcance:** este estudio no produce etiquetas de incendios forestales confirmados ni un mapa de riesgo de incendios.

## Resumen

Se evaluo si los registros historicos MODIS, junto con variables meteorologicas y cobertura terrestre, permiten anticipar una deteccion de actividad de fuego en la misma celda durante la semana siguiente. Se analizaron 562.520 registros MODIS dentro del limite oficial de Bolivia entre noviembre de 2020 y noviembre de 2026. Para el modelado se utilizo el archivo historico; se excluyeron 2.719 registros de tipos distintos a fuego de vegetacion presunto y no se incorporo el archivo cercano al tiempo real (NRT). Se construyeron 107.312 observaciones celda-semana en 353 celdas y 304 semanas. El conjunto temporal de prueba tuvo una prevalencia de deteccion de 16,8%. Random Forest fue seleccionado en validacion por AP = 0,747; en prueba obtuvo AP = 0,601, ROC-AUC = 0,879, Recall = 0,695 y Brier = 0,116. En la prueba espacial oriental obtuvo AP = 0,591. La falta de capas de oportunidad de observacion impide interpretar los ceros como ausencia de fuego y los resultados como riesgo forestal.

**Palabras clave:** MODIS; NASA FIRMS; actividad de fuego detectada; NASA POWER; WorldCover; validación temporal; Bolivia.

## 1. Introducción

Los sensores satelitales permiten localizar píxeles con actividad térmica, pero una detección no identifica necesariamente un incendio forestal confirmado. Los productos MODIS informan centros de píxeles de aproximadamente 1 km que pueden contener una o más fuentes de calor; además, el algoritmo puede registrar volcanes y otras anomalías térmicas [1,2]. La detección depende de las condiciones de observación: nubes, humo, tamaño e intensidad del fuego, hora de pasada y obstrucción por el dosel pueden impedir que un incendio sea observado [2].

Una predicción de riesgo de ocurrencia requiere etiquetas de incendios confirmados y negativos asociados a oportunidades adecuadas de observación. En ausencia de estas capas, resulta más prudente estudiar si el sistema puede predecir nuevas detecciones registradas, manteniendo explícita la diferencia entre proceso físico y proceso de observación. El trabajo compara regresión logística, Random Forest y XGBoost mediante particiones temporales y una prueba espacial suplementaria. La evaluación bloqueada por estructura temporal y espacial reduce la dependencia entre entrenamiento y prueba [6].

## 2. Problema y objetivos

**Pregunta:** ¿En qué medida las detecciones MODIS históricas y las condiciones ambientales disponibles permiten anticipar que se registre al menos una detección MODIS de fuego de vegetación presunto en una celda durante la siguiente semana?

El objetivo general fue construir y evaluar modelos de clasificación para esa etiqueta observacional. Los objetivos específicos fueron auditar los archivos FIRMS; integrar meteorología diaria NASA POWER, cobertura ESA WorldCover 2021 y límites administrativos; comparar tres clasificadores con cortes temporales; y examinar la generalización a un bloque geográfico no utilizado durante el ajuste.

## 3. Materiales y métodos

### 3.1 Datos satelitales y auditoría

El archivo fire_archive_M-C61_853824.csv contiene 547.700 registros y 15 columnas, del 1 de noviembre de 2020 al 31 de agosto de 2026. El archivo fire_nrt_M-C61_853824.csv contiene 15.868 registros y 14 columnas, del 1 de septiembre al 19 de noviembre de 2026. Ambos corresponden a MODIS y contienen observaciones de Terra y Aqua. No se encontraron registros VIIRS ni Landsat. No hubo valores nulos ni duplicados exactos dentro de cada archivo. Las coordenadas observadas estuvieron entre −22,86° y −9,69° de latitud y −69,56° y −57,47° de longitud; todas quedaron dentro de la envolvente geográfica de control, y ninguna detección quedó fuera de la cuadrícula administrativa usada para el modelado.

El archivo histórico tiene 2.010 fechas con registros y 120 días calendario sin registros entre sus extremos. Un día sin fila no permite distinguir falta de observación de ausencia de detecciones. Todas las coordenadas estuvieron dentro de una envolvente aproximada de Bolivia; al contrastarlas con el límite nacional ADM0, 1.015 registros históricos y 33 NRT quedaron fuera. Se excluyeron de los análisis nacionales 1.013 detecciones históricas de tipo 0 y dos de tipo 2. La variable Type aparece solo en el archivo histórico: antes de la exclusión geográfica, 544.979 filas tenían código 0, 2.701 código 2 y 20 código 1. NASA interpreta 0 como fuego de vegetación presunto, 1 como volcán activo y 2 como otra fuente estática terrestre; se excluyeron además los códigos 1 y 2 dentro del límite nacional [1]. Se retuvieron todas las clases de confianza: 31.539 bajas (<30), 290.704 nominales (30 a <80) y 225.457 altas (≥80), de acuerdo con la guía MODIS [2].

La columna Version contiene los códigos 6.03 en 2020–2022 y 61.03 desde 2023 en el archivo histórico, además de 6.1NRT en el archivo NRT. La documentación FIRMS explica que Version identifica colección y proceso de distribución (estándar, NRT, RT, URT), pero no se halló en los CSV un diccionario que vincule inequívocamente los códigos 6.03 y 61.03 con sus metadatos de granule [1]. Este cambio coincide con un límite temporal y es una posible fuente de falta de homogeneidad. Se conserva como limitación pendiente de verificación; no se afirma equivalencia de producto.

### 3.2 Fuentes ambientales y geográficas

Se descargaron por API datos diarios NASA POWER para 353 puntos de la cuadrícula boliviana, del 1 de noviembre de 2020 al 31 de agosto de 2026: T2M (temperatura media a 2 m), PRECTOTCORR (precipitación corregida) y RH2M (humedad relativa a 2 m). POWER ofrece datos diarios en sus resoluciones de origen, dependientes del parámetro [3,4]. Los datos se solicitaron en UTC, se agregaron a semana y no presentaron valores faltantes en el panel.

Se usaron los límites nacionales y departamentales geoBoundaries, derivados de GeoBolivia y representativos de 2015 [5]. Para cobertura terrestre se leyeron ventanas remotas de los COG de ESA WorldCover 10 m 2021 v200; no se descargaron los mosaicos completos. Por celda se calcularon proporciones de 11 clases a partir de una lectura remuestreada por modo, aproximadamente a 1 km. WorldCover proporciona mapas para los años 2020 y 2021, elaborados con versiones de algoritmo diferentes; el mapa 2021 se trató como covariable estática para todo el periodo [7,12].

### 3.3 Unidad de análisis, etiqueta y predictores

La unidad fue una celda geográfica de 0,5° de latitud por 0,625° de longitud, seleccionada si intersectaba Bolivia. Esta escala aproxima la malla meteorológica y evita sugerir precisión espacial mayor que la disponibilidad ambiental. Cada semana inicia el lunes. La variable objetivo vale 1 si se registra al menos una detección de tipo 0 durante los siete días de la semana siguiente, y 0 si el archivo no contiene una detección de tipo 0 en esa celda-semana. El cero significa exclusivamente “sin detección registrada”; no confirma ausencia de fuego.

La unidad de prediccion se puede escribir como una pareja de celda y semana, identificada por c y t. El modelo recibe informacion conocida hasta la semana t y estima p(c,t+1), es decir, la probabilidad de que FIRMS registre al menos una deteccion elegible en esa misma celda durante los siete dias siguientes. En el panel, la etiqueta vale 1 si el conteo de la semana siguiente es mayor que cero y vale 0 en caso contrario. Este cero significa que no existe un registro en el archivo, no que se comprobo ausencia de fuego.

El Random Forest guardado se entreno con 24 variables. El esquema exacto se puede consultar en el objeto serializado y en la pestaña Variables de la interfaz. Las variables geograficas y de calendario son latitude, longitude y year. Las variables de historial MODIS son detections_1w, detections_4w y detections_12w, que representan conteos en ventanas de una, cuatro y doce semanas; frp_4w, que suma la potencia radiativa reportada en cuatro semanas; frp_max_4w, que conserva la mayor FRP semanal de esa ventana; y terra_4w y aqua_4w, que cuentan por separado registros recientes de los satelites Terra y Aqua.

Las tres variables ambientales son temperature_c, la temperatura semanal media; precipitation_mm, la precipitacion acumulada semanal; y relative_humidity_pct, la humedad relativa semanal media. Las once variables landcover_*_fraction expresan la proporcion de cada clase ESA WorldCover 2021 dentro de la celda: arboles, matorral, pastizal, cultivo, urbano, suelo desnudo o vegetacion escasa, nieve o hielo, agua permanente, humedal herbaceo, manglar, y musgo o liquen.

Una particularidad reproducible del entrenamiento es que el panel no contenia las columnas week_sin ni week_cos cuando la lista de predictores fue filtrada contra las columnas disponibles. Por ello estas dos variables no entraron al Random Forest final, aunque se calculan despues en el script. El modelo incluye el ano, las coordenadas, el historial, el clima y la cobertura. La interfaz toma el esquema directamente del estimador guardado para no pasarle columnas diferentes.

### 3.4 Diseño experimental

El panel contiene 107.312 filas, 353 celdas y 304 semanas; 26.814 etiquetas positivas (25,0%). Se dividió por tiempo en entrenamiento inicial (hasta la semana del 18 de noviembre de 2024), validación intermedia (25 de noviembre de 2024–6 de octubre de 2025) y prueba reciente (13 de octubre de 2025–24 de agosto de 2026). Las semanas fueron indivisibles en los pliegues. La búsqueda usó dos pliegues temporales expansivos; el promedio de precisión (AP, área bajo Precision–Recall) en validación seleccionó el modelo. El conjunto de prueba no participó en esa selección.

La regresión logística se estandarizó y ponderó por clase; Random Forest utilizó ponderación balanceada por submuestra [8]; XGBoost ajustó el peso positivo a la proporción del entrenamiento [9]. Los parámetros elegidos fueron C=10 para regresión logística; 100 árboles y profundidad 14 para Random Forest; 200 árboles, profundidad 3 y tasa de aprendizaje 0,05 para XGBoost. En los dos pliegues temporales, la AP media fue 0,8241, 0,8683 y 0,8677, respectivamente. Para matrices de confusión se fijó umbral 0,5. Se reportaron Accuracy, Precision, Recall, F1, ROC-AUC, AP, Brier y matrices de confusión. AP se interpreta junto con la prevalencia por su utilidad ante desequilibrio; ROC-AUC por sí sola no basta [10]. Se generó una curva de calibración y se reportó Brier, sin recalibrar las probabilidades.

Como evaluación geográfica suplementaria, las celdas al este de la longitud mediana (−65,3125°) se reservaron completamente del entrenamiento; se midió su desempeño durante el mismo periodo temporal de prueba. No se trata de validación de incendios confirmados, sino de transferencia espacial de detecciones registradas.

### 3.5 Como interpretar el diseno de evaluacion

La separacion temporal simula la situacion de entrenar con el pasado y evaluar en semanas posteriores. El entrenamiento usa semanas anteriores al 25 de noviembre de 2024. La validacion comprende desde el 25 de noviembre de 2024 hasta el 6 de octubre de 2025; se usa para elegir entre modelos. La prueba empieza el 13 de octubre de 2025 y termina el 24 de agosto de 2026. No se usa para escoger hiperparametros ni ganador. En cada particion, una semana completa permanece junta para que observaciones de celdas distintas de la misma semana no queden repartidas entre entrenamiento y prueba.

La precision promedio (AP) resume como se ordenan positivos y negativos al recorrer distintos umbrales. Es especialmente informativa cuando la proporcion de positivos y negativos no es igual. No es el porcentaje de aciertos y tampoco significa que la probabilidad asignada a una celda sea una probabilidad de incendio. La prevalencia es la proporcion de filas positivas; en el test fue 0,168, por lo que un sistema sin capacidad de ordenamiento tendria AP cercana a esa referencia.

Con umbral 0,5 se convierte cada score en una decision binaria para calcular Precision, Recall, F1 y Accuracy. Precision responde: entre las celdas que el modelo marco, que proporcion tuvo una deteccion registrada? Recall responde: de las celdas que si tuvieron registro, que proporcion marco el modelo? En este estudio, Precision 0,517 indica que cerca de la mitad de las predicciones positivas coincidieron con la etiqueta observada; Recall 0,695 indica que se recupero alrededor de siete de cada diez positivos registrados. Los falsos positivos son errores respecto a la etiqueta de registro, no pruebas de que no hubiera un incendio real.

ROC-AUC resume la capacidad de ordenar un positivo por encima de un negativo a traves de umbrales; no fija por si misma un punto de operacion. Brier es el error cuadratico medio entre probabilidades y etiquetas 0/1; valores menores son mejores para esa etiqueta, pero no validan riesgo de incendio. La evaluacion geografica separa las celdas orientales del entrenamiento y las evalua en el periodo temporal de prueba. Es una prueba de transferencia espacial complementaria, no validacion independiente por departamento ni por incendios confirmados.

## 4. Resultados

### 4.1 Descripción de detecciones y fuentes

En el histórico, la FRP tuvo mediana de 22,6 MW y percentil 99 de 425,5 MW; se observaron máximos de 10.126,5 MW. La temperatura de brillo tuvo mediana de 322,2 K y percentil 99 de 397,5 K. La media y la cola larga de FRP reflejan una distribución asimétrica entre detecciones, no una medida de superficie quemada. Terra aportó 241.486 registros y Aqua 306.214 en el archivo histórico. El panel tuvo 0% de filas sin meteorología y 0% de celdas sin resumen WorldCover.

Por asignación a límites departamentales, Santa Cruz reunió 337.834 registros de tipo 0 (62,106%) y Beni 162.265 (29,830%); juntos suman 91,936% de los 543.966 registros de tipo 0 dentro del limite nacional. Son conteos de detecciones del periodo completo, no incendios independientes ni tasas ajustadas por superficie o esfuerzo de observación. La tabla completa por departamento está en reports/department_detection_summary.csv.

### 4.2 Comparacion de modelos

En validacion temporal, Random Forest obtuvo la mayor AP (0,7470), seguido de XGBoost (0,7429) y regresion logistica (0,6837); se selecciono Random Forest sin consultar el periodo de prueba. En la prueba reciente, la prevalencia fue 0,168. Random Forest alcanzo AP = 0,6008, ROC-AUC = 0,8793, Recall = 0,6953, Precision = 0,5169, F1 = 0,5930, Accuracy = 0,8397 y Brier = 0,1157. Con umbral 0,5, su matriz TN/FP/FN/TP fue 11.739/1.772/831/1.896. XGBoost obtuvo AP = 0,5972 y Recall = 0,7330; regresion logistica, AP = 0,5339 y Recall = 0,5222.

| Modelo | Accuracy | Precision | Recall | F1 |
|:--|--:|--:|--:|--:|
| Regresion logistica | 0,8455 | 0,5417 | 0,5222 | 0,5317 |
| Random Forest | **0,8397** | **0,5169** | 0,6953 | 0,5930 |
| XGBoost | 0,8311 | 0,4980 | **0,7330** | **0,5931** |

| Modelo | AP validacion | ROC-AUC prueba | AP prueba | Brier prueba |
|:--|--:|--:|--:|--:|
| Regresion logistica | 0,6837 | 0,8182 | 0,5339 | 0,1335 |
| Random Forest | **0,7470** | **0,8793** | **0,6008** | **0,1157** |
| XGBoost | 0,7429 | 0,8765 | 0,5972 | 0,1211 |

Las matrices TN/FP/FN/TP fueron 12.306/1.205/1.303/1.424 para regresion logistica, 11.739/1.772/831/1.896 para Random Forest y 11.496/2.015/728/1.999 para XGBoost.

En la validacion temporal cruzada expansiva, la AP media fue 0,8241 para regresion logistica, 0,8683 para Random Forest y 0,8677 para XGBoost. En la prueba geografica oriental (9.292 celda-semanas; prevalencia 0,196), Random Forest obtuvo Accuracy = 0,7831, Precision = 0,4680, Recall = 0,7921, F1 = 0,5884, ROC-AUC = 0,8527, AP = 0,5915 y Brier = 0,1652. XGBoost obtuvo AP = 0,6031, ROC-AUC = 0,8585 y Recall = 0,7387; regresion logistica obtuvo AP = 0,4304. El resultado espacial de XGBoost fue ligeramente mayor, por lo que el orden de modelos depende del diseno de evaluacion.

### 4.3 Variables asociadas con las predicciones

La importancia nativa del Random Forest seleccionado estuvo dominada por detections_4w (0,159), frp_4w (0,145), aqua_4w (0,136), frp_max_4w (0,132) y terra_4w (0,075). Entre variables ambientales, humedad relativa aporto 0,032, precipitacion 0,029 y temperatura 0,026; la proporcion de cobertura arborea (WorldCover clase 10) aporto 0,026. Estas importancias describen contribucion predictiva dentro de esta muestra, no causalidad ni efecto fisico.

### 4.4 Que significan los resultados en la practica

Random Forest fue seleccionado porque alcanzo la AP de validacion mas alta, 0,7470; XGBoost obtuvo 0,7429 y la regresion logistica 0,6837. Esa diferencia en validacion fue pequena entre Random Forest y XGBoost, por lo que la seleccion se debe entender como la regla experimental acordada, no como prueba de superioridad universal.

En el periodo de prueba, Random Forest obtuvo AP 0,6008 frente a prevalencia 0,1679, ROC-AUC 0,8793, Recall 0,6953, Precision 0,5169 y Brier 0,1157. Con el umbral 0,5 genero 1.896 verdaderos positivos y 831 falsos negativos respecto a los registros; tambien genero 1.772 falsos positivos y 11.739 verdaderos negativos. Estos nombres describen coincidencia con el archivo de detecciones. No certifican si un fuego fisico estaba o no estaba presente.

XGBoost obtuvo un Recall mayor en el test, 0,7330, pero Precision menor, 0,4980, y AP 0,5972. Por tanto, si la prioridad fuera recuperar mas celdas con deteccion registrada, XGBoost seria un punto de comparacion; si se usa la seleccion por AP de validacion, se conserva Random Forest. Cambiar el umbral modifica el equilibrio entre falsos positivos y falsos negativos y requeriria acordar que tipo de error importa para el uso previsto.

La importancia de variables de Random Forest estuvo liderada por detections_4w (0,159), frp_4w (0,145), aqua_4w (0,136), frp_max_4w (0,132) y terra_4w (0,075). Esto indica que, en estos datos, el historial reciente fue mas util para ordenar detecciones futuras que cualquiera de las variables ambientales por separado. No demuestra que la lluvia, la humedad, la temperatura o la cobertura carezcan de efecto en incendios; la etiqueta y la falta de oportunidad de observacion limitan esa interpretacion.

### 4.5 Como leer las figuras del proyecto

El mapa de densidad historica agrupa detecciones en celdas de 0,1 grados dentro del limite de Bolivia. Muestra concentracion de registros acumulados, no cantidad de incendios independientes. El mapa de FRP suma las potencias radiativas reportadas en cada bin; tampoco representa area quemada. Los histogramas de FRP y brillo resumen la distribucion de las observaciones y limitan la visualizacion al percentil 99 para que los valores extremos no oculten el grueso de los datos.

La serie mensual cuenta filas FIRMS por mes y archivo; variaciones pueden reflejar fuego, temporadas, sensor, disponibilidad y cambios de producto. El grafico de importancia ordena predictores por importancia nativa del Random Forest. Las curvas ROC y Precision-Recall comparan los tres clasificadores en el test al variar el umbral. La curva de calibracion agrupa predicciones y compara score medio con frecuencia observada, y el Brier complementa esa lectura.

El mapa llamado heldout_detection_probability_test.png promedia por celda las probabilidades y la frecuencia observada durante todo el periodo de prueba. Es una figura retrospectiva de evaluacion, no un pronostico de una sola semana. En cambio, el mapa de la interfaz se calcula para la semana que el usuario selecciona: la app arma los predictores de cada celda, ejecuta predict_proba, recorta las celdas al limite nacional y asigna colores entre 0 y 1. El CSV descargable guarda la semana objetivo, la celda, coordenadas, score y predictores seleccionados.

## 5. Discusión

Los resultados muestran capacidad moderada para anticipar la repetición espacial de detecciones registradas. El fuerte peso de las detecciones recientes sugiere persistencia espacial o temporal del proceso observado, pero también puede reflejar estacionalidad, disponibilidad de observación y agrupamiento de píxeles por episodios de fuego. Como no hay máscaras de cobertura de observación, el modelo puede aprender cuándo y dónde FIRMS registró puntos, no solo dónde ocurrió fuego.

La prueba reciente conserva AP superior a la prevalencia de prueba (0,601 frente a 0,168) y Recall de 0,695 con umbral 0,5, aunque Precision es 0,517. Esto implica falsas alarmas respecto a las detecciones positivas registradas. El descenso respecto de la validacion (AP 0,747) muestra cambio de distribucion temporal y limita cualquier afirmacion de estabilidad. La prueba geografica mantiene AP cercana a 0,6 para los modelos de arboles, pero no elimina los sesgos de la etiqueta.

El predictor histórico domina la importancia; las contribuciones menores de temperatura, lluvia, humedad y cobertura no deben traducirse en explicaciones causales. WorldCover aporta un único mapa anual y no captura cambios 2022–2026. La transición entre códigos de versión FIRMS 6.03 y 61.03 coincide con 2023 y requiere una comprobación adicional con registros de producto antes de atribuir cambios de detección a procesos ambientales.

## 6. Limitaciones

1. La etiqueta es una detección de actividad térmica presunta de vegetación y no un incendio forestal confirmado.
2. Los ceros reflejan ausencia de una fila FIRMS, no observación negativa confirmada. No se suministraron pasadas despejadas, nubosidad por píxel, máscara QA ni esfuerzo de observación.
3. Los archivos no cubren cada día con registros; 120 días del intervalo histórico no tienen filas. Esto no identifica por sí mismo la causa.
4. La columna Type solo aparece en el archivo histórico y la versión exacta de algunos registros necesita verificación. NRT se excluyó del entrenamiento.
5. La transición Version 6.03/61.03 coincide con 2023; la posible discontinuidad del producto puede confundirse con tendencias temporales.
6. La cuadrícula es mucho más gruesa que los píxeles MODIS; los agregados de NASA POWER y los porcentajes WorldCover no tienen la misma resolución ni naturaleza.
7. La evaluación temporal es un único periodo final. La partición geográfica reserva una mitad longitudinal y no equivale a validación por departamentos ni a una evaluación independiente de eventos.
8. El Brier y la curva de calibración se calculan contra la etiqueta de detección; no validan calibración de riesgo de incendio.

## 7. Conclusiones

Con las fuentes disponibles es posible construir y evaluar un modelo para predecir detecciones MODIS de fuego de vegetacion presunto durante la semana siguiente. Random Forest fue seleccionado con AP 0,747 en validacion; en prueba temporal obtuvo AP 0,601, ROC-AUC 0,879 y Recall 0,695. Su AP supero la prevalencia base para la etiqueta registrada, aunque Precision fue 0,517 y hubo una caida temporal. En el bloque espacial oriental, Random Forest obtuvo AP 0,591 y XGBoost 0,603.

Estos resultados no acreditan la prediccion de incendios forestales ni el riesgo de ocurrencia o propagacion. Para avanzar hacia ese objetivo se necesita una serie homogenea de incendios confirmados, registros de oportunidad de observacion y validacion externa. Las variables historicas de deteccion aportaron la mayor parte de la señal predictiva; las importancias del modelo no permiten inferir efectos causales del clima o la cobertura.

## Referencias

[1] NASA FIRMS. MODIS Fire and Thermal Anomalies: descripción del producto y atributos. https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_MODIS_Firehotspots.html

[2] Giglio, L., Schroeder, W., Hall, J. V., & Justice, C. O. (2021). MODIS Collection 6 and Collection 6.1 Active Fire Product User’s Guide. NASA. https://modis-land.gsfc.nasa.gov/pdf/MODIS_C6_C6.1_Fire_User_Guide_1.0.pdf

[3] NASA POWER. Daily API documentation. https://power.larc.nasa.gov/docs/services/api/temporal/daily/

[4] NASA POWER. Data FAQs and source information. https://power.larc.nasa.gov/docs/faqs/data/

[5] geoBoundaries. API; límites de Bolivia derivados de GeoBolivia, ADM0 y ADM1, año representado 2015. https://www.geoboundaries.org/api/current/gbOpen/BOL/ADM0/ y https://www.geoboundaries.org/api/current/gbOpen/BOL/ADM1/

[6] Roberts, D. R., et al. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. Ecography, 40(8), 913–929. https://doi.org/10.1111/ecog.02881

[7] Zanaga, D., et al. (2022). ESA WorldCover 10 m 2021 v200. https://doi.org/10.5281/zenodo.7254221

[8] Breiman, L. (2001). Random Forests. Machine Learning, 45, 5–32. https://doi.org/10.1023/A:1010933404324

[9] Chen, T., & Guestrin, C. (2016). XGBoost: A Scalable Tree Boosting System. Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining, 785–794. https://doi.org/10.1145/2939672.2939785

[10] Saito, T., & Rehmsmeier, M. (2015). The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets. PLOS ONE, 10(3), e0118432. https://doi.org/10.1371/journal.pone.0118432

[11] NASA FIRMS. Archive Download and distinction between near real-time and standard products. https://firms.modaps.eosdis.nasa.gov/download/

[12] ESA WorldCover. Data access and product versions. https://esa-worldcover.org/en/data-access

## Figuras generadas

![Figura 1. Distribución de detecciones históricas por celda espacial, con límites administrativos reales.](../figures/historical_detection_density_bolivia.png)

![Figura 2. Importancia de predictores del Random Forest seleccionado.](../figures/feature_importance.png)

![Figura 3. Curvas ROC y Precision–Recall en el conjunto temporal de prueba.](../figures/model_curves_test.png)

![Figura 4. Calibración de probabilidades del modelo seleccionado frente a la etiqueta de detección.](../figures/calibration_test.png)

![Figura 5. Predicción media y frecuencia observada de detecciones en el periodo temporal de prueba. Este mapa no representa riesgo de incendios.](../figures/heldout_detection_probability_test.png)

![Figura 6. Conteos históricos MODIS de tipo 0 por departamento; no son conteos de incendios confirmados.](../figures/department_detections.png)
