# Aclaraciones — Módulo 05-mercadopago-adapter

> Estado: **parte 1 de 2, bloqueantes decididas** (2026-12-29). `/clarify` sobre `spec.sdd.md` 0.2.1 (*Draft*)
> con lo que respondió la **primera mitad de S-001** (sin pagos, 2026-12-26, #334). El dueño decidió el 2026-12-29
> las cinco preguntas que bloqueaban *Clarified* en esta parte: **Q-501** (opción b)) y **Q-502, Q-503, Q-504 y
> Q-509** (opción a) de cada una), aplicadas en `spec.sdd.md` 0.3.0 (marcadas `✅ DECIDIDO` abajo). Siguen abiertas
> **Q-505 a Q-508 y Q-510**, que bloquean *Designed*, no *Clarified*. La spec sigue *Draft*: no pasa a *Clarified*
> hasta cerrar la parte 2, que se abre después de la segunda mitad de S-001 (pagos, webhooks y devoluciones), sigue
> esta numeración y parte de lo que lista §5. **Bloquea = Sí** impide pasar `spec.sdd.md` a *Clarified*; "bloquea
> *Designed*" impide cerrar `design.md`, no *Clarified*. La columna "Decisión" queda vacía hasta que responda el
> dueño: una recomendación no es una decisión.
>
> Fuentes: `specs/00-platform/spikes/S-001-mp-sandbox.md` ("Progreso" y "Sorpresas e impacto"; "sorpresa N" es la
> de SPEC-05), `context/worklog/2026-12-26-s001-no-payment.md`, `context/03-mercadopago-api-notes.md` (§2, §5, §9 y
> la tabla §9.1, "Documentado vs real"), las fixtures saneadas de
> `backend/apps/integrations/providers/mercadopago/fixtures/` (se citan por nombre, sin `.json`),
> `context/09-cuenta-sandbox-mp-datos-reales.md` (§2, §3 y §9) y, de SPEC-03, `clarifications.md` (Q-305 a Q-307,
> Q-313, Q-315 a Q-317, Q-326, Q-330 y Q-333), `design.md` (§3.4, §3.5, §3.7, §3.13 y §11.2, H-01 a H-03), y los
> seguimientos para SPEC-05 de `tasks.md` (de "De #210" a "De #234" y "Cobertura AC → tareas") y de
> `verification.md §8`.
>
> Ya decididas en otros documentos (no se repreguntan, se citan): las de SPEC-03 que lista `spec.sdd.md §16` y, de
> `specs/00-platform/clarifications.md`, Q-002, Q-014, Q-016 (dónde se muestra) y Q-018 (por Q-411 de SPEC-04). El
> estado de cada pregunta de 00 que lista §16 está en §4.2.

## 1. Preguntas

### 1.1 Bloquean *Clarified* (decididas el 2026-12-29)

