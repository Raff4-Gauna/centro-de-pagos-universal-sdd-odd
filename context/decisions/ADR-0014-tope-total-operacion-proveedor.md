# ADR-0014 — Tope total por operación del motor y `timeout` explícito de gunicorn

- **Estado:** Propuesto
- **Fecha:** 2026-12-22
- **Specs afectadas:** SPEC-03 (RNF-ENG-01, RN-ENG-05, RN-ENG-11; AC-ENG-35, AC-ENG-36), SPEC-04 (RNF-INT-08,
  `design.md §6.3`), SPEC-00 (`backend/config/gunicorn.conf.py`), SPEC-05/06/07 (adaptadores y tareas que llaman al
  motor). Amplía ADR-0013 (no lo reemplaza).

## Contexto
ADR-0013 aceptó `httpx` con timeouts **por fase** (`connect`, `read`, `write`, `pool`) y dejó escrito, como costo, que
"los timeouts por fase no son un tope total". La verificación de SPEC-04 (hallazgo H-1, `specs/04-integration-management/
verification.md §5.6`) lo midió: con 1 s por fase, un servidor que manda un byte cada 0,5 s hizo durar la prueba de
conexión **6,03 s** y la dio por buena. Con los 5 s + 15 s que pide Mercado Pago (RNF-MP-01), un proveedor que gotea
supera los 30 s por defecto de gunicorn, que `backend/config/gunicorn.conf.py` no fija: un worker *sync* muere a mitad
del pedido (502 sin respuesta del Hub, sin log de la operación). Además una operación del contrato puede hacer varios
pedidos (`ensure_*` = GET + POST, `list_*` con páginas), así que ni siquiera un tope por pedido acota la operación.
RNF-INT-08 dice "nunca queda esperando sin límite". El dueño decidió resolverlo antes de SPEC-05 (2026-12-22).

Restricciones: el cliente es síncrono (gunicorn *sync*/*gthread* y Celery *prefork*), no reintenta (RN-ENG-07), y la
clasificación "¿salió el pedido?" es de zona roja (Q-326 a)): un pedido que escribe y pudo salir es `ProviderUnknown`,
nunca reintentable a ciegas. `httpx` 0.29 no tiene un timeout total.

## Opciones
1. **Tope por operación + `httpx.AsyncClient` dentro del cliente síncrono** (un *event loop* propio por pedido, con
   `asyncio.timeout(restante)`), fases recortadas al tiempo restante.
   - Pros: corta **cualquier** fase en el momento exacto (DNS, TLS, headers que gotean, cuerpo), porque la cancelación
     de `anyio` interrumpe la espera; la interfaz pública (`request(...)` síncrono) no cambia; `httpx.MockTransport`
     sirve igual (implementa las dos interfaces), y un cuerpo que gotea se simula en un test sin sockets.
   - Contras: el *hook* de test pasa a ser un transporte asíncrono; llamar al cliente desde un hilo con un *loop*
     corriendo es un error (hoy nadie lo hace); un `getaddrinfo` colgado deja su hilo hasta que el sistema lo suelte
     (el pedido igual termina a tiempo, porque el *loop* se cierra sin esperarlo).
2. **Cliente síncrono + hilo vigía** que, al vencer, hace `shutdown()` del socket (obtenido por la extensión `trace`
   de `httpcore`).
   - Pros: sigue síncrono de punta a punta.
   - Contras: depende de detalles internos de `httpcore` (qué evento trae el socket); no cubre DNS; un hilo por pedido;
     la excepción que produce el corte (`ReadError`) hay que reinterpretarla como timeout; más difícil de probar.
3. **Recortar las fases al restante y mirar el reloj entre trozos del cuerpo.**
   - Pros: lo más chico.
   - Contras: **no cumple**: los headers que gotean (hasta 100 KiB, cada lectura hasta `read`) quedan sin tope.
4. **Tope por pedido** (un `total` que se aplica a cada request).
   - Contras: no acota la operación (`list_*` con N páginas = N × total); gunicorn seguiría sin una cota.
5. **`signal.alarm` o `future.result(timeout)` en otro hilo.**
   - Contras: la señal solo funciona en el hilo principal (no en *gthread* ni Celery); el hilo abandonado sigue con la
     conexión abierta y puede terminar de escribir.

## Decisión
Opción **1**, con estas reglas:
- **Declaración:** `HttpTimeouts` suma un quinto campo obligatorio, `operation: timedelta` (> 0 y ≤
  `MAX_OPERATION_TIME`, una constante del motor en `engine/values.py`; si no, `EngineConfigurationError` y el registry
  rechaza el adaptador al iniciar). Es el tope de **una operación del contrato**, con todos sus pedidos.
- **Alcance:** el método plantilla abre el tope al empezar la operación (`run_hook` en `engine/adapter_core.py`, con
  `engine/deadline.py`: un `ContextVar` con el instante límite en reloj monotónico). Si ya hay uno abierto, gana el más
  cercano. Sin operación abierta (el cliente usado suelto), cada pedido tiene `operation` como propio tope.
- **Pedido:** antes de cada pedido, `restante = límite − ahora`. Si `restante ≤ 0`, el pedido **no sale** y es
  `ProviderUnavailable(connection_failed)` (lectura o escritura: misma regla que "no salió", Q-326 a)). Si no, las
  cuatro fases se recortan a `min(fase, restante)` y el pedido corre en `asyncio.timeout(restante)`.
- **Clasificación al vencer:** un `ConnectTimeout` (incluida la fase recortada; cubre el TLS) sigue siendo "no salió"
  → `connection_failed`. Si vence el tope con el pedido en curso, se trata **como un timeout después de enviar**:
  lectura → `ProviderUnavailable(timeout)`, escritura → `ProviderUnknown(timeout)`. Ante la duda, ambiguo: nunca se
  afirma "no salió" sin evidencia. Sin `ErrorReason` nuevo (04 no cambia su mapeo).
- **Event loop:** uno nuevo por pedido, cerrado con `loop.close()` (sin esperar al *executor* por defecto, para que un
  DNS colgado no estire el tope); si el hilo ya tiene un *loop* corriendo → `AdapterContractError` antes de enviar.
- **Servidor:** `backend/config/gunicorn.conf.py` fija `timeout` explícito, y un test exige
  `timeout ≥ MAX_OPERATION_TIME + margen` (el margen cubre el trabajo propio de la request de 04: BD, auditoría,
  credenciales). Los valores los decide el dueño en **Q-334** (recomendación: 30 s y 45 s).

## Consecuencias
- Se gana: RNF-INT-08 se cumple con una cota escrita y probada; una sola regla para todos los adaptadores; DNS también
  queda bajo el tope; la clasificación de zona roja no cambia de forma (no hay estados nuevos).
- Se paga: un *event loop* por pedido (milisegundos, frente a un `httpx.Client` por pedido que ya se paga); el *hook*
  `replace_transport` recibe un `httpx.AsyncBaseTransport` (los tests con `MockTransport` no cambian; un transporte
  propio de test tiene que implementar la interfaz asíncrona); el motor queda solo para código síncrono.
- Con *gthread* (el override de dev), el `timeout` de gunicorn no corta pedidos en curso: la cota real es el tope del
  motor; el `timeout` explícito protege a los workers *sync* de producción.
- Pendiente: SPEC-05 declara `operation` para Mercado Pago (≤ `MAX_OPERATION_TIME`); SPEC-06/07 fijan el
  `time_limit` de sus tareas Celery que llaman al motor por encima de `MAX_OPERATION_TIME`.
