# Reglas del proyecto visor-clima

## Arquitectura y tecnología
- Lenguaje: Python (usar únicamente la librería estándar; no agregar dependencias externas).
- Mantener la lógica dividida en funciones pequeñas y claras en `clima.py`.
- Toda funcionalidad nueva o cambio de lógica debe incluir o actualizar pruebas en `test_clima.py` usando `unittest` y `unittest.mock` (las pruebas nunca deben depender de internet).

## Seguridad y configuración
- Nunca guardar secretos ni valores reales en el código ni subir el archivo `.env`.
- Si se agrega una nueva variable de entorno, documentarla en `.env.example` y en `README.md`.

## Límites del agente
- No modificar `LICENSE`, `.gitignore` ni `.github/workflows/tests.yml` salvo solicitud explícita.
- No ejecutar `git commit` ni `git push`; dejar los cambios listos para revisión humana.
- Al terminar cualquier cambio, resumir brevemente qué se modificó en cada archivo.

## Verificación obligatoria
- Ejecutar `python -m unittest -v` y confirmar que todas las pruebas terminen en `OK` antes de dar la tarea por finalizada.