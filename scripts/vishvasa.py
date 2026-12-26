"""Read one translator's English (and the Sanskrit it explains) out of pinned
vishvAsa Markdown files.

The vishvAsa files gather many commentaries and translations of one verse
into <details> blocks. Some are public domain, some are modern copyrighted
translations, and some are machine (AI) translations. Only the blocks a
manifest entry names are taken; everything else is left out, not hidden, so
it is neither shown nor redistributed.

Taking is line-based and exact: every published line is a complete,
unchanged line of one pinned file, in the files' order. The joined result is
the entry's downloadable source text, and its pages replay it byte for byte.
"""
from __future__ import annotations
import re

OPEN = re.compile(r'^\s*<details\b[^>]*>\s*(?:<summary>(.*?)</summary>)?\s*$')
SUMMARY = re.compile(r'^\s*<summary>(.*?)</summary>\s*$')
CLOSE = re.compile(r'^\s*</details>\s*$')
MIDLINE = re.compile(r'(?:<details\b[^>]*>\s*<summary>(.*?)</summary>|</details>)\s*$')
MARKUP = re.compile(r'</?details\b')
DEVANAGARI = re.compile(r'[ऀ-ॿ]')
TITLE = re.compile(r'^title\s*=\s*"(.*)"\s*$')
# vishvAsa opens each verse with its own (unpublished) block named
# 'विश्वास-प्रस्तुतिः - 1.2.3 …'; only the number is taken, as a label.
VERSE_MARK = re.compile(r'^विश्वास-प्रस्तुतिः\s*-\s*([0-9०-९]+(?:[.,][0-9०-९]+)*)')
DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')


def verse_id(label: str) -> str:
    """'१.१.०३ …' -> '1.1.3'; '' when the label names no verse."""
    m = VERSE_MARK.match(label)
    if not m:
        return ''
    return '.'.join(str(int(x)) for x in re.split(r'[.,]', m.group(1).translate(DIGITS)))
MAX_PAGE = 60_000  # characters of reading text per page, at most (a block is never cut)


def _label(lines: list[str], i: int) -> tuple[str, int]:
    """Summary label of the block opened on line i, and how many lines the
    opening takes (1, or 2 when <summary> is on its own next line)."""
    m = OPEN.match(lines[i])
    if m.group(1) is not None:
        return m.group(1).strip(), 1
    if i + 1 < len(lines) and SUMMARY.match(lines[i + 1]):
        return SUMMARY.match(lines[i + 1]).group(1).strip(), 2
    return '', 1


