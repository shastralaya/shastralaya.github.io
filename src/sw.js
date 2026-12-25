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
 *   so far stays, and a resumed download carries on from them.
 * No analytics, no third-party requests, nothing leaves the browser.
 */
'use strict';
const VERSION = '__CACHE_VERSION__';
const CORE = `shastralaya-core-${VERSION}`;
const PAGES = 'shastralaya-pages-v1';
const SEARCH = 'shastralaya-search-v1';
const PRECACHE = [
  '/', '/gita/', '/search/', '/sources/', '/offline/', '/bookmarks/', '/404.html', '/manifest.webmanifest',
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

// Pausing: every long job holds the stop signal that was current when it
// started. Pausing fires it, which ends the job's open requests at once and
// stops it before its next step. What was stored before that stays.
const PAUSED = 'Paused';
let stopping = new AbortController();
function stopJobs() { underway.clear(); stopping.abort(); stopping = new AbortController(); }
function guard() {
  const {signal} = stopping;
  const alive = () => { if (signal.aborted) throw new Error(PAUSED); };
  alive.signal = signal;
  return alive;
}
const always = () => {};  // For work that pausing does not stop.

// Whole books being kept now. A download carries on in the worker when the
// reader moves to another page; the new page asks for the same books, and
// joins what is under way instead of fetching it a second time.
const underway = new Map();
function join(key, progress, start) {
  let job = underway.get(key);
  if (!job) {
    job = {told: new Set(), last: null};
    const tell = (...args) => { job.last = args; for (const f of job.told) f(...args); };
    const mine = job;
    job.work = start(tell).finally(() => { if (underway.get(key) === mine) underway.delete(key); });
    underway.set(key, job);
  }
  job.told.add(progress);
  if (job.last) progress(...job.last);
  return job.work;
}

// Book files come this many at a time over everything being kept, so many
// small books fill the connection and big ones do not crowd it.
const FILE_LANES = 12;
let filesOpen = 0;
const fileQueue = [];
async function inLane(alive, job) {
  if (filesOpen >= FILE_LANES) await new Promise(resolve => fileQueue.push(resolve));
  else filesOpen++;
  try { alive(); return await job(); }
  finally { const next = fileQueue.shift(); next ? next() : filesOpen--; }
}
// A connection that goes quiet is given up after this long and tried again,
// so one stuck request cannot hold a whole download still.
const STALL_MS = 20000;
const STALLED = 'The connection stalled';
async function fetchLive(url, onChunk, init = {}, alive = always) {
  const ctrl = new AbortController();
  const stop = () => ctrl.abort();
  alive.signal?.addEventListener('abort', stop);
  let timer = 0;
  const arm = () => { clearTimeout(timer); timer = setTimeout(() => ctrl.abort(), STALL_MS); };
  arm();
  try {
    const response = await fetch(url, {credentials: 'same-origin', ...init, signal: ctrl.signal});
    if (!response.ok) throw new Error(`${url}: ${response.status}`);
    // Small files are gathered and handed back whole. The limit is on
    // silence, not on the whole file: a slow file that still moves is fine.
    const gathered = onChunk ? null : [];
    const reader = response.body.getReader();
    try {
      for (;;) {
        arm();
        const {done, value} = await reader.read();
        clearTimeout(timer);
        if (done) break;
        if (gathered) gathered.push(value); else await onChunk(value);
      }
    } catch (err) { reader.cancel().catch(() => {}); throw err; }
    return gathered ? new Response(new Blob(gathered), {headers: {'Content-Type': response.headers.get('Content-Type') || 'application/octet-stream'}}) : response;
  } catch (err) {
    alive();
    if (ctrl.signal.aborted && !(err && err.message === PAUSED)) throw new Error(STALLED);
    throw err;
  } finally {
    clearTimeout(timer);
    alive.signal?.removeEventListener('abort', stop);
  }
}
const SOURCES = 'shastralaya-sources-v1';
const SOURCE_URL = /^\/downloads\/[a-z0-9-]+\.(?:txt|json)$/;
// What the search page reads before any one book's index.
const SEARCH_LISTS = ['/search/index.json', '/search/overview.json', '/search/english.json'];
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
  } else if (SEARCH_LISTS.includes(url.pathname)) {
    // Must match the current shard names, so prefer the network.
    if (url.pathname === '/search/index.json') event.waitUntil(catchUpSearch());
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

// Lists fetched once and reused for a short while, so a download of three
// hundred books does not ask for the same list three hundred times.
function memoFetch(load, ttl = 30000) {
  let memo = null, at = 0;
  return () => {
    if (!memo || Date.now() - at > ttl) {
      at = Date.now();
      memo = load().then(v => { if (v == null) memo = null; return v; }, () => { memo = null; return null; });
    }
    return memo;
  };
}
let listsFor = null;  // The index list whose companion lists were last kept.
const searchList = memoFetch(async () => {
  const response = await fetchLive('/search/index.json');
  // Keep the current lists too, so search works with no connection.
  const cache = await caches.open(SEARCH);
  await store(cache, '/search/index.json', response.clone());
  const text = await response.text();
  if (text !== listsFor) {
    const kept = await Promise.all(SEARCH_LISTS.slice(1).map(async url => {
      try { await store(cache, url, await fetchLive(url)); return true; } catch (_) { return false; }
    }));
    if (kept.every(Boolean)) listsFor = text;
  }
  const list = JSON.parse(text);
  return Array.isArray(list) ? list : null;
});
async function searchFileFor(base) {
  const list = await searchList();
  const entry = list && list.find(book => book && book.base === base);
  return entry && SEARCH_FILE.test(entry.file) ? entry.file : null;
}

async function keep(cacheName, url, alive = always) {
  const cache = await caches.open(cacheName);
  if (await cache.match(url)) return;
  const seen = await caches.match(url);
  if (seen) { await cache.put(url, seen); return; }
  const response = await inLane(alive, () => fetchLive(url, null, {}, alive));
  // Source files stay exactly as they are; pages and indexes are compressed.
  await (cacheName === SOURCES ? cache.put(url, response) : store(cache, url, response));
  if (cacheName === BOOKS) noteKept(url, true);
}

// Packs: each book (and each work with several versions) comes as a few
// pack files of about 1 MB. A pack is one JSON header line naming its pages
// and their byte lengths, then each page as its own gzip member. Pages are
// stored exactly as they arrive, still compressed, each as its own page, so
// chapter-by-chapter keeping and removing work as before. A pack whose pages
// are all kept already is skipped, so a paused download loses at most one.
const PACK_FILE = /^\/packs\/[a-z0-9-]+\.\d+\.[0-9a-f]{12}\.pack$/;
const packIndex = memoFetch(async () => (await fetchLive('/packs/index.json', null, {cache: 'no-cache'})).json());

// Which pages the BOOKS cache holds, listed once and then kept up to date as
// pages are added and removed. Listing tens of thousands of kept pages for
// every book made a long download slower and slower the more it had kept.
// Listed afresh after a minute, in case the browser cleared storage itself.
let booksMemo = null, booksAt = 0;
function booksKept() {
  if (!booksMemo || Date.now() - booksAt > 60000) {
    booksAt = Date.now();
    booksMemo = caches.open(BOOKS).then(c => c.keys()).then(keys => new Set(keys.map(r => new URL(r.url).pathname)));
    booksMemo.catch(() => { booksMemo = null; });
  }
  return booksMemo;
}
function noteKept(url, on) {
  booksMemo?.then(set => { on ? set.add(url) : set.delete(url); }, () => {});
}
async function keptSet() { return new Set(await booksKept()); }

// A part is read as it arrives and each page is stored as soon as all of it
// is in, so progress moves page by page and a slow connection never looks
// stuck while a whole part downloads.
async function unpackPart(part, expected, cache, onPage, alive) {
  if (!part || !PACK_FILE.test(part.file)) throw new Error('No pack');
  let pending = new Uint8Array(0), head = null, i = 0;
  const writes = [];
  const take = n => { const out = pending.slice(0, n); pending = pending.subarray(n); return out; };
  await inLane(alive, () => fetchLive(part.file, async chunk => {
    alive();
    const joined = new Uint8Array(pending.length + chunk.length);
    joined.set(pending); joined.set(chunk, pending.length); pending = joined;
    if (!head) {
      const cut = pending.indexOf(10);
      if (cut < 0) return;
      head = JSON.parse(new TextDecoder().decode(take(cut)));
      pending = pending.subarray(1);
      if (head.pack !== 2 || !Array.isArray(head.pages) || head.pages.length !== expected.length) throw new Error('Not a pack');
      head.pages.forEach(([url, length], k) => {
        if (url !== expected[k] || !Number.isSafeInteger(length) || length < 0) throw new Error('Unexpected page in pack');
      });
    }
    while (i < head.pages.length && pending.length >= head.pages[i][1]) {
      const [url, length] = head.pages[i++];
      const body = take(length);
      writes.push(cache.put(url, new Response(body, {headers: {'Content-Type': 'text/html; charset=utf-8', [GZ]: '1'}}))
        .then(() => { noteKept(url, true); onPage(url); }));
    }
    // Hold no more than a few stores at once, so memory stays small.
    if (writes.length > 24) await Promise.all(writes.splice(0));
  }, {}, alive));
  await Promise.all(writes);
  if (!head || i !== head.pages.length || pending.length) throw new Error('The download was cut short');
  alive();
}

// A part that stalls or drops is tried again a few times before the book
// is given up on; pages it already stored stay.
async function unpackRetrying(part, expected, cache, onPage, alive) {
  for (let attempt = 0; ; attempt++) {
    try { return await unpackPart(part, expected, cache, onPage, alive); }
    catch (err) {
      if (fatal(err) || attempt >= 3 || /pack/i.test(err.message)) throw err;
      await new Promise(resolve => setTimeout(resolve, 1000 * (attempt + 1)));
      alive();
    }
  }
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
  const kept = await keptSet();
  for (const u of staleUrls(entry, urls, current)) kept.delete(u);
  // Progress is told in pages and in bytes. Pages differ a great deal in
  // size, so each counts for its share of the part it comes in.
  let done = 0, bytes = 0;
  const share = new Map();
  for (const part of entry.parts)
    for (const u of urls.slice(part.first, part.first + part.count)) share.set(u, part.bytes / part.count);
  const count = u => { done++; bytes += share.get(u) || 0; };
  for (const u of urls) if (kept.has(u)) count(u);
  progress?.(done, urls.length, bytes);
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
      await unpackRetrying(part, slice, cache, url => { if (!kept.has(url)) { kept.add(url); count(url); progress?.(done, urls.length, bytes); } }, alive);
      await markPart(part.file);
    }
  };
  await Promise.all(Array.from({length: Math.min(PART_LANES, todo.length)}, lane));
}

