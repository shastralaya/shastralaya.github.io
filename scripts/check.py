#!/usr/bin/env python3
"""Fail-closed checks of a fully generated GitHub Pages site."""
from __future__ import annotations
import argparse
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re


class LineReplay(HTMLParser):
    """Read exact original line text from semantic HTML without rewriting it."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=False
        self.parts=[]
        self.count=0
    def handle_starttag(self,tag,attrs):
        if tag=='span' and re.fullmatch(r'l\d+',dict(attrs).get('id') or ''):
            if self.active:raise ValueError('Nested original source lines')
            self.active=True;self.count+=1
    def handle_data(self,data):
        if self.active:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=='span' and self.active:self.active=False  # source lines hold text only, never nested spans


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.ids=[]
        self.language=False
    def handle_starttag(self, tag, attrs):
        attr=dict(attrs)
        if tag=='html':
            self.language=bool(attr.get('lang'))
        if 'id' in attr:self.ids.append(attr['id'])
        if tag in ('a','script','link') and (key:='href' if tag!='script' else 'src') in attr:
            self.links.append(attr[key])
        if tag in ('img','iframe') and 'src' in attr:
            self.links.append(attr['src'])


def check(out: Path) -> dict:
    files=[p for p in out.rglob('*') if p.is_file()]
    html_files=[p for p in files if p.suffix=='.html']
    english=json.loads((out/'english-build.json').read_text(encoding='utf-8'))
    gretil=json.loads((out/'gretil-build.json').read_text(encoding='utf-8'))
    manifest=json.loads((Path(__file__).resolve().parent.parent/'sources.json').read_text(encoding='utf-8'))
    n_en,n_sa=len(manifest['english']),len(manifest['gretil'])
    if len(english)!=n_en or len(gretil)!=n_sa:
        raise ValueError(f'Book source inventory differs from {n_en} English + {n_sa} Sanskrit e-texts')
    explanations=json.loads((out/'gita-explanations.json').read_text(encoding='utf-8'))
    expected=24 + len(english) + len(gretil) + sum(b["pages"] for b in english + gretil) + sum(1 + x['pages'] for x in explanations)  # 24 fixed pages incl. 404.html and /offline/
    if len(html_files)!=expected:
        raise ValueError(f'Unexpected HTML page count: {len(html_files)} (expected {expected})')
    # The only raster images allowed are the site's own share card and app icons.
    allowed_images={'assets/og-image.png','assets/icon-192.png','assets/icon-512.png','assets/screen-phone.png','assets/screen-wide.png'}
    if any(p.suffix.lower() in ('.pdf','.png','.jpg','.jpeg','.mp3') and p.relative_to(out).as_posix() not in allowed_images for p in files):
        raise ValueError('No scans/photographs/audio belong in the initial text-first build')
    for rel in ['index.html','assets/style.css','assets/app.js','assets/favicon.svg','gita/index.html','search/index.html','search/verses.json','search/index.json','sources/index.html','sitemap.xml','robots.txt','.nojekyll',
                '404.html','offline/index.html','downloads/gita-verses.json','downloads/gita-chapters.json','sw.js','manifest.webmanifest','assets/og-image.png','assets/icon-192.png','assets/icon-512.png',
                'assets/fonts/tiro-devanagari-sanskrit-devanagari-400-normal.woff2','assets/fonts/OFL-TiroDevanagariSanskrit.txt']:
        if not (out/rel).is_file():raise ValueError(f'Missing required file {rel}')
    data=json.loads((out/'search/verses.json').read_text(encoding='utf-8'))
    if len(data)!=701 or sorted(set(row['chapter'] for row in data))!=list(range(1,19)):
        raise ValueError('Search index incomplete')
    for n in range(1,19):
      for base in ['gita/']+[x['base'].lstrip('/') for x in explanations]:
        page=(out/f'{base}{n}/index.html').read_text(encoding='utf-8')
        matches=re.findall(r'<article class="verse" id="v(\d+)">',page)
        actual=[str(v['verse']) for v in data if v['chapter']==n]
        if matches!=actual:raise ValueError(f'Chapter {n} missing/duplicate verse anchors')
        for row in (v for v in data if v['chapter']==n):
            if row['text'].splitlines()[0].strip().replace('&','&amp;').replace('<','&lt;').replace('>','&gt;') not in page:
                raise ValueError(f'Gita verse {n}.{row["verse"]} text not rendered')
    # Every searchable text has exactly one per-book index, and it covers the
    # Gītā's 701 verses and every non-blank IAST source line.
    shards=json.loads((out/'search/index.json').read_text(encoding='utf-8'))
    if shards[0]['id']!='gita' or sorted(s['id'] for s in shards[1:])!=sorted(b['slug'] for b in gretil):
        raise ValueError('Search index list differs from the published Sanskrit texts')
    for shard in shards:
        if not re.fullmatch(r'/search/index/[a-z0-9-]+\.[0-9a-f]{12}\.json',shard['file']):
            raise ValueError(f'Unsafe search index path {shard["file"]}')
        rows=json.loads((out/shard['file'].lstrip('/')).read_text(encoding='utf-8'))
        if len(rows)!=shard['rows']:raise ValueError(f'{shard["id"]}: search row count differs')
        if shard['id']=='gita' and len(rows)!=701:raise ValueError('Gītā search index incomplete')
    originals=[p for p in (out/'downloads').glob('*.txt')]
    if len(originals)!=n_en+n_sa:raise ValueError(f'Expected exactly {n_en} English plus {n_sa} Sanskrit originals')
    for family,records in [('texts',english),('works',gretil)]:
        for book in records:
            slug=book['slug'];start=1;combined=[];total=0
            for segment in book['segments']:
                n=segment['number']
                if n != start:raise ValueError(f'{slug}: non-consecutive reading pages')
                path=out/(book['base'].lstrip('/') if family=='texts' else f'{family}/{slug}/')/f'{n}/index.html'
                if not path.is_file():raise ValueError(f'{slug}: missing reading page {n}')
                replay=LineReplay();replay.feed(path.read_bytes().decode('utf-8'))
                if replay.active:raise ValueError(f'{slug}: unclosed source line')
                expected_lines=segment['last_line']-segment['first_line']+1
                if replay.count!=expected_lines:raise ValueError(f'{slug}: line count changed in reading page {n}')
                combined.append(''.join(replay.parts));total+=replay.count;start+=1
            if total!=book['lines']:raise ValueError(f'{slug}: source line count differs')
            original_bytes=(out/f'downloads/{slug}.txt').read_bytes()
            original=original_bytes.decode('utf-8-sig' if family=='texts' else 'utf-8')
            if ''.join(combined)!=original:
                raise ValueError(f'{slug}: HTML reading pages differ from the complete source text')
            if hashlib.sha256(original_bytes).hexdigest()!=book['sha256']:
                raise ValueError(f'{slug}: source hash differs from verified build')
    # Offline packs hold exactly the published pages, byte for byte, in order.
    packs=json.loads((out/'packs/index.json').read_text(encoding='utf-8'))
    if not packs['books'] or 'gita' not in packs['works']:raise ValueError('Offline packs missing')
    def pack_pages(entry):
        if not re.fullmatch(r'/packs/[a-z0-9-]+\.[0-9a-f]{12}\.json\.gz',entry['file']):raise ValueError(f'Unsafe pack path {entry["file"]}')
        data=(out/entry['file'].lstrip('/')).read_bytes()
        if hashlib.sha256(data).hexdigest()[:12]!=entry['file'].rsplit('.',3)[1]:raise ValueError(f'{entry["file"]}: hash differs')
        lines=gzip.decompress(data).decode('utf-8').splitlines()
        head=json.loads(lines[0]);rows=[json.loads(x) for x in lines[1:]]
        if head!={'pack':1,'bases':entry['bases'],'pages':entry['pages']} or len(rows)!=entry['pages']:raise ValueError(f'{entry["file"]}: header differs')
        for url,body in rows:
            if not any(url.startswith(b) and re.fullmatch(r'(?:\d+/)?',url[len(b):]) for b in entry['bases']):raise ValueError(f'{entry["file"]}: stray page {url}')
            if (out/url.lstrip('/')/'index.html').read_text(encoding='utf-8')!=body:raise ValueError(f'{entry["file"]}: {url} differs from the published page')
        return [u for u,_ in rows]
    book_rows={base:pack_pages(entry) for base,entry in packs['books'].items()}
    for base,urls in book_rows.items():
        if urls[0]!=base or len(urls)!=len(set(urls)):raise ValueError(f'{base}: pack pages out of order')
    for work,entry in packs['works'].items():
        if pack_pages(entry)!=[u for b in entry['bases'] for u in book_rows[b]]:raise ValueError(f'{work}: work pack differs from its books')
    for page in html_files:
        parsed=PageLinks();parsed.feed(page.read_text(encoding='utf-8'))
        if not parsed.language:raise ValueError(f'Missing document language: {page.relative_to(out)}')
        if len(parsed.ids)!=len(set(parsed.ids)):raise ValueError(f'Duplicate HTML IDs: {page.relative_to(out)}')
        for href in parsed.links:
            if not href.startswith('/') or href.startswith('//'):continue
            bare=href.split('#',1)[0].split('?',1)[0]
            if not bare:continue
            dest=(out/bare.lstrip('/'))
            if dest.is_dir():dest=dest/'index.html'
            if not dest.is_file():raise ValueError(f'Broken internal link {href} in {page.relative_to(out)}')
        text=page.read_text(encoding='utf-8').lower()
        if any(marker in text for marker in ('anubhab_dey_public_resume', 'software engineer · devops', 'anubhabdey.in')):
            raise ValueError(f'Personal-site content leaked into {page.relative_to(out)}')
    return {'pages':len(html_files),'sanskrit_verses':len(data),'english_downloads':len(originals),'total_files':len(files),'bytes':sum(x.stat().st_size for x in files)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--site',type=Path,default=Path(__file__).resolve().parent.parent/'_site');args=p.parse_args()
    print('SITE_CHECK_OK',json.dumps(check(args.site)))


if __name__=='__main__':main()
