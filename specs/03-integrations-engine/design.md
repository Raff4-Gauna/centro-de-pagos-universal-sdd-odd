---
spec: SPEC-03
estado: Aprobado         # Draft | Aprobado — aprobado por el dueño el 2026-12-04
actualizado: 2026-12-23
---
# Diseño — Módulo de Motor de Integraciones

> **1.0.10 (2026-12-23; OK del dueño el 2026-12-23):** versión del esquema de campos y pasos de migración de los datos
> guardados (RF-ENG-06, AC-ENG-37), por **Q-452 a) de SPEC-04**. Tocan §2.2, §2.3, §3.1, §3.4, §3.6 (nuevo apartado
> "Versión y pasos de migración"), §3.8 y §9. Decisión no obvia: **ADR-0015** (*Aceptado*, 2026-12-23). Cuándo se aplica, la
> versión guardada y qué pasa si falla: SPEC-04 `design.md §12`. Tareas: `T-ENG-37`, `T-ENG-38`.

> **1.0.9 (2026-12-22; OK del dueño del 2026-12-23):** tope total por operación y `timeout` explícito de gunicorn
> (RNF-ENG-01 y RN-ENG-05 precisados, AC-ENG-35/36; hallazgo H-1 de la verificación de SPEC-04). Nueva §3.13; tocan
> §1, §2.2, §2.3, §3.1, §3.5, §4.3, §8, §9 y §11. Decisión no obvia: **ADR-0014** (aceptado por el dueño el
> 2026-12-23). Valores: **Q-334 a)** (2026-12-22: 30 s / 15 s / 45 s). Error reintentable tras una escritura en la
> operación → `ProviderUnknown`: **Q-335 a)** (2026-12-23). Tareas: `T-ENG-34..36`.
>
> Parte de `spec.sdd.md` **1.0.8 (*Approved*, OK del dueño del 2026-12-04; 1.0.1 a 1.0.7 solo tocan este diseño; 1.0.8 precisa RF-ENG-03 y RN-ENG-11)** y de
> `clarifications.md` (Q-301…Q-333, todas decididas por el dueño: Q-301…Q-327 el 2026-12-04, Q-328 el 2026-12-05, Q-329 y Q-330 el 2026-12-07, Q-331 a Q-333 el 2026-12-08). Este diseño no define reglas de negocio: donde la spec delega un detalle ("se fija en `design.md`") se decide acá.
> Decisiones no obvias: **ADR-0012** (contrato con métodos plantilla y controles del motor) y **ADR-0013** (cliente
> HTTP del motor), los dos **Aceptados** por el dueño el 2026-12-04.
>
> **Contrato ya consumido.** SPEC-04 fija en `specs/04-integration-management/design.md §3.6` la interfaz que usa.
> §3.12 la confirma pieza por pieza; las diferencias (filas Δ) ya se aplicaron en 04 con Historial (SPEC-04 1.0.2,
> PR #198), junto con SPEC-05 0.2.0, SPEC-06 0.2.0 y el glosario (§11.4).
>
> **Preguntas abiertas por este diseño** (§11.3), **decididas a) por el dueño el 2026-12-04** y aplicadas en la spec
> (desde 0.5.1): **Q-325** (`pos_ref` y `description` en `CreateChargeRequest`; AC-ENG-34), **Q-326** (un 5xx o un timeout
> después de enviar un pedido que escribe es `ProviderUnknown`; AC-ENG-04 y AC-ENG-32) y **Q-327** (`ProviderUnknown
> (invalid_provider_response)` cuando el proveedor reporta un dato que no cumple el contrato; AC-ENG-33). Siguen
> abiertas en 04, sin bloquear a 03: Q-416 y Q-422.

## 1. Resumen de la solución
1. **Un paquete `apps/integrations/engine/` sin tablas ni Django** (salvo `loading.py`, que lee settings): enums
   (`Capability`, `Operation`, estados), DTOs inmutables que validan dinero y fechas al construirse, la taxonomía de
   errores con base `IntegrationError`, `FieldSpec`/`FieldSchema`, `IntegrationContext` con `Credentials` que no se
   serializa, el `ProviderRegistry` y el cliente HTTP. Los adaptadores viven en `apps/integrations/providers/<x>/`
   (`C-09`); el `FakeAdapter` en `providers/fake/`.
2. **`BaseAdapter` con métodos plantilla (ADR-0012).** Los métodos públicos del contrato (`create_charge`, `refund`,
   `list_stores`…) son del motor y **no** se redefinen (`__init_subclass__` lo impide): chequean la capacidad (tabla de
   RN-ENG-13), validan argumentos (monedas declaradas, rango de vencimiento, monto, clave de idempotencia) **antes**
   de llamar al gancho del adaptador (`_create_charge`, `_refund`…), envuelven las excepciones fuera de la taxonomía en
   las operaciones mutantes, comprueban postcondiciones baratas y registran la operación. El adaptador solo implementa
   los ganchos de sus capacidades.
3. **Registro explícito.** `settings.INTEGRATIONS_PROVIDERS` es una tupla de rutas de clase; `IntegrationsConfig.ready()`
   la carga con `import_string` y el registry rechaza al iniciar un código duplicado, un flag faltante, una capacidad
   de cobro sin `PAYMENT_STATUS`, un gancho faltante o un esquema inválido.
4. **Un único cliente HTTP (`httpx`, ADR-0013)** con timeouts obligatorios, sin reintentos, sin redirecciones, con
   clasificación de errores que distingue lectura de escritura (un timeout o un 5xx en una escritura es
   `ProviderUnknown`), `Retry-After` en `ProviderRateLimited`, un log por pedido sin cuerpo ni credenciales, y nunca
   el cuerpo crudo en una excepción. Un test de arquitectura impide que un adaptador abra red por otro camino.
   *(1.0.9, ADR-0014)* Además, cada operación del contrato tiene un **tope total** (`HttpTimeouts.operation`, ≤
   `MAX_OPERATION_TIME`) que corta el pedido en curso aunque el proveedor siga goteando bytes; gunicorn fija su
   `timeout` por encima de ese máximo (§3.13).
5. **Pruebas reutilizables**: una suite de contrato que corre contra **todo** adaptador registrado (Fake hoy, MP en
   SPEC-05) a través de un *harness* por adaptador; si un adaptador registrado no tiene harness, la suite falla.

## 2. Cobertura de la spec
> Una fila sin destino = hueco. Archivos relativos a `backend/apps/integrations/` salvo indicación; tests bajo
> `backend/tests/integrations/engine/` (`eng/`), `backend/tests/integrations/contract/` (`contract/`) y
> `backend/tests/architecture/` (`arch/`).

### 2.1 Reglas de negocio
| RN | Dónde vive en el diseño |
|---|---|
| RN-ENG-01 | `engine/registry.py::ProviderRegistry.register` (código `^[a-z][a-z0-9_]{1,31}$`, único) · `engine/loading.py` |
| RN-ENG-02 | `engine/capabilities.py` (`Capability`, `OPERATION_CAPABILITY`) · `BaseAdapter.capabilities: frozenset` (`ClassVar`, validado en el registro) · chequeo en cada método plantilla de `engine/adapter.py` antes del gancho (§3.4) |
| RN-ENG-03 | `engine/context.py::IntegrationContext` (sin modelo ni sesión de BD; `account_id`) · regla de arquitectura `providers_may_not_import` (§3.10): un adaptador no importa `django.db` ni `apps.*` fuera de `engine` |
| RN-ENG-04 | DTOs de `engine/dto/` con `Decimal` · `engine/values.py::require_amount` · conversión solo en `providers/<x>/` · `arch/` AC-PLT-31 ya cubre `apps/**` salvo `providers/` |
| RN-ENG-05 | `engine/errors.py` (jerarquía, `ErrorReason`, `retryable` por clase, `provider_error_code` validado) · `engine/operations.py::run_operation` (envoltura `adapter_error`) · `engine/http/errors.py` (timeout en lectura/escritura, 409 → no se mapea genéricamente, ver §3.7) |
| RN-ENG-06 | `engine/values.py::require_idempotency_key` (UUID en minúscula, 36 caracteres) · `BaseAdapter.provider_idempotency_value` (gancho de clase, determinista) · `ensure_*` sin clave (por `external_key`) |
| RN-ENG-07 | `engine/http/client.py::EngineHttpClient` (timeouts obligatorios, sin reintentos ni redirecciones) · `ProviderRateLimited.retry_after` |
| RN-ENG-08 | `engine/context.py::Credentials` (no `Mapping`, `__reduce_ex__`/`__getstate__` lanzan, `repr` fijo) · errores sin valores · logs sin credenciales (§3.11) |
| RN-ENG-09 | `BaseAdapter.verify_webhook(headers, query, raw_body: bytes, now)` (valida `bytes` y `now` *aware* UTC; claves de header en minúscula) · `webhook_max_age` declarado por el adaptador · `WebhookVerificationError` |
| RN-ENG-10 | Paquete nuevo en `providers/<x>/` + una línea en `INTEGRATIONS_PROVIDERS` + flag `INTEGRATIONS_PROVIDER_<CODE>` en `apps/common/feature_flags.py::REGISTRY`; nada del núcleo cambia (§3.3). Tabla `providers`: Q-416 de 04 (hueco H-04) |
| RN-ENG-11 | `ProviderUnknown` (no `retryable`) en timeout/5xx de escritura (`engine/http/errors.py`) · `find_charge` (varios cobros → `existence_ambiguous`, Q-333) y `get_charge` en el contrato · Fake simula "timeout ambiguo que creó / no creó" (§3.9). El camino de recuperación lo ejecuta SPEC-06 |
| RN-ENG-12 | Postcondiciones de `ensure_*` en el contrato + reason `pos_store_mismatch` y `existence_ambiguous` · Fake con recurso existente, POS de otro Store y consulta fallida · suite de contrato (§9) |
| RN-ENG-13 | `engine/capabilities.py::OPERATION_CAPABILITY`, `METHOD_CAPABILITY`, `HOOKS_BY_CAPABILITY` · `registry.register` rechaza cobro sin `PAYMENT_STATUS` |
| RN-ENG-14 | `engine/values.py::require_amount`, `require_currency` · `CreateChargeRequest`, `ChargeResult`, `RefundResult` validan al construir · `BaseAdapter.supported_currencies` (`frozenset`, validado) · chequeo de moneda en `create_charge` antes del gancho |
| RN-ENG-15 | `engine/values.py::require_utc` · `CreateChargeRequest.expires_in: timedelta` · `BaseAdapter.charge_expiration: DurationRange` · chequeo antes del gancho · `ChargeResult.expires_at` |
| RN-ENG-16 | `BaseAdapter.refund(ref, amount, idempotency_key)` sin `None` (`require_amount`) · `ChargeResult.refunds: tuple[RefundResult, ...]` · sin `get_refund` |
| RN-ENG-17 | `engine/dto/events.py::ProviderEvent` sin estado (AC-ENG-22) · `engine/events.py::check_event_account` (puro, lo usa SPEC-07). **Cobertura parcial en 03:** "aviso, no estado" y `dedup_key` estable tienen AC-ENG-22; el **descarte con alerta** de un aviso de otra cuenta y el **proceso con alerta** de un aviso sobre una integración sin cuenta conocida (Q-323) **no tienen AC en 03**: los ejecuta SPEC-07 y sus AC están pendientes allá (spec §16). Los tests de `check_event_account` son soporte, no verifican la regla |
| RN-ENG-18 | DTOs sin campo de cuerpo crudo ni `extra`; `repr` de dataclass sobre campos normalizados · errores sin cuerpo · test con marcador (AC-ENG-23) |
| RN-ENG-19 | Postcondición de `BaseAdapter.cancel_charge` (§3.4): `CANCELED`/`EXPIRED`/`FAILED` → resultado; `PAID`/`REFUNDED`/`PARTIALLY_REFUNDED` → `ProviderRejected(charge_not_cancelable)`; `UNKNOWN` → `ProviderUnknown` |
| RN-ENG-20 | `engine/http/` único camino de red · `arch/test_AC_ENG_28_provider_network.py` + `PROVIDER_SDK_ALLOWLIST` (vacía; cada entrada exige ADR) |
| RN-ENG-21 | Sin número de versión: los DTOs nuevos campos con valor por defecto; una operación nueva = gancho nuevo + capacidad nueva en `HOOKS_BY_CAPABILITY`; suite de contrato sobre todos los registrados (`contract/`); ADR-0012 §Consecuencias |

### 2.2 Requisitos funcionales y no funcionales
| RF / RNF | Dónde vive en el diseño |
|---|---|
| RF-ENG-01 | `engine/registry.py` (`register`, `get`, `codes`, `ProviderNotRegistered`) · `engine/loading.py::load_providers` desde `IntegrationsConfig.ready()` · `config/settings/{base,dev}.py::INTEGRATIONS_PROVIDERS` |
| RF-ENG-02 | `engine/capabilities.py::Capability` (siete valores en minúscula) · `supported_currencies` |
| RF-ENG-03 | `engine/adapter.py::BaseAdapter` (doce métodos plantilla + `validate_fields` + `provider_idempotency_value`) · `list_limit` (500 por defecto) · §3.12 (firmas de 04) |
| RF-ENG-04 | `engine/dto/charges.py::ChargeResult` |
| RF-ENG-05 | `providers/fake/` (`adapter.py`, `world.py`, `webhooks.py`, `variants.py`) |
| RF-ENG-06 | `engine/fields.py` (`FieldType`, `FieldSpec`, `FieldSchema` con `version`, `FieldSection`, `FieldIssue`) · `BaseAdapter.field_schema` · `BaseAdapter.validate_fields` · *(1.0.10)* `BaseAdapter.field_migrations` · `engine/field_migrations.py` (`migrate_fields`, `FieldMigrationError`) · chequeo de la cadena en `registry.py` · muestra por versión en la suite de contrato (§3.6) |
| RF-ENG-07 | `engine/dto/connection.py::ConnectionStatus` · conversión de errores en `BaseAdapter.test_connection` (§3.4) |
| RF-ENG-08 | `engine/dto/charges.py::RefundResult`, `RefundStatus` |
| RF-ENG-09 | `engine/dto/events.py::ProviderEvent`, `EventKind` |
| RNF-ENG-01 | `engine/values.py::HttpTimeouts` (cuatro valores por fase y, desde 1.0.9, `operation`; obligatorios, finitos, > 0; `operation` ≤ `MAX_OPERATION_TIME`; sin `httpx`) · `engine/http/client.py` lo traduce a `httpx.Timeout` y no se construye sin él · *(1.0.9)* `engine/deadline.py` (tope de la operación, abierto por `adapter_core.run_hook`) y el cliente que lo aplica (§3.13) · `backend/config/gunicorn.conf.py::timeout` (SPEC-00) con su test contra `MAX_OPERATION_TIME` |
| RNF-ENG-02 | Log `integrations.provider_request` (por pedido HTTP) e `integrations.provider_operation` (por operación del contrato), §3.11 |
| RNF-ENG-03 | Gate nuevo en `scripts/coverage_thresholds.toml` (`integrations-engine`: `apps/integrations/engine/**` y `apps/integrations/providers/fake/**`, 90 % de líneas y ramas) |

