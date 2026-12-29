---
id: SPEC-05
modulo: mercadopago-adapter
estado: Draft
track: S
version: 0.2.2
depende_de: [SPEC-03, S-001]
actualizado: 2026-12-29
---

# Módulo de Adaptador Mercado Pago

> Basado en `context/03-mercadopago-api-notes.md` (verificado 2026-10-30). Lo marcado ⚠️ depende del spike S-001.
> Desde la 0.2.0 sigue el contrato del motor diseñado en SPEC-03 (`specs/03-integrations-engine/spec.sdd.md` y
> `design.md`, decisiones Q-301 a Q-327 del 2026-12-04); lo que depende de S-001 dice "a confirmar con S-001".

## 1. Contexto y problema
El proyecto legacy cobraba por QR con APIs que Mercado Pago movió a la **API de Orders**. Hay que reconstruir la integración como adaptador del motor (SPEC-03), sin copiar el diseño legacy (COM, estado en el objeto, un solo token).

## 2. Objetivo
Permitir que el Hub cree y gestione **cobros QR dinámicos** de Mercado Pago (crear, consultar, cancelar, devolver, gestionar sucursales/cajas y procesar notificaciones) cumpliendo el contrato del motor.

## 3. Alcance
### 3.1 Incluido
- Capacidades: `QR_PAYMENT` (modo **dinámico**), `CANCEL_CHARGE`, `REFUND`, `PAYMENT_STATUS`, `WEBHOOKS`, `POS_MANAGEMENT`.
- Sucursales (Store) y cajas (POS): listar, crear, "crear si no existe".
- Órdenes QR vía `POST /v1/orders`, `GET`, `cancel`, `refund`.
- Verificación de firma y parseo de webhooks del tópico `orders`.
- Mapeo de estados MP → `ProviderStatus`.
- Generación de PNG del QR desde `qr_data` (para el puente ERP).
- Fixtures de sandbox y tests de contrato.
### 3.2 Fuera de alcance
- Point, QR estático e híbrido (SPEC-12, Q-002/Q-003).
- OAuth y renovación de tokens (SPEC-04, Q-014).
- Persistencia de cobros (SPEC-06) y recepción HTTP del webhook (SPEC-07).
- Comisión/neto y conciliación (SPEC-08) — sujeto a ⚠️ Q-016.
- Uso de APIs legacy (`/instore/qr/...`, `POST /qrs`, tópicos `payments`/`merchant_orders`).

## 4. Actores y permisos
Módulo interno. Las acciones las dispara el núcleo con permisos ya validados por SPEC-02/06.

## 5. Glosario del módulo
Ver `context/02-glossary.md`: Store, POS/Caja, Order (MP), `external_reference`.

## 6. Reglas de negocio
- **RN-MP-01** El código nuevo usa **solo** la API de Orders para QR. Prohibido usar endpoints legacy.
- **RN-MP-02** Los montos viajan como **string decimal con 2 decimales** (`"1500.00"`); dentro del Hub son `Decimal`.
- **RN-MP-03** `external_reference` es obligatorio, ≤ 64 caracteres, solo `[A-Za-z0-9_-]` y **sin PII**. Por defecto es el código del cobro del Hub (Q-009). La referencia de la venta del ERP viaja en `description` (≤ 150, sin PII). El formato de `external_reference` y el largo y los caracteres de `description` los valida además el motor al construir `CreateChargeRequest`; que `description` no lleve PII lo garantiza SPEC-06, que la arma (RF-ENG-03, Q-325).
- **RN-MP-04** Cada creación/cancelación/devolución envía `X-Idempotency-Key`. La clave se **persiste antes de enviar** y se reutiliza idéntica ante reintentos; el cuerpo de un reintento **nunca cambia**.
- **RN-MP-05** El token se envía **solo** en `Authorization: Bearer`. Nunca por query ni en logs.
- **RN-MP-06** Una notificación se acepta solo si la firma (`x-signature` + `x-request-id` + `data.id` + secreto de la aplicación) es válida. Firma inválida → `WebhookVerificationError`. Un SDK oficial de MP solo se admite para funciones **puras, sin red** (p. ej. validar la firma) y con ADR (`C-13`); toda llamada de red va por el cliente HTTP del motor (RN-ENG-20, Q-317). Si MP tiene un validador de firma reutilizable: ⚠️ a confirmar con S-001.
- **RN-MP-07** La notificación es un **aviso**: para pasar a `PAID` o `REFUNDED` el núcleo confirma con `GET /v1/orders/{id}` (C-04).
- **RN-MP-08** Mapeo de estados (la tabla es normativa):

  | MP `status` | MP `status_detail` | `ProviderStatus` |
  |---|---|---|
  | `created` | `created` | `PENDING` |
  | `processed` | `accredited` | `PAID` |
  | `canceled` | `canceled` | `CANCELED` |
  | `expired` | `expired` | `EXPIRED` |
  | `refunded` | `refunded` | `REFUNDED` |
  | `refunded` | `partially_refunded` | `PARTIALLY_REFUNDED` |
  | cualquier otro | — | `UNKNOWN` (se audita; nunca se adivina) |
  | `at_terminal` | — | *(Point; fuera del MVP)* |

