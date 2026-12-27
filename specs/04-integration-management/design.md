---
spec: SPEC-04
estado: Aprobado         # Draft | Aprobado — aprobado por el dueño el 2026-11-27
actualizado: 2026-12-26
---
# Diseño — Módulo de Gestión de Integraciones (integraciones, credenciales, vínculos y Cajas)

> **1.0.15 (2026-12-26; decisiones del dueño el 2026-12-26, H-3 y H-4 de `verification.md`):** Q-422 a) deja de ser
> supuesto. Sin el adaptador registrado, las ocho operaciones de la API que lo buscan (probar la conexión, reemplazar
> las credenciales, reactivar con un juego nuevo, el `PATCH` con `configuration`, crear un vínculo o una Caja y las dos
> listas del proveedor) responden **`409 provider_not_registered`** con un texto fijo, en vez de `500 internal_error`:
> nada escrito ni descifrado, sin eventos y con un log de error nuevo, `integrations.provider_not_registered`.
> `integrations.context_resolved` con `provider_not_registered` pasa de WARNING a ERROR: es la alerta de los caminos
> de SPEC-06 y SPEC-07, que siguen recibiendo `ProviderNotRegistered`. H-4: `report_provider_auth_error` guarda y
> audita `auth_invalid`, el motivo que ya guarda la prueba de conexión, en vez del `provider_auth_error` del motor,
> que queda solo en el log `provider_auth_failure`. Cambio de contrato: código nuevo en `problems.py::TITLES`, `409` en
> el OpenAPI de ocho operaciones y `API_VERSION` menor. Tocan §3.6, §3.9, §3.10, §4.7, §6.1, §6.2, §6.4, §6.5, §9 y
> §11.2. AC-INT-51 nuevo y AC-INT-32 cambia (spec 1.0.15). Tareas `T-INT-64` (backend y contrato), `T-INT-65`
> (backend) y `T-INT-66` (frontend).
> Correcciones editoriales de la revisión de #342 (en `T-INT-64`, sin cambio de comportamiento): §3.6 en las listas
> de cambios de esta versión, §6.2 (`registered_adapter` es nuevo en `T-INT-64`) y §3.10 (los valores de
> `operation` del log `integrations.provider_not_registered`); §9 nombra los dos archivos de tests.
>
> **1.0.14 (2026-12-24; decisión del dueño el 2026-12-24, H-31 y H-32 de `verification.md`):** §3.9, viñeta "Detalle":
> cuándo se quitan el resultado de "Probar conexión" y el aviso del diálogo de credenciales. El resultado se quita
> cuando el detalle se relee con otro estado, nombre, configuración, fecha de las credenciales, identificador de webhooks
> o fecha de desactivación o desconexión, y el aviso del `429` cuando vence la espera. No lo quitan lo que cambia la
> prueba misma ni lo que trae la relectura con que termina, y el resultado que informa la suspensión de la empresa sigue
> a la vista. El aviso de credenciales se quita también cuando termina una prueba pedida desde el detalle. Antes el
> diseño no lo decía y los dos quedaban a la vista aunque otra acción los contradijera (pre-pasada en navegador, pasos 15
> y 20). Solo pantallas: sin cambios en RN, RF, RNF, AC ni contrato.
>
> **1.0.13 (2026-12-24; decisión del dueño el 2026-12-24, Q-457 a), H-16 de `verification.md`):** cuando una operación
> de la API arma el contexto del proveedor y los datos guardados no se pueden llevar a la versión actual
> (`FieldDataOutdated`), responde **`409 field_data_outdated`** con un texto fijo que pide editar la configuración, en
> vez de `500 internal_error`. Sigue fallando cerrado y en el mismo punto (antes de descifrar y de llamar al adaptador);
> el log `field_data_outdated` no cambia; el detalle y los datos del vínculo siguen en `200` con `declared_only`.
> Cambio de contrato: código nuevo en `problems.py::TITLES`, `409` en el OpenAPI de siete operaciones y `API_VERSION`
> menor. Tocan §3.9, §6.1, §6.2, §11.2, §12.3, §12.4 (nuevo apartado "Respuesta por HTTP"), §12.7, §12.9, §12.10 y
> §12.11. AC-INT-49 cambia (spec 1.0.13); no hay AC nuevo. Tareas `T-INT-62` (backend) y `T-INT-63` (frontend).
> Correcciones editoriales de la revisión de #312 (en `T-INT-62`, sin cambio de comportamiento): §12.4 (orden del alta de
> Caja como el código, logs del reemplazo y la reactivación, dónde vive `LOOKUP_CONFLICT`), §12.9 (qué ven las listas
> antes de `T-INT-63`) y el pie (texto fijo confirmado por el dueño el 2026-12-24).
> Con `T-INT-63` (#314) y después de su merge (2026-12-24, editorial, sin cambio de versión): §3.9 dice dónde vive el
> texto de `field_data_outdated` (`lib/connection-messages.ts`, para evitar un ciclo de imports) y lo muestra en la
> variante confirmada por el dueño; §12.9 pasa a pasado lo que veían las pantallas antes de esa tarea, y §12.7 nombra
> los archivos reales de los tests por HTTP (`test_field_data_conflict_{integrations,links}.py`).
>
> **1.0.11 (2026-12-23; decisión del dueño el 2026-12-23):** §12.3, fila de `update_integration.py`: si la sección
> guardada no se puede migrar, todo `PATCH` válido con `configuration` cuenta como cambio y la reescribe en la versión
> actual (antes se comparaba contra lo guardado y un body igual no recuperaba la integración, AC-INT-49). §3.10: el log
> `field_data_outdated` documenta `stored_version` y qué `operation` usan el reemplazo y la reactivación. Revisión de #307.
>
> **1.0.10 (2026-12-23; OK del dueño el 2026-12-23):** versión del esquema de campos y migración de los datos guardados
> (Q-452 a), RN-INT-28, RF-INT-16, AC-INT-47 a AC-INT-50; cierra en el diseño H-11 de `verification.md`). Nueva **§12**;
> tocan §1, §2, §3.2, §3.10, §5, §5.3, §6.4, §9, §10, §11.1 y §11.2. Decisión no obvia: **ADR-0015** (*Aceptado*,
> 2026-12-23). Contrato del motor: SPEC-03 1.0.10 (RF-ENG-06, AC-ENG-37). Decididas por el dueño el 2026-12-23: Q-453
> a Q-456 a) (§11.2). Tareas:
> `T-INT-56..61` y `T-ENG-37`, `T-ENG-38`.

> Parte de `spec.sdd.md` **1.0.0 (*Approved*)** y de `clarifications.md` (Q-401…Q-432). No cambia reglas de negocio:
> donde la spec delega un detalle técnico ("lo fija `design.md`") se decide acá. Decisión no obvia de cifrado:
> **ADR-0003** (*Aceptado* 2026-11-27). Se reutiliza sin cambios la base de SPEC-02 (ADR-0001, ADR-0002): `TenantModel` que
> falla cerrado, `TenantContext`, `ensure_writable`, `ActionSpec`/`TenantViewSet`, puerto de auditoría, suite
> cross-tenant y test de arquitectura.
>
> **Supuestos de otras specs.** SPEC-00/01/02: el código de `main` (Django 5.2, DRF 3.18, PostgreSQL 17,
> structlog, `application/problem+json`, flags en `apps/common/feature_flags.py`, contrato en
> `specs/_contracts/openapi.yaml`, `API_VERSION` 0.19.0). **SPEC-03 está *Designed* (0.5.x)**: su `design.md §3.12`
> confirmó pieza por pieza la interfaz del motor de §3.6 y este documento la alinea desde la 1.0.2 de la spec
> (2026-12-04, Q-433 a); ver su Historial). Las tareas de 04 que llaman al motor van después de las de 03.
>
> **Supuestos por preguntas abiertas** (sin bloqueo; §11.2 dice qué cambia si se decide otra opción): Q-413 a),
> Q-414 a), Q-416 a), Q-417 a) y Q-419 a) (Q-422 a) dejó de ser supuesto: la decidió el dueño el 2026-12-26).
> **Decididas por el dueño el 2026-11-27 durante la revisión del
> PR #158** y aplicadas acá: Q-430 a) (cuenta sin confirmar, §4.2), Q-431 b) (solo sobre integración y `Branch` activas, §4.6), Q-432 a).

## 1. Resumen de la solución
1. **Una app `apps/integrations`** (label `integrations`) con cuatro tablas tenant (`Integration`, `CredentialSet`,
   `BranchLink`, `CashRegister`), en las capas de siempre (`api → services → selectors → models`, reglas puras en
   `domain/`). Comparte paquete con el motor de SPEC-03 (`engine/`, `providers/`), que no tiene tablas.
2. **Credenciales cifradas con AES-256-GCM** (ADR-0003): solo los campos que el esquema del adaptador marca
   secretos, atados por AAD a su organización e integración, con `key_id` por fila para rotar sin downtime. Se
   descifran solo dentro de una sesión de proveedor de **una** operación; ninguna API las devuelve.
3. **Las reglas que cruzan filas las garantiza la base**: nombre único entre activas (Q-426), cuenta única en toda
   la plataforma mientras haya credenciales (Q-403/Q-423, índice único parcial **sin** consultas globales), un
   vínculo por `Branch` + integración (Q-429), FK compuestas `(organization_id, …)` en todos los vínculos (ADR-0002
   §1). El servicio traduce el `IntegrityError` (patrón de `Branch`, sin `full_clean`: Q-229 no aplica).
4. **La prueba de conexión nunca corre dentro de una transacción**: se llama al adaptador primero (con timeout), una
   función pura decide qué se guarda (Q-406/407/423/425/427) y recién ahí una transacción corta escribe, con lock de
   la fila y control de versión del juego probado.
5. **Frontera con 06/07 por contratos chicos**: selectors "utilizable", lock `FOR KEY SHARE` de la integración para
   el cobro nuevo, `provider_session(...)` que resuelve credenciales y marca `credenciales inválidas` ante un
   `ProviderAuthError` real (Q-409), y un puerto `PendingChargesPort` que implementa SPEC-06.
6. **Datos del esquema con versión (1.0.10, §12, ADR-0015):** cada sección guardada lleva la versión del esquema con
   que se escribió; se lee llevada en memoria a la versión actual con los pasos puros que declara el adaptador y se
   persiste con un comando idempotente con `--check`. Leer nunca escribe; lo que no se puede migrar falla cerrado sin
   perder datos.

## 2. Cobertura de la spec
| RN / RF / RNF | Dónde vive en el diseño |
|---|---|
| RN-INT-01 | `models/integration.py` · constraint `integration_unique_active_name` (`organization`, `Lower(name)`, `WHERE status='active'`) · `domain/names.py::normalize_name` · `services/create_integration.py`, `update_integration.py`, `integration_lifecycle.py` (reactivar: `taken`) |
| RN-INT-02 | `selectors/catalog.py::enabled_provider(code)` (registry + flag) · `services/create_integration.py` (`provider_code` → `validation_error`/`not_available`) |
| RN-INT-03 | `Integration.environment` + `integration_environment_valid` · inmutable (PATCH lo rechaza, Q-414 a)) · `services/resolve_context.py` lo pasa al `IntegrationContext` |
| RN-INT-04 | `domain/credential_cipher.py` · `CredentialSet` (sin serializer propio) · `api/serializers/integrations.py` (solo `configured` + `updated_at`) · `__repr__`/`__str__` = PK · tests §9 (RNF-INT-01) |
| RN-INT-05 | `services/resolve_context.py::resolve_integration_context(ctx, id)` (`for_tenant(ctx)` + AAD con la organización) · `services/provider_gateway.py::provider_session` · sin endpoint ni comando que exporte |
| RN-INT-06 | `CredentialSet` = **una fila** por integración, reemplazo con una sola `UPDATE` bajo lock (§4.3) · re-cifrado igual (ADR-0003 §5) |
| RN-INT-07 | `domain/field_validation.py::validate_section(specs, values)` contra `FieldSpec` del motor (§3.6) · límites genéricos §7 |
| RN-INT-08 | `domain/permissions.py::INTEGRATIONS_ACTIONS` (§3.5) · `ActionPermission` de SPEC-02 |
| RN-INT-09 | `TenantViewSet` (header) · selectors `for_tenant(ctx)` → `404` · serializers estrictos (`organization_id` → `unknown_field`) · `backend/tests/cross_tenant/cases/integrations.py` |
| RN-INT-10 | `services/test_connection.py` · `domain/connection.py::decide_manual_test` (Q-406, Q-425) · Q-421: el motor lo garantiza (SPEC-03 AC-ENG-11) |
| RN-INT-11 | `selectors/catalog.py::capabilities_of(integration)` (del adaptador, nunca de la BD) · `GET …/capabilities/` |
| RN-INT-12 | `services/cash_registers.py::create_cash_register` (modos `create`/`import`/`manual`, §4.6) · `domain/external_keys.py::pos_key` (crear si no existe) · FK compuesta a `BranchLink` |
| RN-INT-13 | FK compuestas por `RunSQL` (§5.1) · selectors `get_branch(ctx, id)` (SPEC-02) y `get_integration(ctx, id)` |
| RN-INT-14 | `selectors/usability.py` (RN-INT-26) · desactivar no toca credenciales, vínculos ni Cajas (`integration_lifecycle.py`) |
| RN-INT-15 | `ActionPermission` (`WRITE` → `409` suspendida) + `ensure_writable` en cada servicio de escritura de usuario · `resolve_integration_context` no mira suspensión ni actividad |
| RN-INT-16 | Sin rutas OAuth (`api/urls.py`); test de rutas (AC-INT-22) |
| RN-INT-17 | `domain/audit_events.py::IntegrationsAuditAction` · `services/audit.py::record_event` + `AUDIT_TRIGGERS` (patrón SPEC-02) |
| RN-INT-18 | `domain/lifecycle.py::decide_integration_event`, `decide_link_event`, `decide_cash_register_event` · `transition.rejected` fuera del `atomic` |
| RN-INT-19 | índice único parcial `integration_account_reserved` (`provider_code`, `environment`, `account_id`) `WHERE account_id IS NOT NULL AND status <> 'disconnected'` · `domain/connection.py::decide_save` (otra cuenta) · traducción a `account_already_connected` sin datos ajenos (§4.2) · `Integration.account_unconfirmed` + `integration_unconfirmed_coherent` (Q-430 a)) |
| RN-INT-20 | `api/serializers/integrations.py`: bloque `management` solo con `integration.read_detail` (§6.5) |
| RN-INT-21 | `Integration.connection_status/connection_reason/connection_checked_at` + checks · `services/auth_failure.py::report_provider_auth_error` · desconectar → `unverified` |
| RN-INT-22 | `domain/connection.py::decide_save` (tabla §4.2) · `services/create_integration.py`, `replace_credentials.py`, `integration_lifecycle.py::reactivate` |
| RN-INT-23 | `BranchLink` + `services/branch_links.py` (modos `create`/`import`/`manual`/`none`) · `domain/external_keys.py::store_key` · `list_stores` (Q-428) · `branch_link_one_per_pair` (Q-429) |
| RN-INT-24 | `services/integration_lifecycle.py::disconnect` (§4.5): lock `FOR UPDATE` de la integración + `PendingChargesPort` + `DELETE` del juego · `integration_disconnected_coherent` |
| RN-INT-25 | `INTEGRATIONS_ACTIONS` (`branch_link.*`, `cash_register.*`) |
| RN-INT-26 | `selectors/usability.py::get_usable_integration`, `get_usable_cash_register` · `selectors/locks.py::lock_integration_for_new_charge` (las dos excluyen `account_unconfirmed`, Q-430 a), y `credentials_invalid`, Q-440 a)) · `provider_session(..., new_charge=NewChargeLock)` re-chequea el juego (`id` y versión, Q-439 a)) y "utilizable" antes de crear el cobro en el proveedor (§4.5) |
| RN-INT-27 | `Integration.webhook_route_key` (único) · `services/webhook_key.py::regenerate_webhook_key` · `selectors/webhook_routing.py::find_by_webhook_route_key` (scope de modelo restringido) |
| RN-INT-28 | §12: `field_schema_version` en `Integration` y `CredentialSet` (migración 0005) · `domain/field_data.py::current_section` (pura) sobre `engine.migrate_fields` · `resolve_context.py`, `api/representation.py` y `update_integration.py` leen la versión actual · escrituras con la versión actual (`writes.py`) |
| RF-INT-01 | `GET /api/integration-providers/` · `selectors/catalog.py::list_enabled_providers` |
| RF-INT-02 | `POST /api/integrations/` · `services/create_integration.py` |
| RF-INT-03 | `GET /api/integrations/`, `GET /api/integrations/{id}/` · `selectors/integrations.py` |
| RF-INT-04 | `PATCH /api/integrations/{id}/` (`update_integration.py`) · `PUT /api/integrations/{id}/credentials/` (`replace_credentials.py`) |
| RF-INT-05 | `POST /api/integrations/{id}/test-connection/` · `services/test_connection.py` · throttle (Q-419 a)) |
| RF-INT-06 | `POST …/deactivate/`, `…/reactivate/`, `…/disconnect/` · `services/integration_lifecycle.py` · router sin `destroy` (`405`) |
| RF-INT-07 | `GET /api/integrations/{id}/capabilities/` |
| RF-INT-08 | `services/resolve_context.py` · `services/provider_gateway.py` |
| RF-INT-09 | `/api/cash-registers/…` · `services/cash_registers.py` · `selectors/cash_registers.py` |
| RF-INT-10 | `/api/branch-links/…` · `services/branch_links.py` · `GET /api/integrations/{id}/provider-stores/`, `GET /api/branch-links/{id}/provider-pos/` (`services/provider_lookup.py`) |
| RF-INT-11 | `selectors/usability.py` + `selectors/locks.py` (§3.7) |
| RF-INT-12 | `IntegrationsAuditAction` (§6.4) + test de completitud |
| RF-INT-13 | `services/auth_failure.py` · `provider_session` lo llama solo (§4.7) |
| RF-INT-14 | `management.webhook_route_key` en el detalle · `POST /api/integrations/{id}/webhook-key/regenerate/` · `selectors/webhook_routing.py` para SPEC-07 |
| RF-INT-15 | `management/commands/integrations_reencrypt_credentials.py` → `services/reencrypt.py` (ADR-0003 §5) |
| RF-INT-16 | `management/commands/integrations_migrate_field_data.py` → `services/migrate_field_data.py` (§12.5) |
| RNF-INT-01 | Suite `tests/security/test_no_secret_leaks.py` (§9) · `CredentialSet` sin `__repr__` con datos · mensajes de validación fijos (nunca el valor) |
| RNF-INT-02 | ADR-0003 · `keyring.py` · `domain/credential_cipher.py` · `checks.py` |
| RNF-INT-03 | §6.4 (con `integration.field_data_migrated`, §12.5) |
| RNF-INT-04 | §3.10 (eventos de log con nombres que no choca la redacción) |
| RNF-INT-05 | casos en `backend/tests/cross_tenant/cases/integrations.py` · entradas en `tests/architecture/allowlists.py` (§10) |
| RNF-INT-06 | migraciones 0001–0005 reversibles (§5.3; 0005 con vuelta que se niega si hay versiones > 1, §12.2) · §5.2 (RLS) |
| RNF-INT-07 | flag `INTEGRATIONS_PROVIDER_<CODE>` por provider (§3.6) · `checks.py` |
| RNF-INT-08 | timeouts del adaptador + presupuesto §6.3 · ninguna llamada al proveedor dentro de una transacción |
| RNF-INT-09 | `specs/_contracts/openapi.yaml` regenerado por tarea · `API_VERSION` menor +1 por tarea que agrega rutas · códigos §6.2 en `apps/common/api/problems.py::TITLES` |
| RNF-INT-10 | solo `account_id` y lo que declara el esquema; ninguna PII de pagadores |

> Sin filas sin destino. Las piezas que dependen de SPEC-03 (registry, `FieldSpec`, `ConnectionStatus`, errores,
> `FakeAdapter`) están en §3.6 como interfaz consumida.

## 3. Componentes y capas

### 3.1 Ubicación: una app `apps/integrations`
- `AGENTS.md` y `C-09` ya fijan `backend/apps/integrations/providers/<x>/` para los adaptadores, y el test de
  arquitectura (`ADAPTER_IMPORT_ALLOWLIST`) habla de `apps.integrations.providers`. El motor de SPEC-03 no tiene
  tablas (SPEC-03 §9); sus clases viven en `apps/integrations/engine/` (lo confirma el diseño de 03). Este módulo
  agrega los modelos, servicios, selectors y la API **en la misma app**, por dominio: una integración no existe sin
  su adaptador, y 06/07 importan de un solo lugar (`apps.integrations.selectors`, `apps.integrations.services`).
- Descartado: una app aparte `apps/integration_management`. Separa en dos apps lo que cambia junto (esquema de
  campos ↔ validación ↔ formulario), duplica el label en migraciones y en el test de arquitectura, y no hay una
  segunda implementación que lo justifique (ADR-0011). La frontera dura sigue siendo `providers/` (`C-09`): nada de
  este módulo importa de `providers/*`, solo de `engine/`.

