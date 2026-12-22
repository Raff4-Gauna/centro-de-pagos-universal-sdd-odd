# 2026-12-22 — parse5-advisory

- **Nivel:** O0
- **Intención:** volver a poner en verde `deps-audit`, que falla desde el 2026-12-22 por el advisory alto
  GHSA-wp8c-jm64-5g84 de `parse5` 8.0.1 (dependencia indirecta del frontend, vía `jsdom`; corregido en `>=8.1.1`). Bloquea
  todo PR, entre ellos #289 (verificación de 04).
- **Alcance esperado:** `frontend/pnpm-workspace.yaml` (`overrides`), `frontend/pnpm-lock.yaml` y esta entrada. Las
  dos rutas de `frontend/` son zona roja (dependencias, T-PLT-06): PR con label `zona-roja` y veredicto del `reviewer`.
- **Cómo se verifica:** `pnpm audit --audit-level high` sin hallazgos; `pnpm typecheck`, `pnpm lint`, `pnpm test` y
  `pnpm build` en verde; CI completo en verde en el head del PR (en particular `deps-audit`).

## Qué se hizo
- `deps-audit` solo bloquea severidad alta o crítica: el único bloqueante era `parse5` 8.0.1 (GHSA-wp8c-jm64-5g84, alto),
  traído por `jsdom` 30.1.3 (entorno de los tests de vitest, dependencia de desarrollo); no llega al build de producción.
- `overrides: parse5: ^8.1.1` en `frontend/pnpm-workspace.yaml`; el lockfile resuelve `parse5@8.1.1`, que arrastra
  `entities` 9.0.0. Quitar el override cuando `jsdom` traiga `parse5` >= 8.1.1 por sí solo.
- Siguen 4 moderados que no bloquean: los dos de `minimatch` ya anotados (exigen `minimatch` 11) y dos de `semver` (ReDoS).

## Resultado
Hecho. Local: `pnpm audit --audit-level high` sin hallazgos (4 moderados); `pnpm typecheck`, `pnpm lint`,
`pnpm format:check` y `pnpm build` en verde; `pnpm test` 104 archivos / 1211 tests en verde (en dos mitades). CI: ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
