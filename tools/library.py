"""Private iTunes inventory and local MP3 ingestion. Never import playlists or listening history."""
import argparse
import csv
import hashlib
import json
import os
import plistlib
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from mutagen.mp3 import MP3
from mutagen import MutagenError
from art import Gallery

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'recommender'))
from database import connect

PRIVATE = ROOT/'.local'
STYLES = ('Alternative','Rock','Pop','Hard Rock','Metal','Punk','Electronic','Dance',
          'R&B','Hip-hop','Jazz','Folk','Reggae','Country','Soundtrack','Classical',
          'Easy Listening','Afrobeats','Traditional','Holiday','Other')
GROUPS = {
    'Pop': ['mandopop','cantopop/hk-pop','tai-pop','j-pop','k-pop','pop latino','vocal','pop/rock'],
    'Rock':['chinese rock'], 'Alternative':['indie rock'], 'Metal':['power metal'],
    'R&B':['r&b/soul','contemporary r&b','soul'], 'Hip-hop':['hip-hop/rap','rap','urbano latino'],
    'Dance':['house','trance'], 'Electronic':['electronica','ambient'], 'Jazz':['ragtime'],
    'Folk':['singer/songwriter','folk-rock','alternative folk','contemporary folk'],
    'Reggae':['roots reggae'], 'Soundtrack':['anime','video game'],
    'Holiday':['christmas','christmas: classic'], 'Traditional':['worldwide']
}
GENRES = {g.casefold():g for g in STYLES}
GENRES.update({tag:g for g,tags in GROUPS.items() for tag in tags})


def norm(s):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',str(s or '')).casefold())


def edition(s):
    # Strip packaging only. Leave live, remix, remaster, radio edit and demo markers intact.
    return norm(re.sub(r'\s*[\(\[]\s*(?:deluxe(?: edition| version)?|complete edition|bonus videos)\s*[\)\]]?\s*$','',s,flags=re.I))


MASTER_SUFFIX = re.compile(
    r'(?:\s*[(\[]|\s+[-–—]\s+)\s*(?:\d{4}\s+)?remaster(?:ed)?'
    r'(?:\s+(?:in\s+)?\d{4})?\s*[)\]]?\s*$', re.I)


def recording_title(title):
    return MASTER_SUFFIX.sub('',str(title or '')).strip()


def canonical_artist(value):
    name = (value or "").strip()
    return "Avril Lavigne" if name == "艾薇儿" else name


def signature(t):
    return norm(canonical_artist(t['artist'])),norm(recording_title(t['title']))


def duration_tolerance(ms):
    return min(12000, max(2000, round(ms * .05)))


ALTERNATE = re.compile(
    r'\b(?:karaoke|tribute|unplugged|instrumental|cover(?:s)?|remix(?:es)?|'
    r'acoustic|radio edit|sped up|slowed|demo(?:s)?|live(?: at| in| from| on)?)\b'
    r'|伴奏|翻唱|现场|現場|演唱会|演唱會|カラオケ|ライブ版',re.I)


def versions(text):
    return {norm(x.group()) for x in ALTERNATE.finditer(str(text or ''))}


def match(t, candidates):
    if not all(signature(t)) or not t['ms'] or t['ms'] < 0:
        return None
    possible = [v for v in candidates if signature(v)==signature(t)
                and v['ms'] and v['ms'] > 0
                and abs(v['ms']-t['ms']) <= duration_tolerance(min(v['ms'],t['ms']))]
    exact = [v for v in possible if norm(v['title'])==norm(t['title'])]
    if exact:
        possible=exact
    for key,method in [(norm,'metadata'),(edition,'edition')]:
        hits = [v for v in possible if key(v['album']) and key(v['album'])==key(t['album'])]
        if len(hits)==1:
            return hits[0],method
        if hits:
            return None
    # Compilations often have different album names. Keep alternate takes separate.
    title_versions = versions(t['title'])
    hits = [v for v in possible if versions(v['album']) - title_versions ==
            versions(t['album']) - title_versions]
    return (hits[0],'artist-title-time') if len(hits)==1 else None


def tag_index(rows):
    albums,artists=defaultdict(Counter),defaultdict(Counter)
    for row in rows:
        genre=GENRES.get(row['raw'].lower().strip())
        if genre:
            artist=norm(row['artist'])
            albums[artist,edition(row['album'])][genre]+=1
            artists[artist][genre]+=1
    return albums,artists


