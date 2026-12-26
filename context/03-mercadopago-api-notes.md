# Notas de la API de Mercado Pago (Argentina)

> **Verificado el 2026-10-30** contra la documentación pública de Mercado Pago Developers. Esta API cambia: antes de codificar un endpoint, reconfirmar en la doc oficial (el subagente `integration-dev` tiene esa obligación).
> Lo marcado ⚠️ **no está confirmado** y se resuelve en el spike S-001.
> **Primera mitad de S-001 (sin pagos), 2026-12-26:** lo que se pudo probar sin pagar está en §9; §2 y §5 se
> corrigieron donde el sandbox respondió otra cosa.

## 1. Conclusión para el proyecto
- **Sucursales (Store) y cajas (POS) siguen vigentes** con los mismos endpoints que usaba el proyecto legacy.
- **La creación y gestión de cobros QR se movió a la API de Orders (`POST /v1/orders`)**. Las APIs anteriores ("Órdenes presenciales V2" — `PUT /instore/qr/seller/collectors/.../orders` — y "QR Modelo dinámico" — `POST /qrs`) tienen guías de migración y MP indica que las novedades solo se desarrollan sobre Orders. No se encontró una fecha de apagado: ⚠️ revisar el changelog/panel.
- Las notificaciones cambiaron: **tópico `orders`** (se configura en la aplicación, en "Tus integraciones"). En Orders no existe `notification_url` y los tópicos `payments` / `merchant_orders` no aplican.
- **Regla del proyecto (RN-MP-01):** código nuevo usa **solo** Orders API.

## 2. Orders API — QR
| Tema | Dato |
|---|---|
| Crear | `POST https://api.mercadopago.com/v1/orders` → `201` con la orden completa |
| Consultar | `GET /v1/orders/{id}` |
| Buscar | `GET /v1/orders` con `begin_date` y `end_date` obligatorios; filtra por `external_reference` y `status` (no documentado para QR; S-001, §9.1) |
| Cancelar | `POST /v1/orders/{id}/cancel` (solo si la orden está `created`) |
| Devolver | `POST /v1/orders/{id}/refund` (total o parcial) |
| Autenticación | `Authorization: Bearer <access_token>` **solo por header** (por query no se permite) |
| Idempotencia | `X-Idempotency-Key` **obligatorio** en crear, cancelar y devolver. Misma clave + body distinto → error `idempotency_key_already_used` |
| `type` | `qr` |
| Modos QR | `config.qr.mode`: `static`, `dynamic`, `hybrid`. Dinámico = QR único por transacción; devuelve `qr_data` que **la app convierte en imagen QR** |
| Caja | `config.qr.external_pos_id` (en el body, ya no en el path) |
| Montos | strings con 2 decimales: `"total_amount": "50.00"`, `transactions.payments[].amount`; mínimo `15.00` por orden (no documentado; S-001, §9.1) |
| `external_reference` | **obligatorio para el Hub** (RN-MP-03), máx. 64, solo letras, números, `-` y `_`, **sin PII**. MP no lo exige ni lo hace único (S-001, §9.1) |
| `description` | máx. 150, sin PII (reemplaza a `title`, que se eliminó) |
| `expiration_time` | duración ISO 8601 (`PT15M`); mínimo 30 s, máximo 12.960.000 s (150 días: la doc dice "3600 horas"; acá decía `PT3H`); por defecto 15 min. La respuesta solo repite la duración, sin fecha de vencimiento (S-001, §9.1) |
| Estados (`status`) | `created`, `processed`, `refunded`, `canceled`, `expired` (+ `at_terminal` en Point) |
| `status_detail` | `created`, `canceled`, `accredited`, `refunded`, `expired`, `partially_refunded` |
| Pagos rechazados | **No se exponen** en Orders: la orden queda `created` hasta que haya un pago aprobado |

## 3. Orders API — Point
- `type: "point"`, `config.point.terminal_id` (obtenido del listado de terminales: `GET /terminals/v1/list`).
- La terminal debe estar configurada en modo **PDV** (o SELF_SERVICE).
- La orden se carga sola en la terminal; si no, el operador actualiza en el dispositivo.
- Cancelar por API solo con estado `created`. Si está `at_terminal`, se cancela **en el dispositivo** y el aviso llega por webhook.
- Una terminal con una orden pendiente rechaza órdenes nuevas (409).

