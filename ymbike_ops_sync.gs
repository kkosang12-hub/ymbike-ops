/**
 * ============================================================
 *  유명바이크 업무관리 DB · 시트 연동 (Apps Script)
 *  YMBike OPS 앱 ↔ 구글 시트 2-way
 * ============================================================
 *  연결 시트 (v6 부터)
 *    · '유명바이크 업무관리 DB 시험판'
 *      https://docs.google.com/spreadsheets/d/1EwW4cT69Lfk64CPeR99_8BqL3QQ5Itqj1CXgKUpv-ls/edit
 *    · 아래 BOOK_ID 하나만 바꾸면 다른 시트로도 옮길 수 있다.
 *
 *  시트 탭 ↔ 앱 화면 (v6 매핑)
 *    정비  repair     ← '정비진행관리'      (완료 일시, 수입사(브랜드), 견적 / 처리결과, 성명 …)
 *    판매  sales      ← '자전거판매 현황표'  (내   용, 모델명 (사이즈,규격), 진행 메모, 성명 …)
 *    재고  inventory  ← '재고관리표 ver2'    (모델, MY, 1층재고·복층재고·2층조립·4층박스 …)
 *    업무  tasks      ← '업무리포트'         (진행 업무, 시작(예정일), 마감(예정일), 비고(근무자 코맨트) …)
 *    동의  consent    ← '정비동의서'         (타임스탬프, 고객확인란 · 성명, 연락처, 연령대, 비고 … · 읽기 전용)
 *    출퇴근 attendance ← '출퇴근 관리'(기존 블록 · 읽기 전용) + '출퇴근기록'(앱 원장 · 날짜·직원 한 줄)
 *    · 시트 헤더는 띄어쓰기·줄바꿈을 무시하고 찾는다. 열 순서가 바뀌어도, 중간에 열이 끼어도 된다.
 *    · 앱이 쓰는 열 이름(모델명·고객명·1층 …)은 그대로 두고, 시트 쪽 이름만 아래 TYPES 에서 맞춘다.
 *
 *  읽기  : GET  .../exec?token=...&action=all              (예전 형식 · 행마다 열 이름)
 *          GET  .../exec?token=...&action=all&compact=1    (압축 형식 · {cols, rows}, 각 행 끝에 _row = 시트 1-based 행 번호)
 *          GET  .../exec?token=...&action=recent&compact=1 (최근 정비 80 + 최근 판매 50 + 업무 전체 — 빠른 반영용)
 *          GET  .../exec?token=...&action=boot&compact=1   (앱 시작용 · 최근 정비 60 + 최근 판매 40 + 업무 전체, 재고 없음)
 *          GET  .../exec?token=...&action=tab&tab=inventory&compact=1 (탭 하나만 — 뒤에서 재고만 갱신할 때)
 *          GET  .../exec?token=...&action=tab&tab=consent&compact=1  (정비동의서 전체 — 필요할 때만 불러온다)
 *          GET  .../exec?token=...&action=tab&tab=attendance&compact=1 (출퇴근 — 기존 탭 + 앱 원장 합침)
 *          fresh=1 을 붙이면 캐시를 건너뛰고 시트에서 새로 읽는다.
 *  쓰기  : POST .../exec?token=...   {action:"add", type:"repair"|"sale"|"task", record:{...}, token:"..."}
 *          POST .../exec?token=...   {action:"update", type:"repair"|"sale"|"task", row:<시트 행>,
 *                                     data:{...바꿀 열만...}, expect:{고객명:"...",모델명:"..."}, token:"..."}
 *          POST .../exec?token=...   {action:"stock", model:"...", color:"...", size:"...",
 *                                     locations:{"1층":3,"복층":0,"2층조립":1,"4층박스":0}, token:"..."}
 *          POST .../exec?token=...   {action:"attendance", date:"2026-12-16", staff:"고상일",
 *                                     events:[["출근","09:50:56"],["외출","12:00:00"]], note:"", token:"..."}
 *
 *  토큰이 없거나 틀리면 시트를 읽기 전에 {ok:false, error:"unauthorized"} 만 돌려준다.
 *
 *  속도 (v5 → v7)
 *   · getDisplayValues() 로 읽어 셀마다 Date → 문자열 변환(Utilities.formatDate)을 하지 않는다.
 *   · compact=1 이면 열 이름을 행마다 되풀이하지 않는다(응답 크기 1/4 수준).
 *   · v7: CacheService 100KB/키 상한을 넘던 전체 응답(약 380KB)을 조각(chunk)으로 나눠 캐시한다.
 *         (gzip → base64 로 줄여 90,000자 이하 조각으로 저장, 조각 수는 meta 키에 기록)
 *         doPost·onEdit 때 모든 조각 키를 지운다. CACHE_SEC = 180초.
 *   · v7: 표의 실제 마지막 행(findTableLastRow)만 읽어 아래쪽 빈 서식/수식 줄을 스캔하지 않는다.
 *   · v7: action=recent 는 마지막 N행만 읽어 빠르게 돌려준다(캐시도 같은 방식으로 조각 저장).
 * ============================================================
 */

var TOKEN = "REPLACE_WITH_SECRET_TOKEN"; // 편집기에서만 실제 값으로 바꿀 것. 자리표시자면 전부 거부.

/* 연결할 스프레드시트 ID. 비우면 이 스크립트가 붙어 있는 시트를 쓴다. */
var BOOK_ID = "1EwW4cT69Lfk64CPeR99_8BqL3QQ5Itqj1CXgKUpv-ls";

/* 읽기 캐시 유지 시간(초). 시트를 직접 고쳐도 onEdit 이 즉시 비운다.
   쓰기(doPost)나 onEdit 이 없으면 캐시를 그대로 재사용하므로 앱을 열 때 빠르다. */
var CACHE_SEC = 21600;

/* 캐시 조각 하나의 최대 길이(문자). CacheService 100KB/키 상한 안쪽. */
var CACHE_CHUNK = 90000;
/* 캐시 한 벌에 쓸 수 있는 최대 조각 수 (90,000자 × 8 = 720,000자) */
var CACHE_SLOTS = 8;
/* 캐시 키 버전 (형식이 바뀌면 올린다) */
var CACHE_VER = "ymops11";

/* action=recent / action=boot 가 돌려주는 최근 행 수 */
var RECENT_REPAIR = 80;
var RECENT_SALES = 50;
var BOOT_REPAIR = 60;
var BOOT_SALES = 40;
var RECENT_CONSENT = 30;

/* 앱이 보내는 type 이름 → 탭 정의 (sale/task 단수형도 받아 준다) */
var TYPE_ALIAS = {
  repair: "repair",
  sales: "sales",
  sale: "sales",
  inventory: "inventory",
  tasks: "tasks",
  task: "tasks",
  consent: "consent",
  agreement: "consent",
  agreements: "consent"
};

