"""Small vector prints for the demo catalog. No remote images or font downloads."""
import hashlib
import math
import uuid
from html import escape
from textwrap import wrap

PALETTES = [
    ('142637','44ceb0','f8e7ae'),('3c1849','f76270','ffdf99'),
    ('202067','99acff','ecfd86'),('193e35','a6d158','fff6db'),
    ('602141','eb8da4','fff3dc'),('352339','e47940','ffcc62'),
    ('112a4c','3689e5','d9f6fa'),('1b2937','bb96ff','fdb892')]
BANNERS = [
    ('Night Signals','Electronic cuts for the last train home.','Electronic'),
    ('Garage Door Open','Guitars with a little more bite.','Rock'),
    ('Soft Focus','Slow down with a set of quiet favorites.','Easy Listening'),
    ('Chamber Light','A quiet hour with the orchestra.','Classical'),
    ('Open Windows','One more mile, one more chorus.','Pop'),
    ('Sunday Service','A little soul for a slow morning.','R&B')]


def motif(i, accent, paper, base):
    if i % 3 == 0:
        lines = ''.join(f'<path d="M -60 {y} Q 100 {y+120} 220 {y} T 520 {y}" fill="none" stroke="{paper}" stroke-width="3"/>' for y in range(215,455,11))
        return f'<circle cx="250" cy="186" r="145" fill="{accent}"/>'+lines
    if i % 3 == 1:
        petals = ''.join(f'<ellipse cx="225" cy="113" rx="34" ry="96" transform="rotate({d} 225 225)" fill="{accent}" stroke="{base}" stroke-width="2"/>' for d in range(0,360,15))
        return petals+f'<circle cx="225" cy="225" r="73" fill="{paper}"/><circle cx="225" cy="225" r="12" fill="{base}"/>'
    return ''.join(f'<rect x="{20+k*19}" y="{225-h//2}" width="12" height="{h}" rx="6" fill="{accent if k%3 else paper}"/>' for k in range(22) for h in [int(42+330*abs(math.cos(k*.37+i)*math.sin(k*.21))) ])


def print_svg(kind, title, n, sub=''):
    base, accent, paper = ['#'+v for v in PALETTES[n % len(PALETTES)]]
    width,height = (1500,340) if kind=='banners' else (480,480)
    drawing = motif(n,accent,paper,base)
    if kind=='banners':
        body=f"""<g transform="translate(918,-52)">{drawing}</g>
        <text x="95" y="83" fill="{accent}" font-size="20" letter-spacing="5">DISCOVIFY   /   VOL. {n+1:02}</text>
        <text x="90" y="197" font-size="{min(92, int(1370/len(title)))}" font-weight="800" letter-spacing="-4">{escape(title)}</text>
        <text x="96" y="260" font-size="29">{escape(sub)}</text>"""
    elif kind=='playlists':
        lines=wrap(title,width=15)
        body=f'<g transform="translate(140,-84) scale(.9)">{drawing}</g><text x="30" y="46" font-size="18" letter-spacing="4">D / {n+1:02}</text>'
        for j,line in enumerate(reversed(lines)):
            body+=f'<text x="30" y="{438-j*52}" font-size="{min(46, int(710/len(line)))}" font-weight="800">{escape(line)}</text>'
    else:
        initials=''.join(w[0] for w in title.split()[:2]).upper()[:2]
        body=f"""<g opacity=".6">{drawing}</g><circle cx="240" cy="240" r="131" fill="{base}"/>
        <text x="240" y="285" font-size="126" font-weight="bold" text-anchor="middle">{escape(initials)}</text>"""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" fill="{paper}" font-family="Arial,sans-serif"><rect width="100%" height="100%" fill="{base}"/>{body}</svg>'.encode()


class Gallery:
    def __init__(self, base):
        self.url=base.rstrip('/')+'/artwork/'
        self.rows={}

    def image(self,kind,title,n=None,sub=''):
        if n is None:
            n=int(hashlib.sha256(title.encode()).hexdigest()[:7],16)
        data=print_svg(kind,title,n,sub)
        key=str(uuid.uuid5(uuid.NAMESPACE_URL,hashlib.sha256((kind+':'+title).encode()+data).hexdigest()))
        self.rows[key]=(key,kind,'image/svg+xml',data)
        return self.url+key

    def save(self,c):
        if self.rows:
            c.executemany('INSERT INTO tb_artwork(id,kind,mime,content) VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE id=id',list(self.rows.values()))
