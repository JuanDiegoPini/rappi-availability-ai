# Rappi Pulse | API del dashboard

Copia la carpeta backend sobre la del proyecto. Si ya escribiste código en main.py o core/data_loader.py, guarda primero una copia. El paquete no trae datos, claves ni entorno virtual. Conserva backend/data/availability.csv y excluye los datos y secretos de Git. Para desplegar, suministra el CSV como archivo privado y configura CSV_PATH con su ruta absoluta. CORS_ORIGINS admite orígenes separados por comas. CORS no restringe el acceso directo a la API. Antes de exponerla comprueba los permisos sobre los datos.

Desde backend, usa Python 3.11 o 3.12 con tu entorno activo. Si faltan paquetes instala con `python -m pip install -r requirements-dashboard.txt`. El archivo de dependencias es adicional al del proyecto.

```powershell
python -m unittest discover -s tests -v
python -m uvicorn main:app --reload
```

Swagger en http://127.0.0.1:8000/docs. Las pruebas arrancan un servidor temporal y esperan el CSV de la prueba de Rappi. Si sustituyes el CSV reinicia el servidor.

## Integración con React

La ruta GET /api/v1/dashboard devuelve todas las secciones salvo comparación y metadatos. Ejemplo para una sola llamada desde el frontend:

```js
const params = new URLSearchParams({
  start: '2026-02-05', end: '2026-02-06',
  from_hour: 8, to_hour: 19, interval: '5min'
})
const res = await fetch('http://127.0.0.1:8000/api/v1/dashboard?' + params)
if (!res.ok) throw new Error(await res.text())
const panel = await res.json()
```

| Sufijo de /api/v1/dashboard | Resultado |
|---|---|
| /meta | Fechas, zona horaria, intervalos |
| /summary | average, maximum, minimum, peak_hour, largest_drop, incident_count, mttr_seconds, coverage_pct |
| /timeline | timestamp, last, value, expected, anomaly, records, segment |
| /hourly y /daily | label, average, records, coverage_pct |
| /heatmap | date, hour, average, records, coverage_pct |
| /anomalies | Eventos sostenidos, severidad, estado, duración y peor punto |
| /quality | Cobertura, huecos y cifras globales de la consolidación |
| /comparison?first=2026-02-05&second=2026-02-06 | Promedios y variación del segundo día frente al primero, sólo con horarios comunes |

Fechas y horas inclusivas de Bogotá. De 8 a 19 incluye las 19:59:50. Se aplica cada día y se limita al rango real del archivo. Los intervalos son 10s, 1min, 5min, 15min, 1h y 1d. Para 10s hay un límite de 10.000 posiciones. El filtro de horas también aplica a comparación. Usa un eje de tiempo real, corta las líneas al cambiar segment y desactiva connectNulls. Un null significa dato desconocido. Un cero sí es una medición. La agrupación sólo cambia la serie dibujada. Al cortar huecos puede haber varios tramos por día.

## Decisiones para explicar en la presentación

* Pandas lee y valida una vez por proceso. NumPy coloca las mediciones en una cuadrícula de 10 segundos. Las posiciones sin lectura quedan vacías. Los cálculos usan todas las lecturas válidas, no promedios de promedios. Se guardan los últimos ocho resúmenes de filtros en memoria.
* La métrica representa visibilidad agregada. Sin identificadores ni total de tiendas no se puede calcular el porcentaje de tiendas abiertas. La cobertura mide lecturas recibidas sobre esperadas bajo el supuesto de cadencia continua, incluso de madrugada. Un hueco podría corresponder a un horario sin monitoreo.
* La hora pico usa el mayor promedio por hora con datos. Consulta también su cobertura. La mayor caída usa sólo pares consecutivos de 10 segundos con base positiva. Un porcentaje de caída se expresa como magnitud positiva. Para comparar días se usan las mismas horas, minutos y segundos en ambos.
* La referencia es la mediana de la misma hora, minuto y segundo en los demás días del archivo. Requiere tres días adicionales con lectura y puede incluir fechas posteriores. Es un análisis retrospectivo, no una predicción. Se mantiene fija al filtrar. Una alerta indica una caída de al menos 20 % frente a una referencia positiva y al menos tres veces la dispersión robusta (1,4826 por la mediana de las desviaciones absolutas). La gráfica marca si alguna muestra del bloque activó la alerta.
* Un posible incidente requiere 18 muestras seguidas en alerta, equivalentes a 3 minutos por intervalos de 10 segundos. Severidad media desde 20 %, alta desde 30 % y crítica desde 50 %. Son umbrales propuestos para la demo, sin validación de operaciones. No prueban una falla ni su causa.
* La tabla muestra eventos que tocan el filtro, sus límites completos y la peor caída dentro de la selección. La recuperación es la primera lectura que sale de alerta. Si faltan datos o referencia al final, se desconoce. El promedio de recuperación incluye sólo eventos completos con inicio observable y recuperación dentro de la selección. La referencia usa pocos días y no distingue festivos.
* Los duplicados eliminados corresponden al ZIP completo. La API sólo muestra esas cifras si el archivo coincide byte por byte con el CSV verificado. Si cambia, full_dataset_source queda en null.
