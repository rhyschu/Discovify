# How Discovify fits together

[Listener guide](../README.md) · [Local setup](setup.md) · [Playback](playback.md) · [Discovery](discovery.md)

A song appears in three different forms. The private import inventory describes a requested recording. The application catalog describes a song that the player can present. The media store holds its bytes. Keeping these identities separate explains why importing thousands of titles can yield a much smaller playable library.

## Runtime boundaries

```mermaid
flowchart LR
  U[Listener browser] -->|JSON| J[Spring Boot API]
  A[Studio browser] -->|JSON and uploads| J
  U -->|GET and Range| M[MinIO]
  U -->|GET artwork| J
  J -->|SQL| D[(MySQL)]
  J -->|Sessions and caches| R[(Redis)]
  J -->|Audio and song covers| M
  J -->|Candidate catalog and signals| P[Python recommender]
  P -->|Optional ranking| L[Configured model]
  X[Local XML and MP3 files] --> I[Catalog tools]
  I --> D
  I --> M
```

| Directory | What runs there | Ownership |
| --- | --- | --- |
| [client](../client/src) | Vue listener UI, Pinia and the browser audio element | Queue, player controls, library pages, requests and feedback |
| [admin](../admin/src) | Separate Vue management UI | Operator forms, uploads and catalog counts |
| [server](../server/src/main/java/com/discovify) | Spring Boot, MyBatis-Plus, JDBC and Redis integration | Authentication, authorization, authoritative IDs, API responses and uploads |
| [recommender](../recommender) | FastAPI, scikit-learn and LangGraph | Candidate ranking over the request supplied by Java |
| [tools](../tools) | Operator-run Python commands | Inventory reconciliation, MP3 ingestion, genre refresh and demo data |

The HTTP recommender does not need the Spring database password. The offline evaluator and catalog tools read local database settings through the [connection helper](../recommender/database.py). Keep them out of the web request path.

## Three paths worth tracing

### 1. Browse and play

A library page sends `POST /song/getAllSongs` with the page, filter and sort fields. [SongServiceImpl](../server/src/main/java/com/discovify/service/impl/SongServiceImpl.java) delegates the joined song and artist query to [SongMapper](../server/src/main/java/com/discovify/mapper/SongMapper.java). It uses the full joined query for the page count. The SQL supports a fixed set of sort fields with title and ID as tie breakers. For a signed-in user the service marks liked songs.

A row contains an audio URL. Clicking the title gives the browser that URL. The browser fetches audio directly from the media origin. A healthy JSON response therefore establishes neither object availability nor decoder support. See [playback](playback.md) for the separate checks.

### 2. Ask for recommendations

The listener sends an intent, possibly empty. [DiscoveryController](../server/src/main/java/com/discovify/controller/DiscoveryController.java) resolves identity from the request. [DiscoveryService](../server/src/main/java/com/discovify/service/DiscoveryService.java) reads the playable catalog and user signals, checks Redis, then calls Python on a miss. Python returns ordered song IDs and reasons. Java looks up each ID in its own catalog and attaches media URLs. The model cannot introduce an external audio URL through the ranking response.

### 3. Import media

[The importer](../tools/library.py) reads an exported file, reconciles its persistent IDs and matches locally supplied recordings. It uses the MinIO client to upload media and SQL to create catalog rows. It does not issue HTTP requests to Spring. That means application-layer cache eviction does not run during an import. Read [the sync guide](library.md) before refreshing a live catalog.

## Data ownership and keys

| Store | Records | Main relationships |
| --- | --- | --- |
| MySQL inventory | `tb_library_track` | One exported persistent ID per row. `song_id` is nullable and becomes null on catalog deletion. |
| MySQL catalog | `tb_artist`, `tb_song`, `tb_recording` | Each song points to an artist. The optional recording row is keyed by song ID and stores provenance, a unique SHA-256 when available, source genres and scores. |
| MySQL genre index | `tb_style`, `tb_genre` | A label name has an ID. A song can link to several style IDs. The ordered display string lives on the song. |
| MySQL collections | `tb_playlist`, `tb_playlist_binding` | A playlist names a set of song IDs. Bindings have no position column. Do not infer a curated playback order from insertion order. |
| MySQL identities | `tb_user`, `tb_admin` | Separate listener and operator records. Role permissions are applied by the API. |
| MySQL activity | `tb_user_favorite`, `tb_comment`, `tb_feedback`, `tb_listening_event` | Favorites and comments distinguish songs from playlists. A listening event is unique per user and event ID. |
| MySQL images | `tb_banner`, `tb_artwork` | A banner record holds its display URL and status. Artwork rows hold MIME type and bytes under a UUID. |
| MinIO | `songs/`, `songCovers/` | The song stores the audio URL and optional cover URL. Direct reads use the browser-facing origin. |
| Redis | Session tokens, email codes, cache entries | Temporary state. Expiry and eviction affect sign-in and cache hits, while SQL remains the catalog authority. |

See the [base schema](../server/sql/discovify.sql), [event table](../server/sql/migrations/002_listening_events.sql) and [inventory migration](../server/sql/migrations/003_library.sql). A column that contains a URL is not a foreign key to the object store. Deleting an SQL row cannot, by itself, remove an object.

## Failure boundaries

| Symptom | First check | Reason |
| --- | --- | --- |
| Library loads, playback stalls | Fetch the track URL from the listener's device | Audio bytes travel separately from the API. |
| Audio works, artist avatars fail | Request the artwork URL from Spring | Most image bytes are in MySQL. |
| Guests receive tracks, signed-in users see no suggestions | Compare available songs with the exclusion set | A small catalog can be exhausted. |
| Only metadata ranking works | Inspect Python health, the shared token and provider configuration | The provider is optional. Java and Python each have fallback behavior. |
| A new import is visible in SQL but an old list survives | Check the affected cache namespace and browser queue | A direct SQL import bypasses Spring cache annotations. |

## Scaling boundary

Direct media reads keep audio bandwidth away from the Java API. The discovery path still loads the complete catalog, builds a request and computes a cache key before checking Redis. Python accepts up to 10,000 catalog entries per request. At larger sizes, move candidate retrieval behind a versioned catalog index, send a bounded candidate set for ranking, and recheck eligibility in Java. These are possible extensions. The current service sends the catalog on every uncached request.
