# 2026-12-22 — integrations-missing-tests-backend

- **Nivel:** O1
- **Intención:** completar los tests del backend que la verificación de SPEC-04 (`verification.md §8`, H-2 y H-6) encontró
  faltantes, antes de *Verified* (decisión del dueño del 2026-12-22). Solo tests: no cambia código de producción. Si un
  test nuevo revela un bug, queda `xfail(strict=True)` con el motivo y se reporta, sin arreglarlo.
  1. H-2 / AC-INT-14: la prueba de conexión contra un socket local real que acepta y nunca contesta termina dentro del
     límite configurado (midiendo el tiempo, timeouts chicos).
  2. De #276: test de servicio de `regenerate_webhook_key` con la organización suspendida.
  3. T-INT-15: la corrida y `--dry-run` de `integrations_reencrypt_credentials` sin `--operator` terminan con código 2.
  4. De #278: chequeos de `scripts/e2e_integrations.py` (revisar si ya los cubrió #280).
  5. De #279: `401`/`403` en `test_webhook_key_no_store.py`.
- **Alcance esperado:** archivos de test en `backend/tests/integrations/` (y `scripts/tests/` si hiciera falta),
  `specs/04-integration-management/verification.md` (filas H-2 y H-6 de §8; AC-INT-14 en §1 si pasa a ✔) y esta entrada.
- **Cómo se verifica:** los tests nuevos pasan en el contenedor de dev sobre la BD de test, junto con los archivos
  relacionados; `ruff check` y `ruff format --check` en verde; ningún archivo de test pasa ~400 líneas (`C-14`); los tests
  de arquitectura (red solo por el cliente del motor, T-ENG-29) siguen en verde.

## Qué se hizo
(se completa al cerrar)

## Resultado
(se completa al cerrar)

## Preguntas nuevas (Q-xxx)
Ninguna por ahora.
