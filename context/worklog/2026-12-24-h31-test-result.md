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

## Qué se hizo
_(se completa al cerrar)_

## Resultado
Ver el PR.
