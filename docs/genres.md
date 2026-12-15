# Multi-label genres

[Library import](library.md) · [Discovery](discovery.md) · [Studio](studio.md)

The first pass uses export metadata and works even for pending tracks. A second, optional pass compares audio from playable recordings. These stages share a vocabulary and a label-selection rule. Their weights describe relative evidence within a song. They have no calibration as probabilities of genre correctness.

## Vocabulary and metadata

[tools/library.py](../tools/library.py) defines 21 display values in `STYLES`, including `Other`. `GROUPS` maps alternate spellings and market labels to broader categories. For example, Mandopop and K-pop map to Pop. House maps to Dance and can also receive Electronic. The original string remains in `tb_library_track.raw_genre`.

The index counts recognized raw tags by normalized artist and by artist plus album edition. It does not learn from other inferred labels. When an entry lacks a direct mapping, the system tries album evidence before artist evidence.

| Source of primary label | Requirement |
| --- | --- |
| Direct | Recognized normalized raw genre |
| Album | The winning tag has at least two votes and at least 80% of recognized votes for the artist and album |
| Artist | The winning tag has at least four votes and at least 80% of recognized votes for the artist |
| Unknown | No qualifying primary label leads to `Other` |

A known primary tag receives weight 1.0. Album evidence contributes 0.32 distributed in proportion to votes when a named album has at least three recognized votes. Artist evidence contributes 0.38 when there are at least four. Some mappings add 0.65 for a related style. For example, Hard Rock can also receive Rock.

## How the number of tags is selected

The `choose` function drops unknown and nonpositive weights, normalizes the rest and sorts by descending weight. Alphabetical order breaks ties. It keeps the leading tag, then stops once the running mass reaches `top_p`, default 0.83, or the next tag has less than 0.12 of the total. With no eligible tag it returns `Other` alone.

| Example normalized weights | Displayed genres | Reason |
| --- | --- | --- |
| Pop 0.88, Dance 0.12 | Pop | The first label already covers the target. |
| Rock 0.59, Alternative 0.28, Pop 0.13 | Rock, Alternative | The first two total 0.87. |
| Folk 0.71, Pop 0.11, Rock 0.10, Country 0.08 | Folk | The evidence floor stops weak additions even below the target. |

A higher `--top-p` can include more credible labels. It cannot force padding to a fixed number.

## Correct a metadata assignment

The optional private file `.local/genre-overrides.csv` uses one row per persistent ID. Use exact tag names from `STYLES`. Quote any comma-separated list. The source column is an operator note. The parser reads the first two fields by name.

```csv
persistent_id,tags,source
0123456789ABCDEF,"Alternative,Rock",Reviewed release notes
```

The example ID is fictional. Invalid or repeated IDs, unknown tags and `Other` abort the import. Repeated labels within one row are removed in order. A curated row replaces the inventory prediction during sync. An ordinary sync only updates existing song tags for selected prior tag sources. It can leave previous audio-based tags intact. An audio refresh uses the inventory labels as evidence and can change the playable song's displayed labels.

## Acoustic refresh

With the local services running and FFmpeg on PATH, preview from the repository root. Supply `--ffmpeg` with a trusted executable path if necessary.

```ps
$python = '.\.venv\Scripts\python.exe'
& $python tools\genres.py --top-p 0.83 --workers 3
```

[tools/genres.py](../tools/genres.py) reads each playable MP3 from the configured `MEDIA_BASE` under `songs/`. It rejects unexpected origins, redirects, nested keys and files larger than 64 MiB. It fetches the object before decoding a short window. Worker count ranges from one to eight. More workers increase memory and network use even when the excerpt length stays fixed.

1. Decode up to 24 seconds beginning at the earlier of 35 seconds and 28% of the track duration. FFmpeg produces mono 12 kHz floating-point samples. A decoding failure with an ID3 header triggers a second attempt with the MP3 format specified.
2. Apply a Hann window to 1,024-sample frames with a 512-sample hop. Drop very quiet frames and reject silent or excessively short excerpts.
3. Measure relative spectral energy across 16 frequency bands. The mean and standard deviation per band provide 32 values. Four percentiles of positive spectral change add four more, for a 36-value vector.
4. With at least 13 successfully decoded songs, standardize features across the collection and find 12 nearest other songs. Smaller catalogs use metadata only. This method compares local sounds and does not call an external classification service.
5. Build metadata weights from linked inventory labels or stable source labels. The first tag receives 1.0 and additional tags receive 0.56 each. Album votes contribute 0.55 with at least two votes. Artist votes contribute 0.35 with at least four.
6. Each neighbor contributes in proportion to `1 / max(0.25, distance)`. Require at least three supporting neighbors for a label. Discount common labels by dividing votes by the number of anchors containing the label raised to 0.4. Distribute 0.42 additional weight when metadata exists, or 1.0 when it does not. Apply the same top-p and floor rule.

A small or highly repetitive catalog offers limited evidence. Twelve near duplicates can overwhelm a minority style. When assessing accuracy, compare against independently reviewed labels and separate tracks by artist or album across evaluation splits.

## Commit and inspect

After checking failed IDs and the number of changed rows, repeat with `--apply`.

```ps
& $python tools\genres.py --top-p 0.83 --workers 3 --apply
```

The refresh takes the same MySQL named lock as library sync. It reads the snapshot, releases the initial SQL transaction and decodes outside the write transaction. Any failed decode blocks the apply. Before writing, it locks each song row and checks that its style and media URL still match. A concurrent edit aborts the run.

The output spans `tb_song.style` for ordered display, `tb_genre` for indexed membership and `tb_recording.tag_source` plus `tag_scores` for evidence. Source labels are kept separately to limit feedback from earlier runs. Inspect one example with a read-only query.

```sql
SELECT s.id, s.name, s.style, r.tag_source, r.source_genres, r.tag_scores
FROM tb_song AS s
LEFT JOIN tb_recording AS r ON r.song_id = s.id
ORDER BY s.id
LIMIT 10;
```

A tag refresh does not regenerate playlists. A list assembled earlier retains its existing song bindings. Refresh affected caches or wait for expiry before comparing the UI to a direct SQL result.
