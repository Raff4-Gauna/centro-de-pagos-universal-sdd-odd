---
spec: SPEC-03
actualizado: 2026-12-23
---
# Tareas — Módulo de Motor de Integraciones (contrato, registry, cliente HTTP y `FakeAdapter`)

Reglas: rebanada vertical · ≤ ~300 líneas de diff · mergeable sola · cita AC · lista archivos esperados · incluye su plan de pruebas.

> Entradas: `spec.sdd.md` **Approved 1.0.8** (1.0.1 a 1.0.7 solo tocan `design.md`; 1.0.8 precisa RN-ENG-11 y RF-ENG-03, Q-333; 21 RN, 9 RF, 3 RNF, 34 AC), `design.md` **Aprobado** (2026-12-04),
> `clarifications.md` (Q-301…Q-333, todas decididas), ADR-0012 y ADR-0013 **Aceptados**, ADR-0011 (SOLID por
> fronteras), `context/08-control-de-versiones-ci-cd.md`.
> **Base:** el esquema de `design.md §11.5` (T-ENG-01..11) partido para respetar ~300 líneas por tarea; la tabla
> "esquema → tareas" está en "Ajustes al diseño". El motor no tiene tablas, migraciones ni endpoints (spec §9, §11).
> **Fuera de 03:** las variantes de Mercado Pago que dependen de S-001 (`design.md §11.2`, H-01 a H-03) son de SPEC-05;
> el descarte con alerta de RN-ENG-17 (H-11) es de SPEC-07. Ninguna tarea de esta lista las da por cubiertas.
> **Desbloqueo de SPEC-04 (Q-433 a)):** ver "Qué desbloquea en 04" al final del detalle.
> **Ampliación 1.0.9 (2026-12-22):** `T-ENG-34..36`, tope total por operación y `timeout` de gunicorn (RNF-ENG-01
> y RN-ENG-05 precisados, AC-ENG-35/36, `design.md §3.13`, ADR-0014 aceptado; hallazgo H-1 de la verificación de
> SPEC-04). OK del dueño sobre la spec 1.0.9 y sobre ADR-0014 (2026-12-23). Valores fijados por Q-334 a) (2026-12-22):
> 30 s / 15 s / 45 s. Q-335 a) (2026-12-23): tras una escritura en la operación, todo error reintentable con que
> termine la operación pasa a `ProviderUnknown` (la conversión, en `run_hook`, la implementa `T-ENG-34`; `T-ENG-35` la
> prueba por el cliente).
> **Ampliación 1.0.10 (2026-12-23):** `T-ENG-37` y `T-ENG-38`, versión del esquema y pasos de migración (RF-ENG-06,
> AC-ENG-37, `design.md §3.6`, ADR-0015 *Aceptado*), por Q-452 a) de SPEC-04. **DoR: lista** (OK del dueño sobre la spec
> 1.0.10 de 03 y de 04 y ADR-0015 *Aceptado*, 2026-12-23). `T-ENG-38` depende además de `T-INT-57` (04). Desbloquean `T-INT-56..61` de 04.

## Convenciones de esta lista
- **Rutas:** relativas a `backend/` salvo que empiecen con `backend/tests/`, `scripts/` o `specs/`. El motor vive en
  `apps/integrations/engine/` y el Fake en `apps/integrations/providers/fake/` (design §3.1); en la tabla y las
  fichas, `engine/…` y `providers/…` abrevian esas dos carpetas.
- **Tamaño** (líneas de diff, tests incluidos): **S** ≤ 100 · **M** ≤ 200 · **L** ≤ 300. Si una tarea L pasa de ~300 al
  implementarla, se parte antes de seguir y se avisa al planner (no se "termina después").
- **Zona roja = reviewer obligatorio.** Todas las tareas lo son: tocan `backend/apps/integrations/**` (adaptadores de
  proveedores, contrato del motor) y, según el caso, `backend/config/settings/**`, `backend/pyproject.toml`,
  `backend/tests/architecture/**`, `backend/**/conftest.py` o `scripts/**` (`.github/zona-roja-paths.txt`).
- **Ninguna tarea toca `.github/workflows/`** (Q-063). Si una lo necesitara, para y lo reporta.
- **Superficie pública:** cada tarea que crea una pieza del contrato la suma a `apps/integrations/engine/__init__.py`
  (`__all__`) en el mismo PR. 04, 06 y 07 importan solo de `apps.integrations.engine` (design §3.1).
- **Sin red y sin BD en los tests del motor:** `backend/tests/integrations/engine/**` no lleva la marca `integration`;
  el cliente HTTP se prueba con `httpx.MockTransport` (sin `respx`, design §8).
- **Tests:** en `backend/tests/integrations/engine/` (unit), `…/engine/http/` (cliente), `…/engine/fake/` (Fake),
  `backend/tests/integrations/contract/` (suite) y `backend/tests/architecture/` (reglas). Nombre
  `test_AC_ENG_NN_<caso>`; lo que no tiene AC propio se nombra por su RN, RF o RNF. Un archivo por AC o grupo chico.
- **DoD de todo código del motor:** valores sintéticos (`fake-secret-…`), ningún secreto, cuerpo ni texto del proveedor
  en logs, errores o `repr` (RN-ENG-08, RN-ENG-18, `C-06`); `Decimal` siempre (`C-02`); `mypy` estricto en verde (el
  override llega en `T-ENG-01`).
- **C-14 (≤ ~400 líneas por archivo), divisiones fijadas de antemano** (design §3.1 estima el tamaño final):
  - `engine/adapter_core.py` (~90: atributos, construcción y controles comunes; `T-ENG-13`), `engine/adapter.py` (~270:
    `__init_subclass__`, `test_connection`, cobros, webhooks, `validate_fields`, `provider_idempotency_value`) y
    **`engine/adapter_pos.py`** (~110: los cuatro métodos plantilla de `POS_MANAGEMENT`, como mixin que `BaseAdapter`
    hereda; `T-ENG-32`).
  - `engine/operations.py` (~180) crece en `T-ENG-10`, `T-ENG-12`, `T-ENG-31`, `T-ENG-13` y `T-ENG-32`; `engine/registry.py` (~220) en
    `T-ENG-14` y `T-ENG-15`; `engine/dto/charges.py` (~200) en `T-ENG-04` y `T-ENG-05`; `engine/fields.py` (~220) en
    `T-ENG-08` y `T-ENG-09`.
  - Fake: `providers/fake/adapter.py` (clase, esquema, conexión y cobros; ~260), `providers/fake/world.py` (cuentas,
    cobros, guiones, registro de operaciones; ~260) y **`providers/fake/pos.py`** (Stores y POS: estado y lógica de los
    ganchos de `POS_MANAGEMENT`; ~130). `pos.py` no está en design §3.1: se agrega para que `adapter.py` y `world.py`
    no pasen de ~300 (ver "Ajustes al diseño").
  - `backend/tests/architecture/ast_rules.py` tiene **295** líneas: no se extiende. La regla de pureza del motor va en
    `backend/tests/architecture/engine_rules.py` (nuevo) y la de red en `network_rules.py` (nuevo, design §3.1).
  - `backend/tests/architecture/allowlists.py` (243) suma ≤ 15 líneas; `scripts/tests/test_AC_PLT_22_check_coverage.py`
    (334) suma ≤ 30 (si pasara de ~400, el caso nuevo va en un archivo propio).
  - Tests: `backend/tests/integrations/engine/test_money_values.py` crece en `T-ENG-03`, `T-ENG-04` y `T-ENG-05`; si
    pasa de ~300, cada DTO lleva su archivo (`test_charge_request.py`, `test_charge_results.py`).

### Estados de una tarea
Los de `specs/00-platform/tasks.md`: ☐ pendiente · 🔄 en curso · 🟡 en revisión · ✅ mergeada (PR **y** SHA) · 🧪 verificada
· ⛔ bloqueada (`Q-xxx`). Camino: `☐ → 🔄 → 🟡 → ✅ → 🧪`. La fila se actualiza en el mismo PR que cambia el estado.

## Ramas, PR y merge
- **Prerrequisito:** esta lista se mergea a `main` antes de abrir `task/T-ENG-…`. El commit que la mergea **no** nombra
  ningún `T-ENG-NN` ni `T-INT-NN` en el asunto (`check_spec_state.py` lo tomaría como una tarea mergeada).
- Cada tarea en `task/T-ENG-NN-slug` desde `main` actualizado; un PR por tarea; merge squash con
  `--match-head-commit <sha>`. Quién mergea: Q-057 (`AGENTS.md`).
- Tareas que editan el mismo archivo (`adapter.py`, `operations.py`, `providers/fake/{adapter,world}.py`,
  `backend/tests/fakes/engine.py`) van en serie (ver "Orden y paralelismo"), para no abrir dos PR que choquen.

## Ajustes al diseño
Donde el diseño y esta lista difieren, manda esta tabla (no cambia reglas ni la interfaz de design §3).