/*
  TYPES — 시트 탭과 열 매핑
    tab    : 시트 탭 이름 (정확히 이 이름의 탭을 찾는다)
    cols   : 앱이 쓰는 열 이름 k / 시트에서 찾을 이름 후보 h (앞에서부터 먼저 맞는 것)
             pos 가 있으면 헤더 글자가 비어 있는 열도 위치로 잡는다 (예: 재고관리표 A열)
    date   : 앱이 'yyyy-MM-dd' 로 보내는 값을 시트에는 진짜 날짜로 넣을 열
    need   : 이 열이 비어 있는 행은 목록에서 뺀다 (재고: 모델 없는 빈 줄 제외)
    bounds : 이 열들 중 하나라도 내용이 있어야 실제 기록 줄로 본다.
             (시트 아래쪽에 미리 깔린 날짜·구분 기본값만 있는 빈 줄을 표 밖으로 본다)
    keyCols: 표의 실제 마지막 행을 찾을 때 먼저 훑는 열
    resid  : 앱이 계산한 잔액·잔금을 시트 수식으로 넣는다 (사장님이 금액을 고치면 자동 재계산)
*/
var TYPES = {
  repair: {
    tab: "정비진행관리",
    cols: [
      { k: "완료일시", h: ["완료일시"] },
      { k: "작업진행사항", h: ["작업진행사항"] },
      { k: "수입사", h: ["수입사(브랜드)", "수입사"] },
      { k: "모델명", h: ["모델명"] },
      { k: "접수내용", h: ["접수내용"] },
      { k: "접수일", h: ["접수일"] },
      { k: "완료예정일", h: ["완료예정일"] },
      { k: "정비부품", h: ["정비부품"] },
      { k: "견적", h: ["견적/처리결과", "견적"] },
      { k: "고객명", h: ["성명", "고객명"] },
      { k: "전화번호", h: ["전화번호"] },
      { k: "결제예정총액", h: ["결제예정총액"] },
      { k: "선금", h: ["선금"] },
      { k: "잔액", h: ["잔액"] },
      { k: "비고", h: ["비고"] }
    ],
    date: ["접수일", "완료예정일"],
    need: [],
    scanSkip: ["완료일시"],
    bounds: ["작업진행사항", "수입사", "모델명", "접수내용", "정비부품", "견적", "고객명", "전화번호", "결제예정총액", "선금", "비고"],
    keyCols: ["모델명", "접수내용"],
    resid: { k: "잔액", a: "결제예정총액", b: "선금", guard: false }
  },

  sales: {
    tab: "자전거판매 현황표",
    cols: [
      { k: "완료일시", h: ["완료일시"] },
      { k: "구분", h: ["구분"] },
      { k: "수입사", h: ["수입사"] },
      { k: "내용", h: ["내용"] },
      { k: "계약일", h: ["계약일"] },
      { k: "예정일", h: ["예정일"] },
      { k: "모델명", h: ["모델명(사이즈,규격)", "모델명"] },
      { k: "진행메모", h: ["진행메모"] },
      { k: "고객명", h: ["성명", "고객명"] },
      { k: "전화번호", h: ["전화번호"] },
      { k: "결제총액", h: ["결제총액"] },
      { k: "입금액", h: ["입금액"] },
      { k: "잔금", h: ["잔금"] },
      { k: "비고", h: ["비고"] }
    ],
    date: ["계약일", "예정일"],
    need: [],
    scanSkip: ["완료일시", "잔금"],
    bounds: ["내용", "모델명", "진행메모", "고객명", "전화번호", "결제총액", "입금액", "비고"],
    keyCols: ["모델명", "내용"],
    resid: { k: "잔금", a: "결제총액", b: "입금액", guard: true }
  },

  inventory: {
    tab: "재고관리표 ver2",
    cols: [
      { k: "카테고리", h: ["카테고리", "대분류"], pos: 0 },
      { k: "제조사", h: ["제조사"] },
      { k: "연식", h: ["MY", "연식"] },
      { k: "모델명", h: ["모델", "모델명"] },
      { k: "색상", h: ["색상"] },
      { k: "사이즈", h: ["사이즈"] },
      { k: "1층", h: ["1층재고", "1층"] },
      { k: "복층", h: ["복층재고", "복층"] },
      { k: "2층조립", h: ["2층조립"] },
      { k: "4층박스", h: ["4층박스"] },
      { k: "총재고", h: ["총재고"] },
      { k: "권장소비자가격", h: ["권장소비자가격", "권장 소비자가"] },
      { k: "프레임", h: ["옵션1(프레임)", "옵션1(프레임&포크)", "프레임"] },
      { k: "변속", h: ["옵션2(변속)", "변속"] },
      { k: "브레이크", h: ["옵션3(브레이크)", "브레이크"] },
      { k: "무게", h: ["옵션4(무게,비고)", "무게"] },
      { k: "권장키", h: ["옵션5(권장키)", "권장키"] },
      { k: "비고", h: ["비고"] },
      { k: "관련링크", h: ["관련링크"] }
    ],
    date: [],
    need: ["모델명"],
    bounds: ["모델명"],
    keyCols: ["모델명"],
    resid: null,
    /* 시트에 총재고 열이 없으면 위치별 합계로 채운다 */
    sum: { k: "총재고", parts: ["1층", "복층", "2층조립", "4층박스"] }
  },

  tasks: {
    tab: "업무리포트",
    cols: [
      { k: "구분", h: ["구분"] },
      { k: "범주", h: ["범주"] },
      { k: "진행업무", h: ["진행업무"] },
      { k: "시작일", h: ["시작(예정일)", "시작일"] },
      { k: "마감일", h: ["마감(예정일)", "마감일"] },
      { k: "진행메모", h: ["진행메모"] },
      { k: "담당자", h: ["담당자"] },
      { k: "비고", h: ["비고(근무자코맨트)", "비고(근무자코멘트)", "비고"] }
    ],
    date: ["시작일", "마감일"],
    need: [],
    scanSkip: [],
    bounds: ["진행업무", "범주", "시작일", "마감일", "진행메모", "담당자", "비고"],
    keyCols: ["진행업무"],
    resid: null
  },

  /* 정비동의서 — 구글 폼 응답 원본 그대로 읽기 전용.
     헤더: 타임스탬프 · 고객확인란 · 성명 · 연락처 · 연령대 · 정비 접수 방문 일자 · 비고 · 2열 · 3열 · 4열 · 5열 · 1열 · V3 레코드 ID
     전화번호의 앞 0 이 사라지지 않도록 text:true (숫자 변환 안 함) */
  consent: {
    tab: "정비동의서",
    cols: [
      { k: "타임스탬프", h: ["타임스탬프"] },
      { k: "동의", h: ["고객확인란", "동의여부"] },
      { k: "고객명", h: ["성명", "고객명"] },
      { k: "전화번호", h: ["연락처", "전화번호"] },
      { k: "연령대", h: ["연령대"] },
      { k: "방문일", h: ["정비 접수 방문 일자", "방문일"] },
      { k: "비고", h: ["비고"] },
      { k: "참고2", h: ["2열"] },
      { k: "참고3", h: ["3열"] },
      { k: "참고4", h: ["4열"] },
      { k: "참고5", h: ["5열"] },
      { k: "참고1", h: ["1열"] },
      { k: "레코드ID", h: ["V3 레코드 ID", "V3레코드ID", "레코드ID"] }
    ],
    date: [],
    need: [],
    scanSkip: [],
    bounds: ["타임스탬프", "동의", "고객명", "전화번호", "연령대", "방문일", "비고", "참고1", "참고2", "참고3", "참고4", "참고5", "레코드ID"],
    keyCols: ["타임스탬프", "고객명"],
    resid: null,
    text: true,
    readOnly: true
  }
};

/* 예전 이름 (다른 코드에서 참고할 때) */
var SHEETS = {};