### 3.2 Archivos (backend)
```
apps/integrations/
├── engine/                 (SPEC-03, `design.md §3.1` de 03) __init__.py (__all__) · capabilities.py · values.py
│                           errors.py · dto/ (refs · charges · connection · events · pos) · fields.py · context.py
│                           adapter.py · adapter_core.py · adapter_pos.py · operations.py · events.py
│                           registry.py · loading.py · http/ (client · errors · logging)
├── providers/fake/         (SPEC-03: adapter.py · pos.py · world.py · webhooks.py · variants.py)
├── providers/<x>/          (SPEC-05, 13, 14)
├── models/                 integration.py · credential_set.py · branch_link.py · cash_register.py · __init__.py
├── domain/                 permissions.py · audit_events.py · lifecycle.py · connection.py · field_validation.py
│                           credential_cipher.py · names.py · external_keys.py · errors.py (reasons cerrados)
│                           field_data.py (1.0.10: sección llevada a la versión actual y validada, §12)
├── keyring.py              llavero desde settings (ADR-0003 §4)
├── selectors/              integrations.py · catalog.py · credentials.py · branch_links.py · cash_registers.py
│                           usability.py · locks.py · webhook_routing.py
├── services/               create_integration.py · update_integration.py · replace_credentials.py
│                           test_connection.py · integration_lifecycle.py · webhook_key.py · resolve_context.py
│                           provider_gateway.py · auth_failure.py · branch_links.py · cash_registers.py
│                           create_branch_link.py · create_cash_register.py · provider_resources.py (lo común
│                           de las dos altas) · provider_lookup.py · reencrypt.py · ports.py · audit.py · writes.py
│                           migrate_field_data.py (1.0.10, §12.5)
├── api/                    urls.py · base.py (vista base, `Cache-Control`, §6.1) · integrations.py
│                           integration_actions.py · integration_lifecycle.py · providers.py · branch_links.py
│                           cash_registers.py · throttling.py · representation.py
│                           serializers/ (integrations.py · catalog.py · branch_links.py · cash_registers.py
│                           · provider_lookup.py)
├── management/commands/    integrations_reencrypt_credentials.py · integrations_generate_key.py
│                           integrations_migrate_field_data.py (1.0.10, §12.5)
├── checks.py               `require_keyring()` desde `ready()` (llavero, Q-435, Q-436), después de
│                           `load_providers()` del motor; system checks (fake fuera de prod, puerto de cobros).
│                           La falta del flag de un provider la detecta el loader del motor (§3.6)
├── errors.py               excepciones API (§6.2)
├── migrations/             0001_integration · 0002_credential_set · 0003_branch_link · 0004_cash_register
│                           0005_field_schema_version (1.0.10) · 0006_branch_link_field_schema_version (Q-453 a))
└── tests/                  domain/ · services/ · api/ · commands/ · security/
```
Estimaciones (`C-14`, ~400): los más grandes son `domain/connection.py` (~180), `services/replace_credentials.py`
(~200), `services/integration_lifecycle.py` (~240), `services/cash_registers.py` (~230), `services/branch_links.py`
(~220), `api/integrations.py` (~220) y `domain/field_validation.py` (~170). `writes.py` (~90) concentra lo que
comparten alta, reemplazo y reactivación (cifrar y escribir el juego, aplicar el resultado de la prueba, traducir
`IntegrityError`) para que ninguno crezca. Si uno pasa de ~300 en la implementación, se parte por caso de uso.
Así se partieron las altas de vínculo y de Caja (`create_branch_link.py`, `create_cash_register.py`, con lo común en
`provider_resources.py`) y el ciclo de vida de la API (`integration_lifecycle.py`).

### 3.3 Capas
- **`api/`**: `TenantViewSet` de SPEC-02 con `action_specs` por acción; serializers de entrada estrictos (campo
  desconocido o de solo lectura → `400 unknown_field`/`read_only`), sin `ModelSerializer` sobre `CredentialSet`;
  llama **un** servicio o selector. `representation.py` arma el resumen o el detalle según `allowed_actions` (§6.5).
- **`services/`**: un caso de uso por archivo; llaman al motor **fuera** de toda transacción (`provider_gateway`
  lo verifica: `connection.in_atomic_block` → `TransactionManagementError`); después abren `transaction.atomic()`,
  `ensure_writable(ctx)`, lock de fila, deciden con `domain/`, escriben vía `for_tenant(ctx)` y emiten auditoría
  dentro de la transacción. Los rechazos auditables (`transition.rejected`) se emiten después del bloque (SPEC-02
  §3.3).
- **`selectors/`**: lecturas `for_tenant(ctx)`; las únicas excepciones son `webhook_routing.py` (scope de modelo
  restringido) y `locks.py` (SQL `FOR KEY SHARE`), ambas en la lista blanca del test de arquitectura (§10).
- **`domain/`**: sin Django ni red: enums, matriz, máquinas de estado, decisión de la prueba, validación contra el
  esquema, cifrado (recibe el llavero como argumento), claves externas. 100 % testeable sin BD.

### 3.4 Cifrado y llavero (ADR-0003)
- `keyring.py::Keyring(active_id, keys: Mapping[str, bytes])`, inmutable, construido una vez desde
  `settings.INTEGRATIONS_CREDENTIAL_KEYS` / `INTEGRATIONS_CREDENTIAL_ACTIVE_KEY` (`SecretStr` en
  `config/settings/env.py`). `__repr__` = `Keyring(active='k2', ids=['k1','k2'])`, nunca bytes.
- `domain/credential_cipher.py`:
  - `seal(keyring, organization_id, integration_id, secrets: Mapping[str, str]) -> Sealed(key_id, format_version=1,
    blob)`; `blob = nonce(12) ‖ AESGCM(key).encrypt(nonce, canonical_json, aad)`.
  - `open_sealed(keyring, organization_id, integration_id, sealed) -> dict[str, str]`; `key_id` ausente →
    `CredentialKeyUnavailable`; tag inválido → `CredentialDecryptError` (sin detalle).
  - `aad(org, integration, key_id) = b"cpu:integration-credentials:v1|" + str(org) + "|" + str(integration) + "|" +
    key_id`.
  - Límite: 16 KiB de JSON canónico.
- La fila guarda `secret_field_names` (en claro) para mostrar "configurado" sin descifrar.

### 3.5 Matriz de permisos como código
`apps/integrations/domain/permissions.py`: `IntegrationsAction` (`StrEnum`) e `INTEGRATIONS_ACTIONS` con
`ActionSpec` (deny-by-default). `api_key_scope=None` en todas hasta SPEC-11 (Q-420).

| Acción | Roles | `ActionKind` | Ruta |
|---|---|---|---|
| `integration_provider.list` | owner, admin | READ | `GET /api/integration-providers/` |
| `integration.read` | owner, admin, operator, viewer | READ | `GET /api/integrations/`, `GET …/{id}/` |
| `integration.read_detail` | owner, admin | READ | (decide el bloque `management`, §6.5) |
| `integration.capabilities` | owner, admin, operator, viewer | READ | `GET …/{id}/capabilities/` |
| `integration.create` / `update` / `replace_credentials` | owner, admin | WRITE | `POST`, `PATCH`, `PUT …/credentials/` |
| `integration.test_connection` | owner, admin | WRITE (Q-417 a)) | `POST …/test-connection/` |
| `integration.deactivate` / `reactivate` / `disconnect` | owner, admin | WRITE | `POST …/{acción}/` |
| `integration.regenerate_webhook_key` | owner, admin | WRITE | `POST …/webhook-key/regenerate/` |
| `integration.provider_lookup` | owner, admin | READ | `GET …/provider-stores/`, `GET /api/branch-links/{id}/provider-pos/` |
| `branch_link.read` | owner, admin, operator, viewer | READ | `GET /api/branch-links/…` |
| `branch_link.create` / `deactivate` / `reactivate` | owner, admin | WRITE | `POST /api/branch-links/…` |
| `cash_register.read` | owner, admin, operator, viewer | READ | `GET /api/cash-registers/…` |
| `cash_register.create` / `update` / `deactivate` / `reactivate` | owner, admin | WRITE | `POST`, `PATCH`, `POST …/{acción}/` |

`tests/domain/test_permission_matrix.py` transcribe la tabla de `spec.sdd.md §4` (versión citada) celda por celda,
en `active` y `suspended`, y exige `set(IntegrationsAction) == set(INTEGRATIONS_ACTIONS)`. Desconectar es `WRITE`
(no `REDUCE_ACCESS`): la spec lo rechaza con la organización suspendida (AC-INT-17).

### 3.6 Interfaz consumida del motor (SPEC-03, confirmada por su diseño)
Confirmada pieza por pieza en `specs/03-integrations-engine/design.md §3.12` (filas C = igual; filas Δ aplicadas acá
en la 1.0.2, Q-433 a)). Importada solo de `apps.integrations.engine` (su `__init__.py` con `__all__`; nunca de
`providers/`):
- **Registry (Δ):** métodos de **instancia**: `get_registry().get(code) -> type[BaseAdapter]` y `.codes() ->
  frozenset[str]` (RF-ENG-01); `get` de un código no registrado lanza **`ProviderNotRegistered`** (`LookupError`,
  fuera de la taxonomía de `IntegrationError`; qué hace 04 con un provider desregistrado lo fija Q-422 a), §6.2).
- `BaseAdapter.capabilities: frozenset[Capability]` y `.field_schema: FieldSchema` (RF-ENG-02, RF-ENG-06), más los
  atributos de clase **`display_name`** y **`environments`** que usa el catálogo (§6.1) (Δ). Atributos de clase: el
  catálogo y la validación no instancian el adaptador ni descifran nada. **Capacidades (Δ, valores):** siete, en
  minúscula (`qr_payment`…), **sin** `card_payment` ni `settlements` (Q-319 de 03); así salen en el catálogo y en
  `GET …/capabilities/`.
- `FieldSchema(credentials: tuple[FieldSpec, ...], configuration: tuple[FieldSpec, ...], branch_link:
  tuple[FieldSpec, ...])` con **invariantes (Δ)**: nombres únicos por sección, a lo sumo 32 campos por sección (§7),
  `secret=True` solo en `credentials`, y `branch_link` vacío si el adaptador no declara `POS_MANAGEMENT` (lo exige el
  registry).
- `FieldSpec(name, type ∈ {string, integer, boolean, choice, decimal}, label, required, secret, help_text, pattern:
  str | None, max_length: int | None, choices: tuple[str, ...], min_value, max_value, decimal_places)` (Δ): suma el
  tipo **`decimal`**, **`min_value`/`max_value`** (solo `integer` con `int` y `decimal` con `Decimal`; min ≤ max) y
  **`decimal_places`** (obligatorio solo en `decimal`, 0…6); `pattern` se aplica con `fullmatch`; `max_length` ≤ 2048.
  Orden de campos y valores por defecto: 03 `design.md §3.6`. `decimal` no es dinero, pero viaja como `Decimal`
  (nunca `float`, C-02) y 04 lo serializa como string en el catálogo.
- **`validate_fields(section, values, *, environment) -> tuple[FieldIssue, ...]` (Δ, nuevo, Q-314 de 03):**
  validador puro de clase para reglas que cruzan campos; sin red, sin descifrar, sin log. 04 lo llama después de su
  validación campo por campo (`domain/field_validation.py`) y antes de `test_connection`; cada `FieldIssue` (sección
  y nombre, nunca el valor) se traduce a `validation_error` con código `invalid` en ese campo.
- `BaseAdapter(context: IntegrationContext)`; **`IntegrationContext(integration_id, organization_id, environment,
  account_id, credentials: Credentials, configuration)` (Δ):** suma `account_id: str | None` (Q-315 de 03);
  `environment: ProviderEnvironment` (mismos valores que `IntegrationEnvironment`; un test lo compara);
  `configuration` de solo lectura.
- **`Credentials` (Δ):** `repr` redactado (AC-ENG-05), **no serializable** (pickle/JSON fallan) y **no es
  `Mapping`**: `Credentials(values)`, `.get(name) -> str`, `.names()`. 04 la arma con los campos secretos descifrados
  **y** los no secretos de `public_fields` (todo lo de la sección `credentials`, §4.8).
- `test_connection() -> ConnectionStatus(result ∈ {CONNECTED, AUTH_INVALID, UNREACHABLE}, account_id, reason)`
  (RF-ENG-07), igual: `ConnectionResult` con valores en minúscula; la conversión `ProviderAuthError` → `AUTH_INVALID`
  y `ProviderUnavailable`/`ProviderRateLimited` → `UNREACHABLE` la hace el motor; el resto se lanza (Q-425).
- **`POS_MANAGEMENT`** (RF-ENG-03; sin la capacidad, `CapabilityNotSupported` sin red, lo hace el motor antes del
  gancho):
  - `list_stores() -> tuple[ProviderStore(ref, name), ...]` (Δ: `tuple`).
  - `list_pos(store_ref: ProviderRef | None = None) -> tuple[ProviderPos(ref, name, store_ref), ...]` (Δ, Q-316 de
    03); `ProviderPos.store_ref` puede ser `None`. 04 pasa la `store_ref` del vínculo en vez de filtrar (§4.6).
  - Las dos listas tienen un tope (`list_limit` del adaptador); si se pasa, `ProviderValidationError(reason=
    too_many_resources)` (Δ).
  - `ensure_store(EnsureStore(external_key, name, data)) -> ProviderRef`, igual: reusa sin modificar (RN-ENG-12); si
    la consulta de existencia falla, `ProviderUnavailable` o `ProviderUnknown(reason=existence_ambiguous)`.
  - `ensure_pos(EnsurePos(external_key, store_ref, name)) -> ProviderRef`, igual, salvo que un POS existente de otro
    Store lanza **`ProviderValidationError(reason=pos_store_mismatch)`** (Δ).
- **Errores (RN-ENG-05):** los `reason` por defecto se confirman (`provider_auth_error`, `provider_validation`,
  `provider_rejected`, `provider_not_found`, `provider_unavailable`, `provider_rate_limited`, `provider_unknown`,
  `timeout`) y el motor suma otros (03 `design.md §3.7`). Los que pueden llegarle a 04 se mapean en §6.2 (Δ):
  `too_many_resources`, `pos_store_mismatch`, `existence_ambiguous`, `connection_failed`, `response_unreadable` e
  `invalid_provider_response`. `ContractValueError` (DTO o argumento inválido) es un bug del llamador, no un rechazo
  del proveedor.
- **Habilitación (RNF-INT-07):** flag `INTEGRATIONS_PROVIDER_<CODE>` (mayúsculas) en el `REGISTRY` de
  `apps/common/feature_flags.py`, que agrega la spec de cada provider (SPEC-05 agrega `..._MERCADOPAGO`). **La falta
  del flag de un provider registrado la detecta el loader del motor** (`load_providers()` en `ready()`, RF-ENG-01;
  el proceso no arranca) (Δ); `checks.py` de 04 conserva solo "`fake` registrado en `prod`" (y el puerto de cobros).
  Los adaptadores se registran por rutas en `settings.INTEGRATIONS_PROVIDERS` (03 `design.md §3.8`). En `test` el
  `FakeAdapter` se registra con `backend/tests/fakes/engine.py::registry_override(FakeAdapter)`; en `dev`,
  `dev.py` lo registra en `INTEGRATIONS_PROVIDERS`, detrás de `INTEGRATIONS_PROVIDER_FAKE` (para la validación manual
  de la UI antes de SPEC-05), flag que agrega al `REGISTRY` la tarea del loader de SPEC-03.

### 3.7 Interfaz ofrecida a otros módulos (Python)
| Para | Función | Contrato |
|---|---|---|
| 06 | `selectors.usability.get_usable_integration(ctx, integration_id, capability)` | `UsableIntegration` o `IntegrationNotUsable(reason ∈ {inactive, unknown_account, account_unconfirmed, credentials_invalid, provider_unavailable, capability_not_supported})`, en ese orden (§4.5; gana la primera que falla; una desconectada es `inactive`); otra organización → `NotFound` (RN-INT-26, Q-422 a)). Lee sin lock |
| 06 | `selectors.usability.get_usable_cash_register(ctx, cash_register_id, integration_id)` | Caja activa, de esa integración, `Branch` activa, vínculo activo e integración `active` (AC-INT-46); si no, `CashRegisterNotUsable(reason ∈ {inactive, other_integration, branch_inactive, branch_link_inactive, integration_inactive})`, en ese orden; otra organización → `NotFound`. Lee sin lock (SPEC-06 vuelve a chequear la Caja en su transacción). El resto de "utilizable" de la integración es de `get_usable_integration`: SPEC-06 pregunta las dos. `is_usable` de la API (§6.5) es esta misma regla con la integración de la Caja |
| 06 | `selectors.locks.lock_integration_for_new_charge(ctx, integration_id) -> NewChargeLock(integration_id, credential_set_id, credential_version)` | dentro de la transacción del cobro nuevo (fuera de una, error): `SELECT … FOR KEY SHARE` de la fila (sin fila → `NotFound`), re-chequeo de "utilizable" y lectura del `id` y la `version` del juego vigente (§4.5, Q-439 a)); sin juego, `IntegrationNotUsable(inactive)`. No recibe la capacidad (exige al menos una de `PAYMENT_CAPABILITIES`) ni mira si la organización está suspendida (SPEC-06 llama antes a `ensure_writable`). SPEC-06 guarda el `NewChargeLock` y lo pasa a `provider_session` |
| 06 | `services.ports.PendingChargesPort.has_pending_charges(ctx, integration_id) -> bool` | lo **implementa** SPEC-06 y se registra en `settings.INTEGRATIONS_PENDING_CHARGES_PORT`; hasta entonces, `NoChargesModule` (no hay cobros) y `checks.py` falla si `apps.charges` está instalada sin puerto propio |
| 05/06/07 | `services.provider_gateway.provider_session(ctx, integration_id, *, operation, new_charge: NewChargeLock \| None = None)` | context manager que entrega el adaptador ya construido; ante `ProviderAuthError` llama `report_provider_auth_error` y re-lanza; nunca dentro de una transacción. Para una operación que **crea un cobro nuevo** (`operation ∈ NEW_CHARGE_OPERATIONS`, hoy `create_charge`) `new_charge` es obligatorio (sin él, `TypeError`) y la sesión, al resolver, exige que el juego vigente siga siendo el de `new_charge` (`credential_set_id` y `credential_version`) y que la integración siga utilizable (incluido `account_unconfirmed=false`); si no, `IntegrationNotUsable(reason ∈ {credentials_changed, account_unconfirmed, credentials_invalid, inactive, …})` **antes** de llamar al proveedor (§4.7). El juego se compara primero (`credentials_changed`, el único `reason` que solo da la sesión); sin juego (desconectada) el `reason` es `inactive`; la capacidad se re-chequea como en el lock. Este rechazo no se loguea en 04 (SPEC-06 registra el `reason`). Las operaciones sobre cobros existentes no lo pasan y no miran "utilizable" (RN-INT-15); si lo reciben, `TypeError`. Sin `new_charge` o con otro tipo en una que crea un cobro, `TypeError`; con el lock de otra integración, `ValueError` (errores de programación de quien llama, sin llamar al proveedor). Una operación nueva que cree un cobro se suma a `NEW_CHARGE_OPERATIONS` |
| 07 | `services.resolve_context.resolve_integration_context(ctx, integration_id)` | `IntegrationContext` (para `verify_webhook`); no lo bloquea la suspensión ni la inactividad (RN-INT-15) |
| 07 | `selectors.webhook_routing.find_by_webhook_route_key(key) -> RoutedIntegration(organization_id, integration_id) \| None` | lectura global de una fila por igualdad, antes de conocer el tenant |

Se justifica un puerto (ADR-0011) solo para `PendingChargesPort`: la dependencia va de 06 a 04, y 04 necesita una
respuesta de 06; la segunda implementación es real (SPEC-06). No se crea ninguna otra abstracción: el adaptador se
obtiene del registry de SPEC-03 y el cifrado es un módulo de funciones.

### 3.8 Asíncrono
**Sin tareas Celery.** Las llamadas al proveedor de este módulo son a pedido de una persona y acotadas por el
timeout del adaptador; el re-cifrado es un comando del operador (ADR-0003 §5), no una tarea periódica. La métrica
por estado de conexión sale de los logs (§3.10).

