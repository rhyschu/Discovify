"""Offline Discover retrieval against the 100 fixed queries. No model calls or user history."""
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict

from benchmark_report import HERE, digest, publish
from database import connect
from intent import activity_index
from retrieval import index, profile, retrieve
from schemas import Event, RecommendRequest, Song

CASES = HERE / "discover_cases.csv"
JUDGMENTS = HERE / "scene_judgments.csv"
K = 10


def load_cases():
    with CASES.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if [int(r["id"]) for r in rows] != list(range(1, 101)) or len({r["query"].strip().casefold() for r in rows}) != 100:
        raise ValueError("Expected 100 distinct, ordered requests")
    for row in rows:
        labeled = any(row[k] for k in ("artist", "title", "genre", "album"))
        if labeled == (row["group"] == "open"):
            raise ValueError(f"Check relevance targets for #{row['id']}")
    return rows


def read_catalog():
    with connect() as db, db.cursor() as cur:
        cur.execute("""SELECT s.id, s.name title, COALESCE(a.name,'Unknown artist') artist,
                       COALESCE(s.album,'') album, COALESCE(s.style,'') genres
                       FROM tb_song s LEFT JOIN tb_artist a ON s.artist_id=a.id
                       WHERE s.audio_url IS NOT NULL AND s.audio_url<>'' ORDER BY s.id""")
        return [Song(**row) for row in cur.fetchall()]


def track_key(song):
    # Resolve labels after a reimport without publishing the listener's library.
    return digest(json.dumps([song.title, song.artist, song.album], ensure_ascii=False).encode())[:20]


def load_judgments():
    labels = defaultdict(dict)
    with JUDGMENTS.open(encoding="utf-8", newline="") as f:
        for line in csv.DictReader(f):
            case, key, grade = line["case"], line["track_key"], int(line["grade"])
            if grade not in (0, 1, 2) or key in labels[case]:
                raise ValueError(f"Invalid or duplicate judgment for #{case} {key}")
            labels[case][key] = grade
    return labels


def blocked(song, case):
    return bool(case["exclude_artist"]) and case["exclude_artist"].casefold() in song.artist.casefold()


def matches(song, case):
    # The reference labels never consult the query resolver or ranking scores.
    return (all(not case[k] or case[k] == getattr(song, k) for k in ("title", "artist", "album"))
            and (not case["genre"] or case["genre"] in {g.strip() for g in song.genres.split(",")})
            and not blocked(song, case))


def ndcg(ids, grades):
    def dcg(values):
        return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(values[:K]))

    ideal = dcg(sorted(grades.values(), reverse=True))
    if not ideal:
        raise ValueError("No eligible positive target. Check catalog and judgments.")
    return dcg([grades[i] for i in ids[:K]]) / ideal


def validate(ids, eligible):
    if len(ids) != min(K, len(eligible)) or len(ids) != len(set(ids)) or not set(ids) <= eligible:
        raise ValueError("Incomplete, duplicate, unknown or ineligible results")


def summarize(rows):
    groups = {"all": rows, "metadata": [r for r in rows if r["group"] != "open"],
              "lookups": [r for r in rows if r["case"] <= 30],
              "scenarios": [r for r in rows if r["case"] > 30]}
    for row in rows:
        groups.setdefault(row["group"], []).append(row)
    return {group: {"n": len(items), **{
        ranker: statistics.mean(r[ranker]["ndcg10"] for r in items)
        for ranker in ("tfidf", "discover")
    }} for group, items in groups.items()}


