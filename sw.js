/* S&R Lab 논문 (SNR_Publications) — PWA 정적 셸 Service Worker
 *
 * - GitHub Pages 의 정적 파일(index.html·manifest·아이콘)만 캐시한다.
 * - Apps Script(구글 시트 조회)·Drive 이미지 등 외부 출처 요청과 이 사이트 스코프 밖 경로는
 *   fetch 핸들러에서 그대로 통과시킨다(가로채지 않음).
 * - 화면(index.html)과 papers.json 은 네트워크 우선 → 배포 직후에도 옛 화면·옛 논문 목록이
 *   남지 않고, 오프라인일 때만 캐시로 폴백한다.
 * - 새 배포(sw.js 의 VERSION 변경) 시 skipWaiting + clients.claim 으로 즉시 교체한다.
 */
var VERSION = '2026-12-04b';
var PREFIX = 'snr-publications-';
var CACHE = PREFIX + VERSION;
var BASE = self.location.pathname.replace(/sw\.js$/, '');   /* 예: /snr-publications/ */
var SHELL = [
  './index.html',
  './shell.css',
  './boot.js',
  './papers.json',
  './manifest.webmanifest',
  './icon-192.png',
  './icon-512.png',
  './icon-maskable-512.png',
  './icon-180.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      /* HTTP 캐시에 남은 옛 파일을 피하려고 cache:'reload' 로 받는다 */
      return Promise.all(SHELL.map(function (url) {
        return fetch(new Request(url, { cache: 'reload' })).then(function (res) {
          if (res && res.ok) return cache.put(url, res);
        }).catch(function () { /* 오프라인 설치 등은 무시하고 진행 */ });
      }));
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        if (k !== CACHE && k.indexOf(PREFIX) === 0) return caches.delete(k);
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

function putInCache(request, response) {
  var copy = response.clone();
  caches.open(CACHE).then(function (c) { c.put(request, copy); }).catch(function () {});
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;

  var url;
  try { url = new URL(req.url); } catch (e) { return; }

  /* 외부 출처(Apps Script, Drive 등)는 건드리지 않는다 */
  if (url.origin !== self.location.origin) return;
  /* 이 사이트(스코프) 밖 경로도 그대로 통과 */
  if (url.pathname.indexOf(BASE) !== 0) return;

  /* 1) 화면 이동: 네트워크 우선, 실패하면 마지막 셸로 오프라인 폴백 */
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req, { cache: 'reload' }).then(function (res) {
        if (res && res.ok && res.type === 'basic') putInCache('./index.html', res);
        return res;
      }).catch(function () {
        return caches.match('./index.html').then(function (hit) {
          return hit || new Response(
            '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
            '<title>S&R Lab 논문</title><body style="font-family:system-ui;padding:40px;text-align:center">' +
            '<h1 style="color:#0f2340">S&amp;R Lab · Publications</h1>' +
            '<p style="color:#6b7785">오프라인입니다. 연결 후 다시 열어 주세요.</p></body></html>',
            { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
          );
        });
      })
    );
    return;
  }

  /* 2) 논문 데이터(papers.json 등): 네트워크 우선 → 오프라인만 캐시 */
  if (/\.json$/i.test(url.pathname)) {
    event.respondWith(
      fetch(req, { cache: 'no-store' }).then(function (res) {
        if (res && res.ok && res.type === 'basic') putInCache(req, res);
        return res;
      }).catch(function () {
        return caches.match(req);
      })
    );
    return;
  }

  /* 3) 정적 자산(아이콘·manifest 등): 캐시 먼저 응답하고 뒤에서 갱신 */
  event.respondWith(
    caches.match(req).then(function (hit) {
      var network = fetch(req).then(function (res) {
        if (res && res.ok && res.type === 'basic') putInCache(req, res);
        return res;
      }).catch(function () { return hit || new Response('', { status: 504, statusText: 'Offline' }); });
      return hit || network;
    })
  );
});
