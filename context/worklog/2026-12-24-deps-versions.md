# 2026-12-24 — deps-versions

- **Nivel:** O1
- **Intención:** alinear las versiones fijadas que citan los documentos (C-13) con lo que entró por Dependabot en
  #288, #267, #287, #265 y #266, como hizo `2026-11-27-deps-versions.md` después de #73, #147 y #116. Sin cambios de
  código ni de comportamiento.
- **Alcance esperado:** `specs/00-platform/design.md` (§3.6 y tabla de §8), `specs/00-platform/spec.sdd.md` (versión
  e Historial), `.pre-commit-config.yaml` (`rev` de `ruff-pre-commit` al commit del tag v0.17.8,
  `580f4ecf88124e8226fb96231fe92f115d14b339`), `AGENTS.md` (versión de ruff), el comentario de
  `.github/dependabot.yml` (`eslint-config-next` 16.5.3), `context/11-estado-actual.md` y este worklog. Toca rutas de
  zona roja (`.github/`, `.pre-commit-config.yaml`, `AGENTS.md`): el PR pasa por `reviewer`. No toca
  `.github/workflows/`. Queda fuera `pnpm/action-setup` (cambia cuando el dueño mergee #67).
- **Cómo se verifica:** cada versión de la tabla de §8 coincide con `backend/pyproject.toml`/`backend/uv.lock` y
  `frontend/package.json`/`frontend/pnpm-lock.yaml` de `main` (`043b779`); el `rev` de `ruff-pre-commit` es el commit
  del tag v0.17.8 (`git ls-remote https://github.com/astral-sh/ruff-pre-commit refs/tags/v0.17.8`); `pre-commit run
  --all-files` con el hook nuevo no cambia archivos; `python scripts/check_spec_state.py` sin drift; CI en verde;
  gitleaks sin hallazgos.

## Qué se hizo
(se completa al cerrar)

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