/* ---------------------------------------------------------- 시트 열기 */
var BOOK_CACHE = null; /* 한 실행 안에서 openById 를 한 번만 */
function book() {
  if (BOOK_CACHE) return BOOK_CACHE;
  if (BOOK_ID) {
    try {
      BOOK_CACHE = SpreadsheetApp.openById(BOOK_ID);
      return BOOK_CACHE;
    } catch (err) {
      /* 열 수 없으면 아래 getActive 로 넘어간다 */
    }
  }
  var active = SpreadsheetApp.getActive();
  if (active) { BOOK_CACHE = active; return active; }
  throw new Error("시트를 열 수 없습니다. BOOK_ID 와 공유 권한을 확인하세요: " + BOOK_ID);
}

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
  var fresh = String(p.fresh || "") === "1";
  var action = String(p.action || "all");
  try {
    if (action === "boot") {
      var boot = getBootCompact(fresh);
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        boot: true,
        book: BOOK_ID,
        repair: boot.repair,
        sales: boot.sales,
        tasks: boot.tasks,
        consent: boot.consent,
        attendance: boot.attendance
      });
    }
    if (action === "recent") {
      var rec = getRecentCompact(fresh);
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        recent: true,
        book: BOOK_ID,
        repair: rec.repair,
        sales: rec.sales,
        tasks: rec.tasks,
        consent: rec.consent,
        attendance: rec.attendance
      });
    }
    if (action === "attendance") {
      return out({ ok: true, generatedAt: iso(new Date()), compact: true, book: BOOK_ID, data: readAttendance() });
    }
    if (action === "tab") {
      var tabType = TYPE_ALIAS[p.tab] || p.tab;
      if (tabType === "attendance") {
        return out({ ok: true, generatedAt: iso(new Date()), compact: true, book: BOOK_ID, data: readAttendance() });
      }
      if (!TYPES[tabType]) return out({ ok: false, message: "알 수 없는 tab: " + p.tab });
      var gotTab = null;
      if (!fresh) {
        var cachedAll = cacheGetJSON(scriptCache(), cacheBase("all"));
        if (cachedAll && cachedAll[tabType]) gotTab = cachedAll[tabType];
      }
      if (!gotTab) gotTab = readSheetCompact(tabType);
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        tab: tabType,
        book: BOOK_ID,
        data: gotTab
      });
    }

    var all = getAllCompact(fresh);
    if (compact) {
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        book: BOOK_ID,
        repair: all.repair,
        sales: all.sales,
        inventory: all.inventory,
        tasks: all.tasks,
        consent: all.consent,
        attendance: all.attendance
      });
    }

    return out({
      ok: true,
      generatedAt: iso(new Date()),
      compact: false,
      book: BOOK_ID,
      repair: legacyRows(all.repair),
      sales: legacyRows(all.sales),
      inventory: legacyRows(all.inventory),
      tasks: legacyRows(all.tasks),
      consent: legacyRows(all.consent),
      attendance: all.attendance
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
      flushCache(); /* 다음 읽기가 새 재고를 받도록 */
      return out({ ok: true, updated: n });
    }
    if (action === "update") {
      var res = updateRow(body);
      if (res && res.ok) flushCache(); /* 고친 행이 다음 읽기에 바로 보이게 */
      return out(res);
    }
    if (action === "attendance") {
      var att = saveAttendance(body);
      if (att && att.ok) flushCache();
      return out(att);
    }

    var type = TYPE_ALIAS[body.type] || body.type;
    var def = TYPES[type];
    if (!def) return out({ ok: false, message: "알 수 없는 type: " + body.type });
    if (def.readOnly) return out({ ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab });
    var sheet = tabOf(def);
    if (!sheet) return out({ ok: false, message: "시트가 없습니다: " + def.tab });

    var ix = mapOf(sheet, def);           /* 앱 열 이름 → 시트 열 번호(0부터) */
    var rec = body.record || {};
    var last = sheet.getLastColumn();
    var row = [];
    for (var c = 0; c < last; c++) row.push("");
    for (var i = 0; i < def.cols.length; i++) {
      var k = def.cols[i].k;
      var at = ix[k];
      if (at === undefined) continue;
      var v = rec[k];
      if (v === undefined || v === null) v = "";
      if (def.date && def.date.indexOf(k) >= 0 && v !== "") v = toDate(v);
      row[at] = v;
    }

    var target = nextRow(sheet, ix, def);
    /* 잔액·잔금은 사장님이 시트에서 금액을 고쳐도 맞게 수식으로 넣는다 */
    if (def.resid) applyResid(row, ix, def.resid, target);
    /* 그 줄에 이미 들어 있는 사장님 수식(완료 일시 미러·잔금 계산)은 지우지 않고 그대로 둔다 */
    var keep = sheet.getRange(target, 1, 1, row.length).getFormulas()[0];
    for (var f = 0; f < keep.length; f++) if (keep[f]) row[f] = keep[f];
    sheet.getRange(target, 1, 1, row.length).setValues([row]);
    flushCache(); /* 방금 쓴 행이 다음 읽기에 바로 보이게 */
    return out({ ok: true, sheet: def.tab, row: target });
  } catch (err) {
    return out({ ok: false, message: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (ignore) { }
  }
}

/* 기존 행 수정 — 앱이 보낸 열만 바꾸고, 수식 칸(완료 일시·잔금 등)은 건드리지 않는다 */
function updateRow(body) {
  var type = TYPE_ALIAS[body.type] || body.type;
  var def = TYPES[type];
  if (!def) return { ok: false, message: "알 수 없는 type: " + body.type };
  if (def.readOnly) return { ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab };
  var sheet = tabOf(def);
  if (!sheet) return { ok: false, message: "시트가 없습니다: " + def.tab };

  var row = Math.floor(Number(body.row));
  if (!row || row < 2) return { ok: false, error: "row_not_found", message: "행 번호가 올바르지 않습니다" };
  var lastRow = sheet.getLastRow();
  if (row > lastRow) return { ok: false, error: "row_not_found", message: "시트에 없는 행입니다: " + row };

  var ix = mapOf(sheet, def);
  var lastCol = Math.max(sheet.getLastColumn(), 1);
  var range = sheet.getRange(row, 1, 1, lastCol);
  var vals = range.getValues()[0];
  var disp = range.getDisplayValues()[0];
  var forms = range.getFormulas()[0];

  /* 이 줄이 정말 기록 줄인지 확인 (빈 줄·머리글 줄 보호) */
  var bcols = boundsCols(ix, def);
  var hasContent = false;
  for (var bi = 0; bi < bcols.length; bi++) {
    if (String(disp[bcols[bi]] == null ? "" : disp[bcols[bi]]).trim() !== "") { hasContent = true; break; }
  }
  if (!hasContent) return { ok: false, error: "row_not_found", message: "빈 행은 수정할 수 없습니다" };

  /* 안전 확인 — 앱이 보고 있던 고객명·모델명(업무는 진행업무)이 그대로인지 */
  var expect = body.expect || {};
  for (var ek in expect) {
    if (!expect.hasOwnProperty(ek)) continue;
    var eat = ix[ek];
    if (eat === undefined) continue;
    var cur = String(disp[eat] == null ? "" : disp[eat]).trim();
    var want = String(expect[ek] == null ? "" : expect[ek]).trim();
    if (cur !== want) {
      return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 수정하지 않았습니다 (" + ek + ")" };
    }
  }

  var data = body.data || {};
  var touched = {};
  var updated = 0;

  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    if (!data.hasOwnProperty(k)) continue;
    var at = ix[k];
    if (at === undefined) continue;
    if (forms[at]) continue; /* 사장님 수식은 그대로 둔다 */
    if (def.resid && def.resid.k === k) continue; /* 잔액·잔금은 아래에서 수식으로 */
    var v = data[k];
    if (v === undefined || v === null) v = "";
    if (def.date && def.date.indexOf(k) >= 0 && v !== "") v = toDate(v);
    vals[at] = v;
    touched[at] = true;
    updated++;
  }

  /* 잔액·잔금: 수식이 있으면 그대로, 없으면 금액이 바뀐 경우 수식으로 되돌린다 */
  if (def.resid) {
    var atR = ix[def.resid.k];
    if (atR !== undefined && !forms[atR]) {
      if (data.hasOwnProperty(def.resid.k) || data.hasOwnProperty(def.resid.a) || data.hasOwnProperty(def.resid.b)) {
        var A = colName(ix[def.resid.a]) + row, B = colName(ix[def.resid.b]) + row;
        vals[atR] = def.resid.guard ? '=if(' + A + '<>"",' + A + "-" + B + ',"")' : "=" + A + "-" + B;
        touched[atR] = true;
        updated++;
      }
    }
  }

  /* 건드리지 않은 칸의 수식은 원래대로 되돌린다 (읽어 온 계산값으로 덮어쓰지 않게) */
  for (var c = 0; c < lastCol; c++) {
    if (!touched[c] && forms[c]) vals[c] = forms[c];
  }

  if (!updated) return { ok: true, sheet: def.tab, row: row, updated: 0 };
  range.setValues([vals]);
  return { ok: true, sheet: def.tab, row: row, updated: updated };
}

