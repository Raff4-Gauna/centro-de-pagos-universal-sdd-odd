---
spec: SPEC-04
fecha: 2026-12-27
resultado: Con hallazgos     # Aprobada | Con hallazgos | Rechazada
alcance: completo (T-INT-01..66, las 66 tareas; la pasada del 2026-12-23 suma T-INT-56..61 de la spec 1.0.10; el cierre de H-16 del 2026-12-24 suma T-INT-62/63 con la evidencia de sus PR, §2.2; el cierre de H-3 y H-4 del 2026-12-27 suma T-INT-64..66 con corridas propias sobre el código de 45961c9, §2.3)
verificado_por: qa-verifier; revisión transversal del módulo por el reviewer (§7)
version_spec: 1.0.15
commit_verificado: f50064c3d015b7c0f2e9f4452370e74378ed7e2e     # 779f494 para T-INT-01..55 (§2); f50064c para T-INT-56..61 (§2.1); T-INT-62/63 sin corrida propia, evidencia de #313 y #314 (§2.2); T-INT-64..66, corridas sobre el código de 45961c9 (§2.3)
---

# Verificación — Módulo de Gestión de Integraciones (SPEC-04)

> **Verificación completa sobre `main` en `779f494`** (PR #286, `T-INT-55`, la última de las 55 tareas). Todas las
> corridas de §2 son de esta verificación y sobre ese SHA; lo que se toma de CI o de revisiones anteriores lo dice. **No
> habilita `Verified` por sí sola:** la decide el dueño (§9), después de la validación manual de §6 y de la revisión del
> módulo completo (§7).
>
> **Pasada del 2026-12-23 sobre `main` en `f50064c`** (serie Q-452 a), spec 1.0.10 a 1.0.12, ADR-0015): #301 (diseño),
> #303 `8452670` (`T-INT-57`), #305 `644dd73` (`T-INT-56`, migración 0005), #307 `25c9a72` (`T-INT-58`, con design 1.0.11),
> #306 `120b460` (`T-INT-59`), #308 `aa9d23d` (`T-INT-60`) y #309 `f50064c` (`T-INT-61`, migración 0006), más `T-ENG-37`
> (#302) y `T-ENG-38` (#304) de SPEC-03. Suma AC-INT-47 a AC-INT-50 (§1), la corrida (§2.1), RF-INT-16 y RN-INT-28 (§3), las
> pruebas transversales de la serie y una sonda HTTP (§5.12), tres pasos manuales del comando (§6, 38 a 40) y H-16 a H-25
> (§8). **H-11 queda resuelto.** Sin cambios de código ni de tests; solo una edición editorial de la spec (1.0.12, §9).
>
> **Cierre de H-16 (2026-12-24, `main` en `e138021`):** Q-457 a) (dueño, 2026-12-24), spec y design 1.0.13: #312 `ff48fba`
> (diseño), #313 `e264d59` (`T-INT-62`: `409 field_data_outdated` en las siete operaciones, `API_VERSION` 0.37.0) y #314
> `e138021` (`T-INT-63`: el texto en las pantallas). Suma los tests por HTTP y de pantallas a AC-INT-49 (§1), la evidencia
> (§2.2) y H-26 a H-30 (§8). **H-16 queda resuelto.** Este cierre no repite corridas: cita lo que reportaron los PR y su CI.
>
> **Cierre de H-3 y H-4 (2026-12-27, `main` en `45961c9`):** Q-422 a) y H-4 (dueño, 2026-12-26), spec y design 1.0.15:
> #342 `e17755a` (diseño), #343 `146818b` (`T-INT-64`: `409 provider_not_registered` en las ocho operaciones que buscan
> el adaptador, `API_VERSION` 0.38.0), #344 `4ef39ab` (`T-INT-65`: `auth_invalid` también cuando una operación real
> encuentra las credenciales rechazadas) y #345 `45961c9` (`T-INT-66`: el texto en las pantallas). Suma AC-INT-51 y la
> evidencia nueva de AC-INT-32 (§1), las corridas sobre el código de `45961c9` (§2.3), RN-INT-26, RNF-INT-04 y
> RNF-INT-07 (§3), la serie en §4 y §7, H-3 y H-4 resueltos y H-33 nuevo (§8). **H-3 y H-4 quedan resueltos.**

**Conteo:** 51 AC (`AC-INT-01` a `AC-INT-51`): **51 ✔ · 0 ⚠ · 0 ✘** (2026-12-27: la spec 1.0.15 suma AC-INT-51, ✔ sobre
el código de `45961c9`, §2.3). Antes, 50 AC: **50 ✔** (2026-12-23: la spec 1.0.10 suma AC-INT-47 a AC-INT-50, los cuatro
✔ sobre `f50064c`, §2.1). Antes, 46 AC: **46 ✔** (2026-12-22). Sobre `779f494` eran 45 ✔ y 1 ⚠: AC-INT-14, cuyo test
simulaba el timeout y no colgaba de verdad; lo comprobé con una sonda propia (§5.6), que además mostró que el límite era
por fase y no total (H-1, resuelto el 2026-12-23 por SPEC-03 1.0.9). Pasó a ✔ el 2026-12-22 con un test que cuelga de
verdad contra un socket local (H-2 resuelto). `check_spec_state.py` informaba "52 AC" para 04 (hoy "58", con los 51 AC)
porque cuenta también las referencias cruzadas de la spec (`AC-CHG-18`, `AC-ENG-03`, `AC-ENG-11`, `AC-TEN-03`,
`AC-TEN-12`, `AC-TEN-37`), que no son criterios de este módulo (H-12).

**Límites por otros módulos** (no son defectos de 04): lo que depende de cobros (SPEC-06) se prueba contra el puerto
`PendingChargesPort` con un doble y contra `provider_session`/`lock_integration_for_new_charge`, que son el contrato que
SPEC-06 va a consumir; la ruta de webhooks (SPEC-07) se prueba en la búsqueda `find_by_webhook_route_key`, que es lo que
SPEC-07 va a llamar. Cada fila lo dice en "Límite".

## 1. Matriz AC → test

Rutas relativas a `backend/tests/integrations/`, salvo `xt/…` = `backend/tests/cross_tenant/` y `scripts/…`. ✔: el
criterio completo cubierto por tests que leí (ejercen el criterio, no solo lo nombran) y que corrieron en verde sobre
`779f494`. ⚠: solo una parte. ✘: sin test.

