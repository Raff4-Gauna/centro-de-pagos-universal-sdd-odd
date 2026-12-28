# 2026-12-27 — h33-refused-helper

- **Nivel:** O0 (un renombre dentro de un test).
- **Intención:** cerrar H-33 de `specs/04-integration-management/verification.md §8` (baja, tests; nota no bloqueante
  del `reviewer` de #345): en `CredentialsDialog.test.tsx`, la constante local `refused` de
  `test_RN_INT_22_a_refused_set_keeps_the_form_and_says_why` oculta, dentro de ese test, al ayudante `refused` del
  archivo. La constante pasa a llamarse `refusedSet`, como propone el hallazgo; ningún test cambia lo que verifica.
- **Alcance esperado:** `frontend/src/modules/integrations/components/CredentialsDialog.test.tsx`;
  `specs/04-integration-management/verification.md` (H-33 resuelto en §8 y fuera de la lista de abiertos de §9),
  `context/11-estado-actual.md` (§1 y §3, fuera de la lista de abiertos) y este worklog.
- **Cómo se verifica:** el archivo de tests en verde con la misma cantidad de tests; ningún otro `refused` local en el
  archivo; la suite del frontend, `lint`, `typecheck`, prettier y `check_file_size` en verde; `check_spec_state` sin
  drift; gitleaks sin hallazgos; CI en verde.

## Qué se hizo
- `test_RN_INT_22_a_refused_set_keeps_the_form_and_says_why`: la constante local `refused` (la ruta que rechaza el set
  con `connection_test_failed` y `auth_invalid`) pasa a llamarse `refusedSet`. El ayudante `refused(code, status)` del
  archivo queda como estaba; lo siguen usando los cinco casos de `test_RN_INT_04_a_final_refusal_%s_empties_the_form`.
- Verificación: los 20 tests de `CredentialsDialog.test.tsx` pasan antes y después del cambio, y `refused` queda como
  nombre solo del ayudante. Suite completa del frontend (1272 tests), `lint`, `typecheck`, prettier, `build` y
  `check_file_size` en verde; `check_spec_state` sin drift.
- `specs/04-integration-management/verification.md`: H-33 resuelto (§8), con la mención de §7 y la lista de abiertos de
  §9 al día; `context/11-estado-actual.md` §1 y §3: fuera de la lista de abiertos.

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
