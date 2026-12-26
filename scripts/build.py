#!/usr/bin/env python3
"""Generate a zero-dependency, static, source-attributed Śāstra library.

No unverified Sanskrit/translation alignment, no silent omission of PG licence,
no public output until all required source files pass validation.
"""
from __future__ import annotations
import argparse
import gzip
import hashlib
import html
import json
from collections import defaultdict
from pathlib import Path
import bisect
import re
import shutil
import unicodedata
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from fetch import validate_gita, validate_pg, validate_git_file, english_files, MAX_COMMENTARY  # noqa: E402
from gretil import validate_text as validate_gretil, segment as segment_gretil, chapters as gretil_chapters, REF as GRETIL_REF  # noqa: E402
from translit import to_iast  # noqa: E402
import vishvasa  # noqa: E402

SITE_ORIGIN = 'https://shastralaya.github.io'

# Runs before CSS loads to prevent a light-theme flash on dark-mode systems.
# Manual preference is honoured on every reader, search page and source page.
# Runs before CSS loads to prevent a light-theme flash on dark-mode systems.
# Manual preference is honoured on every reader, search page and source page.
THEME_BOOTSTRAP = """<script>
(function () {
  var preference = null;
  try { preference = localStorage.getItem('shastralaya-theme'); } catch (_) {}
  var systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  var theme = (preference === 'dark' || preference === 'light') ? preference : (systemDark ? 'dark' : 'light');
  document.documentElement.dataset.theme = theme;
  var metas = document.querySelectorAll('meta[name="theme-color"]');
  for (var i = 0; i < metas.length; i++) metas[i].content = (theme === 'dark' ? '#17130e' : '#eee1c8');
})();
</script>"""

SEARCH_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/></svg>'
THEME_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/></svg>'
MORE_ICON = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>'
INSTALL_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11m-4.5-4.5L12 15l4.5-4.5"/><path d="M5 19h14"/></svg>'
DEVA_DIGITS = str.maketrans('0123456789', '०१२३४५६७८९')


def e(v) -> str:
    return html.escape(str(v), quote=True)


def deva_num(n: int | str) -> str:
    return str(n).translate(DEVA_DIGITS)


def verse_lines(text: str) -> str:
    """Display only: blank rows between a verse's lines become single breaks.
    No character other than that whitespace is touched."""
    return re.sub(r'\n[ \t]*(?:\r?\n[ \t]*)+', '\n', text.replace('\r\n', '\n'))


def title_case(s: str) -> str:
    return s[:1].upper() + s[1:]


def norm_space(s: str) -> str:
    return ' '.join(str(s).split())


def json_ld(data: dict) -> str:
    """Structured data that cannot break out of its script element."""
    raw=json.dumps(data,ensure_ascii=False,separators=(',',':'))
    return '<script type="application/ld+json">'+raw.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')+'</script>'


# The link-preview card. Its URL carries a hash of the image, so WhatsApp,
# Telegram, X and the rest fetch a fresh card whenever the picture changes
# instead of showing the one they cached.
OG_IMAGE_PATH = Path(__file__).resolve().parent.parent / 'src' / 'assets' / 'og-image.png'
OG_IMAGE = f"{SITE_ORIGIN}/assets/og-image.png?v={hashlib.sha256(OG_IMAGE_PATH.read_bytes()).hexdigest()[:10]}"
OG_IMAGE_ALT = 'Śāstrālaya (शास्त्रालय): Sanskrit originals and attributed English translations, free to read and readable offline'


def document(title: str, desc: str, content: str, canonical_path: str = '/', *,
             og_type: str = 'website', structured: dict | None = None,
             noindex: bool = False, crumb: tuple[str, str] | None = ('Śāstrālaya', '/'),
             options: str = '', offline_book: tuple[str, int] | None = None,
             offline_chapter: int | None = None) -> str:
    """One quiet page frame: a name on the left, search, theme and (on reading
    pages) a single options button on the right. Nothing else competes with
    the text."""
    full_title=f'{title} · Śāstrālaya'
    url=f'{SITE_ORIGIN}{canonical_path}'
    robots='<meta name="robots" content="noindex">' if noindex else f'<link rel="canonical" href="{e(url)}">'
    social=(f'<meta property="og:site_name" content="Śāstrālaya"><meta property="og:type" content="{e(og_type)}">'
            f'<meta property="og:title" content="{e(full_title)}"><meta property="og:description" content="{e(desc)}">'
            f'<meta property="og:url" content="{e(url)}"><meta property="og:locale" content="en">'
            f'<meta property="og:image" content="{OG_IMAGE}"><meta property="og:image:secure_url" content="{OG_IMAGE}">'
            f'<meta property="og:image:type" content="image/png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'<meta property="og:image:alt" content="{e(OG_IMAGE_ALT)}">'
            f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(full_title)}">'
            f'<meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{OG_IMAGE}">'
            f'<meta name="twitter:image:alt" content="{e(OG_IMAGE_ALT)}">')
    left=f'<a class="crumb" href="{e(crumb[1])}">{e(crumb[0])}</a>' if crumb else '<span></span>'
    offline=(f' data-offline-base="{e(offline_book[0])}" data-offline-total="{offline_book[1]}"') if offline_book else ''
    if offline_book and offline_chapter:
        offline+=f' data-offline-chapter="{offline_chapter}"'
    return f'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#eee1c8" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#17130e" media="(prefers-color-scheme: dark)"><meta name="color-scheme" content="light dark">
{THEME_BOOTSTRAP}
<meta name="description" content="{e(desc)}">{robots}
{social}
<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg"><link rel="apple-touch-icon" href="/assets/icon-192.png"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Śāstrālaya"><link rel="manifest" href="/manifest.webmanifest">
<link rel="preload" href="/assets/fonts/eb-garamond-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css"><script src="/assets/app.js" defer></script>
{json_ld(structured) if structured else ''}
<title>{e(full_title)}</title></head>
<body{offline}><a class="skip-link" href="#main">Skip to the text</a>
<header class="site-header">{left}<div class="header-actions">
<button type="button" class="icon-button" data-install-header hidden aria-label="Install the Śāstrālaya app" title="Install the app">{INSTALL_ICON}</button><a class="icon-button" href="/search/" aria-label="Search" title="Search">{SEARCH_ICON}</a>
<button type="button" class="icon-button theme-toggle" data-theme-toggle aria-label="Switch to dark mode" aria-pressed="false" title="Switch to dark mode">{THEME_ICON}</button>{options}
</div></header>
<main id="main">{content}</main>
<footer class="site-footer"><a href="/">Śāstrālaya</a> · <a href="/sources/">Sources &amp; editions</a> · <a href="/offline/">Offline</a> · <a href="/about/">About</a> · No ads, no tracking</footer>
</body></html>'''


def write(root: Path, rel: str, body: str | bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(body, bytes):
        path.write_bytes(body)
    else:
        path.write_bytes(body.encode('utf-8'))  # preserves CRLF and Unicode on Windows, too


def read_verse_records(raw: bytes, gita: dict) -> list[dict]:
    data = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(data, list) or len(data) != gita['expected_verses']:
        raise ValueError('Bhagavad Gita: unexpected total verse records')
    grouped: dict[int, dict[int, dict]] = defaultdict(dict)
    for row in data:
        if not isinstance(row, dict):
            raise ValueError('Gita record must be an object')
        chapter = row.get('chapter_number')
        number = row.get('verse_number')
        raw_text = row.get('text')
        if not isinstance(chapter, int) or not isinstance(number, int) or not isinstance(raw_text, str):
            raise ValueError('Gita record missing chapter, verse or text')
        if not 1 <= chapter <= gita['expected_chapters'] or number in grouped[chapter]:
            raise ValueError(f'Gita duplicate or invalid verse: {chapter}.{number}')
        if len(raw_text.strip()) < 12 or not re.search('[\u0900-\u097f]', raw_text):
            raise ValueError(f'Gita verse {chapter}.{number} lacks Sanskrit text')
        grouped[chapter][number] = {'chapter': chapter, 'verse': number, 'text': raw_text.strip()}
    if sorted(grouped) != list(range(1, 19)):
        raise ValueError('Gita missing chapters')
    ordered = []
    for chapter in range(1, 19):
        count = gita['verse_counts'][chapter - 1]
        if sorted(grouped[chapter]) != list(range(1, count + 1)):
            raise ValueError(f'Gita chapter {chapter}: verse sequence differs from pinned record')
        ordered.extend(grouped[chapter][i] for i in range(1, count + 1))
    return ordered


def gita_verse_download(raw: bytes) -> bytes:
    rows = json.loads(raw.decode('utf-8-sig'))
    keep = [{'id': r['id'], 'chapter_number': r['chapter_number'], 'verse_number': r['verse_number'], 'text': r['text']} for r in rows]
    return (json.dumps(keep, ensure_ascii=False, indent=1) + '\n').encode('utf-8')


def chapter_metadata(raw: bytes) -> dict[int, dict]:
    arr = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(arr, list) or len(arr) != 18:
        raise ValueError('Expected exactly 18 Gita chapter metadata records')
    result = {}
    for row in arr:
        num = row.get('chapter_number')
        if not isinstance(num, int) or not (1 <= num <= 18) or num in result:
            raise ValueError('Gita chapter metadata invalid')
        title = row.get('name')
        if not isinstance(title, str) or len(title.strip()) < 2:
            raise ValueError(f'Gita chapter {num}: missing Sanskrit name')
        result[num] = {'sanskrit': title.strip(), 'english': str(row.get('name_translation') or f'Chapter {num}').strip(), 'verses_count': row.get('verses_count')}
    if sorted(result) != list(range(1, 19)):
        raise ValueError('Gita metadata sequence invalid')
    return result


# Home-shelf groups. Grouping is a browsing aid only; it makes no claim about
# a work's doctrinal school or textual relationship to its neighbours.
HOME_GROUPS = [
    ('gita', 'Bhagavad Gītā', 'गी'),
    ('upanishad', 'Upaniṣads', 'उ'),
    ('veda', 'Veda: Saṃhitā, Brāhmaṇa, Āraṇyaka', 'वे'),
    ('vedanga', 'Vedāṅga: Kalpa, Nirukta, Chandas', 'क'),
    ('itihasa', 'Itihāsa &amp; Purāṇa', 'पु'),
    ('dharma', 'Dharmaśāstra', 'ध'),
    ('darshana', 'Darśana: Vedānta, Yoga, Sāṃkhya, Nyāya, Mīmāṃsā', 'द'),
    ('vaishnava', 'Vaiṣṇava, Pāñcarātra &amp; Bhakti', 'भ'),
    ('agama', 'Śaiva &amp; Śākta: Āgama, Tantra, Stotra', 'शि'),
    ('vyakarana', 'Vyākaraṇa &amp; Kośa', 'व्या'),
    ('jyotisha', 'Jyotiṣa &amp; Gaṇita', 'ज्यो'),
    ('ayurveda', 'Āyurveda &amp; Rasaśāstra', 'आ'),
    ('niti', 'Artha, Kāma &amp; Nāṭya', 'नी'),
    ('english', 'English translations with commentary', 'En'),
]
SHELF_NAME = {key: html.unescape(name) for key, name, _ in HOME_GROUPS}
# Shelves open on the home page, after "Read in English"; the rest fold to
# one line until opened.
OPEN_SHELVES = ('gita',)
# English versions whose digital text carries only some of the work's chapters.
PARTIAL_ENGLISH = {'carakasamhita-kaviratna', 'susruta-bhishagratna'}
ORNAMENT = '<div class="ornament" aria-hidden="true">॥</div>'

# One work, many ways to read it. The Gītā's classical Sanskrit commentaries
# come from the same pinned gita/gita data as its verses, keyed by the same
# verse records, so each comment sits under the verse its source assigns it to.
# (key, author name in the source data, name, work / school)
GITA_COMMENTARIES = [
    ('shankara', 'Sri Shankaracharya', 'Śaṅkara', 'Gītā-bhāṣya · Advaita'),
    ('ramanuja', 'Sri Ramanujacharya', 'Rāmānuja', 'Gītā-bhāṣya · Viśiṣṭādvaita'),
    ('madhva', 'Sri Madhavacharya', 'Madhva', 'Gītā-bhāṣya · Dvaita'),
    ('sridhara', 'Sri Sridhara Swami', 'Śrīdhara Svāmī', 'Subodhinī'),
    ('madhusudana', 'Sri Madhusudan Saraswati', 'Madhusūdana Sarasvatī', 'Gūḍhārtha-dīpikā · Advaita'),
    ('abhinavagupta', 'Sri Abhinavgupta', 'Abhinavagupta', 'Gītārtha-saṅgraha · Kashmir Śaiva'),
    ('vallabha', 'Sri Vallabhacharya', 'Vallabha', 'Śuddhādvaita'),
    ('purushottama', 'Sri Purushottamji', 'Puruṣottama', 'Amṛta-taraṅgiṇī · Śuddhādvaita'),
    ('vedanta-desika', 'Sri Vedantadeshikacharya Venkatanatha', 'Vedānta Deśika', 'Tātparya-candrikā, on Rāmānuja'),
    ('jayatirtha', 'Sri Jayatritha', 'Jayatīrtha', 'Prameya-dīpikā, on Madhva'),
    ('anandagiri', 'Sri Anandgiri', 'Ānandagiri', 'Gloss on Śaṅkara'),
    ('dhanapati', 'Sri Dhanpati', 'Dhanapati', 'Bhāṣyotkarṣa-dīpikā, on Śaṅkara'),
    ('nilakantha', 'Sri Neelkanth', 'Nīlakaṇṭha', 'Bhāvadīpa · Advaita'),
]
GITA_GRETIL = ('gita-four-commentaries', 'ramanuja-gita-bhashya')
GITA_GRETIL_LABEL = {'gita-four-commentaries': 'Four commentaries, complete edition',
                     'ramanuja-gita-bhashya': 'Rāmānuja’s bhāṣya, complete edition'}
# One work, several e-texts: work id -> its entries, the shelf entry first.
# Filled from the manifest at build time.
WORKS: dict[str, list[dict]] = {}
# English versions of a work (Sanskrit work slug, or a work of its own that
# has no Sanskrit e-text here), in manifest order: the first leads.
WORK_EN: dict[str, list[dict]] = {}
# English versions of the Gītā, which is not one of the e-text works.
GITA_ENGLISH: list[dict] = []
# Everyday names in plain letters, one entry per work: 'name' is the usual one,
# 'also' holds other names people search for. They only help readers find a
# work; its own title (sources.json) is still what heads its pages.
NAMES: dict[str, dict] = json.loads((ROOT / 'names.json').read_text(encoding='utf-8'))
# Paramananda's Kena passage, found at build time.
COMPANIONS: dict[str, str] = {}


def configure_works(manifest: dict) -> None:
    """Group the Sanskrit e-texts into works. An entry names its work by the
    slug of the work's main entry ('work'); the Gītā's complete commentary
    editions name 'gita' and are read inside the Gītā."""
    global GITA_GRETIL
    WORKS.clear()
    slugs = {b['slug'] for b in manifest['gretil']}
    for b in manifest['gretil']:
        work = b.get('work', b['slug'])
        if work != 'gita' and work not in slugs:
            raise ValueError(f"{b['slug']}: unknown work {work}")
        WORKS.setdefault(work, []).append(b)
    for work, members in WORKS.items():
        if work != 'gita':
            members.sort(key=lambda b: b['slug'] != work)
    GITA_GRETIL = tuple(b['slug'] for b in WORKS.get('gita', []))
    WORK_EN.clear()
    GITA_ENGLISH[:] = [b for b in manifest['english'] if b.get('work_id') == 'gita']
    for b in manifest['english']:
        work = b.get('work_id')
        if not work or work == 'gita':
            continue
        if work not in slugs and not (b.get('shelf') or WORK_EN.get(work)):
            raise ValueError(f"{b['slug']}: English work {work} needs a Sanskrit work or a shelf")
        WORK_EN.setdefault(work, []).append(b)
    unnamed = {'gita', *WORKS, *WORK_EN} - set(NAMES)
    if unnamed:
        raise ValueError(f'names.json: no everyday name for {sorted(unnamed)}')
    for b in WORKS.get('gita', []):
        GITA_GRETIL_LABEL.setdefault(b['slug'], b.get('version') or b['title'])


def work_of(book: dict) -> str:
    return book.get('work', book['slug'])


def is_primary(book: dict) -> bool:
    return work_of(book) == book['slug']


def version_label(book: dict) -> str:
    return book.get('version') or (book['title'] + (f" {book['subtitle'][:1].lower()}{book['subtitle'][1:]}" if book.get('subtitle') and book['subtitle'][:4].lower() == 'with' else ''))
# Paramananda's English for the Upaniṣads the library also has in Sanskrit.
UPANISHAD_ENGLISH = {'isha-upanishad-sankara': 'isa', 'katha-upanishad': 'katha', 'kena': 'kena'}


def everyday_name(work: str) -> str:
    """The plain-letter name people type for a work ('Shiva Purana')."""
    return NAMES.get(work, {}).get('name', '')


def named_title(work: str, title: str) -> str:
    """A browser and search-engine title readers can recognise: the everyday
    name with the edition's own title, e.g. 'Shiva Purana (Śivapurāṇa, Books
    1 and 7)'. The page itself keeps its title."""
    name = everyday_name(work)
    return f'{name} ({title})' if name and name != title else title


def also_called(work: str) -> str:
    names = NAMES.get(work, {}).get('also', [])
    return f' Also called {", ".join(names)}.' if names else ''


def name_line(work: str, title: str) -> str:
    """The everyday name under a book's title, unless it says the same."""
    name = everyday_name(work)
    plain = lambda t: re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFD', t)).lower()
    return f'<p class="byline">{e(name)}</p>' if name and plain(name) != plain(title) else ''


def has_english(work: str) -> bool:
    return bool(WORK_EN.get(work)) or work in UPANISHAD_ENGLISH


def standalone_works() -> list[str]:
    """Works read only in English here (no Sanskrit e-text of their own)."""
    return [w for w in WORK_EN if w not in WORKS]


def work_home(work: str) -> str:
    """Where a work opens: its first English version if it has one
    (English leads), else its Sanskrit e-text."""
    if WORK_EN.get(work):
        return english_base(WORK_EN[work][0])
    return f'/works/{work}/'


def work_title(work: str) -> str:
    if work in WORKS:
        return WORKS[work][0]['title']
    return WORK_EN[work][0].get('work') or WORK_EN[work][0]['title']


def work_options(work: str, current: str, companions: dict | None = None) -> tuple[str, list]:
    """Every way to read one work: English versions first, then the
    Sanskrit e-texts, then Paramananda's English where he has the text."""
    opts = [(b['version'], '', english_base(b), b['slug'] == current) for b in WORK_EN.get(work, [])]
    members = WORKS.get(work, [])
    several = len({b.get('author', '') for b in members}) > 1
    for b in members:
        detail = b.get('author', '') if several else ''
        name = version_label(b) if len(members) > 1 else 'Sanskrit only'
        opts.append((name, detail or ('IAST' if len(members) == 1 else ''), f"/works/{b['slug']}/", b['slug'] == current))
    companions = companions or COMPANIONS
    if work in UPANISHAD_ENGLISH and companions.get(UPANISHAD_ENGLISH[work]):
        opts.append(('Swami Paramananda', 'English translation, 1919', companions[UPANISHAD_ENGLISH[work]], False))
    label = next((f'Reading: {o[0]}' for o in opts if o[3]), 'Reading')
    return label, opts


def read_commentaries(raw: bytes, verse_raw: bytes, verse_records: list[dict]) -> dict[str, dict[tuple[int, int], str]]:
    """Classical Sanskrit commentaries only, mapped by the source's own verse ids."""
    rows = json.loads(raw.decode('utf-8-sig'))
    verses = json.loads(verse_raw.decode('utf-8-sig'))
    by_id = {r['id']: (r['chapter_number'], r['verse_number']) for r in verses if isinstance(r, dict) and isinstance(r.get('id'), int)}
    if len(by_id) != len(verse_records):
        raise ValueError('Gita verse ids do not cover every verse')
    wanted = {author: key for key, author, _, _ in GITA_COMMENTARIES}
    result: dict[str, dict[tuple[int, int], str]] = {key: {} for key, *_ in GITA_COMMENTARIES}
    for row in rows:
        if not isinstance(row, dict) or row.get('lang') != 'sanskrit' or row.get('authorName') not in wanted:
            continue
        key = wanted[row['authorName']]
        ref = by_id.get(row.get('verse_id'))
        text = row.get('description')
        if ref is None or not isinstance(text, str):
            raise ValueError(f'Gita commentary {key}: record without a known verse')
        if ref in result[key]:
            raise ValueError(f'Gita commentary {key}: two comments on {ref[0]}.{ref[1]}')
        if not re.search('[\u0900-\u097f]', text):
            continue  # an editor's English note such as "did not comment on this sloka"
        result[key][ref] = text.strip()
    for key, texts in result.items():
        if len(texts) < 600:
            raise ValueError(f'Gita commentary {key}: only {len(texts)} verses present')
    return result


def version_picker(label: str, options: list[tuple[str, str, str, bool]], *, remember: bool = False) -> str:
    """One quiet line: what you are reading, and the other ways to read it.
    options = (name, detail, href, current)."""
    items = ''.join(
        f'<li><a href="{e(href)}"{" aria-current=\"page\"" if cur else ""}{" data-version-choice" if remember else ""}>'
        f'<span class="version-name">{e(name)}</span>{f"<small>{e(detail)}</small>" if detail else ""}</a></li>'
        for name, detail, href, cur in options)
    return (f'<details class="versions" data-versions><summary><span class="versions-label">{e(label)}</span>'
            f'<span class="versions-change">Change</span></summary><ul class="versions-list" role="list">{items}</ul></details>')


def gita_key(book: dict) -> str:
    """'/gita/swarupananda/' -> 'swarupananda': one English Gītā in its address."""
    return english_base(book).strip('/').split('/')[-1]


def by_verse(book: dict) -> bool:
    """An English Gītā whose source gives each verse its own translation, so
    it is read under the verses like the Sanskrit commentaries."""
    return bool(book.get('verses'))


def gita_versions(current: str, chapter: int | None, english: list[dict]) -> tuple[str, list]:
    """Every way to read the Gītā, pointing at the same chapter where there is one."""
    at = lambda base: f'{base}{chapter}/' if chapter else base
    opts = [('Sanskrit verses only', 'Devanagari and IAST', at('/gita/'), current == '')]
    for book in english:
        opts.append((book.get('version') or book['translator'], book.get('version_detail') or 'English translation and commentary',
                     at(english_base(book)), current == gita_key(book)))
    for key, _, name, work in GITA_COMMENTARIES:
        opts.append((name, f'Sanskrit commentary · {work}', at(f'/gita/{key}/'), current == key))
    if not chapter:
        for slug in GITA_GRETIL:
            opts.append((GITA_GRETIL_LABEL[slug],
                         'Sanskrit, IAST, GRETIL', f'/works/{slug}/', current == slug))
    names = {o[2]: o[0] for o in opts}
    label = next((f'Reading: {o[0]}' for o in opts if o[3]), 'Reading')
    return label, opts


def gretil_group(book: dict) -> str:
    if book.get('shelf'):
        return book['shelf']
    return 'upanishad' if book.get('category', '').startswith('Upaniṣad') else 'vaishnava'


def category_of(book: dict) -> str:
    return book.get('category') or SHELF_NAME[gretil_group(book)]


def work_books(work: str) -> list[tuple[str, str]]:
    """(book id, base) of every version of a work, as its reading pages record
    them for "Continue", so a place is always reopened in the version it was
    read in. The Gītā's own commentaries share the id 'gita'."""
    books = [(b['slug'], f"/works/{b['slug']}/") for b in WORKS.get(work, [])]
    if work == 'gita':
        return [('gita', '/gita/')] + books + [(b['slug'], english_base(b)) for b in GITA_ENGLISH]
    return books + [(b['slug'], english_base(b)) for b in WORK_EN.get(work, [])]


def shelf_item(title: str, href: str, work: str, side: str = '', *, title_lang: str = '', side_lang: str = '',
               sanskrit_only: bool = False) -> str:
    tl=f' lang="{e(title_lang)}"' if title_lang else ''
    sl=f' lang="{e(side_lang)}"' if side_lang else ''
    parts=f'<span{sl}>{e(side)}</span>' if side else ''
    if sanskrit_only:
        parts+='<span>Sanskrit only</span>'
    side_html=f'<small>{parts}</small>' if parts else ''
    books = ' '.join(f'{slug}={base}' for slug, base in work_books(work))
    return (f'<li><a class="shelf-item" href="{e(href)}" data-books="{e(books)}" data-book-title="{e(title)}">'
            f'<span{tl}>{e(title)}</span>{side_html}</a></li>')


def english_shelf() -> list[str]:
    """Every work that can be read in English, shelf by shelf, each opening
    in English. These works also stand on their own subject shelves."""
    works = [('gita', GITA_ENGLISH)] if GITA_ENGLISH else []
    for key, _, _ in HOME_GROUPS:
        works += [(w, WORK_EN[w]) for w in WORK_EN
                  if (gretil_group(WORKS[w][0]) if w in WORKS else WORK_EN[w][0]['shelf']) == key]
    rows = []
    for work, versions in works:
        lead = versions[0]
        if len(versions) > 1:
            side = f'{len(versions)} translations'
        else:
            side = 'some chapters' if lead['slug'] in PARTIAL_ENGLISH else lead['translator']
        rows.append(shelf_item(lead['work'], english_base(lead), work, side, title_lang='sa-Latn'))
    return rows


def render_home(manifest: dict, chapters: dict[int, dict], count: int, first_verse: str = '', kena_href: str = '') -> str:
    groups: dict[str, list[str]] = {key: [] for key, _, _ in HOME_GROUPS}
    with_english = dict.fromkeys(groups, 0)
    groups['gita'].append(shelf_item('Bhagavad Gītā', '/gita/', 'gita', 'श्रीमद्भगवद्गीता', title_lang='sa-Latn', side_lang='sa'))
    for b in manifest['gretil']:
        if b['slug'] in GITA_GRETIL or not is_primary(b):
            continue  # read inside its work, not a separate entry
        n = len(WORKS[b['slug']])
        in_english = has_english(b['slug'])
        if WORK_EN.get(b['slug']):
            side = 'with English' + (f' · {len(WORK_EN[b["slug"]])} translations' if len(WORK_EN[b['slug']]) > 1 else '')
        elif in_english:
            side = 'with English'
        else:
            side = f'{n} versions' if n > 1 else b.get('author', '')
        groups[gretil_group(b)].append(shelf_item(b['title'], work_home(b['slug']), b['slug'], side, title_lang='sa-Latn',
                                                  side_lang='sa-Latn' if side == b.get('author') else '',
                                                  sanskrit_only=not in_english))
        with_english[gretil_group(b)] += in_english
    for work in standalone_works():
        lead = WORK_EN[work][0]
        n = len(WORK_EN[work])
        side = f'with English · {n} translations' if n > 1 else 'with English'
        groups[lead['shelf']].append(shelf_item(work_title(work), work_home(work), work, side, title_lang='sa-Latn'))
        with_english[lead['shelf']] += 1
    groups['gita'][0] = shelf_item('Bhagavad Gītā', '/gita/', 'gita', f'English & {len(GITA_COMMENTARIES)} commentaries', title_lang='sa-Latn')
    if kena_href and 'kena' not in WORK_EN:
        groups['upanishad'].append(shelf_item('Kenopaniṣad', kena_href, 'kena', 'English, Swami Paramananda', title_lang='sa-Latn'))
        with_english['upanishad'] += 1
    # A folded shelf says what it holds before it is opened.
    note = lambda key: f'{len(groups[key])} · ' + (f'{with_english[key]} in English' if with_english[key] else 'Sanskrit only')
    english = english_shelf()
    shelves = (f'<details class="shelf" data-shelf id="shelf-read-in-english" open><summary><h2>Read in English</h2>'
               f'<span class="shelf-count">{len(english)}</span></summary>'
               f'<ul class="shelf-list" role="list">{"".join(english)}</ul></details>') if english else ''
    shelves += ''.join(
        f'<details class="shelf" data-shelf id="shelf-{key}"{" open" if key in OPEN_SHELVES else ""}><summary><h2>{name}</h2>'
        f'{f"<span class=\"shelf-count\">{note(key)}</span>" if len(groups[key]) > 1 else ""}</summary>'
        f'<ul class="shelf-list" role="list">{"".join(groups[key])}</ul></details>'
        for key, name, _ in HOME_GROUPS if groups[key])
    verse = (f'<span class="frontispiece-verse" lang="sa">{e(verse_lines(first_verse))}</span>' if first_verse else '')
    lead = f'''<header class="masthead"><p class="deva-name" lang="sa">शास्त्रालय</p><h1>Śāstrālaya</h1>
