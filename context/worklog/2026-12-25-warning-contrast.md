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
- Worklog antes del cambio. Test primero: `test_RF_PLT_15_%s_reads_at_4_5_to_1_with_its_text_and_on_both_backgrounds`
  (`lib/theme.test.ts`, uno por color de estado) calcula el contraste WCAG con el `contrastText` y con los dos fondos
  del tema. Con `#b26a00` falla solo `warning` ("#b26a00 with #ffffff: 4.238…"); con `#a26000` pasan los seis.
- `lib/design-tokens.ts`: `warning.main` pasa a `#a26000`; el comentario de la paleta dice la regla y dónde se prueba.
  `light`, `dark` y `contrastText` no cambian.
- Frontend: 104 archivos y 1237 tests en verde (1231 más los 6 nuevos); lint, typecheck y prettier en verde. Después
  del rebase sobre `main` con H-31/H-32 (`31959c1`), 106 archivos y 1263 tests (1257 más los 6 nuevos), todo en verde.
- **Navegador:** Edge sin interfaz con axe-core 4.14.0 (regla `color-contrast`) sobre el stack descartable
  (`manual04/pw/axe_warning.py`), en la lista de integraciones y en los detalles "Cuenta principal" y "Caída".
  - Antes había 1, 3 y 4 violaciones: el chip "Error de conexión", blanco sobre `#b26a00` (4,23), y los botones
    "Desactivar", "Desconectar" y "Regenerar" sobre `#f5f6f7` (3,91).
  - Después no hay ninguna, y los cuatro elementos se dibujan con `rgb(162, 96, 0)`.
- **Documentos:** la nota de SPEC-00 de §6.1 de `verification.md` de 04 y el tablero. La rama se apiló sobre la de
  H-31/H-32 para no chocar en esas líneas, y se rebasó sobre `main` después de su merge (#327, `31959c1`).

## Resultado
Hecho en #328 (`819b9f7`). El `reviewer` señaló como no bloqueante el contraste en hover (4,39:1 sobre `#f5f6f7`);
queda para el dueño (`verification.md §6.1` de 04).

## Preguntas nuevas (Q-xxx)
Ninguna.
