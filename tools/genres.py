"""Refresh the playable catalog from stable metadata priors and acoustic neighbors."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shutil
import subprocess
from urllib.parse import quote, unquote
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from library import ROOT, STYLES, add_votes, choose, connect, retag, tag_index, norm, edition


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def media(url):
    # Never let a catalog row choose a network host or local filesystem path.
    root=os.getenv('MEDIA_BASE','http://localhost:9000/discovify-data').rstrip('/')+'/songs/'
    if not url.startswith(root):
        raise ValueError('Unexpected media origin')
    name=url[len(root):]
    if '/' in unquote(name) or '\\' in unquote(name) or not name.lower().endswith('.mp3'):
        raise ValueError('Unexpected audio key')
    opener=build_opener(ProxyHandler({}),NoRedirects())
    with opener.open(root+quote(unquote(name),safe=''),timeout=20) as stream:
        data=stream.read(64*1024**2+1)
    if len(data)>64*1024**2:
        raise ValueError('File over 64 MiB')
    return data


def features(samples):
    # Relative energy, dynamics and onset change. No lyrics or identifying audio is exported.
    frames=np.lib.stride_tricks.sliding_window_view(samples,1024)[::512]
    power=np.abs(np.fft.rfft(frames*np.hanning(1024)))**2
    levels=power.sum(axis=1)
    if levels.max()<1e-6:
        raise ValueError('Silent excerpt')
    power=power[levels>levels.max()*1e-5]
    if len(power)<24:
        raise ValueError('Short excerpt')
    edges=np.geomspace(3,513,17).astype(int)
    bands=np.column_stack([power[:,lo:hi].sum(axis=1) for lo,hi in zip(edges,edges[1:])])
    rel=np.log1p(1000*bands/(bands.sum(axis=1,keepdims=True)+1e-9))
    flux=np.maximum(0,np.diff(rel,axis=0)).sum(axis=1)
    return np.r_[rel.mean(axis=0),rel.std(axis=0),np.percentile(flux,[25,50,90,99])]


def extract(song,ffmpeg):
    try:
        audio=media(song['audio_url'])
        start=min(35.,float(song['duration'] or 0)*.28)
        cmd=[ffmpeg,'-nostdin','-v','error','-protocol_whitelist','pipe','-threads','1',
             '-i','pipe:0','-ss',str(start),'-t','24','-map','0:a:0','-ac','1','-ar','12000',
             '-f','f32le','pipe:1']
        def decode():
            return subprocess.run(cmd,input=audio,capture_output=True,timeout=40,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        result=decode()
        if result.returncode and audio.startswith(b'ID3'):
            # A large embedded picture can be misdetected as a transport stream on stdin.
            pos=cmd.index('-i')
            cmd[pos:pos]=['-f','mp3']
            result=decode()
        result.check_returncode()
        return features(np.frombuffer(result.stdout,dtype='<f4')),None
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        return None,type(error).__name__


def prior(song,index):
    weights=Counter()
    tags=[g for g in (song['library'] or song['seed'] or '').split(',') if g in STYLES and g!='Other']
    for i,g in enumerate(tags):
        weights[g]=1. if i==0 else .56
    artist=norm(song['artist'])
    album=index[0].get((artist,edition(song['album'])),{})
    if sum(album.values())>=2:
        add_votes(weights,album,.55)
    history=index[1].get(artist,{})
    if sum(history.values())>=4:
        add_votes(weights,history,.35)
    return weights


def predict(songs,results,index,top_p):
    anchors=[prior(song,index) for song in songs]
    valid=[i for i,(feat,_) in enumerate(results) if feat is not None]
    neighbors={}
    # Tiny catalogs offer no reliable comparison group. Retain metadata only.
    if len(valid)>=13:
        vectors=StandardScaler().fit_transform([results[i][0] for i in valid])
        search=NearestNeighbors(n_neighbors=min(12,len(valid)-1),algorithm='brute').fit(vectors)
        distances,indices=search.kneighbors()
        for i,ds,js in zip(valid,distances,indices):
            neighbors[i]=[(valid[j],1/max(.25,d)) for j,d in zip(js,ds)]
    prevalence=Counter(label for a in anchors for label in a)
    for i,base in enumerate(anchors):
        votes=Counter()
        support=Counter()
        for j,weight in neighbors.get(i,[]):
            add_votes(votes,anchors[j],weight)
            support.update(anchors[j].keys())
        # Discount ubiquitous labels. A single unusual neighbor cannot create a label.
        votes={g:v/max(1,prevalence[g])**.4 for g,v in votes.items() if support[g]>=3}
        score=base.copy()
        if votes:
            add_votes(score,votes,.42 if base else 1.)
        source='audio+metadata' if votes else 'metadata'
        if not base:
            source='audio' if votes else 'unclassified'
        normalized={g:round(w/score.total(),6) for g,w in score.items()}
        yield choose(score,top_p),source,normalized


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ffmpeg',default=os.getenv('FFMPEG','ffmpeg'))
    parser.add_argument('--top-p',type=float,default=.83)
    parser.add_argument('--workers',type=int,choices=range(1,9),default=3)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--apply',action='store_true')
    mode.add_argument('--activity-only',action='store_true',
                      help='Build the optional local Discover activity index without changing any SQL rows.')
    args=parser.parse_args()
    if not 0<args.top_p<=1 or not shutil.which(args.ffmpeg):
        parser.error('Check the FFmpeg path and choose 0 < top-p <= 1')
    with connect() as db,db.cursor() as c:
        c.execute("SELECT DATABASE() db, GET_LOCK('discovify.catalog-sync',1) acquired")
        lock=c.fetchone()
        if lock['db']!='discovify' or lock['acquired']!=1:
            raise RuntimeError('Unexpected database or another sync is running')
        c.execute('SELECT artist,album,raw_genre raw FROM tb_library_track WHERE active')
        index=tag_index(c.fetchall())
        c.execute("""SELECT s.id,s.audio_url,s.duration,s.name title,s.album,a.name artist,s.style,
                    COALESCE(r.source_genres,s.style) seed,l.genre library
                    FROM tb_song s JOIN tb_artist a ON a.id=s.artist_id
                    LEFT JOIN tb_recording r ON r.song_id=s.id
                    LEFT JOIN (SELECT song_id, MIN(NULLIF(genre,'Other')) genre FROM tb_library_track
                               WHERE active GROUP BY song_id) l ON l.song_id=s.id
                    WHERE s.audio_url IS NOT NULL AND s.audio_url<>'' ORDER BY s.id""")
        songs=c.fetchall()
        db.commit()
        with ThreadPoolExecutor(args.workers) as pool:
            results=list(pool.map(lambda s:extract(s,args.ffmpeg),songs))
        failed={s['id']:err for s,(_,err) in zip(songs,results) if err}
        print('Decoded',len(songs)-len(failed),'/',len(songs),'failures',list(failed.items())[:12])
        if args.activity_only:
            # The third value from the end is the median positive spectral change.
            values = {str(s["id"]): [s["title"], s["artist"], s["album"] or "", round(float(f[-3]), 5)]
                      for s, (f, _) in zip(songs, results) if f is not None}
            if not values or failed:
                raise RuntimeError("Incomplete analysis. Existing activity index left untouched.")
            target = ROOT / "recommender/data/activity.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            staging = target.with_suffix(".tmp")
            staging.write_text(json.dumps(values, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            staging.replace(target)
            print("Indexed activity for", len(values), "tracks. No database changes.")
            return
        if failed and args.apply:
            raise RuntimeError('Audio unavailable. No tags changed.')
        totals=Counter()
        changed=0
        for s,(labels,source,weights) in zip(songs,predict(songs,results,index,args.top_p)):
            totals[len(labels)]+=1
            changed+=int(','.join(labels)!=s['style'])
            if args.apply:
                c.execute('SELECT style,audio_url FROM tb_song WHERE id=%s FOR UPDATE',(s['id'],))
                current=c.fetchone()
                if not current or any(current[k]!=s[k] for k in ('style','audio_url')):
                    raise RuntimeError('Song changed during analysis. Retry.')
                retag(c,s['id'],labels)
                c.execute("""INSERT INTO tb_recording(song_id,source,tag_source,source_genres,tag_scores)
                    VALUES(%s,'existing',%s,%s,%s) ON DUPLICATE KEY UPDATE
                    tag_source=VALUES(tag_source),tag_scores=VALUES(tag_scores)""",
                    (s['id'],source,s['seed'],json.dumps(weights)))
        print('Tags per song',dict(totals),'changed',changed)
        if args.apply:
            db.commit()
        else:
            print('Preview only.')


if __name__=='__main__':
    main()
