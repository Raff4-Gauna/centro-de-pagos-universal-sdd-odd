# 2026-12-24 — followups

- **Nivel:** O1
- **Intención:** cerrar los seguimientos menores que dejaron los PR del 2026-12-24 (pie de `context/11-estado-actual.md`):
  la tabla de `lookupErrorText` compara con `toContain`, así que un texto con sobrante pasaría; `positive_int`
  (`apps/integrations/management/arguments.py`) no tiene test propio; la línea `actualizado:` de
  `specs/00-platform/design.md` quedó en 2026-11-07; `§8` de ese diseño no lista `pyjwt`, `cryptography` ni `httpx`,
  que están fijadas en `backend/pyproject.toml` desde SPEC-01. Sin cambios de código de producción ni de RN/RF/AC.
- **Alcance esperado:** `frontend/src/modules/integrations/lib/branch-link-errors.test.ts`,
  `backend/tests/integrations/commands/test_arguments.py` (nuevo), `specs/00-platform/design.md`,
  `specs/00-platform/spec.sdd.md` (Historial 1.0.27), `context/11-estado-actual.md` y este worklog.
  `CredentialsDialog.test.tsx` (398 líneas) queda como está: no pasa el tope de C-14.
- **Cómo se verifica:** los tests nuevos en verde y una mutación de `positive_int` y otra de un texto de la tabla los
  hacen fallar; `pnpm test`/`lint`/`typecheck`, prettier y ruff en verde; las versiones nuevas de `§8` coinciden con
  `pyproject.toml`; `check_spec_state` sin drift; gitleaks sin hallazgos; CI en verde.

## Qué se hizo
Ver el PR.

## Resultado
Ver el PR.