/* 시트를 손으로 고친 경우에도 캐시를 비운다 (간단 트리거 onEdit, 권한 승인 없이 동작) */
function onEdit() {
  flushCache();
}

/* 압축 형식의 {cols, rows} → 옛 형식(행마다 열 이름) */
function legacyRows(got) {
  var list = [];
  if (!got) return list;
  for (var r = 0; r < got.rows.length; r++) {
    var o = {};
    for (var c = 0; c < got.cols.length; c++) o[got.cols[c]] = got.rows[r][c];
    list.push(o);
  }
  return list;
}

/* 예전 형식: 행마다 열 이름을 붙인 객체 배열 */
function readSheet(type) {
  return legacyRows(readSheetCompact(type));
}

/* 압축 형식: { cols:[..., "_row"], rows:[[..., 시트행번호], ...] }
   표 범위를 한 번에 읽어 메모리에서 실제 내용이 있는 마지막 줄을 가림 →
   아래쪽에 깔린 빈 서식 줄(날짜·구분 기본값만 있는 줄)은 넣지 않는다.
   maxRows > 0 이면 마지막 maxRows 행만 남긴다(action=boot/recent 의 빠른 읽기). */
function readCompact(type, maxRows) {
  var def = TYPES[type];
  var empty = { cols: [], rows: [] };
  if (!def) return empty;
  var sheet = tabOf(def);
  if (!sheet) return empty;

  var ix = mapOf(sheet, def);
  var cols = [], take = [];
  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    cols.push(k);
    take.push(ix[k]); /* 없으면 undefined → 빈 값 */
  }
  var colsOut = cols.concat(["_row"]);
  var width = 0;
  for (var t = 0; t < take.length; t++) {
    if (take[t] !== undefined && take[t] + 1 > width) width = take[t] + 1;
  }
  var lastRow = sheet.getLastRow();
  if (!width || lastRow < 2) return { cols: colsOut, rows: [] };

  /* 표시값을 그대로 읽는다 → 셀마다 Date 변환(formatDate)을 하지 않아 훨씬 빠르다 */
  var values = sheet.getRange(2, 1, lastRow - 1, width).getDisplayValues();

  var needAt = (def.need || []).map(function (k) { return ix[k]; });
  var boundAt = boundsCols(ix, def);

  /* 실제 내용이 있는 마지막 줄 찾기 */
  var lastIdx = -1;
  for (var r = values.length - 1; r >= 0; r--) {
    var src = values[r];
    for (var b = 0; b < boundAt.length; b++) {
      if (String(src[boundAt[b]] == null ? "" : src[boundAt[b]]).trim() !== "") { lastIdx = r; break; }
    }
    if (lastIdx >= 0) break;
  }
  if (lastIdx < 0) return { cols: colsOut, rows: [] };

  var from = maxRows > 0 ? Math.max(0, lastIdx - maxRows + 1) : 0;
  var rows = [];
  for (var r2 = from; r2 <= lastIdx; r2++) {
    var src2 = values[r2];
    var skip = false;
    for (var n = 0; n < needAt.length; n++) {
      if (needAt[n] === undefined) continue;
      if (String(src2[needAt[n]] || "").trim() === "") { skip = true; break; }
    }
    if (skip) continue;

    /* 실제 내용이 있는 줄만 (날짜·구분 기본값만 깔린 빈 줄 제외) */
    var content = false;
    for (var b2 = 0; b2 < boundAt.length; b2++) {
      if (String(src2[boundAt[b2]] == null ? "" : src2[boundAt[b2]]).trim() !== "") { content = true; break; }
    }
    if (!content) continue;

    var row = [], blank = true;
    for (var k2 = 0; k2 < cols.length; k2++) {
      var v = cellVal(def, src2, take[k2]);
      if (v !== "" && v !== 0) blank = false;
      row.push(v);
    }
    if (blank) continue;

    /* 총재고 열이 시트에 없으면 위치별 합계로 채운다 */
    if (def.sum && ix[def.sum.k] === undefined) {
      var pos = cols.indexOf(def.sum.k), total = 0;
      for (var s = 0; s < def.sum.parts.length; s++) total += Number(row[cols.indexOf(def.sum.parts[s])]) || 0;
      if (pos >= 0) row[pos] = total;
    }
    row.push(r2 + 2); /* _row: 시트의 1-based 행 번호 */
    rows.push(row);
  }
  return { cols: colsOut, rows: rows };
}

function readSheetCompact(type) {
  return readCompact(type, 0);
}

/* 마지막 maxRows 행만 읽는다 (action=recent 용) — 전체를 읽지 않고
   keyCols 첫 열을 한 번 훑어 마지막 기록 줄을 찾은 뒤 그 근처만 읽는다. */
function readTailCompact(type, maxRows) {
  var def = TYPES[type];
  var empty = { cols: [], rows: [] };
  if (!def) return empty;
  var sheet = tabOf(def);
  if (!sheet) return empty;
  var ix = mapOf(sheet, def);
  var cols = [], take = [];
  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    cols.push(k);
    take.push(ix[k]);
  }
  var colsOut = cols.concat(["_row"]);
  var width = 0;
  for (var t = 0; t < take.length; t++) {
    if (take[t] !== undefined && take[t] + 1 > width) width = take[t] + 1;
  }
  var lastRow = sheet.getLastRow();
  if (!width || lastRow < 2) return { cols: colsOut, rows: [] };

  /* 작은 탭(업무 등)은 통째로 읽는 편이 적은 호출로 끝난다 */
  if (lastRow - 1 <= maxRows + 50) return readCompact(type, maxRows);

  /* keyCols 첫 열 한 번 훑어 마지막 기록 줄 찾기 */
  var probeKey = (def.keyCols && def.keyCols.length) ? def.keyCols[0] : def.cols[0].k;
  var pat = ix[probeKey];
  var top = 1;
  if (pat !== undefined) {
    var pv = sheet.getRange(2, pat + 1, lastRow - 1, 1).getDisplayValues();
    for (var r = pv.length - 1; r >= 0; r--) {
      if (String(pv[r][0] == null ? "" : pv[r][0]).trim() !== "") { top = r + 2; break; }
    }
  }
  if (top < 2) return readCompact(type, maxRows); /* 마지막 줄을 못 찾으면 전체로 */
  var start = Math.max(2, top - maxRows + 1);
  var values = sheet.getRange(start, 1, top - start + 1, width).getDisplayValues();
  return buildCompactRows(values, start, def, ix, cols, take);
}

