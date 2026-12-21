# infra/

Docker Compose (PostgreSQL, Redis, backend, worker Celery + beat, frontend), proxy (nginx/Caddy) y scripts de despliegue.
Se define en la spec `00-platform`. Q-020 (2026-10-31): túnel ngrok/cloudflared en desarrollo; el hosting de producción se elige antes de H2.

## Compose de desarrollo (`docker-compose.yml`, T-PLT-26, T-PLT-36)

Seis servicios (`design.md §3.4.1`): `db` (PostgreSQL 17.11), `redis` (7.4.12, sin persistencia), `backend`
(Django + gunicorn, target `dev` de `backend/Dockerfile`), `worker` (Celery), `beat` (una sola réplica) y
`frontend` (Next.js `next dev`, target `dev` de `frontend/Dockerfile`). Todos tienen healthcheck y cada
`depends_on` espera `service_healthy`: `backend` arranca con `db` y `redis` sanos, y `worker`/`beat`/`frontend`
con `backend` sano. `migrate --noinput` corre **solo** en
`backend`, antes de gunicorn; `worker` y `beat` no migran (sin carrera).

Los comandos del día a día (levantar, tests, lint, tipos, contrato, migraciones, smoke) están en la sección
"Comandos de desarrollo" de `AGENTS.md`; acá va el detalle del stack.

### Prerrequisitos del host (Q-060, `design.md §3.6`)
- **Docker Desktop** (engine Linux / WSL 2) con **Compose v2** (`docker compose version`).
- **Git**.
- **Python 3.12 + `pre-commit`** (`pre-commit install` una vez).
- **Node 24 + pnpm** (`corepack enable`) y `cd frontend; pnpm install; cd ..` una vez: solo para eslint/prettier del
  pre-commit. Conviene Node ≥ 24.15 (`jsdom` 30); los tests del frontend corren en contenedor/CI. pnpm se corre
  **desde `frontend/`**: corepack elige la versión por el `package.json` del directorio actual y la raíz no tiene
  uno, así que `pnpm --dir frontend …` desde la raíz arranca la versión por defecto de corepack y pnpm la rechaza
  con `ERR_PNPM_BAD_PM_VERSION`.
- `uv` en el host es opcional: el backend corre en el contenedor (venv en `/opt/venv`).

### Variables
El Compose **no** usa `env_file:`: interpola desde el archivo que se pasa con `--env-file` y declara cada variable
en `environment:`, así que lo que no está listado (claves de spikes incluidas) no entra a ningún contenedor (D-04).
Las obligatorias usan `${VAR:?…}` y `up` se niega a arrancar nombrando la que falta.

La primera vez, desde la raíz: `copy env.example .env` (PowerShell/cmd; `cp env.example .env` en bash). El ejemplo
`env.example` (sin punto inicial, Q-048) está commiteado, tiene **solo** variables de plataforma con valores
ficticios de desarrollo y alcanza para levantar el stack editando solo el llavero (abajo); el `.env` no se commitea nunca. Las claves
de los spikes de proveedores van aparte, en `spikes/.env` (ejemplo: `spikes/env.example`, solo placeholders
`<ver .env: NOMBRE>`): ningún setting del Hub las lee y ningún contenedor las recibe (RN-PLT-04). El test
`backend/tests/config/test_AC_PLT_05_env_example_parity.py` falla nombrando la variable si `env.example` y lo que
leen los settings, el Compose y el BFF dejan de coincidir; ambos ejemplos se montan `:ro` en `backend` para que ese
test también corra en el contenedor. Lo mínimo que tiene que tener el `.env`:

| Variable | Para qué | Ejemplo de desarrollo |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | credenciales con las que `db` se inicializa | `hub` / `hub` / `hub` |
| `DATABASE_URL` | la BD del backend, con el host **`db`** y los mismos datos que `POSTGRES_*` | `postgres://hub:hub@db:5432/hub` |
| `REDIS_URL` | broker y caché, con el host **`redis`** | `redis://redis:6379/0` |
| `DJANGO_SECRET_KEY` | firma de Django (cualquier valor largo en dev; nunca el de prod) | — |
| `INTEGRATIONS_CREDENTIAL_KEYS`, `INTEGRATIONS_CREDENTIAL_ACTIVE_KEY` | llavero del cifrado de credenciales (ADR-0003 §4): `<id>:<clave>` y el id activo | `dev-1:<clave generada>` / `dev-1` |

