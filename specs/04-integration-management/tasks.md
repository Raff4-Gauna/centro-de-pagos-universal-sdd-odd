---
spec: SPEC-04
actualizado: 2026-12-26
---
# Tareas — Módulo de Gestión de Integraciones (integraciones, credenciales, vínculos y Cajas)

Reglas: rebanada vertical · ≤ ~300 líneas de diff · mergeable sola · cita AC · lista archivos esperados · incluye su plan de pruebas.

> Entradas: `spec.sdd.md` **Approved 1.0.0**, `design.md` **Aprobado** (2026-11-27), datos con los que se planificó;
> alineada después a la spec **1.0.2** (`design.md §3.6` ajustado al diseño de SPEC-03, 2026-12-04) y a la **1.0.3** (Q-437 a Q-440, 2026-12-13: `T-INT-37`, `T-INT-39` y
> `T-INT-53`) y la **1.0.4** (Q-441 a Q-445, 2026-12-15: `T-INT-38`, `T-INT-39`, `T-INT-40`, `T-INT-41` y `T-INT-51`) y la **1.0.5** (Q-446, 2026-12-16: `T-INT-40`) y la **1.0.7** (Q-449, 2026-12-18: `T-INT-54`). `clarifications.md` (Q-401…Q-451),
> ADR-0003 **Aceptado**, ADR-0001/ADR-0002 (base de SPEC-02), `context/08-control-de-versiones-ci-cd.md`.
> **Dependencia con SPEC-03 (Q-433 a), resuelta 2026-12-04):** SPEC-03 está *Approved* 1.0.0 con su `tasks.md`
> (`T-ENG-01..33`). Las tareas que consumen el motor (`apps/integrations/engine/`) dependen ahora de los `T-ENG-NN`
> reales (mapeo en `specs/03-integrations-engine/tasks.md` "Qué desbloquea en 04") y pasaron de ⛔ a ☐; el contrato
> que consumen es el de `design.md §3.6` (1.0.2), confirmado por 03 `design.md §3.12`.
> **Q-434 decidida (2026-11-27), opción a):** `T-INT-43` depende además de `T-TEN-41` (SPEC-02) y se mergea después de
> ella.
> **Migraciones en serie:** `T-INT-01 → T-INT-02 → T-INT-03 → T-INT-04` (0001 → 0002 → 0003 → 0004). Ninguna otra
> tarea crea migraciones; si alguna lo necesitara, cuelga de la última mergeada y nunca corre en paralelo con otra
> que cree una (dos hojas en `integrations` hacen fallar `makemigrations --check`). **1.0.10:** `T-INT-56` crea 0005 y
> `T-INT-61` (Q-453 a)) crea 0006, en ese orden.
> **Ampliación 1.0.10 (2026-12-23, Q-452 a)):** `T-INT-56..61`, versión del esquema y migración de los datos guardados
> (RN-INT-28, RF-INT-16, AC-INT-47 a 50, `design.md §12`, ADR-0015 *Aceptado*). Dependen de `T-ENG-37` (y la suite, de
> `T-ENG-38`) en `specs/03-integrations-engine/tasks.md`. **DoR de las seis: lista** (OK del dueño sobre la spec 1.0.10
> y ADR-0015 *Aceptado*, 2026-12-23; Q-453 a Q-456 decididas a), `design.md §11.2`); cada una espera además sus
> dependencias. Van antes de SPEC-05.
> **Ampliación 1.0.13 (2026-12-24, Q-457 a), H-16):** `T-INT-62` (backend y contrato) y `T-INT-63` (pantallas):
> `409 field_data_outdated` en vez de `500` cuando una operación de la API no puede llevar los datos guardados a la
> versión actual (AC-INT-49, `design.md §12.4` "Respuesta por HTTP", §3.9, §6.1, §6.2). **DoR de las dos: lista**
> (decisión del dueño del 2026-12-24); `T-INT-63` espera a `T-INT-62`. Ninguna crea migraciones.
> **Ampliación 1.0.15 (2026-12-26, Q-422 a) y H-4, decisiones del dueño antes de su validación manual de 04):**
> `T-INT-64` (backend y contrato: `409 provider_not_registered` en vez de `500` cuando una operación de la API busca
> el adaptador de un provider fuera del registry; AC-INT-51, `design.md §6.2`), `T-INT-65` (backend: el motivo de
> `credenciales inválidas` es siempre `auth_invalid`; AC-INT-32, `design.md §4.7`) y `T-INT-66` (pantallas: el texto
> de `provider_not_registered`; AC-INT-51, `design.md §3.9`). **DoR de las tres: lista**; `T-INT-66` espera a
> `T-INT-64`. Ninguna crea migraciones.

## Convenciones de esta lista
- **Rutas:** relativas a `backend/` salvo que empiecen con `frontend/`, `scripts/`, `infra/` o `specs/`.
  `apps/integrations/` es la app de este módulo (design §3.1); `T-INT-01` la crea y SPEC-03 le suma `engine/` y
  `providers/`.
- **Tamaño** (líneas de diff, **sin** lockfiles ni los generados `specs/_contracts/openapi.yaml` y
  `frontend/src/types/api.d.ts`; las migraciones generadas **sí** cuentan): **S** ≤ 100 · **M** ≤ 200 · **L** ≤ 300.
- **Zona roja = reviewer obligatorio.** Todo `backend/apps/integrations/**`, `backend/**/migrations/**`,
  `backend/config/settings/**`, `backend/tests/architecture/**`, `specs/_contracts/**`, `apps/common/api/{problems,
  schema}.py` y `scripts/**` lo son por `.github/zona-roja-paths.txt`. En el frontend, las pantallas que manejan
  credenciales o el identificador de webhooks se marcan zona roja aunque su ruta no esté en esa lista.
- **Ninguna tarea toca `.github/workflows/`** (Q-063). Si una lo necesitara, para y lo reporta.
- **DoD de todo endpoint tenant-scoped:** registra su `CrossTenantCase` en el archivo de casos que le toca (ver
  `C-14` abajo) en el mismo PR; si no, `backend/tests/cross_tenant/test_routes.py` falla. Corre `export_openapi` y
  `openapi:types`, commitea el resultado y sube `API_VERSION` menor (ADR-0005, design §6.5).
- **DoD de toda tarea de servicio:** emite sus eventos (`IntegrationsAuditAction`) dentro de la transacción, los
  rechazos auditables (`transition.rejected`) fuera, y registra cada evento en `AUDIT_TRIGGERS`.
- **DoD de todo código que toque credenciales:** valores sintéticos (`fake-secret-…`), nunca los de `context/09` ni
  `context/10`; ningún valor secreto en logs, errores, auditoría ni `repr` (RNF-INT-01).
- **Tests:** en `backend/tests/integrations/{domain,services,api,commands,security}/`, nombrados
  `test_AC_INT_NN_<caso>`; lo que no tiene AC propio se nombra por su RN, RF o Q. Un archivo de tests por AC o por
  grupo chico, para no pasar las ~400 líneas.
- **C-14 (≤ ~400 líneas por archivo), divisiones fijadas de antemano:**
  - `config/settings/env.py` tiene **357** líneas: `T-INT-06` le suma solo los dos campos `SecretStr` (≤ 10 líneas);
    el parseo y la validación del llavero van en `apps/integrations/keyring.py`.
  - Suite cross-tenant en **tres** archivos: `backend/tests/cross_tenant/cases/integrations.py` (`/api/integrations/**`
    e `/api/integration-providers/`), `cases/branch_links.py` y `cases/cash_registers.py` (`cases/tenancy.py` llega a
    268 líneas con ~20 rutas; las ~24 de este módulo en un solo archivo pasarían de 400).
  - `frontend/src/modules/tenancy/components/BranchesTable.tsx` tiene **342** líneas: el enlace a la sucursal va en un
    componente nuevo `BranchDetailLink.tsx` y la tabla solo lo importa y lo usa (≤ 5 líneas).
  - Estimaciones de design §3.2 que crecen en varias tareas: `services/integration_lifecycle.py` (~240: T-INT-10,
    T-INT-11, T-INT-34), `services/branch_links.py` (~220: T-INT-17, T-INT-37), `services/cash_registers.py` (~230:
    T-INT-19, T-INT-39), `api/integration_actions.py` (~210: T-INT-13, T-INT-29, T-INT-32, T-INT-33),
    `selectors/usability.py` (~150: T-INT-18, T-INT-35), `apps/integrations/checks.py` (~120: T-INT-06, T-INT-11,
    T-INT-21). Si alguno pasa de ~300 al implementarlo, se parte por caso de uso antes de seguir (design §3.2).

### Estados de una tarea
Los de `specs/00-platform/tasks.md`: ☐ pendiente · 🔄 en curso · 🟡 en revisión · ✅ mergeada (PR **y** SHA) · 🧪 verificada
· ⛔ bloqueada (`Q-xxx`). Camino: `☐ → 🔄 → 🟡 → ✅ → 🧪`. La fila se actualiza en el mismo PR que cambia el estado.

## Ramas, PR y merge
- **Prerrequisito:** esta lista se mergea a `main` antes de abrir `task/T-INT-…`. El commit que la mergea **no** nombra
  ningún `T-INT-NN` en el asunto (`check_spec_state.py` lo tomaría como una tarea mergeada).
- Cada tarea en `task/T-INT-NN-slug` desde `main` actualizado; un PR por tarea; merge squash con
  `--match-head-commit <sha>`. Quién mergea: Q-057 (`AGENTS.md`).
- **Antes de `T-INT-49` y `T-INT-50`** (pantalla de sucursales): alinear Q-220 en los textos de 02 y en `context/07`
  (design §11.3, tablero §3), en un PR de documentos aparte. No es una tarea de este módulo.

## Ajustes al diseño
Donde el diseño y el código de `main`, o el orden real, difieren, manda esta tabla.

| `design.md` dice | Se implementa | Por qué |
|---|---|---|
| Tests en `apps/integrations/tests/` (§3.2) | Tests en `backend/tests/integrations/{domain,services,api,commands,security}/` | Es la convención del repo (`backend/tests/tenancy/`) y `scripts/check_spec_state.py` solo busca tests en `backend/tests/**`: en otro lugar, los AC figurarían sin test |
| Llavero como `SecretStr` en `config/settings/env.py` (§3.4) | Solo los dos campos en `env.py`; el parseo `id:clave`, la validación y el `Keyring` en `apps/integrations/keyring.py` | `env.py` tiene 357 líneas (`C-14`) |
| Orden de §11.4 en 18 tareas | 52 tareas: todo lo que no usa el motor primero (las cuatro migraciones al principio, cifrado, dominio, ciclo de vida sin API, identificador de webhooks, re-cifrado, lectura y ciclo de vida de vínculos y Cajas), después lo que usa el motor | Tope de ~300 líneas por tarea y Q-433: SPEC-03 sin diseño |
| Ciclo de vida en una tarea (§11.4 punto 9) | Servicios sin motor (`T-INT-10`, `T-INT-11`), API (`T-INT-33`) y reactivar una desconectada con juego nuevo (`T-INT-34`) | La respuesta `200 Integration` lleva `capabilities[]` y `provider_available` del registry (§6.5); reactivar una desconectada llama a `test_connection` |
| `BranchLink` y `CashRegister` con sus servicios (§11.4 puntos 13 y 14) | Modelos y migraciones primero (`T-INT-03`, `T-INT-04`); lectura y ciclo de vida sin proveedor (`T-INT-16` a `T-INT-19`); altas con proveedor después (`T-INT-37` a `T-INT-40`) | Las altas necesitan `field_schema.branch_link`, `POS_MANAGEMENT` y `ensure_*`/`list_*` del motor; leer, desactivar y reactivar no |
| `get_usable_cash_register`: Caja activa, de esa integración, `Branch` activa y vínculo activo (§3.7) | Además exige la integración `status='active'` | AC-INT-46 pide que el selector no devuelva las Cajas "hasta que la integración y la `Branch` vuelvan a estar activas" |
| Listas como `200 [...]` (§6.1) | Página de SPEC-00 `{count, next, previous, results}` (`HubPageNumberPagination`) en toda lista del módulo | La cabecera de §6 fija la paginación por defecto de SPEC-00; mismo ajuste que SPEC-02 (revisión de #124) |
| `POST …/{acción}/` del ciclo de vida, de vínculos y de Cajas | Montadas en `api/urls.py` con `ViewSet.as_view({"post": ...})`, no con `@action` | La suite cross-tenant rechaza `initkwargs` que reemplacen la guarda (`classifier.py`); mismo ajuste que T-TEN-25 |
| Test de rutas sin OAuth en la suite final (§9) | En `T-INT-13`, la primera tarea que agrega rutas; `T-INT-42` lo vuelve a correr sobre todas | Corre sobre todas las rutas registradas: conviene tenerlo desde la primera |
| Un solo `apps/common/api/schema.py` sin cambios | `ENUM_NAME_OVERRIDES` suma los enums del módulo (`IntegrationStatusEnum`, `ConnectionStatusEnum`, `IntegrationsActionEnum`, …) en la tarea que los expone primero | Los `status` y `allowed_actions` de 04 chocarían con los nombres de enum de SPEC-02 (`schema.py`, comentario de `ENUM_NAME_OVERRIDES`) |
| `pos_key(integration_id, branch_id, normalize_name(name))` (§4.6) | `pos_key` usa `name_key(name)`: el nombre recortado y en minúsculas (`domain/external_keys.py`, #176) | Las dos Cajas que la constraint de nombre hace chocar (" Caja 1 " y "caja 1") piden el mismo POS. La clave queda guardada en el proveedor: cambiarla después duplicaría POS, así que no se cambia sin migrar las referencias (antes de T-INT-39) |

## Resumen

> 66 tareas (`T-INT-53` se sumó el 2026-12-13 por Q-439 y Q-440; `T-INT-54`, el 2026-12-18 por Q-449; `T-INT-55`, el 2026-12-19 por Q-450; `T-INT-56..61`, el 2026-12-23 por Q-452 a), spec 1.0.10; `T-INT-62` y `T-INT-63`, el 2026-12-24 por Q-457 a), spec 1.0.13; `T-INT-64` a `T-INT-66`, el 2026-12-26 por Q-422 a) y H-4, spec 1.0.15): `T-INT-01` a `T-INT-19` no usan el motor (mergeadas); `T-INT-20..42` y `T-INT-44..52` dependen de los
> `T-ENG-NN` de SPEC-03 (☐ desde 2026-12-04, Q-433 a)); `T-INT-43` depende además de `T-TEN-41` de SPEC-02 (Q-434 a)). La columna **Evidencia** es obligatoria para `✅` y para `⛔` y la verifica
> `scripts/check_spec_state.py`.

| ID | Título | AC | Capa | Archivos esperados (ver detalle) | Depende de | Agente | Tamaño | Zona roja | Estado | Evidencia |
|---|---|---|---|---|---|---|---|---|---|---|
| T-INT-01 | App `integrations` + `Integration` + migración 0001 | AC-INT-28 (constraint), AC-INT-29 (índice), AC-INT-38 (índice), AC-INT-41 (unicidad) | DB | `apps/integrations/{apps,models/integration}.py`, `migrations/0001_integration.py`, `config/settings/base.py` | — | backend-dev | L | Sí | ✅ | #167 · fc7687d |
| T-INT-02 | `CredentialSet` + migración 0002 con FK compuesta | — (RN-INT-06, RN-INT-13) | DB | `models/credential_set.py`, `migrations/0002_credential_set.py` | T-INT-01 | backend-dev | M | Sí | ✅ | #168 · 278890f |
| T-INT-03 | `BranchLink` + migración 0003 con FK compuestas | AC-INT-34 (constraint), AC-INT-43 (constraint) | DB | `models/branch_link.py`, `migrations/0003_branch_link.py` | T-INT-02 | backend-dev | M | Sí | ✅ | #169 · bf70b87 |
| T-INT-04 | `CashRegister` + migración 0004 con FK compuesta al vínculo | AC-INT-19 (constraint) | DB | `models/cash_register.py`, `migrations/0004_cash_register.py` | T-INT-03 | backend-dev | M | Sí | ✅ | #171 · 92443d2 |
| T-INT-05 | Cifrado AES-256-GCM y llavero (dominio, ADR-0003) | AC-INT-44 (cifrado) | Dominio | `apps/integrations/keyring.py`, `domain/credential_cipher.py` | T-INT-01 | backend-dev | L | Sí | ✅ | #172 · 53798eb |
| T-INT-06 | Llavero en settings, system checks y `integrations_generate_key` | AC-INT-08 | Base | `config/settings/{env,base,test,prod}.py`, `apps/integrations/checks.py`, `management/commands/integrations_generate_key.py`, `env.example`, `infra/docker-compose.ci.yml` | T-INT-02, T-INT-05 | backend-dev | M | Sí | ✅ | #173 · 97b80f7 |
| T-INT-07 | Matriz de permisos y catálogo de auditoría | AC-INT-11 (matriz), AC-INT-21 (matriz), AC-INT-23 (catálogo) | Dominio | `domain/{permissions,audit_events}.py`, `services/audit.py` | T-INT-01 | backend-dev | M | Sí | ✅ | #175 · 079d8f3 |
| T-INT-08 | Máquinas de estado, nombres y claves externas | AC-INT-25 (decisión), AC-INT-28 (normalización), AC-INT-43 (transiciones) | Dominio | `domain/{lifecycle,names,external_keys}.py` | T-INT-01 | backend-dev | M | Sí | ✅ | #176 · 3942cf5 |
| T-INT-09 | Decisión de la prueba de conexión (`decide_save` / `decide_manual_test`) | AC-INT-13, AC-INT-31, AC-INT-36, AC-INT-37, AC-INT-42, AC-INT-45 (decisión) | Dominio | `domain/{connection,errors}.py` | T-INT-01 | backend-dev | L | Sí | ✅ | #177 · c4ee284 |
| T-INT-10 | Desactivar y reactivar una integración inactiva (servicio) | AC-INT-25 (servicio), AC-INT-28 (reactivar), AC-INT-33 (reactivar sin juego), AC-INT-38 (desactivar) | Servicio | `services/integration_lifecycle.py`, `selectors/integrations.py`, `apps/integrations/errors.py` | T-INT-02, T-INT-07, T-INT-08 | backend-dev | M | Sí | ✅ | #178 · a3638d0 |
| T-INT-11 | `PendingChargesPort` y desconectar (servicio) | AC-INT-25 (desconectar), AC-INT-33 (desconectar), AC-INT-38 (desconectar) | Servicio | `services/{ports,integration_lifecycle}.py`, `apps/integrations/checks.py`, `config/settings/base.py` | T-INT-04, T-INT-10 | backend-dev | L | Sí | ✅ | #185 · 8838e5d |
| T-INT-12 | Búsqueda por identificador de webhooks para SPEC-07 | AC-INT-41 (búsqueda) | Selector | `selectors/webhook_routing.py`, `models/integration.py`, `tests/architecture/{allowlists,test_restricted_scopes}.py` | T-INT-01 | backend-dev | S | Sí | ✅ | #188 · 6dd9f75 |
| T-INT-13 | Regenerar el identificador de webhooks (primera ruta del módulo) | AC-INT-10 (regenerar), AC-INT-11 (regenerar), AC-INT-12, AC-INT-17 (regenerar), AC-INT-22, AC-INT-41 (regenerar) | Servicio/API | `services/webhook_key.py`, `api/{urls,base,integration_actions}.py`, `config/urls.py`, `tests/cross_tenant/cases/integrations.py` | T-INT-07, T-INT-10, T-INT-12 | backend-dev | L | Sí | ✅ | #189 · 0cf92aa |
| T-INT-14 | Re-cifrado por organización (servicio) | AC-INT-44 (re-cifrado) | Servicio | `services/reencrypt.py`, `tests/architecture/allowlists.py` | T-INT-06, T-INT-07 | backend-dev | L | Sí | ✅ | PR #190 · `4067cad` |
| T-INT-15 | Comando `integrations_reencrypt_credentials` y `--check` | AC-INT-44 (comando y `--check`) | Comandos | `management/commands/integrations_reencrypt_credentials.py` | T-INT-14 | backend-dev | M | Sí | ✅ | #191 · a28c3c1 |
| T-INT-16 | Vínculos: listar y ver | AC-INT-20 (vínculos), AC-INT-21 (leer vínculos), AC-INT-34 (listado) | Selector/API | `selectors/branch_links.py`, `api/{branch_links,serializers/branch_links}.py`, `tests/cross_tenant/cases/branch_links.py` | T-INT-03, T-INT-07, T-INT-13 | backend-dev | M | Sí | ✅ | #192 · 6e10a08 |
| T-INT-17 | Vínculos: desactivar y reactivar | AC-INT-17 (vínculo), AC-INT-20 (escrituras), AC-INT-21 (desactivar), AC-INT-34 (desactivar), AC-INT-43 (reactivar), AC-INT-46 (reactivar vínculo) | Servicio/API | `services/branch_links.py`, `api/branch_links.py`, `api/urls.py` | T-INT-08, T-INT-16 | backend-dev | M | Sí | ✅ | #193 · 5f195e1 |
| T-INT-18 | Cajas: listar, ver y "Caja utilizable" | AC-INT-17 (leer Cajas), AC-INT-18 (Caja), AC-INT-20 (Cajas), AC-INT-21 (leer Cajas), AC-INT-40 (selector) | Selector/API | `selectors/{cash_registers,usability}.py`, `api/{cash_registers,serializers/cash_registers}.py`, `tests/cross_tenant/cases/cash_registers.py` | T-INT-04, T-INT-16 | backend-dev | L | Sí | ✅ | #194 · b949442 |
| T-INT-19 | Cajas: editar, desactivar y reactivar | AC-INT-17 (Cajas), AC-INT-20 (escrituras), AC-INT-21 (escrituras), AC-INT-46 (reactivar Caja) | Servicio/API | `services/cash_registers.py`, `api/cash_registers.py`, `api/urls.py` | T-INT-08, T-INT-18 | backend-dev | L | Sí | ✅ | #195 · 6503abc |
| T-INT-20 | Validación contra el esquema del adaptador | AC-INT-05 (dominio) | Dominio | `domain/field_validation.py` | T-INT-01, T-ENG-09 | backend-dev | M | Sí | ✅ | #241 · 1e45113 |
| T-INT-21 | Catálogo de providers y *feature flags* por provider | AC-INT-11 (catálogo), AC-INT-26, AC-INT-27 | Selector/API | `selectors/catalog.py`, `api/{providers,serializers/catalog}.py`, `apps/integrations/checks.py` | T-INT-13, T-INT-20, T-ENG-16, T-ENG-17 | backend-dev | L | Sí | ✅ | #242 · a005a2b |
| T-INT-22 | Listado y detalle por rol | AC-INT-06, AC-INT-10 (GET), AC-INT-12 (lecturas), AC-INT-17 (leer), AC-INT-30, AC-INT-41 (detalle) | Selector/API | `api/{integrations,representation,serializers/integrations}.py`, `selectors/integrations.py`, `apps/common/api/schema.py` | T-INT-21, T-ENG-16 | backend-dev | L | Sí | ✅ | #243 · 6e91f19 |
| T-INT-23 | `GET /api/integrations/{id}/capabilities/` | AC-INT-10 (capacidades), AC-INT-15, AC-INT-30 (capacidades) | API | `api/{integrations,urls}.py`, `selectors/catalog.py`, `apps/common/api/schema.py` | T-INT-22 | backend-dev | S | Sí | ✅ | #244 · 94eb98c |
| T-INT-24 | Servicio de alta y escritura del juego (`writes.py`) | AC-INT-01, AC-INT-03, AC-INT-04 (validación), AC-INT-05, AC-INT-28, AC-INT-29, AC-INT-31 (alta), AC-INT-38 (alta) | Servicio | `services/{create_integration,writes}.py`, `apps/integrations/errors.py` | T-INT-06, T-INT-09, T-INT-20, T-INT-21, T-ENG-11, T-ENG-17 | backend-dev | L | Sí | ✅ | #245 · 625f26a |
| T-INT-25 | `POST /api/integrations/` | AC-INT-01 (API), AC-INT-02, AC-INT-11 (crear), AC-INT-17 (crear) | API | `api/{integrations,urls}.py`, `apps/common/api/problems.py`, `backend/tests/cross_tenant/conftest.py` | T-INT-22, T-INT-24 | backend-dev | M | Sí | ✅ | #247 · 05d4810 |
| T-INT-26 | Resolución de credenciales (`resolve_integration_context`) | AC-INT-04 (contexto), AC-INT-16, AC-INT-17 (sistema), AC-INT-18 (sistema), AC-INT-44 (resolución) | Servicio | `services/resolve_context.py`, `selectors/credentials.py` | T-INT-24, T-ENG-07 | backend-dev | M | Sí | ✅ | #246 · 8b3744a |
| T-INT-27 | `provider_session` y `ProviderAuthError` en una operación real | AC-INT-32 | Servicio | `services/{provider_gateway,auth_failure}.py` | T-INT-26, T-ENG-11, T-ENG-19 | backend-dev | L | Sí | ✅ | #248 · 8f222ab |
| T-INT-28 | Servicio de prueba de conexión a pedido | AC-INT-13, AC-INT-14, AC-INT-36, AC-INT-45 (prueba) | Servicio | `services/test_connection.py` | T-INT-09, T-INT-26, T-ENG-17 | backend-dev | L | Sí | ✅ | #249 · 1ca7c84 |
| T-INT-29 | `POST …/test-connection/` y throttle | AC-INT-10 (probar), AC-INT-11 (probar), AC-INT-13 (API), AC-INT-14 (timeout), AC-INT-17 (probar) | API | `api/{integration_actions,throttling,urls}.py`, `config/settings/base.py`, `apps/common/api/{problems,schema}.py`, `backend/tests/cross_tenant/cases/integrations.py` | T-INT-22, T-INT-28 | backend-dev | M | Sí | ✅ | #250 · 613a270 |
| T-INT-30 | `PATCH /api/integrations/{id}/` (datos no secretos) | AC-INT-10 (PATCH), AC-INT-11 (editar), AC-INT-17 (editar), AC-INT-31 (editar sin prueba) | Servicio/API | `services/update_integration.py`, `api/integrations.py` | T-INT-20, T-INT-22, T-INT-24 | backend-dev | M | Sí | ✅ | #252 · 7e04f55 |
| T-INT-31 | Servicio de reemplazo de credenciales | AC-INT-09, AC-INT-31 (reemplazo), AC-INT-37, AC-INT-44 (reemplazo), AC-INT-45 (reemplazo) | Servicio | `services/replace_credentials.py`, `services/writes.py` | T-INT-24, T-INT-26 | backend-dev | L | Sí | ✅ | #251 · d708159 |
| T-INT-32 | `PUT /api/integrations/{id}/credentials/` | AC-INT-10 (reemplazar), AC-INT-11 (reemplazar), AC-INT-17 (reemplazar) | API | `api/integration_actions.py`, `apps/common/api/problems.py` | T-INT-22, T-INT-31 | backend-dev | M | Sí | ✅ | #253 · 615b6da |
| T-INT-33 | API del ciclo de vida (desactivar, reactivar, desconectar; sin `DELETE`) | AC-INT-10 (ciclo de vida), AC-INT-11 (ciclo de vida), AC-INT-17 (ciclo de vida), AC-INT-25 (API), AC-INT-33 (API) | API | `api/{integration_actions,urls}.py`, `apps/common/api/problems.py` | T-INT-11, T-INT-22 | backend-dev | M | Sí | ✅ | #254 · 4bf4caf |
| T-INT-34 | Reactivar una desconectada con un juego nuevo | AC-INT-28 (reactivar), AC-INT-33 (reactivar), AC-INT-42, AC-INT-45 (reactivación) | Servicio/API | `services/integration_lifecycle.py`, `api/integration_actions.py` | T-INT-31, T-INT-33 | backend-dev | L | Sí | ✅ | #257 · 5591753 |
| T-INT-35 | "Integración utilizable" y lock del cobro nuevo | AC-INT-18 (integración), AC-INT-36 (selector), AC-INT-45 (selector y lock) | Selector | `selectors/{usability,locks}.py`, `tests/architecture/allowlists.py` | T-INT-21, T-INT-31, T-ENG-16 | backend-dev | L | Sí | ✅ | #255 · 670d247 |
| T-INT-36 | `provider_session` con `NewChargeLock` | AC-INT-45 (concurrencia) | Servicio | `services/provider_gateway.py` | T-INT-27, T-INT-35 | backend-dev | M | Sí | ✅ | #256 · 7477731 |
| T-INT-37 | Servicio de alta de vínculo (crear, importar, manual, sin referencia) | AC-INT-34 (alta), AC-INT-39, AC-INT-43 (alta duplicada), AC-INT-46 (vínculo) | Servicio | `services/branch_links.py`, `domain/errors.py` | T-INT-17, T-INT-20, T-INT-27, T-ENG-21 | backend-dev | L | Sí | ✅ | #261 · 0a2b071 |
| T-INT-38 | `POST /api/branch-links/` y `GET …/provider-stores/` | AC-INT-10 (Stores), AC-INT-11 (Stores), AC-INT-17 (crear vínculo), AC-INT-21 (crear vínculo), AC-INT-34 (de otra organización) | API | `api/branch_links.py`, `services/provider_lookup.py`, `api/integration_actions.py`, `apps/common/api/problems.py` | T-INT-22, T-INT-37 | backend-dev | L | Sí | ✅ | #271 · cf436f9 |
| T-INT-39 | Servicio de alta de Caja (crear, importar, manual) | AC-INT-19, AC-INT-35, AC-INT-40 (sin Caja nueva), AC-INT-46 (Caja) | Servicio | `services/cash_registers.py` | T-INT-19, T-INT-37, T-ENG-21 | backend-dev | L | Sí | ✅ | #269 · 7a64c07 |
| T-INT-40 | `POST /api/cash-registers/` y `GET /api/branch-links/{id}/provider-pos/` | AC-INT-11 (POS), AC-INT-17 (crear Caja), AC-INT-19 (de otra organización), AC-INT-21 (crear Caja) | API | `api/{cash_registers,branch_links}.py`, `services/provider_lookup.py`, `apps/common/api/problems.py` | T-INT-38, T-INT-39 | backend-dev | M | Sí | ✅ | #272 · 57265e3 |
| T-INT-41 | Suite de secretos (RNF-INT-01) | AC-INT-07, AC-INT-08 (otros caminos) | Seguridad | `backend/tests/integrations/security/test_no_secret_leaks.py` | T-INT-25, T-INT-29, T-INT-32, T-INT-33 | backend-dev | M | Sí | ✅ | #274 · 635ae28 |
| T-INT-42 | Completitud: cross-tenant, suspendida, auditoría y rutas | AC-INT-10, AC-INT-12, AC-INT-17, AC-INT-20, AC-INT-22, AC-INT-23, AC-INT-24 | Aislamiento | `backend/tests/cross_tenant/cases/*`, `backend/tests/integrations/test_audit_triggers.py` | T-INT-23, T-INT-30, T-INT-34, T-INT-36, T-INT-40, T-INT-41 | backend-dev | M | Sí | ✅ | #276 · bda0422 |
| T-INT-43 | Frontend: lista de integraciones y entrada de Configuración | — (RF-INT-03, spec §14) | UI | `frontend/src/app/(dashboard)/configuracion/integraciones/page.tsx`, `frontend/src/modules/integrations/{components/IntegrationsScreen,components/IntegrationCard,hooks/useIntegrations}.tsx`, `frontend/src/modules/settings/settings-sections.ts` | T-INT-22, T-TEN-41 | frontend-dev | M | No | ✅ | #275 · a583403 |
| T-INT-44 | Frontend: `SchemaFields` y `schema-to-zod` | — (RF-INT-01, RN-INT-07) | UI | `frontend/src/modules/integrations/{lib/schema-to-zod.ts,components/SchemaFields.tsx}` | T-INT-21 | frontend-dev | M | Sí | ✅ | #262 · 8b27e3a |
| T-INT-45 | Frontend: alta de integración | — (RF-INT-02, spec §14 "Alta") | UI | `frontend/src/modules/integrations/{components/CreateIntegrationDialog.tsx,hooks/useProviderCatalog.ts,hooks/useIntegrationMutations.ts}` | T-INT-25, T-INT-43, T-INT-44, T-TEN-41 | frontend-dev | L | Sí | ✅ | #277 · 07cdbf6 |
| T-INT-46 | Frontend: detalle y "Probar conexión" | — (RF-INT-03, RF-INT-05) | UI | `frontend/src/app/(dashboard)/configuracion/integraciones/[id]/page.tsx`, `frontend/src/modules/integrations/{components/IntegrationDetailScreen.tsx,components/ConnectionTestButton.tsx,lib/connection-messages.ts}` | T-INT-29, T-INT-43 | frontend-dev | L | Sí | ✅ | #281 · a6eee83 |
| T-INT-47 | Frontend: identificador de webhooks (Copiar, Regenerar) | — (RF-INT-14) | UI | `frontend/src/modules/integrations/components/WebhookKeyPanel.tsx` | T-INT-13, T-INT-46 | frontend-dev | S | Sí | ✅ | #282 · 9f58694 |
| T-INT-48 | Frontend: reemplazar credenciales y ciclo de vida | — (RF-INT-04, RF-INT-06) | UI | `frontend/src/modules/integrations/components/{CredentialsDialog,IntegrationLifecycleDialogs}.tsx` | T-INT-32, T-INT-34, T-INT-44, T-INT-46 | frontend-dev | L | Sí | ✅ | #283 · 47d8af6 |
| T-INT-49 | Frontend: detalle de sucursal con sus vínculos | — (RF-INT-10, spec §14 "Sucursales y cajas") | UI | `frontend/src/app/(dashboard)/configuracion/sucursales/[id]/page.tsx`, `frontend/src/modules/integrations/components/{BranchDetailScreen,BranchLinksPanel,BranchLinkDialog}.tsx`, `frontend/src/modules/tenancy/components/{BranchesTable,BranchDetailLink}.tsx` | T-INT-17, T-INT-38, T-INT-44, T-TEN-41 | frontend-dev | L | No | ✅ | #284 · 0f8b6ad |
| T-INT-50 | Frontend: Cajas de la sucursal | — (RF-INT-09, spec §14 "Sucursales y cajas") | UI | `frontend/src/modules/integrations/{components/CashRegistersTable.tsx,components/CashRegisterDialog.tsx,hooks/useCashRegisters.ts}` | T-INT-19, T-INT-40, T-INT-49, T-TEN-41 | frontend-dev | L | No | ✅ | #285 · a37a1a8 |
| T-INT-51 | Frontend: tarjetas de integraciones en Inicio | — (RF-INT-03, spec §14 "Inicio") | UI | `frontend/src/modules/integrations/components/IntegrationStatusCards.tsx`, `frontend/src/app/(dashboard)/inicio/page.tsx` | T-INT-22 | frontend-dev | S | No | ✅ | #270 · 897c742 |
| T-INT-52 | Humo E2E por HTTP con `FakeAdapter` | AC-INT-01 (humo), AC-INT-33 (humo), AC-INT-35 (humo) | E2E | `scripts/e2e_integrations.py`, `scripts/tests/test_e2e_integrations.py` | T-INT-34, T-INT-40, T-INT-42 | backend-dev | M | Sí | ✅ | #278 · c1c472f |
| T-INT-53 | Lock del cobro nuevo por `id` del juego y `credentials_invalid` no utilizable | AC-INT-18 (credenciales inválidas), AC-INT-45 (reactivación entre el lock y la llamada) | Selector/Servicio | `selectors/{usability,locks}.py`, `services/provider_gateway.py` | T-INT-34, T-INT-35, T-INT-36 | backend-dev | M | Sí | ✅ | #260 · fed2c9e |
| T-INT-54 | `no-store` en las respuestas con la clave de webhooks | — (RF-INT-14, Q-449 a)) | API | `apps/integrations/api/base.py`, `tests/integrations/api/test_webhook_key_no_store.py` | T-INT-13, T-INT-22 | backend-dev | S | Sí | ✅ | #279 · 56b3016 |
| T-INT-55 | Frontend: editar el nombre y la configuración de una integración | — (RF-INT-04, Q-450 a)) | UI | `frontend/src/modules/integrations/components/EditIntegrationDialog.tsx` | T-INT-30, T-INT-44, T-INT-46, T-INT-48 | frontend-dev | M | Sí | ✅ | #286 · 779f494 |
| T-INT-56 | Versión del esquema en la integración y el juego (migración 0005) y en cada escritura | AC-INT-48 | DB/Servicio | `models/{integration,credential_set}.py`, `migrations/0005_field_schema_version.py`, `services/{writes,create_integration,replace_credentials,integration_lifecycle,update_integration}.py` | T-ENG-37, T-INT-04 | backend-dev | L | Sí | ✅ | #305 · 644dd73 |
| T-INT-57 | Dominio: sección llevada a la versión actual (`domain/field_data.py`) | AC-INT-47 (dominio), AC-INT-49 (dominio) | Dominio | `domain/field_data.py` | T-ENG-37 | backend-dev | M | Sí | ✅ | #303 · 8452670 |
| T-INT-58 | Lecturas migradas: resolución, detalle y comparación del `PATCH` | AC-INT-47, AC-INT-48 (`PATCH` igual a la vista), AC-INT-49 | Servicio/API | `selectors/{credentials,integrations}.py`, `services/{resolve_context,update_integration}.py`, `api/representation.py` | T-INT-56, T-INT-57 | backend-dev | L | Sí | ✅ | #307 · 25c9a72 |
| T-INT-59 | Servicio de migración persistida (`services/migrate_field_data.py`) | AC-INT-50 (servicio), AC-INT-23 (evento nuevo) | Servicio | `services/{migrate_field_data,audit}.py`, `domain/audit_events.py`, `backend/tests/architecture/allowlists.py` | T-INT-56, T-INT-57 | backend-dev | L | Sí | ✅ | #306 · 120b460 |
| T-INT-60 | Comando `integrations_migrate_field_data`, `--check` y `--dry-run` | AC-INT-50 (comando) | Comando | `management/commands/integrations_migrate_field_data.py` | T-INT-59 | backend-dev | M | Sí | ✅ | #308 · aa9d23d |
| T-INT-61 | Datos del vínculo con versión (migración 0006) | AC-INT-47, AC-INT-48, AC-INT-49, AC-INT-50 (sección `branch_link`) | DB/Servicio | `models/branch_link.py`, `migrations/0006_branch_link_field_schema_version.py`, `services/{create_branch_link,migrate_field_data,migrate_branch_link_data,check_field_data}.py`, `api/serializers/branch_links.py` | T-INT-58, T-INT-60 | backend-dev | L | Sí | ✅ | #309 · f50064c |
| T-INT-62 | `409 field_data_outdated` en las operaciones que arman el contexto del proveedor (contrato) | AC-INT-49 (por HTTP) | Servicio/API | `apps/integrations/errors.py`, `apps/common/api/{problems,schema}.py`, `services/{provider_resources,test_connection,replace_credentials,integration_lifecycle}.py`, `api/{integration_actions,integration_lifecycle,branch_links,cash_registers}.py`, `api/serializers/provider_lookup.py`, contrato | T-INT-58, T-INT-61 | backend-dev | M | Sí | ✅ | #313 · e264d59 |
| T-INT-63 | Frontend: texto de `field_data_outdated` en las pantallas afectadas | AC-INT-49 (pantallas) | UI | `frontend/src/modules/integrations/lib/{integration-action-errors,connection-messages,branch-link-errors,cash-register-errors}.ts`, `frontend/src/types/api.d.ts` | T-INT-62 | frontend-dev | S | Sí | ✅ | #314 · e138021 |
| T-INT-64 | `409 provider_not_registered` en las operaciones que buscan el adaptador (contrato) | AC-INT-51 (por HTTP) | Servicio/API | `apps/integrations/errors.py`, `apps/common/api/{problems,schema}.py`, `selectors/catalog.py`, `services/{test_connection,replace_credentials,integration_lifecycle,update_integration,create_branch_link,create_cash_register,provider_lookup,resolve_context}.py`, `api/{integration_actions,integration_lifecycle,integrations,branch_links,cash_registers}.py`, `api/serializers/provider_lookup.py`, contrato | — | backend-dev | M | Sí | ✅ | #343 · 146818b |
| T-INT-65 | `auth_invalid` también cuando una operación real rechaza las credenciales | AC-INT-32 | Servicio | `services/auth_failure.py` | — | backend-dev | S | Sí | ✅ | #344 · 4ef39ab |
| T-INT-66 | Frontend: texto de `provider_not_registered` en las pantallas afectadas | AC-INT-51 (pantallas) | UI | `frontend/src/modules/integrations/lib/{connection-messages,integration-action-errors,branch-link-errors,cash-register-errors}.ts` y sus tests, `lib/edit-integration-errors.test.ts` | T-INT-64 | frontend-dev | S | Sí | ✅ | #345 · 45961c9 |