| `design.md` dice | Se implementa | Por qué |
|---|---|---|
| 11 tareas (§11.5) | 33 tareas. Esquema → tareas: 01 → `T-ENG-01..03` · 02 → `T-ENG-04..06` · 03 → `T-ENG-07` · 04 → `T-ENG-08..09` · 05 → `T-ENG-10..13`, `T-ENG-31` y `T-ENG-32` · 06 → `T-ENG-14..16` · 07 → `T-ENG-17..20` y `T-ENG-33` · 08 → `T-ENG-21..23` · 09 → `T-ENG-24..26` · 10 → `T-ENG-27` · 11 → `T-ENG-28..30` | Tope de ~300 líneas de diff con tests: cada tarea de §11.5 suma entre 400 y 800 |
| §11.5 06: "settings + flag `FAKE`" en la tarea del loader | El loader (`T-ENG-16`) agrega `INTEGRATIONS_PROVIDERS = ()` en `base.py`/`test.py` y el flag `INTEGRATIONS_PROVIDER_FAKE`; la línea del Fake en `dev.py` llega con el Fake (`T-ENG-17`) | Con la ruta en `dev.py` antes de que exista el Fake, `ready()` no arranca en dev |
| Tests de AC-ENG-02/12/16/17/18/19/20/24 con el Fake (§2.3) | Las tareas de métodos plantilla (`T-ENG-11..13`, `T-ENG-31` y `T-ENG-32`) prueban el motor con un adaptador de prueba mínimo (`backend/tests/integrations/engine/stubs.py`); las del Fake (`T-ENG-17..21` y `T-ENG-33`) repiten el AC con el `FakeAdapter` donde el AC lo nombra | El Fake depende de `BaseAdapter`: sin un adaptador de prueba, las plantillas quedarían sin test hasta el Fake |
| `providers/fake/` con `adapter.py`, `world.py`, `webhooks.py`, `variants.py` (§3.1) | Suma `providers/fake/pos.py` (Stores y POS) | `C-14`: `adapter.py` y `world.py` quedarían cerca de 400 con `POS_MANAGEMENT` adentro |
| Regla de pureza del motor en `test_AC_ENG_03_engine_boundary.py` (§3.1) | La regla en `backend/tests/architecture/engine_rules.py`; el test solo la aplica | `ast_rules.py` tiene 295 líneas; mismo patrón que `money_rules.py` |
| AC-ENG-04 con `httpx.MockTransport` (§2.3) | `T-ENG-24` prueba la clasificación como función pura; `T-ENG-26` repite la lectura con 503 a través del cliente y el transporte simulado | El cliente (`T-ENG-25`) llega después de la clasificación |
| Marcador de cuerpo crudo del Fake (§3.9, una tarea) | Cada tarea del Fake que arma DTOs desde el `dict` simulado (`T-ENG-19`, `T-ENG-33`, `T-ENG-22`) incluye el campo marcador; `T-ENG-23` agrega el test de AC-ENG-23 sobre los tres DTO | El marcador vive en la respuesta simulada, que se escribe con cada operación |
| Tope de ~300 líneas por tarea L | `T-ENG-02` entra con 399 líneas de diff (189 de `errors.py`, 178 de tests, 32 de exports) en un solo PR (#202) | La lista cerrada de `ErrorReason` y sus clases (9 subclases de `IntegrationError` y 4 errores fuera de la taxonomía) no tienen un corte con sentido; partirla da PRs artificiales. Lo decidió el dueño (2026-12-05) |
| Tope de ~300 líneas por tarea L | `T-ENG-10` entra con 388 líneas de diff de código (122 de `operations.py`, 266 de tests) en un solo PR (#211) | Es una sola función con sus pruebas; partirla separaría código de zona roja de sus tests, y tres de ellos los pidió la revisión previa. Lo decidió el dueño (2026-12-07) |
| Tope de ~300 líneas por tarea L | `T-ENG-31` entra con 348 líneas de diff de código (120 de producción, 228 de tests) en un solo PR (#214) | Ya sale de dividir `T-ENG-12`; el exceso son tests de zona roja. Lo decidió el dueño (2026-12-08) |
| Tope de ~300 líneas por tarea L | `T-ENG-19` entra con 452 líneas de diff de código (216 de producción, 236 de tests) en un solo PR (#224) | Crear y consultar dependen entre sí: el registry exige `PAYMENT_STATUS` con una capacidad de cobro, y AC-ENG-18 y AC-ENG-21 usan las dos partes. Lo decidió el dueño (2026-12-08) |
| Métodos plantilla de cobro en una tarea (§11.5 05) | `T-ENG-12` queda con las lecturas (`get_charge`, `find_charge`) y `T-ENG-31`, nueva, con las escrituras (`create_charge`, `cancel_charge`, `refund`). Lleva el número 31 para no renumerar las demás | Juntas sumaban 565 líneas de diff. La regla de esta lista es partir una tarea L que pasa de ~300 |
| Tope de ~300 líneas por tarea L | `T-ENG-20` entra con 373 líneas de diff de código (158 de producción, 215 de tests) en un solo PR (#225) | Ya sale de dividir la tarea original; 76 líneas borradas muestran que parte es código que cambió de lugar. Lo decidió el dueño (2026-12-08) |
| Tope de ~300 líneas por tarea L | `T-ENG-21` suma 336 líneas de diff de código (146 de producción, 190 de tests) en un solo PR (#227) | El registry exige los cuatro ganchos junto con `POS_MANAGEMENT`; el exceso son tests de zona roja que pidió la revisión previa. Lo decidió el dueño (2026-12-09) |
| Tope de ~300 líneas por tarea L | `T-ENG-25` suma 526 líneas de diff (unas 195 de producción y ayuda de test, 330 de tests) en #231. Además el cliente se exporta desde `engine/http/__init__.py` y no desde `engine/__init__.py`, y suma `tests/integrations/engine/http/helpers.py` | Los tests de zona roja (TLS, entorno, tope, cuerpo ilegible, pedido mal armado) los pidieron la revisión previa y la verificación; `engine/__init__` sin `httpx` lo pidió la revisión de #230. Aceptado por el dueño (2026-12-09) |
| Tope de ~300 líneas por tarea L | `T-ENG-26` suma unas 445 líneas de diff (unas 125 de producción, 320 de tests). Además el cliente valida `route` (plantilla cerrada), `idempotency_key` y que los headers sean texto, y no loguea un pedido que `httpx` no llegó a escribir | Los tests de log con centinela (2xx, 1xx/3xx, 4xx, 429, 5xx, timeout, conexión) y las validaciones los pidieron la revisión previa y la verificación; el header que no es texto venía de la revisión formal de #231. Aceptado por el dueño (2026-12-09) |
| Tope de ~300 líneas por tarea L | `T-ENG-27` suma unas 357 líneas, todas de tests (`backend/tests/integrations/contract/`). Además el harness entrega las respuestas crudas (`raw_answers`) y la suite cubre `cancel_charge` y `ensure_pos` | Lo pidieron la revisión previa y la verificación: que el caso de AC-ENG-23 no pase en vacío con un harness sin marcador (O-26) y que "`ensure_*` con recurso existente" de design §9 incluya el POS. Aceptado por el dueño (2026-12-09) |
| Cancelar y devolver en una tarea del Fake (§11.5 07) | `T-ENG-20` queda con cancelar, los datos inválidos y la excepción ajena, y `T-ENG-33`, nueva, con las devoluciones | Juntas sumaban unas 500 líneas de diff; las devoluciones traen su propio saldo, estados y tests |
| `adapter.py` con los doce métodos plantilla, o `adapter_pos.py` aparte (§3.1) | Suma `engine/adapter_core.py`: atributos de clase, construcción y controles comunes. `T-ENG-13` queda con los webhooks y `T-ENG-32`, nueva, con `POS_MANAGEMENT` | `adapter.py` llegó a 282 líneas, y el mixin de `adapter_pos.py` necesita esos controles sin importar `adapter.py` (ciclo). Todo junto sumaría unas 500 líneas |

## Resumen

> 38 tareas (30 del plan original; `T-ENG-31`, separada de `T-ENG-12`; `T-ENG-32`, de `T-ENG-13`; `T-ENG-33`, de `T-ENG-20`; `T-ENG-34..36`, de la spec 1.0.9; `T-ENG-37` y `T-ENG-38`, de la 1.0.10, con DoR lista: OK del dueño y ADR-0015 aceptado el 2026-12-23). Las tres con DoR lista: OK de 1.0.9 y ADR-0014 aceptado (2026-12-23); Q-334 y Q-335 decididas. La columna **Evidencia** es
> obligatoria para `✅` y para `⛔` y la verifica `scripts/check_spec_state.py`.

| ID | Título | AC | Capa | Archivos esperados (ver detalle) | Depende de | Agente | Tamaño | Zona roja | Estado | Evidencia |
|---|---|---|---|---|---|---|---|---|---|---|
| T-ENG-01 | Capacidades, operaciones y `mypy` estricto del motor | AC-ENG-16 (valores, tabla) | Dominio | `apps/integrations/engine/{__init__,capabilities}.py`, `backend/pyproject.toml` | — | backend-dev | L | Sí | ✅ | #201 · b7334e0 |
| T-ENG-02 | Taxonomía de errores | AC-ENG-25 (jerarquía) | Dominio | `engine/errors.py` | T-ENG-01 | backend-dev | L | Sí | ✅ | #202 · 99491c2 |
| T-ENG-03 | Invariantes de valores (`values.py`, `HttpTimeouts`) | AC-ENG-08 (`HttpTimeouts`), AC-ENG-17 (validadores), AC-ENG-19 (`require_utc`), AC-ENG-33 (`provider_amount`) | Dominio | `engine/values.py` | T-ENG-02 | backend-dev | L | Sí | ✅ | #203 · 1501e6c |
| T-ENG-04 | DTOs: `ProviderRef` y `CreateChargeRequest` | AC-ENG-07, AC-ENG-17 (pedido), AC-ENG-34 (DTO) | Dominio | `engine/dto/{__init__,refs,charges}.py` | T-ENG-03 | backend-dev | L | Sí | ✅ | #205 · 5480b32 |
| T-ENG-05 | DTOs: `ChargeResult` y `RefundResult` | AC-ENG-17 (resultados), AC-ENG-19 (`expires_at`), AC-ENG-23 (DTO) | Dominio | `engine/dto/charges.py` | T-ENG-04 | backend-dev | L | Sí | ✅ | #206 · bf2dba0 |
| T-ENG-06 | DTOs: conexión, aviso y POS | AC-ENG-10 (invariantes), AC-ENG-19 (aviso), AC-ENG-22 (sin estado), AC-ENG-23 (aviso) | Dominio | `engine/dto/{connection,events,pos}.py` | T-ENG-04 | backend-dev | L | Sí | ✅ | #207 · ffd8c61 |
| T-ENG-07 | `IntegrationContext` y `Credentials` | AC-ENG-05, AC-ENG-27 | Dominio | `engine/context.py` | T-ENG-03 | backend-dev | L | Sí | ✅ | #208 · 9aebfab |
| T-ENG-08 | `FieldSpec` y tipos de campo | AC-ENG-09 (campo) | Dominio | `engine/fields.py` | T-ENG-03 | backend-dev | L | Sí | ✅ | #209 · d643939 |
| T-ENG-09 | `FieldSchema` | AC-ENG-09 (esquema) | Dominio | `engine/fields.py` | T-ENG-08 | backend-dev | M | Sí | ✅ | #210 · 5cece48 |
| T-ENG-10 | `run_operation`: log, envoltura y `invalid_provider_response` | AC-ENG-25 (envoltura), AC-ENG-33 (motor) | Dominio | `engine/operations.py` | T-ENG-02 | backend-dev | L | Sí | ✅ | #211 · 6395ea3 |
| T-ENG-11 | `BaseAdapter`: atributos, construcción y `test_connection` | AC-ENG-10 (conversión), AC-ENG-16 (`test_connection` sin capacidades), AC-ENG-31 (valor por defecto) | Dominio | `engine/adapter.py`, `backend/tests/integrations/engine/stubs.py` | T-ENG-06, T-ENG-07, T-ENG-09, T-ENG-10 | backend-dev | L | Sí | ✅ | #212 · da400d1 |
| T-ENG-12 | Métodos plantilla de consulta de cobros | AC-ENG-16 (`PAYMENT_STATUS`), AC-ENG-18 (`get_charge`, monto reportado) | Dominio | `engine/{adapter,operations}.py` | T-ENG-05, T-ENG-11 | backend-dev | L | Sí | ✅ | #213 · 43f946f |
| T-ENG-31 | Métodos plantilla de cobro que escriben | AC-ENG-02, AC-ENG-16 (cobro, cancelar, devolver), AC-ENG-17 (`refund`), AC-ENG-18 (moneda), AC-ENG-19 (rango), AC-ENG-20 (`None`), AC-ENG-24 (postcondición) | Dominio | `engine/{adapter,operations}.py` | T-ENG-12 | backend-dev | L | Sí | ✅ | #214 · 7b4e86e |
| T-ENG-13 | Métodos plantilla de webhooks | AC-ENG-16 (webhooks), AC-ENG-22 (argumentos) | Dominio | `engine/{adapter,adapter_core,operations}.py` | T-ENG-31 | backend-dev | L | Sí | ✅ | #217 · fb4a2f4 |
| T-ENG-32 | Métodos plantilla de `POS_MANAGEMENT` | AC-ENG-12 (sin capacidad), AC-ENG-16 (POS), AC-ENG-30 (motor) | Dominio | `engine/{adapter,adapter_core,adapter_pos,operations}.py` | T-ENG-13 | backend-dev | L | Sí | ✅ | #218 · 26abce3 |
| T-ENG-14 | `ProviderRegistry` y `registry_override` | AC-ENG-01, AC-ENG-29 (`get`, `codes`) | Dominio | `engine/registry.py`, `backend/tests/fakes/engine.py` | T-ENG-11 | backend-dev | L | Sí | ✅ | #219 · 89aa5b9 |
| T-ENG-15 | Validación de la clase al registrar | AC-ENG-15 | Dominio | `engine/registry.py` | T-ENG-32, T-ENG-14 | backend-dev | L | Sí | ✅ | #220 · 31f6836 |
| T-ENG-16 | Carga desde settings, `ready()` y flag del Fake | AC-ENG-01 (inicio), AC-ENG-15 (inicio), AC-ENG-29 (flag) | Config | `engine/loading.py`, `apps/integrations/apps.py`, `config/settings/{base,test}.py`, `apps/common/feature_flags.py` | T-ENG-15 | backend-dev | L | Sí | ✅ | #221 · 5bcb5fe |
| T-ENG-17 | Fake I: clase, esquema, `FakeWorld` y conexión | AC-ENG-10 (Fake), AC-ENG-11 (Fake), AC-ENG-27 (Fake) | Adaptador | `apps/integrations/providers/{__init__,fake/__init__,fake/adapter,fake/world}.py`, `engine/{adapter,operations}.py`, `config/settings/dev.py`, `env.example`, `infra/docker-compose.yml` | T-ENG-16 | backend-dev | L | Sí | ✅ | #222 · 294755c |
| T-ENG-18 | Fake II: variantes y esquema por el registry | AC-ENG-09 (Fake), AC-ENG-16 (Fake) | Adaptador | `providers/fake/variants.py` | T-ENG-17 | backend-dev | L | Sí | ✅ | #223 · 1541a7e |
| T-ENG-19 | Fake III: crear, consultar y buscar cobros | AC-ENG-06, AC-ENG-18 (Fake), AC-ENG-19 (Fake), AC-ENG-21, AC-ENG-25 (conflicto de clave), AC-ENG-34 (`pos_ref_required`) | Adaptador | `providers/fake/{adapter,world,variants}.py` | T-ENG-18 | backend-dev | L | Sí | ✅ | #224 · f0ad2de |
| T-ENG-20 | Fake IV: cancelar, datos inválidos y excepción ajena | AC-ENG-24 (Fake), AC-ENG-25 (Fake), AC-ENG-33 (Fake) | Adaptador | `providers/fake/{adapter,world}.py` | T-ENG-19 | backend-dev | L | Sí | ✅ | #225 · 70e0fd3 |
| T-ENG-33 | Fake: devoluciones | AC-ENG-20 | Adaptador | `providers/fake/{adapter,world}.py` | T-ENG-20 | backend-dev | L | Sí | ✅ | #226 · 3ed1463 |
| T-ENG-21 | Fake V: Stores y POS | AC-ENG-09 (vínculo), AC-ENG-12 (con capacidad), AC-ENG-13, AC-ENG-14, AC-ENG-30 (Fake) | Adaptador | `providers/fake/{pos,adapter,world}.py` | T-ENG-33 | backend-dev | L | Sí | ✅ | #227 · 702ccb7 |
| T-ENG-22 | Fake VI: webhooks firmados | AC-ENG-22 (Fake) | Adaptador | `providers/fake/{webhooks,adapter}.py` | T-ENG-21 | backend-dev | L | Sí | ✅ | #228 · 6316a93 |
| T-ENG-23 | Cuerpo crudo ausente y `check_event_account` (soporte de RN-ENG-17) | AC-ENG-23 (Fake) | Dominio/Adaptador | `engine/events.py` | T-ENG-22 | backend-dev | M | Sí | ✅ | #229 · e589e87 |
| T-ENG-24 | Clasificación HTTP de errores | AC-ENG-04, AC-ENG-25 (timeout de lectura), AC-ENG-32 (tabla) | HTTP | `engine/http/{__init__,errors}.py` | T-ENG-02 | backend-dev | L | Sí | ✅ | #230 · 7b246d3 |
| T-ENG-25 | `EngineHttpClient` | AC-ENG-08 (cliente), AC-ENG-26 | HTTP | `engine/http/client.py`, `backend/tests/fakes/engine.py` | T-ENG-03, T-ENG-14, T-ENG-24 | backend-dev | L | Sí | ✅ | #231 · bd2c833 |
| T-ENG-26 | Pedidos que escriben y log `provider_request` | AC-ENG-04 (por el cliente), AC-ENG-32 | HTTP | `engine/http/{logging,client}.py` | T-ENG-25 | backend-dev | L | Sí | ✅ | #232 · b50c6dd |
| T-ENG-27 | Suite de contrato y harness del Fake | AC-ENG-09 (suite), AC-ENG-11, AC-ENG-12 (suite), AC-ENG-13 (suite), AC-ENG-22 (suite), AC-ENG-23 (suite), AC-ENG-31 | Contrato | `backend/tests/integrations/contract/{__init__,harnesses,cases,test_contract}.py` | T-ENG-23 | backend-dev | L | Sí | ✅ | #234 · af4caf5 |
| T-ENG-28 | Regla de arquitectura: frontera del motor | AC-ENG-03, AC-ENG-07 (regla) | Arquitectura | `backend/tests/architecture/{engine_rules,test_AC_ENG_03_engine_boundary,allowlists}.py` | T-ENG-16 | backend-dev | M | Sí | ✅ | #237 · 790439f |
| T-ENG-29 | Regla de arquitectura: red solo por el cliente del motor | AC-ENG-28 | Arquitectura | `backend/tests/architecture/{network_rules,test_AC_ENG_28_provider_network,allowlists}.py` | T-ENG-17 | backend-dev | L | Sí | ✅ | #238 · 2664944 |
| T-ENG-30 | Gate de cobertura del motor (90 %) | — (RNF-ENG-03) | CI | `scripts/coverage_thresholds.toml`, `scripts/tests/test_AC_PLT_22_check_coverage.py` | T-ENG-23, T-ENG-26, T-ENG-27 | backend-dev | S | Sí | ✅ | #236 · 3199f47 |
| T-ENG-34 | Tope total: `HttpTimeouts.operation`, máximo del motor y alcance por operación | AC-ENG-36 (rechazo al registrar), AC-ENG-35 (marca anidada; error reintentable del gancho tras una escritura); RNF-ENG-01 (quinto valor, alcance y `write_sent`); RN-ENG-05 (conversión en `run_hook`) | Dominio | `engine/{values,deadline,errors,adapter_core,__init__}.py`, tests que construyen `HttpTimeouts` (incl. `backend/tests/integrations/api/test_connection_test_hang.py`) | — | backend-dev | M | Sí | ✅ | #297 · 6012ad6 |
| T-ENG-35 | Cliente HTTP con tope total (`AsyncClient` bajo la interfaz síncrona) | AC-ENG-35 | HTTP | `engine/http/{client,errors}.py`, `engine/adapter_core.py` (solo si hace falta), `backend/tests/fakes/engine.py`, `backend/tests/integrations/engine/http/test_client_config.py` | T-ENG-34 | backend-dev | L | Sí | ✅ | #299 · ce2cf1f |
| T-ENG-36 | `timeout` explícito de gunicorn atado al máximo del motor | AC-ENG-36 (gunicorn) | Config | `backend/config/gunicorn.conf.py` (SPEC-00), `specs/00-platform/{design,spec.sdd}.md` | T-ENG-34 | backend-dev | S | Sí | ✅ | #298 · d08e68d |
| T-ENG-37 | Versión del esquema y pasos de migración (`FieldSchema.version`, `field_migrations`, `migrate_fields`, registry) | AC-ENG-37 (registry, `migrate_fields`) | Dominio | `engine/{fields,field_migrations,adapter_core,registry,__init__}.py`, `providers/fake/variants.py`, `backend/tests/fakes/field_migrations.py` | T-ENG-15, T-ENG-18 | backend-dev | L | Sí | ✅ | #302 · 6c182f5 |
| T-ENG-38 | Suite de contrato: una muestra guardada por versión | AC-ENG-37 (suite) | Contrato | `backend/tests/integrations/contract/{harnesses,cases,test_contract}.py` | T-ENG-37, T-INT-57 | backend-dev | M | Sí | ✅ | #304 · c70dd9f |

## Cobertura AC → tareas
| AC | Tareas |
|---|---|
| AC-ENG-01 | T-ENG-14, T-ENG-16 |
| AC-ENG-02 | T-ENG-31 |
| AC-ENG-03 | T-ENG-28 |
| AC-ENG-04 | T-ENG-24, T-ENG-26 |
| AC-ENG-05 | T-ENG-07 |
| AC-ENG-06 | T-ENG-19 |
| AC-ENG-07 | T-ENG-04, T-ENG-28 |
| AC-ENG-08 | T-ENG-03, T-ENG-25 |
| AC-ENG-09 | T-ENG-08, T-ENG-09, T-ENG-18, T-ENG-21, T-ENG-27 |
| AC-ENG-10 | T-ENG-06, T-ENG-11, T-ENG-17 |
| AC-ENG-11 | T-ENG-17, T-ENG-27 |
| AC-ENG-12 | T-ENG-32, T-ENG-21, T-ENG-27 |
| AC-ENG-13 | T-ENG-21, T-ENG-27 |
| AC-ENG-14 | T-ENG-21 |
| AC-ENG-15 | T-ENG-15, T-ENG-16 |
| AC-ENG-16 | T-ENG-01, T-ENG-11, T-ENG-12, T-ENG-31, T-ENG-13, T-ENG-32, T-ENG-18 |
| AC-ENG-17 | T-ENG-03, T-ENG-04, T-ENG-05, T-ENG-31 |
| AC-ENG-18 | T-ENG-12, T-ENG-31, T-ENG-19 |
| AC-ENG-19 | T-ENG-03, T-ENG-05, T-ENG-06, T-ENG-31, T-ENG-19 |
| AC-ENG-20 | T-ENG-31, T-ENG-33 |
| AC-ENG-21 | T-ENG-19 |
| AC-ENG-22 | T-ENG-06, T-ENG-13, T-ENG-22, T-ENG-27 |
| AC-ENG-23 | T-ENG-05, T-ENG-06, T-ENG-23, T-ENG-27 |
| AC-ENG-24 | T-ENG-31, T-ENG-20 |
| AC-ENG-25 | T-ENG-02, T-ENG-10, T-ENG-19, T-ENG-20, T-ENG-24 |
| AC-ENG-26 | T-ENG-25 |
| AC-ENG-27 | T-ENG-07, T-ENG-17 |
| AC-ENG-28 | T-ENG-29 |
| AC-ENG-29 | T-ENG-14, T-ENG-16 |
| AC-ENG-30 | T-ENG-32, T-ENG-21 |
| AC-ENG-31 | T-ENG-11 (valor por defecto), T-ENG-27 |
| AC-ENG-32 | T-ENG-24, T-ENG-26 |
| AC-ENG-33 | T-ENG-03, T-ENG-10, T-ENG-20 |
| AC-ENG-34 | T-ENG-04, T-ENG-19 |
| AC-ENG-35 | T-ENG-34 (marca anidada; conversión en `run_hook` de un error del gancho), T-ENG-35 |
| AC-ENG-36 | T-ENG-34 (registry), T-ENG-36 (gunicorn) |
| AC-ENG-37 | T-ENG-37 (registry y `migrate_fields`), T-ENG-38 (suite de contrato) |

**RN → tareas:** RN-ENG-01 → T-ENG-14, T-ENG-16 · RN-ENG-02 → T-ENG-01, T-ENG-11, T-ENG-12, T-ENG-31, T-ENG-13, T-ENG-32,
T-ENG-15, T-ENG-18 · RN-ENG-03 → T-ENG-07, T-ENG-29 · RN-ENG-04 → T-ENG-03, T-ENG-04, T-ENG-05, T-ENG-28 · RN-ENG-05 → T-ENG-02,
T-ENG-10, T-ENG-20, T-ENG-24, T-ENG-26 · RN-ENG-06 → T-ENG-03, T-ENG-11, T-ENG-31, T-ENG-19, T-ENG-20, T-ENG-33, T-ENG-27 · RN-ENG-07 →
T-ENG-02 (`retry_after`), T-ENG-03, T-ENG-24, T-ENG-25 · RN-ENG-08 → T-ENG-07, T-ENG-10, T-ENG-26 · RN-ENG-09 →
T-ENG-13, T-ENG-15, T-ENG-22 · RN-ENG-10 → T-ENG-16, T-ENG-28 (tabla `providers`: H-04, Q-416 de 04) · RN-ENG-11 →
T-ENG-02, T-ENG-12, T-ENG-31, T-ENG-19, T-ENG-20, T-ENG-33, T-ENG-24, T-ENG-26 · RN-ENG-12 → T-ENG-32, T-ENG-21, T-ENG-27 · RN-ENG-13 → T-ENG-01,
T-ENG-12, T-ENG-31, T-ENG-13, T-ENG-32, T-ENG-15, T-ENG-18 · RN-ENG-14 → T-ENG-03, T-ENG-04, T-ENG-05, T-ENG-12, T-ENG-31, T-ENG-19, T-ENG-20, T-ENG-33 · RN-ENG-15 →
T-ENG-03, T-ENG-04, T-ENG-05, T-ENG-06, T-ENG-31, T-ENG-19 · RN-ENG-16 → T-ENG-05, T-ENG-12, T-ENG-31, T-ENG-33 · **RN-ENG-17 →
cobertura parcial:** T-ENG-06 (aviso sin estado), T-ENG-22 (`dedup_key` estable), T-ENG-23 (`check_event_account`,
soporte); el descarte con alerta por cuenta distinta y el proceso con alerta sin cuenta conocida (Q-323) **no tienen AC
en 03** y quedan para SPEC-07 (hueco H-11) · RN-ENG-18 → T-ENG-02, T-ENG-04, T-ENG-05, T-ENG-06, T-ENG-23, T-ENG-25 ·
RN-ENG-19 → T-ENG-31, T-ENG-20 · RN-ENG-20 → T-ENG-25, T-ENG-29 · RN-ENG-21 → T-ENG-01 (`HOOKS_BY_CAPABILITY`),
T-ENG-27 (suite sobre todo adaptador registrado).

**RF → tareas:** RF-ENG-01 → T-ENG-14, T-ENG-16 · RF-ENG-02 → T-ENG-01 · RF-ENG-03 → T-ENG-04, T-ENG-11, T-ENG-12, T-ENG-31,
T-ENG-13, T-ENG-32 · RF-ENG-04 → T-ENG-05 · RF-ENG-05 → T-ENG-17 a T-ENG-23 y T-ENG-33 · RF-ENG-06 → T-ENG-08, T-ENG-09, T-ENG-11
(`validate_fields`), T-ENG-15 (`branch_link` sin `POS_MANAGEMENT`), T-ENG-37 y T-ENG-38 (versión y pasos de migración, 1.0.10) · RF-ENG-07 → T-ENG-06, T-ENG-11, T-ENG-17 ·
RF-ENG-08 → T-ENG-05, T-ENG-33 · RF-ENG-09 → T-ENG-06, T-ENG-22.

**RNF → tareas:** RNF-ENG-01 → T-ENG-03, T-ENG-15 (`http_timeouts` declarado), T-ENG-25, T-ENG-34, T-ENG-35, T-ENG-36
(tope total y `timeout` de gunicorn, 1.0.9) · RNF-ENG-02 → T-ENG-10,
T-ENG-26 · RNF-ENG-03 → T-ENG-30.

**Huecos:** ningún AC, RF ni RNF sin tarea. Salvedades:
- **RN-ENG-17 (H-11):** ver arriba. Los tests de `check_event_account` se nombran por la RN y no verifican la regla.
- **S-001 (H-01 a H-03):** variantes de Mercado Pago (búsqueda por `external_reference`, devoluciones en la orden,
  `dedup_key`/cuenta del aviso, validador de firma, tope de `list_*`, código "no procesado") son de SPEC-05.
- **AC-ENG-11 y AC-ENG-31 en un adaptador real** se verifican cuando SPEC-05 aporte su harness: hoy la suite corre
  solo contra el Fake y falla si un adaptador registrado no tiene harness (RN-ENG-21).

## Orden y paralelismo
| Ola | Tareas | Notas |
|---|---|---|
| 0 | T-ENG-01 → T-ENG-02 → T-ENG-03 | Base: enums, errores y valores |
| 1 | T-ENG-04 → {T-ENG-05, T-ENG-06} · T-ENG-07 · T-ENG-08 → T-ENG-09 · T-ENG-10 (desde T-ENG-02) · T-ENG-24 (desde T-ENG-02) | Piezas puras en paralelo; ninguna comparte archivo salvo `engine/__init__.py` (conflicto trivial) |
| 2 | T-ENG-11 → T-ENG-12 → T-ENG-31 → T-ENG-13 → T-ENG-32 · T-ENG-11 → T-ENG-14 → T-ENG-25 → T-ENG-26 | `adapter.py` y `operations.py` en serie; `T-ENG-25` después de `T-ENG-14` porque las dos editan `backend/tests/fakes/engine.py` |
| 3 | T-ENG-15 → T-ENG-16 → T-ENG-17 → T-ENG-18 → T-ENG-19 → T-ENG-20 → T-ENG-33 → T-ENG-21 → T-ENG-22 → T-ENG-23 · T-ENG-28 (desde T-ENG-16) · T-ENG-29 (desde T-ENG-17) | El Fake en serie (comparte `adapter.py` y `world.py`) |
| 4 | T-ENG-27 → T-ENG-30 | El gate de cobertura va al final: mide todo `engine/**` y `providers/fake/**` |
| 5 (1.0.9) | T-ENG-34 → {T-ENG-35, T-ENG-36} | Tope total. `T-ENG-35` y `T-ENG-36` no comparten archivos: pueden ir en paralelo. Antes de SPEC-05 |
| 6 (1.0.10) | T-ENG-37 → (T-INT-57 de 04) → T-ENG-38 | Versión del esquema. `T-ENG-37` desbloquea `T-INT-56` y `T-INT-57` de 04; la suite usa `current_section` de `T-INT-57`. Antes de SPEC-05 |

---

## Detalle por tarea

> Cada ficha cumple la DoR de `.agents/workflows/sdd-odd.md §6` (AC, archivos, plan de pruebas, dependencias, spec
> *Approved*). La DoD general es la de `sdd-odd.md §6` más la de "Convenciones"; cada ficha agrega solo lo propio.
> Los tests de una ficha van en los archivos que lista; `engine/__init__.py` se toca en toda tarea que exporta algo.

### T-ENG-01 — Capacidades, operaciones y `mypy` estricto del motor
- **AC:** AC-ENG-16 (valores serializados de `Capability`; tabla de RN-ENG-13 como datos). RN-ENG-02, RN-ENG-13,
  RN-ENG-21; RF-ENG-02; design §3.3, §3.2 (override de `mypy`). **Zona roja:** sí. **Depende:** —. **DoR:** lista.
- **Archivos:** `apps/integrations/engine/__init__.py`, `apps/integrations/engine/capabilities.py` (`Capability`,
  `ChargeMethod`, `Operation` con `.mutating`, `MUTATING_OPERATIONS`, `IDEMPOTENCY_KEY_OPERATIONS`,
  `OPERATION_CAPABILITY`, `METHOD_CAPABILITY`, `HOOKS_BY_CAPABILITY`, `PAYMENT_CAPABILITIES`), `backend/pyproject.toml`
  (suma `apps.integrations.engine.*` y `apps.integrations.providers.*` al override estricto existente),
  `backend/tests/integrations/engine/__init__.py`, `backend/tests/integrations/engine/test_capabilities.py`.
- **Fuera:** errores, DTOs, `BaseAdapter`.
- **Pruebas:** `test_AC_ENG_16_capability_values_are_the_seven_lowercase`,
  `test_RN_ENG_13_operation_capability_table_matches_spec` (celda por celda),
  `test_RN_ENG_13_hooks_by_capability_cover_every_operation`, `test_RN_ENG_05_mutating_and_idempotency_sets`.
- **DoD extra:** `mypy` (`DC run … mypy . ../scripts`) en verde con el override nuevo; `test_AC_PLT_21_mypy_strict.py`
  sigue en verde.

### T-ENG-02 — Taxonomía de errores
- **AC:** AC-ENG-25 (todas las excepciones de la taxonomía, `CapabilityNotSupported` y `WebhookVerificationError` son
  `IntegrationError` con `retryable` y `provider_code`). RN-ENG-05, RN-ENG-07 (`retry_after`), RN-ENG-11 (`ProviderUnknown`
  no `retryable`), RN-ENG-18; design §3.7. **Zona roja:** sí. **Depende:** T-ENG-01. **DoR:** lista.
- **Archivos:** `engine/errors.py` (`ErrorReason` cerrado, `IntegrationError` y sus nueve subclases,
  `ProviderNotRegistered`, `ContractValueError`, `EngineConfigurationError`, `AdapterContractError`),
  `engine/__init__.py`, `backend/tests/integrations/engine/test_errors.py`.
- **Pruebas:** `test_AC_ENG_25_taxonomy_errors_are_integration_errors_with_retryable_and_provider_code`,
  `test_AC_ENG_25_only_unavailable_and_rate_limited_are_retryable`, `test_RN_ENG_11_provider_unknown_is_not_retryable`,
  `test_RN_ENG_07_rate_limited_carries_retry_after`, `test_RN_ENG_18_str_and_repr_never_carry_provider_text`
  (`provider_error_code` inválido → `None`), `test_RN_ENG_05_error_reasons_fit_connection_reason_column` (≤ 48, design §5).

### T-ENG-03 — Invariantes de valores (`values.py`, `HttpTimeouts`)
- **AC:** AC-ENG-08 (validación de `HttpTimeouts`), AC-ENG-17 (`require_amount`), AC-ENG-19 (`require_utc`), AC-ENG-33
  (`provider_amount`: `1500.5` → `1500.50`; `1500.001` falla). RN-ENG-04, RN-ENG-06, RN-ENG-07, RN-ENG-14, RN-ENG-15;
  RNF-ENG-01; design §3.5 (invariantes comunes). **Zona roja:** sí. **Depende:** T-ENG-02. **DoR:** lista.
- **Archivos:** `engine/values.py` (`require_amount`, `provider_amount`, `require_currency`, `require_utc`,
  `require_idempotency_key`, `require_text`, `DurationRange`, `HttpTimeouts`; sin `httpx`), `engine/__init__.py`,
  `backend/tests/integrations/engine/{test_money_values,test_dates,test_http_timeouts}.py`.
- **Pruebas:** `test_AC_ENG_17_require_amount_rejects_without_rounding` (parametrizado: `1500.5`, `1500.001`, `0.00`,
  `-1.00`, 13 dígitos, `float`, `int`, `str`), `test_AC_ENG_17_require_amount_keeps_exact_value`,
  `test_AC_ENG_33_provider_amount_converts_only_without_change`, `test_AC_ENG_19_require_utc_rejects_naive_and_offset`,
  `test_AC_ENG_08_http_timeouts_require_four_positive_values`, `test_RN_ENG_06_idempotency_key_is_lowercase_uuid`,
  `test_RN_ENG_15_duration_range_bounds`, `test_RN_ENG_08_contract_value_error_never_contains_value`.

### T-ENG-04 — DTOs: `ProviderRef` y `CreateChargeRequest`
- **AC:** AC-ENG-07 (el `Decimal` pasa exacto; nunca `float`), AC-ENG-17 (`CreateChargeRequest`), AC-ENG-34
  (`external_reference` y `description`; Q-328). RN-ENG-04, RN-ENG-14, RN-ENG-15 (`expires_in`), RN-ENG-18; RF-ENG-03; Q-325 a);
  design §3.5. **Zona roja:** sí. **Depende:** T-ENG-03. **DoR:** lista.
- **Archivos:** `engine/dto/__init__.py`, `engine/dto/refs.py`, `engine/dto/charges.py` (solo `CreateChargeRequest`),
  `engine/__init__.py`, `backend/tests/integrations/engine/test_money_values.py`,
  `backend/tests/integrations/engine/test_charge_request.py`; por Q-328 a) (2026-12-05), además
  `engine/values.py` (`require_text` rechaza Cc, Cf, Zl y Zp) y su caso en `backend/tests/integrations/engine/test_money_values.py`
  (`test_RF_ENG_03_require_text_rejects_empty_long_control_and_mismatch`, con U+202E, U+200B y U+2028).
- **Pruebas:** `test_AC_ENG_17_create_charge_request_rejects_bad_amounts`,
  `test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected`, `test_AC_ENG_34_external_reference_rejected`
  (`""`, 65 caracteres, con espacio), `test_AC_ENG_34_description_over_150_or_with_control_rejected`,
  `test_RN_ENG_15_expires_in_must_be_positive`, `test_RN_ENG_18_description_not_in_repr`,
  `test_RN_ENG_12_provider_ref_fits_128_without_spaces`.

### T-ENG-05 — DTOs: `ChargeResult` y `RefundResult`
- **AC:** AC-ENG-17 (`ChargeResult`, `RefundResult`), AC-ENG-19 (`expires_at` *naive*), AC-ENG-23 (los DTO no tienen
  campo de cuerpo crudo, `extra` ni `raw`). RN-ENG-14, RN-ENG-15, RN-ENG-16, RN-ENG-18; RF-ENG-04, RF-ENG-08; design §3.5.
  **Zona roja:** sí. **Depende:** T-ENG-04. **DoR:** lista.
- **Archivos:** `engine/dto/charges.py` (`ProviderStatus`, `RefundStatus`, `RefundResult`, `ChargeResult`),
  `engine/__init__.py`, `backend/tests/integrations/engine/test_money_values.py`,
  `backend/tests/integrations/engine/test_charge_results.py`.
- **Pruebas:** `test_AC_ENG_17_charge_and_refund_results_reject_bad_amounts`,
  `test_AC_ENG_19_charge_result_rejects_naive_expires_at`, `test_AC_ENG_23_results_have_no_raw_fields`,
  `test_RF_ENG_04_charge_result_fields_and_defaults`, `test_RN_ENG_16_refund_refs_are_unique`,
  `test_RF_ENG_08_refund_status_values`.

### T-ENG-06 — DTOs: conexión, aviso y POS
- **AC:** AC-ENG-10 (invariantes de `ConnectionStatus`; ninguna representación lleva credenciales), AC-ENG-19
  (`ProviderEvent.occurred_at`), AC-ENG-22 (`ProviderEvent` sin estado), AC-ENG-23 (aviso sin cuerpo crudo). RN-ENG-12,
  RN-ENG-15, RN-ENG-17 (parcial), RN-ENG-18; RF-ENG-07, RF-ENG-09; design §3.5. **Zona roja:** sí. **Depende:** T-ENG-04.
  **DoR:** lista.
- **Archivos:** `engine/dto/connection.py` (`ConnectionResult`, `ConnectionStatus`), `engine/dto/events.py` (`EventKind`,
  `ProviderEvent`), `engine/dto/pos.py` (`ProviderStore`, `ProviderPos`, `EnsureStore`, `EnsurePos`), `engine/__init__.py`,
  `backend/tests/integrations/engine/test_dto_connection_events_pos.py`.
- **Pruebas:** `test_AC_ENG_10_connection_status_invariants`, `test_AC_ENG_10_connection_status_repr_has_no_credentials`,
  `test_AC_ENG_19_provider_event_rejects_naive_occurred_at`, `test_AC_ENG_22_provider_event_has_no_state_field`,
  `test_AC_ENG_23_provider_event_has_no_raw_fields`, `test_RN_ENG_12_ensure_store_data_read_only_and_not_in_repr`,
  `test_RF_ENG_09_event_kind_values`, `test_RF_ENG_07_account_id_fits_128`.

### T-ENG-07 — `IntegrationContext` y `Credentials`
- **AC:** AC-ENG-05, AC-ENG-27. RN-ENG-03, RN-ENG-08; Q-315; design §3.5 (fila 10 y 11 de §3.12), §7. **Zona roja:** sí
  (credenciales). **Depende:** T-ENG-03. **DoR:** lista.
- **Archivos:** `engine/context.py` (`ProviderEnvironment`, `Credentials` no `Mapping` y no serializable,
  `IntegrationContext` con `account_id`), `engine/__init__.py`, `backend/tests/integrations/engine/test_context.py`.
- **Pruebas:** `test_AC_ENG_05_token_absent_from_repr_logs_and_exceptions` (`caplog` + logs estructurados capturados),
  `test_AC_ENG_27_credentials_pickle_json_and_copy_fail`, `test_AC_ENG_27_context_exposes_account_id_or_none`,
  `test_RN_ENG_08_credentials_is_not_a_mapping`, `test_RN_ENG_03_environment_values_match_integration_environment`
  (compara con el enum de 04), `test_RN_ENG_03_configuration_is_read_only`.

### T-ENG-08 — `FieldSpec` y tipos de campo
- **AC:** AC-ENG-09 (cada campo con nombre, tipo, obligatoriedad, secreto, validación y ayuda tal como se declaró).
  RF-ENG-06; Q-314; design §3.6. **Zona roja:** sí. **Depende:** T-ENG-03. **DoR:** lista.
- **Archivos:** `engine/fields.py` (`FieldType`, `FieldSection`, `FieldSpec`, `FieldIssue`), `engine/__init__.py`,
  `backend/tests/integrations/engine/test_fields.py`.
- **Pruebas:** `test_AC_ENG_09_field_spec_keeps_declared_attributes`,
  `test_RF_ENG_06_field_spec_rejects_forbidden_combinations` (parametrizado: `secret` fuera de `STRING`, `pattern`
  inválido, `max_length` fuera de 1…2048, `choices` vacías o repetidas, `min_value > max_value`, `decimal_places`
  fuera de 0…6), `test_RF_ENG_06_decimal_bounds_are_never_float`, `test_RF_ENG_06_field_issue_carries_no_value`.

### T-ENG-09 — `FieldSchema`
- **AC:** AC-ENG-09 (el esquema conserva secciones y orden). RF-ENG-06; Q-329; design §3.6 (invariantes de `FieldSchema`).
  **Zona roja:** sí. **Depende:** T-ENG-08. **DoR:** lista.
- **Archivos:** `engine/fields.py` (`FieldSchema`), `engine/__init__.py`,
  `backend/tests/integrations/engine/test_field_schema.py`.
- **Fuera:** la regla "`branch_link` vacío sin `POS_MANAGEMENT`" es del registry (`T-ENG-15`).
- **Pruebas:** `test_AC_ENG_09_schema_keeps_sections_and_order`,
  `test_RF_ENG_06_schema_rejects_duplicates_over_32_and_secret_outside_credentials`,
  `test_RF_ENG_06_credentials_section_only_admits_string_and_choice` (Q-329).

### T-ENG-10 — `run_operation`: log, envoltura y `invalid_provider_response`
- **AC:** AC-ENG-25 (excepción ajena en una operación mutante → `ProviderUnknown(adapter_error)` con alerta; en una
  lectura se propaga), AC-ENG-33 (todo `ContractValueError` que sale del gancho → `ProviderUnknown(invalid_provider_response)`
  con alerta, en lecturas y escrituras). RN-ENG-05, RN-ENG-08; RNF-ENG-02; Q-310, Q-327 a); design §3.4 pasos 3 y 6,
  §3.11. **Zona roja:** sí. **Depende:** T-ENG-02. **DoR:** lista.
- **Archivos:** `engine/operations.py` (`run_operation`; las postcondiciones llegan con `T-ENG-12`, `T-ENG-31`, `T-ENG-13` y `T-ENG-32`),
  `backend/tests/integrations/engine/test_operations.py`.
- **Pruebas:** `test_AC_ENG_25_foreign_exception_in_mutating_becomes_unknown_with_alert`,
  `test_AC_ENG_25_foreign_exception_in_read_propagates`,
  `test_AC_ENG_33_contract_value_error_in_hook_becomes_invalid_provider_response` (lectura y escritura),
  `test_RNF_ENG_02_provider_operation_log_fields`, `test_RNF_ENG_02_idempotency_key_is_not_redacted`,
  `test_RN_ENG_08_alert_frames_without_exception_message`, `test_RN_ENG_05_idempotency_conflict_logs_alert`.

### T-ENG-11 — `BaseAdapter`: atributos, construcción y `test_connection`
- **AC:** AC-ENG-10 (`ProviderAuthError` → `AUTH_INVALID`; `ProviderUnavailable`/`ProviderRateLimited` → `UNREACHABLE`,
  con su `reason`), AC-ENG-16 (`test_connection` en un adaptador sin capacidades), AC-ENG-31 (valor por defecto de
  `provider_idempotency_value`). RN-ENG-02, RN-ENG-03, RN-ENG-06;
  RF-ENG-03, RF-ENG-06 (`validate_fields`), RF-ENG-07; Q-425 de 04; ADR-0012; design §3.4. **Zona roja:** sí.
  **Depende:** T-ENG-06, T-ENG-07, T-ENG-09, T-ENG-10. **DoR:** lista.
- **Archivos:** `engine/adapter.py` (atributos de clase de §3.4, `__init_subclass__` que impide redefinir un método
  plantilla, `__init__(context)`, `test_connection`, `validate_fields` y `provider_idempotency_value` por defecto,
  chequeo de capacidad común), `engine/__init__.py`, `backend/tests/integrations/engine/stubs.py` (adaptador de prueba
  mínimo con ganchos que registran y fallan si se usan), `backend/tests/integrations/engine/test_adapter_base.py`.
- **Pruebas:** `test_AC_ENG_16_test_connection_without_capabilities`, `test_AC_ENG_10_auth_error_becomes_auth_invalid`,
  `test_AC_ENG_10_unavailable_or_rate_limited_becomes_unreachable`, `test_RF_ENG_07_other_errors_propagate`,
  `test_RN_ENG_02_subclass_cannot_override_a_template`, `test_AC_ENG_31_default_provider_idempotency_value_is_identity`,
  `test_RF_ENG_06_validate_fields_default_is_empty`, `test_RN_ENG_03_constructor_requires_integration_context`.

### T-ENG-12 — Métodos plantilla de consulta de cobros
- **AC:** AC-ENG-16 (`PAYMENT_STATUS`), AC-ENG-18 (`get_charge` devuelve el monto y la moneda reportados). RN-ENG-02,
  RN-ENG-11, RN-ENG-13, RN-ENG-14, RN-ENG-16; RF-ENG-03; design §3.4 pasos 1, 2, 5. **Zona roja:** sí (estados del cobro).
  **Depende:** T-ENG-05, T-ENG-11. **DoR:** lista.
- **Archivos:** `engine/adapter.py` (`get_charge`, `find_charge`; `test_connection` pasa a usar las piezas comunes),
  `engine/operations.py` (tipo del resultado y referencia pedida), `engine/values.py` y `engine/dto/charges.py`
  (`require_external_reference`, una sola regla para los tres usos), `engine/__init__.py`, `backend/tests/integrations/engine/stubs.py`,
  `backend/tests/integrations/engine/{test_capability_enforcement,test_charge_templates}.py`.
- **Pruebas:** `test_AC_ENG_16_charge_capabilities_enforced_before_hook` (parametrizado),
  `test_AC_ENG_18_templates_return_what_the_hook_reports`, `test_RF_ENG_03_bad_reference_rejected_before_hook`,
  `test_RF_ENG_03_get_and_find_postconditions_raise_adapter_contract_error`.

### T-ENG-31 — Métodos plantilla de cobro que escriben
- **AC:** AC-ENG-02, AC-ENG-16 (`QR_PAYMENT`, `POS_PAYMENT`, `CANCEL_CHARGE`, `REFUND`), AC-ENG-17 (`refund`), AC-ENG-18
  (moneda no declarada), AC-ENG-19 (vencimiento fuera de rango), AC-ENG-20 (`amount=None`), AC-ENG-24 (postcondición de
  `cancel_charge`). RN-ENG-02, RN-ENG-06, RN-ENG-11, RN-ENG-13, RN-ENG-14, RN-ENG-15, RN-ENG-16, RN-ENG-19; RF-ENG-03;
  Q-330, Q-331; design §3.4 pasos 1, 2, 5. **Zona roja:** sí (dinero, estados del cobro). **Depende:** T-ENG-12. **DoR:** lista.
- **Archivos:** `engine/adapter.py` (`create_charge`, `cancel_charge`, `refund`), `engine/operations.py` (postcondición de
  `cancel_charge`), `backend/tests/integrations/engine/stubs.py`,
  `backend/tests/integrations/engine/{test_capability_enforcement,test_charge_templates}.py`.
- **Pruebas:** `test_AC_ENG_02_refund_without_capability_never_calls_hook_nor_network` (transporte que falla si se usa),
  `test_AC_ENG_16_charge_capabilities_enforced_before_hook` (suma sus capacidades),
  `test_AC_ENG_17_refund_rejects_bad_amounts_before_hook`, `test_AC_ENG_20_refund_none_fails_before_hook`,
  `test_AC_ENG_18_undeclared_currency_rejected_before_hook`, `test_AC_ENG_19_expiration_out_of_range_rejected_before_hook`,
  `test_AC_ENG_24_cancel_postcondition_by_status` (parametrizado: cerrado → resultado; pagado/devuelto → `charge_not_cancelable`;
  `UNKNOWN` → `ProviderUnknown`; `PENDING` → resultado), `test_RN_ENG_06_bad_idempotency_key_rejected_before_hook`,
  `test_RN_ENG_11_bad_result_of_a_mutation_is_unknown` (incluye otro `provider_ref` al cancelar, Q-330),
  `test_RN_ENG_16_refund_returns_the_reported_amount` (Q-331).

### T-ENG-13 — Métodos plantilla de webhooks
- **AC:** AC-ENG-16 (`WEBHOOKS`), AC-ENG-22 (`verify_webhook` exige `bytes` y `now` *aware* UTC). RN-ENG-09, RN-ENG-13;
  RF-ENG-03; design §3.4 pasos 1, 2, 5. **Zona roja:** sí (webhooks). **Depende:** T-ENG-31. **DoR:** lista.
- **Archivos:** `engine/adapter_core.py` (nuevo: recibe de `adapter.py`, sin cambios de comportamiento, los atributos de
  clase, la construcción, `require_capability` y la llamada a `run_operation`), `engine/adapter.py` (`verify_webhook`,
  `parse_webhook`), `engine/operations.py` (postcondición de `verify_webhook`), `backend/tests/integrations/engine/stubs.py`,
  `backend/tests/integrations/engine/{test_adapter_base,test_capability_enforcement,test_webhook_templates}.py`.
- **Pruebas:** `test_AC_ENG_16_charge_capabilities_enforced_before_hook` pasa a `test_AC_ENG_16_capabilities_enforced_before_hook`
  y suma `WEBHOOKS`, `test_AC_ENG_22_verify_webhook_requires_bytes_and_aware_now`,
  `test_RN_ENG_09_header_keys_are_lowercased`, `test_RN_ENG_09_ambiguous_or_bad_headers_rejected_before_hook`,
  `test_RN_ENG_09_verify_webhook_fails_closed` (un gancho que devuelve `False` no verifica), `test_RN_ENG_09_parse_webhook_*`.
- **Fuera:** `POS_MANAGEMENT` (`T-ENG-32`).
- **DoD extra:** `adapter.py` ≤ ~300 líneas.

### T-ENG-32 — Métodos plantilla de `POS_MANAGEMENT`
- **AC:** AC-ENG-12 (sin `POS_MANAGEMENT` → `CapabilityNotSupported` sin red), AC-ENG-16 (`POS_MANAGEMENT`), AC-ENG-30 (tope
  `list_limit` y filtro por `store_ref` como postcondición del motor). RN-ENG-12, RN-ENG-13; RF-ENG-03; Q-316; design §3.3
  ("mutante"), §3.4. **Zona roja:** sí. **Depende:** T-ENG-13. **DoR:** lista.
- **Archivos:** `engine/adapter_pos.py` (`list_stores`, `list_pos`, `ensure_store`, `ensure_pos`, como mixin sobre
  `adapter_core.py`), `engine/adapter.py` (hereda el mixin), `engine/adapter_core.py` (`require_ref`, que
  ahora comparten los dos), `engine/operations.py` (postcondiciones de `list_*`),
  `backend/tests/integrations/engine/stubs.py`,
  `backend/tests/integrations/engine/{test_capability_enforcement,test_pos_templates}.py`.
- **Pruebas:** `test_AC_ENG_12_list_stores_without_pos_management_never_calls_hook`,
  `test_AC_ENG_16_capabilities_enforced_before_hook` (suma `POS_MANAGEMENT`),
  `test_AC_ENG_30_list_over_limit_is_too_many_resources`, `test_AC_ENG_30_list_pos_with_store_ref_rejects_other_store`,
  `test_RN_ENG_12_foreign_exception_in_ensure_becomes_unknown`.
- **DoD extra:** `adapter_pos.py` ≤ ~120 líneas (división de "Convenciones").

### T-ENG-14 — `ProviderRegistry` y `registry_override`
- **AC:** AC-ENG-01, AC-ENG-29 (`get` de un código no registrado → `ProviderNotRegistered`; `codes()` exacto). RN-ENG-01;
  RF-ENG-01; design §3.8, §3.12 filas 2 y 20. **Zona roja:** sí. **Depende:** T-ENG-11. **DoR:** lista.
- **Archivos:** `engine/registry.py` (`register` con código `^[a-z][a-z0-9_]{1,31}$` único y subclase de `BaseAdapter`,
  `get`, `codes`, `get_registry` y `replace_registry`, interno para `T-ENG-16` y los tests), `engine/__init__.py`, `backend/tests/fakes/engine.py` (`registry_override(*clases)`),
  `backend/tests/integrations/engine/test_registry.py`.
- **Fuera:** la validación completa de la clase (`T-ENG-15`) y la carga desde settings (`T-ENG-16`).
- **Pruebas:** `test_AC_ENG_01_get_returns_registered_class`, `test_AC_ENG_01_duplicate_code_rejected`,
  `test_AC_ENG_29_get_unknown_raises_provider_not_registered`, `test_AC_ENG_29_codes_returns_exactly_registered`,
  `test_RN_ENG_01_invalid_code_rejected` (incluye > 32 caracteres), `test_RN_ENG_01_non_adapter_class_rejected`.

### T-ENG-15 — Validación de la clase al registrar
- **AC:** AC-ENG-15. RN-ENG-02, RN-ENG-09, RN-ENG-13, RN-ENG-14, RN-ENG-15; RF-ENG-06; RNF-ENG-01; design §3.8 (lista de
  rechazos). **Zona roja:** sí. **Depende:** T-ENG-32, T-ENG-14. **DoR:** lista.
- **Archivos:** `engine/registry.py` (validación de una clase de adaptador), `backend/tests/integrations/engine/stubs.py`,
  `backend/tests/integrations/engine/test_registry_validation.py`.
- **Pruebas:** `test_AC_ENG_15_charge_capability_without_payment_status_rejected_naming_class` (`QR_PAYMENT` y
  `POS_PAYMENT`), `test_RN_ENG_13_missing_hook_of_declared_capability_rejected`,
  `test_RN_ENG_14_charge_capability_without_currencies_or_expiration_rejected`,
  `test_RN_ENG_09_webhooks_without_max_age_rejected`, `test_RF_ENG_06_branch_link_without_pos_management_rejected`,
  `test_RN_ENG_02_capabilities_must_be_frozenset_of_capability`, `test_RNF_ENG_01_bad_http_timeouts_or_list_limit_rejected`.

### T-ENG-16 — Carga desde settings, `ready()` y flag del Fake
- **AC:** AC-ENG-01 (un duplicado en la lista hace fallar el inicio), AC-ENG-15 (el inicio falla nombrando el
  adaptador), AC-ENG-29 (adaptador sin *feature flag* → el inicio falla). RN-ENG-01, RN-ENG-10; RF-ENG-01; Q-318;
  design §3.8, §10. **Zona roja:** sí (settings). **Depende:** T-ENG-15. **DoR:** lista.
- **Archivos:** `engine/loading.py` (`load_providers()`; único archivo del motor que importa Django),
  `apps/integrations/apps.py` (`ready()`: `load_providers()` y después `require_keyring()`),
  `config/settings/base.py` (`INTEGRATIONS_PROVIDERS: tuple[str, ...] = ()`), `config/settings/test.py` (`()`),
  `apps/common/feature_flags.py` (`INTEGRATIONS_PROVIDER_FAKE`), `backend/tests/integrations/engine/test_loading.py`.
- **Fuera:** la ruta del Fake en `dev.py` (`T-ENG-17`); "fake en `prod`" y provider apagado siguen en 04 (`checks.py`,
  Q-422).
- **Pruebas:** `test_AC_ENG_29_adapter_without_flag_fails_start`, `test_AC_ENG_15_invalid_adapter_fails_start_naming_class`
  (`ImproperlyConfigured`), `test_AC_ENG_01_duplicate_path_fails_start`, `test_RF_ENG_01_bad_path_fails_start`,
  `test_RF_ENG_01_registry_replaced_only_after_full_load`, `test_RF_ENG_01_ready_loads_providers_before_keyring`.
- **DoD extra:** el arranque de `manage.py`, gunicorn y Celery sigue en verde con la lista vacía (`DC up --wait`).

### T-ENG-17 — Fake I: clase, esquema, `FakeWorld` y conexión
- **AC:** AC-ENG-10 (`CONNECTED` con la cuenta configurada, `AUTH_INVALID` o `UNREACHABLE` con su `reason`; sin
  credenciales en ninguna representación), AC-ENG-11 (`test_connection` no registra mutaciones; nivel Fake),
  AC-ENG-27 (el adaptador lee `account_id` del contexto). RF-ENG-05, RF-ENG-07; Q-332; design §3.4 paso 5, §3.9 (clase por defecto,
  estado, registro de operaciones, modo dev). **Zona roja:** sí (adaptador, settings). **Depende:** T-ENG-16.
  **DoR:** lista.
- **Archivos:** `apps/integrations/providers/__init__.py` (vacío), `apps/integrations/providers/fake/__init__.py`,
  `apps/integrations/providers/fake/adapter.py` (`FakeAdapter`: atributos, esquema por defecto, `_test_connection`;
  sin capacidades ni vínculo todavía),
  `apps/integrations/providers/fake/world.py` (`FakeWorld`: guiones, `operations`, `reset()`),
  `config/settings/dev.py` (`INTEGRATIONS_PROVIDERS` con el Fake), `env.example` e `infra/docker-compose.yml`
  (`FEATURE_INTEGRATIONS_PROVIDER_FAKE`: documentarla y fijarla en `"false"` en los servicios), `backend/tests/integrations/engine/fake/__init__.py`,
  `backend/tests/integrations/engine/fake/conftest.py` (`reset()` *autouse*),
  `backend/tests/integrations/engine/fake/test_fake_connection.py`; y, por Q-332, `engine/adapter.py`
  y `engine/operations.py` (`test_connection` acepta del gancho solo `CONNECTED`) y `backend/tests/integrations/engine/test_adapter_base.py`.
- **Pruebas:** `test_AC_ENG_10_fake_connection_outcomes` (parametrizado por resultado y cuenta),
  `test_AC_ENG_10_connection_status_never_contains_credentials` (`repr`, log, serialización),
  `test_AC_ENG_11_fake_test_connection_records_no_mutation`, `test_AC_ENG_27_account_id_of_context_does_not_change_the_answer`,
  `test_RF_ENG_05_dev_tokens_without_script` (`fake-auth-invalid…`, `fake-unreachable…`), `test_RF_ENG_05_world_reset`,
  `test_RF_ENG_07_returned_failure_is_a_contract_error`.
- **DoD extra:** solo valores sintéticos; `DC up --wait` arranca en dev con el Fake registrado.

### T-ENG-18 — Fake II: variantes y esquema por el registry
- **AC:** AC-ENG-09 (el núcleo lee por el registry un campo secreto obligatorio y uno no secreto con formato; el dato
  del vínculo es de `T-ENG-21`), AC-ENG-16 (un caso por capacidad faltante con el Fake). RN-ENG-02, RN-ENG-13;
  RF-ENG-05, RF-ENG-06; design §3.9 (variantes). **Zona roja:** sí. **Depende:** T-ENG-17. **DoR:** lista.
- **Archivos:** `providers/fake/variants.py` (`fake_adapter_class(**overrides)`),
  `backend/tests/integrations/engine/fake/{test_fake_variants,test_fake_schema}.py`.
- **Pruebas:** `test_AC_ENG_16_fake_missing_each_capability_never_invokes_hook` (parametrizado por las siete: cada caso usa
  una variante que declara las otras seis, sin registrarla, porque al Fake le faltan sus ganchos),
  `test_AC_ENG_09_fake_schema_read_through_registry`, `test_RF_ENG_05_variant_classes_are_fixed_and_registrable`,
  `test_AC_ENG_09_schema_of_a_variant_read_through_registry`, `test_RF_ENG_05_variant_is_validated_by_the_registry`,
  `test_RF_ENG_05_unknown_declaration_is_rejected`.

### T-ENG-19 — Fake III: crear, consultar y buscar cobros
- **AC:** AC-ENG-06, AC-ENG-18 (Fake solo `ARS`; monto reportado distinto del pedido), AC-ENG-19 (rango del Fake;
  vencimiento propio *aware* UTC), AC-ENG-21, AC-ENG-25 (misma clave con otro cuerpo → `idempotency_conflict`, no
  `retryable`, con alerta), AC-ENG-34 (variante que exige `pos_ref` para `QR`). RN-ENG-06, RN-ENG-11, RN-ENG-14,
  RN-ENG-15; RF-ENG-05; Q-306, Q-325 a), Q-333 a); design §3.9. **Zona roja:** sí (dinero). **Depende:** T-ENG-18. **DoR:** lista.
- **Archivos:** `providers/fake/adapter.py` (`_create_charge`, `_get_charge`, `_find_charge`), `providers/fake/world.py`
  (cobros por `provider_ref`, índices por `external_reference` y valor de idempotencia, guiones de timeout ambiguo
  "creó"/"no creó"; respuesta simulada como `dict` con el campo marcador de AC-ENG-23),
  `providers/fake/variants.py` (exigir `pos_ref` para `QR`: atributo nuevo del Fake y su clave en `Declarations`),
  `engine/adapter.py` (solo el docstring de `_find_charge`, Q-333),
  `backend/tests/integrations/engine/fake/{test_fake_charges,test_fake_variants}.py`.
- **Declara:** `QR_PAYMENT`, `POS_PAYMENT`, `PAYMENT_STATUS`, `supported_currencies` y `charge_expiration`.
- **Pruebas:** `test_AC_ENG_06_retry_with_same_key_after_ambiguous_timeout_returns_same_result`,
  `test_AC_ENG_18_ars_only_fake_rejects_usd_without_calls`, `test_AC_ENG_18_reported_amount_differs_from_requested`
  (`create_charge` y `get_charge`), `test_AC_ENG_19_out_of_range_expiration_rejected_without_calls`,
  `test_AC_ENG_19_fake_own_expiration_is_aware_utc`, `test_AC_ENG_21_find_charge_after_ambiguous_timeout` (creó / no creó),
  `test_AC_ENG_25_same_key_other_body_is_idempotency_conflict_with_alert`, `test_AC_ENG_34_fake_requires_pos_ref_for_qr`,
  `test_RN_ENG_11_find_charge_with_several_matches_is_ambiguous`, `test_RN_ENG_06_same_key_at_once_creates_one_charge`.

### T-ENG-20 — Fake IV: cancelar, datos inválidos y excepción ajena
- **AC:** AC-ENG-24 (Fake), AC-ENG-25 (excepción ajena del Fake en mutante y en lectura), AC-ENG-33 (Fake que reporta
  `1500.001`, `0.00` o vencimiento sin zona; `1500.5` → `1500.50`). RN-ENG-05, RN-ENG-06, RN-ENG-11, RN-ENG-19; RF-ENG-05;
  Q-311, Q-324, Q-327 a); design §3.5, §3.9. **Zona roja:** sí (dinero, estados de cobro). **Depende:** T-ENG-19. **DoR:** lista.