| ID | Pregunta | Por qué importa | Opciones | Recomendación | ¿Bloquea? | Decisión (fecha) | Afecta |
|---|---|---|---|---|---|---|---|
| Q-501 | **Monto mínimo.** MP rechaza una orden de menos de `15.00` (`14.99` falla, `15.00` pasa), y ese mínimo no está documentado. ¿Dónde se aplica y con qué error? | Zona roja (dinero). MP lo informa con `400 property_value`, el mismo código que usa para un monto con 3 decimales, pagos que no suman el total o un vencimiento fuera de rango: el motivo solo está en el texto de `details`. Con la traducción genérica de un `400`, ni 06 ni el ERP pueden decir "monto menor que el mínimo". El valor sale del sandbox; en producción no se probó. | a) Constante del adaptador: el gancho de `create_charge` lo rechaza sin red con `ProviderValidationError(reason=amount_below_minimum)`, un motivo nuevo en el `ErrorReason` cerrado de 03 (con historial); b) atributo declarado `min_charge_amount` (como `charge_expiration`), que el método plantilla comprueba sin red, igual que la moneda y el vencimiento (RN-ENG-14/15), con el mismo motivo nuevo; 06 lo puede leer antes de guardar el cobro: atributo y motivo nuevos en 03 (ADR e historial, RN-ENG-21); c) sin validación previa: se manda, y el adaptador reconoce el `400` por el texto de `details` (frágil) o lo deja como un `400` más | **b)**: sigue el patrón de la moneda y el vencimiento, falla antes de la red y deja a 06 decidir qué ve el ERP (pendiente para su `/clarify`, spike, "SPEC-06"). Valor `15.00`, anotado como "observado en sandbox" hasta confirmarlo en producción. Evidencia: `order_create_400_amount_below_minimum`; context/03 §9.1, fila "Monto mínimo"; sorpresa 1 | **Sí** (zona roja: dinero; hoy un monto menor que el mínimo no tiene comportamiento definido) | ✅ DECIDIDO por el dueño (2026-12-29): **b)** atributo declarado `min_charge_amount` (`Decimal("15.00")`, observado en sandbox; confirmar en producción), que el motor comprueba sin red con el motivo nuevo `amount_below_minimum`. Aplicada en RF-MP-01, §12 y AC-MP-13 (spec 0.3.0); el atributo y el motivo entran en SPEC-03 con ADR e historial en el `/design` de 05, y qué ve el ERP lo decide el `/clarify` de 06 | RF-MP-01, RF-MP-02, §12 (AC nuevo); SPEC-03 `design.md §3.4` y §3.7; SPEC-06 |
| Q-502 | **`expires_at`.** La orden no trae fecha de vencimiento: solo repite la duración pedida (`expiration_time`) junto a `created_date`. ¿De dónde sale `ChargeResult.expires_at`, que RN-MP-11 define como "el vencimiento que fija MP, convertido a UTC"? | Zona roja (estados del cobro). SPEC-06 usa `expires_at` para el vencimiento seguro (RN-CHG-09: pasados `expires_at` y 60 s, consulta al proveedor antes de marcar `expired`); si sale mal, vence un cobro que se está pagando o consulta de más. RN-MP-11 supone una fecha que MP no da; RN-ENG-15 de 03 habla del vencimiento que "fijó el proveedor". | a) `created_date` + `expiration_time`, los dos de la respuesta de MP (su reloj), en UTC; si falta alguno o no se puede leer, `invalid_provider_response` (Q-327); RN-MP-11 pasa a decir que se calcula así; b) `expires_at = None` y 06 calcula con su reloj desde que guardó el cobro: cambia RN-CHG-09; c) el adaptador lo calcula con el reloj del Hub al recibir la respuesta: en un reintento con la misma clave la orden es la original y esa hora ya no es la de creación | **a)**: usa solo datos de MP y da lo mismo al crear, al repetir con la misma clave (`order_create_same_key_same_body_201`) y al buscar (`orders_search_by_external_reference_200`). Con `PT30S`, MP cerró la orden 30,75 s después de `created_date` (`order_get_expired_200`): 0,75 s más tarde que el cálculo, dentro de los 60 s de RN-CHG-09. Evidencia: `order_create_dynamic_201` (sin fecha de vencimiento); context/03 §9.1, filas "Vencimiento en la respuesta" y "Vencimiento"; sorpresa 2 | **Sí** (zona roja: estados; RN-MP-11 tal como está no se puede implementar) | ✅ DECIDIDO por el dueño (2026-12-29): **a)** `expires_at` = `created_date` + `expiration_time` de la respuesta de MP, en UTC; si falta alguno o no se puede leer, `invalid_provider_response` (Q-327). Aplicada en RN-MP-11 y AC-MP-14 (spec 0.3.0); la lectura de "fijó el proveedor" en RN-ENG-15 de SPEC-03 se revisa en el `/design` de 05 y, si hace falta, se ajusta con historial | RN-MP-11, RF-MP-03; SPEC-03 RN-ENG-15 (lectura de "fijó el proveedor"); SPEC-06 RN-CHG-09 |
| Q-503 | **Vencimiento por defecto** (pendiente de §16). ¿Qué módulo aplica el `expiration_time` por defecto (`PT15M`) al armar el `CreateChargeRequest`, y sigue siendo configurable por integración (RN-MP-11, §9)? | El contrato exige la duración en cada pedido (`CreateChargeRequest.expires_in`, sin `None`; 03 `design.md §3.5`): el adaptador nunca recibe un pedido sin ella. El cuerpo de un reintento no puede cambiar (RN-MP-04), así que la duración se fija una vez, antes del primer envío, y MP la repite tal cual en la orden. Si 06 leyera el campo `expiration_time` de la configuración de MP, el núcleo dependería de un campo propio de un proveedor. | a) La aplica 06 al guardar el cobro en `creating` (RN-CHG-05), con un valor del Hub (`PT15M`, salvo que el `/clarify` de 06 decida otro o deje que el ERP pida uno dentro de `charge_expiration`), y la guarda para los reintentos; el adaptador no completa nada y `expiration_time` sale de la configuración de MP (§9); b) la aplica 06 con el valor de cada integración (`expiration_time`, `PT15M` por defecto), que el motor le entrega de forma genérica (un atributo o un gancho puro nuevo): cambia 03 (ADR e historial); c) la aplica el adaptador con su configuración cuando el pedido no trae duración (`expires_in` opcional): cambia 03 y, si la configuración cambia entre el envío y un reintento, cambia el cuerpo (`idempotency_conflict`, RN-MP-04) | **a)**: no cambia el contrato ni agrega una abstracción sin un caso que la pida (ADR-0011); si después hace falta por integración, b) se suma con historial. `PT15M` es también el valor por defecto de MP según su documentación (context/03 §2, fila `expiration_time`); S-001 siempre mandó la duración. Evidencia: `order_create_dynamic_201` y `order_create_expiration_pt4h_201` (MP repite la duración recibida) | **Sí** (RN-MP-11 y §9 dependen de la respuesta; §16 lo dejó para este `/clarify`) | ✅ DECIDIDO por el dueño (2026-12-29): **a)** la duración por defecto la aplica 06 con un solo valor del Hub (`PT15M`, salvo que su `/clarify` elija otro) al guardar el cobro en `creating`, y la reusa en los reintentos; sin valor por integración. Aplicada en RN-MP-11 y §9 (spec 0.3.0) y como puntero en §16 de SPEC-06 (0.2.3) | RN-MP-11, RF-MP-02, §9; SPEC-06 RN-CHG-05 y RF-CHG-01; esquema de campos de MP (SPEC-04) |
| Q-504 | **Ventana de `find_charge`.** `GET /v1/orders` busca por `external_reference`, pero exige `begin_date` y `end_date`, y el contrato es `find_charge(external_reference)`, sin fecha. ¿Cómo sabe el adaptador en qué ventana buscar? | Zona roja (idempotencia, dinero). 06 usa `find_charge` para recuperar un cobro en `creating` sin `ProviderRef` cuando la clave pudo expirar (RN-CHG-05, RN-ENG-11); mientras la clave siga vigente, repetir el pedido devuelve la misma orden (`order_create_same_key_same_body_201`). Una ventana que no cubre la orden da `None` y 06 reintentaría la creación: con la clave vencida en MP, otra orden (otro QR) para la misma venta. La ventana de la clave de MP no se midió. | a) `find_charge` recibe además desde cuándo buscar: el momento en que 06 guardó el cobro en `creating` (RN-CHG-05); el adaptador busca desde ahí, menos un margen de reloj, hasta ahora: cambia el contrato de 03 (*Approved*), con ADR e historial (RN-ENG-21); b) sin cambiar la firma de `find_charge`: el adaptador busca hacia atrás desde ahora en una ventana fija que declara (un atributo nuevo en 03, como `list_limit`, con ADR e historial), y 06 se compromete a recuperar dentro de ella (fuera de la ventana, un `None` no prueba que la orden no exista); c) la opción b) de Q-306 para MP: no buscar y depender de la ventana de la clave de MP, que no se conoce | **a)**: acota la búsqueda con un dato que 06 ya guarda y no depende de cuándo corre la recuperación. Sin probar: el largo máximo de la ventana, hasta cuándo atrás busca y sobre qué fecha filtra (medirlo en la segunda mitad; no pide pagos). Evidencia: `orders_search_400_missing_dates` (sin fechas, `400 missing_required_params`), `orders_search_by_external_reference_200` (con fechas trae las dos órdenes de la referencia), `orders_search_by_external_reference_200_empty`; context/03 §9.1, fila "Buscar órdenes"; sorpresa 4 | **Sí** (zona roja: idempotencia; cambia el contrato del motor) | ✅ DECIDIDO por el dueño (2026-12-29): **a)** `find_charge` recibe además `since`, el momento en que 06 guardó el cobro en `creating`, y el adaptador busca desde `since` menos un margen de reloj (lo fija `design.md`) hasta ahora. Aplicada en RF-MP-03, §12 y AC-MP-15 (spec 0.3.0); la firma nueva entra en SPEC-03 con ADR e historial en el `/design` de 05 | RF-MP-03, §12; SPEC-03 RN-ENG-11, RF-ENG-03 y `design.md §3.4` (firma de `find_charge`); SPEC-06 RN-CHG-05 |
| Q-509 | **País y ambiente en la prueba de conexión.** `GET /users/me` devuelve `site_id` (`MLA` en S-001) y, en un usuario de prueba, el tag `test_user`; las credenciales de prueba también empiezan con `APP_USR`, así que el token no dice si la cuenta es de prueba. ¿La prueba de conexión comprueba que la cuenta sea de Argentina y que su tipo coincida con el ambiente de la integración (`test` o `production`)? | Zona roja (dinero). Una integración de producción con el token de un usuario de prueba marcaría como pagados cobros sin dinero real; una de prueba con un token real cobraría dinero real. Una cuenta de otro país crea órdenes en otra moneda (el pedido no la lleva): el motor la informa como la reporta MP (RN-ENG-14) y recién 06 ve la diferencia (RN-CHG-08), con la orden ya creada en MP. | a) Las dos comprobaciones: si no coinciden, la prueba falla (no conecta) con un motivo propio y no se guarda la cuenta; b) solo el país; c) ninguna: RF-MP-06 como está (solo valida el token) | **a)**, después de confirmar con una cuenta real que no trae `test_user` (S-001 usó solo un usuario de prueba). Evidencia: `users_me_200` (`site_id`, `tags`); context/03 §9.1, fila "Identidad del token"; README de las fixtures (credenciales `APP_USR` de un usuario de prueba) | **Sí** (zona roja: dinero; cambia RF-MP-06) | ✅ DECIDIDO por el dueño (2026-12-29): **a)** la prueba de conexión comprueba el país (`site_id` = `MLA`) y el ambiente (tag `test_user` ⇔ `test`); si alguno no coincide, falla con un motivo propio, no conecta y no se guarda la cuenta. Antes de implementarla, confirmar con una cuenta real que no trae `test_user`. Aplicada en RF-MP-06, §12 y AC-MP-16 (spec 0.3.0); el motivo entra en SPEC-03 y su texto en SPEC-04 en el `/design` de 05 | RF-MP-06, §9 (`environment`); SPEC-04 RN-INT-19 y Q-425; SPEC-03 `ErrorReason` |

