// DIAGNOSTICO POR UN SOLO BLOQUE ADM1. No exporta datos.
// Ejecute una vez, revise el histograma y luego cambie BLOCK_INDEX para
// consultar otro bloque de Santa Cruz. Solo se procesa un bloque por ejecucion.

var FIRE_ASSET =
  'projects/mapbiomas-public/assets/bolivia/fire/collection1/mapbiomas_bolivia_fire_collection1_monthly_burned_v1';
var ADM1_ASSET = 'projects/agrovista-500702/assets/geoBoundaries-BOL-ADM1';

var TEST_YEAR = 2025;
var DEPARTMENT_PROPERTY = 'shapeName';
var TEST_DEPARTMENT = 'Santa Cruz';
var BLOCK_INDEX = 0; // Aumentar de uno en uno para inspeccionar otros bloques.
var NATIVE_SCALE_METERS = 30;
var TILE_SIZE_DEGREES = 0.25; // aprox. 27 km; solo define bloques de consulta.
var TILE_SCALE = 4;
var MAX_PIXELS = 5e6;
var MASKED_SENTINEL = -9999; // Valor de diagnostico, no pertenece al producto.
// Modos: diagnostic, mapbiomas_test, chirps_test, mapbiomas_year_export,
// chirps_year_export. Las exportaciones anuales procesan un año por tarea.
var MODE = 'diagnostic';
var TEST_CELL_ID = 'lat15_lon16'; // Zona de San Ignacio de Velasco, Santa Cruz.
var TEST_EXPORT_YEAR = 2025;
var TEST_EXPORT_MONTH = 8;
var EXPORT_YEAR = 2025; // Cambiar a un año entre 1995 y 2025 por ejecución.
var GRID_ASSET = 'projects/agrovista-500702/assets/power_grid_cells';
var ADM0_ASSET = 'projects/agrovista-500702/assets/geoBoundaries-BOL-ADM0';
var DRIVE_FOLDER = 'mapbiomas_fire_bolivia';