- **Archivos:** `providers/fake/adapter.py` (`_cancel_charge`; un monto o una fecha ilegible es `invalid_provider_response`),
  `providers/fake/world.py` (cancelación; claves de idempotencia por operación; qué guion admite cada operación),
  `engine/adapter.py` (solo el docstring de `find_charge`, Q-333),
  `backend/tests/integrations/engine/fake/{helpers,test_fake_cancel,test_fake_charges,test_fake_invalid_provider_data}.py`.
- **Declara:** `CANCEL_CHARGE`.
- **Pruebas:** `test_AC_ENG_24_cancel_closed_charge_returns_current`, `test_AC_ENG_24_cancel_paid_or_refunded_is_not_cancelable`,
  `test_AC_ENG_24_cancel_unknown_raises_provider_unknown`, `test_RN_ENG_11_cancel_after_ambiguous_timeout` (canceló / no canceló),
  `test_AC_ENG_33_invalid_reported_data_is_invalid_provider_response` (lectura y escritura; alerta; sin redondeo),
  `test_AC_ENG_33_reported_1500_5_becomes_1500_50`, `test_AC_ENG_25_fake_foreign_exception_mutating_vs_read`,
  `test_RF_ENG_05_rejection_script`.
- **Fuera:** devoluciones (`T-ENG-33`).