<p class="note">Sanskrit originals and English translations by teachers of living traditions, each with its source named. Free, quiet, and <a href="/offline/">readable offline</a>.</p></header>
<a class="frontispiece" href="/gita/1/" data-frontispiece>{verse}<span class="frontispiece-caption" data-frontispiece-caption>Begin with the Bhagavad Gītā</span></a>
{ORNAMENT}
<div class="shelves" id="collection">{shelves}</div>
<p class="note">{count} works, each with its translations and commentaries inside. Those with English are also on their own subject shelf. Shelves are a browsing aid, not a claim about school or lineage. <a href="/sources/">How the texts are chosen</a></p>'''
    site = {'@context': 'https://schema.org', '@type': 'WebSite', 'name': 'Śāstrālaya', 'url': SITE_ORIGIN + '/',
            'description': 'Free, text-first Sanskrit scriptures and attributed historical English editions.',
            'inLanguage': ['en', 'sa'],
            'potentialAction': {'@type': 'SearchAction', 'target': SITE_ORIGIN + '/search/?q={search_term_string}',
                                'query-input': 'required name=search_term_string'}}
    return document('The reading library', 'Free, text-first Sanskrit scriptures and attributed historical English editions.', lead, structured=site, crumb=None)


def book_ld(name: str, path: str, lang: str, desc: str, *, license_url: str = '', translator: str = '', alt: str | list[str] = '') -> dict:
    data = {'@context': 'https://schema.org', '@type': 'Book', 'name': name, 'url': SITE_ORIGIN + path,
            'inLanguage': lang, 'description': desc, 'bookFormat': 'https://schema.org/EBook', 'isAccessibleForFree': True,
            'isPartOf': {'@type': 'WebSite', 'name': 'Śāstrālaya', 'url': SITE_ORIGIN + '/'}}
    if license_url:
        data['license'] = license_url
    if translator:
        data['translator'] = {'@type': 'Person', 'name': translator}
    if alt:
        data['alternateName'] = alt
    return data


def begin_block(first: str, book_id: str) -> str:
    return (f'{ORNAMENT}<p class="center"><a class="begin" href="{e(first)}">Begin reading</a></p>'
            f'<p class="continue-note center" data-continue-book="{e(book_id)}" hidden></p>')


def render_gita_index(meta: dict[int, dict], verses: list[dict], gita: dict, english: list[dict] = ()) -> str:
    items = ''.join(
        f'<li><a href="/gita/{n}/" data-gita-chapter="{n}"><span class="num" lang="sa" aria-hidden="true">{deva_num(n)}</span>'
        f'<span class="name" lang="sa-Latn"><span class="visually-hidden">Chapter {n}: </span>{e(title_case(to_iast(meta[n]["sanskrit"])))}</span>'
        f'<span class="gloss">{e(meta[n]["english"])} · {gita["verse_counts"][n-1]} verses</span></a></li>'
        for n in range(1, 19))
    _, opts = gita_versions('', None, english)
    chapterwise = ' and '.join(b['translator'] for b in english if not by_verse(b))
    versewise = ' and '.join(b['translator'] for b in english if by_verse(b))
    if versewise and chapterwise:
        how = f' In English, {versewise} is read under each verse; {chapterwise} follows the Gītā chapter by chapter.'
    else:
        how = ' The English translation follows the Gītā chapter by chapter, not verse by verse.' if chapterwise else ''
    ways = ''.join(
        f'<li><a href="{e(href)}" data-version-choice><span class="version-name">{e(name)}</span><small>{e(detail)}</small></a></li>'
        for name, detail, href, _ in opts)
    body = f'''<div class="page"><header class="cover"><p class="deva-title" lang="sa">श्रीमद्भगवद्गीता</p><h1 lang="sa-Latn">Bhagavad Gītā</h1>
<p class="byline">Eighteen chapters, with an explanation of your choice</p></header>
<p class="center reading-with" data-gita-reading hidden>Reading with <span data-gita-reading-name></span></p>
{begin_block('/gita/1/', 'gita')}
<h2 class="contents-title smallcaps">Chapters</h2><ol class="chapter-list">{items}</ol>
<h2 class="contents-title smallcaps" id="ways">Ways to read</h2>
<p class="note contents-note">Choose once; every chapter opens that way until you choose again. Commentaries sit under the verse their source gives them to.{e(how)}</p>
<ul class="versions-list versions-open" role="list">{ways}</ul>
<div class="provenance"><p>All {len(verses)} verse records and the Sanskrit commentaries from the <em>gita/gita</em> digital transcription. {e(gita['disclaimer'])} {e(gita['commentary_note'])}</p>
<p><a href="/sources/#gita">Edition and licence</a> · <a href="/downloads/gita-verses.json" download>Download the Sanskrit verses</a></p><p class="offline-note" data-offline-note hidden></p></div></div>'''
    desc='Read all 18 chapters of the Bhagavad Gītā in Sanskrit, with Swami Swarupananda’s English or a classical Sanskrit commentary.' + also_called('gita')
    return document(f"{everyday_name('gita')} (Bhagavad Gītā)", desc, body, '/gita/', og_type='book', offline_book=('/gita/', 18),
                    structured=book_ld('Bhagavad Gītā', '/gita/', 'sa', desc, license_url=gita['license_url'], alt=['श्रीमद्भगवद्गीता', everyday_name('gita'), *NAMES['gita'].get('also', [])]))


def render_gita_explanation_index(key: str, name: str, work: str, meta: dict[int, dict], english: list[dict]) -> str:
    """The landing page of one way of reading the Gītā (also the offline book's base)."""
    base = f'/gita/{key}/'
    items = ''.join(
        f'<li><a href="{base}{n}/"><span class="num" lang="sa" aria-hidden="true">{deva_num(n)}</span>'
        f'<span class="name" lang="sa-Latn"><span class="visually-hidden">Chapter {n}: </span>{e(title_case(to_iast(meta[n]["sanskrit"])))}</span>'
        f'<span class="gloss">{e(meta[n]["english"])}</span></a></li>' for n in range(1, 19))
    label, opts = gita_versions(key, None, english)
    body = f'''<div class="page"><header class="cover"><p class="deva-title" lang="sa">श्रीमद्भगवद्गीता</p><h1 lang="sa-Latn">Bhagavad Gītā</h1>