// Pages not in a pack (single chapters, or an old pack list) are fetched
// several at a time, never fewer because the connection looks slow.
async function keepMany(urls, progress, alive = always, lanes = 8) {
  let next = 0, done = 0;
  const lane = async () => {
    while (next < urls.length) {
      alive();
      const url = urls[next++];
      await keep(BOOKS, url, alive);
      progress?.(++done, urls.length);
    }
  };
  await Promise.all(Array.from({length: Math.max(1, Math.min(Math.max(lanes, 8), 12, urls.length))}, lane));
}

// Books kept before their search index existed (the English translations), or
// whose index has changed since: bring it when the search page is opened.
let catchingUp = null;
function catchUpSearch() {
  return catchingUp || (catchingUp = (async () => {
    const kept = await keptSet();
    const list = kept.size ? await searchList() : null;
    if (!list) return;
    for (const book of list) if (book && kept.has(book.base) && SEARCH_FILE.test(book.file)) await keep(SEARCH, book.file);
  })().catch(() => {}).finally(() => { catchingUp = null; }));
}

async function keepSearch(base, alive) {
  const file = await searchFileFor(base);
  if (file) await keep(SEARCH, file, alive);
}

const fatal = err => err && (err.message === PAUSED || /quota/i.test(String((err.name || '') + err.message)));

