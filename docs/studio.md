# Studio, identities and artwork

[Setup](setup.md) · [Library import](library.md) · [Genre rules](genres.md) · [Release checklist](verification.md)

Studio is a separate Vue application for managing the same catalog that listeners see. It calls the Spring API. A change in Studio can affect listeners immediately, after a cache expires or when a listener selects a new queue.

## Identity and roles

[WebConfig](../server/src/main/java/com/discovify/config/WebConfig.java) lists public routes. They include catalog browsing, artwork reads, account entry points and Discover. Other routes pass through [LoginInterceptor](../server/src/main/java/com/discovify/interceptor/LoginInterceptor.java). The interceptor checks the token in Redis, verifies its claims and checks the role against the request path. Hiding a control in the browser is insufficient access control.

| Identity | Typical action | Storage |
| --- | --- | --- |
| Guest | Browse, request a general mix and play readable audio | No listener account required |
| Listener | Like songs and playlists, comment, send feedback and record qualifying plays | `tb_user` with related activity rows |
| Operator | Maintain the catalog, accounts and presentation through management routes | `tb_admin` and the `ROLE_ADMIN` path policy |

[UserServiceImpl](../server/src/main/java/com/discovify/service/impl/UserServiceImpl.java) keeps email verification codes for five minutes. Listener and [admin](../server/src/main/java/com/discovify/service/impl/AdminServiceImpl.java) login handlers store session tokens for six hours. A token missing from Redis can require sign-in again even if its signed claims can still be parsed. Treat Redis contents as private.

Studio accepts the single username `admin`. The listener signs in by email with the same password. The privileged identity is a restricted foreign key to that account. Studio registration is closed. Account management rejects deleting, disabling, or renaming the administrator or changing the reserved email. The local initializer stores the generated password in the ignored demo credentials file. Keep that file private. The current application still uses legacy MD5 password digests and an embedded token signing key. Replace both and restrict CORS before internet deployment.

## Create or change a recording

[AdminController](../server/src/main/java/com/discovify/controller/AdminController.java) separates metadata from file operations. For a new song, establish the artist first, then create the song and upload media for its ID.

| API | Responsibility |
| --- | --- |
| `POST /admin/addArtist` | Create an artist record |
| `POST /admin/addSong` | Add song metadata |
| `PUT /admin/updateSong` | Revise song metadata |
| `PATCH /admin/updateSongAudio/{id}` | Upload multipart `audio` with a `duration` value |
| `PATCH /admin/updateSongCover/{id}` | Upload a multipart `cover` |
| `DELETE /admin/deleteSong/{id}` | Run the service's song deletion path |

A song row can exist before its audio upload completes. If upload fails, inspect the existing row and retry the missing operation. Creating another row can leave duplicates. The listener table skips entries without enough playback data. Discover filters out missing audio URLs. Neither check verifies a remote object before the listener clicks.

The [media service](../server/src/main/java/com/discovify/service/impl/MinioServiceImpl.java) writes audio and song covers with UUID-prefixed, sanitized filenames. The [batch importer](library.md) uses digest-based names and stores provenance. The two paths can coexist. A manual replacement may invalidate the old recording hash and source notes. Check them before the next reconciliation. Spring's multipart configuration allows up to 100 MB per file and request. The optional acoustic tagger imposes its own smaller limit.

For an audio replacement, the controller uploads the new file first. The song service then removes the previous object before updating the SQL row. These operations cross two storage systems. A failed request can leave an orphan or a broken reference. Before deleting an object, check all references and the intended bucket. Database deletion alone cannot recover the old bytes.

## How images are served

