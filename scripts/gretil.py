"""Pinned GRETIL-derived Sanskrit e-texts, preserved without textual corrections.

Text units are original lines; navigation segments are explicitly not scripture
chapters. The license applies to the adapted digital presentation, not to every
independent edition of the ancient work.
"""
from __future__ import annotations
import difflib
import hashlib
import re

MAX_PART_CHARS = 8_500
MAX_LINE_CHARS = 12_000


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


def validate_text(raw: bytes, item: dict) -> str:
    if len(raw) != item['expected_bytes']:
        raise ValueError(f"{item['slug']}: upstream byte length differs from pinned file")
    if git_blob_sha1(raw) != item['git_blob_sha1']:
        raise ValueError(f"{item['slug']}: pinned Git blob mismatch")
    text = raw.decode('utf-8')
    if not text.strip() or '\x00' in text or '\ufffd' in text:
        raise ValueError(f"{item['slug']}: empty, damaged or binary source")
    if len(text.splitlines()) < 8:
        raise ValueError(f"{item['slug']}: unexpectedly short transcription")
    if any(len(line) > MAX_LINE_CHARS for line in text.splitlines()):
        raise ValueError(f"{item['slug']}: source contains a pathologically long line")
    if not re.search(r'[āīūṛṝḷṅñṭḍṇśṣṃḥ]', text, flags=re.I):
        raise ValueError(f"{item['slug']}: expected IAST Sanskrit not detected")
    return text


def segment(text: str, cap: int = MAX_PART_CHARS) -> list[dict]:
    """Page boundaries never change, reorder, or drop one source codepoint."""
    if cap < 512:
        raise ValueError('Page size must be at least 512 characters')
    lines = text.splitlines(keepends=True)
    if ''.join(lines) != text:
        raise AssertionError('Source lost in line splitting')
    pages = []
    current = []
    size = 0
    first = 1
    for no, line in enumerate(lines, start=1):
        if current and size + len(line) > cap:
            pages.append({'first_line':first, 'last_line':no-1, 'lines':current})
            first = no
            current = []
            size = 0
        current.append((no,line))
        size += len(line)
    if current:
        pages.append({'first_line':first, 'last_line':len(lines), 'lines':current})
    if not pages or ''.join(line for page in pages for _,line in page['lines']) != text:
        raise AssertionError('Segment reconstruction failed')
    return pages


# --- Chapters and verses -------------------------------------------------
# GRETIL marks most verses with a reference such as 'BhP_01.01.001' (book,
# chapter, verse) at the verse's end, and ends many chapters with a colophon
# ('iti … adhyāyaḥ'). Where a text has them, its pages follow its own
# chapters and each verse is shown under its number. The text itself is never
# touched: pages still hold whole source lines, in order.
REF = re.compile(r'(?<![\w])([A-ZĀĪŪṚṢŚṆṬḌ][^\W\d_]*(?:_[^\W\d_]+)*)_((?:\d+|[A-Z][a-z]+)(?:[.,](?:\d+|[A-Z][a-z]+))*)')
LEAD = re.compile(r'^\s*(\d+(?:\.\d+){1,3})[a-z]?\s*/')
END_NUMBER = re.compile(r'(?:\|\||//|॥|\|)\s*(\d+)\s*(?:\|\||//|॥|\|)\s*$')
COLOPHON = re.compile(r'\biti\b.{0,200}?(?:(?:a|\'|’)dhy[āa]y|sarga|vall[īi]|lahar|vil[āa]s|adhik[āa]r|ma[ṇn][ḍd]al|anuv[āa]k|pa[ṭt]al|prakara[ṇn]|parva|k[āa][ṇn][ḍd]|kha[ṇn][ḍd]|ull[āa]s|prap[āa][ṭt]hak|skandh|paricched|[āa]hnik|ucchv[āa]s|vimar[śs]|a[ṃm][śs]a)', re.I)
CHAPTER_CHARS = 40_000