| AC | Test(s) ejecutados y qué comprueban | Resultado | Límite / nota |
|---|---|---|---|
| AC-INT-01 | `services/test_create_integration.py::test_AC_INT_01_create_connected_sets_created_by_and_event` (fila de A, `created_by`, juego cifrado que abre con el llavero, evento `integration.created` con metadata sin valores, log sin secreto); `api/test_create_integration_api.py::test_AC_INT_01_post_returns_201_with_connection_test` (owner y admin, `201`, `connection_test`); E2E por HTTP (§5.7, paso `create`) | ✔ | — |
| AC-INT-02 | `api/test_create_integration_api.py::test_AC_INT_02_organization_id_in_body_is_unknown_field`: `400 unknown_field`, ni A ni B tienen integración, sin prueba de conexión ni eventos | ✔ | Se rechaza el cuerpo en vez de ignorar el campo; el AC solo exige que B no gane nada |
| AC-INT-03 | `services/test_create_integration.py::test_AC_INT_03_unregistered_provider_rejected` (`otro`, `7`, `None`, y `fake` fuera del registry → error en `provider_code`, nada guardado, sin llamadas) | ✔ | — |
| AC-INT-04 | `test_AC_INT_04_missing_or_bad_environment_rejected`, `…_environment_the_adapter_does_not_declare_rejected`, `…_candidate_context_carries_the_environment` (`services/test_create_integration.py`); `services/test_resolve_context.py::test_AC_INT_04_context_carries_environment` | ✔ | — |
| AC-INT-05 | `domain/test_field_validation.py` (5 tests: requerido, vacío, formato, ambos válidos, orden); `services/test_create_integration.py::test_AC_INT_05_invalid_fields_never_call_test_connection` y `…_field_issue_from_validate_fields_…` (sin `test_connection`, sin fila). "Ningún archivo del núcleo cambia por el Fake": lo comprobé con `grep` (fuera de `engine/` y `providers/` solo `checks.py` nombra `fake`, para rechazarlo en prod) y lo sostiene `tests/architecture/test_AC_ENG_03_engine_boundary.py` | ✔ | — |
| AC-INT-06 | `api/test_representation_by_role.py::test_AC_INT_06_owner_sees_configured_and_date_never_secret` (owner y admin, detalle y lista: ni el valor ni ningún trozo, ni el cifrado) y `…_public_fields_and_account_full` | ✔ | — |
| AC-INT-07 | `security/test_no_secret_leaks.py::test_AC_INT_07_secret_never_leaks` (12 caminos: alta, alta rechazada, reemplazo, reemplazo de otra cuenta, prueba `AUTH_INVALID`, resolución, resolución de otra org, juego que no descifra, `ProviderAuthError` real, desconexión, reactivación y su rechazo; cada camino prueba primero que el secreto pasó por él) y `…_adapter_error_that_quotes_the_secret`; más `test_no_secret_echo.py`, `test_no_secret_in_links.py`, `test_no_secret_in_registers.py`, `test_no_secret_in_repr.py`. Además, en mi stack del E2E: `pg_dump` sin el token ni su hex y ningún log con `fake-e2e-` (§5.7) | ✔ | La suite no cubre Celery ni el comando de re-cifrado (seguimiento de T-INT-41) |
| AC-INT-08 | `test_AC_INT_08_ciphertext_at_rest.py::test_AC_INT_08_stored_set_has_no_plaintext_secret` (SQL directo) y `security/test_no_secret_leaks.py::test_AC_INT_08_no_plaintext_after_replace` (fila vieja, nueva y todas las tablas) | ✔ | — |
| AC-INT-09 | `services/test_replace_concurrency.py::test_AC_INT_09_concurrent_resolution_sees_j1_or_j2_whole`: hilos y `transaction=True`, el reemplazo queda retenido entre su `UPDATE` y el commit; un lector continuo ve solo J1 o J2 enteros; evento sin valores | ✔ | — |
| AC-INT-10 | `xt/test_integrations_routes.py::test_AC_INT_10_AC_INT_20_objects_of_another_organization_are_404` (cada ruta del módulo, ids de B en ruta, query o cuerpo → `404`, fotos de A y B iguales, sin eventos ni llamadas al proveedor); un test por ruta en `api/` (GET, PATCH, `credentials/`, `test-connection/`, ciclo de vida, `reactivate/` con juego, webhook, `provider-stores/`, capacidades) | ✔ | El listado sin B lo cubre `xt/test_routes.py` (marcas de B) y `api/test_integrations_read.py::test_AC_INT_10_get_other_org_404_and_list_excludes` |
| AC-INT-11 | Un test por acción con operator (y viewer donde aplica): `api/test_catalog.py`, `test_connection_test_api.py`, `test_create_integration_api.py`, `test_lifecycle_api.py`, `test_provider_pos_api.py`, `test_provider_stores_api.py`, `test_reactivate_disconnected_api.py`, `test_replace_credentials_api.py`, `test_update_integration.py`, `test_webhook_key_regenerate.py`; la matriz en `domain/test_permission_matrix.py` | ✔ | — |
| AC-INT-12 | `xt/test_integrations_routes.py::test_AC_INT_12_every_route_404_without_membership` (cada ruta, superusuario/staff sin membership → mismo `404 organization_not_found`, sin llamadas) y tres tests de `api/` | ✔ | `check_operator` mira solo la foto de A (seguimiento de #276) |
| AC-INT-13 | `services/test_manual_connection_test.py::test_AC_INT_13_outcomes_update_status_and_event` (parametrizado: `CONNECTED`, `AUTH_INVALID`, `UNREACHABLE`, y las cuatro excepciones de Q-425 → estado, `reason`, fecha, cuenta, evento de → a, log), `…_same_status_writes_reason_without_event`, `…_inactive_integration_is_tested`; `api/test_connection_test_api.py::test_AC_INT_13_*` (3); `domain/test_decide_manual_test.py` | ✔ | — |
| AC-INT-14 | `services/test_manual_connection_test.py::test_AC_INT_14_only_test_connection_invoked_and_no_mutation` y `api/test_connection_test_api.py::test_AC_INT_14_hanging_fake_answers_within_timeout`: solo `test_connection`, dos pruebas sin operación mutante, y el resultado `error de conexión` del guion `UNREACHABLE(timeout)`; y `api/test_connection_test_hang.py::test_AC_INT_14_real_hanging_provider_answers_within_timeout`: un socket local real que acepta y no contesta, por `EngineHttpClient` con timeouts de 0,3 s, da `error de conexión` (`connection_failed`: el handshake TLS cuenta en la fase `connect`) y mide el tiempo | ✔ | **2026-12-22 (H-2 resuelto, sobre `458bb7b`):** el test cuelga de verdad y mide que termina entre el límite `connect` y la suma de las fases más un margen. Antes era ⚠: **faltaba** que un test cuelgue de verdad: el "Fake que no responde" es un resultado guionado, no mide el tiempo. Mi sonda (§5.6) con un servidor real: sin TLS 1,90 s y mudo 1,02 s (timeouts de 1 s) → `error de conexión` dentro del límite; pero un proveedor que **gotea** el cuerpo tardó 6,03 s con los mismos timeouts (H-1). "Sin efectos en el proveedor real": SPEC-03 AC-ENG-11, por diseño |
| AC-INT-15 | `api/test_capabilities.py::test_AC_INT_15_capabilities_equal_adapter_declaration` (y cambia si cambia la declaración), `…_flag_off_keeps_the_declaration`, `…_unregistered_provider_has_none` | ✔ | Con el adaptador fuera del registry responde `[]` (lectura de Q-422 a), sin decisión del dueño) |
| AC-INT-16 | `services/test_resolve_context.py::test_AC_INT_16_other_org_context_raises_and_decrypts_nothing` (`NotFound`, nada abierto, log `not_found`) | ✔ | — |
| AC-INT-17 | `xt/test_integrations_routes.py::test_AC_INT_17_every_write_rejected_when_suspended` (cada escritura del módulo, sin efectos ni llamadas) y `…_only_the_reads_are_allowed_when_suspended`; lecturas de integraciones, Cajas, vínculos, catálogo, capacidades y listas del proveedor con la org suspendida; `services/test_resolve_context.py::test_AC_INT_17_system_task_resolves_for_suspended_org`; prueba de conexión rechazada antes de llamar al proveedor | ✔ | Prueba de conexión: supuesto a) de Q-417 (abierta) |
| AC-INT-18 | `services/test_integration_usability.py::test_AC_INT_18_*` (inactiva no utilizable; `credentials_invalid` no utilizable y el lock la rechaza; `connection_error` con cuenta confirmada sí), `services/test_cash_register_usability.py::test_AC_INT_18_*` (Caja inactiva, `Branch` inactiva, vínculo inactivo), `test_resolve_context.py::test_AC_INT_18_system_task_resolves_inactive_integration`, `test_new_charge_credential_set.py::test_AC_INT_18_credentials_invalid_still_resolves_for_existing_charge` | ✔ | SPEC-06: el selector y el lock se llaman directo; ningún cobro real todavía |
| AC-INT-19 | `services/test_create_cash_register.py::test_AC_INT_19_*`, `test_create_cash_register_activity.py::test_AC_INT_19_without_or_inactive_link_rejected`, `api/test_cash_registers_create_api.py::test_AC_INT_19_*` (`404` y `409`), constraints por SQL en `test_cash_register_constraints.py` | ✔ | — |
| AC-INT-20 | `xt/test_integrations_routes.py::test_AC_INT_10_AC_INT_20_…` (todas las rutas de vínculos y Cajas) y tests por ruta en `api/test_branch_links_*.py`, `test_cash_registers_*.py`, `test_provider_pos_api.py` (incluye listados sin B) | ✔ | — |
| AC-INT-21 | `api/test_branch_links_read.py::test_AC_INT_21_operator_and_viewer_can_read_links`, `test_cash_registers_read.py::test_AC_INT_21_viewer_can_read_cash_registers`, los `403` de crear/editar/desactivar con operator en `test_branch_links_create_api.py`, `test_branch_links_lifecycle.py`, `test_cash_registers_create_api.py`, `test_cash_registers_lifecycle.py`; owner/admin en los tests parametrizados por rol; matriz en `domain/test_permission_matrix.py` | ✔ | — |
| AC-INT-22 | `api/test_AC_INT_22_no_oauth_routes.py` (recorre el URLconf público real; el detector se prueba con 5 rutas OAuth sintéticas) | ✔ | — |
| AC-INT-23 | `test_audit_triggers.py::test_AC_INT_23_*` (cada acción del catálogo con su disparador, actor, organización, entidad, fecha UTC, metadata de §6.4, sin valores) y `xt/test_integrations_routes.py::test_AC_INT_23_every_write_route_emits_its_event` (cada escritura por HTTP emite su evento, de A, sin el token); `domain/test_audit_catalog.py` | ✔ | `OTHER_SOURCES` es una lista a mano (seguimiento de T-INT-42) |
| AC-INT-24 | `xt/test_integrations_routes.py::test_AC_INT_24_every_route_has_case` (rutas encontradas = tabla de design §6.1 = casos del registro, sin exenciones) y `…_every_action_of_the_matrix_has_its_route` | ✔ | — |
| AC-INT-25 | `api/test_lifecycle_api.py::test_AC_INT_25_*`, `services/test_lifecycle_deactivate_reactivate.py::test_AC_INT_25_*`, `services/test_disconnect.py::test_AC_INT_25_disconnect_disconnected_is_rejected`, `domain/test_lifecycle.py` (`409 invalid_transition`, sin cambios, `transition.rejected`) | ✔ | — |
| AC-INT-26 | `api/test_catalog.py::test_AC_INT_26_*` (flag apagado oculta, sin registro no aparece aunque el flag esté encendido, `enabled_provider`); alta con flag apagado → `provider_code: not_available` en `test_AC_INT_03_…` | ✔ | — |
| AC-INT-27 | `api/test_catalog.py::test_AC_INT_27_catalog_lists_fake_with_declared_fields` (owner y admin, entrada exacta con las claves de cada campo, sin valores de una integración existente) y `…_suspended_organization_still_reads_the_catalog` | ✔ | — |
| AC-INT-28 | `services/test_create_account_reservation.py::test_AC_INT_28_same_name_conflict_and_other_org_ok` (Cuenta 2, `Cuenta 1` y `  cuenta 1 ` → `409 conflict` sin llamar al proveedor, B puede, inactiva libera el nombre, reactivarla después se rechaza, carrera resuelta por el constraint); API, PATCH, reactivar, dominio y constraints | ✔ | Reactivar con el nombre ocupado responde `400 validation_error`/`taken`, no `409` (desvío aceptado en #178) |
| AC-INT-29 | `services/test_create_account_reservation.py::test_AC_INT_29_account_taken_elsewhere_rejected_without_details` (de B, de A, y de B inactiva con credenciales), `…_production_account_is_another_reservation`; `api/test_create_integration_api.py::test_AC_INT_29_conflict_body_is_constant`; índice en `test_integration_constraints.py` | ✔ | — |
| AC-INT-30 | `api/test_representation_by_role.py::test_AC_INT_30_operator_viewer_get_summary_without_management` (claves exactas del resumen, sin valores, cuenta, clave de webhooks ni la marca), `api/test_capabilities.py::test_AC_INT_30_viewer_gets_capabilities_200` | ✔ | — |
| AC-INT-31 | `services/test_create_account_reservation.py::test_AC_INT_31_create_outcomes` y `services/test_replace_credentials.py::test_AC_INT_31_replace_outcomes` (parametrizados con cada resultado y excepción); `…_field_issue_…`; `api/test_update_integration.py::test_AC_INT_31_edit_configuration_never_calls_test_connection`; `domain/test_decide_save.py` | ✔ | — |
| AC-INT-32 | `services/test_provider_session.py::test_AC_INT_32_auth_error_marks_invalid_once_without_retry` (una sola llamada, estado, evento con origen `real_operation`, sin secretos; una segunda no emite; desde la 1.0.15, `auth_invalid` en la fila, el evento y el log `connection_status_changed`, y el motivo del motor en el log `provider_auth_failure`), `…_engine_reason_goes_only_to_the_failure_log` (1.0.15: con otro motivo del motor, la fila, el evento y el log de cambio siguen en `auth_invalid`), `…_success_does_not_change_status`, `…_other_errors_do_not_change_status` | ✔ | SPEC-05/06/07 llaman a `provider_session`. Desde la 1.0.15 (#344, `T-INT-65`), el `reason` guardado y auditado es `auth_invalid`, el mismo que guarda la prueba de conexión (antes, `provider_auth_error`: H-4, resuelto). Sin migración de datos, porque no hay datos de producción: una fila de desarrollo escrita antes conserva `provider_auth_error` hasta su próxima prueba y las pantallas le muestran el mismo texto |
| AC-INT-33 | `services/test_disconnect.py::test_AC_INT_33_*` (juego borrado, inactiva, `sin verificar`, cuenta conservada, vínculos y Cajas sin cambios, evento; con cobros `pending` `409` sin cambios), `services/test_reactivate_disconnected.py::test_AC_INT_33_*`, `api/test_lifecycle_api.py::test_AC_INT_33_*` (incluido `DELETE` → `405`), `api/test_reactivate_disconnected_api.py`; E2E por HTTP (§5.7, pasos `disconnect` a `reactivate`) | ✔ | **SPEC-06:** "cobro `pending`" es un doble de `PendingChargesPort`; hoy el puerto real es `NoChargesModule` |
| AC-INT-34 | `services/test_create_branch_link.py::test_AC_INT_34_*` (alta con evento, falta un dato → error que lo nombra), `api/test_branch_links_create_api.py::test_AC_INT_34_*` (alta que leen todos, `404` de B), `api/test_branch_links_lifecycle.py::test_AC_INT_34_deactivate_link_emits_event`, `api/test_branch_links_read.py`, constraints por SQL | ✔ | — |
| AC-INT-35 | `services/test_create_cash_register.py::test_AC_INT_35_*` (8: `ensure_pos` y su referencia, importar con `list_pos` sin `ensure_pos`, referencia de otro Store, manual sin capacidad sin llamadas, crear/importar sin capacidad `409`, manual con capacidad rechazada sin llamadas, nombre limpio para el proveedor, demasiados POS), `api/test_cash_registers_create_api.py::test_AC_INT_35_*`; E2E por HTTP (§5.7, `cash-register` a `import-taken`) | ✔ | — |
| AC-INT-36 | `services/test_manual_test_accounts.py::test_AC_INT_36_*` (cuenta desconocida → `X`; tomada por B o por A → `409` constante, `error de conexión` con `account_already_connected`, `X` sin guardar), `services/test_integration_usability.py::test_AC_INT_36_unknown_account_not_usable` (selector antes y después); dominio | ✔ | SPEC-06: selector llamado directo |
| AC-INT-37 | `services/test_replace_credentials.py::test_AC_INT_37_other_account_keeps_j1` y `…_same_account_accepted`; `domain/test_decide_save.py` | ✔ | — |
| AC-INT-38 | `services/test_create_account_reservation.py::test_AC_INT_38_disconnect_frees_account_for_create` (inactiva sigue bloqueando el alta por servicio, desconectada la libera), `services/test_lifecycle_deactivate_reactivate.py`, `services/test_disconnect.py`, índice parcial | ✔ | — |
| AC-INT-39 | `services/test_create_branch_link.py::test_AC_INT_39_*` (6) y `test_create_branch_link_conflicts.py::test_AC_INT_39_too_many_stores_to_import_rejected`; `api/test_branch_links_create_api.py::test_AC_INT_39_*` | ✔ | — |
| AC-INT-40 | `services/test_cash_register_usability.py::test_AC_INT_40_link_deactivated_cash_register_stays_active_not_usable`, `services/test_create_cash_register_activity.py::test_AC_INT_40_no_new_cash_register_on_inactive_link` (todos los modos, sin llamadas), `api/test_cash_registers_read.py::test_AC_INT_40_*` | ✔ | **SPEC-06:** "los cobros `pending` de esa Caja siguen procesándose" no tiene cobros que probar; lo sostiene que `provider_session` de un cobro existente no mira "utilizable" (`test_session_new_charge.py::test_RN_INT_15_existing_charge_operation_ignores_usable`) |
| AC-INT-41 | `api/test_representation_by_role.py::test_AC_INT_41_detail_has_key_summary_does_not`, `api/test_webhook_key_regenerate.py::test_AC_INT_41_*` (nueva distinta, la búsqueda de SPEC-07 por la vieja da `None` y por la nueva la encuentra, evento sin valores, ninguna en logs con el access log mirando, operator y viewer `403`), `test_webhook_routing.py`, unicidad en constraints. En mi stack: ninguna clave en los logs (§5.7) | ✔ | **SPEC-07:** se prueba la búsqueda, no la ruta (no existe todavía) |
| AC-INT-42 | `services/test_reactivate_disconnected.py::test_AC_INT_42_*` (otra cuenta sigue desconectada sin juego y con `X`; `X` tomada por B → rechazo sin datos; `X` libre → activa, `conectada`, reservada), `api/test_reactivate_disconnected_api.py::test_AC_INT_42_*`; dominio | ✔ | — |
| AC-INT-43 | `services/test_create_branch_link_conflicts.py::test_AC_INT_43_*` (incluye dos altas concurrentes), `api/test_branch_links_create_api.py::test_AC_INT_43_second_link_is_409_conflict_without_calls`, `api/test_branch_links_lifecycle.py::test_AC_INT_43_*` (mismo vínculo y Store, evento, activo → `invalid_transition` auditado), `services/test_cash_register_usability.py::test_AC_INT_43_reactivated_link_makes_register_usable_again`, constraints | ✔ | "No se llamó al adaptador" al reactivar: lo cubre que la ruta no usa la sesión del proveedor; ningún test pone un doble (seguimiento de #193) |
| AC-INT-44 | `services/test_reencrypt.py::test_AC_INT_44_*` (10: todo a `K2`, contenido y `credentials_updated_at` iguales, un evento por org sin valores, retiro de `K1`, corridas interrumpidas, org suspendida), `commands/test_reencrypt_command.py::test_AC_INT_44_*` (`--check` informa los pendientes y no da por terminado), `services/test_resolve_context.py::test_AC_INT_44_*`, `services/test_replace_credentials.py::test_AC_INT_44_new_replace_sealed_with_active_key`, `domain/test_credential_cipher.py` | ✔ | — |
| AC-INT-45 | `services/test_integration_usability.py::test_AC_INT_45_unconfirmed_not_usable_and_lock_rejects`, `services/test_manual_test_accounts.py::test_AC_INT_45_*` (otra cuenta persiste `error de conexión` y sigue sin confirmar; la misma confirma), `test_replace_credentials.py`/`test_reactivate_disconnected.py::test_AC_INT_45_unreachable_*`, `test_session_new_charge.py::test_AC_INT_45_replace_between_lock_and_call_fails_without_calls` y `…_existing_charge_operation_still_uses_current_set` (hilos), `test_new_charge_credential_set.py::test_AC_INT_45_reactivation_between_lock_and_call_fails_without_calls` (mismo número de versión, otro `id`), `test_reactivate_concurrency.py`; API | ✔ | SPEC-06: el "cobro" es una función de prueba que toma el lock y llama a `create_charge` del Fake |
| AC-INT-46 | `services/test_create_branch_link_activity.py::test_AC_INT_46_*` (6, incluida la desactivación concurrente bajo lock), `services/test_create_cash_register_activity.py::test_AC_INT_46_*` (5), `services/test_cash_register_usability.py::test_AC_INT_46_*`, `api/test_branch_links_*`/`test_cash_registers_*::test_AC_INT_46_*` (reactivar con integración o `Branch` inactiva se acepta y no es utilizable hasta que vuelvan) | ✔ | — |
| AC-INT-47 | Dominio: `domain/test_field_data.py::test_AC_INT_47_chain_one_to_three_renames_and_derives`, `…_current_version_validates_without_steps`, `…_optional_empty_values_are_left_out`. Resolución: `services/test_field_data_reads.py::test_AC_INT_47_resolve_gives_adapter_current_shape_without_writing` (configuración y credenciales en la forma de la versión 3, secretos iguales, fila en la versión 1) y `…_reads_emit_no_audit_events`; el candidato de un reemplazo o una reactivación también (`test_field_data_reads_lifecycle.py`, caso `migrated`). Detalle como `owner`: `api/test_field_data_detail.py::test_AC_INT_47_detail_shows_current_shape_without_writing` (detalle y listado, sin escribir ni eventos). Vínculo: `services/test_branch_link_field_data.py::test_AC_INT_47_branch_link_data_read_in_current_shape` y `…_branch_link_listing_reads_no_integration_per_link` | ✔ | — |
| AC-INT-48 | `services/test_field_data_writes.py::test_AC_INT_48_create_stores_current_version_in_both_sections`, `…_patch_configuration_stores_current_version`, `…_replace_and_reactivate_store_current_version`, `…_name_only_patch_keeps_data_and_versions`; `services/test_field_data_reads.py::test_AC_INT_48_patch_equal_to_migrated_view_writes_nothing` (sin escritura ni `integration.updated`); vínculo: `services/test_branch_link_field_data.py::test_AC_INT_48_create_branch_link_stores_current_version`. La columna y su guarda: `services/test_field_schema_version.py::test_RN_INT_28_insert_without_column_gets_version_one`, `…_version_below_one_is_rejected` (integración y juego); vínculo: `services/test_branch_link_field_data.py::test_RN_INT_28_branch_link_without_column_gets_version_one`, `…_branch_link_version_below_one_is_rejected` | ✔ | — |
| AC-INT-49 | Dominio: `domain/test_field_data.py::test_AC_INT_49_step_failure_is_outdated_without_values`, `…_invalid_result_cases` (campo no declarado, ahora secreto antes y después de los pasos, obligatorio ausente, `float`), `…_validation_failure_spans_stored_to_current`, `…_newer_than_adapter`. Resolución: `services/test_field_data_reads.py::test_AC_INT_49_resolve_fails_closed_without_adapter_calls` (parametrizado: `step_raises`, `float_result`, `unknown_field`, `now_secret`, `required_secret_missing`, `newer_than_adapter`; error tipado, ninguna llamada al adaptador, fila igual, sin eventos), `…_failure_logs_error_without_values_or_field_names` (`ERROR`, `stored_version`, sin `__context__`), `…_full_patch_or_replace_recovers`, `…_patch_equal_to_stored_recovers_when_migration_fails` (1.0.11); `test_field_data_reads_lifecycle.py::test_AC_INT_49_replace_and_reactivate_test_migrated_configuration_or_fail_closed`. Detalle como `owner`: `api/test_field_data_detail.py::test_AC_INT_49_detail_falls_back_to_declared_fields` (`200`, solo lo declarado no secreto), `…_detail_checks_required_secrets_by_name`. Vínculo: `…::test_AC_INT_49_branch_link_data_falls_back_to_declared`. **Por HTTP (1.0.13, `T-INT-62`):** `api/test_field_data_conflict_integrations.py::test_AC_INT_49_test_connection_answers_field_data_outdated`, `…_replace_credentials_answers_field_data_outdated`, `…_reactivate_with_credentials_answers_field_data_outdated`, `…_provider_stores_answers_field_data_outdated`, `test_Q_457_conflict_is_not_chained`, `test_Q_457_other_errors_pass_through_unchanged`; `api/test_field_data_conflict_links.py::test_AC_INT_49_provider_pos_answers_field_data_outdated`, `…_create_branch_link_answers_field_data_outdated`, `…_create_cash_register_answers_field_data_outdated`, `test_Q_457_precedence_is_unchanged` (7 casos), `test_Q_457_operations_without_provider_context_are_unchanged`, `test_Q_457_openapi_documents_field_data_outdated`. **Pantallas (`T-INT-63`):** `lib/connection-messages.test.ts` (`test_AC_INT_49_connection_test_shows_field_data_outdated_text`), `lib/integration-action-errors.test.ts` (`test_AC_INT_49_credentials_refusal_field_data_outdated_clears_and_only_closes_%s`, `test_Q_457_field_data_outdated_is_not_uncertain`, `test_Q_457_text_names_no_field`), `lib/branch-link-errors.test.ts` (`test_AC_INT_49_branch_link_create_and_store_lookup_show_field_data_outdated_text`), `lib/cash-register-errors.test.ts` (`test_AC_INT_49_cash_register_create_and_pos_lookup_show_field_data_outdated_text`) | ✔ | Desde la 1.0.13 (#313), las siete operaciones que arman el contexto con datos que no se pueden migrar responden `409 field_data_outdated` con el texto fijo, sin valores ni nombres de campos, sin escribir ni llamar al adaptador (antes, `500 internal_error`: H-16, resuelto). Huecos H-17 y H-26 a H-29 cerrados el 2026-12-24 (Carril O, solo tests): `api/test_field_data_detail.py::test_AC_INT_49_detail_hides_a_public_field_that_became_secret`, `api/test_field_data_conflict_integrations.py::test_AC_INT_49_only_public_fields_outdated_answer_field_data_outdated`, `api/test_field_data_conflict_access.py` (`test_AC_INT_21_role_goes_before_field_data_outdated`, `test_AC_INT_16_other_organization_gets_404_not_field_data_outdated`, `test_RNF_INT_08_throttle_goes_before_field_data_outdated`), el campo y el código en `test_Q_457_precedence_is_unchanged` y el caso `field_data_outdated` de `CredentialsDialog.test.tsx` (§8) |
| AC-INT-50 | Servicio: `services/test_migrate_field_data.py::test_AC_INT_50_migrates_every_section_of_a_and_b` (A con una conectada y una desconectada, B suspendida), `…_secrets_key_and_dates_unchanged`, `…_one_event_per_organization_and_provider_without_values`, `…_second_run_changes_nothing`, `…_failed_row_is_skipped_counted_and_logged`, `…_row_already_current_under_lock_is_skipped`, `…_audit_failure_is_logged_and_raised`, `…_concurrent_patch_keeps_the_patch`. Comando: `commands/test_migrate_field_data_command.py::test_AC_INT_50_check_reports_remaining_and_fails`, `…_check_passes_when_done`, `…_check_counts_invalid_data_at_current_version`, `…_check_counts_newer_than_adapter`, `…_exit_code_nonzero_on_failed_row`, `…_dry_run_writes_nothing`, `…_dry_run_exits_1_on_failing_sections`, `…_operator_outside_allowlist_is_rejected`, `…_run_and_dry_run_without_operator_exit_2`, `…_interrupted_run_says_it_can_be_resumed`. Vínculo: `services/test_migrate_branch_link_data.py::test_AC_INT_50_command_migrates_branch_link_data`, `…_branch_link_is_locked_and_skipped_when_current`, `…_failed_branch_link_is_counted_and_logged`, `…_check_counts_branch_link_sections` | ✔ | — |
| AC-INT-51 | **Por HTTP (`T-INT-64`):** `api/test_provider_not_registered_integrations.py::test_AC_INT_51_test_connection_answers_provider_not_registered`, `…_replace_credentials_…`, `…_reactivate_with_credentials_…`, `…_edit_configuration_…`, `…_provider_stores_…` (cada uno: `409` `application/problem+json` con código, título y texto fijos, sin `reason` ni `errors`; fila, juego y estado iguales; sin eventos, sin abrir el juego y sin llamar al adaptador; un solo log `ERROR` `integrations.provider_not_registered` con `integration_id`, `provider_code` y `operation`; ningún `context_resolved`), `test_AC_INT_51_operations_without_adapter_still_work` (detalle `200` con `provider_available` en `false`, renombrar, desactivar, reactivar una inactiva, desconectar y regenerar la clave de avisos), `test_Q_422_conflict_is_not_chained` (los ocho servicios y el selector, también a mitad de un manejo de error); `api/test_provider_not_registered_links.py::test_AC_INT_51_provider_pos_answers_provider_not_registered`, `…_create_branch_link_…` (cuatro modos), `…_create_cash_register_…` (tres modos), `test_Q_422_lists_look_the_adapter_up_first`, `test_Q_422_precedence_is_unchanged` (8 casos, uno por operación), `test_Q_422_openapi_documents_provider_not_registered` (las ocho rutas), `test_Q_422_context_resolved_logs_error`, `test_RNF_INT_01_provider_not_registered_leaks_no_value`. **Pantallas (`T-INT-66`):** `lib/connection-messages.test.ts` (`test_AC_INT_51_connection_test_shows_provider_not_registered_text`), `lib/integration-action-errors.test.ts` (`test_AC_INT_51_credentials_refusal_provider_not_registered_clears_and_only_closes_%s`, `test_Q_422_provider_not_registered_is_not_uncertain`, `test_Q_422_text_names_no_provider`), `lib/branch-link-errors.test.ts` (`test_AC_INT_51_branch_link_create_and_store_lookup_show_provider_not_registered_text`), `lib/cash-register-errors.test.ts` (`test_AC_INT_51_cash_register_create_and_pos_lookup_show_provider_not_registered_text`), `lib/edit-integration-errors.test.ts` (`test_AC_INT_51_edit_refusal_provider_not_registered_only_closes`) y el caso `provider_not_registered` de `CredentialsDialog.test.tsx` | ✔ | Desde la 1.0.15 (#343), las ocho operaciones que buscan el adaptador responden `409 provider_not_registered` (antes, `500 internal_error`: H-3, resuelto). Con el flag apagado el adaptador sigue registrado y estas operaciones funcionan (Q-422 a)); que la integración no sea utilizable para cobros nuevos no cambió (RN-INT-26). Las rutas de cobros y de avisos (SPEC-06 y SPEC-07) siguen recibiendo `ProviderNotRegistered` del motor por `provider_session` |

## 2. Ejecución (2026-12-21, sobre `779f494`)

Worktree en `log/2026-12-21-verify-04` sobre `origin/main` = `779f494`. Las corridas son mías salvo donde dice CI.

| Qué | Comando | Resultado |
|---|---|---|
| Backend completo | `pytest --create-db -q -p no:cacheprovider --junitxml … --cov=apps --cov-report=json:…` (imagen `centro-pagos-backend:dev`, `config.settings.test`, Postgres y Redis de prueba) | **6124 passed**, 0 failed, 0 error, 0 skipped, 1396,6 s. De ellos 2771 en `tests/integrations` + `tests/cross_tenant`, y 865 con `AC_INT` en el nombre. Con todo el repo montado, los dos tests que leen `.github/` también pasaron |
| Frontend | `corepack pnpm test --shard=1/2 --maxWorkers=4` y `--shard=2/2` | 52 + 52 archivos, **501 + 710 = 1211 tests**, todos verdes |
| Tipos y lint frontend | `corepack pnpm typecheck` · `corepack pnpm lint` | sin errores · 0 advertencias |
| Scripts | `pytest -c scripts/pytest.ini scripts/tests` | 956 passed, **1 failed** (`test_AC_PLT_26_pip_audit_is_isolated_from_planted_modules`, ruta con "ó" en este Windows, conocido), 22 deselected. `test_e2e_integrations.py`: 20 passed |
| Lint Python | `ruff check .` · `ruff format --check .` | sin hallazgos · 782 archivos formateados (ruff 0.17.3 del host; el pin es 0.17.6) |
| Migraciones | contra una base propia y descartable: `makemigrations --check --dry-run` · `lint_migrations` · `check_migrations_roundtrip --allow-data-loss` | `No changes detected` · 11 migraciones sin problemas · `Round trip passed for 3 app(s): identity, integrations, tenancy` |
| Contrato | `manage.py export_openapi` sobre una copia del árbol + `diff` contra `specs/_contracts/openapi.yaml` | idéntico (versión 0.36.0) |
| System checks | `manage.py check` | sin problemas |
| E2E por HTTP | `scripts/e2e_integrations.py` contra un stack descartable propio (§5.7), dos veces | `e2e passed`, código 0 las dos (17 pasos) |
| Sonda de timeouts | test temporal fuera del repo (§5.6) | 3 casos; ver §5.6 |
| Estado | `python scripts/check_spec_state.py` (al final, con `tasks.md` actualizado) | `OK: sin drift`; 04: 55 tareas (55 ✅) |

**Cobertura** (de mi corrida, `--cov=apps`; el gate de CI mide `apps/**` y `config/**`, así que los números no son los
del job `coverage`): `apps/**` 98,97 % de líneas y 95,20 % de ramas; gate `integrations-engine`
(`engine/**` + `providers/fake/**`) 98,63 % / 97,88 % (umbral 90/90); el resto de `apps/integrations/**` 99,09 % /
95,60 %. No hay gate propio para la gestión de integraciones: rige el de `backend` (85/85). Los archivos más bajos:
`integrations_reencrypt_credentials.py` 90,2 %, `selectors/catalog.py` 92,6 %, `api/throttling.py` 92,9 %.

**De CI (no lo corrí yo):** el pipeline completo de #286 en verde sobre su head, según el merge del coordinador.

### 2.1 Pasada de la serie Q-452 (2026-12-23, sobre `f50064c`)

Worktree en la rama `spec/04-verify-q452`, que sale de `main` = `f50064c` (#309), sin cambios de código ni de tests.
Imagen `centro-pagos-backend:dev` con el worktree entero montado en `/repo` (`-w /repo/backend`, `config.settings.test`),
contra PostgreSQL y Redis descartables propios. La misma corrida verifica AC-ENG-37 de SPEC-03.

| Qué | Comando | Resultado |
|---|---|---|
| Backend completo | `pytest --create-db -q --tb=short -p no:cacheprovider --cov=apps --cov=config --cov-branch --cov-report=json:coverage/backend.json` | **6345 passed**, 0 failed, 0 error, 0 skipped, 1283,6 s (221 más que en `779f494`) |
| Gates de cobertura | `python scripts/check_coverage.py --config <TOML con los gates backend e integrations-engine> --root .` sobre ese reporte | `backend` (`apps/**` + `config/**`): **98,99 % de líneas (13185/13319) y 95,64 % de ramas (2150/2248)**, umbral 85/85. `integrations-engine`: **98,65 % (1830/1855) y 98,11 % (416/424)**, umbral 90/90. `2 gate(s) passed` |
| Cobertura de la serie (mismo reporte) | por archivo | `services/check_field_data.py`, `services/migrate_branch_link_data.py`, `management/commands/integrations_migrate_field_data.py`, `api/representation.py`, `api/serializers/branch_links.py`, `selectors/branch_links.py` y `services/branch_links.py`: todas las líneas y ramas. `services/migrate_field_data.py` 95 % (sin cubrir 203-206, la corrida cortada a mitad de los vínculos, y 318-321, el evento de una corrida cortada cuando la auditoría también falla: H-24; cubiertas desde el 2026-12-24 por `test_AC_INT_50_run_cut_among_links_*`, §8); `domain/field_data.py` 96 % (sin cubrir 123: H-25); `services/resolve_context.py` 97 % (158-160, proveedor fuera del registry, H-3); `services/update_integration.py` 98 % (174). El resto de `apps/integrations/**` (sin motor ni Fake): 99,15 % / 96,08 % |
| CI de `main` | run `ci` 51438672375 sobre `f50064c` | **success**: `lint`, `file-size`, `secrets`, `deps-audit`, `typecheck`, `architecture`, `tests`, `coverage`, `migrations` y `build` |
| Migraciones 0005 y 0006 | job `migrations` de CI (`makemigrations --check`, `lint_migrations` y la ida y vuelta) | En verde sobre el head de #305 (`3e67b0b`), de #309 (`9463016`) y sobre `f50064c`. No las repetí localmente: no tengo una base descartable con credenciales propias fuera de la de los tests |
| Sonda HTTP (temporal, borrada) | un test fuera de la suite con el adaptador de prueba en la versión 3 y la configuración guardada en la versión 4 (`newer_than_adapter`), como `admin` | `POST …/test-connection/`, `PUT …/credentials/` y `GET …/provider-stores/`: los tres **`500` `internal_error`**; la fila sigue en la versión 4 y el juego en la versión 1; logs `field_data_outdated` y `context_resolved` en `ERROR`; ni la respuesta ni los logs llevan valores ni nombres de campos (H-16) |
| Estado | `python scripts/check_spec_state.py` (con T-INT-61 en ✅) | `03-integrations-engine: 38 tareas (38 ✅); 37 AC (37 con test que nombra el AC …)`, `04-integration-management: 61 tareas (61 ✅); 57 AC (57 con test que nombra el AC …)` (57 = los 50 de 04 más 7 referencias cruzadas, H-12); `OK: sin drift.` |
| Frontend | — | No se repitió: la serie no toca el frontend (H-11 se resolvió en el backend) |

### 2.2 Cierre de H-16 (2026-12-24, `main` en `e138021`)

Sin corridas propias: los números son los que reportaron los PR y su CI (`gh`).

| Qué | Fuente | Resultado |
|---|---|---|
| Backend completo | descripción de #313 (`T-INT-62`) | **6366 passed** (21 más que en `f50064c`); 7 mutaciones, todas muertas; ruff, format y mypy limpios |
| Frontend completo | descripción de #314 (`T-INT-63`) | `pnpm test`: **1224 passed** (13 más que en `779f494`) |
| CI del head de #313 | `b6edc46`, run `ci` 51592183488 | **success** en `lint`, `file-size`, `secrets`, `deps-audit`, `typecheck`, `architecture`, `tests`, `coverage`, `migrations` y `build`; `zona-roja` en verde |
| CI del head de #314 | `d96e2ca`, run `ci` 51597066237 | **success** en los mismos jobs; `zona-roja` en verde |
| CI de `main` | run `ci` 51595444452 sobre `e264d59` (#313) | **success** |
| CI de `main` sobre `e138021` | run `ci` 51599344139 | **success** en `lint`, `file-size`, `secrets`, `deps-audit`, `typecheck`, `architecture`, `tests`, `coverage`, `migrations` y `build` |
| Contrato | #313 | `API_VERSION` 0.36.0 → 0.37.0; `openapi.yaml` y `api.d.ts` regenerados (en `api.d.ts` solo cambian descripciones) |
| Cobertura | — | No la tomé: los PR no reportan porcentajes y no corrí la suite. El job `coverage` de CI pasó en los dos heads |
| Estado | `python scripts/check_spec_state.py` (con T-INT-63 en ✅) | `04-integration-management: 63 tareas (63 ✅); 57 AC (57 con test que nombra el AC …)`; `OK: sin drift.` |

### 2.3 Cierre de H-3 y H-4 (2026-12-27, `main` en `45961c9`)

Corridas propias en worktrees limpios de `main`, con la imagen `centro-pagos-backend:dev` y una base de datos
descartable para el backend. El backend, los tipos y el contrato corrieron sobre `4ef39ab`, cuyos `backend/`,
`specs/_contracts/` y `.github/` son los mismos árboles de git que en `45961c9` (#345 solo toca `frontend/` y
`tasks.md`); el frontend, sobre `45961c9`. Lo demás sale de los PR y su CI (`gh`).

| Qué | Fuente | Resultado |
|---|---|---|
| Backend completo | corrida propia sobre `4ef39ab` (`pytest -q`; `backend/` igual que en `45961c9`) | **6416 passed** |
| Tipos del backend | corrida propia sobre `4ef39ab` | `mypy . ../scripts`: sin errores (792 archivos) |
| Frontend completo | corrida propia sobre `45961c9` | `pnpm test`: **1272 passed**; `typecheck`, `lint`, el formato y `build` en verde |
| Contrato | `export_openapi` sobre `4ef39ab` | Sin diferencias con `specs/_contracts/openapi.yaml`; `API_VERSION` 0.38.0 (#343: 0.37.0 → 0.38.0; en `api.d.ts` solo cambian descripciones de los `409`) |
| CI del head de #343 | `dd72dc5`, run `ci` 52176776954 | **success** en `lint`, `file-size`, `secrets`, `deps-audit`, `typecheck`, `architecture`, `tests`, `coverage`, `migrations` y `build`; `zona-roja` en verde |
| CI del head de #344 | `e8ce0ea`, run `ci` 52178914810 | **success** en los mismos jobs; `zona-roja` en verde |
| CI del head de #345 | `84bd3ea`, run `ci` 52181777607 | **success** en los mismos jobs; `zona-roja` en verde. El primer push (`bfe90a6`, run `ci` 52181221829) falló en `file-size`: `CredentialsDialog.test.tsx` llegó a 404 líneas (C-14); lo corrigió el segundo commit (§4, punto 7) |
| CI de `main` sobre `45961c9` | run `ci` 52183321900 | **success** en `lint`, `file-size`, `secrets`, `deps-audit`, `typecheck`, `architecture`, `tests`, `coverage`, `migrations` y `build` |
| Cobertura | — | No la tomé: el job `coverage` de CI pasó en los tres heads y en `main` |
| Estado | `python scripts/check_spec_state.py` (con T-INT-66 en ✅) | `04-integration-management: 66 tareas (66 ✅); 58 AC (58 con test que nombra el AC, 0 sin test con su ID, 0 en baseline)`; `OK: sin drift.` |

## 3. RF, RN y RNF sin AC propio

| Requisito | Qué lo cubre | Estado |
|---|---|---|
| RF-INT-01 | AC-INT-26/27; UI: `SchemaFields.test.tsx` (11), `schema-to-zod.test.ts`, `CreateIntegrationDialog.test.tsx` (`test_RF_INT_01_steps_show_only_what_the_provider_declares`) | ✔ |
| RF-INT-02 | AC-INT-01..05, 28, 29, 31; UI: `CreateIntegrationDialog.test.tsx` (30), `CreateIntegrationSecrets.test.tsx`, `create-integration-form.test.ts`, `create-integration-refusal.test.ts` | ✔ |
| RF-INT-03 | AC-INT-06, 30, 41; UI: `IntegrationsScreen.test.tsx`, `IntegrationDetailScreen.test.tsx`, `IntegrationStatusCards.test.tsx` (Inicio, Q-445) | ✔ |
| RF-INT-04 | AC-INT-09, 31, 37; el formulario parte de los datos migrados (1.0.10): AC-INT-47 (detalle) y AC-INT-48 (`PATCH` igual a la vista); `api/test_update_integration.py`; UI: `EditIntegrationDialog*.test.tsx`, `edit-integration-*.test.ts`, `useEditIntegration.test.ts`, `CredentialsDialog*.test.tsx` | ✔ (edición simultánea: H-7) |
| RF-INT-05 | AC-INT-13/14; throttle `6/min` en `api/test_connection_test_api.py` (`RNF_INT_08`); UI: `ConnectionTestButton.test.tsx` (17) y `ConnectionTestButton.result.test.tsx` (20, H-31) | ✔ (tiempo: H-1, resuelto) |
| RF-INT-06 | AC-INT-25, 33, 42; UI: `IntegrationLifecycleDialogs.test.tsx`, `useIntegrationLifecycle.test.tsx` | ✔ |
| RF-INT-07, 08 | AC-INT-15, 30 · AC-INT-04, 16, 17, 18, 44 | ✔ |
| RF-INT-09, 10 | AC-INT-19, 34, 35, 39, 40, 43, 46; UI: `BranchDetailScreen`, `BranchLinksPanel`, `BranchLinkDialog`, `CashRegistersTable`, `CashRegisterDialog*` y sus `lib/*-errors.test.ts` | ✔ |
| RF-INT-11 | AC-INT-18, 36, 40, 45 | ✔ (consumidor: SPEC-06) |
| RF-INT-12, 13 | AC-INT-23 · AC-INT-32 | ✔ |
| RF-INT-14 | AC-INT-41; `api/test_webhook_key_no_store.py` (Q-449 a)); UI: `WebhookKeyPanel.test.tsx` | ✔ |
| RF-INT-15 | AC-INT-44 | ✔ |
| RF-INT-16 | AC-INT-50 (comando, `--check`, `--dry-run`, operador) | ✔ |
| RN-INT-28 | AC-INT-47 a AC-INT-50, más `test_RN_INT_28_*` (7 funciones, contadas con `grep` sobre `025d13c`: columna por defecto y guarda de la versión en integración y juego (`test_field_schema_version.py`, 2) y en el vínculo (`test_branch_link_field_data.py`, 2); el paso no ve secretos y `declared_only` (`domain/test_field_data.py`, 2); el contexto lleva solo los secretos que el esquema actual declara (`test_field_data_reads.py`, 1). Las guardas están parametrizadas, así que los casos ejecutados son más) | ✔ (por HTTP: H-16) |
| RN-INT-01..27 | Cada una tiene AC (ver la columna RN de cada AC en la spec) y además tests con su ID en backend (de 1 a 27 tests por regla) y en frontend. RN-INT-16: AC-INT-22. RN-INT-04 (Q-443 a)): `security/test_no_secret_echo.py`. RN-INT-26 (1.0.15, Q-422 a)): también AC-INT-51 | ✔ |
| RNF-INT-01 | AC-INT-07/08 y `test_RNF_INT_01_search_finds_a_secret_in_any_form` (la búsqueda misma se prueba) | ✔ |
| RNF-INT-02 | AC-INT-44; 23 tests `RNF_INT_02` (llavero, checks `E001`/`E002`, cifrado) | ✔ |
| RNF-INT-03 | AC-INT-23; `integration.field_data_migrated` (1.0.10): AC-INT-50 | ✔ |
| RNF-INT-04 | Logs: `integrations.connection_test` y `context_resolved` con duración, sin secretos (AC-INT-01, 13, 16); `integrations.provider_not_registered` en `ERROR` (1.0.15, AC-INT-51). **Métrica por estado:** no hay backend de métricas; el punto es el log `connection_status_changed` (design §3.10) | ✔ con límite (sin métricas en SPEC-00) |
| RNF-INT-05 | AC-INT-24 | ✔ |
| RNF-INT-06 | Constraints por SQL (`test_*_constraints.py`) y la ida y vuelta de §2 | ✔ |
| RNF-INT-07 | AC-INT-26; sin el adaptador registrado, AC-INT-51 (1.0.15, Q-422 a)) | ✔ |
| RNF-INT-08 | AC-INT-14, la sonda de §5.6 y, desde el 2026-12-23, el tope total del motor (SPEC-03 AC-ENG-35 y AC-ENG-36) | ✔ (H-1 resuelto, §5.6) |
| RNF-INT-09 | El contrato exportado es idéntico al versionado (§2); los tests de esquema de la plataforma corren en la suite | ✔ |
| RNF-INT-10 | Modelo: solo `account_id` y lo que el esquema declara; ninguna PII de pagador (no hay cobros) | ✔ |
| Spec §14 (UI) | Las 13 tareas de UI (`T-INT-43..51`, 55) con sus tests de componentes: estados de carga, vacío, error con "Reintentar", sin permiso, suspendida, resultado de la prueba y cuenta ya conectada. **Ninguna se vio en un navegador real ni con lector de pantalla**: lo cubre §6 | ✔ en tests · manual pendiente |

## 4. Tareas contra el diseño (lo esencial)

Las 55 tareas están ✅ con `reviewer` APROBADO sobre su head (según `tasks.md`). Desvíos relevantes, todos aceptados en su
momento y anotados en "Seguimientos técnicos" de `tasks.md`:

1. **Archivos fuera de la ficha** (consecuencia directa) en casi todas las tareas de API y de UI: `apps/common/api/schema.py`
   (`API_VERSION`, hoy 0.38.0), `problems.py`, `tests/cross_tenant/conftest.py` (el Fake registrado para toda la suite),
   y en frontend `lib/`, `hooks/` y `scripts/smoke_pages.py`. Varios diffs pasan de ~300 líneas (T-INT-45, 49, 50, 55).
2. **Archivos partidos por C-14:** `services/create_branch_link.py`, `services/create_cash_register.py`,
   `services/provider_resources.py`, `api/integration_lifecycle.py`. Quedan en el tope: `test_session_new_charge.py` y
   `test_replace_credentials.py` (400), `test_cash_registers_lifecycle.py` (399).
3. **Versión del juego en una reactivación:** nace con `version=1` (design no lo decía); se cerró comparando también el
   `id` del juego en el reemplazo, la prueba, `report_provider_auth_error` y `NewChargeLock` (T-INT-34 y T-INT-53, Q-439 a)).
4. **`provider_session`** lee la versión antes de resolver (T-INT-27), cerrado en T-INT-36 con `read_stored`.
5. **Diseño atrasado respecto del código** (sin Historial todavía): reglas de UI inferidas de T-INT-43..55 para §3.9;
   logs `reencrypt_audit_failed`, `platform_operator_refused`, `branch_link_not_saved`, `cash_register_not_saved` para
   §3.10; `os_user` y `changed_fields` para §6.4; `allowed_actions` para §6.5; razones de `CashRegisterNotUsable` para §3.7;
   órdenes de error de §4.6/§6.2. Ver H-5.
6. **Serie Q-452 (`T-INT-56..61`, design §12, 1.0.10 y 1.0.11):** las seis con `reviewer` APROBADO sobre su head (#303
   sobre `fbc86f8`, #305 sobre `3e67b0b`, #307 sobre `5d02d87`, #306 sobre `3bf939a`, #308 sobre `3efd362`, #309 sobre
   `9463016`; #307 y #308 tuvieron antes un RECHAZADO). #307 llevó además design 1.0.11 (una configuración que no se puede
   migrar cuenta como cambio en el `PATCH`). `migrate_field_data.py` quedó en 376 líneas tras sacar los vínculos a
   `migrate_branch_link_data.py` (seguimiento de #306); `test_migrate_field_data.py`, en 399 (H-21). Seguimientos de #303 y
   #305 cerrados en `T-INT-58`: `assert` → `if`/`raise`, `stored_version` en el log, opcionales vacíos fuera de la
   comparación, `changed_fields` sin `field_schema_version` y el candidato del reemplazo y la reactivación con la
   configuración migrada. El de #301 (§9 de la spec sin la versión del vínculo) se cerró en esta verificación (1.0.12).
7. **Serie 1.0.15 (`T-INT-64..66`, Q-422 a) y H-4):** las tres con `reviewer` APROBADO sobre su head (#343 sobre
   `dd72dc5`, después de un primer APROBADO sobre `c73792e` cuyas dos notas aplicó ese commit; #344 sobre `e8ce0ea`;
   #345 sobre `84bd3ea`). Fuera de la ficha, por consecuencia directa y declarado en el PR: el caso
   `provider_not_registered` de `CredentialsDialog.test.tsx` en #345; con él el archivo llegó a 404 líneas y `file-size`
   falló (C-14), así que un segundo commit suma un ayudante `refused` que deja cada caso del `it.each` en una línea (396
   líneas, mismos nombres y mismas comprobaciones). #343 suma unas 176 líneas de producción y 560 de tests, como #313.
   Ninguna crea migraciones.

## 5. Pruebas transversales

1. **Aislamiento por organización:** ✔. `tests/cross_tenant` recorre cada ruta del módulo (25, igual a design §6.1)
   con objetos de B (`404`, fotos iguales, sin eventos, sin llamadas al proveedor), superusuario sin membership (`404`) y
   suspendida (rechazo de toda escritura). FK compuestas probadas por SQL directo. La unicidad de cuenta cruza
   organizaciones por diseño (índice) y los rechazos no revelan dónde (AC-INT-29, 36, 42).
2. **Secretos:** ✔. Suite de T-INT-41 (12 caminos + errores que citan el secreto + `500` inesperado) y, en mi stack,
   `pg_dump` y logs sin el token ni las claves de webhooks. `Cache-Control: no-store` en `/api/integrations/…` (T-INT-54).
3. **Idempotencia, duplicados y concurrencia:** ✔. Dos altas con el mismo nombre (constraint), dos vínculos concurrentes,
   reemplazo frente a resolución, reemplazo y reactivación frente al lock de cobro nuevo, desactivación concurrente bajo
   lock, `ensure_store`/`ensure_pos` "crear si no existe" (reintento tras reactivar reusa el Store). El E2E corre dos veces
   seguidas sobre el mismo stack sin chocar.
4. **Orden de eventos:** ✔. `test_AC_INT_33_reactivate_same_account_active` fija `integration.reactivated` antes de
   `connection_status_changed`; un resultado de un juego viejo se descarta (RN-INT-10, `id` + versión).
5. **Permisos por rol:** ✔. Matriz literal (`domain/test_permission_matrix.py`), `403` por ruta con operator/viewer, y
   en UI `allowed_actions` decide (Q-447 a)).
6. **Sonda de timeouts (mía, fuera del repo, borrada):** un adaptador de prueba que hereda del Fake y hace su
   `test_connection` con `EngineHttpClient` (timeouts de 1 s en cada fase) contra un socket local, por
   `POST …/test-connection/`. Sin TLS: 1,90 s, `error de conexión`/`connection_failed`. TLS que no responde: 1,02 s,
   `timeout`. Servidor que manda un byte cada 0,5 s: **6,03 s**, `conectada`. Conclusión: el límite es por fase (httpx), no
   total (H-1).
   **Después de SPEC-03 1.0.9 (2026-12-23, sobre `ce2cf1f`; H-1 resuelto):** misma sonda, temporal y borrada, sobre
   `api/test_connection_test_hang.py` (`http_timeouts` con fases de 0,3 s, `read` de 0,6 s y `operation` de 1,5 s). Proveedor
   que gotea (un byte cada 0,1 s, por debajo de `read`), tres veces: **1,52 s** cada vez, `200` con `connection_error`/
   `timeout` (antes, 6,03 s y `conectada`): lo corta el tope total. Socket que no contesta: el pedido al proveedor dura
   0,31 a 0,35 s (`connection_failed` en la fase `connect`, antes que el tope) y la respuesta HTTP entera 0,33 s (1,28 s la
   primera, que calienta el proceso). `test_AC_INT_14_real_hanging_provider_answers_within_timeout` sigue en verde: 1,28 s
   de `call` (`--durations`).
7. **E2E por HTTP (AC-INT-01, 33, 35):** ✔. Stack descartable propio (`name: hub-ver04`, imágenes `runtime` de
   `779f494`, `config.settings.dev`, `FEATURE_INTEGRATIONS_PROVIDER_FAKE=true`, `GUNICORN_CMD_ARGS="--workers 1 --threads
   8"`, puertos propios, llavero y claves JWT generados para la corrida; el log confirmó `Using worker: gthread` y un
   `Booting worker`). Comando: `python scripts/e2e_integrations.py --operator ops@example.test --frontend-url
   http://localhost:3011 --provider-url http://127.0.0.1:8011 --manage "docker compose -f <archivo> exec -T backend python
   manage.py"`. Salida, las dos veces: `e2e ok [org]`, `[owner]`, `[admin]`, `[catalog]`, `[create]`, `[list]`,
   `[test-connection]`, `[branch]`, `[link]`, `[cash-register]`, `[provider-pos]`, `[import-taken]`, `[disconnect]`,
   `[kept]`, `[no-delete]`, `[reactivate-empty]`, `[reactivate]`, `e2e passed`, código 0. Bajado con `down -v`.
8. **Auditoría:** ✔ (AC-INT-23).
9. **Migraciones ida y vuelta:** ✔ (§2).
10. **Contrato OpenAPI contra rutas:** ✔. Export idéntico; AC-INT-24 compara las rutas reales con design §6.1. Dos
    descripciones del contrato son inexactas (H-9).
11. **Gate de cobertura:** no hay uno propio de 04; el de `backend` y el de `integrations-engine` se cumplen con margen (§2).
12. **Serie Q-452 (2026-12-23, sobre `f50064c`):**
    - *Aislamiento:* las lecturas y el `PATCH` siguen por los selectores y servicios con `TenantContext` (`tests/cross_tenant`
      en verde con las rutas de siempre: la serie no suma rutas). El comando cruza organizaciones a propósito (operador de
      plataforma, como el de recifrado) y emite un evento **por organización y por proveedor**
      (`test_AC_INT_50_one_event_per_organization_and_provider_without_values`, con A y B). ✔
    - *Idempotencia y duplicados:* una segunda corrida no escribe ni emite (`…_second_run_changes_nothing`); una fila ya al
      día bajo el lock se saltea (`…_row_already_current_under_lock_is_skipped`, también para vínculos); el `PATCH` igual a
      la vista migrada no escribe (AC-INT-48). ✔
    - *Concurrencia y orden:* el `PATCH` que llega mientras corre el comando se conserva
      (`test_AC_INT_50_concurrent_patch_keeps_the_patch`, por hilos); el vínculo, con `monkeypatch` (H-24); una corrida
      cortada emite el evento de lo que ya se hizo y avisa que se puede retomar (`…_interrupted_run_says_it_can_be_resumed`).
      Un lock que vence en una fila corta toda la corrida (H-22). ✔ con H-22 y H-24
    - *Permisos por rol:* el comando exige un operador de `PLATFORM_OPERATOR_EMAILS` (`…_operator_outside_allowlist_is_rejected`,
      `…_without_operator_exit_2`); `--check` corre sin `--operator` (como el de recifrado); el detalle lo lee el `owner` y el
      `PATCH` lo hace el `admin` (permisos de siempre). ✔
    - *Secretos:* el paso no recibe secretos (`test_RN_INT_28_step_never_sees_secret_values`); el error, el log y el evento,
      sin valores ni nombres de campos; la sonda HTTP tampoco los muestra. ✔
    - *Migraciones:* 0005 y 0006 reversibles, ida y vuelta en el job `migrations` de CI (§2.1). ✔ (de CI)
    - *Sonda HTTP:* §2.1. Con una configuración que no se puede migrar, prueba de conexión, reemplazo de credenciales y
      búsqueda de Stores respondían `500`, sin llamar al adaptador ni escribir (H-16). Desde #313 (1.0.13) las siete
      operaciones responden `409 field_data_outdated`; lo fijan los tests por HTTP de AC-INT-49 (§1), no una sonda (H-16,
      resuelto).

## 6. Validación funcional manual (la hace el dueño)

**Pendiente.** Ningún paso de esta sección se ejecutó en esta verificación (tampoco 38 a 40, sumados el 2026-12-23). Lo único que corrí por HTTP es el E2E de §5.7. **2026-12-24:** Claude hizo una pre-pasada en un navegador real (§6.1); no reemplaza esta validación.

**Requisitos.** El stack de desarrollo con el proveedor `fake` encendido, como dice `infra/README.md` de `main` (PR #280,
`1270974`), sección **"El proveedor `fake` y el E2E de integraciones"**: el override fuera del repo con
`FEATURE_INTEGRATIONS_PROVIDER_FAKE: "true"` y `GUNICORN_CMD_ARGS: "--workers 1 --threads 8"`, y las variables del login
con el proveedor OIDC falso ("E2E del login") y de tenancy (`PLATFORM_OPERATOR_EMAILS`, `FRONTEND_BASE_URL`). Confirmar en
`logs backend` `Using worker: gthread` y un solo `Booting worker`.

**Datos del `fake` que hacen falta.** El token es `fake-` + 4 a 64 letras, números o guiones; la cuenta sale del token
(mismo token = misma cuenta). Un token que empieza con `fake-auth-invalid` es rechazado; uno que empieza con
`fake-unreachable` simula un proveedor caído. Reiniciar `backend` borra los Stores y puntos de venta del `fake`: después de
un reinicio, seguir con una integración y un token nuevos. Configuración: "Texto del resumen" (hasta 22), "Máximo de ítems"
(1 a 100), "Monto sugerido" (0 a 100, 2 decimales). Vínculo: "Ubicación" obligatoria.

**Preparación.** `tenancy_create_org` para "Empresa A" (owner `owner-a@…`) y "Empresa B" (owner `owner-b@…`), entrar
con cada link. Desde Colaboradores de A, invitar a un `admin`, un `operator` y un `viewer` y entrar con cada uno.

| # | Paso (como owner de A salvo que diga otro rol) | Resultado esperado |
|---|---|---|
| 1 | Inicio | Sección "Integraciones" con "Todavía no conectaste ningún proveedor" |
| 2 | Configuración | La tarjeta "Integraciones" (Módulo 04) y "Sucursales y cajas" (Módulos 02 y 04) |
| 3 | Configuración → Integraciones | Filtro "Todas / Activas / Inactivas / Desconectadas", botón "Conectar proveedor" y el vacío con "Conectar" |
| 4 | "Conectar proveedor" → "Proveedor de prueba" → "Siguiente" | "Paso 2 de 3: nombre y ambiente"; sin nombre ni ambiente no avanza y lo dice bajo cada campo |
| 5 | Nombre "Cuenta 1", ambiente "Pruebas" → "Siguiente" | "Paso 3 de 3": "Token de acceso" (tipo contraseña, vacío), "Clave de avisos" y los tres de configuración |
| 6 | Token `mal` → conectar | Error de formato bajo el campo, sin llamar al proveedor |
| 7 | Token `fake-auth-invalid-1` → conectar | "El proveedor rechazó las credenciales…"; no se guarda; el diálogo sigue abierto con lo cargado |
| 8 | Token `fake-prueba-1`, "Monto sugerido" `12,5` → conectar | El decimal con coma se rechaza con aviso; con `12.50` conecta: aviso de conectada, la tarjeta "Cuenta 1" queda "Activa" y "Conectada" con fecha de verificación |
| 9 | Repetir el alta con nombre `  cuenta 1 ` y otro token | Conflicto de nombre, nada nuevo en la lista |
| 10 | Alta "Caída" con token `fake-unreachable-1` | Se guarda con "Error de conexión" y aviso "Integración guardada sin poder probar la conexión" con enlace al detalle |
| 11 | En B (owner de B), alta con token `fake-prueba-1` | "Esa cuenta ya está conectada en el Hub…", sin decir de qué empresa; no se guarda |
| 12 | Detalle de "Cuenta 1" (clic en el nombre) | Proveedor y ambiente, campos no secretos y "Cuenta del proveedor" completos; los secretos como "Configurado · actualizado el …", nunca el valor; "Identificador de webhooks" con "Copiar" y "Regenerar" |
| 13 | "Probar conexión" | "La conexión funciona: el proveedor aceptó las credenciales."; la fecha de verificación cambia. Siete pulsaciones seguidas: la séptima dice cuántos segundos esperar (límite 6/min) |
| 14 | "Copiar" | "Identificador copiado."; el portapapeles tiene el identificador (sin URL, Q-448 a)) |
| 15 | "Regenerar" → confirmar "Regenerar identificador" | La confirmación avisa que el actual deja de funcionar; después, uno distinto y "Identificador regenerado. Actualizá con él la URL de notificaciones…" |
| 16 | "Editar": nombre "Cuenta principal", "Texto del resumen" `Kiosco` → guardar | "Cambios guardados."; el ambiente no se ofrece ("El ambiente no se puede cambiar…"); no corre ninguna prueba (la fecha de verificación no cambia) |
| 17 | "Editar" sin tocar nada | "No hay cambios para guardar." |
| 18 | "Reemplazar credenciales" con token `fake-otra-1` | "Las credenciales son de otra cuenta…"; siguen las anteriores y "Conectada" |
| 19 | "Reemplazar credenciales" con `fake-unreachable-2` | Se guarda con "Error de conexión" y "La cuenta está sin confirmar: no admite cobros nuevos…"; "Probar conexión" no la confirma |
| 20 | "Reemplazar credenciales" con `fake-prueba-1` | "Credenciales reemplazadas. La prueba de conexión salió bien."; vuelve "Conectada" sin el aviso de cuenta sin confirmar |
| 21 | "Desactivar" → confirmar | "Integración desactivada."; chip "Inactiva"; sigue en Inicio y en el filtro "Inactivas" |
| 22 | "Reactivar" → confirmar | "Integración reactivada."; "Activa" |
| 23 | "Desconectar" → confirmar | "Integración desconectada: se borraron sus credenciales."; chip "Desconectada"; credenciales "Sin credenciales…"; la cuenta se conserva; desaparece de Inicio (Q-445 a)) y aparece en "Desconectadas" |
| 24 | "Reactivar con credenciales nuevas" con `fake-otra-2`, después con `fake-prueba-1` | Con otra cuenta sigue desconectada; con la misma, "Integración reactivada. La prueba de conexión salió bien." |
| 25 | Configuración → Sucursales y cajas: crear "Centro", clic en su nombre | Detalle de la sucursal con "Integraciones vinculadas" y "Esta sucursal no está vinculada con ninguna integración" |
| 26 | "Vincular integración": elegir "Cuenta principal", modo "Crear un local nuevo en el proveedor", sin "Ubicación" → "Vincular"; después con "Ubicación" `Calle 1` | Sin ubicación, error bajo el campo; con ella, "Integración vinculada con la sucursal." y la tarjeta del vínculo con "Creado desde el Hub". Como el `fake` gestiona puntos de venta, la referencia a mano no se acepta (Q-438 a)) |
| 27 | En el vínculo, "Crear caja": "Caja 1", "Crear un punto de venta nuevo en el proveedor" | "Caja creada."; la caja "Habilitada", "Creada desde el Hub" |
| 28 | "Crear caja": "Caja 2", "Importar un punto de venta que ya existe en el proveedor" → "Buscar puntos de venta" → elegir el de "Caja 1" | Conflicto: el punto de venta ya está en otra caja; no se crea |
| 29 | Editar "Caja 1" → "Caja uno"; desactivar y reactivar | "Caja actualizada.", "Caja desactivada.", "Caja reactivada."; el texto aclara que el nombre cambia solo en el Hub |
| 30 | "Desactivar vínculo" → confirmar; después "Reactivar vínculo" | La caja no se muestra mientras el vínculo está inactivo; al reactivar vuelve "Habilitada" con el mismo local ("El vínculo vuelve a estar activo, con el mismo local del proveedor.") |
| 31 | Crear sucursal "Sur", vincular con modo "Importar un local que ya existe" → "Buscar locales" → el de "Centro" | Conflicto: el local ya está en otro vínculo; no se crea |
| 32 | Desactivar "Cuenta principal" y abrir "Centro" | "Crear caja" deshabilitado con "La integración no está activa…"; la caja "No habilitada…". Reactivarla después |
| 33 | Como **admin**: repetir 13, 16 y 27 | Igual que el owner |
| 34 | Como **operator** y como **viewer**: Configuración, `/configuracion/integraciones` escrita a mano, Inicio, detalle de "Centro" | Sin la tarjeta "Integraciones"; la URL directa dice "No tenés permiso para ver esta sección"; Inicio muestra las tarjetas con estado y capacidades sin acciones; la sucursal se lee sin "Vincular integración" ni "Crear caja"; los datos del vínculo con el nombre técnico del campo |
| 35 | Suspender A (`tenancy_set_org_status --status suspended`) y entrar como owner | Aviso de suspendida; la lista y el detalle se leen; no hay "Conectar proveedor", ni acciones del detalle, ni "Regenerar", ni "Vincular"/"Crear caja". Reactivar A al terminar |
| 36 | Con un lector de pantalla (NVDA o Narrador): pasos 4 a 8, 12 y 27 | Cada paso anuncia su título; los errores quedan ligados a su campo; ningún secreto se lee en voz alta |
| 37 | En las herramientas del navegador, con el diálogo de credenciales abierto y el token escrito | El valor no está en ningún atributo del DOM (`outerHTML`), ni en la URL ni en `sessionStorage` |
| 38 | **Comando (operador de plataforma), con el `fake` (versión 1, sin pasos):** `DC exec -T backend python manage.py integrations_migrate_field_data --check` | Una línea `fake: version=1 outdated_sections=0 failing_sections=0 newer_sections=0 unregistered_integrations=0` y `Every stored section is in the current version and valid.`; código 0 |
| 39 | El mismo comando con `--dry-run` sin `--operator`; después con `--dry-run --operator otro@example.test` (fuera de `PLATFORM_OPERATOR_EMAILS`) | Los dos terminan con código 2 sin escribir; el segundo deja `integrations.platform_operator_refused` en el log |
| 40 | Con `--operator <su email de PLATFORM_OPERATOR_EMAILS>`, sin `--dry-run` | Una línea `fake: to_version=1 migrated_sections=0 … failed_sections=0 …` (el `fake` aparece porque tiene datos guardados de los pasos anteriores); código 0; en la auditoría de A no aparece `integration.field_data_migrated` (no migró nada). Las integraciones y los vínculos de los pasos anteriores se ven igual |

