---
actualizado: 2026-12-29
ultimo_commit: 325bac7
ultimo_pr: "#361"
modulo_activo: 04-integration-management (66 de 66 tareas mergeadas y verificado Con hallazgos; H-3, H-4, H-10 y H-31 a H-33 resueltos; espera la validación manual y Verified del dueño)
fase: 03 y 04 verificados Con hallazgos (sin bloqueantes); 00, 01 y 02 con verificación Con hallazgos
---

# Estado actual del proyecto
> Tablero vivo. **No duplica reglas de negocio**: dice dónde estamos y qué sigue. La fuente de verdad del detalle
> es `specs/NN-modulo/tasks.md` + `verification.md` + `git log`; si este archivo y git no coinciden, manda git y
> hay que correr `/reconcile`. **`README.md` y `specs/README.md` pueden estar desactualizados** (tienen tablas de
> estado viejas): si contradicen a este archivo, gana este.


## 1. Dónde estamos (2026-12-29)

| Módulo | Spec | Tareas | Código | Nota |
|---|---|---|---|---|
| 00-platform | Approved 1.0.30 | 43 ✅ (43) | 43 de 43 tareas | Verificación **Con hallazgos** (falta AC-PLT-01); ruleset activo; `T-PLT-43` (#352, AC-PLT-35, Q-066): el sobre de error escribe U+FFFD en lugar de un sustituto suelto (hallazgo 8 de 02, resuelto) |
| 01-identity-access | Approved 1.0.2 | 33 ✅ (33) | 33 de 33 tareas | Verificación conjunta **Con hallazgos** (#153): 38 ✔; Q-130 y Q-131 decididas; se cierra con 02 (Q-108) |
| 02-tenancy-rbac | Approved 1.0.6 | 41 ✅ (41) | 41 de 41 tareas | Verificación conjunta **Con hallazgos** (#153): 40 ✔ (AC-TEN-17 cerrado por T-TEN-40, #155); T-TEN-41 (#273, Q-434 a)) suma las acciones de integraciones a `allowed_actions`; falta la validación manual de la UI (la pre-pasada de Claude en navegador, `verification.md §5.1`, 2026-12-28, dio lo esperado en los pasos 1 a 3 y sumó el hallazgo 10, baja, UX, corregido el mismo día en Carril O, #356); Q-229 abierta, no bloquea; H-10 de 04 corregido en 02 (2026-12-28, Carril O); el hallazgo 8 de `verification.md §7` lo resolvió `T-PLT-43` de 00 (#352, Q-066), y su parte "Además" sigue abierta como hallazgo 9 (observación, no bloquea) |
| 03-integrations-engine | Approved 1.0.10 | 38 ✅ (38) | 38 de 38 tareas | Todas mergeadas (#201 a #238; `T-ENG-34..36` #297 a #299, tope total por operación, ADR-0014; `T-ENG-37..38` #302 y #304, versiones de esquema, ADR-0015). Verificación (#239, actualizada en #300 y #310, sobre `f50064c`): **Con hallazgos, sin bloqueantes**, 37 AC ✔; hallazgos nuevos O-39 a O-42. Falta el OK del dueño para *Verified* (O-30) |
| 04-integration-management | Approved 1.0.15 | 66 ✅ (66) | 66 de 66 tareas | Todas mergeadas (#167 a #286; serie Q-452 `T-INT-56..61`, #303 y #305 a #309, migraciones 0005 y 0006; Q-457 `T-INT-62..63`, #313 y #314; Q-422 a) y H-4 `T-INT-64..66`, #343, #344 y #345). Contrato 0.38.0. Verificación (#289, actualizada en #300, #310, en el cierre de H-16 sobre `e138021` y en el de H-3 y H-4 sobre `45961c9`): **Con hallazgos, sin bloqueantes**, 51 AC propios ✔ (el chequeo cuenta 58 con las referencias cruzadas, H-12); H-1 a H-5, H-10, H-11, H-14 a H-18, H-20 y H-25 a H-33 resueltos (H-3 y H-4, el 2026-12-27, spec 1.0.15; H-33, el mismo día, y H-10, el 2026-12-28, en Carril O); abiertos H-6 (parte), H-7 a H-9, H-12, H-13, H-19 y H-21 a H-24 (H-24 en parte). Pre-pasada de Claude en navegador (§6.1, 2026-12-24): 39 de 40 pasos como dice la tabla. Falta la validación manual del dueño (§6, 40 pasos) y su OK para *Verified*; bloquea a 06 |
| 05-mercadopago-adapter | Draft 0.3.0 | — | 0 % | `/clarify` parte 1 (2026-12-29): Q-501 a Q-510 en `clarifications.md`; el dueño decidió las cinco que bloqueaban *Clarified* (Q-501 b), Q-502 a), Q-503 a), Q-504 a) y Q-509 a)), aplicadas en la 0.3.0 (AC-MP-13 a AC-MP-16). Abiertas Q-505 a Q-508 y Q-510 (bloquean *Designed*). *Clarified* espera la parte 2, después de la segunda mitad de S-001 (la primera, sin pagos, en #334) |
| 06-charges | Draft | — | 0 % | Núcleo del dinero; hereda AC-CHG-18 de AC-TEN-28 (Q-244) |
| 07–14 | Por redactar / Futuro | — | 0 % | Ver `specs/ROADMAP.md` |

- **01 y 02:** todo el código planificado está en `main` (`T-IDA-00..32`, PR #63 a #149; `T-TEN-01..40`, PR #82 a
  #155), conciliado con git el 2026-11-27 (`check_spec_state.py`: sin drift). Ninguna tarea está 🧪 y ninguna spec
  está `Verified`. La verificación conjunta (PR #153, sobre `5536088`) dio **Con hallazgos** en las dos.
- **Decisiones del dueño del 2026-11-26** (después de #153): confirma el tope `refresh_ip` de 60/min por IP (Q-130);
  la prueba con Google real se posterga hasta tener hosting y no bloquea `Verified` de 01 (Q-131); la cláusula s2s del
  cobro `pending` sale de AC-TEN-28 y pasa a SPEC-06 como AC-CHG-18 (Q-244).
- **Spec 02 en 1.0.4** (OK del dueño del 2026-11-26): solo cambia AC-TEN-28 (Q-244). La 1.0.3 (PR #151) sumó a
  RNF-TEN-04 `organization.create_repeated` y `operator_command.rejected`, y a AC-TEN-17 lo de Q-243.
- **Seguimientos técnicos** de las revisiones (no bloqueantes, sin tarea): en la sección del mismo nombre de cada
  `tasks.md` de 01 y 02.
- **00-platform:** 43 tareas mergeadas (PR #4–#56 y #352); `verification.md` da **Con hallazgos**: 34 AC ✔, 1 ⚠
  (`AC-PLT-01`).
- **`main` protegida:** ruleset `26732747` activo; cambiar ruleset y ajustes es solo del dueño.
- **Requisito vigente para hosting (Q-065):** el puerto del backend no se expone a internet y el HTTPS queda a cargo
  del frente. **Webhooks:** ruta de entrada sin definir; abrir un `Q-xxx` al redactar ese módulo.
- **Q-063:** todo PR que agregue o cambie un archivo de `.github/workflows/` o de `.github/actions/` lo mergea el
  dueño (`.github/actions/` desde el 2026-12-26, spec 00 1.0.29).
- **03 y 04, serie del 2026-12-23:** spec 03 en 1.0.9 (#296: tope total por operación, ADR-0014, Q-334 30 s/15 s/45 s y
  Q-335 a)) y 1.0.10 (#301: versiones del esquema de campos y migración de datos guardados, ADR-0015, Q-453 a Q-456 a));
  spec 04 en 1.0.8 (#292, `design.md` al día con el código, H-5), 1.0.9 (#295, sin `account_unconfirmed`, H-15), 1.0.10
  (#301), 1.0.11 (#307: una configuración que no se puede migrar cuenta como cambio en el `PATCH`, recuperación de
  AC-INT-49) y 1.0.12 (#310, editorial). Spec 00 en 1.0.25 (#298, `timeout = 45` de gunicorn). Verificaciones: #300 (H-1
  resuelto, RNF-INT-08 ✔) y #310 (Q-452: H-11 resuelto; suite backend 6345 en verde sobre `f50064c`).
- **H-16 resuelto (2026-12-24, Q-457 a)):** las siete operaciones que arman el contexto del proveedor con datos guardados
  que no se pueden migrar responden `409 field_data_outdated` con un texto fijo (antes, `500`): #312 (diseño, spec 04
  1.0.13), #313 (`T-INT-62`, backend y contrato 0.37.0; suite backend 6366 en verde según el PR) y #314 (`T-INT-63`,
  pantallas; frontend 1224 en verde según el PR).
- **H-3 y H-4 resueltos (2026-12-27, Q-422 a) y H-4, decisiones del dueño del 2026-12-26):** las ocho operaciones que
  buscan el adaptador de una integración cuyo provider salió del registry responden `409 provider_not_registered` con un
  texto fijo (antes, `500`), y `credenciales inválidas` guarda siempre `auth_invalid`, lo detecte una prueba o una
  operación real: #342 (diseño, spec 04 1.0.15), #343 (`T-INT-64`, backend y contrato 0.38.0), #344 (`T-INT-65`) y #345
  (`T-INT-66`, pantallas). Suites completas en verde sobre el código de `45961c9`: backend 6416 y frontend 1272 tests.
- **04 (hasta 1.0.7):** las 1.0.3 a 1.0.7 aplican Q-437 a Q-449; la 1.0.7 es `Cache-Control: no-store`, T-INT-54.
  Las 55 tareas originales en `main` (#167 a #286), cada una con `reviewer` APROBADO sobre el head; contrato 0.36.0. Backend y
  pantallas de Configuración (integraciones, detalle, credenciales, webhooks, ciclo de vida, vínculos y Cajas por
  sucursal, estado en Inicio). Proveedor falso para desarrollo documentado en `infra/README.md` (#280).
  `verification.md` (#289): backend 6124 tests, cobertura de `apps/` 98,97 %/95,20 %, frontend 1211 tests; ninguna
  pantalla se vio todavía en un navegador real (H-13). Es el bloqueo de `06-charges`. **S-001 (Mercado Pago
  sandbox):** la primera mitad (sin pagos) se hizo en #334; la segunda (pagos, webhooks y devoluciones) sigue siendo el
  mayor riesgo abierto del roadmap.

## 2. Qué está terminado y NO se debe rehacer

- Tareas mergeadas: `T-PLT-01..43`, `T-IDA-00..32`, `T-TEN-01..41`, `T-INT-01..66`, `T-ENG-01..38` (detalle y
  evidencia en el `tasks.md` de cada módulo).
- No reabrir una tarea `✅` sin evidencia nueva (test que falla, bug reproducible o cambio de spec aprobado).
- No re-especificar 00 a 04: están `Approved`. Un cambio de comportamiento va por “Historial de cambios”.
- No reescribir los documentos de proceso que ya existen (`context/08`, `ADR-0009`, `ADR-0010`); se extienden.

## 3. Qué sigue, en orden

1. **Dueño, cerrar 03 y 04:** *Verified* de 03 (sabiendo O-30 y que RN-ENG-17 se verifica en SPEC-07); la validación
   manual de 04 (`specs/04-integration-management/verification.md §6`, 40 pasos, con el proveedor falso de
   `infra/README.md`), elegir qué hallazgos abiertos se corrigen antes (H-6 en su parte de frontend, H-7 a H-9, H-12,
   H-13, H-19, H-21 a H-23 y H-24 en parte; `verification.md §8`; H-3, H-4, H-10 y H-31 a H-33 ya se corrigieron) y
   *Verified* de 04. La pre-pasada de Claude en Edge sin interfaz (`verification.md §6.1`) dio 39 de 40 pasos como la
   tabla; el 36 pide un lector de pantalla. Las 66 filas pasan a 🧪 solo con ese OK.
2. **Dueño, cerrar 01 y 02:** la validación manual de la UI de 02 (`specs/02-tenancy-rbac/verification.md §5`, pasos 1 a
   3; la pre-pasada de Claude en Edge sin interfaz, §5.1, dio lo esperado en los tres y deja notas para armar los casos)
   y asignar Q-229 (no bloquea). Después, *Verified* de 01 y 02 juntos (Q-108). Google real queda para el hosting
   (Q-131). Sin bloquear: decidir el hallazgo 9 de `specs/02-tenancy-rbac/verification.md §7` (si
   `PATCH /api/organizations/current/` usa `invalid`, como las sucursales y 04, en vez de los códigos de DRF). El
   hallazgo 10 (un segundo link de invitación pegado en la misma pestaña) se corrigió el 2026-12-28 (#356).
3. **SPEC-05 (Mercado Pago), con el dueño.** El `/clarify` parte 1 (2026-12-29) dejó Q-501 a Q-510 en
   `specs/05-mercadopago-adapter/clarifications.md` (resumen en su §4). El dueño decidió las cinco que bloqueaban
   *Clarified* (Q-501 b), Q-502 a), Q-503 a), Q-504 a) y Q-509 a); spec 0.3.0); antes del diseño responde Q-505 a
   Q-508 y Q-510 (tope del vencimiento, `name` del POS, POS de un Store recién creado, `401` y `403`, y ubicación del
   Store). Lo que las decisiones cambian en SPEC-03 y SPEC-04 entra en el `/design` de 05, con ADR e historial
   (`clarifications.md §4.3`). Para Q-509 a) falta confirmar con una cuenta real que `GET /users/me` no trae el tag
   `test_user`. Después, la **segunda mitad de S-001** (Mercado Pago sandbox), antes de diseñar SPEC-05. Primero, el
   dueño crea un usuario de prueba comprador: el que `context/09 §1` da como comprador es la identidad vendedora del
   token de `.env` (`context/09 §7`). Después, el túnel y el webhook del tópico Order con su clave secreta, el pago con
   ese comprador y lo que falta de los pasos 4 a 11 y 13 de `specs/00-platform/spikes/S-001-mp-sandbox.md` (rechazo,
   pago al límite del vencimiento, devoluciones, firma, comisión y neto, generar y escanear el PNG), más lo que se
   puede medir sin pagos y lista §5 de ese `clarifications.md`. La primera mitad (#334) dejó la sucursal y la caja de
   prueba (`context/09 §9`). Los seguimientos de 03 para el adaptador quedaron como insumos para `/design` en §6 del
   mismo archivo; H-3/Q-422 quedó resuelto el 2026-12-27. La parte 2 del `/clarify` sigue a la segunda mitad.
4. **Dependabot (dueño):** #67 (Q-063, toca `.github/actions/`); #320 (Node 24.22.2 → 24.24.0: falla
   `test_AC_PLT_25_dockerfiles` y exige tocar `frontend/.nvmrc` y `.github/actions/setup/action.yml`, Q-063). Los
   del 2026-12-29, por decisión del dueño: #358 (`psycopg[binary]` 3.3.11), #360 (`@tanstack/react-query` 5.108.10 y
   `vite` 8.4.6) y #361 (`@vitejs/plugin-react` 6.4.0) se mergearon (`f5fc8d3`, `40c21ce` y `325bac7`), y #359
   (Python 3.12.16 → 3.15.3) se cerró como #318. Falta alinear con ellos la tabla de versiones de
   `specs/00-platform/design.md §8` (va en el PR siguiente, como #317). #318
   (Python 3.12 → 3.15) se cerró el 2026-12-26 por decisión del dueño (salto grande que va por su cuenta); #319 (uv
   0.13.6 → 0.14.0) lo cerró Dependabot el 2026-12-26: lo reemplazó #325 (`ac80fd9`), que sube uv en la imagen y en CI
   juntos. #265, #266, #267, #287 y #288 se mergearon el 2026-12-24 (versiones de los documentos alineadas en #317).