## Cobertura AC → tareas
| AC | Tareas |
|---|---|
| AC-INT-01 | T-INT-24, T-INT-25, T-INT-52 |
| AC-INT-02 | T-INT-25 |
| AC-INT-03 | T-INT-24 |
| AC-INT-04 | T-INT-24 (validación), T-INT-26 (contexto) |
| AC-INT-05 | T-INT-20 (dominio), T-INT-24 (servicio) |
| AC-INT-06 | T-INT-22 |
| AC-INT-07 | T-INT-41 |
| AC-INT-08 | T-INT-06, T-INT-41 |
| AC-INT-09 | T-INT-31 |
| AC-INT-10 | T-INT-13, T-INT-22, T-INT-23, T-INT-29, T-INT-30, T-INT-32, T-INT-33, T-INT-38, T-INT-42 |
| AC-INT-11 | T-INT-07, T-INT-13, T-INT-21, T-INT-25, T-INT-29, T-INT-30, T-INT-32, T-INT-33, T-INT-38, T-INT-40 |
| AC-INT-12 | T-INT-13, T-INT-22, T-INT-42 |
| AC-INT-13 | T-INT-09 (decisión), T-INT-28, T-INT-29 |
| AC-INT-14 | T-INT-28, T-INT-29 |
| AC-INT-15 | T-INT-23 |
| AC-INT-16 | T-INT-26 |
| AC-INT-17 | T-INT-13, T-INT-17, T-INT-18, T-INT-19, T-INT-22, T-INT-25, T-INT-26, T-INT-29, T-INT-30, T-INT-32, T-INT-33, T-INT-38, T-INT-40, T-INT-42 |
| AC-INT-18 | T-INT-18 (Caja), T-INT-26 (sistema), T-INT-35 (integración), T-INT-53 (credenciales inválidas) |
| AC-INT-19 | T-INT-04 (constraint), T-INT-39, T-INT-40 |
| AC-INT-20 | T-INT-16, T-INT-17, T-INT-18, T-INT-19, T-INT-42 |
| AC-INT-21 | T-INT-07, T-INT-16, T-INT-17, T-INT-18, T-INT-19, T-INT-38, T-INT-40 |
| AC-INT-22 | T-INT-13, T-INT-42 |
| AC-INT-23 | T-INT-07, T-INT-42, T-INT-59 (`integration.field_data_migrated`) |
| AC-INT-24 | T-INT-42 (y el DoD de cada tarea con rutas) |
| AC-INT-25 | T-INT-08, T-INT-10, T-INT-11, T-INT-33 |
| AC-INT-26 | T-INT-21 |
| AC-INT-27 | T-INT-21 |
| AC-INT-28 | T-INT-01, T-INT-08, T-INT-10, T-INT-24, T-INT-34 |
| AC-INT-29 | T-INT-01, T-INT-24 |
| AC-INT-30 | T-INT-22, T-INT-23 |
| AC-INT-31 | T-INT-09, T-INT-24, T-INT-30, T-INT-31 |
| AC-INT-32 | T-INT-27, T-INT-65 (`auth_invalid` desde una operación real, H-4) |
| AC-INT-33 | T-INT-10 (reactivar sin juego), T-INT-11, T-INT-33, T-INT-34, T-INT-52 |
| AC-INT-34 | T-INT-03, T-INT-16, T-INT-17, T-INT-37, T-INT-38 |
| AC-INT-35 | T-INT-39, T-INT-52 |
| AC-INT-36 | T-INT-09, T-INT-28, T-INT-35 |
| AC-INT-37 | T-INT-09, T-INT-31 |
| AC-INT-38 | T-INT-01, T-INT-10, T-INT-11, T-INT-24 |
| AC-INT-39 | T-INT-37 |
| AC-INT-40 | T-INT-18, T-INT-39 |
| AC-INT-41 | T-INT-01, T-INT-12, T-INT-13, T-INT-22 |
| AC-INT-42 | T-INT-09, T-INT-34 |
| AC-INT-43 | T-INT-03, T-INT-08, T-INT-17, T-INT-37 |
| AC-INT-44 | T-INT-05, T-INT-14, T-INT-15, T-INT-26, T-INT-31 |
| AC-INT-45 | T-INT-09, T-INT-28, T-INT-31, T-INT-34, T-INT-35, T-INT-36, T-INT-53 |
| AC-INT-46 | T-INT-17, T-INT-19, T-INT-37, T-INT-39 |
| AC-INT-47 | T-INT-57 (dominio), T-INT-58, T-INT-61 (vínculo, Q-453 a)) |
| AC-INT-48 | T-INT-56 (escrituras y migración 0005), T-INT-58 (`PATCH` igual a la vista migrada), T-INT-61 (vínculo) |
| AC-INT-49 | T-INT-57 (dominio), T-INT-58, T-INT-61 (vínculo), T-INT-62 (`409 field_data_outdated` por HTTP, Q-457 a)), T-INT-63 (pantallas) |
| AC-INT-50 | T-INT-59 (servicio), T-INT-60 (comando), T-INT-61 (vínculo) |
| AC-INT-51 | T-INT-64 (`409 provider_not_registered` por HTTP, Q-422 a)), T-INT-66 (pantallas) |

**RF → tareas:** RF-INT-01 → T-INT-21, T-INT-44 · RF-INT-02 → T-INT-24, T-INT-25, T-INT-45 · RF-INT-03 → T-INT-22,
T-INT-43, T-INT-46, T-INT-51 · RF-INT-04 → T-INT-30, T-INT-31, T-INT-32, T-INT-48 · RF-INT-05 → T-INT-28, T-INT-29,
T-INT-46 · RF-INT-06 → T-INT-10, T-INT-11, T-INT-33, T-INT-34, T-INT-48 · RF-INT-07 → T-INT-23 · RF-INT-08 → T-INT-26 ·
RF-INT-09 → T-INT-04, T-INT-18, T-INT-19, T-INT-39, T-INT-40, T-INT-50 · RF-INT-10 → T-INT-03, T-INT-16, T-INT-17,
T-INT-37, T-INT-38, T-INT-49 · RF-INT-11 → T-INT-18, T-INT-35, T-INT-36 · RF-INT-12 → T-INT-07, T-INT-42 · RF-INT-13 →
T-INT-27 · RF-INT-14 → T-INT-12, T-INT-13, T-INT-22, T-INT-47 · RF-INT-15 → T-INT-14, T-INT-15 · RF-INT-16 → T-INT-59,
T-INT-60 (y T-INT-61 para el vínculo). **RN-INT-28 (1.0.10)** → T-INT-56, T-INT-57, T-INT-58 (y T-INT-61, Q-453 a);
T-INT-62 y T-INT-63, Q-457 a)); su parte
del contrato del motor, `T-ENG-37` y `T-ENG-38` (AC-ENG-37) en `specs/03-integrations-engine/tasks.md`.

**RNF → tareas:** RNF-INT-01 → T-INT-41 (y el DoD de credenciales; T-INT-58 suma los caminos de la migración) · RNF-INT-02 → T-INT-05, T-INT-06, T-INT-14,
T-INT-15 · RNF-INT-03 → T-INT-07, T-INT-42, T-INT-59 · RNF-INT-04 → T-INT-14, T-INT-26, T-INT-27, T-INT-28 · RNF-INT-05 →
T-INT-42 (y el DoD de rutas) · RNF-INT-06 → T-INT-01, T-INT-02, T-INT-03, T-INT-04 · RNF-INT-07 → T-INT-21 ·
RNF-INT-08 → T-INT-28, T-INT-29 · RNF-INT-09 → toda tarea con rutas · RNF-INT-10 → T-INT-01, T-INT-41. RNF-INT-06 suma
T-INT-56 (0005) y T-INT-61 (0006).

**Spec §14 → tareas:** Configuración → Integraciones → T-INT-43, T-INT-46, T-INT-47, T-INT-48 · Alta → T-INT-44,
T-INT-45 · Sucursales y cajas → T-INT-49, T-INT-50 · Inicio → T-INT-51 · estados (cargando, vacío, error, sin permiso,
suspendida, resultado de la prueba, cuenta ya conectada) → en cada tarea de UI.

**Huecos:** ningún AC ni RF sin tarea. Salvedades:
- **Motor (Q-433 a)):** solo **AC-INT-20** y **AC-INT-22** quedan cubiertos enteros por tareas sin motor (`T-INT-16` a
  `T-INT-19` y `T-INT-13`); AC-INT-25 queda cubierto a nivel servicio (`T-INT-08`, `T-INT-10`, `T-INT-11`) y su API
  espera a `T-INT-33`. Todos los demás AC tienen al menos una parte en una tarea que depende de un `T-ENG-NN`.
- **AC-INT-24** no tiene tarea propia aparte de `T-INT-42`: lo construye cada tarea con rutas (DoD) y `T-INT-42`
  verifica que no falte ninguna.
- **AC-INT-14** se apoya en el test de contrato del adaptador (SPEC-03 AC-ENG-11) para "sin efectos en un proveedor
  real"; acá solo se usa el `FakeAdapter` (design §9).
- **Supuestos abiertos** (design §11.2) que tocan tareas: Q-413 a) → T-INT-04, T-INT-19; Q-414 a) → T-INT-30; Q-417 a)
  → T-INT-29; Q-419 a) → T-INT-28, T-INT-29. Si el dueño decide otra opción, cambia la tarea indicada
  (design §11.2 dice cómo). Q-422 a), que tocaba T-INT-35, la decidió el dueño el 2026-12-26 (`T-INT-64`, `T-INT-66`).
  **1.0.10 (decididas por el dueño el 2026-12-23):** Q-454 a) → T-INT-57
  (`newer_than_adapter`), T-INT-60; Q-455 a) → T-INT-57 (secreto obligatorio ausente es `invalid_result`), `T-ENG-38`;
  Q-456 a) → T-INT-58; Q-453 a) → T-INT-61.
- **AC-INT-47 a 50 sin la sección `branch_link`** quedan cubiertos por `T-INT-56..60`; `T-INT-61` los extiende al
  vínculo (Q-453 a)). **Ningún cambio de frontend:** H-11 se cierra en el backend (design §12.9).
- **1.0.13 (Q-457 a), decidida por el dueño el 2026-12-24):** la parte de AC-INT-49 que dice qué responde la API
  (`409 field_data_outdated`) la cubren `T-INT-62` (backend y contrato, #313 `e264d59`) y `T-INT-63` (pantallas,
  #314 `e138021`). Hasta el merge de `T-INT-62`, AC-INT-49 quedaba cubierto solo a nivel servicio y las siete
  operaciones respondían `500` (H-16, resuelto).
- **1.0.15 (Q-422 a) y H-4, decididos por el dueño el 2026-12-26):** AC-INT-51 lo cubren `T-INT-64` (backend y contrato,
  #343 `146818b`) y `T-INT-66` (pantallas, #345 `45961c9`); el cambio de AC-INT-32 (`auth_invalid` también desde una
  operación real), `T-INT-65` (#344 `4ef39ab`). Hasta el merge de `T-INT-64`, las ocho operaciones de AC-INT-51
  respondían `500` (H-3, resuelto), y hasta el de `T-INT-65`, una operación real guardaba `provider_auth_error` (H-4,
  resuelto).

## Orden y paralelismo
| Ola | Tareas | Notas |
|---|---|---|
| 0 | T-INT-01 → T-INT-02 → T-INT-03 → T-INT-04 (en serie: son las cuatro migraciones) · después de T-INT-01, en paralelo: {T-INT-05, T-INT-07, T-INT-08, T-INT-09, T-INT-12} | Arrancan ya: no usan el motor. Ninguna de las paralelas crea migraciones |
| 1 | T-INT-06 · T-INT-10 → T-INT-11 · T-INT-13 → T-INT-16 → {T-INT-17, T-INT-18 → T-INT-19} · T-INT-14 → T-INT-15 | Arrancan ya. Con T-INT-13 existe la primera ruta del módulo |
| 2 (tras los `T-ENG-NN`) | T-INT-20 → T-INT-21 → T-INT-22 → T-INT-23 · T-INT-24 → {T-INT-25, T-INT-26 → {T-INT-27, T-INT-28 → T-INT-29}} · T-INT-30 | Desde acá hace falta el motor de SPEC-03 (cada fila del resumen dice qué `T-ENG-NN`) |
| 3 (tras los `T-ENG-NN`) | T-INT-31 → {T-INT-32, T-INT-35 → T-INT-36} · T-INT-33 → T-INT-34 · {T-INT-34, T-INT-36} → T-INT-53 · T-INT-37 → {T-INT-38, T-INT-39 → T-INT-40} | Con T-INT-35/36/53, SPEC-06 tiene los contratos de §3.7 |
| 4 (tras los `T-ENG-NN`) | T-INT-41 → T-INT-42 · T-INT-43 → {T-INT-45, T-INT-46 → {T-INT-47, T-INT-48 → T-INT-55}} · T-INT-44 · T-INT-49 → T-INT-50 · T-INT-51 → T-INT-52 · T-INT-54 | T-INT-43 va después de T-TEN-41 (Q-434). Después de T-INT-52: verificación (paso 6) y validación manual de §14 |
| 5 (1.0.10, tras `T-ENG-37`) | {T-INT-56, T-INT-57} → {T-INT-58, T-INT-59 → T-INT-60} → T-INT-61 | `T-INT-56` y `T-INT-57` no comparten archivos: en paralelo. `T-INT-58` y `T-INT-59` tampoco (la de lecturas toca `selectors/` y `resolve_context`; la del comando, servicio nuevo y auditoría). `T-INT-61` crea 0006 después de 0005. Antes de SPEC-05 |
| 6 (1.0.13, Q-457 a)) | T-INT-62 → T-INT-63 | `T-INT-63` usa los tipos que regenera `T-INT-62`. Sin migraciones. Antes de *Verified* de 04 (cierra H-16) |
| 7 (1.0.15, Q-422 a) y H-4) | T-INT-64 → T-INT-66 · T-INT-65 | `T-INT-66` usa los tipos que regenera `T-INT-64`; `T-INT-65` no comparte archivos con ellas. Sin migraciones. Antes de *Verified* de 04 (cierran H-3 y H-4) |

---

## Detalle por tarea

> Cada ficha cumple la DoR de `.agents/workflows/sdd-odd.md §6` (AC, archivos, plan de pruebas, dependencias, spec
> *Approved*); las que dependen del motor completan su DoR cuando estén mergeados los `T-ENG-NN` que nombran. La DoD
> general es la de `sdd-odd.md §6` más la de "Convenciones" de esta lista; cada ficha agrega solo lo propio.

### T-INT-01 — App `integrations` + `Integration` + migración 0001
- **AC:** AC-INT-28 (constraint de nombre), AC-INT-29 (índice de cuenta), AC-INT-38 (índice parcial), AC-INT-41
  (unicidad del identificador). RN-INT-01, 03, 19, 21, 27; RNF-INT-06, RNF-INT-10. **Zona roja:** sí (migraciones,
  aislamiento). **DoR:** lista.
- **Archivos:** `apps/integrations/{__init__,apps}.py` (label `integrations`), `models/{__init__,integration}.py`,
  `migrations/0001_integration.py` (depende de `tenancy.0004_branch` y de `identity`), `config/settings/base.py`
  (`INSTALLED_APPS`), `backend/tests/integrations/test_integration_constraints.py`; si
  `backend/tests/migrations/test_AC_PLT_17_reversibility.py` enumera las apps que se revierten, suma `integrations`.
- **Cambios:** tabla `integrations_integration` de design §5 con **todas** sus constraints e índices
  (`integration_unique_active_name`, `integration_account_reserved`, `integration_unconfirmed_coherent`, …,
  `integration_org_id_uniq`); `TenantModel` + `NoHardDeleteMixin`; `webhook_route_key` por defecto
  `secrets.token_urlsafe(32)`, único; `__repr__`/`__str__` = PK.
- **Fuera:** `CredentialSet`, servicios, scope `by_webhook_route_key` (T-INT-12).
- **Pruebas:** `test_AC_INT_28_active_name_unique_case_insensitive_constraint`,
  `test_AC_INT_28_inactive_name_does_not_block`, `test_AC_INT_29_account_reserved_across_organizations`,
  `test_AC_INT_29_other_environment_is_free`, `test_AC_INT_38_disconnected_does_not_reserve_account`,
  `test_AC_INT_41_webhook_route_key_unique`, `test_RN_INT_21_reason_and_status_coherent` (parametrizado por check),
  `test_RN_INT_19_unconfirmed_coherent`. Ida y vuelta de la migración (job `migrations`).
