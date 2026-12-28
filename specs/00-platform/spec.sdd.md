---
id: SPEC-00
modulo: platform
estado: Approved
track: S
version: 1.0.30
depende_de: []
actualizado: 2026-12-28
---

# Módulo de Plataforma (fundaciones)

## 1. Contexto y problema
Todavía no hay una línea de código. Si cada módulo arma su propio entorno, logging, settings o chequeos, las reglas
`C-01`, `C-09`, `C-11`, `C-13`–`C-17` quedan como intención y no como algo que el build hace cumplir. Esta spec
convierte `context/08-control-de-versiones-ci-cd.md` (y `ADR-0009`/`ADR-0010`) en reglas y criterios verificables:
entorno reproducible en contenedores, configuración segura, observabilidad y un pipeline de CI que bloquea lo que
viola la constitución desde el primer commit. No implementa ninguna regla de negocio.

## 2. Objetivo
Permitir que cualquier persona o agente levante el Hub completo con un comando y que **ningún cambio que viole
C-01/C-09/C-14/C-15/C-16/C-17 o filtre un secreto pueda llegar a `main`**, porque un chequeo automático lo bloquea.

## 3. Alcance
### 3.1 Incluido
- Estructura del repo (`backend/`, `frontend/`, `infra/`, `scripts/`, `.github/workflows/`) según los README de cada carpeta.
- Docker Compose de desarrollo: PostgreSQL, Redis, backend Django/DRF, worker Celery, beat, frontend Next.js.
- Settings por entorno (`base`/`dev`/`test`/`prod`) con validación al arrancar; `env.example` commiteado.
- Logging estructurado JSON a stdout con `request_id`/`task_id` propagado frontend → BFF → backend → Celery.
- Healthchecks `/healthz` (liveness) y `/readyz` (readiness).
- Pipeline de GitHub Actions, **pasos 1 a 9** de `08 §3` (lint → tamaño → secretos → type-check → arquitectura →
  tests → cobertura → migraciones → build), y pre-commit local (`08 §3.1`).
- Test de arquitectura `C-01`/`C-09` y chequeo de migraciones reversibles `C-17`, probados con casos sintéticos.
- Contrato OpenAPI generado y versionado en `specs/_contracts/openapi.yaml` + tipos del frontend (ADR-0005, Q-035).
- Protección de la rama `main` del repo **público** `Raff4-Gauna/centro-de-pagos-universal-sdd-odd` (ruleset +
  check de zona roja + ajustes de seguridad del repo, Q-042) y su script de verificación.
- Mecanismo de throttling de DRF (Q-038) y chequeo de CI contra `float` en dinero (Q-047).
- Frontend base: **esqueleto** del shell `(dashboard)` y componentes/infra comunes de `07 §1–§3` (Q-045).
- Sección "Comandos de desarrollo" de `AGENTS.md` y `infra/scripts/README.md` (bitácora de scripts puntuales, `08 §5`).

### 3.2 Fuera de alcance
- **Paso 10 del pipeline** (deploy a staging/producción), proxy (nginx/Caddy), registry de imágenes y backups:
  dependen del hosting, sin elegir (Q-020, Q-049).
- Túnel ngrok/cloudflared (Q-020): lo configura el primer módulo o spike que reciba webhooks (S-001/05/07).
- Login, JWT, cookie de sesión, adjuntar `Authorization` en el BFF, protección de rutas (`01-identity-access`).
- Organizaciones, memberships, roles, sucursales, managers tenant-aware reales y datos del selector (`02`, Q-044).
- Modelo de usuario (`AUTH_USER_MODEL`) (`01`, Q-053). Auditoría (`10`). Cualquier proveedor o adaptador (`03`+).
- Pantallas reales de Inicio, Configuración y demás (cada módulo en su §14). Límites concretos de rate limiting (01/07/11).
- Feature flags por organización (02); 00 solo provee el helper por variable de entorno (Q-052).
- Cualquier tabla de negocio. Esta spec no toca zonas rojas de negocio, pero sus tareas de contrato OpenAPI,
  chequeo de migraciones y tests de arquitectura se tratan como **zona roja** (Q-051).

## 4. Actores y permisos
| Acción | owner | admin | operator | viewer | sistema/ERP | anónimo |
|---|---|---|---|---|---|---|
| `GET /healthz`, `GET /readyz`, health del BFF | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Ver el esqueleto del shell (sin datos) | ✔ | ✔ | ✔ | ✔ | ✘ | ✔ provisorio (no hay login hasta 01) |
| Reenvío del BFF hacia el backend | ✔ | ✔ | ✔ | ✔ | ✘ (directo al backend) | ✔ provisorio (solo endpoints públicos en 00) |
| Encolar tarea de diagnóstico / Swagger UI | solo en `dev`/`test`, inexistente en `prod` (Q-056) | = | = | = | = | = |
| Llamar al backend directo desde el navegador | ✘ (CORS cerrado, Q-050) | ✘ | ✘ | ✘ | n/a | ✘ |

Actores técnicos: **desarrollador/agente** (corre Compose y pre-commit), **CI** (GitHub Actions, sin secretos),
**reviewer** (agente de solo lectura; su veredicto en zona roja es un comentario del PR que cita el SHA, Q-042),
**dueño del repo** (es el único que cambia ajustes; el agente abre los PR, etiqueta y puede mergear solo
con certeza total —pipeline completo en verde en el último commit, veredicto del reviewer sin bloqueantes, DoD
completo, squash—; ante cualquier duda mergea el dueño: Q-057) y **colaborador
externo** (repo público: puede forkear, abrir PR y comentar, nada más). Matriz completa en
`clarifications.md §H`.

## 5. Glosario del módulo
**BFF**: Route Handlers de Next.js (`app/api/`) que reenvían al backend sin lógica (`07 §3.2`). **request_id**:
identificador de correlación de una request, propagado entre componentes. **Liveness / readiness**: "el proceso
vive" / "puede atender (BD y Redis disponibles)". **Check requerido**: job de CI cuyo verde es condición de merge.
**BD descartable**: base creada para un job/entorno local que puede destruirse sin pérdida. **Ruleset**: conjunto
de reglas de GitHub que protege `main`. **Veredicto del reviewer**: comentario del PR, publicado con una cuenta con
permiso de escritura, que dice aprobado/rechazado y cita el SHA revisado.

