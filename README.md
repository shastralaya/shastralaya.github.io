# Śāstrālaya

A **free, text-first Sanskrit reading library** at **https://shastralaya.github.io/**. Built as a static site for GitHub Pages. No VPS, subscription, paid domain, database, analytics, advertisements, PDF scans or personal portfolio is required.

## V1.3 collection (after successful publication)

- One Sanskrit **Bhagavad Gītā** digital edition (18 chapters, 701 verse records; pinned to `gita/gita`).
- **Twenty-one Sanskrit IAST digital editions** from the GRETIL-derived corpus, including the original twelve: Brahmabindūpaniṣad, Kaivalyopaniṣad, Kaṭhopaniṣad, Śvetāśvataropaniṣad, Brahmasūtra, Pātañjalayogasūtra, Mukundamālā, Gītagovinda, Bhāgavatapurāṇa, Brahmasaṃhitā (only chapter 5, with Jīva Gosvāmī commentary), Bhaktirasāmṛtasindhu and Laghubhāgavatāmṛta.
- **Nine newly added Sanskrit source editions:** Īśopaniṣad with commentary attributed to Śaṅkara (unproofread commentary), Māṇḍūkyakārikā, Bhagavad Gītā with four named commentaries, Rāmānuja’s Gītābhāṣya, Haribhaktivilāsa (only sections 1–11), Haṃsadūta, Ujjvalanīlamaṇi, Nādabindūpaniṣad, and Garbhopaniṣad. All are individually attributed digital witnesses, not certified collations.
- **One entry per work.** The Bhagavad Gītā opens once; inside it the reader chooses how to read it: Sanskrit only, Swami Swarupananda's English, A. Mahadeva Sastri's English of every verse with Śaṅkara's commentary (Mysore, 1901), or one of 13 classical Sanskrit commentaries (Śaṅkara, Rāmānuja, Madhva, Śrīdhara, Madhusūdana and others, from the same pinned gita/gita data). Tapping a verse number compares what each commentary says on that śloka. The choice is remembered. The Īśa and Kaṭha Upaniṣads offer Paramananda's English the same way. Modern English/Hindi translations in that data are copyrighted and are never published.
- **English translations by teachers of living traditions** (not literal or academic renderings): Swami Swarupananda's Bhagavad Gītā with commentary (Advaita Ashrama, 1909; Git-pinned) and Swami Paramananda's selected Upaniṣads (Project Gutenberg 3283). Word-for-word and academic translations (Arnold, Johnston, Thibaut, Dutt, Cowell and Gough, Montriou and Röer) were removed on 2026-12-05. Since 2026-12-05 also, inside each work: Gaṅgānātha Jhā's Manusmṛti with Medhātithi's bhāṣya; Swami Vijñānānanda's Devī Bhāgavatam; Nandalal Sinha's Vaiśeṣika Sūtras; Rāma Prasāda (with Vyāsa and Vācaspati) and Swami Vivekananda on the Yoga Sūtras; Kaviratna's Caraka and Bhishagratna's Suśruta (the chapters the digital text carries); Shamasastry's Arthaśāstra; and Śaṅkara's and Madhva's Upaniṣad commentaries in the English of S. Sitarama Sastri, M. Hiriyanna, A. Mahadeva Sastri and Srisa Chandra Vasu. All were published before 1931. English leads: a work with English opens on its first English version, and the Sanskrit e-texts are other choices in the same picker.
- **Offline downloads** can be paused and resumed at any time, even after the browser is closed: the books still to keep are listed in `localStorage` (`shastralaya-downloads`), and a running download carries on from any page of the site. Each book comes as pack files of about 1 MB (`/packs/*.pack`: a JSON header line, then each page as its own gzip member), up to twelve files at a time over all books, and a pause ends them at once: every page that has arrived stays, and only the files that were still arriving are fetched again. Progress is counted in bytes, because pages differ a great deal in size. Pages and search indexes are stored gzip-compressed on the device and unpacked when read (the whole library is about 141 MB to download and keep). The number of files at once does not drop on slow connections or with data saver.
- **Books are found by everyday name** ("shiva purana", "laws of manu"). `names.json` holds one plain-letter `name` per work, and optional `also` names; the build refuses a work without one. Names appear in search, in the titles and descriptions of contents pages, and under a book's own title. They never replace the edition's title.
- **The English translations are searched by whole word** and shown apart from the Sanskrit, which is searched by letters, so "duty" does not mix with *dūtyam*. `/search/english.json` says which translations hold a word. File wrappers, publishers' forewords (`TEXT_STARTS` in `build.py`) and Project Gutenberg notices are left out. A result names the book, page and translator, never a matching Sanskrit verse.
- **Searching all texts** first reads `/search/overview.json` (one bit per text for every two- or three-letter run of folded text), so only texts that can contain the query are opened; `check.py` verifies it never rules out a text that has the words. Results past 60 wait behind “Show more” instead of the search stopping.
- **vishvAsa extraction** (`scripts/vishvasa.py`, `segments: "blocks"` in `sources.json`). The vishvAsa files hold many commentaries and translations per verse, some copyrighted and some machine-made, and the repositories state no licence. Each entry names the `<details>` blocks to take (`extract.keep`, usually the `मूलम्` Sanskrit plus one translator). Only those lines are published, whole and unchanged, in file order; everything else is left out entirely, not hidden. The joined lines are the entry's download, and its pages replay them byte for byte (`check.py`). Every source file is still pinned by commit and Git blob SHA-1.

