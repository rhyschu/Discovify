# Verification and release preparation

[System map](architecture.md) · [Setup](setup.md) · [Discovery](discovery.md) · [Studio](studio.md)

These checks answer different questions. A successful build establishes that an artifact can be produced. A catalog query establishes that a row exists. A playable full recording requires the browser to reach and decode the actual media. Ranking quality and latency require separate experiments.

## Before running checks

Use a disposable installation with isolated MySQL, Redis and object storage. Check `server/application-local.yml` and the MinIO alias before starting. Several integration tests write temporary state. Use synthetic accounts, playlists and recordings whose use is permitted. Keep real library exports, user data, keys and generated reports outside CI artifacts.

Record the revision, runtime versions, catalog size, query set and cohort, service configuration without secrets, and whether the provider is enabled. A comparison that changes the catalog and ranking algorithm together cannot isolate the effect of either.

## Build and exercise components

Run the following blocks from the repository root after [installing dependencies](setup.md). Run the frontend commands from a clean working copy. The Studio build replaces its generated output directory.

```ps
pnpm --dir client run build
pnpm --dir admin run build
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider recommender tools deploy
```

Run Java integration checks with MySQL, Redis and the Python service available. Provide at least one playable entry and appropriate listener fixtures. Maven offline mode is useful only after all plugins and dependencies have been cached.

```ps
Set-Location server
.\mvnw.cmd test '-Dspring.profiles.active=local'
```

| Check | What to inspect |
| --- | --- |
| [CatalogSortingTest](../server/src/test/java/com/discovify/CatalogSortingTest.java) | Default artist order, six field and direction combinations, page boundaries and invalid sort parameters |
| [DiscoveryIntegrationTest](../server/src/test/java/com/discovify/DiscoveryIntegrationTest.java) | Unique catalog IDs, cache behavior, event retries, user isolation, authentication and favorite changes |
| [Python ranking tests](../recommender/test_recommendations.py) | Candidate selection and the graph's handling of model responses |
| [Provider configuration tests](../recommender/test_model_config.py) | Selection of the configured model provider and settings |

## Verify a media path end to end

1. Preview a known XML and MP3 pair against a disposable catalog. Include a second candidate with a different edition or a short preview. Verify that the wrong recording stays pending.
2. Apply the eligible import. Compare `tb_library_track.song_id`, `tb_song.audio_url`, `tb_recording.sha256` and the actual object. Rerun the same import and check that it creates no duplicate song.
3. Browse as a guest from the intended listener network. Start the recording, seek near the middle, resume and reach the end. Inspect the media response independently of the API response. Confirm the correct title, performer, release and duration.
4. Sign in, listen for at least 30 seconds and check for a single event. Replay a request with the same event ID in the isolated fixture. A second row for the same listener and event indicates an idempotency failure.
5. Like a song and request a new mix. Confirm exclusion of that song, continued playback of other eligible tracks and correct behavior when all candidates are excluded.
6. Temporarily run the disposable stack without the ranking process. Check that a fresh request can still yield eligible SQL tracks, and that a failed response does not become a normal cached ranking.

## Reproduce Discover benchmarks

Run these commands from the repository root. Each successful benchmark replaces its own JSON report in `recommender/reports/`. The scripts publish only after validation and leave the previous complete result intact on failure. Keep the two reports local. Check the timestamps, input fingerprints and per-query rows before reusing a number.

```ps
$python = '.\.venv\Scripts\python.exe'
& $python -B recommender\evaluate_discover.py
& $python -B recommender\benchmark_cache.py
```

### Offline retrieval quality

[The evaluator](../recommender/evaluate_discover.py) reads playable tracks from MySQL and the local audio activity index. It makes no provider calls and never reads real listening history. Use [the genre guide](genres.md) to refresh the index after changing recordings. Re-run after changing retrieval, tags, intent parsing, the catalog or the relevance labels.

[The query file](../recommender/discover_cases.csv) has 100 fixed development queries. Both methods see the same eligible songs. The primary run is a guest. A separate sensitivity check excludes three simulated favorites by The Smashing Pumpkins. Do not count these as 200 distinct queries.

- **Baseline** ranks all eligible rows by query similarity using the same character TF-IDF index as Discover, breaking ties by ascending song ID.
- **Discover** takes the first ten deterministic results from the live retrieval code, before optional model reranking. This measures the combined retrieval changes. It cannot isolate the contribution of any individual feature or predict listening time.
- **Scoring** uses the mean of per-query nDCG@10. Gain at one-based rank `r` is `(2^grade - 1) / log2(r + 1)`. The ideal list uses the ten highest eligible grades, including relevant tracks that a method missed. Duplicate, ineligible, incomplete or unjudged results and missing positive targets stop publication.

