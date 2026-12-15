"""Resolve catalog names and simple requests. Subjective interpretation stays with the reranker."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata


@dataclass(frozen=True)
class Intent:
    preferred: frozenset[int] = frozenset()
    excluded: frozenset[int] = frozenset()
    direct: bool = False
    energy: int = 0
    genres: frozenset[str] = frozenset()


def normalize(text):
    # Strip common combining accents but preserve Japanese voicing marks.
    text = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFKD", text))
    text = unicodedata.normalize("NFC", text).casefold().replace("&", " and ")
    # Mixed-script requests often have no spaces around an English genre or artist.
    text = re.sub(r"(?<=[\u3400-\u9fff])(?=[a-z])|(?<=[a-z])(?=[\u3400-\u9fff])", " ", text)
    return re.sub(r"[\W_]+", " ", text).strip()


@lru_cache(maxsize=4)
def catalog_names(rows):
    artists, titles, albums, genres = (defaultdict(set) for _ in range(4))
    for sid, title, artist, album, styles in rows:
        for lookup, name in [(artists, artist), (titles, title), (albums, album)]:
            if key := normalize(name):
                lookup[key].add(sid)
        for tag in styles.split(","):
            if key := normalize(tag):
                genres[key].add(sid)
    # A title or artist wins over an identically named album.
    direct = {**albums, **titles, **genres, **artists}
    compact = defaultdict(set)
    for term in artists.keys() | titles.keys():
        compact[term.replace(" ", "")].update(direct[term])
    return direct, compact, artists, titles, genres


def spelling(query, compact):
    word = query.replace(" ", "")
    if word in compact:
        return compact[word]
    if len(word) < 3 or (word.isascii() and len(word) < 4) or len(word) > 48 or word.isnumeric():
        return set()
    # A conservative similarity threshold and no autocorrection when two names qualify.
    distance = 1 if len(word) < 8 else 2
    choices = (key for key in compact if abs(len(key) - len(word)) <= distance)
    if len(word) <= 4:
        # Short Latin words are easily confused ("funk" vs "Fun"). Only swap letters.
        choices = (key for key in choices if len(key) == len(word)
                   and (not word.isascii() or sorted(key) == sorted(word)))
    cutoff = (len(word) - distance) / len(word)
    hits = get_close_matches(word, choices, n=2, cutoff=cutoff)
    return compact[hits[0]] if len(hits) == 1 else set()


GENRES = {
    "爵士": "jazz", "硬摇滚": "hard rock", "摇滚": "rock", "民谣": "folk", "原声": "soundtrack",
    "电子": "electronic", "流行": "pop", "乡村": "country", "嘻哈": "hip hop", "节日": "holiday",
    "舞曲": "dance", "金属": "metal", "朋克": "punk", "雷鬼": "reggae", "节奏布鲁斯": "r and b",
    "说唱": "hip hop", "电音": "electronic", "另类": "alternative", "节庆": "holiday",
    "配乐": "soundtrack", "古典": "classical", "乡村乐": "country", "饶舌": "hip hop",
    "rnb": "r and b", "rhythm and blues": "r and b", "hiphop": "hip hop", "folky": "folk",
}
EXCLUDE = re.compile(r"\b(?:without|except|excluding|skip|avoid|omit|exclude|leave out|anything but|other than|no|not|nothing|never|don t|do not)\b|不要|别放|排除|不想听|跳过|别来")
SIMILAR = re.compile(r"\b(?:another|different|other) (?:artist|band|singer)s?\b|类似|其他歌手")
CALM = re.compile(r"\b(?:relax\w*|quiet|slow|soft|chill|gentle|mellow|smooth|reading|focus|coding|sleep|background|deep work|studying|study|restful|unwind|wind down)\b|放松|轻松|舒缓|安静|学习|睡前")
LIVELY = re.compile(r"\b(?:upbeat|fast|high energy|gym|lifting|running|workout|energetic|up tempo|cardio|working out|party|wake up|spin class)\b|跑步|健身|热身|清醒|轻快|跳舞|快节奏")


def mentions(text, term):
    if re.search(r"[\u3400-\u9fff]", term):
        return term in text
    return f" {term} " in f" {text} "


def resolve(query, rows):
    text = normalize(query)
    if not text:
        return Intent()
    direct, compact, artists, titles, genres = catalog_names(rows)
    if text in direct:
        return Intent(frozenset(direct[text]), direct=True,
                      genres=frozenset([text]) if text in genres and text not in artists else frozenset())

    parts = EXCLUDE.split(text, maxsplit=1)
    positive = parts[0]
    blocked = set()
    if len(parts) == 2:
        for name in artists:
            if mentions(parts[1], name):
                blocked.update(sid for credit, ids in artists.items() if mentions(credit, name) for sid in ids)
        for term in genres.keys() | GENRES.keys():
            if mentions(parts[1], term):
                blocked.update(genres.get(GENRES.get(term, term), ()))

    name = max((a for a in artists if mentions(positive, a)), key=len, default="")
    named = artists.get(name, set())
    if name:
        rest = re.sub(r"\b(?:by|play|from)\b", " ", positive.replace(name, " "))
        title = " ".join(rest.split())
        if matched := named & titles.get(title, set()):
            return Intent(frozenset(matched - blocked), frozenset(blocked), direct=True)

    labels = set()
    remaining = positive.replace(name, " ") if name else positive
    remaining = re.sub(r"\b(?:to|can|wanna) dance\b", " ", remaining)
    for label in sorted(genres.keys() | GENRES.keys(), key=lambda x: (-len(x), x)):
        if mentions(remaining, label):
            labels.add(GENRES.get(label, label))
            remaining = remaining.replace(label, " ")
    if named and SIMILAR.search(positive):
        blocked.update(named)
        # Use the reference artist's leading catalog genre as a similarity proxy.
        primary = Counter(tags.split(",")[0] for sid, _, _, _, tags in rows if sid in named and tags)
        if primary and not labels:
            labels.add(normalize(primary.most_common(1)[0][0]))
        named = set()
    styles = {sid for label in labels for sid in genres.get(label, ())}
    energy = int(bool(LIVELY.search(positive))) - int(bool(CALM.search(positive)))
    if not (styles or named or blocked or energy):
        if fixed := spelling(text, compact):
            return Intent(frozenset(fixed), direct=True)
    preferred = (named & styles or named or styles) - blocked
    return Intent(frozenset(preferred), frozenset(blocked), energy=energy, genres=frozenset(labels))


@lru_cache(maxsize=1)
def activity_index():
    path = Path(__file__).parent / "data" / "activity.json"
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
        # Match the recording's metadata as well as its ID after library changes.
        levels = {(int(sid), title, artist, album): float(value)
                  for sid, (title, artist, album, value) in values.items()}
        return {key: rank / max(1, len(levels) - 1)
                for rank, key in enumerate(sorted(levels, key=levels.get))}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
