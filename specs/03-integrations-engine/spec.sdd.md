---
id: SPEC-03
modulo: integrations-engine
estado: Designed
track: S
version: 0.5.0
depende_de: [SPEC-00]
actualizado: 2026-12-04
---

# Módulo de Motor de Integraciones

## 1. Contexto y problema
Cada proveedor (Mercado Pago, Payway, Clover) tiene su API, sus montos, sus estados y sus errores. Si el núcleo del Hub conoce esos detalles, cada proveedor nuevo obliga a reescribir cobros, conciliación y reportes. Este módulo define el **contrato común** y el **registro** que aíslan al núcleo de los proveedores.

## 2. Objetivo
Permitir que el núcleo opere cualquier proveedor de pagos a través de un contrato único, de modo que **agregar un proveedor no requiera modificar el núcleo**.

## 3. Alcance
### 3.1 Incluido
- Interfaz que consume SPEC-04 (registry, esquema de campos, `IntegrationContext`, `ConnectionStatus`, errores):
  `specs/04-integration-management/design.md §3.6`.
- Contrato `BaseAdapter` y DTOs normalizados (cobro, devolución, evento de proveedor).
- `ProviderRegistry` (alta de adaptadores por `provider_code`, desde una lista explícita).
- Catálogo de **capacidades** (`Capability`), qué operación habilita cada una y su verificación.
- Taxonomía común de errores con bandera `retryable`.
- Cliente HTTP base (timeouts obligatorios, **sin reintentos internos**, redacción de secretos en logs); toda
  llamada de red de un adaptador pasa por él (RN-ENG-07, RN-ENG-20).
- `IntegrationContext` (qué recibe un adaptador).
- `FakeAdapter` determinista para pruebas del núcleo sin red.
- Test de arquitectura: el núcleo no importa de `providers/*`.
### 3.2 Fuera de alcance
- Adaptadores concretos (SPEC-05, 13, 14).
- Alta/edición de integraciones, almacenamiento de credenciales y OAuth (SPEC-04).
- Persistencia de cobros y estados (SPEC-06).
- Recepción HTTP de webhooks y deduplicación persistente de avisos (SPEC-07).
- UI.
- Operación de **actualización** de Stores/POS en el proveedor (Q-301): `ensure_*` solo crea o reusa.
- `get_refund` (Q-305): la devolución se confirma con `get_charge`.
- Capacidades `CARD_PAYMENT` y `SETTLEMENTS` (Q-319): vuelven cuando una spec defina su operación (SPEC-08, Payway/Clover).
- Campos y estados propios de Point (referencia del dispositivo, estados intermedios): los agrega SPEC-12 (Q-321).
- Número de versión del contrato (Q-322): la evolución sigue RN-ENG-21.

## 4. Actores y permisos
Módulo interno (sin endpoints propios salvo `GET /api/integrations/{id}/capabilities/`, que expone SPEC-04). No hay permisos de usuario propios.

## 5. Glosario del módulo
**Capability**: operación que un adaptador declara soportar. **IntegrationContext**: datos que el core entrega al adaptador por operación. **ProviderRef**: identificador del recurso en el proveedor.

## 6. Reglas de negocio
- **RN-ENG-01** Cada proveedor se implementa como un adaptador registrado con un `provider_code` único (`mercadopago`, `payway`, `clover`).
- **RN-ENG-02** Cada adaptador declara un conjunto **inmutable** de capacidades. El núcleo solo invoca operaciones cuya capacidad esté declarada; si no, se lanza `CapabilityNotSupported` **antes** de cualquier llamada externa. Qué operación habilita cada capacidad: RN-ENG-13.
- **RN-ENG-03** El adaptador recibe un `IntegrationContext` (integración, organización, ambiente, credenciales resueltas, configuración y el **identificador de cuenta** del proveedor que SPEC-04 guardó tras `test_connection`, o `None` si no lo conoce). No accede a la base de datos del núcleo ni a otras organizaciones, y no guarda la cuenta por su cuenta. *(Q-315.)*
- **RN-ENG-04** Las entradas y salidas son DTOs normalizados con `Decimal`. La conversión al formato del proveedor (strings, centavos enteros) ocurre **solo dentro del adaptador** (C-02, C-09). Invariantes de los montos: RN-ENG-14.
- **RN-ENG-05** Los errores del proveedor se traducen a: `ProviderAuthError`, `ProviderValidationError`, `ProviderRejected`, `ProviderNotFound`, `ProviderUnavailable` (retryable), `ProviderRateLimited` (retryable), `ProviderUnknown` (resultado ambiguo). Todos ellos, `CapabilityNotSupported` y `WebhookVerificationError` heredan de una base común `IntegrationError` que lleva `retryable`, `provider_code` y, opcional, `provider_error_code` (código de error del proveedor, no secreto; **nunca** el cuerpo de la respuesta). Además *(Q-310)*:
  - un timeout en una operación **no mutante** es `ProviderUnavailable(reason=timeout)` (en una mutante es `ProviderUnknown`, RN-ENG-11);
  - en una operación **mutante**, toda excepción que salga del adaptador y no sea de la taxonomía (bug, excepción de una biblioteca) la envuelve el motor en `ProviderUnknown(reason=adapter_error)` y se loguea con alerta; en una operación de **lectura** se propaga como bug, sin envolver;
  - reusar una clave de idempotencia con otro cuerpo (p. ej. un 409 del proveedor) es `ProviderValidationError(reason=idempotency_conflict, retryable=False)`, con alerta;
  - `ProviderRateLimited` lleva `retry_after` si el proveedor informa la espera.