5. Incorporar el checklist de buenas prácticas de software escalable que el dueño va a pasar; mapearlo contra
   `context/12-solid-y-diseno.md` y los agentes existentes.

**Sigue pendiente de 00:** la corrida manual de AC-PLT-01 por el dueño (`specs/00-platform/verification.md §4`) y
repetir esa verificación.

## 4. Cómo retomar en 5 minutos

1. Leer `AGENTS.md`, `context/01-constitution.md` y `.agents/workflows/sdd-odd.md`.
2. Correr `python scripts/check_spec_state.py` (sin `--write`): si hay drift, correr `/reconcile 00-platform`.
3. Leer este archivo.
4. Tomar la primera acción de §3 que no esté completa.
5. Anunciar: “Retomo en: <acción>. No rehago: <tareas mergeadas>.”
6. Al terminar, correr `/handoff`.

## 5. Reglas de sesión

- No empezar de cero ni reimplementar lo mergeado.
- Un commit atómico por cambio, Conventional Commits.
- Actualizar `tasks.md` en el mismo PR que cambia el estado.
- Si falta una regla: `Q-xxx` y parar.
- No marcar `Verified` ni `Aprobada` sin OK del dueño.
- No tocar código de producción en una sesión de reconciliación.
- Actualizar este archivo antes de cerrar (`/handoff`).
- Drift transitorio tolerado (no es la norma): el PR de una tarea no puede citar su propio SHA de merge; su fila queda
  🟡 hasta el PR siguiente (tarea o handoff), que la pasa a ✅. Se corrige en el primer PR posterior.
