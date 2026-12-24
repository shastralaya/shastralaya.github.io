"""V1.4: transliteration, search shards, 404, sharing metadata, offline worker."""
from __future__ import annotations
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import build
import translit


class TransliterationTests(unittest.TestCase):
    def test_gita_opening_and_signs(self):
        self.assertEqual(translit.to_iast('धर्मक्षेत्रे कुरुक्षेत्रे समवेता युयुत्सवः।'),
                         'dharmakṣetre kurukṣetre samavetā yuyutsavaḥ|')
        self.assertEqual(translit.to_iast('कर्मण्येवाधिकारस्ते'), 'karmaṇyevādhikāraste')
        self.assertEqual(translit.to_iast('ॐ सोऽहम् ॥२-४७॥'), "oṃ so'ham ||2-47||")

    def test_non_devanagari_is_untouched(self):
        text = 'Line 1\n  kṛṣṇa <b>&amp;</b>\r\n'
        self.assertEqual(translit.to_iast(text), text)

    def test_js_mirror_has_same_consonant_table(self):
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        for dev, latin in translit.CONSONANTS.items():
            self.assertIn(f"'{dev}':'{latin}'", js)


class PageFeatureTests(unittest.TestCase):
    def test_social_and_structured_data_are_escaped(self):
        page = build.document('A "quoted" title', 'desc <x>', '<p>x</p>', '/gita/',
                              structured={'name': '</script><script>alert(1)</script>'})
        self.assertIn('property="og:image"', page)
        self.assertIn('twitter:card', page)
        self.assertIn('A &quot;quoted&quot; title', page)
        self.assertNotIn('</script><script>alert', page)
        self.assertIn('rel="manifest"', page)

    def test_not_found_page_is_noindex_with_search(self):
        page = build.render_not_found()
        self.assertIn('content="noindex"', page)
        self.assertNotIn('rel="canonical"', page)
        self.assertIn('action="/search/"', page)

    def test_gita_iast_is_labelled_and_optional(self):
        meta = {n: {'sanskrit': 'अर्जुनविषादयोगः', 'english': f'Chapter {n}', 'verses_count': 1} for n in range(1, 19)}
        page = build.render_gita_chapter(1, [{'chapter': 1, 'verse': 1, 'text': 'धर्मक्षेत्रे कुरुक्षेत्रे'}], meta)
        self.assertIn('<p class="verse-iast" lang="sa-Latn" data-iast>dharmakṣetre kurukṣetre</p>', page)
        self.assertIn('data-iast-toggle aria-pressed="true"', page)  # shown by default, can be hidden
        self.assertIn('machine transliteration', page)
        self.assertNotIn('data-chapter-jump', page)

    def test_gita_one_leaf_mode_is_optional_and_labelled(self):
        meta = {n: {'sanskrit': 'अर्जुनविषादयोगः', 'english': f'Chapter {n}', 'verses_count': 1} for n in range(1, 19)}
        page = build.render_gita_chapter(1, [{'chapter': 1, 'verse': 1, 'text': 'धर्मक्षेत्रे कुरुक्षेत्रे'}], meta)
        self.assertIn('data-leaf-toggle aria-pressed="false"', page)
        self.assertIn('>One leaf</button>', page)
        self.assertIn('data-leaf-bar aria-label="Turn the leaf" hidden', page)
        self.assertNotIn('data-leaf-toggle', build.reader_controls())
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        self.assertIn("storage.get('shastralaya-leaf')", js)
        css = (ROOT / 'src/assets/style.css').read_text(encoding='utf-8')
        self.assertIn('.leaf-mode .verse.leaf-current{display:block', css)
        self.assertIn("font-family:'EB Garamond'", css)

    def test_reader_toggles_keep_fixed_labels(self):
        controls = build.reader_controls()
        self.assertIn('>Original lines</button>', controls)
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        self.assertNotIn("'Flowing text'", js)
        self.assertNotIn("'Exit focus'", js)

    def test_page_jump_only_on_long_book_contents(self):
        parts = [{'first_line': i, 'last_line': i} for i in range(1, 9)]
        self.assertNotIn('data-page-jump-form', build.book_parts({}, parts, '/texts/a/'))
        many = [{'first_line': i, 'last_line': i} for i in range(1, 81)]
        self.assertIn('data-page-jump-form', build.book_parts({}, many, '/works/a/'))

    def test_every_gretil_work_has_a_home_shelf(self):
        manifest = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
        shelves = {key for key, _, _ in build.HOME_GROUPS}
        for book in manifest['gretil']:
            self.assertIn(build.gretil_group(book), shelves)

    def test_home_continue_reopens_the_version_that_was_read(self):
        manifest = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
        build.configure_works(manifest)
        manu = build.shelf_item('Manusmṛti', '/texts/manusmrti-jha/', 'manusmrti')
        self.assertIn('data-books="manusmrti=/works/manusmrti/ manusmrti-jha=/texts/manusmrti-jha/"', manu)
        gita = dict(build.work_books('gita'))
        self.assertEqual(gita['gita'], '/gita/')
        self.assertEqual(gita['gita-swarupananda'], '/gita/swarupananda/')
        # Every version of every work on the home page can be continued.
        works = ['gita', *(w for w in build.WORKS if w != 'gita'), *build.standalone_works()]
        ids = [slug for w in works for slug, _ in build.work_books(w)]
        self.assertEqual(len(ids), len(set(ids)))
        every = {'gita'} | {b['slug'] for b in manifest['gretil']} | {b['slug'] for b in manifest['english'] if b.get('work_id')}
        self.assertEqual(set(ids), every)

    def test_home_says_which_works_have_english(self):
        manifest = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
        build.configure_works(manifest)
        home = build.render_home(manifest, {}, 251)
        shelves = {key: body for key, body in re.findall(r'<details class="shelf" data-shelf id="shelf-([a-z-]+)"(.*?)</details>', home, re.S)}
        self.assertEqual(next(iter(shelves)), 'read-in-english')
        english = shelves.pop('read-in-english')
        self.assertNotIn('Sanskrit only', english)
        self.assertEqual(english.count('some chapters'), len(build.PARTIAL_ENGLISH))
        self.assertLessEqual(build.PARTIAL_ENGLISH, {b['slug'] for b in manifest['english']})
        rows = [row for body in shelves.values() for row in re.findall(r'<li>.*?</li>', body)]
        marked = [row for row in rows if '<span>Sanskrit only</span>' in row]
        # Every work is either marked or on the English shelf, never both or neither.
        self.assertEqual(len(marked) + english.count('<li>'), len(rows))
        for row in rows:
            self.assertNotEqual('Sanskrit only' in row, 'English' in row, row)
        # The mark joins an author or version count; it does not replace it.
        self.assertIn('<small><span lang="sa-Latn">Yāska</span><span>Sanskrit only</span></small>', home)
        self.assertIn('8 · Sanskrit only', shelves['veda'])
        self.assertRegex(shelves['upanishad'], r'>\d+ · \d+ in English<')

    def test_bookmarks_page_is_private_and_kept_offline(self):
        page = build.render_bookmarks()
        self.assertIn('content="noindex"', page)
        self.assertIn('data-bookmark-list', page)
        self.assertIn('bookmarks/index.html', build.OFFLINE_CORE)
        self.assertIn("'/bookmarks/'", (ROOT / 'src/sw.js').read_text(encoding='utf-8'))
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        # Saving reports whether the browser really stored it.
        self.assertIn('localStorage.setItem(key,val);return true}catch{return false}', js)
        self.assertIn('const saved=saveMarks(', js)
        # Collections are stored apart, so deleting one cannot lose a bookmark.
        self.assertIn("const SETS='shastralaya-collections'", js)
        # The control is added by the script, so kept reading pages stay the same.
        self.assertNotIn('Bookmark', build.reader_controls(iast=True, leaf=True, chapters=True))

    def test_search_shards_are_compact_and_complete(self):
        manifest = {'gretil': [{'slug': 'demo', 'title': 'Demo'}]}
        pages = [{'lines': [(1, 'oṃ\n'), (2, '\n')]}, {'lines': [(3, 'tat sat\r\n')]}]
        index, shards = build.search_shards([{'chapter': 2, 'verse': 47, 'text': 'कर्मण्ये'}], manifest,
                                            {'demo': {'pages': pages}})
        self.assertEqual([x['id'] for x in index], ['gita', 'demo'])
        self.assertEqual(shards['gita'], [[2, 47, 'कर्मण्ये', 'karmaṇye']])
        self.assertEqual(shards['demo'], [[1, 1, 'oṃ'], [3, 2, 'tat sat']])

    def test_service_worker_is_versioned_and_same_origin_only(self):
        sw = build.service_worker(ROOT / 'src' / 'assets')
        self.assertNotIn('__CACHE_VERSION__', sw)
        self.assertIn('url.origin !== self.location.origin', sw)
        self.assertIn("request.method !== 'GET'", sw)

    def test_every_work_has_one_everyday_name(self):
        manifest = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
        build.configure_works(manifest)  # refuses a work without a name
        self.assertEqual(set(build.NAMES), {'gita', *build.WORKS, *build.WORK_EN})
        names = [n['name'] for n in build.NAMES.values()]
        self.assertEqual(len(names), len(set(names)))
        for name in (x for n in build.NAMES.values() for x in [n['name'], *n.get('also', [])]):
            self.assertTrue(name.isascii() and name == name.strip() and name, name)

    def test_english_search_words(self):
        self.assertEqual(build.search_words('Duties, duty; Souls'), {'duty', 'soul'})
        self.assertIn('~krsna', build.search_words('Kṛṣṇa'))
        self.assertNotIn('~krsna', build.search_words('Krishna'))
        self.assertEqual(build.search_words('this class is'), {'this', 'class', 'is'})

    def test_english_search_rows_leave_out_wrappers_sanskrit_and_notices(self):
        lines = ['Title', '*** START OF THE PROJECT GUTENBERG EBOOK X ***', 'title = "x"', '<details><summary>T</summary>',
                 'The *great* sages.', 'धर्मः', '*** END OF THE PROJECT GUTENBERG EBOOK X ***', 'License text']
        page = {'lines': list(enumerate(lines, 1))}
        self.assertEqual(build.english_search_rows({'slug': 'x'}, [page]), [[5, 1, 'The great sages.']])

    def test_robots_lets_search_and_ai_answers_in_but_not_training(self):
        text = build.robots_txt('/sitemap.xml')
        groups = [g.splitlines() for g in text.split('\n\n') if 'User-agent' in g]
        training = next(g for g in groups if 'User-agent: GPTBot' in g)
        for bot in ('__usage_ai-training', 'GPTBot', 'ClaudeBot', 'CCBot', 'Google-Extended', 'Applebot-Extended'):
            self.assertIn(f'User-agent: {bot}', training)
        self.assertEqual(training[-1], 'Disallow: /')
        everyone = next(g for g in groups if 'User-agent: *' in g)
        self.assertEqual(everyone, ['User-agent: *', 'Allow: /'])
        # Search and answer crawlers fall under '*'; none may be named in the training group.
        for bot in ('Googlebot', 'Bingbot', 'OAI-SearchBot', 'ChatGPT-User', 'Claude-SearchBot', 'Claude-User',
                    'PerplexityBot'):
            self.assertNotIn(bot, text)
        self.assertIn('Sitemap: https://shastralaya.github.io/sitemap.xml', text)

    def test_sitemap_has_no_fake_dates_and_splits_past_the_limit(self):
        one = build.sitemaps(['/', '/gita/'])
        self.assertEqual(list(one), ['sitemap.xml'])
        self.assertIn('<loc>https://shastralaya.github.io/gita/</loc>', one['sitemap.xml'])
        self.assertNotIn('lastmod', one['sitemap.xml'])
        many = build.sitemaps([f'/p/{i}/' for i in range(build.SITEMAP_LIMIT + 1)])
        self.assertEqual(sorted(many), ['sitemap-1.xml', 'sitemap-2.xml', 'sitemap.xml'])
        self.assertIn('<sitemapindex', many['sitemap.xml'])
        self.assertEqual(many['sitemap-2.xml'].count('<url>'), 1)
        with self.assertRaises(ValueError):
            build.sitemaps(['/', '/'])

    def test_llms_txt_maps_the_library(self):
        text = build.llms_txt([{'title': 'Mukundamālā', 'base': '/works/mukundamala/', 'lang': 'sa'}])
        self.assertTrue(text.startswith('# Śāstrālaya\n\n> '))
        self.assertIn('- [Mukundamālā](https://shastralaya.github.io/works/mukundamala/): Sanskrit', text)
        self.assertIn('/sources/', text)

    def test_verification_files_are_named_ownership_files_only(self):
        self.assertRegex('google0123456789abcdef.html', build.VERIFY_FILE)
        self.assertRegex('BingSiteAuth.xml', build.VERIFY_FILE)
        self.assertIsNone(build.VERIFY_FILE.fullmatch('index.html'))
        self.assertIsNone(build.VERIFY_FILE.fullmatch('robots.txt'))
        build.verification_files()  # whatever is committed must pass


if __name__ == '__main__':
    unittest.main()
