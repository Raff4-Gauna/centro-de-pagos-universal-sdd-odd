# 2026-12-09 — silence-httpx-loggers

- **Nivel:** O0
- **Intención:** que los loggers de la biblioteca `httpx` y `httpcore` no escriban nada: `httpx` registra en INFO
  `HTTP Request: <método> <URL>` por pedido (host y ruta con IDs; la query ya sale redactada) y `httpcore` en DEBUG
  todos los headers, `Authorization` incluido. El motor ya registra `integrations.provider_request` con la plantilla de
  la ruta (SPEC-03 §3.11). Observación O-20 de `specs/03-integrations-engine/verification.md`; el dueño aceptó
  resolverla por Carril O antes de SPEC-05 (2026-12-09).
- **Alcance esperado:** `backend/apps/common/logging/setup.py` (`SILENCED_LOGGERS`), un test nuevo en
  `backend/tests/logging/` y esta entrada. Toca logs y secretos (C-06): PR con label `zona-roja` y veredicto del
  `reviewer`.
- **Cómo se verifica:** test nuevo que falla con el código actual (los dos loggers escriben a stdout; un pedido del
  cliente del motor con el root en DEBUG deja la URL y el header) y pasa después; `tests/logging`, `tests/identity`
  (`google_gateway.py` también usa `httpx`) y mypy en verde; CI completo en verde.

## Qué se hizo
- `SILENCED_LOGGERS` suma `httpx` y `httpcore` (con `NullHandler` y `propagate=False`, como los demás; alcanza a los
  hijos como `httpcore.http11`).
- Test `backend/tests/logging/test_RN_ENG_18_http_library_loggers.py`: un `error` en `httpx`, `httpcore` y
  `httpcore.http11` no escribe nada, y un pedido real de `EngineHttpClient` (transporte simulado, root en DEBUG) no
  deja en stdout ni stderr la URL, el host ni el header. Con `setup.py` de `main`, los 4 casos fallan.

## Resultado
Hecho. Test nuevo: 4 passed (4 failed sin el cambio). `tests/logging tests/identity tests/config`: 1209 passed y
4 fallos locales que no dependen del cambio: leen el `.env` de desarrollo (`PLATFORM_OPERATOR_EMAILS`, login con
Google activo) y en CI corren sin él. `mypy .`: sin errores. `ruff check` y `ruff format`: limpios.

## Preguntas nuevas (Q-xxx)
Ninguna.
