/* ============================================================
   YMBike 판매상담 V2 — sw.js
   /ymbike-ops/sales-v2/ 하위 폴더에서만 동작하도록 격리한 서비스워커.
   - scope: ./ (sales-v2 폴더) — 루트 /ymbike-ops/ 의 sw.js(scope: ./) 와 캐시를 섞지 않는다.
   - 캐시 이름은 전부 ymbike-sales-v2-* 만 사용/정리 (다른 캐시는 건드리지 않음)
   - 외부 수입사 사진 URL 은 손대지 않고 그대로 네트워크로 보낸다.
   ============================================================ */
var VERSION = "ymbike-sales-v2-v10";
var SHELL = [
  "./",
  "./index.html",
  "./styles.css",
  "./config.js",
  "./catalog-data.js",
  "./data.js",
  "./qr.js",
  "./app.js",
  "./manifest.json",
  "./assets/icon-192.png",
  "./assets/icon-512.png",
  "./assets/logo.png",
  "./assets/mark.png"
];

self.addEventListener("install", function (e) {
  e.waitUntil(
    caches.open(VERSION).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        return (k.indexOf("ymbike-sales-v2-") === 0 && k !== VERSION) ? caches.delete(k) : null;
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== location.origin) return;               /* 외부 이미지·CDN 은 그대로 네트워크 */
  if (url.pathname.indexOf("/sales-v2/") < 0) return;        /* 안전장치: 이 폴더 밖은 관여하지 않음 */

  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(VERSION).then(function (c) { c.put("./index.html", copy); });
        return res;
      }).catch(function () { return caches.match("./index.html"); })
    );
    return;
  }

  var isImage = req.destination === "image" || /\.(webp|jpe?g|png|svg|gif)(\?|$)/i.test(url.pathname);
  if (isImage) {
    e.respondWith(
      caches.match(req).then(function (hit) {
        if (hit) return hit;
        return fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(VERSION).then(function (c) { c.put(req, copy); });
          }
          return res;
        });
      })
    );
    return;
  }

  /* 코드·데이터는 항상 네트워크 먼저, 오프라인일 때만 캐시 */
  e.respondWith(
    fetch(req).then(function (res) {
      if (res && res.status === 200) {
        var copy = res.clone();
        caches.open(VERSION).then(function (c) { c.put(req, copy); });
      }
      return res;
    }).catch(function () { return caches.match(req); })
  );
});
