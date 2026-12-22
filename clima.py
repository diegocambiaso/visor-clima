"""Consulta el clima actual de Génova y Bogotá desde la API pública de Open-Meteo."""

import json
import os
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

URL_API = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SEGUNDOS = 10
UNIDAD_DEFECTO = "celsius"
UNIDADES_TEMPERATURA = {
    "celsius": "°C",
    "fahrenheit": "°F",
}
CIUDAD_DEFECTO_PREDETERMINADA = "Genoa"
CIUDADES = [
    ("Génova", 44.4056, 8.9463),
    ("Bogotá", 4.7110, -74.0721),
]
CATALOGO_CIUDADES = {
    "genoa": ("Génova", 44.4056, 8.9463),
    "genova": ("Génova", 44.4056, 8.9463),
    "bogota": ("Bogotá", 4.7110, -74.0721),
}

CODIGOS_WMO = {
    0: "Despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla con escarcha",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna intensa",
    56: "Llovizna helada ligera",
    57: "Llovizna helada intensa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia intensa",
    66: "Lluvia helada ligera",
    67: "Lluvia helada intensa",
    71: "Nieve ligera",
    73: "Nieve moderada",
    75: "Nieve intensa",
    77: "Granizo fino",
    80: "Chubascos ligeros",
    81: "Chubascos moderados",
    82: "Chubascos intensos",
    85: "Chubascos de nieve ligeros",
    86: "Chubascos de nieve intensos",
    95: "Tormenta eléctrica",
    96: "Tormenta eléctrica con granizo ligero",
    99: "Tormenta eléctrica con granizo fuerte",
}


class ErrorClima(Exception):
    """Error controlado al consultar o procesar datos del clima."""


def cargar_env(ruta=".env"):
    """Carga variables desde un archivo .env en os.environ sin sobrescribir las existentes."""
    archivo = Path(ruta)
    if not archivo.is_file():
        return

    with archivo.open(encoding="utf-8") as fichero:
        for linea_cruda in fichero:
            linea = linea_cruda.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue

            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            valor = valor.strip()
            if not clave:
                continue

            if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ('"', "'"):
                valor = valor[1:-1]

            os.environ.setdefault(clave, valor)


def obtener_timeout():
    """Lee CLIMA_TIMEOUT (entero > 0) desde os.environ o devuelve el valor por defecto."""
    valor = os.environ.get("CLIMA_TIMEOUT", "").strip()
    if not valor:
        return TIMEOUT_SEGUNDOS
    try:
        timeout = int(valor)
    except ValueError:
        return TIMEOUT_SEGUNDOS
    return timeout if timeout > 0 else TIMEOUT_SEGUNDOS


def obtener_unidad():
    """Lee CLIMA_UNIDAD (celsius o fahrenheit) desde os.environ o devuelve el valor por defecto."""
    valor = os.environ.get("CLIMA_UNIDAD", "").strip().lower()
    if valor in UNIDADES_TEMPERATURA:
        return valor
    return UNIDAD_DEFECTO


def _normalizar_unidad(unidad):
    """Normaliza la unidad de temperatura o devuelve UNIDAD_DEFECTO si no es válida."""
    if isinstance(unidad, str):
        valor = unidad.strip().lower()
        if valor in UNIDADES_TEMPERATURA:
            return valor
    return UNIDAD_DEFECTO


def resolver_ciudad(nombre_ciudad):
    """Obtiene (nombre_visible, latitud, longitud) a partir del nombre de la ciudad."""
    normalizado = unicodedata.normalize("NFKD", nombre_ciudad.strip().lower())
    clave = "".join(c for c in normalizado if not unicodedata.combining(c))
    if clave not in CATALOGO_CIUDADES:
        raise ErrorClima(f"Ciudad no soportada: '{nombre_ciudad}'.")
    return CATALOGO_CIUDADES[clave]


def obtener_clima(latitud, longitud, timeout=TIMEOUT_SEGUNDOS, unidad=UNIDAD_DEFECTO):
    """Obtiene la sección 'current' del clima desde Open-Meteo."""
    unidad_valida = _normalizar_unidad(unidad)
    url = (
        f"{URL_API}?latitude={latitud}&longitude={longitud}"
        "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        f"&temperature_unit={unidad_valida}"
    )

    try:
        with urllib.request.urlopen(url, timeout=timeout) as respuesta:
            if respuesta.status != 200:
                raise ErrorClima(
                    f"Respuesta HTTP inesperada ({respuesta.status}) al consultar la API."
                )
            contenido = respuesta.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise ErrorClima(f"Error HTTP {exc.code} al consultar la API.") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise ErrorClima("Tiempo de espera agotado al conectar con la API.") from None
        raise ErrorClima(f"Error de red al conectar con la API: {exc.reason}") from None
    except TimeoutError:
        raise ErrorClima("Tiempo de espera agotado al recibir datos de la API.") from None
    except UnicodeDecodeError:
        raise ErrorClima("La respuesta de la API no es un JSON válido.") from None

    try:
        datos = json.loads(contenido)
    except json.JSONDecodeError:
        raise ErrorClima("La respuesta de la API no es un JSON válido.") from None

    if not isinstance(datos, dict) or not isinstance(datos.get("current"), dict):
        raise ErrorClima("La respuesta de la API no contiene la sección 'current'.")

    return datos["current"]


def describir_codigo(codigo):
    """Traduce un código meteorológico WMO a español."""
    return CODIGOS_WMO.get(codigo, f"Condición desconocida (código {codigo})")


def formatear_clima(ciudad, datos, unidad=UNIDAD_DEFECTO):
    """Formatea los datos actuales del clima de una ciudad para consola."""
    campos = (
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "weather_code",
    )
    if not isinstance(datos, dict) or any(campo not in datos for campo in campos):
        raise ErrorClima("Faltan datos del clima en la respuesta de la API.")

    simbolo = UNIDADES_TEMPERATURA[_normalizar_unidad(unidad)]
    descripcion = describir_codigo(datos["weather_code"])
    return (
        f"Clima en {ciudad}\n"
        f"  Condición:   {descripcion}\n"
        f"  Temperatura: {datos['temperature_2m']} {simbolo}\n"
        f"  Humedad:     {datos['relative_humidity_2m']} %\n"
        f"  Viento:      {datos['wind_speed_10m']} km/h"
    )


def main(ruta_env=".env"):
    """Carga la configuración desde .env y muestra el clima actual."""
    cargar_env(ruta_env)
    timeout = obtener_timeout()
    unidad = obtener_unidad()
    ciudad_defecto = os.environ.get("CIUDAD_DEFECTO", "").strip() or CIUDAD_DEFECTO_PREDETERMINADA
    try:
        ciudad, latitud, longitud = resolver_ciudad(ciudad_defecto)
        datos = obtener_clima(latitud, longitud, timeout=timeout, unidad=unidad)
        print(formatear_clima(ciudad, datos, unidad=unidad))
    except ErrorClima as error:
        print(f"No se pudo obtener el clima de {ciudad_defecto}: {error}")


if __name__ == "__main__":
    main()
