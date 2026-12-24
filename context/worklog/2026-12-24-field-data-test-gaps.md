# 2026-12-24 — field-data-test-gaps

- **Nivel:** O1
- **Intención:** cerrar los huecos de tests que dejaron las revisiones de la serie Q-452 y de Q-457 en SPEC-04
  (`verification.md §8`). Solo tests y documentos: no cambia código de producción. Si un test nuevo revela un bug,
  queda `xfail(strict=True)` con el motivo y se reporta, sin arreglarlo.
  1. **H-17:** detalle por HTTP cuando un campo público pasa a secreto y la migración falla (`200`, solo lo declarado no
     secreto, sin el valor), en `backend/tests/integrations/api/test_field_data_detail.py`.
  2. **H-24:** lectura de un vínculo cuyo proveedor salió del registry (se devuelve como está guardado); corrida cortada a
     mitad de los vínculos (audita lo confirmado y relanza); corrida cortada cuando la auditoría también falla.
  3. **H-26:** el caso `register_without_store` afirma el campo `mode` con `not_available`.
  4. **H-27:** precedencia del `409 field_data_outdated` frente a `403` (rol), `404` (integración desactualizada de otra
     organización: `404`, no `409`) y `429` (throttle).
  5. **H-28:** por HTTP, solo los `public_fields` del juego no se pueden migrar con la configuración sana → `409
     field_data_outdated`.
  6. **H-29:** `field_data_outdated` en el `it.each` de `test_RN_INT_04_a_final_refusal_%s_empties_the_form` de
     `CredentialsDialog.test.tsx`.
  7. `specs/04-integration-management/verification.md`: H-17, H-24 y H-26 a H-29 resueltos con los nombres de los tests.
- **Alcance esperado:** los archivos de test nombrados arriba (o archivos nuevos al lado si alguno pasa ~400 líneas),
  `verification.md` de 04 y esta entrada.
- **Cómo se verifica:** cada test nuevo falla con una mutación de producción que rompe lo que afirma (revertida después);
  `pytest tests/integrations tests/cross_tenant tests/architecture` en el contenedor sobre la BD de test; `pnpm test`,
  `pnpm typecheck` y `pnpm lint` en `frontend/`; `ruff check`, `ruff format --check` y `mypy .` en verde; ningún archivo
  pasa ~400 líneas (`C-14`); `python scripts/check_spec_state.py` sin drift.

## Qué se hizo
- **H-17:** `test_AC_INT_49_detail_hides_a_public_field_that_became_secret` en
  `backend/tests/integrations/api/test_field_data_detail.py` (170 líneas): `api_token` guardado como público; el detalle y
  el listado responden `200` con `public_fields` vacío, sin el valor en la respuesta ni en los logs, un log
  `read_detail`/`credentials`/`invalid_result` y la fila sin escribir. Mutación: el respaldo de `api/representation.py`
  devuelve lo guardado en vez de `declared_only` → falla (con el test vecino del respaldo); revertida.
- **H-24:** `test_AC_INT_47_branch_link_of_unregistered_provider_is_read_as_stored` en
  `services/test_branch_link_field_data.py` (331 líneas); `test_AC_INT_50_run_cut_among_links_audits_what_it_committed` y
  `test_AC_INT_50_run_cut_among_links_keeps_the_error_if_its_event_fails` en `services/test_migrate_branch_link_data.py`
  (257 líneas; la corrida se corta con `KeyboardInterrupt` en el segundo vínculo). Mutaciones, cada una revertida:
  `_data` del serializer devuelve `{}` para un proveedor fuera del registry → falla el primero; sin la llamada a
  `_record_interrupted` → fallan los dos de la corrida cortada; `_record_interrupted` relanza el error de la auditoría →
  falla el segundo. Siguen abiertos de H-24: la carrera con hilos (si se agrega la edición de `data` del vínculo) y la
  consulta diferida de más al desactivar o reactivar un vínculo.
- **H-26:** `test_Q_457_precedence_is_unchanged` (`api/test_field_data_conflict_links.py`, 295 líneas) afirma
  `{"mode": "not_available"}` en `register_without_store` (`FIELD_ERRORS`). Mutación: el error de
  `create_cash_register.py` en el campo `name` → falla ese caso; revertida.
- **H-27:** archivo nuevo `api/test_field_data_conflict_access.py` (182 líneas): `test_AC_INT_21_role_goes_before_field_data_outdated`
  (`operator` y `viewer`, siete operaciones, `403`), `test_AC_INT_16_other_organization_gets_404_not_field_data_outdated`
  (siete operaciones sobre filas desactualizadas de A pedidas desde B: `404` con el mismo cuerpo que un id inexistente,
  salvo `request_id`) y `test_RNF_INT_08_throttle_goes_before_field_data_outdated` (prueba de conexión y Stores con
  `1/min`: `409` y después `429`). Mutaciones, cada una revertida: `integration.test_connection` para todos los roles →
  falla el de `403`; `get_integration` y `stored_credentials` sin filtro de organización → falla el de `404` (llega al
  `409`); sin `ConnectionTestThrottle` y sin `ProviderLookupThrottle` → falla el caso de cada uno.
- **H-28:** `test_AC_INT_49_only_public_fields_outdated_answer_field_data_outdated` en
  `api/test_field_data_conflict_integrations.py` (351 líneas): configuración en la versión actual y el juego en una más
  nueva que el adaptador; `409 field_data_outdated` con el texto fijo, falla cerrado y el log es solo de `credentials`.
  Mutación: la resolución toma la versión del juego como la actual → falla; revertida.
- **H-29:** caso `field_data_outdated` en el `it.each` de `test_RN_INT_04_a_final_refusal_%s_empties_the_form`
  (`CredentialsDialog.test.tsx`, 398 líneas). Mutación: `field_data_outdated` fuera de `FINAL_CODES` en
  `integration-action-errors.ts` → falla; revertida.
- `specs/04-integration-management/verification.md`: H-17, H-24 (salvo la carrera con hilos y la consulta diferida) y
  H-26 a H-29 resueltos con los tests en §8; evidencia de AC-INT-49 en §1, cobertura de §2.1, resumen de §7 y §9.

## Resultado
Hecho. Sin cambios de código de producción, sin `xfail` y sin bugs nuevos. Backend: `pytest tests/integrations
tests/cross_tenant tests/architecture` 3373 passed sobre la BD de test; `ruff check`, `ruff format --check` y `mypy .`
(729 archivos) en verde. Frontend: `pnpm test` 1225 passed (104 archivos), `pnpm typecheck` y `pnpm lint` en verde.
`check_file_size.py`: todos dentro de 400 líneas. `check_spec_state.py` sin drift.

## Preguntas nuevas (Q-xxx)
Ninguna.
