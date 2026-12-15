"""Attach artwork to linked recordings without changing audio, playlists or user uploads."""
import argparse
import hashlib
import os
import re
import uuid
from collections import Counter
from pathlib import Path

from library import PRIVATE, connect


def image(path):
    if path.is_symlink() or not 0 < path.stat().st_size <= 5 * 1024 * 1024:
        raise ValueError('Unexpected artwork file: ' + path.name)
    data = path.read_bytes()
    if data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9'):
        mime = 'image/jpeg'
    elif data.startswith(b'\x89PNG\r\n\x1a\n') and data[-8:] == b'IEND\xaeB\x60\x82':
        mime = 'image/png'
    else:
        raise ValueError('Expected a complete JPEG or PNG: ' + path.name)
    key = str(uuid.uuid5(uuid.NAMESPACE_URL, 'discovify:album:' + hashlib.sha256(data).hexdigest()))
    return key, mime, data


def attach(cursor, folder, prefix):
    cursor.execute("""SELECT l.persistent_id, s.id, s.cover_url
                      FROM tb_library_track l JOIN tb_song s ON l.song_id=s.id
                      WHERE l.active=1 ORDER BY s.id""")
    seen = set()
    result = Counter()
    for row in cursor.fetchall():
        if row['cover_url']:
            result['preserved'] += 1
            continue
        pid = row['persistent_id']
        if not re.fullmatch('[0-9A-F]{16}', pid):
            raise ValueError('Invalid library identifier')
        path = folder / (pid + '.image')
        if not path.exists():
            result['missing'] += 1
            continue
        key, mime, data = image(path)
        if key not in seen:
            cursor.execute("""INSERT INTO tb_artwork(id,kind,mime,content)
                              VALUES (%s,'albums',%s,%s)
                              ON DUPLICATE KEY UPDATE id=id""", (key, mime, data))
            seen.add(key)
        cursor.execute("""UPDATE tb_song SET cover_url=%s
                          WHERE id=%s AND (cover_url IS NULL OR cover_url='')""",
                       (prefix + key, row['id']))
        if cursor.rowcount != 1:
            raise RuntimeError('Song changed during import. Please retry.')
        result['linked'] += 1
    print('Tracks:', dict(result), 'Distinct images used for additions:', len(seen))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Commit new links')
    args = parser.parse_args()
    folder = PRIVATE / 'album-import'
    if not folder.is_dir() or folder.is_symlink():
        parser.error('Export local artwork first with tools/export-covers.ps1')
    prefix = os.getenv('PUBLIC_API_BASE', 'http://localhost:8080').rstrip('/') + '/artwork/'
    with connect() as db, db.cursor() as cursor:
        cursor.execute("SELECT DATABASE() db, GET_LOCK('discovify.catalog-sync',1) acquired")
        lock = cursor.fetchone()
        if lock['db'] != 'discovify' or lock['acquired'] != 1:
            raise RuntimeError('Unexpected schema or another sync is running')
        attach(cursor, folder, prefix)
        if args.apply:
            db.commit()
        else:
            db.rollback()
            print('Preview only. No records committed.')


if __name__ == '__main__':
    main()
