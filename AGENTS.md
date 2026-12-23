# Reglas del proyecto visor-clima

## Arquitectura y tecnología
- Lenguaje: Python.
- `clima.py` (CLI y lógica principal de negocio, geocodificación, configuración y SQLite) debe usar únicamente la librería estándar de Python.
- La API web vive en `api.py`, reutiliza la lógica existente de `clima.py` sin duplicarla y utiliza las dependencias declaradas en `requirements.txt` (`fastapi`, `uvicorn`, `httpx`). No agregar dependencias externas innecesarias.
- Mantener la lógica dividida en funciones pequeñas y claras.
- Toda funcionalidad nueva o cambio de lógica debe incluir o actualizar pruebas en `test_clima.py` y/o `test_api.py` usando `unittest`, `unittest.mock` y `fastapi.testclient.TestClient` (las pruebas nunca deben depender de internet ni dejar archivos `.db` residuales en el repo).

## Seguridad y configuración
- Nunca guardar secretos ni valores reales en el código ni subir el archivo `.env`.
- Si se agrega una nueva variable de entorno, documentarla en `.env.example` y en `README.md`.

## Límites del agente
- No modificar `LICENSE`, `.gitignore` ni `.github/workflows/tests.yml` salvo solicitud explícita.
- No ejecutar `git commit` ni `git push`; dejar los cambios listos para revisión humana.
- Al terminar cualquier cambio, resumir brevemente qué se modificó en cada archivo.

## Verificación obligatoria
- Ejecutar `python -m unittest -v` y confirmar que todas las pruebas terminen en `OK` antes de dar la tarea por finalizada.
