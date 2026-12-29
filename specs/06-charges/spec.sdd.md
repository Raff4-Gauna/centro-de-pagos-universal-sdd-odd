---
id: SPEC-06
modulo: charges
estado: Draft
track: S
version: 0.2.3
depende_de: [SPEC-02, SPEC-03, SPEC-04]
actualizado: 2026-12-29
---

# Módulo de Cobros

## 1. Contexto y problema
Es el corazón del dinero: crear un cobro, saber con certeza si se pagó, cancelarlo o devolverlo, sin duplicar ni perder estados aunque haya reintentos, webhooks repetidos o desordenados, o caídas del proveedor.

## 2. Objetivo
Permitir que un usuario autorizado (o un sistema externo) cree cobros a través de una integración, y mantener su estado **correcto y auditable** hasta su cierre, incluyendo cancelación y devolución.

## 3. Alcance
### 3.1 Incluido
- Crear, consultar, listar y cancelar cobros; devolver (total/parcial).
- Máquina de estados, idempotencia, vencimiento y poller de seguridad.
- Eventos de cobro (`charge_events`) append-only.
- Endpoints `/api/charges/…` y UI de "Cobrar".
### 3.2 Fuera de alcance
- Detalle de proveedores (SPEC-05).
- Recepción HTTP y verificación de webhooks (SPEC-07); este módulo expone el servicio que **aplica** eventos.
- Conciliación y comisiones (SPEC-08), reportes (SPEC-09).
- Facturación; cobros recurrentes.
- Point: entra en el MVP (Q-002) pero se especifica en SPEC-12, después de tener QR de punta a punta.

## 4. Actores y permisos *(decidido 2026-10-31 — Q-010)*
| Acción | owner | admin | operator | viewer | ERP (API key) |
|---|---|---|---|---|---|
| Crear cobro | ✔ | ✔ | ✔ | ✘ | ✔ (scope `charges:write`) |
| Ver cobros de su organización | ✔ | ✔ | ✔ | ✔ | ✔ (`charges:read`) |
| Cancelar cobro pendiente | ✔ | ✔ | ✔ | ✘ | ✔ |
| Devolver | ✔ | ✔ | ✘ | ✘ | ✘ |
| Ver payload crudo del proveedor | ✔ | ✔ | ✘ | ✘ | ✘ |

## 5. Glosario del módulo
**Charge** = un pedido de cobro = **una** orden del proveedor. **Refund** = devolución. **Reintento** = nuevo Charge enlazado (`retry_of`). **Cobro activo** = en `creating`, `pending`, `paid`, `partially_refunded`.