### 2.3 Criterios de aceptación
| AC | Pieza | Test (nivel) |
|---|---|---|
| AC-ENG-01 | `registry.py` | `eng/test_registry.py` (unit) |
| AC-ENG-02 | `adapter.py` (chequeo de capacidad) + Fake sin `REFUND` | `eng/test_capability_enforcement.py` (unit; transporte que falla si se usa) |
| AC-ENG-03 | regla existente AC-PLT-14 + regla nueva de pureza del motor | `arch/test_AC_ENG_03_engine_boundary.py` |
| AC-ENG-04 | `http/errors.py` (tabla de estados; 503 en lectura) | `eng/http/test_error_mapping.py` (unit, `httpx.MockTransport`) |
| AC-ENG-05 | `context.py` | `eng/test_context.py` (unit, `caplog` + logs estructurados capturados) |
| AC-ENG-06 | Fake (`world.py`: idempotencia por clave) | `eng/fake/test_fake_charges.py` |
| AC-ENG-07 | DTOs + regla AC-PLT-31 | `eng/test_money_values.py` + `arch/` existente |
| AC-ENG-08 | `http/client.py` | `eng/http/test_client_config.py` |
| AC-ENG-09 | `fields.py` + Fake + suite | `eng/test_fields.py` · `contract/` (caso "esquema declarado") |
| AC-ENG-10 | `dto/connection.py` + `adapter.py` + Fake | `eng/fake/test_fake_connection.py` |
| AC-ENG-11 | suite de contrato | `contract/test_contract.py::test_AC_ENG_11_*` (por adaptador registrado) |
| AC-ENG-12 | `adapter.py` + Fake | `eng/test_capability_enforcement.py` · `contract/` |
| AC-ENG-13, 14 | postcondiciones + Fake | `eng/fake/test_fake_pos.py` · `contract/` |
| AC-ENG-15 | `registry.py` | `eng/test_registry.py` |
| AC-ENG-16 | `capabilities.py` + `adapter.py` + `variants.py` | `eng/test_capability_enforcement.py` (parametrizado por capacidad) |
| AC-ENG-17 | `values.py` + DTOs + `adapter.refund` | `eng/test_money_values.py` |
| AC-ENG-18 | `adapter.create_charge` + Fake | `eng/fake/test_fake_charges.py` |
| AC-ENG-19 | `values.py` + `adapter.create_charge` + Fake | `eng/test_dates.py` · `eng/fake/test_fake_charges.py` |
| AC-ENG-20 | `adapter.refund` + Fake | `eng/fake/test_fake_refunds.py` |
| AC-ENG-21 | Fake (`find_charge`) | `eng/fake/test_fake_charges.py` |
| AC-ENG-22 | `adapter.verify_webhook` + `providers/fake/webhooks.py` | `eng/fake/test_fake_webhooks.py` · `contract/` |
| AC-ENG-23 | DTOs + Fake (marcador) | `eng/fake/test_no_raw_body.py` · `contract/` |
| AC-ENG-24 | postcondición de `cancel_charge` + Fake | `eng/fake/test_fake_cancel.py` |
| AC-ENG-25 | `errors.py` + `operations.py` + `http/errors.py` | `eng/test_errors.py` · `eng/test_operations.py` |
| AC-ENG-26 | `http/client.py` | `eng/http/test_no_retries.py` |
| AC-ENG-27 | `context.py` | `eng/test_context.py` |
| AC-ENG-28 | regla de red de `providers/` | `arch/test_AC_ENG_28_provider_network.py` |
| AC-ENG-29 | `loading.py` + `registry.py` | `eng/test_loading.py` |
| AC-ENG-30 | `adapter.list_*` (tope, filtro) + Fake | `eng/fake/test_fake_pos.py` |
| AC-ENG-31 | `provider_idempotency_value` + suite | `contract/test_contract.py::test_AC_ENG_31_*` |
| AC-ENG-32 | `http/errors.py` (pedido que escribe vs. lectura; `connection_failed`) | `eng/http/test_write_ambiguity.py` (`httpx.MockTransport`) |
| AC-ENG-33 | `values.provider_amount` + `operations.py` (paso 6) + Fake con datos inválidos | `eng/test_operations.py` · `eng/fake/test_fake_invalid_provider_data.py` |
| AC-ENG-34 | `dto/charges.py` (`external_reference`, `description`) + `adapter.create_charge` + variante del Fake que exige `pos_ref` | `eng/test_money_values.py` · `eng/fake/test_fake_charges.py` |
| AC-ENG-35 | `deadline.py` + `adapter_core.run_hook` + `http/client.py` (§3.13) | `eng/http/test_operation_deadline.py` (`httpx.MockTransport` con cuerpo asíncrono que gotea; adaptador de `stubs.py` con red) |
| AC-ENG-36 | `values.py::HttpTimeouts` + `registry.py` · `backend/config/gunicorn.conf.py` (SPEC-00) | `eng/test_http_timeouts.py` · `eng/test_registry_validation.py` · `eng/test_AC_ENG_36_server_timeout.py` |
| AC-ENG-37 | `fields.py` (`version`) + `field_migrations.py` + `registry.py` + `variants.py` · suite de contrato (muestra por versión) | `eng/test_field_migrations.py` · `eng/test_registry_validation.py` · `contract/test_contract.py::test_AC_ENG_37_*` |

## 3. Componentes y capas

### 3.1 Ubicación y archivos
Confirma 04 `design.md §3.1`: el motor vive en `apps/integrations/engine/`, en la misma app que 04, sin tablas. Es la
capa **más baja** de la app: `engine/` no importa `models`, `services`, `selectors`, `api` ni `domain` de
`integrations`, ni `django.db` (regla nueva, §3.10). 04 y 06/07 importan **solo** de `apps.integrations.engine`
(su `__init__.py` reexporta el contrato con `__all__`), nunca de `providers/`.

```
apps/integrations/
├── engine/                          (SPEC-03; estimación de líneas, C-14 ~400)
│   ├── __init__.py                  superficie pública (__all__)                                ~60
│   ├── capabilities.py              Capability, ChargeMethod, Operation (+ mutating), tablas      ~110
│   │                                OPERATION_CAPABILITY, METHOD_CAPABILITY, HOOKS_BY_CAPABILITY,
│   │                                PAYMENT_CAPABILITIES
│   ├── values.py                    require_amount, provider_amount, require_currency,          ~160
│   │                                require_utc, require_idempotency_key, require_text,
│   │                                DurationRange, HttpTimeouts (sin httpx)
│   ├── errors.py                    ErrorReason, IntegrationError y subclases,                   ~200
│   │                                ProviderNotRegistered, ContractValueError,
│   │                                EngineConfigurationError, AdapterContractError
│   ├── dto/
│   │   ├── __init__.py
│   │   ├── refs.py                  ProviderRef                                                  ~40
│   │   ├── charges.py               ProviderStatus, CreateChargeRequest, ChargeResult,          ~200
│   │   │                            RefundStatus, RefundResult
│   │   ├── connection.py            ConnectionResult, ConnectionStatus                           ~60
│   │   ├── events.py                EventKind, ProviderEvent                                     ~70
│   │   └── pos.py                   ProviderStore, ProviderPos, EnsureStore, EnsurePos           ~90
│   ├── fields.py                    FieldType, FieldSection, FieldSpec, FieldSchema, FieldIssue  ~220
│   ├── field_migrations.py          (1.0.10) StoredValue, FieldMigration, FieldMigrationError,   ~90
│   │                                migrate_fields
│   ├── context.py                   ProviderEnvironment, Credentials, IntegrationContext         ~120
│   ├── adapter_core.py              AdapterCore: atributos de clase, construcción, controles     ~90
│   ├── adapter.py                   BaseAdapter: métodos plantilla y ganchos                     ~270
│   ├── adapter_pos.py               mixin con los cuatro métodos de POS_MANAGEMENT               ~110
│   ├── operations.py                run_operation (log, duración, envoltura), postcondiciones    ~180
│   ├── events.py                    EventAccountCheck, check_event_account (RN-ENG-17)           ~50
│   ├── deadline.py                  tope de la operación: ContextVar, operation_deadline(),      ~50
│   │                                remaining(), note_write(), begin_request(), write_sent() (1.0.9, §3.13)
│   ├── registry.py                  ProviderRegistry, validación de una clase de adaptador       ~220
│   ├── loading.py                   load_providers() desde settings (único archivo con Django)  ~90
│   └── http/
│       ├── __init__.py
│       ├── client.py                EngineHttpClient, EngineResponse (HttpTimeouts → httpx)      ~220
│       ├── errors.py                clasificación de status/excepciones → taxonomía, Retry-After ~150
│       └── logging.py               evento integrations.provider_request                         ~60
├── providers/
│   ├── __init__.py                  vacío (no registra nada: el registro es por settings)
│   └── fake/
│       ├── __init__.py
│       ├── adapter.py               FakeAdapter (ganchos)                                         ~320
│       ├── world.py                 FakeWorld: cobros, Stores/POS, guiones, registro             ~300
│       │                            de operaciones (OperationRecord)
│       ├── webhooks.py              firma HMAC sintética, armado y parseo de avisos               ~110
│       └── variants.py              fake_adapter_class(**overrides): subclases con otras          ~90
│                                    capacidades, esquema, monedas, rango, tope
└── apps.py                          ready(): load_providers() y después require_keyring() (04)
```
Si un archivo pasa de ~300 líneas en la implementación, se parte por responsabilidad.

Tests (fuera del paquete de la app):
```
backend/tests/fakes/engine.py              registry_override(*clases), http_transport(transport) — ayudas de test
backend/tests/integrations/engine/         unit del motor (sin BD: no llevan la marca `integration`)
backend/tests/integrations/engine/http/    cliente HTTP contra httpx.MockTransport
backend/tests/integrations/engine/fake/    comportamiento del FakeAdapter
backend/tests/integrations/contract/       suite reutilizable: harnesses.py · cases.py · test_contract.py
backend/tests/architecture/                test_AC_ENG_03_engine_boundary.py · test_AC_ENG_28_provider_network.py
                                           network_rules.py (regla AST nueva) · allowlists.py (PROVIDER_SDK_ALLOWLIST)
```

### 3.2 Capas
- **`api/`, `services/`, `selectors/`, `models`:** el motor no tiene ninguno. `GET …/capabilities/` es de 04.
- **Lógica pura:** todo `engine/` salvo `loading.py` (settings) y `http/` (red) es Python puro, testeable sin Django
  ni BD. `engine/` no es `domain/` de 04 porque tiene un dueño distinto (SPEC-03) y su propia regla de frontera; se
  le aplica el mismo `mypy` estricto que a `apps.*.domain.*` (override nuevo en `backend/pyproject.toml` para
  `apps.integrations.engine.*` y `apps.integrations.providers.*`).
- **Transacciones:** el motor no abre ni exige ninguna. "Nunca llamar al proveedor dentro de una transacción" lo
  garantiza 04 (`provider_session`), que es quien conoce la BD.

### 3.3 Capacidades y operaciones (`engine/capabilities.py`)
```python
class Capability(StrEnum):            # RF-ENG-02; valores serializados en minúscula
    QR_PAYMENT = "qr_payment"; POS_PAYMENT = "pos_payment"; PAYMENT_STATUS = "payment_status"
    CANCEL_CHARGE = "cancel_charge"; REFUND = "refund"; WEBHOOKS = "webhooks"; POS_MANAGEMENT = "pos_management"

class ChargeMethod(StrEnum):          # método de cobro de CreateChargeRequest
    QR = "qr"; POS = "pos"

class Operation(StrEnum):             # nombre de operación en logs y errores; .mutating
    TEST_CONNECTION, CREATE_CHARGE, GET_CHARGE, FIND_CHARGE, CANCEL_CHARGE, REFUND,
    VERIFY_WEBHOOK, PARSE_WEBHOOK, LIST_STORES, LIST_POS, ENSURE_STORE, ENSURE_POS   # valores snake_case
MUTATING_OPERATIONS = {CREATE_CHARGE, CANCEL_CHARGE, REFUND, ENSURE_STORE, ENSURE_POS}
IDEMPOTENCY_KEY_OPERATIONS = {CREATE_CHARGE, CANCEL_CHARGE, REFUND}        # RN-ENG-06
```
**Qué es "mutante" (RN-ENG-05, RN-ENG-11).** La spec usa "mutante" en dos sentidos y el diseño los separa:
- **Operación mutante** (`MUTATING_OPERATIONS`): la que puede crear o cambiar un recurso en el proveedor. Son las tres
  de RN-ENG-06 **más `ensure_store` y `ensure_pos`**, que crean un Store o un POS cuando no existe. Se aplica a: la
  envoltura de una excepción fuera de la taxonomía en `ProviderUnknown(adapter_error)` (RN-ENG-05) y la regla "no
  reintentar a ciegas" (RN-ENG-11). Incluir `ensure_*` es lo que ya exige RN-ENG-12 ("si la consulta falla o es
  ambigua, `ProviderUnknown`/`ProviderUnavailable` y no se crea nada"): un error ajeno a mitad de un `ensure_*` no
  dice si el recurso quedó creado, así que es un resultado ambiguo, no un bug que se propaga. No cambia el
  comportamiento que ve 04: `ProviderUnknown` en `ensure_*` ya es `503 provider_unavailable` (04 `design.md §4.6`) y
  el reintento reusa por `external_key`.
- **Operación con clave de idempotencia** (`IDEMPOTENCY_KEY_OPERATIONS`): solo las tres de RN-ENG-06. `ensure_*` es
  mutante pero idempotente por `external_key`, sin `idempotency_key` (RN-ENG-06, Q-312).
- **Pedido HTTP mutante** (`mutating` de cada pedido, §3.7 y ADR-0013): se decide por pedido y no por operación,
  porque un `ensure_*` hace primero una lectura (GET de existencia, cuyo timeout es `ProviderUnavailable(timeout)`,
  RN-ENG-12) y después una escritura (POST, cuyo timeout es `ProviderUnknown(timeout)`).
- Todas las demás (`test_connection`, `get_charge`, `find_charge`, `list_*`, `verify_webhook`, `parse_webhook`) son
  lecturas.
Tabla normativa de RN-ENG-13 como datos (un test la compara celda por celda con la spec):

