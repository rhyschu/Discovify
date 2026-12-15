# From an exported library to playable recordings

[Setup](setup.md) · [System map](architecture.md) · [Genre rules](genres.md) · [Studio](studio.md)

[tools/library.py](../tools/library.py) reconciles a private list of desired recordings against the catalog. It can also ingest a directory of supplied MP3s. An XML export carries metadata and can refer to files on another machine. The XML alone cannot reconstruct audio.

The importer normalizes the localized artist credit 艾薇儿 to Avril Lavigne in the inventory and recording match keys. It preserves the original XML and keeps existing song and artist IDs.

## Keep three kinds of data separate

| Asset | Purpose | How to recover it |
| --- | --- | --- |
| Original XML snapshot | Full-fidelity copy of an export, potentially including local paths and listening history | Keep dated copies outside the repository. Preserve the file byte for byte. |
| `.local/Library.xml` | Replaceable working input for sync | Copy a snapshot or export the library again. |
| MySQL, MinIO and private reports | Current state of the installation | Back up SQL and objects separately. Rebuild CSVs through a successful sync. |

Keep the original export private. The importer reads the plist `Tracks` dictionary, skips podcasts, audiobooks and video entries and ignores playlist membership and listening history. It extracts persistent ID, title, artist, album, duration in milliseconds, release date and raw genre. An original filename and size can help resolve an album subtitle. A database export of this subset cannot reproduce the original XML.

## Preview a refresh

Run these commands from the root with [local settings](setup.md) in place. Preview still needs a reachable MySQL instance. It runs SQL reconciliation in a transaction and rolls back. It leaves the last committed inventory reports untouched.

```ps
$python = '.\.venv\Scripts\python.exe'
$xml = '.\.local\Library.xml'
& $python tools\library.py $xml
```

Inspect the total, pending, matched and retired counts. An unexpectedly small library can indicate that a playlist was exported instead of the entire music library. Apply only after resolving discrepancies.

```ps
& $python tools\library.py $xml --apply
```

A successful apply refreshes `.local/inventory.csv` and `.local/missing.csv` through temporary files. Both cover active inventory entries. The second lists entries whose `song_id` is null. Open the persistent ID column as text to retain leading zeros. A missing row means no current link to a catalog item. A linked row alone cannot prove the object is readable.

## Reconciliation and identity

```mermaid
flowchart TD
  X[XML export] --> V[Validate audio inventory]
  V --> K[Acquire MySQL catalog lock]
  K --> C[Compare active IDs with new export]
  C --> M[Match against catalog]
  M -->|Unique match| L[Link inventory to song]
  M -->|Missing or ambiguous| P[Leave inventory pending]
  P -->|Supplied MP3| I[Read tags and match again]
  I -->|Unique pending target| D[Check digest and copy media]
  D --> S[Write artist, song, genres and provenance]
  S --> L
  L --> A[Commit on apply, then replace reports]
  P --> A
```

1. Every imported track needs a unique 16-character hexadecimal persistent ID. The parser uppercases it and aborts on an invalid ID, duplicate or empty inventory. A persistent ID identifies a library entry. It is independent of the database song ID and the file hash.
2. The importer verifies that the selected schema is `discovify` and acquires the named lock `discovify.catalog-sync` with a one-second wait. The [audio tagger](genres.md) uses the same lock. Ordinary API writes do not acquire it.
3. Missing previously active IDs become inactive. Retiring more than 10% of the previous active set stops the sync unless the operator supplies `--allow-shrink`. Investigate the export before using that flag. Retiring an inventory row leaves the catalog item and audio object in place.
4. The importer recomputes links against current song metadata. It upserts each inventory entry, including its current tags and match method. A returning ID becomes active again. If metadata changes, a previously linked entry can become pending.
5. The application serves songs from `tb_song`. An XML sync does not automatically remove previously published songs, rebuild playlists or replace a user's favorites.

### What qualifies as the same recording?

The normal path requires a matching artist and song title with positive durations. Allow 5% of the shorter duration, with a floor of two seconds and a ceiling of twelve. A three-minute track can differ by nine seconds. Album agreement breaks ties. A different or missing album is acceptable for a unique candidate with compatible version labels.

| Check | Rule | Example |
| --- | --- | --- |
| Title and artist | Normalize Unicode with NFKC, case-fold, strip punctuation, whitespace and underscores | Prefer an exact title. A trailing remaster label or year can vary. A featured artist added to the artist string may prevent a match. |
| Album | Prefer a unique exact normalized album. Only then try the limited edition rule. | A trailing parenthesized Deluxe Edition may be stripped. Live, remix, demo, remaster and radio edit labels remain significant. |
| Original file exception | Require identical source filename and byte count, matching artist and title, duration within 250 ms and a unique match to the part of the exported album before `/` | Handles some exports that expand an album subtitle. This is a separate local-file check. |
| Ambiguity | Leave the entry pending | A search result on a compilation can be a different recording even if the performer and title agree. |

The timing window accommodates different fades and editions. Two different mixes can still pass. Conflicting version markers such as live, instrumental, karaoke or remix prevent a cross-album match. Compare the release, version and a trusted recording identifier or audio reference when available. Search ranking, a valid HTTP response and a file extension cannot verify identity.

## Add a directory of recordings

The input can come from any provider that supplies suitable files for the intended use. The importer accepts tagged MP3 files. It does not ingest a subscription cache, HTML page, preview URL, FLAC or M4A file. Renaming an extension does not convert audio.