## 6. Reglas de negocio
- **RN-CHG-01** El monto es `Decimal` > 0 con 2 decimales, moneda ARS en el MVP (Q-004) y dentro del tope de la organización (Q-005).
- **RN-CHG-02** `POST /api/charges/` exige cabecera `Idempotency-Key`. Misma clave + mismo cuerpo → devuelve el cobro original; misma clave + cuerpo distinto → `409`. Las claves se retienen al menos 24 h.
- **RN-CHG-03** Solo puede existir **un cobro activo o pagado** por `(organización, business_reference)` (restricción única parcial en BD). Tras `canceled`, `expired` o `failed` se puede crear otro.
- **RN-CHG-04** La integración debe pertenecer a la organización, estar activa, y su adaptador debe soportar la capacidad del método pedido; la sucursal/caja deben pertenecer a esa integración.
- **RN-CHG-05** El cobro se persiste en `creating` **antes** de llamar al proveedor, con su clave de idempotencia de proveedor. Si el proceso cae a mitad de camino, un job de recuperación lo resuelve con el camino de RN-ENG-11 de SPEC-03 (Q-306): reintentar con la **misma** clave y el **mismo** cuerpo; si el cobro no tiene `provider_ref` y la clave pudo haber expirado, buscar **primero** con `find_charge(external_reference)` y, si lo encuentra, usar ese resultado; si hay varios con esa referencia (`ProviderUnknown(existence_ambiguous)`), alertar para que alguien lo revise, sin elegir uno ni crear otro (Q-333 de SPEC-03); con `provider_ref`, consultar con `get_charge`. `ProviderUnknown` **no** es `retryable`: el camino lo decide este módulo por la clase del error (RN-ENG-11), no por la bandera `retryable` (Q-326). Variante de Mercado Pago (búsqueda por `external_reference`): a confirmar con S-001.
- **RN-CHG-06** Un cobro pasa a `paid` **solo** por confirmación servidor-a-servidor: evento verificado + consulta al proveedor, o poller. Ningún endpoint de cliente puede fijar `paid` (C-04).
- **RN-CHG-07** Las transiciones permitidas son solo las de la tabla de la sección 10. Una transición inválida se rechaza, se registra como `rejected_transition` en `charge_events` y no cambia el estado. Aplicar el mismo estado dos veces es un **no-op** (idempotente). Un evento del proveedor (`ProviderEvent`) es un **aviso**, no un estado: no lleva `ProviderStatus`, y el estado a aplicar sale de confirmar con `get_charge` (RN-ENG-17 de SPEC-03, Q-307).
- **RN-CHG-08** Eventos desordenados: un resultado que llevaría a un estado "anterior" al actual se ignora y se audita. Un `canceled/expired` que llega con el cobro ya `paid` genera alerta y estado `needs_review` solo si el monto o el proveedor son inconsistentes. El monto (y la moneda) que se comparan son los que **reporta el proveedor** en `ChargeResult.amount`/`currency`, no los pedidos (RN-ENG-14 de SPEC-03, Q-303).
- **RN-CHG-09** **Vencimiento seguro:** al pasar `expires_at` + margen (60 s) el poller **consulta al proveedor** antes de marcar `expired`; nunca vence localmente un cobro que podría estar pagándose. `expires_at` es el vencimiento que **fijó el proveedor** (`ChargeResult.expires_at`, UTC); al proveedor el vencimiento se le pide como duración dentro del rango que declara el adaptador (RN-ENG-15 de SPEC-03, Q-313).
- **RN-CHG-10** **Poller de seguridad:** todo cobro `pending` se consulta al proveedor periódicamente (los webhooks pueden perderse) hasta su cierre o hasta `expires_at` + margen. Si la consulta lanza `ProviderUnknown(reason=invalid_provider_response)` (el proveedor reportó un monto, moneda o fecha que no cumple el contrato), el poller **no cambia el cobro**: sigue en su estado y queda la alerta del motor (Q-327 de SPEC-03); qué hace después (seguir consultando o `needs_review`) queda pendiente (§16).
- **RN-CHG-11** El monto confirmado por el proveedor debe coincidir con el del cobro; si no, `needs_review` y alerta.
- **RN-CHG-12** **Cancelar** solo desde `pending` y si el proveedor lo permite; si no, error explicativo. Idempotente por clave.
- **RN-CHG-13** **Devolver** solo desde `paid`/`partially_refunded`; monto ≤ saldo devolvible (pagado − devoluciones exitosas o en curso); motivo obligatorio; clave de idempotencia obligatoria; control de concurrencia con bloqueo de fila. A `refund` del motor se le pasa **siempre** un monto `Decimal` explícito calculado por este módulo (no existe `amount=None`; RN-ENG-16 de SPEC-03, Q-304). La devolución se confirma consultando `get_charge`, cuyo `ChargeResult` trae las devoluciones que informa el proveedor; el webhook solo avisa (Q-305). Si el monto devuelto que informa el proveedor difiere del pedido, se registra el monto real con su referencia y se alerta (Q-331 de SPEC-03). Variante de Mercado Pago (que la orden traiga sus devoluciones): a confirmar con S-001.
- **RN-CHG-14** La devolución es asíncrona: nace `pending` y se resuelve por consulta (`get_charge`), disparada por un aviso o por el poller; el estado del cobro cambia cuando el proveedor confirma.
- **RN-CHG-15** Todo cambio de estado ocurre en una transacción con `SELECT … FOR UPDATE` sobre el cobro, para evitar carreras entre webhook, poller y usuario.
- **RN-CHG-16** Todo cambio de estado y toda acción (crear, cancelar, devolver, rechazar transición) registra quién/qué, cuándo y organización (C-08).
- **RN-CHG-17** Un evento de proveedor sobre un cobro desconocido (llegó antes de commitear o es ajeno) se guarda como **huérfano** y se reintenta; nunca se descarta en silencio.
- **RN-CHG-18** Las consultas siempre filtran por organización; acceder por ID a un cobro ajeno devuelve `404` (C-01).

