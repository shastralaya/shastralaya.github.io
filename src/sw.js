/* Śāstrālaya offline reader.
 * - Site assets: served from cache, refreshed in the background.
 * - Pages: a page already kept on this device opens from the device, online
 *   or not. When online, the published page is fetched in the background; if
 *   it differs, the kept copy is replaced and the reader is told the page was
 *   updated, with a Reload button. Pages not kept yet come from the network
 *   first, and every page you open is kept so it can be reread offline.
 * - Books: a reader can keep the whole library, one book, or (where the
 *   text has real chapters) single chapters. Opening a book also keeps it,
 *   unless the reader turns that off. A whole book comes as one pack file,
 *   stored page by page; single chapters are fetched several at a time.
 * - Source files: the exact original files can be kept separately from the
 *   reading copies, one source at a time or all together.
 * - Search indexes: content-addressed file names, so a cached copy is exact.
 * - Kept pages and search indexes are stored gzip-compressed (about a fifth
 *   of their size) and unpacked when read; a page unpacks in well under a
 *   millisecond. Browsers without (De)CompressionStream store them as they are.
 * - Long downloads can be paused at any moment ('pause'); every page kept
 *   so far stays, and a resumed download skips them.
 * No analytics, no third-party requests, nothing leaves the browser.
 */
'use strict';
const VERSION = '__CACHE_VERSION__';
const CORE = `shastralaya-core-${VERSION}`;
const PAGES = 'shastralaya-pages-v1';
const SEARCH = 'shastralaya-search-v1';
const PRECACHE = [
  '/', '/gita/', '/search/', '/sources/', '/offline/', '/404.html', '/manifest.webmanifest',
  '/assets/style.css', '/assets/app.js', '/assets/favicon.svg', '/assets/icon-192.png',
  '/assets/fonts/tiro-devanagari-sanskrit-devanagari-400-normal.woff2',
  '/assets/fonts/eb-garamond-latin-400-normal.woff2',
  '/assets/fonts/eb-garamond-latin-ext-400-normal.woff2',
  '/assets/fonts/cormorant-garamond-latin-400-normal.woff2',
  '/assets/fonts/cormorant-garamond-latin-ext-400-normal.woff2',
  '/assets/fonts/cormorant-garamond-latin-400-italic.woff2',
  '/assets/fonts/cormorant-garamond-latin-ext-400-italic.woff2',
];
const BOOKS = 'shastralaya-books-v1';
const GZ = 'X-Shastralaya-Gzip';
const CAN_GZ = typeof CompressionStream === 'function' && typeof DecompressionStream === 'function';

// Store a response compressed, marked so it is unpacked when read.
async function store(cache, key, response) {
  if (!CAN_GZ || response.headers.get(GZ)) { await cache.put(key, response); return; }
  const type = response.headers.get('Content-Type') || 'text/html; charset=utf-8';
  const blob = await new Response(response.body.pipeThrough(new CompressionStream('gzip'))).blob();
  await cache.put(key, new Response(blob, {headers: {'Content-Type': type, [GZ]: '1'}}));
}
// A stored response as the browser should see it.
function plain(hit) {
  if (!hit || !hit.headers.get(GZ)) return hit;
  return new Response(hit.body.pipeThrough(new DecompressionStream('gzip')),
    {status: 200, headers: {'Content-Type': hit.headers.get('Content-Type') || 'text/html; charset=utf-8'}});
}

