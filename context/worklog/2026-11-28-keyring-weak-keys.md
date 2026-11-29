# 2026-11-28 — keyring-weak-keys

- **Nivel:** O2 (zona roja: cifrado, settings, CI smoke; pasa por `reviewer`).
- **Intención:** aplicar Q-436 (dueño, 2026-11-28): en `prod`, `require_keyring()` rechaza además toda clave hecha de
  un solo byte repetido (`0x00`, `0x01`, `0xff`…), con cualquier id y sin nombrar el valor. El smoke de CI deja de
  depender de una clave pública: `scripts/smoke_stack.py` genera una aleatoria por corrida y se la pasa al Compose;
  `infra/docker-compose.ci.yml` la toma del entorno y falla claro si falta. Seguimientos de la revisión de #173:
  ADR-0003 §4 y `design.md §3.2` dejan de llamar *system check* a lo que corre en `ready()`, y el comando de
  `env.example` queda copiable.
- **Alcance esperado:** `backend/apps/integrations/checks.py`, `backend/tests/integrations/test_keyring_settings.py`,
  `scripts/smoke_stack.py`, `scripts/tests/` del smoke, `infra/docker-compose.ci.yml`, `env.example`,
  `context/decisions/ADR-0003-cifrado-credenciales.md`, `specs/04-integration-management/{clarifications,design,
  tasks}.md` y este worklog. Sin cambios en `.github/workflows/` (Q-063).
- **Cómo se verifica:** tests de `prod` que rechazan `0x00`, `0x01` y `0xff` repetidos con cualquier id y aceptan una
  clave aleatoria; tests del smoke (genera la clave y no la imprime); suite backend completa; tests de `scripts/`;
  `scripts/smoke_stack.py` sobre las imágenes `runtime`; ruff, format, mypy, tamaño de archivo, gitleaks.

## Qué se hizo
- `apps/integrations/checks.py`: con `INTEGRATIONS_REJECT_TEST_KEYRING` (`prod`), `require_keyring()` rechaza además
  toda clave que sea su primer byte repetido; compara cada clave con `hmac.compare_digest` y acumula sin cortar en la
  primera, y calcula las dos reglas antes de decidir. El mensaje nombra la regla, nunca la clave ni su id.
- `backend/tests/conftest.py`: el llavero por defecto de los subprocesos pasa de 32 bytes `0x00` a los bytes
  100..131 (ni de test ni de un byte repetido).
- `scripts/smoke_stack.py`: cada corrida pone una clave nueva (`secrets.token_bytes(32)`, base64url) en
  `SMOKE_CREDENTIAL_KEY` de su propio entorno, que heredan los `docker compose`; nunca va en un argv ni se imprime.
  `infra/docker-compose.ci.yml` arma `smoke:${SMOKE_CREDENTIAL_KEY:-}`: con `:-` y no `:?` porque el paso
  "Compose override names these images" de `ci.yml` corre `config --images` sin esa variable; sin ella el llavero
  queda `smoke:` solo y `backend`, `worker` y `beat` no arrancan, con el error que nombra las variables.
- `scripts/tests/test_smoke_stack_wiring.py`: la lista de la biblioteca estándar suma `base64` y `secrets`, y la
  expresión de los imports acepta dígitos (antes `base64` se leía como `base`).
- Documentos: Q-436 en `clarifications.md`, dos filas en el historial de ADR-0003 y el texto de §4 (`ready()`, no
  *system check*), `design.md §3.2` (`checks.py`), el comando copiable de `env.example` y T-INT-06 ✅ en `tasks.md`.

## Resultado
Suite backend completa: 3535 en verde. `scripts/tests`: 934 en verde y uno que falla solo en el contenedor local
(`test_AC_PLT_27_gitattributes_forces_lf_for_sh_and_dockerfile`: `git check-attr` no lee el worktree montado).
`scripts/smoke_stack.py` sobre las imágenes `runtime`: `smoke passed`; `config --images` sin `SMOKE_CREDENTIAL_KEY`
sigue resolviendo las dos imágenes. ruff, format, mypy y tamaño de archivo en verde. Sin cambios en
`.github/workflows/`.

## Preguntas nuevas (Q-xxx)
Q-436, decidida por el dueño (2026-11-28).