def choose(scores, top_p=.83, floor=.12):
    """Select the smallest credible prefix. Never pad a result with weak guesses."""
    if not 0 < top_p <= 1 or not 0 <= floor < 1:
        raise ValueError("Invalid tag thresholds")
    weights={g:w for g,w in scores.items() if g in STYLES and g!='Other' and w>0}
    if not weights:
        return ['Other']
    total=sum(weights.values())
    picked=[]
    mass=0.
    for g,w in sorted(weights.items(),key=lambda x:(-x[1],x[0])):
        if picked and w/total<floor:
            break
        picked.append(g)
        mass+=w/total
        if mass>=top_p:
            break
    return picked


def add_votes(weights,counts,strength):
    total=sum(counts.values())
    for name,n in counts.items():
        weights[name]+=strength*n/total


SUBGENRE={'indie rock':'Rock', 'folk-rock':'Rock','pop/rock':'Rock','alternative folk':'Alternative',
          'house':'Electronic','trance':'Electronic','hard rock':'Rock','punk':'Rock'}


def metadata_tags(row,index,top_p=.83):
    primary,source=classify(row,index)
    if primary=='Other':
        return primary,source
    scores=Counter({primary:1.})
    artist=norm(row['artist'])
    album=index[0].get((artist,edition(row['album'])),{})
    if row['album'] and sum(album.values())>=3:
        add_votes(scores,album,.32)
    artist_votes=index[1].get(artist,{})
    if sum(artist_votes.values())>=4:
        add_votes(scores,artist_votes,.38)
    related=SUBGENRE.get(row['raw'].strip().casefold())
    if related:
        scores[related]+=.65
    return ','.join(choose(scores,top_p)),source


def classify(row, index):
    direct=GENRES.get(row['raw'].lower().strip())
    if direct:
        return direct,'metadata'
    artist=norm(row['artist'])
    for counter,minimum,method in [(index[0].get((artist,edition(row['album']))),2,'album'),
                                   (index[1].get(artist),4,'artist')]:
        if counter:
            label,n=counter.most_common(1)[0]
            if n>=minimum and n>=0.8*counter.total():
                return label,method
    return 'Other','unclassified'


def read_xml(path):
    with path.open('rb') as f:
        entries=plistlib.load(f)['Tracks']
    result={}
    for t in entries.values():
        if any(t.get(k) for k in ('Podcast','Movie','TV Show','Music Video','Audiobook','Has Video')):
            continue
        pid=t['Persistent ID'].upper()
        if not re.fullmatch('[A-F0-9]{16}',pid) or pid in result:
            raise ValueError('Invalid or repeated Persistent ID')
        date=t.get('Release Date')
        result[pid]=dict(title=t['Name'],artist=canonical_artist(t.get('Artist')) or 'Unknown artist',
                         album=t.get('Album') or '',ms=int(t.get('Total Time',0)),
                         date=date.date() if date else None,raw=t.get('Genre',''),
                         size=t.get('Size'),filename=Path(unquote(urlsplit(t.get('Location','')).path)).name)
    if not result:
        raise ValueError('Refusing an empty inventory')
    return result


def local_songs(c):
    c.execute("""SELECT s.id,s.name title,a.name artist,s.album,round(1000*s.duration) ms,
                  s.style,s.audio_url,s.cover_url FROM tb_song s JOIN tb_artist a ON a.id=s.artist_id
                  WHERE s.audio_url IS NOT NULL AND s.audio_url<>''""")
    return c.fetchall()


def retag(c,sid,genres):
    c.execute("UPDATE tb_song SET style=%s WHERE id=%s",(','.join(genres),sid))
    c.execute('DELETE FROM tb_genre WHERE song_id=%s',(sid,))
    for g in genres:
        c.execute('INSERT INTO tb_genre(song_id,style_id) SELECT %s,id FROM tb_style WHERE name=%s',(sid,g))


def curated_tags():
    path=PRIVATE/'genre-overrides.csv'
    if not path.exists():
        return {}
    with path.open(encoding='utf-8-sig',newline='') as f:
        result={}
        for r in csv.DictReader(f):
            pid=r['persistent_id'].strip().upper()
            tags=list(dict.fromkeys(t.strip() for t in r['tags'].split(',')))
            if (not re.fullmatch('[A-F0-9]{16}',pid) or pid in result or
                    any(g not in STYLES or g=='Other' for g in tags)):
                raise ValueError('Invalid override for '+pid)
            result[pid]=','.join(tags)
        return result