// Pausing: every long job notes the pause count when it starts and stops at
// the next page once it changes. What was stored before that stays.
let pauses = 0;
const PAUSED = 'Paused';
function guard() {
  const mine = pauses;
  return () => { if (pauses !== mine) throw new Error(PAUSED); };
}
const SOURCES = 'shastralaya-sources-v1';
const SOURCE_URL = /^\/downloads\/[a-z0-9-]+\.(?:txt|json)$/;
const SEARCH_FILE = /^\/search\/index\/[a-z0-9-]+\.[0-9a-f]{12}\.json$/;
const PAGE_LIMIT = 400;
const PREFS = 'shastralaya-prefs';
const PREFS_URL = '/__shastralaya-prefs.json';
// The reader can turn off keeping pages just because they were read.
let prefs = null;
async function getPrefs() {
  if (prefs) return prefs;
  try {
    const hit = await (await caches.open(PREFS)).match(PREFS_URL);
    prefs = hit ? await hit.json() : {};
  } catch (_) { prefs = {}; }
  return prefs;
}
async function setPrefs(next) {
  prefs = {...(await getPrefs()), ...next};
  await (await caches.open(PREFS)).put(PREFS_URL, new Response(JSON.stringify(prefs), {headers: {'Content-Type': 'application/json'}}));
  if (prefs.keepRead === false) await caches.delete(PAGES);
}
const BOOK_LIMIT = 2000;
const BOOK_BASE = /^\/(?:gita(?:\/[a-z-]+)?|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/;
// A commentary chapter read by the Compare panel (a plain fetch, not a navigation).
const COMMENTARY_PAGE = /^\/gita\/[a-z-]+\/\d+\/$/;

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CORE).then(cache => cache.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith('shastralaya-core-') && key !== CORE) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

async function trim(cacheName, limit) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  for (let i = 0; i < keys.length - limit; i++) await cache.delete(keys[i]);
}

async function networkFirst(request) {
  const cache = await caches.open(PAGES);
  try {
    const response = await fetch(request);
    if (response.ok) {
      if ((await getPrefs()).keepRead !== false) {
        await store(cache, request, response.clone());
        trim(PAGES, PAGE_LIMIT);
      }
      await refreshKept(BOOKS, request, response);
    }
    return response;
  } catch (err) {
    // A search or a shared link may carry ?q=…; the kept page is the same.
    const cached = await cache.match(request) || await caches.match(request) ||
      await caches.match(request, {ignoreSearch: true});
    if (cached) return plain(cached);
    return new Response(
      '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">' +
      '<title>Offline · Śāstrālaya</title><link rel="stylesheet" href="/assets/style.css">' +
      '<main class="page center"><h1 class="cover">You are offline.</h1>' +
      '<p class="note">This page has not been kept on this device yet. Books you have opened before can still be read. ' +
      '<a href="/">Return to the library</a>.</p></main></html>',
      {status: 503, headers: {'Content-Type': 'text/html; charset=utf-8'}});
  }
}

// A page or file the reader chose to keep is refreshed whenever it is read
// online, so a kept copy never lags far behind the published text.
async function refreshKept(cacheName, request, response) {
  const kept = await caches.open(cacheName);
  if (await kept.match(request)) await store(kept, request, response.clone());
}

async function staleWhileRevalidate(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const refresh = fetch(request).then(response => {
    if (response.ok) cache.put(request, response.clone());
    return response;
  }).catch(() => cached);
  return cached || refresh;
}

// The kept copy of a page, from whichever cache holds it: a kept book, a
// recently read page, or the site's own core pages.
const PAGE_CACHES = [BOOKS, PAGES, CORE];
async function keptPage(request) {
  for (const name of PAGE_CACHES) {
    const cache = await caches.open(name);
    const hit = await cache.match(request) || await cache.match(request, {ignoreSearch: true});
    if (hit) return {name, hit};
  }
  return null;
}

// Fetch the published page and, if it differs from the kept copy, replace
// that copy everywhere it is kept. Returns true when the page changed.
async function checkForUpdate(request, kept) {
  let fresh;
  // no-cache: ask the server, so a browser-cached copy is not taken for the
  // published one; an unchanged page costs only a short "not modified" reply.
  try { fresh = await fetch(request.url, {credentials: 'same-origin', cache: 'no-cache'}); }
  catch (_) { return false; }  // Offline: the kept copy is all there is.
  if (!fresh.ok || fresh.redirected) return false;
  const [now, before] = await Promise.all([fresh.clone().text(), plain(kept).text()]);
  if (now === before) return false;
  const key = new URL(request.url); key.search = '';
  for (const name of PAGE_CACHES) {
    const cache = await caches.open(name);
    if (await cache.match(key.href)) await (name === CORE ? cache.put(key.href, fresh.clone()) : store(cache, key.href, fresh.clone()));
  }
  return true;
}