- **RN-MP-09** Cancelar sigue RN-ENG-19 (Q-311, Q-324): sobre una orden que MP informa `CANCELED` o `EXPIRED` (o `FAILED`) devuelve el `ChargeResult` actual sin error; sobre una `PAID`, `REFUNDED` o `PARTIALLY_REFUNDED`, `ProviderRejected(reason=charge_not_cancelable)` (el camino es la devolución); sobre una `UNKNOWN`, `ProviderUnknown`. El adaptador no guarda estado: si quiere evitar la llamada de cancelación, consulta antes la orden.
- **RN-MP-10** Orders **no expone pagos rechazados** en QR: la orden permanece `PENDING` hasta pagarse o vencer. El adaptador no inventa un estado "rechazado".
- **RN-MP-11** El vencimiento llega como duración en `CreateChargeRequest` (RN-ENG-15, Q-313) y el adaptador lo envía como `expiration_time`. El adaptador declara el rango de duración `charge_expiration` = `PT30S`–`PT3H`; una duración fuera de ese rango → `ProviderValidationError` sin llamada de red. `ChargeResult.expires_at` es el vencimiento que **fija MP**, convertido a UTC. `expiration_time` por defecto `PT15M`, configurable por integración dentro del rango (qué módulo aplica el valor por defecto al armar el pedido: pendiente, §16).
- **RN-MP-12** Sucursales: se exige ubicación **real y completa** (calle, número, ciudad, provincia, latitud, longitud) antes de llamar a MP. Cajas: `name` obligatorio, `external_id` alfanumérico ≤ 40 y único por cuenta, `category` MCC (621102 por defecto en AR).
- **RN-MP-13** "Crear si no existe" sigue RN-ENG-12 del motor (Q-301), que generaliza esta regla: distingue **no existe** de **falló la consulta**; si la consulta de existencia falla o es ambigua se lanza `ProviderUnavailable` o `ProviderUnknown(reason=existence_ambiguous)` y **nunca** se crea a ciegas (corrige el defecto del legacy). Si ya existe un Store o un POS con la misma clave externa, se devuelve su referencia **sin modificarlo**; un POS existente que cuelga de otro Store → `ProviderValidationError(reason=pos_store_mismatch)`.
- **RN-MP-14** El adaptador devuelve `qr_data` (texto del QR). El PNG se genera en el backend (no con servicios externos) cuando el cliente lo pide.
- **RN-MP-15** Fixtures y logs no contienen tokens, secretos ni PII.

