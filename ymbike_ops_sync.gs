/**
 * ============================================================
 *  유명바이크 업무관리 DB · 시트 연동 (Apps Script)
 *  YMBike OPS 앱 ↔ 구글 시트 2-way
 * ============================================================
 *  1) 유명바이크_업무관리_DB.xlsx 를 구글 시트로 업로드 (시트 이름 유지)
 *  2) 시트 메뉴 → 확장 프로그램 → Apps Script → 이 코드를 붙여넣기
 *  3) TOKEN 에 비밀 문자열을 넣는다. 10자 이상 아무 문자열이나 좋다.
 *       · 이 파일은 공개 저장소에 있으므로 실제 토큰은 여기에 적지 않는다.
 *       · 아래 REPLACE_WITH_SECRET_TOKEN 을 편집기에서만 실제 값으로 바꾼다.
 *       · TOKEN 이 비었거나 자리표시자 그대로면 모든 요청을 거부한다 (잠금 기본값).
 *  4) 배포 → 새 배포 → 유형 "웹 앱"
 *       · 실행 계정 : 나
 *       · 액세스 권한 : 링크가 있는 모든 사용자
 *  5) 나온 웹 앱 URL 뒤에 ?token=<TOKEN> 을 붙여 앱 설정 → 시트 연동 주소에 붙여넣기
 *
 *  읽기  : GET  .../exec?token=...&action=all              (예전 형식 · 행마다 열 이름)
 *          GET  .../exec?token=...&action=all&compact=1    (압축 형식 · 열 이름은 한 번만: {cols, rows})
 *  쓰기  : POST .../exec?token=...   {action:"add", type:"repair"|"sale"|"task", record:{...}, token:"..."}
 *          POST .../exec?token=...   {action:"stock", model:"...", color:"...", size:"...",
 *                                     locations:{"1층":3,"복층":0,"2층조립":1,"4층박스":0}, token:"..."}
 *
 *  토큰이 없거나 틀리면 시트를 읽기 전에 {ok:false, error:"unauthorized"} 만 돌려준다.
 *
 *  속도 (v5)
 *   · getDisplayValues() 로 읽어 셀마다 Date → 문자열 변환(Utilities.formatDate)을 하지 않는다.
 *     시트의 날짜 서식이 이미 yyyy-MM-dd 라서 표시값을 그대로 쓰면 된다.
 *   · compact=1 이면 열 이름을 행마다 되풀이하지 않는다(응답 크기 1/4 수준).
 *   · 같은 내용은 15초 동안 CacheService 에 담아 두고 바로 돌려준다(읽기만 캐시, 쓰기 즉시 무효화).
 * ============================================================
 */

var TOKEN = "REPLACE_WITH_SECRET_TOKEN"; // 편집기에서만 실제 값으로 바꿀 것. 자리표시자면 전부 거부.

/* 읽기 캐시 유지 시간(초). 시트를 직접 고쳐도 onEdit 이 즉시 비운다. */
var CACHE_SEC = 15;

/* 앱이 보내는 type 이름 → 시트 이름 (sale/task 단수형도 받아 준다) */
var TYPE_ALIAS = {
  repair: "repair",
  sales: "sales",
  sale: "sales",
  inventory: "inventory",
  tasks: "tasks",
  task: "tasks"
};

var SHEETS = {
  sales: "판매현황",
  repair: "정비현황",
  inventory: "재고관리",
  tasks: "주기업무"
};

/* 시트 헤더 → 앱이 쓰는 키 */
var KEY = {
  "모델명(사이즈/규격)": "모델명",
  "수입사(브랜드)": "수입사",
  "견적/처리결과": "견적",
  "시작(예정일)": "시작일",
  "마감(예정일)": "마감일"
};

/* ---------------------------------------------------------- 잠금 */
function tokenOk(given) {
  var want = String(TOKEN || "");
  if (!want || want === "REPLACE_WITH_SECRET_TOKEN") return false; // 잠금 미설정 → 전부 거부
  var g = String(given || "");
  if (g.length !== want.length) return false;
  var diff = 0;
  for (var i = 0; i < want.length; i++) diff |= (g.charCodeAt(i) ^ want.charCodeAt(i));
  return diff === 0;
}