def _clean(n: str) -> str:
    return str(int(n)) if n.isdigit() else n


def _references(lines: list[str]) -> tuple[dict[int, tuple[tuple[str, ...], str]], int, bool] | None:
    """{line index: (chapter key, verse number)} for the text's main reference
    series, its depth, and whether the references open their lines (then
    each verse starts at its reference); None when the text has no usable
    series."""
    ends: dict[int, list[tuple[str, tuple[str, ...]]]] = {}
    opens: dict[int, list[tuple[str, tuple[str, ...]]]] = {}
    count: dict[str, int] = {}
    opening: dict[str, int] = {}
    for i, line in enumerate(lines):
        for m in REF.finditer(line):
            p, n = m.group(1), m.group(2)
            parts = tuple(_clean(x) for x in re.split(r'[.,]', n))
            count[p] = count.get(p, 0) + 1
            if line[:m.start()].strip(' \t([{<*'):
                ends.setdefault(i, []).append((p, parts))
            else:
                opening[p] = opening.get(p, 0) + 1
                opens.setdefault(i, []).append((p, parts))
    filled = sum(1 for l in lines if l.strip())
    if not count:
        return None
    prefix = max(count, key=count.get)
    if count[prefix] < 5 or count[prefix] < filled * 0.08:
        return None
    # Mostly at the start of lines ('(GBr_1,1.1a) oṃ brahma …'): each verse
    # opens with its reference. Otherwise a reference that opens its line
    # ('BhP_01.02.001/0 vyāsa uvāca') names who speaks; it ends nothing.
    lead = opening.get(prefix, 0) > count[prefix] * 0.6
    found = opens if lead else ends
    depths: dict[int, int] = {}
    for hits in found.values():
        for p, parts in hits:
            if p == prefix:
                depths[len(parts)] = depths.get(len(parts), 0) + 1
    if not depths:
        return None
    depth = max(depths, key=depths.get)
    refs = {}
    for i, hits in found.items():
        mine = [parts for p, parts in hits if p == prefix and len(parts) == depth]
        if mine:
            parts = mine[-1]
            refs[i] = (parts[:-1], parts[-1])
    return refs, depth, lead


def _leading(lines: list[str]) -> tuple[dict[int, tuple[tuple[str, ...], str]], int] | None:
    """Verses that open with their number ('1.2.3/. …'): {line index of the
    verse's first line: (chapter key, verse)}."""
    refs = {}
    for i, line in enumerate(lines):
        m = LEAD.match(line)
        if m:
            parts = tuple(_clean(x) for x in m.group(1).split('.'))
            refs[i] = (parts[:-1], parts[-1])
    filled = sum(1 for l in lines if l.strip())
    if len(refs) < 5 or len(refs) < filled * 0.2:
        return None
    return refs, max(len(k) + 1 for k, _ in refs.values())


def _custom(lines: list[str], layout: dict) -> tuple[dict[int, tuple[tuple[str, ...], str]], int] | None:
    """A text's own reference style, named in sources.json ('layout.ref', a
    regex whose group 'n' is the number, split at '.' or ','). Chapter keys
    take the first parts; 'skip' drops leading parts that are not chapters."""
    pattern = re.compile(layout['ref'])
    skip = layout.get('skip', 0)
    refs = {}
    for i, line in enumerate(lines):
        hits = list(pattern.finditer(line))
        if hits:
            groups = hits[-1].groupdict()
            number = next(g for name, g in groups.items() if name[0] == 'n' and g)
            if groups.get('c'):
                number = groups['c'] + '.' + number
            parts = tuple(_clean(x) for x in re.split(r'[^0-9A-Za-z\-]+', number.strip()) if x)[skip:]
            if parts:
                refs[i] = (parts[:-1], parts[-1])
    if len(refs) < 3:
        return None
    return refs, max(len(k) + 1 for k, _ in refs.values()), layout.get('at', 'end') == 'start'


