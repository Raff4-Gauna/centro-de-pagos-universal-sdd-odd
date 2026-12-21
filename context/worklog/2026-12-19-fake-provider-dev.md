# 2026-12-19 — fake-provider-dev

- **Nivel:** O1
- **Intención:** documentar cómo correr desarrollo con un proceso y varios hilos al usar el proveedor `fake`, cuyos
  Stores y POS viven en la memoria de un proceso (decisión del dueño del 2026-12-19, Q-451 a)), y
  cubrir los chequeos de `scripts/e2e_integrations.py` que la revisión de #278 encontró sin una falla que los pruebe.
- **Alcance esperado:** `infra/README.md`, `scripts/e2e_integrations.py` (el token también en las cabeceras),
  `scripts/tests/` (su test y el stack simulado en un módulo aparte, `C-14`), `tasks.md` de 04 (cierre de T-INT-52) y
  esta entrada. No cambian la app, el Compose versionado ni producción. `scripts/**` es zona roja: PR con label
  `zona-roja` y veredicto del `reviewer`.
- **Cómo se verifica:** cada falla nueva del stack simulado hace fallar su paso, y deja de hacerlo si se quita el chequeo
  (mutación); el test de las cabeceras falla antes del cambio. El procedimiento del README, seguido tal cual en un stack
  descartable, da `e2e passed`; el mismo stack con 2 workers da el `409`.

## Qué se hizo
- `infra/README.md`, "El proveedor `fake` y el E2E de integraciones": override fuera del repo con el flag y
  `GUNICORN_CMD_ARGS="--workers 1 --threads 8"` (gunicorn la aplica después de `gunicorn.conf.py`; `WEB_CONCURRENCY` no
  gana), por qué hace falta, qué se pierde al reiniciar y cómo correr el E2E.
- `e2e_integrations.py` busca el token también en las cabeceras de cada respuesta.
- Tests: una falla del stack simulado por cada chequeo propio del script, no solo los que nombró la revisión. El stack
  simulado pasó a `scripts/tests/e2e_integrations_fakes.py`.

## Resultado
Hecho. El test de las cabeceras falló antes del cambio. Mutaciones: quitar de a uno cada uno de los 34 chequeos del
script, incluidos los de respuestas mal formadas, hace fallar algún test; también 6 cambios que quitan solo una parte de
un chequeo compuesto (40 en total). En un stack descartable (Compose de dev, `settings.dev`, imagen `runtime` del frontend)
con el override: `e2e passed` dos veces seguidas. El mismo stack con 2 workers y la misma clave del JWT, 5 corridas: ninguna
pasó; una dio en la Caja `409 provider_rejected` con `reason: provider_not_found`, tres no encontraron el POS en
`provider-pos` y una se cortó por tiempo.
Con un worker sin hilos el login falla (`google_unavailable`).

**Tamaño:** supera el tope del Carril O (~5 archivos, ~150 líneas) y toca `scripts/` (zona roja); el dueño aceptó la
excepción el 2026-12-21.
El PR también marca T-INT-54 como mergeada y anota los seguimientos de su revisión.

## Preguntas nuevas (Q-xxx)
Ninguna.