| `Operation` | Capacidad exigida | Gancho(s) que el adaptador implementa |
|---|---|---|
| `TEST_CONNECTION` | ninguna | `_test_connection` (siempre obligatorio) |
| `CREATE_CHARGE` | `METHOD_CAPABILITY[request.method]`: `QR` → `QR_PAYMENT`, `POS` → `POS_PAYMENT` | `_create_charge` |
| `GET_CHARGE`, `FIND_CHARGE` | `PAYMENT_STATUS` | `_get_charge`, `_find_charge` |
| `CANCEL_CHARGE` | `CANCEL_CHARGE` | `_cancel_charge` |
| `REFUND` | `REFUND` | `_refund` |
| `VERIFY_WEBHOOK`, `PARSE_WEBHOOK` | `WEBHOOKS` | `_verify_webhook`, `_parse_webhook` |
| `LIST_STORES`, `LIST_POS`, `ENSURE_STORE`, `ENSURE_POS` | `POS_MANAGEMENT` | `_list_stores`, `_list_pos`, `_ensure_store`, `_ensure_pos` |

`HOOKS_BY_CAPABILITY` es esa última columna por capacidad. **Protocolos por capacidad:** no se crean clases
`typing.Protocol` por capacidad (`SupportsRefund`…). El contrato observable lo da `BaseAdapter` (un solo tipo que
reciben 04/06/07) y la segregación la da la tabla: un adaptador implementa solo los ganchos de lo que declara, y el
registry lo verifica. Un `Protocol` sería una segunda representación de la misma tabla sin un consumidor que tipe
contra él (ADR-0011; ADR-0012 §Opciones).

### 3.4 `BaseAdapter` (`engine/adapter.py`, ADR-0012)
**Atributos de clase** (`ClassVar`; inmutables; el catálogo y la validación de 04 los leen sin instanciar ni
descifrar):

| Atributo | Tipo | Obligatorio | Uso |
|---|---|---|---|
| `provider_code` | `str` | sí | `^[a-z][a-z0-9_]{1,31}$` (cabe en `provider_code varchar(32)` de 04) |
| `display_name` | `str` | sí | catálogo de 04 (`§6.1`) |
| `environments` | `frozenset[ProviderEnvironment]` | sí, no vacío | catálogo de 04 |
| `capabilities` | `frozenset[Capability]` | sí (puede ser vacío) | RN-ENG-02/13 |
| `field_schema` | `FieldSchema` | sí | RF-ENG-06 |
| `field_migrations` | `Mapping[int, FieldMigration]` | por defecto vacío; exactamente `1 … field_schema.version - 1` (1.0.10) | RF-ENG-06, §3.6 |
| `supported_currencies` | `frozenset[str]` | no vacío si declara `QR_PAYMENT`/`POS_PAYMENT` | RN-ENG-14 |
| `charge_expiration` | `DurationRange \| None` | obligatorio con capacidad de cobro | RN-ENG-15 |
| `list_limit` | `int` | por defecto 500 (Q-316); 1…10 000 | tope de `list_stores`/`list_pos` |
| `webhook_max_age` | `timedelta \| None` | obligatorio con `WEBHOOKS` | tolerancia de antigüedad (RN-ENG-09) |
| `http_timeouts` | `HttpTimeouts \| None` | obligatorio si el adaptador usa red (`None` en el Fake) | RNF-ENG-01 |

**Construcción:** `BaseAdapter(context: IntegrationContext)` (firma de 04); guarda `self.context`; no hace red. El
contexto se valida por tipo (`IntegrationContext`).

**Métodos plantilla** (públicos, del motor; `__init_subclass__` lanza `TypeError` si una subclase define alguno):
```python
def test_connection(self) -> ConnectionStatus
def create_charge(self, request: CreateChargeRequest) -> ChargeResult
def get_charge(self, ref: ProviderRef) -> ChargeResult
def find_charge(self, external_reference: str) -> ChargeResult | None
def cancel_charge(self, ref: ProviderRef, idempotency_key: str) -> ChargeResult
def refund(self, ref: ProviderRef, amount: Decimal, idempotency_key: str) -> RefundResult
def verify_webhook(self, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes, now: datetime) -> None
def parse_webhook(self, raw_body: bytes) -> ProviderEvent
def list_stores(self) -> tuple[ProviderStore, ...]
def list_pos(self, store_ref: ProviderRef | None = None) -> tuple[ProviderPos, ...]
def ensure_store(self, request: EnsureStore) -> ProviderRef
def ensure_pos(self, request: EnsurePos) -> ProviderRef
@classmethod
def validate_fields(cls, section: FieldSection, values: Mapping[str, object], *,
                    environment: ProviderEnvironment) -> tuple[FieldIssue, ...]      # puro; por defecto ()
@classmethod
def provider_idempotency_value(cls, idempotency_key: str) -> str                    # puro; por defecto identidad
```
Cada método plantilla hace, en este orden y **sin red** hasta el paso 4:
1. **Capacidad** (RN-ENG-02/13): si falta → `CapabilityNotSupported(capability, operation)`. El gancho no se
   invoca (AC-ENG-02, 12, 16). En `create_charge` la capacidad depende de `request.method`: antes se comprueba que
   `request` es un `CreateChargeRequest` (si no, `ContractValueError`).
2. **Argumentos**: tipos; en `find_charge`, el formato de `external_reference` (RF-ENG-03); `require_idempotency_key`
   (create/cancel/refund); en `refund`, `require_amount(amount)` (`None`, `float`, mal cuantizado, ≤ 0 o > 12 dígitos
   → `ContractValueError`, AC-ENG-17/20); en `create_charge`, `request.currency ∈ supported_currencies` (si no,
   `ProviderValidationError(currency_not_supported)`) y `request.expires_in ∈ charge_expiration` (si no,
   `ProviderValidationError(expiration_out_of_range)`), AC-ENG-18/19; en `verify_webhook`, `raw_body` es `bytes` y
   `now` es *aware* UTC; las claves de `headers` pasan a minúscula, y dos que
   queden iguales se rechazan (`ContractValueError`), porque no se sabe cuál valor se firmó.
3. **Registro**: `run_operation` (`engine/operations.py`) mide la duración y emite `integrations.provider_operation`.
4. **Gancho** del adaptador.
5. **Resultado**:
   - tipo esperado (si no, `AdapterContractError`);
   - postcondiciones baratas: `get_charge` devuelve el `provider_ref` pedido; `find_charge` devuelve `None` o la
     `external_reference` pedida (si hay varios cobros con esa referencia, el gancho no elige: lanza
     `ProviderUnknown(existence_ambiguous)`, Q-333); `create_charge` devuelve la `external_reference` del pedido; `list_*` devuelve a lo
     sumo `list_limit` elementos (si el gancho devuelve más, `ProviderValidationError(too_many_resources)`) y
     `list_pos(store_ref=S)` solo POS de `S`;
   - `cancel_charge` (RN-ENG-19): devuelve el `provider_ref` pedido (si no, `AdapterContractError`, antes de mirar el
     estado; Q-330); resultado `CANCELED`/`EXPIRED`/`FAILED` → se devuelve; `PAID`/`REFUNDED`/
     `PARTIALLY_REFUNDED` → `ProviderRejected(charge_not_cancelable)`; `UNKNOWN` → `ProviderUnknown`; `PENDING` → se
     devuelve tal cual (el proveedor aún no lo informó cerrado; SPEC-06 confirma con `get_charge`). El gancho puede
     además lanzar `ProviderRejected(charge_not_cancelable)` directamente si el proveedor rechaza la cancelación;
   - `refund`: solo el tipo. Si el proveedor informa un monto distinto del pedido, el `RefundResult` se devuelve tal
     cual, con su `refund_ref`; SPEC-06 compara, registra el monto real y alerta (Q-331);
   - `verify_webhook`: el gancho devuelve `None` o lanza. Cualquier otro valor, incluido `False`, es
     `AdapterContractError`: nunca pasa por verificado (C-07);
   - `test_connection` (RF-ENG-07): si el gancho lanza `ProviderAuthError` → `ConnectionStatus(AUTH_INVALID,
     reason=e.reason)`; `ProviderUnavailable`/`ProviderRateLimited` → `ConnectionStatus(UNREACHABLE, reason=e.reason)`
     (un timeout llega como `ProviderUnavailable(timeout)`, por ser lectura); el resto de la taxonomía se propaga
     (Q-425 de 04). El gancho solo devuelve `CONNECTED`: si devuelve `AUTH_INVALID` o `UNREACHABLE` en vez de lanzar,
     es `AdapterContractError` (Q-332), porque el log diría `ok`. Así la conversión es única y toda falla queda como tal;
6. **Excepciones fuera de la taxonomía** (RN-ENG-05, Q-310): primero, un `ContractValueError` que sale del gancho
   (dato del proveedor que no cumple RN-ENG-14/15, §3.5) → `ProviderUnknown(reason=invalid_provider_response)` + alerta,
   en cualquier operación (Q-327 a), AC-ENG-33). El resto: en una operación de `MUTATING_OPERATIONS` (incluida
   `AdapterContractError`) → `ProviderUnknown(reason=adapter_error)` `from None` + log con `alert=True`; en una lectura
   se propagan sin envolver (es un bug).

### 3.5 DTOs (`engine/dto/`, `engine/values.py`)
Todos `@dataclass(frozen=True, slots=True)`, validados en `__post_init__`; un valor inválido lanza
`ContractValueError(ValueError)` con un mensaje fijo que nombra el campo, **nunca** el valor. Ninguno tiene un campo
de cuerpo crudo, `extra` ni `raw` (RN-ENG-18). Campos nuevos, siempre con valor por defecto (RN-ENG-21).

**Invariantes comunes (`values.py`):**
- `require_amount(x)`: `type(x) is Decimal` (ni `int`, ni `float`, ni `str`, ni subclase), finito,
  `x.as_tuple().exponent == -2` (exactamente dos decimales: `1500.5`, `1500.001` y `1500` se rechazan), `x > 0`, a lo
  sumo 12 dígitos (`max_digits=12`). Nunca cuantiza ni redondea (AC-ENG-17).
- `require_currency(x)`: `^[A-Z]{3}$`.
- `require_utc(x)`: `datetime` *aware* con `utcoffset() == 0`; *naive* u otro desplazamiento → error (el adaptador
  convierte, RN-ENG-15).
- `require_idempotency_key(x)`: `^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$` (RN-ENG-06).
- `require_text(x, max_length, pattern=None)`: `str` no vacío, sin caracteres de control. "De control" = categorías
  Unicode Cc, Cf (incluye bidi y zero-width), Zl y Zp (Q-328). Con `pattern`, el texto entero debe coincidir (`fullmatch`).
  Un valor inválido lanza `ContractValueError`, cuyo mensaje nombra el campo pero no el valor (RN-ENG-08).
- `DurationRange(min, max)`: `timedelta` con `0 < min ≤ max`; `contains(d)`. Si no, `EngineConfigurationError` (es una
  declaración del adaptador, como `HttpTimeouts`).
- `HttpTimeouts(connect, read, write, pool)`: cuatro `timedelta` (sin `float` en el motor), obligatorios y > 0; si no, `EngineConfigurationError`.
  Vive acá y no en `engine/http/` para que `BaseAdapter` (T-ENG-11) y el registry (T-ENG-14/T-ENG-15) lo declaren y
  validen sin depender de `httpx` ni de la tarea del cliente (T-ENG-25), que solo lo traduce a `httpx.Timeout`
  (`HttpTimeouts` llega en T-ENG-03; numeración de `tasks.md`).
  *(1.0.9, ADR-0014, T-ENG-34)* Suma un quinto campo obligatorio, `operation: timedelta`: el tope total de **una
  operación del contrato**, con todos sus pedidos. > 0 y ≤ `MAX_OPERATION_TIME` (constante de este módulo:
  `timedelta(seconds=30)`, Q-334 a)); si no, `EngineConfigurationError` con el mensaje `http_timeouts.operation: …`,
  así que el registry rechaza el adaptador al iniciar (AC-ENG-36). No se exige ninguna relación entre `operation` y las
  fases: las fases no se recortan; el tope las corta desde afuera (§3.13).

| DTO | Campos | Invariantes |
|---|---|---|
| `ProviderRef` | `value: str` | 1…128 caracteres imprimibles, sin espacios (cabe en `store_ref`/`provider_ref` `varchar(128)` de 04); `str(ref) == value` |
| `CreateChargeRequest` | `method: ChargeMethod`, `amount: Decimal`, `currency: str`, `external_reference: str`, `idempotency_key: str`, `expires_in: timedelta`, `pos_ref: ProviderRef \| None = None`, `description: str \| None = None` (Q-325 a)) | `require_amount`, `require_currency`, `external_reference` `^[A-Za-z0-9_-]{1,64}$`, `require_idempotency_key`, `expires_in > 0`; `description` ≤ 150 sin caracteres de control (AC-ENG-34) |
| `RefundResult` | `refund_ref: ProviderRef`, `amount: Decimal`, `status: RefundStatus` | `require_amount`; `RefundStatus ∈ {pending, succeeded, failed, unknown}` |
| `ChargeResult` | `provider_ref: ProviderRef`, `external_reference: str`, `status: ProviderStatus`, `amount: Decimal`, `currency: str`, `expires_at: datetime \| None = None`, `refunds: tuple[RefundResult, ...] = ()`, `qr_data: str \| None = None` | monto y moneda **reportados** por el proveedor (RN-ENG-14); `require_utc(expires_at)`; `refund_ref` únicos; `qr_data` ≤ 4096. `ProviderStatus ∈ {pending, paid, canceled, expired, refunded, partially_refunded, failed, unknown}` |
| `ConnectionStatus` | `result: ConnectionResult`, `account_id: str \| None = None`, `reason: ErrorReason \| None = None` | `CONNECTED` ⇔ `account_id` (1…128, sin espacios) y sin `reason`; `AUTH_INVALID`/`UNREACHABLE` ⇒ `reason` y sin `account_id`. `ConnectionResult ∈ {connected, auth_invalid, unreachable}` |
| `ProviderEvent` | `dedup_key: str`, `kind: EventKind`, `provider_ref: ProviderRef \| None`, `account_id: str \| None`, `occurred_at: datetime` | `dedup_key` 1…255; `provider_ref` obligatorio salvo `kind=OTHER`; `require_utc(occurred_at)`; **sin estado** (RN-ENG-17). `EventKind ∈ {charge, refund, other}` |
| `ProviderStore` | `ref: ProviderRef`, `name: str` | `name` 1…255 |
| `ProviderPos` | `ref: ProviderRef`, `name: str`, `store_ref: ProviderRef \| None` | ídem |
| `EnsureStore` | `external_key: str`, `name: str`, `data: Mapping[str, object]` | `external_key` `^[A-Za-z0-9_-]{1,64}$` (las claves `hub…` de 04 tienen 35); `data` se copia a `MappingProxyType` y se excluye de `repr` |
| `EnsurePos` | `external_key: str`, `store_ref: ProviderRef`, `name: str` | ídem |

