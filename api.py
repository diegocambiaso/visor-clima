"""API web FastAPI para visor-clima reutilizando la lógica de clima.py."""

from fastapi import FastAPI, HTTPException, Query

import clima

clima.cargar_env()

app = FastAPI(
    title="visor-clima",
    description="API web para consultar el clima actual y su historial usando Open-Meteo y SQLite.",
)


def _consultar_y_guardar(nombre_ciudad, latitud, longitud, timeout, unidad, ruta_db):
    """Consulta el clima, guarda el resultado en SQLite y devuelve el diccionario JSON."""
    datos = clima.obtener_clima(latitud, longitud, timeout=timeout, unidad=unidad)
    campos = (
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "weather_code",
    )
    if not isinstance(datos, dict) or any(campo not in datos for campo in campos):
        raise clima.ErrorClima("Faltan datos del clima en la respuesta de la API.")

    clima.guardar_consulta(ruta_db, nombre_ciudad, datos, unidad=unidad)
    return {
        "ciudad": nombre_ciudad,
        "temperatura": datos["temperature_2m"],
        "unidad": unidad,
        "simbolo_unidad": clima.UNIDADES_TEMPERATURA[unidad],
        "humedad": datos["relative_humidity_2m"],
        "viento": datos["wind_speed_10m"],
        "condicion": clima.describir_codigo(datos["weather_code"]),
    }


@app.get("/")
def leer_raiz():
    """Endpoint de estado del servicio."""
    return {"estado": "ok", "servicio": "visor-clima"}


@app.get("/clima")
def obtener_clima_api(
    ciudad: str | None = Query(
        default=None,
        description="Nombre opcional de la ciudad a consultar.",
    )
):
    """Consulta el clima actual de una ciudad específica o de Génova y Bogotá."""
    timeout = clima.obtener_timeout()
    unidad = clima.obtener_unidad()
    ruta_db = clima.obtener_ruta_db()

    if ciudad is not None:
        if not ciudad.strip():
            raise HTTPException(
                status_code=400,
                detail="Debes indicar un nombre de ciudad válido.",
            )
        try:
            nombre_visible, latitud, longitud = clima.buscar_ciudad(ciudad, timeout=timeout)
            return _consultar_y_guardar(
                nombre_visible,
                latitud,
                longitud,
                timeout,
                unidad,
                ruta_db,
            )
        except clima.CiudadNoEncontradaError as error:
            raise HTTPException(status_code=404, detail=str(error)) from None
        except clima.ErrorClima as error:
            raise HTTPException(status_code=502, detail=str(error)) from None

    resultados = []
    try:
        for nombre_ciudad, latitud, longitud in clima.CIUDADES:
            resultados.append(
                _consultar_y_guardar(
                    nombre_ciudad,
                    latitud,
                    longitud,
                    timeout,
                    unidad,
                    ruta_db,
                )
            )
    except clima.ErrorClima as error:
        raise HTTPException(status_code=502, detail=str(error)) from None

    return {"ciudades": resultados}


@app.get("/historial")
def obtener_historial_api(
    limite: int = Query(
        default=clima.LIMITE_HISTORIAL_DEFECTO,
        gt=0,
        description="Cantidad máxima de consultas a devolver.",
    )
):
    """Devuelve las últimas consultas guardadas en SQLite."""
    try:
        return clima.obtener_historial(clima.obtener_ruta_db(), limite=limite)
    except clima.ErrorClima as error:
        raise HTTPException(status_code=500, detail=str(error)) from None
