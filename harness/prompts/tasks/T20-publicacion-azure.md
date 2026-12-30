---
id: T20
title: Configuración segura de producción
status: done
phase: 3-integracion
depends_on: [T19]
requirements: [RNF-01]
estimate: 4h
tests: [tests/unit/test_production_settings.py]
touches: [src/config/settings.py, tests/unit/test_production_settings.py, harness/context/12-decisions.md]
---
# T20 - Configuración segura de producción

## Objetivo

Añadir a `Settings` los campos necesarios para un despliegue en producción con límites de tasa, modo ambiente, conteo de proxies y control de historial. Estos campos permiten pasar de un desarrollo sin restricciones a un entorno endurecido que cumpla con las restricciones globales (límites holgados por IP, historial en el celular, etc.).

## Contexto

La aplicación actualmente usa valores por defecto de desarrollo (`AUTH_MODE=header`, sin límites de tasa, `store_history=True`). Para publicar en Azure App Service y cumplir los casos de revisión (muchos usuarios detrás de la misma IP, headers `X-Forwarded-For` con puerto, etc.) se requieren campos nuevos que ya están definidos en el plan de publicación pero aún no están implementados en el dataclass `Settings`.

## Alcance

1. **`src/config/settings.py`**: Añadir los nuevos campos al dataclass `Settings` y sus parsers en `_PARSERS`, y validaciones finales en `from_env`.
2. **`tests/unit/test_production_settings.py`**: Pruebas que cubren los escenarios de producción y desarrollo.
3. **`harness/context/12-decisions.md`**: Registrar la decisión D-XX sobre configuración de producción (se añade nueva entrada, no se borra).

## Contrato

Los nuevos campos de `Settings` (todos con su variable de entornomayúscula correspondiente):

| Campo | Tipo | Por defecto |
|---|---|---|
| `environment` | `development` o `production` | `development` |
| `enable_rate_limits` | bool | `False` |
| `token_requests_per_ip_hour` | int > 0 | 30 |
| `analyses_per_ip_day` | int > 0 | 30 |
| `analyses_per_user_day` | int > 0 | 5 |
| `analyses_global_day` | int > 0 | 40 |
| `max_concurrent_analyses` | int > 0 | 2 |
| `trusted_proxy_hops` | int >= 0 | 0 |
| `store_history` | bool | `True` |

**Validaciones en `from_env`:**
- `environment` debe ser `development` o `production`; otro valor lanza `ValueError`.
- `enable_rate_limits` solo tiene efecto cuando `environment` es `production`; en `development` se ignora y queda `False`.
- Los campos `*_per_ip_hour`, `*_per_user_day`, `*_global_day` deben ser > 0.
- `trusted_proxy_hops` debe ser >= 0.
- `store_history` debe ser `true` o `false`.

**Comportamiento esperado (pruebas a escribir):**

- `test_safe_production_settings_load`: con todas las variables seguras, `Settings.from_env` carga sin error y `environment == "production"`.
- `test_unsafe_production_settings_are_rejected`: parámetros como `AUTH_MODE=header`, `CORS_ORIGINS="*"`, `ENABLE_RATE_LIMITS="false"`, `TRANSCRIBER="auto"`, `STORE_HISTORY="true"` en modo producción lanzan `ValueError` con el nombre de la variable.
- `test_development_keeps_permissive_defaults`: sin variables, `auth_mode == "header"` y `enable_rate_limits == False`.
- `test_proxy_hops_accepts_zero_and_rejects_negative`: `TRUSTED_PROXY_HOPS="0"` acepta; `-1` lanza `ValueError`.

## Definición de hecho

- [ ] Pruebas escritas en `tests/unit/test_production_settings.py` y visibles en `tests:` de esta tarea.
- [ ] Ejecutar `python -m pytest -q` y ver que las nuevas pruebas fallan (por implementar).
- [ ] Implementar los campos, sus parsers en `_PARSER` y las validaciones al final de `from_env`.
- [ ] Ejecutar la suite completa: en verde.
- [ ] `ruff check . && ruff format --check .` sin diferencias.
- [ ] Estado actualizado: `python harness/tools/tasks.py status T20 done`.
- [ ] Registrar la decisión en `harness/context/12-decisions.md`.
- [ ] No hay commits.