- **RN-ENG-06** Las operaciones que mutan estado (`create_charge`, `cancel_charge`, `refund`) reciben `idempotency_key`; el adaptador la mapea al mecanismo del proveedor (C-03). El núcleo genera la clave como UUID (36 caracteres `[0-9a-f-]`); si un proveedor exige otro formato, el adaptador la deriva de forma **determinista** (la misma clave da siempre el mismo valor). En `ensure_store`/`ensure_pos` la idempotencia es "crear si no existe" por `external_key` (RN-ENG-12), sin `idempotency_key`. *(Q-312.)*
- **RN-ENG-07** Timeouts explícitos en toda llamada. El cliente HTTP del motor **no reintenta**: reintenta quien llama (las tareas Celery de SPEC-06 y SPEC-07), solo ante errores `retryable`, con operación idempotente y respetando `retry_after` si viene. Las operaciones síncronas que invoca SPEC-04 (p. ej. la prueba de conexión) no reintentan. *(Q-309.)*
- **RN-ENG-08** Las credenciales se resuelven just-in-time y nunca aparecen en logs, `repr`, excepciones ni trazas (C-06). El adaptador no las persiste. `Credentials` **no se puede serializar** (pickle o JSON lanzan error) y su `repr` está redactado, para que no lleguen a argumentos de Celery ni a Redis (ADR-0003 §7). *(Q-315.)*
- **RN-ENG-09** Un adaptador con capacidad `webhooks` implementa `verify_webhook` y `parse_webhook`; el núcleo persiste y procesa (RN-ENG-17). `verify_webhook` verifica sobre el **cuerpo crudo en bytes** y recibe el instante actual (`now`), con el que puede rechazar un aviso por antigüedad según la tolerancia que fija cada adaptador. Si la verificación falla se lanza `WebhookVerificationError`. *(Q-307.)*
- **RN-ENG-10** Agregar un proveedor = nuevo paquete en `providers/<x>/` + su entrada en la lista explícita de registro + su *feature flag* (RF-ENG-01). No se edita el núcleo. Si además hace falta una fila en una tabla `providers` depende de Q-416 de SPEC-04 (abierta; su recomendación es no tenerla). *(Q-318.)*
- **RN-ENG-11** Un timeout o respuesta ambigua tras una operación mutante produce `ProviderUnknown`; el núcleo **no reintenta a ciegas**. Camino normativo *(Q-306)*: reintentar con la **misma** clave de idempotencia y el **mismo** cuerpo. Si no tiene `ProviderRef` (timeout en `create_charge`) y la clave pudo haber expirado, el núcleo busca **primero** con `find_charge(external_reference)` y, si encuentra el cobro, usa ese resultado. Con `ProviderRef`, consulta con `get_charge` (también para devoluciones, RN-ENG-16). Variante de Mercado Pago: se confirma con S-001; si MP no permite buscar órdenes por `external_reference`, para ese adaptador rige la opción b) de Q-306 (su ventana de idempotencia tiene que ser mayor que la del job de recuperación de SPEC-06, como requisito explícito del adaptador) y esta regla se ajusta con historial. No bloquea al motor.
- **RN-ENG-12** *(Q-301.)* `ensure_store`/`ensure_pos` **nunca crean a ciegas**. Si en la cuenta ya existe un recurso con la misma `external_key`, el adaptador devuelve su `ProviderRef` **sin modificarlo**, aunque difieran el nombre u otros datos (el contrato no tiene operación de actualización). Excepción: en `ensure_pos`, si el POS existente cuelga de otro `store_ref`, se lanza `ProviderValidationError` con un `reason` propio (nombre en `design.md`). Si la consulta de existencia falla o es ambigua, se lanza `ProviderUnknown` o `ProviderUnavailable` y **no** se crea nada. Generaliza RN-MP-13 de SPEC-05.
- **RN-ENG-13** *(Q-302, Q-319.)* Cada capacidad habilita estas operaciones (tabla normativa). El control lo hace **el motor**, no cada adaptador, antes de cualquier llamada externa (RN-ENG-02). `test_connection` está siempre disponible. El registry **rechaza al iniciar** un adaptador que declara una capacidad de cobro (`QR_PAYMENT`, `POS_PAYMENT`) sin `PAYMENT_STATUS` (C-04: sin consulta no hay confirmación servidor-a-servidor ni vencimiento seguro).

  | Capacidad | Operaciones que habilita |
  |---|---|
  | `QR_PAYMENT` | `create_charge` con método de cobro QR |
  | `POS_PAYMENT` | `create_charge` con método de cobro en terminal |
  | `PAYMENT_STATUS` | `get_charge`, `find_charge` |
  | `CANCEL_CHARGE` | `cancel_charge` |
  | `REFUND` | `refund` |
  | `WEBHOOKS` | `verify_webhook`, `parse_webhook` |
  | `POS_MANAGEMENT` | `list_stores`, `list_pos`, `ensure_store`, `ensure_pos` |
  | (ninguna) | `test_connection` |

- **RN-ENG-14** *(Q-303; Q-304 para el monto de `refund`.)* Invariantes de dinero del contrato: todo monto (`CreateChargeRequest`, el `amount` de `refund`, `ChargeResult` y sus devoluciones, `RefundResult`) es `Decimal` cuantizado a **exactamente 2 decimales**, mayor que 0 y dentro de `max_digits=12`; un valor que no cumpla se **rechaza al construir** el DTO (o al invocar `refund`, sin llamada de red) y **nunca se redondea**. `currency` (ISO 4217) es obligatoria en `CreateChargeRequest` y `ChargeResult`; cada adaptador declara un conjunto **inmutable** de monedas soportadas (como las capacidades) y pedir una no soportada lanza `ProviderValidationError` **sin llamada de red**. `ChargeResult.amount` y `ChargeResult.currency` son los que **reporta el proveedor**, no los pedidos, para que SPEC-06 detecte diferencias (RN-CHG-08). Las conversiones a centavos o strings siguen solo dentro del adaptador (RN-ENG-04).
- **RN-ENG-15** *(Q-313.)* Todo `datetime` de los DTOs es *aware* en UTC: el DTO rechaza uno *naive* y el adaptador convierte desde la zona del proveedor. El vencimiento del cobro viaja en `CreateChargeRequest` como **duración** (`timedelta`) dentro del rango que declara el adaptador; fuera de ese rango se lanza `ProviderValidationError` sin llamada de red. `ChargeResult.expires_at` es el vencimiento que **fijó el proveedor** (UTC), y es el que usa SPEC-06 (RN-CHG-09).
- **RN-ENG-16** *(Q-304, Q-305.)* `refund` recibe **siempre** un `Decimal` explícito, que calcula SPEC-06 (RN-CHG-13): no existe `amount=None`. El adaptador elige la forma "total" o "parcial" del proveedor según ese monto; un monto mayor que el devolvible lo rechaza el proveedor y se traduce a `ProviderRejected`. `refund` devuelve `RefundResult` (RF-ENG-08) y la devolución se confirma consultando `get_charge`, cuyo `ChargeResult` incluye las devoluciones que informa el proveedor; no hay operación `get_refund`. Variante de Mercado Pago: se confirma con S-001; si la orden de MP no trae sus devoluciones, se revisa con la opción b) de Q-305 (`get_refund` con su capacidad), con historial. No bloquea al motor.
- **RN-ENG-17** *(Q-307.)* Un `ProviderEvent` es un **aviso**, nunca un estado que el núcleo aplique: no lleva `ProviderStatus`, y el núcleo (SPEC-06/07) confirma con `get_charge` antes de cambiar un cobro (C-04). Su `dedup_key` la arma el adaptador, estable para el mismo aviso reenviado. Si el evento trae `account_id` y es distinto del `account_id` de la integración por la que llegó, el núcleo lo **descarta** sin consultar ni cambiar cobros y emite una alerta. Si el evento trae `account_id` y la integración **no tiene** uno conocido, se procesa como aviso (se confirma con `get_charge` usando las credenciales de la integración, que acotan a su cuenta) y se emite una alerta *(Q-323)*. Variante de Mercado Pago: qué campo sirve de `dedup_key`, si el aviso trae la cuenta y qué tolerancia tiene su firma se confirman con S-001 (SPEC-05); la forma del DTO y la regla "aviso, no estado" no dependen de S-001.
- **RN-ENG-18** *(Q-320.)* Los DTOs del contrato (`ChargeResult`, `RefundResult`, `ProviderEvent`, `ConnectionStatus`) **nunca** llevan el cuerpo crudo del proveedor, ni completo ni redactado: el adaptador extrae campos normalizados. Si SPEC-08 necesita más datos (comisión, neto), se agregan campos con historial (RN-ENG-21). Qué datos del pagador se guardan es decisión del dueño (C-10).
- **RN-ENG-19** *(Q-311.)* `cancel_charge` sobre un cobro que el proveedor informa `CANCELED` o `EXPIRED` devuelve el `ChargeResult` actual sin error (idempotente, C-03); `FAILED` se trata igual, como cerrado *(Q-324)*; sobre uno `PAID`, `REFUNDED` o `PARTIALLY_REFUNDED` lanza `ProviderRejected(reason=charge_not_cancelable)`. Sobre uno `UNKNOWN` lanza `ProviderUnknown` *(Q-324)*. El adaptador no guarda estado: si quiere evitar la llamada de cancelación, consulta antes.
- **RN-ENG-20** *(Q-317.)* Toda llamada de red de un adaptador pasa por el cliente HTTP del motor (timeouts, redacción de secretos, log de RNF-ENG-02). Un SDK del proveedor solo se admite para funciones **puras, sin red** (p. ej. validar una firma) y con ADR (C-13). Si MP tiene un validador de firma reutilizable se confirma con S-001.
- **RN-ENG-21** *(Q-322, Q-321.)* El contrato no lleva número de versión: todo cambio va por ADR + historial de esta spec; un campo nuevo de DTO lleva valor por defecto; una operación nueva va siempre detrás de una capacidad nueva (los adaptadores que no la declaran no cambian); y la suite de contrato compartida corre contra todos los adaptadores registrados. Lo propio de Point no se agrega ahora: lo suma SPEC-12 con historial en esta spec (depende de Q-028/S-003).