## 4. Webhooks
- Se configuran **por aplicación** (Tus integraciones → Webhooks), tópico **"Order (Mercado Pago)"**. Cada aplicación tiene su **clave secreta** (no vence; renovarla es recomendable).
- Notificación: query `data.id` y `type`; body con `action` (`order.processed`, `order.refunded`, `order.canceled`…), `api_version`, `application_id`, `date_created`, `id`, `live_mode`, `type`, `user_id`, `data`.
- Validación: header `x-signature` (`ts=…,v1=…`) + `x-request-id` + `data.id` + secreto. Los SDK oficiales traen `WebhookSignatureValidator` (también Python) → **usarlo**.
- Responder `200/201` dentro de **22 s**; MP recomienda responder primero y procesar después. Reintenta si no recibe 2xx.
- Tras responder, consultar `GET /v1/orders/{id}` para el estado completo.
- Identificar al vendedor cuando hay una sola URL para varios: la doc sugiere agregar `?client=…` a la URL. Nuestra decisión provisional: **una URL por integración** con id no adivinable (Q-015).
- Tópico opcional `mp-connect`: avisa cuando una cuenta se vincula/desvincula por OAuth.

## 5. Sucursales y cajas
| Recurso | Endpoint | Notas |
|---|---|---|
| Crear sucursal | `POST /users/{user_id}/stores` | `location` obligatorio y **real** (calle, número, ciudad, provincia, lat/long); datos incorrectos pueden afectar cálculo de impuestos y facturación. `external_id` propio. Responde `201` (la referencia dice `200`) y completa `state_id` y `zip_code` a partir de la ubicación; `city` repite el `city_name` enviado (S-001, §9.1) |
| Buscar sucursal | `GET /users/{user_id}/stores/search` | Con `external_id` sin coincidencia responde `404 store_not_found`; sin filtro, `200` con la lista (S-001) |
| Crear caja | `POST /v2/pos` (antes `POST /pos`) | Según la referencia: `X-Idempotency-Key` obligatorio; `external_id` único por cuenta, alfanumérico, máx. 40, necesario para crear órdenes QR; `store_id` o `external_store_id` (= `external_id` de la sucursal); `name` opcional, máx. 45 (RN-MP-12 de la spec 05 lo pide obligatorio). Verificado en S-001 (§9.1), siempre con `X-Idempotency-Key`, `name` y las dos claves de la sucursal: `201`; `category` (MCC, 621102) y `operating_mode` (`pdv` = atendido) van en `config.qr`; un `external_id` repetido da `409 pos_already_exists` |
| Listar cajas | `GET /pos` | Acepta `external_id`, `store_id` y `external_store_id`, y los tres devolvieron la caja que coincide; solo con `store_id` se vio que deja afuera las que no (la cuenta de S-001 tenía una sola caja). `limit` por defecto 30, tope 100. Cada caja viene con la forma vieja (`category` arriba, `fixed_amount`, `qr`), no con la de `POST /v2/pos` (S-001, §9.1) |
| Actualizar caja | `PUT /pos/{id}` | `409` si el `external_id` ya existe |

## 6. Credenciales
- **Integración propia** (tu app, tu cuenta): Access Token de producción de tu aplicación.
- **Integración de terceros** (vendedores que te autorizan): Access Token por **OAuth (authorization code)**. El token dura **180 días**; se renueva con `refresh_token`, y **cada renovación entrega un refresh token nuevo que hay que guardar** (rotación). → El `CredentialManager` debe renovar de forma atómica y tolerar carreras.
- El `user_id` para crear sucursales sale de la cuenta (propia) o de la respuesta OAuth (terceros).

## 7. Sandbox
- Al crear la aplicación se generan **cuentas de prueba** (vendedor y comprador, con saldo ficticio) y credenciales de prueba (`APP_USR-…`).
- Flujo de prueba: crear sucursal+caja con credenciales de prueba → crear orden → pagar con la app de MP logueada con el comprador de prueba → verificar webhook (`order.processed`).
- Hay tarjetas de prueba con comportamientos fijos (aprobado / rechazado).
- ⚠️ La doc histórica decía que el entorno de pruebas no valida devoluciones; la doc actual de Orders incluye una prueba de reembolso con webhook `order.refunded`. **Verificar en S-001.**

