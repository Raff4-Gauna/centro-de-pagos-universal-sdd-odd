# 2026-12-26 — deps-minimatch-tldts

- **Nivel:** O0
- **Intención:** cerrar los cuatro advisories moderados del frontend y el `tldts-core` deprecado actualizando
  `frontend/pnpm-lock.yaml` solo dentro de los rangos ya declarados:
  - `typescript-eslint` 8.72.1 → 8.77.0: su `typescript-estree` pasa de `minimatch` 10.2.6 a 11.x, que corrige
    GHSA-g3hv-75wg-m249 (`>=11.0.1`) y GHSA-c859-jr93-m5j4 (`>=11.0.8`). Lo trae `eslint-config-next` 16.5.3, que pide
    `^8.56.0`; 8.77.0 acepta `eslint` 9 y `typescript` `<6.1.0`.
  - `semver` 6.3.1 → 6.3.2 (ReDoS, `>=6.3.2`), vía `next` → `styled-jsx` → `@babel/core`, que pide `^6.3.1`.
  - `postcss-selector-parser` 6.1.5 → 6.1.6 (complejidad cuadrática, `>=6.1.6`), vía `tailwindcss` → `postcss-nested`,
    que pide `^6.1.1`.
  - `tldts` 7.4.19 → 7.6.x, vía `tough-cookie` 6.0.2 (pide `^7.0.5`): deja `tldts-core` 7.4.20, deprecado ("Partial
    release… Use >=7.4.22").

  Cierra dos de los tres seguimientos de dependencias de `context/11 §5` (`minimatch` y `tldts-core`). El override de
  `cross-spawn` queda: `eslint` 9.39.5, la última 9.x, sigue pidiendo `^7.0.6`, y la 10 es un salto mayor.
- **Alcance esperado:** `frontend/pnpm-lock.yaml` y esta entrada, sin tocar `package.json` ni `pnpm-workspace.yaml`. El
  lockfile es zona roja (dependencias, T-PLT-06): PR con label `zona-roja` y veredicto del `reviewer`. Su diff es
  generado y puede pasar las ~150 líneas; si cambia de versión algún paquete fuera de esta lista (salvo las dependencias
  nuevas que traen estos), se frena y se anota. El tablero se actualiza en el cierre de la sesión.
- **Cómo se verifica:** `pnpm audit` sin hallazgos (hoy, 4 moderados); el diff del lockfile solo mueve esos paquetes y
  lo que ellos traen; `pnpm lint`, `pnpm typecheck`, `pnpm format:check`, `pnpm test` y `pnpm build` en verde; CI
  completo en verde en el head del PR (en particular `deps-audit`, `lint`, `typecheck`, `tests` y `build`).

## Qué se hizo
- `corepack pnpm update --lockfile-only typescript-eslint "@typescript-eslint/*" tldts tldts-core semver
  postcss-selector-parser`, con pnpm 12.16.1 (su `--depth` es ilimitado por defecto, así que llega a las dependencias
  indirectas). Solo cambió `frontend/pnpm-lock.yaml` (+127 −111).
- Versiones que cambian (documento principal del lockfile; el primero no cambia):
  - `typescript-eslint` y sus 10 paquetes `@typescript-eslint/*`: 8.72.1 → 8.77.0.
  - `minimatch` 10.2.6 → 11.0.23 (desde 11.0.8 tiene las dos correcciones), con `brace-expansion` 5.0.12 → 5.1.6 y
    `@isaacs/nonrecursive-glob-match` 1.1.13, nuevo.
  - `semver` 6.3.1 → 6.3.2. La línea 7.x ya estaba en 7.8.6, la última, y no se movió.
  - `postcss-selector-parser` 6.1.5 → 6.1.6, que deja de usar `cssesc` 3.0.0 (sale del lockfile).
  - `tldts` 7.4.19 → 7.6.10 y `tldts-core` 7.4.20 → 7.6.10. Los trae solo `jsdom`, dependencia de desarrollo de los
    tests.
  - Ningún otro paquete cambia de versión: 635 antes y después.
- pnpm avisa que `eslint` 9.39.5 quedó marcado `deprecated` (recomienda 10.17.0). Es un salto mayor y queda fuera de
  esta entrada, como seguimiento.

## Resultado
Hecho en #336 (`6a5a65b`).

Hecho. Local, con Node 24.14.0 (CI usa el 24.22.2 de `.nvmrc`):
- `pnpm audit`: sin hallazgos (antes, 4 moderados); `--audit-level high`, salida 0.
- `pnpm install --frozen-lockfile` y después `pnpm lint` (0 advertencias), `pnpm typecheck`, `pnpm format:check` y
  `pnpm build` en verde.
- `pnpm test`: 106 archivos y 1263 tests en verde.

CI: pipeline completo en verde sobre `ed9aadf` (ver el PR).

Corrección (no bloqueante del `reviewer` de #336): las rutas de dos paquetes en la intención estaban incompletas. A
`semver` 6 lo piden con `^6.3.1` cinco paquetes: `@babel/core` (lo trae `eslint-plugin-react-hooks`, vía
`eslint-config-next`; `styled-jsx` lo tiene solo como dependencia opcional), `@babel/helper-compilation-targets`,
`eslint-plugin-import`, `eslint-plugin-react` y `node-exports-info` (vía `resolve`). A `postcss-selector-parser` lo pide
también `tailwindcss`, de forma directa (`^6.1.2`). Los rangos citados y el lockfile no cambian.

## Preguntas nuevas (Q-xxx)
Ninguna. Seguimiento nuevo: `eslint` 9.39.5 marcado `deprecated`; pasar a la 10 es un cambio propio. La 10.17.0
también pide `cross-spawn` `^7.0.6`, así que el override sigue aun con la 10.