// Tell the open page its text has changed. A page that has just been opened
// may not be ready to listen yet, so look for it a few times.
async function tellUpdated(clientId) {
  for (let i = 0; i < 20 && clientId; i++) {
    const client = await self.clients.get(clientId);
    if (client) { client.postMessage({type: 'page-updated'}); return; }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
}

function keptFirst(event) {
  const request = event.request;
  return keptPage(request).then(found => {
    if (!found) return networkFirst(request);
    // Clone now: the kept copy's body is about to be handed to the browser.
    const check = checkForUpdate(request, found.hit.clone()).then(changed => {
      // Only a page the reader opened gets the notice; the Compare panel
      // simply shows the new text next time it is opened.
      if (changed && request.mode === 'navigate') return tellUpdated(event.resultingClientId || event.clientId);
    });
    event.waitUntil(check);
    return plain(found.hit);
  });
}

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.mode === 'navigate' || COMMENTARY_PAGE.test(url.pathname)) {
    event.respondWith(keptFirst(event));
  } else if (SOURCE_URL.test(url.pathname)) {
    event.respondWith(fetch(request).then(async response => {
      if (response.ok) await refreshKept(SOURCES, url.pathname, response);
      return response;
    }).catch(async () => (await caches.open(SOURCES).then(c => c.match(url.pathname))) || Response.error()));
  } else if (SEARCH_FILE.test(url.pathname)) {
    event.respondWith(caches.open(SEARCH).then(async cache =>
      plain(await cache.match(request)) || fetch(request).then(async response => {
        if (response.ok) await store(cache, request, response.clone());
        return response;
      })));
  } else if (url.pathname === '/search/index.json' || url.pathname === '/search/overview.json') {
    // Must match the current shard names, so prefer the network.
    event.respondWith(caches.open(SEARCH).then(cache => fetch(request).then(async response => {
      if (response.ok) await store(cache, request, response.clone());
      return response;
    }).catch(async () => plain(await cache.match(request)) || Response.error())));
  } else if (url.pathname.startsWith('/assets/')) {
    event.respondWith(staleWhileRevalidate(request, CORE));
  }
});

// Keeping and removing. The page asks for one book (or some of its chapters)
// or one source file at a time and waits for the answer, so a long run, such
// as the whole library, is many short jobs: each finishes or stops cleanly,
// and pages already kept are skipped, so a stopped run simply resumes.
function bookUrls(base, total, pages) {
  const urls = [];
  if (!pages) urls.push(base);
  for (const n of pages || Array.from({length: total}, (_, i) => i + 1)) urls.push(`${base}${n}/`);
  return urls;
}

async function searchFileFor(base) {
  try {
    // Keep the current list too, so search works with no connection.
    const response = await fetch('/search/index.json');
    if (response.ok) await (await caches.open(SEARCH)).put('/search/index.json', response.clone());
    const list = await response.json();
    const entry = Array.isArray(list) && list.find(book => book && book.base === base);
    return entry && SEARCH_FILE.test(entry.file) ? entry.file : null;
  } catch (_) { return null; }
}

async function keep(cacheName, url) {
  const cache = await caches.open(cacheName);
  if (await cache.match(url)) return;
  const seen = await caches.match(url);
  if (seen) { await cache.put(url, seen); return; }
  const response = await fetch(url, {credentials: 'same-origin'});
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  // Source files stay exactly as they are; pages and indexes are compressed.
  await (cacheName === SOURCES ? cache.put(url, response) : store(cache, url, response));
}

// Packs: each book (and each work with several versions) comes as a few
// pack files of about 1 MB. A pack is one JSON header line naming its pages
// and their byte lengths, then each page as its own gzip member. Pages are
// stored exactly as they arrive, still compressed, each as its own page, so
// chapter-by-chapter keeping and removing work as before. A pack whose pages
// are all kept already is skipped, so a paused download loses at most one.
const PACK_FILE = /^\/packs\/[a-z0-9-]+\.\d+\.[0-9a-f]{12}\.pack$/;
async function packIndex() {
  try {
    const response = await fetch('/packs/index.json', {cache: 'no-cache'});
    return response.ok ? await response.json() : null;
  } catch (_) { return null; }
}