| Query IDs | Count | Relevance evidence |
| --- | ---: | --- |
| 1–30 | 30 | Binary match on the requested artist, song, version, genre or album, including spelling variants |
| 31–80 | 50 | Binary genre membership. The additional mood or activity in the request still needs a listening review |
| 81–90 | 10 | Required genre and explicit artist exclusions. An excluded artist in Discover also fails the run |
| 91–100 | 10 | Graded estimates of scene fit in a pooled set of candidates |

The 70 scenarios combine rows 31–100. The 90 metadata cases combine rows 1–90. Those two summaries overlap. The ten open prompts are reported separately so metadata accuracy cannot stand in for subjective fit.

[Scene judgments](../recommender/scene_judgments.csv) are frozen AI estimates based on song identities and the review cues, without listening or user ratings. The initial pool combined the top ten of both methods under both profiles, deduplicated by recording and displayed in catalog ID order without system names or ranks. Grade 0 means weak or unsupported fit, 1 means plausible and 2 means strong. The ideal ranking for these queries is limited to judged, eligible tracks. Assessments are subjective and may miss valid interpretations.

Use `--review` to inspect recordings locally. The file keys are truncated SHA-256 hashes of title, artist and album, so no listening history or catalog export is required. When a new candidate appears, the runner prints its key and identity. Review new candidates under the same rubric and append their grades before rerunning. Freeze existing grades across algorithm comparisons. Use a fresh set of queries and independent listeners to measure generalization.

Read `ndcg.json` under `guest.ndcg10` and `simulated.ndcg10`. Groups include `all`, `lookups`, `scenarios`, `metadata` and `open`. Each row contains returned IDs, relevance grades and scores for both methods.

### Repeated-request latency

Start Spring, Redis, MySQL and the recommender with a provider configured. The [cache benchmark](../recommender/benchmark_cache.py) sends ten anonymous natural-language queries from the same file to the local Java HTTP endpoint. It can consume provider credits and send candidate metadata to the configured provider.

1. Warm the local service with a direct Jazz lookup. Use a persistent connection and a unique reference per query to force a fresh Redis key without deleting other entries.
2. Measure the entire first HTTP request. For each successful agent result, issue three identical requests and require cache hits with identical song IDs, order and reasons.
3. Compute the median of the paired misses. For hits, compute the median within each triple, then take the median across queries. The p95 values similarly use one value per query. Fallbacks and local-only responses are recorded separately and never enter the paired comparison. Zero valid pairs prevent publication.

`cache-benchmark.json` records the model, paired count, fallback count and raw timings. Repeat the benchmark after changing the cache, provider, request path or catalog. Timings include local HTTP, Java, SQL, Redis and any uncached Python or model work. They exclude browser rendering and audio startup. This sequential workload measures the benefit of repeating the same request. It does not measure production traffic or concurrent throughput.

For a short [HTTP check](../recommender/smoke_http.py) without provider calls, run `& $python -B recommender\smoke_http.py` with local media storage online. It checks guest and genre requests, media headers, validation and access control, then prints the result without creating another report.

## Automated delivery

See the [release and preview guide](delivery.md) for event triggers, artifact verification, the isolated Compose stack and recovery. The [workflow](../.github/workflows/ci.yml) uses disposable services, synthetic records and generated audio. The 100-query benchmark and paid provider measurements remain local. CI checks the case structure, metric implementation and report integrity without copying a personal catalog.

## Before deployment

1. Choose a staging host, two site origins and a TLS gateway. Route /api to the Java service after stripping the prefix. Configure listener history fallback to index.html. Serve Studio separately. Use a publicly reachable HTTPS artwork and audio origin. Replace any localhost URLs stored in production data.
2. Switch legacy password hashing to a salted password KDF, provision a persistent private JWT_SECRET, restrict CORS and provision production secrets through a secret store. Keep the real database, mail and storage credentials out of the frontend bundle.
3. Provision MySQL, Redis, the media bucket and private FastAPI service. Install the Python dependencies in the release root virtual environment. Start the JAR in the server directory. Apply each migration once using an account with DDL rights and use a separate runtime account. Verify authority to distribute each recording before making it public.
4. Run browser smoke checks for sessions, artists, playlist visibility, media byte ranges and discovery. Monitor error rates and latency. Test application rollback and database recovery before enabling automatic production deployment.

No hosting target, production credentials or production release step are configured by this workflow.
