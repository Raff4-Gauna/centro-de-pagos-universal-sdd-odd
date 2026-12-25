# 2026-12-25 — warning-contrast

- **Nivel:** O1 (ajuste de UI con causa clara). Decisión del dueño del 2026-12-24: de las tres observaciones de SPEC-00
  de la pre-pasada de 04 (`specs/04-integration-management/verification.md §6.1`), corregir solo el color `warning`; la
  lista de `NavMenu` y el `favicon` quedan como observaciones.
- **Intención:** que el color `warning` del tema llegue a 4,5:1 (WCAG 2.1 AA para texto normal) en los dos lugares donde
  hoy no llega. Con texto blanco encima (botón contenido, chip o aviso relleno) da 4,24:1, y como texto de un botón
  delineado sobre el fondo de página `#f5f6f7` da 3,92:1. Se oscurece `warning.main` de `#b26a00` a `#a26000` (un 9 %
  más oscuro, mismo tono), que da 4,99:1 y 4,61:1. Los demás colores de estado ya pasan y no cambian.
- **Alcance esperado:** `frontend/src/lib/design-tokens.ts` (`warning.main`) y `frontend/src/lib/theme.test.ts` (test de
  contraste de los colores de estado). Después del merge de H-31/H-32: la nota de §6.1 de `verification.md` de 04 y el
  tablero. Spec 00 no fija los valores de la paleta ("paleta provisoria neutra", `design.md §3.3.1`), así que no cambia.
- **Cómo se verifica:** un test que calcula el contraste WCAG de cada color de estado con su `contrastText` y con los dos
  fondos (`background.default` y `background.paper`). Falla con `#b26a00` y pasa con `#a26000`. También `pnpm test`,
  lint, typecheck y prettier, axe-core sobre una pantalla con avisos `warning` en el stack descartable, y CI en verde.

## Qué se hizo
_(se completa al cerrar)_

## Resultado
Ver el PR.