- **DoD extra:** `makemigrations --check` y `lint_migrations` en verde.
- **Desvío aceptado en la revisión (#167):** el diff quedó en ~760 líneas contra ~300 de una L. La `0001` no se
  parte sin sumar una migración solo de constraints; el exceso está en la migración generada (199) y en los tests (338), y
  ningún archivo pasa de 400 líneas (C-14). Los enums de estado quedan en `models/integration.py`: si T-INT-08 los mueve a
  `domain/lifecycle.py`, el modelo los importa desde ahí (sin duplicarlos).

### T-INT-02 — `CredentialSet` + migración 0002 con FK compuesta
- **AC:** — (RN-INT-06 un juego por integración, RN-INT-13). **Zona roja:** sí. **Depende:** T-INT-01. **DoR:** lista.
- **Archivos:** `models/credential_set.py`, `models/__init__.py`, `migrations/0002_credential_set.py`,
  `backend/tests/integrations/test_credential_set_constraints.py`.
- **Cambios:** tabla `integrations_credentialset` de design §5 (sin `NoHardDeleteMixin`: se borra al desconectar);
  FK compuesta `(organization_id, integration_id) → integrations_integration (organization_id, id)` con
  `RunSQL(sql, reverse_sql)` (§5.1); sin serializer; `__repr__` = PK.
- **Fuera:** cifrado (T-INT-05), escritura del juego (T-INT-24).
- **Pruebas:** `test_RN_INT_13_credentialset_mixing_organizations_is_rejected` (INSERT por SQL),
  `test_RN_INT_06_one_set_per_integration`, `test_RN_INT_04_credentialset_repr_has_no_data`, checks de
  `key_id`/`format_version`/`ciphertext` mínimo.
- **Desvío aceptado en la revisión (#168):** el diff quedó en ~430 líneas contra ~200 de una M: la `0002` es una sola
  migración de la serie y no se parte, y ningún archivo se acerca a 400 líneas (C-14). La FK compuesta se llama
  `credentialset_integration_same_org` (design §5.1 no la nombra; el servicio traduce el `IntegrityError` por ese
  nombre). `version` y `format_version` no tienen default: los fija el servicio y los acotan
  `credentialset_version_positive` y `credentialset_format_v1`.

### T-INT-03 — `BranchLink` + migración 0003 con FK compuestas
- **AC:** AC-INT-34 (constraint), AC-INT-43 (constraint). RN-INT-13, RN-INT-23; Q-429, Q-432 a). **Zona roja:** sí.
  **Depende:** T-INT-02 (0003 cuelga de `0002_credential_set` y de `tenancy.0004_branch`; serie de migraciones).
  **DoR:** lista.
- **Archivos:** `models/branch_link.py`, `models/__init__.py`, `migrations/0003_branch_link.py`,
  `backend/tests/integrations/test_branch_link_constraints.py`.
- **Cambios:** tabla `integrations_branchlink` (design §5): `branch_link_one_per_pair`, `branch_link_unique_store_ref`,
  `branch_link_store_ref_coherent`, `branch_link_active_coherent`; FK compuestas a `tenancy_branch (organization_id,
  id)` (usa `branch_org_id_uniq`) y a la integración, `ON DELETE RESTRICT`.
- **Fuera:** servicios y API (T-INT-16, T-INT-17, T-INT-37).
- **Pruebas:** `test_AC_INT_34_link_mixing_organizations_is_rejected` (SQL directo, `Branch` de B),
  `test_AC_INT_43_second_link_same_pair_is_rejected` (también con el primero inactivo),
  `test_Q_432_store_ref_unique_per_integration`, `test_RN_INT_23_store_origin_none_has_no_ref`.
- **Desvío aceptado (#169):** ~506 líneas contra ~200 de una M; una sola migración de la serie y ningún archivo pasa
  de 400. Además: los nombres de las FK compuestas (`branch_link_branch_same_org`, `branch_link_integration_same_org`)
  no están en §5.1, y `store_origin` no tiene default (lo acota `branch_link_store_origin_valid` y lo fija el servicio).

### T-INT-04 — `CashRegister` + migración 0004 con FK compuesta al vínculo
- **AC:** AC-INT-19 (constraint). RN-INT-12, RN-INT-13; Q-413 a) (supuesto). **Zona roja:** sí. **Depende:** T-INT-03.
  **DoR:** lista.
- **Archivos:** `models/cash_register.py`, `models/__init__.py`, `migrations/0004_cash_register.py`,
  `backend/tests/integrations/test_cash_register_constraints.py`.
- **Cambios:** tabla `integrations_cashregister` (design §5): FK compuesta `(organization_id, branch_id,
  integration_id) → integrations_branchlink`, `cash_register_unique_active_name`, `cash_register_unique_provider_ref`,
  `cash_register_org_id_uniq` (destino de la FK de SPEC-06), checks de origen, nombre y referencia.
- **Fuera:** servicios y API (T-INT-18, T-INT-19, T-INT-39).
- **Pruebas:** `test_AC_INT_19_cash_register_mixing_organizations_is_rejected`,
  `test_AC_INT_19_cash_register_without_link_is_rejected`, `test_Q_413_active_name_unique_per_link`,
  `test_Q_413_provider_ref_unique_per_integration`. Ida y vuelta de 0001–0004.
- **Desvío aceptado (#171):** ~519 líneas contra ~200 de una M (modelo 111, migración 130, tests 276); nombres
  `cash_register_link_same_org` y `cash_register_org_link_active` fuera de §5.

### T-INT-05 — Cifrado AES-256-GCM y llavero (dominio, ADR-0003)
- **AC:** AC-INT-44 (cifrado: lectura con la clave de la fila, cifrado con la activa). RNF-INT-02; ADR-0003 §1–§4.
  **Zona roja:** sí (cifrado). **Depende:** T-INT-01 (paquete). **DoR:** lista.
- **Archivos:** `apps/integrations/keyring.py` (`Keyring`, `parse_keyring(raw_keys, active_id)`),
  `domain/credential_cipher.py` (`seal`, `open_sealed`, `Sealed`, `aad`, `CredentialDecryptError`,
  `CredentialKeyUnavailable`), `backend/tests/integrations/domain/{test_credential_cipher,test_keyring}.py`.
- **Cambios:** design §3.4 literal: nonce de 12 bytes por cifrado, JSON canónico, límite de 16 KiB, AAD con
  organización, integración y `key_id`; `Keyring` inmutable, `repr` sin bytes; ids `^[a-z0-9-]{1,32}$`, claves de 32
  bytes en base64url, id activo presente, sin repetidos. Sin Django ni red.
- **Fuera:** lectura desde settings, checks y comando (T-INT-06).
- **Pruebas:** `test_AC_INT_44_reads_with_row_key_and_seals_with_active`, `test_RNF_INT_02_roundtrip`,
  `test_RNF_INT_02_other_org_integration_or_key_id_fails` (parametrizado), `test_RNF_INT_02_nonce_differs_per_seal`,
  `test_RNF_INT_02_unknown_key_id_raises_unavailable`, `test_RNF_INT_02_plaintext_limit`,
  `test_RNF_INT_02_keyring_parse_errors` (parametrizado), `test_RN_INT_04_keyring_and_sealed_repr_have_no_bytes`.
- **Desvío aceptado (#172):** ~592 líneas contra ~300 de una L (≈257 de código); `CredentialCipherError` y
  `KeyringError` fuera de la ficha; test de arquitectura en `tests/architecture/`.

### T-INT-06 — Llavero en settings, system checks y `integrations_generate_key`
- **AC:** AC-INT-08. RNF-INT-02; ADR-0003 §4. **Zona roja:** sí (settings, cifrado). **Depende:** T-INT-02, T-INT-05.
  **DoR:** lista.
- **Archivos:** `config/settings/env.py` (solo `INTEGRATIONS_CREDENTIAL_KEYS` e `INTEGRATIONS_CREDENTIAL_ACTIVE_KEY`,
  `SecretStr`; ver C-14), `config/settings/{base,test,prod}.py` (llavero sintético fijo en `test`),
  `apps/integrations/keyring.py` (`get_keyring()` desde settings), `apps/integrations/checks.py` (llavero inválido →
  `ImproperlyConfigured` salvo `test`; `prod` rechaza el id `test` y los bytes del llavero de test),
  `management/commands/integrations_generate_key.py` (imprime una vez en `stdout`, no pasa por el logger),
  `env.example` (nombres vacíos + instrucción), `infra/docker-compose.ci.yml` (llavero sintético para el smoke del job
  `build`), `infra/README.md`, `backend/tests/integrations/{test_keyring_settings,test_AC_INT_08_ciphertext_at_rest}.py`,
  `backend/tests/integrations/commands/test_generate_key.py`.
- **Cambios:** ADR-0003 §4. Antes de abrir el PR, revisar qué jobs de CI y qué servicios de Compose arrancan Django
  con settings distintos de `test` (`check_migrations_roundtrip`, smoke, `docker-compose.yml` de desarrollo): todos
  necesitan un llavero. Si alguno exige tocar `.github/workflows/`, la tarea **para** y lo reporta (Q-063).
- **Fuera:** re-cifrado (T-INT-14, T-INT-15).
- **Pruebas:** `test_AC_INT_08_stored_set_has_no_plaintext_secret` (escribe un juego con `seal` y lee la fila por SQL),
  `test_RNF_INT_02_missing_keyring_does_not_start`, `test_RNF_INT_02_prod_rejects_test_key_id_and_bytes`,
  `test_RNF_INT_02_generate_key_prints_once_and_never_logs`.
- **DoD extra:** `python scripts/smoke_stack.py` en verde sobre las imágenes `runtime` del commit.
- **Alcance ampliado (Q-435):** suma `apps/integrations/apps.py` (`ready()` rechaza sin llavero válido y deja pasar
  solo `integrations_generate_key`), `backend/tests/config/test_AC_PLT_03_missing_required_var.py` (`VALID_PROD_ENV`
  con un llavero sintético), `infra/docker-compose.yml` (las dos variables en `environment:`) y, si hace falta,
  `backend/tests/conftest.py` y `scripts/tests/test_smoke_stack_wiring.py`. Además: `clarifications.md` (Q-435) y el
  historial de ADR-0003. La constante del llavero sintético vive en `apps/integrations/keyring.py`.
- **Desvío aceptado (#173):** ~565 líneas contra ~200 de una M por el alcance ampliado de Q-435; prod rechaza el
  llavero de test desde `ready()`, no como system check.

### T-INT-07 — Matriz de permisos y catálogo de auditoría
- **AC:** AC-INT-11 (matriz), AC-INT-21 (matriz), AC-INT-23 (catálogo). RN-INT-08, RN-INT-17, RN-INT-25; RNF-INT-03.
  **Zona roja:** sí (permisos). **Depende:** T-INT-01. **DoR:** lista.
- **Archivos:** `domain/permissions.py` (`IntegrationsAction`, `INTEGRATIONS_ACTIONS` con `ActionSpec`, design §3.5),
  `domain/audit_events.py` (`IntegrationsAuditAction`, design §6.4), `services/audit.py::record_event` (patrón de
  SPEC-02), `backend/tests/integrations/domain/{test_permission_matrix,test_audit_catalog}.py`.
- **Cambios:** matriz deny-by-default; `api_key_scope=None` (Q-420); `test_connection` y `disconnect` son `WRITE`
  (Q-417 a), AC-INT-17).
- **Fuera:** `AUDIT_TRIGGERS` completo (cada servicio suma los suyos; T-INT-42 verifica la completitud).
- **Pruebas:** `test_AC_INT_11_operator_viewer_denied_integration_writes` y `test_AC_INT_21_links_and_cash_registers_matrix`
  (transcriben la tabla de `spec.sdd.md §4` 1.0.0 celda por celda, en `active` y `suspended`),
  `test_AC_INT_23_catalog_matches_rnf_int_03`, `test_RN_INT_08_actions_enum_equals_specs`.
- **Desvío aceptado (#175):** ~595 líneas contra ~200 de una M (385 de tests); `record_event` exige el `*_id` de la
  entidad en metadata (§6.4); `integration.provider_lookup` owner/admin READ según design §3.5; `services/__init__.py`
  nuevo.

### T-INT-08 — Máquinas de estado, nombres y claves externas
- **AC:** AC-INT-25 (decisión), AC-INT-28 (normalización), AC-INT-43 (transiciones del vínculo). RN-INT-18; Q-408,
  Q-413 a), Q-426, Q-429. **Zona roja:** sí (ciclo de vida). **Depende:** T-INT-01. **DoR:** lista.
- **Archivos:** `domain/lifecycle.py` (`decide_integration_event`, `decide_link_event`, `decide_cash_register_event`),
  `domain/names.py::normalize_name`, `domain/external_keys.py` (`store_key`, `pos_key`), tests en
  `backend/tests/integrations/domain/{test_lifecycle,test_names,test_external_keys}.py`.
- **Cambios:** tablas de `spec.sdd.md §10`; cada inválida → `InvalidTransition(entity, status, event)`; claves
  `"hub" + sha256(...)[:32]` estables (design §4.6). Sin Django.
- **Pruebas:** `test_AC_INT_25_invalid_integration_transitions` (parametrizado por cada inválida de §10),
  `test_AC_INT_43_link_reactivate_active_is_invalid`, `test_AC_INT_28_normalize_trims_and_lowercases`,
  `test_RN_INT_12_pos_key_stable_and_opaque`, `test_RN_INT_23_store_key_stable_and_opaque`.
- **Desvío aceptado (#176):** ~479 líneas contra ~200 de una M (≈290 de tests); `CredentialsRequired` y dos eventos
  de reactivación (spec §10, design §6.2/§4.3); `normalize_name` conserva mayúsculas y `name_key` usa `lower()`
  (coincide con `Lower(name)` de la BD).

### T-INT-09 — Decisión de la prueba de conexión (`decide_save` / `decide_manual_test`)
- **AC:** AC-INT-13, AC-INT-31, AC-INT-36, AC-INT-37, AC-INT-42, AC-INT-45 (decisión). RN-INT-10, 19, 21, 22; Q-406,
  Q-407, Q-423, Q-425, Q-427, Q-430 a). **Zona roja:** sí. **Depende:** T-INT-01. **DoR:** lista.
- **Archivos:** `domain/connection.py` (`Outcome` = `Connected | AuthInvalid | Unreachable | Raised`, `Save`, `Reject`,
  `Apply`, `decide_save`, `decide_manual_test`), `domain/errors.py` (reasons cerrados de design §6.2), tests en
  `backend/tests/integrations/domain/{test_decide_save,test_decide_manual_test}.py` (dos archivos, `C-14`).
- **Cambios:** tabla de design §4.2 completa, incluida `account_unconfirmed`. Los `Outcome` son tipos propios del
  dominio: la traducción desde `ConnectionStatus` y los errores del motor es de T-INT-24/T-INT-28.
- **Pruebas:** un test por fila de §4.2 en cada función, nombrados por su AC: `test_AC_INT_31_*` (rechazos y guardado
  al crear), `test_AC_INT_37_other_account_on_replace_rejects`, `test_AC_INT_42_other_account_on_reactivate_rejects`,
  `test_AC_INT_36_connected_without_known_account_sets_it`, `test_AC_INT_45_unreachable_with_known_account_marks_unconfirmed`,
  `test_AC_INT_45_manual_other_account_keeps_unconfirmed`, `test_AC_INT_13_manual_outcomes` (parametrizado, Q-425).
- **Desvío aceptado (#177):** ~522 líneas contra ~300 de una L (≈320 de tests); `IntegrationConnectionStatus` movido
  a `domain/connection.py` (`models/integration.py` fuera de la ficha); motivos cerrados de §6.2 aún sin uso.

### T-INT-10 — Desactivar y reactivar una integración inactiva (servicio)
- **AC:** AC-INT-25 (servicio), AC-INT-28 (reactivar con el nombre ocupado), AC-INT-38 (desactivar no libera la
  cuenta). RN-INT-14, RN-INT-15, RN-INT-18; Q-408, Q-426. **Zona roja:** sí. **Depende:** T-INT-02, T-INT-07,
  T-INT-08. **DoR:** lista.
- **Archivos:** `services/integration_lifecycle.py` (`deactivate`, `reactivate` de una **inactiva con credenciales**),
  `selectors/integrations.py::get_integration(ctx, id)`, `apps/integrations/errors.py`,
  `backend/tests/integrations/services/test_lifecycle_deactivate_reactivate.py`.
- **Cambios:** `atomic` → `ensure_writable` → `select_for_update(no_key=True)` → `decide_integration_event` →
  escritura; nombre ocupado → `taken` traduciendo el `IntegrityError` (sin `full_clean`, Q-229); desactivar no toca
  credenciales, vínculos ni Cajas; `transition.rejected` fuera del `atomic`. Reactivar una **desconectada sin juego
  nuevo** se rechaza sin cambios como `validation_error` con `credentials`: `required` (design §6.1, la API lo
  devuelve como `400` en T-INT-33). Reactivar una desconectada **con** juego nuevo llama al motor y es de T-INT-34.
- **Fuera:** API (T-INT-33), desconectar (T-INT-11), reactivar con juego nuevo (T-INT-34).
- **Pruebas:** `test_AC_INT_25_reactivate_active_is_rejected_and_audited`, `test_AC_INT_25_deactivate_inactive_is_rejected`,
  `test_AC_INT_28_reactivate_with_taken_name_is_rejected`, `test_AC_INT_38_deactivated_keeps_account_reserved`,
  `test_AC_INT_33_reactivate_disconnected_without_set_requires_credentials`, `test_RN_INT_15_suspended_organization_rejects`.

### T-INT-11 — `PendingChargesPort` y desconectar (servicio)
- **AC:** AC-INT-25 (desconectar una desconectada), AC-INT-33 (desconectar), AC-INT-38 (desconectar libera la cuenta).
  RN-INT-24; Q-408, Q-425, Q-427. **Zona roja:** sí (credenciales, cobros `pending`). **Depende:** T-INT-04, T-INT-10.
  **DoR:** lista.
- **Archivos:** `services/ports.py` (`PendingChargesPort`, `NoChargesModule`), `services/integration_lifecycle.py`
  (`disconnect`), `apps/integrations/checks.py` (falla si `apps.charges` está instalada sin puerto propio),
  `config/settings/base.py` (`INTEGRATIONS_PENDING_CHARGES_PORT`), `backend/tests/integrations/services/test_disconnect.py`.
- **Cambios:** design §4.5 "Desconectar": `FOR UPDATE`, `bounded_lock_wait()`, puerto, `DELETE` del juego, campos de
  conexión a `unverified`, `account_id` conservado, `integration.disconnected`.
- **Fuera:** lock del cobro nuevo (T-INT-35), API (T-INT-33).
- **Pruebas:** `test_AC_INT_33_disconnect_deletes_set_keeps_account_and_links` (Cajas y vínculos sin cambios),
  `test_AC_INT_33_disconnect_with_pending_charges_is_rejected` (puerto de test que devuelve `True`),
  `test_AC_INT_25_disconnect_disconnected_is_rejected`, `test_AC_INT_38_disconnected_frees_account`,
  `test_RN_INT_24_port_check_fails_without_charges_port`.

### T-INT-12 — Búsqueda por identificador de webhooks para SPEC-07
- **AC:** AC-INT-41 (búsqueda). RN-INT-27; RF-INT-14. **Zona roja:** sí (lectura antes del tenant).
  **Depende:** T-INT-01. **DoR:** lista.
- **Archivos:** `selectors/webhook_routing.py::find_by_webhook_route_key(key) -> RoutedIntegration | None`,
  `models/integration.py` (scope `by_webhook_route_key`), `tests/architecture/allowlists.py` (`MODEL_SCOPES`,
  `RESTRICTED_SCOPES` y su entrada, con motivo y `count`), `backend/tests/integrations/test_webhook_routing.py`.
- **Cambios:** design §5.2: una fila por igualdad, solo `organization_id` e `integration_id`; el valor nunca se loguea.
- **Pruebas:** `test_AC_INT_41_lookup_finds_integration_by_key`, `test_AC_INT_41_unknown_key_returns_none`,
  `test_RN_INT_27_scope_only_allowed_in_webhook_routing` (test de arquitectura existente en verde).
- **Desvío aceptado (dueño, 2026-12-03):** la ficha suma `backend/tests/architecture/test_restricted_scopes.py`. Dos
  tests de SPEC-02 daban por hecho que `Invitation.for_session_accept` era el único scope restringido; se filtran
  por ese scope, sin perder garantías (el nuevo lo cubre `test_RN_INT_27_scope_only_allowed_in_webhook_routing`).

### T-INT-13 — Regenerar el identificador de webhooks (primera ruta del módulo)
- **AC:** AC-INT-10 (regenerar), AC-INT-11 (regenerar), AC-INT-12, AC-INT-17 (regenerar), AC-INT-22, AC-INT-41
  (regenerar). RN-INT-16, RN-INT-27. **Zona roja:** sí (contrato, permisos). **Depende:** T-INT-07, T-INT-10,
  T-INT-12. **DoR:** lista.
- **Archivos:** `services/webhook_key.py::regenerate_webhook_key`, `api/urls.py`, `api/base.py` (viewset de
  integración sobre `TenantViewSet` de SPEC-02), `api/integration_actions.py`, `config/urls.py`,
  `backend/tests/cross_tenant/cases/integrations.py`, `backend/tests/integrations/api/{test_webhook_key_regenerate,
  test_AC_INT_22_no_oauth_routes}.py`, `specs/_contracts/openapi.yaml`, `frontend/src/types/api.d.ts`, `API_VERSION`.
- **Cambios:** `POST /api/integrations/{id}/webhook-key/regenerate/` → `200 {webhook_route_key}`; el anterior deja de
  servir en la misma transacción; `integration.webhook_key_regenerated` sin valores; ruta montada con `as_view`
  (Ajustes). Test de rutas: ninguna ruta de autorización ni de callback OAuth.
- **Fuera:** mostrar el identificador en el detalle (T-INT-22), UI (T-INT-47).
- **Pruebas:** `test_AC_INT_41_regenerate_invalidates_previous_key`, `test_AC_INT_41_keys_never_in_logs`,
  `test_AC_INT_41_operator_gets_403`, `test_AC_INT_10_regenerate_other_org_404`, `test_AC_INT_12_superuser_without_membership_404`,
  `test_AC_INT_17_suspended_rejects_regenerate`, `test_AC_INT_22_no_oauth_routes`.
- **Desvío aceptado (dueño, 2026-12-03):** la ficha suma los 13 tests de SPEC-01/02 que comparaban
  `info.version` con el literal `"0.19.0"` (`backend/tests/identity/api/` ×5 y `backend/tests/tenancy/api/` ×8):
  ahora comparan con la constante `API_VERSION` de `apps.common.api.schema`, así las tareas que suben la versión no
  los vuelven a tocar. También suma los `__init__.py` de `apps/integrations/api/` y `tests/integrations/api/`.

### T-INT-14 — Re-cifrado por organización (servicio)
- **AC:** AC-INT-44 (re-cifrado). RNF-INT-02; RF-INT-15; ADR-0003 §5. **Zona roja:** sí (cifrado, `unscoped`).
  **Depende:** T-INT-06, T-INT-07. **DoR:** lista.
- **Archivos:** `services/reencrypt.py` (enumera organizaciones con `unscoped(PLATFORM_COMMAND)`, procesa cada una con
  `tenant_scope(system_context(...))`), `tests/architecture/allowlists.py` (`UNSCOPED_ALLOWLIST` y `system_context`),
  `backend/tests/integrations/services/test_reencrypt.py`.
- **Cambios:** ADR-0003 §5.3: transacción corta por juego, lock, re-chequeo de `key_id` bajo lock, una sola `UPDATE` de
  `ciphertext` + `key_id` + `reencrypted_at`; `credentials_updated_at` sin cambio; un juego que no descifra no se
  escribe, se cuenta y se loguea `integrations.reencrypt_failed`; `integration.credentials_reencrypted` por
  organización (actor operador); log `integrations.reencrypt_batch`.
- **Fuera:** CLI y `--check` (T-INT-15).
- **Pruebas:** `test_AC_INT_44_reencrypt_moves_all_sets_to_active_key` (A y B), `test_AC_INT_44_content_and_updated_at_unchanged`,
  `test_AC_INT_44_one_event_per_organization_without_values`, `test_AC_INT_44_undecryptable_set_is_skipped_and_counted`,
  `test_AC_INT_44_already_active_set_is_skipped_under_lock`, `test_AC_INT_44_sets_readable_after_removing_old_key`.

### T-INT-15 — Comando `integrations_reencrypt_credentials` y `--check`
- **AC:** AC-INT-44 (comando y `--check`). RF-INT-15; ADR-0003 §5.3–§5.4. **Zona roja:** sí. **Depende:** T-INT-14.
  **DoR:** lista.
- **Archivos:** `management/commands/integrations_reencrypt_credentials.py` (`--operator`, `--batch-size`,
  `--dry-run`, `--check`; operador validado como los comandos de SPEC-02),
  `backend/tests/integrations/commands/test_reencrypt_command.py`.
- **Pruebas:** `test_AC_INT_44_check_reports_remaining_and_fails_while_old_key_used`,
  `test_AC_INT_44_check_passes_when_done`, `test_AC_INT_44_exit_code_nonzero_on_failed_set`,
  `test_RF_INT_15_dry_run_writes_nothing`, `test_RF_INT_15_operator_outside_allowlist_is_rejected`.

### T-INT-16 — Vínculos: listar y ver
- **AC:** AC-INT-20 (vínculos de B), AC-INT-21 (leer), AC-INT-34 (listado). RN-INT-09, RN-INT-25. **Zona roja:** sí.
  **Depende:** T-INT-03, T-INT-07, T-INT-13. **DoR:** lista.
- **Archivos:** `selectors/branch_links.py`, `api/branch_links.py`, `api/serializers/branch_links.py`, `api/urls.py`,
  `backend/tests/cross_tenant/cases/branch_links.py`, `backend/tests/integrations/api/test_branch_links_read.py`, contrato.
- **Cambios:** `GET /api/branch-links/` (filtros `branch_id`, `integration_id`, `is_active`; filtro de otra
  organización → `404`) y `GET /api/branch-links/{id}/`; representación de design §6.5 con `allowed_actions`.
- **Pruebas:** `test_AC_INT_20_link_of_other_org_404`, `test_AC_INT_20_list_excludes_other_org`,
  `test_AC_INT_21_operator_and_viewer_can_read_links`, `test_AC_INT_34_list_returns_org_links`.
- **Desvío aceptado (dueño, 2026-12-03):** la ficha suma `backend/tests/cross_tenant/cases/integrations.py` y
  `cases/tenancy.py`: los seeds corren en orden de módulo, el de vínculos va antes y crea su propia `Branch` e
  integración, así que `_integration_url` y `_branch_url` eligen sus filas por el nombre de su seed en vez de un
  `.get()` sobre todas. También suma `apps/integrations/api/serializers/__init__.py` y `apps/common/api/schema.py`
  (`API_VERSION` 0.21.0).

### T-INT-17 — Vínculos: desactivar y reactivar
- **AC:** AC-INT-17 (vínculo), AC-INT-20 (escrituras de B), AC-INT-21 (desactivar), AC-INT-34 (desactivar), AC-INT-43
  (reactivar), AC-INT-46 (reactivar con integración o `Branch` inactiva). RN-INT-14, RN-INT-18, RN-INT-23; Q-429,
  Q-431 b). **Zona roja:** sí. **Depende:** T-INT-08, T-INT-16. **DoR:** lista.
- **Archivos:** `services/branch_links.py` (`deactivate_link`, `reactivate_link`), `api/branch_links.py`, `api/urls.py`,
  `backend/tests/cross_tenant/cases/branch_links.py`, `backend/tests/integrations/api/test_branch_links_lifecycle.py`, contrato.
- **Cambios:** `POST /api/branch-links/{id}/deactivate/` y `/reactivate/` (design §4.6 "Reactivar un vínculo"): sin
  llamar al proveedor, sin tocar el estado de las Cajas; `branch_link.deactivated` / `.reactivated`.
- **Pruebas:** `test_AC_INT_34_deactivate_link_emits_event`, `test_AC_INT_43_reactivate_returns_same_link_and_store_ref`,
  `test_AC_INT_43_reactivate_active_is_invalid_and_audited`, `test_AC_INT_46_reactivate_link_with_inactive_integration_or_branch`,
  `test_AC_INT_21_operator_cannot_deactivate_link`, `test_AC_INT_20_deactivate_other_org_link_404`,
  `test_AC_INT_17_suspended_rejects_link_writes`.
- **Desvío aceptado (dueño, 2026-12-04):** la ficha suma `apps/common/api/schema.py` (`API_VERSION` 0.22.0), como
  cada tarea con rutas nuevas, y `backend/tests/identity/test_AC_IDA_32_no_endpoints.py` (SPEC-01): la excepción de
  `branches` pasa a una lista de recursos cuyo estado no es el de un usuario (`branches`, `branch-links`,
  `cash-registers`, `integrations`), leída del primer segmento de la ruta cruda; bajo ellos solo se permiten
  `deactivate` y `reactivate`. AC-IDA-32 no cambia: sigue sin haber rutas de alta ni de baja de usuarios.

### T-INT-18 — Cajas: listar, ver y "Caja utilizable"
- **AC:** AC-INT-17 (leer Cajas con la organización suspendida), AC-INT-18 (Caja), AC-INT-20 (Cajas de B), AC-INT-21
  (leer), AC-INT-40 (selector). RN-INT-14, RN-INT-26; RF-INT-11. **Zona roja:** sí. **Depende:** T-INT-04, T-INT-16.
  **DoR:** lista.
- **Archivos:** `selectors/cash_registers.py`, `selectors/usability.py::get_usable_cash_register` (+
  `CashRegisterNotUsable`), `api/cash_registers.py`, `api/serializers/cash_registers.py` (`is_usable` del backend),
  `api/urls.py`, `backend/tests/cross_tenant/cases/cash_registers.py`,
  `backend/tests/integrations/{api/test_cash_registers_read,services/test_cash_register_usability}.py`, contrato.
- **Cambios:** `GET /api/cash-registers/` (filtros) y `GET /api/cash-registers/{id}/`; selector con las condiciones de
  RN-INT-26 para la Caja más integración `active` (Ajustes, AC-INT-46).
- **Pruebas:** `test_AC_INT_18_inactive_cash_register_not_usable`, `test_AC_INT_18_cash_register_of_inactive_branch_not_usable`,
  `test_AC_INT_18_cash_register_of_inactive_link_not_usable`, `test_AC_INT_40_link_deactivated_cash_register_stays_active_not_usable`,
  `test_AC_INT_20_cash_register_of_other_org_404`, `test_AC_INT_21_viewer_can_read_cash_registers`,
  `test_AC_INT_17_suspended_owner_reads_cash_registers`.
- **Desvío aceptado (de rutina):** la ficha suma `apps/common/api/schema.py` (`API_VERSION` 0.23.0), como cada
  tarea con rutas nuevas (T-INT-16, T-INT-17).

### T-INT-19 — Cajas: editar, desactivar y reactivar
- **AC:** AC-INT-17 (Cajas), AC-INT-20 (escrituras de B), AC-INT-21 (escrituras), AC-INT-46 (reactivar Caja).
  RN-INT-18, RN-INT-25; Q-413 a). **Zona roja:** sí. **Depende:** T-INT-08, T-INT-18. **DoR:** lista.
- **Archivos:** `services/cash_registers.py` (`update_cash_register`, `deactivate`, `reactivate`),
  `api/cash_registers.py`, `api/urls.py`, `backend/tests/cross_tenant/cases/cash_registers.py`,
  `backend/tests/integrations/api/test_cash_registers_lifecycle.py`, contrato.
- **Cambios:** `PATCH /api/cash-registers/{id}/` (`{name}`; renombrar no cambia el POS, design §4.6),
  `POST …/deactivate/` y `/reactivate/` (nombre ocupado → `400 taken`); eventos `cash_register.updated`,
  `.deactivated`, `.reactivated`.
- **Pruebas:** `test_AC_INT_46_reactivate_cash_register_with_inactive_branch_stays_not_usable`,
  `test_AC_INT_21_operator_cannot_edit_or_deactivate_cash_register`, `test_AC_INT_20_patch_other_org_cash_register_404`,
  `test_AC_INT_17_suspended_rejects_cash_register_writes`, `test_Q_413_reactivate_with_taken_name`,
  `test_RN_INT_18_cash_register_invalid_transitions_audited`.
- **Desvío aceptado (dueño, 2026-12-04):** la ficha suma `apps/common/api/schema.py` (`API_VERSION`
  0.24.0), como cada tarea con rutas nuevas, y `backend/tests/integrations/api/test_cash_registers_read.py`:
  `test_RN_INT_25_no_write_route_yet` deja de exigir `405` para `PATCH` del detalle (ahora existe) y lo sigue exigiendo
  para `POST`, `PUT` y `DELETE` en la lista y el detalle y para `PATCH` de la lista. Decisiones: `PATCH` toma solo
  `name` (otra clave → `400 unknown_field`, como `Branch`); una edición sin cambios no escribe ni audita;
  `cash_register.updated` lleva `changed_fields` (nombres, como `integration.updated`); `PATCH` sobre un nombre ocupado
  → `409 conflict` (design §6.1) y reactivar → `400 validation_error` `name: taken`, sin auditar, con el criterio de
  `Branch` (la constraint decide en un savepoint); la Caja se bloquea `FOR UPDATE` como el vínculo. `allowed_actions`
  (seguimiento de T-INT-18): se deja `update` en los dos estados, porque spec §10 solo restringe la actividad y
  design §6.1 no limita el `PATCH` a las activas.

### T-INT-20 — Validación contra el esquema del adaptador
- **AC:** AC-INT-05 (dominio). RN-INT-07; design §7 (límites). **Zona roja:** sí. **Depende:** T-INT-01, T-ENG-09
  (`FieldSpec`/`FieldSchema`, RF-ENG-06).
- **Archivos:** `domain/field_validation.py::validate_section(specs, values)`,
  `backend/tests/integrations/domain/test_field_validation.py`.
- **Cambios:** requerido, tipo, `pattern` con `fullmatch` después del corte de largo, `max_length` (≤ 2048), `choices`,
  campo desconocido (`unknown_field`), ≤ 32 campos por sección, 16 KiB totales (`too_large`); mensajes fijos que nombran
  el campo, nunca el valor. Tipo `decimal` (se lee como `Decimal`, nunca `float`, con a lo sumo `decimal_places`
  decimales) y `min_value`/`max_value` en `integer` y `decimal` (design §3.6) (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_05_missing_required_secret_names_field`, `test_AC_INT_05_bad_format_names_field`,
  `test_RN_INT_07_messages_never_contain_value`, `test_RN_INT_07_limits` (parametrizado; incluye `decimal`,
  `decimal_places` y `min_value`/`max_value`).

### T-INT-21 — Catálogo de providers y *feature flags* por provider
- **AC:** AC-INT-11 (catálogo), AC-INT-26, AC-INT-27. RN-INT-02; RF-INT-01; RNF-INT-07. **Zona roja:** sí.
  **Depende:** T-INT-13, T-INT-20, T-ENG-16 (registry cargado y flag `INTEGRATIONS_PROVIDER_FAKE`), T-ENG-17
  (`FakeAdapter`); usa `capabilities`, `field_schema`, `display_name` y `environments` como atributos de clase.
- **Archivos:** `selectors/catalog.py` (`list_enabled_providers`, `enabled_provider`), `api/providers.py`,
  `api/serializers/catalog.py`, `api/urls.py`, `apps/integrations/checks.py` (solo `fake` en `prod`),
  `backend/tests/cross_tenant/cases/integrations.py`, `backend/tests/integrations/api/test_catalog.py`, contrato. El flag
  `INTEGRATIONS_PROVIDER_FAKE` lo agrega T-ENG-16 y la falta del flag de un provider registrado la detecta el loader
  del motor (AC-ENG-29); el Fake se registra en los tests con `backend/tests/fakes/engine.py::registry_override`
  (T-ENG-14) (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_27_catalog_lists_fake_with_declared_fields`, `test_AC_INT_26_flag_off_hides_provider`,
  `test_AC_INT_11_operator_viewer_get_403_on_catalog`, `test_RNF_INT_07_prod_check_rejects_fake`. "Provider sin flag"
  no se prueba acá: lo cubre `test_AC_ENG_29_adapter_without_flag_fails_start` (T-ENG-16) (alineado al diseño de SPEC-03, 2026-12-04).

### T-INT-22 — Listado y detalle por rol
- **AC:** AC-INT-06, AC-INT-10 (GET), AC-INT-12 (lecturas), AC-INT-17 (leer suspendida), AC-INT-30, AC-INT-41
  (detalle). RN-INT-04, RN-INT-20; RF-INT-03. **Zona roja:** sí (representación con credenciales).
  **Depende:** T-INT-21, T-ENG-16 (`capabilities[]` y `provider_available` por `get_registry().get()`; un código no
  registrado lanza `ProviderNotRegistered`, Q-422) (alineado al diseño de SPEC-03, 2026-12-04).
- **Archivos:** `selectors/integrations.py` (listado con `?status`), `api/integrations.py`, `api/representation.py`
  (resumen o `management` según `integration.read_detail`, design §6.5), `api/serializers/integrations.py`,
  `apps/common/api/schema.py` (`ENUM_NAME_OVERRIDES`), `backend/tests/cross_tenant/cases/integrations.py`,
  `backend/tests/integrations/api/{test_integrations_read,test_representation_by_role}.py`, contrato.
- **Pruebas:** `test_AC_INT_06_owner_sees_configured_and_date_never_secret`, `test_AC_INT_06_public_fields_and_account_full`,
  `test_AC_INT_30_operator_viewer_get_summary_without_management`, `test_AC_INT_41_detail_has_key_summary_does_not`,
  `test_AC_INT_10_get_other_org_404_and_list_excludes`, `test_AC_INT_12_superuser_without_membership_404`,
  `test_AC_INT_17_suspended_owner_reads_integrations`.

### T-INT-23 — `GET /api/integrations/{id}/capabilities/`
- **AC:** AC-INT-10 (capacidades), AC-INT-15, AC-INT-30 (capacidades). RN-INT-11; RF-INT-07. **Zona roja:** sí
  (contrato). **Depende:** T-INT-22.
- **Archivos:** `api/integrations.py`, `selectors/catalog.py::capabilities_of`,
  `backend/tests/cross_tenant/cases/integrations.py`, `backend/tests/integrations/api/test_capabilities.py`, contrato.
- **Pruebas:** `test_AC_INT_15_capabilities_equal_adapter_declaration`, `test_AC_INT_30_viewer_gets_capabilities_200`,
  `test_AC_INT_10_capabilities_other_org_404`.

### T-INT-24 — Servicio de alta y escritura del juego (`writes.py`)
- **AC:** AC-INT-01, AC-INT-03, AC-INT-04 (validación), AC-INT-05, AC-INT-28, AC-INT-29, AC-INT-31 (alta), AC-INT-38
  (alta). RN-INT-01…04, 07, 16, 19, 22; RF-INT-02. **Zona roja:** sí (credenciales, cuenta entre organizaciones).
  **Depende:** T-INT-06, T-INT-09, T-INT-20, T-INT-21, T-ENG-11 (`test_connection()`/`ConnectionStatus`, errores con
  `reason`, adaptador construido con un `IntegrationContext` candidato), T-ENG-17 (Fake con conexión).
- **Archivos:** `services/create_integration.py`, `services/writes.py` (~90: cifrar y escribir el juego, aplicar el
  resultado, traducir `IntegrityError` por `constraint_name`), `apps/integrations/errors.py`,
  `backend/tests/integrations/services/{test_create_integration,test_create_account_reservation}.py`.
- **Cambios:** design §4.1 (prueba fuera de transacción; `atomic` + savepoint); logs `integrations.connection_test`.
  Crea en `services/writes.py` el helper compartido de validación de una sección: primero `validate_section`
  (campo por campo, `domain/field_validation.py`) y después, siempre, `validate_fields(section, values, *,
  environment)` del adaptador (de clase, sin red); cada `FieldIssue` → `validation_error` con código `invalid` en ese
  campo, y si hay alguno no se llama a `test_connection` (design §3.6). Lo usan el alta (esta tarea), el `PATCH`
  (`T-INT-30`), el reemplazo (`T-INT-31`), la reactivación con juego nuevo (`T-INT-34`) y el alta de vínculo
  (`T-INT-37`) (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_01_create_connected_sets_created_by_and_event`, `test_AC_INT_03_unregistered_provider_rejected`,
  `test_AC_INT_04_missing_or_bad_environment_rejected`, `test_AC_INT_05_invalid_fields_never_call_test_connection`,
  `test_AC_INT_28_same_name_conflict_and_other_org_ok`, `test_AC_INT_29_account_taken_elsewhere_rejected_without_details`,
  `test_AC_INT_31_create_outcomes` (parametrizado), `test_AC_INT_38_disconnect_frees_account_for_create`,
  `test_AC_INT_05_field_issue_from_validate_fields_never_calls_test_connection`.

### T-INT-25 — `POST /api/integrations/`
- **AC:** AC-INT-01 (API), AC-INT-02, AC-INT-11 (crear), AC-INT-17 (crear). RNF-INT-09. **Zona roja:** sí.
  **Depende:** T-INT-22, T-INT-24.
- **Archivos:** `api/integrations.py`, `api/serializers/integrations.py` (`credentials` `write_only`),
  `apps/common/api/problems.py` (`connection_test_failed`, `account_already_connected`),
  `backend/tests/cross_tenant/cases/integrations.py`, `backend/tests/integrations/api/test_create_integration_api.py`, contrato.
- **Pruebas:** `test_AC_INT_01_post_returns_201_with_connection_test`, `test_AC_INT_02_organization_id_in_body_is_unknown_field`,
  `test_AC_INT_11_operator_viewer_cannot_create`, `test_AC_INT_17_suspended_rejects_create`,
  `test_AC_INT_29_conflict_body_is_constant`.

### T-INT-26 — Resolución de credenciales (`resolve_integration_context`)
- **AC:** AC-INT-04 (contexto), AC-INT-16, AC-INT-17 (tarea de sistema), AC-INT-18 (sistema), AC-INT-44 (resolución).
  RN-INT-05, RN-INT-15; RF-INT-08. **Zona roja:** sí. **Depende:** T-INT-24, T-ENG-07 (`IntegrationContext`,
  `Credentials` con `repr` redactado, AC-ENG-05).
- **Archivos:** `services/resolve_context.py`, `selectors/credentials.py`, `backend/tests/integrations/services/test_resolve_context.py`.
- **Cambios:** design §4.8; `Credentials(values)` no es `Mapping`: se arma con los secretos descifrados **y** los
  campos no secretos de `public_fields` (toda la sección `credentials`); el contexto lleva `account_id` de la
  integración (alineado al diseño de SPEC-03, 2026-12-04); desconectada → `IntegrationWithoutCredentials`; `key_id` ausente → log
  `integrations.cipher_key_missing` (no pasa a `credenciales inválidas`); log `integrations.context_resolved`.
- **Pruebas:** `test_AC_INT_04_context_carries_environment`, `test_AC_INT_16_other_org_context_raises_and_decrypts_nothing`,
  `test_AC_INT_17_system_task_resolves_for_suspended_org`, `test_AC_INT_18_system_task_resolves_inactive_integration`,
  `test_AC_INT_44_resolves_with_old_and_new_key`, `test_RN_INT_05_copied_ciphertext_fails_aad`,
  `test_AC_INT_04_context_carries_account_id_and_public_credential_fields`.

### T-INT-27 — `provider_session` y `ProviderAuthError` en una operación real
- **AC:** AC-INT-32. RN-INT-21; RF-INT-13; Q-409. **Zona roja:** sí. **Depende:** T-INT-26, T-ENG-11
  (`ProviderAuthError`, `BaseAdapter(context)`), T-ENG-19 (operaciones reales del `FakeAdapter`, p. ej. `get_charge`).
- **Archivos:** `services/provider_gateway.py::provider_session` (sin `new_charge` todavía), `services/auth_failure.py::
  report_provider_auth_error`, `backend/tests/integrations/services/test_provider_session.py`.
- **Cambios:** design §4.7 pasos 1, 2, 4, 5, 6 (el 3 es T-INT-36); `TransactionManagementError` dentro de una
  transacción; solo aplica si el juego sigue en la versión leída; actor `SYSTEM`; log `integrations.provider_auth_failure`.
- **Pruebas:** `test_AC_INT_32_auth_error_marks_invalid_once_without_retry`, `test_AC_INT_32_success_does_not_change_status`,
  `test_RN_INT_21_stale_version_does_not_overwrite`, `test_RN_INT_05_session_inside_atomic_raises`.

### T-INT-28 — Servicio de prueba de conexión a pedido
- **AC:** AC-INT-13, AC-INT-14, AC-INT-36, AC-INT-45 (prueba). RN-INT-10, RN-INT-21; RF-INT-05; Q-419 a). **Zona roja:**
  sí. **Depende:** T-INT-09, T-INT-26, T-ENG-17 (`test_connection`, `world.operations` del `FakeAdapter` y guion
  `UNREACHABLE(timeout)`).
- **Archivos:** `services/test_connection.py`, `backend/tests/integrations/services/{test_manual_connection_test,
  test_manual_test_accounts}.py`.
- **Cambios:** design §4.4: versión del juego probada, resultado viejo descartado (`409 conflict`), estado escrito antes
  del `409` de cuenta (§4.2); evento solo si cambia el estado; logs `connection_test` y `connection_status_changed`.
- **Pruebas:** `test_AC_INT_13_outcomes_update_status_and_event` (parametrizado, incluye Q-425),
  `test_AC_INT_14_only_test_connection_invoked_and_no_mutation`, `test_AC_INT_36_unknown_account_then_connected_free`,
  `test_AC_INT_36_account_already_connected_persists_error`, `test_AC_INT_45_other_account_keeps_unconfirmed`,
  `test_AC_INT_45_same_account_confirms`, `test_RN_INT_10_stale_result_discarded`.

### T-INT-29 — `POST …/test-connection/` y throttle
- **AC:** AC-INT-10 (probar), AC-INT-11 (probar), AC-INT-13 (API), AC-INT-14 (timeout), AC-INT-17 (probar; Q-417 a)).
  RNF-INT-08. **Zona roja:** sí. **Depende:** T-INT-22, T-INT-28.
- **Archivos:** `api/integration_actions.py`, `api/throttling.py::ConnectionTestThrottle`, `config/settings/base.py`
  (`INTEGRATIONS_CONNECTION_TEST_RATE`), `apps/common/api/problems.py` (`account_mismatch`),
  `backend/tests/cross_tenant/cases/integrations.py`, `backend/tests/integrations/api/test_connection_test_api.py`, contrato.
- **Cambios:** design §6.3; verificar que el timeout del worker de gunicorn supera el presupuesto (si no, se reporta;
  su configuración vive fuera de `apps/` y es zona roja).
- **Pruebas:** `test_AC_INT_13_response_has_normalized_reason_only`, `test_AC_INT_14_hanging_fake_answers_within_timeout`
  (con el guion `UNREACHABLE(timeout)` del Fake o un stub propio, no un Fake que cuelga de verdad) (alineado al diseño de SPEC-03, 2026-12-04),
  `test_AC_INT_10_test_other_org_404`, `test_AC_INT_11_operator_cannot_test`, `test_AC_INT_17_suspended_rejects_test`,
  `test_RNF_INT_08_throttle_returns_429_with_retry_after`.

### T-INT-30 — `PATCH /api/integrations/{id}/` (datos no secretos)
- **AC:** AC-INT-10 (PATCH), AC-INT-11 (editar), AC-INT-17 (editar), AC-INT-31 (editar sin prueba). RN-INT-03 (Q-414 a)),
  RN-INT-07. **Zona roja:** sí. **Depende:** T-INT-20, T-INT-22 (el `field_schema.configuration` llega por
  T-ENG-09 y T-ENG-16 a través de ellas), T-INT-24 (helper de validación de `services/writes.py`).
- **Archivos:** `services/update_integration.py`, `api/integrations.py`, `backend/tests/integrations/api/test_update_integration.py`, contrato.
- **Cambios:** `{name?, configuration?}`; `environment` → `read_only`; `integration.updated` con `changed_fields` (nombres,
  nunca valores); nombre ocupado → `409 conflict`. `configuration` pasa por el helper de validación de `T-INT-24`
  (campo por campo y después `validate_fields`) (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_31_edit_configuration_never_calls_test_connection`, `test_AC_INT_10_patch_other_org_404`,
  `test_AC_INT_11_operator_cannot_patch`, `test_AC_INT_17_suspended_rejects_patch`, `test_Q_414_environment_is_read_only`,
  `test_AC_INT_31_edit_configuration_field_issue_from_validate_fields_rejected_without_test_connection`.

### T-INT-31 — Servicio de reemplazo de credenciales
- **AC:** AC-INT-09, AC-INT-31 (reemplazo), AC-INT-37, AC-INT-44 (reemplazo con la clave nueva), AC-INT-45 (reemplazo).
  RN-INT-06, RN-INT-19, RN-INT-22. **Zona roja:** sí. **Depende:** T-INT-24, T-INT-26.
- **Archivos:** `services/replace_credentials.py` (~200), `services/writes.py`,
  `backend/tests/integrations/services/{test_replace_credentials,test_replace_concurrency}.py`.
- **Cambios:** design §4.3 (pasos 1–5, reemplazo): una sola `UPDATE`, `version+1`, control de versión bajo lock. El
  juego nuevo pasa por el helper de validación de `T-INT-24` (campo por campo y después `validate_fields`) antes de
  `test_connection` (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_09_concurrent_resolution_sees_j1_or_j2_whole` (hilos, `transaction=True`),
  `test_AC_INT_31_replace_outcomes` (parametrizado), `test_AC_INT_37_other_account_keeps_j1`, `test_AC_INT_37_same_account_accepted`,
  `test_AC_INT_44_new_replace_sealed_with_active_key`, `test_AC_INT_45_unreachable_replace_marks_unconfirmed`,
  `test_RN_INT_06_two_admins_second_gets_conflict`,
  `test_AC_INT_31_replace_field_issue_from_validate_fields_keeps_j1_without_test_connection`.

### T-INT-32 — `PUT /api/integrations/{id}/credentials/`
- **AC:** AC-INT-10 (reemplazar), AC-INT-11 (reemplazar), AC-INT-17 (reemplazar). **Zona roja:** sí.
  **Depende:** T-INT-22, T-INT-31.
- **Archivos:** `api/integration_actions.py`, `api/urls.py`, `apps/common/api/problems.py` (si falta algún código),
  `backend/tests/cross_tenant/cases/integrations.py`, `backend/tests/integrations/api/test_replace_credentials_api.py`, contrato.
- **Pruebas:** `test_AC_INT_10_replace_other_org_404`, `test_AC_INT_11_operator_cannot_replace`,
  `test_AC_INT_17_suspended_rejects_replace`, `test_RN_INT_22_replace_disconnected_is_invalid_transition`.

### T-INT-33 — API del ciclo de vida (desactivar, reactivar, desconectar; sin `DELETE`)
- **AC:** AC-INT-10, AC-INT-11, AC-INT-17 (ciclo de vida), AC-INT-25 (API), AC-INT-33 (API, sin borrado físico).
  RF-INT-06. **Zona roja:** sí. **Depende:** T-INT-11, T-INT-22.
- **Archivos:** `api/integration_actions.py`, `api/urls.py`, `apps/common/api/problems.py` (`pending_charges`),
  representación con `management.disconnect_blocked_reason`, `backend/tests/cross_tenant/cases/integrations.py`,
  `backend/tests/integrations/api/test_lifecycle_api.py`, contrato.
- **Pruebas:** `test_AC_INT_25_reactivate_active_returns_invalid_transition`, `test_AC_INT_33_delete_is_405`,
  `test_AC_INT_33_disconnect_with_pending_returns_409`, `test_AC_INT_10_lifecycle_other_org_404`,
  `test_AC_INT_11_operator_cannot_change_lifecycle`, `test_AC_INT_17_suspended_rejects_lifecycle`.

### T-INT-34 — Reactivar una desconectada con un juego nuevo
- **AC:** AC-INT-28 (reactivar con el nombre ocupado), AC-INT-33 (reactivar), AC-INT-42, AC-INT-45 (reactivación).
  RN-INT-19, RN-INT-22, RN-INT-24; Q-427, Q-430 a). **Zona roja:** sí. **Depende:** T-INT-31, T-INT-33.
- **Archivos:** `services/integration_lifecycle.py::reactivate` (rama desconectada; reutiliza `writes.py`),
  `api/integration_actions.py` (`{credentials?}`), `backend/tests/integrations/services/test_reactivate_disconnected.py`.
- **Cambios:** el juego nuevo pasa por el helper de validación de `T-INT-24` (campo por campo y después
  `validate_fields`) antes de `test_connection` (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_33_reactivate_without_set_rejected`, `test_AC_INT_33_reactivate_same_account_active`,
  `test_AC_INT_42_other_account_stays_disconnected`, `test_AC_INT_42_account_taken_elsewhere_rejected_without_details`,
  `test_AC_INT_42_free_account_reserved_again`, `test_AC_INT_45_unreachable_reactivation_marks_unconfirmed`,
  `test_AC_INT_28_reactivate_disconnected_with_taken_name`,
  `test_AC_INT_33_reactivate_field_issue_from_validate_fields_never_calls_test_connection`.

### T-INT-35 — "Integración utilizable" y lock del cobro nuevo
- **AC:** AC-INT-18 (integración), AC-INT-36 (selector), AC-INT-45 (selector y lock). RN-INT-26; RF-INT-11; Q-422 a).
  **Zona roja:** sí (SQL crudo, aislamiento). **Depende:** T-INT-21, T-INT-31, T-ENG-16 (`Capability`; provider
  disponible por `get_registry().get()`, que lanza `ProviderNotRegistered` si no está registrado) (alineado al diseño de SPEC-03, 2026-12-04).
- **Archivos:** `selectors/usability.py::get_usable_integration` (+ `IntegrationNotUsable`), `selectors/locks.py::
  lock_integration_for_new_charge -> NewChargeLock`, `tests/architecture/allowlists.py` (`TENANT_QUERY_ALLOWLIST`,
  `count=1`), `backend/tests/integrations/services/{test_integration_usability,test_new_charge_lock}.py`.
- **Pruebas:** `test_AC_INT_18_inactive_integration_not_usable`, `test_AC_INT_36_unknown_account_not_usable`,
  `test_AC_INT_45_unconfirmed_not_usable_and_lock_rejects`, `test_RN_INT_24_disconnect_vs_new_charge_lock` (hilos),
  `test_Q_422_provider_flag_off_not_usable`, `test_RN_INT_26_other_org_not_found`.

### T-INT-36 — `provider_session` con `NewChargeLock`
- **AC:** AC-INT-45 (concurrencia). RN-INT-15, RN-INT-26. **Zona roja:** sí. **Depende:** T-INT-27, T-INT-35.
- **Archivos:** `services/provider_gateway.py` (paso 3 de design §4.7; `NEW_CHARGE_OPERATIONS`),
  `backend/tests/integrations/services/test_session_new_charge.py`.
- **Pruebas:** `test_AC_INT_45_replace_between_lock_and_call_fails_without_calls` (hilos, design §9),
  `test_AC_INT_45_existing_charge_operation_still_uses_current_set`, `test_RN_INT_26_create_charge_without_lock_is_type_error`,
  `test_RN_INT_26_version_changed_reason_credentials_changed`.

### T-INT-37 — Servicio de alta de vínculo (crear, importar, manual, sin referencia)
- **AC:** AC-INT-34 (alta), AC-INT-39, AC-INT-43 (alta duplicada), AC-INT-46 (vínculo). RN-INT-23; Q-424, Q-428,
  Q-431 b), Q-432 a). **Zona roja:** sí. **Depende:** T-INT-17, T-INT-20, T-INT-27, T-ENG-21 (`POS_MANAGEMENT`,
  `field_schema.branch_link`, `ensure_store(EnsureStore)`, `list_stores()`, `CapabilityNotSupported`).
- **Archivos:** `services/branch_links.py::create_branch_link` (total del archivo ~220), `apps/integrations/errors.py`,
  `domain/errors.py` (separa `ConnectionTestFailedReason` en dos enums: uno para la prueba de conexión y otro para el
  rechazo de una operación de vínculo, Caja o lista, que suma `too_many_resources` y `pos_store_mismatch`) (alineado al diseño de SPEC-03, 2026-12-04),
  `backend/tests/integrations/services/{test_create_branch_link,test_create_branch_link_activity}.py`.
- **Cambios:** design §4.6: chequeo de actividad, llamada al proveedor fuera de transacción, re-chequeo bajo lock en el
  orden fijo, savepoint. `list_stores()` devuelve `tuple`; si pasa el tope del adaptador,
  `ProviderValidationError(too_many_resources)`; `ProviderUnknown(existence_ambiguous)` de `ensure_store` → `503`
  (nada local) (alineado al diseño de SPEC-03, 2026-12-04). Los datos del vínculo (`branch_link`) pasan por el
  helper de validación de `T-INT-24` (campo por campo y después `validate_fields`) antes de llamar al proveedor (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_34_create_link_with_valid_data_and_event`, `test_AC_INT_34_missing_required_data_names_field`,
  `test_AC_INT_39_create_mode_calls_ensure_store`, `test_AC_INT_39_import_mode_uses_list_stores`,
  `test_AC_INT_39_import_ref_not_listed_rejected`, `test_AC_INT_39_without_pos_management_manual_or_none_no_calls`,
  `test_AC_INT_43_second_link_conflict`, `test_AC_INT_46_inactive_integration_or_branch_rejected_without_calls`,
  `test_AC_INT_46_deactivation_between_call_and_insert_rejected`,
  `test_AC_INT_34_field_issue_from_validate_fields_names_field_without_calls`,
  `test_AC_INT_39_manual_or_none_with_pos_management_rejected_without_calls` (Q-438 a)),
  `test_AC_INT_39_store_name_is_sent_without_unsupported_characters` (Q-437 a)).

### T-INT-38 — `POST /api/branch-links/` y `GET …/provider-stores/`
- **AC:** AC-INT-10 (Stores), AC-INT-11 (Stores), AC-INT-17 (crear vínculo), AC-INT-21 (crear vínculo), AC-INT-34 (de
  otra organización). **Zona roja:** sí. **Depende:** T-INT-22, T-INT-37.
- **Archivos:** `api/branch_links.py`, `api/integration_actions.py` (`provider-stores`), `services/provider_lookup.py`,
  `apps/common/api/problems.py` (`resource_inactive`, `capability_not_supported`, `provider_rejected`,
  `provider_unavailable`, `integration_without_credentials`; el `reason` de `provider_rejected` suma
  `too_many_resources` y `pos_store_mismatch`, y el `503 provider_unavailable` cubre además `existence_ambiguous`,
  `connection_failed`, `response_unreadable` e `invalid_provider_response` sin exponerlos, design §6.2
  (alineado al diseño de SPEC-03, 2026-12-04)), `backend/tests/cross_tenant/cases/{branch_links,
  integrations}.py`, `backend/tests/integrations/api/test_branch_links_create_api.py`, contrato.
- **Pruebas:** `test_AC_INT_34_branch_or_integration_of_other_org_404`, `test_AC_INT_21_operator_cannot_create_link`,
  `test_AC_INT_17_suspended_rejects_create_link`, `test_AC_INT_11_operator_cannot_list_stores`,
  `test_AC_INT_10_stores_of_other_org_404`, `test_RN_INT_23_stores_without_pos_management_409`.
- **Archivos sumados** (textos que la base no puede guardar, hallazgo de #261): `domain/field_validation.py`, `errors.py`,
  `services/{cash_registers,create_integration,update_integration}.py`, `api/integrations.py` y sus tests
  (`test_unstorable_text_api.py`, `test_field_validation.py`).
- **Q-444 a):** `api/throttling.py::ProviderLookupThrottle` y `INTEGRATIONS_PROVIDER_LOOKUP_RATE` (design §6.3), con test de
  `429` y `Retry-After` y de que no comparte contador con la prueba de conexión.

### T-INT-39 — Servicio de alta de Caja (crear, importar, manual)
- **AC:** AC-INT-19, AC-INT-35, AC-INT-40 (sin Caja nueva sobre un vínculo inactivo), AC-INT-46 (Caja). RN-INT-12;
  Q-411, Q-424, Q-431 b). **Zona roja:** sí. **Depende:** T-INT-19, T-INT-37, T-ENG-21 (`ensure_pos(EnsurePos)`,
  `list_pos(store_ref)`).
- **Archivos:** `services/cash_registers.py::create_cash_register` (total del archivo ~230),
  `backend/tests/integrations/services/test_create_cash_register.py`.
- **Cambios:** modo importar con `list_pos(store_ref=<store_ref del vínculo>)` (devuelve `tuple`; no filtra en 04);
  `ensure_pos` con un POS existente de otro Store → `ProviderValidationError(pos_store_mismatch)`, que va al enum de
  rechazo de operación que separa T-INT-37 (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `test_AC_INT_19_create_with_active_link`, `test_AC_INT_19_without_or_inactive_link_rejected`,
  `test_AC_INT_35_create_mode_calls_ensure_pos`, `test_AC_INT_35_import_mode_uses_list_pos`,
  `test_AC_INT_35_manual_without_pos_management_no_calls`, `test_AC_INT_35_create_or_import_without_capability_409`,
  `test_AC_INT_40_no_new_cash_register_on_inactive_link`, `test_AC_INT_46_cash_register_on_inactive_integration_or_branch_rejected`,
  `test_AC_INT_35_manual_with_pos_management_rejected_without_calls` (Q-438 a)),
  `test_AC_INT_35_pos_name_is_sent_without_unsupported_characters` (Q-437 a)),
  `test_RN_INT_12_name_empty_once_clean_rejected_without_calls` (Q-441 a)),
  `test_RN_INT_12_link_without_store_never_calls_the_provider` (Q-442 a)).

### T-INT-40 — `POST /api/cash-registers/` y `GET /api/branch-links/{id}/provider-pos/`
- **AC:** AC-INT-11 (POS), AC-INT-17 (crear Caja), AC-INT-19 (de otra organización), AC-INT-21 (crear Caja). **Zona
  roja:** sí. **Depende:** T-INT-38, T-INT-39.
- **Archivos:** `api/cash_registers.py`, `api/branch_links.py` (`provider-pos`), `services/provider_lookup.py`,
  `apps/common/api/problems.py` (`branch_link_required`; `provider_rejected` con `too_many_resources` y
  `pos_store_mismatch`, y `503` ampliado como en T-INT-38 (alineado al diseño de SPEC-03, 2026-12-04)), `backend/tests/cross_tenant/cases/{cash_registers,
  branch_links}.py`, `backend/tests/integrations/api/test_cash_registers_create_api.py`, contrato. Sumados al
  implementar: `api/urls.py`, `api/throttling.py` (docstring), `api/serializers/{branch_links,cash_registers,
  provider_lookup}.py`, `apps/common/api/schema.py` (versión y `CashRegisterModeEnum`),
  `backend/tests/cross_tenant/cases/integrations.py` y `backend/tests/integrations/api/{test_provider_pos_api,
  test_cash_registers_read,test_unstorable_text_api}.py`.
- **Pruebas:** `test_AC_INT_19_branch_or_integration_of_other_org_404`, `test_AC_INT_21_operator_cannot_create_cash_register`,
  `test_AC_INT_17_suspended_rejects_create_cash_register`, `test_AC_INT_11_operator_cannot_list_pos`.
- **Q-444 a):** `provider-pos` usa `ProviderLookupThrottle` con la integración de su vínculo y comparte el contador con
  `provider-stores`.
- **Q-446 a):** `provider-pos` sobre un vínculo sin Store responde `200 []` sin llamar al proveedor
  (`test_Q_446_link_without_a_store_on_a_disconnected_integration_is_empty`, `test_Q_446_the_empty_answer_spends_quota`).

### T-INT-41 — Suite de secretos (RNF-INT-01)
- **AC:** AC-INT-07, AC-INT-08 (otros caminos). RN-INT-04; RNF-INT-01. **Zona roja:** sí. **Depende:** T-INT-25,
  T-INT-29, T-INT-32, T-INT-33.
- **Archivos:** `backend/tests/integrations/security/{test_no_secret_leaks,test_no_secret_in_links,test_no_secret_in_repr,test_no_secret_echo}.py` y
  sus apoyos (`conftest.py`, `leaks.py`, `scene.py`). Tests que exigían el nombre del campo:
  `backend/tests/integrations/api/{test_create_integration_api,test_replace_credentials_api,test_reactivate_disconnected_api}.py`
  y `backend/tests/integrations/services/test_create_integration.py`.
- **Cambios:** valor sintético conocido en crear, reemplazar, probar con `AUTH_INVALID`, resolver y desconectar; se
  busca en logs capturados (structlog), cuerpos de respuesta y de error, eventos del `RecordingSink`, `repr`/`str` de
  modelos, DTOs y excepciones; la fila de la BD no tiene el valor en claro.
- **Pruebas:** `test_AC_INT_07_secret_never_leaks` (parametrizado por camino), `test_AC_INT_08_no_plaintext_after_replace`.
- **Código que corrige (Q-443 a), design §6.2; lo encontró la suite):** `services/create_integration.py` (`_Body` muestra las
  credenciales en su `repr`), y el nombre de un campo desconocido y el `?status=` inválido, que el `400` repite:
  `api/{integrations,integration_actions,integration_lifecycle}.py`, `api/serializers/integrations.py`, `services/writes.py`
  (`domain/field_validation.py` no cambia: lo comparten la edición y los vínculos). `api/{branch_links,cash_registers}.py` y
  `services/{create_branch_link,update_integration}.py` solo pasan `name_unknown=True`: por defecto el nombre se calla.

### T-INT-42 — Completitud: cross-tenant, suspendida, auditoría y rutas
- **AC:** AC-INT-10, AC-INT-12, AC-INT-17, AC-INT-20, AC-INT-22, AC-INT-23, AC-INT-24. RNF-INT-03, RNF-INT-05.
  **Zona roja:** sí. **Depende:** T-INT-23, T-INT-30, T-INT-34, T-INT-36, T-INT-40, T-INT-41.
- **Archivos:** `backend/tests/cross_tenant/cases/{integrations,branch_links,cash_registers}.py` (huecos),
  `backend/tests/integrations/test_audit_triggers.py` (`AUDIT_TRIGGERS` parametrizado sobre `IntegrationsAuditAction`),
  `backend/tests/integrations/security/{test_no_secret_in_registers,test_no_secret_in_repr,scene}.py` (suite de secretos de
  T-INT-41, la parte de las Cajas; el primero es nuevo). Además: `backend/tests/cross_tenant/test_integrations_routes.py`
  (nuevo: las pruebas por ruta necesitan el arnés de esa suite), `backend/tests/integrations/security/leaks.py` (el adaptador
  espía anota también `ensure_pos` y `list_pos`) y `backend/tests/integrations/api/test_AC_INT_22_no_oauth_routes.py`.
- **Pruebas:** `test_AC_INT_24_every_route_has_case`, `test_AC_INT_23_every_action_has_trigger_without_secrets`,
  `test_AC_INT_17_every_write_rejected_when_suspended`, `test_AC_INT_12_every_route_404_without_membership`,
  `test_AC_INT_22_no_oauth_routes` (vuelve a correr sobre todas las rutas). Suite de secretos (AC-INT-07, RNF-INT-01), con
  el nombre `test_AC_INT_07_…`: el alta de Caja (`POST /api/cash-registers/`) y `GET /api/branch-links/{id}/provider-pos/`
  no muestran las credenciales, ni en el camino feliz ni con un error del adaptador que las cita, y tampoco el log
  `integrations.cash_register_not_saved`; un valor en un campo equivocado del alta de Caja no se repite.

### T-INT-43 — Frontend: lista de integraciones y entrada de Configuración
- **AC:** — (RF-INT-03, spec §14). **Zona roja:** no. **Depende:** T-INT-22 y `T-TEN-41` (SPEC-02), por **Q-434
  a)** (decidida por el dueño el 2026-11-27): el detalle de la organización activa suma `integration_provider.list` a
  `allowed_actions`. Se mergea después de `T-TEN-41`.
- **Archivos:** `frontend/src/app/(dashboard)/configuracion/integraciones/page.tsx`,
  `frontend/src/modules/integrations/components/{IntegrationsScreen,IntegrationCard,ConnectionStatusChip}.tsx`,
  `frontend/src/modules/integrations/hooks/useIntegrations.ts`, `frontend/src/modules/settings/settings-sections.ts`
  (`href` y `requires: "integration_provider.list"` de "Integraciones"; el tipo de `requires` ya la admite, `T-TEN-41`),
  tests `*.test.tsx`. Desvíos: ver "De T-INT-43" en "Seguimientos técnicos".
- **Cambios:** design §3.9: tarjetas, filtro activas/inactivas/desconectadas, vacío "Todavía no conectaste ningún
  proveedor", `PageSkeleton`, error con "Reintentar", "sin permiso", suspendida; query keys `['org', orgId, 'integrations', …]`.
- **Pruebas:** `IntegrationsScreen.test.tsx` (vacío, error, lista, sin permiso), `settings-sections.test.ts` (sección
  oculta sin `integration_provider.list`, Q-434 a)).

### T-INT-44 — Frontend: `SchemaFields` y `schema-to-zod`
- **AC:** — (RF-INT-01, RN-INT-07). **Zona roja:** sí (campos secretos). **Depende:** T-INT-21.
- **Archivos:** `frontend/src/modules/integrations/lib/schema-to-zod.ts`, `frontend/src/modules/integrations/components/SchemaFields.tsx`, tests.
- **Cambios:** `FieldSpec[]` → zod (requerido, `pattern`, `max_length`, `choices`; tipo `decimal` como string con
  `decimal_places` y `min`/`max` para `integer` y `decimal` (alineado al diseño de SPEC-03, 2026-12-04)); campos `secret` con
  `type="password"`, `autoComplete="new-password"`, sin valor inicial.
- **Pruebas:** `schema-to-zod.test.ts`, `SchemaFields.test.tsx` (secreto sin valor inicial; error que nombra el campo).

### T-INT-45 — Frontend: alta de integración
- **AC:** — (RF-INT-02, spec §14 "Alta"). **Zona roja:** sí (credenciales en el navegador). **Depende:** T-INT-25,
  T-INT-43, T-INT-44, T-TEN-41 (Q-447 a)).
- **Archivos:** `frontend/src/modules/integrations/components/CreateIntegrationDialog.tsx`,
  `frontend/src/modules/integrations/hooks/{useProviderCatalog,useIntegrationMutations}.ts`, tests. Desvíos: ver "De
  T-INT-45" en "Seguimientos técnicos".
- **Cambios:** pasos proveedor → nombre + ambiente → `SchemaFields`; resultado de la prueba con texto accionable;
  `account_already_connected` sin decir dónde; mutación con `gcTime: 0` y `reset()` en `onSettled`; `reset()` del
  formulario al cerrar. El botón de alta se muestra solo con `integration.create` en el `allowed_actions`
  de la organización activa (`T-TEN-41`, Q-447 a)), nunca por rol ni por un permiso de lectura: suspendida no lo trae.
- **Pruebas:** `CreateIntegrationDialog.test.tsx` (cada resultado; el secreto no queda en el `MutationCache`; sin
  `integration.create` no hay botón).

### T-INT-46 — Frontend: detalle y "Probar conexión"
- **AC:** — (RF-INT-03, RF-INT-05). **Zona roja:** sí (muestra `account_id`, configuración y los secretos como
  "Configurado"). **Depende:** T-INT-29, T-INT-43.
- **Archivos:** `frontend/src/app/(dashboard)/configuracion/integraciones/[id]/page.tsx`,
  `frontend/src/modules/integrations/components/{IntegrationDetailScreen,ConnectionTestButton}.tsx`,
  `frontend/src/modules/integrations/lib/connection-messages.ts`, `frontend/src/modules/integrations/hooks/useIntegration.ts`, tests.
  Desvíos: ver "De T-INT-46" en "Seguimientos técnicos".
- **Cambios:** datos no secretos y `account_id` completos; secretos como "Configurado · actualizado el …"; resultado en
  `Alert`; `429` con el aviso de esperar. `connection-messages.ts` cubre además `connection_failed`,
  `response_unreadable`, `invalid_provider_response`, `too_many_resources` y `pos_store_mismatch` (03 `design.md
  §11.4`; también los usan los diálogos de vínculo y Caja). Canal: los tres primeros llegan como `connection_reason`
  (respuesta `200` de `test-connection` y detalle), no por el `503 provider_unavailable`, que no expone el `reason`
  (design §6.2); `too_many_resources` y `pos_store_mismatch` llegan en el `reason` del `409 provider_rejected`
  (alineado al diseño de SPEC-03, 2026-12-04).
- **Pruebas:** `IntegrationDetailScreen.test.tsx` (nunca un valor secreto), `connection-messages.test.ts` (todo `reason`
  de design §6.2 tiene texto).

### T-INT-47 — Frontend: identificador de webhooks (Copiar, Regenerar)
- **AC:** — (RF-INT-14). **Zona roja:** sí (identificador de ruteo, Q-415). **Depende:** T-INT-13, T-INT-46.
- **Archivos:** `frontend/src/modules/integrations/components/WebhookKeyPanel.tsx`, test.
  Desvíos: ver "De T-INT-47" en "Seguimientos técnicos".
- **Pruebas:** `WebhookKeyPanel.test.tsx` (confirmación que avisa pegar la URL nueva; el valor no va a logs ni a la URL).

### T-INT-48 — Frontend: reemplazar credenciales y ciclo de vida
- **AC:** — (RF-INT-04, RF-INT-06). **Zona roja:** sí (credenciales). **Depende:** T-INT-32, T-INT-34, T-INT-44, T-INT-46.
- **Archivos:** `frontend/src/modules/integrations/components/{CredentialsDialog,IntegrationLifecycleDialogs}.tsx`, tests.
  Desvíos: ver "De T-INT-48" en "Seguimientos técnicos".
- **Cambios:** reemplazar o reactivar una desconectada con el mismo formulario; "Desconectar" deshabilitado con el
  motivo si `management.disconnect_blocked_reason`; acciones según `allowed_actions`.
- **Pruebas:** `CredentialsDialog.test.tsx` (sin precarga, `reset()`), `IntegrationLifecycleDialogs.test.tsx`.

### T-INT-49 — Frontend: detalle de sucursal con sus vínculos
- **AC:** — (RF-INT-10, spec §14 "Sucursales y cajas"). **Zona roja:** no. **Depende:** T-INT-17, T-INT-38, T-INT-44, T-TEN-41
  (Q-447 a)); prerrequisito de documentos (Q-220 alineada en 02 y `context/07`).
- **Archivos:** `frontend/src/app/(dashboard)/configuracion/sucursales/[id]/page.tsx`,
  `frontend/src/modules/integrations/components/{BranchDetailScreen,BranchLinksPanel,BranchLinkDialog}.tsx`,
  `frontend/src/modules/integrations/hooks/{useBranchLinks,useProviderLookups}.ts`,
  `frontend/src/modules/tenancy/components/BranchDetailLink.tsx` (nuevo) y `BranchesTable.tsx` (solo lo importa; ver
  C-14), `frontend/src/modules/settings/settings-sections.ts` ("Sucursales y cajas" → módulos `02` y `04`), tests.
  Desvíos: ver "De T-INT-49" en "Seguimientos técnicos".
- **Cambios:** el botón para crear el vínculo se muestra solo con `branch_link.create` en el `allowed_actions`
  de la organización activa (`T-TEN-41`, Q-447 a)), nunca por rol; las acciones de cada vínculo salen del suyo.
- **Pruebas:** `BranchLinkDialog.test.tsx` (modos según capacidades; `SchemaFields` de `branch_link`),
  `BranchLinksPanel.test.tsx` (lectura para operator/viewer; sin `branch_link.create` no hay botón).

### T-INT-50 — Frontend: Cajas de la sucursal
- **AC:** — (RF-INT-09, spec §14 "Sucursales y cajas"). **Zona roja:** no. **Depende:** T-INT-19, T-INT-40, T-INT-49,
  T-TEN-41 (Q-447 a)).
- **Archivos:** `frontend/src/modules/integrations/components/{CashRegistersTable,CashRegisterDialog}.tsx`,
  `frontend/src/modules/integrations/hooks/useCashRegisters.ts`, tests.
- **Cambios:** por vínculo activo; "crear en el proveedor" / "importar existente" (lista de `provider-pos`) / "ligar a
  mano"; `is_usable` del backend; el texto de `409 conflict` en `provider_ref` explica el caso del renombre. El botón para
  crear la Caja se muestra solo con `cash_register.create` en el `allowed_actions`
  de la organización activa (`T-TEN-41`, Q-447 a)), nunca por rol; las acciones de cada Caja salen del suyo.
- **Pruebas:** `CashRegisterDialog.test.tsx`, `CashRegistersTable.test.tsx` (sin `cash_register.create` no hay botón).
  Desvíos: ver "De T-INT-50" en "Seguimientos técnicos".

### T-INT-51 — Frontend: tarjetas de integraciones en Inicio
- **AC:** — (RF-INT-03, spec §14 "Inicio"). **Zona roja:** no. **Depende:** T-INT-22.
- **Archivos:** `frontend/src/modules/integrations/components/IntegrationStatusCards.tsx`,
  `frontend/src/app/(dashboard)/inicio/page.tsx`, test.
- **Cambios:** resumen de RN-INT-20 (estado de conexión + capacidades) para todos los roles; "último evento" lo suma SPEC-07.
  Las desconectadas no se muestran (Q-445 a)).
- **Pruebas:** `IntegrationStatusCards.test.tsx`.

### T-INT-52 — Humo E2E por HTTP con `FakeAdapter`
- **AC:** AC-INT-01 (humo), AC-INT-33 (humo), AC-INT-35 (humo). **Zona roja:** sí (`scripts/**`). **Depende:** T-INT-34,
  T-INT-40, T-INT-42.
- **Archivos:** `scripts/e2e_integrations.py`, `scripts/tests/test_e2e_integrations.py`.
- **Cambios:** como `scripts/e2e_tenancy.py` (por HTTP, sin navegador): alta → prueba → vínculo → Caja → desconectar,
  con `INTEGRATIONS_PROVIDER_FAKE` en dev.
- **Pruebas:** `test_AC_INT_01_smoke_create`, `test_AC_INT_35_smoke_cash_register`, `test_AC_INT_33_smoke_disconnect`.

### T-INT-53 — Lock del cobro nuevo por `id` del juego y `credentials_invalid` no utilizable
- **AC:** AC-INT-18 (credenciales inválidas), AC-INT-45 (reactivación entre el lock y la llamada). RN-INT-15, RN-INT-26;
  Q-439 a), Q-440 a). **Zona roja:** sí. **Depende:** T-INT-34, T-INT-35, T-INT-36. Antes de SPEC-06.
- **Archivos:** `selectors/usability.py` (motivo `credentials_invalid`, en el orden de design §4.5), `selectors/locks.py`
  (`NewChargeLock.credential_set_id`; `404` si el `FOR KEY SHARE` no devuelve fila, "De #255"),
  `services/provider_gateway.py`, `backend/tests/integrations/services/{test_integration_usability,test_new_charge_lock,
  test_session_new_charge}.py` (la última está en 400 líneas: lo nuevo va en otro archivo).
- **Pruebas:** `test_AC_INT_18_credentials_invalid_not_usable_and_lock_rejects`,
  `test_AC_INT_18_connection_error_with_confirmed_account_is_usable`,
  `test_AC_INT_18_credentials_invalid_still_resolves_for_existing_charge`,
  `test_AC_INT_45_reactivation_between_lock_and_call_fails_without_calls` (hilos; falla si solo se compara la versión).

### T-INT-54 — `no-store` en las respuestas con la clave de webhooks
- **AC:** — (RF-INT-14, RN-INT-27; Q-449 a)). **Zona roja:** sí. **Depende:** T-INT-13, T-INT-22.
- **Archivos:** `apps/integrations/api/base.py`, `backend/tests/integrations/api/test_webhook_key_no_store.py`.
- **Cambios:** la vista base de `/api/integrations/…` pone `Cache-Control: no-store` en todas sus respuestas (design §6.1),
  para todos los roles. El contrato OpenAPI no cambia.
- **Pruebas:** `test_Q_449_answer_with_the_key_is_no_store` (un caso por ruta que devuelve la clave),
  `test_Q_449_summary_without_the_key_is_no_store_too`, `test_Q_449_error_of_a_route_with_the_key_is_no_store`,
  `test_Q_449_every_route_with_the_key_has_a_case` (saca las rutas del contrato generado: una ruta nueva sin caso falla).

### T-INT-55 — Frontend: editar el nombre y la configuración de una integración
- **AC:** — (RF-INT-04, RN-INT-08; Q-450 a)). **Zona roja:** sí (permisos). **Depende:** T-INT-30, T-INT-44, T-INT-46, T-INT-48.
- **Archivos:** `frontend/src/modules/integrations/components/EditIntegrationDialog.tsx`, su mutación en
  `frontend/src/modules/integrations/hooks/`, el enganche en `IntegrationDetailScreen.tsx`, tests.
- **Cambios:** "Editar" en el detalle, visible solo si el `allowed_actions` de la integración trae `integration.update` (`PATCH`,
  design §6.1), nunca por rol. Edita solo lo que acepta ese `PATCH` (nombre y configuración no secreta, con `SchemaFields`),
  precargado con lo guardado. No muestra ni pide credenciales. Errores y resultado incierto, como en T-INT-48.
- **Pruebas:** `EditIntegrationDialog.test.tsx`: `configuration` se manda completa (design §6.1), sin la acción no hay botón, nombre repetido, un solo
  envío por doble clic, no se cierra en vuelo. Desvíos: ver "De T-INT-55" en "Seguimientos técnicos".

> **Ampliación 1.0.10 (Q-452 a), `design.md §12`, ADR-0015).** DoR común: **lista** (OK del dueño sobre la spec
> 1.0.10 y ADR-0015 *Aceptado*, 2026-12-23; Q-453 a Q-456 decididas a)); para empezar, `T-ENG-37` mergeada. Todas usan el adaptador de prueba en la versión 3 de `backend/tests/fakes/field_migrations.py`
> (lo crea `T-ENG-37`); ninguna cambia el `FakeAdapter` (sigue en la versión 1), el contrato OpenAPI ni `API_VERSION`.
> DoD común: ningún valor ni nombre de campo en logs, errores ni eventos (RNF-INT-01, design §3.10); valores sintéticos.

### T-INT-56 — Versión del esquema en la integración y el juego (migración 0005) y en cada escritura
- **AC:** AC-INT-48. RN-INT-28; RNF-INT-06 (`C-17`); design §12.2, §12.3 ("Escrituras"). **Zona roja:** sí (migración,
  credenciales). **Depende:** T-ENG-37 (`FieldSchema.version`), T-INT-04 (última migración, 0004).
- **Archivos:** `models/integration.py` y `models/credential_set.py` (`field_schema_version`, `SmallIntegerField`,
  `db_default=1`, constraints `integration_field_schema_version_positive` y `credentialset_field_schema_version_positive`),
  `migrations/0005_field_schema_version.py` (dos `AddField`, dos `AddConstraint` y, al final, `RunSQL(RunSQL.noop,
  reverse_sql=<bloque DO que falla con un texto fijo si alguna fila tiene versión > 1>)`), `services/writes.py`
  (`sealed_set_fields(..., schema_version)` devuelve `field_schema_version`), `services/create_integration.py` (la
  integración y el juego), `services/replace_credentials.py`, `services/integration_lifecycle.py` (reactivar con juego
  nuevo), `services/update_integration.py` (solo guarda la versión actual junto con `configuration`; comparar contra la
  vista migrada es de T-INT-58), `backend/tests/integrations/services/{test_field_schema_version,test_field_data_writes}.py`.
- **Fuera:** leer migrado (T-INT-57, T-INT-58); el comando (T-INT-59, T-INT-60); el vínculo (T-INT-61).
- **Pruebas:** `test_AC_INT_48_create_stores_current_version_in_both_sections`,
  `test_AC_INT_48_patch_configuration_stores_current_version`, `test_AC_INT_48_replace_and_reactivate_store_current_version`,
  `test_AC_INT_48_name_only_patch_keeps_data_and_versions`, `test_RN_INT_28_insert_without_column_gets_version_one`,
  `test_RN_INT_28_version_below_one_is_rejected`, `test_RNF_INT_06_reverse_0005_refuses_with_version_above_one`.
- **DoD extra:** `makemigrations --check` y `lint_migrations` en verde; ida y vuelta (job `migrations`); `0005` no
  copia ni transforma datos.

### T-INT-57 — Dominio: sección llevada a la versión actual (`domain/field_data.py`)
- **AC:** AC-INT-47 (dominio), AC-INT-49 (dominio). RN-INT-28, RN-INT-04, RN-INT-07; Q-454 a), Q-455 a); design §12.3,
  §12.4. **Zona roja:** sí (datos de credenciales). **Depende:** T-ENG-37 (`migrate_fields`, `FieldMigrationError`).
- **Archivos:** `domain/field_data.py` (~120: `FieldDataOutdated`, `current_section`, `declared_only`; sin Django ni red),
  `backend/tests/integrations/domain/test_field_data.py`.
- **Cambios:** design §12.3, pasos (1) a (5): migrar con el motor, rechazar un nombre que ahora es secreto,
  `validate_section` con los `FieldSpec` no secretos, secretos obligatorios contra `secret_names`, forma guardable. Valida
  también en la versión actual. `validate_fields` no corre.
- **Fuera:** quién llama (T-INT-58, T-INT-59); logs (los emite quien llama).
- **Pruebas:** `test_AC_INT_47_chain_one_to_three_renames_and_derives`, `test_AC_INT_47_current_version_validates_without_steps`,
  `test_AC_INT_49_step_failure_is_outdated_without_values` (mensaje y `repr`; `FieldDataOutdated` se lanza fuera del
  `except`, con `__cause__` y `__context__` en `None`), `test_AC_INT_49_invalid_result_cases`
  (parametrizado: campo desconocido, campo que pasó a secreto, obligatorio ausente, tipo incorrecto, secreto obligatorio
  ausente, `float` en el resultado), `test_AC_INT_49_newer_than_adapter`, `test_RN_INT_28_step_never_sees_secret_values`,
  `test_RN_INT_28_declared_only_keeps_declared_non_secret_fields`.

### T-INT-58 — Lecturas migradas: resolución, detalle y comparación del `PATCH`
- **AC:** AC-INT-47, AC-INT-48 (`PATCH` igual a la vista migrada), AC-INT-49. RN-INT-28; RF-INT-03, RF-INT-04, RF-INT-08;
  RNF-INT-01; Q-456 a); H-11; design §12.3, §12.4, §12.9 y §3.10 (`field_data_outdated`, `result=field_data_outdated`).
  **Zona roja:** sí (resolución de credenciales). **Depende:** T-INT-56, T-INT-57.
- **Archivos:** `selectors/credentials.py` (`StoredCredentials` suma `secret_field_names` y `field_schema_version`),
  `selectors/integrations.py` (`CredentialSummary.field_schema_version`, y la versión de la integración en la lectura),
  `services/resolve_context.py` (después de `get_registry().get` y antes de `_open`; `ResolveResult.FIELD_DATA_OUTDATED`),
  `api/representation.py` (`current_section` o `declared_only`), `services/update_integration.py` (comparación contra la
  vista migrada), `backend/tests/integrations/services/test_field_data_reads.py`,
  `backend/tests/integrations/api/test_field_data_detail.py`, `backend/tests/integrations/security/` (casos de la
  migración en un archivo nuevo si `test_no_secret_leaks.py` pasa de ~400).
- **Fuera:** frontend (sin cambios, design §12.9); el comando; el vínculo.
- **Pruebas:** `test_AC_INT_47_resolve_gives_adapter_current_shape_without_writing`,
  `test_AC_INT_47_detail_shows_current_shape_without_writing`, `test_AC_INT_47_reads_emit_no_audit_events`,
  `test_AC_INT_47_context_carries_only_declared_secrets` (un secreto guardado que el esquema actual no declara no llega
  al adaptador), `test_AC_INT_48_patch_equal_to_migrated_view_writes_nothing`, `test_AC_INT_49_resolve_fails_closed_without_adapter_calls`
  (parametrizado por `kind`; nada descifrado), `test_AC_INT_49_failure_logs_error_without_values_or_field_names`,
  `test_AC_INT_49_detail_falls_back_to_declared_fields`, `test_AC_INT_49_full_patch_or_replace_recovers`,
  `test_RNF_INT_01_migration_paths_leak_no_secret`.
- **DoD extra:** el comportamiento con todo en la versión 1 no cambia salvo la validación al leer; los tests existentes de
  resolución y representación siguen en verde sin tocarlos.

### T-INT-59 — Servicio de migración persistida (`services/migrate_field_data.py`)
- **AC:** AC-INT-50 (servicio), AC-INT-23 (evento nuevo en `AUDIT_TRIGGERS`). RF-INT-16, RNF-INT-03; design §12.5.
  **Zona roja:** sí (`unscoped`, credenciales, auditoría). **Depende:** T-INT-56, T-INT-57.
- **Archivos:** `services/migrate_field_data.py` (recorrido por organización con `unscoped(PLATFORM_COMMAND)` y
  `tenant_scope(system_context(...))`; por fila, lock de la integración y del juego, re-chequeo bajo el lock, `.update()`
  de la sección y su versión; `MigrationReport`), `domain/audit_events.py` (`integration.field_data_migrated`),
  `services/audit.py` (`AUDIT_TRIGGERS`), `backend/tests/architecture/allowlists.py` (`UNSCOPED_ALLOWLIST` y
  `system_context`, con motivo y `count`), `backend/tests/integrations/services/test_migrate_field_data.py`.
- **Cambios:** logs `integrations.field_data_outdated` (`operation=command`), `integrations.field_data_audit_failed` y
  `integrations.field_data_migrated_batch` (design §3.10). No toca `updated_at`, `credentials_updated_at`,
  `CredentialSet.version`, `ciphertext` ni `key_id`.
- **Fuera:** CLI, `--check` y salida (T-INT-60); el vínculo (T-INT-61).
- **Pruebas:** `test_AC_INT_50_migrates_every_section_of_a_and_b` (incluye una desconectada y una organización
  suspendida), `test_AC_INT_50_secrets_key_and_dates_unchanged`, `test_AC_INT_50_one_event_per_organization_and_provider_without_values`,
  `test_AC_INT_50_second_run_changes_nothing`, `test_AC_INT_50_failed_row_is_skipped_counted_and_logged`,
  `test_AC_INT_50_row_already_current_under_lock_is_skipped`, `test_AC_INT_50_concurrent_patch_keeps_the_patch` (hilos,
  `transaction=True`), `test_RF_INT_16_unregistered_provider_is_counted_not_failed`, `test_RF_INT_16_dry_run_writes_nothing`.

### T-INT-60 — Comando `integrations_migrate_field_data`, `--check` y `--dry-run`
- **AC:** AC-INT-50 (comando). RF-INT-16; Q-454 a); design §12.5, §12.6; ADR-0003 §5.4 (mismo patrón). **Zona roja:** sí.
  **Depende:** T-INT-59.
- **Archivos:** `management/commands/integrations_migrate_field_data.py` (`--operator` validado con
  `apps.common.platform_operators.checked_operator`, `--provider`, `--batch-size`, `--dry-run`, `--check` sin
  `--operator`; códigos 0/1/2), `backend/tests/integrations/commands/test_migrate_field_data_command.py`.
- **Fuera:** documentación del procedimiento de despliegue más allá de design §12.6 (si hace falta en `infra/README.md`,
  va por Carril O).
- **Pruebas:** `test_AC_INT_50_check_reports_remaining_and_fails`, `test_AC_INT_50_check_passes_when_done`,
  `test_AC_INT_50_check_counts_invalid_data_at_current_version`, `test_AC_INT_50_check_counts_newer_than_adapter`,
  `test_AC_INT_50_exit_code_nonzero_on_failed_row`, `test_AC_INT_50_dry_run_writes_nothing`,
  `test_AC_INT_50_operator_outside_allowlist_is_rejected`, `test_RF_INT_16_provider_filter_limits_the_run`.

### T-INT-61 — Datos del vínculo con versión (migración 0006)
- **AC:** AC-INT-47, AC-INT-48, AC-INT-49, AC-INT-50 (sección `branch_link`). RN-INT-28 (Q-453 a), decidida por el
  dueño el 2026-12-23), RN-INT-23; design §12.8. **Zona roja:** sí (migración). **Depende:** T-INT-58, T-INT-60.
  **DoR:** lista.
- **Archivos:** `models/branch_link.py` (`field_schema_version`, constraint `branch_link_field_schema_version_positive`),
  `migrations/0006_branch_link_field_schema_version.py` (con la misma guarda de vuelta que 0005),
  `services/create_branch_link.py` (versión actual), `api/serializers/branch_links.py` (o donde se arme `data`:
  `current_section` con `declared_only` de respaldo), `services/migrate_field_data.py` (sección `branch_link`; el
  recorrido por vínculo va en `services/migrate_branch_link_data.py` para no pasar el tope de `C-14`),
  `services/check_field_data.py` (`--check` cuenta la sección `branch_link`),
  `backend/tests/integrations/services/{test_branch_link_field_data,test_migrate_branch_link_data}.py`.
- **Fuera:** `ensure_store` (solo recibe `data` al crear; no hay resolución que migrar).
- **Pruebas:** `test_AC_INT_47_branch_link_data_read_in_current_shape`, `test_AC_INT_48_create_branch_link_stores_current_version`,
  `test_AC_INT_49_branch_link_data_falls_back_to_declared`, `test_AC_INT_50_command_migrates_branch_link_data`,
  `test_RNF_INT_06_reverse_0006_refuses_with_version_above_one`.

> **Ampliación 1.0.13 (Q-457 a), H-16 de `verification.md`, `design.md §12.4` "Respuesta por HTTP").** DoR común:
> **lista** (decisión del dueño del 2026-12-24; spec 1.0.13 con AC-INT-49 cambiado, sin AC nuevo). Usan el adaptador de
> prueba en la versión 3 de `backend/tests/fakes/field_migrations.py` (o una fila guardada en una versión mayor que la
> del adaptador) para provocar `FieldDataOutdated`. DoD común: ningún valor, nombre de campo, sección, versión ni `kind`
> en la respuesta (RNF-INT-01, design §3.10); valores sintéticos.

### T-INT-62 — `409 field_data_outdated` en las operaciones que arman el contexto del proveedor (contrato)
- **AC:** AC-INT-49 (la respuesta por HTTP). RN-INT-28; RF-INT-04, RF-INT-05, RF-INT-06, RF-INT-09, RF-INT-10;
  RNF-INT-01, RNF-INT-09; **Q-457 a)** (decidida por el dueño el 2026-12-24); cierra **H-16** de `verification.md`
  junto con `T-INT-63`; design §12.4 ("Respuesta por HTTP"), §6.1, §6.2. **Zona roja:** sí (contrato público, resolución
  de credenciales, `apps/common/api/{problems,schema}.py`). **Depende:** T-INT-58, T-INT-61. **DoR:** lista.
- **Archivos:** `apps/integrations/errors.py` (`FieldDataOutdatedConflict`: `409`, `default_code="field_data_outdated"`,
  `default_detail` fijo de design §12.4; context manager `field_data_refused()` que lo lanza fuera del `except`),
  `apps/common/api/problems.py` (`TITLES["field_data_outdated"]`), `services/provider_resources.py`
  (`provider_refusals` traduce también `FieldDataOutdated`: cubre las altas de vínculo y de Caja y las dos listas),
  `services/test_connection.py` (`_context`), `services/replace_credentials.py` (`_candidate`),
  `services/integration_lifecycle.py` (`reactivate_with_credentials`), `api/integration_actions.py` (`TEST_CONFLICT`,
  `_REPLACE_CONFLICT`, `LOOKUP_CONFLICT`), `api/integration_lifecycle.py` (el `409` de `reactivate/`),
  `api/branch_links.py` (`_CREATE_CONFLICT`), `api/cash_registers.py` (`_CREATE_CONFLICT`),
  `api/serializers/provider_lookup.py` (descripción de los códigos de las listas), `apps/common/api/schema.py`
  (`API_VERSION` menor), `specs/_contracts/openapi.yaml` y `frontend/src/types/api.d.ts` (regenerados),
  `backend/tests/integrations/api/test_field_data_conflict.py` (nuevo; si pasa de ~400 líneas, se parte en
  `test_field_data_conflict_integrations.py` y `test_field_data_conflict_links.py`).
- **Cambios:** design §12.4: la falla sale en el mismo punto que hoy (antes de descifrar y de llamar al adaptador), con
  otro código. `resolve_context` y `provider_gateway` **no cambian**: siguen lanzando `FieldDataOutdated` (SPEC-06/07).
  Los logs `field_data_outdated` y `context_resolved` no cambian. El `TITLES` nuevo lo exige el test de códigos de
  `problems.py`.
- **Fuera:** pantallas (T-INT-63); el detalle y `data` del vínculo (siguen en `200`, design §12.3, §12.8); el `PATCH`.
- **Pruebas** (una por operación, con su ID): `test_AC_INT_49_test_connection_answers_field_data_outdated`,
  `test_AC_INT_49_replace_credentials_answers_field_data_outdated`,
  `test_AC_INT_49_reactivate_with_credentials_answers_field_data_outdated`,
  `test_AC_INT_49_provider_stores_answers_field_data_outdated`, `test_AC_INT_49_provider_pos_answers_field_data_outdated`,
  `test_AC_INT_49_create_branch_link_answers_field_data_outdated` (parametrizado `create`/`import`),
  `test_AC_INT_49_create_cash_register_answers_field_data_outdated` (parametrizado `create`/`import`). Cada una comprueba:
  `409`, `application/problem+json`, `code` y `detail` fijos, sin valores sintéticos ni nombres de campos en el cuerpo;
  la fila, el juego y `connection_status` sin cambios; ningún evento de auditoría; el adaptador sin llamadas; el log
  `field_data_outdated` emitido. Además: `test_Q_457_precedence_is_unchanged` (parametrizado: suspendida,
  `invalid_transition`, `integration_without_credentials`, `resource_inactive`, `400` del body siguen ganando),
  `test_Q_457_operations_without_provider_context_are_unchanged` (reactivar una inactiva, vínculo `manual`/`none`, Caja
  `manual`, `provider-pos` sin Store `200 []`, detalle `200`), `test_Q_457_conflict_is_not_chained`
  (`__cause__`/`__context__` en `None`), `test_Q_457_openapi_documents_field_data_outdated` (las siete operaciones lo
  listan en su `409`), `test_RNF_INT_01_field_data_conflict_leaks_no_value`.
- **DoD extra:** `export_openapi` y `openapi:types` corridos y commiteados; `API_VERSION` sube un menor; la suite
  cross-tenant no cambia (no hay rutas nuevas); los tests existentes de AC-INT-49 a nivel servicio siguen en verde.

### T-INT-63 — Frontend: texto de `field_data_outdated` en las pantallas afectadas
- **AC:** AC-INT-49 (lo que ve `owner`/`admin`). RN-INT-28; RF-INT-04, RF-INT-05, RF-INT-06, RF-INT-09, RF-INT-10;
  **Q-457 a)**; cierra **H-16** con `T-INT-62`; design §3.9 ("Datos guardados desactualizados"). **Zona roja:** sí
  (`CredentialsDialog` maneja credenciales). **Depende:** T-INT-62. **DoR:** lista.
- **Archivos:** `frontend/src/modules/integrations/lib/integration-action-errors.ts` (el texto, único, y el caso en
  `actionRefusalOf`: vacía el formulario y solo deja cerrar), `lib/connection-messages.ts` (`testErrorText`),
  `lib/branch-link-errors.ts` (`linkRefusalOf` y `lookupErrorText`), `lib/cash-register-errors.ts`
  (`registerRefusalOf` y `posLookupErrorText`), sus `*.test.ts`, y `frontend/src/types/api.d.ts` si `T-INT-62` no lo
  dejó al día (`pnpm openapi:types`). Los componentes (`ConnectionTestButton`, `CredentialsDialog`, `BranchLinkDialog`,
  `BranchLinkStoreField`, `CashRegisterDialog`) no deberían cambiar: ya muestran lo que devuelven esas funciones; si
  alguno necesita ajuste, se lista en el PR.
- **Cambios:** design §3.9: un texto propio (no el `detail`), sin valores ni nombres de campos, que dice que los datos
  guardados no son compatibles con la versión actual del proveedor y que hay que editar la configuración desde el detalle
  de la integración ("Editar") y, si sigue, reemplazar las credenciales. `Alert` de error; no es resultado incierto, no
  ofrece reintentar.
- **Fuera:** el backend (T-INT-62); un aviso en el detalle (el detalle sigue en `200`, Q-456 a)).
- **Pruebas:** `test_AC_INT_49_connection_test_shows_field_data_outdated_text`,
  `test_AC_INT_49_credentials_refusal_field_data_outdated_clears_and_only_closes` (reemplazo y reactivación),
  `test_AC_INT_49_branch_link_create_and_store_lookup_show_field_data_outdated_text`,
  `test_AC_INT_49_cash_register_create_and_pos_lookup_show_field_data_outdated_text`,
  `test_Q_457_field_data_outdated_is_not_uncertain` (no cae en `lib/uncertain.ts`), `test_Q_457_text_names_no_field`.
- **DoD extra:** `pnpm test`, `pnpm typecheck` y lint en verde; la validación manual (`verification.md §6`) suma un paso
  con el adaptador de prueba si el dueño lo pide.

### T-INT-64 — `409 provider_not_registered` en las operaciones que buscan el adaptador (contrato)
- **AC:** AC-INT-51 (por HTTP). RN-INT-26; RF-INT-04, RF-INT-05, RF-INT-06, RF-INT-08, RF-INT-09, RF-INT-10;
  RNF-INT-01, RNF-INT-04, RNF-INT-09; **Q-422 a)** (decidida por el dueño el 2026-12-26); cierra **H-3** de
  `verification.md` junto con `T-INT-66`; design §6.2, §6.1, §3.10. **Zona roja:** sí (contrato público, resolución
  de credenciales, `apps/common/api/{problems,schema}.py`). **Depende:** —. **DoR:** lista.
- **Archivos:** `apps/integrations/errors.py` (`ProviderNotRegisteredConflict`: `409`,
  `default_code="provider_not_registered"`, `default_detail` fijo de design §6.2), `apps/common/api/problems.py`
  (`TITLES["provider_not_registered"]`), `selectors/catalog.py` (`registered_adapter(integration, *, operation)`: la
  clase del adaptador o, fuera del registry, el log `integrations.provider_not_registered` en ERROR y el conflicto
  lanzado fuera del `except`, sin encadenar), `services/test_connection.py` (después de leer el juego y antes de
  `_context`, que descifra; si el juego ya no está, sigue ganando `invalid_transition`),
  `services/replace_credentials.py`, `services/integration_lifecycle.py` (`reactivate_with_credentials`),
  `services/update_integration.py` (`_configuration`), `services/create_branch_link.py` (`_clean`),
  `services/create_cash_register.py` (`_clean`), `services/provider_lookup.py` (`_require_pos_management`),
  `services/resolve_context.py` (`context_resolved` con `provider_not_registered` en ERROR),
  `api/integration_actions.py` (`TEST_CONFLICT`, `_REPLACE_CONFLICT`, `LOOKUP_CONFLICT`), `api/integration_lifecycle.py`
  (el `409` de `reactivate/`), `api/integrations.py` (`_UPDATE_CONFLICT`), `api/branch_links.py` y
  `api/cash_registers.py` (`_CREATE_CONFLICT`), `api/serializers/provider_lookup.py` (descripción de los códigos de las
  listas), `apps/common/api/schema.py` (`API_VERSION` menor), `specs/_contracts/openapi.yaml` y
  `frontend/src/types/api.d.ts` (regenerados), `backend/tests/integrations/api/test_provider_not_registered.py` (nuevo;
  si pasa de ~400 líneas, se parte en `test_provider_not_registered_integrations.py` y
  `test_provider_not_registered_links.py`).
- **Cambios:** design §6.2: la falla sale donde hoy se busca el adaptador (en `create_cash_register.py`, solo con un
  modo válido), así que lo que cada operación comprueba antes sigue ganando (`404`, `organization_suspended`,
  `invalid_transition`, un nombre inválido en el `PATCH`) y nada se descifra. `resolve_context` sigue lanzando
  `ProviderNotRegistered` para SPEC-06 y SPEC-07 (solo cambia el nivel de su log) y `provider_gateway.py` no cambia. El
  `TITLES` nuevo lo exige el test de códigos de `problems.py`. El log lleva en `operation` `manual`, `replace`,
  `reactivate`, `edit`, `list_stores`, `list_pos`, `create_branch_link` o `create_cash_register` (design §3.10).
- **Fuera:** pantallas (T-INT-66); `allowed_actions` (se siguen ofreciendo, design §6.5); el detalle y la lista (siguen
  en `200` con `provider_available=false`); el comando de migración (ya informa `unregistered`).
- **Pruebas** (una por operación, con su ID): `test_AC_INT_51_test_connection_answers_provider_not_registered`,
  `test_AC_INT_51_replace_credentials_answers_provider_not_registered`,
  `test_AC_INT_51_reactivate_with_credentials_answers_provider_not_registered`,
  `test_AC_INT_51_edit_configuration_answers_provider_not_registered`,
  `test_AC_INT_51_provider_stores_answers_provider_not_registered`,
  `test_AC_INT_51_provider_pos_answers_provider_not_registered`,
  `test_AC_INT_51_create_branch_link_answers_provider_not_registered` (parametrizado por modo),
  `test_AC_INT_51_create_cash_register_answers_provider_not_registered` (parametrizado por modo). Cada una comprueba:
  `409`, `application/problem+json`, `code` y `detail` fijos, sin el `provider_code` en el cuerpo; la fila, el juego y
  `connection_status` sin cambios; nada descifrado; ningún evento de auditoría; el log `provider_not_registered` en
  ERROR. Además: `test_AC_INT_51_operations_without_adapter_still_work` (detalle `200`, `PATCH` solo del nombre,
  desactivar, reactivar una inactiva, desconectar, regenerar la clave), `test_Q_422_precedence_is_unchanged`
  (parametrizado por operación con lo que hoy se comprueba antes: suspendida, `404`, `invalid_transition`),
  `test_Q_422_conflict_is_not_chained` (`__cause__`/`__context__` en `None`),
  `test_Q_422_openapi_documents_provider_not_registered` (las ocho operaciones lo listan en su `409`),
  `test_Q_422_context_resolved_logs_error`, `test_RNF_INT_01_provider_not_registered_leaks_no_value`.
- **DoD extra:** `export_openapi` y `openapi:types` corridos y commiteados; `API_VERSION` sube un menor; la suite
  cross-tenant no cambia (no hay rutas nuevas); los tests de RF-INT-03 sobre un provider fuera del registry siguen en
  verde.

### T-INT-65 — `auth_invalid` también cuando una operación real rechaza las credenciales
- **AC:** AC-INT-32 (el motivo guardado y auditado). RN-INT-21; RF-INT-13; RNF-INT-03, RNF-INT-04; **H-4** (decisión
  del dueño del 2026-12-26); design §4.7, §6.4, §3.10. **Zona roja:** sí (estado de las credenciales, auditoría).
  **Depende:** —. **DoR:** lista.
- **Archivos:** `services/auth_failure.py` (`report_provider_auth_error`: `connection_reason`, el `reason` del evento
  `integration.connection_status_changed` y el del log `connection_status_changed` pasan a
  `ConnectionTestFailedReason.AUTH_INVALID`, como en `services/test_connection.py::_normalized`; el `reason` del motor
  va al log `provider_auth_failure`), `backend/tests/integrations/services/test_provider_session.py`,
  `backend/tests/integrations/services/test_new_charge_credential_set.py` y
  `backend/tests/integrations/services/test_integration_usability.py` (los datos guardados de prueba pasan a
  `auth_invalid`).
- **Cambios:** la firma de `report_provider_auth_error` no cambia (`provider_gateway.py` sigue igual). Sin migración: no
  hay datos de producción; una fila de desarrollo con `provider_auth_error` lo conserva hasta su próxima prueba y la
  pantalla le muestra el mismo texto (T-INT-66 deja ese caso, con un comentario).
- **Fuera:** la prueba de conexión (ya guarda `auth_invalid`); el actor `SYSTEM` (`name="provider_auth_error"`), que
  nombra quién hizo el cambio y no cambia; las pantallas.
- **Pruebas:** `test_AC_INT_32_auth_error_marks_invalid_once_without_retry` (ahora con `auth_invalid` en la fila, en el
  evento y en el log de cambio de estado) y `test_AC_INT_32_engine_reason_goes_only_to_the_failure_log` (nuevo: un
  `ProviderAuthError` con otro `reason` del motor también guarda `auth_invalid`, y el log `provider_auth_failure` lleva
  el del motor).
- **DoD extra:** ningún otro test cambia de resultado; `provider_auth_error` ya no se guarda ni se audita como motivo
  (sigue en el nombre del actor y en `ErrorReason` del motor).

### T-INT-66 — Frontend: texto de `provider_not_registered` en las pantallas afectadas
- **AC:** AC-INT-51 (lo que ve `owner`/`admin`). RN-INT-26; RF-INT-04, RF-INT-05, RF-INT-06, RF-INT-09, RF-INT-10;
  **Q-422 a)**; cierra **H-3** con `T-INT-64`; design §3.9 ("Proveedor fuera del registry"). **Zona roja:** sí
  (`CredentialsDialog` maneja credenciales). **Depende:** T-INT-64. **DoR:** lista.
- **Archivos:** `frontend/src/modules/integrations/lib/connection-messages.ts` (`PROVIDER_NOT_REGISTERED_TEXT`, único,
  en `TEST_ERRORS`; el comentario de `provider_auth_error`, H-4), `lib/integration-action-errors.ts` (lo reexporta, y
  `CODE_TEXTS` y `FINAL_CODES`: solo deja cerrar; cubre también "Editar", porque `editRefusalOf` deriva ese código en
  `actionRefusalOf`), `lib/branch-link-errors.ts` (`FINAL_CODES` y `CODE_TEXTS` de `linkRefusalOf`, y un `case` en
  `lookupErrorText`, que también usan los puntos de venta con `POS_LOOKUP_TEXTS`), `lib/cash-register-errors.ts`
  (`FINAL_CODES` y `CODE_TEXTS` de `registerRefusalOf`), sus `*.test.ts` y `lib/edit-integration-errors.test.ts`. Los
  tipos los regenera `T-INT-64`. Los componentes no deberían cambiar; si alguno necesita ajuste, se lista en el PR.
- **Cambios:** design §3.9: un texto propio (no el `detail`), en un `Alert` de error: "El proveedor de esta
  integración ya no está disponible en el Hub: no se puede operar con ella. No cambió nada." No es un resultado
  incierto y no ofrece reintentar.
- **Fuera:** el backend (T-INT-64 y T-INT-65); ocultar acciones (design §6.5); el aviso "Proveedor no disponible" del
  detalle, que no cambia.
- **Pruebas:** `test_AC_INT_51_connection_test_shows_provider_not_registered_text`,
  `test_AC_INT_51_credentials_refusal_provider_not_registered_clears_and_only_closes_%s` (reemplazo y reactivación),
  `test_AC_INT_51_edit_refusal_provider_not_registered_only_closes`,
  `test_AC_INT_51_branch_link_create_and_store_lookup_show_provider_not_registered_text`,
  `test_AC_INT_51_cash_register_create_and_pos_lookup_show_provider_not_registered_text`,
  `test_Q_422_provider_not_registered_is_not_uncertain`, `test_Q_422_text_names_no_provider`.
- **DoD extra:** `pnpm test`, `pnpm typecheck` y lint en verde.

## Seguimientos técnicos (de las revisiones, sin tarea)

No bloqueantes que dejaron los veredictos. No son tareas: el planner decide si alguno la necesita (Carril S) o va
por worklog (Carril O). Las líneas son las del momento de la revisión.

- **#168 (T-INT-02):** índice simple redundante en `CredentialSet.integration`: la FK simple crea
  `integrations_credentialset_integration_id_…` sobre `integration_id`, la misma columna que ya indexa el único
  `credentialset_one_per_integration` (la FK compuesta `credentialset_integration_same_org` no crea índice). Se
  evalúa `db_index=False` en una migración futura (no bloqueante). `CashRegister.integration` ya lo aplica (T-INT-04).
- **#172 (T-INT-05):** el test de pureza de `apps/integrations/domain/` quedó en
  `backend/tests/architecture/test_identity_boundaries.py`; moverlo a un `test_integrations_boundaries.py` propio
  (sugerido para T-INT-14).
- **#172 (T-INT-05):** AC-INT-44 queda cubierto solo en parte (lectura con la clave de la fila y cifrado con la
  activa) hasta T-INT-14, T-INT-15 y T-INT-31 (re-cifrado, `--check` y evento): el futuro `verification.md` no lo
  marca ✔ antes de T-INT-31.
- **#175 (T-INT-07):** `transition.rejected` tiene que llevar en metadata el `*_id` de la entidad además de
  `entity`/`entity_id` (a diferencia de SPEC-02, `record_event` lo exige); hacerlo explícito en T-INT-10 con un
  docstring o un helper de rechazo.
- **#175 (T-INT-07):** sumar la fila de `integration.provider_lookup` (Stores y POS del proveedor) a la tabla de
  `spec.sdd.md §4`, con entrada en el Historial, en un PR de documentos.
- **#175 (T-INT-07):** `audit_trigger`/`record_event` duplican ~30 líneas de `apps.tenancy.services.audit`:
  subirlos a `apps.common.audit` si un tercer módulo los necesita.
- **#175 (T-INT-07):** AC-INT-11, AC-INT-21 y AC-INT-23 quedan cubiertos solo en parte (matriz y catálogo): el
  `verification.md` no los marca ✔ hasta que la API y los servicios los cubran.
- **#176 (T-INT-08):** una Caja renombrada conserva su POS (no hay `update_pos`), y crear otra con el nombre viejo
  reusa ese POS por `pos_key` y choca con `cash_register_unique_provider_ref` (`design.md §4.6`). T-INT-39 lo cubre
  con un test y con el texto de la UI que lo explica.
- **#177 (T-INT-09):** el `reason` que viene del motor se guarda en `connection_reason varchar(48)` sin un tope de
  largo en el dominio: acotarlo o validarlo en la traducción de T-INT-24/T-INT-28.
- **#177 (T-INT-09):** el test de constraints solo recorre las decisiones `Save`; sumar las `Apply` cuando T-INT-28
  escriba la fila real.
- **#177 (T-INT-09):** AC-INT-13, 31, 36, 37, 42 y 45 quedan cubiertos en la decisión; el `409`, el estado
  persistido tras el rollback y "nada guardado" llegan con los servicios: `verification.md` no los marca ✔ todavía.
- **#178 (T-INT-10):** `deactivate_integration` ignora el `bool` de `_save_state`: hoy no tiene efecto, pero conviene
  un `raise` si un constraint futuro lo devolviera `False`.
- **#178 (T-INT-10):** sumar un test de carrera de dos reactivaciones con el mismo nombre cuando llegue la API
  (T-INT-33); hoy lo cubren el lock y el constraint parcial.
- **#178 (T-INT-10):** AC-INT-28 dice "conflicto de nombre" y el servicio responde `400 validation_error` / `taken`
  (`design.md §6.1`); la verificación de T-INT-33 cita esa equivalencia.
- **T-INT-11:** `PendingCharges` (409 `pending_charges`) quedó en `services/integration_lifecycle.py` porque
  `errors.py` no estaba en la ficha; moverlo a `errors.py` y registrar el título en `problems.py::TITLES` en T-INT-33.
- **#185 (T-INT-11):** `INTEGRATIONS_PENDING_CHARGES_PORT` queda como ruta fija en `base.py`, sin variable de entorno
  (decisión del dueño del 2026-12-03; `design.md §10` corregido en la spec 1.0.1).
- **#185 (T-INT-11):** `_lock_for_disconnect` repite `selectors/integrations.py::lock_integration` con `FOR UPDATE`
  en vez de `no_key=True`: pasarlo a un parámetro de `lock_integration` cuando una tarea tenga ese archivo.
- **#185 (T-INT-11):** la carrera real "desconectar frente a cobro nuevo" con dos conexiones (design §11.1) llega con
  T-INT-35 (`FOR KEY SHARE`); hoy solo se prueba que el lock es `FOR UPDATE`.
- **#185 (T-INT-11):** AC-INT-38 (desconectar libera la cuenta) está probado a nivel de BD; el alta por servicio con
  la cuenta liberada llega con T-INT-24: `verification.md` no lo marca ✔ antes.
- **T-INT-12:** Q propuesta para SPEC-07: ¿la clave de webhooks de una integración **desconectada** tiene que seguir
  identificándola o se anula al desconectar? RN-INT-24 y RN-INT-27 no lo dicen; hoy la búsqueda no filtra por estado
  (`test_AC_INT_41_lookup_does_not_filter_by_status`) y SPEC-07 decide qué responde (spec §12).
- **T-INT-12:** la lectura de `find_by_webhook_route_key` necesita la misma política de bypass de RLS que la
  resolución del tenant (ADR-0001 §8 c), design §5.2) cuando exista RLS.
- **#188 (T-INT-12):** el arreglo de `test_restricted_scopes.py` y `test_RN_INT_27_scope_only_allowed_in_webhook_routing`
  filtran la allowlist por símbolo exacto: sumar un test que fije el conjunto completo `{(path, symbol, count)}` de
  `RESTRICTED_SCOPE_ALLOWLIST` (hoy `restricted_scope_violations` igual marca todo uso no listado).
- **T-INT-13:** el fixture `no_cached_loggers` quedó local en `test_webhook_key_regenerate.py` (structlog cachea el
  logger y rompe `capture_logs` de `tests/tenancy`); moverlo a `backend/tests/integrations/conftest.py` cuando una
  tarea lo tenga en su lista (T-INT-22 en adelante).
- **T-INT-13:** el lock de regenerar repite el patrón `FOR UPDATE` local de `_lock_for_disconnect`; sumarlo al
  parámetro de `lock_integration` del seguimiento de #185.
- **T-INT-13:** ¿la respuesta `200 {webhook_route_key}` lleva `Cache-Control: no-store`? El diseño no lo dice; no se
  agregó (el identificador no es una credencial, pero solo lo ven owner y admin). **Cerrado en `T-INT-54`:** sí (Q-449 a)).
- **#189 (T-INT-13):** el test de AC-INT-22 usa el literal `"config.urls"`; importar `PUBLIC_URLCONF` de
  `apps.common.api.schema` cuando una tarea toque ese archivo.
- **#189 (T-INT-13):** la duda de `Cache-Control: no-store` en la respuesta con el identificador pasa a decisión del
  dueño antes de T-INT-22 (que muestra el identificador en el detalle). **Cerrado en `T-INT-54`** (Q-449 a), 2026-12-18).
- **T-INT-14:** `pending_by_key()` vive en `services/reencrypt.py` para que el `--check` de T-INT-15 no tenga que tocar
  archivos fuera de su ficha. Una organización sin juegos re-cifrados no emite `integration.credentials_reencrypted`;
  un lock wait timeout corta la corrida (se retoma). La parte de AC-INT-44 "un reemplazo nuevo se cifra con K2" llega
  con el servicio de reemplazo: `verification.md` no marca AC-INT-44 ✔ antes de T-INT-31 (ver #172).
- **#190 (T-INT-14):** alinear en `design.md` (próxima edición con Historial) lo que el código ya hace: la metadata de
  `integration.credentials_reencrypted` suma `os_user` (como los comandos de SPEC-02, ADR-0003 §6) y §3.10 suma el
  log `integrations.reencrypt_audit_failed` (ERROR, sin valores) cuando no se puede emitir el evento de una corrida
  interrumpida.
- **T-INT-15 (decisión del dueño, 2026-12-03):** `--check` corre sin `--operator`, como ADR-0003 §5.4 (solo lee
  conteos por `key_id`; sirve en un script de despliegue antes de quitar la clave vieja). La corrida y `--dry-run` sí
  exigen operador; un `--operator` fuera de la allowlist se rechaza en cualquier modo (código 2).
- **T-INT-15:** el rechazo del operador loguea `integrations.platform_operator_refused` (cada módulo nombra su
  evento, como `apps.common.platform_operators`); sumarlo a `design.md §3.10` en la próxima edición con Historial.
  Cubierto el 2026-12-22 por #294: antes faltaba un test de que la corrida y `--dry-run` sin `--operator` terminan con código 2 (hoy lo cubre solo el código).
- **T-INT-16:** `allowed_actions` de un vínculo = `branch_link.deactivate` si está activo o `branch_link.reactivate`
  si está inactivo, filtradas por la matriz (rol y suspensión); design §6.5 no las enumera. Confirmarlo en la próxima
  edición del diseño y revisar si suma `integration.provider_lookup` cuando exista `provider-pos` (T-INT-38).
- **T-INT-16:** el campo `data` de `BranchLinkSerializer` lleva `# type: ignore[assignment]`: choca con la property
  `Serializer.data` solo para mypy (el metaclass de DRF saca el campo de la clase). Sin precedente en el repo.
- **#193 (T-INT-17):** el test de AC-IDA-32 admite `deactivate`/`reactivate` en cualquier posición bajo los cuatro
  recursos (p. ej. `/api/integrations/{id}/members/{mid}/deactivate/` pasaría); acotarlo a la acción final y sumar
  casos para `cash-registers` e `integrations` (y renombrar `only_a_branch_may_be_deactivated`) cuando T-INT-19 o
  T-INT-33 toquen ese archivo. Que no se llama al adaptador al reactivar (AC-INT-43, 46) lo dice solo el docstring:
  comprobarlo con un doble cuando exista SPEC-03. El test de atomicidad cubre solo `deactivate_link`. La parte de
  AC-INT-43 "el selector vuelve a devolver la Caja" la cubre T-INT-18
  (`test_AC_INT_43_reactivated_link_makes_register_usable_again`).
- **T-INT-18:** `CashRegisterNotUsable.reason` usa `inactive`, `other_integration`, `branch_inactive`,
  `branch_link_inactive` e `integration_inactive` (RN-INT-26 da las condiciones, no los nombres); SPEC-06 los
  consume, alinearlos en `design.md` en la próxima edición. `allowed_actions` de la Caja: `update` en los dos
  estados más `deactivate`/`reactivate` según el estado (design §6.5 no las enumera); revisarlo en T-INT-19. La
  parte de AC-INT-40 "no se puede crear una Caja sobre ese vínculo" llega con el alta de Cajas.
- **#195 (T-INT-19):** sumar `changed_fields` de `cash_register.updated` a `design.md §6.4` (próxima edición con
  Historial). `test_cash_registers_lifecycle.py` quedó en 399 líneas: la próxima prueba obliga a dividirlo (C-14).
  `clean_changes` valida el cuerpo antes de `ensure_writable` y del lock (400 aunque la organización esté suspendida;
  mismo orden que `update_branch`, no revela existencia). Falta una prueba de la secuencia renombrar una Caja inactiva
  con el nombre de una activa → reactivar → `400 taken`.
- **De #218 (`T-ENG-32` de 03), cerrado en `T-INT-39`:** crear o importar una Caja sobre un vínculo con `store_ref` vacía se
  rechaza sin llamar al proveedor (Q-442 a), design §4.6), así que `import` nunca lista los POS de toda la cuenta.
- **De #241 (T-INT-20), antes de T-INT-24 y T-INT-30:** fijar en `design.md §6.2`/`§7` (próxima edición con
  Historial) si `""` en un campo opcional lo borra o lo deja igual, y cómo muestra `validation_error` los errores de
  sección (`name=None`: `too_large`, más de 32 campos). Un texto de solo espacios pasa como presente en un requerido
  sin `pattern`. No hay regla de caracteres de control en los valores (Q-328 a) es solo de `require_text`):
  anotarlo para `design.md §7` o para SPEC-05.
- **De #242 (T-INT-21):** `integrations.E002` detecta prod por `INTEGRATIONS_REJECT_TEST_KEYRING` y es solo system check
  (sin guarda en runtime como `E001`): un setting propio o una guarda en `ready()`, en la próxima edición de
  `design.md §3.6`/`§10`. El prefijo `INTEGRATIONS_PROVIDER_` está repetido en `selectors/catalog.py` y
  `engine/loading.py`: una sola constante. `CapabilityEnum`, `EnvironmentEnum` y `FieldTypeEnum` están a mano en
  `schema.py` sin test contra los del motor. La fila resumen de T-INT-21 no lista `api/urls.py`, `schema.py`, los
  tests ni `api.d.ts`.
- **De #243 (T-INT-22):** `allowed_actions` de la integración = `update` y `regenerate_webhook_key` siempre + lo que
  admite `decide_integration_event`, filtrado por rol y suspensión; `design.md §6.5` no las enumera: confirmarlas en
  su próxima edición. Con el adaptador no registrado (Q-422 a): "toda operación falla") igual se ofrecen
  `test_connection` y `replace_credentials`: decidirlo en T-INT-30..33 o junto a Q-422. `provider_display_name` cae a
  `provider_code` si no está registrado (confirmar en §6.5). La decisión del dueño sobre `Cache-Control: no-store`
  debe cubrir también list/detail (owner/admin ven `webhook_route_key`): **cerrado en `T-INT-54`** (Q-449 a)). Los enums `Capability`/`Environment`/
  `FieldType` de `schema.py` siguen sin test contra el motor.
- **De #244 (T-INT-23):** con el adaptador no registrado `GET …/capabilities/` responde `200 {"capabilities": []}` sin
  log (misma lectura que la representación de #243); confirmarlo junto a Q-422 en `design.md §6.5`. La regla de
  capacidades vive en `selectors/catalog.py::capabilities_of` y en `api/representation.py::_provider`: unificarla
  cuando una tarea toque `representation.py`. `IntegrationCapabilitiesSerializer` quedó en `api/integrations.py`
  (moverlo a `api/serializers/` si ese archivo entra en una ficha).
- **De #245 (T-INT-24):** `Credentials({k: str(v)})` convierte a texto todo valor de la sección `credentials`; hoy el
  motor solo admite campos `string` y `choice` ahí (`engine/fields.py`, Q-329), así que no cambia nada, pero si eso se
  abre un booleano o decimal no secreto llegaría al adaptador como texto: T-INT-26 aplica la misma conversión al leer
  `public_fields` y lee los decimales de `configuration` (guardados como texto, `writes.storable`) como `Decimal`.
  `services/writes.py` quedó en 214 líneas contra ~90 estimadas (incluye `check_section` y la prueba de conexión con
  su log): desvío de tamaño a registrar. Una excepción fuera de taxonomía que llegue a la API la registra el handler
  de la plataforma (T-PLT-13) con tipo y frames: **cubierto en `T-INT-41`** (`test_AC_INT_07_adapter_error_that_quotes_the_secret`).
- **De T-INT-25:** `connection_test{result, reason}` del `201` es el `connection_status` y el `connection_reason`
  que la prueba dejó guardados (`result` solo `connected` o `connection_error`: un rechazo no guarda y es `400
  connection_test_failed`); confirmarlo en la próxima edición de `design.md §6.1`/`§6.5` (sirve también para el
  reemplazo y la reactivación). La suite cross-tenant necesita un proveedor registrado y habilitado para que el
  `POST /api/integrations/` propio dé `2xx` (en test `INTEGRATIONS_PROVIDERS = ()`): `tests/cross_tenant/conftest.py`
  registra el `FakeAdapter` con su flag para toda la suite (desvío de archivos aceptado por el coordinador). Cada
  cuerpo del caso lleva nombre y cuenta propios porque el paso "objetos de B" también crea en A. El cuerpo estricto
  (`unknown_field`) se valida en la vista, antes del servicio, que recibe argumentos con nombre.
  La matriz AC → tarea no lista T-INT-25 en AC-INT-29 aunque la ficha nombra `test_AC_INT_29_conflict_body_is_constant`.
- **De #246 (T-INT-26):** `resolve_integration_context` resuelve con la organización suspendida (RN-INT-15, tareas de
  sistema) y no distingue actores: el rechazo de las operaciones de usuario con la organización suspendida (Q-417 a))
  tiene que estar en T-INT-28/29 antes de llamarlo (verificarlo en esa revisión). La rama `ProviderNotRegistered`
  (Q-422) no tiene test y su log sale en `warning` cuando Q-422 a) pide "error tipado y alerta": subirlo a `error`
  o fijarlo en §3.10. `test_resolve_context.py` importa `K1`, `K2` y `use_keyring` de `test_reencrypt.py` (acopla
  las dos suites; moverlos a un fixture compartido cuando una ficha lo permita).
- **De #247 (T-INT-25):** el fixture del proveedor fake está duplicado (`fake_enabled` en
  `test_create_integration_api.py` y `fake_provider` en `tests/cross_tenant/conftest.py`): moverlo a `tests/fakes/`.
  El test importa helpers de otros módulos de test (mismo patrón que "De #246"). La ficha `### T-INT-25` no lista en
  "Archivos" `api/urls.py` ni `tests/cross_tenant/conftest.py` (solo la fila de la tabla).
- **De T-INT-27:** `provider_session` lee `(version, provider_code)` del `CredentialSet` antes de
  `resolve_integration_context` (segunda lectura, no la "lectura única" de `design.md §4.7`), porque ni el resolver ni
  `StoredCredentials` exponen la versión; si un reemplazo cae entre las dos lecturas, el reporte no aplica (nunca marca
  un set más nuevo). Exponer la versión desde el resolver (T-INT-36 lo necesita). El guard "dentro de una transacción"
  está copiado de `writes.run_connection_test` (`_refuse_inside_transaction`): extraerlo. `@audit_trigger` de
  `integration.connection_status_changed` queda en `report_provider_auth_error`: T-INT-28 (`origin=test`) no puede
  registrar la misma acción. Reglas inferidas a confirmar en §4.7: un error de auth sobre una integración ya
  `credentials_invalid` no escribe ni emite evento; `connection_checked_at` se actualiza al cambiar el estado;
  `account_unconfirmed` no se toca. Si el propio reporte falla (p. ej. lock timeout) se propaga esa excepción en lugar
  del `ProviderAuthError` (sin cobertura en el diseño).
- **De #248 (T-INT-27):** riesgo del diseño: el reemplazo hace `version+1`, pero si la reactivación de una integración
  desconectada inserta el juego nuevo con la numeración desde 1, un `ProviderAuthError` tardío de J1 (v1) marcaría J2
  (v1) como inválido. La tarea de reactivación tiene que seguir la numeración o comparar también la PK del juego.
  `test_RN_INT_21_report_is_the_audit_trigger_of_status_changes` fija `report_provider_auth_error` como único trigger
  de `integration.connection_status_changed` (los demás orígenes emiten con `record_event`). Si el reporte falla
  (p. ej. lock timeout → 503) esa excepción reemplaza al `ProviderAuthError` (queda como `__context__`).
- **De T-INT-28:** el `connection_reason` de `credentials_invalid` depende del origen: la prueba manual guarda
  `auth_invalid` (§4.6/§6.2) y la operación real (`auth_failure.py`) guarda `provider_auth_error`; alinear
  `auth_failure.py` (y su test) a `auth_invalid` y fijarlo en §4.2/§4.7/§6.4. El servicio se llama
  `run_manual_connection_test` (un `test_*` lo recolectaría pytest). Importa el privado
  `integration_lifecycle._rejected` (hacerlo público). Descifra antes del guard de transacción de
  `run_connection_test` (se resuelve al extraer el guard, ver "De T-INT-27"). Las cláusulas "utilizable" de AC-INT-36
  y AC-INT-45 quedan para T-INT-35 (`get_usable_integration`): no marcarlas ✔ en `verification.md` antes. Reglas
  inferidas a fijar en §4.4/§6.4: `operation: "manual"` en la metadata con `origin=test`; sin evento si solo cambia el
  `reason`; `connection_checked_at` en toda prueba aplicada (incluidos los `409`); se puede probar una integración
  inactiva; `ensure_writable` dentro de la transacción de escritura (suspensión durante la llamada descarta el
  resultado); el rechazo con integración desconectada emite `transition.rejected`. `test_manual_test_accounts.py`
  importa de `test_manual_connection_test.py` y ambos de `test_resolve_context.py` (mismo patrón que "De #246").
- **De #249 (T-INT-28):** `CredentialsChanged` (`409 conflict` por resultado viejo) está definida en
  `services/test_connection.py` y no en `apps/integrations/errors.py` con el resto de los errores del módulo; moverla
  cuando una ficha lo permita. Q-417 y Q-419 siguen como supuestos a) del diseño, sin decisión del dueño.
- **De T-INT-29:** `backend/config/gunicorn.conf.py` no fija `timeout` (rige el default de 30 s de gunicorn); hoy supera
  el presupuesto de §6.3 (~21 s para MP), pero es implícito y sin test, y los timeouts de httpx son por fase (un
  proveedor que gotea bytes, o un `test_connection` con varias requests, puede pasarse). Propuesta para el dueño (zona
  roja, fuera de `apps/`): fijar `timeout` explícito (35–60 s), un check contra el `http_timeouts` mayor de los
  adaptadores y evaluar un deadline total en el cliente del motor. `ConnectionTestResultSerializer` repite los campos de
  `IntegrationManagementSerializer` (unificar en `api/serializers/integrations.py`). Desvíos aceptados por el
  coordinador: `API_VERSION` vive en `apps/common/api/schema.py` (0.29.0) y la semilla cross-tenant de integraciones
  ahora tiene un juego de credenciales sellado sintético y vigila `connection_status`, `connection_reason`,
  `connection_checked_at` y `account_id`. Título `account_mismatch` = "Cuenta distinta" (inferido, §6.2 no lo fija).
  El throttle no cuenta los rechazos por rol/organización/suspensión (DRF chequea permisos antes). El test importa
  helpers de tres módulos de test (mismo patrón que "De #246"). Cubre el seguimiento de #246: la org suspendida se
  rechaza antes de `resolve_integration_context` (`test_AC_INT_17_suspended_rejects_test`).
- **De #250 (T-INT-29):** el docstring de `test_connection_test_api.py` (~l. 491) dice "the state is kept" pero el
  test afirma `connection_error` (el comportamiento es el de §4.2; corregir la redacción). La clave del throttle se arma
  antes de resolver la integración: un owner/admin de A con un id inexistente o de B gasta la cuota `A:<id>` (nunca la
  de B); evaluar un tope por organización. `ConnectionTestThrottle` hereda de `HubAnonRateThrottle` por el fail-open
  D-06: extraer un mixin `FailOpenThrottle` cuando aparezca un segundo throttle autenticado.
- **De T-INT-31:** `writes.py` suma `checked_credentials` (16 KiB → campo por campo → `validate_fields`) y
  `candidate_credentials`; `create_integration` todavía tiene su versión inline (reusar). Reglas inferidas a fijar en
  §4.3: el "cambió el estado" del paso 4 compara estado, `account_id` y versión (no solo estado y versión: una prueba
  manual que fija la cuenta X durante la llamada no se pisa); una desconexión entre la primera lectura y la de versión da
  `409 conflict` sin llamar al proveedor; el reemplazo no mira el feature flag del proveedor; `reencrypted_at` no se toca
  (un juego nuevo puede conservar un valor viejo). Usa los privados `resolve_context._configuration` e
  `integration_lifecycle._rejected` (hacerlos públicos). `CredentialsReplacedMeanwhile` (`409 conflict`) vive en el
  servicio: T-INT-32 la mapea y devuelve `ReplacedCredentials` en el `200`. El reemplazo crece la versión sobre la misma
  fila (`F("version")+1`); el riesgo de numeración queda en T-INT-34 (la desconexión borra el juego: la reactivación
  tiene que mantener el contador monótono, p. ej. guardando la última versión en `Integration`). `AuthInvalid` en el
  reemplazo es `Reject` (§4.2): nunca escribe `credentials_invalid`. `test_replace_credentials.py` está en 400 líneas
  (cualquier agregado exige dividirlo). Las partes de AC-INT-45 del selector "utilizable" y del lock de cobro nuevo
  quedan para T-INT-35.
- **De T-INT-30:** reglas inferidas a fijar en el diseño: solo `environment` da `read_only` (Q-414 a)); el resto de
  las claves (`credentials`, `provider_code`, `status`…) da `unknown_field`, como en el alta; `configuration` reemplaza
  la sección completa (§6.1; un opcional ausente se borra; `null` → `invalid`); se edita en cualquier estado (inactiva y
  desconectada incluidas); un campo igual al guardado no cuenta como cambiado (sin cambios no hay escritura ni evento).
  Con el proveedor fuera del registro, renombrar funciona pero editar `configuration` levanta `ProviderNotRegistered`
  (Q-422 a)) sin mapeo propio en la API. `@audit_trigger` de `integration.updated` queda en `update_integration`.
  Desvíos aceptados por el coordinador: `api/serializers/integrations.py` (`IntegrationUpdateSerializer`, solo para el
  contrato), `api/urls.py`, `apps/common/api/schema.py` (0.30.0) y el caso PATCH de `tests/cross_tenant/cases/
  integrations.py`. El test importa `CrossFieldFake` de `test_create_integration.py` (mismo patrón que "De #246").
- **De #251 (T-INT-31):** el estado de la integración y la versión del juego se leen en dos consultas; una
  desconexión + reactivación en esa ventana que vuelva a la versión 1 dejaría pasar el reemplazo (depende de la
  numeración monótona de T-INT-34). Un proveedor quitado del registro da `500` antes de la red en el reemplazo y en la
  prueba a pedido (fijar el error tipado de Q-422 a)). El reemplazo lee la integración antes de validar (el esquema
  depende del proveedor; así otra org da 404 antes que 400): reflejarlo en §4.3. `create_integration.py` todavía
  valida inline en lugar de usar `writes.checked_credentials`.
- **De #252 (T-INT-30):** el PATCH no aplica el tope de 16 KiB (`writes.body_too_large`) que sí aplica el alta (hoy el
  esquema ya limita el tamaño); aplicarlo o dejar escrito en §7 que no corre en la edición. Editar `configuration` con
  el proveedor fuera del registro termina en `500` (Q-422 a) pide error tipado). El docstring de
  `IntegrationNameConflict` (`errors.py`) dice "creating" y ahora la usa también la edición.
  `test_AC_INT_02_other_keys_are_unknown_field` del PATCH lleva un AC del alta (RN-INT-07/Q-414 lo describen mejor).
- **De T-INT-32:** el `200` del `PUT …/credentials/` reutiliza `IntegrationCreated` (integración + `connection_test`
  con `result`/`reason` del estado guardado, como el alta); un nombre neutro (p. ej. `IntegrationWithConnectionTest`)
  en `api/serializers/integrations.py` serviría para alta, reemplazo y la reactivación de T-INT-34. El cuerpo estricto
  está en dos lugares (`_create_body` en `api/integrations.py` y `_replace_body` en `api/integration_actions.py`):
  unificarlo con las claves permitidas como parámetro. Sin throttle en el reemplazo (§6.3: "Solo para la prueba a
  pedido"; §6.1 no lista `429` en el `PUT`). El caso cross-tenant reenvía el token de la semilla (`_token_of`) para que
  el Fake devuelva la misma cuenta. El docstring de `api/integrations.py` todavía dice que `PUT` es `405` "hasta su
  tarea" (sigue siendo cierto en el detalle; apuntar a `…/credentials/`).
- **De #253 (T-INT-32):** el `connection_test` del `200` del `PUT …/credentials/` se arma con el estado guardado de la
  integración (`connection_status`/`connection_reason`), no con `replaced.outcome`; si T-INT-34 sigue el mismo patrón en
  la reactivación, dejarlo escrito. Varios tests de `test_replace_credentials_api.py` llevan ID de RF o RN y no de AC.
- **De T-INT-33:** `management.disconnect_blocked_reason` pregunta al puerto de cobros una vez por integración de la
  página (owner y admin): con SPEC-06 será N+1 en el listado; el puerto va a necesitar un método por lote. Con
  `apps.charges` instalada sin su puerto, esas lecturas también dan `500` (antes solo desconectar; lo avisa
  `integrations.E001`). `integration.disconnect` sigue en `allowed_actions` con cobros pendientes: la UI deshabilita el
  botón con el motivo y la ruta decide bajo su lock. Las tres rutas ignoran el cuerpo hasta T-INT-34 (`{credentials?}`
  en `reactivate`). Docstrings viejos: `api/integrations.py` (el ciclo de vida "arrives with its own task") y
  `errors.py` (`pending_charges` como pendiente). `integration_actions.py` (348 líneas) y `test_lifecycle_api.py` (378)
  quedan cerca del tope de C-14: T-INT-34 puede tener que dividirlos.
- **De #254 (T-INT-33):** las tres rutas del ciclo de vida descartan el cuerpo sin avisar (§6 pide entrada estricta):
  `reactivate` con `{credentials}` sobre una **inactiva** responde `200` y conserva el juego viejo, cuando §4.3 pide
  `409 invalid_transition`. Lo cierra T-INT-34, con test de "inactiva + credenciales" y rechazo de campos desconocidos
  en las tres. La respuesta se arma con lecturas posteriores al commit: si el puerto de cobros falla ahí, el cambio ya
  está hecho y auditado y el cliente ve `500` (no pasa con `NoChargesModule`; decidirlo en SPEC-06).
  `_disconnect_blocked_reason` toma una respuesta no booleana del puerto como "no bloqueada"; el servicio lanza
  `TypeError`.
- **De T-INT-35:** `lock_integration_for_new_charge` no recibe la capacidad (§3.7): exige al menos una de
  `PAYMENT_CAPABILITIES` y la exacta la pide `get_usable_integration`; §4.5 dice "re-chequeo de capacidad" y debería
  aclararlo. Reglas que el diseño no escribe: una activa sin juego es `inactive` (falla cerrado) y el
  lock no mira si la organización está suspendida (SPEC-06 llama antes a `ensure_writable`). **Cerrado en `T-INT-53`:**
  `credentials_invalid` no es utilizable y `connection_error` sí (Q-440 a)); `NewChargeLock` identifica el juego por
  `id` y versión (Q-439 a)). Cierra el seguimiento de #185 sobre la carrera "desconectar frente a cobro
  nuevo".
- **De #255 (T-INT-35):** **cerrados en `T-INT-53`:** `lock_integration_for_new_charge` da `404` cuando el
  `FOR KEY SHARE` no devuelve fila, y una integración activa en `credentials_invalid` con la cuenta confirmada no es
  utilizable (Q-440 a)). La carrera entre un reemplazo y la segunda lectura del lock no tiene test de hilos.
- **De T-INT-36:** para SPEC-06: `create_charge` exige el `NewChargeLock` que devolvió el lock de **esa** integración
  (sin él o con otro tipo, `TypeError`; de otra integración, `ValueError`) y la sesión falla con
  `IntegrationNotUsable(reason)` sin descifrar ni llamar al proveedor. La versión se mira primero (§4.7), así que un
  reemplazo con `UNREACHABLE` da `credentials_changed` y no `account_unconfirmed`: es el único `reason` a reintentar y
  el motivo definitivo lo da volver a tomar el lock. Toda operación nueva que cree un cobro se suma a
  `NEW_CHARGE_OPERATIONS`. Para SPEC-05/06/07: las demás operaciones no llevan `new_charge` (si lo reciben, `TypeError`)
  y siguen con una integración inactiva. Reglas que el diseño no escribe, a fijar en §3.7/§4.7: esos dos errores de
  programación; sin juego (desconectada) el `reason` es `inactive`, no `credentials_changed`; la capacidad se
  re-chequea como en el lock (al menos una de `PAYMENT_CAPABILITIES`); el rechazo no se loguea (§3.10 no tiene evento:
  SPEC-06 debería registrar el `reason`). Cierra la lectura única y la versión desde el resolver de "De T-INT-27"
  (`read_stored`/`open_stored` en `resolve_context.py`); el guard de transacción sigue copiado. La comparación es
  por `id` del juego y versión desde `T-INT-53` (Q-439 a)).
- **De T-INT-51:** Inicio muestra las integraciones activas e inactivas, no las desconectadas (Q-445 a), spec §14); si
  todas están desconectadas, muestra el vacío. El filtro está en `IntegrationStatusCards.tsx`, sobre la lista completa:
  `?status=` admite un solo valor y filtrar por página podría dejar una vacía. `useIntegrations` no filtraba; T-INT-43 le sumó el
  `?status=` y sacó de acá la tarjeta y `ConnectionStatusChip` (ver "De T-INT-43"). De `context/07
  §5.2` faltan el logo (el catálogo no lo trae), el último evento (SPEC-07), el acceso a "Cobrar" y el resumen del día
  (SPEC-06). Cuando exista T-INT-45, el vacío puede ofrecer "Conectar" a quien tenga la acción. El componente `HomeEmpty`
  (T-PLT-31) ya no se muestra, porque su texto ("Todavía no hay nada para mostrar") contradecía a las tarjetas: de su
  archivo solo se usa `HOME_TITLE`. Falta borrarlo; `HomeEmpty.test.tsx` es la evidencia de AC-PLT-28 y `design.md
  §3.3.2` de 00 lo nombra.
- **De #270 (T-INT-51):** `useIntegrations.ts:43`: el corte por página vacía no tiene test (`useBranches.ts` usa el mismo
  patrón). `IntegrationStatusCards.tsx:130`: si falla la lista de empresas, el esqueleto no termina y "Reintentar" aparece
  solo en el selector, como en `BranchesTable`. `IntegrationStatusCards.tsx:135`: el `h2` de `EmptyState` queda dentro de una
  sección que ya tiene un `h2`. Para el dueño, sin apuro: el vacío "Todavía no conectaste ningún proveedor" (spec §14) no es
  exacto si todas están desconectadas.
- **De T-INT-43:** la tarjeta (`IntegrationCard`, `CardField`, la grilla y el esqueleto) y `ConnectionStatusChip` salieron de
  `IntegrationStatusCards.tsx` y las usan Inicio y Configuración; los tests de Inicio solo suman el nombre accesible de la tarjeta. `useIntegrations(orgId,
  filter = "all")` pide `?status=` y su clave es `['org', orgId, 'integrations', 'list', filter]`: para invalidar todas las
  listas tras una mutación (T-INT-45, T-INT-46, T-INT-48), usar el prefijo `['org', orgId, 'integrations']`. La pantalla
  pide la lista recién cuando `allowed_actions` de la empresa trae `integration_provider.list`, porque `GET
  /api/integrations/` responde `200` con el resumen a todos los roles; si esas acciones no cargan, muestra el error con
  "Reintentar", no "sin permiso". Dónde se engancha lo que falta (también en el comentario de `IntegrationsScreen.tsx`):
  "Conectar proveedor" (T-INT-45), junto al filtro y como `action` del vacío de "Todas", solo si `allowed_actions` de la
  empresa trae `integration.create` (no con `integration_provider.list`, que es de lectura y también llega con la empresa
  suspendida): el dueño decidió Q-447 a) (2026-12-16) y `allowed_actions` de la empresa va a traer `integration.create`,
  `branch_link.create` y `cash_register.create` (T-TEN-41); el enlace al detalle (T-INT-46), en `ConfiguredCard`. Reglas de UI inferidas, a fijar en la próxima
  edición de `design.md §3.9`: el filtro suma "Todas" y arranca ahí (el vacío de spec §14 solo se muestra con ese filtro;
  los otros dicen "No hay integraciones activas/inactivas/desconectadas"); sin ninguna prueba, la fecha dice "Sin
  verificaciones"; la fecha va en hora de Buenos Aires (`formatDateTime`), no en la zona horaria de la empresa; la carga son
  tarjetas fantasma con el título visible, y `PageSkeleton` queda en el `loading.tsx` de Configuración. Archivos fuera de la
  ficha: `IntegrationStatusCards.tsx`, `integrations.test-helpers.ts`, `SettingsSectionList.tsx` y su test,
  `branches.test-helpers.ts` (tipo `OrganizationAction`) y, porque el smoke exige nombrar cada página nueva,
  `scripts/smoke_pages.py` con `test_smoke_pages.py` y `smoke_stack_fakes.py`. Falta verla en un navegador real.
- **De T-INT-45:** para T-INT-46 y T-INT-48. Archivos fuera de la ficha: `components/CreateIntegrationSteps.tsx` (los tres
  pasos), `lib/create-integration-form.ts` (valores y esquema), `lib/create-integration-refusal.ts` (qué paso, campo y texto
  toca cada error), `lib/connection-messages.ts` (la ficha de T-INT-46 la lista como nueva: ya existe, con los `reason` del
  alta; le faltan `account_mismatch`, `account_already_connected` y `provider_auth_error` de la prueba a pedido),
  `lib/form-resolver.ts` (`zodResolver`, que respeta la ruta completa del error), `IntegrationsScreen.tsx` (los botones) y sus
  tests. El diff pasa de las ~300 líneas. `useCreateIntegration` devuelve el resultado solo por `mutateAsync`: el `reset()` de
  `onSettled` borra `data` y `error`; suma `networkMode: "always"`, porque el modo por defecto deja la mutación en pausa sin
  red, con las credenciales en memoria, y la manda sola al volver. T-INT-48 tiene que repetir las dos cosas. Reglas de UI
  inferidas, a fijar en la próxima edición de `design.md §3.9`: ante un error que se puede corregir (datos, nombre, cuenta ya
  conectada, credenciales rechazadas, sin respuesta) los secretos **quedan** en el formulario abierto, solo en memoria; se
  vacían al conectar, al cerrar, al salir de la pantalla, al cambiar de proveedor y ante un error sin reintento posible
  (`403`, suspendida, sin membership, sesión vencida). Ningún texto del backend se muestra salvo el `title` de un código sin
  texto propio. Sin red, con un `5xx` (salvo `organization_busy`) o con una respuesta fuera del contrato no se dice que
  falló, porque pudo guardarse: se pide mirar la lista. Un solo ambiente viene elegido. El aviso de "guardada sin poder
  probar" dice que se pruebe más tarde, pero "Probar conexión" recién llega con T-INT-46. Un `reason` nuevo del motor se lee
  como "una respuesta que no pudimos interpretar". Falta verla en un navegador real y con un lector de pantalla.
  Correcciones de la revisión, con más archivos fuera de la ficha: `components/SchemaFields.tsx` (de T-INT-44): el input
  de un campo `secret` deja de ser controlado, porque React copia el `value` de un input controlado (también
  `type="password"`) a su atributo y el secreto quedaba en el `outerHTML`; el formulario lo sigue guardando y el
  componente solo lo escribe en la propiedad `value` (vuelve al redibujar el paso y se vacía con un `reset`), con la
  etiqueta encogida a mano. `lib/form-resolver.ts`: `flatZodResolver` se unifica en `zodResolver`, porque sus usos
  (`modules/tenancy/lib/company-form.ts`, `invite-form.ts` y `SchemaFields.test.tsx`, que también cambian) tienen
  esquemas planos, con rutas de un segmento, y no dependían de truncarla; la mención de `flatZodResolver` en "De T-INT-44"
  queda como historia. `CreateIntegrationDialog.tsx` pierde el `key={step}` del botón de envío: ningún test ni
  comportamiento lo necesitaba (el título de cada paso toma el foco y el botón es `submit` en los dos pasos). Reglas de UI
  para la misma edición de `design.md §3.9`: (1) un campo secreto nunca es un input controlado ni lleva su valor en un
  atributo del DOM; (2) si un envío de este diálogo con el mismo nombre (sin distinguir mayúsculas, como el backend) tuvo resultado incierto, un `409 conflict`
  posterior no pide otro nombre: dice que probablemente sea la del intento anterior y que se revise la lista antes de
  volver a conectarla (no afirma que se guardó); (3) el texto del resultado incierto aclara que cerrar la ventana no
  cambia lo que se haya guardado, pero descarta los datos cargados.
- **De T-INT-46:** para T-INT-47 y T-INT-48. Archivos fuera de la ficha: `components/IntegrationDetailSections.tsx` (los datos,
  para no pasar de 400 líneas), `lib/integration-paths.ts` (ruta del detalle y validación del id), `lib/problem.ts`
  (`ApiError.retryAfter`, los segundos de `Retry-After`; ningún código lo leía), `IntegrationCard.tsx` (`href` del nombre y
  `ActivityChip`, que reusa el detalle), `IntegrationsScreen.tsx` (el enlace de la tarjeta), `CreateIntegrationDialog.tsx` y
  `useIntegrationMutations.ts` (el aviso "guardada sin poder probar" enlaza al detalle, con el `id` del `201`) y, por la página
  nueva, `scripts/smoke_pages.py` (`SAMPLE_URLS` y `/configuracion/integraciones/sample`) con `test_smoke_pages.py` y
  `smoke_stack_fakes.py`; más tests. Dónde se enganchan: T-INT-48 junto a "Probar conexión", T-INT-47 (`WebhookKeyPanel`)
  después de los campos (anotado en `IntegrationDetailScreen.tsx`); el detalle no muestra `webhook_route_key` ni
  `disconnect_blocked_reason`. `connection-messages.ts` cubre los `reason` de `connection_test_failed` y de
  `provider_rejected`, los del motor que una prueba guarda y `account_mismatch`/`account_already_connected`; **no** los de
  `resource_inactive` y `branch_link_required` (`integration_inactive`, `branch_inactive`, `missing`, `inactive`): son de
  T-INT-49/T-INT-50, no de una prueba. Reglas de UI inferidas, a fijar en `design.md §3.9`: el detalle se pide solo con
  `integration_provider.list` en la empresa, y una respuesta sin `management` es "sin permiso" (no un detalle a medias); un id
  que no es UUID no se pide (es "no existe"); los nombres de los campos salen del catálogo y, sin él (Q-422 a)), se muestran
  como los nombra el backend; un valor que el esquema marca `secret` no se muestra aunque venga en `public_fields`; sin red o
  con un `5xx` (salvo `organization_busy`) el resultado de la prueba es "no sabemos", no un fallo; el `429` dice cuántos
  segundos esperar si `Retry-After` trae segundos; la prueba no gana el foco si la persona lo movió. Correcciones de la
  revisión previa: "no sabemos" se muestra como aviso (`warning`), no como error; el texto de `too_many_resources` ya no manda
  a cargar la referencia a mano (Q-438 a)); `untestedConnectionText` (guardada sin poder probar) dice solo qué pasó, sin "Probá
  de nuevo", que se leía como volver a cargarla. `pytest scripts/tests`
  da 1 fallo ajeno a esta tarea en este Windows (`test_AC_PLT_26_pip_audit_is_isolated_from_planted_modules`, lectura de una
  ruta con "ó"). Falta verla en un navegador real y con un lector de pantalla.
- **De T-INT-47:** archivos fuera de la ficha, consecuencia directa: `hooks/useIntegration.ts` (`useRegenerateWebhookKey`:
  una vez por pulsación, `networkMode: "always"`, `gcTime: 0` y `reset()`; la clave nueva entra solo en el detalle en caché
  y se releen las integraciones y los `allowed_actions` de la empresa), `IntegrationDetailScreen.tsx` (lo engancha después
  de los campos; "Regenerar" solo con `integration.regenerate_webhook_key` en el `allowed_actions` de la integración),
  `IntegrationDetailScreen.test.tsx` (el detalle ya muestra el identificador y "Copiar", que lee y no es una acción: queda
  aun suspendida o desconectada) e `integration-detail.test-helpers.ts` (respuesta de la ruta de regenerar). Reglas de UI
  inferidas, a fijar en `design.md §3.9`: la confirmación avisa que el identificador actual deja de funcionar en el momento
  y que hay que actualizar la URL de notificaciones del panel del proveedor con el nuevo; no se cierra mientras se regenera; sin red o con un `5xx`
  (salvo `organization_busy`) es "no sabemos si se regeneró" (aviso, no error: el identificador que se ve puede estar viejo);
  después de cerrar la confirmación el aviso sigue en el panel hasta que el detalle se relea bien (`doubtful` de
  `useRegenerateWebhookKey`); "Identificador copiado" se quita al abrir la confirmación y si cambia la clave. **Q-448 a), decidida por el dueño
  (2026-12-18):** la pantalla muestra solo el identificador, sin URL. **Q-449 a)** (`Cache-Control: no-store` en las
  respuestas que traen la clave): lo aplica T-INT-54. Falta verla en un navegador real y con un lector de pantalla.
- **De T-INT-48:** archivos fuera de la ficha, consecuencia directa: `hooks/useIntegrationLifecycle.ts` (las cuatro rutas y
  `useIntegrationAction`: una vez por pulsación, `networkMode: "always"`, `gcTime: 0` y `reset()`, y se releen las integraciones
  y los `allowed_actions` de la empresa), `lib/integration-action-errors.ts` y su test (textos fijos por `code`/`reason`/campo;
  el test de la lib se escribió después de la lib, los de los diálogos antes), `IntegrationDetailScreen.tsx` (los engancha junto a
  "Probar conexión"), `IntegrationDetailScreen.test.tsx` (una desconectada ofrece "Reactivar con credenciales nuevas") e
  `integration-detail.test-helpers.ts` (las rutas nuevas). **Secreto en el DOM:** con el
  `SchemaFields` de T-INT-45 el input de un secreto no es controlado y el valor no queda en ningún atributo mientras el diálogo
  está abierto (`test_RN_INT_04_the_secret_is_in_no_attribute_while_the_dialog_is_open`). Reglas de UI inferidas, a fijar en
  `design.md §3.9`: el formulario arranca vacío, sin el campo público que muestra el detalle; sin el proveedor en el catálogo no se
  piden credenciales; un error corregible deja los valores en el formulario abierto; `403`, suspendida, `404`, `invalid_transition`
  y `name: taken` vacían el formulario y solo dejan cerrar; sin red, con un `5xx` (salvo `organization_busy`) o con un `2xx` fuera
  del contrato es "no pudimos confirmar", nunca fallo ni éxito, y un `conflict`/`invalid_transition` después de eso dice que quizás
  ya se hizo y no ofrece repetir; los diálogos no se cierran en vuelo; "Reactivar" de una desconectada va por el formulario de
  credenciales y el de una inactiva por la confirmación sin cuerpo. Correcciones de la revisión previa: el diálogo de
  credenciales conserva el modo con que se abrió (una reactivación incierta que sí se guardó lo volvía "Reemplazar", y al
  revés); `CredentialsDialogState.test.tsx` (nuevo, por C-14) cubre los dos casos y que el formulario se vacía al cerrar o
  salir; la confirmación de "Reactivar" ya no promete que vuelve a admitir cobros. **Fuera de la ficha, sin hacer:** RF-INT-04 también pide
  "Editar" (`PATCH` de nombre y configuración, T-INT-30); lo hace T-INT-55 (Q-450 a)).
  Falta verla en un navegador real y con un lector de pantalla.
- **De #282 (T-INT-47), revisión (cubierto el 2026-12-22 por #293):** ningún test fija que el aviso del panel salga solo ante un resultado incierto: marcarlo con
  cualquier error (`onError` de `useRegenerateWebhookKey`) deja la suite verde.
- **De #283 (T-INT-48), revisión (cubierto el 2026-12-22 por #293):** ningún test fija que el mensaje de éxito use el modo con que se abrió el diálogo
  (`setSaved({ mode: opened, result })` en `CredentialsDialog.tsx`); solo se vería al reintentar con éxito después de un
  resultado incierto que cambió el estado.
- **De T-INT-55:** archivos fuera de la ficha, consecuencia directa: `lib/edit-integration-form.ts` y
  `lib/edit-integration-errors.ts` (con sus tests); `lib/create-integration-form.ts` (la regla del nombre, exportada para no
  repetirla); `IntegrationDetailSections.tsx` (exporta cómo se muestra un valor guardado); `IntegrationDetailScreen.test.tsx`
  (el botón nuevo en una lista de botones). El diff pasa de las ~300 líneas. La lógica se escribió antes que los
  tests; estos se corrieron en rojo antes de enganchar "Editar" en el detalle. Reglas de UI inferidas, a fijar en `design.md §3.9`:
  se manda solo lo que cambió (`name`, `configuration` o los dos); `configuration` va siempre completa y, si no se tocó, no se
  valida ni se manda, para que un valor viejo que el esquema ya no acepta no impida renombrar. Sin el proveedor en el catálogo, o si el
  esquema marca como secreto un campo de la configuración, solo se cambia el nombre.
  **Edición simultánea:** el contrato no trae versión ni `ETag`. La pantalla vuelve a leer la integración justo antes del
  `PATCH` y, si lo que iba a pisar ya no es lo que mostró al abrir, no manda nada, avisa con los valores de ahora y pide
  guardar de nuevo. Queda sin cubrir el instante entre esa lectura y el `PATCH`; cerrarlo exige un control de versión en
  el backend (seguimiento del contrato). Falta verla en un navegador real y con un lector de pantalla.
  **Corrección de la revisión previa:** un dato guardado que el esquema no declara se borraba sin aviso al cambiar la
  configuración (reenviarlo daría `unknown_field`). Ahora, antes de mandar, la pantalla nombra esos datos (nunca su valor) y pide
  aceptarlo con una casilla; vale también para los que trae la relectura previa al `PATCH`. Cambiar solo el nombre no
  avisa ni los toca. El catálogo se vuelve a leer al abrir el diálogo (`useProviderCatalog`, opción `fresh`). Ningún texto
  afirma que no se guardó nada, porque un intento anterior incierto pudo guardarse. `schema-to-zod.ts` manda un `decimal` sin ceros a
  la izquierda, como lo guarda el backend.
  El formulario pasó a `components/EditIntegrationForm.tsx`; tests nuevos en `EditIntegrationDialogState.test.tsx` y
  `hooks/useIntegrationLifecycle.test.tsx` (sin red, la acción falla en el momento y no se manda después).
  **Q-452 decidida a) por el dueño (2026-12-22)** (datos guardados cuando un adaptador cambia su esquema: los migra quien lo cambia). El
  detalle (`rowsOf` en `IntegrationDetailSections.tsx`, de T-INT-46) muestra hoy el valor de esos datos con el nombre técnico:
  se guardaron como no secretos, pero sin esquema no se puede confirmar; resolverlo junto con Q-452. **Diseñado en la
  spec 1.0.10** (`design.md §12`): el backend manda solo datos migrados o, si fallan, los declarados no secretos (H-11 se
  cierra sin tocar la pantalla); el aviso de "Editar" queda como red. Tareas `T-INT-56..61`.
- **De T-INT-50:** archivos fuera de la ficha, consecuencia directa: `lib/cash-register-form.ts` y
  `lib/cash-register-errors.ts` (con su test); `components/ProviderReferenceFields.tsx` (modo, referencia a mano e
  importar: salió de `BranchLinkStoreField.tsx`, que ahora lo usa, igual que la Caja); `hooks/useProviderLookups.ts`
  (`useProviderPos`); `BranchLinkCard.tsx`, `BranchLinksPanel.tsx` y `BranchDetailScreen.tsx` (enganchan `CashRegistersTable`
  y pasan `cash_register.create`); `tenancy/components/BranchesTable.tsx` y su test (sin el aviso de que las cajas no
  están disponibles); `branch-detail.test-helpers.ts`. El diff pasa de las ~300 líneas. Los tests se corrieron en rojo antes del
  código. Las escrituras usan `useBranchLinkAction`. Reglas de UI inferidas, a fijar en `design.md §3.9`: las Cajas de la
  sucursal se piden una sola vez y cada vínculo activo muestra las suyas, activas o no; "Crear caja" queda deshabilitado con
  el motivo si la sucursal o la integración no están activas o el proveedor no está disponible; ningún modo viene elegido
  cuando hay más de uno; editar cambia solo el nombre; reactivar con el nombre ocupado dice que hay que cambiar uno de los
  dos; si el vínculo deja de estar activo con un diálogo abierto, la tabla se va y el diálogo queda con su mensaje.
  **`409 conflict` al crear:** el contrato usa el mismo código para el nombre ocupado y para un punto de venta que ya está en
  otra Caja (también inactiva o renombrada), y los distingue solo en el `detail`, que no se muestra: el texto dice los dos
  casos. Un `reason` en ese `409` permitiría uno exacto (seguimiento del backend). `too_many_resources`: el texto común ("podés
  crear uno nuevo") se usa solo al buscar; como rechazo del alta hay uno propio, porque podría ser eso mismo lo que se intentó.
  Correcciones de la revisión previa: la Caja dice "Habilitada" o "No habilitada" (con las cosas que tienen que estar activas), no
  "Admite cobros nuevos": `is_usable` no mira credenciales inválidas, cuenta sin confirmar ni proveedor no disponible.
  **Seguimiento del contrato (backend):** la descripción de `is_usable` en `openapi.yaml` ("Si admite cobros nuevos") tiene la
  misma imprecisión. Sobre un vínculo sin local, si el proveedor gestiona puntos de venta, "Crear caja" queda deshabilitado con el motivo: el
  backend siempre rechaza crear e importar ahí (Q-442 a)). Un
  `conflict` después de un resultado incierto se toma como "puede que ya esté creada" solo si repite el nombre o el punto
  de venta enviado; `nameKey` pasó de `CreateIntegrationDialog.tsx` a `lib/uncertain.ts`. El texto del nombre inválido ya no
  inventa una regla. Tests nuevos en `CashRegisterDialogState.test.tsx`.
  Falta verla en un navegador real y con un lector de pantalla.
  Correcciones de otras tareas, en un commit aparte: el resultado incierto de "Conectar proveedor"
  (T-INT-45) se muestra como aviso (`warning`), no como error; `isUncertain` queda una sola vez, en `lib/uncertain.ts`
  (estaba en `create-integration-refusal.ts`, en `integration-action-errors.ts` y escrita a mano en
  `connection-messages.ts`). **Seguimiento del contrato (backend):** la descripción de regenerar el identificador de
  webhooks en `openapi.yaml` todavía dice "pegar la URL nueva"; con Q-448 a) corresponde "actualizar la URL de notificaciones
  con el identificador nuevo".
- **De #285 (T-INT-50), revisión (cubierto el 2026-12-22 por #293):** ningún test cubre más de un intento incierto al crear una Caja: si solo se recuerda el
  último (`setUncertainSent` en `CashRegisterDialog.tsx`), la suite queda verde. Falta un caso con dos envíos inciertos de
  nombres distintos y un `conflict` al volver al primero.
- **De T-INT-49:** para T-INT-50. Archivos fuera de la ficha, consecuencia directa: `components/BranchLinkCard.tsx` (un
  vínculo) y `BranchLinkStoreField.tsx` (modos y referencia), por C-14; `components/ConfirmActionDialog.tsx` (confirmación
  genérica); `lib/branch-link-form.ts` y `lib/branch-link-errors.ts`; `tenancy/hooks/useBranch.ts` y
  `tenancy/lib/branch-paths.ts`; `hooks/useProviderCatalog.ts` (no se pide con empresa `null`: operator y viewer no leen el
  catálogo); por la página nueva, `scripts/smoke_pages.py` con sus tests; más tests. El test de `branch-link-errors` y los de los
  componentes se corrieron en rojo antes del código. Dónde se enganchan las Cajas: `CashRegistersTable` al final de
  `BranchLinkCard`, solo en un vínculo activo (anotado ahí, sin botón); al hacerlo hay que quitar el aviso "Las cajas de cada
  sucursal todavía no están disponibles" de `BranchesTable.tsx`. `useProviderLookups` pide `provider-stores` solo al apretar
  "Buscar locales", sin reintento, y `provider-pos` se suma ahí. Reutilizables: `ConfirmActionDialog` (lo usan los vínculos y
  el ciclo de vida de una integración: `IntegrationLifecycleDialogs.tsx`, de T-INT-48, dejó su copia, y su test cambió solo de
  dónde salen los textos) y `lookupErrorText`. `too_many_resources` usa el texto común de `connection-messages.ts`.
  `settings/settings-sections.ts` ("Sucursales y cajas" → módulos `02` y `04`, en la ficha) arrastra el cambio de
  `SettingsSectionList.test.tsx`, que no está en ella. Reglas de UI inferidas, a fijar en `design.md §3.9`: se ofrecen solo las
  integraciones activas, con proveedor disponible y sin vínculo con la sucursal (un vínculo desactivado se reactiva); ningún modo
  viene elegido; con la sucursal inactiva "Vincular integración" queda deshabilitado con el motivo; `503 provider_unavailable`
  dice que no se guardó (lo asegura el contrato) y no es un resultado incierto; `resource_inactive`, modo no admitido y nombre de
  sucursal vacío para el proveedor (Q-441 a)) solo dejan cerrar; a operator y viewer los datos del vínculo se les muestran con el
  nombre del campo, sin etiqueta, porque su rol no lee el catálogo. Correcciones de la revisión previa: que un intento quedó
  sin respuesta se recuerda por integración en el diálogo (se perdía al elegir otra y volver); la confirmación de reactivar un
  vínculo ya no dice que la sucursal "vuelve a usar" la integración; `ConfirmActionDialog.test.tsx` (nuevo) cubre severidad y
  foco. Falta verla en un navegador real y con un lector de pantalla.
- **De #256 (T-INT-36):** `operation` la declara quien llama: una sesión abierta con otra operación (p. ej.
  `GET_CHARGE`) entrega el adaptador completo y nada impide llamar a `create_charge()` sin `NewChargeLock`. Viene de la
  interfaz de §3.7; SPEC-06 tiene que cerrarlo (un solo punto que cree el cobro, o un adaptador acotado a la operación).
  `test_session_new_charge.py` quedó justo en 400 líneas: el próximo agregado obliga a dividirlo.
- **De T-INT-34:** el diseño no dice con qué versión nace el juego de una reactivación: es una fila nueva con
  `version=1`, como la que borró la desconexión (un contador monótono exige una columna en `Integration`, o sea una
  migración y un cambio de §5). El reemplazo y la prueba a pedido ya comparan el `id` del juego además de la versión
  (cierra "De #251"; sin eso, el resultado del juego viejo dejaba `conectada` y confirmada una reactivación sin
  confirmar, AC-INT-45). (1) `report_provider_auth_error` (`auth_failure.py`, `provider_gateway.py`), **cerrado**: el
  reporte lleva el `id` y la versión del juego que leyó la sesión y solo aplica si los dos siguen vigentes, así que un
  `ProviderAuthError` del juego viejo ya no marca `credentials_invalid` el nuevo. (2) `NewChargeLock` (T-INT-35/36),
  **cerrado en `T-INT-53`** (Q-439 a), spec 1.0.3): lleva el `id` del juego además de la versión y la sesión compara
  los dos. Reglas inferidas a fijar
  en §4.3: en `reactivate/` decide la clave `credentials`, también con `null` (`409 invalid_transition` si no está
  desconectada; `required` si lo está); el nombre se mira después de validar el juego; "cambió el estado" compara también
  `disconnected_at` y `account_id`; no se mira el feature flag del proveedor (como en el reemplazo). §6.1 no lista el
  `409 conflict` de §4.3 en `reactivate/`. El ciclo de vida pasó a `api/integration_lifecycle.py` y usa `strict_body` de
  `integration_actions.py`; `_create_body` (`api/integrations.py`) sigue con su copia. `services/integration_lifecycle.py`
  queda en 376 líneas. `IntegrationChangedMeanwhile` (`errors.py`) y `CredentialsReplacedMeanwhile` son el mismo `409
  conflict`: unificarlos. El caso cross-tenant de `reactivate/` usa ahora una desconectada con credenciales. Para
  T-INT-48: las tres rutas leen el cuerpo, así que uno que no sea JSON da `415`; sin cuerpo o con `{}` funcionan.
- **De #257 (T-INT-34):** `strict_body` está en `api/integration_actions.py` y lo importan las rutas del ciclo de vida:
  va en `api/base.py`, y `_create_body` (`api/integrations.py`) debería usarlo. `IntegrationChangedMeanwhile` y
  `CredentialsReplacedMeanwhile` están duplicados: dejar uno solo. `design.md` quedó atrás del código y hay que ponerlo
  al día con entrada en el Historial: §4.3, §4.4 y §4.7 (el `id` del juego además de la `version`), §4.3 (`disconnected_at` y
  `account_id` en el re-chequeo y las reglas inferidas de "De T-INT-34") y §6.1 (`409 conflict` en `reactivate/`). Un
  proveedor quitado del registro da `500` también en `reactivate/` (Q-422 a)), como en el reemplazo.
  `services/integration_lifecycle.py` está en 376 líneas: partirlo antes de sumarle otro caso de uso.
- **De T-INT-37:** el alta vive en `services/create_branch_link.py` y no en `services/branch_links.py` (habría quedado en
  359 líneas; regla de ~300 de esta lista), con un tercer archivo de tests (`test_create_branch_link_conflicts.py`).
  Para T-INT-38: `errors.py` ya tiene `ResourceInactive`, `CapabilityMissing`, `OperationRejected`,
  `OperationUnavailable` (`Retry-After: 2`, inferido) y `provider_refused(error)`, la única traducción de los errores
  del motor (sirve también a `provider-stores`/`provider-pos` y a T-INT-39/40); faltan sus títulos en
  `problems.py::TITLES` e `integration_without_credentials`. Los errores de datos salen como `data.<campo>`. Para
  T-INT-39: un vínculo `manual` guarda solo referencias que `ProviderRef` acepta; uno `none` guarda `store_ref`
  vacía, pero ahora solo existe sin `POS_MANAGEMENT` (Q-438 a)), donde la Caja no llama a `ensure_pos` ni `list_pos`:
  "De #218" queda solo para un vínculo anterior a que su adaptador declare la capacidad. Para T-INT-41/42: log nuevo `integrations.branch_link_not_saved` (§11.1 lo pide, falta en
  §3.10) y `@audit_trigger` de `branch_link.created` en `create_branch_link`. Reglas inferidas a fijar en §4.6/§6.2:
  orden `404` → modo y capacidad → datos → actividad → unicidad; `store_ref` en `create`/`none` → `unknown_field`;
  referencia no listada → `invalid`. **Q-438 a) aplicada:** con `POS_MANAGEMENT`, `manual` y `none` → `store_mode`:
  `not_available`. **Q-437 a) aplicada:** `domain/names.py::provider_name` (la regla sale de `require_text` del motor)
  limpia el nombre que va a `ensure_store`; T-INT-39 la reusa en `ensure_pos`. **Q-441 a)** (decidida, design §4.6): SPEC-02 admite una `Branch`
  cuyo nombre es solo de esos caracteres (p. ej. U+200B) y limpio queda vacío: el modo `create` responde
  `400 validation_error` en `branch_id` (`invalid`) sin llamar al proveedor (en la Caja, `name`).
- **De T-INT-39:** el alta vive en `services/create_cash_register.py` (en `services/cash_registers.py` habría pasado de
  ~300 líneas) y lo común con el alta del vínculo salió a `services/provider_resources.py`, sin cambiar los tests de
  T-INT-37. Para T-INT-40: `create_cash_register(ctx, *, branch_id, integration_id, name, mode, provider_ref)` devuelve la
  fila sin la anotación que pide `is_usable`: releerla con `get_cash_register`; `BranchLinkRequired` ya está en
  `errors.py`, falta su título en `problems.py::TITLES`; `provider-pos` puede usar `provider_refusals()`. Para T-INT-41/42:
  log nuevo `integrations.cash_register_not_saved` (falta en §3.10) y `@audit_trigger` de `cash_register.created` en
  `create_cash_register`. Q-437 a) y Q-438 a) aplicadas: `ensure_pos` recibe `provider_name(name)` (`pos_key` sale del
  nombre de la Caja, sin limpiar) y `manual` con `POS_MANAGEMENT` → `mode`: `not_available`. **Q-441 a)** y
  **Q-442 a)** aplicadas (design §4.6), sin llamar al proveedor ni guardar: un nombre que queda vacío al limpiarlo, en
  modo `create` → `400 validation_error` en `name` (`invalid`); `create`/`import` sobre un vínculo sin Store → `400` en
  `mode` (`not_available`), `_require_store` (cierra "De #218"). Reglas inferidas a fijar en §4.6/§6.2: orden `404` → modo, capacidad, referencia y nombre →
  actividad → vínculo → Store → unicidad; `provider_ref` en `create` → `unknown_field`; referencia no listada →
  `invalid`. El `409 conflict` de nombre y el de `provider_ref` se distinguen solo por el `detail`, como en el vínculo;
  el segundo cubre el nombre viejo de una Caja renombrada o inactiva (#176).
- **De T-INT-38:** **cierra el hallazgo de #261** sobre los textos que la base no puede guardar (daban `500`): `is_storable` (`domain/field_validation.py`) rechaza como `invalid` un texto con
  U+0000 o que no es UTF-8 válido en credenciales, configuración y datos del vínculo, y ningún otro carácter; `store_ref` ya
  lo rechazaba `ProviderRef`. Una clave así en el cuerpo es un `unknown_field` sin nombre en `strict_body`. Lo mismo el
  `name` de una integración (`POST`/`PATCH`) y de una Caja (`clean_name`, que valida también el alta): `invalid`; y una
  clave así en `POST`/`PATCH` de una integración. Queda con `500` una clave con un sustituto suelto en los cuerpos que pasan
  directo por `unknown_field_errors` (el `PATCH` de una Caja y los de SPEC-02). Para T-INT-40:
  `services/provider_lookup.py::_listed` y `api/serializers/provider_lookup.py` sirven a `provider-pos`; falta el título de
  `branch_link_required`. `allowed_actions` del vínculo no suma `integration.provider_lookup` todavía: decidirlo con
  `provider-pos`. Reglas inferidas a fijar en §4.6/§6.1: en las listas, `404` → `capability_not_supported` →
  `integration_without_credentials` → proveedor; una integración inactiva con credenciales sí lista; las ids mal formadas
  se responden antes que el resto del cuerpo. **Q-444 a) aplicada:** `ProviderLookupThrottle` cuenta en
  `view.integration_id()`; la vista de `provider-pos` tiene que devolver ahí la integración de su vínculo. Para SPEC-05:
  `require_text` del motor admite un sustituto suelto en el nombre de un Store, y la lista respondería `500`.
  **De su revisión:** `POST`/`PATCH /api/branches/` de SPEC-02 da `500` con U+0000 o un sustituto suelto en `name`
  (`tenancy/services/branches.py:93`): arreglarlo en 02. El detalle "no se guardó nada" de `OperationRejected` y
  `OperationUnavailable` (`errors.py`) también sale en las listas, donde no se iba a guardar nada.
- **De T-INT-40:** el `500` de una clave con un sustituto suelto queda cerrado también en el `PATCH` de una Caja; siguen los
  cuerpos de SPEC-02. Las rutas de `provider-stores` y `provider-pos` comparten contador (Q-444 a)). `allowed_actions` del vínculo
  y de la integración **no** suman `integration.provider_lookup`: solo nombran lo que cambia el recurso (ningún `READ`), y
  quien puede crear una Caja o un vínculo puede leer las listas; confirmarlo en §6.5. **Q-446 a)** (decidida):
  `provider-pos` sobre un vínculo sin Store responde `200 []` sin llamar al proveedor. Las reglas de las listas
  (orden de errores, qué pasa con un vínculo o una integración inactivos) quedaron en design §6.1. La suite
  cross-tenant crea en el fake el Store del vínculo sembrado y le da credenciales a su integración.
- **De #260 (T-INT-53):** `selectors/credentials.py:48` (anterior a ese PR): sin juego, `read_stored` hace una segunda
  consulta. Si una reactivación confirma entre las dos, la sesión de un cobro nuevo da `inactive` en vez de
  `credentials_changed`. Falla cerrado, sin descifrar ni llamar al proveedor; a mirar en SPEC-06 si reintenta según el motivo.
- **De T-INT-44:** para T-INT-45, T-INT-48 y T-INT-49. `SchemaFields` es de react-hook-form y recibe `control` y,
  opcional, `section` (`credentials.<campo>`, el mismo nombre que da el backend en `errors[].field`, así que alcanza con
  `setError`). `flatZodResolver` (`lib/form-resolver.ts`) solo sirve para un formulario de campos planos: uno con
  secciones (alta) necesita un resolver que respete la ruta completa del error. Los errores de toda la sección
  (`credentials`, `non_field_errors`: `unknown_field`, `too_large`) no tienen campo y los muestra el diálogo. Los valores
  del formulario son texto y arrancan con `initialSchemaValues`. Reglas de UI que el diseño no fija: un `boolean` es una
  lista Sí/No (más "Sin especificar" si es opcional), para no tomar "sin responder" por "No"; las `choices` se muestran
  con su valor, porque `FieldSpec` no trae texto para cada una; un decimal con coma se rechaza con un aviso, sin
  convertirlo. Diferencias con `validate_section`: una `pattern` que JavaScript no lee igual (`(?i)`, `(?P<…>)`, `\A`,
  `\b`, referencias hacia atrás, `[^\W]`, entre otras) la decide solo el backend; un entero que no entra exacto en un
  número JSON de JavaScript (más de 2^53 - 1) se rechaza en el cliente; los topes de 32 campos y 16 KiB los decide el
  backend.
- **De #262 (T-INT-44):** `schema-to-zod.ts:68`: un `$` en medio de una `pattern` calza en Python antes de un salto de
  línea final y en JavaScript no; debería decidirla el backend (hoy ninguna lo usa). `SchemaFields.tsx:60`: una `choice`
  opcional con un valor guardado que ya no se ofrece se ve vacía y "Sin especificar" no la borra: resolver antes de la
  primera pantalla que precargue configuración o datos del vínculo. `SchemaFields.tsx:52`: si alguien precarga un secreto, se
  borra lo tipeado cuando coincide con él. `schema-to-zod.ts:44`: escribir los espacios Unicode como `\u….`.
- **De T-INT-42:** `DESIGN_6_1` (`tests/cross_tenant/test_integrations_routes.py`) copia la tabla de design §6.1: una ruta nueva
  de 04, o una que cambia de acción, la actualiza en el mismo PR, junto con `EXPECTED_EVENT` si escribe. Una acción nueva del
  catálogo necesita su entrada en `DRIVERS` y, si §6.4 le da datos, en `METADATA` (`tests/integrations/test_audit_triggers.py`).
  **Límites:** `OTHER_SOURCES` (los otros servicios que emiten una acción ya cubierta) es una lista a mano; que un emisor nuevo
  figure ahí lo mira la revisión. Los rechazos por ruta corren con el `owner`; los de los demás roles siguen en los tests de
  cada ruta (AC-INT-11, AC-INT-21).
- **De #276 (T-INT-42), revisión (cubierto el 2026-12-22 por #294):** `regenerate_webhook_key` (`services/webhook_key.py:41`) no tiene test de servicio para la
  empresa suspendida: sacar `ensure_writable` sobrevive a `tests/integrations` y `tests/cross_tenant`. Por la API no hay hueco
  (la vista rechaza antes); viene de T-INT-13. `check_operator` (`tests/cross_tenant/harness.py:271-285`) mira solo la foto
  de A, sin eventos ni la foto de B; hoy esa ruta corta antes con 404.
- **De T-INT-41:** el nombre de una clave desconocida se calla solo en el alta, el reemplazo y `reactivate/` (Q-443 a)).
  `strict_body` no tiene valor por defecto: cada ruta elige `name_unknown`, y la que recibe credenciales pasa `False`.
  `check_section` calla por defecto y la sección `credentials` nunca nombra; pasan `True` el `PATCH` y los vínculos.
  `deactivate/`, `disconnect/`, el `PATCH`, los vínculos y las Cajas la siguen nombrando. El alta usa ahora `strict_body` y
  `_create_body` desapareció (cierra esa parte de "De #257"; moverlo a `api/base.py` sigue pendiente). La suite cubre
  también el alta de vínculo y `provider-stores` (incluido el log `branch_link_not_saved`), los textos que la base no
  puede guardar, la cache y las máscaras que dejan ver los primeros o últimos 4 o más caracteres. **Límites de la suite:** no
  cubre Celery, el comando de re-cifrado ni el log HTTP de un adaptador real (el alta de Caja y `provider-pos` los sumó
  T-INT-42); un resto de 4 a 7 caracteres se busca solo como palabra suelta, al principio o al final y con sus mayúsculas;
  no detecta un hash del secreto (la cuenta del `FakeAdapter` es uno); un secreto cargado en `name` o en un campo no
  secreto se guarda y se muestra; y `provider_error_code` acepta un token con forma de código (queda en el atributo del
  error, hoy no llega a logs ni a respuestas): a mirar en SPEC-05.
- **De T-INT-52:** el humo reutiliza `e2e_login.py` y `e2e_tenancy.py` (navegadores, login, alta de la empresa por
  comando, invitación); solo copia `load_config`, para que `--help` no diga "tenancy". Lo hace un `admin` invitado por el
  owner (AC-INT-01 habla de un `admin`). Por HTTP no mira los eventos de auditoría ni las filas: quedan en los tests del
  backend, como en el E2E de tenancy. **Límites:** no importa un POS libre (el `FakeAdapter` solo crea uno con
  `ensure_pos`, para una Caja): el humo crea una Caja en modo `create`, ve su POS en `provider-pos` e importar ese mismo POS
  da `409 conflict` sin crear nada; el import de un POS libre lo cubren los tests de T-INT-39 y T-INT-40. **El mundo del
  `FakeAdapter` vive en la memoria de un proceso:** con los 2 workers de `config/gunicorn.conf.py` el Store del vínculo
  puede quedar en un worker y la Caja ir al otro; en una prueba con 2 workers la Caja dio `409` (lo que da
  `provider_not_found`). Se corrió con `--workers 1 --threads 8` (hilos, porque el login llama al proveedor OIDC falso
  del mismo backend). Afecta también la validación manual de la UI en dev (§14): el dueño decidió
  documentar un proceso con varios hilos (Q-451 a), 2026-12-19), en `infra/README.md` ("El proveedor `fake`"), que también
  explica cómo correr el humo. **No corre en CI**, por la misma razón que los otros E2E (settings de dev; Q-063).
- **De #278 (T-INT-52), revisión:** los chequeos de `scripts/e2e_integrations.py` sin un test que los probara y el token
  sin buscar en las cabeceras de la respuesta quedaron cerrados por Carril O
  (`context/worklog/2026-12-19-fake-provider-dev.md`). El humo no cubre la parte de AC-INT-33 sobre cobros `pending`
  (SPEC-06).
- **De #279 (T-INT-54), revisión (cubierto el 2026-12-22 por #294):** "todas las respuestas" de `design.md §6.1` son las de la vista: las que Django da sin llegar
  a ella (`404` de un id que no es UUID o de una subruta inexistente, `301` por la barra final) no llevan `no-store`; no pueden
  traer el identificador. Precisar la frase en la próxima edición del diseño. Falta un test de un error previo a la acción
  (`401` o `403`) en `test_webhook_key_no_store.py`; la revisión lo comprobó a mano. Q-451 a) (un proceso con hilos para el
  proveedor falso) ya está en `infra/README.md` (Carril O, `context/worklog/2026-12-19-fake-provider-dev.md`).

## Conciliación con git (generada, no editar a mano)

> La genera `python scripts/check_spec_state.py --write` a partir de `git log` y del estado de la tabla de
> resumen. No se edita a mano: el bloque se reemplaza completo.

<!-- check_spec_state:begin -->
| Tarea | PR | SHA | Estado |
|---|---|---|---|
| T-INT-01 | #167 | fc7687d | ✅ |
| T-INT-02 | #168 | 278890f | ✅ |
| T-INT-03 | #169 | bf70b87 | ✅ |
| T-INT-04 | #171 | 92443d2 | ✅ |
| T-INT-05 | #172 | 53798eb | ✅ |
| T-INT-06 | #173 | 97b80f7 | ✅ |
| T-INT-07 | #175 | 079d8f3 | ✅ |
| T-INT-08 | #176 | 3942cf5 | ✅ |
| T-INT-09 | #177 | c4ee284 | ✅ |
| T-INT-10 | #178 | a3638d0 | ✅ |
| T-INT-11 | #185 | 8838e5d | ✅ |
| T-INT-12 | #188 | 6dd9f75 | ✅ |
| T-INT-13 | #189 | 0cf92aa | ✅ |
| T-INT-14 | #190 | 4067cad | ✅ |
| T-INT-15 | #191 | a28c3c1 | ✅ |
| T-INT-16 | #192 | 6e10a08 | ✅ |
| T-INT-17 | #193 | 5f195e1 | ✅ |
| T-INT-18 | #194 | b949442 | ✅ |
| T-INT-19 | #195 | 6503abc | ✅ |
| T-INT-20 | #241 | 1e45113 | ✅ |
| T-INT-21 | #242 | a005a2b | ✅ |
| T-INT-22 | #243 | 6e91f19 | ✅ |
| T-INT-23 | #244 | 94eb98c | ✅ |
| T-INT-24 | #245 | 625f26a | ✅ |
| T-INT-25 | #247 | 05d4810 | ✅ |
| T-INT-26 | #246 | 8b3744a | ✅ |
| T-INT-27 | #248 | 8f222ab | ✅ |
| T-INT-28 | #249 | 1ca7c84 | ✅ |
| T-INT-29 | #250 | 613a270 | ✅ |
| T-INT-30 | #252 | 7e04f55 | ✅ |
| T-INT-31 | #251 | d708159 | ✅ |
| T-INT-32 | #253 | 615b6da | ✅ |
| T-INT-33 | #254 | 4bf4caf | ✅ |
| T-INT-34 | #257 | 5591753 | ✅ |
| T-INT-35 | #255 | 670d247 | ✅ |
| T-INT-36 | #256 | 7477731 | ✅ |
| T-INT-37 | #261 | 0a2b071 | ✅ |
| T-INT-38 | #271 | cf436f9 | ✅ |
| T-INT-39 | #269 | 7a64c07 | ✅ |
| T-INT-40 | #272 | 57265e3 | ✅ |
| T-INT-41 | #274 | 635ae28 | ✅ |
| T-INT-42 | #276 | bda0422 | ✅ |
| T-INT-43 | #275 | a583403 | ✅ |
| T-INT-44 | #262 | 8b27e3a | ✅ |
| T-INT-45 | #277 | 07cdbf6 | ✅ |
| T-INT-46 | #281 | a6eee83 | ✅ |
| T-INT-47 | #282 | 9f58694 | ✅ |
| T-INT-48 | #283 | 47d8af6 | ✅ |
| T-INT-49 | #284 | 0f8b6ad | ✅ |
| T-INT-50 | #285 | a37a1a8 | ✅ |
| T-INT-51 | #270 | 897c742 | ✅ |
| T-INT-52 | #278 | c1c472f | ✅ |
| T-INT-53 | #260 | fed2c9e | ✅ |
| T-INT-54 | #279 | 56b3016 | ✅ |
| T-INT-55 | #286 | 779f494 | ✅ |
<!-- check_spec_state:end -->