### 1.2 No bloquean *Clarified* (bloquean *Designed* o una tarea)

| ID | Pregunta | Por qué importa | Opciones | Recomendación | ¿Bloquea? | Decisión (fecha) | Afecta |
|---|---|---|---|---|---|---|---|
| Q-505 | **Tope del vencimiento.** MP acepta de 30 s a 12.960.000 s (150 días); el `PT3H` de RN-MP-11 salió de una lectura vieja de la documentación. ¿El Hub mantiene `PT3H` como tope propio? | `charge_expiration` es el rango que el motor valida sin red (RN-ENG-15). Un cobro pendiente por días deja abierta la venta en el ERP, mantiene al poller de 06 consultando y, si 06 permite un solo cobro pendiente por Caja, la bloquea. | a) Mantener `PT30S`–`PT3H`, ahora como tope del Hub (RN-MP-11 lo dice así, no como límite de MP); b) usar el rango de MP, `PT30S`–`PT3600H`; c) otro tope que fije el dueño | **a)**: un QR dinámico de caja se paga en minutos y el valor por defecto es `PT15M`; si un caso pide más, se sube con historial. Evidencia: `order_create_400_expiration_out_of_range` ("between 30 and 12960000 seconds"), `order_create_expiration_pt4h_201` (`PT4H` aceptado); context/03 §9.1, fila "Rango de `expiration_time`"; sorpresa 3 | No (el texto actual se puede implementar; bloquea *Designed*: valor de `charge_expiration`) | | RN-MP-11, RF-MP-01; SPEC-06 |
| Q-506 | **Nombre del POS.** En MP el `name` de un POS es opcional y de hasta 45 caracteres (según la referencia; S-001 siempre lo mandó y no probó sin él ni más largo), pero RN-MP-12 y §12 lo piden obligatorio y la Caja de 04 admite hasta 120 (`integrations_cashregister.name`). (1) ¿Sigue obligatorio como regla del Hub? (2) ¿Qué pasa con un nombre de más de 45? (3) Al importar, ¿cómo se lista un POS de MP sin `name`? | (2) Sin regla, una Caja con un nombre de 46 a 120 caracteres falla en MP con un error genérico. (3) El contrato pide `ProviderPos.name` de 1 a 255 caracteres (03 `design.md §3.5`): un solo POS sin nombre en la cuenta haría fallar `list_pos` entero (`invalid_provider_response`) y 04 no podría importar ninguno. | a) (1) Sí, obligatorio (04 ya lo exige no vacío); (2) el adaptador manda los primeros 45 caracteres y la Caja conserva el suyo, como Q-437 a) de 04 con los caracteres que el motor no admite; (3) se lista con su `external_id` como nombre; b) (2) el adaptador lo rechaza sin red con un motivo propio y 04 pide acortarlo; (3) el POS sin nombre no se lista; c) (2) 04 limita el nombre de la Caja a 45 (cambio en 04, *Approved*, para todo proveedor) | **a)**: en MP el nombre es descriptivo (lo que identifica al POS es su `external_id`, único por cuenta) y el usuario no hizo nada mal: el criterio de Q-437 a). Evidencia: context/03 §5, fila "Crear caja" (`name` opcional, máx. 45, según la referencia), y §9.1, fila "Crear caja" (todos los pedidos llevaron `name`); `pos_create_201`; sorpresa 8 | No (bloquea *Designed*) | | RN-MP-12, §12, RF-MP-05; SPEC-04 RN-INT-12 (Q-437) |
| Q-507 | **POS de un Store recién creado.** Crear un POS medio segundo después de crear su Store falló con `400 non_existent_external_store_id`, aunque el pedido llevaba `store_id` y `external_store_id`; un minuto después, el mismo cuerpo pasó (el mínimo no se midió). ¿Cómo informa el adaptador ese `400`? | 04 crea el vínculo de la sucursal (`ensure_store`) y la Caja (`ensure_pos`) en pedidos separados que el usuario puede hacer seguidos. Las operaciones de 04 no reintentan (RNF-MP-02): con la traducción genérica de un `400`, el usuario ve un error de datos que no lo es y no sabe que alcanza con esperar. El mismo código podría salir si el Store ya no existe en MP (no se probó). | a) `ProviderUnavailable` (reintentable) con un motivo propio, y 04 dice que un Store recién creado en MP puede tardar un minuto en aceptar cajas; b) `ProviderValidationError` genérico (el usuario reintenta sin saber por qué); c) el adaptador espera y reintenta dentro de la operación (contra RNF-MP-02 y el tope de 30 s por operación, Q-334 de 03) | **a)**, y medir en la segunda mitad (no pide pagos) si mandar solo `store_id` lo evita y cuánto tarda. El reintento que pasó usó otra `X-Idempotency-Key`: si MP guarda el `400` bajo la clave, repetirla fallaría igual (§6). Evidencia: `pos_create_400_non_existent_external_store_id`, `pos_create_201`; context/03 §9.1, fila "Crear caja"; sorpresa 8; worklog, "Qué se hizo", punto 2 | No (bloquea *Designed*) | | RF-MP-05, RN-MP-13, RNF-MP-02; SPEC-03 `ErrorReason`; SPEC-04 (texto del error) |
| Q-508 | **`401` y `403`.** MP responde `401` con `code: unauthorized` a un token inválido, `403 PA_UNAUTHORIZED_RESULT_FROM_POLICIES` (no `401`) sin token, y `401 unauthorized_scopes` cuando un token válido pide un Store de otra cuenta. ¿Cuáles son "credenciales inválidas" (`ProviderAuthError`)? | Zona roja (auth). Un `ProviderAuthError` en una operación real deja la integración en `credenciales inválidas` y sin cobros nuevos hasta reemplazarlas (04 RN-INT-21 y RN-INT-26). Si `unauthorized_scopes` cuenta así, una referencia ajena bloquea la integración entera; si no, un token sin permiso para un recurso sigue "conectado". El texto de MP ("You are not allowed to access this resource") no distingue los dos casos. | a) `ProviderAuthError` solo para el `401` de token inválido y el `403` de política; `401 unauthorized_scopes` → `ProviderRejected` con un motivo propio, sin tocar el estado de la integración; b) todo `401` y `403` → `ProviderAuthError` (lo que da `default_4xx_error`, la traducción por defecto de un 4xx del motor, `engine/http/errors.py`); c) solo el `401` de token inválido → `ProviderAuthError`; cualquier otro `401` o `403` → `ProviderRejected` | **a)**: en la primera mitad, `unauthorized_scopes` solo apareció con un recurso de otra cuenta, y el `403` de política es una falla del token; si la segunda mitad lo ve con un token sin permisos, se revisa. Evidencia: `order_get_401_invalid_token`, `order_get_403_no_token`, `store_get_401_other_account`; context/03 §9.1, filas "Autenticación" y "Formato de los errores"; sorpresa 5 | No (bloquea *Designed*) | | §12, RF-MP-06; SPEC-04 RN-INT-21; SPEC-03 `ErrorReason` |
| Q-510 | **Ubicación del Store.** MP no comprueba que la latitud y la longitud coincidan con la dirección: deduce la provincia (`state_id`) y el código postal de las coordenadas y repite la ciudad que recibe. Además de exigir todos los campos (RN-MP-12), ¿qué comprueba el Hub antes de crear el Store? | Según MP, una ubicación incorrecta puede afectar el cálculo de impuestos y la facturación (context/03 §5). RN-MP-12 pide una ubicación "real", algo que el Hub no puede comprobar sin un servicio externo, y RN-ENG-12 no modifica un Store existente: el error queda en MP. | a) Campos completos y coordenadas dentro de la Argentina (un rango aproximado, sin red, en el esquema de campos del vínculo de sucursal), sin compararlas con la ciudad; b) a) y, además, mostrar en 04 la provincia y el código postal que devolvió MP; c) solo campos completos (RN-MP-12 como está) | **a)**: atrapa latitud y longitud invertidas o con el signo cambiado sin depender de otro servicio. Evidencia: `store_create_201` (MP completa `state_id` y `zip_code`; `city` repite el `city_name` enviado); context/09 §2 (un Store con dirección de Resistencia y coordenadas de Buenos Aires quedó con la provincia y el código postal de CABA) frente a §9; context/03 §9.1, fila "Crear sucursal" | No (bloquea *Designed*) | | RN-MP-12, AC-MP-07, RF-MP-05 |

