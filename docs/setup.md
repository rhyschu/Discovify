# Run a local installation

[Listener guide](../README.md) · [System map](architecture.md) · [Library import](library.md) · [Release checklist](verification.md)

The commands assume PowerShell in the repository root. Use a separate terminal for each long-running process. An existing installation can skip database creation, migrations that are already present and all one-time initialization steps.

## Dependencies and addresses

| Dependency | Local example | What depends on it |
| --- | --- | --- |
| JDK 21 and the Maven wrapper | Spring Boot on `8080` | Both frontends |
| MySQL 8 | `localhost:3306/discovify` | API, imports, exports and demo initialization |
| Redis | `localhost:6379`, logical DB 1 | Login, verification and caches |
| MinIO and its `mc` client | S3 API on `9000`, console on `9001` | MP3 import and playback |
| Python 3.13 | Recommender on `127.0.0.1:8091` | Retrieval and optional model ranking |
| Node 22 and pnpm 9 | Listener on `8090`, Studio on `8089` | Vue development servers |
| FFmpeg | Executable on PATH or an explicit path | Optional audio-based genre refresh |

The repository excludes live credentials, databases, service binaries, MP3s, exported libraries and dependency directories. A clean checkout contains no personal music. Docker is optional. For example, a locally installed MySQL service and a Redis container work together because Java connects to both by host and port.

## 1. Prepare storage

For a fresh installation, create a MySQL schema named `discovify` with UTF-8 support. Use a migration account for schema work. Give the application a separate account scoped to this schema. Start a MySQL client from the repository root, select the schema and apply these files in order.

```sql
USE discovify;
SOURCE server/sql/discovify.sql
SOURCE server/sql/migrations/002_listening_events.sql
SOURCE server/sql/migrations/003_library.sql
SOURCE server/sql/migrations/004_profiles_and_playlists.sql
```

The base file creates the application tables. Migration 002 adds listening events. Migration 003 adds private inventory, recording provenance and artwork and allows missing release dates. Migration 004 links the sole administrator to one listener, adds playlist ownership and creates artist photo profiles. The older 001 script is for converting an older genre catalog. Skip it on a fresh setup.

For an existing installation that already ran 003, run only 004 once. In the same MySQL session, set `@admin_email` to the existing administrator’s intended listener email before running it. Verify the email is unused. The migration requires one unambiguous administrator for an existing collection. It preserves the password digest on the linked listener, makes existing playlists public under that user and removes the duplicate credential. Plan a maintenance window because MySQL commits schema changes separately.

For an empty database, initialize the demo as described in [the library guide](library.md) with the private environment variable DISCOVIFY_ADMIN_EMAIL set. To promote an existing listener on a fresh non-demo installation, use a migration connection to assign that listener the reserved username and insert the matching ID in the singleton administrator table. Do not make a public admin registration form.

Start Redis on the configured port. If the local container already exists, `docker start discovify-redis` starts that instance. A container name alone does not provision a new server.

For the Windows importer, provide trusted local executables under `minio\bin`. Set private MinIO credentials in the service environment. Start the S3 service against the intended data directory. Reusing the correct directory matters because a different empty directory appears to be a new installation.

```ps
.\minio\bin\minio.exe server "$PWD\minio\data" --address 127.0.0.1:9000 --console-address 127.0.0.1:9001
```

In a second terminal with the same credentials available, set up the import alias. First inspect any existing alias privately. Only configure it if it is missing or points to the wrong local instance.

```ps
.\minio\bin\mc.exe alias set myminio http://localhost:9000 $env:MINIO_ROOT_USER $env:MINIO_ROOT_PASSWORD
.\minio\bin\mc.exe mb --ignore-existing myminio/discovify-data
```

The browser fetches audio itself. Configure read access for the intended audience to `songs/` and the optional `songCovers/` prefix. Keep writes and administration private. A browser that cannot read an object will fail even when the API can list it. The console port does not serve audio.

## 2. Configure the API and ranking service