async function saveBook(base, total, pages, progress, lanes) {
  const alive = guard();
  const urls = bookUrls(base, total, pages);
  // A whole book also brings its search index, alongside its pages: a small
  // book then takes one wait on the connection, not two.
  const search = pages ? null : keepSearch(base, alive);
  search?.catch(() => {});  // Reported below, once the pages are in.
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
    for (const path of await keptSet()) {
      if (!path.startsWith(base)) continue;
      const n = /^(\d+)\/$/.exec(path.slice(base.length));
      if (n && Number(n[1]) > total) { await cache.delete(path); noteKept(path, false); }
    }
  }
  await search;
}

// Every version of one work in one download (the Gītā and its explanations).
async function saveWork(work, totals, progress) {
  const alive = guard();
  const index = await packIndex();
  const entry = index?.works?.[work];
  if (!entry || !Array.isArray(entry.bases) || !entry.bases.every(b => typeof b === 'string' && BOOK_BASE.test(b) && Number.isSafeInteger(totals?.[b]))) throw new Error('No pack for this work');
  await savePacked(entry, entry.bases.flatMap(b => bookUrls(b, totals[b])), progress, alive);
  for (const base of entry.bases) await keepSearch(base, alive);
  return {bases: entry.bases};
}

async function removeBook(base, total, pages) {
  const books = await caches.open(BOOKS);
  const recent = await caches.open(PAGES);
  for (const url of bookUrls(base, total, pages)) {
    await books.delete(url);
    noteKept(url, false);
    await recent.delete(url);
  }
  if (!pages) {
    const file = await searchFileFor(base);
    if (file) await (await caches.open(SEARCH)).delete(file);
  }
}