## 7. Requisitos funcionales
- **RF-CHG-01** `POST /api/charges/` crea el cobro y devuelve `qr_data` (y opcionalmente `qr_png_base64`). Al pedir la orden al proveedor pasa en `CreateChargeRequest` la `pos_ref` (la Caja del cobro en el proveedor) y una `description` (≤ 150 caracteres, sin caracteres de control) **sin PII**, que arma este módulo (C-10; RF-ENG-03 de SPEC-03, Q-325). (RN-CHG-01…05)
- **RF-CHG-02** `GET /api/charges/{id}/` devuelve estado y datos de presentación. `GET /api/charges/` con filtros (estado, fecha, sucursal, referencia) y paginación. (RN-CHG-18)
- **RF-CHG-03** `POST /api/charges/{id}/cancel/`. (RN-CHG-12)
- **RF-CHG-04** `POST /api/charges/{id}/refund/` con `amount?` y `reason`. (RN-CHG-13/14)
- **RF-CHG-05** Servicio interno `apply_provider_event(...)` usado por SPEC-07 y por el poller. (RN-CHG-06…08, 15, 17)
- **RF-CHG-06** Tareas: recuperación de `creating`, poller de `pending`, vencimiento seguro. (RN-CHG-05/09/10)
- **RF-CHG-07** Línea de tiempo (`charge_events`) consultable por usuarios con permiso. (RN-CHG-16)

## 8. Requisitos no funcionales
- **RNF-CHG-01** Crear un cobro ≤ 3 s p95 (dominado por el proveedor).
- **RNF-CHG-02** Un `paid` visible en la UI ≤ 5 s tras el webhook (p95).
- **RNF-CHG-03** Cero pérdida: ante caída del proceso en cualquier punto, el cobro termina en un estado resuelto o `needs_review` (nunca en silencio).
- **RNF-CHG-04** Métricas: cobros por estado, latencia de creación, edad del cobro `pending` más viejo, huérfanos, `needs_review`.

## 9. Modelo conceptual de datos
| Entidad | Campos clave | Invariantes |
|---|---|---|
| `charges` | id (UUID), organization, branch?, integration, pos_ref?, amount, currency, method, status, business_reference, external_reference, provider_ref, qr_data, expires_at, idempotency_key (cliente), provider_idempotency_key, retry_of?, invoice_ref?, created_by, timestamps | `amount>0`; único parcial `(organization, business_reference)` donde `status` activo/pagado; único `(organization, idempotency_key)` |
| `charge_events` | id, charge, type, from_status, to_status, source (user/webhook/poller/system), payload_ref, actor, at | append-only |
| `refunds` | id, charge, amount, reason, status (pending/succeeded/failed), provider_ref?, idempotency_key, requested_by, timestamps | suma(`succeeded`+`pending`) ≤ monto del cobro |
| `orphan_provider_events` | id, provider, integration, payload_ref, received_at, attempts | reintento acotado |

## 10. Estados y transiciones
Estados: `creating`, `pending`, `paid`, `partially_refunded`, `refunded`, `canceled`, `expired`, `failed`, `needs_review`.

| Desde | Evento | Hacia | Disparador |
|---|---|---|---|
| — | crear | `creating` | usuario/ERP |
| `creating` | proveedor aceptó | `pending` | servicio |
| `creating` | proveedor rechazó/error definitivo | `failed` | servicio |
| `pending` | pago confirmado | `paid` | webhook verificado + consulta / poller |
| `pending` | cancelación confirmada | `canceled` | usuario/proveedor |
| `pending` | vencimiento confirmado | `expired` | proveedor/poller |
| `paid` | devolución parcial confirmada | `partially_refunded` | proveedor |
| `paid` / `partially_refunded` | devolución total confirmada | `refunded` | proveedor |
| cualquiera no terminal | estado desconocido o monto inconsistente | `needs_review` | sistema |

Terminales: `canceled`, `expired`, `failed`, `refunded`. `needs_review` se resuelve manualmente (con auditoría).

## 11. Contratos
`POST /api/charges/` · `GET /api/charges/` · `GET /api/charges/{id}/` · `POST /api/charges/{id}/cancel/` · `POST /api/charges/{id}/refund/` · `GET /api/charges/{id}/events/`. Detalle en `design.md`. Errores normalizados: `validation_error`, `capability_not_supported`, `idempotency_conflict`, `duplicate_business_reference`, `provider_unavailable`, `forbidden`, `not_found`.