## 7. Requisitos funcionales
- **RF-ENG-01** `ProviderRegistry.register(adapter_cls)` / `.get(provider_code)` / `.codes()`. Los adaptadores se registran desde una **lista explícita en settings**, cargada al iniciar la app (`AppConfig.ready()`), sin autodescubrimiento. Al iniciar falla si hay un código duplicado, si a un adaptador le falta su *feature flag* o si declara una capacidad de cobro sin `PAYMENT_STATUS` (RN-ENG-13). `get` de un código no registrado lanza `ProviderNotRegistered`; qué pasa con las integraciones existentes de ese proveedor es Q-422 de SPEC-04 (abierta). *(Q-318.)* (RN-ENG-01, RN-ENG-10)
- **RF-ENG-02** `Capability` enumera: `QR_PAYMENT`, `POS_PAYMENT`, `CANCEL_CHARGE`, `REFUND`, `PAYMENT_STATUS`, `WEBHOOKS`, `POS_MANAGEMENT`. *(Se agrega `CANCEL_CHARGE`: la propuesta no la incluía y MP la expone.)* `CARD_PAYMENT` y `SETTLEMENTS` salen del catálogo hasta que una spec defina su operación; agregar un valor después es compatible. En la API (`GET …/capabilities/` de SPEC-04) los valores viajan en minúscula, como en el glosario (`qr_payment`…). *(Q-319.)* Además de las capacidades, cada adaptador declara su conjunto inmutable de monedas (RN-ENG-14). (RN-ENG-02, RN-ENG-13)
- **RF-ENG-03** Contrato mínimo:
  - `test_connection() -> ConnectionStatus` — **sin efectos en el proveedor y repetible**: solo lee; llamarla dos
    veces (o repetirla tras un timeout) no crea, modifica ni borra nada en la cuenta. Lo verifica el test de contrato
    de cada adaptador (AC-ENG-11). *(Q-421 de SPEC-04, decidida el 2026-11-27.)*
  - `create_charge(req: CreateChargeRequest) -> ChargeResult` — el pedido lleva método de cobro, monto y `currency`
    (RN-ENG-14), `external_reference`, `idempotency_key` y vencimiento como duración (RN-ENG-15).
  - `get_charge(ref: ProviderRef) -> ChargeResult`
  - `find_charge(external_reference) -> ChargeResult | None` — sin efectos; `None` si el proveedor no tiene un cobro
    con esa referencia (RN-ENG-11, Q-306).
  - `cancel_charge(ref, idempotency_key) -> ChargeResult` (RN-ENG-19)
  - `refund(ref, amount: Decimal, idempotency_key) -> RefundResult` — `amount` obligatorio (RN-ENG-16, Q-304).
  - `verify_webhook(headers, query, raw_body: bytes, now) -> None` (RN-ENG-09)
  - `parse_webhook(body) -> ProviderEvent` (RF-ENG-09)
  - `list_stores()` / `list_pos(store_ref: ProviderRef | None = None)` / `ensure_store(...)` / `ensure_pos(...)`.
    `list_stores()` devuelve los Stores de la cuenta (referencia opaca y nombre), sin efectos, para que SPEC-04
    importe uno y valide que la referencia existe. *(Q-428 de SPEC-04, decidida el 2026-11-27.)* `list_pos` filtra
    por Store si recibe `store_ref`. Las dos devuelven la **lista completa** (el adaptador pagina por dentro) con un
    **tope duro**; si se supera, `ProviderValidationError(reason=too_many_resources)`. El valor del tope y si MP filtra
    por Store en el proveedor se fijan en `design.md` y con S-001 (Q-316). `ensure_store`/`ensure_pos`: RN-ENG-12.
  - Qué capacidad exige cada operación: RN-ENG-13.
  - *(Q-308.)* Las firmas que ya consume SPEC-04 (`design.md §3.6`: `codes()`, `capabilities` y `field_schema` como
    atributos de clase, sin instanciar ni descifrar; `BaseAdapter(context)`; `FieldSpec`;
    `ConnectionStatus(result, account_id, reason)`; `ProviderStore`, `ProviderPos`, `EnsureStore`, `EnsurePos`) son
    parte normativa de este contrato. Su forma exacta se fija en `design.md` de 03, respetando la de 04 o cambiándola
    con historial en las dos specs.