def sync(c,rows,reset=False,allow_shrink=False,top_p=.83):
    c.execute('SELECT persistent_id,song_id,active FROM tb_library_track')
    before={r['persistent_id']:r for r in c.fetchall()}
    retired=[k for k,v in before.items() if v['active'] and k not in rows]
    if retired and len(retired)>sum(v['active'] for v in before.values())/10 and not allow_shrink:
        raise ValueError('Large library change. Check export, then explicitly pass --allow-shrink.')
    if retired:
        c.executemany('UPDATE tb_library_track SET active=0 WHERE persistent_id=%s',[(k,) for k in retired])
    c.execute('SELECT name FROM tb_style')
    known={row['name'] for row in c.fetchall()}
    missing=[(g,) for g in STYLES if g not in known]
    if missing:
        c.executemany('INSERT INTO tb_style(name) VALUES (%s)',missing)
    overrides=curated_tags()
    index=tag_index(rows.values())
    songs=local_songs(c)
    lookup=defaultdict(list)
    for s in songs:
        lookup[signature(s)].append(s)
    linked,stats,batch={},Counter(),[]
    for pid,t in rows.items():
        genre,source=metadata_tags(t,index,top_p)
        if pid in overrides:
            genre,source=overrides[pid],'curated'
        found=match(t,lookup[signature(t)])
        sid,method=(found[0]['id'],found[1]) if found else (None,None)
        if sid:
            linked[sid]=genre
        stats['match_'+(method or 'pending')]+=1
        stats[source]+=1
        batch.append((pid,t['title'],t['artist'],t['album'],t['ms'],t['date'],t['raw'],genre,source,sid,method))
    c.executemany("""INSERT INTO tb_library_track
        (persistent_id,title,artist,album,duration_ms,release_date,raw_genre,genre,tag_source,song_id,match_method)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON DUPLICATE KEY UPDATE title=VALUES(title), artist=VALUES(artist), album=VALUES(album),
        duration_ms=VALUES(duration_ms), release_date=VALUES(release_date), raw_genre=VALUES(raw_genre),
        genre=VALUES(genre), tag_source=VALUES(tag_source), song_id=VALUES(song_id),
        match_method=VALUES(match_method), active=1""",batch)
    if reset:
        for s in songs:
            genre,source=classify(dict(**s,raw=''),index)
            if s['id'] in linked:
                genre,source=linked[s['id']],'library'
            labels=genre.split(',')
            if genre=='Other':
                labels=list(dict.fromkeys(g for g in (s['style'] or '').split(',') if g in STYLES)) or ['Other']
                source='existing' if labels!=['Other'] else 'unclassified'
            retag(c,s['id'],labels)
            c.execute("INSERT IGNORE INTO tb_recording(song_id,source,tag_source,source_genres) VALUES (%s,'existing',%s,%s)",(s['id'],source,s['style']))
    else:
        for sid,genre in linked.items():
            if genre!='Other':
                c.execute("SELECT tag_source FROM tb_recording WHERE song_id=%s",(sid,))
                entry=c.fetchone()
                if entry and entry['tag_source'] in ('existing','library','album','artist','unclassified','metadata'):
                    c.execute('SELECT style FROM tb_song WHERE id=%s',(sid,))
                    if c.fetchone()['style']!=genre:
                        retag(c,sid,genre.split(','))
                        c.execute("UPDATE tb_recording SET tag_source='library', tag_scores=NULL WHERE song_id=%s",(sid,))
    print('Inventory',len(rows),dict(stats),'retired',len(retired))


def report(c):
    PRIVATE.mkdir(exist_ok=True)
    c.execute("""SELECT persistent_id,title,artist,album,duration_ms,genre,tag_source,song_id,match_method
                FROM tb_library_track WHERE active=1 ORDER BY artist,title""")
    records=c.fetchall()
    for name,items in [('inventory',records),('missing',[r for r in records if not r['song_id']])]:
        path=PRIVATE/(name+'.csv')
        with path.with_suffix('.tmp').open('w',encoding='utf-8-sig',newline='') as out:
            writer=csv.DictWriter(out,fieldnames=list(records[0]))
            writer.writeheader()
            for r in items:
                writer.writerow({k:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v for k,v in r.items()})
        # Windows can briefly block an atomic rename while another process reads the CSV.
        for attempt in range(7):
            try:
                path.with_suffix('.tmp').replace(path)
                break
            except PermissionError:
                if attempt == 6:
                    raise
                time.sleep(min(0.1 * 2 ** attempt, 1))


