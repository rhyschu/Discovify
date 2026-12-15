"""Match explicitly identified Wikipedia entries to one credited Commons image."""
import csv
import hashlib
import html
import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from library import PRIVATE, connect

AGENT = 'DiscovifyArtistIndexer/1.0 (https://github.com/rhyschu/Discovify)'
WIKI = 'en.wikipedia.org'
COMMONS = 'commons.wikimedia.org'


def read(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent': AGENT}), timeout=20) as res:
                data = res.read(6_000_001)
                if len(data) > 6_000_000:
                    raise ValueError('Unexpected response size')
                return data
        except OSError as exc:
            if getattr(exc, 'code', 0) in (400, 403, 404) or attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def api(domain, **params):
    time.sleep(.55)
    url = 'https://' + domain + '/w/api.php?' + urlencode(dict(format='json', formatversion=2, **params))
    response = json.loads(read(url))
    if 'error' in response:
        raise ValueError(response['error']['code'])
    return response


def batches(items, size=14):
    items = list(dict.fromkeys(t for t in items if t))
    for i in range(0, len(items), size):
        yield items[i:i + size]


def query(domain, titles, **params):
    for batch in batches(titles):
        result = api(domain, action='query', redirects=1, titles='|'.join(batch), **params)['query']
        redirects = {r['from']: r['to'] for k in ('normalized', 'redirects') for r in result.get(k, [])}
        pages = {p['title']: p for p in result['pages']}
        for title in batch:
            key = title
            for _ in range(5):
                key = redirects.get(key, key)
            yield title, pages.get(key, {})


def pages(titles, domain=WIKI):
    for title, p in query(domain, titles, prop='pageimages|pageprops', pilicense='free',
                          piprop='name', pilimit=50, ppprop='wikibase_item|wikibase-shortdesc|disambiguation'):
        props = p.get('pageprops', {})
        if 'disambiguation' not in props and 'wikibase_item' in props:
            yield title, dict(page=p['title'], qid=props['wikibase_item'], photo=p.get('pageimage'),
                              description=props.get('wikibase-shortdesc', ''))


def alternate_photos(artists):
    for ids in batches((p['qid'] for p in artists.values()), 12):
        entities = api('www.wikidata.org', action='wbgetentities', ids='|'.join(ids),
                       props='claims|sitelinks', sitefilter='frwiki|dewiki|jawiki')['entities']
        for qid, item in entities.items():
            if not isinstance(item, dict):
                continue
            files = [c['mainsnak']['datavalue']['value'] for c in item.get('claims', {}).get('P18', [])
                     if c['rank'] != 'deprecated' and c['mainsnak'].get('snaktype') == 'value']
            yield qid, dict(photos=files, sites={k: v['title'] for k, v in item.get('sitelinks', {}).items()})


def clean(value):
    return ' '.join(html.unescape(re.sub('<[^>]*>', ' ', value)).split())


def metadata(files):
    titles = ['File:' + name for name in files if name and re.search(r'\.(jpg|jpeg|png)$', name, re.I)]
    for title, p in query(COMMONS, titles, prop='imageinfo', iiprop='timestamp|url|extmetadata',
                          iiextmetadatafilter='Artist|LicenseShortName|LicenseUrl|Attribution', iiurlwidth=330):
        if not p.get('imageinfo'):
            continue
        info = p['imageinfo'][0]
        ext = {k: clean(v['value']) for k, v in info.get('extmetadata', {}).items()}
        license = ext.get('LicenseShortName', '')
        author = ext.get('Attribution') or ext.get('Artist')
        if not author or not re.fullmatch(r'CC (BY(-SA)? [0-9.]+|0)|CC0|Public domain', license, re.I):
            continue
        url = info.get('thumburl') or info['url']
        if urlsplit(url).hostname not in ('upload.wikimedia.org', 'thumb.wikimedia.org') or not url.startswith('https://'):
            continue
        source = info['descriptionurl']
        if not source.startswith('https://commons.wikimedia.org/'):
            continue
        license_url = ext.get('LicenseUrl', '').replace('http://creativecommons.org/', 'https://creativecommons.org/')
        if urlsplit(license_url).hostname not in ('creativecommons.org', 'www.creativecommons.org'):
            license_url = ''
        yield title[5:], dict(url=url, source=source, updated=info['timestamp'][:10],
                              author=author, license=license, licenseUrl=license_url)


def local_map():
    with (PRIVATE/'artist-map.csv').open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def expired(iso, today=None):
    today = today or date.today()
    return (today.year - 3, today.month, today.day) > date.fromisoformat(iso).timetuple()[:3]


def usable(name):
    return name and not re.search(r'logo|symbol|wordmark|signature|grave|coat.of.arms|concert.poster', name, re.I)


def choose(artists, main, alt, others, extra):
    options = {}
    for p in artists.values():
        options[p['qid']] = set(alt.get(p['qid'], {}).get('photos', []))
    for p in others:
        if p['qid'] in options:
            options[p['qid']].add(p['photo'])
    files = {n.replace(' ', '_'): v for n, v in {**main, **extra}.items() if usable(n)}
    for title, p in artists.items():
        selected = files.get(p['photo'])
        if not selected or expired(selected['updated']):
            for n in sorted(x for x in options[p['qid']] if x):
                candidate = files.get(n.replace(' ', '_'))
                if candidate and (not selected or candidate['updated'] > selected['updated']):
                    selected = candidate
        if selected:
            yield title, selected


def download(info, folder):
    url = info['url']
    path = folder / (hashlib.sha256(url.encode()).hexdigest() + '.image')
    if not path.exists():
        time.sleep(.65)
        data = read(url)
        if not (data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9') or
                data.startswith(b'\x89PNG\r\n\x1a\n') and data.endswith(b'IEND\xaeB\x60\x82')):
            raise ValueError('Not a complete PNG or JPEG')
        path.write_bytes(data)
    return path


def enrich(artists):
    primary = dict(metadata(p['photo'] for p in artists.values()))
    stale = {n: p for n, p in artists.items() if not usable(p['photo']) or
             p['photo'] not in primary or expired(primary[p['photo']]['updated'])}
    alts = dict(alternate_photos(stale))
    possible = [f for a in alts.values() for f in a['photos']]
    localized = []
    for lang in ('de', 'fr', 'ja'):
        titles = [item['sites'].get(lang+'wiki') for item in alts.values()]
        for _, page in pages(titles, lang+'.wikipedia.org'):
            if page['qid'] in alts:
                localized.append(page)
                possible.append(page['photo'])
    extra = dict(metadata(n for n in possible if n and n.replace(' ', '_') not in primary))
    return dict(choose(artists, primary, alts, localized, extra))


def identify(names):
    """Only unambiguous music articles. Never guess the first search hit."""
    candidates = {}
    for name in names:
        if not name or '|' in name or ':' in name or '\n' in name:
            continue
        for suffix in ('', ' (band)', ' (singer)', ' (musician)', ' (rapper)'):
            candidates[name + suffix] = name
    matches = {}
    for title, p in pages(candidates):
        if not re.search(r'\b(singer|songwriter|rapper|band|musician|duo|DJ|composer|record producer|musical group)\b',
                         p['description'], re.I):
            continue
        if re.search(r'\b(song by|album by|film|discography|list of)\b', p['description'], re.I):
            continue
        name = candidates[title]
        if re.sub(r' \([^)]*\)$', '', p['page']).casefold() == name.casefold():
            matches.setdefault(name, {})[p['qid']] = p
    return {name: next(iter(hit.values())) for name, hit in matches.items() if len(hit) == 1}


def countries(articles):
    """Place of origin for bands, citizenship for individuals. Skip ambiguous cases."""
    country_ids = {}
    for ids in batches((p['qid'] for p in articles.values()), 12):
        items = api('www.wikidata.org', action='wbgetentities', ids='|'.join(ids), props='claims')['entities']
        for qid, item in items.items():
            claims = item.get('claims', {})
            for key in ('P495', 'P27', 'P17'):
                values = {v['mainsnak'].get('datavalue', {}).get('value', {}).get('id')
                          for v in claims.get(key, []) if v['rank'] != 'deprecated'}
                values.discard(None)
                if values:
                    if len(values) == 1:
                        country_ids[qid] = values.pop()
                    break
    labels = {'Q30': 'United States', 'Q145': 'United Kingdom'}
    for ids in batches(q for q in country_ids.values() if q not in labels):
        items = api('www.wikidata.org', action='wbgetentities', ids='|'.join(ids),
                    props='labels', languages='en')['entities']
        for qid, item in items.items():
            label = item.get('labels', {}).get('en', {}).get('value')
            if label and len(label) <= 30:
                labels[qid] = label
    return {q: labels.get(country) for q, country in country_ids.items()}


def due(cursor):
    cursor.execute("""SELECT a.id,a.name,a.avatar,a.area,a.gender,p.wiki_title,p.photo_url,p.source_updated
        FROM tb_artist a LEFT JOIN tb_artist_profile p ON a.id=p.artist_id
        WHERE EXISTS (SELECT 1 FROM tb_song s WHERE s.artist_id=a.id)
        AND (p.checked_at IS NULL OR p.checked_at < CURRENT_DATE - INTERVAL 3 YEAR
             OR (p.source_updated < CURRENT_DATE - INTERVAL 3 YEAR
                 AND p.checked_at <= p.source_updated + INTERVAL 3 YEAR))
        ORDER BY a.id""")
    return cursor.fetchall()


def apply_profiles(db, rows, mapping, chosen, folder):
    import os
    import uuid
    from covers import image
    prefix = os.getenv('PUBLIC_API_BASE', 'http://localhost:8080').rstrip('/') + '/artwork/'
    count = 0
    with db.cursor() as c:
        for row in rows:
            entry = mapping.get(row['name'], {})
            title = entry.get('title')
            photo = chosen.get(title)
            use = photo and (not row['source_updated'] or photo['updated'] > str(row['source_updated']))
            if use and row['avatar'] and row['avatar'] != row['photo_url']:
                c.execute("SELECT mime FROM tb_artwork WHERE id=%s AND kind='artists'",
                          (row['avatar'].split('/')[-1],))
                stored = c.fetchone()
                use = stored and stored['mime'] == 'image/svg+xml'
            if use:
                try:
                    _, mime, data = image(download(photo, folder))
                except (ValueError, OSError):
                    print('Photo unavailable for artist', row['id'])
                    continue  # allow retry on the next scan
            c.execute("""SELECT a.avatar,w.kind,w.mime FROM tb_artist a LEFT JOIN tb_artwork w
                         ON w.id=SUBSTRING_INDEX(a.avatar,'/',-1) WHERE a.id=%s AND BINARY a.name=%s
                         FOR UPDATE""", (row['id'], row['name']))
            current = c.fetchone()
            if not current or current['avatar'] != row['avatar']:
                db.rollback()
                continue
            avatar = current['avatar']
            automatic = (not avatar or avatar == row['photo_url'] or
                         (current['kind'] == 'artists' and current['mime'] == 'image/svg+xml'))
            if use and automatic:
                key = str(uuid.uuid5(uuid.NAMESPACE_URL, 'discovify:artist:' + hashlib.sha256(data).hexdigest()))
                c.execute("""INSERT INTO tb_artwork(id,kind,mime,content) VALUES(%s,'artists',%s,%s)
                             ON DUPLICATE KEY UPDATE id=id""", (key, mime, data))
                avatar = prefix + key
                count += 1
            gender = {'Male': 0, 'Female': 1, 'Group': 2, 'Collaboration': 3}.get(entry.get('type'))
            c.execute("""UPDATE tb_artist SET area=COALESCE(%s,area),gender=COALESCE(%s,gender),
                         avatar=%s WHERE id=%s""", (entry.get('country') or None, gender, avatar, row['id']))
            c.execute("""INSERT INTO tb_artist_profile(artist_id,wiki_title,checked_at) VALUES(%s,%s,CURRENT_DATE)
                         ON DUPLICATE KEY UPDATE wiki_title=VALUES(wiki_title),checked_at=CURRENT_DATE""",
                      (row['id'], title or None))
            if use and automatic:
                c.execute("""UPDATE tb_artist_profile SET photo_url=%s,source_url=%s,author=%s,license=%s,
                             license_url=%s,source_updated=%s WHERE artist_id=%s""",
                          (avatar, photo['source'], photo['author'], photo['license'],
                           photo['licenseUrl'], photo['updated'], row['id']))
            if use and automatic and row['avatar'] and row['avatar'] != avatar:
                c.execute("""DELETE FROM tb_artwork WHERE kind='artists' AND id=%s
                             AND NOT EXISTS (SELECT 1 FROM tb_artist WHERE avatar=%s)""",
                          (row['avatar'].split('/')[-1], row['avatar']))
            db.commit()
    print('Photos linked:', count)


def refresh():
    from tempfile import TemporaryDirectory
    with connect() as db, db.cursor() as c:
        c.execute("SELECT GET_LOCK('discovify.artist-photos',0) acquired")
        if not c.fetchone()['acquired']:
            return
        rows = due(c)
        db.commit()
        if not rows:
            return
        overrides = {r['name']: r for r in local_map()} if (PRIVATE/'artist-map.csv').is_file() else {}
        with TemporaryDirectory(prefix='discovify-artists-') as tmp:
            for chunk in range(0, len(rows), 40):
                group = rows[chunk:chunk + 40]
                mapping = {r['name']: overrides.get(r['name'], {'title': r['wiki_title']})
                           for r in group if r['name'] in overrides or r['wiki_title']}
                auto = identify(r['name'] for r in group if r['name'] not in mapping)
                locations = countries(auto)
                for name, p in auto.items():
                    mapping[name] = {'title': p['page'], 'country': locations.get(p['qid'])}
                articles = dict(pages(v['title'] for v in mapping.values()))
                chosen = enrich(articles)
                apply_profiles(db, group, mapping, chosen, Path(tmp))


if __name__ == '__main__':
    refresh()
