# ADR-0014 — Tope total por operación del motor y `timeout` explícito de gunicorn

- **Estado:** Aceptado (por el dueño, 2026-12-23)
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
   `asyncio.timeout(restante)`), con las fases declaradas sin recortar.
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
  `MAX_OPERATION_TIME` = 30 s, una constante del motor en `engine/values.py`, Q-334 a); si no,
  `EngineConfigurationError` y el registry rechaza el adaptador al iniciar). Es el tope de **una operación del
  contrato**, con todos sus pedidos.
- **Alcance:** el método plantilla abre el alcance al empezar la operación (`run_hook` en `engine/adapter_core.py`,
  con `engine/deadline.py`: un `ContextVar` con el instante límite en reloj monotónico y una marca `write_sent`). Si ya
  hay uno abierto, gana el límite más cercano. Sin operación abierta (el cliente usado suelto), cada pedido tiene
  `operation` como propio tope y no hay marca. La marca vive en una **celda mutable compartida**: el alcance de más
  afuera la crea y cada alcance anidado reusa el mismo objeto (solo achica el límite), así que una escritura de una
  operación anidada queda visible para la de afuera aunque `ContextVar.reset` restaure el alcance anterior. Se descartó
  propagar la marca hacia afuera al salir: exige código en el `finally` de cada salida (también si el gancho lanza) y
  un olvido pierde la marca; la celda compartida no tiene ese camino (no bloqueante 1 del `reviewer` de #296).
- **Pedido:** antes de cada pedido, `restante = límite − ahora`. Si `restante ≤ 0`, el pedido **no sale** (no se llama
  al transporte). Si no, corre con las fases **declaradas** dentro de `asyncio.timeout(restante)`. Al terminar un
  pedido que escribe que no fue "no salió", se anota (`note_write`); cuenta como `write_sent` desde el pedido
  siguiente (ver "Cuándo cuenta una escritura").
- **Clasificación:**
  - Pedido que no sale (tope ya agotado, o `ConnectError`/`ConnectTimeout`/`PoolTimeout` de la fase declarada):
    `ProviderUnavailable(connection_failed)` (lectura o escritura, Q-326 a)), **salvo** que la operación ya tenga
    `write_sent`: entonces `ProviderUnknown(timeout)`. Motivo: `run_operation` deja pasar los `IntegrationError`, así
    que el error del último pedido es el de la operación; tras un POST que salió, un `connection_failed` reintentable
    haría repetir a ciegas algo que ya pudo crear un recurso (RN-ENG-11). Hallazgo bloqueante del `reviewer` de #296.
  - Vence el tope con el pedido en curso, **en cualquier fase** (también durante la conexión): se trata como un timeout
    después de enviar: lectura → `ProviderUnavailable(timeout)` (o `ProviderUnknown(timeout)` si hay `write_sent`),
    escritura → `ProviderUnknown(timeout)`.
  - Ante la duda, ambiguo: nunca se afirma "no salió" sin evidencia. Sin `ErrorReason` nuevo (04 no cambia su mapeo).
  - *(Q-335 a), decidida por el dueño el 2026-12-23)* Con `write_sent`, **todo error reintentable** que salga del
    gancho en esa operación (`ProviderUnavailable`, `ProviderRateLimited`) pasa a `ProviderUnknown`, no reintentable
    (RN-ENG-11): con el mismo `reason` si está en la lista de `ProviderUnknown` (`timeout`, `response_unreadable`), si no
    con el de defecto (`provider_unknown`; un 429 pierde su `retry_after`). Los no reintentables no cambian.
  - **Dónde se convierte:** en un único punto, el método plantilla (`adapter_core.run_hook` envuelve el gancho dentro
    de `run_operation`, con `engine/errors.py::ambiguous_after_write`), no en el cliente. La primera versión lo ponía
    en `EngineHttpClient.request` y el `reviewer` de #296 (RECHAZADO sobre `0c5d56f`) mostró dos caminos que lo
    salteaban: `EngineResponse.json()`, que lanza `response_unreadable` cuando el adaptador decodifica después de que
    `request()` devolvió, y un `ProviderUnavailable`/`ProviderRateLimited` lanzado por el propio adaptador. En
    `run_hook` no se escapa nada de lo que sale del gancho, el log `provider_operation` muestra la clase final y no
    hay doble conversión. El cliente solo sigue decidiendo las filas "no salió" (tope agotado, error de conexión).
  - **Cuándo cuenta una escritura:** el primer pedido que escribe se clasifica con Q-326 a) y recién cuenta desde que
    empieza el pedido siguiente de la operación (`note_write()` al terminar, `begin_request()` al empezar el otro).
    Así un 429 o un 5xx de ese mismo pedido, su cuerpo ilegible o un "no procesado" que el adaptador traduzca de su
    respuesta (RN-ENG-05) no se convierten: no hubo una escritura anterior que pudiera haber cambiado algo.
