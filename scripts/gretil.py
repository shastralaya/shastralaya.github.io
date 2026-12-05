"""Pinned GRETIL-derived Sanskrit e-texts, preserved without textual corrections.

Text units are original lines; navigation segments are explicitly not scripture
chapters. The license applies to the adapted digital presentation, not to every
independent edition of the ancient work.
"""
from __future__ import annotations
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
REF = re.compile(r'(?<![\w])([A-Z][^\W\d_]*(?:_[^\W\d_]+)*)_((?:\d+|[A-Z][a-z]+)(?:[.,](?:\d+|[A-Z][a-z]+))*)')
LEAD = re.compile(r'^\s*(\d+(?:\.\d+){1,3})[a-z]?\s*/')
END_NUMBER = re.compile(r'(?:\|\||//|॥|\|)\s*(\d+)\s*(?:\|\||//|॥|\|)\s*$')
COLOPHON = re.compile(r'\biti\b.{0,200}?(?:(?:a|\'|’)dhy[āa]y|sarga|pa[ṭt]al|prakara[ṇn]|parva|k[āa][ṇn][ḍd]|kha[ṇn][ḍd]|ull[āa]s|prap[āa][ṭt]hak|skandh|paricched|[āa]hnik|ucchv[āa]s|vimar[śs]|a[ṃm][śs]a)', re.I)
CHAPTER_CHARS = 40_000


def _clean(n: str) -> str:
    return str(int(n)) if n.isdigit() else n


def _references(lines: list[str]) -> tuple[dict[int, tuple[tuple[str, ...], str]], int] | None:
    """{line index: (chapter key, verse number)} for the text's main reference
    series, and its depth; None when the text has no usable series."""
    found: dict[int, list[tuple[str, tuple[str, ...]]]] = {}
    count: dict[str, int] = {}
    for i, line in enumerate(lines):
        # A reference that opens its line ('BhP_01.02.001/0 vyāsa uvāca')
        # names who speaks the verse that follows; it ends nothing.
        hits = [(m.group(1), m.group(2)) for m in REF.finditer(line) if line[:m.start()].strip()]
        if hits:
            found[i] = [(p, tuple(_clean(x) for x in re.split(r'[.,]', n))) for p, n in hits]
            for p, _ in hits:
                count[p] = count.get(p, 0) + 1
    filled = sum(1 for l in lines if l.strip())
    if not count:
        return None
    prefix = max(count, key=count.get)
    if count[prefix] < 5 or count[prefix] < filled * 0.08:
        return None
    depths: dict[int, int] = {}
    for hits in found.values():
        for p, parts in hits:
            if p == prefix:
                depths[len(parts)] = depths.get(len(parts), 0) + 1
    depth = max(depths, key=depths.get)
    refs = {}
    for i, hits in found.items():
        mine = [parts for p, parts in hits if p == prefix and len(parts) == depth]
        if mine:
            parts = mine[-1]
            refs[i] = (parts[:-1], parts[-1])
    return refs, depth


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


def _numbers(lines: list[str]) -> dict[int, tuple[tuple[str, ...], str]] | None:
    """Verses ended by a bare number ('… // 12 //'), when the text has many."""
    refs = {i: ((), m.group(1)) for i, line in enumerate(lines) if (m := END_NUMBER.search(line))}
    filled = sum(1 for l in lines if l.strip())
    return refs if len(refs) >= 5 and len(refs) >= filled * 0.08 else None


NAMES = {'Mang': 'Maṅgala'}


def _title(key: tuple[str, ...], depth: int) -> str:
    if not key:
        return ''
    key = tuple(NAMES.get(k, k) for k in key)
    if len(key) == 1:
        return f'Chapter {key[0]}'
    return f'Book {key[0]} · Chapter {".".join(key[1:])}'


def chapters(text: str, cap: int = CHAPTER_CHARS) -> list[dict] | None:
    """Pages by chapter, each verse's first line and number in 'verses'
    ({line number: verse number}); None when the text shows no chapters or
    verse numbers to follow (it then keeps plain reading pages)."""
    lines = text.splitlines(keepends=True)
    found = _references(lines)
    depth = 0
    verses = []
    lead = None if found else _leading(lines)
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
    # Chapter starts (line index): where the chapter key changes. Lines between
    # two chapters go with the earlier one up to its last colophon line.
    starts = [0]
    keys = [verses[0]['key']]
    for a, b in zip(verses, verses[1:]):
        if b['key'] != a['key']:
            gap = [c for c in colophons if a['end'] < c < b['end']]
            cut = gap[-1] + 1 if gap else b['start']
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
    verse_at = {v['start']: v for v in verses}
    end_at = {v['end']: v for v in verses}
    for key, s, e in groups:
        # Split a long chapter between verses.
        parts, first, size = [], s, 0
        for i in range(s, e):
            if size >= cap and i in verse_at and i > first:
                parts.append((first, i)); first, size = i, 0
            size += len(lines[i])
        parts.append((first, e))
        for k, (a, b) in enumerate(parts, 1):
            title = _title(key, depth)
            if len(parts) > 1:
                title = f'{title} · part {k} of {len(parts)}' if title else f'Part {k} of {len(parts)}'
            nums = {}
            for i in range(a, b):
                if i in end_at:
                    v = end_at[i]
                    nums[max(v.get('first', v['start']), a) + 1] = v['no']
            pages.append({'first_line': a + 1, 'last_line': b, 'lines': [(n + 1, lines[n]) for n in range(a, b)],
                          'title': title, 'verses': nums, 'verse_ends': {v['end'] + 1 for v in verses if a <= v['end'] < b}})
    if not pages or ''.join(l for p in pages for _, l in p['lines']) != text:
        raise AssertionError('Chapter reconstruction failed')
    if not any(p['title'] for p in pages) and len(pages) > 1:
        # Verse numbers but no chapters: plain pages split between verses.
        for k, p in enumerate(pages, 1):
            p['title'] = ''
    return pages