## 2. Matriz de permisos

El adaptador no tiene pantallas, usuarios ni permisos propios (§4 y §14 de la spec): actúa como **sistema** para
04 y 06, que validan los roles antes de llamarlo (SPEC-02, Q-010), y para 07 y las tareas de Celery. La matriz
por rol no aplica. Lo que sí se fija es quién llama a cada operación (como SPEC-03 §2) y qué endpoint de MP usa,
según la primera mitad de S-001:

| Operación | Endpoint de MP | 04 (gestión) | 06 (cobros) | 07 (webhooks) | Sistema (Celery de 06 y 07) |
|---|---|---|---|---|---|
| `test_connection` | `GET /users/me` (el que usó S-001, `users_me_200`) | Sí (alta, reemplazo, reactivación, prueba a pedido) | No | No | No |
| `list_stores`, `ensure_store` | `GET /users/{user_id}/stores/search`, `POST /users/{user_id}/stores` | Sí | No | No | No |
| `list_pos`, `ensure_pos` | `GET /pos`, `POST /v2/pos` | Sí | No | No | No |
| `create_charge` | `POST /v1/orders` | No | Sí | No | Sí (recuperación con la misma clave) |
| `get_charge`, `find_charge` | `GET /v1/orders/{id}`; `GET /v1/orders` con fechas (Q-504) | No | Sí | Sí (confirmar el aviso) | Sí (poller, recuperación) |
| `cancel_charge` | `POST /v1/orders/{id}/cancel` | No | Sí | No | Sí (reintento con la misma clave) |
| `refund` | `POST /v1/orders/{id}/refund` (parte 2) | No | Sí | No | Sí (reintento con la misma clave) |
| `verify_webhook`, `parse_webhook` | sin red (parte 2) | No | No | Sí | No |
| `render_qr_png` (RF-MP-07) | sin red (parte 2) | No | Sí | No | No |

## 3. Checklist de casos límite

Alcance de la parte 1: lo que se pudo probar sin pagos. Lo que pide pagos o webhooks dice "parte 2" (§5); lo
técnico, sin decisión de negocio, va a §6.

- [x] **Concurrencia:** el adaptador no guarda estado (03 RN-ENG-03). Dos `ensure_pos` con la misma `external_key`:
  MP no repite el `external_id` de un POS en la cuenta (`pos_create_409_pos_already_exists`), así que el segundo
  vuelve a buscar y reusa (RN-MP-13, §6). Dos `ensure_store`: si MP repite el `external_id` de un Store no se
  probó (§6). Dos órdenes activas en el mismo POS: MP las acepta (context/03 §9.1, "Dos órdenes en la misma caja");
  si el Hub permite un solo cobro pendiente por Caja lo decide SPEC-06.
- [x] **Reintentos y repetición:** misma clave y mismo cuerpo dan la misma orden con `201`
  (`order_create_same_key_same_body_201`), el mismo POS con `200` (`pos_create_same_key_same_body_200`) y la misma
  cancelación (`order_cancel_same_key_200`); otro cuerpo, `409 idempotency_key_already_used`, que es
  `idempotency_conflict` (`order_create_409_idempotency_key_already_used`, O-19). La ventana de la clave de MP no se
  midió: **Q-504** evita depender de ella. Clave de `ensure_*`: §6. Webhook duplicado: parte 2.
- [x] **Orden:** aplica a los webhooks (parte 2). En las lecturas, el adaptador informa lo que dice MP.
- [x] **Fallas parciales:** timeout después de `POST /v1/orders` → `ProviderUnknown` (§12); repetir con la misma
  clave devuelve la misma orden y, sin `ProviderRef`, se busca por `external_reference` con fechas (**Q-504**). Un
  POS que falla porque su Store es nuevo → **Q-507**. Un 503 en una escritura: parte 2 (Q-326, H-03).
- [x] **Proveedor caído / lento / 429:** la primera mitad no vio 5xx ni 429; rigen el motor (RN-ENG-05 y
  RN-ENG-07) y RNF-MP-01 y RNF-MP-02. Tope de `Retry-After`: 06 y 07 (O-18). Qué significa un 503 en una
  escritura: parte 2.
- [x] **Permisos:** no aplica: el adaptador no tiene usuarios (§2). Un recurso de otra cuenta de MP
  (`401 unauthorized_scopes`) → **Q-508**.
- [x] **Aislamiento:** el adaptador recibe el contexto de una sola integración, ya filtrado por organización (03
  RN-ENG-03), y un token solo ve su cuenta (`store_get_401_other_account`). La orden trae `user_id`, que se puede
  comparar con `account_id` (§6). Aviso de otra cuenta: parte 2 (Q-307).
- [x] **Estados terminales:** cancelar con otra clave una orden ya cancelada da `409 order_already_canceled`
  (`order_cancel_409_order_already_canceled`): RN-MP-09 ya dice que se devuelve el resultado actual (§6). Cancelar
  una orden vencida no se probó; una `processed`, parte 2. El `qr_data` sigue en una orden cerrada (§6).
- [x] **Montos:** mínimo de `15.00` → **Q-501**. Tres decimales: los rechazan el motor y MP
  (`order_create_400_amount_pattern`). Los pagos tienen que sumar el total (`order_create_400_payments_sum`). Cero o
  negativo: el motor (`require_amount`). Máximo de MP: sin evidencia. Moneda: el pedido no la lleva y MP responde
  `ARS` (`order_create_dynamic_201`); una cuenta de otro país → **Q-509**.
