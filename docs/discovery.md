# How Discover ranks individual songs

[System map](architecture.md) · [Listening signals](playback.md) · [Evaluation](verification.md)

Discover returns up to ten songs that can be resolved against this installation's catalog. It uses metadata and listener signals to select candidates. An optional model can reorder that set when a listener enters a request. External music sources, private XML files and arbitrary web searches are outside the ranking path.

## 1. Construct a bounded request

The [client](../client/src/api/system.ts) calls `POST /song/discover` with a required string of at most 200 characters. An empty string requests the default mix. For listeners with no history and an empty request, the optional integer `mix` selects one of four daily mixes (0–3, default 0). The client advances it on **Refresh selection**. Java computes `mix_seed = 4 × UTC epoch day + mix` for those requests and uses zero otherwise. This keeps the four variants cacheable and prevents the date from invalidating personalized results.

```json
{"intent":"Acoustic folk from different artists"}
```

[DiscoveryController](../server/src/main/java/com/discovify/controller/DiscoveryController.java) accepts guest requests. [DiscoveryService](../server/src/main/java/com/discovify/service/DiscoveryService.java) treats an absent token as guest access. A supplied token must exist in Redis, parse successfully and identify a listener. An expired or invalid token yields an authentication error. The request cannot choose another listener's ID.

Java loads songs with a nonempty audio URL and orders them by ID. This is a database eligibility check. Java does not download every object to verify its current status. For an authenticated listener, it also reads the following data.

| Signal | Scope | Use |
| --- | --- | --- |
| Song favorites | Up to 300 latest favorite rows, supplied at age zero | Strong preference and exclusion from suggestions |
| Qualifying listens | Up to 500 events from the past 90 days | Decayed preference, with listens less than seven days old excluded from the output |

A liked song can strongly influence which artists appear while being absent from the final mix. Exclusion applies to the retrieved event window. An older listen can still influence preferences after the seven-day exclusion expires.

## 2. Check the result cache

Java sends IDs, titles, artists, albums and genres to Python along with events, intent and a limit of ten. Ages are rounded down to whole days. The request excludes audio URLs, credentials and raw user account fields.

The Redis key is `discovify:discover:v3:<userId>:<sha256 of serialized payload>`. Guest requests use the null user marker. A successful non-fallback response can be reused for five minutes. On a hit the API still queries SQL, constructs the payload and maps the returned IDs to current rows. The cache avoids Python and provider latency. It does not remove the catalog scan.

Changing a favorite, a daily age bucket, a catalog metadata field or the intent can change the digest. Model name and ranking code version are absent from the serialized payload. During a rollout, allow old responses to expire or version the cache deliberately. A cache-read failure can fall through to a fresh ranking. Authentication separately depends on Redis.

## 3. Build the profile and retrieve candidates

[retrieval.py](../recommender/retrieval.py) computes an event contribution of `base × 2^(-age_days / 14)`. A favorite uses base 3 and a listen uses base 1. A 14-day-old listen contributes 0.5. Contributions to a single song are capped at 6, then added to its artist and each genre. Events outside the supplied catalog do not contribute.

For an empty request without usable history, the service skips text indexing. It groups eligible songs by credited artist, shuffles the groups and the tracks in each group using the seed, and takes one track per artist per round. It stops at 40 tracks or when the groups are empty. This spreads exposure across artists even if one artist has many recordings. Mixes can share tracks. Retrieval also uses this selection method if all four channels are empty and there is no exact match.

The index uses character TF-IDF features from title, artist, album and genres. Character spans of two through four with word-boundary padding support mixed-language text without a separate tokenizer. The index keeps up to 20,000 features. A process-local LRU cache holds up to four indexed catalog tuples.

| Channel | What it measures | Weight |
| --- | --- | --- |
| Profile text | Dot product with the listener's weighted metadata centroid | 1.0 |
| Artist | Accumulated weight of this artist | 1.0 |
| Genre | Sum of preference weights for the song's genres | 0.7 |
| Intent | Text overlap with the current request using the same index | 1.5 |

Each channel ranks eligible positive scores and contributes up to 60 results. Weighted reciprocal rank fusion adds `channel weight / (60 + rank)` using one-based ranks. A song ranked first by intent and third by artist receives `1.5 / 61 + 1 / 63` from those channels. The formula combines rankings on different scales.

[Intent matching](../recommender/intent.py) runs before truncation. It normalizes punctuation, common accents and mixed-script word boundaries. Exact names are checked in artist, genre, title and album order. An artist and a song title together can distinguish versions. A bounded spelling comparison can recover a single plausible artist or title. Multiple competing corrections go back to normal ranking.

A request can contain an artist, genre, exclusion or reference to another artist. Recognized exclusions remove tracks before ranking, including collaborations with a matching credit. For a request for another band like an artist, that artist's most common primary genre is a coarse similarity signal. If the requested category has enough eligible tracks to fill the mix, the ranker limits the model to that pool. Smaller groups are prioritized locally and other eligible songs may fill the remaining places. Free text can be ambiguous. An unrecognized exclusion can even be interpreted as a positive artist request.