async function keptSet(cache) {
  return new Set((await cache.keys()).map(r => new URL(r.url).pathname));
}

async function unpackPart(part, expected, cache, onPage, alive) {
  if (!part || !PACK_FILE.test(part.file)) throw new Error('No pack');
  const response = await fetch(part.file);
  if (!response.ok) throw new Error(`${part.file}: ${response.status}`);
  const bytes = new Uint8Array(await response.arrayBuffer());
  alive();
  const cut = bytes.indexOf(10);
  const head = JSON.parse(new TextDecoder().decode(bytes.subarray(0, cut)));
  if (head.pack !== 2 || !Array.isArray(head.pages) || head.pages.length !== expected.length) throw new Error('Not a pack');
  let at = cut + 1;
  const pages = [];
  for (let i = 0; i < head.pages.length; i++) {
    const [url, length] = head.pages[i];
    if (url !== expected[i] || !Number.isSafeInteger(length) || at + length > bytes.length) throw new Error('Unexpected page in pack');
    pages.push([url, at, length]);
    at += length;
  }
  if (at !== bytes.length) throw new Error('The download was cut short');
  // Every page of the part is stored at once rather than one after another.
  await Promise.all(pages.map(async ([url, from, length]) => {
    await cache.put(url, new Response(bytes.slice(from, from + length), {headers: {'Content-Type': 'text/html; charset=utf-8', [GZ]: '1'}}));
    onPage(url);
  }));
  alive();
}

const PART_LANES = 6;
// Which pack parts the kept pages came from. Part names carry a hash of
// their pages, so a part whose name is not listed here holds pages that were
// published since (a book re-divided into chapters, say): its pages are
// fetched again even though a page of the same address is already kept.
const PACKMETA = 'shastralaya-packmeta-v1';
const META_URL = '/__kept-parts';
let partsMemo = null;
let partsWrite = Promise.resolve();
async function keptParts() {
  if (!partsMemo) {
    try {
      const hit = await (await caches.open(PACKMETA)).match(META_URL);
      partsMemo = new Set(hit ? await hit.json() : []);
    } catch (_) { partsMemo = new Set(); }
  }
  return partsMemo;
}
function markPart(file) {
  partsMemo.add(file);
  partsWrite = partsWrite.then(async () => (await caches.open(PACKMETA)).put(META_URL,
    new Response(JSON.stringify([...partsMemo]), {headers: {'Content-Type': 'application/json'}}))).catch(() => {});
  return partsWrite;
}
// Pages of a pack entry that are kept but out of date.
function staleUrls(entry, urls, current) {
  const stale = new Set();
  for (const part of entry.parts || []) {
    if (current.has(part.file)) continue;
    for (const u of urls.slice(part.first, part.first + part.count)) stale.add(u);
  }
  return stale;
}

async function savePacked(entry, urls, progress, alive) {
  // Without (de)compression in this browser, pages come one by one instead.
  if (!CAN_GZ) throw new Error('No gzip support');
  if (!entry || !Array.isArray(entry.parts) || entry.pages !== urls.length) throw new Error('No pack');
  const cache = await caches.open(BOOKS);
  const current = await keptParts();
  const kept = await keptSet(cache);
  for (const u of staleUrls(entry, urls, current)) kept.delete(u);
  let done = urls.filter(u => kept.has(u)).length;
  progress?.(done, urls.length);
  const todo = [];
  for (const part of entry.parts) {
    const slice = urls.slice(part.first, part.first + part.count);
    if (slice.length !== part.count) throw new Error('Not a pack');
    if (!slice.every(u => kept.has(u))) todo.push([part, slice]);
    else if (!current.has(part.file)) markPart(part.file);
  }
  // Several parts download side by side, so a big book fills the connection
  // instead of waiting for each part in turn.
  let next = 0;
  const lane = async () => {
    while (next < todo.length) {
      alive();
      const [part, slice] = todo[next++];
      await unpackPart(part, slice, cache, url => { if (!kept.has(url)) { kept.add(url); progress?.(++done, urls.length); } }, alive);
      await markPart(part.file);
    }
  };
  await Promise.all(Array.from({length: Math.min(PART_LANES, todo.length)}, lane));
}

