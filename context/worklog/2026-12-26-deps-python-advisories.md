# 2026-12-26 — deps-python-advisories

- **Nivel:** O0
- **Intención:** cerrar los 31 hallazgos no bloqueantes de Python que `deps-audit` lista en `main` (corrida
  51990873873, sobre `7d472d9`) actualizando `backend/uv.lock` solo dentro de los rangos ya declarados:
  - `sqlparse` 0.6.0 → 0.6.1 (CVE-2026-112307, moderado, GHSA-xmww-55xg-h3vc en OSV; se corrige en 0.6.1). Es
    dependencia de ejecución: la trae `django` 5.2.20, que pide `>=0.3.1`.
  - `filelock` 4.2.6 → 4.7.0, la última (30 CVE: 5 moderados y 25 bajos; los corrige 4.3.0). Solo del grupo `dev`:
    `pip-audit` 2.10.1 → `cachecontrol[filecache]` 0.14.4, que pide `>=3.8.0`.

  Con el `uv` 0.14.0 de `backend/Dockerfile` (mismo digest), corrido dentro de su imagen de Python 3.12.16:
  `uv lock --upgrade-package sqlparse --upgrade-package filelock`. En seco da solo esos dos cambios (94 paquetes).
- **Alcance esperado:** `backend/uv.lock` y esta entrada, sin tocar `backend/pyproject.toml`. Es zona roja
  (`backend/**`, dependencias): PR con label `zona-roja` y veredicto del `reviewer`. No cambia
  `scripts/audit_tool_requirements.txt` (las herramientas que instala `deps-audit`, con su propio `filelock` 4.2.6): su
  encabezado pide regenerarlo al subir `pip-audit`, y lo que instala un check requerido va en un cambio propio. Si
  cambia de versión algún otro paquete, se frena y se anota. El tablero se actualiza en el cierre de la sesión.
- **Cómo se verifica:** `uv lock --check` en verde con el lock nuevo; el diff solo mueve `sqlparse` y `filelock`; OSV
  sin advisories para `sqlparse` 0.6.1 ni `filelock` 4.7.0; CI completo en verde en el head del PR, en particular
  `deps-audit` sin hallazgos de Python (hoy, 31), `tests`, `coverage`, `migrations` y `build` (la imagen instala el
  lock con `uv sync --frozen`).

## Qué se hizo
- Con el binario `/uv` de `ghcr.io/astral-sh/uv:0.14.0` dentro de `python:3.12.16-slim-trixie` (los dos con el digest
  de `backend/Dockerfile`) y `UV_NO_CONFIG=1`: `uv lock --upgrade-package sqlparse --upgrade-package filelock`. Solo
  cambió `backend/uv.lock` (+6 −6): la versión, el sdist y el wheel de cada uno.
  - `filelock` 4.2.6 → 4.7.0. No tiene dependencias propias y pide Python `>=3.11`.
  - `sqlparse` 0.6.0 → 0.6.1. Sus únicas dependencias son de extras (`dev`, `doc`), y pide Python `>=3.10`.
  - Ningún otro paquete cambia: 94 en la resolución, antes y después.

## Resultado
Hecho en #338 (`2f4d32b`).

Hecho. Local:
- `uv lock --check` en verde con el lock nuevo.
- Los cuatro archivos nuevos del lock (sdist y wheel de cada paquete) coinciden con PyPI en nombre, URL, sha256 y
  tamaño.
- La mitad de Python de `audit_deps.py`, como en CI (las herramientas de `scripts/audit_tool_requirements.txt`, `uv
  export --frozen --all-groups` y `pip-audit` contra OSV), en la imagen de Python del backend: con el lock de `main`,
  31 hallazgos (`filelock` 30, `sqlparse` 1); con el nuevo, ninguno. En los dos casos audita 92 dependencias.

CI: pipeline completo en verde sobre `01fca15` (ver el PR).

## Preguntas nuevas (Q-xxx)
Ninguna. Seguimiento: `scripts/audit_tool_requirements.txt` sigue con `filelock` 4.2.6. Lo instala `deps-audit` para
correr `pip-audit` y no es lo que se audita; su encabezado pide regenerarlo al subir `pip-audit`, y lo que instala un
check requerido va en un cambio propio.