- [x] **Vencimientos:** `expires_at` → **Q-502**; valor por defecto → **Q-503**; tope → **Q-505**. Con `PT30S`, la
  orden pasó a `expired` a los 30,75 s (`order_get_expired_200`). Pagar justo al vencer: parte 2.
- [x] **Desactivación/borrado:** un POS que ya no existe en MP da `404 pos_not_found` al crear la orden
  (`order_create_404_pos_not_found`, §12). Un Store borrado en MP no se probó (ver **Q-507**). Integración inactiva
  o desconectada: 04.
- [x] **Zona horaria:** órdenes y Stores en UTC con `Z`; los POS traen un offset `-04:00` falso (`pos_create_201`),
  pero `ProviderPos` no lleva fechas (§6). `expires_at` en UTC → **Q-502**. La búsqueda acepta ISO 8601 con `Z`
  (`orders_search_by_external_reference_200`). La presentación en `America/Argentina/*` es del frontend.
- [x] **Volumen:** POS de a 100 por página como máximo, Stores de a 50 por defecto y órdenes de a 20; el valor de
  `list_limit` lo fija `design.md` (Q-316, §6). Este módulo no hace reportes.
- [x] **Datos vacíos / inválidos / muy largos / caracteres especiales:** una `external_reference` con un espacio o
  de 65 caracteres da `400`, como ya valida el motor (`order_create_400_external_reference_pattern`,
  `order_create_400_external_reference_length`). Nombre del POS largo o ausente → **Q-506**. El `external_id` del
  POS es más estricto que la clave del motor (§6). Ubicación del Store → **Q-510**.
- [x] **Privacidad:** de `GET /users/me` se usa solo el `id` (la fixture omite 21 campos personales,
  `users_me_200`; §6). El `qr_data` lleva el documento del vendedor (README de las fixtures): no va a logs
  (RN-MP-15). Datos del pagador: parte 2.
- [x] **Observabilidad:** el código de error de MP viaja como `provider_error_code`, nunca su texto (§6, "De
  #232"); `idempotency_conflict` e `invalid_provider_response` alertan (03); el cliente lleva `integration_id`
  (O-25).

## 4. Resumen para decisión

**Bloqueantes de la parte 1, decididas por el dueño el 2026-12-29** (aplicadas en `spec.sdd.md` 0.3.0):
- **Q-501** — Monto mínimo de `15.00` sin documentar. **b)**: un atributo declarado, `min_charge_amount`
  (`Decimal("15.00")`, observado en sandbox), que el motor comprueba sin red con el motivo `amount_below_minimum`
  (RF-MP-01, §12, AC-MP-13).
- **Q-502** — `expires_at`, si MP no devuelve fecha de vencimiento. **a)**: `created_date` + `expiration_time` de
  la respuesta de MP, en UTC; si falta alguno o no se puede leer, `invalid_provider_response` (RN-MP-11, AC-MP-14).
- **Q-503** — Quién aplica el vencimiento por defecto. **a)**: 06, con un solo valor del Hub (`PT15M`, salvo que su
  `/clarify` elija otro), al guardar el cobro en `creating`, y lo reusa en los reintentos; sin valor por integración
  (RN-MP-11, §9).
- **Q-504** — Ventana de fechas de `find_charge`. **a)**: 06 le pasa desde cuándo buscar (`since`, el momento en
  que guardó el cobro en `creating`); el adaptador busca desde ahí, menos un margen de reloj, hasta ahora (RF-MP-03,
  §12, AC-MP-15).
- **Q-509** — País y ambiente de la cuenta en la prueba de conexión. **a)**: la prueba comprueba los dos y, si
  alguno no coincide, falla con un motivo propio y no conecta (RF-MP-06, §12, AC-MP-16). Antes de implementarla,
  confirmar con una cuenta real que no trae el tag `test_user`.

**Siguen abiertas, con su recomendación** (no bloquean *Clarified*; bloquean *Designed*): Q-505 **a)** `PT3H` como
tope del Hub; Q-506 **a)** `name` obligatorio, recortado a 45 caracteres hacia MP y, al importar, el `external_id`
como nombre de un POS sin `name`; Q-507 **a)** error reintentable con un motivo propio; Q-508 **a)** solo el token
inválido y el `403` de política son "credenciales inválidas"; Q-510 **a)** coordenadas dentro de la Argentina.

### 4.1 Respondido por la primera mitad (sin pregunta)

| Punto (dónde lo marcaba la spec) | Qué mostró el sandbox | Evidencia |
|---|---|---|
| Búsqueda de órdenes por `external_reference` (Q-306; ⚠️ de RF-MP-03 y §12) | Existe: `GET /v1/orders` filtra por `external_reference` y trae todas las órdenes que la tienen, pero exige `begin_date` y `end_date`: la ventana es **Q-504** | `orders_search_by_external_reference_200`, `orders_search_by_external_reference_200_empty`, `orders_search_400_missing_dates`; context/03 §9.1, "Buscar órdenes" |
| Filtro de POS por Store y valor de `list_limit` (Q-316; ⚠️ de RF-MP-01 y RF-MP-05) | `GET /pos` filtra por `store_id` (con uno sin POS, la lista viene vacía); páginas de 30 por defecto y 100 como máximo. El valor de `list_limit` lo fija `design.md` (Q-316 a)), con estas páginas como insumo (§6) | `pos_search_by_store_id_200`, `pos_search_by_other_store_id_200_empty`, `pos_search_limit_capped_200`; context/03 §9.1, "Listar cajas" |
| Dónde necesita MP la cuenta (Q-315) | Solo en las rutas de Stores (`/users/{user_id}/stores`, para crear y buscar); órdenes y POS no la piden | `store_create_201`, `store_search_200`, `store_search_by_external_id_200` frente a `pos_create_201`, `pos_search_by_store_id_200`, `order_create_dynamic_201` |
| `external_reference` repetido (⚠️ de §12, paso 12) | MP crea la orden con una referencia ya usada (de una orden cancelada o activa) y la búsqueda trae todas: el caso `existence_ambiguous` (Q-333) es real | `orders_search_by_external_reference_200`; context/03 §9, pregunta 3 |
| Formato de `external_reference` (Q-009, RN-MP-03) | MP no la exige ni la hace única (la unicidad la garantiza el Hub), pero rechaza un espacio y más de 64 caracteres, como el motor | `order_create_without_external_reference_201`, `order_create_400_external_reference_pattern`, `order_create_400_external_reference_length` |
| Mapeo de estados (RN-MP-08) | Las filas `created`, `canceled` y `expired` coinciden con el sandbox; `processed` y `refunded`, parte 2 | `order_create_dynamic_201`, `order_cancel_200`, `order_get_expired_200` |
| Idempotencia de la orden (RN-MP-04, AC-MP-02) | Misma clave y mismo cuerpo: la misma orden (mismo `id` y mismo `qr_data`) con `201`; otro cuerpo: `409 idempotency_key_already_used`; sin clave: `400 empty_required_header` | `order_create_same_key_same_body_201`, `order_create_409_idempotency_key_already_used`, `order_create_400_missing_idempotency_key` |
| `qr_data` (RN-MP-14, Q-019) | Viene en `type_response.qr_data` y no cambia en toda la vida de la orden; cada orden tiene el suyo | context/03 §9.1, "QR de la orden"; `order_create_dynamic_201`, `order_cancel_200` |
| Contratos contra MP (§11) | Los POS se crean con `POST /v2/pos` (no `POST /pos`), con `X-Idempotency-Key` y `config.qr`; crear un Store responde `201` (la referencia dice `200`). §11 se corrigió en `spec.sdd.md` 0.3.0 | `pos_create_201`, `store_create_201`; sorpresa 8 |
| Estructura de la respuesta (⚠️ de §15) | La de la orden, el Store y el POS queda en las fixtures; comisión y neto, parte 2 | las fixtures de la primera mitad |
| Cancelar conserva el id de la orden (supuesto de Q-330 de 03; seguimiento "De #213" de su `tasks.md`) | Sí: cancelar responde con el mismo `id` que la orden creada, así que el `provider_ref` del resultado es el pedido | `order_cancel_200`, `order_create_dynamic_201` |

