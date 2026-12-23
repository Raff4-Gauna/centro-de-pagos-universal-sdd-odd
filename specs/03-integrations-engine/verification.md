---
spec: SPEC-03
fecha: 2026-12-23
resultado: Con hallazgos     # Aprobada | Con hallazgos | Rechazada
alcance: completo (T-ENG-01..38, las 38 tareas; las pasadas del 2026-12-23 suman T-ENG-34..36 de la spec 1.0.9 y T-ENG-37..38 de la 1.0.10)
verificado_por: qa-verifier + reviewer (revisión del módulo completo en #239, sobre `038e77f`)
version_spec: 1.0.10
commit_verificado: f50064c3d015b7c0f2e9f4452370e74378ed7e2e     # 2664944 para T-ENG-01..33 (§2.1); ce2cf1f para T-ENG-34..36 (§2.3); f50064c para T-ENG-37..38 (§2.4)
---

# Verificación — Módulo de Motor de Integraciones (SPEC-03)

> **Verificación completa sobre `main` en `2664944`** (PR #238, `T-ENG-29`, la última de las 33 tareas). Las pasadas
> parciales anteriores (§2.2) trabajaron sobre el árbol de cada tarea antes de su commit; esta corrida repite las
> suites del módulo sobre el commit mergeado, así que sus avisos de "si cambia después, repetir" quedan cubiertos: los
> tests de `tests/integrations` y `tests/architecture` corrieron en verde sobre `2664944` (§2.1) y el CI de `main` en ese
> mismo SHA también. **No habilita `Verified` por sí sola:** la decide el dueño (§9). **RN-ENG-17 no queda cubierta:** el
> descarte con alerta de un aviso de otra cuenta y el proceso con alerta sin cuenta conocida (Q-323) no tienen AC en 03
> (hueco H-11); los ejecuta y verifica SPEC-07. `check_event_account` es solo soporte.
>
> **Pasada del 2026-12-23 sobre `main` en `ce2cf1f`** (spec 1.0.9, `T-ENG-34..36`: #297 `6012ad6`, #298 `d08e68d`,
> #299 `ce2cf1f`): tope total por operación en el cliente del motor y `timeout` de gunicorn. Suma AC-ENG-35 y AC-ENG-36
> a la matriz (§1), la corrida con la suite completa del backend (§2.3), la tabla contra design §3.13 (§3.25) y O-37 y
> O-38 (§8). Agrega un test que faltaba (el tope vence en una lectura que sigue a una escritura). Cierra H-1 de SPEC-04.
>
> **Pasada del 2026-12-23 sobre `main` en `f50064c`** (spec 1.0.10, Q-452 a) de SPEC-04, ADR-0015: #302 `6c182f5`,
> `T-ENG-37`; #304 `c70dd9f`, `T-ENG-38`): versión del esquema, pasos de migración y muestra por versión en la suite de
> contrato. Suma AC-ENG-37 a la matriz (§1), la corrida (§2.4), la tabla contra design §3.6 y §9 (§3.26) y O-39 a O-42 (§8).
> Sin tests nuevos ni cambios de código: la serie se verifica junto con SPEC-04 (`specs/04-integration-management/verification.md`).

**Conteo:** 37 AC: **37 ✔ · 0 ⚠ · 0 ✘** (2026-12-23: la spec 1.0.10 suma AC-ENG-37, ✔ con `T-ENG-37..38`, §2.4 y §3.26. Antes, la spec 1.0.9 sumó AC-ENG-35 y AC-ENG-36, los dos ✔ con
`T-ENG-34..36`, §2.3 y §3.25. Antes, 34 AC: con `T-ENG-28` y `T-ENG-29`, AC-ENG-03 y AC-ENG-28 pasaron de ✘ a ✔ y
AC-ENG-07 de ⚠ a ✔; en la pasada parcial del 2026-12-09, 31 ✔ · 1 ⚠ · 2 ✘). RNF-ENG-02 (log) y RNF-ENG-03 (cobertura ≥ 90 %)
también se cumplen (§2.1, §3.24).

## 1. Matriz AC → test

Rutas relativas a `backend/tests/integrations/engine/`, salvo `contract/…`, que es `backend/tests/integrations/contract/`
(suite de contrato de `T-ENG-27`: cada caso corre sobre cada código de `settings.INTEGRATIONS_PROVIDERS` ∪ `{fake}`; en
`config.settings.test` solo el Fake, `[fake]`). ✔: todo el AC cubierto por tests ejecutados en verde. ⚠: solo
una parte, también en verde. ✘: pendiente, sin test del AC. "Falta" sigue la tabla "Cobertura AC → tareas" de `tasks.md`.

| AC | Test(s) ejecutados y qué comprueban | Resultado | Falta |
|---|---|---|---|
| AC-ENG-01 | Con adaptadores de prueba, en `test_registry.py`: `test_AC_ENG_01_get_returns_registered_class` (dos códigos, cada uno con su clase) y `test_AC_ENG_01_duplicate_code_rejected` (otra clase con el mismo código, o la misma dos veces → `EngineConfigurationError` que nombra las dos clases y el código; queda la primera). Al iniciar: `test_loading.py::test_AC_ENG_01_duplicate_path_fails_start` (`ready()` con la misma ruta dos veces → `ImproperlyConfigured` con la ruta y el código) | ✔ | — |
| AC-ENG-02 | `test_capability_enforcement.py::test_AC_ENG_02_refund_without_capability_never_calls_hook_nor_network`: sin `REFUND`, `CapabilityNotSupported`, sin gancho, log ni red. El gancho de prueba abre un socket bloqueado; con `REFUND`, el mismo test comprueba que el bloqueo salta | ✔ | — |
| AC-ENG-03 | En `backend/tests/architecture/test_AC_ENG_03_engine_boundary.py`, sobre el `apps/` y `config/` reales: `test_AC_ENG_03_engine_does_not_import_core_layers_or_providers` (vuelve a correr la regla de AC-PLT-14 —nada fuera de `providers/<x>/` importa `providers.<x>`— con `ADAPTER_IMPORT_ALLOWLIST` vacía, y la regla nueva del motor: ni `apps.integrations.{models,services,selectors,api,domain,providers}` ni `django.db`; comprueba que escaneó `engine/registry.py`), `test_AC_ENG_03_django_only_in_loading` y `test_AC_ENG_03_httpx_only_in_engine_http`. Que la regla no pase en vacío: `test_AC_ENG_03_rule_flags_synthetic_violations` (violaciones exactas en `synthetic/integrations/engine/`), `test_AC_ENG_03_evasions_detected` (12 casos: relativos, `import *`, cadenas de atributos, `TYPE_CHECKING`, `__import__`/`import_string` con literal), `test_AC_ENG_03_allowed_imports_pass` y `test_AC_ENG_03_rule_applies_only_to_the_engine`. Seguimiento de #231: `test_AC_ENG_03_replace_transport_only_in_tests` y `…_replace_transport_evasions_detected`. Mutaciones sobre una copia del árbol real (§3.22): las cuatro detectadas | ✔ | — (la regla no mira `apps.*` de otras apps desde el motor: O-30, fuera del texto del AC) |
| AC-ENG-04 | La clasificación como función pura, en `http/test_error_mapping.py`: `test_AC_ENG_04_read_503_is_unavailable_and_retryable` (503 en lectura → `ProviderUnavailable`, `retryable`, `provider_unavailable`, con el `provider_code`) y `test_AC_ENG_04_401_is_auth_error_not_retryable` (el helper de 4xx por defecto: 401 → `ProviderAuthError`, no `retryable`). Los demás 5xx de una lectura y el resto de la tabla de 4xx: `test_RN_ENG_05_read_5xx_is_unavailable` y `test_RN_ENG_05_default_4xx` (§3.18). A través del cliente y `httpx.MockTransport`: `http/test_write_ambiguity.py::test_AC_ENG_04_read_503_through_client_is_unavailable` (`GET` con 503 → `ProviderUnavailable`, `retryable`, un solo pedido; §3.20) | ✔ | — (el código "no procesado" en un pedido que escribe lo traduce el adaptador de SPEC-05, S-001, H-03, fuera de 03) |
| AC-ENG-05 | `test_context.py::test_AC_ENG_05_token_absent_from_repr_logs_and_exceptions`: `repr`/`str`, log de structlog y de `logging`, y el texto de cinco excepciones | ✔ | — |
| AC-ENG-06 | `fake/test_fake_charges.py::test_AC_ENG_06_retry_with_same_key_after_ambiguous_timeout_returns_same_result`: el primer `create_charge` crea el cobro y da `ProviderUnknown(timeout)`; dos reintentos con la misma clave, cada uno con otra instancia, devuelven el mismo `ChargeResult`. De los tres pedidos registrados, solo el primero creó, y los tres llevan el mismo `provider_ref` | ✔ | — |
| AC-ENG-07 | En tiempo de ejecución: `test_charge_request.py::test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected` (`Decimal("1500.00")` pasa exacto, un `float` se rechaza en `CreateChargeRequest`). En el código: `backend/tests/architecture/test_AC_ENG_03_engine_boundary.py::test_AC_ENG_07_float_rule_scans_engine` (la detección de C-02 de AC-PLT-31 sobre **todo** `engine/**`, no solo sus capas; comprueba que escaneó `dto/charges.py` y `values.py`; `FLOAT_ALLOWLIST` vacía; el sintético `bad_float.py` y `from builtins import float as f` en `engine/http/` se marcan). Mutación `float(x)` en `engine/values.py`: detectada (§3.22) | ✔ | — (una anotación `x: float` no se marca, como en AC-PLT-31: O-31) |
| AC-ENG-08 | El valor: `test_http_timeouts.py::test_AC_ENG_08_http_timeouts_require_four_positive_values` (`HttpTimeouts`). El cliente: `http/test_client_config.py::test_AC_ENG_08_client_without_timeouts_fails` (`None`, un texto y un `dict` → `EngineConfigurationError`). Que los cuatro valores llegan al pedido, cada uno en su fase (`connect` 1 s, `read` 2 s, `write` 3 s, `pool` 4 s): `test_RNF_ENG_01_timeouts_reach_the_request` | ✔ | — |
| AC-ENG-09 | `test_fields.py::test_AC_ENG_09_field_spec_keeps_declared_attributes`, `test_field_schema.py::test_AC_ENG_09_schema_keeps_sections_and_order`. Leído por el registry, en `fake/test_fake_schema.py`: `test_AC_ENG_09_fake_schema_read_through_registry` (los cinco campos del Fake con todos sus atributos, entre ellos `api_token`, secreto y obligatorio) y `test_AC_ENG_09_schema_of_a_variant_read_through_registry` (un campo no secreto con `pattern` y ayuda; cada código devuelve su propio esquema). Dato del vínculo: `fake/test_fake_pos.py::test_AC_ENG_09_fake_branch_link_read_through_registry` (con `POS_MANAGEMENT`, `location` con todos sus atributos, único campo del vínculo). En el contrato: `contract/test_contract.py::test_AC_ENG_09_every_registered_adapter_declares_valid_schema` (cada adaptador tiene un `FieldSchema` que un registry nuevo acepta; la mutación `field_schema = None` la detecta) | ✔ | — |
| AC-ENG-10 | DTO: `test_dto_connection_events_pos.py::test_AC_ENG_10_connection_status_invariants`, `…_repr_has_no_credentials`. Conversión, con un adaptador de prueba: `test_adapter_base.py::test_AC_ENG_10_auth_error_becomes_auth_invalid` y `…_unavailable_or_rate_limited_becomes_unreachable` (mismo `reason`; el log conserva `error`). `CONNECTED` con su cuenta: `test_AC_ENG_16_test_connection_without_capabilities`. Con el `FakeAdapter`, en `fake/test_fake_connection.py`: `test_AC_ENG_10_fake_connection_outcomes` (`CONNECTED` con dos cuentas elegidas, `AUTH_INVALID`, y `UNREACHABLE` por caída y por 429, cada uno con su `reason`) y `test_AC_ENG_10_connection_status_never_contains_credentials` (con las dos credenciales en el contexto y los tres resultados: ninguna aparece en `repr`, `str`, JSON ni log) | ✔ | — |
| AC-ENG-11 | Con el Fake: `fake/test_fake_connection.py::test_AC_ENG_11_fake_test_connection_records_no_mutation` (dos llamadas seguidas, con cada resultado: devuelven lo mismo y queda registrado solo `test_connection`, dos veces). En el contrato de cada adaptador: `contract/test_contract.py::test_AC_ENG_11_test_connection_twice_same_result_without_mutation` (dos llamadas, mismo resultado, `harness.writes() == ()`). Si un adaptador registrado no tiene harness, la suite falla: `test_RN_ENG_21_every_contract_adapter_has_its_harness`, `test_RN_ENG_21_registered_adapter_without_harness_fails` y la fixture `harness` (§3.21) | ✔ | — (el harness de un adaptador real, contra fixtures de sandbox, es de SPEC-05) |
| AC-ENG-12 | Sin la capacidad, con un adaptador de prueba: `test_pos_templates.py::test_AC_ENG_12_list_stores_without_pos_management_never_calls_hook` (`CapabilityNotSupported` con capacidad y operación, sin gancho ni log; como el gancho no corre, tampoco hay red). Con la capacidad, con el Fake: `fake/test_fake_pos.py::test_AC_ENG_12_list_stores_returns_refs_and_names_without_effects` (cuenta vacía; con dos Stores, la referencia y el nombre de cada uno; dos llamadas dan lo mismo y solo registran `list_stores`, sin mutación ni creación). En el contrato: `contract/test_contract.py::test_AC_ENG_12_list_stores_has_no_effects` (el Store creado aparece con su referencia y nombre, dos llamadas dan lo mismo y no hay escrituras nuevas); sin `POS_MANAGEMENT`, `skip` con motivo (§3.21) | ✔ | — |
| AC-ENG-13 | Con el Fake: `fake/test_fake_pos.py::test_AC_ENG_13_ensure_store_reuses_existing_unchanged` (`k1` con nombre `A` y después con `B`: la misma referencia, el segundo pedido queda registrado sin creación, y `list_stores` da un solo Store, `A`). En el contrato: `contract/test_contract.py::test_AC_ENG_13_ensure_existing_resource_is_reused` (`k1`/`A` y después `k1`/`B`: la misma referencia, ninguna escritura nueva y el Store sigue `A`) | ✔ | — |
| AC-ENG-14 | Con el Fake, en `fake/test_fake_pos.py`: `test_AC_ENG_14_ensure_pos_of_other_store_is_mismatch_without_mutation` (`p1` de `S1` pedido con `S2` → `ProviderValidationError(pos_store_mismatch)`, sin creación, y los Stores y POS quedan iguales) y `test_AC_ENG_14_existence_check_failure_creates_nothing` (`ensure_store` y `ensure_pos`, cada uno con `ProviderUnavailable(timeout)` y `ProviderUnknown(existence_ambiguous)`: sale ese error, sin creación, y la cuenta queda igual) | ✔ | — |
| AC-ENG-15 | Al registrar, en `test_registry_validation.py`: `test_AC_ENG_15_charge_capability_without_payment_status_rejected_naming_class` (`QR_PAYMENT` y `POS_PAYMENT`, cada una sola → `EngineConfigurationError` con la clase y el código, y el registry queda vacío; con `PAYMENT_STATUS` pasa) y `test_AC_ENG_15_complete_declarations_are_accepted`. Al iniciar: `test_loading.py::test_AC_ENG_15_invalid_adapter_fails_start_naming_class` (`ready()` con `QR_PAYMENT` sola → `ImproperlyConfigured` con la clase, el código y el motivo) | ✔ | — |
| AC-ENG-16 | `test_capabilities.py::test_AC_ENG_16_capability_values_are_the_seven_lowercase`; `test_adapter_base.py::test_AC_ENG_16_test_connection_without_capabilities`. El control común, llamado directo y no desde una operación: `test_RN_ENG_02_missing_capability_is_rejected` (`REFUND`, `QR_PAYMENT`, `POS_PAYMENT`). Desde la operación: `test_capability_enforcement.py::test_AC_ENG_16_capabilities_enforced_before_hook`, sin `QR_PAYMENT`, `POS_PAYMENT` (`create_charge`, según el método), `PAYMENT_STATUS` (`get_charge` y `find_charge`), `CANCEL_CHARGE`, `REFUND`, `WEBHOOKS` (`verify_webhook` y `parse_webhook`) o `POS_MANAGEMENT` (`list_pos`, `ensure_store` y `ensure_pos`; `list_stores`, en el test de AC-ENG-12): error con capacidad, operación y proveedor, antes de mirar los demás argumentos, sin gancho ni log. Con el Fake: `fake/test_fake_variants.py::test_AC_ENG_16_fake_missing_each_capability_never_invokes_hook`, un caso por cada una de las siete, con token y una variante que declara las otras seis: error con la capacidad y la operación, sin log ni operación registrada (ver §3.11) | ✔ | — |
| AC-ENG-17 | `test_money_values.py::test_AC_ENG_17_*` (3), `test_charge_request.py::test_AC_ENG_17_create_charge_request_rejects_bad_amounts`: los cinco montos en los tres DTO. Valor exacto: `test_money_values.py` (resultados) y `test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected` (pedido). `test_charge_templates.py::test_AC_ENG_17_refund_rejects_bad_amounts_before_hook`: los cinco montos, un `float` y un `bool` en `refund`, sin gancho ni log | ✔ | — |
| AC-ENG-18 | Con un adaptador de prueba, en `test_charge_templates.py`: `test_AC_ENG_18_undeclared_currency_rejected_before_hook` (`USD` sobre un adaptador solo `ARS` → `currency_not_supported`, sin gancho ni log) y `test_AC_ENG_18_templates_return_what_the_hook_reports` (`create_charge`, `get_charge` y `find_charge` devuelven el mismo objeto, con `999.99 USD`). Con el Fake, en `fake/test_fake_charges.py`: `test_AC_ENG_18_ars_only_fake_rejects_usd_without_calls` (`currency_not_supported`, sin operación registrada) y `test_AC_ENG_18_reported_amount_differs_from_requested` (pedido `1500.00 ARS`: `create_charge` da `1400.25 USD`, lo que informa el proveedor; un guion hace que un `get_charge` dé `1300.00`, y el siguiente vuelve a dar `1400.25 USD`) | ✔ | — |
| AC-ENG-19 | `test_dates.py::test_AC_ENG_19_require_utc_rejects_naive_and_offset`, `test_charge_results.py::test_AC_ENG_19_charge_result_rejects_naive_expires_at`, `test_dto_connection_events_pos.py::test_AC_ENG_19_provider_event_rejects_naive_occurred_at`. Rango, con un adaptador de prueba: `test_charge_templates.py::test_AC_ENG_19_expiration_out_of_range_rejected_before_hook` (un segundo afuera de cada borde, y sin rango declarado → `expiration_out_of_range`, sin gancho ni log; los dos bordes pasan). Con el Fake, en `fake/test_fake_charges.py`: `test_AC_ENG_19_out_of_range_expiration_rejected_without_calls` (29 s y 3 h + 1 s, sin operación registrada) y `test_AC_ENG_19_fake_own_expiration_is_aware_utc` (`09:00-03:00` → `12:00` UTC) | ✔ | — |
| AC-ENG-20 | Con un adaptador de prueba: `test_charge_templates.py::test_AC_ENG_20_refund_none_fails_before_hook` (`amount=None`, sin gancho ni log). Con el Fake, en `fake/test_fake_refunds.py`: `test_AC_ENG_20_refund_none_fails_without_calls` (sin operación registrada), `test_AC_ENG_20_refund_reflected_in_get_charge` (dos devoluciones: `get_charge` da las mismas, en orden, con su `refund_ref`, monto y estado; el cobro pasa a `PARTIALLY_REFUNDED` y a `REFUNDED`, y su monto no cambia), `test_AC_ENG_20_refund_not_done_yet_keeps_the_charge_paid` (los otros tres estados, también reflejados) y `test_AC_ENG_20_refund_over_refundable_is_rejected` (un centavo de más, sin devoluciones previas y con una → `ProviderRejected`, sin devolución nueva) | ✔ | — |
| AC-ENG-21 | `fake/test_fake_charges.py::test_AC_ENG_21_find_charge_after_ambiguous_timeout`, con los dos casos. Si el cobro se creó, `find_charge` lo devuelve, igual al que da después el reintento con la misma clave, y no hay otra creación. Si no se creó, devuelve `None` y el reintento crea el primero | ✔ | — |
| AC-ENG-22 | `test_dto_connection_events_pos.py::test_AC_ENG_22_provider_event_has_no_state_field`: los campos del DTO. `test_webhook_templates.py::test_AC_ENG_22_verify_webhook_requires_bytes_and_aware_now`: solo los argumentos; un cuerpo que no es `bytes` (en las dos operaciones) o un `now` sin zona, con otra zona o de otro tipo → `ContractValueError`, sin gancho ni log. Con el Fake, en `fake/test_fake_webhooks.py`: `test_AC_ENG_22_altered_byte_rejected` (un bit cambiado al principio, en el medio y al final del cuerpo, y el `timestamp` corrido un segundo con la misma firma → `WebhookVerificationError(webhook_signature_invalid)`), `test_AC_ENG_22_older_than_tolerance_rejected` (5 min + 1 s → `webhook_too_old`; `test_AC_ENG_22_signed_notice_is_accepted` acepta el borde de 5 min, con headers en mayúscula y sin operación registrada) y `test_AC_ENG_22_resent_event_same_dedup_key_without_state` (el mismo `id` reenviado con otros bytes —claves en otro orden y la fecha en `-03:00`—, con otra instancia, da el mismo `ProviderEvent` y `dedup_key == sha256(id)`; otro `id`, otra `dedup_key`; sin campo `status`, sin el `id` en claro ni el marcador). En el contrato: `contract/test_contract.py::test_AC_ENG_22_altered_byte_signature_rejected` (el aviso firmado se acepta; un bit cambiado al principio, en el medio y al final → `WebhookVerificationError`; `max_age` + 1 s → `WebhookVerificationError`; el mismo cuerpo, parseado por dos instancias, da la misma `dedup_key`; sin `state`/`status`; sin escrituras); sin `WEBHOOKS`, `skip` con motivo | ✔ | — (el contrato no prueba que dos avisos distintos den claves distintas: §4) |
| AC-ENG-23 | La forma de los DTO: `test_charge_results.py::test_AC_ENG_23_results_have_no_raw_fields`, `test_dto_connection_events_pos.py::test_AC_ENG_23_provider_event_has_no_raw_fields`. Con el Fake: `fake/test_no_raw_body.py::test_AC_ENG_23_marker_absent_from_charge_refund_event_and_repr` (el marcador está en la respuesta simulada del cobro y en el cuerpo del aviso —el test lo comprueba, así que no pasa en vacío— y no aparece en el `repr` ni el `str` de ningún campo, anidado incluido, de `get_charge`, `find_charge` —con su devolución—, `refund` y `parse_webhook`). `create_charge` y `cancel_charge` usan el mismo armado y el test no los llama (§4; sonda en verde, §3.17). En el contrato: `contract/test_contract.py::test_AC_ENG_23_raw_marker_absent` (`harness.results()`: `create_charge`, `refund`, `get_charge`, `find_charge` y `parse_webhook`; el marcador no está en ningún campo, anidado incluido, ni en su `repr`/`str`) | ✔ | — (el caso no comprueba que el marcador esté en las respuestas simuladas: con un harness que lo declara mal pasa en vacío, O-26) |
| AC-ENG-24 | `test_charge_templates.py::test_AC_ENG_24_cancel_postcondition_by_status`, con un adaptador de prueba y los ocho estados: `CANCELED`/`EXPIRED`/`FAILED` (y `PENDING`, design §3.4) → el mismo resultado; `PAID`/`REFUNDED`/`PARTIALLY_REFUNDED` → `charge_not_cancelable`; `UNKNOWN` → `ProviderUnknown`. Con el Fake, en `fake/test_fake_cancel.py`: `test_AC_ENG_24_cancel_closed_charge_returns_current` (`CANCELED`, `EXPIRED` y `FAILED`, con dos claves: el mismo `ChargeResult`), `test_AC_ENG_24_cancel_paid_or_refunded_is_not_cancelable` (`PAID`, `REFUNDED` y `PARTIALLY_REFUNDED`) y `test_AC_ENG_24_cancel_unknown_raises_provider_unknown`; en los errores, `get_charge` da después el mismo cobro | ✔ | — |
| AC-ENG-25 | `test_errors.py::test_AC_ENG_25_*` (3): jerarquía, `retryable`, `provider_code`. `test_operations.py::test_AC_ENG_25_foreign_exception_in_mutating_becomes_unknown_with_alert` (las 5 mutantes) y `…_in_read_propagates` (las 7 lecturas, misma instancia). Alerta del conflicto: `test_RN_ENG_05_idempotency_conflict_logs_alert`. Conflicto de clave con el Fake: `fake/test_fake_charges.py::test_AC_ENG_25_same_key_other_body_is_idempotency_conflict_with_alert` (otro monto, moneda, método, referencia, vencimiento, `pos_ref` o descripción → `idempotency_conflict`, no `retryable`, una alerta y ningún cobro nuevo). Excepción ajena con el Fake: `fake/test_fake_invalid_provider_data.py::test_AC_ENG_25_fake_foreign_exception_mutating_vs_read` (`create_charge` y `cancel_charge` → `adapter_error`, una alerta, sin el mensaje original; `get_charge` y `find_charge` → la misma excepción, sin alerta). Timeout de una lectura: `http/test_error_mapping.py::test_AC_ENG_25_read_timeout_is_unavailable_timeout` (`httpx.ReadTimeout` con `mutating=False` → `ProviderUnavailable(timeout)`, `retryable`), como función pura, y a través del cliente: `http/test_no_retries.py::test_RN_ENG_07_a_timeout_is_not_retried` (un `GET` con `ReadTimeout` → `ProviderUnavailable(timeout)`, un solo pedido, sin `__context__` ni `__cause__`) | ✔ | — (un 409 de conflicto de clave por HTTP lo distingue el adaptador: el helper de 4xx lo da como `ProviderRejected`, O-19) |
| AC-ENG-26 | Contra `httpx.MockTransport` (`tests/fakes/engine.py::http_transport`), en `http/test_no_retries.py`: `test_AC_ENG_26_503_sends_one_request` (`GET` y un `POST` de búsqueda, `mutating=False`: un solo pedido, `ProviderUnavailable`, `retryable`) y `test_AC_ENG_26_429_sends_one_request_with_retry_after` (un `POST` con `Retry-After: 30` → un solo pedido, `ProviderRateLimited` con `retry_after` de 30 s; sin el header, `None`). Un timeout tampoco se reintenta: `test_RN_ENG_07_a_timeout_is_not_retried` | ✔ | — (la fecha HTTP en `Retry-After` se probó como función pura en `T-ENG-24`; el cliente pasa el header tal cual) |
| AC-ENG-27 | `test_context.py::test_AC_ENG_27_credentials_pickle_json_and_copy_fail`, `…_context_exposes_account_id_or_none`; `repr` sin secretos: `test_AC_ENG_05_token_absent_from_repr_logs_and_exceptions`. Desde el adaptador: `fake/test_fake_connection.py::test_AC_ENG_27_account_id_of_context_does_not_change_the_answer` (`adapter.context.account_id` da la cuenta guardada o `None`, y `test_connection` informa la del token, no la guardada; ver §3.10) | ✔ | — |
| AC-ENG-28 | En `backend/tests/architecture/test_AC_ENG_28_provider_network.py`: `test_AC_ENG_28_providers_import_no_network_library_nor_sdk` (la regla de `network_rules.py` sobre el `apps/` real, con `PROVIDER_SDK_ALLOWLIST` vacía: sin violaciones), `test_AC_ENG_28_rule_scans_fake_provider` (escaneó `providers/__init__.py` y los seis archivos del Fake: no pasa en vacío), `test_AC_ENG_28_rule_flags_synthetic_violations` (violaciones exactas de `synthetic/integrations/providers/acme/`: `httpx`, `requests`, `socket`, `http.client`, `urllib.request`, import dinámico y `django.db`/núcleo), `test_AC_ENG_28_evasions_detected` (51 casos: bibliotecas HTTP, stdlib de red, privados de la stdlib, reexport desde el motor, otro proveedor, SDK sin ADR), `test_AC_ENG_28_allowed_imports_pass` y `test_AC_ENG_28_rule_applies_only_to_providers`. SDK solo con ADR: `test_RN_ENG_20_sdk_allowlist_entries_cite_adr`, `…_adr_dir_is_the_repo_decisions_folder` y `…_sdk_entry_is_scoped_to_its_provider`. Mutaciones sobre una copia del árbol real (§3.23): las tres detectadas | ✔ | — (huecos declarados del chequeo AST: O-32) |
| AC-ENG-29 | `get` y `codes()`, con el registry armado a mano, en `test_registry.py`: `test_AC_ENG_29_get_unknown_raises_provider_not_registered` (código ajeno, en mayúsculas, con un espacio o vacío; el error lleva el código pedido) y `test_AC_ENG_29_codes_returns_exactly_registered` (vacío y con dos; es una copia). Desde settings, en `test_loading.py`: `test_AC_ENG_29_providers_of_the_settings_are_registered` (`codes()` exacto con dos rutas, al repetir la carga y con la lista vacía), `test_AC_ENG_29_adapter_without_flag_fails_start` (`ImproperlyConfigured` con la ruta y el flag que falta) y `test_AC_ENG_29_flag_may_be_off` (el flag tiene que existir, no estar encendido) | ✔ | — |
| AC-ENG-30 | El motor, con un adaptador de prueba, en `test_pos_templates.py`: `test_AC_ENG_30_list_over_limit_is_too_many_resources` (`list_stores`, y `list_pos` con y sin `store_ref`, con un elemento más que el tope; el tope exacto pasa en `test_RF_ENG_03_pos_templates_return_what_the_hook_returns`), `test_AC_ENG_30_list_pos_with_store_ref_rejects_other_store` (un POS de otro Store o sin Store → `AdapterContractError`) y `test_AC_ENG_30_list_pos_without_store_ref_asks_for_all`. Con el Fake, en `fake/test_fake_pos.py`: `test_AC_ENG_30_list_pos_filters_by_store` (POS en dos Stores y uno sin Store: con `store_ref`, solo los suyos; sin él, los tres) y `test_AC_ENG_30_fake_over_limit_is_too_many_resources` (tope 2: con tres, `list_stores` y `list_pos` dan `too_many_resources`; `list_pos(S1)`, con dos de los tres, pasa) | ✔ | — |
| AC-ENG-31 | `test_adapter_base.py::test_AC_ENG_31_default_provider_idempotency_value_is_identity`: el valor por defecto, que devuelve la misma clave. En el contrato: `contract/test_contract.py::test_AC_ENG_31_provider_idempotency_value_is_deterministic` (texto no vacío; la misma clave da el mismo valor en dos llamadas, la segunda desde el tipo de una instancia nueva; otra clave da otro valor) | ✔ | — (no comprueba que el adaptador use ese valor al enviar, O-27) |
| AC-ENG-32 | La tabla lectura/escritura como función pura, en `http/test_error_mapping.py`: `test_AC_ENG_32_write_5xx_is_unknown_not_retryable` (500, 502, 503 y 504 con `mutating=True` → `ProviderUnknown`, no `retryable`), `test_AC_ENG_32_write_timeout_after_send_is_unknown` (`ReadTimeout`, `WriteTimeout` y `TimeoutException` → `ProviderUnknown(timeout)`) y `test_AC_ENG_32_connect_error_before_send_is_connection_failed` (`ConnectError`, `ConnectTimeout` y `PoolTimeout`, en lectura y en escritura → `ProviderUnavailable(connection_failed)`). La lectura con 503: `test_AC_ENG_04_read_503_is_unavailable_and_retryable`. A través del cliente y `httpx.MockTransport`, en `http/test_write_ambiguity.py`: `test_AC_ENG_32_write_5xx_through_client_is_unknown_with_one_request` (500, 502, 503 y 504 × `POST`/`PUT`/`PATCH`/`DELETE` → `ProviderUnknown`, no `retryable`, un solo pedido), `test_AC_ENG_32_write_read_timeout_is_unknown` (`ReadTimeout` y `WriteTimeout` en un `POST` → `ProviderUnknown(timeout)`, no `retryable`, un pedido, sin `__context__`), `test_AC_ENG_32_connect_error_is_connection_failed` (`ConnectError` y `ConnectTimeout`, en `GET` y `POST` → `ProviderUnavailable(connection_failed)`, `retryable`) y `test_AC_ENG_04_read_503_through_client_is_unavailable` (§3.20) | ✔ | — |
| AC-ENG-33 | `test_money_values.py::test_AC_ENG_33_*` (2): `1500.5` → `1500.50`; `1500.001` y `0.00` fallan. `test_operations.py::test_AC_ENG_33_contract_value_error_in_hook_becomes_invalid_provider_response`: las 12 operaciones, no `retryable`, con alerta. Con el Fake, en `fake/test_fake_invalid_provider_data.py`, al crear, consultar, buscar y cancelar: `test_AC_ENG_33_invalid_reported_data_is_invalid_provider_response` (`1500.001`, `0.00`, un monto que no es un número, un vencimiento sin zona y uno ilegible → `invalid_provider_response`, no `retryable`, una alerta, sin el dato en el log ni en el error) y `test_AC_ENG_33_reported_1500_5_becomes_1500_50` (`Decimal`). El monto de una devolución, fuera del texto del AC: §3.14 | ✔ | — |
| AC-ENG-34 | `test_charge_request.py::test_AC_ENG_34_external_reference_rejected`, `…_description_over_150_or_with_control_rejected`. `pos_ref`: `fake/test_fake_charges.py::test_AC_ENG_34_fake_requires_pos_ref_for_qr` (una variante que lo exige: `QR` sin `pos_ref` → `pos_ref_required`, sin operación registrada; `QR` con `pos_ref` y `POS` sin él pasan) | ✔ | — |
| AC-ENG-35 | En `http/test_operation_deadline.py` (de punta a punta, por el cliente y el método plantilla de `HttpStub`; tope de 0,3 s con fases de 1 s, o el reloj inyectado `deadline.monotonic`): lectura que gotea → `ProviderUnavailable(timeout)` en ≤ T + 0,5 s (`test_AC_ENG_35_dripping_read_ends_at_operation_deadline`, `…_dripping_headers_also_cut`); escritura que gotea → `ProviderUnknown(timeout)`, no `retryable`, un pedido (`…_dripping_write_is_unknown_with_one_request`); lectura que consumió T → el segundo pedido no sale, `connection_failed` (`…_exhausted_deadline_after_read_never_sent`); escritura que consumió T → el segundo, `GET` o `POST`, no sale, `ProviderUnknown(timeout)` (`…_exhausted_deadline_after_write_is_unknown`); error de conexión tras una escritura (`…_connect_error_after_write_is_unknown`: `ConnectError`, `ConnectTimeout`, `PoolTimeout`); 503, 429 y timeout de lectura (y cuerpo ilegible) tras una escritura (`…_retryable_after_write_is_unknown`); 200 no JSON decodificado (`…_invalid_json_decoded_after_write_is_unknown`); el adaptador lanza `ProviderUnavailable`/`ProviderRateLimited` (`…_adapter_raised_retryable_after_write_is_unknown`); 429 del primer pedido que escribe sin convertir (`…_first_write_429_or_5xx_not_converted`); anidada que escribe y 503 afuera (`…_nested_write_then_outer_503_is_unknown`); el tope vence en una lectura que sigue a una escritura → `ProviderUnknown(timeout)` (`…_deadline_during_read_after_write_is_unknown`, sumado en esta verificación). En `test_operation_deadline_scope.py`: `test_AC_ENG_35_nested_write_mark_visible_to_outer_operation` y `test_AC_ENG_35_hook_raised_retryable_after_write_is_unknown` (§3.25) | ✔ | — |
| AC-ENG-36 | Registry: `test_registry_validation.py::test_AC_ENG_36_registry_rejects_adapter_with_operation_over_max` (mayor que el máximo, 0, negativo, `None` y ausente: la declaración no se puede construir y el registry queda vacío; con el máximo exacto se acepta) y `test_http_timeouts.py::test_AC_ENG_36_operation_over_engine_max_rejected` (máximo + 1 µs y 5 min). Gunicorn: `test_AC_ENG_36_server_timeout.py::test_AC_ENG_36_gunicorn_timeout_is_explicit` (la variable está en el archivo, `int`, no `bool`) y `…_gunicorn_timeout_covers_engine_max_plus_margin` (`timeout` ≥ 30 s + 15 s) | ✔ | — (el rechazo es al construir `HttpTimeouts`, no dentro de `register`: O-37) |
| AC-ENG-37 | Registry: `test_registry_validation.py::test_AC_ENG_37_registry_accepts_complete_chain` (versión 3 con pasos 1→2 y 2→3) y `…_registry_rejects_incomplete_chain` (paso faltante, clave de más, no invocable, pasos con la versión 1, no `Mapping`; el mensaje nombra la clase, no el contenido). `migrate_fields`, en `engine/test_field_migrations.py`: `test_AC_ENG_37_migrate_applies_steps_in_order`, `…_current_version_is_a_copy_without_steps`, `…_step_gets_a_read_only_copy`, `…_step_exception_is_step_failed_without_values` (`__cause__` y `__context__` en `None`), `…_invalid_result_float_decimal_or_bad_name`, `…_invalid_result_float_from_fake_variant`, `…_storable_values_are_accepted`, `…_newer_than_adapter`, `…_from_version_must_be_a_positive_int`, `…_section_must_be_a_field_section`, `…_schema_version_defaults_to_one_and_rejects_out_of_range` y `…_fake_adapter_is_version_one_without_steps`. Suite de contrato, en `contract/test_contract.py`: `test_AC_ENG_37_every_version_has_a_stored_sample`, `…_every_sample_reaches_current_schema_valid` (por `current_section` de 04), `…_missing_sample_fails_the_suite`, `…_broken_step_fails_the_suite` y `…_step_that_logs_fails_the_suite` | ✔ | La suite solo ve un paso que loguea por la captura de `structlog`/`logging` (O-40) |

## 2. Ejecución

### 2.1 Corrida completa (2026-12-10, sobre `2664944`)

Worktree limpio en `2664944` (rama `log/2026-12-10-verify-03`, sin cambios en código ni tests), con la imagen
`centro-pagos-backend:dev` y el worktree montado en `/repo` (`-w /repo/backend`, `config.settings.test`, variables
ficticias como las del CI). PostgreSQL 16 y Redis 7 en contenedores descartables propios (red `ver03net`), sin los
volúmenes de desarrollo. `check_spec_state.py`, desde el host.

| Comando | Resultado |
|---|---|
| `pytest tests/integrations tests/architecture` | **1953 pasan**, sin fallos ni `skip` (141 s). Con el repo entero montado, `test_RN_ENG_20_adr_dir_is_the_repo_decisions_folder` corre (no se salta) |
| `pytest -rs tests/integrations/engine tests/integrations/contract --cov=apps.integrations.engine --cov=apps.integrations.providers.fake --cov-branch` | **805 pasan**, ningún `skip`. Motor + Fake: 1679 sentencias, 24 sin cubrir → **98,57 % de líneas**; 378 ramas, 9 parciales → **97,61 % de ramas**. Por archivo, el mínimo es `dto/refs.py` (87 %, 1 línea y 1 rama) y `context.py` (90 %); `providers/fake/**`, `operations.py`, `registry.py`, `values.py` y `loading.py`, todas las líneas y ramas |
| `pytest tests/architecture/test_AC_ENG_03_engine_boundary.py tests/architecture/test_AC_ENG_28_provider_network.py` | 96 pasan |
| Mutaciones sobre una copia del `backend/` real dentro del contenedor (`/tmp`), corriendo los tests de AC-ENG-03, AC-ENG-28 y AC-PLT-14 | M1 `from apps.integrations import models` en `engine/values.py` → falla `test_AC_ENG_03_engine_does_not_import_core_layers_or_providers`. M2 `from django.conf import settings` en `engine/registry.py` → `…_django_only_in_loading`. M3 `import httpx` en `engine/operations.py` → `…_httpx_only_in_engine_http`. M4 `float(x)` en `engine/values.py` → `test_AC_ENG_07_float_rule_scans_engine`. M5 `import requests` en `providers/fake/world.py` → `test_AC_ENG_28_providers_import_no_network_library_nor_sdk`. M6 `importlib.import_module("socket")` en `providers/fake/pos.py` → ídem. M7 `apps/integrations/services/x.py` que importa `providers.fake` → `test_AC_ENG_03_…_core_layers_or_providers` y `test_AC_PLT_14_real_code_has_no_violations`. M9 `from django.db import transaction` en `providers/fake/adapter.py` → `test_AC_ENG_28_…`. **Sobrevive** M8 `from apps.tenancy import models` en `engine/values.py` (O-30). En cada corrida falla además `test_RN_PLT_09_architecture_job_runs_architecture_tests`, porque la copia no lleva `.github/` (falla conocida fuera de CI, `AGENTS.md`) |
| `mypy .` | Sin errores (624 archivos) |
| CI de `main` en `2664944` | Run `ci` 48699769273 (`gh run view 48699769273`), **success**: `lint`, `file-size`, `deps-audit`, `secrets`, `typecheck`, `architecture` (346 pasan, ningún `skip`), `tests` (backend 5093 pasan; `scripts/tests` 937 pasan, 22 deseleccionados; vitest 631 pasan), `coverage`, `migrations` y `build`. Reporte bajado con `gh run download 48699769273 -n coverage-reports`; `check_coverage.py`: `integrations-engine lines 98.57% (1655/1679) >= 90%`, `integrations-engine branches 97.61% (369/378) >= 90%`, `4 gate(s) passed` | |
| `python scripts/check_spec_state.py` (después de pasar `T-ENG-29` a ✅ y de `--write`) | `03-integrations-engine: 33 tareas (33 ✅); 34 AC (34 con test que nombra el AC, 0 sin test con su ID, 0 en baseline)`. `OK: sin drift.` |
| Suite completa de backend, frontend, scripts y `pre-commit` | No se repitieron en local: las corrió el CI de `main` sobre `2664944` (fila de arriba) |

### 2.2 Corridas parciales anteriores (2026-12-08 y 2026-12-09)

Sobre el árbol de `T-ENG-25` (y las filas "Con `T-ENG-26`"/"Con `T-ENG-27`", sobre el de cada una; ver la cabecera), en el contenedor `backend` salvo `ruff` y `check_spec_state.py`.
El `qa-verifier` ejecutó las de `tests/integrations/engine`, `engine/http`, `mypy`, `ruff` y `check_spec_state.py`. Las
filas que dicen "Con `T-ENG-22`", "Con `T-ENG-23`" o "Con `T-ENG-24`" no se repitieron en esta pasada.

| Comando | Resultado |
|---|---|
| Con `T-ENG-27`: `pytest -rs tests/integrations/contract` | 10 pasan, ningún `skip` (el Fake declara las siete capacidades) |
| Con `T-ENG-27`: `pytest tests/integrations/contract tests/integrations/engine` | 805 pasan |
| Con `T-ENG-27`: `pytest tests/integrations/contract --cov=tests/integrations/contract --cov-branch` | `cases.py` y `harnesses.py`, todas las líneas y ramas; `test_contract.py` 96 %: sin cubrir la línea 35 (`pytest.fail` de la fixture, que solo corre con un adaptador sin harness; la ejercita la mutación de §3.21) |
| Con `T-ENG-27`: `mypy .`, `ruff check` y `ruff format --check` (`tests/integrations/contract/`), `check_spec_state.py` | Sin errores (620 archivos); sin hallazgos (`ruff` 0.17.3 del host); sin drift |
| Con `T-ENG-26`: `pytest tests/integrations/engine` | 785 pasan |
| Con `T-ENG-26`: `pytest tests/integrations/engine/http --cov=apps.integrations.engine.http --cov-branch` | 141 pasan. `logging.py`, `errors.py` y `__init__.py`: todas las líneas y ramas. `client.py`: 99 % (108 sentencias, 24 ramas); sin cubrir la línea 176 (`except httpx.LocalProtocolError`, que `MockTransport` no produce; O-17) |
| Con `T-ENG-26`: `mypy .`, `ruff check` y `ruff format --check` (`engine/http/` y sus tests), `check_spec_state.py` | Sin errores (615 archivos); sin hallazgos; sin drift |
| Con `T-ENG-26`: sonda con el pipeline real de logs (`config.settings.test`, `organization_id` ligado, URL, query, header y cuerpo con valores marcados) | El evento sale con los 13 campos de §3.11 y `organization_id`, a INFO en un 201 y a WARNING en un 503; ningún valor marcado. El logger `httpx` sigue escribiendo al lado la ruta concreta (O-20) |
| `pytest tests/integrations/engine` | 735 pasan en la verificación; 747 tras los ajustes de la revisión previa (12 tests más en `test_client_config.py`) |
| `pytest tests/integrations/engine/http --cov=apps.integrations.engine.http --cov-branch` | 91 pasan. `engine/http/client.py`: 96 % (85 sentencias, 20 ramas); sin cubrir las líneas 111-112 (el `except` al armar el pedido) y 135-136 (`httpx.DecodingError`), ver §4. `errors.py` y `__init__.py`, todas las líneas y ramas |
| `pytest tests/integrations/engine/http --cov=apps.integrations.engine.http --cov-branch`, con `T-ENG-24` | 57 pasan (antes de los ajustes); `engine/http/errors.py` con todas las líneas y ramas (42 sentencias, 12 ramas) |
| `pytest tests/integrations/engine/test_event_account.py tests/integrations/engine/fake/test_no_raw_body.py --cov=apps.integrations.engine.events --cov-branch` | Con `T-ENG-23`: 8 pasan; `engine/events.py` con todas las líneas y ramas |
| `pytest tests/config tests/architecture tests/integrations/engine`, con `infra/`, `env.example`, `.github/` y `frontend/src` montados, como en CI | Con `T-ENG-22`: 1030 pasan (sesión principal) |
| `pytest tests/integrations/engine --cov=apps.integrations.engine --cov=apps.integrations.providers --cov-branch` | Con `T-ENG-22`: 632 pasan; 98 % en total. En `providers/fake/`, con `webhooks.py`, todas las líneas y ramas. Dato informativo: el gate de RNF-ENG-03 es `T-ENG-30` |
| `pytest tests/integrations/engine/fake` | Con `T-ENG-23`: 178 pasan; 1 es de `T-ENG-23` (`test_no_raw_body.py`) y 35 de `T-ENG-22` (`test_fake_webhooks.py`). `T-ENG-24` y `T-ENG-25` no tocan el Fake |
| `pytest tests/integrations/test_keyring_settings.py` | No se repitió: `T-ENG-22` a `T-ENG-25` no tocan settings. Con `T-ENG-21`, 39 pasan |
| `mypy .` | Sin errores (612 archivos) |
| `ruff check` y `ruff format --check` | Sin hallazgos en `engine/http/`, `tests/integrations/engine/http/` y `tests/fakes/engine.py` (`ruff` 0.17.3 del host; el fijado es 0.17.6, el de CI y `pre-commit`) |
| `python scripts/check_spec_state.py` | Sin drift |
| `import apps.integrations.engine` sin Django (sonda) | No carga `httpx`; `import apps.integrations.engine.http` sí. Es lo que justifica exportar el cliente desde `engine/http/` y no desde `engine/__init__.py` (§3.19) |
| Arranque en dev con el Fake registrado | No se repitió: `T-ENG-22` a `T-ENG-25` no tocan settings ni Compose. El registry acepta la clase con sus siete capacidades y `webhook_max_age` (`test_AC_ENG_09_fake_schema_read_through_registry` la registra). En `T-ENG-17`, `backend`, `worker` y `beat` llegaron a *healthy* |
| Suite completa de backend, frontend, scripts y `pre-commit` | No ejecutados en esta pasada |

### 2.3 Pasada de `T-ENG-34..36` (2026-12-23, sobre `ce2cf1f`)

Worktree en la rama `log/2026-12-23-verify-total-deadline`, que sale de `ce2cf1f`, con el test nuevo de esta verificación
(`test_AC_ENG_35_deadline_during_read_after_write_is_unknown`, commit `8f66a22`; ningún cambio de código de producción).
Imagen `centro-pagos-backend:dev` con el worktree entero montado en `/repo` (`-w /repo/backend`, `config.settings.test`),
contra PostgreSQL y Redis descartables propios, sin los volúmenes de desarrollo. `check_spec_state.py` y `scripts/tests`,
desde el host.

| Comando | Resultado |
|---|---|
| `pytest -q -p no:cacheprovider --cov=apps --cov-branch` (suite completa del backend) | **6201 pasan**, sin fallos ni `skip` (1327 s). Con el repo entero montado también pasan los dos tests que leen `.github/`. Cobertura de `apps/`: 12237 sentencias, 123 sin cubrir → **98,99 % de líneas**; 2046 ramas, 95 parciales → **95,36 % de ramas** |
| `pytest -rs tests/integrations/engine tests/integrations/contract --cov=apps.integrations.engine --cov=apps.integrations.providers.fake --cov-branch` | **859 pasan**, ningún `skip`. Motor + Fake: 1784 sentencias, 24 sin cubrir → **98,65 % de líneas**; 402 ramas, 9 parciales → **97,76 % de ramas** (gate `integrations-engine` 90/90). `deadline.py`, `adapter_core.py`, `values.py` y `http/errors.py`, todas las líneas y ramas; `http/client.py` 98 %: sin cubrir las líneas 187 y 233 (`httpx.LocalProtocolError` → `AdapterContractError`, que `MockTransport` no produce; sigue O-17) |
| `pytest tests/integrations/engine tests/integrations/api/test_connection_test_hang.py tests/logging` | **1080 pasan** (34 s) |
| `pytest tests/integrations/engine/http/test_operation_deadline.py` | 27 pasan (3,2 s; ninguna espera real pasa ~0,3 s + la tolerancia de 0,5 s) |
| Mutación: en `engine/adapter_core.py`, `if not (error.retryable and write_sent()):` → `if True:` (sin la conversión de `run_hook`), revertida después | Fallan 9 de 27 en `test_operation_deadline.py`: el test nuevo (`ProviderUnavailable` en vez de `ProviderUnknown`), `…_retryable_after_write_is_unknown` (503, 429, `read-timeout`, `unreadable`), `…_invalid_json_decoded_after_write_is_unknown`, `…_adapter_raised_retryable_after_write_is_unknown` (los dos) y `…_nested_write_then_outer_503_is_unknown`. Revertida: 27 pasan |
| `ruff check .`, `ruff format --check .` y `mypy .` (en el contenedor) | Sin hallazgos (730 archivos formateados); `mypy`: sin errores (705 archivos) |
| `pytest -c scripts/pytest.ini scripts/tests` (host, Windows) | 989 pasan, 22 deseleccionados, 1 falla: `test_AC_PLT_26_pip_audit_is_isolated_from_planted_modules`, por la codificación de la consola de Windows al leer el `stderr` del subproceso (`UnicodeDecodeError`); falla igual con el árbol limpio en `ce2cf1f`, no es de esta pasada. En CI (Linux) corre en el job `tests` |
| `python scripts/check_spec_state.py` (después de pasar `T-ENG-35` a ✅, sacar AC-ENG-35 y AC-ENG-36 de `allow_missing_tests` y `--write`) | `03-integrations-engine: 36 tareas (36 ✅); 36 AC (36 con test que nombra el AC, 0 sin test con su ID, 0 en baseline)`. `OK: sin drift.` |
| Frontend y `pre-commit` | No se repitieron: `T-ENG-34..36` no tocan el frontend. Todos los checks del head de cada PR, en verde (`gh pr view`): #297 sobre `04ed502` (12), #298 sobre `ce18418` (12) y #299 sobre `097ec04` (11), incluido `zona-roja` |

### 2.4 Pasada de `T-ENG-37..38` (2026-12-23, sobre `f50064c`)

Worktree en la rama `spec/04-verify-q452`, que sale de `main` = `f50064c` (#309, la última de la serie Q-452), sin cambios de
código ni de tests. Imagen `centro-pagos-backend:dev` con el worktree entero montado en `/repo` (`-w /repo/backend`,
`config.settings.test`), contra PostgreSQL y Redis descartables propios. La misma corrida verifica SPEC-04
(`specs/04-integration-management/verification.md §2.1`).

| Comando | Resultado |
|---|---|
| `pytest --create-db -q --tb=short -p no:cacheprovider --cov=apps --cov=config --cov-branch --cov-report=json:coverage/backend.json` (suite completa del backend) | **6345 pasan**, sin fallos ni `skip` (1283,6 s). Cobertura `apps/**` + `config/**`: 13319 sentencias, 134 sin cubrir → **98,99 % de líneas**; 2248 ramas, 2150 cubiertas → **95,64 % de ramas** |
| `python scripts/check_coverage.py --config <TOML con los gates backend e integrations-engine> --root .`, sobre ese reporte (el mismo cálculo que el job `coverage`) | `backend lines 98.99% (13185/13319) >= 85%`, `backend branches 95.64% (2150/2248) >= 85%`, **`integrations-engine lines 98.65% (1830/1855) >= 90%`**, **`integrations-engine branches 98.11% (416/424) >= 90%`**, `2 gate(s) passed` |
| Por archivo, del mismo reporte | `engine/field_migrations.py` 97 % (54 sentencias, 16 ramas; sin cubrir 107-108, el `except` de un `Mapping` que falla al leerse, O-41); `engine/registry.py` y `providers/fake/**`, sin cambios en lo que cubren |
| CI de `main` en `f50064c` | Run `ci` 51438672375, **success**: `lint`, `file-size`, `secrets`, `deps-audit`, `typecheck`, `architecture`, `tests`, `coverage`, `migrations` y `build` |
| `python scripts/check_spec_state.py` (con T-INT-61 en ✅) | `03-integrations-engine: 38 tareas (38 ✅); 37 AC (37 con test que nombra el AC, 0 sin test con su ID, 0 en baseline)`. `OK: sin drift.` |
| Frontend y `pre-commit` | No se repitieron: `T-ENG-37..38` no tocan el frontend. Los checks de cada PR, en verde sobre su head (#302 sobre `d574cc7`, #304 sobre `90e5234`, incluido `zona-roja`) |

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
| design §3.4 (atributos), RN-ENG-02 | Los diez atributos con su tipo; los opcionales, con el valor por defecto del diseño | Cumple. Exigirlos es del registry (§3.8) |
| design §3.4 (plantillas), RN-ENG-02 | Redefinir cualquiera de las 12 operaciones da `TypeError`, en la subclase, en una nieta o por un mixin | Cumple; ver O-3 |
| design §3.4 (construcción), RN-ENG-03 | Exige un `IntegrationContext`, lo guarda sin copiarlo y no llama a ningún gancho | Cumple |
| design §3.4 pasos 1, 3 y 5 | El control de capacidad va antes de `run_operation`; el tipo del resultado se comprueba adentro, así que el log dice `error` | Cumple |
| design §4.3, RF-ENG-07 | `ProviderAuthError` → `AUTH_INVALID`; `ProviderUnavailable`/`ProviderRateLimited` → `UNREACHABLE`; el resto se propaga | Cumple. Una falla devuelta en vez de lanzada: §3.10 |
| RF-ENG-06 | `validate_fields` es de clase, devuelve `()` y se puede redefinir | Cumple |
| RN-ENG-06 | `provider_idempotency_value` es de clase, por defecto la identidad, y se puede redefinir | Cumple. Recibir la clave: §3.4 |

### 3.3 T-ENG-12

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | `get_charge` y `find_charge` exigen `PAYMENT_STATUS` antes que los argumentos; sin ella no hay gancho ni log | Cumple |
| design §3.4 paso 2, RF-ENG-03 | `ref` es un `ProviderRef`; `external_reference` cumple `^[A-Za-z0-9_-]{1,64}$`. Si no, `ContractValueError` que nombra el campo, sin gancho ni log | Cumple |
| design §3.4 paso 5, RF-ENG-03 | Otro tipo, otro `provider_ref` (`get_charge`) u otra `external_reference` (`find_charge`) → `AdapterContractError` sin valores en el mensaje. Se comprueba dentro de `run_operation`: el log dice `error` y, por ser lecturas, no se envuelve | Cumple |
| RN-ENG-11 | `find_charge` devuelve `None` solo si el gancho devuelve `None`; otro valor vacío (`{}`) es un error. Un error tipado nunca se convierte en `None` (sonda) | Cumple en el motor. El camino completo tras un timeout, con el Fake: §3.12 |
| RN-ENG-14, RN-ENG-16 | La plantilla devuelve el mismo objeto del gancho: no cambia monto, moneda ni devoluciones | Cumple en las lecturas |

Comprobación fuera de la suite, en una copia: los tests detectan 15 de 16 mutaciones de `adapter.py` y `operations.py`;
la que pasaba altera el monto en `find_charge`, y por eso se sumó ese caso. Una sonda con las dos lecturas confirmó que los errores tipados y la
excepción ajena se propagan, y que un `ContractValueError` del gancho da `invalid_provider_response` con alerta.

### 3.4 T-ENG-31

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | `create_charge` comprueba el tipo del pedido y después la capacidad de su método; `cancel_charge` y `refund`, primero la capacidad | Cumple |
| design §3.4 paso 2, RN-ENG-14, RN-ENG-15 | Monto, moneda y vencimiento se rechazan antes del gancho. Moneda y rango se leen de la clase, no de la instancia; si el adaptador no declara rango, no pasa ninguno | Cumple |
| RN-ENG-06 | `cancel_charge` y `refund` rechazan una clave que no es un UUID en minúscula; en `create_charge` la valida el DTO. La clave llega igual al gancho y al log | Cumple en el motor. La misma clave sin duplicar: con el Fake, §3.12 a §3.14; en el contrato, `T-ENG-27` |
| RN-ENG-11, Q-330 | Otro tipo, otra `external_reference` (`create_charge`), otro `provider_ref` (`cancel_charge`, aunque venga `CANCELED` o `PAID`) o un estado fuera de la lista → `ProviderUnknown(adapter_error)` con alerta | Cumple en el motor. El timeout y el camino posterior: con el Fake, §3.12; con el cliente HTTP, `T-ENG-24` y `T-ENG-26` |
| RN-ENG-16, Q-331 | `refund` exige un monto explícito y devuelve el mismo `RefundResult` aunque el monto informado difiera del pedido; el log dice `ok` | Cumple en el motor. Comparar y alertar es de SPEC-06; el reflejo en `get_charge`, con el Fake: §3.14 |
| RN-ENG-19 | Los ocho estados, según la fila de AC-ENG-24; el `ProviderRef` se mira antes que el estado | Cumple; con el Fake, §3.13 |

Comprobación fuera de la suite, en una copia: los tests detectaron 29 de 30 mutaciones de las tres escrituras. La restante
(`provider_code` leído de la instancia en `cancel_charge`) la detectan desde los ajustes de la revisión previa. Una sonda con las tres confirmó que un error tipado del gancho se propaga tal cual, que una excepción ajena
da `ProviderUnknown(adapter_error)` sin su mensaje y que un `ContractValueError` da `ProviderUnknown(invalid_provider_response)`.

### 3.5 T-ENG-13

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | `verify_webhook` y `parse_webhook` exigen `WEBHOOKS` antes que los argumentos; sin ella no hay gancho ni log | Cumple |
| design §3.4 paso 2, RN-ENG-09 | El gancho recibe el mismo objeto `bytes`, aunque no sea UTF-8, y el mismo `now`. Los nombres de los headers pasan a minúscula; sus valores y `query` no cambian | Cumple |
| design §3.4 paso 2, RN-ENG-08 | Headers que solo difieren en mayúsculas, o `headers`/`query` que no son un mapa de `str` a `str` → `ContractValueError` que nombra el campo, sin valores, sin gancho ni log | Cumple |
| design §3.4 paso 5, RN-ENG-09, C-07 | Un gancho de `verify_webhook` que devuelve algo distinto de `None` (`False`, `True`, `0`, `""`, un evento) → `AdapterContractError`, y el log dice `error`. `WebhookVerificationError` se propaga tal cual | Cumple en el motor. La firma y la antigüedad son del adaptador (`T-ENG-22`, `T-ENG-27`); los dos ganchos y `webhook_max_age` los exige el registry (§3.8) |
| design §3.4 paso 5, RF-ENG-03 | `parse_webhook` devuelve el mismo `ProviderEvent` del gancho; otro tipo → `AdapterContractError` | Cumple; el log de ese error no tiene test (§4) |
| `adapter_core.py`, sin cambio de comportamiento | Atributos, construcción, `require_capability` y la llamada a `run_operation` son los de `adapter.py`. En los tests previos solo cambian un import, el nombre del test de AC-ENG-16 y sus dos casos nuevos | Cumple; `adapter.py` queda en 290 líneas |

Comprobación fuera de la suite, en una copia: los tests detectaron 33 de 34 mutaciones de las dos operaciones y de
`adapter_core.py`; la restante la detectan desde que se reforzó el test de `parse_webhook`. Una sonda confirmó que un gancho sin implementar, uno asíncrono o una excepción
ajena nunca dan un aviso por verificado, y que el log no lleva el cuerpo ni los headers.

### 3.6 T-ENG-32

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 1, RN-ENG-02, RN-ENG-13 | Las cuatro operaciones exigen `POS_MANAGEMENT` antes que los argumentos, y la leen de la clase; sin ella no hay gancho ni log | Cumple |
| design §3.4 paso 2, RF-ENG-03 | `store_ref` es `None` o un `ProviderRef`; el pedido es un `EnsureStore` o un `EnsurePos`, según la operación. Si no, `ContractValueError` que nombra el campo, sin gancho ni log | Cumple; ver §4 |
| design §3.4 paso 5, Q-316 | `list_*` exige una tupla de su DTO y devuelve la misma, sin recortar. Más de `list_limit` → `ProviderValidationError(too_many_resources)`, y el log lleva ese `reason`. El tope se lee de la clase; con el valor por defecto, 500 pasan y 501 no (sonda) | Cumple en el motor. Si el adaptador recorta la lista por su cuenta, el motor no lo ve. El Fake no recorta (§3.15) |
| design §3.4 paso 5, RF-ENG-03 | `list_pos(store_ref=S)` rechaza toda la lista si un POS es de otro Store o no tiene Store; no lo filtra | Cumple en el motor |
| design §3.3 ("mutante"), RN-ENG-12 | En `ensure_*`, una excepción ajena o un resultado que no es un `ProviderRef` → `ProviderUnknown(adapter_error)` con alerta y sin el mensaje original. `pos_store_mismatch` se propaga tal cual; también `ProviderUnavailable(timeout)` y `ProviderUnknown(existence_ambiguous)` (sonda). El gancho corre una sola vez, sin reintento | Cumple en el motor. Buscar antes de crear, reusar sin modificar y no crear ante la duda son del adaptador: AC-ENG-13 y AC-ENG-14 (el Fake, §3.15; el contrato, `T-ENG-27`) |
| RN-ENG-06, Q-312 | `ensure_*` no recibe `idempotency_key`; el log la lleva en `null` | Cumple |
| DoD, `C-14` | `adapter_pos.py` tiene 105 líneas (tope ~120) y `adapter.py` queda en 286. `require_ref` pasa a `adapter_core.py` sin cambiar el mensaje de las operaciones de cobro | Cumple |

Comprobación fuera de la suite, en una copia: los tests detectaron 46 de 47 mutaciones de `adapter_pos.py`, `operations.py`,
`adapter_core.py` y `MUTATING_OPERATIONS`. La restante (`list_pos("")`) y otra que encontró la
revisión previa (filtrar por Store antes de mirar el tope) las detectan los tests reforzados.

### 3.7 T-ENG-14

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.8, RN-ENG-01 | `register` acepta solo una subclase de `BaseAdapter` con un `provider_code` que cumple `^[a-z][a-z0-9_]{1,31}$` (2 y 32 caracteres pasan; 1 y 33, no) y que no esté registrado. El rechazo nombra la clase y, si el problema es el código, también el código; el registry no cambia | Cumple. El resto de la validación de la clase: §3.8 |
| design §3.8, §3.12 fila 2, RF-ENG-01 | `get` y `codes` son de instancia; dos registries no comparten nada. `get_registry()` devuelve siempre la misma instancia, vacía al iniciar con los settings de test (sonda) | Cumple. Poblarla en `ready()`: §3.9 |
| design §3.8, §3.12 fila 20 | `registry_override` deja solo las clases pedidas, admite anidarse y repone el registry anterior aunque el bloque falle; con una lista inválida no llega a cambiarlo (`test_RF_ENG_01_registry_override_swaps_the_registry_of_the_process`) | Cumple. Con el `FakeAdapter`: §3.10 |

Comprobación fuera de la suite, en una copia: los tests detectaron 30 de 32 mutaciones de `registry.py` y
`registry_override`. De las dos restantes, admitir mayúsculas después de la primera letra del código tiene ahora su caso
(`mercadoPago`); quitar `from None` en `get` solo cambia el traceback.

### 3.8 T-ENG-15

Rechazos de design §3.8. Cada uno es un `EngineConfigurationError` que nombra la clase y el código, y no registra nada.

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-02, design §3.4 (atributos) | Se rechaza un atributo que falta o de otro tipo: `capabilities` y `environments` solo como `frozenset` de su enum (ni `set` ni strings sueltos) y `environments` no vacío; `display_name` no vacío; `field_schema`; monedas con formato ISO 4217; `charge_expiration`; `webhook_max_age` positivo | Cumple; ver §4 |
| RN-ENG-13, C-04 | Una capacidad de cobro sin `PAYMENT_STATUS` | Cumple; al iniciar la app: §3.9 |
| RN-ENG-13 | Cada uno de los 12 ganchos sin implementar, o que no se puede llamar, si su capacidad está declarada; `_test_connection`, siempre. Sin la capacidad, el gancho no se exige. Un gancho que aporta un mixin vale (sonda) | Cumple |
| RN-ENG-14, RN-ENG-15 | Una capacidad de cobro sin `supported_currencies` o sin `charge_expiration`; sin capacidad de cobro son opcionales | Cumple |
| RN-ENG-09 | `WEBHOOKS` sin `webhook_max_age` | Cumple |
| RF-ENG-06 | `branch_link` no vacío sin `POS_MANAGEMENT` | Cumple |
| RF-ENG-06, "un esquema que no se pudo construir" | `FieldSchema` falla al definir la clase, antes de `register` (`test_field_schema.py`). Ese error nombra el campo, no la clase ni el código | Cumple: al iniciar, el loader agrega la ruta del adaptador (§3.9) |
| RNF-ENG-01, Q-316 | `http_timeouts` es `None` o `HttpTimeouts`; `list_limit` es un `int` de 1 a 10 000 (los bordes pasan; `0`, `10001` y `True`, no) | Cumple. El registry no sabe si el adaptador usa red: exigir los timeouts en ese caso es de `T-ENG-25` |
| RN-ENG-02 (O-3) | Una plantilla del motor reemplazada después de crear la clase (las 12), o en una clase cuya base anula `__init_subclass__` (sonda) | Cumple; ver §4 |

Comprobación fuera de la suite, en una copia: los tests detectaron 48 de 54 mutaciones de `registry.py`. De las seis
restantes, tres no cambian el comportamiento y las otras tres correspondían a dos casos sin test, agregados después
(plantilla tapada en una clase intermedia y `webhook_max_age` corto).

### 3.9 T-ENG-16

| Regla | Comprobado | Resultado |
|---|---|---|
| RF-ENG-01, design §3.8 | `ready()` carga la lista de settings en un registry nuevo y lo reemplaza solo al final: si una ruta falla, queda el anterior, sin cambios | Cumple |
| RF-ENG-01, RF-ENG-06 | Una ruta mal escrita, que no existe, que no es un adaptador o cuyo módulo falla al importarse (incluido un `FieldSchema` inválido) → `ImproperlyConfigured` que nombra la ruta. La lista tiene que ser una tupla | Cumple |
| RN-ENG-01, RN-ENG-13, AC-ENG-29 | Un duplicado, un cobro sin `PAYMENT_STATUS` o un flag que falta detienen, en un proceso nuevo, `django.setup()`, la importación de `config.wsgi`, la app de Celery, `manage.py check` e `integrations_generate_key`; con la lista válida, los cinco arrancan (sonda) | Cumple |
| design §10 | `load_providers()` corre antes que `require_keyring()` | Cumple |
| RN-ENG-10, Q-318 | Un proveedor entra con su ruta en settings y su flag, sin tocar `engine/`. `INTEGRATIONS_PROVIDER_FAKE` existe y está apagado por defecto. Una variable de entorno `INTEGRATIONS_PROVIDERS` no cambia la lista (sonda) | Cumple en parte: la regla de arquitectura es de `T-ENG-28`; el primer paquete en `providers/`: §3.10; la tabla `providers`, de Q-416 de 04 |
| design §3.8 (Django) | `loading.py` es el único archivo del motor que importa Django | Cumple hoy (búsqueda); la regla es de `T-ENG-28` |

Comprobación fuera de la suite, en una copia: los tests detectaron 24 de 27 mutaciones de `loading.py`, `apps.py`,
`registry.py`, el flag y `test.py`. De las tres restantes, quitar `from error` solo cambia el traceback, quitar la lista de
`test.py` no cambia nada mientras la de `base.py` esté vacía, y la tercera (`load_providers()` adentro del `if` de
`ready()`) ya la detecta `test_RF_ENG_01_ready_loads_providers_before_keyring`. También se corrigieron en este PR: el `get`
de un código ajeno sobre el registry cargado desde settings, y el test del flag del Fake, que dependía del entorno.

### 3.10 T-ENG-17

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 5, Q-332, RF-ENG-07 | Si el gancho devuelve `AUTH_INVALID` o `UNREACHABLE`, es `AdapterContractError` y el log dice `error` (`test_adapter_base.py::test_RF_ENG_07_returned_failure_is_a_contract_error`). Un guion del Fake con ese resultado da lo mismo (sonda) | Cumple; cierra O-4 |
| design §3.9 (clase), RF-ENG-06 | Código, nombre, ambientes y los cinco campos, con los límites del diseño (leídos en el registry de dev, sonda). Sin capacidades ni vínculo, como pide la ficha | Cumple en parte: las capacidades entran de `T-ENG-19` a `T-ENG-22`. Los tests de la declaración llegaron con `T-ENG-18` (§3.11) |
| design §3.9 (estado), RF-ENG-05 | Los guiones salen en orden y una sola vez, para cualquier instancia; `reset()` borra guiones y operaciones | Cumple. Las cuentas se derivan del token y no se guardan; cobros, Stores y POS son de las tareas siguientes |
| design §3.9 (registro), RN-ENG-08 | Cada llamada queda en `world.operations`, también si falla, sin credenciales ni pedido | Cumple |
| design §3.9 (modo dev) | Sin guion: cuenta derivada del token, distinta para cada uno, sin el token adentro; `fake-auth-invalid…` → `AUTH_INVALID`; `fake-unreachable…` → `UNREACHABLE(timeout)` | Cumple |
| RN-ENG-03, AC-ENG-27 | El `FakeAdapter` recibe `account_id` en su contexto, pero ninguna operación suya lo usa todavía. El test fija que está disponible y que no reemplaza a la cuenta que informa el proveedor (SPEC-04 las compara) | Cumple |
| RN-ENG-10, Q-318 | El Fake entra solo con su paquete y la ruta en `dev.py` (el cambio en `engine/` es por Q-332). Con settings de dev, `codes()` es `{"fake"}` y el flag está apagado; con los de test, vacío (sonda). `base.py` y `prod.py` no lo registran. Compose fija el flag en `"false"`: para probar el Fake se prende con un override fuera del repo | Cumple. Impedir el arranque con `fake` en `prod` es de 04 (`T-INT-21`) |

Comprobación fuera de la suite, en una copia: los tests detectaron 22 de 40 mutaciones de `providers/fake/`,
`test_connection`, `require_connected` y los settings. Las que afectan AC-ENG-10, AC-ENG-11 o AC-ENG-27 (resultado, `reason`,
cuenta, token filtrado, operación mutante registrada) se detectan. De las 18 restantes, una solo cambia el texto de un error
y dos se cubrieron antes del commit: el registro de una llamada que falla y `OperationRecord.mutating`. De las otras 15, `T-ENG-18`
cubrió las 8 de la declaración del Fake (§3.11) y 7 siguen en §4. También antes del commit, dos hilos que compiten por el último guion dejaron de poder dar `IndexError`, y el fixture
vacía `world` al empezar y al terminar cada test.

### 3.11 T-ENG-18

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.9 (variantes), RN-ENG-02 | `fake_adapter_class` devuelve cada vez una subclase nueva de `FakeAdapter` con los atributos pedidos, y `FakeAdapter` no cambia (`test_RF_ENG_05_variant_classes_are_fixed_and_registrable`, los diez atributos que admite, con `qr_requires_pos_ref` de `T-ENG-19`) | Cumple. Además de lo que enumera el diseño, admite `display_name` y `environments`; no admite `http_timeouts`, porque el Fake no hace red |
| RF-ENG-05 | Un nombre que no es una declaración da `TypeError`: un error de tipeo no deja el valor por defecto en silencio (`test_RF_ENG_05_unknown_declaration_is_rejected`) | Cumple |
| RF-ENG-01, RN-ENG-13 | La variante no se valida al crearla sino al registrarla: con `QR_PAYMENT` sola, `register` la rechaza (`test_RF_ENG_05_variant_is_validated_by_the_registry`) | Cumple |
| RN-ENG-02, RN-ENG-13, AC-ENG-16 | Sin cada capacidad, la operación falla antes del gancho. Las variantes no se registran, como pide la ficha: al Fake le faltan esos ganchos | Cumple. Sin el control, los siete casos llegan al gancho y fallan (mutación). `world.operations == []` ya detecta por sí solo los casos de cobro, cancelar y devolver, que registran la operación (sonda), y desde `T-ENG-21` el de `list_stores`, que también la registra. El de webhooks lo detecta el tipo de error: verificar y leer no registran operaciones, y desde `T-ENG-22` el gancho existe, pero con `b"{}"` daría `webhook_unparseable` |
| RF-ENG-06, AC-ENG-09 | Nombre, ambientes y los cinco campos del Fake, con los valores de design §3.9, leídos por `get_registry()` | Cumple. `location` llegó con `T-ENG-21` (§3.15) |

Comprobación fuera de la suite, en una copia: los 12 tests nuevos detectaron 34 de 38 mutaciones de `providers/fake/`,
`adapter_core.py` y `registry.py`. Se detectan las 15 del nombre, los ambientes y el esquema del Fake, y quitar el control de
cada capacidad hace fallar solo su caso. De las cuatro restantes, una cambia el nombre interno de la clase,
dos las cubre `T-ENG-19` y una está en §4.

### 3.12 T-ENG-19

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-06, C-03 | Misma clave y mismo cuerpo: el mismo cobro. Otro cuerpo: `idempotency_conflict`. La clave vale por cuenta: otra cuenta con la misma clave crea su propio cobro (`test_RF_ENG_05_charges_belong_to_the_account`) | Cumple. La moneda también es parte del cuerpo |
| RN-ENG-06, concurrencia | `test_RN_ENG_06_same_key_at_once_creates_one_charge`: dos hilos con la misma clave y una espera al crear dan el mismo resultado y un solo cobro. Sin el lock falla (10 de 10 corridas); con él pasa (10 de 10) | Cumple dentro de un proceso. Entre procesos no vale: `FakeWorld` es por proceso (design §3.9) |
| RN-ENG-11, Q-306 | El guion `ChargeOutcome(lost=…)` crea el cobro y pierde la respuesta; una excepción como guion no crea nada. Tras un `ProviderRejected`, `find_charge` da `None` y la misma clave puede crear (`test_RF_ENG_05_rejection_script`, de `T-ENG-20`) | Cumple |
| RN-ENG-11, RF-ENG-03, Q-333 | `test_RN_ENG_11_find_charge_with_several_matches_is_ambiguous`: con dos cobros de la misma referencia, `find_charge` da `ProviderUnknown(existence_ambiguous)`, no `retryable`; `get_charge` sigue dando cada uno. Para otra cuenta esos cobros no existen: `None` (sonda) | Cumple. El motor no alerta: la alerta es de SPEC-06 (RN-CHG-05) |
| RN-ENG-14, C-02, RF-ENG-04 | El monto viaja como texto y vuelve a `Decimal` con `provider_amount`; el resultado lleva el reportado. `1500.5` → `1500.50`; `1500.001` y `0.00` → `invalid_provider_response` con alerta (AC-ENG-33, §3.13) | Cumple |
| RN-ENG-15 | Rango de 30 s a 3 h (`test_RF_ENG_05_default_charge_declarations`), con los dos bordes aceptados (sonda). El vencimiento se calcula al crear, no cambia al reintentar y se convierte a UTC. Uno sin zona no se completa: `invalid_provider_response` (AC-ENG-33) | Cumple |
| RF-ENG-04 | Un estado que el contrato no tiene es `UNKNOWN` (`test_RF_ENG_04_unmapped_state_is_unknown`). `qr_data` solo con `QR` | Cumple |
| RF-ENG-05, design §3.9 | Cada pedido queda en `world.operations` con su valor de idempotencia, su cobro y si creó, también si hay conflicto o se pierde la respuesta. Las lecturas también quedan, sin marcar una creación (`test_RF_ENG_05_created_charge_is_read_and_found`). Ni el token ni la descripción quedan en `world` (sonda) | Cumple. Cambio de forma: en vez de los índices del diseño hay una lista de cobros por cuenta que se recorre; el resultado es el mismo |
| RF-ENG-05, guiones | `world.script` rechaza con `TypeError` un resultado de otra operación, `lost` en una lectura y un campo que el cobro no tiene (`test_RF_ENG_05_impossible_script_is_rejected`). El guion de una lectura no cambia el cobro guardado | Cumple |
| RN-ENG-18 | La respuesta simulada lleva el campo marcador, que no llega al `ChargeResult` ni al log (sonda) | Cumple. El test es de `T-ENG-23` (AC-ENG-23) |

Comprobación fuera de la suite, en una copia: los tests del Fake detectaron 71 de 84 mutaciones de `providers/fake/`,
`engine/adapter.py` y `engine/adapter_core.py`, entre ellas las nueve de Q-333, quitar el lock, perder los centavos e ignorar
la moneda. De las 13 restantes, una no cambia nada observable (devolver el `dict` guardado sin copiar), cinco las detectan los tests de
`T-ENG-20` (§3.13), una es de `T-ENG-23` (marcador), una ya no aplica (`id` en un guion) y cinco siguen en §4.

### 3.13 T-ENG-20

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-19, Q-311, Q-324 | Un cobro pendiente queda `CANCELED`, también para `get_charge` (`test_RF_ENG_05_cancel_pending_charge_is_kept`). Los demás estados no cambian: la respuesta es la de AC-ENG-24 | Cumple |
| RN-ENG-06, C-03 | La clave vale por cuenta, operación y valor: la de la creación sirve para cancelar. La misma clave con otro cobro da `idempotency_conflict` y ese cobro no cambia (`test_RN_ENG_06_cancel_key_belongs_to_one_charge`). Si el cobro no existe, la clave queda libre (sonda) | Cumple |
| RN-ENG-06, concurrencia | Crear, cancelar y leer usan el mismo lock. `test_RN_ENG_06_same_key_at_once_creates_one_charge` pasa 10 de 10 corridas y falla sin el lock de crear. Un error lo libera. 400 cancelaciones y lecturas en 8 hilos dan siempre `CANCELED` (sonda) | Cumple dentro de un proceso. Cancelar y leer sin lock no hacen fallar ningún test (§4) |
| RN-ENG-11, Q-306 | `test_RN_ENG_11_cancel_after_ambiguous_timeout`: si canceló, `get_charge` da `CANCELED`; si no, `PENDING`. En los dos casos, reintentar con la misma clave da `CANCELED` | Cumple |
| RN-ENG-05, RN-ENG-14, RN-ENG-15, Q-327 | Un monto que no es un número o una fecha ilegible es `invalid_provider_response`, igual que los datos de AC-ENG-33. También `NaN`, `Infinity`, un negativo, un texto vacío, `1,5`, más de 12 dígitos y una moneda mal formada (sonda) | Cumple. Una fecha que se sale de rango al pasarla a UTC también (O-10, resuelta) |
| RN-ENG-05, RF-ENG-05 | Excepción ajena: AC-ENG-25. Rechazo: `test_RF_ENG_05_rejection_script`, al crear y al cancelar, da `ProviderRejected` sin efecto y la clave se puede volver a usar | Cumple |
| RF-ENG-05, guiones | `CHANGEABLE` dice qué operaciones admiten `ChargeOutcome` y qué campos cambian. `id` no se puede cambiar (`test_RF_ENG_05_impossible_script_is_rejected`) | Cumple; cierra O-9 |
| RF-ENG-05, registro | `cancel_charge` queda en `world.operations` con su clave y su cobro, sin marcar una creación. Una operación que falla por un guion también queda | Cumple |
| Cuentas | Cancelar con otro token un cobro ajeno da `ProviderNotFound`, y el cobro no cambia (`test_RF_ENG_05_cancel_charge_of_another_account_is_not_found`) | Cumple |
| RF-ENG-03, Q-333 | El docstring de `find_charge` dice que varios cobros dan `existence_ambiguous`. `engine/adapter.py` no tiene otro cambio | Cumple |

Comprobación fuera de la suite, en una copia: los tests del Fake detectaron 87 de 105 mutaciones de `adapter.py` y `world.py`.
De las 18 restantes, dos no cambian nada observable (devolver el `dict` sin copiar; el texto del `ContractValueError`, que
el motor descarta), una es de `T-ENG-23` (marcador) y 15 no tenían test. Antes del commit se sumaron los de tres: cancelar
un cobro que no es el primero de la cuenta (2) y repetir una clave después de cancelar (1). Las otras 12 están en §4.

### 3.14 T-ENG-33

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-16, saldo | El saldo es el total del cobro menos las devoluciones que no fallaron: una `PENDING` o `UNKNOWN` lo ocupa y una `FAILED` no (`test_AC_ENG_20_refund_not_done_yet_keeps_the_charge_paid`, con el saldo exacto y un centavo más). El total es el que informa el proveedor, no el pedido (sonda) | Cumple |
| RN-ENG-16, estado del cobro | Solo las devoluciones `SUCCEEDED` lo cambian: `REFUNDED` si suman el total, `PARTIALLY_REFUNDED` si no. Un cobro pendiente, cancelado, vencido, fallido, ya devuelto o en un estado desconocido da `ProviderRejected` y no cambia (`test_RN_ENG_16_only_a_paid_charge_is_refunded`) | Cumple |
| RN-ENG-06, C-03 | `test_RN_ENG_06_same_key_refunds_once`: la misma clave da la misma devolución; con otro monto u otro cobro, `idempotency_conflict` con una alerta. La clave de la creación sirve para devolver. Un rechazo no usa la clave (`test_AC_ENG_20_refund_over_refundable_is_rejected`) | Cumple |
| RN-ENG-16, concurrencia | `test_RN_ENG_16_refunds_at_once_never_exceed_the_charge`: de dos devoluciones del total a la vez, se hace una. Pasa 10 de 10 corridas y, sin el lock de `refund`, falla 10 de 10. En 8 hilos, 300 devoluciones de `10.00` sobre `1500.00` hacen 150, y 40 con la misma clave hacen una (sonda) | Cumple dentro de un proceso |
| RN-ENG-11, Q-306 | `test_RN_ENG_11_refund_after_ambiguous_timeout`: si se hizo, `get_charge` ya la muestra; si no, no hay ninguna. En los dos casos, reintentar con la misma clave deja una sola, aunque sea por el total y ya no quede saldo | Cumple |
| RN-ENG-14, Q-331, C-02 | El resultado lleva el monto informado, no el pedido, y ese es el que cuenta para el saldo y el estado (`test_RN_ENG_16_reported_refund_differs_from_requested`, `400.5` → `400.50`). Todo el cálculo es en `Decimal` | Cumple. Comparar y alertar es de SPEC-06 |
| RN-ENG-05, Q-327 | Una devolución informada con `10.001`, `0.00`, `-5.00`, `NaN` o un texto es `invalid_provider_response`, al devolver y en `get_charge` (`test_RN_ENG_05_invalid_reported_refund_is_invalid_provider_response`). No agranda el saldo. También `Infinity`, vacío, `1,5` y más de 12 dígitos (sonda) | Cumple |
| RF-ENG-08 | Referencia propia, monto y los cuatro estados; uno que el contrato no tiene es `UNKNOWN` | Cumple |
| RF-ENG-05 | `refund` queda en `world.operations` con su clave, el cobro (no la devolución) y si hizo una. Un guion solo cambia estado, monto y marcador de la devolución. Un rechazo o una excepción ajena guionados no tienen efecto; la segunda da `adapter_error`, sin su mensaje (sonda) | Cumple; ver O-11 |
| Cuentas y cobros | Con otro token, `ProviderNotFound`, y el cobro no cambia (`test_RF_ENG_05_refund_of_another_account_is_not_found`). Devolver un cobro no toca otro de la misma cuenta (`test_RN_ENG_06_same_key_refunds_once`) | Cumple |
| RN-ENG-18 | La devolución simulada lleva el marcador, que no llega al resultado ni al log (sonda) | Cumple. El test es de `T-ENG-23` |

Comprobación fuera de la suite, en una copia: los tests del Fake detectaron 68 de 92 mutaciones de `adapter.py` y `world.py`.
Ocho de las 24 restantes son de `T-ENG-20` y ya estaban en §4. De las 16 de `T-ENG-33`, cuatro no cambian nada observable:
dos copias de `dict`, vaciar las devoluciones en `reset()` (los `id` no se repiten) y las devoluciones en la respuesta de
`cancel_charge` (un cobro que las tiene da siempre error). Una es de `T-ENG-23` (marcador) y 11 no tenían test. Antes del commit se sumaron los de cuatro:
dos cobros de la misma cuenta (3) y un cobro en estado desconocido (1). Las otras siete están en §4. También se sumaron dos
casos de la revisión previa: reintentar una devolución total y un monto informado negativo, que agrandaba el saldo.

### 3.15 T-ENG-21

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-12, reuso | Con la misma `external_key`, `ensure_store` y `ensure_pos` devuelven el recurso que ya está, sin cambiarle el nombre (AC-ENG-13 y `test_RN_ENG_12_ensure_pos_reuses_existing_unchanged`) | Cumple |
| RN-ENG-12, design §4.4 | Un POS de otro Store da `pos_store_mismatch` y no se mueve. Si la consulta de existencia falla o es ambigua, no se crea nada (AC-ENG-14) | Cumple. Un POS sin Store pedido con uno también da `pos_store_mismatch` (sonda); ver O-13 |
| RN-ENG-12, respuesta perdida | `test_RN_ENG_12_retry_after_a_lost_answer_finds_what_was_created`: si se creó y se perdió la respuesta, repetir devuelve lo creado, sin otra creación | Cumple |
| RN-ENG-12, concurrencia | Buscar y crear van bajo el mismo lock que los cobros. `test_RN_ENG_12_two_threads_with_the_same_key_make_one_store`: con una espera entre las dos, dos hilos crean un solo Store. Sin el lock falla (3 de 3 corridas) | Cumple dentro de un proceso |
| RF-ENG-03, Q-316 | `list_pos(S)` descarta los POS de otro Store y los que no tienen; un Store que no existe da una lista vacía. El Fake no recorta: con el tope por defecto, 500 Stores pasan y 501 dan `too_many_resources` (sonda) | Cumple |
| RF-ENG-05, design §3.9 | Las cuatro operaciones quedan en `world.operations`, también si fallan, con el recurso creado o hallado y si hubo creación. `location` y el token no quedan en `world` (sonda) | Cumple. `mutating` sale del tipo de operación: en `ensure_*` es siempre verdadero, y lo que dice si hubo un efecto es `created` |
| RF-ENG-05, guiones | Una lista solo admite un error (`test_RF_ENG_05_a_list_can_only_be_scripted_to_fail`). `ensure_*` admite un error, `changes` sobre lo que crea y `lost`; si el recurso ya existe, los dos últimos no tienen efecto (`test_AC_ENG_13_ensure_store_reuses_existing_unchanged`) | Cumple; ver §4 |
| RN-ENG-05 | Una excepción ajena guionada da `adapter_error` con alerta en `ensure_*` y sale tal cual en las listas (sonda) | Cumple |
| Cuentas y Stores | Con otro token no se ven los Stores ni los POS, y la misma `external_key` crea otro Store. Un POS en un Store que la cuenta no tiene da `ProviderNotFound` y no se crea (`test_RF_ENG_05_ensure_pos_in_a_missing_store_creates_nothing`) | Cumple |
| RF-ENG-06, ficha | `POS_MANAGEMENT` y `location` entran juntos. El registry rechaza una variante sin la capacidad que conserva el esquema (sonda) | Cumple |
| `C-14` | `pos.py` tiene 103 líneas, `adapter.py` 266 y `world.py` 309 | Cumple |

Comprobación fuera de la suite, en una copia: los tests del Fake detectaron 37 de 51 mutaciones de `pos.py` y de lo que cambió
en `adapter.py` y `world.py`, entre ellas crear a ciegas, renombrar o mover lo que existe, mezclar cuentas, no filtrar y recortar la
lista. De las 14 restantes, una no cambia nada observable (devolver el `dict` sin copiar); las demás se cubrieron después o están en §4.

### 3.16 T-ENG-22

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-09, cuerpo crudo | La firma se calcula sobre los bytes recibidos y sobre el header `timestamp` tal como llega: un bit cambiado en cualquier posición da `webhook_signature_invalid` (AC-ENG-22). Un cuerpo que no es `bytes` (también `bytearray`, sonda) lo rechaza el motor antes del gancho (T-ENG-13) | Cumple |
| RN-ENG-09, `now` y tolerancia | La antigüedad se mide contra el `now` recibido y `webhook_max_age` de la clase: 5 min pasa, 5 min + 1 s da `webhook_too_old`. Una variante con 10 s rechaza un aviso de 11 s que el Fake por defecto acepta (sonda) | Cumple; el test de la variante falta (§4). Un aviso con fecha futura se acepta (O-14); lo fija `test_RN_ENG_09_a_future_date_is_not_too_old` |
| RN-ENG-09, orden de controles | La firma se mira antes que la antigüedad: un `timestamp` cambiado con la firma original, o un aviso viejo con firma mala, da `webhook_signature_invalid`, no `too_old` | Cumple |
| RN-ENG-09, `WebhookVerificationError` | Headers que faltan o mal formados (firma vacía, no ASCII o que no se puede codificar; `timestamp` vacío, negativo, con exponente, de 12 dígitos —también firmado con el secreto real— o con dígitos no ASCII), sin `webhook_secret`, con uno vacío (también con el aviso firmado con ese vacío) o con otro → `webhook_signature_invalid` (`test_RN_ENG_09_bad_headers_are_a_bad_signature`, `test_RN_ENG_09_a_too_long_timestamp_is_rejected_even_signed`, `test_RN_ENG_09_without_the_same_secret_nothing_is_authentic`). Ningún header deja salir otra excepción: cierra O-5 para el Fake | Cumple |
| RN-ENG-09, cuerpo ilegible | 16 cuerpos (vacío, no JSON, no UTF-8, otro tipo, sin `id`, `id` no texto o vacío, JSON anidado hasta `RecursionError`, tipo desconocido, cobro sin `ref`, `ref` o cuenta inválidas, fecha ilegible, sin zona o fuera de rango) → `ProviderValidationError(webhook_unparseable)` sin `__cause__` y con `__context__ is None`: el error se levanta fuera del `except`, así que ninguna excepción encadenada guarda el cuerpo (`test_RN_ENG_09_unparseable_body_is_webhook_unparseable`; hallazgo de la revisión previa) | Cumple. El nombre del test lo pide la ficha |
| RN-ENG-17 (`dedup_key`), RF-ENG-09 | `dedup_key = sha256(id)` (comparado con el valor calculado aparte): igual en un reenvío con otros bytes (claves en otro orden y la fecha en `-03:00`) y con otra instancia, distinta con otro `id`, sin el `id` en claro. El evento trae `kind`, `provider_ref`, `account_id` y `occurred_at`, y no tiene estado. `ref` y cuenta vacías → `None` (`test_RF_ENG_09_notice_without_ref_nor_account`). Una fecha en `-03:00` llega en UTC | Cumple. Un `id` vacío da `webhook_unparseable` (O-15, resuelta) |
| Design §3.9, firma | HMAC-SHA256 sobre `timestamp + "." + raw_body`, headers `x-fake-signature` y `x-fake-timestamp`: un vector calculado aparte con `hmac` coincide con el de `webhooks.notice` (sonda). Los tests usan `webhooks.sign` para firmar y para verificar, así que no fijan el formato (§4) | Cumple |
| Design §7, tiempo constante | `hmac.compare_digest` sobre bytes (`webhooks.py:68`). Cambiarlo por `!=` no lo detecta ningún test, como prevé el diseño: lo controla el reviewer | Cumple |
| `C-06`, RNF-ENG-02 | Al rechazar o al no poder leer, el log `integrations.provider_operation` lleva `reason`, sin el secreto, la firma ni datos del cuerpo; el error tampoco (sonda) | Cumple |
| RF-ENG-05, ficha | Declara `WEBHOOKS` y `webhook_max_age = 5 min` (`test_RF_ENG_05_fake_declares_webhooks_with_five_minutes`); el registry la acepta. Verificar no registra operaciones en `world` | Cumple |
| Fuera de alcance | Persistir el aviso, descartar por cuenta distinta y el reenvío fuera de orden son de SPEC-07; `check_event_account` es de `T-ENG-23` | — |
| `C-14` | `webhooks.py` tiene 100 líneas, `adapter.py` 291 y el test 165 | Cumple |

Comprobación fuera de la suite, en una copia: los tests del motor detectaron 23 de 33 mutaciones de `webhooks.py` y de lo
que cambió en `adapter.py`. De las 10 restantes, tres no cambian nada observable (`compare_digest` por `!=`, `\d` en vez
de `[0-9]` porque la firma se calcula sobre `int(stamp)`, y quitar el `from None` interno, que el adaptador ya corta);
las otras siete están en §4.

### 3.17 T-ENG-23

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-18, AC-ENG-23 | El marcador (`RAW_MARKER`, en `internal_note`) está en la respuesta simulada del cobro, de la devolución y del aviso, y no llega a ningún campo, anidado incluido, ni al `repr`/`str` de `ChargeResult`, `RefundResult` ni `ProviderEvent`. El test comprueba que la respuesta y el cuerpo sí lo tienen, así que no pasa en vacío | Cumple |
| RN-ENG-18, otras operaciones y log | El test llama `create_charge`, `get_charge`, `find_charge`, `refund`, `parse_webhook` y también `test_connection` (`ConnectionStatus`, que nombra RN-ENG-18 aunque no el AC); los dos primeros se sumaron tras la revisión previa. Sonda con `create_charge` (QR, con `qr_data`) y `cancel_charge`: sin el marcador en el DTO; y sin el marcador en ninguno de los cinco registros `integrations.provider_operation` de las cinco operaciones (texto y `__dict__` del registro) | Cumple; falta el test de `cancel_charge` y de `create_charge` con QR (§4) |
| RN-ENG-17 (soporte), design §4.5 | `check_event_account(event, integration)`: sin cuenta en el aviso → `NOT_IN_EVENT` (también si la integración tampoco tiene: no hay nada que comparar ni alerta, como dice RN-ENG-17); con cuenta y la integración sin una → `INTEGRATION_ACCOUNT_UNKNOWN`; iguales → `MATCH`; distintas → `MISMATCH`, con comparación exacta (`fake-acct-1` contra `FAKE-ACCT-1` da `MISMATCH`). Seis casos parametrizados en `test_RN_ENG_17_check_event_account_cases` (los cuatro de la ficha, ambos sin cuenta y mayúsculas). Los textos de los valores no se fijan: un test que lo hacía se quitó en la revisión previa por especulativo | Cumple como soporte. Comparación exacta: O-16 |
| RN-ENG-17, la regla | El descarte sin consultar y con alerta de un aviso de otra cuenta, y el proceso con alerta de un aviso sobre una integración sin cuenta conocida (Q-323), **no se ejecutan en 03**: no tienen AC acá (hueco H-11, design §2.1 fila RN-ENG-17). Los tests de `check_event_account` son soporte y **no** verifican la regla | **No cubierta en 03**: la ejecuta y la verifica SPEC-07 |
| Función pura | `events.py` no importa nada del motor ni de Django, no lee ni escribe estado y no loguea. Confía en que los dos valores ya pasaron por sus DTO (`ProviderEvent` e `IntegrationContext` rechazan `""` y blancos con `require_text(..., r"\S+")`) | Cumple |
| API pública | `EventAccountCheck` y `check_event_account` exportados en `engine/__init__.py` (`__all__` en orden) | Cumple |
| `C-14` | `events.py` tiene 34 líneas, `test_event_account.py` 30 y `test_no_raw_body.py` 60 | Cumple |

Comprobación fuera de la suite, en una copia: 14 mutaciones. Los tests de `T-ENG-23` detectan 11: el marcador en
`qr_data` o `external_reference` del cobro, en `refund_ref` de la devolución, en `account_id` o `provider_ref` del aviso, y seis de
`check_event_account` (invertir `MATCH`/`MISMATCH`, `MISMATCH` → `INTEGRATION_ACCOUNT_UNKNOWN`, cambiar el orden de los
dos `if`, comparar sin mayúsculas, `INTEGRATION_ACCOUNT_UNKNOWN` → `MATCH` y renombrar un valor). Tras la revisión previa: renombrar un valor ya no lo
detecta ningún test (se quitó el que fijaba los textos), y el marcador en el resultado de `create_charge` sí lo detecta el
de AC-ENG-23. El marcador solo en el de `cancel_charge` lo detectan otros tests del Fake, no el de AC-ENG-23 (§4).
La restante, `is None` → `not` en la cuenta del aviso, no cambia nada observable: los DTO no admiten `""`.

### 3.18 T-ENG-24

| Regla | Comprobado | Resultado |
|---|---|---|
| RN-ENG-05, Q-326 a), 5xx | `status_error`: 500 a 599 en una escritura → `ProviderUnknown` (no `retryable`, `provider_unknown`); en una lectura → `ProviderUnavailable` (`retryable`). Los bordes 500 y 599 tienen test. 1xx a 4xx (y 600 o más, sonda) → `None`: el adaptador traduce, como dice ADR-0013 | Cumple. 600 tiene test desde antes del commit |
| RN-ENG-05, RN-ENG-11, antes y después de enviar | `transport_error`: `ConnectError`, `ConnectTimeout` y `PoolTimeout` → `ProviderUnavailable(connection_failed)` en las dos (el pedido no salió; `ConnectTimeout` se mira antes que los timeouts). `ReadTimeout`, `WriteTimeout` y `TimeoutException` → `timeout`, `ProviderUnknown` si escribe y `ProviderUnavailable` si lee. Cualquier otra falla de `httpx` cuenta como "después de enviar": `ReadError`, `RemoteProtocolError` y `WriteError` tienen test (`test_RN_ENG_11_other_failure_after_send_is_ambiguous_in_a_write`) | Cumple. Es la lectura prudente de RN-ENG-11, pero ni la spec ni el ADR la escriben, y también alcanza a fallas que ocurren antes de enviar (`UnsupportedProtocol`, `ProxyError`, `LocalProtocolError`; sonda con las 16 clases): O-17 |
| ADR-0013, cuerpo ilegible | `unreadable` → `response_unreadable` con la misma regla lectura/escritura (`test_RN_ENG_05_unreadable_answer_follows_the_write_rule`). Quién lo llama (tope de 1 MiB, cuerpo que no se puede leer) es de `T-ENG-25` | Cumple |
| RN-ENG-07, 429 y `Retry-After` | 429 → `ProviderRateLimited` (`retryable`) también en una escritura, con `retry_after` en segundos (hasta 10 dígitos ASCII, con blancos alrededor) o en fecha HTTP (RFC 1123, RFC 850 y `asctime`, sonda; una fecha sin zona, como `-0000`, se toma en UTC). Una fecha ya pasada da 0; ausente, vacío, negativo, decimal, `+5`, `0x10`, dígitos no ASCII, de más de 10 dígitos o ilegible → `None`. Ninguna entrada de la sonda (20, entre ellas 10 000 caracteres y fechas imposibles) deja salir una excepción | Cumple. Sin tope superior: O-18. 10 dígitos exactos tiene test desde antes del commit |
| ADR-0013, 4xx por defecto | `default_4xx_error`: 400/422 → validación, 401/403 → auth, 404 → no encontrado, otro 4xx (402, 409, 499) → rechazo; ninguno `retryable`; conserva `provider_error_code`. Un status que no es un 4xx, un `bool` o un texto → `ContractValueError` | Cumple. El 409 como rechazo: O-19 |
| RN-ENG-18 | Ni el mensaje ni la URL de `httpx` (con un token en la query) llegan al `str`, `repr` ni `args` del error, en lectura y en escritura, para una falla de conexión, un timeout y otra falla. Los errores solo llevan `provider_code` y `reason` | Cumple. El `from None` al lanzar es del cliente (`T-ENG-25`); las aserciones de `__cause__`/`__context__`, que pasaban siempre, se quitaron antes del commit |
| Función pura, frontera | `http/errors.py` solo importa `httpx` y la taxonomía de `engine/errors.py`; no loguea ni lee estado. `httpx` queda dentro de `engine/http/` (ADR-0013); la regla de arquitectura que lo vigila es de `T-ENG-29` | Cumple |
| Fuera de alcance | El cliente (`EngineHttpClient`), un solo pedido, sin redirecciones, el tope de 1 MiB y el log `provider_request` son de `T-ENG-25` y `T-ENG-26`; el código "no procesado" de Mercado Pago, de SPEC-05 (H-03, S-001) | — |
| `C-14` | `errors.py` tiene 117 líneas y el test 183 | Cumple |

Comprobación fuera de la suite, en una copia: los tests del motor detectaron 32 de 36 mutaciones de `http/errors.py`. De las
cuatro restantes, dos no cambian nada observable (quitar el chequeo de `bool`, porque `True` es 1 y queda fuera de rango, y
quitar `IndexError` del `except`, que en Python 3.12 `parsedate_to_datetime` no lanza con ninguna entrada probada); las
otras dos (tope de 9 dígitos y status de 600 o más) quedaron cubiertas por tests sumados antes del commit (§4).

### 3.19 T-ENG-25

| Regla | Comprobado | Resultado |
|---|---|---|
| AC-ENG-08, RNF-ENG-01, ADR-0013 | `EngineHttpClient(provider_code, timeouts)` exige un `HttpTimeouts` (`isinstance`; `None`, un texto o un `dict` → `EngineConfigurationError`) y lo traduce a `httpx.Timeout` fase por fase; el test mira las cuatro en `request.extensions["timeout"]` | Cumple |
| RN-ENG-07, AC-ENG-26 | Un `httpx.Client` por pedido, un solo `send`, sin reintentos: 503, 429 y `ReadTimeout` registran un pedido. `follow_redirects=False`: un 302 con `Location` a otro host (con `Authorization`) vuelve al adaptador como `EngineResponse(302)` y no sale el segundo pedido. 2xx a 4xx no se elevan (`404` llega con su cuerpo) | Cumple. También vuelven como `EngineResponse` un 1xx, un 3xx y un status de 600 o más (sonda: 199, 304, 600), aunque el docstring dice "2xx to 4xx": el adaptador tiene que tratarlos (O-23) |
| RN-ENG-07, `mutating` | Por defecto sale del método (`GET` no escribe; `POST`/`PUT`/`PATCH`/`DELETE` sí); un `mutating=False` explícito gana (`POST` de búsqueda) y se usa en la clasificación (`test_RN_ENG_18_body_over_1_mib_is_response_unreadable`, en las dos) | Cumple. El log que lo informa es de `T-ENG-26` |
| design §7, tope de 1 MiB | `content-length` mayor que `MAX_BODY` → `response_unreadable` sin leer; si no lo declara (o miente, sonda con `content-length: 10` y 2 MiB), se corta al pasar el tope leyendo en streaming. Exactamente 1 MiB se lee. Lectura → `ProviderUnavailable`, escritura → `ProviderUnknown` | Cumple. El chequeo por `content-length` no tiene test propio: si se quita, el streaming da el mismo resultado (§4). El tope se mide sobre el cuerpo ya descomprimido (O-22) |
| ADR-0013, cuerpo ilegible | `EngineResponse.json()`: un cuerpo que no es JSON (`ValueError`, incluido `UnicodeDecodeError`) o demasiado anidado (`RecursionError`, sonda con 100 000 niveles) → `response_unreadable` con la regla lectura/escritura, fuera del `except`. Un `content-encoding: gzip` roto → `httpx.DecodingError` → `response_unreadable` (sonda, en lectura y escritura) | Cumple. El `RecursionError`, `NaN`/`Infinity` y el gzip roto tienen test desde antes del commit; `json()` da `Decimal` para los números con decimales (O-21) |
| RN-ENG-18, design §7 | Las excepciones de `httpx` se convierten en errores de la taxonomía y se lanzan **fuera** de todo `except` (`_send` devuelve el error y `request` lo lanza): sin `__context__` ni `__cause__`, así que no queda la URL. `EngineResponse.__repr__` muestra solo el status (`__slots__`, sin `__str__` propio) | Cumple; lo fijan `test_RN_ENG_07_a_timeout_is_not_retried`, `test_RN_ENG_18_body_that_is_not_json_is_response_unreadable` y `test_RN_ENG_18_engine_response_repr_has_no_body`. Cierra lo pendiente de §3.18 (`from None`) y, para el cliente, O-1 |
| RN-ENG-20, pedido mal armado (O-17) | Método fuera de `GET`/`POST`/`PUT`/`PATCH`/`DELETE` (también en minúscula), `operation` que no es una `Operation`, URL que no es `https`, sin host o que `httpx` no puede armar, `json` que no se puede serializar (`Decimal`, `object()`), un header no ASCII, o URL que no es `str` → `AdapterContractError`, sin enviar nada y sin la URL en el mensaje (sondas). Es un bug del adaptador: no es `retryable` y, dentro de `run_operation`, sale como `adapter_error` en una escritura | Cumple; resuelve O-17 en el cliente salvo un caso (ver O-17). Un `method` que no se puede hashear (una lista) deja salir `TypeError` (sonda; `mypy` lo impide). Una URL con `user:clave@`, un host con un espacio o un puerto 99999 se aceptan y se envían (sonda): los dos últimos darían `connection_failed`, `retryable` |
| RN-ENG-20, entorno | `trust_env=False`: ni proxies ni certificados del entorno. Al armar el pedido con `httpx.Request` y `client.send` no se agregan los headers por defecto del cliente: sale solo `Host` más los del adaptador (sin `Accept-Encoding` ni `User-Agent`, sonda) | Cumple el diseño. Desde antes del commit el cliente manda siempre `Accept-Encoding: identity` (aunque el adaptador lo pida en cualquier mayúscula o minúscula, tras la revisión formal de #231), y un espía de `httpx.Client` fija `trust_env=False`, `follow_redirects=False` y TLS verificado; el test de `HTTPS_PROXY`, que no probaba nada, se quitó. Sin `User-Agent`: confirmar con S-001 si Mercado Pago lo exige |
| Transporte de prueba | `replace_transport` (módulo) y `tests/fakes/engine.py::http_transport` (context manager que restaura el anterior), como `replace_registry`. Los tests no tocan la red | Cumple. Es estado global del proceso: un test que lo deja puesto afecta a los siguientes; `http_transport` lo restaura en `finally` |
| Frontera, `C-14`, desvío de la ficha | `httpx` solo en `engine/http/`. El cliente se exporta desde `engine/http/__init__.py` y **no** desde `engine/__init__.py` como dice la ficha: así `import apps.integrations.engine` no carga `httpx` (sonda), como pidió la revisión de #230. `client.py` tiene 164 líneas y los tests 155, 52 y 36 (`helpers.py`, archivo nuevo que la ficha no lista) | Cumple; el desvío va en el PR y en `tasks.md`. La regla de arquitectura que vigila `httpx` es de `T-ENG-28` |
| Logger `httpx` de la biblioteca | Por cada pedido, `httpx` emite a INFO `HTTP Request: GET https://…/v1/x "HTTP/1.1 200 OK"`, y `setup.py` no lo silencia (sonda con `config.settings.test` y `config.settings.dev`). La redacción de la plataforma (AC-PLT-08) borra la query y el `user:clave@` (`https://[REDACTED]@provider.test/v1/x?[REDACTED]`), pero el host y la ruta concreta salen | Ver O-20 |
| Fuera de alcance | El log `integrations.provider_request`, los pedidos que escriben a través del cliente (5xx, timeout, conexión) y la lectura con 503 de AC-ENG-04 son de `T-ENG-26`; la regla de red de los adaptadores (AC-ENG-28), de `T-ENG-29` | — |

Comprobación fuera de la suite, en una copia en el contenedor: los tests del motor detectaron 18 de 25 mutaciones de
`http/client.py` (entre ellas: seguir redirecciones, permitir `http`, no exigir host, lanzar dentro del `except` o con
`from error`, cambiar una fase del timeout, aceptar `HEAD`, ignorar el `mutating` explícito, perder `retry_after` y mostrar
el cuerpo en `repr`). En la verificación sobrevivieron siete (antes del commit se sumaron tests para `trust_env`, el chequeo de `content-length` y las tres observables, así que quedan `stream=False` y `response.close()`): `trust_env=True`, quitar el chequeo de `content-length`, `stream=False`, quitar
`response.close()` (estas cuatro no se observan con `MockTransport`), quitar el `except httpx.DecodingError`, quitar
`RecursionError` del `except` de `json()` y reducir el `except` del armado a `httpx.InvalidURL` (estas tres sí se
observan: con la mutación sale una excepción ajena a la taxonomía —`DecodingError`, `RecursionError`, `TypeError` o
`UnicodeEncodeError`—, que `run_operation` deja pasar tal cual en una lectura). Ver §4.

### 3.20 T-ENG-26

PR #232, commit `1d92e94`. Verificado sobre el árbol antes del commit; las filas se ajustaron a los cambios que pidieron la revisión previa y esta verificación (ya en `1d92e94`).

| Regla | Comprobado | Resultado |
|---|---|---|
| AC-ENG-32, RN-ENG-05, RN-ENG-11, Q-326 a) | A través del cliente y `MockTransport`: 500/502/503/504 en `POST`/`PUT`/`PATCH`/`DELETE` → `ProviderUnknown`, no `retryable`, un solo pedido; `ReadTimeout`/`WriteTimeout` en `POST` → `ProviderUnknown(timeout)`, sin `__context__`; `ConnectError`/`ConnectTimeout` en `GET` y `POST` → `ProviderUnavailable(connection_failed)`, `retryable`; un 201 en `POST` vuelve con `mutating=True` | Cumple. `PoolTimeout` y `TimeoutException` solo como función pura (§3.18): el cliente no agrega lógica propia para ellos |
| AC-ENG-04 (por el cliente) | `GET` con 503 → `ProviderUnavailable`, `retryable`, un pedido. El 401 sigue como función pura (§3.18): el cliente devuelve todo 4xx al adaptador (ADR-0013) | Cumple |
| RNF-ENG-02, design §3.11, campos | Un evento `integrations.provider_request` por pedido enviado, con exactamente `provider_code`, `operation`, `http_method`, `route`, `mutating`, `http_status`, `duration_ms`, `outcome`, `reason`, `provider_error_code`, `idempotency_key` e `integration_id` (los tests comparan el diccionario entero, así que un campo de más falla). `organization_id` y `request_id` los liga el pipeline (sonda, §2). `integration_id` llega por un argumento nuevo y opcional del constructor | Cumple. `provider_error_code` queda siempre `null`: solo el adaptador lee el cuerpo (seguimiento en `tasks.md`). `integration_id` es `null` si el adaptador no lo pasa; sin test que exija que el adaptador lo pase (O-25) |
| RNF-ENG-02, nivel y `outcome` | 2xx → INFO, `ok`. Error de la taxonomía (503 en escritura y en `POST` con `mutating=False`, 429, conexión) → WARNING, `error`, con su `reason`; sin respuesta, `http_status=null`. Un 4xx devuelto al adaptador → WARNING, `error`, `reason=null` | Cumple. Un 1xx/3xx devuelto al adaptador también es `error` (`test_RNF_ENG_02_answer_that_is_not_2xx_is_an_error`, 101 y 302) |
| RNF-ENG-02, `C-06`, RN-ENG-18: nunca URL, query, headers ni cuerpo | Con un valor marcado en la ruta concreta, la query, `Authorization`, el cuerpo del pedido y el de la respuesta, y en el mensaje de un `ConnectError`: no aparece en ningún evento, ni tampoco el host. `route` es la plantilla; el cliente exige la forma `(?:/[A-Za-z0-9_.{}-]+)+/?` o `/`, de hasta 256 caracteres (sin `?`, `#`, `@`, espacios ni `//`), e `idempotency_key` de texto (`AdapterContractError` sin enviar ni loguear). `idempotency_key` sobrevive a `redact_mapping` | Cumple. Un `ReadTimeout` en escritura loguea `reason=timeout`, `http_status=null` (`test_RNF_ENG_02_write_timeout_is_logged_without_status`), y un header de la respuesta con el valor marcado no aparece (`test_RNF_ENG_02_answer_headers_are_not_logged`). `/v1/orders/payer@example.com` se rechaza; el cliente sigue sin poder saber si un segmento de letras y dígitos es un valor real (O-24) |
| RN-ENG-20, headers | Nombre o valor que no es `str` → `AdapterContractError`, sin enviar ni loguear | Cumple; cierra la parte de "header que no es texto" de O-17. El `\r\n` sigue igual (O-17) |
| Pedido rechazado antes de enviar | Método, `operation`, `route`, `idempotency_key`, header o URL inválidos no loguean. Un `httpx.LocalProtocolError` al escribir (el `AdapterContractError` que devuelve `_send`) tampoco: se lanza sin log (lectura del código; `MockTransport` no lo produce) | Cumple |
| Logger `httpx` de la biblioteca (O-20) | Al verificar, por cada pedido salía `HTTP Request: POST https://provider.test/v1/orders/<ruta concreta>?[REDACTED] …` al lado del `provider_request` (sonda con el pipeline real) | Resuelta por Carril O en #233 (`f5d7d40`): `httpx` y `httpcore` están en `SILENCED_LOGGERS`, con test (O-20) |
| `C-14`, archivos | `client.py` 219 líneas, `logging.py` 61, tests 243 y 77. Los archivos son los de la ficha | Cumple |
| AC-ENG-03 (regla de frontera) | `logging.py` importa solo `apps.common.logging` y el propio motor | Cumple; la regla automática es de `T-ENG-28` |

Mutaciones en una copia en el contenedor: los tests de `engine/http` detectan 8 de 10 (siempre INFO, sin `reason`, sin
`integration_id`, sin el log del camino de error, aceptar `?` o una ruta sin `/`, no exigir headers de texto, no guardar el
status). Sobrevivían dos: dar `ok` a un 3xx (`<= 399`), que ya detecta el test de 1xx/3xx, y `duration_ms=0` (el test solo exige `>= 0`), que sigue.

### 3.21 T-ENG-27

PR #234, commit ``40b239c``. Verificado sobre el árbol antes del commit (rama `task/T-ENG-27-contract-suite`, sobre
`eddf068`).

| Regla | Comprobado | Resultado |
|---|---|---|
| design §9 fila "Contrato (adaptadores)", RN-ENG-21 | `test_contract.py` parametriza la fixture `harness` por `sorted(contract_adapters())` = cada código de `settings.INTEGRATIONS_PROVIDERS` ∪ `{fake}` (por `import_string`, la misma ruta que usa `loading.py`). Un código sin harness: `pytest.fail` en la fixture (cada caso de ese código da `ERROR`) y `test_RN_ENG_21_every_contract_adapter_has_its_harness` falla; además exige `HARNESSES[code].adapter_class is` la clase registrada | Cumple. Mutación con una variante `other` registrada en `config.settings.test` (con su flag): 1 `FAILED` y 7 `ERROR` con el motivo `registered without a contract harness (RN-ENG-21)`. `test_RN_ENG_21_registered_adapter_without_harness_fails` solo mira `missing_harnesses()`: la parametrización se arma al recolectar, así que el fallo de la fixture se ve con la mutación, no con ese test |
| spec §12, design §9: capacidad no declarada → `skip` con motivo | `cases.needs()` hace `pytest.skip("<código> does not declare <capacidad>")`; lo usan `list_stores` y `ensure_store` (`POS_MANAGEMENT`) y la firma (`WEBHOOKS`). `test_RN_ENG_21_undeclared_capability_is_skipped_with_reason` lo fija | Cumple. De punta a punta, con una variante `nopos` registrada sin `POS_MANAGEMENT` ni `WEBHOOKS` y su harness: `14 passed, 3 skipped`, con `-rs` `nopos does not declare pos_management` (2) y `… webhooks` (1). Quitar el `skip` lo detecta el test |
| AC-ENG-09 | `schema_is_declared`: `field_schema` es un `FieldSchema` y `ProviderRegistry().register(clase)` no lanza | Cumple |
| AC-ENG-11 | `connection_is_a_read`: dos `test_connection` con instancias nuevas dan lo mismo y `harness.writes() == ()`. En el Fake, `writes()` cuenta los registros `created` y los mutantes que no son `ensure_*` | Cumple. Depende de que el Fake registre lo que escribe: una escritura que el Fake no registra no se ve (es el diseño: "Fake: `world.operations`") |
| AC-ENG-12, RN-ENG-12 | `list_stores_is_a_read`: crea `k1`/`A`, lista dos veces, compara y exige `ProviderStore(ref, "A")` y ninguna escritura nueva | Cumple. La mitad "sin la capacidad → `CapabilityNotSupported` sin red" sigue en el test del motor (`T-ENG-32`); en el contrato, `skip` |
| AC-ENG-13, RN-ENG-12 | `ensure_store_reuses_existing`: `k1`/`A` y `k1`/`B` dan la misma referencia, sin escrituras nuevas, y el nombre sigue `A` | Cumple. Tras la verificación, el caso también reusa un POS (`p1` con otro nombre da la misma referencia y sigue `Caja 1`). El POS de otro Store (O-13) y la consulta que falla (AC-ENG-14) no están en el contrato: la ficha no los pide |
| AC-ENG-22, RN-ENG-09, RN-ENG-17 | `altered_notice_is_rejected`: control positivo (el aviso firmado se acepta), tres bytes alterados, `SENT + webhook_max_age + 1 s`, `dedup_key` igual con dos instancias, sin campo `state`/`status`, sin escrituras | Cumple. No prueba un header mal formado (O-5) ni un aviso con fecha futura (O-14), ni que dos avisos distintos den claves distintas |
| AC-ENG-23, RN-ENG-18 | `raw_marker_is_absent`: recorre los campos (dataclass y tuplas, anidados) de los cinco resultados de `harness.results()` y busca `raw_marker` en `repr` y `str` | Cumple. Tras la verificación, `results()` suma un cobro cancelado (siete resultados) y el caso exige que `harness.raw_answers()` no esté vacío y que cada respuesta cruda tenga el marcador (O-26 resuelta) |
| AC-ENG-31, RN-ENG-06 | `idempotency_value_is_deterministic`: texto no vacío, igual en dos llamadas, distinto para otra clave | Cumple. Que otra clave dé otro valor no está en el texto del AC, pero sale de RN-ENG-06 (si no, dos cobros compartirían clave). `provider_idempotency_value` es `classmethod`: "otra instancia" es otra llamada sobre la misma clase. No prueba que el adaptador mande ese valor (O-27) |
| Ficha: archivos y pruebas | Los cuatro archivos de la ficha y las ocho pruebas que nombra; dos tests más (`test_RN_ENG_21_every_contract_adapter_has_its_harness`, `…_undeclared_capability_is_skipped_with_reason`). Sin cambios de código de producción. `C-14`: 115, 114 y 87 líneas | Cumple |
| Fuera de la ficha (seguimientos que nombran a `T-ENG-27` en `tasks.md`) | No están: `vars(adapter)` sin nombres de `Operation` (O-3, #212), la cadena `__context__` de un error lanzado dentro de un `except` (O-1, #211), un `_find_charge` que devuelve `None` por error (#213), un dato ilegible antes de verificar como `WebhookVerificationError` (O-5, #217), `list_pos` con `store_ref` (#218), ni los casos de O-13, O-14, O-16, O-19, O-23, O-24 y O-25 | Siguen abiertos (§8). La ficha no los pide; quedan para SPEC-05 o para una tarea que amplíe la suite |

Mutaciones en copias dentro del contenedor (`/tmp`): la suite detecta 27 de 32 (el último par de las sobrevivientes no
cambia código de producción: prueba un harness que miente).

- **Detectadas (27):** `test_connection` que crea un Store, que registra una mutación o que da otra cuenta en cada
  llamada (AC-ENG-11); `ensure_store` que renombra el existente, que crea a ciegas o que registra siempre `created`
  (AC-ENG-13); `list_stores` que registra una escritura, que agrega un Store sin registrarlo o que cambia el nombre
  (AC-ENG-12, la última también AC-ENG-13); `provider_idempotency_value` aleatorio, constante o vacío (AC-ENG-31); una
  firma que ignora el primer byte, el del medio o el último, o que no se compara, sin chequeo de antigüedad o con la
  tolerancia al doble, `dedup_key` aleatoria y un campo `status` en `ProviderEvent` (AC-ENG-22); el marcador en
  `ChargeResult.qr_data`, en `RefundResult.refund_ref` y en `ProviderEvent.account_id` (AC-ENG-23); `field_schema = None`
  (AC-ENG-09); un adaptador registrado sin harness, un harness con otra clase y `needs()` que no saltea (RN-ENG-21).
- **Sobreviven (5):** un `provider_idempotency_value` que cambia por minuto (determinista dentro de la ventana: una
  prueba de caja negra no lo puede ver); `dedup_key` constante (la detecta `fake/test_fake_webhooks.py`); el marcador en
  el resultado de `cancel_charge` (lo detectan otros tests del Fake, por otro motivo; §4); un harness con un
  `raw_marker` que no está en ninguna respuesta y un Fake cuyas respuestas no llevan el marcador (las dos pasan en vacío,
  O-26). Las tres últimas quedaron cubiertas antes del commit: `results()` llama a `cancel_charge` y el caso exige el
  marcador en `raw_answers()`.

### 3.22 T-ENG-28

PR #237, `790439f` (head revisado `cf23601`, `reviewer` APROBADO sin bloqueantes). Verificado sobre `2664944`.

| Regla | Comprobado | Resultado |
|---|---|---|
| AC-ENG-03, design §3.10, primera mitad | La regla de AC-PLT-14 corre otra vez sobre el código real, con `ADAPTER_IMPORT_ALLOWLIST == ()` (el registro carga por ruta desde settings, RF-ENG-01/Q-318; el comentario de la lista se corrigió) | Cumple. M7 (§2.1) la hace fallar |
| AC-ENG-03, regla del motor | `engine_rules.engine_boundary_violations` sobre `apps/integrations/engine/**`: `CORE` (las seis capas de `apps.integrations` y `django.db`, también desde `loading.py`; un relativo sin resolver también), `DJANGO` (`django.*` fuera de `loading.py`) y `HTTPX` (`httpx` fuera de `engine/http/`). Sin allowlist. Reusa la lectura de imports de `ast_rules` y suma `import *` | Cumple. Cada test real comprueba que escaneó el archivo que importa (`registry.py`, `loading.py`, `http/client.py`); M1 a M3 detectadas |
| Seguimiento de #231 | `replace_transport` del cliente no se importa ni se referencia (`.replace_transport`, `getattr(…, "replace_transport")`, `import *` del cliente) fuera de una ruta con segmento `tests` | Cumple. La exención es más amplia que `backend/tests/` (O-28) |
| AC-ENG-07, RN-ENG-04, C-02 | `engine_float_violations`: la detección de AC-PLT-31 en todo el motor, con la parte de `FLOAT_ALLOWLIST` que le toca (vacía) | Cumple. M4 detectada; las anotaciones no cuentan (O-31) |
| C-14 | `engine_rules.py` 163 líneas; `test_AC_ENG_03_engine_boundary.py` 229 | Cumple |
| Archivos sintéticos | Fuera de la colección de pytest y de mypy; solo se parsean | Cumple |

### 3.23 T-ENG-29

PR #238, `2664944`. Primera revisión RECHAZADO sobre `13dbd16` (lista de red de la stdlib incompleta: `_socket`, `_ssl`,
`logging.handlers`…); segunda, APROBADO sobre `082f0d3`, con los privados de la stdlib cerrados en bloque y un caso por
módulo. Verificado sobre `2664944`.

| Regla | Comprobado | Resultado |
|---|---|---|
| AC-ENG-28, RN-ENG-20, design §3.10 | `network_rules.network_violations` sobre `apps/integrations/providers/**`: solo la stdlib sin `NETWORK_STDLIB` (lista cerrada, por prefijo, más todo privado de la stdlib salvo `__future__`), `apps.integrations.engine`, el propio paquete y `PROVIDER_SDK_ALLOWLIST`. `HTTP_LIBRARIES` cambia solo la etiqueta. Reexport de la red desde el motor → `NETWORK` | Cumple. M5, M6 y M9 detectadas; la regla escanea los seis archivos del Fake y `providers/__init__.py` |
| RN-ENG-03 | `django.*` y `apps.*` ajenos (núcleo, `apps.common`, otro proveedor) → `FOREIGN` | Cumple |
| RN-ENG-20, C-13, ADR-0013 | `PROVIDER_SDK_ALLOWLIST` vacía; cada entrada exige `ADR-NNNN` con archivo en `context/decisions/`, un código de proveedor válido, un módulo que no sea stdlib/red/Django/`apps` y un motivo; una entrada sin uso es "muerta" y falla; una entrada vale solo para su proveedor | Cumple, con entradas sintéticas y un directorio de ADR descartable (no pasa en vacío) |
| Más estricta que el diseño | Prohíbe `asyncio`, `multiprocessing`, `subprocess`, `ctypes` y `http` entero (con `http.HTTPStatus`); el diseño nombra "`asyncio` streams" | Aceptable y documentado; anotarlo en la próxima edición del diseño (O-33) |
| C-14 | `network_rules.py` 195 líneas; `test_AC_ENG_28_provider_network.py` 270 | Cumple |

### 3.24 T-ENG-30

PR #236, `3199f47` (head revisado `22e9223`, `reviewer` APROBADO sin bloqueantes). Verificado sobre `2664944`.

| Regla | Comprobado | Resultado |
|---|---|---|
| RNF-ENG-03, design §2.2 y §10 | `scripts/coverage_thresholds.toml` suma el gate `integrations-engine` sobre `backend/coverage/backend.json`, con `apps/integrations/engine/**` y `apps/integrations/providers/fake/**`, 90 % de líneas y de ramas. Sin cambios en `.github/workflows/` (el job `coverage` ya lee el TOML) | Cumple |
| El gate muerde | `test_RNF_ENG_03_engine_gate_is_90_lines_and_branches`: el gate real es el de 90/90; con 89 % de líneas o de ramas en el motor falla, y código ajeno al 100 % no lo levanta | Cumple (lo corre el job `tests` de CI, `scripts/tests`) |
| El valor real | Corrida local (§2.1): 98,57 % de líneas (1655/1679) y 97,61 % de ramas (369/378), los mismos números que dio el reviewer de #236 con el reporte de `main`, y el job `coverage` de CI en `2664944` | Cumple |

### 3.25 T-ENG-34..36 (spec 1.0.9, design §3.13)

`T-ENG-34`: PR #297, `6012ad6` (`reviewer` RECHAZADO sobre `af58922`, APROBADO sobre `04ed502`). `T-ENG-36`: PR #298,
`d08e68d` (APROBADO sobre `ce18418`, sin observaciones). `T-ENG-35`: PR #299, `ce2cf1f` (APROBADO sobre `097ec04`).
Verificado sobre `ce2cf1f` (§2.3).

| Apartado de §3.13 | Tarea | Comprobado | Resultado |
|---|---|---|---|
| Declaración | T-ENG-34 | `HttpTimeouts.operation` obligatorio, > 0 y ≤ `MAX_OPERATION_TIME` = 30 s (`engine/values.py:26,140`); el mensaje nombra el campo, no el valor (`test_RNF_ENG_01_http_timeouts_operation_must_be_positive`, `test_RNF_ENG_01_engine_max_is_30_seconds`, `test_AC_ENG_36_operation_over_engine_max_rejected`); el Fake sigue con `http_timeouts=None` (`test_RNF_ENG_01_no_deadline_without_http_timeouts`) | Cumple. El rechazo ocurre al **construir** `HttpTimeouts`, no en `register` (O-37) |
| Alcance | T-ENG-34 | `engine/deadline.py` (90 líneas) solo importa la stdlib y `engine.values`: sin `httpx` ni Django (regla de frontera de `T-ENG-28` en verde). `run_hook` abre el alcance (`test_RNF_ENG_01_template_method_opens_operation_deadline`); gana el límite más cercano y se restaura al salir, también por excepción (`…_nested_deadline_keeps_nearest_and_restores`, `…_deadline_restored_after_hook_raises`); la marca no pasa a la operación siguiente (`…_write_sent_scoped_to_operation`) | Cumple |
| Cuándo cuenta una escritura | T-ENG-34, T-ENG-35 | `note_write()` solo no hace verdadero a `write_sent()`; `begin_request()` después sí (`test_RNF_ENG_01_write_counts_from_next_request`). El 429 y el 503 del mismo pedido que escribe no se convierten (`test_AC_ENG_35_first_write_429_or_5xx_not_converted`); una escritura que no salió no marca (`test_RNF_ENG_01_write_not_sent_does_not_mark`) | Cumple. `begin_request()` corre aunque después `httpx` rechace el pedido (O-38) |
| Conversión tras una escritura | T-ENG-34 (`run_hook`), T-ENG-35 (de punta a punta) | Un único punto, `adapter_core.run_hook` (`ambiguous_after_write` en `engine/errors.py`, sin `httpx`). Cubre los tres caminos: el error del cliente (503, 429, timeout de lectura, cuerpo ilegible: `test_AC_ENG_35_retryable_after_write_is_unknown`), el de `.json()` (`…_invalid_json_decoded_after_write_is_unknown`) y el que lanza el adaptador (`…_adapter_raised_retryable_after_write_is_unknown`, `…_hook_raised_retryable_after_write_is_unknown`); un error no reintentable pasa igual (`test_RN_ENG_05_non_retryable_after_write_unchanged`) | Cumple |
| Operaciones anidadas y la marca | T-ENG-34, T-ENG-35 | Celda compartida: la escritura de la anidada la ve la de afuera (`test_AC_ENG_35_nested_write_mark_visible_to_outer_operation`, `…_nested_write_then_outer_503_is_unknown`); sin pedido siguiente no se convierte (`test_RN_ENG_05_nested_write_pending_not_converted_without_next_request`) | Cumple |
| Aplicación (pasos 0 a 5) | T-ENG-35 | `begin_request()` antes de `remaining()`; fuera de una operación rige `operation` (`test_RNF_ENG_01_client_outside_operation_uses_operation_timeout`); con el tope agotado el pedido no llega al transporte y se loguea con `http_status=None` (`test_AC_ENG_35_exhausted_deadline_after_read_never_sent`, `…_after_write_is_unknown`, `test_RNF_ENG_02_deadline_request_is_logged`); un *loop* corriendo es `AdapterContractError` sin enviar (`test_RNF_ENG_01_running_event_loop_is_adapter_contract_error`). Fases declaradas sin recortar; `follow_redirects=False`, `trust_env=False`, TLS verificado y tope de 1 MiB (los tests vigentes de `test_client_config.py`, en verde) | Cumple |
| Event loop | T-ENG-35 | Un *loop* nuevo por pedido; el `finally` cancela lo pendiente, cierra los generadores asíncronos y el *loop*, sin `asyncio.run` (`test_RNF_ENG_01_loop_closed_without_pending_tasks`). Dentro de la corrutina solo `httpx`; el log sale en el hilo síncrono | Cumple |
| Clasificación, filas 1 y 2 | T-ENG-35 | Sin escritura previa, `connection_failed` (`test_AC_ENG_35_exhausted_deadline_after_read_never_sent`, `test_RNF_ENG_01_declared_connect_timeout_is_connection_failed`); con escritura previa, `ProviderUnknown(timeout)` para el tope agotado y para `ConnectError`/`ConnectTimeout`/`PoolTimeout` (`…_exhausted_deadline_after_write_is_unknown`, `…_connect_error_after_write_is_unknown`) | Cumple |
| Clasificación, fila 3 | T-ENG-35 | Lectura que gotea: `ProviderUnavailable(timeout)` en ≤ 0,3 s + 0,5 s (`test_AC_ENG_35_dripping_read_ends_at_operation_deadline`, `…_dripping_headers_also_cut`); escritura que gotea: `ProviderUnknown(timeout)` con un solo pedido (`…_dripping_write_is_unknown_with_one_request`); el tope vence durante la conexión de una escritura: `ProviderUnknown`, nunca `connection_failed` (`test_RNF_ENG_01_deadline_during_connect_of_write_is_unknown`). **Columna derecha, sumada en esta verificación** (no bloqueante 1 del `reviewer` de #299): una lectura que gotea después de una escritura; el cliente lanza `ProviderUnavailable(timeout)` (el log `provider_request` del GET lo muestra) y `run_hook` lo convierte en `ProviderUnknown(timeout)`, no `retryable` (`test_AC_ENG_35_deadline_during_read_after_write_is_unknown`; con la conversión de `run_hook` desactivada falla, §2.3) | Cumple |
| Clasificación, filas 4 y 5 | T-ENG-35 | `http/errors.py` mantiene la tabla de ADR-0013 (los tests vigentes de `engine/http/` pasan sin cambiar lo que afirman); sin escritura previa el 503 sigue siendo `ProviderUnavailable` (`test_RN_ENG_05_retryable_before_any_write_unchanged`) | Cumple |
| Hook de test | T-ENG-35 | `replace_transport` recibe `httpx.AsyncBaseTransport \| None`; `http_transport` de `tests/fakes/engine.py` con el tipo nuevo; los cuerpos de `test_client_config.py` pasan a iterables asíncronos | Cumple |
| Servidor | T-ENG-36 | `timeout = 45` literal en `backend/config/gunicorn.conf.py:107`, sin importar el motor; el test lo ata a `MAX_OPERATION_TIME + SERVER_MARGIN` (30 s + 15 s) (`test_AC_ENG_36_gunicorn_timeout_is_explicit`, `…_covers_engine_max_plus_margin`); `test_RN_PLT_05_gunicorn_logging.py` sigue en verde | Cumple |
| C-14 | las tres | `client.py` 294 líneas (≤ ~300 de la ficha), `deadline.py` 90, `adapter_core.py` 110; `test_operation_deadline.py` 365 con el test nuevo, `test_operation_deadline_scope.py` 290 | Cumple |

### 3.26 T-ENG-37..38 (spec 1.0.10, design §3.6 y §9)

`T-ENG-37`: PR #302, `6c182f5` (`reviewer` APROBADO sobre `d574cc7`). `T-ENG-38`: PR #304, `c70dd9f` (APROBADO sobre
`90e5234`). Verificado sobre `f50064c` (§2.4).

| Apartado | Tarea | Comprobado | Resultado |
|---|---|---|---|
| `FieldSchema.version` | T-ENG-37 | Entero, 1 por defecto, fuera de rango o `bool` se rechaza (`test_AC_ENG_37_schema_version_defaults_to_one_and_rejects_out_of_range`); el `FakeAdapter` queda en la versión 1 sin pasos (cambio compatible, RN-ENG-21) | Cumple |
| `migrate_fields` | T-ENG-37 | Pasos en orden, copia de solo lectura, `step_failed`/`invalid_result`/`newer_than_adapter`; `str`/`repr` sin valores; `FieldMigrationError` fuera del `except` (sin `__cause__` ni `__context__`). `engine/field_migrations.py` (111 líneas) solo importa la stdlib y el motor | Cumple. Importa el privado `_valid_name` de `fields.py` (O-39) |
| Registry | T-ENG-37 | Cadena exacta `1 … N-1`, invocables, `Mapping`; el error nombra la clase y no el contenido | Cumple |
| Suite de contrato | T-ENG-38 | `stored_samples()` por versión; cada muestra pasa por `current_section` de 04 (la misma función que usa la lectura); la suite falla sin una muestra, con un paso roto o con un paso que loguea (variantes registradas en el test) | Cumple. Un paso que escribe por `print` o por un logger con `propagate=False` no se ve (O-40) |
| C-14 | las dos | `field_migrations.py` 111, `test_field_migrations.py` y `test_contract.py` por debajo de 400 | Cumple |

## 4. Tests faltantes de T-ENG-01..36

Están todos los tests que nombran las fichas. Faltan estos casos, ninguno exigido por un AC. De `T-ENG-34..36` (2026-12-23):
el único caso de AC-ENG-35 sin test de punta a punta (el tope vence en una lectura que sigue a una escritura) se agregó
en esta verificación (§3.25); en `http/client.py` quedan sin cubrir las líneas 187 y 233 (`LocalProtocolError`, O-17).

| Tarea | Caso sin test |
|---|---|
| T-ENG-01 | Las tablas de capacidades son de solo lectura (ya anotado en seguimientos de #201) |
| T-ENG-07 | `IntegrationContext` con `integration_id`/`organization_id` que no son UUID, `credentials` o `configuration` de otro tipo (`context.py:99,105,107`) |
| T-ENG-08 | `pattern` que no es `str` (`fields.py:104`) y `decimal_places=True` (ya anotados en #209); `FieldIssue` con campos inválidos (`fields.py:210,212,214`) |
| T-ENG-10 | `run_operation` sin `idempotency_key` (el log lleva `null`; la sonda manual dio bien) |
| T-ENG-17 | `dev.py` registra el Fake y `base.py`/`prod.py` no (2 mutaciones). Una ruta mala en `dev.py` sí la detecta `tests/config`. Lo de `prod` es de `T-INT-21` |
| T-ENG-17 | Detalles del modo dev (5 mutaciones): el prefijo exacto y solo al comienzo del token, `sha256` con 12 caracteres, y el `provider_code` del error |
| T-ENG-19 | Un guion puede cambiar `reference`, `qr` o `internal_note` (3 mutaciones de `CHANGEABLE`). Si faltara uno, el guion daría `TypeError`: no pasa en silencio |
| T-ENG-19, T-ENG-20, T-ENG-33 | El Fake usa `provider_idempotency_value` y no la clave directa, al crear, cancelar y devolver (1 mutación en cada uno; hoy son iguales). `T-ENG-27` no lo cierra: el caso de AC-ENG-31 llama al método, no mira qué recibe el proveedor (O-27) |
| T-ENG-20 | El lock de `cancel_charge` y el de las lecturas (2 mutaciones, `cancel_charge` y `read_charge` de `world.py`). Los de crear y devolver sí tienen test |
| T-ENG-20 | La clave de una cancelación: queda libre si el cobro no existe, y sigue tomada si se perdió la respuesta (2 mutaciones) |
| T-ENG-20 | Un guion de `cancel_charge` que cambia `state` (por ejemplo, se pagó mientras se cancelaba) y uno sobre un cobro ya cerrado, que no tiene efecto (2 mutaciones). El primero da `charge_not_cancelable` y el cobro queda `PAID` (sonda) |
| T-ENG-20 | Una cancelación que falla registra el cobro pedido (1 mutación; la sonda dio bien) |
| T-ENG-33 | Otra cuenta puede usar la misma clave para devolver su propio cobro (1 mutación). Para crear sí tiene test |
| T-ENG-33 | Las devoluciones en la respuesta de `find_charge` y de una creación repetida (2 mutaciones). El AC solo pide `get_charge`; la sonda dio bien en las dos |
| T-ENG-33 | Una devolución informada por más que el total deja el cobro `REFUNDED` (1 mutación; la sonda dio bien) |
| T-ENG-33 | Un guion de `refund` puede cambiar `internal_note` y no puede cambiar `id` (2 mutaciones de `CHANGEABLE`) |
| T-ENG-21 | El lock de las listas (1 mutación) |
| T-ENG-21 | Dos POS de cuentas distintas tienen referencias distintas (1 mutación). Dentro de una cuenta, y para los Stores, sí tiene test |
| T-ENG-21 | Un POS sin Store pedido con uno da `pos_store_mismatch` (1 mutación; O-13) |
| T-ENG-21 | Un `ensure_*` que falla por un guion no registra el recurso, aunque exista (1 mutación) |
| T-ENG-21 | Un guion de `ensure_*` no puede cambiar el `id` (2 mutaciones de `CHANGEABLE`) |
| T-ENG-22 | Un vector de firma calculado fuera de `webhooks.sign` (sin el `.` y con SHA-1 en vez de SHA-256, 2 mutaciones). La sonda dio bien; lo necesita quien firme avisos a mano en dev |
| T-ENG-22 | La tolerancia sale de la clase: una variante con otro `webhook_max_age` (1 mutación, fijarla en 5 min). La sonda dio bien |
| T-ENG-23 | El marcador en el resultado de `cancel_charge` (1 mutación que solo detectan otros tests del Fake, por otro motivo). `create_charge` se sumó al test tras la revisión previa. Desde el commit de `T-ENG-27`, `harness.results()` llama a `cancel_charge` y la suite de contrato lo cubre (§3.21) |
| T-ENG-23 | El aviso del test de AC-ENG-23 va sin `account`: el caso de un aviso con cuenta no está. La mutación `account_id` ← marcador sí la detecta |
| T-ENG-24 | ~~Un `Retry-After` de exactamente 10 dígitos~~: **sumado antes del commit** (`9999999999` y dígitos no ASCII en `test_RN_ENG_07_retry_after_seconds_and_http_date`) |
| T-ENG-24 | ~~Un status de 600 o más~~: **sumado antes del commit** (600 en `test_RN_ENG_05_2xx_to_4xx_are_not_raised`, da `None`) |
| T-ENG-24 | Las fallas que pueden ocurrir antes de enviar y no son de conexión (`UnsupportedProtocol`, `ProxyError`, `LocalProtocolError`): **antes del commit** `test_RN_ENG_11_unclear_failure_before_send_is_taken_as_sent` fija el comportamiento actual (`ProviderUnknown` en escritura) hasta decidir O-17 |
| T-ENG-24 | Las aserciones de `__cause__`/`__context__` de `test_RN_ENG_18_httpx_message_is_discarded` (pasaban siempre) **se quitaron antes del commit**; el `raise … from None` lo prueba `T-ENG-25` (**cubierto**: `test_RN_ENG_07_a_timeout_is_not_retried` mira `__context__` y `__cause__`, y la mutación `from error` la detecta) |
| T-ENG-25 | ~~`gzip` roto~~: **sumado antes del commit** (`test_RN_ENG_18_broken_compressed_body_is_response_unreadable`) |
| T-ENG-25 | ~~JSON demasiado anidado~~: **sumado antes del commit**, junto con `NaN`, `Infinity` y bytes no UTF-8 (`test_RN_ENG_18_unreadable_json_is_response_unreadable`) |
| T-ENG-25 | ~~Pedido que `httpx` no puede armar~~: **sumado antes del commit** (URL `https://[::1/x`, header no ASCII, `Decimal` en `json` y un header con salto de línea, en `test_RN_ENG_20_request_httpx_cant_build_is_an_adapter_bug`) |
| T-ENG-25 | ~~`content-length` mayor que 1 MiB sin leer~~: **sumado antes del commit** con un cuerpo que falla si se lo itera (`test_RN_ENG_18_declared_size_over_1_mib_is_not_read`) |
| T-ENG-25 | ~~`trust_env=False`~~: **sumado antes del commit** (bloqueante de la revisión previa): un espía de `httpx.Client` fija `trust_env=False`, `follow_redirects=False` y TLS verificado (`test_RN_ENG_07_client_verifies_tls_and_ignores_the_environment`); se quitó el `HTTPS_PROXY` que no probaba nada |
| T-ENG-25 | `stream=True` y `response.close()` (2 mutaciones): no se observan con `MockTransport`; quedan para la revisión |
| T-ENG-25 | Un 1xx, un 3xx distinto de 302 o un status de 600 o más vuelven como `EngineResponse` (O-23). Sin test que lo fije |
| T-ENG-26 | El log de un 3xx devuelto al adaptador (`outcome=error`, WARNING): la mutación `http_status <= 399` sobrevive |
| T-ENG-26 | Un `ReadTimeout` en una escritura loguea `reason=timeout` y `http_status=null` (sonda en verde, sin test en el árbol; el de conexión sí está) |
| T-ENG-26 | Un header de la respuesta con un valor marcado no aparece en el log (sonda en verde, sin test; hoy se prueba el cuerpo de la respuesta) |
| T-ENG-26 | `duration_ms` mide el pedido (la mutación `0` sobrevive; el test exige `>= 0`). Se podría fijar con un transporte que tarde y un mínimo |
| T-ENG-26 | El `provider_request` que deja un `LocalProtocolError` (O-17): `MockTransport` no lo produce, la línea 176 de `client.py` queda sin cubrir |
| T-ENG-27 | Dos avisos distintos dan `dedup_key` distintas (la mutación `dedup_key` constante sobrevive a la suite; la detecta `fake/test_fake_webhooks.py`) |
| T-ENG-27 | El marcador en el resultado de `cancel_charge` (ver la fila de `T-ENG-23`) |
| T-ENG-27 | Que la parametrización falle con un adaptador sin harness: lo hace la fixture, pero solo se ve registrando uno en settings (mutación de §3.21); `test_RN_ENG_21_registered_adapter_without_harness_fails` prueba `missing_harnesses()`, no la fixture. La línea 35 de `test_contract.py` queda sin cubrir |
| T-ENG-28 | Un módulo del motor que importa otra app (`apps.tenancy.models`, `apps.charges.services`): no hay caso porque la regla no lo prohíbe (O-30; M8 sobrevive) |
| T-ENG-28 | `from .. import *` o `from apps.integrations import *` dentro del motor (O-29) |
| T-ENG-28 | `replace_transport` importado desde un módulo de producción con segmento `tests` (`apps/charges/tests.py`) (O-28) |
| T-ENG-29 | Los huecos declarados del chequeo AST: `os.system`/`os.popen`/`os.exec*`, `ProcessPoolExecutor`, `import_module(variable)`, `getattr(urllib, "request")`, un `import *` propio que reexporta y un reexport del motor con alias (O-32). Son límites del análisis estático, no casos que falten |
| T-ENG-30 | Ninguno. El test toma el bloque del TOML real por texto y corta en la primera línea en blanco (O-36) |

`T-ENG-25` cerró la última fila de `T-ENG-24` (`from None`).
`T-ENG-33` cerró una fila de `T-ENG-20`: `refunded` llega como `REFUNDED` (`test_AC_ENG_20_refund_reflected_in_get_charge` y
`test_RN_ENG_16_only_a_paid_charge_is_refunded`). Las demás de `T-ENG-20` siguen abiertas.
`T-ENG-21` cerró la de `T-ENG-18`: el `list_limit` por defecto del Fake (`test_AC_ENG_09_fake_branch_link_read_through_registry`).
Los ganchos sin implementar de `T-ENG-11`, `12`, `13`, `31` y `32` salen de esta lista: el registry rechaza la clase
(`test_RN_ENG_13_missing_hook_of_declared_capability_rejected`, los 12 ganchos).

## 5. Pruebas transversales

| Prueba | Estado |
|---|---|
| Aislamiento entre organizaciones | N/A: el motor no lee datos de negocio (design §9); lo cubren 04, 06 y 07. Un aviso de otra cuenta da `MISMATCH` en `check_event_account` (soporte); descartarlo lo hace y lo verifica SPEC-07 (RN-ENG-17, H-11). `FakeWorld` es uno por proceso, compartido por todas las organizaciones: es un proveedor simulado, sin credenciales ni datos reales. Las variantes también lo comparten, aunque tengan otro `provider_code`; los cobros y las claves se separan por cuenta: con otro token no se ven ni se repiten (`test_RF_ENG_05_charges_belong_to_the_account`), ni se cancelan (`test_RF_ENG_05_cancel_charge_of_another_account_is_not_found`) ni se devuelven (`test_RF_ENG_05_refund_of_another_account_is_not_found`). Los Stores y POS también se separan por cuenta (`test_RF_ENG_05_ensure_pos_in_a_missing_store_creates_nothing`) |
| Permisos por rol | N/A: sin endpoints |
| Idempotencia y duplicados | Parcial. `create_charge` con el Fake: reintento, timeout ambiguo, conflicto (AC-ENG-06, 21 y 25), dos hilos con la misma clave (RN-ENG-06) y varios cobros con la misma referencia (Q-333), en verde. `cancel_charge` con el Fake: cobro ya cerrado, timeout ambiguo y la misma clave con otro cobro (AC-ENG-24, RN-ENG-06 y RN-ENG-11), en verde. `refund` con el Fake: reintento, conflicto por otro monto, timeout ambiguo y dos devoluciones a la vez (RN-ENG-06, RN-ENG-11 y RN-ENG-16), en verde. Del motor están el formato de la clave (`test_RN_ENG_06_*`, en `values.py` y en `cancel_charge`/`refund`), su paso al gancho y al log, y el mapeo por defecto (AC-ENG-31); en el contrato, `provider_idempotency_value` determinista en cada adaptador (`T-ENG-27`, §3.21; sin mirar que se use al enviar, O-27). Repetir `test_connection` con el Fake da lo mismo (AC-ENG-11). El cliente HTTP no reintenta: 503, 429 y un timeout registran un solo pedido (AC-ENG-26, §3.19). `ensure_*` con el Fake: "crear si no existe" por `external_key`, consulta que falla, respuesta perdida y dos hilos a la vez (AC-ENG-13, AC-ENG-14 y RN-ENG-12), en verde; en el contrato, `ensure_store` con recurso existente y `test_connection`/`list_stores` sin escrituras (`T-ENG-27`, en verde; `ensure_pos` y AC-ENG-14 no están en el contrato) |
| Orden y reenvío de eventos | Parcial. Reenvío con el Fake: el mismo aviso, reenviado con otro `timestamp`, da la misma `dedup_key` (AC-ENG-22), en verde; un aviso más viejo que la tolerancia se rechaza. En el contrato (`T-ENG-27`): byte alterado, aviso viejo y la misma `dedup_key` al parsear dos veces, en verde. El orden de llegada y lo que se hace con un duplicado son de SPEC-07; un `id` vacío da `webhook_unparseable` (O-15, resuelta). Cuenta del aviso: `check_event_account` clasifica los cuatro casos (§3.17); el descarte y las alertas de RN-ENG-17 son de SPEC-07 (sin AC en 03) |
| Sin secretos en logs ni errores | Parcial: `Credentials`, DTO, errores, `run_operation`, los argumentos de `verify_webhook`, `test_connection` del Fake con credenciales sintéticas en el contexto, los datos inválidos y la excepción ajena del Fake en una escritura, y el rechazo y la lectura fallida de un aviso del Fake (sin secreto, firma ni cuerpo en el log ni en el error; sonda, §3.16), en verde. La clasificación HTTP no copia el mensaje ni la URL de `httpx` (con un token en la query) al error (`test_RN_ENG_18_httpx_message_is_discarded`, §3.18). El cliente lanza sus errores fuera del `except` (sin `__context__`) y `EngineResponse` no muestra el cuerpo (§3.19). El log `provider_request` (`T-ENG-26`) no lleva URL, query, headers ni cuerpos (§3.20). El logger `httpx` de la biblioteca ya no escribe host ni ruta: `httpx` y `httpcore` están silenciados desde #233 (`f5d7d40`, O-20 resuelta). `route` la pasa el adaptador y el cliente no puede saber si es una plantilla: O-24 |
| Migraciones | N/A: el motor no tiene tablas |
| Fronteras del motor y red del adaptador | Con `T-ENG-28` y `T-ENG-29`: el motor no ve el núcleo, Django (salvo `loading.py`) ni `httpx` (salvo `engine/http/`), y un adaptador solo sale a la red por el cliente del motor. En verde sobre `2664944` y con 8 de 9 mutaciones detectadas (§2.1); la que sobrevive es O-30 |

Todas las filas de esta tabla se volvieron a ejecutar sobre `2664944` (§2.1); los "Parcial" de idempotencia, orden y secretos lo son por alcance (lo que falta es de SPEC-05, 06 o 07), no por tests en rojo.

## 6. Validación funcional manual (la hace el dueño)

El módulo no tiene UI ni endpoints: no hay validación funcional de pantallas. El humo con el Fake es de 04 (`T-INT-52`).
Para que el dueño confirme la evidencia por su cuenta (opcional, ~10 minutos):

1. **Requisito:** Docker arriba y el repo en `main` (`2664944` o posterior). Desde la raíz, con el stack levantado:
   `DC stop worker beat`.
2. **Suites del módulo:** `DC exec -T -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest -q tests/integrations tests/architecture`.
   **Esperado:** todo verde; solo puede fallar `test_RN_PLT_09_architecture_job_runs_architecture_tests` (lee `.github/`,
   que no está montado; pasa en CI). Después, `DC start worker beat`.
3. **La frontera muerde:** agregar al final de `backend/apps/integrations/providers/fake/world.py` la línea
   `import requests`, correr `DC exec -T -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest -q tests/architecture/test_AC_ENG_28_provider_network.py`.
   **Esperado:** falla `test_AC_ENG_28_providers_import_no_network_library_nor_sdk` nombrando `requests`. Deshacer con
   `git checkout -- backend/apps/integrations/providers/fake/world.py` y repetir: verde.
4. **Cobertura:** en GitHub, Actions → el run `ci` de `main` en `2664944` → job `coverage`, paso `check_coverage.py`.
   **Esperado:** el gate `integrations-engine` pasa con ≥ 90 % de líneas y ramas (98,57 % y 97,61 %).
5. **Estado:** `python scripts/check_spec_state.py`. **Esperado:** `03-integrations-engine: 38 tareas (38 ✅); 37 AC (37 con
   test que nombra el AC, 0 sin test con su ID, 0 en baseline)` y `OK: sin drift.`
6. **El tope total muerde (1.0.9):** `DC exec -T -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest -q
   tests/integrations/engine/http/test_operation_deadline.py tests/integrations/engine/test_operation_deadline_scope.py
   tests/integrations/engine/test_AC_ENG_36_server_timeout.py`. **Esperado:** todo verde, en pocos segundos (ninguna
   espera real pasa ~0,3 s). Después, en `backend/apps/integrations/engine/adapter_core.py`, cambiar
   `if not (error.retryable and write_sent()):` por `if True:` y repetir el primer archivo. **Esperado:** fallan los
   tests de AC-ENG-35 que convierten tras una escritura, entre ellos
   `test_AC_ENG_35_deadline_during_read_after_write_is_unknown`. Deshacer con
   `git checkout -- backend/apps/integrations/engine/adapter_core.py` y repetir: verde.
7. **Versión del esquema (1.0.10):** `DC exec -T -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest -q -rs
   tests/integrations/engine/test_field_migrations.py tests/integrations/engine/test_registry_validation.py
   tests/integrations/contract`. **Esperado:** todo verde y ningún `skip`. Después, en
   `backend/tests/fakes/field_migrations.py`, borrar `2: add_has_statement` de `MIGRATIONS` (el adaptador de prueba en la versión 3) y repetir.
   **Esperado:** el adaptador ya no se puede registrar (`field_migrations must have one step for each version from 1 to
   N-1`) y fallan los tests que lo usan. Deshacer con `git checkout -- backend/tests/fakes/field_migrations.py` y repetir: verde.

## 7. Revisión de código (reviewer)

Las 33 tareas se revisaron en sus PR (#201 a #238), cada una con `reviewer` APROBADO sobre el head que se mergeó (`T-ENG-27`: #234; `T-ENG-28`: #237 sobre `cf23601`; `T-ENG-29`: #238, RECHAZADO sobre `13dbd16` y APROBADO sobre `082f0d3`; `T-ENG-30`: #236 sobre `22e9223`). Sus observaciones no bloqueantes de #236 a #238 son O-28 a O-36 (§8). Las de la spec 1.0.9: `T-ENG-34`, #297
(RECHAZADO sobre `af58922`, APROBADO sobre `04ed502`); `T-ENG-36`, #298 (APROBADO sobre `ce18418`, sin observaciones);
`T-ENG-35`, #299 (APROBADO sobre `097ec04`). Sus no bloqueantes abiertos son O-37 y O-38; el de #299 sobre la fila 3
después de una escritura se resolvió con un test en esta verificación (§3.25). La revisión transversal de #239 no
cubre `T-ENG-34..36`: cada una se revisó en su PR sobre el diff completo. Lo mismo para `T-ENG-37` (#302, APROBADO sobre `d574cc7`)
y `T-ENG-38` (#304, APROBADO sobre `90e5234`); sus no bloqueantes abiertos son O-39 y O-40 (el de #302 que pedía cubrir en
`T-ENG-38` un paso que loguea quedó cubierto: `test_AC_ENG_37_step_that_logs_fails_the_suite`).

**Revisión transversal del módulo (hecha):** el `reviewer` revisó `engine/**` y `providers/fake/**` sobre `main` `2664944` junto con el PR de esta verificación (#239, veredicto APROBADO sobre `038e77f`, comentario del 2026-12-10). Sin bloqueantes contra C-02, C-06, C-09, C-14, ADR-0011, red ni BD. O-30 no se viola hoy: el motor solo importa `apps.integrations.engine.*`, `apps.common.logging` (`operations.py:19`, `http/logging.py:14`) y `apps.common.feature_flags` (`loading.py:13`); al endurecer la regla, permitir solo esos. Informativa: `FakeWorld` es un singleton por proceso (un cobro creado en `web` no lo ve `worker`); tenerlo en cuenta para el humo de 04 (`T-INT-52`).

## 8. Hallazgos

Ningún defecto contra un AC en `T-ENG-25` ni en `T-ENG-26`, ni bloqueante en las tareas anteriores. Los tests que faltan
están en §4. RN-ENG-17 (descarte y alerta) no se verifica en 03: no es un defecto de `T-ENG-23` sino el hueco H-11, que
cierra SPEC-07. Con `T-ENG-26`, AC-ENG-04 y AC-ENG-32 pasan a ✔. El log propio cumple §3.11, y O-20 (el logger `httpx` escribía la ruta concreta) se
resolvió por Carril O en #233 (`f5d7d40`).

Ningún defecto contra un AC en `T-ENG-27`: con la suite de contrato, AC-ENG-09, 11, 12, 13, 22, 23 y 31 pasan a ✔ (27 de
32 mutaciones detectadas, §3.21). Dos observaciones nuevas, no bloqueantes: O-26 (el caso de AC-ENG-23 puede pasar en
vacío; resuelta antes del commit con `raw_answers()`) y O-27 (el de AC-ENG-31 no mira qué recibe el proveedor). Las observaciones que proponían cubrir algo en
`T-ENG-27` (O-1, O-3, O-5, O-13, O-14, O-16, O-19, O-23, O-24 y O-25) **siguen abiertas**: la ficha no pide esos casos y
la suite no los tiene; quedan para SPEC-05 (que trae el primer adaptador real y su harness) o para una tarea que amplíe la
suite, y su sugerencia ya no puede apuntar a `T-ENG-27`.

Observaciones abiertas: O-1 y O-2 (en los seguimientos de #211 de `tasks.md`), O-3, resuelta en parte (#212), O-5,
resuelta en parte (#217; cerrada para el Fake en `T-ENG-22`), O-11 (#226), O-13 (#227), O-14 (#228), O-16 (#229) y
O-17, resuelta en parte en el cliente (`T-ENG-25` y `T-ENG-26`), O-18 y O-19 (#230), O-21 a O-23 (`T-ENG-25`), O-24 y
O-25 (`T-ENG-26`) y O-27 (`T-ENG-27`); O-26 se resolvió antes del commit de `T-ENG-27`.
Resueltas: O-4, O-6 a O-10 y O-12 (antes del commit de `T-ENG-21`), O-15 (antes del commit de `T-ENG-22`) y O-20 (#233).

**Verificación completa (2026-12-10):** ningún defecto contra un AC en `T-ENG-28`, `T-ENG-29` ni `T-ENG-30`. Con ellas, AC-ENG-03, AC-ENG-07 y AC-ENG-28 pasan a ✔ y el gate de RNF-ENG-03 corre en CI. El seguimiento de #231 (`replace_transport` fuera de los tests) quedó cubierto en `T-ENG-28`. Observaciones nuevas, todas **no bloqueantes**: O-28 a O-36 (de las revisiones de #236, #237 y #238 y de las mutaciones de §2.1). La más relevante es O-30 (severidad media): la regla del motor no impide importar otra app del núcleo, y por esa vía entraría `django.db`; cumple el texto de AC-ENG-03 y design §3.10, pero no la intención de RN-ENG-03/RN-ENG-10. Siguen abiertas, sin cambios: O-1, O-2, O-3, O-5, O-11, O-13, O-14, O-16, O-17 (en parte), O-18, O-19, O-21 (en parte), O-23, O-24, O-25 y O-27; casi todas apuntan a SPEC-05 (primer adaptador real y su harness) o a la próxima edición de `design.md`.

**Pasada del 2026-12-23 (spec 1.0.10, sobre `f50064c`):** ningún defecto contra un AC en `T-ENG-37` ni `T-ENG-38`;
AC-ENG-37 queda ✔ (§1, §2.4, §3.26). Cuatro observaciones nuevas, no bloqueantes: O-39 y O-41 (código del motor), O-40 (lo
que la suite no puede ver de un paso que loguea, para la revisión de SPEC-05) y O-42 (ubicación de una muestra de prueba).

**Pasada del 2026-12-23 (spec 1.0.9):** ningún defecto contra un AC en `T-ENG-34`, `T-ENG-35` ni `T-ENG-36`; AC-ENG-35 y
AC-ENG-36 quedan ✔ (§1, §3.25). El no bloqueante 1 del `reviewer` de #299 (la fila 3 de §3.13 en una lectura posterior a
una escritura, sin test de punta a punta) se resolvió en esta verificación con
`test_AC_ENG_35_deadline_during_read_after_write_is_unknown`, que falla con la conversión de `run_hook` desactivada. Dos
observaciones nuevas, no bloqueantes: O-37 (de #297) y O-38 (de #299). El no bloqueante del veredicto RECHAZADO de #297 (un test si
se elegía la opción b) del bloqueante) no aplica: se aplicó la a), sin pasar `pending` a `sent` al cerrar un alcance
anidado (`test_RN_ENG_05_nested_write_pending_not_converted_without_next_request`).

| ID | Observación | Archivo:línea | Regla | Sugerencia |
|---|---|---|---|---|
| O-1 | Un error de la taxonomía se propaga tal cual, como pide el diseño. Si el adaptador lo lanza dentro de un `except`, conserva en `__context__` la excepción ajena con su mensaje, que saldría en un traceback completo (reproducido con la sonda) | `backend/apps/integrations/engine/operations.py:86-87` | RN-ENG-08 | Que lo cubran el cliente HTTP (`T-ENG-24`/`T-ENG-25`) y la suite de contrato (`T-ENG-27`), o decidir que el motor corte la cadena. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-2 | Si un adaptador lanza él mismo `ProviderUnknown` con `adapter_error` o `invalid_provider_response`, no hay alerta: solo alertan la envoltura y `idempotency_conflict`. El diseño no define ese caso | `backend/apps/integrations/engine/operations.py:77-78` | design §3.7, §3.11 | Precisar en el diseño que esos dos `reason` los pone solo el motor |
| O-3 | El control de las plantillas corre solo al crear la clase. Se saltea si se asigna `Clase.test_connection` después, si se asigna `self.test_connection` en el `__init__`, o si una clase intermedia redefine `__init_subclass__` sin `super()` (los tres reproducidos: sin control ni log). Cumple el diseño, que solo pide `__init_subclass__` | `backend/apps/integrations/engine/adapter.py:57-70` | RN-ENG-02, design §3.4 | Resuelto en parte: `T-ENG-15` repite el control al registrar y cubre el primer caso, si ocurre antes, y el tercero. Queda `self.<operación>` en el `__init__` (la clase se registra, sonda): `T-ENG-27`. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-4 | **Resuelta en `T-ENG-17`.** Una falla devuelta por el gancho, en vez de lanzada, se aceptaba y quedaba en el log como `ok` | `backend/apps/integrations/engine/adapter.py:78-80` | RF-ENG-07, RNF-ENG-02 | Q-332 a): el gancho solo devuelve `CONNECTED`; otro resultado es `AdapterContractError` (§3.10) |
| O-5 | Si `_verify_webhook` deja salir un `ContractValueError` (por ejemplo, al leer la fecha de un header mal formado), el aviso se rechaza, pero como `ProviderUnknown(invalid_provider_response)` y con alerta (reproducido con la sonda). Cumple el diseño (paso 6), pero el aviso todavía no está autenticado: cualquiera que conozca la URL podría disparar alertas | `backend/apps/integrations/engine/operations.py:77-85` | RN-ENG-09, design §3.4 paso 6 | Que el adaptador convierta todo dato mal formado en `WebhookVerificationError`, y que lo prueben `T-ENG-22` y `T-ENG-27`. **Resuelta para el Fake en `T-ENG-22`:** todo header mal formado da `webhook_signature_invalid` (§3.16). Queda la suite de contrato (`T-ENG-27`) para los demás adaptadores. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-6 | **Resuelta en `T-ENG-19`.** El contrato no decía qué hace `find_charge` con varios cobros de la misma referencia, y el Fake devolvía el último: un duplicado quedaba oculto | `backend/apps/integrations/providers/fake/adapter.py` (`_find_charge`) | RF-ENG-03, RN-ENG-11 | Q-333 a): `ProviderUnknown(existence_ambiguous)` (spec 1.0.8, §3.12) |
| O-7 | **Resuelta en `T-ENG-19`.** El docstring de `ChargeOutcome` no avisaba que `changes` no tiene efecto al repetir una clave | `backend/apps/integrations/providers/fake/world.py` (`ChargeOutcome`) | RF-ENG-05 | El docstring lo aclara y `script` rechaza los guiones imposibles. Un guion con `changes` sobre una clave repetida se sigue consumiendo sin efecto, como dice el docstring |
| O-8 | **Resuelta en `T-ENG-20`.** Un monto que no es un número no daba `invalid_provider_response`: en `get_charge` salía `InvalidOperation` y en `create_charge`, `adapter_error` | `backend/apps/integrations/providers/fake/adapter.py` (`_amount`) | RN-ENG-05, design §3.5 | El Fake lo convierte en `ContractValueError`, igual que una fecha ilegible (§3.13). Para SPEC-05 está en los seguimientos de #224 |
| O-9 | **Resuelta en `T-ENG-20`.** Un guion que creaba un cobro con el `id` de otro hacía que `get_charge` dejara salir `SeveralChargesError` | `backend/apps/integrations/providers/fake/world.py` (`CHANGEABLE`) | RN-ENG-05 | Un guion ya no puede cambiar `id`: `TypeError` |
| O-10 | **Resuelta en `T-ENG-20`.** Una fecha con zona que se sale de rango al pasarla a UTC (`9999-12-31T23:59:59-03:00`) no daba `invalid_provider_response` | `backend/apps/integrations/providers/fake/adapter.py` (`_expiration`) | RN-ENG-05, design §3.5 | Es un caso más de AC-ENG-33. Que SPEC-05 lo tenga en cuenta: hay proveedores que usan el año 9999 como "sin vencimiento" |
| O-11 | Una devolución `PENDING` queda así para siempre: ningún guion la pasa después a `SUCCEEDED` o `FAILED`, ni cambia las devoluciones que da `get_charge`. Cumple AC-ENG-20 y la ficha, pero SPEC-06 no puede probar con el Fake una devolución que se confirma más tarde | `backend/apps/integrations/providers/fake/world.py` (`refund`, `CHANGEABLE`) | RN-ENG-16, RF-ENG-05 | Sumarlo a los seguimientos de `tasks.md` para SPEC-06, junto al del cobro que pasa a `paid` (#224) |
| O-13 | RN-ENG-12 y design §4.4 dicen qué hacer si el POS existente es del mismo Store o de otro, no si no tiene Store. El Fake da `pos_store_mismatch`, sin test. Es la opción prudente: no crea ni mueve nada | `backend/apps/integrations/providers/fake/pos.py` (`_ensure`) | RN-ENG-12, design §4.4 | Precisarlo en la próxima edición del diseño, antes de SPEC-05 y `T-INT-39`, y sumar el caso a `T-ENG-27`. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-14 | Solo se rechaza la antigüedad: un aviso firmado con fecha futura se acepta (10 años, sonda) y queda válido hasta que pasan esa fecha y la tolerancia, así que su ventana de repetición no tiene tope. Cumple RN-ENG-09 y design §3.9, que solo hablan de "más viejo". Hace falta el secreto para firmarlo, y la `dedup_key` lo frena en SPEC-07 | `backend/apps/integrations/providers/fake/webhooks.py:70` | RN-ENG-09, design §3.9 | El comportamiento actual lo fija `test_RN_ENG_09_a_future_date_is_not_too_old`. Decidir en la próxima edición del diseño si la tolerancia también acota el futuro (por ejemplo, `abs()`), antes de SPEC-05, y sumar el caso a `T-ENG-27`. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-15 | **Resuelta antes del commit:** un `id` vacío da `webhook_unparseable` (caso `body_with(id="")`). Era: un aviso con `id` vacío se acepta y su `dedup_key` es `sha256("")`: dos avisos distintos sin `id` compartirían clave y SPEC-07 descartaría el segundo como repetido (sonda). En el Fake solo pasa si el aviso lo arma así quien tiene el secreto | `backend/apps/integrations/providers/fake/webhooks.py:91` | RN-ENG-17 | Que un `id` vacío sea `webhook_unparseable`, o dejarlo anotado para SPEC-05 y la suite de contrato |
| O-16 | `check_event_account` compara la cuenta tal cual (lo fija el caso `ACCOUNT.upper()`). Si un adaptador escribe la misma cuenta con otro formato en el aviso y en `test_connection` (un número en el JSON del aviso y un texto con ceros a la izquierda, u otras mayúsculas), el resultado es `MISMATCH` y SPEC-07 descartaría avisos legítimos, con alerta. En el Fake no pasa: el aviso trae la cuenta como texto y `test_connection` la da con `account_of` | `backend/apps/integrations/engine/events.py:32` | RN-ENG-17, design §4.5 | Que SPEC-05 normalice `account_id` igual en `parse_webhook` y en `test_connection` (confirmar con S-001), y que `T-ENG-27` lo pruebe en la suite de contrato (la cuenta de un aviso firmado coincide con la de `test_connection`). **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-17 | **Resuelta en parte en `T-ENG-25` y `T-ENG-26`** (`T-ENG-26`: un nombre o valor de header que no es `str` da `AdapterContractError` sin enviar ni loguear, y el `LocalProtocolError` al escribir tampoco deja `provider_request`, §3.20) (y antes del commit de `T-ENG-25`: un header con salto de línea se rechaza antes de armar el pedido, y un `LocalProtocolError` al escribir da `AdapterContractError`): el cliente rechaza antes de enviar, con `AdapterContractError`, todo pedido que no es `https`, sin host, con un método desconocido o que `httpx` no puede armar, y con `trust_env=False` y sin proxy configurado no hay `ProxyError`; `UnsupportedProtocol` ya no puede salir del cliente. **Queda:** un header con `\r\n` pasa el armado (sonda) y lo rechaza `h11` al escribir (`h11` lo rechaza, sonda; sin probar de punta a punta, porque `MockTransport` no pasa por `h11`), así que sale `httpx.LocalProtocolError` y en una escritura da `ProviderUnknown` sin que nada haya salido. Además la regla "otra falla = después de enviar" sigue sin escribir en el diseño. Era: toda falla de transporte que no sea `ConnectError`, `ConnectTimeout` ni `PoolTimeout` se trata como "después de enviar": en una escritura, `ProviderUnknown` (sin `reason` propio si no es timeout); en una lectura, `ProviderUnavailable`, `retryable`. Para `ReadError`, `RemoteProtocolError`, `WriteError` y `CloseError` es la lectura prudente de RN-ENG-11 (la respuesta se perdió o el pedido pudo llegar), aunque RN-ENG-05 y ADR-0013 solo nombran 5xx y timeouts. Pero `UnsupportedProtocol` (URL mal armada), `LocalProtocolError` (pedido inválido del lado del cliente) y `ProxyError` (no se llegó al proveedor) ocurren antes de enviar: en una escritura dan `ProviderUnknown` y mandan a SPEC-06 por el camino de recuperación sin motivo, y en una lectura dan `ProviderUnavailable` `retryable`, así que un bug del adaptador se reintentaría sin fin (sonda con las 16 clases de `httpx`) | `backend/apps/integrations/engine/http/errors.py:32,76-80`, `backend/apps/integrations/engine/http/client.py:109-115` | RN-ENG-05, RN-ENG-11, ADR-0013 | Escribir en `design.md §3.7` (o una nota del ADR) la regla "otra falla de transporte = después de enviar", y decidir si `ProxyError` es `connection_failed` y si `UnsupportedProtocol`/`LocalProtocolError` son un bug (`AdapterContractError` o `EngineConfigurationError`) en vez de una falla del proveedor. Sumar el test del caso que se decida. Para el header, que el cliente rechace `\r`, `\n` y `\0` en nombres y valores antes de enviar (`AdapterContractError`), con test |
| O-18 | `Retry-After` no tiene tope: 10 dígitos admiten hasta ~317 años (`9999999999` → 115740 días) y una fecha HTTP hasta el año 9999 (sonda). RN-ENG-07 pide que quien reintenta lo respete; un proveedor con un valor absurdo dejaría una tarea de Celery estacionada para siempre. Una fecha pasada da 0 y un valor ilegible, negativo o de más de 10 dígitos, `None` (quien reintenta usa su propia espera): eso es razonable y está probado | `backend/apps/integrations/engine/http/errors.py:101-115` | RN-ENG-07 | Fijar un tope en quien reintenta (SPEC-06 y SPEC-07) o en el motor, en la próxima edición del diseño |
| O-19 | `default_4xx_error` da `ProviderRejected` para un 409 (lo fija el caso `409` del test y lo dice el docstring), como pide ADR-0013 ("otro 4xx → rechazo"). RN-ENG-05 pone el 409 como ejemplo de conflicto de clave (`ProviderValidationError(idempotency_conflict)`, con alerta): un adaptador que use el helper para todos sus 4xx perdería el conflicto y su alerta, y SPEC-06 lo trataría como un rechazo final | `backend/apps/integrations/engine/http/errors.py:88-98` | RN-ENG-05, ADR-0013 | Que SPEC-05 traduzca su 409 explícito con evidencia en fixtures (S-001) y que `T-ENG-27` pruebe en la suite de contrato que la misma clave con otro cuerpo da `idempotency_conflict`. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-20 | **Resuelta en #233 (`f5d7d40`, Carril O, `context/worklog/2026-12-09-silence-httpx-loggers.md`):** `httpx` y `httpcore` están en `SILENCED_LOGGERS`; `backend/tests/logging/test_RN_ENG_18_http_library_loggers.py` lo fija. Era: El logger `httpx` de la biblioteca emite a INFO, por cada pedido del cliente, `HTTP Request: <MÉTODO> <URL> "HTTP/1.1 <status>"`, y `apps/common/logging/setup.py` no lo silencia (`SILENCED_LOGGERS` no lo incluye; sonda con `config.settings.test` y `config.settings.dev`, nivel efectivo INFO). La redacción de la plataforma (AC-PLT-08) borra la query y el `user:clave@` (salió `https://[REDACTED]@provider.test/v1/x?[REDACTED]`), así que el riesgo de un token en la query queda mitigado; pero salen el host y la **ruta concreta**, con los identificadores que lleve (`/v1/payments/<id>`, una cuenta, un email en la ruta), contra design §3.11 ("la plantilla, nunca la URL") y duplicando el futuro `provider_request`. Con `LOG_LEVEL=DEBUG`, `httpcore` además registra los headers de la respuesta (`receive_response_headers.complete return_value=…`, leído en `httpcore/_trace.py`; sin sonda de punta a punta: `MockTransport` no pasa por `httpcore`). Ya pasaba con el intercambio de Google (ADR-0004) | `backend/apps/common/logging/setup.py` (`SILENCED_LOGGERS`) | RNF-ENG-02, design §3.11, `C-06` | Silenciar `httpx` y `httpcore` (o fijarlos en WARNING) con un test, en `T-ENG-26` (que trae el log propio) o por Carril O; es zona roja de logs de la plataforma |
| O-21 | **Resuelta en parte antes del commit:** `json()` decodifica todo número con fracción como `Decimal` (`parse_float=Decimal`) y `NaN`/`Infinity` dan `response_unreadable` (`test_RN_ENG_14_json_numbers_with_a_fraction_are_decimal`). Queda cómo escribe un adaptador un monto en `json=` (un `Decimal` da `AdapterContractError`): SPEC-05 con S-001. Era: `EngineResponse.json()` usa `json.loads` por defecto: un número con decimales llega como `float` (`1.5`, y `12345678901234567890.1` → `1.2345678901234567e+19`, sonda) y acepta `NaN`/`Infinity`. Un adaptador que lea un monto de ahí trabaja con `float` antes de `provider_amount` (`Decimal(str(x))` no recupera lo perdido), contra `C-01` y RN-ENG-04. En la otra dirección, `json=` con un `Decimal` da `AdapterContractError` (sonda): el adaptador tiene que pasar los montos como texto. Ni la ficha ni ADR-0013 dicen cómo se decodifica | `backend/apps/integrations/engine/http/client.py:61-66` | `C-01`, RN-ENG-04, RN-ENG-14 | Decidir antes de SPEC-05: `json.loads(..., parse_float=Decimal, parse_constant=<rechazo>)` en el motor (con test y entrada en el diseño) o una regla explícita para los adaptadores. La regla de arquitectura de `T-ENG-28` (AC-ENG-07) no lo detecta: no hay un `float` escrito |
| O-22 | **Resuelta antes del commit:** el cliente manda siempre `Accept-Encoding: identity` (lo fija `test_RN_ENG_20_only_the_adapter_headers_are_sent`, aun si el adaptador pide `gzip`); un proveedor que comprima igual sigue midiéndose después de descomprimir. Era: el tope de 1 MiB se mide sobre el cuerpo ya descomprimido, y `httpx` descomprime cada bloque leído sin límite: un `gzip` de 200 KB con 200 MiB de ceros dio `response_unreadable`, pero con un pico de 437 MiB de memoria (sonda con `MockTransport`, que entrega el cuerpo en un solo bloque; por red, cada bloque de ~64 KiB puede inflarse a decenas de MiB). Atenúa que el cliente no manda `Accept-Encoding` (sonda), así que un proveedor correcto no comprime | `backend/apps/integrations/engine/http/client.py:154-164` | design §7 (tope de 1 MiB) | Mandar `Accept-Encoding: identity` o leer con `iter_raw` y descomprimir con tope; decidirlo en la próxima edición del diseño. Riesgo bajo: el proveedor es de confianza y el canal es TLS |
| O-23 | Vuelven al adaptador como `EngineResponse` un 1xx, cualquier 3xx y un status de 600 o más (sonda: 199, 304, 600), (el docstring se corrigió antes del commit: "una respuesta que no es 429 ni 5xx") y ADR-0013 solo habla de 2xx–4xx. Con un 3xx es lo que pide "sin redirecciones", pero el adaptador tiene que saber que puede recibirlo; un status fuera de 100–599 tampoco tiene regla | `backend/apps/integrations/engine/http/client.py:40-41,139-151` | ADR-0013, RN-ENG-07 | Corregir el docstring o decidir que lo que no es 2xx–4xx sea `invalid_provider_response`/`response_unreadable`; que `T-ENG-27` o SPEC-05 prueben un 3xx. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-24 | **Resuelta en parte antes del commit:** el cliente acepta solo `[A-Za-z0-9_.{}-]` por segmento, sin `//` y hasta 256 caracteres, así que `route="/v1/orders/payer@example.com"` se rechaza. **Queda:** no puede saber si un segmento de letras y dígitos es un valor real (el id del pago) en vez de un marcador `{…}`. La garantía de §3.11 ("la plantilla, nunca la URL") depende de cada adaptador | `backend/apps/integrations/engine/http/client.py` (`request`, chequeo de `route`) | RNF-ENG-02, design §3.11, `C-06` | Que la suite de contrato (`T-ENG-27`) o la revisión de SPEC-05 comprueben que cada `route` es un literal con marcadores `{…}` (la restricción de caracteres ya está en el cliente). **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-25 | `integration_id` es opcional en el constructor del cliente y queda `null` en el log si el adaptador no lo pasa. Nada obliga a pasarlo ni lo prueba fuera del test del cliente; sin él, un `provider_request` solo se asocia a su integración por `organization_id` y el contexto ligado | `backend/apps/integrations/engine/http/client.py` (`__init__`) | RNF-ENG-02, design §3.11 | Que la suite de contrato o SPEC-05 fije que el adaptador construye el cliente con `context.integration_id`. **Tras `T-ENG-27`:** sigue abierta; la suite de contrato no tiene este caso (la ficha no lo pide, §3.21) |
| O-26 | **Resuelta antes del commit:** `Harness.raw_answers()` devuelve las respuestas crudas de `results()` y el caso exige que existan y lleven el marcador. Era: el caso de AC-ENG-23 solo buscaba `harness.raw_marker` en los resultados; no comprueba que esté en las respuestas simuladas. Un harness que declara un marcador que no está en ninguna respuesta, o un Fake cuyas respuestas no lo llevan, pasan en verde (las dos mutaciones sobreviven). Para el Fake lo cubre `fake/test_no_raw_body.py`; para un adaptador real (SPEC-05), nada | `backend/tests/integrations/contract/cases.py` (`raw_marker_is_absent`) | RN-ENG-18, AC-ENG-23 | Que el harness exponga las respuestas crudas que usó (o un contador) y el caso exija que el marcador aparezca en ellas antes de buscarlo en los DTO; como mínimo, en el harness de SPEC-05 |
| O-27 | El caso de AC-ENG-31 llama a `provider_idempotency_value` y comprueba que sea determinista, pero no que el adaptador mande ese valor al proveedor al crear, cancelar o devolver: un adaptador que mande la clave cruda (o una derivación propia) pasa. Tampoco puede ver un valor que cambia por ventana de tiempo (la mutación por minuto sobrevive) | `backend/tests/integrations/contract/cases.py` (`idempotency_value_is_deterministic`) | RN-ENG-06, AC-ENG-31 | Que el harness muestre la clave que recibió el proveedor (en el Fake, la clave de `world`; en SPEC-05, el header grabado por el transporte) y un caso compare con `provider_idempotency_value(KEY)`. Cierra también la fila de `T-ENG-19/20/33` de §4 |
| O-28 | Baja. La exención de `replace_transport` vale para cualquier módulo con un segmento `tests` dentro de `apps/` o `config/` (por ejemplo `apps/charges/tests.py`), no solo para `backend/tests/` (que no se escanea). Hoy no hay ninguno (revisión de #237) | `backend/tests/architecture/engine_rules.py:131` | Seguimiento de #231, C-12 | Eximir solo `backend/tests/` (o por ruta, no por segmento) en una tarea de arquitectura |
| O-29 | Baja. `from .. import *` o `from apps.integrations import *` dentro del motor no se marcan (`apps.integrations.*` no cae en `FORBIDDEN`); sería una violación solo si el `__init__` de `integrations` reexportara capas del núcleo (revisión de #237) | `backend/tests/architecture/engine_rules.py:21,80` | AC-ENG-03, RN-ENG-10 | Tratar `apps.integrations.*` como prohibido en el motor |
| O-30 | **Media.** La frontera del motor solo prohíbe las capas de `apps.integrations`: un módulo de `engine/` que importe `apps.tenancy.models` o `apps.charges.services` pasa (mutación M8 de §2.1, sobrevive), y por esa vía entraría `django.db` transitivo. Fiel a design §3.10 y al texto de AC-ENG-03, no a la intención de RN-ENG-03/RN-ENG-10 (el motor no ve el núcleo) (revisión de #237 y sonda) | `backend/tests/architecture/engine_rules.py:51-52` | RN-ENG-03, RN-ENG-10, design §3.10 | En la próxima edición de `design.md §3.10` (con Historial): "`apps.*` salvo `apps.common` y el propio motor", como AC-ENG-28; después, una tarea que endurezca la regla y sume el caso |
| O-31 | Informativa. AC-ENG-07 hereda la semántica de AC-PLT-31: una anotación `x: float` no se marca, solo usos como valor o llamada; el test fija ese comportamiento. Hoy el motor usa `float` solo en anotaciones de duración (`operations.py:191`, `http/logging.py:37`), no de montos | `backend/tests/architecture/test_AC_ENG_03_engine_boundary.py:227-229` | AC-ENG-07, C-02 | Ninguna; los DTO rechazan `float` en tiempo de ejecución (`test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected`) |
| O-32 | Informativa. Huecos declarados del chequeo AST de red: `os.system`/`os.popen`/`os.exec*`, `concurrent.futures.ProcessPoolExecutor`, `import_module(variable)`, `getattr(urllib, "request")`, un `import *` propio que reexporta, y los reexports del motor con alias o con los nombres `http`/`logging` (revisión de #238) | `backend/tests/architecture/network_rules.py:52-57,101-104` | AC-ENG-28, RN-ENG-20 | Que la revisión de cada adaptador (SPEC-05) los mire a mano; la regla es la frontera estática, no la única |
| O-33 | Informativa. La regla de red es más estricta que design §3.10 ("`asyncio` streams"): prohíbe `asyncio`, `multiprocessing`, `subprocess`, `ctypes`, `http` entero (con `http.HTTPStatus`) y `xml.sax` (revisión de #238) | `backend/tests/architecture/network_rules.py:21-50,83-92` | design §3.10 | Registrarlo en la próxima edición de `design.md §3.10` y avisarlo en SPEC-05 (los códigos de estado los da el motor) |
| O-34 | Informativa. `engine_reexport` busca nombres de red en cualquier segmento bajo `apps.integrations.engine`: un módulo futuro del motor llamado `select`, `ssl`, `socket` o `_x` daría un falso positivo. Falla cerrado (revisión de #238) | `backend/tests/architecture/network_rules.py:101-104,122-125` | ADR-0013 | Tenerlo en cuenta al nombrar módulos del motor |
| O-35 | Baja. `test_RN_ENG_20_adr_dir_is_the_repo_decisions_folder` se salta si `context/` no existe. En CI corre (checkout completo) y en esta corrida local también; si un día el job no lo monta, se saltaría en silencio (revisión de #238) | `backend/tests/architecture/test_AC_ENG_28_provider_network.py:255-259` | C-13 | Que el job `architecture` falle con `skip` en ese test (por ejemplo, `-rs` y un chequeo), o cambiar el `skip` por `fail` cuando corre en CI |
| O-36 | Baja. `test_RNF_ENG_03_engine_gate_is_90_lines_and_branches` toma el bloque del gate del TOML real buscando el texto `[[gate]]\nname = "integrations-engine"` y corta en la primera línea en blanco: un comentario o una línea en blanco dentro del bloque lo rompe (falla visible, no pasa en vacío) (revisión de #236) | `scripts/tests/test_AC_PLT_22_check_coverage.py:319-321` | C-15 | Armar el config a partir del `Gate` que devuelve `load_gates` |
| O-37 | Informativa. AC-ENG-36 dice "el registry lo rechaza", pero el rechazo ocurre al **construir** `HttpTimeouts` (`engine/values.py:140`): una clase con un tope mayor que el máximo, ≤ 0 o ausente no se puede definir y nunca llega a `ProviderRegistry.register`, que solo chequea `isinstance(http_timeouts, HttpTimeouts \| None)`. Es equivalente (el test comprueba que el registry queda vacío), pero un `HttpTimeouts` armado sin pasar por su constructor (p. ej. con `object.__new__`) no se volvería a chequear al registrar (revisión de #297) | `backend/apps/integrations/engine/registry.py:112-115`, `backend/tests/integrations/engine/test_registry_validation.py:128-144` | AC-ENG-36, RNF-ENG-01 | Ninguna por ahora; si un adaptador real llega a armar la declaración de otra forma, sumar el chequeo del tope en `register` |
| O-38 | Informativa. `begin_request()` corre antes de enviar, también cuando después `httpx` rechaza el pedido (`LocalProtocolError` → `AdapterContractError`, no sale). Sin efecto práctico: en una mutante el motor lo envuelve en `ProviderUnknown(adapter_error)` y en una lectura es un bug del adaptador que se propaga (revisión de #299) | `backend/apps/integrations/engine/http/client.py:165` | design §3.13 paso 0 | Ninguna; si se toca `client.py`, mover `begin_request()` después de que el pedido pudo armarse del todo |
| O-39 | Baja. `engine/field_migrations.py` importa `_valid_name`, privado de `engine/fields.py`, para validar los nombres del resultado de un paso (revisión de #302) | `backend/apps/integrations/engine/field_migrations.py:17` | ADR-0011, C-12 | Hacerlo público en `fields.py` (o moverlo a un módulo común del motor) la próxima vez que se toque el archivo |
| O-40 | Informativa. La suite de contrato detecta un paso que loguea solo por la captura de `structlog`/`logging`: un paso que escribe con `print`, a `sys.stderr` o por un logger con `propagate=False` pasa (revisión de #304). La regla "un paso no loguea" (design §3.6) sigue dependiendo de la revisión | `backend/tests/integrations/contract/test_contract.py:188` | RF-ENG-06, design §3.6 | Sumarlo a la checklist de revisión del PR de SPEC-05 (y de cada adaptador que declare pasos) |
| O-41 | Informativa. Sin cubrir `engine/field_migrations.py:107-108`: el `except` para un `Mapping` cuyo `items()` lanza al leerse (resultado de un paso que no es un mapa de valores guardables). AC-ENG-37 se cumple con los demás casos de `invalid_result` | `backend/apps/integrations/engine/field_migrations.py:107-108` | AC-ENG-37 | Un caso con un `Mapping` que lanza en `items()`, en la próxima tarea que toque el archivo |
| O-42 | Baja. `CONFIGURATION_V2` (la muestra de la versión 2 del adaptador de prueba) vive en `test_contract.py` y no en `tests/fakes/field_migrations.py` con las demás; 04 no la necesitó (revisión de #304) | `backend/tests/integrations/contract/test_contract.py:50` | C-12 | Moverla a `tests/fakes/field_migrations.py` si otro test la usa |

## 9. Decisión

**Con hallazgos (propuesta: aprobable cuando el dueño dé el OK).** El resultado queda en "Con hallazgos" hasta la revisión del módulo completo y el OK del dueño; no hay bloqueantes. Los 34 AC quedan ✔, ejecutados en verde sobre `2664944` (local y CI); RNF-ENG-02
y RNF-ENG-03 se cumplen (gate `integrations-engine`: 98,57 % de líneas y 97,61 % de ramas, umbral 90/90). No hay
hallazgos bloqueantes: O-28 a O-36 son nuevos y no bloqueantes (O-30, media, pide una edición de `design.md §3.10` y una
tarea que endurezca la regla); las observaciones abiertas anteriores apuntan a SPEC-05/06/07 o al diseño. No hay
tareas a reabrir. Las 33 tareas pueden pasar a 🧪 cuando el dueño dé el OK (este documento no las mueve).

**Actualización 2026-12-23 (spec 1.0.9, sobre `ce2cf1f`):** sigue **Con hallazgos, sin bloqueantes**. 36 AC ✔: AC-ENG-35 y
AC-ENG-36 se suman con `T-ENG-34..36`, ejecutados en verde junto con la suite completa del backend (§2.3). O-37 y O-38 son
informativas. Las 36 tareas pueden pasar a 🧪 con el OK del dueño. Con esto queda resuelto H-1 de SPEC-04
(`specs/04-integration-management/verification.md §8`).

**Actualización 2026-12-23 (spec 1.0.10, sobre `f50064c`):** sigue **Con hallazgos, sin bloqueantes**. 37 AC ✔: AC-ENG-37 se
suma con `T-ENG-37` y `T-ENG-38`, ejecutados en verde con la suite completa del backend (6345 pasan) y el gate
`integrations-engine` en 98,65 % de líneas y 98,11 % de ramas (§2.4). O-39 a O-42 son bajas o informativas. Las 38 tareas
pueden pasar a 🧪 con el OK del dueño.

**Falta para `Verified` (decisión del dueño):**
1. ~~La revisión del diff completo del módulo por el `reviewer` (§7).~~ Hecha en #239 (APROBADO sobre `038e77f`).
2. El OK explícito del dueño, con conocimiento de O-30 (aceptarla como seguimiento o pedir antes la tarea que endurece la
   regla) y de que RN-ENG-17 se verifica en SPEC-07 (H-11).
3. Opcional: la confirmación propia del dueño con la checklist de §6.

Al marcar `Verified`, se suma la fila al Historial de cambios de `spec.sdd.md` y las 38 filas de `tasks.md` pasan a 🧪.
