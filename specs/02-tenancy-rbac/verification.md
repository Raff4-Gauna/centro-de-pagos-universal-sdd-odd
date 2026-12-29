---
spec: SPEC-02
fecha: 2026-11-26
resultado: Con hallazgos     # Aprobada | Con hallazgos | Rechazada
verificado_por: qa-verifier (pasada conjunta con SPEC-01, Q-108)
version_spec: 1.0.3
commit_verificado: 5536088504208697469930a25926c8397a87cb0e
---

# Verificación — Módulo de Organizaciones, Sucursales y Roles (SPEC-02)

## 0. Alcance y método

- Spec verificada: `specs/02-tenancy-rbac/spec.sdd.md` v1.0.3 (`Approved`), 40 AC (`AC-TEN-01` a `AC-TEN-40`). Se
  verifica junto con SPEC-01 (Q-108): la matriz de 01 está en `specs/01-identity-access/verification.md`.
  Después de la corrida, la spec pasó a 1.0.4 (2026-11-26, Q-244): solo cambia el texto de AC-TEN-28, que pierde la
  cláusula del cobro `pending` (va a SPEC-06). Ningún test ni otro AC cambia.
- **`AC-CHG-13`** aparece en la spec (§7, aislamiento de listados) como cita a SPEC-06, no como AC de 02. Por eso
  `check_spec_state.py` lo cuenta entre los 41 y lo deja en el baseline (`spec_state_baseline.json`, "sale cuando exista
  su test"). No tiene fila en la matriz: se verifica con SPEC-06. El comportamiento que cita para 02 (los listados nunca
  incluyen recursos de otra organización) lo cubren AC-TEN-01, 02, 08 y 12.
- Tareas: `specs/02-tenancy-rbac/tasks.md`, 39 ✅, conciliadas con git (`check_spec_state.py`: `OK: sin drift`; 40 AC con
  test que nombra el AC, 1 sin test, que es `AC-CHG-13`, en baseline).
