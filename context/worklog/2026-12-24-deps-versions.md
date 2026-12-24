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
- `design.md`: tabla de §8 con django 5.2.20, psycopg[binary] 3.3.10, pydantic-settings 2.16.4, ruff 0.17.8,
  pyyaml 6.0.5, next y eslint-config-next 16.5.3, `react-hook-form` 7.94.0, `@tanstack/react-query` 5.108.9,
  `@types/react` 19.3.4, `@types/node` 24.19.5, prettier 3.10.3, postcss 8.5.35, autoprefixer 10.7.1, vite 8.4.5,
  `@vitejs/plugin-react` 6.3.1 y `@testing-library/user-event` 14.6.15; §3.6 cita `ruff-pre-commit` v0.17.8. Django,
  pydantic-settings, autoprefixer y `@vitejs/plugin-react` venían atrasadas desde #215 y #216 (2026-12-09). Las 55
  versiones en negrita de las cuatro filas coinciden con `backend/pyproject.toml` (kombu con `backend/uv.lock`) y
  `frontend/package.json` de `043b779`.
- `spec.sdd.md` 1.0.25 → 1.0.26 con fila en "Historial de cambios".
- Tablero: spec 00 en 1.0.26 y, de Dependabot, solo queda #67.
- `.pre-commit-config.yaml`: `ruff-pre-commit` en `580f4ecf88124e8226fb96231fe92f115d14b339` (v0.17.8), la misma
  versión que `backend/pyproject.toml` usa en CI.
- `AGENTS.md`: ruff del host en 0.17.8.
- `.github/dependabot.yml`: el comentario de eslint cita `eslint-config-next` 16.5.3; los tres plugins que nombra siguen
  en 2.32.0, 6.10.2 y 7.37.5 en `frontend/pnpm-lock.yaml`.
- Fuera de alcance (sin Q): la tabla de §8 no lista `pyjwt[crypto]`, `cryptography` ni `httpx`, fijados en
  `backend/pyproject.toml` (ADR-0004); sumar filas no es una alineación de versiones.

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