**Datos del proveedor que no cumplen el contrato (RN-ENG-14/15).** Convertir no es redondear:
`values.provider_amount(x: Decimal) -> Decimal` (para los adaptadores) devuelve `x.quantize(Decimal("0.01"))` **solo
si** el valor no cambia (`"1500.5"` → `1500.50`, centavos enteros `150050` → `1500.50`); si cambiaría (`1500.001`), o
es ≤ 0 o tiene más de 12 dígitos, lanza `ContractValueError`. Lo mismo pasa con una moneda mal formada o una fecha sin
zona que el adaptador no puede convertir. Un `ChargeResult`/`RefundResult` que no se puede construir con lo que
reportó el proveedor **no** queda como excepción fuera de la taxonomía: `run_operation` convierte todo
`ContractValueError` lanzado **dentro del gancho** (los argumentos del llamador ya se validaron antes del gancho, así
que ahí solo puede venir de datos del proveedor) en **`ProviderUnknown(reason=invalid_provider_response)`**, no
`retryable`, con `integrations.provider_alert`, **en lecturas y en escrituras** (Q-327 a), RN-ENG-05). Así el poller de
SPEC-06 recibe un error tipado, no un bug que lo trabe: el cobro sigue en su estado y queda la alerta (qué hace el
poller con él es de SPEC-06). Nunca se redondea ni se completa un valor para "salvar" la respuesta.

El `repr` por defecto de las dataclasses solo muestra campos normalizados; `CreateChargeRequest.description` y
`EnsureStore.data` van con `repr=False` (C-10: no se loguean datos del comercio por accidente).

### 3.6 Esquema de campos (`engine/fields.py`, RF-ENG-06)
```python
class FieldType(StrEnum):    STRING="string"; INTEGER="integer"; BOOLEAN="boolean"; CHOICE="choice"; DECIMAL="decimal"
class FieldSection(StrEnum): CREDENTIALS="credentials"; CONFIGURATION="configuration"; BRANCH_LINK="branch_link"

@dataclass(frozen=True, slots=True)
class FieldSpec:
    name: str                      # ^[a-z][a-z0-9_]{0,63}$
    type: FieldType
    label: str                     # texto para la UI (1…80)
    required: bool = True
    secret: bool = False           # solo STRING y solo en la sección CREDENTIALS (lo valida FieldSchema)
    help_text: str = ""            # ≤ 300
    pattern: str | None = None     # solo STRING; se compila al construir; 04 lo aplica con fullmatch
    max_length: int | None = None  # solo STRING; 1…2048 (04 §7 corta en 2048 si es None)
    choices: tuple[str, ...] = ()  # obligatorio y sin repetidos solo en CHOICE
    min_value: int | Decimal | None = None   # solo INTEGER (int) y DECIMAL (Decimal); min ≤ max
    max_value: int | Decimal | None = None
    decimal_places: int | None = None        # obligatorio solo en DECIMAL; 0…6

@dataclass(frozen=True, slots=True)
class FieldSchema:
    credentials: tuple[FieldSpec, ...] = ()
    configuration: tuple[FieldSpec, ...] = ()
    branch_link: tuple[FieldSpec, ...] = ()
    version: int = 1               # (1.0.10) 1…32767; int, no bool; si no, EngineConfigurationError

@dataclass(frozen=True, slots=True)
class FieldIssue:                  # resultado de validate_fields; nunca lleva el valor
    section: FieldSection
    name: str
    code: Literal["invalid"] = "invalid"
```
Invariantes de `FieldSchema` (al construir): nombres únicos por sección; a lo sumo 32 campos por sección (04 §7);
`secret=True` solo en `credentials` (un campo secreto en `configuration` se guardaría en claro en `jsonb`); en
`credentials`, solo campos `STRING` y `CHOICE`, porque `Credentials.get()` devuelve `str` (Q-329); los parámetros
numéricos o booleanos van en `configuration`. Si no, `EngineConfigurationError`. El registry
exige además que `branch_link` esté vacío si el adaptador no declara `POS_MANAGEMENT`. `DECIMAL` no es dinero: es un
parámetro de configuración y igual viaja como `Decimal` (nunca `float`, C-02); 04 lo serializa como string en el
catálogo.

`validate_fields(section, values, *, environment)` es un validador **puro** de clase para reglas que cruzan campos
(p. ej. que el prefijo de un token coincida con el ambiente): sin red, sin descifrar, sin log; recibe valores en
claro (los del formulario de 04), así que no puede loguearlos ni ponerlos en excepciones. 04 lo llama después de su
validación campo por campo y antes de `test_connection`; cada `FieldIssue` se traduce a `validation_error` con código
`invalid` en ese campo.

**Versión y pasos de migración (1.0.10, Q-452 a) de SPEC-04, ADR-0015).** Quien cambia el esquema de un adaptador
(quita o renombra un campo, lo vuelve obligatorio, le cambia el tipo o lo pasa a secreto) sube `FieldSchema.version` y
agrega el paso desde la versión anterior:
```python
# engine/field_migrations.py (puro: sin Django, sin red, sin log)
StoredValue = str | int | bool | None          # tal como 04 guarda en jsonb; un decimal, como su texto (C-02)
FieldMigration = Callable[[FieldSection, Mapping[str, StoredValue]], Mapping[str, StoredValue]]
class FieldMigrationError(Exception):           # fuera de la taxonomía de IntegrationError (como ContractValueError)
    section: FieldSection; from_version: int; to_version: int
    kind: Literal["step_failed", "invalid_result", "newer_than_adapter"]
    # str()/repr(): "FieldMigrationError section=<s> from=<n> to=<m> kind=<k>"; nunca valores ni el mensaje del paso
def migrate_fields(adapter_cls: type[BaseAdapter], section: FieldSection, values: Mapping[str, StoredValue],
                   *, from_version: int) -> dict[str, StoredValue]
# BaseAdapter (adapter_core.py)
field_migrations: ClassVar[Mapping[int, FieldMigration]] = MappingProxyType({})   # n -> paso de n a n+1
```
- **Un paso por versión, para todas las secciones:** el mismo paso recibe la sección y sus valores, y devuelve la
  sección migrada (o la misma, si esa versión no la toca). Mover un dato de una sección a otra no se admite: es quitar
  uno y agregar otro, y el dato nuevo no puede ser obligatorio si no se deriva de lo guardado (Q-455 a) de 04).
- **Solo valores no secretos:** 04 pasa `configuration`, los no secretos de `credentials` (`public_fields`) y los datos
  del vínculo (Q-453 a) de 04). Los secretos cifrados nunca pasan por un paso: un secreto nuevo o renombrado
  no se migra.
- **`migrate_fields`:** `from_version == version` → copia; `from_version > version` → `newer_than_adapter`; si no,
  aplica `field_migrations[from_version] … field_migrations[version - 1]` en orden. Cada paso recibe un
  `MappingProxyType` de una copia; cualquier `Exception` que lance → `step_failed`. Su mensaje puede llevar valores, así
  que `FieldMigrationError` se lanza **fuera** del bloque `except` (se captura, se anota que falló y el `raise` va
  después del bloque), como `ambiguous_after_write` (T-ENG-34): `raise … from None` solo oculta `__context__` del
  traceback pero lo deja en el objeto, y un `logger.exception` o un `traceback` que lo recorra lo mostraría (`C-06`).
  El error resultante tiene `__cause__` y `__context__` en `None`; un resultado que no es un `Mapping` de nombres válidos (`^[a-z][a-z0-9_]{0,63}$`) a `StoredValue`
  (un `bool` sí; un `float` o un `Decimal`, no) → `invalid_result`. El motor **no** valida contra el esquema actual:
  qué es válido lo decide 04 (`domain/field_validation.py`, RN-INT-28).
- **Los pasos no se borran:** el registry exige la cadena completa desde la 1. Podar pasos viejos necesitaría un ADR
  (versión mínima soportada) después de que SPEC-04 compruebe con `--check` que no queda nada guardado en esas versiones.
- **Pureza:** un paso vive en `providers/<x>/` (p. ej. `providers/<x>/field_migrations.py`) y le alcanzan las reglas de
  arquitectura existentes (AC-ENG-03, AC-ENG-28): no importa red ni otras apps. Además, **un paso no loguea** (ve
  valores guardados y un log los sacaría del paso): es regla de contrato y la suite la verifica corriendo cada paso de
  la cadena con la muestra del harness bajo captura de logs (`logging` y `structlog`); si el paso emite algún registro,
  falla (`T-ENG-38`). Un log que solo se emite con otros datos no se detecta: esa parte queda como regla documentada y
  de revisión.
- **Suite de contrato (§9):** el harness da una muestra guardada por versión y la suite la lleva a la actual con
  `current_section` de 04; es la verificación con datos de "toda versión tiene su migración" (la del registry es solo
  estructural).
- **Adaptador de prueba:** `backend/tests/fakes/field_migrations.py` arma, con `fake_adapter_class(field_schema=...,
  field_migrations=...)`, uno en la versión 3 (1→2 renombra un campo de `configuration` y uno no secreto de
  `credentials`; 2→3 agrega uno de `configuration` con un valor derivado) más variantes rotas (paso que lanza, resultado
  con `float`); lo usan los tests de 03 y de 04. El `FakeAdapter` queda en la versión 1 y sin pasos.

### 3.7 Errores (`engine/errors.py`)
```python
class ErrorReason(StrEnum)          # cerrado; todos ≤ 48 caracteres (caben en connection_reason varchar(48) de 04)
class IntegrationError(Exception):
    retryable: ClassVar[bool]; default_reason: ClassVar[ErrorReason]
    def __init__(self, *, provider_code: str, reason: ErrorReason | None = None,
                 provider_error_code: str | None = None) -> None
    # str()/repr(): "<Clase> provider=<code> reason=<reason>"; nunca texto del proveedor ni cuerpo
```
| Clase | `retryable` | `reason` por defecto | Otros `reason` que usa el motor |
|---|---|---|---|
| `ProviderAuthError` | no | `provider_auth_error` | — |
| `ProviderValidationError` | no | `provider_validation` | `idempotency_conflict` (con alerta), `too_many_resources`, `pos_store_mismatch`, `currency_not_supported`, `expiration_out_of_range`, `webhook_unparseable`, `pos_ref_required` (Q-325) |
| `ProviderRejected` | no | `provider_rejected` | `charge_not_cancelable` |
| `ProviderNotFound` | no | `provider_not_found` | — |
| `ProviderUnavailable` | **sí** | `provider_unavailable` | `timeout`, `connection_failed`, `response_unreadable` |
| `ProviderRateLimited` | **sí** | `provider_rate_limited` | — (lleva `retry_after: timedelta \| None`) |
| `ProviderUnknown` | no | `provider_unknown` | `timeout`, `adapter_error` (con alerta), `existence_ambiguous`, `response_unreadable`, `invalid_provider_response` (con alerta, Q-327) |
| `CapabilityNotSupported` | no | `capability_not_supported` | — (lleva `capability`, `operation`) |
| `WebhookVerificationError` | no | `webhook_signature_invalid` | `webhook_too_old` |

- `ProviderUnknown` **no** es `retryable`: la spec lo separa de los dos reintentables y RN-ENG-11 prohíbe el reintento
  a ciegas; el camino (misma clave y cuerpo, o `find_charge`/`get_charge`) lo decide SPEC-06 por la clase, no por la
  bandera.
- *(1.0.9, Q-335 a))* Dentro de una operación en la que ya salió un pedido que escribe y después empezó otro, ninguna
  operación termina en `ProviderUnavailable` ni `ProviderRateLimited`: el método plantilla (`adapter_core.run_hook`)
  los convierte con `ambiguous_after_write(error)` (en este archivo) en `ProviderUnknown`, mismo `reason` si está en
  la columna de `ProviderUnknown` de esta tabla, si no el de defecto. Vale para lo que lanza el cliente, lo que lanza
  `EngineResponse.json()` y lo que lanza el adaptador. Detalle en §3.13.
- `provider_error_code`: opcional, `^[A-Za-z0-9_.:-]{1,64}$`; si el adaptador pasa otra cosa se descarta (`None`)
  para que ningún texto libre del proveedor llegue a un error o a un log.
- Fuera de la taxonomía (no heredan de `IntegrationError`): `ProviderNotRegistered(LookupError)` (lleva
  `provider_code`), `ContractValueError(ValueError)` (DTO o argumento inválido: bug del llamador),
  `EngineConfigurationError(Exception)` (adaptador o cliente mal declarado; el loader la convierte en
  `ImproperlyConfigured` nombrando la clase) y `AdapterContractError(Exception)` (postcondición violada: bug del
  adaptador).

### 3.8 Registry y carga (`engine/registry.py`, `engine/loading.py`)
```python
class ProviderRegistry:
    def register(self, adapter_cls: type[BaseAdapter]) -> None   # valida (abajo) o EngineConfigurationError
    def get(self, provider_code: str) -> type[BaseAdapter]       # ProviderNotRegistered si no está
    def codes(self) -> frozenset[str]
def get_registry() -> ProviderRegistry                           # instancia del proceso, poblada en ready()
```
`register` rechaza, con un mensaje que nombra la clase y el código (AC-ENG-15): subclase que no es de `BaseAdapter`;
`provider_code` inválido o repetido (AC-ENG-01); atributo de clase faltante o de tipo incorrecto (`capabilities` no
`frozenset[Capability]`, `field_schema` no `FieldSchema`…); `QR_PAYMENT`/`POS_PAYMENT` sin `PAYMENT_STATUS`
(RN-ENG-13); capacidad de cobro sin `supported_currencies` o sin `charge_expiration`; `WEBHOOKS` sin
`webhook_max_age`; un gancho de `HOOKS_BY_CAPABILITY` de una capacidad declarada sin implementar (o
`_test_connection`); `branch_link` no vacío sin `POS_MANAGEMENT`; un esquema que no se pudo construir; *(1.0.10)*
`field_migrations` que no es un `Mapping`, cuyas claves no son exactamente `1 … field_schema.version - 1` o con un valor
que no es invocable (mensaje: `field_migrations must have one step for each version from 1 to N-1`, sin contenido).

`load_providers()`, que lee `settings.INTEGRATIONS_PROVIDERS` al llamarla (único archivo del motor que importa Django: `settings`,
`import_string`, `ImproperlyConfigured`, `apps.common.feature_flags.REGISTRY`): arma un registry **nuevo**, importa
cada ruta, exige que `INTEGRATIONS_PROVIDER_<CODE.upper()>` exista en `feature_flags.REGISTRY` (AC-ENG-29) y recién al
final reemplaza la instancia del proceso. Cualquier error → `ImproperlyConfigured` y el proceso no arranca (gunicorn,
Celery y `manage.py`: se llama desde `IntegrationsConfig.ready()`, antes de `require_keyring()`).