- Seguimientos de dependencias (no bloquean `deps-audit`): quitar el override de `cross-spawn` cuando `eslint` traiga
  7.1.x por sí solo (ni la 9.39.5 ni la 10.17.0 lo hacen: piden `^7.0.6`); `eslint` 9.39.5, el que usa el frontend,
  quedó marcado `deprecated` (pide 10.x, un salto mayor que va en un cambio propio); ese salto hoy no se puede dar,
  porque las últimas versiones de `eslint-plugin-react`, `eslint-plugin-import` y `eslint-plugin-jsx-a11y` (7.37.5,
  2.32.0 y 6.10.2, las que trae `eslint-config-next` 16.5.3) aceptan `eslint` solo hasta la 9 (consultado en npm el
  2026-12-27); el instalador propio de `pnpm/action-setup` avisa `1 critical severity vulnerability` al arrancar, antes
  de instalar el pnpm de `packageManager` (cambiarlo toca `.github/actions/`: dueño, Q-063); el repo no fija una
  antigüedad mínima de publicación para las dependencias (como `minimumReleaseAge` de pnpm), y #336 trajo `minimatch`
  11.0.23 y `@isaacs/nonrecursive-glob-match` 1.1.13 a uno o dos días de publicados (decide el dueño si fijarla); ningún
  job de CI verifica que `backend/uv.lock` siga al día con `backend/pyproject.toml`, porque la imagen y el setup
  instalan con `uv sync --frozen` (un `uv lock --check` lo cubriría; si va en `ci.yml` o en `.github/actions/`, lo
  mergea el dueño, Q-063). Los advisories de `minimatch` y el `tldts-core` deprecado se cerraron en #336 (`6a5a65b`);
  los de `filelock` y `sqlparse` de `backend/uv.lock`, en #338 (`2f4d32b`), y el `filelock` de las herramientas de
  `deps-audit` (`scripts/audit_tool_requirements.txt`), en #340 (`9d7570e`).

## 6. Pie de la última sesión

- **Hecho (2026-12-26/27, H-3 y H-4 de 04, Carril S):** #342 (`e17755a`, diseño: Q-422 a) y H-4 en la spec y el design
  de 04 1.0.15, AC-INT-51, `T-INT-64..66`), #343 (`146818b`, `T-INT-64`: `selectors/catalog.py::registered_adapter`;
  `409 provider_not_registered` en las ocho operaciones que buscan el adaptador, con log `ERROR`; `API_VERSION` 0.38.0),
  #344 (`4ef39ab`, `T-INT-65`: `auth_failure` guarda y audita `auth_invalid`) y #345 (`45961c9`, `T-INT-66`: el texto en
  las pantallas). Cada PR con `reviewer` APROBADO sobre el head y pipeline en verde. Este cierre: `T-INT-66` a ✅,
  AC-INT-51 ✔ y H-3 y H-4 resueltos en `verification.md` de 04 (§1, §2.3, §3, §4, §7, §8, §9), con suites completas
  sobre el código de `45961c9` (backend 6416, frontend 1272) y H-33 nuevo (baja, tests: la nota no bloqueante del
  `reviewer` de #345); §5 suma por qué `eslint` 10 todavía no se puede subir.
- **Decisiones del dueño (2026-12-26):** Q-422 a) (la integración se sigue viendo y no admite cobros nuevos; sin el
  adaptador, `409` tipado y log de error); H-4: el motivo de `credenciales inválidas` es siempre `auth_invalid`; las dos
  se implementan antes de su validación manual de 04. Con el plan aprobó los textos: título "Proveedor no registrado",
  `detail` "El proveedor de esta integración ya no está disponible en el Hub: no se puede operar con ella." y, en las
  pantallas, la misma frase seguida de "No cambió nada.".
- **H-33 (2026-12-27, Carril O, worklog `2026-12-27-h33-refused-helper`):** a pedido del dueño, en un PR propio: en
  `CredentialsDialog.test.tsx`, la constante local `refused` de
  `test_RN_INT_22_a_refused_set_keeps_the_form_and_says_why` pasa a llamarse `refusedSet` y deja de ocultar al ayudante
  `refused` del archivo. Solo cambia ese test: los mismos 20 tests antes y después y la suite del frontend en verde
  (1272 tests). Con `reviewer` APROBADO sobre el head, sin hallazgos, y pipeline en verde. Mergeado en #347
  (`a7cd5a7`).
- **H-10 (2026-12-28, Carril O, worklog `2026-12-27-h10-branch-unstorable-text`):** a pedido del dueño, el único
  hallazgo abierto de severidad media de 04, que es de 02: `POST /api/branches/` y `PATCH /api/branches/{id}/` daban
  `500` con U+0000 o un sustituto suelto en `name`, `code` o `address`; ahora responden `400 validation_error` con
  `invalid` ("Tiene que ser un texto.") y no escriben nada (`services/branches.py`; 12 casos nuevos que fallaban
  antes; backend completo, 6428 tests en verde). La prueba descartable que lo midió encontró otro `500`, por otra
  causa: un `400` que repite un sustituto suelto no se puede escribir en UTF-8 (el nombre de un campo que no se
  acepta, en las 11 escrituras de 02 que leen el cuerpo, o un `role`). Queda como hallazgo 8 de
  `specs/02-tenancy-rbac/verification.md §7`, abierto y no bloqueante: decide el dueño dónde se corrige. `reviewer`
  APROBADO sobre `f0c7f65` con cinco notas no bloqueantes, aplicadas, y de nuevo sobre el head `78ad1f0`, sin
  hallazgos; pipeline en verde. Mergeado en #349 (`945c895`).