### T-ENG-33 — Fake: devoluciones
- **AC:** AC-ENG-20. RN-ENG-06, RN-ENG-11, RN-ENG-14, RN-ENG-16; RF-ENG-05, RF-ENG-08; Q-304, Q-305, Q-331; design §3.9.
  **Zona roja:** sí (dinero, devoluciones). **Depende:** T-ENG-20. **DoR:** lista.
- **Archivos:** `providers/fake/adapter.py` (`_refund`; devoluciones en el `ChargeResult`), `providers/fake/world.py`
  (devoluciones del cobro, monto devolvible, estado del cobro después de devolver; campo marcador de AC-ENG-23),
  `backend/tests/integrations/engine/fake/{helpers,test_fake_charges,test_fake_invalid_provider_data,test_fake_refunds}.py`.
- **Declara:** `REFUND`.
- **Pruebas:** `test_AC_ENG_20_refund_none_fails_without_calls`, `test_AC_ENG_20_refund_reflected_in_get_charge`,
  `test_AC_ENG_20_refund_over_refundable_is_rejected`; misma clave sin segunda devolución, timeout ambiguo (devolvió / no
  devolvió), monto informado distinto del pedido (Q-331) y dos hilos a la vez sin pasarse del saldo.

### T-ENG-21 — Fake V: Stores y POS
- **AC:** AC-ENG-09 (dato del vínculo, leído por el registry), AC-ENG-12 (con `POS_MANAGEMENT`: referencia y nombre, sin efectos), AC-ENG-13, AC-ENG-14, AC-ENG-30 (filtro
  por Store y tope con el Fake). RN-ENG-12; RF-ENG-03, RF-ENG-05; Q-301, Q-316; design §3.9, §4.4. **Zona roja:** sí.
  **Depende:** T-ENG-33. **DoR:** lista.