A primary genre match adds 0.0125 to the score. A matching secondary label still qualifies the track. For calm or lively requests, an optional local activity index adds up to 0.025 according to how slowly or quickly the spectrum changes. Missing values are neutral when the index is present. Neither the model nor the ranker can infer the meaning of the lyrics from this feature.

For each of the best 60 candidates the next selection uses `adjusted score / (1 + penalty × prior selections for this artist)`. The penalty is 1.2 for an empty request with at least two artists in the history, and 0.6 otherwise. Requested matches precede other tracks. Lower song ID breaks ties. The first 40 become the model's candidate pool.

### Optional audio index

With MySQL and local MinIO running, use the [genre tool](../tools/genres.py) from the project root. Supply `--ffmpeg` with an executable path when needed.

```ps
.\.venv\Scripts\python.exe tools/genres.py --activity-only
```

This mode uses the existing 24-second excerpt decoder. It keeps the median positive spectral change across frames in `recommender/data/activity.json`, alongside recording identifiers. It leaves SQL rows and media unchanged. An incomplete run preserves the previous index. The service reads it lazily, normalizes values by catalog percentile and checks ID, title, artist and album before using a value. Refresh the index and restart the recommendation service after importing or replacing recordings. Existing Redis responses may take five minutes to expire. The index is optional and local to each deployment. It does not measure BPM or provide validated mood labels.

## 4. Decide whether to call the model

[agent.py](../recommender/agent.py) implements this graph. The public path calls a configured model only for a nonblank request with candidates and no eligible direct match. An exact match stays in the local ranking, so the model cannot displace it. The offline [retrieval benchmark](verification.md#offline-retrieval-quality) stops before this model step.

```mermaid
flowchart TD
  P[Profile] --> R[Retrieve up to 40]
  R -->|Configured model and free text without an eligible exact match| A[Rank with bounded tools]
  R -->|Otherwise| C[Content ranking]
  A --> V[Validate structure and IDs]
  V -->|Valid| S[Use selected IDs]
  V -->|Eligible error, once| F[Return validation feedback]
  F --> A
  V -->|Repeated or ineligible error| D[Fall back to retrieval]
  C --> J[Java checks eligibility and attaches media]
  D --> J
  S --> J
```

The initial model context contains the policy, requested count, raw intent, the eight highest-weight artists and genres each, candidate IDs, titles, artists, genres, scores, any applicable activity percentiles and the output schema. A repair attempt adds validation feedback. Tool observations can include album and genre metadata. The model receives no account credentials, raw audio, XML file or direct database handle.

| Exchange within a ranking attempt | Allowed action |
| --- | --- |
| First | The provider request selects `search_candidates`. It performs a case-insensitive substring search across candidate title, artist, album and genres and returns at most eight matches. |
| Second | The provider may finish or request more evidence. `lookup_candidate` returns a matching candidate by positive integer ID. An unknown ID yields no match. |
| Third, if needed | Tool selection is disabled and a final ranking is expected. Another tool call triggers a budget error. |

The prompt requests one tool per round. Parallel tool calls are disabled. The executor processes at most the first four calls in a response, returns errors for excess calls and rejects a batch above 16. A tool trace is required before accepting the final output. A trace alone does not guarantee a relevant match. Neither tool can add an external song or change the catalog.

## 5. Validate and recover

[schemas.py](../recommender/schemas.py) forbids extra fields. Each recommendation needs a strict positive integer ID and a reason of 1–180 characters. The graph also checks the exact expected count, uniqueness and membership in the candidate set. These checks cannot establish that every explanation is accurate.

An eligible error allows one repair attempt. Errors whose codes begin with `model_HTTP` skip that retry. A graph timeout recomputes the deterministic ranking. The provider timeout defaults to 10 seconds and is clamped to 1–12 seconds. The graph's time budget is one second longer. A repair shares that overall budget.

[FastAPI](../recommender/app.py) checks `X-Service-Token`, admits up to four active requests per process and waits up to 50 ms for a slot before returning 503. Input limits include 10,000 catalog entries and 1,000 events. Java uses a one-second connection timeout and a 14-second request timeout. If Python is unavailable, Java still has the eligible SQL rows.

Java drops missing, duplicate and excluded IDs, then attaches current media and display fields. When the user provided an intent, Java preserves a short list returned by Python to respect exclusions. For blank requests or when the whole Python service is unavailable, a first fill pass favors different artists among the additions. This SQL-only fallback cannot interpret text exclusions. A second pass allows repeats of an artist. Both avoid repeated IDs. When only three songs qualify, returning three is valid. A fallback result is left out of the result cache.

## Interpret the response

| Field | Meaning |
| --- | --- |
| `songs` | Current catalog rows and short recommendation reasons |
| `mode` | `content` for deterministic selection, `agent` for accepted model ranking, `fallback` for recovery |
| `cached` | Java found an existing ranking response in Redis |
| `personalized` | Java loaded at least one event. This does not establish that an event changed the order. |
| `elapsedMs` | Time inside Java's discovery method, excluding browser rendering and audio startup |

When debugging unexpected results, compare eligibility, intent and the exact catalog before adjusting prompts. A missing recording cannot be recovered by a reranker that only sees the supplied candidates.
