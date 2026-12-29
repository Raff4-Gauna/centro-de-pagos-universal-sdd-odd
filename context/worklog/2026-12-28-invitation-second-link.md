# 2026-12-28 — invitation-second-link

- **Nivel:** O1
- **Intención:** corregir el hallazgo 10 de `specs/02-tenancy-rbac/verification.md §7`, a pedido del dueño: con
  "Aceptar invitación" ya mostrando un resultado, un segundo link pegado en esa pestaña cambia solo el fragmento, el
  navegador no recarga la página y `AcceptInvitation.tsx` lo ignora; la página sigue con el resultado anterior y el
  token nuevo queda en la barra de direcciones y en el historial. La página va a leer ese link como uno nuevo: saca el
  fragmento de la URL, como dice la fila de `/invitacion` de `design.md §3.9`, y muestra su resultado. No cambia
  ninguna regla ni la API: el código queda como ya dice el diseño.
- **Zona roja:** es el flujo de aceptar una invitación (roles). El dueño aceptó hacerlo en Carril O (2026-12-28), como
  H-10.
- **Alcance esperado:** `frontend/src/modules/tenancy/components/AcceptInvitation.tsx` (escuchar `hashchange`),
  `frontend/src/modules/tenancy/lib/invitation-token.ts` (si hace falta decir en un solo lugar qué es un fragmento),
  sus tests, `specs/02-tenancy-rbac/verification.md` (§5.1, §7 y §8: el hallazgo 10 resuelto) y este worklog. Sin
  backend ni contrato.
- **Cómo se verifica:**
  - Tests de pantalla que fallan antes y pasan después:
    - un segundo link pegado en la pestaña se lee y no deja el token;
    - un link pegado después de "no encontrada" se lee;
    - un fragmento sin token pegado después muestra "no encontrada";
    - la respuesta del link anterior no se muestra;
    - sin sesión, el link pegado espera en la pestaña.
  - La suite del frontend, `typecheck` y `lint` en verde.
  - En Edge sin interfaz, sobre un stack descartable con la imagen del frontend de esta rama, el caso que encontró la
    pre-pasada: estado del link nuevo, el token fuera de la barra, un pedido de aceptación. Además, repetir los pasos 1
    a 3 de la pre-pasada.
  - `check_spec_state` sin drift, gitleaks sin hallazgos y CI en verde.

## Qué se hizo
- Tests primero:
  - 6 casos en `AcceptInvitation.test.tsx`: pegar un link es cambiar la URL y disparar `hashchange`.
  - 4 de `hasFragment` en `lib/invitation-token.test.ts`.
  - Fallaban 9: 5 de pantalla y los 4 de `hasFragment`. El de cerrar la página pasaba antes y queda para que la página
    no siga escuchando.
- `AcceptInvitation.tsx`: una función `begin` acepta tanto el link con que abre la página como los que se pegan
  después, y un efecto escucha `hashchange`. `lib/invitation-token.ts`: `hasFragment`, que también usa
  `takeFragmentToken`. Comentarios al día.
- Sin guarda para una carrera: si llega la respuesta de un link anterior después de pegar otro, borra el token guardado
  del nuevo. Los dos pedidos van con la misma sesión, así que el único efecto (un `401` del nuevo junto con otra
  respuesta del anterior) no es alcanzable en la práctica.
- La primera corrida completa del frontend no arrancó 86 archivos: faltaba `xhr-sync-worker.js` de jsdom en el
  `node_modules` de esta copia. Se borró durante la corrida, y Defender no muestra detecciones. Se restauró desde la
  instalación principal, que tiene la misma versión. Después de la revisión, `eslint` no arrancó por la misma causa:
  faltaba el `index.js` de `eslint-import-resolver-node`. Faltaban archivos `.js` de CommonJS en unas 1500 carpetas
  de ese `node_modules` (cambiadas a las 20:02), que está bajo la carpeta temporal de Windows; los tests cargan los
  `.mjs`, por eso pasaban. Se reinstalaron las dependencias desde el store de pnpm, sin descargas ni cambios en el
  lockfile (`pnpm install --frozen-lockfile --offline --force`), y se repitieron todos los chequeos.
- Revisión: `reviewer` APROBADO sobre `c4aab32`, sin bloqueantes, con tres notas no bloqueantes, aplicadas:
  - El caso del fragmento sin token miraba la pantalla antes de que se dibujara, y pasaba también sin la condición
    `hasFragment` del listener. Ahora pegar un link corre dentro de `act`, y sin esa condición el caso falla.
  - Caso nuevo: "Reintentar" después de un link pegado manda el token de ese link (falla si la página guarda el del
    primero). Con él, `AcceptInvitation.test.tsx` pasaba de 400 líneas (C-14): los casos del link pegado pasan a
    `AcceptInvitationPastedLink.test.tsx`, y `AcceptInvitation.test.tsx` vuelve a quedar como en `main`.
  - `verification.md` separa lo que dio la pre-pasada (el estado del link nuevo) de lo que dio el script aparte.
- Tamaño: con la división, código y tests pasan de +143 a +252 líneas, por encima del umbral de `sdd-odd.md §4`
  (~5 archivos / ~150 líneas). Todo el aumento son tests; el código de producción es el que se revisó. El dueño
  aceptó el tamaño (2026-12-28).
- En el navegador:
  - imagen `runtime` del frontend construida desde `f7504e6`; el backend no cambió desde `bc6ab20`, así que su imagen
    se volvió a etiquetar;
  - un stack descartable `hub-pp02` nuevo, la pre-pasada completa y un script para el caso del hallazgo;
  - el stack se bajó con `down -v` al final.

## Resultado
- **Frontend:**
  - 1283 tests en verde: los 1272 de antes y los 11 nuevos.
  - `typecheck`, `lint` y `format:check` en verde.
  - Ningún archivo pasa de 400 líneas: `AcceptInvitation.test.tsx` vuelve a 313 y
    `AcceptInvitationPastedLink.test.tsx` tiene 187.
- **Fuerza de los tests** (cambios a propósito en `AcceptInvitation.tsx`, cada uno revertido):
  - con el código de `main`, fallan 6 de los 7 casos de pantalla (pasa el de cerrar la página);
  - sin la condición `hasFragment` del listener, solo el del fragmento sin token;
  - si la página guarda el token del primer link, solo el de "Reintentar";
  - sin quitar el listener al cerrar, 6 de los 7.
- **Pre-pasada repetida:**
  - El segundo link en la misma pestaña da "Invitación vencida", el estado del link nuevo.
  - El resto da lo mismo que antes: los pasos 1 a 3 como dice la tabla, la `list` de axe (`NavMenu.tsx`) en las tres
    páginas y el error de tiempo del script.
  - Los 7 errores de consola son los esperados: uno más que antes, el `400` del link nuevo, que ahora se envía.
- **Script del caso:**
  - El link nuevo muestra "Invitación para otra cuenta de Google", con un pedido de aceptación. Su token no queda en la
    barra, y la entrada nueva del historial tampoco lo guarda.
  - Un fragmento sin token da "Invitación no encontrada", sin pedidos.
  - El primer link otra vez da "Invitación aceptada" (Q-243).
  - Ningún pedido al stack del dueño.
- **`specs/02-tenancy-rbac/verification.md`:** el hallazgo 10 queda resuelto en §7, con sus filas de §5.1 y de §8.
  `check_spec_state` sin drift.
- **Merge:** `reviewer` APROBADO de nuevo sobre el head `51f9ed0`, sin hallazgos, y pipeline en verde. Mergeado en
  #356 (`3265433`).

## Preguntas nuevas (Q-xxx)
Ninguna.