// Pages not in a pack (single chapters, or an old pack list) are fetched
// several at a time, never fewer because the connection looks slow.
async function keepMany(urls, progress, alive = () => {}, lanes = 8) {
  let next = 0, done = 0;
  const lane = async () => {
    while (next < urls.length) {
      alive();
      const url = urls[next++];
      await keep(BOOKS, url);
      progress?.(++done, urls.length);
    }
  };
  await Promise.all(Array.from({length: Math.max(1, Math.min(Math.max(lanes, 8), 12, urls.length))}, lane));
}

async function keepSearch(base) {
  const file = await searchFileFor(base);
  if (file) await keep(SEARCH, file);
}

const fatal = err => err && (err.message === PAUSED || /quota/i.test(String((err.name || '') + err.message)));

async function saveBook(base, total, pages, progress, lanes) {
  const alive = guard();
  const urls = bookUrls(base, total, pages);
  let packed = false;
  if (!pages) {
    const index = await packIndex();
    const entry = index?.books?.[base];
    if (entry && entry.pages === urls.length) {
      try { await savePacked(entry, urls, progress, alive); packed = true; }
      catch (err) { if (fatal(err)) throw err; }
    }
  }
  alive();
  if (!packed) await keepMany(urls, progress, alive, lanes);
  if (!pages) {
    // Pages past the book's end belong to an older division of it.
    const cache = await caches.open(BOOKS);
    for (const r of await cache.keys()) {
      const path = new URL(r.url).pathname;
      if (!path.startsWith(base)) continue;
      const n = /^(\d+)\/$/.exec(path.slice(base.length));
      if (n && Number(n[1]) > total) await cache.delete(r);
    }
  }
  // A whole book also brings its search index (Sanskrit texts only).
  if (!pages) await keepSearch(base);
}

// Every version of one work in one download (the Gītā and its explanations).
async function saveWork(work, totals, progress) {
  const alive = guard();
  const index = await packIndex();
  const entry = index?.works?.[work];
  if (!entry || !Array.isArray(entry.bases) || !entry.bases.every(b => typeof b === 'string' && BOOK_BASE.test(b) && Number.isSafeInteger(totals?.[b]))) throw new Error('No pack for this work');
  await savePacked(entry, entry.bases.flatMap(b => bookUrls(b, totals[b])), progress, alive);
  for (const base of entry.bases) await keepSearch(base);
  return {bases: entry.bases};
}

async function removeBook(base, total, pages) {
  const books = await caches.open(BOOKS);
  const recent = await caches.open(PAGES);
  for (const url of bookUrls(base, total, pages)) {
    await books.delete(url);
    await recent.delete(url);
  }
  if (!pages) {
    const file = await searchFileFor(base);
    if (file) await (await caches.open(SEARCH)).delete(file);
  }
}