<p class="byline">with the commentary of {e(name)}</p><p class="note">{e(work)}. Sanskrit verses, each followed by the commentary on it.</p></header>
<div class="center">{version_picker(label, opts, remember=True)}</div>
{begin_block(base + '1/', 'gita-' + key)}
<h2 class="contents-title smallcaps">Chapters</h2><ol class="chapter-list">{items}</ol>
<div class="provenance"><p>Commentary text as given in the pinned <em>gita/gita</em> data, which takes it from the IIT Kanpur Gita Supersite transcription. Not a critical edition.</p>
<p><a href="/sources/#gita">Edition and licence</a></p><p class="offline-note" data-offline-note hidden></p></div></div>'''
    desc = f'The Bhagavad Gītā with the Sanskrit commentary of {name}, chapter by chapter.'
    return document(f'Bhagavad Gītā · {name}', desc, body, base, og_type='book', offline_book=(base, 18),
                    crumb=('Bhagavad Gītā', '/gita/'))


def offline_row(chapters: bool = False) -> str:
    """Quiet offline controls inside the options panel. Hidden until the
    script confirms this browser can keep pages; the state is aria-pressed.
    Only books with real chapters offer a single-chapter choice."""
    chapter = ('<button type="button" data-offline-this-chapter aria-pressed="false" title="Keep this chapter on this device">This chapter</button>'
               if chapters else '')
    whole = 'Whole Gītā' if chapters else 'This book'
    return (f'<div class="options-row" data-offline-row hidden><span>Offline</span><div class="font-tools">{chapter}'
            f'<button type="button" data-offline-this-book aria-pressed="false" title="Keep every page on this device">{whole}</button></div></div>')


def reader_controls(show_lines: bool = True, iast: bool = False, leaf: bool = False, links: str = '',
                    chapters: bool = False) -> str:
    """The one quiet options button on a reading page.

    Toggle buttons keep a fixed label; aria-pressed alone carries the state.
    The IAST line under Gītā verses is shown unless the reader turns it off.
    """
    row = lambda label, control: f'<div class="options-row"><span>{label}</span>{control}</div>'
    rows = row('Text size', '<div class="font-tools" role="group" aria-label="Text size"><button type="button" data-font-step="-1" aria-label="Smaller text">A−</button><button type="button" data-font-step="1" aria-label="Larger text">A+</button></div>')
    if iast:
        rows += row('Transliteration', '<button type="button" data-iast-toggle aria-pressed="true" title="Machine IAST under each verse">IAST</button>')
    if leaf:
        rows += row('One verse at a time', '<button type="button" data-leaf-toggle aria-pressed="false" title="Turn verses like leaves (← → or Space)">One leaf</button>')
    if show_lines:
        rows += row('Line breaks', '<button type="button" data-lines-toggle aria-pressed="false" title="Keep the source text\'s original line breaks">Original lines</button>')
    rows += offline_row(chapters)
    return (f'<details class="reader-options" data-reader-options><summary class="icon-button" aria-label="Reading options" title="Reading options">{MORE_ICON}</summary>'
            f'<div class="options-panel">{rows}{"<hr>" + links if links else ""}</div></details>')


def book_links(index_href: str, index_label: str, slug: str, *, download: bool = True) -> str:
    out = f'<a href="{e(index_href)}">{e(index_label)}</a><a href="/sources/#{e(slug)}">Edition and licence</a>'
    if download:
        out += f'<a href="/downloads/{e(slug)}.txt" download>Download the exact source</a>'
    return out + '<a href="/offline/">Offline library &amp; source files</a>'


def pager(prefix: str, index: int, total: int, unit: str, *, last_label: str = 'Contents') -> str:
    """Previous and next, as real links; refuses a page outside its book."""
    if not 1 <= index <= total:
        raise ValueError('Reader page outside its published range')
    if not re.fullmatch(r'/(?:gita(?:/[a-z-]+)?|texts/[a-z0-9-]+|works/[a-z0-9-]+)/', prefix):
        raise ValueError('Invalid reader URL prefix')
    prev = f'<a data-reader-prev href="{prefix}{index-1}/" rel="prev">← {unit} {index-1}</a>' if index > 1 else f'<a href="{prefix}">← {last_label}</a>'
    next_ = f'<a data-reader-next href="{prefix}{index+1}/" rel="next">{unit} {index+1} →</a>' if index < total else f'<a href="{prefix}">{last_label} →</a>'
    return f'<nav class="pager" aria-label="{unit}s">{prev}{next_}</nav>'


def commentary_html(text: str) -> str:
    paras = [x.strip() for x in re.split(r'\n\s*\n|\n', text) if x.strip()]
    return ''.join(f'<p>{e(x)}</p>' for x in paras)


def render_gita_chapter(chapter: int, entries: list[dict], meta: dict[int, dict], *,
                        explanation: tuple[str, str, dict] | None = None, english: list[dict] = (),
                        translation: tuple[dict, dict] | None = None) -> str:
    """A Gītā chapter: the verses, and under each, the chosen commentary, or
    the chosen English (translation = its book and its page), if any."""
    item = meta[chapter]
    key = explanation[0] if explanation else gita_key(translation[0]) if translation else ''
    under = verse_english(*translation) if translation else {}
    base = f'/gita/{key}/' if key else '/gita/'
    verse_html = []
    for v in entries:
        ref = f'{chapter}.{v["verse"]}'
        note = ''
        if explanation:
            text = explanation[2].get((chapter, v['verse']))
            note = (f'<div class="commentary" lang="sa">{commentary_html(text)}</div>' if text
                    else '<p class="commentary commentary-none">No comment on this verse in the source.</p>')
        elif translation:
            note = under[v['verse']]
        # The number opens the verse and is its door to the other explanations;
        # the first verse carries a one-line hint until the reader has used it.
        hint = '<p class="verse-hint" data-verse-hint hidden>Tap a verse number to read it with other explanations</p>' if not verse_html else ''
        verse_html.append(f'''<article class="verse" id="v{v['verse']}"><a class="verse-number" href="#v{v['verse']}" lang="sa" aria-label="Verse {e(ref)}: other explanations" data-ref="{e(ref)}">{deva_num(chapter)}·{deva_num(v['verse'])}</a>{hint}<p class="verse-devanagari" lang="sa">{e(verse_lines(v['text']))}</p><p class="verse-iast" lang="sa-Latn" data-iast>{e(to_iast(verse_lines(v['text'])))}</p>{note}</article>''')
    label, opts = gita_versions(key, chapter, english)
    options = reader_controls(False, iast=True, leaf=True, chapters=True, links=book_links(base, 'All chapters', translation[0]['slug'] if translation else 'gita', download=bool(translation)))
    who = f'<p class="quiet">with the commentary of {e(explanation[1])}</p>' if explanation else f'<p class="quiet">{e(translation[0]["byline"])}</p>' if translation else ''
    compare = [[gita_key(b), b['version'], b['version_detail']] for b in english if by_verse(b)] + [[k, n, w] for k, _, n, w in GITA_COMMENTARIES]
    chapterwise = next((english_base(b) + str(chapter) + '/' for b in english if not by_verse(b)), '')
    edition = translation[0]['slug'] if translation else 'gita'
    body=f'''<div class="page" data-reading-page data-book-id="{e(edition)}" data-part="{chapter}" data-part-total="{len(meta)}" data-reading-base="{base}">
<header class="chapter-head"><p class="chapter-numeral" lang="sa" aria-hidden="true">{deva_num(chapter)}</p><h1 lang="sa-Latn"><span class="visually-hidden">Chapter {chapter}: </span>{e(title_case(to_iast(item['sanskrit'])))}</h1><p class="deva-sub" lang="sa">{e(item['sanskrit'])}</p><p class="gloss">{e(item['english'])}</p>{who}
{version_picker(label, opts, remember=True)}</header>
{ORNAMENT}<div class="verses" data-reader-text data-leaf-book data-chapter="{chapter}" data-compare="{e(json.dumps(compare, ensure_ascii=False))}" data-compare-english="{e(chapterwise)}">{under.get(0, '')}{''.join(verse_html)}</div>
<nav class="leaf-bar" data-leaf-bar aria-label="Turn the leaf" hidden><button type="button" data-leaf-step="-1">← Previous</button><span class="leaf-count" data-leaf-count role="status" aria-live="polite"></span><button type="button" data-leaf-step="1">Next →</button><button type="button" data-leaf-exit>Whole chapter</button></nav>
{pager(base, chapter, 18, 'Chapter', last_label='All chapters')}
<p class="end-note">Devanagari from a named digital transcription. The IAST line is a machine transliteration of the same Devanagari, not a separate edition. {e(translation[0]['page_note']) + ' ' if translation else ''}<a href="/sources/#{e(edition)}">Edition</a></p></div>'''
    if translation:
        return document(f'Chapter {chapter}: {item["english"]} · {translation[0]["version"]}',
                        f'Bhagavad Gītā Chapter {chapter}: each Sanskrit verse with its English by {translation[0]["translator"]}.',
                        body, f'{base}{chapter}/', crumb=('Bhagavad Gītā', '/gita/'), options=options,
                        offline_book=(base, 18), offline_chapter=chapter)
    title = f'Chapter {chapter}: {item["english"]}' + (f' · {explanation[1]}' if explanation else '')
    desc = f'Bhagavad Gītā Chapter {chapter}, Sanskrit verses' + (f' with the commentary of {explanation[1]}.' if explanation else ' from a documented digital edition.')
    return document(title, desc, body, f'{base}{chapter}/', crumb=('Bhagavad Gītā', '/gita/'), options=options,
                    offline_book=(base, 18), offline_chapter=chapter)


FOOTNOTE = re.compile(r'\[\^([^\]\s]+)\]')
NOTE_START = re.compile(r'^\[\^([^\]\s]+)\]:')
INLINE_NOTE = re.compile(r'footnote\{([^}]*)\}')
LOST_LINK = re.compile(r'\((?:\.\./)+[^\s()]*/(?=[^\s()/]*\))')


def verse_english(book: dict, page: dict) -> dict[int, str]:
    """The English of one Gītā chapter, by verse (0: what stands before the
    first verse). Every source line is there once, unchanged; the translator's
    footnotes are shown after the verse's text, and their marks as numbers.
    A verse the source has no block for says why, in the site's words."""
    chapter = page['chapter']
    spec = book['verses']
    together: dict[int, list[int]] = {}
    for ref, home in spec.get('with', {}).items():
        c, v = map(int, ref.split('.'))
        if c == chapter:
            together.setdefault(int(home.split('.')[1]), []).append(v)
    said = {int(r.split('.')[1]): t for r, t in spec.get('missing', {}).items() if int(r.split('.')[0]) == chapter}
    out: dict[int, str] = {}
    ids: set[str] = set()

    def shown(line: str) -> tuple[str, str]:
        t = md_inline(e(line))
        note = ''

        def mark(m: re.Match, sep: str) -> str:
            label = m.group(1)
            short = label.rsplit('_', 1)[-1]
            return (f'{MD_MARK.format("[^" + label[:len(label) - len(short)])}{short}{MD_MARK.format("]" + sep)}')
        if m := NOTE_START.match(t):
            note = m.group(1)
            head = f'<sup>{mark(m, ":")}</sup>'
            rest = t[m.end():]
        else:
            head, rest = '', t
        rest = FOOTNOTE.sub(lambda m: f'<sup class="fn"><a href="#n-{m.group(1)}">{mark(m, "")}</a></sup>', rest)
        rest = INLINE_NOTE.sub(lambda m: f'{MD_MARK.format("footnote{")}<small class="fn-in">{m.group(1)}</small>{MD_MARK.format("}")}', rest)
        rest = LOST_LINK.sub(lambda m: '(' + MD_MARK.format(m.group(0)[1:]), rest)
        return head + rest, note

    rows: dict[int, list] = {}
    for n, line in page['lines']:
        rows.setdefault(page['meta'][n]['verse'], []).append((n, line, page['meta'][n]))
    for verse, lines in rows.items():
        wrap, text, notes, para = [], [], [], []
        into = text

        def flush() -> None:
            if para:
                into.append(''.join(para)); para.clear()
        for n, line, m in lines:
            if m['kind'] != 'body' or not line.strip():
                flush(); into = text
                wrap.append(f'<span id="l{n}">{e(line)}</span>')
                continue
            html_line, note = shown(line)
            if note:
                flush(); into = notes
                anchor = '' if note in ids else f' id="n-{e(note)}"'
                ids.add(note)
                para.append(f'\0{anchor}\0')
            para.append(f'<span id="l{n}">{html_line}</span>')
        flush()

        def note_html(x: str) -> str:
            _, anchor, rest = x.split('\0', 2)
            return f'<p class="fnote"{anchor}>{rest}</p>'
        lead = spec.get('lead', {}).get(f'{chapter}.{verse}', 1) if verse else 0
        paras = ''.join(f'<p class="tr">{x}</p>' if i < lead else f'<p>{x}</p>' for i, x in enumerate(text))
        group = sorted([verse] + together.get(verse, []))
        cap = f'<p class="vcap">Verses {chapter}.{group[0]}–{group[-1]}, translated together</p>' if len(group) > 1 else ''
        cls = 'commentary commentary-en' + ('' if verse else ' chapter-lead')
        out[verse] = (f'<div class="{cls}" lang="en"><span class="g" aria-hidden="true">{"".join(wrap)}</span>{cap}{paras}'
                      + (f'<div class="fnotes">{"".join(note_html(x) for x in notes)}</div>' if notes else '') + '</div>')
    # An anchor only where its note is on the page.
    out = {v: re.sub(r'<a href="#n-([^"]+)">(.*?)</a>', lambda m: m.group(0) if m.group(1) in ids else m.group(2), t) for v, t in out.items()}
    for home, verses in together.items():
        for v in verses:
            out[v] = (f'<p class="commentary commentary-none" lang="en">Translated together with verse '
                      f'<a href="#v{home}">{chapter}.{home}</a>.</p>')
    for v, words in said.items():
        out[v] = f'<p class="commentary commentary-none" lang="en">{e(words)}</p>'
    return out


def gita_english_pages(book: dict, texts: list[tuple[str, str]], counts: list[int]) -> tuple[str, list[dict]]:
    """An English Gītā with one source file per verse, as 18 chapter pages.
    Fails closed: every verse must have its own text, or be named in the
    manifest as translated with another verse or missing."""
    spec = book['verses']
    root = book['extract']['root']
    chapters: dict[int, list[dict]] = {n: [] for n in range(1, 19)}
    have: set[tuple[int, int]] = set()
    for path, text in texts:
        rel = path[len(root):].strip('/').split('/')
        chapter = int(rel[0][:2]) if len(rel) == 2 else 1  # the file above the chapters: the introduction
        name = rel[-1]
        verse = 0 if name == '_index.md' else int(name[:2])
        rows = vishvasa.take(text, book['extract'], path)
        if not any(r['kind'] == 'body' and r['text'].strip() for r in rows):
            raise ValueError(f'{path}: nothing of this translation')
        if verse:
            if (chapter, verse) in have:
                raise ValueError(f'{path}: verse given twice')
            have.add((chapter, verse))
        chapters[chapter] += [{'text': r['text'], 'kind': r['kind'], 'verse': verse} for r in rows]
    named = {tuple(map(int, ref.split('.'))) for ref in [*spec.get('with', {}), *spec.get('missing', {})]}
    if have & named or have | named != {(c, v) for c, n in enumerate(counts, 1) for v in range(1, n + 1)}:
        raise ValueError(f"{book['slug']}: verses without a translation differ from the manifest: "
                         f"{sorted((have & named) | (have | named) ^ {(c, v) for c, n in enumerate(counts, 1) for v in range(1, n + 1)})[:5]}")
    pages, no = [], 0
    for chapter, rows in chapters.items():
        first = no + 1
        meta = {}
        for r in rows:
            no += 1
            meta[no] = r
        pages.append({'chapter': chapter, 'title': f'Chapter {chapter}', 'first_line': first, 'last_line': no,
                      'lines': [(n, r['text']) for n, r in meta.items()], 'meta': meta,
                      'hidden': {n for n, r in meta.items() if r['kind'] != 'body'}})
    return ''.join(l for p in pages for _, l in p['lines']), pages


def render_gita_english_index(book: dict, meta: dict[int, dict], english: list[dict]) -> str:
    """The landing page of a verse-by-verse English Gītā."""
    base = english_base(book)
    items = ''.join(
        f'<li><a href="{base}{n}/"><span class="num" lang="sa" aria-hidden="true">{deva_num(n)}</span>'
        f'<span class="name" lang="sa-Latn"><span class="visually-hidden">Chapter {n}: </span>{e(title_case(to_iast(meta[n]["sanskrit"])))}</span>'
        f'<span class="gloss">{e(meta[n]["english"])}</span></a></li>' for n in range(1, 19))
    label, opts = gita_versions(gita_key(book), None, english)
    body = f'''<div class="page"><header class="cover"><p class="deva-title" lang="sa">श्रीमद्भगवद्गीता</p><h1 lang="sa-Latn">Bhagavad Gītā</h1>