Opcionales (vacías = valor por defecto de `config/settings/env.py`): `DJANGO_ALLOWED_HOSTS` (tiene que incluir
`localhost`, porque el healthcheck llama a `http://localhost:8000/readyz`, y `backend`, porque el BFF del servicio
`frontend` llama a `http://backend:8000` y sin ese host Django responde 400 `DisallowedHost`; `env.example` trae
`localhost,127.0.0.1,backend` y el valor por defecto, si queda vacía, no incluye `backend`), `LOG_LEVEL`, `APP_VERSION`,
`API_THROTTLE_ANON_RATE`, `TRUSTED_PROXY_COUNT`. `DJANGO_SETTINGS_MODULE=config.settings.dev` y `DJANGO_DEBUG=true`
los fija el Compose. Si la contraseña de `POSTGRES_PASSWORD` tiene caracteres especiales, en `DATABASE_URL` va
percent-encoded.

**Llavero (SPEC-04, ADR-0003 §4, Q-435).** Sin un llavero válido no arrancan `backend`, `worker` ni `beat`
(tampoco `migrate`): el error nombra las variables, nunca un valor. `env.example` las trae vacías a propósito: cada
persona genera su clave una vez y la guarda solo en su `.env`, nunca junto a un backup de la base. El único comando
que arranca sin llavero es el que la genera, y la imprime una sola vez en `stdout`:

```
docker compose -f infra/docker-compose.yml --env-file .env run --rm --no-deps backend python manage.py integrations_generate_key
```

En el `.env`: `INTEGRATIONS_CREDENTIAL_KEYS=dev-1:<clave>` e `INTEGRATIONS_CREDENTIAL_ACTIVE_KEY=dev-1` (ids en
minúsculas, dígitos y guiones; nunca `test`, que es el llavero sintético de los tests y `prod` rechaza). Perder la
clave deja ilegibles las credenciales guardadas con ella: en dev, se recrea la base o se vuelven a cargar. La rotación
sin downtime está en ADR-0003 §5.

El servicio `frontend` recibe además las del BFF (`HUB_BFF_CREDENTIAL`, `HUB_APP_ORIGIN`, `HUB_TRUSTED_PROXY_HOPS`
y `OPERATOR_CONTACT`, opcional); sin las dos primeras, las rutas de login mandan a `/login?error=internal_error`. Si el `.env` se editó en Windows y
quedó con fin de línea CRLF y la credencial llega con un `\r` (o un espacio) al final, el BFF la rechaza por no ser
ASCII visible y las mismas rutas fallan igual: guardar el `.env` con LF y sin espacios al final de cada valor.

### Levantar, mirar, bajar (desde la raíz; PowerShell o bash)
```
docker compose -f infra/docker-compose.yml --env-file .env up -d --build --wait
docker compose -f infra/docker-compose.yml --env-file .env ps
docker compose -f infra/docker-compose.yml --env-file .env logs -f backend worker
docker compose -f infra/docker-compose.yml --env-file .env down
```
`--env-file .env` hace falta porque, con `-f infra/…`, Compose buscaría el `.env` en `infra/`. `up --wait` vuelve
cuando los seis servicios están `healthy` (la primera vez tarda más por el build). Después: `GET
http://127.0.0.1:8000/healthz` → 200 (vida, sin dependencias) y `GET http://127.0.0.1:8000/readyz` → 200 (PostgreSQL
y Redis responden).

La interfaz queda en `http://127.0.0.1:3000` (`/inicio`, `/configuracion`) y `GET http://127.0.0.1:3000/api/health`
→ 200 es la salud del BFF.

Los puertos se publican **solo en `127.0.0.1`**: `5432` (`db`, para un cliente SQL del host), `8000` (`backend`)
y `3000` (`frontend`).
Redis, worker y beat no publican nada. Si el `5432` del host está ocupado (un PostgreSQL local), pararlo o usar un
override propio fuera del repo con `ports: !override ["127.0.0.1:<otro>:5432"]` y un segundo `-f`.

