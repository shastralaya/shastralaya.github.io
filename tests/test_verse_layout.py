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
        # The colophon closes chapter 1; the heading stands above verse 1,
        # which opens with the speaker line.
        self.assertTrue(pages[0]['lines'][-1][1].startswith('iti'))
        self.assertEqual(pages[0]['verses'][2], '1')
        html = build.verse_lines_page(pages[0])
        replay = check.LineReplay(); replay.feed(html)
        self.assertEqual(''.join(replay.parts), ''.join(l for _, l in pages[0]['lines']))
        self.assertIn('class="vu-num"', html)

    def test_word_split_copy_stays_with_its_verse(self):
        # Every verse is given twice, only the first copy numbered. Verse 2
        # has no copy: the copies after it must still stay with their own
        # verse, not slide under the next number.
        verses = [('prathamaḥ pādaḥ idaṃ', 'dvitīyaḥ pādaḥ etat'), ('tṛtīyaḥ pādo bhinnaḥ', 'caturthaḥ pādo ’nyaḥ'),
                  ('pañcamaḥ pādaḥ sūryaḥ', 'ṣaṣṭhaḥ pādaś candraḥ'), ('saptamaḥ pādo vāyuḥ', 'aṣṭamaḥ pādo ’gniḥ'),
                  ('navamaḥ pādo jalam', 'daśamaḥ pādo bhūmiḥ'), ('ekādaśaḥ pādo manaḥ', 'dvādaśaḥ pādo buddhiḥ')]
        text = ''
        for n, (a, b) in enumerate(verses, 1):
            text += f'{a} /\n{b} // [Manu_1.{n}]\n\n'
            if n != 2:
                text += f'{a} /\n{b} //\n\n'
        pages = gretil.chapters(text)
        page = pages[0]
        lines = dict(page['lines'])
        for start, number in page['verses'].items():
            self.assertTrue(lines[start].startswith(verses[int(number) - 1][0]), (number, lines[start]))
        html = build.verse_lines_page(page)
        self.assertEqual(html.count('<details class="alt">'), 4)  # the last copy follows no number

    def test_colophon_inside_a_verse_closes_the_chapter(self):
        text = ''.join(f'ekaḥ ślokaḥ /\nidam // Vis_{c}.1 //\n\ndvitīyaḥ ślokaḥ /\nidam // Vis_{c}.2 //\n\nanyaḥ ślokaḥ //\n\n'
                       f"iti śrīpāñcarātre viṣvaksenasaṃhitāyāṃ {c}-tamo 'dhyāyaḥ ||\n\n{c + 1}-tamo 'dhyāyaḥ\n\n"
                       for c in range(1, 5))
        pages = gretil.chapters(text)
        for page in pages[1:]:
            lines = dict(page['lines'])
            self.assertTrue(lines[min(page['verses'])].startswith('ekaḥ'))
            opening = ''.join(lines[n] for n in range(min(lines), min(page['verses'])))
            self.assertNotIn('iti śrī', opening)
            self.assertNotIn('anyaḥ', opening)

    def test_layout_names_levels_and_hides_its_refs(self):
        text = ''.join(f'śloko {n} /\npādaḥ // [NarS_{p}{c}.{n}]\n' for p, c in (('m', 1), ('v', 1)) for n in range(1, 4))
        layout = {'ref': r'\[NarS_(?P<c>[mv])(?P<n>\d+\.\d+)\]', 'levels': ['Part', 'Topic'],
                  'names': {'m': 'Mātṛkā', 'v': 'Vyavahārapadas'}}
        pages = gretil.chapters(text, layout=layout)
        self.assertEqual([p['title'] for p in pages], ['Mātṛkā · Topic 1', 'Vyavahārapadas · Topic 1'])
        html = build.verse_lines_page(pages[0], layout)
        self.assertNotIn('NarS', html.replace('<i class="ref">[NarS_m1.1]</i>', '').replace('<i class="ref">[NarS_m1.2]</i>', '').replace('<i class="ref">[NarS_m1.3]</i>', ''))

    def test_verse_lines_break_and_commentary_flows(self):
        page = {'lines': [(1, 'prathamaḥ pādaḥ dvitīyaḥ /\n'), (2, 'tṛtīyaḥ pādaś caturthaḥ //\n'),
                          (3, 'atra bhāṣyam ' + 'ka ' * 40 + '\n'), (4, 'punar api bhāṣyam ' + 'kha ' * 40 + '\n'),
                          (5, 'tu.kapālena.khaṭva.aṅgī //\n')],
                'verses': {1: '1', 5: '2'}, 'verse_ends': {4, 5}}
        html = build.verse_lines_page(page)
        self.assertIn('<span id="l1" class="vl">', html)
        self.assertIn('<span id="l2" class="vl">', html)
        self.assertIn('<span id="l3">', html)
        self.assertIn('tu.<wbr>kapālena.<wbr>khaṭva.<wbr>aṅgī', html)
        parser = check.LineReplay(); parser.feed(html)
        self.assertEqual(''.join(parser.parts), ''.join(t for _, t in page['lines']))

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