## 8. Mapa legacy → nuevo (para `GUAZUNCHITO_MP_QR`)
| Legacy (COM / SDK Python) | Nuevo (adaptador MP) |
|---|---|
| `CreatePOS` / `create_pos` | `POST /pos` (igual) |
| `GetPOS` / `list_all_pos` | `GET /pos` (igual) |
| `CreateQR(pos, title, total, desc, ext_ref)` | `POST /v1/orders` (`title` desaparece; `external_reference` obligatorio; `total_amount` string; `expiration_time` relativo) |
| `GetQRStatus` | `GET /v1/orders/{id}` + webhook `orders` |
| `CancelQR` | `POST /v1/orders/{id}/cancel` (+ `X-Idempotency-Key`) |
| — (no existía) | `POST /v1/orders/{id}/refund` |
| Webhook `payments`/`merchant_orders` | Webhook `orders` con firma verificada |
| `LastQrPng` (PNG Base64) | Generar PNG desde `qr_data` en el backend (endpoint para el ERP) |

## 9. Preguntas que solo el sandbox responde (S-001)
> **Primera mitad de S-001 (sin pagos), 2026-12-26:** usuario de prueba de `context/09 §7`, con la sucursal
> `HUBS001` y la caja `HUBS001POS001` creadas para el spike (`context/09 §9`). Las respuestas crudas quedaron fuera
> del repo; las fixtures saneadas están en `backend/apps/integrations/providers/mercadopago/fixtures/`. Lo que pide
> pagar o recibir webhooks sigue ⚠️ para la segunda mitad (`specs/00-platform/spikes/S-001-mp-sandbox.md`).

1. ✅ **Respuesta de creación en modo `dynamic`:** `201` con la orden completa; `qr_data` en
   `type_response.qr_data`; el pago en `transactions.payments[0]` (`id` `PAY…`, `status` `created`, `status_detail`
   `ready_to_process`). Detalle en 9.1.
2. ⚠️ ¿De dónde salen **comisión y neto** en el mundo Orders? (¿en la orden, vía Payments `GET /v1/payments/{id}`, o
   solo en reportes de liquidación?) → define el módulo de conciliación. Segunda mitad: pide un pago.
3. ✅ **`external_reference` no es único en MP:** acepta una orden nueva con la referencia de una cancelada y con la
   de una activa; la unicidad la tiene que garantizar el Hub. MP tampoco la exige: sin `external_reference` crea la
   orden igual, y ninguna respuesta de esa orden trae el campo (ni siquiera en `null`).
4. 🟡 **Vencimiento sin pago:** con `PT30S`, la orden pasa a `expired`/`expired` a los 30,75 s y su pago también
   queda `expired`. Con un pago en vuelo: segunda mitad.
5. ⚠️ Devolución parcial: estado y `status_detail` resultantes; webhook generado. Segunda mitad.
6. ⚠️ Orden de llegada y duplicados reales de webhooks. Segunda mitad.
7. ⚠️ Formato del manifiesto de la firma frente a lo que implementa el validador del SDK de Python. Segunda mitad.

### 9.1 Documentado vs real (2026-12-26, primera mitad)
Fuente de cada fila: la respuesta real del sandbox; la fixture que la muestra va en la última columna.