### 6.1 Pre-pasada en navegador (Claude, 2026-12-24; no reemplaza la validación del dueño)

**Cómo.** Edge sin interfaz (headless) manejado con Playwright 1.66.1, sobre el stack descartable de `infra/README.md`
(proveedor `fake`, un solo worker `gthread`, login con el proveedor OIDC falso) con `main` en `ae5f2d2`. Con empresas
propias ("Prepase A" y "Prepase B"; admin, operator y viewer invitados desde Colaboradores) y tokens `fake-pre-…`,
distintos de los de la tabla, para no gastar los datos de la pasada del dueño. Cada paso se comprobó por los textos de la
pantalla, las llamadas a la API con su código y, donde hacía falta, una captura.

**Resultado: 39 de 40 pasos dan lo esperado (1 a 35 y 37 a 40).** El 36 necesita un lector de pantalla real. La pasada
del dueño sigue pendiente entera (los 40 pasos). Notas por paso:

| Paso | Nota |
|---|---|
| 6, 8 | El formato del token y el decimal con coma se rechazan sin llamar a la API |
| 9, 11, 18, 24, 28, 31 | `409` con el texto esperado; no se guarda nada |
| 12 | La primera visita en el stack de desarrollo tarda (Next compila la ruta); con la página cargada, credenciales y configuración se ven como dice la tabla |
| 13 | Seis pruebas `200` y la séptima `429` con "Esperá 49 segundos…" |
| 14 | Portapapeles leído con la API del navegador: igual al identificador, sin URL |
| 15, 20 | H-31: el resultado anterior de "Probar conexión" sigue a la vista junto al nuevo. **Corregido el 2026-12-25** (H-31 y H-32, §8): repetidos en Edge sin interfaz antes y después del cambio, el resultado viejo ya no queda junto a "Credenciales reemplazadas…" (20) ni después de regenerar el identificador (15), el aviso del `429` se va al vencer la espera y el aviso de credenciales se va cuando termina una prueba |
| 36 (aproximación) | Los errores quedan ligados a su campo (`aria-invalid` y `aria-describedby` con el texto del error), el foco va al campo inválido al enviar, los diálogos tienen nombre accesible, el token y la "Clave de avisos" son `type=password`. axe-core 4.14.0 (WCAG 2.1 A y AA): 0 violaciones en el diálogo de alta; en la lista, el detalle y la sucursal, dos tipos que son de SPEC-00 (abajo) |
| 37 | Además de DOM, URL y `sessionStorage`, tampoco en `localStorage`; lo mismo con la "Clave de avisos" |
| 38 a 40 | Salidas y códigos como la tabla; el 39 deja `integrations.platform_operator_refused`; el 40 no emite `integration.field_data_migrated` (sí el log operativo `integrations.field_data_migrated_batch`) |

