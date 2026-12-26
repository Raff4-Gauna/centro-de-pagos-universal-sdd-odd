# S-001 — Spike: Mercado Pago sandbox (Orders API)

- **Nivel ODD:** O2 (exploración)
- **Timebox:** 1 jornada. Si no alcanza, se corta y se documenta qué falta.
- **Resultado esperado:** conocimiento + fixtures. **No es código mergeable** (script descartable en `/tmp` o rama de spike).
- **Alimenta:** specs 05, 07, 08 y preguntas Q-015, Q-016.

## Preparación
- [x] App en "Tus integraciones" con solución de pagos presenciales (QR).
- [ ] Cuentas de prueba: vendedor (Argentina) y comprador; credenciales de prueba `APP_USR-…`. Vendedor: el usuario
  de prueba de `context/09 §7` (`GET /users/me` trae `test_user`). Comprador: falta. El que `context/09 §1` nombra
  como comprador es esa misma identidad vendedora (comprobado el 2026-12-26 con el `nickname` de `GET /users/me`), y
  un usuario no puede pagar su propio cobro: la segunda mitad necesita otro usuario de prueba comprador.
- [ ] URL pública para webhooks (túnel de desarrollo) configurada en el tópico **Order (Mercado Pago)**; anotar la clave secreta.
- [x] Postman o script mínimo con `requests` (sin SDK propio). Se usó un script descartable con `httpx`, fuera del
  repo, en un contenedor que solo recibe `MP_ACCESS_TOKEN`.

## Pasos
1. Crear **sucursal** y **caja** de prueba (`POST /users/{id}/stores`, `POST /pos`). Guardar respuestas.
2. Crear **orden QR dinámica** (`POST /v1/orders`, `X-Idempotency-Key`). Guardar request/response.
3. Repetir el POST con la **misma clave** (mismo body) y luego con body distinto → anotar respuestas.
4. Pagar con el comprador de prueba (tarjeta aprobada) → capturar **webhook completo** (headers, query, body).
5. `GET /v1/orders/{id}` antes y después del pago.
6. Pagar con tarjeta que **rechaza** → ¿qué ve la orden? ¿llega webhook?
7. Dejar **vencer** una orden (`PT30S`) y también pagar justo al límite.
8. **Cancelar** una orden `created`; intentar cancelar una `processed`.
9. **Devolución total** y **parcial** → estados, `status_detail`, webhooks.
10. Validar la **firma** con el validador del SDK oficial de Python y con cálculo manual; anotar el manifiesto.
11. Buscar **comisión y neto**: respuesta de la orden, `GET /v1/payments/{id}` si existe, reportes.
12. Probar **`external_reference` repetido** en dos órdenes.
13. Generar el **PNG** desde `qr_data` y escanearlo con la app.

## Entregables
- [ ] Fixtures JSON **sanitizadas** (sin tokens, sin PII) → `backend/apps/integrations/providers/mercadopago/fixtures/`.
  Primera mitad: 43 (2026-12-26); faltan las de pago, webhook y devolución.
- [ ] Tabla "documentado vs real" en `context/03-mercadopago-api-notes.md` (sección 9 resuelta). Primera mitad:
  `context/03 §9.1`, con las preguntas 1 y 3 respondidas y la 4 sin pago; faltan la 2, la 4 con pago, la 5, la 6 y la 7.
- [ ] Respuestas a Q-015 (URL de webhook), Q-016 (comisión/neto), Q-017 (rechazos QR). Segunda mitad.
- [ ] Lista de sorpresas y su impacto en las specs 05, 06, 07, 08. Primera mitad: más abajo.

## Reglas del spike
- Nada de tokens en el repo ni en las notas. Si se filtra uno: revocarlo.
- Cada hallazgo se anota con fecha y fuente (respuesta real o documentación).

## Progreso
- **2026-12-26, primera mitad (sin pagos):** `context/worklog/2026-12-26-s001-no-payment.md`. El token de `.env` es
  del usuario de prueba de `context/09 §7`, que no ve la caja de `context/09 §3`: con el OK del dueño se le crearon
  la sucursal `HUBS001` y la caja `HUBS001POS001` (paso 1; la caja va por `POST /v2/pos`, `context/09 §9`). Hechos
  también los pasos 2, 3, 5 (antes del pago), 7 (vencimiento sin pago), 8 (cancelar una orden `created`) y 12, más
  los errores de validación y de autenticación, la búsqueda de órdenes y los listados de cajas. Siete órdenes de
  prueba, todas cerradas (seis canceladas, una vencida). Resultado en `context/03 §9` y en las fixtures.
