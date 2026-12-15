# Release and preview

[Setup](setup.md) · [Verification](verification.md) · [GitHub Actions](https://github.com/rhyschu/Discovify/actions) · [Releases](https://github.com/rhyschu/Discovify/releases)

## What runs when

| Event | Build and integration | Disposable deployment | Delivery |
| --- | --- | --- | --- |
| Local commit or push to a branch without a pull request, other than main | No | No | None |
| Open, reopen or update a pull request | Yes | Yes | Temporary candidate for the run |
| Push or merge to main | Yes | Yes | Verified archive retained for 14 days |
| Run workflow manually | Yes | Yes | Verified archive retained for 14 days |
| Push a version tag such as `v1.2.0` | Yes | Yes | GitHub Release with the tested archive and SHA-256 checksum |

A push that contains multiple commits runs against the resulting revision. A newer run can cancel an unfinished run for the same branch or pull request. A failed job blocks its downstream jobs. Version publication runs only after a successful tag push workflow. A manual run on a tag does not publish.

## Three jobs

1. **Build and integration tests.** Build the two Vue sites with the frozen dependency graphs and same-origin `/api` routes. Run the offline Python checks. Load an isolated MySQL database and start Redis and a token-protected FastAPI process. Maven verifies the Spring service. A packaging script copies the JAR, web assets, recommender, tools, schema, documentation and preview fixtures from an explicit file list. The job uploads a temporary candidate for one day.
2. **Deploy and smoke-test.** A separate runner downloads the archive without checking out the source. It checks the archive digest, embedded revision and file manifest. Docker Compose starts a temporary MySQL database, Redis, the packaged recommendation service, the packaged Java service and Nginx. The check fetches both sites and their JavaScript, tests a deep link, checks the API gateway and 45 synthetic catalog rows, then verifies a cache miss and an identical hit. A partial media request must return HTTP 206 and a valid WAV header. The runner removes the isolated project at the end. Non-PR builds keep an identical verified archive for 14 days.
3. **Publish the verified version.** Only the tag job can write repository contents. It verifies the checksum again and attaches those same bytes to the version on GitHub. It never rebuilds from a moving branch. Release publication is separate from hosting a public service.

## Try the verified archive locally

Use Python 3.13 and Docker Desktop with Linux containers and Compose v2.20 or later. Use only a trusted artifact. The preview runs code from the downloaded bundle. A checksum catches corruption but cannot authenticate a publisher by itself.

Download the **discovify-** artifact from a successful run or the two files from a release. For an Actions artifact, unzip the outer ZIP first. Open PowerShell in a fresh directory containing exactly one `.tar.gz` and its corresponding `.sha256`.

```ps
$archive = Get-Item .\discovify-*.tar.gz
if (@($archive).Count -ne 1) { throw 'Choose one release archive' }
$expected = ((Get-Content -Raw -LiteralPath ($archive.FullName + '.sha256')) -split '\s+')[0]
if ((Get-FileHash -LiteralPath $archive.FullName -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch' }
New-Item -ItemType Directory -Path .\bundle -ErrorAction Stop
tar -xzf $archive.FullName -C .\bundle
if ($LASTEXITCODE -ne 0) { throw 'Extraction failed' }
python -B .\bundle\preview\run.py --serve
```

After the checks pass, visit [Listener](http://127.0.0.1:18090) or [Studio](http://127.0.0.1:18089). Ctrl+C stops the preview. Omit `--serve` for a single verification run with automatic cleanup. If a port is busy, set `PREVIEW_LISTENER_PORT` or `PREVIEW_STUDIO_PORT` before starting.

The preview uses a randomly named Compose project, temporary credentials, a disposable database and a two-second generated tone shared by all synthetic songs. Only the two loopback ports are published. The gateway permits public catalog reads and Discover. Sign-in, writes, private media, mail and paid model calls are outside this demo. Studio serves its sign-in page. Real MinIO playback and browser decoding need the [separate media checks](verification.md#verify-a-media-path-end-to-end).

## Release and recovery

Use a new numeric version tag only when ready to publish. Check the exact revision first. Release creation requires GitHub Actions to have write access to repository contents for the release job. If a build fails, open its first failed step in Actions. Re-run transient failures, or push a correction and use a new version for revised code. For a known-good demo, download the previous verified archive into a fresh folder and run its preview.

The preview always starts from an empty schema. Do not run its initialization SQL against a populated installation. A permanent deployment needs a separate host, TLS, secrets, database migrations, backups and media permissions. Follow the [deployment checklist](verification.md#before-deployment).
