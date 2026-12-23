# ADR-0015 — Versión del esquema de campos y migración de los datos guardados

- **Estado:** Aceptado (por el dueño, 2026-12-23)
- **Fecha:** 2026-12-23
- **Specs afectadas:** SPEC-03 (RF-ENG-06, AC-ENG-37; `design.md` §3.4, §3.6, §3.8, §9), SPEC-04 (RN-INT-28,
  RF-INT-04, RF-INT-16, RNF-INT-03; AC-INT-47 a AC-INT-50; `design.md §12`), SPEC-05 y siguientes (todo adaptador que
  cambie su esquema). Amplía ADR-0012 (no lo reemplaza). Aplica la decisión **Q-452 a)** del dueño (2026-12-22).

## Contexto
El adaptador declara su esquema de campos (RF-ENG-06): `credentials`, `configuration` y `branch_link`. SPEC-04 guarda
lo que la persona cargó contra ese esquema: `Integration.configuration` (`jsonb`), los campos no secretos de las
credenciales en `CredentialSet.public_fields` (`jsonb`; los secretos van cifrados) y los datos del vínculo en
`BranchLink.data` (`jsonb`). Nada registra con qué esquema se escribieron.

Una versión nueva de un adaptador puede quitar o renombrar un campo, volverlo obligatorio o cambiarle el tipo. Hoy:
- el adaptador recibe en su `IntegrationContext` datos con la forma vieja y puede fallar o comportarse mal;
- "Editar" (T-INT-55) reenvía la configuración completa: un campo que el esquema ya no declara da `unknown_field` y
  omitirlo lo borra; la pantalla avisa y pide aceptarlo;
- el detalle muestra el valor de un dato que el esquema ya no declara, con su nombre técnico (H-11 de la verificación
  de 04).

El dueño decidió **Q-452 a)**: quien cambia el esquema entrega la migración de los datos guardados. Falta el cómo, antes
de SPEC-05 (Mercado Pago, el primer adaptador real). El `FakeAdapter` tiene un esquema fijo; no hay todavía ningún dato
real guardado con otra forma.

Restricciones: `C-09` (nada de un proveedor fuera de `providers/<x>/`), `C-06` (ningún valor en logs ni errores), `C-17`
(migraciones de base reversibles), ADR-0011 (ninguna abstracción sin un caso real), RN-INT-15 (las tareas de sistema
siguen resolviendo con la organización suspendida), y que un `GET` no escribe.

## Opciones

**A. Dónde vive la migración**
1. **Migración de Django (`RunPython`) por cada versión de cada adaptador**, en `apps/integrations/migrations/`. Contras:
   código de un proveedor fuera de `providers/<x>/` (`C-09`); las migraciones de Django corren antes que el código
   nuevo y no pueden importar el adaptador sin acoplar la base a una versión del código; un paso que falla corta el
   despliegue entero.
2. **El adaptador declara la versión de su esquema y un paso puro por versión** (`FieldSchema.version` y
   `field_migrations: {n: paso de n a n+1}`), en su propio paquete. El motor valida la cadena al registrar y la aplica;
   04 decide cuándo y qué es válido. Pros: queda en `providers/<x>/`, es puro y se prueba sin base. Contras: un atributo
   más en el contrato.
3. **Sin versión: comparar los datos con el esquema actual y "reparar"** lo que no calza (descartar lo desconocido).
   Es la opción c) de Q-452, que el dueño no eligió: pierde datos sin que nadie los migre.

**B. Dónde se guarda la versión**
1. Una columna por tabla que guarda datos del esquema: `field_schema_version` en `integrations_integration`
   (`configuration`), `integrations_credentialset` (`public_fields`) y, si Q-453 a), `integrations_branchlink`
   (`data`). Cada escritura de una sección entera guarda su versión: editar la configuración no obliga a tocar las
   credenciales ni al revés.
2. Una sola columna en la integración para `configuration` y `public_fields`. Contras: un `PATCH` de la configuración
   tendría que reescribir también `public_fields` (y viceversa), y un paso roto en una sección bloquearía la otra.
3. La versión dentro del JSON (`{"_v": 2, …}`). Contras: mezcla metadatos con los campos del esquema, choca con
   `unknown_field` y no admite `CHECK`.

**C. Cuándo corre**
1. **Solo perezosa, escribiendo al leer.** Contras: un `GET` con efectos; con la organización suspendida no se puede
   escribir (`ensure_writable`); una escritura por cada lectura concurrente; auditoría por lecturas.
2. **Solo un comando de operador.** Contras: entre el despliegue y la corrida, el adaptador nuevo recibe datos viejos.
3. **Las dos: en memoria en cada lectura (sin escribir) y persistida por un comando idempotente** con `--check` y
   `--dry-run`, como `integrations_reencrypt_credentials` (ADR-0003 §5.4).

**D. Volver atrás (Q-454)**
1. **Sin pasos de vuelta (*fix-forward*).** Un proceso cuyo adaptador es más viejo que la versión guardada falla
   cerrado sobre esa fila (no escribe, no adivina).
2. **Paso de vuelta obligatorio** y `--to-version N` en el comando, para bajar los datos antes de redesplegar el tag
   anterior. Contras: duplica el trabajo de cada versión y el paso de vuelta de "quitar un campo" no puede devolver el
   valor.