### 3.9 Interfaz de usuario (frontend)
| Ruta | Quién | Contenido |
|---|---|---|
| `/configuracion/integraciones` | owner/admin (entrada de menú oculta para el resto; acceso directo → "sin permiso") | `IntegrationsScreen`: tarjetas `IntegrationCard` (proveedor, nombre con enlace al detalle, ambiente, `ActivityChip`, `ConnectionStatusChip`, fecha de la última verificación o "Sin verificaciones"); filtro "Todas / Activas / Inactivas / Desconectadas" que arranca en "Todas" (`?status=`); vacío "Todavía no conectaste ningún proveedor" solo con "Todas" (con "Conectar"), los otros "No hay integraciones activas/inactivas/desconectadas"; "Conectar proveedor" junto al filtro; `CreateIntegrationDialog` (paso 1 proveedor del catálogo, paso 2 nombre + ambiente, paso 3 `SchemaFields` de credenciales y configuración) |
| `/configuracion/integraciones/[id]` | owner/admin | `IntegrationDetailScreen`: datos no secretos e `account_id` completos (`IntegrationDetailSections`); secretos como "Configurado · actualizado el …"; `ConnectionTestButton` (`LoadingButton`, resultado en `Alert` con texto de `lib/connection-messages.ts`); `EditIntegrationDialog` (nombre y configuración, T-INT-55); `CredentialsDialog` (reemplazar o reactivar una desconectada); `IntegrationLifecycleDialogs` (desactivar/reactivar/desconectar con `ConfirmActionDialog`; "Desconectar" deshabilitado con el motivo si `management.disconnect_blocked_reason`); `WebhookKeyPanel` (solo el identificador, sin URL, Q-448 a); Copiar, Regenerar con confirmación) |
| `/configuracion/sucursales/[id]` | todos (gestión owner/admin) | `BranchDetailScreen`: datos de la `Branch` (de SPEC-02) + `BranchLinksPanel` (una `BranchLinkCard` por vínculo; `BranchLinkDialog` con modo según capacidades, `ProviderReferenceFields` y `SchemaFields` de `branch_link`) + `CashRegistersTable` por vínculo activo (`CashRegisterDialog`: "crear en el proveedor" / "importar existente" con la lista de `provider-pos` / "ligar a mano") |
| `/inicio` | todos | `IntegrationStatusCards` con el resumen (RN-INT-20) de las integraciones activas e inactivas, no las desconectadas (Q-445 a); si todas lo están, el vacío): estado de conexión + capacidades, sin `management` ni acciones; "último evento" lo agrega SPEC-07 |

- Módulo `frontend/src/modules/integrations/`: `components/` (los de la tabla), `hooks/` (`useProviderCatalog`,
  `useIntegrations`, `useIntegration`, `useIntegrationMutations`, `useIntegrationLifecycle`, `useEditIntegration`,
  `useBranchLinks`, `useCashRegisters`, `useProviderLookups`), `lib/schema-to-zod.ts` (un `FieldSpec[]` → esquema zod: requerido, `pattern`,
  `max_length`, `choices`, el tipo `decimal` con `decimal_places` y `min_value`/`max_value` en `integer` y `decimal`,
  §3.6; los `Decimal` del catálogo llegan como string; el backend revalida igual), `lib/connection-messages.ts` (`reason` → texto accionable,
  sin detalles técnicos), `lib/uncertain.ts` (resultado incierto) y los textos de error por pantalla (`create-integration-refusal`,
  `integration-action-errors`, `edit-integration-errors`, `branch-link-errors`, `cash-register-errors`). Query keys
  `['org', orgId, 'integrations', …]` (se limpian al cambiar de empresa, SPEC-02); la lista lleva el filtro en la clave y
  una mutación invalida el prefijo `['org', orgId, 'integrations']` y relee los `allowed_actions` de la empresa.
- **Secretos en el navegador:** los campos `secret` se renderizan `type="password"`, `autoComplete="new-password"`,
  sin valor inicial ni precarga, y su input **no es controlado**: el valor vive en el formulario y nunca en un atributo
  del DOM (React copia a `outerHTML` el `value` de un input controlado). Ante un error que se puede corregir los secretos
  quedan en el formulario abierto, solo en memoria; se vacían al conectar o guardar, al cerrar, al salir de la pantalla,
  al cambiar de proveedor y ante un error sin reintento posible (`403`, suspendida, sin membership, sesión vencida). Las
  mutaciones que llevan credenciales usan `gcTime: 0`, `reset()` al terminar (el valor no queda en el `MutationCache`) y
  `networkMode: "always"` (sin red fallan en el momento, en vez de quedar en pausa con las credenciales y mandarse
  solas al volver); nunca van en query keys, URL, `sessionStorage` ni logs.
- **Permisos en pantalla:** la lista y el detalle se piden solo si los `allowed_actions` de la empresa traen
  `integration_provider.list` (Q-434 a)): `GET /api/integrations/` responde el resumen a todos los roles; si esas acciones
  no cargan, error con "Reintentar", no "sin permiso". "Conectar proveedor", "Vincular integración" y "Crear caja" salen
  de `integration.create`, `branch_link.create` y `cash_register.create` en la empresa (Q-447 a)), nunca de un permiso
  de lectura (que también llega suspendida); cada acción sobre un recurso sale de su propio `allowed_actions` (§6.5).
  "Copiar" el identificador es lectura y queda aun suspendida o desconectada.
- **Resultado incierto** (`lib/uncertain.ts`): sin red, con un `5xx` salvo `organization_busy`, o con un `2xx` fuera del
  contrato, la pantalla no dice que falló ni que se guardó ("no pudimos confirmar", como aviso `warning`, no error) y pide
  mirar la lista o el detalle. Un `409 conflict` o `invalid_transition` posterior que repite lo enviado (mismo nombre sin
  distinguir mayúsculas, o mismo punto de venta) se lee como "puede que ya esté hecho" y no ofrece repetir; los intentos
  inciertos se recuerdan por diálogo (en el vínculo, por integración). `503 provider_unavailable` del alta de vínculo o
  Caja dice que no se guardó (lo asegura el contrato). Ningún texto del backend se muestra, salvo el `title` de un código
  sin texto propio; un `reason` desconocido del motor se lee como "una respuesta que no pudimos interpretar". Los
  diálogos no se cierran mientras la acción está en vuelo. Las fechas van en hora de Buenos Aires (`formatDateTime`).
- **Alta** (`CreateIntegrationDialog`): un solo ambiente viene elegido; "guardada sin poder probar" enlaza al detalle;
  el texto del resultado incierto aclara que cerrar no cambia lo que se haya guardado, pero descarta lo cargado.
- **Detalle:** un id que no es UUID no se pide ("no existe"); una respuesta sin `management` es "sin permiso". Los nombres
  de los campos salen del catálogo y, sin él (Q-422 a)), se muestran como los nombra el backend; un valor que el esquema
  marca `secret` no se muestra aunque venga en `public_fields`. La prueba no gana el foco si la persona lo movió; el `429`
  dice cuántos segundos esperar si `Retry-After` los trae; sin red o con `5xx` el resultado es "no sabemos", no un fallo.
  **Cuándo se quita el resultado de la prueba (1.0.14, H-31):** cuando el detalle se relee con otro estado, nombre,
  configuración, fecha de las credenciales, identificador de webhooks o fecha de desactivación o desconexión (terminó otra
  acción, en esta pestaña o en otra). Lo que cambia la prueba misma (estado y motivo de la conexión, fecha de la prueba,
  cuenta) no lo quita, y una prueba en vuelo no se corta: su resultado se muestra al llegar. La relectura con que termina
  la prueba (la primera del detalle que se completa después de su respuesta, salga bien o no) cuenta como parte de ella:
  un `409` que avisa que las credenciales cambiaron o que la integración quedó desconectada mientras tanto sigue a la
  vista aunque esa relectura traiga el cambio. El aviso del `429` se quita cuando vence la espera de `Retry-After`; sin
  ese dato queda hasta otra acción o la próxima prueba. Si la prueba informa que la empresa quedó suspendida, su
  resultado sigue a la vista sin el botón. Si el resultado tenía el foco cuando se quita, el foco pasa a «Probar
  conexión», si está. **El aviso del diálogo de credenciales (1.0.14, H-32)** (reemplazadas o reactivadas, con su prueba
  o sin probar) se quita al volver a abrir el diálogo, como antes, y también cuando termina una prueba pedida desde el
  detalle, cualquiera sea su resultado: desde ahí vale el de la prueba. Si el aviso tenía el foco cuando lo quita una
  prueba (se apretó «Probar conexión» sin mover el foco, como con un lector de pantalla en modo exploración), el foco
  pasa a «Reemplazar credenciales» o «Reactivar con credenciales nuevas», si está.
- **Regenerar el identificador:** "Regenerar" solo con `integration.regenerate_webhook_key`; la confirmación avisa que
  el actual deja de funcionar en el momento y que hay que actualizar con el nuevo la URL de notificaciones del panel del
  proveedor; no se cierra mientras regenera; el resultado incierto queda como aviso en el panel hasta que el detalle se
  relea bien; "Identificador copiado" se quita al abrir la confirmación y si cambia la clave.
- **Credenciales y ciclo de vida:** "Reactivar" de una desconectada va por el formulario de credenciales y el de una
  inactiva por una confirmación sin cuerpo; el formulario arranca vacío (sin el campo público que muestra el detalle) y
  conserva el modo con que se abrió; sin el proveedor en el catálogo no pide credenciales. `403`, suspendida, `404`,
  `invalid_transition` y `name: taken` vacían el formulario y solo dejan cerrar.
- **Editar** (T-INT-55): manda solo lo que cambió (`name`, `configuration` o los dos); `configuration` va completa y, si
  no se tocó, no se valida ni se manda. Sin el proveedor en el catálogo, o si el esquema marca secreto un campo de la
  configuración, solo cambia el nombre. El catálogo se relee al abrir. Antes del `PATCH` relee la integración: si lo que
  iba a pisar ya no es lo que mostró, no manda nada y muestra los valores de ahora (el instante entre esa lectura y el
  `PATCH` queda sin cubrir: el contrato no tiene versión). Datos guardados que el esquema no declara se nombran (nunca su
  valor) y hay que aceptar con una casilla que se borran; cambiar solo el nombre no los toca.
- **Vínculos:** se ofrecen solo integraciones activas, con proveedor disponible y sin vínculo con la sucursal (uno
  desactivado se reactiva); ningún modo viene elegido cuando hay más de uno; con la sucursal inactiva "Vincular
  integración" queda deshabilitado con el motivo; `resource_inactive`, modo no admitido y nombre vacío para el
  proveedor (Q-441 a)) solo dejan cerrar. `provider-stores`/`provider-pos` se piden al apretar "Buscar", sin reintento.
  A operator y viewer (no leen el catálogo) los datos del vínculo se les muestran con el nombre técnico del campo.
- **Cajas:** se piden una vez por sucursal y cada vínculo activo muestra las suyas, activas o no ("Habilitada" / "No
  habilitada" según `is_usable`, que no mira credenciales, cuenta ni proveedor). "Crear caja" queda deshabilitado con el
  motivo si la sucursal o la integración no están activas, el proveedor no está disponible o el vínculo no tiene Store y
  el proveedor no admite la referencia a mano (Q-442 a)). Editar cambia solo el nombre (el texto aclara que el punto de
  venta no cambia); reactivar con el nombre ocupado pide cambiar uno de los dos. El `409 conflict` del alta dice los
  dos casos (nombre o punto de venta ya usado), porque el contrato los distingue solo en el `detail`. Si el vínculo deja
  de estar activo con un diálogo abierto, la tabla se va y el diálogo queda con su mensaje.
- **Campos del esquema** (`SchemaFields`): un `boolean` es una lista Sí/No (más "Sin especificar" si es opcional); las
  `choices` se muestran con su valor; un decimal con coma se rechaza con un aviso, sin convertirlo; una `pattern` que
  JavaScript no lee igual, y los topes de 32 campos y 16 KiB, los decide el backend.
- `BranchesTable` (módulo `tenancy`, SPEC-02) suma un enlace por fila a `/configuracion/sucursales/[id]`, en el
  lugar reservado para las cajas (SPEC-02 `design.md §3.9`). No cambia la spec 02.
- Esquemas de carga y errores (`context/07 §2`): `PageSkeleton` en el `loading.tsx` de Configuración, tarjetas y
  filas `Skeleton` con el título visible, `EmptyState`, `Alert` con "Reintentar"; `409 organization_suspended` → solo lectura; `403` → "sin permiso"; `account_already_connected` →
  "Esa cuenta ya está conectada en el Hub" (sin decir dónde). La UI nunca decide permisos: usa `allowed_actions`.
- **Datos guardados desactualizados (1.0.13, Q-457 a), §12.4):** `409 field_data_outdated` muestra un texto propio del
  frontend (no el `detail`), el mismo en todas las pantallas, en un `Alert` de error: no es un resultado incierto ni un
  rechazo del proveedor, y no ofrece reintentar (repetir da lo mismo hasta editar). Lo muestran `ConnectionTestButton`
  ("Probar conexión", `lib/connection-messages.ts::testErrorText`), `CredentialsDialog` (reemplazar y reactivar una
  desconectada, `lib/integration-action-errors.ts::actionRefusalOf`: vacía el formulario y solo deja cerrar, como
  `invalid_transition`), `BranchLinkDialog` y `BranchLinkStoreField` (alta de vínculo y "Buscar" Stores,
  `lib/branch-link-errors.ts`) y `CashRegisterDialog` (alta de Caja y "Buscar" puntos de venta,
  `lib/cash-register-errors.ts`). El texto vive en un solo lugar (`lib/connection-messages.ts::FIELD_DATA_OUTDATED_TEXT`,
  porque definirlo en `lib/integration-action-errors.ts` arma un ciclo de imports; ese módulo lo reexporta y de ahí lo
  toman los de vínculo y Caja). Como la sucursal no tiene "Editar" de la integración, el texto nombra dónde está la
  salida, sin nombrar campos ni secciones. Texto confirmado por el dueño el 2026-12-24: "Los datos guardados de esta
  integración no son compatibles con la versión actual del proveedor. Desde el detalle de la integración, usá «Editar» y
  guardá su configuración; si el aviso sigue, reemplazá sus credenciales."
- **Proveedor fuera del registry (1.0.15, Q-422 a), §6.2):** `409 provider_not_registered` muestra un texto propio
  del frontend (no el `detail`), el mismo en todas las pantallas, en un `Alert` de error: no es un resultado incierto
  ni un rechazo del proveedor, y no ofrece reintentar (repetir da lo mismo). Lo muestran las mismas pantallas y
  funciones que `field_data_outdated` (`CredentialsDialog` vacía el formulario y solo deja cerrar) y además el
  diálogo de "Editar" (`EditIntegrationForm`: `lib/edit-integration-errors.ts::editRefusalOf` deriva ese código en
  `actionRefusalOf`, que solo deja cerrar). El texto vive en un solo lugar,
  `lib/connection-messages.ts::PROVIDER_NOT_REGISTERED_TEXT`, por el mismo ciclo de imports. Las acciones se siguen
  ofreciendo (§6.5): el detalle ya avisa "Proveedor no disponible" y la pantalla no distingue un flag apagado, con el
  que esas acciones funcionan, de un provider fuera del registry. Texto confirmado por el dueño el 2026-12-26: "El
  proveedor de esta integración ya no está disponible en el Hub: no se puede operar con ella. No cambió nada."

### 3.10 Observabilidad (`C-16`, RNF-INT-04)
Logger `apps.integrations` (structlog JSON, `request_id`/`task_id` y `organization_id` ya ligados). Eventos:
| Evento | Campos |
|---|---|
| `integrations.connection_test` | `integration_id` (si existe), `provider_code`, `operation` (`manual`/`create`/`replace`/`reactivate`), `result`, `reason`, `duration_ms` |
| `integrations.connection_status_changed` | `integration_id`, `provider_code`, `from_status`, `to_status`, `reason`, `origin` (`test`/`real_operation`) — contable como métrica por estado |
| `integrations.context_resolved` | `integration_id`, `provider_code`, `operation`, `result`, `duration_ms` |
| `integrations.provider_auth_failure` | `integration_id`, `provider_code`, `operation`, `applied` (si el juego seguía vigente), `reason` (1.0.15: el del motor, solo para diagnóstico; el estado guarda `auth_invalid`, §4.7) |
| `integrations.provider_not_registered` | `integration_id`, `provider_code`, `operation` (`manual`, `replace`, `reactivate`, `edit`, `list_stores`, `list_pos`, `create_branch_link` o `create_cash_register`; ERROR, 1.0.15, Q-422 a)): una operación de la API buscó el adaptador de una integración cuyo provider no está en el registry; responde `409 provider_not_registered` (§6.2) |
| `integrations.cipher_key_missing` | `integration_id`, `cipher_key_id` (no secreto) |
| `integrations.reencrypt_batch` | `rows`, `skipped`, `failed`, `from_key_ids`, `to_key_id`, `duration_ms` (sin `organization_id` por fila) |
| `integrations.reencrypt_failed` | `integration_id`, `cipher_key_id` (juego que no descifra; no se escribe y el comando sale con código ≠ 0, ADR-0003 §5) |
| `integrations.reencrypt_audit_failed` | `rows`, `to_key_id` (ERROR, sin valores): una corrida interrumpida no pudo emitir `integration.credentials_reencrypted` de lo ya re-cifrado; se re-lanza el error original (ADR-0003 §6) |
| `integrations.platform_operator_refused` | `command`, `os_user` (WARNING): `--operator` fuera de la allowlist en el comando de re-cifrado (código 2); cada módulo nombra su evento con `apps.common.platform_operators.checked_operator` |
| `integrations.branch_link_not_saved` | `integration_id`, `branch_id`, `provider_code`, `reason` (WARNING; el `code` del error, o `error`): modo `create`, el proveedor creó el Store y la fila no se guardó (§4.6, §11.1) |
| `integrations.cash_register_not_saved` | los mismos campos: modo `create`, el proveedor creó el POS y la Caja no se guardó (§4.6, §11.1) |
| `integrations.field_data_outdated` | `integration_id` (o `branch_link_id`), `provider_code`, `section`, `from_version`, `to_version`, `stored_version` (1.0.11: la versión guardada; con `step_failed`, `from_version`/`to_version` son las del paso), `kind` (`step_failed`/`invalid_result`/`newer_than_adapter`), `operation` (`resolve`/`read_detail`/`edit`/`command`; el reemplazo de credenciales y la reactivación arman el contexto del proveedor y loguean `resolve`) — ERROR en todas las operaciones (son datos que el sistema no puede usar, ADR-0015 §6); nunca valores ni nombres de campos (§12.4) |
| `integrations.field_data_audit_failed` | `rows`, `provider_code` (ERROR, sin valores): una organización del comando no pudo emitir `integration.field_data_migrated`; se relanza el error (como `reencrypt_audit_failed`, §12.5) |
| `integrations.field_data_migrated_batch` | `provider_code`, `to_version`, `rows`, `skipped`, `failed`, `unregistered`, `dry_run`, `duration_ms` (por corrida del comando, §12.5; sin `organization_id` por fila) |

`integrations.context_resolved` lleva `result` ∈ {`resolved`, `not_found`, `without_credentials`,
`provider_not_registered`, `cipher_key_missing`, `decrypt_failed`, `field_data_outdated` (1.0.10, §12.4)} (ERROR los
cuatro últimos; `provider_not_registered` desde la 1.0.15, Q-422 a): antes WARNING). `integrations.connection_test`
usa `result=stale` cuando una prueba a pedido se descarta (§4.4) y `result=error` (WARNING) si la llamada lanzó una
excepción fuera de la taxonomía. El rechazo de `provider_session` por `IntegrationNotUsable` no se loguea (§3.7).
Reglas de nombres (`context/08 §6`): nunca `state`, `code`, ni claves con `token`, `secret`, `credential`,
`session`, `signature`, `auth` (la redacción los tapa y se pierde el dato): se usa `*_status`, `reason`,
`cipher_key_id`. Nunca se loguea el `webhook_route_key` (las rutas van por plantilla, Q-041), ni `configuration`,
ni campos del esquema. Si SPEC-00 suma un backend de métricas, `connection_status_changed` es el punto del contador.

## 4. Flujos principales

### 4.1 Alta de integración (RF-INT-02)
```mermaid
sequenceDiagram
  participant FE as Next.js (owner/admin)
  participant API as POST /api/integrations/
  participant S as services.create_integration
  participant ENG as engine (adaptador)
  participant DB as PostgreSQL
  FE->>API: {provider_code, name, environment, credentials, configuration}
  API->>S: (ctx, payload)
  S->>S: provider habilitado? · validate_section (RN-INT-07) · normalize_name
  alt inválido
    S-->>FE: 400 validation_error (nombra el campo, nunca el valor, y sin nombrar un campo desconocido, §6.2) — sin llamar al adaptador
  end
  S->>DB: pre-chequeo: nombre libre entre activas (lectura for_tenant)
  alt ocupado
    S-->>FE: 409 conflict (name)
  end
  S->>ENG: adapter(candidato en memoria).test_connection() — fuera de transacción, con timeout
  S->>S: decide_save(outcome, known_account=None, CREATE)
  alt Reject (auth_invalid / provider_validation / rejected / not_found)
    S-->>FE: 400 connection_test_failed {reason} — nada guardado
  end
  S->>DB: atomic: ensure_writable · INSERT integration (savepoint) · INSERT credential_set (seal) · audit integration.created
  alt IntegrityError integration_unique_active_name
    S-->>FE: 409 conflict (name)
  else IntegrityError integration_account_reserved
    S-->>FE: 409 account_already_connected (cuerpo constante)
  end
  S-->>FE: 201 {integración + management + connection_test:{result, reason}}
```
El `webhook_route_key` se genera en el `INSERT` (`secrets.token_urlsafe(32)`, 43 caracteres). El `created_by` es el
usuario del `ctx`. `integration.created` lleva `provider_code`, `environment`, `connection_status` inicial y los
**nombres** de los campos cargados.