- **Archivos:** `providers/fake/pos.py` (Stores/POS por `external_key`, consulta de existencia guionable, lógica de los
  cuatro ganchos), `providers/fake/adapter.py` (`_list_stores`, `_list_pos`, `_ensure_store`, `_ensure_pos` delegan en
  `pos.py`), `providers/fake/world.py` (engancha el directorio de `pos.py` y su `reset()`),
  `backend/tests/integrations/engine/fake/test_fake_pos.py`.
- **Declara:** `POS_MANAGEMENT` y el campo `location` del vínculo. Una variante sin la capacidad también cambia el esquema.
- **Pruebas:** `test_AC_ENG_09_fake_branch_link_read_through_registry`, `test_AC_ENG_12_list_stores_returns_refs_and_names_without_effects`,
  `test_AC_ENG_13_ensure_store_reuses_existing_unchanged`, `test_AC_ENG_14_ensure_pos_of_other_store_is_mismatch_without_mutation`,
  `test_AC_ENG_14_existence_check_failure_creates_nothing` (timeout → `ProviderUnavailable`; ambigua → `ProviderUnknown`),
  `test_AC_ENG_30_list_pos_filters_by_store`, `test_AC_ENG_30_fake_over_limit_is_too_many_resources`.

### T-ENG-22 — Fake VI: webhooks firmados
- **AC:** AC-ENG-22 (byte alterado o aviso más viejo que la tolerancia → `WebhookVerificationError`; reenvío → misma
  `dedup_key`, sin estado). RN-ENG-09, RN-ENG-17 (parcial: `dedup_key`); RF-ENG-09; Q-307; design §3.9 (webhooks), §7.
  **Zona roja:** sí (webhooks). **Depende:** T-ENG-21. **DoR:** lista.
- **Archivos:** `providers/fake/webhooks.py` (HMAC-SHA256 sobre `timestamp + "." + raw_body`, `hmac.compare_digest`,
  `x-fake-signature`/`x-fake-timestamp`, armado y parseo con campo marcador), `providers/fake/adapter.py`
  (`_verify_webhook`, `_parse_webhook`), `backend/tests/integrations/engine/fake/test_fake_webhooks.py`.
- **Declara:** `WEBHOOKS` y `webhook_max_age`.
- **Pruebas:** `test_AC_ENG_22_altered_byte_rejected`, `test_AC_ENG_22_older_than_tolerance_rejected`,
  `test_AC_ENG_22_resent_event_same_dedup_key_without_state`, `test_RN_ENG_09_unparseable_body_is_webhook_unparseable`.
- **Fuera:** qué hace el núcleo con el aviso (persistir, descartar por cuenta) es de SPEC-07.

### T-ENG-23 — Cuerpo crudo ausente y `check_event_account` (soporte de RN-ENG-17)
- **AC:** AC-ENG-23 (el marcador de la respuesta simulada no aparece en ningún campo ni `repr` de `ChargeResult`,
  `RefundResult` ni `ProviderEvent`). RN-ENG-17 (**parcial, solo soporte**), RN-ENG-18; Q-320, Q-323; design §2.1 fila
  RN-ENG-17, §4.5. **Zona roja:** sí. **Depende:** T-ENG-22. **DoR:** lista.
- **Archivos:** `engine/events.py` (`EventAccountCheck`, `check_event_account`, puro), `engine/__init__.py`,
  `backend/tests/integrations/engine/fake/test_no_raw_body.py`, `backend/tests/integrations/engine/test_event_account.py`.
- **Pruebas:** `test_AC_ENG_23_marker_absent_from_charge_refund_event_and_repr`,
  `test_RN_ENG_17_check_event_account_cases` (cuatro casos; **soporte**, no verifica la regla).
- **Fuera:** el descarte con alerta de un aviso de otra cuenta y el proceso con alerta sin cuenta conocida (hueco
  H-11): no tienen AC en 03 y los ejecuta SPEC-07. Esta tarea no los da por cubiertos.

### T-ENG-24 — Clasificación HTTP de errores
- **AC:** AC-ENG-04 (503 en lectura → `ProviderUnavailable` `retryable`; 401 → `ProviderAuthError` no `retryable`),
  AC-ENG-25 (timeout de lectura → `ProviderUnavailable(timeout)`), AC-ENG-32 (tabla lectura/escritura). RN-ENG-05,
  RN-ENG-07, RN-ENG-11, RN-ENG-18; Q-326 a); ADR-0013 (clasificación); design §3.7. **Zona roja:** sí. **Depende:**
  T-ENG-02. **DoR:** lista.
- **Archivos:** `engine/http/__init__.py`, `engine/http/errors.py` (estado/excepción + `mutating` → error de la taxonomía;
  `Retry-After` en segundos o fecha HTTP; helper de 4xx por defecto: 400/422 → validación, 401/403 → auth, 404 → no
  encontrado, otro → rechazo), `backend/tests/integrations/engine/http/__init__.py`,
  `backend/tests/integrations/engine/http/test_error_mapping.py`.
- **Pruebas:** `test_AC_ENG_04_read_503_is_unavailable_and_retryable`, `test_AC_ENG_04_401_is_auth_error_not_retryable`,
  `test_AC_ENG_32_write_5xx_is_unknown_not_retryable` (500, 502, 503, 504), `test_AC_ENG_32_write_timeout_after_send_is_unknown`,
  `test_AC_ENG_32_connect_error_before_send_is_connection_failed`, `test_AC_ENG_25_read_timeout_is_unavailable_timeout`,
  `test_RN_ENG_07_retry_after_seconds_and_http_date`, `test_RN_ENG_18_httpx_message_is_discarded`.
- **Fuera:** el código "no procesado" de Mercado Pago (H-03, S-001) lo traduce su adaptador en SPEC-05.

### T-ENG-25 — `EngineHttpClient`
- **AC:** AC-ENG-08 (sin timeouts el cliente no se construye), AC-ENG-26 (503 o 429 → un solo pedido; `ProviderUnavailable`
  o `ProviderRateLimited` con `retry_after`). RN-ENG-07, RN-ENG-18, RN-ENG-20; RNF-ENG-01; ADR-0013; design §3.1, §7
  (HTTP). **Zona roja:** sí. **Depende:** T-ENG-03, T-ENG-14 (crea `backend/tests/fakes/engine.py`, que esta tarea
  también edita), T-ENG-24. **DoR:** lista.
- **Archivos:** `engine/http/client.py` (`EngineHttpClient.request(...)`, `HttpTimeouts` → `httpx.Timeout`, sin
  reintentos ni redirecciones, tope de 1 MiB, `EngineResponse` sin cuerpo en `repr`), `engine/__init__.py`,
  `backend/tests/fakes/engine.py` (`http_transport(transport)`),
  `backend/tests/integrations/engine/http/{test_client_config,test_no_retries}.py`.
- **Pruebas:** `test_AC_ENG_08_client_without_timeouts_fails`, `test_AC_ENG_26_503_sends_one_request`,
  `test_AC_ENG_26_429_sends_one_request_with_retry_after`, `test_RN_ENG_07_redirects_not_followed`,
  `test_RN_ENG_18_body_over_1_mib_is_response_unreadable`, `test_RN_ENG_18_engine_response_repr_has_no_body`.

### T-ENG-26 — Pedidos que escriben y log `provider_request`
- **AC:** AC-ENG-04 (lectura con 503 a través del cliente), AC-ENG-32 (5xx o timeout después de enviar en un pedido que
  escribe → `ProviderUnknown`, un solo pedido; error de conexión antes de enviar → `ProviderUnavailable(connection_failed)`).
  RN-ENG-05, RN-ENG-08, RN-ENG-11; RNF-ENG-02; Q-326 a); design §3.11. **Zona roja:** sí. **Depende:** T-ENG-25.
  **DoR:** lista.
- **Archivos:** `engine/http/logging.py` (`integrations.provider_request`), `engine/http/client.py` (emite el log;
  `mutating` por método o explícito), `backend/tests/integrations/engine/http/{test_write_ambiguity,test_provider_request_log}.py`.
- **Pruebas:** `test_AC_ENG_32_write_5xx_through_client_is_unknown_with_one_request`,
  `test_AC_ENG_32_write_read_timeout_is_unknown`, `test_AC_ENG_32_connect_error_is_connection_failed`,
  `test_AC_ENG_04_read_503_through_client_is_unavailable`, `test_RNF_ENG_02_request_log_has_route_template_only`
  (sin URL, query, headers ni cuerpo), `test_RNF_ENG_02_explicit_mutating_false_for_post_search`.

### T-ENG-27 — Suite de contrato y harness del Fake
- **AC:** AC-ENG-09 (falla si un adaptador registrado no declara su esquema), AC-ENG-11, AC-ENG-12, AC-ENG-13, AC-ENG-22,
  AC-ENG-23 (casos de la suite), AC-ENG-31. RN-ENG-06, RN-ENG-12, RN-ENG-21; design §9 (fila "Contrato"). **Zona roja:**
  sí (adaptadores). **Depende:** T-ENG-23. **DoR:** lista.
- **Archivos:** `backend/tests/integrations/contract/__init__.py`, `backend/tests/integrations/contract/harnesses.py`
  (un harness por código; el del Fake), `backend/tests/integrations/contract/cases.py`,
  `backend/tests/integrations/contract/test_contract.py` (parametrizado por `settings.INTEGRATIONS_PROVIDERS` ∪ `{fake}`).
- **Pruebas:** `test_AC_ENG_09_every_registered_adapter_declares_valid_schema`,
  `test_AC_ENG_11_test_connection_twice_same_result_without_mutation`, `test_AC_ENG_31_provider_idempotency_value_is_deterministic`,
  `test_AC_ENG_12_list_stores_has_no_effects`, `test_AC_ENG_13_ensure_existing_resource_is_reused`,
  `test_AC_ENG_22_altered_byte_signature_rejected`, `test_AC_ENG_23_raw_marker_absent`,
  `test_RN_ENG_21_registered_adapter_without_harness_fails`. Un caso de una capacidad no declarada se marca `skip` con
  motivo (spec §12), nunca pasa en silencio.

### T-ENG-28 — Regla de arquitectura: frontera del motor
- **AC:** AC-ENG-03 (nada fuera de `providers/` importa `providers/*`; `engine/` no importa `models`, `services`,
  `selectors`, `api`, `domain` de `integrations`, ni `django.db`, ni `providers`; `django.*` solo en `engine/loading.py`;
  `httpx` solo en `engine/http/`), AC-ENG-07 (la regla de AC-PLT-31 alcanza a `engine/`). RN-ENG-04, RN-ENG-10;
  design §3.10. **Zona roja:** sí. **Depende:** T-ENG-16. **DoR:** lista.
- **Archivos:** `backend/tests/architecture/engine_rules.py`, `backend/tests/architecture/test_AC_ENG_03_engine_boundary.py`,
  `backend/tests/architecture/allowlists.py` (corrige el comentario de `ADAPTER_IMPORT_ALLOWLIST`: queda vacía, el
  registro es por settings), `backend/tests/architecture/synthetic/integrations/engine/` (casos sintéticos que violan la
  regla).
- **Pruebas:** `test_AC_ENG_03_engine_does_not_import_core_layers_or_providers`, `test_AC_ENG_03_django_only_in_loading`,
  `test_AC_ENG_03_httpx_only_in_engine_http`, `test_AC_ENG_03_rule_flags_synthetic_violations`,
  `test_AC_ENG_07_float_rule_scans_engine`.

### T-ENG-29 — Regla de arquitectura: red solo por el cliente del motor
- **AC:** AC-ENG-28. RN-ENG-03, RN-ENG-20; Q-317; ADR-0013; design §3.10 (`network_rules.py`). **Zona roja:** sí.
  **Depende:** T-ENG-17. **DoR:** lista.
- **Archivos:** `backend/tests/architecture/network_rules.py` (stdlib sin módulos de red, `apps.integrations.engine`, su
  propio paquete y `PROVIDER_SDK_ALLOWLIST`; detecta `importlib`/`__import__` con literal),
  `backend/tests/architecture/test_AC_ENG_28_provider_network.py`, `backend/tests/architecture/allowlists.py`
  (`PROVIDER_SDK_ALLOWLIST` vacía; cada entrada exige ADR), `backend/tests/architecture/synthetic/integrations/providers/`
  (casos sintéticos: `httpx`, `requests`, `socket`, `django.db`, import dinámico).
- **Pruebas:** `test_AC_ENG_28_providers_import_no_network_library_nor_sdk`, `test_AC_ENG_28_rule_flags_synthetic_violations`,
  `test_AC_ENG_28_rule_scans_fake_provider` (la regla no pasa en vacío), `test_RN_ENG_20_sdk_allowlist_entries_cite_adr`.

### T-ENG-30 — Gate de cobertura del motor (90 %)
- **AC:** — (RNF-ENG-03). Design §2.2 fila RNF-ENG-03, §10 (CI). **Zona roja:** sí (`scripts/**`). **Depende:**
  T-ENG-23, T-ENG-26, T-ENG-27. **DoR:** lista.
- **Archivos:** `scripts/coverage_thresholds.toml` (gate `integrations-engine` sobre el reporte del backend:
  `apps/integrations/engine/**` y `apps/integrations/providers/fake/**`, 90 % de líneas y ramas),
  `scripts/tests/test_AC_PLT_22_check_coverage.py` (fija el umbral nuevo).
- **Pruebas:** `test_RNF_ENG_03_engine_gate_is_90_lines_and_branches` (en `test_AC_PLT_22_check_coverage.py`); el job
  `coverage` de CI en verde con el gate nuevo.
- **DoD extra:** sin tocar `.github/workflows/` (el job ya lee el TOML); si el gate no pasa, se agregan tests en la
  tarea que corresponda, nunca se baja el umbral.