| Image | Location | Read path |
| --- | --- | --- |
| Shared [album artwork](library.md#attach-album-covers-to-existing-tracks) | `tb_artwork` | `GET /artwork/{id}` |
| Optional embedded or Studio-uploaded song cover | MinIO `songCovers/` | Direct browser request |
| Listener or artist avatar | `tb_artwork` | `GET /artwork/{id}` |
| Playlist cover or banner | `tb_artwork` | `GET /artwork/{id}` |

[ArtworkStore](../server/src/main/java/com/discovify/service/ArtworkStore.java) recognizes four artwork categories. User uploads must be nonempty, at most 5 MiB, recognizable as JPEG, PNG or GIF and within 25 million pixels for the checked image. An arbitrary SVG upload is rejected. The local [art generator](../tools/art.py) can generate SVG artwork directly using palettes, geometric motifs and escaped labels.

[ArtworkController](../server/src/main/java/com/discovify/controller/ArtworkController.java) resolves the UUID, returns the stored MIME type and bytes and sets a public 24-hour cache lifetime, a sandbox content policy and `nosniff`. A missing UUID yields 404. If avatars disappear after a hostname change, inspect the stored artwork URL and `PUBLIC_API_BASE`.

## Playlists, counts and cached views

The 004 migration assigns preexisting playlists to the owner and publishes them. Studio creates public playlists for that same user. Studio list, update and delete operations are scoped to its own collections.

Signed-in listeners use `GET /playlist/mine`, `POST /playlist/mine`, `PUT /playlist/mine/{id}` and `DELETE /playlist/mine/{id}`. The API takes the owner from an active Redis-backed session. The editor starts private and sends an explicit `published` flag. An omitted song list preserves tracks on edit. An empty array removes all tracks. Edits lock the owner’s row and commit the metadata and deduplicated song IDs in one transaction.

Public browsing, playlist suggestions, genre counts and offline exports exclude private playlists. Shared detail links check ownership inside the SQL read. The favorites query checks the current visibility each time, so an old favorite cannot expose a newly private playlist. Private links and editing rights are separate from access to the underlying songs, which remain in the shared library.

A playlist has a title, optional style, description and cover URL. `tb_playlist_binding` associates songs with playlists. The binding has no ordering field. A listener can favorite a playlist separately from its songs. Discovery reads song favorites, so adding a playlist to favorites does not automatically treat each member as a liked track.

[CatalogController](../server/src/main/java/com/discovify/controller/CatalogController.java) serves `/catalog/genres` using song-to-style bindings and playlist style counts. A multi-label song can contribute to several categories. Adding the category counts can exceed the total number of songs.

[RedisConfig](../server/src/main/java/com/discovify/config/RedisConfig.java) configures a six-hour Spring cache under `discovify::library-v3::`. Individual features can use separate time limits. The [discovery response cache](discovery.md) lasts five minutes. After a direct database change, inspect the relevant namespace and browser state before invalidating entries. Clearing an entire Redis database can also invalidate login sessions.

## One-time local demo initialization

**Destructive operation for an empty or disposable sample database only.** [tools/studio.py](../tools/studio.py) clears demo-related users, administrators, activity, playlists, banners, genre bindings and styles before seeding. It checks account counts and sample markers, but those checks cannot guarantee an installation is disposable. Normal imports never need this option.

On a new isolated installation, supply at least one playable recording first. Preview the sample generation before deciding whether to apply it.

```ps
.\.venv\Scripts\python.exe tools\library.py .\.local\Library.xml --init-demo
```

Only on the intended disposable instance, repeat with `--apply` to persist the sample. A private `.local/demo-accounts.csv` is created with representative logins. It contains plaintext credentials. Keep it out of version control, screenshots and support messages.

- The generator creates one administrator and 48 synthetic listeners. New, casual, regular and disabled describe different fixture behaviors. They are not four additional server roles.
- New and disabled accounts do not receive seeded favorites. Casual and regular listeners receive different amounts, capped by the available catalog. Comments and favorites are synthetic.
- For each configured genre with at least five songs, playlist construction favors tracks that appear in fewer collections, then primary-tag matches. It limits repeats by an artist and relaxes that limit as necessary. It rejects duplicate membership sets. A very small catalog falls back to a starter mix and eligible album collections.
- Below 25 songs the generator uses small-catalog banners. Larger catalogs select banners for represented genres. New XML exports do not rerun the demo initializer. Edit existing collections through Studio as the catalog grows.

## Expand an existing local demo

Once the library contains at least 25 playable recordings, run the [audio genre refresh](genres.md) first. Preview additions from the repository root.

```ps
.\.venv\Scripts\python.exe tools\studio.py
```

Repeat with `--apply` to commit. The command requires the local demo credentials file, a listener table containing only sample identities apart from the administrator and the catalog sync lock. It skips existing playlist titles, identical track sets and banners with matching artwork keys. It preserves accounts, passwords, favorites and existing collections.

When new collections are created, active sample profiles can leave synthetic comments on those collections and on up to 105 tracks without comments. These fixtures are for a private demo. Exclude them from engagement measurements. Running the command again against an unchanged, fully populated demo adds nothing.
