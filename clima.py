"""Consulta el clima actual de Génova y Bogotá desde la API pública de Open-Meteo."""

import argparse
import contextlib
import json
import os
import sqlite3
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL_API = "https://api.open-meteo.com/v1/forecast"
URL_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
TIMEOUT_SEGUNDOS = 10
UNIDAD_DEFECTO = "celsius"
UNIDADES_TEMPERATURA = {
    "celsius": "°C",
    "fahrenheit": "°F",
}
DB_DEFECTO = "visor_clima.db"
LIMITE_HISTORIAL_DEFECTO = 10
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


class CiudadNoEncontradaError(ErrorClima):
    """Error cuando la geocodificación no encuentra la ciudad solicitada."""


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


def obtener_ruta_db():
    """Lee CLIMA_DB desde os.environ o devuelve la ruta SQLite por defecto."""
    return os.environ.get("CLIMA_DB", "").strip() or DB_DEFECTO


@contextlib.contextmanager
def _abrir_conexion(ruta_o_conexion):
    """Provee una conexión SQLite con commit automático, cerrándola solo si se abrió aquí."""
    if isinstance(ruta_o_conexion, sqlite3.Connection):
        with ruta_o_conexion:
            yield ruta_o_conexion
        return

    ruta_str = str(ruta_o_conexion)
    if ruta_str != ":memory:":
        Path(ruta_str).parent.mkdir(parents=True, exist_ok=True)

    conexion = sqlite3.connect(ruta_str)
    with contextlib.closing(conexion):
        with conexion:
            yield conexion


def _crear_tabla_consultas(conexion):
    """Crea la tabla consultas si aún no existe."""
    conexion.execute(
        """
        CREATE TABLE IF NOT EXISTS consultas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_utc TEXT NOT NULL,
            ciudad TEXT NOT NULL,
            temperatura REAL NOT NULL,
            unidad TEXT NOT NULL,
            humedad REAL NOT NULL,
            viento REAL NOT NULL,
            condicion TEXT NOT NULL
        )
        """
    )


def inicializar_db(ruta_o_conexion=DB_DEFECTO):
    """Inicializa la base de datos SQLite y la tabla consultas."""
    try:
        with _abrir_conexion(ruta_o_conexion) as conexion:
            _crear_tabla_consultas(conexion)
    except sqlite3.Error as exc:
        raise ErrorClima(f"Error al inicializar la base de datos: {exc}") from None