def take(text: str, spec: dict, name: str) -> list[dict]:
    """Lines of one file to publish, each {'text', 'kind', 'label', 'block'}.

    kind: 'front' (front matter, kept for its title, not shown), 'open' /
    'close' (block wrapper lines, kept, not shown), 'body' (reading text),
    'loose' (text outside any block, kept only if spec['loose']).
    """
    keep = [re.compile(p) for p in spec['keep']]
    # A kept block whose text matches 'drop' is left out whole: e.g. where
    # the source filled a gap in one translator with another's version.
    drop = [re.compile(p) for p in spec.get('drop', [])]
    start_of: dict[int, int] = {}  # kept top-level block id -> its first row
    lines = text.splitlines(keepends=True)
    out: list[dict] = []
    i = 0
    if lines and lines[0].strip() == '+++':
        end = next((j for j in range(1, len(lines)) if lines[j].strip() == '+++'), None)
        if end is None:
            raise ValueError(f'{name}: unclosed front matter')
        out += [{'text': l, 'kind': 'front', 'label': '', 'block': None} for l in lines[:end + 1]]
        i = end + 1
    stack: list[tuple[str, bool, int]] = []  # (label, kept, block id)
    block_id = 0
    verse = ''  # the verse the source is in, from its last verse block
    while i < len(lines):
        line = lines[i]
        if OPEN.match(line):
            label, span = _label(lines, i)
            verse = verse_id(label) or verse
            kept = any(p.search(label) for p in keep)
            block_id += 1
            stack.append((label, kept, block_id))
            if kept:
                depth = sum(1 for x in stack[:-1] if x[1])
                if depth == 0:
                    start_of[block_id] = len(out)
                out += [{'text': l, 'kind': 'open', 'label': label, 'block': block_id, 'starts': k == 0 and depth == 0, 'verse': verse}
                        for k, l in enumerate(lines[i:i + span])]
            i += span
            continue
        if CLOSE.match(line):
            if not stack:
                raise ValueError(f'{name}:{i + 1}: </details> without an opening')
            label, kept, bid = stack.pop()
            if kept:
                out.append({'text': line, 'kind': 'close', 'label': label, 'block': bid})
                if bid in start_of and drop and any(p.search(r['text']) for r in out[start_of[bid]:] for p in drop):
                    del out[start_of[bid]:]
            i += 1
            continue
        if (m := MIDLINE.search(line)) and not any(x[1] for x in stack) and not spec.get('loose') and len(MARKUP.findall(line)) == 1:
            # A block opened or closed at the end of a text line, where
            # nothing is being taken. Only the nesting has to be followed.
            if m.group(1) is None:
                if not stack:
                    raise ValueError(f'{name}:{i + 1}: </details> without an opening')
                stack.pop()
            elif any(p.search(m.group(1).strip()) for p in keep):
                raise ValueError(f'{name}:{i + 1}: a kept block opens inside a text line')
            else:
                block_id += 1
                stack.append((m.group(1).strip(), False, block_id))
            i += 1
            continue
        if '<details' in line or '</details' in line:
            raise ValueError(f'{name}:{i + 1}: block markup inside a text line')
        if stack:
            label, kept, bid = stack[-1]
            if kept:
                out.append({'text': line, 'kind': 'body', 'label': label, 'block': bid, 'verse': verse})
        elif spec.get('loose') and line.strip():
            out.append({'text': line, 'kind': 'loose', 'label': '', 'block': None})
        i += 1
    if stack:
        raise ValueError(f'{name}: unclosed <details> block')
    if out and not out[-1]['text'].endswith('\n'):
        # The only byte not in the file: a line break after a file's last
        # line, so the next file starts on its own line.
        out[-1] = dict(out[-1], text=out[-1]['text'] + '\n')
    return out


def front_title(rows: list[dict]) -> str:
    for r in rows:
        if r['kind'] != 'front':
            break
        m = TITLE.match(r['text'].strip())
        if m:
            return m.group(1).strip()
    return ''


def lead_number(component: str) -> int | None:
    m = re.match(r'(\d+)', component)
    return int(m.group(1)) if m else None


def place(path: str, root: str, spec: dict) -> tuple[str, str, str]:
    """(chapter key, chapter title, item number or '') for one file path.

    spec['levels'] names the path levels below root, e.g. ['Book', 'Chapter'];
    spec['names'] gives display names for path components; with
    spec['page_by'] == 'dir' the last level is an item inside the chapter.
    """
    rel = path[len(root):].lstrip('/')
    parts = rel[:-3].split('/') if rel.endswith('.md') else rel.split('/')
    levels = spec.get('levels') or ['Chapter'] * len(parts)
    names = spec.get('names', {})
    by_dir = spec.get('page_by') == 'dir'
    head = parts[:-1] if by_dir else parts
    words = []
    for level, comp in zip(levels, head):
        if not level:
            continue
        if comp in names:
            words.append(names[comp])
        else:
            n = lead_number(comp)
            words.append(f'{level} {n}' if n is not None else comp)
    item = ''
    if by_dir:  # 087 -> 87; an added verse 087-1 -> 87-1
        m = re.match(r'(\d+)(?:-(\d+))?', parts[-1])
        item = (str(int(m.group(1))) + (f'-{int(m.group(2))}' if m.group(2) else '')) if m else parts[-1]
    return '/'.join(head), ' · '.join(words), item