### 4.2 Qué se guarda según la prueba (`domain/connection.py`, puro)
`Outcome` = `Connected(account_id)` | `AuthInvalid(reason)` | `Unreachable(reason)` | `Raised(kind, reason)` con
`kind ∈ {validation, rejected, not_found, unknown}` (las excepciones de RF-ENG-07).

| Outcome | `decide_save` (alta / reemplazo / reactivación de una desconectada) | `decide_manual_test` |
|---|---|---|
| `Connected(A)`, sin cuenta conocida | `Save(connected, account=A, unconfirmed=false)` | `Apply(connected, account=A, unconfirmed=false)` |
| `Connected(A)`, cuenta conocida `X = A` | `Save(connected, unconfirmed=false)` | `Apply(connected, unconfirmed=false)` (confirma la cuenta, Q-430 a)) |
| `Connected(A)`, cuenta conocida `X ≠ A` | `Reject(account_mismatch)` (RN-INT-19, Q-427) | `Apply(connection_error, reason=account_mismatch)`, cuenta y `account_unconfirmed` sin cambio → respuesta `409 account_mismatch` (Q-430 a)) |
| `AuthInvalid` | `Reject(connection_test_failed, auth_invalid)` | `Apply(credentials_invalid, reason)`, `account_unconfirmed` sin cambio |
| `Raised(validation \| rejected \| not_found)` | `Reject(connection_test_failed, <kind>)` (Q-425) | `Apply(connection_error, reason)` (Q-425), `account_unconfirmed` sin cambio |
| `Unreachable` / `Raised(unknown)`, sin cuenta conocida (alta, o reemplazo/reactivación de una que nunca tuvo cuenta) | `Save(connection_error, reason, unconfirmed=false)`: ya no es utilizable por cuenta desconocida (Q-423) | `Apply(connection_error, reason)` |
| `Unreachable` / `Raised(unknown)`, cuenta conocida `X` (reemplazo o reactivación) | `Save(connection_error, reason, unconfirmed=true)`, cuenta sin cambio (Q-407, Q-425, **Q-430 a)**) | `Apply(connection_error, reason)`, `account_unconfirmed` sin cambio |

"Cuenta ya tomada" no la decide el dominio: la detecta el índice único al escribir `account_id` (o al volver a
`status='active'` una desconectada con cuenta conocida). En `decide_save` eso es `Reject(account_already_connected)`
y no se guarda nada; en `decide_manual_test` se aplica `connection_error` + `account_already_connected` **sin** la
cuenta, y la respuesta es `409 account_already_connected` (AC-INT-36). El cuerpo de ese `409` es constante: ni
organización, ni integración, ni la cuenta. Un test recorre la tabla completa.

**Cuenta sin confirmar (Q-430 a)).** `account_unconfirmed = true` significa "el juego vigente se guardó sin una
prueba que confirmara la cuenta conocida". Solo lo pone `decide_save` en la última fila; solo lo limpia una prueba
(a pedido o al guardar) que devuelve `Connected` con la cuenta conocida, y desconectar (que borra el juego). Una
operación real exitosa no lo limpia (RN-INT-21: no cambia el estado). Mientras sea `true`, la integración no es
utilizable para cobros nuevos (`get_usable_integration` y `lock_integration_for_new_charge`, reason
`account_unconfirmed`); los procesos de sistema sobre cobros existentes siguen (RN-INT-15).

**`409` con estado escrito.** En la prueba a pedido, `account_mismatch` y `account_already_connected` aplican el
estado dentro del `atomic` y el error se lanza **después** de cerrarlo (como `transition.rejected`, SPEC-02 §3.3),
así el rollback no se lleva el estado; un test verifica que tras el `409` el estado persistido es `connection_error`
con ese `reason` (AC-INT-36, AC-INT-45).

### 4.3 Reemplazo de credenciales y reactivación de una desconectada (RN-INT-06, RN-INT-22, Q-427)
1. Validar el juego contra el esquema (sin lock). Leer la integración `for_tenant(ctx)` (`404` si es de otra org).
   Reemplazo sobre una desconectada, o reactivación de una que no lo está → `409 invalid_transition` +
   `transition.rejected`. Reactivación: pre-chequeo de nombre libre (`400 validation_error`/`taken`).
2. Recordar `known_account` y el `id` y la `version` del juego vigente (o `None`); en una reactivación, también
   `disconnected_at`. El juego de una reactivación es una fila nueva que empieza otra vez en `version=1`: la versión sola
   no distingue dos juegos.
3. `test_connection()` con el juego candidato en memoria, fuera de transacción → `decide_save(...)`.
4. `atomic`: `ensure_writable` → `select_for_update(no_key=True)` de la integración → si cambió el estado, la
   cuenta, `disconnected_at` o el juego (`id` o `version`) desde el paso 2, `409 conflict` (otra escritura ganó; se reintenta) → escribir:
   - reemplazo: una sola `UPDATE` de `credential_set` (`ciphertext`, `key_id`, `public_fields`,
     `secret_field_names`, `version+1`, `credentials_updated_at`, `updated_by`) + campos de conexión y
     `account_unconfirmed` según `decide_save` (§4.2);
   - reactivación: `INSERT` del juego + `status='active'`, `deactivated_at=NULL`, `disconnected_at=NULL`,
     `account_unconfirmed` según `decide_save`.
   La escritura va en un savepoint: `IntegrityError` de `integration_account_reserved` → `409
   account_already_connected`, de `integration_unique_active_name` → `400 validation_error` (`taken`); nada
   guardado.
5. Eventos: `integration.credentials_replaced` (o `integration.reactivated` con `with_new_credentials=true`) y, si
   cambió, `integration.connection_status_changed` (`origin=test`).
Una resolución concurrente lee la fila vieja o la nueva (MVCC + una sola `UPDATE`): nunca una mezcla (AC-INT-09).
Dos `admin` a la vez: el segundo espera el lock, ve la `version` nueva y recibe `409 conflict`; si los dos pasaron el
paso 4 en orden, queda el último juego y hay un evento por cada uno (spec §12).

### 4.4 Prueba de conexión a pedido (RF-INT-05)
Throttle por integración (§6.3) → leer integración (desconectada → `409 invalid_transition`) → resolver el juego
vigente (`id` y `version` v) → `test_connection()` fuera de transacción → `decide_manual_test` → `atomic`: lock de la fila;
si el `id` o la `version` ya no son esos, el resultado se descarta (log `integrations.connection_test`, `result=stale`) y la
respuesta es `409 conflict` ("las credenciales cambiaron, probá de nuevo") → si no, aplica estado, `reason`,
`connection_checked_at`, `account_unconfirmed` y, si corresponde, `account_id` (savepoint; colisión → §4.2) →
evento de cambio de estado solo si cambió (Q-419 a)) → se cierra el `atomic` → recién ahí, si el resultado fue
`account_mismatch` o `account_already_connected`, se lanza el `409` (el estado ya quedó confirmado, §4.2).
Respuesta `200 {connection_status, connection_reason, connection_checked_at, account_id}` (`ConnectionTestResult` del
contrato; `account_unconfirmed` no viaja en esta respuesta, H-15).

### 4.5 Desconectar frente a un cobro nuevo (RN-INT-24)
- **Desconectar**: `atomic` → `ensure_writable` → `select_for_update()` (**`FOR UPDATE`**) de la integración →
  `decide_integration_event(status, DISCONNECT)` → `PendingChargesPort.has_pending_charges(ctx, id)` → si hay, `409
  pending_charges` sin cambios → si no, `DELETE` del `credential_set`, `status='disconnected'`,
  `disconnected_at=now()`, `deactivated_at=now()` si venía de `active` (si venía de `inactive` conserva el suyo;
  así se cumple `integration_active_coherent`), `connection_status='unverified'`, `connection_reason=NULL`,
  `connection_checked_at=NULL`, `account_unconfirmed=false`, `account_id` se conserva → `integration.disconnected`.
- **Cobro nuevo (SPEC-06)**: dentro de su transacción, antes de insertar el cobro, `lock_integration_for_new_charge`
  = `SELECT … FROM integrations_integration WHERE organization_id=%s AND id=%s FOR KEY SHARE` y re-chequeo de
  "utilizable" con las mismas condiciones que `get_usable_integration` (activa, cuenta conocida, **no**
  `account_unconfirmed`, **no** `credentials_invalid` (Q-440 a)), provider disponible, capacidad; en ese orden, gana la
  primera que falla). El lock no recibe la capacidad: exige al menos una de cobro, y la exacta ya la pidió
  `get_usable_integration`. `FOR KEY SHARE` choca con el `FOR UPDATE` de desconectar y no con las `UPDATE` de estado de conexión
  (`NO KEY UPDATE`), así que los cobros no se serializan entre sí:
  - si el cobro toma el lock primero, inserta su `pending` y confirma; desconectar espera, ve el `pending` y rechaza;
  - si desconectar va primero, el cobro espera, relee `disconnected` y no se crea.
  La llamada al proveedor del cobro va **después** de confirmar el `pending` (es de SPEC-06), nunca con el lock.
  **Reemplazo entre el lock y la llamada (Q-430 a)).** `FOR KEY SHARE` no choca con el `FOR NO KEY UPDATE` del
  reemplazo de credenciales, así que entre que el cobro confirma su `pending` (con el juego J1, versión v) y que
  llama al proveedor puede guardarse J2 con `UNREACHABLE` y `account_unconfirmed=true`. Por eso
  `lock_integration_for_new_charge` devuelve `NewChargeLock` con el `id` del juego y su versión v (Q-439 a)) y SPEC-06 abre
  `provider_session(..., operation="create_charge", new_charge=lock)`: la sesión resuelve en **una** lectura la
  integración y su juego y, si el juego ya no es ese (otro `id` u otra versión) o la integración dejó de ser utilizable (inactiva, desconectada,
  `account_unconfirmed`, `credentials_invalid`), lanza `IntegrationNotUsable` sin descifrar nada ni llamar al proveedor. Si el juego
  coincide, la sesión usa J1, cuya cuenta estaba confirmada: un reemplazo que llegue después de esa lectura no
  cambia el juego que se usa. Qué hace SPEC-06 con su `pending` cuando la sesión falla es de SPEC-06 (§11.3).
- `bounded_lock_wait()` de `common/tenancy/locks.py` acota la espera (5 s → `503 organization_busy`).

### 4.6 Vínculo y Caja con efecto en el proveedor (RN-INT-12, RN-INT-23, Q-424, Q-428)
- **Claves estables** (`domain/external_keys.py`): `store_key(integration_id, branch_id)` y `pos_key(integration_id,
  branch_id, name_key(name))` = `"hub" + sha256(...)[:32]` (hex, sin datos legibles). `name_key` es el nombre recortado y
  en minúsculas, como lo compara la unicidad de la Caja: " Caja 1 " y "caja 1" piden el mismo POS. El adaptador las usa como
  identificador externo de "crear si no existe" (RN-MP-13): un doble clic o un reintento tras timeout pide el mismo
  recurso y no lo duplica.
- **Crear vínculo** (`store_mode`): `create` → `ensure_store(EnsureStore(store_key, branch.name, data))`; `import`
  → `list_stores()` y la `store_ref` tiene que estar en la lista (si no, `400 validation_error` en `store_ref`);
  `manual` → `store_ref` obligatoria, sin llamar al adaptador; `none` → sin referencia. `create`/`import` sin
  `POS_MANAGEMENT` → `409 capability_not_supported`; `manual`/`none` con `POS_MANAGEMENT` → `400 validation_error`
  (`not_available`) en `store_mode` (Q-438 a)).
- **Nombre que va al proveedor (Q-437 a)).** `ensure_store` y `ensure_pos` reciben el nombre sin los caracteres que el
  motor rechaza (categorías Unicode Cc, Cf, Zl y Zp) y sin espacios en los bordes; la `Branch` y la Caja no cambian. Las
  claves estables no dependen de esa limpieza. Si el nombre queda vacío, el modo `create` responde `400
  validation_error` (`invalid`) en `branch_id` (vínculo) o `name` (Caja), sin llamar al proveedor (Q-441 a)); `import`
  no manda el nombre y no lo mira.
- **Vínculo sin Store (Q-442 a)).** Crear o importar una Caja sobre un vínculo con `store_ref` vacía responde `400
  validation_error` (`not_available`) en `mode`, sin llamar al proveedor. Solo puede pasar con un vínculo anterior a que
  su adaptador declare `POS_MANAGEMENT` (Q-438 a)).
- **Integración y `Branch` activas (Q-431 b)).** Crear un vínculo o una Caja exige `integration.status='active'` y
  `branch.is_active`; si no, `409 resource_inactive` con `reason ∈ {integration_inactive, branch_inactive}` (se
  chequea primero la integración), sin crear nada y **sin llamar al proveedor**. Una integración inactiva con
  credenciales y una desconectada dan lo mismo. Como una integración `active` siempre tiene su `credential_set`
  (§10 de la spec; lo mantienen alta, reactivación y desconexión, y un test lo verifica), los modos `create`/`import`
  nunca encuentran una integración sin credenciales en estas altas; `integration_without_credentials` queda solo
  para las listas de `provider-stores`/`provider-pos` sobre una desconectada. Q-431 b) cubre **solo la creación**:
  reactivar un vínculo o una Caja se permite aunque la integración o la `Branch` estén inactivas, y quedan no
  utilizables para cobros nuevos por RN-INT-26 hasta que todo vuelva a estar activo.
- **Crear Caja** (`mode`): además exige el vínculo `Branch` + integración y que esté activo (si no, `409
  branch_link_required` con `reason ∈ {missing, inactive}`; orden: `resource_inactive` antes que
  `branch_link_required`). `create` → `ensure_pos(EnsurePos(pos_key, link.store_ref, name))`; `import` →
  `list_pos(link.store_ref)` (el motor recibe la `store_ref` del vínculo; 04 no filtra, §3.6) y la `provider_ref`
  tiene que estar; `manual` → `provider_ref`
  obligatoria, sin adaptador. Misma regla de capacidad (`manual` con `POS_MANAGEMENT` → `not_available` en `mode`).
- **Orden de las respuestas** (lo que hace el código; el primero que falla responde):
  - vínculo: organización suspendida (`409 organization_suspended`, antes de llamar al proveedor; la ruta ya la rechaza)
    → integración y `Branch` de la organización (`404`) → modo y capacidad (`409 capability_not_supported` en el acto;
    `not_available` en `store_mode`) → datos del cuerpo, juntos en un `400 validation_error` (`store_ref` en
    `create`/`none` → `unknown_field`; faltante en `import`/`manual` → `required`; nombre vacío para el proveedor →
    `branch_id`: `invalid`; `data.<campo>` contra el esquema) → actividad (`409 resource_inactive`) → unicidad (`409
    conflict`: el par y después la referencia) → proveedor (en `import`, una `store_ref` que no lista → `400` `invalid`);
  - Caja: lo mismo hasta la capacidad (`mode`) → referencia y nombre (`provider_ref` en `create` → `unknown_field`;
    nombre vacío para el proveedor → `name`: `invalid`) → actividad → vínculo (`409 branch_link_required`) → Store del
    vínculo (`400` `mode`: `not_available`, Q-442 a)) → unicidad (`409 conflict`: nombre entre las activas del vínculo y
    después `provider_ref` en la integración) → proveedor (en `import`, una `provider_ref` que no lista → `400` `invalid`).
  Los dos `409 conflict` de cada alta se distinguen solo por el `detail`; el de `provider_ref` cubre también el POS de
  una Caja inactiva o renombrada. `PATCH` de una Caja valida el cuerpo antes de `ensure_writable` y del lock (en el
  servicio, un `400` aunque la organización esté suspendida; por la API la ruta rechaza antes la suspendida).
- Pasos: validar → chequeo de actividad (lectura; integración, `Branch`, vínculo) → pre-chequeo de unicidad
  (lectura) → llamada al proveedor dentro de `provider_session` (fuera de transacción) → `atomic`: `ensure_writable`
  → `select_for_update(no_key=True)` de la integración → `lock_branch(ctx, id)` de SPEC-02 → (Caja)
  `select_for_update(no_key=True)` del vínculo → **re-chequeo de actividad de los tres bajo lock** (así no se cruza
  con desactivar la integración, la `Branch` o el vínculo; si alguno cambió, `409 resource_inactive` o
  `branch_link_required` y nada local) → `INSERT` en savepoint (`IntegrityError` → `409 conflict` con el campo) →
  evento. Orden fijo de locks: organización → integración → `Branch` → vínculo. Si el re-chequeo falla después de
  haber creado el recurso en el proveedor, queda como en el punto siguiente (se reusa por la clave estable).
- Si el `INSERT` falla después de crear el recurso en el proveedor, el recurso queda creado y un reintento con los
  mismos datos lo reusa por la clave estable; en modo `create` se loguea `integrations.branch_link_not_saved` o
  `integrations.cash_register_not_saved` (§3.10). Una Caja renombrada no cambia su POS (no hay `update_pos` en el
  contrato): crear otra Caja con el nombre viejo reusa ese POS y choca con `cash_register_unique_provider_ref` →
  `409 conflict` (`provider_ref`) que el texto de la UI explica.
- Errores del proveedor: `ProviderUnavailable`/`RateLimited`/`Unknown` → `503 provider_unavailable` (nada local;
  incluye `existence_ambiguous`, `connection_failed`, `response_unreadable` e `invalid_provider_response`, §6.2);
  `ProviderAuthError` → `provider_session` marca `credenciales inválidas` (§4.7) y la respuesta es `409
  provider_rejected` con `reason=auth_invalid`; validación/rechazo/no encontrado → `409 provider_rejected` con su
  `reason` (incluye `too_many_resources` de `list_stores`/`list_pos` y `pos_store_mismatch` de `ensure_pos`, §6.2).
- **Reactivar un vínculo** (Q-429): `select_for_update` del vínculo → `decide_link_event` → `is_active=true`, sin
  llamar al proveedor → `branch_link.reactivated`. No exige integración ni `Branch` activas (Q-431 b) es solo para
  crear); lo mismo reactivar una Caja. Lo que quede reactivado sobre algo inactivo no es utilizable (RN-INT-26,
  AC-INT-46).

### 4.7 `ProviderAuthError` en una operación real (RF-INT-13, Q-409)
`provider_session(ctx, integration_id, operation=…, new_charge=None)`, en este orden literal: (1) verifica que no hay
transacción abierta; (2) **una sola lectura** de la integración y su juego de credenciales (`version` v, todavía
cifrado); (3) si `operation` crea un cobro nuevo, exige `new_charge` y comprueba sobre esa misma fila
que el juego es el de `new_charge` (`id` y versión v, Q-439 a)) y las condiciones de "utilizable" de RN-INT-26 (activa, cuenta conocida,
`account_unconfirmed=false`, no `credentials_invalid`, provider disponible, capacidad); si falla, `IntegrationNotUsable` sin descifrar ni llamar
al proveedor (§4.5); (4) recién entonces descifra (§4.8); (5) instancia el adaptador; (6) `yield`. Si el bloque lanza `ProviderAuthError`:
`report_provider_auth_error(ctx, integration_id, credential_set_id, version=v, reason, operation)` abre su propia transacción, toma el
lock de la fila y, **solo si el juego vigente sigue siendo ese, por `id` y versión** (un reemplazo o una reactivación posteriores no se pisan), pasa a
`credentials_invalid` (si no lo estaba) con `connection_reason=auth_invalid`, el motivo que guarda la prueba de conexión
(1.0.15, H-4; el `reason` del motor va solo al log `provider_auth_failure`), y emite
`integration.connection_status_changed` (`reason=auth_invalid`, `origin=real_operation`, `operation`), con actor
`SYSTEM` (`name="provider_auth_error"`); no llama a `ensure_writable` (es un cambio de
estado del sistema, como los de `SystemActor`, RN-INT-15). Después re-lanza el mismo error: no hay reintento ni
renovación. Una operación exitosa no toca el estado.

### 4.8 Resolución de credenciales (RF-INT-08)
`resolve_integration_context(ctx, id)`: `Integration.objects.for_tenant(ctx)` + su `credential_set` (una consulta
con `select_related`) → desconectada → `IntegrationWithoutCredentials` → `open_sealed(keyring, ctx.organization_id,
id, sealed)` → `Credentials(values)` armada con los campos secretos descifrados **y** los no secretos de
`public_fields` (toda la sección `credentials` del esquema; `Credentials` no es serializable ni `Mapping`, §3.6) →
`IntegrationContext(integration_id, organization_id, environment, account_id, credentials, configuration)` → log
`integrations.context_resolved`. Con el `ctx` de otra organización la
fila no existe (`NotFound`) y nada se descifra (AC-INT-16); aunque alguien copiara el texto cifrado a otra fila, el
AAD no coincide (`CredentialDecryptError`).

