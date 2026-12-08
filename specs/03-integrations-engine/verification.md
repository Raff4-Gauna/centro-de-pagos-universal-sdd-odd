---
spec: SPEC-03
fecha: 2026-12-07
resultado: Pendiente     # Aprobada | Con hallazgos | Rechazada
alcance: parcial (T-ENG-01..10 de 30)
verificado_por: qa-verifier + reviewer
version_spec: 1.0.3
commit_verificado: c00590a
---

# Verificación parcial — Módulo de Motor de Integraciones (SPEC-03)

> **Esta verificación es parcial y NO habilita `Verified`.** Cubre `T-ENG-01..09` (en `main`) y `T-ENG-10` (`c00590a`,
> PR #211). `T-ENG-11..30` no están hechas. El `qa-verifier` trabajó antes del commit; `operations.py` no cambió desde
> entonces (blob `9ce18be7`) y a `test_operations.py` solo se le sumaron tres tests, con la suite del motor repetida. Si
> esos dos archivos cambian antes del merge, hay que repetir las filas de AC-ENG-25 y AC-ENG-33.

**Conteo:** 34 AC: **1 ✔ · 13 ⚠ parciales · 20 ✘ pendientes**.

## 1. Matriz AC → test

Rutas relativas a `backend/tests/integrations/engine/`. ✔: todo el AC cubierto por tests ejecutados en verde. ⚠: solo
una parte, también en verde. ✘: pendiente, sin test del AC. "Falta" sigue la tabla "Cobertura AC → tareas" de `tasks.md`.

| AC | Test(s) ejecutados y qué comprueban | Resultado | Falta |
|---|---|---|---|
| AC-ENG-01 | — | ✘ | T-ENG-14, T-ENG-16 |
| AC-ENG-02 | — | ✘ | T-ENG-12 |
| AC-ENG-03 | — (la regla base `test_AC_PLT_14_adapter_boundary.py` pasa, pero todavía no existe `providers/`) | ✘ | T-ENG-28 |
| AC-ENG-04 | — | ✘ | T-ENG-24, T-ENG-26 |
| AC-ENG-05 | `test_context.py::test_AC_ENG_05_token_absent_from_repr_logs_and_exceptions`: `repr`/`str`, log de structlog y de `logging`, y el texto de cinco excepciones | ✔ | — |
| AC-ENG-06 | — | ✘ | T-ENG-19 |
| AC-ENG-07 | `test_charge_request.py::test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected`: solo `CreateChargeRequest` | ⚠ | T-ENG-28 (sin `float` en el núcleo) |
| AC-ENG-08 | `test_http_timeouts.py::test_AC_ENG_08_http_timeouts_require_four_positive_values`: solo `HttpTimeouts` | ⚠ | T-ENG-25 (construir el cliente) |
| AC-ENG-09 | `test_fields.py::test_AC_ENG_09_field_spec_keeps_declared_attributes`, `test_field_schema.py::test_AC_ENG_09_schema_keeps_sections_and_order` | ⚠ | T-ENG-18 (lectura por el registry), T-ENG-27 (contrato) |
| AC-ENG-10 | `test_dto_connection_events_pos.py::test_AC_ENG_10_connection_status_invariants`, `…_repr_has_no_credentials`: solo el DTO | ⚠ | T-ENG-11, T-ENG-17 (`test_connection`, log) |
| AC-ENG-11 | — | ✘ | T-ENG-17, T-ENG-27 |
| AC-ENG-12 | — | ✘ | T-ENG-13, T-ENG-21, T-ENG-27 |
| AC-ENG-13 | — | ✘ | T-ENG-21, T-ENG-27 |
| AC-ENG-14 | — | ✘ | T-ENG-21 |
| AC-ENG-15 | — | ✘ | T-ENG-15, T-ENG-16 |
| AC-ENG-16 | `test_capabilities.py::test_AC_ENG_16_capability_values_are_the_seven_lowercase`; tabla como datos en `test_RN_ENG_13_operation_capability_table_matches_spec` | ⚠ | T-ENG-11, T-ENG-12, T-ENG-13, T-ENG-18 (que el motor la aplique) |
| AC-ENG-17 | `test_money_values.py::test_AC_ENG_17_*` (3), `test_charge_request.py::test_AC_ENG_17_create_charge_request_rejects_bad_amounts`: los cinco montos y el valor exacto en los tres DTO | ⚠ | T-ENG-12 (`refund`) |
| AC-ENG-18 | — | ✘ | T-ENG-12, T-ENG-19 |
| AC-ENG-19 | `test_dates.py::test_AC_ENG_19_require_utc_rejects_naive_and_offset`, `test_charge_results.py::test_AC_ENG_19_charge_result_rejects_naive_expires_at`, `test_dto_connection_events_pos.py::test_AC_ENG_19_provider_event_rejects_naive_occurred_at` | ⚠ | T-ENG-12 (rango), T-ENG-19 (vencimiento propio) |
| AC-ENG-20 | — | ✘ | T-ENG-12, T-ENG-20 |
| AC-ENG-21 | — | ✘ | T-ENG-19 |
| AC-ENG-22 | `test_dto_connection_events_pos.py::test_AC_ENG_22_provider_event_has_no_state_field`: solo los campos del DTO | ⚠ | T-ENG-13, T-ENG-22, T-ENG-27 (firma, antigüedad, `dedup_key`) |
| AC-ENG-23 | `test_charge_results.py::test_AC_ENG_23_results_have_no_raw_fields`, `test_dto_connection_events_pos.py::test_AC_ENG_23_provider_event_has_no_raw_fields`: solo la forma de los DTO | ⚠ | T-ENG-23, T-ENG-27 (respuesta simulada con marcador) |
| AC-ENG-24 | — | ✘ | T-ENG-12, T-ENG-20 |
| AC-ENG-25 | `test_errors.py::test_AC_ENG_25_*` (3): jerarquía, `retryable`, `provider_code`. `test_operations.py::test_AC_ENG_25_foreign_exception_in_mutating_becomes_unknown_with_alert` (las 5 mutantes) y `…_in_read_propagates` (las 7 lecturas, misma instancia). Alerta del conflicto: `test_RN_ENG_05_idempotency_conflict_logs_alert` | ⚠ | T-ENG-19, T-ENG-20 (con el Fake), T-ENG-24 (timeout de lectura y conflicto HTTP) |
| AC-ENG-26 | — | ✘ | T-ENG-25 |
| AC-ENG-27 | `test_context.py::test_AC_ENG_27_credentials_pickle_json_and_copy_fail`, `…_context_exposes_account_id_or_none` | ⚠ | T-ENG-17 (el adaptador lee `account_id`) |
| AC-ENG-28 | — | ✘ | T-ENG-29 |
| AC-ENG-29 | — | ✘ | T-ENG-14, T-ENG-16 |
| AC-ENG-30 | — | ✘ | T-ENG-13, T-ENG-21 |
| AC-ENG-31 | — | ✘ | T-ENG-11, T-ENG-27 |
| AC-ENG-32 | — | ✘ | T-ENG-24, T-ENG-26 |
| AC-ENG-33 | `test_money_values.py::test_AC_ENG_33_*` (2): `1500.5` → `1500.50`; `1500.001` y `0.00` fallan. `test_operations.py::test_AC_ENG_33_contract_value_error_in_hook_becomes_invalid_provider_response`: las 12 operaciones, no `retryable`, con alerta | ⚠ | T-ENG-20 (con el Fake, por `get_charge`/`create_charge`) |
| AC-ENG-34 | `test_charge_request.py::test_AC_ENG_34_external_reference_rejected`, `…_description_over_150_or_with_control_rejected` | ⚠ | T-ENG-19 (`pos_ref_required`) |

## 2. Ejecución (2026-12-07)

| Comando | Resultado |
|---|---|
| `pytest tests/integrations/engine tests/architecture` (contenedor `backend`) | 484 pasan, 1 falla de entorno conocida: `test_RN_PLT_09_architecture_job_runs_architecture_tests` (`.github/` no está montado) |
| `pytest tests/integrations/engine --cov=apps.integrations.engine --cov-branch` | 235 pasan; 98 % en total, `operations.py` 100 % de líneas y ramas. Dato informativo: el gate de RNF-ENG-03 es `T-ENG-30` |
| `mypy .` (contenedor `backend`) | Sin errores, 567 archivos |
| `ruff check` y `ruff format --check` sobre el motor y sus tests (host, `0.17.3`; el repo fija `0.17.6`) | Sin hallazgos |
| `pytest tests/integrations/engine` y `mypy . ../scripts` sobre `c00590a`, con los tres tests nuevos | 239 pasan; mypy sin errores, 623 archivos |
| Suite completa de backend, frontend, scripts y `pre-commit` | No ejecutados en esta pasada |

## 3. T-ENG-10 contra el diseño

| Regla | Comprobado | Resultado |
|---|---|---|
| design §3.4 paso 3, RNF-ENG-02 | Un solo `integrations.provider_operation` por operación, con los siete campos de §3.11; `idempotency_key` llega sin redactar a la línea JSON real | Cumple. El log por pedido HTTP es `T-ENG-26` |
| design §3.4 paso 6, RN-ENG-05 | `ContractValueError` se evalúa antes que la envoltura genérica; `AdapterContractError` se envuelve en mutantes; `KeyboardInterrupt`/`SystemExit` nunca se envuelven | Cumple |
| design §3.11 | Alerta en `error` con `alert=True`, `error_type` y `frames` sin mensaje, para los tres `reason` | Cumple |
| RN-ENG-08 | El mensaje ajeno no aparece en los logs ni en el `ProviderUnknown`, y `__cause__`/`__context__` quedan en `None` | Cumple; ver O-1 |

Sonda manual, fuera de la suite: DTO reales con `1500.001`, `0.00` y vencimiento sin zona dentro del gancho, en
`get_charge` y `create_charge`, dan `invalid_provider_response`; `1500.5` da `1500.50`. No reemplaza a `T-ENG-20`.

## 4. Tests faltantes de T-ENG-01..10

Están todos los tests que nombran las fichas. Faltan estos casos menores, ninguno exigido por un AC:

| Tarea | Caso sin test |
|---|---|
| T-ENG-01 | Las tablas de capacidades son de solo lectura (ya anotado en seguimientos de #201) |
| T-ENG-07 | `IntegrationContext` con `integration_id`/`organization_id` que no son UUID, `credentials` o `configuration` de otro tipo (`context.py:99,105,107`) |
| T-ENG-08 | `pattern` que no es `str` (`fields.py:104`) y `decimal_places=True` (ya anotados en #209); `FieldIssue` con campos inválidos (`fields.py:210,212,214`) |
| T-ENG-10 | `run_operation` sin `idempotency_key` (el log lleva `null`; la sonda manual dio bien) |

## 5. Pruebas transversales

| Prueba | Estado |
|---|---|
| Aislamiento entre organizaciones | N/A: el motor no lee datos de negocio (design §9); lo cubren 04, 06 y 07 |
| Permisos por rol | N/A: sin endpoints |
| Idempotencia y duplicados | Pendiente: solo está el formato de la clave (`test_RN_ENG_06_idempotency_key_is_lowercase_uuid`); falta `T-ENG-19`, `T-ENG-27` |
| Orden y reenvío de eventos | Pendiente: `T-ENG-22` (`dedup_key`); el proceso del aviso es de SPEC-07 |
| Sin secretos en logs ni errores | Parcial: `Credentials`, DTO, errores y `run_operation` en verde; falta el cliente HTTP (`T-ENG-25`, `T-ENG-26`) |
| Migraciones | N/A: el motor no tiene tablas |

## 6. Validación funcional manual (la hace el dueño)

No aplica: el módulo no tiene UI ni endpoints. El humo con el Fake es de 04 (`T-INT-52`).

## 7. Revisión de código (reviewer)

`T-ENG-01..09` se revisaron en sus PR (#201 a #210). La revisión previa de
`T-ENG-10` y de la coherencia del módulo (2026-12-07) no encontró bloqueantes. Pidió tres tests, ya sumados: tope de
`frames`, `duration_ms` exacto y `from None`. El veredicto formal de `T-ENG-10` es el comentario en #211; la revisión del
módulo completo se hace al mergear `T-ENG-30`.

## 8. Hallazgos

Ningún defecto bloqueante en `T-ENG-10`. Observaciones:

| ID | Observación | Archivo:línea | Regla | Sugerencia |
|---|---|---|---|---|
| O-1 | Un error de la taxonomía se propaga tal cual, como pide el diseño. Si el adaptador lo lanza dentro de un `except`, conserva en `__context__` la excepción ajena con su mensaje, que saldría en un traceback completo (reproducido con la sonda) | `backend/apps/integrations/engine/operations.py:77-78` | RN-ENG-08 | Que lo cubran el cliente HTTP (`T-ENG-24`/`T-ENG-25`) y la suite de contrato (`T-ENG-27`), o decidir que el motor corte la cadena |
| O-2 | Si un adaptador lanza él mismo `ProviderUnknown` con `adapter_error` o `invalid_provider_response`, no hay alerta: solo alertan la envoltura y `idempotency_conflict`. El diseño no define ese caso | `backend/apps/integrations/engine/operations.py:68-69` | design §3.7, §3.11 | Precisar en el diseño que esos dos `reason` los pone solo el motor |

## 9. Decisión

**Pendiente.** La spec sigue *Approved* y ninguna tarea pasa a 🧪 por este documento. Se repite la verificación completa
al mergear `T-ENG-30`.
