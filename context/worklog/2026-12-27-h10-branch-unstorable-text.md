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
- Antes de cambiar nada, una prueba descartable (no se commitea) mandó U+0000 y un sustituto suelto a cada escritura de
  SPEC-02 que recibe texto: alta y edición de sucursales, edición de la organización, invitaciones (crear y aceptar),
  cambio de rol y los filtros de las listas. Solo sucursales daba `500` por un valor: H-10 tal como está registrado, en
  `name`, `code` y `address` (`DataError` con U+0000 y `UnicodeEncodeError` con el sustituto, al guardar). La edición de
  la organización, las invitaciones y el cambio de rol ya los rechazan con sus serializers de DRF.
- `services/branches.py::_clean`: un valor que no es un texto, o un texto que PostgreSQL no puede guardar (`_storable`:
  UTF-8 válido y sin U+0000, la misma regla que `is_storable` de 04), es `invalid` con "Tiene que ser un texto."; no se
  escribe nada ni hay evento de auditoría. El docstring del módulo lo dice.
- Tests: `test_RF_TEN_06_create_refuses_a_text_postgres_cannot_store` (`test_branches.py`) y
  `test_RF_TEN_06_patch_refuses_a_text_postgres_cannot_store` (`test_branch_detail.py`), seis casos cada uno (tres
  campos por dos textos): `400 validation_error`, el error exacto del campo, nada guardado y ningún evento. Los 12
  fallaban antes del cambio con el `500` y pasan después.
- Verificación: `tests/tenancy` (1666 tests) y la suite completa del backend (6428 tests) en verde; `ruff check`,
  `ruff format --check`, `mypy . ../scripts` (792 archivos) y `check_file_size` en verde; `check_spec_state` sin drift.
- Encontrado de paso, sin corregir acá porque es otra causa en otras rutas: un `400` que repite un sustituto suelto (el
  nombre de un campo que no se acepta, o un `role` que el mensaje de DRF repite) no se puede escribir en UTF-8 y sale
  `500`. Queda como hallazgo 8 de `specs/02-tenancy-rbac/verification.md §7`, con las rutas medidas; decide el dueño
  dónde se corrige.
- Documentos: H-10 resuelto en `specs/04-integration-management/verification.md` (§8, la lista "De SPEC-02" y §9);
  `specs/02-tenancy-rbac/verification.md` §7 (hallazgos 7 y 8) y §8; `context/11-estado-actual.md` §1 y §3.

## Resultado
Ver el PR.

## Preguntas nuevas (Q-xxx)
Ninguna. El hallazgo 8 de `specs/02-tenancy-rbac/verification.md §7` queda para el dueño.