## 6. Reglas de negocio (reglas de plataforma)
- **RN-PLT-01** El entorno de desarrollo completo corre en contenedores y se levanta con un único comando documentado; en el host solo se requieren Docker y las herramientas de pre-commit.
- **RN-PLT-02** La configuración llega solo por variables de entorno, validada con `pydantic-settings` (Q-040). Si falta una variable obligatoria o tiene formato inválido, el proceso **no arranca** y el error nombra la variable **sin imprimir ningún valor**. En `prod` son obligatorias `SECRET_KEY`, `ALLOWED_HOSTS`, URL de BD y URL de Redis, y `DEBUG` debe ser `False`.
- **RN-PLT-03** `.env` nunca se commitea. `env.example` (raíz, sin punto inicial: Q-048) está commiteado, con valores ficticios, y lista **todas** las variables de plataforma que leen los settings.
- **RN-PLT-04** Las credenciales de proveedores **no** son configuración de plataforma: los settings del Hub no leen variables de credenciales de proveedores (Q-006, C-06, ADR-0003). Las variables de spikes viven **separadas** de las de plataforma (`spikes/env.example`, elegido en design) y los settings nunca las leen (Q-048).
- **RN-PLT-05** Los logs operativos se emiten solo a stdout, en JSON, un evento por línea, con `timestamp` (ISO-8601 en UTC), `level`, `request_id` o `task_id`, `component`, `message` y `organization_id` cuando aplica (C-16, 08 §6), con `structlog` sobre `logging` estándar para Django, DRF, Celery y librerías (Q-034). Prohibido `print` y escribir logs a archivo.
- **RN-PLT-06** Ningún log incluye `Authorization`, `Cookie`, `Set-Cookie`, tokens, credenciales, query strings ni cuerpos crudos de request/response (C-06). El log de acceso registra método, **plantilla de ruta** (nunca el path crudo), status y `duration_ms` (Q-041).
- **RN-PLT-07** Toda request tiene un `request_id` **UUIDv4** que viaja en el header `X-Request-ID`: el BFF lo genera si falta, se propaga frontend → BFF → backend → tareas Celery (como header de la tarea) y se devuelve en la respuesta. Un valor entrante que no es un UUID válido se descarta y se genera uno nuevo (Q-041).
- **RN-PLT-08** Ningún archivo de código (`.py`, `.ts`, `.tsx`, `.jsx`) supera **400 líneas físicas** (401 falla), **tests incluidos** (C-14, ADR-0009). Lo verifica `scripts/check_file_size.py` (raíz del repo) en pre-commit y en CI; solo excluye migraciones, fixtures y archivos generados (`frontend/src/types/`, `next-env.d.ts`), con la lista explícita en el script (Q-043; `context/legacy-source/`: Q-055).
- **RN-PLT-09** La frontera del adaptador (C-09: nada fuera de `providers/` importa de `providers/*`) y la tenencia (C-01: sin `Model.objects` crudo en `services/`) se verifican con tests de arquitectura en CI **desde el primer commit**, aunque todavía no existan apps de negocio.
- **RN-PLT-10** Toda migración es reversible y se prueba aplicar → revertir → reaplicar en una BD descartable; no puede faltar una migración; esquema y datos van en migraciones separadas; los nombres son descriptivos (C-17, 08 §5).
- **RN-PLT-11** El pipeline ejecuta los pasos 1–9 de `08 §3` en ese orden, cada uno bloqueante, con fail-fast: el build (paso 9) solo corre si pasaron todos los anteriores. Herramientas (Q-031, Q-033): `ruff` (lint + format), `eslint` + `prettier`, `mypy` (+ stubs de Django y DRF), `tsc --noEmit` (`strict`), `pytest` + `pytest-django`, `vitest` + Testing Library.
- **RN-PLT-12** A `main` solo se llega por PR con todos los checks requeridos en verde y merge por squash. Un ruleset sobre `main` impide push directo, force-push y borrado, exige **0 aprobaciones** (un solo desarrollador no puede aprobarse a sí mismo) y **no tiene actores con bypass** (C-15, Q-042). Un PR con label `zona-roja`, o que toca rutas de zona roja (lista en design), solo pasa el check `zona-roja` si tiene el label y un veredicto "aprobado" del `reviewer` publicado por una cuenta con permiso de escritura que cita el SHA del último commit del PR.
- **RN-PLT-13** El escaneo de secretos (`gitleaks`) es bloqueante en pre-commit (archivos staged) y en CI (commits del PR), con allowlist acotada a placeholders `<ver .env: …>` (C-06, 08 §3.3, Q-037). Además están activos el secret scanning y la push protection de GitHub.
- **RN-PLT-14** Las dependencias están fijadas con lockfile commiteado — backend `uv` (`pyproject.toml` + `uv.lock`), frontend `pnpm` (`pnpm-lock.yaml`) — y CI/imágenes instalan solo desde el lockfile congelado (C-13, Q-030). Versiones mayores según Q-029; imágenes base por tag exacto (idealmente digest). `pip-audit` y `pnpm audit` bloquean severidad alta/crítica, con excepciones con fecha de vencimiento; Dependabot semanal (Q-037).
- **RN-PLT-15** El contrato de la API es el OpenAPI que genera `drf-spectacular`, commiteado en `specs/_contracts/openapi.yaml`; los tipos del frontend se generan con `openapi-typescript` desde ese archivo; un contrato o tipos desactualizados hacen fallar CI (ADR-0005, Q-035). La API queda en `/api/` sin versión en la URL (versión en `info.version`) y los errores usan un sobre único `application/problem+json` (RFC 9457) con `code` estable y `request_id`, sin trazas ni secretos (Q-036).
- **RN-PLT-16** El frontend no contiene reglas de negocio; el BFF es pass-through y en 00 no agrega autenticación (07 §3.2). El navegador habla **solo** con el BFF (mismo origen; CORS del backend cerrado); la URL del backend solo existe del lado servidor de Next y ningún secreto ni URL interna lleva prefijo `NEXT_PUBLIC_` (Q-050).
- **RN-PLT-17** `/healthz` no depende de servicios externos y devuelve estado y SHA corto de la versión; `/readyz` verifica BD y Redis. Ninguno expone otros detalles internos (versiones de dependencias, hosts, trazas) (Q-039).
- **RN-PLT-18** El repo es **público** (Q-042): nada sensible entra nunca al repo, en ningún commit. Los workflows corren sin secretos, con `GITHUB_TOKEN` de solo lectura por defecto (permisos extra solo por job y justificados) y **nunca** usan `pull_request_target`; los PR de forks corren sin secretos. Antes de cambiar la visibilidad a público, gitleaks sobre **todo el historial** da 0 hallazgos y se resuelve Q-054.
- **RN-PLT-19** La API tiene un mecanismo de throttling de DRF con caché en Redis que responde `429` con `Retry-After`; en 00 solo hay un límite global por defecto, generoso, para anónimos (valor en design); los límites concretos de login, webhooks y API keys los fijan 01, 07 y 11 (Q-038).
- **RN-PLT-20** CI rechaza `FloatField` en modelos y `float(` en `apps/**/{domain,services,selectors,api}/` (fuera de `providers/`), salvo entradas de una allowlist explícita y comentada (C-02, Q-047).

