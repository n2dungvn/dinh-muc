const CACHE_NAME = 'dinh-muc-tt85-mobile-v1';

const CORE_ASSETS = [
  './mobile.html',
  './mobile.css',
  './mobile.js',
  './manifest.webmanifest',
  './icons/icon.svg',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png',
  './data/index.json',
  './data/tt85.json',
];

const DETAIL_ASSETS = [
  './data/details-PL1.json',
  './data/details-PL2.json',
  './data/details-PL3.json',
  './data/details-PL4.json',
  './data/details-PL5.json',
  './data/details-PL6.json',
  './data/details-PL7.json',
  './data/details-PL8.json',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(CORE_ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  event.respondWith(
    caches.match(request, { ignoreSearch: true }).then((cached) => {
      if (cached) return cached;
      return fetch(request).then((response) => {
        if (response && response.status === 200) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
        }
        return response;
      });
    })
  );
});

self.addEventListener('message', (event) => {
  const { type } = event.data || {};
  if (type === 'CACHE_ALL_DATA') {
    event.waitUntil((async () => {
      const cache = await caches.open(CACHE_NAME);
      const all = [...CORE_ASSETS, ...DETAIL_ASSETS];
      let done = 0;
      const send = (payload) => {
        if (event.source) event.source.postMessage(payload);
      };
      for (const asset of all) {
        try {
          const hit = await cache.match(asset);
          if (!hit) {
            const resp = await fetch(asset, { cache: 'no-cache' });
            if (resp.ok) await cache.put(asset, resp);
          }
          done += 1;
          send({ type: 'CACHE_PROGRESS', done, total: all.length, asset });
        } catch (err) {
          send({ type: 'CACHE_ERROR', message: String(err), done, total: all.length });
          return;
        }
      }
      send({ type: 'CACHE_COMPLETE', done, total: all.length });
    })());
  } else if (type === 'CHECK_CACHE_STATUS') {
    event.waitUntil((async () => {
      const cache = await caches.open(CACHE_NAME);
      let cachedDetails = 0;
      for (const asset of DETAIL_ASSETS) {
        if (await cache.match(asset)) cachedDetails += 1;
      }
      if (event.source) {
        event.source.postMessage({
          type: 'CACHE_STATUS',
          cachedDetails,
          totalDetails: DETAIL_ASSETS.length,
        });
      }
    })());
  }
});
