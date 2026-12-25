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
- `lib/branch-link-errors.test.ts`: la tabla de `lookupErrorText` compara con `toBe`, con las frases completas de espera
  (antes, prefijos con `toContain`). Una mutación que agrega texto al final de la frase de espera hace fallar dos casos.
- `tests/integrations/commands/test_arguments.py` (nuevo): `positive_int` acepta enteros de 1 o más y rechaza `0`,
  negativos, texto, vacío y decimales con el mensaje exacto y sin traceback encadenado. Mutaciones `< 1` → `< 0` y sin
  `from None` hacen fallar 1 y 4 casos.
- `specs/00-platform/design.md §8`: la fila de runtime del backend suma `pyjwt[crypto]` 2.15.1, `cryptography` 50.0.2 y
  `httpx` 0.29.0 (las de `backend/pyproject.toml`); `actualizado:` pasa a 2026-12-24. Spec 00 1.0.27 con Historial.
- `context/11-estado-actual.md`: spec 00 1.0.27 y fuera los tres seguimientos cerrados.

## Resultado
Hecho en #324 (`ae5f2d2`).

## Preguntas nuevas (Q-xxx)
Ninguna.