## 12. Casos límite y excepciones
- Doble clic / reintento de red: misma `Idempotency-Key` → mismo cobro.
- Dos operadores cobran la misma venta: el segundo recibe `duplicate_business_reference`.
- Webhook llega antes de que se confirme `creating`: se guarda huérfano y se reaplica.
- QR mostrado después de vencer: la UI usa `expires_at` para ocultar, pero la verdad es el estado del backend.
- Pago exactamente al vencer: RN-CHG-09 (consultar antes de vencer).
- Proveedor caído al crear: el cobro queda `creating` y se recupera (RN-CHG-05); tras N intentos → `failed` con motivo, salvo que haya varios cobros con la misma referencia (RN-CHG-05, §16).
- Devolución parcial repetida y concurrente: bloqueo de fila + restricción de suma.
- Integración desactivada con cobros `pending`: se siguen consultando/aceptando eventos; solo se bloquean cobros nuevos.
- Organización suspendida: ídem.
- Webhook de un cobro de otra organización: imposible por resolución de tenant en SPEC-07; si ocurre, se rechaza y alerta.
- Reloj desfasado: se usan timestamps del servidor; los del proveedor solo informativos.
- `ProviderUnknown` al crear, cancelar o devolver (timeout o 5xx después de enviar): resultado ambiguo, no `retryable`; se sigue RN-CHG-05 (misma clave y cuerpo, o `find_charge`/`get_charge`), nunca un reintento a ciegas (Q-326 de SPEC-03).
- `ContractValueError` del motor (un DTO o argumento que este módulo armó mal): es un error del llamador, **no** un rechazo del proveedor.

## 13. Criterios de aceptación
- **AC-CHG-01** (RN-CHG-02) **Dado** dos `POST` con la misma `Idempotency-Key` y mismo cuerpo **entonces** hay un solo cobro y ambas respuestas son iguales; con cuerpo distinto → `409`.
- **AC-CHG-02** (RN-CHG-03) **Dado** un cobro `pending` con `business_reference=V-1` **cuando** otro usuario crea otro con `V-1` **entonces** `duplicate_business_reference`; tras cancelar el primero, sí se permite.
- **AC-CHG-03** (RN-CHG-06, C-04) **Dado** cualquier endpoint de cliente **cuando** intenta fijar `paid` **entonces** no es posible (no existe esa vía); `paid` solo se alcanza vía `apply_provider_event` con confirmación.
- **AC-CHG-04** (RN-CHG-07) **Dado** un cobro `paid` **cuando** llega un evento `paid` repetido **entonces** no cambia nada y no se duplica ningún efecto.
- **AC-CHG-05** (RN-CHG-07) **Dado** un cobro `canceled` **cuando** llega `paid` **entonces** se rechaza la transición, se audita y se alerta.
- **AC-CHG-06** (RN-CHG-08) **Dado** eventos fuera de orden **entonces** el estado final es el mismo que con el orden correcto.
- **AC-CHG-07** (RN-CHG-09) **Dado** un cobro `pending` pasado `expires_at` **cuando** corre el poller y el proveedor dice `paid` **entonces** queda `paid`, no `expired`.
- **AC-CHG-08** (RN-CHG-10) **Dado** un webhook perdido **cuando** corre el poller **entonces** el cobro se resuelve igual.
- **AC-CHG-09** (RN-CHG-11) **Dado** un pago confirmado por un monto distinto **entonces** `needs_review` y alerta.
- **AC-CHG-10** (RN-CHG-13) **Dado** un cobro de 1000,00 con 600,00 devueltos **cuando** se piden 500,00 **entonces** error; con 400,00 → éxito y `refunded` al confirmarse.
- **AC-CHG-11** (RN-CHG-13/15) **Dado** dos devoluciones simultáneas que juntas exceden el pagado **entonces** solo una prospera.
- **AC-CHG-12** (RN-CHG-05) **Dado** una caída entre persistir `creating` y la respuesta del proveedor **cuando** corre la recuperación **entonces** el cobro termina `pending` o `failed`, sin segundo cobro en el proveedor. El caso de varios cobros con la misma referencia queda fuera de este criterio (RN-CHG-05, §16).
- **AC-CHG-13** (RN-CHG-18, C-01) **Dado** un usuario de la organización A **cuando** pide por ID un cobro de la B **entonces** `404`; y en el listado no aparecen cobros de B.
- **AC-CHG-14** (RN-CHG-04) **Dado** un método no soportado por el adaptador **entonces** `capability_not_supported` sin llamada externa.
- **AC-CHG-15** (RN-CHG-16) **Dado** cualquier cambio de estado **entonces** existe un `charge_event` con actor, origen y fecha.
- **AC-CHG-16** (RN-CHG-17) **Dado** un evento de un cobro aún no confirmado **entonces** se guarda huérfano y se aplica al confirmarse.
- **AC-CHG-17** (Permisos §4) **Dado** un `viewer` **cuando** intenta crear, cancelar o devolver **entonces** `403`.
- **AC-CHG-18** (*heredado de SPEC-02 AC-TEN-28, Q-244*; RN-TEN-18) **Dado** una organización A `suspended` con un cobro
  `pending` **cuando** llega un evento servidor-a-servidor de ese cobro **entonces** se sigue procesando. Es un requisito
  heredado, no diseñado todavía: su redacción final y su test se fijan al especificar este módulo.