async function status(books, sources) {
  const kept = await keptSet();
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
  const progress = (done, of, bytes) => port?.postMessage({type: 'progress', done, of, bytes});
  if (data.type === 'save-book' || data.type === 'remove-book') {
    const book = validBook(data);
    if (!book) throw new Error('Not a book in this library');
    if (data.type === 'save-book') {
      const start = tell => saveBook(book.base, book.total, book.pages, tell, Number(data.lanes) || 8);
      await (book.pages ? start(progress) : join(`${book.base} ${book.total}`, progress, start));
    }
    else await removeBook(book.base, book.total, book.pages);
  } else if (data.type === 'save-work') {
    if (typeof data.work !== 'string' || !/^[a-z-]+$/.test(data.work)) throw new Error('Not a work in this library');
    const totals = {};
    for (const b of Array.isArray(data.books) ? data.books.map(validBook).filter(Boolean) : []) totals[b.base] = b.total;
    return join(`work ${data.work}`, progress, tell => saveWork(data.work, totals, tell));
  } else if (data.type === 'pause') {
    stopJobs();
  } else if (data.type === 'save-source' || data.type === 'remove-source') {
    if (typeof data.url !== 'string' || !SOURCE_URL.test(data.url)) throw new Error('Not a source file');
    if (data.type === 'save-source') await keep(SOURCES, data.url);
    else await (await caches.open(SOURCES)).delete(data.url);
  } else if (data.type === 'clear-reading') {
    // Everything kept for reading: whole books, chapters, read pages, search.
    for (const name of [BOOKS, PAGES, SEARCH, PACKMETA]) await caches.delete(name);
    partsMemo = null; booksMemo = null;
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