## 7. Requisitos funcionales
- **RF-PLT-01** Crear la estructura de carpetas de `backend/README.md`, `frontend/README.md` y `infra/README.md` (sin apps de negocio), `scripts/` en la raíz, `.gitattributes` y `infra/scripts/README.md`. (RN-PLT-01, RN-PLT-08)
- **RF-PLT-02** `docker compose` con servicios `db`, `redis`, `backend`, `worker`, `beat`, `frontend`; healthcheck por servicio, arranque ordenado por salud, volúmenes nombrados, una sola réplica de `beat`, `migrate` fuera del entrypoint de `worker`/`beat`, y un comando documentado para recrear la BD. (RN-PLT-01)
- **RF-PLT-03** Settings `base`/`dev`/`test`/`prod` con `pydantic-settings`, `USE_TZ=True`, `TIME_ZONE="America/Argentina/Buenos_Aires"`, `LANGUAGE_CODE="es-ar"` (Q-040, Q-046). (RN-PLT-02)
- **RF-PLT-04** `env.example` (variables de spikes separadas, en `spikes/env.example`) + test de paridad entre las variables que leen los settings y la parte de plataforma del archivo. (RN-PLT-03, RN-PLT-04)
- **RF-PLT-05** Logger `structlog` único configurado para Django, DRF, Celery y librerías; middleware de request y hooks de tarea Celery que agregan los campos de RN-PLT-05 y la redacción de RN-PLT-06. (RN-PLT-05..07)
- **RF-PLT-06** BFF en `frontend/src/app/api/` que reenvía al backend y genera/propaga `X-Request-ID`. (RN-PLT-07, RN-PLT-16)
- **RF-PLT-07** `GET /healthz` y `GET /readyz` en backend y un health del frontend/BFF; smoke del paso 9 con `docker compose up --wait` + `/readyz` = 200. (RN-PLT-17)
- **RF-PLT-08** `scripts/check_file_size.py` con exclusiones explícitas, invocable desde pre-commit y CI. (RN-PLT-08)
- **RF-PLT-09** Tests de arquitectura en `backend/tests/architecture/` para C-01 y C-09, con módulos sintéticos de prueba que demuestran que el test detecta violaciones. (RN-PLT-09)
- **RF-PLT-10** Chequeo de migraciones: `makemigrations --check --dry-run`; aplicar/revertir/reaplicar todas las apps en BD descartable; rechazar operaciones irreversibles, mezcla de `RunPython` con operaciones de esquema y nombres `auto_`. (RN-PLT-10)
- **RF-PLT-11** Workflow de GitHub Actions en PR y push a `main` con los pasos 1–9, cada uno como check requerido, sin secretos, con `GITHUB_TOKEN` de solo lectura por defecto y sin `pull_request_target`; más el check `zona-roja` y un chequeo de la configuración de los workflows. (RN-PLT-11, RN-PLT-12, RN-PLT-18)
- **RF-PLT-12** Configuración de pre-commit: `ruff`, `eslint`/`prettier`, tamaño de archivo, `gitleaks`, fin de línea LF. (RN-PLT-08, RN-PLT-13)
- **RF-PLT-13** Configuración del repo público: ruleset sobre `main` (RN-PLT-12), merge solo squash, secret scanning + push protection, aprobación del dueño para workflows de colaboradores externos nuevos; script que consulta la API de GitHub y verifica esa configuración; procedimiento previo al cambio de visibilidad (gitleaks sobre todo el historial + Q-054). (RN-PLT-12, RN-PLT-13, RN-PLT-18)
- **RF-PLT-14** Generación de `openapi.yaml` (`drf-spectacular`, por comando) y de `frontend/src/types/` (`openapi-typescript`), con chequeo de diff en CI; manejador de errores de DRF con sobre `problem+json`. (RN-PLT-15)
- **RF-PLT-15** Frontend base: `design-tokens.ts`, tema MUI v9 + Tailwind (`preflight: false`, prefijo `tw-`), `PageSkeleton`, `EmptyState`, aviso de error con "Reintentar", `query-client.ts`, `api-client.ts` tipado y esqueleto del layout `(dashboard)` (Q-045). (RN-PLT-16)
- **RF-PLT-16** Completar "Comandos de desarrollo" en `AGENTS.md` (levantar, resetear BD, tests, lint, regenerar contrato). (RN-PLT-01)
- **RF-PLT-17** Throttling de DRF con caché en Redis, respuesta `429` + `Retry-After` y un límite global por defecto para anónimos. (RN-PLT-19)
- **RF-PLT-18** Chequeo de CI contra `float` en dinero con allowlist explícita y comentada. (RN-PLT-20)
- **RF-PLT-19** Helper mínimo de feature flags por variable de entorno en `apps/common`, apagado por defecto (C-17, Q-052).

## 8. Requisitos no funcionales
- **RNF-PLT-01** Seguridad de imágenes: multi-stage, usuario no root, sin dependencias de dev, sin `.env` ni `.git` dentro (`.dockerignore`).
- **RNF-PLT-02** Settings `prod` pasan `manage.py check --deploy` sin advertencias; `DEBUG=True` en `prod` impide arrancar.
- **RNF-PLT-03** Observabilidad: el log de cada request incluye `duration_ms` y status; el de cada tarea, duración y resultado.
- **RNF-PLT-04** Pre-commit solo corre chequeos rápidos (sin tests completos ni migraciones, `08 §3.1`).
- **RNF-PLT-05** Portabilidad: funciona en Windows 11 + Docker Desktop (engine Linux) y en runners Linux de GitHub Actions; LF forzado vía `.gitattributes`; hot-reload operativo con bind mounts de Windows.
- **RNF-PLT-06** CI no requiere credenciales de proveedores ni red externa para tests.
- **RNF-PLT-07** Reproducibilidad: dos builds del mismo commit instalan las mismas versiones.
- **RNF-PLT-08** Cobertura (Q-032): backend **≥ 85 %** de líneas y ramas; frontend **≥ 70 %** en `lib/`, `hooks/` y `modules/` (excluye `app/` y tipos generados). Bajar un umbral exige fila en el Historial de esta spec.
- **RNF-PLT-09** Type-check (Q-033): `mypy` `strict` en `apps/*/domain/` y `apps/common/`, `check_untyped_defs` en el resto; `tsc` con `strict: true`.

## 9. Modelo conceptual de datos
No aplica: 00 no crea tablas de negocio ni modelos propios (Q-044, Q-053). Las únicas migraciones que maneja son
las de apps sintéticas de test usadas para probar el chequeo de C-17.

## 10. Estados y transiciones
No aplica.

## 11. Contratos
- `GET /healthz` → `200` con cuerpo mínimo: estado y SHA corto de la versión. Sin auth.
- `GET /readyz` → `200` si BD y Redis responden; `503` si alguno falla, sin detalle interno. Sin auth.
- Esquema OpenAPI: archivo `specs/_contracts/openapi.yaml` (fuente de verdad), generado por comando con `drf-spectacular`; si además se sirve por HTTP, en qué entornos: Q-056 (recomendado: solo `dev`).
- API bajo `/api/` sin versión en la URL; versión en `info.version` del OpenAPI (revisar `/api/v1/` antes de SPEC-11).
- Errores: `application/problem+json` (RFC 9457) con `type`, `title`, `status`, `code` estable y `request_id`; nunca trazas, hosts ni secretos. Un texto del sobre que UTF-8 no puede escribir (un sustituto suelto, U+D800 a U+DFFF, que el JSON del pedido trae escapado y el error repite) sale con U+FFFD en lugar de cada uno de esos caracteres: el error conserva su estado y nunca sale `500` (Q-066).
- Header `X-Request-ID` (UUIDv4) en request y response. `429` con `Retry-After` al exceder el throttle.
- Pipeline: nombres de jobs estables (son los checks requeridos de RN-PLT-12), incluido `zona-roja`.