## 14. Interfaz de usuario
Pantalla **Cobrar**: elegir integración y sucursal/caja → método (solo los que declara la capacidad) → monto y referencia → **QR a pantalla completa** con cuenta regresiva (`expires_at`), botón Cancelar y estado en vivo (polling 2–3 s, Q-024).
Estados de pantalla: cargando, sin integraciones activas, sin permiso, error del proveedor (con reintento), vencido, pagado (confirmación clara), cancelado, `needs_review` ("contactá al administrador").
Listado de cobros con filtros y línea de tiempo por cobro. Devolución solo visible para roles permitidos.

## 15. Riesgos y supuestos
- Riesgo: estados reales de MP distintos de los documentados (S-001) → se ajusta RN-MP-08, no el contrato del cobro.
- Supuesto: Charge = 1 orden (Q-007); reintento = nuevo Charge.

## 16. Preguntas abiertas
Q-004, Q-005, Q-024, Q-025 (con recomendación por defecto, no bloqueantes). Decididas el 2026-10-31: Q-007, Q-008, Q-010 — ver `specs/00-platform/clarifications.md`.

Decisiones de SPEC-03 que este módulo ya sigue (dueño, 2026-12-04; `specs/03-integrations-engine/clarifications.md`):
Q-303 (RN-CHG-08), Q-304, Q-305 y Q-331 (RN-CHG-13/14; Q-331, del 2026-12-08), Q-306, Q-326 y Q-333 (RN-CHG-05, §12; Q-333, del 2026-12-08), Q-307 (RN-CHG-07), Q-313
(RN-CHG-09), Q-325 (RF-CHG-01), Q-327 (RN-CHG-10). Variantes de Mercado Pago a confirmar con S-001: búsqueda por
`external_reference` (Q-306) y devoluciones dentro de la orden (Q-305).

Decisiones de SPEC-05 que entran como insumo del `/clarify` de este módulo (dueño, 2026-12-29;
`specs/05-mercadopago-adapter/clarifications.md`, parte 1; no cambian reglas acá):
- Q-501 b): el adaptador de Mercado Pago declara un monto mínimo, `min_charge_amount` (`15.00`, observado en
  sandbox), que el motor comprueba sin red (`ProviderValidationError(reason=amount_below_minimum)`). Este módulo lo
  puede leer antes de guardar el cobro; qué ve el ERP con un monto menor lo decide su `/clarify`.
- Q-502 a): el `ChargeResult.expires_at` de Mercado Pago es `created_date` + `expiration_time` de su respuesta, en
  UTC; es el que usa RN-CHG-09.
- Q-503 a): la duración por defecto del vencimiento la aplica este módulo, con un solo valor del Hub (`PT15M`, salvo
  que su `/clarify` elija otro), al guardar el cobro en `creating` (RN-CHG-05), y la reusa en los reintentos; no hay
  un valor por integración.
- Q-504 a): este módulo le pasa a `find_charge` desde cuándo buscar, `since`: el momento en que guardó el cobro en
  `creating`. Responde la primera de las variantes de Mercado Pago "a confirmar con S-001" del párrafo anterior
  (Q-306): MP busca por `external_reference`, pero solo entre dos fechas. La de las devoluciones dentro de la orden
  (Q-305) espera la segunda mitad de S-001.