<p class="byline">{e(book['byline'])}</p><p class="note">{e(book['description'])}</p></header>
<div class="center">{version_picker(label, opts, remember=True)}</div>
{begin_block(base + '1/', book['slug'])}
<h2 class="contents-title smallcaps">Chapters</h2><ol class="chapter-list">{items}</ol>
<div class="provenance"><p>{e(book['edition'])} {e(book['page_note'])}</p>
<p><a href="/sources/#{e(book['slug'])}">Edition notes</a> · <a href="/downloads/{e(book['slug'])}.txt" download>Download the text as taken</a></p><p class="offline-note" data-offline-note hidden></p></div></div>'''
    desc = f"The Bhagavad Gītā in English, translated by {book['translator']}: every verse in Sanskrit with its translation and Śaṅkara’s commentary."
    return document(f"Bhagavad Gītā · {book['version']}", desc, body, base, og_type='book', offline_book=(base, 18),
                    crumb=('Bhagavad Gītā', '/gita/'),
                    structured=book_ld(book['title'], base, 'en', desc, translator=book['translator']))


def reading_paragraphs(page: dict, lang: str = 'en', poetic: bool = False) -> str:
    """Render genuine paragraphs using source blank lines; preserve every codepoint.

    All original characters, including newlines and blank rows, remain in
    .source-line elements and are reconstructed by the independent checker.
    Visible paragraph breaks are based solely on blank source lines.
    """
    groups=[]
    current=[]
    hidden=page.get('hidden',())
    for number, line in page['lines']:
        if line.strip() and number not in hidden:
            current.append((number, line))
        else:
            if current:
                groups.append(('paragraph',current));current=[]
            groups.append(('blank',[(number,line)]))
    if current:groups.append(('paragraph',current))
    result=[]
    for kind,lines in groups:
        # Lean markup: hundreds of books, so every byte per line counts. Each
        # source line is one <span id="lN">; check.py replays exactly these.
        nodes=''.join(f'<span id="l{n}">{_break_points(e(line))}</span>' for n,line in lines)
        if kind=='blank':
            result.append(f'<span class="g" aria-hidden="true">{nodes}</span>')
        else:
            result.append(f'<p>{nodes}</p>')
    return ''.join(result)


MD_MARK = '<i class="mk">{}</i>'
MD_STRONG = re.compile(r'\*\*(?=\S)(.+?)(?<=\S)\*\*')
MD_EM = re.compile(r'(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])')
MD_QUOTE = re.compile(r'(^|(?<=\s))&gt;(?=\s|$)')
MD_ESCAPE = re.compile(r'\\(?=[|\[\]*_#()\\])')


def md_inline(escaped: str) -> str:
    """Show light Markdown emphasis in an already-escaped source line. The
    marks themselves stay in the line, only unshown, so the line's text is
    unchanged (check.py replays it, tags and all)."""
    t = MD_ESCAPE.sub(MD_MARK.format('\\\\'), escaped)
    t = MD_STRONG.sub(lambda m: f'<b>{MD_MARK.format("**")}{m.group(1)}{MD_MARK.format("**")}</b>', t)
    t = MD_EM.sub(lambda m: f'<em>{MD_MARK.format("*")}{m.group(1)}{MD_MARK.format("*")}</em>', t)
    return MD_QUOTE.sub(lambda m: MD_MARK.format('&gt;'), t)


VV_RANGE = re.compile(r'\bvv?\.\s*(\d+)\s*[–-]\s*(\d+)')


def _verse_last(v: str) -> int | None:
    m = re.search(r'(\d+)$', v or '')
    return int(m.group(1)) if m else None


def block_segments(page: dict) -> tuple[list[str], list[dict]]:
    """Split a vishvAsa page into its source blocks, in source order. Lines
    outside every block (front matter) come back on their own, unshown."""
    meta = page['meta']
    lead: list[str] = []
    segs: list[dict] = []
    for number, line in page['lines']:
        m = meta[number]
        if m['kind'] == 'open' and m.get('starts'):
            segs.append({'block': m['block'], 'verse': m.get('verse', ''), 'label': m.get('label', ''),
                             'caption': m['caption'], 'lang': '', 'rows': [], 'closed': False})
        if m['kind'] == 'front' or (m['block'] is None and m['kind'] != 'loose'):
            lead.append(f'<span class="g" aria-hidden="true"><span id="l{number}">{e(line)}</span></span>')
            continue
        if m['kind'] == 'loose':
            if not segs or segs[-1]['block'] is not None:
                segs.append({'block': None, 'verse': '', 'label': '', 'caption': '', 'lang': m['lang'], 'rows': [], 'closed': False})
        elif not segs or segs[-1]['block'] is None:
            # A page that begins inside a long block (split between paragraphs).
            segs.append({'block': m['block'], 'verse': m.get('verse', ''), 'label': m.get('label', ''),
                         'caption': '', 'lang': '', 'rows': [], 'closed': False})
        seg = segs[-1]
        seg['rows'].append((number, line, m))
        if not seg['lang'] and m['kind'] in ('body', 'loose') and line.strip() and m['lang']:
            seg['lang'] = m['lang']
        if m['kind'] == 'close' and m['block'] == seg['block']:
            seg['closed'] = True
    for seg in segs:
        seg['lang'] = seg['lang'] or 'en'
    return lead, segs


IAST_MARK = re.compile(r'[āīūṛṝḷṃṁḥṅñṭḍṇśṣĀĪŪṚṜḶṂṀḤṄÑṬḌṆŚṢ]')
EN_WORDS = re.compile(r'\b(?:the|of|and|is|to|in|that|by|this|which|with|as|for|be|are|it|he|not|from)\b', re.I)
COMMENT_HEAD = re.compile(r'^\s*[\w’\'. ]{0,40}\b(?:Commentary|Bhāṣya|Bhashya)\b[^.]{0,20}:?\s*$')
VERSE_NO = re.compile(r'^(\s*)(\d+(?:\s*[-–]\s*\d+)?\.)(?=\s)')


def line_kind(line: str) -> str:
    """How an English-block line reads: 'iast' (a Sanskrit verse in Roman
    letters, quoted in the book), 'head' (a commentary's own heading), or
    'en'. Only how the line is shown changes, never its text."""
    words = re.findall(r'[^\W\d_]+', line)
    marked = sum(1 for w in words if IAST_MARK.search(w))
    if marked and ('|' in line or '॥' in line) and len(EN_WORDS.findall(line)) == 0:
        return 'iast'
    if len(words) >= 3:
        if marked * 10 >= len(words) * 3 and len(EN_WORDS.findall(line)) * 12 < len(words):
            return 'iast'
    if COMMENT_HEAD.match(line):
        return 'head'
    return 'en'


def render_segment(seg: dict, *, number: str = '') -> str:
    """One source block: its own language, its lines exactly, wrapper lines
    unshown. `number` is the site's own verse label for a Sanskrit block."""
    lang = seg['lang']
    cls = ('vb-sa' if lang == 'sa' else 'vb-en') + ('' if seg['block'] else ' vb-loose')
    out = [f'<section class="vb {cls}"{" lang=\"sa\"" if lang == "sa" else ""}>']
    if number:
        out.append(f'<p class="vnum" lang="en" aria-label="Verse {e(number)}">{e(number)}</p>')
    if seg['caption']:
        out.append(f'<p class="vcap" lang="en">{e(seg["caption"])}</p>')
    para: list[str] = []
    run = {'lang': lang}

    def flush() -> None:
        if para:
            # Within one block, lines in the other language (Sanskrit quoted
            # in an English commentary, say) are marked as such.
            attr = {'sa': ' class="sa-run" lang="sa"', 'iast': ' class="sa-run sa-iast" lang="sa-Latn"',
                    'head': ' class="cm-head"', 'en': ' lang="en"'}[run['lang']] if run['lang'] != lang else ''
            out.append(f'<p{attr}>{"".join(para)}</p>'); para.clear()

    for n, line, m in seg['rows']:
        if m['kind'] in ('open', 'close') or not line.strip():
            flush()
            out.append(f'<span class="g" aria-hidden="true"><span id="l{n}">{e(line)}</span></span>')
            continue
        line_lang = m['lang'] or lang
        if line_lang == 'en':
            line_lang = line_kind(line)
            if line_lang == 'en' and lang != 'en':
                line_lang = 'en'
        if line_lang != run['lang'] or line_lang == 'head':
            flush(); run['lang'] = line_lang
        shown = md_inline(e(line))
        if line_lang == 'en':
            shown = VERSE_NO.sub(lambda v: f'{v.group(1)}<b class="vn">{v.group(2)}</b>', shown, count=1)
        para.append(f'<span id="l{n}">{shown}</span>')
    flush()
    out.append('</section>')
    return ''.join(out)


def verse_units(segs: list[dict]) -> tuple[list[dict], list[dict]]:
    """Group blocks by verse, as the source places them: a translation and
    the Sanskrit it renders form one unit, whichever comes first in the file.
    A translation that names a range ('vv. 4–5') takes those verses; one that
    names none takes the verses up to the next translation. A translation of
    the whole chapter (placed before any verse) is returned separately."""
    units: list[dict] = []
    whole: list[dict] = []
    for seg in segs:
        v = seg['verse']
        if not v:
            if seg['lang'] == 'en' and seg['block'] is not None:
                whole.append(seg)
            else:
                units.append({'verses': [''], 'sa': [seg] if seg['lang'] == 'sa' else [], 'en': [] if seg['lang'] == 'sa' else [seg], 'end': None})
            continue
        last = units[-1] if units else None
        if last and v in last['verses']:
            last['sa' if seg['lang'] == 'sa' else 'en'].append(seg)
            if seg['lang'] != 'sa':
                r = VV_RANGE.search(seg['label'] or '')
                if r: last['end'] = int(r.group(2))
            continue
        if seg['lang'] != 'sa':
            r = VV_RANGE.search(seg['label'] or '')
            units.append({'verses': [v], 'sa': [], 'en': [seg], 'end': int(r.group(2)) if r else None})
            continue
        if last and last['en'] and last['verses'][-1]:
            n = _verse_last(v)
            covered = (n is not None and n <= last['end']) if last['end'] is not None else True
            if covered:
                last['verses'].append(v); last['sa'].append(seg); continue
        units.append({'verses': [v], 'sa': [seg], 'en': [], 'end': None})
    return units, whole


def verse_label(verses: list[str], strip: int = 0) -> str:
    vs = ['.'.join(v.split('.')[strip:]) for v in verses if v]
    if not vs:
        return ''
    if len(vs) == 1:
        return vs[0]
    a, b = vs[0], vs[-1]
    pa, pb = a.split('.'), b.split('.')
    if len(pa) == len(pb) and pa[:-1] == pb[:-1]:
        return f'{a}–{pb[-1]}'
    return f'{a}–{b}'


def block_prose(page: dict) -> str:
    """A vishvAsa reading page, presented by its content: verse by verse,
    each verse's number, then its Sanskrit, then the translation of it. A
    translation of the whole chapter follows the chapter's verses. Every
    source line is on the page exactly once, unchanged; only the order in
    which blocks are shown follows the verse (check.py replays lines by their
    numbers). Headings, numbers and captions are the site's own words,
    outside every source line."""
    headings = page.get('headings', {})
    lead, segs = block_segments(page)
    out: list[str] = list(lead)
    if headings:
        # Verse-per-file books (Manu): each file is one verse, already in
        # the order of number, text, commentary.
        return block_prose_in_order(page)
    units, whole = verse_units(segs)
    # Numbers shared by every verse on the page (book and chapter, which the
    # page title already gives) are left off: '1.2.3' shows as '3'.
    ids = [v.split('.') for u in units for v in u['verses'] if v]
    strip = 0
    if ids:
        shortest = min(len(x) for x in ids)
        while strip < shortest - 1 and all(x[strip] == ids[0][strip] for x in ids):
            strip += 1
    seen: set[str] = set()
    for u in units:
        label = verse_label(u['verses'], strip)
        anchor = u['verses'][0]
        open_tag = '<article class="vu"'
        if anchor and anchor not in seen:
            open_tag += f' id="v{e(anchor)}"'; seen.add(anchor)
        out.append(open_tag + '>')
        many = len([v for v in u['verses'] if v]) > 1
        if label and not many:
            out.append(f'<p class="vu-num" aria-label="Verse {e(label)}">{e(label)}</p>')
        elif label:
            out.append(f'<p class="vu-num" aria-label="Verses {e(label)}">{e(label)}</p>')
        for seg in u['sa']:
            out.append(render_segment(seg))
        for seg in u['en']:
            out.append(render_segment(seg))
        out.append('</article>')
    if whole:
        out.append('<h2 class="vh vh-whole">Translation of the chapter</h2>' if units else '')
        for seg in whole:
            out.append(render_segment(seg))
    return ''.join(out)


def block_prose_in_order(page: dict) -> str:
    """A vishvAsa reading page: each block (a Sanskrit verse, or the
    translator's English) is its own section with its own language. Block
    wrapper and front-matter lines stay in the page, unshown, so the page
    still replays its source lines exactly. Headings and captions are the
    site's own words, outside every source line."""
    meta = page['meta']
    first_lang: dict = {}
    for m in meta.values():
        if m['block'] and m['lang'] and m['text'].strip() and m['block'] not in first_lang:
            first_lang[m['block']] = m['lang']
    out: list[str] = []
    para: list[str] = []
    state = {'key': None}

    def flush() -> None:
        if para:
            out.append(f'<p>{"".join(para)}</p>'); para.clear()

    def close() -> None:
        flush()
        if state['key'] is not None:
            out.append('</section>'); state['key'] = None

    def open_(block, lang: str, caption: str = '') -> None:
        close()
        cls = ('vb-sa' if lang == 'sa' else 'vb-en') + ('' if block else ' vb-loose')
        out.append(f'<section class="vb {cls}"{" lang=\"sa\"" if lang == "sa" else ""}>'
                   + (f'<p class="vcap">{e(caption)}</p>' if caption else ''))
        state['key'] = (block, lang)

    for number, line in page['lines']:
        m = meta[number]
        if number in page.get('headings', {}):
            close()
            item, heading = page['headings'][number]
            words = re.sub(r'^\s*\d+\s*', '', heading).strip()
            out.append(f'<h2 class="vh" id="v{e(item)}"><span class="vh-num">{e(item)}</span>'
                       + (f' <span lang="sa">{e(words)}</span>' if words else '') + '</h2>')
        span = f'<span id="l{number}">{e(line)}</span>'
        hidden = f'<span class="g" aria-hidden="true">{span}</span>'
        if m['kind'] in ('front', 'open', 'close'):
            if m['kind'] == 'open' and (state['key'] or (None,))[0] != m['block']:
                open_(m['block'], first_lang.get(m['block'], 'en'), m['caption'])
            flush()
            out.append(hidden)
            if m['kind'] == 'close' and state['key'] and state['key'][0] == m['block']:
                close()
            continue
        if not line.strip():
            flush()
            out.append(hidden)
            continue
        if state['key'] != (m['block'], m['lang']):
            open_(m['block'], m['lang'])
        para.append(f'<span id="l{number}">{md_inline(e(line))}</span>')
    close()
    return ''.join(out)


def page_jump(prefix: str, total: int, compact: bool = False) -> str:
    """Keyboard-accessible jump; no dependence on a server-side route handler."""
    return (f'<form class="page-jump" data-page-jump-form data-page-base="{e(prefix)}" data-page-total="{total}">'
            f'<label>Go to reading page <input type="number" name="page" min="1" max="{total}" required inputmode="numeric" autocomplete="off" placeholder="1–{total}"></label>'
            '<button type="submit">Go</button></form>')


def book_parts(book: dict, parts: list[dict], prefix: str) -> str:
    def entries_for(start: int, end: int) -> str:
        return ''.join(f'<li><a href="{prefix}{i}/" title="Source lines {parts[i-1]["first_line"]}–{parts[i-1]["last_line"]}"><span class="visually-hidden">Reading page </span><span class="part-number">{i}</span></a></li>' for i in range(start, end+1))
    if len(parts) <= 40:
        return f'<ol class="part-list">{entries_for(1,len(parts))}</ol>'
    # Hundreds of pages must not produce a huge *landing-page* scroll.
    grouped=''.join(f'<details class="part-range"><summary>Pages {first}–{min(first+39,len(parts))} <span aria-hidden="true">⌄</span></summary><ol class="part-list">{entries_for(first,min(first+39,len(parts)))}</ol></details>' for first in range(1,len(parts)+1,40))
    return page_jump(prefix,len(parts)) + '<div class="page-ranges">' + grouped + '</div>'


def contents_block(book: dict, pages: list[dict], prefix: str) -> str:
    if (book.get('segments')=='blocks' or 'verses' in pages[0]) and all(p['title'] for p in pages):
        # Named divisions (Book 3 · Chapter 4): one fold per top division
        # when there are many, so the contents never become a wall.
        def item(i, p, name):
            return f'<li><a href="{prefix}{i}/"><span class="num" lang="sa" aria-hidden="true">{deva_num(i)}</span><span class="name">{e(name)}</span></a></li>'
        tops = []
        for i, p in enumerate(pages, 1):
            top, _, rest = p['title'].partition(' · ')
            if not tops or tops[-1][0] != top:
                tops.append((top, []))
            tops[-1][1].append((i, p, rest or top))
        if len(pages) > 40 and len(tops) > 1:
            folds = ''.join(f'<details class="part-range"><summary>{e(top)} <span aria-hidden="true">⌄</span></summary>'
                            f'<ol class="chapter-list">{"".join(item(i, p, n) for i, p, n in rows)}</ol></details>' for top, rows in tops)
            return f'<h2 class="contents-title smallcaps">Contents</h2><div class="page-ranges">{folds}</div>'
        return (f'<h2 class="contents-title smallcaps">Contents</h2>'
                f'<ol class="chapter-list">{"".join(item(i, p, p["title"]) for i, p in enumerate(pages, 1))}</ol>')
    if book.get('segments')=='chapters':
        items=''.join(f'<li><a href="{prefix}{i}/"><span class="num" lang="sa" aria-hidden="true">{deva_num(i)}</span>'
                      f'<span class="name"><span class="visually-hidden">Chapter {i}: </span>{e(p["title"] or f"Chapter {i}")}</span></a></li>'
                      for i,p in enumerate(pages,1))
        return f'<h2 class="contents-title smallcaps">Chapters</h2><ol class="chapter-list">{items}</ol>'
    return (f'<h2 class="contents-title smallcaps">Reading pages</h2>'
            f'<p class="note contents-note">Technical divisions of the source, about the same length each. They are not traditional chapters.</p>'
            f'{book_parts(book, pages, prefix)}')


def upanishad_sections(text: str, pages: list[dict]) -> dict[str, str]:
    """Find real Gutenberg volume headings, not imagined verse alignment.

    Only exact heading lines immediately followed by Peace Chant qualify.
    Extract nothing and alter no source bytes.
    """
    labels={'isa':'Isa-Upanishad','katha':'Katha-Upanishad','kena':'Kena-Upanishad'}
    lines=text.splitlines(keepends=True)
    results={}
    for key,label in labels.items():
        for idx,line in enumerate(lines):
            if line.strip().casefold()!=label.casefold():
                continue
            lookahead=[x.strip().casefold() for x in lines[idx+1:idx+16] if x.strip()]
            if not lookahead or lookahead[0]!='peace chant':
                continue
            number=idx+1
            matches=[i for i,p in enumerate(pages,1) if p['first_line']<=number<=p['last_line']]
            if len(matches)!=1:raise ValueError(f'English {label}: boundary not present in published segments')
            if key in results:raise ValueError(f'English {label}: ambiguous opening')
            results[key]=f'/texts/upanishads-paramananda/{matches[0]}/#l{number}'
    return results


CHAPTER_END = re.compile(r'^(?:The end of\b.*\bchapter\b|Thus in the\b.*\bends the\b.*\bChapter\b)', re.I)
MARKUP_LINE = re.compile(r'^\s*(?:</?details\b[^>]*>(?:<summary>.*</summary>)?|<summary>.*</summary>)\s*$')


def markup_lines(text: str) -> set[int]:
    """Line numbers of front-matter and HTML wrapper lines in a Git-hosted
    Markdown source. They stay in the page (so every byte round-trips) but are
    not shown as reading text."""
    hidden=set();inside=False
    for no,line in enumerate(text.splitlines(),1):
        bare=line.strip()
        if bare=='+++':
            hidden.add(no);inside=not inside;continue
        if inside or MARKUP_LINE.match(line):
            hidden.add(no)
    if inside:raise ValueError('Unclosed front matter in Git-hosted source')
    return hidden


def chapter_segments(text: str, expected: int) -> list[dict]:
    """Split at the translator's own chapter-end lines; never reorder or drop text."""
    lines=text.splitlines(keepends=True)
    hidden=markup_lines(text)
    ends=[no for no,line in enumerate(lines,1) if CHAPTER_END.match(line.strip())]
    if len(ends)!=expected:
        raise ValueError(f'Expected {expected} chapter-end lines, found {len(ends)}')
    pages=[];first=1
    for i,end in enumerate(ends,1):
        last=len(lines) if i==expected else end
        title=re.split(r'designated[,:]?\s*',lines[end-1].strip(),maxsplit=1,flags=re.I)
        name=title[1].strip().rstrip('.:') if len(title)==2 and title[1].strip() else ''
        if not name and end < len(lines):
            name=lines[end].strip().rstrip('.')
        page_lines=[(no,lines[no-1]) for no in range(first,last+1)]
        pages.append({'first_line':first,'last_line':last,'lines':page_lines,'title':name,
                      'hidden':{no for no in hidden if first<=no<=last}})
        first=last+1
    if ''.join(line for page in pages for _,line in page['lines'])!=text:
        raise AssertionError('Chapter reconstruction failed')
    return pages


def english_segments(book: dict, text: str) -> list[dict]:
    if book.get('segments')=='chapters':
        return chapter_segments(text, book['expected_chapters'])
    return segment_gretil(text)


def related_edition(book: dict, companions: dict[str,str], english: list[dict] = ()) -> str:
    """Other ways to read the same work, as one quiet picker. Nothing is
    aligned or merged: each choice opens its own edition."""
    slug=book['slug']
    if slug in GITA_GRETIL:
        label, opts = gita_versions(slug, None, english)
        return f'<div class="center">{version_picker(label, opts, remember=True)}</div>'
    label, opts = work_options(work_of(book), slug, companions)
    if len(opts) > 1:
        return (f'<div class="center">{version_picker(label, opts)}</div>'
                '<p class="note companion-note center">Each is a separate digital text with its own source; they are not merged or aligned.</p>')
    return ''


def english_base(book: dict) -> str:
    return book.get('base') or f"/texts/{book['slug']}/"


def render_english_index(book: dict, pages: list[dict], sections: dict[str,str] | None = None) -> str:
    prefix=english_base(book)
    companions=''
    if book['slug']=='upanishads-paramananda' and sections and all(sections.get(k) for k in ('isa','katha','kena')):
        companions=('<p class="note companion-note">Go straight to the ' + ', the '.join(f'<a href="{e(sections[key])}">{e(name)} translation</a>' for key,name in (('isa','Īśā'),('katha','Kaṭha'),('kena','Kena')))
                    + '. These are Paramananda’s own English passages, in their original order, not synchronised with a Sanskrit edition.</p>')
    picker=''
    if book.get('work_id')=='gita':
        label, opts = gita_versions(gita_key(book), None, GITA_ENGLISH)
        picker=f'<div class="center">{version_picker(label, opts, remember=True)}</div>'
    elif book.get('work_id') in WORK_EN:
        label, opts = work_options(book['work_id'], book['slug'])
        if len(opts) > 1:
            picker=f'<div class="center">{version_picker(label, opts)}</div>'
    if book.get('segments')=='blocks':
        provenance=(f"{e(book['edition'])} From {len(book['files'])} pinned source file{'s' if len(book['files']) != 1 else ''}, only the lines of this translation"
                    f"{' and the Sanskrit it explains' if book['extract'].get('sanskrit') else ''} are taken, whole and unchanged, in their order. "
                    "Other commentaries and translations in those files, some of them modern or machine-made, are left out.")
    elif book.get('source_type')=='git':
        provenance=f"{e(book['edition'])} The pinned source files are joined in order and otherwise unchanged."
    else:
        provenance=f"The complete Project Gutenberg edition, {e(book['kind']).lower()}, including its notices. The original file is unchanged."
    work=book.get('work_id') or ''
    body=f'''<div class="page"><header class="cover"><h1>{e(book['title'])}</h1>{name_line(work, book['title'])}<p class="byline">{e(book['translator'])}</p>