- **Rutas por settings, no imports:** el motor nunca escribe `import apps.integrations.providers.x`; la ruta es un
  string en `config/settings/*.py`, así que la regla AC-PLT-14 sigue sin excepciones y `ADAPTER_IMPORT_ALLOWLIST`
  queda vacía (se corrige su comentario, que esperaba una entrada del registry).
- `config/settings/base.py`: `INTEGRATIONS_PROVIDERS: tuple[str, ...] = ()`; `dev.py`:
  `("apps.integrations.providers.fake.adapter.FakeAdapter",)`; `test.py`: `()` (los tests registran con
  `registry_override`); `prod.py`: no agrega nada (SPEC-05 agrega MP en `base.py`). No se lee del entorno: un
  despliegue no puede registrar un adaptador por variable.
- El flag `INTEGRATIONS_PROVIDER_FAKE` se agrega al `REGISTRY` en la tarea del loader. Que el `fake` registrado haga
  fallar el arranque en `prod`, y qué hace 04 con un provider apagado o desregistrado, sigue en 04 (`checks.py`,
  Q-422).

### 3.9 `FakeAdapter` (`providers/fake/`, RF-ENG-05)
- **Clase por defecto:** `provider_code="fake"`, `display_name="Proveedor de prueba"`, ambos ambientes, las siete
  capacidades, `supported_currencies={"ARS"}`, `charge_expiration=DurationRange(30 s, 3 h)`, `list_limit=500`,
  `webhook_max_age=5 min`, `http_timeouts=None` (no hace red). Esquema por defecto: credenciales `api_token`
  (secreto, obligatorio, `pattern=fake-[A-Za-z0-9-]{4,64}`) y `webhook_secret` (secreto, opcional); configuración
  `statement_label` (string ≤ 22, opcional), `max_items` (integer 1…100, opcional), `amount_hint` (decimal 0…100,
  2 decimales, opcional); vínculo `location` (string, obligatorio). Solo valores sintéticos (`fake-secret-…`).
  Así queda al terminar `T-ENG-22`: `register` rechaza una capacidad sin ganchos, así que cada una entra, con los
  atributos que exige (`location` con `POS_MANAGEMENT`), en la tarea que trae los suyos.
- **Variantes:** `variants.fake_adapter_class(**overrides) -> type[FakeAdapter]` crea una subclase con otro
  `provider_code`, capacidades, esquema, monedas, rango, tope o tolerancia. Así cada AC usa un Fake con atributos de
  clase **fijos** (inmutables, RN-ENG-02) en vez de mutar el Fake.
- **Estado:** `world.py::FakeWorld`, en memoria, por proceso, compartido entre instancias (04 construye un adaptador por
  operación). La cuenta no se guarda, se deriva del token: `"fake-acct-" + sha256(token)[:12]`. Guarda cobros por
  `provider_ref`, índice por `external_reference` y por valor de idempotencia, Stores/POS por `external_key`, y una
  cola de **guiones** por operación (`world.script(Operation, Outcome)`), que los tests cargan. `reset()` en un fixture
  `autouse` de los tests que lo usan.
- **Registro de operaciones:** `world.operations: list[OperationRecord(operation, mutating, idempotency_value,
  provider_ref, created: bool)]`; nunca guarda credenciales ni el pedido completo. `test_connection` no registra
  mutaciones (AC-ENG-11).
- **Lo que simula** (cada ítem de RF-ENG-05 → guion o variante): éxito; rechazo (`ProviderRejected`); timeout ambiguo
  en `create_charge` que **creó** o **no creó** el cobro (`ProviderUnknown(timeout)`); duplicado (misma clave y cuerpo
  → mismo `ChargeResult`, sin segundo cobro, AC-ENG-06; misma clave con otro cuerpo → `idempotency_conflict`);
  `find_charge`, con `existence_ambiguous` si hay varios cobros con la misma referencia (Q-333); devoluciones reflejadas en `get_charge`; monto mayor que el devolvible → `ProviderRejected`; cancelación
  según el estado; monto reportado distinto del pedido; vencimiento propio (`expires_at`); recurso existente con la
  misma `external_key` (otros datos u otro Store) y consulta de existencia que falla (`ProviderUnavailable(timeout)`
  o `ProviderUnknown(existence_ambiguous)`); avisos con `dedup_key` y `account_id` elegidos; una excepción fuera de la
  taxonomía; y los tres resultados de `test_connection` con la cuenta elegida.
- **Sin guion (modo dev):** `test_connection` da `CONNECTED` con la cuenta derivada del token, salvo tokens que
  empiezan con `fake-auth-invalid` (el gancho lanza `ProviderAuthError` → `AUTH_INVALID`) o `fake-unreachable` (lanza
  `ProviderUnavailable(timeout)` → `UNREACHABLE(timeout)`). Un guion también lanza el error (Q-332). Sirve a la
  validación manual de la UI de 04 antes de SPEC-05.
- **Cuerpo crudo:** el Fake arma sus DTOs desde un `dict` que imita la respuesta del proveedor e incluye un campo
  marcador que el contrato no normaliza; el test de AC-ENG-23 verifica que el marcador no aparece en ningún campo ni
  `repr`.
- **Webhooks (`webhooks.py`):** firma HMAC-SHA256 sobre `timestamp + "." + raw_body` con `webhook_secret`, headers
  `x-fake-signature` y `x-fake-timestamp`; `verify` compara en tiempo constante y rechaza un `timestamp` más viejo que
  `webhook_max_age` respecto de `now`; `dedup_key` = `sha256(event_id)` del cuerpo, igual en un reenvío (AC-ENG-22).

### 3.10 Fronteras verificadas por arquitectura
- **AC-ENG-03:** la regla existente de AC-PLT-14 (nada fuera de `providers/<x>/` importa `providers.<x>`) más una
  regla nueva para `engine/`: no importa `apps.integrations.{models,services,selectors,api,domain}`, ni `django.db`,
  ni `providers`; `django.*` solo en `engine/loading.py`; `httpx` solo en `engine/http/`.
- **AC-ENG-28 (`network_rules.py`):** un archivo de `apps/integrations/providers/**` solo puede importar: la stdlib
  **sin** módulos de red (`socket`, `ssl`, `http`, `urllib.request`, `ftplib`, `smtplib`, `asyncio` streams, etc.,
  lista cerrada en la regla), `apps.integrations.engine` y su submódulos, su propio paquete, y las entradas de
  `PROVIDER_SDK_ALLOWLIST` (vacía; cada entrada cita su ADR, RN-ENG-20/C-13). Detecta también `importlib`/`__import__`
  con literal, como AC-PLT-14. Así quedan prohibidos `httpx`, `requests`, `urllib3`, `aiohttp`, cualquier SDK de
  proveedor, `django.*` y `apps.*` ajenos (RN-ENG-03: el adaptador no ve la BD).

### 3.11 Observabilidad (`C-16`, RNF-ENG-02, `C-06`)
Logger `apps.integrations.engine` (structlog; `request_id`/`task_id` y `organization_id` ya ligados por SPEC-00/02).

| Evento | Nivel | Campos |
|---|---|---|
| `integrations.provider_request` (`http/logging.py`, uno por pedido HTTP) | info / warning si falla | `provider_code`, `operation`, `http_method`, `route` (la **plantilla** que pasa el adaptador, p. ej. `/v1/orders/{id}`; nunca la URL ni la query), `mutating`, `http_status`, `duration_ms`, `outcome` (`ok`/`error`), `reason`, `provider_error_code`, `idempotency_key`, `integration_id` |
| `integrations.provider_operation` (`operations.py`, uno por operación del contrato) | info / warning | `provider_code`, `operation`, `outcome`, `reason`, `duration_ms`, `idempotency_key`, `integration_id` |
| `integrations.provider_alert` | error, `alert=True` | `provider_code`, `operation`, `reason` (`adapter_error`, `idempotency_conflict`, `invalid_provider_response`), `error_type` (nombre de la clase), `frames` (`archivo:línea:función` del traceback, **sin** mensaje de la excepción), `integration_id` |

Nunca: cuerpos, headers, URL con query, credenciales, `configuration`, nombres de campos del esquema, `description`,
`data` de `EnsureStore`, ni el mensaje de una excepción ajena (puede repetir el pedido). Nombres de campo según
`context/08 §6`: `reason` (no `code`), `http_status`/`outcome` (no `state`), `provider_error_code` (no termina en
`code` exacto). `idempotency_key` no es secreta (su nombre compacto no cae en la redacción; un test lo fija).

### 3.12 Interfaz consumida por SPEC-04: confirmación pieza por pieza
Contra `specs/04-integration-management/design.md §3.6`. **C** = se confirma igual; **Δ** = cambio a aplicar en 04
§3.6 con Historial (no se edita acá).

| # | Pieza de 04 §3.6 | Diseño de 03 | |
|---|---|---|---|
| 1 | Importar solo de `apps.integrations.engine` | igual; `__init__.py` con `__all__` | C |
| 2 | `ProviderRegistry.get(code) -> type[BaseAdapter]`, `.codes() -> frozenset[str]` | métodos de **instancia**: `get_registry().get(code)`, `.codes()`; `get` de un código no registrado lanza **`ProviderNotRegistered`** | Δ |
| 3 | `BaseAdapter.capabilities: frozenset[Capability]` | igual; siete valores, en minúscula (`qr_payment`…), **sin** `card_payment`/`settlements` (Q-319) | C + Δ (valores) |
| 4 | `.field_schema: FieldSchema(credentials, configuration, branch_link)` | igual; invariantes nuevas: `secret` solo en `credentials`, `branch_link` vacío sin `POS_MANAGEMENT`, ≤ 32 campos por sección | C + Δ (invariantes) |
| 5 | `FieldSpec(name, type ∈ {string, integer, boolean, choice}, required, secret, pattern, max_length, choices, help_text, label)` | suma tipo **`decimal`**, **`min_value`/`max_value`** (integer/decimal) y **`decimal_places`** (decimal); orden de campos y valores por defecto de §3.6; `pattern` con `fullmatch`; `max_length` ≤ 2048 | Δ |
| 6 | (no está) | **`validate_fields(section, values, *, environment) -> tuple[FieldIssue, ...]`**, puro, de clase (Q-314) | Δ (nuevo) |
| 7 | (está en 04 §6.1, no en §3.6) | atributos de clase **`display_name`** y **`environments`** para el catálogo | Δ (nuevo en §3.6) |
| 8 | Atributos de clase; el catálogo no instancia ni descifra | igual | C |
| 9 | `BaseAdapter(context: IntegrationContext)` | igual | C |
| 10 | `IntegrationContext(integration_id, organization_id, environment, credentials: Credentials, configuration: Mapping)` | suma **`account_id: str \| None`** (Q-315); `environment: ProviderEnvironment` (mismos valores que `IntegrationEnvironment`, un test lo compara); `configuration` de solo lectura | Δ |
| 11 | `Credentials` de `repr` redactado | además **no serializable** (pickle/JSON fallan) y **no es `Mapping`**: `Credentials(values)`, `.get(name) -> str`, `.names()`. 04 la arma con los campos secretos descifrados **y** los no secretos de `public_fields` (todo lo de la sección `credentials`) | Δ |
| 12 | `test_connection() -> ConnectionStatus(result ∈ {CONNECTED, AUTH_INVALID, UNREACHABLE}, account_id, reason)` | igual; `ConnectionResult` con valores en minúscula; invariantes de §3.5; la conversión `ProviderAuthError`→`AUTH_INVALID` y `Unavailable`/`RateLimited`→`UNREACHABLE` la hace el motor; el resto se lanza (Q-425) | C |
| 13 | `list_stores() -> list[ProviderStore(ref, name)]` | devuelve **`tuple`**; tope `list_limit` → `ProviderValidationError(too_many_resources)` | Δ (tipo, tope) |
| 14 | `list_pos() -> list[ProviderPos(ref, name, store_ref)]` | **`list_pos(store_ref: ProviderRef \| None = None) -> tuple[...]`** (Q-316); `ProviderPos.store_ref` puede ser `None`; 04 §4.6 pasa la `store_ref` del vínculo en vez de filtrar | Δ |
| 15 | `ensure_store(EnsureStore(external_key, name, data)) -> ProviderRef` | igual; reusa sin modificar (RN-ENG-12); consulta fallida → `ProviderUnavailable`/`ProviderUnknown(existence_ambiguous)` | C |
| 16 | `ensure_pos(EnsurePos(external_key, store_ref, name)) -> ProviderRef` | igual; POS existente de otro Store → **`ProviderValidationError(reason=pos_store_mismatch)`** | C + Δ (reason) |
| 17 | Sin `POS_MANAGEMENT` → `CapabilityNotSupported` sin red | igual, lo hace el motor antes del gancho | C |
| 18 | `reason` estables: `provider_auth_error`, `provider_validation`, `provider_rejected`, `provider_not_found`, `provider_unavailable`, `provider_rate_limited`, `provider_unknown`, `timeout` | se confirman como `reason` por defecto; se suman los de §3.7. 04 tiene que mapear los que pueden llegarle: `too_many_resources` y `pos_store_mismatch` (→ `409 provider_rejected`, cuyo `reason` cerrado no los incluye hoy), `existence_ambiguous`, `connection_failed`, `response_unreadable` (→ `503`) | Δ |
| 19 | Flag `INTEGRATIONS_PROVIDER_<CODE>` en `feature_flags.REGISTRY`; `checks.py` falla si falta | la falta la detecta **el loader del motor** en `ready()` (RF-ENG-01); `checks.py` de 04 conserva "fake en `prod`" | Δ (dónde) |
| 20 | En `test`, el Fake se registra con un fixture que registra su flag | `backend/tests/fakes/engine.py::registry_override(FakeAdapter)`; el flag `INTEGRATIONS_PROVIDER_FAKE` lo agrega a `REGISTRY` la tarea del loader (§3.8) | C |
| 21 | En `dev`, detrás de `INTEGRATIONS_PROVIDER_FAKE` | `dev.py` registra el Fake en `INTEGRATIONS_PROVIDERS`; el flag lo agrega el motor | C |

### 3.13 Tope total por operación y `timeout` del servidor (1.0.9, RNF-ENG-01, ADR-0014)
**Problema (H-1 de SPEC-04):** los timeouts de `httpx` son por fase; un proveedor que manda un byte antes de que venza
`read` no se corta nunca (la sonda de 04 `verification.md §5.6` tardó 6,03 s con 1 s por fase y dio `conectada`). Una
operación puede además hacer varios pedidos. Y gunicorn no fija `timeout` (rige el default de 30 s).

**Declaración (`engine/values.py`, T-ENG-34).** `HttpTimeouts.operation` (§3.5) y `MAX_OPERATION_TIME: timedelta`
= `timedelta(seconds=30)` (Q-334 a), 2026-12-22). El Fake sigue con `http_timeouts=None` (no hace red, no tiene tope).

