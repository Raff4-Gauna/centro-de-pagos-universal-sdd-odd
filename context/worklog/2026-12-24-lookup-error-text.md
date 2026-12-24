# 2026-12-24 — lookup-error-text

- **Nivel:** O1
- **Intención:** cerrar H-14 de `specs/04-integration-management/verification.md §8` (elegido por el dueño el
  2026-12-24 antes de *Verified* de 04): `lookupErrorText` (`lib/branch-link-errors.ts`) y `posLookupErrorText`
  (`lib/cash-register-errors.ts`) son casi iguales; se unifican en una sola función sin cambiar ningún texto que ve el
  usuario.
- **Alcance esperado:** `frontend/src/modules/integrations/lib/branch-link-errors.ts`,
  `frontend/src/modules/integrations/lib/cash-register-errors.ts`, sus tests y quienes las importan si cambia el nombre;
  `specs/04-integration-management/verification.md` (H-14 resuelto), `context/11-estado-actual.md` y este worklog.
- **Cómo se verifica:** los tests de las dos funciones (o uno parametrizado que cubra los casos de ambas) en verde con los
  mismos textos; `pnpm test`, `pnpm lint`, `pnpm typecheck` y prettier en verde; `check_file_size` y
  `check_spec_state` sin drift; gitleaks sin hallazgos; CI en verde.

## Qué se hizo
- Antes del refactor, tests de las ramas que faltaban (pasan con el código anterior): `reason` desconocido o ausente
  en las dos funciones, `too_many_resources` en la de vínculos y `pos_store_mismatch` en la de Cajas
  (`lib/branch-link-errors.test.ts`, `lib/cash-register-errors.test.ts`).
- Una sola `lookupErrorText(error, texts)` en `lib/branch-link-errors.ts`, con el tipo `LookupTexts` (solo lo que
  difiere entre las dos listas). `posLookupErrorText` desaparece: `lib/cash-register-errors.ts` exporta
  `POS_LOOKUP_TEXTS`, que conserva el texto común de `too_many_resources` en la lista de puntos de venta. Los llamadores
  (`BranchLinkStoreField.tsx`, `CashRegisterDialog.tsx`) y los tests pasan los textos; ningún texto esperado cambió.
- Verificación: suite completa del frontend, `lint`, `typecheck` y prettier en verde; dos mutaciones (un caso de la
  función compartida y la tabla de `POS_LOOKUP_TEXTS`) hacen fallar los tests.
- `specs/04-integration-management/verification.md`: H-14 resuelto (§8) y fuera de la lista de abiertos;
  `context/11-estado-actual.md §3`: fuera de la lista de abiertos.

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