def guardar_consulta(ruta_o_conexion, ciudad, datos, unidad=UNIDAD_DEFECTO):
    """Guarda una consulta de clima exitosa usando parámetros enlazados."""
    campos = (
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "weather_code",
    )
    if not isinstance(datos, dict) or any(campo not in datos for campo in campos):
        raise ErrorClima("Faltan datos del clima para guardar en el historial.")

    fecha_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    unidad_valida = _normalizar_unidad(unidad)
    condicion = describir_codigo(datos["weather_code"])

    try:
        with _abrir_conexion(ruta_o_conexion) as conexion:
            _crear_tabla_consultas(conexion)
            conexion.execute(
                """
                INSERT INTO consultas (
                    fecha_utc, ciudad, temperatura, unidad, humedad, viento, condicion
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fecha_utc,
                    ciudad,
                    datos["temperature_2m"],
                    unidad_valida,
                    datos["relative_humidity_2m"],
                    datos["wind_speed_10m"],
                    condicion,
                ),
            )
    except sqlite3.Error as exc:
        raise ErrorClima(f"Error al guardar la consulta en la base de datos: {exc}") from None


def obtener_historial(ruta_o_conexion, limite=LIMITE_HISTORIAL_DEFECTO):
    """Obtiene las últimas consultas guardadas ordenadas de la más reciente a la más antigua."""
    if not isinstance(limite, int) or isinstance(limite, bool) or limite <= 0:
        raise ErrorClima("El límite del historial debe ser un entero mayor a 0.")

    try:
        with _abrir_conexion(ruta_o_conexion) as conexion:
            _crear_tabla_consultas(conexion)
            cursor = conexion.execute(
                """
                SELECT id, fecha_utc, ciudad, temperatura, unidad, humedad, viento, condicion
                FROM consultas
                ORDER BY id DESC
                LIMIT ?
                """,
                (limite,),
            )
            filas = cursor.fetchall()
    except sqlite3.Error as exc:
        raise ErrorClima(f"Error al leer el historial de la base de datos: {exc}") from None

    columnas = (
        "id",
        "fecha_utc",
        "ciudad",
        "temperatura",
        "unidad",
        "humedad",
        "viento",
        "condicion",
    )
    return [dict(zip(columnas, fila)) for fila in filas]


def formatear_historial(registros):
    """Formatea una lista de registros del historial para consola."""
    if not registros:
        return "No hay consultas registradas en el historial."

    lineas = ["Historial de consultas"]
    for registro in registros:
        simbolo = UNIDADES_TEMPERATURA[_normalizar_unidad(registro["unidad"])]
        lineas.append(
            f"  #{registro['id']} | {registro['fecha_utc']} | {registro['ciudad']} | "
            f"{registro['temperatura']} {simbolo} | {registro['humedad']} % | "
            f"{registro['viento']} km/h | {registro['condicion']}"
        )
    return "\n".join(lineas)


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


def _consultar_json(url, timeout=TIMEOUT_SEGUNDOS):
    """Realiza una petición HTTP GET y devuelve el cuerpo JSON como diccionario."""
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

    if not isinstance(datos, dict):
        raise ErrorClima("La respuesta de la API no es un JSON válido.")

    return datos


def buscar_ciudad(nombre_ciudad, timeout=TIMEOUT_SEGUNDOS):
    """Busca coordenadas de una ciudad en la API de geocodificación de Open-Meteo."""
    nombre = nombre_ciudad.strip()
    if not nombre:
        raise ErrorClima("Debes indicar un nombre de ciudad válido.")

    parametros = urllib.parse.urlencode({"name": nombre, "count": 1, "language": "es"})
    url = f"{URL_GEOCODING}?{parametros}"
    datos = _consultar_json(url, timeout=timeout)

    resultados = datos.get("results")
    if not isinstance(resultados, list) or not resultados:
        raise CiudadNoEncontradaError(f"No se encontró la ciudad '{nombre}'.")

    ubicacion = resultados[0]
    if (
        not isinstance(ubicacion, dict)
        or "latitude" not in ubicacion
        or "longitude" not in ubicacion
    ):
        raise CiudadNoEncontradaError(f"No se encontró la ciudad '{nombre}'.")

    nombre_encontrado = ubicacion.get("name") or nombre
    pais = ubicacion.get("country")
    etiqueta = f"{nombre_encontrado}, {pais}" if pais else nombre_encontrado
    return etiqueta, ubicacion["latitude"], ubicacion["longitude"]


def obtener_clima(latitud, longitud, timeout=TIMEOUT_SEGUNDOS, unidad=UNIDAD_DEFECTO):
    """Obtiene la sección 'current' del clima desde Open-Meteo."""
    unidad_valida = _normalizar_unidad(unidad)
    url = (
        f"{URL_API}?latitude={latitud}&longitude={longitud}"
        "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        f"&temperature_unit={unidad_valida}"
    )

    datos = _consultar_json(url, timeout=timeout)
    if not isinstance(datos.get("current"), dict):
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


def parsear_argumentos(argv=None):
    """Analiza los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Consulta el clima actual usando la API pública de Open-Meteo."
    )
    parser.add_argument(
        "--ciudad",
        help="Nombre de la ciudad a consultar mediante geocodificación de Open-Meteo.",
    )
    parser.add_argument(
        "--historial",
        action="store_true",
        help="Muestra las últimas consultas guardadas en el historial.",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=LIMITE_HISTORIAL_DEFECTO,
        help="Cantidad máxima de consultas a mostrar con --historial (por defecto: 10).",
    )
    return parser.parse_args(argv)


def main(ruta_env=".env", argv=None):
    """Carga la configuración desde .env y muestra el clima actual o el historial."""
    args = parsear_argumentos(argv)
    cargar_env(ruta_env)
    ruta_db = obtener_ruta_db()

    if args.historial:
        try:
            registros = obtener_historial(ruta_db, limite=args.limite)
            print(formatear_historial(registros))
        except ErrorClima as error:
            print(f"No se pudo consultar el historial: {error}")
        return

    timeout = obtener_timeout()
    unidad = obtener_unidad()

    if args.ciudad is not None:
        try:
            ciudad, latitud, longitud = buscar_ciudad(args.ciudad, timeout=timeout)
            datos = obtener_clima(latitud, longitud, timeout=timeout, unidad=unidad)
            salida = formatear_clima(ciudad, datos, unidad=unidad)
            guardar_consulta(ruta_db, ciudad, datos, unidad=unidad)
            print(salida)
        except ErrorClima as error:
            print(f"No se pudo obtener el clima de {args.ciudad}: {error}")
        return

    ciudad_defecto = os.environ.get("CIUDAD_DEFECTO", "").strip() or CIUDAD_DEFECTO_PREDETERMINADA
    try:
        ciudad, latitud, longitud = resolver_ciudad(ciudad_defecto)
        datos = obtener_clima(latitud, longitud, timeout=timeout, unidad=unidad)
        salida = formatear_clima(ciudad, datos, unidad=unidad)
        guardar_consulta(ruta_db, ciudad, datos, unidad=unidad)
        print(salida)
    except ErrorClima as error:
        print(f"No se pudo obtener el clima de {ciudad_defecto}: {error}")


if __name__ == "__main__":
    main()
