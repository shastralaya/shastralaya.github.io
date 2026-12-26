"""Offline tests. All Sanskrit in fixtures is marked synthetic and never shipped."""
from __future__ import annotations
import ast
import hashlib
import json
import re
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'scripts'))
import build
import check
import fetch
import gretil
import live_smoke


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.manifest=json.loads((ROOT/'sources.json').read_text(encoding='utf-8'))

    def test_data_manifest_sanity(self):
        self.assertEqual(self.manifest['sanskrit'][0]['expected_verses'],701)
        self.assertEqual(sum(self.manifest['sanskrit'][0]['verse_counts']),701)
        self.assertGreaterEqual(len(self.manifest['english']),20)
        self.assertGreaterEqual(len(self.manifest['gretil']),290)
        works={b.get('work',b['slug']) for b in self.manifest['gretil']}
        for b in self.manifest['gretil']:
            self.assertIn(b['shelf'],{k for k,_,_ in build.HOME_GROUPS})
            self.assertTrue(b.get('work','gita')=='gita' or b['work'] in {x['slug'] for x in self.manifest['gretil']})
        self.assertIn('manusmrti',works)
        self.assertEqual(len({b['slug'] for b in self.manifest['english']}),len(self.manifest['english']))
        gretil_slugs={x['slug'] for x in self.manifest['gretil']}
        for b in self.manifest['english']:
            if b.get('segments')=='blocks':
                # Only named blocks are taken; each version belongs to a work.
                self.assertTrue(b['extract']['keep'] and b['extract']['root'])
                self.assertTrue(b['work_id']=='gita' or b['work_id'] in gretil_slugs or b.get('shelf') or any(x.get('shelf') for x in self.manifest['english'] if x.get('work_id')==b['work_id']))
                self.assertEqual(b['license'],'Public domain')
                self.assertTrue(all(f['path'].startswith(b['extract']['root']+'/') for f in b['files']))
        for b in self.manifest['english']:
            if b.get('source_type')=='git':
                self.assertRegex(b['upstream_commit'],r'^[0-9a-f]{40}$')
                self.assertTrue(all(len(f['git_blob_sha1'])==40 and f['bytes']>0 for f in b['files']))
            else:
                self.assertTrue(b['expected_title'])

    def test_english_selection_excludes_literal_and_academic_translators(self):
        """Anubhab's rule: English by teachers of a living tradition, not word-for-word renderings."""
        translators={b['translator'] for b in self.manifest['english']}
        for removed in ('Edwin Arnold','Charles Johnston','George Thibaut','E. B. Cowell and A. E. Gough',
                        'W. A. Montriou and E. Röer','Manmatha Nath Dutt','Manmatha Nath Dutt, based on H. H. Wilson'):
            self.assertNotIn(removed,translators)

    def test_git_english_source_rejects_changed_bytes(self):
        raw=b'Arjuna said:\n'
        spec={'path':'x.md','bytes':len(raw),'git_blob_sha1':fetch.git_blob_sha1(raw)}
        fetch.validate_git_file(raw,spec,'fixture')
        with self.assertRaisesRegex(ValueError,'mismatch|size'):
            fetch.validate_git_file(raw.replace(b'A',b'B'),spec,'fixture')
        with self.assertRaisesRegex(ValueError,'size'):
            fetch.validate_git_file(raw+b'x',spec,'fixture')

    def test_chapter_segments_follow_translator_endings_and_hide_markup(self):
        text=('+++\ntitle = "x"\n+++\n\n<details open><summary>Gita</summary>\n\nDhritarashtra said:\nVerse.\n\n'
              'The end of chapter first, designated The Grief of Arjuna.\n\nSanjaya said:\nVerse two.\n\n'
              'Thus in the Srimad-Bhagavad-Gita, ends the Second Chapter designated:\nThe Way of Knowledge.\n</details>\n')
        pages=build.chapter_segments(text,2)
        self.assertEqual(len(pages),2)
        self.assertEqual(''.join(line for p in pages for _,line in p['lines']),text)
        self.assertEqual(pages[0]['title'],'The Grief of Arjuna')
        self.assertEqual(pages[1]['title'],'The Way of Knowledge')
        html=build.reading_paragraphs(pages[0])
        self.assertNotIn('<p><span id="l1">+++',html)
        self.assertIn('Dhritarashtra said:',html)
        with self.assertRaisesRegex(ValueError,'chapter-end'):
            build.chapter_segments(text,3)

    def test_git_hash_uses_real_blob_framing(self):
        raw=b'hello world\n'
        expected=hashlib.sha1(b'blob 12\0'+raw).hexdigest()
        self.assertEqual(fetch.git_blob_sha1(raw),expected)
        with self.assertRaisesRegex(ValueError,'mismatch'):
            fetch.validate_gita(raw*5,'0'*40,'fixture')

    def test_gita_rejects_duplicate_and_missing_verse(self):
        g=self.manifest['sanskrit'][0]
        rows=[{'chapter_number':n,'verse_number':i,'text':f'परीक्षण पाठ {n}.{i} वाक्यम् समाप्तम् ।'}
              for n,count in enumerate(g['verse_counts'],1) for i in range(1,count+1)]
        self.assertEqual(len(build.read_verse_records(json.dumps(rows).encode(),g)),701)
        rows[1]['verse_number']=1
        with self.assertRaisesRegex(ValueError,'duplicate'):
            build.read_verse_records(json.dumps(rows).encode(),g)
        rows[1]['verse_number']=2
        rows.pop()
        with self.assertRaisesRegex(ValueError,'unexpected total'):
            build.read_verse_records(json.dumps(rows).encode(),g)

    def test_sanskrit_source_hash_and_line_boundaries(self):
        item=copy.deepcopy(self.manifest['gretil'][0])
        raw=('śrī kṛṣṇa nāmaḥ bhaktiḥ || 1 ||\n\n'*10).encode('utf-8')
        item['expected_bytes']=len(raw)
        item['git_blob_sha1']=gretil.git_blob_sha1(raw)
        self.assertEqual(gretil.validate_text(raw,item),raw.decode('utf-8'))
        pages=gretil.segment(raw.decode('utf-8'))
        self.assertEqual(''.join(line for p in pages for _,line in p['lines']),raw.decode('utf-8'))
        with self.assertRaisesRegex(ValueError,'mismatch'):
            gretil.validate_text(raw.replace(b'bhakti',b'shakti',1),item)

    def test_pg_truncation_and_wrong_identity_blocked(self):
        b={'id':2388,'expected_title':'The Song Celestial'}
        for invalid in (b'',b'Project Gutenberg eBook #2388 The Song Celestial',b'Project Gutenberg eBook #2389 The Song Celestial' + b' '*20000):
            with self.assertRaises(ValueError):fetch.validate_pg(invalid,b)

    def test_escaping_of_adversarial_text(self):
        fake={'id':999,'slug':'fake','title':'<script>alert(1)</script>','translator':'Test','description':'Test'}
        page=build.reading_paragraphs({'lines': [(1, '<img src=x onerror=alert(1)>\n')]})
        self.assertNotIn('<img src=x',page)
        self.assertNotIn('<script>alert',page)
        self.assertIn('&lt;img src=x',page)

    def test_theme_early_bootstrap_all_pages_and_reader_a11y(self):
        page=build.document('Theme test','Theme check','<p>test</p>')
        self.assertIn('prefers-color-scheme: dark',page)
        self.assertIn("localStorage.getItem('shastralaya-theme')",page)
        self.assertLess(page.index("localStorage.getItem('shastralaya-theme')"),page.index('/assets/style.css'))
        self.assertIn('data-theme-toggle',page)
        self.assertIn('aria-pressed="false"',page)
        js=(ROOT/'src/assets/app.js').read_text(encoding='utf-8')
        css=(ROOT/'src/assets/style.css').read_text(encoding='utf-8')
        self.assertIn('systemTheme?.addEventListener',js)
        self.assertIn('applyTheme(',js)
        self.assertIn(':root[data-theme=dark]',css)
        self.assertIn('color-scheme:dark;',css)

    def test_live_site_rejects_readme_and_missing_reader(self):
        with self.assertRaisesRegex(ValueError,'wrong or incomplete'):
            live_smoke.validate_response('/', '<h1>shastralaya</h1><p>README documentation</p>')
        for path,needs in live_smoke.EXPECTED.items():
            live_smoke.validate_response(path, ' '.join(needs))

    def test_no_implicit_platform_text_encoding(self):
        """Portable source/test file IO must never inherit Windows cp1252."""
        targets = list((ROOT / 'scripts').glob('*.py')) + list((ROOT / 'tests').glob('*.py'))
        for path in targets:
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                if not isinstance(fn, ast.Attribute) or fn.attr not in ('read_text', 'write_text'):
                    continue
                has_explicit_encoding = any(keyword.arg == 'encoding' and keyword.value is not None for keyword in node.keywords)
                self.assertTrue(has_explicit_encoding, f'{path.name}:{node.lineno}: {fn.attr}() must declare encoding')

    def test_windows_compatibility_gates_production_build(self):
        workflow=(ROOT/'.github/workflows/pages.yml').read_text(encoding='utf-8')
        self.assertIn('windows-compat:',workflow)
        self.assertIn('runs-on: windows-latest',workflow)
        self.assertIn("python-version: '3.14'",workflow)
        self.assertIn('needs: windows-compat',workflow)
        deploy_section=workflow.split('  deploy:', 1)[1]
        self.assertIn('uses: actions/checkout@v4', deploy_section)
        self.assertLess(deploy_section.index('uses: actions/checkout@v4'), deploy_section.index('run: python scripts/live_smoke.py'))
        self.assertIn('uses: actions/setup-python@v5', deploy_section)

    def test_restore_generated_reader_without_platform_newline_conversion(self):
        """Tamper+restore preserves original LF, CRLF, UTF-8 and blank lines."""
        original = "śrī kṛṣṇa\n\nśāntiḥ\r\n".encode('utf-8')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'reader.html'
            path.write_bytes(original)
            corrupted=path.read_bytes().replace('kṛṣṇa'.encode('utf-8'), b'changed')
            self.assertNotEqual(corrupted, original)
            try:
                path.write_bytes(corrupted)
                self.assertNotEqual(path.read_bytes(), original)
            finally:
                path.write_bytes(original)
            self.assertEqual(path.read_bytes(), original)
            # A Windows newline translation would damage the restored bytes.
            self.assertNotEqual(original.replace(b'\n', b'\r\n'), original)

    def test_real_paging_and_index_groups_without_losing_text(self):
        original=('śrī kṛṣṇa bhaktiḥ rasāmṛtaḥ vāṇīḥ \n\n'*1000)
        parts=gretil.segment(original)
        self.assertGreater(len(parts),2)
        self.assertEqual(''.join(line for part in parts for _,line in part['lines']),original)
        self.assertTrue(all(sum(len(line) for _,line in part['lines'])<=gretil.MAX_PART_CHARS for part in parts))
        many=gretil.segment(original*13)
        self.assertGreater(len(many),24)
        page_list=build.book_parts({'slug':'sample'},many,'/works/sample/')
        self.assertIn('<details class="part-range">',page_list)
        self.assertIn('data-page-jump-form',page_list)
        self.assertIn(f'/works/sample/{len(many)}/',page_list)
        self.assertIn('aria-hidden="true"',page_list)
        self.assertEqual(page_list.count('class="part-number"'),len(many))
        self.assertEqual(len(gretil.segment('ā\n'*500)),1)

    def test_historical_translation_sections_use_actual_heading_lines(self):
        text=('Preface\nIsa-Upanishad\nAn introductory passage\n' +
              'Isa-Upanishad\n\nPeace Chant\nFirst text\n\n' +
              'Katha-Upanishad\nAn introductory passage\n' +
              'Katha-Upanishad\n\nPeace Chant\nSecond text\n\n' +
              'Kena-Upanishad\n\nPeace Chant\nThird text\n')
        parts=gretil.segment(text,cap=512)
        sections=build.upanishad_sections(text,parts)
        self.assertEqual(set(sections),{'isa','katha','kena'})
        for address in sections.values():
            self.assertRegex(address,r'^/texts/upanishads-paramananda/\d+/#l\d+$')
        book=next(x for x in self.manifest['english'] if x.get('id')==3283)
        page=build.render_english_index(book,parts,sections)
        for title in ('Īśā translation','Kaṭha translation','Kena translation'):
            self.assertIn(title,page)
        sanskrit=next(x for x in self.manifest['gretil'] if x['slug']=='katha-upanishad')
        companion=build.related_edition(sanskrit,sections)
        self.assertIn(sections['katha'],companion)
        self.assertIn('not merged or aligned',companion)
        self.assertIn('/texts/katha-sankara-sitarama/',companion)  # English versions are inside the work
        self.assertNotIn('First text',companion)  # no invented pairing

    def test_research_edition_metadata_and_license_separation(self):
        originals={x['slug'] for x in self.manifest['gretil']}
        self.assertEqual(len(originals),len(self.manifest['gretil']))
        for slug in ('ramanuja-gita-bhashya','gita-four-commentaries','isha-upanishad-sankara','haribhakti-vilasa-1-11','ujjvala-nilamani'):
            item=next(x for x in self.manifest['gretil'] if x['slug']==slug)
            self.assertEqual(item['license'],'CC BY-NC-SA 4.0')
            self.assertEqual(item['upstream_commit'],'b724739ac7dcdec4d81f76b38bd478f84875242f')
            self.assertRegex(item['git_blob_sha1'],r'^[0-9a-f]{40}$')
            self.assertGreater(item['expected_bytes'],0)
        self.assertIn('not a verified critical edition',next(x for x in self.manifest['gretil'] if x['slug']=='isha-upanishad-sankara')['source_note'])

    def test_safe_page_jump_route_guard_is_present(self):
        js=(ROOT/'src/assets/app.js').read_text(encoding='utf-8')
        self.assertIn('[data-page-jump-form]',js)
        self.assertIn('Number.isSafeInteger(number)',js)
        self.assertIn('number>total',js)
        self.assertIn('location.assign(`${base}${number}/`)',js)

    def test_verse_by_verse_gita_accounts_for_every_verse(self):
        book=next(b for b in self.manifest['english'] if b.get('verses'))
        counts=self.manifest['sanskrit'][0]['verse_counts']
        root=book['extract']['root']
        block='<details><summary>Mahadeva Sastri</summary>\n\n{}\n</details>\n'
        texts=[(f['path'],block.format('One footnote{two} three[^ms_1_1_1].\n\n[^ms_1_1_1]: Four.')) for f in book['files']]
        text,pages=build.gita_english_pages(book,texts,counts)
        self.assertEqual(len(pages),18)
        self.assertEqual(text,''.join(t for _,t in texts))
        shown=build.verse_english(book,pages[12])
        self.assertEqual(set(shown),set(range(0,36)))
        self.assertIn('not in the text',shown[1])
        self.assertIn('<small class="fn-in">two</small>',shown[2])
        self.assertIn('href="#n-ms_1_1_1"',shown[2])
        rows=build.english_search_rows(book,pages)
        self.assertEqual(rows[0][2],'One  [two] three.')
        lost=[t for t in texts if not t[0].rsplit('/',1)[1].startswith('02_')]
        self.assertLess(len(lost),len(texts))
        with self.assertRaises(ValueError):build.gita_english_pages(book,lost,counts)
        with self.assertRaises(ValueError):build.gita_english_pages(book,[(texts[0][0],'plain\n')]+texts[1:],counts)

    def test_vishvasa_follows_tags_at_the_end_of_text_lines(self):
        import vishvasa
        text='<details><summary>Other</summary>\n\nwords</details>\nloose<details><summary>Other</summary>\n\nx\n</details>\n<details><summary>Kept</summary>\n\ntaken\n</details>\n'
        rows=vishvasa.take(text,{'keep':['^Kept$']},'t')
        self.assertEqual([r['text'] for r in rows if r['kind']=='body'],['\n','taken\n'])
        with self.assertRaises(ValueError):vishvasa.take('<details><summary>Kept</summary>\nwords</details>\n',{'keep':['^Kept$']},'t')
        with self.assertRaises(ValueError):vishvasa.take('words<details><summary>Kept</summary>\nx\n</details>\n',{'keep':['^Kept$']},'t')

    def test_full_offline_build_has_no_portfolio_and_all_verses(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);inputs=folder/'sources';inputs.mkdir();out=folder/'site'
            g=self.manifest['sanskrit'][0]
            verses=[{'chapter_number':n,'verse_number':i,'text':f'परीक्षण {n}.{i}: कृत्रिमं परीक्षणं श्लोकम्।'}
                    for n,count in enumerate(g['verse_counts'],1) for i in range(1,count+1)]
            for idx,row in enumerate(verses,1):row['id']=idx;row['word_meanings']='copied gloss';row['transliteration']='copied translit'
            comments=[{'authorName':author,'lang':'sanskrit','verse_id':idx,'description':f'।।{idx}।। कृत्रिमा टीका {key}'}
                      for key,author,_,_ in build.GITA_COMMENTARIES for idx in range(1,702)]
            comments.append({'authorName':'Swami Sivananda','lang':'english','verse_id':1,'description':'modern, not published'})
            (inputs/'gita-commentary.json').write_text(json.dumps(comments,ensure_ascii=False),encoding='utf-8')
            chapters=[{'chapter_number':n,'name':f'परीक्षणाध्यायः {n}','name_translation':f'Test Chapter {n}','verses_count':cnt}
                      for n,cnt in enumerate(g['verse_counts'],1)]
            (inputs/'gita-verses.json').write_text(json.dumps(verses,ensure_ascii=False),encoding='utf-8')
            (inputs/'gita-chapters.json').write_text(json.dumps(chapters,ensure_ascii=False),encoding='utf-8')
            fake_manifest=copy.deepcopy(self.manifest)
            for b in fake_manifest['english']:
                if b.get('verses'):
                    # One synthetic file per verse, each with a footnote and a block that must never be published.
                    for i,spec in enumerate(b['files'],1):
                        raw=('+++\ntitle = "test"\n+++\n\n<details><summary>Mahadeva Sastri</summary>\n\nVerse english '+str(i)+'.\n\nComment[^ms_9_9_1] text.\n\n[^ms_9_9_1]: A note.\n</details>\n\n'
                             '<details><summary>Govindacharya</summary>\n\nMACHINE TRANSLATION, NEVER PUBLISHED\n</details>\n').encode('utf-8')
                        spec.update(bytes=len(raw),git_blob_sha1=fetch.git_blob_sha1(raw))
                        (inputs/f"en-{b['slug']}-{i}.txt").write_bytes(raw)
                    continue
                if b.get('segments')=='blocks':
                    # Synthetic vishvAsa file: one kept block, one block that must never be published.
                    label=re.sub(r'\\(.)',r'\1',b['extract']['keep'][-1].strip('^$'))
                    label='Text' if label=='.' else label
                    self.assertRegex(label,b['extract']['keep'][-1])
                    b['files']=b['files'][:1]
                    body=('+++\ntitle = "001 test"\n+++\n\n<details><summary>'+label+'</summary>\n\nKept *translation* line.\n</details>\n\n'
                          '<details><summary>Machine translation</summary>\n\nMACHINE TRANSLATION, NEVER PUBLISHED\n</details>\n')
                    raw=body.encode('utf-8')
                    b['files'][0].update(bytes=len(raw),git_blob_sha1=fetch.git_blob_sha1(raw))
                    (inputs/f"en-{b['slug']}-1.txt").write_bytes(raw)
                    continue
                if b.get('source_type')=='git':
                    # Synthetic stand-in: four files, eighteen chapter endings, CRLF in one file.
                    ends=[f'The end of the chapter {n}, designated Test Way {n}.\n' for n in range(1,18)]+['Thus in the Gita ends the Eighteenth Chapter designated:\nTest Way 18.\n']
                    chunks=[ends[0:5],ends[5:10],ends[10:17],ends[17:]]
                    for i,(spec,chunk) in enumerate(zip(b['files'],chunks),1):
                        body='+++\ntitle = "test"\n+++\n\n<details open><summary>Test</summary>\n\n'+''.join('Arjuna said:\nsynthetic verse\n\nsynthetic note\n\n'+end for end in chunk)+'</details>\n'
                        raw=body.encode('utf-8') if i!=2 else body.replace('\n','\r\n').encode('utf-8')
                        spec['bytes']=len(raw);spec['git_blob_sha1']=fetch.git_blob_sha1(raw)
                        (inputs/f"en-{b['slug']}-{i}.txt").write_bytes(raw)
                    continue
                text='Project Gutenberg eBook #'+str(b['id'])+'\n'+b['expected_title']+'\n'+'test line\n'*1500+'\n*** END OF THE PROJECT GUTENBERG EBOOK ***\nFULL PROJECT GUTENBERG LICENSE\n'
                if b['id']==3283:
                    text += ('\nIsa-Upanishad\n\nPeace Chant\nsource section\n' +
                             'Katha-Upanishad\n\nPeace Chant\nsource section\n' +
                             'Kena-Upanishad\n\nPeace Chant\nsource section\n')
                raw=text.encode('utf-8')
                (inputs/f"pg{b['id']}.txt").write_bytes(raw)
            for book in fake_manifest['gretil']:
                synthetic='śrī kṛṣṇa nāmaḥ prītiḥ bhaktiḥ\n\n'*14
                raw=synthetic.encode('utf-8')
                book['expected_bytes']=len(raw)
                book['git_blob_sha1']=gretil.git_blob_sha1(raw)
                (inputs/f"gretil-{book['slug']}.txt").write_bytes(raw)
            with patch.object(build,'validate_gita',return_value=None),patch.dict(build.TEXT_STARTS,clear=True):
                report=build.build(inputs,out,fake_manifest)
            self.assertEqual(report['books'],1+len(fake_manifest['english'])+len(fake_manifest['gretil']))
            leaked=[p for p in out.rglob('*') if p.is_file() and p.suffix in ('.html','.txt') and b'MACHINE TRANSLATION' in p.read_bytes()]
            self.assertEqual(leaked,[])
            self.assertIn('<em><i class="mk">*</i>translation<i class="mk">*</i></em>',(out/'texts/manusmrti-jha/1/index.html').read_text(encoding='utf-8'))
            self.assertEqual(report['chapters'],18)
            self.assertEqual(check.check(out)['sanskrit_verses'],701)
            packs=json.loads((out/'packs/index.json').read_text(encoding='utf-8'))
            self.assertIn('/gita/shankara/',packs['works']['gita']['bases'])
            self.assertEqual(packs['books']['/gita/']['pages'],19)
            # Packs: header line, then each page as its own gzip member, in
            # parts of about 1 MB; a tampered page must fail the site check.
            part=packs['books']['/gita/']['parts'][0]
            self.assertEqual(part['first'],0)
            pack=out/part['file'].lstrip('/')
            good=pack.read_bytes()
            import gzip
            cut=good.index(b'\n');head=json.loads(good[:cut])
            self.assertEqual(head['pack'],2);self.assertEqual(head['pages'][0][0],'/gita/')
            first=good[cut+1:cut+1+head['pages'][0][1]]
            self.assertEqual(gzip.decompress(first),(out/'gita/index.html').read_bytes())
            bad=gzip.compress(gzip.decompress(first).replace(b'</main>',b'</main> ',1),mtime=0)
            head['pages'][0][1]=len(bad)
            pack.write_bytes(json.dumps(head).encode()+b'\n'+bad+good[cut+1+len(first):])
            with self.assertRaises(ValueError):check.check(out)
            pack.write_bytes(good)
            # The search overview never rules out a text that has the words.
            # Books are found by everyday name, and translations by whole word.
            listed={x['id']:x for x in json.loads((out/'search/index.json').read_text(encoding='utf-8'))}
            self.assertEqual(listed['sivapurana-books-1-and-7']['name'],'Shiva Purana')
            self.assertEqual(listed['manusmrti']['home'],'/texts/manusmrti-jha/')
            words=json.loads((out/'search/english.json').read_text(encoding='utf-8'))
            self.assertTrue(words['w']['translation']>>words['ids'].index('en-manusmrti-jha')&1)
            self.assertNotIn('machine',words['w'])
            self.assertIn('<title>Shiva Purana (Śivapurāṇa, Books 1 and 7) · Śāstrālaya</title>',(out/'works/sivapurana-books-1-and-7/index.html').read_text(encoding='utf-8'))
            view=json.loads((out/'search/overview.json').read_text(encoding='utf-8'))
            self.assertEqual(view['ids'][0],'gita')
            self.assertEqual(build.search_fold('Kṛṣṇa śaraṇam'),'krsnasaranam')
            for path in live_smoke.EXPECTED:
                file=out/path.lstrip('/')/'index.html'
                live_smoke.validate_response(path,file.read_text(encoding='utf-8'))
            joined=b''.join((inputs/f'en-gita-swarupananda-{i}.txt').read_bytes() for i in range(1,5))
            self.assertEqual(joined,(out/'downloads/gita-swarupananda.txt').read_bytes())
            chapter=(out/'gita/swarupananda/18/index.html').read_text(encoding='utf-8')
            self.assertIn('Chapter 18 of 18',chapter)
            self.assertIn('Test Way 18',chapter)
            index=(out/'gita/index.html').read_text(encoding='utf-8')
            self.assertIn('/gita/swarupananda/',index)
            # A second English Gītā, read under each verse; the first still leads.
            self.assertLess(index.index('href="/gita/swarupananda/"'),index.index('href="/gita/mahadeva-sastri/"'))
            second=(out/'gita/mahadeva-sastri/2/index.html').read_text(encoding='utf-8')
            self.assertIn('data-book-id="gita-mahadeva-sastri"',second)
            self.assertIn('Verses 2.42–44, translated together',second)
            self.assertIn('Translated together with verse <a href="#v42">2.42</a>',second)
            self.assertEqual(second.count('class="commentary commentary-en"'),70)
            for page in ('gita/2','gita/shankara/2','gita/mahadeva-sastri/2'):
                text=(out/page/'index.html').read_text(encoding='utf-8')
                self.assertIn('[[&quot;mahadeva-sastri&quot;',text)
                self.assertIn('data-compare-english="/gita/swarupananda/2/"',text)
            self.assertIn('/gita/mahadeva-sastri/',packs['works']['gita']['bases'])
            for key,*_ in build.GITA_COMMENTARIES:
                self.assertIn(f'/gita/{key}/',index)
                self.assertIn(f'कृत्रिमा टीका {key}',(out/f'gita/{key}/2/index.html').read_text(encoding='utf-8'))
            # One entry per work on the home shelves; versions live inside the work.
            home=(out/'index.html').read_text(encoding='utf-8')
            self.assertEqual(home.count('href="/gita/"'),1)
            self.assertNotIn('href="/works/gita-four-commentaries/"',home)
            # "Read in English" is the one shelf that opens a version directly.
            english,rest=home.split('id="shelf-gita"')
            self.assertEqual(english.count('href="/gita/swarupananda/"'),1)
            self.assertNotIn('href="/gita/swarupananda/"',rest)
            self.assertEqual(english.count('class="shelf-item"'),1+len(build.WORK_EN))
            self.assertIn('Kenopaniṣad',home)
            self.assertNotIn('modern, not published',''.join(p.read_text(encoding='utf-8') for p in out.rglob('*.html')))
            self.assertFalse((out/'downloads/gita-commentary.json').exists())
            trimmed=json.loads((out/'downloads/gita-verses.json').read_text(encoding='utf-8'))
            self.assertEqual(len(trimmed),701)
            self.assertTrue(all(set(r)=={'id','chapter_number','verse_number','text'} for r in trimmed))
            self.assertNotIn('copied',(out/'downloads/gita-verses.json').read_text(encoding='utf-8'))
            manifest=json.loads((out/'manifest.webmanifest').read_text(encoding='utf-8'))
            self.assertEqual(manifest['display'],'standalone')
            self.assertTrue(all((out/s['src'].lstrip('/')).is_file() for s in manifest['screenshots']))
            self.assertIn('<p><span id="l1">',(out/'works/mukundamala/1/index.html').read_text(encoding='utf-8'))
            self.assertEqual(len(list((out/'works').glob('*/index.html'))),len(fake_manifest['gretil']))
            self.assertIn('परीक्षण', (out/'gita/18/index.html').read_text(encoding='utf-8'))
            self.assertNotIn('resume', (out/'index.html').read_text(encoding='utf-8').lower())
            self.assertFalse(list(out.rglob('*.pdf')))
            # The builder emits the exact source newline codepoints. Never
            # restore a generated HTML page with write_text(): Windows text
            # mode changes LF to CRLF and makes the *test* corrupt the page.
            target=out/'works/mukundamala/1/index.html'
            original=target.read_bytes()
            tampered=original.replace('śrī kṛṣṇa'.encode('utf-8'), 'śrī rāma'.encode('utf-8'), 1)
            self.assertNotEqual(tampered, original)
            try:
                target.write_bytes(tampered)
                with self.assertRaisesRegex(ValueError,'differ from the complete source'):
                    check.check(out)
            finally:
                target.write_bytes(original)
            self.assertEqual(target.read_bytes(), original)
            check.check(out)
            with self.assertRaisesRegex(ValueError,'Output must be'):
                with patch.object(build,'validate_gita',return_value=None):build.build(inputs,out,fake_manifest)

if __name__=='__main__':unittest.main()