- **RF-ENG-04** `ChargeResult` incluye estado normalizado (`ProviderStatus`), `provider_ref`, `external_reference`, monto y moneda **reportados por el proveedor** (RN-ENG-14), el vencimiento fijado por el proveedor (`expires_at`, UTC; RN-ENG-15), la lista de devoluciones que informa el proveedor (`refund_ref`, monto y estado; RN-ENG-16) y datos de presentación (p. ej. `qr_data`). No lleva el cuerpo crudo (RN-ENG-18). (RN-ENG-04)
- **RF-ENG-05** `FakeAdapter` simula éxito, rechazo, timeout ambiguo, duplicado y webhooks, de forma configurable, y registra las operaciones que recibió (para que los tests comprueben qué se invocó y que `test_connection` no registra ninguna mutación). Con `POS_MANAGEMENT`, simula `list_stores`, `list_pos`, `ensure_store` y `ensure_pos` (este último con "crear si no existe" por clave estable). Además simula, de forma configurable: un recurso existente con la misma `external_key` (con otros datos o colgado de otro `store_ref`) y una consulta de existencia que falla; `find_charge`; devoluciones y su reflejo en `get_charge`; la cancelación según el estado del cobro; un monto reportado distinto del pedido; su conjunto de monedas y su rango de vencimiento; avisos con `dedup_key` y `account_id` elegidos; y una excepción fuera de la taxonomía. (RN-ENG-11, RN-ENG-12 a RN-ENG-19)
- **RF-ENG-06** *(Q-401 y Q-410 de SPEC-04, decididas el 2026-11-27.)* Cada adaptador declara, como parte del contrato, el **esquema de campos** que el núcleo tiene que pedir, validar y guardar: los de **credenciales**, los de **configuración** de la integración y, si declara `POS_MANAGEMENT`, los datos del **vínculo de una sucursal con la integración** (p. ej. la ubicación que el proveedor exige para su Store). Por cada campo: nombre, tipo, obligatorio, secreto/no secreto, validación de formato y texto de ayuda. El esquema es inmutable, como las capacidades (RN-ENG-02); el núcleo lo trata como datos opacos y no contiene nombres de campos de ningún proveedor (RN-ENG-10, C-09). El `FakeAdapter` declara un esquema configurable. *(Q-314.)* El esquema admite además `min`/`max` para enteros y un tipo `decimal`, y cada adaptador puede declarar un validador **puro** de clase (`validate_fields(values)`, sin red ni descifrado) para reglas que cruzan campos; los atributos exactos de `FieldSpec` (incluidos `label`, `choices` y `max_length` de SPEC-04 `design.md §3.6`) se fijan en `design.md` (Q-308). Los rangos concretos de MP son de SPEC-05. (RN-ENG-03, RN-ENG-10)
- **RF-ENG-07** *(Q-403 y Q-406 de SPEC-04, decididas el 2026-11-27.)* `ConnectionStatus` (resultado de `test_connection`) lleva un resultado normalizado: `CONNECTED` (las credenciales autentican; lleva el **identificador de cuenta** del proveedor, no secreto y obligatorio en este caso), `AUTH_INVALID` (el proveedor rechazó las credenciales, equivalente a `ProviderAuthError`) o `UNREACHABLE` (proveedor caído, 429 o timeout: `ProviderUnavailable`, `ProviderRateLimited` o falta de respuesta dentro del timeout); en los dos últimos, con el `reason` de la taxonomía de RN-ENG-05. Los demás errores de la taxonomía se lanzan como excepción (su efecto en SPEC-04 lo fija Q-425 de SPEC-04, decidida el 2026-11-27). `ConnectionStatus` no contiene credenciales ni el cuerpo crudo del proveedor (RN-ENG-08). El `FakeAdapter` puede configurarse para devolver cada resultado y un identificador de cuenta elegido. (RN-ENG-05, RN-ENG-08)
- **RF-ENG-08** *(Q-305.)* `RefundResult` lleva `refund_ref`, monto (RN-ENG-14) y estado ∈ {`PENDING`, `SUCCEEDED`, `FAILED`, `UNKNOWN`}. (RN-ENG-16)
- **RF-ENG-09** *(Q-307.)* `ProviderEvent` (resultado de `parse_webhook`) lleva `dedup_key`, `kind` ∈ {`CHARGE`, `REFUND`, `OTHER`}, `provider_ref`, `account_id` (`None` si el aviso no la trae) y `occurred_at` (UTC, RN-ENG-15); **no** lleva estado. (RN-ENG-17)

## 8. Requisitos no funcionales
- **RNF-ENG-01** Ninguna llamada externa sin timeout (conexión y lectura configurables).
- **RNF-ENG-02** Cada llamada al proveedor se registra con: proveedor, operación, duración, resultado, `idempotency_key`, **sin** credenciales ni cuerpo sensible.
- **RNF-ENG-03** Cobertura de pruebas del módulo ≥ 90 % (es contrato y base de todo).

## 9. Modelo conceptual de datos
Sin tablas propias. Las de integraciones y credenciales (y las del vínculo con la sucursal y la Caja) las crea SPEC-04 (`specs/04-integration-management/design.md §5`). Si existe además una tabla `providers` está **pendiente** de Q-416 de SPEC-04 (abierta; su recomendación es no tenerla y validar `provider_code` contra el `ProviderRegistry`). DTOs en memoria: `CreateChargeRequest`, `ChargeResult` (RF-ENG-04), `RefundResult` (RF-ENG-08), `ProviderEvent` (RF-ENG-09), `ProviderRef`, `IntegrationContext` (RN-ENG-03; `Credentials` no serializable, RN-ENG-08), `ConnectionStatus` (RF-ENG-07). Montos y fechas: RN-ENG-14 y RN-ENG-15. Ninguno lleva el cuerpo crudo del proveedor (RN-ENG-18).

## 10. Estados y transiciones
`ProviderStatus` normalizado (lo que un adaptador puede reportar): `PENDING`, `PAID`, `CANCELED`, `EXPIRED`, `REFUNDED`, `PARTIALLY_REFUNDED`, `FAILED`, `UNKNOWN`. `UNKNOWN` cubre también los estados intermedios que el motor no modela todavía (p. ej. los de Point, Q-321). El estado de una devolución es aparte (RF-ENG-08). La máquina de estados del cobro vive en SPEC-06.

## 11. Contratos
Interfaz Python (RF-ENG-03), capacidad por operación (RN-ENG-13), jerarquía de excepciones con base `IntegrationError` (RN-ENG-05) y `ProviderNotRegistered` del registry (RF-ENG-01). Sin endpoints propios. Evolución del contrato: RN-ENG-21.

