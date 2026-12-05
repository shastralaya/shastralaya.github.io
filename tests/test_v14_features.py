"""V1.4: transliteration, search shards, 404, sharing metadata, offline worker."""
from __future__ import annotations
import json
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

    def test_lastmod_is_a_date(self):
        self.assertRegex(build.site_lastmod(), r'^\d{4}-\d{2}-\d{2}$')


if __name__ == '__main__':
    unittest.main()
