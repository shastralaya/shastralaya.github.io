"""Semantics and boundaries for reading-page navigation and keyboard turning."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import build


class ReadingNavigationTests(unittest.TestCase):
    def test_page_bounds_and_paths_refuse_invalid_render(self):
        for args in [
            ('/texts/book/', 0, 5, 'Page'),
            ('/works/book/', 6, 5, 'Page'),
            ('//evil.example/', 1, 5, 'Page'),
            ('/admin/', 1, 5, 'Page'),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                build.pager(*args)

    def test_reading_pages_carry_no_sidebar_or_toolbar(self):
        book = {'slug': 'example', 'title': 'Example', 'kind': 'English',
                'translator': 'Scholar', 'category': 'Sanskrit'}
        page = {'lines': [(1, 'ātmā śrīḥ\n'), (2, '\n')], 'first_line': 1, 'last_line': 2}
        for render in (build.render_english_part, build.render_gretil_part):
            html = render(book, page, 2, 4)
            for chrome in ('data-reading-sidebar', 'reading-toolbar', 'data-width-toggle', 'data-focus-toggle'):
                self.assertNotIn(chrome, html)
            # Options sit behind one button, and say these are technical pages.
            self.assertEqual(html.count('data-reader-options'), 1)
            self.assertIn('not chapters', html)

    def test_reader_pages_and_chapters_expose_real_edge_links(self):
        book = {'slug': 'example', 'title': 'Example', 'kind': 'English',
                'translator': 'Scholar', 'category': 'Sanskrit'}
        page = {'lines': [(1, 'ātmā śrīḥ\n'), (2, '\n')], 'first_line': 1, 'last_line': 2}
        for render, prefix in [
            (build.render_english_part, '/texts/example/'),
            (build.render_gretil_part, '/works/example/'),
        ]:
            with self.subTest(prefix=prefix):
                first = render(book, page, 1, 4)
                middle = render(book, page, 2, 4)
                last = render(book, page, 4, 4)
                self.assertIn(f'data-reading-base="{prefix}"', middle)
                self.assertIn(f'data-reader-prev href="{prefix}1/"', middle)
                self.assertIn(f'data-reader-next href="{prefix}3/"', middle)
                self.assertNotIn('data-reader-prev', first)
                self.assertNotIn('data-reader-next', last)
                self.assertIn(f'href="{prefix}"', last)  # back to the contents
        metadata = {n: {'sanskrit': 'अध्यायः', 'english': f'Chapter {n}'} for n in range(1, 19)}
        first = build.render_gita_chapter(1, [{'verse': 1, 'text': 'ॐ शान्तिः'}], metadata)
        last = build.render_gita_chapter(18, [{'verse': 1, 'text': 'ॐ शान्तिः'}], metadata)
        self.assertIn('data-reading-base="/gita/"', first)
        self.assertIn('data-reader-next href="/gita/2/"', first)
        self.assertNotIn('data-reader-prev', first)
        self.assertNotIn('data-reader-next', last)

    def test_keyboard_guard_present(self):
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        self.assertIn("event.key!=='ArrowLeft'", js)
        self.assertIn("event.key!=='ArrowRight'", js)
        self.assertIn('event.repeat', js)
        self.assertIn('event.ctrlKey', js)
        self.assertIn('event.altKey', js)
        self.assertIn('[contenteditable]', js)
        self.assertIn("window.getSelection()?.toString()", js)
        self.assertIn("link.getAttribute('href')!==expected", js)
        self.assertIn('const base=activeReader.dataset.readingBase;', js)

    def test_offline_book_saving_is_bounded(self):
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        sw = (ROOT / 'src/sw.js').read_text(encoding='utf-8')
        self.assertIn('navigator.connection?.saveData', js)
        self.assertIn("type:'save-book'", js)
        self.assertIn('BOOK_BASE.test(data.base)', sw)
        self.assertIn('total > BOOK_LIMIT', sw)


if __name__ == '__main__':
    unittest.main()