## 12. Casos límite y excepciones
- El proveedor responde 5xx **después** de crear el recurso (resultado desconocido) → `ProviderUnknown` (RN-ENG-11).
- Timeout en `create_charge` sin `ProviderRef` → `find_charge(external_reference)` primero si la clave pudo expirar (RN-ENG-11).
- Reintento con la misma clave pero cuerpo distinto → `ProviderValidationError(reason=idempotency_conflict, retryable=False)` con alerta; el core **nunca** muta el cuerpo en un reintento (RN-ENG-05).
- Timeout en una lectura → `ProviderUnavailable(reason=timeout)`; excepción fuera de la taxonomía → RN-ENG-05.
- Credenciales vencidas durante la operación → `ProviderAuthError`. Sin renovación en el MVP (Q-409 de SPEC-04, 2026-11-27): SPEC-04 deja la integración en `credenciales inválidas` y la operación falla **sin reintento**; la renovación de tokens entra con OAuth.
- Límite de tasa (429) → `ProviderRateLimited` con `retry_after` si el proveedor lo informa; lo respeta quien reintenta, no el cliente HTTP (RN-ENG-07).
- `ensure_*` con una `external_key` que ya existe con otros datos → se reusa sin modificar; POS de otro Store → error (RN-ENG-12).
- Cancelar un cobro ya cerrado → RN-ENG-19.
- Aviso de webhook con `account_id` de otra cuenta → descarte con alerta (RN-ENG-17).
- Adaptador declara una capacidad que el ambiente de pruebas no soporta → el test de contrato lo marca como omitido con motivo, no como éxito.
- Respuesta del proveedor con estado que no conocemos → `ProviderStatus.UNKNOWN` (nunca se adivina).