- **Falta (segunda mitad, con el dueño):** un usuario de prueba comprador distinto del vendedor (Preparación); el
  webhook (túnel, tópico Order y clave secreta) y los pasos 4, 5 (después del pago), 6, 7 (pagar justo al límite), 8
  (cancelar una orden `processed`), 9, 10, 11 y 13 (generar y escanear el PNG); las respuestas a Q-015, Q-016 y
  Q-017.

## Sorpresas e impacto (primera mitad, 2026-12-26)
Insumos para el `/clarify` y el diseño de cada spec; nada de esto cambia una spec por sí solo.

**SPEC-05 (adaptador):**
1. **Monto mínimo de `15.00` por orden**, no documentado (`400 property_value`). El adaptador lo declara y rechaza
   antes de llamar, o traduce ese `400` a `ProviderValidationError` con un motivo propio: a decidir.
2. **La orden no trae fecha de vencimiento:** solo repite la duración. `ChargeResult.expires_at` (RN-MP-11) sale de
   `created_date` + `expiration_time`, no de un dato de MP.
3. **Rango de vencimiento:** MP acepta de 30 s a 150 días (12.960.000 s). El `PT3H` de RN-MP-11 viene de una lectura
   vieja de la doc: decidir si el Hub lo mantiene como tope propio.
4. **`find_charge` es posible:** `GET /v1/orders` filtra por `external_reference`, pero exige `begin_date` y
   `end_date`, así que el adaptador necesita la fecha de creación del cobro o una ventana. Devuelve todas las órdenes
   con esa referencia: el caso `existence_ambiguous` de §12 es real. Resuelve el ⚠️ de RF-MP-03 sobre la búsqueda por
   `external_reference` (el de las devoluciones sigue para la segunda mitad); el largo máximo de la ventana y hasta
   cuándo atrás busca quedan sin probar.
5. **Errores en cinco formatos** y `403` (no `401`) cuando falta el token: el traductor de errores contempla todos
   (`context/03 §9.1`).
6. **Ids de prueba `ORDTST` + 26** (32 caracteres): el adaptador no valida el largo del id de orden.
7. **Tipos y fechas que cambian entre recursos:** `user_id` string en la orden y número en sucursal y caja; `id` de
   sucursal string y de caja entero; fechas de órdenes en UTC con milisegundos de largo variable. Las fechas de las
   cajas traen offset `-04:00`, pero los dígitos son la hora UTC: el adaptador no puede confiar en ese offset.
8. **Cajas por `POST /v2/pos`** (§11 de la spec dice `POST /pos`), con `X-Idempotency-Key`; `category` y
   `operating_mode` van en `config.qr`. `409 pos_already_exists` es el "ya existe" de `ensure_pos` (RN-MP-13). Recién
   creada la sucursal, la caja falla con `400 non_existent_external_store_id` aunque el pedido lleve `store_id` y
   `external_store_id`: reintentar (un minuto después pasó; el mínimo no se midió). Mandar una sola de las dos claves
   no se probó. La referencia da `name` como opcional (máx. 45) y RN-MP-12 y §12 lo piden obligatorio: decidir en el
   `/clarify` si el Hub lo mantiene como regla propia.
9. **Buscar una sucursal por `external_id` sin coincidencia responde `404 store_not_found`:** para RN-MP-13 es "no
   existe", no "falló la consulta".
10. **`GET /pos` filtra por sucursal** (con un `store_id` en el que la cuenta no tiene cajas, la lista viene vacía),
    lo que resuelve el ⚠️ de RF-MP-05, y pagina de a 100 como máximo (para `list_limit`).
11. **MP acepta órdenes sin `external_reference` y con una referencia repetida:** RN-MP-03 sigue siendo regla del
    Hub; MP no la hace cumplir.
12. **Una caja tiene dos formas:** la de `POST /v2/pos` (`config.qr`, `qr_response`) y la de `GET /pos` (`category`
    arriba, `fixed_amount`, `qr`). `list_pos` recibe solo la de `GET /pos`; `ensure_pos`, las dos (busca y crea).

**SPEC-06 (cobros):** qué pasa con un cobro de menos de `15.00` (qué ve el ERP y en qué momento) y el vencimiento
por defecto dentro del rango que se elija; la recuperación con `find_charge` necesita la fecha de creación del cobro.

**SPEC-07 (webhooks) y SPEC-08 (conciliación):** sin hallazgos en esta mitad, porque no hubo pagos ni webhooks.
