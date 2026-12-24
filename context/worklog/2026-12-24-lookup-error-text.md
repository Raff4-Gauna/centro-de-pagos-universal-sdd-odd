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
(se completa al cerrar)

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