| Tema | Documentado | Real en el sandbox | Fixture |
|---|---|---|---|
| Identidad del token | — | `GET /users/me` trae `id`, `site_id` y `tags` (`test_user` en un usuario de prueba) | `users_me_200` |
| Crear orden QR | `201` con la orden; id `ORD` + 26 | `201`; en pruebas el id es `ORDTST` + 26 (32 caracteres); el pago, `PAY` + 26 | `order_create_dynamic_201` |
| Vencimiento en la respuesta | — (RN-MP-11 de la spec 05 espera el vencimiento que fija MP) | Solo repite la duración (`"expiration_time": "PT10M"`): no hay fecha de vencimiento; hay que calcularla con `created_date` | `order_create_dynamic_201` |
| Fechas | ISO 8601 | Órdenes en UTC con `Z` y milisegundos de largo variable (`.369Z`, `.77Z`); la sucursal, en UTC con `Z` y en `date_creation`. Las cajas traen offset `-04:00`, pero los dígitos son la hora UTC: la caja dice `16:59:21-04:00`, que al pie de la letra serían las `20:59:21Z`, después de la primera orden en esa caja (`17:00:52Z`); según su propio reloj, el spike mandó el pedido a las `16:59:20Z`. El adaptador no puede confiar en ese offset | `order_get_expired_200`, `store_create_201`, `pos_create_201`, `order_create_dynamic_201` |
| Tipos de los ids | — | En la orden, `user_id` es string; en sucursal y caja, número. Sucursal: `id` string. Caja: `id` entero y `store_id` string | `store_create_201`, `pos_create_201` |
| Monto mínimo | No documentado | `400 property_value`, "Amount must be greater than or equal to 15.00": `14.99` falla, `15.00` pasa | `order_create_400_amount_below_minimum` |
| Monto con 3 decimales | String con 2 decimales | `400 property_value`: "does not match pattern" en `total_amount`, `unit_price` y `amount` | `order_create_400_amount_pattern` |
| Pagos que no suman el total | — | `400 property_value`, "…sum must be equal to $.total_amount" | `order_create_400_payments_sum` |
| Rango de `expiration_time` | Mínimo 30 s; máximo "3600 horas" (este archivo decía `PT3H`) | Debajo de 30 s: `400`, "duration must be between 30 and 12960000 seconds"; `PT4H` se acepta | `order_create_400_expiration_out_of_range`, `order_create_expiration_pt4h_201` |
| Vencimiento | La orden pasa a `expired` | Con `PT30S`: `expired`/`expired` a los 30,75 s; el pago también `expired`/`expired` | `order_get_expired_200` |
| Idempotencia al crear | Misma clave: la orden original; otro cuerpo: `409` | Misma clave y mismo cuerpo: la misma orden (mismo `id` y mismo `qr_data`), otra vez con `201`; otro cuerpo: `409 idempotency_key_already_used`; sin clave: `400 empty_required_header` | `order_create_same_key_same_body_201`, `order_create_409_idempotency_key_already_used`, `order_create_400_missing_idempotency_key` |
| QR de la orden | — | El `qr_data` de una orden no cambia: es el mismo al crearla, al repetir el pedido con la misma clave, al cancelarla y en la búsqueda; cada orden tiene el suyo | `order_create_dynamic_201`, `order_create_same_key_same_body_201`, `order_cancel_200`, `orders_search_by_external_reference_200` |
| Cancelar | Solo una orden `created`; `200` con `canceled` | `200`, `canceled`/`canceled` y el pago `canceled`/`canceled_by_api`; la misma clave repite esa respuesta (`200`); otra clave: `409 order_already_canceled`; orden inexistente: `404 order_not_found` | `order_cancel_200`, `order_cancel_same_key_200`, `order_cancel_409_order_already_canceled`, `order_cancel_404_not_found` |
| `external_reference` | Obligatorio, ≤ 64, `[A-Za-z0-9_-]`, único por orden | Opcional y no único (pregunta 3); con un espacio: `400`, "does not match pattern"; con 65 caracteres: `400`, "length must be <= 64" | `order_create_without_external_reference_201`, `order_create_400_external_reference_pattern`, `order_create_400_external_reference_length` |
| Buscar órdenes | Sin búsqueda documentada para QR | `GET /v1/orders` exige `begin_date` y `end_date` (sin ellas, `400 missing_required_params`; ISO 8601 con `Z` funciona); filtra por `external_reference` y por `status`; responde `data` + `paging`, con los números de `paging` como string y 20 por página por defecto. El filtro `external_pos_id` no se pudo confirmar: todas las órdenes eran de la misma caja. `GET /v1/orders/search` no existe (`404`) | `orders_search_by_external_reference_200`, `orders_search_by_external_reference_200_empty`, `orders_search_by_status_200`, `orders_search_400_missing_dates`, `orders_search_path_404` |
| Dos órdenes en la misma caja | — | Con una activa, la segunda se crea (`201`) y la primera no cambia | — |
| Caja inexistente | `404 pos_not_found` | Igual, con `details` | `order_create_404_pos_not_found` |
| Orden inexistente o id mal formado | `404 order_not_found`; `400 invalid_path_param` | Igual | `order_get_404_not_found`, `order_get_400_invalid_path_param` |
| Autenticación | `401` | Token inválido: `401`, `{"code": "unauthorized", …}`; sin token: `403 PA_UNAUTHORIZED_RESULT_FROM_POLICIES` (no `401`); sucursal de otra cuenta: `401 unauthorized_scopes` | `order_get_401_invalid_token`, `order_get_403_no_token`, `store_get_401_other_account` |
| Formato de los errores | — | Cinco formas: órdenes y cajas `{"errors": [{"code", "message", "details"?}]}`; token inválido `{"code", "message"}`; sin token `{"blocked_by", "code", "message", "status"}`; sucursales `{"error", "message", "status", "causes"}`; una ruta que no existe `{"error", "message"}` | todas las de error |
| Crear sucursal | `200` | `201`; MP completa `state_id` y `zip_code` a partir de la ubicación (`city` repite el `city_name` enviado) | `store_create_201` |
| Buscar sucursal | — | Por `external_id` sin coincidencia: `404 store_not_found`; sin filtro: `200` y la lista | `store_search_by_external_id_404_not_found`, `store_search_by_external_id_200`, `store_search_200` |
| Crear caja | `POST /v2/pos`: `201`, `X-Idempotency-Key`, `config.qr` (este archivo decía `POST /pos`, con `category` arriba) | `201`; misma clave y mismo cuerpo: la misma caja con `200`; otra clave y el mismo `external_id`: `409 pos_already_exists`; con `store_id` y `external_store_id` de una sucursal creada medio segundo antes: `400 non_existent_external_store_id` (un minuto después, el mismo cuerpo pasó). Todos los pedidos llevaron `X-Idempotency-Key`, `name` y las dos claves de la sucursal: sin la clave, sin `name` o con una sola de las dos no se probó | `pos_create_201`, `pos_create_same_key_same_body_200`, `pos_create_409_pos_already_exists`, `pos_create_400_non_existent_external_store_id` |
| Listar cajas | — | `GET /pos` acepta `external_id`, `store_id` y `external_store_id`, y los tres devolvieron la caja que coincide. Solo `store_id` mostró que descarta: con un `store_id` en el que la cuenta no tiene cajas, la lista viene vacía. Con `external_id` y `external_store_id` no se pudo ver, porque la cuenta tenía una sola caja (la búsqueda vacía por `external_id` es de antes de crearla). `limit` por defecto 30 y tope 100. Cada caja viene con la forma vieja: `category` arriba, `fixed_amount: true` y `qr` con las imágenes (la búsqueda por `external_id` trae además `qr_code`, al lado de `qr`), no con `config.qr` ni `qr_response` como `POST /v2/pos` | `pos_search_by_external_id_200`, `pos_search_by_external_id_200_empty`, `pos_search_by_store_id_200`, `pos_search_by_other_store_id_200_empty`, `pos_search_by_external_store_id_200`, `pos_search_limit_capped_200` |

