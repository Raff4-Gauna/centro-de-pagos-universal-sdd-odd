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