- **Hallazgo 8 de 02 (2026-12-28, Carril S en 00, Q-066):** el dueño eligió corregirlo en la plataforma, una vez, para
  todos los módulos (Q-066 a)). #351 (`be713b0`, spec 00 1.0.30: la regla en §11, AC-PLT-35, Q-066 y `T-PLT-43`) y #352
  (`83c05bc`, `T-PLT-43`): `build_problem` (`apps/common/api/problems.py`) pasa `detail` y cada valor de `errors[]` por
  `writable`, que escribe U+FFFD en lugar de cada sustituto suelto, y el error conserva su estado en vez de salir `500`.
  24 tests nuevos (`test_AC_PLT_35_*`: la vista de prueba, `build_problem`, `writable` con los extremos del rango y sus
  vecinos, las 11 escrituras de 02 y los 2 `role`), con la mutación medida; backend completo, 6452 tests en verde. Cada
  PR con `reviewer` APROBADO sobre el head y pipeline en verde; las notas no bloqueantes 1 a 3 de #351 se aplicaron en
  #352, y la 4 (el tablero), en este cierre. Este cierre: `T-PLT-43` a ✅; en `specs/02-tenancy-rbac/verification.md §7`,
  el hallazgo 8 resuelto y su parte "Además" separada como hallazgo 9 (los códigos de DRF de
  `PATCH /api/organizations/current/`; observación abierta, no bloquea); y la nota no bloqueante del `reviewer` de #352,
  en las notas de la ficha de `T-PLT-43`: AC-PLT-34 son 17 casos, no 15 (los 2 de `test_AC_PLT_34_problems_domain.py` no
  usan la vista de prueba), y el `405` y el `415` sí repiten texto del pedido en `detail` (el método y el
  `Content-Type`), que no puede traer un sustituto suelto. `reviewer` APROBADO sobre `7e29d62` con dos notas no
  bloqueantes sobre esas mismas notas de la ficha, aplicadas: 12 de los 15 casos de `test_AC_PLT_34_problem_json.py`
  pasan por la vista de prueba, y el `parse_error` de JSON da el motivo y la posición.
- **Pre-pasada de 02 en navegador (2026-12-28, Carril O, worklog `2026-12-28-prepass-02`):** Claude recorrió los pasos
  1 a 3 de `specs/02-tenancy-rbac/verification.md §5` en Edge sin interfaz (Playwright), sobre un stack descartable
  propio con las imágenes de `main` en `bc6ab20` (puertos 3100 y 8100; el stack de la pasada del dueño no se tocó): dos
  pestañas en dos empresas, los estados de "Aceptar invitación" y el aviso de empresa suspendida. Los tres dan lo
  esperado (`verification.md §5.1`, con notas para armar los casos de la pasada del dueño). Nuevo hallazgo 10 (§7;
  baja, UX): un segundo link pegado en la pestaña que ya muestra un resultado no se lee hasta recargar, y su token queda
  en la barra de direcciones. axe: solo la `list` de `NavMenu.tsx`, ya conocida. Con `reviewer` APROBADO sobre el head
  `a8022b1`, sin bloqueantes, y pipeline en verde. Mergeado en #354 (`8791061`). Este cierre aplica sus dos notas no
  bloqueantes en `verification.md` de 02: la fila del hallazgo 10 en la tabla de §8, y la nota del paso 1 de §5.1, que
  no distinguía la última empresa elegida de la primera por nombre (A era las dos). Se repitió sobre un stack nuevo
  eligiendo B al final: la pestaña nueva abre con la última elegida. `reviewer` APROBADO sobre `5f1d50a` con una nota
  no bloqueante, aplicada: el último commit y el último PR del encabezado del tablero (quedaban en `83c05bc` y #352).
- **Hallazgo 10 de 02 (2026-12-28, Carril O, worklog `2026-12-28-invitation-second-link`):** a pedido del dueño, que
  aceptó Carril O como para H-10. "Aceptar invitación" escucha `hashchange` y lee un link pegado en la misma pestaña
  como uno nuevo: saca el fragmento de la URL y muestra su estado, o "Invitación no encontrada" si no trae token; el
  código queda como ya decía la fila de `/invitacion` de `design.md §3.9`. Solo frontend (`AcceptInvitation.tsx` y
  `hasFragment` en `lib/invitation-token.ts`): 11 casos nuevos, 7 de pantalla en `AcceptInvitationPastedLink.test.tsx`
  (6 fallan con el código anterior) y 4 de `hasFragment`; frontend completo, 1283 tests en verde. La pre-pasada de 02,
  repetida en Edge sin interfaz con la imagen de la corrección, da el estado del link nuevo; un script aparte da un
  pedido de aceptación y el token fuera de la barra y del historial. `reviewer` APROBADO sobre `c4aab32` con tres notas
  no bloqueantes, aplicadas: un test no fijaba lo que decía, faltaba un caso de "Reintentar" después de un link pegado,
  y una frase de `verification.md` le daba a la pre-pasada lo que mostró el script. Con el caso nuevo,
  `AcceptInvitation.test.tsx` pasaba de 400 líneas y los casos del link pegado pasaron a un archivo propio: código y
  tests suman +252/−21 líneas, por encima del umbral de Carril O, y el dueño aceptó el tamaño. `reviewer` APROBADO de
  nuevo sobre el head `51f9ed0`, sin hallazgos, y pipeline en verde. Mergeado en #356 (`3265433`). Este cierre suma el
  PR y el SHA al hallazgo 10 de `verification.md` de 02 y, en el worklog, el merge y una frase más clara (nota opcional
  del `reviewer`). `reviewer` APROBADO sobre `db417bd` con una nota no bloqueante, aplicada (este resumen de sus notas
  sobre `c4aab32`), y una opcional, también aplicada (#356 en el párrafo de §8 de `verification.md`). `reviewer`
  APROBADO de nuevo sobre el head `e98cb91`, sin hallazgos, y pipeline en verde. Mergeado en #357 (`ac35450`).
- **SPEC-05, `/clarify` parte 1 (2026-12-29, Carril S, solo documentos):** a pedido del dueño, con lo que respondió
  la primera mitad de S-001 (#334). El `clarifier` armó `specs/05-mercadopago-adapter/clarifications.md` (Q-501 a
  Q-510, cada una con opciones, recomendación y evidencia: fixtures, `context/03 §9.1` y el spike) y la spec 05 pasó a
  0.2.2: §16 apunta a ese archivo y dice qué respondió la primera mitad de cada punto "a confirmar con S-001" y qué
  queda para la parte 2; sin cambios de reglas, sigue *Draft*. Bloquean *Clarified* Q-501 (monto mínimo de `15.00`,
  sin documentar), Q-502 (`expires_at`: la orden no trae fecha de vencimiento), Q-503 (quién aplica el vencimiento por
  defecto, `PT15M`), Q-504 (MP busca por `external_reference` solo con `begin_date` y `end_date`, y `find_charge` no
  recibe fecha) y Q-509 (país y ambiente de la cuenta en la prueba de conexión: con el token de un usuario de prueba,
  una integración de producción daría por pagados cobros sin dinero real). Q-505 a Q-508 y Q-510 bloquean
  *Designed*: tope del vencimiento, `name` del POS, POS de un Store recién creado, `401` y `403`, y ubicación del
  Store. Varias respuestas cambian el contrato de 03 (*Approved*: motivos nuevos de `ErrorReason`, la firma de
  `find_charge`) y van con ADR e historial cuando se decidan (`clarifications.md §4.3`). Los seguimientos de 03 para
  el adaptador quedan como insumos para `/design` (§6), y lo que conviene medir sin pagos en la segunda mitad, en §5.
  Claude revisó cada dato del borrador contra su fuente (las fixtures, `context/03` y las specs 03, 04 y 06): corrigió
  dos (la moneda de una cuenta de otro país la informa el motor y la detecta 06, RN-CHG-08; la opción b) de Q-504
  también cambia el contrato) y precisó tres (Q-508 b) es lo que ya hace `default_4xx_error`, la fila de `ensure_*`
  cita RN-ENG-06 y la del harness, los seguimientos abiertos de `T-ENG-27`). `reviewer` APROBADO sobre `ff5da81` con
  tres notas no bloqueantes y dos opcionales, aplicadas: con `from None` la excepción ajena sigue en `__context__`;
  faltaban seguimientos de 03 para SPEC-05 (se sumaron los de #210, #213, #218, #221, #224 y #225, O-15, O-26, O-32
  y O-33, AC-ENG-11 y AC-ENG-31 con el harness real y el plazo `operation`; el de #213 confirma con `order_cancel_200`
  que cancelar conserva el id de la orden, Q-330); Q-509 pasa a bloquear *Clarified*, como recomendó (el dueño puede
  decidir lo contrario); el código de error de una ruta inexistente tiene espacios y el motor lo descarta, y las
  claves `hub…` de 04 ya cumplen el formato del `external_id` del POS. `reviewer` APROBADO de nuevo sobre `aa0d2d3`
  con una nota no bloqueante (la fila de referencias exactas invertía su fuente: si MP cambia la forma de un id, lo
  normaliza el adaptador) y dos opcionales (las muestras del esquema de campos en el harness, AC-ENG-37, y que
  `operation` admite el máximo de 30 s), aplicadas. `reviewer` APROBADO de nuevo sobre el head `8c6b1e9`, sin
  hallazgos, y pipeline en verde. Mergeado en #362 (`9e97514`).