### Recrear la base de datos
La BD es descartable hasta SPEC-01 (`design.md §10.1`, Q-053): vive en el volumen `pgdata` y se borra con
```
docker compose -f infra/docker-compose.yml --env-file .env down -v
docker compose -f infra/docker-compose.yml --env-file .env up -d --build --wait
```
`down -v` borra **todos** los volúmenes del proyecto `centro-pagos` (también `frontend_node_modules` y
`pnpm_store`: el próximo `up` reinstala desde el lockfile). Cambiar `POSTGRES_*` en el `.env` no afecta a
una BD ya inicializada (la imagen solo los usa sobre un volumen vacío): hay que recrearla. Al llegar SPEC-01 (usuario
custom + `auth`/`contenttypes`) hay que recrearla una vez más (Q-053).

### Hot reload del backend (polling en Windows)
`../backend` se monta en `/repo/backend` (el venv está en `/opt/venv`, así que el bind mount no lo tapa). En Docker
Desktop sobre Windows, un bind mount desde el disco de Windows **no** entrega eventos de inotify al contenedor: por
eso gunicorn corre con `--reload --reload-engine poll`, que revisa los `.py` por mtime cada segundo. Guardar un `.py`
reinicia los workers de gunicorn en uno o dos segundos (`Worker exiting` / `Booting worker` en el log). Si el
repo está dentro del filesystem de WSL 2 funciona igual. `worker` y `beat` montan el mismo código pero **no** se
recargan solos: `docker compose -f infra/docker-compose.yml --env-file .env restart worker beat`.

### Frontend (`frontend/Dockerfile`, T-PLT-36)
- **Imagen** (`design.md §3.4.2`): `deps` instala desde `pnpm-lock.yaml` con las mismas flags que CI
  (`--frozen-lockfile --ignore-scripts --ignore-pnpmfile`); `dev` es la que usa el Compose; `builder` corre
  `next build` con **centinelas** (valores ficticios bajo `.invalid`) en las variables solo-servidor y después
  `scripts/check-client-bundle.ts`, que hace fallar el build si lo que llega al navegador (`.next/static/**` y lo
  prerenderizado: `.html`, `.rsc`, `.body`, `.meta`) contiene un centinela o su hostname, el nombre de una variable
  solo-servidor o una referencia `env.NOMBRE` que no sea `NEXT_PUBLIC_` (AC-PLT-29; es una búsqueda de texto: los
  límites están en el encabezado del script); `runtime` es solo `.next/standalone` +
  `.next/static`, sin pnpm ni dependencias de dev, y corre como `node` (`node server.js`). A mano:
  `docker build --target runtime --build-arg GIT_SHA=<sha> frontend`.
- **Servicio**: arranca cuando `backend` está `healthy`; al iniciar corre `pnpm install` (contra el volumen
  `frontend_node_modules`; si nada cambió tarda menos de un segundo) y `next dev`. El healthcheck pide
  `/api/health` (la salud del BFF, no llama al backend). El store de pnpm vive en el volumen `pnpm_store`
  (`pnpm_config_store_dir=/pnpm-store`): nunca aparece un `.pnpm-store/` en el checkout.
- **BFF → backend**: el BFF llama a `http://backend:8000` (`BACKEND_INTERNAL_URL`, fija en el Compose y solo del
  lado servidor; el navegador habla únicamente con `:3000`). Django recibe `Host: backend` y, con el valor por
  defecto de `DJANGO_ALLOWED_HOSTS` (`localhost,127.0.0.1`), responde `400 DisallowedHost`: en el `.env` va
  `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,backend`. Los healthchecks no dependen de esto.
- **El puerto del backend no se expone a internet (Q-065, `design.md §7`):** el BFF envía siempre
  `X-Forwarded-Proto: https` al backend y, con `config.settings.prod`, Django confía en esa cabecera; quien llegue
  directo podría falsificarla. Este Compose publica `8000` solo en `127.0.0.1`: no cambiar ese bind por `0.0.0.0`.
  Un túnel (ngrok/cloudflared, Q-020) que apunte a ese puerto también lo expone.