async function status(books, sources) {
  const cache = await caches.open(BOOKS);
  const kept = new Set((await cache.keys()).map(r => new URL(r.url).pathname));
  const result = {books: {}, sources: {}};
  // Kept pages that a newer release replaced do not count as kept.
  const index = navigator.onLine === false ? null : await packIndex();
  const current = index ? await keptParts() : null;
  // Pages a current part brought, whether it came with the book alone or
  // with its whole work (the Gītā and its explanations come as one).
  const fresh = new Set();
  if (index) {
    const totals = Object.fromEntries(books.map(b => [b.base, b.total]));
    const note = (entry, urls) => { for (const part of entry.parts || []) if (current.has(part.file)) for (const u of urls.slice(part.first, part.first + part.count)) fresh.add(u); };
    for (const {base, total} of books) if (index.books?.[base]) note(index.books[base], bookUrls(base, total));
    for (const entry of Object.values(index.works || {}))
      if (Array.isArray(entry.bases) && entry.bases.every(b => Number.isSafeInteger(totals[b]))) note(entry, entry.bases.flatMap(b => bookUrls(b, totals[b])));
  }
  for (const {base, total} of books) {
    const entry = index?.books?.[base];
    if (entry && Array.isArray(entry.parts) && entry.pages === total + 1)
      for (const u of staleUrls(entry, bookUrls(base, total), current)) if (!fresh.has(u)) kept.delete(u);
    const have = [];
    if (kept.has(base)) have.push(0);
    for (let n = 1; n <= total; n++) if (kept.has(`${base}${n}/`)) have.push(n);
    result.books[base] = have;
  }
  const files = await caches.open(SOURCES);
  for (const url of sources) result.sources[url] = Boolean(await files.match(url));
  return result;
}

function validBook(data) {
  const total = Number(data.total);
  if (typeof data.base !== 'string' || !BOOK_BASE.test(data.base)) return null;
  if (!Number.isSafeInteger(total) || total < 1 || total > BOOK_LIMIT) return null;
  let pages = null;
  if (data.pages !== undefined) {
    if (!Array.isArray(data.pages) || !data.pages.length || data.pages.length > total) return null;
    if (!data.pages.every(n => Number.isSafeInteger(n) && n >= 1 && n <= total)) return null;
    pages = [...new Set(data.pages)];
  }
  return {base: data.base, total, pages};
}

async function handle(data, port) {
  const progress = (done, of) => port?.postMessage({type: 'progress', done, of});
  if (data.type === 'save-book' || data.type === 'remove-book') {
    const book = validBook(data);
    if (!book) throw new Error('Not a book in this library');
    if (data.type === 'save-book') await saveBook(book.base, book.total, book.pages, progress, Number(data.lanes) || 8);
    else await removeBook(book.base, book.total, book.pages);
  } else if (data.type === 'save-work') {
    if (typeof data.work !== 'string' || !/^[a-z-]+$/.test(data.work)) throw new Error('Not a work in this library');
    const totals = {};
    for (const b of Array.isArray(data.books) ? data.books.map(validBook).filter(Boolean) : []) totals[b.base] = b.total;
    return saveWork(data.work, totals, progress);
  } else if (data.type === 'pause') {
    pauses++;
  } else if (data.type === 'save-source' || data.type === 'remove-source') {
    if (typeof data.url !== 'string' || !SOURCE_URL.test(data.url)) throw new Error('Not a source file');
    if (data.type === 'save-source') await keep(SOURCES, data.url);
    else await (await caches.open(SOURCES)).delete(data.url);
  } else if (data.type === 'clear-reading') {
    // Everything kept for reading: whole books, chapters, read pages, search.
    for (const name of [BOOKS, PAGES, SEARCH, PACKMETA]) await caches.delete(name);
    partsMemo = null;
  } else if (data.type === 'clear-sources') {
    await caches.delete(SOURCES);
  } else if (data.type === 'set-prefs') {
    await setPrefs({keepRead: data.keepRead !== false});
  } else if (data.type === 'get-prefs') {
    return {keepRead: (await getPrefs()).keepRead !== false};
  } else if (data.type === 'status') {
    const books = (Array.isArray(data.books) ? data.books : []).map(validBook).filter(Boolean).slice(0, 100);
    const sources = (Array.isArray(data.sources) ? data.sources : []).filter(u => typeof u === 'string' && SOURCE_URL.test(u)).slice(0, 100);
    return status(books, sources);
  } else {
    throw new Error('Unknown request');
  }
  return {};
}

self.addEventListener('message', event => {
  const data = event.data || {};
  const port = event.ports && event.ports[0];
  event.waitUntil(handle(data, port).then(
    result => port?.postMessage({type: 'done', ok: true, ...result}),
    err => port?.postMessage({type: 'done', ok: false, error: String(err && err.message || err)})));
});
