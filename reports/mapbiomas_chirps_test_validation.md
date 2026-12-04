# Validación de exportaciones piloto MapBiomas y CHIRPS

Fecha de incorporación: 2026-12-04.

## Archivos

- `DATASET/validation_exports/mapbiomas_test_lat15_lon16_2025_8.csv`
- `DATASET/validation_exports/chirps_test_lat15_lon16_2025_8.csv`

Ambos archivos tienen una fila para la misma celda (`lat15_lon16`) y periodo
(agosto de 2025).

## Valores recibidos

- MapBiomas: `14,822,286.17 m²`, equivalentes a `1,482.2286 ha` de superficie
  quemada registrada para esa celda-mes.
- CHIRPS: `17.8887 mm` de precipitación media mensual espacial sobre la celda.

La conversión de MapBiomas se verificó como `m² / 10,000 = ha`. Las columnas
de celda, año, mes y fecha coinciden entre las dos fuentes.

## Alcance

Estos CSV confirman que se obtuvieron resultados exportados para una celda y un
mes. No validan todavía la cobertura de las 353 celdas, todos los meses, la
serie histórica completa ni un modelo de riesgo. La fila piloto no se utiliza
como conjunto de entrenamiento.