if (MODE === 'diagnostic') {
var fire = ee.Image(FIRE_ASSET);
var monthlyBand = fire.select('burned_monthly_' + TEST_YEAR);
var nativeProjection = monthlyBand.projection();
var departments = ee.FeatureCollection(ADM1_ASSET);
var departmentMatches = departments.filter(
  ee.Filter.eq(DEPARTMENT_PROPERTY, TEST_DEPARTMENT)
);
var department = ee.Feature(departmentMatches.first());
var departmentGeometry = department.geometry();

// Cuadricula regular de 0.25 grados para dividir ADM1 en bloques pequenos.
// Esta proyeccion sirve unicamente para definir los rectangulos de consulta.
// El histograma se calcula despues en la proyeccion original del raster a 30 m.
var blockGridProjection = ee.Projection('EPSG:4326', [
  TILE_SIZE_DEGREES, 0, -180,
  0, -TILE_SIZE_DEGREES, 90
]);
var blocks = departmentGeometry.coveringGrid(blockGridProjection)
  .filterBounds(departmentGeometry)
  .sort('system:index');

print('Departamento solicitado:', TEST_DEPARTMENT);
print('Propiedad ADM1 usada:', DEPARTMENT_PROPERTY);
print('Coincidencias ADM1:', departmentMatches.size());
print('Banda consultada:', 'burned_monthly_' + TEST_YEAR);
print('Proyeccion nativa de la banda:', nativeProjection);
print('Escala nativa solicitada (m):', NATIVE_SCALE_METERS);
print('Tamaño del bloque (grados; solo teselacion):', TILE_SIZE_DEGREES);
print('Cantidad de bloques en el departamento:', blocks.size());
print('Indice de bloque seleccionado:', BLOCK_INDEX);
print('No interprete un bloque sin valores 1–12 como ausencia de incendios.');

// Se materializa solo el bloque indicado. No hay bucle que lance reducciones
// para los demas bloques ni para otros departamentos.
var selectedBlock = ee.Feature(blocks.toList(BLOCK_INDEX + 1).get(BLOCK_INDEX));
var blockGeometry = selectedBlock.geometry()
  .intersection(departmentGeometry, ee.ErrorMargin(100));

print('ID del bloque seleccionado:', selectedBlock.get('system:index'));
print('Geometria rectangular del bloque:', selectedBlock.geometry());
print('Area del bloque recortado al departamento (m²):', blockGeometry.area(100));
print('Limites del bloque recortado [lon, lat]:',
  blockGeometry.bounds(ee.ErrorMargin(100)).coordinates());

// Unica reduccion raster de esta ejecucion. El sentinel hace visibles en el
// histograma los pixeles enmascarados; los valores reales siguen siendo 1–12.
// sameFootprint=false incluye tambien las ubicaciones fuera de la huella como
// sentinel, sin cambiar el asset original ni la codificacion mensual.
var diagnosticBand = monthlyBand
  .unmask(MASKED_SENTINEL, false)
  .rename('monthly_value');

var histogramResult = diagnosticBand.reduceRegion({
  reducer: ee.Reducer.frequencyHistogram(),
  geometry: blockGeometry,
  crs: nativeProjection,
  scale: NATIVE_SCALE_METERS,
  maxPixels: MAX_PIXELS,
  tileScale: TILE_SCALE
});

histogramResult.evaluate(function (result, error) {
  if (error) {
    print('ERROR al calcular el histograma del bloque:', error);
    return;
  }

  var histogram = result && result.monthly_value ? result.monthly_value : {};
  print('Histograma bruto del bloque:', histogram);

  var maskedCount = Number(histogram[String(MASKED_SENTINEL)] || 0);
  var validCount = 0;
  var monthlyCounts = {};
  for (var month = 1; month <= 12; month++) {
    var count = Number(histogram[String(month)] || 0);
    monthlyCounts[String(month)] = count;
    validCount += count;
  }

  print('Pixeles enmascarados o fuera de la huella (sentinel -9999):', maskedCount);
  print('Pixeles validos por mes real (1–12):', monthlyCounts);
  print('Total de pixeles validos con valores 1–12:', validCount);

  var otherKeys = Object.keys(histogram).filter(function (key) {
    var value = Number(key);
    return key !== String(MASKED_SENTINEL) &&
      !(Math.floor(value) === value && value >= 1 && value <= 12);
  });
  if (otherKeys.length > 0) {
    print('Valores distintos del sentinel y de 1–12 (revisar producto):', otherKeys);
  }

  if (validCount === 0) {
    print('Este bloque no contiene pixeles validos observados. Esto no permite concluir que no haya incendios en el departamento ni en Bolivia.');
  } else if (monthlyCounts[String(1)] > 0) {
    print('El bloque contiene pixeles con valor 1 (enero).');
  } else {
    print('El bloque tiene datos validos, pero no se observaron pixeles con valor 1 (enero).');
  }
});

// Para revisar otro bloque de Santa Cruz, aumente BLOCK_INDEX en una unidad y
// vuelva a ejecutar. Para otro ADM1, cambie TEST_DEPARTMENT por su shapeName.
// No hay exportaciones, bestEffort, reproyeccion raster ni reduccion nacional.
} else if (MODE === 'mapbiomas_test') {
  // PRUEBA DE INTEGRACION MAPBIOMAS: una celda, un año y un mes.
  // Para generar la tarea, cambie MODE a 'mapbiomas_test' y ejecute el script.
  var fireTest = ee.Image(FIRE_ASSET);
  var gridTest = ee.FeatureCollection(GRID_ASSET);
  var countryTest = ee.FeatureCollection(ADM0_ASSET).geometry();
  var rowTest = ee.Feature(gridTest.filter(ee.Filter.eq('cell_id', TEST_CELL_ID)).first());
  var cellTest = ee.Geometry.Rectangle([
    ee.Number(rowTest.get('west')),
    ee.Number(rowTest.get('south')),
    ee.Number(rowTest.get('east')),
    ee.Number(rowTest.get('north'))
  ]).intersection(countryTest, ee.ErrorMargin(30));
  var bandNameTest = 'burned_monthly_' + TEST_EXPORT_YEAR;
  var bandTest = fireTest.select(bandNameTest);
  var projectionTest = bandTest.projection();
  var burnedMaskTest = bandTest.eq(TEST_EXPORT_MONTH);
  var burnedAreaTest = ee.Image.pixelArea()
    .setDefaultProjection(projectionTest)
    .updateMask(burnedMaskTest)
    .rename('burned_area_m2');

  print('Prueba MapBiomas:', TEST_CELL_ID, TEST_EXPORT_YEAR, TEST_EXPORT_MONTH);
  print('Banda anual y valor de mes:', bandNameTest, TEST_EXPORT_MONTH);
  print('Proyeccion nativa:', projectionTest);
  print('Geometria de la celda recortada a Bolivia:', cellTest);

  var burnedResultTest = burnedAreaTest.reduceRegion({
    reducer: ee.Reducer.sum(),
    geometry: cellTest,
    crs: projectionTest,
    scale: NATIVE_SCALE_METERS,
    maxPixels: 1e8,
    tileScale: 8
  });
  var burnedM2Test = ee.Number(ee.Algorithms.If(
    burnedResultTest.get('burned_area_m2'),
    burnedResultTest.get('burned_area_m2'),
    0
  ));
  var mapbiomasRowTest = ee.Feature(null, {
    cell_id: TEST_CELL_ID,
    year: TEST_EXPORT_YEAR,
    month: TEST_EXPORT_MONTH,
    month_start: ee.Date.fromYMD(TEST_EXPORT_YEAR, TEST_EXPORT_MONTH, 1).format('YYYY-MM-dd'),
    burned_area_m2: burnedM2Test,
    burned_area_ha: burnedM2Test.divide(10000),
    data_source: 'MapBiomas Bolivia Fire Collection 1 monthly burned area'
  });
  print('Resultado de superficie que se exportara:', mapbiomasRowTest);
  Export.table.toDrive({
    collection: ee.FeatureCollection([mapbiomasRowTest]),
    description: 'mapbiomas_test_' + TEST_CELL_ID + '_' + TEST_EXPORT_YEAR + '_' + TEST_EXPORT_MONTH,
    folder: DRIVE_FOLDER,
    fileNamePrefix: 'mapbiomas_test_' + TEST_CELL_ID + '_' + TEST_EXPORT_YEAR + '_' + TEST_EXPORT_MONTH,
    fileFormat: 'CSV',
    selectors: ['cell_id', 'year', 'month', 'month_start', 'burned_area_m2', 'burned_area_ha', 'data_source']
  });
  print('Se creo una tarea de prueba en Tasks. Ejecutela manualmente en GEE.');
} else if (MODE === 'chirps_test') {
  // PRUEBA DE INTEGRACION CHIRPS: lluvia mensual para la misma celda.
  // CHIRPS v3 DAILY_RNL deriva la particion diaria de ERA5 y conserva los
  // totales pentadales de CHIRPS; el reanalisis es apropiado para historia.
  var gridRainTest = ee.FeatureCollection(GRID_ASSET);
  var countryRainTest = ee.FeatureCollection(ADM0_ASSET).geometry();
  var rainRowTest = ee.Feature(gridRainTest
    .filter(ee.Filter.eq('cell_id', TEST_CELL_ID)).first());
  var rainCellTest = ee.Geometry.Rectangle([
    ee.Number(rainRowTest.get('west')),
    ee.Number(rainRowTest.get('south')),
    ee.Number(rainRowTest.get('east')),
    ee.Number(rainRowTest.get('north'))
  ]).intersection(countryRainTest, ee.ErrorMargin(30));
  var startRainTest = ee.Date.fromYMD(TEST_EXPORT_YEAR, TEST_EXPORT_MONTH, 1);
  var endRainTest = startRainTest.advance(1, 'month');
  var dailyRainTest = ee.ImageCollection('UCSB-CHC/CHIRPS/V3/DAILY_RNL')
    .filterDate(startRainTest, endRainTest)
    .select('precipitation');
  var monthlyRainTest = dailyRainTest.sum().rename('precipitation_mm');
  var rainProjectionTest = monthlyRainTest.projection();

  print('Prueba CHIRPS v3 reanalisis:', TEST_CELL_ID, TEST_EXPORT_YEAR, TEST_EXPORT_MONTH);
  print('Dias en la coleccion mensual:', dailyRainTest.size());
  print('Proyeccion CHIRPS:', rainProjectionTest);
  var rainResultTest = monthlyRainTest.reduceRegion({
    reducer: ee.Reducer.mean(),
    geometry: rainCellTest,
    crs: rainProjectionTest,
    scale: 5566,
    maxPixels: 1e6,
    tileScale: 4
  });
  var rainMeanTest = ee.Number(ee.Algorithms.If(
    rainResultTest.get('precipitation_mm'),
    rainResultTest.get('precipitation_mm'),
    0
  ));
  var rainRowOutTest = ee.Feature(null, {
    cell_id: TEST_CELL_ID,
    year: TEST_EXPORT_YEAR,
    month: TEST_EXPORT_MONTH,
    month_start: startRainTest.format('YYYY-MM-dd'),
    mean_gridcell_precipitation_mm: rainMeanTest,
    source_asset: 'UCSB-CHC/CHIRPS/V3/DAILY_RNL'
  });
  print('Resultado de lluvia que se exportara:', rainRowOutTest);
  Export.table.toDrive({
    collection: ee.FeatureCollection([rainRowOutTest]),
    description: 'chirps_test_' + TEST_CELL_ID + '_' + TEST_EXPORT_YEAR + '_' + TEST_EXPORT_MONTH,
    folder: DRIVE_FOLDER,
    fileNamePrefix: 'chirps_test_' + TEST_CELL_ID + '_' + TEST_EXPORT_YEAR + '_' + TEST_EXPORT_MONTH,
    fileFormat: 'CSV',
    selectors: ['cell_id', 'year', 'month', 'month_start', 'mean_gridcell_precipitation_mm', 'source_asset']
  });
  print('Se creo una tarea de prueba en Tasks. Ejecutela manualmente en GEE.');
} else if (MODE === 'mapbiomas_year_export') {
  // EXPORTACION HISTORICA EN LOTES ANUALES. Ejecutar un año por vez.
  // Una reducción por celda y año resume las 12 categorías mensuales a 30 m.
  if (EXPORT_YEAR < 1995 || EXPORT_YEAR > 2025) {
    throw new Error('EXPORT_YEAR debe estar entre 1995 y 2025.');
  }
  var gridYear = ee.FeatureCollection(GRID_ASSET);
  var countryYear = ee.FeatureCollection(ADM0_ASSET).geometry();
  var cellsYear = gridYear.map(function (row) {
    var rectangle = ee.Geometry.Rectangle([
      ee.Number(row.get('west')),
      ee.Number(row.get('south')),
      ee.Number(row.get('east')),
      ee.Number(row.get('north'))
    ]);
    var clipped = rectangle.intersection(countryYear, ee.ErrorMargin(30));
    return ee.Feature(clipped, {
      cell_id: row.get('cell_id'),
      latitude: row.get('latitude'),
      longitude: row.get('longitude'),
      cell_area_m2: clipped.area(30)
    });
  }).filter(ee.Filter.gt('cell_area_m2', 0));

  var annualFire = ee.Image(FIRE_ASSET).select('burned_monthly_' + EXPORT_YEAR);
  var annualFireProjection = annualFire.projection();
  var pixelAreaYear = ee.Image.pixelArea().setDefaultProjection(annualFireProjection);
  var monthlyAreaBands = [];
  var monthlyAreaNames = [];
  for (var monthYear = 1; monthYear <= 12; monthYear++) {
    var monthSuffix = monthYear < 10 ? '0' + monthYear : String(monthYear);
    var areaBandName = 'burned_area_m2_' + monthSuffix;
    monthlyAreaNames.push(areaBandName);
    monthlyAreaBands.push(
      pixelAreaYear.updateMask(annualFire.eq(monthYear)).rename(areaBandName)
    );
  }
  var annualMonthlyAreas = ee.Image.cat(monthlyAreaBands);
  var cellYearStats = annualMonthlyAreas.reduceRegions({
    collection: cellsYear,
    reducer: ee.Reducer.sum(),
    crs: annualFireProjection,
    scale: NATIVE_SCALE_METERS,
    tileScale: 16,
    maxPixelsPerRegion: 1e8
  }).map(function (feature) {
    var properties = ee.Dictionary({
      cell_id: feature.get('cell_id'),
      latitude: feature.get('latitude'),
      longitude: feature.get('longitude'),
      cell_area_m2: feature.get('cell_area_m2'),
      year: EXPORT_YEAR
    });
    monthlyAreaNames.forEach(function (name) {
      // Un resultado ausente se deja vacío. No se convierte una máscara o
      // falta de píxeles válidos en una observación de cero hectáreas.
      properties = ee.Dictionary(ee.Algorithms.If(
        feature.propertyNames().contains(name),
        properties.set(name, feature.get(name)),
        properties
      ));
    });
    return ee.Feature(null, properties);
  });

  print('Export MapBiomas: año', EXPORT_YEAR);
  // No llamar cellsYear.size() aquí: fuerza una evaluación interactiva de los
  // 353 recortes geométricos y puede dejar la Console en "Number (Computing)".
  print('Cuadrícula de entrada: 353 celdas; los recortes se procesarán en la tarea de exportación.');
  print('Resolucion y proyeccion del calculo:', NATIVE_SCALE_METERS, annualFireProjection);
  print('Filas de salida esperadas: una por celda; las 12 columnas mensuales son m².');
  print('Las columnas sin valor quedan vacías; no significan cero ni ausencia confirmada de incendio.');
  Export.table.toDrive({
    collection: cellYearStats,
    description: 'mapbiomas_burned_area_cells_' + EXPORT_YEAR,
    folder: DRIVE_FOLDER,
    fileNamePrefix: 'mapbiomas_burned_area_cells_' + EXPORT_YEAR,
    fileFormat: 'CSV',
    selectors: [
      'cell_id', 'latitude', 'longitude', 'cell_area_m2', 'year',
      'burned_area_m2_01', 'burned_area_m2_02', 'burned_area_m2_03',
      'burned_area_m2_04', 'burned_area_m2_05', 'burned_area_m2_06',
      'burned_area_m2_07', 'burned_area_m2_08', 'burned_area_m2_09',
      'burned_area_m2_10', 'burned_area_m2_11', 'burned_area_m2_12'
    ]
  });
  print('Tarea anual creada. Ejecutela desde Tasks y revise que termine COMPLETED.');
} else if (MODE === 'chirps_year_export') {
  // PRECIPITACION MENSUAL HISTORICA. Un CSV anual, todos los meses y celdas.
  // Se suma lluvia diaria por pixel y luego se promedia espacialmente por celda.
  if (EXPORT_YEAR < 1981 || EXPORT_YEAR > 2026) {
    throw new Error('EXPORT_YEAR debe estar entre 1981 y 2026 para CHIRPS v3.');
  }
  var gridRainYear = ee.FeatureCollection(GRID_ASSET);
  var countryRainYear = ee.FeatureCollection(ADM0_ASSET).geometry();
  var cellsRainYear = gridRainYear.map(function (row) {
    var rectangle = ee.Geometry.Rectangle([
      ee.Number(row.get('west')),
      ee.Number(row.get('south')),
      ee.Number(row.get('east')),
      ee.Number(row.get('north'))
    ]);
    var clipped = rectangle.intersection(countryRainYear, ee.ErrorMargin(30));
    return ee.Feature(clipped, {
      cell_id: row.get('cell_id'),
      latitude: row.get('latitude'),
      longitude: row.get('longitude'),
      cell_area_m2: clipped.area(30)
    });
  }).filter(ee.Filter.gt('cell_area_m2', 0));

  var chirpsYear = ee.ImageCollection('UCSB-CHC/CHIRPS/V3/DAILY_RNL');
  var chirpsMonthlyBands = [];
  var chirpsMonthlyNames = [];
  for (var rainMonth = 1; rainMonth <= 12; rainMonth++) {
    var rainSuffix = rainMonth < 10 ? '0' + rainMonth : String(rainMonth);
    var rainStart = ee.Date.fromYMD(EXPORT_YEAR, rainMonth, 1);
    var rainEnd = rainStart.advance(1, 'month');
    var rainName = 'precipitation_mm_' + rainSuffix;
    chirpsMonthlyNames.push(rainName);
    chirpsMonthlyBands.push(
      chirpsYear.filterDate(rainStart, rainEnd)
        .select('precipitation').sum().rename(rainName)
    );
  }
  var chirpsAnnualMonthly = ee.Image.cat(chirpsMonthlyBands);
  var chirpsProjection = ee.Image(chirpsYear.first()).select('precipitation').projection();
  var rainYearStats = chirpsAnnualMonthly.reduceRegions({
    collection: cellsRainYear,
    reducer: ee.Reducer.mean(),
    crs: chirpsProjection,
    scale: 5566,
    tileScale: 8,
    maxPixelsPerRegion: 1e6
  }).map(function (feature) {
    var properties = ee.Dictionary({
      cell_id: feature.get('cell_id'),
      latitude: feature.get('latitude'),
      longitude: feature.get('longitude'),
      year: EXPORT_YEAR
    });
    chirpsMonthlyNames.forEach(function (name) {
      properties = properties.set(name, feature.get(name));
    });
    return ee.Feature(null, properties);
  });

  print('Export CHIRPS v3 reanalisis: año', EXPORT_YEAR);
  // Evitar evaluación interactiva de los 353 recortes geométricos.
  print('Cuadrícula de entrada: 353 celdas; los recortes se procesarán en la tarea de exportación.');
  print('Resolucion de la fuente:', chirpsProjection.nominalScale());
  print('Cada columna es la lluvia mensual media espacial de la celda (mm).');
  Export.table.toDrive({
    collection: rainYearStats,
    description: 'chirps_precipitation_cells_' + EXPORT_YEAR,
    folder: DRIVE_FOLDER,
    fileNamePrefix: 'chirps_precipitation_cells_' + EXPORT_YEAR,
    fileFormat: 'CSV',
    selectors: [
      'cell_id', 'latitude', 'longitude', 'year',
      'precipitation_mm_01', 'precipitation_mm_02', 'precipitation_mm_03',
      'precipitation_mm_04', 'precipitation_mm_05', 'precipitation_mm_06',
      'precipitation_mm_07', 'precipitation_mm_08', 'precipitation_mm_09',
      'precipitation_mm_10', 'precipitation_mm_11', 'precipitation_mm_12'
    ]
  });
  print('Tarea anual creada. Ejecutela desde Tasks y revise que termine COMPLETED.');
} else {
  throw new Error('MODE no reconocido. Use diagnostic, mapbiomas_test, chirps_test, mapbiomas_year_export o chirps_year_export.');
}