Create `server/application-local.yml` locally. Use the following shape and replace each placeholder. Avoid committing this file. The Python [database helper](../recommender/database.py) reads the literal JDBC URL, username and password from YAML. Spring environment substitution alone does not configure that helper.

```yaml
spring:
  datasource:
    url: "jdbc:mysql://localhost:3306/discovify?useUnicode=true&characterEncoding=utf-8"
    username: "discovify_app"
    password: "<local database password>"
  data:
    redis:
      host: localhost
      port: 6379
      database: 1
minio:
  endpoint: "http://localhost:9000"
  accessKey: "<application access key>"
  secretKey: "<application secret key>"
  bucket: discovify-data
recommendation:
  url: "http://127.0.0.1:8091"
  service-token: "<random shared service secret>"
```

Spring loads [shared defaults](../server/src/main/resources/application.yml) first. For registration and verification email, supply `MAIL_USERNAME` and `MAIL_PASSWORD` to the Java process and set `MAIL_HOST` when necessary. The default mail configuration uses port 587 and requires STARTTLS. Use credentials appropriate for the selected SMTP service.

```ps
if (!(Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r recommender/requirements.lock.txt -r tools/requirements.txt
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

Edit the root `.env.local`. Set `SERVICE_TOKEN` to the same private value as `recommendation.service-token`. This secret authenticates Java to Python. It is independent of the model API key.

| Desired behavior | Configuration in [the template](../.env.example) |
| --- | --- |
| Deterministic recommendations | Supply the service token and leave provider keys empty. |
| OpenAI ranking | Keep `MODEL_PROVIDER=openai`. Set `OPENAI_API_KEY`, verify `OPENAI_MODEL` and `OPENAI_BASE_URL`. |
| DeepSeek ranking | Set `MODEL_PROVIDER=deepseek`. Supply `DEEPSEEK_API_KEY` and verify `DEEPSEEK_MODEL` and `DEEPSEEK_BASE_URL`. |

Keep model and database secrets out of both Vue builds. Restart the service after a configuration change. A cached response may survive a provider change. See [Discovery](discovery.md).

## 3. Start the application

Run each block separately. The Java command uses `server` as its working directory so Spring can read the external local profile.

```ps
.\recommender\start.ps1
```

```ps
Set-Location server
.\mvnw.cmd spring-boot:run '-Dspring-boot.run.arguments=--spring.profiles.active=local --server.address=127.0.0.1'
```

```ps
Set-Location client
pnpm install --frozen-lockfile
pnpm dev --host 127.0.0.1
```

```ps
Set-Location admin
if (!(Test-Path .env)) { Copy-Item .env.example .env }
pnpm install --frozen-lockfile
pnpm dev --host 127.0.0.1
```

Run installation commands again when the corresponding lockfile changes. Watch the Vite output for the actual browser URLs. Studio is optional for listening. The importer and the catalog watcher run separately from the web servers.

### Sessions across restarts

Set `JWT_SECRET` in the Java process environment to a private random value of at least 32 characters for persistent sessions. Use the same value on all replicas of the same installation. Keep it separate from the recommender service token. Without it, the server generates a fresh process-local signing key and users sign in again after a restart. Existing sessions created with the previous bundled key must also sign in again.

## 4. Check each connection

1. Open [Python health](http://127.0.0.1:8091/health). This checks the ranking process. It cannot confirm the caller's service token or whether a provider accepts a request.
2. Visit the [listener](http://localhost:8090) and open Library. An empty catalog is expected until you [supply recordings](library.md).
3. Start a known song, then seek. Inspect its media request separately from the catalog request.
4. Try Discover with and without a prompt. Inspect the response for the ranking path and any fallback.
5. Open [Studio](http://localhost:8089) only when administration is needed. Use an operator login.

For a remote listener, `localhost` always refers to the listener's machine. Configure both Vue builds with the intended `VITE_API_BASE_URL`. Set the browser-visible media and artwork origins, HTTPS, CORS and access controls together before deployment. Changing a server setting does not rewrite old URLs already stored in SQL. Check the [release checklist](verification.md) before exposing a service.