## 12. Casos límite y excepciones
- Archivos con CRLF (editados en Windows) en scripts o entrypoints → fallan en contenedores Linux; `.gitattributes` y pre-commit lo impiden.
- Bind mounts de Windows no propagan eventos de archivo → hot-reload por polling (riesgo §15).
- Ruta del repo con caracteres no ASCII (`Programación-2026`) → los scripts no deben asumir ASCII en paths.
- Redis o PostgreSQL caídos al arrancar → backend vivo (`/healthz` 200) pero no listo (`/readyz` 503); el worker reintenta conexión con backoff, logueando cada intento, sin crashear en bucle silencioso; si no se recupera queda `unhealthy`.
- `X-Request-ID` entrante enorme, con saltos de línea o que no es UUID → se descarta y se genera uno nuevo.
- Placeholders `<ver .env: NOMBRE>` en docs → no son secretos; el escáner no debe marcarlos (allowlist acotada).
- Tipos generados desde OpenAPI superan 400 líneas → excluidos de `check_file_size`.
- `context/legacy-source/` tiene `.py` de más de 400 líneas y con `print` → excluido de los chequeos de código según Q-055 (recomendado).
- Dos PR que cambian el contrato a la vez → conflicto en `openapi.yaml`; se resuelve regenerando, nunca editando a mano.
- Dos PR que agregan migraciones a la misma app → dos hojas; CI falla y se resuelve rebaseando/renumerando.
- `worker` y `beat` arrancan a la vez que `backend` → ninguno corre `migrate` en su entrypoint (evita la carrera).
- La URL de webhook por integración (Q-015) contiene un ID no adivinable → el log de acceso registra la plantilla de ruta, no el path crudo.
- No hay apps con `services/` ni `providers/` todavía → los tests de arquitectura se prueban contra módulos sintéticos.
- Repo público: un tercero comenta "aprobado" en un PR de zona roja → el check lo ignora (sin permiso de escritura); un push después del veredicto → el veredicto ya no cita el último SHA y el check vuelve a fallar.
- Un PR de fork → CI corre sin secretos y sin permisos de escritura; el primer aporte de un externo espera la aprobación del dueño para correr.
- GitHub Actions caído → no se puede mergear (aceptado: sin bypass). PyPI/npm/Docker Hub caídos o con límite de descargas → el job falla y se reintenta.
- La API de GitHub falla o cambia su respuesta → el script de verificación de protección termina en error, nunca en éxito.
- Healthchecks de Compose cada pocos segundos → no deben tapar los logs útiles (nivel de esas líneas en design).
- Fechas: BD en UTC, logs en ISO-8601 UTC, runners en UTC; un test que dependa de la hora usa reloj fijo.

## 13. Criterios de aceptación
- **AC-PLT-01** (RN-PLT-01) **Dado** un clon limpio con `.env` copiado de `env.example` **cuando** se ejecuta el comando documentado de arranque **entonces** los seis servicios quedan `healthy` y `GET /healthz` responde 200.
- **AC-PLT-02** (RN-PLT-17) **Dado** el stack levantado **cuando** se consulta `/readyz` **entonces** responde 200; **y** con Redis detenido responde 503 sin hosts, versiones ni trazas en el cuerpo, mientras `/healthz` sigue en 200 con estado y SHA corto.
- **AC-PLT-03** (RN-PLT-02) **Dado** settings `prod` sin una variable obligatoria **cuando** arranca el proceso **entonces** falla con un error que nombra la variable y no contiene el valor de ninguna otra variable.
- **AC-PLT-04** (RNF-PLT-02) **Dado** settings `prod` válidos **cuando** corre `check --deploy` **entonces** no hay advertencias; **y** con `DEBUG=True` el arranque falla.
- **AC-PLT-05** (RN-PLT-03) **Dado** que los settings leen una variable que no figura en la parte de plataforma de `env.example` **cuando** corre el test de paridad **entonces** falla nombrando la variable.
- **AC-PLT-06** (RN-PLT-04) **Dado** el código de `config/` y `apps/` **cuando** corre el test de configuración **entonces** ninguna lectura de entorno corresponde a credenciales de proveedores ni a variables de la sección de spikes (lista de patrones en design).
- **AC-PLT-07** (RN-PLT-05) **Dado** una request al backend **cuando** se captura stdout **entonces** hay una línea JSON válida con todos los campos obligatorios (`timestamp` ISO-8601 UTC) y `duration_ms`, y el `request_id` es igual al header `X-Request-ID` de la respuesta.
- **AC-PLT-08** (RN-PLT-06) **Dado** una request con `Authorization: Bearer <valor>`, `Cookie` y query string a una ruta con parámetro de path **cuando** se captura stdout **entonces** ninguno de esos valores aparece en ningún log, y el log de acceso muestra la plantilla de ruta y no el path crudo.
- **AC-PLT-09** (RN-PLT-07) **Dado** un `X-Request-ID` UUIDv4 válido **cuando** llega al backend **entonces** se conserva en log y respuesta; **y** uno inválido (no UUID o con salto de línea) se reemplaza por un UUIDv4 nuevo.
- **AC-PLT-10** (RN-PLT-07) **Dado** una request del navegador al BFF sin `X-Request-ID` **cuando** el BFF la reenvía **entonces** el backend loguea el mismo `request_id` que el BFF generó y devolvió.
- **AC-PLT-11** (RN-PLT-05, RN-PLT-07) **Dado** una request que encola una tarea de diagnóstico (en qué entornos existe: Q-056) **cuando** el worker la ejecuta **entonces** el log de la tarea es JSON e incluye `task_id` y el `request_id` de la request de origen.
- **AC-PLT-12** (RN-PLT-05) **Dado** un `print(...)` en código de `backend/apps/` **cuando** corre el lint **entonces** falla (`ruff`, regla `T20`).
- **AC-PLT-13** (RN-PLT-08) **Dado** un `.py`/`.ts`/`.tsx`/`.jsx` de 401 líneas, incluido un archivo de tests **cuando** corre `scripts/check_file_size.py` en pre-commit o CI **entonces** falla nombrando el archivo; **y** uno de exactamente 400 líneas, una migración o un archivo generado excluido (`frontend/src/types/…`) no lo hacen fallar.
- **AC-PLT-14** (RN-PLT-09) **Dado** un módulo sintético en `apps/charges/services/` que importa `apps.integrations.providers.mercadopago` **cuando** corre el test de arquitectura **entonces** falla; **y** el mismo import dentro de `providers/mercadopago/` no falla.
- **AC-PLT-15** (RN-PLT-09) **Dado** un módulo sintético en `services/` que usa `Model.objects` **cuando** corre el test de arquitectura **entonces** falla.
- **AC-PLT-16** (RN-PLT-10) **Dado** un cambio de modelo sin migración **cuando** corre el paso 8 **entonces** falla por `makemigrations --check`.
- **AC-PLT-17** (RN-PLT-10) **Dado** una migración con `RunPython` sin `reverse_code` (o `RunSQL` sin `reverse_sql`) **cuando** corre el chequeo **entonces** falla; **y** una migración reversible pasa aplicar → revertir → reaplicar en BD descartable.
- **AC-PLT-18** (RN-PLT-10) **Dado** una migración llamada `NNNN_auto_<fecha>` o que mezcla `RunPython` con operaciones de esquema **cuando** corre el chequeo **entonces** falla.
- **AC-PLT-19** (RN-PLT-13) **Dado** un secreto de prueba con formato de token en el diff **cuando** corren pre-commit y el paso 3 de CI **entonces** ambos fallan; **y** un placeholder `<ver .env: MP_ACCESS_TOKEN>` no falla.
- **AC-PLT-20** (RN-PLT-11) **Dado** un PR con un error de lint **cuando** corre el pipeline **entonces** el paso 1 falla y el build (paso 9) no se ejecuta.
- **AC-PLT-21** (RN-PLT-11, RNF-PLT-09) **Dado** un error de tipos en backend o frontend **cuando** corre el paso 4 **entonces** falla (`mypy` con `django-stubs`/`djangorestframework-stubs` en backend; `tsc --noEmit` con `strict` en frontend); **y** una función sin anotar en `apps/common/` o en un `domain/` también hace fallar `mypy` (modo `strict`).
- **AC-PLT-22** (RN-PLT-11, RNF-PLT-08) **Dado** una cobertura de backend menor a 85 % (líneas o ramas) o de frontend menor a 70 % en `lib/`, `hooks/` y `modules/` **cuando** corre el paso 7 **entonces** falla.
- **AC-PLT-23** (RN-PLT-15) **Dado** un cambio en la API sin regenerar `openapi.yaml`, o tipos del frontend desactualizados respecto de él **cuando** corre CI **entonces** falla mostrando el diff.
- **AC-PLT-24** (RN-PLT-12, RN-PLT-13, RN-PLT-18) **Dado** el repo público en GitHub **cuando** corre el script de verificación de protección **entonces** confirma: ruleset activo sobre `main` con PR obligatorio y 0 aprobaciones, checks requeridos = jobs del pipeline + `zona-roja`, solo squash, sin force-push ni borrado, sin actores con bypass, secret scanning y push protection activos; **y** si algo difiere, falla nombrando la diferencia; **y** un PR con un check rojo figura como no mergeable.
- **AC-PLT-25** (RN-PLT-14, RNF-PLT-01) **Dado** el paso 9 **cuando** construye las imágenes **entonces** instalan desde lockfile congelado (`uv.lock`, `pnpm-lock.yaml`), quedan etiquetadas con el SHA del commit y el proceso principal no corre como root.
- **AC-PLT-26** (RN-PLT-14) **Dado** una dependencia fijada con una vulnerabilidad conocida de severidad alta o crítica y sin excepción vigente **cuando** corre la auditoría (`pip-audit` / `pnpm audit`) **entonces** falla; **y** con una excepción vencida también falla.
- **AC-PLT-27** (RNF-PLT-05) **Dado** un `.sh` o `Dockerfile` con fin de línea CRLF **cuando** corre pre-commit **entonces** falla o lo normaliza a LF.
- **AC-PLT-28** (RN-PLT-16) **Dado** la ruta `(dashboard)` **cuando** se renderiza en test de componente **entonces** muestra barra superior con el lugar del selector empresa/sucursal y navegación a Inicio y Configuración; Inicio muestra `EmptyState` (nunca vacío), y un error de carga muestra un aviso con "Reintentar".
- **AC-PLT-29** (RN-PLT-16) **Dado** el build del frontend **cuando** se inspecciona el bundle del cliente **entonces** no contiene la URL interna del backend ni variables no `NEXT_PUBLIC_`.
- **AC-PLT-30** (RN-PLT-19) **Dado** el throttle global por defecto para anónimos **cuando** un cliente lo excede **entonces** el backend responde `429` con header `Retry-After` y sobre `problem+json`.
- **AC-PLT-31** (RN-PLT-20) **Dado** un `FloatField` en un modelo o `float(` en `apps/**/{domain,services,selectors,api}/` fuera de la allowlist **cuando** corre CI **entonces** falla; **y** el mismo `float(` dentro de `providers/` o en una entrada de la allowlist no falla.
- **AC-PLT-32** (RN-PLT-12) **Dado** un PR con label `zona-roja` o que toca rutas de zona roja **cuando** corre el check `zona-roja` **entonces** falla salvo que tenga el label y un veredicto "aprobado" publicado por una cuenta con permiso de escritura que cite el SHA del último commit; un veredicto de una cuenta sin permiso de escritura, o sobre un SHA anterior, no lo satisface.
- **AC-PLT-33** (RN-PLT-18) **Dado** un workflow en `.github/workflows/` que usa `pull_request_target` o que deja al `GITHUB_TOKEN` con permisos de escritura por defecto **cuando** corre el chequeo de configuración de workflows **entonces** falla nombrando el archivo.
- **AC-PLT-34** (RN-PLT-15) **Dado** un error no controlado en una vista de DRF **cuando** responde el backend **entonces** el cuerpo es `application/problem+json` con `code` y `request_id`, sin traza, hosts ni secretos.
- **AC-PLT-35** (RN-PLT-15) **Dado** un pedido cuyo JSON trae un sustituto suelto (U+D800 a U+DFFF) en el nombre de un campo o en un valor que el mensaje de error repite **cuando** la API lo rechaza **entonces** responde ese error con su estado (no `500`) en `application/problem+json`, con U+FFFD en lugar de cada sustituto suelto en `detail` y en `errors[]`, y el resto del texto sin cambios.