## 5. Datos
Todas las PK `UUID` v4, fechas `timestamptz` UTC, enums `varchar` + `CheckConstraint`, `NoHardDeleteMixin` salvo
`CredentialSet` (que se borra al desconectar). Todas heredan `TenantModel`. JSON con `JSONField` (`jsonb`).

| Tabla | Columnas | Constraints / índices | Notas |
|---|---|---|---|
| `integrations_integration` | `id`, `organization_id`, `provider_code varchar(32)`, `name varchar(120)`, `environment varchar(16)`, `status varchar(16) default 'active'`, `connection_status varchar(24) default 'unverified'`, `connection_reason varchar(48) null`, `connection_checked_at null`, `account_id varchar(128) null`, `account_unconfirmed bool default false` (Q-430 a)), `configuration jsonb default {}`, `field_schema_version smallint not null db_default 1` (versión de `configuration`, 0005, §12.2), `webhook_route_key varchar(64)`, `created_by_id` FK user PROTECT, `created_at`, `updated_at`, `deactivated_at null`, `disconnected_at null` | `integration_status_valid` (`active, inactive, disconnected`) · `integration_environment_valid` (`test, production`) · `integration_connection_status_valid` (`unverified, connected, connection_error, credentials_invalid`) · `integration_name_not_blank` · `integration_unique_active_name` único `(organization_id, lower(name)) WHERE status='active'` (Q-426) · **`integration_account_reserved`** único `(provider_code, environment, account_id) WHERE account_id IS NOT NULL AND status <> 'disconnected'` (Q-403, Q-423, Q-427) · `integration_account_not_blank` (`account_id IS NULL OR account_id <> ''`) · `integration_connected_has_account` (`connection_status <> 'connected' OR account_id IS NOT NULL`) · `integration_reason_coherent` (`(connection_status IN ('unverified','connected')) = (connection_reason IS NULL)`) · `integration_active_coherent` (`(status='active') = (deactivated_at IS NULL)`) · `integration_disconnected_coherent` (`(status='disconnected') = (disconnected_at IS NOT NULL)` y `status <> 'disconnected' OR connection_status='unverified'`) · `integration_unconfirmed_coherent` (`NOT account_unconfirmed OR (account_id IS NOT NULL AND connection_status <> 'connected' AND status <> 'disconnected')`, Q-430 a)) · único `webhook_route_key` · `integration_field_schema_version_positive` (`field_schema_version >= 1`, 0005) · `integration_org_id_uniq (organization_id, id)` · índice `(organization_id, status, name)` | `account_id` nunca cambia una vez conocido (servicio + test; un trigger se descarta, §11). `account_unconfirmed` va en `0001_integration` (todavía no hay datos: reversible bajando la migración). Sin tabla `providers` (Q-416 a)) |
| `integrations_credentialset` | `id`, `organization_id`, `integration_id` **único**, `version int`, `key_id varchar(32)`, `format_version smallint`, `ciphertext bytea`, `public_fields jsonb default {}`, `field_schema_version smallint not null db_default 1` (versión de `public_fields`, 0005, §12.2), `secret_field_names jsonb default []`, `credentials_updated_at`, `updated_by_id` FK user PROTECT, `created_at`, `reencrypted_at null` | `credentialset_one_per_integration` · `credentialset_version_positive` · `credentialset_format_v1` (`format_version = 1`) · `credentialset_key_id_valid` (`key_id ~ '^[a-z0-9-]{1,32}$'`) · `credentialset_ciphertext_min` (`octet_length(ciphertext) >= 28`) · `credentialset_field_schema_version_positive` (0005) · índice `(key_id)` (progreso de la rotación) · FK compuesta → integración | La AAD usa el `organization_id` y el `integration_id` de la fila (ADR-0003 §3). `__repr__` = PK |
| `integrations_branchlink` | `id`, `organization_id`, `branch_id` FK `tenancy.Branch` PROTECT, `integration_id` FK PROTECT, `store_ref varchar(128) ''`, `store_origin varchar(16)`, `data jsonb default {}`, `is_active bool default true`, `deactivated_at null`, `created_by_id`, `created_at`, `updated_at` | **`branch_link_one_per_pair`** único `(organization_id, branch_id, integration_id)` (Q-429; destino de la FK de la Caja) · `branch_link_store_origin_valid` (`created, imported, manual, none`) · `branch_link_store_ref_coherent` (`(store_origin='none') = (store_ref='')`) · `branch_link_unique_store_ref` único `(integration_id, store_ref) WHERE store_ref <> ''` (Q-432 a)) · `branch_link_active_coherent` · FK compuestas → `Branch` y → integración · índices `(organization_id, branch_id, is_active)`, `(organization_id, integration_id, is_active)` | `data` validado contra `field_schema.branch_link` |
| `integrations_cashregister` | `id`, `organization_id`, `branch_id` FK PROTECT, `integration_id` FK PROTECT, `name varchar(120)`, `provider_ref varchar(128)`, `origin varchar(16)`, `is_active bool default true`, `deactivated_at null`, `created_by_id`, `created_at`, `updated_at` | `cash_register_unique_active_name` único `(organization_id, branch_id, integration_id, lower(name)) WHERE is_active` (Q-413 a)) · `cash_register_unique_provider_ref` único `(integration_id, provider_ref)` (Q-413 a)) · `cash_register_name_not_blank` · `cash_register_provider_ref_not_blank` · `cash_register_origin_valid` (`created, imported, manual`) · `cash_register_active_coherent` · `cash_register_org_id_uniq (organization_id, id)` (destino de la FK compuesta de SPEC-06) · **FK compuesta `(organization_id, branch_id, integration_id)` → `branchlink`** · índice `(organization_id, branch_id, integration_id, is_active, name)` | Una Caja no existe sin su vínculo (lo garantiza la base) |

- Normalización en servicios: `strip()` de `name`; textos del esquema según su `FieldSpec`. Comparación de nombres
  por `lower()` (como `Branch`).
- Unicidades sin `full_clean`/`UniqueValidator` (Q-229): la constraint decide y el servicio traduce el
  `IntegrityError` por `constraint_name` (como `services/branches.py::_taken_field`).

### 5.1 FK compuestas (ADR-0002 §1, RN-INT-13)
Django 5.2 no declara FK compuestas: se crean con `migrations.RunSQL(sql=…, reverse_sql=…)` en la misma migración
que la tabla, además de la FK simple que usa el ORM:
- `credentialset (organization_id, integration_id) → integrations_integration (organization_id, id)`;
- `branchlink (organization_id, branch_id) → tenancy_branch (organization_id, id)` (`branch_org_id_uniq` ya existe)
  y `branchlink (organization_id, integration_id) → integrations_integration (organization_id, id)`;
- `cashregister (organization_id, branch_id, integration_id) → integrations_branchlink (organization_id, branch_id,
  integration_id)`.
Todas `ON DELETE RESTRICT`. Un test inserta por SQL una fila que mezcla organizaciones y espera `IntegrityError`
(AC-INT-19, AC-INT-34).

### 5.2 Unicidad entre organizaciones y RLS (RNF-INT-06)
- `integration_account_reserved` es el único invariante que cruza organizaciones y lo hace **un índice único**, no
  una consulta: ningún servicio lee integraciones de otra organización, no hace falta `unscoped`. Con RLS (Q-215),
  PostgreSQL sigue verificando la unicidad sobre todas las filas aunque la política oculte las ajenas, así que la
  regla no depende de un bypass. El rechazo no revela más que lo que Q-403 acepta ("esa cuenta ya está conectada").
- `webhook_route_key` se busca antes de conocer el tenant (SPEC-07): scope de modelo `Integration.by_webhook_route_key`
  (de solo lectura, una fila por igualdad) permitido solo en `selectors/webhook_routing.py`
  (`RESTRICTED_SCOPE_ALLOWLIST`). Con RLS necesita la misma política de bypass que la resolución del tenant
  (ADR-0001 §8 c)).
- El re-cifrado enumera organizaciones con `unscoped(PLATFORM_COMMAND)` (solo `organization_id`) y procesa cada una
  con `tenant_scope(system_context(org, PLATFORM_COMMAND))`, como los comandos de SPEC-02.

### 5.3 Migraciones (`C-17`)
`0001_integration` (depende de `tenancy.0004_branch` y `identity`), `0002_credential_set`, `0003_branch_link`,
`0004_cash_register`. Solo esquema, sin datos; `RunSQL` siempre con `reverse_sql`; nombres descriptivos
(`lint_migrations`); ida y vuelta en el job `migrations` de CI. Bajar a `zero` no pierde datos ajenos (tablas nuevas,
sin columnas en tablas de otras apps). **1.0.10:** `0005_field_schema_version` (dos `AddField` con `db_default=1` y
dos `CheckConstraint`; vuelta con guarda, §12.2) y, por Q-453 a), `0006_branch_link_field_schema_version`. Ninguna
copia ni transforma datos: la migración de los datos del esquema es del adaptador y del comando, no de Django (ADR-0015).

## 6. Contratos de API
Todas tenant-scoped (`X-Organization-Id`), `application/problem+json`, paginación por defecto de SPEC-00. Entradas
estrictas. Sin `DELETE` (`405`).

### 6.1 Endpoints
| Método | Ruta | Acción | Request | Response | Errores |
|---|---|---|---|---|---|
| GET | `/api/integration-providers/` | `integration_provider.list` | — | `200 [{provider_code, display_name, environments[], capabilities[], fields:{credentials[], configuration[], branch_link[]}}]` (`FieldSpec` tal cual, sin valores) | 403 |
| GET | `/api/integrations/` | `integration.read` | `?status=active\|inactive\|disconnected` | `200 [Integration]` (§6.5) | 400/404 org |
| POST | `/api/integrations/` | `integration.create` | `{provider_code, name, environment, credentials{}, configuration{}}` | `201 Integration + connection_test{result, reason}` | 400 `validation_error` (`provider_code`: `not_available`), 400 `connection_test_failed`, 409 `conflict` (name), 409 `account_already_connected`, 409 `organization_suspended`, 403 |
| GET | `/api/integrations/{id}/` | `integration.read` | — | `200 Integration` | 404 |
| PATCH | `/api/integrations/{id}/` | `integration.update` | `{name?, configuration?}` (configuración completa; `environment` → `read_only`) | `200 Integration` | 400, 403, 404, 409 `conflict` / `provider_not_registered` (solo con `configuration`, §6.2) |
| PUT | `/api/integrations/{id}/credentials/` | `integration.replace_credentials` | `{credentials{}}` | `200 Integration + connection_test` | 400 `validation_error` (esquema, `too_large`), 400 `connection_test_failed`, 409 `account_mismatch` / `account_already_connected` / `invalid_transition` / `conflict` / `field_data_outdated` (§12.4) / `provider_not_registered` (§6.2) |
| POST | `/api/integrations/{id}/test-connection/` | `integration.test_connection` | — | `200 {connection_status, connection_reason, connection_checked_at, account_id}` | 409 `account_already_connected` / `account_mismatch` / `invalid_transition` / `conflict` / `field_data_outdated` (§12.4) / `provider_not_registered` (§6.2), 429 `throttled` |
| POST | `/api/integrations/{id}/deactivate/` | `integration.deactivate` | — | `200 Integration` | 409 `invalid_transition` |
| POST | `/api/integrations/{id}/reactivate/` | `integration.reactivate` | `{credentials?}` (obligatorio si está desconectada) | `200 Integration` (+ `connection_test` si hubo prueba) | 400 `validation_error` (`credentials`: `required`; `name`: `taken`), 400 `connection_test_failed`, 409 `account_mismatch` / `account_already_connected` / `invalid_transition` (también con `credentials` sobre una que no está desconectada) / `conflict` / `field_data_outdated` (solo con `credentials`, §12.4) / `provider_not_registered` (solo con `credentials`, §6.2) |
| POST | `/api/integrations/{id}/disconnect/` | `integration.disconnect` | — | `200 Integration` | 409 `pending_charges` / `invalid_transition` |
| POST | `/api/integrations/{id}/webhook-key/regenerate/` | `integration.regenerate_webhook_key` | — | `200 {webhook_route_key}` | 403, 404, 409 suspendida |
| GET | `/api/integrations/{id}/capabilities/` | `integration.capabilities` | — | `200 {capabilities[]}` | 404 |
| GET | `/api/integrations/{id}/provider-stores/` | `integration.provider_lookup` | — | `200 [{ref, name}]` | 409 `provider_not_registered` (§6.2) / `capability_not_supported` / `integration_without_credentials` / `field_data_outdated` (§12.4) / `provider_rejected`, 429 `throttled` (§6.3), 503 `provider_unavailable` |
| GET | `/api/branch-links/` | `branch_link.read` | `?branch_id&integration_id&is_active` | `200 [BranchLink]` | 404 (filtro de otra org) |
| POST | `/api/branch-links/` | `branch_link.create` | `{branch_id, integration_id, store_mode, store_ref?, data{}}` | `201 BranchLink` | 400, 404, 409 `resource_inactive` / `conflict` / `provider_not_registered` (todos los modos, §6.2) / `capability_not_supported` / `field_data_outdated` (`create`/`import`, §12.4) / `provider_rejected`, 503 `provider_unavailable` |
| GET | `/api/branch-links/{id}/` | `branch_link.read` | — | `200 BranchLink` | 404 |
| POST | `/api/branch-links/{id}/deactivate/` · `/reactivate/` | `branch_link.deactivate` · `.reactivate` | — | `200 BranchLink` | 409 `invalid_transition` |
| GET | `/api/branch-links/{id}/provider-pos/` | `integration.provider_lookup` | — | `200 [{ref, name}]` (del Store del vínculo) | igual que `provider-stores` |
| GET | `/api/cash-registers/` | `cash_register.read` | `?branch_id&integration_id&is_active` | `200 [CashRegister]` | 404 (filtro de otra org) |
| POST | `/api/cash-registers/` | `cash_register.create` | `{branch_id, integration_id, name, mode, provider_ref?}` | `201 CashRegister` | 400, 404, 409 `resource_inactive` / `branch_link_required` / `conflict` / `provider_not_registered` (todos los modos, §6.2) / `capability_not_supported` / `field_data_outdated` (`create`/`import`, §12.4) / `provider_rejected`, 503 |
| GET · PATCH | `/api/cash-registers/{id}/` | `cash_register.read` · `.update` | `{name}` | `200 CashRegister` | 404, 409 `conflict` |
| POST | `/api/cash-registers/{id}/deactivate/` · `/reactivate/` | `cash_register.deactivate` · `.reactivate` | — | `200 CashRegister` | 409 `invalid_transition`, 400 `taken` (reactivar con nombre ocupado) |

**Listas del proveedor (`provider-stores`, `provider-pos`).** El orden es: `404` de la integración o del vínculo,
`409 provider_not_registered` (1.0.15, §6.2), `409 capability_not_supported`, `409 integration_without_credentials`,
`409 field_data_outdated` (1.0.13, §12.4) y recién ahí el proveedor. El límite (§6.3) se
cuenta antes que todo eso, salvo el `404` de un vínculo, que no gasta cuota. Son lecturas: también listan un vínculo
inactivo y una integración inactiva que conserva sus credenciales. `provider-pos` sobre un vínculo con `store_ref`
vacía responde `200 []` sin llamar al proveedor (Q-446 a)): va después de `409 capability_not_supported` y antes de
mirar si la integración está desconectada, y también gasta cuota.

**`connection_test`** del alta, del reemplazo y de la reactivación de una desconectada es `{result, reason}` con el
`connection_status` y el `connection_reason` que la prueba dejó guardados: `result` es `connected` o
`connection_error` (un rechazo no guarda y es `400 connection_test_failed`).

**`Cache-Control: no-store` (Q-449 a)).** Lo llevan todas las respuestas que da la vista de `/api/integrations/` y de
`/api/integrations/{id}/…`, también los errores (`401`, `403`, `404` de la integración, `409`…). No lo llevan las que
Django da sin llegar a la vista (`404` de un id que no es UUID o de una subruta inexistente, `301` por la barra
final): no pueden traer el identificador. `webhook_route_key` va en "Regenerar" y en toda respuesta con
`Integration` (§6.5): la lista, el alta, el detalle, `PATCH`, `credentials/`, `deactivate/`, `reactivate/` y
`disconnect/`. La cabecera es de la ruta y no del rol: la recibe también quien solo lee el resumen. La pone la vista base
del módulo, así que `test-connection/`, `capabilities/` y `provider-stores/`, que no devuelven el identificador, también la
llevan.

Todas las `WRITE` documentan además `409 organization_suspended` y `503 organization_busy`; todas, `400
organization_required` y `404 organization_not_found` (SPEC-02).

### 6.2 Códigos nuevos (se agregan a `apps/common/api/problems.py::TITLES`)
| `code` | HTTP | `reason` (cerrado) | Cuándo |
|---|---|---|---|
| `connection_test_failed` | 400 | `auth_invalid`, `provider_validation`, `provider_rejected`, `provider_not_found` | alta, reemplazo o reactivación rechazados por la prueba (RN-INT-22) |
| `account_already_connected` | 409 | — | la cuenta está reservada por otra integración (RN-INT-19); cuerpo constante |
| `account_mismatch` | 409 | — | la prueba devolvió otra cuenta (RN-INT-19, Q-427, Q-430 a)) |
| `pending_charges` | 409 | — | desconectar con cobros `pending` (RN-INT-24) |
| `integration_without_credentials` | 409 | — | lista de Stores o POS del proveedor (`provider-stores`, `provider-pos`) sobre una integración desconectada |
| `resource_inactive` | 409 | `integration_inactive`, `branch_inactive` | crear un vínculo o una Caja sobre una integración no activa (inactiva o desconectada) o una `Branch` inactiva (Q-431 b)); nada creado, sin llamar al proveedor. Código nuevo porque ninguno existente encaja: `invalid_transition` es para el estado de la propia entidad y `branch_link_required` para el vínculo; sigue el patrón `code` + `reason` cerrado de `branch_link_required` |
| `branch_link_required` | 409 | `missing`, `inactive` | Caja sin vínculo activo (RN-INT-12) |
| `capability_not_supported` | 409 | — | modo `create`/`import` o lista sin `POS_MANAGEMENT` (si SPEC-03 lo agrega antes, se reutiliza) |
| `provider_rejected` | 409 | `auth_invalid`, `provider_validation`, `provider_rejected`, `provider_not_found`, `too_many_resources`, `pos_store_mismatch` | el proveedor rechazó una operación de vínculo, Caja o lista; `too_many_resources`: `list_stores`/`list_pos` superó el tope del adaptador; `pos_store_mismatch`: `ensure_pos` encontró el POS en otro Store (§3.6) |
| `field_data_outdated` | 409 | — | (1.0.13, Q-457 a)) una operación que arma el contexto del proveedor (prueba de conexión, reemplazo, reactivación con juego, listas del proveedor, alta de vínculo o de Caja en `create`/`import`) y los datos guardados no se pueden llevar a la versión actual del esquema (§12.4). Cuerpo constante: `detail` fijo que pide editar la configuración, sin valores, nombres de campos, sección, versiones ni `kind`; nada escrito, sin eventos, sin llamar al proveedor. Código nuevo porque ninguno encaja: `conflict` dice "otra escritura ganó" (el cliente reintenta) e `invalid_transition` es del estado de la entidad |
| `provider_not_registered` | 409 | — | (1.0.15, Q-422 a)) una operación de la API necesita el adaptador de una integración cuyo provider no está en el registry: probar la conexión, reemplazar las credenciales, reactivar con un juego nuevo, el `PATCH` con `configuration`, crear un vínculo o una Caja (todos los modos) y las listas del proveedor. Cuerpo constante: `detail` fijo, "El proveedor de esta integración ya no está disponible en el Hub: no se puede operar con ella.", que no nombra al provider; `TITLES`: "Proveedor no registrado". Nada escrito ni descifrado, sin eventos; log `integrations.provider_not_registered` (ERROR, §3.10). Sale de `selectors/catalog.py::registered_adapter` (`T-INT-64`), que cada operación llama donde antes buscaba el adaptador, así que los errores anteriores (`404`, `organization_suspended`, `invalid_transition`) siguen ganando. Código nuevo porque ninguno encaja: `provider_unavailable` es `503` y pide reintentar, y `capability_not_supported` diría que el proveedor no hace la operación |
| `provider_unavailable` | 503 | — | proveedor caído, 429 o resultado ambiguo (incluye los `reason` del motor `existence_ambiguous`, `connection_failed`, `response_unreadable` e `invalid_provider_response`, que no se exponen); nada local; con `Retry-After: 2` |
Reutilizados: `validation_error` (códigos por campo `unknown_field`, `read_only`, `required`, `taken`,
`not_available`, `invalid`, `too_large`),
`conflict`, `invalid_transition`, `forbidden`, `not_found`, `throttled`, los de organización. Reemplazar
credenciales, reactivar sin juego o con nombre ocupado son `validation_error` con el campo, no códigos nuevos.
**Sin repetir lo recibido (Q-443 a), RN-INT-04):** en las rutas que reciben credenciales (alta, reemplazo, reactivar),
`unknown_field` no nombra el campo desconocido: va en `non_field_errors`, o en el nombre de la sección si estaba dentro
de ella. Un `?status=` inválido en la lista responde `invalid` sin citar el valor. `deactivate/`, `disconnect/`, el
`PATCH`, los vínculos y las Cajas sí nombran la clave desconocida. **Orden** de los códigos en el alta de un vínculo o
una Caja: §4.6; en las listas del proveedor: §6.1. En el alta de vínculo y de Caja, `409 conflict` sirve para el
nombre o el par ya usados y para la referencia ya usada: se distinguen solo por el `detail` (no hay `reason`).

