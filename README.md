# visor-clima

Consulta el clima actual desde la API pública de Open-Meteo usando únicamente la librería estándar de Python (sin paquetes externos).

## Configuración

Copia el archivo de ejemplo `.env.example` a `.env` y ajusta los valores que necesites:

- **Windows (PowerShell):**
  ```powershell
  Copy-Item .env.example .env
  ```
- **Linux / macOS:**
  ```bash
  cp .env.example .env
  ```

Variables disponibles:

- `CLIMA_TIMEOUT`: tiempo máximo de espera en segundos para la petición HTTP (entero mayor a `0`; por defecto `10`).
- `CLIMA_UNIDAD`: unidad de temperatura enviada a Open-Meteo y mostrada en consola (`celsius` o `fahrenheit`; por defecto `celsius`).
- `CLIMA_DB`: ruta del archivo SQLite donde se guarda el historial de consultas (por defecto `visor_clima.db`).

Las variables ya definidas en el entorno del sistema tienen prioridad y no son sobrescritas por `.env`.

## Ejecución

Sin argumentos, mantiene el comportamiento por defecto:

```bash
python clima.py
```

Para consultar el clima actual de cualquier ciudad mediante la API de geocodificación de Open-Meteo, usa la opción `--ciudad`:

```bash
python clima.py --ciudad "Madrid"
```

Para consultar el historial de consultas guardadas en SQLite:

```bash
python clima.py --historial
python clima.py --historial --limite 5
```

## Pruebas

```bash
python -m unittest -v
```