## 14. Interfaz de usuario
Solo el **esqueleto** del shell de `07 §5`: layout `(dashboard)` con barra superior (lugar del selector
empresa/sucursal, deshabilitado y sin datos hasta 02), menú de usuario vacío (01), navegación a **Inicio** y
**Configuración**. Inicio: `EmptyState` con texto neutro. Configuración: secciones de `07 §5.3` deshabilitadas con
el módulo que las implementa. Estados: carga = `PageSkeleton`; vacío = `EmptyState`; error = aviso con "Reintentar"
(`07 §2`); sin permiso = no aplica hasta 01/02 (Q-045).

## 15. Riesgos y supuestos
- Decisión: el repo es **público** (Q-042) para tener protección de `main` sin costo. Riesgo: cualquier secreto o dato personal que entre en un commit queda expuesto para siempre (forks, caché, bots). Mitigación: gitleaks bloqueante en pre-commit y CI, secret scanning + push protection de GitHub, pasada sobre todo el historial antes de publicar, y Q-054 resuelta antes del cambio de visibilidad.
- Riesgo: con 0 aprobaciones y un solo humano, el control de C-15 descansa en los checks requeridos y en el check `zona-roja`; nada técnico impide que alguien con la cuenta del dueño mergee (Q-057).
- Riesgo: workflows mal configurados en un repo público (p. ej. `pull_request_target` o permisos de escritura) permitirían que un PR externo ejecute código con privilegios. Mitigación: RN-PLT-18 y AC-PLT-33.
- Riesgo: hot-reload lento o inexistente con bind mounts en Windows. Mitigación: polling en dev; documentarlo.
- Riesgo: el chequeo de migraciones da falsa confianza (una migración reversible puede perder datos al revertir). Mitigación: expand/contract (`08 §7`) en revisión.
- Riesgo: el pipeline se vuelve lento. Mitigación: fail-fast, caché de dependencias, pre-commit solo con lo rápido.
- Riesgo: si se corre `migrate` con el usuario por defecto de Django antes de 01, cambiar `AUTH_USER_MODEL` exige recrear la BD (Q-053). Supuesto: hasta 01 toda BD es descartable.

## 16. Preguntas abiertas
Detalle en `specs/00-platform/clarifications.md` §G. **Bloqueantes para *Clarified*: ninguna** (Q-042 decidida por
el usuario el 2026-10-31: repo público; Q-029..Q-053 decididas con su recomendación). *Designed* exige que el
architect escriba **ADR-0005** con la decisión de Q-035.

*Designed* (0.3.0): `design.md` + `ADR-0005` (Propuesto) escritos. Cerradas en `/design`: Q-055 y Q-056 (default
recomendado), Q-057 (decidida por el usuario: el agente mergea solo con certeza total).

Abiertas que no bloquean *Designed*:
- **Q-048** (parte del usuario): permitir a los agentes leer `.env.example` o renombrarlo — bloquea solo la tarea de RF-PLT-04. **Cerrada (2026-11-05):** el dueño decidió renombrarlo a `env.example` (1.0.10).
- **Q-054** (decide el usuario): qué del contenido ya commiteado puede quedar público — **bloquea el cambio de visibilidad** (tarea de RF-PLT-13).
- **Q-058**: rutas del propio gate de CI como zona roja (recomendado: sí; aplicado provisoriamente en design).
- **Q-059** (decide el usuario): actualizar versiones de Q-029 ya superadas — conviene responderla antes de *Approved*.
- **Q-060**: prerrequisitos del host para pre-commit (recomendado: Node 24 + pnpm en el host).

## 17. Trazabilidad
Se completa al generar `tasks.md`.

