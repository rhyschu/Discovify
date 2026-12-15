"""Local, reproducible retrieval. No audio embeddings or invented acoustic attributes."""
from collections import Counter, defaultdict
from functools import lru_cache
import math
import random
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from schemas import RecommendRequest, Song
from intent import activity_index, normalize, resolve


def tags(song: Song) -> set[str]:
    return {s.strip().casefold() for s in song.genres.split(",") if s.strip()}


@lru_cache(maxsize=4)
def index(rows: tuple):
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), max_features=20000)
    # Character ngrams support the mixed English/Chinese catalog without a tokenizer service.
    matrix = vectorizer.fit_transform([" ".join(row[1:]) or "unknown" for row in rows])
    return vectorizer, matrix


def profile(req: RecommendRequest) -> dict:
    songs = {s.id: s for s in req.catalog}
    weights = defaultdict(float)
    for e in req.events:
        if e.song_id in songs:
            weights[e.song_id] += (3 if e.kind == "favorite" else 1) * math.exp(-math.log(2) * e.age_days / 14)
    # Repeating a single song cannot dominate the entire profile.
    weights = {sid: min(6, w) for sid, w in weights.items()}
    artists, genres = Counter(), Counter()
    for sid, w in weights.items():
        artists[songs[sid].artist] += w
        for genre in tags(songs[sid]):
            genres[genre] += w
    return {"weights": weights, "artists": artists, "genres": genres}


def cold_mix(songs: list[Song], seed: int) -> list[dict]:
    """Give every artist one turn before any artist gets a second."""
    rng = random.Random(seed)
    groups = defaultdict(list)
    for song in songs:
        groups[song.artist].append(song)
    artists = list(groups.values())
    rng.shuffle(artists)
    for tracks in artists:
        rng.shuffle(tracks)
    output = []
    while artists:
        for tracks in artists:
            output.append({**tracks.pop().model_dump(), "score": 0.0,
                           "reason": "Explore a selection from across the catalog."})
            if len(output) == 40:
                return output
        artists = [tracks for tracks in artists if tracks]
    return output


def retrieve(req: RecommendRequest, pref: dict) -> list[dict]:
    query = req.intent.strip().casefold()
    excluded = {e.song_id for e in req.events if e.kind == "favorite" or e.age_days < 7}
    if not query and not pref["weights"]:
        return cold_mix([s for s in req.catalog if s.id not in excluded], req.mix_seed)
    rows = tuple((s.id, s.title, s.artist, s.album, s.genres) for s in req.catalog)
    plan = resolve(query, rows)
    excluded.update(plan.excluded)
    eligible = [i for i, s in enumerate(req.catalog) if s.id not in excluded]
    if not eligible:
        return []
    preferred = [i for i in eligible if req.catalog[i].id in plan.preferred]
    # Keep the model inside the requested category when it can fill the mix.
    if len(preferred) >= req.limit:
        eligible = preferred
    vectorizer, matrix = index(rows)
    weights = np.array([pref["weights"].get(s.id, 0) for s in req.catalog])
    sim = np.zeros(len(rows))
    if weights.sum():
        centroid = matrix.T.dot(weights / weights.sum())
        sim = np.asarray(matrix.dot(centroid)).ravel()
    intent = np.zeros(len(rows))
    if query:
        intent = np.asarray((matrix @ vectorizer.transform([query]).T).toarray()).ravel()
    scores = defaultdict(float)
    channels = [
        (sim, 1.0),
        (np.array([pref["artists"].get(s.artist, 0) for s in req.catalog]), 1.0),
        (np.array([sum(pref["genres"].get(g, 0) for g in tags(s)) for s in req.catalog]), 0.7),
        (intent, 1.5),
    ]
    for values, weight in channels:
        ranked = sorted((i for i in eligible if values[i] > 0), key=lambda i: (-values[i], req.catalog[i].id))[:60]
        for rank, i in enumerate(ranked, 1):
            scores[i] += weight / (60 + rank)
    # Prefer primary styles over incidental secondary tags without discarding crossovers.
    if plan.genres:
        for i in preferred:
            if normalize(req.catalog[i].genres.partition(",")[0]) in plan.genres:
                scores[i] += 0.0125
    # At most one intent channel's worth of bonus. Missing activity stays neutral.
    activity = activity_index() if plan.energy else {}
    if activity:
        for i in eligible:
            level = activity.get(rows[i][:4], 0.5)
            scores[i] += 0.025 * (level if plan.energy > 0 else 1 - level)
    if not scores and not preferred:
        return cold_mix([req.catalog[i] for i in eligible], req.mix_seed)

    used = Counter()
    penalty = 1.2 if not query and len(pref["artists"]) > 1 else 0.6

    def priority(i):
        song = req.catalog[i]
        adjusted = scores.get(i, 0.0) / (1 + penalty * used[song.artist])
        return song.id in plan.preferred, adjusted, -song.id

    # Apply query preferences both before truncation and during diversification.
    ranked = sorted(eligible, key=priority, reverse=True)[:60]
    output = []
    while ranked and len(output) < 40:
        i = max(ranked, key=priority)
        ranked.remove(i)
        song = req.catalog[i]
        used[song.artist] += 1
        reason = "Explore another artist in the catalog."
        if song.id in plan.preferred:
            reason = "Catalog match for your request."
            if plan.genres:
                reason = f"Catalog genres: {song.genres[:110]}."
        elif song.artist in pref["artists"]:
            reason = "More from an artist in your listening and liked-song profile."
        elif tags(song) & pref["genres"].keys():
            reason = "Shares genres with your listening and liked-song profile."
        elif intent[i] > 0:
            reason = "Matches your request in the catalog metadata."
        item = {**song.model_dump(), "score": round(scores[i], 6), "reason": reason,
                "exact": plan.direct and song.id in plan.preferred}
        if activity and rows[i][:4] in activity:
            item["activity"] = round(activity[rows[i][:4]], 3)
        output.append(item)
    return output
