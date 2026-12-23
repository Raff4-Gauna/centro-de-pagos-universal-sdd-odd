# 2026-12-23 — verify-total-deadline

- **Nivel:** O1
- **Intención:** actualizar la verificación de SPEC-03 (1.0.9) después de `T-ENG-34` (#297), `T-ENG-36` (#298) y
  `T-ENG-35` (#299), que agregan el tope total por operación en el cliente del motor, y cerrar con eso H-1 de SPEC-04.
  Solo tests y documentos: no cambia código de producción. Si un test nuevo revela un bug, queda `xfail(strict=True)`
  con el motivo y se reporta, sin arreglarlo.
  1. Test que falta (no bloqueante 1 del `reviewer` de #299): el tope total vence durante una **lectura** que sigue a
     una escritura; el cliente lanza `ProviderUnavailable(timeout)` y `run_hook` lo convierte en
     `ProviderUnknown(timeout)`, `retryable=False`. De punta a punta, en
     `backend/tests/integrations/engine/http/test_operation_deadline.py` (o en un archivo nuevo si pasa ~400 líneas).
  2. `specs/03-integrations-engine/verification.md`: filas AC-ENG-35 y AC-ENG-36, ejecución con números de esta corrida,
     tabla de T-ENG-34..36 contra design §3.13, no bloqueantes de #297 y #299 como O-37 en adelante, encabezado y conteo.
  3. `specs/03-integrations-engine/tasks.md` (T-ENG-35 ✅ y conciliación regenerada) y
     `scripts/spec_state_baseline.json` (AC-ENG-35 y AC-ENG-36 salen de `allow_missing_tests`).
  4. `specs/04-integration-management/verification.md`: H-1 resuelto con evidencia y el tiempo medido de
     `api/test_connection_test_hang.py`.
- **Alcance esperado:** los archivos de arriba y esta entrada.
- **Cómo se verifica:** el test nuevo pasa y falla con una mutación (sin la conversión de `run_hook`), revertida
  después; `pytest tests/integrations/engine tests/integrations/api/test_connection_test_hang.py tests/logging` y la
  suite completa del backend en el contenedor sobre la BD de test; `ruff check`, `ruff format --check` y `mypy .` en
  verde; ningún archivo de test pasa ~400 líneas (`C-14`); `python scripts/check_spec_state.py` sin drift.
