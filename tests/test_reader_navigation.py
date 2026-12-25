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

    def test_downloads_count_bytes_and_carry_on(self):
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        sw = (ROOT / 'src/sw.js').read_text(encoding='utf-8')
        # Progress is in bytes, and a queue saved by an older release converts.
        self.assertIn('share.set(u, part.bytes / part.count)', sw)
        self.assertIn('if(!Number.isFinite(q.size))', js)
        # One limit on open files, whatever number of books is asked for.
        self.assertIn('filesOpen >= FILE_LANES', sw)
        # Pausing ends open requests, and forgets them first, so resuming at
        # once starts afresh instead of joining a job that is ending.
        self.assertIn('underway.clear(); stopping.abort();', sw)
        # A run waits for the lock, so resuming never silently does nothing.
        self.assertNotIn('ifAvailable', js)

    def test_kept_pages_open_from_device_and_announce_updates(self):
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        sw = (ROOT / 'src/sw.js').read_text(encoding='utf-8')
        self.assertIn('event.respondWith(keptFirst(event))', sw)
        # The kept body is cloned before it is handed to the browser.
        self.assertIn('found.hit.clone()', sw)
        self.assertIn("cache: 'no-cache'", sw)
        self.assertIn("type: 'page-updated'", sw)
        self.assertIn("event.data?.type==='page-updated'", js)

    def test_offline_choices_are_validated_and_separate(self):
        js = (ROOT / 'src/assets/app.js').read_text(encoding='utf-8')
        sw = (ROOT / 'src/sw.js').read_text(encoding='utf-8')
        # Reading copies and source files live in different caches.
        self.assertIn("const SOURCES = 'shastralaya-sources-v1'", sw)
        self.assertIn('SOURCE_URL.test(data.url)', sw)
        # Single chapters are bounded to the book's own range.
        self.assertIn('n >= 1 && n <= total', sw)
        self.assertIn("'/offline/'", sw)
        self.assertIn('ignoreSearch: true', sw)
        # Removing a book stops it from being silently re-kept on open.
        self.assertIn("flag!=='removed'", js)
        self.assertIn("shastralaya-autokeep", js)
        self.assertIn('beforeinstallprompt', js)

    def test_offline_page_offers_chapters_only_for_the_gita(self):
        import build
        books = [{'title': 'Bhagavad Gītā', 'base': '/gita/', 'total': 18, 'group': 'gita', 'lang': 'sa',
                  'chapter_bytes': [1000] * 18, 'bytes': 20000,
                  'sources': [{'url': '/downloads/gita-verses.json', 'label': 'Verses', 'bytes': 5}]},
                 {'title': 'Mukundamālā', 'base': '/works/mukundamala/', 'total': 3, 'group': 'vaishnava', 'lang': 'sa',
                  'chapter_bytes': [], 'bytes': 3000,
                  'sources': [{'url': '/downloads/mukundamala.txt', 'label': 'text file', 'bytes': 7}]}]
        page = build.render_offline(books, 1000)
        self.assertEqual(page.count('data-offline-chapter='), 18)
        self.assertIn('data-base="/works/mukundamala/"', page)
        self.assertIn('not chapters', page)
        self.assertIn('Original source files', page)
        self.assertIn('data-bytes="24000"', page)  # whole library = core + every book
        self.assertEqual(build.human_size(39_427_717), '39 MB')


if __name__ == '__main__':
    unittest.main()