### T-ENG-34 — Tope total: `HttpTimeouts.operation`, máximo del motor y alcance por operación
- **AC:** AC-ENG-36 (primera parte: un adaptador con `operation` mayor que `MAX_OPERATION_TIME`, ≤ 0 o ausente, se
  rechaza al registrar). RNF-ENG-01 (1.0.9: el quinto valor de `HttpTimeouts` y el alcance por operación con su marca
  `write_sent`); ADR-0014; Q-334 a) (`MAX_OPERATION_TIME` = 30 s); design §3.5, §3.13 ("Declaración" y "Alcance").
  AC-ENG-08 no cambia: su test vigente se ajusta al quinto campo y sigue verificando lo mismo. AC-ENG-35 (cláusula de
  la operación anidada: la marca de una escritura anidada la ve la de afuera; y cláusula del error reintentable que
  lanza el adaptador después de un pedido posterior a una escritura). RN-ENG-05 (Q-335 a)): la conversión vive en el
  método plantilla, design §3.7 y §3.13 ("Cuándo cuenta una escritura", "Conversión tras una escritura"). **Zona roja:** sí. **Depende:** — (todo
  lo que toca está en `main`). **DoR:** lista (OK del dueño sobre la spec 1.0.9 y ADR-0014 aceptado, 2026-12-23).
- **Archivos:** `engine/values.py` (`HttpTimeouts.operation`, `MAX_OPERATION_TIME = timedelta(seconds=30)`; mensaje
  `http_timeouts.operation: …`), `engine/deadline.py` (nuevo: `operation_deadline(timeouts)`, `remaining()`,
  `note_write()`, `begin_request()`, `write_sent()`; un `ContextVar` con un `_Scope` (límite en `time.monotonic()` y una
  celda `_WriteMark` mutable con `pending` y `sent`); el alcance de más afuera crea la celda y los anidados la
  **reusan** (design §3.13, "Operaciones anidadas y la marca"); gana el límite más cercano; se restaura al salir),
  `engine/errors.py` (`ambiguous_after_write(error)`: `ProviderUnavailable`/`ProviderRateLimited` → `ProviderUnknown`
  con el mismo `reason` si está en la lista de `ProviderUnknown`, si no el de defecto; sin `httpx`),
  `engine/adapter_core.py` (`run_hook` envuelve `run_operation` en `operation_deadline(type(adapter).http_timeouts)` y le
  pasa el gancho envuelto: con `write_sent()`, un `IntegrationError` reintentable que salga del gancho se relanza como
  `ambiguous_after_write(error)` `from None`, **dentro** de `run_operation` para que `provider_operation` registre la
  clase final), `engine/__init__.py` (`MAX_OPERATION_TIME` en `__all__`). Tests: `backend/tests/integrations/engine/test_http_timeouts.py` (quinto campo y su rango),
  `…/engine/test_registry_validation.py` (rechazo al registrar), `…/engine/test_operation_deadline_scope.py` (nuevo), y
  los que construyen `HttpTimeouts` con cuatro valores y suman `operation`: `…/engine/http/helpers.py`,
  `backend/tests/logging/test_RN_ENG_18_http_library_loggers.py` y `backend/tests/integrations/api/test_connection_test_hang.py`
  (de #294).
- **Pruebas:** `test_AC_ENG_08_http_timeouts_require_four_positive_values` (vigente; ahora con `operation` válido en la
  base), `test_RNF_ENG_01_http_timeouts_operation_must_be_positive`, `test_AC_ENG_36_operation_over_engine_max_rejected`,
  `test_AC_ENG_36_registry_rejects_adapter_with_operation_over_max`, `test_RNF_ENG_01_engine_max_is_30_seconds`,
  `test_RNF_ENG_01_template_method_opens_operation_deadline` (dentro del gancho de un adaptador de `stubs.py` con
  `http_timeouts`, `remaining()` ≈ `operation` y `write_sent()` es `False`), `test_RNF_ENG_01_no_deadline_without_http_timeouts`
  (Fake/`None`), `test_RNF_ENG_01_nested_deadline_keeps_nearest_and_restores`,
  `test_RNF_ENG_01_write_sent_scoped_to_operation` (la marca no pasa a la operación siguiente ni existe sin alcance),
  `test_AC_ENG_35_nested_write_mark_visible_to_outer_operation` (una operación anidada llama `note_write()` y
  `begin_request()` y sale, también por excepción; después de `ContextVar.reset`, `write_sent()` es `True` en la de
  afuera y el límite vuelve a ser el de afuera), `test_RNF_ENG_01_write_counts_from_next_request` (`note_write()` solo
  no hace verdadero a `write_sent()`; `begin_request()` después sí),
  `test_AC_ENG_35_hook_raised_retryable_after_write_is_unknown` (parametrizado `ProviderUnavailable` y
  `ProviderRateLimited` con `retry_after`: el gancho de un adaptador de `stubs.py` anota una escritura, empieza otro
  pedido y lanza el error → `ProviderUnknown`, `retryable=False`, mismo `reason` o el de defecto, sin `retry_after`; el
  log `provider_operation` muestra `provider_unknown`),
  `test_RN_ENG_05_hook_retryable_after_only_the_write_unchanged` (el gancho anota la escritura y lanza
  `ProviderUnavailable` sin otro pedido: el "no procesado" de su propia respuesta, Q-326 a), no se convierte),
  `test_RN_ENG_05_non_retryable_after_write_unchanged` (un `ProviderValidationError` pasa igual),
  `test_RNF_ENG_01_deadline_restored_after_hook_raises`.
- **Fuera:** el cliente no consume todavía el tope (`T-ENG-35`); gunicorn (`T-ENG-36`); el `operation` de Mercado Pago
  (SPEC-05).
- **DoD extra:** `engine/deadline.py` sin `httpx` ni Django (la regla de frontera de `T-ENG-28` lo cubre); tests sin
  `sleep` real (el reloj se compara con tolerancia o se inyecta).

### T-ENG-35 — Cliente HTTP con tope total (`AsyncClient` bajo la interfaz síncrona)
- **AC:** AC-ENG-35. RNF-ENG-01 (1.0.9), RN-ENG-05, RN-ENG-07, RN-ENG-11, RN-ENG-18; Q-326 a); ADR-0013 y ADR-0014;
  design §3.13 ("Aplicación", "Event loop", "Clasificación", "Hook de test"). **Zona roja:** sí. **Depende:** T-ENG-34.
  **DoR:** lista (OK del dueño sobre la spec 1.0.9 y ADR-0014 aceptado, 2026-12-23; los tests usan su propio tope,
  chico). Q-335 a): el cliente anota las escrituras y marca el inicio de cada pedido; la conversión la hace `run_hook`
  (`T-ENG-34`), no el cliente. Esta tarea la prueba de punta a punta por el cliente (design §3.7 y §3.13 fila 4).
- **Archivos:** `engine/http/client.py` (al empezar cada pedido, `begin_request()`; después, `remaining()` o `operation`; con `≤ 0`, no llama al
  transporte, loguea y lanza el error "no salió" de la tabla de §3.13 según `write_sent()`; fases **declaradas**, sin
  recortar; `httpx.AsyncClient` en un *loop* nuevo con `asyncio.timeout(restante)`; cierre del *loop*: cancelar tareas
  pendientes, `shutdown_asyncgens()` y `loop.close()`, sin `asyncio.run`; nada de Django dentro de la corrutina;
  `TimeoutError` del tope → timeout después de enviar en cualquier fase; `ConnectError`/`ConnectTimeout`/`PoolTimeout`
  con `write_sent()` → `ProviderUnknown(timeout)`; `note_write()` al terminar una escritura que no fue "no
  salió"; *loop* ya corriendo → `AdapterContractError` sin enviar; `aiter_bytes` con el tope de 1 MiB;
  `replace_transport(httpx.AsyncBaseTransport | None)`; **no** convierte la fila 4: lanza la clase de la tabla vigente
  y la convierte `run_hook`), `engine/http/errors.py` (ayudante para "no salió" con y sin escritura previa; el resto de
  la tabla no cambia), `engine/adapter_core.py` (solo si hace falta ajustar el envoltorio de `T-ENG-34` para los
  caminos que prueba esta tarea; la regla no se duplica en el cliente), `backend/tests/fakes/engine.py` (`http_transport` con el tipo
  nuevo), `backend/tests/integrations/engine/http/test_client_config.py` (sus respuestas con `content=iter(...)`, un
  *stream* síncrono que `AsyncClient` no acepta, pasan a un iterable asíncrono o a `bytes`, sin cambiar lo que
  verifican), `backend/tests/integrations/engine/stubs.py` (adaptador de prueba con `http_timeouts` que hace dos pedidos
  en una operación, lectura+lectura y escritura+pedido), `backend/tests/integrations/engine/http/test_operation_deadline.py`
  (nuevo). Si al correr la suite aparece otro test con un *stream* síncrono o un transporte propio, se ajusta igual y
  se lista en el PR.
- **Pruebas:** `test_AC_ENG_35_dripping_read_ends_at_operation_deadline` (cuerpo asíncrono que manda un byte cada
  0,05 s con `read` de 1 s y tope de 0,3 s: termina en ≤ 0,3 s + tolerancia fija con `ProviderUnavailable(timeout)`),
  `test_AC_ENG_35_dripping_write_is_unknown_with_one_request`,
  `test_AC_ENG_35_exhausted_deadline_after_read_never_sent` (por un método plantilla: el segundo pedido no llega al
  transporte, `ProviderUnavailable(connection_failed)`),
  `test_AC_ENG_35_exhausted_deadline_after_write_is_unknown` (el primer pedido escribe y llega al transporte; el segundo,
  lectura o escritura, no llega: `ProviderUnknown(timeout)`, `retryable=False`),
  `test_AC_ENG_35_connect_error_after_write_is_unknown` (`ConnectError` en el segundo pedido tras una escritura),
  `test_AC_ENG_35_retryable_after_write_is_unknown` (Q-335 a), parametrizado: el segundo pedido sale y recibe 503 →
  `ProviderUnknown(provider_unknown)`, 429 con `Retry-After` → `ProviderUnknown(provider_unknown)` sin `retry_after`,
  timeout de lectura → `ProviderUnknown(timeout)`, cuerpo ilegible → `ProviderUnknown(response_unreadable)`; todos
  `retryable=False`, convertidos en `run_hook`),
  `test_AC_ENG_35_invalid_json_decoded_after_write_is_unknown` (el segundo pedido recibe 200 con un cuerpo que no es
  JSON; `request()` devuelve y el gancho llama `.json()` → `ProviderUnknown(response_unreadable)`, `retryable=False`),
  `test_AC_ENG_35_adapter_raised_retryable_after_write_is_unknown` (por el cliente: escritura, GET con 200 y después el
  gancho lanza `ProviderUnavailable` o `ProviderRateLimited` → `ProviderUnknown`, `retryable=False`),
  `test_AC_ENG_35_first_write_429_or_5xx_not_converted` (no bloqueante del `reviewer` sobre `0c5d56f`: el pedido que
  escribe recibe 429 → `ProviderRateLimited` con su `retry_after`; recibe 503 → `ProviderUnknown` por Q-326 a), no por la
  conversión; la escritura recién cuenta desde el pedido siguiente),
  `test_AC_ENG_35_nested_write_then_outer_503_is_unknown` (una operación anidada escribe; la de
  afuera hace después un GET con 503 → `ProviderUnknown`), `test_RN_ENG_05_retryable_before_any_write_unchanged`
  (sin escritura previa, el mismo 503 sigue siendo `ProviderUnavailable`),
  `test_RNF_ENG_01_write_not_sent_does_not_mark` (una escritura que falla con `ConnectError` no marca; el pedido
  siguiente da `connection_failed`), `test_AC_ENG_35_dripping_headers_also_cut` (el transporte demora la respuesta
  misma), `test_RNF_ENG_01_deadline_during_connect_of_write_is_unknown` (el transporte se demora antes de recibir el
  pedido, más que el tope: ambiguo, nunca `connection_failed`),
  `test_RNF_ENG_01_declared_connect_timeout_is_connection_failed` (`ConnectTimeout` con tope de sobra),
  `test_RNF_ENG_01_client_outside_operation_uses_operation_timeout`,
  `test_RNF_ENG_01_loop_closed_without_pending_tasks`,
  `test_RNF_ENG_01_running_event_loop_is_adapter_contract_error`, `test_RNF_ENG_02_deadline_request_is_logged` (log
  `provider_request` con `reason` y sin URL). Los demás tests vigentes de `…/engine/http/` y del contrato pasan sin
  cambiar lo que afirman (solo cambia el tipo del *hook* y la forma de armar un cuerpo en `test_client_config.py`): es
  la prueba de que la clasificación de ADR-0013 no cambió.
- **Fuera:** `MAX_OPERATION_TIME` y gunicorn; reutilizar conexiones o un *loop* por hilo (ADR-0014, si las métricas lo
  piden); el transporte que graba de SPEC-05. (Q-335 ya no queda fuera: decidida a) el 2026-12-23, entra en esta
  tarea.)
- **DoD extra:** `client.py` ≤ ~300 líneas (si pasa, el envío asíncrono va a `engine/http/transport.py`, avisando en
  "Ajustes al diseño"); ninguna espera real mayor que ~1 s en toda la suite nueva; `mypy` estricto en verde.

### T-ENG-36 — `timeout` explícito de gunicorn atado al máximo del motor
- **AC:** AC-ENG-36 (segunda parte). RNF-ENG-01 (1.0.9); RNF-INT-08 y 04 `design.md §6.3` (el `timeout` de gunicorn
  supera el presupuesto de la prueba de conexión); ADR-0014; design §3.13 ("Servidor"). **Zona roja:** sí. **Depende:**
  T-ENG-34 (`MAX_OPERATION_TIME`). Q-334 a): `timeout` 45 s, margen 15 s. **DoR:** lista (OK del dueño sobre la spec
  1.0.9, 2026-12-23).
- **Archivos fuera de 03 (consecuencia directa, declarados):** `backend/config/gunicorn.conf.py` (SPEC-00:
  `timeout = 45` con un comentario que cita RNF-ENG-01 y §3.13, y advierte que un `--timeout` en
  `GUNICORN_CMD_ARGS` lo pisa y no debe bajarlo del mínimo, porque el test no lo ve; **no** importa el motor), `specs/00-platform/design.md` (línea "Servidor" de §3.2.3: suma
  `timeout` y la referencia) y `specs/00-platform/spec.sdd.md` (entrada de Historial, sin cambio de regla). Test:
  `backend/tests/integrations/engine/test_AC_ENG_36_server_timeout.py` (nuevo; lee el archivo como
  `backend/tests/logging/test_RN_PLT_05_gunicorn_logging.py`, con `runpy` y el entorno de `tests.conftest.django_env`,
  y define `SERVER_MARGIN = timedelta(seconds=15)` con su justificación).
- **Pruebas:** `test_AC_ENG_36_gunicorn_timeout_is_explicit` (la variable está en el archivo, no viene del default),
  `test_AC_ENG_36_gunicorn_timeout_covers_engine_max_plus_margin`.
- **Fuera:** `time_limit` de Celery (SPEC-06/07, design §11.4); timeouts de Next.js o de un proxy delante del backend;
  cambiar `workers` o el tipo de worker.
- **DoD extra:** `test_RN_PLT_05_gunicorn_logging.py` sigue en verde; la fila de AC-ENG-36 en
  `specs/03-integrations-engine/verification.md` la agrega la verificación de estas tres tareas, no esta ficha.

### T-ENG-37 — Versión del esquema y pasos de migración (`FieldSchema.version`, `field_migrations`, `migrate_fields`)
- **AC:** AC-ENG-37 (registry y `migrate_fields`). RF-ENG-06 (1.0.10); RN-ENG-21 (cambio compatible); ADR-0015; design
  §3.4, §3.6 ("Versión y pasos de migración"), §3.8. **Zona roja:** sí (contrato del adaptador). **Depende:** T-ENG-15
  (validación al registrar), T-ENG-18 (`fake_adapter_class`). **DoR:** lista (OK del dueño sobre la spec 1.0.10 y
  ADR-0015 *Aceptado*, 2026-12-23).
- **Regla de implementación (C-06):** `migrate_fields` lanza `FieldMigrationError` **fuera** del bloque `except` que
  captura la excepción del paso (como `ambiguous_after_write`, T-ENG-34): `raise … from None` no alcanza, porque deja
  `__context__` en el objeto aunque no lo muestre.
- **Archivos:** `engine/fields.py` (`FieldSchema.version`, validado en `__post_init__`), `engine/field_migrations.py`
  (nuevo, ~90: `StoredValue`, `FieldMigration`, `FieldMigrationError`, `migrate_fields`), `engine/adapter_core.py`
  (`field_migrations` con `MappingProxyType({})` por defecto), `engine/registry.py` (`_problem`: la cadena),
  `engine/__init__.py` (`__all__`), `providers/fake/variants.py` (`fake_adapter_class(..., field_migrations=...)`),
  `backend/tests/fakes/field_migrations.py` (nuevo: adaptador de prueba en la versión 3 y variantes rotas, design §3.6),
  `backend/tests/integrations/engine/test_field_migrations.py` (nuevo) y casos en
  `backend/tests/integrations/engine/test_registry_validation.py`.
- **Pruebas:** `test_AC_ENG_37_schema_version_defaults_to_one_and_rejects_out_of_range` (0, -1, 32768, `True`, `"2"`),
  `test_AC_ENG_37_registry_accepts_complete_chain`, `test_AC_ENG_37_registry_rejects_incomplete_chain` (parametrizado:
  falta un paso, clave de más, no invocable, pasos con versión 1, no es `Mapping`; el mensaje nombra la clase y no el
  contenido), `test_AC_ENG_37_migrate_applies_steps_in_order`, `test_AC_ENG_37_step_gets_a_read_only_copy`,
  `test_AC_ENG_37_step_exception_is_step_failed_without_values` (`str` y `repr` sin el mensaje del paso; `__cause__`
  **y `__context__` son `None`**; una mutación que pase el `raise`
  adentro del `except` con `from None` tiene que hacer fallar el test), `test_AC_ENG_37_invalid_result_float_decimal_or_bad_name`, `test_AC_ENG_37_newer_than_adapter`,
  `test_AC_ENG_37_fake_adapter_is_version_one_without_steps`.