## 13. Criterios de aceptación
- **AC-ENG-01** (RN-ENG-01) **Dado** un adaptador registrado con código `fake` **cuando** se pide `get("fake")` **entonces** se obtiene su clase; **y** registrar otro con el mismo código falla al iniciar.
- **AC-ENG-02** (RN-ENG-02) **Dado** un adaptador sin `REFUND` **cuando** el core invoca `refund` **entonces** se lanza `CapabilityNotSupported` y no hay llamada de red.
- **AC-ENG-03** (RN-ENG-10, C-09) **Dado** el código del núcleo **cuando** corre el test de arquitectura **entonces** ningún módulo fuera de `providers/` importa desde `providers/*`.
- **AC-ENG-04** (RN-ENG-05) **Dado** un 503 del proveedor **cuando** el adaptador lo traduce **entonces** lanza `ProviderUnavailable` con `retryable=True`; y un 401 lanza `ProviderAuthError` con `retryable=False`.
- **AC-ENG-05** (RN-ENG-08) **Dado** un `IntegrationContext` con token **cuando** se hace `repr()`, se loguea o se lanza una excepción **entonces** el token no aparece en ningún texto.
- **AC-ENG-06** (RN-ENG-11) **Dado** un `FakeAdapter` configurado con timeout ambiguo en `create_charge` **cuando** el core reintenta con la misma clave **entonces** se obtiene el mismo `ChargeResult` y no se crea un segundo recurso.
- **AC-ENG-07** (RN-ENG-04) **Dado** un monto `Decimal("1500.00")` **cuando** pasa por el contrato **entonces** nunca se convierte a `float` en el núcleo.
- **AC-ENG-08** (RN-ENG-07) **Dado** una llamada sin timeout configurado **cuando** se construye el cliente HTTP **entonces** falla con error de configuración.
- **AC-ENG-09** (RF-ENG-06) **Dado** el `FakeAdapter` con un esquema que declara un campo secreto obligatorio, uno no secreto con validación de formato y, con `POS_MANAGEMENT`, un dato del vínculo con la sucursal **cuando** el núcleo lee el esquema por el registry **entonces** obtiene cada campo con nombre, tipo, obligatoriedad, marca secreto/no secreto, validación y ayuda tal como se declararon; **y** el test de contrato falla si un adaptador registrado no declara su esquema.
- **AC-ENG-10** (RF-ENG-07) **Dado** el `FakeAdapter` configurado para cada resultado **cuando** se invoca `test_connection` **entonces** devuelve `CONNECTED` con el identificador de cuenta configurado, `AUTH_INVALID` o `UNREACHABLE` con su `reason`; **y** ninguna representación de `ConnectionStatus` (`repr`, log, serialización) contiene credenciales.
- **AC-ENG-11** (RF-ENG-03; Q-421 de SPEC-04) **Dado** cualquier adaptador registrado **cuando** su test de contrato invoca `test_connection` dos veces seguidas **entonces** las dos devuelven el mismo resultado y el adaptador no hizo ninguna operación mutante: en el `FakeAdapter`, ninguna mutación registrada; en un adaptador real, contra sus fixtures de sandbox, solo pedidos de lectura (sin `POST`/`PUT`/`PATCH`/`DELETE` que creen o cambien recursos). El test falla si un adaptador registrado no tiene este caso.
- **AC-ENG-12** (RF-ENG-03; Q-428 de SPEC-04) **Dado** un adaptador con `POS_MANAGEMENT` **cuando** se invoca `list_stores()` **entonces** devuelve los Stores de la cuenta con referencia y nombre, sin efectos; **dado** un adaptador sin `POS_MANAGEMENT` **cuando** el núcleo invoca `list_stores()` **entonces** se lanza `CapabilityNotSupported` y no hay llamada de red.
- **AC-ENG-13** (RN-ENG-12; Q-301) **Dado** un `FakeAdapter` con `POS_MANAGEMENT` y un Store existente con `external_key` `k1` y nombre `A` **cuando** el núcleo invoca `ensure_store` con `k1` y nombre `B` **entonces** recibe el `ProviderRef` del Store existente, el Fake no registra ninguna creación ni modificación y el Store sigue llamándose `A`.
- **AC-ENG-14** (RN-ENG-12; Q-301) **Dado** un POS existente con `external_key` `p1` colgado del Store `S1` **cuando** se invoca `ensure_pos` con `p1` y `store_ref` = `S2` **entonces** se lanza `ProviderValidationError` con su `reason` y no se registra ninguna mutación; **y dado** un `FakeAdapter` cuya consulta de existencia falla por timeout o es ambigua **cuando** se invoca `ensure_store` o `ensure_pos` **entonces** se lanza `ProviderUnknown` o `ProviderUnavailable` y no se registra ninguna creación.
- **AC-ENG-15** (RN-ENG-13; Q-302) **Dado** un adaptador que declara `QR_PAYMENT` o `POS_PAYMENT` sin `PAYMENT_STATUS` **cuando** se registra al iniciar la app **entonces** el inicio falla con un error de configuración que nombra el adaptador.
- **AC-ENG-16** (RN-ENG-13, RF-ENG-02; Q-302, Q-319) **Dado** un `FakeAdapter` al que le falta una capacidad de la tabla de RN-ENG-13 (un caso por capacidad) **cuando** el núcleo invoca una operación que esa capacidad habilita **entonces** el motor lanza `CapabilityNotSupported` sin invocar al adaptador ni hacer llamada de red; **y** `test_connection` se puede invocar en un adaptador sin capacidades; **y** los valores serializados de `Capability` son exactamente los siete de RF-ENG-02, en minúscula.
- **AC-ENG-17** (RN-ENG-14; Q-303, Q-304) **Dado** cada uno de los montos `Decimal("1500.5")`, `Decimal("1500.001")`, `Decimal("0.00")`, `Decimal("-1.00")` y uno de 13 dígitos **cuando** se construye con él un `CreateChargeRequest`, un `ChargeResult` o un `RefundResult`, o se invoca `refund` **entonces** falla sin redondear y sin llamada de red; **y** con `Decimal("1500.00")` se construye con el mismo valor exacto.
- **AC-ENG-18** (RN-ENG-14; Q-303) **Dado** un `FakeAdapter` que declara solo `ARS` **cuando** el núcleo invoca `create_charge` en `USD` **entonces** se lanza `ProviderValidationError` y no hay llamada de red; **y dado** un Fake configurado para reportar un monto distinto del pedido **cuando** se invoca `create_charge` o `get_charge` **entonces** `ChargeResult.amount` es el monto reportado, no el pedido.
- **AC-ENG-19** (RN-ENG-15; Q-313) **Dado** un `datetime` *naive* **cuando** se construye con él cualquier DTO del contrato **entonces** la construcción falla; **y dado** un vencimiento fuera del rango que declara el `FakeAdapter` **cuando** se invoca `create_charge` **entonces** se lanza `ProviderValidationError` sin llamada de red; **y dado** un Fake que fija un vencimiento propio **cuando** devuelve el `ChargeResult` **entonces** `expires_at` es ese vencimiento, *aware* en UTC.
- **AC-ENG-20** (RN-ENG-16, RF-ENG-08; Q-304, Q-305) **Dado** un adaptador con `REFUND` **cuando** se invoca `refund` con `amount=None` **entonces** falla sin llamada de red; **dado** un Fake con un cobro pagado **cuando** se invoca `refund` con un monto explícito **entonces** devuelve un `RefundResult` con `refund_ref`, monto y uno de los cuatro estados, **y** un `get_charge` posterior incluye esa devolución con el mismo `refund_ref`, monto y estado; **y dado** un Fake que rechaza un monto mayor que el devolvible **cuando** se invoca `refund` con ese monto **entonces** se lanza `ProviderRejected`.
- **AC-ENG-21** (RN-ENG-11, RF-ENG-03; Q-306) **Dado** un `FakeAdapter` con timeout ambiguo en `create_charge` que sí creó el cobro **cuando** el núcleo invoca `find_charge` con su `external_reference` **entonces** obtiene ese `ChargeResult` y el Fake no registra ninguna creación nueva; **y dado** que el cobro no se creó **cuando** invoca `find_charge` **entonces** obtiene `None`.
- **AC-ENG-22** (RN-ENG-09, RN-ENG-17, RF-ENG-09; Q-307) **Dado** un `FakeAdapter` con `WEBHOOKS` **cuando** `verify_webhook` recibe un cuerpo en bytes con un byte alterado, o un aviso más viejo que la tolerancia declarada respecto de `now` **entonces** lanza `WebhookVerificationError`; **y cuando** `parse_webhook` procesa dos veces el mismo aviso reenviado **entonces** los dos `ProviderEvent` tienen la misma `dedup_key` y ninguno tiene un campo de estado.
- **AC-ENG-23** (RN-ENG-18; Q-320) **Dado** un `FakeAdapter` cuya respuesta simulada del proveedor incluye un campo que el contrato no normaliza (un marcador) **cuando** devuelve un `ChargeResult`, `RefundResult` o `ProviderEvent` **entonces** ningún campo ni `repr` del DTO contiene el cuerpo crudo ni ese marcador.
- **AC-ENG-24** (RN-ENG-19; Q-311, Q-324) **Dado** un `FakeAdapter` con `CANCEL_CHARGE` y un cobro `CANCELED`, `EXPIRED` o `FAILED` **cuando** se invoca `cancel_charge` **entonces** devuelve el `ChargeResult` actual sin error; **y dado** un cobro `PAID`, `REFUNDED` o `PARTIALLY_REFUNDED` **cuando** se invoca `cancel_charge` **entonces** se lanza `ProviderRejected` con `reason=charge_not_cancelable`; **y dado** un cobro que el proveedor informa `UNKNOWN` **cuando** se invoca `cancel_charge` **entonces** se lanza `ProviderUnknown`.
- **AC-ENG-25** (RN-ENG-05; Q-310) **Dado** un `FakeAdapter` que lanza una excepción fuera de la taxonomía **cuando** ocurre en una operación mutante **entonces** el núcleo recibe `ProviderUnknown(reason=adapter_error)` y queda un log con alerta; **cuando** ocurre en una lectura **entonces** se propaga sin envolver; **y** un timeout en una lectura da `ProviderUnavailable(reason=timeout)`; **y** un conflicto de clave da `ProviderValidationError(reason=idempotency_conflict, retryable=False)` con alerta; **y** todas las excepciones de la taxonomía, `CapabilityNotSupported` y `WebhookVerificationError` son `IntegrationError` con `retryable` y `provider_code`.
- **AC-ENG-26** (RN-ENG-07; Q-309) **Dado** el cliente HTTP del motor contra un transporte simulado que responde 503, o 429 con espera informada **cuando** se hace la llamada **entonces** se envía un solo pedido (sin reintento interno) y se lanza `ProviderUnavailable`, o `ProviderRateLimited` con `retry_after`.
- **AC-ENG-27** (RN-ENG-03, RN-ENG-08; Q-315) **Dado** un `IntegrationContext` con credenciales y `account_id` **cuando** se intenta serializar las `Credentials` con pickle o con JSON **entonces** falla con error, y su `repr` no contiene ningún secreto; **y** el adaptador lee del contexto el `account_id` (o `None` si SPEC-04 no lo conoce).
- **AC-ENG-28** (RN-ENG-20; Q-317) **Dado** el código de `providers/*` **cuando** corre el test de arquitectura **entonces** ningún adaptador importa una biblioteca de cliente HTTP que no sea el cliente del motor, ni un SDK del proveedor que no esté permitido por ADR.
- **AC-ENG-29** (RF-ENG-01; Q-318) **Dado** el registry cargado desde la lista de settings **cuando** se pide `get` de un código no registrado **entonces** se lanza `ProviderNotRegistered`; **y dado** un adaptador de la lista sin su *feature flag* **cuando** inicia la app **entonces** el inicio falla; **y** `codes()` devuelve exactamente los códigos registrados.
- **AC-ENG-30** (RF-ENG-03; Q-316) **Dado** un `FakeAdapter` con `POS_MANAGEMENT` y POS en dos Stores **cuando** se invoca `list_pos(store_ref=S1)` **entonces** devuelve solo los POS de `S1`, y sin `store_ref` devuelve todos; **y dado** más recursos que el tope **cuando** se invoca `list_stores` o `list_pos` **entonces** se lanza `ProviderValidationError(reason=too_many_resources)`.
- **AC-ENG-31** (RN-ENG-06; Q-312) **Dado** una `idempotency_key` UUID **cuando** un adaptador la mapea al mecanismo del proveedor dos veces (incluido un reintento) **entonces** produce el mismo valor; lo verifica el test de contrato de cada adaptador.