## Decisión
Se elige **A.2 + B.1 + C.3 + D.1** (D.1 es Q-454 a), decidida por el dueño el 2026-12-23).

1. **Contrato (SPEC-03).** `FieldSchema.version: int = 1` (1…32767). `BaseAdapter.field_migrations:
   Mapping[int, FieldMigration]`, vacío por defecto: la clave `n` es el paso de `n` a `n + 1`; un paso es una función
   **pura** `(section, values) -> values` que recibe y devuelve solo valores no secretos ya guardados (`str`, `int`,
   `bool`, `None`; un `decimal` como su texto). Sin red, sin Django, sin log, sin descifrar. El registry rechaza al
   iniciar una cadena incompleta (faltan pasos, sobran claves, un valor que no es invocable) o una versión fuera de
   rango. `engine/field_migrations.py::migrate_fields` aplica la cadena en orden y envuelve cualquier falla en
   `FieldMigrationError` (sección, versiones y tipo de falla; nunca un valor ni el mensaje del paso), lanzado **fuera**
   del bloque `except` para que no quede `__context__` con la excepción del paso (como `ambiguous_after_write`,
   T-ENG-34; `from None` solo lo oculta). Los pasos no se borran nunca: un dato guardado en la versión 1 siempre se
   puede llevar a la actual. Que un paso no loguee es una regla de contrato verificada por la suite (AC-ENG-37).
2. **Versión guardada (SPEC-04).** `field_schema_version smallint NOT NULL`, `db_default=1`, `CHECK >= 1`, por tabla
   (B.1). El valor por defecto es seguro: hasta esta versión del código todos los adaptadores están en la versión 1, y
   un proceso viejo que inserta durante el despliegue escribe datos de la versión 1. La migración 0005 es reversible;
   su vuelta se niega si alguna fila tiene una versión mayor que 1 (bajarla haría pasar esos datos por la versión 1).
   Con RLS (Q-215) esa guarda necesita correr con bypass, o no vería filas ocultas.
3. **Lectura (04).** Antes de construir el `IntegrationContext` y antes de armar el detalle, cada sección se lleva en
   memoria a la versión actual y se valida campo por campo contra el esquema actual (`domain/field_data.py`, puro). Una
   lectura **nunca escribe**. El contexto lleva solo los secretos que el esquema actual declara. Los datos del vínculo
   (`BranchLink.data`) siguen el mismo mecanismo (Q-453 a)).
4. **Escritura (04).** Alta, `PATCH` con `configuration`, reemplazo y reactivación con juego nuevo ya reescriben la
   sección entera validada contra el esquema actual: guardan además la versión actual.
5. **Comando.** `integrations_migrate_field_data --operator <email> [--provider <code>] [--batch-size N] [--dry-run]
   [--check]` persiste la migración por organización y por fila (lock, re-chequeo de la versión bajo el lock, una sola
   `UPDATE` de la sección y su versión), audita `integration.field_data_migrated` (uno por organización y proveedor
   con secciones migradas; actor operador) y
   sale con código distinto de cero si queda alguna fila sin migrar o alguna falló. Se corre después de confirmar la
   versión nueva en producción.
6. **Falla (Q-456 a)).** Un paso que lanza, un resultado que no valida contra el esquema actual o una versión
   guardada mayor que la del adaptador: no se escribe nada, la operación que necesitaba el contexto falla con un error
   tipado sin llamar al proveedor (como `cipher_key_missing`, ADR-0003 §5), log `integrations.field_data_outdated` de
   nivel **ERROR** en todos los caminos (resolución, detalle, comando), sin valores ni nombres de campo, sin cambio de
   estado y sin auditoría. Editar la configuración o reemplazar las credenciales, que reescriben la
   sección entera, la dejan en la versión actual.
7. **Suite de contrato (SPEC-03).** El harness de cada adaptador da una muestra de datos guardados por cada versión,
   de la 1 a la actual; la suite exige una muestra por versión y que cada una, llevada a la actual, valide contra el
   esquema actual. Es la prueba de "toda versión tiene su migración" con datos, además de la estructural del registry.

## Consecuencias
**Se gana:** el adaptador nuevo nunca ve datos con la forma vieja, desde la primera request después del despliegue y
sin ventana; ningún dato se pierde ni se descarta en silencio; la migración vive con el adaptador (`C-09`) y se prueba
sin base; el operador verifica con `--check` como en la rotación de clave; H-11 se cierra en el backend (el detalle
solo muestra campos que el esquema actual declara no secretos); el aviso de T-INT-55 queda como red ante un catálogo y
un detalle leídos de procesos con versiones distintas durante un despliegue.

**Se paga:** dos atributos más en el contrato del adaptador y una muestra por versión en su harness; una columna por
tabla; una validación campo por campo en cada resolución de contexto (pura y barata); una lectura falla cerrado si el
autor cambió el esquema **sin** subir la versión (es su error, queda en el log y en `--check`).

**Decididas por el dueño (2026-12-23):** Q-453 a) (alcanza a los datos del vínculo, `T-INT-61`), Q-454 a) (sin pasos
de vuelta, D.1), Q-455 a) (no se admite un dato nuevo obligatorio que no se derive de lo guardado; la suite lo detecta
con la muestra) y Q-456 a) (falla cerrada, punto 6).

**Queda pendiente:** si algún día hace falta podar pasos viejos, se agrega una versión mínima soportada con su propio
ADR, después de un `--check` en cero.