**Fuera de 04 (SPEC-00, para el dueño):** el color `warning` de `frontend/src/lib/design-tokens.ts` (`#b26a00`) da 4,24:1
con texto blanco (chip "Error de conexión") y 3,92:1 en los botones `outlined` sobre el fondo `#f5f6f7` ("Desactivar",
"Desconectar", "Regenerar"); WCAG AA pide 4,5:1 (axe-core los informa truncados: 4,23 y 3,91) y `context/07` no fija un mínimo. La navegación principal
(`frontend/src/components/shell/NavMenu.tsx`) es un `<ul>` con `<a>` como hijos directos (axe `list`). `/favicon.ico` da 404 en cada página.
**Decisión del dueño (2026-12-24):** se corrige solo el color `warning`; la lista de `NavMenu` y el `favicon` quedan como
observaciones. **Corregido el 2026-12-25** (Carril O, #328 `819b9f7`, worklog `2026-12-25-warning-contrast`):
`warning.main` pasa a `#a26000` (4,99:1 con texto blanco y 4,61:1 sobre `#f5f6f7`), con un test de contraste para todos
los colores de estado en `lib/theme.test.ts`. En el navegador, axe-core sin violaciones de contraste en la lista de
integraciones y en dos detalles (antes, 1, 3 y 4).
**Hover (no bloqueante del `reviewer` de #328):** MUI 9.6.0 pinta el fondo de los botones `outlined` y `text` en hover
con su `main` al 4 % (`palette.action.hoverOpacity`, que el tema no cambia). Sobre `#f5f6f7`, el texto `warning`
quedaba en 4,39:1 con el puntero encima (antes de #328, 3,73) y `success` en el límite (4,4997:1 con la mezcla en 8
bits). **Decisión del dueño (2026-12-25):** 4,5:1 vale también en hover y queda como regla en `context/07 §1`.
**Corregido el 2026-12-25** (Carril O, #330 `50acc7c`, worklog `2026-12-25-hover-contrast`): `warning.main` pasa a
`#9f5e00` y `success.main` a `#2e7c32` (mismo tono, apenas más oscuros; 4,53:1 y 4,56:1 en hover), y el test de
contraste de `lib/theme.test.ts` también mide el fondo de hover.

## 7. Revisión de código (reviewer)

Cada PR de las 55 tareas tuvo veredicto APROBADO sobre su head (según `tasks.md`). **Revisión transversal del diff completo
del módulo** (`reviewer`, en el PR #289, sobre el código de `779f494`): **cumple, sin bloqueantes.** Aislamiento por
organización en servicios y rutas (las dos excepciones son de diseño: el comando de recifrado y la búsqueda por clave de
webhooks, ya en §8.1); secretos fuera de reprs, logs, respuestas y caché del frontend; permisos solo por `allowed_actions`;
auditoría de cada escritura; locks en cada carrera identificada; sin `float` en dinero ni ramas por proveedor fuera de
`providers/`. Muestreó 10 AC de la matriz (02, 09, 16, 22, 29, 36, 41, 43, 44 y 46) y confirmó que sus tests prueban lo
que dice la fila. Su primer veredicto fue RECHAZADO solo porque `deps-audit` fallaba en `main` por `parse5`
(GHSA-wp8c-jm64-5g84), ajeno al módulo; lo corrigió el PR #290. Hallazgo nuevo, no bloqueante: `lookupErrorText`
(`lib/branch-link-errors.ts`) y `posLookupErrorText` (`lib/cash-register-errors.ts`) son casi la misma función; unificarlas
por Carril O (H-14, resuelto el 2026-12-24).

**Serie Q-452:** cada tarea se revisó en su PR sobre el diff completo (§4, punto 6); `T-ENG-37` y `T-ENG-38` en SPEC-03. La
revisión transversal de #289 no cubre `T-INT-56..63`. Sus no bloqueantes abiertos son H-19 y H-21 a H-24 (de H-24 quedan la carrera con
hilos y la consulta diferida; H-17, H-18, H-20 y los tests de H-24 se cerraron el 2026-12-24); H-25 es de esta
verificación y se cerró el 2026-12-24. `T-INT-62` (#313) y `T-INT-63` (#314) tuvieron veredicto APROBADO sobre su head; sus no bloqueantes abiertos
eran H-26 a H-29, cerrados el 2026-12-24 (Carril O, solo tests, §8). Los no bloqueantes editoriales de #312 (orden del alta de Caja en §12.4, logs del reemplazo y la
reactivación, ubicación de `LOOKUP_CONFLICT`, qué ven las listas antes de `T-INT-63` en §12.9, pie con el texto confirmado
y listas de secciones de la 1.0.13) los aplicó #313; los de #314 sobre `design.md` los aplica este cierre (H-30).

**Serie 1.0.15 (Q-422 a) y H-4):** `T-INT-64` (#343), `T-INT-65` (#344) y `T-INT-66` (#345) se revisaron en su PR sobre
el diff completo, con veredicto APROBADO sobre su head (§4, punto 7). Los no bloqueantes editoriales de #342 (§3.6 en
las listas de cambios de la 1.0.15, §6.2 y los valores de `operation` del log de §3.10) los aplicó #343; los de su
primera revisión (un caso de precedencia por operación y la cláusula del historial), su segundo commit. #344 tuvo
veredicto APROBADO sin hallazgos. En #345, el `reviewer` tenía preparado un RECHAZADO sobre `bfe90a6` (`file-size` en
rojo) que no llegó a publicar porque el head cambió, y aprobó `84bd3ea` con una nota no bloqueante: el ayudante
`refused` comparte nombre con una constante local de otro test del mismo archivo (H-33, resuelto el 2026-12-27).

## 8. Hallazgos

Ninguno bloquea `Verified` por sí solo; el dueño decide cuáles quiere antes.

| # | Sev. | Hallazgo | Dónde | Sugerencia |
|---|---|---|---|---|
| H-1 | Media | RNF-INT-08 "nunca queda esperando sin límite" no se cumplía ante un proveedor que gotea: los timeouts eran por fase (httpx). Con 1 s por fase, la prueba tardó 6,03 s (§5.6); con los 5 s + 15 s de MP podía pasar los 30 s por defecto de gunicorn, que no estaba fijado (seguimiento de T-INT-29) | `engine/http/client.py`, `config/gunicorn.conf.py` | **Resuelto** (2026-12-23) por SPEC-03 1.0.9 (`design.md §3.13`, ADR-0014; Q-334 a): 30 s / 15 s / 45 s): #297 `6012ad6` (`T-ENG-34`: `HttpTimeouts.operation`, `MAX_OPERATION_TIME` = 30 s, alcance por operación), #298 `d08e68d` (`T-ENG-36`: gunicorn `timeout = 45`, atado por test a 30 s + 15 s) y #299 `ce2cf1f` (`T-ENG-35`: deadline total en el cliente del motor, `asyncio.timeout` sobre todo el pedido). Evidencia: AC-ENG-35 y AC-ENG-36 ✔ en `specs/03-integrations-engine/verification.md` (§1, §2.3, §3.25). Medido el 2026-12-23 (§5.6): la sonda del proveedor que gotea, repetida por `POST …/test-connection/` con tope de 1,5 s, termina en 1,52 s con `connection_error`/`timeout` (antes, 6,03 s y `conectada`) |
| H-2 | Baja | AC-INT-14 (⚠): ningún test cuelga de verdad; el "Fake que no responde" es un resultado guionado | `api/test_connection_test_api.py` | Un test con un transporte real que no responde (como la sonda de §5.6) que mida el tiempo. Resuelto (2026-12-22): `api/test_connection_test_hang.py::test_AC_INT_14_real_hanging_provider_answers_within_timeout` |
| H-3 | Media | Con el proveedor fuera del registry (Q-422, abierta), reemplazar, probar, `reactivate/` y editar `configuration` dan `500`; Q-422 a) pide error tipado y alerta. El log de `resolve_context` sale en `warning` | `services/resolve_context.py`, `api/` | Decidir Q-422 antes de SPEC-05 y mapear `ProviderNotRegistered` · Decidido por el dueño el 2026-12-26: Q-422 a), `409 provider_not_registered` en las ocho operaciones que buscan el adaptador (spec 1.0.15, AC-INT-51). **Resuelto** (2026-12-27): #342 `e17755a` (diseño 1.0.15), #343 `146818b` (`T-INT-64`: `selectors/catalog.py::registered_adapter` busca el adaptador donde antes lo buscaba cada servicio, así que los errores previos siguen ganando; sin él, `409` con texto fijo, nada escrito ni descifrado, ninguna llamada al proveedor y un log `ERROR` `integrations.provider_not_registered`; `context_resolved` también sale en `ERROR`; `API_VERSION` 0.38.0) y #345 `45961c9` (`T-INT-66`: el texto en las pantallas, final, que solo deja cerrar). Evidencia: AC-INT-51 (§1, §2.3) |
| H-4 | Baja | `connection_reason` de `credentials_invalid` depende del origen: `auth_invalid` (prueba) y `provider_auth_error` (operación real) | `services/auth_failure.py` | Unificar y fijarlo en design §4.7/§6.4 · Decidido por el dueño el 2026-12-26: siempre `auth_invalid` (spec 1.0.15, AC-INT-32). **Resuelto** (2026-12-27): #344 `4ef39ab` (`T-INT-65`: `services/auth_failure.py` guarda y audita `auth_invalid`, y el motivo del motor queda solo en el log `provider_auth_failure`). Sin migración de datos (no hay datos de producción); las pantallas muestran el mismo texto para un `provider_auth_error` anterior. Evidencia: AC-INT-32 (§1, §2.3) |
| H-5 | Media (proceso) | `design.md` atrasado respecto del código: reglas de UI de §3.9, logs de §3.10, `os_user`/`changed_fields` de §6.4, `allowed_actions` de §6.5, razones de `CashRegisterNotUsable` de §3.7, órdenes de error de §4.6/§6.2 y la precisión de `no-store` de §6.1 | `design.md` | Un PR de documentos con entrada en el Historial, antes de `Verified`. Resuelto en 1.0.8 (2026-12-22) |
| H-6 | Baja | Huecos de tests anotados en revisiones: `regenerate_webhook_key` sin test de servicio con org suspendida (#276); el aviso del panel solo ante incierto (#282); el modo del mensaje de éxito (#283); dos intentos inciertos de Caja (#285); `--operator` ausente → código 2 (T-INT-15); chequeos del E2E que se pueden borrar sin que falle un test (#278); `401`/`403` en `test_webhook_key_no_store.py` (#279) | tests | Una tarea de tests (Carril O). Backend cubierto (2026-12-22, `context/worklog/2026-12-22-integrations-missing-tests-backend.md`): #276 con `services/test_webhook_key_service.py::test_AC_INT_17_regenerate_service_refuses_suspended_organization`; T-INT-15 con `commands/test_reencrypt_command.py::test_RF_INT_15_run_and_dry_run_without_operator_exit_2`; #279 con `test_Q_449_unauthenticated_401_is_no_store` y `test_Q_449_forbidden_403_is_no_store` en `api/test_webhook_key_no_store.py`; #278 ya lo había cerrado #280 (`scripts/tests/test_e2e_integrations.py`, 53 tests; `context/worklog/2026-12-19-fake-provider-dev.md`) |
| H-7 | Baja | Edición simultánea sin control de versión: queda la ventana entre la relectura y el `PATCH` (T-INT-55) | contrato | Seguimiento del contrato (`ETag` o versión) |
| H-8 | Baja | `409 conflict` sin `reason` para distinguir nombre ocupado de referencia ya usada (Caja y vínculo); la UI muestra un texto con los dos casos | `errors.py`, contrato | `reason` en el `409` |
| H-9 | Baja | Descripciones del contrato: `is_usable` dice "Si admite cobros nuevos" (no mira credenciales inválidas, cuenta sin confirmar ni proveedor) y regenerar dice "pegar la URL nueva" (Q-448 a)) | `openapi.yaml` | Corregir en el próximo cambio del contrato |
| H-10 | Media (otro módulo) | `POST`/`PATCH /api/branches/` de SPEC-02 da `500` con U+0000 o un sustituto suelto en `name` | `tenancy/services/branches.py:93` | Tarea en 02 · **Resuelto** (2026-12-28, Carril O, #349 `945c895`, worklog `2026-12-27-h10-branch-unstorable-text`): `services/branches.py` da `invalid` ("Tiene que ser un texto.") a un `name`, `code` o `address` que PostgreSQL no puede guardar, como a un valor que no es un texto, y no escribe nada; lo cubren `test_RF_TEN_06_create_refuses_a_text_postgres_cannot_store` y `test_RF_TEN_06_patch_refuses_a_text_postgres_cannot_store` (12 casos, que daban `500` antes del cambio). Un sustituto suelto en el nombre de un campo sigue dando `500`, por otra causa (el `400` lo repite y la respuesta no se puede escribir): hallazgo 8 de `specs/02-tenancy-rbac/verification.md §7` |
| H-11 | Baja | Q-452 (decidida a) el 2026-12-22): el detalle muestra el valor de un dato guardado que el esquema ya no declara, con su nombre técnico | `IntegrationDetailSections.tsx` (`rowsOf`) | Decidir con Q-452, antes de SPEC-05 · Q-452 decidida a) (2026-12-22); el cambio de pantalla, si hace falta, sale del diseño de la migración. · **Diseñado en 04 1.0.10** (`design.md §12.3` y §12.9): el backend manda solo datos migrados o, si la migración falla, los campos que el esquema actual declara no secretos; sin cambio de pantalla ni de contrato. Tareas `T-INT-56..58` (OK del dueño el 2026-12-23). · **Resuelto** (2026-12-23) por la serie Q-452 (ADR-0015, design §12): #303 (`T-INT-57`, `domain/field_data.py`), #305 (`T-INT-56`, migración 0005), #307 (`T-INT-58`: la resolución, el detalle y el `PATCH` leen migrado y, si falla, el detalle muestra solo lo que el esquema actual declara no secreto), #306 y #308 (`T-INT-59`/`T-INT-60`, comando) y #309 (`T-INT-61`, datos del vínculo, migración 0006). Evidencia: AC-INT-47 a AC-INT-50 ✔ (§1, §2.1); `test_AC_INT_49_detail_falls_back_to_declared_fields` fija que el nombre técnico de un campo que ya no se declara no llega a la pantalla |
| H-12 | Baja (herramienta) | `check_spec_state.py` cuenta 52 AC en 04: suma las referencias cruzadas (`AC-CHG-18`, `AC-ENG-03`, `AC-ENG-11`, `AC-TEN-03`, `AC-TEN-12`, `AC-TEN-37`) | `scripts/spec_state.py` (`AC_RE`) | Contar solo el prefijo del módulo (Carril O) |
| H-13 | Info | Ninguna pantalla se vio en un navegador real ni con un lector de pantalla | UI | §6 · Parcial (2026-12-24): Claude recorrió los 40 pasos en Edge sin interfaz (§6.1); siguen la pasada del dueño y el lector de pantalla |
| H-14 | Baja | `lookupErrorText` y `posLookupErrorText` casi iguales (revisión transversal, §7) | `lib/branch-link-errors.ts`, `lib/cash-register-errors.ts` | Unificarlas (Carril O) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-lookup-error-text`, sin cambiar textos): una sola `lookupErrorText(error, texts)` en `lib/branch-link-errors.ts` con el tipo `LookupTexts` (lo único que difiere: textos de lista, proveedor sin respuesta, sin permiso, modo no admitido, integración inactiva y tabla de `reason`); la de Cajas pasa `POS_LOOKUP_TEXTS` (`lib/cash-register-errors.ts`), que conserva el texto común de `too_many_resources`. Antes del cambio se sumaron los casos que faltaban (`reason` desconocido o ausente en las dos, `too_many_resources` en vínculos, `pos_store_mismatch` en Cajas) en `lib/branch-link-errors.test.ts` y `lib/cash-register-errors.test.ts`, que pasan igual antes y después; una mutación de la función compartida y otra de `POS_LOOKUP_TEXTS` hacen fallar los tests |
| H-15 | Baja | `design.md §4.4` dice que `POST …/test-connection/` responde también `account_unconfirmed`; el código (`ConnectionTestResultSerializer`) y el contrato no lo incluyen, y ningún RF ni AC lo pide. Quedó sin tocar en 1.0.8 | `design.md §4.4`, `api/integration_actions.py` | Quitarlo de §4.4 en la próxima edición del diseño, o sumarlo al contrato si la UI lo necesita (decide el dueño) · Resuelto en 1.0.9 (2026-12-22): se quitó de §4.4 (decisión del dueño). |
| H-16 | Media | `FieldDataOutdated` no tiene respuesta en el contrato: toda operación que resuelve el contexto de una integración cuya configuración (o cuyos datos no secretos) no se pueden migrar responde `500 internal_error`. Falla cerrado, como pide AC-INT-49 (sin llamar al adaptador, sin escribir, sin valores), pero el usuario no sabe que tiene que editar la configuración. Medido en la sonda de §2.1 con la prueba de conexión, el reemplazo de credenciales y la búsqueda de Stores; por lectura de código, también la reactivación con juego nuevo, crear un vínculo con Store y crear una Caja (revisión de #307) | `services/resolve_context.py:172,250`, `apps/common/api/exceptions.py`; ninguna respuesta del contrato lo traduce (`api/representation.py:157` y `api/serializers/branch_links.py:98` lo capturan solo para el respaldo del detalle, AC-INT-49) | RN-INT-28, AC-INT-49, RNF-INT-09 | Una `Q-xxx` (cambia el contrato): un `409` con `reason` ("editá la configuración primero") y su texto en la UI, antes de SPEC-05, que es cuando un adaptador real puede subir de versión · **Decidido (Q-457 a), dueño, 2026-12-24); se cierra con T-INT-62/63.** `409 field_data_outdated` (código propio, sin `reason`) con un texto fijo que pide editar la configuración; spec 1.0.13 (AC-INT-49), `design.md §12.4` "Respuesta por HTTP". El diseño suma una séptima operación a las seis de este hallazgo: `GET …/provider-pos/`. **Resuelto** (2026-12-24): #312 `ff48fba` (diseño 1.0.13), #313 `e264d59` (`T-INT-62`: `409 field_data_outdated` en las siete operaciones, cuerpo fijo, `API_VERSION` 0.37.0) y #314 `e138021` (`T-INT-63`: texto en las pantallas, variante con «Editar» confirmada por el dueño). Evidencia: AC-INT-49 ✔ con los tests por HTTP y de pantallas (§1, §2.2). |
| H-17 | Baja | Falta un test por HTTP del detalle cuando un campo público pasa a secreto y la migración falla (hoy el caso `now_secret` está en dominio y en la resolución, no en `GET`) (revisión de #307) | `tests/integrations/api/test_field_data_detail.py` | Sumar el caso a ese archivo (Carril O, tests) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-test-gaps`, solo tests): `test_AC_INT_49_detail_hides_a_public_field_that_became_secret` (`api/test_field_data_detail.py`): `GET` del detalle y del listado con `api_token` guardado como público responde `200`, `public_fields` vacío (solo lo que la versión 3 declara no secreto), sin el valor en la respuesta ni en los logs, un log `read_detail`/`credentials`/`invalid_result` y la fila sin escribir. Falla si el respaldo devuelve lo guardado en vez de `declared_only` |
| H-18 | Baja | `--check` no envuelve las excepciones del servicio: una falla de base sale con el traceback completo, a diferencia de la corrida, que solo nombra el tipo (C-06) (revisión de #308) | `management/commands/integrations_migrate_field_data.py:129` | Envolverla como en `handle` (`CommandError` con el tipo y código 1) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-command-refactors`): `report_check` envuelve `check_field_data` como la corrida: `CommandError` que nombra solo el tipo, código 1 y `from None`. `test_AC_INT_50_check_names_only_the_type_of_a_failure` (`commands/test_migrate_field_data_command.py`) hace fallar el servicio con un texto que no debe salir y falla si se quita el envoltorio |
| H-19 | Info | Primer `.iterator()` de `apps/` (cursores del lado del servidor): con un pooler en modo transacción (PgBouncer) hace falta `DISABLE_SERVER_SIDE_CURSORS` (revisión de #308) | `services/check_field_data.py:119,124,131` | Tenerlo en cuenta si se agrega un pooler (hosting, Q-065) |
| H-20 | Baja | `positive_int` se importa desde el módulo de otro comando (`integrations_reencrypt_credentials`) (revisión de #308) | `management/commands/integrations_migrate_field_data.py:41` | Moverlo a un módulo común de los comandos (Carril O) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-command-refactors`): `positive_int` vive en `apps/integrations/management/arguments.py` (fuera de `commands/`, así Django no lo lista como comando) y los dos comandos lo importan de ahí; sin cambio de comportamiento (siguen en verde los tests de los dos comandos; el que rechaza un `--batch-size` inválido es el del comando de migración, que ejercita `positive_int` entero) |
| H-21 | Baja (C-14) | `test_migrate_field_data.py` está en 399 líneas, en el tope (revisión de #308) | `tests/integrations/services/test_migrate_field_data.py` | Partirlo antes de sumarle un caso |
| H-22 | Baja | Un lock que vence (`bounded_lock_wait`) en una sola fila corta toda la corrida del comando; lo ya migrado queda y el comando dice que se puede retomar, pero una fila bloqueada mucho tiempo frena todo (revisión de #306) | `services/migrate_field_data.py:251`, `services/migrate_branch_link_data.py:106` | Contar la fila como pendiente y seguir; `--check` la mostraría |
| H-23 | Baja (doc) | `rows` en `integrations.field_data_audit_failed` y `field_data_migrated_batch` cuenta secciones, no filas (revisión de #306) | `design.md §3.10` | Aclararlo en la próxima edición del diseño (con Historial) |
| H-24 | Baja | Huecos de tests de `T-INT-61`: lectura de un vínculo cuyo proveedor salió del registry (cubierta por líneas, sin un test que la afirme); la corrida cortada a mitad de los vínculos (líneas 203-206, sin cubrir) y el evento de una corrida cortada cuando la auditoría también falla (318-321, sin cubrir); la carrera del vínculo se prueba con `monkeypatch`, no con hilos (basta mientras `data` del vínculo no se edite, design §12.7); desactivar y reactivar un vínculo hace una consulta diferida más (revisión de #309) | `api/serializers/branch_links.py:93`, `services/migrate_field_data.py:203-206,318-321`, `services/branch_links.py:86` | Tests propios (Carril O); el de hilos, si se agrega la edición de `data` del vínculo · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-test-gaps`, solo tests): `test_AC_INT_47_branch_link_of_unregistered_provider_is_read_as_stored` (`services/test_branch_link_field_data.py`: el vínculo se devuelve como está guardado, sin log ni escritura); `test_AC_INT_50_run_cut_among_links_audits_what_it_committed` (`services/test_migrate_branch_link_data.py`: la corrida se corta en el segundo vínculo, audita el primero con `count=1` y relanza; la corrida siguiente migra solo el que faltaba) y `test_AC_INT_50_run_cut_among_links_keeps_the_error_if_its_event_fails` (la auditoría también falla: sale el `KeyboardInterrupt`, no el error del sink, con un log `field_data_audit_failed` de `rows=1`). **Siguen abiertos:** el test de la carrera con hilos (solo hace falta si se agrega la edición de `data` del vínculo, design §12.7) y la consulta diferida de más al desactivar o reactivar un vínculo (no es un hueco de tests) |
| H-25 | Info | `domain/field_data.py:123` ("el resultado trae un campo que ahora es secreto") no se ejecuta en toda la suite: `validate_section` ya rechaza todo nombre que el esquema no declara no secreto, así que el caso "ahora es secreto" de AC-INT-49 sale por ahí, con el mismo `invalid_result` (lo prueban `test_AC_INT_49_invalid_result_cases` y el caso `now_secret` de la resolución). Como nunca se ejecuta, ningún test depende de ella (coverage de esta verificación, §2.1) | `apps/integrations/domain/field_data.py:121-123` | Ninguna urgente; si se toca el archivo, quitar la rama o dejarla documentada como defensa · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-command-refactors`, solo comentario): la rama se deja a propósito (chequeo de credenciales, zona roja), con un comentario que dice que es defensa en profundidad y por qué hoy no se alcanza, y `# pragma: no cover` como el de `domain/field_validation.py` |
| H-26 | Baja | El caso `register_without_store` de `test_Q_457_precedence_is_unchanged` solo afirma `400 validation_error`; no comprueba que el error sea del campo `mode` con `not_available`, así que un `400` de otro campo también pasaría (revisión de #313) | `tests/integrations/api/test_field_data_conflict_links.py:189,197` | Afirmar el campo y el código (Carril O, tests) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-test-gaps`, solo tests): `test_Q_457_precedence_is_unchanged` (`api/test_field_data_conflict_links.py`) afirma, para `register_without_store`, que los errores son exactamente `{"mode": "not_available"}` (`FIELD_ERRORS`). Falla si el servicio pone el error en otro campo |
| H-27 | Baja | La precedencia del `409 field_data_outdated` no tiene casos `403` (rol), `404` (otra organización) ni `429` (throttle). Van antes por construcción, pero falta un test cross-tenant con una integración desactualizada que dé `404` y no `409` (que el `409` no revele que existe) (revisión de #313) | `tests/integrations/api/test_field_data_conflict_links.py:178` | Sumar esos casos (Carril O, tests; C-02, AC-INT-16) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-test-gaps`, solo tests): `api/test_field_data_conflict_access.py` (archivo nuevo): `test_AC_INT_21_role_goes_before_field_data_outdated` (`operator` y `viewer`: `403 forbidden` en las siete operaciones), `test_AC_INT_16_other_organization_gets_404_not_field_data_outdated` (las siete operaciones sobre filas desactualizadas de A pedidas desde B: `404 not_found` con el mismo cuerpo, salvo `request_id`, que para ids que no existen) y `test_RNF_INT_08_throttle_goes_before_field_data_outdated` (prueba de conexión y búsqueda de Stores con `1/min`: `409` y después `429 throttled` con `Retry-After`). En ningún rechazo hay log `field_data_outdated`, descifrado ni llamada al adaptador |
| H-28 | Baja | Por HTTP solo se prueba la configuración no migrable; el caso de la segunda frase del texto (solo los `public_fields` del juego no se pueden migrar, con la configuración sana) no tiene test por HTTP. Comparte la traducción, así que el riesgo es bajo (revisión de #313) | `tests/integrations/api/test_field_data_conflict_integrations.py:127` | Un test por HTTP de ese caso (Carril O, tests) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-test-gaps`, solo tests): `test_AC_INT_49_only_public_fields_outdated_answer_field_data_outdated` (`api/test_field_data_conflict_integrations.py`): configuración en la versión actual y el juego en una versión más nueva que el adaptador; la prueba de conexión responde el `409 field_data_outdated` con el texto fijo, falla cerrado y el log es solo de la sección `credentials`. Falla si la resolución toma el juego como si estuviera en la versión actual |
| H-29 | Baja | Sin test de componente de `field_data_outdated` en `CredentialsDialog`: vaciar el formulario y dejar solo "Cerrar" queda cubierto por transitividad (`refused.final`), no directamente (revisión de #314) | `frontend/src/modules/integrations/components/CredentialsDialog.test.tsx:280` | Sumar el caso al `it.each` de `test_RN_INT_04_a_final_refusal_%s_empties_the_form` (Carril O, tests) · **Resuelto** (2026-12-24, Carril O, worklog `2026-12-24-field-data-test-gaps`, solo tests): caso `field_data_outdated` en el `it.each` de `test_RN_INT_04_a_final_refusal_%s_empties_the_form` (`CredentialsDialog.test.tsx`): el aviso muestra `FIELD_DATA_OUTDATED_TEXT`, el formulario queda sin el secreto y sin el botón de guardar. Falla si `field_data_outdated` sale de `FINAL_CODES` |
| H-30 | Baja (doc) | `design.md`: §12.9 seguía diciendo "Hasta que `T-INT-63` se mergee…"; la aclaración de §3.9 (dónde vive el texto y la variante confirmada) no tenía línea en el historial; `design.md` no figura en los archivos de la ficha de `T-INT-63` (consecuencia directa, declarada en el PR) (revisión de #314). Además §12.7 nombraba `test_field_data_conflict.py`, que no existe | `design.md:16`, §3.9, §12.7, §12.9; `tasks.md:167` | **Resuelto** (2026-12-24, este cierre): §12.9 en pasado, §12.7 con los archivos reales y una cláusula editorial en la nota de la 1.0.13 que nombra §3.9, sin cambio de versión. La ficha no se toca (la tarea ya está ✅) |
| H-31 | Baja (UX) | El resultado de "Probar conexión" (el `Alert` de `ConnectionTestButton`) queda a la vista después de otras acciones, aunque las contradiga: tras reemplazar las credenciales con una prueba que sale bien se ven a la vez "El proveedor no respondió. Probá de nuevo en unos minutos." y "Credenciales reemplazadas. La prueba de conexión salió bien." (paso 20); el "Esperá 49 segundos" de un `429` queda fijo (paso 15). `design.md` no dice cuándo se limpia (pre-pasada, §6.1) | `components/ConnectionTestButton.tsx`, `components/IntegrationDetailScreen.tsx` | Limpiar el resultado cuando termina otra acción del detalle (reemplazar, reactivar, regenerar…) y el aviso del `429` cuando vence la espera, conservando lo que hoy es intencional (`ConnectionTestButton.tsx:15-16`: si la prueba informa una suspensión, su resultado queda a la vista aunque el botón desaparezca) · **Resuelto** (2026-12-25, Carril O, #327 `31959c1`, worklog `2026-12-24-h31-test-result`, spec 04 1.0.14, `design.md §3.9`): el resultado se quita cuando el detalle se relee con otro estado, nombre, configuración, fecha de las credenciales, identificador de webhooks o fecha de desactivación o desconexión (`IntegrationDetailScreen.tsx::testResultKey`); la relectura con que termina la prueba cuenta como parte de ella, así que un `409 conflict` o `invalid_transition` sigue a la vista; el aviso del `429` se va al vencer `Retry-After` (sin programar si la espera no entra en un temporizador); el foco de un resultado que se quita pasa a «Probar conexión». 20 tests en `ConnectionTestButton.result.test.tsx` (fallan antes del cambio o matan una mutación) y los pasos 15 y 20 repetidos en el navegador (§6.1) |
| H-32 | Baja (UX) | El aviso de `CredentialsAction` (credenciales reemplazadas o reactivadas, con su prueba o sin probar) solo se quitaba al volver a abrir el diálogo, así que podía contradecir una prueba posterior: si el proveedor no respondía al reemplazar y después «Probar conexión» salía bien, se veían a la vez "…no admite cobros hasta que una prueba de conexión salga bien…" y "La conexión funciona…" (encontrado al preparar la verificación de H-31; con el `fake`, los dos avisos quedan juntos después de una prueba) | `components/CredentialsDialog.tsx`, `components/IntegrationDetailScreen.tsx` | Quitarlo cuando termina una prueba pedida desde el detalle · **Resuelto** (2026-12-25, mismo PR y worklog que H-31; decisión del dueño del 2026-12-24): se quita cuando termina una prueba, cualquiera sea su resultado; si tenía el foco (se apretó «Probar conexión» sin moverlo), el foco pasa a «Reemplazar credenciales» o «Reactivar con credenciales nuevas». 6 tests en `CredentialsDialogNotice.test.tsx`; en el navegador, el paso 20 y el foco con un clic que no lo mueve (pasa a «Reemplazar credenciales», no al `body`) |
| H-33 | Baja (tests) | El ayudante `refused` que suma #345 (`T-INT-66`) a `CredentialsDialog.test.tsx` comparte nombre con la constante local `refused` de `test_RN_INT_22_a_refused_set_keeps_the_form_and_says_why`, que lo oculta dentro de ese test. Compila y pasa el lint, pero se lee confuso (revisión de #345, no bloqueante) | `frontend/src/modules/integrations/components/CredentialsDialog.test.tsx:123`, `:255-257` | Renombrar uno de los dos (por ejemplo, la constante local a `refusedSet`) la próxima vez que se toque el archivo (Carril O, tests) · **Resuelto** (2026-12-27, Carril O, #347 `a7cd5a7`, worklog `2026-12-27-h33-refused-helper`): la constante local pasa a llamarse `refusedSet` y el ayudante `refused` queda como estaba; sin cambio de comportamiento (el archivo sigue en verde con los mismos tests, y también `lint` y `typecheck`) |

### 8.1 Seguimientos técnicos de `tasks.md`, agrupados

- **Conviene resolver antes de `Verified`:** H-5 (diseño al día con Historial, incluidas las reglas de UI de T-INT-43..55
  para §3.9 y los logs de §3.10); H-2 y H-6 (tests faltantes); la frase de `Cache-Control` de §6.1 (#279).
- **Antes de SPEC-05:** H-3/Q-422 y H-4 (decididos el 2026-12-26; se cierran con `T-INT-64` a `T-INT-66`); (H-16
  resuelto el 2026-12-24 por #313 y #314); seguimientos de T-INT-38
  (`require_text` admite un sustituto suelto en el nombre de un Store), T-INT-41 (`provider_error_code` con forma de
  token, hash del secreto), "De #245" (valores no `string` en `credentials`), "De #262" (`$` en `pattern`, `choice`
  guardada que ya no se ofrece).
- **De SPEC-06:** N+1 de `disconnect_blocked_reason` (puerto por lote, T-INT-33); `provider_session` abierta con otra
  operación permite `create_charge` sin `NewChargeLock` (#256); re-chequear la Caja dentro de su transacción; qué `reason`
  de `IntegrationNotUsable` reintentar (T-INT-36, #260); respuesta armada después del commit si falla el puerto (#254).
- **De SPEC-07:** si la clave de webhooks de una desconectada sigue identificándola (T-INT-12); bypass de RLS de
  `find_by_webhook_route_key`.
- **De SPEC-02:** H-10 (resuelto el 2026-12-28, §8); quitar `HomeEmpty` (T-INT-51); Q-220 en los textos de 02 y
  `context/07`.
- **Limpieza de código (Carril O, sin cambio de comportamiento):** índice redundante en `CredentialSet.integration` (#168,
  necesita migración); `lock_integration` con parámetro `FOR UPDATE` (#185, T-INT-13); `strict_body` a `api/base.py`;
  `IntegrationChangedMeanwhile`/`CredentialsReplacedMeanwhile` duplicados; `CredentialsChanged` y `PendingCharges` a
  `errors.py`; prefijo `INTEGRATIONS_PROVIDER_` en una constante; enums de `schema.py` sin test contra el motor; fixtures
  de tests compartidos (`no_cached_loggers`, `fake_enabled`, `K1`/`K2`); `audit_trigger` a `apps.common.audit` si un
  tercer módulo lo necesita; docstrings viejos (#252, #254, #250); dividir los tests en el tope de C-14.
- **Supuestos abiertos (design §11.2), sin decisión del dueño:** Q-413 a), Q-414 a), Q-416 a), Q-417 a) y Q-419 a).
  Q-420 bloquea SPEC-11. Q-422 a) la decidió el dueño el 2026-12-26 (H-3, resuelto).

## 9. Decisión

**Propuesta: Con hallazgos (sin bloqueantes).** 45 AC ✔ y 1 ⚠ (AC-INT-14), ejecutados en verde sobre `779f494`; E2E
por HTTP en verde; migraciones de ida y vuelta, contrato y aislamiento en orden. **No marco `Verified`:** lo decide el
dueño. No hay tareas a reabrir; las 55 filas pasan a 🧪 solo con su OK. **Actualización 2026-12-22:** AC-INT-14 pasó a
✔ (H-2 resuelto, test sobre `458bb7b`): 46 AC ✔. **Actualización 2026-12-23:** H-1 resuelto por SPEC-03 1.0.9
(#297, #298, #299; §5.6 y §8) y RNF-INT-08 pasa a ✔. **Actualización 2026-12-23 (serie Q-452, sobre `f50064c`):** sigue
**Con hallazgos, sin bloqueantes**. 50 AC ✔: AC-INT-47 a AC-INT-50 se suman con `T-INT-56..61`, ejecutados en verde con la
suite completa del backend (6345 pasan; §2.1). H-11 queda resuelto. Nuevos H-16 a H-25, ninguno bloqueante; el principal es
H-16 (media: `500` en vez de un error del contrato cuando los datos guardados no se pueden migrar), que conviene decidir
antes de SPEC-05. Las 61 filas pasan a 🧪 solo con el OK del dueño. **Actualización 2026-12-24 (cierre de H-16, `main` en
`e138021`):** sigue **Con hallazgos, sin bloqueantes**. Q-457 a) (dueño): #312 (diseño 1.0.13), #313 (`T-INT-62`, `409
field_data_outdated` en las siete operaciones, `API_VERSION` 0.37.0) y #314 (`T-INT-63`, texto en las pantallas). AC-INT-49
sigue ✔, ahora también por HTTP y en pantallas (§1, §2.2). H-16 resuelto; nuevos H-26 a H-29 (tests) y H-30 (doc,
resuelto en este cierre). Las 63 filas pasan a 🧪 solo con el OK del dueño. **Actualización 2026-12-24 (huecos de tests,
Carril O):** H-17 y H-26 a H-29 resueltos y H-24 resuelto salvo la carrera con hilos y la consulta diferida, con tests nuevos
que fallan con una mutación de producción cada uno (§8); sin cambios de código de producción ni bugs nuevos. **Actualización 2026-12-24 (refactors de los comandos, Carril O):** H-18, H-20 y H-25 resueltos (§8); H-19 sigue abierto (informativo). **Actualización 2026-12-24 (pre-pasada en navegador, §6.1):** 39 de 40 pasos de §6 dan lo esperado en Edge sin interfaz; el 36 queda para el lector de pantalla. No reemplaza la validación del dueño. Nuevo H-31 (baja, UX); tres observaciones de SPEC-00 (contraste del color `warning`, lista de la navegación, `favicon`). **Actualización 2026-12-25 (H-31 y H-32, Carril O):** H-31 resuelto y H-32 (nuevo, encontrado al verificar H-31) resuelto en el mismo PR; spec 04 1.0.14 (solo `design.md §3.9`); pasos 15 y 20 repetidos en el navegador (§6.1).
**Actualización 2026-12-27 (cierre de H-3 y H-4, `main` en `45961c9`):** sigue **Con hallazgos, sin bloqueantes**.
Q-422 a) y H-4 (dueño, 2026-12-26): #342 (diseño 1.0.15), #343 (`T-INT-64`, `409 provider_not_registered` en las ocho
operaciones que buscan el adaptador, `API_VERSION` 0.38.0), #344 (`T-INT-65`, `auth_invalid` también desde una operación
real) y #345 (`T-INT-66`, el texto en las pantallas). 51 AC ✔: AC-INT-51 se suma, en verde con las suites completas
sobre el código de `45961c9` (§2.3). H-3 y H-4 resueltos; nuevo H-33 (baja, tests: un nombre repetido en
`CredentialsDialog.test.tsx`, nota no bloqueante de la revisión de #345). Las 66 filas pasan a 🧪 solo con el OK del
dueño. **Actualización 2026-12-27 (H-33, Carril O):** H-33 resuelto (§8), solo en un test, sin cambio de
comportamiento. **Actualización 2026-12-28 (H-10, Carril O):** H-10 resuelto (§8) en el servicio de sucursales de
SPEC-02, sin cambio para un valor válido; la misma prueba encontró otro `500`, por otra causa, que queda en
`specs/02-tenancy-rbac/verification.md §7` (hallazgo 8).

**Falta para `Verified`:**
1. La validación manual de §6 (dueño).
2. ~~La revisión del diff completo del módulo por el `reviewer`~~: hecha, sin bloqueantes (§7).
3. Que el dueño decida qué hallazgos quiere antes (recomendado: H-5, H-2, H-6) y cuáles pasan como seguimiento (H-1
   quedó resuelto el 2026-12-23; H-16, el 2026-12-24; H-3 y H-4, el 2026-12-27). Abiertos al 2026-12-28: H-6 (parte de
   frontend: #282, #283, #285), H-7 a H-9, H-12, H-13, H-19, H-21 a H-23 y H-24 (solo la carrera con hilos y la
   consulta diferida). H-31 y H-32 quedaron resueltos el 2026-12-25; H-33, el 2026-12-27, y H-10, el 2026-12-28.