- **Fases sin recortar (por qué):** la primera versión recortaba cada fase a `min(fase, restante)` y prometía que un
  `connect` recortado diera `connection_failed`. No es determinista: el `asyncio.timeout` se abre antes que el
  `fail_after` de `httpcore`, así que con los dos al mismo restante casi siempre vence primero el tope y el pedido queda
  `ProviderUnknown` (lo marcó el `reviewer` de #296). Las alternativas eran recortar las fases y abrir el tope con un
  margen por encima, para que la fase ganara siempre (una carrera de relojes con una constante mágica), o no recortar.
  Se elige **no recortar**: es lo más simple, y cada clasificación es verdadera: `ConnectTimeout` solo si la fase
  declarada vence antes que el tope (el pedido de verdad no salió) y, si vence el tope, ambiguo. El costo es un
  `ProviderUnknown` de más cuando el tope corta una conexión de una escritura; SPEC-06 lo recupera con
  `find_charge`/`get_charge` (RN-ENG-11), y nunca hay un `connection_failed` falso.
- **Event loop:** uno nuevo por pedido; al terminar, se cancelan las tareas pendientes, `shutdown_asyncgens()` y
  `loop.close()`, sin `asyncio.run` ni `shutdown_default_executor()` (esperarían a un DNS colgado y estirarían el
  tope). Dentro de la corrutina no se toca Django. Si el hilo ya tiene un *loop* corriendo → `AdapterContractError`
  antes de enviar.
- **Servidor:** `backend/config/gunicorn.conf.py` fija `timeout = 45`, y un test exige
  `timeout ≥ MAX_OPERATION_TIME + SERVER_MARGIN` = 30 s + 15 s (el margen cubre el trabajo propio de la request de 04:
  BD, auditoría, credenciales). Valores: **Q-334 a)**, decidida por el dueño el 2026-12-22.

## Consecuencias
- Se gana: RNF-INT-08 se cumple con una cota escrita y probada; una sola regla para todos los adaptadores; DNS también
  queda bajo el tope; la clasificación de zona roja no cambia de forma (no hay estados nuevos).
- Se paga: un *event loop* por pedido (milisegundos, frente a un `httpx.Client` por pedido que ya se paga); el *hook*
  `replace_transport` recibe un `httpx.AsyncBaseTransport` (`MockTransport` sirve, pero un test que arma la respuesta
  con un iterador síncrono, como `test_client_config.py`, se adapta; un transporte propio de test implementa la
  interfaz asíncrona); el motor queda solo para código síncrono.
- Un `getaddrinfo` colgado deja su hilo del *executor* vivo hasta que el sistema lo suelte: no demora la respuesta,
  pero puede demorar la salida ordenada del worker (gunicorn o Celery), porque el intérprete une esos hilos al salir.
- *(Q-335 a))* Una operación que ya escribió nunca termina en un error reintentable salido del cliente: SPEC-06 la
  recupera por el camino de RN-ENG-11 (misma clave o `find_charge`/`get_charge`) y no por reintento. Se paga con algún
  `ProviderUnknown` donde el proveedor tal vez no procesó nada (p. ej. un 503 de un GET de relectura) y con perder el
  `retry_after` de un 429 en ese caso. RN-ENG-05 lo dice con Historial en la spec 1.0.9.
- Con *gthread* (el override de dev), el `timeout` de gunicorn no corta pedidos en curso: la cota real es el tope del
  motor; el `timeout` explícito protege a los workers *sync* de producción.
- Pendiente: SPEC-05 declara `operation` para Mercado Pago (≤ `MAX_OPERATION_TIME`); SPEC-06/07 fijan el
  `time_limit` de sus tareas Celery que llaman al motor por encima de `MAX_OPERATION_TIME`.