## 14. Interfaz de usuario
No aplica.

## 15. Riesgos y supuestos
- Riesgo: abstracción demasiado genérica que no calce con Payway/Clover. Mitigación: validar el contrato contra las notas de Payway/Clover antes de congelarlo (se marcan **no verificadas** en `context/03`); el contrato evoluciona con ADR según RN-ENG-21.
- Riesgo: la variante de Mercado Pago de RN-ENG-11, RN-ENG-16, RN-ENG-17, RN-ENG-20 y RF-ENG-03 (`list_pos`) depende de S-001, sin ejecutar. Mitigación: la regla genérica del motor ya está fijada; si el spike muestra otra cosa, se aplica la opción alternativa decidida en cada Q con historial.
- Supuesto: un cobro del Hub = una operación del proveedor (SPEC-06).

## 16. Preguntas abiertas
Ver `clarifications.md`. **Q-301 a Q-322 están decididas por el dueño (2026-12-04)**, que aceptó la recomendación de todas, y aplicadas en esta versión: **no quedan bloqueantes de *Clarified***. Dependen de S-001 solo en la variante de Mercado Pago, sin bloquear al motor: Q-305, Q-306, Q-307, Q-315, Q-316, Q-317, Q-319 y Q-320. Q-321 depende de Q-028/S-003 (SPEC-12).

Q-323 y Q-324, surgidas al aplicar esas decisiones, también están decididas por el dueño (2026-12-04) y aplicadas en 0.4.1 (RN-ENG-17, RN-ENG-19, AC-ENG-24).

**Abiertas por `/design` (2026-12-04), no bloquean *Designed*, bloquean *Approved*:** Q-325 (`pos_ref` y `description` en `CreateChargeRequest`, formato de `external_reference`), Q-326 (un 5xx o un timeout en un pedido que escribe es `ProviderUnknown`) y Q-327 (error tipado cuando el proveedor reporta un monto o una fecha que no cumple RN-ENG-14/15). `design.md` toma la recomendación de cada una como supuesto (§11.3).

Q-002 (Point dentro del MVP → el catálogo de capacidades debe contemplarlo) y Q-007 (Charge + Refund, sin `Payment` separado) quedaron decididas el 2026-10-31 — ver `specs/00-platform/clarifications.md`.

Preguntas de SPEC-04 que tocan este contrato (`specs/04-integration-management/clarifications.md`):
- **Decididas el 2026-11-27:** Q-401 y Q-410 (esquema de campos, RF-ENG-06), Q-403 y Q-406 (`ConnectionStatus`, RF-ENG-07), Q-409 (§12, sin renovación), **Q-421** (`test_connection` sin efectos y repetible, RF-ENG-03 y AC-ENG-11), **Q-428** (`list_stores()` solo con `POS_MANAGEMENT`, RF-ENG-03 y AC-ENG-12) y Q-425 (efecto en SPEC-04 de los errores de `test_connection` que se lanzan como excepción).
- **Abiertas en 04, sin bloquear a 03:** Q-416 (tabla `providers`, §9 y RN-ENG-10) y Q-422 (provider que sale del registry o con su flag apagado, RF-ENG-01).
- `specs/04-integration-management/design.md §3.6` lista la interfaz del motor que consume SPEC-04 (registry, esquema de campos, `IntegrationContext`, `ConnectionStatus`, errores); el diseño de este módulo tiene que respetarla o cambiarla con historial en las dos specs.

### Pendientes de aplicar en otras specs (con Historial), antes de *Approved*
Esta versión no edita otras specs. Las decisiones del 2026-12-04 implican:
- **SPEC-04 `design.md §3.6`** (Q-308, Q-314, Q-315, Q-316, y lo que consume de Q-301, Q-318 y Q-319): `FieldSpec` con `min`/`max` y tipo `decimal`, y `validate_fields`; `IntegrationContext.account_id` y `Credentials` no serializable; `list_pos(store_ref)`, tope y `reason=too_many_resources`; `reason` de `ensure_pos` con otro Store; `ProviderNotRegistered`; capacidades sin `card_payment`/`settlements`, en minúscula, en `GET …/capabilities/`.
- **SPEC-05:** RNF-MP-02 sin reintentos internos (Q-309); RN-MP-09 alineada a RN-ENG-19 (Q-311); RN-MP-13 pasa a citar RN-ENG-12 (Q-301); RN-MP-06 con SDK solo para funciones puras y con ADR (Q-317); RF-MP-03 con monto explícito (Q-304); RN-MP-11 como rango de duración declarado (Q-313); §12 con `find_charge` (Q-306). Las variantes que dependen de S-001 se confirman con el spike.
- **SPEC-06:** RN-CHG-05 usa `find_charge` (Q-306); RN-CHG-08 compara con el monto reportado (Q-303); RN-CHG-09 usa `ChargeResult.expires_at` (Q-313); RN-CHG-13 pasa siempre un monto explícito y confirma devoluciones con `get_charge` (Q-304, Q-305); RN-CHG-07 trata el evento como aviso (Q-307).
- **SPEC-07** (por redactar): deduplicación por `dedup_key`, `verify_webhook` con el cuerpo crudo en bytes un AC para el descarte con alerta de un aviso de otra cuenta (Q-307) y otro para el aviso con `account_id` sobre una integración sin cuenta conocida, que se procesa con alerta (Q-323).
- **SPEC-08 / SPEC-12** (futuras): reintroducir `SETTLEMENTS` con su operación (Q-319) y los campos que hagan falta en los DTOs (Q-320); campos y estados de Point (Q-321).