/* start 행부터 읽어 온 표시값 배열을 압축 행들로 만든다 */
function buildCompactRows(values, start, def, ix, cols, take) {
  var colsOut = cols.concat(["_row"]);
  var needAt = (def.need || []).map(function (k) { return ix[k]; });
  var boundAt = boundsCols(ix, def);
  var rows = [];
  for (var r = 0; r < values.length; r++) {
    var src = values[r];
    var skip = false;
    for (var n = 0; n < needAt.length; n++) {
      if (needAt[n] === undefined) continue;
      if (String(src[needAt[n]] || "").trim() === "") { skip = true; break; }
    }
    if (skip) continue;
    var content = false;
    for (var b = 0; b < boundAt.length; b++) {
      if (String(src[boundAt[b]] == null ? "" : src[boundAt[b]]).trim() !== "") { content = true; break; }
    }
    if (!content) continue;
    var row = [], blank = true;
    for (var k = 0; k < cols.length; k++) {
      var v = cellVal(def, src, take[k]);
      if (v !== "" && v !== 0) blank = false;
      row.push(v);
    }
    if (blank) continue;
    if (def.sum && ix[def.sum.k] === undefined) {
      var pos = cols.indexOf(def.sum.k), total = 0;
      for (var s = 0; s < def.sum.parts.length; s++) total += Number(row[cols.indexOf(def.sum.parts[s])]) || 0;
      if (pos >= 0) row[pos] = total;
    }
    row.push(start + r);
    rows.push(row);
  }
  return { cols: colsOut, rows: rows };
}