- **Decisiones del dueño (2026-12-29):** las cinco bloqueantes de la parte 1 de SPEC-05, cada una con la opción
  recomendada. Q-501 b): `min_charge_amount` declarado (`15.00`, observado en sandbox), que el motor comprueba sin red
  con el motivo nuevo `amount_below_minimum`. Q-502 a): `expires_at` = `created_date` + `expiration_time` de la
  respuesta de MP, en UTC. Q-503 a): la duración por defecto la aplica 06 con un solo valor del Hub (`PT15M`) al
  guardar el cobro en `creating`, sin valor por integración. Q-504 a): `find_charge` recibe `since`, el momento en que
  06 guardó el cobro en `creating`. Q-509 a): la prueba de conexión comprueba el país (`MLA`) y que el tipo de cuenta
  coincida con el ambiente, después de confirmar con una cuenta real que no trae `test_user`. Dependabot: mergear
  #358, #360 y #361, uno por vez, con veredicto del `reviewer` y pipeline completo en verde, y cerrar #359 como #318.
- **SPEC-05, decisiones de la parte 1 (2026-12-29, Carril S, solo documentos):** el `clarifier` las volcó en la spec
  05, que pasa a 0.3.0 y sigue *Draft*: RF-MP-01 (`min_charge_amount`), RN-MP-11 (`expires_at` calculado; la duración
  por defecto la aplica 06), RF-MP-03 (`find_charge(external_reference, since)`), RF-MP-05 (MP filtra los POS por
  Store), RF-MP-06 (`GET /users/me`, país y ambiente), §9 (`webhook_secret` en las credenciales, sin
  `expiration_time`), §11 (las rutas que usó S-001), §12, AC-MP-13 a AC-MP-16 y §16. `clarifications.md` marca las
  cinco como decididas, y su §4.3 dice que SPEC-03 y SPEC-04 se cambian en el `/design` de 05, con ADR e historial. La
  spec 06 pasa a 0.2.3: su §16 apunta a las decisiones como insumo de su `/clarify`, sin cambiar reglas. Claude revisó
  el borrador contra sus fuentes y corrigió cuatro cosas: el `environment` es un dato de la integración, no de su
  configuración (RN-INT-03 de 04); §11 ya no lista `PUT /pos`, porque el contrato no actualiza un POS (RN-ENG-12); el
  ejemplo de AC-MP-14 usa el formato de MP (UTC, con una fracción de segundo de largo variable); y §6 suma qué clase
  de error elige `/design` si el país o el ambiente no coinciden: con `ProviderAuthError`, 04 guarda `auth_invalid`
  (H-4) y el motivo propio no llega a la pantalla. `reviewer` APROBADO sobre `7393f2a` con dos notas no bloqueantes y
  dos opcionales, aplicadas: la lectura de RN-ENG-15 de 03 se revisa en el `/design` de 05 y se ajusta solo si hace
  falta (la respuesta del dueño cambia RN-MP-11, no RN-ENG-15); §9 ya no dice "inmutable", que sale de Q-414 a) de
  04, un supuesto abierto; el ⚠️ de §15 queda en la respuesta con pagos y devoluciones; y AC-MP-14 usa una fracción
  como las de MP (`.369Z`).
- **Dependabot (2026-12-29):** #359 cerrado con un comentario, como #318 (Python sigue en 3.12.16). #358
  (`psycopg[binary]` 3.3.11; `@dependabot rebase` no respondió dos veces y lo rehízo `@dependabot recreate`, como en
  #287), #360 (`@tanstack/react-query` 5.108.10 y `vite` 8.4.6, que arrastra `rolldown` 1.6.0: un salto menor dentro
  del grupo de parches, como en #288; su cambio incompatible es de la salida de bundles, que acá no se usa) y #361
  (`@vitejs/plugin-react` 6.4.0, que suma `@rolldown/pluginutils` 1.1.2 junto a la 1.1.1 de `rolldown`), uno por vez,
  cada uno rebasado sobre `main`, con `reviewer` APROBADO sobre el head (hashes contra PyPI y npm, sin advisories en
  OSV) y pipeline completo en verde: mergeados en #358 (`f5fc8d3`), #360 (`40c21ce`) y #361 (`325bac7`). Los tres
  dejaron la misma nota no bloqueante: la tabla de versiones de `specs/00-platform/design.md §8` queda con psycopg
  3.3.10, react-query 5.108.9, vite 8.4.5 y plugin-react 6.3.1, y se alinea en el PR siguiente, como en #317.
- **Pendiente / dudas:** validación manual de 04 (§6, 40 pasos, sobre `main` con este código) y *Verified* de 03 y 04;
  validación manual de 02 (con las notas de su §5.1) y *Verified* de 01 y 02 (Q-108); Q-229; el hallazgo 9 de 02
  (`verification.md §7`, no bloquea: si `PATCH /api/organizations/current/` usa `invalid` en vez de los códigos de DRF);
  AC-PLT-01; supuestos Q-413, Q-414, Q-416, Q-417, Q-419 y Q-420; Dependabot #67 y #320 (dueño); alinear la tabla
  de versiones de §8 de spec 00 con #358, #360 y #361 (PR siguiente, Claude); un usuario de prueba
  comprador (lo crea el dueño) y la segunda mitad de S-001 (pagos, webhooks, devoluciones, firma, comisión y neto; con
  el dueño); las respuestas a Q-505 a Q-508 y Q-510 de SPEC-05 (bloquean *Designed*) y, para Q-509 a), confirmar con
  una cuenta real que no trae el tag `test_user`; las observaciones de SPEC-00 de la pre-pasada de 04 (el `<ul>` de
  `NavMenu.tsx` con `<a>` directos y la falta de `favicon.ico`).
- **Siguiente rol sugerido:** el dueño (responder Q-505 a Q-508 y Q-510 de SPEC-05; validación manual de 04,
  *Verified* de 03 y 04, Dependabot #67 y #320, crear un usuario de prueba comprador y la segunda mitad de S-001 con
  Claude: el túnel, el webhook y los pagos); después, `clarifier` para la parte 2 del `/clarify` de 05 y, con la spec
  *Clarified*, `architect` para su `/design`.

- **Hecho (2026-12-24, Dependabot y refactors de 04):** Dependabot #288 (`e5284cc`), #267 (`4b9fad6`, `next` 16.5.3, trae el
  fix de GHSA-v3w4-h9c5-whmh del middleware), #287 (`40fa066`, psycopg 3.3.10, ruff 0.17.8, pyyaml 6.0.5), #265 (`3780983`)
  y #266 (`043b779`); cada uno rebasado sobre `main`, con `reviewer` APROBADO sobre el head final y pipeline en verde. Carril
  O: #317 (`ffd3773`, versiones fijadas de spec 00 §3.6/§8, hook de pre-commit en ruff 0.17.8, spec 00 1.0.26), #321
  (`b454958`, H-14: una sola `lookupErrorText`) y #322 (`e4855d8`, H-18: `--check` envuelve los errores del servicio; H-20:
  `positive_int` en `management/arguments.py`; H-25: la rama inalcanzable queda documentada como defensa). Este cierre
  corrige la evidencia de H-20 en `verification.md` de 04 (no bloqueante del `reviewer` de #322).
- **Decisiones del dueño (2026-12-24 a 2026-12-26):** antes de *Verified* de 04 se corrigen solo los refactors (H-14,
  H-18 a H-20, H-25; H-19 es informativo y queda abierto); H-7, H-8 y H-9 no se corrigen antes de *Verified*. Después de
  la pre-pasada: también H-31 y H-32, antes de su validación manual, en Carril O aunque el cambio pasa el umbral de
  `sdd-odd.md §4` y con el tamaño de ese PR aceptado (sobre todo tests). De las observaciones de SPEC-00, solo el color
  `warning` (PR propio); la lista de `NavMenu` y el `favicon` quedan como observaciones. El 2026-12-25: 4,5:1 vale
  también con el puntero encima (regla de `context/07 §1`), y Claude mergea #325 aunque toca `.github/actions/` (pedido
  explícito del dueño, excepción puntual solo para ese PR). El 2026-12-26: Q-063 vale también para `.github/actions/`
  (no bloqueante del `reviewer` de #331); cerrar #318; correr la primera mitad de S-001 con el token de prueba de
  `.env`; crear una sucursal y una caja en el usuario de prueba de `context/09 §7`, que no veía la caja de §3, y aceptar
  el tamaño de #334 en Carril O (casi todo fixtures), también con las 9 fixtures que se sumaron tras la revisión (48
  archivos). Ese mismo día, aceptar también el tamaño de #336 en Carril O, como excepción puntual (290 líneas, 238 del
  lockfile que genera pnpm). También, que Claude mergee la regeneración de `scripts/audit_tool_requirements.txt` (el
  `filelock` de las herramientas de `deps-audit`) con veredicto del `reviewer` y pipeline en verde: Q-063 no cubre
  `scripts/`.