### 6.3 Tiempos y límite de la prueba (RNF-INT-08, Q-419 a))
- Presupuesto de toda request que llama al proveedor: timeout total del adaptador (MP: 5 s conexión + 15 s lectura,
  RNF-MP-01) + ≤ 1 s propio; p95 objetivo ≤ 2 s con el proveedor sano. El timeout del worker de gunicorn (SPEC-00)
  tiene que ser mayor que ese presupuesto: lo verifica la tarea de la prueba de conexión.
- Throttle `api/throttling.py::ConnectionTestThrottle` (`SimpleRateThrottle`, clave `organization_id:integration_id`,
  `settings.INTEGRATIONS_CONNECTION_TEST_RATE`, por defecto `6/min`, fail-open ante Redis caído como el de SPEC-00);
  `429 throttled` con `Retry-After`. Solo para la prueba a pedido.
- Throttle `ProviderLookupThrottle` (Q-444 a)), para `provider-stores` y `provider-pos`: misma clase de límite y misma
  clave por integración, con un contador propio que las dos rutas comparten (`provider-pos` cuenta en la integración de
  su vínculo). `settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE`, por defecto `30/min`; no gasta la cuota de la prueba.

### 6.4 Catálogo de auditoría (`IntegrationsAuditAction`, RNF-INT-03)
`integration.created`, `integration.updated` (`changed_fields`: nombres, nunca valores),
`integration.credentials_replaced` (`version`), `integration.deactivated`, `integration.reactivated`
(`with_new_credentials`), `integration.disconnected`, `integration.connection_status_changed` (`from_status`,
`to_status`, `reason`, `origin`, `operation`), `integration.webhook_key_regenerated` (sin valores),
`integration.credentials_reencrypted` (`count`, `from_key_ids`, `to_key_id`, `os_user`; actor operador, como los
comandos de SPEC-02, ADR-0003 §6), `integration.field_data_migrated` (1.0.10, §12.5: `provider_code`, `count`,
`from_versions`, `to_version`, `os_user`; por organización, actor operador; nunca valores ni nombres de campos),
`cash_register.created` (`origin`), `cash_register.updated` (`changed_fields`: nombres, nunca valores),
`cash_register.deactivated`,
`cash_register.reactivated`, `branch_link.created` (`store_origin`), `branch_link.deactivated`,
`branch_link.reactivated`, `transition.rejected` (`entity`, `entity_id`, `status`, `event`). Todos con
`integration_id` / `cash_register_id` / `branch_link_id` en `metadata` (`transition.rejected` también, además de
`entity`/`entity_id`). `integration.updated` y `cash_register.updated` se emiten solo si algo cambió: un valor igual al
guardado no cuenta. `integration.connection_status_changed` de una prueba a pedido lleva `origin=test` y
`operation=manual`, y no se emite si solo cambia el `reason`. Con `to_status=credentials_invalid`, el `reason` es
siempre `auth_invalid`, lo detecte una prueba o una operación real (1.0.15, H-4, §4.7). `AUDIT_TRIGGERS` + test de
completitud (AC-INT-23).

### 6.5 Representaciones
- **`Integration`** (todos los roles): `{id, name, provider_code, provider_display_name, environment, status,
  connection_status, capabilities[], provider_available, allowed_actions[]}` y, **solo** con
  `integration.read_detail` (owner/admin), `management: {connection_reason, connection_checked_at, account_id, account_unconfirmed,
  configuration{}, credentials: {public_fields{}, secret_fields: [{name, configured: true}], updated_at} | null,
  webhook_route_key, disconnect_blocked_reason: "pending_charges" | null, created_at, created_by_id,
  deactivated_at, disconnected_at}`. Para `operator`/`viewer` la clave `management` no existe (AC-INT-30). Un solo
  esquema OpenAPI con `management` opcional: los tipos del frontend lo reflejan. Con el proveedor fuera del registry
  (Q-422 a)) la integración se sigue viendo: `provider_display_name` cae a `provider_code`, `capabilities` es `[]` y
  `provider_available` es `false` (también con el flag apagado); `GET …/capabilities/` responde `200 {"capabilities": []}`.
  `disconnect_blocked_reason` se pregunta al puerto de cobros una vez por integración de la página, solo para armar
  `management`; una desconectada nunca está "bloqueada".
- **`allowed_actions` de `Integration`**: las acciones que la matriz deja pasar ahora (rol y suspensión, RN-INT-08,
  RN-INT-15) **y** que el estado admite (`decide_integration_event`): `integration.update` y
  `integration.regenerate_webhook_key` en todo estado; `replace_credentials`, `test_connection` y `disconnect` en
  activa o inactiva; `deactivate` en activa; `reactivate` en inactiva o desconectada (esta última con juego nuevo, que
  pide la ruta). `disconnect` se ofrece aunque haya cobros pendientes: la UI lo deshabilita con
  `disconnect_blocked_reason` y la ruta decide bajo su lock. Con el proveedor fuera del registry se siguen ofreciendo
  (Q-422 a)): las que necesitan el adaptador responden `409 provider_not_registered` (§6.2) y el resto funciona.
  Para operator y viewer, ninguna.
- **`BranchLink`**: `{id, branch_id, integration_id, store_ref, store_origin, data{}, is_active, deactivated_at,
  created_at, allowed_actions[]}` (todos los roles: no son credenciales). `allowed_actions`: `branch_link.deactivate`
  si está activo o `branch_link.reactivate` si está inactivo, filtradas por la matriz.
- **`CashRegister`**: `{id, branch_id, integration_id, name, provider_ref, origin, is_active, is_usable,
  deactivated_at, created_at, allowed_actions[]}`; `is_usable` lo calcula el backend con RN-INT-26 (la UI no decide):
  es `get_usable_cash_register` con la integración de la Caja (§3.7) y no mira credenciales, cuenta ni proveedor.
  `allowed_actions`: `cash_register.update` en los dos estados más `cash_register.deactivate` (activa) o
  `cash_register.reactivate` (inactiva), filtradas por la matriz.
- `allowed_actions` nombra solo lo que cambia el recurso: `integration.provider_lookup` (`provider-stores`,
  `provider-pos`, un `READ`) no está en el de la integración ni en el del vínculo; quien puede crear un vínculo o una
  Caja puede leer las listas.
- Versión del contrato: cada tarea que agrega o cambia rutas regenera `openapi.yaml` y sube `API_VERSION` menor
  (ADR-0005); la primera parte de 0.19.0.

## 7. Seguridad y privacidad
- **Autorización**: `ActionSpec` por acción (deny-by-default), bloque `management` por acción y no por rol suelto;
  operador de plataforma sin membership → `404 organization_not_found` (RN-TEN-20).
- **Aislamiento**: `TenantModel` + `for_tenant(ctx)`; FK compuestas; AAD por organización; suite cross-tenant para
  cada ruta (AC-INT-10/12/20/24); única lectura global por igualdad de una fila (`webhook_routing.py`).
- **Secretos** (`C-06`): cifrado ADR-0003; la API nunca devuelve un valor secreto ni parte de él; los mensajes de
  validación son fijos y nombran el campo, nunca el valor (también para campos no secretos, para no tener dos
  reglas), salvo el campo desconocido en las rutas que reciben credenciales, que tampoco se nombra
  (§6.2, Q-443 a)); `CredentialSet`, `Keyring`, `Sealed` e `IntegrationContext` sin `repr` con datos; excepciones del módulo
  sin el valor; los serializers declaran `credentials` `write_only`; el `FakeAdapter` y los fixtures usan valores
  sintéticos (`fake-secret-…`), nunca los de `context/09` ni `context/10`. Al cerrar una sesión de proveedor no
  queda ninguna referencia al contexto.
- **Validación de entrada** (spec §12): por sección, a lo sumo 32 campos; cada texto ≤ `max_length` del esquema y
  nunca más de 2048 caracteres; el `pattern` del adaptador se aplica con `fullmatch` después del corte de largo;
  cuerpo total de credenciales + configuración + datos ≤ 16 KiB (`400 validation_error`, `too_large`); UUID en rutas con convertidor `uuid`; `name` ≤ 120.
- **Identificador de webhooks**: 256 bits aleatorios (`secrets`), único, solo en el detalle de owner/admin, nunca en
  logs ni en eventos; regenerarlo invalida el anterior en la misma transacción (ADR-0003 §8).
- **Privacidad** (`C-10`): sin PII de pagadores; `account_id` no secreto, solo owner/admin; la ubicación del vínculo
  es del comercio, no de personas.
- **Proveedor**: ninguna llamada dentro de una transacción ni con un lock tomado; timeouts del motor; el cuerpo
  crudo del proveedor nunca llega a la respuesta (solo `reason`).

## 8. Tecnologías y dependencias
- **Sin dependencias nuevas.** `cryptography==50.0.2` (ya fijada, ADR-0003), Django 5.2 (constraints condicionales y
  por expresión, `select_for_update(no_key=True)`), DRF 3.18 (`SimpleRateThrottle`), structlog, `secrets`/`hashlib`
  de la stdlib. Frontend: lo de SPEC-00 (Next.js, MUI, Tailwind, TanStack Query, react-hook-form + zod,
  `openapi-fetch`).
- Descartados: librerías de campos cifrados, `pgcrypto`, KMS/Vault por ahora, PyNaCl (ADR-0003); `django-polymorphic`
  o tablas por provider (el esquema del adaptador alcanza, `C-09`).

## 9. Estrategia de pruebas
| Nivel | Qué cubre | AC |
|---|---|---|
| Unitarias (dominio) | Matriz literal; `decide_save`/`decide_manual_test` (tabla §4.2 completa); máquinas de estado (integración, vínculo, Caja) con cada inválida; `validate_section` (requerido, tipo, `pattern`, largo, desconocido, mensajes sin valores); `normalize_name`; claves externas estables; cifrado: ida y vuelta, AAD de otra organización/integración/`key_id` falla, nonce distinto por cifrado, `key_id` desconocido, límite de tamaño; llavero: parseo y errores | AC-INT-05, 13, 25, 28, 31, 36, 37, 42 (decisión), 44 (cifrado) |
| Servicio/integración (BD real) | Alta/reemplazo/reactivación con `FakeAdapter`; constraints (nombre, cuenta, vínculo, Caja, FK compuestas por SQL directo); concurrencia con hilos + `transaction=True`: reemplazo vs resolución (J1 o J2 completo), dos reemplazos, desconectar vs `lock_integration_for_new_charge`, dos altas con la misma cuenta; `provider_session` con `ProviderAuthError` (una sola llamada, estado, evento, versión vieja no pisa); resolución con `ctx` de otra org; tarea de sistema con org suspendida; selectors de "utilizable"; re-cifrado K1→K2 y retiro de K1; búsqueda por `webhook_route_key` | AC-INT-45 (cuenta sin confirmar: selector y lock de cobro nuevo; **concurrencia**: hilo 1 toma `lock_integration_for_new_charge` con J1 y confirma, hilo 2 reemplaza por J2 con `UNREACHABLE`, hilo 1 abre `provider_session(..., new_charge=lock)` → `IntegrationNotUsable` y el `FakeAdapter` no registra ninguna llamada; y `create_charge` sin `new_charge` → `TypeError`), AC-INT-46 (actividad re-chequeada bajo lock frente a una desactivación concurrente), 04, 08, 09, 16, 17, 18, 19, 29, 32, 33, 36–38, 40, 42, 43, 44 |
| API | Cada AC con `test_AC_INT_NN_*`; representación por rol (sin `management` para operator/viewer); códigos §6.2; throttle; `405` en `DELETE`; prueba dentro del presupuesto con un fake que no responde | AC-INT-45 (`409` de la prueba con estado persistido), AC-INT-46 (`409 resource_inactive`, sin llamadas al `FakeAdapter`), 01–03, 05–07, 10, 11, 13–15, 17, 21, 25–31, 33–35, 39, 41 |
| Seguridad (`tests/security/`) | Valor secreto sintético conocido: crear, reemplazar, probar con `AUTH_INVALID`, resolver, desconectar → no aparece en logs capturados (structlog), cuerpos de respuesta y de error, eventos del `RecordingSink`, `repr`/`str` de modelos, DTOs y excepciones; fila de la BD sin el valor en claro | AC-INT-07, 08 |
| Contrato (adaptadores) | Es de SPEC-03/05 (AC-ENG-09…12, AC-ENG-37); acá solo se usa el `FakeAdapter` | (AC-INT-14 se apoya en AC-ENG-11) |
| Versión del esquema (1.0.10, §12.7) | Dominio: `current_section` con el adaptador de prueba en la versión 3 (cadena, cada `kind` de falla, secretos fuera de la migración, campo que pasa a secreto, secreto exigido ausente). Servicio/API: resolución y detalle migrados sin escribir; cada escritura con la versión actual; falla cerrada con detalle filtrado y recuperación por edición; comando (`--check`, `--dry-run`, idempotencia, concurrencia con un `PATCH` por hilos, auditoría por organización, operador fuera de la lista) | AC-INT-47, 48, 49, 50 |
| Proveedor fuera del registry (1.0.15, Q-422 a)) | Las ocho operaciones que buscan el adaptador responden `409 provider_not_registered` (cuerpo fijo, nada escrito, log ERROR) y las que no lo necesitan siguen funcionando (`backend/tests/integrations/api/test_provider_not_registered_integrations.py` y `test_provider_not_registered_links.py`, `T-INT-64`); el texto de cada pantalla (`T-INT-66`) | AC-INT-51 |
| Aislamiento entre organizaciones | `backend/tests/cross_tenant/cases/integrations.py`: un caso por (ruta, método) de §6.1; objetos de B por ID → `404` y snapshot sin cambios; listados sin B; suspendida → `409` en toda `WRITE`; superusuario sin membership → `404` idéntico | AC-INT-02, 10, 12, 20, 24 |
| Arquitectura | Test existente (C-09, `TenantModel`, `unscoped`, SQL crudo) con las entradas nuevas de §10; test de rutas sin OAuth | AC-INT-22, 24 |
| Auditoría | `AUDIT_TRIGGERS` parametrizado sobre `IntegrationsAuditAction` | AC-INT-23 |
| Frontend (vitest + Testing Library) | `schema-to-zod`; `SchemaFields` (secreto `password`, sin valor inicial); alta con cada resultado; detalle sin secretos; operador sin sección; `WebhookKeyPanel`; diálogos de vínculo y Caja según capacidades; la mutación no deja el secreto en el `MutationCache` | soporte de §14 de la spec |
| E2E / manual | Humo HTTP con `FakeAdapter` en dev: alta → prueba → vínculo → Caja → desconectar. Manual (paso 6 de SDD): pantallas de §14 y, cuando exista SPEC-05, contra el sandbox de MP | AC-INT-01, 33, 35 (UI) |

Cobertura de los 51 AC (46 + AC-INT-47 a 50 de la 1.0.10 + AC-INT-51 de la 1.0.15): todos tienen al menos un nivel
arriba; `verification.md` los lista uno por uno.

## 10. Migración y despliegue
- **Orden**: diseño y tareas del motor (SPEC-03: registry, `FieldSpec`, `FakeAdapter`) → `integrations` 0001–0004 →
  servicios y API → frontend. 06 usa los selectors y el puerto después.
- **Configuración nueva**: `INTEGRATIONS_CREDENTIAL_KEYS`, `INTEGRATIONS_CREDENTIAL_ACTIVE_KEY` (ADR-0003),
  `INTEGRATIONS_CONNECTION_TEST_RATE`, `INTEGRATIONS_PROVIDER_LOOKUP_RATE` (Q-444 a)). `INTEGRATIONS_PENDING_CHARGES_PORT` es una ruta fija en `config/settings/base.py`
  (como los `IDENTITY_*_PORT`) y **no** se lee del entorno: un despliegue no puede volver a `NoChargesModule` y borrar
  credenciales con cobros `pending` (decisión del dueño del 2026-12-03, PR #185). `env.example` lleva los **nombres** con
  valor vacío y la instrucción `manage.py integrations_generate_key`; `config.settings.test` trae un llavero
  sintético fijo; `infra/docker-compose.ci.yml` (smoke del job `build`) le pasa uno sintético al backend. Ningún
  valor real en el repo.
- **Flags**: `INTEGRATIONS_PROVIDER_<CODE>` apagado por defecto (RNF-INT-07); `INTEGRATIONS_PROVIDER_FAKE` solo
  dev/test. El cifrado y el aislamiento no van detrás de un flag.
- **Entradas nuevas del test de arquitectura** (`tests/architecture/allowlists.py`, cada una con motivo y `count`):
  `TENANT_QUERY_ALLOWLIST` para `apps/integrations/selectors/locks.py` (`connection.cursor`, `FOR KEY SHARE`);
  `MODEL_SCOPES["integrations.Integration"] = {"by_webhook_route_key"}` + `RESTRICTED_SCOPES` y su entrada para
  `selectors/webhook_routing.py`; `UNSCOPED_ALLOWLIST` y `system_context` para `services/reencrypt.py`
  (`PLATFORM_COMMAND`) y, desde la 1.0.10, para `services/migrate_field_data.py` (misma forma, §12.5).
- **Versión de un adaptador con esquema nuevo (1.0.10, §12.6):** desplegar (las lecturas ya migran en memoria) →
  confirmar → `integrations_migrate_field_data --check` → corrida sin `--check` → `--check` en cero.
- **Gate de producción**: llavero de producción cargado y guardado aparte del backup de la base (ADR-0003); sink de
  auditoría transaccional (SPEC-10), mismo gate que SPEC-02 §10.
- **Rollback**: redeploy del tag anterior; las migraciones bajan a `zero` (tablas nuevas). Rotación de clave: ver
  ADR-0003 §5 (mientras la clave vieja siga en el llavero, nada queda ilegible).

## 11. Riesgos técnicos y decisiones

### 11.1 Decisiones y riesgos
| Riesgo / decisión | Mitigación / ADR |
|---|---|
| Cifrado, clave maestra, rotación sin downtime | ADR-0003 (*Aceptado*) |
| SPEC-03 en *Draft*: su diseño puede no calzar con §3.6 | Cerrado (2026-12-04): 03 `design.md §3.12` confirmó §3.6 pieza por pieza y las filas Δ se aplicaron acá con historial (spec 1.0.2, Q-433 a)); tareas de 04 después de las de 03 |
| Unicidad de cuenta entre organizaciones bajo RLS | Índice único (§5.2): no depende de políticas ni de consultas globales |
| Prueba con el proveedor lento mientras hay lock | Nunca hay lock ni transacción durante la llamada; control de `version` al aplicar (§4.3, §4.4) |
| Desconectar frente a un cobro nuevo | `FOR UPDATE` vs `FOR KEY SHARE` sobre la fila de la integración (§4.5); test de concurrencia |
| SQL crudo para `FOR KEY SHARE` (Django no lo expone) | Un único helper en `selectors/locks.py`, en la lista blanca con `count=1` |
| POS/Store duplicado por doble clic o timeout | Claves estables + "crear si no existe" del adaptador (§4.6) |
| Recurso creado en el proveedor y alta local fallida | Se reusa al reintentar (clave estable); queda log del fallo; sin borrado en el proveedor (no está en el contrato) |
| `account_id` inmutable sin trigger | Servicio + test; un trigger `BEFORE UPDATE` en `RunSQL` se descarta por costo de revisión frente a un solo camino de escritura (`services/writes.py`) |
| Secreto en el `MutationCache` del navegador | `gcTime: 0` + `reset()` (§3.9); test de frontend |
| El identificador de webhooks en claro | No autentica (la firma sí, `C-07`); 256 bits; sin logs; regenerable (ADR-0003 §8) |
| Fuga por logs con nombres de campo del esquema | Nunca se loguean valores ni nombres de campos; reglas de §3.10 |
| Datos guardados con un esquema viejo (Q-452 a)) | §12 y ADR-0015 (*Aceptado*): versión por tabla, pasos puros del adaptador, lectura migrada sin escribir, comando con `--check`; falla cerrada sin pérdida |
| `context/07 §3` muestra la ruta `(dashboard)/integraciones/` | El código de SPEC-02 usa `/configuracion/*` y `context/07 §5.3` ubica "Integraciones" en Configuración: se usa `/configuracion/integraciones` (cambio pendiente en `context/07`, §11.3) |

