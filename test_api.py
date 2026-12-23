"""Pruebas unitarias para api.py usando TestClient y mocks sin acceso a internet."""

import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import api
import clima


def _crear_respuesta_mock(cuerpo, status=200):
    """Crea una respuesta HTTP simulada compatible con 'with urlopen(...)'."""
    respuesta = MagicMock()
    respuesta.status = status
    respuesta.read.return_value = cuerpo.encode("utf-8")
    respuesta.__enter__.return_value = respuesta
    respuesta.__exit__.return_value = False
    return respuesta


class TestApiClima(unittest.TestCase):
    """Pruebas de los endpoints FastAPI de visor-clima."""

    def setUp(self):
        self.client = TestClient(api.app)

    def test_raiz_devuelve_estado_ok(self):
        respuesta = self.client.get("/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {"estado": "ok", "servicio": "visor-clima"},
        )

    def test_clima_sin_ciudad_devuelve_genova_y_bogota_y_guarda_en_sqlite(self):
        resp_genova = _crear_respuesta_mock(
            json.dumps(
                {
                    "current": {
                        "temperature_2m": 13.4,
                        "relative_humidity_2m": 78,
                        "weather_code": 61,
                        "wind_speed_10m": 8.2,
                    }
                }
            )
        )
        resp_bogota = _crear_respuesta_mock(
            json.dumps(
                {
                    "current": {
                        "temperature_2m": 18.9,
                        "relative_humidity_2m": 59,
                        "weather_code": 3,
                        "wind_speed_10m": 5.4,
                    }
                }
            )
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "api_test.db")
            with patch.dict(os.environ, {"CLIMA_DB": ruta_db}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    side_effect=[resp_genova, resp_bogota],
                ):
                    respuesta = self.client.get("/clima")

                historial = clima.obtener_historial(ruta_db)

        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertIn("ciudades", datos)
        self.assertEqual(len(datos["ciudades"]), 2)
        self.assertEqual(datos["ciudades"][0]["ciudad"], "Génova")
        self.assertEqual(datos["ciudades"][0]["temperatura"], 13.4)
        self.assertEqual(datos["ciudades"][0]["unidad"], "celsius")
        self.assertEqual(datos["ciudades"][0]["simbolo_unidad"], "°C")
        self.assertEqual(datos["ciudades"][0]["condicion"], "Lluvia ligera")
        self.assertEqual(datos["ciudades"][1]["ciudad"], "Bogotá")
        self.assertEqual(datos["ciudades"][1]["humedad"], 59)
        self.assertEqual(datos["ciudades"][1]["condicion"], "Nublado")
        self.assertEqual(len(historial), 2)
        self.assertEqual([r["ciudad"] for r in historial], ["Bogotá", "Génova"])

    def test_clima_con_ciudad_devuelve_json_y_guarda_en_sqlite(self):
        resp_geo = _crear_respuesta_mock(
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
        resp_clima = _crear_respuesta_mock(
            json.dumps(
                {
                    "current": {
                        "temperature_2m": 62.6,
                        "relative_humidity_2m": 44,
                        "weather_code": 0,
                        "wind_speed_10m": 9.0,
                    }
                }
            )
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "api_test.db")
            with patch.dict(
                os.environ,
                {"CLIMA_DB": ruta_db, "CLIMA_UNIDAD": "fahrenheit"},
                clear=True,
            ):
                with patch(
                    "clima.urllib.request.urlopen",
                    side_effect=[resp_geo, resp_clima],
                ):
                    respuesta = self.client.get("/clima?ciudad=Madrid")

                historial = clima.obtener_historial(ruta_db)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {
                "ciudad": "Madrid, España",
                "temperatura": 62.6,
                "unidad": "fahrenheit",
                "simbolo_unidad": "°F",
                "humedad": 44,
                "viento": 9.0,
                "condicion": "Despejado",
            },
        )
        self.assertEqual(len(historial), 1)
        self.assertEqual(historial[0]["ciudad"], "Madrid, España")
        self.assertEqual(historial[0]["unidad"], "fahrenheit")

    def test_clima_ciudad_inexistente_devuelve_404(self):
        resp_geo_vacia = _crear_respuesta_mock(json.dumps({"results": []}))

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "api_test.db")
            with patch.dict(os.environ, {"CLIMA_DB": ruta_db}, clear=True):
                with patch("clima.urllib.request.urlopen", return_value=resp_geo_vacia):
                    respuesta = self.client.get("/clima?ciudad=CiudadQueNoExiste")

                historial = clima.obtener_historial(ruta_db)

        self.assertEqual(respuesta.status_code, 404)
        self.assertIn("No se encontró la ciudad", respuesta.json()["detail"])
        self.assertEqual(historial, [])

    def test_clima_ciudad_vacia_devuelve_400(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "api_test.db")
            with patch.dict(os.environ, {"CLIMA_DB": ruta_db}, clear=True):
                respuesta = self.client.get("/clima?ciudad=%20%20")

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("nombre de ciudad válido", respuesta.json()["detail"])

    def test_clima_error_de_red_devuelve_502(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "api_test.db")
            with patch.dict(os.environ, {"CLIMA_DB": ruta_db}, clear=True):
                with patch(
                    "clima.urllib.request.urlopen",
                    side_effect=urllib.error.URLError("fallo de red"),
                ):
                    respuesta = self.client.get("/clima")

        self.assertEqual(respuesta.status_code, 502)
        self.assertIn("Error de red", respuesta.json()["detail"])

    def test_historial_vacio_devuelve_lista_vacia(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "vacio.db")
            with patch.dict(os.environ, {"CLIMA_DB": ruta_db}, clear=True):
                respuesta = self.client.get("/historial")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), [])

    def test_historial_devuelve_consultas_y_respeta_limite(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_db = str(Path(tmpdir) / "historial.db")
            clima.guardar_consulta(
                ruta_db,
                "Génova",
                {
                    "temperature_2m": 12.0,
                    "relative_humidity_2m": 75,
                    "wind_speed_10m": 5.0,
                    "weather_code": 3,
                },
            )
            clima.guardar_consulta(
                ruta_db,
                "Bogotá",
                {
                    "temperature_2m": 17.5,
                    "relative_humidity_2m": 60,
                    "wind_speed_10m": 6.5,
                    "weather_code": 1,
                },
            )
            clima.guardar_consulta(
                ruta_db,
                "Madrid, España",
                {
                    "temperature_2m": 20.0,
                    "relative_humidity_2m": 40,
                    "wind_speed_10m": 8.0,
                    "weather_code": 0,
                },
            )

            with patch.dict(os.environ, {"CLIMA_DB": ruta_db}, clear=True):
                respuesta = self.client.get("/historial?limite=2")

        self.assertEqual(respuesta.status_code, 200)
        registros = respuesta.json()
        self.assertEqual(len(registros), 2)
        self.assertEqual([r["ciudad"] for r in registros], ["Madrid, España", "Bogotá"])

    def test_historial_limite_invalido_devuelve_422(self):
        for limite in (0, -1):
            with self.subTest(limite=limite):
                respuesta = self.client.get(f"/historial?limite={limite}")
                self.assertEqual(respuesta.status_code, 422)


if __name__ == "__main__":
    unittest.main()
