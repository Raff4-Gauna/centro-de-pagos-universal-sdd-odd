---
spec: SPEC-03
fecha: 2026-12-08
resultado: Pendiente     # Aprobada | Con hallazgos | Rechazada
alcance: parcial (T-ENG-01..13 y T-ENG-31, de 32)
verificado_por: qa-verifier + reviewer
version_spec: 1.0.6
commit_verificado: 3762e42
---

# Verificación parcial — Módulo de Motor de Integraciones (SPEC-03)

> **Esta verificación es parcial y NO habilita `Verified`.** Cubre `T-ENG-01..12` y `T-ENG-31` (en `main`; la última,
> PR #214, `7b4e86e`) y `T-ENG-13` (`3762e42`, PR #217, sin mergear). El `qa-verifier` trabajó sobre el árbol de `T-ENG-13` antes de
> su commit; después solo se reforzó un test, y `pytest`, `mypy` y `ruff` se repitieron sobre el código de `3762e42`. Si `adapter.py`,
> `adapter_core.py`, `operations.py` o sus tests cambian antes del merge, hay que repetir la ejecución y las filas de
> AC-ENG-02, 10, 16 a 20, 22 y 24. `T-ENG-14..30` y `T-ENG-32` no están hechas.

**Conteo:** 34 AC: **3 ✔ · 16 ⚠ parciales · 15 ✘ pendientes**.

## 1. Matriz AC → test

Rutas relativas a `backend/tests/integrations/engine/`. ✔: todo el AC cubierto por tests ejecutados en verde. ⚠: solo
una parte, también en verde. ✘: pendiente, sin test del AC. "Falta" sigue la tabla "Cobertura AC → tareas" de `tasks.md`.

| AC | Test(s) ejecutados y qué comprueban | Resultado | Falta |
|---|---|---|---|
| AC-ENG-01 | — | ✘ | T-ENG-14, T-ENG-16 |
| AC-ENG-02 | `test_capability_enforcement.py::test_AC_ENG_02_refund_without_capability_never_calls_hook_nor_network`: sin `REFUND`, `CapabilityNotSupported`, sin gancho, log ni red. El gancho de prueba abre un socket bloqueado; con `REFUND`, el mismo test comprueba que el bloqueo salta | ✔ | — |
| AC-ENG-03 | — (la regla base `test_AC_PLT_14_adapter_boundary.py` pasa, pero todavía no existe `providers/`) | ✘ | T-ENG-28 |
| AC-ENG-04 | — | ✘ | T-ENG-24, T-ENG-26 |
| AC-ENG-05 | `test_context.py::test_AC_ENG_05_token_absent_from_repr_logs_and_exceptions`: `repr`/`str`, log de structlog y de `logging`, y el texto de cinco excepciones | ✔ | — |
| AC-ENG-06 | — | ✘ | T-ENG-19 |
| AC-ENG-07 | `test_charge_request.py::test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected`: solo `CreateChargeRequest` | ⚠ | T-ENG-28 (sin `float` en el núcleo) |
| AC-ENG-08 | `test_http_timeouts.py::test_AC_ENG_08_http_timeouts_require_four_positive_values`: solo `HttpTimeouts` | ⚠ | T-ENG-25 (construir el cliente) |
| AC-ENG-09 | `test_fields.py::test_AC_ENG_09_field_spec_keeps_declared_attributes`, `test_field_schema.py::test_AC_ENG_09_schema_keeps_sections_and_order` | ⚠ | T-ENG-18 (lectura por el registry), T-ENG-27 (contrato) |
| AC-ENG-10 | DTO: `test_dto_connection_events_pos.py::test_AC_ENG_10_connection_status_invariants`, `…_repr_has_no_credentials`. Conversión, con un adaptador de prueba: `test_adapter_base.py::test_AC_ENG_10_auth_error_becomes_auth_invalid` y `…_unavailable_or_rate_limited_becomes_unreachable` (mismo `reason`; el log conserva `error`). `CONNECTED` con su cuenta: `test_AC_ENG_16_test_connection_without_capabilities` | ⚠ | T-ENG-17 (con el `FakeAdapter`, y que ni el log ni el resultado lleven una credencial real del contexto) |
| AC-ENG-11 | — | ✘ | T-ENG-17, T-ENG-27 |
| AC-ENG-12 | — | ✘ | T-ENG-32, T-ENG-21, T-ENG-27 |
| AC-ENG-13 | — | ✘ | T-ENG-21, T-ENG-27 |
| AC-ENG-14 | — | ✘ | T-ENG-21 |
| AC-ENG-15 | — | ✘ | T-ENG-15, T-ENG-16 |
| AC-ENG-16 | `test_capabilities.py::test_AC_ENG_16_capability_values_are_the_seven_lowercase`; `test_adapter_base.py::test_AC_ENG_16_test_connection_without_capabilities`. El control común, llamado directo y no desde una operación: `test_RN_ENG_02_missing_capability_is_rejected` (`REFUND`, `QR_PAYMENT`, `POS_PAYMENT`). Desde la operación: `test_capability_enforcement.py::test_AC_ENG_16_capabilities_enforced_before_hook`, sin `QR_PAYMENT`, `POS_PAYMENT` (`create_charge`, según el método), `PAYMENT_STATUS` (`get_charge` y `find_charge`), `CANCEL_CHARGE`, `REFUND` o `WEBHOOKS` (`verify_webhook` y `parse_webhook`): error con capacidad, operación y proveedor, antes de mirar los demás argumentos, sin gancho ni log | ⚠ | T-ENG-32 (`POS_MANAGEMENT`), T-ENG-18 (un caso por capacidad con el Fake) |
| AC-ENG-17 | `test_money_values.py::test_AC_ENG_17_*` (3), `test_charge_request.py::test_AC_ENG_17_create_charge_request_rejects_bad_amounts`: los cinco montos en los tres DTO. Valor exacto: `test_money_values.py` (resultados) y `test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected` (pedido). `test_charge_templates.py::test_AC_ENG_17_refund_rejects_bad_amounts_before_hook`: los cinco montos, un `float` y un `bool` en `refund`, sin gancho ni log | ✔ | — |
| AC-ENG-18 | Con un adaptador de prueba, en `test_charge_templates.py`: `test_AC_ENG_18_undeclared_currency_rejected_before_hook` (`USD` sobre un adaptador solo `ARS` → `currency_not_supported`, sin gancho ni log) y `test_AC_ENG_18_templates_return_what_the_hook_reports` (`create_charge`, `get_charge` y `find_charge` devuelven el mismo objeto, con `999.99 USD`) | ⚠ | T-ENG-19 (con el Fake, monto reportado distinto del pedido) |
| AC-ENG-19 | `test_dates.py::test_AC_ENG_19_require_utc_rejects_naive_and_offset`, `test_charge_results.py::test_AC_ENG_19_charge_result_rejects_naive_expires_at`, `test_dto_connection_events_pos.py::test_AC_ENG_19_provider_event_rejects_naive_occurred_at`. Rango, con un adaptador de prueba: `test_charge_templates.py::test_AC_ENG_19_expiration_out_of_range_rejected_before_hook` (un segundo afuera de cada borde, y sin rango declarado → `expiration_out_of_range`, sin gancho ni log; los dos bordes pasan) | ⚠ | T-ENG-19 (con el Fake, vencimiento propio) |
| AC-ENG-20 | `test_charge_templates.py::test_AC_ENG_20_refund_none_fails_before_hook`: solo `amount=None`, sin gancho ni log | ⚠ | T-ENG-20 (devolución reflejada en `get_charge`; monto mayor que el devolvible) |
| AC-ENG-21 | — | ✘ | T-ENG-19 |
| AC-ENG-22 | `test_dto_connection_events_pos.py::test_AC_ENG_22_provider_event_has_no_state_field`: los campos del DTO. `test_webhook_templates.py::test_AC_ENG_22_verify_webhook_requires_bytes_and_aware_now`: solo los argumentos; un cuerpo que no es `bytes` (en las dos operaciones) o un `now` sin zona, con otra zona o de otro tipo → `ContractValueError`, sin gancho ni log | ⚠ | T-ENG-22, T-ENG-27 (byte alterado, antigüedad, misma `dedup_key` al reenviar) |
| AC-ENG-23 | `test_charge_results.py::test_AC_ENG_23_results_have_no_raw_fields`, `test_dto_connection_events_pos.py::test_AC_ENG_23_provider_event_has_no_raw_fields`: solo la forma de los DTO | ⚠ | T-ENG-23, T-ENG-27 (respuesta simulada con marcador) |
| AC-ENG-24 | `test_charge_templates.py::test_AC_ENG_24_cancel_postcondition_by_status`, con un adaptador de prueba y los ocho estados: `CANCELED`/`EXPIRED`/`FAILED` (y `PENDING`, design §3.4) → el mismo resultado; `PAID`/`REFUNDED`/`PARTIALLY_REFUNDED` → `charge_not_cancelable`; `UNKNOWN` → `ProviderUnknown` | ⚠ | T-ENG-20 (con el Fake) |
| AC-ENG-25 | `test_errors.py::test_AC_ENG_25_*` (3): jerarquía, `retryable`, `provider_code`. `test_operations.py::test_AC_ENG_25_foreign_exception_in_mutating_becomes_unknown_with_alert` (las 5 mutantes) y `…_in_read_propagates` (las 7 lecturas, misma instancia). Alerta del conflicto: `test_RN_ENG_05_idempotency_conflict_logs_alert` | ⚠ | T-ENG-19, T-ENG-20 (con el Fake), T-ENG-24 (timeout de lectura y conflicto HTTP) |
| AC-ENG-26 | — | ✘ | T-ENG-25 |
| AC-ENG-27 | `test_context.py::test_AC_ENG_27_credentials_pickle_json_and_copy_fail`, `…_context_exposes_account_id_or_none` | ⚠ | T-ENG-17 (el adaptador lee `account_id`) |
| AC-ENG-28 | — | ✘ | T-ENG-29 |
| AC-ENG-29 | — | ✘ | T-ENG-14, T-ENG-16 |
| AC-ENG-30 | — | ✘ | T-ENG-32, T-ENG-21 |
| AC-ENG-31 | `test_adapter_base.py::test_AC_ENG_31_default_provider_idempotency_value_is_identity`: solo el valor por defecto, que devuelve la misma clave | ⚠ | T-ENG-27 (dos llamadas y reintento, en el contrato de cada adaptador) |
| AC-ENG-32 | — | ✘ | T-ENG-24, T-ENG-26 |
| AC-ENG-33 | `test_money_values.py::test_AC_ENG_33_*` (2): `1500.5` → `1500.50`; `1500.001` y `0.00` fallan. `test_operations.py::test_AC_ENG_33_contract_value_error_in_hook_becomes_invalid_provider_response`: las 12 operaciones, no `retryable`, con alerta | ⚠ | T-ENG-20 (con el Fake, por `get_charge`/`create_charge`) |
| AC-ENG-34 | `test_charge_request.py::test_AC_ENG_34_external_reference_rejected`, `…_description_over_150_or_with_control_rejected` | ⚠ | T-ENG-19 (`pos_ref_required`) |

## 2. Ejecución (2026-12-08)

Sobre el código de `3762e42`, salvo la cobertura, medida antes de reforzar un test (ver la cabecera).

| Comando | Resultado |
|---|---|
| `pytest tests/integrations/engine tests/architecture` (contenedor `backend`) | 586 pasan, 1 falla de entorno conocida: `test_RN_PLT_09_architecture_job_runs_architecture_tests` (`.github/` no está montado) |
| `pytest tests/integrations/engine --cov=apps.integrations.engine --cov-branch` | 337 pasan; 98 % en total, `operations.py` y `adapter_core.py` 100 %, `adapter.py` 96 % (sin cubrir: los ocho ganchos por defecto). Dato informativo: el gate de RNF-ENG-03 es `T-ENG-30` |
| `mypy .` (contenedor `backend`) | Sin errores, 574 archivos |
| `ruff check` y `ruff format --check` sobre el motor y sus tests (`0.17.6`, con el `ruff.toml` del repo) | Sin hallazgos |
| Suite completa de backend, frontend, scripts y `pre-commit` | No ejecutados en esta pasada |

## 3. Tareas contra el diseño

### 3.1 T-ENG-10

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 3, RNF-ENG-02 | Un solo `integrations.provider_operation` por operación, con los siete campos de §3.11; `idempotency_key` llega sin redactar a la línea JSON real | Cumple. El log por pedido HTTP es `T-ENG-26` |
| design §3.4 paso 6, RN-ENG-05 | `ContractValueError` se evalúa antes que la envoltura genérica; `AdapterContractError` se envuelve en mutantes; `KeyboardInterrupt`/`SystemExit` nunca se envuelven | Cumple |
| design §3.11 | Alerta en `error` con `alert=True`, `error_type` y `frames` sin mensaje, para los tres `reason` | Cumple |
| RN-ENG-08 | El mensaje ajeno no aparece en los logs ni en el `ProviderUnknown`, y `__cause__`/`__context__` quedan en `None` | Cumple; ver O-1 |

### 3.2 T-ENG-11

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 (atributos), RN-ENG-02 | Los diez atributos con su tipo; los opcionales, con el valor por defecto del diseño | Cumple. Exigirlos es del registry (`T-ENG-15`) |
| design §3.4 (plantillas), RN-ENG-02 | Redefinir cualquiera de las 12 operaciones da `TypeError`, en la subclase, en una nieta o por un mixin | Cumple; ver O-3 |
| design §3.4 (construcción), RN-ENG-03 | Exige un `IntegrationContext`, lo guarda sin copiarlo y no llama a ningún gancho | Cumple |
| design §3.4 pasos 1, 3 y 5 | El control de capacidad va antes de `run_operation`; el tipo del resultado se comprueba adentro, así que el log dice `error` | Cumple |
| design §4.3, RF-ENG-07 | `ProviderAuthError` → `AUTH_INVALID`; `ProviderUnavailable`/`ProviderRateLimited` → `UNREACHABLE`; el resto se propaga | Cumple; ver O-4 |
| RF-ENG-06 | `validate_fields` es de clase, devuelve `()` y se puede redefinir | Cumple |
| RN-ENG-06 | `provider_idempotency_value` es de clase, por defecto la identidad, y se puede redefinir | Cumple. Recibir la clave: §3.4 |

### 3.3 T-ENG-12

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | `get_charge` y `find_charge` exigen `PAYMENT_STATUS` antes que los argumentos; sin ella no hay gancho ni log | Cumple |
| design §3.4 paso 2, RF-ENG-03 | `ref` es un `ProviderRef`; `external_reference` cumple `^[A-Za-z0-9_-]{1,64}$`. Si no, `ContractValueError` que nombra el campo, sin gancho ni log | Cumple |
| design §3.4 paso 5, RF-ENG-03 | Otro tipo, otro `provider_ref` (`get_charge`) u otra `external_reference` (`find_charge`) → `AdapterContractError` sin valores en el mensaje. Se comprueba dentro de `run_operation`: el log dice `error` y, por ser lecturas, no se envuelve | Cumple |
| RN-ENG-11 | `find_charge` devuelve `None` solo si el gancho devuelve `None`; otro valor vacío (`{}`) es un error. Un error tipado nunca se convierte en `None` (sonda) | Cumple en el motor. El camino completo tras un timeout es AC-ENG-21 (`T-ENG-19`) |
| RN-ENG-14, RN-ENG-16 | La plantilla devuelve el mismo objeto del gancho: no cambia monto, moneda ni devoluciones | Cumple en las lecturas |

Comprobación fuera de la suite, en una copia: los tests detectan 15 de 16 mutaciones de `adapter.py` y `operations.py`;
la que pasaba altera el monto en `find_charge`, y por eso se sumó ese caso. Una sonda con las dos lecturas confirmó que los errores tipados y la
excepción ajena se propagan, y que un `ContractValueError` del gancho da `invalid_provider_response` con alerta.

### 3.4 T-ENG-31

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | `create_charge` comprueba el tipo del pedido y después la capacidad de su método; `cancel_charge` y `refund`, primero la capacidad | Cumple |
| design §3.4 paso 2, RN-ENG-14, RN-ENG-15 | Monto, moneda y vencimiento se rechazan antes del gancho. Moneda y rango se leen de la clase, no de la instancia; si el adaptador no declara rango, no pasa ninguno | Cumple |
| RN-ENG-06 | `cancel_charge` y `refund` rechazan una clave que no es un UUID en minúscula; en `create_charge` la valida el DTO. La clave llega igual al gancho y al log | Cumple en el motor. La misma clave sin duplicar es de `T-ENG-19` y `T-ENG-27` |
| RN-ENG-11, Q-330 | Otro tipo, otra `external_reference` (`create_charge`), otro `provider_ref` (`cancel_charge`, aunque venga `CANCELED` o `PAID`) o un estado fuera de la lista → `ProviderUnknown(adapter_error)` con alerta | Cumple en el motor. El timeout y el camino posterior son de `T-ENG-19`, `T-ENG-24` y `T-ENG-26` |
| RN-ENG-16, Q-331 | `refund` exige un monto explícito y devuelve el mismo `RefundResult` aunque el monto informado difiera del pedido; el log dice `ok` | Cumple en el motor. Comparar y alertar es de SPEC-06; el reflejo en `get_charge`, de `T-ENG-20` |
| RN-ENG-19 | Los ocho estados, según la fila de AC-ENG-24; el `ProviderRef` se mira antes que el estado | Cumple; con el Fake, `T-ENG-20` |

Comprobación fuera de la suite, en una copia: los tests detectaron 29 de 30 mutaciones de las tres escrituras. La restante
(`provider_code` leído de la instancia en `cancel_charge`) la detectan desde los ajustes de la revisión previa. Una sonda con las tres confirmó que un error tipado del gancho se propaga tal cual, que una excepción ajena
da `ProviderUnknown(adapter_error)` sin su mensaje y que un `ContractValueError` da `ProviderUnknown(invalid_provider_response)`.

### 3.5 T-ENG-13

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | `verify_webhook` y `parse_webhook` exigen `WEBHOOKS` antes que los argumentos; sin ella no hay gancho ni log | Cumple |
| design §3.4 paso 2, RN-ENG-09 | El gancho recibe el mismo objeto `bytes`, aunque no sea UTF-8, y el mismo `now`. Los nombres de los headers pasan a minúscula; sus valores y `query` no cambian | Cumple |
| design §3.4 paso 2, RN-ENG-08 | Headers que solo difieren en mayúsculas, o `headers`/`query` que no son un mapa de `str` a `str` → `ContractValueError` que nombra el campo, sin valores, sin gancho ni log | Cumple |
| design §3.4 paso 5, RN-ENG-09, C-07 | Un gancho de `verify_webhook` que devuelve algo distinto de `None` (`False`, `True`, `0`, `""`, un evento) → `AdapterContractError`, y el log dice `error`. `WebhookVerificationError` se propaga tal cual | Cumple en el motor. La firma y la antigüedad son del adaptador (`T-ENG-22`, `T-ENG-27`); exigir los dos ganchos y `webhook_max_age`, de `T-ENG-15` |
| design §3.4 paso 5, RF-ENG-03 | `parse_webhook` devuelve el mismo `ProviderEvent` del gancho; otro tipo → `AdapterContractError` | Cumple; el log de ese error no tiene test (§4) |
| `adapter_core.py`, sin cambio de comportamiento | Atributos, construcción, `require_capability` y la llamada a `run_operation` son los de `adapter.py`. En los tests previos solo cambian un import, el nombre del test de AC-ENG-16 y sus dos casos nuevos | Cumple; `adapter.py` queda en 290 líneas |

Comprobación fuera de la suite, en una copia: los tests detectaron 33 de 34 mutaciones de las dos operaciones y de
`adapter_core.py`; la restante la detectan desde que se reforzó el test de `parse_webhook`. Una sonda confirmó que un gancho sin implementar, uno asíncrono o una excepción
ajena nunca dan un aviso por verificado, y que el log no lleva el cuerpo ni los headers.

## 4. Tests faltantes de T-ENG-01..13 y T-ENG-31

Están todos los tests que nombran las fichas. Faltan estos casos menores, ninguno exigido por un AC:

| Tarea | Caso sin test |
|---|---|
| T-ENG-01 | Las tablas de capacidades son de solo lectura (ya anotado en seguimientos de #201) |
| T-ENG-07 | `IntegrationContext` con `integration_id`/`organization_id` que no son UUID, `credentials` o `configuration` de otro tipo (`context.py:99,105,107`) |
| T-ENG-08 | `pattern` que no es `str` (`fields.py:104`) y `decimal_places=True` (ya anotados en #209); `FieldIssue` con campos inválidos (`fields.py:210,212,214`) |
| T-ENG-10 | `run_operation` sin `idempotency_key` (el log lleva `null`; la sonda manual dio bien) |
| T-ENG-11 | `_test_connection` sin implementar lanza `NotImplementedError` (`adapter.py:93`). El rechazo al registrar es de `T-ENG-15` |
| T-ENG-12 | `_get_charge` y `_find_charge` sin implementar (`adapter.py:219,222`); la sonda dio bien. El rechazo al registrar es de `T-ENG-15` |
| T-ENG-31 | `_create_charge`, `_cancel_charge` y `_refund` sin implementar (`adapter.py:216,225,228`): la sonda dio `ProviderUnknown(adapter_error)`. El rechazo al registrar es de `T-ENG-15` |
| T-ENG-13 | `_verify_webhook` y `_parse_webhook` sin implementar (`adapter.py:234,237`): la sonda dio `NotImplementedError`, o sea, rechazo. El rechazo al registrar es de `T-ENG-15` |

## 5. Pruebas transversales

| Prueba | Estado |
|---|---|
| Aislamiento entre organizaciones | N/A: el motor no lee datos de negocio (design §9); lo cubren 04, 06 y 07 |
| Permisos por rol | N/A: sin endpoints |
| Idempotencia y duplicados | Pendiente: están el formato de la clave (`test_RN_ENG_06_*`, en `values.py` y en `cancel_charge`/`refund`), su paso al gancho y al log, y el mapeo por defecto (AC-ENG-31); falta `T-ENG-19`, `T-ENG-27` |
| Orden y reenvío de eventos | Pendiente: `T-ENG-22` y `T-ENG-27` (`dedup_key`); el proceso del aviso es de SPEC-07 |
| Sin secretos en logs ni errores | Parcial: `Credentials`, DTO, errores, `run_operation` y los argumentos de `verify_webhook` en verde (`test_connection` no se probó con una credencial real en el contexto); falta el cliente HTTP (`T-ENG-25`, `T-ENG-26`) |
| Migraciones | N/A: el motor no tiene tablas |

## 6. Validación funcional manual (la hace el dueño)

No aplica: el módulo no tiene UI ni endpoints. El humo con el Fake es de 04 (`T-INT-52`).

## 7. Revisión de código (reviewer)

`T-ENG-01..12` y `T-ENG-31` se revisaron en sus PR (#201 a #214). `T-ENG-13` está sin veredicto al escribir esto: va como
comentario en su PR. La revisión del módulo completo se hace al mergear la última tarea.

## 8. Hallazgos

Ningún defecto en `T-ENG-13` ni bloqueante en `T-ENG-01..12` y `T-ENG-31`. Observaciones (en los seguimientos de `tasks.md`: O-1 y
O-2 en #211, O-3 y O-4 en #212; O-5 en #217):

| ID | Observación | Archivo:línea | Regla | Sugerencia |
|---|---|---|---|---|
| O-1 | Un error de la taxonomía se propaga tal cual, como pide el diseño. Si el adaptador lo lanza dentro de un `except`, conserva en `__context__` la excepción ajena con su mensaje, que saldría en un traceback completo (reproducido con la sonda) | `backend/apps/integrations/engine/operations.py:81-82` | RN-ENG-08 | Que lo cubran el cliente HTTP (`T-ENG-24`/`T-ENG-25`) y la suite de contrato (`T-ENG-27`), o decidir que el motor corte la cadena |
| O-2 | Si un adaptador lanza él mismo `ProviderUnknown` con `adapter_error` o `invalid_provider_response`, no hay alerta: solo alertan la envoltura y `idempotency_conflict`. El diseño no define ese caso | `backend/apps/integrations/engine/operations.py:72-73` | design §3.7, §3.11 | Precisar en el diseño que esos dos `reason` los pone solo el motor |
| O-3 | El control de las plantillas corre solo al crear la clase. Se saltea si se asigna `Clase.test_connection` después, si se asigna `self.test_connection` en el `__init__`, o si una clase intermedia redefine `__init_subclass__` sin `super()` (los tres reproducidos: sin control ni log). Cumple el diseño, que solo pide `__init_subclass__` | `backend/apps/integrations/engine/adapter.py:55-68` | RN-ENG-02, design §3.4 | Que el registry (`T-ENG-15`) repita el control sobre la clase cubre el primer caso, si ocurre antes de registrar, y el tercero |
| O-4 | Si el gancho **devuelve** `AUTH_INVALID` o `UNREACHABLE` en vez de lanzar el error, se acepta con cualquier `reason` y el log dice `outcome=ok`, sin `reason`. El diseño espera que el adaptador lance (§3.4 paso 5), pero no prohíbe devolverlo | `backend/apps/integrations/engine/adapter.py:76-81` | RF-ENG-07, RNF-ENG-02 | Decidir antes de `T-ENG-17`: aceptar solo `CONNECTED` del gancho, o dejarlo escrito en el diseño |
| O-5 | Si `_verify_webhook` deja salir un `ContractValueError` (por ejemplo, al leer la fecha de un header mal formado), el aviso se rechaza, pero como `ProviderUnknown(invalid_provider_response)` y con alerta (reproducido con la sonda). Cumple el diseño (paso 6), pero el aviso todavía no está autenticado: cualquiera que conozca la URL podría disparar alertas | `backend/apps/integrations/engine/operations.py:72-80` | RN-ENG-09, design §3.4 paso 6 | Que el adaptador convierta todo dato mal formado en `WebhookVerificationError`, y que lo prueben `T-ENG-22` y `T-ENG-27` |

## 9. Decisión

**Pendiente.** La spec sigue *Approved* y ninguna tarea pasa a 🧪 por este documento. Se repite la verificación completa
cuando estén mergeadas las 32 tareas.
