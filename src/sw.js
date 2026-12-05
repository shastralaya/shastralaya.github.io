/* Śāstrālaya offline reader.
 * - Site assets: served from cache, refreshed in the background.
 * - Pages: network first, so readers always get the published text when
 *   online; every page you open is kept so it can be reread offline.
 * - Books: when a reader opens a book, the page asks for the whole book to
 *   be kept (its pages and its search index), fetched one page at a time.
 * - Search indexes: content-addressed file names, so a cached copy is exact.
 * No analytics, no third-party requests, nothing leaves the browser.
 */
'use strict';
const VERSION = '__CACHE_VERSION__';
const CORE = `shastralaya-core-${VERSION}`;
const PAGES = 'shastralaya-pages-v1';
const SEARCH = 'shastralaya-search-v1';
const PRECACHE = [
  '/', '/gita/', '/search/', '/sources/', '/404.html', '/manifest.webmanifest',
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
const PAGE_LIMIT = 400;
const BOOK_LIMIT = 2000;
const BOOK_BASE = /^\/(?:gita|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/;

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
      await cache.put(request, response.clone());
      trim(PAGES, PAGE_LIMIT);
    }
    return response;
  } catch (err) {
    const cached = await cache.match(request) || await caches.match(request);
    if (cached) return cached;
    return new Response(
      '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">' +
      '<title>Offline · Śāstrālaya</title><link rel="stylesheet" href="/assets/style.css">' +
      '<main class="page center"><h1 class="cover">You are offline.</h1>' +
      '<p class="note">This page has not been kept on this device yet. Books you have opened before can still be read. ' +
      '<a href="/">Return to the library</a>.</p></main></html>',
      {status: 503, headers: {'Content-Type': 'text/html; charset=utf-8'}});
  }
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

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.mode === 'navigate') {
    event.respondWith(networkFirst(request));
  } else if (/^\/search\/index\/[a-z0-9-]+\.[0-9a-f]{12}\.json$/.test(url.pathname)) {
    event.respondWith(caches.open(SEARCH).then(async cache =>
      (await cache.match(request)) || fetch(request).then(response => {
        if (response.ok) cache.put(request, response.clone());
        return response;
      })));
  } else if (url.pathname === '/search/index.json') {
    // Must match the current shard names, so prefer the network.
    event.respondWith(caches.open(SEARCH).then(cache => fetch(request).then(response => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    }).catch(async () => (await cache.match(request)) || Response.error())));
  } else if (url.pathname.startsWith('/assets/')) {
    event.respondWith(staleWhileRevalidate(request, CORE));
  }
});

// Keep a whole book, one request at a time so a reader's own page loads are
// never crowded out. Pages already kept are skipped; a lost connection simply
// stops the run, and the next visit carries on where it left off.
const saving = new Set();
async function saveBook(base, total, client) {
  if (saving.has(base)) return;
  saving.add(base);
  try {
    const cache = await caches.open(BOOKS);
    const urls = [base];
    for (let i = 1; i <= total; i++) urls.push(`${base}${i}/`);
    for (const url of urls) {
      if (await cache.match(url)) continue;
      const seen = await caches.match(url);
      if (seen) { await cache.put(url, seen); continue; }
      const response = await fetch(url, {credentials: 'same-origin'});
      if (!response.ok) return;
      await cache.put(url, response);
    }
    try {
      const list = await (await fetch('/search/index.json')).json();
      const entry = Array.isArray(list) && list.find(book => book && book.base === base);
      if (entry && /^\/search\/index\/[a-z0-9-]+\.[0-9a-f]{12}\.json$/.test(entry.file)) {
        const search = await caches.open(SEARCH);
        if (!(await search.match(entry.file))) {
          const response = await fetch(entry.file);
          if (response.ok) await search.put(entry.file, response);
        }
      }
    } catch (_) {}
    client?.postMessage({type: 'book-saved', base});
  } catch (_) {
    // Offline or storage full: nothing to report; reading is unaffected.
  } finally {
    saving.delete(base);
  }
}

self.addEventListener('message', event => {
  const data = event.data || {};
  if (data.type !== 'save-book' || typeof data.base !== 'string' || !BOOK_BASE.test(data.base)) return;
  const total = Number(data.total);
  if (!Number.isSafeInteger(total) || total < 1 || total > BOOK_LIMIT) return;
  event.waitUntil(saveBook(data.base, total, event.source));
});