## 7. Requisitos funcionales
- **RF-MP-01** Implementar el contrato de SPEC-03 con las capacidades de 3.1 (en minúscula en la API, RF-ENG-02). El adaptador declara, además de capacidades y esquema de campos: `http_timeouts` (RNF-MP-01), `supported_currencies={"ARS"}` (RN-ENG-14), `charge_expiration` (RN-MP-11), `list_limit` (tope de `list_stores`/`list_pos`) y `webhook_max_age` (tolerancia de antigüedad del aviso, RN-ENG-09); los valores de `list_limit` y `webhook_max_age` ⚠️ se fijan con S-001. Toda llamada de red pasa por el cliente HTTP del motor (`EngineHttpClient`, ADR-0013, RN-ENG-20). (RN-MP-01)
- **RF-MP-02** `create_charge` construye `POST /v1/orders` con `type=qr`, `config.qr.mode=dynamic`, `config.qr.external_pos_id`, `total_amount`, `transactions.payments[].amount`, `external_reference`, `description`, `expiration_time`. El POS sale de `pos_ref` y la descripción de `description` del `CreateChargeRequest` (Q-325); en QR `pos_ref` es obligatorio: sin él, `ProviderValidationError(reason=pos_ref_required)` sin llamada de red. (RN-MP-02/03/11)
- **RF-MP-03** `get_charge`, `find_charge(external_reference)` (RN-ENG-11, Q-306; ⚠️ si MP busca órdenes por `external_reference` se confirma con S-001), `cancel_charge` y `refund` con mapeo de estados. `refund(ref, amount, idempotency_key)` recibe **siempre** un monto explícito (`Decimal`, sin `None`): el adaptador elige la forma total o parcial de MP según ese monto, y un monto mayor que el devolvible lo rechaza MP y se traduce a `ProviderRejected` (RN-ENG-16, Q-304). La devolución se confirma con `get_charge`, cuyo `ChargeResult` trae las devoluciones de la orden (Q-305; ⚠️ que la orden de MP traiga sus devoluciones se confirma con S-001). (RN-MP-08/09)
- **RF-MP-04** `verify_webhook` y `parse_webhook` para `order.processed`, `order.refunded`, `order.canceled` y otros `action`. (RN-MP-06)
- **RF-MP-05** `list_stores`, `list_pos(store_ref)`, `ensure_store`, `ensure_pos` con validaciones de RN-MP-12/13. Las listas devuelven todo (el adaptador pagina por dentro) hasta `list_limit`; si se supera, `ProviderValidationError(reason=too_many_resources)` (RF-ENG-03, Q-316). ⚠️ Si MP filtra los POS por Store en el proveedor se confirma con S-001.
- **RF-MP-06** `test_connection` valida credenciales con una llamada de solo lectura.
- **RF-MP-07** `render_qr_png(qr_data) -> bytes/base64`. (RN-MP-14)

## 8. Requisitos no funcionales
- **RNF-MP-01** Timeouts: conexión ≤ 5 s, lectura ≤ 15 s (configurables). Se declaran como `http_timeouts` del adaptador (5 s conexión, 15 s lectura).
- **RNF-MP-02** El adaptador **no reintenta** y el cliente HTTP del motor tampoco: reintentan las tareas Celery de SPEC-06/07, solo ante errores `retryable` (`ProviderUnavailable`/`ProviderRateLimited`), con la misma clave de idempotencia y respetando `retry_after` si viene; las operaciones síncronas de SPEC-04 no reintentan (RN-ENG-07, Q-309).
- **RNF-MP-03** Tests de contrato con fixtures reales de sandbox; los tests de red real son opcionales y marcados. El adaptador aporta su *harness* para la suite de contrato compartida del motor (RN-ENG-21), con esas fixtures.

## 9. Modelo conceptual de datos
Sin tablas propias. Configuración por integración (en SPEC-04): `environment`, `expiration_time`, `default_category`, `webhook_secret` (cifrado).

## 10. Estados y transiciones
Ver RN-MP-08. La máquina de estados del cobro está en SPEC-06.

## 11. Contratos
Contra MP: `POST /users/{id}/stores`, `GET/POST/PUT /pos`, `POST/GET /v1/orders`, `POST /v1/orders/{id}/cancel`, `POST /v1/orders/{id}/refund`. Contra el núcleo: contrato de SPEC-03.