<p class="note">{e(book['description'])}</p></header>
{picker}{begin_block(prefix + '1/', book['slug'])}{companions}
{contents_block(book, pages, prefix)}
<div class="provenance"><p>{provenance}</p>
<p><a href="/sources/#{e(book['slug'])}">Edition notes</a> · <a href="/downloads/{e(book['slug'])}.txt" download>{'Download the text as taken' if book.get('segments')=='blocks' else 'Download the exact source'}</a></p><p class="offline-note" data-offline-note hidden></p></div></div>'''
    name=everyday_name(work)
    title=f"{name} in English, tr. {book['translator']} ({book['title']})" if name else f"{book['title']} in English, tr. {book['translator']}"
    desc=(f"{name or book['title']} in English, translated by {book['translator']}{' (some chapters)' if book['slug'] in PARTIAL_ENGLISH else ''}:"
          f" {len(pages)} page{'s' if len(pages) != 1 else ''}, free to read online and offline.{also_called(work)}")
    return document(title, desc, body, prefix, og_type='book', offline_book=(prefix, len(pages)),
                    structured=book_ld(book['title'],prefix,'en',desc,translator=book['translator'],
                                       alt=[name, *NAMES[work].get('also', [])] if name else ''))


def render_reading_page(book: dict, page: dict, index: int, total: int, *, prefix: str, lang: str,
                        prose_class: str, default_lines: bool, slug_for_sources: str, label: str) -> str:
    chapters = book.get('segments') == 'chapters'
    blocks = book.get('segments') == 'blocks'
    unit = 'Chapter' if chapters else 'Page'
    options = reader_controls(links=book_links(prefix, 'Contents' if blocks else 'All chapters' if chapters else 'All reading pages', slug_for_sources))
    heading = f'Chapter {index} of {total}' if chapters else f'Reading page {index} of {total}'
    if blocks or ('verses' in page and page.get('title')):
        heading = e(page['title']) if page.get('title') else f'Page {index} of {total}'
    if chapters and page.get('title'):
        label += f'<p class="gloss">{e(page["title"])}</p>'
    end_note = ('Chapters follow the translator’s own chapter endings.' if chapters
                else 'Divisions follow the source files; long ones are split into pages between passages.' if blocks
                else 'Chapters and verse numbers follow the e-text’s own references; long chapters are split between verses.' if 'verses' in page and page.get('title')
                else 'Verse numbers are the e-text’s own; pages are split between verses.' if page.get('verses')
                else 'Reading pages are technical divisions, not chapters.')
    tl = f' lang="{lang}"' if lang != 'en' else ''
    body=f'''<div class="reader" data-reading-page data-book-id="{e(book['slug'])}" data-part="{index}" data-part-total="{total}" data-reading-base="{e(prefix)}" data-default-lines="{'true' if default_lines else 'false'}">
<header class="reader-head"><p class="smallcaps">{heading}</p><h1{tl}>{e(book['title'])}</h1>{label}</header>
<div class="reader-paper" data-reader-text><div class="reader-prose {prose_class}" lang="{lang}" data-source-lines>{block_prose(page) if blocks else verse_lines_page(page, book.get('layout')) if page.get('verses') else reading_paragraphs(page, lang=lang)}</div></div>
{pager(prefix, index, total, unit)}
<p class="end-note">{end_note} <a href="/sources/#{e(slug_for_sources)}">Edition and licence</a></p></div>'''
    return body, options


def render_english_part(book: dict, page: dict, index: int, total: int) -> str:
    prefix=english_base(book)
    poetic=False
    body, options = render_reading_page(book, page, index, total, prefix=prefix, lang='en',
        prose_class='poetic-lines' if poetic else '', default_lines=poetic, slug_for_sources=book['slug'],
        label=f'<p class="quiet">{e(book["translator"])}</p>' + (
            version_picker(*gita_versions(gita_key(book), index, GITA_ENGLISH), remember=True) if book.get('work_id')=='gita' else ''))
    unit_label = 'Chapter' if book.get('segments') == 'chapters' else 'Reading page'
    name = f"{book['title']} · {page['title']}" if book.get('segments') == 'blocks' and page.get('title') else f"{book['title']} · {unit_label} {index}"
    return document(name, f"Read {page.get('title') or unit_label.lower() + ' ' + str(index)} of {book['title']}, in the English of {book['translator']}.",body,f'{prefix}{index}/',
                    crumb=('Bhagavad Gītā','/gita/') if book.get('work_id')=='gita' else (book['title'], prefix),
                    options=options, offline_book=(prefix, total), offline_chapter=index if book.get('segments')=='chapters' else None)


def render_search() -> str:
    body='''<section class="page"><form class="search-form" role="search" data-search-form action="/search/" method="get">
<label for="verse-search" class="visually-hidden">Search the library</label><input type="search" id="verse-search" name="q" placeholder="Search books and texts" autocomplete="off" autofocus data-verse-search>
<div class="search-scope"><label for="search-scope">in</label><select id="search-scope" name="book" data-search-scope><option value="">all texts</option></select></div></form>
<p class="result-count" role="status" aria-live="polite" data-verse-status></p><div data-verse-results class="search-results"></div>
<p class="search-hint" data-search-hint>Type a book’s name, such as <em>shiva purana</em>, or words from an English translation, such as <em>duty</em>. For Sanskrit, type Devanagari or IAST, with or without diacritics, so <em>karmanye</em> finds कर्मण्ये. A reference such as 2.47 opens that Gītā verse.</p></section>'''
    return document('Search', 'Find books by name, and search the English translations and the Sanskrit texts in Devanagari, IAST or plain letters.', body, '/search/')


def render_not_found() -> str:
    body='''<section class="page center"><header class="cover"><p class="chapter-numeral" lang="sa" aria-hidden="true">४०४</p><h1>This page is not on the shelf.</h1></header>
