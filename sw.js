/* ============================================================
   YMBike OPS — sw.js
   앱 껍데기는 캐시해서 오프라인에서도 열리고,
   구글 시트(Apps Script) 호출은 캐시하지 않는다.
   ============================================================ */
var VERSION = "ymbike-ops-v105";
var SHELL = [
  "./",
  "./index.html",
  "./styles.css?v=105",
  "./config.js?v=105",
  "./data.js?v=105",
  "./core.js?v=105",
  "./app.js?v=105",
  "./manifest.json?v=105",
  "./assets/icon-192.png?v=105",
  "./assets/icon-512.png?v=105",
  "./assets/icon-maskable-512.png?v=105",
  "./assets/apple-touch-icon.png?v=105",
  "./assets/favicon-32.png?v=105",
  "./assets/mark.png?v=105"
];

self.addEventListener("install", function (e) {
  e.waitUntil(
    caches.open(VERSION).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) { return k === VERSION ? null : caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== location.origin) return; // 시트·외부 요청은 그대로 네트워크로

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

  /* 코드(자바스크립트·스타일)는 항상 네트워크를 먼저 본다.
     ?v= 를 올리지 않은 작은 수정도 다음 접속에 바로 반영되고,
     오프라인일 때만 캐시로 대신한다. */
  var isCode = req.destination === "script" || req.destination === "style";
  if (isCode) {
    e.respondWith(
      fetch(req).then(function (res) {
        if (res && res.status === 200) {
          var copy = res.clone();
          caches.open(VERSION).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return caches.match(req); })
    );
    return;
  }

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
});
