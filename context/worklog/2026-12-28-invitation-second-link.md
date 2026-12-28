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
…

## Resultado
…

## Preguntas nuevas (Q-xxx)
…