<p class="note">The address may be mistyped, or a reading page number may be past the end of its book. Every published text keeps its address.</p>
<form class="search-form" role="search" action="/search/" method="get"><label for="nf-search" class="visually-hidden">Search the library</label><input type="search" id="nf-search" name="q" placeholder="Search the texts" autocomplete="off"></form>
<p class="center spaced"><a class="begin" href="/">Return to the library</a></p></section>'''
    return document('Page not found', 'This address is not part of the Śāstrālaya library.', body, '/404.html', noindex=True)


# Where the text itself begins, for the few translations that open with a
# publisher's or editor's foreword or a note on a damaged scan (source line
# numbers of the pinned files). Search leaves out the lines before it.
TEXT_STARTS = {'isa-sankara-sitarama': 25, 'kena-sankara-sitarama': 25, 'mundaka-sankara-sitarama': 25,
               'isa-sankara-hiriyanna': 11, 'katha-sankara-sitarama': 14}
WRAPPER_LINE = re.compile(r'^\s*(?:\+\+\+|\w+ = |</?(?:details|summary)\b)')
PG_MARK = re.compile(r'^\s*\*\*\*\s*(START|END) OF TH(?:E|IS) PROJECT GUTENBERG', re.I)


def english_search_rows(book: dict, pages: list[dict]) -> list[list]:
    """The English lines of one translation: [source line, reading page, text].
    Left out: file wrapper lines, Sanskrit (in either script), forewords and
    Project Gutenberg's own notices. Markdown marks are dropped from the text."""
    all_lines = [(n, line) for page in pages for n, line in page['lines']]
    marks = {m.group(1).upper(): n for n, line in all_lines if (m := PG_MARK.match(line))}
    first = max(TEXT_STARTS.get(book['slug'], 0), marks.get('START', -1) + 1)
    last = marks.get('END', float('inf'))
    rows = []
    for i, page in enumerate(pages, 1):
        meta, hidden = page.get('meta', {}), page.get('hidden', ())
        for n, line in page['lines']:
            kind = meta.get(n, {}).get('kind', 'body')
            if not first <= n < last or n in hidden or kind not in ('body', 'loose'):
                continue
            if WRAPPER_LINE.match(line) or re.search('[\u0900-\u097f]', line) or line_kind(line) == 'iast':
                continue
            if by_verse(book):  # footnote marks are not words of the text
                line = LOST_LINK.sub('(', INLINE_NOTE.sub(r' [\1]', re.sub(r'\[\^[^\]\s]+\](?::(?= ))?', '', line)))
            text = re.sub(r'\\(?=[|\[\]*_#()\\])|\*+|^\s*>\s?', '', line).strip()
            if re.search('[A-Za-z]', text):
                rows.append([n, i, text])
    return rows


def search_words(text: str) -> set[str]:
    """English words as the search box compares them (app.js `words`): lower
    case, no diacritics, singular. A word written with diacritics also counts
    under its folded spelling ('~krsna'), so 'krishna' finds Kṛṣṇa."""
    found = set()
    for word in re.findall(r"[^\W\d_]+|\d+", unicodedata.normalize('NFC', text)):
        if not (word.isalpha() or word.isdecimal()):
            continue  # '½' is neither a word nor a number here
        plain = re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFD', word)).lower()
        found.add(search_stem(plain))
        if not word.isascii():
            found.add('~' + search_fold(word))
    return found


def search_stem(word: str) -> str:
    """'duties' and 'duty', 'souls' and 'soul' are one word to a reader."""
    if len(word) > 4 and word.endswith('ies'):
        return word[:-3] + 'y'
    if len(word) > 3 and word.endswith('s') and word[-2] not in 'sui':
        return word[:-1]
    return word


def search_english(index: list[dict], shards: dict) -> str:
    """Which translations hold a word, as one number per word (bit i: the
    i-th translation), so an English search opens only those."""
    ids = [x['id'] for x in index if x['kind'] == 'english']
    words: dict[str, int] = {}
    for i, book in enumerate(ids):
        for row in shards[book]['rows']:
            for w in search_words(row[2]):
                words[w] = words.get(w, 0) | 1 << i
    return json.dumps({'v': 1, 'ids': ids, 'w': dict(sorted(words.items()))}, ensure_ascii=False, separators=(',', ':')) + '\n'


def search_shards(verse_records: list[dict], manifest: dict, gretil: dict,
                  english_pages: dict[str, list[dict]] | None = None) -> tuple[list[dict], dict]:
    """Compact, per-book search data: positional rows instead of repeated keys.

    Gītā rows: [chapter, verse, devanagari, machine-iast]
    IAST rows: [source line number, reading page, source line text]
    English books: {'pages': [reading page titles], 'rows': [[line, page, text]]}

    The first entry of each work also carries its everyday names and where
    the work opens, so the search page can find books by name.
    """
    index=[{'id':'gita','book':'Bhagavad Gītā','kind':'gita','base':'/gita/','shelf':'gita','shelf_name':SHELF_NAME['gita']}]
    shards={'gita':[[r['chapter'],r['verse'],r['text'],to_iast(r['text'])] for r in verse_records]}
    for item in manifest['gretil']:
        rows=[]
        for i,page in enumerate(gretil[item['slug']]['pages'],1):
            for n,line in page['lines']:
                if line.strip():
                    rows.append([n,i,line.rstrip('\r\n')])
        shards[item['slug']]=rows
        label=item['title'] if is_primary(item) else version_label(item)
        shelf=gretil_group(item)
        index.append({'id':item['slug'],'book':label,'kind':'gretil','base':f"/works/{item['slug']}/",
                      'shelf':shelf,'shelf_name':SHELF_NAME[shelf]})
    # Shelf by shelf, in the order of the home page, so search can group them.
    order=[key for key,_,_ in HOME_GROUPS]
    index=[index[0]]+sorted(index[1:],key=lambda x:order.index(x['shelf']))
    works={x['id']: work_of(b) for x in index[1:] for b in manifest['gretil'] if b['slug']==x['id']} | {'gita':'gita'}
    authors={b['slug']: b.get('author','') for b in manifest['gretil']}
    for book in manifest['english'] if english_pages else ():
        work=book.get('work_id') or ''
        shelf='gita' if work=='gita' else book.get('shelf') or (gretil_group(WORKS[work][0]) if work in WORKS else WORK_EN[work][0]['shelf'] if work in WORK_EN else 'upanishad')
        key=f"en-{book['slug']}"
        works[key]=work; authors[key]=book['translator']
        pages=english_pages[book['slug']]
        shards[key]={'pages':[p.get('title') or f"{'Chapter' if book.get('segments')=='chapters' else 'Page'} {i}" for i,p in enumerate(pages,1)],
                     'rows':english_search_rows(book,pages)}
        index.append({'id':key,'book':everyday_name(work) or book['title'],'kind':'english','base':english_base(book),
                      'shelf':shelf,'shelf_name':SHELF_NAME[shelf]})
    lead=set()
    for x in index:
        work=works[x['id']]
        x['work']=work or x['id']
        if authors.get(x['id']): x['by']=authors[x['id']]
        if work not in lead and (work=='gita' or work in WORKS or work in WORK_EN) and (x['kind']!='gretil' or x['id']==work):
            lead.add(work)
            x['title']='Bhagavad Gītā' if work=='gita' else work_title(work)
            x['home']='/gita/' if work=='gita' else work_home(work)
            x['english']=work=='gita' or has_english(work)
            if work in NAMES: x.update(NAMES[work])
    return index, shards


def search_fold(text: str) -> str:
    """The search box's folding (app.js `fold`), exactly: no diacritics, no
    spaces or punctuation, common ASCII spellings as their IAST letters."""
    t = re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFD', text)).lower()
    for a, b in (('ṣ', 's'), ('ṭ', 't'), ('ḍ', 'd'), ('ṇ', 'n'), ('ṃ', 'm'), ('ḥ', 'h')):
        t = t.replace(a, b)
    t = re.sub('[^a-z0-9]+', '', t)
    for a, b in (('aa', 'a'), ('ii|ee', 'i'), ('uu|oo', 'u'), ('sh', 's'), ('ch', 'c'), ('ri', 'r')):
        t = re.sub(a, b, t)
    return t


def search_overview(index: list[dict], shards: dict[str, list]) -> str:
    """Which texts can hold a search at all, so searching every text opens
    only those. For each run of two or three folded letters found anywhere in
    a line: one bit per text. A text is skipped only when some run of the
    query's letters is in none of its lines, so nothing that matches is ever
    missed. 'deva' lists texts with Devanagari lines, searched for Devanagari
    queries as typed."""
    index = [x for x in index if x['kind'] != 'english']  # see search_english
    ids = [x['id'] for x in index]
    width = (len(ids) + 7) // 8
    grams: dict[str, bytearray] = {}
    deva = []
    for i, entry in enumerate(index):
        seen: set[str] = set()
        has_deva = False
        for row in shards[entry['id']]:
            text = row[3] if entry['kind'] == 'gita' else row[2]
            has_deva = has_deva or bool(re.search('[\u0900-\u097f]', row[2]))
            f = search_fold(text)
            seen.update(f[k:k + 3] for k in range(len(f) - 2))
            seen.update(f[k:k + 2] for k in range(len(f) - 1))
        if has_deva:
            deva.append(entry['id'])
        for g in seen:
            bits = grams.setdefault(g, bytearray(width))
            bits[i >> 3] |= 1 << (i & 7)
    import base64
    data = {'v': 1, 'ids': ids, 'deva': deva,
            'g': {g: base64.b64encode(bytes(b)).decode('ascii') for g, b in sorted(grams.items())}}
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n'


def render_gretil_index(book: dict, pages: list[dict], companions: dict[str,str] | None = None, english: dict | None = None) -> str:
    prefix=f"/works/{book['slug']}/"
    work = work_of(book)
    primary = WORKS.get(work, [book])[0]
    sub = f'<p class="note" lang="sa-Latn">{e(book["subtitle"])}</p>' if book.get('subtitle') else ''
    author = f'<p class="byline" lang="sa-Latn">{e(book["author"])}</p>' if book.get('author') else ''
    body=f'''<div class="page"><header class="cover"><h1 lang="sa-Latn">{e(book['title'])}</h1>{name_line(work, book['title']) if primary is book else ''}{author}{sub}<p class="byline">{e(category_of(book))} · Sanskrit in IAST</p></header>
{related_edition(book,companions or {},english)}{begin_block(prefix + '1/', book['slug'])}
{contents_block(book, pages, prefix)}
<div class="provenance"><p>{e(book['source_note'])}</p><p>One attributed digital text, with its line order, spelling and editorial markers kept. Not a modern translation or an independent collation.</p>
<p><a href="/sources/#{e(book['slug'])}">Edition and licence</a> · <a href="/downloads/{e(book['slug'])}.txt" download>Download the exact source</a></p><p class="offline-note" data-offline-note hidden></p></div></div>'''
    label = book['title'] if primary is book else version_label(book)
    title = named_title(work, label)
    desc=(f"{title}: the Sanskrit text in IAST, {len(pages)} page{'s' if len(pages) != 1 else ''}, free to read online and offline."
          + (f" By {book['author']}." if book.get('author') else '') + (also_called(work) if primary is book else ''))
    crumb=('Bhagavad Gītā','/gita/') if book['slug'] in GITA_GRETIL else ((primary['title'], f"/works/{primary['slug']}/") if primary is not book else ('Śāstrālaya','/'))
    return document(title, desc, body, prefix, og_type='book', offline_book=(prefix, len(pages)), crumb=crumb,
                    structured=book_ld(book['title'], prefix, 'sa-Latn', desc, license_url=book.get('license_url',''),
                                       alt=[everyday_name(work), *NAMES.get(work, {}).get('also', [])] if everyday_name(work) else ''))


# The e-text's own reference, with the brackets around it, any half-verse
# mark after it ('/1', 'ab') and the danda after it, or a number that opens
# the line ('1.3.1/.'): kept in the line, not shown, since the verse number
# above says the same.
SHOWN_REF = re.compile(r'[\[(]?\*{0,2}' + GRETIL_REF.pattern + r'[a-z]{0,2}(?:\*\d+)?(?:/\w{1,3})?/?\|?\s?[\])]?:?(?:\s*(?://|\|\||\||॥|/(?=\s*$)))?'
                       + r'|^\s*\d+(?:\.\d+){1,3}[a-z]?\s*/\.?')
WRAPPED = re.compile(r'(<i class="[a-z]+">.*?</i>)')
REF_CLOSER = re.compile(r'((?://|\|\||\||/)\s*)(<i class="ref">[^<]*)</i>(\s*(?://|\|\||\||/))(\s*)$')
TOPIC_TAG = re.compile(r'^\s*(?:<[^<>]{1,120}>|\{[^{}]{1,120}\}|\[\{[^{}]{1,80}\})\s*$')
CAESURA = re.compile(r'(?:^|(?<=\s))[$&%*](?=\s|$)|(?<=\S)&(?=\S)')
START_LINE = re.compile(r'^START\s.*$')
PAGE_MARK = re.compile(r'\(p\.\s*\d+\)')
# The verse's own closing number ('… || 12 ||'): kept and shown, but quiet,
# since the verse number above says the same.
OWN_NUMBER = re.compile(r'((?:\|\||//|॥|\|)\s*)(\d+)(\s*(?:\|\||//|॥|\|)?\s*(?:<i class="ref">.*)?)$')


def _wrap(line: str, rules: list[tuple[re.Pattern, str]]) -> str:
    """The line, escaped, with each text's own markers wrapped: 'ref' (the
    e-text's references, hidden) or 'ap' (editorial apparatus, quiet)."""
    spans: list[tuple[int, int, str]] = []
    for rx, cls in rules:
        for m in rx.finditer(line.rstrip('\n')):
            if m.end() > m.start() and not any(a < m.end() and m.start() < b for a, b, _ in spans):
                spans.append((m.start(), m.end(), cls))
    out, at = [], 0
    for a, b, cls in sorted(spans):
        out.append(e(line[at:a]) + f'<i class="{cls}">{e(line[a:b])}</i>')
        at = b
    out.append(e(line[at:]))
    return ''.join(out)


LINE_MARK = re.compile(r'(?:/|\||।|॥|\s\.\.?)\s*(?:\d+\s*(?:/|\||।|॥|\.)*)?\s*$')
LINE_TAIL = re.compile(r'(?:\s*(?:\([^()]*\)|\[[^\[\]]*\]|=\s*\S+|[A-Z]\w{0,3}))+\s*$')
DOUBLE_MARK = re.compile(r'(?://|\|\||॥)\s*(?:\d+\s*(?:/|\||।|॥)*)?\s*$')
INNER_DOT = re.compile(r'(?<=[^\W\d_])(?<![A-Z])\.\.?(?=[^\W\d_])')
TAG_SPLIT = re.compile(r'(<[^>]*>)')


def _break_points(shown: str) -> str:
    """Let a phone wrap a line where the e-text joins words with '.' or the
    sandhi mark '^' instead of a space ('tu.kapālena'): a <wbr> after each,
    outside tags. Without it the whole line is one word and breaks
    mid-syllable. The text itself is unchanged."""
    parts = TAG_SPLIT.split(shown)
    for i in range(0, len(parts), 2):
        parts[i] = INNER_DOT.sub(lambda m: m.group(0) + '<wbr>', parts[i])
    return ''.join(parts).replace('<i class="jn">^</i>', '<i class="jn">^</i><wbr>')


def _verse_lines(page: dict, hide: list[re.Pattern]) -> set[int]:
    """Lines that are lines of verse: each starts on a new line, and when a
    phone has to wrap one, the rest hangs indented under it. A verse's
    lines end in a daṇḍa or '/'; prose commentary after a verse flows as a
    paragraph. Within each verse unit: if most lines end in a mark, all of
    them are verse; otherwise the opening lines up to the first '//' or
    '||' are (the verse before its commentary)."""
    starts = sorted(page.get('verses', {}))
    if not starts:
        return set()
    alts = page.get('alts', set())
    ends = sorted(page.get('verse_ends', set()))
    lines = page['lines']
    out: set[int] = set()
    unit: list[tuple[int, str]] = []

    def visible(text: str) -> str:
        for rx in hide:
            text = rx.sub('', text)
        return LINE_TAIL.sub('', SHOWN_REF.sub('', text)).strip()

    def close() -> None:
        body = [(n, visible(t)) for n, t in unit if t.strip() and n not in alts]
        body = [(n, t) for n, t in body if t]
        unit.clear()
        if len(body) == 1 and len(body[0][1]) <= 90 and DOUBLE_MARK.search(body[0][1]):
            out.add(body[0][0])
        if len(body) < 2:
            return
        marked = sum(1 for _, t in body if LINE_MARK.search(t))
        sizes = sorted(len(t) for _, t in body)
        short = (len(body) <= 8 and sizes[-1] <= 75 and sizes[len(sizes) // 2] <= 60) or (
            len(body) in (2, 4) and sizes[-1] <= 85 and sizes[0] * 10 >= sizes[-1] * 6)
        if (marked * 2 >= len(body) and sizes[-1] <= 110) or short:
            out.update(n for n, _ in body)
            return
        for i, (n, t) in enumerate(body[:8]):
            if len(t) > 90:
                return
            if DOUBLE_MARK.search(t):
                if i:
                    out.update(m for m, _ in body[:i + 1])
                return

    start_set, end_set = set(starts), set(ends)
    inside = False
    for n, t in lines:
        if n in start_set:
            close(); inside = True
        if inside:
            unit.append((n, t))
        if n in end_set and inside:
            close(); inside = False
    close()
    return out


def verse_lines_page(page: dict, layout: dict | None = None) -> str:
    """A GRETIL page by verse: each verse's number, then its lines. Lines
    that belong to no verse (headings, colophons) stand on their own. The
    e-text's reference ('BhP_01.01.001') stays in its line, hidden; a second
    copy of a verse (split into words) is folded under it. Where nearly every
    verse is a single line (sūtras, prose sentences), numbers stand in the
    margin instead of above each line."""
    layout = layout or {}
    starts = page.get('verses', {})
    ends = page.get('verse_ends', set())
    alts = page.get('alts', set())
    splits = page.get('splits', set())
    hide = [re.compile(x) for x in layout.get('hide', []) + ([layout['ref']] if layout.get('ref') and not layout.get('show_ref') else [])] + [START_LINE]
    quiet = [re.compile(x) for x in layout.get('quiet', [])] + [CAESURA, TOPIC_TAG]
    out: list[str] = []
    para: list[str] = []
    inside = False
    folded = False
    verse_lines = _verse_lines(page, hide + quiet + [PAGE_MARK])

    def flush() -> None:
        if para:
            out.append(f'<p>{"".join(para)}</p>'); para.clear()

    def fold(state: bool) -> None:
        nonlocal folded
        if state != folded:
            flush()
            out.append('<details class="alt"><summary>Word-split reading</summary>' if state else '</details>')
            folded = state

    for number, line in page['lines']:
        if number in starts:
            fold(False); flush()
            if inside:
                out.append('</div>')
            label = starts[number]
            out.append(f'<div class="gv" id="v{number}">' + (f'<p class="vu-num" aria-label="Verse {e(label)}">{e(label)}</p>' if label.strip('0') else ''))
            inside = True
        fold(number in alts)
        if not line.strip():
            flush()
            out.append(f'<span class="g" aria-hidden="true"><span id="l{number}">{e(line)}</span></span>')
        else:
            shown = ''.join(part if part.startswith('<i ') else SHOWN_REF.sub(lambda m: f'<i class="ref">{m.group(0)}</i>', part)
                            for part in WRAPPED.split(_wrap(line, [(rx, 'ref') for rx in hide] + [(rx, 'ap') for rx in quiet])))
            shown = REF_CLOSER.sub(r'\1\2\3</i>\4', shown)
            if inside:
                shown = OWN_NUMBER.sub(lambda m: f'{m.group(1)}<i class="own">{m.group(2)}</i>{m.group(3)}', shown, count=1)
            shown = PAGE_MARK.sub(lambda m: f'<i class="pg">{m.group(0)}</i>', shown)
            shown = shown.replace('^', '<i class="jn">^</i>')
            shown = _break_points(shown)
            classes = ' '.join(c for c, on in (('sp', number in splits), ('vl', number in verse_lines)) if on)
            para.append(f'<span id="l{number}" class="{classes}">{shown}</span>' if classes else f'<span id="l{number}">{shown}</span>')
        if number in ends and inside:
            fold(False); flush(); out.append('</div>'); inside = False
    fold(False)
    flush()
    if inside:
        out.append('</div>')
    sutra = layout.get('unit') == 'sutra' or (layout.get('unit') != 'verse' and _mostly_single(page))
    return (f'<div class="gvs sutras">' if sutra else '<div class="gvs">') + ''.join(out) + '</div>'


def _mostly_single(page: dict) -> bool:
    """Nearly every verse on the page is one line: a sūtra text or numbered
    prose."""
    starts = sorted(page.get('verses', {}))
    ends = sorted(page.get('verse_ends', set()))
    if len(starts) < 8:
        return False
    text = dict(page['lines'])
    single = 0
    for a in starts:
        b = ends[min(bisect.bisect_left(ends, a), len(ends) - 1)] if ends else a
        if sum(1 for n in range(a, max(a, b) + 1) if n in text and text[n].strip()) == 1:
            single += 1
    return single >= len(starts) * 0.8


def render_gretil_part(book: dict, page: dict, index: int, total: int) -> str:
    prefix=f"/works/{book['slug']}/"
    body, options = render_reading_page(book, page, index, total, prefix=prefix, lang='sa-Latn',
        prose_class='sanskrit-lines', default_lines=not page.get('verses'), slug_for_sources=book['slug'],
        label='' if page.get('title') else f'<p class="quiet">Source lines {page["first_line"]}–{page["last_line"]}</p>')
    if page.get('title'):
        return document(f'{book["title"]} · {page["title"]}',f'{page["title"]} of {book["title"]}, in IAST Sanskrit.',body,f'{prefix}{index}/',
                        crumb=(book['title'], prefix), options=options, offline_book=(prefix, total))
    return document(f'{book["title"]}, page {index}',f'IAST Sanskrit reading page {index} of {book["title"]}.',body,f'{prefix}{index}/',
                    crumb=(book['title'], prefix), options=options, offline_book=(prefix, total))


def render_sources(manifest: dict, receipts: dict) -> str:
    g=manifest['sanskrit'][0]
    rows=[]
    for b in manifest['english']:
        if b.get('source_type')=='git':
            origin=f'<a href="{e(b["source"])}">Pinned Git files</a> · {e(b["license"])}. {e(b["license_note"])}'
            if b.get('segments')=='blocks':
                origin+=f' <span class="quiet">{e(b["edition"])}</span>'
        else:
            origin=f'<a href="https://www.gutenberg.org/ebooks/{b["id"]}">PG #{b["id"]}</a>'
        rows.append(f'''<tr id="{e(b['slug'])}"><td><a href="{e(english_base(b))}">{e(b['title'])}</a></td><td>{e(b['translator'])}</td><td>English, {e(b['kind'])}</td><td>{origin}</td></tr>''')
    gretil_rows=''.join(f'''<section id="{e(b['slug'])}"><h2>{e(version_label(b))}</h2><p>{e(category_of(b))}. Source witness: {e(b['source_note'])}</p><p>IAST Sanskrit, keeping line order and source markers. Not a paired translation, and not independently collated against print. <a href="/works/{e(b['slug'])}/">Read it</a> · <a href="{e(b['source'])}">Pinned original text</a></p><p>Text licence: <a href="{e(b['license_url'])}">{e(b['license'])}</a>. Credits: GRETIL / SUB Göttingen; INDOLOGY GRETIL-mirror; derived plain-text extraction by tokushige-koyasan. No commercial use; this adapted presentation is shared under the same licence.</p></section>''' for b in manifest['gretil'])
    # Books built from many small files get one line; every file's hash is
    # still in /source-receipts.json.
    many={}
    for b in manifest['english']:
        if len(b.get('files',()))>3:
            many[f"en-{b['slug']}-"]=b
    shown=[];folded={}
    for r in receipts['receipts']:
        key=next((k for k in many if r['file'].startswith(k)),None)
        if key:folded.setdefault(key,[]).append(r)
        else:shown.append(r)
    receipt_rows=''.join(f'<li><code>{e(r["file"])}</code> · SHA-256 <code>{e(r["sha256"])}</code></li>' for r in shown)
    receipt_rows+=''.join(f'<li>{e(many[k]["title"])} ({e(many[k]["translator"])}): {len(rs)} pinned files, {human_size(sum(x["bytes"] for x in rs))}, hashes in <a href="/source-receipts.json">source-receipts.json</a></li>' for k,rs in folded.items())
    body=f'''<div class="prose"><h1>Sources &amp; editions</h1><p class="note">Every book names where its text came from, which edition it is, and what we do not claim. Sources are not interchangeable with translations or commentaries.</p>
<section id="gita"><h2>Bhagavad Gītā · Sanskrit</h2><p>Edition: {e(g['edition'])}. Declared scope: {e(g['scope'])}.</p><p><a href="{e(g['source'])}">Pinned upstream Git revision</a> · <a href="{e(g['license_url'])}">Upstream Unlicense</a> · Files: <a href="/downloads/gita-verses.json" download>verses</a> (Sanskrit only, see below), <a href="/downloads/gita-chapters.json" download>chapter names</a> (exact). Attribution is given even though the source dedicates its contents to the public domain.</p><p>{e(g['disclaimer'])}</p><p>The Sanskrit is ancient; the digital transcription is separately attributed. The IAST shown under each verse is a machine transliteration made here. The pinned verse file also carries word meanings and a transliteration that match Swami Mukundananda’s copyrighted <em>Bhagavad Gita: The Song of God</em>; they are not used, and the verse download is trimmed to each record’s id, chapter, verse number and Sanskrit text. The receipt below is for the untrimmed upstream file. The classical Sanskrit commentaries shown with the Gītā come from the same pinned revision; its modern English and Hindi translations are not used.</p></section>
<section><h2>English translations</h2><p>English is chosen for meaning, not word-matching: only translations and explanations by teachers who stand in a living tradition of the text are kept. Literal or purely academic renderings are left out on purpose. Every one is in the public domain: published before 1931. Project Gutenberg e-books are complete and keep their notices; Git-hosted texts are pinned by Git object hash. The vishvAsa project’s files gather many commentaries and translations of each verse, and state no licence of their own; from them only the named public-domain translation, and the Sanskrit it explains, is taken, line for line and unchanged. Modern copyrighted translations and machine (AI) translations in the same files are not published, not even hidden. Where a digital text carries a translation only in part, its page says so. This site is independent of all these hosts.</p><div class="table-scroll"><table><thead><tr><th>Work</th><th>Translator / editor</th><th>Scope</th><th>Source</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>
<section><h2>Sanskrit digital editions</h2><p>GRETIL-derived TEI body extractions (not page scans) kept in IAST, each identified by a pinned upstream Git blob, with editorial markers and source spelling retained. Extracted source notes are not a substitute for independent collation. Each digital text is licensed CC BY-NC-SA 4.0; reuse requires attribution, non-commerciality and share-alike. The site's interface has separate rights from these texts.</p></section>{gretil_rows}
<section><h2>Not published yet</h2><p>Modern translations without permission to redistribute; uncollated Sanskrit witnesses; uncleared SARIT editorial reconstructions; and scanned PDFs. None of these are shown as hosted books.</p></section>
<section><h2>Offline reading</h2><p>When you open a book, this browser quietly keeps a copy of all its pages so it can be read without a connection. You can also keep the whole library, single books, single Gītā chapters, and, separately, the exact source files, on the <a href="/offline/">Offline</a> page. Nothing is sent anywhere; there are no accounts, ads or analytics.</p></section>
<section><h2>Build receipts</h2><p>SHA-256 hashes of the exact source bytes used for this release. Upstream Gutenberg texts can change; each release records new receipts. Every Git-hosted source is separately pinned by Git object hash.</p><ul class="receipt-list">{receipt_rows}</ul></section>
<section><h2>Corrections</h2><p>Notice a missing passage or a transcription error? Report it with the text, chapter, verse and a cited witness. The source reading is kept and any correction documented, never silently mixed with another edition.</p><p>Traditional teachings are presented as attributed historical sources. Readers should distinguish the mūla, each bhāṣya, and any modern interpretation. Historical medicine, law and astrology are not modern professional advice.</p></section></div>'''
    return document('Sources and editorial policy', 'Source records, licenses, and editorial status for every hosted text.', body, '/sources/')


def render_bookmarks() -> str:
    """The shell of the reader's own list. The list itself lives only in the
    reader's browser, so the page is the same for everyone and not indexed."""
    body = '''<div class="page" data-bookmarks-page><header class="cover"><h1>Bookmarks</h1><p class="note">Kept in this browser, on this device only. Nothing is sent anywhere.</p></header>
