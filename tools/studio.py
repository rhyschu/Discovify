"""Create local sample content without copying personal playlists or listening history."""
from collections import Counter, defaultdict
from datetime import datetime,timedelta
import hashlib
import random
import secrets
import os
from art import BANNERS

SETS={
 'Pop': ['Open Windows','Checkout Line','One More Chorus','Songs for the Group Chat','The Long Way Home','Carry On Only','City Lights','Poolside Radio','Pop in Color','Front Seat DJ'],
 'Rock':['Exit 17','Garage Door Open','Amplifier Hour','Drive Till Dawn','Off the Record'],
 'Electronic':['Night Signals','After the Encore','Circuit Break','Off Peak','Analog Dreams'],
 'R&B':['Sunday Service','Side B','Slow Pour','Midnight Kitchen'],
 'Easy Listening':['Soft Focus','Window Seat','An Hour Offline'],
 'Classical':['Pages Turning','Chamber Light','Morning Study','The Quiet Room'],
 'Hip-hop':['Corner Store','Pass the Aux'],
 'Traditional':['Thread and Stone','Across the Water'],
 'Soundtrack':['End Credits','Opening Scene','The Last Reel'],
 'Country':['Two Lane Roads'],
 'Alternative':['Left of the Dial','The Back Room','All Ages Show','Bedroom Radio','Cut the Lights','Late Checkout'],
 'Hard Rock':['Soundcheck','Backline','Turn It Up'],
 'Metal':['Heavy Rotation','Down Tuning'],
 'Folk':['Back Porch','Letters Home','Quiet Company'],
 'Dance':['Lights Down','Closer to Midnight'],
 'Jazz':['Table for Two','After Hours'],
 'Reggae':['Island Time','One Drop'],
 'Punk':['Three Chords','Basement Show']
}
DESCRIPTIONS={
 'Pop':'Hooks for an open window and a full tank.',
 'Rock':'Guitars up front, with room for a quieter verse.',
 'Electronic':'Shifting rhythms and synths for the ride across town.',
 'R&B':'Voices and grooves for when the evening settles in.',
 'Easy Listening':'Gentle company for reading, cooking or doing nothing.',
 'Classical':'Take a breath between movements.',
 'Hip-hop':'A short set for the speakers on the stoop.',
 'Traditional':'Melodies passed from one generation to the next.',
 'Soundtrack':'Music for the scene you keep replaying.',
 'Country':'Stories from the passenger seat.',
 'Alternative':'A few favorites from the other end of the radio dial.',
 'Hard Rock':'Big amps, bigger choruses.',
 'Metal':'Riffs that leave a mark.',
 'Folk':'Songs that take their time telling a story.',
 'Dance':'A reason to stay for one more song.',
 'Jazz':'A late set for the corner table.',
 'Reggae':'Sit back and follow the bass line.',
 'Punk':'Short songs and a crowded room.'
}
NOTES=[
 'Found this on the train home. Glad I saved it.', 'I forgot how good this sounded in headphones.',
 'My roommate finally sent me the name of this one.', 'Putting this on my long run mix.',
 'I was supposed to be studying. Hit repeat instead.', 'Love how much space there is in this recording.',
 'A friend sent me this last winter and I still come back to it.', 'This sounds completely different in the car.',
 'The ending is my favorite part.', 'That opening gets me every time.', 'Any recommendations with a similar feel?',
 'I had this on an old mix and lost the track list.', 'This one makes a rainy commute a little easier.',
 'Does anyone know if there is a live version?', 'This made the cut for our road trip.',
 'I keep coming back for the little details in the background.', 'Finally found this after weeks of searching.',
 'Tried this on proper speakers today. Worth it.', 'Passed this along to my sister. She loved it.',
 'One of the few tracks my whole family agrees on.', 'This is the sound of my first apartment.',
 'I came here for one song and stayed for the whole album.']
FIRST='maya rowan lou sam emma zuri theo june iris nico dani kit theo max liv alex riley jay anika ellis lee harper sky arlo mina avery bailey rio oliver sage remy eden eli renee noa kai syd finn cam tess robin jamie roan evan rory mika drew jo'.split()
LAST='park river lane woods hart reed grey wells quinn stone brooks fox sol chen day cole'.split()