### 11.2 Supuestos por preguntas abiertas
| Q | Supuesto | Si se decide otra cosa |
|---|---|---|
| Q-413 | a): nombre de Caja único sin mayúsculas entre activas por `Branch` + integración; `provider_ref` única por integración; sin borrado; desactivar `Branch` o integración no cambia la Caja | b): un paso más en `deactivate_branch` (SPEC-02) o un listener; cambia la constraint si cambia la unicidad |
| Q-414 | a): `environment` inmutable (PATCH → `read_only`) | b): permitir PATCH con `PendingChargesPort` = sin cobros; sin migración |
| Q-416 | a): sin tabla `providers` | b)/c): una migración nueva y un comando de sincronización |
| Q-417 | a): la prueba es `WRITE` (rechazada con la org suspendida) | b): `ActionKind.READ` y la prueba no escribe estado con la org suspendida |
| Q-419 | a): solo se auditan los cambios de estado; todas las pruebas, a log; `6/min` por integración | b): emitir un evento por prueba y quitar el throttle |

**Decidida por el dueño (2026-12-26), antes de su validación manual de 04 (H-3), ya no es supuesto:**
| Q | Decisión | Dónde |
|---|---|---|
| Q-422 | a): un provider fuera del registry o con el flag apagado no es utilizable para cobros nuevos (`provider_unavailable`) y la integración se sigue viendo; con el flag apagado el adaptador sigue registrado y sus `pending` se procesan; sin adaptador registrado, toda operación que lo necesita falla con error tipado y log de error: por HTTP, `409 provider_not_registered` (§6.2) con `integrations.provider_not_registered`; en `resolve_context`, `context_resolved` en ERROR | §3.9, §3.10, §6.1, §6.2, §6.5, §9, `T-INT-64`, `T-INT-66` |

**Decididas por el dueño (2026-12-23), surgidas del diseño de Q-452 a):**
| Q | Decisión | Dónde |
|---|---|---|
| Q-453 | a): los datos del vínculo (`BranchLink.data`) siguen el mismo mecanismo | §12.8, `T-INT-61` |
| Q-454 | a): sin pasos de vuelta; un proceso cuyo adaptador es más viejo que la versión guardada falla cerrado sobre esa fila (`newer_than_adapter`) | §12.4, §12.6, ADR-0015 D.1 |
| Q-455 | a): una versión no puede exigir un dato obligatorio que no se derive de lo guardado; el autor lo declara opcional (la suite de contrato falla con su muestra, AC-ENG-37); si igual pasa, es `invalid_result` | §12.1, §12.4 |
| Q-456 | a): la falla de migración no cambia el estado ni audita; la resolución falla con `FieldDataOutdated` (como `cipher_key_missing`), el detalle muestra los campos declarados no secretos y editar o reemplazar recupera | §12.4 |
| Q-457 | a) (decidida el 2026-12-24, H-16): por HTTP, esa falla es `409 field_data_outdated` con un texto fijo que pide editar la configuración, no `500`; el resto de Q-456 a) no cambia | §6.1, §6.2, §3.9, §12.4 ("Respuesta por HTTP"), `T-INT-62`, `T-INT-63` |

Decididas por el dueño el 2026-11-27 (revisión del PR #158), ya no son supuestos:
| Q | Decisión | Dónde |
|---|---|---|
| Q-430 | a): tras un reemplazo o una reactivación guardados con `UNREACHABLE`/`ProviderUnknown` sobre una cuenta conocida, la integración no admite cobros nuevos hasta que una prueba exitosa confirme la misma cuenta | columna `account_unconfirmed` + `integration_unconfirmed_coherent` (§5, migración 0001), filas de §4.2, `get_usable_integration` y `lock_integration_for_new_charge` (§3.7, §4.5) |
| Q-431 | **b)** (reconfirmada por el dueño tras corregir la descripción de las opciones): vínculos y Cajas solo se crean sobre una integración activa y una `Branch` activa; si no, se rechazan sin crear nada | §4.6 (chequeo y re-chequeo bajo lock), §6.2 `resource_inactive`, AC-INT-46 |
| Q-432 | a): la referencia de Store informada es única por integración | `branch_link_unique_store_ref` (§5) |

### 11.3 Cambios pendientes fuera de esta spec (no editados acá)
- **`context/07`**: §3 (ruta `/configuracion/integraciones` en vez de `(dashboard)/integraciones/`); §5.2 (catálogo de
  estados de Q-406: `conectada` / `error de conexión` / `credenciales inválidas` / `sin verificar`); §5.3 fila
  "Sucursales y cajas" (las cajas son de `04`, Q-220 decidida).
- **SPEC-06**: la Caja del cobro pasa de `pos_ref?` a FK compuesta a `integrations_cashregister (organization_id, id)`;
  implementa `PendingChargesPort`; usa `get_usable_*`, `lock_integration_for_new_charge` y `provider_session`.
  Para **crear** la orden en el proveedor tiene que pasar el `NewChargeLock` que le devolvió el lock
  (`provider_session(..., operation="create_charge", new_charge=lock)`, §4.5); si la sesión lanza
  `IntegrationNotUsable` (el juego cambió o la cuenta quedó sin confirmar entre el `pending` y la llamada), no hubo
  llamada al proveedor y SPEC-06 decide qué hace con ese `pending`. La igualdad de juego falla cerrado: también rechaza si en el medio
  hubo un reemplazo confirmado con la misma cuenta, así que SPEC-06 debería tratar
  `IntegrationNotUsable(reason="credentials_changed")` como reintentable (volver a tomar el lock y releer "utilizable")
  y no como un fallo definitivo del cobro; los demás `reason` (`account_unconfirmed`, `credentials_invalid`, `inactive`, …) no se reintentan. Las operaciones
  sobre cobros existentes (consultar, cancelar, devolver, webhooks, poller) no pasan `new_charge` (RN-INT-15).
- **SPEC-07**: ruta de webhooks con `webhook_route_key` y su `Q-xxx` de ruta (tablero §1); usa
  `find_by_webhook_route_key` y `resolve_integration_context`.
- ~~**SPEC-03**: confirmar §3.6 en su diseño (`FieldSpec`, firmas de `ensure_*`/`list_*`, `reason` estables).~~
  Hecho (2026-12-04): 03 `design.md §3.12`; aplicado en §3.2, §3.6, §3.9, §4.6, §4.8 y §6.2 (spec 1.0.2).
- Ninguna spec *Approved* (00/01/02) necesita cambios: `Branch` no cambia y la pantalla de sucursales solo gana un
  enlace (tarea de frontend).

### 11.4 Orden preliminar de tareas (para `task-planner`; cada una ≤ ~300 líneas de diff)
1. Modelos `Integration` + `CredentialSet`, migraciones 0001–0002 (FK compuesta), constraints (AC-INT-08 base).
2. `keyring.py` + `domain/credential_cipher.py` + checks + `integrations_generate_key` (AC-INT-44 parte cifrado).
3. `domain/permissions.py`, `audit_events.py`, `lifecycle.py`, `connection.py`, `field_validation.py` + tests.
4. Catálogo `GET /api/integration-providers/` + flags (AC-INT-26, 27).
5. Alta (AC-INT-01–05, 28, 29, 31 alta).
6. Listado/detalle por rol + capacidades (AC-INT-06, 15, 30).
7. Reemplazo + PATCH (AC-INT-09, 31, 37, 45 parte reemplazo).
8. Prueba a pedido + throttle (AC-INT-13, 14, 36, 45 parte prueba).
9. Ciclo de vida: desactivar/reactivar/desconectar + `PendingChargesPort` (AC-INT-25, 33, 38, 42).
10. Resolución + `provider_session` + `auth_failure` (AC-INT-16, 32).
11. Selectors de "utilizable" + `lock_integration_for_new_charge` (AC-INT-18).
12. Identificador de webhooks (AC-INT-41).
13. `BranchLink` + migración 0003 + servicios/API + `list_stores` (AC-INT-34, 39, 43, 46 parte vínculo).
14. `CashRegister` + migración 0004 + servicios/API + `list_pos` (AC-INT-19, 20, 21, 35, 40, 46 parte Caja).
15. Re-cifrado (AC-INT-44).
16. Suite de secretos + suspendida + cross-tenant + auditoría + rutas OAuth (AC-INT-07, 10, 12, 17, 22–24).
17. Frontend: Integraciones (lista, alta, detalle, credenciales, ciclo de vida, webhooks).
18. Frontend: detalle de sucursal con vínculos y Cajas; tarjetas de Inicio.

## 12. Datos guardados y versión del esquema (1.0.10; Q-452 a), RN-INT-28, RF-INT-16; ADR-0015)
Problema: una versión nueva de un adaptador puede quitar o renombrar un campo, volverlo obligatorio o cambiarle el
tipo, y hoy nada dice con qué esquema se guardó `configuration` ni `public_fields` (H-11). Decisión del dueño: quien
cambia el esquema entrega la migración. Este apartado fija el cómo, con el mínimo de piezas: ningún módulo nuevo fuera
de los que ya hay por capa, ninguna interfaz sin un segundo uso (ADR-0011). El caso real que lo justifica es SPEC-05; los
tests usan un **adaptador de prueba en la versión 3** (`backend/tests/fakes/field_migrations.py`, `T-ENG-37`), y el
`FakeAdapter` sigue fijo en la versión 1.

### 12.1 Contrato del motor que se consume (SPEC-03 1.0.10, RF-ENG-06, AC-ENG-37)
```python
# engine/fields.py
class FieldSchema:            # suma, con valor por defecto (RN-ENG-21)
    version: int = 1          # 1…32767; si no, EngineConfigurationError
# engine/field_migrations.py (puro: sin Django, sin red, sin log)
StoredValue = str | int | bool | None          # un decimal guardado viaja como su texto (C-02)
FieldMigration = Callable[[FieldSection, Mapping[str, StoredValue]], Mapping[str, StoredValue]]
class FieldMigrationError(Exception):           # fuera de la taxonomía de IntegrationError
    section: FieldSection; from_version: int; to_version: int
    kind: Literal["step_failed", "invalid_result", "newer_than_adapter"]   # str()/repr() sin valores
def migrate_fields(adapter_cls, section, values, *, from_version: int) -> dict[str, StoredValue]
# engine/adapter_core.py
field_migrations: ClassVar[Mapping[int, FieldMigration]] = MappingProxyType({})   # n -> paso de n a n+1
```
- El registry rechaza al iniciar (como AC-ENG-15): `field_migrations` que no es un `Mapping`; claves distintas de
  exactamente `1 … version-1`; un valor que no es invocable. Con `version=1`, el mapa tiene que estar vacío.
- `migrate_fields`: `from_version == version` → copia; `from_version > version` → `newer_than_adapter`; si no, aplica
  los pasos `from_version … version-1` en orden. Cada paso recibe un `MappingProxyType` de una copia (no puede mutar lo
  leído); si lanza cualquier `Exception` → `step_failed`, que se lanza **fuera** del bloque `except` (se captura, se
  anota el `kind` y se sale del `except` antes del `raise`, como `ambiguous_after_write` en T-ENG-34): así no queda
  `__context__` ni `__cause__` con la excepción del paso, cuyo mensaje puede llevar valores (`from None` solo lo
  oculta del traceback, `C-06`); si devuelve
  algo que no es un `Mapping` de nombres válidos (`^[a-z][a-z0-9_]{0,63}$`) a `StoredValue` (un `float` o un `Decimal`
  no lo son) → `invalid_result`.
- Un paso solo ve valores **no secretos**: `configuration`, `public_fields` o (Q-453 a)) `BranchLink.data`. Los
  secretos cifrados no pasan por ninguna migración; un secreto nuevo o renombrado no se migra (Q-455 a)).
- Un paso **no loguea**: es una regla de contrato (SPEC-03 `design.md §3.6`), y la suite de contrato falla si al correr
  la muestra un paso emite un registro de log (`T-ENG-38`).
- `current_section` traduce `FieldMigrationError` a `FieldDataOutdated` con la misma regla: fuera del `except`, sin
  encadenar.

### 12.2 Datos: la versión por tabla (migración 0005)
| Tabla | Columna nueva | Constraint | Qué versiona |
|---|---|---|---|
| `integrations_integration` | `field_schema_version smallint NOT NULL`, `db_default=1` | `integration_field_schema_version_positive` (`>= 1`) | `configuration` |
| `integrations_credentialset` | `field_schema_version smallint NOT NULL`, `db_default=1` | `credentialset_field_schema_version_positive` (`>= 1`) | `public_fields` |
| `integrations_branchlink` (Q-453 a), `0006`) | igual | `branch_link_field_schema_version_positive` | `data` |

- **Por qué por tabla y no una sola columna:** editar la configuración no toca las credenciales y reemplazar las
  credenciales no toca la configuración; con una sola versión, cada escritura tendría que reescribir las dos secciones y
  un paso roto en una bloquearía la otra.
- **Default seguro:** `db_default=1` (no solo `default`): hasta este código, todos los adaptadores están en la versión
  1, y un proceso viejo que inserta durante el despliegue escribe datos de la versión 1. `ADD COLUMN … DEFAULT 1 NOT
  NULL` es solo metadatos en PostgreSQL 17 (sin reescribir la tabla).
- **Reversible (`C-17`):** `AddField` + `AddConstraint` se deshacen solos. Como última operación de la ida va un
  `RunSQL(sql=RunSQL.noop, reverse_sql=<guarda>)`, que por eso corre primero en la vuelta: un bloque `DO` que lanza un
  error con un texto fijo si alguna fila de las dos tablas tiene `field_schema_version > 1`. Bajar la columna con datos
  de una versión mayor haría que el código anterior los lea como de la versión 1. Con todo en 1 (siempre en CI), la
  vuelta pasa. SQL crudo en una migración, como las FK compuestas de §5.1.
- **Nota (RLS, Q-215):** la guarda es un `SELECT` del rol de la migración; hoy no hay RLS y ve todas las filas. Cuando
  Q-215 active RLS sobre estas tablas, la guarda no vería las filas ocultas por la política y dejaría pasar la vuelta:
  va a necesitar un bypass (rol con `BYPASSRLS` o `SET row_security = off` con un rol que lo permita). Vale lo mismo
  para la guarda de `0006`. No se hace nada ahora.
- Índices: ninguno nuevo. El comando filtra por `provider_code` y versión dentro de una organización; el índice
  `(organization_id, status, name)` y la `UNIQUE (integration_id)` del juego alcanzan para el volumen de §3 de
  `clarifications.md` (pocas integraciones por organización).

### 12.3 Flujo: leer en memoria, escribir con la versión actual
**Pieza pura** (`domain/field_data.py`, ~120 líneas):
```python
class FieldDataOutdated(Exception):   # section, from_version, to_version, kind; sin valores ni nombres de campo
def current_section(adapter_cls, section, values, *, stored_version: int,
                    secret_names: frozenset[str] = frozenset()) -> dict[str, StoredValue]
def declared_only(adapter_cls, section, values) -> dict[str, StoredValue]
```
`current_section`: (1) `migrate_fields` (su `FieldMigrationError` pasa a `FieldDataOutdated` con el mismo `kind`); (2)
si el resultado trae un nombre que el esquema actual declara **secreto** → `invalid_result` (un valor en claro que
ahora sería secreto no se muestra ni se usa); (3) `validate_section` (`domain/field_validation.py`) con los `FieldSpec`
**no secretos** de la sección: requerido, tipo, `pattern`, largo, `choices`, desconocido, límites → cualquier error es
`invalid_result`; (4) en `credentials`, cada campo secreto **obligatorio** del esquema actual tiene que estar en
`secret_names` (los `secret_field_names` del juego, en claro: no se descifra nada) → si no, `invalid_result`; (5)
devuelve los valores en forma guardable (`writes.storable`: un `Decimal` como texto). `validate_fields` del adaptador
no corre al leer: es para reglas que cruzan campos del formulario y puede necesitar los secretos. Se valida también
cuando `stored_version` ya es la actual: un esquema cambiado **sin** subir la versión se detecta acá y falla cerrado.
`declared_only`: lo guardado, filtrado a los nombres que el esquema actual declara no secretos (sin validar); es el
respaldo del detalle cuando `current_section` falla.

**Lecturas (nunca escriben):**
| Dónde | Qué cambia | Con falla |
|---|---|---|
| `services/resolve_context.py::open_stored` | después de `get_registry().get` y **antes** de `_open` (no se descifra nada si falla): `configuration` y `public_fields` por `current_section`; `Credentials` = públicos migrados + **solo los secretos que el esquema actual declara** (un secreto guardado que el esquema actual ya no declara se descarta después de descifrar y no llega al adaptador); `_configuration` (decimales a `Decimal`) sobre lo migrado | log `integrations.field_data_outdated` (ERROR, `operation=resolve`) + `context_resolved` `result=field_data_outdated` (ERROR); relanza `FieldDataOutdated` (las operaciones de la API la responden como `409 field_data_outdated`, §12.4, 1.0.13) |
| `api/representation.py` (`management.configuration`, `management.credentials.public_fields`) | `current_section` por sección, con el adaptador del registry | `declared_only` + log `field_data_outdated` (ERROR, `operation=read_detail`); `200` igual |
| `services/update_integration.py` (`PATCH` con `configuration`) | "cambió" se compara contra la vista migrada (`current_section`); **si la migración falla, todo `PATCH` válido con `configuration` cuenta como cambio** (1.0.11): se escribe aunque el body coincida con lo guardado, con `changed_fields` que incluye `configuration` e `integration.updated` como cualquier edición. Se escribe `configuration` **y** `field_schema_version` actual | sin falla propia: la sección entera se reemplaza por una validada (recupera la integración, AC-INT-49) |

Con el proveedor fuera del registry (Q-422 a)) no hay esquema: el detalle muestra lo guardado como hoy y la resolución
ya falla con `ProviderNotRegistered` antes de este paso.

**Escrituras (guardan la versión actual del adaptador):** `services/create_integration.py` (la integración y el juego),
`update_integration.py` (configuración), `replace_credentials.py` y `integration_lifecycle.py::reactivate` con juego
nuevo (el juego). El juego lo arma `writes.sealed_set_fields`, que suma el parámetro `schema_version` y devuelve
`field_schema_version` junto con `public_fields`: un solo lugar para las tres escrituras del juego. Un `PATCH` solo de
nombre no toca datos ni versiones; un `PATCH` cuya configuración es igual a la vista migrada no escribe nada ni emite
`integration.updated` (AC-INT-48).

**Concurrencia:** cada sección y su versión cambian en la misma `UPDATE`; una lectura sin lock ve el par viejo o el
nuevo, nunca mezclado. El comando toma los locks en el mismo orden que el reemplazo (integración y después juego).

### 12.4 Errores y logs (falla cerrada, Q-456 a))
| `kind` | Cuándo | Efecto |
|---|---|---|
| `step_failed` | un paso lanza | ninguna escritura; la resolución falla; el detalle cae a `declared_only` |
| `invalid_result` | el resultado no es un mapa de valores guardables, o no valida contra el esquema actual, o trae un campo ahora secreto, o falta un secreto obligatorio | igual |
| `newer_than_adapter` | la versión guardada es mayor que la del adaptador (despliegue gradual, vuelta atrás, Q-454 a)) | igual |

- **Sin cambio de estado ni auditoría:** no es culpa del proveedor ni de la persona (como `cipher_key_missing`,
  ADR-0003 §5); `connection_status` no cambia y no hay evento. Se ve en el log de error y en `--check`.
- **Sin pérdida:** nada se escribe al fallar; lo guardado queda como estaba y se puede migrar con un paso corregido.
- **Sin secretos:** los pasos nunca reciben secretos; `FieldDataOutdated` y `FieldMigrationError` llevan sección,
  versiones y `kind`, nunca valores ni nombres de campos; el log tampoco (regla de §3.10).
- **Hacia SPEC-06/07:** `provider_session` deja pasar `FieldDataOutdated` como deja pasar `CredentialKeyUnavailable`:
  la operación falla antes de llamar al proveedor. El selector "utilizable" no la mira (no lee datos del esquema); para
  un cobro nuevo, la sesión falla antes de crear nada en el proveedor y SPEC-06 la trata como un error interno, no como
  un rechazo del proveedor (agregar a §11.3 al redactar SPEC-06).
- **Recuperación:** editar la configuración completa o reemplazar las credenciales escribe una sección validada contra
  el esquema actual, con la versión actual (AC-INT-49).

**Respuesta por HTTP (1.0.13, Q-457 a), H-16).** Hasta la 1.0.12, `FieldDataOutdated` llegaba sin traducir a la vista y
el manejador de SPEC-00 respondía `500 internal_error`. Desde la 1.0.13, cada operación de la API que arma el contexto
del proveedor la responde como **`409 field_data_outdated`** (`application/problem+json`, §6.2). Lista verificada en el
código (`resolve_integration_context`, `provider_session` → `open_stored`, `migrated_configuration`):