**Alcance (`engine/deadline.py`, T-ENG-34).** Sin `httpx` ni Django:
```python
@dataclass(slots=True)
class _WriteMark:                                 # celda mutable, una por operación de más afuera
    pending: bool = False                         # terminó un pedido que escribe (y no fue "no salió")
    sent: bool = False                            # y después empezó otro pedido de la operación

@dataclass(frozen=True, slots=True)
class _Scope: deadline: float; write: _WriteMark   # lo que guarda el ContextVar

def operation_deadline(timeouts: HttpTimeouts | None) -> AbstractContextManager[None]
    # abre el alcance de la operación: límite = time.monotonic() + timeouts.operation;
    # sin alcance previo crea un _WriteMark nuevo; con uno abierto queda el límite más cercano y REUSA el mismo
    # _WriteMark (no lo copia); con None no abre nada; al salir restaura el anterior (ContextVar.reset),
    # también si el gancho lanza
def remaining() -> float | None   # segundos hasta el límite (puede ser <= 0); None si no hay alcance abierto
def note_write() -> None          # pending = True; sin alcance, no hace nada
def begin_request() -> None       # si pending: sent = True; sin alcance, no hace nada
def write_sent() -> bool          # sent; False sin alcance abierto
```
`adapter_core.run_hook` envuelve `run_operation` en `operation_deadline(type(adapter).http_timeouts)`: el método
plantilla es del motor (ADR-0012), así que **toda** operación de todo adaptador queda cubierta sin que el adaptador
haga nada. El `ContextVar` aísla hilos (gunicorn *gthread*) y no cruza a Celery (no se serializa).

**Cuándo cuenta una escritura (no bloqueante del `reviewer` sobre `0c5d56f`).** El primer pedido que escribe se
clasifica con la regla vigente (Q-326 a)) y **recién después** cuenta para la operación: `note_write()` al terminar y
`begin_request()` al empezar el pedido **siguiente**, que es cuando `write_sent()` pasa a verdadero. Así, un 429 o un
5xx de ese mismo pedido, un cuerpo ilegible de su respuesta o un "no procesado" que el adaptador traduzca de su
respuesta (RN-ENG-05, con evidencia en fixtures) conservan su clasificación: no hubo una escritura **anterior** que
pudiera haber cambiado algo. Desde el pedido siguiente, todo error reintentable de la operación se convierte (abajo).
Una segunda escritura sí ve la primera como anterior.

**Conversión tras una escritura (Q-335 a), un único punto: `adapter_core.run_hook`).** `run_hook` pasa a
`run_operation` el gancho envuelto: si el gancho lanza un `IntegrationError` reintentable (`ProviderUnavailable`,
`ProviderRateLimited`) y `write_sent()` es verdadero, se relanza `errors.ambiguous_after_write(error)` `from None`:
`ProviderUnknown`, no `retryable`, con el mismo `reason` si está en la lista de `ProviderUnknown` (§3.7) y si no el de
defecto (un 429 pierde `retry_after`). Va **dentro** de `run_operation`, así que el log `provider_operation` muestra la
clase final; el `provider_request` de cada pedido muestra la clasificación del pedido, sin conversión. Cubre los tres
caminos por los que un error reintentable sale del gancho después de una escritura: el que lanza
`EngineHttpClient.request`, el que lanza `EngineResponse.json()` cuando el adaptador decodifica el cuerpo después de que
`request()` devolvió, y el que lanza el propio adaptador. El cliente **no** convierte la fila 4 (sin doble conversión ni
dos lugares que mantener); sí clasifica las filas 1 y 2, porque ahí decide él que el pedido no salió.
`ambiguous_after_write` vive en `engine/errors.py`, no en `engine/http/`: `adapter_core` no importa `httpx`.

**Operaciones anidadas y la marca (no bloqueante 1 del `reviewer` de #296).** `ContextVar.reset` restaura el
`_Scope` anterior al salir de una operación anidada; si la marca estuviera copiada en cada `_Scope`, una escritura de la
anidada se perdería para la de afuera. Opción elegida: **celda mutable compartida** (`_WriteMark`) por toda la cadena
de alcances, creada por el de más afuera. Se descartó propagar la marca hacia afuera al salir: exige código en cada
salida, también cuando el gancho lanza, y un olvido pierde la marca; con la celda compartida no hay ese camino, y
`reset` sigue restaurando el límite del alcance de afuera. Hilos distintos no comparten celda (cada uno abre su
propio alcance en su propio contexto).

**Aplicación (`engine/http/client.py`, T-ENG-35).** En `request(...)`, después de validar el pedido y antes de enviar:
0. `begin_request()` (una escritura anterior de la operación pasa a contar, ver arriba).
1. `restante = remaining()`; si es `None` (cliente usado fuera de una operación), `restante = timeouts.operation`.
2. Si `restante ≤ 0`: el pedido **no sale** (no se llama al transporte); se loguea (`provider_request`,
   `http_status=None`) y se lanza el error "no salió" de la tabla de abajo.
3. Si no: el pedido corre en un `httpx.AsyncClient` con las **mismas fases declaradas** (no se recortan) y las mismas
   opciones (`follow_redirects=False`, `trust_env=False`, TLS verificado, tope de 1 MiB), dentro de
   `asyncio.timeout(restante)`, en un *event loop* nuevo. La interfaz pública sigue síncrona.
4. Al terminar un pedido que escribe, si **no** terminó en "no salió" (filas 1 y 2 de la tabla), se llama
   `note_write()`: cualquier respuesta, un timeout en curso o un cuerpo ilegible cuentan como "pudo salir".
5. Si el hilo ya tiene un *loop* corriendo (`asyncio.get_running_loop()` no falla): `AdapterContractError` antes de
   enviar (el motor es solo para código síncrono; hoy nadie lo llama desde *async*).

**Event loop (T-ENG-35).** `loop = asyncio.new_event_loop()` → `loop.run_until_complete(envío)` → en `finally`:
cancelar las tareas que queden (`asyncio.all_tasks(loop)`, `cancel()` y `run_until_complete(gather(...,
return_exceptions=True))`), `loop.run_until_complete(loop.shutdown_asyncgens())` y `loop.close()`. **Sin**
`asyncio.run` ni `shutdown_default_executor()`: esperarían al hilo de un `getaddrinfo` colgado y estirarían el tope.
`loop.close()` apaga el *executor* sin esperar; ese hilo sigue vivo hasta que el sistema suelte el DNS, y como
`ThreadPoolExecutor` une sus hilos al salir del intérprete, **un DNS colgado puede demorar la salida ordenada del
worker** (gunicorn o Celery) hasta ese tiempo; no demora la respuesta. Dentro de la corrutina **no se toca Django** (ni
ORM, ni settings, ni logging que lea la BD): solo `httpx`; el log `provider_request` se emite fuera, ya en el hilo
síncrono.

**Clasificación** (sin `ErrorReason` nuevo; `http/errors.py` no cambia de tabla, solo recibe el caso del tope y la
regla de "después de una escritura"):

| Qué pasa | ¿Salió este pedido? | Sin escritura previa en la operación | Con `write_sent()` (ya salió una escritura) |
|---|---|---|---|
| 1. El tope ya estaba agotado (paso 2) | no | `ProviderUnavailable(connection_failed)` (lectura o escritura) | `ProviderUnknown(timeout)`, no `retryable` |
| 2. `httpx.ConnectError`/`ConnectTimeout`/`PoolTimeout` (fase declarada, antes de vencer el tope) | no | `ProviderUnavailable(connection_failed)` (regla vigente, Q-326 a)) | `ProviderUnknown(timeout)`, no `retryable` |
| 3. Vence el tope (`TimeoutError` de `asyncio.timeout`) con el pedido en curso, **en cualquier fase**, también durante la conexión | puede | lectura: `ProviderUnavailable(timeout)`; escritura: `ProviderUnknown(timeout)` | `ProviderUnknown(timeout)` |
| 4. Resto reintentable (5xx, 429, timeout de fase, cuerpo ilegible también al decodificar con `.json()`, y el `ProviderUnavailable`/`ProviderRateLimited` que lance el adaptador) | puede | tabla vigente de §3.7/ADR-0013 (el cliente lanza esa clase) | `ProviderUnknown`, no `retryable` (Q-335 a), RN-ENG-05), convertido **en `run_hook`**, no en el cliente: `reason` `timeout` o `response_unreadable` si venía con él; si no, el de defecto (`provider_unknown`; un 429 pierde `retry_after`) |
| 5. 1xx–4xx que no son error del cliente (el adaptador traduce los 4xx) | sí | sin cambio | sin cambio |

- Ante la duda el pedido se trata como enviado: "no salió" solo con la evidencia de las filas 1 y 2.
- **Por qué la columna derecha (RN-ENG-11):** `run_operation` deja pasar los `IntegrationError`, así que lo que lanza el
  último pedido es el resultado de la operación. Si un POST ya salió y el pedido siguiente no sale, un
  `connection_failed` reintentable haría repetir a ciegas una operación que ya pudo crear algo; lo mismo un 503 o un 429
  de un GET posterior (fila 4, Q-335 a)). Las filas 1 y 2 las clasifica el cliente (sabe que el pedido no salió); la
  fila 4 la convierte un único punto, `adapter_core.run_hook` con `errors.ambiguous_after_write`, para que nada que
  salga del gancho se le escape (ver "Conversión tras una escritura"); los adaptadores no hacen nada.
- **Por qué las fases no se recortan (ADR-0014):** con el tope abierto antes que el `fail_after` de `httpcore`, una
  fase recortada al mismo restante pierde casi siempre la carrera, y un pedido que nunca salió quedaría como
  `ProviderUnknown` de forma no determinista. Sin recorte, la fila 3 se aplica siempre que vence el tope (incluso
  durante la conexión: se acepta un `ProviderUnknown` de más, nunca un `connection_failed` falso), y la fila 2 solo
  cuando vence la fase declarada antes que el tope. Si las dos vencen casi juntas, cualquiera de las dos
  clasificaciones es verdadera; los tests usan escenarios sin empate.

El log `provider_request` sale con el `reason` de la tabla y la duración real; el de la operación, igual que hoy.

**Hook de test.** `replace_transport` pasa a recibir `httpx.AsyncBaseTransport | None`. `httpx.MockTransport`
implementa las dos interfaces, pero **un test que arma una respuesta con un iterador síncrono** (`content=iter(...)`,
p. ej. `backend/tests/integrations/engine/http/test_client_config.py`) falla con `AsyncClient` y pasa a un iterable
asíncrono o a `bytes`. Un cuerpo que gotea se simula con `httpx.Response(200, content=<generador asíncrono con
asyncio.sleep>)`; un transporte propio de test (p. ej. el que grabe pedidos en la suite de contrato de SPEC-05)
implementa `handle_async_request`.

**Servidor (`backend/config/gunicorn.conf.py`, SPEC-00; T-ENG-36).** `timeout = 45` explícito (Q-334 a)), con un
comentario que cita RNF-ENG-01 y este apartado. El archivo **no** importa el motor (cargaría `apps.integrations` en el
*master* y rompería la regla de recarga que documenta su docstring): el valor es un literal y un test lo ata, ejecutando
el archivo como `test_RN_PLT_05_gunicorn_logging.py` (`runpy`), con
`timeout ≥ (MAX_OPERATION_TIME + SERVER_MARGIN).total_seconds()`, donde `SERVER_MARGIN = timedelta(seconds=15)`
(Q-334 a)) vive en el test junto a su justificación (trabajo propio de la request de 04, `04 design.md §6.3`). Con `workers`
*sync* (producción) gunicorn mata al worker que se pase; con *gthread* (override de dev, `infra/README.md`) el `timeout`
no corta pedidos en curso y la cota real es el tope del motor. Un `--timeout` en `GUNICORN_CMD_ARGS` queda fuera del
test (se documenta en el comentario).

**Celery.** Hoy ninguna tarea llama al motor. Las de SPEC-06/07 que lo hagan fijan su `time_limit` por encima de
`MAX_OPERATION_TIME` (§11.4); el tope del motor ya garantiza que la llamada termina.

**Fuera de alcance:** un tope por request HTTP entera de 04 (hoy cada request de 04 invoca una sola operación del
motor por `provider_session`, 04 §3.7; si una llegara a invocar varias, su presupuesto es asunto de 04); el timeout del servidor de Next.js hacia el backend.

## 4. Flujos principales

### 4.1 `create_charge` (camino feliz y errores)
```mermaid
sequenceDiagram
  participant S06 as SPEC-06 (fuera de transacción, en provider_session de 04)
  participant B as BaseAdapter.create_charge (motor)
  participant H as _create_charge (adaptador)
  participant C as EngineHttpClient
  participant P as Proveedor
  S06->>B: CreateChargeRequest (Decimal validado al construir)
  B->>B: capacidad por método · moneda declarada · rango de vencimiento · clave UUID
  alt falta capacidad / moneda / rango
    B-->>S06: CapabilityNotSupported / ProviderValidationError (sin red)
  end
  B->>H: request
  H->>C: POST (Idempotency = provider_idempotency_value(clave)), mutating=True
  C->>P: un solo pedido, con timeouts
  alt 2xx
    P-->>C: cuerpo
    C-->>H: EngineResponse (sin cuerpo en repr)
    H-->>B: ChargeResult (monto/moneda reportados)
    B->>B: external_reference coincide · log provider_operation
    B-->>S06: ChargeResult
  else timeout después de enviar o 5xx (escritura)
    C-->>S06: ProviderUnknown(timeout | provider_unknown) — no retryable
  else conexión rechazada antes de enviar
    C-->>S06: ProviderUnavailable(connection_failed) — retryable
  else 429
    C-->>S06: ProviderRateLimited(retry_after)
  end
```
Tras `ProviderUnknown`, SPEC-06 sigue RN-ENG-11: misma clave y mismo cuerpo, o `find_charge(external_reference)`
primero si la clave pudo expirar; con `ProviderRef`, `get_charge`. Si `find_charge` da
`ProviderUnknown(existence_ambiguous)`, SPEC-06 alerta y no crea nada (Q-333).

### 4.2 Capacidad faltante y excepción ajena
- `refund` sobre un adaptador sin `REFUND` → `CapabilityNotSupported` en el paso 1; el gancho no se llama; el
  transporte de prueba falla si se lo usa (AC-ENG-02).
- `_refund` lanza `KeyError` → `ProviderUnknown(adapter_error)` + `integrations.provider_alert`. `_get_charge` lanza
  `KeyError` → se propaga igual (AC-ENG-25).