/* ---------------------------------------------------------- 탭·열 찾기 */
function normHeader(v) {
  return String(v == null ? "" : v).replace(/[\s\u00a0"'`]/g, "");
}

/* 탭 이름으로 시트를 찾는다. 띄어쓰기·대소문자가 조금 달라도 찾는다. */
function tabOf(def) {
  var ss = book();
  var want = normHeader(def.tab);
  var byName = ss.getSheetByName(def.tab);
  if (byName) return byName;
  var sheets = ss.getSheets();
  for (var i = 0; i < sheets.length; i++) {
    if (normHeader(sheets[i].getName()) === want) return sheets[i];
  }
  return null;
}

/* 앱 열 이름 → 시트 열 번호(0부터). 한 실행 안에서는 MAP_CACHE,
   실행이 바뀌어도 헤더를 매번 읽지 않도록 CacheService 에도 작게 담아 둔다. */
var MAP_CACHE = {};
function mapOf(sheet, def) {
  var key = sheet.getSheetId() + "|" + def.tab;
  if (MAP_CACHE[key]) return MAP_CACHE[key];
  var cache = scriptCache();
  var cbase = cacheBase("map:" + def.tab);
  var hit = cacheGetJSON(cache, cbase);
  if (hit) { MAP_CACHE[key] = hit; return hit; }

  var last = Math.max(sheet.getLastColumn(), 1);
  var raw = sheet.getRange(1, 1, 1, last).getValues()[0];
  var heads = raw.map(normHeader);

  var ix = {};
  for (var i = 0; i < def.cols.length; i++) {
    var c = def.cols[i];
    var found = undefined; /* 매 열마다 반드시 초기화 — var found; 만 쓰면 앞 열의 결과가 남는다 */
    for (var a = 0; a < c.h.length; a++) {
      var want = normHeader(c.h[a]);
      for (var col = 0; col < heads.length; col++) {
        if (heads[col] === want) { found = col; break; }
      }
      if (found !== undefined) break;
    }
    /* 헤더 글자가 비어 있는 열(예: 재고관리표 A열)은 위치로 잡는다 */
    if (found === undefined && c.pos !== undefined && (heads[c.pos] === "" || heads[c.pos] === undefined)) {
      found = c.pos;
    }
    if (found !== undefined) ix[c.k] = found;
  }
  MAP_CACHE[key] = ix;
  cachePutJSON(cache, cbase, ix);
  return ix;
}

/* 실제 기록 줄을 가리는 열들 (0부터). def.bounds 가 없으면 매핑된 전체 열 */
function boundsCols(ix, def) {
  var keys = (def.bounds && def.bounds.length) ? def.bounds : null;
  var out = [];
  if (keys) {
    for (var i = 0; i < keys.length; i++) {
      var at = ix[keys[i]];
      if (at !== undefined && out.indexOf(at) < 0) out.push(at);
    }
  }
  if (!out.length) {
    for (var j = 0; j < def.cols.length; j++) {
      var a = ix[def.cols[j].k];
      if (a !== undefined && out.indexOf(a) < 0) out.push(a);
    }
  }
  return out;
}

/* 표의 실제 마지막 기록 줄 (1-based).
   getLastRow() 는 표 밖에 남은 메모·ID(예: 자전거판매 현황표 Z1155)나 아래쪽에 깔린 수식·기본값 때문에
   엉뚱하게 큰 값을 주므로, 먼저 keyCols 열들을 한 열씩 훑어 마지막 내용 줄을 찾는다. */
function findTableLastRow(sheet, ix, def) {
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) return 1;
  var b = boundsCols(ix, def);
  if (!b.length) return lastRow;

  var probes = [];
  var pk = def.keyCols || [];
  for (var k = 0; k < pk.length; k++) {
    var at = ix[pk[k]];
    if (at !== undefined && b.indexOf(at) >= 0 && probes.indexOf(at) < 0) probes.push(at);
  }
  if (!probes.length) probes = b.slice(0, 2);
  probes = probes.slice(0, 2);

  var top = 1;
  for (var p = 0; p < probes.length; p++) {
    var col = probes[p];
    var vals = sheet.getRange(2, col + 1, lastRow - 1, 1).getDisplayValues();
    for (var r = vals.length - 1; r >= 0; r--) {
      if (String(vals[r][0] == null ? "" : vals[r][0]).trim() !== "") {
        if (r + 2 > top) top = r + 2;
        break;
      }
    }
  }
  /* 훑은 열이 비어 있는 줄이 바로 아래에 남아 있을 수 있어 40줄까지는 다른 열도 확인 */
  if (top >= 2) {
    var checkTo = Math.min(lastRow, top + 40);
    if (checkTo > top) {
      var others = b.filter(function (c) { return probes.indexOf(c) < 0; });
      if (others.length) {
        var min = Math.min.apply(null, others), max = Math.max.apply(null, others);
        var tail = sheet.getRange(top + 1, min + 1, checkTo - top, max - min + 1).getDisplayValues();
        for (var i = tail.length - 1; i >= 0; i--) {
          for (var j = 0; j < others.length; j++) {
            if (String(tail[i][others[j] - min] == null ? "" : tail[i][others[j] - min]).trim() !== "") {
              return top + 1 + i;
            }
          }
        }
      }
    }
    return top;
  }

  /* keyCols 로는 못 찾았으면 예전처럼 getLastRow 기준으로 되돌린다 */
  return lastRow;
}

/* 앱이 쓸 줄 번호 — 표의 실제 마지막 줄 + 1 */
function nextRow(sheet, ix, def) {
  var last = findTableLastRow(sheet, ix, def);
  if (!last || last < 1) last = 1;
  return last + 1;
}

/* 잔액·잔금 수식 */
function applyResid(row, ix, spec, target) {
  var at = ix[spec.k], a = ix[spec.a], b = ix[spec.b];
  if (at === undefined || a === undefined || b === undefined) return;
  var A = colName(a) + target, B = colName(b) + target;
  row[at] = spec.guard
    ? '=if(' + A + '<>"",' + A + "-" + B + ',"")'
    : "=" + A + "-" + B;
}

/* 0 → A, 26 → AA */
function colName(i) {
  var s = "";
  i = Number(i) + 1;
  while (i > 0) {
    var m = (i - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    i = Math.floor((i - 1) / 26);
  }
  return s;
}

/* 'yyyy-MM-dd' → 시트 날짜 셀에 들어갈 Date (그 시트의 시간대 기준 0시) */
function toDate(v) {
  var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v));
  if (!m) return v;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

/* ---------------------------------------------------------- 캐시 */
/* CacheService 는 키 하나에 100KB 까지만 담을 수 있다.
   전체 응답(약 380KB)은 gzip → base64 로 줄인 뒤 90,000자 이하 조각(chunk)으로 나눠 담고,
   조각 수는 <base>:m 에 적는다. 읽기는 getAll 로 한 번에 가져온다. */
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
function cacheBase(tag) {
  return CACHE_VER + ":" + tokenTag() + ":" + tag;
}
function cacheGetJSON(cache, base) {
  if (!cache) return null;
  try {
    var metaRaw = cache.get(base + ":m");
    if (!metaRaw) return null;
    var meta = JSON.parse(metaRaw);
    var n = Number(meta && meta.n) || 0;
    if (n < 1) return null;
    var keys = [];
    for (var i = 0; i < n; i++) keys.push(base + ":" + i);
    var map = cache.getAll(keys);
    var txt = "";
    for (var j = 0; j < n; j++) {
      var part = map[keys[j]];
      if (part === undefined || part === null) return null;
      txt += part;
    }
    if (meta.gz) {
      var blob = Utilities.ungzip(Utilities.newBlob(Utilities.base64Decode(txt), "application/octet-stream", "c.gz"));
      txt = blob.getDataAsString();
    }
    return JSON.parse(txt);
  } catch (ignore) {
    return null;
  }
}
function packJSON(obj) {
  var txt = JSON.stringify(obj);
  try {
    var gz = Utilities.gzip(Utilities.newBlob(txt, "text/plain", "c.json"));
    return { gz: true, txt: Utilities.base64Encode(gz.getBytes()) };
  } catch (ignore) {
    return { gz: false, txt: txt };
  }
}
function cachePutJSON(cache, base, obj) {
  if (!cache) return;
  try {
    var packed = packJSON(obj);
    var txt = packed.txt;
    var n = Math.ceil(txt.length / CACHE_CHUNK) || 1;
    if (n > CACHE_SLOTS) return; /* 너무 크면 캐시를 건너뛴다 */
    var map = {};
    var pos = 0;
    for (var i = 0; i < n; i++) {
      var end = Math.min(txt.length, pos + CACHE_CHUNK);
      /* 서로게이트 쌍(이모지 등) 중간을 자르지 않는다 */
      if (end < txt.length) {
        var ch = txt.charCodeAt(end - 1);
        if (ch >= 0xD800 && ch <= 0xDBFF) end--;
      }
      map[base + ":" + i] = txt.slice(pos, end);
      pos = end;
    }
    cache.putAll(map, CACHE_SEC);
    cache.put(base + ":m", JSON.stringify({ n: n, gz: packed.gz, len: txt.length }), CACHE_SEC);
  } catch (ignore) { }
}
function flushCache() {
  var cache = scriptCache();
  if (!cache) return;
  var keys = [];
  ["all", "fast"].forEach(function (tag) {
    var base = cacheBase(tag);
    keys.push(base + ":m");
    for (var i = 0; i < CACHE_SLOTS; i++) keys.push(base + ":" + i);
  });
  /* 예전 키(ymops6)도 함께 지운다 */
  Object.keys(TYPES).forEach(function (k) {
    keys.push("ymops6:" + tokenTag() + ":" + k + ":c");
    keys.push("ymops6:" + tokenTag() + ":" + k + ":f");
  });
  try { cache.removeAll(keys); } catch (ignore) { }
}

/* 전체 4개 탭 (조각 캐시) */
function getAllCompact(fresh) {
  var cache = scriptCache();
  var base = cacheBase("all");
  if (!fresh) {
    var hit = cacheGetJSON(cache, base);
    if (hit) return hit;
  }
  var data = {
    repair: readSheetCompact("repair"),
    sales: readSheetCompact("sales"),
    inventory: readSheetCompact("inventory"),
    tasks: readSheetCompact("tasks"),
    consent: readSheetCompact("consent"),
    attendance: readAttendance()
  };
  cachePutJSON(cache, base, data);
  /* 전체를 새로 읽을 때는 빠른 반영 캐시(fast)도 같이 맞춰 둔다
     (시트에서 행을 지운 뒤 onEdit 이 안 돌아도 full 동기화 한 번이면 boot/recent 도 최신) */
  cachePutJSON(cache, cacheBase("fast"), {
    repair: sliceTail(data.repair, RECENT_REPAIR),
    sales: sliceTail(data.sales, RECENT_SALES),
    tasks: data.tasks,
    consent: sliceTail(data.consent, RECENT_CONSENT),
    attendance: data.attendance
  });
  return data;
}

/* 빠른 반영용 한 벌 — 최근 정비 80행 + 최근 판매 50행 + 업무 전체 (조각 캐시).
   boot 와 recent 가 같은 캐시를 써서, 둘 중 하나만 받아도 다음 요청이 바로 캐시 적중한다. */
function getFastCompact(fresh) {
  var cache = scriptCache();
  var base = cacheBase("fast");
  if (!fresh) {
    var hit = cacheGetJSON(cache, base);
    if (hit) return hit;
  }
  var data = {
    repair: readTailCompact("repair", RECENT_REPAIR + 10),
    sales: readTailCompact("sales", RECENT_SALES + 10),
    tasks: readSheetCompact("tasks"),
    consent: sliceTail(readTailCompact("consent", RECENT_CONSENT + 10), RECENT_CONSENT),
    attendance: readAttendance()
  };
  /* 읽어 온 최근 행을 최종 개수로 자른다 (빈 서식 줄이 섞였을 때를 대비해 +10 여유) */
  data.repair = sliceTail(data.repair, RECENT_REPAIR);
  data.sales = sliceTail(data.sales, RECENT_SALES);
  cachePutJSON(cache, base, data);
  return data;
}
function sliceTail(got, n) {
  if (!got || !got.rows || got.rows.length <= n) return got;
  return { cols: got.cols, rows: got.rows.slice(got.rows.length - n) };
}
function getBootCompact(fresh) {
  var fast = getFastCompact(fresh);
  return {
    repair: sliceTail(fast.repair, BOOT_REPAIR),
    sales: sliceTail(fast.sales, BOOT_SALES),
    tasks: fast.tasks,
    /* 최근 동의서 30건(약 4~6KB)만 — 앱 시작 속도를 지키면서 방금 QR 접수된 동의서를 바로 보여 준다 */
    consent: sliceTail(fast.consent, RECENT_CONSENT),
    /* 출퇴근은 원장 + 기존 탭 파싱 합쳐도 작다(수십 줄) — 시작할 때 바로 보여 준다 */
    attendance: fast.attendance
  };
}
function getRecentCompact(fresh) {
  return getFastCompact(fresh);
}

/* ---------------------------------------------------------- 재고 위치 맞추기 */
function setStock(body) {
  var def = TYPES.inventory;
  var sheet = tabOf(def);
  if (!sheet) throw new Error("재고 탭이 없습니다: " + def.tab);

  var ix = mapOf(sheet, def);
  if (ix["모델명"] === undefined) throw new Error("모델 열이 없습니다: " + def.tab);

  var last = findTableLastRow(sheet, ix, def);
  var width = 0;
  for (var c = 0; c < def.cols.length; c++) {
    var at0 = ix[def.cols[c].k];
    if (at0 !== undefined && at0 + 1 > width) width = at0 + 1;
  }
  if (last < 2 || !width) return 0;
  var data = sheet.getRange(2, 1, last - 1, width).getValues();
  var count = 0;
  var locs = body.locations || {};
  for (var r = 0; r < data.length; r++) {
    var model = String(data[r][ix["모델명"]] || "").trim();
    if (model !== String(body.model || "").trim()) continue;
    if (body.color && ix["색상"] !== undefined && String(data[r][ix["색상"]] || "").trim() !== String(body.color).trim()) continue;
    if (body.size && ix["사이즈"] !== undefined && !sameNum(data[r][ix["사이즈"]], body.size)) continue;

    var total = 0;
    for (var i = 0; i < def.sum.parts.length; i++) {
      var loc = def.sum.parts[i];
      var at = ix[loc];
      if (at === undefined) continue;
      var next = locs[loc] !== undefined ? Number(locs[loc]) || 0 : Number(data[r][at]) || 0;
      if (locs[loc] !== undefined) sheet.getRange(r + 2, at + 1).setValue(next);
      total += next;
    }
    var totAt = ix["총재고"];
    if (totAt !== undefined) sheet.getRange(r + 2, totAt + 1).setValue(total);
    count++;
  }
  return count;
}

/* ---------------------------------------------------------- 출퇴근 */
/* 앱이 쓰는 출퇴근 원장 탭 — 날짜·직원 한 줄에 하루 기록 하나.
   기존 '출퇴근 관리' 탭은 사람이 보기 좋게 블록으로 그려져 있어 그대로 두고(읽기 전용),
   앱에서 찍은 출퇴근은 이 새 탭에 쌓는다. 앱 화면은 둘을 날짜·직원 기준으로 합쳐 보여 준다. */
var ATT_TAB = "출퇴근기록";
var ATT_LEGACY_TAB = "출퇴근 관리";
var ATT_HEAD = ["날짜", "직원", "출근", "외출", "복귀", "퇴근", "근무분", "외출분", "이벤트", "비고", "갱신"];
var ATT_LABELS = ["출근", "외출", "복귀", "퇴근"];

function attEnsureSheet() {
  var ss = book();
  var sh = ss.getSheetByName(ATT_TAB);
  if (sh) return sh;
  sh = ss.insertSheet(ATT_TAB);
  sh.getRange(1, 1, 1, ATT_HEAD.length).setValues([ATT_HEAD]).setFontWeight("bold");
  sh.setFrozenRows(1);
  try {
    sh.setColumnWidth(1, 96);
    sh.setColumnWidth(2, 84);
    sh.setColumnWidth(9, 260);
    sh.setColumnWidth(10, 200);
    sh.setColumnWidth(11, 140);
  } catch (ignore) { }
  return sh;
}

/* "9:50:56" / "09:50" → "09:50:56" */
function attTimeText(v) {
  var m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?/.exec(String(v == null ? "" : v).trim());
  if (!m) return "";
  var h = Number(m[1]), mi = Number(m[2]), s = Number(m[3] || 0);
  if (h > 23 || mi > 59 || s > 59) return "";
  return pad2(h) + ":" + pad2(mi) + ":" + pad2(s);
}
function attMin(v) {
  var t = attTimeText(v);
  if (!t) return null;
  var p = t.split(":");
  return Number(p[0]) * 60 + Number(p[1]);
}

/* events → [{label, at, time}] */
function attEventsOf(src) {
  var raw = src && src.events;
  if (typeof raw === "string") {
    try { raw = JSON.parse(raw); } catch (e) { raw = null; }
  }
  if (!raw || !raw.length) {
    raw = [];
    for (var k = 0; k < ATT_LABELS.length; k++) {
      var lab = ATT_LABELS[k];
      var t = src && src[lab];
      if (t) raw.push([lab, t]);
    }
  }
  var out = [];
  for (var i = 0; i < raw.length; i++) {
    var e = raw[i];
    var label = e && e.length !== undefined ? e[0] : (e && e.label);
    var time = e && e.length !== undefined ? e[1] : (e && e.time);
    if (ATT_LABELS.indexOf(String(label)) < 0) continue;
    var at = attMin(time);
    if (at === null) continue;
    out.push({ label: String(label), at: at, time: attTimeText(time) });
  }
  out.sort(function (a, b) { return a.at - b.at; });
  return out;
}

/* 근무 분 — 출근→외출/퇴근 사이만 센다. 안 끝난 기록은 0(앱이 지금 시각으로 계산). */
function attMinutesOf(ev) {
  var worked = 0, outing = 0, pending = null, inAt = null, outAt = null, gap = null, count = 0;
  for (var i = 0; i < ev.length; i++) {
    var e = ev[i];
    if (e.label === "출근") { if (pending === null) { pending = e.at; if (inAt === null) inAt = e.at; } }
    else if (e.label === "복귀") { if (pending === null) { pending = e.at; if (inAt === null) inAt = e.at; } if (gap !== null) { outing += Math.max(0, e.at - gap); gap = null; } }
    else if (e.label === "외출") { if (pending !== null) { worked += Math.max(0, e.at - pending); pending = null; } gap = e.at; if (e.label === "외출") count++; }
    else if (e.label === "퇴근") {
      if (pending !== null) { worked += Math.max(0, e.at - pending); pending = null; }
      if (gap !== null) { outing += Math.max(0, e.at - gap); gap = null; }
      outAt = e.at;
    }
  }
  /* gross = 출근~퇴근(안 끝났으면 지금까지가 아니라 마지막 출근 시각) — 시트 '근무시간'과 같은 기준 */
  var gross = inAt === null ? 0 : Math.max(0, (outAt === null ? inAt : outAt) - inAt);
  return { net: Math.max(0, Math.round(worked)), gross: Math.round(gross), outing: Math.max(0, Math.round(outing)), inAt: inAt, outAt: outAt, count: count };
}

function attRowObj(date, staff, events, note, source, rowNum) {
  var ev = attEventsOf({ events: events });
  var m = attMinutesOf(ev);
  var first = {}, last = {};
  for (var i = 0; i < ev.length; i++) {
    if (first[ev[i].label] === undefined) first[ev[i].label] = ev[i].time;
    last[ev[i].label] = ev[i].time;
  }
  return {
    날짜: date, 직원: staff,
    출근: first["출근"] || "", 외출: last["외출"] || "", 복귀: last["복귀"] || "", 퇴근: last["퇴근"] || "",
    근무분: m.gross, 외출분: m.outing,
    이벤트: JSON.stringify(ev.map(function (e) { return [e.label, e.time]; })),
    비고: String(note || ""),
    출처: source || "앱",
    _row: rowNum
  };
}

/* 기존 '출퇴근 관리' 탭(블록 그리기) 읽기 — 직원 열 쌍은 2행의 '구분' 칸으로 찾는다 */
function readLegacyAttendance() {
  var res = { staff: [], rows: [] };
  var sh = null;
  try { sh = book().getSheetByName(ATT_LEGACY_TAB); } catch (e) { sh = null; }
  if (!sh) return res;
  var lastRow = Math.min(Math.max(sh.getLastRow(), 1), 400);
  var lastCol = Math.min(Math.max(sh.getLastColumn(), 1), 12);
  if (lastRow < 3 || lastCol < 3) return res;
  var vals = sh.getRange(1, 1, lastRow, lastCol).getDisplayValues();
  var pairs = [];
  for (var c = 1; c < lastCol; c++) {
    if (String(vals[1][c] || "").trim() !== "구분") continue;
    var name = String(vals[0][c] || "").trim();
    if (!name) continue;
    pairs.push({ name: name, c: c });
    if (res.staff.indexOf(name) < 0) res.staff.push(name);
  }
  if (!pairs.length) return res;
  var byKey = {}, list = [];
  var curDate = "";
  for (var r = 2; r < vals.length; r++) {
    var d = normFast(vals[r][0]);
    if (/^\d{4}-\d{2}-\d{2}$/.test(String(d))) curDate = d;
    if (!curDate) continue;
    for (var p = 0; p < pairs.length; p++) {
      var label = String(vals[r][pairs[p].c] || "").trim();
      if (ATT_LABELS.indexOf(label) < 0) continue;
      var time = attTimeText(vals[r][pairs[p].c + 1]);
      if (!time) continue;
      var key = curDate + "|" + pairs[p].name;
      if (!byKey[key]) { byKey[key] = { date: curDate, staff: pairs[p].name, events: [] }; list.push(byKey[key]); }
      byKey[key].events.push([label, time]);
    }
  }
  /* 같은 날 같은 직원이 여러 블록으로 나뉘어 있어도(옛 기록) 한 줄로 합치고, 같은 시각 같은 동작은 한 번만 센다 */
  for (var i = 0; i < list.length; i++) {
    var g = list[i];
    var ev = attEventsOf({ events: g.events });
    var out = [], used = {};
    for (var k = 0; k < ev.length; k++) {
      var tg = ev[k].label + ev[k].time;
      if (used[tg]) continue;
      used[tg] = 1;
      out.push([ev[k].label, ev[k].time]);
    }
    res.rows.push(attRowObj(g.date, g.staff, out, "", "시트", null));
  }
  return res;
}

/* 앱 원장(출퇴근기록) 읽기 */
function readAppAttendance() {
  var sh = null;
  try { sh = book().getSheetByName(ATT_TAB); } catch (e) { sh = null; }
  if (!sh) return [];
  var last = sh.getLastRow();
  if (last < 2) return [];
  var width = Math.max(sh.getLastColumn(), ATT_HEAD.length);
  var vals = sh.getRange(2, 1, last - 1, width).getDisplayValues();
  var rows = [];
  for (var i = 0; i < vals.length; i++) {
    var date = normFast(vals[i][0]);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(date))) continue;
    var staff = String(vals[i][1] || "").trim();
    if (!staff) continue;
    var ev = attEventsOf({ events: vals[i][8] || [], 출근: vals[i][2], 외출: vals[i][3], 복귀: vals[i][4], 퇴근: vals[i][5] });
    rows.push(attRowObj(date, staff, ev.map(function (e) { return [e.label, e.time]; }), vals[i][9] || "", "앱", i + 2));
  }
  return rows;
}

