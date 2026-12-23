# visor-clima

Consulta el clima actual desde la API pública de Open-Meteo mediante CLI (solo librería estándar de Python) o mediante una API web con FastAPI.

## Instalación

Crea y activa el entorno virtual `.venv`, e instala las dependencias declaradas en `requirements.txt`:

- **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- **Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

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

## Ejecución (CLI)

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

## API web (FastAPI)

Con el entorno virtual activo, inicia el servidor de desarrollo:

```bash
uvicorn api:app --reload
```

Luego abre la documentación interactiva en:

- `http://127.0.0.1:8000/docs`

Endpoints disponibles:

- `GET /`: estado del servicio (`{"estado": "ok", "servicio": "visor-clima"}`).
- `GET /clima`: devuelve el clima actual de Génova y Bogotá y guarda ambas consultas en SQLite.
- `GET /clima?ciudad=Madrid`: consulta esa ciudad mediante geocodificación, la guarda en SQLite y devuelve HTTP `404` si no existe.
- `GET /historial`: devuelve las últimas consultas guardadas (acepta `?limite=5`, entero positivo; por defecto `10`).

## Docker

Construye la imagen Docker:

```bash
docker build -t visor-clima .
```

Ejecuta el contenedor exponiendo el puerto `8000`:

```bash
docker run --rm -p 8000:8000 visor-clima
```

La API quedará disponible en `http://127.0.0.1:8000/` y su documentación interactiva en `http://127.0.0.1:8000/docs`.

## Pruebas

```bash
python -m unittest -v
```