def mc_put(file,key):
    target='myminio/discovify-data/'+key
    subprocess.run([ROOT/'minio/bin/mc.exe','cp','--quiet',file,target],check=True,stdout=subprocess.DEVNULL)
    status=json.loads(subprocess.check_output([ROOT/'minio/bin/mc.exe','stat','--json',target]))
    if status.get('size')!=file.stat().st_size:
        raise RuntimeError('Unexpected object size in storage')
    return os.getenv('MEDIA_BASE','http://localhost:9000/discovify-data').rstrip('/')+'/'+quote(key)


def original_file_match(file,candidate,choices,rows):
    # The export may expand an album subtitle while the original ID3 uses its short name.
    hits=[]
    for choice in choices:
        original=rows[choice['persistent_id']]
        short=norm(candidate['album'])
        if (all(signature(candidate)) and signature(candidate)==signature(choice) and short
                and original['filename']==file.name and original['size']==file.stat().st_size
                and abs(candidate['ms']-choice['ms'])<=250
                and '/' in choice['album'] and norm(choice['album'].split('/')[0])==short):
            hits.append(choice)
    return (hits[0],'original-file') if len(hits)==1 else None


def read_manifest(path):
    entries={}
    with path.open(encoding='utf-8-sig',newline='') as stream:
        for entry in csv.DictReader(stream):
            pid=entry['persistent_id'].upper()
            if (not re.fullmatch('[0-9A-F]{16}',pid) or pid in entries or
                    not re.fullmatch('[0-9a-f]{64}',entry['sha256']) or
                    not entry['source'].strip() or not entry['source_id'].strip()):
                raise ValueError('Invalid recording manifest entry for '+pid)
            entries[pid]=entry
    return entries