- **El frente HTTPS (Q-065) no cachea respuestas HTML:** Next sirve las páginas estáticas con
  `Cache-Control: s-maxage=…`, y una copia en el borde se entregaría sin pasar por `proxy.ts`, que pide sesión
  (`T-IDA-28`). Solo se cachea `/_next/static/*`.
- `next dev` reescribe `frontend/next-env.d.ts` (apunta a `.next/dev/types`): no commitear ese cambio
  (`git checkout frontend/next-env.d.ts`). Como en `backend`, el target `dev` corre como root.

### Hot reload del frontend (polling en Windows)
Igual que en el backend, el bind mount desde Windows no entrega eventos de inotify. El Compose pone
`WATCHPACK_POLLING=true`, pero **Turbopack (el bundler por defecto de `next dev` en Next 16) lo ignora**
(verificado en T-PLT-36: guardar un archivo no recompila). **Plan B**: `next dev --webpack`, que sí respeta
`WATCHPACK_POLLING` (recompila en uno o dos segundos). Un override propio fuera del repo, por ejemplo
`frontend-webpack.yml`:
```yaml
services:
  frontend:
    command:
      - sh
      - -c
      - pnpm install --frozen-lockfile --ignore-scripts --ignore-pnpmfile && exec pnpm dev --hostname 0.0.0.0 --webpack
```
y `docker compose -f infra/docker-compose.yml -f <ruta>/frontend-webpack.yml --env-file .env up -d --wait frontend`.

### Tests dentro del contenedor
`docker compose … exec -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest` usa la `db` y el `redis` del
stack. Dos límites conocidos: (1) los tests de Celery con worker embebido (`tests/logging/test_AC_PLT_11_…`)
comparten la cola del broker con el servicio `worker`, que les roba las tareas: pararlo antes (`stop worker beat`);
(2) los tests que leen archivos de la raíz del repo (`.github/`, `scripts/`) fallan porque solo `backend/`,
`specs/_contracts/` y los dos `env.example` están montados: esos corren en el host o en CI (los dos cruces de
`test_AC_PLT_05_…` contra `infra/` y `frontend/` se saltean en el contenedor).

Por lo mismo, `exec backend mypy . ../scripts` y `exec frontend pnpm openapi:types` fallan: `scripts/` no está montado
en `backend` ni `specs/_contracts/` en `frontend`. Las formas que funcionan están en "Comandos de desarrollo" de
`AGENTS.md`.

### Qué esperar cuando algo cae
- `docker compose … stop redis` → `/readyz` 503 (`{"status": "unavailable"}`, la causa solo en el log
  `health.not_ready`) y `/healthz` sigue en 200; `backend` pasa a `unhealthy` y el worker loguea que reintenta
  conectarse al broker (sin límite). `start redis` → todo vuelve a `healthy` solo.
- `beat` es una sola réplica (`deploy.replicas: 1`): dos schedulers encolarían cada tarea periódica dos veces. Su
  archivo de schedule (`/tmp/beat/schedule`) vive en el filesystem propio del contenedor: fuera del código montado y
  se pierde al recrear el contenedor (sobrevive a un `restart`). No es un `tmpfs` porque `dbm.gnu` escribe por mmap
  y en un tmpfs esas escrituras no actualizan el mtime que lee el healthcheck. El healthcheck
  (`python -m apps.common.health.beat_alive`) lo da por vivo mientras ese archivo tenga menos de 300 s
  (`--max-interval 60`; Celery lo sincroniza cada ~3 min).
- El target `dev` corre como root (el árbol montado es del usuario del host): Celery avisa con un `SecurityWarning`
  al arrancar el worker. Es esperado en dev; la imagen `runtime` corre como uid 10001.

### E2E del login (`scripts/e2e_login.py`, T-IDA-31)
Habla con el BFF como un navegador, sin navegador y solo con la biblioteca estándar: tres navegadores con su propio
jar de cookies entran por el proveedor OIDC falso, `/api/me` responde, el primero ve sus tres sesiones y cierra las
demás, y después hace logout (AC-IDA-01, AC-IDA-33, AC-IDA-17). Cada paso imprime `e2e ok [<paso>]`; un fallo,
`e2e failed [<paso>]: <detalle>`, sin cookies, tokens, `code` ni `state`. Sale con 0, 1 (falló) o 2 (argumentos).