## 18. Historial de cambios
| Versión | Fecha | Cambio | Motivo |
|---|---|---|---|
| 0.1.0 | 2026-10-31 | Borrador inicial (reemplaza el placeholder) | `/spec 00-platform` |
| 0.2.0 | 2026-10-31 | Estado → *Clarified*. Repo público: RN-PLT-12/13 reescritas, nueva RN-PLT-18, RF-PLT-11/13 ampliados, AC-PLT-24 ampliado, nuevos AC-PLT-32/33. RN/RF/AC con los valores decididos de Q-029..Q-053 (UUIDv4, 400 líneas con tests incluidos, uv/pnpm, structlog, pydantic-settings, mypy, cobertura 85/70, `problem+json`). Throttling y chequeo de C-02 pasan de "sujeto a" a RN-PLT-19/20 con AC-PLT-30/31 definitivos; nuevo RF-PLT-19 (feature flags, Q-052), RNF-PLT-08/09, AC-PLT-34. Matriz de permisos y casos límite completados (`clarifications.md §H–§I`). §15 sin el supuesto de repo privado. Nuevas Q-054..Q-057, ninguna bloquea *Clarified* | `/clarify 00-platform`: el usuario decidió Q-042 (repo público) y aceptó las recomendaciones de Q-012, Q-013, Q-027 y Q-029..Q-053 |
| 0.3.0 | 2026-10-31 | Estado → *Designed*. `design.md` (cobertura RN/RF/RNF sin huecos, Compose, pipeline, pre-commit, gobierno del repo, dependencias con versión exacta verificada) y `ADR-0005` (Propuesto). §4 y §16 actualizados: Q-055/Q-056 cerradas con su recomendación, Q-057 decidida por el usuario (el agente mergea solo con certeza total; si no, el dueño). Nuevas Q-058..Q-060 (no bloquean). Sin cambios en RN/RF/AC | `/design 00-platform`; decisión del usuario sobre Q-057 |
| 1.0.0 | 2026-10-31 | Estado → **Approved** por el dueño. Decididas Q-058 (las rutas del gate de CI son zona roja: reviewer obligatorio), Q-059 (Celery 5.6.3 + redis-py 6.4.0; MUI v9; Tailwind 3.4, DRF 3.16, Node 24 sin cambios) y Q-060 (default). Las versiones exactas de MUI v9 y su ecosistema se fijan y verifican en la primera tarea de frontend | Gate humano *Approved* (2026-10-31) |
| 1.0.1 | 2026-10-31 | RF-PLT-15: "tema MUI v7" → "tema MUI v9" | Alinear con Q-059 (decidida al aprobar); sin cambio de comportamiento |
| 1.0.2 | 2026-11-01 | Revisión de Q-059: DRF 3.16.1 → 3.18.2 (stubs de DRF/Django siguen en 3.16.9/5.2.9; `design.md §8`). Sin cambios en RN/RF/AC | Decisión del dueño (2026-11-01) por 3 advisories altas de DRF 3.16.1 detectadas por el auditor de dependencias |
| 1.0.3 | 2026-11-02 | Ajuste de diseño en `design.md §3.2.3` (redacción de logs, T-PLT-14): la redacción corre después de `format_exc_info`; claves agregadas (`location`, `proxy-authorization`, `auth`, `private_key`, `session`, `jwt`); reglas de texto (URL con credenciales, query, `clave[:=]valor`, Bearer/Basic); corte a 8 KB y regex de tiempo lineal; `captureWarnings`; `django.db.backends` en INFO; línea fija ante un error de render. Sin cambios en RN/RF/AC | Revisión de T-PLT-14 (B-1 ReDoS, B-2 diseño desalineado, N-1/N-2/N-3) y pendientes de las revisiones de T-PLT-12/13 |
| 1.0.4 | 2026-11-02 | Ajuste de diseño en `design.md §3.6` (pre-commit y gitleaks, T-PLT-04): regla propia `mercadopago-access-token` en `.gitleaks.toml` (`APP_USR-`/`TEST-`, además de `useDefault = true`) y repos de pre-commit fijados por SHA del commit en vez de tag. Sin cambios en RN/RF/AC | Revisión de T-PLT-04: las reglas por defecto de gitleaks no detectaban los tokens de Mercado Pago (hueco de C-06); el pin por SHA sigue el criterio de RN-PLT-14 |
| 1.0.5 | 2026-11-02 | Ajuste de diseño en `design.md §3.5`, `§3.6` y `§3.7.2` (escaneo de secretos, T-PLT-04): el job `secrets` usa `--ignore-gitleaks-allow` y `--log-opts="--diff-merges=first-parent --text <rango>"` y falla con un `.gitleaksignore` trackeado (cualquier caja) o con archivos trackeados en las rutas que la allowlist por defecto nunca escanea (sus 21 entradas de directorios o rutas, sincronizadas por test con la imagen; salvo `.gitleaks.toml`, ruta roja, y `frontend/pnpm-lock.yaml`, que se escanea aparte por `gitleaks stdin`; las de extensiones son riesgo aceptado); el hook, `--ignore-gitleaks-allow`; la allowlist de placeholders queda anclada (`^…$`); `**/.gitleaksignore` pasa a ruta de zona roja; el gate real es CI (el hook se saltea con `--no-verify` y con `-diff`). Nueva **Q-062** (decidida por defecto, opción b): se acepta la allowlist global de rutas que trae `useDefault`. **RN-PLT-13 se interpreta como "allowlist propia acotada a placeholders"**: las exclusiones por ruta de las reglas por defecto de gitleaks no cuentan como allowlist del repo. Sin cambios en RN/RF/AC | Revisión de `3d50418` (T-PLT-04): 5 evasiones del job `secrets` reproducidas con gitleaks v8.30.1 (B-1 a B-5) y la allowlist heredada (B-6) |
| 1.0.6 | 2026-11-02 | ADR-0005 (contrato OpenAPI): estado Propuesto → **Aceptado**; se actualiza la mención del encabezado de `design.md`. Las menciones de "Propuesto" en entradas anteriores del historial (0.3.0, *Handoff* de `design.md`) quedan como registro. Sin cambios en RN/RF/AC | Aceptado por el dueño del proyecto (2026-11-02), transmitido por el coordinador |
| 1.0.7 | 2026-11-01 | design §3.3.3 ajustado tras revisión de T-PLT-33/34 (validación sobre URL resuelta, barra final, content-length solo dígitos, 411 sin longitud, request id en minúsculas, AbortSignal); Q-061 decidida por defecto | Trazabilidad de cambios sobre artefactos aprobados (AGENTS.md); sin cambios en RN/RF/AC |
| 1.0.8 | 2026-11-05 | Ajuste de diseño en `design.md §3.4.1` (T-PLT-26): `beat` sin `tmpfs` (el schedule va al filesystem propio del contenedor, fuera del código montado; `dbm.gnu` escribe por mmap y en un tmpfs no actualiza el mtime que lee `beat_alive`), `--max-interval 60` en el comando de `beat` y `pg_isready -h 127.0.0.1` en el healthcheck de `db` (como el job `tests` de CI). Sin cambios en RN/RF/AC | Verificación de T-PLT-26 en el stack real (beat `unhealthy` a los ~5 min con tmpfs); opción A decidida por el planner |
| 1.0.9 | 2026-11-06 | Q-057 ampliada por el dueño: Claude se encarga del CI y de GitHub y el agente etiqueta. Lectura propuesta por Claude, pendiente de que el dueño la corrija o confirme: hasta T-PLT-40 "pipeline completo" son todos los checks de todos los workflows que corren en ese commit (`design.md §3.7.4`). Sin cambios en RN/RF/AC | `AGENTS.md` y `tasks.md` decían que mergeaba el dueño hasta T-PLT-40, en contra del pedido del dueño del 2026-11-02 |
| 1.0.10 | 2026-11-06 | Q-048 decidida por el dueño: el archivo de ejemplo de entorno se renombra a `env.example` (raíz) y el de spikes a `spikes/env.example`, sin punto inicial, para que los agentes lo lean sin cambiar `.claude/settings.json`. Se reemplaza el nombre en §3, RN-PLT-03, RN-PLT-04 (que además nombra la opción ya elegida en design: archivo aparte), RF-PLT-04, AC-PLT-01, AC-PLT-05 y §16; `design.md §3.2.2` y `tasks.md` (T-PLT-39) alineados. Sin cambio de comportamiento ni de RN/RF/AC | Decisión del dueño sobre Q-048 (2026-11-05), aplicada en T-PLT-39 |
| 1.0.11 | 2026-11-06 | Ajuste de diseño en `design.md §3.3.3`, `§3.4.1` y `§3.4.2` (T-PLT-36): el chequeo de bundle también escanea lo prerenderizado de `.next/server/app/**` (`.html`, `.rsc`, `.body`, `.meta`) y el hostname del centinela, y el `builder` exige la línea `client bundle clean`; el `pnpm install` de la imagen y del servicio `frontend` usa `--ignore-scripts --ignore-pnpmfile`, como CI; el `runtime` no copia `public/` mientras no exista. Sin cambios en RN/RF/AC | Revisión de T-PLT-36 (SHA `a1eeffa`): el centinela pasaba el chequeo en un route handler `force-static` (`.body`), con `new URL(x).host` y con `encodeURIComponent`, reproducido con build real; enmienda autorizada por el coordinador |
| 1.0.12 | 2026-11-06 | Trazabilidad, sin cambios en RN/RF/AC: `design.md §3.3.3` deja anotado que el chequeo de bundle no escanea `.next/server/pages/**` (qué genera ahí un build real y por qué hoy no agrega superficie); §16 y `clarifications.md` (Q-048) citaban la versión 1.0.9 y es 1.0.10. | Reconciliación de `00-platform` (`context/worklog/2026-11-06-reconcile-00.md`) |
| 1.0.13 | 2026-11-06 | Ajuste de diseño en `design.md §3.7.3` (T-PLT-07): el workflow `zona-roja` suma el tipo `edited`, para que cambiar la base de un PR re-ejecute el check. D-09 y §11.2 dejan de afirmar que el PR no puede modificar el check: el script y la lista se leen de la base, y el workflow no queda protegido. Decisiones del dueño: Q-063 (a), esos PR los mergea él; Q-064, re-ejecutar `zona-roja` tras un veredicto no es re-run manual; y confirma que hasta T-PLT-40 "pipeline completo" son todos los checks de todos los workflows del commit. Sin cambios en RN/RF/AC | Revisión de T-PLT-07: retargetear un PR dejaba vigente un verde obtenido contra otra base |
| 1.0.14 | 2026-11-06 | Ajuste de diseño en `design.md §3.4.2`, `§3.5` y `§8` (T-PLT-37): el override de CI anula `build`, `volumes` y los `ports` de `db` con `!reset`, no usa `--reload`, fija `APP_VERSION` con `GIT_SHA` y se invoca con `--env-file env.example`; el job `build` etiqueta `github.sha` (en un PR, el merge commit), solo `vX.Y.Z` agrega la versión, verifica el label `revision` y `config --images`, y corre BuildKit fijado por digest. Sin cambios en RN/RF/AC | Trazabilidad de lo implementado en T-PLT-37; el mecanismo de `!reset` y la interpolación de Compose se verificaron con `docker compose config` |
| 1.0.15 | 2026-11-06 | Q-065 decidida por el dueño: el BFF envía siempre `X-Forwarded-Proto: https` al backend, con valor constante y fuera de la allowlist (lo que mande el navegador no se reenvía); requisito: el puerto del backend no queda expuesto a internet. `design.md §3.2.2` y `§7` alineados. Sin cambios en RN/RF/AC: es el modo en que RF-PLT-06 reenvía con settings de prod. Numeración: 1.0.13 y 1.0.14 quedan para #48 y #50, se reordena al mergear | Defecto de T-PLT-42: con `config.settings.prod`, todo `/api/*` devolvía al navegador un 301 sin destino |
| 1.0.16 | 2026-11-06 | Ajuste de diseño en `design.md §3.1`, `§3.3.3` y `§3.5` (T-PLT-38; versión provisional hasta el merge): el smoke agrega el paso de AC-PLT-29 E2E, que faltaba en §3.5 (páginas tomadas del manifiesto de rutas de la imagen; valor, hostname y nombre de `BACKEND_INTERNAL_URL` en lo que recibe el navegador; hoy ninguna página es dinámica), y fija proyecto Compose propio, cuerpos exactos, sin seguir redirects y volcado de estado antes del `down -v`. Sin cambios en RN/RF/AC | Reconciliación de T-PLT-38: AC-PLT-29 citaba "(E2E)" sin paso ni test |
| 1.0.17 | 2026-11-06 | Trazabilidad, sin cambios en RN/RF/AC (versión provisional hasta el merge): `design.md §3.3.3` remite a §3.2.2 por `X-Forwarded-Proto` y, con §7, nombra que el HSTS de Django no llega al navegador en `/api/*`, consecuencia ya registrada en Q-065. `clarifications.md` saca Q-063, Q-064 y Q-065, cerradas, de la lista de abiertas | Reconciliación de `00-platform` (`context/worklog/2026-11-06-reconcile-00b.md`) |
| 1.0.18 | 2026-11-06 | Ajuste de diseño en `design.md §3.6` (T-PLT-29): los hooks de eslint y prettier llaman a `pnpm exec` desde `frontend/` en vez de `pnpm --dir frontend exec`, con exit 2 en Windows si un argumento trae `"` o `%`; `check-yaml` pasa a dos instancias, y `--unsafe` queda solo para `frontend/pnpm-lock.yaml` e `infra/docker-compose.ci.yml`. Sin cambios en RN/RF/AC. Número provisional: se ajusta al mergear | Con corepack, `pnpm --dir frontend` desde la raíz (sin `package.json`) arranca la versión por defecto de corepack y pnpm 12 la rechaza con `ERR_PNPM_BAD_PM_VERSION`: el hook no habría corrido en el host que pide Q-060. `check-yaml` rechazaba esos dos archivos y `pre-commit run --all-files` no daba verde |
| 1.0.19 | 2026-11-06 | Ajuste de diseño en `design.md §3.7.1`, `§3.7.3`, `§3.7.4` y `§11.2` (T-PLT-40; versión provisional hasta el merge): `integration_id` 15368 y su límite (filtra por app, no por workflow; la regla `workflows` no existe en una cuenta personal); tras un veredicto se re-ejecutan todas las corridas de `zona-roja` del head; el verificador lee también `/rulesets/{id}` y `/labels`, y un campo ausente es exit 2. Sin cambios en RN/RF/AC | Implementación de T-PLT-40: nombres y app leídos de runs reales, reglas leídas de la documentación y del esquema REST de GitHub |
| 1.0.20 | 2026-11-06 | Ajuste de diseño en `design.md §10.2` (T-PLT-41): los comandos de pnpm de la tabla se corren desde `frontend/` (`cd frontend; pnpm <comando>; cd ..`), no con `pnpm --dir frontend`; lo mismo en `§3.6`. Ampliación decidida por la sesión principal, no por el dueño: `§10.2` queda igual a `AGENTS.md` (`DC` con `--env-file .env`, `DJANGO_SETTINGS_MODULE` y `stop` de worker en los tests, `mypy` con `DC run` y `scripts/` montado, `openapi:types` en contenedor, `createdb`/`dropdb` del round trip y fila de smoke). Sin cambios en RN/RF/AC. Número provisional: 1.0.19 queda para #55, se ajusta al mergear. Q-063 ampliada por el dueño: todo PR que agregue o cambie un archivo de `.github/workflows/` lo mergea él | Con corepack, `pnpm --dir frontend` desde la raíz, que no tiene `package.json`, arranca la versión por defecto de corepack y pnpm la rechaza con `ERR_PNPM_BAD_PM_VERSION`; reproducido en `node:24.22.2-trixie-slim` y en PowerShell. Al probar la tabla (T-PLT-41), `exec backend mypy . ../scripts` falló porque `scripts/` no está montado |
| 1.0.21 | 2026-11-06 | Ajuste de diseño en `design.md §3.7.3`: tras un veredicto se re-ejecutan todas las corridas de `zona-roja` del head. El ruleset se aplicó con autorización puntual del dueño, y `main.json` declara el default de GitHub `require_extra_approval_for_unattributed_changes`, inerte con 0 aprobaciones. Sin cambios en RN/RF/AC | Limpieza de proceso (`context/worklog/2026-11-06-process-cleanup.md`) |
| 1.0.22 | 2026-11-07 | Ajuste de diseño en `design.md §3.5`, `§3.2.7` y `§8`, sin cambios en RN/RF/AC: Dependabot ignora los saltos mayores en los cuatro ecosistemas, `check_migrations_roundtrip` rechaza una BD con filas (#63), y la tabla de versiones refleja DRF 3.18.3 y psycopg 3.3.7 (#62) | Decisión del dueño del 2026-11-07, tras cerrar #26 a #31 |
| 1.0.23 | 2026-11-27 | Ajuste de diseño en `design.md §3.6` y `§8`, sin cambios en RN/RF/AC: la tabla de versiones refleja django 5.2.19, psycopg[binary] 3.3.9, pydantic-settings 2.16.3, ruff 0.17.6 y pyyaml 6.0.4 (#147); next y eslint-config-next 16.4.6, postcss 8.5.33, vite 8.3.8 y `@testing-library/user-event` 14.6.13 (#116); `@vitejs/plugin-react` 6.3.0 (#73); el hook `ruff-pre-commit` pasa a v0.17.6, igual que CI. uv 0.13.6 y `pnpm/action-setup` v6.1.0 no cambian (#68 y #67 siguen abiertos) | Parches de Dependabot mergeados el 2026-11-27 (precedente: #62 → #64) |
| 1.0.24 | 2026-11-28 | Ajuste de diseño en `design.md §8`, sin cambios en RN/RF/AC: las tres de MUI quedan alineadas en 9.6.0 (`@mui/material` por #163; `@mui/icons-material` y `@mui/material-nextjs` en este PR); `@types/react` 19.3.1 (#159), `autoprefixer` 10.7.0 (#161), `prettier` 3.10.1 (#162) y `react-hook-form` 7.92.0 (#164); `react-hook-form` y `zod` salen de "No se agregan" (los agregó T-TEN-32, Q-239). Número provisional: #68 trae otra 1.0.24 y se renumera al mergear | Parches de Dependabot del 2026-11-27/28 (precedente #156) |
| 1.0.25 | 2026-12-23 | Ajuste de diseño en `design.md §3.2.3` (línea "Servidor"), sin cambios en RN/RF/AC: gunicorn fija `timeout = 45` explícito en `backend/config/gunicorn.conf.py`, con un comentario que cita RNF-ENG-01 y SPEC-03 `design.md §3.13`; el valor es el máximo de operación del motor (30 s) más un margen de 15 s, y lo ata el test de AC-ENG-36 de SPEC-03 (T-ENG-36) | SPEC-03 1.0.9 (H-1 de la verificación de SPEC-04, Q-334 a) del dueño, ADR-0014) |
| 1.0.26 | 2026-12-24 | Ajuste de diseño en `design.md §3.6` y `§8`, sin cambios en RN/RF/AC: la tabla de versiones refleja psycopg[binary] 3.3.10, ruff 0.17.8 y pyyaml 6.0.5 (#287); next 16.5.3 (#267) y eslint-config-next 16.5.3 (#265); `@tanstack/react-query` 5.108.9, `@types/node` 24.19.5, `@types/react` 19.3.4, prettier 3.10.3, postcss 8.5.35, vite 8.4.5 y `@testing-library/user-event` 14.6.15 (#288); `react-hook-form` 7.94.0 (#266); y, atrasadas desde el 2026-12-09, django 5.2.20 y pydantic-settings 2.16.4 (#215), autoprefixer 10.7.1 y `@vitejs/plugin-react` 6.3.1 (#216); el hook `ruff-pre-commit` pasa a v0.17.8, igual que CI. `pnpm/action-setup` no cambia (#67 sigue abierto) | Parches de Dependabot mergeados el 2026-12-24 (`context/worklog/2026-12-24-deps-versions.md`; precedente: 1.0.23) |
| 1.0.27 | 2026-12-24 | Ajuste de diseño en `design.md §8`, sin cambios en RN/RF/AC: la fila de runtime del backend suma `pyjwt[crypto]` 2.15.1, `cryptography` 50.0.2 y `httpx` 0.29.0, fijadas en `backend/pyproject.toml` desde SPEC-01 y que la tabla no listaba; la línea `actualizado:` pasa a 2026-12-24 | Seguimiento del 2026-12-24 (`context/worklog/2026-12-24-followups.md`) |
| 1.0.28 | 2026-12-24 | Ajuste de diseño en `design.md §3.4.2` y `§8`, sin cambios en RN/RF/AC: `uv` pasa de 0.13.6 a 0.14.0 en la imagen del backend (tag y digest de #319) y en el setup de CI, juntos; Python sigue en 3.12.16 (#318 no se mergea) | Decisión del dueño del 2026-12-24 (`context/worklog/2026-12-24-uv-0-14.md`) |
| 1.0.29 | 2026-12-26 | Ajuste de diseño en `design.md §3.7.4` y `§11.2`, sin cambios en RN/RF/AC: Q-063 vale también para todo PR que agregue o cambie un archivo de `.github/actions/`, que lo mergea el dueño, porque `ci.yml` usa `./.github/actions/setup` de la rama del PR en 9 jobs; `AGENTS.md` dice lo mismo | Decisión del dueño del 2026-12-26, segunda ampliación de Q-063 (`context/worklog/2026-12-26-q063-actions.md`) |
| 1.0.30 | 2026-12-28 | §11 (Errores) y §13: un texto del sobre de error que UTF-8 no puede escribir (un sustituto suelto, U+D800 a U+DFFF, que el JSON del pedido trae escapado y el error repite) sale con U+FFFD en su lugar, y el error conserva su estado en vez de salir `500`. Nuevo **AC-PLT-35** (RN-PLT-15); `design.md §3.2.4`, `T-PLT-43` y Q-066 | Hallazgo 8 de `specs/02-tenancy-rbac/verification.md §7`, encontrado al corregir H-10 de SPEC-04: un `400` que repite un sustituto suelto salía `500` en las 11 escrituras de 02 que leen el cuerpo. Decisión del dueño del 2026-12-28, Q-066 a): se corrige en la plataforma, una vez, para todos los módulos |