- **Seguimientos nuevos (no bloqueantes):** la función compartida vive en `branch-link-errors.ts` (moverla si aparece una
  tercera búsqueda); `rolldown` subió de minor dentro del grupo de patches (#288); `@next/safe-image-optimization` 0.0.5 nuevo
  por `next` 16.5.3; `eslint-config-next` 16.5.3 limita `typescript` a `<6.1`. Cerrados por Carril O (worklog
  `2026-12-24-followups.md`, spec 00 1.0.27): la tabla de `lookupErrorText` compara con `toBe`, `positive_int` tiene test
  propio y spec 00 §8 lista `pyjwt[crypto]`, `cryptography` y `httpx`. Mergeado en #324 (`ae5f2d2`).
- **Pre-pasada de 04 en navegador (2026-12-24, Carril O, worklog `2026-12-24-prepass-04.md`):** Claude recorrió los 40 pasos
  de `verification.md §6` en Edge sin interfaz (Playwright) con empresas y tokens propios: 39 como dice la tabla; el 36 pide
  un lector de pantalla (aproximación en §6.1). Nuevo H-31 (baja, UX: el resultado viejo de "Probar conexión" sigue a la
  vista junto a uno nuevo que lo contradice). Para SPEC-00 (decide el dueño): el color `warning` de
  `lib/design-tokens.ts` no llega a 4,5:1 (4,24 y 3,92), la navegación de `NavMenu.tsx` es un `<ul>` con `<a>` directos
  y falta `favicon.ico` (404). Mergeado en #326 (`ed165c7`).
- **H-31 y H-32 (2026-12-25, Carril O, worklog `2026-12-24-h31-test-result.md`, spec 04 1.0.14, solo `design.md §3.9`):**
  el resultado de "Probar conexión" se quita cuando otra acción cambia la integración, pero no por la relectura con que
  termina la prueba (un `409` que avisa un cambio hecho mientras tanto sigue a la vista); el aviso del `429` se va al
  vencer la espera; el aviso del diálogo de credenciales se va cuando termina una prueba (H-32, encontrado al verificar
  H-31), y el foco de lo que se quita pasa al botón. Frontend 1257 tests en verde; pasos 15 y 20 repetidos en el
  navegador antes y después (el stack descartable de la pasada del dueño queda con este código). Mergeado en #327
  (`31959c1`).
- **Color `warning` (2026-12-25, Carril O, worklog `2026-12-25-warning-contrast.md`):** `warning.main` de
  `lib/design-tokens.ts` pasa de `#b26a00` a `#a26000` (mismo tono, 9 % más oscuro). Con texto blanco da 4,99:1 y como
  texto de un botón delineado sobre `#f5f6f7`, 4,61:1 (antes 4,24 y 3,92; WCAG AA pide 4,5:1). Lo cubre un test de
  contraste para todos los colores de estado (`lib/theme.test.ts`). En el navegador, axe-core no da violaciones de
  contraste en la lista y en dos detalles de integración (antes, 1, 3 y 4). Spec 00 no fija valores de la paleta y no
  cambia. Mergeado en #328 (`819b9f7`).
- **Contraste en hover (2026-12-25, Carril O, worklog `2026-12-25-hover-contrast.md`):** decisión del dueño sobre la
  nota no bloqueante del `reviewer` de #328: 4,5:1 vale también con el puntero encima y queda como regla en
  `context/07 §1`. `warning.main` pasa a `#9f5e00` y `success.main` a `#2e7c32` (mismo tono, apenas más oscuros):
  en hover, 4,53:1 y 4,56:1 (antes 4,39 y 4,4997). El test de contraste de `lib/theme.test.ts` también mide el fondo de
  hover. Mergeado en #330 (`50acc7c`).
- **uv 0.14.0 (2026-12-24 a 2026-12-26, Carril O, worklog `2026-12-24-uv-0-14.md`, spec 00 1.0.28):** `uv` pasa de
  0.13.6 a 0.14.0 en la imagen del backend (tag y digest de Dependabot #319) y en el setup de CI, juntos; Python sigue
  en 3.12.16. Rebasado sobre `50acc7c` (los tres commits sin cambios), con `reviewer` APROBADO sobre el head nuevo y
  pipeline en verde. Mergeado en #325 (`ac80fd9`) por Claude, a pedido del dueño.
- **Q-063 para `.github/actions/` (2026-12-26, Carril O, worklog `2026-12-26-q063-actions.md`, spec 00 1.0.29):**
  todo PR que agregue o cambie un archivo de `.github/actions/` lo mergea el dueño, como los de `.github/workflows/`:
  `ci.yml` usa `./.github/actions/setup` de la rama del PR en 9 jobs. Lo dicen Q-063 (`clarifications.md` de 00),
  `AGENTS.md` y `design.md §3.7.4` y §11.2 de 00. Sin código: `.github/zona-roja-paths.txt` ya marca `.github/**`.
  Mergeado en #332 (`58f6cea`).
- **S-001, primera mitad sin pagos (2026-12-26, Carril O O2, worklog `2026-12-26-s001-no-payment.md`):** el token de
  `.env` es de un usuario de prueba que no veía la caja de `context/09 §3`; con el OK del dueño se le crearon la
  sucursal `HUBS001` y la caja `HUBS001POS001` (`context/09 §9`). Siete órdenes de prueba, todas cerradas. Respondidas
  las preguntas 1 y 3 de `context/03 §9` y la 4 sin pago; tabla "documentado vs real" en §9.1; 43 fixtures saneadas en
  `backend/apps/integrations/providers/mercadopago/fixtures/`. Sorpresas para SPEC-05 (detalle e impacto en el spike):
  monto mínimo de `15.00` sin documentar, la orden no trae fecha de vencimiento, vencimiento de hasta 150 días,
  `external_reference` ni obligatorio ni único, búsqueda por `external_reference` solo con `begin_date` y `end_date`,
  cinco formatos de error y `403` sin token, cajas por `POST /v2/pos` con dos formas de respuesta y fechas con un offset
  `-04:00` falso. El `qr_data` de una orden no cambia. El comprador de prueba de `context/09 §1` es la identidad
  vendedora: falta otro. `reviewer` RECHAZADO sobre `1cda20c` (el saneado le daba un UUID falso distinto a cada copia
  del QR de una orden), corregido y APROBADO sobre `558016b`, con pipeline en verde. Mergeado en #334 (`306e55f`). Este
  cierre aplica los tres no bloqueantes de esa aprobación: la fila "Listar cajas" de `context/03` (§5 y §9.1: solo
  `store_id` mostró que descarta cajas; `qr_code` va al lado de `qr`), el aviso de `context/09 §1` sobre su comprador y
  la sorpresa 12 del spike (`list_pos` lee una forma; `ensure_pos`, las dos).
- **#318 cerrado (2026-12-26):** Claude cerró con un comentario el Dependabot de Python 3.12 → 3.15, por decisión del
  dueño: Python sigue en 3.12.16, la versión que fija la spec 00, y el salto va en un cambio propio.
- **Advisories del frontend (2026-12-26, Carril O O0, worklog `2026-12-26-deps-minimatch-tldts.md`):** solo
  `frontend/pnpm-lock.yaml`, dentro de los rangos que ya declaraban los paquetes padre: `typescript-eslint` 8.72.1 →
  8.77.0, que trae `minimatch` 11.0.23 (GHSA-g3hv-75wg-m249 y GHSA-c859-jr93-m5j4); `semver` 6.3.1 → 6.3.2;
  `postcss-selector-parser` 6.1.5 → 6.1.6; `tldts` 7.4.19 → 7.6.10, sin el `tldts-core` deprecado. `pnpm audit` sin
  hallazgos (antes, 4 moderados). Con `reviewer` APROBADO sobre `ed9aadf` y pipeline en verde. Mergeado en #336
  (`6a5a65b`). Este cierre aplica la nota no bloqueante del `reviewer` de #335 ("generar y escanear el PNG" en §3) y la
  de #336 (las rutas de `semver` 6 y `postcss-selector-parser` del worklog, corregidas en su resultado), y aclara la
  nota de §1 de `context/09`, que apunta a la actualización de §7 que corrige §1.
- **Advisories de Python (2026-12-26, Carril O O0, worklog `2026-12-26-deps-python-advisories.md`):** solo
  `backend/uv.lock`, dentro de los rangos que ya declaraban los paquetes padre y con el `uv` 0.14.0 de
  `backend/Dockerfile`: `sqlparse` 0.6.0 → 0.6.1 (CVE-2026-112307; de ejecución, la trae `django` 5.2.20) y `filelock`
  4.2.6 → 4.7.0 (30 CVE; solo del grupo `dev`, por `pip-audit` → `cachecontrol[filecache]`). `pip-audit` sobre el lock
  pasa de 31 hallazgos a ninguno. Con `reviewer` APROBADO sobre `01fca15` y pipeline en verde. Mergeado en #338
  (`2f4d32b`). Este cierre aplica las dos notas no bloqueantes del `reviewer` de #337 ("peer opcional" en la corrección
  del worklog de #336 y la antigüedad mínima de publicación en §5) y suma a §5 la observación del de #338: ningún job de
  CI corre `uv lock --check`.
- **Herramientas de `deps-audit` (2026-12-26, Carril O O0, worklog `2026-12-26-audit-tools-filelock.md`):**
  `scripts/audit_tool_requirements.txt` regenerado con el procedimiento de su encabezado (el `uv` 0.14.0 de
  `backend/Dockerfile`, con el grupo `dev` de `backend/uv.lock` como restricciones). Solo cambia `filelock`, 4.2.6 →
  4.7.0, el mismo de `backend/uv.lock` desde #338; `pip-audit` sigue en 2.10.1. Con `reviewer` APROBADO sobre `12c7754`
  y pipeline en verde. Mergeado en #340 (`9d7570e`) por Claude, con el OK del dueño. Este cierre une el código partido
  del worklog de #338 (nota no bloqueante del `reviewer` de #339); el comando de `corepack` del worklog de #336 no entra
  en 120 columnas y queda partido. También aplica la nota no bloqueante del `reviewer` de #340: §5 ya no da ese
  `filelock` como pendiente.
- **Pendiente / dudas:** validación manual de 04 (§6, 40 pasos) y *Verified* de 03 y 04; validación manual de 02 y
  *Verified* de 01 y 02 (Q-108); Q-229; AC-PLT-01; supuestos Q-413, Q-414, Q-416, Q-417, Q-419, Q-422 (H-3) y Q-420;
  Dependabot #67 y #320 (dueño; #318 se cerró por decisión del dueño y #319 lo cerró Dependabot cuando entró #325); un
  usuario de prueba comprador (lo crea el dueño) y la segunda mitad de S-001 (pagos, webhooks, devoluciones, firma,
  comisión y neto; con el dueño); los insumos de la primera para el `/clarify` de SPEC-05 (entre ellos, el `name` de la
  caja: opcional en MP, obligatorio en RN-MP-12); observaciones de SPEC-00 de la pre-pasada de 04 (color `warning`
  corregido el 2026-12-25; el `<ul>` de `NavMenu.tsx` con `<a>` directos y la falta de `favicon.ico` quedan como
  observaciones, por decisión del dueño; el contraste en hover se corrigió el 2026-12-25).
- **Siguiente rol sugerido:** el dueño (validación manual de 04, *Verified* de 03 y 04, Dependabot #67 y #320, crear un
  usuario de prueba comprador y la segunda mitad de S-001 con Claude: el túnel, el webhook y los pagos); después, el
  `/clarify` de SPEC-05 con los insumos del spike.

- **Hecho (2026-12-24, H-16 / Q-457):** #312 (`ff48fba`, diseño: Q-457, spec y design de 04 1.0.13, `T-INT-62` y `T-INT-63`),
  #313 (`e264d59`, `T-INT-62`: `409 field_data_outdated` en las siete operaciones, `API_VERSION` 0.37.0, editoriales de la
  revisión de #312) y #314 (`e138021`, `T-INT-63`: el texto en las pantallas). Cada PR con `reviewer` APROBADO sobre el
  head y pipeline en verde. Este cierre: T-INT-63 a ✅, H-16 resuelto en `verification.md` de 04 (§1, §2.2, §8), H-26 a
  H-30 (de las revisiones de #313 y #314; H-30 resuelto acá), §12.9 y §12.7 del design al día (editorial, sin versión).
- **Decisiones del dueño (2026-12-24):** Q-457 a) (`409` tipado, sin `reason`); texto fijo de la API en dos frases
  ("…Editá la configuración de la integración y guardala; si el aviso sigue, reemplazá sus credenciales."); en las
  pantallas, la variante con «Editar» ("Desde el detalle de la integración, usá «Editar» y guardá su configuración; si el
  aviso sigue, reemplazá sus credenciales.").
- **Pendiente / dudas:** validación manual de 04 (§6, 40 pasos) y *Verified* de 03 y 04; validación manual de 02 y
  *Verified* de 01 y 02 (Q-108); Q-229; AC-PLT-01; supuestos Q-413, Q-414, Q-416, Q-417, Q-419, Q-422 (H-3) y Q-420;
  Dependabot #67 (dueño) y #265–#267, #287, #288; S-001 sin ejecutar.
- **Siguiente rol sugerido:** el dueño (*Verified* de 03 y 04, validaciones manuales); después, S-001 para abrir SPEC-05.

- **Hecho (2026-12-22/23, H-1 y Q-452):** Carril O y documentos: #292 (`a888138`, `design.md` de 04 al día, H-5), #293
  (`af18aa0`, reglas de resultado incierto de tres diálogos), #294 (`57fae29`, proveedor que cuelga de verdad y casos de
  backend faltantes), #295 (`39511ef`, sin `account_unconfirmed`, H-15; registra Q-452). H-1: #296 (`4bc82ad`, diseño,
  spec 03 1.0.9, ADR-0014), `T-ENG-34` #297 (`6012ad6`), `T-ENG-36` #298 (`d08e68d`, gunicorn `timeout = 45`), `T-ENG-35`
  #299 (`ce2cf1f`, plazo total del cliente HTTP), verificación #300 (`0c21f85`, H-1 resuelto, RNF-INT-08 ✔). Q-452: #301
  (`1d83eca`, diseño, specs 03 y 04 1.0.10, ADR-0015), `T-ENG-37` #302 (`6c182f5`), `T-INT-57` #303 (`8452670`),
  `T-ENG-38` #304 (`c70dd9f`), `T-INT-56` #305 (`644dd73`, migración 0005), `T-INT-59` #306 (`120b460`), `T-INT-58` #307
  (`25c9a72`, con spec y design de 04 1.0.11), `T-INT-60` #308 (`aa9d23d`), `T-INT-61` #309 (`f50064c`, migración 0006),
  verificación #310 (`025d13c`: 03 con 37 AC ✔ y 38 tareas; 04 con 50 AC ✔ y 61 tareas, spec 1.0.12; H-11 resuelto). Este
  handoff aplica los tres no bloqueantes del `reviewer` sobre #310 en `specs/04-integration-management/verification.md`
  (RN-INT-28 son 7 funciones `test_RN_INT_28_*`; AC-INT-48 cita los tests del vínculo por su nombre; H-16 reescrito).
- **Decisiones del dueño (2026-12-22/23):** spec 03 1.0.9, ADR-0014 y Q-335 a); Q-334 a) 30 s / 15 s / 45 s; Q-453 a Q-456
  a) y ADR-0015; tamaño aceptado de los PR de la serie Q-452 (`T-ENG-38`, `T-INT-56..61`); una configuración que no se
  puede migrar cuenta como cambio en el `PATCH` (recuperación de AC-INT-49, spec 04 1.0.11).