### 4.2 Preguntas de `specs/00-platform/clarifications.md` que lista §16

- **Q-002** — Decidida (2026-10-31): Point entra en el MVP, en SPEC-12 (fuera de este módulo, §3.2). La parte 1 no
  la toca.
- **Q-009** — Vigente con su recomendación por defecto (`external_reference` = código del cobro del Hub; la
  referencia del ERP va en `description`), aplicada en RN-MP-03. La parte 1 la respalda: MP no la exige ni la hace
  única (§4.1).
- **Q-014** — Decidida (2026-10-31): token manual al principio; OAuth antes de abrir a terceros (SPEC-04). La parte
  1 usó un token manual de un usuario de prueba; no deja nada para decidir.
- **Q-015** — Vigente con su recomendación por defecto (una URL de webhook por integración): parte 2 y SPEC-07.
- **Q-016** — Decidido dónde se muestra (2026-10-31: reportes y pagos); de dónde salen comisión y neto: parte 2.
- **Q-017** — Vigente con su recomendación por defecto (en QR no hay "rechazados"; se muestran pendientes y
  vencidos): parte 2 (paso 6 de S-001).
- **Q-018** — Decidida por Q-411 a) de SPEC-04 (2026-11-27): crear e importar. La parte 1 creó un Store y un POS
  en sandbox y los listó.
- **Q-019** — Vigente con su recomendación por defecto (PNG en el backend desde `qr_data`, RN-MP-14): generar y
  escanear el PNG, parte 2; la parte 1 muestra que el `qr_data` de una orden no cambia.

### 4.3 Cambios que arrastran otras specs

Las decisiones del 2026-12-29 fijan la dirección; cada spec se cambia como se indica:

- **SPEC-03** (*Approved*): se cambia con ADR e historial al diseñar 05 (`/design`), no en este `/clarify`: el
  atributo `min_charge_amount` y el motivo `amount_below_minimum`, que el método plantilla de `create_charge`
  comprueba sin red (Q-501 b)); la firma `find_charge(external_reference, since)` (Q-504 a)); y el motivo o los
  motivos nuevos de la prueba de conexión (Q-509 a)). La lectura de "fijó el proveedor" en RN-ENG-15 se revisa en ese
  `/design` y, si hace falta, se ajusta con historial: en MP el vencimiento se calcula con dos datos de su respuesta
  (Q-502 a)), y RN-ENG-15 ya puede leerse así. Quedan para después los motivos de Q-507 y
  Q-508 (y el de Q-506 si se elige b)), que dependen de su decisión, y el del "mensaje accionable" de §12 para un
  POS inexistente, que fija `/design` (§6).
- **SPEC-04** (*Approved*, con historial): los textos de los motivos de Q-509 que ve el usuario al probar la
  conexión; los de Q-507 y Q-508 cuando se decidan; Q-506 solo si se elige b) o c).
- **SPEC-06** (*Draft*): su §16 (0.2.3) apunta a estas decisiones como insumo de su `/clarify`: qué ve el ERP con
  un monto menor que el mínimo, que 06 puede leer en `min_charge_amount` antes de guardar el cobro (Q-501 b)); el
  `expires_at` calculado que usa RN-CHG-09 (Q-502 a)); la duración por defecto que aplica al guardar el cobro en
  `creating` y reusa en los reintentos (Q-503 a)); y el `since` que le pasa a `find_charge` (Q-504 a)). Sin cambios
  de reglas en 06. El tope del vencimiento (Q-505) sigue abierto.

## 5. Parte 2 (después de la segunda mitad de S-001)

Sin pregunta en esta parte, porque piden pagos, webhooks o el PNG: pagos aprobados y rechazados (RN-MP-10,
AC-MP-11, Q-017) y pagar justo al vencer (§12, paso 7); las filas `processed` y `refunded` de RN-MP-08 y cancelar
una orden `processed` (RN-MP-09, AC-MP-06); webhooks: firma y validador reutilizable (RN-MP-06, Q-317),
`dedup_key`, cuenta en el aviso y tolerancia de `ts` (Q-307, `webhook_max_age`), si `parse_webhook` necesita
`query` o headers (H-02), aviso de otra aplicación o de otro `live_mode` (§12), la URL por integración (Q-015) y
O-5, O-14 y O-16 del lado del aviso; devoluciones totales y parciales dentro de la orden (Q-305, RF-MP-03); comisión
y neto (Q-016, §15); si un 503 en una escritura garantiza "no procesado" (Q-326, H-03: la primera mitad no vio
ningún 5xx); generar y escanear el PNG (RF-MP-07, AC-MP-10, Q-019) y qué ve el pagador al escanear. Sin pagos, pero
todavía sin medir (conviene sumarlos a la segunda mitad): el largo máximo de la ventana de búsqueda (Q-504), crear
un POS con solo `store_id` y cuánto tarda un Store nuevo en aceptar POS (Q-507), un POS sin `name` o con más de 45
caracteres (Q-506), cancelar una orden vencida, repetir el `external_id` de un Store, repetir una clave después de
un `400` y la ventana de la clave de idempotencia de MP.

## 6. Insumos para `/design` (no son preguntas)

Técnicos, sin decisión de negocio; cada uno con su fuente. Los que dependen de una pregunta la nombran.