### 4.3 `test_connection` (04)
`_test_connection` lee la cuenta (GET) → `ConnectionStatus(CONNECTED, account_id)`. Si el proveedor responde 401 →
el adaptador lanza `ProviderAuthError` → el motor devuelve `AUTH_INVALID(provider_auth_error)`. Timeout → el cliente
lanza `ProviderUnavailable(timeout)` (lectura) → `UNREACHABLE(timeout)`. 400/404 → se lanza (`Raised` en 04).
*(1.0.9)* Un proveedor que gotea la respuesta sin pasar `read` se corta al vencer `HttpTimeouts.operation` → mismo
`UNREACHABLE(timeout)`; así la prueba de 04 responde dentro del tope del adaptador (RNF-INT-08, §3.13).

### 4.4 `ensure_pos` con recurso existente
`_ensure_pos` busca por `external_key` (GET, `mutating=False`): existe y cuelga del mismo Store → devuelve su ref sin
tocarlo; cuelga de otro → `ProviderValidationError(pos_store_mismatch)`; la búsqueda da timeout → `ProviderUnavailable
(timeout)` o resultado ambiguo → `ProviderUnknown(existence_ambiguous)`, y **no** crea; no existe → POST con
`mutating=True`.

### 4.5 Webhook (SPEC-07)
SPEC-07 resuelve la integración por `webhook_route_key` (04), arma el adaptador con `resolve_integration_context` y
llama `verify_webhook(headers, query, raw_body, now)`; **cualquier** excepción es rechazo (falla cerrado, C-07). Después
`parse_webhook(raw_body)` → `ProviderEvent`; `check_event_account(event.account_id, context.account_id)`:
`MATCH`/`NOT_IN_EVENT` → procesar; `MISMATCH` → descartar sin consultar + alerta; `INTEGRATION_ACCOUNT_UNKNOWN` →
procesar + alerta (Q-323). El estado siempre se confirma con `get_charge` (RN-ENG-17).

## 5. Datos
Sin tablas, sin migraciones (spec §9). Las tablas de integraciones, credenciales, vínculos y Cajas son de 04
(`design.md §5`); la tabla `providers` depende de Q-416 de 04 (hueco H-04). Los DTOs viven en memoria.

| Tabla | Columnas | Constraints / índices | Notas |
|---|---|---|---|
| — | — | — | Compatibilidad con columnas de 04: `provider_code` ≤ 32, `ProviderRef` ≤ 128 (`store_ref`, `provider_ref`), `account_id` ≤ 128, `ErrorReason` ≤ 48 (`connection_reason`); un test del motor fija esos topes |

## 6. Contratos de API
Sin endpoints propios. `GET /api/integrations/{id}/capabilities/` es de 04 y serializa `Capability` con sus valores
(minúscula). El contrato del módulo es la interfaz Python de §3.3–§3.8 y §3.12; los eventos de log de §3.11 no son
contrato público.

| Método | Ruta | Permisos | Request | Response | Errores |
|---|---|---|---|---|---|
| — | — | — | — | — | — |

## 7. Seguridad y privacidad
- **Autorización y aislamiento:** el motor no decide permisos ni filtra por organización: recibe un
  `IntegrationContext` ya resuelto por 04 para **una** integración (`for_tenant`). El adaptador no puede llegar a la BD
  (regla de §3.10) ni guardar estado entre operaciones (el Fake guarda en `FakeWorld`, solo en `test`/`dev`).
- **Secretos (`C-06`, RN-ENG-08):** `Credentials` no es `Mapping` (el procesador de redacción de logs lo vuelve
  `<Credentials>` en vez de recorrerlo), su `repr`/`str` es constante, `__reduce_ex__`/`__getstate__`/`__copy__`
  lanzan `TypeError` (no llega a Celery/Redis; ADR-0003 §7), `json.dumps` falla por tipo. `IntegrationContext` excluye
  `credentials` y `configuration` del `repr`. Los errores del motor no aceptan texto libre del proveedor; las
  excepciones de `httpx` se descartan con `from None` (su mensaje puede repetir la URL).
- **HTTP:** TLS con verificación (por defecto de `httpx`), sin redirecciones, tope de 1 MiB de cuerpo leído (más →
  `response_unreadable`), headers de autenticación solo los que pone el adaptador por pedido.
- **Webhooks (`C-07`):** verificación sobre bytes crudos y con `now` explícito; comparación en tiempo constante es
  obligación de cada adaptador (lo verifica el reviewer y el caso de contrato "byte alterado").
- **Privacidad (`C-10`):** `description` (Q-325) y `data` de `EnsureStore` no van en `repr` ni logs;
  que no lleven PII es responsabilidad de SPEC-06/04, que los arman.

## 8. Tecnologías y dependencias
- **Sin dependencias nuevas.** `httpx==0.28.1` ya está fijada (ADR-0004, Google OIDC) y se reutiliza para el cliente
  del motor (ADR-0013); `structlog`, `Decimal`, `hmac`/`hashlib` de la stdlib. Tests: `httpx.MockTransport` (como
  `tests/fakes/google.py`), sin `respx`.
- Descartados: `requests` (sin timeouts obligatorios ni transporte de prueba nativo), reintentos de `httpx`/`tenacity`
  (RN-ENG-07), SDK oficial de Mercado Pago para red (RN-ENG-20; si S-001 muestra un validador de firma puro, va por ADR
  propio en SPEC-05).
- *(1.0.9, ADR-0014)* El cliente usa `httpx.AsyncClient` dentro de su interfaz síncrona para imponer el tope total
  (§3.13). Sin dependencia nueva: `anyio` ya llega con `httpx`, y `asyncio` es de la stdlib. Descartados: hilo vigía
  con `shutdown()` del socket (detalles internos de `httpcore`), recortar fases sin cortar el pedido en curso (no acota
  headers que gotean), tope por pedido (no acota la operación) y `signal.alarm` (solo en el hilo principal).

## 9. Estrategia de pruebas
| Nivel | Qué cubre | AC |
|---|---|---|
| Unitarias (motor, sin BD) | Tabla de RN-ENG-13 celda por celda; valores de `Capability`; invariantes de `values.py` y de cada DTO (montos de AC-ENG-17, *naive*, desplazamiento ≠ 0); `FieldSpec`/`FieldSchema` (cada combinación prohibida); `Credentials` (pickle, JSON, `copy`, `repr`, logs capturados); jerarquía y `retryable` de cada error; `run_operation` (envoltura solo en mutantes, alerta, sin mensaje); postcondiciones de `cancel_charge` y `list_*`; registry (cada rechazo); loader con settings sobrescritos (flag faltante, ruta inválida, duplicado); `check_event_account` (cuatro casos); topes de compatibilidad con columnas de 04 | AC-ENG-01, 02, 05, 07, 09, 10, 12, 15, 16, 17, 19, 25, 27, 29 |
| Cliente HTTP (`httpx.MockTransport`) | Construcción sin timeouts; un solo pedido ante 503/429/timeout; tabla de estados por lectura/escritura; `Retry-After` (segundos y fecha); `ConnectError` → `connection_failed`; cuerpo > 1 MiB o JSON inválido; log `provider_request` sin URL/query/headers/cuerpo | AC-ENG-04, 08, 25 (timeout de lectura), 26 |
| Tope total (1.0.9, §3.13) | Cuerpo que gotea (generador asíncrono, cada trozo antes de `read`) en lectura y escritura: termina en ≤ T + tolerancia con la clase de la tabla; segundo pedido con el tope agotado no llega al transporte (`connection_failed` tras una lectura, `ProviderUnknown(timeout)` tras una escritura); `ConnectError` en un pedido posterior a una escritura → `ProviderUnknown(timeout)`; 503, 429 o timeout de lectura de un pedido que sale después de una escritura, JSON inválido decodificado con `.json()` después de una escritura y `ProviderUnavailable`/`ProviderRateLimited` lanzado por el gancho después de un pedido posterior a una escritura → `ProviderUnknown` (Q-335 a), en `run_hook`); 429 o 5xx del primer pedido que escribe → su clasificación vigente; operación anidada que escribe deja la marca visible para la de afuera; tope que vence durante la conexión de una escritura → `ProviderUnknown(timeout)`; `ConnectTimeout` de la fase declarada con tope de sobra → `connection_failed`; *loop* cerrado sin tareas pendientes; cliente fuera de una operación usa `operation`; *loop* ya corriendo → `AdapterContractError` sin enviar; `ContextVar` restaurado al salir y el más cercano gana; `HttpTimeouts.operation` fuera de rango y registry que lo rechaza; `timeout` de gunicorn contra `MAX_OPERATION_TIME` + margen | AC-ENG-35, 36 |
| Fake (comportamiento) | Cada simulación de RF-ENG-05; registro de operaciones | AC-ENG-06, 10, 13, 14, 18, 19, 20, 21, 22, 23, 24, 30 |
| Contrato (adaptadores) | `contract/test_contract.py` parametrizado por **cada** código de `settings.INTEGRATIONS_PROVIDERS` ∪ `{fake}`; `harnesses.py` tiene un harness por código y la suite falla si falta uno (RN-ENG-21). Casos: esquema declarado y válido; `test_connection` dos veces sin mutaciones (Fake: `world.operations`; real: pedidos registrados por un transporte que graba, todos `mutating=False`); `provider_idempotency_value` determinista; `list_stores` sin efectos; `ensure_*` con recurso existente; firma con un byte alterado; marcador de cuerpo crudo ausente. Un caso cuya capacidad el adaptador no declara se marca `skip` con motivo (spec §12), nunca pasa en silencio. *(1.0.10)* El harness suma `stored_samples() -> Mapping[int, StoredSample]` (por versión, de la 1 a la actual: los valores no secretos de cada sección y los nombres de los secretos guardados); la suite falla si falta una versión y pasa cada muestra por `domain/field_data.py::current_section` de 04 (que la lleva a la actual con `migrate_fields` y la valida contra el esquema actual): la misma función que usa 04 al leer (RN-INT-28), así que "válido" significa lo mismo en la suite y en producción; con la captura de logs activa, un paso que emite un registro al correr la muestra hace fallar la suite | AC-ENG-09, 11, 12, 13, 22, 23, 31, 37 |
| Versión del esquema (1.0.10) | `FieldSchema.version` (rango, tipo); `migrate_fields` con el adaptador de prueba en la versión 3 (cadena, copia que el paso no puede mutar, cada `kind`, `str`/`repr` sin valores, `__cause__` y `__context__` en `None` en `step_failed`); registry (paso faltante, clave de más, no invocable, pasos con versión 1) | AC-ENG-37 |
| Arquitectura | Frontera del motor; red en `providers/`; AC-PLT-14 y AC-PLT-31 existentes | AC-ENG-03, 07, 28 |
| Aislamiento entre organizaciones | No aplica al motor (no lee datos de negocio); lo cubren 04 (`resolve_integration_context`) y 06/07 | — |
| E2E / manual | Ninguno propio; el humo de 04 (`T-INT-52`) usa el Fake | — |

Cobertura ≥ 90 % de líneas y ramas sobre `engine/**` y `providers/fake/**` (gate nuevo, RNF-ENG-03). Los nombres de
test llevan el AC (`test_AC_ENG_16_refund_without_capability_never_calls_hook`).

## 10. Migración y despliegue
- **Sin migraciones.** El motor llega antes que las tareas de 04 que lo usan (`T-INT-20` en adelante).
- **Configuración nueva:** `INTEGRATIONS_PROVIDERS` (ruta fija por archivo de settings, no del entorno) y el flag
  `INTEGRATIONS_PROVIDER_FAKE` en `feature_flags.REGISTRY`.
- **Orden en `ready()`:** `load_providers()` y después `require_keyring()`; los dos impiden arrancar.
- **CI:** override de `mypy` estricto para `engine` y `providers`; gate de cobertura nuevo (el test que fija los
  umbrales, `scripts/tests/test_AC_PLT_22_check_coverage.py`, se actualiza en la misma tarea); reglas de arquitectura
  nuevas en el job `architecture`.
- **Rollback:** redeploy del tag anterior; no hay datos que bajar.

## 11. Riesgos técnicos y decisiones

### 11.1 Decisiones y riesgos
| Riesgo / decisión | Mitigación / ADR |
|---|---|
| Que cada adaptador controle capacidades y errores a su modo | Métodos plantilla del motor, ganchos por capacidad, `__init_subclass__` (ADR-0012) |
| Red fuera del cliente del motor (sin timeout, sin redacción) | Un cliente `httpx` único (ADR-0013) + regla AC-ENG-28 + `PROVIDER_SDK_ALLOWLIST` con ADR |
| Doble cobro por reintentar tras un resultado ambiguo | `ProviderUnknown` no `retryable`; timeout/5xx de escritura → `ProviderUnknown` (Q-326 a)); el camino lo sigue SPEC-06 (RN-ENG-11) |
| Secretos en Celery, logs o trazas | `Credentials` no serializable ni `Mapping`; errores sin texto del proveedor; alertas con frames sin mensaje |
| Contrato demasiado genérico para Payway/Clover | Evoluciona por capacidad nueva + ADR (RN-ENG-21); notas no verificadas (S-002) |
| `FakeWorld` global con estado entre tests | `reset()` en fixture `autouse`; tests del Fake sin `xdist` compartido (el repo no usa `xdist`) |
| Tope de 500 recursos insuficiente o excesivo para MP | `list_limit` por adaptador; el valor de MP lo fija SPEC-05 con S-001 |
| Un `httpx.Client` por pedido (sin pool) | Volumen del MVP bajo; si las métricas lo piden, un cliente por operación sin cambiar el contrato (ADR-0013) |
| Proveedor que gotea y supera la suma de fases y el `timeout` de gunicorn (H-1 de SPEC-04) | Tope total por operación con `httpx.AsyncClient` bajo la interfaz síncrona; `timeout` explícito de gunicorn atado por test a `MAX_OPERATION_TIME` (§3.13, ADR-0014, Q-334) |
| Un *event loop* por pedido; un DNS colgado deja su hilo vivo después del tope (y puede demorar la salida ordenada del worker) | Tareas canceladas, `shutdown_asyncgens()` y `loop.close()` sin esperar al *executor*; el pedido termina a tiempo. Si las métricas lo piden, un *loop* por hilo sin cambiar el contrato (ADR-0014) |

