# Artist profiles

## Artist directory

The listener browses credits from the playable catalog. An artist row can describe a solo act, group or collaboration. A music library export may also list artists with no imported songs yet. Those pending recordings stay outside the public directory. Two names can refer to the same musician. The importer retains the original credits and can reuse an image without duplicating its bytes.

The client submits the same name, country and type when searching or changing pages. Filters reset the page. The server orders by name and ID. Country comes from distinct populated values in the catalog, using the legacy area field. A missing country is visible under All countries. A joint credit does not have to inherit the first contributor's country.

## Matching

[The photo worker](../tools/artist_photos.py) looks up an exact English Wikipedia title and common musician qualifiers using [PageImages](https://www.mediawiki.org/wiki/Extension:PageImages). It excludes disambiguation pages and ambiguous matches. For an automatic match it uses a Wikidata item and checks the description for a music-related subject. Unique country claims can supply an origin. These checks reduce mistakes but cannot guarantee identity. Manually verify ambiguous profiles in Studio.

A local override file at `.local/artist-map.csv` is optional. It has columns `name,title,country,type`. Use the exact credit as name and a verified article as title. A blank title deliberately disables image lookup for the credit. Use Male, Female, Group or Collaboration for an explicitly classified type. Keep the file private. For a corrected entry, set its profile's checked_at to NULL with a scoped database update before the next scan.

The worker reads [Commons image metadata](https://www.mediawiki.org/wiki/API:Imageinfo), including author, license and source revision date. Only JPEG or PNG thumbnails with supported attribution metadata are accepted. An old or missing lead photo prompts a second pass through the same Wikidata item's P18 images and German, French and Japanese Wikipedia pages. Unrelated items and obvious logos are excluded. A recent lead photo takes precedence. A replacement must be newer than the currently stored source revision. This date measures the file revision, not when the photograph was taken.

The image is stored by content hash in MySQL. Artist detail shows a link to the source file, creator and license when present. Keep the [Commons attribution](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) with each photo. If no suitable image is found, the previous picture or initials remain. A manually uploaded image takes priority.

## Scheduling

[The server](../server/src/main/java/com/discovify/service/ArtistPhotoRefresh.java) starts a background scan at application readiness and queues scans after a song is created or reassigned in a committed transaction. A minute-level database check picks up external imports. No remote query runs on a catalog read. A single worker per process and a MySQL advisory lock coordinate refreshes. A failed fetch leaves the entry eligible for retry.

A new credit becomes eligible when it has a song and no check date. A file crossing three calendar years is checked once. If no newer file exists, the last check date prevents a new request on every restart. Previously checked profiles become eligible again after three years. This also handles musicians with only archival photos.

The default directory is the parent of the server working directory. Override `artist.root` or `artist.python` if necessary. The worker uses the project virtual environment, the private server/application-local.yml database settings and PUBLIC_API_BASE for artwork links. Permit outbound HTTPS to Wikipedia, Wikidata and Wikimedia. Only artist identity and media metadata are used in lookups.

To run a due-only refresh directly from the repository root, use

```ps
.\.venv\Scripts\python.exe -B tools\artist_photos.py
```