/* 두 곳을 날짜·직원으로 합친다 — 앱 원장이 있으면 그 줄이 이긴다 */
function readAttendance() {
  var legacy = readLegacyAttendance();
  var appRows = readAppAttendance();
  var staff = legacy.staff.slice();
  appRows.forEach(function (r) { if (staff.indexOf(r.직원) < 0) staff.push(r.직원); });
  var map = {}, out = [];
  legacy.rows.forEach(function (r) { map[r.날짜 + "|" + r.직원] = r; out.push(r); });
  appRows.forEach(function (r) {
    var k = r.날짜 + "|" + r.직원;
    if (map[k]) {
      for (var i = 0; i < out.length; i++) if (out[i] === map[k]) { out[i] = r; break; }
    } else { out.push(r); }
    map[k] = r;
  });
  out.sort(function (a, b) { return String(a.날짜).localeCompare(String(b.날짜)) || String(a.직원).localeCompare(String(b.직원)); });
  return { staff: staff, cols: ATT_HEAD.concat(["출처", "_row"]), rows: out };
}

/* 출근·외출·복귀·퇴근 — 같은 날 같은 직원 줄을 찾아 덮어쓰고, 없으면 새 줄.
   body.remove = true 면 그 날 줄을 지운다(앱에서 기록을 모두 지웠을 때). */
