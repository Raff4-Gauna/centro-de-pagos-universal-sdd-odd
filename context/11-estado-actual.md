---
actualizado: 2026-12-03
ultimo_commit: 8838e5d
ultimo_pr: "#185"
modulo_activo: 04-integration-management (01 y 02 esperan Verified del dueño)
fase: cierre de 01 y 02 (Q-108), verificados Con hallazgos; 00 con verificación Con hallazgos
---

# Estado actual del proyecto
> Tablero vivo. **No duplica reglas de negocio**: dice dónde estamos y qué sigue. La fuente de verdad del detalle
> es `specs/NN-modulo/tasks.md` + `verification.md` + `git log`; si este archivo y git no coinciden, manda git y
> hay que correr `/reconcile`. **`README.md` y `specs/README.md` pueden estar desactualizados** (tienen tablas de
> estado viejas): si contradicen a este archivo, gana este.


## 1. Dónde estamos (2026-12-03)

| Módulo | Spec | Tareas | Código | Nota |
|---|---|---|---|---|
| 00-platform | Approved 1.0.23 | 42 ✅ (42) | 42 de 42 tareas | Verificación **Con hallazgos** (falta AC-PLT-01); ruleset activo |
| 01-identity-access | Approved 1.0.2 | 33 ✅ (33) | 33 de 33 tareas | Verificación conjunta **Con hallazgos** (#153): 38 ✔; Q-130 y Q-131 decididas; se cierra con 02 (Q-108) |
| 02-tenancy-rbac | Approved 1.0.4 | 40 ✅ (40) | 40 de 40 tareas | Verificación conjunta **Con hallazgos** (#153): 40 ✔ (AC-TEN-17 cerrado por T-TEN-40, #155); falta la validación manual de la UI; Q-229 abierta, no bloquea |
| 03-integrations-engine | Draft 0.3.0 | — | 0 % | Contrato del motor ajustado por 04 (esquema de campos, `ConnectionStatus`, `list_stores`); falta su diseño |
| 04-integration-management | Approved 1.0.1 | 52 (11 ✅ · 8 ☐ · 33 ⛔ Q-433) | 11 de 52 tareas | `T-INT-01..11` mergeadas (#167 a #185); `T-INT-11..19` no usan el motor; `T-INT-20..52` esperan a las tareas de SPEC-03 (Q-433 a)); bloquea a 06 |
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
- **04:** *Approved* 1.0.1 (1.0.0 en #165, con ADR-0003 aceptado; 1.0.1 solo corrige `design.md §10`) y `tasks.md` (#166).
  Implementación en curso: `T-INT-01..11` en `main` (#167–#185; #174 es un fix de T-INT-06), todas con `reviewer` APROBADO sobre el head. Sin `verification.md` todavía. Q-220 decidida: la Caja es de 04. Es el bloqueo de `06-charges`. **S-001 (Mercado Pago sandbox):** sin ejecutar; es el mayor
  riesgo abierto del roadmap.

## 2. Qué está terminado y NO se debe rehacer

- Tareas mergeadas: `T-PLT-01..42`, `T-IDA-00..32`, `T-TEN-01..40` y `T-INT-01..11` (detalle y evidencia en el `tasks.md` de cada
  módulo).
- No reabrir una tarea `✅` sin evidencia nueva (test que falla, bug reproducible o cambio de spec aprobado).
- No re-especificar 00, 01 ni 02: están `Approved`. Un cambio de comportamiento va por “Historial de cambios”.
- No reescribir los documentos de proceso que ya existen (`context/08`, `ADR-0009`, `ADR-0010`); se extienden.

## 3. Qué sigue, en orden

1. **Acciones del dueño para cerrar 01 y 02:** la validación manual de la UI de 02 (`specs/02-tenancy-rbac/verification.md
   §5`, pasos 1 a 3) y asignar Q-229 (no bloquea 02). Después, **el dueño decide `Verified` de 01 y 02 juntos**
   (Q-108). Ningún agente lo marca. Google real queda para cuando haya hosting (Q-131).
2. **Dependabot (2026-12-03):** abiertos #179 (httpx 0.29.0), #180, #181 y #182 (frontend), sin tocar en esta sesión.
   Además quedan dos que mergea el dueño (Q-063, tocan `.github/actions/`): #67 (`pnpm/action-setup` 6.1.1) y #68 (uv 0.13.10
   en Dockerfile, test de AC-PLT-25, `design.md` de 00 y `.github/actions/setup/`; opción A del dueño).
3. **Llevar SPEC-03 a *Approved* con su `tasks.md`** (Q-433 a), decidida por el dueño el 2026-11-27:
   `/clarify` → `/design` confirmando `specs/04-integration-management/design.md §3.6` → *Approved* → `/tasks`); al
   tener las `T-ENG-NN`, reemplazar "SPEC-03 (sin *Approved*)" en `tasks.md` de 04 y pasar `T-INT-20..52` a ☐.
   **En paralelo, seguir con `T-INT-11..19` de 04** (no usan el motor), según "Orden y paralelismo" de ese
   `tasks.md`. **Próxima:** la siguiente de `T-INT-12..19` según ese orden (T-INT-13 abre la primera ruta del módulo).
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

- **Hecho (2026-12-03):** veredicto del `reviewer` en #178 (T-INT-10, APROBADO sobre `e984047`, 0 bloqueantes,
  5 no bloqueantes en el comentario del PR); re-ejecución de `zona-roja` y merge squash (`a3638d0`). Handoff: T-INT-10
  → ✅ en `tasks.md` de 04; `AGENTS.md` suma el "Protocolo de lectura" (y su puntero en "Leer antes de tocar nada");
  este tablero suma la nota de que los README pueden estar desactualizados. `deps-audit` se puso en rojo por
  GHSA-ghv9-86vm-4v8m (`cross-spawn` 7.0.6, crítico): override a `^7.1.0` en #184 (`460d96e`, Carril O,
  `context/worklog/2026-12-03-npm-advisories.md`).
- **Después del handoff (#183):** `deps-audit` arreglado en #184; T-INT-11 mergeada en #185 (`8838e5d`, `reviewer`
  APROBADO, 0 bloqueantes). El dueño decidió que `INTEGRATIONS_PENDING_CHARGES_PORT` sea una ruta fija, sin variable
  de entorno: spec 04 → 1.0.1 (`design.md §10`).
- **Drift transitorio tolerado (no es la norma):** el PR de una tarea no puede citar su propio SHA de merge, así que
  su fila queda 🟡 hasta que el PR siguiente (tarea o handoff) la pasa a ✅. Sigue siendo drift para
  `check_spec_state.py` y para `AGENTS.md`; se corrige en el primer PR posterior, nunca se deja acumular.
- **Seguimientos de dependencias (no bloquean `deps-audit`):** `minimatch` 10.2.6 con dos advisories moderados
  (GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4; el fix exige `minimatch` 11); `tldts-core` 7.4.20 marcado `deprecated`
  (pide >=7.4.22); quitar el override de `cross-spawn` cuando `eslint` traiga 7.1.x por sí solo.
- **Pendiente / dudas:** validación manual de la UI de 02 y `Verified` de 01 y 02; Q-229 (abierta, no bloquea); #67 y
  #68 (los mergea el dueño); Dependabot #179–#182 sin revisar; Q-220 todavía figura abierta en los textos de 02 y
  `context/07`; supuestos abiertos de 04 (Q-413, Q-414, Q-416, Q-417, Q-419, Q-422) y Q-420 (SPEC-11); Q-028
  (SPEC-12); AC-PLT-01; S-001 sin ejecutar. Sin commitear en el árbol local (no son de este PR):
  `frontend/next-env.d.ts` (modificado por Next) y `.vscode/`.
- **Siguiente rol sugerido:** backend-dev en la siguiente de `T-INT-12..19`; el dueño, validación manual de 02 y merge de #67 y #68.
