# Registro metodológico

## Variable objetivo

La etiqueta es 1 cuando hay una o más detecciones MODIS de tipo 0 en la siguiente semana, y 0 cuando no hay una fila de detección en esa celda-semana. NASA define el tipo 0 como fuego de vegetación presunto; se excluyen tipo 1 (volcán activo) y tipo 2 (otra fuente estática terrestre). Se la denomina actividad de fuego detectada y no equivale a incendio forestal confirmado ni a ausencia de incendio. Se conservan todas las clases de confianza, sin umbral adicional.

## Unidad y horizonte

La unidad inicial es una celda geográfica de 0,5° de latitud por 0,625° de longitud, próxima a la escala espacial de los productos meteorológicos diarios NASA POWER. El tiempo se agrega por semanas que inician lunes. El horizonte es la siguiente semana. Las detecciones históricas de la semana actual y las 4/12 semanas previas son predictores; la meteorología se mide en la semana predictora.

## Fuentes y elegibilidad

- El archivo histórico MODIS es la fuente para el panel de entrenamiento.
- Terra y Aqua permanecen diferenciados en conteos históricos.
- El archivo NRT se conserva procesado y auditado, pero se excluye del entrenamiento principal hasta su reemplazo o validación contra el producto estándar.
- NASA POWER aporta temperatura media a 2 m (T2M), precipitación corregida (PRECTOTCORR) y humedad relativa a 2 m (RH2M), agregadas a semana.
- Límites ADM0/ADM1 provienen de geoBoundaries y su fuente primaria se identifica como GeoBolivia.
- ESA WorldCover 2021 v200 se resume como proporción de 11 clases en cada celda mediante lectura remota de COG y muestreo de aproximadamente 1 km a partir del producto fuente de 10 m. Es una capa estática y no recoge cambios anuales posteriores.

## Evaluación

La última fecha del archivo histórico delimita las semanas objetivo elegibles. Las filas con predictores disponibles y objetivo incompleto se mantienen para consulta en la interfaz, con la etiqueta y el conteo objetivo nulos. Las semanas objetivo deben estar íntegramente dentro del periodo documentado del archivo histórico. Esto no permite inferir cobertura despejada dentro de ese periodo.

Se deja una semana de separación entre los bloques temporales y en cada pliegue. Se incluyen dos referencias: persistencia binaria del registro en la semana predictora y frecuencia nacional por semana del año estimada en entrenamiento. La prueba geográfica vuelve a buscar los hiperparámetros y ajusta los modelos con celdas occidentales. El escenario 2027 tiene un modelo distinto, con una evaluación retrospectiva en que las normales climáticas se estiman exclusivamente con el periodo previo al bloque de prueba.

Las particiones se ordenan temporalmente: entrenamiento inicial, validación intermedia y prueba reciente. La búsqueda de hiperparámetros utiliza pliegues de semanas completas y expansión temporal. Los modelos comparten las mismas particiones. El promedio de precisión (área bajo curva precisión-recall) en validación temporal selecciona el modelo; el conjunto de prueba no elige ganador. Se añade una prueba geográfica con celdas al este de la longitud mediana reservadas y excluidas del ajuste. Umbral descriptivo de matriz de confusión: 0,5.

## Limitaciones que condicionan la interpretación

Los CSV no contienen cobertura de pasada, píxeles válidos/despejados ni etiquetas independientes de incendios confirmados. No se puede asegurar que una celda-semana con cero detecciones haya tenido oportunidad comparable de observación. El sesgo de detección, la nubosidad, humo, órbita y resolución MODIS pueden afectar objetivo y predictores. La evaluación es predictiva de registros, no de ocurrencia forestal real ni causal.

La columna de versión histórica contiene 6.03 en 2020-2022 y 61.03 desde 2023; el NRT registra 6.1NRT. NASA documenta la distinción entre Collection 6, Collection 6.1 y sus fuentes de procesamiento, pero los CSV no incluyen identificadores de granule ni el diccionario de códigos original. Esta transición temporal puede afectar comparabilidad y debe verificarse con los metadatos de descarga antes de una publicación; por ahora queda registrada como posible cambio de producto.