function saveAttendance(body) {
  var date = normFast(body.date || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(date))) return { ok: false, error: "bad_date", message: "날짜가 올바르지 않습니다" };
  var staff = String(body.staff || "").trim();
  if (!staff) return { ok: false, error: "bad_staff", message: "직원 이름이 없습니다" };
  var sh = attEnsureSheet();
  var last = sh.getLastRow();
  var target = 0;
  if (last >= 2) {
    var keys = sh.getRange(2, 1, last - 1, 2).getDisplayValues();
    for (var i = 0; i < keys.length; i++) {
      if (normFast(keys[i][0]) === date && String(keys[i][1] || "").trim() === staff) { target = i + 2; break; }
    }
  }
  if (body.remove) {
    if (target) sh.deleteRow(target);
    return { ok: true, removed: target ? 1 : 0, date: date, staff: staff };
  }
  var ev = attEventsOf(body);
  if (!ev.length) return { ok: false, error: "bad_events", message: "출퇴근 시각이 없습니다" };
  var obj = attRowObj(date, staff, ev.map(function (e) { return [e.label, e.time]; }), body.note || "", "앱", null);
  var row = [obj.날짜, obj.직원, obj.출근, obj.외출, obj.복귀, obj.퇴근, obj.근무분, obj.외출분, obj.이벤트, obj.비고,
    Utilities.formatDate(new Date(), Session.getScriptTimeZone() || "Asia/Seoul", "yyyy-MM-dd HH:mm")];
  if (target) {
    sh.getRange(target, 1, 1, row.length).setValues([row]);
  } else {
    target = Math.max(last + 1, 2);
    sh.getRange(target, 1, 1, row.length).setValues([row]);
  }
  return { ok: true, row: target, date: obj.날짜, staff: staff, events: ev.map(function (e) { return [e.label, e.time]; }), minutes: obj.근무분 };
}

function sameNum(a, b) {
  var x = String(a == null ? "" : a).replace(/[,\s]/g, "").replace(/\.0+$/, "");
  var y = String(b == null ? "" : b).replace(/[,\s]/g, "").replace(/\.0+$/, "");
  return x === y;
}

/* ---------------------------------------------------------- 도구 */
/* 셀 값 하나를 앱이 쓰는 형식으로. def.text 탭(정비동의서 등)은 숫자 변환 없이 글자 그대로 둔다
   (전화번호 010… 의 앞 0 이 사라지지 않게). */
function cellVal(def, src, at) {
  if (at === undefined) return "";
  var raw = src[at];
  if (def && def.text) return raw == null ? "" : String(raw).trim();
  return normFast(raw);
}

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
  /* 26. 6. 8 (시트 표시 서식 'yy. mm. dd') → 2026-06-08 */
  var y = /^(\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?$/.exec(s);
  if (y) return "20" + y[1] + "-" + pad2(y[2]) + "-" + pad2(y[3]);
  /* 2026-01-05T09:00:00… / 2026-01-05 09:00:00 → 날짜만 */
  var t = /^(\d{4}-\d{2}-\d{2})[T\s]\d{1,2}:\d{2}/.exec(s);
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
