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
- `WebhookKeyPanel.test.tsx`: `test_RN_INT_27_a_refusal_%s_casts_no_doubt_on_the_key` (403, 409 `organization_suspended`,
  503 `organization_busy`). Tras cualquier resultado se vuelve a leer el detalle, y una relectura buena borra la duda; por
  eso el test hace fallar esa relectura (como el test vecino de la duda): si no, marcar la duda con cualquier error no se nota.
- `CredentialsDialogState.test.tsx`: `test_RF_INT_04_RF_INT_06_a_%s_saved_on_retry_speaks_of_the_mode_it_was_opened_with`
  (reactivación y reemplazo): un primer intento incierto cambia el estado detrás, el reintento sale bien y el aviso es el
  del modo con que se abrió.
- `CashRegisterDialogState.test.tsx`: `test_RF_INT_09_every_unknown_outcome_is_remembered_not_only_the_last`: dos envíos
  inciertos con nombres distintos y un `conflict` al volver al primero dice "quizás ya se creó".
- Cada test se comprobó con la mutación que pedía la revisión (sin commitear): duda ante cualquier error en
  `useRegenerateWebhookKey`, `setSaved({ mode, result })` en `CredentialsDialog.tsx` y `setUncertainSent(new Set(keys))` en
  `CashRegisterDialog.tsx`; los tres fallan con la mutación y pasan con el código actual.

## Resultado
Hecho. Sin cambios de código de producción ni bugs encontrados. Local: `pnpm test` 104 archivos / 1217 tests en verde
(dos shards); `pnpm typecheck`, `pnpm lint`, `pnpm format:check` y `pnpm build` en verde.

## Preguntas nuevas (Q-xxx)
Ninguna.