def reset_demo(c):
    c.execute("SELECT COUNT(*) n FROM tb_user WHERE email LIKE '%@example.test'")
    if c.fetchone()['n']:
        raise ValueError('Demo already exists. Use ordinary sync.')
    c.execute("SELECT COUNT(*) n FROM tb_admin WHERE username NOT REGEXP '^admin_[0-9]+$'")
    if c.fetchone()['n']:
        raise ValueError('Non-sample administrator found. Refusing reset.')
    c.execute('SELECT COUNT(*) n FROM tb_user')
    if c.fetchone()['n'] not in (0,66):
        raise ValueError('This initializer is only for the original sample or an empty database')
    for tab in ('listening_event','feedback','comment','user_favorite','playlist_binding','playlist',
                'banner','admin','user','genre','style'):
        c.execute('DELETE FROM tb_'+tab)


def featured(songs):
    if len(songs)>=25:
        available={g for song in songs for g in song['style'].split(',')}
        return [b for b in BANNERS if b[2] in available] or [('Now Playing','Explore the latest arrivals.','')]
    return [('First Spins','Meet the first records in the collection.',''),
            ('Side by Side','Two different sounds, one short set.',''),
            ('On Repeat','Rediscover a track you love.','')][:len(songs)]


def starter_playlists(c,art,songs):
    # Distinct short sets for a small playable collection.
    playlists=[]
    albums=defaultdict(list)
    for s in songs:
        albums[s['artist'],s['album']].append(s)
    mixes=[('First Spins','A short introduction to the collection.',songs)]
    for (artist,album),tracks in albums.items():
        if 2<=len(tracks)<len(songs):
            mixes.append((album.split('/')[0][:42],f'A closer listen to {artist}.',tracks))
    for title,intro,tracks in mixes:
        names=list(dict.fromkeys(s['artist'] for s in tracks))
        genres={s['style'].split(',')[0] for s in tracks}
        category=next(iter(genres)) if len(genres)==1 else None
        c.execute('INSERT INTO tb_playlist(title,style,introduction,cover_url,owner_id,is_public) VALUES(%s,%s,%s,%s,(SELECT user_id FROM tb_admin),TRUE)',
                  (title,category,intro,art.image('playlists',title,len(playlists))))
        pid=c.lastrowid
        c.executemany('INSERT INTO tb_playlist_binding(playlist_id,song_id) VALUES(%s,%s)',[(pid,x['id']) for x in tracks])
        playlists.append((pid,title,names))
    return playlists


def collections_for_catalog(c,art,songs,randomizer):
    groups=defaultdict(list)
    for song in songs:
        for genre in song['style'].split(','):
            groups[genre].append(song)
    c.execute('SELECT banner_url FROM tb_banner')
    banners={row['banner_url'].rsplit('/',1)[-1] for row in c.fetchall() if row['banner_url']}
    added=0
    for n,(title,caption,_) in enumerate(featured(songs)):
        url=art.image('banners',title,n,caption)
        if url.rsplit('/',1)[-1] not in banners:
            c.execute('INSERT INTO tb_banner(banner_url,status) VALUES(%s,0)',(url,))
            added+=1
    c.execute('SELECT id,title FROM tb_playlist WHERE is_public=1 AND owner_id=(SELECT user_id FROM tb_admin)')
    existing={r['title'].casefold() for r in c.fetchall()}
    c.execute('SELECT playlist_id,song_id FROM tb_playlist_binding WHERE playlist_id IN (SELECT id FROM tb_playlist WHERE owner_id=(SELECT user_id FROM tb_admin) AND is_public=1)')
    memberships=defaultdict(set)
    for row in c.fetchall():
        memberships[row['playlist_id']].add(row['song_id'])
    used={frozenset(ids) for ids in memberships.values()}
    exposure=Counter(sid for songs_in_mix in memberships.values() for sid in songs_in_mix)
    playlists=[]
    for genre,titles in SETS.items():
        candidates=groups[genre]
        if len(candidates)<5:
            continue
        for title in titles:
            if title.casefold() in existing:
                continue
            for _ in range(25):
                pool=randomizer.sample(candidates,len(candidates))
                pool.sort(key=lambda s: (exposure[s['id']], s['style'].split(',')[0]!=genre))
                size=min(len(pool),max(5,min(int(len(pool)*.7),randomizer.randint(15,27))))
                picks=[]
                for cap in (2,4,100):
                    for s in pool:
                        if len(picks)>=size: break
                        if s not in picks and sum(o['artist']==s['artist'] for o in picks)<cap:
                            picks.append(s)
                signature=frozenset(s['id'] for s in picks)
                if signature not in used: break
            else: continue
            used.add(signature)
            exposure.update(signature)
            names=list(dict.fromkeys(s['artist'] for s in picks))
            intro=(DESCRIPTIONS[genre]+' Featuring '+', '.join(names[:3])+'.')[:255]
            c.execute('INSERT INTO tb_playlist(title,style,introduction,cover_url,owner_id,is_public) VALUES(%s,%s,%s,%s,(SELECT user_id FROM tb_admin),TRUE)',
                      (title,genre,intro,art.image('playlists',title,len(existing)+len(playlists))))
            pid=c.lastrowid
            playlists.append((pid,title,names))
            c.executemany('INSERT INTO tb_playlist_binding(playlist_id,song_id) VALUES(%s,%s)',[(pid,s['id']) for s in picks])
    if not existing and not playlists and songs:
        playlists=starter_playlists(c,art,songs)
    return groups,playlists,added


