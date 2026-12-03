# 2026-12-03 — spec-state-oldest-merge

- **Nivel:** O0
- **Intención:** que `check_spec_state.py` tome como merge de una tarea el commit con PR **más viejo** que la nombra,
  no el más nuevo: un PR posterior de documentos que nombra la tarea (#186, "close T-INT-11") hoy desplaza al merge
  real (#185, `8838e5d`) y produce un drift falso que la excepción `squashed_without_id` no puede corregir.
- **Alcance esperado:** `scripts/spec_state.py` (`git_commits`), `scripts/check_spec_state.py` (comentario),
  `scripts/tests/test_check_spec_state.py` y esta entrada. `scripts/**` es zona roja (T-PLT-06): PR con label
  `zona-roja` y veredicto del `reviewer`.
- **Cómo se verifica:** test nuevo que falla con el código actual (un `docs: … (T-DEMO-01) (#8)` posterior al merge
  `#7` no debe cambiar la evidencia esperada) y pasa después; `pytest -c scripts/pytest.ini scripts/tests` en verde;
  `python scripts/check_spec_state.py` sobre `main` → "OK: sin drift"; CI completo en verde.

## Qué se hizo
- `scripts/spec_state.py::git_commits`: `git log` va del más nuevo al más viejo; ahora un commit con PR siempre
  reemplaza la elección anterior, así que gana el merge **más viejo** que nombra la tarea. Un commit sin PR solo se
  toma si no hay otro (sigue valiendo `test_commit_without_pr_does_not_override_a_linked_merge`).
- Docstring de `scripts/check_spec_state.py` (punto 1) al día.
- Test nuevo `test_later_pr_naming_the_task_keeps_the_original_merge`: falló con el código anterior
  (`assert 1 == 0`) y pasa con el nuevo.

## Resultado
Hecho. `pytest -c scripts/pytest.ini scripts/tests/test_check_spec_state.py`: 29 passed. Suite de `scripts/tests`:
935 passed y 1 falla local que también falla en `main` sin este cambio
(`test_AC_PLT_26_pip_audit_is_isolated_from_planted_modules`, depende del entorno; en CI pasa). `ruff check` y
`ruff format --check` en verde. `python scripts/check_spec_state.py` sobre esta rama (que incluye #186): "OK: sin
drift".

## Preguntas nuevas (Q-xxx)
Ninguna.