- **Fuera:** la suite de contrato (T-ENG-38); validar contra el esquema actual, la versión guardada y cuándo se migra
  (SPEC-04, `T-INT-56..58`).
- **DoD extra:** gate de cobertura de `integrations-engine` (90 %) en verde; `mypy` estricto del motor; el `FakeAdapter`
  y todos los tests existentes sin cambios de comportamiento.

### T-ENG-38 — Suite de contrato: una muestra guardada por versión
- **AC:** AC-ENG-37 (suite). RF-ENG-06 (1.0.10); RN-ENG-21; design §9 (fila "Contrato"). **Zona roja:** sí. **Depende:**
  T-ENG-37, T-INT-57 de 04 (`domain/field_data.py::current_section`, la misma regla que aplica 04 al leer).
- **Archivos:** `backend/tests/integrations/contract/harnesses.py` (`Harness.stored_samples() -> Mapping[int,
  StoredSample]`; el del Fake da la versión 1 con valores sintéticos), `contract/cases.py` (caso nuevo),
  `contract/test_contract.py`.
- **Pruebas:** `test_AC_ENG_37_every_version_has_a_stored_sample` (por adaptador registrado),
  `test_AC_ENG_37_every_sample_reaches_current_schema_valid` (por adaptador registrado),
  `test_AC_ENG_37_missing_sample_fails_the_suite` y `test_AC_ENG_37_broken_step_fails_the_suite` (con el adaptador de
  prueba de `backend/tests/fakes/field_migrations.py` y un harness propio del test, como
  `test_RN_ENG_21_registered_adapter_without_harness_fails`), `test_AC_ENG_37_step_that_logs_fails_the_suite` (el caso
  de la suite corre la cadena de cada muestra con la captura de logs activa, `caplog` para `logging` y la captura de
  `structlog`, y falla si un paso emite cualquier registro; el test usa una variante del adaptador de prueba cuyo paso
  loguea y comprueba que el caso falla). Un log que el paso solo emite con otros datos no lo ve la muestra: queda como
  regla documentada (design §3.6, "Pureza") y de revisión.
- **Fuera:** el harness de Mercado Pago (SPEC-05 lo aporta con sus muestras).
- **DoD extra:** la suite sigue corriendo sobre `settings.INTEGRATIONS_PROVIDERS` ∪ `{fake}`; ningún valor de
  `context/09` ni `context/10` en las muestras.

## Qué desbloquea en 04
Mapeo con el que se reemplazó "SPEC-03 (sin *Approved*)" en `specs/04-integration-management/tasks.md` (aplicado en
#199, junto con esta lista). Con esta lista mergeada, las filas `T-INT-20..42` y `T-INT-44..52` pasan de ⛔ a ☐ con estas
dependencias (Q-433 a)); `T-INT-43` sigue ⛔ por Q-434.

| Tarea de 04 | Necesita del motor | Depende de |
|---|---|---|
| T-INT-20 | `FieldSpec`/`FieldSchema` | T-ENG-09 |
| T-INT-21 | registry cargado, flag `INTEGRATIONS_PROVIDER_FAKE`, `display_name`/`environments`, `FakeAdapter` | T-ENG-16, T-ENG-17 |
| T-INT-22 | registry (`capabilities[]`, `provider_available`) | T-ENG-16 |
| T-INT-24 | `test_connection`/`ConnectionStatus`, errores con `reason`, Fake con conexión | T-ENG-11, T-ENG-17 |
| T-INT-26 | `IntegrationContext`, `Credentials` | T-ENG-07 |
| T-INT-27 | `ProviderAuthError`, `BaseAdapter(context)`, `get_charge` del Fake | T-ENG-11, T-ENG-19 |
| T-INT-28 | `test_connection`, `world.operations`, guion `UNREACHABLE(timeout)` | T-ENG-17 |
| T-INT-35 | `Capability`, registry | T-ENG-16 |
| T-INT-37 | `POS_MANAGEMENT`, `branch_link`, `ensure_store`, `list_stores`, `CapabilityNotSupported` | T-ENG-21 |
| T-INT-39 | `ensure_pos`, `list_pos(store_ref)` | T-ENG-21 |

Las demás (`T-INT-23`, `25`, `29` a `34`, `36`, `38`, `40` a `52`) dependen del motor solo a través de otras tareas de 04.

**1.0.10:** `T-INT-56` y `T-INT-57` (versión del esquema, Q-452 a)) dependen de `T-ENG-37` (`FieldSchema.version`,
`field_migrations`, `migrate_fields`); `T-INT-58..61`, a través de ellas. `T-ENG-38` depende a su vez de `T-INT-57`.

## Seguimientos técnicos (de las revisiones, sin tarea)

No bloqueantes que dejen los veredictos. No son tareas: el planner decide si alguno la necesita (Carril S) o va por
worklog (Carril O).

- **De #201 (`T-ENG-01`):**
  - En `OPERATION_CAPABILITY`, `None` significa "siempre disponible", y `create_charge` no figura en esa tabla. Si
    alguien la consulta con `.get(Operation.CREATE_CHARGE)`, recibe `None` y el chequeo de capacidad se saltea.
    `T-ENG-10`, `T-ENG-13` y `T-ENG-32` deben leerla con `[]` y resolver `create_charge` siempre por `METHOD_CAPABILITY`
    (RN-ENG-02, AC-ENG-16).
  - Ningún test comprueba que `OPERATION_CAPABILITY`, `METHOD_CAPABILITY` y `HOOKS_BY_CAPABILITY` sean de solo
    lectura (`MappingProxyType`). Falta un caso con `pytest.raises(TypeError)` al asignar una clave; puede sumarse en
    la próxima tarea que toque `test_capabilities.py`.
- **De #202 (`T-ENG-02`):**
  - Las excepciones del motor no se pueden serializar con `pickle` ni copiar con `copy.copy`: el `__init__` acepta solo
    argumentos por nombre y `Exception.__reduce__` reconstruye con `cls(*args)`, así que ambas operaciones dan
    `TypeError`. Hoy no rompe nada, pero va a fallar si una tarea Celery de SPEC-06/07 pasa uno de estos errores por
    `self.retry(exc=...)` o por el backend de resultados. Antes de la primera tarea Celery que lo haga, hay que
    resolverlo: sumar un `__reduce__` que reconstruya por nombre, o fijar en el diseño que las tareas nunca serializan
    la excepción (`engine/errors.py`, design §3.7).
  - `reason` acepta cualquier `ErrorReason` en cualquier clase (por ejemplo, `ProviderUnavailable(reason=WEBHOOK_TOO_OLD)`).
    §3.7 no exige validarlo; si se quiere blindar, puede ir en `T-ENG-10`.
- **De #203 (`T-ENG-03`):**
  - En `require_text`, "caracteres de control" se definió como Cc, Cf, Zl y Zp (Q-328, decidida el 2026-12-05). Lo
    aplica `T-ENG-04`.
  - `require_amount` y `provider_amount` llaman a `quantize` con el contexto decimal del hilo. Si ese contexto
    atrapara `Inexact` o `Rounded`, saldría una excepción de `decimal` en lugar de `ContractValueError`. Hoy no pasa,
    porque no es el contexto por defecto. Se blinda con `decimal.localcontext()` o capturando `DecimalException`
    (`engine/values.py`, RN-ENG-14).
  - `DurationRange.contains` no valida el tipo: con algo que no es un `timedelta` lanza `TypeError`.
  - El test de RN-ENG-08 no revisa el texto de `__context__`. Hoy el valor no se filtra por ahí.
- **De #204 y #205 (`T-ENG-04`):**
  - #205 reemplaza a #204, que gitleaks frenó (`generic-api-key`) por un UUID literal en un test. En los tests, una
    clave sintética se arma en tiempo de ejecución, por ejemplo `str(uuid.UUID(int=...))`, y nunca como literal. El
    job `secrets` revisa todos los commits del PR y `test_AC_PLT_19_repo_history_has_no_findings` revisa todas las
    ramas (`git log --all`). Ese UUID de prueba, que no es una credencial, sigue en la ref `refs/pull/204/head` de
    GitHub, que solo el soporte de GitHub puede borrar.
  - `ProviderRef` usa `isprintable()` más `\S+`. Eso es más estricto que Q-328: también rechaza los espacios Zs que
    no son el espacio común y las categorías Co, Cn y Cs. Conviene precisarlo en la próxima edición de §3.5, junto
    con la validación del tipo de `method` y de `pos_ref`.
  - `description` acepta separadores Zs que no son ASCII, como el espacio duro (NBSP), según Q-328. Queda como nota
    para SPEC-06.
- **De #206 (`T-ENG-05`), para la próxima edición de §3.5 (con Historial):**
  - `ChargeResult.external_reference` usa el mismo patrón que el pedido, `^[A-Za-z0-9_-]{1,64}$`, aunque §3.5 no lo
    fija. Si el valor no cumple, se trata como dato inválido del proveedor (Q-327 a)).
  - `qr_data` pasa por `require_text`, que además rechaza el texto vacío y los caracteres de control de Q-328. §3.5
    solo dice "≤ 4096".
  - El docstring de `qr_data` cita RN-ENG-18 sin motivo: que `qr_data` no salga en el `repr` es higiene de logs, no
    lo que pide esa regla.
  - El test de AC-ENG-23 de T-ENG-05 en realidad prueba `repr=False`. El escenario del AC con el Fake queda para
    T-ENG-23 y T-ENG-27.
- **De #207 (`T-ENG-06`):**
  - Para la próxima edición de §3.5, con entrada en el Historial:
    - `ProviderEvent.account_id` usa la misma regla que `ConnectionStatus.account_id`: de 1 a 128 caracteres, sin
      espacios. Coincide con lo que §3.12 fija para la columna de 04, y RN-ENG-17 compara los dos valores.
    - El `name` de Store y POS pasa por `require_text`, así que también rechaza los caracteres de control de Q-328. Un
      nombre hecho solo de espacios sí pasa.
  - `EnsureStore.data` es una copia superficial: un valor anidado se puede seguir modificando desde afuera.
  - El test de AC-ENG-10 se apoya en la lista exacta de campos; buscar la palabra "credential" en el texto prueba
    poco. El escenario completo, con el Fake y los logs, queda para las tareas del Fake y de la suite.
- **De #208 (`T-ENG-07`):**
  - El primer veredicto (sobre `afecb0b`) fue RECHAZADO solo porque `deps-audit` cortó por un timeout de `api.osv.dev`.
    En vez de re-ejecutar CI a mano se sumó `d85acd3`, que bloquea `del` y un segundo `__init__` en `Credentials`; el
    veredicto sobre ese SHA fue APROBADO.
  - Desvíos aceptados: el orden de campos de `IntegrationContext` sigue a 04 §3.6/§4.8 (03 lo lista distinto) y todos
    van por nombre (`kw_only`); las validaciones de tipo son más estrictas que §3.12 sin contradecirlo.
  - `configuration` es una copia superficial: un valor anidado se puede modificar desde afuera.
  - `credentials._values` y el descriptor del slot siguen dando acceso al dict; Python no permite ocultarlo. Se puede
    sumar una regla de arquitectura que prohíba `._values` fuera de `engine/context.py`.
  - `Credentials` exige valores `str`, pero la sección `credentials` del esquema admite campos no secretos
    `integer`/`boolean`/`decimal` que 04 guarda en `public_fields`. Resuelto por Q-329 a) (2026-12-07): `FieldSchema`
    solo admite `string` y `choice` en esa sección (`T-ENG-09`).
  - `copy.copy(context)` y `dataclasses.replace(...)` funcionan y comparten la misma `Credentials`; no serializan nada
    y no contradicen AC-ENG-27.
- **De #209 (`T-ENG-08`):**
  - Para la próxima edición de §3.6, con entrada en el Historial: los límites `Decimal` deben ser finitos y no tener más
    decimales que `decimal_places`; `label` y `help_text` rechazan los caracteres de control de Q-328; `FieldIssue`
    valida sus campos al construirse (`ContractValueError`).
  - En `FieldSpec`, el error de `pattern`, `label` y `help_text` queda encadenado a la excepción original, y `re.error`
    guarda el patrón en `.pattern`. El patrón no es secreto; se corta con `raise ... from None`.
  - `choices` acepta caracteres de control y no tiene tope de largo por opción. Queda para 04 o la próxima edición de §3.6.
  - En `test_fields.py`, el caso `help-text-control` usa un U+200B literal e invisible, y faltan los casos de `pattern`
    que no es `str` y `decimal_places=True` (probados a mano por el `reviewer`).
- **De #210 (`T-ENG-09`):**
  - `design.md §3.12` (fila 4) y 04 `design.md §3.6` listan los invariantes de `FieldSchema` sin el de Q-329. No se
    contradicen; se completan en la próxima edición de cada uno, con Historial.
  - SPEC-05 (Draft, `spec.sdd.md`) pone `webhook_secret` bajo "Configuración". Con `FieldSchema`
    tiene que ir en `credentials`: un campo secreto no se admite en otra sección. Queda para el `/clarify` de 05.
