# 2026-12-24 — h31-test-result

- **Nivel:** O1 (bug con causa clara y ajuste de UI). Decisión del dueño del 2026-12-24: corregir H-31 antes de su
  validación manual de 04.
- **Intención:** que el resultado de "Probar conexión" del detalle de una integración no quede a la vista cuando ya no
  vale (H-31 de `specs/04-integration-management/verification.md`, pasos 15 y 20 de la pre-pasada). Se quita cuando el
  detalle se relee con otro estado, nombre, configuración, credenciales, identificador de webhooks o fecha de
  desactivación o desconexión (terminó otra acción, en esta pestaña o en otra). El aviso del `429` se quita cuando vence la
  espera de `Retry-After`. Lo que cambia la prueba misma (estado y motivo de la conexión, fecha de la prueba, cuenta) no lo
  quita. Si la prueba informa que la empresa quedó suspendida, su resultado sigue a la vista sin el botón, como hoy.
- **Alcance esperado:** `frontend/src/modules/integrations/components/ConnectionTestButton.tsx`,
  `IntegrationDetailScreen.tsx` y `ConnectionTestButton.test.tsx`; `specs/04-integration-management/design.md` (§3.9 y
  nota 1.0.14) y `spec.sdd.md` (1.0.14, solo historial: sin cambios en RN, RF, RNF ni AC); `verification.md` (H-31, §9) y
  `context/11-estado-actual.md`; este worklog.
- **Cómo se verifica:** tests nuevos en `ConnectionTestButton.test.tsx` que fallan sin el cambio y pasan con él (otra
  acción quita el resultado; la relectura que dispara la prueba no lo quita; el aviso del `429` se va al vencer la espera y
  no antes; el foco no se pierde). Los tests que ya existen siguen en verde, incluido el de la empresa suspendida. También
  `pnpm test`, lint, typecheck y prettier; `check_spec_state` sin drift; los pasos 15 y 20 en el navegador sobre el stack
  descartable; CI en verde.
- **Ampliación (2026-12-24, antes de seguir con el código, después de `7fd7d88`):**
  1. La relectura del detalle con que termina la prueba (la primera que se completa después de la respuesta, salga bien o
     no) cuenta como parte de la prueba. Sin eso, un `409 conflict` ("Las credenciales cambiaron mientras se probaba…") o
     un `invalid_transition` (desconectada mientras tanto) se quitaría apenas aparece, porque esa relectura trae el
     cambio. Lo señaló `frontend-dev` al terminar `7fd7d88`.
  2. H-32 (decisión del dueño del 2026-12-24): el aviso de `CredentialsAction` (credenciales reemplazadas o reactivadas,
     con su prueba o sin probar) solo se quitaba al volver a abrir el diálogo y podía contradecir una prueba posterior.
     Se quita también cuando termina una prueba pedida desde el detalle.
  3. `test_RN_INT_19_409_shows_its_text_and_the_state_that_was_saved` arma la relectura con un `management` incompleto
     (sin configuración ni credenciales). Con la regla nueva ya no prueba lo que dice: se corrige el fixture y se afirma
     que el aviso sigue.

  Suma al alcance `hooks/useIntegration.ts` (el momento en que termina la prueba), `components/CredentialsDialog.tsx`,
  `ConnectionTestButton.test.tsx` (ese fixture) y `ConnectionTestButton.result.test.tsx` (nuevo en `7fd7d88`). Se
  verifica igual: tests que fallan antes y pasan después, mutaciones y los pasos 15 y 20 en el navegador.
- **Ampliación 2 (2026-12-24, después de `cd3e97f`):** los tests de H-32 quedaron en `CredentialsDialogNotice.test.tsx`
  (nuevo; con ellos `ConnectionTestButton.result.test.tsx` llegaba a unas 400 líneas). `frontend-dev` encontró que, si se
  aprieta «Probar conexión» sin mover el foco (lector de pantalla en modo exploración, toque en iOS, control por voz), el
  aviso de credenciales tiene el foco cuando la prueba lo quita y el foco cae al `body`. Como en H-31, el foco pasa al
  botón del propio aviso («Reemplazar credenciales» o «Reactivar»), si está; si el aviso no tenía el foco, no se mueve.

## Qué se hizo
_(se completa al cerrar)_

## Resultado
Ver el PR.