**No corre en CI:** el proveedor falso solo existe con `settings.dev` o `settings.test` (T-IDA-20) y el stack de CI
(`docker-compose.ci.yml`) corre `settings.prod`. Sumarlo a CI toca `ci.yml` y lo decide el dueño (Q-063).

Contra el stack de desarrollo, con estas variables en el `.env` (valores ficticios, distintos entre sí, RN-IDA-16):
`IDENTITY_OIDC_PROVIDER=fake`, `IDENTITY_GOOGLE_CLIENT_ID` y `IDENTITY_GOOGLE_CLIENT_SECRET` (cualquiera),
`IDENTITY_GOOGLE_REDIRECT_URI=http://localhost:3000/api/auth/google/callback`, `HUB_APP_ORIGIN=http://localhost:3000`
y las claves del JWT (`env.example` explica cómo generarlas). El usuario tiene que existir y estar activo: un email
nuevo solo entra con una invitación pendiente (puerto de SPEC-02) y el script no emite ninguna, así que sin usuario
termina en `not_invited`. Se crea con el `sub` que el proveedor falso deriva del email, y se corre el E2E:
```
docker compose -f infra/docker-compose.yml --env-file .env exec -T backend python manage.py shell -c "from apps.identity.domain.emails import normalize_email; from apps.identity.domain.secrets_format import hash_secret; from apps.identity.models import User; e = normalize_email('e2e@example.test'); User.objects.get_or_create(google_sub='dev-' + hash_secret(e)[:24], defaults={'email': e})"
python scripts/e2e_login.py --email e2e@example.test --frontend-url http://localhost:3000
```
- `--frontend-url` es exactamente `HUB_APP_ORIGIN`: los `POST` lo mandan como `Origin` y el BFF rechaza otro.
- `dev.py` fija `IDENTITY_FAKE_OIDC_BASE_URL=http://localhost:8000`: es la URL que el backend usa para hablarse a sí
  mismo y la que arma para el navegador. Si el backend se publica en otro puerto del host, `--provider-url
  http://127.0.0.1:<puerto>` cambia solo el origen de esa URL. El script se niega a seguir si no apunta a
  `/dev-oidc/authorize` (nunca le manda un email a Google).
- Deja las tres sesiones cerradas; el usuario queda en la BD (descartable, `down -v`).

**Stack descartable** (así se corrió para `verification.md`, sin tocar el `.env` ni los volúmenes de desarrollo): un
archivo Compose propio **fuera del repo**, con `name:` propio (por ejemplo `hub-e2e`), las imágenes `runtime` del
commit (`docker build --target runtime …` como en el smoke), `DJANGO_SETTINGS_MODULE=config.settings.dev`, valores
ficticios en línea, un par de claves del JWT generado para esa corrida y puertos libres; `HUB_APP_ORIGIN` y
`IDENTITY_GOOGLE_REDIRECT_URI` con el puerto publicado del `frontend`, y `--provider-url` con el del `backend`. Al
terminar, `docker compose -f <archivo> down -v`.

### E2E de tenancy (`scripts/e2e_tenancy.py`, T-TEN-36)
Igual que el del login (lo reutiliza: navegadores, jar y login con el proveedor falso), más los comandos del operador.
El operador crea la empresa A por comando y el owner, una persona nueva, entra por el link (AC-TEN-22). El owner crea
una sucursal e invita a un `operator`, que entra en otra sesión y ve Sucursales en lectura. La empresa B lo invita como
`viewer` y C como owner; C se suspende. En `/api/invitations/mine/` ve solo la de B, y la acepta desde la sesión
(AC-TEN-39). Aceptar por ID la invitación de otro email responde igual que un ID inexistente. Al final,
`/api/organizations/` da exactamente A y B (AC-TEN-08). Cada corrida usa emails y claves nuevos (`--run-id`, al azar
por defecto), así que se repite sobre el mismo stack. No imprime links, tokens, cookies, emails ni la salida de los
comandos. Sale con 0, 1 o 2, como el del login.

