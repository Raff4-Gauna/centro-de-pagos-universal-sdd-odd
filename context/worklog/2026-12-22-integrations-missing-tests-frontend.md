# 2026-12-22 — integrations-missing-tests-frontend

- **Nivel:** O0
- **Intención:** completar, antes de *Verified* de SPEC-04 (decisión del dueño del 2026-12-22, `verification.md §8`, H-6),
  tres tests de frontend que pidieron las revisiones y faltan: el aviso del panel de webhooks sale solo ante un resultado
  incierto (de #282, T-INT-47); el mensaje de éxito de credenciales usa el modo con que se abrió el diálogo (de #283,
  T-INT-48); más de un intento incierto al crear una Caja (de #285, T-INT-50). Solo tests: no cambia código de producción.
  Si un test revela un bug, no se arregla: queda marcado (`it.failing`/`it.todo`) y se reporta.
- **Alcance esperado:** tests de `frontend/src/modules/integrations/` (archivos existentes o nuevos por C-14) y esta entrada.
- **Cómo se verifica:** los tests nuevos fallan si se rompe la regla que fijan (se comprueba alterando el código en local,
  sin commitear) y pasan con el código actual; `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm format:check` y
  `pnpm build` en verde.

## Qué se hizo
(pendiente)

## Resultado
(pendiente)

## Preguntas nuevas (Q-xxx)
Ninguna.
