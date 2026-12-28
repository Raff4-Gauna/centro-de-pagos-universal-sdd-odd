# 2026-12-27 — h10-branch-unstorable-text

- **Nivel:** O1 (bug con causa clara).
- **Intención:** cerrar H-10 de `specs/04-integration-management/verification.md §8` (media, otro módulo), a pedido del
  dueño: `POST` y `PATCH /api/branches/` de SPEC-02 responden `500` cuando `name`, `code` o `address` traen U+0000 o
  un sustituto suelto, porque PostgreSQL no puede guardar ese texto. Pasan a responder `400 validation_error` con el
  código `invalid` en ese campo y el texto "Tiene que ser un texto.", el mismo que el servicio ya da a un valor que no
  es un texto y el que da 04 a los nombres de integraciones y Cajas; no se escribe nada. Un valor válido se comporta
  igual que antes.
- **Alcance esperado:** `backend/apps/tenancy/services/branches.py`; los tests de alta y edición de sucursales
  (`backend/tests/tenancy/api/test_branches.py` y `test_branch_detail.py`);
  `specs/04-integration-management/verification.md` (H-10 resuelto en §8 y fuera de las listas de abiertos),
  `specs/02-tenancy-rbac/verification.md` (§7), `context/11-estado-actual.md` (§1 y §3) y este worklog. Sin cambio de
  contrato: el `400 validation_error` ya figura en las dos rutas (`design.md §6` de 02 y `openapi.yaml`).
- **Cómo se verifica:** los casos nuevos fallan antes del cambio (el `500` del guardado) y pasan después; `tests/tenancy`
  y la suite completa del backend en verde; `ruff`, `ruff format`, `mypy` y `check_file_size` en verde;
  `check_spec_state` sin drift; gitleaks sin hallazgos; CI en verde.

## Qué se hizo
…

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
…