## 17. Trazabilidad
Se completa al generar `tasks.md`. Decisiones → IDs: Q-301 → RN-ENG-12, AC-ENG-13/14 · Q-302 → RN-ENG-13, AC-ENG-15/16 · Q-303 → RN-ENG-14, AC-ENG-17/18 · Q-304/Q-305 → RN-ENG-16, RF-ENG-08, AC-ENG-20 · Q-306 → RN-ENG-11, AC-ENG-21 · Q-307 → RN-ENG-09/17, RF-ENG-09, AC-ENG-22 · Q-308 → RF-ENG-03 · Q-309 → RN-ENG-07, AC-ENG-26 · Q-310 → RN-ENG-05, AC-ENG-25 · Q-311 → RN-ENG-19, AC-ENG-24 · Q-312 → RN-ENG-06, AC-ENG-31 · Q-313 → RN-ENG-15, AC-ENG-19 · Q-314 → RF-ENG-06 · Q-315 → RN-ENG-03/08, AC-ENG-27 · Q-316 → RF-ENG-03, AC-ENG-30 · Q-317 → RN-ENG-20, AC-ENG-28 · Q-318 → RF-ENG-01, RN-ENG-10, AC-ENG-29 · Q-319 → RF-ENG-02, AC-ENG-16 · Q-320 → RN-ENG-18, AC-ENG-23 · Q-321/Q-322 → RN-ENG-21 · Q-323 → RN-ENG-17 · Q-324 → RN-ENG-19, AC-ENG-24.

## 18. Historial de cambios
| Versión | Fecha | Cambio | Motivo |
|---|---|---|---|
| 0.1.0 | 2026-10-30 | Borrador inicial | — |
| 0.1.1 | 2026-10-31 | §16 actualizada | Q-002 y Q-007 decididas |
| 0.2.0 | 2026-11-27 | Nuevo RF-ENG-06 (esquema de campos de credenciales, configuración y vínculo con la sucursal que declara el adaptador) con AC-ENG-09; nuevo RF-ENG-07 (`ConnectionStatus` con resultado normalizado `CONNECTED`/`AUTH_INVALID`/`UNREACHABLE` e identificador de cuenta no secreto) con AC-ENG-10; §12 corregido: sin renovación ni reintento ante `ProviderAuthError` en el MVP. Q-421 de SPEC-04 (`test_connection` sin efectos) sigue abierta y no se aplica | Decisiones del dueño del 2026-11-27 en SPEC-04: Q-401, Q-403, Q-406, Q-409 y Q-410 |
| 0.3.0 | 2026-11-27 | RF-ENG-03: `test_connection` sin efectos en el proveedor y repetible (Q-421), con AC-ENG-11 en el test de contrato de cada adaptador; nueva operación `list_stores()`, solo con `POS_MANAGEMENT` (Q-428), con AC-ENG-12. RF-ENG-05: el `FakeAdapter` registra las operaciones recibidas y simula las de `POS_MANAGEMENT`. RF-ENG-07: Q-425 de SPEC-04 figura como decidida. §9: la tabla `providers` queda pendiente de Q-416 de SPEC-04 (abierta). §16: lista las preguntas de SPEC-04 que tocan este contrato. Sigue *Draft* | Decisiones del dueño del 2026-11-27 en SPEC-04 (Q-421, Q-425, Q-428) y no bloqueantes del reviewer del PR #157 |
| 0.3.1 | 2026-12-04 | §16: puntero a `clarifications.md` (Q-301 a Q-322); reemplaza "Ninguna bloqueante". Sin cambios de reglas, requisitos ni criterios. Sigue *Draft* | `/clarify`: Q-301 a Q-307 abiertas y bloqueantes |
| 0.4.0 | 2026-12-04 | Pasa a *Clarified*. Nuevas RN-ENG-12 a RN-ENG-21 (`ensure_*` nunca crea a ciegas; tabla capacidad → operación y `PAYMENT_STATUS` obligatoria con capacidad de cobro; invariantes de dinero y monedas declaradas; fechas UTC y vencimiento como duración; `refund` sin `None` y confirmación por `get_charge`; evento como aviso, `dedup_key` y descarte por cuenta distinta; sin cuerpo crudo; `cancel_charge` sobre cobros cerrados; red solo por el cliente del motor; evolución del contrato sin versión). Cambian RN-ENG-02/03/04/05/06/07/08/09/10/11 (contexto con `account_id`, base `IntegrationError` y casos de Q-310, formato de `idempotency_key`, sin reintentos en el cliente, `Credentials` no serializable, `verify_webhook` con bytes y `now`, registro explícito + flag, `find_charge`). RF-ENG-01/02/03/04/05/06 actualizados (`codes()`, `ProviderNotRegistered`, catálogo sin `CARD_PAYMENT`/`SETTLEMENTS` y en minúscula, `find_charge`, `refund` con monto obligatorio, `list_pos(store_ref)` con tope, firmas de 04 normativas, `ChargeResult` ampliado, `FieldSpec` y `validate_fields`); nuevos RF-ENG-08 (`RefundResult`) y RF-ENG-09 (`ProviderEvent`). Nuevos AC-ENG-13 a AC-ENG-31. §3, §9 a §12, §15 a §17 actualizados; §16 lista los cambios pendientes en SPEC-04/05/06/07/08/12. Nuevas Q-323 y Q-324, abiertas y no bloqueantes de *Clarified* | Decisiones del dueño del 2026-12-04 (Q-301 a Q-322) |
| 0.4.1 | 2026-12-04 | RN-ENG-17: un aviso con `account_id` sobre una integración sin cuenta conocida se procesa como aviso (confirmación con `get_charge` con las credenciales de la integración) y con alerta (Q-323). RN-ENG-19 y AC-ENG-24: `cancel_charge` sobre `FAILED` devuelve el `ChargeResult` actual sin error; sobre `UNKNOWN`, `ProviderUnknown` (Q-324). El dueño confirma que las invariantes de dinero de RN-ENG-14 alcanzan al monto de `refund` y que un vencimiento fuera de rango es `ProviderValidationError` sin red (RN-ENG-15); sin cambio de texto. §16: no quedan preguntas abiertas de 03; pendiente de SPEC-07 ampliado. Sigue *Clarified* | Decisiones del dueño del 2026-12-04 (Q-323, Q-324 y confirmación de dos interpretaciones de 0.4.0) |
| 0.5.0 | 2026-12-04 | Pasa a *Designed*: nuevo `design.md` (motor en `apps/integrations/engine/`, Fake en `providers/fake/`, confirmación pieza por pieza de 04 `design.md §3.6`) y ADR-0012/ADR-0013 *Propuestos*. §16: Q-325, Q-326 y Q-327 abiertas (no bloquean *Designed*; sí *Approved*). Sin cambios en RN, RF, RNF ni AC | `/design` |