<p class="note" data-bookmarks-empty hidden>No bookmarks yet. While reading, open the Aa menu and press Bookmark to keep your spot.</p>
<ul class="bookmark-list" role="list" data-bookmark-list></ul>
<noscript><p class="note">Bookmarks need JavaScript.</p></noscript></div>'''
    return document('Bookmarks', 'The places you have kept while reading, in this browser only.', body, '/bookmarks/', noindex=True)


def render_about() -> str:
    body='''<div class="prose"><h1>About</h1><p class="note">Śāstrālaya is a free, quiet library of Sanskrit originals and attributed English translations, each with its source named, readable offline.</p>
<section><h2>Who makes it</h2><p>Śāstrālaya is made by Anubhab Dey, who is on GitHub at <a href="https://github.com/Anubhab-Dey">github.com/Anubhab-Dey</a>.</p></section>
<section><h2>The site</h2><p>The code that builds this site is open: <a href="https://github.com/shastralaya/shastralaya.github.io">github.com/shastralaya/shastralaya.github.io</a>. Where every text comes from, and under what licence, is on <a href="/sources/">Sources &amp; editions</a>. There are no accounts, ads or analytics.</p></section></div>'''
    return document('About', 'Who makes Śāstrālaya, and where its code lives.', body, '/about/')


def human_size(n: int) -> str:
    """Decimal units, as phones and browsers report storage."""
    if n >= 10_000_000:
        return f'{n/1_000_000:.0f} MB'
    if n >= 1_000_000:
        return f'{n/1_000_000:.1f} MB'
    return f'{max(1, round(n/1000))} KB'


# Files the offline worker keeps on install; every saved library needs them.
OFFLINE_CORE = ('index.html', 'gita/index.html', 'search/index.html', 'sources/index.html', 'offline/index.html', 'about/index.html', 'bookmarks/index.html',
                '404.html', 'manifest.webmanifest', 'assets/style.css', 'assets/app.js', 'assets/favicon.svg',
                'assets/icon-192.png', 'assets/fonts/tiro-devanagari-sanskrit-devanagari-400-normal.woff2',
                'assets/fonts/eb-garamond-latin-400-normal.woff2', 'assets/fonts/eb-garamond-latin-ext-400-normal.woff2',
                'assets/fonts/cormorant-garamond-latin-400-normal.woff2', 'assets/fonts/cormorant-garamond-latin-ext-400-normal.woff2',
                'assets/fonts/cormorant-garamond-latin-400-italic.woff2', 'assets/fonts/cormorant-garamond-latin-ext-400-italic.woff2',
                'search/index.json')


PACK_WORKS = {'gita': lambda b: b['group'] == 'gita' and b['base'].startswith('/gita/')}


PACK_PART = 1_000_000  # bytes per pack file, at most about: a pause loses at most one


def write_packs(out: Path, books: list[dict]) -> dict:
    """Bundle each book's pages into a few pack files, so keeping a book is a
    handful of downloads instead of one per page, and a paused download loses
    at most one file (about 1 MB). A work with several versions (the Gītā and
    its explanations) also gets packs for all of them together.

    A pack file is one JSON header line, {"pack": 2, "pages": [[url, length],
    ...]}, followed by each page as its own gzip member of that length. The
    reader's device stores each page still compressed, exactly as it arrives,
    and unpacks a page only when it is opened; the pages are byte-identical to
    the published ones once unpacked (check.py verifies this)."""
    def rows(book):
        urls = [book['base']] + [f"{book['base']}{n}/" for n in range(1, book['total'] + 1)]
        return [(u, gzip.compress((out / u.lstrip('/') / 'index.html').read_bytes(), compresslevel=9, mtime=0)) for u in urls]

    def emit(name, bases, pages):
        parts, chunk, size = [], [], 0
        for row in pages:
            if chunk and size + len(row[1]) > PACK_PART:
                parts.append(chunk); chunk, size = [], 0
            chunk.append(row); size += len(row[1])
        if chunk:
            parts.append(chunk)
        files, first = [], 0
        for k, chunk in enumerate(parts, 1):
            head = json.dumps({'pack': 2, 'pages': [[u, len(z)] for u, z in chunk]}, ensure_ascii=False, separators=(',', ':'))
            data = head.encode('utf-8') + b'\n' + b''.join(z for _, z in chunk)
            rel = f"packs/{name}.{k}.{hashlib.sha256(data).hexdigest()[:12]}.pack"
            write(out, rel, data)
            files.append({'file': '/' + rel, 'first': first, 'count': len(chunk), 'bytes': len(data)})
            first += len(chunk)
        return {'parts': files, 'bases': bases, 'pages': len(pages), 'bytes': sum(f['bytes'] for f in files)}

    index = {'books': {}, 'works': {}}
    in_work = {b['base'] for b in books if any(member(b) for member in PACK_WORKS.values())}
    cache = {}
    for b in books:
        pages = rows(b)
        if b['base'] in in_work:
            cache[b['base']] = pages
        name = b['base'].strip('/').replace('/', '-')
        index['books'][b['base']] = emit(name, [b['base']], pages)
    for work, member in PACK_WORKS.items():
        members = [b['base'] for b in books if member(b)]
        if len(members) > 1:
            index['works'][work] = emit(f'{work}-all', members, [r for base in members for r in cache[base]])
    write(out, 'packs/index.json', json.dumps(index, ensure_ascii=False, separators=(',', ':')))
    return index


def render_offline(books: list[dict], core_bytes: int) -> str:
    """The one place for keeping things offline. Reading copies (pages and
    search) and original source files are separate choices with separate
    sizes. Only the Gītā has real chapters; other books are kept whole, since
    their reading pages are technical divisions, not chapters."""
    reading_total = core_bytes + sum(b['bytes'] for b in books)
    source_total = sum(f['bytes'] for b in books for f in b['sources'])
    groups = []
    for key, name, _ in HOME_GROUPS:
        rows = []
        for b in (x for x in books if x['group'] == key):
            tl = ' lang="sa-Latn"' if b['lang'] != 'en' else ''
            chapters = ''
            if b['chapter_bytes']:
                chips = ''.join(f'<button type="button" data-offline-chapter="{n}" aria-pressed="false" '
                                f'title="Chapter {n}, {human_size(size)}"><span class="visually-hidden">Chapter </span>{n}</button>'
                                for n, size in enumerate(b['chapter_bytes'], 1))
                chapters = f'<div class="offline-chapters" role="group" aria-label="Single chapters">{chips}</div>'
            rows.append(f'<li class="offline-item" data-offline-item data-base="{e(b["base"])}" data-total="{b["total"]}" data-bytes="{b["bytes"]}">'
                        f'<span class="offline-title"{tl}>{e(b["title"])}</span><small>{human_size(b["bytes"])}</small>'
                        f'<button type="button" data-offline-toggle aria-pressed="false">Keep</button>{chapters}</li>')
        if rows:
            groups.append(f'<details class="offline-group"{" open" if key == "gita" else ""}><summary class="smallcaps">{name} <span class="shelf-count">{len(rows)}</span></summary><ul class="offline-list" role="list">{"".join(rows)}</ul></details>')
    src_rows = []
    order = [key for key, _, _ in HOME_GROUPS]
    for b in sorted((x for x in books if x['sources']), key=lambda x: order.index(x['group'])):
        tl = ' lang="sa-Latn"' if b['lang'] != 'en' else ''
        files = ' '.join(f['url'] for f in b['sources'])
        size = sum(f['bytes'] for f in b['sources'])
        if len(b['sources']) == 1:
            links = f'<a href="{e(b["sources"][0]["url"])}" download>Download</a>'
        else:
            links = ' '.join(f'<a href="{e(f["url"])}" download>{e(f["label"])}</a>' for f in b['sources'])
        src_rows.append(f'<li class="offline-item" data-source-item data-urls="{e(files)}">'
                        f'<span class="offline-title"{tl}>{e(b["title"])}</span><small>{human_size(size)}</small>'
                        f'<span class="offline-files">{links}</span>'
                        f'<button type="button" data-source-toggle aria-pressed="false">Keep</button></li>')
    body = f'''<div class="page offline-page" data-offline-page>
