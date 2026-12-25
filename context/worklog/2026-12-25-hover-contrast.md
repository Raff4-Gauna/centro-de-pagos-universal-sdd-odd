# 2026-12-25 — hover-contrast

- **Nivel:** O1 (ajuste de UI con causa clara). Decisión del dueño del 2026-12-25 sobre la nota no bloqueante del
  `reviewer` de #328 (`specs/04-integration-management/verification.md §6.1`, "Hover"): corregir también el hover y
  escribir la regla de contraste en `context/07 §1`.
- **Intención:** que cada color de estado llegue a 4,5:1 (WCAG 2.1 AA) también con el puntero encima. En hover, MUI 9.6.0
  pinta el fondo de los botones `outlined` y `text` con su `main` al 4 % (`palette.action.hoverOpacity`); sobre
  `#f5f6f7`, `warning` (`#a26000`) queda en 4,39:1 y `success` (`#2e7d32`) en 4,4997:1. Se oscurecen, con el mismo tono,
  `warning.main` a `#9f5e00` (1,6 %; 4,53:1 en hover) y `success.main` a `#2e7c32` (0,4 %; 4,56:1).
- **Alcance esperado:** `frontend/src/lib/design-tokens.ts`, `frontend/src/lib/theme.test.ts`, `context/07 §1` (la
  regla), la nota de §6.1 de `verification.md` de 04 y el tablero.
- **Cómo se verifica:** el test de contraste de los colores de estado suma el fondo de hover (el `main` al
  `hoverOpacity` del tema sobre cada fondo, redondeado a 8 bits como lo pinta el navegador). Falla con `#a26000` y
  `#2e7d32` y pasa con los nuevos. También `pnpm test`, lint, typecheck, prettier y CI en verde.

## Qué se hizo
…

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