### 11.2 Huecos (lo que este diseño no puede cerrar)
| # | Hueco | Depende de | Qué cambia cuando se resuelva |
|---|---|---|---|
| H-01 | Variante de MP de RN-ENG-11 (`find_charge` por `external_reference`), RN-ENG-16 (devoluciones en la orden), RN-ENG-17 (`dedup_key`, cuenta en el aviso, tolerancia), RN-ENG-20 (validador de firma), tope de `list_*` y filtro por Store | **S-001** (sin ejecutar) | Atributos y ganchos del adaptador de SPEC-05; si MP no busca por `external_reference` o no trae devoluciones, se aplica la opción b) de Q-306/Q-305 con historial en 03 (capacidad nueva para `get_refund`) |
| H-02 | Si `parse_webhook(raw_body)` alcanza o MP necesita `query`/headers para armar el evento (su firma usa `data.id` de la query, RN-MP-06) | S-001 | Se amplía la firma con parámetros opcionales con valor por defecto (RN-ENG-21, ADR + historial) |
| H-03 | Si un 503 de MP garantiza "no procesado" en una escritura | S-001 (la regla ya está fijada por Q-326 a)) | El adaptador de MP lo traduce a `ProviderUnavailable` con evidencia (fixture); el cliente no cambia |
| H-04 | Tabla `providers` | Q-416 de 04 (abierta) | Nada en el motor; RN-ENG-10 y §9 de la spec con historial si fuera b)/c) |
| H-05 | Integraciones de un provider desregistrado o con flag apagado | Q-422 de 04 (abierta) | Nada en el motor: `get` lanza `ProviderNotRegistered` y 04 decide (`selectors/usability.py`) |
| ~~H-06~~ | **Cerrado** (Q-325 a), 2026-12-04): `pos_ref` y `description` en `CreateChargeRequest`; formato de `external_reference` | — | §3.5; `pos_ref_required` en §3.7; AC-ENG-34 |
| ~~H-07~~ | **Cerrado** (Q-326 a), 2026-12-04): clasificación de 5xx y timeout en escrituras | — | `http/errors.py` (§3.7 y §4.1); AC-ENG-04, AC-ENG-32 |
| H-08 | Campos y estados de Point | Q-028/S-003 (SPEC-12) | Capacidad o campos nuevos con historial (Q-321) |
| H-09 | Comisión/neto y `SETTLEMENTS` | SPEC-08 (Q-319, Q-320) | Campos con valor por defecto en `ChargeResult` y capacidad nueva |
| ~~H-10~~ | **Cerrado** (Q-327 a), 2026-12-04): error de un `ChargeResult`/`RefundResult` que no se puede construir con los datos del proveedor | — | §3.4 paso 6 y §3.5; AC-ENG-33 |
| H-11 | RN-ENG-17 (descarte con alerta por cuenta distinta; proceso con alerta sin cuenta conocida) sin AC en 03 | SPEC-07 (por redactar) | Nada en el motor; SPEC-07 agrega los AC (spec §16). Ninguna tarea de 03 lo da por cubierto |

### 11.3 Preguntas abiertas por el diseño (`clarifications.md §1.4`), decididas a) por el dueño el 2026-12-04
| Q | Decisión aplicada | Opciones descartadas |
|---|---|---|
| Q-325 | a): `CreateChargeRequest` suma `pos_ref: ProviderRef \| None` y `description: str \| None` (≤ 150, sin control; sin PII es de SPEC-06, C-10) con valor por defecto; un adaptador que exige `pos_ref` para un método lanza `ProviderValidationError(pos_ref_required)` sin red; `external_reference` se valida `^[A-Za-z0-9_-]{1,64}$` en el motor | b)/c): se quitan uno o los dos campos del DTO y del Fake; la validación de `external_reference` queda solo en cada adaptador |
| Q-327 | a): un `ContractValueError` que sale del gancho (monto con más de 2 decimales exactos, ≤ 0, > 12 dígitos, moneda mal formada, fecha sin zona, reportados por el proveedor) → `ProviderUnknown(invalid_provider_response)`, no `retryable`, con alerta, en lecturas y escrituras | b) `ProviderValidationError(invalid_provider_response)`; c) propagar como bug en lecturas (hoy RN-ENG-05) → una rama de `run_operation` |
| Q-326 | a): en un pedido `mutating`, todo 5xx y todo timeout después de enviar → `ProviderUnknown`; un error de conexión antes de enviar → `ProviderUnavailable(connection_failed)`; AC-ENG-04 (503 → `ProviderUnavailable`) aplica a lecturas y a códigos que el adaptador documente como "no procesado" | b): 503 siempre `ProviderUnavailable`, otros 5xx `ProviderUnknown` → una fila de la tabla de `http/errors.py` |

**Abiertas por 1.0.9 (las dos decididas):**
| Q | Estado | Opciones descartadas |
|---|---|---|
| Q-334 | ✅ a), decidida por el dueño el 2026-12-22: `MAX_OPERATION_TIME` 30 s, `SERVER_MARGIN` 15 s, `timeout` de gunicorn 45 s (§3.5, §3.13) | b) 20/10/30; c) 60/15/75 |
| Q-335 | ✅ a), decidida por el dueño el 2026-12-23: tras una escritura en la operación, todo error reintentable que lance el cliente (5xx, 429, timeout de fase, cuerpo ilegible) pasa a `ProviderUnknown`, no reintentable, con el mismo `reason` si está en su lista o el de defecto; RN-ENG-05 y AC-ENG-35 (spec 1.0.9), §3.7 y §3.13 fila 4 | b) SPEC-05 prohíbe pedidos después de una escritura (test de contrato); c) lo resuelve SPEC-06 |

### 11.4 Cambios en otras specs
**Estado (2026-12-04):** SPEC-04 (1.0.2, `design.md`), SPEC-05 (0.2.0), SPEC-06 (0.2.0) y `context/02-glossary.md`
(*Refund*) **ya están aplicados con Historial** (PR #198). **Quedan pendientes:** SPEC-07, SPEC-08 y SPEC-12 (sin
`spec.sdd.md` redactada; se aplican al redactarlas) y las variantes de Mercado Pago que dependen de S-001 (H-01 a
H-03). La lista de abajo queda como registro de qué se pidió.

**Para las tareas de 04** (no cambia la spec de 04; lo resuelven sus tareas al implementar):
- `T-INT-37`/`T-INT-39` (vínculo y Caja con efecto en el proveedor) tienen que **separar** `ConnectionTestFailedReason`
  de `backend/apps/integrations/domain/errors.py`, que hoy sirve a la vez al `reason` cerrado de
  `connection_test_failed` y al de `provider_rejected`: `provider_rejected` suma `too_many_resources` y
  `pos_store_mismatch`, que **no** pueden aparecer en `connection_test_failed` (la prueba de conexión no lista ni crea
  recursos). Dos enums: uno para la prueba y otro para el rechazo de una operación de vínculo, Caja o lista.
- `frontend/src/modules/integrations/lib/connection-messages.ts` (`T-INT-46` y los diálogos de vínculo y Caja) tiene que
  cubrir con texto accionable los `reason` nuevos: `connection_failed`, `response_unreadable` e
  `invalid_provider_response` llegan como `connection_reason` (respuesta `200` de `test-connection` y detalle de la
  integración), no por el `503 provider_unavailable`, que no expone el `reason` (04 `design.md §6.2`);
  `too_many_resources` y `pos_store_mismatch` llegan en el `409 provider_rejected`.

**Registro de lo pedido:**
- **SPEC-04 `design.md §3.6`:** las filas Δ de §3.12 (2, 3, 4, 5, 6, 7, 10, 11, 13, 14, 16, 18, 19). Además: §4.6 pasa
  `store_ref` a `list_pos` en vez de filtrar; §6.2 decide cómo responde `too_many_resources`/`pos_store_mismatch`
  (`409 provider_rejected` con `reason` ampliado) y `existence_ambiguous`/`connection_failed`/`response_unreadable`/
  `invalid_provider_response` (`503`); §3.9 `schema-to-zod` suma `decimal`, `min`/`max`; §4.8 arma `Credentials` con secretos y `public_fields`;
  §3.2 lista `engine/` con los archivos de §3.1 de este diseño.
- **SPEC-05:** lo de `spec.sdd.md §16` de 03, más: el adaptador declara `http_timeouts` (5 s conexión, 15 s lectura,
  RNF-MP-01), `supported_currencies={"ARS"}`, `charge_expiration` = `PT30S`–`PT3H` (RN-MP-11), `list_limit`,
  `webhook_max_age`; usa solo `EngineHttpClient`; RF-MP-02 toma `pos_ref` y `description` del pedido (Q-325); aporta su
  harness de contrato con fixtures de sandbox; S-001 decide H-01/H-02/H-03.
- **SPEC-06:** lo de `spec.sdd.md §16`, más: `ProviderUnknown` no es `retryable` (camino de RN-ENG-11 por clase,
  Q-326); el poller trata `ProviderUnknown(invalid_provider_response)` sin cambiar el cobro (Q-327);
  `ContractValueError` es un bug del llamador, no un rechazo del proveedor; pasa `pos_ref` y `description` (Q-325).
- **SPEC-07 (pendiente: por redactar):** lo de `spec.sdd.md §16`, más: toda excepción de `verify_webhook` es rechazo; usa
  `check_event_account`.
- **`context/02-glossary.md`** (fila *Refund*, aplicado en #198): la devolución se confirma con `get_charge`; el
  webhook solo avisa (Q-305 a), RN-ENG-16/17).
- **`context/12-solid-y-diseno.md §5`:** menciona `SupportsRefund`… como protocolos; el diseño los resuelve con la
  tabla de ganchos (§3.3). Ajuste de texto opcional, sin cambio de regla.

**Pedidos por 1.0.9 (tope total, §3.13):**
- **SPEC-05:** el adaptador de MP declara `HttpTimeouts.operation` (≤ `MAX_OPERATION_TIME`, Q-334) además de sus fases
  (RNF-MP-01); si su `list_*` pagina, el tope cubre todas las páginas. Su transporte de test que graba pedidos
  implementa la interfaz asíncrona.
- **SPEC-06/07:** toda tarea Celery que llame al motor fija `time_limit` (y `soft_time_limit`, si lo usa) por encima de
  `MAX_OPERATION_TIME`; se escribe al redactar/diseñar esas tareas.
- **SPEC-00:** `backend/config/gunicorn.conf.py` gana `timeout` (T-ENG-36, archivo de 00 por consecuencia directa) y
  `specs/00-platform/design.md` (línea "Servidor" de §3.2.3) suma la referencia, con entrada en el Historial de 00 sin
  cambio de regla.
- **SPEC-04:** ninguna edición de su spec; `verification.md §8` (H-1) remite a estas tareas, y `design.md §6.3` ya
  exige que el `timeout` de gunicorn supere el presupuesto: lo cumple el test de T-ENG-36.

### 11.5 Esquema de tareas sugerido (para `task-planner`; ≤ ~300 líneas de diff cada una)

> **Numeración definitiva en `specs/03-integrations-engine/tasks.md`.** Esta tabla es el esquema que recibió el
> `task-planner` (`E-01..E-11`); `tasks.md` lo partió en `T-ENG-01..32` y la correspondencia está en su sección
> "Ajustes al diseño". Las referencias a tareas de este diseño usan la numeración de `tasks.md`.

| # | Tarea sugerida | AC | Desbloquea en 04 |
|---|---|---|---|
| E-01 | `capabilities.py`, `values.py` (incluye `HttpTimeouts` y `DurationRange`, sin `httpx`), `errors.py`; override de `mypy` estricto | AC-ENG-16 (valores, tabla), 17 (validadores), 25 (jerarquía), 08 (validación de `HttpTimeouts`) | T-INT-27 (errores), T-INT-35 (`Capability`) |
| E-02 | DTOs (`dto/*`), con `pos_ref`/`description` y validación de `external_reference` | AC-ENG-17, 19 (DTO), 23 (DTO), 10 (invariantes), 34 (DTO) | — |
| E-03 | `context.py` (`Credentials`, `IntegrationContext`) | AC-ENG-05, 27 | T-INT-26 |
| E-04 | `fields.py` | AC-ENG-09 (declaración) | T-INT-20 |
| E-05 | `adapter.py` + `operations.py` (plantillas, ganchos, postcondiciones, log, `invalid_provider_response`) | AC-ENG-02, 12 (sin capacidad), 16, 18 (moneda), 19 (rango), 20 (`None`), 24 (postcondición), 25 (envoltura), 33 (motor) | — |
| E-06 | `registry.py` + `loading.py` + `ready()` + settings + flag `FAKE` + `tests/fakes/engine.py` | AC-ENG-01, 15, 29 | T-INT-21 (con E-04) |
| E-07 | Fake I: `world.py`, `variants.py`, conexión y cobros (crear, consultar, buscar, cancelar, devolver; datos inválidos reportados; `pos_ref` exigido) | AC-ENG-06, 10, 18, 20, 21, 24, 33 (Fake), 34 (`pos_ref_required`) | T-INT-24, T-INT-28 |
| E-08 | Fake II: `POS_MANAGEMENT`, webhooks, `events.py::check_event_account` (soporte), marcador de cuerpo | AC-ENG-12, 13, 14, 22, 23, 30 (**no** cubre el descarte/alerta de RN-ENG-17: sin AC en 03, queda para SPEC-07) | T-INT-37, T-INT-39 |
| E-09 | `http/` (cliente, clasificación, log; usa `HttpTimeouts` de E-01) | AC-ENG-04, 08 (cliente sin timeouts), 25 (timeout), 26, 32 | — (SPEC-05) |
| E-10 | Suite de contrato + harness del Fake | AC-ENG-09 (suite), 11, 31 | apoyo de AC-INT-14 |
| E-11 | Reglas de arquitectura (`engine`, red en `providers/`), comentario de `ADAPTER_IMPORT_ALLOWLIST`, gate de cobertura 90 % | AC-ENG-03, 07, 28; RNF-ENG-03 | — |
*(1.0.9)* Tope total (§3.13): `T-ENG-34` (declaración, máximo y alcance por operación) → `T-ENG-35` (cliente) ·
`T-ENG-36` (gunicorn, desde `T-ENG-34`). Fichas en `tasks.md`.

Orden: 01 → {02, 03, 04} → 05 → 06 → 07 → 08 → 10; 09 y 11 en paralelo desde 05. Con 01–07 hechas, 04 puede pasar a
☐ `T-INT-20..36`; con 08, `T-INT-37..40`; el resto de 04 depende de sus propias tareas.

---
**Hecho:** diseño completo del motor: cada RN/RF/RNF/AC con destino (§2), componentes y partición en archivos (§3.1),
contrato con 04 confirmado pieza por pieza (§3.12), flujos (§4), seguridad (§7), pruebas por AC (§9), huecos (§11.2) y
tareas sugeridas (§11.5); ADR-0012 y ADR-0013 aceptados; Q-325, Q-326 y Q-327 decididas a) y aplicadas; cambios en 04/05/06 y glosario
aplicados (#198); spec 1.0.0 *Approved* y este diseño aprobados por el dueño (2026-12-04).
**Pendiente / dudas:** RN-ENG-17 sin AC en 03 (H-11, SPEC-07); S-001 (H-01 a H-03); Q-416 y Q-422 de 04; SPEC-07/08/12
cuando se redacten (§11.4).
**Siguiente rol sugerido:** `task-planner` (`/tasks 03-integrations-engine`, con §11.5).
