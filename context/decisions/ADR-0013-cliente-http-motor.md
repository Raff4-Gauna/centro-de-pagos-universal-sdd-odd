# ADR-0013 — Cliente HTTP del motor de integraciones: `httpx`, sin reintentos, con clasificación por pedido

- **Estado:** Aceptado (por el dueño, 2026-12-04)
- **Fecha:** 2026-12-04
- **Specs afectadas:** SPEC-03 (RN-ENG-05/07/11/20, RNF-ENG-01/02), SPEC-05/13/14 (adaptadores), SPEC-04 (presupuesto
  de tiempo de la prueba de conexión, `design.md §6.3`), SPEC-06/07 (reintentos)

## Contexto
Toda llamada de red de un adaptador pasa por el cliente del motor (RN-ENG-20): timeouts obligatorios (RNF-ENG-01),
**sin** reintentos internos (RN-ENG-07, Q-309), redacción de secretos y un log por llamada sin cuerpo (RNF-ENG-02,
C-06), y traducción a la taxonomía (RN-ENG-05): un timeout en una lectura es `ProviderUnavailable(timeout)`, en una
escritura `ProviderUnknown` (RN-ENG-11); un 429 es `ProviderRateLimited` con `retry_after`. El repo ya fija
`httpx==0.28.1` (ADR-0004, intercambio con Google) con el patrón `httpx.MockTransport` para tests. Es zona roja
(adaptadores, dinero, credenciales): una dependencia nueva exigiría ADR (C-13).

## Opciones
1. **`httpx` (ya fijada)** con un `EngineHttpClient` propio del motor.
   - Pros: sin dependencia nueva; timeouts por fase (`connect`, `read`, `write`, `pool`) explícitos; transporte
     inyectable para tests (`MockTransport`) y para grabar pedidos en la suite de contrato; sin reintentos por defecto.
   - Contras: los timeouts son por fase, no un tope total de la operación (se acota con el tope de cuerpo y con el
     presupuesto de 04).
2. **`requests`** (+ `urllib3.Retry` deshabilitado).
   - Contras: dependencia nueva en zona roja; timeouts opcionales por llamada (fácil olvidarlos); sin transporte de
     prueba nativo.
3. **SDK de cada proveedor.**
   - Contras: cada SDK trae su cliente, sus reintentos y sus logs; rompe RN-ENG-20 y C-09. Un SDK solo se admite para
     funciones puras, con ADR propio.

## Decisión
Opción **1**. El motor define (el cliente en `engine/http/`):
- `HttpTimeouts(connect, read, write, pool)`: los cuatro obligatorios y > 0; construir el cliente sin ellos falla con
  `EngineConfigurationError` (AC-ENG-08). Cada adaptador los declara (`http_timeouts`). El tipo vive en
  `engine/values.py`, sin `httpx` (para que `BaseAdapter` y el registry lo validen sin depender del cliente); el
  cliente lo traduce a `httpx.Timeout` (ajuste de ubicación del 2026-12-04, `design.md §3.5`, sin cambio de decisión).
- `EngineHttpClient.request(method, url, *, operation, route, mutating=None, json=None, params=None, headers=None,
  idempotency_key=None) -> EngineResponse`: **un** pedido, `follow_redirects=False`, TLS verificado, un
  `httpx.Client` por pedido (sin pool en el MVP), tope de 1 MiB de cuerpo. `mutating` por defecto sale del método
  (`POST`/`PUT`/`PATCH`/`DELETE`); el adaptador lo fija explícito cuando un `POST` es una búsqueda.
- Clasificación: error de conexión o `PoolTimeout` (el pedido no salió) → `ProviderUnavailable(connection_failed)`;
  timeout después de enviar → `ProviderUnavailable(timeout)` en lectura, `ProviderUnknown(timeout)` en escritura; 429 →
  `ProviderRateLimited(retry_after)` (segundos o fecha HTTP); 5xx → `ProviderUnavailable` en lectura y
  `ProviderUnknown` en escritura (**Q-326 a)**, decidida 2026-12-04); cuerpo ilegible o mayor que el tope → `response_unreadable`
  con la misma regla lectura/escritura. 2xx–4xx no se elevan: el adaptador traduce los 4xx con su propio
  `provider_error_code` (un helper ofrece el mapeo por defecto 400/422 → validación, 401/403 → auth, 404 → no
  encontrado, otro 4xx → rechazo).
- Las excepciones de `httpx` se descartan con `from None` (su mensaje puede repetir la URL); `EngineResponse` no
  muestra el cuerpo en `repr`.
- Log `integrations.provider_request` por pedido con la **plantilla** de ruta, método, `mutating`, status, duración,
  resultado, `reason`, `provider_error_code` e `idempotency_key`; nunca URL con query, headers ni cuerpo.
- Una regla de arquitectura (AC-ENG-28) impide que `providers/**` importe cualquier biblioteca de red o SDK fuera de
  `PROVIDER_SDK_ALLOWLIST` (vacía; cada entrada cita su ADR).

## Consecuencias
- Se gana: un único lugar con timeouts, clasificación y redacción; los reintentos quedan en quien llama (Celery de
  06/07) y las requests síncronas de 04 respetan su presupuesto (una sola llamada).
- Se paga: sin reutilización de conexiones; si las métricas lo piden, se pasa a un cliente por operación sin cambiar
  el contrato. Los timeouts por fase no son un tope total.
- Pendiente: con S-001, si Mercado Pago documenta un código que garantiza "no procesado",
  su adaptador lo traduce a `ProviderUnavailable` con evidencia en fixtures.

## Notas posteriores a la aceptación
- 2026-12-04: `HttpTimeouts` se ubica en `engine/values.py` como cuatro `timedelta` (no en `engine/http/`); el cliente
  solo lo traduce a `httpx.Timeout`. Aclaración de ubicación, sin cambio de decisión (PR #199).
- 2026-12-22: el costo "los timeouts por fase no son un tope total" se resuelve en **ADR-0014** (Aceptado por el dueño el 2026-12-23): tope por
  operación (`HttpTimeouts.operation`) y `httpx.AsyncClient` dentro del cliente síncrono. La clasificación de este ADR
  no cambia para un pedido suelto (hallazgo H-1 de la verificación de SPEC-04).
- 2026-12-23: con Q-335 a) (ADR-0014, RN-ENG-05 en la spec 1.0.9), dentro de una operación en la que ya salió un
  pedido que escribe y empezó otro, todo error reintentable que salga del gancho (de este cliente, de
  `EngineResponse.json()` o del adaptador) termina en `ProviderUnknown` (mismo `reason` si está en su lista, si no el
  de defecto). La conversión la hace el método plantilla, no este cliente, cuya tabla no cambia.
