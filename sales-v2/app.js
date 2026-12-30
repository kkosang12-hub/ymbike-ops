/* =========================================================================
   YMBike 판매상담 V2 · app.js (초고속 3초 컷 상담형)
   레이아웃 v3:
     · 슬림 사이드바(184px, 접기 가능) + 상단 1줄 컨트롤(키·예산·장르)
     · 결과는 50:50 두 컬럼 — 왼쪽 '매장 보유' / 오른쪽 '수입사 주문 가능'
   - 의존성 0 (순수 바닐라 JS) · GitHub Pages 정적 배포용
   - 데이터: data.js = 실제 매장 재고 스냅샷(재고관리표 ver2) · catalog-data.js = 수입사 8곳 카탈로그
             → 열 때마다 백그라운드에서 읽기 전용 /exec 라이브로 최신 수량 자동 갱신
   ========================================================================= */
(function () {
  "use strict";

  /* ───────────────────────── 기본 상수 / 유틸 ───────────────────────── */
  var CFG = window.YMBIKE_V2_CONFIG;
  var IMPORTERS = window.BIKE_IMPORTERS || [];
  var STOCK = window.YMBIKE_V2_STOCK || window.YMBIKE_V2_SAMPLE || { bikes: [] };
  var CATALOG = window.YMBIKE_V2_CATALOG || { rows: [], importers: [] };
  var LS_KEY = "ymbike.salesV2.settings.v1";
  var LS_DISCOUNT_KEY = "ymbike.salesV2.discounts.v1";
  var LS_SERVICE_KEY = "ymbike.salesV2.services.v1";
  var LS_SPLIT_KEY = "ymbike.salesV2.splitRatio.v1";
  var LS_ZOOM_KEY = "ymbike.salesV2.uiScale.v1";
  var ZOOM_PRESETS = [0.8, 0.9, 1.0, 1.1, 1.2];
  var SPLIT_MIN = 0.30, SPLIT_MAX = 0.70;
  var FLOORS = ["1층", "복층", "2층", "4층"];
  var PER_COL = CFG.columnTopCount || 5;

  /* 비교함 할인 빠른 버튼 · 추가 용품/서비스 빠른 칩 (기본 참고 단가) */
  var DISCOUNT_QUICK = [0, 5, 10, 15, 20];
  var SERVICE_QUICK = [
    { name: "헬멧", price: 50000 }, { name: "후미등", price: 25000 }, { name: "전조등", price: 30000 },
    { name: "물통케이지", price: 15000 }, { name: "자물쇠", price: 20000 }, { name: "펌프", price: 25000 },
    { name: "벨", price: 8000 }, { name: "거치대", price: 20000 }
  ];

  var GENRE_META = {
    "로드":       { code: "ROAD",   tone: "road" },
    "MTB":        { code: "MTB",    tone: "mtb" },
    "하이브리드": { code: "HYBRID", tone: "hybrid" },
    "그래블":     { code: "GRAVEL", tone: "gravel" },
    "미니벨로":   { code: "MINI",   tone: "mini" },
    "전기":       { code: "E-BIKE", tone: "electric" },
    "아동":       { code: "KIDS",   tone: "kids" },
    "프레임":     { code: "FRAME",  tone: "frame" },
    "기타":       { code: "ETC",    tone: "frame" }
  };

  var ICON_X = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  var ICON_QR = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><path d="M14 14h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z" fill="currentColor" stroke="none"/></svg>';
  var LS_MEMO_KEY = "ymbike.salesV2.memos.v1";
  var INST_OPTIONS = [6, 12];
  var LB_ZOOMS = [1, 1.5, 2, 3];
  var OPS_SALE_BASE = "https://kkosang12-hub.github.io/ymbike-ops/#/sale";

  /* 장르별 함께 사면 좋은 세트 (예상 가격대 · 원) */
  var ACCESSORY_SETS = {
    "로드":       [ { name: "헬멧", min: 30000, max: 80000 }, { name: "후미등", min: 10000, max: 25000 }, { name: "물통케이지", min: 8000, max: 15000 } ],
    "MTB":        [ { name: "헬멧", min: 30000, max: 80000 }, { name: "장갑", min: 15000, max: 30000 }, { name: "펌프", min: 20000, max: 40000 } ],
    "하이브리드": [ { name: "헬멧", min: 30000, max: 80000 }, { name: "전조등", min: 10000, max: 30000 }, { name: "흙받이", min: 15000, max: 30000 } ],
    "그래블":     [ { name: "헬멧", min: 30000, max: 80000 }, { name: "프레임백", min: 30000, max: 60000 }, { name: "튜브·펌프", min: 15000, max: 35000 } ],
    "미니벨로":   [ { name: "헬멧", min: 30000, max: 80000 }, { name: "벨", min: 5000, max: 12000 }, { name: "휴대용 펌프", min: 15000, max: 30000 } ],
    "전기":       [ { name: "헬멧", min: 30000, max: 80000 }, { name: "자물쇠", min: 15000, max: 30000 }, { name: "폰 거치대", min: 15000, max: 30000 } ],
    "아동":       [ { name: "헬멧", min: 20000, max: 50000 }, { name: "보조바퀴", min: 15000, max: 30000 }, { name: "벨", min: 5000, max: 12000 } ]
  };

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function pad2(n) { return n < 10 ? "0" + n : String(n); }
  function fmtNum(n) { return Math.round(Number(n) || 0).toLocaleString("ko-KR"); }
  function fmtWon(n) { return fmtNum(n) + "원"; }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function round1(v) { return Math.round(v * 10) / 10; }
  function fmtCm(v) { return (Math.abs(v - Math.round(v)) < 0.05) ? String(Math.round(v)) : v.toFixed(1); }
  function str(v) { return v == null ? "" : String(v).trim(); }
  function num(v) {
    if (v == null || v === "") return null;
    if (typeof v === "number") return isFinite(v) ? v : null;
    var n = Number(String(v).replace(/[^\d.\-]/g, ""));
    return isFinite(n) ? n : null;
  }
  function truthy(v) {
    if (v === true) return true;
    if (v === false || v == null) return false;
    if (typeof v === "number") return v !== 0;
    var s = String(v).trim().toLowerCase();
    return s === "true" || s === "1" || s === "y" || s === "yes" || s === "예" || s === "이월" || s === "단종" || s === "o";
  }
  function getAny(obj, keys) {
    for (var i = 0; i < keys.length; i++) {
      if (obj[keys[i]] !== undefined && obj[keys[i]] !== null && obj[keys[i]] !== "") return obj[keys[i]];
    }
    return undefined;
  }
  function normKey(s) { return String(s || "").replace(/[\s()\[\]{}·\-_]/g, "").toLowerCase(); }
  function isMobileView() { return window.matchMedia("(max-width: 1023px)").matches; }

  /* ───────────────────────── 상태 ───────────────────────── */
  var state = {
    height: CFG.defaultHeight,
    budget: CFG.defaultBudget,
    genre: CFG.defaultGenre,
    stock: CFG.defaultStock,          /* "all" | "stock" | "order" */
    showOutOfRange: false,            /* false = 공식 권장키 범위(±3cm 허용) 안 모델만 표시(기본) · true = 전체 보기(권장키 없음·범위 밖 포함) */
    heightHidden: { stock: 0, order: 0, total: 0, noFitStock: 0, noFitOrder: 0, noFitTotal: 0 },   /* 키 기준 필터로 숨겨진(또는 포함된) 모델 수 · noFit* = 권장키 없음 */
    mode: CFG.defaultMode,
    compare: [],
    bikes: [],
    results: [],
    expandedCols: { stock: false, order: false },
    mobileTab: "stock",
    railCollapsed: false,
    railOpen: false,
    dataSource: "snapshot",           /* "snapshot"(내장 실재고) | "live"(라이브 /exec) | "catalog" */
    sheetState: "idle",               /* 라이브 /exec 동기화: idle | loading | ready | error */
    stockUpdated: "",                 /* 표시 중인 매장 실재고 기준 시각 */
    stockLive: null,                  /* { state, updated, rows, units, models, byPlace, error } */
    catalogBikes: [],
    catalogCount: 0,
    catalogByImporter: {},
    modal: null,
    modalOpener: null,
    installment: 6,                  /* 6 | 12 (무이자 기준) */
    discounts: {},                   /* 비교함 모델별 할인 { type:"percent"|"amount", value } */
    services: {},                    /* 비교함 모델별 추가 용품/서비스 [{ name, price, service }] */
    splitRatio: 0.5,                 /* PC 좌우 컬럼 비율 (0.30~0.70) */
    zoomPref: "auto",                /* 화면 크기: "auto" | "0.8"~"1.2" */
    colorSel: {},                    /* bikeId → 색상 index */
    memos: [],                       /* 상담 메모 (localStorage) */
    memoEditId: null,
    memoDeleteId: null,
    lightbox: null,                  /* { id, index, zoom } */
    lightboxOpener: null,
    installed: false                 /* PWA 설치 완료(appinstalled) → 앱 설치 버튼 숨김 */
  };

  /* ───────────────────────── 데이터 정규화 ───────────────────────── */
  function isImporterAllowed(name) {
    var target = normKey(name);
    if (!target) return false;
    for (var i = 0; i < IMPORTERS.length; i++) {
      if (normKey(IMPORTERS[i].name) === target || normKey(IMPORTERS[i].id) === target) return true;
    }
    return false;
  }
  function importerInfo(name) {
    var target = normKey(name);
    for (var i = 0; i < IMPORTERS.length; i++) {
      if (normKey(IMPORTERS[i].name) === target || normKey(IMPORTERS[i].id) === target) return IMPORTERS[i];
    }
    return null;
  }
  function normalizeGenre(raw) {
    var g = str(raw);
    if (!g) return "기타";
    var k = g.toLowerCase();
    if (GENRE_META[g]) return g;
    if (k.indexOf("로드") >= 0 || k === "road") return "로드";
    if (k.indexOf("mtb") >= 0 || k.indexOf("산악") >= 0) return "MTB";
    if (k.indexOf("하이브리드") >= 0 || k === "hybrid") return "하이브리드";
    if (k.indexOf("그래블") >= 0 || k === "gravel") return "그래블";
    if (k.indexOf("미니") >= 0 || k.indexOf("벨로") >= 0 || k.indexOf("폴딩") >= 0 || k === "fold") return "미니벨로";
    if (k.indexOf("전기") >= 0 || k.indexOf("electric") >= 0 || k === "ebike" || k === "e-bike") return "전기";
    if (k.indexOf("아동") >= 0 || k.indexOf("어린이") >= 0 || k.indexOf("키즈") >= 0 || k === "kids") return "아동";
    return g;
  }

  /* 수입사 카탈로그의 자유 분류(예: 'MTB(프리라이드/엔듀로)', '컴포트 산악자전거', '틴에이저')를
     앱의 장르 칩(로드·MTB·하이브리드·그래블·미니벨로·전기·아동·프레임)으로 묶는다. */
  function catalogGenreBucket(rawGenre, modelName) {
    var g = str(rawGenre);
    if (g) {
      if (g.indexOf("프레임") >= 0) return "프레임";
      if (g.indexOf("전기") >= 0) return "전기";
      if (g.indexOf("그래블") >= 0) return "그래블";
      if (/하이브리드|액티브|시티|씨티|투어링|트레킹|여성용/.test(g)) return "하이브리드";
      if (/키즈|유아|어린이|주니어|틴에이저|비엠엑스/.test(g)) return "아동";
      if (/mtb|산악/i.test(g)) return "MTB";
      if (/로드|트라이애슬론|픽시|^TT/i.test(g)) return "로드";
      if (/폴딩|미니벨로/.test(g)) return "미니벨로";
    }
    var n = str(modelName);
    if (/마이벨로|미니벨로|폴딩/i.test(n)) return "미니벨로";
    if (/로드|GRX|SMILE/i.test(n)) return "로드";
    return "기타";
  }

  /* catalog-data.js 의 짧은 키 행 → normalizeBike 가 읽는 스키마로 변환 */
  function catalogToRaw(row) {
    var imp = (CATALOG.importers || [])[row.i] || "";
    var bucket = catalogGenreBucket(row.g, row.mo);
    var gallery = [];
    if (row.p) gallery.push(row.p);
    (row.gl || []).forEach(function (u) { if (u && gallery.indexOf(u) < 0) gallery.push(u); });
    return {
      id: row.id,
      브랜드: row.br,
      모델명: row.mo,
      연식: row.yr || "",
      장르: bucket,
      원본장르: row.g || "",
      프레임사이즈: row.fs || "",
      판매가: row.pr || 0,
      status: "order",
      수입사: imp,
      예상출고: "2~3일",
      색상: row.cl || "",
      사진: row.p || "",
      galleryUrls: gallery,
      시리즈: row.se || "",
      wheel: row.wh || "",
      url: row.u || "",
      note: row.nt || "",
      /* 공식 출처로 매칭된 권장키만: hm=최소 · hx=최대 · hb="공식" */
      권장키_최소: (row.hb === "공식") ? row.hm : null,
      권장키_최대: (row.hb === "공식") ? row.hx : null,
      권장키_근거: (row.hb === "공식") ? "공식" : "",
      스펙: { 무게: row.w || "", 소재: row.mt || "", 휠: row.wh || "" }
    };
  }

  /* ───────────────────────── 매장 실재고(재고관리표 ver2) → 앱 스키마 ─────────────────────────
     시트 카테고리 → 장르 칩 매핑. 칩에 없는 값(캐리어·기타·빈칸 등)은 '기타' — 전체 목록에는 그대로 보인다. */
  function sheetGenre(raw) {
    var g = str(raw);
    if (!g) return "기타";
    if (g.indexOf("로드") >= 0 || g.indexOf("픽시") >= 0) return "로드";
    if (/mtb/i.test(g) || g.indexOf("산악") >= 0) return "MTB";
    if (g.indexOf("그래블") >= 0) return "그래블";
    if (g.indexOf("하이브리드") >= 0 || g.indexOf("여성용") >= 0 || g.indexOf("생활") >= 0 || g.indexOf("시티") >= 0) return "하이브리드";
    if (g.indexOf("접이식") >= 0 || g.indexOf("미니") >= 0 || g.indexOf("폴딩") >= 0) return "미니벨로";
    if (g.indexOf("전기") >= 0) return "전기";
    if (g.indexOf("아동") >= 0 || g.indexOf("주니어") >= 0 || g.indexOf("어린이") >= 0 || g.indexOf("키즈") >= 0) return "아동";
    if (g.indexOf("프레임") >= 0) return "프레임";
    return "기타";
  }

  /* 시트 옵션5(권장키) 표기('165-175' · '155~170cm / ±5cm' · '약 105cm ~ 115cm' · '43 150-165 / 47 165-180')를
     [최소, 최대] 로. 숫자 범위가 아닌 값(배터리 사양 등)은 null — 권장키 없음으로 두고 추정값을 만들지 않는다. */
  function sheetFitRange(text) {
    var t = str(text).replace(/\s+/g, "").replace(/cm/gi, "");
    var re = /(\d{2,3})[~\-–—∼～](\d{2,3})/g, m, lo = null, hi = null;
    while ((m = re.exec(t)) !== null) {
      var a = Number(m[1]), b = Number(m[2]);
      if (a > b) { var x = a; a = b; b = x; }
      if (a >= 90 && b <= 210 && b > a) {
        lo = (lo == null) ? a : Math.min(lo, a);
        hi = (hi == null) ? b : Math.max(hi, b);
      }
    }
    return (lo == null) ? null : [lo, hi];
  }

  /* 재고 행 식별자 — 시트 한 줄의 값(분류·브랜드·모델·사이즈·색상·층별 수량·가격) 해시.
     라이브 갱신이 와도 같은 줄이면 같은 id 라서 비교함·선택이 유지된다. (똑같은 줄이 여럿이면 -2, -3) */
  function stockPart(v) { return String(v == null ? "" : v).replace(/\s+/g, " ").trim().toLowerCase(); }
  function stockRawKey(r) {
    var st = r.재고 || {};
    return [r.원본장르, r.브랜드, r.모델명, r.프레임사이즈, r.색상,
      st["1층"] || 0, st["복층"] || 0, st["2층"] || 0, st["4층"] || 0, r.판매가 || 0].map(stockPart).join("|");
  }
  function stockHashId(key, n) {
    var h = 5381;
    for (var i = 0; i < key.length; i++) h = ((h << 5) + h + key.charCodeAt(i)) >>> 0;
    return "S" + h.toString(36) + (n > 1 ? ("-" + n) : "");
  }
  function assignStockIds(raws) {
    var counts = {}, out = [];
    for (var i = 0; i < raws.length; i++) {
      var k = stockRawKey(raws[i]);
      counts[k] = (counts[k] || 0) + 1;
      out.push(Object.assign({}, raws[i], { id: raws[i].id || stockHashId(k, counts[k]) }));
    }
    return out;
  }

  /* ───────────────────────── 색상 이름 → HEX · 색상 합치기 ─────────────────────────
     재고관리표 ver2는 같은 모델이라도 색상마다 한 줄씩 따로 들어 있다.
     원본 행은 건드리지 않고 화면용 객체에서만 (브랜드|모델명|프레임사이즈|장르)가 같은 줄을
     카드 한 장으로 묶는다. 색상별 층별 재고를 각각 보관하고 카드 기본 재고는 전체 색상 합산. */
  var COLOR_HEX = [
    /* 여러 단어가 붙은 복합 색상명 먼저 */
    ["레오파드레드", "#C8402F"], ["레오파드블루", "#2F5DA8"], ["핑크베이지", "#E8C3B0"],
    ["라이트핑크", "#F4B6C8"], ["진핑크", "#E6558A"], ["핫핑크", "#E8447F"], ["코랄핑크", "#F27D8A"],
    ["애플그린", "#8CC63F"], ["라이트그린", "#A8D5A2"], ["라이트블루", "#8FB8E8"], ["다크블루", "#243B6B"],
    ["스페이스네이비", "#1F2F55"], ["다크카키", "#5A5C3E"], ["라이트베이지", "#EFE3CC"], ["라이트실버", "#C9CDD1"],
    ["펄화이트", "#F2F2EE"], ["펄블랙", "#222428"], ["펄블루", "#9CC3E0"], ["펄실버", "#C3C7CC"],
    ["화이트실버", "#DDE0E2"], ["그린실버", "#9BB3A4"], ["그레이샌드", "#C9BFB0"],
    /* 기본 색 */
    ["민트", "#8FD9C4"], ["세이지", "#A9B79A"],
    ["차콜", "#3A3D42"], ["네이비", "#1F2F55"], ["남색", "#1F2F55"],
    ["블랙", "#1E1F22"], ["검정", "#1E1F22"], ["black", "#1E1F22"],
    ["화이트", "#F5F5F1"], ["흰색", "#F5F5F1"], ["white", "#F5F5F1"],
    ["티탄", "#9AA0A6"], ["실버", "#B9BDC2"], ["은색", "#B9BDC2"], ["silver", "#B9BDC2"],
    ["그레이", "#7C8085"], ["회색", "#7C8085"], ["gray", "#7C8085"], ["grey", "#7C8085"],
    ["청록", "#2C9A94"], ["틸", "#2FA4A0"],
    ["베이지", "#E3D2B4"], ["샌드", "#D9C7A3"], ["크림", "#F0E7D2"],
    ["브라운", "#7A5A3A"], ["갈색", "#7A5A3A"], ["카키", "#8B7D4B"],
    ["레드", "#D0312D"], ["빨강", "#D0312D"], ["red", "#D0312D"], ["버건디", "#7B2233"], ["와인", "#7B2233"],
    ["오렌지", "#F07A2B"], ["주황", "#F07A2B"], ["orange", "#F07A2B"], ["코랄", "#F47C6A"],
    ["옐로우", "#F2D024"], ["노랑", "#F2D024"], ["yellow", "#F2D024"], ["레몬", "#EFD43A"],
    ["라임", "#B5D334"], ["그린", "#2E8B57"], ["초록", "#2E8B57"], ["green", "#2E8B57"],
    ["블루", "#2B64C9"], ["파랑", "#2B64C9"], ["blue", "#2B64C9"],
    ["퍼플", "#7A4FC9"], ["보라", "#6E4AB5"], ["purple", "#7A4FC9"],
    ["핑크", "#F28BB0"], ["분홍", "#F28BB0"], ["pink", "#F28BB0"]
  ];
  var COLOR_HEX_FALLBACK = "#B9BDC2";   /* 모르는 색상명은 중립 그레이 */
  function colorHex(name) {
    var s = String(name || "").toLowerCase().replace(/\s+/g, "");
    if (!s) return COLOR_HEX_FALLBACK;
    for (var i = 0; i < COLOR_HEX.length; i++) {
      if (s.indexOf(COLOR_HEX[i][0]) >= 0) return COLOR_HEX[i][1];
    }
    return COLOR_HEX_FALLBACK;
  }

  function stockGroupKey(b) {
    return [stockPart(b.brand), stockPart(b.model), stockPart(b.frameSize === "-" ? "" : b.frameSize), stockPart(b.genre)].join("|");
  }
  function mergeStockGroup(rows, key) {
    var base = rows[0];
    var total = { f1: 0, mezz: 0, f2: 0, f4: 0 };
    var colors = [], byColor = {}, prices = [], anyAsk = false;
    var wheel = "";
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i], st = r.stock || {};
      var f1 = st.f1 || 0, mezz = st.mezz || 0, f2 = st.f2 || 0, f4 = st.f4 || 0;
      total.f1 += f1; total.mezz += mezz; total.f2 += f2; total.f4 += f4;
      if (!wheel && r.wheel) wheel = r.wheel;
      var cname = str(r.color) || "색상 미표기";
      var ck = stockPart(cname);
      if (!byColor[ck]) {
        byColor[ck] = { name: cname, hex: colorHex(cname), stock: { f1: 0, mezz: 0, f2: 0, f4: 0 }, available: 0, photo: r.photo || "" };
        colors.push(byColor[ck]);
      }
      var c = byColor[ck];
      c.stock.f1 += f1; c.stock.mezz += mezz; c.stock.f2 += f2; c.stock.f4 += f4;
      c.available += f1 + mezz + f2 + f4;
      if (r.price > 0) prices.push(r.price); else anyAsk = true;
    }
    /* 색상 순서: 재고 많은 색 먼저 → 이름순 */
    colors.sort(function (a, c) { return (c.available - a.available) || a.name.localeCompare(c.name, "ko"); });
    var pmin = prices.length ? Math.min.apply(null, prices) : 0;
    var pmax = prices.length ? Math.max.apply(null, prices) : 0;
    return Object.assign({}, base, {
      id: "G" + stockHashId(key, 1).slice(1),
      wheel: wheel || base.wheel,
      stock: total,
      totalStock: total.f1 + total.mezz + total.f2 + total.f4,
      colors: colors,
      color: "",
      price: pmax, priceMin: pmin, priceMax: pmax, priceAsk: anyAsk || !prices.length,
      stockMerged: true,
      rowCount: rows.length
    });
  }
  /* 매장 보유(status === "stock") 카드 목록 → 같은 (브랜드|모델명|프레임사이즈|장르) 색상만 다른 행을 카드 1장으로 */
  function groupStockBikes(bikes) {
    var groups = {}, order = [];
    for (var i = 0; i < (bikes || []).length; i++) {
      var b = bikes[i];
      if (!b || b.status !== "stock") { order.push({ single: b }); continue; }
      var k = stockGroupKey(b);
      if (!groups[k]) { groups[k] = { key: k, rows: [] }; order.push(groups[k]); }
      groups[k].rows.push(b);
    }
    var out = [];
    for (var o = 0; o < order.length; o++) {
      var g = order[o];
      if (g.single) { out.push(g.single); continue; }
      if (g.rows.length === 1) { out.push(g.rows[0]); continue; }
      out.push(mergeStockGroup(g.rows, g.key));
    }
    return out;
  }

  /* 연식(MY) 보조 — 라이브 /exec 응답에는 연식이 없어서, 내장 스냅샷(시트 원문)에서 같은 줄을 찾아 표시만 보탠다 */
  var MY_INDEX = null;
  function myKeyOf(brand, model, size, color, loose) {
    var s = stockPart(size);
    if (loose) s = s.replace(/[()\s]/g, "");
    return stockPart(brand) + "|" + stockPart(model) + "|" + s + "|" + stockPart(color);
  }
  function stockMyIndex() {
    if (MY_INDEX) return MY_INDEX;
    MY_INDEX = {};
    var list = STOCK.bikes || [];
    for (var i = 0; i < list.length; i++) {
      var b = list[i];
      var my = str(b["연식표기"] || b["연식"]);
      if (!my) continue;
      MY_INDEX[myKeyOf(b["브랜드"], b["모델명"], b["프레임사이즈"], b["색상"], false)] = my;
      MY_INDEX[myKeyOf(b["브랜드"], b["모델명"], b["프레임사이즈"], b["색상"], true)] = my;
      MY_INDEX["~" + myKeyOf("", b["모델명"], b["프레임사이즈"], b["색상"], false)] = my;
      MY_INDEX["~" + myKeyOf("", b["모델명"], b["프레임사이즈"], b["색상"], true)] = my;
    }
    return MY_INDEX;
  }
  function lookupStockMy(brand, model, size, color) {
    var idx = stockMyIndex();
    return idx[myKeyOf(brand, model, size, color, false)] || idx[myKeyOf(brand, model, size, color, true)]
      || idx["~" + myKeyOf("", model, size, color, false)] || idx["~" + myKeyOf("", model, size, color, true)] || "";
  }

  /* 라이브 /exec(search) 행 → data.js 스냅샷과 같은 스키마 */
  function liveStockToRaw(it) {
    it = it || {};
    var loc = it.locations || {};
    var fit = sheetFitRange(it.recommendedHeight);
    var cat = str(it.category), brand = str(it.brand), model = str(it.model), size = str(it.size), color = str(it.color);
    var raw = {
      브랜드: brand, 모델명: model, 장르: sheetGenre(cat), 원본장르: cat,
      프레임사이즈: size, 색상: color, 판매가: Number(it.price) || 0,
      재고: { "1층": Math.max(0, Number(loc.f1) || 0), "복층": Math.max(0, Number(loc.loft) || 0), "2층": Math.max(0, Number(loc.f2) || 0), "4층": Math.max(0, Number(loc.box4) || 0) },
      status: "stock"
    };
    var my = lookupStockMy(brand, model, size, color);
    if (my) raw.연식표기 = my;
    if (fit) { raw.권장키_최소 = fit[0]; raw.권장키_최대 = fit[1]; raw.권장키_근거 = "공식"; }
    if (it.inch) raw.wheel = String(it.inch);
    var specs = {};
    if (str(it.frame)) specs.프레임 = str(it.frame);
    if (str(it.drive)) specs.변속 = str(it.drive);
    if (str(it.brake)) specs.브레이크 = str(it.brake);
    if (str(it.weight)) specs.무게 = str(it.weight);
    if (Object.keys(specs).length) raw.스펙 = specs;
    return raw;
  }

  function readStock(src) {
    return {
      f1: Math.max(0, num(getAny(src, ["1층", "floor1", "f1", "재고_1층"])) || 0),
      mezz: Math.max(0, num(getAny(src, ["복층", "mezz", "mezzanine", "floor2f"])) || 0),
      f2: Math.max(0, num(getAny(src, ["2층", "2층조립", "floor2", "f2"])) || 0),
      f4: Math.max(0, num(getAny(src, ["4층", "4층박스", "floor4", "f4"])) || 0)
    };
  }
  function readColors(raw) {
    var arr = raw.colors || raw["색상옵션"] || raw["컬러"];
    if (!Array.isArray(arr)) return [];
    var out = [];
    for (var i = 0; i < arr.length; i++) {
      var c = arr[i];
      if (!c) continue;
      if (typeof c === "string") c = { name: c };
      var name = str(getAny(c, ["name", "색상", "컬러", "label"]));
      if (!name) continue;
      var hex = str(getAny(c, ["hex", "color", "색코드"])) || "#C9C7BF";
      var stock = null, available = null;
      var locSrc = c.stockByLoc || c["재고"] || c["위치별재고"];
      if (locSrc && typeof locSrc === "object") {
        stock = readStock(locSrc);
        available = stock.f1 + stock.mezz + stock.f2 + stock.f4;
      }
      if (available == null && c.available != null && c.available !== "") available = Math.max(0, num(c.available) || 0);
      var photo = str(getAny(c, ["photoUrl", "photo", "사진", "image", "img"]));
      out.push({ name: name, hex: hex, stock: stock, available: available, photo: photo });
    }
    return out;
  }
  function readGallery(raw) {
    var g = raw.galleryUrls !== undefined ? raw.galleryUrls : (raw.gallery !== undefined ? raw.gallery : (raw["추가사진"] !== undefined ? raw["추가사진"] : raw.photos));
    if (Array.isArray(g)) return g.map(str).filter(Boolean);
    if (typeof g === "string") return g.split(/[,\n]/).map(function (s) { return s.trim(); }).filter(Boolean);
    return [];
  }
  function normalizeBike(raw, idx) {
    raw = raw || {};
    var stockSrc = (raw["재고"] && typeof raw["재고"] === "object") ? raw["재고"] : raw;
    var stock = readStock(stockSrc);
    var total = stock.f1 + stock.mezz + stock.f2 + stock.f4;
    var colors = readColors(raw);
    var gallery = readGallery(raw);

    var basisRaw = str(getAny(raw, ["권장키_근거", "fitBasis", "근거"]));
    var basis = (basisRaw === "공식" || basisRaw === "추정" || basisRaw === "미확인") ? basisRaw : "미확인";
    var fitMin = num(getAny(raw, ["권장키_최소", "fitMin", "권장키최소"]));
    var fitMax = num(getAny(raw, ["권장키_최대", "fitMax", "권장키최대"]));
    if (fitMin == null || fitMax == null || fitMax < fitMin) {
      fitMin = null; fitMax = null; basis = "미확인";
    }
    if (basis === "미확인") { fitMin = null; fitMax = null; }

    var statusRaw = str(getAny(raw, ["status", "상태"])).toLowerCase();
    var importer = str(getAny(raw, ["수입사", "importer", "수입사명"]));
    var lead = str(getAny(raw, ["예상출고", "출고", "leadTime", "lead"]));
    var status = (statusRaw === "order" || statusRaw === "주문" || statusRaw === "주문가능" || statusRaw === "수입사주문") ? "order" : "stock";
    if (!statusRaw && total === 0 && isImporterAllowed(importer)) status = "order";
    var orderAllowed = status === "order" ? isImporterAllowed(importer) : true;
    if (status === "order" && !lead) lead = "2~3일";

    var price = num(getAny(raw, ["판매가", "price", "가격"])) || 0;
    /* 연식은 실제 4자리 연도(2015~2030)만 인정 — '미확인'·빈값·'-'은 아예 비운다 */
    var yearRaw = str(getAny(raw, ["연식", "year"]));
    var yearNum = Number(yearRaw);
    var year = (/^\d{4}$/.test(yearRaw) && yearNum >= 2015 && yearNum <= 2030) ? yearRaw : "";

    var specRaw = raw["스펙"] || raw.specs || {};
    var specs = {
      weight: str(getAny(specRaw, ["무게", "weight"])),
      material: str(getAny(specRaw, ["소재", "재질", "material", "프레임"])),
      drivetrain: str(getAny(specRaw, ["변속", "drivetrain", "구동계"])),
      brake: str(getAny(specRaw, ["브레이크", "brake"])),
      wheel: str(getAny(specRaw, ["휠", "타이어", "wheel"]))
    };
    var hlRaw = raw["특징"] !== undefined ? raw["특징"] : raw.highlights;
    var highlights;
    if (Array.isArray(hlRaw)) highlights = hlRaw.map(str).filter(Boolean);
    else if (typeof hlRaw === "string") highlights = hlRaw.split(/[,\n·/]/).map(function (s) { return s.trim(); }).filter(Boolean);
    else highlights = [];

    return {
      id: str(raw.id || raw.ID || ("B" + (idx + 1))),
      brand: str(getAny(raw, ["브랜드", "제조사", "brand"])),
      model: str(getAny(raw, ["모델명", "모델", "model"])) || "모델",
      year: year,
      myLabel: str(getAny(raw, ["연식표기", "myLabel"])),   /* 시트 연식(MY) 원문 — 예: 25MY · 24y */
      genre: normalizeGenre(getAny(raw, ["장르", "카테고리", "genre"])),
      genreRaw: str(getAny(raw, ["원본장르", "genreRaw", "분류"])),
      wheel: str(getAny(raw, ["wheel", "휠사이즈", "인치"])),
      series: str(getAny(raw, ["시리즈", "series"])),
      url: str(getAny(raw, ["url", "제품URL", "링크"])),
      note: str(getAny(raw, ["note", "비고"])),
      frameSize: str(getAny(raw, ["프레임사이즈", "사이즈", "frameSize"])) || "-",
      color: str(getAny(raw, ["색상", "color"])) || (colors.length ? colors[0].name : ""),
      colors: colors, gallery: gallery,
      fitMin: fitMin, fitMax: fitMax, fitBasis: basis,
      price: price, priceOnRequest: !(price > 0),
      stock: stock, totalStock: total,
      status: status, importer: importer, leadTime: lead, orderAllowed: orderAllowed,
      specs: specs, highlights: highlights,
      memo: str(getAny(raw, ["상담메모", "메모", "memo"])),
      photo: str(getAny(raw, ["사진", "photo", "image", "img"]))
    };
  }
  function normalizeAll(rows) {
    return (rows || []).map(normalizeBike).filter(function (b) { return !!b.model; });
  }
  function isAvailable(b) {
    if (b.status === "order") return b.orderAllowed === true;
    return b.totalStock > 0;
  }
  function stockRank(b) { return b.status === "stock" && b.totalStock > 0 ? 0 : 1; }
  function hasRange(b) { return b.fitMin != null && b.fitMax != null && b.fitBasis !== "미확인"; }
  /* 화면(카드·상세·비교)에 권장키 숫자와 '공식' 배지를 보여 주는 기준:
     기관·제조사 공식 자료(공식)이고 최소·최대가 모두 있을 때만. 추정·미확인은 아무것도 표시하지 않는다. */
  function hasOfficialFit(b) { return b.fitBasis === "공식" && b.fitMin != null && b.fitMax != null; }
  /* 연식(MY) 표시 규칙 — 매장 보유(status === "stock") 모델은 연식을 화면에 그리지 않는다.
     수입사 주문 가능(status === "order") 모델만 연식(4자리 연도 · MY 표기)을 그대로 보여 준다.
     데이터(year·myLabel)는 지우지 않고 렌더링에서만 가린다. */
  function yearShown(b) { return (!b || b.status === "stock") ? "" : (b.myLabel || b.year || ""); }
  function yearNumShown(b) { return (!b || b.status === "stock") ? "" : (b.year || ""); }
  function myLabelShown(b) { return (!b || b.status === "stock") ? "" : (b.myLabel || ""); }

  /* 손님 키 기준 필터 — 기본(showOutOfRange=false)은 손님 키에 맞는 공식 권장키 모델만 목록에 올린다.
     · 공식 권장키(hasRange)가 있는 모델: [fitMin, fitMax] 안이거나 ±3cm 느슨하게 허용한 범위 안만 포함
       (예: 권장 165~170cm 모델은 168~173cm 손님까지 포함)
     · 공식 권장키가 없는 모델(hasRange=false): 맞는지 판단할 근거가 없으므로 기본 화면에서는 숨긴다
       '손님 피팅에 안 맞는 자전거를 띄우지 않는다' 원칙. '전체 보기(미확인 포함)' 토글(showOutOfRange=true)에서만 보인다.
     토글을 켜면 키 필터를 끄고 전체 목록을 그대로 보여 준다. */
  var HEIGHT_TOL_CM = 3;
  function isHeightOutOfRange(b, h) {
    if (!b || b.status !== "stock" && !b.orderAllowed) return false;
    if (!hasRange(b)) return true;   /* 공식 권장키 없음 → 기본 숨김(토글 ON에서만 노출) */
    return h < (b.fitMin - HEIGHT_TOL_CM) || h > (b.fitMax + HEIGHT_TOL_CM);
  }

  function isFrameSet(b) { return b.genre === "프레임"; }
  function findBike(id) {
    for (var i = 0; i < state.bikes.length; i++) if (state.bikes[i].id === id) return state.bikes[i];
    return null;
  }
  function colorIndex(b) {
    var i = state.colorSel[b.id];
    if (typeof i === "number" && i >= -1 && i < (b.colors || []).length) return i;
    return b.stockMerged ? -1 : 0;      /* 색상을 합친 매장 보유 카드의 기본 = 전체 색상 합산(-1) */
  }
  function selectedColor(b) {
    var i = colorIndex(b);
    return (b.colors && b.colors.length && i >= 0) ? b.colors[i] : null;
  }
  function bikeColorName(b) { var c = selectedColor(b); return (c && c.name) || b.color || ""; }
  function colorStock(b) { var c = selectedColor(b); return (c && c.stock) ? c.stock : b.stock; }
  function bikeColorTotal(b) {
    var c = selectedColor(b);
    if (c && c.stock) return c.stock.f1 + c.stock.mezz + c.stock.f2 + c.stock.f4;
    return b.totalStock;
  }
  function photoFor(b) { var c = selectedColor(b); return (c && c.photo) ? c.photo : b.photo; }
  function instMonthly(price, months) { return Math.round((Number(price) || 0) / months); }
  function opsSaleUrl(b) {
    var cname = selectedColor(b) ? bikeColorName(b) : (b.stockMerged && b.colors && b.colors.length ? b.colors[0].name : bikeColorName(b));
    return OPS_SALE_BASE +
      "?brand=" + encodeURIComponent(b.brand) +
      "&model=" + encodeURIComponent(b.model) +
      "&size=" + encodeURIComponent(b.frameSize) +
      "&color=" + encodeURIComponent(cname) +
      "&price=" + encodeURIComponent(String(quotePrice(b)));
  }
  function manWon(n) { return String(Math.round(n / 1000) / 10); }
  function wonRange(a, b) { return manWon(a) + "~" + manWon(b) + "만원"; }
  /* 색상 합친 매장 보유 카드: 색상마다 판매가가 다를 수 있어 범위로 보여 준다.
     b.price = 최고가(비교·할인 기준), priceMin = 최저가(할부·안내 기준). */
  function isPriceRange(b) { return !!(b.priceMax && b.priceMin && b.priceMax > b.priceMin); }
  function quotePrice(b) { return (b.priceMin > 0 && b.priceMin < b.price) ? b.priceMin : b.price; }
  function priceText(b) {
    if (!(b.price > 0)) return "전화문의";
    if (isPriceRange(b)) return fmtNum(b.priceMin) + "~" + fmtWon(b.priceMax);
    return fmtWon(b.price);
  }

  /* ───────────────────────── 추천 점수 ─────────────────────────
     공식: 범위 안 80~100 (중심에 가까울수록 ↑) · 범위 밖 70 - 12/cm
     추정: 범위 안 60~75 · 범위 밖 55 - 10/cm
     미확인: 35 (직접 확인) · 범위 폭 20cm 초과 → 공식 -8 / 추정 -6 */
  /* 공식 권장키가 없는 모델(수입사 카탈로그 등)의 '보이지 않는' 정렬용 참고 범위.
     휠 인치와 장르로만 대략 잡은 값이라 화면에는 절대 숫자·배지로 그리지 않는다.
     (추천 목록에서 모델이 사라지지 않고, 손님 키에 가까운 순으로 자연스럽게 놓이게 하는 용도) */
  function wheelRef(b) {
    var w = str(b.wheel);
    if (!w) return null;
    var m = /(\d+(?:\.\d+)?)/.exec(w);
    if (!m) return null;
    var v = parseFloat(m[1]);
    if (b.genre === "미니벨로") return { min: 150, max: 185 };
    if (v >= 700) return { min: 160, max: 185 };
    var map = { "29": [168, 190], "27.5": [160, 183], "26": [150, 178], "24": [140, 165], "22": [130, 155], "20": [120, 148], "18": [110, 135], "16": [100, 125], "14": [95, 115], "12": [90, 110] };
    var r = map[String(v)];
    if (!r) return null;
    return { min: r[0], max: r[1] };
  }

  function scoreBike(b, h) {
    var S = CFG.scoring;
    if (!hasRange(b)) {
      /* 비공개 정렬 점수: 44~60 (공식 80~100 · 추정 60~75 아래) */
      var ref = wheelRef(b);
      if (ref) {
        var rw = ref.max - ref.min;
        var rc = (ref.min + ref.max) / 2;
        var rh = Math.max(rw / 2, 1);
        var rd = Math.abs(h - rc);
        var rin = h >= ref.min && h <= ref.max;
        var rraw, rout = 0;
        if (rin) rraw = 44 + 16 * Math.max(0, 1 - rd / rh);
        else { rout = h < ref.min ? ref.min - h : h - ref.max; rraw = Math.max(8, 40 - rout * 5); }
        return {
          score: round1(rraw), inRange: rin, out: rin ? null : rout, width: rw, center: rc, distCenter: rd, penalty: 0,
          label: "", tone: "hint", detail: "", hint: true
        };
      }
      return {
        score: S.unknownScore, inRange: false, out: null, width: null, penalty: 0,
        label: "", tone: "unknown",
        detail: "", hint: false
      };
    }
    var width = b.fitMax - b.fitMin;
    var center = (b.fitMin + b.fitMax) / 2;
    var half = Math.max(width / 2, 1);
    var distCenter = Math.abs(h - center);
    var inRange = h >= b.fitMin && h <= b.fitMax;
    var official = b.fitBasis === "공식";
    var cfg = official ? S.official : S.estimated;
    var raw, out = 0;
    if (inRange) {
      var closeness = Math.max(0, 1 - distCenter / half);
      raw = cfg.inBase + cfg.inBonus * closeness;
    } else {
      out = h < b.fitMin ? b.fitMin - h : h - b.fitMax;
      raw = Math.max(0, cfg.outBase - out * cfg.outPerCm);
    }
    var penalty = width > S.wideRangeCm ? (official ? S.widePenalty.official : S.widePenalty.estimated) : 0;
    var score = Math.max(0, round1(raw - penalty));

    var label, tone;
    if (inRange) {
      if (distCenter <= half * 0.4) { label = "딱 맞음"; tone = "great"; }
      else { label = "범위 안"; tone = "ok"; }
    } else {
      label = "범위 밖 " + out + "cm"; tone = "out";
    }
    var parts = [official ? "공식" : "추정"];
    if (inRange) { parts.push("범위 안"); parts.push("중심까지 " + fmtCm(distCenter) + "cm"); }
    else { parts.push("범위 밖 " + out + "cm"); }
    parts.push("범위폭 " + width + "cm");
    if (penalty) parts.push("넓은 범위 감점 -" + penalty);

    return {
      score: score, inRange: inRange, out: out, width: width, center: center,
      distCenter: distCenter, penalty: penalty, label: label, tone: tone,
      detail: parts.join(" · ")
    };
  }

  function budgetMatch(b, id) {
    if (id === "all") return true;
    if (!(b.price > 0)) return false;    /* 가격 미표기(전화문의)는 '전체'에서만 */
    /* 색상 합친 카드는 [최저가, 최고가] 범위가 예산 구간과 겹치면 포함 */
    var lo = (b.priceMin > 0) ? b.priceMin : b.price;
    var hi = (b.priceMax && b.priceMax >= lo) ? b.priceMax : b.price;
    switch (id) {
      case "under50": return lo <= 500000;
      case "50to100": return lo <= 1000000 && hi > 500000;
      case "100to200": return lo <= 2000000 && hi > 1000000;
      case "over200": return hi > 2000000;
      default: return true;
    }
  }

  /* 가격 미표기(전화문의, 0원)는 동점 정렬에서 유료 표기 모델 뒤로 — '접근성 좋은 대표'가 앞에 오게 */
  function priceRank(p) { return (p > 0) ? p : Number.MAX_VALUE; }

  /* 조건(키·예산·장르)만 적용해 전체 후보를 점수순으로 반환 → 컬럼에서 매장/주문으로 나눔 */
  function computeResults() {
    var out = [];
    var hidden = { stock: 0, order: 0, total: 0, noFitStock: 0, noFitOrder: 0, noFitTotal: 0 };
    for (var i = 0; i < state.bikes.length; i++) {
      var b = state.bikes[i];
      if (!isAvailable(b)) continue;
      /* 프레임셋은 기본 완성차 목록에서 제외 — '프레임' 장르 칩을 골랐을 때만 보여 준다 */
      if (b.genre === "프레임") { if (state.genre !== "프레임") continue; }
      else if (state.genre !== "all" && b.genre !== state.genre) continue;
      if (!budgetMatch(b, state.budget)) continue;
      /* 손님 키 기준 필터(기본 ON) — 권장키 없음·범위 밖 모델은 숨기고, '전체 보기(미확인 포함)' 토글 시에만 보여 준다 */
      if (isHeightOutOfRange(b, state.height)) {
        hidden.total++;
        var isStockRow = (b.status === "stock" && b.totalStock > 0);
        if (isStockRow) hidden.stock++;
        else if (b.status === "order" && b.orderAllowed) hidden.order++;
        if (!hasRange(b)) {
          hidden.noFitTotal++;
          if (isStockRow) hidden.noFitStock++;
          else if (b.status === "order" && b.orderAllowed) hidden.noFitOrder++;
        }
        if (!state.showOutOfRange) continue;
      }
      out.push({ bike: b, score: scoreBike(b, state.height) });
    }
    state.heightHidden = hidden;
    out.sort(function (a, c) {
      return (c.score.score - a.score.score) ||
        (stockRank(a.bike) - stockRank(c.bike)) ||
        (priceRank(a.bike.price) - priceRank(c.bike.price)) ||
        String(a.bike.id).localeCompare(String(c.bike.id));
    });
    return out;
  }

  /* ───────────────────────── 모델 시리즈 묶음 · 다양성 정렬 ─────────────────────────
     같은 모델(브랜드+시리즈)의 트림이 한 화면을 도배하지 않도록 목록을
     (브랜드|시리즈) 그룹의 라운드 로빈으로 다시 정렬한다.
       · 1라운드 = 그룹마다 대표 1대(점수 최고 · 동점이면 가격이 낮은 접근성 좋은 모델)
         → 서로 다른 브랜드 그룹을 먼저, 브랜드가 모두 쓰이면 같은 브랜드의 다른 시리즈
       · 2라운드 이후 = 같은 시리즈의 나머지 트림(WILD M20 · WILD LT M10 …)을 그룹 순서대로 이어 붙임
     시리즈 = 모델명에서 숫자(인치·휠 사이즈·연식: 27.5 · 29 · 700C · 23 · 26 …)와
              수식어(더 · 뉴 · NEW · THE)를 건너뛴 첫 단어.
       예) 오베아 'WILD LT M20 Mullet' → 오베아|WILD · 몬드래커 '20 F-포디엄 카본 29"' → 몬드래커|포디엄
           비앙키 '더 뉴 스페셜리시마 …' → 비앙키|스페셜리시마 · 스마트 '700C 셔플' → 스마트|셔플 */
  var SERIES_STOP = { "더": 1, "뉴": 1, "THE": 1, "NEW": 1 };
  var SERIES_NUMERIC = /^\d+(?:[.,]\d+)?\s*(?:인치|inch|in|cm|mm|c)?["”']?$/i;
  var SERIES_BRAND_ALIAS = { "페들나인": ["PEDL9"], "윌리어": ["WILIER"] };

  function seriesBrandKey(brand) {
    return str(brand).replace(/\(.*?\)/g, "").replace(/\s+/g, " ").trim();   /* 비앙키(Bianchi) → 비앙키 */
  }
  function seriesKey(b) {
    var brand = seriesBrandKey(b.brand);
    var brandUp = brand.toUpperCase();
    var tokens = str(b.model).replace(/[()\[\]{}\/]/g, " ").split(/\s+/).filter(Boolean);
    var aliases = (SERIES_BRAND_ALIAS[brand] || []).map(function (s) { return s.toUpperCase(); });
    var word = "";
    for (var i = 0; i < tokens.length; i++) {
      var t = tokens[i];
      var up = t.toUpperCase();
      if (SERIES_NUMERIC.test(t)) continue;                  /* 27.5 · 29 · 700C · 23 · 26 … */
      if (SERIES_STOP[up]) continue;                         /* 더 뉴 · NEW · THE */
      if (aliases.indexOf(up) >= 0) continue;                /* PEDL9 · WILIER */
      if (brandUp && up.indexOf(brandUp) === 0) {            /* 모델명 앞 브랜드: 트위터자전거 · 엘파마 · YT … */
        t = t.slice(brand.length);
        if (/^자전거/.test(t)) t = t.slice(3);
        if (!t) continue;
      }
      if (/^F-/i.test(t) && t.length > 2) t = t.slice(2);    /* 몬드래커 F-포디엄 → 포디엄 */
      if (/자전거$/.test(t) && t.length > 3) continue;       /* 그래블자전거 · MTB자전거 같은 설명 단어 */
      if (!t) continue;
      word = t.toUpperCase();
      break;
    }
    if (!word) word = str(b.model).toUpperCase() || str(b.id);
    return brand + "|" + word;
  }

  /* 한 컬럼 목록을 (브랜드|시리즈) 라운드 로빈으로 재정렬 — 같은 시리즈가 상단에 몰리지 않게
     · 1라운드(첫 화면 Top N = PER_COL): 그룹마다 대표 1대씩, 서로 다른 브랜드를 먼저 → 같은 브랜드의 다른 시리즈
     · 그다음: 남은 그룹 대표를 점수순으로 이어서
     · 2라운드 이후: 같은 시리즈의 나머지 트림(WILD M20 · WILD LT M10 …)을 더보기 아래에 그룹 순서대로 */
  function diversifyOrder(items) {
    if (!items || items.length < 2) return items;
    var groups = {}, order = [];
    for (var i = 0; i < items.length; i++) {
      var k = seriesKey(items[i].bike);
      if (!groups[k]) { groups[k] = { key: k, brand: seriesBrandKey(items[i].bike.brand), items: [] }; order.push(groups[k]); }
      groups[k].items.push(items[i]);             /* 그룹 안 순서 = 점수순 · 동점이면 가격 낮은 순 */
    }
    if (order.length < 2) return items;
    var out = [], usedBrands = {};
    var pool = order.slice(), round1 = [];
    /* 1라운드 = 첫 화면(상단 PER_COL자리): 브랜드가 겹치지 않는 그룹을 먼저 고른다 */
    while (pool.length && out.length < PER_COL) {
      var pick = -1;
      for (var p = 0; p < pool.length; p++) {
        if (!usedBrands[pool[p].brand]) { pick = p; break; }
      }
      if (pick < 0) pick = 0;                    /* 남은 그룹이 모두 이미 쓴 브랜드면 점수순으로 */
      var g = pool.splice(pick, 1)[0];
      usedBrands[g.brand] = 1;
      round1.push(g);
      out.push(g.items[0]);
    }
    /* 남은 그룹 대표는 원래 점수순 그대로 이어서 */
    for (var a = 0; a < pool.length; a++) { round1.push(pool[a]); out.push(pool[a].items[0]); }
    /* 2라운드 이후 = 같은 시리즈의 나머지 트림 */
    var maxLen = 0;
    for (var o = 0; o < round1.length; o++) if (round1[o].items.length > maxLen) maxLen = round1[o].items.length;
    for (var r = 1; r < maxLen; r++) {
      for (var q = 0; q < round1.length; q++) {
        if (round1[q].items[r]) out.push(round1[q].items[r]);
      }
    }
    return out;
  }

  function groupResults(results) {
    return {
      stock: diversifyOrder(results.filter(function (r) { return r.bike.status === "stock" && r.bike.totalStock > 0; })),
      order: diversifyOrder(results.filter(function (r) { return r.bike.status === "order" && r.bike.orderAllowed; }))
    };
  }

  /* ───────────────────────── 자전거 라인 일러스트 ───────────────────────── */
  function genreMeta(genre) { return GENRE_META[genre] || { code: "BIKE", tone: "road" }; }
  function bikeSvg(genre) {
    var g = genre;
    var drop = (g === "로드" || g === "그래블");
    var small = (g === "미니벨로" || g === "아동");
    var tire = (g === "MTB" || g === "그래블") ? 5.6 : (g === "하이브리드" || g === "전기") ? 4.2 : 3.2;
    var isElectric = (g === "전기");
    var bars = drop
      ? '<path d="M224 64 L236 50 H250 A8 8 0 0 1 258 58 V66 A6 6 0 0 1 252 72" />'
      : (small ? '<path d="M222 72 L234 58 M218 58 H258" />' : '<path d="M224 64 L236 50 M220 50 H262" />');
    if (small) {
      return '<svg class="bike-svg" viewBox="0 0 320 170" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<g stroke-width="' + tire + '"><circle cx="86" cy="122" r="30"/><circle cx="236" cy="122" r="30"/></g>' +
        '<g stroke-width="3.2"><path d="M86 122 L146 122 L124 74 L222 72 L230 88 L146 122"/><path d="M230 88 L236 122"/><path d="M124 74 L86 122"/><path d="M124 74 L116 60 M106 60 H132"/>' + bars + '<circle cx="146" cy="122" r="8"/></g>' +
        '<g fill="currentColor" stroke="none"><circle cx="86" cy="122" r="3.2"/><circle cx="236" cy="122" r="3.2"/></g></svg>';
    }
    return '<svg class="bike-svg" viewBox="0 0 320 170" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<g stroke-width="' + tire + '"><circle cx="72" cy="116" r="42"/><circle cx="248" cy="116" r="42"/></g>' +
      '<g stroke-width="3.4"><path d="M72 116 L138 116 L118 62 L224 64 L232 82 L138 116"/><path d="M232 82 L248 116"/><path d="M118 62 L72 116"/><path d="M118 62 L110 48 M98 48 H124"/>' + bars + '<circle cx="138" cy="116" r="' + (isElectric ? 13 : 9) + '"/></g>' +
      (isElectric ? '<rect x="163" y="92" width="46" height="14" rx="4" transform="rotate(-20 185 99)" stroke-width="3"/>' : '') +
      (g === "MTB" ? '<path d="M230 86 L240 86" stroke-width="3" />' : '') +
      '<g fill="currentColor" stroke="none"><circle cx="72" cy="116" r="3.4"/><circle cx="248" cy="116" r="3.4"/></g></svg>';
  }
  function photoInner(b) {
    var src = photoFor(b);
    var art = '<span class="art-pill" aria-hidden="true"></span>' + bikeSvg(b.genre);
    if (src) return art + '<img class="bike-photo" src="' + esc(src) + '" alt="' + esc(b.brand + " " + b.model) + '" loading="lazy" decoding="async" referrerpolicy="no-referrer" />';
    return art;
  }
  function colorDotsHTML(b) {
    if (!b.colors || b.colors.length < 2) return "";
    var sel = colorIndex(b);
    return '<span class="color-dots" role="group" aria-label="색상 선택">' + b.colors.map(function (c, i) {
      return '<button type="button" class="color-dot' + (i === sel ? " is-on" : "") + '" data-action="color" data-id="' + esc(b.id) + '" data-color="' + i + '" style="--dot:' + esc(c.hex) + '" title="' + esc(c.name) + '" aria-label="색상 ' + esc(c.name) + '" aria-pressed="' + (i === sel) + '"></button>';
    }).join("") + '</span>';
  }
  function colorChipsHTML(b) {
    if (!b.colors || !b.colors.length) return "";
    var sel = colorIndex(b);
    var allChip = b.stockMerged
      ? '<button type="button" class="color-chip' + (sel < 0 ? " is-on" : "") + '" data-action="color" data-id="' + esc(b.id) + '" data-color="-1" aria-pressed="' + (sel < 0 ? "true" : "false") + '"><i class="is-all" aria-hidden="true"></i><span>전체</span><small>' + b.totalStock + '대</small></button>'
      : '';
    return '<div class="color-chips" role="group" aria-label="색상 선택">' + allChip + b.colors.map(function (c, i) {
      var cnt = c.stock ? (c.stock.f1 + c.stock.mezz + c.stock.f2 + c.stock.f4) : (c.available != null ? c.available : null);
      return '<button type="button" class="color-chip' + (i === sel ? " is-on" : "") + '" data-action="color" data-id="' + esc(b.id) + '" data-color="' + i + '" aria-pressed="' + (i === sel) + '" title="' + esc(c.name) + (cnt != null ? ' · ' + cnt + '대' : '') + '"><i style="--dot:' + esc(c.hex) + '"></i><span>' + esc(c.name) + '</span>' + (cnt != null ? '<small>' + (b.status === "order" ? "주문 " + cnt + "대" : cnt + "대") + '</small>' : '') + '</button>';
    }).join("") + '</div>';
  }
  /* 카드 안의 컴팩트 색상 칩 줄 — 색상을 누르면 그 색상의 층별 재고로, 다시 누르거나 '전체'를 누르면 합산으로 */
  function stockColorStripHTML(b) {
    if (!b.stockMerged || !b.colors || b.colors.length < 2) return "";
    var sel = colorIndex(b);
    var chips = '<button type="button" class="color-chip is-sm' + (sel < 0 ? " is-on" : "") + '" data-action="color" data-id="' + esc(b.id) + '" data-color="-1" aria-pressed="' + (sel < 0 ? "true" : "false") + '" title="전체 색상 합산 재고"><i class="is-all" aria-hidden="true"></i><span>전체</span><small>' + b.totalStock + '대</small></button>';
    chips += b.colors.map(function (c, i) {
      var cnt = c.stock ? (c.stock.f1 + c.stock.mezz + c.stock.f2 + c.stock.f4) : 0;
      return '<button type="button" class="color-chip is-sm' + (i === sel ? " is-on" : "") + '" data-action="color" data-id="' + esc(b.id) + '" data-color="' + i + '" aria-pressed="' + (i === sel ? "true" : "false") + '" title="' + esc(c.name) + ' · ' + cnt + '대' + (i === sel ? ' · 다시 누르면 전체 합산' : '') + '"><i style="--dot:' + esc(c.hex) + '" aria-hidden="true"></i><span>' + esc(c.name) + '</span><small>' + cnt + '대</small></button>';
    }).join("");
    return '<div class="color-strip" role="group" aria-label="색상 선택 — 색상을 누르면 그 색상 위치별 재고">' + chips + '</div>';
  }
  function instPillHTML(b) {
    if (!(b.price > 0)) return '';
    var m = state.installment || 6;
    var other = m === 6 ? 12 : 6;
    var monthly = instMonthly(quotePrice(b), m);
    var tilde = isPriceRange(b) ? '~' : '';
    return '<button type="button" class="inst-pill" data-action="inst-toggle" aria-label="' + m + '개월 할부 월 ' + fmtWon(monthly) + tilde + ' · 누르면 ' + other + '개월로 전환" title="무이자 기준 · 누르면 ' + other + '개월로 전환">' +
      '<span class="inst-val">월 ' + fmtWon(monthly) + tilde + '</span><small>' + m + '개월</small></button>';
  }
  function instBoxHTML(b) {
    var m = state.installment || 6;
    if (!(b.price > 0)) {
      return '<div class="inst-box" id="instBox"><span class="box-label">카드 할부</span>' +
        '<p class="inst-note">가격 미표기 모델 — 할부 조건은 수입사 문의</p></div>';
    }
    return '<div class="inst-box" id="instBox"><span class="box-label">카드 할부</span>' +
      '<div class="inst-row"><div class="inst-seg" role="group" aria-label="할부 개월">' +
        INST_OPTIONS.map(function (o) {
          return '<button type="button" class="' + (o === m ? 'is-on' : '') + '" data-action="inst-set" data-months="' + o + '" aria-pressed="' + (o === m) + '">' + o + '개월</button>';
        }).join("") +
      '</div><b class="inst-monthly" id="instMonthly">월 ' + fmtWon(instMonthly(quotePrice(b), m)) + (isPriceRange(b) ? '~' : '') + '</b></div>' +
      '<p class="inst-note">무이자 기준 · 카드사별 조건 상이</p></div>';
  }
  function opsLinkHTML(b, cls) {
    return '<a class="' + cls + '" href="' + esc(opsSaleUrl(b)) + '" target="_blank" rel="noopener" title="YMBike OPS 판매등록으로 보내기 (새 탭)">판매등록 →</a>';
  }

  function basisClass(basis) {
    if (basis === "공식") return "official";
    if (basis === "추정") return "estimated";
    return "unknown";
  }
  function basisBadgeHTML(basis) {
    return '<span class="basis basis-' + basisClass(basis) + '">' + esc(basis) + '</span>';
  }
  function httpUrl(u) {
    u = str(u);
    return /^https?:\/\//i.test(u) ? u : "";
  }
  /* 파란 '수입사 주문' 배지 — 수입사 공식 제품 페이지(b.url)가 있으면(new 탭) 누를 수 있는 링크 버튼,
     없으면 기존처럼 클릭 불가 배지로 fallback. 손님 모드는 링크 없이 '주문 가능 · …' 그대로. */
  function orderBadgeHTML(b, mode, extraCls) {
    var cls = "badge badge-order" + (extraCls ? " " + extraCls : "");
    var lead = b.leadTime || "2~3일";
    if (mode === "customer") return '<span class="' + cls + '">주문 가능 · ' + esc(lead) + '</span>';
    var href = httpUrl(b.url);
    if (href) {
      return '<a class="' + cls + ' badge-link" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer" data-stop="1" title="' +
        esc((b.importer || "수입사") + " 공식 제품 페이지 열기 (새 탭)") + '">수입사 주문 ↗</a>';
    }
    return '<span class="' + cls + '">수입사 주문</span>';
  }
  function statusBadgeHTML(b, mode) {
    if (b.status === "order") return orderBadgeHTML(b, mode, "");
    return '<span class="badge badge-stock">매장 보유</span>';
  }

  function fitBarHTML(b, h) {
    if (!hasOfficialFit(b)) return "";
    var span = CFG.heightMax - CFG.heightMin;
    var left = clamp(((b.fitMin - CFG.heightMin) / span) * 100, 0, 100);
    var width = clamp(((b.fitMax - b.fitMin) / span) * 100, 2, 100);
    var pos = clamp(((h - CFG.heightMin) / span) * 100, 0, 100);
    var inRange = h >= b.fitMin && h <= b.fitMax;
    return '<div class="fitbar fitbar-' + basisClass(b.fitBasis) + (inRange ? "" : " is-out") + '" title="권장 ' + b.fitMin + '–' + b.fitMax + 'cm · 손님 ' + h + 'cm">' +
      '<span class="fitbar-track"></span>' +
      '<span class="fitbar-range" style="left:' + left + '%;width:' + width + '%"></span>' +
      '<span class="fitbar-dot" style="left:' + pos + '%"></span></div>';
  }

  function locationGridHTML(b) {
    var st = colorStock(b);
    var sel = selectedColor(b);
    var label = sel ? ("선택 색상 " + sel.name + " 위치별 재고")
      : ((b.colors && b.colors.length) ? "전체 색상 합산 위치별 재고" : "위치별 재고");
    return '<div class="loc-grid" aria-label="' + esc(label) + '">' + FLOORS.map(function (f) {
      var n = (f === "1층") ? st.f1 : (f === "복층") ? st.mezz : (f === "2층") ? st.f2 : st.f4;
      return '<span class="loc-cell' + (n > 0 ? " is-on" : " is-zero") + '"><small>' + f + '</small><b>' + n + '</b></span>';
    }).join("") + '</div>';
  }
  function locPillsText(b) {
    var st = colorStock(b);
    var vals = [st.f1, st.mezz, st.f2, st.f4];
    return FLOORS.map(function (f, i) {
      return '<span class="' + (vals[i] > 0 ? "on" : "zero") + '">' + f + ' ' + vals[i] + '</span>';
    }).join("");
  }
  function orderLineHTML(b) {
    var lead = b.leadTime || "2~3일";
    return '<div class="order-line"><span class="order-mark" aria-hidden="true">↗</span><b>' + esc(b.importer) + '</b><span class="order-sep">·</span>주문 ' + esc(lead) +
      '<span class="order-sub">매장 재고 0</span></div>';
  }

  /* ───────────────────────── 가로형 카드 HTML ───────────────────────── */
  function cardHTML(item, idx) {
    var b = item.bike;
    var sc = item.score;
    var isOwner = state.mode === "owner";
    var inCompare = state.compare.indexOf(b.id) >= 0;
    var official = hasOfficialFit(b);
    var meta = genreMeta(b.genre);
    var yrTxt = yearShown(b);
    var sizeTxt = (b.frameSize && b.frameSize !== "-") ? (" " + b.frameSize) : "";

    return '' +
      '<article class="card is-' + b.status + (idx === 0 ? ' is-top' : '') + '" data-id="' + esc(b.id) + '" data-rank="' + (idx + 1) + '">' +
        '<button type="button" class="photo tone-' + meta.tone + '" data-action="lightbox" data-id="' + esc(b.id) + '" aria-label="' + esc(b.brand + " " + b.model) + ' 사진 확대">' +
          '<span class="rank-badge' + (idx === 0 ? ' is-top' : '') + '">' + pad2(idx + 1) + '</span>' +
          '<span class="genre-tag">' + esc(b.genre) + '</span>' +
          photoInner(b) +
        '</button>' +
        '<div class="card-body">' +
          '<div class="title-row">' +
            '<div class="title-main">' +
              '<div class="brand-line">' + (b.brand ? '<span class="brand">' + esc(b.brand) + '</span>' : '') + (yrTxt ? '<span class="year">' + esc(yrTxt) + '</span>' : '') + colorDotsHTML(b) + '</div>' +
              '<h3 class="model">' + esc(b.model) + '</h3>' +
            '</div>' +
            '<div class="title-side">' + statusBadgeHTML(b, state.mode) + (isOwner ? opsLinkHTML(b, "btn-ops") : '') + '</div>' +
          '</div>' +
          '<div class="fit-row' + (official ? '' : ' is-bare') + '">' +
            '<span class="frame-pill">' + esc(b.genre) + esc(sizeTxt) + '</span>' +
            (official
              ? '<span class="fit-range">' + b.fitMin + '–' + b.fitMax + 'cm</span>' +
                basisBadgeHTML("공식") +
                (isOwner ? '<span class="fit-state tone-' + sc.tone + '">' + esc(sc.label) + '</span>' : '') +
                fitBarHTML(b, state.height)
              : '') +
          '</div>' +
          '<div class="price-row">' +
            '<span class="price' + (b.price > 0 ? '' : ' is-ask') + (isPriceRange(b) ? ' is-range' : '') + '">' + priceText(b) + '</span>' +
            instPillHTML(b) +
            '<div class="card-actions">' +
              '<button type="button" class="btn-compare' + (inCompare ? " is-on" : "") + '" data-action="compare" data-id="' + esc(b.id) + '" aria-pressed="' + (inCompare ? "true" : "false") + '">' +
                (inCompare ? '<span class="chk" aria-hidden="true">✓</span> 담김' : '비교 담기') +
              '</button>' +
              '<button type="button" class="btn-detail" data-action="detail" data-id="' + esc(b.id) + '">' + (isOwner ? '상세·메모' : '상세') + '</button>' +
            '</div>' +
          '</div>' +
          (b.status === "stock" ? stockColorStripHTML(b) : '') +
          (isOwner ? (b.status === "stock" ? locationGridHTML(b) : orderLineHTML(b)) : '') +
        '</div>' +
      '</article>';
  }

  /* ───────────────────────── 컨트롤 렌더 / 동기화 ───────────────────────── */
  function renderControls() {
    $("#heightPresets").innerHTML = CFG.heightPresets.map(function (h) {
      return '<button type="button" class="preset" data-action="preset" data-height="' + h + '">' + h + '</button>';
    }).join("");

    $("#budgetChips").innerHTML = CFG.budgets.map(function (b) {
      return '<button type="button" class="chip" data-action="budget" data-budget="' + b.id + '">' + esc(b.label) + '</button>';
    }).join("");

    $("#genreChips").innerHTML = CFG.genres.map(function (g) {
      var id = (g === "전체") ? "all" : g;
      return '<button type="button" class="chip" data-action="genre" data-genre="' + esc(id) + '">' + esc(g) + '</button>';
    }).join("");

    var impNames = IMPORTERS.map(function (i) { return i.name; }).join(", ");
    $("#stockChips").innerHTML = CFG.stockScopes.map(function (s) {
      var tip = s.id === "order" ? "주문 가능 수입사 " + IMPORTERS.length + "곳 기준: " + impNames : (s.id === "stock" ? "매장 재고가 있는 자전거만 (왼쪽 컬럼)" : "매장 보유 + 수입사 주문 가능 모두 표시");
      return '<button type="button" class="chip" data-action="stock" data-stock="' + s.id + '" title="' + esc(tip) + '">' + esc(s.label) + '</button>';
    }).join("");
  }

  function syncControls() {
    if (state.stock === "order") state.mobileTab = "order";
    else if (state.stock === "stock") state.mobileTab = "stock";
    document.body.dataset.mode = state.mode;
    document.body.dataset.mobileTab = state.mobileTab;

    var hv = $("#heightValue");
    hv.textContent = String(state.height);
    var slider = $("#heightSlider");
    if (Number(slider.value) !== state.height) slider.value = String(state.height);
    slider.setAttribute("aria-valuetext", state.height + "cm");

    $$("#heightPresets .preset").forEach(function (el) {
      var on = Number(el.dataset.height) === state.height;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $$("#budgetChips .chip").forEach(function (el) {
      var on = el.dataset.budget === state.budget;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $$("#genreChips .chip").forEach(function (el) {
      var on = el.dataset.genre === state.genre;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $$("#stockChips .chip").forEach(function (el) {
      var on = el.dataset.stock === state.stock;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $$(".col-range").forEach(function (el) {
      var on = !!state.showOutOfRange;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
      el.title = on
        ? "전체 보기 ON — 다시 누르면 공식 권장키 ±3cm 안 모델만 보기"
        : "공식 권장키가 없거나 손님 키 ±3cm 밖 모델까지 모두 보기 (기본 OFF)";
    });
    $$(".mode-switch button").forEach(function (el) {
      var on = el.dataset.mode === state.mode;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $$("#mobileTabs button").forEach(function (el) {
      var on = el.dataset.tab === state.mobileTab;
      el.classList.toggle("is-on", on);
      el.setAttribute("aria-selected", on ? "true" : "false");
    });

    var app = $("#app");
    app.classList.toggle("rail-collapsed", !!state.railCollapsed);
    app.classList.toggle("rail-open", !!state.railOpen);
    var toggle = $(".rail-toggle");
    if (toggle) {
      var lbl = state.railCollapsed ? "사이드바 펼치기" : "사이드바 접기";
      toggle.setAttribute("aria-label", lbl);
      toggle.title = lbl;
    }
    var rail = $("#rail");
    rail.classList.toggle("is-open", !!state.railOpen);
    var backdrop = $("#railBackdrop");
    backdrop.hidden = !state.railOpen;
    var hb = $("#railOpenBtn");
    if (hb) hb.setAttribute("aria-expanded", state.railOpen ? "true" : "false");
    document.body.classList.toggle("rail-open", !!state.railOpen);
    syncInstallUI();
  }

  function budgetLabel(id) {
    for (var i = 0; i < CFG.budgets.length; i++) if (CFG.budgets[i].id === id) return CFG.budgets[i].label;
    return "전체";
  }
  function stockLabel(id) {
    for (var i = 0; i < CFG.stockScopes.length; i++) if (CFG.stockScopes[i].id === id) return CFG.stockScopes[i].label;
    return "전체";
  }
  function condText() {
    return [state.height + "cm", budgetLabel(state.budget), (state.genre === "all" ? "전체 장르" : state.genre), stockLabel(state.stock)].join(" · ");
  }

  function orderHintHTML() {
    var isOwner = state.mode === "owner";
    if (!isOwner) {
      return '<div class="order-hint is-customer"><b>주문 가능 모델 안내</b><p>주문 가능한 모델은 입금 확인 후 2~5일 내 매장으로 입고됩니다. 주문 전 매장에서 사이즈를 함께 확인해 드려요.</p></div>';
    }
    var chips = IMPORTERS.map(function (i) { return '<span>' + esc(i.name) + '</span>'; }).join("");
    return '<div class="order-hint"><b>수입사 주문은 ' + IMPORTERS.length + '곳 기준</b>' +
      '<p>★ YMBike OPS v122 즐겨찾기 수입사만 발주할 수 있습니다. 이 ' + IMPORTERS.length + '곳 외 수입사의 주문 모델은 추천에서 자동 제외됩니다.</p>' +
      '<div class="order-hint-chips">' + chips + '</div></div>';
  }

  /* ───────────────────────── 컬럼 렌더 ───────────────────────── */
  function renderColumn(kind, items) {
    var list = $(kind === "stock" ? "#listStock" : "#listOrder");
    var moreBtn = $(kind === "stock" ? "#moreStock" : "#moreOrder");
    var expanded = !!state.expandedCols[kind];
    var scrollTop = list.scrollTop;
    var visible = expanded ? items : items.slice(0, PER_COL);

    if (!items.length) {
      var hid = state.heightHidden || { stock: 0, order: 0, total: 0, noFitStock: 0, noFitOrder: 0, noFitTotal: 0 };
      var hidCol = kind === "stock" ? hid.stock : hid.order;
      var noFitCol = kind === "stock" ? (hid.noFitStock || 0) : (hid.noFitOrder || 0);
      var rangeEmptyBtn = (!state.showOutOfRange && hidCol > 0)
        ? '<button type="button" class="col-empty-range" data-action="toggle-range">권장키 없음·범위 밖 모델 보기 · ' + hidCol + '개</button>' : '';
      var emptyMsg;
      if (kind === "stock" && state.genre === "프레임") emptyMsg = '<b>프레임셋은 매장 재고 없이 수입사 주문만 가능합니다</b>오른쪽 <b>수입사 주문 가능</b> 컬럼에서 보세요.';
      else if (!state.showOutOfRange && hidCol > 0) emptyMsg = '<b>손님 키 ' + state.height + 'cm 공식 권장키(±3cm)에 맞는 ' + (kind === "stock" ? "매장 보유" : "수입사 주문 가능") + ' 자전거가 없습니다</b>권장키 없음·범위 밖 ' + hidCol + '개 모델' + (noFitCol ? ' (권장키 없음 ' + noFitCol + '개)' : '') + '이 숨겨져 있습니다 — 전체 보기(미확인 포함)를 눌러 보세요.';
      else if (kind === "stock") emptyMsg = '<b>조건에 맞는 매장 보유 자전거가 없습니다</b>예산·장르를 넓혀 보세요.';
      else emptyMsg = '<b>조건에 맞는 수입사 주문 가능 자전거가 없습니다</b>예산·장르를 넓혀 보세요.';
      list.innerHTML = '<div class="col-empty"><div>' + emptyMsg + '</div>' + rangeEmptyBtn + '<button type="button" data-action="reset">조건 초기화</button></div>';
      moreBtn.hidden = true;
    } else {
      var hint = (kind === "order" && items.length <= PER_COL) ? orderHintHTML() : "";
      list.innerHTML = visible.map(function (item, i) { return cardHTML(item, i); }).join("") + hint;
      if (items.length > PER_COL) {
        moreBtn.hidden = false;
        moreBtn.textContent = expanded ? "접기" : ("더보기 +" + (items.length - PER_COL));
      } else {
        moreBtn.hidden = true;
      }
    }
    list.scrollTop = scrollTop;
  }

  function renderResults() {
    var results = computeResults();
    state.results = results;
    var g = groupResults(results);

    $("#countStock").textContent = String(g.stock.length);
    $("#countOrder").textContent = String(g.order.length);
    $("#mtStockCount").textContent = String(g.stock.length);
    $("#mtOrderCount").textContent = String(g.order.length);
    $("#split").dataset.scope = state.stock;

    var isOwner = state.mode === "owner";
    var hid = state.heightHidden || { stock: 0, order: 0, total: 0, noFitStock: 0, noFitOrder: 0, noFitTotal: 0 };
    var ssNow = stockSummary();
    var stockRangeNote = state.showOutOfRange ? (hid.stock ? " · 권장키 없음·범위 밖 " + hid.stock + "개 포함" : "") : (hid.stock ? " · 권장키 없음·범위 밖 " + hid.stock + "개 숨김" : "");
    var orderRangeNote = state.showOutOfRange ? (hid.order ? " · 권장키 없음·범위 밖 " + hid.order + "개 포함" : "") : (hid.order ? " · 권장키 없음·범위 밖 " + hid.order + "개 숨김" : "");
    $("#subStock").textContent = (isOwner ? "지금 바로 출고 · 위치별 재고" : "지금 바로 출고 가능") + " · 총 " + ssNow.units + "대" + (ssNow.count !== g.stock.length ? "·" + g.stock.length + "장" : "") + " · " + state.height + "cm 기준 정렬" + stockRangeNote;
    $("#subOrder").textContent = (isOwner ? ("주문 가능 수입사 " + IMPORTERS.length + "곳 · 실제 카탈로그") : "주문 후 입고 · 예상 출고일 안내") + " · " + state.height + "cm 기준 정렬" + orderRangeNote;

    // 스코프에 따라 안 보이는 컬럼은 렌더 생략해도 되지만, 모바일 탭 전환을 위해 항상 렌더
    renderColumn("stock", g.stock);
    renderColumn("order", g.order);

    var foot;
    var noFitText = hid.noFitTotal ? " (권장키 없음 " + hid.noFitTotal + "개)" : "";
    var rangeFoot = state.showOutOfRange
      ? ("전체 보기(미확인 포함) ON" + (hid.total ? " · 권장키 없음·범위 밖 " + hid.total + "개 포함" : ""))
      : (hid.total ? "권장키 없음·범위 밖 " + hid.total + "개 숨김" + noFitText + " — 전체 보기(미확인 포함)로 모두 보기" : "공식 권장키 ±3cm 안만 표시");
    if (!g.stock.length && !g.order.length) {
      foot = "조건에 맞는 자전거가 없습니다 · " + condText() + " · " + rangeFoot;
    } else if (state.stock === "stock") {
      foot = "매장 보유만 보기 · " + condText() + " · " + rangeFoot;
    } else if (state.stock === "order") {
      foot = "수입사 주문만 보기 · " + condText() + " · " + rangeFoot;
    } else {
      foot = condText() + " · " + rangeFoot + " · 왼쪽 매장 보유 " + g.stock.length + "장 " + ssNow.units + "대 · 오른쪽 수입사 주문 가능 " + g.order.length + "대 · 첫 화면 5대는 같은 모델(브랜드+시리즈) 없이 서로 다른 브랜드 우선";
    }
    $("#resultsFoot").textContent = foot;

    // 모달이 열려 있으면 최신 상태 반영
    if (!$("#overlay").hidden && state.modal) {
      if (state.modal.type === "compare") renderCompareModal();
      else if (state.modal.type === "detail") renderDetailModal(state.modal.id);
      else if (state.modal.type === "settings") renderSettingsModal();
      else if (state.modal.type === "importers") renderImportersModal();
    }
  }

  function renderAll() {
    syncControls();
    renderResults();
    renderTray();
    updateStatus();
    updateMemoUI();
  }

  /* ───────────────────────── 상담 메모 (localStorage) ───────────────────────── */
  function updateMemoUI() {
    var n = (state.memos || []).length;
    var el = $("#railMemoCount");
    if (el) { el.textContent = String(n); el.classList.toggle("is-zero", n === 0); }
  }
  function loadMemos() {
    try {
      var raw = localStorage.getItem(LS_MEMO_KEY);
      var arr = raw ? JSON.parse(raw) : [];
      state.memos = Array.isArray(arr) ? arr.filter(function (m) { return m && m.id; }) : [];
    } catch (e) { state.memos = []; }
  }
  function saveMemos() {
    try { localStorage.setItem(LS_MEMO_KEY, JSON.stringify(state.memos)); } catch (e) { /* 무시 */ }
  }

  /* ───────────────────────── 비교 트레이 / 카운트 ───────────────────────── */
  function updateCompareUI() {
    var n = state.compare.length, lim = CFG.compareLimit;
    var tc = $("#topCompareCount"); if (tc) tc.textContent = String(n);
    var tb = $("#topCompareBtn");
    if (tb) {
      tb.classList.toggle("has-items", n > 0);
      tb.setAttribute("aria-label", "비교함 열기 · " + n + "/" + lim);
    }
    var rc = $("#railCompareCount");
    if (rc) { rc.textContent = String(n); rc.classList.toggle("is-zero", n === 0); }
  }

  function renderTray() {
    var tray = $("#compareTray");
    var ids = state.compare;
    updateCompareUI();
    if (!ids.length) {
      tray.hidden = true;
      document.body.classList.remove("has-compare");
      return;
    }
    tray.hidden = false;
    document.body.classList.add("has-compare");
    var slots = "";
    for (var i = 0; i < CFG.compareLimit; i++) {
      var b = ids[i] ? findBike(ids[i]) : null;
      if (!b) {
        slots += '<span class="tray-slot is-empty" aria-hidden="true">빈 자리</span>';
      } else {
        slots += '<span class="tray-slot is-filled">' +
          '<span class="tray-idx">' + (i + 1) + '</span>' +
          '<span class="tray-name">' + esc(b.brand) + ' ' + esc(b.model) + '</span>' +
          '<button type="button" class="tray-x" data-action="compare-remove" data-id="' + esc(b.id) + '" aria-label="' + esc(b.brand + " " + b.model) + ' 비교에서 빼기">×</button>' +
          '</span>';
      }
    }
    tray.innerHTML = '' +
      '<span class="tray-label">비교 <b>' + ids.length + '</b><small>/' + CFG.compareLimit + '</small></span>' +
      '<div class="tray-slots">' + slots + '</div>' +
      '<div class="tray-actions">' +
        '<button type="button" class="btn-tray-go" data-action="open-compare"' + (ids.length < 2 ? ' disabled title="2대 이상 담으면 나란히 비교"' : '') + '>비교하기</button>' +
        '<button type="button" class="btn-tray-clear" data-action="clear-compare">비우기</button>' +
      '</div>';
  }

  function toggleCompare(id) {
    var i = state.compare.indexOf(id);
    if (i >= 0) {
      state.compare.splice(i, 1);
      clearCompareExtras(id);
      toast("비교에서 뺐습니다");
    } else if (state.compare.length >= CFG.compareLimit) {
      toast("비교는 최대 " + CFG.compareLimit + "대까지 담을 수 있습니다");
      return;
    } else {
      state.compare.push(id);
      toast("비교에 담았습니다 · " + state.compare.length + "/" + CFG.compareLimit);
    }
    renderResults();
    renderTray();
    if (state.modal && state.modal.type === "compare") {
      if (state.compare.length < 2) closeModal();
      else renderCompareModal();
    }
  }
  function removeCompare(id) {
    var i = state.compare.indexOf(id);
    if (i < 0) return;
    state.compare.splice(i, 1);
    clearCompareExtras(id);
    renderResults();
    renderTray();
    if (state.modal && state.modal.type === "compare") {
      if (state.compare.length < 2) closeModal();
      else renderCompareModal();
    }
  }
  function clearCompare() {
    state.compare.forEach(clearCompareExtras);
    state.compare = [];
    if (state.modal && state.modal.type === "compare") closeModal();
    renderResults();
    renderTray();
  }

  /* ───────────────────────── 상태 배지 (탑바 + 사이드바) ───────────────────────── */
  function stockSummary() {
    var stockBikes = state.bikes.filter(function (b) { return b.status === "stock" && b.totalStock > 0; });
    var units = 0;
    stockBikes.forEach(function (b) { units += b.totalStock; });
    return { count: stockBikes.length, units: units };
  }
  function updateStatus() {
    var chip = $("#dataStatus"), txt = $("#dataStatusTxt");
    var rs = $("#railStatus"), rt = $("#railStatusTxt");
    var ss = stockSummary();
    var catN = state.catalogCount || 0;
    var catTxt = "카탈로그 " + catN + "대";
    var base = "매장 실재고 " + ss.count + "모델·" + ss.units + "대";
    var when = state.stockUpdated ? String(state.stockUpdated).slice(11, 16) : "";
    var label, shortLabel, st;
    if (state.sheetState === "ready") {
      st = "ready"; label = "실시간 동기화됨 · " + base + " · " + catTxt; shortLabel = "실시간 동기화됨";
    } else if (state.sheetState === "loading") {
      st = "pending"; label = base + " · " + catTxt + " · 실시간 확인 중…"; shortLabel = "실시간 확인 중…";
    } else if (state.sheetState === "error") {
      st = "error"; label = base + " · " + catTxt + " · 스냅샷" + (when ? " " + when : ""); shortLabel = "스냅샷 " + (when || "재고");
    } else {
      st = "pending"; label = base + " · " + catTxt; shortLabel = base;
    }
    if (txt) txt.textContent = label;
    if (chip) {
      chip.dataset.state = st;
      chip.title = (state.sheetState === "ready"
        ? "재고관리표 ver2 라이브(/exec)에서 " + when + " 기준으로 받은 실제 매장 재고"
        : "내장 스냅샷" + (when ? "(" + when + " 기준)" : "")) +
        " · 매장 실재고 " + ss.count + "종·" + ss.units + "대 + 수입사 카탈로그 " + catN + "대";
    }
    if (rt) rt.textContent = shortLabel;
    if (rs) {
      rs.dataset.state = st;
      rs.title = label + " · 연동 설정 보기";
    }
  }

  /* ───────────────────────── PWA 앱 설치 ───────────────────────── */
  var installPromptEvent = null;

  function isStandaloneMode() {
    try {
      if (window.matchMedia) {
        if (window.matchMedia("(display-mode: standalone)").matches) return true;
        if (window.matchMedia("(display-mode: minimal-ui)").matches) return true;
        if (window.matchMedia("(display-mode: fullscreen)").matches) return true;
      }
    } catch (e) { /* 무시 */ }
    if (window.navigator && window.navigator.standalone === true) return true;
    return false;
  }
  function syncInstallUI() {
    var btn = $("#railInstallBtn");
    if (!btn) return;
    var installed = !!state.installed || isStandaloneMode();
    btn.hidden = installed;
    var ready = !!installPromptEvent;
    btn.classList.toggle("is-ready", ready && !installed);
    if (!installed) {
      btn.title = ready ? "앱 설치 · 지금 바로 설치할 수 있습니다" : "앱 설치 · 설치 방법 보기";
    }
  }
  function initInstallPrompt() {
    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      installPromptEvent = e;
      syncInstallUI();
    });
    window.addEventListener("appinstalled", function () {
      installPromptEvent = null;
      state.installed = true;
      syncInstallUI();
      toast("앱이 설치되었습니다 · 홈 화면·바탕화면에서 여세요");
    });
    try {
      if (window.matchMedia) {
        var mq = window.matchMedia("(display-mode: standalone)");
        if (mq && mq.addEventListener) mq.addEventListener("change", syncInstallUI);
        else if (mq && mq.addListener) mq.addListener(syncInstallUI);
      }
    } catch (e) { /* 무시 */ }
    syncInstallUI();
  }
  function handleInstallClick() {
    if (state.installed || isStandaloneMode()) { syncInstallUI(); return; }
    if (installPromptEvent) {
      var ev = installPromptEvent;
      installPromptEvent = null;
      syncInstallUI();
      try {
        ev.prompt();
      } catch (err) {
        closeRail();
        openModal("install");
        return;
      }
      var choice = ev.userChoice;
      if (choice && typeof choice.then === "function") {
        choice.then(function (res) {
          if (res && res.outcome === "accepted") {
            state.installed = true;
            syncInstallUI();
            toast("앱 설치를 시작했습니다 · 홈 화면·바탕화면 아이콘으로 열 수 있습니다");
          } else {
            toast("설치를 취소했습니다 · 다시 '앱 설치'를 누르면 안내를 보여 드립니다");
          }
        }).catch(function () { /* 무시 */ });
      }
      return;
    }
    closeRail();
    openModal("install");
  }
  function detectInstallPlatform() {
    var ua = navigator.userAgent || "";
    var touchMac = /Macintosh/.test(ua) && (navigator.maxTouchPoints || 0) > 1;
    if (/iPhone|iPad|iPod/.test(ua) || touchMac) return "ios";
    if (/Android/.test(ua)) return "android";
    if (/Edg\//.test(ua) || (/Chrome\//.test(ua) && !/OPR\//.test(ua))) return "pc";
    return "other";
  }
  function renderInstallModal() {
    var modal = $("#modal");
    var platform = detectInstallPlatform();
    var guides = [
      { id: "android", title: "Android Chrome", steps: [
        "오른쪽 위 <b>⋮</b> 메뉴를 탭",
        "<b>앱 설치</b> 또는 <b>홈 화면에 추가</b>를 선택",
        "<b>설치</b>를 누르면 홈 화면에 <b>YMBike 상담 V2</b> 아이콘이 생깁니다"
      ] },
      { id: "ios", title: "iPhone · iPad Safari", steps: [
        "브라우저 <b>공유</b> 버튼(□↑)을 탭",
        "목록에서 <b>홈 화면에 추가</b>를 선택",
        "오른쪽 위 <b>추가</b>를 탭하면 홈 화면에 아이콘이 생깁니다"
      ] },
      { id: "pc", title: "PC Chrome · Edge", steps: [
        "주소창 오른쪽의 <b>설치</b> 아이콘(모니터 ↓)을 클릭 — 안 보이면 메뉴 <b>⋮</b>",
        "Chrome: <b>저장 및 공유 → 앱으로 설치</b> · Edge: <b>앱 → 이 사이트를 앱으로 설치</b>",
        "<b>설치</b>를 누르면 바탕화면·앱 목록에 아이콘이 생기고 창으로 열립니다"
      ] },
      { id: "other", title: "기타 브라우저", steps: [
        "Chrome · Edge · Android Chrome · iPhone Safari에서 설치할 수 있습니다",
        "그 외 브라우저는 메뉴의 <b>앱 설치 / 홈 화면에 추가</b> 항목을 확인해 주세요"
      ] }
    ];
    /* 이 기기 안내를 맨 위로 */
    var ordered = guides.slice().sort(function (a, b) {
      return (a.id === platform ? -1 : 0) - (b.id === platform ? -1 : 0);
    });
    var url = location.href.split("#")[0];
    modal.className = "modal modal-narrow modal-install";
    modal.innerHTML = '' +
      modalHead("INSTALL · 앱 설치", "앱으로 설치하기") +
      '<div class="modal-scroll">' +
        '<p class="set-lead">이 판매상담 앱을 기기에 설치하면 홈 화면·바탕화면 아이콘으로 열리고, 브라우저 주소창 없이 <b>전체 화면</b>으로 실행됩니다.</p>' +
        '<div class="install-steps">' +
          ordered.map(function (g) {
            var cur = g.id === platform;
            return '<div class="install-step' + (cur ? ' is-current' : '') + '" data-platform="' + g.id + '">' +
              '<div class="install-step-head"><b>' + esc(g.title) + '</b>' + (cur ? '<em>이 기기</em>' : '') + '</div>' +
              '<ol class="install-list">' + g.steps.map(function (s) { return '<li>' + s + '</li>'; }).join("") + '</ol>' +
            '</div>';
          }).join("") +
        '</div>' +
        '<div class="install-url-row"><code id="installUrl">' + esc(url) + '</code><button type="button" class="btn-ghost" data-action="copy-install-url">주소 복사</button></div>' +
        '<p class="install-note">이미 설치한 기기에서는 이 버튼이 자동으로 숨겨집니다. 열려 있는 앱 안에서 다시 설치할 필요는 없습니다.</p>' +
      '</div>' +
      '<div class="modal-foot"><span class="foot-note">Android Chrome · iPhone Safari · PC Chrome / Edge</span><button type="button" class="btn-primary" data-action="close-modal">닫기</button></div>';
  }
  function copyInstallUrl() {
    var url = location.href.split("#")[0];
    function fallback() {
      try {
        var ta = document.createElement("textarea");
        ta.value = url; ta.setAttribute("readonly", "");
        ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.select();
        var ok = document.execCommand("copy");
        document.body.removeChild(ta);
        return ok;
      } catch (e) { return false; }
    }
    function done(ok) { toast(ok ? "설치 주소를 복사했습니다" : "주소를 복사하지 못했습니다 · 길게 눌러 복사해 주세요"); }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { done(true); }, function () { done(fallback()); });
    } else {
      done(fallback());
    }
  }

  /* ───────────────────────── 모달 공통 ───────────────────────── */
  function modalHead(eyebrow, title) {
    return '<div class="modal-head">' +
      '<div class="modal-title-wrap"><span class="eyebrow">' + esc(eyebrow) + '</span><h2 id="modalTitle">' + esc(title) + '</h2></div>' +
      '<button type="button" class="modal-close" data-action="close-modal" aria-label="닫기">' + ICON_X + '</button>' +
      '</div>';
  }

  function openModal(type, extra) {
    state.modal = Object.assign({ type: type }, extra || {});
    if ($("#overlay").hidden) state.modalOpener = document.activeElement;
    if (type === "detail") renderDetailModal(state.modal.id);
    else if (type === "compare") renderCompareModal();
    else if (type === "importers") renderImportersModal();
    else if (type === "settings") renderSettingsModal();
    else if (type === "memos") renderMemosModal();
    else if (type === "qr") renderQrModal();
    else if (type === "install") renderInstallModal();
    openOverlay();
  }
  function openDetail(id) {
    var b = findBike(id);
    if (!b) return;
    openModal("detail", { id: id });
  }
  function openCompare() {
    if (state.compare.length < 2) {
      toast(state.compare.length === 0 ? "비교함이 비어 있습니다 · 카드의 '비교 담기'를 눌러 주세요" : "2대 이상 담으면 나란히 비교할 수 있습니다");
      return;
    }
    openModal("compare");
  }
  function openImporters() { openModal("importers"); }
  function openSettings() { openModal("settings"); }
  function openMemos() {
    state.memoEditId = null;
    state.memoDeleteId = null;
    openModal("memos");
  }

  /* ───────────────────────── 상세 모달 ───────────────────────── */
  function detailHTML(b) {
    var sc = scoreBike(b, state.height);
    var mode = state.mode;
    var isOwner = mode === "owner";
    var official = hasOfficialFit(b);
    var inCompare = state.compare.indexOf(b.id) >= 0;
    var impInfo = importerInfo(b.importer);
    var yrNum = yearNumShown(b), yrMy = myLabelShown(b);

    var stockSection;
    if (isOwner) {
      if (b.status === "stock") {
        stockSection = '<div class="detail-block"><span class="box-label">위치별 재고' + (b.colors && b.colors.length ? ' · ' + esc(bikeColorName(b)) : '') + '</span>' + locationGridHTML(b) + '</div>';
      } else {
        stockSection = '<div class="detail-block order-box"><span class="box-label">수입사 주문</span>' +
          '<p class="order-big"><b>' + esc(b.importer) + '</b> · 주문 ' + esc(b.leadTime || "2~3일") + '</p>' +
          '<p class="order-small">주문 가능 수입사 ' + IMPORTERS.length + '곳 기준 충족' + (impInfo && impInfo.brands ? ' · 취급 ' + esc(impInfo.brands.join(" / ")) : '') + '</p>' +
          (b.url ? '<p class="order-small"><a class="order-link" href="' + esc(b.url) + '" target="_blank" rel="noopener">수입사 제품 페이지 ↗</a></p>' : '') +
          '</div>';
      }
    } else {
      stockSection = '<div class="detail-block"><span class="box-label">재고</span><div class="stock-line">' +
        (b.status === "stock"
          ? '<span class="badge badge-stock badge-inline">매장 보유</span><span class="stock-sub">바로 출고 가능</span>'
          : '<span class="badge badge-order badge-inline">주문 가능 · ' + esc(b.leadTime || "2~3일") + '</span>') +
        '</div></div>';
    }

    var ownerBoxes = "";
    if (isOwner) {
      if (official) {
        ownerBoxes += '<div class="detail-block score-box"><span class="box-label">추천 근거 · 손님 ' + state.height + 'cm</span>' +
          '<p class="score-line"><b>' + sc.score + '점</b> · ' + esc(sc.label) + ' ' + basisBadgeHTML("공식") + '</p>' +
          '<p class="score-detail">' + esc(sc.detail) + '</p></div>';
      }
      if (b.memo) ownerBoxes += '<div class="detail-block memo-box"><span class="box-label">상담 메모</span><p>' + esc(b.memo) + '</p></div>';
      if (b.note) ownerBoxes += '<div class="detail-block memo-box"><span class="box-label">수입사 비고</span><p>' + esc(b.note).replace(/\n/g, "<br>") + '</p></div>';
    }

    var specRows = [
      ["무게", b.specs.weight], ["소재", b.specs.material], ["변속", b.specs.drivetrain],
      ["브레이크", b.specs.brake], ["휠", b.specs.wheel]
    ].filter(function (r) { return r[1]; }).map(function (r) {
      return '<div class="spec-item"><dt>' + r[0] + '</dt><dd>' + esc(r[1]) + '</dd></div>';
    }).join("");

    var hasColors = !!(b.colors && b.colors.length);
    var colorBox = hasColors ? '<div class="detail-block color-box"><span class="box-label">색상</span>' + colorChipsHTML(b) +
      '<p class="color-stock-note">' + (b.stockMerged && !selectedColor(b)
        ? '전체 색상 합산 <b>' + b.totalStock + '대</b> · 색상을 누르면 그 색상 위치별 재고만'
        : '선택 색상 재고 <b>' + bikeColorTotal(b) + '대</b> · 전체 <b>' + b.totalStock + '대</b>' + (b.status === "order" ? ' (수입사 주문)' : '')) + '</p></div>' : '';

    return '' +
      modalHead("DETAIL · " + b.genre + (isOwner ? " · 사장님 모드" : " · 손님 모드"), b.brand + " " + b.model) +
      '<div class="modal-scroll"><div class="detail-body">' +
        '<div class="detail-photo-col">' +
          '<button type="button" class="detail-photo tone-' + genreMeta(b.genre).tone + '" data-action="lightbox" data-id="' + esc(b.id) + '" aria-label="' + esc(b.brand + " " + b.model) + ' 사진 확대">' +
            statusBadgeHTML(b, mode) +
            '<span class="genre-tag">' + esc(b.genre) + '</span>' +
            photoInner(b) +
            '<span class="photo-zoom-hint" aria-hidden="true">사진 확대</span>' +
          '</button>' +
          (b.highlights.length ? '<div class="detail-features">' + b.highlights.map(function (h) { return '<span class="feat-chip">' + esc(h) + '</span>'; }).join("") + '</div>' : '') +
          (specRows ? '<dl class="spec-list">' + specRows + '</dl>' : '') +
        '</div>' +
        '<div class="detail-info">' +
          '<div class="detail-meta-row">' +
            '<span class="meta-pill">' + esc(b.genre) + '</span>' +
            (b.frameSize && b.frameSize !== "-" ? '<span class="meta-pill">프레임 ' + esc(b.frameSize) + '</span>' : '') +
            (b.wheel ? '<span class="meta-pill">' + esc(b.wheel) + '</span>' : '') +
            (yrNum ? '<span class="meta-pill">' + esc(yrNum) + '년식</span>' : '') +
            (yrMy ? '<span class="meta-pill">연식 ' + esc(yrMy) + '</span>' : '') +
            (!hasColors && b.color ? '<span class="meta-pill">' + esc(b.color) + '</span>' : '') +
            (b.genreRaw && b.genreRaw !== b.genre ? '<span class="meta-pill is-soft">분류 ' + esc(b.genreRaw) + '</span>' : '') +
          '</div>' +
          (b.series ? '<p class="detail-series">' + esc(b.series) + '</p>' : '') +
          colorBox +
          '<div class="detail-fit">' +
            (official
              ? '<div class="fit-row">' +
                  '<span class="fit-range">' + b.fitMin + '–' + b.fitMax + 'cm</span>' +
                  basisBadgeHTML("공식") +
                  '<span class="fit-state tone-' + sc.tone + '">' + esc(sc.label) + '</span>' +
                  fitBarHTML(b, state.height) +
                '</div>'
              : (isOwner ? '<p class="detail-no-fit">공식 권장키 자료가 없는 모델 — 장르·예산·프레임 사이즈 기준으로 노출합니다.</p>' : '')) +
          '</div>' +
          '<div class="detail-price">' +
            '<span class="price' + (b.price > 0 ? '' : ' is-ask') + '">' + priceText(b) + '</span>' +
          '</div>' +
          instBoxHTML(b) +
          stockSection +
          ownerBoxes +
          '<div class="detail-actions">' +
            '<button type="button" class="btn-compare btn-lg' + (inCompare ? ' is-on' : '') + '" data-action="compare" data-id="' + esc(b.id) + '" aria-pressed="' + (inCompare ? 'true' : 'false') + '">' +
              (inCompare ? '<span class="chk" aria-hidden="true">✓</span> 담김' : '비교 담기') +
            '</button>' +
            (isOwner ? opsLinkHTML(b, "btn-ops btn-ops-lg") : '') +
            '<button type="button" class="btn-detail btn-lg" data-action="close-modal">닫기</button>' +
          '</div>' +
        '</div>' +
      '</div>' + accessorySetHTML(b) + '</div>';
  }
  function accessorySetHTML(b) {
    if (b.genre === "프레임" || b.genre === "기타") return '';
    var set = ACCESSORY_SETS[b.genre] || ACCESSORY_SETS["하이브리드"];
    var minT = 0, maxT = 0;
    var items = set.map(function (it, i) {
      minT += it.min; maxT += it.max;
      return '<div class="set-item"><span class="set-idx">' + pad2(i + 1) + '</span><div class="set-txt"><b>' + esc(it.name) + '</b><small>예상 ' + esc(wonRange(it.min, it.max)) + '</small></div></div>';
    }).join("");
    return '<section class="detail-set" aria-label="함께 사면 좋은 세트">' +
      '<div class="set-head"><span class="box-label">함께 사면 좋은 세트 · ' + esc(b.genre) + '</span><span class="set-total">세트 합계 예상 ' + esc(wonRange(minT, maxT)) + '</span></div>' +
      '<div class="set-grid">' + items + '</div>' +
      '<p class="set-note">손님 장르에 맞춘 추천 구성 · 재고에 따라 브랜드·가격은 달라질 수 있습니다</p></section>';
  }
  function renderDetailModal(id) {
    var b = findBike(id);
    if (!b) { closeModal(); return; }
    var oldScroll = $("#modal .modal-scroll");
    var keepTop = oldScroll ? oldScroll.scrollTop : 0;
    var modal = $("#modal");
    modal.className = "modal modal-detail";
    modal.innerHTML = detailHTML(b);
    var sc2 = $("#modal .modal-scroll");
    if (sc2) sc2.scrollTop = keepTop;
  }

  /* ───────────────────────── 비교함 할인 · 추가 용품/서비스 ───────────────────────── */
  function discountInfo(b) {
    var d = state.discounts[b.id];
    if (!d || !(b.price > 0)) return null;
    var val = Number(d.value) || 0;
    if (val <= 0) return null;
    if (d.type === "amount") {
      var amt = Math.min(Math.round(val), b.price);
      if (amt <= 0) return null;
      return { type: "amount", value: amt, amount: amt, pct: Math.round((amt / b.price) * 1000) / 10, label: "-" + fmtWon(amt) };
    }
    var pct = Math.min(val, 90);
    if (pct <= 0) return null;
    var amount = Math.round(b.price * pct / 100);
    return { type: "percent", value: pct, amount: amount, pct: pct, label: "-" + pct + "% · -" + fmtWon(amount) };
  }
  function hasActiveDiscount(b) { return !!discountInfo(b); }
  function serviceList(b) {
    var arr = state.services[b.id];
    return Array.isArray(arr) ? arr : [];
  }
  function serviceTotals(b) {
    var list = serviceList(b);
    var svcSum = 0, paidSum = 0, svc = [], paid = [];
    list.forEach(function (it) {
      var price = Math.max(0, Number(it.price) || 0);
      if (it.service) { svcSum += price; svc.push(it); } else { paidSum += price; paid.push(it); }
    });
    return { list: list, svcSum: svcSum, paidSum: paidSum, svc: svc, paid: paid };
  }
  function finalInfo(b) {
    var d = discountInfo(b);
    var st = serviceTotals(b);
    var disc = d ? d.amount : 0;
    var base = Math.max(0, b.price - disc);
    var grand = base + st.paidSum;
    return { disc: d, svcSum: st.svcSum, paidSum: st.paidSum, base: base, grand: grand,
             benefit: disc + st.svcSum, list: st.list, svcItems: st.svc, paidItems: st.paid };
  }
  function saveDiscounts() { try { localStorage.setItem(LS_DISCOUNT_KEY, JSON.stringify(state.discounts)); } catch (e) { /* 무시 */ } }
  function loadDiscounts() {
    try {
      var raw = localStorage.getItem(LS_DISCOUNT_KEY);
      var o = raw ? JSON.parse(raw) : {};
      state.discounts = (o && typeof o === "object" && !Array.isArray(o)) ? o : {};
    } catch (e) { state.discounts = {}; }
  }
  function saveServices() { try { localStorage.setItem(LS_SERVICE_KEY, JSON.stringify(state.services)); } catch (e) { /* 무시 */ } }
  function loadServices() {
    try {
      var raw = localStorage.getItem(LS_SERVICE_KEY);
      var o = raw ? JSON.parse(raw) : {};
      state.services = (o && typeof o === "object" && !Array.isArray(o)) ? o : {};
    } catch (e) { state.services = {}; }
  }
  function clearCompareExtras(id) {
    if (state.discounts && Object.prototype.hasOwnProperty.call(state.discounts, id)) {
      delete state.discounts[id]; saveDiscounts();
    }
    if (state.services && Object.prototype.hasOwnProperty.call(state.services, id)) {
      delete state.services[id]; saveServices();
    }
  }
  function setCompareDiscountPercent(id, pct) {
    var b = findBike(id);
    if (!b || !(b.price > 0)) return;
    pct = Number(pct) || 0;
    if (pct <= 0) { delete state.discounts[id]; }
    else { state.discounts[id] = { type: "percent", value: clamp(pct, 0, 90) }; }
    saveDiscounts();
    if (state.modal && state.modal.type === "compare") rerenderCompareKeepScroll();
  }
  function setCompareDiscountUnit(id, unit) {
    var b = findBike(id);
    if (!b || !(b.price > 0)) return;
    var cur = state.discounts[id];
    var curType = (cur && cur.type === "amount") ? "amount" : "percent";
    var next = (unit === "amount") ? "amount" : "percent";
    if (cur && next !== curType && Number(cur.value) > 0) {
      var v = Number(cur.value);
      if (next === "amount") v = Math.min(b.price, Math.round(b.price * Math.min(v, 90) / 100));
      else v = Math.round((v / b.price) * 1000) / 10;
      state.discounts[id] = { type: next, value: v };
    } else {
      state.discounts[id] = { type: next, value: (cur && Number(cur.value) > 0) ? Number(cur.value) : 0 };
    }
    saveDiscounts();
    if (state.modal && state.modal.type === "compare") rerenderCompareKeepScroll();
  }
  function setCompareDiscountValue(id, rawValue) {
    var b = findBike(id);
    if (!b || !(b.price > 0)) return;
    var cur = state.discounts[id];
    var type = (cur && cur.type === "amount") ? "amount" : "percent";
    var v = Number(rawValue);
    if (!isFinite(v) || v <= 0) { delete state.discounts[id]; }
    else if (type === "amount") { state.discounts[id] = { type: "amount", value: clamp(Math.round(v), 0, b.price) }; }
    else { state.discounts[id] = { type: "percent", value: clamp(v, 0, 90) }; }
    saveDiscounts();
  }
  function toggleCompareServiceQuick(id, name, price) {
    var b = findBike(id);
    if (!b || !name) return;
    var list = serviceList(b).slice();
    var idx = -1;
    for (var i = 0; i < list.length; i++) if (list[i].name === name) { idx = i; break; }
    if (idx >= 0) list.splice(idx, 1);
    else list.push({ name: name, price: Math.max(0, Number(price) || 0), service: true });
    state.services[id] = list;
    saveServices();
    if (state.modal && state.modal.type === "compare") rerenderCompareKeepScroll();
  }
  function toggleCompareServicePaid(id, idx) {
    var arr = state.services[id];
    var list = Array.isArray(arr) ? arr.slice() : [];
    if (!(idx >= 0 && idx < list.length)) return;
    list[idx] = { name: list[idx].name, price: list[idx].price, service: !list[idx].service };
    state.services[id] = list;
    saveServices();
    if (state.modal && state.modal.type === "compare") rerenderCompareKeepScroll();
  }
  function removeCompareService(id, idx) {
    var arr = state.services[id];
    var list = Array.isArray(arr) ? arr.slice() : [];
    if (!(idx >= 0 && idx < list.length)) return;
    list.splice(idx, 1);
    if (list.length) state.services[id] = list; else delete state.services[id];
    saveServices();
    if (state.modal && state.modal.type === "compare") rerenderCompareKeepScroll();
  }
  function addCompareServiceCustom(id) {
    var b = findBike(id);
    if (!b) return;
    var nameEl = $('[data-svc-new-name="' + id + '"]');
    var priceEl = $('[data-svc-new-price="' + id + '"]');
    var name = nameEl ? String(nameEl.value || "").trim() : "";
    var price = priceEl ? Number(String(priceEl.value || "").replace(/[^\d.]/g, "")) : 0;
    if (!name) { toast("추가할 용품 이름을 입력해 주세요"); if (nameEl) nameEl.focus(); return; }
    if (!isFinite(price) || price < 0) price = 0;
    var list = serviceList(b).slice();
    list.push({ name: name, price: Math.round(price), service: true });
    state.services[id] = list;
    saveServices();
    rerenderCompareKeepScroll();
  }

  /* ───────────────────────── 비교 모달 ───────────────────────── */
  function compareRows(list, mode) {
    var rows = [];
    var anyOfficial = (list || []).some(hasOfficialFit);
    rows.push({
      label: "판매가",
      render: function (b) { return comparePriceHTML(b); }
    });
    /* 사장님 모드: 모델별 할인 설정 (빠른 % + 직접 금액/% 입력) — 손님 모드에서는 판매가 칸에 최종가만 */
    if (mode === "owner") {
      rows.push({ label: "할인 설정", render: function (b) { return compareDiscountHTML(b); } });
    }
    /* 추가 용품 / 서비스 — 사장님: 선택·편집, 손님: 증정·유료 추가 요약만 */
    rows.push({ label: "추가 용품 · 서비스", render: function (b) { return compareServiceHTML(b, mode); } });
    rows.push({ label: "총 혜택", render: function (b) { return compareBenefitHTML(b); } });
    rows.push({ label: "프레임", render: function (b) { return '<b>' + esc(b.frameSize && b.frameSize !== "-" ? b.frameSize : "—") + '</b>'; } });
    /* 권장 키·적합도는 '공식' 자료가 있는 모델만 — 하나도 없으면 줄 자체를 그리지 않는다 */
    if (anyOfficial) {
      rows.push({
        label: "권장 키",
        render: function (b) {
          return hasOfficialFit(b)
            ? '<b>' + b.fitMin + '–' + b.fitMax + 'cm</b> ' + basisBadgeHTML("공식")
            : '<span class="muted">—</span>';
        }
      });
      if (mode === "owner") {
        rows.push({
          label: "적합도",
          render: function (b) {
            if (!hasOfficialFit(b)) return '<span class="muted">—</span>';
            var s = scoreBike(b, state.height);
            return '<b>' + s.score + '점</b> · ' + esc(s.label) + '<small>' + esc(s.detail) + '</small>';
          }
        });
      }
    }
    rows.push({
      label: "재고",
      render: function (b) {
        if (mode === "owner") {
          if (b.status === "stock") return '<div class="cmp-locs">' + locPillsText(b) + '</div>';
          return orderBadgeHTML(b, "owner", "badge-inline") + '<small>' + esc(b.importer) + ' · 주문 ' + esc(b.leadTime || "2~3일") + '</small>';
        }
        return b.status === "stock"
          ? '<span class="badge badge-stock badge-inline">매장 보유</span>'
          : '<span class="badge badge-order badge-inline">주문 가능 · ' + esc(b.leadTime || "2~3일") + '</span>';
      }
    });
    rows.push({ label: "무게", render: function (b) { return esc(b.specs.weight || "-"); } });
    rows.push({ label: "소재", render: function (b) { return esc(b.specs.material || "-"); } });
    rows.push({ label: "변속", render: function (b) { return esc(b.specs.drivetrain || "-"); } });
    rows.push({ label: "브레이크", render: function (b) { return esc(b.specs.brake || "-"); } });
    rows.push({ label: "휠", render: function (b) { return esc(b.specs.wheel || "-"); } });
    rows.push({
      label: "특징",
      render: function (b) {
        return b.highlights.length
          ? '<div class="cmp-tags">' + b.highlights.map(function (h) { return '<span>' + esc(h) + '</span>'; }).join("") + '</div>'
          : '<span class="muted">-</span>';
      }
    });
    if (mode === "owner") {
      rows.push({
        label: "상담 메모",
        render: function (b) { return b.memo ? '<p class="cmp-memo">' + esc(b.memo) + '</p>' : '<span class="muted">메모 없음</span>'; }
      });
    }
    return rows;
  }

  function comparePriceHTML(b) {
    if (!(b.price > 0)) return '<div class="cmp-price"><b>전화문의</b></div><small class="cmp-inst">가격 미표기 모델</small>';
    var fi = finalInfo(b);
    var m = state.installment || 6;
    var html = '';
    if (fi.disc) {
      html += '<div class="cmp-price"><b>' + fmtWon(fi.base) + '</b>' +
        '<span class="list-price">' + fmtWon(b.price) + '</span>' +
        '<span class="off-chip">' + esc(fi.disc.label) + '</span></div>';
    } else {
      html += '<div class="cmp-price"><b>' + esc(priceText(b)) + '</b></div>';
    }
    if (fi.paidSum > 0) {
      html += '<div class="cmp-grand">총 합계 <b>' + fmtWon(fi.grand) + '</b> <small>유료 용품 +' + fmtWon(fi.paidSum) + '</small></div>';
    }
    var monthlyBase = (isPriceRange(b) && !fi.disc) ? quotePrice(b) : fi.grand;
    html += '<small class="cmp-inst">월 ' + fmtWon(instMonthly(monthlyBase, m)) + (isPriceRange(b) ? '~ ' : ' ') + '· ' + m + '개월 무이자</small>';
    return html;
  }

  function compareDiscountHTML(b) {
    if (!(b.price > 0)) return '<span class="muted">가격 미표기</span>';
    var d = state.discounts[b.id];
    var type = (d && d.type === "amount") ? "amount" : "percent";
    var val = (d && Number(d.value) > 0) ? d.value : "";
    var active = hasActiveDiscount(b);
    var quick = DISCOUNT_QUICK.map(function (pc) {
      var on = pc === 0 ? !active : (active && type === "percent" && Number(val) === pc);
      return '<button type="button" class="cmp-mini' + (on ? ' is-on' : '') + '" data-action="cmp-disc-quick" data-id="' + esc(b.id) + '" data-pct="' + pc + '" aria-pressed="' + (on ? 'true' : 'false') + '">' + (pc === 0 ? '0' : pc + '%') + '</button>';
    }).join('');
    return '<div class="cmp-disc" data-disc="' + esc(b.id) + '">' +
      '<div class="cmp-disc-quick" role="group" aria-label="빠른 할인율">' + quick + '</div>' +
      '<div class="cmp-disc-direct">' +
        '<input type="text" inputmode="decimal" class="cmp-input cmp-disc-input" data-disc-input="' + esc(b.id) + '" value="' + esc(val) + '" placeholder="직접" aria-label="할인 직접 입력" autocomplete="off">' +
        '<button type="button" class="cmp-mini' + (type === "percent" ? ' is-on' : '') + '" data-action="cmp-disc-unit" data-id="' + esc(b.id) + '" data-unit="percent" aria-pressed="' + (type === "percent" ? 'true' : 'false') + '">%</button>' +
        '<button type="button" class="cmp-mini' + (type === "amount" ? ' is-on' : '') + '" data-action="cmp-disc-unit" data-id="' + esc(b.id) + '" data-unit="amount" aria-pressed="' + (type === "amount" ? 'true' : 'false') + '">원</button>' +
      '</div>' +
      '<p class="cmp-hint">' + (type === "percent" ? '직접 입력 = 할인율 %' : '직접 입력 = 할인 금액 원') + '</p>' +
    '</div>';
  }

  function compareServiceHTML(b, mode) {
    var list = serviceList(b);
    var st = serviceTotals(b);
    if (mode !== "owner") {
      if (!list.length) return '<span class="muted">—</span>';
      var gift = [];
      if (st.svc.length) {
        gift.push('<div class="svc-gift">🎁 서비스 증정: <b>' + esc(st.svc.map(function (it) { return it.name + '(' + fmtWon(it.price) + ')'; }).join(' · ')) + '</b></div>');
        gift.push('<div class="svc-gift-sum">총 ' + fmtWon(st.svcSum) + ' 상당 무료</div>');
      }
      if (st.paid.length) {
        gift.push('<div class="svc-paid">유료 추가: <b>' + esc(st.paid.map(function (it) { return it.name + ' +' + fmtWon(it.price); }).join(' · ')) + '</b></div>');
      }
      return gift.join('');
    }
    var quick = SERVICE_QUICK.map(function (q) {
      var on = list.some(function (it) { return it.name === q.name; });
      return '<button type="button" class="cmp-mini cmp-svc-chip' + (on ? ' is-on' : '') + '" data-action="cmp-svc-quick" data-id="' + esc(b.id) + '" data-name="' + esc(q.name) + '" data-price="' + q.price + '" aria-pressed="' + (on ? 'true' : 'false') + '">' + esc(q.name) + '</button>';
    }).join('');
    var items = list.map(function (it, i) {
      return '<div class="cmp-svc-item' + (it.service ? ' is-service' : ' is-paid') + '">' +
        '<input type="text" class="cmp-input cmp-svc-name" data-svc-name="' + esc(b.id) + '" data-idx="' + i + '" value="' + esc(it.name) + '" aria-label="품목명">' +
        '<input type="text" inputmode="numeric" class="cmp-input cmp-svc-price" data-svc-price="' + esc(b.id) + '" data-idx="' + i + '" value="' + esc(it.price) + '" aria-label="단가(원)">' +
        '<button type="button" class="cmp-mini cmp-svc-toggle' + (it.service ? ' is-svc' : ' is-paid') + '" data-action="cmp-svc-toggle" data-id="' + esc(b.id) + '" data-idx="' + i + '" title="서비스(0원) ↔ 유료 추가">' + (it.service ? '서비스' : '유료') + '</button>' +
        '<button type="button" class="cmp-mini cmp-svc-del" data-action="cmp-svc-remove" data-id="' + esc(b.id) + '" data-idx="' + i + '" aria-label="용품 빼기">×</button>' +
        '<span class="cmp-svc-view">' + (it.service
          ? '<s>' + fmtWon(it.price) + '</s> → <b>0원</b> <small>(서비스)</small>'
          : '<b>+' + fmtWon(it.price) + '</b> <small>(유료 추가)</small>') + '</span>' +
      '</div>';
    }).join('');
    var addRow = '<div class="cmp-svc-add">' +
      '<input type="text" class="cmp-input" data-svc-new-name="' + esc(b.id) + '" placeholder="직접 품목명" aria-label="새 용품 품목명">' +
      '<input type="text" inputmode="numeric" class="cmp-input cmp-svc-newprice" data-svc-new-price="' + esc(b.id) + '" placeholder="단가(원)" aria-label="새 용품 단가">' +
      '<button type="button" class="cmp-mini cmp-svc-addbtn" data-action="cmp-svc-add" data-id="' + esc(b.id) + '">+ 추가</button>' +
    '</div>';
    var summary = st.svc.length ? '<div class="svc-gift-sum">총 ' + fmtWon(st.svcSum) + ' 상당 서비스 증정</div>' : '';
    return '<div class="cmp-svc" data-svc="' + esc(b.id) + '">' +
      '<div class="cmp-svc-quick" role="group" aria-label="빠른 용품">' + quick + '</div>' +
      (items ? '<div class="cmp-svc-list">' + items + '</div>' : '') +
      addRow + summary +
    '</div>';
  }

  function compareBenefitHTML(b) {
    var fi = finalInfo(b);
    if (!(fi.benefit > 0)) return '<span class="muted">—</span>';
    var parts = [];
    if (fi.disc) parts.push('할인 ' + fmtWon(fi.disc.amount));
    if (fi.svcSum > 0) parts.push('서비스 ' + fmtWon(fi.svcSum));
    return '<div class="cmp-benefit"><b>총 혜택 ' + fmtWon(fi.benefit) + '</b><small>' + esc(parts.join(' + ')) + '</small></div>';
  }

  function renderCompareModal() {
    var list = state.compare.map(findBike).filter(Boolean);
    if (list.length < 2) { closeModal(); return; }
    var mode = state.mode;
    var rows = compareRows(list, mode);
    var modal = $("#modal");
    modal.className = "modal modal-compare";
    modal.innerHTML = '' +
      modalHead("COMPARE · " + list.length + "/" + CFG.compareLimit + " · 손님 " + state.height + "cm", "나란히 비교") +
      '<div class="modal-scroll">' +
        '<div class="cmp-tools">' +
          '<div class="cmp-tools-left"><div class="inst-seg inst-seg-sm" role="group" aria-label="할부 개월">' +
            INST_OPTIONS.map(function (o) {
              return '<button type="button" class="' + (o === state.installment ? 'is-on' : '') + '" data-action="inst-set" data-months="' + o + '" aria-pressed="' + (o === state.installment) + '">' + o + '개월</button>';
            }).join("") +
          '</div><span class="inst-note-inline">무이자 기준 · 카드사별 조건 상이</span></div>' +
          '<button type="button" class="btn-qr" data-action="open-qr">' + ICON_QR + ' 손님 폰 QR</button>' +
        '</div>' +
        '<div class="cmp-scroll"><div class="cmp-grid" style="--cols:' + list.length + '">' +
        '<div class="cmp-corner"><b>' + state.height + 'cm</b><small>손님 키 기준</small></div>' +
        list.map(function (b, i) {
          var yrNum = yearNumShown(b);
          return '<div class="cmp-bike" data-id="' + esc(b.id) + '">' +
            '<button type="button" class="cmp-photo tone-' + genreMeta(b.genre).tone + '" data-action="lightbox" data-id="' + esc(b.id) + '" aria-label="' + esc(b.brand + " " + b.model) + ' 사진 확대">' +
              '<span class="cmp-rank">' + (i + 1) + '</span>' +
              statusBadgeHTML(b, mode) +
              photoInner(b) +
            '</button>' +
            '<div class="cmp-title"><span class="brand">' + esc(b.brand) + '</span><h3 class="model">' + esc(b.model) + '</h3>' +
              '<span class="cmp-year">' + esc(b.genre) + (yrNum ? ' · ' + esc(yrNum) : '') + '</span></div>' +
            '<button type="button" class="cmp-remove" data-action="compare-remove" data-id="' + esc(b.id) + '">제외</button>' +
          '</div>';
        }).join("") +
        rows.map(function (r) {
          return '<div class="cmp-label">' + r.label + '</div>' +
            list.map(function (b) { return '<div class="cmp-cell">' + r.render(b) + '</div>'; }).join("");
        }).join("") +
      '</div></div></div>' +
      '<div class="modal-foot">' +
        '<span class="foot-note">담은 순서 · 최대 ' + CFG.compareLimit + '대 · ' + (mode === "owner" ? '사장님 모드' : '손님 모드') + '</span>' +
        '<button type="button" class="btn-primary" data-action="close-modal">닫기</button>' +
      '</div>';
  }

  function rerenderCompareKeepScroll() {
    var sc = $("#modal .modal-scroll"); var top = sc ? sc.scrollTop : 0;
    renderCompareModal();
    var sc2 = $("#modal .modal-scroll"); if (sc2) sc2.scrollTop = top;
  }
  /* ───────────────────────── 손님 폰 QR 모달 ───────────────────────── */
  function compactWon(n) {
    n = Number(n) || 0;
    return (n % 10000 === 0) ? (n / 10000) + "만원" : fmtNum(n) + "원";
  }
  function compareSummaryText(list) {
    var head = "유명바이크 " + state.height + "cm 비교";
    if (state.budget !== "all") head += " · " + budgetLabel(state.budget);
    if (state.genre !== "all") head += " · " + state.genre;
    var lines = [head];
    list.forEach(function (b, i) {
      var tail = (b.status === "order" ? ("주문" + (b.leadTime || "2~3일")) : "매장");
      if (!(b.price > 0)) { lines.push((i + 1) + ". " + b.brand + " " + b.model + " 전화문의 " + tail); return; }
      var fi = finalInfo(b);
      var pTxt = (isPriceRange(b) && !fi.disc) ? (compactWon(b.priceMin) + "~" + compactWon(b.priceMax)) : compactWon(fi.grand);
      var line = (i + 1) + ". " + b.brand + " " + b.model + " " + pTxt;
      if (fi.disc) line += " (정가 " + compactWon(b.price) + (fi.disc.type === "percent" ? " · 할인 " + fi.disc.value + "%" : " · 할인금액") + " -" + compactWon(fi.disc.amount) + ")";
      if (fi.paidSum > 0) line += " (유료 추가 +" + compactWon(fi.paidSum) + " 포함)";
      lines.push(line + " " + tail);
      if (fi.svcItems.length) lines.push("   서비스: " + fi.svcItems.map(function (it) { return it.name + "(" + fmtNum(it.price) + "원)"; }).join("·") + " / 총 " + fmtNum(fi.svcSum) + "원 상당 무료");
      if (fi.paidItems.length) lines.push("   유료 추가: " + fi.paidItems.map(function (it) { return it.name + "(+" + fmtNum(it.price) + "원)"; }).join("·"));
      if (fi.benefit > 0) lines.push("   총 혜택 " + fmtNum(fi.benefit) + "원" + (fi.disc && fi.svcSum ? " (할인 " + fmtNum(fi.disc.amount) + " + 서비스 " + fmtNum(fi.svcSum) + ")" : ""));
    });
    return lines.join("\n");
  }
  function renderQrModal() {
    var list = state.compare.map(findBike).filter(Boolean);
    var modal = $("#modal");
    modal.className = "modal modal-narrow modal-qr";
    var text = compareSummaryText(list);
    var svg = "", err = "";
    try {
      if (!window.YMBikeQR) throw new Error("QR 생성기를 불러오지 못했습니다");
      svg = window.YMBikeQR.toSvg(text, { px: 300, margin: 4 });
    } catch (e) { err = (e && e.message) || "QR 생성 실패"; }
    modal.innerHTML = '' +
      modalHead("QR · 손님 폰으로 보내기", "손님 폰으로 비교 보내기") +
      '<div class="modal-scroll"><div class="qr-wrap">' +
        '<div class="qr-box" id="qrBox">' + (svg || '<p class="qr-err">' + esc(err) + '</p>') + '</div>' +
        '<div class="qr-info">' +
          '<p class="qr-lead">손님 폰 기본 카메라로 스캔하면 <b>아래 비교 요약</b>이 그대로 열립니다. 외부 서버 없이 <b>이 화면 안에서만</b> 만든 QR입니다.</p>' +
          '<pre class="qr-text" id="qrText">' + esc(text) + '</pre>' +
          '<p class="qr-meta">모델 ' + list.length + '대 · 손님 ' + state.height + 'cm · ' + esc(budgetLabel(state.budget)) + (state.genre !== "all" ? ' · ' + esc(state.genre) : '') + '</p>' +
        '</div>' +
      '</div></div>' +
      '<div class="modal-foot"><span class="foot-note">스캔이 안 되면 화면 밝기를 높여 주세요</span>' +
        '<span class="foot-actions"><button type="button" class="btn-ghost" data-action="open-compare-modal">비교로 돌아가기</button><button type="button" class="btn-primary" data-action="close-modal">닫기</button></span></div>';
  }

  /* ───────────────────────── 상담 메모 모달 ───────────────────────── */
  function memoById(id) {
    for (var i = 0; i < state.memos.length; i++) if (state.memos[i].id === id) return state.memos[i];
    return null;
  }
  function fmtStamp(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) d = new Date();
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }
  function revisitLabel(dateStr) {
    if (!dateStr) return "";
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr);
    if (!m) return dateStr;
    var d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    var wd = ["일", "월", "화", "수", "목", "금", "토"][d.getDay()] || "";
    return dateStr + (wd ? " (" + wd + ")" : "");
  }
  function memoCondChips(m) {
    return ['키 ' + m.height + 'cm', budgetLabel(m.budget), (m.genre === "all" ? "전체 장르" : m.genre)];
  }
  function snapshotMemo() {
    var compareIds = state.compare.slice();
    var names = compareIds.map(function (id) { var b = findBike(id); return b ? (b.brand + " " + b.model) : null; }).filter(Boolean);
    return { height: state.height, budget: state.budget, genre: state.genre, stock: state.stock, compare: compareIds, compareNames: names };
  }
  function renderMemosModal() {
    var modal = $("#modal");
    modal.className = "modal modal-memos";
    var cond = snapshotMemo();
    var list = state.memos.slice().sort(function (a, b) { return String(b.createdAt || "").localeCompare(String(a.createdAt || "")); });
    var html = modalHead("MEMO · 상담 메모 " + state.memos.length + "건", "상담 메모 · 예약");
    html += '<div class="modal-scroll">';
    html += '<section class="memo-form" aria-label="현재 상담 조건 저장">' +
      '<span class="box-label">현재 상담 조건 저장</span>' +
      '<div class="memo-cond">' + memoCondChips(cond).map(function (t) { return '<span>' + esc(t) + '</span>'; }).join("") +
        '<span class="is-accent">관심 모델 ' + cond.compare.length + '대</span></div>' +
      '<p class="memo-models-line">' + (cond.compareNames.length ? esc(cond.compareNames.join(" · ")) : "비교함에 담긴 관심 모델이 없습니다") + '</p>' +
      '<div class="memo-fields">' +
        '<label class="memo-field memo-field-text"><span>상담 메모</span><textarea id="memoText" rows="2" maxlength="300" placeholder="예: 로드 입문 상담 · 12/30 재방문 예정"></textarea></label>' +
        '<label class="memo-field memo-field-date"><span>재방문일</span><input type="date" id="memoDate" /></label>' +
      '</div>' +
      '<p class="memo-privacy">개인정보는 최소만 — 손님 이름·연락처는 적지 말고 상담 메모만 남겨 주세요. 이 기기에만 저장됩니다.</p>' +
      '<div class="memo-form-foot"><button type="button" class="btn-primary" data-action="memo-save">현재 조건으로 저장</button></div>' +
    '</section>';
    html += '<div class="memo-list">';
    if (!list.length) {
      html += '<div class="memo-empty"><b>저장된 상담 메모가 없습니다</b><span>위에서 현재 조건과 재방문일을 적어 저장해 보세요.</span></div>';
    } else {
      html += list.map(function (m) {
        var editing = state.memoEditId === m.id;
        var confirming = state.memoDeleteId === m.id;
        var itemCond = memoCondChips(m);
        var names = (m.compareNames && m.compareNames.length) ? m.compareNames : (m.compare || []).map(function (id) { var b = findBike(id); return b ? (b.brand + " " + b.model) : null; }).filter(Boolean);
        if (editing) {
          return '<article class="memo-item is-editing" data-memo-id="' + esc(m.id) + '">' +
            '<div class="memo-item-top"><span class="memo-revisit">' + esc(m.revisit ? "재방문 " + revisitLabel(m.revisit) : "재방문 미정") + '</span><time class="memo-saved">' + esc(fmtStamp(m.createdAt)) + ' 저장</time></div>' +
            '<div class="memo-cond">' + itemCond.map(function (t) { return '<span>' + esc(t) + '</span>'; }).join("") + '</div>' +
            (names.length ? '<p class="memo-item-models">' + esc(names.join(" · ")) + '</p>' : '') +
            '<div class="memo-fields">' +
              '<label class="memo-field memo-field-text"><span>상담 메모</span><textarea id="memoEditText" rows="2" maxlength="300">' + esc(m.text || "") + '</textarea></label>' +
              '<label class="memo-field memo-field-date"><span>재방문일</span><input type="date" id="memoEditDate" value="' + esc(m.revisit || "") + '" /></label>' +
            '</div>' +
            '<div class="memo-item-actions"><button type="button" class="btn-memo-load" data-action="memo-edit-save" data-id="' + esc(m.id) + '">수정 저장</button><button type="button" class="btn-memo-edit" data-action="memo-edit-cancel">취소</button></div>' +
          '</article>';
        }
        return '<article class="memo-item" data-memo-id="' + esc(m.id) + '">' +
          '<div class="memo-item-top"><span class="memo-revisit' + (m.revisit ? "" : " is-none") + '">' + esc(m.revisit ? "재방문 " + revisitLabel(m.revisit) : "재방문 미정") + '</span><time class="memo-saved">' + esc(fmtStamp(m.createdAt)) + ' 저장</time></div>' +
          '<div class="memo-cond">' + itemCond.map(function (t) { return '<span>' + esc(t) + '</span>'; }).join("") + '</div>' +
          (names.length ? '<p class="memo-item-models">관심 모델 · ' + esc(names.join(" · ")) + '</p>' : '<p class="memo-item-models is-none">관심 모델 없음</p>') +
          (m.text ? '<p class="memo-item-text">' + esc(m.text) + '</p>' : '') +
          (confirming
            ? '<div class="memo-confirm"><span>이 상담 메모를 삭제할까요?</span><button type="button" class="btn-memo-danger" data-action="memo-delete-confirm" data-id="' + esc(m.id) + '">삭제</button><button type="button" class="btn-memo-edit" data-action="memo-delete-cancel">취소</button></div>'
            : '<div class="memo-item-actions"><button type="button" class="btn-memo-load" data-action="memo-load" data-id="' + esc(m.id) + '">불러오기</button><button type="button" class="btn-memo-edit" data-action="memo-edit" data-id="' + esc(m.id) + '">수정</button><button type="button" class="btn-memo-del" data-action="memo-delete" data-id="' + esc(m.id) + '">삭제</button></div>') +
        '</article>';
      }).join("");
    }
    html += '</div></div>';
    html += '<div class="modal-foot"><span class="foot-note">상담 메모 ' + state.memos.length + '건 · 이 기기(localStorage)에만 저장</span><button type="button" class="btn-primary" data-action="close-modal">닫기</button></div>';
    modal.innerHTML = html;
  }
  function saveMemoFromForm() {
    var txtEl = $("#memoText"), dateEl = $("#memoDate");
    var text = txtEl ? txtEl.value.trim() : "";
    var revisit = dateEl ? dateEl.value : "";
    if (!text && !revisit) {
      toast("상담 메모나 재방문일을 입력해 주세요");
      if (txtEl) txtEl.focus();
      return;
    }
    var snap = snapshotMemo();
    var m = {
      id: "m" + Date.now() + Math.floor(Math.random() * 1000),
      createdAt: new Date().toISOString(),
      text: text, revisit: revisit,
      height: snap.height, budget: snap.budget, genre: snap.genre, stock: snap.stock,
      compare: snap.compare, compareNames: snap.compareNames
    };
    state.memos.push(m);
    saveMemos();
    updateMemoUI();
    renderMemosModal();
    toast("상담 메모를 저장했습니다 · " + state.memos.length + "건");
  }
  function loadMemoIntoConsult(id) {
    var m = memoById(id);
    if (!m) return;
    if (typeof m.height === "number" && m.height >= CFG.heightMin && m.height <= CFG.heightMax) state.height = Math.round(m.height);
    if (CFG.budgets.some(function (b) { return b.id === m.budget; })) state.budget = m.budget;
    if (m.genre === "all" || CFG.genres.indexOf(m.genre) >= 0) state.genre = m.genre;
    if (CFG.stockScopes.some(function (s) { return s.id === m.stock; })) state.stock = m.stock;
    state.compare = (m.compare || []).filter(function (cid) { return !!findBike(cid); }).slice(0, CFG.compareLimit);
    state.expandedCols = { stock: false, order: false };
    saveSettings();
    closeModal();
    renderAll();
    toast("상담 메모를 불러왔습니다 · 키 " + state.height + "cm · " + budgetLabel(state.budget) + " · " + (state.genre === "all" ? "전체 장르" : state.genre));
  }
  function saveMemoEdit(id) {
    var m = memoById(id);
    if (!m) return;
    var t = $("#memoEditText"), d = $("#memoEditDate");
    m.text = t ? t.value.trim() : m.text;
    m.revisit = d ? d.value : m.revisit;
    m.updatedAt = new Date().toISOString();
    state.memoEditId = null;
    saveMemos();
    renderMemosModal();
    toast("상담 메모를 수정했습니다");
  }
  function deleteMemo(id) {
    state.memos = state.memos.filter(function (m) { return m.id !== id; });
    state.memoDeleteId = null;
    saveMemos();
    updateMemoUI();
    renderMemosModal();
    toast("상담 메모를 삭제했습니다");
  }

  /* ───────────────────────── 수입사 8곳 모달 ───────────────────────── */
  function renderImportersModal() {
    var modal = $("#modal");
    modal.className = "modal modal-narrow";
    modal.innerHTML = '' +
      modalHead("ORDER · 수입사 " + IMPORTERS.length + "곳", "주문 가능 수입사 " + IMPORTERS.length + "곳") +
      '<div class="modal-scroll">' +
        '<p class="imp-lead">★ YMBike OPS v122 <b>자전거 수입사(완성차)</b> 즐겨찾기 기준입니다. 이 ' + IMPORTERS.length + '곳의 모델만 <b>수입사 주문</b>으로 추천·주문됩니다. 목록에 없는 수입사의 주문 행은 추천에서 제외됩니다.</p>' +
        '<div class="imp-list">' +
          IMPORTERS.map(function (imp, i) {
            var cnt = state.catalogByImporter[imp.name] || 0;
            return '<div class="imp-item"><span class="imp-idx">' + pad2(i + 1) + '</span>' +
              '<div class="imp-text"><span class="imp-name">' + esc(imp.name) + '</span><span class="imp-brands">' + esc((imp.brands || []).join(" · ")) + '</span></div>' +
              (cnt ? '<span class="imp-count">' + cnt + '모델</span>' : '') +
              '<span class="badge badge-order">주문 가능</span></div>';
          }).join("") +
        '</div>' +
        ((CATALOG.rows || []).length ? '<p class="imp-note">수입사 8곳 공개 홈페이지에서 모은 실제 카탈로그 ' + state.catalogCount + '개 모델(완성차 ' + CATALOG.complete + ' · 프레임셋 ' + CATALOG.frames + ')이 연결되어 있습니다. 프레임셋은 장르 칩 <b>프레임</b>에서 따로 봅니다.</p>' : '') +
      '</div>' +
      '<div class="modal-foot"><span class="foot-note">config.js의 BIKE_IMPORTERS와 같은 목록</span><button type="button" class="btn-primary" data-action="close-modal">닫기</button></div>';
  }

  /* ───────────────────────── 연동 설정 모달 ───────────────────────── */
  function renderSettingsModal() {
    var modal = $("#modal");
    var url = CFG.sheetApiUrl || "";
    var ss = stockSummary();
    var live = state.stockLive || {};
    var stockRows = state.bikes.filter(function (b) { return b.status === "stock" && b.totalStock > 0; }).length;
    var orderN = state.bikes.filter(function (b) { return b.status === "order" && b.orderAllowed; }).length;
    var blockedN = state.bikes.filter(function (b) { return b.status === "order" && !b.orderAllowed; }).length;
    var statusTxt = state.sheetState === "ready" ? "실시간 동기화됨 (라이브 /exec)"
      : (state.sheetState === "loading" ? "실시간 확인 중… (내장 스냅샷 표시 중)"
      : (state.sheetState === "error" ? "라이브 실패 — 내장 스냅샷 유지" : "내장 스냅샷"));
    var dataTxt = "매장 실재고 " + ss.count + "모델·" + ss.units + "대 (재고관리표 ver2 · 색상 합친 카드 " + stockRows + "장)";
    var liveTxt = state.sheetState === "ready"
      ? ("시트와 일치 · " + live.rows + "행 " + live.units + "대 · 1층 " + live.byPlace["1층"] + " · 복층 " + live.byPlace["복층"] + " · 2층조립 " + live.byPlace["2층"] + " · 4층박스 " + live.byPlace["4층"])
      : (state.sheetState === "error" ? ("실패: " + (live.error || "응답 없음") + " — 내장 스냅샷 유지") : "내장 스냅샷(data.js) 먼저 표시 → 백그라운드에서 라이브 재고 확인");
    var schema = ["카테고리→장르", "제조사→브랜드", "모델명", "연식→MY", "사이즈", "색상", "1층·복층·2층조립·4층박스", "권장소비자가격→판매가", "옵션1 프레임", "옵션2 변속", "옵션3 브레이크", "옵션4 무게", "옵션5 권장키(명시된 범위만 공식)"];

    modal.className = "modal modal-narrow";
    modal.innerHTML = '' +
      modalHead("CONNECTION · 연동 설정", "매장 재고 연동 상태") +
      '<div class="modal-scroll">' +
        '<p class="set-lead">업무일지 시트의 <b>재고관리표 ver2</b>를 판매상담 v1의 <b>읽기 전용(토큰 없는) Apps Script /exec</b>에서 읽어 옵니다. 시트는 한 칸도 수정하지 않습니다. 앱을 열면 내장 스냅샷이 먼저 뜨고, 백그라운드에서 라이브를 다시 읽어 최신 수량으로 자동 교체합니다(실패 시 스냅샷 유지).</p>' +
        '<div class="set-card">' +
          '<div class="set-row"><span>현재 상태</span><b>' + esc(statusTxt) + '</b></div>' +
          '<div class="set-row"><span>매장 재고</span><b>' + esc(dataTxt) + '</b></div>' +
          '<div class="set-row"><span>기준 시각</span><b>' + esc(state.stockUpdated || "-") + '</b></div>' +
          '<div class="set-row"><span>라이브 결과</span><b>' + esc(liveTxt) + '</b></div>' +
          '<div class="set-row"><span>sheetApiUrl</span><b>' + (url ? esc(url) : "비어 있음 · config.js에서 입력") + '</b></div>' +
          '<div class="set-row"><span>요청</span><b>GET · action=summary → action=search(inch별 150 · q별 30) · 타임아웃 ' + fmtNum(CFG.stockTimeoutMs || 15000) + 'ms</b></div>' +
          '<div class="set-row"><span>수입사 카탈로그</span><b>' + (state.catalogCount || 0) + '대 (주문 ' + orderN + ') · ' + IMPORTERS.length + '곳 기준' + (blockedN ? ' · 허용 외 order 행 ' + blockedN + '개 제외됨' : '') + '</b></div>' +
        '</div>' +
        '<p class="set-sub">시트에서 읽는 열</p>' +
        '<div class="schema-chips">' + schema.map(function (s) { return '<span>' + esc(s) + '</span>'; }).join("") + '</div>' +
        '<div class="set-tip">재고 0대 행은 매장 보유에서 빠집니다. 2층조립의 ‘1걸’·‘1(연식보기)’ 같은 글자 섞인 칸은 첫 숫자를 수량으로 읽습니다(시트 총재고 열과 539행 전수 일치 확인).</div>' +
      '</div>' +
      '<div class="modal-foot"><span class="foot-note">메뉴는 추후 계속 추가됩니다</span><button type="button" class="btn-primary" data-action="close-modal">닫기</button></div>';
  }

  /* ───────────────────────── 사진 확대 갤러리 (라이트박스) ───────────────────────── */
  function lightboxSlides(b) {
    var urls = [];
    var main = photoFor(b);
    if (main) urls.push(main);
    (b.gallery || []).forEach(function (u) { if (u && urls.indexOf(u) < 0) urls.push(u); });
    if (urls.length) {
      return urls.map(function (u, i) { return { src: u, label: i === 0 ? "대표 사진" : ("사진 " + (i + 1)) }; });
    }
    return [
      { src: null, label: "측면", cut: 1 },
      { src: null, label: "반대편", cut: 2 },
      { src: null, label: "구동계", cut: 3 }
    ];
  }
  function openLightbox(id, index) {
    var b = findBike(id);
    if (!b) return;
    var slides = lightboxSlides(b);
    var idx = Number(index) || 0;
    if (idx < 0) idx = 0;
    if (idx >= slides.length) idx = slides.length - 1;
    state.lightbox = { id: id, index: idx, zoom: 1 };
    state.lightboxOpener = document.activeElement;
    renderLightbox();
    var lb = $("#lightbox");
    lb.hidden = false;
    document.body.classList.add("lightbox-open");
    var closeBtn = $(".lb-close", lb);
    if (closeBtn) closeBtn.focus({ preventScroll: true });
  }
  function closeLightbox() {
    if (!state.lightbox) return;
    state.lightbox = null;
    var lb = $("#lightbox");
    if (lb) { lb.hidden = true; lb.innerHTML = ""; }
    document.body.classList.remove("lightbox-open");
    var op = state.lightboxOpener;
    state.lightboxOpener = null;
    if (op && typeof op.focus === "function" && document.contains(op)) op.focus({ preventScroll: true });
  }
  function updateLightboxZoom() {
    if (!state.lightbox) return;
    var lb = $("#lightbox");
    var frame = $(".lb-frame", lb);
    if (frame) frame.style.setProperty("--zoom", String(state.lightbox.zoom));
    var val = $("#lbZoomVal", lb);
    if (val) val.textContent = Math.round(state.lightbox.zoom * 100) + "%";
    var media = $(".lb-media", lb);
    if (media) media.dataset.zoom = String(state.lightbox.zoom);
  }
  function setLightboxZoom(z) {
    if (!state.lightbox) return;
    state.lightbox.zoom = z;
    updateLightboxZoom();
  }
  function stepLightboxZoom(dir) {
    if (!state.lightbox) return;
    var cur = state.lightbox.zoom;
    var idx = 0;
    for (var i = 0; i < LB_ZOOMS.length; i++) if (LB_ZOOMS[i] <= cur + 0.001) idx = i;
    var next = clamp(idx + dir, 0, LB_ZOOMS.length - 1);
    setLightboxZoom(LB_ZOOMS[next]);
  }
  function lbNav(dir) {
    if (!state.lightbox) return;
    var b = findBike(state.lightbox.id);
    if (!b) return;
    var total = lightboxSlides(b).length;
    if (total < 2) return;
    state.lightbox.index = (state.lightbox.index + dir + total) % total;
    state.lightbox.zoom = 1;
    renderLightbox();
  }
  function lbGo(index) {
    if (!state.lightbox) return;
    var b = findBike(state.lightbox.id);
    if (!b) return;
    var total = lightboxSlides(b).length;
    index = Number(index);
    if (!(index >= 0 && index < total)) return;
    state.lightbox.index = index;
    state.lightbox.zoom = 1;
    renderLightbox();
  }
  function bindLightboxGestures() {
    var frame = $("#lightbox .lb-frame");
    if (!frame) return;
    var startX = null, startY = null;
    frame.addEventListener("pointerdown", function (e) {
      startX = e.clientX; startY = e.clientY;
    });
    frame.addEventListener("pointerup", function (e) {
      if (startX == null) return;
      var dx = e.clientX - startX, dy = e.clientY - startY;
      startX = null; startY = null;
      if (Math.abs(dx) >= 45 && Math.abs(dx) > Math.abs(dy)) lbNav(dx < 0 ? 1 : -1);
    });
    frame.addEventListener("pointercancel", function () { startX = null; });
    frame.addEventListener("dblclick", function (e) {
      e.preventDefault();
      if (!state.lightbox) return;
      setLightboxZoom(state.lightbox.zoom > 1 ? 1 : 2);
    });
    frame.addEventListener("wheel", function (e) {
      if (!e.ctrlKey) return;
      e.preventDefault();
      stepLightboxZoom(e.deltaY < 0 ? 1 : -1);
    }, { passive: false });
  }
  function renderLightbox() {
    if (!state.lightbox) return;
    var b = findBike(state.lightbox.id);
    if (!b) { closeLightbox(); return; }
    var slides = lightboxSlides(b);
    var i = state.lightbox.index, total = slides.length, s = slides[i];
    var cname = bikeColorName(b);
    var yrNum = yearNumShown(b);
    var lb = $("#lightbox");
    var slideHTML;
    if (s.src) {
      slideHTML = '<span class="art-pill" aria-hidden="true"></span>' + bikeSvg(b.genre) +
        '<img class="lb-img" src="' + esc(s.src) + '" alt="' + esc(b.brand + " " + b.model + " " + s.label) + '" decoding="async" referrerpolicy="no-referrer" draggable="false" />';
    } else {
      slideHTML = '<span class="art-pill" aria-hidden="true"></span><span class="lb-art">' + bikeSvg(b.genre) + '</span>';
    }
    lb.innerHTML = '' +
      '<div class="lb-top">' +
        '<div class="lb-title"><span class="eyebrow">PHOTO GALLERY · <span id="lbCounter">' + (i + 1) + ' / ' + total + '</span></span>' +
          '<b>' + esc(b.brand) + ' ' + esc(b.model) + '</b>' +
          '<span class="lb-sub">' + (b.importer && b.status === "order" ? esc(b.importer) + ' · ' : '') + esc(b.genre) + (cname ? ' · ' + esc(cname) : '') + (yrNum ? ' · ' + esc(yrNum) : '') + '</span></div>' +
        '<button type="button" class="lb-close" data-action="lb-close" aria-label="사진 닫기">' + ICON_X + '</button>' +
      '</div>' +
      '<div class="lb-media" id="lbMedia" data-zoom="' + state.lightbox.zoom + '">' +
        '<button type="button" class="lb-nav lb-prev" data-action="lb-prev" aria-label="이전 사진"' + (total < 2 ? ' disabled' : '') + '><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button>' +
        '<div class="lb-frame tone-' + genreMeta(b.genre).tone + '" data-cut="' + (s.cut || 0) + '" style="--zoom:' + state.lightbox.zoom + '">' +
          '<div class="lb-slide">' + slideHTML + '</div>' +
          '<span class="lb-caption">' + esc(s.label) + (s.src ? '' : ' · 샘플 일러스트') + '</span>' +
        '</div>' +
        '<button type="button" class="lb-nav lb-next" data-action="lb-next" aria-label="다음 사진"' + (total < 2 ? ' disabled' : '') + '><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></button>' +
      '</div>' +
      '<div class="lb-bottom">' +
        '<div class="lb-dots" role="tablist" aria-label="사진 선택">' + slides.map(function (sl, k) {
          return '<button type="button" class="lb-dot' + (k === i ? ' is-on' : '') + '" data-action="lb-go" data-index="' + k + '" aria-label="' + (k + 1) + '번째 사진 ' + esc(sl.label) + '" aria-current="' + (k === i ? "true" : "false") + '"></button>';
        }).join("") + '</div>' +
        '<div class="lb-zoom">' +
          '<button type="button" class="lb-zoom-btn" data-action="lb-zoom-out" aria-label="축소">−</button>' +
          '<span class="lb-zoom-val" id="lbZoomVal">' + Math.round(state.lightbox.zoom * 100) + '%</span>' +
          '<button type="button" class="lb-zoom-btn" data-action="lb-zoom-in" aria-label="확대">+</button>' +
          '<button type="button" class="lb-zoom-btn lb-zoom-reset" data-action="lb-zoom-reset">1:1</button>' +
        '</div>' +
      '</div>' +
      '<p class="lb-hint">← → 사진 이동 · + / − 확대 · 더블클릭 확대 · 좌우 스와이프 · Esc 닫기</p>';
    bindLightboxGestures();
  }

  /* ───────────────────────── 오버레이 열기/닫기 ───────────────────────── */
  function openOverlay() {
    var overlay = $("#overlay");
    overlay.hidden = false;
    document.body.classList.add("modal-open");
    var t = $("#toast");
    if (t) t.classList.remove("is-on");
    requestAnimationFrame(function () { overlay.classList.add("is-open"); });
    var focusEl = $("#modal .modal-close");
    if (focusEl) focusEl.focus({ preventScroll: true });
  }
  function closeModal() {
    if (state.lightbox) closeLightbox();
    var overlay = $("#overlay");
    if (overlay.hidden) return;
    overlay.classList.remove("is-open");
    overlay.hidden = true;
    document.body.classList.remove("modal-open");
    $("#modal").innerHTML = "";
    state.modal = null;
    var opener = state.modalOpener;
    state.modalOpener = null;
    if (opener && typeof opener.focus === "function") opener.focus({ preventScroll: true });
  }

  /* ───────────────────────── 토스트 ───────────────────────── */
  var toastTimer = null;
  function toast(msg) {
    var t = $("#toast");
    t.textContent = msg;
    t.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove("is-on"); }, 1900);
  }

  /* ───────────────────────── 상태 변경 ───────────────────────── */
  function setHeight(h) {
    h = clamp(Math.round(Number(h) || CFG.defaultHeight), CFG.heightMin, CFG.heightMax);
    if (h === state.height) { syncControls(); return; }
    state.height = h;
    saveSettings();
    syncControls();
    renderResults();
  }
  function setBudget(id) {
    if (!CFG.budgets.some(function (b) { return b.id === id; })) return;
    state.budget = id;
    state.expandedCols = { stock: false, order: false };
    saveSettings(); renderAll();
  }
  function setGenre(id) {
    state.genre = id;
    state.expandedCols = { stock: false, order: false };
    saveSettings(); renderAll();
  }
  function setStock(id) {
    if (!CFG.stockScopes.some(function (s) { return s.id === id; })) return;
    state.stock = id;
    state.expandedCols = { stock: false, order: false };
    saveSettings(); renderAll();
  }
  function setMode(mode) {
    if (mode !== "owner" && mode !== "customer") return;
    if (state.mode === mode) return;
    state.mode = mode;
    saveSettings(); renderAll();
  }
  function setMobileTab(tab) {
    if (tab !== "stock" && tab !== "order") return;
    state.mobileTab = tab;
    if (state.stock !== "all") state.stock = "all";
    saveSettings(); renderAll();
  }
  function setInstallment(months) {
    months = Number(months);
    if (months !== 6 && months !== 12) return;
    state.installment = months;
    saveSettings();
    renderResults();
    if (!$("#compareTray").hidden) renderTray();
  }
  function toggleInstallment() {
    setInstallment(state.installment === 6 ? 12 : 6);
    toast(state.installment + "개월 무이자 기준으로 표시 · 카드사별 조건 상이");
  }
  function setColor(id, idx) {
    var b = findBike(id);
    if (!b || !b.colors || !b.colors.length) return;
    idx = Number(idx);
    if (!(idx >= -1 && idx < b.colors.length)) return;
    if (!b.stockMerged && idx < 0) return;
    /* 색상을 합친 매장 보유 카드: 같은 색상 칩을 다시 누르면 전체 색상 합산으로 */
    if (b.stockMerged && idx >= 0 && colorIndex(b) === idx) idx = -1;
    if (idx < 0) delete state.colorSel[id];
    else state.colorSel[id] = idx;
    renderResults();
  }
  function setShowOutOfRange(on) {
    state.showOutOfRange = !!on;
    state.expandedCols = { stock: false, order: false };
    syncControls();
    renderResults();
    toast(state.showOutOfRange ? "전체 보기(미확인 포함) · 권장키 없음·범위 밖 포함 전체 모델 표시" : "손님 키 " + state.height + "cm 공식 권장키 ±3cm 안 모델만 표시");
  }
  function resetAll() {
    state.height = CFG.defaultHeight;
    state.budget = CFG.defaultBudget;
    state.genre = CFG.defaultGenre;
    state.stock = CFG.defaultStock;
    state.mobileTab = "stock";
    state.expandedCols = { stock: false, order: false };
    saveSettings(); renderAll();
    toast("조건을 초기화했습니다");
  }
  function toggleRail() {
    state.railCollapsed = !state.railCollapsed;
    saveSettings(); syncControls();
  }
  function openRailMobile() {
    state.railOpen = true; syncControls();
  }
  function closeRailMobile() {
    if (!state.railOpen) return;
    state.railOpen = false; syncControls();
  }
  function closeRail() {
    if (!state.railOpen) return;
    state.railOpen = false; syncControls();
  }

  /* ───────────────────────── 설정 저장/복원 ───────────────────────── */
  function saveSettings() {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify({
        height: state.height, budget: state.budget, genre: state.genre, stock: state.stock,
        mode: state.mode, railCollapsed: state.railCollapsed, installment: state.installment
      }));
    } catch (e) { /* 무시 */ }
  }
  function loadSettings() {
    try {
      var raw = localStorage.getItem(LS_KEY);
      if (!raw) return;
      var s = JSON.parse(raw);
      if (typeof s.height === "number" && s.height >= CFG.heightMin && s.height <= CFG.heightMax) state.height = Math.round(s.height);
      if (CFG.budgets.some(function (b) { return b.id === s.budget; })) state.budget = s.budget;
      if (s.genre === "all" || CFG.genres.indexOf(s.genre) >= 0) state.genre = s.genre;
      if (CFG.stockScopes.some(function (x) { return x.id === s.stock; })) state.stock = s.stock;
      if (s.mode === "owner" || s.mode === "customer") state.mode = s.mode;
      if (typeof s.railCollapsed === "boolean") state.railCollapsed = s.railCollapsed;
      if (s.installment === 6 || s.installment === 12) state.installment = s.installment;
    } catch (e) { /* 무시 */ }
  }

  /* ───────────────────────── 매장 실재고 라이브 동기화 (읽기 전용 /exec) ─────────────────────────
     토큰 없는 판매상담 v1 Apps Script GET:
       · action=summary                     → 갱신 시각·층별 합계·카테고리·인치 목록 (기준값)
       · action=search&inch=…&limit=150     → 인치별 재고 행(위치별 수량 포함)
       · action=search&q=…&limit=30         → 인치가 없어 인치 조회에서 빠진 행(엘파마 벤토르·전기·캐리어 등) 보완
     받은 행의 대수·층별 합계·모델 수가 summary 와 정확히 같을 때만 교체한다.
     다르거나 실패하면 내장 스냅샷(data.js)을 그대로 유지한다. */
  function apiGetJson(url, params, timeoutMs) {
    var target;
    try { target = new URL(url, location.href); } catch (e) { return Promise.reject(new Error("URL 형식 오류")); }
    Object.keys(params || {}).forEach(function (k) {
      if (params[k] !== undefined && params[k] !== null) target.searchParams.set(k, params[k]);
    });
    target.searchParams.set("_", String(Date.now()));   /* 캐시 방지 */
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, timeoutMs || CFG.requestTimeoutMs || 9000);
    return fetch(target.toString(), { signal: ctrl.signal, cache: "no-store" })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (json) { clearTimeout(timer); return json; },
            function (err) { clearTimeout(timer); throw err; });
  }
  function poolRun(tasks, limit) {
    var out = new Array(tasks.length), i = 0;
    function next() {
      if (i >= tasks.length) return Promise.resolve();
      var idx = i++;
      return Promise.resolve().then(tasks[idx]).then(function (v) { out[idx] = v; return next(); });
    }
    var runners = [];
    for (var n = 0; n < Math.min(limit || 3, tasks.length); n++) runners.push(next());
    return Promise.all(runners).then(function () { return out; });
  }
  function searchAllRows(url, baseParams, limit, maxPages) {
    var all = [], pages = 0;
    function page(offset) {
      var p = Object.assign({}, baseParams, { limit: limit, offset: offset });
      return apiGetJson(url, p, CFG.stockTimeoutMs || 15000).then(function (d) {
        if (!d || d.ok === false) throw new Error((d && (d.error || d.message)) || "search 응답 이상");
        var items = (d && d.items) || [];
        all = all.concat(items);
        pages += 1;
        if (!items.length || all.length >= (Number(d.total) || 0) || pages >= (maxPages || 6)) return all;
        return page(offset + items.length);
      });
    }
    return page(0);
  }
  function liveRowKey(it) {
    var l = it.locations || {};
    return [it.category, it.brand, it.model, it.size, it.color,
      Number(l.f1) || 0, Number(l.loft) || 0, Number(l.f2) || 0, Number(l.box4) || 0, Number(it.price) || 0].map(stockPart).join("|");
  }
  /* 여러 조회(인치별·분류별)에 겹쳐 들어온 같은 행은 한 번만 — 똑같은 줄이 원래 여럿이면 그 수만큼 */
  function mergeStockRows(lists) {
    var reps = {}, counts = {}, order = [];
    (lists || []).forEach(function (list) {
      var local = {}, localRep = {};
      (list || []).forEach(function (it) {
        var k = liveRowKey(it);
        if (!localRep[k]) localRep[k] = it;
        local[k] = (local[k] || 0) + 1;
      });
      Object.keys(local).forEach(function (k) {
        if (!reps[k]) { reps[k] = localRep[k]; order.push(k); counts[k] = 0; }
        if (local[k] > counts[k]) counts[k] = local[k];
      });
    });
    var out = [];
    order.forEach(function (k) { for (var n = 1; n <= counts[k]; n++) out.push(reps[k]); });
    return out;
  }

  function syncLiveStock(url) {
    if (!url) { state.sheetState = "idle"; updateStatus(); return Promise.resolve(); }
    state.sheetState = "loading";
    updateStatus();
    var startedAt = Date.now();
    var summary = null;
    return apiGetJson(url, { action: "summary" }, CFG.stockTimeoutMs || 15000)
      .then(function (s) {
        if (!s || s.ok !== true || !Array.isArray(s.inches)) throw new Error("summary 응답 이상");
        summary = s;
        var jobs = s.inches.map(function (x) {
          return function () { return searchAllRows(url, { action: "search", inch: x.inch }, 150, 4); };
        });
        return poolRun(jobs, CFG.stockSyncConcurrency || 3);
      })
      .then(function (inchLists) {
        var lists = inchLists.slice();
        /* 인치 조회에서 빠진 행 = 인치를 못 정한 행. summary 카테고리별 대수와 비교해 부족한 분류만 q 검색 */
        var rows = mergeStockRows(lists);
        var gotUnits = {};
        rows.forEach(function (it) {
          var c = it.category || "기타";
          var l = it.locations || {};
          gotUnits[c] = (gotUnits[c] || 0) + (Number(l.f1) || 0) + (Number(l.loft) || 0) + (Number(l.f2) || 0) + (Number(l.box4) || 0);
        });
        var jobs = [];
        (summary.cats || []).forEach(function (c) {
          if ((gotUnits[c.cat] || 0) < c.units) {
            jobs.push(function () { return searchAllRows(url, { action: "search", q: c.cat }, 30, 12); });
          }
        });
        if (!jobs.length) return lists;
        return poolRun(jobs, CFG.stockSyncConcurrency || 3).then(function (more) { return lists.concat(more); });
      })
      .then(function (lists) {
        var rows = mergeStockRows(lists);
        var units = 0, f1 = 0, loft = 0, f2 = 0, f4 = 0, models = {};
        rows.forEach(function (it) {
          var l = it.locations || {};
          var a = Number(l.f1) || 0, b = Number(l.loft) || 0, c = Number(l.f2) || 0, d = Number(l.box4) || 0;
          f1 += a; loft += b; f2 += c; f4 += d; units += a + b + c + d;
          /* summary.models 와 같은 기준: 제조사(원문) + '|' + 모델명(공백 제거·소문자) */
          models[String(it.brand || "") + "|" + String(it.model || "").replace(/\s+/g, "").toLowerCase()] = 1;
        });
        var bp = summary.byPlace || {};
        var modelN = Object.keys(models).length;
        var exact = Number(summary.units) === units && Number(bp.f1) === f1 && Number(bp.loft) === loft
          && Number(bp.f2) === f2 && Number(bp.box4) === f4 && (!summary.models || Number(summary.models) === modelN);
        if (!exact) throw new Error("시트 합계와 불일치 (받은 " + units + "대·" + modelN + "모델 / 시트 " + summary.units + "대·" + summary.models + "모델)");
        var raws = rows.map(function (it) { return liveStockToRaw(it); });
        var stockBikes = groupStockBikes(normalizeAll(assignStockIds(raws)));
        if (!stockBikes.length) throw new Error("받은 행 없음");
        state.bikes = stockBikes.concat(state.catalogBikes || []);
        state.dataSource = "live";
        state.sheetState = "ready";
        state.stockUpdated = str(summary.updated) || state.stockUpdated;
        state.stockLive = { state: "ready", updated: state.stockUpdated, rows: rows.length, cards: stockBikes.length, units: units, models: modelN, byPlace: { "1층": f1, "복층": loft, "2층": f2, "4층": f4 } };
        state.compare = state.compare.filter(function (id) { return !!findBike(id); });
        renderAll();
        if (Date.now() - startedAt > 900) {
          toast("매장 실재고 최신 갱신 · " + rows.length + "행 " + units + "대 (" + state.stockUpdated.slice(11, 16) + ")");
        }
      })
      .catch(function (err) {
        var msg = err && err.message ? err.message : String(err);
        state.sheetState = "error";
        state.stockLive = { state: "error", updated: state.stockUpdated, error: msg };
        renderAll();
        console.warn("[YMBike V2] 라이브 재고 갱신 실패 — 내장 스냅샷 유지:", msg);
      });
  }

  /* ───────────────────────── 이벤트 ───────────────────────── */
  function handleAction(el) {
    var action = el.dataset.action;
    switch (action) {
      case "height-step": setHeight(state.height + Number(el.dataset.step || 0)); break;
      case "preset": setHeight(Number(el.dataset.height)); break;
      case "budget": setBudget(el.dataset.budget); break;
      case "genre": setGenre(el.dataset.genre); break;
      case "stock": setStock(el.dataset.stock); break;
      case "toggle-range": setShowOutOfRange(!state.showOutOfRange); break;
      case "mode": setMode(el.dataset.mode); break;
      case "mobile-tab": setMobileTab(el.dataset.tab); break;
      case "reset": resetAll(); break;
      case "col-more":
        var col = el.dataset.col;
        state.expandedCols[col] = !state.expandedCols[col];
        renderResults();
        break;
      case "compare": toggleCompare(el.dataset.id); break;
      case "compare-remove": removeCompare(el.dataset.id); break;
      case "clear-compare": clearCompare(); break;
      case "open-compare": closeRail(); openCompare(); break;
      case "detail": openDetail(el.dataset.id); break;
      case "close-modal": closeModal(); break;
      case "open-importers": closeRail(); openImporters(); break;
      case "open-settings": closeRail(); openSettings(); break;
      case "open-memos": closeRail(); openMemos(); break;
      case "cmp-disc-quick": setCompareDiscountPercent(el.dataset.id, Number(el.dataset.pct)); break;
      case "cmp-disc-unit": setCompareDiscountUnit(el.dataset.id, el.dataset.unit); break;
      case "cmp-svc-quick": toggleCompareServiceQuick(el.dataset.id, el.dataset.name, Number(el.dataset.price)); break;
      case "cmp-svc-toggle": toggleCompareServicePaid(el.dataset.id, Number(el.dataset.idx)); break;
      case "cmp-svc-remove": removeCompareService(el.dataset.id, Number(el.dataset.idx)); break;
      case "cmp-svc-add": addCompareServiceCustom(el.dataset.id); break;
      case "zoom-step": stepZoom(Number(el.dataset.dir)); break;
      case "color": setColor(el.dataset.id, el.dataset.color); break;
      case "inst-toggle": toggleInstallment(); break;
      case "inst-set": setInstallment(el.dataset.months); break;
      case "lightbox": openLightbox(el.dataset.id, 0); break;
      case "lb-close": closeLightbox(); break;
      case "lb-prev": lbNav(-1); break;
      case "lb-next": lbNav(1); break;
      case "lb-go": lbGo(el.dataset.index); break;
      case "lb-zoom-in": stepLightboxZoom(1); break;
      case "lb-zoom-out": stepLightboxZoom(-1); break;
      case "lb-zoom-reset": setLightboxZoom(1); break;
      case "open-qr": openModal("qr"); break;
      case "open-compare-modal": openModal("compare"); break;
      case "memo-save": saveMemoFromForm(); break;
      case "memo-load": loadMemoIntoConsult(el.dataset.id); break;
      case "memo-edit": state.memoEditId = el.dataset.id; state.memoDeleteId = null; renderMemosModal(); break;
      case "memo-edit-cancel": state.memoEditId = null; renderMemosModal(); break;
      case "memo-edit-save": saveMemoEdit(el.dataset.id); break;
      case "memo-delete": state.memoDeleteId = el.dataset.id; state.memoEditId = null; renderMemosModal(); break;
      case "memo-delete-cancel": state.memoDeleteId = null; renderMemosModal(); break;
      case "memo-delete-confirm": deleteMemo(el.dataset.id); break;
      case "toggle-rail": toggleRail(); break;
      case "open-rail": openRailMobile(); break;
      case "close-rail": closeRail(); break;
      case "install-app": handleInstallClick(); break;
      case "copy-install-url": copyInstallUrl(); break;
      case "nav-home": closeRail(); if (!$("#overlay").hidden) closeModal(); break;
      default: break;
    }
  }

  /* ───────────────────────── 화면 크기(zoom) — 자동 / 80~120% + − / + ───────────────────────── */
  function zoomIsDesktop() { return (window.innerWidth || 0) >= 1024; }
  function zoomResolve(pref, w) {
    if (!zoomIsDesktop()) return 1;   /* 모바일은 항상 기존 반응형 그대로 */
    if (pref === "auto" || pref == null || pref === "") {
      /* 자동: 1750px 기준 비율(0.80 ~ 1.15) — 넓은 매장 PC에선 더 크게, 좁은 노트북에선 잘림 없이 축소 */
      return clamp(Math.round(((w || 1750) / 1750) * 100) / 100, 0.80, 1.15);
    }
    var n = Number(pref);
    return (isFinite(n) && n > 0) ? clamp(Math.round(n * 100) / 100, 0.80, 1.20) : 1;
  }
  function applyUiScale() {
    var w = window.innerWidth || 0, h = window.innerHeight || 0;
    var s = zoomResolve(state.zoomPref, w);
    var de = document.documentElement;
    de.style.setProperty("--ui-scale", String(s));
    de.style.setProperty("--ui-vw", Math.round(w / s) + "px");
    de.style.setProperty("--ui-vh", Math.round(h / s) + "px");
    var sel = $("#zoomSelect");
    if (sel) sel.value = (state.zoomPref === "auto") ? "auto" : String(Number(state.zoomPref));
    /* 미디어쿼리는 실제 뷰포트만 보므로, zoom 을 반영한 '설계 폭' 기준 클래스로 데스크톱 레이아웃 단계를 정한다 */
    var desktop = w >= 1024;
    var effW = s > 0 ? w / s : w;
    if (de.classList) {
      de.classList.toggle("ui-desktop", desktop);
      de.classList.toggle("ui-wide", desktop && effW >= 1600);
      de.classList.toggle("ui-sm", desktop && effW < 1280);
      de.classList.toggle("ui-shorth", desktop && s === 1 && h <= 960);
    }
    return s;
  }
  function saveZoomPref() { try { localStorage.setItem(LS_ZOOM_KEY, String(state.zoomPref)); } catch (e) { /* 무시 */ } }
  function loadZoomPref() {
    try {
      var v = localStorage.getItem(LS_ZOOM_KEY);
      if (v === "auto") return "auto";
      var n = Number(v);
      if (v != null && v !== "" && isFinite(n) && n >= 0.8 && n <= 1.2) return String(n);
    } catch (e) { /* 무시 */ }
    return "auto";
  }
  function setZoomPref(v) {
    if (v === "auto") state.zoomPref = "auto";
    else if (ZOOM_PRESETS.indexOf(Number(v)) >= 0) state.zoomPref = String(Number(v));
    else return;
    saveZoomPref();
    var s = applyUiScale();
    toast("화면 크기 · " + (state.zoomPref === "auto" ? "자동 " : "") + Math.round(s * 100) + "%");
  }
  function stepZoom(dir) {
    var cur = zoomResolve(state.zoomPref, window.innerWidth);
    var target = null;
    if (dir > 0) { for (var i = 0; i < ZOOM_PRESETS.length; i++) if (ZOOM_PRESETS[i] > cur + 0.001) { target = ZOOM_PRESETS[i]; break; } }
    else { for (var k = ZOOM_PRESETS.length - 1; k >= 0; k--) if (ZOOM_PRESETS[k] < cur - 0.001) { target = ZOOM_PRESETS[k]; break; } }
    if (target == null) { toast("화면 크기 " + Math.round(cur * 100) + "% · " + (dir > 0 ? "최대" : "최소")); return; }
    setZoomPref(String(target));
  }

  /* ───────────────────────── PC 가운데 경계선 드래그 (좌우 비율) ───────────────────────── */
  function applySplitRatio(r) {
    r = clamp(Number(r) || 0.5, SPLIT_MIN, SPLIT_MAX);
    state.splitRatio = r;
    var split = $("#split");
    if (!split) return;
    split.style.setProperty("--split-l", String(Math.round(r * 1000) / 500) + "fr");
    split.style.setProperty("--split-r", String(Math.round((1 - r) * 1000) / 500) + "fr");
    var handle = $("#splitHandle");
    if (handle) handle.setAttribute("aria-valuenow", String(Math.round(r * 100)));
  }
  function saveSplitRatio() {
    try { localStorage.setItem(LS_SPLIT_KEY, String(Math.round(state.splitRatio * 1000) / 1000)); } catch (e) { /* 무시 */ }
  }
  function loadSplitRatio() {
    try {
      var raw = localStorage.getItem(LS_SPLIT_KEY);
      var n = Number(raw);
      if (raw != null && raw !== "" && isFinite(n)) return clamp(n, SPLIT_MIN, SPLIT_MAX);
    } catch (e) { /* 무시 */ }
    return 0.5;
  }
  function bindSplitter() {
    var handle = $("#splitHandle");
    if (!handle) return;
    var dragging = false;
    function ratioFromX(clientX) {
      var split = $("#split");
      var rect = split.getBoundingClientRect();
      var hw = handle.getBoundingClientRect().width || 14;
      var usable = rect.width - hw;
      if (usable <= 0) return 0.5;
      return clamp((clientX - rect.left - hw / 2) / usable, SPLIT_MIN, SPLIT_MAX);
    }
    function applyFromEvent(e) {
      applySplitRatio(Math.round(ratioFromX(e.clientX) * 1000) / 1000);
    }
    handle.addEventListener("pointerdown", function (e) {
      if (e.button !== undefined && e.button !== 0) return;
      dragging = true;
      handle.classList.add("is-dragging");
      document.body.classList.add("is-col-resizing");
      try { handle.setPointerCapture(e.pointerId); } catch (err) { /* 무시 */ }
      applyFromEvent(e);
      e.preventDefault();
    });
    handle.addEventListener("pointermove", function (e) {
      if (!dragging) return;
      applyFromEvent(e);
    });
    function endDrag(e) {
      if (!dragging) return;
      dragging = false;
      handle.classList.remove("is-dragging");
      document.body.classList.remove("is-col-resizing");
      saveSplitRatio();
      if (e && e.pointerId != null) { try { handle.releasePointerCapture(e.pointerId); } catch (err) { /* 무시 */ } }
    }
    handle.addEventListener("pointerup", endDrag);
    handle.addEventListener("pointercancel", endDrag);
    handle.addEventListener("dblclick", function (e) {
      e.preventDefault();
      applySplitRatio(0.5);
      saveSplitRatio();
      toast("컬럼 비율을 50:50으로 되돌렸습니다");
    });
    handle.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      applySplitRatio(clamp(state.splitRatio + (e.key === "ArrowRight" ? 0.02 : -0.02), SPLIT_MIN, SPLIT_MAX));
      saveSplitRatio();
    });
  }

  function bindEvents() {
    document.addEventListener("error", function (e) {
      var t = e.target;
      if (t && t.tagName === "IMG" && (t.classList.contains("bike-photo") || t.classList.contains("lb-img"))) {
        t.classList.add("is-broken");
        if (t.parentNode && t.parentNode.classList) t.parentNode.classList.remove("has-photo");
      }
    }, true);
    document.addEventListener("load", function (e) {
      var t = e.target;
      if (t && t.tagName === "IMG" && (t.classList.contains("bike-photo") || t.classList.contains("lb-img"))) {
        if (t.naturalWidth > 0 && t.parentNode && t.parentNode.classList) {
          t.parentNode.classList.add("has-photo");
          t.classList.remove("is-broken");
        }
      }
    }, true);

    document.addEventListener("click", function (e) {
      /* 배지 링크(data-stop) — 새 탭 링크 이동만 일어나게 하고 카드/사진 확대·상세 열림(data-action)을 막는다 */
      var stopEl = e.target.closest ? e.target.closest("[data-stop]") : null;
      if (stopEl) { e.stopPropagation(); return; }
      var el = e.target.closest ? e.target.closest("[data-action]") : null;
      if (el) {
        if (el.disabled) return;
        handleAction(el);
        return;
      }
      if (e.target === $("#lightbox")) closeLightbox();
      if (e.target === $("#overlay")) closeModal();
      if (e.target === $("#railBackdrop")) closeRail();
    });

    var slider = $("#heightSlider");
    slider.addEventListener("input", function () { setHeight(Number(slider.value)); });

    /* 비교함 할인·용품 입력칸 — 실시간 반영 (숫자 칸은 input, 이름 칸은 change) */
    document.addEventListener("input", function (e) {
      var el = e.target;
      if (!el || !el.dataset) return;
      if (el.dataset.discInput) {
        var id = el.dataset.discInput;
        var raw = String(el.value || "").replace(/[^\d.]/g, "");
        setCompareDiscountValue(id, raw === "" ? 0 : Number(raw));
        var pos = el.selectionStart;
        rerenderCompareKeepScroll();
        var ni = $('[data-disc-input="' + id + '"]');
        if (ni) { ni.focus(); try { ni.setSelectionRange(pos, pos); } catch (err) { /* 무시 */ } }
        return;
      }
      if (el.dataset.svcPrice) {
        var sid = el.dataset.svcPrice; var idx = Number(el.dataset.idx);
        var list = serviceList(findBike(sid) || {}).slice();
        if (idx >= 0 && idx < list.length) {
          var pv = Number(String(el.value || "").replace(/[^\d.]/g, ""));
          list[idx] = { name: list[idx].name, price: isFinite(pv) ? Math.max(0, Math.round(pv)) : 0, service: list[idx].service };
          state.services[sid] = list; saveServices();
          var pos2 = el.selectionStart;
          rerenderCompareKeepScroll();
          var pi = $('[data-svc-price="' + sid + '"][data-idx="' + idx + '"]');
          if (pi) { pi.focus(); try { pi.setSelectionRange(pos2, pos2); } catch (err) { /* 무시 */ } }
        }
        return;
      }
    });
    document.addEventListener("change", function (e) {
      var el = e.target;
      if (!el || !el.dataset) return;
      if (el.id === "zoomSelect") { setZoomPref(el.value); return; }
      if (el.dataset.svcName) {
        var sid = el.dataset.svcName; var idx = Number(el.dataset.idx);
        var list = serviceList(findBike(sid) || {}).slice();
        if (idx >= 0 && idx < list.length) {
          var nm = String(el.value || "").trim() || list[idx].name;
          list[idx] = { name: nm, price: list[idx].price, service: list[idx].service };
          state.services[sid] = list; saveServices();
          rerenderCompareKeepScroll();
        }
      }
    });

    document.addEventListener("keydown", function (e) {
      if (state.lightbox) {
        if (e.key === "Escape") { e.preventDefault(); closeLightbox(); return; }
        if (e.key === "ArrowLeft") { e.preventDefault(); lbNav(-1); return; }
        if (e.key === "ArrowRight") { e.preventDefault(); lbNav(1); return; }
        if (e.key === "+" || e.key === "=") { e.preventDefault(); stepLightboxZoom(1); return; }
        if (e.key === "-" || e.key === "_") { e.preventDefault(); stepLightboxZoom(-1); return; }
        if (e.key === "0") { e.preventDefault(); setLightboxZoom(1); return; }
      }
      if (e.key === "Escape") {
        if (!$("#overlay").hidden) { e.preventDefault(); closeModal(); return; }
        if (state.railOpen) { e.preventDefault(); closeRail(); return; }
      }
      if (e.key === "Tab" && !$("#overlay").hidden) {
        var focusables = $$('#modal button, #modal [href], #modal input, #modal [tabindex]:not([tabindex="-1"])')
          .filter(function (n) { return !n.disabled && n.offsetParent !== null; });
        if (!focusables.length) return;
        var first = focusables[0], last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });

    var resizeTimer = null;
    window.addEventListener("resize", function () {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(function () { applyUiScale(); syncControls(); renderResults(); }, 120);
    });
  }

  /* ───────────────────────── 시작 ───────────────────────── */
  function init() {
    loadSettings();
    loadMemos();
    loadDiscounts();
    loadServices();
    state.zoomPref = loadZoomPref();
    applyUiScale();
    bindEvents();
    initInstallPrompt();
    bindSplitter();
    applySplitRatio(loadSplitRatio());
    renderControls();
    var catalogRows = (CATALOG.rows || []);
    var catBikes = catalogRows.length ? normalizeAll(catalogRows.map(catalogToRaw)) : [];
    state.catalogCount = catBikes.length;
    state.catalogBikes = catBikes;
    state.catalogByImporter = {};
    catBikes.forEach(function (b) { state.catalogByImporter[b.importer] = (state.catalogByImporter[b.importer] || 0) + 1; });
    /* 왼쪽 '매장 보유' = data.js 실제 매장 재고 스냅샷(재고관리표 ver2, 재고 0대 제외)
       같은 모델·사이즈의 색상별 행은 화면용으로 카드 1장으로 합친다(원본 데이터는 그대로). */
    var snapBikes = groupStockBikes(normalizeAll(assignStockIds((STOCK.bikes || []).slice())));
    state.bikes = snapBikes.concat(catBikes);
    state.dataSource = snapBikes.length ? "snapshot" : (catBikes.length ? "catalog" : "sample");
    state.stockUpdated = str(STOCK.updated);
    state.stockLive = null;
    state.sheetState = CFG.sheetApiUrl ? "loading" : "idle";
    renderAll();
    if (CFG.sheetApiUrl) syncLiveStock(CFG.sheetApiUrl);
    /* 오프라인 껍데기 캐시 — sales-v2 폴더 scope 로만 격리 등록 (루트 OPS 서비스워커와 캐시 분리) */
    if ("serviceWorker" in navigator && /^https?:$/.test(location.protocol)) {
      navigator.serviceWorker.register("./sw.js").catch(function () { /* 무시 */ });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  /* 테스트·디버그용 공개 API */
  window.YMBikeV2 = {
    get state() { return state; },
    scoreBike: scoreBike,
    normalizeBike: normalizeBike,
    normalizeAll: normalizeAll,
    isImporterAllowed: isImporterAllowed,
    computeResults: computeResults,
    groupResults: groupResults,
    importers: IMPORTERS,
    config: CFG,
    accessorySets: ACCESSORY_SETS,
    hasOfficialFit: hasOfficialFit,
    yearShown: yearShown,
    yearNumShown: yearNumShown,
    myLabelShown: myLabelShown,
    isHeightOutOfRange: isHeightOutOfRange,
    setShowOutOfRange: setShowOutOfRange,
    groupStockBikes: groupStockBikes,
    colorHex: colorHex,
    priceText: priceText,
    isPriceRange: isPriceRange,
    finalInfo: finalInfo,
    applySplitRatio: applySplitRatio,
    applyUiScale: applyUiScale,
    catalogGenreBucket: catalogGenreBucket,
    catalogToRaw: catalogToRaw,
    seriesKey: seriesKey,
    diversifyOrder: diversifyOrder,
    wheelRef: wheelRef,
    catalog: CATALOG,
    opsSaleUrl: opsSaleUrl,
    instMonthly: instMonthly,
    lightboxSlides: lightboxSlides,
    compareSummaryText: compareSummaryText,
    isStandaloneMode: isStandaloneMode,
    detectInstallPlatform: detectInstallPlatform,
    sheetGenre: sheetGenre,
    sheetFitRange: sheetFitRange,
    liveStockToRaw: liveStockToRaw,
    mergeStockRows: mergeStockRows,
    syncLiveStock: syncLiveStock,
    stockSummary: stockSummary
  };
})();
