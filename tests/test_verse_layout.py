import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build  # noqa: E402
import check  # noqa: E402
import gretil  # noqa: E402


class VerseLayoutTests(unittest.TestCase):
    def test_gretil_chapters_follow_references(self):
        text = ('atha prathamo ’dhyāyaḥ\n'
                'BhP_01.01.001/0 sūta uvāca\n'
                'ādau śrīkṛṣṇam / namāmi // BhP_01.01.001 //\n'
                'dvitīyaḥ ślokaḥ / iha // BhP_01.01.002 //\n'
                'iti śrībhāgavate prathamo ’dhyāyaḥ\n'
                'tṛtīyaḥ ślokaḥ / iha // BhP_01.02.001 //\n'
                'caturthaḥ / iha // BhP_01.02.002 //\n') * 3
        pages = gretil.chapters(text)
        self.assertIsNotNone(pages)
        self.assertEqual(''.join(l for p in pages for _, l in p['lines']), text)
        self.assertEqual(pages[0]['title'], 'Book 1 · Chapter 1')
        self.assertEqual(pages[1]['title'], 'Book 1 · Chapter 2')
        # The colophon closes chapter 1; the speaker line opens verse 1.
        self.assertTrue(pages[0]['lines'][-1][1].startswith('iti'))
        self.assertEqual(pages[0]['verses'][1], '1')
        html = build.verse_lines_page(pages[0])
        replay = check.LineReplay(); replay.feed(html)
        self.assertEqual(''.join(replay.parts), ''.join(l for _, l in pages[0]['lines']))
        self.assertIn('class="vu-num"', html)

    def test_plain_text_keeps_reading_pages(self):
        self.assertIsNone(gretil.chapters('kevalaṃ gadyam asti\n' * 40))

    def test_translation_follows_the_sanskrit_it_renders(self):
        def seg(verse, lang, label='', n=0):
            return {'block': (n,), 'verse': verse, 'label': label, 'caption': '', 'lang': lang, 'rows': [], 'closed': True}
        segs = [seg('4', 'en', 'Translator (vv. 4–5)', 1), seg('4', 'sa', n=2), seg('5', 'sa', n=3),
                seg('6', 'en', n=4), seg('6', 'sa', n=5), seg('7', 'sa', n=6)]
        units, whole = build.verse_units(segs)
        self.assertEqual([u['verses'] for u in units], [['4', '5'], ['6', '7']])
        self.assertEqual(whole, [])
        self.assertEqual(build.verse_label(['1.2.3', '1.2.4'], 2), '3–4')

    def test_replay_orders_lines_by_number(self):
        replay = check.LineReplay()
        replay.feed('<span id="l2">b\n</span><span id="l1">a\n</span>')
        self.assertEqual(''.join(replay.parts), 'a\nb\n')
        with self.assertRaises(ValueError):
            check.LineReplay().feed('<span id="l1">a</span><span id="l1">a</span>')


if __name__ == '__main__':
    unittest.main()