## 12. Casos límite y excepciones
- Timeout o 5xx tras enviar `POST /v1/orders` (o cualquier pedido que escribe) → `ProviderUnknown`, no `retryable` (RN-ENG-05/11, Q-326). Camino (RN-ENG-11, Q-306): reintentar con la **misma** clave y el **mismo** cuerpo; sin `ProviderRef` y si la clave pudo expirar, primero `find_charge(external_reference)`. ⚠️ Si MP no permite buscar órdenes por `external_reference`, rige la opción b) de Q-306 (la ventana de idempotencia de MP tiene que ser mayor que la del job de recuperación de SPEC-06, como requisito explícito de este adaptador); se confirma con S-001.
- Error de conexión antes de enviar un pedido que escribe → `ProviderUnavailable(reason=connection_failed)`. Un 503 de MP en una escritura solo se traduce a `ProviderUnavailable` ("no procesado") si S-001 lo demuestra y queda en fixtures (Q-326); hasta entonces es `ProviderUnknown` ⚠️.
- Misma clave con cuerpo distinto (`idempotency_key_already_used`) → `ProviderValidationError(reason=idempotency_conflict)`, no `retryable`: es un bug del núcleo, se registra y se alerta (RN-ENG-05).
- Orden pagada justo al vencer ⚠️ (S-001, paso 7): el adaptador reporta lo que dice MP; la política de expiración está en SPEC-06.
- `external_reference` repetido: si la búsqueda trae más de una orden, `find_charge` lanza `ProviderUnknown(reason=existence_ambiguous)`, sin elegir una (RN-ENG-11, Q-333 de SPEC-03). ⚠️ Si MP acepta crear dos órdenes con la misma referencia se confirma con S-001, paso 12.
- Caja inexistente o sin `name` → `ProviderValidationError` con mensaje accionable.
- Webhook de otra aplicación o `live_mode` incorrecto para el ambiente de la integración → rechazado y auditado.
- Webhook duplicado o desordenado → el adaptador solo parsea; la idempotencia es de SPEC-06/07.
- Devolución mayor al monto devolvible → MP la rechaza y se traduce a `ProviderRejected` (RN-ENG-16, Q-304).
- Monto, moneda o fecha que reporta MP y no cumplen RN-ENG-14/15 (p. ej. un monto que no es exacto con 2 decimales) → el motor lanza `ProviderUnknown(reason=invalid_provider_response)` con alerta; el adaptador nunca redondea ni completa el dato (Q-327).
- Cancelar una orden ya cerrada → RN-MP-09.

## 13. Criterios de aceptación
- **AC-MP-01** (RN-MP-01/02/03) **Dado** un `CreateChargeRequest` de `Decimal("1500.00")` **cuando** se crea el cobro **entonces** el request a `/v1/orders` tiene `total_amount: "1500.00"`, `type: "qr"`, `config.qr.mode: "dynamic"` y un `external_reference` válido; el test falla si se usa un endpoint legacy.
- **AC-MP-02** (RN-MP-04) **Dado** un timeout al crear **cuando** se reintenta **entonces** el reintento usa la **misma** `X-Idempotency-Key` y el **mismo** cuerpo.
- **AC-MP-03** (RN-MP-08) **Dado** cada combinación de la tabla **cuando** se mapea **entonces** el resultado coincide; un estado desconocido da `UNKNOWN`.
- **AC-MP-04** (RN-MP-06) **Dado** una notificación con firma válida **cuando** se verifica **entonces** pasa; con firma alterada o `ts` ausente lanza `WebhookVerificationError`.
- **AC-MP-05** (RN-MP-07) **Dado** una notificación `order.processed` **cuando** el núcleo la procesa **entonces** consulta `GET /v1/orders/{id}` antes de declarar `PAID`. *(verificado en SPEC-06/07)*
- **AC-MP-06** (RN-MP-09) **Dado** una orden `processed` **cuando** se pide cancelar **entonces** `ProviderRejected(reason=charge_not_cancelable)`; **dado** una orden `canceled` o `expired` **cuando** se pide cancelar **entonces** devuelve el `ChargeResult` actual sin error.
- **AC-MP-07** (RN-MP-12) **Dado** una sucursal sin latitud/longitud **cuando** se intenta crear **entonces** falla antes de llamar a MP.
- **AC-MP-08** (RN-MP-13) **Dado** que la consulta de cajas falla por un 503 **cuando** se ejecuta `ensure_pos` **entonces** lanza `ProviderUnavailable` y **no** crea ninguna caja.
- **AC-MP-09** (RN-MP-05/15) **Dado** cualquier llamada **cuando** se inspeccionan logs y fixtures **entonces** no hay tokens ni secretos.
- **AC-MP-10** (RN-MP-14) **Dado** un `qr_data` **cuando** se renderiza **entonces** el PNG decodifica al mismo texto.
- **AC-MP-11** (RN-MP-10) **Dado** un pago rechazado en sandbox ⚠️ **cuando** se consulta la orden **entonces** sigue `PENDING` (se ajusta con S-001).
- **AC-MP-12** (RN-MP-03) **Dado** una referencia con PII o caracteres inválidos **cuando** se arma el request **entonces** se rechaza antes de enviar.

