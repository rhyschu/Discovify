# Playback and listening events

[System map](architecture.md) · [Discovery](discovery.md) · [Library import](library.md)

Playback has three independent paths. Spring returns catalog metadata, the browser reads bytes from the media origin, and a signed-in listener can report a qualifying play to Spring. Separating them helps isolate a stalled song from a failed analytics request.

## Select a song

[Table.vue](../client/src/components/Table.vue) receives the current page of songs. Its title button calls `handlePlay`. Conversion requires a song ID, name and audio URL. The table converts eligible rows into player tracks, finds the clicked ID within the filtered list, sets the queue and selected index, then loads and plays the selection. Using the clicked ID prevents a missing URL earlier in the table from shifting the target.

The [Pinia audio store](../client/src/stores/modules/audio.ts) keeps the queue, index, volume and current page state. A new page can update `currentPageSongs` without changing the active queue. Choosing another title replaces that queue. For example, if page one contains 20 songs and the listener opens page two during playback, the Next button still advances through the original selection until the listener plays from the new page.

```mermaid
sequenceDiagram
  participant L as Listener
  participant V as Vue and Pinia
  participant J as Spring API
  participant A as Browser audio
  participant M as Media origin
  V->>J: Request a catalog page
  J-->>V: Song IDs, metadata and URLs
  L->>V: Select a title
  V->>A: Load the selected URL and play
  A->>M: GET audio, optionally with Range
  M-->>A: Audio bytes
  A-->>V: Duration and playback updates
  L->>V: Seek
  V->>A: Set currentTime
  opt Target outside buffered range
    A->>M: Request another byte range
    M-->>A: Partial response
  end
  opt Signed in and listening threshold reached
    V->>J: POST /song/listening-event
    J-->>V: Acknowledge event
  end
```

## Browser controls and timing

[useAudioPlayer.ts](../client/src/hooks/useAudioPlayer.ts) constructs an HTML audio element. A track change resets the listening counter, resolves the URL if needed, assigns `src` and calls `load()`. The browser handles buffering, codec decoding and audio output. The UI observes the element through events and Vue state.

| Action or event | Effect |
| --- | --- |
| Play or pause | Starts or pauses the current element. The browser can reject autoplay without a user gesture. |
| `loadedmetadata` | Updates the duration used for the timeline. |
| `timeupdate` | Updates the displayed position and checks active playback time. |
| Seek | Sets `currentTime` in seconds. The browser can use buffered bytes or request a new range. |
| Volume | Changes the local audio element's volume. |
| `ended` | Calls the next-track handler. Order and loop both wrap at the queue boundary in this version. Shuffle picks a random index and can repeat. Single restarts the current track. |
| Component teardown | Removes registered listeners to avoid accumulating callbacks. |

The play button does not open a WebSocket. A normal recording has a stable URL and finite length. An HTTP response can serve the full file or a range. The browser decides how much to buffer. A seek does not always generate a network request.

## When a play becomes a signal

The player uses a fresh event identifier for a newly loaded track. A change in the listener token also resets the listening counter and identifier. A time update counts elapsed wall time when the player is running, is not seeking and has a readiness state of at least 3. The contribution from one tick is capped at one second. This limits inflation after a suspended browser tab. It can undercount when the browser throttles updates.

Once the listener is signed in and the counter reaches 30 seconds, [the client API](../client/src/api/system.ts) sends a request like the following to `POST /song/listening-event`. The values are illustrative.

```json
{
  "songId": 42,
  "eventId": "6354bb53-97ac-4851-9c42-cf568de35210",
  "listenedSeconds": 31
}
```

- [DiscoveryController](../server/src/main/java/com/discovify/controller/DiscoveryController.java) requires a positive song ID, an event ID of 16–64 letters, digits or hyphens and 30–86,400 seconds.
- [DiscoveryService](../server/src/main/java/com/discovify/service/DiscoveryService.java) derives the user from a valid listener session and checks that the song exists.
- The [event table](../server/sql/migrations/002_listening_events.sql) enforces uniqueness on user and event ID. A retry uses the same identifier. The insert ignores duplicate keys, so a lost acknowledgment need not create another event.
- The UI suppresses overlapping requests. A successful response only marks the event recorded if the selected playback session still has the same identifier. A later time update can retry a failure.

Jumping from second 2 to second 120 does not create 118 seconds of listening credit. A guest can play without writing this event. The event represents crossing a threshold. It cannot establish that the user heard the entire song or was actively listening.

## Diagnose a playback problem

1. Inspect the catalog response. Confirm that the clicked ID has a nonempty URL and that the URL resolves from the listener's device. After changing hosts, reselect the track to replace persisted queue URLs.
2. In browser network tools, inspect the actual media origin. A 403 points toward read access, a 404 toward a missing key or wrong bucket, and a successful HTML response toward a routing error.
3. For a seek issue, inspect a request with `Range`. A server honoring the request normally returns `206 Partial Content` with `Content-Range`. A 200 for a whole-file request can be valid. Check any reverse proxy independently.
4. If bytes arrive but the browser reports a decoding error, inspect the actual container and codec. A familiar extension or MIME type does not repair truncated data.
5. For missing recommendations, verify the listener session, active elapsed time and event acknowledgment separately. Losing telemetry should leave the song playing.