def ingest(c,folder,rights,art,apply,rows,manifest=None):
    c.execute("""SELECT persistent_id,title,artist,album,duration_ms ms,release_date,genre
                 FROM tb_library_track WHERE active=1 AND song_id IS NULL""")
    pending=defaultdict(list)
    pending_ids=set()
    for row in c.fetchall():
        pending[signature(row)].append(row)
        pending_ids.add(row['persistent_id'])
    if apply:
        alias=json.loads(subprocess.check_output([ROOT/'minio/bin/mc.exe','alias','list','myminio','--json']))
        if alias.get('URL','').rstrip('/') not in ('http://localhost:9000','http://127.0.0.1:9000'):
            raise ValueError('The local importer requires a loopback MinIO alias')
    imported=Counter()
    files=sorted(folder.rglob('*.mp3')) if manifest is None else (
        folder/(pid+'.mp3') for pid in manifest)
    for file in files:
        if manifest is not None and file.stem not in pending_ids:
            imported['already linked or inactive']+=1
            continue
        if file.is_symlink() or not file.is_file():
            if manifest is not None:
                raise ValueError('Missing or linked recording '+file.name)
            continue
        try:
            mp3=MP3(file)
        except (MutagenError, OSError):
            imported['invalid']+=1
            continue
        if not mp3.tags:
            imported['untagged']+=1
            continue
        candidate=dict(title=str(mp3.get('TIT2','')),artist=str(mp3.get('TPE1','')),
                       album=str(mp3.get('TALB','')),ms=round(mp3.info.length*1000))
        choices=pending.get(signature(candidate),[])
        result=match(candidate,choices) or original_file_match(file,candidate,choices,rows)
        if not result:
            imported['unmatched or ambiguous']+=1
            continue
        song,method=result
        note=rights
        if manifest is not None:
            if song['persistent_id']!=file.stem:
                raise ValueError('Recording would link to a different library entry: '+file.name)
            item=manifest[file.stem]
            note=f"{rights or ''} | {item['source']}:{item['source_id']}"
            if len(note)>512:
                raise ValueError('Recording provenance exceeds 512 characters')
        with file.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        if manifest is not None and digest!=item['sha256']:
            raise ValueError('Recording digest changed: '+file.name)
        c.execute('SELECT song_id FROM tb_recording WHERE sha256=%s',(digest,))
        if c.fetchone():
            imported['duplicate']+=1
            continue
        if not apply:
            pending[signature(candidate)].remove(song)
            imported['would import']+=1
            continue
        url=mc_put(file,'songs/'+digest+'.mp3')
        cover=None
        for photo in mp3.tags.getall('APIC'):
            ext='jpg' if photo.data.startswith(b'\xff\xd8\xff') else 'png' if photo.data.startswith(b'\x89PNG\r\n\x1a\n') else None
            if ext and len(photo.data)<=5*1024*1024:
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    path=Path(tmp)/('cover.'+ext)
                    path.write_bytes(photo.data)
                    cover=mc_put(path,'songCovers/'+digest+'.'+ext)
                break
        c.execute('SELECT id FROM tb_artist WHERE BINARY name=%s LIMIT 1',(song['artist'],))
        artist=c.fetchone()
        if artist:
            aid=artist['id']
        else:
            c.execute('INSERT INTO tb_artist(name,avatar) VALUES(%s,%s)',(song['artist'],art.image('artists',song['artist'])))
            aid=c.lastrowid
        genre=song['genre']
        if genre=='Other':
            genre=GENRES.get(str(mp3.get('TCON','')).casefold(),'Other')
        c.execute("""INSERT INTO tb_song(artist_id,name,album,duration,style,cover_url,audio_url,release_time)
                     VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                  (aid,song['title'],song['album'],str(candidate['ms']/1000),genre,cover,url,song['release_date']))
        sid=c.lastrowid
        retag(c,sid,genre.split(','))
        c.execute("""INSERT INTO tb_recording(song_id,source,tag_source,source_genres,sha256,rights_note) VALUES(%s,'mp3',%s,%s,%s,%s)""",
                  (sid,'library' if song['genre']!='Other' else 'id3',genre,digest,note))
        c.execute('UPDATE tb_library_track SET song_id=%s,match_method=%s WHERE persistent_id=%s',(sid,method,song['persistent_id']))
        pending[signature(candidate)].remove(song)
        imported['imported']+=1
    print('MP3',dict(imported))


def run(args):
    rows=read_xml(args.xml)
    gallery=Gallery(os.getenv('PUBLIC_API_BASE','http://localhost:8080'))
    with connect() as db,db.cursor() as c:
        c.execute("SELECT DATABASE() db, GET_LOCK('discovify.catalog-sync',1) acquired")
        lock=c.fetchone()
        if lock['db']!='discovify' or lock['acquired']!=1:
            raise RuntimeError('Unexpected schema or another importer is running')
        if args.init_demo:
            if args.apply and (PRIVATE/'demo-accounts.csv').exists():
                raise ValueError('Existing demo credentials found. Use ordinary sync.')
            from studio import reset_demo,seed
            reset_demo(c)
        sync(c,rows,args.init_demo,args.allow_shrink,args.top_p)
        if args.mp3:
            if not args.mp3.is_dir():
                raise ValueError('MP3 directory not found')
            manifest=read_manifest(args.manifest) if args.manifest else None
            ingest(c,args.mp3,args.rights,gallery,args.apply,rows,manifest)
        if args.init_demo:
            c.execute("SELECT COUNT(*) n FROM tb_song WHERE audio_url IS NOT NULL")
            if not c.fetchone()['n'] and args.apply:
                raise ValueError('Import at least one playable recording before creating demo data')
            seed(c,gallery,PRIVATE,args.apply)
        gallery.save(c)
        if args.apply:
            db.commit()
            report(c)
        else:
            db.rollback()
            print('Preview only. No records committed.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('xml',type=Path)
    p.add_argument('--apply',action='store_true',help='Commit changes, otherwise preview only')
    p.add_argument('--init-demo',action='store_true',help='Replace original sample accounts, playlists and artwork once')
    p.add_argument('--allow-shrink',action='store_true')
    p.add_argument('--mp3',type=Path,help='Local folder containing licensed MP3 files with ID3 tags')
    p.add_argument('--manifest',type=Path,help='Limit import to named persistent IDs and verify each SHA-256')
    p.add_argument('--rights',help='Source and redistribution rights for this batch')
    p.add_argument('--top-p',type=float,default=.83)
    p.add_argument('--watch',action='store_true',help='Monitor new exports of this XML at the same path')
    args=p.parse_args()
    if not 0 < args.top_p <= 1:
        p.error('Expected 0 < top-p <= 1')
    if args.watch and (args.init_demo or not args.apply or args.mp3):
        p.error('Watch mode is for --apply XML sync only')
    if args.manifest and not args.mp3:
        p.error('--manifest requires --mp3')
    if args.mp3 and args.apply and (not (args.rights or '').strip() or len(args.rights)>512):
        p.error('Provide --rights for the recordings you are importing')
    if not args.watch:
        run(args)
        return
    last=None
    while True:
        try:
            stamp=args.xml.stat().st_mtime_ns
            if stamp!=last and time.time()-args.xml.stat().st_mtime>3:
                run(args)
                last=stamp
        except Exception as exc:
            print('Sync skipped:',exc,file=sys.stderr)
        time.sleep(20)


if __name__=='__main__':
    main()
