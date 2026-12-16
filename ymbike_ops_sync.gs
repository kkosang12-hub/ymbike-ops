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
 *  읽기  : GET  .../exec?token=...&action=all
 *  쓰기  : POST .../exec?token=...   {action:"add", type:"repair"|"sale"|"task", record:{...}, token:"..."}
 *          POST .../exec?token=...   {action:"stock", model:"...", color:"...", size:"...",
 *                                     locations:{"1층":3,"복층":0,"2층조립":1,"4층박스":0}, token:"..."}
 *
 *  토큰이 없거나 틀리면 시트를 읽기 전에 {ok:false, error:"unauthorized"} 만 돌려준다.
 * ============================================================
 */

var TOKEN = "REPLACE_WITH_SECRET_TOKEN"; // 편집기에서만 실제 값으로 바꿀 것. 자리표시자면 전부 거부.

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

function doGet(e) {
  var p = (e && e.parameter) || {};
  if (!tokenOk(p.token)) return deny(); // 시트를 읽기 전에 돌려보낸다
  try {
    return out({
      ok: true,
      generatedAt: iso(new Date()),
      repair: readSheet(SHEETS.repair),
      sales: readSheet(SHEETS.sales),
      inventory: readSheet(SHEETS.inventory),
      tasks: readSheet(SHEETS.tasks)
    });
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
    return out({ ok: true, sheet: name, row: sheet.getLastRow() });
  } catch (err) {
    return out({ ok: false, message: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (ignore) { }
  }
}

/* ---------------------------------------------------------- 읽기 */
function readSheet(name) {
  var sheet = SpreadsheetApp.getActive().getSheetByName(name);
  if (!sheet) return [];
  var values = sheet.getDataRange().getValues();
  if (values.length < 2) return [];
  var headers = values[0].map(function (h) { return String(h).trim(); });
  var keys = headers.map(function (h) { return KEY[h] || h; });
  var outRows = [];
  for (var i = 1; i < values.length; i++) {
    var r = values[i];
    var empty = true;
    var o = {};
    for (var c = 0; c < keys.length; c++) {
      if (!keys[c]) continue;
      var v = normValue(r[c]);
      if (v !== "" && v !== 0) empty = false;
      o[keys[c]] = v;
    }
    if (!empty) outRows.push(o);
  }
  return outRows;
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
/* 셀 값을 앱이 쓰는 형식으로 (날짜 → yyyy-MM-dd, 숫자 → 숫자, 그 외 → 문자열) */
function normValue(v) {
  if (v === null || v === undefined || v === "") return "";
  if (isDate(v)) return iso(v);
  if (typeof v === "number") return v;
  var s = String(v).trim();
  /* 날짜 셀인데 Date 로 넘어오지 않은 경우(문자열화된 날짜)도 yyyy-MM-dd 로 맞춰 준다 */
  if (/^[A-Z][a-z]{2} [A-Z][a-z]{2} \d{1,2} \d{4}/.test(s) || /^\d{4}-\d{2}-\d{2}T/.test(s)) {
    var d = new Date(s);
    if (!isNaN(d.getTime())) return iso(d);
  }
  return s;
}

function isDate(v) {
  if (Object.prototype.toString.call(v) === "[object Date]") return true;
  return !!v && typeof v.getTime === "function" && !isNaN(v.getTime());
}

function iso(d) {
  return Utilities.formatDate(d, Session.getScriptTimeZone() || "Asia/Seoul", "yyyy-MM-dd");
}

function out(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
