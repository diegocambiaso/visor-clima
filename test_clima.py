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

    def test_formatear_clima_fahrenheit(self):
        datos = {
            "temperature_2m": 65.3,
            "relative_humidity_2m": 55,
            "wind_speed_10m": 9.4,
            "weather_code": 0,
        }
        salida = clima.formatear_clima("Génova", datos, unidad="fahrenheit")

        self.assertIn("65.3 °F", salida)
        self.assertNotIn("°C", salida)

    def test_formatear_clima_unidad_invalida_usa_celsius(self):
        datos = {
            "temperature_2m": 20.0,
            "relative_humidity_2m": 50,
            "wind_speed_10m": 5.0,
            "weather_code": 1,
        }
        salida = clima.formatear_clima("Génova", datos, unidad="kelvin")

        self.assertIn("20.0 °C", salida)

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
            "&temperature_unit=celsius"
        )

        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock(cuerpo),
        ) as mock_urlopen:
            resultado = clima.obtener_clima(4.7110, -74.0721)

        self.assertEqual(resultado, current_esperado)
        mock_urlopen.assert_called_once_with(url_esperada, timeout=10)

    def test_obtener_clima_con_fahrenheit_y_timeout(self):
        current_esperado = {
            "temperature_2m": 66.5,
            "relative_humidity_2m": 58,
            "weather_code": 2,
            "wind_speed_10m": 7.5,
        }
        cuerpo = json.dumps({"current": current_esperado})
        url_esperada = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=4.711&longitude=-74.0721"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
            "&temperature_unit=fahrenheit"
        )

        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock(cuerpo),
        ) as mock_urlopen:
            resultado = clima.obtener_clima(4.7110, -74.0721, timeout=5, unidad="fahrenheit")

        self.assertEqual(resultado, current_esperado)
        mock_urlopen.assert_called_once_with(url_esperada, timeout=5)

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
            io.BytesIO(),
        )
        self.addCleanup(error_http.close)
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
    """Pruebas para cargar_env, CLIMA_TIMEOUT y CLIMA_UNIDAD."""

    def test_cargar_env_lee_claves_ignora_vacias_y_comentarios(self):
        contenido = (
            "\n"
            "# Comentario inicial\n"
            "  # Comentario con sangría\n"
            "LINEA_SIN_IGUAL\n"
            '  CLIMA_UNIDAD = "fahrenheit"  \n'
            "CLIMA_TIMEOUT=15\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_env = Path(tmpdir) / ".env"
            ruta_env.write_text(contenido, encoding="utf-8")

            with patch.dict(os.environ, {}, clear=True):
                clima.cargar_env(ruta_env)
                self.assertEqual(os.environ.get("CLIMA_UNIDAD"), "fahrenheit")
                self.assertEqual(os.environ.get("CLIMA_TIMEOUT"), "15")

    def test_cargar_env_no_sobrescribe_variables_existentes(self):
        contenido = "CLIMA_UNIDAD=fahrenheit\nCLIMA_TIMEOUT=20\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_env = Path(tmpdir) / ".env"
            ruta_env.write_text(contenido, encoding="utf-8")

            with patch.dict(os.environ, {"CLIMA_UNIDAD": "celsius"}, clear=True):
                clima.cargar_env(ruta_env)
                self.assertEqual(os.environ.get("CLIMA_UNIDAD"), "celsius")
                self.assertEqual(os.environ.get("CLIMA_TIMEOUT"), "20")

    def test_cargar_env_archivo_inexistente_no_falla(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_inexistente = Path(tmpdir) / ".env"
            with patch.dict(os.environ, {}, clear=True):
                clima.cargar_env(ruta_inexistente)
                self.assertEqual(os.environ, {})

    def test_obtener_timeout_valido_y_valores_por_defecto(self):
        casos = [
            ({}, 10),
            ({"CLIMA_TIMEOUT": "15"}, 15),
            ({"CLIMA_TIMEOUT": "0"}, 10),
            ({"CLIMA_TIMEOUT": "-3"}, 10),
            ({"CLIMA_TIMEOUT": "3.5"}, 10),
            ({"CLIMA_TIMEOUT": "abc"}, 10),
        ]
        for entorno, esperado in casos:
            with self.subTest(entorno=entorno):
                with patch.dict(os.environ, entorno, clear=True):
                    self.assertEqual(clima.obtener_timeout(), esperado)

    def test_obtener_unidad_valida_y_valor_por_defecto(self):
        casos = [
            ({}, "celsius"),
            ({"CLIMA_UNIDAD": "celsius"}, "celsius"),
            ({"CLIMA_UNIDAD": "fahrenheit"}, "fahrenheit"),
            ({"CLIMA_UNIDAD": "FAHRENHEIT"}, "fahrenheit"),
            ({"CLIMA_UNIDAD": "kelvin"}, "celsius"),
        ]
        for entorno, esperado in casos:
            with self.subTest(entorno=entorno):
                with patch.dict(os.environ, entorno, clear=True):
                    self.assertEqual(clima.obtener_unidad(), esperado)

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
            "&temperature_unit=celsius"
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
                        clima.main(ruta_inexistente, argv=[])

        mock_urlopen.assert_called_once_with(url_esperada, timeout=10)
        self.assertIn("Génova", salida.getvalue())
        self.assertIn("°C", salida.getvalue())

    def test_main_usa_variables_de_env(self):
        cuerpo = json.dumps(
            {
                "current": {
                    "temperature_2m": 66.2,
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
            "&temperature_unit=fahrenheit"
        )
        salida = io.StringIO()

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_env = Path(tmpdir) / ".env"
            ruta_env.write_text(
                "CIUDAD_DEFECTO=Bogota\nCLIMA_TIMEOUT=5\nCLIMA_UNIDAD=fahrenheit\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    return_value=_crear_respuesta_mock(cuerpo),
                ) as mock_urlopen:
                    with contextlib.redirect_stdout(salida):
                        clima.main(ruta_env, argv=[])

        mock_urlopen.assert_called_once_with(url_esperada, timeout=5)
        self.assertIn("Bogotá", salida.getvalue())
        self.assertIn("°F", salida.getvalue())


class TestGeocodificacionYCli(unittest.TestCase):
    """Pruebas para parsear_argumentos, buscar_ciudad y la opción --ciudad."""

    def test_parsear_argumentos_sin_ciudad(self):
        args = clima.parsear_argumentos([])
        self.assertIsNone(args.ciudad)

    def test_parsear_argumentos_con_ciudad(self):
        args = clima.parsear_argumentos(["--ciudad", "Madrid"])
        self.assertEqual(args.ciudad, "Madrid")

    def test_buscar_ciudad_respuesta_valida_codifica_url(self):
        cuerpo = json.dumps(
            {
                "results": [
                    {
                        "name": "Buenos Aires",
                        "country": "Argentina",
                        "latitude": -34.61315,
                        "longitude": -58.37723,
                    }
                ]
            }
        )
        url_esperada = (
            "https://geocoding-api.open-meteo.com/v1/search"
            "?name=Buenos+Aires&count=1&language=es"
        )

        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock(cuerpo),
        ) as mock_urlopen:
            resultado = clima.buscar_ciudad("Buenos Aires")

        self.assertEqual(resultado, ("Buenos Aires, Argentina", -34.61315, -58.37723))
        mock_urlopen.assert_called_once_with(url_esperada, timeout=10)

    def test_buscar_ciudad_con_tildes_codifica_url(self):
        cuerpo = json.dumps(
            {
                "results": [
                    {
                        "name": "Bogotá",
                        "country": "Colombia",
                        "latitude": 4.60971,
                        "longitude": -74.08175,
                    }
                ]
            }
        )

        with patch(
            "clima.urllib.request.urlopen",
            return_value=_crear_respuesta_mock(cuerpo),
        ) as mock_urlopen:
            clima.buscar_ciudad("Bogotá")

        url_llamada = mock_urlopen.call_args.args[0]
        self.assertIn("name=Bogot%C3%A1", url_llamada)

    def test_buscar_ciudad_no_encontrada(self):
        casos = [
            ("sin results", json.dumps({"generationtime_ms": 0.1})),
            ("results vacío", json.dumps({"results": []})),
        ]
        for nombre_caso, cuerpo in casos:
            with self.subTest(caso=nombre_caso):
                with patch(
                    "clima.urllib.request.urlopen",
                    return_value=_crear_respuesta_mock(cuerpo),
                ):
                    with self.assertRaises(clima.ErrorClima) as contexto:
                        clima.buscar_ciudad("CiudadInexistente")

                self.assertIn("No se encontró la ciudad", str(contexto.exception))

    def test_buscar_ciudad_nombre_vacio(self):
        with self.assertRaises(clima.ErrorClima):
            clima.buscar_ciudad("   ")

    def test_buscar_ciudad_error_de_red(self):
        with patch(
            "clima.urllib.request.urlopen",
            side_effect=urllib.error.URLError("fallo DNS"),
        ):
            with self.assertRaises(clima.ErrorClima) as contexto:
                clima.buscar_ciudad("Madrid")

        self.assertIn("Error de red", str(contexto.exception))

    def test_main_con_ciudad_muestra_clima(self):
        respuesta_geo = _crear_respuesta_mock(
            json.dumps(
                {
                    "results": [
                        {
                            "name": "Madrid",
                            "country": "España",
                            "latitude": 40.4165,
                            "longitude": -3.70256,
                        }
                    ]
                }
            )
        )
        respuesta_clima = _crear_respuesta_mock(
            json.dumps(
                {
                    "current": {
                        "temperature_2m": 15.2,
                        "relative_humidity_2m": 45,
                        "weather_code": 0,
                        "wind_speed_10m": 10.5,
                    }
                }
            )
        )
        salida = io.StringIO()

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_inexistente = Path(tmpdir) / ".env"
            with patch.dict(os.environ, {}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    side_effect=[respuesta_geo, respuesta_clima],
                ) as mock_urlopen:
                    with contextlib.redirect_stdout(salida):
                        clima.main(ruta_inexistente, argv=["--ciudad", "Madrid"])

        self.assertEqual(mock_urlopen.call_count, 2)
        self.assertEqual(
            mock_urlopen.call_args_list[0].args[0],
            "https://geocoding-api.open-meteo.com/v1/search?name=Madrid&count=1&language=es",
        )
        self.assertEqual(
            mock_urlopen.call_args_list[1].args[0],
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=40.4165&longitude=-3.70256"
            "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
            "&temperature_unit=celsius",
        )
        texto = salida.getvalue()
        self.assertIn("Madrid, España", texto)
        self.assertIn("15.2 °C", texto)
        self.assertIn("45 %", texto)
        self.assertIn("10.5 km/h", texto)
        self.assertIn("Despejado", texto)

    def test_main_con_ciudad_no_encontrada_sin_traza(self):
        respuesta_geo = _crear_respuesta_mock(json.dumps({"results": []}))
        salida = io.StringIO()

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_inexistente = Path(tmpdir) / ".env"
            with patch.dict(os.environ, {}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    return_value=respuesta_geo,
                ):
                    with contextlib.redirect_stdout(salida):
                        clima.main(
                            ruta_inexistente,
                            argv=["--ciudad", "CiudadInexistente"],
                        )

        texto = salida.getvalue()
        self.assertIn("No se encontró la ciudad", texto)
        self.assertNotIn("Traceback", texto)


if __name__ == "__main__":
    unittest.main()
