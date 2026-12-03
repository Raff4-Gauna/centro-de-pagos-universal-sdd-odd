# 2026-12-03 — npm-advisories

- **Nivel:** O0
- **Intención:** volver a poner en verde `deps-audit`, que falla desde el 2026-12-03 por el advisory crítico
  GHSA-ghv9-86vm-4v8m de `cross-spawn` 7.0.6 (dependencia indirecta del frontend; corregido en `>=7.1.0`).
- **Alcance esperado:** `frontend/pnpm-workspace.yaml` (`overrides`), `frontend/pnpm-lock.yaml` y esta entrada. Las
  dos rutas de `frontend/` son zona roja (dependencias, T-PLT-06): PR con label `zona-roja` y veredicto del `reviewer`.
- **Cómo se verifica:** `pnpm audit` sin hallazgos altos ni críticos; `pnpm typecheck`, `pnpm test` y `pnpm build`
  en verde; CI completo en verde en el head del PR (en particular `deps-audit`).

## Qué se hizo
- `deps-audit` (`scripts/audit_deps.py`) solo bloquea severidad alta o crítica: el único bloqueante era `cross-spawn`
  7.0.6 (GHSA-ghv9-86vm-4v8m, crítico), traído por `eslint` (dependencia de desarrollo).
- `overrides: cross-spawn: ^7.1.0` en `frontend/pnpm-workspace.yaml`; el lockfile resuelve `cross-spawn@7.1.2`.
- `minimatch` 10.2.6 (GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4) es **moderado** y no bloquea; su corrección exige
  `minimatch` 11 (salto mayor de una dependencia indirecta), así que queda fuera de esta entrada.

## Resultado
Hecho. Local: `pnpm audit --audit-level high` sin hallazgos (2 moderados de `minimatch`), `pnpm typecheck` verde,
`pnpm test` 72 archivos / 631 tests verdes, `pnpm build` verde. CI: ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
