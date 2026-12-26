# 2026-12-26 — audit-tools-filelock

- **Nivel:** O0
- **Intención:** regenerar `scripts/audit_tool_requirements.txt` con el procedimiento de su encabezado, para que el
  `filelock` de las herramientas de `deps-audit` pase de 4.2.6 a 4.7.0, el que tiene `backend/uv.lock` desde #338 (30
  CVE, 5 moderados; los corrige 4.3.0). El job `deps-audit` instala este archivo para correr `pip-audit` 2.10.1, que lo
  trae por `cachecontrol[filecache]`; no es lo que se audita. OK del dueño del 2026-12-26: lo mergea Claude, con
  veredicto del `reviewer` y pipeline en verde (Q-063 nombra solo `.github/workflows/` y `.github/actions/`).
- **Alcance esperado:** `scripts/audit_tool_requirements.txt` y esta entrada. En seco, con el `uv` 0.14.0 de
  `backend/Dockerfile` dentro de su imagen de Python 3.12.16, el archivo regenerado solo cambia la entrada de `filelock`
  (la versión y sus dos hashes): las otras 28 ya coinciden con `backend/uv.lock`, `pip-audit` sigue en 2.10.1 y el
  encabezado no cambia. Es zona roja (`scripts/**`): PR con label `zona-roja` y veredicto del `reviewer`. Si cambia otra
  entrada, se frena y se anota. El tablero se actualiza en el cierre de la sesión.
- **Cómo se verifica:** el diff solo toca la entrada de `filelock`; sus hashes coinciden con los de PyPI y con los de
  `backend/uv.lock`; las herramientas se instalan como en CI (`uv pip install --require-hashes --no-build`) y
  `pip-audit` corre sobre el lock sin hallazgos; `test_RN_PLT_14_dependabot_and_setup.py` en verde (entre otros,
  `test_AC_PLT_26_audit_tool_requirements_pin_pip_audit_with_hashes`); CI completo en verde en el head del PR, en
  particular `deps-audit`, que instala este archivo.

## Qué se hizo
- El procedimiento del encabezado, con el binario `/uv` de `ghcr.io/astral-sh/uv:0.14.0` dentro de
  `python:3.12.16-slim-trixie` (los dos con el digest de `backend/Dockerfile`): `uv export --frozen --only-group dev`
  del `backend/uv.lock` de la rama como restricciones y `uv pip compile` de `pip-audit==2.10.1` con
  `--generate-hashes --no-build`. El archivo nuevo es el mismo encabezado más ese resultado.
- Solo cambió la entrada de `filelock` (+3 −3): 4.2.6 → 4.7.0 y sus dos hashes (sdist y wheel). Las otras 28 entradas
  y sus notas `# via` quedan iguales.

## Resultado
Hecho en #340 (`9d7570e`).

Hecho. Local, en la imagen de Python del backend:
- Los dos hashes de `filelock` 4.7.0 coinciden con los de PyPI y con los de `backend/uv.lock`.
- Las herramientas se instalan como en `ci.yml` (`uv pip install --require-hashes --no-build`): `filelock` 4.7.0 y
  `pip-audit` 2.10.1.
- `pip-audit` sobre `uv export --frozen --all-groups`, como lo corre `audit_deps.py`: sin hallazgos y sin paquetes
  salteados (92 dependencias). Escribió su caché, que pasa por `filelock` (`cachecontrol[filecache]`).
- `pytest -c scripts/pytest.ini scripts/tests/test_RN_PLT_14_dependabot_and_setup.py`: 11 en verde.

CI: pipeline completo en verde sobre `12c7754` (ver el PR).

## Preguntas nuevas (Q-xxx)
Ninguna.