- **Seguimientos nuevos (no bloqueantes, sin tarea):** en 04, H-17 a H-25 de `verification.md §8` (test por HTTP del
  detalle con un campo que pasa a secreto, `--check` sin envolver excepciones, primer `.iterator()` frente a un pooler,
  `positive_int` importado de otro comando, `test_migrate_field_data.py` en 399 líneas, un lock vencido corta la corrida,
  `rows` cuenta secciones, huecos de tests de `T-INT-61`, rama inalcanzable en `domain/field_data.py`); en 03, O-39 a O-42
  (`_valid_name` privado importado, la suite no ve un paso que loguea con `print` o `propagate=False`, `except` sin cubrir,
  `CONFIGURATION_V2` fuera de `tests/fakes/`). Para SPEC-05: sumar al checklist del PR del adaptador los pasos de
  migración que loguean por fuera de `logging`/`structlog` (O-40).
- **Pendiente / dudas:** H-16 (decisión del dueño, antes de SPEC-05); validación manual de 04 (§6, 40 pasos) y *Verified*
  de 04; *Verified* de 03; validación manual de 02 y *Verified* de 01 y 02 (Q-108); Q-229; AC-PLT-01; supuestos Q-413,
  Q-414, Q-416, Q-417, Q-419, Q-422 (H-3) y Q-420 (SPEC-11); Dependabot #67 (dueño) y #265–#267, #287, #288; `context/07`
  todavía asigna "Sucursales y cajas" a 02 (Q-220 dice que la Caja es de 04); S-001 sin ejecutar. Sin commitear en el
  árbol local (no son de este PR): `frontend/next-env.d.ts` y `.vscode/`.