**These are 30 source-attributed edition entries, not 30 critically collated bilingual works.** Where English and Sanskrit cover the same work, named companion links connect them at work or section scope without pretending to provide validated verse alignment. The English and Sanskrit records aren't silently aligned, and a technical *reading page* is not passed off as a traditional chapter. SARIT manuscripts that require further editorial decisions remain excluded.

## Reader experience

- Home shelves: works to read in English first, then every work by subject, with Sanskrit-only works marked.
- HTML readers with original book landing pages, readable paragraphs, finite ~8.5k-character reading pages, grouped indexes, numeric page jumps and previous/next links. The original TXT stays available as an archival download, **not** the primary reader.
- Sanskrit Gītā: actual chapters and numbered, copyable verses. Other Sanskrit witnesses: source-faithful IAST text with source-line anchors; readable segments are clearly marked as technical divisions.
- Font size and line-layout choices, focus mode (Escape to exit), reading-width toggle, a subtle scroll-progress line and a locally stored "continue reading" link. Pothi design: palm-leaf daylight and candlelit dark themes, which respect OS preference until manually overridden. Gītā chapters offer an optional "One leaf" mode (one verse at a time; ← → / Space / swipe).
- Responsive layouts for 320px phones through large desktops; no external JS or font services.
- Offline: an **Offline** page (the arrow at the top of every page, and the Aa menu on reading pages) keeps the whole library, single books, or single Gītā chapters on the device, and, as a separate choice, the exact original source files, one source or all. It states each size. Opening a book still keeps it automatically unless turned off. Only the Gītā offers single chapters; other texts' reading pages are technical divisions, so they are kept whole. The site installs as an app (web manifest + service worker; "Install" button where the browser offers one).
- Search: books by name, whole words in the English translations, exact Gītā verse references, and the original text lines of the published IAST corpus.

## Source, provenance and reuse