| Insumo | Fuente |
|---|---|
| Traductor de errores con cinco formas de cuerpo: órdenes y POS `{"errors": [{"code", "message", "details"?}]}`; token inválido `{"code", "message"}`; sin token `{"blocked_by", "code", "message", "status"}`; Stores `{"error", "message", "status", "causes"}`; ruta inexistente `{"error", "message"}`. El código de MP va como `provider_error_code` (`^[A-Za-z0-9_.:-]{1,64}$`: el de una ruta inexistente, `resource not found`, tiene espacios y el motor lo descarta); su texto, nunca | context/03 §9.1, "Formato de los errores"; las fixtures de error; seguimiento "De #232"; sorpresa 5 |
| Los `409`, uno por uno (el del motor por defecto es `ProviderRejected`): `idempotency_key_already_used` → `ProviderValidationError(idempotency_conflict)` con alerta; `order_already_canceled` → RN-MP-09 (consultar la orden y devolver el resultado actual); `pos_already_exists` → buscar de nuevo y seguir RN-MP-13 | O-19; `order_create_409_idempotency_key_already_used`, `order_cancel_409_order_already_canceled`, `pos_create_409_pos_already_exists` |
| Los `404` y los errores que son bugs: `order_not_found` → `ProviderNotFound`; `store_not_found` al buscar un Store = "no existe" (RN-MP-13); `pos_not_found` al crear la orden = POS inexistente (§12); el `404` genérico de una ruta que no existe no es "no existe" y no habilita crear; `400 invalid_path_param` y `400 empty_required_header` son bugs del adaptador | `order_get_404_not_found`, `order_cancel_404_not_found`, `store_search_by_external_id_404_not_found`, `order_create_404_pos_not_found`, `orders_search_path_404`, `order_get_400_invalid_path_param`, `order_create_400_missing_idempotency_key`; sorpresa 9 |
| Motivos nuevos: `ErrorReason` es cerrado; los que salgan de Q-501 y de Q-506 a Q-509, y el "mensaje accionable" de §12 para un POS inexistente, necesitan un motivo propio en 03 (con historial) y, los que ve 04, su texto en 04 | 03 `design.md §3.7`; spec §12 |
| Montos: se escriben como texto con 2 decimales (`json=` con un `Decimal` da `AdapterContractError`; nunca `float`) y se leen de texto a `Decimal`; `total_amount` y `transactions.payments[0].amount` van iguales. Máximo de MP: sin evidencia | O-21, seguimiento "De #231"; `order_create_400_payments_sum`, `order_create_400_amount_pattern`; RN-MP-02 |
| `items`: RF-MP-02 no lo nombra, pero S-001 siempre mandó una línea (`title`, `unit_price`, `quantity`, `unit_measure`); sin `items` y sin `description` no se probó. Si hace falta, el `title` va sin PII (RN-MP-03); qué ve el pagador, parte 2 | `order_create_dynamic_201` |
| Fechas: órdenes en UTC con `Z` y milisegundos de largo variable (`.369Z`, `.77Z`); Stores en UTC con `Z`; POS con un offset `-04:00` falso (los dígitos son la hora UTC): `ProviderPos` no lleva fechas y el adaptador no las lee. La duración vuelve como se mandó (`PT10M`, `PT30S`, `PT4H`) | `order_get_expired_200`, `order_create_dynamic_201`, `store_create_201`, `pos_create_201`, `order_create_expiration_pt4h_201`; context/03 §9.1, "Fechas"; sorpresa 7 |
| Datos que no se pueden leer: un monto que no es un número, una fecha ilegible o una fecha válida que se sale de rango al pasarla a UTC (`9999-12-31T23:59:59-03:00` da `OverflowError`; hay proveedores que usan el año 9999 como "sin vencimiento") son `invalid_provider_response`: el adaptador los convierte en `ContractValueError`, como el Fake, para que no salga la excepción de Python | O-8, O-10; seguimientos "De #224" y "De #225" (03 `tasks.md`); 03 `design.md §3.5` |
| Tipos: `user_id` es texto en la orden y número en Store, POS y `/users/me`; el `id` del Store es texto y el del POS, entero: todo pasa a texto en `ProviderRef` y en `account_id`, con el mismo formato en `test_connection` y en `parse_webhook`. Los ids de orden de prueba son `ORDTST` + 26: no se valida el largo | O-16; `users_me_200`, `store_create_201`, `pos_create_201`; context/03 §9.1, "Tipos de los ids"; sorpresas 6 y 7 |
| Búsquedas: la de órdenes trae los números de `paging` como texto y 20 por página; más de una orden → `existence_ambiguous` (Q-333); `GET /v1/orders/search` no existe. La de Stores por `external_id` responde `paging.limit` en `0`: no paginar con ese dato | `orders_search_by_external_reference_200`, `orders_search_path_404`, `store_search_by_external_id_200` |
| `list_limit` (lo fija `design.md`, Q-316): `GET /pos` pagina de a 30 por defecto y 100 como máximo; los Stores, de a 50 por defecto (máximo sin medir). Con el valor por defecto del motor (500), hasta 5 páginas de POS dentro del tope de 30 s por operación (Q-334 de 03). Con `store_ref`, un POS sin Store o de otro haría fallar toda la lista: `GET /pos` filtra por `store_id` y lo repite en cada POS, así que el adaptador descarta los ajenos. El motor mira el tope sobre lo que devuelve el gancho, y una lista recortada justo en `list_limit` parece completa: MP da `paging.total`, que sirve para saber si hay más | `pos_search_limit_capped_200`, `pos_search_by_store_id_200`, `store_search_200`; sorpresa 10; seguimiento "De #218" (03 `tasks.md`) |
| Dos formas de POS: `GET /pos` da la vieja (`category` arriba, `fixed_amount`, `qr`) y `POST /v2/pos`, la nueva (`config.qr`, `qr_response`): `list_pos` lee una y `ensure_pos`, las dos; `list_pos(store_ref)` pasa `store_id` | `pos_search_by_store_id_200`, `pos_search_by_other_store_id_200_empty`, `pos_create_201`; sorpresa 12 |
| Referencias: la orden nombra al POS por su `external_id` (`config.qr.external_pos_id`) y `GET /pos` filtra por el `id` de MP del Store: elegir qué es la `ProviderRef` de cada uno. Crear un POS con solo `store_id` (sin `external_store_id`) no se probó (Q-507) | `order_create_dynamic_201`, `pos_search_by_store_id_200`, `pos_create_201` |
| Referencias exactas: el motor compara las referencias tal cual, así que el adaptador devuelve cada identificador siempre en la misma forma: si MP lo da con otra (mayúsculas, ceros, prefijos, número o texto), lo normaliza el adaptador (cancelar conserva el `id`, §4.1; número y texto, fila "Tipos"). Un `_find_charge` que devuelve `None` por error se lee como "no existe": solo lo detecta la suite de contrato | seguimiento "De #213" (03 `tasks.md`); `order_cancel_200` |
| Crear un POS: `POST /v2/pos` (§11 decía `POST /pos`: se corrigió en `spec.sdd.md` 0.3.0), con `category` y `operating_mode` dentro de `config.qr`; `operating_mode` `pdv` es el único probado. El `external_id` del POS (alfanumérico, ≤ 40, RN-MP-12) es más estricto que `EnsurePos.external_key` (`^[A-Za-z0-9_-]{1,64}$`): el adaptador lo comprueba sin red (las claves `hub…` de 04 cumplen: `hub` y 32 dígitos hexadecimales, 35 caracteres) | `pos_create_201`; context/03 §5; 03 `design.md §3.5`; `backend/apps/integrations/domain/external_keys.py`; sorpresa 8 |
| Claves y unicidad en `ensure_*`: `EnsureStore` y `EnsurePos` no traen clave (`ensure_*` es idempotente por `external_key`, RN-ENG-06, Q-312) y RN-MP-04 habla de "cada creación"; S-001 creó el Store sin clave y el POS con una, y el reintento que pasó tras el `400` usó otra. Sin probar: si MP repite un `400` guardado con la misma clave, si repite el `external_id` de un Store (en POS da `409`) y si la búsqueda encuentra un Store recién creado. La clave que pide `POST /v2/pos` se deriva sin persistirla (el adaptador no guarda estado, RN-ENG-03); precisar el alcance de RN-MP-04 | `store_create_201`, `pos_create_400_non_existent_external_store_id`, `pos_create_201`, `pos_create_same_key_same_body_200`; context/03 §5, fila "Crear caja"; 03 `design.md §3.4` y §3.5 |
| QR estático del POS (`qr_response`, `qr`, `qr_code`): no se usa; el módulo cubre el QR dinámico de la orden (§3.2) | `pos_create_201`, `pos_search_by_external_id_200`; context/09 §3 |
| `qr_data`: se devuelve como viene, también en una orden cancelada o vencida (sigue ahí); mostrarlo solo con el cobro `pending` es de 06. Lleva el documento del vendedor: no va a logs (RN-MP-15) | `order_cancel_200`, `order_get_expired_200`; README de las fixtures |
| `test_connection`: `GET /users/me` (el que usó S-001); se usa el `id` como `account_id` (y `site_id` y `tags` para las comprobaciones de Q-509 a)); los datos personales no se leen ni se loguean | `users_me_200` |
| País o ambiente que no coinciden (Q-509 a)): el gancho de `test_connection` solo devuelve `CONNECTED` y toda falla la lanza, así que `/design` elige la clase de error, y con ella lo que hace 04. Al guardar, con `ProviderAuthError`, `ProviderValidationError` o `ProviderRejected` no se guarda nada (RN-INT-22). En una prueba a pedido, `ProviderAuthError` deja la integración en `credenciales inválidas` con `auth_invalid` (H-4 de 04), así que el motivo propio no llega a la pantalla; `ProviderValidationError` o `ProviderRejected` la dejan en `error de conexión` con su motivo (RN-INT-10, Q-425). En ningún caso se guarda el `account_id` | 03 `design.md §3.4` (paso 5, `test_connection`); 04 RN-INT-10, RN-INT-22 y Q-425 |
| `account_id` (Q-315): lo piden crear y buscar Stores (`/users/{user_id}/stores`), con la ruta como plantilla `{user_id}` (O-24). Si el contexto lo trae en `None`, leerlo con `GET /users/me` o fallar: decidir en el diseño. La orden trae `user_id`: compararlo con `account_id` es una defensa posible | `store_create_201`, `store_search_200`; O-24; Q-315 de 03 |
| Estados: RN-MP-08 mapea el estado de la orden, no el de su pago (`ready_to_process`, `canceled_by_api`, `expired`); cancelar una orden vencida no se probó (RN-MP-09 se cumple consultando la orden antes o después del `409`) | `order_create_dynamic_201`, `order_cancel_200`, `order_get_expired_200` |
| Dos órdenes activas en el mismo POS: MP las acepta (en Point, en cambio, una terminal con una orden pendiente da `409`); si el Hub permite un solo cobro pendiente por Caja es de SPEC-06 | context/03 §9.1, "Dos órdenes en la misma caja"; context/03 §3 |
| O-1 y O-3: lanzar los errores de la taxonomía fuera de un `except`, para que `__context__` no guarde texto del proveedor (con `from None` la excepción ajena sigue en `__context__`, aunque el traceback no la muestre); no asignar `self.<operación>` en `__init__` | O-1, O-3; seguimiento "De #211" (03 `tasks.md`) |
| El módulo del adaptador no lee secretos al importarse: si falla, el mensaje de su excepción sale en el `ImproperlyConfigured` del inicio y, de ahí, en los logs | seguimiento "De #221" (03 `tasks.md`) |
| O-13: un POS sin Store; S-001 no vio ninguno (todos traen `store_id`): seguir al Fake (`pos_store_mismatch`) hasta que el diseño del motor lo precise | O-13; `pos_search_by_store_id_200` |
| O-23, O-24 y O-25: un `1xx`, `3xx` o `≥ 600` vuelve al adaptador como respuesta (S-001 no vio ninguno; probar un `3xx` en el harness); cada `route` es una plantilla con marcadores (`/v1/orders/{order_id}`), nunca la URL con valores; el cliente se construye con `context.integration_id` | O-23, O-24, O-25; seguimiento "De #232" |
| Harness de contrato: muestra la `X-Idempotency-Key` grabada y un caso la compara con `provider_idempotency_value(KEY)`; las escrituras se miden por el método (la búsqueda de MP es `GET`); `raw_marker` en las fixtures; una respuesta cruda por resultado (también `create_charge`, `refund` y `find_charge`). Siguen abiertos para este harness los seguimientos de #211, #212, #213, #217 y #218 que nombraban a `T-ENG-27`. Las respuestas crudas llevan el marcador (O-26). El harness aporta también las muestras guardadas del esquema de campos: una por versión, de la 1 a la actual, con todas las secciones (AC-ENG-37, `every_version_has_a_sample`). Con este harness se verifican AC-ENG-11 y AC-ENG-31 en un adaptador real: sin harness, la suite falla para un adaptador registrado (RN-ENG-21) | O-26, O-27; AC-ENG-37; seguimiento "De #234", ficha de `T-ENG-38` y sección "Cobertura AC → tareas" (03 `tasks.md`) |
| O-40: en la checklist del PR del adaptador, si declara pasos de migración de campos, un paso que loguea por fuera de `logging` o `structlog` | O-40 |
| Regla de red del motor: el adaptador no importa `http` (tampoco `http.HTTPStatus`: los códigos de estado los da el motor), `asyncio`, `multiprocessing`, `subprocess`, `ctypes` ni `xml.sax` (O-33). La revisión de su PR mira a mano los huecos declarados del chequeo: `os.system`, `os.popen`, `os.exec*`, `ProcessPoolExecutor`, `import_module` con una variable, `getattr(urllib, "request")`, un `import *` propio que reexporta y los reexports del motor con alias o con los nombres `http` o `logging` (O-32) | O-32, O-33 |
| Plazos: RNF-MP-01 fija conexión (5 s) y lectura (15 s), pero `HttpTimeouts` pide los cuatro plazos por fase y el tope total `operation`, que corta a un proveedor que gotea la respuesta. El diseño los elige; `operation` llega hasta el máximo del motor (30 s incluidos, Q-334 de 03) | 03 `design.md §3.13` y RNF-ENG-01; 03 `tasks.md` (`T-ENG-34`: "el `operation` de Mercado Pago (SPEC-05)") |
| `webhook_secret` va en `credentials`, no en la configuración: el esquema de campos del motor (`FieldSchema`) no admite un campo secreto en otra sección. No es una pregunta, lo fija el contrato de 03: §9 de la spec se corrigió en 0.3.0 | seguimiento "De #210" (03 `tasks.md`); spec §9 |
| Webhooks (parte 2): O-5 (un dato mal formado → `WebhookVerificationError`), O-14 (aviso con fecha futura y `webhook_max_age`), O-15 (un aviso con `id` vacío es `webhook_unparseable`: si no, dos avisos sin `id` compartirían `dedup_key`) y O-18 (tope de `Retry-After` en 06 y 07; S-001 no vio `429`) | O-5, O-14, O-15, O-18; seguimiento "De #217" (03 `tasks.md`) |