**No corre en CI**, por la misma razón que el del login. Requisitos extra del stack: `FRONTEND_BASE_URL` igual a
`HUB_APP_ORIGIN` (el script rechaza un link que no sea `<app>/invitacion#token=…`) y el email de `--operator` en
`PLATFORM_OPERATOR_EMAILS`. `--manage` es cómo se corre `manage.py` en el backend; el script lo parte como un shell, sin
pasar por uno, y le agrega el comando y sus argumentos:
```
python scripts/e2e_tenancy.py --operator ops@example.test --frontend-url http://localhost:3000 --manage "docker compose -f infra/docker-compose.yml --env-file .env exec -T backend python manage.py"
```
- Con el stack descartable del login (`name:` propio), `--manage "docker compose -p hub-e2e exec -T backend python
  manage.py"` y `--provider-url` con el puerto del `backend`.
- No manda a `POST /api/invitations/accept/` el token del owner después de su primer login: ese login ya aceptó la
  invitación y qué tiene que mostrar entonces `/invitacion` es una pregunta abierta (Q-243 propuesta).
- Deja empresas, personas y una sucursal en la BD (descartable, `down -v`); la empresa C queda suspendida.

### El proveedor `fake` y el E2E de integraciones (`scripts/e2e_integrations.py`, T-INT-52)
`settings.dev` registra un proveedor de pagos falso, sin red ni dinero, para probar a mano las pantallas de
integraciones. El Compose lo deja apagado con un valor fijo (`FEATURE_INTEGRATIONS_PROVIDER_FAKE: "false"`): ponerlo en
el `.env` no tiene efecto. Se prende con un override propio **fuera del repo**, por ejemplo `fake-provider.yml`:
```yaml
services:
  backend:
    environment:
      FEATURE_INTEGRATIONS_PROVIDER_FAKE: "true"
      GUNICORN_CMD_ARGS: "--workers 1 --threads 8"
```
```
docker compose -f infra/docker-compose.yml -f <ruta>/fake-provider.yml --env-file .env up -d --build --wait
```
**Un proceso y varios hilos (Q-451 a)).** El `fake` guarda sus Stores y puntos de venta en la memoria del proceso, y
`backend/config/gunicorn.conf.py` fija 2 workers: si el vínculo se crea en uno y la Caja cae en el otro, ese no conoce el
Store y la Caja da `409 provider_rejected` (`reason: provider_not_found`), o se crea pero no figura entre los puntos de
venta del proveedor, al azar. Los hilos hacen falta porque el login
con `IDENTITY_OIDC_PROVIDER=fake` hace que el backend se llame a sí mismo: con un solo worker sin hilos termina en
`/login?error=google_unavailable`. Producción no cambia: no registra el `fake`.
- Se usa `GUNICORN_CMD_ARGS` porque gunicorn la aplica después del archivo de configuración. `WEB_CONCURRENCY` no sirve:
  solo cambia el valor por defecto, y `gunicorn.conf.py` lo pisa.
- Para confirmarlo, `logs backend` tiene que mostrar `Using worker: gthread` y un solo `Booting worker`.
- Esa memoria se pierde al reiniciar `backend`, también cuando `--reload` recarga por un cambio de código. Los vínculos y
  Cajas siguen en la BD, pero el `fake` ya no conoce sus Stores: crear otra Caja en ese vínculo da el mismo `409`. Hay que
  empezar con una integración y un vínculo nuevos, y **con otro token de prueba**: la cuenta del `fake` sale del token, y
  con el mismo (en el mismo ambiente) el alta da `409 account_already_connected` mientras la integración anterior no esté
  desconectada; desactivarla no alcanza. El token es `fake-` más 4 a 64 letras, números o guiones (`fake-prueba-2`).
- Para volver a lo normal, el mismo `up` sin el override.

**El E2E** recorre por el BFF alta, prueba, vínculo, Caja, desconexión y reactivación (AC-INT-01, AC-INT-35, AC-INT-33),
con un `admin` invitado por el owner de una empresa nueva. Pide las variables del login y de tenancy (arriba), el llavero
y el override:
```
python scripts/e2e_integrations.py --operator ops@example.test --frontend-url http://localhost:3000 --manage "docker compose -f infra/docker-compose.yml --env-file .env exec -T backend python manage.py"
```
Los argumentos, la salida y los códigos son los del de tenancy; con otro puerto del `backend`, `--provider-url`. Cada corrida
usa una empresa y una cuenta nuevas, así que se repite sobre el mismo stack; deja la empresa en la BD. **No corre en CI**,
por la misma razón que los otros dos.