- Commit verificado: `5536088` (`origin/main`, #152), rama `log/2026-11-26-verify-01-02`.
- **Leyenda:** `✔` hay test con el ID del AC, cubre el Dado/Cuando/Entonces completo y corrió en verde en las corridas
  de §2, hechas hoy sobre ese commit. `⚠` cubre una parte (se dice qué falta). `✘` sin test o en rojo.
- La suite corrió completa, sin tests salteados (`0 skipped`), así que un `✔` vale para todos los tests de su fila.
- No se agregaron tests (este PR es de documentos). Quedaban dos huecos: AC-TEN-28 (s2s sobre un cobro), que no se
  puede cubrir sin el módulo de cobros, y la cláusula de Q-243 sobre una invitación vencida de AC-TEN-17, que pide una
  tarea de test (§8). **Actualización (2026-11-26):** por decisión del dueño (Q-244, spec 1.0.4) la cláusula del cobro
  pasó a SPEC-06 (AC-CHG-18) y AC-TEN-28 queda ✔ con los mismos tests. El hueco de AC-TEN-17 lo cierra `T-TEN-40`
  (#155), con tests nuevos que corrieron en verde (§2, fila T-TEN-40); AC-TEN-17 queda ✔.

## 1. Matriz AC → test

Rutas relativas a `backend/tests/tenancy/` salvo que se indique otra. `ct:` es `backend/tests/cross_tenant/`, `arch:`
es `backend/tests/architecture/` y `fe:` es `frontend/src/`.

| AC | Test(s) | Cobertura |
|---|---|---|
| AC-TEN-01 | `api/test_branch_detail.py` (`test_AC_TEN_01_other_org_branch_is_404`, `…_malformed_id_is_404`); `ct:test_routes.py` (todas las rutas) | ✔ |
| AC-TEN-02 | `api/test_membership_role.py`, `api/test_membership_exit.py` (`…_other_org_membership_is_404`), `api/test_invitations_manage_refusals.py` (`…_other_org_invitation_is_404`), `api/test_memberships.py`, `api/test_invitations_list.py` | ✔ |
| AC-TEN-03 | `api/test_resolution.py` (`…_foreign_equals_nonexistent`, `…_malformed_header_equals_nonexistent`) | ✔ (código y cuerpo idénticos) |
| AC-TEN-04 | `api/test_resolution.py` (`…_revoked_membership_with_valid_jwt`), `api/test_membership_exit.py` (`…_revoked_admin_is_rejected`) | ✔ |
| AC-TEN-05 | `api/test_branch_detail.py` (`…_demoted_admin_cannot_edit_branch`), `api/test_membership_role.py` (`…_demoted_admin_next_request_403`) | ✔ |
| AC-TEN-06 | `api/test_resolution.py` (`…_missing_header`, `…_anonymous_is_401_before_the_header`) | ✔ |
| AC-TEN-07 | `api/test_branches.py` (`…_org_in_body_creates_nothing_in_b`), `api/test_membership_role.py` (`…_body_is_strict`), `api/test_branch_detail.py`, `test_AC_TEN_07_tenant_model.py`, `test_AC_TEN_07_tenant_updates.py` | ✔ |
| AC-TEN-08 | `api/test_organizations.py` (`…_exactly_my_orgs_and_roles`), `scripts/tests/test_e2e_tenancy.py`; E2E real §3 (`[two-orgs]`) | ✔ |
| AC-TEN-09 | `api/test_branch_filter.py` (`…_foreign_branch_filter_is_404`) | ✔ |
| AC-TEN-10 | `arch:test_tenant_queries.py` (`…_raw_manager_fails_naming_the_file`, `…_real_code_has_no_violations`), `arch:test_tenant_models.py`, `arch:test_model_scopes.py`, `arch:test_restricted_*.py` y otros | ✔ |
| AC-TEN-11 | `test_AC_TEN_11_fail_closed.py`, `test_AC_TEN_11_scoped_writes.py`, `test_AC_TEN_07_tenant_model.py` (`…_tenant_model_without_scope_raises`), `test_branch.py`, `test_membership_for_user.py` | ✔ |
| AC-TEN-12 | `ct:test_routes.py` (`…_the_suite_walks_every_real_route`, `…_new_route_without_case_fails`, `…_every_case_runs`), `ct:test_walker.py` | ✔ |
| AC-TEN-13 | `api/test_membership_role.py` (`…_last_owner_demotion`), `api/test_membership_exit.py` (`…_last_owner_cannot_leave`), `api/test_memberships.py`, `domain/test_role_rules.py`; `fe:` `MemberDialogs.test.tsx` | ✔ (incluye el evento `owner_protection.rejected`) |
| AC-TEN-14 | `test_membership_exit_race.py` (`test_AC_TEN_14_mutual_demotion_keeps_one_owner`, dos requests reales en paralelo) | ✔ |
| AC-TEN-15 | `domain/test_permission_matrix_active.py` (`…_matrix_admin_owner_actions`), `domain/test_role_rules.py`, `api/test_invitations_create.py`, `api/test_invitations_manage_refusals.py`, `api/test_membership_role.py`, `api/test_membership_exit.py` | ✔ |
| AC-TEN-16 | `domain/test_permission_matrix_active.py` (`…_matrix_operator_viewer`), `domain/test_role_rules.py` (`…_no_self_elevation`), `api/test_branches.py`, `api/test_branch_detail.py`, `api/test_invitations_create.py`, `api/test_membership_role.py` | ✔ |
| AC-TEN-17 | `test_invitation_accept.py` (`…_accept_creates_membership`), `test_invitation_accept_race.py` (`…_double_accept_in_parallel_by_another_account`, `test_Q_243_double_accept_in_parallel_by_the_same_person`), `api/test_invitation_accept_api.py` (`test_Q_243_second_use_by_the_same_person_is_200`, `test_Q_243_another_account_through_the_route_is_used`), `test_Q_243_idempotent_accept.py` (`test_Q_243_same_person_repeat_answers_the_same_membership`, `…_same_person_repeat_after_expiry_is_success`, `…_same_person_repeat_after_expiry_answers_the_membership`, `test_Q_243_first_login_accepted_it_then_the_token_is_200`); `fe:` `AcceptInvitation.test.tsx`, `invitation-token.test.ts` | ✔ aceptación, segundo uso por otra cuenta (también en paralelo y por la ruta) y repetición por la misma persona. La cláusula de Q-243 "aunque la invitación ya haya vencido" la cubre `T-TEN-40` (#155). La misma persona repite con `now >= expires_at`, en el instante del vencimiento y 30 días después (servicio), y por la ruta con la invitación vencida (`make_due`). Resultado: la respuesta de éxito con su membership y su rol actual, una sola membership, invitación `accepted`, sin eventos y sin `invitation_refused` en el log. Corrida en §2, fila T-TEN-40 |
| AC-TEN-18 | `test_invitation_accept.py` (`…_other_email_keeps_pending`), `api/test_invitation_accept_api.py`, `domain/test_invitations.py` | ✔ |
| AC-TEN-19 | `test_invitation_accept.py` (`…_expired_or_revoked`), `api/test_invitation_accept_api.py`, `domain/test_invitations.py` | ✔ |
| AC-TEN-20 | `api/test_invitations_create.py` (`…_already_member`) | ✔ |
| AC-TEN-21 | `api/test_organizations.py` (`…_no_org_creation_via_api`, `…_anonymous_post_is_401_before_405`) | ✔ |
| AC-TEN-22 | `commands/test_create_org.py` (`…_org_without_memberships_plus_invitation`, `…_accept_gives_one_owner`), `scripts/tests/test_e2e_tenancy.py`; E2E real §3 (`[org-A]`, `[owner-A]`) | ✔ |
| AC-TEN-23 | `test_audit.py` (`…_event_carries_actor_action_organization_and_date`, `…_catalog_equals_spec_list`), `ct:test_action_kinds.py` (`…_every_write_route_emits_its_event`), `test_audit_triggers.py`, comandos de soporte y recuperación | ✔ |
| AC-TEN-24 | `api/test_invitations_create.py` (`…_token_only_in_create_response`), `api/test_invitations_manage.py` (`…_old_token_is_invalid`), `api/test_invitations_list.py` (`…_list_has_no_token`), aceptación: `api/test_invitation_accept_api.py` (`test_RNF_TEN_03_token_and_email_never_reach_the_logs`); `fe:` `InviteDialog.test.tsx`, `InvitationDialogs.test.tsx`, `useInvitations.test.ts` | ✔ (crear, reenviar y aceptar, con logs, errores, eventos y listado) |
| AC-TEN-25 | `test_invitation_accept.py` (`…_at_seven_days`), `domain/test_invitations.py`, `test_my_invitations_commit.py` | ✔ |
| AC-TEN-26 | `api/test_invitations_create.py` (`…_second_pending_rejected`), `api/test_invitations_manage.py` (`…_resend_revokes_old_and_renews`, `…_new_token_is_accepted_for_seven_days`), `test_invitation_create.py` (`…_two_creations_at_once_leave_one_pending`), `test_invitation_manage_race.py` | ✔ |
| AC-TEN-27 | `api/test_membership_role.py` (`…_transfer_ownership`), `api/test_memberships.py`, `domain/test_role_rules.py` | ✔ |
| AC-TEN-28 | `ct:test_action_kinds.py` (`…_every_write_case_is_409_when_suspended`, `…_reads_pass_when_suspended`), `test_AC_TEN_28_locks.py`, `test_AC_TEN_28_lock_races.py` (`…_suspend_waits_for_write_in_flight`), `test_AC_TEN_28_tasks.py` (`…_system_task_runs_on_suspended_org`), aceptar invitación: `api/test_my_invitations_api.py` (`…_accept_from_session_is_409`), `api/test_invitation_accept_api.py`; `fe:` `useBranches.test.tsx` | ✔ lectura, bloqueo de escrituras y tarea de sistema sobre la organización suspendida, con una `TenantTask` de prueba (`tenant_probe`) con actor sistema, como planificó `tasks.md` (T-TEN-11). La cláusula del cobro `pending` salió de este AC por decisión del dueño (Q-244, spec 1.0.4) y se verifica en SPEC-06 (AC-CHG-18). Mismos tests y misma corrida de §2; no se volvió a correr la suite |
| AC-TEN-29 | `api/test_current_organization.py` (`…_status_is_not_writable`, `…_owner_of_a_suspended_one_cannot_reactivate_it`), `commands/test_set_org_status.py` | ✔ |
| AC-TEN-30 | `api/test_branch_lifecycle.py` (`…_deactivate_keeps_the_branch`, `…_reactivate_with_taken_name`), `api/test_branches.py` (`…_inactive_listed`, `…_no_delete_route`), `api/test_branch_detail.py` (`…_no_physical_delete`); `fe:` `BranchFormDialog.test.tsx` | ✔ (incluye `branch.deactivated`) |
| AC-TEN-31 | `api/test_membership_exit.py` (`…_leave_then_reinvite_is_new_membership`); `fe:` `MemberDialogs.test.tsx`, `MembersLeave.test.tsx` | ✔ |
| AC-TEN-32 | `api/test_branch_filter.py` (`…_operator_filters_any_branch`) | ✔ |
| AC-TEN-33 | `api/test_resolution.py` (`…_superuser_without_membership`), `ct:test_routes.py` (`…_superuser_body_identical`) | ✔ |
| AC-TEN-34 | `api/test_invitations_list.py` (`…_operator_cannot_list`, parametrizado con operator y viewer), `api/test_memberships.py` (`…_viewer_cannot_list`), `domain/test_permission_matrix_*.py`; `fe:` `MembersTable.test.tsx`, `InvitationsTable.test.tsx` | ✔ |
| AC-TEN-35 | `test_invitation_accept.py` (`…_case_and_alias`), `domain/test_invitations.py`, `test_invitation.py`, `test_invitation_port_contract.py` | ✔ |
| AC-TEN-36 | `api/test_membership_exit_invitations.py` (`…_auto_revoked_on_demotion_revoke_and_leave`), `api/test_membership_role.py`, `test_membership_exit_race.py` (los dos órdenes con la aceptación) | ✔ |
| AC-TEN-37 | `test_AC_TEN_37_invitation_expiry.py` (`…_expiry_task_emits_system_event`), `api/test_branch_lifecycle.py` (`…_reactivate_active_is_invalid_transition`), `api/test_invitations_manage_refusals.py`, `test_invitation_manage_race.py`, `commands/test_owner_invite.py`, `commands/test_set_org_status.py` | ✔ |
| AC-TEN-38 | `api/test_branches.py` (`…_name_case_insensitive_and_code`, `…_inactive_frees_values`, `…_other_org_accepts`), `api/test_branch_detail.py`, `test_branch.py` (restricciones de BD) | ✔ |
| AC-TEN-39 | `api/test_my_invitations_api.py` (`…_lists_only_my_email`, `…_expired_and_suspended_are_not_listed`, `…_response_has_no_token`, `…_foreign_and_missing_same_body`), `test_my_invitations_commit.py` (`…_foreign_attempt_is_audited`), `test_invitation_session_scopes.py`; `fe:` `PendingInvitationsNotice.test.tsx`, `useMyInvitations.test.ts`; `scripts/tests/test_e2e_tenancy.py`; E2E real §3 (`[mine]`, `[accept-other-email]`, `[accept-from-session]`) | ✔ |
| AC-TEN-40 | `commands/test_create_org.py` (`…_existing_user_gets_invitation_not_membership`, `…_next_login_does_not_accept`, `…_accept_from_session_gives_one_owner`) | ✔ |

**Resumen:** 40 ✔ · 0 ⚠ · 0 ✘ · 40 AC. `AC-CHG-13`: cita a SPEC-06, fuera de la matriz.

## 2. Ejecución (2026-11-26, commit `5536088`)

Las mismas corridas que `specs/01-identity-access/verification.md §2`: son una sola suite.

| Suite | Comando | Resultado |
|---|---|---|
| Backend completo (unit + integration), PostgreSQL y Redis reales | `pytest` en la imagen `centro-pagos-backend:dev` con el worktree montado en `/repo`, `config.settings.test`, `TZ=UTC`, BD `ver-pg` y Redis `ida00-redis` descartables | ✔ **3342 passed**, 0 skipped, 0 failed, 518 s. De esos, 1639 están en `tests/tenancy/` y 1196 llevan `AC_TEN` en el nombre (incluye `tests/cross_tenant/` y `tests/architecture/`) |
| Frontend | `corepack enable && pnpm install --frozen-lockfile && pnpm test` en `node:24.22.2-trixie-slim` | ✔ 72 archivos, **631 passed** |
| Tipos frontend | `pnpm typecheck` | ✔ exit 0 |
| Tipos backend y scripts | `mypy --no-incremental . ../scripts` en la imagen | ✔ `no issues found in 509 source files` |
| Scripts | host: `python -m pytest -c scripts/pytest.ini scripts/tests` · imagen: `test_AC_PLT_12_ruff_print.py` | ✔ 924 passed en el host más los 7 de `ruff` en la imagen (el host no tiene `ruff`; problema conocido, no es de 02). 22 deselected (`gitleaks`) |
| Lint | `ruff check .` y `ruff format --check .` (`ruff 0.17.3`) | ✔ |
| Migraciones | `makemigrations --check --dry-run`, `lint_migrations` y `check_migrations_roundtrip --allow-data-loss` contra una BD creada para esto y borrada después | ✔ `Round trip passed for 2 app(s): identity, tenancy` |
| Estado | `python scripts/check_spec_state.py` | ✔ `OK: sin drift` |
| CI sobre el mismo commit | workflow `ci`, run `45900649873` | ✔ 10/10 jobs |
| Pre-commit | `pre-commit run --all-files` | **pendiente**: no está instalado en el host. Lo cubren `ruff` y el job `lint` del run `45900649873` |
| T-TEN-40 (AC-TEN-17), 2026-11-26 | En la rama `task/T-TEN-40-repeat-after-expiry-test` (`347411b`, sobre `d3c5a6f`), imagen `centro-pagos-backend:dev`, BD nueva `ver2-pg` (borrada después) y Redis `ida00-redis`: `pytest -v` de los 4 tests nuevos, después `pytest tests/tenancy` | ✔ 5 passed (uno parametrizado en `at-expiry` y `long-after`); `tests/tenancy`: **1644 passed** (los 1639 de antes más los 5 nuevos), 0 failed |

## 3. Corrida real del E2E (`scripts/e2e_tenancy.py`, T-TEN-36)

- **Fecha:** 2026-11-26. Corrió sobre el stack descartable del E2E de login (`specs/01-identity-access/verification.md
  §3`): proyecto `hub-e2e-ver`, imágenes `runtime` de `5536088`, `config.settings.dev`, proveedor falso, `backend` en
  `127.0.0.1:18432` y `frontend` en `127.0.0.1:13432`. `FRONTEND_BASE_URL` igual a `HUB_APP_ORIGIN` y
  `PLATFORM_OPERATOR_EMAILS=ops@example.test`, ficticios y en línea.
- **Comando:** `python scripts/e2e_tenancy.py --operator ops@example.test --frontend-url http://127.0.0.1:13432
  --provider-url http://127.0.0.1:18432 --manage "docker compose -p hub-e2e-ver exec -T backend python manage.py"`.
- **Salida:** `e2e ok [org-A]` · `[owner-A]` · `[branch-A]` · `[invite-operator]` · `[operator-A]` · `[operator-branches]`
  · `[org-B]` · `[org-C]` · `[owner-B]` · `[invite-B]` · `[suspend-C]` · `[mine]` · `[accept-other-email]` ·
  `[accept-from-session]` · `[two-orgs]` · `e2e passed`, código 0.
- **Estado de la BD después** (solo conteos): 3 organizaciones (2 `active`, 1 `suspended`); memberships `owner` 2,
  `operator` 1 y `viewer` 1, todas `active`; invitaciones: 4 `accepted` y 2 `pending` (la de C, suspendida, y la de otro
  email); 1 sucursal; 4 usuarios, contando el del E2E de login.
- **Logs:** 25 `audit.event` en total entre los dos E2E (entre ellos `invitation.created` 3, `invitation.accepted` 4,
  `membership.created` 4, `branch.created` 1 e `invitation.rejected` 1). Los eventos de los comandos del operador salen
  por la salida del comando, que el script no imprime. Ningún email, token, `#token=` ni credencial en los logs de los
  servicios (barrido de §3 de 01).
- **Limpieza:** `down -v`. Se borraron el archivo Compose y las claves.

**Límites:** no corre en CI (misma razón que el de login, Q-063). Es por HTTP, sin navegador: no ve el render de las
pantallas (§5).

## 4. Pruebas transversales

- [x] **Aislamiento entre organizaciones:** recurso de otra organización → `404` por ID, en filtros y en listados
  (AC-TEN-01, 02, 09); organización ajena igual que inexistente, también para staff (AC-TEN-03, 33); el cuerpo no puede
  elegir organización (AC-TEN-07); fallo cerrado sin scope (AC-TEN-10, 11); test parametrizado de todas las rutas
  registradas (AC-TEN-12).
- [x] **Idempotencia / repetición:** la misma persona repite la aceptación y recibe la respuesta de éxito sin escribir
  (Q-243, AC-TEN-17, también con la invitación ya vencida, T-TEN-40); repetir `tenancy_create_org` con la misma `--key` no duplica y se audita (Q-235); la tarea de
  vencimiento no hace nada si ya no hay vencidas (`test_AC_TEN_37_expiry_task_is_a_noop_once_no_longer_due`).
- [x] **Duplicados:** una sola `pending` por email, también con dos creaciones a la vez (AC-TEN-26); un solo uso del
  token entre cuentas, también en paralelo (AC-TEN-17); `409 conflict` por nombre o `code` entre sucursales activas
  (AC-TEN-38).
- [x] **Orden de eventos:** degradación mutua de dos owners en paralelo (AC-TEN-14); aceptar antes o después de revocar
  a quien invitó (AC-TEN-36); gestionar antes o después de aceptar (AC-TEN-26, 37); la suspensión espera a la escritura
  en curso, y la escritura posterior la ve (AC-TEN-28); aceptar desde la sesión contra revocar (AC-TEN-39).
- [x] **Permisos por rol:** matrices completas con la organización activa y suspendida
  (`domain/test_permission_matrix_active.py`, `…_suspended.py`), AC-TEN-15, 16 y 34, protección del último owner
  (AC-TEN-13) y sin autoelevación (AC-TEN-16).
- [x] **Sin secretos ni PII en logs y respuestas:** AC-TEN-24, RNF-TEN-03 y el barrido de logs del E2E.
- [x] **Migraciones aplican y revierten:** `check_migrations_roundtrip` (§2).
- [x] **Tarea de sistema sobre una organización suspendida:** con la tarea de prueba (AC-TEN-28). El evento
  servidor-a-servidor sobre un cobro pasó a SPEC-06 (Q-244, AC-CHG-18).

## 5. Validación funcional manual (la hace el dueño)

Lo que `design.md §9` deja como manual (fila "E2E / manual"). Requisito: el stack de desarrollo con el proveedor falso
(`infra/README.md`, "E2E del login") y una empresa creada con `tenancy_create_org`.

1. **Selector con dos pestañas en empresas distintas:** con un usuario en A y en B, abrir A en una pestaña y B en otra.
   Cada pestaña opera sobre su empresa; cambiar en una no cambia la otra.
2. **Estados de "Aceptar invitación"** (`/invitacion#token=…`): vigente (se acepta y entra a la empresa), vencida,
   revocada, ya usada por otra cuenta, otro email, empresa suspendida y sin token. Cada rechazo muestra su estado y un
   único botón "Ir a Inicio" (Q-233); una falla de red ofrece "Reintentar".
3. **Banner de empresa suspendida:** con `tenancy_set_org_status` suspender A; el owner ve el aviso, puede listar
   Sucursales y datos de la empresa, y no se le ofrecen acciones de escritura (AC-TEN-28, UI).
4. **E2E por HTTP**, reproducible: §3. Resultado esperado: `e2e passed`, código 0.
5. **Cláusula s2s de AC-TEN-28: decidida.** El dueño la pasó a SPEC-06 como referencia cruzada el 2026-11-26 (Q-244,
   spec 1.0.4, AC-CHG-18 de SPEC-06).
6. **Q-229 sigue abierta** (`clarifications.md`): `full_clean()` / `validate_unique()` y el `UniqueValidator` de DRF
   fallan con `TenantScopeError` en los modelos de tenant. Hoy ningún código los usa (no bloquea 02), pero el primer
   módulo que los use daría `500`. Hay que asignarla al architect antes de SPEC-04.

### 5.1 Pre-pasada en navegador (Claude, 2026-12-28; no reemplaza la validación del dueño)

**Cómo.** Edge sin interfaz (headless) manejado con Playwright 1.66.1, sobre un stack descartable propio con las
imágenes `runtime` de `main` en `bc6ab20` (`config.settings.dev`, login con el proveedor OIDC falso, puertos 3100 y 8100
del host), aparte del de la pasada del dueño. Con empresas propias creadas con `tenancy_create_org` ("Prepase 02 A" y
"Prepase 02 B", con el mismo owner, y "Prepase 02 S", que se suspendió para el paso 2) y personas
`pp02-…@example.test`. Cada caso se comprobó por los textos de la pantalla, las acciones visibles, las llamadas a la API
con su código y una captura; axe-core 4.14.0 (WCAG 2.1 A y AA) en "Ingresar", en "Aceptar invitación" y en las páginas
de Configuración.

**Resultado: los pasos 1 a 3 dan lo esperado.** La pasada del dueño sigue pendiente entera (pasos 1 a 3). Notas por
paso:

| Paso | Nota |
|---|---|
| 1 | Una pestaña nueva abre con la última empresa elegida en cualquier pestaña; si no se eligió ninguna (aceptar una invitación sin tocar "Ir a la empresa" no elige), con la primera por nombre (A). En la corrida, A era a la vez la última elegida y la primera por nombre (nota del `reviewer` de #354), así que se repitió sobre un stack nuevo eligiendo B al final: la pestaña nueva abrió con B, y después de elegir A en esa, otra pestaña nueva abrió con A. Después de elegir otra empresa en una pestaña, la otra recargada sigue en la suya (A después de elegir B, y B después de elegir A). Una sucursal creada en cada pestaña aparece solo en su empresa, en la pantalla y por la API (`GET /api/branches/`) |
| 2 | Vigente sin sesión: pasa por "Ingresar" y vuelve con "Invitación aceptada", la empresa y el rol; "Ir a la empresa" entra a Inicio con esa empresa. Vigente con sesión: "Invitación aceptada" sin pasar por "Ingresar". Vencida, revocada, ya usada, para otra cuenta de Google, organización suspendida y sin token ("Invitación no encontrada"): cada una con su título y un único "Ir a Inicio", que lleva a Inicio. La falla de red (simulada en el navegador) muestra "No se pudo conectar con el servidor" con "Reintentar" y sin "Ir a Inicio"; "Reintentar", con la red de vuelta, acepta |
| 2, para armar los casos | El primer ingreso de un email nuevo acepta su invitación vigente (SPEC-01): para ver un rechazo, la persona tiene que tener cuenta antes (acá, por una invitación a B). Una persona sin cuenta cuya única invitación venció no llega a "Aceptar invitación": el ingreso la deja en "Ingresar" con "Pedile a un administrador de tu empresa que te invite". "Ya usada por otra cuenta" no se arma con el login falso, porque su `sub` sale del email y el mismo email es la misma cuenta: se simuló en la base, con la invitación aceptada por otro usuario |
| 2, informativo | Un segundo link pegado en la pestaña que ya muestra un resultado no se leía hasta recargar: hallazgo 10 (§7), corregido el 2026-12-28 (#356). Con la corrección, la pre-pasada repetida da el estado del link nuevo ("Invitación vencida") |
| 3 | Con A suspendida, el aviso "Organización suspendida (solo lectura)" se ve en Inicio y en las páginas de Configuración, y el selector marca la empresa como "Suspendida"; la pestaña que sigue en B no lo muestra. Comparado con la misma página con A activa: en Sucursales se van "Nueva sucursal", "Editar" y "Desactivar", y la lista sigue, con los filtros y el link al detalle, que pierde "Vincular integración"; en Empresa, los datos quedan en lectura y solo "Abandonar la empresa"; en Colaboradores se van "Invitar", "Cambiar rol" y "Reenviar", y quedan "Revocar acceso" y "Revocar" (la invitación), que reducen acceso (Q-221) |
| axe | Sin violaciones en "Ingresar" ni en "Aceptar invitación". En las páginas de Configuración, solo `list`: la navegación de `NavMenu.tsx`, observación de SPEC-00 que el dueño dejó como está (§6.1 de `specs/04-integration-management/verification.md`); da lo mismo con la empresa activa o suspendida |

## 6. Revisión de código (reviewer)

| Severidad | Hallazgo | Archivo:línea | Regla | Estado |
|---|---|---|---|---|
| No bloqueante | `apps.tenancy` importa módulos internos de identity, no solo `apps.identity.ports`: `selectors.users.get_by_id`, `selectors.auth_sessions.RequestAuthContext` y `api.authentication`. La dirección es la permitida (identity no importa tenancy; lo vigila `tests/architecture/test_identity_boundaries.py`), pero ninguna regla de arquitectura limita qué toma tenancy de identity. Seguimiento: exponerlo por `apps.identity.ports` o documentarlo como permitido | `apps/tenancy/services/invitation_port.py:45`, `apps/tenancy/api/invitations.py:74`, `apps/tenancy/api/organizations.py:36`, `apps/tenancy/api/base.py:40`, `apps/tenancy/api/permissions.py:48` | ADR-0011, `context/12 §9` | Abierto (no bloquea) |
| No bloqueante | Riesgo abierto de Q-229 (`full_clean`/`UniqueValidator` contra `TenantQuerySet` dan `500`). Hoy no se usa en `apps/` | `specs/02-tenancy-rbac/clarifications.md:45` | RN-TEN-02 | Abierto (§5, paso 6) |

**Revisión acumulada de 01 y 02 (paso 2 de `/verify`, Q-108): hecha.** La hizo el `reviewer` sobre `main` en `5536088`, en la Parte B de su veredicto en el PR #153 ([comentario](https://github.com/Raff4-Gauna/centro-de-pagos-universal-sdd-odd/pull/153#issuecomment-7204630269)). **No encontró defectos de código.** Revisó:
- **aislamiento:** los tres `unscoped` de `apps/` llevan un `UnscopedReason` explícito, el SQL crudo está acotado y parametrizado, y `tests/cross_tenant/` recorre todas las rutas reales;
- **auth y sesión:** cookies `__Host-`/`Secure`/`HttpOnly`/`SameSite=Lax`, CSRF doble que falla cerrado, JWT y refresh;
- **secretos y PII (C-06):** no hay logs con email, token, cookie ni secreto;
- **auditoría (RNF-TEN-04):** el catálogo coincide con la spec;
- **C-14:** ningún archivo de código pasa de 400 líneas;
- **ADR-0011:** identity no importa tenancy.

Los dos hallazgos de la tabla son no bloqueantes.

Cada PR de 02 tuvo veredicto del `reviewer` con SHA y el label `zona-roja` (`tasks.md`, columna Evidencia).

## 7. Hallazgos

1. **AC-TEN-28:** la cláusula del evento servidor-a-servidor sobre un cobro `pending` no se podía verificar sin
   SPEC-06/07. **Resuelto:** el dueño la pasó a SPEC-06 el 2026-11-26 (Q-244, spec 1.0.4); AC-TEN-28 queda ✔.
2. **AC-TEN-17:** faltaba un test de la cláusula de Q-243 sobre una invitación vencida. **Resuelto:** lo cubre
   `T-TEN-40` (#155), que corrió en verde (§2); AC-TEN-17 queda ✔.
3. **Q-229 abierta** (§5, paso 6). No bloquea 02.
4. **Validación manual de la UI sin hacer** (§5, pasos 1 a 3). La pre-pasada de Claude en Edge sin interfaz (§5.1,
   2026-12-28) dio lo esperado en los tres pasos; no reemplaza la del dueño.
5. **`scripts/spec_state_baseline.json` desactualizado:** `allow_missing_tests` de `02-tenancy-rbac` sigue con los 40
   `AC-TEN` que ya tienen test (debería quedar solo `AC-CHG-13`). No da drift, pero si se borrara el test de uno de esos
   AC, el chequeo no lo detectaría. Lo corrige `project-steward`.
6. **Frontera 02 → 01** (no bloqueante, de la revisión acumulada, §6): tenancy usa piezas internas de identity además de
   `apps.identity.ports`, sin una regla de arquitectura que lo limite (ADR-0011).
7. **`500` con un texto que PostgreSQL no puede guardar en una sucursal** (H-10 de
   `specs/04-integration-management/verification.md §8`, encontrado al verificar 04): `POST /api/branches/` y
   `PATCH /api/branches/{id}/` daban `500` con U+0000 o un sustituto suelto en `name`, `code` o `address`.
   **Resuelto** (2026-12-28, Carril O, #349 `945c895`, worklog `2026-12-27-h10-branch-unstorable-text`):
   `services/branches.py` responde `400 validation_error` con `invalid` ("Tiene que ser un texto.") en ese campo y no
   escribe nada (`test_RF_TEN_06_create_refuses_a_text_postgres_cannot_store` y
   `test_RF_TEN_06_patch_refuses_a_text_postgres_cannot_store`).
8. **`500` cuando un `400` repetía un sustituto suelto** (encontrado al corregir el 7): la respuesta no se podía
   escribir en UTF-8 y salía `500` (`rest_framework/renderers.py`). Pasaba con un sustituto suelto en el nombre de un
   campo que la operación no acepta (`unknown_field` repite la clave) en las 11 escrituras de 02 que leen el cuerpo
   (desactivar y reactivar una sucursal no lo leen): `POST /api/branches/`, `PATCH /api/branches/{id}/`,
   `PATCH /api/organizations/current/`, `POST /api/invitations/`, `POST /api/invitations/{id}/resend/`,
   `POST /api/invitations/{id}/revoke/`, `POST /api/invitations/accept/`, `POST /api/invitations/{id}/accept/`,
   `PATCH /api/memberships/{id}/`, `DELETE /api/memberships/{id}/` y `POST /api/memberships/me/leave/`; y con uno en
   `role` de `POST /api/invitations/` y `PATCH /api/memberships/{id}/` (el mensaje de DRF repite el valor). Con U+0000,
   esos casos dan `400`. 04 no repite esas claves (`refuse_unstorable_keys`). **Resuelto** (2026-12-28, en la
   plataforma, por decisión del dueño, Q-066 de 00): `T-PLT-43` de 00 (#352, `83c05bc`): `build_problem` escribe U+FFFD
   en lugar de cada sustituto suelto en `detail` y en `errors[]`, para todos los módulos, y esos casos responden `400`
   (AC-PLT-35 de 00; `backend/tests/tenancy/api/test_unwritable_echo.py`). Unificar en `apps/common` la regla que hoy
   repiten `services/branches.py::_storable` e `is_storable` de 04 queda como seguimiento.
9. **Códigos de DRF en `PATCH /api/organizations/current/`** (abierto, observación, no bloqueante; era la parte "Además"
   del 8): rechaza U+0000 y un sustituto suelto con los códigos de DRF (`null_characters_not_allowed` y
   `surrogate_characters_not_allowed`), el segundo con un texto en inglés que nombra el carácter, mientras que las
   sucursales y 04 usan `invalid`. Decide el dueño si se alinea.
10. **Un segundo link de invitación pegado en la misma pestaña no se leía** (baja, UX; de la pre-pasada, §5.1): con
    "Aceptar invitación" ya mostrando un resultado, pegar otro link en esa pestaña cambiaba solo el fragmento, el
    navegador no recargaba la página y `AcceptInvitation.tsx` leía el link una vez por visita. La página seguía
    mostrando el resultado anterior (en la prueba, "Invitación aceptada" de otra empresa), no llamaba a la API, y el
    token nuevo quedaba en la barra de direcciones y en una entrada nueva del historial, cuando la fila de `/invitacion`
    de `design.md §3.9` dice que la página borra el fragmento. Recargar leía el link nuevo y borraba el token.
    **Resuelto** (2026-12-28, Carril O, a pedido del dueño, #356 `3265433`, worklog
    `2026-12-28-invitation-second-link`): la página escucha `hashchange` y lee ese link como uno nuevo: saca el
    fragmento de la URL y muestra su estado, o "Invitación no encontrada" si no trae token. Son 11 casos nuevos: 7 en
    `AcceptInvitationPastedLink.test.tsx`, de los que 6 fallan con el código de antes de la corrección (el séptimo
    comprueba que la página deja de escuchar al cerrarse), y 4 de `hasFragment` en `lib/invitation-token.test.ts`. La
    pre-pasada, repetida en Edge sin interfaz con la imagen del frontend de la corrección, da el estado del link nuevo;
    un script aparte, sobre el mismo stack, da un pedido de aceptación y el token fuera de la barra y de la entrada
    nueva del historial.

## 8. Decisión

**Con hallazgos. No marcar `Verified` todavía.** Los 40 AC quedan ✔. La suite completa corrió en verde sobre
`5536088`. AC-TEN-28 pasó a ✔ el 2026-11-26 por la decisión del dueño de Q-244. AC-TEN-17 pasó a ✔ con los tests de
`T-TEN-40` (#155), en verde con `tests/tenancy` completo.

No queda ningún hueco de cobertura. Faltan solo la validación manual de la UI (§5, pasos 1 a 3; la pre-pasada de
Claude, §5.1, dio lo esperado) y asignar Q-229. Además, no bloquean: decidir la frontera 02 → 01 y el hallazgo 9 (§7).
El hallazgo 8 quedó resuelto en la plataforma (`T-PLT-43` de 00, #352), y el 10, en Carril O (#356, 2026-12-28).

| Acción | Quién | Qué desbloquea |
|---|---|---|
| ~~Crear una tarea de solo test para la repetición después del vencimiento~~ Hecho: `T-TEN-40` (#155), verificada (§2) | planner / implementer | AC-TEN-17 |
| ~~Decidir la cláusula s2s de AC-TEN-28 (§5, paso 5)~~ Hecho: pasa a SPEC-06 (Q-244, 2026-11-26) | dueño | AC-TEN-28 |
| Validación manual de la UI (§5, pasos 1 a 3) | dueño | AC-TEN-08, 22 y 28 en pantalla (`design.md §9`) |
| Asignar Q-229 | dueño / architect | riesgo para SPEC-04 en adelante, no para 02 |
| Decidir la frontera 02 → 01 (§6): exponer por `apps.identity.ports` o documentarlo | dueño / architect | hallazgo 6, no bloquea |
| ~~Decidir dónde se corrige el hallazgo 8 (§7)~~ Hecho: en la plataforma (Q-066 de 00, 2026-12-28), con `T-PLT-43` (#352, `83c05bc`) | dueño | hallazgo 8, no bloquea |
| Decidir el hallazgo 9 (§7): si `PATCH /api/organizations/current/` usa `invalid`, como las sucursales y 04 | dueño | hallazgo 9, no bloquea |
| ~~Decidir el hallazgo 10 (§7): si "Aceptar invitación" lee un segundo link pegado en la misma pestaña~~ Hecho: se corrigió (Carril O, 2026-12-28, a pedido del dueño; #356 `3265433`) | dueño | hallazgo 10, no bloquea |

No hay tareas para reabrir. Cuando se mergee #155 y se resuelva lo de la tabla, las filas de `tasks.md` pasan a `🧪` y el dueño decide `Verified`,
junto con SPEC-01 (Q-108).