function deny() {
  return out({ ok: false, error: "unauthorized", message: "잠금 토큰이 없거나 맞지 않습니다" });
}

/* ---------------------------------------------------------- 읽기 */
function doGet(e) {
  var p = (e && e.parameter) || {};
  if (!tokenOk(p.token)) return deny(); // 시트를 읽기 전에 돌려보낸다
  var compact = String(p.compact || "") === "1";
  try {
    var payload = {
      ok: true,
      generatedAt: iso(new Date()),
      compact: compact,
      repair: readCached(SHEETS.repair, compact),
      sales: readCached(SHEETS.sales, compact),
      inventory: readCached(SHEETS.inventory, compact),
      tasks: readCached(SHEETS.tasks, compact)
    };
    return out(payload);
  } catch (err) {
    return out({ ok: false, message: String(err) });
  }
}

function doPost(e) {
  var p = (e && e.parameter) || {};
  var body = {};
  try {
    if (e && e.postData && e.postData.contents) body = JSON.parse(e.postData.contents);
  } catch (parseErr) {
    body = {};
  }
  if (!body || typeof body !== "object") body = {};
  /* 주소의 ?token= 또는 본문의 token 중 하나만 맞으면 통과 */
  if (!tokenOk(p.token || body.token)) return deny(); // 시트를 건드리기 전에 돌려보낸다

  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(20000);

    var action = body.action || "add";
    if (action === "stock") {
      var n = setStock(body);
      flushCache(); /* 다음 읽기가 새 재고를 받도록 */
      return out({ ok: true, updated: n });
    }

    var type = body.type;
    var name = SHEETS[TYPE_ALIAS[type] || type];
    if (!name) return out({ ok: false, message: "알 수 없는 type: " + type });
    var sheet = SpreadsheetApp.getActive().getSheetByName(name);
    if (!sheet) return out({ ok: false, message: "시트가 없습니다: " + name });

    var headers = headersOf(sheet);
    var rec = body.record || {};
    var row = headers.map(function (header) {
      var key = KEY[header] || header;
      var v = rec[key];
      if (v === undefined || v === null) v = "";
      return v;
    });
    sheet.appendRow(row);
    flushCache(); /* 방금 쓴 행이 다음 읽기에 바로 보이게 */
    return out({ ok: true, sheet: name, row: sheet.getLastRow() });
  } catch (err) {
    return out({ ok: false, message: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (ignore) { }
  }
}

/* 시트를 손으로 고친 경우에도 캐시를 비운다 (간단 트리거 onEdit, 권한 승인 없이 동작) */
function onEdit() {
  flushCache();
}

/* 예전 형식: 행마다 열 이름을 붙인 객체 배열 */
function readSheet(name) {
  var got = readSheetCompact(name);
  var rows = got.rows.map(function (r) {
    var o = {};
    for (var c = 0; c < got.cols.length; c++) o[got.cols[c]] = r[c];
    return o;
  });
  return rows;
}

/* 압축 형식: { cols:[...], rows:[[...], ...] } — 열 이름을 한 번만 보낸다 */
function readSheetCompact(name) {
  var sheet = SpreadsheetApp.getActive().getSheetByName(name);
  var empty = { cols: [], rows: [] };
  if (!sheet) return empty;

  /* 표시값을 그대로 읽는다 → 셀마다 Date 변환(formatDate)을 하지 않아 훨씬 빠르다 */
  var values = sheet.getDataRange().getDisplayValues();
  if (values.length < 2) return empty;

  var headers = values[0].map(function (h) { return String(h).trim(); });
  var cols = [], take = [];
  for (var c = 0; c < headers.length; c++) {
    if (!headers[c]) continue;
    cols.push(KEY[headers[c]] || headers[c]);
    take.push(c);
  }

  var rows = [];
  for (var i = 1; i < values.length; i++) {
    var src = values[i];
    var row = [], blank = true;
    for (var t = 0; t < take.length; t++) {
      var v = normFast(src[take[t]]);
      if (v !== "" && v !== 0) blank = false;
      row.push(v);
    }
    if (!blank) rows.push(row);
  }
  return { cols: cols, rows: rows };
}

/* ---------------------------------------------------------- 캐시 */
function scriptCache() {
  try { return CacheService.getScriptCache(); } catch (ignore) { return null; }
}
function tokenTag() {
  try {
    var d = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, String(TOKEN || ""));
    var s = "";
    for (var i = 0; i < 6; i++) s += ("0" + (d[i] & 0xff).toString(16)).slice(-2);
    return s;
  } catch (ignore) { return "x"; }
}
function cacheKey(name, compact) {
  return "ymops:" + tokenTag() + ":" + name + (compact ? ":c" : ":f");
}
function readCached(name, compact) {
  var cache = scriptCache();
  var key = cacheKey(name, compact);
  if (cache) {
    try {
      var hit = cache.get(key);
      if (hit) return JSON.parse(hit);
    } catch (ignore) { }
  }
  var got = compact ? readSheetCompact(name) : readSheet(name);
  if (cache) {
    try {
      var txt = JSON.stringify(got);
      if (txt.length < 95000) cache.put(key, txt, CACHE_SEC); /* CacheService 값 상한(100KB) 안전선 */
    } catch (ignore) { }
  }
  return got;
}
function flushCache() {
  var cache = scriptCache();
  if (!cache) return;
  var keys = [];
  Object.keys(SHEETS).forEach(function (k) {
    keys.push(cacheKey(SHEETS[k], true));
    keys.push(cacheKey(SHEETS[k], false));
  });
  try { cache.removeAll(keys); } catch (ignore) { }
}