def collect(texts: list[tuple[str, str]], spec: dict) -> tuple[str, list[dict]]:
    """Join the taken lines of every file; return (text, pages).

    A page is one chapter (one file, or one directory with page_by 'dir'),
    split between blocks when it would pass MAX_PAGE characters of text.
    """
    root = spec['root']
    sanskrit = [re.compile(p) for p in spec.get('sanskrit', [])]
    captions = [(re.compile(p), c) for p, c in spec.get('captions', {}).items()]
    cap = spec.get('page_chars', MAX_PAGE)
    lines: list[dict] = []
    units: list[dict] = []  # breakable runs of lines: {chapter, title, item, start, size}
    for path, text in texts:
        rows = take(text, spec, path)
        key, title, item = place(path, root, spec)
        heading = front_title(rows)
        last_verse = None
        for k, r in enumerate(rows):
            n = len(lines) + 1
            starts = r.get('starts') and spec.get('page_by') != 'dir'
            if starts:
                # A verse's blocks (its Sanskrit and its translation) stay on
                # one page: a page may only begin where a new verse begins.
                v = r.get('verse') or ''
                if v and v == last_verse:
                    starts = False
                last_verse = v
            # A very long block (a whole chapter's translation) may break
            # between its paragraphs, never inside one.
            overflow = units and units[-1]['size'] >= cap and r['kind'] == 'body' and not r['text'].strip()
            if k == 0 or starts or overflow:
                units.append({'chapter': key, 'title': title, 'item': item, 'path': path, 'start': n, 'size': 0,
                              'heading': heading if k == 0 else ''})
            lang = ''
            if r['kind'] in ('body', 'loose'):
                if sanskrit and r['label']:
                    is_sa = any(p.search(r['label']) for p in sanskrit)
                else:  # by script: mostly Devanagari letters
                    letters = [c for c in r['text'] if c.isalpha()]
                    is_sa = bool(letters) and sum(1 for c in letters if DEVANAGARI.match(c)) * 2 > len(letters)
                lang = 'sa' if is_sa else 'en'
                units[-1]['size'] += len(r['text'])
            caption = next((c for p, c in captions if r['label'] and p.search(r['label'])), '')
            lines.append({'no': n, 'text': r['text'], 'kind': r['kind'], 'block': (path, r['block']) if r['block'] else None,
                          'lang': lang, 'caption': caption, 'item': item, 'path': path,
                          'verse': r.get('verse', ''), 'label': r['label'], 'starts': bool(r.get('starts'))})
    text = ''.join(l['text'] for l in lines)
    # Units -> pages.
    pages: list[dict] = []
    for idx, u in enumerate(units):
        end = units[idx + 1]['start'] - 1 if idx + 1 < len(units) else len(lines)
        same = pages and pages[-1]['chapter'] == u['chapter']
        if same and (pages[-1]['size'] + u['size'] <= cap or pages[-1]['size'] == 0 or u['size'] == 0):
            p = pages[-1]
            p['last_line'] = end; p['size'] += u['size']
            if u['item']:
                p['items'].append(u['item'])
            if u['heading']:
                p['headings'][u['start']] = (u['item'], u['heading'])
            continue
        pages.append({'chapter': u['chapter'], 'title': u['title'], 'first_line': u['start'], 'last_line': end,
                      'size': u['size'], 'items': [u['item']] if u['item'] else [],
                      'headings': {u['start']: (u['item'], u['heading'])} if u['heading'] else {}})
    # Name parts of a chapter that had to be split.
    by_chapter: dict[str, list[dict]] = {}
    for p in pages:
        by_chapter.setdefault(p['chapter'], []).append(p)
    item_word = spec.get('item_word', 'verses')
    for group in by_chapter.values():
        for k, p in enumerate(group, 1):
            if p['items'] and spec.get('page_by') == 'dir':
                a, b = p['items'][0], p['items'][-1]
                p['title'] += f' · {item_word} {a}–{b}' if a != b else f' · {item_word[:-1] if item_word.endswith("s") else item_word} {a}'
            elif len(group) > 1:
                p['title'] = f"{p['title']} · part {k} of {len(group)}" if p['title'] else f'Part {k} of {len(group)}'
    if not any(spec.get('levels') or ['x']):
        for p in pages:  # no named divisions: plain reading pages
            p['title'] = ''
    for p in pages:
        p['lines'] = [(l['no'], l['text']) for l in lines[p['first_line'] - 1:p['last_line']]]
        p['meta'] = {l['no']: l for l in lines[p['first_line'] - 1:p['last_line']]}
        p['hidden'] = {l['no'] for l in lines[p['first_line'] - 1:p['last_line']] if l['kind'] in ('front', 'open', 'close')}
        if not spec.get('page_by') == 'dir':
            p['headings'] = {}  # one file per page: the page title says it
    if ''.join(t for p in pages for _, t in p['lines']) != text:
        raise AssertionError('vishvAsa page reconstruction failed')
    if any(p['size'] == 0 for p in pages):
        raise ValueError(f"{spec['root']}: a page has no reading text: " + ", ".join(p["title"] for p in pages if p["size"] == 0))
    return text, pages