## 14. Interfaz de usuario
No aplica (la UI de integraciones está en SPEC-04).

## 15. Riesgos y supuestos
- ⚠️ Estructura exacta de la respuesta y origen de comisión/neto (S-001).
- Riesgo: MP cambia la API → fixtures y tests de contrato detectan deriva; revisar changelog cada fase.
- Supuesto: una aplicación MP por integración (el secreto de webhook es por aplicación).

## 16. Preguntas abiertas
Ver `clarifications.md`, **parte 1 de 2** (2026-12-29): lo que respondió la primera mitad de S-001 (sin pagos, #334).
Abiertas Q-501 a Q-510; **bloquean *Clarified* Q-501 a Q-504 y Q-509** (monto mínimo, `expires_at`, vencimiento por
defecto, ventana de fechas de `find_charge` y país y ambiente de la cuenta en la prueba de conexión). La parte 2 se
abre después de la segunda mitad de S-001.

De `specs/00-platform/clarifications.md` (detalle en `clarifications.md §4.2`):
- **Decididas:** Q-002 (Point entra en el MVP, en SPEC-12; fuera de este módulo, §3.2), Q-014 (token manual; OAuth
  antes de abrir a terceros, SPEC-04), Q-016 (comisión y neto se muestran en reportes y pagos; de dónde salen,
  parte 2) y Q-018 (crear e importar Store y POS, por Q-411 de SPEC-04).
- **Vigentes con su recomendación por defecto:** Q-009 (`external_reference` = código del cobro del Hub, RN-MP-03;
  la primera mitad muestra que MP no la exige ni la hace única), Q-015 (una URL de webhook por integración; parte 2,
  SPEC-07), Q-017 (rechazos en QR; parte 2) y Q-019 (PNG desde `qr_data` en el backend; generarlo y escanearlo,
  parte 2).

Decisiones de SPEC-03 que este módulo ya sigue (dueño, 2026-12-04; `specs/03-integrations-engine/clarifications.md`):
Q-301 (RN-MP-13), Q-304 y Q-305 (RF-MP-03), Q-306 y Q-326 (§12), Q-309 (RNF-MP-02), Q-311 y Q-324 (RN-MP-09),
Q-313 (RN-MP-11), Q-316 (RF-MP-05), Q-317 (RN-MP-06), Q-325 (RF-MP-02), Q-327 (§12).

⚠️ **A confirmar con S-001** (`specs/03-integrations-engine/design.md §11.2`, H-01 a H-03), estado tras la primera
mitad (evidencia en `context/03-mercadopago-api-notes.md §9.1` y en `clarifications.md §4.1`):
- **Respondido:** MP busca órdenes por `external_reference` (Q-306), pero exige `begin_date` y `end_date`: la
  ventana es Q-504; `GET /pos` filtra por Store y pagina de a 100 como máximo (Q-316: el valor de `list_limit` lo
  fija `design.md`); MP pide la cuenta solo en las rutas de sucursales, `/users/{user_id}/stores` (Q-315); MP crea
  dos órdenes con la misma `external_reference` y la búsqueda trae las dos (§12, paso 12: rige
  `existence_ambiguous`).
- **Parte 2:** devoluciones dentro de la orden (Q-305); `dedup_key`, cuenta en el aviso y tolerancia de `ts`
  (Q-307, `webhook_max_age`); validador de firma reutilizable (Q-317); si `parse_webhook` necesita `query` o
  headers para armar el evento (H-02); si un 503 de MP en una escritura garantiza "no procesado" (Q-326, H-03: la
  primera mitad no vio ningún 5xx).

Los ⚠️ del cuerpo de esta spec se ajustan al aplicar las decisiones de cada parte, con historial.

El pendiente para este `/clarify`, qué módulo aplica el `expiration_time` por defecto (`PT15M`) al armar el
`CreateChargeRequest` (RN-MP-11), es Q-503.

## 17. Trazabilidad
Se completa al generar `tasks.md`.

## 18. Historial de cambios
| Versión | Fecha | Cambio | Motivo |
|---|---|---|---|
| 0.1.0 | 2026-10-30 | Borrador inicial | Basado en docs MP verificadas 2026-10-30 |
| 0.2.0 | 2026-12-04 | Alineado con el contrato del motor (SPEC-03 *Designed*). RNF-MP-02 sin reintentos internos (reintentan las tareas de 06/07); RN-MP-09 según RN-ENG-19 (`charge_not_cancelable`, cancelar algo cerrado devuelve el resultado actual) y AC-MP-06 en consecuencia; RN-MP-13 cita RN-ENG-12 (reusa sin modificar, `pos_store_mismatch`, `existence_ambiguous`); RN-MP-06 con SDK solo para funciones puras y con ADR; RF-MP-03 con `find_charge`, `refund` con monto explícito y devoluciones confirmadas con `get_charge`; RN-MP-11 como rango de duración declarado (`charge_expiration` `PT30S`–`PT3H`) y `expires_at` de MP; RF-MP-01 con atributos declarados (`http_timeouts`, `supported_currencies={"ARS"}`, `charge_expiration`, `list_limit`, `webhook_max_age`) y solo `EngineHttpClient`; RF-MP-02 con `pos_ref` y `description` del pedido y `pos_ref_required`; RF-MP-05 con `list_stores`, `list_pos(store_ref)` y tope; RNF-MP-01 como `http_timeouts`; RNF-MP-03 con el *harness* de la suite de contrato; RN-MP-03 nota la validación del motor; §12 con `find_charge`, 5xx/timeout de escritura como `ProviderUnknown`, `connection_failed`, 503 "no procesado" solo con evidencia de S-001, `idempotency_conflict`, devolución excedida como `ProviderRejected` e `invalid_provider_response`; §16 lista lo que se confirma con S-001. Sigue *Draft* | Diseño de SPEC-03 (Q-301, Q-304 a Q-306, Q-309, Q-311, Q-313, Q-316, Q-317, Q-324 a Q-327; ADR-0013), decisiones del dueño del 2026-12-04 |
| 0.2.1 | 2026-12-08 | §12: si hay varias órdenes con la misma `external_reference`, `find_charge` lanza `ProviderUnknown(existence_ambiguous)`. Sigue *Draft* | Decisión del dueño del 2026-12-08 (Q-333 de `specs/03-integrations-engine/clarifications.md`) |
| 0.2.2 | 2026-12-29 | §16: puntero a `clarifications.md` (Q-501 a Q-510, parte 1 de 2: lo que respondió la primera mitad de S-001, sin pagos); estado de Q-002, Q-009 y Q-014 a Q-019 y de cada punto "a confirmar con S-001" (respondido, pregunta nueva o parte 2); el `expiration_time` por defecto que quedaba pendiente pasa a Q-503. Sin cambios de reglas, requisitos ni criterios. Sigue *Draft* | `/clarify` parte 1: Q-501 a Q-504 y Q-509 abiertas y bloqueantes |