```ps
$folder = '.\.local\incoming'
& $python tools\library.py $xml --mp3 $folder
```

The preview separates unreadable files, unmatched or ambiguous candidates, previously seen digests and potential imports. It computes checksums without uploading anything. A potential import can still fail during storage or if a file changes after preview. For an actual batch, supply a meaningful source and permission note of at most 512 characters. Use separate batches for different terms.

```ps
if (!$env:RECORDING_SOURCE) { throw 'Set the source and distribution note for this batch.' }
& $python tools\library.py $xml --mp3 $folder --rights $env:RECORDING_SOURCE --apply
```

### Optional recording manifest

For a large collection, add `--manifest <csv-path>` to the preview and apply commands. The UTF-8 CSV requires `persistent_id`, `source`, `source_id` and `sha256`. Name each staged file `<persistent_id>.mp3`. An existing link or inactive entry is skipped. The importer checks that the metadata resolves to the named ID and that the digest matches before uploading. Include the source identifier and permission note within the 512-character provenance limit. Retain the original source catalog under private storage.

A catalog can serve every listener using the same local installation while the media service remains bound to loopback. Sharing an installation with remote listeners requires a separately provisioned media origin and a review of each recording's distribution status. Never infer a distribution grant from a working URL.

### Upload sequence

The write path uses the following sequence.

1. Recursively enumerate MP3s, skipping symlink files. Mutagen reads `TIT2`, `TPE1` and `TALB` and estimates audio length. Each file competes for an active, unmatched inventory entry. A successful match consumes that pending target.
2. Compute SHA-256 over the actual bytes and check `tb_recording.sha256`. This recognizes byte-identical files. Different encodings of one performance can have different digests.
3. Require the `myminio` alias to point to a supported loopback endpoint. Upload `songs/<digest>.mp3` to `discovify-data` and verify the reported object size. Optionally upload the first supported embedded JPEG or PNG of at most 5 MiB under `songCovers/`.
4. Reuse an artist by exact name or create the artist and avatar. Write the song, genre links, source, digest and permission note, then link the inventory entry. When the library genre is unknown, a recognized ID3 `TCON` can supply the initial genre.
5. Commit SQL, then regenerate reports. A file report failure after commit can leave stale CSVs. Recheck SQL before retrying. A failed SQL transaction can leave copied objects because MySQL cannot roll back MinIO writes. Compare the exact object keys with catalog references before removing anything.

`MEDIA_BASE` controls stored media URLs and defaults to `http://localhost:9000/discovify-data`. `PUBLIC_API_BASE` controls generated artwork URLs and defaults to `http://localhost:8080`. Both must resolve from the intended browser. Changing them affects newly written URLs.

## Attach album covers to existing tracks

The player reads the existing `coverUrl` field. On Windows, the optional [artwork exporter](../tools/export-covers.ps1) reads the first image for each linked persistent ID from the local iTunes library. This step can launch iTunes. Normal playback never requires it.

```ps
.\tools\export-covers.ps1
.\.venv\Scripts\python.exe -B tools\covers.py
```

The [cover importer](../tools/covers.py) looks in the private `.local/album-import/` folder for `<persistent_id>.image`. A missing entry can be supplied manually using a verified JPEG or PNG for the same release. Check the artist, album, edition and track listing first. The importer checks the file signature and size, and preserves existing covers. Review the preview counts, then commit the additions.

```ps
.\.venv\Scripts\python.exe -B tools\covers.py --apply
```

Each distinct image is stored once in MySQL under `tb_artwork.kind = 'albums'`. The song points to `PUBLIC_API_BASE/artwork/<id>`. Changing one song retains the image while other songs still use it. The import leaves audio files untouched. After verifying the images in the browser, remove the staging copies. If an old song detail or playlist remains cached, expire only the affected catalog cache entries. Repeat the export and import for newly linked songs.

## Refresh when the collection changes

```ps
& $python tools\library.py $xml --apply --watch
```

The watcher polls every 20 seconds and waits for a changed file to be more than three seconds old. It watches one local path. Re-export the library there when the source changes. A failed pass logs the reason and can retry on a later poll. Stop it with Ctrl+C. Keep `--mp3` and `--init-demo` out of watch mode.

## Evaluate external candidates without publishing them

An external search adapter would belong before ingestion. The current importer has no downloader dependency. Keep the search step separate so an upstream outage cannot interrupt playback of existing recordings.

- Search with the title and artist only. Keep the private XML, account information and history on the operator machine.
- Treat provider IDs as source-specific. Collect the edition and album, then check for a full recording and a suitable source grant. Reject HTML, error responses, short previews and unsupported formats.
- Decode the full candidate to measure its duration. Check ID3 tags and version markers. A successful decode is useful evidence of playability. A trusted recording ID or a comparison with a known reference provides stronger identity evidence.
- Keep ambiguous matches pending. Stage eligible files locally, preview with `--mp3`, inspect the pending count and verify playback from the actual media origin after import.

The [go-music-dl project](https://github.com/guohuiyuan/go-music-dl/tree/v1.1.10) supports interactive searches across multiple sources. Its [command entry point](https://github.com/guohuiyuan/go-music-dl/blob/v1.1.10/cmd/music-dl/root.go) and [web handlers](https://github.com/guohuiyuan/go-music-dl/blob/v1.1.10/internal/web/music.go) make search and media resolution separate operations. A matching result can still lead to a preview or an unavailable stream. Keep third-party search tools outside the application runtime.
