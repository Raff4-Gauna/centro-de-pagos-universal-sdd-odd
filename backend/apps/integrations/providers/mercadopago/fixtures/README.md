# Fixtures de Mercado Pago (S-001)

Respuestas reales del sandbox de Mercado Pago, saneadas, para los tests de contrato del adaptador (spec 05,
RNF-MP-03). Cada archivo es un pedido y su respuesta: `_meta` (paso de S-001 y fecha), `request` y `response`.

- **Origen:** primera mitad de S-001 (sin pagos), 2026-12-26, con las credenciales de prueba `APP_USR` de un usuario
  de prueba del sitio MLA (`context/09 §7` y §9). "Documentado vs real": `context/03-mercadopago-api-notes.md §9.1`.
- **Saneado:** sin token (`Bearer <access_token>`; `Bearer <invalid_access_token>` en la prueba del token inválido)
  y con las claves de idempotencia como `<idempotency-key-NN>`. Los ids de usuario, aplicación, sucursal, caja, orden
  y pago, y los UUID, son falsos y tienen el mismo largo que los reales: órdenes `ORDTSTS001…`, pagos `PAYS001…`,
  usuario `1000000001`, aplicación `4000000000000001`, sucursales `2000000N`, caja `300000001`, UUID
  `00000000-0000-4000-8000-…`. El hash del QR de la caja quedó en 64 ceros y el `nickname` de `users_me_200`, como
  `TESTUSER0000000001`. En las cadenas EMVCo del QR también se cambió por ceros el documento del usuario de prueba y
  se recalculó el CRC, así que siguen siendo válidas.
- **Un valor real, un solo reemplazo:** cada id, UUID y clave de idempotencia real tiene el mismo falso en todas las
  fixtures. Si dos fixtures muestran el mismo valor, el sandbox devolvió el mismo: por ejemplo, el `qr_data` de una
  orden es igual al crearla, al repetir el pedido con la misma clave, al cancelarla y en la búsqueda.
- **Se quitó:** de la respuesta, todo encabezado salvo `content-type`; de `users_me_200`, los datos personales (la
  lista de campos quitados está en `_meta.omitted_fields`).
- `ORD00000000000000000000000000` no es un id saneado: es el id inexistente que el spike mandó a propósito. El
  `store_id` `"1"` de `pos_search_by_other_store_id_200_empty`, tampoco: es un id en el que la cuenta no tiene cajas.
- La segunda mitad de S-001 (pago, webhook y devolución) suma acá sus fixtures.

Esta carpeta todavía no es un paquete de Python: el spike la crea antes que el adaptador (SPEC-05), y
`load_providers()` solo importa lo que lista `INTEGRATIONS_PROVIDERS`.