## 10. Fuentes (Mercado Pago Developers)
- Procesamiento QR (Orders): https://www.mercadopago.com.ar/developers/es/docs/qr-code/payment-processing
- Migrar desde Órdenes presenciales V2: https://www.mercadopago.com.ar/developers/es/docs/qr-code/migrate-instore-orders-v2-to-orders
- Migrar desde QR Modelo dinámico: https://www.mercadopago.com.br/developers/es/docs/qr-code/migrate-dynamic-qr-model-to-orders
- Point (Orders): https://www.mercadopago.com.ar/developers/es/docs/mp-point/payment-processing
- Notificaciones (Orders): https://www.mercadopago.com.ar/developers/es/docs/checkout-pro-orders/notifications
- Renovar Access Token (OAuth): https://www.mercadopago.com.br/developers/es/docs/security/oauth/renewal.md
- Compra de prueba QR: https://www.mercadopago.com.ar/developers/es/docs/qr-code/test-integration/test-purchase
- Crear caja (referencia): https://www.mercadopago.com.br/developers/es/reference/in-person-payments/qr-code/pos/create-pos/post
- Nota: la doc de MP menciona un **MCP server oficial** (búsqueda de documentación, configuración de webhooks, usuarios de prueba). Evaluarlo como herramienta del `integration-dev` (confirmar instalación en la doc).

## 11. No verificado en esta pasada
Notas de Payway (doble API key, montos en centavos, `site_transaction_id`) y Clover (OAuth, RAID, Pay Display API) vienen de la propuesta y **no se contrastaron** con documentación vigente. Verificar al llegar a esas fases.