def _numbers(lines: list[str]) -> dict[int, tuple[tuple[str, ...], str]] | None:
    """Verses ended by a bare number ('… // 12 //'), when the text has many."""
    refs = {i: ((), m.group(1)) for i, line in enumerate(lines) if (m := END_NUMBER.search(line))}
    filled = sum(1 for l in lines if l.strip())
    return refs if len(refs) >= 5 and len(refs) >= filled * 0.08 else None


NAMES = {'Mang': 'Maṅgala'}
ROMAN = re.compile(r'[IVXL]+')


def _title(key: tuple[str, ...], depth: int, levels: list[str] | None = None, names: dict | None = None) -> str:
    if not key:
        return ''
    if all(k == '0' for k in key):
        return 'Opening'
    key = tuple((names or {}).get(k, NAMES.get(k, k)) for k in key)
    if not levels:
        levels = ['Chapter'] if len(key) == 1 else ['Book', 'Chapter']
        if len(key) > 2:
            key = (key[0], '.'.join(key[1:]))
    words = list(levels)[:len(key)] if len(levels) >= len(key) else [''] * (len(key) - len(levels)) + list(levels)
    # A named part ('Maṅgala') needs no level word before it.
    return ' · '.join((f'{n} {k}' if k[:1].isdigit() or ROMAN.fullmatch(k) else k).strip() for n, k in zip(words, key))


def _letters(line: str) -> str:
    """A line's letters only, for spotting a verse the e-text gives twice."""
    line = REF.sub('', line)
    return re.sub(r'[^a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥṁ]', '', line.casefold())


def _same(a: list[str], b: list[str]) -> bool:
    x, y = _letters(''.join(a)), _letters(''.join(b))
    if len(x) < 12 or len(y) < 12 or abs(len(x) - len(y)) > max(len(x), len(y)) * 0.25:
        return False
    if x == y:
        return True
    if len(x) > 1500:
        return False
    tx = {x[i:i + 3] for i in range(len(x) - 2)}
    ty = {y[i:i + 3] for i in range(len(y) - 2)}
    if len(tx & ty) < 0.6 * min(len(tx), len(ty)):
        return False
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() >= 0.8


def _merge(verses: list[dict]) -> list[dict]:
    """Lines that carry the same reference (each half-verse, sentence or
    commentary paragraph tagged with its verse) make one verse."""
    out: list[dict] = []
    for v in verses:
        if out and out[-1]['key'] == v['key'] and out[-1]['no'] == v['no']:
            out[-1]['end'] = v['end']
        else:
            out.append(dict(v))
    return out


