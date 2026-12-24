# 2026-12-24 — field-data-command-refactors

- **Nivel:** O1
- **Intención:** cerrar los hallazgos de refactor H-18, H-20 y H-25 de `specs/04-integration-management/verification.md
  §8` (elegidos por el dueño el 2026-12-24 antes de *Verified* de 04). Sin cambios de contrato ni de reglas.
  - H-18: `--check` de `integrations_migrate_field_data` envuelve las excepciones del servicio como lo hace la corrida
    (`CommandError` con el tipo, código 1), sin traceback ni mensaje que pueda traer datos (C-06).
  - H-20: `positive_int` pasa a un módulo común de los comandos de `integrations`; los dos comandos lo importan de ahí.
  - H-25: la rama de `domain/field_data.py` que nunca se ejecuta ("un campo que ahora es secreto") queda documentada como
    defensa (no se quita: es un chequeo de credenciales, zona roja).
- **Alcance esperado:** `backend/apps/integrations/management/commands/integrations_migrate_field_data.py`,
  `.../integrations_reencrypt_credentials.py`, un módulo nuevo para `positive_int` (fuera de `commands/` para que Django
  no lo tome como comando), `backend/apps/integrations/domain/field_data.py` (solo comentario), los tests del comando
  que cubren `--check` y `positive_int`, `specs/04-integration-management/verification.md` (H-18, H-20 y H-25 resueltos),
  `context/11-estado-actual.md` y este worklog. Zona roja (comandos de operador, credenciales): el PR pasa por
  `reviewer`.
- **Cómo se verifica:** test nuevo que hace fallar el servicio en `--check` y espera `CommandError` con el tipo y código 1,
  sin traceback; los tests existentes de los dos comandos en verde; ruff, format y mypy en verde; `check_file_size`,
  `check_spec_state` sin drift; gitleaks sin hallazgos; CI en verde.

## Qué se hizo
(se completa al cerrar)

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna.