def evaluate(cases, songs, events, labels, review=False):
    by_id = {s.id: s for s in songs}
    seen = {e.song_id for e in events if e.kind == "favorite" or e.age_days < 7}
    eligible = by_id.keys() - seen
    keys = {i: track_key(by_id[i]) for i in eligible}
    rows = tuple((s.id, s.title, s.artist, s.album, s.genres) for s in songs)
    vectorizer, matrix = index(rows)
    results = []
    pending = set()
    for c in cases:
        req = RecommendRequest(catalog=songs, events=events, intent=c["query"], limit=K)
        # Same catalog, vectorizer and history exclusions. No intent parsing or profile weights.
        scores = (matrix @ vectorizer.transform([req.intent.strip().casefold()]).T).toarray().ravel()
        order = sorted((i for i, s in enumerate(songs) if s.id in eligible),
                       key=lambda i: (-scores[i], songs[i].id))
        baseline = [songs[i].id for i in order[:K]]
        ids = [item["id"] for item in retrieve(req, profile(req))[:K]]
        validate(baseline, eligible)
        validate(ids, eligible)
        if c["group"] == "open":
            judged = labels.get(c["id"], {})
            pool = set(baseline) | set(ids)
            missing = {i for i in pool if keys[i] not in judged}
            for i in sorted(pool if review else missing):
                song = by_id[i]
                print(f"#{c['id']} {keys[i]} {judged.get(keys[i], '?')} {song.artist} / {song.title} / {song.album}")
            if missing:
                pending.update((c["id"], keys[i]) for i in missing)
                continue
            grades = {i: judged[key] for i, key in keys.items() if key in judged}
        else:
            grades = {i: int(matches(by_id[i], c)) for i in eligible}
        if not any(grades.values()):
            raise ValueError(f"No positive label remains for #{c['id']} {c['query']}")
        row = {"case": int(c["id"]), "group": c["group"], "query": c["query"],
               "positive_labels": sum(g > 0 for g in grades.values())}
        for name, top in (("tfidf", baseline), ("discover", ids)):
            row[name] = {"ids": top, "grades": [grades[i] for i in top], "ndcg10": ndcg(top, grades),
                         "excluded_artist_hits": sum(blocked(by_id[i], c) for i in top)}
        if row["discover"]["excluded_artist_hits"]:
            raise ValueError(f"An explicitly excluded artist appeared in #{c['id']}")
        if review and c["review"] and c["group"] != "open":
            print(f"#{c['id']} {c['review']} | " + " | ".join(by_id[i].title for i in ids[:3]))
        results.append(row)
    if pending:
        raise ValueError(f"{len(pending)} unjudged scene results. Grade the listed tracks before publishing.")
    return {"favorite_ids": sorted(seen), "ndcg10": summarize(results), "rows": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", action="store_true", help="Print local scene titles and judgments")
    args = parser.parse_args()
    cases, songs, labels = load_cases(), read_catalog(), load_judgments()
    favorites = [Event(song_id=s.id, kind="favorite") for s in songs if s.artist == "The Smashing Pumpkins"][:3]
    if len(favorites) != 3:
        raise ValueError("Expected the three simulated favorites in the benchmark catalog")
    activity = activity_index()
    coverage = sum((s.id, s.title, s.artist, s.album) in activity for s in songs)
    report = {
        "scope": "Development queries, deterministic top 10 before LLM reranking. Guest is primary. Simulated favorites are a separate sensitivity check.",
        "baseline": "Raw query character TF-IDF over title, artist, album and genres. Score ties use ascending ID.",
        "relevance": "90 binary catalog targets including exclusions. 10 pooled AI-assessed scenes graded 0/1/2. No user judgments. Genre cases score metadata only.",
        "metric": "Mean nDCG@10 per query, gain 2^grade - 1, log2(rank + 1) discount.",
        "catalog_size": len(songs), "activity_coverage": coverage,
        "catalog_sha256": digest(json.dumps([s.model_dump() for s in songs], sort_keys=True).encode()),
    }
    if coverage != len(songs):
        raise ValueError("Refresh data/activity.json before comparing ranks")
    for name, events in [("guest", []), ("simulated", favorites)]:
        report[name] = evaluate(cases, songs, events, labels, args.review)
        print(name, json.dumps(report[name]["ndcg10"], indent=2))
    publish("ndcg.json", report, ["evaluate_discover.py", "discover_cases.csv", "scene_judgments.csv",
                                 "retrieval.py", "intent.py", "schemas.py", "data/activity.json"])


if __name__ == "__main__":
    main()