<header class="cover"><h1>Offline</h1><p class="note">Keep texts on this device to read them with no connection. They stay in this browser; nothing is sent anywhere.</p></header>
<p class="note" data-offline-unsupported hidden>This browser cannot keep pages for offline reading. Private windows and some older browsers do not allow it.</p>
<section class="offline-section" data-offline-controls hidden aria-labelledby="offline-reading">
<h2 id="offline-reading">Read offline</h2>
<p class="offline-whole"><button type="button" class="begin" data-offline-all data-bytes="{reading_total}">Keep the whole library</button><span class="offline-size">About {human_size(reading_total)} to download and keep: every page of all {len(books)} texts and their search</span></p>
<p class="offline-whole" data-offline-pause-row hidden><button type="button" class="link-button" data-offline-cancel>Cancel the download</button></p>
<p class="offline-status" data-offline-status role="status" aria-live="polite"></p>
<p class="note offline-hint">You can pause at any time and resume later, even after closing the browser. Nothing already kept is downloaded again.</p>
<div class="options-row offline-auto"><span>Keep each book I open</span><button type="button" data-offline-auto aria-pressed="true">On</button></div>
<div class="options-row offline-auto"><span>Keep pages I read</span><button type="button" data-offline-read aria-pressed="true">On</button></div>
<p class="note offline-hint">With both off, nothing is kept unless you choose it here, on a book’s page or in its Aa menu. Turning “Keep pages I read” off also removes pages kept that way.</p>
<p class="offline-whole" data-offline-clear-row hidden><button type="button" class="link-button" data-offline-clear>Remove everything kept for reading</button></p>
</section>
<section class="offline-section" aria-labelledby="offline-app"><h2 id="offline-app">As an app</h2>
<p class="offline-whole" data-install-row hidden><button type="button" class="begin" data-install>Install Śāstrālaya</button></p>
<p class="note" data-install-note>Śāstrālaya can be installed like an app: it opens in its own window, without the browser around it, and works offline. Use your browser’s “Install app” or “Add to Home Screen”.</p>
<p class="note" data-install-browsers>Chrome, Edge, Samsung Internet and Opera offer an Install button. Firefox on Android: menu ⋮, then “Install” or “Add to Home screen”. Safari on iPhone and iPad: Share, then “Add to Home Screen”. Firefox on a computer cannot install sites as apps yet, but the library still works offline in a normal tab.</p></section>
<section class="offline-section" data-offline-controls hidden aria-labelledby="offline-books">
<h2 id="offline-books">Single books</h2>
{"".join(groups)}
<p class="note">The Gītā can also be kept one chapter at a time. Other texts are kept whole: their reading pages are technical divisions, not chapters.</p>
</section>
<details class="offline-section offline-fold" data-offline-controls hidden>
<summary><h2>Original source files</h2><span aria-hidden="true">⌄</span></summary>
<p class="note">Separate from the reading copies above: the exact source text of each book, byte for byte (for the vishvAsa translations, the exact lines taken from their files), for keeping or reuse under their <a href="/sources/">licences</a>. Keeping one here lets you open or download it offline.</p>
<p class="offline-whole"><button type="button" class="begin" data-source-all data-bytes="{source_total}">Keep all source files</button><span class="offline-size">{human_size(source_total)}</span></p>
<p class="offline-status" data-source-status role="status" aria-live="polite"></p>
<p class="offline-whole" data-source-clear-row hidden><button type="button" class="link-button" data-source-clear>Remove all source files</button></p>
<ul class="offline-list" role="list">{"".join(src_rows)}</ul>
</details>
<p class="note offline-storage" data-offline-storage></p>
<noscript><p class="note">Keeping texts offline needs JavaScript. Every source file can still be downloaded from its book page.</p></noscript>
</div>'''
    return document('Offline', 'Keep the Śāstrālaya library, single books or Gītā chapters, and the original source files, for reading without a connection.', body, '/offline/')


ASSET_FILES = (
    'style.css', 'app.js', 'favicon.svg', 'og-image.png', 'icon-192.png', 'icon-512.png', 'screen-phone.png', 'screen-wide.png',
    'fonts/tiro-devanagari-sanskrit-devanagari-400-normal.woff2', 'fonts/OFL-TiroDevanagariSanskrit.txt',
    'fonts/eb-garamond-latin-400-normal.woff2', 'fonts/eb-garamond-latin-ext-400-normal.woff2',
    'fonts/OFL-EBGaramond.txt',
    'fonts/cormorant-garamond-latin-400-normal.woff2', 'fonts/cormorant-garamond-latin-ext-400-normal.woff2',
    'fonts/cormorant-garamond-latin-400-italic.woff2', 'fonts/cormorant-garamond-latin-ext-400-italic.woff2',
    'fonts/OFL-CormorantGaramond.txt',
)


# IndexNow (Bing, Yandex, Seznam, Naver, Yep): the key is public by design;
# serving it at /<key>.txt proves the pings come from this site's owner.
INDEXNOW_KEY = '95343e06f771eaa6fa7a20f52ba7ee8f'
SITEMAP_LIMIT = 50_000  # URLs per sitemap file (sitemaps.org)

# Search engines and AI answer tools may read and cite every page. Crawlers
# that only gather AI training data are asked to stay out (Anubhab,
# 2026-12-06). __usage_ai-training is the shared training-only signal
# (draft-kelley-aipref-training-preference-signal) that Google, Microsoft,
# OpenAI and Anthropic said they will honour; the named bots cover the
# meantime. Google-Extended is blocked too (Anubhab chose this knowing it
# also stops Gemini apps from using the site in answers; Google Search and
# AI Overviews are unaffected).
AI_TRAINING_ONLY = ('__usage_ai-training', 'GPTBot', 'ClaudeBot', 'CCBot', 'Google-Extended', 'Applebot-Extended',
                    'Meta-ExternalAgent', 'Bytespider', 'cohere-training-data-crawler')


VERIFY_FILE = re.compile(r'google[0-9a-f]{16}\.html|BingSiteAuth\.xml')


def verification_files() -> list[Path]:
    folder = ROOT / 'src' / 'verify'
    found = sorted(f for f in folder.iterdir() if f.is_file() and f.name != 'README.md') if folder.is_dir() else []
    for f in found:
        if not VERIFY_FILE.fullmatch(f.name):
            raise ValueError(f'src/verify/{f.name}: only Google (google<16 hex>.html) or Bing (BingSiteAuth.xml) ownership files belong here')
    return found


def robots_txt(sitemap: str) -> str:
    training = ''.join(f'User-agent: {bot}\n' for bot in AI_TRAINING_ONLY)
    return ('# Śāstrālaya: search engines and AI assistants may read, index and cite\n'
            '# every page. Please do not use it to train AI models.\n\n'
            f'{training}Disallow: /\n\nUser-agent: *\nAllow: /\n\nSitemap: {SITE_ORIGIN}{sitemap}\n')


def sitemaps(paths: list[str]) -> dict[str, str]:
    """sitemap.xml, or an index of numbered sitemaps past 50,000 URLs. No
    <lastmod>: one build date on every page would be wrong, and search
    engines learn to ignore a site's dates once they are wrong."""
    if len(set(paths)) != len(paths):
        raise ValueError('Duplicate sitemap URL')
    urlset = lambda chunk: ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                            + ''.join(f'  <url><loc>{e(SITE_ORIGIN + p)}</loc></url>\n' for p in chunk) + '</urlset>\n')
    if len(paths) <= SITEMAP_LIMIT:
        return {'sitemap.xml': urlset(paths)}
    files = {f'sitemap-{n}.xml': urlset(paths[i:i + SITEMAP_LIMIT])
             for n, i in enumerate(range(0, len(paths), SITEMAP_LIMIT), 1)}
    files['sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                            + ''.join(f'  <sitemap><loc>{SITE_ORIGIN}/{name}</loc></sitemap>\n' for name in files) + '</sitemapindex>\n')
    return files


def llms_txt(books: list[dict]) -> str:
    """A plain map of the library for AI tools (llmstxt.org). Facts only:
    every rights statement stays on /sources/."""
    lines = ['# Śāstrālaya', '',
             '> A free, text-first library of Sanskrit scriptures (Devanāgarī and IAST) and attributed, '
             'historical English translations, readable offline. No ads, no tracking.', '',
             'Every text is reproduced from a named, pinned source edition; the source, edition and licence of each '
             f'are listed at {SITE_ORIGIN}/sources/. When quoting, cite the page URL and name the edition or translator '
             'shown on that page. Editions are never silently merged: a reading belongs to the edition it is shown in.', '',
             'The site may be read, indexed and cited by search engines and AI assistants. Please do not use it to train AI models.', '',
             '## Start here', '',
             f'- [Library]({SITE_ORIGIN}/): every work, grouped by shelf',
             f'- [Bhagavad Gītā]({SITE_ORIGIN}/gita/): 18 chapters, 701 verses, with Sanskrit commentaries and English',
             f'- [Sources & editions]({SITE_ORIGIN}/sources/): provenance and licence of every text',
             f'- [Search]({SITE_ORIGIN}/search/): search by book name, in the English translations, and in the Sanskrit (IAST, Devanāgarī or plain Latin letters)',
             f'- [About]({SITE_ORIGIN}/about/)', '',
             '## Works', '']
    for b in books:
        lang = 'English' if b['lang'] == 'en' else 'Sanskrit'
        lines.append(f"- [{b['title']}]({SITE_ORIGIN}{b['base']}): {lang}")
    lines += ['', '## Optional', '',
              f'- [Sitemap]({SITE_ORIGIN}/sitemap.xml): every page',
              f'- [Gītā verses as JSON]({SITE_ORIGIN}/downloads/gita-verses.json)',
              f'- Original source files: {SITE_ORIGIN}/downloads/<slug>.txt, linked from each work', '']
    return '\n'.join(lines)


def indexnow_hashes(out: Path, paths: list[str]) -> dict[str, str]:
    """What a search engine would index on each page: its title, description
    and main text. A new stylesheet or script version is not a change."""
    found = {}
    for p in paths:
        page = (out / p.lstrip('/') / 'index.html').read_text(encoding='utf-8')
        parts = [re.search(r'<title>.*?</title>', page, re.S), re.search(r'<meta name="description"[^>]*>', page),
                 re.search(r'<main id="main">.*</main>', page, re.S)]
        found[p] = hashlib.sha256('\n'.join(m.group(0) if m else '' for m in parts).encode('utf-8')).hexdigest()[:16]
    return found


def web_manifest() -> str:
    return json.dumps({
        'id': '/', 'name': 'Śāstrālaya', 'short_name': 'Śāstrālaya',
        'description': 'A free, text-first Sanskrit reading library that works offline.',
        'start_url': '/', 'scope': '/', 'display': 'standalone', 'display_override': ['standalone', 'minimal-ui'],
        'orientation': 'any', 'prefer_related_applications': False,
        'launch_handler': {'client_mode': ['navigate-existing', 'auto']},
        'categories': ['books', 'education'],
        'background_color': '#eee1c8', 'theme_color': '#eee1c8', 'lang': 'en',
        'icons': [
            {'src': '/assets/favicon.svg', 'sizes': 'any', 'type': 'image/svg+xml'},
            {'src': '/assets/icon-192.png', 'sizes': '192x192', 'type': 'image/png'},
            {'src': '/assets/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
            {'src': '/assets/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
        'screenshots': [
            {'src': '/assets/screen-phone.png', 'sizes': '780x1688', 'type': 'image/png', 'form_factor': 'narrow', 'label': 'A Gītā chapter with a commentary'},
            {'src': '/assets/screen-wide.png', 'sizes': '1280x800', 'type': 'image/png', 'form_factor': 'wide', 'label': 'The reading library'},
        ],
        'shortcuts': [
            {'name': 'Bhagavad Gītā', 'url': '/gita/'},
            {'name': 'Search', 'url': '/search/'},
            {'name': 'Offline', 'url': '/offline/'},
        ],
    }, ensure_ascii=False, indent=2) + '\n'


def service_worker(assets: Path) -> str:
    """Stamp the offline worker with a hash of every shipped asset."""
    digest = hashlib.sha256()
    for file in ASSET_FILES:
        digest.update((assets / file).read_bytes())
    template = (ROOT / 'src' / 'sw.js').read_text(encoding='utf-8')
    if '__CACHE_VERSION__' not in template:
        raise ValueError('Service worker template lacks its cache version marker')
    return template.replace('__CACHE_VERSION__', digest.hexdigest()[:16])


def build(source_dir: Path, out: Path, manifest: dict | None = None) -> dict:
    manifest = manifest or json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
    configure_works(manifest)
    g = manifest['sanskrit'][0]
    vbytes = (source_dir / 'gita-verses.json').read_bytes()
    cbytes = (source_dir / 'gita-chapters.json').read_bytes()
    validate_gita(vbytes, g['git_blob_sha1'], 'Gita verses')
    validate_gita(cbytes, g['chapter_blob_sha1'], 'Gita chapters')
    mbytes = (source_dir / 'gita-commentary.json').read_bytes()
    validate_gita(mbytes, g['commentary_blob_sha1'], 'Gita commentaries', MAX_COMMENTARY)
    verse_records = read_verse_records(vbytes, g)
    commentaries = read_commentaries(mbytes, vbytes, verse_records)
    chapters = chapter_metadata(cbytes)
    for n in range(1, 19):
        if chapters[n]['verses_count'] != g['verse_counts'][n - 1]:
            raise ValueError(f'Gita chapter {n}: chapter metadata count mismatch')
    english = {}
    english_source_names = []
    for book in manifest['english']:
        parts = []
        for name, _url, spec in english_files(book):
            data = (source_dir / name).read_bytes()
            if spec is None:
                validate_pg(data, book)
            else:
                validate_git_file(data, spec, name)
            parts.append(data)
            english_source_names.append(name)
        if by_verse(book):
            text, pages = gita_english_pages(book, [(spec['path'], data.decode('utf-8')) for spec, data in zip(book['files'], parts)], g['verse_counts'])
            english[book['slug']] = {'text': text, 'raw': text.encode('utf-8'), 'pages': pages}
            continue
        if book.get('segments') == 'blocks':
            # Only the named translator's blocks (and the Sanskrit they
            # explain) are taken, line for line; nothing else is published.
            text, pages = vishvasa.collect([(spec['path'], data.decode('utf-8')) for spec, data in zip(book['files'], parts)], book['extract'])
            english[book['slug']] = {'text': text, 'raw': text.encode('utf-8'), 'pages': pages}
            continue
        # Multi-file Git sources are joined in their pinned order, byte for byte.
        raw = b''.join(parts)
        english[book['slug']] = {'text': raw.decode('utf-8-sig'), 'raw': raw}
    gretil = {}
    layouts_file = ROOT / 'gretil-layouts.json'
    layouts = json.loads(layouts_file.read_text(encoding='utf-8')) if layouts_file.exists() else {}
    for item in manifest['gretil']:
        # How each e-text marks its verses and chapters, where the shared
        # rules in gretil.py are not enough (display only; text untouched).
        if item['slug'] in layouts and 'layout' not in item:
            item['layout'] = layouts[item['slug']]
        raw = (source_dir / f"gretil-{item['slug']}.txt").read_bytes()
        gretil[item['slug']] = {'raw':raw, 'text':validate_gretil(raw, item), 'pages':None}
        text = gretil[item['slug']]['text']
        gretil[item['slug']]['pages'] = gretil_chapters(text, layout=item.get('layout')) or segment_gretil(text)
    receipts = {'schema': 2, 'receipts': [
        {'file': name, 'sha256': hashlib.sha256((source_dir / name).read_bytes()).hexdigest(), 'bytes': (source_dir / name).stat().st_size}
        for name in ['gita-verses.json', 'gita-chapters.json', 'gita-commentary.json'] + english_source_names + [f"gretil-{b['slug']}.txt" for b in manifest['gretil']]
    ]}
    if out.exists() and any(out.iterdir()):
        raise ValueError(f'Output must be absent or empty (safe build): {out}')
    out.mkdir(parents=True, exist_ok=True)
    assets = ROOT / 'src' / 'assets'
    (out / 'assets').mkdir(exist_ok=True)
    for file in ASSET_FILES:
        (out / 'assets' / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(assets / file, out / 'assets' / file)
    write(out, 'manifest.webmanifest', web_manifest())
    write(out, 'sw.js', service_worker(assets))
    gita_english = GITA_ENGLISH
    write(out, 'gita/index.html', render_gita_index(chapters, verse_records, g, gita_english))
    grouped = defaultdict(list)
    for v in verse_records:
        grouped[v['chapter']].append(v)
    for n in range(1, 19):
        write(out, f'gita/{n}/index.html', render_gita_chapter(n, grouped[n], chapters, english=gita_english))
    explanation_records = []
    for key, _, name, work in GITA_COMMENTARIES:
        write(out, f'gita/{key}/index.html', render_gita_explanation_index(key, name, work, chapters, gita_english))
        for n in range(1, 19):
            write(out, f'gita/{key}/{n}/index.html', render_gita_chapter(n, grouped[n], chapters, explanation=(key, name, commentaries[key]), english=gita_english))
        explanation_records.append({'key': key, 'base': f'/gita/{key}/', 'pages': 18, 'verses': len(commentaries[key])})
    write(out, 'gita-explanations.json', json.dumps(explanation_records, ensure_ascii=False, indent=2) + '\n')
    # The Gītā's exact pinned source files, unchanged, like every other text.
    # Trimmed: the upstream records also carry copyrighted modern word meanings
    # and transliteration (Swami Mukundananda), which are not redistributed.
    write(out, 'downloads/gita-verses.json', gita_verse_download(vbytes))
    write(out, 'downloads/gita-chapters.json', cbytes)
    english_records=[]
    english_pages={book['slug']:english[book['slug']].get('pages') or english_segments(book, english[book['slug']]['text']) for book in manifest['english']}
    pg_sections=upanishad_sections(english['upanishads-paramananda']['text'],english_pages['upanishads-paramananda'])
    if set(pg_sections) != {'isa','katha','kena'}:
        raise ValueError('Paramananda source no longer exposes three verified Upaniṣad openings; refusing to mislink them')
    COMPANIONS.clear(); COMPANIONS.update(pg_sections)
    for book in manifest['english']:
        pages=english_pages[book['slug']]
        prefix=english_base(book).strip('/')
        verse_by_verse=by_verse(book)
        write(out, f"{prefix}/index.html", render_gita_english_index(book, chapters, gita_english) if verse_by_verse else render_english_index(book, pages, pg_sections))
        for i,page in enumerate(pages,1):
            write(out, f"{prefix}/{i}/index.html", render_gita_chapter(i, grouped[i], chapters, english=gita_english, translation=(book, page)) if verse_by_verse
                  else render_english_part(book,page,i,len(pages)))
        write(out, f"downloads/{book['slug']}.txt", english[book['slug']]['raw'])
        english_records.append({'slug':book['slug'],'base':english_base(book),'pages':len(pages),'lines':pages[-1]['last_line'],
            'sha256':hashlib.sha256(english[book['slug']]['raw']).hexdigest(),
            'segments':[{'number':i,'first_line':p['first_line'],'last_line':p['last_line']} for i,p in enumerate(pages,1)]})
    write(out,'english-build.json',json.dumps(english_records,ensure_ascii=False,indent=2)+'\n')
    kena=pg_sections.get('kena','')
    work_count = 1 + len([w for w in WORKS if w != 'gita']) + len(standalone_works()) + (1 if kena and 'kena' not in WORK_EN else 0)
    write(out, 'index.html', render_home(manifest, chapters, work_count, verse_records[0]['text'], kena))
    # Every original e-text is downloadable without any transformation.
    gretil_records=[]
    companion_sections=pg_sections
    for item in manifest['gretil']:
        data=gretil[item['slug']]
        pages=data['pages']
        write(out, f"downloads/{item['slug']}.txt", data['raw'])
        write(out, f"works/{item['slug']}/index.html",render_gretil_index(item,pages,companion_sections,gita_english))
        for i,page in enumerate(pages,1):
            write(out, f"works/{item['slug']}/{i}/index.html",render_gretil_part(item,page,i,len(pages)))
        gretil_records.append({'slug':item['slug'],'pages':len(pages),'lines':pages[-1]['last_line'],
             'sha256':hashlib.sha256(data['raw']).hexdigest(),
             'segments':[{'number':i,'first_line':p['first_line'],'last_line':p['last_line']} for i,p in enumerate(pages,1)]})
    write(out,'gretil-build.json',json.dumps(gretil_records,ensure_ascii=False,indent=2)+'\n')
    search_index,shards=search_shards(verse_records,manifest,gretil,english_pages)
    for entry in search_index:
        data=(json.dumps(shards[entry['id']],ensure_ascii=False,separators=(',',':'))+'\n').encode('utf-8')
        digest=hashlib.sha256(data).hexdigest()[:12]
        # Content-addressed file names let browsers and the offline cache keep
        # an index forever, and fetch a new one only when its text changes.
        entry['file']=f"/search/index/{entry['id']}.{digest}.json"
        rows=shards[entry['id']];entry['rows']=len(rows['rows'] if entry['kind']=='english' else rows);entry['bytes']=len(data)
        write(out,entry['file'].lstrip('/'),data)
    write(out,'search/index.json',json.dumps(search_index,ensure_ascii=False,separators=(',',':'))+'\n')
    write(out,'search/overview.json',search_overview(search_index,shards))
    write(out,'search/english.json',search_english(search_index,shards))
    write(out, '404.html', render_not_found())
    write(out, 'search/index.html', render_search())
    write(out, 'sources/index.html', render_sources(manifest, receipts))
    write(out, 'about/index.html', render_about())
    write(out, 'bookmarks/index.html', render_bookmarks())
    write(out, 'search/verses.json', json.dumps(verse_records, ensure_ascii=False, separators=(',', ':')) + '\n')
    write(out, 'source-receipts.json', json.dumps(receipts, ensure_ascii=False, indent=2) + '\n')
    # Offline page last, so every size it states is of the files just written.
    size_of = lambda rel: (out / rel.lstrip('/')).stat().st_size
    shard_of = {x['base']: x['file'] for x in search_index}
    offline_books = [{'title': 'Bhagavad Gītā', 'base': '/gita/', 'total': 18, 'group': 'gita', 'lang': 'sa',
                      'chapter_bytes': [size_of(f'/gita/{n}/index.html') for n in range(1, 19)],
                      'sources': [{'url': '/downloads/gita-verses.json', 'label': 'Verses', 'bytes': size_of('/downloads/gita-verses.json')},
                                  {'url': '/downloads/gita-chapters.json', 'label': 'Chapters', 'bytes': len(cbytes)}]}]
    for item in manifest['gretil']:
        offline_books.append({'title': item['title'] if is_primary(item) else version_label(item), 'base': f"/works/{item['slug']}/", 'total': len(gretil[item['slug']]['pages']),
                              'group': gretil_group(item), 'lang': 'sa', 'chapter_bytes': [],
                              'sources': [{'url': f"/downloads/{item['slug']}.txt", 'label': 'text file', 'bytes': len(gretil[item['slug']]['raw'])}]})
    for key, _, name, _ in GITA_COMMENTARIES:
        offline_books.append({'title': f'Bhagavad Gītā · {name}', 'base': f'/gita/{key}/', 'total': 18, 'group': 'gita', 'lang': 'sa',
                              'chapter_bytes': [], 'sources': []})
    for book in manifest['english']:
        is_gita = book.get('work_id') == 'gita'
        work = book.get('work_id')
        group = 'gita' if is_gita else (gretil_group(WORKS[work][0]) if work in WORKS else book.get('shelf') or (WORK_EN[work][0]['shelf'] if work in WORK_EN else 'upanishad'))
        title = f"Bhagavad Gītā · {book.get('version') or book['translator']}" if is_gita else (f"{work_title(work)} · {book['translator']}" if work in WORK_EN else book['title'])
        offline_books.append({'title': title, 'base': english_base(book), 'total': len(english_pages[book['slug']]),
                              'group': group, 'lang': 'en', 'chapter_bytes': [],
                              'sources': [{'url': f"/downloads/{book['slug']}.txt", 'label': 'text file', 'bytes': len(english[book['slug']]['raw'])}]})
    # Sizes on the Offline page are what a book costs to keep: its pack files
    # (pages stay compressed on the device) and its search index, compressed.
    packs = write_packs(out, offline_books)
    gz_size = lambda rel: len(gzip.compress((out / rel.lstrip('/')).read_bytes(), compresslevel=6, mtime=0))
    for b in offline_books:
        b['bytes'] = packs['books'][b['base']]['bytes'] + (gz_size(shard_of[b['base']]) if b['base'] in shard_of else 0)
        b['chapter_bytes'] = [len(gzip.compress((out / f"gita/{n}/index.html").read_bytes(), mtime=0)) for n in range(1, len(b['chapter_bytes']) + 1)] if b['chapter_bytes'] else []
    write(out, 'offline/index.html', '')  # placeholder so the core size counts this page
    core = sum(size_of(rel) for rel in OFFLINE_CORE) + gz_size('search/overview.json') + gz_size('search/english.json')
    write(out, 'offline/index.html', render_offline(offline_books, core))
    paths = ['/','/gita/','/search/','/sources/','/offline/','/about/'] + [f'/gita/{n}/' for n in range(1,19)] + [f"/gita/{k}/" for k, *_ in GITA_COMMENTARIES] + [f"/gita/{k}/{n}/" for k, *_ in GITA_COMMENTARIES for n in range(1,19)] + [english_base(b) for b in manifest['english']] + [f"{english_base(b)}{n}/" for b in manifest['english'] for n in range(1,len(english_pages[b['slug']])+1)] + [f"/works/{b['slug']}/" for b in manifest['gretil']] + [f"/works/{b['slug']}/{n}/" for b in manifest['gretil'] for n in range(1,len(gretil[b['slug']]['pages'])+1)]
    for name, body in sitemaps(paths).items():
        write(out, name, body)
    write(out, 'robots.txt', robots_txt('/sitemap.xml'))
    sa_titles = {f"/works/{item['slug']}/": item['title'] for item in manifest['gretil']}
    write(out, 'llms.txt', llms_txt([b | {'title': sa_titles.get(b['base'], b['title'])} for b in offline_books]))
    write(out, f'{INDEXNOW_KEY}.txt', INDEXNOW_KEY)
    # Not published: the deploy job compares these with the last deploy's and
    # tells IndexNow only about pages whose text changed.
    (out.parent / f'{out.name}-indexnow.json').write_text(json.dumps(indexnow_hashes(out, paths), separators=(',', ':')), encoding='utf-8')
    # Search Console / Bing Webmaster ownership files, copied to the root as is.
    for file in verification_files():
        write(out, file.name, file.read_bytes())
    write(out, '.nojekyll', '')
    return {'books': 1 + len(manifest['english']) + len(manifest['gretil']), 'gita_explanations': len(GITA_COMMENTARIES), 'sanskrit_verses': len(verse_records), 'gretil_books':len(manifest['gretil']), 'gretil_lines':sum(x['lines'] for x in gretil_records),'english_reading_pages':sum(len(v) for v in english_pages.values()), 'chapters': 18, 'html_pages': len(paths), 'size_bytes': sum(p.stat().st_size for p in out.rglob('*') if p.is_file())}


def main() -> None:
    arg = argparse.ArgumentParser()
    arg.add_argument('--source-dir', type=Path, default=ROOT / '_sources')
    arg.add_argument('--out', type=Path, default=ROOT / '_site')
    options=arg.parse_args()
    print('BUILD_OK', json.dumps(build(options.source_dir, options.out), ensure_ascii=False))


if __name__ == '__main__':
    main()
