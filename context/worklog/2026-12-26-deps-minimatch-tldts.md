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
…

## Resultado
…

## Preguntas nuevas (Q-xxx)
…