| Operación (ruta) | Servicio y punto donde salta | Errores que van antes (en este orden) |
|---|---|---|
| Probar conexión (`POST /api/integrations/{id}/test-connection/`) | `services/test_connection.py::_context` → `resolve_integration_context` | permiso (`403`) y `409 organization_suspended` de la vista, throttle (`429`), `404`, `409 invalid_transition` (desconectada, también la que se desconecta entre las dos lecturas), `ProviderNotRegistered` (Q-422 a)) |
| Reemplazar credenciales (`PUT …/credentials/`) | `services/replace_credentials.py::_candidate` → `migrated_configuration` (solo `configuration`: el juego guardado se reemplaza y no se lee) | permiso, `409 organization_suspended`, `404`, `409 invalid_transition`, `400 validation_error` del juego nuevo, `409 conflict` (juego borrado desde la primera lectura) |
| Reactivar una desconectada con juego (`POST …/reactivate/` con `credentials`) | `services/integration_lifecycle.py::reactivate_with_credentials` → `migrated_configuration` (solo `configuration`: una desconectada no tiene juego) | permiso, `409 organization_suspended`, `404`, `409 invalid_transition`, `400 validation_error` (`credentials`: `required`, esquema), `400 validation_error` (`name`: `taken`) |
| Stores del proveedor (`GET …/provider-stores/`) | `services/provider_lookup.py::_listed` → `provider_session` | permiso, throttle, `404`, `409 capability_not_supported`, `409 integration_without_credentials` |
| Puntos de venta del proveedor (`GET /api/branch-links/{id}/provider-pos/`) | igual (`list_provider_pos`); un vínculo sin Store responde `200 []` sin abrir la sesión (Q-446 a)) | permiso, `404` del vínculo, throttle, `404` de la integración, `409 capability_not_supported`, `200 []` sin Store, `409 integration_without_credentials` |
| Alta de vínculo en `store_mode` `create`/`import` (`POST /api/branch-links/`) | `services/create_branch_link.py` → `provider_session` (`ensure_store` o `list_stores`) | el orden de §4.6: permiso, `409 organization_suspended`, `404`, `400`, `409 resource_inactive`, `409 conflict` |
| Alta de Caja en `mode` `create`/`import` (`POST /api/cash-registers/`) | `services/create_cash_register.py` → `provider_session` (`ensure_pos` o `list_pos`) | el orden de §4.6: permiso, `409 organization_suspended`, `404`, `400`, `409 resource_inactive`, `409 branch_link_required`, `400 mode: not_available` (vínculo sin Store), `409 conflict` |

No cambian (no arman el contexto del proveedor): reactivar una **inactiva** sin juego, desactivar, desconectar, el
`PATCH` (lo recupera, §12.3), el alta de vínculo en `manual`/`none` y de Caja en `manual`, y el resto de las lecturas.
**Siguen en `200`:** el detalle de la integración (`declared_only`, §12.3) y `data` del vínculo (§12.8): leer no es
un error.

- **Precedencia:** el `409` sale en el mismo punto en que hoy sale el `500`: después de permisos, organización
  suspendida (la vista y, otra vez, el servicio antes del proveedor), throttle, pertenencia, validación del body y estado; **antes** de descifrar (`_open`) y de cualquier llamada al
  adaptador. Ningún orden de §4.6 ni de §6.1 cambia: solo el código de esa falla.
- **Dónde se traduce:** en la frontera de los servicios de 04 que sirven a la API, nunca en `resolve_context` ni en
  `provider_session`, que siguen lanzando `FieldDataOutdated` para SPEC-06 y SPEC-07 (un cobro nuevo o un webhook no
  son una request de `owner`/`admin` y lo tratan como error interno, bullet "Hacia SPEC-06/07"). Una sola pieza:
  `errors.py::FieldDataOutdatedConflict` (`APIException`, `status_code=409`, `default_code="field_data_outdated"`,
  `default_detail` fijo) y el context manager `errors.py::field_data_refused()`, que convierte `FieldDataOutdated` en
  ese error lanzándolo **fuera del bloque `except`** (sin `__cause__` ni `__context__`, como §12.3 y los rechazos de
  `test_connection.py`). Lo usan
  `services/provider_resources.py::provider_refusals` (cubre las dos altas y las dos listas, que ya pasan por ahí),
  `test_connection.py::_context`, `replace_credentials.py::_candidate` e `integration_lifecycle.py::reactivate_with_credentials`.
  `apps/common/api/problems.py::TITLES` suma `"field_data_outdated": "Datos de la integración desactualizados"`.
- **Texto fijo** (`default_detail`): "Los datos guardados de esta integración no son compatibles con la versión actual
  del proveedor. Editá la configuración de la integración y guardala; si el aviso sigue, reemplazá sus credenciales."
  Nunca lleva valores, nombres de campos, la sección, las versiones ni el `kind` (esos van solo al log). La segunda
  frase cubre el caso en que lo que no se puede migrar son los datos no secretos del juego (`public_fields`): editar la
  configuración no los toca y el reemplazo sí (RN-INT-28). El frontend muestra su propio texto equivalente (§3.9).
- **Falla cerrada intacta:** nada se escribe, ningún evento de auditoría, `connection_status` no cambia, el adaptador no
  recibe llamadas y nada se descifra (AC-INT-49). En las altas, si el modo es `create`, no se creó nada en el proveedor
  (la sesión no abrió): no hay log `branch_link_not_saved`/`cash_register_not_saved`.
- **Logs sin cambios:** se emiten los mismos que hoy, en el servicio y antes de traducir.
  `integrations.field_data_outdated` (ERROR, `operation=resolve`) sale en las siete. `integrations.context_resolved`
  (`result=field_data_outdated`, ERROR) sale solo donde se arma el contexto completo (`open_stored`: la prueba, las dos
  listas y las dos altas); el reemplazo y la reactivación no lo emiten, porque la falla viene de
  `migrated_configuration` y no de la resolución. Sigue siendo la señal para el operador (y `--check`). La request deja
  de loguearse como `500`; no se agrega ningún log.
- **`Cache-Control: no-store`:** el `409` de `/api/integrations/{id}/…` lo lleva como cualquier error de esas vistas
  (§6.1, Q-449 a)).
- **Contrato:** cada una de las siete operaciones documenta el `409` con `field_data_outdated` entre sus códigos
  (`api/integration_actions.py`: `TEST_CONFLICT` y `_REPLACE_CONFLICT`; `api/integration_lifecycle.py`: el `409` de
  `reactivate/`; `api/branch_links.py` y `api/cash_registers.py`: `_CREATE_CONFLICT`;
  `api/serializers/provider_lookup.py:LOOKUP_CONFLICT`, la descripción de los códigos de las dos listas, que
  `provider-stores` y `provider-pos` importan, y `FIELD_DATA_OUTDATED`, el texto del código que usan las siete). `API_VERSION`
  sube un menor (0.36.0 → 0.37.0 si nada lo sube antes; ADR-0005); se regeneran `specs/_contracts/openapi.yaml` y
  `frontend/src/types/api.d.ts`. Un cliente viejo que no conoce el código lo ve como un `409` sin texto propio (el
  `title`), no como un éxito.

### 12.5 Comando `integrations_migrate_field_data` (RF-INT-16)
`manage.py integrations_migrate_field_data --operator <email> [--provider <code>] [--batch-size N] [--dry-run] [--check]`
(`management/commands/`, fino) → `services/migrate_field_data.py::migrate_field_data(...)` → `MigrationReport`.
- **Operador:** `apps.common.platform_operators.checked_operator` como el re-cifrado (fuera de la lista: código 2 y
  `integrations.platform_operator_refused`). `--check` corre sin `--operator` (solo lee), como en ADR-0003 §5.4.
- **Recorrido:** organizaciones con `unscoped(PLATFORM_COMMAND)` (solo `organization_id`); cada una con
  `tenant_scope(system_context(org, PLATFORM_COMMAND))`, también suspendidas y con integraciones inactivas o
  desconectadas (la configuración de una desconectada se conserva, Q-427). Por proveedor registrado (o el de
  `--provider`), las filas con versión distinta de la actual del adaptador, en lotes de `--batch-size` (100 por defecto).
- **Por fila, una transacción corta:** `lock_integration` (`FOR UPDATE`) y después el juego (`FOR UPDATE`); re-chequeo
  de la versión **bajo el lock** (si una edición o una corrida anterior ya la dejó en la actual, se salta sin escribir);
  `current_section` por sección vencida; por cada sección que migró, una sola `UPDATE` con `.update()` de la sección y
  su versión. No toca `updated_at`, `credentials_updated_at`, `CredentialSet.version`, `ciphertext` ni `key_id` (no es
  una edición ni un reemplazo; una prueba de conexión en vuelo no queda vieja). Una sección que falla no se escribe y
  la otra sí.
- **Cuenta y salida:** `migrated` (secciones escritas), `skipped` (ya al día bajo el lock), `failed` (por `kind`; log
  `field_data_outdated` ERROR con `operation=command`), `unregistered` (proveedor fuera del registry: no hay a qué
  migrar; se informa y no cambia el código de salida, Q-422 a)). Código 1 si `failed > 0`; 0 si no.
- **Auditoría:** al terminar cada organización, un `integration.field_data_migrated` por organización y por proveedor
  con `migrated > 0`
  (`provider_code`, `count`, `from_versions`, `to_version`, `os_user`; actor `AuditActor.platform_operator`), en su
  propia transacción, como `services/reencrypt.py` (ADR-0003 §6). Si no se puede emitir: log
  `integrations.field_data_audit_failed` (ERROR, `rows`, `provider_code`) y se relanza el error. Las fallidas no cuentan.
- **`--dry-run`:** mismo recorrido y cuentas, sin locks, sin escribir y sin eventos.
- **`--check`:** solo lee; por proveedor, cuántas secciones están en una versión anterior, cuántas fallan
  `current_section` (también las que ya están en la actual) y cuántas son más nuevas que el adaptador; código 1 si
  alguna de las tres cuentas es distinta de cero. Imprime cuentas, nunca valores; los `integration_id` fallidos van al
  log.
- **Idempotente y reanudable:** volver a correrlo no cambia nada de lo ya migrado (AC-INT-50); se puede cortar entre
  filas.
- Log de la corrida: `integrations.field_data_migrated_batch` (§3.10).

### 12.6 Despliegue y vuelta atrás
- **Una versión nueva de un esquema:** el autor sube `FieldSchema.version`, agrega el paso y la muestra del harness
  (AC-ENG-37) en el mismo PR del adaptador → despliegue (desde la primera request, las lecturas migran en memoria) →
  se confirma → `--check` → corrida → `--check` en cero. Correr el comando **después** de confirmar acota lo que una
  vuelta atrás deja ilegible.
- **Despliegue gradual:** un proceso viejo que lee una fila que uno nuevo ya escribió en la versión siguiente falla
  cerrado (`newer_than_adapter`) hasta que termina el despliegue.
- **Vuelta atrás (Q-454 a)):** redeploy del tag anterior. Lo que se escribió en la versión nueva (ediciones, reemplazos,
  el comando) falla cerrado en el código anterior hasta volver a desplegar hacia adelante; nada se pierde. La migración
  0005 baja solo con todo en la versión 1 (§12.2).
- **Sin *feature flag*:** ningún adaptador está en producción y el `FakeAdapter` queda en la versión 1. Mientras todo
  esté en la versión 1, lo único nuevo en una lectura es la validación de lo guardado; en dev, `--check` muestra antes
  de desplegar si algo guardado ya no valida.
- `checks.py` no cambia: la cadena incompleta la detecta el registry al iniciar (el proceso no arranca).

### 12.7 Pruebas
| Nivel | Archivo | Casos |
|---|---|---|
| Dominio | `backend/tests/integrations/domain/test_field_data.py` | cadena 1→3; versión actual sin pasos; cada `kind`; campo que pasa a secreto; secreto obligatorio ausente; valores secretos nunca llegan al paso (el paso de prueba falla si ve un nombre secreto); `declared_only`; mensajes y `repr` sin valores ni nombres |
| Migración | `backend/tests/integrations/services/test_field_schema_version.py` | default 1 al insertar sin la columna; `CHECK`; vuelta con la guarda (falla con una fila en 2, pasa con todo en 1) |
| API (1.0.13, Q-457 a)) | `backend/tests/integrations/api/test_field_data_conflict_{integrations,links}.py` (`T-INT-62`) | AC-INT-49 por HTTP: cada una de las siete operaciones de §12.4 responde `409 field_data_outdated` con el `detail` fijo, sin valores ni nombres de campos; nada escrito ni auditado, adaptador sin llamadas, log `field_data_outdated` presente; precedencia (suspendida, `invalid_transition`, `integration_without_credentials`, `resource_inactive` siguen ganando); `manual`/`none`, reactivar una inactiva, el detalle y `provider-pos` sin Store no cambian; el contrato documenta el `409` |
| Servicio/API | `backend/tests/integrations/services/{test_field_data_reads,test_field_data_writes}.py`, `backend/tests/integrations/api/test_field_data_detail.py` | AC-INT-47 (resolución y detalle migrados, fila igual, sin eventos; el contexto no lleva un secreto guardado que el esquema actual no declara); AC-INT-48 (cada escritura con la versión actual; nombre solo; configuración igual a la vista); AC-INT-49 (falla cerrada sin llamadas al adaptador, detalle filtrado, recuperación por `PATCH` y por reemplazo) |
| Comando | `backend/tests/integrations/services/test_migrate_field_data.py`, `backend/tests/integrations/commands/test_migrate_field_data_command.py` | AC-INT-50 completo; concurrencia: un `PATCH` y la corrida por hilos (`transaction=True`) terminan con la configuración del `PATCH` |
| Seguridad | `backend/tests/integrations/security/test_no_secret_leaks.py` (casos nuevos) | valor sintético conocido en `public_fields` y en un secreto: ningún log, error ni evento de la migración lo contiene |
| Contrato | SPEC-03 (`T-ENG-38`) | AC-ENG-37 |

### 12.8 Datos del vínculo (Q-453 a), decidida por el dueño el 2026-12-23)
Mismo mecanismo para `BranchLink.data` (sección `branch_link`): columna en `0006`, `create_branch_link` escribe la
versión actual, la representación del vínculo pasa `data` por `current_section` (con `declared_only` de respaldo) y el
comando suma la sección `branch_link` por vínculo. `ensure_store` solo recibe `data` al crear el vínculo, así que no hay
camino de resolución que migrar. Va en `T-INT-61`.

### 12.9 UI: el aviso de T-INT-55, H-11 y `field_data_outdated`
- **Contrato y frontend (1.0.13, Q-457 a)):** hasta la 1.0.12 este apartado decía "sin cambios de contrato ni de
  frontend". Eso sigue valiendo para la lectura (la forma de `management` y de `data` del vínculo no cambia), pero la
  1.0.13 suma el `409 field_data_outdated` a siete operaciones (§12.4, "Respuesta por HTTP"), sube `API_VERSION` y las
  pantallas muestran su texto (§3.9, `T-INT-63`, mergeada en #314). Entre `T-INT-62` y `T-INT-63`, esas pantallas leían el
  `409` como un código sin texto propio: la prueba, el reemplazo, la reactivación y las altas de vínculo y de Caja
  mostraban el `title`; las dos listas (`lookupErrorText`, `posLookupErrorText`) caían en su texto genérico
  (`TEXTS.lookup`). Desde `T-INT-63` muestran el texto de §3.9.
- **Lectura sin cambios de contrato:** la forma de `management` no cambia. Con §12.3, el
  backend no manda ningún valor guardado que el esquema actual no declare no secreto (migrado, o filtrado si falla), así
  que `rowsOf` (`IntegrationDetailSections.tsx`) ya no recibe datos sin declarar: **H-11 se cierra en el backend**. El
  nombre técnico queda solo para un proveedor fuera del catálogo (Q-422 a)), como hoy.
- **El aviso de "Editar" (T-INT-55) se conserva** como red: durante un despliegue gradual el catálogo y el detalle
  pueden venir de procesos con versiones distintas del adaptador; ahí todavía puede llegar un dato que el catálogo ya no
  declara. Cuando la versión es la misma, el aviso no aparece.

### 12.10 Cobertura de este apartado
| Pieza | RN / RF / RNF | AC |
|---|---|---|
| `FieldSchema.version`, `field_migrations`, `migrate_fields`, chequeo del registry (SPEC-03) | RN-INT-28, RF-ENG-06 | AC-ENG-37, AC-INT-47 |
| Muestra por versión en la suite de contrato (SPEC-03) | RN-INT-28, RF-ENG-06, RN-ENG-21 | AC-ENG-37 |
| `field_schema_version` + migración 0005 (§12.2) | RN-INT-28, RNF-INT-06 | AC-INT-48 |
| `domain/field_data.py` (§12.3) | RN-INT-28, RN-INT-04, RN-INT-07 | AC-INT-47, AC-INT-49 |
| Lecturas: `resolve_context`, `representation`, comparación del `PATCH` | RN-INT-28, RF-INT-03, RF-INT-04, RF-INT-08 | AC-INT-47, AC-INT-48, AC-INT-49 |
| Escrituras con la versión actual (`writes.sealed_set_fields`, alta, `PATCH`) | RN-INT-28, RF-INT-02, RF-INT-04, RF-INT-06 | AC-INT-48 |
| Falla cerrada y logs (§12.4) | RN-INT-28, RNF-INT-01, RNF-INT-04 | AC-INT-49 |
| Comando y servicio (§12.5) | RF-INT-16, RNF-INT-03, RNF-INT-02 (mismo patrón operativo) | AC-INT-50 |
| `integration.field_data_migrated` en `AUDIT_TRIGGERS` | RNF-INT-03, RN-INT-17 | AC-INT-50, AC-INT-23 |
| Datos del vínculo (§12.8) | RN-INT-28 (Q-453 a)), RN-INT-23 | (AC-INT-47 a 50 extendidos en `T-INT-61`) |
| `409 field_data_outdated` en las siete operaciones (`errors.py`, `provider_refusals`, los tres servicios, `problems.py`, OpenAPI, §12.4) | RN-INT-28 (Q-457 a)), RF-INT-04, RF-INT-05, RF-INT-06, RF-INT-09, RF-INT-10, RN-INT-23 (listas), RNF-INT-01, RNF-INT-09 | AC-INT-49 (`T-INT-62`) |
| Texto en las pantallas (§3.9) | RN-INT-28 (Q-457 a)), RF-INT-04, RF-INT-05, RF-INT-06, RF-INT-09, RF-INT-10 | AC-INT-49 (`T-INT-63`) |

Sin huecos para RN-INT-28 y RF-INT-16 (la sección `branch_link` queda incluida por Q-453 a)). Q-457 a) queda cubierta
por `T-INT-62` (contrato y backend) y `T-INT-63` (pantallas).

### 12.11 Descartado
- **`RunPython` en `apps/integrations/migrations/` por versión de cada adaptador:** código de un proveedor fuera de
  `providers/<x>/` (`C-09`), migraciones de Django atadas al código del adaptador y un paso roto que corta todo el
  despliegue.
- **Migrar escribiendo al leer:** un `GET` con efectos, imposible con la organización suspendida (`ensure_writable`),
  escrituras concurrentes por lecturas y auditoría por lecturas.
- **Solo el comando:** entre el despliegue y la corrida, el adaptador nuevo recibiría datos viejos.
- **Una sola versión por integración:** acopla la edición de la configuración con el reemplazo de credenciales.
- **La versión dentro del JSON:** mezcla metadatos con campos del esquema y choca con `unknown_field`.
- **Opciones b) y c) de Q-452** (conservar datos no declarados en el `PATCH`, o descartarlos con aviso): el dueño eligió
  a).
- **Una interfaz `FieldMigrator` con implementaciones:** hoy hay un solo modo de migrar (pasos puros por versión); un
  `Mapping` de funciones alcanza (ADR-0011).
- **(1.0.13) Traducir `FieldDataOutdated` en el manejador de excepciones de `apps/common/api`:** acoplaría `common`
  a una excepción de `integrations` (la dependencia va al revés) y la traducción alcanzaría también a caminos que no
  son de `owner`/`admin`. **Traducirla en `resolve_context`/`provider_session`:** SPEC-06/07 recibirían un
  `APIException` en vez de un error de dominio. **Un `detail` distinto por sección** (`configuration` → editar,
  `credentials` → reemplazar): el dueño pidió un texto fijo; uno solo que nombra las dos salidas en orden alcanza y no
  dice qué sección falló. **Opciones b) y c) de Q-457:** el dueño eligió a).

---
**Hecho:** diseño completo: cada RN/RF/RNF con destino (§2), datos con constraints e índices (§5), contratos (§6),
seguridad (§7), UI (§3.9), pruebas por AC (§9); ADR-0003 *Aceptado* (2026-11-27).
**Pendiente / dudas:** supuestos abiertos de §11.2. (El diseño de SPEC-03 confirmó §3.6; aplicado el 2026-12-04,
spec 1.0.2.) **1.0.10:** §12 (Q-452 a)) con el OK del dueño y ADR-0015 *Aceptado* (2026-12-23); Q-453 a Q-456 decididas a).
**1.0.13:** Q-457 a) (`409 field_data_outdated`, §12.4); el texto fijo de §12.4 (dos frases) lo confirmó el dueño el
2026-12-24.
**1.0.15:** Q-422 a) (`409 provider_not_registered`, §6.2) y H-4 (`auth_invalid`, §4.7), decididos por el dueño el
2026-12-26, con el texto fijo de §6.2 y el de pantalla de §3.9.
**Siguiente rol sugerido:** task-planner (`/tasks 04-integration-management`, después de las tareas de SPEC-03).