def seed(c,art,private,apply):
    randomizer=random.Random(2027)
    def password():
        return 'D9'+secrets.token_hex(7)
    def digest(pwd):
        # Compatible with existing local login handlers.
        return hashlib.md5(pwd.encode()).hexdigest()
    admin=password()
    email = os.getenv('DISCOVIFY_ADMIN_EMAIL', 'admin@example.test')
    accounts=['role,login,password','admin,admin,'+admin]
    c.execute("INSERT INTO tb_user(username,email,password,create_time,update_time,status) VALUES('admin',%s,%s,NOW(),NOW(),0)",
              (email,digest(admin)))
    c.execute("INSERT INTO tb_admin(username,user_id) VALUES ('admin',%s)",(c.lastrowid,))
    c.execute('SELECT id,name FROM tb_artist')
    for a in c.fetchall():
        c.execute('UPDATE tb_artist SET avatar=%s WHERE id=%s',(art.image('artists',a['name']),a['id']))
    c.execute('SELECT s.id,s.name,s.style,s.album,a.name artist FROM tb_song s JOIN tb_artist a ON a.id=s.artist_id ORDER BY s.id')
    songs=c.fetchall()
    groups,playlists,_=collections_for_catalog(c,art,songs,randomizer)
    now=datetime.now().replace(microsecond=0)
    members=[]
    for i,name in enumerate(FIRST):
        username=name+'_'+LAST[i%len(LAST)]
        email=username+'@example.test'
        status=int(i>=len(FIRST)-3)
        role='disabled' if status else 'new' if i<3 else 'casual' if i%3 else 'regular'
        pwd=password()
        if not any(x.startswith(role+',') for x in accounts):
            accounts.append(f'{role},{email},{pwd}')
        created=now-timedelta(days=randomizer.randint(65,400))
        genre=randomizer.choice([g for g in groups if groups[g]] or ['Pop'])
        c.execute('''INSERT INTO tb_user(username,password,email,user_avatar,introduction,create_time,update_time,status)
                     VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',
                  (username,digest(pwd),email,art.image('users',name+' '+LAST[i%len(LAST)],i),
                   randomizer.choice(['Always looking for more ','My Sunday rotation starts with ','Here for the '])+genre.lower()+'.',created,created,status))
        uid=c.lastrowid
        if role in ('disabled','new'): continue
        members.append(uid)
        count=randomizer.randint(4,10) if role=='casual' else randomizer.randint(22,46)
        limit=min(max(0,len(songs)-1),count)
        if len(songs)<6 and role=='casual':
            limit=min(1,limit)
        picks=randomizer.sample(songs,limit)
        for s in picks:
            c.execute('INSERT INTO tb_user_favorite(user_id,type,song_id,create_time) VALUES(%s,0,%s,%s)',
                      (uid,s['id'],now-timedelta(hours=randomizer.randint(1,1250))))
        for pid,_,_ in randomizer.sample(playlists,min(len(playlists),randomizer.randint(1,6))):
            c.execute('INSERT INTO tb_user_favorite(user_id,type,playlist_id,create_time) VALUES(%s,1,%s,%s)',
                      (uid,pid,now-timedelta(hours=randomizer.randint(1,1250))))
    sample_comments(c,songs,playlists,members,now,randomizer)
    print('Demo:',len(FIRST),'listeners,',len(playlists),'playlists,',len(featured(songs)),'banners')
    if apply:
        private.mkdir(exist_ok=True)
        with (private/'demo-accounts.csv').open('x',encoding='utf8') as f:
            f.write('\n'.join(accounts)+'\n')


def sample_comments(c,songs,playlists,members,now,randomizer):
    def comment(text,sid=None,pid=None):
        c.execute('''INSERT INTO tb_comment(user_id,type,song_id,playlist_id,content,create_time,like_count)
                     VALUES(%s,%s,%s,%s,%s,%s,%s)''',
                  (randomizer.choice(members),int(pid is not None),sid,pid,text[:255],
                   now-timedelta(minutes=randomizer.randint(10,85000)),int(randomizer.expovariate(.13))))
    for i,s in enumerate(randomizer.sample(songs,min(len(songs),105))):
        text=NOTES[i] if i<len(NOTES) else randomizer.choice([
            'Has anyone heard {artist} play {name} live?', 'Any other tracks like {name} I should try?',
            'Came back to {album} just for this.', 'I sent {name} to my brother and he knew it instantly.',
            'First time hearing {artist}. Where should I start?', '{name} is going straight on my commute mix.',
            'I nearly skipped {name}. So glad I didn’t.', 'I could listen to {artist} all afternoon.'
        ]).format(**s)
        comment(text,sid=s['id'])
    for pid,title,names in playlists:
        comment(randomizer.choice(['Saved {} for the weekend.', 'Just put {} on for my shift.','Can we get a second volume of {}?',
                                  'I keep finding new favorites on {}.', 'I sent {} to our group chat.']).format(title),pid=pid)


def extend_demo(c,art):
    # Only use demo profiles that already have activity. Leave empty accounts empty.
    c.execute('SELECT id, username, email, status FROM tb_user WHERE id NOT IN (SELECT user_id FROM tb_admin)')
    accounts=c.fetchall()
    expected={name+'_'+LAST[i%len(LAST)] for i,name in enumerate(FIRST)}
    if not accounts or any(r['username'] not in expected or r['email']!=r['username']+'@example.test'
                           for r in accounts):
        raise ValueError('This operation is for an existing demo-only catalog')
    c.execute('SELECT DISTINCT user_id FROM tb_user_favorite')
    active={r['user_id'] for r in c.fetchall()}
    members=[r['id'] for r in accounts if not r['status'] and r['id'] in active]
    c.execute('''SELECT s.id,s.name,s.style,s.album,a.name artist
                 FROM tb_song s JOIN tb_artist a ON a.id=s.artist_id
                 WHERE s.audio_url IS NOT NULL AND s.audio_url<>'' ORDER BY s.id''')
    songs=c.fetchall()
    if len(songs)<25:
        raise ValueError('Add at least 25 playable songs before expanding the demo')
    randomizer=random.Random(2027)
    _,playlists,banners=collections_for_catalog(c,art,songs,randomizer)
    if members and playlists:
        c.execute('SELECT DISTINCT song_id FROM tb_comment WHERE song_id IS NOT NULL')
        commented={r['song_id'] for r in c.fetchall()}
        candidates=[s for s in songs if s['id'] not in commented]
        sample_comments(c,candidates,playlists,members,datetime.now().replace(microsecond=0),randomizer)
    print('Additions:',len(playlists),'playlists,',banners,'banners')


if __name__=='__main__':
    import argparse
    from art import Gallery
    from library import connect, PRIVATE

    parser=argparse.ArgumentParser(description='Add new collections to a local demo installation')
    parser.add_argument('--apply',action='store_true',help='Commit the additions')
    args=parser.parse_args()
    if not (PRIVATE/'demo-accounts.csv').is_file():
        parser.error('No demo installation found')
    gallery=Gallery(os.getenv('PUBLIC_API_BASE','http://localhost:8080'))
    with connect() as db,db.cursor() as cursor:
        cursor.execute("SELECT DATABASE() db, GET_LOCK('discovify.catalog-sync',1) acquired")
        lock=cursor.fetchone()
        if lock['db']!='discovify' or lock['acquired']!=1:
            raise RuntimeError('Unexpected schema or another sync is running')
        extend_demo(cursor,gallery)
        gallery.save(cursor)
        if args.apply:
            db.commit()
        else:
            db.rollback()
            print('Preview only. No records committed.')
