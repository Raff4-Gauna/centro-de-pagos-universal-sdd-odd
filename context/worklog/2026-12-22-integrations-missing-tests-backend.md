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
- H-2 / AC-INT-14: `api/test_connection_test_hang.py`. Un adaptador de prueba que hereda del Fake hace su
  `test_connection` con `EngineHttpClient` (timeouts de 0,3 s; `read` de 0,6 s) contra un socket local que escucha y nunca
  se lee. La espera es el handshake TLS, que httpx cuenta en la fase `connect`: el motor lo da como `connection_failed` y la
  API responde `200 connection_error` (AC-INT-14 pide ese resultado, no un motivo). El test mide entre el límite `connect` y
  la suma de las fases más 3 s de margen; un temporizador cierra el socket a los 15 s para que un límite roto no cuelgue la
  suite. Mutación: con `connect` de 60 s el test falla (14,1 s). No cubre el proveedor que gotea (H-1, sigue abierto).
- De #276: `services/test_webhook_key_service.py`, el servicio con la organización suspendida después de resolver el
  contexto da `OrganizationSuspended`, sin cambiar la clave ni emitir eventos. Mutación: sin `ensure_writable` falla.
- T-INT-15: `test_RF_INT_15_run_and_dry_run_without_operator_exit_2` en `commands/test_reencrypt_command.py`.
- De #279: `401` (sin sesión, las 10 rutas) y `403` (`viewer` en las 8 escrituras) con `no-store` en
  `api/test_webhook_key_no_store.py`.
- De #278: ya cubierto por #280 (`scripts/tests/test_e2e_integrations.py`, worklog `2026-12-19-fake-provider-dev.md`); no se
  agregó nada.
- `verification.md` de 04: AC-INT-14 pasa a ✔ (46 ✔), H-2 resuelto y lo cubierto del backend en H-6.

## Resultado
Hecho. Sin cambios de código de producción y sin bugs nuevos. `pytest tests/integrations tests/architecture
tests/cross_tenant`: 3144 passed. `pytest -c scripts/pytest.ini scripts/tests/test_e2e_integrations.py`: 53 passed.
`ruff check`/`ruff format --check` (0.17.6) y `mypy` de los archivos tocados en verde; el mayor tiene 230 líneas.

## Preguntas nuevas (Q-xxx)
Ninguna.
