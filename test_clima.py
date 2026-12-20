"""Pruebas unitarias para clima.py usando solo la librería estándar."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import clima


def _crear_respuesta_mock(cuerpo, status=200):
    """Crea una respuesta HTTP simulada compatible con 'with urlopen(...)'."""
    respuesta = MagicMock()
    respuesta.status = status
    respuesta.read.return_value = cuerpo.encode("utf-8")
    respuesta.__enter__.return_value = respuesta
    respuesta.__exit__.return_value = False
    return respuesta


class TestDescribirCodigo(unittest.TestCase):
    """Pruebas para describir_codigo."""

    def test_codigos_conocidos(self):
        self.assertEqual(clima.describir_codigo(0), "Despejado")
        self.assertEqual(clima.describir_codigo(3), "Nublado")
        self.assertEqual(clima.describir_codigo(61), "Lluvia ligera")
        self.assertEqual(clima.describir_codigo(95), "Tormenta eléctrica")

    def test_codigo_desconocido(self):
        self.assertEqual(
            clima.describir_codigo(999),
            "Condición desconocida (código 999)",
        )


class TestFormatearClima(unittest.TestCase):
    """Pruebas para formatear_clima."""

    def test_formatear_clima_incluye_todos_los_campos(self):
        datos = {
            "temperature_2m": 18.5,
            "relative_humidity_2m": 65,
            "wind_speed_10m": 11.2,
            "weather_code": 2,
        }
        salida = clima.formatear_clima("Bogotá", datos)

        self.assertIn("Bogotá", salida)
        self.assertIn("18.5 °C", salida)
        self.assertIn("65 %", salida)
        self.assertIn("11.2 km/h", salida)
        self.assertIn("Parcialmente nublado", salida)

    def test_formatear_clima_datos_incompletos(self):
        with self.assertRaises(clima.ErrorClima):
            clima.formatear_clima("Génova", {"temperature_2m": 12.0})


class TestObtenerClima(unittest.TestCase):
    """Pruebas para obtener_clima usando mocks sobre urllib.request.urlopen."""

    def test_obtener_clima_respuesta_valida(self):
        current_esperado = {
            "temperature_2m": 19.2,
            "relative_humidity_2m": 58,
            "weather_code": 2,
            "wind_speed_10m": 7.5,
        }
        cuerpo = json.dumps(
            {
                "latitude": 4.711,
                "longitude": -74.0721,
                "current": current_esperado,
            }
        )
        url_esperada = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=4.711&longitude=-74.0721"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        )

        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock(cuerpo),
        ) as mock_urlopen:
            resultado = clima.obtener_clima(4.7110, -74.0721)

        self.assertEqual(resultado, current_esperado)
        mock_urlopen.assert_called_once_with(url_esperada, timeout=10)

    def test_obtener_clima_error_de_red(self):
        with patch(
            "clima.urllib.request.urlopen",
            side_effect=urllib.error.URLError("fallo de red"),
        ):
            with self.assertRaises(clima.ErrorClima) as contexto:
                clima.obtener_clima(44.4056, 8.9463)

        self.assertIn("Error de red", str(contexto.exception))

    def test_obtener_clima_timeout(self):
        casos = [
            ("TimeoutError directo", TimeoutError("timed out")),
            (
                "URLError con TimeoutError",
                urllib.error.URLError(TimeoutError("timed out")),
            ),
        ]
        for nombre, error in casos:
            with self.subTest(caso=nombre):
                with patch("clima.urllib.request.urlopen", side_effect=error):
                    with self.assertRaises(clima.ErrorClima) as contexto:
                        clima.obtener_clima(44.4056, 8.9463)

                self.assertIn("Tiempo de espera agotado", str(contexto.exception))

    def test_obtener_clima_error_http(self):
        error_http = urllib.error.HTTPError(
            clima.URL_API,
            503,
            "Service Unavailable",
            {},
            None,
        )
        with patch("clima.urllib.request.urlopen", side_effect=error_http):
            with self.assertRaises(clima.ErrorClima) as contexto:
                clima.obtener_clima(44.4056, 8.9463)

        self.assertIn("Error HTTP 503", str(contexto.exception))

    def test_obtener_clima_json_malformado(self):
        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock("{json invalido"),
        ):
            with self.assertRaises(clima.ErrorClima) as contexto:
                clima.obtener_clima(4.7110, -74.0721)

        self.assertIn("JSON válido", str(contexto.exception))

    def test_obtener_clima_sin_seccion_current(self):
        cuerpo = json.dumps({"latitude": 4.711})
        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock(cuerpo),
        ):
            with self.assertRaises(clima.ErrorClima) as contexto:
                clima.obtener_clima(4.7110, -74.0721)

        self.assertIn("current", str(contexto.exception))


class TestConfiguracionEnv(unittest.TestCase):
    """Pruebas para la carga de variables desde .env y valores por defecto."""

    def test_cargar_env_lee_claves_ignora_vacias_y_comentarios(self):
        contenido = (
            "\n"
            "# Comentario inicial\n"
            "  # Comentario con sangría\n"
            "LINEA_SIN_IGUAL\n"
            '  CIUDAD_DEFECTO = "Bogota"  \n'
            "API_TIMEOUT=15\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_env = Path(tmpdir) / ".env"
            ruta_env.write_text(contenido, encoding="utf-8")

            with patch.dict(os.environ, {}, clear=True):
                clima.cargar_env(ruta_env)
                self.assertEqual(os.environ.get("CIUDAD_DEFECTO"), "Bogota")
                self.assertEqual(os.environ.get("API_TIMEOUT"), "15")

    def test_cargar_env_no_sobrescribe_variables_existentes(self):
        contenido = "CIUDAD_DEFECTO=Bogota\nAPI_TIMEOUT=20\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_env = Path(tmpdir) / ".env"
            ruta_env.write_text(contenido, encoding="utf-8")

            with patch.dict(os.environ, {"CIUDAD_DEFECTO": "Genoa"}, clear=True):
                clima.cargar_env(ruta_env)
                self.assertEqual(os.environ.get("CIUDAD_DEFECTO"), "Genoa")
                self.assertEqual(os.environ.get("API_TIMEOUT"), "20")

    def test_valores_por_defecto_cuando_no_existe_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_inexistente = Path(tmpdir) / ".env"

            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(
                    clima.obtener_configuracion(ruta_inexistente),
                    ("Genoa", 10),
                )

    def test_api_timeout_invalido_usa_valor_por_defecto(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_inexistente = Path(tmpdir) / ".env"

            with patch.dict(os.environ, {"API_TIMEOUT": "invalido"}, clear=True):
                self.assertEqual(
                    clima.obtener_configuracion(ruta_inexistente),
                    ("Genoa", 10),
                )

    def test_main_usa_valores_por_defecto_sin_env(self):
        cuerpo = json.dumps(
            {
                "current": {
                    "temperature_2m": 16.0,
                    "relative_humidity_2m": 70,
                    "weather_code": 0,
                    "wind_speed_10m": 8.0,
                }
            }
        )
        url_esperada = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=44.4056&longitude=8.9463"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        )
        salida = io.StringIO()

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_inexistente = Path(tmpdir) / ".env"
            with patch.dict(os.environ, {}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    return_value=_crear_respuesta_mock(cuerpo),
                ) as mock_urlopen:
                    with contextlib.redirect_stdout(salida):
                        clima.main(ruta_inexistente)

        mock_urlopen.assert_called_once_with(url_esperada, timeout=10)
        self.assertIn("Génova", salida.getvalue())

    def test_main_usa_variables_de_env(self):
        cuerpo = json.dumps(
            {
                "current": {
                    "temperature_2m": 19.0,
                    "relative_humidity_2m": 60,
                    "weather_code": 1,
                    "wind_speed_10m": 6.5,
                }
            }
        )
        url_esperada = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=4.711&longitude=-74.0721"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        )
        salida = io.StringIO()

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_env = Path(tmpdir) / ".env"
            ruta_env.write_text("CIUDAD_DEFECTO=Bogota\nAPI_TIMEOUT=5\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    return_value=_crear_respuesta_mock(cuerpo),
                ) as mock_urlopen:
                    with contextlib.redirect_stdout(salida):
                        clima.main(ruta_env)

        mock_urlopen.assert_called_once_with(url_esperada, timeout=5)
        self.assertIn("Bogotá", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