## Repo público: protección de `main` (T-PLT-40, `design.md §3.7`)

El repo ya es público (Q-054 resuelta: gitleaks sobre todo el historial, 0 hallazgos). Sigue pendiente **rotar los
tokens de MP y el App Secret de Clover**: estuvieron pegados en chats (worklog 2026-10-31).

`.github/rulesets/main.json` y `.github/repo-settings.expected.json` son lo esperado. Solo el dueño los aplica (Q-057).
Cada bloque se corre desde la raíz, en PowerShell o bash, y `R` es `Raff4-Gauna/centro-de-pagos-universal-sdd-odd`:
reemplazarlo en el comando. El JSON entra por stdin porque PowerShell rompe las comillas de los argumentos.

### Aplicar

```
gh api --method POST repos/R/rulesets --input .github/rulesets/main.json --jq '{id,name,enforcement}'
'{"allow_squash_merge":true,"allow_merge_commit":false,"allow_rebase_merge":false,"delete_branch_on_merge":true,"security_and_analysis":{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"}}}' | gh api --method PATCH repos/R --input - --jq '.security_and_analysis'
'{"default_workflow_permissions":"read","can_approve_pull_request_reviews":false}' | gh api --method PUT repos/R/actions/permissions/workflow --input -
```

En bash, el JSON va con `echo '{...}' | gh api ...`. Si el ruleset ya existe, el `POST` falla por el nombre repetido:
para cambiarlo se usa `PUT repos/R/rulesets/<id>` con el mismo archivo.

### Verificar

PowerShell (el token queda solo en esa variable y el script no lo imprime):

```
$env:GH_TOKEN = gh auth token
python scripts/verify_repo_protection.py
$LASTEXITCODE
Remove-Item Env:GH_TOKEN
```

- `0`: `OK: ... matches the committed protection`.
- `1`: una línea `DIFFERS:` por diferencia.
- `2`: `NOT VERIFIED:` el token no es de admin o la API falló. No dice nada sobre la protección.

Renombrar un job requerido exige cambiar `main.json` y aplicarlo en el mismo cambio (`design.md §6.3`).

### Efectos en el día a día

- `strict`: un PR atrasado respecto de `main` no se mergea. Actualizarlo cambia el head, así que en zona roja hace
  falta un veredicto nuevo.
- `zona-roja` corre una vez por evento del PR. Tras publicar un veredicto se re-ejecutan **todas** las corridas del
  head: `gh run list --workflow zona-roja.yml --commit <sha> --json databaseId --jq '.[].databaseId'` y
  `gh run rerun <id>` por cada una.
- Sin bypass, tampoco el dueño puede mergear con un check rojo: para saltear la protección hay que desactivar el
  ruleset.

## Desactivar y reactivar el ruleset de `main`

**Lo ejecuta solo el dueño** (Q-057). **Comandos sin probar:** nunca se corrieron contra GitHub.

Hace falta si un check requerido nunca reporta o si entra un bug en lo que `zona-roja` lee de la base (D-09):
`check_zona_roja.py`, `github_api.py`, `zona_roja_verdict.py`, `glob_paths.py` o `zona-roja-paths.txt`. En ese caso
`zona-roja` queda en rojo en todos los PR, incluido el que lo arregla.

Desde la raíz, en PowerShell, con `R` = `Raff4-Gauna/centro-de-pagos-universal-sdd-odd` (reemplazarlo en el comando).
El primero da el `<id>`, el segundo desactiva y el tercero reactiva; en bash, el JSON va con `echo '{...}' | gh api ...`:
```
gh api repos/R/rulesets --jq '.[] | {id,name,enforcement}'
'{"enforcement":"disabled"}' | gh api --method PUT repos/R/rulesets/<id> --input -
'{"enforcement":"active"}' | gh api --method PUT repos/R/rulesets/<id> --input -
```
Mientras está desactivado, `main` queda sin protección: se mergea solo el PR que destraba y se reactiva enseguida.
Después, `gh api repos/R/rulesets/<id> --jq .enforcement` tiene que dar `active`.
