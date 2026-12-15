"""Regression checks independent of the user's private music library."""
from collections import Counter

import pytest

import retrieval
from agent import recommend
from evaluate_discover import load_cases, load_judgments, ndcg, validate
from schemas import Event, RecommendRequest, Song


def test_discover_case_matrix():
    cases = load_cases()
    counts = Counter(c["group"] for c in cases)
    assert (counts["style"], counts["constraint"], counts["open"]) == (50, 10, 10)
    assert len({row["query"].strip().casefold() for row in cases}) == 100
    assert all(c["review"] for c in cases[30:])
    assert all(any(c[k] for k in ("artist", "title", "album", "genre")) for c in cases[:90])
    assert all(row["group"] in {"style", "constraint", "open"} for row in cases[30:])
    labels = load_judgments()
    assert set(labels) == {row["id"] for row in cases if row["group"] == "open"}
    assert all(len(pool) >= 10 and max(pool.values()) > 0 for pool in labels.values())


def test_ndcg_grading_and_cutoff():
    import math
    grades = {1: 2, 2: 1, 3: 0}
    assert ndcg([1, 2, 3], grades) == pytest.approx(1)
    discount = 1 / math.log2(3)
    assert ndcg([2, 1, 3], grades) == pytest.approx((1 + 3 * discount) / (3 + discount))
    assert ndcg(list(range(11)), {i: int(i == 10) for i in range(11)}) == 0
    with pytest.raises(ValueError):
        ndcg([1], {1: 0})
    with pytest.raises(KeyError):
        ndcg([3], {1: 2})
    for invalid in ([1, 1], [1], [1, 3]):
        with pytest.raises(ValueError):
            validate(invalid, {1, 2})


def test_report_replaces_only_after_success(tmp_path, monkeypatch):
    import json
    import benchmark_report
    monkeypatch.setattr(benchmark_report, "REPORTS", tmp_path)
    name = "test.json"
    for run in (1, 2):
        benchmark_report.publish(name, {"run": run}, [])
    with pytest.raises(ValueError):
        benchmark_report.publish(name, {"run": float("nan")}, [])
    assert list(tmp_path.iterdir()) == [tmp_path / name]
    assert json.loads((tmp_path / name).read_text())["run"] == 2


def rank(songs, text, events=()):
    request = RecommendRequest(catalog=songs, events=list(events), intent=text)
    return retrieval.retrieve(request, retrieval.profile(request))


def test_scene_signals_and_history_exclusions(monkeypatch):
    songs = [Song(id=i, title="Song", artist=f"Band {i}", genres="Jazz") for i in range(1, 5)]
    levels = {(s.id, s.title, s.artist, ""): s.id / 4 for s in songs}
    monkeypatch.setattr(retrieval, "activity_index", lambda: levels)
    assert rank(songs, "quiet jazz")[0]["id"] == 1
    assert rank(songs, "high-energy jazz")[0]["id"] == 4
    liked = Event(song_id=1, kind="favorite")
    assert rank(songs, "轻松的爵士", [liked])[0]["id"] == 2
    monkeypatch.setattr(retrieval, "activity_index", lambda: {})
    assert len(rank(songs, "quiet jazz")) == 4


def test_mixed_scripts_and_artist_negation():
    songs = [Song(id=1, title="First", artist="Artist A", genres="Rock"),
             Song(id=2, title="Second", artist="Artist B", genres="R&B"),
             Song(id=3, title="Third", artist="Artist C", genres="Jazz")]
    assert rank(songs, "想听R&B音乐")[0]["id"] == 2
    for query in ("rock, nothing by Artist B", "别放Artist B", "don't play Artist B"):
        assert 2 not in {item["id"] for item in rank(songs, query)}


def test_versions_typo_and_album():
    songs = [Song(id=1, title="Blue Sky", artist="Broadway", album="Day"),
             Song(id=2, title="Blue Sky", artist="Moonlight", album="Night"),
             Song(id=3, title="New Dawn", artist="Fun.", album="Tomorrow")]
    for query in ("Blue Sky by Moonlight", "Moonliht", "Night"):
        choice = rank(songs, query)[0]
        assert choice["id"] == 2 and choice["exact"]
    assert not rank(songs, "funk")[0].get("exact")
    assert not rank(songs, "new dawn", [Event(song_id=3, kind="listen")])[0].get("exact")


@pytest.mark.asyncio
async def test_model_cannot_restore_an_excluded_artist():
    songs = [Song(id=i, title=f"Piece {i}", artist=f"Band {i}", genres="Jazz" if i < 18 else "Pop")
             for i in range(1, 30)]
    songs.append(Song(id=31, title="Duet", artist="Band 1 & Band 3", genres="Jazz"))

    class ReverseOrder:
        model = "offline"
        timeout = 5

        async def rank(self, state):
            picks = list(reversed(state["candidates"]))[:10]
            return {"recommendations": [{"song_id": s["id"], "reason": "Genre match."}
                                         for s in picks]}, [], {}

    req = RecommendRequest(catalog=songs, intent="some jazz without Band 1")
    response = await recommend(req, ReverseOrder())
    assert response["mode"] == "agent"
    assert all(2 <= item["song_id"] < 18 for item in response["recommendations"])
