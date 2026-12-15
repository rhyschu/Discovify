# Discovify

Discovify is a web music player for exploring a shared catalog. Start with a song you know, browse an artist’s songs, or describe what you want to hear next. Every suggestion links back to a recording in the catalog.

## Start listening

Open the listener site in your browser. On a running local installation, use [localhost:8090](http://localhost:8090). If you are setting up Discovify for the first time, follow the [installation guide](docs/setup.md).

1. Open **Library** and select a song title to play it. Change the sort field to **Artist**, **Song title**, or **Album** to browse in either direction.
2. Use the player at the bottom to pause, seek, change the volume, or move through the songs on the current page. Open the track panel for details and available lyrics.
3. Browse **Artists** or **Playlists** to start a different queue. Select the heart beside a song to save it after signing in.

## Make it yours

- **Artists** combines name search, artist type and Country. Open a profile to see the artist’s songs and the source of a credited photo. Some collaborative credits use initials.
- **Settings** lets you switch between light and dark, choose an accent and font, and change text size. These preferences stay in your browser.
- Sign in and open **Playlists → New playlist**. Search by song title and choose **Add**. A new playlist starts private. Turn on **Public** to let other listeners open it and save it to Favorites. Use **My playlists → Edit playlist** to change the selection or visibility. Only the creator can edit a playlist.

## Find your next track

Open **Discover** to see ten suggestions. If you have no listening history or likes yet, leave the request empty and use **Refresh selection** to cycle through four daily mixes. Each mix gives different artists a turn before repeating one.

Type a request into **What would you like to hear?** Try “Rock songs by different artists” or the name of an artist you enjoy. Choose **Find my mix**. For the best results, name an artist, genre, title, or album in this library.

Sign in to personalize Discover. Your likes and recent listening help shape the selection. A song you already liked or played recently can disappear from recommendations. You can still find it under **Library** or **Liked songs**. A small collection may produce just a few suggestions.

## Common questions

**Do I need a music subscription?**

You can play the recordings hosted by this Discovify installation directly in your browser. You do not need iTunes running or an Apple Music account.

**Why is a song missing?**

An imported library entry can identify a song without containing its audio. Only a recording supplied by the catalog owner can play here. Check the spelling and try searching by title.

**Why does a track appear but fail to start?**

Try another track. If just one fails, tell the catalog owner its title and artist. If every track fails, the audio server may be unreachable even when the rest of the site loads.

**What happens to my request?**

If the operator enables AI ranking, the configured provider may receive your request, summarized musical preferences and candidate metadata. Avoid entering private information. You can browse and play music without writing a request.

## For catalog owners and developers

- [Set up and run Discovify](docs/setup.md)
- [Follow a request through the system](docs/architecture.md)
- [Import recordings and refresh an exported library](docs/library.md)
- [Understand and adjust multi-label genres](docs/genres.md)
- [Trace browser playback, queues and listening events](docs/playback.md)
- [Understand retrieval, AI ranking and fallback](docs/discovery.md)
- [Manage accounts, media and playlists in Studio](docs/studio.md)
- [Understand artist matching and photo refresh](docs/artists.md)
- [Verify a change and prepare a release](docs/verification.md)
- [Run a release preview and follow a deployment](docs/delivery.md)

[Third-party notices](docs/notices.md)
