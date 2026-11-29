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
(se completa al cerrar)

## Resultado
(se completa al cerrar)

## Preguntas nuevas (Q-xxx)
Q-436, decidida por el dueño (2026-11-28).
