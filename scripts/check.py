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
import sys


class LineReplay(HTMLParser):
    """Read exact original line text from semantic HTML without rewriting it.

    Lines are put back in the order of their numbers (id="lN"), not the
    order they are shown in: a page may show a verse's Sanskrit before the
    translation that precedes it in the source. Every number must appear
    exactly once and the numbers must run without a gap."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=None
        self.lines={}
        self.count=0
    def handle_starttag(self,tag,attrs):
        m=re.fullmatch(r'l(\d+)',dict(attrs).get('id') or '') if tag=='span' else None
        if m:
            if self.active is not None:raise ValueError('Nested original source lines')
            n=int(m.group(1))
            if n in self.lines:raise ValueError(f'Source line {n} shown twice')
            self.active=n;self.lines[n]=[];self.count+=1
    def handle_data(self,data):
        if self.active is not None:self.lines[self.active].append(data)
    def handle_endtag(self,tag):
        if tag=='span' and self.active is not None:self.active=None  # source lines hold text only, never nested spans
    @property
    def parts(self):
        keys=sorted(self.lines)
        if keys and keys!=list(range(keys[0],keys[0]+len(keys))):raise ValueError('Source lines missing from a page')
        return [''.join(self.lines[k]) for k in keys]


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
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from build import VERIFY_FILE,INDEXNOW_KEY,SITE_ORIGIN
    # Search Console ownership files are not pages.
    html_files=[p for p in files if p.suffix=='.html' and not (p.parent==out and VERIFY_FILE.fullmatch(p.name))]
    english=json.loads((out/'english-build.json').read_text(encoding='utf-8'))
    gretil=json.loads((out/'gretil-build.json').read_text(encoding='utf-8'))
    manifest=json.loads((Path(__file__).resolve().parent.parent/'sources.json').read_text(encoding='utf-8'))
    n_en,n_sa=len(manifest['english']),len(manifest['gretil'])
    if len(english)!=n_en or len(gretil)!=n_sa:
        raise ValueError(f'Book source inventory differs from {n_en} English + {n_sa} Sanskrit e-texts')
    explanations=json.loads((out/'gita-explanations.json').read_text(encoding='utf-8'))
    expected=26 + len(english) + len(gretil) + sum(b["pages"] for b in english + gretil) + sum(1 + x['pages'] for x in explanations)  # 26 fixed pages incl. 404.html, /offline/, /about/ and /bookmarks/
    if len(html_files)!=expected:
        raise ValueError(f'Unexpected HTML page count: {len(html_files)} (expected {expected})')
    # The only raster images allowed are the site's own share card and app icons.
    allowed_images={'assets/og-image.png','assets/icon-192.png','assets/icon-512.png','assets/screen-phone.png','assets/screen-wide.png'}
    if any(p.suffix.lower() in ('.pdf','.png','.jpg','.jpeg','.mp3') and p.relative_to(out).as_posix() not in allowed_images for p in files):
        raise ValueError('No scans/photographs/audio belong in the initial text-first build')
    for rel in ['index.html','assets/style.css','assets/app.js','assets/favicon.svg','gita/index.html','search/index.html','search/verses.json','search/index.json','sources/index.html','about/index.html','sitemap.xml','robots.txt','llms.txt',f'{INDEXNOW_KEY}.txt','.nojekyll',
                '404.html','offline/index.html','bookmarks/index.html','downloads/gita-verses.json','downloads/gita-chapters.json','sw.js','manifest.webmanifest','assets/og-image.png','assets/icon-192.png','assets/icon-512.png',
                'assets/fonts/tiro-devanagari-sanskrit-devanagari-400-normal.woff2','assets/fonts/OFL-TiroDevanagariSanskrit.txt']:
        if not (out/rel).is_file():raise ValueError(f'Missing required file {rel}')
    # The sitemap lists exactly the indexable pages: every page but
    # 404.html and the reader's own bookmarks page, which say noindex.
    sitemap_files=[out/'sitemap.xml'] if '<urlset' in (out/'sitemap.xml').read_text(encoding='utf-8') else sorted(out.glob('sitemap-*.xml'))
    listed=[u for f in sitemap_files for u in re.findall(r'<loc>([^<]+)</loc>',f.read_text(encoding='utf-8'))]
    folder=lambda p:p.relative_to(out).parent.as_posix()
    pages={SITE_ORIGIN+('/' if folder(p)=='.' else f'/{folder(p)}/') for p in html_files if p.name=='index.html' and folder(p)!='bookmarks'}
    if '<meta name="robots" content="noindex">' not in (out/'bookmarks/index.html').read_text(encoding='utf-8'):raise ValueError('The bookmarks page must not be indexed')
    if len(listed)!=len(set(listed)) or set(listed)!=pages:
        raise ValueError(f'Sitemap differs from the pages: {sorted(set(listed)^pages)[:5]}')
    if (out/f'{INDEXNOW_KEY}.txt').read_text(encoding='utf-8')!=INDEXNOW_KEY:raise ValueError('IndexNow key file differs')
    data=json.loads((out/'search/verses.json').read_text(encoding='utf-8'))
    if len(data)!=701 or sorted(set(row['chapter'] for row in data))!=list(range(1,19)):
        raise ValueError('Search index incomplete')
    for n in range(1,19):
      for base in ['gita/']+[x['base'].lstrip('/') for x in explanations]+[b['base'].lstrip('/') for b in manifest['english'] if b.get('verses')]:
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
    sanskrit=[s for s in shards if s['kind']!='english'];translated=[s for s in shards if s['kind']=='english']
    if shards[0]['id']!='gita' or sorted(s['id'] for s in sanskrit[1:])!=sorted(b['slug'] for b in gretil):
        raise ValueError('Search index list differs from the published Sanskrit texts')
    if sorted((s['id'],s['base']) for s in translated)!=sorted((f"en-{b['slug']}",b['base']) for b in english):
        raise ValueError('Search index list differs from the published translations')
    # Every work is found by its everyday name, once, and opens a real page.
    named=[s for s in shards if s.get('home')]
    if len({s['work'] for s in named})!=len(named) or {s['work'] for s in shards if s['work']!=s['id']}-{s['work'] for s in named}:
        raise ValueError('Search: a work has no entry, or two')
    for s in named:
        if not s.get('name') or not (out/s['home'].lstrip('/')/'index.html').is_file():raise ValueError(f'Search: {s["id"]} has no name or home')
    for shard in shards:
        if not re.fullmatch(r'/search/index/[a-z0-9-]+\.[0-9a-f]{12}\.json',shard['file']):
            raise ValueError(f'Unsafe search index path {shard["file"]}')
        rows=json.loads((out/shard['file'].lstrip('/')).read_text(encoding='utf-8'))
        if shard['kind']=='english':
            pages=rows['pages'];rows=rows['rows']
            if not rows:raise ValueError(f'{shard["id"]}: no English lines to search')
            # A sample of results must lead to that very line on its page.
            for line,page,text in rows[::max(1,len(rows)//12)]:
                if not 1<=page<=len(pages) or f'id="l{line}"' not in (out/shard['base'].lstrip('/')/str(page)/'index.html').read_text(encoding='utf-8'):
                    raise ValueError(f'{shard["id"]}: search result line {line} is not on page {page}')
        if len(rows)!=shard['rows']:raise ValueError(f'{shard["id"]}: search row count differs')
        if shard['id']=='gita' and len(rows)!=701:raise ValueError('Gītā search index incomplete')
    # The search overview may only skip a text that cannot match: every run
    # of two or three folded letters in a sample of each text's lines is set.
    import base64
    from build import search_fold,search_words
    view=json.loads((out/'search/overview.json').read_text(encoding='utf-8'))
    if view.get('v')!=1 or view['ids']!=[x['id'] for x in sanskrit]:raise ValueError('Search overview differs from the search list')
    bits={g:base64.b64decode(b) for g,b in view['g'].items()}
    for i,shard in enumerate(sanskrit):
        rows=json.loads((out/shard['file'].lstrip('/')).read_text(encoding='utf-8'))
        for row in rows[::max(1,len(rows)//25)]:
            f=search_fold(row[3] if shard['id']=='gita' else row[2])
            for n in (2,3):
                for k in range(len(f)-n+1):
                    b=bits.get(f[k:k+n])
                    if not b or not b[i>>3]&(1<<(i&7)):raise ValueError(f'Search overview would skip {shard["id"]} for {f[k:k+n]!r}')
    view=json.loads((out/'search/english.json').read_text(encoding='utf-8'))
    if view.get('v')!=1 or view['ids']!=[x['id'] for x in translated]:raise ValueError('English word list differs from the search list')
    for i,shard in enumerate(translated):
        rows=json.loads((out/shard['file'].lstrip('/')).read_text(encoding='utf-8'))['rows']
        for row in rows[::max(1,len(rows)//25)]:
            for w in search_words(row[2]):
                if not view['w'].get(w,0)>>i&1:raise ValueError(f'English word list would skip {shard["id"]} for {w!r}')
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
                if replay.active is not None:raise ValueError(f'{slug}: unclosed source line')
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
        urls=[]
        if entry['pages']!=sum(p['count'] for p in entry['parts']):raise ValueError(f'{entry["bases"]}: pack parts do not add up')
        for part in entry['parts']:
            if not re.fullmatch(r'/packs/[a-z0-9-]+\.\d+\.[0-9a-f]{12}\.pack',part['file']):raise ValueError(f'Unsafe pack path {part["file"]}')
            if part['first']!=len(urls):raise ValueError(f'{part["file"]}: parts out of order')
            data=(out/part['file'].lstrip('/')).read_bytes()
            if hashlib.sha256(data).hexdigest()[:12]!=part['file'].rsplit('.',2)[1] or len(data)!=part['bytes']:raise ValueError(f'{part["file"]}: hash differs')
            cut=data.index(b'\n');head=json.loads(data[:cut]);body=data[cut+1:]
            if head.get('pack')!=2 or len(head['pages'])!=part['count'] or sum(n for _,n in head['pages'])!=len(body):raise ValueError(f'{part["file"]}: header differs')
            at=0
            for url,n in head['pages']:
                if not any(url.startswith(b) and re.fullmatch(r'(?:\d+/)?',url[len(b):]) for b in entry['bases']):raise ValueError(f'{part["file"]}: stray page {url}')
                if gzip.decompress(body[at:at+n])!=(out/url.lstrip('/')/'index.html').read_bytes():raise ValueError(f'{part["file"]}: {url} differs from the published page')
                at+=n;urls.append(url)
        return urls
    book_rows={base:pack_pages(entry) for base,entry in packs['books'].items()}
    for base,urls in book_rows.items():
        if urls!=[base]+[f'{base}{n}/' for n in range(1,len(urls))]:raise ValueError(f'{base}: pack pages out of order')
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