- The Gītā data are taken only from the pinned `gita/gita` revision and their complete Git blob hashes are validated. This identifies a digital source; it is not a claim of universal recension agreement or independent manual collation.
- The IAST files (over three hundred, grouped into works on thirteen shelves in `sources.json`: each entry names its `shelf`, and an entry that is another version or commentary of a work names that work's slug as `work`) come from `tokushige-koyasan/gretil-corpus`, pinned at Git revision `b724739ac7dcdec4d81f76b38bd478f84875242f`, with **file size and Git blob SHA-1 verification for each file**. The derived plain-text corpus is attributed to GRETIL/SUB Göttingen, INDOLOGY/GRETIL-mirror, and the extractor. The digital texts carry **CC BY-NC-SA 4.0** notices and require attribution, non-commercial use and ShareAlike. This does not automatically license every modern scholarly edition that may underlie a transcription. Where the source record refers to a modern print or contains editorial material, the actual witness and any rights issues remain explicitly noted. See `sources.json` and each site's Sources section.
- Each IAST page is read verse by verse where the e-text marks its verses. Shared rules in `scripts/gretil.py` find the references, chapters, headings, colophons and word-split second copies; `gretil-layouts.json` adds, per text, how that e-text writes its references and chapter names, and which of its own marks to quiet or hide. Lines of verse each start on a new line and, on a narrow screen, wrap with a hanging indent; prose commentary flows as paragraphs; e-texts that join words with '.' get break points so a phone wraps between words. These settings change only the display: every source line is still published byte for byte, and `scripts/check.py` replays them.
- English sources are complete Project Gutenberg **source files**, downloaded by their individual IDs with trusted HTTPS and validated for identity/closing license, or Git-hosted files pinned by commit and Git blob SHA-1 (joined in order, byte for byte). Their exact downloaded bytes are retained, including any BOM or CRLF. No modern translations are imported. Project Gutenberg trademark and text notices remain with their originals.
- Manuscript/printed text identity, source byte integrity, correctness of transcription, translation fidelity and redistribution rights are **different questions**. Checksums prove identity of downloads, not textual infallibility. Never silently merge editions or fill missing verses.

## Continuous publishing

GitHub Actions runs on pushes to `main` and on manual dispatch:

1. Unit/regression tests.
2. Download full original source files over verified HTTPS and validate hashes, IDs, notices and declared limits.
3. Build every HTML reader and original download in `_site`.
4. Validate all navigation links and source-line round trips; reject a missing or modified passage.
5. Publish via `actions/deploy-pages`, then **probe the live homepage plus representative Sanskrit and English reading pages**. A rendered README accidentally published instead of the library now fails this live check.

Use V1.3’s `PUSH-UPDATE.ps1` to update a clean checkout at the pinned V1.2.1 Git baseline `5b5c6a9f1cd78e1fd406b64796acd7e67ad40589`. For later development:

```powershell
Set-Location "$HOME\Programs\My_Programs\shastralaya"
py -3 -m unittest discover -s tests -v
git status --short
git add .
git commit -m "Improve Śāstrālaya"
git push origin main
```

The original `Anubhab-Dey/home` portfolio repo and VPS remain separate. Creating and updating Śāstrālaya does not automatically disable the old portfolio; removing it is a separate, domain-scoped operation that must not disrupt unrelated VPS services.

## Limits

GitHub Pages has size, bandwidth and appropriate-use constraints, which must be checked before expanding the library further. The design is deliberately text-only and requires no server APIs. Verify current limits in GitHub's documentation before large imports.

`docs/CCL.md` records decisions, tests, errors, inherited limitations and handoff. The site and its sources are not claimed public domain merely because the GitHub repository is public; each text's individual licence must be honored.


## V1.2.1 portability guard

The first V1.2 PowerShell run stopped before commit because the test's own
text-mode restoration changed UTF-8 HTML newlines on Windows. The generator
already used binary writes and did not need alteration. V1.2.1 corrects the
test to tamper and restore exact bytes and adds a real Windows Python 3.14
GitHub Actions test as a prerequisite to the Ubuntu publish job. The original
source-integrity validation remains strict.

The deploy job also checks out the repository and sets up Python before
executing its live-site verification script. Each Actions job runs in its own
workspace, so this is a mandatory deployment dependency.


## Reading navigation (November 2026)

Every paged English and IAST Sanskrit book now has a **left-side page list**
with the current page marked. The Bhagavad Gītā chapter reader uses the same
navigation for its 18 chapters. On small screens the list is tucked into a
closed-by-default **Pages** disclosure so reading remains the priority.

Use **Left Arrow** for the previous reading page/chapter and **Right Arrow**
for the next. The shortcut is deliberately disabled when a form control,
button, link, select menu, editable region or selection is active, when
modifier keys are held, and at the first/last page. Normal Previous/Next
links remain usable without JavaScript. On long works, the page list shows
20 at a time and a range selector changes which twenty are visible; the
original source and technical page boundaries are unchanged.

The navigation does not claim that technical reading pages are traditional
chapters, nor change the edition, translation, source lines, or downloads.


## V1.4 reading, search and sharing improvements (December 2026)

- **Phones:** the site header scrolls away and the reading toolbar sits at the
  very top as one compact row, so it never overlaps the text. The brand
  tagline is at least 11px (hidden below 360px).
- **Search:** the single ~7 MB `library.json` is replaced by a small
  `search/index.json` list plus one compact, content-addressed index per text
  (`search/index/<id>.<hash>.json`), downloaded only when that text is
  searched. A "Search in" selector narrows the search to one text, and
  `?q=` / `&book=` URLs are shareable. Latin typing finds Devanagari Gītā
  verses (with or without diacritics, e.g. `karmanye`, `dharmakshetre`), and
  Devanagari typing finds IAST works.
- **Gītā:** a quiet IAST line under each verse (shown by default, can be
  hidden from the options button, labelled as machine transliteration by
  `scripts/translit.py`). The Devanagari source is unchanged and remains the
  text that `check.py` verifies.
- **Fonts (Rubric design):** Tiro Devanagari Sanskrit (Devanagari subset),
  EB Garamond (Latin + Latin Extended for IAST and English) and Cormorant
  Garamond (display lines), all SIL OFL 1.1, self-hosted in
  `src/assets/fonts/` with their licences (`OFL-*.txt`).
- **Offline:** opening a book asks the service worker to keep the whole book
  (pages and search index), one request at a time; skipped when the browser
  asks to save data.
- **Home:** a masthead, the first Gītā verse as a frontispiece (it becomes
  "Continue …" for the last book opened in this browser, in the version it was
  read in), a "Read in English" shelf with every work that has English, and
  subject shelves (a browsing aid, not a claim about school or lineage) where
  works without English are marked "Sanskrit only".
- **Bookmarks:** "Bookmark" in a reading page's options keeps the spot at the
  top of the screen, the same place "Continue" uses, until it is removed. The
  header icon opens `/bookmarks/` (`noindex`, kept offline). They live only in
  `localStorage` (`shastralaya-bookmarks`). Each keeps the letters found at its
  spot, so if the text has moved the page looks for them, and says so if they
  are gone. Collections the reader names are kept apart
  (`shastralaya-collections`), so deleting one leaves its bookmarks, and a
  bookmark can be in several. "Save a backup" writes both to one JSON file;
  restoring it only adds, never deletes. `app.js` adds the icon and the button, so reading pages, and the
  copies readers keep, are unchanged.
- **Reader controls:** no toolbars or sidebars. Text size, IAST, One leaf,
  original line breaks and the book's links sit behind one options button in
  the header; toggles keep fixed labels and use `aria-pressed`. The page list
  and numeric page jump live on each book's contents page.
- **Sharing/SEO:** Open Graph + Twitter cards (`assets/og-image.png`, linked with a content-hash `?v=` so chat apps refetch it when it changes),
  schema.org `WebSite`/`Book` JSON-LD, `lang="sa-Latn"` on IAST titles, and
  sitemap `<lastmod>` from the published commit date.
- **404 page** with search and library links (`noindex`).
- **Offline reading:** `sw.js` (same-origin GET only, no third parties) keeps
  every page you open for offline rereading; a web app manifest allows
  installing the library.