- **Siguiente rol sugerido:** el dueño (H-16, *Verified* de 03 y 04, validaciones manuales); después, S-001 para abrir
  SPEC-05, o `architect` si H-16 se decide como `Q-xxx` con cambio de contrato.

- **Hecho (2026-12-12 a 2026-12-22, SPEC-04 completo):** `T-INT-20..55` mergeadas (#241 a #286), cada una con `reviewer`
  APROBADO sobre el head, `zona-roja` re-ejecutado y pipeline completo en verde; `T-TEN-41` en 02 (#273, Q-434 a)).
  Decisiones del dueño Q-437 a Q-451: #259 y #268 llevaron la spec 04 a 1.0.3 y 1.0.4; la 1.0.5 entró con #272, la
  1.0.6 con #274 y la 1.0.7 con #279; la spec 02 pasó a 1.0.5 con #273 y a 1.0.6 con #284. Carril O:
  #280 (`1270974`, proveedor falso para desarrollo y prueba HTTP de punta a punta), #290 (`e9809c3`, `parse5` 8.1.1 por
  GHSA-wp8c-jm64-5g84, que hacía fallar `deps-audit`). Verificación de 04: #289 (`34bad94`), **Con hallazgos, sin
  bloqueantes**.
- **Decisiones del dueño (2026-12-21):** mergear T-INT-55 con Q-452 abierta (no bloquea 04, se decide antes de SPEC-05);
  aceptar el tamaño y la excepción de zona roja de #280 (Carril O).
- **Pendiente / dudas:** validación manual de 04 (§6) y qué hallazgos se corrigen antes de *Verified* (H-1 a H-14 en
  `verification.md §8`); Q-452; supuestos Q-413, Q-414, Q-416, Q-417, Q-419, Q-422 (H-3) y Q-420 (SPEC-11); *Verified* de
  03; validación manual de 02 y *Verified* de 01 y 02 (Q-108); Q-229; AC-PLT-01; Dependabot #67 (dueño) y #265–#267,
  #287, #288; `context/07` todavía asigna "Sucursales y cajas" a 02 (Q-220 dice que la Caja es de 04); S-001 sin
  ejecutar. Sin commitear en el árbol local (no son de este PR): `frontend/next-env.d.ts` y `.vscode/`.
- **Siguiente rol sugerido:** el dueño, validación manual de 04 y elección de hallazgos; después, el que corresponda a
  los hallazgos elegidos (`frontend-dev`/`backend-dev`, o `architect` para H-5), o S-001 para abrir SPEC-05.

- **Hecho (2026-12-10/11, SPEC-03 cerrado en código):** #236 (`3199f47`, `T-ENG-30`, gate de cobertura `integrations-engine`
  90/90), #237 (`790439f`, `T-ENG-28`, frontera del motor; incluye la regla de `replace_transport` del seguimiento de #231),
  #238 (`2664944`, `T-ENG-29`, red solo por el cliente del motor; RECHAZADO sobre `13dbd16` por módulos de red privados de la
  stdlib y `logging.handlers`, corregido y APROBADO sobre `082f0d3`), #239 (`5ea7036`, verificación completa de 03 con la
  revisión transversal del módulo). Cada PR con `reviewer` APROBADO sobre el head, `zona-roja` re-ejecutado y pipeline
  completo en verde.
- **Hallazgos nuevos de 03 (no bloqueantes):** O-28 a O-36 en `verification.md §8`; el principal, O-30 (media).
- **Pendiente / dudas:** OK del dueño para *Verified* de 03; `Cache-Control` (antes de T-INT-22); validación manual de 02 y
  *Verified* de 01 y 02 (Q-108); Q-229; #67 y #68 (los mergea el dueño); S-001 sin ejecutar.
- **Siguiente rol sugerido:** backend-dev con `/implement T-INT-20`; el dueño, *Verified* de 03, `Cache-Control`,
  validación manual de 02 y merge de #67 y #68.

- **Hecho (2026-12-04 a 2026-12-09, SPEC-03, motor de integraciones):** `T-ENG-01..27` y `T-ENG-31..33` mergeadas (#201 a
  #234), cada una con `reviewer` APROBADO sobre el head, `zona-roja` re-ejecutado y pipeline completo en verde. Últimas de
  esta sesión: #230 (`7b246d3`, clasificación HTTP), #231 (`bd2c833`, cliente HTTP del motor), #232 (`b50c6dd`, log
  `provider_request`), #234 (`af4caf5`, suite de contrato). Carril O: #233 (`f5d7d40`, silencia `httpx`/`httpcore`).
  Dependabot: #179, #181, #182, #215, #216.
- **Decisiones del dueño (2026-12-09):** desvíos de tamaño aceptados en `T-ENG-25`, `T-ENG-26` y `T-ENG-27`; silenciar
  los loggers de `httpx` por Carril O (O-20, hecho en #233).
- **Pendientes de 03 para SPEC-05 (sin tarea en 03):** seguimientos "De #231", "De #232" y "De #234" en `tasks.md` y
  O-1, O-3, O-5, O-13, O-14, O-16, O-18, O-19, O-21, O-23..O-25 y O-27 en `verification.md §8` (cómo escribe un monto en
  `json=`, `Retry-After` sin tope, 409, rutas con marcadores, `integration_id`, harness real).
- **Siguiente rol sugerido:** backend-dev con `/implement T-ENG-28`; el dueño, `Cache-Control`, validación manual de 02 y
  merge de #67 y #68.