Pendientes para `/clarify` de este módulo (surgidos al aplicar SPEC-03; no se deciden acá):
- Qué hace el poller después de `ProviderUnknown(reason=invalid_provider_response)`: seguir consultando o llevar el cobro a `needs_review` (RN-CHG-10).
- Qué monto pasa a `refund` cuando `POST …/refund/` llega sin `amount` (RF-CHG-04), ya que el motor exige siempre un monto explícito (RN-CHG-13).
- Si una devolución con monto distinto del pedido (RN-CHG-13, Q-331 de SPEC-03) lleva además el cobro a `needs_review`.
- En qué estado queda el cobro si `find_charge` encuentra varios con la misma referencia (RN-CHG-05, Q-333 de SPEC-03). `failed` no sirve: RN-CHG-03 dejaría crear otro para la misma venta.
- Qué contiene `description` (RF-CHG-01; SPEC-05 RN-MP-03 la usa para la referencia de la venta del ERP).

## 17. Trazabilidad
Se completa al generar `tasks.md`.

## 18. Historial de cambios
| Versión | Fecha | Cambio | Motivo |
|---|---|---|---|
| 0.1.0 | 2026-10-30 | Borrador inicial | Modelo `charges` + `refunds`; corrige la ausencia de reembolsos y reintentos en la propuesta |
| 0.1.1 | 2026-10-31 | §4 pasa de propuesto a decidido; §3.2 aclara Point; §16 separa preguntas decididas | Q-002, Q-007, Q-008 y Q-010 decididas (`specs/00-platform/clarifications.md`) |
| 0.1.2 | 2026-11-26 | §13 suma **AC-CHG-18**, heredado de SPEC-02 AC-TEN-28: un evento servidor-a-servidor sobre un cobro `pending` de una organización suspendida se sigue procesando. El frontmatter decía 0.1.0 y pasa a 0.1.2 | Decisión del dueño del 2026-11-26 (Q-244 de `specs/02-tenancy-rbac/clarifications.md`): la cláusula sale de AC-TEN-28 (SPEC-02 1.0.4) y se verifica acá. Entrada redactada por Claude con el OK del dueño del 2026-11-26 |
| 0.2.0 | 2026-12-04 | Alineado con el contrato del motor (SPEC-03 *Designed*). RN-CHG-05: recuperación por RN-ENG-11 (misma clave y cuerpo; `find_charge` primero si la clave pudo expirar; `get_charge` con `provider_ref`) y `ProviderUnknown` no `retryable`, camino por clase. RN-CHG-07: el evento es aviso y se confirma con `get_charge`. RN-CHG-08: compara con el monto y la moneda que reporta el proveedor. RN-CHG-09: usa `ChargeResult.expires_at` del proveedor. RN-CHG-10: el poller no cambia el cobro ante `ProviderUnknown(invalid_provider_response)`. RN-CHG-13: monto explícito siempre y devolución confirmada con `get_charge`; RN-CHG-14 en consecuencia. RF-CHG-01: pasa `pos_ref` y `description` sin PII. §12: `ProviderUnknown` y `ContractValueError`. §16: decisiones de 03 que sigue, variantes de S-001 y tres pendientes para `/clarify`. Sigue *Draft* | Diseño de SPEC-03 (Q-303 a Q-307, Q-313, Q-325 a Q-327), decisiones del dueño del 2026-12-04 |
| 0.2.1 | 2026-12-08 | RN-CHG-13: si el monto devuelto que informa el proveedor difiere del pedido, se registra el monto real y se alerta. §16: un pendiente nuevo para `/clarify`. Sigue *Draft* | Decisión del dueño del 2026-12-08 (Q-331 de `specs/03-integrations-engine/clarifications.md`) |
| 0.2.2 | 2026-12-08 | RN-CHG-05: si `find_charge` encuentra varios cobros con la misma referencia, se alerta y no se crea otro; §12 y AC-CHG-12 exceptúan ese caso. §16: un pendiente nuevo para `/clarify`. Sigue *Draft* | Decisión del dueño del 2026-12-08 (Q-333 de `specs/03-integrations-engine/clarifications.md`) |
| 0.2.3 | 2026-12-29 | §16: puntero a las decisiones de la parte 1 del `/clarify` de SPEC-05 (Q-501 b), Q-502 a), Q-503 a) y Q-504 a)) como insumo del `/clarify` de este módulo. Sin cambios de reglas, requisitos ni criterios. Sigue *Draft* | Decisiones del dueño del 2026-12-29 (`specs/05-mercadopago-adapter/clarifications.md`) |
