---
actualizado: 2026-12-11
ultimo_commit: 5ea7036
ultimo_pr: "#239"
modulo_activo: 04-integration-management (T-INT-20 en adelante; 03 completo y verificado, espera Verified del dueño)
fase: 03 verificado Con hallazgos (sin bloqueantes); 00, 01 y 02 con verificación Con hallazgos
---

# Estado actual del proyecto
> Tablero vivo. **No duplica reglas de negocio**: dice dónde estamos y qué sigue. La fuente de verdad del detalle
> es `specs/NN-modulo/tasks.md` + `verification.md` + `git log`; si este archivo y git no coinciden, manda git y
> hay que correr `/reconcile`. **`README.md` y `specs/README.md` pueden estar desactualizados** (tienen tablas de
> estado viejas): si contradicen a este archivo, gana este.


## 1. Dónde estamos (2026-12-11)

| Módulo | Spec | Tareas | Código | Nota |
|---|---|---|---|---|
| 00-platform | Approved 1.0.23 | 42 ✅ (42) | 42 de 42 tareas | Verificación **Con hallazgos** (falta AC-PLT-01); ruleset activo |
| 01-identity-access | Approved 1.0.2 | 33 ✅ (33) | 33 de 33 tareas | Verificación conjunta **Con hallazgos** (#153): 38 ✔; Q-130 y Q-131 decididas; se cierra con 02 (Q-108) |
| 02-tenancy-rbac | Approved 1.0.4 | 40 ✅ (40) | 40 de 40 tareas | Verificación conjunta **Con hallazgos** (#153): 40 ✔ (AC-TEN-17 cerrado por T-TEN-40, #155); falta la validación manual de la UI; Q-229 abierta, no bloquea |
| 03-integrations-engine | Approved 1.0.8 | 33 ✅ (33) | 33 de 33 tareas | Todas mergeadas (#201 a #238). Verificación completa (#239, sobre `2664944`): **Con hallazgos, sin bloqueantes** (34 ✔, gate de cobertura 98,57 %/97,61 %); revisión transversal del `reviewer` hecha. Falta el OK del dueño para *Verified* (O-30) |
| 04-integration-management | Approved 1.0.2 | 52 (19 ✅ · 32 ☐ · 1 ⛔ Q-434) | 19 de 52 tareas | `T-INT-01..19` mergeadas (#167 a #195); `T-INT-20..42` y `44..52` destrabadas (el motor está completo); `T-INT-43` espera el cambio de 02 (Q-434); bloquea a 06 |
| 05-mercadopago-adapter | Draft | — | 0 % | Depende del spike S-001 |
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
- **00-platform:** 42 tareas mergeadas (PR #4–#56); `verification.md` da **Con hallazgos**: 33 AC ✔, 1 ⚠ (`AC-PLT-01`).
- **`main` protegida:** ruleset `26732747` activo; cambiar ruleset y ajustes es solo del dueño.
- **Requisito vigente para hosting (Q-065):** el puerto del backend no se expone a internet y el HTTPS queda a cargo
  del frente. **Webhooks:** ruta de entrada sin definir; abrir un `Q-xxx` al redactar ese módulo.
- **Q-063:** todo PR que agregue o cambie un archivo de `.github/workflows/` lo mergea el dueño.
- **04:** *Approved* 1.0.2 (1.0.0 en #165, con ADR-0003 aceptado; 1.0.1 solo corrige `design.md §10`) y `tasks.md` (#166).
  Implementación: `T-INT-01..19` en `main` (#167–#195; #174 es un fix de T-INT-06), todas con `reviewer` APROBADO sobre el head; no queda ninguna ☐ sin el motor. Rutas en `main`: regenerar el identificador de webhooks, vínculos (leer, desactivar, reactivar) y Cajas (leer, editar, desactivar, reactivar; selector "Caja utilizable"); contrato 0.24.0. Sin `verification.md` todavía. Q-220 decidida: la Caja es de 04. Es el bloqueo de `06-charges`. **S-001 (Mercado Pago sandbox):** sin ejecutar; es el mayor
  riesgo abierto del roadmap.

## 2. Qué está terminado y NO se debe rehacer

- Tareas mergeadas: `T-PLT-01..42`, `T-IDA-00..32`, `T-TEN-01..40`, `T-INT-01..19`, `T-ENG-01..33` (detalle y
  evidencia en el `tasks.md` de cada módulo).
- No reabrir una tarea `✅` sin evidencia nueva (test que falla, bug reproducible o cambio de spec aprobado).
- No re-especificar 00, 01 ni 02: están `Approved`. Un cambio de comportamiento va por “Historial de cambios”.
- No reescribir los documentos de proceso que ya existen (`context/08`, `ADR-0009`, `ADR-0010`); se extienden.

## 3. Qué sigue, en orden

1. **Acciones del dueño para cerrar 01 y 02:** la validación manual de la UI de 02 (`specs/02-tenancy-rbac/verification.md
   §5`, pasos 1 a 3) y asignar Q-229 (no bloquea 02). Después, **el dueño decide `Verified` de 01 y 02 juntos**
   (Q-108). Ningún agente lo marca. Google real queda para cuando haya hosting (Q-131).
2. **Dependabot:** #179, #181, #182, #215 y #216 mergeados. Quedan dos que mergea el dueño (Q-063, tocan `.github/actions/`): #67 (`pnpm/action-setup` 6.1.1) y #68 (uv 0.13.10
   en Dockerfile, test de AC-PLT-25, `design.md` de 00 y `.github/actions/setup/`; opción A del dueño).
3. **SPEC-03:** las 33 tareas mergeadas y verificadas (#239: 34 ✔, sin bloqueantes). **Decisión del dueño:** *Verified*
   de 03, sabiendo O-30 (la regla de frontera del motor no prohíbe importar otras apps; hoy no se viola) y que RN-ENG-17 se
   verifica en SPEC-07 (H-11); o pedir antes una tarea que endurezca la regla (con edición de design §3.10). **Próxima
   acción de código: `T-INT-20`** (04, validación contra el esquema del adaptador), ya destrabada con el resto de `T-INT-20..42` y `44..52`.
   **Antes de T-INT-22:** decisión del dueño sobre `Cache-Control: no-store` en la respuesta `200 {webhook_route_key}`
   (seguimiento de #189 en `tasks.md` de 04).
4. **Pendientes de 04 fuera de su lista:** una tarea de SPEC-02 que sume `integration_provider.list` a `allowed_actions`
   del detalle de la organización (Q-434 a), con entrada en el Historial de 02; la necesita `T-INT-43`), y alinear
   Q-220 en los textos de 02 y `context/07` antes de `T-INT-49`/`T-INT-50` (`design.md §11.3`).
5. **Ejecutar S-001** antes de diseñar el adaptador de Mercado Pago.
6. Incorporar el checklist de buenas prácticas de software escalable que el dueño va a pasar; mapearlo contra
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

## 6. Pie de la última sesión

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

- **Hecho (2026-12-04, SPEC-03):** `/clarify` (#197, `ebc9a5e`), `/design` con ADR-0012/0013 y alineación de 04 1.0.2,
  05 0.2.0, 06 0.2.0 y glosario (#198, `1fd77d9`), *Approved* + `tasks.md` (`T-ENG-01..30`) y desbloqueo de
  `T-INT-20..42`/`44..52` (#199, `aff9a79`); correcciones editoriales posteriores (spec 03 1.0.1). Decisiones del dueño:
  recomendación en Q-301..Q-322, Q-323 b), Q-324 a), Q-325..Q-327 a), ADR-0012/0013 aceptados, *Approved* de 03.
  Pendientes nuevos: preguntas de `/clarify` de 05 y 06 sin número (listadas en su §16); SPEC-07/08/12 sin redactar.
- **Hecho (2026-12-03/04):** `T-INT-12..19` mergeadas, cada una con `reviewer` APROBADO sobre el head, `zona-roja`
  re-ejecutado y pipeline completo en verde: #188 (`6dd9f75`), #189 (`0cf92aa`), #190 (`4067cad`), #191 (`a28c3c1`),
  #192 (`6e10a08`), #193 (`5f195e1`), #194 (`b949442`), #195 (`6503abc`). Antes: #187 (`11bd6ef`, Carril O):
  `check_spec_state.py` toma el merge más viejo que nombra una tarea.
- **Decisiones del dueño (2026-12-03/04):** `--check` de `integrations_reencrypt_credentials` corre sin `--operator`
  (ADR-0003 §5.4); desvíos aceptados en T-INT-12 (`test_restricted_scopes.py`), T-INT-13 (tests de versión con
  `API_VERSION`), T-INT-16 (helpers de `cases/` eligen por nombre de seed), T-INT-17 (el test de AC-IDA-32 admite
  `deactivate`/`reactivate` bajo `branches`, `branch-links`, `cash-registers` e `integrations`; AC-IDA-32 no cambia)
  y T-INT-19 (`test_cash_registers_read.py`). Cada tarea con rutas nuevas sube `API_VERSION` (`schema.py`).
- **Seguimientos de 04 sin tarea:** en "Seguimientos técnicos" de su `tasks.md`; para la próxima edición de
  `design.md` (con Historial): `os_user` en `integration.credentials_reencrypted` (§6.4), logs
  `integrations.reencrypt_audit_failed` e `integrations.platform_operator_refused` (§3.10), `changed_fields` de
  `cash_register.updated` (§6.4) y las razones de `CashRegisterNotUsable` (§3.7). SPEC-06 debe volver a chequear la
  Caja dentro de su transacción (el selector lee sin lock).
- **Drift transitorio tolerado (no es la norma):** el PR de una tarea no puede citar su propio SHA de merge, así que
  su fila queda 🟡 hasta que el PR siguiente (tarea o handoff) la pasa a ✅. Se corrige en el primer PR posterior.
- **Seguimientos de dependencias (no bloquean `deps-audit`):** `minimatch` 10.2.6 con dos advisories moderados
  (GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4; el fix exige `minimatch` 11); `tldts-core` 7.4.20 marcado `deprecated`
  (pide >=7.4.22); quitar el override de `cross-spawn` cuando `eslint` traiga 7.1.x por sí solo.
- **Pendiente / dudas:** `Cache-Control: no-store` (antes de T-INT-22); validación manual de la UI de 02 y `Verified`
  de 01 y 02 (Q-108); Q-229; #67 y #68 (los mergea el dueño); Dependabot #179–#182 sin revisar; Q-220 en los textos de
  02 y `context/07`; supuestos abiertos de 04 (Q-413, Q-414, Q-416, Q-417, Q-419, Q-422) y Q-420 (SPEC-11); Q-028
  (SPEC-12); AC-PLT-01; S-001 sin ejecutar. Sin commitear en el árbol local (no son de este PR):
  `frontend/next-env.d.ts` (modificado por Next) y `.vscode/`.
- **Siguiente rol sugerido:** backend-dev con `/implement T-ENG-01` (motor de SPEC-03); el dueño,
  `Cache-Control`, validación manual de 02 y merge de #67 y #68.