def _doubles(lines: list[str], verses: list[dict]) -> None:
    """Some e-texts give each verse twice: as printed, then again split into
    words, and only the first copy carries the reference. The copy belongs to
    its own verse, not to the next one; it is marked 'alt' (shown folded)."""
    def filled(a: int, b: int) -> list[int]:
        return [i for i in range(a, b + 1) if lines[i].strip()]
    for k, v in enumerate(verses):
        mine = filled(v['start'], v['end'])
        if len(mine) >= 2 and len(mine) % 2 == 0:
            half = len(mine) // 2
            if _same([lines[i] for i in mine[:half]], [lines[i] for i in mine[half:]]):
                v['alt'] = (mine[half], v['end'])
                continue
        if k + 1 < len(verses) and 'first' not in v and mine:
            # The next verse opens with a copy of this one's last lines (all
            # of them, or the last half when this verse still holds a copy of
            # the one before).
            w = verses[k + 1]
            theirs = filled(w['start'], w['end'])
            for n in range(min(len(mine), len(theirs) - 1, 12), (len(mine) + 1) // 2 - 1, -1):
                if n and _same([lines[i] for i in mine[-n:]], [lines[i] for i in theirs[:n]]):
                    cut = theirs[n - 1]
                    v['alt'] = (theirs[0], cut)
                    v['end'] = cut
                    w['start'] = cut + 1
                    while w['start'] < w['end'] and not lines[w['start']].strip():
                        w['start'] += 1
                    w.pop('head', None)
                    break


def _commentary(lines: list[str], verses: list[dict], n: int) -> None:
    """A commentary gives the verse ('lines' lines, then its reference), then
    explains it: the explanation belongs to that verse, not the next one."""
    for k, v in enumerate(verses):
        filled = [i for i in range(v['start'], v['end'] + 1) if lines[i].strip()]
        if len(filled) > n:
            cut = filled[-n]
            if k:
                verses[k - 1]['end'] = cut - 1
            else:
                v['head'] = v['start']
            v['start'] = cut


STEMS = (r'(?:sarga|dhy[āa]y|vall[īi]|lahar|paricched|prakara[ṇn]|vil[āa]s|kh[aā][ṇn][ḍd]|k[āa][ṇn][ḍd]'
         r'|ma[ṇn][ḍd]al|pa[ṭt]al|stotram|unme[ṣs]|prap[āa][ṭt]hak|anuv[āa]k|[āa]hnik|ull[āa]s|skandh|vibh[āa]g'
         r'|[aā]dhik[āa]r|pani[ṣs]a[tdt]|[uo]pade[śs]|ni[ḥh][sṣ]yand|bh[āa]ga[ḥh])')
LOOSE = re.compile(
    r'^\s*(?:'
    r'[\[(<{]?\s*(?:p\.\s*)?[\d.,:\s\-]+\s*[\])>}]?'                # '(1)', '[1.1]', '[p. 2-]'
    r'|\([^()|/।॥]{1,60}\)'                                       # '(vākyoddhāraḥ)'
    r'|(?:\|\||॥)\s*[^|॥/]{1,40}\s*(?:\|\||॥)'                         # '|| śrīḥ ||'
    r'|\[[^\[\]|/]{1,60}\]'                                       # '[paribhāṣā]'
    r'|<[^<>]{1,120}>|\{[^{}]{1,120}\}'                            # editors' topic tags
    r'|[=\-_*~#]{3,}'                                             # '======'
    r'|[A-ZĀĪŪṚṢŚṆṬḌ][^/|।॥]{0,70}'                               # 'Kāṇḍa 1', 'Garbhopaniṣat'
    r'|[^/|।॥]{0,60}' + STEMS + r'[^/|।॥\s]*'                      # 'prathamo 'dhyāyaḥ'
    r'|(?:\S+\s+){0,2}\S*' + STEMS + r'[^/|।॥\s]*[ḥh]\s*(?:/{1,2}|\|{1,2}|[।॥])'  # 'prathamaḥ paricchedaḥ /'
    r')\s*$')
TAG = re.compile(r'^\s*(?:<[^<>]{1,120}>|\{[^{}]{1,120}\})\s*$')
ITI = re.compile(r'^\s*(?://\s*|:\w\s+)?iti\b')
CLOSE = re.compile(r'[|/।॥]\s*$')
START = re.compile(r'^START\s+(?:\S*?[ _])?(?P<n>\d+(?:[.,]\d+)*(?:-\d+)?)')
HEADERISH = re.compile(r'^[^|।॥]{0,90}$')


END_WORD = re.compile(STEMS + r'\S*\s*$')


def _colophon_end(lines: list[str], k: int, limit: int) -> int | None:
    """The last line of a colophon starting at k: the first within five lines
    that ends in a danda or in the chapter word ('… prathamo 'dhyāyaḥ')."""
    return next((j for j in range(k, min(k + 5, limit)) if CLOSE.search(lines[j]) or END_WORD.search(lines[j])), None)


def _is_loose(line: str, extra: tuple = ()) -> bool:
    return bool(LOOSE.match(line) or (COLOPHON.search(line) and len(line) < 200) or any(rx.search(line) for rx in extra))


def _loose(lines: list[str], verses: list[dict], extra: tuple = ()) -> None:
    """Headings, titles and colophons are not part of a verse: they stand
    before it ('head' keeps where the verse's lines began, for chapters).
    The verse starts after the last heading-like line in the short, danda-free
    lines that open it."""
    for v in verses:
        last = v.get('first', v['end'])
        head = v['start']
        cut = head
        i = head
        text_seen = False
        # A chapter colophon further in: lines before it close the previous
        # chapter ('… // iti … adhyāyaḥ ||'), the scan goes on after it.
        for k in range(last - 1, head, -1):
            if ITI.match(lines[k]):
                j = _colophon_end(lines, k, last)
                if j is not None and COLOPHON.search(' '.join(lines[k:j + 1])):
                    i = k
                    break
        while i <= last:
            if ITI.match(lines[i]):
                # A colophon ('iti … laharī prathamā |'), over a few lines.
                j = _colophon_end(lines, i, last + 1)
                if j is None:
                    break
                cut = i = j + 1
                v['cut'] = cut
                continue
            if i == last:
                break
            if lines[i].strip() and _is_loose(lines[i], extra):
                # An editor's topic tag after the verse has begun stays in it.
                if not (TAG.match(lines[i]) and text_seen):
                    cut = i + 1
            elif lines[i].strip():
                if not (HEADERISH.match(lines[i].rstrip('\n')) and '//' not in lines[i]):
                    break
                text_seen = True
            i += 1
        if cut > last:
            v['drop'] = True
            continue
        while cut < last and not lines[cut].strip():
            cut += 1
        if cut != head and 'first' not in v:
            v['head'], v['start'] = head, cut
        # Lines after the verse's own (numbered-first texts): colophons, the
        # next chapter's heading.
        if 'first' in v:
            j = v['end']
            while j > v['first'] and (not lines[j].strip() or _is_loose(lines[j], extra)):
                j -= 1
            v['end'] = j
        if 'alt' in v and v['alt'][1] > v['end']:
            del v['alt']


def chapters(text: str, cap: int = CHAPTER_CHARS, layout: dict | None = None) -> list[dict] | None:
    """Pages by chapter, each verse's first line and number in 'verses'
    ({line number: verse number}); None when the text shows no chapters or
    verse numbers to follow (it then keeps plain reading pages). 'layout'
    is the text's own settings from sources.json, when it needs any."""
    layout = layout or {}
    if layout.get('plain'):
        return None
    lines = text.splitlines(keepends=True)
    depth = 0
    verses = []
    found = lead = None
    if not layout.get('ref') and sum(1 for l in lines[:4000] if START.match(l)) >= 3:
        # 'START ChUp 1,1.2': the e-text opens each passage (text and its
        # commentary) with a marker line.
        layout = dict(layout, ref=START.pattern, at='start')
    series = _custom(lines, layout) if layout.get('ref') else _references(lines)
    if series:
        refs, depth, opens = series
        if opens:
            lead = (refs, depth)
        else:
            found = (refs, depth)
    elif not layout.get('ref'):
        lead = _leading(lines)
    if lead:
        # Numbers open each verse: a verse runs to the next number.
        found = lead
        refs, depth = lead
        heads = sorted(refs)
        for k, i in enumerate(heads):
            last = (heads[k + 1] if k + 1 < len(heads) else len(lines)) - 1
            verses.append({'start': 0 if k == 0 else i, 'end': last, 'key': refs[i][0], 'no': refs[i][1], 'first': i})
    else:
        if found:
            refs, depth = found
        else:
            refs = _numbers(lines)
            if not refs:
                return None
        # Verses: from the line after the previous verse's end to this end line.
        start = 0
        for i in sorted(refs):
            verses.append({'start': start, 'end': i, 'key': refs[i][0], 'no': refs[i][1]})
            start = i + 1
    verses = _merge(verses)
    if layout.get('lines') and not lead:
        _commentary(lines, verses, layout['lines'])
    _loose(lines, verses, tuple(re.compile(x) for x in layout.get('loose', [])))
    if not layout.get('no_doubles'):
        _doubles(lines, verses)
    splits = set()
    if not layout.get('no_doubles'):
        for v in verses:
            if 'alt' in v:
                continue
            prev = None
            for i in range(v['start'], v['end'] + 1):
                if not lines[i].strip():
                    continue
                if prev is not None and prev not in splits and len(lines[i]) > 40 and _same([lines[prev]], [lines[i]]):
                    splits.add(i + 1)
                prev = i
    verses = [v for v in verses if not v.get('drop')] or verses
    colophons = [i for i, l in enumerate(lines) if COLOPHON.search(l)]
    if not found:
        # Bare verse numbers: chapters only where the text closes them.
        if len(colophons) < 2:
            key = ()
            for v in verses:
                v['key'] = key
        else:
            n, at = 1, 0
            for v in verses:
                while at < len(colophons) and colophons[at] < v['start']:
                    at += 1; n += 1
                v['key'] = (str(n),)
    if layout.get('chapter_depth') is not None:
        d = layout['chapter_depth']
        for v in verses:
            full = v['key'] + (v['no'],)
            v['key'], v['no'] = full[:d], '.'.join(full[d:])
    for v in verses:
        v['no'] = NAMES.get(v['no'], v['no'])
    # Chapter starts (line index): where the chapter key changes. Lines between
    # two chapters go with the earlier one up to its last colophon line.
    starts = [0]
    keys = [verses[0]['key']]
    for a, b in zip(verses, verses[1:]):
        if b['key'] != a['key']:
            gap = [c for c in colophons if a['end'] < c < b['end']]
            cut = b['cut'] if 'cut' in b else gap[-1] + 1 if gap else b.get('head', b['start'])
            cut = max(cut, a['end'] + 1)
            starts.append(cut)
            keys.append(b['key'])
    groups = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(lines)
        groups.append((keys[k], s, e))
    if len(groups) == 1 and not groups[0][0] and found is None and len(verses) < 5:
        return None
    pages = []
    verse_at = {v.get('head', v['start']): v for v in verses}
    end_at = {v['end']: v for v in verses}
    alts = {i + 1 for v in verses if 'alt' in v for i in range(v['alt'][0], v['alt'][1] + 1)}
    levels = layout.get('levels')
    for key, s, e in groups:
        # Split a long chapter between verses.
        parts, first, size = [], s, 0
        for i in range(s, e):
            if size >= cap and i in verse_at and i > first:
                parts.append((first, i)); first, size = i, 0
            size += len(lines[i])
        parts.append((first, e))
        for k, (a, b) in enumerate(parts, 1):
            title = _title(key, depth, levels, layout.get('names'))
            if len(parts) > 1:
                title = f'{title} · part {k} of {len(parts)}' if title else f'Part {k} of {len(parts)}'
            nums = {}
            for i in range(a, b):
                if i in end_at:
                    v = end_at[i]
                    nums[max(v.get('first', v['start']), a) + 1] = v['no']
            pages.append({'first_line': a + 1, 'last_line': b, 'lines': [(n + 1, lines[n]) for n in range(a, b)],
                          'title': title, 'verses': nums, 'verse_ends': {v['end'] + 1 for v in verses if a <= v['end'] < b},
                          'alts': {n for n in alts if a < n <= b}, 'splits': {n for n in splits if a < n <= b}})
    if not pages or ''.join(l for p in pages for _, l in p['lines']) != text:
        raise AssertionError('Chapter reconstruction failed')
    if not any(p['title'] for p in pages) and len(pages) > 1:
        # Verse numbers but no chapters: plain pages split between verses.
        for k, p in enumerate(pages, 1):
            p['title'] = ''
    return pages