- **De #211 (`T-ENG-10`), de la revisión previa y de la verificación parcial:**
  - **Para `T-ENG-11..13`, `T-ENG-31` y `T-ENG-32`:** las postcondiciones corren **dentro** del callable que recibe `run_operation`; afuera, un
    `AdapterContractError` en una mutante no se envuelve y el log dice `ok`. La validación de argumentos va **afuera**;
    adentro, un error del llamador saldría como `invalid_provider_response`. La lectura de `OPERATION_CAPABILITY` con
    `[]` (nota de #201) también es de esas tareas: `T-ENG-10` no chequea capacidades.
  - **Para `T-ENG-24..27`:** un error de la taxonomía lanzado dentro de un `except` conserva la excepción ajena, con su
    mensaje, en `__cause__` o `__context__`, aun con `from None`. El cliente HTTP y los adaptadores deben lanzarlo fuera
    del bloque, y la suite de contrato, comprobarlo (RN-ENG-08).
  - **Para SPEC-04 y SPEC-06:** `SoftTimeLimitExceeded` de Celery hereda de `Exception`, así que en una mutante llega como
    `ProviderUnknown(adapter_error)` con alerta. La tarea tiene que persistir y terminar antes del límite duro. Con
    `KeyboardInterrupt`/`SystemExit` no hay error tipado: el intento debe estar guardado antes de llamar.
  - La redacción de `apps/common` borra la línea y la función de un frame si el archivo se llama, por ejemplo,
    `signature.py` o `credentials.py`. No filtra nada; se evita con otros nombres de módulo en `providers/`.
  - Para la próxima edición de §3.11, con Historial: `reason=None` en una lectura con excepción ajena, el log de
    `KeyboardInterrupt`/`SystemExit`, las rutas de tres componentes y el tope de 30 `frames`, y que `adapter_error` e
    `invalid_provider_response` los pone solo el motor (si los lanza un adaptador, hoy no hay alerta).
- **De #212 (`T-ENG-11`), de la revisión previa y de la verificación parcial:**
  - **Para `T-ENG-12`, `T-ENG-31` y `T-ENG-32`:** leer `supported_currencies`, `charge_expiration` y `list_limit` desde `type(self)`,
    como ya se hace con `capabilities`; comprobar que el pedido es un `CreateChargeRequest` antes de leer su `method`; y
    definir cada gancho en la base con `NotImplementedError`, como `_test_connection`.
  - **Para `T-ENG-15`:** `register` repite el control de plantillas, porque `__init_subclass__` corre solo al
    crear la clase: no ve una asignación posterior ni una clase intermedia que lo redefine sin `super()`. Un gancho sin
    implementar se detecta comparando con el de `BaseAdapter`; `hasattr` daría siempre verdadero.
  - **Para `T-ENG-27`:** ningún nombre de `Operation` puede aparecer en `vars(adapter)`. Un `self.refund = …` en el
    `__init__` taparía la plantilla y saltearía sus controles.
- **De #213 (`T-ENG-12`), de la revisión previa:**
  - **Antes de S-001:** agregar a `design.md §11.2` (H-01), a SPEC-05 §16 y al paso 8 del spike que hay que confirmar si
    cancelar conserva el identificador del cobro en Mercado Pago (supuesto de Q-330).
  - **Para SPEC-05 y `T-ENG-27`:** la comparación de referencias es exacta. El adaptador debe devolver el identificador en
    la misma forma en que lo entregó; si el proveedor cambia mayúsculas, ceros o prefijos, lo normaliza el adaptador. Y un
    `_find_charge` que devuelve `None` por error se lee como "no existe": eso solo lo detecta la suite de contrato.
- **De #214 (`T-ENG-31`), de la revisión previa:**
  - **Para `T-ENG-15`:** un gancho de escritura sin implementar llega hoy como `ProviderUnknown(adapter_error)`, que sugiere un
    resultado ambiguo; el registro debe rechazar la clase antes.
- **De #217 (`T-ENG-13`), de la revisión previa y de la verificación parcial:**
  - **Para SPEC-07 y H-02:** la query puede traer una clave repetida. El motor no conoce `QueryDict` y ve solo el último
    valor: quien llama rechaza las repetidas y pasa un `dict` plano. Importa más si `parse_webhook` llega a recibir la query.
  - **Para SPEC-07:** una excepción ajena que sale de `verify_webhook` o `parse_webhook` puede llevar el cuerpo del aviso
    (`UnicodeDecodeError`, `JSONDecodeError.doc`): no loguear su `repr`, su mensaje ni sus variables locales.
  - **Para `T-ENG-22`, `T-ENG-27` y SPEC-05:** un dato ilegible antes de verificar es `WebhookVerificationError`. Si sale
    como `ContractValueError`, el aviso se rechaza igual, pero con alerta, y cualquiera que conozca la URL podría
    dispararlas. Un cuerpo ilegible al leer es un error de la taxonomía, sin referencia a la excepción original.
- **De #218 (`T-ENG-32`), de la revisión previa y de la verificación parcial:**
  - **Para `T-ENG-21`, `T-ENG-27` y SPEC-05:** con `store_ref`, un POS sin Store o de otro hace fallar toda la lista. El
    adaptador descarta los ajenos, o completa el Store si el proveedor filtra pero no lo repite. El tope se mira sobre lo
    que devuelve el gancho: una lista recortada justo en `list_limit` parece completa y el motor no puede detectarla.
  - **Carril O, aparte:** `scripts/spec_state_baseline.json` todavía lista los 34 AC de 03; quitar los que ya tienen test.
  - **Para 04 (`T-INT-39`):** ver "Seguimientos técnicos" de su `tasks.md` (vínculo sin Store).
- **De #219 (`T-ENG-14`), de sus dos revisiones:**
  - **Para `T-ENG-16`:** el `ImproperlyConfigured` nombra la ruta de settings. Si no apunta a una clase de adaptador, el error
    del registry solo dice su tipo.
  - **Para 04 (`T-INT-21` y las que reciban un `provider_code`):** validar formato y largo en el serializer antes de `get`, y
    no devolver `str(exc)`: `ProviderNotRegistered` repite el código pedido tal como llegó.
- **De #220 (`T-ENG-15`), de la revisión previa y de la verificación parcial:**
  - **Para `T-ENG-16`:** un `FieldSchema` inválido falla al importar el módulo, antes de `register`, y su error nombra solo el
    campo: el `ImproperlyConfigured` también necesita ahí la ruta de settings.
  - **Para `T-ENG-27`:** el registry no puede ver un gancho con cuerpo vacío, por ejemplo heredado de un `Protocol`. Un
    `_verify_webhook` así daría por válido cualquier aviso: la suite exige que una firma inválida lance. También debe llamar
    a `validate_fields` y `provider_idempotency_value`, que el registry no valida.
  - Al volver a tocar `test_registry_validation.py`: sumar un gancho que no es `None` ni invocable (una `property` o un `int`).
    El registry lo rechaza, pero ningún test lo fija.
- **De #221 (`T-ENG-16`), de la revisión previa:**
  - **Para SPEC-05 y los adaptadores siguientes:** el módulo de un proveedor no lee secretos al importarse. Si falla, el
    mensaje de su excepción sale en el `ImproperlyConfigured` del inicio, y de ahí en los logs.
- **De #222 (`T-ENG-17`), de la revisión previa y de la verificación parcial:**
  - Si una tarea toca `env.example` o `infra/`, correr `tests/config` con `infra/`, `env.example`, `.github/` y `frontend/src`
    montados: sin ellos, el contenedor omite los tests de paridad y la falla aparece recién en CI.
  - **Para `T-ENG-19`:** un guion de hoy lanza antes de que el gancho haga algo; "timeout que sí creó el cobro" necesita un
    tipo propio. El registro de una operación que crea va después del efecto, cuando se conocen `created` y `provider_ref`.
    Cobros y Stores se indexan por cuenta, para que una integración no vea los de otra.
  - **Para 04 (`T-INT-24`, `T-INT-28`):** sus tests con el Fake necesitan el mismo fixture de `reset()`, que hoy está solo en
    `engine/fake/conftest.py`.
  - **Antes de `T-INT-52`:** `FakeWorld` es por proceso y el backend corre con 2 workers, más Celery. Un cobro o un Store creado
    en uno no existe en otro, y la prueba manual sería intermitente: usar un solo proceso en dev o documentar el límite.
  - **Antes de `T-INT-52`:** sumar a `infra/README.md` un ejemplo de override que prenda `FEATURE_INTEGRATIONS_PROVIDER_FAKE` en
    todos los servicios que lo leen; Compose remite ahí y hoy solo hay ejemplos de puertos y del frontend.
  - **Para la validación manual de 04:** cada token da otra cuenta y 04 rechaza un reemplazo de credenciales de otra cuenta
    (RN-INT-19), así que en dev no se puede probar uno exitoso. Hace falta una convención de tokens que compartan cuenta
    (cambia §3.9, con Historial).
- **De #223 (`T-ENG-18`), de la revisión previa y de la verificación parcial:**
  - **Para `T-ENG-19` a `T-ENG-22` y `T-ENG-33`:** cada una fija en un test las capacidades y los atributos por defecto que suma al Fake.
- **De #224 (`T-ENG-19`), de la revisión previa y de la verificación parcial:**
  - **Para SPEC-05 (O-8):** un monto que no es un número o una fecha ilegible es `invalid_provider_response` (design §3.5): el
    adaptador lo convierte en `ContractValueError`, como hace el Fake desde `T-ENG-20`. Si no, en una lectura sale la excepción
    de Python.
  - **Para `T-ENG-21` y `T-ENG-22`:** `FakeWorld.script` admite una respuesta solo en las operaciones que la declaran; cada tarea
    suma las suyas.
  - **Para `T-ENG-27`:** probar que el adaptador usa `provider_idempotency_value` y no la clave directa; en el Fake son iguales.
  - **Para SPEC-06:** un guion de lectura cambia solo esa respuesta. Si sus tests necesitan que un cobro pase a `paid` y quede
    así, hay que sumarlo al Fake.
- **De #225 (`T-ENG-20`), de la revisión previa y de la verificación parcial:**
  - **Para SPEC-05:** una fecha válida puede salirse de rango al pasarla a UTC (`9999-12-31T23:59:59-03:00`) y lanzar
    `OverflowError`; también es `invalid_provider_response`.
  - **Para SPEC-06:** un guion de escritura con datos inválidos los deja guardados en el cobro. "Canceló, la respuesta vino mal y la
    consulta siguiente está bien" no se puede simular todavía.
  - **Para SPEC-06:** repetir una creación con la misma clave da en el Fake el cobro como está ahora; un proveedor real puede
    repetir la respuesta original. No apoyarse en eso: el estado se confirma con `get_charge`.
  - **Para la próxima edición de `design.md`:** §11.5 dice `T-ENG-01..32` y ya son 33.
- **De #226 (`T-ENG-33`), de la revisión previa y de la verificación parcial:**
  - **Para SPEC-06 (O-11):** una devolución `PENDING` queda así para siempre. Para probar una que se confirma o falla más tarde
    (Q-305) hay que sumar al Fake un cambio persistente, junto al del cobro que pasa a `paid` (#224).
  - **Para SPEC-06:** si un guion informa un monto de devolución inválido, el Fake lo cuenta como cero: no ocupa saldo y el cobro queda
    `partially_refunded`. No usar ese guion para probar el saldo después de un resultado dudoso; antes, que ocupe el monto pedido.
  - **Para `T-ENG-21`:** `world.py` llega a 300 líneas: los Stores y POS van en `pos.py`, y en `world.py` solo su enganche.
- **De #227 (`T-ENG-21`), de la revisión previa y de la verificación parcial:**
  - **Para la próxima edición de `design.md`, antes de SPEC-05 y `T-INT-39` (O-13):** RN-ENG-12 no dice qué pasa si el POS existente no
    tiene Store. El Fake da `pos_store_mismatch`, sin crear ni mover nada; no tomarlo como regla para Mercado Pago sin S-001.
  - **Para `T-ENG-27` y los tests de 04:** un `ensure_*` que halló el recurso queda en `world.operations` con `mutating` verdadero. Lo que
    dice si creó algo es `created`.
  - **Para `T-ENG-27`:** un POS nuevo en un Store que no existe da `ProviderNotFound` en el Fake; la spec no lo fija, así que la suite no
    lo exige a los demás adaptadores.
  - **Antes de `T-INT-52`:** al reiniciar el backend, el Fake olvida los Stores pero la BD conserva los vínculos: crear una Caja da
    `provider_not_found` hasta rehacer el Store. Documentarlo junto con el límite de los workers (#222).
- **De #228 (`T-ENG-22`), de la revisión previa y de la verificación parcial:**
  - **Para la próxima edición de `design.md`, antes de SPEC-05 (O-14):** RN-ENG-09 solo rechaza avisos "más viejos" que la
    tolerancia; uno firmado con fecha futura se acepta. Decidir si la tolerancia también acota el futuro (margen de reloj) y
    sumar el caso a `T-ENG-27`. Hoy lo fija `test_RN_ENG_09_a_future_date_is_not_too_old`.
  - **Para `T-ENG-27`:** un error de lectura del aviso se levanta fuera del `except` (`__context__ is None`); exigirlo a los
    demás adaptadores, porque un `JSONDecodeError` encadenado guarda el cuerpo entero en `.doc`. Un `id` vacío es
    `webhook_unparseable` (O-15).
  - **Para `T-ENG-27`:** la firma del Fake se calcula sobre el header `timestamp` tal como llega, no sobre su número.
- **De #229 (`T-ENG-23`), de la revisión previa y de la verificación parcial:**
  - **Para SPEC-05 y `T-ENG-27` (O-16):** `check_event_account` compara la cuenta tal cual. Cada adaptador debe escribir
    `account_id` igual en el aviso y en `test_connection` (número contra texto, ceros a la izquierda, mayúsculas); si no,
    SPEC-07 descartaría avisos legítimos con alerta. Confirmar el formato de Mercado Pago con S-001.
  - **Para SPEC-07 (H-11):** el descarte con alerta de un aviso de otra cuenta y el proceso con alerta sin cuenta conocida
    (Q-323) no tienen AC en 03; `check_event_account` es solo soporte.
  - **Para `T-ENG-27`:** sumar `cancel_charge` y un aviso con cuenta al chequeo de cuerpo crudo de cada adaptador.
- **De #230 (`T-ENG-24`), de la revisión previa y de la verificación parcial:**
  - **Para la próxima edición de `design.md` §3.7 o una nota de ADR-0013 (O-17):** toda falla de transporte que no sea de
    conexión (`ReadError`, `WriteError`, `RemoteProtocolError`) se toma como "después de enviar" (en escritura,
    `ProviderUnknown`). También `UnsupportedProtocol`, `LocalProtocolError` y `ProxyError`, que pueden ocurrir antes:
    decidir en `T-ENG-25` si son `connection_failed` o un bug del adaptador. Hoy lo fija
    `test_RN_ENG_11_unclear_failure_before_send_is_taken_as_sent`.
  - **Para SPEC-06/07 (O-18):** `Retry-After` no tiene tope (hasta 10 dígitos o una fecha del año 9999); quien reintenta
    pone su techo.
  - **Para SPEC-05 y `T-ENG-27` (O-19):** `default_4xx_error` da `ProviderRejected` para un 409; un adaptador cuyo 409 sea
    conflicto de clave lo traduce explícito a `idempotency_conflict`, con evidencia en fixtures.
  - **Para `T-ENG-25`:** no reexportar `engine/http` desde `engine/__init__` (cargaría `httpx` con cualquier import del
    motor); los adaptadores importan de `apps.integrations.engine.http`. Exigir `now` en UTC si el cliente lo expone.
  - **Para `T-ENG-25`:** `transport_error` solo recibe `httpx.TransportError`; `DecodingError` (y `TooManyRedirects`, que
    no ocurre sin redirecciones) los mapea el cliente.
- **De #231 (`T-ENG-25`), de la revisión previa y de la verificación parcial:**
  - ~~**Antes de SPEC-05, decisión del dueño (O-20):**~~ el logger `httpx` de la biblioteca emite a INFO `HTTP Request: <método>
    <URL>` por pedido (la redacción de AC-PLT-08 ya borra la query y `user:clave@`, pero quedan host y ruta con IDs), y
    `httpcore` a DEBUG los headers. Propuesta: sumarlos a `SILENCED_LOGGERS` de `apps/common/logging/setup.py` con un test
    (afecta también a `identity/oidc/google_gateway.py`), por Carril O o en `T-ENG-26`. Hecho por Carril O en #233
    (`f5d7d40`), con el OK del dueño del 2026-12-09.
  - ~~**Para `T-ENG-26` (formal de #231, no bloqueante):** un valor de header que no es texto deja escapar un `TypeError`
    de `client.py` fuera de la taxonomía.~~ Resuelto en #232: da `AdapterContractError` sin enviar ni loguear.
  - **Para SPEC-05 con S-001 (O-21):** cómo escribe un adaptador un monto en `json=`: un `Decimal` da `AdapterContractError`
    y C-02 prohíbe `float`. Leer ya da `Decimal`.
  - **Para la próxima edición de `design.md` §3.7/§7 o una nota de ADR-0013:** un pedido mal armado (no `https`, sin host,
    método desconocido, header con salto de línea, `LocalProtocolError`) es `AdapterContractError`, una precondición del
    cliente; su docstring habla de postcondiciones. Lo que vuelve como `EngineResponse` es todo lo que no es 429 ni 5xx
    (también 1xx, 3xx y ≥ 600, O-23).
  - **Para `T-ENG-28`:** una regla de arquitectura que impida importar `replace_transport` fuera de `tests/`. Con un
    transporte inyectado, `httpx` ignora `verify` y proxies, y el `with` del cliente cierra ese transporte en cada pedido
    (importa si el harness de `T-ENG-27` comparte uno real).
- **De #232 (`T-ENG-26`), de la revisión previa y de la verificación parcial:**
  - **Para la próxima edición de `design.md` §3.11:** `provider_error_code` de `integrations.provider_request` sale
    siempre `null`: el cliente no lee el cuerpo del proveedor. Decidir si lo lleva `provider_operation` o el adaptador
    (SPEC-05).
  - ~~**Antes de SPEC-05 (O-20):** silenciar `httpx`/`httpcore` en `SILENCED_LOGGERS`.~~ Hecho por Carril O en #233
    (`f5d7d40`). Su revisión anotó que el test cita RN-ENG-18 cuando la regla que mejor encaja es RNF-ENG-02/C-06, y
    que el header de `httpcore` solo se prueba escribiendo en su logger (`MockTransport` no pasa por `httpcore`).
  - **Para `T-ENG-27` o SPEC-05 (O-24):** el cliente solo comprueba la forma de `route` (letras, dígitos, `-_.{}`); no
    puede saber si un segmento es un valor real. La suite de contrato o el adaptador deben fijar que pasa la plantilla.
  - **Para SPEC-05 (O-25):** `integration_id` es opcional en `EngineHttpClient`; el adaptador de MP debe pasarlo.
  - **Preexistente de `T-ENG-25`:** una excepción de `httpx` que no es `TransportError`, `DecodingError` ni
    `LocalProtocolError` (p. ej. `StreamError`) sale de `_send` sin log y con el mensaje de `httpx`. Evaluar un
    `except httpx.HTTPError` final.
  - **Mutaciones que sobreviven:** `duration_ms=0` (los tests solo exigen `>= 0`).
- **De #234 (`T-ENG-27`), de la revisión previa y de la verificación parcial:**
  - **Para SPEC-05 (harness de Mercado Pago):** definir si una escritura se mide por el método del pedido grabado o por
    `mutating` de `integrations.provider_request` (cubre el `POST` de búsqueda); el transporte que graba no ve `mutating`.
    El harness tiene que poner `raw_marker` en sus fixtures (el caso lo exige en `raw_answers()`).
  - **AC-ENG-11 en el Fake:** `writes()` no cuenta un `ensure_*` que encontró su recurso; si un `test_connection` lo
    llamara, el caso pasaría. Riesgo bajo (el Fake no lo hace); sumar una vista de operaciones mutantes si hace falta.
  - **O-27:** el caso de AC-ENG-31 llama a `provider_idempotency_value`, pero no comprueba que ese valor sea el que llega
    al proveedor; con el Fake lo cubren sus tests de cobro.
  - **Para SPEC-05, sin tarea en 03:** O-1, O-3, O-5, O-13, O-14, O-16, O-19, O-23, O-24 y O-25 (verification.md §8), y
    los seguimientos de #211, #212, #213, #217 y #218 que nombraban a `T-ENG-27`: la ficha no los incluye y siguen
    abiertos para el harness real o una tarea que amplíe la suite.
  - **Formal de #234 (para SPEC-05):** `FakeHarness.raw_answers()` entrega solo las respuestas de `get_charge` y del aviso;
    el harness real debería dar una respuesta cruda por resultado (también `create_charge`, `refund`, `find_charge`).

## Conciliación con git (generada, no editar a mano)

> La genera `python scripts/check_spec_state.py --write` a partir de `git log` y del estado de la tabla de
> resumen. No se edita a mano: el bloque se reemplaza completo.

<!-- check_spec_state:begin -->
| Tarea | PR | SHA | Estado |
|---|---|---|---|
| T-ENG-01 | #201 | b7334e0 | ✅ |
| T-ENG-02 | #202 | 99491c2 | ✅ |
| T-ENG-03 | #203 | 1501e6c | ✅ |
| T-ENG-04 | #205 | 5480b32 | ✅ |
| T-ENG-05 | #206 | bf2dba0 | ✅ |
| T-ENG-06 | #207 | ffd8c61 | ✅ |
| T-ENG-07 | #208 | 9aebfab | ✅ |
| T-ENG-08 | #209 | d643939 | ✅ |
| T-ENG-09 | #210 | 5cece48 | ✅ |
| T-ENG-10 | #211 | 6395ea3 | ✅ |
| T-ENG-11 | #212 | da400d1 | ✅ |
| T-ENG-12 | #213 | 43f946f | ✅ |
| T-ENG-31 | #214 | 7b4e86e | ✅ |
| T-ENG-13 | #217 | fb4a2f4 | ✅ |
| T-ENG-32 | #218 | 26abce3 | ✅ |
| T-ENG-14 | #219 | 89aa5b9 | ✅ |
| T-ENG-15 | #220 | 31f6836 | ✅ |
| T-ENG-16 | #221 | 5bcb5fe | ✅ |
| T-ENG-17 | #222 | 294755c | ✅ |
| T-ENG-18 | #223 | 1541a7e | ✅ |
| T-ENG-19 | #224 | f0ad2de | ✅ |
| T-ENG-20 | #225 | 70e0fd3 | ✅ |
| T-ENG-33 | #226 | 3ed1463 | ✅ |
| T-ENG-21 | #227 | 702ccb7 | ✅ |
| T-ENG-22 | #228 | 6316a93 | ✅ |
| T-ENG-23 | #229 | e589e87 | ✅ |
| T-ENG-24 | #230 | 7b246d3 | ✅ |
| T-ENG-25 | #231 | bd2c833 | ✅ |
| T-ENG-26 | #232 | b50c6dd | ✅ |
| T-ENG-27 | #234 | af4caf5 | ✅ |
| T-ENG-28 | #237 | 790439f | ✅ |
| T-ENG-29 | #238 | 2664944 | ✅ |
| T-ENG-30 | #236 | 3199f47 | ✅ |
| T-ENG-34 | #297 | 6012ad6 | ✅ |
| T-ENG-35 | #299 | ce2cf1f | ✅ |
| T-ENG-36 | #298 | d08e68d | ✅ |
<!-- check_spec_state:end -->