function headersOf(sheet) {
  var last = sheet.getLastColumn();
  var row = sheet.getRange(1, 1, 1, last).getValues()[0];
  return row.map(function (h) { return String(h).trim(); });
}

/* ---------------------------------------------------------- 재고 위치 맞추기 */
function setStock(body) {
  var sheet = SpreadsheetApp.getActive().getSheetByName(SHEETS.inventory);
  if (!sheet) throw new Error("재고관리 시트가 없습니다");
  var headers = headersOf(sheet);
  var ix = {};
  headers.forEach(function (h, i) { ix[h] = i; });
  if (ix["모델명"] === undefined) throw new Error("모델명 열이 없습니다");

  var data = sheet.getDataRange().getValues();
  var count = 0;
  for (var r = 1; r < data.length; r++) {
    var model = String(data[r][ix["모델명"]] || "").trim();
    if (model !== String(body.model || "").trim()) continue;
    if (body.color && String(data[r][ix["색상"]] || "").trim() !== String(body.color).trim()) continue;
    if (body.size && ix["사이즈"] !== undefined && String(data[r][ix["사이즈"]] || "").trim() !== String(body.size).trim()) continue;

    var locs = body.locations || {};
    Object.keys(locs).forEach(function (loc) {
      if (ix[loc] === undefined) return;
      sheet.getRange(r + 1, ix[loc] + 1).setValue(Number(locs[loc]) || 0);
    });
    if (ix["총재고"] !== undefined) {
      var total = 0;
      ["1층", "복층", "2층조립", "4층박스"].forEach(function (loc) {
        if (ix[loc] === undefined) return;
        total += Number(locs[loc] !== undefined ? locs[loc] : data[r][ix[loc]]) || 0;
      });
      sheet.getRange(r + 1, ix["총재고"] + 1).setValue(total);
    }
    count++;
  }
  return count;
}

/* ---------------------------------------------------------- 도구 */
/* 표시값(문자열)을 앱이 쓰는 형식으로 — Date 변환 없이 문자열만 다룬다 */
function normFast(v) {
  if (v === null || v === undefined) return "";
  var s = String(v).trim();
  if (s === "") return "";
  /* 순수 숫자(재고·금액)는 숫자로 */
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  /* 2026-01-05 / 2026. 1. 5 / 2026/1/5 → yyyy-MM-dd */
  var m = /^(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?$/.exec(s);
  if (m) return m[1] + "-" + pad2(m[2]) + "-" + pad2(m[3]);
  /* 2026-01-05T09:00:00… → 날짜만 */
  var t = /^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}/.exec(s);
  if (t) return t[1];
  return s;
}

function pad2(v) {
  v = String(v);
  return v.length < 2 ? "0" + v : v;
}

function iso(d) {
  return Utilities.formatDate(d, Session.getScriptTimeZone() || "Asia/Seoul", "yyyy-MM-dd");
}

function out(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
