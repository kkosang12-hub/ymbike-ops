/* ============================================================
   YMBike OPS — app.js
   화면 렌더링과 조작. 계산은 core.js(OpsCore)에 맡긴다.
   ============================================================ */
(function () {
  "use strict";

  /* ---------------------------------------------------------- 0. 준비 */
  window.__opsErrors = [];
  window.addEventListener("error", function (e) {
    window.__opsErrors.push(String((e && e.message) || e));
  });
  window.addEventListener("unhandledrejection", function (e) {
    window.__opsErrors.push("promise:" + String((e && e.reason) || e));
  });

  var K = window.OpsCore;
  if (!K) { document.body.innerHTML = "<p style='padding:24px'>core.js를 불러오지 못했습니다.</p>"; return; }

  var D = window.YMBIKE_DATA || { meta: {}, cols: {}, sales: [], repair: [], inventory: [], tasks: [], suggest: {} };
  var CFG = window.YMBIKE_OPS_CONFIG || {};
  var SUG = D.suggest || {};
  var DEF = CFG.defaults || {};

  var SKEY = "ymbike.ops.settings.v1";
  var DKEY = "ymbike.ops.data.v1";
  var SHEETKEY = "ymbike.ops.sheet.v1"; /* 마지막으로 받은 시트 스냅샷 (localStorage) */
  var SUPKEY = "ymbike.ops.suppliers.v1"; /* 수입사·거래처 — 이 기기에서 추가·숨김·수정·즐겨찾기 묶음 (v45 → v122) */
  var ORDKEY = "ymbike.ops.orders.v1"; /* v123: 발주 기록 — 이 기기에만 저장 (발주내역 9열: 날짜·수입사·구분·품목명·수량·단가·금액·상태·메모 + learned 자동 학습 목록) */
  var fullSyncAt = 0; /* 마지막 전체(action=all) 받기 시각 */

  /* 정비동의서 — 공개 data.js 에는 절대 넣지 않고, 토큰으로 연결된 시트 응답/localStorage 에만 둔다 */
  var CONSENT_COLS = ["타임스탬프", "동의", "고객명", "전화번호", "연령대", "방문일", "비고", "참고2", "참고3", "참고4", "참고5", "참고1", "레코드ID"];
  var consentFull = false;   /* 전체(action=all 또는 tab=consent)를 받았는지 */
  var consentBusy = false;   /* 지금 불러오는 중인지 */
  var PICKER_KIND = "";      /* 열려 있는 동의서 선택 시트의 대상 폼(repair/sale) */
  var VISIT = { open: true, timer: null }; /* 이전 방문 이력 패널 — 모바일 접기 상태 */
  var CUST_OPEN_KEY = ""; /* v67: 통합조회에서 열어 둔 고객 상세의 key (동의서 삭제 뒤 그 상세를 다시 그린다) */
  var STOCKLOG = { open: false, q: "", loc: "", sheet: [], fetchedAt: 0, loading: false }; /* 재고 변경 이력 패널 (v36) */
  /* v26: 시트의 데이터 확인(드롭다운) 목록 — 상품분류·제조사 처럼 목록에서만 고르는 열 */
  var STOCKRULES = { lists: {} };
  function setStockRules(rules) {
    if (rules && typeof rules === "object") {
      STOCKRULES.lists = rules;
      try { localStorage.setItem("ymbike.ops.stockrules.v1", JSON.stringify(rules)); } catch (e) { }
    }
  }
  try {
    var __sr = localStorage.getItem("ymbike.ops.stockrules.v1");
    if (__sr) STOCKRULES.lists = JSON.parse(__sr) || {};
  } catch (e) { }

  var TABS = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "orders", "hub", "task", "consent", "revenue", "customers", "attendance"];
  /* 상단 바 왼쪽에 보여 줄 페이지 제목 (v50) */
  var PAGE_TITLES = {
    home: "홈", repair: "정비 접수", "repair-list": "정비 내역", sale: "판매 등록", "sale-list": "판매 내역",
    stock: "재고조정", suppliers: "수입사 · 거래처", hub: "내역 · 업무", task: "업무리포트",
    consent: "정비동의서", revenue: "매출현황", customers: "통합조회", attendance: "출퇴근", orders: "발주 기록"
  };
  function pageTitleFor(tab) {
    if (EDIT && EDIT.kind === tab) return tab === "repair" ? "정비 수정" : tab === "sale" ? "판매 수정" : "업무리포트 수정";
    if (tab === "home" && UI.homeEdit) return "홈 편집";
    return PAGE_TITLES[tab] || "YMBike OPS";
  }
  function setPageTitle(t) {
    var n = el("pageTitle");
    if (n) n.textContent = t;
    try { document.title = t + " · YMBike OPS"; } catch (e) { }
  }
  /* 레일·모바일 탭에서 켜 둘 탭 — v62: 정비내역·판매내역·업무리포트, v67: 정비동의서도 각자 탭이 되었다.
     v81: 사이드바 내역·업무(hub)를 매출현황(revenue)으로 교체해 매출현황도 자기 탭으로 켜진다. */
  function navKey(tab) {
    return tab;
  }

  /* v62: 사이드바·모바일 메뉴 순서 — 이 기기에만 저장한다 (localStorage)
     v67: 정비동의서를 업무리포트 다음·통합조회 앞에 추가 (12개)
     v81: 사이드바 내역·업무(hub) → 매출현황(revenue) 교체 (12개)
     기본 순서: 홈 · 정비접수 · 정비내역 · 판매등록 · 판매내역 · 재고조정 · 수입사·거래처 · 업무리포트 · 정비동의서 · 통합조회 · 출퇴근 · 매출현황 */
  var NAVORDER_KEY = "ymbike.ops.navOrder.v1";
  /* v123: 수입사·거래처 다음에 발주 기록(orders) 추가 */
  var NAV_DEFAULTS = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "orders", "task", "consent", "customers", "attendance", "revenue"];
  var NAV_LABELS = {
    home: "홈", repair: "정비접수", "repair-list": "정비내역", sale: "판매등록", "sale-list": "판매내역",
    stock: "재고조정", suppliers: "수입사·거래처", orders: "발주기록", task: "업무리포트", consent: "정비동의서", customers: "통합조회", attendance: "출퇴근", revenue: "매출현황", hub: "내역·업무"
  };
  function loadNavOrder() {
    var raw = null;
    try { raw = localStorage.getItem(NAVORDER_KEY); } catch (e) { }
    var saved = K.navOrderParse(raw);
    /* v81: 예전 기기에 저장된 사이드바 순서의 hub 를 그 자리에서 revenue 로 바꾼다 */
    if (saved.indexOf("revenue") < 0 && saved.indexOf("hub") >= 0) {
      saved = saved.map(function (id) { return id === "hub" ? "revenue" : id; });
    }
    var merged = K.navOrderMerge(saved, NAV_DEFAULTS);
    /* v67: 정비동의서 탭이 생기기 전에 저장해 둔 순서에는 consent 가 없다.
       기본 순서에서 바로 뒤 항목(통합조회) 앞에 끼워 넣어 기존 기기에서도 자연스럽게 보이게 한다. */
    if (saved.length && saved.indexOf("consent") < 0) {
      var ci = NAV_DEFAULTS.indexOf("consent");
      merged = merged.filter(function (id) { return id !== "consent"; });
      var at = -1;
      for (var i = ci + 1; i < NAV_DEFAULTS.length; i++) {
        var j = merged.indexOf(NAV_DEFAULTS[i]);
        if (j >= 0) { at = j; break; }
      }
      if (at < 0) {
        for (var k = ci - 1; k >= 0; k--) {
          var j2 = merged.indexOf(NAV_DEFAULTS[k]);
          if (j2 >= 0) { at = j2 + 1; break; }
        }
      }
      if (at < 0) at = merged.length;
      merged.splice(at, 0, "consent");
    }
    /* v123: 발주 기록 탭이 생기기 전에 저장해 둔 순서에는 orders 가 없다.
       기본 순서의 바로 앞 항목(수입사·거래처) 뒤에 끼워 넣어 기존 기기에서도 자연스럽게 보이게 한다. */
    if (saved.length && saved.indexOf("orders") < 0) {
      var oi = NAV_DEFAULTS.indexOf("orders");
      merged = merged.filter(function (id) { return id !== "orders"; });
      var oat = -1;
      for (var oi2 = oi - 1; oi2 >= 0; oi2--) {
        var oj = merged.indexOf(NAV_DEFAULTS[oi2]);
        if (oj >= 0) { oat = oj + 1; break; }
      }
      if (oat < 0) oat = merged.length;
      merged.splice(oat, 0, "orders");
    }
    return merged;
  }
  var NAV_ORDER = loadNavOrder();
  function saveNavOrder(list) {
    NAV_ORDER = K.navOrderMerge(list, NAV_DEFAULTS);
    try { localStorage.setItem(NAVORDER_KEY, JSON.stringify(NAV_ORDER)); } catch (e) { }
    return NAV_ORDER;
  }
  /* 왼쪽 레일과 모바일 하단 탭의 항목을 NAV_ORDER 순서대로 다시 붙인다 */
  function applyNavOrder() {
    [".rail-nav", ".tabbar"].forEach(function (sel) {
      var box = document.querySelector(sel);
      if (!box || !box.querySelectorAll) return;
      var map = {}, rest = [];
      $$("[data-nav]", box).forEach(function (a) {
        var id = a.getAttribute("data-nav");
        if (id && !map[id]) map[id] = a; else rest.push(a);
      });
      NAV_ORDER.forEach(function (id) {
        if (map[id]) { box.appendChild(map[id]); delete map[id]; }
      });
      Object.keys(map).forEach(function (id) { rest.push(map[id]); });
      rest.forEach(function (a) { box.appendChild(a); });
    });
  }
  /* 사이드바 순서 편집 시트 — v125: ⋮⋮ 손잡이를 잡고 끌어 옮기면 바로 레일·하단 탭에 반영된다 */
  function navOrderSheetHtml() {
    var rows = NAV_ORDER.map(function (id, i) {
      var label = NAV_LABELS[id] || id;
      return '<div class="nav-ord-row sort-item" data-sort-id="' + h(id) + '">' +
        '<button type="button" class="dnd-handle" aria-label="' + h(label) + ' 순서 손잡이" title="잡고 끌어서 순서 변경"><span class="dnd-dots" aria-hidden="true">⋮⋮</span></button>' +
        '<span class="nav-ord-num num">' + (i + 1) + '</span>' +
        '<b class="nav-ord-name">' + h(label) + '</b>' +
      '</div>';
    }).join("");
    return '<h2 class="sheet-title">사이드바 순서</h2>' +
      '<p class="sheet-sub">⋮⋮ 손잡이를 잡고 끌어 순서 변경 · 왼쪽 사이드바와 모바일 하단 메뉴에 바로 반영 · 이 기기에 저장</p>' +
      '<div class="nav-ord-list" data-sortable="nav">' + rows + '</div>' +
      '<div class="sheet-actions">' +
        '<button class="btn sm ghost" type="button" data-act="navOrderReset">기본 순서로</button>' +
        '<button class="btn sm lime" type="button" data-act="navOrderDone">완료</button>' +
      '</div>';
  }
  function openNavOrder() { openSheet(navOrderSheetHtml(), null); }

  /* ============================================================ v125 · 순서 변경 드래그 앤 드롭 (⋮⋮ 손잡이)
     앱 안의 모든 순서 변경 UI(사이드바 · 홈 편집 섹션 · 홈 빠른 실행 · 부품 단가 · 용품 단가 ·
     접수 내용 목록 · 금액 버튼)를 Pointer Events 하나로 통일한다 (PC 마우스 · 모바일 터치 공통).
     - 컨테이너: data-sortable="nav|home-sec|home-quick|pp|gp|ip|mb"
     - 줄: .sort-item (+ data-sort-id)
     - 손잡이: .dnd-handle (touch-action:none; cursor:grab)
     - 끄는 동안 원래 줄은 자리 표시(.dnd-src), 포인터를 따라오는 복사본(.dnd-ghost),
       놓을 자리에는 파스텔 민트 강조선(.dnd-line).
     - 놓는 즉시 DOM 순서를 바꾸고, 바로 저장하는 화면(nav·홈 편집)은 그 자리에서 저장한다.
       모달의 단가·목록·금액 버튼은 기존 [저장] 버튼이 화면 DOM 순서를 그대로 읽는다. */
  var DND = null;
  function sortableItems(root) {
    var out = [];
    if (!root || !root.children) return out;
    for (var i = 0; i < root.children.length; i++) {
      var c = root.children[i];
      if (c && c.classList && c.classList.contains("sort-item")) out.push(c);
    }
    return out;
  }
  function sortableIdList(root) {
    return sortableItems(root).map(function (it) { return it.getAttribute("data-sort-id") || ""; });
  }
  /* 놓인 순서(아이디 배열)를 장부에 저장한다 — DOM 낙하(applySortableDrop)와 스모크 테스트가 같이 쓴다 */
  function applySortableOrder(kind, ids) {
    if (kind === "nav") {
      saveNavOrder(ids || []);
      applyNavOrder();
      return NAV_ORDER.slice();
    }
    if (kind === "home-sec" || kind === "home-quick") {
      var cfg = homeCfg();
      var key = kind === "home-sec" ? "sections" : "quick";
      var byId = {};
      cfg[key].forEach(function (x) { byId[x.id] = x; });
      var next = [];
      (ids || []).forEach(function (id) { if (byId[id] && next.indexOf(byId[id]) < 0) next.push(byId[id]); });
      cfg[key].forEach(function (x) { if (next.indexOf(x) < 0) next.push(x); });
      cfg[key] = next;
      saveHomeCfg(cfg);
      return cfg[key].map(function (x) { return x.id; });
    }
    return [];
  }
  /* 손을 놓았을 때 — 바뀐 DOM 순서를 읽어 저장하고 번호만 제자리에서 다시 매긴다 */
  function applySortableDrop(root) {
    var kind = root ? root.getAttribute("data-sortable") : "";
    var ids = sortableIdList(root);
    if (kind === "nav") {
      applySortableOrder("nav", ids);
      $$(".nav-ord-row", root).forEach(function (row, i) {
        var n = $(".nav-ord-num", row);
        if (n) n.textContent = String(i + 1);
      });
      return true;
    }
    if (kind === "home-sec" || kind === "home-quick") {
      applySortableOrder(kind, ids);
      if (kind === "home-sec") {
        $$(".hm-ed-card.sort-item", root).forEach(function (card, i) {
          var n = $(".hm-ed-num", card);
          if (n) n.textContent = String(i + 1);
        });
      }
      return true;
    }
    return true; /* pp·gp·ip·mb — 기존 [저장] 버튼이 DOM 순서를 그대로 읽는다 */
  }
  function dndStart(handle, e) {
    if (DND) return;
    var root = handle.closest ? handle.closest("[data-sortable]") : null;
    if (!root) return;
    var item = handle.closest ? handle.closest(".sort-item") : null;
    if (!item || item.parentNode !== root) return;
    var items = sortableItems(root);
    if (items.length < 2) return;
    var srcIdx = items.indexOf(item);
    if (srcIdx < 0) return;
    var rect = item.getBoundingClientRect();
    var py = Number(e.clientY) || 0, px = Number(e.clientX) || 0;
    /* 포인터를 따라오는 복사본(고스트) — 원래 줄은 .dnd-src 로 자리를 비워 둔다 */
    var ghost = item.cloneNode(true);
    ghost.className = item.className + " dnd-ghost";
    if (ghost.removeAttribute) ghost.removeAttribute("id");
    $$("[id]", ghost).forEach(function (n) { if (n.removeAttribute) n.removeAttribute("id"); });
    var oIn = $$("input, select, textarea", item), gIn = $$("input, select, textarea", ghost);
    for (var gi = 0; gi < gIn.length && gi < oIn.length; gi++) { try { gIn[gi].value = oIn[gi].value; } catch (err) { } }
    ghost.style.position = "fixed";
    ghost.style.left = rect.left + "px";
    ghost.style.top = rect.top + "px";
    ghost.style.width = rect.width + "px";
    ghost.style.margin = "0";
    ghost.style.zIndex = "9999";
    ghost.style.pointerEvents = "none";
    if (ghost.setAttribute) ghost.setAttribute("aria-hidden", "true");
    document.body.appendChild(ghost);
    var line = document.createElement("div");
    line.className = "dnd-line";
    line.hidden = true;
    document.body.appendChild(line);
    item.classList.add("dnd-src");
    if (document.body.classList) document.body.classList.add("is-dnd");
    DND = {
      root: root, item: item, handle: handle, pointerId: (e.pointerId == null ? null : e.pointerId),
      ghost: ghost, line: line, srcIdx: srcIdx, gap: srcIdx, finalIdx: srcIdx,
      grabX: px - rect.left, grabY: py - rect.top, lastY: py, lastX: px,
      timer: setInterval(dndAutoScroll, 60)
    };
    try { if (handle.setPointerCapture && e.pointerId != null) handle.setPointerCapture(e.pointerId); } catch (err) { }
  }
  /* 지금 포인터 높이에서 놓으면 끼어들 자리(gap)를 구하고 민트 강조선을 그 자리에 그린다 */
  function dndPlaceLine() {
    if (!DND) return;
    var root = DND.root, src = DND.item;
    var items = sortableItems(root), n = items.length;
    if (!n) return;
    var y = DND.lastY, gap = n;
    for (var i = 0; i < n; i++) {
      if (items[i] === src) continue;
      var r = items[i].getBoundingClientRect();
      if (y < r.top + r.height / 2) { gap = i; break; }
    }
    var finalIdx = gap > DND.srcIdx ? gap - 1 : gap;
    DND.gap = gap;
    DND.finalIdx = finalIdx;
    var line = DND.line;
    if (!line) return;
    if (finalIdx === DND.srcIdx) { line.hidden = true; if (line.classList) line.classList.remove("on"); return; }
    var rr = root.getBoundingClientRect();
    var ly;
    if (gap >= n) ly = items[n - 1].getBoundingClientRect().bottom + 2;
    else ly = items[gap].getBoundingClientRect().top - 2;
    line.hidden = false;
    if (line.classList) line.classList.add("on");
    line.style.left = Math.max(4, rr.left - 2) + "px";
    line.style.top = ly + "px";
    line.style.width = Math.max(20, rr.width) + "px";
  }
  function dndMove(e) {
    if (!DND) return;
    if (DND.pointerId != null && e.pointerId != null && e.pointerId !== DND.pointerId) return;
    var y = Number(e.clientY) || 0, x = Number(e.clientX) || 0;
    DND.lastY = y; DND.lastX = x;
    DND.ghost.style.top = (y - DND.grabY) + "px";
    DND.ghost.style.left = (x - DND.grabX) + "px";
    dndPlaceLine();
  }
  /* 스크롤 영역(.pp-scroll)이나 창 가장자리에 닿으면 끄는 동안 자동으로 올린다 */
  function dndAutoScroll() {
    if (!DND) return;
    var root = DND.root, moved = false;
    var rr = root.getBoundingClientRect ? root.getBoundingClientRect() : null;
    if (rr && root.scrollHeight > root.clientHeight + 2) {
      if (DND.lastY < rr.top + 28 && DND.lastY > rr.top - 40) { root.scrollTop -= 14; moved = true; }
      else if (DND.lastY > rr.bottom - 28 && DND.lastY < rr.bottom + 40) { root.scrollTop += 14; moved = true; }
    }
    if (window.innerHeight) {
      if (DND.lastY < 36) { window.scrollBy(0, -12); moved = true; }
      else if (DND.lastY > window.innerHeight - 36) { window.scrollBy(0, 12); moved = true; }
    }
    if (moved) dndPlaceLine();
  }
  function dndEnd(commit) {
    if (!DND) return false;
    var d = DND;
    DND = null;
    try { if (d.timer) clearInterval(d.timer); } catch (err) { }
    try {
      if (d.handle.releasePointerCapture && d.pointerId != null && d.handle.hasPointerCapture && d.handle.hasPointerCapture(d.pointerId)) d.handle.releasePointerCapture(d.pointerId);
    } catch (err) { }
    if (d.ghost && d.ghost.parentNode) d.ghost.parentNode.removeChild(d.ghost);
    if (d.line && d.line.parentNode) d.line.parentNode.removeChild(d.line);
    if (d.item && d.item.classList) d.item.classList.remove("dnd-src");
    if (document.body.classList) document.body.classList.remove("is-dnd");
    var changed = false;
    if (commit && typeof d.finalIdx === "number" && d.finalIdx !== d.srcIdx) {
      var items = sortableItems(d.root);
      var ref = d.gap < items.length ? items[d.gap] : null;
      if (ref && ref !== d.item) d.root.insertBefore(d.item, ref);
      else d.root.appendChild(d.item);
      changed = true;
    }
    if (changed) applySortableDrop(d.root);
    return changed;
  }
  document.addEventListener("pointerdown", function (e) {
    var hd = e.target && e.target.closest ? e.target.closest(".dnd-handle") : null;
    if (!hd) return;
    if (e.pointerType === "mouse" && e.button != null && e.button !== 0) return;
    if (e.preventDefault) e.preventDefault(); /* 글자 선택 · 터치 스크롤 막기 (손잡이는 touch-action:none) */
    dndStart(hd, e);
  });
  window.addEventListener("pointermove", function (e) { if (DND) { if (e.preventDefault) e.preventDefault(); dndMove(e); } }, { passive: false });
  window.addEventListener("pointerup", function (e) {
    if (!DND) return;
    if (DND.pointerId != null && e.pointerId != null && e.pointerId !== DND.pointerId) return;
    dndEnd(true);
  });
  window.addEventListener("pointercancel", function (e) {
    if (!DND) return;
    if (DND.pointerId != null && e.pointerId != null && e.pointerId !== DND.pointerId) return;
    dndEnd(false);
  });
  document.addEventListener("keydown", function (e) {
    if (DND && (e.key === "Escape" || e.key === "Esc")) { if (e.preventDefault) e.preventDefault(); dndEnd(false); }
  });

  var S = loadData();
  var SET = loadSettings();
  var SUP = loadSupLocal();
  var ORD = loadOrders(); /* v123: 발주 기록 — 이 기기 localStorage (ymbike.ops.orders.v1) */
  migrateStockState(); /* v53: 예전 버전에서 꼬인 재고 조정(delta)을 한 번 비운다 */
  initTires(); /* v95: 타이어 재고 — 처음 한 번만 기본 규격 10개 씨앗값을 채운다 */
  initFoldTires(); /* v110: 폴드타이어 — 처음 한 번만 실사 33종(100개) 씨앗값을 채운다 */
  initShoes(); /* v112: 슈즈 — 처음 한 번만 실사 93종(96켤레) 씨앗값을 채운다 */

  var UI = {
    tab: "home",
    chart: "sales",
    /* v54: sheet = 하단 '정비 내역' 패널 펼침, form = 위 '정비 접수' 폼 펼침, panelPage = 패널 더 보기 */
    repair: { q: "", status: "", brand: "", sort: "new", page: 1, range: "all", sheet: false, form: true, panelPage: 1 },
    /* v92: 판매 등록도 정비와 같은 하단 '판매 내역' 접기/펼치기 — sheet = 판매 내역 펼침, form = 판매 등록 폼 펼침 */
    sale: { q: "", status: "", brand: "", sort: "new", page: 1, range: "all", sheet: false, form: true },
    saleInline: { q: "", page: 1 }, /* v78: 판매 등록 화면 왼쪽 아래 '판매 내역' 패널 검색어·페이지 */
    stock: { q: "", cat: "", brand: "", loc: "", inch: "", status: "in", sel: null, sort: "kind", page: 1 },
    tire: { shortOnly: false, q: "", group: "", collapsed: {}, minEdit: "", bulkOpen: false, bulkTarget: "", bulkMin: "", detail: "" }, /* v95: 타이어 — 부족만 보기 · v99: 검색어 · 인치 그룹 · 접힌 그룹 · v100: 인라인 기준 수정 중인 키 · v101: 일괄 설정 모달 상태 · v115: 상세 모달 키 */
    foldTire: { shortOnly: false, q: "", group: "", collapsed: {}, minEdit: "", bulkOpen: false, bulkTarget: "", bulkMin: "", detail: "" }, /* v110: 폴드타이어 — 클린쳐타이어와 완전히 분리된 화면 상태 · v115: 상세 모달 키 */
    shoe: { q: "", group: "", collapsed: {}, detail: "" }, /* v112: 슈즈 — 브랜드별 카드 · 검색어 · 브랜드 칩 · 접힘. 타이어와 완전히 분리 · v115: 상세 모달 키 */
    sup: { q: "", cat: "", add: false, edit: null }, /* 수입사·거래처 검색·분류·추가 폼 (v45) · 수정 중인 거래처 id (v48) */
    /* v123: 발주 기록 — 검색·필터·페이지·상세 모달 키 · 왼쪽 빠른 기입 폼 상태(기입 중인 값도 여기 두어 다시 그려도 남는다) */
    orders: { q: "", month: "", type: "", supplier: "", notArrived: false, page: 1, detail: "",
      form: { date: K.today(), supplier: "", custom: "", type: "", item: "", qty: 1, price: "", memo: "", status: "발주완료", editId: null } },
    task: { group: "", who: "" },
    consent: { q: "", filter: "", sort: "new", page: 1 },
    stats: { preset: "month", start: "", end: "", excludeCancel: false, view: "cal", month: "", day: "", payFilter: "all" },
    cust: { q: "", filter: "all", sort: "recent" },
    homeEdit: false,
    salePct: null,           /* 판매 등록 — 지금 켜 둔 할인율(%) 칩. null 이면 직접 적은 금액 */
    lastMoney: null
  };
  UI.stats.month = K.monthKey(K.today());
  UI.stock.tab = "bike"; /* v112: 재고조정 상단 탭 — bike(자전거) 기본 | tire(클린쳐타이어) | fold(폴드타이어) | shoes(슈즈) */

  function loadData() {
    var base = { repairs: [], sales: [], tasks: [], stock: {}, stockPending: {}, stockLog: [], status: {}, done: {}, edits: [], patches: {}, att: {}, tires: [], tireInit: false, foldTires: [], foldTireInit: false, shoes: [], shoesInit: false };
    try {
      var raw = localStorage.getItem(DKEY);
      if (raw) {
        var o = JSON.parse(raw);
        base.repairs = o.repairs || [];
        base.sales = o.sales || [];
        base.tasks = o.tasks || [];
        base.stock = o.stock || {};
        base.stockPending = o.stockPending || {};
        base.stockLog = o.stockLog || []; /* 재고 변경 이력 (v36) — 이 기기에 바로 저장 */
        base.status = o.status || {};
        base.done = o.done || {};
        base.edits = o.edits || [];       /* 시트 행에 대한 대기 중 수정 (action:"update") */
        base.patches = o.patches || {};   /* 시트 연결 전(내장 데이터) 기록에 대한 이 기기 수정 */
        base.att = o.att || {};                         /* 출퇴근 — 이 기기 localStorage 에만 저장 (시트 연동 없음) */
        base.stockVer = o.stockVer || 0;               /* v53: 재고 조정 상태 방식 버전 */
        base.tires = Array.isArray(o.tires) ? o.tires : []; /* v95: 타이어 재고 목록 */
        base.tireInit = !!o.tireInit;                  /* v95: 기본 규격 10개 씨앗값을 이미 채웠는지 */
        base.foldTires = Array.isArray(o.foldTires) ? o.foldTires : []; /* v110: 폴드타이어 목록 (기존 기기에 없으면 빈 배열로 시작) */
        base.foldTireInit = !!o.foldTireInit;          /* v110: 폴드타이어 실사 씨앗값을 이미 채웠는지 */
        base.shoes = Array.isArray(o.shoes) ? o.shoes : []; /* v112: 슈즈 목록 (기존 기기에 없으면 빈 배열로 시작) */
        base.shoesInit = !!o.shoesInit;                /* v112: 슈즈 실사 씨앗값을 이미 채웠는지 */
      }
    } catch (e) { /* 저장소를 못 쓰면 메모리로만 동작 */ }
    return base;
  }
  function saveData() {
    try { localStorage.setItem(DKEY, JSON.stringify(S)); } catch (e) { }
  }
  /* v53: 예전 버전은 시트에 이미 반영된 재고 조정(delta)을 지우지 않았다.
     그래서 시트를 새로 받을 때마다 같은 조정이 기준값 위에 한 번 더 얹혀(예: 시트 1층 1인데 앱은 0)
     앱과 시트 숫자가 어긋났다. 이제 delta 는 '시트에 아직 못 올린 조정'일 때만 남기므로,
     한 번 비우고 시트 값 기준으로 다시 시작한다. */
  var STOCK_STATE_VER = 3;
  function migrateStockState() {
    if (Number(S.stockVer) >= STOCK_STATE_VER) return;
    S.stock = {};
    S.stockPending = {};
    if (S.stockLog) S.stockLog.forEach(function (l) { if (l.synced === false) l.synced = true; });
    S.stockVer = STOCK_STATE_VER;
    saveData();
  }
  /* v98: 타이어 재고 기본값 — 시트 '타이어재고' 실사 55종(총 274개)을 씨앗값으로 쓴다.
     · 이 기기에 타이어 목록을 한 번도 채우지 않았을 때만 넣는다. 사용자가 모두 지운 뒤에는 다시 채우지 않는다.
     · v97 까지 쓰던 빈 기본 씨앗 10줄(브랜드 빈값 · 수량 0 · 메모 빈값 · 대기/행 없음)만 그대로 남아 있는 기기는
       실사 55종으로 한 번 갈아 끼운다(K.tireIsOldSeed). 사용자가 고치거나 추가한 데이터, 시트에서 받은 목록은 건드리지 않는다.
     · v95/v96 형식(크기 · 종류 · 최소수량 · 가격)으로 저장된 목록은 브랜드 · 규격 · 수량 · 메모 4칸으로 한 번 옮긴다. */
  function initTires() {
    if (Array.isArray(S.tires)) {
      var mig = K.tireMigrate(S.tires);
      if (mig.changed) { S.tires = mig.list; saveData(); }
    }
    if (K.tireIsOldSeed(S.tires)) { S.tires = K.tireSeed(); S.tireInit = true; saveData(); }
    if (S.tireInit) { if (!Array.isArray(S.tires)) S.tires = []; return; }
    if (!Array.isArray(S.tires)) S.tires = [];
    if (!S.tires.length) S.tires = K.tireSeed();
    S.tireInit = true;
    saveData();
  }
  /* v110: 폴드타이어 기본값 — 시트 '폴드타이어' 실사 33종(100개)을 씨앗값으로 쓴다.
     · 이 기기에 폴드타이어를 한 번도 채우지 않았으면(foldTireInit=false) 넣는다. 사용자가 다 지운 뒤에는 다시 채우지 않는다.
     · 기존 저장소에 foldTires 가 없어도 안전하게 빈 배열에서 시작하고, 클린쳐타이어(S.tires)는 건드리지 않는다. */
  function initFoldTires() {
    if (!Array.isArray(S.foldTires)) S.foldTires = [];
    if (S.foldTireInit) return;
    if (!S.foldTires.length) S.foldTires = K.foldTireSeed();
    S.foldTireInit = true;
    saveData();
  }
  /* v112: 슈즈 기본값 — 시트 '슈즈' 확정 실사 93종(96켤레)을 씨앗값으로 쓴다.
     · 한 번도 채우지 않았으면(shoesInit=false) 넣는다. 사용자가 다 지운 뒤에는 다시 채우지 않는다.
     · 클린쳐타이어(S.tires)·폴드타이어(S.foldTires)는 건드리지 않는다. */
  function initShoes() {
    if (!Array.isArray(S.shoes)) S.shoes = [];
    var dirty = false;
    if (!S.shoesInit) {
      if (!S.shoes.length) S.shoes = K.shoesSeed();
      S.shoesInit = true;
      dirty = true;
    }
    /* v115: 예전 기기에 저장된 7칸 슈즈에 씨앗 소비자가·가격비고를 조용히 채운다 */
    if (K.shoeFillPrices(S.shoes)) dirty = true;
    if (dirty) saveData();
  }
  function loadSettings() {
    var o = { pin: (CFG.lock && CFG.lock.demoPin) || "", lock: !!(CFG.lock && CFG.lock.enabled), sheetUrl: CFG.sheetApiUrl || "", sheetToken: CFG.sheetToken || "", moneyBtns: {}, staff: (DEF && DEF.staff) || "고상일", lastSync: "", fontScale: 1, partPrices: {}, partOrder: [], itemPresets: null };
    o.goodsPrices = {}; o.goodsOrder = []; /* v92: 판매 등록 '용품 판매' 단가·순서 (기본값은 아래 config.js 에서) */
    /* 부품 단가 기본값 (config.js) */
    var defPP = CFG.partPrices || {};
    for (var pk in defPP) if (defPP.hasOwnProperty(pk)) o.partPrices[pk] = defPP[pk];
    /* v92: 판매 등록 '용품 판매' 기본 단가 (config.js) */
    var defGP = CFG.goodsPrices || {};
    for (var gk in defGP) if (defGP.hasOwnProperty(gk)) o.goodsPrices[gk] = defGP[gk];
    try {
      var raw = localStorage.getItem(SKEY);
      if (raw) {
        var v = JSON.parse(raw);
        for (var k in v) if (v.hasOwnProperty(k)) o[k] = v[k];
      }
    } catch (e) { }
    if (!o.partPrices || typeof o.partPrices !== "object") o.partPrices = {};
    if (!o.moneyBtns || typeof o.moneyBtns !== "object") o.moneyBtns = {}; /* v79: 화면별 금액 버튼·할인율 (repair·sale) */
    /* v49: 부품 순서 — 저장된 partOrder 를 먼저 두고, 거기 없는 부품은 뒤에 붙인다.
       단가 객체의 키 순서도 같이 맞춰 두어 어디서 읽어도 같은 순서가 나오게 한다. */
    if (!Array.isArray(o.partOrder)) o.partOrder = [];
    o.partOrder = K.partOrderNames(o.partPrices, o.partOrder);
    o.partPrices = K.orderPartPrices(o.partPrices, o.partOrder);
    /* v92: 용품 단가·순서도 partPrices 와 같은 방식으로 정리 */
    if (!o.goodsPrices || typeof o.goodsPrices !== "object") o.goodsPrices = {};
    if (!Array.isArray(o.goodsOrder)) o.goodsOrder = [];
    o.goodsOrder = K.partOrderNames(o.goodsPrices, o.goodsOrder);
    o.goodsPrices = K.orderPartPrices(o.goodsPrices, o.goodsOrder);
    /* 이 기기에 빈 주소가 저장돼 있어도 config.js 의 연동 주소를 따라간다 */
    if (!o.sheetUrl && CFG.sheetApiUrl) o.sheetUrl = CFG.sheetApiUrl;
    if (!o.sheetToken && CFG.sheetToken) o.sheetToken = CFG.sheetToken;
    /* 예전에 주소 뒤에 ?token= 을 붙여 저장해 둔 경우 → 주소와 토큰을 나눠 둔다 */
    var cut = splitSheetUrl(o.sheetUrl);
    if (cut.token) o.sheetToken = cut.token;
    if (cut.url !== o.sheetUrl) o.sheetUrl = cut.url;
    return o;
  }
  function saveSettings() {
    try { localStorage.setItem(SKEY, JSON.stringify(SET)); } catch (e) { }
  }

  /* ---------------------------------------------------------- 수입사·거래처 (v45 → v48 → v122)
     기본 목록은 config.js 의 suppliers(공개 업체명·메모·주소만).
     이 기기에서 추가한 거래처(custom), 기본 목록에서 뺀 것(hidden),
     기본 거래처의 셀프 수정·★ 즐겨찾기 지정(edits)은 localStorage 에만 저장한다.
     v122: ★ 즐겨찾기를 반반 두 묶음으로 나눈다 — fav: "bike"(★ 자전거 수입사 · 기본 8곳) ·
           fav: "parts"(★ 부품 · 용품 수입사 · 기본 5곳) · ""(그 외 거래처).
     예전(v48~v121) main: true/false 저장값은 fav("bike"/"")로 옮겨 읽는다. */
  var SUP_MAIN_KEY = "__main"; /* 분류 드롭다운 — ★ 즐겨찾기만 보기 */
  var SUP_MAIN_LABEL = "★ 즐겨찾기";
  var SUP_FAV_LABEL = { bike: "자전거 수입사", parts: "부품 · 용품 수입사" };
  function supFavKey(v) { return (v === "bike" || v === "parts") ? v : ""; }
  /* 분류로 즐겨찾기 묶음을 자동 분류 — 제조·완성차 → 자전거, 부품·도매·의류·용품 → 부품·용품 (v122) */
  function supFavAuto(cat, blank) {
    if (cat === "제조·완성차") return "bike";
    if (cat === "부품·도매" || cat === "의류·용품·캐리어") return "parts";
    return blank ? "" : "bike";
  }
  function loadSupLocal() {
    var o = { custom: [], hidden: [], edits: {} };
    try {
      var raw = localStorage.getItem(SUPKEY);
      if (raw) {
        var v = JSON.parse(raw) || {};
        if (Array.isArray(v.custom)) {
          o.custom = v.custom.filter(function (s) { return s && s.name && s.url; }).map(function (s, i) {
            return {
              id: String(s.id || ("c" + i + Date.now().toString(36))),
              name: String(s.name), memo: String(s.memo || ""),
              cat: String(s.cat || "기타"), url: String(s.url),
              fav: supFavKey(s.fav) || (s.main ? "bike" : "")
            };
          });
        }
        if (Array.isArray(v.hidden)) o.hidden = v.hidden.map(String);
        if (v.edits && typeof v.edits === "object" && !Array.isArray(v.edits)) {
          Object.keys(v.edits).forEach(function (id) {
            var e = v.edits[id];
            if (!e || typeof e !== "object") return;
            var c = {};
            if (typeof e.name === "string" && e.name) c.name = e.name;
            if (typeof e.memo === "string") c.memo = e.memo;
            if (typeof e.cat === "string" && e.cat) c.cat = e.cat;
            if (typeof e.url === "string" && e.url) c.url = e.url;
            if (typeof e.fav === "string") c.fav = supFavKey(e.fav);
            else if (typeof e.main === "boolean") c.fav = e.main ? "bike" : ""; /* v48~v121 저장값 이전 */
            if (Object.keys(c).length) o.edits[id] = c;
          });
        }
      }
    } catch (e) { }
    return o;
  }
  function saveSupLocal() {
    try { localStorage.setItem(SUPKEY, JSON.stringify(SUP)); } catch (e) { }
  }
  function supHasLocalChange() {
    return !!(SUP.custom.length || SUP.hidden.length || Object.keys(SUP.edits || {}).length);
  }
  var SUP_CATS = ["수입·유통", "제조·완성차", "전기·모빌리티", "부품·도매", "의류·용품·캐리어", "기타"];
  function supCatRank(cat) {
    var i = SUP_CATS.indexOf(cat || "기타");
    return i < 0 ? SUP_CATS.length : i;
  }
  /* v49: 거래처는 분류와 상관없이 가나다순 (분류는 드롭다운 필터와 행 안의 분류 배지로 구분) */
  function supNameCompare(a, b) {
    var na = String(a.name || ""), nb = String(b.name || "");
    try { return na.localeCompare(nb, "ko"); } catch (e) { return na < nb ? -1 : na > nb ? 1 : 0; }
  }
  function supCompare(a, b) { return supNameCompare(a, b); }
  /* ★ 주수입사 그룹은 분류와 상관없이 가나다순 (v48) */
  function supMainCompare(a, b) { return supNameCompare(a, b); }
  function defaultSuppliers() {
    var list = CFG.suppliers || [], out = [];
    for (var i = 0; i < list.length; i++) {
      var s = list[i] || {};
      out.push({ id: s.id || ("d" + i), name: s.name || "", memo: s.memo || "", cat: s.cat || "기타", url: s.url || "", fav: supFavKey(s.fav), builtin: true });
    }
    return out;
  }
  function supplierList() {
    var out = [];
    defaultSuppliers().forEach(function (s) {
      if (SUP.hidden.indexOf(s.id) >= 0) return;
      var e = (SUP.edits && SUP.edits[s.id]) || null; /* 이 기기에서 고친 값 (v48) */
      if (e) {
        if (typeof e.name === "string" && e.name) s.name = e.name;
        if (typeof e.memo === "string") s.memo = e.memo;
        if (typeof e.cat === "string" && e.cat) s.cat = e.cat;
        if (typeof e.url === "string" && e.url) s.url = e.url;
        if (typeof e.fav === "string") s.fav = supFavKey(e.fav);
        s.edited = true;
      }
      out.push(s);
    });
    (SUP.custom || []).forEach(function (s) {
      out.push({ id: s.id, name: s.name, memo: s.memo || "", cat: s.cat || "기타", url: s.url, fav: supFavKey(s.fav), custom: true });
    });
    return out.sort(supCompare);
  }
  function supplierHost(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url; }
  }
  function supplierFiltered() {
    var list = supplierList();
    var q = (UI.sup.q || "").trim();
    if (q) list = K.search(list, q, ["name", "memo", "url", "cat"]);
    if (UI.sup.cat === SUP_MAIN_KEY) list = list.filter(function (s) { return !!s.fav; });
    else if (UI.sup.cat) list = list.filter(function (s) { return s.cat === UI.sup.cat; });
    return list;
  }
  function supUrlOk(raw) {
    var valid = false;
    try { var u = new URL(raw); valid = !!u.hostname && u.hostname.indexOf(".") > 0; } catch (e) { }
    return valid;
  }
  function addSupplier() {
    var name = (el("supName").value || "").trim();
    var raw = (el("supUrl").value || "").trim();
    var memo = (el("supMemo").value || "").trim();
    var cat = (el("supCat").value || "기타").trim() || "기타";
    if (!name) { toast("거래처 이름을 적어 주세요", true); el("supName").focus(); return; }
    if (!raw) { toast("사이트 주소를 적어 주세요", true); el("supUrl").focus(); return; }
    if (!/^https?:\/\//i.test(raw)) raw = "https://" + raw;
    if (!supUrlOk(raw)) { toast("주소를 확인해 주세요 (예: https://example.com)", true); el("supUrl").focus(); return; }
    var fav = supFavKey(el("supAddFav") ? el("supAddFav").value : "");
    SUP.custom.push({ id: "c" + Date.now().toString(36), name: name, memo: memo, cat: cat, url: raw, fav: fav });
    saveSupLocal();
    UI.sup.add = false; UI.sup.q = ""; UI.sup.cat = ""; UI.sup.edit = null;
    render();
    toast(fav ? ("거래처를 추가했습니다 · " + name + " (★ " + SUP_FAV_LABEL[fav] + ")") : ("거래처를 추가했습니다 · " + name));
  }
  /* 기본 거래처 한 곳의 항목을 이 기기에서 덮어쓴다 — 기본값과 같아지면 덮어쓴 흔적을 지운다 (v48) */
  function supEditDefault(id, patch) {
    var raw = null, list = CFG.suppliers || [];
    for (var i = 0; i < list.length; i++) if ((list[i].id || "") === id) { raw = list[i]; break; }
    if (!raw) return false;
    var base = { name: raw.name || "", memo: raw.memo || "", cat: raw.cat || "기타", url: raw.url || "", fav: supFavKey(raw.fav) };
    var cur = SUP.edits[id] || {};
    Object.keys(patch).forEach(function (k) {
      if (patch[k] === base[k]) delete cur[k];
      else cur[k] = patch[k];
    });
    if (Object.keys(cur).length) SUP.edits[id] = cur; else delete SUP.edits[id];
    return true;
  }
  /* ★ / ☆ — 탭 한 번으로 즐겨찾기에 넣거나 뺀다 (v48 → v122 두 묶음)
     넣을 때는 분류로 묶음을 자동 선택한다 — 제조·완성차 → 자전거 수입사, 부품·도매·의류·용품 → 부품 · 용품 수입사, 그 밖은 자전거 수입사.
     다른 묶음으로 옮기려면 줄 오른쪽 ⇄ (supMove) 또는 수정 창의 즐겨찾기 선택. */
  function toggleSupplierFav(id) {
    var list = supplierList(), hit = null;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) { hit = list[i]; break; }
    if (!hit) return;
    var next = hit.fav ? "" : supFavAuto(hit.cat);
    if (hit.custom) {
      SUP.custom.forEach(function (s) { if (s.id === id) s.fav = next; });
    } else {
      supEditDefault(id, { fav: next });
    }
    saveSupLocal();
    paintSuppliers();
    toast(next ? ("★ " + SUP_FAV_LABEL[next] + "에 넣었습니다 · " + hit.name + " (⇄로 반대쪽 이동)") : ("즐겨찾기에서 뺐습니다 · " + hit.name));
  }
  /* ⇄ — 즐겨찾기 한 곳을 반대쪽 묶음(자전거 ↔ 부품 · 용품)으로 옮긴다 (v122) */
  function moveSupplierFav(id) {
    var list = supplierList(), hit = null;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) { hit = list[i]; break; }
    if (!hit || !hit.fav) return;
    var next = hit.fav === "bike" ? "parts" : "bike";
    if (hit.custom) {
      SUP.custom.forEach(function (s) { if (s.id === id) s.fav = next; });
    } else {
      supEditDefault(id, { fav: next });
    }
    saveSupLocal();
    paintSuppliers();
    toast("★ " + SUP_FAV_LABEL[next] + "로 옮겼습니다 · " + hit.name);
  }
  function startSupplierEdit(id) {
    UI.sup.edit = id;
    paintSuppliers();
  }
  /* 거래처 셀프 수정 저장 — 이름·주소·메모·분류·★ 즐겨찾기 묶음 (v48 → v122) */
  function saveSupplierEdit(id) {
    var nameEl = el("supEditName"), urlEl = el("supEditUrl"), memoEl = el("supEditMemo"), catEl = el("supEditCat"), favEl = el("supEditFav");
    if (!nameEl || !urlEl) return;
    var name = (nameEl.value || "").trim();
    var raw = (urlEl.value || "").trim();
    var memo = (memoEl && memoEl.value ? memoEl.value : "").trim();
    var cat = (catEl && catEl.value ? catEl.value : "기타").trim() || "기타";
    var fav = supFavKey(favEl && favEl.value ? favEl.value : "");
    if (!name) { toast("거래처 이름을 적어 주세요", true); nameEl.focus(); return; }
    if (!raw) { toast("사이트 주소를 적어 주세요", true); urlEl.focus(); return; }
    if (!/^https?:\/\//i.test(raw)) raw = "https://" + raw;
    if (!supUrlOk(raw)) { toast("주소를 확인해 주세요 (예: https://example.com)", true); urlEl.focus(); return; }
    var mine = null;
    (SUP.custom || []).forEach(function (s) { if (s.id === id) mine = s; });
    if (mine) {
      mine.name = name; mine.url = raw; mine.memo = memo; mine.cat = cat; mine.fav = fav;
    } else if (!supEditDefault(id, { name: name, url: raw, memo: memo, cat: cat, fav: fav })) {
      return;
    }
    saveSupLocal();
    UI.sup.edit = null;
    paintSuppliers();
    toast("거래처를 수정했습니다 · " + name);
  }
  function removeSupplier(id) {
    var list = supplierList(), hit = null;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) { hit = list[i]; break; }
    if (!hit) return;
    confirmAction({
      title: "거래처 목록에서 빼기",
      summary: hit.name,
      message: hit.custom ? "이 기기에서 추가한 거래처를 목록에서 뺍니다." : "기본 거래처를 이 기기 목록에서 숨깁니다.",
      note: "이 기기에만 적용되며 구글 시트는 바뀌지 않습니다.",
      okText: "빼기"
    }).then(function (ok) {
      if (!ok) return;
      var curList = supplierList(), cur = null;
      for (var j = 0; j < curList.length; j++) if (curList[j].id === id) { cur = curList[j]; break; }
      if (!cur) return;
      if (cur.custom) SUP.custom = SUP.custom.filter(function (s) { return s.id !== id; });
      else if (SUP.hidden.indexOf(id) < 0) SUP.hidden.push(id);
      if (UI.sup.edit === id) UI.sup.edit = null;
      saveSupLocal();
      paintSuppliers();
      toast("목록에서 뺐습니다 · " + cur.name);
    });
  }

  /* ---------------------------------------------------------- 시트 주소·잠금 토큰 */
  /* 붙여넣은 문자열에서 token= 을 떼어 주소와 토큰으로 나눈다 */
  function splitSheetUrl(raw) {
    var s = String(raw || "").trim();
    if (!s) return { url: "", token: "" };
    var m = /[?&]token=([^&#\s]*)/.exec(s);
    var token = "";
    if (m) {
      token = m[1];
      try { token = decodeURIComponent(token); } catch (e) { }
    }
    var url = s.replace(/([?&])token=[^&#\s]*/g, "").replace(/[?&]+$/, "");
    if (url.indexOf("?") < 0) url = url.replace("&", "?"); /* 남은 첫 & 를 ? 로 */
    if (url.charAt(url.length - 1) === "?") url = url.slice(0, -1);
    return { url: url, token: token };
  }
  function sheetConn() {
    var cut = splitSheetUrl(SET.sheetUrl);
    return { url: cut.url, token: cut.token || SET.sheetToken || "" };
  }
  function withToken(url, token) {
    if (!token) return url;
    return url + (url.indexOf("?") >= 0 ? "&" : "?") + "token=" + encodeURIComponent(token);
  }
  function maskToken(t) {
    t = String(t || "");
    return t ? "••••••••" + t.slice(-4) + " (" + t.length + "자)" : "";
  }

  /* ---------------------------------------------------------- 1. 기본 데이터 */
  function toObjs(cols, rows) {
    return (rows || []).map(function (r, i) {
      var o = {};
      for (var k = 0; k < cols.length; k++) o[cols[k]] = r[k];
      o.__i = i;
      return o;
    });
  }
  function keyed(list, prefix) {
    /* 시트에서 받은 행은 _row(시트 행 번호)로 키를 매긴다 — 다시 받아도 키가 그대로라
       상태·완료 표시가 다른 기록으로 옮겨가지 않는다. 내장 데이터는 예전처럼 __i 순번. */
    list.forEach(function (r) {
      var rn = K.rowOf(r);
      r.__key = rn !== null ? prefix + "r" + rn : prefix + r.__i;
    });
    return list;
  }

  var COLS = D.cols || {};
  /* 정비 접수 저장 시 시트가 자동으로 찍는 '타임스탬프' 열 — 예전 data.js 의 cols 에 없어도 읽는다 */
  if (COLS.repair && COLS.repair.indexOf("타임스탬프") < 0) COLS.repair.push("타임스탬프");
  var BASE = {
    repair: keyed(toObjs(COLS.repair || [], D.repair), "b"),
    sales: keyed(toObjs(COLS.sales || [], D.sales), "b"),
    inventory: keyed(toObjs(COLS.inventory || [], D.inventory), "b"),
    tasks: keyed(toObjs(COLS.tasks || [], D.tasks), "t"),
    consent: []
  };

  S.repairs.forEach(function (r) { if (!r.__key) r.__key = r.id || "r" + (r._ts || Date.now()); });
  S.sales.forEach(function (r) { if (!r.__key) r.__key = r.id || "s" + (r._ts || Date.now()); });
  S.tasks.forEach(function (r) { if (!r.__key) r.__key = r.id || "t" + (r._ts || Date.now()); });

  /* 지난번 시트 스냅샷(localStorage)이 있으면 0ms 에 그대로 그려 보여 준다 */
  loadSheetCache();
  /* 이 기기에 남은 수정(연결 전 내장 데이터 수정 · 아직 못 보낸 시트 수정)을 다시 입힌다 */
  applyLocalPatches();
  applyPendingEdits();

  var LOCS = K.LOCS;
  var REPAIR_STATUS = (SUG.statuses || ["접수중", "작업중", "부품대기", "출고대기", "출고완료"]).slice();
  if (REPAIR_STATUS.indexOf("취소") < 0) REPAIR_STATUS.push("취소");
  var SALE_STATUS = (SUG.saleStatuses || ["상담중", "계약완료", "입고대기", "출고대기", "출고완료"]).slice();
  if (SALE_STATUS.indexOf("취소") < 0) SALE_STATUS.push("취소");

  /* 주기업무 제목 사전 (자동완성용) */
  var TASK_TITLES = K.uniq(BASE.tasks.map(function (t) { return t.진행업무; })).filter(Boolean);

  function repairs() { return S.repairs.concat(BASE.repair); }
  function salesAll() { return S.sales.concat(BASE.sales); }
  function tasksAll() { return S.tasks.concat(BASE.tasks); }
  function invAll() { return BASE.inventory; }

  function mapRepairStatus(v) {
    var t = String(v || "").trim();
    if (t === "취소" || t.indexOf("취소") >= 0) return "취소";
    /* 앱에서 저장한 상태 글자 그대로 (시트에서 수정한 뒤 다시 받아도 같은 상태로 보이게) */
    if (t === "접수중" || t === "작업중" || t === "부품대기" || t === "출고대기" || t === "출고완료") return t;
    /* 시트 작업진행사항 드롭다운 표기 (statusToSheet 가 보내는 값 포함) */
    if (t.indexOf("7.출고/비용") === 0) return "출고대기";
    if (t.indexOf("7.출고") === 0 || t.indexOf("출고완료") >= 0 || t.indexOf("출고/인수완료") >= 0) return "출고완료";
    if (t.indexOf("6.통보") === 0 || t.indexOf("5.완결") === 0) return "출고대기";
    if (t.indexOf("4.정비중") >= 0) return "작업중";
    if (t.indexOf("4.정비대기") >= 0 || t.indexOf("4.정비/외주") >= 0 || t.indexOf("3.입고완료") === 0) return "부품대기";
    if (t.indexOf("2.") === 0) return "작업중";
    if (t.indexOf("1.") === 0) return "접수중";
    if (t.indexOf("부품대기") >= 0) return "부품대기";
    if (t.indexOf("출고대기") >= 0) return "출고대기";
    if (t.indexOf("작업중") >= 0 || t.indexOf("정비중") >= 0) return "작업중";
    if (t.indexOf("접수중") >= 0 || t.indexOf("접수") >= 0) return "접수중";
    return "출고완료";
  }
  function mapSaleStatus(v) {
    var t = String(v || "").trim();
    if (t === "취소" || t.indexOf("취소") >= 0) return "취소";
    if (t === "상담중" || t === "계약완료" || t === "입고대기" || t === "출고대기" || t === "출고완료") return t;
    if (t.indexOf("1.") === 0) return "상담중";
    if (t.indexOf("2.") === 0) return "계약완료";
    if (t.indexOf("3.") === 0 || t.indexOf("4.") === 0) return "입고대기";
    if (t.indexOf("5.") === 0 || t.indexOf("6.") === 0) return "출고대기";
    if (t.indexOf("7.출고/비용") === 0) return "출고대기";
    if (t.indexOf("계약완료") >= 0) return "계약완료";
    if (t.indexOf("상담중") >= 0) return "상담중";
    if (t.indexOf("입고대기") >= 0) return "입고대기";
    if (t.indexOf("출고대기") >= 0) return "출고대기";
    if (t.indexOf("출고완료") >= 0) return "출고완료";
    return "출고완료";
  }
  function repStatus(r) { return S.status[r.__key] || r.상태 || mapRepairStatus(r.작업진행사항); }
  function saleStatus(r) { return S.status[r.__key] || r.상태 || mapSaleStatus(r.구분); }
  function statusClass(s) {
    if (s === "접수중") return "s1";
    if (s === "작업중") return "s3";
    if (s === "부품대기") return "s2";
    if (s === "출고대기") return "s4";
    if (s === "상담중") return "s1";
    if (s === "계약완료") return "s3";
    if (s === "입고대기") return "s2";
    return "grey";
  }
  function repairAmount(r) { return K.repairAmountOf(r); }
  function saleAmount(r) { return K.saleAmountOf(r); }
  function saleRest(r) { return K.saleRestOf(r); }

  /* ---------------------------------------------------------- 1-2. 기록 수정 */
  var EDIT = null; /* { kind:"repair"|"sale"|"task", key, orig } 수정 모드 */

  function findRecord(kind, key) {
    var list = kind === "repair" ? repairs() : kind === "sale" ? salesAll() : tasksAll();
    for (var i = 0; i < list.length; i++) if (list[i].__key === key) return list[i];
    return null;
  }
  function isLocalRecord(kind, rec) {
    var arr = kind === "repair" ? S.repairs : kind === "sale" ? S.sales : S.tasks;
    return arr.indexOf(rec) >= 0;
  }
  /* 지금 BASE 가 시트에서 받은 행 번호(_row)를 갖고 있는지 — 있으면 recent 로 빠르게 합칠 수 있다 */
  function hasRowIndex() {
    return !!(BASE.repair.length && K.rowOf(BASE.repair[0]) !== null &&
      BASE.sales.length && K.rowOf(BASE.sales[0]) !== null &&
      BASE.tasks.length && K.rowOf(BASE.tasks[0]) !== null);
  }
  /* 시트 행에 대한 수정을 대기열(S.edits)에 넣는다. 같은 행의 이전 대기는 data만 합친다
     (expect 는 시트에 아직 남아 있는 첫 값 그대로 유지). */
  function queueEdit(kind, rec, data, expect) {
    var row = K.rowOf(rec);
    if (row === null) return false;
    if (!S.edits) S.edits = [];
    var prev = null;
    for (var i = 0; i < S.edits.length; i++) {
      if (S.edits[i].type === kind && Number(S.edits[i].row) === Number(row)) { prev = S.edits[i]; break; }
    }
    if (prev) {
      for (var k in data) if (data.hasOwnProperty(k)) prev.data[k] = data[k];
    } else {
      S.edits.push({ id: uid("e"), type: kind, row: row, data: data || {}, expect: expect || K.expectFields(kind, rec), at: Date.now() });
    }
    saveData();
    return true;
  }
  /* 시트 연결 전(내장 데이터) 기록 수정은 이 기기에만 patches 로 남긴다 */
  function saveLocalPatch(kind, rec, data) {
    if (!S.patches) S.patches = {};
    S.patches[kind + ":" + rec.__key] = data || {};
    saveData();
  }
  /* ---------------------------------------------------------- 1-3. 기록 실제 삭제 (v44)
     정비·판매 기록을 '취소' 상태로 두지 않고 지운다.
       · 아직 시트에 안 올라간 이 기기 기록(_row 없음) → 이 기기 목록에서만 지운다.
       · 시트에 있는 기록(_row 있음) → 서버가 고객명·모델명이 그대로인지 확인한 뒤 그 행을 지운다.
         성공하면 목록에서 빼고, 그 아래 행들의 _row·__key 를 하나씩 당긴다(행이 밀리지 않게).
       · 오프라인이거나 시트 연결이 없으면 지우지 않고 안내만 한다(시트와 어긋나는 삭제 방지). */
  var DELETING = {}; /* 같은 기록을 두 번 눌러 두 번 지우는 것을 막는 표시 */

  function localListOf(kind) {
    return kind === "repair" ? S.repairs : kind === "sale" ? S.sales : S.tasks;
  }
  function baseKeyOf(kind) {
    return kind === "repair" ? "repair" : kind === "sale" ? "sales" : "tasks";
  }
  function rowPrefixOf(kind) {
    return kind === "task" ? "t" : "b";
  }
  /* 시트 상태·완료 표시는 __key(시트 행 번호)로 매달려 있다 → 지운 행 아래 키를 하나 당긴다 */
  function remapRowKeys(kind, deletedRow) {
    var prefix = rowPrefixOf(kind);
    var del = Number(deletedRow);
    [S.status, S.done].forEach(function (m) {
      if (!m) return;
      Object.keys(m).map(function (k) {
        var hit = new RegExp("^" + prefix + "r(\\d+)$").exec(String(k));
        return { key: k, row: hit ? Number(hit[1]) : null };
      }).filter(function (x) { return x.row !== null; })
        .sort(function (a, b) { return a.row - b.row; }) /* 위에서부터 옮겨 키가 겹치지 않게 */
        .forEach(function (x) {
          if (x.row < del) return;
          var v = m[x.key];
          delete m[x.key];
          if (x.row > del) m[prefix + "r" + (x.row - 1)] = v;
        });
    });
  }
  /* 목록에서 지운다 — 이 기기 목록(S)과 시트 목록(BASE) 둘 다에서 빼고 행 번호를 당긴다 */
  function removeRecord(kind, rec, row) {
    var sl = localListOf(kind);
    var at = sl.indexOf(rec);
    if (at >= 0) sl.splice(at, 1);
    var rowNum = (row === null || row === undefined) ? null : Number(row);
    if (rowNum !== null) {
      var bk = baseKeyOf(kind);
      var fixed = K.afterDeleteRows(BASE[bk], rowNum, rowPrefixOf(kind));
      BASE[bk] = fixed.list;
      /* 아직 못 보낸 행 수정도 같은 행 번호를 쓴다 → 지운 행의 대기는 버리고 아래 행은 하나 당긴다 */
      if (S.edits && S.edits.length) {
        S.edits = S.edits.filter(function (e) {
          if (e.type !== kind) return true;
          var n = Number(e.row);
          if (n === rowNum) return false;
          if (n > rowNum) e.row = n - 1;
          return true;
        });
      }
      remapRowKeys(kind, rowNum);
    }
    delete S.status[rec.__key];
    delete S.done[rec.__key];
    saveData();
  }
  /* v54: 정비 접수 화면에서도 기록을 지울 수 있게 되었으니, 화면을 통째로 다시 그리지 않고
     목록·패널만 새로 그려 접수 폼에 적던 내용을 지킨다. */
  function refreshAfterRecordDelete() {
    if (UI.tab === "repair") {
      refreshRepairList();
      refreshRepairPanel();
      setCnt("repair", repairs().length);
      updateSync();
      return;
    }
    if (UI.tab === "sale") {
      /* v78: 판매 화면에서 상세 모달로 지우면 폼에 적던 내용을 지키고 목록·패널만 새로 그린다 */
      refreshSaleList();
      refreshPendingPanel();
      refreshSaleInline();
      setCnt("sale", salesAll().length);
      updateSync();
      return;
    }
    render();
  }
  function recordDeleteTitle(kind) {
    return kind === "repair" ? "정비 기록 삭제" : kind === "sale" ? "판매 기록 삭제" : "업무 기록 삭제";
  }
  function recordDeleteSummary(kind, rec) {
    var what;
    if (kind === "task") {
      what = String(rec.진행업무 || rec.내용 || "업무").trim() || "업무";
    } else {
      var name = String(rec.고객명 || "").trim() || "고객 미기재";
      var model = String(rec.모델명 || rec.접수내용 || rec.내용 || "").trim();
      what = name + (model ? " · " + model : "");
    }
    var dateRaw = kind === "repair" ? rec.접수일 : kind === "sale" ? rec.계약일 : (rec.마감일 || rec.시작일);
    var dateTxt = dateRaw ? K.dateText(dateRaw) : "";
    return dateTxt ? what + " · " + dateTxt : what;
  }
  /* 상세 창의 [삭제] — 커스텀 확인 모달 → (시트면) 서버 삭제 → 목록·행 번호 정리 */
  function deleteRecord(kind, key) {
    var rec = findRecord(kind, key);
    if (!rec) { toast("삭제할 기록을 찾지 못했습니다", true); return; }
    if (DELETING[key]) return;
    var row = K.rowOf(rec);
    var title = recordDeleteTitle(kind);
    var summary = recordDeleteSummary(kind, rec);

    if (row === null) {
      confirmAction({
        title: title,
        summary: summary,
        message: kind === "sale" ? "이 기기에 저장된 판매 기록을 삭제합니다. 차감된 재고는 원래 층으로 자동 복구됩니다." : "이 기기에 저장된 기록을 삭제합니다.",
        note: "아직 구글 시트에 올라가지 않은 기록입니다. 구글 시트는 바뀌지 않습니다.",
        okText: "삭제"
      }).then(function (ok) {
        if (!ok) return;
        var cur = findRecord(kind, key);
        if (!cur) { toast("삭제할 기록을 찾지 못했습니다", true); return; }
        var restoreNote = kind === "sale" ? restoreSaleStock(cur, "판매 삭제 복구") : "";
        removeRecord(kind, cur, null);
        saveData();
        closeSheet();
        refreshAfterRecordDelete();
        toast("삭제했습니다" + (restoreNote ? " · " + restoreNote : ""));
        if (restoreNote) autoPushPending("판매 삭제 · 재고 복구");
      });
      return;
    }

    var conn = sheetConn();
    if (!conn.url || !conn.token) {
      toast("시트 기록은 설정의 시트 주소·토큰이 있어야 지울 수 있습니다", true);
      return;
    }
    if (navigator.onLine === false) {
      toast("오프라인입니다 · 연결된 뒤에 지울 수 있습니다", true);
      return;
    }
    confirmAction({
      title: title,
      summary: summary,
      message: kind === "sale" ? "이 판매 기록을 삭제합니다. 차감된 재고는 원래 층으로 자동 복구됩니다." : "이 기록을 삭제합니다.",
      sheet: true,
      okText: "삭제"
    }).then(function (ok) {
      if (!ok) return;
      deleteRecordFromSheet(kind, key);
    });
  }
  /* 확인된 뒤 시트 행 삭제 — 확인 모달을 기다리는 동안 바뀌었을 수 있어 다시 찾아 검사한다 */
  function deleteRecordFromSheet(kind, key) {
    var rec = findRecord(kind, key);
    if (!rec) { toast("삭제할 기록을 찾지 못했습니다", true); return; }
    if (DELETING[key]) return;
    var row = K.rowOf(rec);
    if (row === null) { toast("시트 행 번호를 찾지 못했습니다 · 새로고침 후 다시 시도해 주세요", true); return; }
    var conn = sheetConn();
    if (!conn.url || !conn.token) {
      toast("시트 기록은 설정의 시트 주소·토큰이 있어야 지울 수 있습니다", true);
      return;
    }
    if (navigator.onLine === false) {
      toast("오프라인입니다 · 연결된 뒤에 지울 수 있습니다", true);
      return;
    }

    DELETING[key] = true;
    var body = K.deletePayload(kind, row, K.expectFields(kind, rec), conn.token || "");
    var postUrl = withToken(conn.url, conn.token);
    toast("시트에서 지우는 중…");
    pushChain = pushChain.then(function () {
      return fetch(postUrl, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify(body)
      }).then(function (res) { return res.json(); }).then(function (j) {
        delete DELETING[key];
        if (!j || j.ok === false) {
          var code = j && j.error;
          if (code === "row_mismatch" || code === "row_not_found") {
            /* 시트가 그새 바뀌었다 → 지우지 않고 시트 기준으로 다시 맞춘다 */
            toast("시트 내용이 바뀌어 지우지 않았습니다 · 최신으로 맞춘 뒤 다시 시도해 주세요", true);
            autoSyncFromSheet(true);
          } else {
            toast("삭제 실패 · " + ((j && (j.message || j.error)) || "시트 응답 오류"), true);
          }
          return;
        }
        /* v85: 차감된 판매를 지우면 기록된 층으로 재고를 한 번만 복구 */
        var delRestore = kind === "sale" ? restoreSaleStock(rec, "판매 삭제 복구") : "";
        if (delRestore) saveData();
        removeRecord(kind, rec, row);
        SET.lastSync = new Date().toTimeString().slice(0, 5);
        saveSettings();
        closeSheet();
        refreshAfterRecordDelete();
        updateSync();
        toast("삭제했습니다 · 시트에서도 지웠습니다" + (delRestore ? " · " + delRestore : ""));
        if (delRestore) autoPushPending("판매 삭제 · 재고 복구");
        /* 지운 행 아래가 하나씩 올라왔다 → 전체를 다시 받아 행 번호를 확실히 맞춘다 */
        return pullSheet(conn, true).then(function () {
          dropSynced();
          if (autoRenderSafe()) refreshAfterRecordDelete();
        }).catch(function () { /* 다음 동기화 때 맞춰진다 */ });
      }).catch(function (err) {
        delete DELETING[key];
        toast("삭제 실패 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true);
      });
    });
  }

  /* ---------------------------------------------------------- 1-4. 정비동의서 실제 삭제 (v65)
     시트 '정비동의서'의 한 행을 서버 확인(고객명=성명 · 전화번호=연락처) 뒤 지운다.
       · _row 가 없으면(시트 행 번호를 모르면) 지우지 않고 새로고침 후 다시 시도하라고 안내한다.
       · row_mismatch·row_not_found 면 지우지 않고 새로고침 후 다시 시도하라고 안내한다(로컬도 건드리지 않는다).
       · 성공하면 BASE.consent 에서 빼고 아래 행들의 _row·__key(cr{행})를 하나씩 당긴 뒤 건수·화면을 바로 갱신한다. */
  var CONSENT_DELETING = {};
  function removeConsentRecord(row) {
    var fixed = K.afterDeleteRows(BASE.consent || [], Number(row), "c");
    BASE.consent = prepConsent(fixed.list);
    /* 새 동의서 감지 기준(키 집합)도 같은 규칙으로 당긴다 — 지운 행 번호에 새 동의서가 들어와도 놓치지 않게 */
    if (consentWatch && consentWatch.baseline) {
      var b = {}, keys = Object.keys(consentWatch.baseline);
      for (var i = 0; i < keys.length; i++) {
        var k = keys[i], m = /^cr(\d+)$/.exec(k);
        if (!m) { b[k] = consentWatch.baseline[k]; continue; }
        var n = Number(m[1]);
        if (n === Number(row)) continue;
        if (n > Number(row)) n -= 1;
        b["cr" + n] = consentWatch.baseline[k];
      }
      consentWatch.baseline = b;
    }
    saveSheetCache();
  }
  function refreshAfterConsentDelete(returnCustKey) {
    paintConsentWidgets();
    var hubN = document.querySelector("[data-consent-hub]");
    if (hubN) hubN.textContent = consentCountText();
    if (UI.tab === "consent") refreshConsentList();
    /* v67: 통합조회에서 지웠다면 검색어·필터를 그대로 두고 고객 목록·건수를 바로 갱신한다.
       고객 상세를 열어 둔 상태였다면 남은 기록이 있을 때 그 상세를 갱신해 다시 보여 준다. */
    if (UI.tab === "customers") {
      refreshCustomerList();
      if (returnCustKey) {
        var still = custGroups().filter(function (x) { return x.key === returnCustKey; })[0];
        if (still) openCustomerDetail(returnCustKey);
      }
    }
  }
  function deleteConsent(key) {
    var r = (BASE.consent || []).filter(function (x) { return x.__key === key; })[0];
    if (!r) { toast("삭제할 동의서를 찾지 못했습니다", true); return; }
    if (CONSENT_DELETING[key]) return;
    var row = K.rowOf(r);
    if (row === null) {
      toast("시트 행 번호가 없어 지울 수 없습니다 · 새로고침 후 다시 시도해 주세요", true);
      return;
    }
    var name = String(r.고객명 || "").trim() || "이름 없음";
    var ph = String(r.전화번호 || "").trim();
    var dateTxt = r._pdate || "";
    var summary = [name, ph, dateTxt].filter(Boolean).join(" · ");
    var conn = sheetConn();
    if (!conn.url || !conn.token) {
      toast("시트 기록은 설정의 시트 주소·토큰이 있어야 지울 수 있습니다", true);
      return;
    }
    if (navigator.onLine === false) {
      toast("오프라인입니다 · 연결된 뒤에 지울 수 있습니다", true);
      return;
    }
    confirmAction({
      title: "정비동의서 삭제",
      summary: summary,
      message: "이 정비동의서를 삭제합니다.",
      sheet: true,
      okText: "삭제"
    }).then(function (ok) {
      if (!ok) return;
      deleteConsentFromSheet(key);
    });
  }
  function deleteConsentFromSheet(key) {
    var r = (BASE.consent || []).filter(function (x) { return x.__key === key; })[0];
    if (!r) { toast("삭제할 동의서를 찾지 못했습니다", true); return; }
    if (CONSENT_DELETING[key]) return;
    var row = K.rowOf(r);
    if (row === null) {
      toast("시트 행 번호가 없어 지울 수 없습니다 · 새로고침 후 다시 시도해 주세요", true);
      return;
    }
    var conn = sheetConn();
    if (!conn.url || !conn.token) {
      toast("시트 기록은 설정의 시트 주소·토큰이 있어야 지울 수 있습니다", true);
      return;
    }
    if (navigator.onLine === false) {
      toast("오프라인입니다 · 연결된 뒤에 지울 수 있습니다", true);
      return;
    }

    CONSENT_DELETING[key] = true;
    var body = K.deletePayload("consent", row, K.expectFields("consent", r), conn.token || "");
    var postUrl = withToken(conn.url, conn.token);
    toast("시트에서 지우는 중…");
    pushChain = pushChain.then(function () {
      return fetch(postUrl, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify(body)
      }).then(function (res) { return res.json(); }).then(function (j) {
        delete CONSENT_DELETING[key];
        if (!j || j.ok === false) {
          var code = j && j.error;
          if (code === "row_mismatch" || code === "row_not_found") {
            /* 시트가 그새 바뀌었다 → 지우지 않고 새로고침 안내 (로컬도 건드리지 않는다) */
            toast("시트 내용이 바뀌어 지우지 않았습니다 · 새로고침 후 다시 시도해 주세요", true);
          } else {
            toast("삭제 실패 · " + ((j && (j.message || j.error)) || "시트 응답 오류"), true);
          }
          return;
        }
        removeConsentRecord(row);
        SET.lastSync = new Date().toTimeString().slice(0, 5);
        saveSettings();
        var returnCust = UI.tab === "customers" ? CUST_OPEN_KEY : "";
        closeSheet();
        refreshAfterConsentDelete(returnCust);
        updateSync();
        toast("삭제했습니다 · 시트에서도 지웠습니다");
        /* 지운 행 아래가 하나씩 올라왔다 → 동의서 전체를 다시 받아 행 번호를 확정한다 */
        return pullConsentTab(conn, true).then(function () {
          if (consentWatch.baseline) consentWatch.baseline = K.consentKeySet(BASE.consent);
          saveSheetCache();
          paintConsentWidgets();
          if (UI.tab === "consent") refreshConsentList();
          if (UI.tab === "customers") {
            refreshCustomerList();
            if (!el("sheet").hidden && CUST_OPEN_KEY) openCustomerDetail(CUST_OPEN_KEY);
          }
        }).catch(function () { /* 다음 동기화 때 맞춰진다 */ });
      }).catch(function (err) {
        delete CONSENT_DELETING[key];
        toast("삭제 실패 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true);
      });
    });
  }

  function applyLocalPatches() {
    if (!S.patches) return;
    var types = { repair: BASE.repair, sale: BASE.sales, task: BASE.tasks };
    Object.keys(S.patches).forEach(function (pk) {
      var cut = pk.indexOf(":"), kind = pk.slice(0, cut), key = pk.slice(cut + 1);
      var list = types[kind]; if (!list) return;
      for (var i = 0; i < list.length; i++) {
        if (list[i].__key === key && K.rowOf(list[i]) === null) {
          var d = S.patches[pk];
          for (var k in d) if (d.hasOwnProperty(k)) list[i][k] = d[k];
          break;
        }
      }
    });
  }
  /* 받아 온 시트 행 위에 아직 못 보낸 수정(S.edits)을 다시 덮어 보여 준다 */
  function applyPendingEdits() {
    if (!S.edits || !S.edits.length) return;
    var types = { repair: BASE.repair, sale: BASE.sales, task: BASE.tasks };
    S.edits.forEach(function (op) {
      var list = types[op.type];
      if (list) K.applyRowPatch(list, op.row, op.data);
    });
  }
  function updateRecord(rec, fields) {
    for (var k in fields) if (fields.hasOwnProperty(k)) rec[k] = fields[k];
  }
  function snapshotRecord(r) {
    var o = {};
    for (var k in r) if (r.hasOwnProperty(k)) o[k] = r[k];
    return o;
  }
  /* 상태 칩 변경 — 로컬에만 남기지 않고 시트의 같은 행도 action:"update" 로 고친다 */
  function applyStatus(kind, key, v) {
    var rec = findRecord(kind, key);
    if (!rec) return;
    var field = K.statusField(kind, v);
    var orig = snapshotRecord(rec);
    var prevSt = kind === "sale" ? saleStatus(rec) : "";
    var data = { 상태: v };
    data[field.key] = field.value;
    var local = isLocalRecord(kind, rec);
    rec.상태 = v;
    rec[field.key] = field.value;
    /* v85: 판매 상태를 '취소'로 바꾸면 차감된 재고를 기록된 층으로 한 번만 복구한다 (진행메모에 복구 표시) */
    var restoreNote = "";
    if (kind === "sale" && v === "취소" && prevSt !== "취소") {
      restoreNote = restoreSaleStock(rec, "판매 취소 복구");
      if (restoreNote) {
        rec.진행메모 = [String(rec.진행메모 || "").trim(), restoreNote].filter(Boolean).join(" · ");
        data.진행메모 = rec.진행메모;
      }
    }
    var queued = false;
    if (K.rowOf(rec) !== null) {
      delete S.status[key]; /* 필드 값·시트가 기준이 되게 예전 로컬 덮어쓰기는 지운다 */
      if (!local || rec.synced) queued = queueEdit(kind, rec, data, K.expectFields(kind, orig));
    } else if (local) {
      delete S.status[key];
    } else {
      S.status[key] = v; /* 시트 연결 전 내장 데이터는 이 기기에만 */
    }
    saveData();
    updateSync();
    var msg = "상태 변경 · " + v + (restoreNote ? " · " + restoreNote : "");
    if (queued || pendingCount() > 0) autoPushPending(msg);
    else toast(msg);
  }
  /* 업무 완료 체크 토글 — 시트의 구분(1. 진행대기 / 3. 진행완료)을 고친다 */
  function toggleTask(key) {
    var t = findRecord("task", key);
    if (!t) return;
    var doneNow = !taskDone(t);
    var groups = SUG.taskGroups || ["1. 진행대기", "3. 진행완료"];
    var group = doneNow ? "3. 진행완료" : "1. 진행대기";
    for (var i = 0; i < groups.length; i++) {
      var g = String(groups[i] || "");
      if (doneNow && (g.indexOf("3.") === 0 || g.indexOf("완료") >= 0)) { group = g; break; }
      if (!doneNow && g.indexOf("완료") < 0) { group = g; break; }
    }
    var orig = snapshotRecord(t);
    var local = isLocalRecord("task", t);
    var queued = false;
    if (K.rowOf(t) !== null) {
      delete S.done[key];
      t.구분 = group;
      if (!local || t.synced) queued = queueEdit("task", t, { 구분: group }, K.expectFields("task", orig));
    } else if (local) {
      delete S.done[key];
      t.구분 = group;
    } else {
      S.done[key] = doneNow; /* 시트 연결 전 내장 데이터 */
      t.구분 = group;
    }
    saveData();
    updateSync();
    var title = String(t.진행업무 || "").replace(/\s+/g, " ").slice(0, 16);
    var msg = (doneNow ? "업무 완료 · " : "업무 완료 취소 · ") + title;
    if (queued || pendingCount() > 0) autoPushPending(msg);
    else toast(msg);
  }

  /* 수정 모드 열기 — 상세 시트의 [수정] 버튼 → 해당 입력 화면에 미리 채워 보여 준다 */
  function startEdit(kind, key) {
    var rec = findRecord(kind, key);
    if (!rec) { toast("수정할 기록을 찾지 못했습니다", true); return; }
    EDIT = { kind: kind, key: key, orig: snapshotRecord(rec), from: (UI.tab === "repair" && UI.repair.sheet) ? "panel" : "" };
    PREFILL.model = "";
    if (kind === "repair") { UI.repair.form = true; UI.repair.sheet = false; } /* v54: 수정은 접수 폼에서 */
    if (kind === "sale") { UI.sale.form = true; UI.sale.sheet = false; } /* v92: 판매 수정도 폼을 펴 둔다 */
    closeSheet();
    UI.tab = kind === "repair" ? "repair" : kind === "sale" ? "sale" : "task";
    if (location.hash !== "#/" + UI.tab) history.replaceState(null, "", "#/" + UI.tab);
    render();
    window.scrollTo(0, 0);
  }
  function cancelEdit() {
    var kind = EDIT ? EDIT.kind : "";
    var back = !!(EDIT && EDIT.from === "panel");
    EDIT = null;
    if (kind === "sale") { SALE_GOODS = []; paintGoodsTags(); } /* v102: 수정 취소 때 되살린 용품 태그 초기화 */
    if (kind === "repair") {
      if (back) backToRepairPanel(); else go("repair-list");
    } else if (kind === "sale") go("sale-list");
    else render();
    toast("수정을 취소했습니다");
  }
  /* v54: 하단 정비 내역 패널에서 연 수정은 저장·취소 뒤에도 그 패널로 돌아간다 */
  function backToRepairPanel() {
    UI.repair.sheet = true;
    if (repairAutoFold()) UI.repair.form = false;
    go("repair");
  }
  /* 수정 저장 뒤 마무리 — 폼을 비우고 목록으로 돌아가 시트로 보낸다 */
  function finishEdit(kind, form, msg, queued) {
    var backToPanel = !!(EDIT && EDIT.from === "panel");
    EDIT = null;
    if (form) { try { form.reset(); } catch (e) { } }
    if (kind === "repair") {
      resetTags(); recalc(form); UI.lastMoney = null;
      setCnt("repair", repairs().length);
      UI.repair.page = 1;
      updateSync();
      if (backToPanel) backToRepairPanel(); else go("repair-list");
    } else if (kind === "sale") {
      recalc(form); UI.lastMoney = null;
      paintSaleStock("");
      setCnt("sale", salesAll().length);
      UI.sale.page = 1;
      updateSync();
      go("sale-list");
    } else {
      if (el("t_who")) el("t_who").value = SET.staff || "고상일";
      if (el("t_start")) el("t_start").value = K.today();
      if (el("t_due")) el("t_due").value = K.today();
      updateSync();
      render();
    }
    if (queued || pendingCount() > 0) autoPushPending(msg);
    else toast(msg);
  }

  /* ---------------------------------------------------------- 2. 잡도구 */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function el(id) { return document.getElementById(id); }
  function h(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function uid(p) { return p + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  var toastTimer;
  function toast(msg, err) {
    var t = el("toast");
    t.textContent = msg;
    t.className = "toast on" + (err ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.className = "toast"; }, 2400);
  }
  function moneyKpi(n) {
    n = K.num(n);
    if (n >= 100000000) return [(n / 100000000).toFixed(1).replace(/\.0$/, ""), "억원"];
    if (n >= 1000000) return [K.comma(Math.round(n / 10000)), "만원"];
    return [K.comma(n), "원"];
  }

  /* ---------------------------------------------------------- 3. 자동완성 */
  function suggest(input, provider, opts) {
    if (!input) return;
    opts = opts || {};
    var wrap = input.closest(".field");
    if (!wrap) return;
    var box = document.createElement("div");
    box.className = "sug";
    wrap.appendChild(box);
    var items = [], sel = -1;

    function close() { box.classList.remove("on"); sel = -1; }
    function paint(q) {
      if (!items.length) {
        box.innerHTML = '<div class="sug-empty">일치하는 항목이 없습니다 — 그대로 입력하면 새로 저장됩니다</div>';
        box.classList.add("on");
        return;
      }
      var hl = String(q || "").trim();
      box.innerHTML = items.map(function (it, i) {
        var label = typeof it === "string" ? it : it.label;
        var sub = typeof it === "string" ? "" : (it.sub || "");
        var html = h(label);
        if (hl) {
          var at = label.toLowerCase().indexOf(hl.toLowerCase());
          if (at >= 0) html = h(label.slice(0, at)) + "<mark>" + h(label.slice(at, at + hl.length)) + "</mark>" + h(label.slice(at + hl.length));
        }
        /* v124: 이전 입력(학습) 항목에만 × 삭제 버튼 — 누르면 고르지 않고 그 항목만 지운다 */
        var xbtn = (it && typeof it === "object" && it.removable) ?
          '<button type="button" class="sug-x" data-sx="' + i + '" aria-label="이전 입력에서 지우기" title="이전 입력에서 지우기">×</button>' : "";
        return '<div class="sug-item' + (i === sel ? " sel" : "") + '" data-si="' + i + '"><span class="sug-t">' + html + "</span>" + (sub ? '<span class="s-sub">' + h(sub) + "</span>" : "") + xbtn + "</div>";
      }).join("");
      box.classList.add("on");
    }
    function refresh() {
      var q = input.value.trim();
      items = provider(q) || [];
      sel = -1;
      if (!items.length && !q) { close(); return; }
      paint(q);
    }
    function choose(i) {
      var it = items[i];
      if (it == null) return;
      var label = typeof it === "string" ? it : it.label;
      input.value = label;
      close();
      if (opts.onPick) opts.onPick(it, label);
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
    input.addEventListener("focus", refresh);
    input.addEventListener("input", refresh);
    input.addEventListener("click", function () { if (!box.classList.contains("on")) refresh(); });
    input.addEventListener("keydown", function (e) {
      if (!box.classList.contains("on")) {
        if (e.key === "ArrowDown") refresh();
        return;
      }
      if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(items.length - 1, sel + 1); paint(input.value.trim()); }
      else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(0, sel - 1); paint(input.value.trim()); }
      else if (e.key === "Enter") { if (sel >= 0) { e.preventDefault(); choose(sel); } else { close(); } }
      else if (e.key === "Escape") { close(); }
      else if (e.key === "Tab" && sel >= 0) { choose(sel); }
    });
    box.addEventListener("mousedown", function (e) {
      // 입력칸 포커스는 유지하고, 선택은 click에서 처리한다.
      // mousedown에서 바로 닫으면 뒤에 있던 버튼이 눌릴 수 있다.
      if (e.target.closest("[data-si]")) e.preventDefault();
    });
    box.addEventListener("click", function (e) {
      /* v124: × — 이전 입력 목록에서만 지우고 선택·닫기는 하지 않는다 */
      var xnode = e.target && e.target.closest ? e.target.closest("[data-sx]") : null;
      if (xnode) {
        e.preventDefault();
        if (e.stopPropagation) e.stopPropagation();
        var xit = items[+xnode.getAttribute("data-sx")];
        if (xit && opts.onRemove) opts.onRemove(xit);
        refresh();
        return;
      }
      var node = e.target.closest("[data-si]");
      if (!node) return;
      e.preventDefault();
      choose(+node.getAttribute("data-si"));
    });
    input.addEventListener("blur", function () { setTimeout(close, 140); });
  }

  function brandList(q) { return K.rank(SUG.brands || [], q, 8); }
  function modelList(q) { return K.rank(SUG.models || [], q, 8); }
  function itemList(q) { return K.rank(SUG.items || [], q, 8); }
  function partList(q) { return K.rank(SUG.parts || [], q, 8); }
  function staffList(q) { return K.rank(SUG.staff || ["고상일"], q, 6); }
  function customerList(q) {
    var list = SUG.customers || [];
    var qq = String(q || "").trim();
    if (!qq) return list.slice(0, 8);
    var starts = [], has = [];
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      if (String(c.n).indexOf(qq) === 0) starts.push({ label: c.n, sub: c.p, phone: c.p });
      else if (String(c.n).indexOf(qq) > 0 || String(c.p || "").replace(/-/g, "").indexOf(qq.replace(/-/g, "")) >= 0)
        has.push({ label: c.n, sub: c.p, phone: c.p });
      if (starts.length >= 8 && has.length >= 8) break;
    }
    return starts.concat(has).slice(0, 8);
  }

  /* 인벤토리 모델 사전 (판매등록용) — BASE.inventory 가 시트에서 새로 받아와지면 다시 만든다 (v85) */
  var _INV_MAP = null, _INV_MAP_SRC = null;
  function invMap() {
    if (_INV_MAP && _INV_MAP_SRC === BASE.inventory) return _INV_MAP;
    var map = {};
    BASE.inventory.forEach(function (r) {
      if (!r.모델명) return;
      var k = String(r.모델명).trim();
      if (!map[k]) map[k] = { rows: [], stock: 0 };
      map[k].rows.push(r);
    });
    _INV_MAP = map; _INV_MAP_SRC = BASE.inventory;
    return map;
  }
  function invStockOf(model) {
    var g = invMap()[String(model == null ? "" : model).trim()];
    if (!g) return null;
    var total = 0, byLoc = {}, top = null;
    g.rows.forEach(function (r) {
      var s = K.stockOf(r, S.stock[r.__key]);
      total += s.총재고;
      LOCS.forEach(function (l) { byLoc[l] = (byLoc[l] || 0) + s[l]; });
      if (!top) top = r;
    });
    return { total: total, byLoc: byLoc, row: top, rows: g.rows };
  }
  function invModelList(q) {
    var map = invMap();
    var keys = Object.keys(map);
    return K.rank(keys, q, 8).map(function (m) {
      var g = map[m];
      var st = invStockOf(m);
      var vs = K.saleSizeVariants(BASE.inventory, S.stock, m, "");
      var sub = (g.rows[0].제조사 || "");
      /* v85: 같은 모델명에 사이즈가 2종 이상이면 사이즈 목록을 함께 보여 준다 (18 / 24 / 26) */
      if (vs.length >= 2) {
        var szTxt = vs.slice(0, 4).map(function (v) { return v.size; }).join(" / ") + (vs.length > 4 ? " 외" : "");
        sub += (sub ? " · " : "") + "사이즈 " + vs.length + "종 (" + szTxt + ")";
      }
      if (st) sub += (sub ? " · " : "") + st.total + "대";
      return { label: m, sub: sub };
    });
  }

  /* ---------------------------------------------------------- 4. 금액 입력 */
  function numOf(id) { var n = el(id); return n ? K.num(n.value) : 0; }
  function setMoney(id, v) { var n = el(id); if (n) n.value = v ? K.comma(v) : ""; }
  function recalc(form) {
    if (!form) return;
    if (form.id === "formRepair") {
      /* v87: 1번 자전거 + 추가 자전거 카드를 모두 합산한 결제예정총액·잔액 */
      var rp = repairFormPlan();
      var t = { total: rp.total, paid: rp.paid, rest: rp.rest, change: rp.change };
      var total = el("calcTotal"), rest = el("calcRest"), restL = el("calcRestLabel"), paid = el("calcPaid");
      if (total) total.textContent = K.won(t.total);
      if (paid) paid.textContent = K.won(t.paid);
      if (restL) restL.textContent = t.change ? "거스름돈" : "잔액";
      if (rest) {
        rest.textContent = K.won(t.change ? t.change : t.rest);
        rest.className = "c-value" + (t.change ? " warn" : (t.rest ? "" : " ok"));
      }
      paintRepairExtraCalc(rp); /* v87: 추가 카드 행별 소계 · '총 N대 합산' 안내 */
    } else if (form.id === "formSale") {
      applySaleDiscPct(); /* % 칩이 켜져 있으면 판매가에 맞춰 할인 금액을 다시 맞춘다 */
      applySaleExtraDiscPct(); /* v119: 2번 이상 카드도 각 카드의 % 칩에 맞춰 할인 금액을 다시 맞춘다 */
      /* v84: 1번 자전거 + 추가 자전거 행을 모두 합산한 결제총액·잔금 */
      var plan = saleFormPlan();
      var s = { total: plan.total, paid: plan.paid, rest: plan.rest, change: plan.change };
      var st = el("saleTotal"), sr = el("saleRest"), srl = el("saleRestLabel"), sp = el("salePaid");
      if (st) st.textContent = K.won(s.total);
      if (sp) sp.textContent = K.won(s.paid);
      if (srl) srl.textContent = s.change ? "거스름돈" : "잔금";
      if (sr) {
        sr.textContent = K.won(s.change ? s.change : s.rest);
        sr.className = "c-value" + (s.change ? " warn" : (s.rest ? "" : " ok"));
      }
      paintSalePct();
      paintSaleExtraCalc(plan); /* v84: 행별 소계 · '총 N종 · M대 합산' 안내 */
    }
    paintQuickCheck(form);
    paintRequired(form);
  }
  document.addEventListener("input", function (e) {
    var t = e.target;
    if (!t || !t.classList || !t.classList.contains("money")) return;
    var d = K.digits(t.value);
    t.value = d ? K.comma(d) : "";
    /* 판매 할인 — 손으로 적은 금액이 우선이라 % 칩을 해제한다 */
    if (t.id === "s_disc" && salePctOn()) { UI.salePct = null; paintSalePct(); }
    saleExtraSyncField(t); /* v84: 추가 자전거 행 판매가·할인 */
    repairExtraSyncField(t); /* v87: 추가 정비 카드 정비 금액·할인 */
    recalc(t.form);
  });
  document.addEventListener("input", function (e) {
    var t = e.target;
    if (!t || !t.form) return;
    if (t.form.id === "formRepair" || t.form.id === "formSale") {
      if (t.form.id === "formSale") {
        saleExtraSyncField(t);
        /* v89: 1번 자전거 수량(s_qty)처럼 money 가 아닌 칸이 바뀌어도 결제총액·잔금을 다시 계산.
           v88 까지는 saleExtraSyncField 가 true 일 때만 recalc 해서, 수량을 2로 바꿔도 결제총액이 그대로였다 */
        if (!(t.classList && t.classList.contains("money"))) recalc(t.form);
      }
      if (t.form.id === "formRepair" && repairExtraSyncField(t)) {
        /* v88: 추가 자전거 카드의 처리결과 입력 중에도 그 카드 정비 금액에 바로 합산 */
        if (t.getAttribute && t.getAttribute("data-rx-k") === "part") onRepairExtraPartsChanged(t.getAttribute("data-rx-id"));
        recalc(t.form);
      }
      paintQuickCheck(t.form); paintRequired(t.form);
    }
  });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t || !t.form) return;
    if (t.form.id === "formRepair" || t.form.id === "formSale") {
      if (t.form.id === "formSale") {
        saleExtraSyncField(t);
        /* v89: 수량 변경(change)도 즉시 결제총액에 반영 */
        if (!(t.classList && t.classList.contains("money"))) recalc(t.form);
      }
      if (t.form.id === "formRepair" && repairExtraSyncField(t)) {
        if (t.getAttribute && t.getAttribute("data-rx-k") === "part") onRepairExtraPartsChanged(t.getAttribute("data-rx-id"));
        recalc(t.form);
      }
      paintQuickCheck(t.form); paintRequired(t.form);
    }
  });
  document.addEventListener("focusin", function (e) {
    var t = e.target;
    if (t && t.classList && t.classList.contains("money")) UI.lastMoney = t;
  });
  function addMoney(amount, targetId) {
    /* targetId 가 있는 버튼(판매 입금액 +30만 등)은 초점과 상관없이 그 칸에만 더한다.
       나머지 퀵버튼(+1천 등)은 지금 보고 있는 금액 칸(마지막으로 만진 칸), 없으면 판매가/정비 금액. */
    var forced = targetId ? el(targetId) : null;
    var fallback = el(UI.tab === "sale" ? "s_price" : "f_price");
    var target = forced || (UI.lastMoney && document.body.contains(UI.lastMoney) ? UI.lastMoney : fallback);
    if (!target) return;
    if (amount === 0) target.value = "";
    else target.value = K.comma(K.num(target.value) + amount);
    /* v119: 추가 자전거 카드의 빠른 금액 버튼은 입력칸만 고치면 syncSaleExtraDom 이 상태값으로 되돌리므로 먼저 상태에 반영한다 */
    if (target.getAttribute && target.getAttribute("data-extra-id")) saleExtraSyncField(target);
    recalc(target.form);
  }
  /* v80: 결제예정총액(정비)·결제총액(판매) 전액을 선금(f_paid)·입금액(s_paid) 한 칸에 원클릭으로 채운다 */
  function fillPaidFromTotal(targetId) {
    var target = el(targetId);
    if (!target) return;
    var isSale = targetId === "s_paid";
    var form = el(isSale ? "formSale" : "formRepair") || target.form;
    if (!form) return;
    /* v84/v87: 판매·정비 모두 추가 자전거 행까지 합산한 결제(예정)총액을 채운다 */
    var t = isSale ? saleFormTotals() : repairFormTotals();
    if (!t.total) {
      toast(isSale ? "결제총액이 0원이라 입금액에 반영할 금액이 없습니다" : "결제예정총액이 0원이라 선금에 반영할 금액이 없습니다");
      return;
    }
    target.value = K.comma(t.total);
    recalc(form);
    paintRequired(form);
    toast((isSale ? "입금액" : "선금") + " " + K.won(t.total) + " 반영");
  }

  /* ---------------------------------------------------------- 4-2. v79: 금액 버튼 · 할인율 칩 설정 (정비·판매 화면별)
     기본값은 K.MONEY_BTNS_DEFAULT. 화면에서 ⚙ 버튼 수정으로 바꾼 값은 SET.moneyBtns[kind] 에
     이 기기에만 저장한다(정비접수·판매등록 따로). */
  function moneyBtnsFor(kind) {
    kind = kind === "sale" ? "sale" : "repair";
    var def = K.MONEY_BTNS_DEFAULT || { step: [1000, 5000, 10000, 50000], quick: [300000, 500000, 700000, 1000000], pct: [0, 5, 10, 15, 20] };
    var mb = (SET.moneyBtns && typeof SET.moneyBtns === "object") ? SET.moneyBtns[kind] : null;
    return {
      step: (mb && Array.isArray(mb.step)) ? K.moneyAmountList(mb.step) : def.step.slice(),
      quick: (mb && Array.isArray(mb.quick)) ? K.moneyAmountList(mb.quick) : def.quick.slice(),
      pct: (mb && Array.isArray(mb.pct)) ? K.moneyPctList(mb.pct) : def.pct.slice()
    };
  }
  function moneyBtnsSummary(kind) {
    var b = moneyBtnsFor(kind);
    var base = "위줄 " + (b.step.map(K.moneyBtnLabel).join(" ") || "없음") + " · 아래줄 " + (b.quick.map(K.moneyBtnLabel).join(" ") || "없음");
    if (kind === "sale") {
      var ps = b.pct.map(function (p) { return p + "%"; }).join(" ");
      return base + " · 할인율 " + (ps || "없음");
    }
    /* v94: 정비접수 할인은 % 칩 대신 위줄과 같은 원 단위 버튼을 쓴다 */
    return base + " · 할인 버튼 " + (b.step.map(K.moneyBtnLabel).join(" ") || "없음");
  }
  function moneyBtnHtml(targetId, amount, prefix) {
    var lbl = K.moneyBtnLabel(amount);
    var plain = lbl.replace(/^\+/, "");
    return '<button type="button" data-act="addMoney" data-target="' + h(targetId) + '" data-add="' + amount + '" aria-label="' + h(prefix + "에 " + plain + "원 더하기") + '">' + h(lbl) + "</button>";
  }
  function moneyQuickInnerHtml(list, targetId, prefix, withClear) {
    var out = (list || []).map(function (a) { return moneyBtnHtml(targetId, a, prefix); }).join("");
    if (withClear) out += '<button type="button" data-act="addMoney" data-target="' + h(targetId) + '" data-add="0">초기화</button>';
    return out;
  }
  function moneyQuickGroupHtml(list, targetId, id, cls, aria, prefix, withClear) {
    return '<div class="quick ' + cls + '" id="' + id + '" role="group" aria-label="' + h(aria) + '">' +
      moneyQuickInnerHtml(list, targetId, prefix, withClear) + "</div>";
  }
  function pctBtnListHtml(list, actName) {
    /* v94: % 칩은 판매 등록 할인에만 남는다 (정비접수 할인은 원 단위 버튼) */
    return (list || []).map(function (p) {
      var on = salePctOn() && UI.salePct === p;
      return '<button type="button" class="pill pct' + (on ? " on" : "") +
        '" data-act="' + actName + '" data-v="' + p + '">' + p + "%</button>";
    }).join("");
  }
  /* 금액 버튼·할인율 칩이 바뀌면 지금 화면(정비/판매 폼)의 버튼만 바로 다시 그린다 — 적어 둔 입력값은 그대로 */
  function applyMoneySettingsToForm(kind) {
    var b = moneyBtnsFor(kind);
    if (kind === "sale") {
      if (salePctOn() && b.pct.indexOf(UI.salePct) < 0) UI.salePct = null;
      var s1 = el("salePriceStep"); if (s1) s1.innerHTML = moneyQuickInnerHtml(b.step, "s_price", "자전거 금액", true);
      var s2 = el("salePriceQuick"); if (s2) s2.innerHTML = moneyQuickInnerHtml(b.quick, "s_price", "자전거 금액", false);
      var p1 = el("salePaidStep"); if (p1) p1.innerHTML = moneyQuickInnerHtml(b.step, "s_paid", "입금액", true);
      var p2 = el("salePaidQuick"); if (p2) p2.innerHTML = moneyQuickInnerHtml(b.quick, "s_paid", "입금액", false);
      var pr = el("salePctRow"); if (pr) pr.innerHTML = pctBtnListHtml(b.pct, "salePct", "sale");
      paintSalePct();
      /* v119: 2번 이상 자전거 카드의 빠른 금액 버튼·% 칩도 지금 화면에서 바로 다시 그린다 */
      SALE_EXTRA.forEach(function (it) {
        if (it.pct !== null && it.pct !== undefined && b.pct.indexOf(it.pct) < 0) it.pct = null;
        var x1 = el("sx_step_" + it.id); if (x1) x1.innerHTML = moneyQuickInnerHtml(b.step, "sx_price_" + it.id, "자전거 금액", true);
        var x2 = el("sx_quick_" + it.id); if (x2) x2.innerHTML = moneyQuickInnerHtml(b.quick, "sx_price_" + it.id, "자전거 금액", false);
        var xr = el("sx_pct_row_" + it.id); if (xr) xr.innerHTML = saleExtraPctBtnsHtml(it);
        paintSaleExtraPct(it);
      });
    } else {
      var r1 = el("repairPriceStep"); if (r1) r1.innerHTML = moneyQuickInnerHtml(b.step, "f_price", "정비 금액", true);
      var r2 = el("repairPriceQuick"); if (r2) r2.innerHTML = moneyQuickInnerHtml(b.quick, "f_price", "정비 금액", false);
      var rd = el("repairDiscStep"); if (rd) rd.innerHTML = moneyQuickInnerHtml(b.step, "f_disc", "할인", true); /* v94: 할인도 위줄과 같은 원 단위 버튼 */
      var d1 = el("repairPaidStep"); if (d1) d1.innerHTML = moneyQuickInnerHtml(b.step, "f_paid", "선금", true);
      var d2 = el("repairPaidQuick"); if (d2) d2.innerHTML = moneyQuickInnerHtml(b.quick, "f_paid", "선금", false);
    }
  }

  /* ---------------------------------------------------------- 5. 돈/날짜 표시 */
  function badge(status) {
    if (!status) return "";
    return '<span class="badge ' + statusClass(status) + '">' + h(status) + "</span>";
  }
  function dueBadge(iso) {
    var n = K.diffDays(iso);
    if (n === null) return "";
    var cls = n < 0 ? "due" : n <= 2 ? "soon" : "grey";
    return '<span class="badge ' + cls + '">' + K.ddayText(iso) + "</span>";
  }

  /* ---------------------------------------------------------- 6. 화면: 홈 */
  var ICONS = {
    repair: '<path d="M14.7 6.3a4 4 0 0 0 5 5L21 21H3l9.5-9.5a4 4 0 0 0 2.2-5.2z"/>',
    sale: '<path d="M6 6h15l-1.5 8H8z"/><circle cx="9" cy="19" r="1.6"/><circle cx="18" cy="19" r="1.6"/><path d="M3 4h3"/>',
    stock: '<path d="M3 9l9-5 9 5-9 5z"/><path d="M3 9v7l9 5 9-5V9"/>',
    hub: '<path d="M4 7l2 2 3-3"/><path d="M4 17l2 2 3-3"/><path d="M12 8h8M12 18h8"/>',
    consent: '<rect x="5" y="3.5" width="14" height="17" rx="2"/><path d="M8.5 9h7M8.5 12.5h7M8.5 16h4"/>',
    stats: '<path d="M4 20V10M10 20V5M16 20v-7M22 20H2"/>',
    cust: '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><path d="M16 11h5M18.5 8.5V14"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    suppliers: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.5 1.5"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7L12 19"/>',
    orders: '<path d="M4 7l8-4 8 4v10l-8 4-8-4z"/><path d="M12 8v7m0 0l-3-3m3 3l3-3"/>'
  };
  var LOC_COLORS = { "1층": "#55cbcd", "복층": "#a2e1db", "2층조립": "#ffdbcc", "4층박스": "#fcb9aa" };

  function setCnt(name, n) {
    $$('[data-cnt="' + name + '"]').forEach(function (e) { e.textContent = K.comma(n); });
  }

  /* 내역 목록 위 빠른 기간 필터 — 오늘 / 이번 주 / 이번 달 / 전체 / 미출고 N건 */
  function pendRepairCount() { return repairs().filter(function (r) { return repStatus(r) !== "출고완료"; }).length; }
  function pendSaleCount() { return salesAll().filter(function (r) { return saleStatus(r) !== "출고완료"; }).length; }
  /* v126: 정비 미수금 — 고객 통합조회·매출현황과 같은 K.repairRestOf(r) 계산식(잔액 > 0 또는 결제예정총액 − 선금 > 0).
     다만 시트에 '-20,000원' 처럼 음수 잔액이 글자로 적힌 행(과입금·환급)은 미수금이 아니다 —
     K.num() 은 빼기 부호를 지우고 +20,000 으로 읽으므로 음수 표기 잔액은 여기서 0 으로 본다. */
  function repairRest(r) {
    var b = r && r.잔액;
    if (b !== null && b !== undefined && String(b).trim() !== "" && /^[\-−－]/.test(String(b).trim())) return 0;
    return K.repairRestOf(r);
  }
  function repairIsUnpaid(r) { return repairRest(r) > 0; }
  function unpaidRepairCount() { return repairs().filter(repairIsUnpaid).length; }
  function rangePills(scope, pendN) {
    var cur = (UI[scope] || {}).range || "all";
    var items = [["today", "오늘"], ["week", "이번 주"], ["month", "이번 달"], ["all", "전체"], ["pending", "미출고 " + K.comma(pendN) + "건"]];
    var html = items.map(function (p) {
      return '<button type="button" class="pill' + (cur === p[0] ? " on" : "") + '" data-act="listRange" data-scope="' + scope + '" data-v="' + p[0] + '">' + h(p[1]) + "</button>";
    }).join("");
    /* v126: 정비내역 미수금 필터 칩 — 미수금 N>0 이면 코랄/빨간 강조, 활성 시 진하게 */
    if (scope === "repair") {
      var uN = unpaidRepairCount();
      html += '<button type="button" class="pill pill-unpaid' + (uN > 0 ? " due" : "") + (cur === "unpaid" ? " on" : "") +
        '" data-act="listRange" data-scope="repair" data-v="unpaid" aria-pressed="' + (cur === "unpaid" ? "true" : "false") + '">미수금 ' + K.comma(uN) + "건</button>";
    }
    return '<div class="pill-row list-pills">' + html + "</div>";
  }
  /* v120: 화면(render)을 다시 그려도 검색 입력칸·필터·정렬이 상태(UI.*)와 100% 같도록 그리는 도구들.
     검색어가 있으면 입력칸에 그대로 복원하고 × 지우기 버튼을 보여 준다(없으면 hidden). */
  function sortBtnsHtml(scope, cur, list) {
    return list.map(function (s) {
      return '<button type="button" class="sort-btn' + (cur === s[0] ? " on" : "") + '" data-act="sort" data-scope="' + scope + '" data-v="' + s[0] + '">' + h(s[1]) + "</button>";
    }).join("");
  }
  function searchClearHtml(inputId, val, label) {
    var lb = h(label || "검색어 지우기");
    return '<button type="button" class="search-clear" id="' + inputId + 'Clear" data-act="clearSearch" data-target="' + inputId + '" aria-label="' + lb + '" title="' + lb + '"' + (String(val || "").length ? "" : " hidden") + '>×</button>';
  }
  function paintSearchClear(clearId, val) {
    var cb = el(clearId);
    if (cb) cb.hidden = !String(val || "").length;
  }
  function filterRange(list, dateField, mode, pendingFn) {
    if (!mode || mode === "all") return list;
    if (mode === "pending") return list.filter(pendingFn || function () { return true; });
    var r = K.rangeOf(mode, K.today());
    return list.filter(function (o) { return K.inRange(o[dateField], r); });
  }

  /* 홈 — 오늘 요약 · 빠른 실행 · 미진행 3칸 대시보드. 배치는 이 기기(localStorage)에만 저장한다 */
  var HOME_SECTIONS = [
    { id: "summary", title: "오늘 요약", desc: "오늘 거래금액 · 정비 · 판매 · 미출고 KPI" },
    { id: "quick", title: "빠른 실행", desc: "자주 쓰는 화면 바로가기 버튼" },
    { id: "recent", title: "미진행 · 재고 부족", desc: "정비 미진행 · 판매 미진행 · 클린쳐타이어 재고 부족 3칸 대시보드" }
  ];
  var HOME_SHORTCUTS = [
    { id: "repair", href: "#/repair", nav: "repair", ic: "repair", t: "정비접수" },
    { id: "sale", href: "#/sale", nav: "sale", ic: "sale", t: "판매등록" },
    { id: "stock", href: "#/stock", nav: "stock", ic: "stock", t: "재고조정" },
    { id: "suppliers", href: "#/suppliers", nav: "suppliers", ic: "suppliers", t: "수입사·거래처" },
    { id: "orders", href: "#/orders", nav: "orders", ic: "orders", t: "발주 기록" },
    { id: "revenue", href: "#/revenue", nav: "revenue", ic: "stats", t: "매출현황" },
    { id: "customers", href: "#/customers", nav: "customers", ic: "cust", t: "통합조회" },
    { id: "consent", href: "#/consent", nav: "consent", ic: "consent", t: "정비동의서" },
    { id: "attendance", href: "#/attendance", nav: "attendance", ic: "clock", t: "출퇴근" },
    { id: "task", href: "#/task", nav: "task", ic: "hub", t: "업무리포트" },
    { id: "repair-list", href: "#/repair-list", nav: "repair-list", ic: "repair", t: "정비내역" },
    { id: "sale-list", href: "#/sale-list", nav: "sale-list", ic: "sale", t: "판매내역" }
  ];
  function homeDefault() {
    return {
      sections: HOME_SECTIONS.map(function (s) { return { id: s.id, on: true }; }),
      quick: HOME_SHORTCUTS.map(function (q) { return { id: q.id, on: true }; }),
      cols: 4, tab: "pending", collapsed: false, collapsedManual: false
    };
  }
  /* v68: 모바일 여부 — 왼쪽 사이드바가 숨고 하단 탭바가 뜨는 폭(CSS 브레이크포인트 1000px 미만).
     모바일에서는 홈의 '미출고 · 최근 내역'을 접은 채로 시작한다. */
  function homeMobileLayout() {
    var w = 0;
    try { w = Number(window.innerWidth || 0); } catch (e) { }
    return w > 0 && w < 1000;
  }
  /* 저장된 홈 배치를 기본값과 합친다 — 새로 생긴 항목은 뒤에 붙이고, 모르는 항목은 뺀다 */
  function homeCfg() {
    var def = homeDefault(), v = SET.home;
    if (!v || typeof v !== "object") { def.collapsed = homeMobileLayout(); return def; }
    var out = homeDefault();
    function merge(list, all) {
      var known = {}, res = [];
      all.forEach(function (x) { known[x.id] = x; });
      (list || []).forEach(function (x) {
        if (!x || !known[x.id]) return;
        if (res.some(function (r) { return r.id === x.id; })) return;
        res.push({ id: x.id, on: x.on !== false });
      });
      all.forEach(function (x) { if (!res.some(function (r) { return r.id === x.id; })) res.push({ id: x.id, on: true }); });
      return res;
    }
    out.sections = merge(v.sections, def.sections);
    out.quick = merge(v.quick, def.quick);
    var c = Number(v.cols);
    out.cols = (c === 2 || c === 3 || c === 4) ? c : 4;
    out.tab = v.tab === "recent" ? "recent" : "pending";
    /* v68: 사용자가 직접 펼치거나 접은 값(collapsedManual)이 있으면 그 값을 따르고,
       없으면 모바일은 접힘(true) · 데스크톱은 펼침(false)이 기본이다.
       v67 이전에 저장된 collapsed 는 데스크톱에서만 수동 값으로 존중한다. */
    out.collapsedManual = v.collapsedManual === true && typeof v.collapsed === "boolean";
    if (out.collapsedManual) out.collapsed = v.collapsed;
    else if (homeMobileLayout()) out.collapsed = true;
    else out.collapsed = typeof v.collapsed === "boolean" ? v.collapsed : false;
    return out;
  }
  function saveHomeCfg(next) { SET.home = next; saveSettings(); }
  function homeShortcut(id) {
    for (var i = 0; i < HOME_SHORTCUTS.length; i++) if (HOME_SHORTCUTS[i].id === id) return HOME_SHORTCUTS[i];
    return null;
  }
  function homeSectionMeta(id) {
    for (var i = 0; i < HOME_SECTIONS.length; i++) if (HOME_SECTIONS[i].id === id) return HOME_SECTIONS[i];
    return null;
  }
  function homeSwap(list, idx, d) {
    var j = idx + d;
    if (j < 0 || j >= list.length) return false;
    var t = list[j]; list[j] = list[idx]; list[idx] = t;
    return true;
  }
  /* (v125: 홈 편집 순서 변경은 homeSwap 대신 ⋮⋮ 손잡이 드래그 앤 드롭이 applySortableOrder 로 처리한다) */

  function viewHome() {
    if (UI.homeEdit) return viewHomeEdit();
    var cfg = homeCfg();
    var today = K.today();
    var reps = repairs(), sls = salesAll();
    var tSales = K.onDate(sls, "계약일", today);
    var tReps = K.onDate(reps, "접수일", today);
    var pendSale = sls.filter(function (r) { return saleStatus(r) !== "출고완료"; });
    var pendRep = reps.filter(function (r) { return repStatus(r) !== "출고완료"; });
    var tSaleOnly = 0, tRepOnly = 0, i;
    for (i = 0; i < tSales.length; i++) tSaleOnly += K.saleAmountOf(tSales[i]);
    for (i = 0; i < tReps.length; i++) tRepOnly += K.repairAmountOf(tReps[i]);
    var tSum = tSaleOnly + tRepOnly;
    var kToday = moneyKpi(tSum);

    var body = "";
    cfg.sections.forEach(function (s) {
      if (!s.on) return;
      if (s.id === "summary") body += homeSummarySection(tSales, tReps, tSaleOnly, tRepOnly, kToday, pendSale, pendRep);
      else if (s.id === "quick") body += homeQuickSection(cfg);
      else if (s.id === "recent") body += homeBoardsSection(cfg); /* v97: 3칸 대시보드 */
    });
    if (!body) body = '<section class="card empty hm-none"><b>홈에 표시할 항목이 모두 꺼져 있어요</b>오른쪽 위 <b>홈 편집</b>에서 다시 켤 수 있습니다.</section>';
    return '<section class="hm-head">' +
        '<span class="hm-date">' + h(K.dateText(today)) + '</span>' +
        '<span class="hm-head-btns">' +
          /* v127: 모바일(≤900px) 홈에서 바로 누르는 앱 설치 버튼 — PC 는 사이드바 하단에 있다 */
          '<button type="button" class="hm-install-btn" id="hmInstallBtn" data-act="installApp" aria-label="앱 설치"' + (installHidden() ? " hidden" : "") + '>' +
            '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v11m0 0l-4-4m4 4l4-4M5 20h14"/></svg><span>앱 설치</span></button>' +
          '<button type="button" class="hm-edit-btn" data-act="homeEdit" aria-label="홈 편집">' +
            '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3z"/><path d="M13.5 7.5l3 3"/></svg><span>홈 편집</span></button>' +
        '</span>' +
      '</section>' + body;
  }

  function homeSummarySection(tSales, tReps, tSaleOnly, tRepOnly, kToday, pendSale, pendRep) {
    var kpi = [
      { cls: "hl", label: "오늘 거래금액", v: kToday[0], u: kToday[1], sub: "판매 " + tSales.length + " · 정비 " + tReps.length + "건" },
      { cls: "", label: "오늘 정비", v: K.comma(tReps.length), u: "건", sub: "진행 " + K.comma(pendRep.length) + "건" },
      { cls: "", label: "오늘 판매", v: K.comma(tSales.length), u: "건", sub: tSaleOnly ? K.man(tSaleOnly) + "원" : "오늘 판매 없음" },
      { cls: "", label: "미출고 대기", v: K.comma(pendSale.length + pendRep.length), u: "건", sub: "정비 " + K.comma(pendRep.length) + " · 판매 " + K.comma(pendSale.length) }
    ];
    var html = kpi.map(function (k) {
      return '<article class="hm-kpi ' + k.cls + '"><span class="k-label">' + h(k.label) + '</span>' +
        '<span class="k-value num">' + h(k.v) + "<small>" + h(k.u) + "</small></span>" +
        '<span class="k-sub">' + h(k.sub) + "</span></article>";
    }).join("");
    return '<section class="hm-sec hm-summary"><div class="hm-sec-head"><h2>오늘 요약</h2>' +
        '<a class="more" href="#/revenue" data-nav="revenue">매출현황 →</a></div>' +
      '<div class="hm-kpis">' + html + "</div></section>";
  }

  function homeQuickSection(cfg) {
    var items = cfg.quick.filter(function (q) { return q.on; }).map(function (q) {
      var s = homeShortcut(q.id);
      if (!s) return "";
      return '<a class="hm-q" href="' + s.href + '" data-nav="' + s.nav + '">' +
        '<span class="hm-q-ic"><svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[s.ic] + "</svg></span>" +
        '<span class="hm-q-t">' + h(s.t) + "</span></a>";
    }).join("");
    if (!items) items = '<div class="hm-empty-line">켜져 있는 빠른 실행 버튼이 없습니다 — 홈 편집에서 켜 보세요.</div>';
    return '<section class="hm-sec hm-quick"><div class="hm-sec-head"><h2>빠른 실행</h2></div>' +
      '<div class="hm-qgrid" style="--hm-qcols:' + cfg.cols + '">' + items + "</div></section>";
  }

  /* ---------------------------------------------------------- v97. 홈 하단 3칸 대시보드
     기존 넓은 '미출고 · 최근 내역' 패널 자리를 가로 3칸으로 나눈다.
     · 1번 칸 정비 미진행 — #/repair 의 '미진행' 필터와 같은 pendingRowsOf("repair")
     · 2번 칸 판매 미진행 — #/sale 의 '미진행 판매' 필터와 같은 pendingRowsOf("sale")
     · 3번 칸 재고 부족 — 타이어 재고 중 각 타이어의 부족 기준(t.min, 기본 5) 미만 (K.tireIsLow/K.tireNeed). 누르면 #/stock 타이어 탭 */
  function homeBoardRepairRow(x) {
    var r = x.r;
    var bike = [r.수입사, r.모델명].filter(Boolean).join(" ").trim();
    var issue = String(r.접수내용 || "").trim();
    var sub = [bike, issue].filter(Boolean).join(" · ");
    return '<button type="button" class="hb-row" data-act="openRepair" data-key="' + h(r.__key) + '" data-hb-row="repair">' +
        '<span class="hb-dot repair"></span>' +
        '<span class="hb-main"><b class="hb-name">' + h(r.고객명 || "고객 미기재") + "</b>" +
          '<small class="hb-sub">' + h(sub || "접수 내용 없음") + "</small></span>" +
        '<span class="hb-side">' + badge(x.st) + '<small class="hb-date num">' + h(K.shortDate(x.date)) + "</small></span>" +
      "</button>";
  }
  function homeBoardSaleRow(x) {
    var r = x.r;
    var bike = [r.수입사, r.모델명].filter(Boolean).join(" ").trim();
    var note = String(r.진행메모 || r.내용 || "").trim();
    var sub = [bike, note].filter(Boolean).join(" · ");
    var amount = K.saleAmountOf(r);
    return '<button type="button" class="hb-row" data-act="openSale" data-key="' + h(r.__key) + '" data-hb-row="sale">' +
        '<span class="hb-dot sale"></span>' +
        '<span class="hb-main"><b class="hb-name">' + h(r.고객명 || "고객 미기재") + "</b>" +
          '<small class="hb-sub">' + h(sub || "판매") + "</small></span>" +
        '<span class="hb-side">' + badge(x.st) +
          '<b class="hb-amt num">' + (amount ? K.won(amount) : "–") + "</b>" +
          '<small class="hb-date num">' + h(K.shortDate(x.date)) + "</small></span>" +
      "</button>";
  }
  function homeBoardTireRow(t) {
    var n = K.tireNorm(t);
    var need = K.tireNeed(t);
    var label = [n.브랜드, n.규격].filter(Boolean).join(" ") || "규격 없음";
    return '<button type="button" class="hb-row" data-act="hbTireOpen" data-key="' + h(t.__key) + '" data-hb-row="tire">' +
        '<span class="hb-dot tire"></span>' +
        '<span class="hb-main"><b class="hb-name">' + h(label) + "</b>" +
          '<small class="hb-sub">현재 ' + h(String(n.수량)) + "개</small></span>" +
        '<span class="hb-side"><span class="badge tire-short-badge hb-need-badge">' + h(String(need)) + "개 필요</span></span>" +
      "</button>";
  }
  function homeBoardCard(key, title, count, rows, emptyText, moreHtml) {
    return '<article class="hm-board" data-board="' + h(key) + '">' +
        '<header class="hb-head">' +
          '<h3 class="hb-title">' + h(title) + "</h3>" +
          '<span class="hb-cnt num" data-hb-cnt="' + h(key) + '">' + K.comma(count) + "</span>" +
          moreHtml +
        "</header>" +
        '<div class="hb-list" data-hb-list="' + h(key) + '">' + (rows || '<div class="hb-empty">' + h(emptyText) + "</div>") + "</div>" +
      "</article>";
  }
  function homeBoardsSection(cfg) {
    var collapsed = !!cfg.collapsed;
    var reps = pendingRowsOf("repair");
    var sls = pendingRowsOf("sale");
    var tires = K.tireVisible(S.tires || []).filter(function (t) { return K.tireIsLow(t); });
    var total = reps.length + sls.length + tires.length;
    var cards =
      homeBoardCard("repair", "정비 미진행", reps.length, reps.map(homeBoardRepairRow).join(""), "미진행 정비가 없습니다",
        '<a class="hb-more" href="#/repair" data-nav="repair">전체 →</a>') +
      homeBoardCard("sale", "판매 미진행", sls.length, sls.map(homeBoardSaleRow).join(""), "미진행 판매가 없습니다",
        '<a class="hb-more" href="#/sale" data-nav="sale">전체 →</a>') +
      homeBoardCard("tire", "재고 부족", tires.length, tires.map(homeBoardTireRow).join(""), "부족한 클린쳐타이어가 없습니다",
        '<a class="hb-more" href="#/stock" data-nav="stock" data-stock-tab="tire">전체 →</a>');
    return '<section class="hm-sec hm-boards-sec' + (collapsed ? " is-collapsed" : "") + '">' +
        '<div class="hm-sec-head hm-recent-head">' +
          '<button type="button" class="hm-collapse hm-recent-toggle" data-act="homeCollapse" aria-expanded="' + (collapsed ? "false" : "true") + '" aria-controls="hmRecentBody">' +
            '<span class="hm-recent-title">미진행 · 재고 부족</span>' +
            '<span class="hm-cnt-badge">미진행 <b class="num">' + K.comma(total) + "</b></span>" +
            '<span class="hm-collapse-txt">' + (collapsed ? "펼치기 ▾" : "접기 ▴") + "</span>" +
          "</button>" +
        "</div>" +
        (collapsed ? "" :
          '<div class="hm-recent-body" id="hmRecentBody"><div class="hm-boards">' + cards + "</div></div>") +
      "</section>";
  }

  /* 홈 편집 화면 — 화면 자체에서 켜고 끄기 · 순서 · 열 수를 바꾼다 (v125: 순서는 ⋮⋮ 손잡이 드래그) */
  function viewHomeEdit() {
    var cfg = homeCfg();
    var secHtml = cfg.sections.map(function (s, i) {
      var meta = homeSectionMeta(s.id);
      var head = '<section class="hm-ed-card sort-item' + (s.on ? "" : " off") + '" data-sort-id="' + h(s.id) + '">' +
        '<div class="hm-ed-row">' +
          '<button type="button" class="dnd-handle" aria-label="' + h(meta.title) + ' 순서 손잡이" title="잡고 끌어서 순서 변경"><span class="dnd-dots" aria-hidden="true">⋮⋮</span></button>' +
          '<span class="hm-ed-num">' + (i + 1) + "</span>" +
          '<div class="hm-ed-info"><b>' + h(meta.title) + "</b><small>" + h(meta.desc) + "</small></div>" +
          '<div class="hm-ed-ctl">' +
            '<button type="button" class="hm-switch' + (s.on ? " on" : "") + '" data-act="homeSecToggle" data-id="' + s.id + '" aria-pressed="' + (s.on ? "true" : "false") + '"><i></i>' + (s.on ? "켜짐" : "꺼짐") + "</button>" +
          "</div>" +
        "</div>";
      if (s.id === "quick") head += homeQuickEditor(cfg);
      return head + "</section>";
    }).join("");

    return '<section class="hm-head hm-head-edit">' +
        '<span class="hm-edit-sub">켜고 끄기 · 순서 · 열 수 · 글씨 크기</span>' +
        '<button type="button" class="hm-edit-btn done" data-act="homeDone">완료</button>' +
      "</section>" +
      '<div class="hm-ed">' + homeFontBlock() +
        '<p class="dnd-guide">⋮⋮ 손잡이를 잡고 끌어 순서를 바꿉니다 · 바꾸는 즉시 이 기기에 저장</p>' +
        '<div class="hm-ed-secs" data-sortable="home-sec">' + secHtml + "</div>" +
      "</div>" +
      '<div class="hm-ed-foot">' +
        '<button type="button" class="btn ghost" data-act="homeReset">기본으로 되돌리기</button>' +
        '<button type="button" class="btn lime" data-act="homeDone">완료</button>' +
      "</div>";
  }

  function homeQuickEditor(cfg) {
    var items = cfg.quick.map(function (q, i) {
      var s = homeShortcut(q.id);
      if (!s) return "";
      return '<div class="hm-ed-item sort-item' + (q.on ? "" : " off") + '" data-sort-id="' + h(q.id) + '">' +
          '<button type="button" class="dnd-handle sm" aria-label="' + h(s.t) + ' 순서 손잡이" title="잡고 끌어서 순서 변경"><span class="dnd-dots" aria-hidden="true">⋮⋮</span></button>' +
          '<span class="hm-ed-item-ic"><svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[s.ic] + "</svg></span>" +
          "<b>" + h(s.t) + "</b>" +
          '<div class="hm-ed-ctl">' +
            '<button type="button" class="hm-switch sm' + (q.on ? " on" : "") + '" data-act="homeScToggle" data-id="' + q.id + '" aria-pressed="' + (q.on ? "true" : "false") + '"><i></i></button>' +
          "</div>" +
        "</div>";
    }).join("");
    var cols = [2, 3, 4].map(function (c) {
      return '<button type="button" class="hm-col-btn' + (cfg.cols === c ? " on" : "") + '" data-act="homeCols" data-v="' + c + '" aria-pressed="' + (cfg.cols === c ? "true" : "false") + '">' + c + "열</button>";
    }).join("");
    return '<div class="hm-ed-sub">' +
        '<div class="hm-ed-subhead"><b>빠른 실행 버튼</b><small>켤 버튼과 순서 · 한 줄에 ' + cfg.cols + "개</small></div>" +
        '<div class="hm-ed-colrow"><span>한 줄 배치</span><div class="hm-colseg">' + cols + "</div></div>" +
        '<p class="dnd-guide sm">⋮⋮ 손잡이를 잡고 끌어 순서 변경</p>' +
        '<div class="hm-ed-items" data-sortable="home-quick">' + items + "</div>" +
      "</div>";
  }

  /* 내역·업무 — 월별 차트와 전체 내역 입구 (v62: 업무리포트는 사이드바 독립 탭으로 이동) */
  function viewHub() {
    var reps = repairs().length, sls = salesAll().length;
    var rows = [
      { href: "#/revenue", nav: "revenue", ic: "stats", title: "매출현황", sub: "캘린더 · 그래프 · 미수금", n: K.man(statKpis().total) + "원" },
      { href: "#/attendance", nav: "attendance", ic: "clock", title: "출퇴근 관리", sub: "출근 · 퇴근 · 월 근무시간", n: attBadgeText() },
      { href: "#/sale-list", nav: "sale-list", ic: "sale", title: "판매 내역", sub: "계약·입금·잔금 전체", n: K.comma(sls) + "건" },
      { href: "#/suppliers", nav: "suppliers", ic: "suppliers", title: "수입사·거래처", sub: "주문 사이트 바로 열기 · 주소 복사", n: K.comma(supplierList().length) + "곳" }
    ]; /* v67: 정비동의서는 사이드바 독립 탭으로 이동(hub 줄 제거) */
    var rowHtml = rows.map(function (r) {
      return '<a class="link-row" href="' + r.href + '" data-nav="' + r.nav + '">' +
        '<span class="lr-ic"><svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[r.ic] + "</svg></span>" +
        '<span class="lr-txt"><strong>' + h(r.title) + "</strong><small>" + h(r.sub) + "</small></span>" +
        '<span class="lr-n num"' + (r.nav === "consent" ? ' data-consent-hub="1"' : "") + ">" + h(r.n) + "</span>" +
        '<svg class="lr-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></a>';
    }).join("");

    return '<div class="hub-chart">' + chartCard() + "</div>" +
      '<section class="card link-list">' + rowHtml + "</section>";
  }

  /* 수입사·거래처 — 재고 주문용 사이트 목록 (v45 → v122 즐겨찾기 반반 분리) */
  function supplierFavOptionsHtml(cur) {
    var f = supFavKey(cur);
    return '<option value=""' + (f === "" ? " selected" : "") + '>즐겨찾기 안 함</option>' +
      '<option value="bike"' + (f === "bike" ? " selected" : "") + '>★ 자전거 수입사</option>' +
      '<option value="parts"' + (f === "parts" ? " selected" : "") + '>★ 부품 · 용품 수입사</option>';
  }
  function supplierAddHtml() {
    var opts = SUP_CATS.map(function (c) {
      return '<option value="' + h(c) + '">' + h(c) + '</option>';
    }).join("");
    return '<section class="card sup-add-card">' +
      '<form id="supAddForm" class="sup-add-form" autocomplete="off">' +
        '<div class="sup-add-head"><b>거래처 추가</b><small>이 기기에만 저장</small></div>' +
        '<div class="sup-add-grid">' +
          '<div class="field"><label for="supName">이름</label><input id="supName" class="inp" placeholder="예: 나눅스네트웍스" maxlength="40" /></div>' +
          '<div class="field"><label for="supUrl">사이트 주소</label><input id="supUrl" class="inp" placeholder="https://..." inputmode="url" maxlength="300" /></div>' +
          '<div class="field"><label for="supMemo">취급품목 메모 <span class="opt">선택</span></label><input id="supMemo" class="inp" placeholder="예: 시마노 · 툴레" maxlength="80" /></div>' +
          '<div class="field"><label for="supCat">분류</label><select id="supCat" class="inp">' + opts + '</select></div>' +
          '<div class="field"><label for="supAddFav">즐겨찾기 <span class="opt">선택</span></label><select id="supAddFav" class="inp">' + supplierFavOptionsHtml("") + '</select></div>' +
        '</div>' +
        '<div class="sup-add-actions"><button type="button" class="btn ghost sm" data-act="supAddToggle">취소</button><button type="submit" class="btn lime sm">추가</button></div>' +
      '</form></section>';
  }
  function supplierRowHtml(s) {
    if (UI.sup.edit === s.id) return supplierEditHtml(s);
    var initial = String(s.name || "?").trim().charAt(0) || "?";
    var starTitle = s.fav ? "즐겨찾기에서 빼기" : "즐겨찾기에 넣기";
    var moveTitle = s.fav === "bike" ? "부품 · 용품 수입사로 옮기기" : "자전거 수입사로 옮기기";
    return '<article class="sup-row' + (s.fav ? " is-main is-fav is-fav-" + s.fav : "") + '" data-id="' + h(s.id) + '">' +
      '<a class="sup-hit" href="' + h(s.url) + '" target="_blank" rel="noopener">' +
        '<span class="sup-ic" aria-hidden="true">' + h(initial) + '</span>' +
        '<span class="sup-main">' +
          '<span class="sup-name"><strong>' + h(s.name) + '</strong>' +
            '<span class="sup-cat">' + h(s.cat) + '</span>' +
            (s.custom ? '<span class="sup-cat sup-mine">내가 추가</span>' : "") +
            (s.edited ? '<span class="sup-cat sup-edited">수정됨</span>' : "") +
          '</span>' +
          (s.memo ? '<span class="sup-memo">' + h(s.memo) + '</span>' : "") +
          '<span class="sup-url">' + h(supplierHost(s.url)) + '</span>' +
        '</span>' +
        '<svg class="sup-go" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 16L16 8M9 8h7v7"/></svg>' +
      '</a>' +
      '<div class="sup-actions">' +
        (s.fav ? '<button type="button" class="sup-btn move" data-act="supMove" data-id="' + h(s.id) + '" title="' + moveTitle + '" aria-label="' + h(s.name) + " " + moveTitle + '">⇄</button>' : "") +
        '<button type="button" class="sup-btn star' + (s.fav ? " on" : "") + '" data-act="supFav" data-id="' + h(s.id) + '" aria-pressed="' + (s.fav ? "true" : "false") + '" title="' + starTitle + '" aria-label="' + h(s.name) + " " + starTitle + '">' + (s.fav ? "★" : "☆") + '</button>' +
        '<button type="button" class="sup-btn" data-act="copy" data-v="' + h(s.url) + '" title="주소 복사" aria-label="' + h(s.name) + ' 주소 복사">주소 복사</button>' +
        '<button type="button" class="sup-btn" data-act="supEdit" data-id="' + h(s.id) + '" title="거래처 수정" aria-label="' + h(s.name) + ' 수정">수정</button>' +
        '<button type="button" class="sup-btn del" data-act="supDel" data-id="' + h(s.id) + '" title="목록에서 빼기" aria-label="' + h(s.name) + ' 목록에서 빼기">✕</button>' +
      '</div>' +
    '</article>';
  }
  /* 거래처 셀프 수정 폼 — 행 자리에서 이름·주소·메모·분류·★ 즐겨찾기 묶음(자전거 / 부품 · 용품 / 안 함)을 고친다 (v48 → v122) */
  function supplierEditHtml(s) {
    var cats = SUP_CATS.slice();
    if (s.cat && cats.indexOf(s.cat) < 0) cats.push(s.cat);
    var opts = cats.map(function (c) {
      return '<option value="' + h(c) + '"' + (c === s.cat ? " selected" : "") + '>' + h(c) + '</option>';
    }).join("");
    return '<article class="sup-row sup-row-edit">' +
      '<form id="supEditForm" class="sup-edit-form" data-id="' + h(s.id) + '" autocomplete="off">' +
        '<div class="sup-add-head"><b>거래처 수정</b><small>' + (s.custom ? "내가 추가 · 이 기기에만 저장" : "기본 목록을 이 기기에서 고침") + '</small></div>' +
        '<div class="sup-add-grid">' +
          '<div class="field"><label for="supEditName">이름</label><input id="supEditName" class="inp" maxlength="40" value="' + h(s.name) + '" /></div>' +
          '<div class="field"><label for="supEditUrl">사이트 주소</label><input id="supEditUrl" class="inp" inputmode="url" maxlength="300" value="' + h(s.url) + '" /></div>' +
          '<div class="field"><label for="supEditMemo">취급품목 메모 <span class="opt">선택</span></label><input id="supEditMemo" class="inp" maxlength="80" value="' + h(s.memo) + '" /></div>' +
          '<div class="field"><label for="supEditCat">분류</label><select id="supEditCat" class="inp">' + opts + '</select></div>' +
          '<div class="field"><label for="supEditFav">즐겨찾기</label><select id="supEditFav" class="inp">' + supplierFavOptionsHtml(s.fav) + '</select></div>' +
        '</div>' +
        '<div class="sup-add-actions"><button type="button" class="btn ghost sm" data-act="supEditCancel">취소</button><button type="submit" class="btn lime sm">저장</button></div>' +
      '</form>' +
    '</article>';
  }
  /* 분류 드롭다운 옵션 (v49) — 분류 전체 · ★ 즐겨찾기 · 6종 분류, 각각 개수 표시 */
  function supplierCatOptionsHtml() {
    var all = supplierList();
    var mainN = all.filter(function (s) { return !!s.fav; }).length;
    var cats = SUP_CATS.slice();
    all.forEach(function (s) { if (s.cat && cats.indexOf(s.cat) < 0) cats.push(s.cat); });
    var cur = UI.sup.cat || "";
    return '<option value=""' + (cur === "" ? " selected" : "") + '>분류 전체 (' + all.length + ')</option>' +
      '<option value="' + SUP_MAIN_KEY + '"' + (cur === SUP_MAIN_KEY ? " selected" : "") + '>' + SUP_MAIN_LABEL + ' (' + mainN + ')</option>' +
      cats.map(function (c) {
        var n = all.filter(function (s) { return s.cat === c; }).length;
        return '<option value="' + h(c) + '"' + (cur === c ? " selected" : "") + '>' + h(c) + ' (' + n + ')</option>';
      }).join("");
  }
  function supplierFootHtml() {
    return supHasLocalChange() ? '<div class="sup-tool-foot"><button type="button" class="btn ghost sm" data-act="supReset">기본 목록으로 되돌리기</button></div>' : "";
  }
  /* v122: ★ 즐겨찾기 두 묶음 카드 — 왼쪽 ★ 자전거 수입사(민트 헤더) · 오른쪽 ★ 부품 · 용품 수입사(블루 헤더) */
  function supplierFavCardHtml(kind, items) {
    var head = kind === "bike" ? "★ 자전거 수입사 <small>(완성차)</small>" : "★ 부품 · 용품 수입사";
    return '<section class="card sup-group sup-fav-card sup-fav-' + kind + '" data-fav="' + kind + '" data-cat="' + h(SUP_FAV_LABEL[kind]) + '">' +
      '<div class="sup-group-head"><b>' + head + '</b><span>' + items.length + '곳</span></div>' +
      items.map(function (s) { return supplierRowHtml(s); }).join("") +
      '</section>';
  }
  function refreshSuppliersList() {
    var box = el("supList");
    if (!box) return;
    var all = supplierList();
    var total = all.length;
    var favAll = all.filter(function (s) { return !!s.fav; });
    var mainN = favAll.length;
    var bikeAll = favAll.filter(function (s) { return s.fav === "bike"; }).length;
    var partsAll = favAll.filter(function (s) { return s.fav === "parts"; }).length;
    var list = supplierFiltered();
    var sum = el("supSummary");
    if (sum) {
      if (UI.sup.cat === SUP_MAIN_KEY) sum.innerHTML = (UI.sup.q ? '검색 결과 <b>' + list.length + '</b>곳 <span>/ ' + SUP_MAIN_LABEL + ' ' + mainN + '곳</span>'
        : SUP_MAIN_LABEL + ' <b>' + list.length + '</b>곳 <span>/ 전체 ' + total + '곳 · 자전거 ' + bikeAll + ' · 부품·용품 ' + partsAll + ' · 가나다순</span>');
      else if (UI.sup.q || UI.sup.cat) sum.innerHTML = '검색 결과 <b>' + list.length + '</b>곳 <span>/ 전체 ' + total + '곳 · 가나다순</span>';
      else sum.innerHTML = '전체 <b>' + total + '</b>곳 <span>· ' + SUP_MAIN_LABEL + ' ' + mainN + '곳 (자전거 ' + bikeAll + ' · 부품·용품 ' + partsAll + ') 먼저 · 가나다순 정렬</span>';
    }
    if (!list.length) {
      box.innerHTML = '<div class="empty sup-empty"><b>조건에 맞는 거래처가 없습니다</b>검색어나 분류를 바꾸거나 <b>＋ 거래처 추가</b>로 넣어 보세요.</div>';
      return;
    }
    var html = "", rest = list, hasFav = false;
    /* v122: 전체 보기·★ 즐겨찾기 보기 — 맨 위에 두 묶음을 반반 카드로 나란히 (PC ≥1024px 2열 · 모바일 1열) */
    if (!UI.sup.cat || UI.sup.cat === SUP_MAIN_KEY) {
      var bike = list.filter(function (s) { return s.fav === "bike"; }).sort(supMainCompare);
      var parts = list.filter(function (s) { return s.fav === "parts"; }).sort(supMainCompare);
      if (bike.length || parts.length) {
        hasFav = true;
        var bothFav = !!(bike.length && parts.length);
        html += '<div class="sup-fav-grid' + (bothFav ? " has-sup-split" : "") + '"' + (bothFav ? ' data-split-root="sup"' : "") + '>' +
          (bike.length ? supplierFavCardHtml("bike", bike) : "") +
          (bothFav ? '<div class="pane-split sup-split" id="supSplit" data-split="sup" role="separator" aria-orientation="vertical" aria-label="자전거 수입사와 부품·용품 수입사 카드 너비 조절" aria-valuemin="240" aria-valuemax="900" aria-valuenow="400" tabindex="0" title="좌우 드래그로 너비 조절 · 더블클릭 기본값"><span class="pane-split-grip" aria-hidden="true"></span></div>' : "") +
          (parts.length ? supplierFavCardHtml("parts", parts) : "") +
          '</div>';
      }
      rest = UI.sup.cat === SUP_MAIN_KEY ? [] : list.filter(function (s) { return !s.fav; });
    }
    /* v49: 나머지 거래처는 분류 헤더로 쪼개지 않고 한 목록으로 가나다순 (분류는 각 행의 작은 배지로 표시) */
    if (rest.length) {
      var inCat = !!(UI.sup.cat && UI.sup.cat !== SUP_MAIN_KEY);
      var title = inCat ? UI.sup.cat : (hasFav ? "그 외 거래처" : "전체 거래처");
      html += '<section class="card sup-group sup-group-all" data-cat="' + h(inCat ? UI.sup.cat : "all") + '"><div class="sup-group-head"><b>' + h(title) + '</b><span>' + rest.length + '곳 · 가나다순</span></div>';
      rest.forEach(function (s) { html += supplierRowHtml(s); });
      html += '</section>';
    }
    box.innerHTML = html;
    try { applyPaneSplit("sup"); } catch (e) { } /* v125: 즐겨찾기 두 카드 사이 스플리터 폭 복원 */
  }
  /* 분류 드롭다운·요약·목록을 한 번에 다시 그린다 (v49) — 검색창·추가 폼은 그대로 둔다 */
  function paintSuppliers() {
    var sel = el("supCatSel");
    if (sel) {
      sel.innerHTML = supplierCatOptionsHtml();
      if (sel.value !== (UI.sup.cat || "")) { UI.sup.cat = sel.value || ""; UI.sup.edit = null; }
    }
    var foot = el("supFoot");
    if (foot) foot.innerHTML = supplierFootHtml();
    refreshSuppliersList();
    var ef = el("supEditForm");
    if (ef) ef.addEventListener("submit", function (e) { e.preventDefault(); saveSupplierEdit(ef.getAttribute("data-id")); });
  }
  function bindSuppliers() {
    var q = el("supQ"), timer;
    if (q) q.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { UI.sup.q = q.value; paintSuppliers(); }, 110);
    });
    var catSel = el("supCatSel");
    if (catSel) catSel.addEventListener("change", function () {
      UI.sup.cat = catSel.value || "";
      UI.sup.edit = null;
      paintSuppliers();
    });
    var form = el("supAddForm");
    if (form) form.addEventListener("submit", function (e) { e.preventDefault(); addSupplier(); });
    /* v122: 거래처 추가 폼 — 분류를 고르면 즐겨찾기 묶음을 자동 분류 (제조·완성차 → 자전거, 부품·도매·의류·용품 → 부품·용품) */
    var addCat = el("supCat");
    if (addCat) addCat.addEventListener("change", function () {
      var f = el("supAddFav");
      var sug = supFavAuto(addCat.value || "기타", true);
      if (f && sug) f.value = sug;
    });
    paintSuppliers();
    if (UI.sup.add) { var n = el("supName"); if (n) n.focus(); }
  }
  function viewSuppliers() {
    return '<div class="view-head sup-head thin">' +
        '<button type="button" class="btn sm ' + (UI.sup.add ? "lime" : "ghost") + ' sup-add-toggle" data-act="supAddToggle" aria-expanded="' + (UI.sup.add ? "true" : "false") + '">＋ 거래처 추가</button></div>' +
      (UI.sup.add ? supplierAddHtml() : "") +
      '<section class="card sup-tools">' +
        '<div class="sup-searchrow"><div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
          '<input id="supQ" type="search" placeholder="거래처 · 취급품목 · 주소 검색" autocomplete="off" value="' + h(UI.sup.q) + '" /></div></div>' +
        '<div class="sup-catrow"><label class="sup-catlabel" for="supCatSel">분류</label>' +
          '<select class="select-mini sup-cat-select" id="supCatSel" aria-label="분류 선택">' + supplierCatOptionsHtml() + '</select></div>' +
        '<div class="sup-summary" id="supSummary"></div>' +
        '<div id="supFoot">' + supplierFootHtml() + '</div>' +
      '</section>' +
      '<div id="supList" class="sup-list"></div>';
  }
  /* 출퇴근 상태 한 줄 — 오늘 근무중인 사람 수 */
  function attBadgeText() {
    var today = K.today();
    var rows = attAll().filter(function (r) { return r.날짜 === today; });
    if (!rows.length) return "출근 전";
    var on = rows.filter(function (r) { return K.attStatus(r, attNowMin()) === "근무중"; }).length;
    return on ? "근무중 " + on + "명" : "오늘 " + rows.length + "명";
  }

  function chartCard() {
    var isSales = UI.chart === "sales";
    var series = K.monthSeries(isSales ? salesAll() : repairs(), isSales ? "계약일" : "접수일", isSales ? "결제총액" : "결제예정총액", 6);
    var vals = series.map(function (s) { return isSales ? s.value : s.count; });
    var max = Math.max.apply(null, vals.concat([1]));
    var sum = vals.reduce(function (a, b) { return a + b; }, 0);
    var cur = K.monthKey(K.today());
    var bars = series.map(function (s, i) {
      var v = vals[i];
      var pct = Math.max(v > 0 ? 4 : 2, (v / max) * 100);
      var label = v ? (isSales ? K.man(v) : K.comma(v)) : "0";
      return '<div class="bar-col"><span class="bar-val">' + label + '</span>' +
        '<i class="bar' + (v ? "" : " dim") + '" style="height:' + pct.toFixed(1) + '%"></i></div>';
    }).join("");
    var axis = series.map(function (s) { return "<span>" + h(s.label) + "</span>"; }).join("");
    return '<section class="card chart-card">' +
      '<div class="chart-top"><div><h2>월별 ' + (isSales ? "매출" : "정비 건수") + "</h2>" +
        '<p class="chart-sum">최근 6개월 ' + (isSales ? K.won(sum) : K.comma(sum) + "건") + "</p></div>" +
        '<div class="seg"><button type="button" data-act="chart" data-v="sales" class="' + (isSales ? "on" : "") + '">매출</button>' +
        '<button type="button" data-act="chart" data-v="repair" class="' + (isSales ? "" : "on") + '">정비</button></div></div>' +
      '<div class="bars">' + bars + "</div>" +
      '<div class="bar-axis">' + axis + "</div>" +
      "</section>";
  }


  /* ============================================================
     6-3. 매출현황 — 캘린더 · 그래프 · 상세
     ============================================================ */
  function statRange() {
    var st = UI.stats;
    return K.rangeOf(st.preset, K.today(), st.start, st.end);
  }
  function statKpis() {
    var st = UI.stats;
    return K.revenueKpis(salesAll(), repairs(), { range: statRange(), excludeCancel: st.excludeCancel });
  }

  /* v76: 결제수단별 정산 — 카드 · 현금 · 계좌이체 · 미분류.
     큰 숫자는 수금액(판매 입금액 + 정비 선금) 기준, 매출 총액이 다르면 보조 줄에 함께 적는다.
     기간별 수정값은 이 기기 localStorage 에만 저장한다. */
  var PAY_ADJ_KEY = "ymbike.ops.paySettlementAdj.v1";
  var PAY_FILTERS = [["all", "전체"], ["card", "카드"], ["cash", "현금"], ["transfer", "계좌이체"], ["free", "무상"], ["unknown", "미분류"]];
  function payAdjRead() {
    try {
      var o = JSON.parse(localStorage.getItem(PAY_ADJ_KEY) || "{}");
      return (o && typeof o === "object" && !Array.isArray(o)) ? o : {};
    } catch (e) { return {}; }
  }
  function payAdjWrite(all) {
    try { localStorage.setItem(PAY_ADJ_KEY, JSON.stringify(all || {})); } catch (e) { }
  }
  function payAdjPeriodKey(range) {
    return String((range && range.start) || "") + "_" + String((range && range.end) || "");
  }
  function payAdjForRange(range) {
    var all = payAdjRead(), v = all[payAdjPeriodKey(range)];
    return (v && typeof v === "object") ? v : null;
  }
  function payAdjValue(adj, key) {
    if (!adj) return null;
    var v = adj[key];
    if (v === null || v === undefined || String(v).trim() === "") return null;
    var n = K.num(v);
    return isFinite(n) ? n : null;
  }
  function statPayBreakdown(k) {
    return K.revenuePayBreakdown(null, null, { rows: k, pays: payOptions() });
  }
  function payCatOfRec(rec) { return K.payCategoryOf(rec, payOptions()); }
  function payChipSelectHtml(kind, rec, key) {
    var cat = payCatOfRec(rec);
    var ck = K.payCatKey(cat);
    var opts = ["카드", "현금", "계좌이체", "무상", "미분류"].map(function (c) {
      return '<option value="' + c + '"' + (c === cat ? " selected" : "") + ">" + c + "</option>";
    }).join("");
    return '<select class="pay-edit-sel pay-cat-' + ck + '" data-pay-kind="' + h(kind) + '" data-key="' + h(key) +
      '" aria-label="결제수단 변경" title="결제수단 변경">' + opts + "</select>";
  }
  function statRecRow(x) {
    var isSale = x.kind === "sale", r = x.rec;
    var typeBadge = isSale ? '<span class="badge s5">판매</span>' : '<span class="badge s1">정비</span>';
    var bike = [r.수입사, r.모델명].filter(Boolean).join(" ");
    var meta = isSale ? bike : (bike + (bike && r.접수내용 ? " " : "") + (r.접수내용 || ""));
    var amt = isSale ? r.결제총액 : r.결제예정총액;
    return '<div class="row stat-rec">' +
      '<button class="stat-rec-hit" type="button" data-act="' + (isSale ? "openSale" : "openRepair") + '" data-key="' + h(r.__key) + '">' +
        '<div style="min-width:0"><div class="r-top"><span class="r-name">' + h(r.고객명 || "고객 미기재") + "</span>" + typeBadge + "</div>" +
        '<div class="r-meta">' + h(meta) + "</div></div>" +
        '<div class="r-right"><span class="r-amount num">' + h(K.won(amt)) + '</span><span class="r-date">' + h(K.shortDate(x.date)) + "</span></div>" +
      "</button>" +
      payChipSelectHtml(x.kind, r, r.__key) +
      "</div>";
  }
  function statPayCardHtml(bd, adj) {
    var cur = UI.stats.payFilter || "all";
    var cells = bd.list.map(function (b) {
      var adjN = b.key === "unknown" ? null : payAdjValue(adj, b.key);
      var isAdj = adjN !== null;
      var mk = moneyKpi(isAdj ? adjN : b.paid);
      var sub = "판매 " + K.man(b.salePaid) + " · 정비 " + K.man(b.repPaid);
      if (!isAdj && b.total !== b.paid) sub += " · 총액 " + K.won(b.total);
      return '<button type="button" class="pay-cell pay-cat-' + b.key + (cur === b.key ? " on" : "") + '" data-act="payFilter" data-v="' + b.key + '" aria-pressed="' + (cur === b.key ? "true" : "false") + '">' +
        '<span class="pay-cell-head"><span class="pay-label">' + h(b.label) + "</span>" +
          (isAdj ? '<span class="badge pay-adj-badge">수정됨</span>' : "") + "</span>" +
        '<span class="pay-value num">' + h(mk[0]) + "<small>" + h(mk[1]) + "</small></span>" +
        '<span class="pay-sub">' + h(sub) + "</span>" +
        (isAdj ? '<span class="pay-auto num">자동 집계 ' + h(K.won(b.paid)) + "</span>" : "") +
        '<span class="pay-cnt num">' + K.comma(b.count) + "건</span>" +
        "</button>";
    }).join("");
    var memo = adj && adj.memo ? '<p class="pay-memo">📝 ' + h(adj.memo) + "</p>" : "";
    return '<section class="card pay-card" id="payCard">' +
      '<div class="pay-head">' +
        '<div class="pay-title"><h2>💳 카드 · 현금 정산</h2>' +
          '<small>수금 기준 · ' + h(statRange().label) + " · 칸을 누르면 그 결제수단 상세 내역만</small></div>" +
        '<button type="button" class="btn sm ghost" id="payAdjOpen" data-act="payAdjOpen">정산 수정</button>' +
      "</div>" +
      '<div class="pay-grid">' + cells + "</div>" +
      memo +
      '<p class="pay-note">수정값은 이 기기에만 저장됩니다 · 구글 시트는 바뀌지 않습니다</p>' +
      "</section>";
  }
  function openPayAdjSheet() {
    var range = statRange();
    var k = statKpis();
    var bd = statPayBreakdown(k);
    var adj = payAdjForRange(range) || {};
    function fld(key, b) {
      var v = payAdjValue(adj, key);
      return '<label class="adj-field" for="adj_' + key + '"><span class="adj-label">' + h(b.label) + "</span>" +
        '<div class="adj-inp-wrap"><input class="inp" id="adj_' + key + '" type="text" inputmode="numeric" autocomplete="off" placeholder="' + h(K.comma(b.paid)) + '" value="' + (v === null ? "" : h(K.comma(v))) + '" /><span class="adj-unit">원</span></div>' +
        '<small class="adj-auto">자동 집계 ' + h(K.won(b.paid)) + " · " + K.comma(b.count) + "건</small></label>";
    }
    openSheet(
      '<h2 class="sheet-title">정산 금액 수정</h2>' +
      '<p class="sheet-sub">' + h(range.label) + " · " + h(K.shortDate(range.start)) + " ~ " + h(K.shortDate(range.end)) + " 기간의 카드 · 현금 · 계좌이체 · 무상 정산 금액을 직접 적습니다.</p>" +
      '<div class="adj-form" id="payAdjForm">' +
        fld("card", bd.card) + fld("cash", bd.cash) + fld("transfer", bd.transfer) + fld("free", bd.free) +
        '<label class="adj-field adj-memo" for="adj_memo"><span class="adj-label">메모</span>' +
          '<input class="inp" id="adj_memo" type="text" autocomplete="off" placeholder="예) 카드+현금 분할결제 보정 · 단말기 정산 기준" value="' + h(adj.memo || "") + '" /></label>' +
      "</div>" +
      '<p class="hint">빈 칸은 자동 집계 금액을 그대로 씁니다 · 이 기기에만 저장되고 구글 시트 · 다른 기기에는 반영되지 않습니다.</p>' +
      '<div class="sheet-actions adj-actions">' +
        '<button type="button" class="btn ghost" id="payAdjReset" data-act="payAdjReset">자동 집계로 되돌리기</button>' +
        '<button type="button" class="btn lime" id="payAdjSave" data-act="payAdjSave">저장</button>' +
      "</div>"
    );
  }
  function savePayAdj() {
    var range = statRange();
    var pkey = payAdjPeriodKey(range);
    var all = payAdjRead();
    var next = {};
    ["card", "cash", "transfer", "free"].forEach(function (key) {
      var inp = el("adj_" + key);
      if (!inp) return;
      var raw = String(inp.value == null ? "" : inp.value).trim();
      if (raw === "") return;
      next[key] = K.num(raw);
    });
    var memoInp = el("adj_memo");
    var memo = memoInp ? String(memoInp.value || "").trim() : "";
    if (memo) next.memo = memo;
    var has = Object.keys(next).length > 0;
    if (has) { next.at = Date.now(); all[pkey] = next; }
    else delete all[pkey];
    payAdjWrite(all);
    closeSheet();
    render();
    toast(has ? "정산 금액을 저장했습니다 · 이 기기에만 적용" : "정산 수정값을 지웠습니다");
  }
  function resetPayAdj() {
    var range = statRange();
    var pkey = payAdjPeriodKey(range);
    var all = payAdjRead();
    if (!all[pkey]) { toast("되돌릴 정산 수정값이 없습니다"); return; }
    confirmAction({
      title: "정산 수정 되돌리기",
      summary: range.label + " · " + K.shortDate(range.start) + " ~ " + K.shortDate(range.end),
      message: "이 기간에 직접 적은 카드 · 현금 · 계좌이체 · 무상 정산 금액과 메모를 지우고 자동 집계로 되돌립니다.",
      note: "이 기기에만 저장된 정산 수정값이며 구글 시트는 바뀌지 않습니다.",
      okText: "되돌리기"
    }).then(function (ok) {
      if (!ok) return;
      var all2 = payAdjRead();
      delete all2[pkey];
      payAdjWrite(all2);
      closeSheet();
      render();
      toast("자동 집계로 되돌렸습니다");
    });
  }
  /* v76: 건별 결제수단 즉시 수정 — 비고 한 칸 규칙(v60)대로 결제수단 + 메모를 다시 합쳐
     로컬에 바로 반영하고, 시트 행이면 queueEdit → pushLocal 로 같은 행의 비고만 고친다. */
  function quickSetPay(kind, key, newCat) {
    if (kind !== "repair" && kind !== "sale") return;
    var rec = findRecord(kind, key);
    if (!rec) return;
    newCat = String(newCat == null ? "" : newCat).trim();
    if (["카드", "현금", "계좌이체", "무상", "미분류"].indexOf(newCat) < 0) return;
    var oldNote = String(rec.비고 != null && rec.비고 !== "" ? rec.비고 : (rec.메모 || "")).trim();
    var sp = payMemoSplit(oldNote);
    var memo = sp.pay ? sp.memo : oldNote;
    var pay = newCat === "미분류" ? "" : newCat;
    var note = pay ? payMemoText(pay, memo) : memo;
    var fields = { 결제수단: pay, 비고: note };
    var orig = snapshotRecord(rec);
    var expect = K.expectFields(kind, orig);
    var local = isLocalRecord(kind, rec);
    updateRecord(rec, fields);
    var queued = false;
    if (K.rowOf(rec) !== null) {
      if (!local || rec.synced) queued = queueEdit(kind, rec, { 비고: note }, expect);
    } else if (!local) {
      saveLocalPatch(kind, rec, fields);
    }
    saveData();
    var who = String(rec.고객명 || rec.모델명 || "").trim();
    var msg = "결제수단 변경 · " + (who ? who + " → " : "") + newCat;
    if (UI.tab === "revenue") {
      var sy = window.scrollY || 0;
      render();
      try { window.scrollTo(0, sy); } catch (e) { }
    }
    if (queued || pendingCount() > 0) autoPushPending(msg);
    else toast(msg);
  }
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var sel = t.closest(".pay-edit-sel");
    if (!sel) return;
    quickSetPay(sel.getAttribute("data-pay-kind"), sel.getAttribute("data-key"), sel.value);
  });
  function viewRevenue() {
    var st = UI.stats;
    var range = statRange();
    var k = statKpis();
    var payBd = statPayBreakdown(k);
    var payAdj = payAdjForRange(range);
    var presets = [["today", "오늘"], ["week", "이번 주"], ["month", "이번 달"], ["year", "올해"], ["custom", "직접"]];
    var pills = presets.map(function (p) {
      return '<button type="button" class="pill' + (st.preset === p[0] ? " on" : "") + '" data-act="statRange" data-v="' + p[0] + '">' + p[1] + "</button>";
    }).join("");
    var custom = st.preset === "custom"
      ? '<div class="range-dates">' +
          '<input type="date" class="inp sm" id="statStart" value="' + h(st.start || range.start) + '" />' +
          '<span class="muted">~</span>' +
          '<input type="date" class="inp sm" id="statEnd" value="' + h(st.end || range.end) + '" />' +
        "</div>"
      : "";
    var total = moneyKpi(k.total), collected = moneyKpi(k.collected), rest = moneyKpi(k.receivable);
    var kpi = [
      { cls: "hl", label: "총 매출액", v: total[0], u: total[1], sub: "판매 " + K.man(k.saleTotal) + " · 정비 " + K.man(k.repTotal) },
      { cls: "", label: "수금액", v: collected[0], u: collected[1], sub: "판매 " + K.man(k.salePaid) + " · 정비 " + K.man(k.repPaid) },
      { cls: "", label: "미수금", v: rest[0], u: rest[1], sub: "이 기간 잔금+잔액 · " + K.comma(k.count) + "건" }
    ].map(function (x) {
      return '<article class="kpi ' + x.cls + '"><span class="k-label">' + h(x.label) + '</span>' +
        '<span class="k-value num">' + h(x.v) + "<small>" + h(x.u) + '</small></span>' +
        '<span class="k-sub">' + h(x.sub) + "</span></article>";
    }).join("");
    var views = [["cal", "📅 캘린더"], ["graph", "📊 그래프"], ["detail", "📋 상세"]];
    var seg = views.map(function (v) {
      return '<button type="button" class="' + (st.view === v[0] ? "on" : "") + '" data-act="statView" data-v="' + v[0] + '">' + v[1] + "</button>";
    }).join("");

    return '<div class="view-head thin">' +
        '<a class="back-link" href="#/hub" data-nav="hub">← 내역·업무</a>' +
        '<span class="view-meta">' + h(range.label) + " " + h(K.shortDate(range.start)) + " ~ " + h(K.shortDate(range.end)) + " · " + K.comma(k.count) + "건</span></div>" +
      '<div class="stat-filters">' +
        '<div class="pill-row">' + pills + '</div>' +
        custom +
        '<label class="switch-row"><input type="checkbox" id="statCancel"' + (st.excludeCancel ? " checked" : "") + ' /> 취소 제외</label>' +
      "</div>" +
      '<div class="kpis three">' + kpi + "</div>" +
      statPayCardHtml(payBd, payAdj) +
      '<div class="seg stat-seg">' + seg + "</div>" +
      (st.view === "cal" ? statCalendar(k) : st.view === "graph" ? statGraph(k, range) : statDetail(k, range));
  }

  /* 월 캘린더 — 칸마다 판/정/합. 날짜를 누르면 그 날 내역 */
  function statCalendar(k) {
    var g = K.calendarGrid(UI.stats.month);
    var mStart = g.key + "-01", mEnd = K.monthEnd(g.key);
    var mk = K.revenueKpis(salesAll(), repairs(), { range: { start: mStart, end: mEnd }, excludeCancel: UI.stats.excludeCancel });
    var days = K.dailySeries(null, null, { rows: mk });
    var byDate = {};
    days.forEach(function (d) { byDate[d.date] = d; });
    var today = K.today();
    var heads = ["일", "월", "화", "수", "목", "금", "토"].map(function (w, i) {
      return '<span class="cal-wd' + (i === 0 ? " sun" : i === 6 ? " sat" : "") + '">' + w + "</span>";
    }).join("");
    var cells = g.cells.map(function (c) {
      var d = byDate[c.date];
      var lines = K.cellLines(d).map(function (l) { return '<i class="cl ' + l.k + '">' + h(l.t) + "</i>"; }).join("");
      return '<button type="button" class="cal-cell' + (c.inMonth ? "" : " out") + (c.date === today ? " today" : "") + (d ? " has" : "") + (UI.stats.day === c.date ? " sel" : "") + '"' +
        ' data-act="statDay" data-date="' + h(c.date) + '"><span class="cc-d">' + c.day + "</span>" + lines + "</button>";
    }).join("");
    var sum = mk.total;
    return '<section class="card cal-card">' +
      '<div class="cal-top"><button type="button" class="cal-nav" data-act="statMonth" data-d="-1" aria-label="이전 달">‹</button>' +
        '<div class="cal-title"><b>' + h(g.label) + "</b><small>합 " + h(K.man(sum)) + "원 · " + K.comma(mk.count) + "건</small></div>" +
        '<button type="button" class="cal-nav" data-act="statMonth" data-d="1" aria-label="다음 달">›</button></div>' +
      '<div class="cal-head">' + heads + "</div>" +
      '<div class="cal-grid">' + cells + "</div>" +
      '<p class="cal-legend"><span class="lg sale">판 판매</span><span class="lg repair">정 정비</span><span class="lg total">합 합계</span></p>' +
      "</section>" +
      statDayPanel(mk);
  }
  function statDayPanel(mk) {
    var day = UI.stats.day;
    if (!day) return '<p class="hint" style="margin:10px 2px">날짜를 누르면 그 날 판매·정비 내역이 아래에 나옵니다.</p>';
    var sl = (mk.sales || []).filter(function (r) { return String(r.계약일 || "").slice(0, 10) === day; });
    var rp = (mk.repairs || []).filter(function (r) { return String(r.접수일 || "").slice(0, 10) === day; });
    var saleSum = K.sumField(sl, "결제총액"), repSum = K.sumField(rp, "결제예정총액");
    var rows = sl.map(function (r) {
      return statRecRow({ kind: "sale", date: r.계약일, rec: r });
    }).concat(rp.map(function (r) {
      return statRecRow({ kind: "repair", date: r.접수일, rec: r });
    })).join("");
    return '<section class="card day-card">' +
      '<div class="sec-head" style="margin:0 0 8px"><h2>' + h(K.dateText(day)) + '</h2>' +
        '<button type="button" class="btn sm ghost" data-act="statDayClose">닫기</button></div>' +
      '<div class="day-sum"><span>판매 <b>' + h(K.man(saleSum)) + '원</b></span><span>정비 <b>' + h(K.man(repSum)) + '원</b></span><span>합계 <b class="lime">' + h(K.man(saleSum + repSum)) + "원</b></span></div>" +
      (rows ? '<div class="rows">' + rows + "</div>" : '<div class="empty"><b>이 날 기록이 없습니다</b></div>') +
      "</section>";
  }
  /* 그래프 — 하루(또는 달)마다 판매·정비를 겹쳐 쌓은 막대 */
  function statGraph(k, range) {
    var days = K.diffDays(range.end, range.start);
    var byMonth = days !== null && days > 62;
    var series = byMonth ? K.monthlySeries(null, null, { rows: k }) : K.dailySeries(null, null, { rows: k });
    if (!series.length) return '<section class="card chart-card"><div class="empty"><b>이 기간에 매출이 없습니다</b>기간을 바꿔 보세요.</div></section>';
    var max = 1;
    series.forEach(function (s) { if (s.total > max) max = s.total; });
    var step = byMonth ? 1 : Math.ceil(series.length / 12);
    var bars = series.map(function (s, i) {
      var barPx = Math.max(2, Math.round((s.total / max) * 140));
      var salePx = s.total ? Math.round(barPx * (s.sale / s.total)) : 0;
      var repPx = barPx - salePx;
      var label = byMonth ? h(s.label) : String(+String(s.date).slice(8, 10));
      var show = byMonth || (i % step === 0) || i === series.length - 1;
      return '<div class="bar-col2" title="' + h(s.date + " " + K.comma(s.total) + "원") + '">' +
        '<span class="bar-val2">' + (s.total ? h(K.man(s.total)) : "") + "</span>" +
        '<div class="stack2" style="height:' + barPx + 'px">' +
          '<i class="b-rep" style="height:' + repPx + 'px"></i>' +
          '<i class="b-sale" style="height:' + salePx + 'px"></i>' +
        "</div>" +
        '<span class="bar-lb">' + (show ? label : "") + "</span></div>";
    }).join("");
    var total = K.sumField(series, "sale") + K.sumField(series, "repair");
    return '<section class="card chart-card">' +
      '<div class="chart-top"><div><h2>' + (byMonth ? "월별" : "일별") + ' 판매 · 정비</h2>' +
        '<p class="chart-sum">합계 ' + K.won(total) + " · 최대 " + h(K.man(max)) + '원</p></div>' +
        '<div class="legend2"><span class="lg sale">판매</span><span class="lg repair">정비</span></div></div>' +
      '<div class="bars2-wrap">' + bars + "</div></section>";
  }
  /* 상세 — 품목별 매출과 기록 목록 */
  function statDetail(k, range) {
    var items = K.topItems(null, null, { rows: k }, 8);
    var itemRows = items.map(function (it) {
      var pct = k.total ? Math.round((it.amount / k.total) * 100) : 0;
      return '<div class="top-row"><span class="tr-label">' + h(it.label) + '</span>' +
        '<span class="tr-bar"><i style="width:' + Math.max(2, pct) + '%"></i></span>' +
        '<span class="tr-amt num">' + h(K.man(it.amount)) + '<small>' + it.count + "건</small></span></div>";
    }).join("");
    var recsAll = (k.sales || []).map(function (r) { return { kind: "sale", date: r.계약일, rec: r }; })
      .concat((k.repairs || []).map(function (r) { return { kind: "repair", date: r.접수일, rec: r }; }))
      .sort(function (a, b) { return String(b.date || "").localeCompare(String(a.date || "")); });
    var pf = UI.stats.payFilter || "all";
    var recs = pf === "all" ? recsAll : recsAll.filter(function (x) { return K.payCatKey(payCatOfRec(x.rec)) === pf; });
    var pfl = (PAY_FILTERS.filter(function (f) { return f[0] === pf; })[0] || PAY_FILTERS[0])[1];
    var payBar = '<div class="pay-filterbar" id="payFilterBar" role="group" aria-label="결제수단 필터">' +
      PAY_FILTERS.map(function (f) {
        return '<button type="button" class="pill' + (pf === f[0] ? " on" : "") + '" data-act="statPayFilter" data-v="' + f[0] + '" aria-pressed="' + (pf === f[0] ? "true" : "false") + '">' + f[1] + "</button>";
      }).join("") + "</div>";
    var limit = 30;
    var list = recs.slice(0, limit).map(function (x) { return statRecRow(x); }).join("");
    return '<section class="card detail-card">' +
      '<div class="sec-head"><h2>품목별 매출</h2><span class="muted">' + h(range.label) + "</span></div>" +
      (itemRows || '<div class="empty"><b>기록이 없습니다</b></div>') +
      '<div class="breakdown"><span>판매 <b>' + K.won(k.saleTotal) + "</b> <small>" + K.comma(k.saleCount) + "건</small></span>" +
        '<span>정비 <b>' + K.won(k.repTotal) + "</b> <small>" + K.comma(k.repCount) + "건</small></span></div>" +
      '</section>' +
      '<section class="card list-card"><div class="list-head"><div class="sec-head" style="margin:0"><h2>기록 <span class="muted">' + K.comma(recs.length) + "건" + (pf === "all" ? "" : " · " + h(pfl) + "만") + "</span></h2></div>" + payBar + "</div>" +
        '<div class="rows">' + (list || '<div class="empty"><b>' + (pf === "all" ? "기록이 없습니다" : h(pfl) + " 기록이 없습니다") + "</b></div>") + "</div>" +
        (recs.length > limit ? '<div class="more-row"><span class="muted">최근 ' + limit + "건만 표시 · 기간을 좁히면 더 볼 수 있습니다</span></div>" : "") +
      "</section>";
  }
  function bindRevenue() {
    var c = el("statCancel");
    if (c) c.addEventListener("change", function () { UI.stats.excludeCancel = !!c.checked; render(); });
    ["statStart", "statEnd"].forEach(function (id) {
      var n = el(id);
      if (!n) return;
      n.addEventListener("change", function () {
        UI.stats.start = (el("statStart") || {}).value || "";
        UI.stats.end = (el("statEnd") || {}).value || "";
        UI.stats.preset = "custom";
        render();
      });
    });
  }

  /* ============================================================
     6-4. 통합조회 — 판매·정비·동의서·미수금·자전거를 한 눈에 (상위 탭)
     ============================================================ */
  function custGroups() { return K.customerBook(salesAll(), repairs(), BASE.consent || []); }
  var CUST_FILTERS = [["all", "전체"], ["unpaid", "미수금"], ["repair", "정비"], ["sale", "판매"], ["consent", "동의서"]];
  var CUST_SORTS = [["recent", "최근 방문순"], ["total", "총 거래액순"], ["unpaid", "미수금순"], ["count", "건수순"]];
  function custBadges(g) {
    var out = [];
    if (g.saleN) out.push('<span class="badge s5">판매 ' + g.saleN + "</span>");
    if (g.repairN) out.push('<span class="badge s1">정비 ' + g.repairN + "</span>");
    if (g.consentN) out.push('<span class="badge s3">동의서 ' + g.consentN + "</span>");
    if (g.unpaid) out.push('<span class="badge due">미수금 ' + K.man(g.unpaid) + "</span>");
    if (g.cancelN) out.push('<span class="badge grey">취소 ' + g.cancelN + "</span>");
    return out.join("");
  }
  function custBikes(g) {
    var seen = {}, out = [], all = [];
    (g.sales || []).forEach(function (x) { all.push({ date: x.date, rec: x.rec }); });
    (g.repairs || []).forEach(function (x) { all.push({ date: x.date, rec: x.rec }); });
    all.sort(function (a, b) { return K.newestCompare(a.date, a.rec, b.date, b.rec); });
    all.forEach(function (x) {
      var t = [x.rec.수입사, x.rec.모델명].filter(Boolean).join(" ").trim();
      if (!t || seen[t]) return;
      seen[t] = 1; out.push(t);
    });
    return out;
  }
  function viewCustomers() {
    var filter = UI.cust.filter || "all", sort = UI.cust.sort || "recent";
    var pills = CUST_FILTERS.map(function (f) {
      return '<button type="button" class="pill' + (filter === f[0] ? " on" : "") + '" data-act="custFilter" data-v="' + f[0] + '">' + f[1] + "</button>";
    }).join("");
    var sorts = CUST_SORTS.map(function (s) {
      return '<button type="button" class="sort-btn' + (sort === s[0] ? " on" : "") + '" data-act="custSort" data-v="' + s[0] + '">' + s[1] + "</button>";
    }).join("");
    return '<div class="view-head thin cust-view-head">' +
        '<button class="btn ghost sm cust-refresh" type="button" data-act="custRefresh">↻ 시트 최신화</button></div>' +
      '<section class="card cust-search">' +
        '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
          '<input id="custQ" type="search" placeholder="고객명 · 번호 뒤 4자리 · 모델명" autocomplete="off" value="' + h(UI.cust.q) + '" /></div>' +
        '<div class="pill-row cust-pills">' + pills + "</div>" +
        '<div class="sorts cust-sorts">' + sorts + "</div>" +
        '<p class="hint" id="custHint"></p>' +
        '<div class="rows cust-rows" id="custList"></div>' +
      "</section>";
  }
  function custFiltered() {
    var groups = custGroups();
    var list = K.findCustomers(groups, UI.cust.q);
    list = K.filterCustomers(list, UI.cust.filter);
    list = K.sortCustomers(list, UI.cust.sort);
    return { groups: groups, list: list };
  }
  function refreshCustomerList() {
    var box = el("custList");
    if (!box) return;
    var got = custFiltered();
    var groups = got.groups, list = got.list;
    var limit = 40, shown = list.slice(0, limit);
    var hint = el("custHint");
    if (hint) {
      var fname = (CUST_FILTERS.filter(function (f) { return f[0] === UI.cust.filter; })[0] || CUST_FILTERS[0])[1];
      var sname = (CUST_SORTS.filter(function (s) { return s[0] === UI.cust.sort; })[0] || CUST_SORTS[0])[1];
      var totalN = K.comma(groups.length);
      if (UI.cust.q) hint.textContent = "검색 결과 " + K.comma(list.length) + "명 · 전체 " + totalN + "명 · " + sname;
      else if (UI.cust.filter === "all") hint.textContent = "전체 " + totalN + "명 · " + sname;
      else hint.textContent = fname + " " + K.comma(list.length) + "명 · 전체 " + totalN + "명 · " + sname;
    }
    if (!groups.length) {
      box.innerHTML = '<div class="empty"><b>고객 기록이 없습니다</b>' +
        (sheetConn().url && sheetConn().token ? "판매·정비를 등록하면 여기에 모입니다." : "시트를 연결하면 실제 고객 이름·번호로 볼 수 있습니다.") + "</div>";
      return;
    }
    box.innerHTML = shown.length ? shown.map(function (g) {
      return '<button class="row cust-row" type="button" data-act="openCust" data-key="' + h(g.key) + '">' +
        '<div style="min-width:0"><div class="r-top cust-top"><span class="r-name">' + h(g.name || "이름 없음") + "</span>" + (g.phone ? '<span class="r-tel">' + h(g.phone) + "</span>" : "") + custBadges(g) + "</div>" +
          '<div class="r-meta">' + h([g.brand, g.model].filter(Boolean).join(" ") || "자전거 기록 없음") + "</div></div>" +
        '<div class="r-right"><span class="r-amount num">' + (g.total ? K.man(g.total) + "원" : "–") + '</span>' +
          '<span class="r-date">' + h(g.lastDate ? K.shortDate(g.lastDate) + " " + K.weekday(g.lastDate) : "") + "</span></div></button>";
    }).join("") + (list.length > limit ? '<div class="more-row"><span class="muted">' + K.comma(list.length - limit) + "명 더 있습니다 · 검색어나 필터를 좁혀 보세요</span></div>" : "")
      : '<div class="empty"><b>조건에 맞는 고객이 없습니다</b>다른 필터나 검색어로 다시 찾아보세요.</div>';
  }
  function bindCustomers() {
    var q = el("custQ");
    if (!q) return;
    var timer;
    q.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { UI.cust.q = q.value; refreshCustomerList(); }, 110);
    });
    refreshCustomerList();
  }
  function refreshCustomersFromSheet(btn) {
    var conn = sheetConn();
    if (!conn.url || !conn.token) { toast("설정에서 시트 주소를 먼저 넣어 주세요", true); return; }
    if (btn) btn.disabled = true;
    var finish = function (msg, err) { if (btn) btn.disabled = false; updateSync(); toast(msg, err); };
    var job = pendingCount() > 0
      ? Promise.resolve().then(function () { return pushChain; }).then(function () { return pushLocal(conn); }).then(function () { dropSynced(); })
      : null;
    Promise.resolve(job)
      .then(function () { return pullSheet(conn, true); })
      .then(function () {
        dropSynced();
        SET.lastSync = new Date().toTimeString().slice(0, 5); saveSettings();
        render();
        finish("시트 최신 반영 완료");
      })
      .catch(function (err) { finish("새로고침 실패 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true); });
  }
  function openCustomerDetail(key) {
    var g = custGroups().filter(function (x) { return x.key === key; })[0];
    if (!g) return;
    CUST_OPEN_KEY = key;
    var tl = K.customerTimeline(g);
    var rows = tl.map(function (x) {
      var cls = x.kind === "sale" ? "s5" : x.kind === "repair" ? "s1" : "s3";
      var name = x.kind === "sale" ? "판매" : x.kind === "repair" ? "정비" : "동의서";
      var stName = x.kind === "sale" ? saleStatus(x.rec) : x.kind === "repair" ? repStatus(x.rec) : "";
      var rk = x.rec && x.rec.__key;
      var isConsent = x.kind === "consent";
      var headHtml = '<span class="tl-date">' + h(K.shortDate(x.date) || "–") + '</span>' +
        '<span class="tl-dot ' + x.kind + '"></span>';
      /* v67: 통합조회 고객 상세의 정비동의서 줄 — 줄을 누르면 동의서 상세(삭제 버튼 포함)가 열리고,
         오른쪽 삭제 버튼으로 통합조회에서 바로 지울 수도 있다. */
      if (isConsent && rk) {
        return '<div class="tl-row tl-consent-row">' + headHtml +
          '<span class="tl-body tl-consent-body">' +
            '<button type="button" class="tl-open" data-act="openConsent" data-key="' + h(rk) + '">' +
              '<span class="tl-top"><b>' + h(x.title) + '</b><span class="badge ' + cls + '">' + name + '</span></span>' +
              '<small class="tl-go">눌러서 상세 · 삭제 →</small>' +
            '</button>' +
            '<button type="button" class="btn danger sm tl-del" data-act="delConsent" data-key="' + h(rk) + '">삭제</button>' +
          '</span></div>';
      }
      var tap = !!rk;
      var tag = tap ? "button" : "div";
      var attrs = tap ? ' type="button" data-act="' + (x.kind === "sale" ? "openSale" : "openRepair") + '" data-key="' + h(rk) + '"' : "";
      var inner = headHtml +
        '<span class="tl-body"><span class="tl-top"><b>' + h(x.title) + '</b><span class="badge ' + cls + '">' + name + "</span>" +
          (x.canceled ? '<span class="badge grey">취소</span>' : (stName ? '<span class="badge ' + statusClass(stName) + '">' + h(stName) + "</span>" : "")) +
          "</span>" +
        (x.amount ? '<small>' + K.won(x.amount) + (!x.canceled && x.rest ? " · 미수 " + K.won(x.rest) : "") + "</small>" : (tap ? '<small class="tl-go">눌러서 상세 · 상태·결제 수정 →</small>' : "")) +
        "</span>";
      return "<" + tag + attrs + ' class="tl-row' + (tap ? " tl-tap" : "") + '">' + inner + "</" + tag + ">";
    }).join("");
    var bikes = custBikes(g);
    var tel = String(g.phone || "").replace(/[^\d]/g, "");
    openSheet(
      '<h2 class="sheet-title">' + h(g.name || "이름 없음") + '</h2>' +
      '<p class="sheet-sub">' + h(g.phone || "번호 없음") + (g.firstDate ? " · 첫 거래 " + h(K.shortDate(g.firstDate)) : "") + (g.lastDate ? " · 최근 " + h(K.shortDate(g.lastDate)) : "") + "</p>" +
      '<div class="cust-kv cust-kv-main">' +
        '<div class="cust-total"><span>총 거래액</span><b>' + h(K.man(g.total)) + '</b><small>원 · 누적</small></div>' +
        '<div class="' + (g.unpaid ? "warn" : "") + '"><span>미수금</span><b>' + h(g.unpaid ? K.man(g.unpaid) : "0") + "</b><small>원</small></div>" +
        '<div><span>판매</span><b>' + g.saleN + '건</b><small>' + h(K.man(g.saleTotal)) + "원</small></div>" +
        '<div><span>정비</span><b>' + g.repairN + '건</b><small>' + h(K.man(g.repTotal)) + "원</small></div>" +
      "</div>" +
      '<p class="hint" style="margin:0 0 8px">동의서 ' + g.consentN + "건" + (g.cancelN ? " · 취소 " + g.cancelN + "건" : "") + "</p>" +
      (bikes.length ? '<p class="kicker" style="margin:10px 0 5px">자전거 ' + bikes.length + '대</p><div class="cust-bikes">' + bikes.slice(0, 8).map(function (b) { return '<span class="badge grey">' + h(b) + "</span>"; }).join("") + (bikes.length > 8 ? '<span class="badge grey">+' + (bikes.length - 8) + "</span>" : "") + "</div>" : "") +
      '<p class="kicker" style="margin:12px 0 7px">이력 ' + tl.length + "건 · 눌러서 상세·수정·삭제</p>" +
      '<div class="timeline">' + (rows || '<div class="empty"><b>이력이 없습니다</b></div>') + "</div>" +
      '<div class="sheet-actions cust-actions" style="margin-top:12px">' +
        '<button class="btn lime" type="button" data-act="custNewRepair" data-key="' + h(g.key) + '">새 정비접수</button>' +
        '<button class="btn" type="button" data-act="custNewSale" data-key="' + h(g.key) + '">새 판매등록</button>' +
        (tel ? '<a class="btn ghost" href="tel:' + h(tel) + '">전화</a>' : "") +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      "</div>"
    );
  }
  /* 고객을 폼에 채워 새 접수·판매로 — 고객명·전화·브랜드·모델까지 */
  function prefillCustomer(kind, key) {
    var g = custGroups().filter(function (x) { return x.key === key; })[0];
    if (!g) return;
    PREFILL.cust = g.name || "";
    PREFILL.phone = g.tel || g.phone || "";
    PREFILL.brand = g.brand || "";
    PREFILL.model = g.model || "";
    PREFILL.memo = "";
    if (EDIT) EDIT = null;
    closeSheet();
    go(kind === "sale" ? "sale" : "repair");
    toast((g.name || "고객") + "님 정보를 " + (kind === "sale" ? "판매등록" : "정비접수") + " 폼에 채웠습니다");
  }

  /* ============================================================
     6-5. 출퇴근 — 이 기기 localStorage 원장 (구글 시트 연동 없음, v30)
     ============================================================ */
  var ATT = { me: "", month: K.monthKey(K.today()) };
  function parseEvents(v) {
    if (!v) return [];
    if (typeof v === "object" && v.length !== undefined) return v;
    try { var o = JSON.parse(String(v)); return o && o.length !== undefined ? o : []; } catch (e) { return []; }
  }
  function attKey(date, staff) { return String(date) + "|" + String(staff); }
  /* 예전 버전이 시트에서 받아 로컬 스냅샷에 캐시해 둔 출퇴근만 이 기기 원장으로 한 번 옮긴다 (네트워크 없음) */
  function migrateAttCache(rows) {
    var changed = false;
    if (!S.att) S.att = {};
    (rows || []).forEach(function (r) {
      if (!r) return;
      var date = String(r.날짜 || "").slice(0, 10);
      var staff = String(r.직원 || "");
      if (!date || !staff) return;
      var key = attKey(date, staff);
      if (S.att[key]) return;
      var raw = (r.events && r.events.length) ? r.events : parseEvents(r.이벤트);
      var ev = K.attEvents({ events: raw, 출근: r.출근, 외출: r.외출, 복귀: r.복귀, 퇴근: r.퇴근 })
        .map(function (e) { return [e.label, e.time]; });
      if (!ev.length) return;
      S.att[key] = { events: ev, note: r.비고 || "" };
      changed = true;
    });
    if (changed) saveData();
    return changed;
  }
  /* 이 기기에 저장된 출퇴근만 모은다 */
  function attAll() {
    var out = [];
    Object.keys(S.att || {}).forEach(function (k) {
      var e = S.att[k] || {};
      if (!e.events || !e.events.length) return;
      var cut = k.indexOf("|");
      out.push({ 날짜: k.slice(0, cut), 직원: k.slice(cut + 1), events: e.events, 비고: e.note || "", 출처: "로컬" });
    });
    out.sort(function (a, b) { return String(a.날짜).localeCompare(String(b.날짜)) || String(a.직원).localeCompare(String(b.직원)); });
    return out;
  }
  function attTodayStaff() {
    return ATT.me || SET.staff || "고상일";
  }
  function attRowOf(date, staff) {
    var hit = attAll().filter(function (r) { return r.날짜 === date && r.직원 === staff; })[0];
    return hit || { 날짜: date, 직원: staff, events: [], 비고: "" };
  }
  function attNowMin() { var d = new Date(); return d.getHours() * 60 + d.getMinutes(); }
  function attStateClass(st) {
    if (st === "근무중") return "on";
    if (st === "외출중") return "out";
    if (st === "퇴근") return "done";
    return "idle";
  }
  function attStaffList() {
    var list = [];
    Object.keys(S.att || {}).forEach(function (k) {
      var nm = k.slice(k.indexOf("|") + 1);
      if (nm && list.indexOf(nm) < 0) list.push(nm);
    });
    var me = SET.staff || "고상일";
    if (me && list.indexOf(me) < 0) list.unshift(me);
    return list.length ? list : [me];
  }
  function viewAttendance() {
    var staff = attTodayStaff();
    var today = K.today();
    var row = attRowOf(today, staff);
    var m = K.attMinutes(row, attNowMin());
    var st = m.state;
    var acts = K.attNextActions(row);
    var btn = function (label, cls) {
      return '<button type="button" class="btn ' + cls + '" data-act="attPunch" data-v="' + label + '"' + (acts.indexOf(label) < 0 ? " disabled" : "") + ">" + label + "</button>";
    };
    var staffChips = attStaffList().length > 1 ? '<div class="chip-row" style="margin-bottom:10px">' + attStaffList().map(function (nm) {
      return '<button type="button" class="chip' + (nm === staff ? " on" : "") + '" data-act="attStaff" data-v="' + h(nm) + '">' + h(nm) + "</button>";
    }).join("") + "</div>" : "";
    var times = [
      ["출근", m.inAt], ["외출", null], ["복귀", null], ["퇴근", m.outAt]
    ];
    var ev = K.attEvents(row);
    times[1][1] = (ev.filter(function (e) { return e.label === "외출"; }).pop() || {}).at;
    times[2][1] = (ev.filter(function (e) { return e.label === "복귀"; }).pop() || {}).at;
    var timeHtml = times.map(function (t) {
      var v = t[1] === null || t[1] === undefined ? "–" : K.pad2(Math.floor(t[1] / 60)) + ":" + K.pad2(t[1] % 60);
      return '<div class="att-t"><span>' + t[0] + '</span><b class="num">' + h(v) + "</b></div>";
    }).join("");

    return staffChips +
      '<section class="card att-card">' +
        '<div class="att-top"><div class="att-who"><span class="kicker">' + h(K.dateText(today)) + '</span><strong>' + h(staff) + "</strong></div>" +
          '<span class="att-badge ' + attStateClass(st) + '">' + h(st) + "</span></div>" +
        '<div class="att-times">' + timeHtml + "</div>" +
        '<div class="att-net"><span>오늘 근무</span><b class="num">' + h(K.hmText(m.gross)) + "</b>" +
          (m.outing ? '<small>외출 ' + h(K.hmText(m.outing)) + " · " + m.count + "회 · 실근무 " + h(K.hmText(m.net)) + "</small>" : "") + "</div>" +
        '<div class="att-actions">' + btn("출근", "lime") + btn("외출", "") + btn("복귀", "") + btn("퇴근", "ghost") + "</div>" +
        '<p class="hint" style="margin-top:6px">이 기기에만 저장 · 시트 연동 없음</p>' +
      "</section>" +
      attMonth() +
      attRecent();
  }
  function attMonth() {
    var g = K.calendarGrid(ATT.month);
    var staff = attTodayStaff();
    var rows = attAll().filter(function (r) { return r.직원 === staff; });
    var sum = K.attSummary(rows, g.key, attNowMin());
    var today = K.today();
    var cells = g.cells.map(function (c) {
      var m = sum.byDay[c.date];
      var cls = "";
      var label = "";
      if (m) {
        cls = m.open && c.date < today ? "out" : m.state === "근무중" ? "on" : m.state === "외출중" ? "out" : "done";
        label = m.gross ? K.hmText(m.gross).replace("시간", "h").replace("분", "m").replace(/\s/g, "") : "·";
      }
      return '<button type="button" class="att-cell' + (c.inMonth ? "" : " out") + (c.date === today ? " today" : "") + (m ? " has " + cls : "") + '"' +
        ' data-act="attDay" data-date="' + h(c.date) + '"><span>' + c.day + "</span>" + (label ? "<i>" + h(label) + "</i>" : "") + "</button>";
    }).join("");
    var heads = ["일", "월", "화", "수", "목", "금", "토"].map(function (w) { return "<span>" + w + "</span>"; }).join("");
    return '<section class="card cal-card att-month">' +
      '<div class="cal-top"><button type="button" class="cal-nav" data-act="attMonth" data-d="-1">‹</button>' +
        '<div class="cal-title"><b>' + h(g.label) + "</b><small>" + h(staff) + " 근무</small></div>" +
        '<button type="button" class="cal-nav" data-act="attMonth" data-d="1">›</button></div>' +
      '<div class="att-summary">' +
        '<div><span>근무일</span><b>' + sum.days + '일</b></div>' +
        '<div><span>총 근무</span><b>' + h(K.hmText(sum.gross)) + "</b></div>" +
        '<div><span>하루 평균</span><b>' + h(K.hmText(sum.avg)) + "</b></div>" +
        '<div><span>외출</span><b>' + sum.count + "회</b></div>" +
      "</div>" +
      '<div class="cal-head">' + heads + "</div>" +
      '<div class="cal-grid att-grid">' + cells + "</div>" +
      "</section>";
  }
  function attRecent() {
    var staff = attTodayStaff();
    var rows = attAll().filter(function (r) { return r.직원 === staff; }).slice(-10).reverse();
    var today = K.today();
    var html = rows.map(function (r) {
      var m = K.attMinutes(r, r.날짜 === today ? attNowMin() : null);
      var stTxt = (m.open && r.날짜 < today) ? "퇴근 미기록" : m.state;
      var cls = stTxt === "근무중" ? "s5" : stTxt === "외출중" || stTxt === "퇴근 미기록" ? "s2" : "grey";
      return '<button class="row" type="button" data-act="attDay" data-date="' + h(r.날짜) + '">' +
        '<div style="min-width:0"><div class="r-top"><span class="r-name">' + h(K.shortDate(r.날짜)) + " " + h(K.weekday(r.날짜)) + "</span>" +
          '<span class="badge ' + cls + '">' + h(stTxt) + "</span></div>" +
        '<div class="r-meta">' + h(K.attEvents(r).map(function (e) { return e.label + " " + e.time.slice(0, 5); }).join(" · ") || "기록 없음") + "</div></div>" +
        '<div class="r-right"><span class="r-amount num">' + h(K.hmText(m.gross)) + "</span></div></button>";
    }).join("");
    return '<section class="card list-card"><div class="list-head"><div class="sec-head" style="margin:0"><h2>최근 출퇴근 <span class="muted">' + h(staff) + "</span></h2></div></div>" +
      '<div class="rows">' + (html || '<div class="empty"><b>출퇴근 기록이 없습니다</b>위의 출근 버튼을 눌러 시작하세요.</div>') + "</div></section>";
  }
  function bindAttendance() {
    if (!ATT.me) ATT.me = SET.staff || "";
  }
  /* 하루 기록 고치기 — 이벤트 추가·삭제 */
  function openAttendanceDay(date) {
    var staff = attTodayStaff();
    var row = attRowOf(date, staff);
    var ev = K.attEvents(row);
    var m = K.attMinutes(row, date === K.today() ? attNowMin() : null);
    var list = ev.map(function (e, i) {
      return '<div class="ev-row"><span class="ev-t num">' + h(e.time.slice(0, 5)) + '</span><span class="ev-l">' + h(e.label) + "</span>" +
        '<button type="button" class="ev-del" data-act="attDel" data-date="' + h(date) + '" data-i="' + i + '" aria-label="지우기">×</button></div>';
    }).join("");
    openSheet(
      '<h2 class="sheet-title">' + h(K.dateText(date)) + " · " + h(staff) + '</h2>' +
      '<p class="sheet-sub">기록을 고치면 이 기기에 바로 저장됩니다. 근무 ' + h(K.hmText(m.gross)) +
        (m.outing ? " · 외출 " + h(K.hmText(m.outing)) + " · 실근무 " + h(K.hmText(m.net)) : "") + "</p>" +
      '<div class="ev-list">' + (list || '<div class="empty"><b>기록이 없습니다</b></div>') + "</div>" +
      '<div class="ev-add">' +
        '<select class="inp sm" id="attLabel">' + K.ATT_LABELS.map(function (l) { return '<option value="' + l + '">' + l + "</option>"; }).join("") + "</select>" +
        '<input class="inp sm" id="attTime" type="time" value="' + h(K.pad2(new Date().getHours()) + ":" + K.pad2(new Date().getMinutes())) + '" />' +
        '<button class="btn sm lime" type="button" data-act="attAdd" data-date="' + h(date) + '">추가</button>' +
      "</div>" +
      '<div class="sheet-actions" style="margin-top:12px"><button class="btn ghost" type="button" data-close="1">닫기</button></div>'
    );
  }
  /* 출퇴근 찍기 — 이 기기 localStorage 에만 저장한다 (시트로 보내지 않음) */
  function attPunch(label) {
    var staff = attTodayStaff();
    var date = K.today();
    var d = new Date();
    var time = K.pad2(d.getHours()) + ":" + K.pad2(d.getMinutes()) + ":" + K.pad2(d.getSeconds());
    var row = attRowOf(date, staff);
    var ev = K.attEvents(row).map(function (e) { return [e.label, e.time]; });
    ev.push([label, time]);
    var key = attKey(date, staff);
    S.att[key] = { events: ev, note: (S.att[key] || {}).note || "" };
    saveData();
    render();
    toast(label + " " + time.slice(0, 5) + " · " + staff + " · 이 기기에 저장");
  }
  function attSetEvents(date, staff, ev, msg) {
    var key = attKey(date, staff);
    if (!ev || !ev.length) delete S.att[key];
    else S.att[key] = { events: ev, note: (S.att[key] || {}).note || "" };
    saveData();
    render();
    if (el("sheet") && !el("sheet").hidden) openAttendanceDay(date);
    toast(msg + " · 이 기기에 저장");
  }

  /* ---------------------------------------------------------- 6-1-2. 발주 기록 (v123)
     발주한 것을 "나중에 뭘 얼마나 시켰는지" 찾는 기록장. 이 기기 localStorage 에만 저장한다.
     · 시트 '발주내역' 9열과 1:1 필드: 날짜 · 수입사 · 구분 · 품목명 · 수량 · 단가 · 금액 · 상태 · 메모
     · 수입사는 ★ 자전거·부품용품 즐겨찾기 → 그 외 거래처 → 직접입력 순서 (오타 방지)
     · 구분은 칩 한 번, 품목명은 자동완성(기본 후보 + 기존 재고 + 한 번 입력한 품목명 자동 학습)
     · 행을 누르면 상세 모달 — 입고 토글 · [닫기][삭제][수정] */
  var ORD_PAGE = 30; /* 한 번에 보여 줄 발주 기록 줄 수 (더 보기 30건씩) */
  function loadOrders() {
    var o = { items: [], learned: [], removed: [] };
    try {
      var raw = localStorage.getItem(ORDKEY);
      if (raw) {
        var v = JSON.parse(raw) || {};
        var arr = Array.isArray(v) ? v : (Array.isArray(v.items) ? v.items : []);
        o.items = arr.filter(function (r) { return r && typeof r === "object"; }).map(function (r) {
          var n = K.orderNorm(r);
          n.id = String(r.id || uid("o"));
          n.at = Number(r.at) || 0;
          return n;
        });
        if (v && Array.isArray(v.learned)) o.learned = v.learned.map(function (s) { return String(s == null ? "" : s).trim(); }).filter(Boolean);
        /* v124: × 로 지운 이전 입력 — 새로고침해도 다시 살아나지 않게 막아 둔다 */
        if (v && Array.isArray(v.removed)) o.removed = v.removed.map(function (s) { return K.orderNormText(s); }).filter(Boolean);
      }
    } catch (e) { /* 저장소를 못 쓰면 메모리로만 동작 */ }
    if (o.removed.length) o.learned = o.learned.filter(function (s) { return o.removed.indexOf(K.orderNormText(s)) < 0; });
    /* 예전 기록의 품목명도 자동 학습 목록에 합류시킨다 (× 로 지운 항목은 빼고) */
    o.items.forEach(function (it) { ordLearnPush(o.learned, it.품목명, o.removed); });
    return o;
  }
  function ordSaveLocal() {
    try { localStorage.setItem(ORDKEY, JSON.stringify(ORD)); } catch (e) { }
  }
  function ordLearnPush(list, name, removed) {
    var nm = String(name == null ? "" : name).trim();
    if (!nm) return;
    var key = K.orderNormText(nm);
    if (removed && removed.indexOf(key) >= 0) return;
    for (var i = 0; i < list.length; i++) if (K.orderNormText(list[i]) === key) return;
    list.unshift(nm);
    if (list.length > 300) list.length = 300;
  }
  function ordLearnAdd(name) {
    /* 다시 직접 저장한 품목명은 '지운 이전 입력'에서 풀어 준다 */
    var key = K.orderNormText(name);
    if (ORD.removed && ORD.removed.length) {
      var ri = ORD.removed.indexOf(key);
      if (ri >= 0) ORD.removed.splice(ri, 1);
    }
    ordLearnPush(ORD.learned || (ORD.learned = []), name);
  }
  /* v124: 자동완성 '이전 입력' × 삭제 — 학습 목록에서만 지우고 기록·기본 후보는 건드리지 않는다 */
  function ordLearnRemove(name) {
    var nm = String(name == null ? "" : name).trim();
    var key = K.orderNormText(nm);
    if (!key) return;
    ORD.learned = (ORD.learned || []).filter(function (s) { return K.orderNormText(s) !== key; });
    if (!Array.isArray(ORD.removed)) ORD.removed = [];
    if (ORD.removed.indexOf(key) < 0) ORD.removed.push(key);
    if (ORD.removed.length > 300) ORD.removed = ORD.removed.slice(-300);
    _ORD_CAND = null; _ORD_CAND_KEY = "";
    ordSaveLocal();
    toast("이전 입력에서 지웠습니다 · " + nm);
  }
  function ordFind(key) {
    for (var i = 0; i < ORD.items.length; i++) if (ORD.items[i].id === key) return ORD.items[i];
    return null;
  }

  /* 품목명 자동완성 후보 — 이전 입력(자동 학습) → 기본 용품/부품 → 자전거 → 타이어 → 슈즈 */
  var _ORD_CAND = null, _ORD_CAND_KEY = "";
  function buildOrderCandidates() {
    var out = [], seen = {};
    function push(name, sub, type, removable) {
      var nm = String(name == null ? "" : name).trim();
      if (!nm) return;
      var k = K.orderNormText(nm);
      if (!k || seen[k]) return;
      seen[k] = 1;
      out.push({ name: nm, label: nm, sub: sub || "", type: type || "", removable: !!removable });
    }
    (ORD.learned || []).forEach(function (nm) { push(nm, "이전 입력", K.orderTypeGuess(nm), true); });
    K.orderItemDefaults().forEach(function (dd) { push(dd.name, "기본 " + dd.type, dd.type); });
    (BASE.inventory || []).forEach(function (r) { push(K.displayModel(r.모델명), "자전거 · " + (r.제조사 || "재고"), "자전거"); });
    (S.tires || []).forEach(function (t) { push(K.tireLabel(t, "tire"), "클린쳐타이어", "타이어"); });
    (S.foldTires || []).forEach(function (t) { push(K.tireLabel(t, "fold"), "폴드타이어", "타이어"); });
    (S.shoes || []).forEach(function (t) { var n = K.shoeNorm(t); push([n.브랜드, n.모델명].filter(Boolean).join(" "), "슈즈", "슈즈"); });
    return out;
  }
  function orderItemCandidates(q) {
    var key = (BASE.inventory ? BASE.inventory.length : 0) + "|" + ((S.tires || []).length) + "|" + ((S.foldTires || []).length) + "|" + ((S.shoes || []).length) + "|" + (ORD.learned || []).join(",");
    if (!_ORD_CAND || _ORD_CAND_KEY !== key) { _ORD_CAND = buildOrderCandidates(); _ORD_CAND_KEY = key; }
    return K.orderSuggestRank(_ORD_CAND, q, 8);
  }

  function ordSupplierValue() {
    var f = UI.orders.form;
    if (f.supplier === "__custom") return String(f.custom || "").trim();
    return String(f.supplier || "").trim();
  }
  function ordSupplierOptionsHtml(sel) {
    var list = supplierList();
    var bike = list.filter(function (s) { return s.fav === "bike"; }).sort(supNameCompare);
    var parts = list.filter(function (s) { return s.fav === "parts"; }).sort(supNameCompare);
    var rest = list.filter(function (s) { return !s.fav; }).sort(supNameCompare);
    function opt(s) { return '<option value="' + h(s.name) + '"' + (sel === s.name ? " selected" : "") + '>' + h(s.name) + '</option>'; }
    var html = '<option value=""' + (!sel ? " selected" : "") + '>수입사 선택</option>';
    if (bike.length) html += '<optgroup label="★ 자전거 수입사">' + bike.map(opt).join("") + '</optgroup>';
    if (parts.length) html += '<optgroup label="★ 부품 · 용품 수입사">' + parts.map(opt).join("") + '</optgroup>';
    if (rest.length) html += '<optgroup label="그 외 거래처">' + rest.map(opt).join("") + '</optgroup>';
    html += '<optgroup label="직접입력"><option value="__custom"' + (sel === "__custom" ? " selected" : "") + '>직접입력 · 수입사 이름 적기</option></optgroup>';
    return html;
  }
  function ordTypeChipsHtml(act, cur, withAll) {
    var out = "";
    if (withAll) out += '<button type="button" class="chip' + (!cur ? " on" : "") + '" data-act="' + act + '" data-v="" aria-pressed="' + (!cur ? "true" : "false") + '">전체</button>';
    out += K.ORDER_TYPES.map(function (t) {
      var on = cur === t;
      return '<button type="button" class="chip ord-tchip' + (on ? " on" : "") + '" data-act="' + act + '" data-v="' + h(t) + '" aria-pressed="' + (on ? "true" : "false") + '">' + h(t) + '</button>';
    }).join("");
    return out;
  }
  function ordBaseList() {
    var st = UI.orders;
    return K.orderSort(K.orderFilter(ORD.items, { q: st.q, month: st.month, type: st.type, supplier: st.supplier, notArrived: false }));
  }
  function ordShownList(base) {
    var st = UI.orders;
    var b = base || ordBaseList();
    return st.notArrived ? b.filter(function (o) { return !K.orderIsDone(o); }) : b;
  }
  function ordRowHtml(o) {
    var done = K.orderIsDone(o);
    var meta = [o.수입사, o.날짜, o.메모].filter(function (s) { return !!String(s == null ? "" : s).trim(); }).join(" · ");
    return '<button type="button" class="ord-row' + (done ? " done" : "") + '" data-act="ordOpen" data-key="' + h(o.id) + '">' +
      '<span class="ord-l">' +
        '<span class="ord-top"><span class="badge ord-type">' + h(o.구분 || "기타") + '</span>' +
          '<b class="ord-name">' + h(o.품목명 || "품목 없음") + '</b></span>' +
        '<span class="ord-meta">' + h(meta || "–") + '</span>' +
      '</span>' +
      '<span class="ord-r">' +
        '<span class="ord-rqty num">' + K.comma(o.수량) + '<small>개</small></span>' +
        '<span class="ord-ramt num">' + (o.금액 ? K.won(o.금액) : "–") + '</span>' +
        '<span class="badge ord-st ' + (done ? "done" : "wait") + '">' + h(K.orderStatusOf(o)) + '</span>' +
      '</span></button>';
  }
  function ordersRowsHtml() {
    var base = ordBaseList();
    var list = ordShownList(base);
    var limit = ORD_PAGE * (UI.orders.page || 1);
    var shown = list.slice(0, limit);
    if (!list.length) {
      var any = ORD.items.length;
      return '<div class="empty ord-empty"><b>' + (any ? "조건에 맞는 발주 기록이 없습니다" : "아직 발주 기록이 없습니다") + '</b>' +
        (any ? "검색어 · 월 · 구분 · 수입사 필터를 바꿔 보세요." : "왼쪽 <b>빠른 발주 기입</b>에서 첫 발주를 적어 보세요. 한 번 적은 품목명은 다음부터 자동완성으로 뜹니다.") + '</div>';
    }
    var html = shown.map(ordRowHtml).join("");
    if (list.length > shown.length) {
      html += '<button type="button" class="btn ghost ord-more" data-act="ordMore">더 보기 · ' + K.comma(list.length - shown.length) + '건 남음</button>';
    }
    return html;
  }
  function ordKpisHtml() {
    var sum = K.orderSummary(ordBaseList());
    return '<div class="ord-kpis">' +
      '<div class="ord-kpi"><span class="k-label">건수</span><b class="k-val num" id="ordKCount">' + K.comma(sum.count) + '</b><small>건</small></div>' +
      '<div class="ord-kpi"><span class="k-label">총 수량</span><b class="k-val num" id="ordKQty">' + K.comma(sum.qty) + '</b><small>개</small></div>' +
      '<div class="ord-kpi amt"><span class="k-label">총 금액 <em>단가 입력분</em></span><b class="k-val num" id="ordKAmount">' + K.comma(sum.amount) + '</b><small>원</small></div>' +
      '<div class="ord-kpi' + (sum.unpaid ? " warn" : "") + '" id="ordKUnpaidBox"><span class="k-label">미입고</span><b class="k-val num" id="ordKUnpaid">' + K.comma(sum.unpaid) + '</b><small>건</small></div>' +
    '</div>';
  }
  /* v124: 필수 칸 빨간 강조 — 정비접수·판매등록과 같은 필수 표시(reqMarks)를 쓰고,
     비어 있으면 need(살구빛 빨강), 채우는 즉시 ok(민트)로 바꾼다. */
  function ordReqCls(ok) { return "ord-fld field req " + (ok ? "ok" : "need"); }
  function ordReqState() {
    var f = UI.orders.form;
    var supSel = el("ordSupplier");
    var sv = supSel ? String(supSel.value || "") : String(f.supplier || "");
    var ci = el("ordSupplierCustom");
    var custom = String(ci ? ci.value : (f.custom || "")).trim();
    var itemInp = el("ordItem");
    var item = String(itemInp ? itemInp.value : (f.item || "")).trim();
    var qtyInp = el("ordQty");
    var qty = K.orderQty(qtyInp ? qtyInp.value : f.qty);
    var supOk = sv === "__custom" ? !!custom : !!sv.trim();
    return {
      supplier: supOk, supplierCustom: sv === "__custom" ? !!custom : true,
      type: K.ORDER_TYPES.indexOf(String(f.type || "")) >= 0,
      item: !!item, qty: qty >= 1
    };
  }
  function paintOrdRequired() {
    var st = ordReqState();
    ["supplier", "supplierCustom", "type", "item", "qty"].forEach(function (k) {
      var box = el("ordReq_" + k);
      if (!box || !box.classList) return;
      box.classList.toggle("ok", !!st[k]);
      box.classList.toggle("need", !st[k]);
    });
  }
  function ordFormHtml() {
    var f = UI.orders.form;
    var editing = !!f.editId;
    var amount = K.orderAmount(f.qty, f.price);
    var supVal = f.supplier === "__custom" ? String(f.custom || "").trim() : String(f.supplier || "").trim();
    var supOk = !!supVal;
    var typeOk = K.ORDER_TYPES.indexOf(String(f.type || "")) >= 0;
    var itemOk = !!String(f.item || "").trim();
    var qtyOk = K.orderQty(f.qty) >= 1;
    return '<section class="card ord-form-card' + (editing ? " editing" : "") + '">' +
      '<div class="ord-fhead"><h2>' + (editing ? "발주 기록 수정" : "빠른 발주 기입") + '</h2>' +
        (editing ? '<span class="badge ord-edit-badge">수정 중</span>' : '<small>한 번 적은 품목은 다음부터 자동완성</small>') + '</div>' +
      '<form id="ordForm" class="ord-form" autocomplete="off">' +
        '<div class="ord-frow ord-frow-2">' +
          '<label class="ord-fld" for="ordDate"><span>날짜</span>' +
            '<input class="inp num" id="ordDate" type="date" value="' + h(f.date) + '" /></label>' +
          '<div class="ord-fld"><span>입고 상태</span>' +
            '<button type="button" class="ord-st-toggle ' + (f.status === K.ORDER_DONE ? "done" : "wait") + '" id="ordStatusBtn" data-act="ordFormStatus" aria-pressed="' + (f.status === K.ORDER_DONE ? "true" : "false") + '">' +
              (f.status === K.ORDER_DONE ? "✓ 입고완료" : "● 발주완료") + '</button></div>' +
        '</div>' +
        '<div class="ord-frow">' +
          '<label class="' + ordReqCls(supOk) + '" id="ordReq_supplier" for="ordSupplier"><span>수입사' + reqMarks() + '</span>' +
            '<select class="inp" id="ordSupplier">' + ordSupplierOptionsHtml(f.supplier) + '</select></label>' +
        '</div>' +
        (f.supplier === "__custom" ? '<div class="ord-frow"><label class="' + ordReqCls(!!String(f.custom || "").trim()) + '" id="ordReq_supplierCustom" for="ordSupplierCustom"><span>수입사 직접입력' + reqMarks() + '</span>' +
          '<input class="inp" id="ordSupplierCustom" type="text" placeholder="예) OO상사" value="' + h(f.custom) + '" /></label></div>' : "") +
        '<div class="ord-frow"><div class="' + ordReqCls(typeOk) + '" id="ordReq_type"><span>구분' + reqMarks() + '</span>' +
          '<div class="chip-row ord-chips" role="group" aria-label="발주 구분">' + ordTypeChipsHtml("ordFormType", f.type, false) + '</div></div></div>' +
        '<div class="ord-frow"><label class="' + ordReqCls(itemOk) + '" id="ordReq_item" for="ordItem"><span>품목명' + reqMarks() + '</span>' +
          '<input class="inp" id="ordItem" type="text" placeholder="예: 후미등, 컵홀더, 700×25" value="' + h(f.item) + '" /></label></div>' +
        '<div class="ord-frow ord-frow-qty">' +
          '<div class="' + ordReqCls(qtyOk) + '" id="ordReq_qty"><span>수량' + reqMarks() + '</span><div class="ord-qty">' +
            '<button type="button" class="ord-step" data-act="ordFormQty" data-d="-1" aria-label="수량 1 빼기">−</button>' +
            '<input class="inp num" id="ordQty" type="number" min="1" step="1" inputmode="numeric" value="' + h(f.qty) + '" aria-label="수량" />' +
            '<button type="button" class="ord-step" data-act="ordFormQty" data-d="1" aria-label="수량 1 더하기">+</button>' +
          '</div></div>' +
          '<label class="ord-fld" for="ordPrice"><span>단가 <em>선택</em></span>' +
            '<div class="ord-price-wrap"><input class="inp num" id="ordPrice" type="text" inputmode="numeric" placeholder="0" value="' + h(f.price) + '" /><span>원</span></div></label>' +
        '</div>' +
        '<div class="ord-amt-line"><span>금액</span><b class="num" id="ordAmount">' + K.won(amount) + '</b><small>수량 × 단가</small></div>' +
        '<div class="ord-frow"><label class="ord-fld" for="ordMemo"><span>메모 <em>선택</em></span>' +
          '<input class="inp" id="ordMemo" type="text" placeholder="예) 카톡 발주 · 급한 건" value="' + h(f.memo) + '" /></label></div>' +
        '<div class="ord-fbtns">' +
          (editing ? '<button type="button" class="btn ghost" data-act="ordCancelEdit">취소</button>' : "") +
          '<button type="submit" class="btn lime ord-save-btn" id="ordSaveBtn">' + (editing ? "수정 저장" : "발주 기록 저장") + '</button>' +
        '</div>' +
      '</form>' +
    '</section>';
  }
  function ordToolsHtml() {
    var st = UI.orders;
    var months = K.orderMonths(ORD.items, K.today());
    var monthOpts = months.map(function (m) {
      return '<option value="' + h(m.value) + '"' + ((st.month || "") === m.value ? " selected" : "") + '>' + h(m.label) + '</option>';
    }).join("");
    var supList = K.orderSuppliers(ORD.items);
    var supOpts = '<option value=""' + (!st.supplier ? " selected" : "") + '>전체 수입사</option>' + supList.map(function (s) {
      return '<option value="' + h(s) + '"' + (st.supplier === s ? " selected" : "") + '>' + h(s) + '</option>';
    }).join("");
    var base = ordBaseList();
    var unpaidN = base.filter(function (o) { return !K.orderIsDone(o); }).length;
    return '<div class="ord-tools">' +
        '<div class="search-wrap has-clear ord-search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
          '<input id="ordQ" type="search" placeholder="품목명 · 수입사 · 메모 검색 (예: 물통케이지 · 700x25)" autocomplete="off" value="' + h(st.q) + '" />' +
          searchClearHtml("ordQ", st.q) + '</div>' +
        '<select class="select-mini" id="ordMonth" aria-label="월별">' + monthOpts + '</select>' +
        '<select class="select-mini" id="ordSupFilter" aria-label="수입사 필터">' + supOpts + '</select>' +
        '<button type="button" class="chip ord-unpaid-btn' + (st.notArrived ? " on" : "") + '" data-act="ordNotArrived" aria-pressed="' + (st.notArrived ? "true" : "false") + '">미입고만 <b class="num">' + K.comma(unpaidN) + '</b></button>' +
        '<button type="button" class="btn sm ghost ord-csv-btn" data-act="ordCsv" title="발주 내역을 CSV 파일로 백업">⬇ CSV 백업</button>' +
      '</div>' +
      '<div class="ord-filterrow">' +
        '<div class="chip-row ord-typefilter" role="group" aria-label="구분 필터">' + ordTypeChipsHtml("ordFilterType", st.type, true) + '</div>' +
        '<span class="ord-count" id="ordCount"></span>' +
      '</div>';
  }
  function viewOrders() {
    return '<div class="ord-wrap">' + ordKpisHtml() +
      '<div class="ord-layout" id="ordLayout" data-split-root="ord">' + ordFormHtml() +
        '<div class="pane-split ord-split" id="ordSplit" data-split="ord" role="separator" aria-orientation="vertical" aria-label="발주 기입 폼과 목록 너비 조절" aria-valuemin="300" aria-valuemax="640" aria-valuenow="380" tabindex="0" title="좌우 드래그로 너비 조절 · 더블클릭 기본값"><span class="pane-split-grip" aria-hidden="true"></span></div>' +
        '<section class="card ord-list-pane">' + ordToolsHtml() +
          '<div class="ord-rows" id="ordList">' + ordersRowsHtml() + '</div>' +
        '</section>' +
      '</div></div>';
  }
  function ordCountHtml(list) {
    return '조회 <b class="num">' + K.comma(list.length) + '</b>건' + (ORD.items.length !== list.length ? ' <span>/ 전체 ' + K.comma(ORD.items.length) + '건</span>' : '');
  }
  /* 검색어·필터가 바뀔 때 목록과 요약 카드만 다시 그린다 (입력칸은 그대로 두어 타이핑이 끊기지 않게) */
  function refreshOrdersList() {
    var base = ordBaseList();
    var list = ordShownList(base);
    var sum = K.orderSummary(base);
    var box = el("ordList");
    if (box) box.innerHTML = ordersRowsHtml();
    var k1 = el("ordKCount"); if (k1) k1.textContent = K.comma(sum.count);
    var k2 = el("ordKQty"); if (k2) k2.textContent = K.comma(sum.qty);
    var k3 = el("ordKAmount"); if (k3) k3.textContent = K.comma(sum.amount);
    var k4 = el("ordKUnpaid"); if (k4) k4.textContent = K.comma(sum.unpaid);
    var kb = el("ordKUnpaidBox"); if (kb && kb.classList) kb.classList.toggle("warn", sum.unpaid > 0);
    var cnt = el("ordCount"); if (cnt) cnt.innerHTML = ordCountHtml(list);
    var ub = document.querySelector ? document.querySelector('[data-act="ordNotArrived"] b') : null;
    if (ub) ub.textContent = K.comma(sum.unpaid);
  }
  function paintOrderAmount() {
    var n = el("ordAmount");
    if (!n) return;
    var qv = el("ordQty") ? el("ordQty").value : UI.orders.form.qty;
    var pv = el("ordPrice") ? el("ordPrice").value : UI.orders.form.price;
    n.textContent = K.won(K.orderAmount(qv, pv));
  }
  function paintOrdTypeChips() {
    var cur = UI.orders.form.type || "";
    $$('[data-act="ordFormType"]').forEach(function (b) {
      var on = (b.getAttribute("data-v") || "") === cur;
      b.classList.toggle("on", on);
      if (b.setAttribute) b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }
  function bindOrders() {
    var f = UI.orders.form;
    var form = el("ordForm");
    if (form) form.addEventListener("submit", function (e) { if (e && e.preventDefault) e.preventDefault(); ordSave(); });
    var q = el("ordQ");
    if (q) {
      q.value = UI.orders.q || "";
      q.addEventListener("input", function () {
        UI.orders.q = q.value || "";
        UI.orders.page = 1;
        paintSearchClear("ordQClear", UI.orders.q);
        refreshOrdersList();
      });
    }
    var month = el("ordMonth");
    if (month) {
      month.value = UI.orders.month || "";
      month.addEventListener("change", function () { UI.orders.month = month.value || ""; UI.orders.page = 1; render(); });
    }
    var supf = el("ordSupFilter");
    if (supf) {
      supf.value = UI.orders.supplier || "";
      supf.addEventListener("change", function () { UI.orders.supplier = supf.value || ""; UI.orders.page = 1; render(); });
    }
    var date = el("ordDate");
    if (date) {
      date.value = f.date || "";
      date.addEventListener("input", function () { f.date = date.value || ""; });
      date.addEventListener("change", function () { f.date = date.value || ""; });
    }
    var sup = el("ordSupplier");
    if (sup) {
      sup.value = f.supplier || "";
      sup.addEventListener("change", function () {
        f.supplier = sup.value || "";
        if (f.supplier !== "__custom") f.custom = "";
        render();
        if (f.supplier === "__custom") {
          var ci = el("ordSupplierCustom");
          if (ci && ci.focus) { try { ci.focus(); } catch (eFocus) { } }
        }
      });
    }
    var supc = el("ordSupplierCustom");
    if (supc) {
      supc.value = f.custom || "";
      supc.addEventListener("input", function () { f.custom = supc.value || ""; paintOrdRequired(); });
    }
    var item = el("ordItem");
    if (item) {
      item.value = f.item || "";
      item.addEventListener("input", function () { f.item = item.value || ""; paintOrdRequired(); });
      suggest(item, orderItemCandidates, {
        onPick: function (it) {
          var label = (it && it.label) || (typeof it === "string" ? it : "");
          f.item = label;
          var t = (it && it.type) || K.orderTypeGuess(label);
          if (t && K.ORDER_TYPES.indexOf(t) >= 0) { f.type = t; paintOrdTypeChips(); }
          paintOrdRequired();
        },
        onRemove: function (it) { ordLearnRemove(it && (it.name || it.label || it)); }
      });
    }
    var qty = el("ordQty");
    if (qty) {
      qty.value = f.qty;
      qty.addEventListener("input", function () { f.qty = qty.value; paintOrderAmount(); paintOrdRequired(); });
      qty.addEventListener("change", function () {
        var n = K.orderQty(qty.value) || 1;
        f.qty = n;
        qty.value = n;
        paintOrderAmount(); paintOrdRequired();
      });
    }
    var price = el("ordPrice");
    if (price) {
      price.value = f.price;
      price.addEventListener("input", function () { f.price = price.value; paintOrderAmount(); });
    }
    var memo = el("ordMemo");
    if (memo) {
      memo.value = f.memo || "";
      memo.addEventListener("input", function () { f.memo = memo.value || ""; });
    }
    paintOrderAmount();
    paintOrdRequired();
    refreshOrdersList();
  }
  /* 저장 — 새 발주 기록 또는 수정 저장. 날짜·수입사·구분·상태는 다음 입력을 위해 그대로 둔다 */
  function ordSave() {
    var f = UI.orders.form;
    var date = K.normDate(f.date);
    var sup = ordSupplierValue();
    var type = String(f.type || "");
    var item = String(f.item || "").trim();
    var qv = el("ordQty") ? el("ordQty").value : f.qty;
    var pv = el("ordPrice") ? el("ordPrice").value : f.price;
    var qty = K.orderQty(qv);
    var price = K.orderPrice(pv);
    var memo = String(f.memo || "").trim();
    var status = f.status === K.ORDER_DONE ? K.ORDER_DONE : "발주완료";
    if (!date) { toast("날짜를 확인하세요", true); var de = el("ordDate"); if (de && de.focus) { try { de.focus(); } catch (e1) { } } return; }
    if (!sup) {
      toast(f.supplier === "__custom" ? "수입사 이름을 적어 주세요" : "수입사를 고르세요", true);
      var se = el(f.supplier === "__custom" ? "ordSupplierCustom" : "ordSupplier");
      if (se && se.focus) { try { se.focus(); } catch (e2) { } }
      return;
    }
    if (K.ORDER_TYPES.indexOf(type) < 0) { toast("구분 칩을 하나 고르세요", true); return; }
    if (!item) { toast("품목명을 입력하세요", true); var ie = el("ordItem"); if (ie && ie.focus) { try { ie.focus(); } catch (e3) { } } return; }
    if (qty < 1) { toast("수량은 1 이상이어야 합니다", true); var qe = el("ordQty"); if (qe && qe.focus) { try { qe.focus(); } catch (e4) { } } return; }
    var rec = K.orderNorm({ 날짜: date, 수입사: sup, 구분: type, 품목명: item, 수량: qty, 단가: price, 상태: status, 메모: memo });
    var editing = !!f.editId;
    if (editing) {
      var cur = ordFind(f.editId);
      if (!cur) {
        toast("수정할 발주 기록을 찾지 못했습니다", true);
        UI.orders.form.editId = null;
        render();
        return;
      }
      rec.id = cur.id;
      rec.at = cur.at || Date.now();
      for (var i = 0; i < ORD.items.length; i++) if (ORD.items[i].id === cur.id) { ORD.items[i] = rec; break; }
    } else {
      rec.id = uid("o");
      rec.at = Date.now();
      ORD.items.unshift(rec);
    }
    ordLearnAdd(rec.품목명);
    ordSaveLocal();
    /* 다음 입력을 빠르게 — 날짜 · 수입사 · 구분 · 입고 상태는 남기고 품목 · 수량 · 단가 · 메모만 비운다 */
    f.editId = null;
    f.item = ""; f.qty = 1; f.price = ""; f.memo = "";
    if (!el("sheet").hidden) closeSheet();
    UI.orders.page = 1;
    if (UI.tab !== "orders") go("orders"); else render();
    toast(editing ? "발주 기록을 수정했습니다 · 이 기기에 저장" : rec.품목명 + " " + K.comma(rec.수량) + "개" + (rec.금액 ? " · " + K.won(rec.금액) : "") + " · 발주 기록 저장");
  }
  function ordCancelEdit() {
    var f = UI.orders.form;
    f.editId = null; f.date = K.today(); f.supplier = ""; f.custom = ""; f.type = ""; f.item = ""; f.qty = 1; f.price = ""; f.memo = ""; f.status = "발주완료";
    render();
    toast("수정을 취소했습니다");
  }
  function ordBeginEdit(key) {
    var o = ordFind(key);
    if (!o) return;
    var f = UI.orders.form;
    f.editId = o.id;
    f.date = o.날짜 || K.today();
    f.type = o.구분 || "";
    f.item = o.품목명 || "";
    f.qty = o.수량 || 1;
    f.price = o.단가 ? String(o.단가) : "";
    f.memo = o.메모 || "";
    f.status = K.orderStatusOf(o);
    var name = String(o.수입사 || "");
    var exists = supplierList().some(function (s) { return s.name === name; });
    if (exists) { f.supplier = name; f.custom = ""; }
    else { f.supplier = "__custom"; f.custom = name; }
    if (!el("sheet").hidden) closeSheet();
    render();
    try { window.scrollTo(0, 0); } catch (eScroll) { }
    toast("발주 기록을 수정 모드로 불러왔습니다");
  }
  function ordDetailHtml(o) {
    var done = K.orderIsDone(o);
    var key = h(o.id);
    return '<h2 class="sheet-title" id="sheetTitle">' + h(o.품목명 || "발주 품목") + ' <span class="ord-det-qty num">' + K.comma(o.수량) + '개</span></h2>' +
      '<p class="sheet-sub">' + h(K.dateText(o.날짜) || o.날짜 || "날짜 없음") + " · " + h(o.수입사 || "수입사 미기재") + '</p>' +
      '<div class="ord-det">' +
        '<div class="ord-det-top">' +
          '<span class="badge ord-type">' + h(o.구분 || "기타") + '</span>' +
          '<span class="badge ord-st ' + (done ? "done" : "wait") + '">' + h(K.orderStatusOf(o)) + '</span>' +
        '</div>' +
        '<dl class="kv kv-detail">' +
          ("<dt>날짜</dt><dd>" + h(o.날짜 || "–") + "</dd>") +
          ("<dt>수입사</dt><dd>" + h(o.수입사 || "–") + "</dd>") +
          ("<dt>구분</dt><dd>" + h(o.구분 || "–") + "</dd>") +
          ("<dt>품목명</dt><dd>" + h(o.품목명 || "–") + "</dd>") +
          ("<dt>수량</dt><dd>" + K.comma(o.수량) + "개</dd>") +
          ("<dt>단가</dt><dd>" + (o.단가 ? K.won(o.단가) : "–") + "</dd>") +
          ("<dt>금액</dt><dd>" + (o.금액 ? K.won(o.금액) : "–") + "</dd>") +
          ("<dt>상태</dt><dd>" + h(K.orderStatusOf(o)) + "</dd>") +
          ("<dt>메모</dt><dd>" + (o.메모 ? h(o.메모) : "–") + "</dd>") +
        '</dl>' +
        '<button type="button" class="btn ' + (done ? "ghost" : "lime") + ' ord-toggle-btn" data-act="ordToggleStatus" data-key="' + key + '">' + (done ? "발주완료로 되돌리기" : "✓ 입고완료로 표시") + '</button>' +
      '</div>' +
      '<div class="detail-actions inv-det-actions">' +
        '<button type="button" class="btn ghost" data-close="1">닫기</button>' +
        '<button type="button" class="btn danger" data-act="ordDel" data-key="' + key + '">삭제</button>' +
        '<button type="button" class="btn lime" data-act="ordEdit" data-key="' + key + '">수정</button>' +
      '</div>';
  }
  function openOrdersDetail(key) {
    var o = ordFind(key);
    if (!o) return;
    UI.orders.detail = key;
    setPageTitle("발주 기록 상세");
    openSheet(ordDetailHtml(o), null);
  }
  function ordToggleStatus(key) {
    var o = ordFind(key);
    if (!o) return;
    o.상태 = K.orderNextStatus(o);
    ordSaveLocal();
    if (UI.tab === "orders") render();
    if (UI.orders.detail === key) openOrdersDetail(key);
    toast(o.품목명 + " · " + o.상태);
  }
  function ordAskDelete(key) {
    var o = ordFind(key);
    if (!o) return;
    confirmAction({
      title: "발주 기록 삭제",
      summary: (o.날짜 || "") + " · " + (o.수입사 || "") + " · " + (o.품목명 || "") + " " + K.comma(o.수량) + "개",
      message: "이 발주 기록을 삭제합니다.",
      note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
      okText: "삭제"
    }).then(function (ok) {
      if (!ok) return;
      ORD.items = ORD.items.filter(function (x) { return x.id !== key; });
      ordSaveLocal();
      if (UI.orders.form.editId === key) {
        var f = UI.orders.form;
        f.editId = null; f.item = ""; f.qty = 1; f.price = ""; f.memo = ""; f.status = "발주완료";
      }
      closeSheet();
      render();
      toast("발주 기록을 삭제했습니다");
    });
  }
  /* CSV 백업 — 머리글은 시트 '발주내역' 9열(A~I)과 같은 순서 */
  function ordCsvExport() {
    var rows = K.orderSort(ORD.items);
    var csv = K.orderCsv(rows);
    var blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "유명바이크_발주내역_" + K.today() + ".csv";
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); if (a.remove) a.remove(); }, 1000);
    toast("발주 내역 " + rows.length + "건을 CSV로 내보냈습니다");
  }

  /* ---------------------------------------------------------- 6-2. 정비동의서 (QR 제출) */
  function prepConsent(list) {
    (list || []).forEach(function (r) {
      var p = K.parseStamp(r.타임스탬프);
      r._pdate = p ? p.date : "";
      r._ptime = p && p.time ? p.time : "";
      r._ts = p ? p.ts : 0;
    });
    return list || [];
  }
  function sortConsent(list, key) {
    var arr = (list || []).slice();
    if (key === "old") arr.sort(function (a, b) { return (a._ts || 0) - (b._ts || 0); });
    else if (key === "name") arr.sort(function (a, b) { return K.cmpText(a.고객명, b.고객명) || (b._ts || 0) - (a._ts || 0); });
    else arr.sort(function (a, b) { return (b._ts || 0) - (a._ts || 0); });
    return arr;
  }
  function consentCountText() {
    if (consentFull) return K.comma((BASE.consent || []).length) + "건";
    if ((BASE.consent || []).length) return "최근 " + K.comma(BASE.consent.length) + "건";
    var conn = sheetConn();
    return (conn.url && conn.token) ? "불러오기" : "시트 연결 후";
  }
  /* 비고·참고 칸에서 사람이 읽을 메모만 모은다 (날짜만 든 비고는 메모로 치지 않는다) */
  function consentMemoParts(r) {
    var out = [];
    var m = String((r && r.비고) || "").trim();
    if (m) {
      var p = K.parseStamp(m);
      if (!(p && (!p.time || p.timeFull === "00:00:00"))) out.push(m);
    }
    ["참고1", "참고2", "참고3", "참고4", "참고5"].forEach(function (k) {
      var v = String((r && r[k]) || "").trim();
      if (v) out.push(v);
    });
    return out;
  }
  function consentMemoText(r) { return consentMemoParts(r).join(" · "); }
  /* v58: 전화번호는 시트에서 '연락처'·'전화번호' 등 여러 이름으로 올 수 있고(동의서 시트 머리글은 '연락처'),
     다른 기록은 '전화번호'다. 어느 키로 오든 빠뜨리지 않고 꺼낸다. */
  var PHONE_KEYS = ["전화번호", "연락처", "phone", "휴대폰", "전화", "연락처(전화번호)", "tel"];
  function recPhone(r) {
    if (!r) return "";
    for (var i = 0; i < PHONE_KEYS.length; i++) {
      var v = r[PHONE_KEYS[i]];
      if (v !== undefined && v !== null && String(v).trim() !== "") return String(v).trim();
    }
    return "";
  }
  function consentRowMeta(r) {
    var parts = [];
    var tel0 = recPhone(r);
    if (tel0) parts.push(K.phone(tel0));
    if (r.연령대) parts.push(r.연령대);
    var memo = consentMemoText(r);
    if (memo) parts.push(memo);
    return parts.join(" · ");
  }
  function linkify(v) {
    var s = h(v);
    return s.replace(/(https?:\/\/[^\s<]+)/g, function (u) {
      var clean = u.replace(/[).,;]+$/, "");
      var tail = u.slice(clean.length);
      return '<a href="' + clean + '" target="_blank" rel="noopener noreferrer">' + clean + "</a>" + tail;
    });
  }
  function consentSummary() {
    var all = BASE.consent || [], yes = 0, no = 0, recent = 0, cut = Date.now() - 30 * K.DAY;
    all.forEach(function (r) { if (K.isAgreed(r.동의)) yes++; else no++; if ((r._ts || 0) >= cut) recent++; });
    return { total: all.length, yes: yes, no: no, recent: recent };
  }
  function paintConsentStats() {
    var pair = [
      ["csTotal", consentFull ? K.comma((BASE.consent || []).length) : ((BASE.consent || []).length ? "최근 " + K.comma(BASE.consent.length) : "…")],
      ["csYes", consentFull ? K.comma(consentSummary().yes) : "…"],
      ["csNo", consentFull ? K.comma(consentSummary().no) : "…"],
      ["csRecent", consentFull ? K.comma(consentSummary().recent) : "…"]
    ];
    pair.forEach(function (x) { var n = el(x[0]); if (n) n.textContent = x[1]; });
  }

  /* 폼 위의 최근 동의서 칩 + 검색 선택 시트 */
  function consentQuickCard(kind) {
    return '<section class="card consent-quick" id="consentQuick">' +
      '<div class="cq-head">' +
        '<div class="cq-txt"><strong>📋 동의서에서 불러오기</strong></div>' +
        '<div class="cq-actions">' +
          '<button class="btn sm ghost" type="button" data-act="consentRefresh" title="새로 제출된 동의서 바로 불러오기">↻ 새로고침</button>' +
          '<button class="btn sm lime" type="button" data-act="openConsentPicker" data-kind="' + kind + '">검색</button>' +
        '</div>' +
      '</div>' +
      '<div class="chip-row cq-chips" id="consentChips"></div>' +
    '</section>';
  }
  function paintConsentChips(kind) {
    var box = el("consentChips");
    if (!box) return;
    var all = BASE.consent || [];
    if (!all.length) {
      var conn = sheetConn();
      var linked = !!(conn.url && conn.token);
      box.innerHTML = consentBusy
        ? '<span class="tag-empty">불러오는 중…</span>'
        : '<span class="tag-empty">' + (linked ? '최근 동의서 없음 · <b>검색</b>' : '시트 연결 후 표시') + '</span>';
      return;
    }
    var recent = sortConsent(all, "new").slice(0, 6);
    box.innerHTML = recent.map(function (r) {
      var p = K.parseStamp(r.타임스탬프);
      var sub = p ? (K.shortDate(p.date) + (p.time ? " " + p.time : "")) : "";
      var ok = K.isAgreed(r.동의);
      return '<button type="button" class="chip tap consent-chip" data-act="pickConsent" data-kind="' + h(kind) + '" data-key="' + h(r.__key) + '">' +
        '<b>' + h(r.고객명 || "이름 없음") + '</b>' + (ok ? "" : '<i class="cc-no">미동의</i>') +
        '<span>' + h(sub) + '</span></button>';
    }).join("");
  }
  function pickerRow(r, kind) {
    var p = K.parseStamp(r.타임스탬프);
    var ok = K.isAgreed(r.동의);
    return '<button class="pkr-row" type="button" data-act="pickConsent" data-kind="' + h(kind) + '" data-key="' + h(r.__key) + '">' +
      '<span class="pkr-main"><strong>' + h(r.고객명 || "이름 없음") + (ok ? "" : ' <span class="badge grey">미동의</span>') + '</strong>' +
        '<small>' + h(consentRowMeta(r) || "연락처 없음") + '</small></span>' +
      '<span class="pkr-date">' + h(p ? (K.shortDate(p.date) + (p.time ? " " + p.time : "")) : "") + '</span></button>';
  }
  function renderPickerList(kind) {
    var box = el("pickerList");
    if (!box) return;
    var hint = el("pickerHint");
    var all = BASE.consent || [];
    var conn = sheetConn();
    if (!consentFull && !all.length) {
      if (consentBusy) { box.innerHTML = '<div class="empty"><b>동의서를 불러오는 중…</b></div>'; if (hint) hint.textContent = ""; return; }
      if (!(conn.url && conn.token)) {
        box.innerHTML = '<div class="empty"><b>시트 연결이 필요합니다</b>설정에서 시트 주소·토큰을 넣으면 동의서를 불러올 수 있습니다.</div>';
        if (hint) hint.textContent = "";
        return;
      }
      box.innerHTML = '<div class="empty"><b>동의서를 불러오는 중…</b></div>';
      return;
    }
    var q = el("pickerQ") ? el("pickerQ").value : "";
    var list = K.search(all, q, ["고객명", "전화번호", "연락처", "phone", "연령대", "비고", "참고1", "참고2", "참고3", "참고4", "참고5", "레코드ID", "타임스탬프"]);
    list = sortConsent(list, "new");
    var total = list.length, limit = 40;
    var shown = list.slice(0, limit);
    if (hint) hint.textContent = consentFull
      ? (q ? "검색 결과 " + K.comma(total) + "건" : "전체 " + K.comma(total) + "건 · 최신순")
      : (consentBusy ? "전체 동의서를 불러오는 중… (최근 " + K.comma(all.length) + "건 먼저 표시)" : "최근 " + K.comma(all.length) + "건 표시 · 검색하면 전체를 불러옵니다");
    box.innerHTML = shown.length
      ? shown.map(function (r) { return pickerRow(r, kind); }).join("") +
        (total > limit ? '<div class="more-row"><span class="muted">검색어를 좁혀 ' + K.comma(total - limit) + '건 더 있습니다</span></div>' : "")
      : '<div class="empty"><b>조건에 맞는 동의서가 없습니다</b>다른 이름·번호로 검색해 보세요.</div>';
  }
  function openConsentPicker(kind) {
    PICKER_KIND = kind;
    var label = kind === "sale" ? "판매등록" : kind === "repair" ? "정비접수" : "지금 폼";
    openSheet(
      '<h2 class="sheet-title">📋 동의서에서 불러오기</h2>' +
      '<p class="sheet-sub">고르면 ' + h(label) + ' 폼에 자동으로 채워집니다.</p>' +
      '<div class="picker-tools">' +
        '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
          '<input id="pickerQ" type="search" placeholder="고객명 · 전화번호 · 비고 검색" autocomplete="off" /></div>' +
        '<button class="btn sm ghost" type="button" data-act="consentRefresh" title="새로 제출된 동의서 바로 불러오기">↻</button>' +
      '</div>' +
      '<p class="hint" id="pickerHint" style="margin:7px 0 8px"></p>' +
      '<div id="pickerList" class="picker-list"></div>',
      function (root) {
        var q = el("pickerQ");
        if (q) {
          var timer;
          q.addEventListener("input", function () {
            clearTimeout(timer);
            timer = setTimeout(function () {
              if (!consentFull && !consentBusy && q.value.trim()) ensureConsent();
              renderPickerList(kind);
            }, 110);
          });
        }
        renderPickerList(kind);
        ensureConsent();
      });
  }
  /* 왼쪽 사이드바(레일)의 동의서 불러오기 위젯 (v50) — 누르면 지금 폼(정비/판매)에 바로 채운다 */
  function paintRailConsent() {
    var box = el("railConsentList");
    if (!box) return;
    var all = BASE.consent || [];
    var cnt = el("railConsentCount");
    if (cnt) cnt.textContent = all.length ? K.comma(all.length) + "건" : "";
    if (consentBusy) { box.innerHTML = '<p class="rc-empty">불러오는 중…</p>'; return; }
    if (!all.length) {
      var conn = sheetConn(), linked = !!(conn.url && conn.token);
      box.innerHTML = '<p class="rc-empty">' + (linked ? '최근 동의서 없음' : '시트 연결 후 표시') + '</p>';
      return;
    }
    var recent = sortConsent(all, "new").slice(0, 8);
    box.innerHTML = recent.map(function (r) {
      var p = K.parseStamp(r.타임스탬프);
      var sub = p ? (K.shortDate(p.date) + (p.time ? " " + p.time : "")) : "";
      var ok = K.isAgreed(r.동의);
      return '<button type="button" class="rc-row" data-act="pickConsent" data-kind="auto" data-key="' + h(r.__key) + '">' +
        '<b>' + h(r.고객명 || "이름 없음") + (ok ? "" : ' <i class="cc-no">미동의</i>') + '</b><span>' + h(sub) + '</span></button>';
    }).join("");
  }
  function paintConsentWidgets() {
    if (UI.tab === "repair" || UI.tab === "sale") paintConsentChips(UI.tab);
    if (el("pickerList") && PICKER_KIND) renderPickerList(PICKER_KIND);
    paintRailConsent();
  }
  /* 동의서 → 폼 칸 채우기 (지금 열려 있는 폼에 바로) */
  function applyConsentToForm(kind, rec) {
    if (!rec) return;
    var name = String(rec.고객명 || "").trim();
    var tel = recPhone(rec);
    var memo = consentMemoText(rec);
    if (kind === "sale") {
      var sc = el("s_cust"), sp = el("s_phone"), sm = el("s_memo");
      if (!sc) return;
      if (name) sc.value = name;
      if (tel) sp.value = K.phone(tel);
      if (memo) sm.value = memo;
    } else {
      var rc = el("f_cust"), rp = el("f_phone"), rm = el("f_memo");
      if (!rc) return;
      if (name) rc.value = name;
      if (tel) rp.value = K.phone(tel);
      if (memo) rm.value = memo;
    }
    refreshVisitPanel(kind);
    var hostForm = el(kind === "sale" ? "formSale" : "formRepair");
    if (hostForm) { paintQuickCheck(hostForm); paintRequired(hostForm); }
    toast((name || "고객") + "님 동의서 정보를 " + (kind === "sale" ? "판매등록" : "정비접수") + " 폼에 채웠습니다");
  }
  function setPrefillFromConsent(kind, rec) {
    if (!rec) return;
    var name = String(rec.고객명 || "").trim();
    PREFILL.cust = name;
    PREFILL.phone = recPhone(rec);
    PREFILL.memo = consentMemoText(rec);
    PREFILL.model = "";
    if (EDIT) EDIT = null;
    closeSheet();
    go(kind);
    toast((name || "고객") + "님 동의서 정보를 " + (kind === "sale" ? "판매등록" : "정비접수") + " 폼에 채웠습니다");
    PREFILL.cust = ""; PREFILL.phone = ""; PREFILL.memo = "";
  }
  function refreshConsentFromSheet(btn) {
    var conn = sheetConn();
    if (!conn.url || !conn.token) { toast("시트 연결(주소·토큰)이 필요합니다", true); return; }
    if (consentBusy) return;
    consentBusy = true;
    if (btn) btn.disabled = true;
    paintConsentWidgets();
    if (UI.tab === "consent") refreshConsentList();
    pullConsentTab(conn, true).then(function () {
      consentBusy = false;
      if (btn) btn.disabled = false;
      paintConsentWidgets();
      if (UI.tab === "consent") refreshConsentList();
      toast("동의서 최신 내용을 불러왔습니다 · " + K.comma((BASE.consent || []).length) + "건");
    }).catch(function (err) {
      consentBusy = false;
      if (btn) btn.disabled = false;
      paintConsentWidgets();
      if (UI.tab === "consent") refreshConsentList();
      toast("동의서 새로고침 실패 · " + (err && err.message ? err.message : "연결을 확인하세요"), true);
    });
  }

  /* ---------------------------------------------------------- 6-3. v61 새 정비동의서 알림 (딩동 + 음성) */
  var CONSENT_ALERT_KEY = "ymbike.ops.consentAlert.v1";
  var consentAlertOn = true;
  try { consentAlertOn = K.consentAlertPrefOn(localStorage.getItem(CONSENT_ALERT_KEY)); } catch (e) { }
  /* v64: 알림 소리 크기 (0~100%, 기본 100%) — v66: 20%에서 일반 최대, 그 위는 딩동 부스트
     0%면 무음, 1~20% 선형 상승(음성 1.0·차임 1.0), 20~100%는 음성 1.0 유지 + 차임 1.0→5.0 */
  var CONSENT_VOL_KEY = "ymbike.ops.consentVol.v1";
  var consentVol = 100;
  try { consentVol = K.consentVolParse(localStorage.getItem(CONSENT_VOL_KEY)); } catch (e) { }
  var CONSENT_POLL_MS = 10000;
  var CONSENT_POLL_LIMIT = 20;
  var consentWatch = { timer: null, busy: false, ready: false, bootDone: false, consentDone: false, baseline: null, polls: 0, fails: 0, lastOkAt: 0 };
  var ALERT_AUDIO = { ctx: null, unlocked: false, out: null, limited: false };

  function paintConsentVolUi() {
    var label = K.consentVolLabel(consentVol);
    $$("[data-vol-range]").forEach(function (inp) {
      var v = String(consentVol);
      if (String(inp.value) !== v) inp.value = v;
      inp.setAttribute("aria-valuetext", label);
    });
    $$("[data-vol-out]").forEach(function (out) { out.textContent = label; });
  }
  function setConsentVol(raw) {
    consentVol = K.consentVolParse(raw);
    try { localStorage.setItem(CONSENT_VOL_KEY, String(consentVol)); } catch (e) { }
    paintConsentVolUi();
    return consentVol;
  }
  /* 소리 크기 슬라이더 — 화면 어디에 있든(data-vol-range) 입력 즉시 저장하고 % 표시를 맞춘다 */
  document.addEventListener("input", function (e) {
    var t = e.target;
    if (!t || !t.classList || !t.classList.contains("vol-range")) return;
    setConsentVol(t.value);
  });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t || !t.classList || !t.classList.contains("vol-range")) return;
    var pct = setConsentVol(t.value);
    toast(pct <= 0 ? "🔇 정비동의서 알림 소리 크기 0% · 무음" : "🔊 정비동의서 알림 소리 크기 " + pct + "%" + (pct > 20 ? " · 딩동 부스트" : ""));
  });
  function paintConsentAlertUi() {
    var label = consentAlertOn ? "🔊 알림 ON" : "🔇 알림 OFF";
    $$('[data-act="consentAlertToggle"]').forEach(function (b) {
      b.textContent = label;
      b.classList.toggle("on", consentAlertOn);
      b.setAttribute("aria-pressed", consentAlertOn ? "true" : "false");
    });
    var tb = el("topAlertToggle");
    if (tb) { tb.textContent = consentAlertOn ? "🔊 ON" : "🔇 OFF"; tb.classList.toggle("on", consentAlertOn); }
    paintConsentVolUi();
  }
  function alertAudioCtx() {
    try {
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      if (!ALERT_AUDIO.ctx) ALERT_AUDIO.ctx = new AC();
      return ALERT_AUDIO.ctx;
    } catch (e) { return null; }
  }
  /* 브라우저 자동재생 정책 — 첫 클릭 같은 사용자 동작 안에서 AudioContext 를 깨워 둔다 */
  function unlockAlertAudio() {
    var c = alertAudioCtx();
    if (!c) return;
    try { if (c.state === "suspended" && c.resume) c.resume(); } catch (e) { }
    if (ALERT_AUDIO.unlocked) return;
    try {
      var b = c.createBuffer(1, 1, 22050);
      var s = c.createBufferSource();
      s.buffer = b; s.connect(c.destination); s.start(0);
      ALERT_AUDIO.unlocked = true;
    } catch (e) { }
  }
  /* v66: 딩동 출력단 — DynamicsCompressorNode 리미터를 한 번 만들어 재사용한다.
     5.0 배율에서도 디지털 클리핑/찢어짐 없이 체감 음량을 최대한 끌어올린다. */
  function alertOutput(c) {
    if (ALERT_AUDIO.out) return ALERT_AUDIO.out;
    try {
      if (typeof c.createDynamicsCompressor === "function") {
        var comp = c.createDynamicsCompressor();
        comp.threshold.value = -6;
        comp.knee.value = 0;
        comp.ratio.value = 12;
        comp.attack.value = 0.002;
        comp.release.value = 0.15;
        comp.connect(c.destination);
        ALERT_AUDIO.out = comp;
        ALERT_AUDIO.limited = true;
        return comp;
      }
    } catch (e) { }
    ALERT_AUDIO.out = c.destination;
    ALERT_AUDIO.limited = false;
    return c.destination;
  }
  /* 딩동 두 음 차임 (E6 → C6) — v66: 20%에서 일반 최대(1.0), 100%까지 5.0 배율 부스트
     파형은 선명한 triangle 유지 + 2옥타브 보조 배음(0.18) 소량으로 매장 소음 관통력 향상.
     출력단 리미터(threshold -6dB, ratio 12:1)를 통과시켜 5배에서도 찌그러짐 없이 크게 낸다 */
  function playConsentChime() {
    var c = alertAudioCtx();
    if (!c) return;
    var gain = K.consentChimeGain(consentVol); /* 0% 0, 20% 1.0, 100% 5.0 */
    if (gain <= 0) return;
    try { if (c.state === "suspended" && c.resume) c.resume(); } catch (e) { }
    try {
      var now = c.currentTime || 0;
      var outNode = alertOutput(c);
      var peak = Math.max(0.0001, 0.9 * gain);
      if (!ALERT_AUDIO.limited) peak = Math.min(0.98, peak); /* 리미터가 없을 때만 출력 한도 보호 */
      var notes = [[1318.51, 0], [1046.5, 0.24]];
      notes.forEach(function (nn) {
        try {
          [[nn[0], 1], [nn[0] * 2, 0.18]].forEach(function (tone) {
            var o = c.createOscillator(), g = c.createGain();
            o.type = "triangle"; o.frequency.value = tone[0];
            var t0 = now + nn[1];
            g.gain.setValueAtTime(0.0001, t0);
            g.gain.exponentialRampToValueAtTime(Math.max(0.0001, peak * tone[1]), t0 + 0.02);
            g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.65);
            o.connect(g); g.connect(outNode);
            o.start(t0); o.stop(t0 + 0.7);
          });
        } catch (e) { }
      });
    } catch (e) { }
  }
  function speakConsentAlert(text) {
    if (!text) return;
    var vol = K.consentTtsVol(consentVol); /* v66: 0~1.0, 20%부터 1.0 최대 */
    if (vol <= 0) return; /* v64: 0%면 무음 */
    try {
      var syn = window.speechSynthesis;
      if (!syn || typeof SpeechSynthesisUtterance === "undefined") return;
      try { syn.cancel(); } catch (e) { }
      var u = new SpeechSynthesisUtterance(text);
      u.lang = "ko-KR"; u.rate = 0.96; u.pitch = 1; u.volume = vol;
      try {
        var vs = syn.getVoices ? syn.getVoices() : [];
        for (var i = 0; i < vs.length; i++) { if (/^ko/i.test(vs[i].lang || "")) { u.voice = vs[i]; break; } }
      } catch (e) { }
      syn.speak(u);
    } catch (e) { }
  }
  function notifyNewConsents(list) {
    var text = K.consentAlertSpeech(list);
    if (!text) return;
    toast("🔔 " + text);
    if (!consentAlertOn) return;
    unlockAlertAudio();
    playConsentChime();
    setTimeout(function () { speakConsentAlert(text); }, 650);
  }
  function toggleConsentAlert() {
    consentAlertOn = !consentAlertOn;
    try { localStorage.setItem(CONSENT_ALERT_KEY, consentAlertOn ? "1" : "0"); } catch (e) { }
    paintConsentAlertUi();
    if (consentAlertOn) { unlockAlertAudio(); toast("정비동의서 새 접수 알림 ON · 딩동과 음성으로 알려 드립니다"); }
    else toast("정비동의서 새 접수 알림 OFF · 소리 없이 목록만 최신화합니다");
  }
  function testConsentAlert() {
    if (K.consentChimeGain(consentVol) <= 0) { toast("🔇 알림 소리 크기 0% · 소리가 꺼져 있습니다. 볼륨을 올려 보세요"); return; }
    unlockAlertAudio();
    playConsentChime();
    var sample = K.consentAlertSpeech([{ __key: "test" }]);
    setTimeout(function () { speakConsentAlert(sample); }, 650);
    toast("🔔 알림 테스트 · 딩동 소리와 음성 안내 · " + consentVol + "%");
  }
  /* 첫 로드(boot·초기 동의서 불러오기)가 끝난 뒤의 동의서 키 집합을 baseline 으로 잡는다 → 기존 동의서로는 알림이 울리지 않는다 */
  function consentWatchSeed() {
    if (consentWatch.ready || !consentWatch.bootDone || !consentWatch.consentDone) return;
    consentWatch.baseline = K.consentKeySet(BASE.consent);
    consentWatch.ready = true;
  }
  function markConsentBootDone() { consentWatch.bootDone = true; consentWatchSeed(); }
  function markConsentConsentDone() { consentWatch.consentDone = true; consentWatchSeed(); }
  function sheetConsentTailUrl(conn) {
    return sheetApiUrl(conn, "action=tab&tab=consent&compact=1&fresh=1&limit=" + CONSENT_POLL_LIMIT);
  }
  /* 10초마다(화면이 보일 때만) 캐시 없는 가벼운 경로로 새 동의서를 확인한다. 실패는 조용히 다음 주기에 재시도 */
  function consentWatchTick() {
    if (document.visibilityState !== "visible") return;
    if (navigator.onLine === false) return;
    if (!consentWatch.ready) return;
    var conn = sheetConn();
    if (!conn.url || !conn.token) return;
    if (consentWatch.busy || autoSyncBusy || pushActive > 0) return;
    consentWatch.busy = true;
    consentWatch.polls++;
    fetchJson(sheetConsentTailUrl(conn), 9000).then(function (r) {
      consentWatch.busy = false;
      var got = fromAny(r.data && r.data.data, CONSENT_COLS, "c");
      if (!got) return;
      prepConsent(got);
      var merged = K.mergeByRow(BASE.consent, got);
      if (!merged.ok) return;
      var changed = merged.changed;
      BASE.consent = prepConsent(merged.list);
      var freshOnes = K.newConsents(consentWatch.baseline, got);
      if (freshOnes.length) {
        consentWatch.baseline = K.consentKeySet(BASE.consent);
        consentWatch.lastOkAt = Date.now();
        saveSheetCache();
        paintConsentWidgets();
        var hubN = document.querySelector("[data-consent-hub]");
        if (hubN) hubN.textContent = consentCountText();
        if (UI.tab === "consent") refreshConsentList();
        notifyNewConsents(freshOnes);
      } else if (changed) {
        consentWatch.baseline = K.consentKeySet(BASE.consent);
        consentWatch.lastOkAt = Date.now();
        saveSheetCache();
        paintConsentWidgets();
        if (UI.tab === "consent") refreshConsentList();
      }
    }).catch(function () {
      consentWatch.busy = false;
      consentWatch.fails++;
    });
  }
  function startConsentWatch() {
    if (consentWatch.timer) return;
    consentWatch.timer = setInterval(consentWatchTick, CONSENT_POLL_MS);
  }

  /* v64: 정비동의서 화면 상단 알림 바 — ON/OFF · 테스트 · 소리 크기 슬라이더 */
  function consentAlertBarHtml() {
    return '<section class="consent-alert" aria-label="정비동의서 새 접수 알림">' +
        '<div class="ca-btns">' +
          '<button type="button" class="ca-btn' + (consentAlertOn ? " on" : "") + '" data-act="consentAlertToggle" aria-pressed="' + (consentAlertOn ? "true" : "false") + '" title="새 정비동의서가 접수되면 딩동 소리와 음성으로 알려 줍니다">' + (consentAlertOn ? "🔊 알림 ON" : "🔇 알림 OFF") + '</button>' +
          '<button type="button" class="ca-btn" data-act="consentAlertTest" title="딩동 소리와 음성 안내를 미리 들어 봅니다">테스트</button>' +
        '</div>' +
        '<label class="consent-vol" title="정비동의서 알림 소리 크기 · 20%에서 일반 최대, 그 위는 딩동 부스트(최대 5배)">' +
          '<input type="range" class="vol-range" data-vol-range min="0" max="100" step="5" value="' + consentVol + '" aria-label="정비동의서 알림 소리 크기" />' +
          '<span class="vol-out" data-vol-out>' + h(K.consentVolLabel(consentVol)) + '</span>' +
        '</label>' +
      '</section>';
  }
  function viewConsent() {
    var kpi = [
      { label: "전체 동의서", id: "csTotal", sub: "QR·매장 접수" },
      { label: "동의함", id: "csYes", sub: "고객확인란 동의", hl: true },
      { label: "미동의", id: "csNo", sub: "확인 필요" },
      { label: "최근 30일", id: "csRecent", sub: "새 제출" }
    ].map(function (k) {
      return '<article class="kpi' + (k.hl ? " hl" : "") + '"><span class="k-label">' + h(k.label) + '</span>' +
        '<span class="k-value num"><span id="' + k.id + '">…</span></span>' +
        '<span class="k-sub">' + h(k.sub) + '</span></article>';
    }).join("");
    return '<div class="view-head thin">' +
        '<span class="view-meta">' + h(consentCountText()) + "</span></div>" +
      consentAlertBarHtml() +
      '<div class="kpis four consent-kpis">' + kpi + '</div>' +
      '<section class="card list-card">' +
        '<div class="list-head"><div class="sec-head" style="margin:0"><h2>동의 기록 <span class="muted" id="consentCount"></span></h2>' +
          '<span class="muted" id="consentState" style="font-size:.7rem;font-weight:600"></span></div>' +
          '<div class="tools"><div class="row1">' +
            '<div class="search-wrap has-clear"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
              '<input id="consentQ" type="search" placeholder="고객명 · 전화번호 · 비고 검색" autocomplete="off" value="' + h(UI.consent.q) + '" />' +
              searchClearHtml("consentQ", UI.consent.q) + "</div>" +
            '<select class="select-mini" id="consentFilter">' +
              '<option value=""' + (!UI.consent.filter ? " selected" : "") + '>동의 전체</option>' +
              '<option value="yes"' + (UI.consent.filter === "yes" ? " selected" : "") + '>동의함</option>' +
              '<option value="no"' + (UI.consent.filter === "no" ? " selected" : "") + '>미동의</option></select>' +
          '</div>' +
          '<div class="sorts" id="consentSort">' + sortBtnsHtml("consent", UI.consent.sort, [["new", "최신순"], ["old", "오래된순"], ["name", "이름순"]]) + '</div>' +
          '</div>' +
        '</div>' +
        '<div id="consentList" class="rows"></div>' +
      '</section>';
  }
  function consentRow(r) {
    var agreed = K.isAgreed(r.동의);
    var p = K.parseStamp(r.타임스탬프);
    var meta = consentRowMeta(r);
    return '<button class="row" type="button" data-act="openConsent" data-key="' + h(r.__key) + '">' +
      '<div style="min-width:0">' +
        '<div class="r-top"><span class="r-name">' + h(r.고객명 || "이름 없음") + "</span>" +
          (agreed ? '<span class="badge s5">동의</span>' : '<span class="badge grey">미동의</span>') + "</div>" +
        '<div class="r-meta">' + h(meta || "–") + "</div>" +
      "</div>" +
      '<div class="r-right">' +
        '<span class="r-amount consent-date">' + h(p ? (K.shortDate(p.date) + " " + K.weekday(p.date)) : "–") + "</span>" +
        '<span class="r-date">' + h(p && p.time ? p.time : "") + "</span>" +
      "</div></button>";
  }
  function refreshConsentList() {
    var box = el("consentList");
    if (!box) return;
    paintConsentStats();
    var cnt = el("consentCount"), state = el("consentState");
    var conn = sheetConn(), linked = !!(conn.url && conn.token);
    if (!consentFull) {
      if (consentBusy) {
        box.innerHTML = '<div class="empty"><b>정비동의서를 불러오는 중…</b>시트에서 기록을 가져오고 있습니다.</div>';
        if (cnt) cnt.textContent = "";
        if (state) state.textContent = "";
        return;
      }
      if (!linked && !(BASE.consent || []).length) {
        box.innerHTML = '<div class="empty"><b>시트 연결이 필요합니다</b>정비동의서에는 고객 개인정보가 있어 토큰으로 연결된 기기에서만 불러옵니다.' +
          '<div style="margin-top:12px"><button class="btn sm lime" type="button" data-act="openSettings">시트 연결 설정</button></div></div>';
        if (cnt) cnt.textContent = "";
        if (state) state.textContent = "";
        return;
      }
    }
    var list = BASE.consent || [];
    list = K.search(list, UI.consent.q, ["고객명", "전화번호", "연락처", "phone", "연령대", "비고", "참고1", "참고2", "참고3", "참고4", "참고5", "레코드ID", "타임스탬프", "동의"]);
    if (UI.consent.filter === "yes") list = list.filter(function (r) { return K.isAgreed(r.동의); });
    if (UI.consent.filter === "no") list = list.filter(function (r) { return !K.isAgreed(r.동의); });
    list = sortConsent(list, UI.consent.sort);
    var limit = UI.consent.page * 30;
    var shown = list.slice(0, limit);
    box.innerHTML = shown.length
      ? shown.map(consentRow).join("") + (list.length > shown.length
        ? '<div class="more-row"><button type="button" data-act="more" data-scope="consent">' + K.comma(list.length - shown.length) + "건 더 보기</button></div>"
        : "")
      : '<div class="empty"><b>조건에 맞는 동의서가 없습니다</b>검색어를 지우거나 다른 이름·번호로 찾아보세요.</div>';
    if (cnt) cnt.textContent = K.comma(list.length) + "건";
    if (state) state.textContent = consentFull ? "전체 " + K.comma(BASE.consent.length) + "건" : "최근 " + K.comma(BASE.consent.length) + "건 표시 중";
  }
  function bindConsent() {
    var q = el("consentQ");
    if (!q) return;
    /* v120: render 로 다시 그린 화면에서도 입력칸·필터가 검색 상태(UI.consent.*)와 100% 같도록 맞춘다 */
    q.value = UI.consent.q || "";
    paintSearchClear("consentQClear", UI.consent.q);
    setSelectValue(el("consentFilter"), UI.consent.filter || "");
    var timer;
    q.addEventListener("input", function () {
      paintSearchClear("consentQClear", q.value);
      clearTimeout(timer);
      timer = setTimeout(function () {
        UI.consent.q = q.value; UI.consent.page = 1;
        if (!consentFull && q.value.trim()) ensureConsent();
        refreshConsentList();
      }, 110);
    });
    var f = el("consentFilter");
    if (f) f.addEventListener("change", function (e) { UI.consent.filter = e.target.value; UI.consent.page = 1; refreshConsentList(); });
    refreshConsentList();
    ensureConsent();
  }
  function openConsentDetail(key) {
    var r = (BASE.consent || []).filter(function (x) { return x.__key === key; })[0];
    if (!r) return;
    var agreed = K.isAgreed(r.동의);
    var p = K.parseStamp(r.타임스탬프);
    var ph = recPhone(r);
    var tel = String(ph || "").replace(/[^\d]/g, "");
    var memo = String(r.비고 || "").trim();
    var extras = [["참고 1열", r.참고1], ["참고 2열", r.참고2], ["참고 3열", r.참고3], ["참고 4열", r.참고4], ["참고 5열", r.참고5]]
      .filter(function (x) { return String(x[1] || "").trim(); });
    openSheet(
      '<h2 class="sheet-title">' + h(r.고객명 || "이름 없음") + '</h2>' +
      '<p class="sheet-sub">' + h(p ? (K.dateText(p.date) + (p.time ? " " + p.time : "")) : (r.타임스탬프 || "일시 없음")) + "</p>" +
      '<dl class="kv">' +
        "<dt>동의</dt><dd>" + (agreed ? '<span class="badge s5">동의합니다</span>' : '<span class="badge grey">' + h(r.동의 || "미확인") + "</span>") + "</dd>" +
        "<dt>연락처</dt><dd>" + (ph ? '<a href="tel:' + h(tel) + '">' + h(K.phone(ph)) + "</a>" : "–") + "</dd>" +
        (r.연령대 ? "<dt>연령대</dt><dd>" + h(r.연령대) + "</dd>" : "") +
        (r.방문일 ? "<dt>방문일</dt><dd>" + linkify(r.방문일) + "</dd>" : "") +
        (memo ? "<dt>비고</dt><dd>" + linkify(memo) + "</dd>" : "") +
        extras.map(function (x) { return "<dt>" + h(x[0]) + "</dt><dd>" + linkify(x[1]) + "</dd>"; }).join("") +
        (r.레코드ID ? '<dt>레코드 ID</dt><dd class="rid">' + linkify(r.레코드ID) + "</dd>" : "") +
        "<dt>시트 행</dt><dd>" + h(K.rowOf(r) || "–") + "</dd>" +
      "</dl>" +
      '<p class="kicker" style="margin-bottom:7px">이 동의서로 폼 채우기</p>' +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="consentToRepair" data-key="' + h(key) + '">정비접수로 채우기</button>' +
        '<button class="btn" type="button" data-act="consentToSale" data-key="' + h(key) + '">판매등록으로 채우기</button>' +
      "</div>" +
      '<div class="sheet-actions">' +
        (tel ? '<a class="btn" href="tel:' + h(tel) + '">전화</a><a class="btn" href="sms:' + h(tel) + '">문자</a>' : "") +
        (ph ? '<button class="btn ghost" type="button" data-act="copy" data-v="' + h(ph) + '">번호 복사</button>' : "") +
        '<button class="btn danger" type="button" data-act="delConsent" data-key="' + h(key) + '">삭제</button>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      "</div>"
    );
  }

  /* ---------------------------------------------------------- 7-0. 기존 고객 불러오기 · 빠른 확인 */
  /* 오른쪽 보조 칼럼(이전 방문 이력 위) — 기존 고객 검색 · 내역 보기 1줄 버튼 (v50) */
  function entryLinks(kind) {
    var isSale = kind === "sale";
    var href = isSale ? "#/sale-list" : "#/repair-list";
    var label = isSale ? "판매 내역" : "정비 내역";
    var cnt = isSale ? "sale" : "repair";
    var n = isSale ? salesAll().length : repairs().length;
    return '<div class="side-links">' +
      '<button type="button" class="side-btn cust" data-act="openCustPicker" data-kind="' + kind + '">🔎 기존 고객 검색</button>' +
      '<a class="side-btn" href="' + href + '" data-nav="' + cnt + '-list">' + label + ' <b class="num" data-cnt="' + cnt + '">' + K.comma(n) + '</b> →</a>' +
      '</div>';
  }
  /* 저장 전 한 줄 확인 — 고객 · 상태 · 모델 · 금액/잔액 */
  function quickCheckStrip(kind) {
    return '<div class="quick-check" id="quickCheck" data-kind="' + kind + '"></div>';
  }
  function paintQuickCheck(form) {
    var box = el("quickCheck");
    if (!box || !form) return;
    var kind = box.getAttribute("data-kind") || (form.id === "formSale" ? "sale" : "repair");
    var isSale = kind === "sale";
    var name = (el(isSale ? "s_cust" : "f_cust") || {}).value || "";
    var brand = (el(isSale ? "s_brand" : "f_brand") || {}).value || "";
    var model = (el(isSale ? "s_model" : "f_model") || {}).value || "";
    var status = (el(isSale ? "s_status" : "f_status") || {}).value || "";
    var t = isSale
      ? saleFormTotals()
      : K.repairTotals({ 공임: numOf("f_price"), 할인: numOf("f_disc"), 선금: numOf("f_paid") });
    var rest = isSale ? (t.change ? -t.change : t.rest) : (t.change ? -t.change : t.rest);
    var money = t.total ? K.won(t.total) : "금액 없음";
    var restTxt = t.change ? "거스름돈 " + K.won(t.change) : (rest ? (isSale ? "잔금 " : "잔액 ") + K.won(rest) : "완납");
    box.innerHTML =
      '<span class="qc-i"><em>고객</em><b>' + h(name.trim() || "미기재") + "</b></span>" +
      '<span class="qc-i"><em>상태</em><b>' + h(status || "–") + "</b></span>" +
      '<span class="qc-i"><em>자전거</em><b>' + h([brand, model].filter(Boolean).join(" ") || "–") + "</b></span>" +
      '<span class="qc-i money"><em>' + (isSale ? "결제총액" : "결제예정") + '</em><b class="lime">' + h(money) + "</b></span>" +
      '<span class="qc-i rest' + (t.change || rest ? " warn" : "") + '"><em>' + (t.change ? "거스름돈" : (isSale ? "잔금" : "잔액")) + '</em><b>' + h(t.change ? K.won(t.change) : (rest ? K.won(rest) : "0원")) + "</b></span>";
  }
  /* 고객 검색 시트 — 폼 위 [검색] 에서 열린다 */
  function openCustPicker(kind) {
    openSheet(
      '<h2 class="sheet-title">🔎 기존 고객 검색</h2>' +
      '<p class="sheet-sub">고르면 ' + (kind === "sale" ? "판매등록" : "정비접수") + ' 폼에 그대로 채워집니다.</p>' +
      '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
        '<input id="custPickQ" type="search" placeholder="고객명 · 번호 뒤 4자리 · 모델" autocomplete="off" /></div>' +
      '<p class="hint" id="custPickHint" style="margin:7px 0 8px"></p>' +
      '<div id="custPickList" class="picker-list"></div>',
      function () {
        var q = el("custPickQ");
        if (q) {
          var timer;
          q.addEventListener("input", function () {
            clearTimeout(timer);
            timer = setTimeout(function () { renderCustPicker(kind); }, 110);
          });
        }
        renderCustPicker(kind);
      }
    );
  }
  function renderCustPicker(kind) {
    var box = el("custPickList");
    if (!box) return;
    var q = el("custPickQ") ? el("custPickQ").value : "";
    var all = custGroups();
    var list = K.findCustomers(all, q).slice(0, 40);
    var hint = el("custPickHint");
    if (hint) hint.textContent = q ? "검색 결과 " + K.comma(K.findCustomers(all, q).length) + "명" : "전체 " + K.comma(all.length) + "명 · 최근 거래순";
    if (!all.length) {
      box.innerHTML = '<div class="empty"><b>고객 기록이 없습니다</b>시트를 연결하면 실제 고객 기록에서 찾을 수 있습니다.</div>';
      return;
    }
    box.innerHTML = list.length ? list.map(function (g) {
      return '<button class="pkr-row" type="button" data-act="pickCust" data-kind="' + h(kind) + '" data-key="' + h(g.key) + '">' +
        '<span class="pkr-main"><strong>' + h(g.name || "이름 없음") + '</strong>' +
          '<small>' + h([g.phone, g.brand, g.model].filter(Boolean).join(" · ") || "기록 없음") + "</small>" +
          '<small class="pkr-badges">' + custBadges(g) + "</small></span>" +
        '<span class="pkr-date">' + h(g.lastDate ? K.shortDate(g.lastDate) : "") + "</span></button>";
    }).join("") : '<div class="empty"><b>조건에 맞는 고객이 없습니다</b>다른 이름·번호로 찾아보세요.</div>';
  }
  /* 고른 고객을 지금 열려 있는 폼에 채운다 (최근 기록의 브랜드·모델까지) */
  function applyCustomerToForm(kind, key) {
    var g = custGroups().filter(function (x) { return x.key === key; })[0];
    if (!g) return;
    var isSale = kind === "sale";
    var c = el(isSale ? "s_cust" : "f_cust"), p = el(isSale ? "s_phone" : "f_phone");
    var b = el(isSale ? "s_brand" : "f_brand"), m = el(isSale ? "s_model" : "f_model");
    if (!c) return;
    if (g.name) c.value = g.name;
    if (g.tel || g.phone) p.value = K.phone(g.tel || g.phone);
    if (g.brand && !b.value) b.value = g.brand;
    if (g.model && !m.value) m.value = g.model;
    if (isSale && m.value) { if (invMap()[m.value.trim()]) saleSyncMainState(); paintSaleStock(m.value.trim()); }
    closeSheet();
    recalc(el(isSale ? "formSale" : "formRepair"));
    paintQuickCheck(el(isSale ? "formSale" : "formRepair"));
    refreshVisitPanel(kind);
    toast((g.name || "고객") + "님 최근 기록으로 폼을 채웠습니다");
  }

  /* ---------------------------------------------------------- 6-6. 이전 방문 이력 패널 (v35)
     고객명·전화번호가 입력되거나 동의서·기존 고객 검색으로 채워지면
     그 고객의 지난 정비·판매 기록을 바로 찾아 보여 준다. */
  function visitPanelHtml(kind) {
    return '<aside class="card visit-panel" id="visitPanel" data-kind="' + h(kind) + '" aria-live="polite">' +
      '<div class="vp-head">' +
        '<div class="vp-title"><strong>🕒 이전 방문 이력</strong>' +
          '<small id="visitSub">고객명 · 번호 입력 시 표시</small></div>' +
        '<button type="button" class="vp-toggle" data-act="visitToggle" aria-expanded="' + (VISIT.open ? "true" : "false") + '">' + (VISIT.open ? "접기" : "보기") + '</button>' +
      '</div>' +
      '<div class="vp-body" id="visitBody"></div>' +
    '</aside>';
  }
  /* 방문 한 건 — 날짜 · 구분 · 자전거 · 내용 · 부품/처리 · 금액 · 상태 + 이 자전거 채우기 */
  function visitRowHtml(x, formKind, showWho) {
    var rec = x.rec || {};
    var isSale = x.kind === "sale";
    var st = x.canceled ? "취소" : (isSale ? saleStatus(rec) : repStatus(rec));
    var brand = String(rec.수입사 || "").trim();
    var model = String(rec.모델명 || "").trim();
    var bike = [brand, model].filter(Boolean).join(" ").trim();
    var content = isSale
      ? String(rec.진행메모 || rec.비고 || rec.내용 || "").trim()
      : String(rec.접수내용 || "").trim();
    var result = "";
    if (isSale) {
      var saleNote = String(rec.비고 || "").trim();
      if (saleNote && saleNote !== content) result = saleNote;
    } else {
      var quote = String(rec.견적 || rec.정비부품 || "").trim();
      if (quote && quote !== content) result = "처리 " + quote;
    }
    var dateTxt = x.date ? (K.shortDate(x.date) + " " + K.weekday(x.date)) : "–";
    var badges = '<span class="badge ' + (isSale ? "s5" : "s1") + '">' + (isSale ? "판매" : "정비") + "</span>" +
      (x.canceled ? '<span class="badge grey">취소</span>' : (st ? '<span class="badge ' + statusClass(st) + '">' + h(st) + "</span>" : ""));
    var who = showWho ? ' <em class="vp-who">' + h([rec.고객명, rec.전화번호 ? K.phone(rec.전화번호) : ""].filter(Boolean).join(" · ")) + "</em>" : "";
    var rest = x.rest ? '<span class="vp-rest">미수 ' + K.won(x.rest) + "</span>" : "";
    var fill = (brand || model) && model !== SALE_GOODS_MODEL ? '<button type="button" class="vp-fill" data-act="visitBike" data-kind="' + h(formKind) + '" data-brand="' + h(brand) + '" data-model="' + h(model) + '" data-size="' + h(rec.사이즈 || "") + '" data-phone="' + h(recPhone(rec)) + '" data-name="' + h(rec.고객명 || "") + '">이 자전거 채우기</button>' : "";
    return '<div class="vp-row">' +
      '<div class="vp-row-top"><span class="vp-date num">' + h(dateTxt) + "</span>" + badges +
        '<span class="vp-amt num">' + h(x.amount ? K.won(x.amount) : "무상") + "</span></div>" +
      '<div class="vp-bike">' + h(bike || "자전거 미기재") + who + "</div>" +
      (content ? '<div class="vp-detail">' + h(content) + "</div>" : "") +
      (result ? '<div class="vp-sub">' + h(result) + "</div>" : "") +
      (rest || fill ? '<div class="vp-row-foot">' + rest + fill + "</div>" : "") +
    "</div>";
  }
  function paintVisitPanel(kind, force) {
    var panel = el("visitPanel");
    if (!panel) return;
    kind = kind || panel.getAttribute("data-kind") || (UI.tab === "sale" ? "sale" : "repair");
    var body = el("visitBody"), sub = el("visitSub"), toggle = $(".vp-toggle", panel);
    if (!body) return;
    var isSale = kind === "sale";
    var cust = el(isSale ? "s_cust" : "f_cust"), phoneInp = el(isSale ? "s_phone" : "f_phone");
    var name = cust ? cust.value.trim() : "";
    var tel = phoneInp ? phoneInp.value.trim() : "";
    /* 입력값이 그대로면 다시 그리지 않는다 — 입력칸 blur(change) 때 패널을 갈아끼우면
       그 순간 누르던 [이 자전거 채우기] 버튼이 DOM에서 사라져 탭이 무산된다. */
    var sig = name + "\u0000" + tel;
    if (!force && panel.getAttribute("data-sig") === sig) return;
    panel.setAttribute("data-sig", sig);
    var hasQuery = !!(name || tel);
    panel.classList.toggle("empty", !hasQuery);
    panel.classList.toggle("collapsed", !VISIT.open);
    if (toggle) {
      toggle.hidden = !hasQuery;
      toggle.textContent = VISIT.open ? "접기" : "보기";
      toggle.setAttribute("aria-expanded", VISIT.open ? "true" : "false");
    }
    if (!hasQuery) {
      panel.classList.remove("has-hits");
      if (sub) sub.textContent = "고객명 · 번호 입력 시 표시";
      body.innerHTML = "";
      return;
    }
    var hist = K.customerHistory(custGroups(), name, tel);
    if (!hist.groups.length) {
      panel.classList.remove("has-hits");
      if (sub) sub.textContent = "일치하는 기존 고객이 없습니다";
      body.innerHTML = '<p class="vp-empty"><b>' + h(name || K.phone(tel)) + '</b> 이전 기록 없음 · 신규 고객이면 그대로 저장</p>';
      return;
    }
    panel.classList.add("has-hits");
    var g0 = hist.groups[0];
    var who = (g0.name || "이름 없음") + (hist.groups.length > 1 ? " 외 " + (hist.groups.length - 1) + "명" : "");
    if (sub) sub.textContent = who + (hist.groups.length === 1 && hist.phone ? " · " + hist.phone : "") + " · 정비 " + hist.repairN + "건 · 판매 " + hist.saleN + "건";
    var mobile = (window.innerWidth || 1024) < 960;
    var limit = mobile ? 5 : 8;
    var rows = hist.rows.slice(0, limit);
    var html = "";
    if (hist.unpaid) {
      html += '<div class="vp-unpaid"><span>⚠ 미수금</span><b class="num">' + K.won(hist.unpaid) + "</b></div>";
    }
    html += '<div class="vp-list">' + rows.map(function (x) { return visitRowHtml(x, kind, hist.groups.length > 1); }).join("") + "</div>";
    if (hist.totalN > rows.length) {
      html += '<p class="vp-more">최근 ' + rows.length + "건 표시 · " + K.comma(hist.totalN - rows.length) + "건 더 있음</p>";
    }
    html += '<a class="vp-all" href="#/customers" data-act="visitAll" data-q="' + h(name || K.phone(tel)) + '">전체 이력 보기' + (hist.totalN ? " (" + K.comma(hist.totalN) + "건)" : "") + " →</a>";
    body.innerHTML = html;
  }
  function scheduleVisitPaint(kind) {
    clearTimeout(VISIT.timer);
    VISIT.timer = setTimeout(function () { paintVisitPanel(kind); }, 90);
  }
  function refreshVisitPanel(kind, force) {
    clearTimeout(VISIT.timer);
    paintVisitPanel(kind, force);
  }
  function bindVisitPanel(kind) {
    var isSale = kind === "sale";
    var cust = el(isSale ? "s_cust" : "f_cust"), phoneInp = el(isSale ? "s_phone" : "f_phone");
    if (cust) {
      cust.addEventListener("input", function () { scheduleVisitPaint(kind); });
      cust.addEventListener("change", function () { refreshVisitPanel(kind); });
    }
    if (phoneInp) {
      phoneInp.addEventListener("input", function () { scheduleVisitPaint(kind); });
      phoneInp.addEventListener("change", function () { refreshVisitPanel(kind); });
    }
    refreshVisitPanel(kind);
  }
  /* ---------------------------------------------------------- v76. 미진행 패널
     정비 접수·판매 등록 오른쪽 칼럼 아래쪽에 '출고완료'와 '취소'를 뺀 기록을 최신순으로 간단히 보여 준다.
     행을 누르면 기존 상세 모달(openRepair/openSale)이 열리고, 상태·삭제가 바뀌면 refreshPendingPanel 로 바로 갱신한다. */
  var PENDING_KIND = "repair"; /* 마지막으로 그린 미진행 패널 종류 — 스모크 테스트용 */
  function pendingRowsOf(kind) {
    var isSale = kind === "sale";
    var src = isSale ? salesAll() : repairs();
    var out = [];
    for (var i = 0; i < src.length; i++) {
      var r = src[i];
      if (!r) continue;
      var st = isSale ? saleStatus(r) : repStatus(r);
      if (st === "출고완료" || st === "취소") continue;
      if (K.isCanceled(r)) continue;
      out.push({ r: r, st: st, date: String((isSale ? r.계약일 : r.접수일) || ""), i: i, row: K.rowOf(r) });
    }
    out.sort(function (a, b) {
      if (a.date !== b.date) return a.date < b.date ? 1 : -1;
      var ra = a.row === null ? a.i : a.row, rb = b.row === null ? b.i : b.row;
      return rb - ra;
    });
    return out;
  }
  function pendingRowHtml(x, isSale) {
    var r = x.r;
    var bike = [r.수입사, r.모델명].filter(Boolean).join(" ").trim();
    var what = isSale ? String(r.진행메모 || r.내용 || "").trim() : String(r.접수내용 || "").trim();
    var meta = [bike, what].filter(Boolean).join(" · ");
    return '<button type="button" class="pp-row" data-act="' + (isSale ? "openSale" : "openRepair") + '" data-key="' + h(r.__key) + '">' +
      '<div class="pp-row-top"><span class="pp-name">' + h(r.고객명 || "고객 미기재") + "</span>" + badge(x.st) +
        '<span class="pp-date num">' + h(K.shortDate(x.date)) + "</span></div>" +
      (meta ? '<div class="pp-meta">' + h(meta) + "</div>" : "") +
      "</button>";
  }
  function pendingPanelHtml(kind, hidden) {
    PENDING_KIND = kind === "sale" ? "sale" : "repair";
    /* v92: 판매 내역을 펼치면 미진행 판매 패널을 숨긴다 (kind 인자만 준 경우) */
    if (hidden === undefined) hidden = kind === "sale" ? !!UI.sale.sheet : false;
    var isSale = kind === "sale";
    var list = pendingRowsOf(kind);
    var rows = list.length ? list.map(function (x) { return pendingRowHtml(x, isSale); }).join("") : '<p class="pp-empty">미진행 기록이 없습니다</p>';
    return '<aside class="card pending-panel" id="pendingPanel" data-kind="' + h(kind) + '"' + (hidden ? " hidden" : "") + ' aria-live="polite">' +
      '<div class="pp-head"><strong>' + (isSale ? "📦 미진행 판매 " : "🛠️ 미진행 ") + '<b class="num" id="pendingCount">' + K.comma(list.length) + "</b>건</strong>" +
        '<small class="pp-sub">출고완료 · 취소 제외</small></div>' +
      '<div class="pp-list" id="pendingList">' + rows + "</div></aside>";
  }
  function refreshPendingPanel() {
    var panel = el("pendingPanel");
    if (!panel) return;
    var kind = PENDING_KIND || panel.getAttribute("data-kind") || "repair";
    PENDING_KIND = kind;
    var isSale = kind === "sale";
    var list = pendingRowsOf(kind);
    var cnt = el("pendingCount");
    if (cnt) cnt.textContent = K.comma(list.length);
    var box = el("pendingList");
    if (box) box.innerHTML = list.length ? list.map(function (x) { return pendingRowHtml(x, isSale); }).join("") : '<p class="pp-empty">미진행 기록이 없습니다</p>';
  }

  /* 과거 방문의 자전거·고객 정보를 지금 폼에 한 번에 채운다 (v58: 전화번호·고객명도 함께) */
  function fillBikeFromVisit(kind, brand, model, size, phone, name) {
    var isSale = kind === "sale";
    var b = el(isSale ? "s_brand" : "f_brand"), m = el(isSale ? "s_model" : "f_model");
    if (!b || !m) return;
    if (brand) b.value = brand;
    if (model) m.value = model;
    var tel = String(phone || "").trim();
    var telInp = el(isSale ? "s_phone" : "f_phone");
    if (tel && telInp) telInp.value = K.phone(tel);
    var custInp = el(isSale ? "s_cust" : "f_cust");
    var who = String(name || "").trim();
    if (who && custInp) custInp.value = who;
    if (isSale) {
      var sz = el("s_size");
      if (size && sz && !sz.value.trim()) sz.value = size;
      saleSyncMainState();
      if (model) paintSaleStock(model.trim());
    }
    var form = el(isSale ? "formSale" : "formRepair");
    recalc(form);
    paintQuickCheck(form);
    refreshVisitPanel(kind);
    try { m.scrollIntoView({ block: "center", behavior: "smooth" }); } catch (e) { }
    toast("이 자전거 정보를 폼에 채웠습니다 · " + [brand, model].filter(Boolean).join(" ") + (tel ? " · " + K.phone(tel) : ""));
  }

  /* ---------------------------------------------------------- 7. 화면: 정비 */
  /* 필수칸 표시 — 비어 있으면 '필수' 알약, 채우면 민트 ✓ 로 바꿔 단다 */
  function reqMarks() {
    return '<span class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span>';
  }
  /* 필수칸 하나의 지금 값 — 태그칸은 쌓인 태그 + 입력줄에 적힌 것까지 센다 */
  function reqValueOf(box) {
    var inp = box.querySelector("input, textarea, select");
    if (!inp) return "";
    var typed = String(inp.value || "").trim();
    var tags = TAGS[inp.id];
    if (tags && tags.length) return tags.join(", ") + (typed ? ", " + typed : "");
    return typed;
  }
  function paintRequired(form) {
    if (!form || !form.querySelectorAll) return;
    /* v128: 용품 판매가 1개 이상 있으면 판매 등록/수정의 자전거 필수(수입사·브랜드 · 모델명 · 자전거 금액)를 해제한다 */
    var saleForm = form.id === "formSale";
    var relax = saleForm && saleHasGoodsNow();
    var goodsOnly = saleForm && saleGoodsOnlyNow();
    var goodsOpt = saleForm ? el("sPriceGoodsOpt") : null;
    if (goodsOpt) goodsOpt.hidden = !goodsOnly;
    var list = form.querySelectorAll(".field.req");
    for (var i = 0; i < list.length; i++) {
      var box = list[i];
      var inp = box.querySelector ? box.querySelector("input, textarea, select") : null;
      var fid = inp && inp.id ? inp.id : "";
      var relaxed = relax && (fid === "s_brand" || fid === "s_model" || fid === "s_price");
      var ok = !!reqValueOf(box);
      if (relaxed) {
        box.classList.remove("need");
        box.classList.add("relaxed");
        box.classList.toggle("ok", ok);
      } else {
        box.classList.remove("relaxed");
        box.classList.toggle("ok", ok);
        box.classList.toggle("need", !ok);
      }
    }
  }
  function field(cfg) {
    var cls = "field" + (cfg.wide ? " wide" : "") + (cfg.cls ? " " + cfg.cls : "") + (cfg.req ? " req need" : "");
    var id = cfg.id;
    /* v89: labelExtra — 라벨 안에 동적으로 켜고 끄는 표시(예: '· 1번 자전거')를 넣을 때 */
    var label = '<label for="' + id + '">' + h(cfg.label) + (cfg.labelExtra || "") + (cfg.opt ? ' <span class="opt">' + h(cfg.opt) + "</span>" : "") + (cfg.req ? reqMarks() : "") + "</label>";
    var body;
    if (cfg.type === "select") {
      body = '<select class="inp" id="' + id + '" data-key="' + (cfg.key || "") + '">' + cfg.options + "</select>";
    } else if (cfg.type === "textarea") {
      /* v69: rows 로 기본 줄 수를 정할 수 있다 (업무리포트 본문 5줄 등) */
      body = '<textarea class="inp" id="' + id + '" rows="' + (cfg.rows || 2) + '" placeholder="' + h(cfg.ph || "") + '" autocomplete="off" data-key="' + (cfg.key || "") + '">' + h(cfg.value || "") + "</textarea>";
    } else {
      var attrs = 'class="inp' + (cfg.money ? " money" : "") + '" id="' + id + '" type="' + (cfg.type || "text") + '"';
      if (cfg.inputmode) attrs += ' inputmode="' + cfg.inputmode + '"';
      if (cfg.min !== undefined) attrs += ' min="' + h(String(cfg.min)) + '"';
      if (cfg.max !== undefined) attrs += ' max="' + h(String(cfg.max)) + '"';
      if (cfg.step !== undefined) attrs += ' step="' + h(String(cfg.step)) + '"';
      if (cfg.list) attrs += ' list="' + h(cfg.list) + '"';
      if (cfg.value) attrs += ' value="' + h(cfg.value) + '"';
      attrs += ' placeholder="' + h(cfg.ph || "") + '" autocomplete="off" data-key="' + (cfg.key || "") + '"';
      body = '<div class="inp-wrap"><input ' + attrs + " />" + (cfg.unit ? '<span class="unit">' + h(cfg.unit) + "</span>" : "") + "</div>";
    }
    return '<div class="' + cls + '">' + label + body + (cfg.after || "") + (cfg.hint ? '<p class="hint" id="' + (cfg.hintId || "") + '">' + h(cfg.hint) + "</p>" : "") + "</div>";
  }
  function options(list, selected, first) {
    var out = first != null ? '<option value="">' + h(first) + "</option>" : "";
    list.forEach(function (v) {
      out += '<option value="' + h(v) + '"' + (String(v) === String(selected || "") ? " selected" : "") + ">" + h(v) + "</option>";
    });
    return out;
  }
  /* 수정할 때 시트에 있던 선택값이 목록에 없으면 선택지를 하나 추가해서라도 그대로 고른다 */
  function setSelectValue(sel, val) {
    if (!sel || val === undefined || val === null) return;
    var v = String(val);
    var ok = false;
    for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === v) { ok = true; break; }
    if (!ok) {
      var op = document.createElement("option");
      op.value = v; op.textContent = v;
      sel.appendChild(op);
    }
    sel.value = v;
  }
  function chips(list, target) {
    return '<div class="chip-row" style="margin-top:2px">' + list.map(function (v) {
      return '<button type="button" class="chip tap" data-act="chip" data-target="' + target + '" data-val="' + h(v) + '">' + h(v) + "</button>";
    }).join("") + "</div>";
  }
  /* ---------------------------------------------------------- v60: 결제수단 + 메모(비고) 한 칸 · 부품 단가 문자열
     시트의 결제수단 전용 열을 없애고 '비고' 한 칸에 "카드 · 헬멧 증정" 처럼 합쳐 적는다. */
  function payOptions() {
    var list = ["현금", "카드", "계좌이체", "무상"];
    (SUG.pay || []).forEach(function (v) { var t = String(v == null ? "" : v).trim(); if (t && list.indexOf(t) < 0) list.push(t); });
    var d = String(DEF.pay || "").trim();
    if (d && list.indexOf(d) < 0) list.push(d);
    return list;
  }
  function payMemoText(pay, memo) { return K.payMemoJoin(pay, memo, payOptions()); }
  function payMemoSplit(text) { return K.splitPayMemo(text, payOptions()); }
  /* 상세에 보여 줄 결제·비고 글 — 비고에 결제수단이 합쳐져 있으면 그대로,
     아직 결제수단 값만 따로 가진 옛 기기 기록이면 합쳐 보여 준다. */
  function recPayMemoText(r) {
    var note = String(r && r.비고 != null ? r.비고 : "").trim();
    if (payMemoSplit(note).pay) return note;
    var pay = String(r && r.결제수단 != null ? r.결제수단 : "").trim();
    return pay ? payMemoText(pay, note) : note;
  }
  /* v60: 시트('정비 부품'·'견적 / 처리결과')에 적을 '쓰는 부품' 문자열 — 이름만 있는 태그에 지금 단가를 붙인다 */
  function partSheetValue() {
    return K.partsSheetText(K.tagsFrom(tagValue("f_part")), SET.partPrices);
  }
  function brandField(id, label, ph, req, cls) {
    return '<div class="field' + (req ? " req need" : "") + (cls ? " " + cls : "") + '"><label for="' + id + '">' + h(label) +
      (req ? reqMarks() : "") + "</label>" +
      '<div class="inp-wrap"><input class="inp" id="' + id + '" type="text" placeholder="' + h(ph) + '" autocomplete="off" /></div>' +
      chips(["삼천리", "엘파마", "스마트"], id) + "</div>";
  }

  /* ---------------------------------------------------------- 3-2. 여러 개 입력 (태그) */
  var TAGS = { f_item: [], f_part: [] };
  var PARTS_SUM = 0; /* 지금 고른 정비 부품들의 단가 합계 */
  function tagList(id) { if (!TAGS[id]) TAGS[id] = []; return TAGS[id]; }
  /* v88: 처리결과(단가 합산) 태그 칸인지 — 1번 폼 f_part 와 추가 자전거 카드 rx_part_* 모두 같은 규칙 */
  function isPartTagId(id) { return id === "f_part" || String(id || "").indexOf("rx_part_") === 0; }
  /* v55: 쓰는 부품은 같은 부품을 여러 번 고를 수 있다 (앞뒤 브레이크 케이블 2개 등) — 접수 내용은 한 번만 */
  function tagAllowsDup(id) { return isPartTagId(id); }
  function addTags(id, raw) {
    /* "타이어 25,000" 처럼 숫자 사이에 쓴 콤마는 태그 구분자로 보지 않는다 */
    var dup = tagAllowsDup(id);
    String(raw || "").replace(/(\d),(?=\d)/g, "$1\u0000").split(/[,，]/).forEach(function (v) {
      v = v.replace(/\u0000/g, ",").trim();
      if (v && (dup || tagList(id).indexOf(v) < 0)) tagList(id).push(v);
    });
    paintTags(id);
  }
  /* 같은 이름의 칩이 여러 개일 수 있으므로 누른 칩의 자리(idx)로 지운다 */
  function delTag(id, val, idx) {
    var l = tagList(id), i = -1;
    if (idx !== null && idx !== undefined && idx !== "") i = Number(idx);
    if (!(i >= 0 && i < l.length) || (val !== null && val !== undefined && l[i] !== val)) i = l.indexOf(val);
    if (i >= 0) l.splice(i, 1);
    paintTags(id);
  }
  function paintTags(id) {
    var box = el(id + "_tags");
    if (!box) return;
    var hostForm = box.closest ? box.closest("form") : null;
    var l = tagList(id);
    /* v90: 고른 태그가 없으면 태그 칸 자체를 숨긴다(CSS .tag-box:not(.has) display:none) —
       칩이 1개 이상일 때만 칸·칩·×·단가가 보인다. 비어 있음 안내 문구는 그리지 않는다. */
    box.innerHTML = l.length
      ? l.map(function (v, i) {
          var extra = "";
          if (isPartTagId(id)) {
            var pr = K.parsePartTagPrice(v, SET.partPrices);
            if (pr) extra = '<span class="tag-price">' + h(K.comma(pr)) + "</span>";
          }
          return '<span class="tag">' + h(v) + extra +
            '<button type="button" data-act="tagDel" data-target="' + id + '" data-val="' + h(v) + '" data-idx="' + i + '" aria-label="' + h(v) + ' 지우기">×</button></span>';
        }).join("")
      : "";
    box.classList.toggle("has", !!l.length);
    if (hostForm) paintRequired(hostForm);
  }
  function tagValue(id) {
    var l = tagList(id).slice();
    var inp = el(id);
    var typed = inp ? String(inp.value || "").trim() : "";
    /* v55: 쓰는 부품은 칩에 이미 있어도 입력칸에 적은 같은 부품을 한 번 더 쌓는다 (접수 내용은 중복 제거) */
    if (typed && (tagAllowsDup(id) || l.indexOf(typed) < 0)) l.push(typed);
    return l.join(", ");
  }
  function resetTags() {
    TAGS = { f_item: [], f_part: [] };
    PARTS_SUM = 0;
    paintTags("f_item");
    paintTags("f_part");
  }
  /* 부품 단가 설정칸의 미리쓰기 칩 — "튜브 · 15,000" 처럼 이름과 단가를 같이 보여 준다 */
  function partPresetList() {
    var prices = SET.partPrices || {};
    /* v49: 부품 단가 수정에서 바꾼 순서(partOrder)를 그대로 따른다 — 정비접수 '쓰는 부품' 칩도 같은 순서 */
    return K.partOrderNames(prices, SET.partOrder).map(function (name) {
      var pr = K.num(prices[name]);
      return { v: name, label: name + (pr ? " · " + K.comma(pr) : "") };
    });
  }
  function presetChipHtml(target, p) {
    var v = (p && typeof p === "object") ? p.v : p;
    var label = (p && typeof p === "object") ? (p.label || p.v) : p;
    return '<button type="button" class="chip tap" data-act="tagAdd" data-target="' + target + '" data-val="' + h(v) + '">+ ' + h(label) + "</button>";
  }
  function refreshPartPresets() {
    var list = partPresetList();
    var box = el("f_part_presets");
    if (box) box.innerHTML = list.map(function (p) { return presetChipHtml("f_part", p); }).join("");
    /* v88: 추가 자전거 카드의 처리결과 칩도 1번과 같은 최신 프리셋을 공유한다 */
    REPAIR_EXTRA.forEach(function (it) {
      var xb = el("rx_part_" + it.id + "_presets");
      if (xb) xb.innerHTML = list.map(function (p) { return presetChipHtml("rx_part_" + it.id, p); }).join("");
    });
  }
  /* v71: 정비접수 '접수 내용' 미리쓰기 칩 목록 — 기기에 저장한 목록(SET.itemPresets)이 있으면 그 순서,
     없으면 기본 목록(itemChips)을 쓴다 */
  var ITEM_PRESETS_DEFAULT = ["튜브교환", "변속세팅", "블리딩", "기본점검", "출고조립"];
  function itemPresetList() {
    return Array.isArray(SET.itemPresets) ? K.cleanNames(SET.itemPresets) : K.cleanNames(ITEM_PRESETS_DEFAULT);
  }
  function refreshItemPresets() {
    var list = itemPresetList();
    var box = el("f_item_presets");
    if (box) box.innerHTML = list.map(function (p) { return presetChipHtml("f_item", p); }).join("");
    /* v88: 추가 자전거 카드의 접수 내용 칩도 1번과 같은 최신 프리셋을 공유한다 */
    REPAIR_EXTRA.forEach(function (it) {
      var xb = el("rx_item_" + it.id + "_presets");
      if (xb) xb.innerHTML = list.map(function (p) { return presetChipHtml("rx_item_" + it.id, p); }).join("");
    });
  }
  /* 아직 태그로 확정하지 않고 입력칸에 적어 둔 부품까지 합쳐 지금 부품 목록을 만든다.
     입력칸의 글은 콤마로 나눠(addTags 와 같은 규칙) 보고, 쓰는 부품은 같은 이름이 이미 있어도 한 번 더 센다(v55). */
  function liveTagsFor(id) {
    var l = tagList(id).slice();
    var inp = el(id);
    var raw = inp ? String(inp.value || "") : "";
    if (raw) {
      raw.replace(/(\d),(?=\d)/g, "$1\u0000").split(/[,，]/).forEach(function (v) {
        v = v.replace(/\u0000/g, ",").trim();
        if (v) l.push(v);
      });
    }
    return l;
  }
  function livePartTags() { return liveTagsFor("f_part"); }
  function partsTotalNow() {
    return K.partsTotal(SET.partPrices, livePartTags());
  }
  /* 정비 부품이 더해지거나 빠질 때 정비 금액을 그 차이만큼 움직인다 (잔액은 recalc 가 따라온다) */
  function onPartsChanged() {
    var sum = partsTotalNow();
    if (sum !== PARTS_SUM) {
      var form = el("formRepair");
      var cur = form ? numOf("f_price") : 0;
      var next = Math.max(0, cur + (sum - PARTS_SUM));
      PARTS_SUM = sum;
      if (form) {
        setMoney("f_price", next);
        recalc(form);
      }
    }
    paintTags("f_part");
  }
  /* 여러 개 고르는 입력칸 — 고른 것은 태그로 쌓이고 × 로 지운다 (v88: cfg.cls·cfg.attrs — 추가 자전거 카드도 같은 칸을 쓴다) */
  function tagField(cfg) {
    return '<div class="field wide' + (cfg.cls ? " " + cfg.cls : "") + (cfg.req ? " req need" : "") + '"><div class="field-head"><label for="' + cfg.id + '">' + h(cfg.label) +
        (cfg.opt ? ' <span class="opt">' + h(cfg.opt) + "</span>" : "") + (cfg.req ? reqMarks() : "") + "</label>" +
        (cfg.head || "") + "</div>" +
      '<div class="tag-box" id="' + cfg.id + '_tags" data-tags="' + cfg.id + '"></div>' +
      '<div class="inp-wrap tag-input"><input class="inp" id="' + cfg.id + '" type="text" placeholder="' + h(cfg.ph || "") + '" autocomplete="off"' + (cfg.attrs || "") + ' />' +
        '<button class="tag-add" type="button" data-act="tagAdd" data-target="' + cfg.id + '">+ 추가</button></div>' +
      (cfg.presets && cfg.presets.length
        ? '<div class="chip-row" id="' + cfg.id + '_presets">' + cfg.presets.map(function (p) {
            return presetChipHtml(cfg.id, p);
          }).join("") + "</div>"
        : "") +
      (cfg.foot || "") +
      "</div>";
  }

  /* ---------------------------------------------------------- v74. 폼 · 이력 2단 좌우 드래그 크기 조절
     왼쪽 폼 카드와 오른쪽 '기존 고객 검색 · 정비 내역 · 이전 방문 이력' 칼럼 사이의
     얇은 separator 를 pointerdown → pointermove → pointerup 으로 끌어 오른쪽 이력 칸 폭을
     움직이는 그 순간 바로 바꾼다. 조절한 폭은 localStorage(기기)에 저장, 더블클릭이면 기본값. */
  var SPLIT_KEY = "ymbike.ops.splitWidth.v1";
  var SPLIT_NOW = null; /* 지금 기기에 적용된 오른쪽 이력 칸 폭(px) — aria·스모크 테스트용 */
  function splitBodyEl() { return el("entryBody"); }
  function splitSideEl() { return el("entrySide"); }
  function storedSplitSide() {
    try { return K.splitStoredSide(localStorage.getItem(SPLIT_KEY)); } catch (e) { return null; }
  }
  function entrySplitHtml(kind) {
    var label = kind === "sale" ? "판매 등록 폼과 이력 칸" : "정비 접수 폼과 이력 칸";
    return '<div class="entry-split" id="entrySplit" role="separator" aria-orientation="vertical" ' +
      'aria-label="' + label + ' 너비 조절" aria-valuemin="260" aria-valuemax="760" aria-valuenow="340" ' +
      'tabindex="0" title="좌우 드래그로 너비 조절 · 더블클릭 기본값">' +
      '<span class="entry-split-grip" aria-hidden="true"></span></div>';
  }
  function paintSplitAria() {
    var sp = el("entrySplit"), body = splitBodyEl(), side = splitSideEl();
    if (!sp || !body) return;
    var lim = K.splitSideLimits(body.clientWidth || 0);
    var w = side && side.getBoundingClientRect ? Math.round(side.getBoundingClientRect().width || 0) : 0;
    sp.setAttribute("aria-valuemin", String(lim.min));
    sp.setAttribute("aria-valuemax", String(lim.max));
    if (w > 0) sp.setAttribute("aria-valuenow", String(w));
  }
  /* 오른쪽 이력 칸 폭을 clamp 해서 CSS 변수 --split-side 에 즉시 반영한다 */
  function setSplitSide(side) {
    var body = splitBodyEl();
    if (!body) return null;
    var w = K.splitClampSide(side, body.clientWidth || 0);
    if (body.classList) body.classList.add("has-split");
    if (body.style && body.style.setProperty) body.style.setProperty("--split-side", w + "px");
    SPLIT_NOW = w;
    paintSplitAria();
    return w;
  }
  function resetSplitSide() {
    var body = splitBodyEl();
    if (body) {
      if (body.classList) body.classList.remove("has-split");
      if (body.style && body.style.removeProperty) body.style.removeProperty("--split-side");
    }
    try { localStorage.removeItem(SPLIT_KEY); } catch (e) { }
    var side = splitSideEl();
    SPLIT_NOW = side && side.getBoundingClientRect ? Math.round(side.getBoundingClientRect().width || 0) || null : null;
    paintSplitAria();
  }
  function applyStoredSplit() {
    var saved = storedSplitSide();
    if (saved == null) { SPLIT_NOW = null; paintSplitAria(); return; }
    setSplitSide(saved);
  }
  function bindEntrySplit() {
    var body = splitBodyEl(), sp = el("entrySplit"), side = splitSideEl();
    if (!body || !sp || !side) return;
    applyStoredSplit();
    var drag = { on: false, id: null, x0: 0, side0: 0 };
    function sideNow() {
      var r = side.getBoundingClientRect ? side.getBoundingClientRect() : null;
      return r && r.width ? r.width : (SPLIT_NOW || 340);
    }
    sp.addEventListener("pointerdown", function (e) {
      if (e.button != null && e.button !== 0) return;
      if (e.preventDefault) e.preventDefault();
      drag.on = true;
      drag.id = e.pointerId;
      drag.x0 = e.clientX || 0;
      drag.side0 = sideNow();
      try { if (sp.focus) sp.focus({ preventScroll: true }); } catch (err) { }
      try { if (sp.setPointerCapture && e.pointerId != null) sp.setPointerCapture(e.pointerId); } catch (err) { }
      if (sp.classList) sp.classList.add("dragging");
      if (document.body && document.body.classList) document.body.classList.add("is-resizing");
    });
    sp.addEventListener("pointermove", function (e) {
      if (!drag.on) return;
      if (drag.id != null && e.pointerId != null && e.pointerId !== drag.id) return;
      if (e.preventDefault) e.preventDefault();
      /* 마우스를 움직이는 그 순간 바로 --split-side 를 갱신 — 화면이 손에 붙어 따라온다 */
      setSplitSide(drag.side0 - ((e.clientX || 0) - drag.x0));
    });
    function endDrag(e) {
      if (!drag.on) return;
      drag.on = false;
      if (sp.classList) sp.classList.remove("dragging");
      if (document.body && document.body.classList) document.body.classList.remove("is-resizing");
      try {
        if (e && e.pointerId != null && sp.releasePointerCapture && sp.hasPointerCapture && sp.hasPointerCapture(e.pointerId)) sp.releasePointerCapture(e.pointerId);
      } catch (err) { }
      drag.id = null;
      var w = setSplitSide(sideNow());
      if (w != null) { try { localStorage.setItem(SPLIT_KEY, String(w)); } catch (err) { } }
      if (window.getSelection) { try { window.getSelection().removeAllRanges(); } catch (err) { } }
    }
    sp.addEventListener("pointerup", endDrag);
    sp.addEventListener("pointercancel", endDrag);
    sp.addEventListener("lostpointercapture", function (e) { if (drag.on) endDrag(e); });
    sp.addEventListener("dblclick", function (e) {
      if (e.preventDefault) e.preventDefault();
      resetSplitSide();
      toast("기본 너비로 되돌렸습니다");
    });
    /* 키보드: ←/→ 24px 씩, Enter·Home 이면 기본값 */
    sp.addEventListener("keydown", function (e) {
      var k = e.key;
      if (k !== "ArrowLeft" && k !== "ArrowRight" && k !== "Home" && k !== "Enter") return;
      if (e.preventDefault) e.preventDefault();
      if (k === "Home" || k === "Enter") { resetSplitSide(); return; }
      var w = setSplitSide(sideNow() + (k === "ArrowLeft" ? 24 : -24));
      if (w != null) { try { localStorage.setItem(SPLIT_KEY, String(w)); } catch (err) { } }
    });
  }

  /* ============================================================ v125 · PC 2단 분할 화면 좌우 드래그 크기 조절
     v74 정비접수·판매등록 스플리터와 같은 규칙(최소/최대 제한 · localStorage 기기 저장 ·
     더블클릭/Enter 기본 폭 · 모바일 숨김)을 스플리터가 없던 2단 화면에 그대로 붙인다.
     - 발주 기록(ord)  : 왼쪽 폼 폭 — --ord-form-w (기본 360px → 1280px 이상 380px)
     - 재고조정(stock) : 오른쪽 상세 패널 폭 — --stock-side (기본 368px)
     - 수입사·거래처(sup) : 왼쪽 ★ 자전거 수입사 카드 폭 — --sup-left-w (기본 반반)
     핸들은 .pane-split[data-split=…], 컨테이너는 [data-split-root=…]. */
  var PANE_SPLIT = {
    ord: { key: "ymbike.ops.ordersSplitWidth.v1", varName: "--ord-form-w", def: 380, min: 300, max: 640 },
    stock: { key: "ymbike.ops.stockSplitWidth.v1", varName: "--stock-side", def: 368, min: 260, max: 640 },
    sup: { key: "ymbike.ops.supSplitWidth.v1", varName: "--sup-left-w", def: 400, min: 240, max: 900 }
  };
  var PANE_SPLIT_NOW = {};
  function paneSplitRoot(kind) { return document.querySelector('[data-split-root="' + kind + '"]'); }
  function paneSplitHandle(kind) { return document.querySelector('.pane-split[data-split="' + kind + '"]'); }
  function paneSplitPointer(code) {
    if (code) { var s = paneSplitHandle(code); if (s && s.getBoundingClientRect) { try { s.focus({ preventScroll: true }); } catch (e) { } } }
  }
  function paneSplitLimits(kind, cw) {
    var cfg = PANE_SPLIT[kind];
    if (!cfg) return { min: 0, max: 0 };
    cw = Number(cw) || 0;
    if (!(cw > 0)) return { min: cfg.min, max: cfg.max };
    var max = cfg.max, min = cfg.min;
    if (kind === "ord") max = Math.min(cfg.max, cw - 14 - 360); /* 오른쪽 목록은 최소 360px */
    else if (kind === "stock") max = Math.min(cfg.max, cw - 14 - 340); /* 왼쪽 목록은 최소 340px */
    else if (kind === "sup") max = Math.min(cfg.max, cw - 14 - 240); /* 오른쪽 카드도 최소 240px */
    if (max < min) max = min;
    return { min: min, max: max };
  }
  function paneSplitStored(kind) {
    var cfg = PANE_SPLIT[kind];
    if (!cfg) return null;
    try {
      var v = Number(localStorage.getItem(cfg.key));
      return (isFinite(v) && v > 0) ? v : null;
    } catch (e) { return null; }
  }
  /* 지금 화면에 보이는 해당 칸 폭(px) — 기본값(CSS) 포함 실측 */
  function paneSplitNow(kind) {
    var root = paneSplitRoot(kind);
    if (!root) return null;
    var sel = kind === "ord" ? ".ord-form-card" : (kind === "stock" ? ".stock-detail" : ".sup-fav-card");
    var pane = root.querySelector ? root.querySelector(sel) : null;
    if (!pane || !pane.getBoundingClientRect) return PANE_SPLIT_NOW[kind] || null;
    var w = Math.round(pane.getBoundingClientRect().width || 0);
    return w > 0 ? w : (PANE_SPLIT_NOW[kind] || null);
  }
  function paintPaneSplitAria(kind) {
    var sp = paneSplitHandle(kind), root = paneSplitRoot(kind);
    if (!sp || !root) return;
    var lim = paneSplitLimits(kind, root.clientWidth || 0);
    sp.setAttribute("aria-valuemin", String(lim.min));
    sp.setAttribute("aria-valuemax", String(lim.max));
    var w = paneSplitNow(kind);
    if (w != null) sp.setAttribute("aria-valuenow", String(w));
  }
  function setPaneSplit(kind, w) {
    var cfg = PANE_SPLIT[kind], root = paneSplitRoot(kind);
    if (!cfg || !root) return null;
    var cw = root.clientWidth || Math.round((root.getBoundingClientRect && root.getBoundingClientRect().width) || 0);
    var lim = paneSplitLimits(kind, cw);
    var clamped = Math.max(lim.min, Math.min(lim.max, Math.round(Number(w) || 0)));
    if (root.style && root.style.setProperty) root.style.setProperty(cfg.varName, clamped + "px");
    PANE_SPLIT_NOW[kind] = clamped;
    paintPaneSplitAria(kind);
    return clamped;
  }
  function resetPaneSplit(kind) {
    var cfg = PANE_SPLIT[kind], root = paneSplitRoot(kind);
    if (!cfg || !root) return;
    if (root.style && root.style.removeProperty) root.style.removeProperty(cfg.varName);
    try { localStorage.removeItem(cfg.key); } catch (e) { }
    PANE_SPLIT_NOW[kind] = null;
    paintPaneSplitAria(kind);
  }
  function applyPaneSplit(kind) {
    var cfg = PANE_SPLIT[kind], root = paneSplitRoot(kind);
    if (!cfg || !root) return;
    var saved = paneSplitStored(kind);
    if (saved == null) {
      if (root.style && root.style.removeProperty) root.style.removeProperty(cfg.varName);
      PANE_SPLIT_NOW[kind] = null;
      paintPaneSplitAria(kind);
      return;
    }
    setPaneSplit(kind, saved);
  }
  function applyPaneSplits() {
    ["ord", "stock", "sup"].forEach(function (k) { try { applyPaneSplit(k); } catch (e) { } });
  }
  /* 핸들 하나에 위임 — 화면을 다시 그려도(render · supList 갱신) 그대로 동작한다 */
  (function () {
    var drag = null;
    document.addEventListener("pointerdown", function (e) {
      var sp = e.target && e.target.closest ? e.target.closest(".pane-split") : null;
      if (!sp) return;
      if (e.button != null && e.button !== 0) return;
      var kind = sp.getAttribute("data-split") || "";
      var cfg = PANE_SPLIT[kind];
      if (!cfg) return;
      var root = sp.closest("[data-split-root]");
      if (!root) return;
      if (e.preventDefault) e.preventDefault();
      drag = { kind: kind, sp: sp, id: (e.pointerId == null ? null : e.pointerId), x0: Number(e.clientX) || 0, w0: (paneSplitNow(kind) || cfg.def) };
      try { if (sp.focus) sp.focus({ preventScroll: true }); } catch (err) { }
      try { if (sp.setPointerCapture && e.pointerId != null) sp.setPointerCapture(e.pointerId); } catch (err) { }
      if (sp.classList) sp.classList.add("dragging");
      if (document.body && document.body.classList) document.body.classList.add("is-resizing");
    });
    document.addEventListener("pointermove", function (e) {
      if (!drag) return;
      if (drag.id != null && e.pointerId != null && e.pointerId !== drag.id) return;
      if (e.preventDefault) e.preventDefault();
      var dx = (Number(e.clientX) || 0) - drag.x0;
      /* 재고조정은 오른쪽 상세 패널 폭이라 왼쪽으로 끌면 커진다 */
      var dir = drag.kind === "stock" ? -1 : 1;
      setPaneSplit(drag.kind, drag.w0 + dir * dx);
    });
    function end(e) {
      if (!drag) return;
      var d = drag;
      drag = null;
      if (d.sp.classList) d.sp.classList.remove("dragging");
      if (document.body && document.body.classList) document.body.classList.remove("is-resizing");
      try { if (e && e.pointerId != null && d.sp.releasePointerCapture && d.sp.hasPointerCapture && d.sp.hasPointerCapture(e.pointerId)) d.sp.releasePointerCapture(e.pointerId); } catch (err) { }
      var w = setPaneSplit(d.kind, paneSplitNow(d.kind) || d.w0);
      if (w != null) { try { localStorage.setItem(PANE_SPLIT[d.kind].key, String(w)); } catch (err) { } }
    }
    document.addEventListener("pointerup", end);
    document.addEventListener("pointercancel", end);
    document.addEventListener("dblclick", function (e) {
      var sp = e.target && e.target.closest ? e.target.closest(".pane-split") : null;
      if (!sp) return;
      var kind = sp.getAttribute("data-split") || "";
      if (!PANE_SPLIT[kind]) return;
      if (e.preventDefault) e.preventDefault();
      resetPaneSplit(kind);
      toast("기본 너비로 되돌렸습니다");
    });
    document.addEventListener("keydown", function (e) {
      var sp = e.target && e.target.closest ? e.target.closest(".pane-split") : null;
      if (!sp) return;
      var kind = sp.getAttribute("data-split") || "";
      var cfg = PANE_SPLIT[kind];
      if (!cfg) return;
      var k = e.key;
      if (k !== "ArrowLeft" && k !== "ArrowRight" && k !== "Home" && k !== "Enter") return;
      if (e.preventDefault) e.preventDefault();
      if (k === "Home" || k === "Enter") { resetPaneSplit(kind); return; }
      var dir = kind === "stock" ? -1 : 1;
      var step = (k === "ArrowRight" ? 24 : -24) * dir;
      var w = setPaneSplit(kind, (paneSplitNow(kind) || cfg.def) + step);
      if (w != null) { try { localStorage.setItem(cfg.key, String(w)); } catch (err) { } }
    });
  })();

  function viewRepair() {
    var today = K.today();
    var itemChips = itemPresetList();
    var mbR = moneyBtnsFor("repair"); /* v79: 정비접수 금액 버튼·할인율 칩 (기기에서 바꾼 값 반영) */

    var editing = !!(EDIT && EDIT.kind === "repair");
    /* v54: 정비 수정·고객 불러오기로 들어오면 폼은 반드시 펼쳐 둔다 */
    if (editing || PREFILL.cust || PREFILL.phone || PREFILL.model || PREFILL.brand || PREFILL.memo) UI.repair.form = true;
    /* v83: 상단의 수동 접기 버튼 제거 — 접수 폼은 항상 펴져 있고 '정비 내역' 패널을 펼칠 때(자동 접기 ON)만 접힌다.
       상태가 꼬여도 여기서 바로잡는다 */
    if (UI.repair.form === false && !(UI.repair.sheet && repairAutoFold())) UI.repair.form = true;
    var formOpen = UI.repair.form !== false;
    VISIT.open = true;
    /* v78: has-rp-sheet — 하단 '정비 내역' 바를 데스크톱에서 sticky 로 항상 보이게 한다.
       is-sheet-open — 정비 내역을 펼치면 미진행 패널을 쉬고 오른쪽 칼럼 높이를 풀어 내역이 위로 시원하게 나오게 한다 */
    return '<div class="entry-layout has-rp-sheet' + (UI.repair.sheet ? " is-sheet-open" : "") + '" id="rpLayout">' +
      '<div class="entry-bars">' + (editing ? "" : consentQuickCard("repair")) + '</div>' +
      '<div class="entry-body" id="entryBody"><div class="entry-formcol">' +
      '<section class="card form-card rp-form' + (formOpen ? "" : " is-folded") + '" id="rpFormCard">' +
        '<div class="rp-formhead">' +
          '<span class="rp-formhead-t"><strong>정비 접수</strong><small>' + (editing ? "등록된 기록을 고치는 중" : "새 정비 한 건을 적고 저장") + "</small></span>" +
        "</div>" +
        '<div class="rp-formbody"' + (formOpen ? "" : ' aria-hidden="true" inert') + '><div class="rp-forminner">' +
      '<form id="formRepair" class="rp-entry" autocomplete="off">' +
        '<div class="form-grid">' +
          field({ id: "f_date", key: "date", label: "접수일", type: "date", value: today }) +
          field({ id: "f_due", key: "due", label: "완료예정일", type: "date", value: today }) +
          field({ id: "f_cust", key: "cust", label: "고객명", ph: "이름 또는 번호", inputmode: "text", req: true }) +
          field({ id: "f_phone", key: "phone", label: "전화번호", type: "tel", inputmode: "tel", ph: "010-0000-0000", req: true }) +
          brandField("f_brand", "수입사 · 브랜드", "삼천리", true) +
          field({ id: "f_model", key: "model", label: "모델명", ph: "라빈 27.5", req: true }) +
          /* v90: 접수 내용(왼쪽) | 처리결과(오른쪽) 2열 나란히 (좁은 화면에선 1열 세로 스택) */
          '<div class="tag-pair" id="repairTagPair">' +
          tagField({ id: "f_item", label: "접수 내용", opt: "여러 개 가능", ph: "뒷 펑크", presets: itemChips, req: true,
            head: '<button type="button" class="tag-price-btn" data-act="itemPresets" aria-label="접수 내용 목록 수정">⚙️ 목록 수정</button>' }) +
          tagField({ id: "f_part", label: "처리결과", opt: "여러 개 · 이름 25000도 금액 합산", ph: "내부튜브 27.5 · 타이어 25000", presets: partPresetList(), req: true,
            head: '<button type="button" class="tag-price-btn" data-act="partPrices" aria-label="부품 단가 수정">⚙️ 단가 수정</button>' }) +
          "</div>" +
        "</div>" +

        /* v87: 한 고객이 여러 대를 맡길 때 — 판매등록과 같은 자리의 추가 자전거 칸 (수정 모드는 단일 행이라 버튼 숨김) */
        (editing ? "" : '<div class="sale-extra-tools repair-extra-tools">' +
          '<button type="button" class="btn sm sale-add-btn" data-act="addRepairItem" aria-label="자전거 추가">+ 자전거 추가</button>' +
          '<span class="sale-extra-count" id="repairExtraCount"></span>' +
        "</div>" +
        '<div class="sale-extra-list repair-extra-list" id="repairExtraList"></div>') +

        /* v79: 판매 등록과 같은 3열 구조 — 정비 금액 | 할인 | 선금, 각 입력칸 아래에 그 칸의 버튼 */
        /* v91: ⚙ 버튼 수정은 금액 상자 맨 위 전용 툴바 줄에 둔다 — 절대 위치로 띄우지 않아 어떤 입력칸·테두리와도 겹치지 않는다 */
        '<div class="money-block">' +
          '<div class="money-toolbar">' +
            '<button type="button" class="tag-price-btn money-edit-btn" data-act="moneyBtns" data-kind="repair" aria-label="정비접수 버튼 금액 수정">⚙ 버튼 수정</button>' +
          "</div>" +
          '<div class="money-grid money-grid-repair">' +
            '<div class="money-col money-col-price" data-col="price">' +
              field({ id: "f_price", key: "price", label: "정비 금액", money: true, inputmode: "numeric", ph: "0", unit: "원" }) +
              moneyQuickGroupHtml(mbR.step, "f_price", "repairPriceStep", "quick-step", "정비 금액 조정", "정비 금액", true) +
              moneyQuickGroupHtml(mbR.quick, "f_price", "repairPriceQuick", "quick-paid", "정비 금액 빠른 금액", "정비 금액", false) +
            "</div>" +
            '<div class="money-col money-col-disc" data-col="disc">' +
              field({ id: "f_disc", key: "disc", label: "할인", money: true, inputmode: "numeric", ph: "0", unit: "원" }) +
              /* v94: 할인 칸 아래 % 칩 대신 정비 금액·선금 윗줄과 같은 원 단위 버튼(+1천·+5천·+1만·+5만·초기화) */
              moneyQuickGroupHtml(mbR.step, "f_disc", "repairDiscStep", "quick-step", "할인 조정", "할인", true) +
            "</div>" +
            '<div class="money-col money-col-paid" data-col="paid">' +
              field({ id: "f_paid", key: "deposit", label: "선금", money: true, inputmode: "numeric", ph: "0", unit: "원" }) +
              moneyQuickGroupHtml(mbR.step, "f_paid", "repairPaidStep", "quick-step", "선금 조정", "선금", true) +
              moneyQuickGroupHtml(mbR.quick, "f_paid", "repairPaidQuick", "quick-paid", "선금 빠른 금액", "선금", false) +
            "</div>" +
          "</div>" +
          '<div class="calc">' +
            '<span class="calc-i"><span class="c-label">결제예정총액</span><span class="c-value big" id="calcTotal">0원</span>' +
              '<button type="button" class="calc-fill" data-act="fillPaid" data-target="f_paid" aria-label="결제예정총액을 선금에 모두 반영" title="결제예정총액 전액을 선금에 넣습니다">선금 반영 →</button></span>' +
            '<span class="calc-i"><span class="c-label">선금</span><span class="c-value ok" id="calcPaid">0원</span></span>' +
            '<span class="calc-i"><span class="c-label" id="calcRestLabel">잔액</span><span class="c-value ok" id="calcRest">0원</span></span>' +
          "</div>" +
          '<p class="calc-note" id="repairTotalNote" hidden></p>' +
        "</div>" +

        '<div class="form-grid form-grid-bottom">' +
          field({ id: "f_status", key: "status", label: "상태", type: "select", req: true, options: options(REPAIR_STATUS, "", "선택") }) +
          field({ id: "f_pay", key: "pay", label: "결제수단", type: "select", req: true, options: options(SUG.pay || ["현금", "카드", "계좌이체"], "", "선택") }) +
          field({ id: "f_memo", key: "memo", label: "메모", opt: "선택", type: "textarea", ph: "특이사항 · 증정 · 연락 메모", cls: "span2" }) +
        "</div>" +
        '<div class="form-foot">' +
          quickCheckStrip("repair") +
          '<div class="form-actions">' +
            '<button class="btn lime" type="submit">접수 저장</button>' +
            '<button class="btn ghost" type="button" data-act="resetRepair">비우기</button>' +
          "</div>" +
        "</div>" +
      "</form>" +
        "</div></div>" +
      "</section>" +
      "</div>" +
      entrySplitHtml("repair") +
      '<div class="entry-side" id="entrySide">' + entryLinks("repair") + visitPanelHtml("repair") + pendingPanelHtml("repair", !!UI.repair.sheet) + "</div>" +
      "</div>" +
      repairSheetHtml() +
      "</div>";
  }

  /* ---------------------------------------------------------- v54. 정비 내역 하단 펼치기 패널
     #/repair 화면에서 접수 폼 아래로 '정비 내역'을 펼쳐 바로 검색·조회·상세·수정한다.
     자동 접기 ON 이면 패널을 펼 때 접수 폼이 접히고, 패널을 다시 접으면 폼이 펼쳐진다.
     ON/OFF 는 이 기기(localStorage)에 기억하며 기본값은 ON. */
  var RP_FOLD_MS = 320;
  function repairAutoFold() { return SET.repairAutoFold !== false; }
  function repairFormFolded() { return UI.repair.form === false; }
  function repairFoldReduce() {
    try { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); } catch (e) { return false; }
  }
  /* 높이를 재어 0 → 실제 높이로 부드럽게 펴고, 끝나면 auto 로 풀어 자동완성 목록이 잘리지 않게 한다 */
  function foldOpenBox(box) {
    if (!box) return;
    clearTimeout(box.__foldT);
    box.removeAttribute("aria-hidden");
    try { box.inert = false; } catch (e) { }
    box.style.transition = "none";
    box.style.overflow = "hidden";
    box.style.maxHeight = "none";
    var hgt = box.scrollHeight;
    box.style.maxHeight = "0px";
    void box.offsetHeight; /* 다시 흐르게 해 0 에서 시작 */
    box.style.transition = "max-height " + RP_FOLD_MS + "ms cubic-bezier(.3,.7,.2,1)";
    box.style.maxHeight = hgt + "px";
    box.__foldT = setTimeout(function () {
      box.style.maxHeight = "none";
      box.style.overflow = "visible";
      box.style.transition = "";
    }, RP_FOLD_MS + 40);
  }
  function foldCloseBox(box) {
    if (!box) return;
    clearTimeout(box.__foldT);
    var hgt = box.scrollHeight;
    box.style.transition = "none";
    box.style.overflow = "hidden";
    box.style.maxHeight = (hgt || 0) + "px";
    void box.offsetHeight;
    box.style.transition = "max-height " + RP_FOLD_MS + "ms cubic-bezier(.3,.7,.2,1)";
    box.style.maxHeight = "0px";
    box.__foldT = setTimeout(function () {
      box.style.maxHeight = "0px";
      box.style.transition = "";
      /* 접힌 뒤에는 화면 낭독기·Tab 순서에서도 뺀다 */
      box.setAttribute("aria-hidden", "true");
      try { box.inert = true; } catch (e) { }
    }, RP_FOLD_MS + 40);
  }
  function scrollBoxIntoView(box, gap) {
    if (!box) return;
    var y = window.scrollY + box.getBoundingClientRect().top - (gap || 54);
    if (y < 0) y = 0;
    try { window.scrollTo({ top: y, behavior: "smooth" }); } catch (e) { window.scrollTo(0, y); }
  }

  /* 접수 폼 아래 '📋 정비 내역 N건 · 펼치기 ▾' 바 + 펼쳐지는 목록 */
  function repairSheetHtml() {
    var open = !!UI.repair.sheet;
    var auto = repairAutoFold();
    var sorts = [["new", "최신순"], ["old", "오래된순"], ["amount", "금액 높은순"], ["name", "이름순"]].map(function (s) {
      return '<button type="button" class="sort-btn' + (UI.repair.sort === s[0] ? " on" : "") + '" data-act="sort" data-scope="repair" data-v="' + s[0] + '">' + s[1] + "</button>";
    }).join("");
    return '<section class="card rp-sheet' + (open ? " open" : "") + '" id="rpSheet">' +
      '<div class="rp-sheetbar">' +
        '<button type="button" class="rp-sheet-toggle" id="rpSheetToggle" data-act="repairSheet" aria-expanded="' + (open ? "true" : "false") + '" aria-controls="rpSheetBody" title="정비 내역을 ' + (open ? "접습니다" : "펼칩니다") + '">' +
          '<span class="rp-sheet-ic" aria-hidden="true">📋</span>' +
          '<span class="rp-sheet-t">정비 내역</span>' +
          '<b class="rp-sheet-n num" data-cnt="repair">' + K.comma(repairs().length) + '</b><span class="rp-sheet-unit">건</span>' +
          '<span class="rp-sheet-state" id="rpSheetState">' + (open ? "접기 ▴" : "펼치기 ▾") + "</span>" +
        "</button>" +
        '<button type="button" class="rp-auto' + (auto ? " on" : "") + '" id="rpAutoBtn" data-act="repairAuto" aria-pressed="' + (auto ? "true" : "false") + '" title="정비 내역을 펼치면 접수 폼을 자동으로 접습니다">' +
          '<span class="rp-auto-l">자동 접기</span><b>' + (auto ? "ON" : "OFF") + "</b>" +
        "</button>" +
      "</div>" +
      '<div class="rp-sheetbody" id="rpSheetBody"' + (open ? "" : ' aria-hidden="true" inert') + '><div class="rp-sheetinner">' +
        '<div class="rp-tools">' +
          rangePills("repair", pendRepairCount()) +
          '<div class="tools">' +
            '<div class="row1">' +
              '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
                '<input id="rpQ" type="search" placeholder="고객 · 모델 · 내용 검색" autocomplete="off" value="' + h(UI.repair.q) + '" /></div>' +
              '<select class="select-mini" id="rpStatus">' + options(REPAIR_STATUS, UI.repair.status, "상태 전체") + "</select>" +
            "</div>" +
            '<div class="row1">' +
              '<select class="select-mini" id="rpBrand">' + options((SUG.brands || []).slice(0, 30), UI.repair.brand, "브랜드 전체") + "</select>" +
            "</div>" +
            '<div class="sorts" id="rpSort">' + sorts + "</div>" +
          "</div>" +
        "</div>" +
        '<div class="rp-sheetcount" id="rpSheetCount"></div>' +
        '<div id="rpList" class="rows"></div>' +
      "</div></div>" +
    "</section>";
  }

  /* 접수 폼·하단 패널의 펼침 상태를 화면에 반영한다 (animate=true 면 부드럽게) */
  function applyRepairFold(animate) {
    var card = el("rpFormCard"), sheet = el("rpSheet");
    if (card) {
      var folded = UI.repair.form === false;
      card.classList.toggle("is-folded", folded);
      var fbody = $(".rp-formbody", card);
      if (fbody) {
        if (animate && !repairFoldReduce()) { if (folded) foldCloseBox(fbody); else foldOpenBox(fbody); }
        else {
          fbody.style.transition = "none"; fbody.style.maxHeight = folded ? "0px" : "none"; fbody.style.overflow = folded ? "hidden" : "visible";
          if (folded) { fbody.setAttribute("aria-hidden", "true"); try { fbody.inert = true; } catch (e) { } }
          else { fbody.removeAttribute("aria-hidden"); try { fbody.inert = false; } catch (e) { } }
        }
      }
    }
    if (sheet) {
      var open = !!UI.repair.sheet;
      sheet.classList.toggle("open", open);
      /* v78: 정비 내역을 펼치면 미진행 패널을 쉬고(접으면 다시 보임) 오른쪽 칼럼 높이를 풀어 내역이 위로 나오게 */
      var pp = el("pendingPanel");
      if (pp) pp.hidden = open;
      var lay = el("rpLayout");
      if (lay) lay.classList.toggle("is-sheet-open", open);
      var tg = el("rpSheetToggle");
      if (tg) tg.setAttribute("aria-expanded", open ? "true" : "false");
      var st = el("rpSheetState");
      if (st) st.textContent = open ? "접기 ▴" : "펼치기 ▾";
      var sbody = el("rpSheetBody");
      if (sbody) {
        if (animate && !repairFoldReduce()) { if (open) foldOpenBox(sbody); else foldCloseBox(sbody); }
        else {
          sbody.style.transition = "none"; sbody.style.maxHeight = open ? "none" : "0px"; sbody.style.overflow = open ? "visible" : "hidden";
          if (open) { sbody.removeAttribute("aria-hidden"); try { sbody.inert = false; } catch (e) { } }
          else { sbody.setAttribute("aria-hidden", "true"); try { sbody.inert = true; } catch (e) { } }
        }
      }
    }
  }

  /* 내역 화면 제목 줄 오른쪽 — 새 접수·등록 화면으로 바로 가는 버튼 */
  function newEntryBtn(kind, label) {
    return '<a class="btn-add" href="#/' + kind + '" data-nav="' + kind + '">' +
      '<span class="plus" aria-hidden="true">+</span>' + h(label) + "</a>";
  }

  /* 정비 내역 — 접수 화면과 분리한 전체 기록 */
  function viewRepairList() {
    return '<div class="view-head">' +
        '<div class="list-view-row">' +
          '<a class="back-link" href="#/repair" data-nav="repair">← 정비 접수</a>' +
          newEntryBtn("repair", "신규 정비접수") +
        "</div></div>" +
      '<section class="card list-card">' +
        '<div class="list-head"><div class="sec-head" style="margin:0"><h2>기록 <span class="muted" id="repairCount"></span></h2></div>' +
          rangePills("repair", pendRepairCount()) +
          '<div class="tools">' +
            '<div class="row1">' +
              '<div class="search-wrap has-clear"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
                '<input id="repairQ" type="search" placeholder="고객 · 모델 · 내용 검색" autocomplete="off" value="' + h(UI.repair.q) + '" />' +
                searchClearHtml("repairQ", UI.repair.q) + "</div>" +
              '<select class="select-mini" id="repairStatus">' + options(REPAIR_STATUS, UI.repair.status, "상태 전체") + "</select>" +
            "</div>" +
            '<div class="row1">' +
              '<select class="select-mini" id="repairBrand">' + options((SUG.brands || []).slice(0, 30), UI.repair.brand, "브랜드 전체") + "</select>" +
            "</div>" +
            '<div class="sorts" id="repairSort">' + sortBtnsHtml("repair", UI.repair.sort, [["new", "최신순"], ["old", "오래된순"], ["amount", "금액 높은순"], ["name", "이름순"]]) + "</div>" +
          "</div>" +
        "</div>" +
        '<div id="repairList" class="rows"></div>' +
      "</section>" +
      '<div class="page-foot"><a class="btn lime block" href="#/repair" data-nav="repair">+ 신규 정비접수</a></div>';
  }

  function repairRow(r) {
    var st = repStatus(r);
    var rest = repairRest(r);
    return '<button class="row" type="button" data-act="openRepair" data-key="' + h(r.__key) + '">' +
      '<div style="min-width:0">' +
        '<div class="r-top"><span class="r-name">' + h(r.고객명 || "고객 미기재") + "</span>" + badge(st) + (rest > 0 ? '<span class="badge due r-unpaid">미수금 ' + K.man(rest) + "</span>" : "") + "</div>" +
        '<div class="r-meta">' + h([r.수입사, r.모델명].filter(Boolean).join(" ")) + (r.모델명 || r.수입사 ? " · " : "") + h(r.접수내용 || "") + "</div>" +
      "</div>" +
      '<div class="r-right">' +
        '<span class="r-amount num' + (repairAmount(r) ? "" : " zero") + '">' + (repairAmount(r) ? K.won(repairAmount(r)) : "무상") + "</span>" +
        '<span class="r-date">' + h(K.shortDate(r.접수일)) + " " + h(K.weekday(r.접수일)) + "</span>" +
      "</div></button>";
  }

  /* 검색어·상태·브랜드·기간·정렬을 적용한 정비 내역 — 내역 화면과 하단 패널이 함께 쓴다 (v54) */
  function repairFiltered() {
    var list = K.search(repairs(), UI.repair.q, ["고객명", "전화번호", "모델명", "수입사", "접수내용", "정비부품", "견적", "비고"]);
    if (UI.repair.status) list = list.filter(function (r) { return repStatus(r) === UI.repair.status; });
    if (UI.repair.brand) list = list.filter(function (r) { return r.수입사 === UI.repair.brand; });
    /* v126: '미수금' 칩은 기간 필터 대신 미수금 > 0 인 정비 기록만 남긴다 */
    if (UI.repair.range === "unpaid") list = list.filter(repairIsUnpaid);
    else list = filterRange(list, "접수일", UI.repair.range, function (r) { return repStatus(r) !== "출고완료"; });
    return K.sortList(list, UI.repair.sort, { date: "접수일", money: "결제예정총액", name: "고객명" });
  }
  function repairRowsHtml(list, shown, moreAct) {
    if (!shown.length) return '<div class="empty"><b>조건에 맞는 기록이 없습니다</b>검색어를 지우거나 새로 접수해 보세요.</div>';
    return shown.map(repairRow).join("") + (list.length > shown.length
      ? '<div class="more-row"><button type="button" data-act="' + moreAct + '" data-scope="repair">' + K.comma(list.length - shown.length) + "건 더 보기</button></div>"
      : "");
  }

  function refreshRepairList() {
    var box = el("repairList");
    if (!box) return;
    var list = repairFiltered();
    box.innerHTML = repairRowsHtml(list, list.slice(0, UI.repair.page * 30), "more");
    var cnt = el("repairCount");
    if (cnt) cnt.textContent = K.comma(list.length) + "건";
  }

  /* 하단 '정비 내역' 패널 — 같은 목록·검색·상세를 그 자리에서 (페이지는 따로 센다) */
  function refreshRepairPanel() {
    refreshPendingPanel(); /* v76: 미진행 패널도 함께 새로 그린다 */
    var box = el("rpList");
    if (!box) return;
    var list = repairFiltered();
    var shown = list.slice(0, (UI.repair.panelPage || 1) * 30);
    box.innerHTML = repairRowsHtml(list, shown, "rpMore");
    setCnt("repair", repairs().length);
    var cnt = el("rpSheetCount");
    if (cnt) {
      var narrowed = !!(UI.repair.q || UI.repair.status || UI.repair.brand || (UI.repair.range && UI.repair.range !== "all"));
      cnt.innerHTML = (narrowed ? "검색 결과 <b>" + K.comma(list.length) + "건</b>" : "전체 <b>" + K.comma(list.length) + "건</b>") +
        "<span> · 최근 " + K.comma(shown.length) + "건 표시</span>";
    }
  }

  function bindRepairPanel() {
    var q = el("rpQ");
    if (!q) return;
    var qTimer;
    q.addEventListener("input", function () {
      clearTimeout(qTimer);
      qTimer = setTimeout(function () { UI.repair.q = q.value; UI.repair.panelPage = 1; refreshRepairPanel(); }, 110);
    });
    el("rpStatus").addEventListener("change", function (e) { UI.repair.status = e.target.value; UI.repair.panelPage = 1; refreshRepairPanel(); });
    el("rpBrand").addEventListener("change", function (e) { UI.repair.brand = e.target.value; UI.repair.panelPage = 1; refreshRepairPanel(); });
    if (UI.repair.sheet) refreshRepairPanel(); /* 펼쳐 둔 상태로 다시 그려졌으면 목록을 바로 채운다 */
  }

  /* Enter 키가 다른 입력칸(특히 정비 금액)으로 포커스를 옮기거나 폼을 제출하지 않게 한다.
     접수 내용·쓰는 부품 칸에서는 Enter 로 태그만 추가하고 그 칸에 그대로 머문다. */
  function bindEnterKeyGuard(form, tagIds) {
    if (!form) return;
    var tags = tagIds || [];
    function plainInput(t) {
      if (!t || t.tagName !== "INPUT") return false;
      var type = String(t.getAttribute("type") || "text").toLowerCase();
      return ["checkbox", "radio", "button", "submit", "reset", "file", "range", "color"].indexOf(type) < 0;
    }
    function keepFocus(t) {
      if (!t || !document.body.contains(t)) return;
      if (document.activeElement !== t) {
        try { t.focus({ preventScroll: true }); } catch (err) { t.focus(); }
      }
    }
    function isTagInput(id) { return tags.indexOf(id) >= 0 || /^rx_(item|part)_/.test(String(id || "")); }
    function addTagFrom(t) {
      if (!t.value) return;
      /* v92: 판매 용품 판매 입력칸 — 정규 자동 콤마·free 0원으로 바꿔 태그로 쌓는다 */
      if (t.id === "s_goods") { addGoodsTags(t.value); t.value = ""; return; }
      addTags(t.id, t.value);
      t.value = "";
      if (t.id === "f_part") onPartsChanged();
      else if (/^rx_part_/.test(t.id)) { repairExtraSyncField(t); onRepairExtraPartsChanged(t.id.slice(8)); }
      else if (/^rx_item_/.test(t.id)) repairExtraSyncField(t);
    }
    form.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" && e.keyCode !== 13) return;
      var t = e.target;
      if (!plainInput(t)) return;
      e.preventDefault();
      if (isTagInput(t.id) && !e.isComposing && e.keyCode !== 229) addTagFrom(t);
      setTimeout(function () { keepFocus(t); }, 0);
    });
    form.addEventListener("keyup", function (e) {
      if (e.key !== "Enter" && e.keyCode !== 13) return;
      var t = e.target;
      if (!plainInput(t)) return;
      if (isTagInput(t.id) && !e.isComposing) addTagFrom(t);
      setTimeout(function () { keepFocus(t); }, 0);
    });
  }

  /* ============================================================ v87 · 정비 다건 등록
     한 고객이 두 대·세 대를 맡기면 1번 정비 폼(기존 그대로) 아래 '+ 자전거 추가'로
     2번·3번… 추가 정비 카드(.repair-extra-card)를 붙인다. 추가 카드 입력값은 REPAIR_EXTRA(메모리)에
     두고 입력마다 바로 동기화하며, 결제예정총액 = 1번 (정비 금액 − 할인) + 추가 카드들의 합.
     시트('정비진행관리')에는 자전거별 1행씩 기존 열 구조 그대로 저장한다. */
  var REPAIR_EXTRA = [];
  var REPAIR_EXTRA_SEQ = 0;
  function repairExtraById(id) {
    for (var i = 0; i < REPAIR_EXTRA.length; i++) if (REPAIR_EXTRA[i].id === id) return REPAIR_EXTRA[i];
    return null;
  }
  function repairExtraNewItem() {
    REPAIR_EXTRA_SEQ += 1;
    return { id: "rx" + REPAIR_EXTRA_SEQ, brand: "", model: "", item: "", part: "", price: "", disc: "", partsSum: 0 };
  }
  /* v88: 추가 카드의 접수 내용·처리결과 태그 값 (1번 폼의 tagField 와 같은 규칙)
     - 접수 내용: 고른 태그 + 아직 Enter 하지 않은 입력칸 글
     - 처리결과: 고른 태그 + 입력칸 글을 "이름 25000" 시트 문자열로 (K.partsSheetText)
     - 단가 합계: 1번 폼 partsTotalNow 와 같은 K.partsTotal 규칙 */
  function extraItemValue(it) { return tagValue("rx_item_" + (it && it.id)).trim(); }
  function extraPartSheetValue(it) {
    return K.partsSheetText(K.tagsFrom(tagValue("rx_part_" + (it && it.id))), SET.partPrices);
  }
  function extraPartsTotal(it) { return K.partsTotal(SET.partPrices, liveTagsFor("rx_part_" + (it && it.id))); }
  function repairExtraIsEmpty(it) {
    if (!it) return true;
    return !String(it.brand || "").trim() && !String(it.model || "").trim() &&
      !extraItemValue(it) && !String(tagValue("rx_part_" + it.id) || "").trim() &&
      !K.digits(it.price) && !K.digits(it.disc);
  }
  function repairExtraCardHtml(it, idx) {
    var n = idx + 2, id = h(it.id);
    var pv = K.digits(it.price) ? K.comma(K.num(it.price)) : "";
    var dv = K.digits(it.disc) ? K.comma(K.num(it.disc)) : "";
    var xa = ' data-rx-id="' + id + '"';
    return '<div class="repair-extra-card sale-extra-card" id="repairExtraCard_' + id + '" data-rx-card="' + id + '">' +
      '<div class="sale-extra-head">' +
        '<span class="sale-extra-badge">' + n + "번 자전거</span>" +
        '<span class="sale-extra-sub">소계 <b class="num" id="rx_sub_' + id + '">0원</b></span>' +
        '<button type="button" class="sale-extra-del" data-act="delRepairItem" data-id="' + id + '" aria-label="' + n + '번 자전거 삭제">삭제</button>' +
      "</div>" +
      '<div class="repair-extra-grid">' +
        '<div class="field rx-brand"><label for="rx_brand_' + id + '">수입사 · 브랜드</label>' +
          '<div class="inp-wrap"><input class="inp" id="rx_brand_' + id + '" type="text" placeholder="삼천리" autocomplete="off"' + xa + ' data-rx-k="brand" value="' + h(it.brand || "") + '" /></div>' +
          chips(["삼천리", "엘파마", "스마트"], "rx_brand_" + it.id) + "</div>" +
        '<div class="field rx-model"><label for="rx_model_' + id + '">모델명</label>' +
          '<div class="inp-wrap"><input class="inp" id="rx_model_' + id + '" type="text" placeholder="라방 27.5" autocomplete="off"' + xa + ' data-rx-k="model" value="' + h(it.model || "") + '" /></div></div>' +
        /* v88: 접수 내용·처리결과도 1번 폼과 똑같은 태그 칸 — 선택 태그(×)·입력칸 + 추가·Enter·프리셋 칩.
           v90: 1번 폼과 같이 접수 내용(왼쪽) | 처리결과(오른쪽) 2열 나란히 */
        '<div class="tag-pair rx-tag-pair">' +
        tagField({ id: "rx_item_" + it.id, cls: "rx-item", label: "접수 내용", opt: "여러 개 가능", ph: "뒷 펑크", presets: itemPresetList(),
          attrs: xa + ' data-rx-k="item" value="' + h(it.item || "") + '"' }) +
        tagField({ id: "rx_part_" + it.id, cls: "rx-part", label: "처리결과", opt: "여러 개 · 이름 25000도 금액 합산", ph: "내부튜브 27.5 · 타이어 25000", presets: partPresetList(),
          attrs: xa + ' data-rx-k="part" value="' + h(it.part || "") + '"' }) +
        "</div>" +
        '<div class="field rx-price"><label for="rx_price_' + id + '">정비 금액</label>' +
          '<div class="inp-wrap"><input class="inp money" id="rx_price_' + id + '" type="text" inputmode="numeric" placeholder="0" autocomplete="off"' + xa + ' data-rx-k="price" value="' + pv + '" /><span class="unit">원</span></div></div>' +
        '<div class="field rx-disc"><label for="rx_disc_' + id + '">할인</label>' +
          '<div class="inp-wrap"><input class="inp money" id="rx_disc_' + id + '" type="text" inputmode="numeric" placeholder="0" autocomplete="off"' + xa + ' data-rx-k="disc" value="' + dv + '" /><span class="unit">원</span></div></div>' +
      "</div></div>";
  }
  function bindRepairExtraInputs() {
    REPAIR_EXTRA.forEach(function (it) {
      var bIn = el("rx_brand_" + it.id), mIn = el("rx_model_" + it.id),
        iIn = el("rx_item_" + it.id), pIn = el("rx_part_" + it.id);
      if (bIn) suggest(bIn, brandList);
      if (mIn) suggest(mIn, modelList);
      if (iIn) suggest(iIn, itemList, { onPick: function (pick, label) {
        addTags("rx_item_" + it.id, label); iIn.value = ""; repairExtraSyncField(iIn);
      } });
      if (pIn) suggest(pIn, partList, { onPick: function (pick, label) {
        addTags("rx_part_" + it.id, label); pIn.value = ""; repairExtraSyncField(pIn); onRepairExtraPartsChanged(it.id);
      } });
      paintTags("rx_item_" + it.id);
      paintTags("rx_part_" + it.id);
    });
  }
  function paintRepairExtra() {
    var box = el("repairExtraList");
    if (box) box.innerHTML = REPAIR_EXTRA.map(repairExtraCardHtml).join("");
    var cnt = el("repairExtraCount");
    if (cnt) cnt.textContent = REPAIR_EXTRA.length ? "총 " + (REPAIR_EXTRA.length + 1) + "대 입력 중" : "";
    bindRepairExtraInputs();
    paintRepairExtraCalc(repairFormPlan());
  }
  /* v88: 내부 상태(it.price·it.disc)와 입력칸 표시값이 어긋나면 상태를 기준으로 맞춘다.
     입력 중인 금액은 input 핸들러가 먼저 상태로 옮기므로 여기서 지워지지 않는다. */
  function syncRepairExtraDom() {
    REPAIR_EXTRA.forEach(function (it) {
      var pEl = el("rx_price_" + it.id);
      if (pEl && K.digits(pEl.value) !== K.digits(it.price)) pEl.value = K.digits(it.price) ? K.comma(K.num(it.price)) : "";
      var dEl = el("rx_disc_" + it.id);
      if (dEl && K.digits(dEl.value) !== K.digits(it.disc)) dEl.value = K.digits(it.disc) ? K.comma(K.num(it.disc)) : "";
    });
  }
  function paintRepairExtraCalc(plan) {
    var lines = (plan && plan.lines) || [];
    syncRepairExtraDom();
    REPAIR_EXTRA.forEach(function (it, i) {
      var sub = el("rx_sub_" + it.id);
      if (sub) sub.textContent = K.won(lines[i + 1] ? lines[i + 1].total : 0);
    });
    var note = el("repairTotalNote");
    if (!note) return;
    if (REPAIR_EXTRA.length) {
      note.textContent = K.repairBatchNote(repairFormItems());
      note.hidden = false;
    } else {
      note.textContent = "";
      note.hidden = true;
    }
  }
  /* v88: 추가 카드의 처리결과 태그·수기 금액(“타이어 25000”)이 바뀔 때 그 카드의 정비 금액만 차이만큼 움직인다.
     1번 폼 onPartsChanged 와 같은 원리 — 사용자가 직접 고친 금액은 그 차이만큼만 반영된다. */
  function onRepairExtraPartsChanged(id) {
    var it = repairExtraById(id);
    if (!it) return;
    var sum = extraPartsTotal(it);
    var prev = K.num(it.partsSum);
    if (sum !== prev) {
      var cur = K.num(it.price);
      var next = Math.max(0, cur + (sum - prev));
      it.partsSum = sum;
      it.price = next ? String(next) : "";
      var pEl = el("rx_price_" + id);
      if (pEl) pEl.value = next ? K.comma(next) : "";
      var form = el("formRepair");
      if (form) recalc(form);
    }
    paintTags("rx_part_" + id);
  }
  function repairExtraSyncField(t) {
    if (!t || !t.getAttribute) return false;
    var id = t.getAttribute("data-rx-id"), k = t.getAttribute("data-rx-k");
    if (!id || !k) return false;
    var it = repairExtraById(id);
    if (!it) return false;
    if (k === "price" || k === "disc") it[k] = K.digits(t.value);
    else if (k === "brand" || k === "model" || k === "item" || k === "part") it[k] = String(t.value == null ? "" : t.value);
    else return false;
    return true;
  }
  function repairExtraDropTags(id) {
    try { delete TAGS["rx_item_" + id]; delete TAGS["rx_part_" + id]; } catch (e) { }
  }
  function repairExtraAdd() {
    if (EDIT && EDIT.kind === "repair") return;
    var it = repairExtraNewItem();
    REPAIR_EXTRA.push(it);
    paintRepairExtra();
    var form = el("formRepair");
    if (form) recalc(form);
    var mi = el("rx_model_" + it.id);
    if (mi && mi.focus) { try { mi.focus(); } catch (e) { } }
    toast((REPAIR_EXTRA.length + 1) + "번 자전거 칸을 추가했습니다");
  }
  function repairExtraRemove(id) {
    var it = repairExtraById(id);
    if (!it) return;
    var n = REPAIR_EXTRA.indexOf(it) + 2;
    REPAIR_EXTRA = REPAIR_EXTRA.filter(function (x) { return x.id !== id; });
    repairExtraDropTags(id);
    paintRepairExtra();
    var form = el("formRepair");
    if (form) recalc(form);
    toast(n + "번 자전거를 뺐습니다");
  }
  function repairExtraAskDelete(id) {
    var it = repairExtraById(id);
    if (!it) return;
    var n = REPAIR_EXTRA.indexOf(it) + 2;
    /* v75 원칙 — 빈 칸이면 바로 빼고, 값이 들어 있으면 한 번 더 묻는다 */
    if (repairExtraIsEmpty(it)) { repairExtraRemove(id); return; }
    confirmAction({
      title: n + "번 자전거 빼기",
      summary: [String(it.brand || "").trim(), String(it.model || "").trim()].filter(Boolean).join(" ") || (n + "번 자전거 입력칸"),
      message: "입력 중인 " + n + "번 자전거 칸을 비웁니다.",
      note: "아직 저장하지 않은 입력이며 구글 시트는 바뀌지 않습니다.",
      okText: "빼기"
    }).then(function (ok) { if (ok) repairExtraRemove(id); });
  }
  /* 1번 정비(기본 폼) + 추가 카드들 — 저장·합계 계산에 쓰는 목록 */
  function repairFormItems() {
    var items = [{
      key: "main", num: 1,
      brand: (el("f_brand") || {}).value || "",
      model: (el("f_model") || {}).value || "",
      item: tagValue("f_item"),
      part: partSheetValue(),
      price: numOf("f_price"),
      disc: numOf("f_disc")
    }];
    REPAIR_EXTRA.forEach(function (it) {
      items.push({
        key: it.id, id: it.id, num: REPAIR_EXTRA.indexOf(it) + 2,
        brand: String(it.brand || "").trim(),
        model: String(it.model || "").trim(),
        item: extraItemValue(it),
        part: extraPartSheetValue(it),
        price: K.num(it.price),
        disc: K.num(it.disc)
      });
    });
    return items;
  }
  function repairFormPlan() {
    var items = repairFormItems().map(function (it) { return { 정비금액: it.price, 할인: it.disc }; });
    return K.repairBatchPlan(items, numOf("f_paid"));
  }
  function repairFormTotals() {
    var p = repairFormPlan();
    return { total: p.total, paid: p.paid, rest: p.rest, change: p.change };
  }

  function bindRepairForm() {
    var form = el("formRepair");
    if (!form) return;
    REPAIR_EXTRA = []; /* v87: 새 화면은 1번 자전거 한 대로 시작 (수정 모드에도 추가 행 없음) */
    paintRepairExtra();
    var cust = el("f_cust"), phone = el("f_phone"), brand = el("f_brand"), model = el("f_model"),
      item = el("f_item"), part = el("f_part");
    suggest(cust, customerList, {
      onPick: function (it) { if (it && it.phone) phone.value = it.phone; }
    });
    suggest(brand, brandList);
    suggest(model, modelList);
    suggest(item, itemList, { onPick: function (it, label) { addTags("f_item", label); item.value = ""; } });
    suggest(part, partList, { onPick: function (it, label) { addTags("f_part", label); part.value = ""; onPartsChanged(); } });
    bindEnterKeyGuard(form, ["f_item", "f_part"]);
    /* 쓰는 부품을 치는 동안에도 정비 금액·잔액이 바로 따라오게 (Enter·+ 추가 전이라도) */
    if (part) part.addEventListener("input", onPartsChanged);
    if (!(EDIT && EDIT.kind === "repair")) resetTags(); /* 새 접수 화면은 태그·부품 합계를 깨끗이 */
    paintTags("f_item");
    paintTags("f_part");
    phone.addEventListener("input", function () { phone.value = K.phone(phone.value); });
    if (!(EDIT && EDIT.kind === "repair")) {
      paintConsentChips("repair");
      var cc = sheetConn();
      if (!consentFull && !consentBusy && cc.url && cc.token && !(BASE.consent || []).length) ensureConsent();
    }

    /* 수정 모드 — 등록된 정비 기록을 폼에 그대로 채워 넣는다 */
    if (EDIT && EDIT.kind === "repair") {
      UI.repair.form = true; /* 수정할 때는 폼이 펼쳐져 있어야 한다 (v54) */
      var cur = findRecord("repair", EDIT.key);
      if (cur) {
        el("f_date").value = cur.접수일 || "";
        el("f_due").value = cur.완료예정일 || "";
        cust.value = cur.고객명 || "";
        phone.value = cur.전화번호 || "";
        brand.value = cur.수입사 || "";
        model.value = cur.모델명 || "";
        TAGS.f_item = K.tagsFrom(cur.접수내용);
        TAGS.f_part = K.tagsFrom(cur.견적 || cur.정비부품); /* v59/v60: 견적/처리결과 우선, 옛 정비 부품 칸에만 있던 기록도 fallback */
        paintTags("f_item"); paintTags("f_part");
        var disc0 = K.num(cur.할인);
        var total0 = repairAmount(cur);
        setMoney("f_price", total0 + disc0);
        setMoney("f_disc", disc0);
        setMoney("f_paid", K.num(cur.선금));
        PARTS_SUM = partsTotalNow(); /* 수정 시작 시 현재 합계를 기준점으로 */
        setSelectValue(el("f_status"), repStatus(cur));
        var noteRaw = String(cur.비고 || cur.메모 || "").trim();
        var pm = payMemoSplit(noteRaw);
        setSelectValue(el("f_pay"), pm.pay || cur.결제수단 || DEF.pay || "현금");
        el("f_memo").value = pm.pay ? pm.memo : noteRaw;
        recalc(form);
        paintRequired(form);
        setPageTitle("정비 수정");
        var rs = $('button[type="submit"]', form); if (rs) rs.textContent = "수정 저장";
        var rc = $('[data-act="resetRepair"]', form); if (rc) { rc.setAttribute("data-act", "cancelEdit"); rc.textContent = "취소"; }
      }
    }

    /* 동의서·고객에서 넘어온 정보 채우기 (정비 수정 모드가 아닐 때만) */
    if (!(EDIT && EDIT.kind === "repair") && (PREFILL.cust || PREFILL.phone || PREFILL.memo || PREFILL.brand || PREFILL.model)) {
      UI.repair.form = true; /* 불러온 값이 보이게 폼을 펼쳐 둔다 (v54) */
      if (PREFILL.cust) cust.value = PREFILL.cust;
      if (PREFILL.phone) phone.value = K.phone(PREFILL.phone);
      if (PREFILL.memo) el("f_memo").value = PREFILL.memo;
      if (PREFILL.brand) brand.value = PREFILL.brand;
      if (PREFILL.model) model.value = PREFILL.model;
      PREFILL.cust = ""; PREFILL.phone = ""; PREFILL.memo = ""; PREFILL.brand = ""; PREFILL.model = "";
      recalc(form);
    }

    bindVisitPanel("repair");
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      saveRepair(form, { cust: cust, phone: phone, brand: brand, model: model, item: item, part: part });
    });
    form.addEventListener("reset", function () {
      setTimeout(function () {
        REPAIR_EXTRA = []; /* v87: 비우기·저장 뒤 추가 카드도 모두 제거 */
        paintRepairExtra();
        recalc(form);
        UI.lastMoney = null;
        resetTags();
        $$(".chip.on", form).forEach(function (c) { c.classList.remove("on"); });
        paintRequired(form);
        refreshVisitPanel("repair");
      }, 0);
    });
    bindRepairPanel(); /* v54: 하단 정비 내역 패널 */
  }

  function bindRepairList() {
    var q = el("repairQ");
    if (!q) return;
    /* v120: render 로 다시 그린 화면에서도 입력칸·필터가 검색 상태(UI.repair.*)와 100% 같도록 맞춘다 */
    q.value = UI.repair.q || "";
    paintSearchClear("repairQClear", UI.repair.q);
    setSelectValue(el("repairStatus"), UI.repair.status || "");
    setSelectValue(el("repairBrand"), UI.repair.brand || "");
    var qTimer;
    q.addEventListener("input", function () {
      paintSearchClear("repairQClear", q.value);
      clearTimeout(qTimer);
      qTimer = setTimeout(function () { UI.repair.q = q.value; UI.repair.page = 1; refreshRepairList(); }, 110);
    });
    el("repairStatus").addEventListener("change", function (e) { UI.repair.status = e.target.value; UI.repair.page = 1; refreshRepairList(); });
    el("repairBrand").addEventListener("change", function (e) { UI.repair.brand = e.target.value; UI.repair.page = 1; refreshRepairList(); });
    refreshRepairList();
  }

  function saveRepair(form, f) {
    var content = tagValue("f_item");
    if (!content) {
      toast("접수 내용을 하나 이상 골라 주세요", true);
      f.item.focus();
      return;
    }
    var t = K.repairTotals({ 공임: numOf("f_price"), 할인: numOf("f_disc"), 선금: numOf("f_paid") });
    if (EDIT && EDIT.kind === "repair") { saveRepairEdit(form, f, content, t); return; }
    /* v87: 추가 자전거 카드 검사 — 값이 있는 행만 저장 대상. 빠진 필수값은 몇 번 자전거인지 알려 주고 막는다 */
    var extras = [];
    for (var ei = 0; ei < REPAIR_EXTRA.length; ei++) {
      var xit = REPAIR_EXTRA[ei];
      if (repairExtraIsEmpty(xit)) continue;
      var xnum = ei + 2;
      if (!String(xit.model || "").trim()) {
        toast(xnum + "번 자전거 모델명을 넣어 주세요", true);
        var xm = el("rx_model_" + xit.id); if (xm && xm.focus) { try { xm.focus(); } catch (e) { } }
        return;
      }
      if (!extraItemValue(xit)) {
        toast(xnum + "번 자전거 접수 내용을 넣어 주세요", true);
        var xi = el("rx_item_" + xit.id); if (xi && xi.focus) { try { xi.focus(); } catch (e) { } }
        return;
      }
      if (!K.digits(xit.price)) {
        toast(xnum + "번 자전거 정비 금액을 넣어 주세요", true);
        var xp = el("rx_price_" + xit.id); if (xp && xp.focus) { try { xp.focus(); } catch (e) { } }
        return;
      }
      extras.push({ it: xit, n: xnum });
    }
    var now = Date.now();
    var partText = partSheetValue(); /* v60: 이름만 있는 부품에도 단가를 붙여 "브레이크 케이블 8000" 으로 */
    var statusVal = el("f_status").value || DEF.repairStatus || "접수중"; /* v72: 미선택("")이면 기본 상태로 저장 */
    var pay = el("f_pay").value;
    var memo = el("f_memo").value.trim();
    var rec = {
      id: uid("r"),
      _ts: now,
      접수일: el("f_date").value || K.today(),
      완료예정일: el("f_due").value || K.today(),
      고객명: f.cust.value.trim(),
      전화번호: f.phone.value.trim(),
      수입사: f.brand.value.trim(),
      모델명: f.model.value.trim(),
      접수내용: content,
      정비부품: "", /* v60: 시트 '정비 부품' 열에는 쓰지 않는다 — 처리결과는 '견적 / 처리결과' 한 칸에만 */
      견적: partText, /* v59/v60: 처리결과 내용(단가 포함)을 시트 '견적 / 처리결과' 열에 기록 */
      정비금액: t.total,
      할인: t.discount,
      결제예정총액: t.total,
      선금: t.paid,
      잔액: t.rest,
      상태: statusVal,
      결제수단: pay,
      비고: payMemoText(pay, el("f_memo").value.trim()), /* v60: 결제수단 + 메모를 비고 한 칸에 */
      작업진행사항: K.statusToSheet("repair", statusVal),
      synced: false
    };
    rec.__key = rec.id;
    /* v87: 1번 자전거(기본 폼) + 추가 카드 — 대수별 1행씩, 공통 정보는 모든 행에 동일하게 */
    var items = [{
      key: "main", num: 1, brand: f.brand.value.trim(), model: f.model.value.trim(), item: content, part: partText,
      price: numOf("f_price"), disc: numOf("f_disc")
    }];
    extras.forEach(function (x) {
      items.push({
        key: x.it.id, id: x.it.id, num: x.n,
        brand: String(x.it.brand || "").trim(), model: String(x.it.model || "").trim(),
        item: extraItemValue(x.it), part: extraPartSheetValue(x.it),
        price: K.num(x.it.price), disc: K.num(x.it.disc)
      });
    });
    var n = items.length;
    var plan = K.repairBatchPlan(items.map(function (it) { return { 정비금액: it.price, 할인: it.disc }; }), numOf("f_paid"));
    var recs = [rec];
    for (var ri = 1; ri < n; ri++) {
      var it = items[ri], ln = plan.lines[ri];
      var xr = {};
      for (var k in rec) if (Object.prototype.hasOwnProperty.call(rec, k)) xr[k] = rec[k];
      xr.id = uid("r"); xr.__key = xr.id; xr._ts = now - ri;
      xr.수입사 = it.brand; xr.모델명 = it.model; xr.접수내용 = it.item;
      xr.정비금액 = ln.total; xr.할인 = ln.discount;
      xr.결제예정총액 = ln.total; xr.선금 = ln.paid; xr.잔액 = ln.rest;
      xr.견적 = it.part;
      xr.synced = false;
      recs.push(xr);
    }
    /* v87: 다건이면 선금을 1번부터 순차 배분하고 각 행 비고 끝에 [묶음 i/N] */
    if (n > 1) {
      for (var ni = 0; ni < n; ni++) {
        var rr = recs[ni], ln2 = plan.lines[ni];
        rr.정비금액 = ln2.total; rr.할인 = ln2.discount;
        rr.결제예정총액 = ln2.total; rr.선금 = ln2.paid; rr.잔액 = ln2.rest;
        rr.비고 = payMemoText(pay, K.saleGroupMemo(memo, ni, n));
      }
    }
    for (var ui = recs.length - 1; ui >= 0; ui--) S.repairs.unshift(recs[ui]);
    saveData();
    form.reset();
    resetTags();
    REPAIR_EXTRA = [];
    paintRepairExtra();
    recalc(form);
    UI.lastMoney = null;
    setCnt("repair", repairs().length);
    updateSync();
    UI.repair.q = ""; UI.repair.status = ""; UI.repair.brand = ""; UI.repair.page = 1;
    go("repair-list"); /* 저장하면 바로 정비 내역으로 — 뒤로가기를 누를 필요 없이 */
    if (n > 1) autoPushPending(n + "건 정비 접수 저장 완료 · " + K.won(plan.total) + (plan.rest ? " (잔액 " + K.won(plan.rest) + ")" : ""));
    else autoPushPending("접수 저장 · " + K.won(rec.결제예정총액) + (rec.선금 ? " (잔액 " + K.won(rec.잔액) + ")" : ""));
  }

  function saveRepairEdit(form, f, content, t) {
    var rec = findRecord("repair", EDIT.key);
    if (!rec) { EDIT = null; toast("수정할 기록을 찾지 못했습니다", true); go("repair-list"); return; }
    var status = el("f_status").value || DEF.repairStatus || "접수중"; /* v72: 미선택("")이면 기본 상태로 저장 */
    var pay = el("f_pay").value;
    var partText = partSheetValue(); /* v60: 이름만 있는 부품에도 단가를 붙여 시트에 보낸다 */
    var fields = {
      접수일: el("f_date").value || rec.접수일 || K.today(),
      완료예정일: el("f_due").value || rec.완료예정일 || K.today(),
      고객명: f.cust.value.trim(),
      전화번호: f.phone.value.trim(),
      수입사: f.brand.value.trim(),
      모델명: f.model.value.trim(),
      접수내용: content,
      정비부품: "", /* v60: 시트 '정비 부품' 열에는 쓰지 않는다 (옛 값은 비운다) */
      견적: partText, /* v59/v60: 처리결과 내용(단가 포함)을 시트 '견적 / 처리결과' 열에 기록 */
      정비금액: t.total,
      할인: t.discount,
      결제예정총액: t.total,
      선금: t.paid,
      잔액: t.rest,
      상태: status,
      결제수단: pay,
      비고: payMemoText(pay, el("f_memo").value.trim()), /* v60: 결제수단 + 메모를 비고 한 칸에 */
      작업진행사항: K.statusToSheet("repair", status)
    };
    /* 시트에 보낼 열 — 시트에 없는 할인 등은 서버가 무시한다. 결제수단은 비고에 합쳐 보낸다 (v60) */
    var sheetData = {
      작업진행사항: K.statusToSheet("repair", status), 수입사: fields.수입사, 모델명: fields.모델명, 접수내용: fields.접수내용,
      접수일: fields.접수일, 완료예정일: fields.완료예정일, 정비부품: fields.정비부품, 견적: fields.견적,
      고객명: fields.고객명, 전화번호: fields.전화번호, 결제예정총액: fields.결제예정총액,
      선금: fields.선금, 비고: fields.비고, 할인: fields.할인,
      상태: status, 정비금액: fields.정비금액
    };
    var local = isLocalRecord("repair", rec);
    var expect = EDIT.orig ? K.expectFields("repair", EDIT.orig) : K.expectFields("repair", rec);
    updateRecord(rec, fields);
    var queued = false;
    if (K.rowOf(rec) !== null) {
      /* 방금 추가해 아직 시트에 안 올라간 기록(synced:false)은 add 때 고친 값이 그대로 간다 */
      if (!local || rec.synced) queued = queueEdit("repair", rec, sheetData, expect);
    } else if (!local) {
      saveLocalPatch("repair", rec, fields); /* 시트 연결 전 내장 데이터 수정 */
    }
    saveData();
    var msg = "정비 수정 · " + (fields.고객명 || fields.모델명 || content) + " · " + K.won(t.total);
    finishEdit("repair", form, msg, queued);
  }

  /* ---------------------------------------------------------- 8. 화면: 판매 */
  /* 판매 할인율 — 0·5·10·15·20% 칩. 누르면 판매가 × % 로 할인 금액을 계산해 넣고,
     판매가를 고치면 다시 맞춘다. 할인 칸에 직접 적으면 그 금액이 우선이라 % 는 해제된다. */
  var SALE_PCTS = [0, 5, 10, 15, 20];
  function salePctOn() { return UI.salePct !== null && UI.salePct !== undefined; }
  function salePctChips() {
    /* v77: 할인 칸 바로 아래 — 칸 제목이 이미 '할인' 이라 라벨 없이 % 칩만 두고, 계산 힌트는 그 아래 줄에 보여 준다
       v79: 칩 목록은 판매등록 버튼 수정(SET.moneyBtns.sale.pct)에서 바꿀 수 있다(기본값 SALE_PCTS) */
    return '<div class="pct-wrap" id="salePctWrap">' +
      '<div class="pct-row" id="salePctRow">' +
      pctBtnListHtml(moneyBtnsFor("sale").pct, "salePct", "sale") +
      '</div>' +
      '<span class="pct-hint" id="salePctHint"></span></div>';
  }
  function applySaleDiscPct() {
    if (!salePctOn()) return;
    setMoney("s_disc", Math.round(numOf("s_price") * UI.salePct / 100));
  }
  /* v119: 2번 이상 자전거 카드도 카드별 % 칩(it.pct)을 따로 갖는다 — 판매가가 바뀌면 그 카드의 할인 금액을 다시 맞춘다.
     할인 칸에 직접 적으면 그 금액이 우선이라 그 카드의 % 는 해제된다. */
  function applySaleExtraDiscPct() {
    SALE_EXTRA.forEach(function (it) {
      if (it.pct === null || it.pct === undefined) return;
      var n = Math.round(K.num(it.price) * it.pct / 100);
      it.disc = n > 0 ? K.digits(n) : "";
      var dIn = el("sx_disc_" + it.id);
      if (dIn) dIn.value = n > 0 ? K.comma(n) : "";
    });
  }
  function saleExtraPctBtnsHtml(it) {
    return moneyBtnsFor("sale").pct.map(function (p) {
      var on = it.pct !== null && it.pct !== undefined && it.pct === p;
      return '<button type="button" class="pill pct' + (on ? " on" : "") +
        '" data-act="saleExtraPct" data-id="' + h(it.id) + '" data-v="' + p + '">' + p + "%</button>";
    }).join("");
  }
  function paintSaleExtraPct(it) {
    if (!it) return;
    var on = it.pct !== null && it.pct !== undefined;
    var row = el("sx_pct_row_" + it.id);
    if (row) {
      $$(".pill.pct", row).forEach(function (b) {
        b.classList.toggle("on", on && String(it.pct) === b.getAttribute("data-v"));
      });
    }
    var hint = el("sx_pct_hint_" + it.id);
    if (!hint) return;
    hint.classList.toggle("on", on);
    hint.textContent = on ? it.pct + "% = " + K.won(Math.round(K.num(it.price) * it.pct / 100)) + " 할인" : "";
  }
  function paintSalePct() {
    var row = el("salePctRow"), on = salePctOn();
    if (!row) return;
    $$(".pill.pct", row).forEach(function (b) {
      b.classList.toggle("on", on && String(UI.salePct) === b.getAttribute("data-v"));
    });
    var hint = el("salePctHint");
    if (!hint) return;
    hint.classList.toggle("on", on);
    hint.textContent = on
      ? UI.salePct + "% = " + K.won(Math.round(numOf("s_price") * UI.salePct / 100)) + " 할인"
      : "";
  }

  /* ============================================================ v84 · 판매 다건 등록
     한 고객이 두 대·세 대를 사는 경우를 위해 1번 자전거(기존 기본 칸) 아래에
     '+ 자전거 추가' 로 추가 자전거 칸(2번, 3번…)을 붙인다. 한 화면에서 합산해 저장하면
     시트('자전거판매 현황표')에는 자전거별 1행씩 기존 열 구조 그대로 저장된다.
     - 추가 행 입력값은 SALE_EXTRA(메모리)에 두고 입력마다 바로 동기화한다.
     - 결제총액 = 1번 자전거(판매가×수량−할인) + 추가 행들의 합.
     - 입금액은 저장할 때 1번 자전거부터 순차 배분한다(K.saleBatchPlan).
     - 수정 모드(EDIT.kind === "sale")는 단일 행 수정이라 추가 버튼을 숨긴다. */
  var SALE_EXTRA = [];
  var SALE_EXTRA_SEQ = 0;
  var SALE_EXTRA_BRANDS = ["삼천리", "엘파마", "스마트"];
  /* v85: 출고 층 선택 — 4층박스는 박스만 있어 자동 선택하지 않는다. 손으로 골랐을 때만 차감 */
  var NO_DEDUCT = "차감 안 함";
  var DEDUCT_LOCS = LOCS.concat([NO_DEDUCT]);
  var AUTO_DEDUCT_LOCS = ["1층", "복층", "2층조립"];
  var SALE_MAIN_SIZE = { modelKey: "", rowKey: "", manualLoc: false };

  /* ============================================================ v92 · 판매 등록 '용품 판매' 카드
     '+ 자전거 추가' 아래 · 금액 상자 위에 자주 쓰는 용품 칩(페달·라이트·후미등…)과
     입력칸(Enter / + 추가)을 둔다. 정비 접수 '처리결과' 와 같은 규칙 — 고른 용품은 태그 칩으로 쌓이고,
     금액은 core.js K.goodsParse 로 천 단위 콤마를 붙이고 'free/FREE' 는 0원으로 본다.
     유상 용품 합계는 1번 자전거 결제총액·입금 배분·#saleSumLine 에 자동 반영된다. */
  var SALE_GOODS = []; /* 지금 고른 용품 표시 문자열 (예: "헬멧 100,000" · "물병 FREE") */
  var SALE_GOODS_MODEL = "(용품판매)"; /* v128: 용품 단독 판매 시 시트 모델명 칸에 적는 표시 */
  function saleGoodsList() { return SALE_GOODS; }
  function saleGoodsTotalNow() { return K.goodsTotal(SALE_GOODS, SET.goodsPrices); }
  /* v128: 용품이 하나라도 있으면(무료 포함) 자전거 필수 해제 — 모델·금액까지 비면 용품 단독 판매 */
  function saleHasGoodsNow() { return SALE_GOODS.length > 0 || saleGoodsTotalNow() > 0; }
  function saleGoodsOnlyNow() {
    var model = String((el("s_model") || {}).value || "").trim();
    return saleHasGoodsNow() && !model && !numOf("s_price");
  }
  function goodsPresetList() {
    var prices = SET.goodsPrices || {};
    return K.partOrderNames(prices, SET.goodsOrder).map(function (name) {
      var pr = K.num(prices[name]);
      return { v: name, label: name + (pr ? " · " + K.comma(pr) : "") };
    });
  }
  function paintGoodsPresets() {
    var box = el("s_goods_presets");
    if (box) box.innerHTML = goodsPresetList().map(function (p) { return presetChipHtml("s_goods", p); }).join("");
  }
  /* 고른 용품 태그 칸 — 0개면 통째로 숨기고(.tag-box:not(.has) display:none), 1개부터 칩 + × + 무료 표시 */
  function paintGoodsTags() {
    var box = el("s_goods_tags");
    if (!box) return;
    box.innerHTML = SALE_GOODS.length
      ? SALE_GOODS.map(function (v, i) {
          var g = K.goodsParse(v, SET.goodsPrices);
          return '<span class="tag goods-tag' + (g.free ? " is-free" : "") + '">' + h(g.text) +
            (g.free ? '<span class="tag-free-mark">무료</span>' : '') +
            '<button type="button" data-act="tagDel" data-target="s_goods" data-val="' + h(v) + '" data-idx="' + i + '" aria-label="' + h(g.text) + ' 지우기">×</button></span>';
        }).join("")
      : "";
    box.classList.toggle("has", !!SALE_GOODS.length);
  }
  /* 입력칸·칩에서 온 글을 용품 태그로 추가한다 — "헬멧 100000" → "헬멧 100,000", "물병 free" → "물병 FREE" */
  function addGoodsTags(raw) {
    var added = 0;
    String(raw == null ? "" : raw).replace(/(\d),(?=\d)/g, "$1\u0000").split(/[,，]/).forEach(function (v) {
      v = v.replace(/\u0000/g, ",").trim();
      if (!v) return;
      var g = K.goodsParse(v, SET.goodsPrices);
      if (g.text) { SALE_GOODS.push(g.text); added++; }
    });
    paintGoodsTags();
    var form = el("formSale");
    if (form) recalc(form);
    return added;
  }
  function delGoodsTag(val, idx) {
    var i = -1;
    if (idx !== null && idx !== undefined && idx !== "") i = Number(idx);
    if (!(i >= 0 && i < SALE_GOODS.length) || (val !== null && val !== undefined && SALE_GOODS[i] !== val)) i = SALE_GOODS.indexOf(val);
    if (i >= 0) SALE_GOODS.splice(i, 1);
    paintGoodsTags();
    var form = el("formSale");
    if (form) recalc(form);
  }
  /* 용품 단가 수정 모달 — 부품 단가 수정(openPartPrices)과 같은 줄 구조(⋮⋮ 손잡이 · 이름 · 단가 · ×) */
  function openGoodsPrices() {
    var prices = SET.goodsPrices || {};
    var names = K.partOrderNames(prices, SET.goodsOrder);
    var rows = names.map(function (n) { return partPriceRowHtml(n, prices[n]); }).join("");
    rows += partPriceRowHtml("", "");
    openSheet(
      '<h2 class="sheet-title">용품 단가 수정</h2>' +
      '<p class="sheet-sub">단가 0이면 칩을 눌렀을 때 입력칸에 이름만 들어갑니다 · ⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 판매등록 <b>용품 판매</b> 칩도 그 순서를 따릅니다 · 이 기기에만 저장</p>' +
      '<div class="pp-scroll" id="gpList" data-sortable="gp">' + rows + '</div>' +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="saveGoodsPrices">단가 저장</button>' +
        '<button class="btn ghost" type="button" data-act="gpReset">기본값으로 되돌리기</button>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      '</div>',
      null
    );
  }
  function repaintGoodsAfterPriceChange(oldPrices) {
    /* 단가가 바뀌면 저장된 용품 태그 중 옛 기본 단가와 같은 금액도 새 단가로 바꾼다(직접 적은 금액은 유지) */
    SALE_GOODS = K.repricePartTags(SALE_GOODS, oldPrices || {}, SET.goodsPrices).map(function (t) { return K.goodsParse(t, SET.goodsPrices).text; });
    paintGoodsPresets();
    paintGoodsTags();
    var form = el("formSale");
    if (form) recalc(form);
  }
  function saveGoodsPrices() {
    var box = el("gpList");
    if (!box) return;
    var order = [], next = {};
    $$(".pp-row", box).forEach(function (row) {
      var nEl = $(".pp-name", row), pEl = $(".pp-price", row);
      var name = nEl ? nEl.value.trim() : "";
      if (!name) return;
      if (order.indexOf(name) < 0) order.push(name);
      next[name] = pEl ? K.num(pEl.value) : 0;
    });
    var oldPrices = SET.goodsPrices || {};
    var apply = function () {
      SET.goodsOrder = order;
      SET.goodsPrices = K.orderPartPrices(next, order);
      saveSettings();
      closeSheet();
      repaintGoodsAfterPriceChange(oldPrices);
      toast("용품 단가·순서를 저장했습니다");
    };
    var oldNames = K.partOrderNames(oldPrices, SET.goodsOrder);
    var removed = oldNames.filter(function (n) { return order.indexOf(n) < 0; });
    if (removed.length) {
      var rmTxt = removed.slice(0, 3).join(", ") + (removed.length > 3 ? " 외 " + (removed.length - 3) + "개" : "");
      confirmAction({
        title: "용품 단가 항목 삭제",
        summary: rmTxt,
        message: "목록에서 뺀 용품을 저장하면 용품 칩 목록에서 사라집니다.",
        note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
        okText: "삭제하고 저장"
      }).then(function (ok) { if (ok) apply(); });
      return;
    }
    apply();
  }
  function resetGoodsPrices() {
    confirmAction({
      title: "용품 단가 되돌리기",
      summary: "수정한 용품 단가와 순서",
      message: "용품 단가와 순서를 기본값으로 되돌립니다.",
      note: "이 기기에만 저장되며 판매등록 용품 판매 칩도 기본값으로 바뀝니다.",
      okText: "되돌리기"
    }).then(function (ok) {
      if (!ok) return;
      var defGP = CFG.goodsPrices || {};
      var oldPrices = SET.goodsPrices || {};
      var order = K.partOrderNames(defGP, []);
      SET.goodsOrder = order;
      SET.goodsPrices = K.orderPartPrices(defGP, order);
      saveSettings();
      openGoodsPrices();
      repaintGoodsAfterPriceChange(oldPrices);
      toast("용품 단가·순서를 기본값으로 되돌렸습니다");
    });
  }

  function saleLocActive(loc) { return !!loc && loc !== NO_DEDUCT; }
  function saleSizeVariantsFor(model, brand) { return K.saleSizeVariants(BASE.inventory, S.stock, model || "", brand || ""); }
  function saleSizeMatchFor(model, brand, size) { return K.saleSizeMatch(BASE.inventory, S.stock, model || "", brand || "", size || ""); }
  /* 자동 출고 층 — 1층 → 복층 → 2층조립 중 수량 > 0 인 첫 곳. 없으면 '차감 안 함' (4층박스는 자동 선택 안 함)
     사이즈를 직접 적었는데 재고 목록의 사이즈와 맞지 않으면 null(층을 건드리지 않음) */
  function saleAutoLocFor(model, brand, size) {
    model = String(model || "").trim();
    if (!model || !invMap()[model]) return NO_DEDUCT;
    var byLoc = null;
    var sz = String(size == null ? "" : size).trim();
    var v = sz ? saleSizeMatchFor(model, brand, sz) : null;
    if (v) byLoc = v.byLoc;
    else if (sz) return null;
    else {
      var rows = K.saleModelRows(BASE.inventory, model, brand);
      if (rows.length) {
        byLoc = {};
        rows.forEach(function (r) {
          var s = K.stockOf(r, S.stock[r.__key]);
          LOCS.forEach(function (l) { byLoc[l] = (byLoc[l] || 0) + s[l]; });
        });
      }
    }
    if (!byLoc) return NO_DEDUCT;
    for (var i = 0; i < AUTO_DEDUCT_LOCS.length; i++) if (byLoc[AUTO_DEDUCT_LOCS[i]] > 0) return AUTO_DEDUCT_LOCS[i];
    return NO_DEDUCT;
  }
  function saleDefaultVariant(vs) {
    if (!vs || !vs.length) return null;
    for (var i = 0; i < vs.length; i++) if (vs[i].total > 0) return vs[i];
    return vs[0];
  }
  function saleSizeChipHtml(v, active, scope, id) {
    var priceTxt = v.price ? K.comma(v.price) + "원" : "가격 미입력";
    var stockTxt = v.total ? v.total + "대" : "품절";
    return '<button type="button" class="size-chip' + (active ? " on" : "") + '" data-act="pickSaleSize" data-scope="' + h(scope) + '"' +
      (id ? ' data-id="' + h(id) + '"' : '') + ' data-size="' + h(v.size) + '" aria-pressed="' + (active ? "true" : "false") +
      '" title="' + h(v.size + " · " + priceTxt + " · " + stockTxt) + '"><b>' + h(v.size) + '</b><span>' + h(priceTxt) + '</span><em>' + h(stockTxt) + "</em></button>";
  }
  function paintSaleSizeChips(scope, id, model, brand, size) {
    var box = el(scope === "main" ? "s_size_chips" : ("sx_size_chips_" + id));
    if (!box) return;
    var vs = saleSizeVariantsFor(model, brand);
    if (vs.length < 2) {
      if (box.__sizeChipSig === "none") return;
      box.__sizeChipSig = "none";
      box.hidden = true; box.innerHTML = "";
      return;
    }
    var cur = saleSizeMatchFor(model, brand, size);
    /* 같은 내용이면 DOM을 갈아끼우지 않는다 — 모델 칸 blur(change) 때 칩이 다시 그려져
       누르던 칩이 사라지며 클릭이 무산되는 것을 막는다 */
    var sig = vs.map(function (v) { return v.key + ":" + v.price + ":" + v.total + (cur && cur.key === v.key ? "*" : ""); }).join("|");
    if (box.__sizeChipSig === sig) return;
    box.__sizeChipSig = sig;
    box.hidden = false;
    box.innerHTML = '<span class="size-chips-head">사이즈 선택 (' + vs.length + '종)</span>' + vs.map(function (v) {
      return saleSizeChipHtml(v, !!(cur && cur.key === v.key), scope, id);
    }).join("");
  }
  function saleSizeSuggestList(model, brand, q) {
    var vs = saleSizeVariantsFor(model, brand);
    var qq = K.saleSizeNorm(q);
    return vs.filter(function (v) { return !qq || v.key.indexOf(qq) >= 0; }).map(function (v) {
      return { label: v.size, sub: (v.price ? K.comma(v.price) + "원" : "가격 미입력") + " · " + (v.total ? v.total + "대" : "품절") };
    });
  }
  function saleAutoLocMain(model, brand, size) {
    if (EDIT && EDIT.kind === "sale") return;
    if (SALE_MAIN_SIZE.manualLoc) return;
    var loc = saleAutoLocFor(model, brand, size);
    if (loc === null) return;
    var locEl = el("s_deductLoc");
    if (locEl) locEl.value = loc;
  }
  function saleApplyModelMain(model, opts) {
    opts = opts || {};
    var form = el("formSale");
    if (!form) return;
    var brandEl = el("s_brand"), sizeEl = el("s_size");
    model = String(model == null ? ((el("s_model") || {}).value || "") : model).trim();
    var g = invMap()[model];
    if (!g) {
      if (SALE_MAIN_SIZE.modelKey) {
        setMoney("s_price", 0);
        SALE_MAIN_SIZE.manualLoc = false;
        if (el("s_deductLoc")) el("s_deductLoc").value = NO_DEDUCT;
      }
      SALE_MAIN_SIZE.modelKey = ""; SALE_MAIN_SIZE.rowKey = "";
      paintSaleStock(model);
      recalc(form);
      return;
    }
    var mk = K.saleSizeNorm(model);
    var changed = SALE_MAIN_SIZE.modelKey !== mk || !!opts.force;
    if (changed) {
      SALE_MAIN_SIZE.modelKey = mk;
      if (brandEl && !String(brandEl.value || "").trim() && g.rows[0].제조사) brandEl.value = g.rows[0].제조사;
      var brand = brandEl ? brandEl.value : "";
      var vs = saleSizeVariantsFor(model, brand);
      var v = saleDefaultVariant(vs);
      var row = v ? v.row : g.rows[0];
      if (sizeEl && row) sizeEl.value = [row.사이즈, row.색상].filter(Boolean).join(" ").trim();
      var price = v ? v.price : K.num(row && row.권장소비자가격);
      /* v85: 모델이 바뀌면 이전 모델 금액을 그대로 두지 않고 새 모델(사이즈) 가격으로 덮어쓴다. 가격이 없으면 빈 값 */
      if (price > 0) setMoney("s_price", price); else setMoney("s_price", 0);
      SALE_MAIN_SIZE.rowKey = row ? String(row.__key) : "";
      SALE_MAIN_SIZE.manualLoc = false;
      saleAutoLocMain(model, brand, sizeEl ? sizeEl.value : "");
    } else if (opts.recheck) {
      var brand2 = brandEl ? brandEl.value : "";
      var v2 = saleSizeMatchFor(model, brand2, sizeEl ? sizeEl.value : "");
      if (v2 && String(v2.row.__key) !== SALE_MAIN_SIZE.rowKey) {
        SALE_MAIN_SIZE.rowKey = String(v2.row.__key);
        if (v2.price > 0) setMoney("s_price", v2.price); else setMoney("s_price", 0);
        SALE_MAIN_SIZE.manualLoc = false;
        saleAutoLocMain(model, brand2, sizeEl ? sizeEl.value : "");
      }
    }
    paintSaleStock(model);
    recalc(form);
  }
  function saleApplySizeMain(sizeText, opts) {
    opts = opts || {};
    var form = el("formSale");
    if (!form) return false;
    var model = ((el("s_model") || {}).value || "").trim();
    var brand = ((el("s_brand") || {}).value || "").trim();
    var v = saleSizeMatchFor(model, brand, sizeText);
    if (v) {
      if (String(v.row.__key) !== SALE_MAIN_SIZE.rowKey || opts.force) {
        if (v.price > 0) setMoney("s_price", v.price); else setMoney("s_price", 0);
        SALE_MAIN_SIZE.rowKey = String(v.row.__key);
      }
      SALE_MAIN_SIZE.manualLoc = false;
      saleAutoLocMain(model, brand, sizeText);
    } else {
      SALE_MAIN_SIZE.rowKey = "";
    }
    paintSaleStock(model);
    recalc(form);
    return !!v;
  }
  function saleSyncMainState() {
    var model = ((el("s_model") || {}).value || "").trim();
    var brand = ((el("s_brand") || {}).value || "").trim();
    var size = ((el("s_size") || {}).value || "").trim();
    SALE_MAIN_SIZE.modelKey = invMap()[model] ? K.saleSizeNorm(model) : "";
    var v = saleSizeMatchFor(model, brand, size);
    SALE_MAIN_SIZE.rowKey = v ? String(v.row.__key) : "";
  }

  function saleQtyOf(v) {
    return K.saleQtyNorm ? K.saleQtyNorm(v) : Math.max(1, Math.floor(K.num(v) || 1));
  }
  function saleExtraById(id) {
    for (var i = 0; i < SALE_EXTRA.length; i++) if (SALE_EXTRA[i].id === id) return SALE_EXTRA[i];
    return null;
  }
  function saleExtraIsEmpty(it) {
    if (!it) return true;
    var q = String(it.qty == null ? "" : it.qty).trim();
    return !String(it.brand || "").trim() && !String(it.model || "").trim() && !String(it.size || "").trim() &&
      !K.digits(it.price) && !K.digits(it.disc) && !saleLocActive(it.loc) && (!q || K.num(q) <= 1);
  }
  function saleExtraNewItem() {
    SALE_EXTRA_SEQ += 1;
    return { id: "sx" + SALE_EXTRA_SEQ, brand: "", model: "", size: "", qty: "1", price: "", disc: "", pct: null, deduct: false, loc: NO_DEDUCT, _modelKey: "", _rowKey: "", _manualLoc: false };
  }
  function saleExtraStockText(it) {
    var model = String(it && it.model || "").trim();
    if (!model) return "모델을 고르면 재고 표시";
    var brand = String(it && it.brand || "").trim();
    var st = invStockOf(model);
    if (!st) return "재고 목록에 없는 모델 — 차감 없이 기록";
    var vs = saleSizeVariantsFor(model, brand);
    var m = saleSizeMatchFor(model, brand, it.size);
    if (m) {
      var mp = LOCS.filter(function (l) { return m.byLoc[l]; }).map(function (l) { return l + " " + m.byLoc[l]; });
      return "사이즈 " + m.size + " · 보유 " + m.total + "대" + (mp.length ? " · " + mp.join(" · ") : " · 재고 없음") + (m.price ? " · 권장가 " + K.won(m.price) : " · 가격 미입력");
    }
    var parts = LOCS.filter(function (l) { return st.byLoc[l]; }).map(function (l) { return l + " " + st.byLoc[l]; });
    return "보유 " + st.total + "대" + (parts.length ? " · " + parts.join(" · ") : " · 재고 없음") + (vs.length >= 2 ? " · 사이즈 선택 (" + vs.length + "종)" : "");
  }
  function paintSaleExtraStock(it) {
    var hEl = el("sx_stock_" + (it && it.id));
    if (hEl) hEl.textContent = saleExtraStockText(it);
  }
  /* v88: 추가 자전거 카드의 판매가를 상태와 입력칸 표시값에 함께 넣는다 — 두 곳이 절대 따로 놀지 않게 */
  function saleExtraPriceSet(it, price) {
    var n = K.num(price);
    it.price = n > 0 ? K.digits(n) : "";
    var pIn = el("sx_price_" + (it && it.id));
    if (pIn) pIn.value = n > 0 ? K.comma(n) : "";
  }
  /* v88: 내부 상태(SALE_EXTRA)와 입력칸 표시값이 어긋나면 상태 기준으로 맞춘다 (recac 직전마다) */
  function syncSaleExtraDom() {
    SALE_EXTRA.forEach(function (it) {
      var pIn = el("sx_price_" + it.id);
      if (pIn && K.digits(pIn.value) !== K.digits(it.price)) pIn.value = K.digits(it.price) ? K.comma(K.num(it.price)) : "";
      var dIn = el("sx_disc_" + it.id);
      if (dIn && K.digits(dIn.value) !== K.digits(it.disc)) dIn.value = K.digits(it.disc) ? K.comma(K.num(it.disc)) : "";
    });
  }
  function paintSaleExtraSizes(it) {
    if (!it) return;
    paintSaleSizeChips("extra", it.id, it.model, it.brand, it.size);
  }
  function saleAutoLocExtra(it) {
    if (!it || it._manualLoc) return;
    var loc = saleAutoLocFor(it.model, it.brand, it.size);
    if (loc === null) return;
    it.loc = loc;
    var lIn = el("sx_loc_" + it.id);
    if (lIn) lIn.value = loc;
  }
  function saleApplyModelExtra(id, model, opts) {
    opts = opts || {};
    var it = saleExtraById(id);
    if (!it) return;
    var bIn = el("sx_brand_" + id), sIn = el("sx_size_" + id), pIn = el("sx_price_" + id);
    model = String(model == null ? it.model : model).trim();
    it.model = model;
    var g = invMap()[model];
    if (!g) {
      if (it._modelKey) {
        saleExtraPriceSet(it, 0);
        if (!it._manualLoc) { it.loc = NO_DEDUCT; var lIn0 = el("sx_loc_" + id); if (lIn0) lIn0.value = NO_DEDUCT; }
      }
      it._modelKey = ""; it._rowKey = "";
      paintSaleExtraStock(it); paintSaleExtraSizes(it);
      var f0 = el("formSale"); if (f0) recalc(f0);
      return;
    }
    var mk = K.saleSizeNorm(model);
    var changed = it._modelKey !== mk || !!opts.force;
    if (changed) {
      it._modelKey = mk;
      if (!String(it.brand || "").trim() && g.rows[0].제조사) { it.brand = g.rows[0].제조사; if (bIn) bIn.value = it.brand; }
      var vs = saleSizeVariantsFor(model, it.brand || "");
      var v = saleDefaultVariant(vs);
      var row = v ? v.row : g.rows[0];
      if (row) {
        var sz = [row.사이즈, row.색상].filter(Boolean).join(" ").trim();
        it.size = sz; if (sIn) sIn.value = sz;
      }
      var price = v ? v.price : K.num(row && row.권장소비자가격);
      /* v85: 모델이 바뀌면 추가 자전거 카드도 이전 금액을 새 모델(사이즈) 금액으로 덮어쓴다 */
      saleExtraPriceSet(it, price);
      it._rowKey = row ? String(row.__key) : "";
      it._manualLoc = false;
      saleAutoLocExtra(it);
    } else if (opts.recheck) {
      var v2 = saleSizeMatchFor(model, it.brand || "", it.size || "");
      if (v2 && String(v2.row.__key) !== it._rowKey) {
        it._rowKey = String(v2.row.__key);
        saleExtraPriceSet(it, v2.price);
        it._manualLoc = false;
        saleAutoLocExtra(it);
      }
    }
    paintSaleExtraStock(it); paintSaleExtraSizes(it);
    var form = el("formSale"); if (form) recalc(form);
  }
  function saleApplySizeExtra(id, sizeText, opts) {
    opts = opts || {};
    var it = saleExtraById(id);
    if (!it) return false;
    var sIn = el("sx_size_" + id), pIn = el("sx_price_" + id);
    var size = String(sizeText == null ? (sIn ? sIn.value : it.size) : sizeText);
    it.size = size;
    var v = saleSizeMatchFor(it.model, it.brand, size);
    if (v) {
      if (String(v.row.__key) !== it._rowKey || opts.force) {
        saleExtraPriceSet(it, v.price);
        it._rowKey = String(v.row.__key);
      }
      it._manualLoc = false;
      saleAutoLocExtra(it);
    } else {
      it._rowKey = "";
    }
    paintSaleExtraStock(it); paintSaleExtraSizes(it);
    var form = el("formSale"); if (form) recalc(form);
    return !!v;
  }
  function saleExtraCardHtml(it, idx) {
    var n = idx + 2, id = h(it.id);
    var chips = SALE_EXTRA_BRANDS.map(function (b) {
      return '<button type="button" class="chip tap' + (String(it.brand || "").trim() === b ? " on" : "") +
        '" data-act="extraBrand" data-id="' + id + '" data-val="' + h(b) + '">' + h(b) + "</button>";
    }).join("");
    var qv = String(it.qty == null || it.qty === "" ? "1" : it.qty);
    var pv = K.digits(it.price) ? K.comma(K.num(it.price)) : "";
    var dv = K.digits(it.disc) ? K.comma(K.num(it.disc)) : "";
    var xa = ' data-extra-id="' + id + '"';
    var mbE = moneyBtnsFor("sale"); /* v119: 추가 자전거 카드도 메인과 같은 빠른 금액 버튼·% 할인 버튼 */
    return '<div class="sale-extra-card" id="saleExtraCard_' + id + '" data-extra-card="' + id + '">' +
      '<div class="sale-extra-head">' +
        '<span class="sale-extra-badge">' + n + "번 자전거</span>" +
        '<span class="sale-extra-sub">소계 <b class="num" id="sx_sub_' + id + '">0원</b></span>' +
        '<button type="button" class="sale-extra-del" data-act="delSaleItem" data-id="' + id + '" aria-label="' + n + '번 자전거 삭제">삭제</button>' +
      "</div>" +
      '<div class="sale-extra-grid">' +
        '<div class="field sx-brand"><label for="sx_brand_' + id + '">수입사 · 브랜드</label>' +
          '<div class="inp-wrap"><input class="inp" id="sx_brand_' + id + '" type="text" placeholder="삼천리" autocomplete="off"' + xa + ' data-extra-k="brand" value="' + h(it.brand || "") + '" /></div>' +
          '<div class="chip-row sx-chips">' + chips + "</div></div>" +
        '<div class="field sx-model"><label for="sx_model_' + id + '">모델명</label>' +
          '<div class="inp-wrap"><input class="inp" id="sx_model_' + id + '" type="text" placeholder="27.5 테트라" autocomplete="off"' + xa + ' data-extra-k="model" value="' + h(it.model || "") + '" /></div></div>' +
        /* v86: 사이즈·규격 | 수량 | 출고 층 3칸을 한 줄에 나란히 */
        '<div class="sx-three">' +
          '<div class="field sx-size"><label for="sx_size_' + id + '">사이즈 · 규격</label>' +
            '<div class="inp-wrap"><input class="inp" id="sx_size_' + id + '" type="text" placeholder="M · 27.5" autocomplete="off"' + xa + ' data-extra-k="size" value="' + h(it.size || "") + '" /></div></div>' +
          '<div class="field sx-qty"><label for="sx_qty_' + id + '">수량</label>' +
            '<div class="inp-wrap"><input class="inp" id="sx_qty_' + id + '" type="text" inputmode="numeric" placeholder="1" autocomplete="off"' + xa + ' data-extra-k="qty" value="' + h(qv) + '" /></div></div>' +
          '<div class="field sx-loc"><label for="sx_loc_' + id + '">출고 층</label>' +
            '<select class="inp sale-extra-loc" id="sx_loc_' + id + '" aria-label="' + n + '번 자전거 출고 층"' + xa + ' data-extra-k="loc">' + options(DEDUCT_LOCS, it.loc || NO_DEDUCT) + "</select></div>" +
          '<div class="size-chips sx-size-chips sx-three-chips" id="sx_size_chips_' + id + '" hidden></div>' +
        "</div>" +
        '<div class="field sx-price"><label for="sx_price_' + id + '">자전거 금액</label>' +
          '<div class="inp-wrap"><input class="inp money" id="sx_price_' + id + '" type="text" inputmode="numeric" placeholder="0" autocomplete="off"' + xa + ' data-extra-k="price" value="' + pv + '" /><span class="unit">원</span></div>' +
          moneyQuickGroupHtml(mbE.step, "sx_price_" + id, "sx_step_" + id, "quick-step", n + "번 자전거 금액 조정", "자전거 금액", true) +
          moneyQuickGroupHtml(mbE.quick, "sx_price_" + id, "sx_quick_" + id, "quick-paid", n + "번 자전거 금액 빠른 금액", "자전거 금액", false) +
        "</div>" +
        '<div class="field sx-disc"><label for="sx_disc_' + id + '">할인</label>' +
          '<div class="inp-wrap"><input class="inp money" id="sx_disc_' + id + '" type="text" inputmode="numeric" placeholder="0" autocomplete="off"' + xa + ' data-extra-k="disc" value="' + dv + '" /><span class="unit">원</span></div>' +
          '<div class="pct-wrap" id="sx_pct_wrap_' + id + '">' +
            '<div class="pct-row" id="sx_pct_row_' + id + '">' + saleExtraPctBtnsHtml(it) + '</div>' +
            '<span class="pct-hint" id="sx_pct_hint_' + id + '"></span>' +
          '</div>' +
        "</div>" +
      "</div>" +
      '<div class="sale-extra-foot">' +
        '<span class="hint sale-extra-stock" id="sx_stock_' + id + '"></span>' +
      "</div></div>";
  }
  function bindSaleExtraInputs() {
    SALE_EXTRA.forEach(function (it) {
      var bIn = el("sx_brand_" + it.id), mIn = el("sx_model_" + it.id), sIn = el("sx_size_" + it.id), lIn = el("sx_loc_" + it.id);
      if (bIn) {
        suggest(bIn, brandList);
        bIn.addEventListener("change", function () {
          var cur = saleExtraById(it.id); if (!cur) return;
          cur.brand = String(bIn.value || "").trim();
          if (cur.model) saleApplyModelExtra(it.id, cur.model, { recheck: true });
        });
      }
      if (mIn) {
        suggest(mIn, invModelList, {
          /* v88: suggest 의 onPick 은 (항목, 라벨) 두 번째 인자가 실제 모델명 — 이전엔 항목 객체를 넘겨
             모델 변경이 한 번 엉뚱한 값([object Object])으로 덮어쓰였다가 change 이벤트에 기대었다 */
          onPick: function (pick, label) { saleApplyModelExtra(it.id, label, { force: true }); }
        });
        mIn.addEventListener("change", function () {
          var cur = saleExtraById(it.id); if (!cur) return;
          cur.model = String(mIn.value || "").trim();
          saleApplyModelExtra(it.id, cur.model, {});
        });
      }
      if (sIn) {
        suggest(sIn, function (q) {
          var cur = saleExtraById(it.id) || it;
          return saleSizeSuggestList(cur.model, cur.brand, q);
        }, {
          onPick: function (item, label) { sIn.value = label; saleApplySizeExtra(it.id, label, {}); }
        });
        sIn.addEventListener("change", function () {
          var cur = saleExtraById(it.id); if (!cur) return;
          saleApplySizeExtra(it.id, sIn.value, {});
        });
      }
      if (lIn) {
        lIn.addEventListener("change", function () {
          var cur = saleExtraById(it.id); if (!cur) return;
          cur.loc = String(lIn.value || NO_DEDUCT);
          cur._manualLoc = true;
          paintSaleExtraStock(cur);
        });
      }
    });
  }
  function paintSaleExtra() {
    var box = el("saleExtraList");
    if (box) box.innerHTML = SALE_EXTRA.map(saleExtraCardHtml).join("");
    applySaleBikeMode(); /* v119: 1대면 v118 그대로, 2대 이상이면 1번도 카드로 묶고 합계 박스를 아래로 */
    SALE_EXTRA.forEach(function (it) { paintSaleExtraStock(it); paintSaleExtraSizes(it); paintSaleExtraPct(it); });
    bindSaleExtraInputs();
    /* v89: 카드 목록을 다시 그릴 때도 합산 식·'1번 자전거' 표식·카드 소계를 함께 맞춘다 */
    paintSaleExtraCalc(saleFormPlan());
  }
  /* v119: 1번 자전거 카드 ↔ 2번 이상 카드 모드 전환
     - 1대 기본(SALE_EXTRA 0): v118 DOM·CSS 그대로 (1번은 배지 없는 기본 칸, 자전거 합계는 금액 3열 그리드의 3번째 칸)
     - 2대 이상: 1번 자전거도 2번과 같은 민트 카드(.sale-extra-card)로 묶고 1번 배지·소계를 켜며,
       '자전거 합계' 박스는 모든 자전거 카드 아래(#saleBikeTotalWrap)로 옮긴다 — 총액 합산 전용 */
  function applySaleBikeMode() {
    var multi = SALE_EXTRA.length > 0;
    var card = el("saleBikeCard");
    if (card) card.classList.toggle("is-multi", multi);
    var mainHead = el("saleMainHead");
    if (mainHead) mainHead.hidden = !multi;
    var mainCard = el("saleMainCard");
    if (mainCard) mainCard.classList.toggle("sale-extra-card", multi);
    var mainGrid = el("saleMainGrid");
    if (mainGrid) { mainGrid.classList.toggle("sale-extra-grid", multi); mainGrid.classList.toggle("form-grid", !multi); }
    var mainThree = el("saleMainThree");
    if (mainThree) mainThree.classList.toggle("sx-three", multi);
    var moneyGrid = el("saleMoneyGrid"), summary = el("saleBikeSummary"), totalWrap = el("saleBikeTotalWrap");
    if (summary && totalWrap && moneyGrid) {
      if (multi) {
        if (summary.parentNode !== totalWrap) totalWrap.appendChild(summary);
        totalWrap.hidden = false;
      } else {
        if (summary.parentNode !== moneyGrid) moneyGrid.appendChild(summary);
        totalWrap.hidden = true;
      }
    }
    var cnt = el("saleExtraCount");
    if (cnt) cnt.textContent = multi ? "총 " + (SALE_EXTRA.length + 1) + "대 입력 중" : "";
  }
  /* v104: 판매 등록 3카드 합계 요약 — 자전거 판매 카드 하단 '자전거 합계', 용품 판매 카드 하단 '용품 합계'
     자전거 합계 = (1번 자전거 금액 × 수량 − 할인) + 추가 자전거 합계 (용품 제외)
     용품 합계   = 유상 용품 합계 (free/FREE 는 0원)
     판매가(#saleTotal) = 자전거 합계 + 용품 합계 = 시트 결제총액과 같은 값 (K.saleBatchPlan) */
  function saleGoodsSumExprText() {
    return SALE_GOODS.map(function (v) {
      var g = K.goodsParse(v, SET.goodsPrices);
      if (g.free) return g.name + (g.amount > 0 ? " " + K.comma(g.amount) : "") + " 무료";
      return g.name + (g.amount > 0 ? " " + K.comma(g.amount) : "");
    }).join(" + ");
  }
  function saleBikeSumExprText(items, lines, bikeSum) {
    if (!items || !items.length) return "";
    if (items.length === 1) {
      var q = saleQtyOf(items[0].qty);
      var base = Math.round(K.num(items[0].price) * q);
      var disc = lines[0] ? K.num(lines[0].discount) : 0;
      if (!disc && q <= 1) return "";
      return K.comma(base) + "원" + (q > 1 ? " × " + q : "") + (disc > 0 ? " − " + K.won(disc) : "") + " = " + K.won(bikeSum);
    }
    return items.map(function (x, i) {
      var ln = lines[i] || {};
      var q = saleQtyOf(x.qty);
      var base = Math.round(K.num(x.price) * q);
      var disc = K.num(ln.discount);
      var s = disc > 0
        ? K.comma(base) + "원" + (q > 1 ? " × " + q : "") + " − " + K.won(disc)
        : K.won(K.num(ln.total) - K.num(ln.goods));
      return (i + 1) + "번 " + s;
    }).join(" + ") + " = " + K.won(bikeSum);
  }
  function paintSaleExtraCalc(plan) {
    var lines = (plan && plan.lines) || [];
    syncSaleExtraDom(); /* v88: 표시값이 상태와 어긋나 있으면 먼저 맞춘다 */
    var mainSub = el("sx_sub_main"); /* v119: 2대 이상일 때 1번 자전거 카드의 소계 = 1번 자전거 금액×수량−할인 (용품 제외) */
    if (mainSub) mainSub.textContent = K.won(lines[0] ? Math.max(0, K.num(lines[0].total) - K.num(lines[0].goods)) : 0);
    SALE_EXTRA.forEach(function (it, i) {
      var sub = el("sx_sub_" + it.id);
      if (sub) sub.textContent = K.won(lines[i + 1] ? lines[i + 1].total : 0);
      paintSaleExtraPct(it); /* v119: 카드별 % 칩 표시·힌트 갱신 */
    });
    var multi = SALE_EXTRA.length > 0;
    var sitems = saleFormItems();
    var goodsSum = K.num(plan && plan.goodsTotal); /* v92: 유상 용품 합계 (free/FREE 는 0원) */
    var totalNum = K.num(plan ? plan.total : 0);
    var bikeSum = Math.max(0, totalNum - goodsSum);
    /* v104: '자전거 금액'·'할인' 칸은 '자전거 판매' 카드 안에 있어 1대만일 때는 용품 표식이 필요 없다.
       추가 자전거가 있을 때만 '· 1번 자전거' 표식을 붙인다. */
    var mainTagOn = multi;
    /* v89: 추가 자전거가 있으면 1번 판매가·할인 칸에 '1번 자전거' 표시를 붙이고,
       판매가 아래에 '1번 335,000원 + 2번 940,000원 = 1,275,000원' 합산 식을 한눈에 보여 준다.
       (1번 판매가 칸은 1번 자전거 금액만 담는다 — 합산 금액이 아님을 라벨로 분명히)
       v92: 용품이 있으면 '1번 1,752,000원 + 용품 177,000원 = 1,929,000원' 처럼 용품 칸을 덧붙인다. */
    var tagP = el("sPriceMainTag"), tagD = el("sDiscMainTag");
    if (tagP) tagP.hidden = !mainTagOn;
    if (tagD) tagD.hidden = !mainTagOn;
    /* v104: 카드 안쪽 하단 합계 요약 줄 — 자전거 합계(할인 후) · 용품 합계 */
    var bsum = el("saleBikeSum"), bexpr = el("saleBikeSumExpr");
    if (bsum) bsum.textContent = K.won(bikeSum);
    if (bexpr) {
      var bexprTxt = saleBikeSumExprText(sitems, lines, bikeSum);
      bexpr.textContent = bexprTxt;
      bexpr.hidden = !bexprTxt;
    }
    /* v119: 2대 이상 — '자전거 합계' 박스에 총 N대 표시 (1대 기본은 숨김 그대로) */
    var bcnt = el("saleBikeSumCount");
    if (bcnt) {
      if (multi) {
        var units = 0;
        sitems.forEach(function (x) { units += saleQtyOf(x.qty); });
        bcnt.textContent = "총 " + units + "대";
        bcnt.hidden = false;
      } else {
        bcnt.textContent = "";
        bcnt.hidden = true;
      }
    }
    var gsum = el("saleGoodsSum"), gexpr = el("saleGoodsSumExpr");
    if (gsum) gsum.textContent = K.won(goodsSum);
    if (gexpr) {
      var gexprTxt = saleGoodsSumExprText();
      gexpr.textContent = gexprTxt;
      gexpr.hidden = !gexprTxt;
    }
    var sumLine = el("saleSumLine");
    if (sumLine) {
      if (multi || goodsSum > 0) {
        var sumLineTxt = sitems.map(function (x, i) {
          var q = saleQtyOf(x.qty);
          var gl = lines[i] ? K.num(lines[i].goods) : 0;
          return (i + 1) + "번 " + K.won((lines[i] ? lines[i].total : 0) - gl) + (q > 1 ? " (" + K.comma(x.price) + "×" + q + ")" : "");
        });
        if (goodsSum > 0) sumLineTxt.push("용품 " + K.won(goodsSum));
        /* v128: 용품 단독(자전거 0원)이면 '1번 0원 + 용품 …' 대신 '용품 70,000원 = 70,000원' */
        sumLine.textContent = (bikeSum === 0 && goodsSum > 0)
          ? "용품 " + K.won(goodsSum) + " = " + K.won(totalNum)
          : sumLineTxt.join(" + ") + " = " + K.won(totalNum);
        sumLine.hidden = false;
      } else {
        sumLine.textContent = "";
        sumLine.hidden = true;
      }
    }
    var note = el("saleTotalNote");
    if (!note) return;
    if (multi) {
      note.textContent = K.saleBatchNote ? K.saleBatchNote(sitems.map(function (x) { return { 수량: x.qty }; })) : "";
      note.hidden = false;
    } else {
      note.textContent = "";
      note.hidden = true;
    }
  }
  function saleExtraSyncField(t) {
    if (!t || !t.getAttribute) return false;
    var id = t.getAttribute("data-extra-id"), k = t.getAttribute("data-extra-k");
    if (!id || !k) return false;
    var it = saleExtraById(id);
    if (!it) return false;
    if (k === "deduct") it.deduct = !!t.checked;
    else if (k === "loc") { it.loc = String(t.value == null ? "" : t.value); it._manualLoc = true; }
    else if (k === "price" || k === "disc") { it[k] = K.digits(t.value); if (k === "disc") it.pct = null; } /* v119: 할인 칸에 직접 적으면 그 카드 % 해제 */
    else if (k === "qty") it.qty = String(t.value == null ? "" : t.value).replace(/[^\d]/g, "");
    else if (k === "brand" || k === "model" || k === "size") it[k] = String(t.value == null ? "" : t.value);
    else return false;
    /* v85: 모델·사이즈·출고 층이 바뀌면 가격·칩·재고 힌트를 바로 갱신 */
    if (k === "model") {
      var mv = String(it.model || "").trim();
      if (invMap()[mv]) saleApplyModelExtra(id, mv, {});
      else {
        if (it._modelKey) {
          saleExtraPriceSet(it, 0);
          if (!it._manualLoc) { it.loc = NO_DEDUCT; var lIn0 = el("sx_loc_" + id); if (lIn0) lIn0.value = NO_DEDUCT; }
        }
        it._modelKey = ""; it._rowKey = "";
        paintSaleExtraStock(it); paintSaleExtraSizes(it);
      }
      return true;
    }
    if (k === "size") { saleApplySizeExtra(id, it.size, {}); return true; }
    if (k === "loc" || k === "deduct" || k === "brand") { paintSaleExtraStock(it); paintSaleExtraSizes(it); }
    return true;
  }
  function saleExtraAdd() {
    if (EDIT && EDIT.kind === "sale") return;
    var it = saleExtraNewItem();
    SALE_EXTRA.push(it);
    paintSaleExtra();
    var form = el("formSale");
    if (form) recalc(form);
    var mi = el("sx_model_" + it.id);
    if (mi && mi.focus) { try { mi.focus(); } catch (e) { } }
    toast((SALE_EXTRA.length + 1) + "번 자전거 칸을 추가했습니다");
  }
  function saleExtraRemove(id) {
    var it = saleExtraById(id);
    if (!it) return;
    var n = SALE_EXTRA.indexOf(it) + 2;
    SALE_EXTRA = SALE_EXTRA.filter(function (x) { return x.id !== id; });
    paintSaleExtra();
    var form = el("formSale");
    if (form) recalc(form);
    toast(n + "번 자전거를 뺐습니다");
  }
  function saleExtraAskDelete(id) {
    var it = saleExtraById(id);
    if (!it) return;
    var n = SALE_EXTRA.indexOf(it) + 2;
    /* v75 원칙 — 빈 칸이면 바로 빼고, 값이 들어 있으면 한 번 더 묻는다 */
    if (saleExtraIsEmpty(it)) { saleExtraRemove(id); return; }
    confirmAction({
      title: n + "번 자전거 빼기",
      summary: [String(it.brand || "").trim(), String(it.model || "").trim()].filter(Boolean).join(" ") || (n + "번 자전거 입력칸"),
      message: "입력 중인 " + n + "번 자전거 칸을 비웁니다.",
      note: "아직 저장하지 않은 입력이며 구글 시트는 바뀌지 않습니다.",
      okText: "빼기"
    }).then(function (ok) { if (ok) saleExtraRemove(id); });
  }
  function saleExtraSetBrand(id, brand) {
    var it = saleExtraById(id);
    if (!it) return;
    it.brand = String(brand || "");
    var bi = el("sx_brand_" + id);
    if (bi) bi.value = it.brand;
    paintSaleExtra();
    var cur = saleExtraById(id);
    if (cur && cur.model) saleApplyModelExtra(id, cur.model, { recheck: true });
    var form = el("formSale");
    if (form) recalc(form);
  }
  /* 폼에 지금 적힌 자전거 목록 — [0]=1번 자전거, 나머지=추가 행 */
  function saleFormItems() {
    var mainLoc = (el("s_deductLoc") || {}).value || NO_DEDUCT;
    var items = [{
      key: "main",
      brand: (el("s_brand") || {}).value || "",
      model: (el("s_model") || {}).value || "",
      size: (el("s_size") || {}).value || "",
      qty: saleQtyOf((el("s_qty") || {}).value),
      price: numOf("s_price"),
      disc: numOf("s_disc"),
      deduct: saleLocActive(mainLoc),
      loc: mainLoc
    }];
    SALE_EXTRA.forEach(function (it) {
      items.push({
        key: it.id, id: it.id,
        brand: String(it.brand || "").trim(),
        model: String(it.model || "").trim(),
        size: String(it.size || "").trim(),
        qty: saleQtyOf(it.qty),
        price: K.num(it.price),
        disc: K.num(it.disc),
        deduct: saleLocActive(it.loc),
        loc: it.loc || NO_DEDUCT
      });
    });
    return items;
  }
  function saleFormPlan() {
    var goodsSum = saleGoodsTotalNow(); /* v92: 유상 용품 합계는 1번 자전거 줄에 더한다 */
    var items = saleFormItems().map(function (it, i) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: i === 0 ? goodsSum : 0 }; });
    return K.saleBatchPlan(items, numOf("s_paid"));
  }
  function saleFormTotals() {
    var p = saleFormPlan();
    return { total: p.total, paid: p.paid, rest: p.rest, change: p.change };
  }
  /* 판매 저장 시 자전거 한 대의 재고를 고른 위치에서 수량만큼 뺀다 (v85: 사이즈 일치 행 우선) */
  function deductSaleStock(model, loc, custName, label, brand, size, qty) {
    var n = Math.max(1, K.num(qty) || 1);
    var rows = K.saleModelRows(BASE.inventory, model, brand);
    var mv = size ? K.saleSizeMatch(BASE.inventory, S.stock, model, brand, size) : null;
    if (mv) rows = mv.rows;
    if (!rows.length) {
      toast((label ? label + " · " : "") + "해당 모델 재고가 없어 차감하지 않았습니다", true);
      return "";
    }
    var target = mv ? K.saleVariantRow(mv, S.stock, loc) : null;
    if (!target) {
      for (var i = 0; i < rows.length; i++) {
        var s = K.stockOf(rows[i], S.stock[rows[i].__key]);
        if (s[loc] > 0) { target = rows[i]; break; }
      }
    }
    if (!target) target = rows[0];
    var cur = K.stockOf(target, S.stock[target.__key]);
    var beforeQty = cur[loc];
    var afterQty = Math.max(0, beforeQty - n);
    var delta = cur[loc] - n - K.num(target[loc]);
    S.stock[target.__key] = S.stock[target.__key] || {};
    if (delta === 0) delete S.stock[target.__key][loc];
    else S.stock[target.__key][loc] = delta;
    if (!Object.keys(S.stock[target.__key]).length) delete S.stock[target.__key];
    markStockPending(target.__key);
    if (afterQty !== beforeQty) stockLogRecord(target, loc, beforeQty, afterQty, "판매 차감" + (custName ? " · " + custName : ""));
    return "재고 -" + n + " (" + loc + ")";
  }
  /* v85: 판매 취소·삭제 시 차감된 재고를 기록된 층으로 되돌린다.
     진행메모/비고의 '재고 -N (층)' 표시를 근거로 하고, 이미 '재고 +N 복구 (층)'가 있으면 다시 복구하지 않는다. */
  function saleDeductTokens(text) {
    var out = [], re = /재고\s*[-−]\s*(\d+)\s*\(([^()]+)\)/g, m;
    while ((m = re.exec(String(text || "")))) out.push({ n: Math.max(1, parseInt(m[1], 10) || 1), loc: m[2].trim() });
    return out;
  }
  function saleAlreadyRestored(rec) {
    return /재고\s*\+\s*\d+\s*복구/.test(String((rec && rec.진행메모) || "") + " " + String((rec && rec.비고) || ""));
  }
  function restoreSaleStock(rec, reason) {
    if (!rec || saleAlreadyRestored(rec)) return "";
    var toks = saleDeductTokens(String(rec.진행메모 || "") + " " + String(rec.비고 || ""));
    if (!toks.length) return "";
    var model = String(rec.모델명 || "").trim();
    var size = String(rec.사이즈 || "").trim();
    if (size && model.slice(-(size.length + 1)) === " " + size) model = model.slice(0, -(size.length + 1));
    var brand = String(rec.수입사 || "").trim();
    var done = [];
    toks.forEach(function (tk) {
      var v = size ? K.saleSizeMatch(BASE.inventory, S.stock, model, brand, size) : null;
      var rows = v ? v.rows : K.saleModelRows(BASE.inventory, model, brand);
      if (!rows.length) return;
      var target = null, i;
      for (i = 0; i < rows.length; i++) {
        var dl = S.stock[rows[i].__key];
        if (dl && dl[tk.loc] < 0) { target = rows[i]; break; }
      }
      if (!target) target = rows[0];
      var cur = K.stockOf(target, S.stock[target.__key]);
      var beforeQty = cur[tk.loc];
      var afterQty = beforeQty + tk.n;
      var delta = cur[tk.loc] + tk.n - K.num(target[tk.loc]);
      S.stock[target.__key] = S.stock[target.__key] || {};
      if (delta === 0) delete S.stock[target.__key][tk.loc];
      else S.stock[target.__key][tk.loc] = delta;
      if (!Object.keys(S.stock[target.__key]).length) delete S.stock[target.__key];
      markStockPending(target.__key);
      stockLogRecord(target, tk.loc, beforeQty, afterQty, reason || "판매 취소 복구");
      done.push({ n: tk.n, loc: tk.loc });
    });
    if (!done.length) return "";
    return done.map(function (d) { return "재고 +" + d.n + " 복구 (" + d.loc + ")"; }).join(" · ");
  }

  function viewSale() {
    var today = K.today();
    var editingSale = !!(EDIT && EDIT.kind === "sale");
    var mbS = moneyBtnsFor("sale"); /* v79: 판매등록 금액 버튼·할인율 칩 (기기에서 바꾼 값 반영) */
    /* v92: 판매 내역도 정비 내역처럼 접기/펼치기 + 자동 접기 — 상태가 꼬여도 패널이 닫혀 있으면 폼은 펴 둔다 */
    if (UI.sale.form === false && !(UI.sale.sheet && saleAutoFold())) UI.sale.form = true;
    var saleSheetOpen = !!UI.sale.sheet;
    var saleFormOpen = UI.sale.form !== false;
    VISIT.open = true;
    return '<div class="entry-layout has-rp-sheet has-sale-sheet' + (saleSheetOpen ? " is-sheet-open" : "") + '" id="saleLayout">' +
      '<div class="entry-bars">' + (editingSale ? "" : consentQuickCard("sale")) + '</div>' +
      '<div class="entry-body" id="entryBody"><div class="entry-formcol">' +
      '<section class="card form-card rp-form sale-form' + (saleFormOpen ? "" : " is-folded") + '" id="saleFormCard">' +
        '<div class="rp-formhead"><span class="rp-formhead-t"><strong>' + (editingSale ? "판매 수정" : "판매 등록") + '</strong><small>' + (editingSale ? "등록된 기록을 고치는 중" : "새 판매 한 건을 적고 저장") + "</small></span></div>" +
        '<div class="rp-formbody"' + (saleFormOpen ? "" : ' aria-hidden="true" inert') + '><div class="rp-forminner">' +
      '<form id="formSale" class="rp-entry" autocomplete="off">' +
        '<div class="form-grid">' +
          field({ id: "s_date", key: "date", label: "계약일", type: "date", value: today }) +
          field({ id: "s_due", key: "due", label: "인수 예정일", type: "date", value: today }) +
          field({ id: "s_cust", key: "cust", label: "고객명", ph: "이름 또는 번호", req: true }) +
          field({ id: "s_phone", key: "phone", label: "전화번호", type: "tel", inputmode: "tel", ph: "010-0000-0000", req: true }) +
        "</div>" +
        /* v93: 1번 자전거 영역(수입사·브랜드 ~ 출고 층 + 브랜드/사이즈 칩 + + 자전거 추가 + 추가 자전거 목록)을
           '자전거 판매' 카드 하나로 묶어 '용품 판매' · 금액(.money-block) 카드와 같은 박스 스타일로 통일한다. */
        '<div class="sale-bike-card" id="saleBikeCard">' +
          /* v119: '+ 자전거 추가' 버튼을 '자전거 판매' 카드 헤더 우측으로 옮겼다 — 1번과 2번 카드 사이에 끼지 않는다 (수정 모드는 단일 행이라 버튼 숨김) */
          '<div class="sale-card-head sale-bike-head"><span class="sale-card-title">자전거 판매</span><span class="opt">1대 기본 · 여러 대는 추가</span>' +
            (editingSale ? "" : '<span class="sale-extra-tools-inline"><span class="sale-extra-count" id="saleExtraCount"></span>' +
              '<button type="button" class="btn sm sale-add-btn sale-add-head" data-act="addSaleItem" aria-label="자전거 추가">+ 자전거 추가</button></span>') +
          "</div>" +
          '<div class="sale-bike-cards" id="saleBikeCards">' +
          /* v119: 1번 자전거 — 1대만 입력할 때는 v118 DOM 그대로, 2대 이상이면 #saleMainCard 에 .sale-extra-card 가 붙어
             2번 카드와 같은 민트 카드 안에 1번 배지 · 소계 · 스펙 · 자전거 금액 · 할인 · 빠른 금액/할인 버튼이 함께 들어간다 */
          '<div class="sale-bike-slot" id="saleMainCard">' +
          '<div class="sale-extra-head sale-main-head" id="saleMainHead" hidden>' +
            '<span class="sale-extra-badge">1번 자전거</span>' +
            '<span class="sale-extra-sub">소계 <b class="num" id="sx_sub_main">0원</b></span>' +
          "</div>" +
          '<div class="form-grid sale-bike-grid" id="saleMainGrid">' +
          brandField("s_brand", "수입사 · 브랜드", "스마트", true, "sx-brand") +
          field({ id: "s_model", key: "model", label: "모델명", ph: "27.5 테트라", req: true, cls: "sx-model" }) +
          /* v86: 사이즈·규격 | 수량 | 출고 층 3칸을 오른쪽 절반에 한 줄로 (재고 있는 모델을 고르면 1층→복층→2층조립 순 자동 선택, 없으면 차감 안 함) */
          '<div class="sale-three" id="saleMainThree">' +
            field({ id: "s_size", key: "size", label: "사이즈 · 규격", opt: "선택", ph: "M · 27.5" }) +
            field({ id: "s_qty", key: "qty", label: "수량", opt: "기본 1대", inputmode: "numeric", value: "1" }) +
            '<div class="field sale-loc-field"><label for="s_deductLoc">출고 층</label>' +
              '<select class="inp" id="s_deductLoc">' + options(DEDUCT_LOCS, NO_DEDUCT) + '</select></div>' +
            '<div class="size-chips sale-three-chips" id="s_size_chips" hidden></div>' +
          "</div>" +
          "</div>" +
          '<p class="hint sale-stock-hint" id="saleStockHint"></p>' +
          /* v105: 자전거 금액 · 할인 · 자전거 합계 요약 박스 (1대 기본은 3열, 2대 이상은 요약 박사가 #saleBikeTotalWrap 로 이동) */
          '<div class="sale-bike-money" id="saleBikeMoney">' +
            '<div class="sale-money-grid" id="saleMoneyGrid">' +
              '<div class="money-col money-col-price" data-col="price">' +
                field({ id: "s_price", key: "price", label: "자전거 금액", labelExtra: '<span class="sale-main-tag" id="sPriceMainTag" hidden> · 1번 자전거</span><span class="sale-goods-only-tag" id="sPriceGoodsOpt" hidden> · 선택 (용품 단독)</span>', money: true, inputmode: "numeric", ph: "0", unit: "원", req: true }) +
                /* v78: 위 줄 잔돈 조정(+1천~초기화) → 아래 줄 큰 금액(+30만~+100만) — v79: 기기에서 바꾼 버튼 목록(mbS) */
                moneyQuickGroupHtml(mbS.step, "s_price", "salePriceStep", "quick-step", "자전거 금액 조정", "자전거 금액", true) +
                moneyQuickGroupHtml(mbS.quick, "s_price", "salePriceQuick", "quick-paid", "자전거 금액 빠른 금액", "자전거 금액", false) +
              "</div>" +
              '<div class="money-col money-col-disc" data-col="disc">' +
                field({ id: "s_disc", key: "disc", label: "할인", labelExtra: '<span class="sale-main-tag" id="sDiscMainTag" hidden> · 1번 자전거</span>', money: true, inputmode: "numeric", ph: "0", unit: "원" }) +
                salePctChips() +
              "</div>" +
              '<div class="sale-sum sale-bike-sum sale-sum-box" id="saleBikeSummary">' +
                '<span class="sale-sum-label">자전거 합계</span>' +
                '<span class="sale-sum-expr" id="saleBikeSumExpr" hidden></span>' +
                '<b class="sale-sum-value" id="saleBikeSum">0원</b>' +
                '<span class="sale-sum-count" id="saleBikeSumCount" hidden></span>' +
              "</div>" +
            "</div>" +
          "</div>" +
          "</div>" +
          '<div class="sale-extra-list" id="saleExtraList"></div>' +
          "</div>" +
          /* v119: 2대 이상일 때 '자전거 합계' 박스가 이 자리(모든 자전거 카드 아래)로 옮겨진다 — 총액 합산 전용 */
          '<div class="sale-bike-total" id="saleBikeTotalWrap" hidden></div>' +
        "</div>" +

        /* v92: 용품 판매 카드 — '+ 자전거 추가' 아래 · 금액 상자 위.
           정비 접수 '처리결과' 와 같은 UX: 고른 용품은 태그 칩(0개면 상자 숨김) + 입력칸 Enter/+ 추가 + 단가 칩.
           "헬멧 100000" → "헬멧 100,000" 자동 콤마, "물병 free" → "물병 FREE"(0원).
           v104: 카드 안쪽 하단에 '용품 합계' 요약 줄 추가 (항목 없으면 0원). */
        /* v105: 용품 판매 카드 2열 — 왼쪽(~73%) 용품 태그·입력·칩 · 오른쪽(27%) 용품 합계 요약 박스(자전거 합계 박스와 수직 정렬). */
        '<div class="sale-goods" id="saleGoodsCard">' +
          '<div class="sale-goods-grid">' +
          '<div class="field wide sale-goods-field"><div class="field-head"><label for="s_goods">용품 판매 <span class="opt">여러 개 · 이름 25000 / free 0원</span></label>' +
            '<button type="button" class="tag-price-btn" data-act="goodsPrices" aria-label="용품 단가 수정">⚙️ 단가 수정</button></div>' +
            '<div class="tag-box" id="s_goods_tags" data-tags="s_goods"></div>' +
            '<div class="inp-wrap tag-input"><input class="inp" id="s_goods" type="text" placeholder="헬멧 100000 · 물병 free" autocomplete="off" />' +
              '<button class="tag-add" type="button" data-act="tagAdd" data-target="s_goods">+ 추가</button></div>' +
            '<div class="chip-row" id="s_goods_presets">' + goodsPresetList().map(function (p) { return presetChipHtml("s_goods", p); }).join("") + "</div>" +
          "</div>" +
          '<div class="sale-sum sale-goods-sum sale-sum-box" id="saleGoodsSummary">' +
            '<span class="sale-sum-label">용품 합계</span>' +
            '<span class="sale-sum-expr" id="saleGoodsSumExpr" hidden></span>' +
            '<b class="sale-sum-value" id="saleGoodsSum">0원</b>' +
          "</div>" +
          "</div>" +
        "</div>" +

        /* v105: 최종 결제 — 왼쪽 '판매가' 라벨을 박스 밖 위로 (입금액 [필수] 라벨과 같은 수평선),
           박스는 입금액 입력칸과 윗선·높이 1:1 일치, '입금 반영 →' 버튼은 박스 바로 아래(입금액 퀵버튼 첫 줄과 같은 높이). */
        '<div class="money-block sale-checkout" id="saleCheckoutCard">' +
          '<div class="sale-card-head sale-checkout-head">' +
            '<span class="sale-card-title">최종 결제</span><span class="opt">자전거 할인 후 + 용품 = 판매가</span>' +
            '<button type="button" class="tag-price-btn money-edit-btn sale-checkout-edit" data-act="moneyBtns" data-kind="sale" aria-label="판매등록 버튼 금액 수정">⚙ 버튼 수정</button>' +
          "</div>" +
          '<div class="sale-check-grid">' +
            '<div class="sale-check-total-col">' +
              '<span class="sale-check-label">판매가</span>' +
              '<div class="sale-check-total">' +
                '<span class="sale-check-valrow"><span class="c-value big" id="saleTotal">0원</span></span>' +
              "</div>" +
              '<div class="sale-check-fillrow"><button type="button" class="calc-fill" data-act="fillPaid" data-target="s_paid" aria-label="결제총액을 입금액에 모두 반영" title="결제총액 전액을 입금액에 넣습니다">입금 반영 →</button>' +
                /* v119: '입금액 0원 · 잔금 0원' 표시를 아래 한 줄에서 판매가 열의 '입금 반영 →' 버튼 오른쪽으로 옮겼다 — 최종 결제 카드가 그만큼 짧아진다 (ID·실시간 갱신 그대로) */
                '<div class="calc sale-check-calc">' +
                  '<span class="calc-i"><span class="c-label">입금액</span><span class="c-value ok" id="salePaid">0원</span></span>' +
                  '<span class="calc-i"><span class="c-label" id="saleRestLabel">잔금</span><span class="c-value ok" id="saleRest">0원</span></span>' +
                "</div>" +
              "</div>" +
            "</div>" +
            '<div class="money-col money-col-paid" data-col="paid">' +
              field({ id: "s_paid", key: "paid", label: "입금액", money: true, inputmode: "numeric", ph: "0", unit: "원", req: true }) +
              /* v78: 입금액도 판매가와 같은 2줄 구조 — 위 +1천~초기화, 아래 +30만~+100만 — v79: mbS */
              moneyQuickGroupHtml(mbS.step, "s_paid", "salePaidStep", "quick-step", "입금액 조정", "입금액", true) +
              moneyQuickGroupHtml(mbS.quick, "s_paid", "salePaidQuick", "quick-paid", "입금액 빠른 금액", "입금액", false) +
            "</div>" +
          "</div>" +
          /* v89/v92: 추가 자전거·용품이 있으면 '1번 N원 + 2번 M원 [+ 용품 G원] = 판매가' 합산 식을 보여 준다 */
          '<p class="calc-note sale-sum-line" id="saleSumLine" hidden></p>' +
          '<p class="calc-note" id="saleTotalNote" hidden></p>' +
        "</div>" +

        '<div class="form-grid form-grid-bottom">' +
          /* v78: 상태·결제수단도 필수 — 새 등록은 '선택'(빈 값)에서 시작(빨강), 고르면 초록. 비어 있어도 저장은 막지 않는다 */
          field({ id: "s_status", key: "status", label: "상태", type: "select", req: true, options: options(SALE_STATUS, "", "선택") }) +
          field({ id: "s_pay", key: "pay", label: "결제수단", type: "select", req: true, options: options(SUG.pay || ["현금", "카드", "계좌이체"], "", "선택") }) +
          field({ id: "s_memo", key: "memo", label: "증정 · 메모", opt: "선택", type: "textarea", ph: "번호키 · 자전거끈 증정" }) +
        "</div>" +
        '<div class="form-foot">' +
          quickCheckStrip("sale") +
          '<div class="form-actions">' +
            '<button class="btn lime" type="submit">판매 저장</button>' +
            '<button class="btn ghost" type="button" data-act="resetSale">비우기</button>' +
          "</div>" +
        "</div>" +
      "</form>" +
        "</div></div>" +
      "</section>" +
      saleInlineSplitHtml() + /* v79: 판매 내역 세로 높이 조절 핸들(데스크톱) */
      saleInlinePanelHtml() +
      "</div>" +
      entrySplitHtml("sale") +
      '<div class="entry-side" id="entrySide">' + entryLinks("sale") + visitPanelHtml("sale") + pendingPanelHtml("sale") + "</div>" +
      "</div></div>";
  }

  /* 판매 내역 — 등록 화면과 분리한 전체 기록 */
  function viewSaleList() {
    return '<div class="view-head">' +
        '<div class="list-view-row">' +
          '<a class="back-link" href="#/sale" data-nav="sale">← 판매 등록</a>' +
          newEntryBtn("sale", "신규 판매등록") +
        "</div></div>" +
      '<section class="card list-card">' +
        '<div class="list-head"><div class="sec-head" style="margin:0"><h2>기록 <span class="muted" id="saleCount"></span></h2></div>' +
          rangePills("sale", pendSaleCount()) +
          '<div class="tools"><div class="row1">' +
            '<div class="search-wrap has-clear"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
              '<input id="saleQ" type="search" placeholder="고객 · 모델 · 카드사 검색" autocomplete="off" value="' + h(UI.sale.q) + '" />' +
              searchClearHtml("saleQ", UI.sale.q) + "</div>" +
            '<select class="select-mini" id="saleStatus">' + options(SALE_STATUS, UI.sale.status, "상태 전체") + "</select>" +
          "</div>" +
          '<div class="row1">' +
            '<select class="select-mini" id="saleBrand">' + options((SUG.brands || []).slice(0, 30), UI.sale.brand, "브랜드 전체") + "</select>" +
          "</div>" +
          '<div class="sorts" id="saleSort">' + sortBtnsHtml("sale", UI.sale.sort, [["new", "최신순"], ["old", "오래된순"], ["amount", "금액 높은순"], ["name", "이름순"]]) + "</div>" +
        "</div>" +
        '<div id="saleList" class="rows"></div>' +
      "</section>" +
      '<div class="page-foot"><a class="btn lime block" href="#/sale" data-nav="sale">+ 신규 판매등록</a></div>';
  }

  function saleRow(r) {
    var st = saleStatus(r);
    var rest = saleRest(r);
    return '<button class="row" type="button" data-act="openSale" data-key="' + h(r.__key) + '">' +
      '<div style="min-width:0"><div class="r-top"><span class="r-name">' + h(r.고객명 || "고객 미기재") + "</span>" + badge(st) + (rest ? '<span class="badge due">잔금 ' + K.man(rest) + "</span>" : "") + "</div>" +
        '<div class="r-meta">' + h([r.수입사, r.모델명].filter(Boolean).join(" ")) + (r.비고 ? " · " + h(r.비고) : "") + "</div></div>" +
      '<div class="r-right"><span class="r-amount num' + (saleAmount(r) ? "" : " zero") + '">' + (saleAmount(r) ? K.won(saleAmount(r)) : "무상") + "</span>" +
        '<span class="r-date">' + h(K.shortDate(r.계약일)) + "</span></div></button>";
  }

  function refreshSaleList() {
    var list = K.search(salesAll(), UI.sale.q, ["고객명", "전화번호", "모델명", "수입사", "내용", "진행메모", "비고"]);
    if (UI.sale.status) list = list.filter(function (r) { return saleStatus(r) === UI.sale.status; });
    if (UI.sale.brand) list = list.filter(function (r) { return r.수입사 === UI.sale.brand; });
    list = filterRange(list, "계약일", UI.sale.range, function (r) { return saleStatus(r) !== "출고완료"; });
    list = K.sortList(list, UI.sale.sort, { date: "계약일", money: "결제총액", name: "고객명" });
    var limit = UI.sale.page * 30, shown = list.slice(0, limit), box = el("saleList");
    if (!box) return;
    box.innerHTML = shown.length
      ? shown.map(saleRow).join("") + (list.length > shown.length
        ? '<div class="more-row"><button type="button" data-act="more" data-scope="sale">' + K.comma(list.length - shown.length) + "건 더 보기</button></div>"
        : "")
      : '<div class="empty"><b>조건에 맞는 판매가 없습니다</b>검색어를 지우거나 새로 등록해 보세요.</div>';
    var cnt = el("saleCount");
    if (cnt) cnt.textContent = K.comma(list.length) + "건";
  }

  /* ---------------------------------------------------------- v78. 판매 등록 화면 왼쪽 아래 '판매 내역' 패널
     #formSale 바로 아래(.entry-formcol)에서 판매 기록을 최신순으로 검색·조회한다.
     검색어는 고객명·전화번호·모델명(수입사 포함)·메모를 바로 거르고, 행을 누르면 상세 모달(openSale)이 열린다.
     목록은 30건씩 보여 주고 내부 스크롤(si-list)로 페이지가 길어지지 않게 한다. */
  var SALE_INLINE_PAGE = 30;
  /* v92: 판매 내역도 정비 내역(rp-sheet)과 같은 접기/펼치기 + 자동 접기 ON/OFF (기본 ON, 이 기기에만 저장)
     전용 설정 키 SET.saleSheetAutoFold — 정비의 SET.repairAutoFold 와 따로 저장된다. */
  function saleAutoFold() { return SET.saleSheetAutoFold !== false; }
  function saleFormFolded() { return UI.sale.form === false; }
  /* 판매 등록 폼 카드·판매 내역 패널의 펼침 상태를 화면에 반영한다 (animate=true 면 부드럽게) */
  function applySaleFold(animate) {
    var card = el("saleFormCard"), sheet = el("saleInline");
    if (card) {
      var folded = UI.sale.form === false;
      card.classList.toggle("is-folded", folded);
      var fbody = $(".rp-formbody", card);
      if (fbody) {
        if (animate && !repairFoldReduce()) { if (folded) foldCloseBox(fbody); else foldOpenBox(fbody); }
        else {
          fbody.style.transition = "none"; fbody.style.maxHeight = folded ? "0px" : "none"; fbody.style.overflow = folded ? "hidden" : "visible";
          if (folded) { fbody.setAttribute("aria-hidden", "true"); try { fbody.inert = true; } catch (e) { } }
          else { fbody.removeAttribute("aria-hidden"); try { fbody.inert = false; } catch (e) { } }
        }
      }
    }
    if (sheet) {
      var open = !!UI.sale.sheet;
      sheet.classList.toggle("open", open);
      /* 정비 내역과 같게: 판매 내역을 펼치면 오른쪽 미진행 판매 패널을 쉬게 한다 */
      var pp = el("pendingPanel");
      if (pp) pp.hidden = open;
      var lay = el("saleLayout");
      if (lay) lay.classList.toggle("is-sheet-open", open);
      var tg = el("saleSheetToggle");
      if (tg) tg.setAttribute("aria-expanded", open ? "true" : "false");
      var st = el("saleSheetState");
      if (st) st.textContent = open ? "접기 ▴" : "펼치기 ▾";
      var sbody = el("saleSheetBody");
      if (sbody) {
        if (animate && !repairFoldReduce()) { if (open) foldOpenBox(sbody); else foldCloseBox(sbody); }
        else {
          sbody.style.transition = "none"; sbody.style.maxHeight = open ? "none" : "0px"; sbody.style.overflow = open ? "visible" : "hidden";
          if (open) { sbody.removeAttribute("aria-hidden"); try { sbody.inert = false; } catch (e) { } }
          else { sbody.setAttribute("aria-hidden", "true"); try { sbody.inert = true; } catch (e) { } }
        }
      }
    }
  }
  function saleInlinePanelHtml() {
    var open = !!UI.sale.sheet;
    var auto = saleAutoFold();
    return '<section class="card rp-sheet sale-inline' + (open ? " open" : "") + '" id="saleInline" aria-label="판매 내역">' +
      '<div class="rp-sheetbar sale-sheetbar">' +
        '<button type="button" class="rp-sheet-toggle" id="saleSheetToggle" data-act="saleSheet" aria-expanded="' + (open ? "true" : "false") + '" aria-controls="saleSheetBody" title="판매 내역을 ' + (open ? "접습니다" : "펼칩니다") + '">' +
          '<span class="rp-sheet-ic" aria-hidden="true">🧾</span>' +
          '<span class="rp-sheet-t">판매 내역</span>' +
          '<b class="rp-sheet-n num" id="saleInlineCount">' + K.comma(salesAll().length) + '</b><span class="rp-sheet-unit">건</span>' +
          '<span class="rp-sheet-state" id="saleSheetState">' + (open ? "접기 ▴" : "펼치기 ▾") + "</span>" +
        "</button>" +
        '<button type="button" class="rp-auto' + (auto ? " on" : "") + '" id="saleAutoBtn" data-act="saleAuto" aria-pressed="' + (auto ? "true" : "false") + '" title="판매 내역을 펼치면 판매 등록 폼을 자동으로 접습니다">' +
          '<span class="rp-auto-l">자동 접기</span><b>' + (auto ? "ON" : "OFF") + "</b>" +
        "</button>" +
        '<a class="si-all" href="#/sale-list" data-nav="sale-list">전체 보기 →</a>' +
      "</div>" +
      '<div class="rp-sheetbody" id="saleSheetBody"' + (open ? "" : ' aria-hidden="true" inert') + '><div class="rp-sheetinner sale-inlineinner">' +
        '<div class="si-tools">' +
          '<div class="search-wrap si-search"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
            '<input id="saleInlineQ" type="search" placeholder="고객명 · 전화번호 · 모델명 · 브랜드 · 메모 검색" autocomplete="off" value="' + h(UI.saleInline.q || "") + '" /></div>' +
        '</div>' +
        '<p class="si-status" id="saleInlineStatus"></p>' +
        '<div class="si-list" id="saleInlineList"></div>' +
      "</div></div>" +
    '</section>';
  }
  function saleInlineRows() {
    var list = salesAll();
    var q = String(UI.saleInline.q || "").trim();
    if (q) list = K.search(list, q, ["고객명", "전화번호", "모델명", "수입사", "내용", "진행메모", "비고"]);
    /* 최신순 — 계약일 내림차순 → 시각·시트 행(_row) 내림차순 → 이 기기에서 방금 저장한 기록이 맨 위 */
    return K.sortList(list, "new", { date: "계약일", money: "결제총액", name: "고객명" });
  }
  function saleInlineRowHtml(r) {
    var st = saleStatus(r);
    var amt = saleAmount(r);
    var bike = [r.수입사, r.모델명].filter(Boolean).join(" ").trim();
    return '<button class="sil-row" type="button" data-act="openSale" data-key="' + h(r.__key) + '">' +
      '<span class="sil-top"><b class="sil-name">' + h(r.고객명 || "고객 미기재") + "</b>" + badge(st) + "</span>" +
      '<b class="sil-amt num' + (amt ? "" : " zero") + '">' + (amt ? K.won(amt) : "무상") + "</b>" +
      '<span class="sil-meta">' + h(bike || "모델 미기재") + "</span>" +
      '<span class="sil-date num">' + h(K.shortDate(r.계약일)) + "</span></button>";
  }
  function refreshSaleInline() {
    var box = el("saleInlineList");
    if (!box) return;
    var list = saleInlineRows();
    var shown = list.slice(0, (UI.saleInline.page || 1) * SALE_INLINE_PAGE);
    var q = String(UI.saleInline.q || "").trim();
    box.innerHTML = shown.length
      ? shown.map(saleInlineRowHtml).join("") + (list.length > shown.length
        ? '<div class="sil-more-row"><button type="button" class="sil-more" data-act="saleInlineMore">' + K.comma(list.length - shown.length) + "건 더 보기</button></div>"
        : "")
      : '<p class="sil-empty">' + (q ? "검색 결과가 없습니다 · 다른 말로 찾아보세요" : "판매 내역이 없습니다") + "</p>";
    var cnt = el("saleInlineCount");
    if (cnt) cnt.textContent = K.comma(list.length);
    var st = el("saleInlineStatus");
    if (st) {
      st.innerHTML = (q ? "검색 결과 <b>" + K.comma(list.length) + "건</b>" : "전체 <b>" + K.comma(list.length) + "건</b>") +
        (list.length ? "<span> · 최근 " + K.comma(shown.length) + "건 표시</span>" : "") +
        (q ? ' · <span>“' + h(q) + '”</span>' : "");
    }
  }

  /* ---------------------------------------------------------- v79. 판매 등록 폼 ↔ 판매 내역 세로 높이 조절
     #formSale 바로 아래 · #saleInline 위의 가로 핸들(#saleInlineSplit)을 위/아래로 끌면
     #saleInline 의 --sale-inline-h(목록 높이)가 140 ~ 680px(기본 300px) 안에서 실시간으로 바뀐다.
     놓는 순간 localStorage(ymbike.ops.saleInlineH.v1)에 저장 · 더블클릭/Enter/Home 이면 기본값. */
  var SALE_INLINE_H_KEY = "ymbike.ops.saleInlineH.v1";
  var SALE_INLINE_H_NOW = null;
  function saleInlineEl() { return el("saleInline"); }
  function storedSaleInlineH() {
    try { return K.saleInlineStoredH(localStorage.getItem(SALE_INLINE_H_KEY)); } catch (e) { return null; }
  }
  function saleInlineSplitHtml() {
    var def = K.SALE_INLINE_H_DEF || 300, mn = K.SALE_INLINE_H_MIN || 140, mx = K.SALE_INLINE_H_MAX || 680;
    return '<div class="sale-inline-split" id="saleInlineSplit" role="separator" aria-orientation="horizontal" ' +
      'aria-label="판매 등록 폼과 판매 내역 높이 조절" aria-valuemin="' + mn + '" aria-valuemax="' + mx + '" aria-valuenow="' + def + '" ' +
      'tabindex="0" title="위아래 드래그로 판매 내역 높이 조절 · 더블클릭 기본값">' +
      '<span class="sale-inline-split-grip" aria-hidden="true"></span></div>';
  }
  function paintSaleInlineSplitAria() {
    var sp = el("saleInlineSplit");
    if (!sp) return;
    var v = SALE_INLINE_H_NOW != null ? SALE_INLINE_H_NOW : (storedSaleInlineH() != null ? storedSaleInlineH() : (K.SALE_INLINE_H_DEF || 300));
    sp.setAttribute("aria-valuenow", String(v));
    sp.setAttribute("aria-valuetext", "판매 내역 높이 " + v + "px");
  }
  function setSaleInlineH(h) {
    var v = K.saleInlineClampH(h);
    SALE_INLINE_H_NOW = v;
    var box = saleInlineEl();
    if (box) {
      if (box.classList) box.classList.add("has-h");
      if (box.style && box.style.setProperty) box.style.setProperty("--sale-inline-h", v + "px");
    }
    paintSaleInlineSplitAria();
    return v;
  }
  function resetSaleInlineH() {
    var box = saleInlineEl();
    if (box) {
      if (box.classList) box.classList.remove("has-h");
      if (box.style && box.style.removeProperty) box.style.removeProperty("--sale-inline-h");
    }
    try { localStorage.removeItem(SALE_INLINE_H_KEY); } catch (e) { }
    SALE_INLINE_H_NOW = K.SALE_INLINE_H_DEF || 300;
    paintSaleInlineSplitAria();
    return SALE_INLINE_H_NOW;
  }
  function applyStoredSaleInlineH() {
    var saved = storedSaleInlineH();
    if (saved == null) { SALE_INLINE_H_NOW = null; paintSaleInlineSplitAria(); return; }
    setSaleInlineH(saved);
  }
  function bindSaleInlineSplit() {
    var sp = el("saleInlineSplit"), box = saleInlineEl();
    if (!sp || !box) return;
    applyStoredSaleInlineH();
    var drag = { on: false, id: null, y0: 0, h0: 0 };
    function hNow() {
      if (SALE_INLINE_H_NOW != null) return SALE_INLINE_H_NOW;
      var list = el("saleInlineList");
      if (list && list.getBoundingClientRect) {
        var r = list.getBoundingClientRect();
        if (r && r.height) return Math.round(r.height);
      }
      return K.SALE_INLINE_H_DEF || 300;
    }
    sp.addEventListener("pointerdown", function (e) {
      if (e.button != null && e.button !== 0) return;
      if (e.preventDefault) e.preventDefault();
      drag.on = true;
      drag.id = e.pointerId;
      drag.y0 = e.clientY || 0;
      drag.h0 = hNow();
      try { if (sp.focus) sp.focus({ preventScroll: true }); } catch (err) { }
      try { if (sp.setPointerCapture && e.pointerId != null) sp.setPointerCapture(e.pointerId); } catch (err) { }
      if (sp.classList) sp.classList.add("dragging");
      if (document.body && document.body.classList) document.body.classList.add("is-resizing-inline");
    });
    sp.addEventListener("pointermove", function (e) {
      if (!drag.on) return;
      if (drag.id != null && e.pointerId != null && e.pointerId !== drag.id) return;
      if (e.preventDefault) e.preventDefault();
      /* 아래로 끌면 판매 내역이 커지고, 위로 끌면 작아진다 — 140 ~ 680px 로 잠근다 */
      setSaleInlineH(drag.h0 + ((e.clientY || 0) - drag.y0));
    });
    function endDrag(e) {
      if (!drag.on) return;
      drag.on = false;
      if (sp.classList) sp.classList.remove("dragging");
      if (document.body && document.body.classList) document.body.classList.remove("is-resizing-inline");
      try {
        if (e && e.pointerId != null && sp.releasePointerCapture && sp.hasPointerCapture && sp.hasPointerCapture(e.pointerId)) sp.releasePointerCapture(e.pointerId);
      } catch (err) { }
      drag.id = null;
      var v = setSaleInlineH(hNow());
      try { localStorage.setItem(SALE_INLINE_H_KEY, String(v)); } catch (err) { }
      if (window.getSelection) { try { window.getSelection().removeAllRanges(); } catch (err) { } }
    }
    sp.addEventListener("pointerup", endDrag);
    sp.addEventListener("pointercancel", endDrag);
    sp.addEventListener("lostpointercapture", function (e) { if (drag.on) endDrag(e); });
    sp.addEventListener("dblclick", function (e) {
      if (e.preventDefault) e.preventDefault();
      resetSaleInlineH();
      toast("판매 내역 높이를 기본값으로 되돌렸습니다");
    });
    /* 키보드: ↑/↓ 24px 씩, Enter·Home 이면 기본값 */
    sp.addEventListener("keydown", function (e) {
      var k = e.key;
      if (k !== "ArrowUp" && k !== "ArrowDown" && k !== "Home" && k !== "Enter") return;
      if (e.preventDefault) e.preventDefault();
      if (k === "Home" || k === "Enter") { resetSaleInlineH(); return; }
      var v = setSaleInlineH(hNow() + (k === "ArrowDown" ? 24 : -24));
      try { localStorage.setItem(SALE_INLINE_H_KEY, String(v)); } catch (err) { }
    });
  }

  /* 주소 해시의 쿼리 — #/sale?brand=스마트&model=테트라&size=M&color=검정&price=350000
     (판매 상담 앱의 '바로 판매등록' 버튼이 넘겨 주는 값) */
  function hashParams() {
    var raw = String(location.hash || "");
    var i = raw.indexOf("?");
    if (i < 0) return {};
    var out = {};
    raw.slice(i + 1).split("&").forEach(function (kv) {
      if (!kv) return;
      var p = kv.split("=");
      var k = decodeURIComponent(p[0] || "");
      var v = decodeURIComponent((p[1] || "").replace(/\+/g, " "));
      if (k) out[k] = v;
    });
    return out;
  }
  /* 상담 앱에서 넘어온 브랜드·모델·사이즈·색상·가격을 판매 폼에 채운다 */
  function applySaleLink(q, form) {
    var brand = el("s_brand"), model = el("s_model"), size = el("s_size"), memo = el("s_memo");
    if (!model || !q) return false;
    var got = false;
    if (q.brand && brand && !brand.value) { brand.value = q.brand; got = true; }
    if (q.model) { model.value = q.model; got = true; }
    if (q.size && size && !size.value) size.value = q.size;
    if (q.color && memo) memo.value = [memo.value, "색상 " + q.color].filter(Boolean).join(" · ");
    var price = K.num(q.price);
    if (price) { setMoney("s_price", price); got = true; }
    else if (q.model) {
      var mv = saleSizeMatchFor(q.model, brand ? brand.value : "", size ? size.value : "");
      var st = invStockOf(q.model);
      if (mv && mv.price > 0) { if (!numOf("s_price")) setMoney("s_price", mv.price); }
      else if (st && st.row) {
        if (!brand.value) brand.value = st.row.제조사 || "";
        if (!numOf("s_price") && K.num(st.row.권장소비자가격)) setMoney("s_price", st.row.권장소비자가격);
      }
    }
    saleSyncMainState();
    if (q.model && invMap()[q.model]) saleAutoLocMain(q.model, brand ? brand.value : "", size ? size.value : "");
    paintSaleStock((q.model || "").trim());
    recalc(form);
    paintQuickCheck(form);
    /* 주소의 쿼리는 한 번만 쓰이게 지운다 (새로고침·뒤로가기에서 또 채우지 않도록) */
    try { history.replaceState(null, "", "#/sale"); } catch (e) { }
    if (got) toast("판매 상담에서 넘어온 정보를 채웠습니다" + (q.model ? " · " + q.model : ""));
    return got;
  }

  function bindSaleForm() {
    var form = el("formSale");
    if (!form) return;
    UI.salePct = null; /* 새 화면은 % 칩 없이 시작 (수정 모드는 저장된 할인 금액 그대로) */
    SALE_EXTRA = []; /* v84: 새 화면은 1번 자전거 한 대로 시작 (수정 모드에도 추가 행 없음) */
    SALE_MAIN_SIZE = { modelKey: "", rowKey: "", manualLoc: false };
    if (!(EDIT && EDIT.kind === "sale") && el("s_deductLoc")) el("s_deductLoc").value = NO_DEDUCT;
    paintSaleExtra();
    paintGoodsTags(); /* v92: 용품 판매 태그 칸·단가 칩을 지금 상태로 그린다 (용품 0개면 태그 상자 숨김) */
    paintGoodsPresets();
    var cust = el("s_cust"), phone = el("s_phone"), brand = el("s_brand"), model = el("s_model"), size = el("s_size");
    suggest(cust, customerList, { onPick: function (it) { if (it && it.phone) phone.value = it.phone; } });
    suggest(brand, brandList);
    suggest(model, invModelList, {
      onPick: function (it, label) { saleApplyModelMain(label, { force: true }); }
    });
    /* v85: 사이즈·규격 드롭다운 — 같은 모델의 사이즈와 가격·재고를 보여 주고 고르면 그 사이즈 가격·층별 재고로 갱신 */
    suggest(size, function (q) {
      var bv = brand ? brand.value : "";
      return saleSizeSuggestList(model.value.trim(), bv, q);
    }, {
      onPick: function (item, label) { size.value = label; saleApplySizeMain(label, {}); }
    });
    phone.addEventListener("input", function () { phone.value = K.phone(phone.value); });
    model.addEventListener("input", function () {
      var val = model.value.trim();
      if (invMap()[val]) saleApplyModelMain(val, {});
      else {
        /* 재고 목록에 없는 모델로 바뀌면 앞 모델의 금액이 남지 않게 비우고, 출고 층은 차감 안 함으로 */
        if (SALE_MAIN_SIZE.modelKey) {
          setMoney("s_price", 0);
          SALE_MAIN_SIZE.manualLoc = false;
          if (el("s_deductLoc")) el("s_deductLoc").value = NO_DEDUCT;
        }
        SALE_MAIN_SIZE.modelKey = ""; SALE_MAIN_SIZE.rowKey = "";
        paintSaleStock(val);
        recalc(form);
      }
    });
    model.addEventListener("change", function () {
      var val = model.value.trim();
      if (invMap()[val]) saleApplyModelMain(val, {});
    });
    brand.addEventListener("change", function () {
      var val = model.value.trim();
      if (invMap()[val]) saleApplyModelMain(val, { recheck: true });
    });
    size.addEventListener("input", function () {
      var mval = model.value.trim();
      if (saleSizeMatchFor(mval, brand.value, size.value)) saleApplySizeMain(size.value, {});
      else { SALE_MAIN_SIZE.rowKey = ""; paintSaleStock(mval); }
    });
    size.addEventListener("change", function () {
      if (model.value.trim()) saleApplySizeMain(size.value, {});
    });
    bindEnterKeyGuard(form, ["s_goods"]); /* v92: 용품 판매 입력칸 Enter → 용품 태그 추가 (사입 방지) */
    if (el("s_deductLoc")) el("s_deductLoc").addEventListener("change", function () {
      SALE_MAIN_SIZE.manualLoc = true;
      paintSaleStock(model.value.trim());
    });
    if (!(EDIT && EDIT.kind === "sale")) {
      paintConsentChips("sale");
      var cc = sheetConn();
      if (!consentFull && !consentBusy && cc.url && cc.token && !(BASE.consent || []).length) ensureConsent();
    }
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      saveSale(form, { cust: cust, phone: phone, brand: brand, model: model, size: size });
    });
    form.addEventListener("reset", function () {
      setTimeout(function () {
        UI.salePct = null;
        SALE_MAIN_SIZE = { modelKey: "", rowKey: "", manualLoc: false };
        recalc(form);
        UI.lastMoney = null;
        paintSaleStock("");
        refreshVisitPanel("sale");
      }, 0);
    });
    /* 수정 모드 — 등록된 판매 기록을 폼에 그대로 채워 넣는다 */
    if (EDIT && EDIT.kind === "sale") {
      var cur = findRecord("sale", EDIT.key);
      if (cur) {
        el("s_date").value = cur.계약일 || "";
        el("s_due").value = cur.예정일 || "";
        cust.value = cur.고객명 || "";
        phone.value = cur.전화번호 || "";
        brand.value = cur.수입사 || "";
        var sz = String(cur.사이즈 || "").trim();
        var md = String(cur.모델명 || "");
        if (md === SALE_GOODS_MODEL) md = ""; /* v128: 용품 단독 판매 기록은 모델명 칸을 비워서 연다 */
        if (sz && md.slice(-(sz.length + 1)) === " " + sz) md = md.slice(0, -(sz.length + 1));
        model.value = md;
        el("s_size").value = sz;
        el("s_qty").value = String(Math.max(1, K.num(cur.수량) || 1));
        var dsc = K.num(cur.할인);
        /* v102: 용품 판매 기록(진행메모 '자전거 390,000 / 헬멧 2개 60,000')은 용품 줄을 태그로 되살리고
           판매가 칸에는 자전거 금액만 채운다 — 합산 금액(판매가)을 자전거 판매가 칸에 넣지 않는다. */
        var gsplit = K.saleMemoGoodsSplit(cur.진행메모);
        var goodsBlock = gsplit.bikePrice !== null;
        SALE_GOODS = goodsBlock ? gsplit.tags.slice() : [];
        paintGoodsTags();
        var price0 = goodsBlock ? gsplit.bikePrice : ((cur.판매가 != null && cur.판매가 !== "") ? K.num(cur.판매가) : (K.num(cur.결제총액) + dsc));
        setMoney("s_price", price0);
        setMoney("s_disc", dsc);
        setMoney("s_paid", K.num(cur.입금액));
        setSelectValue(el("s_status"), saleStatus(cur));
        var sNoteRaw = String(cur.비고 || "").trim();
        var sPm = payMemoSplit(sNoteRaw);
        setSelectValue(el("s_pay"), sPm.pay || cur.결제수단 || DEF.pay || "현금");
        var sMemoRaw = String(cur.진행메모 || "").trim();
        /* v102: 진행메모가 용품 줄·재고 기록만이면 메모 칸은 비고의 메모로 채운다 */
        var stockOnly = !goodsBlock && gsplit.rest.length > 0 && gsplit.rest.every(K.saleStockNoteLine);
        var sMemoBase = (goodsBlock || stockOnly) ? "" : sMemoRaw;
        el("s_memo").value = sPm.pay ? (sMemoBase || sPm.memo || "") : (sMemoBase || sNoteRaw || "");
        var locField = el("s_deductLoc") && el("s_deductLoc").closest ? el("s_deductLoc").closest(".sale-loc-field") : null;
        if (locField) locField.style.display = "none";
        saleSyncMainState();
        paintSaleStock(md);
        recalc(form);
        setPageTitle("판매 수정");
        var ss = $('button[type="submit"]', form); if (ss) ss.textContent = "수정 저장";
        var sc = $('[data-act="resetSale"]', form); if (sc) { sc.setAttribute("data-act", "cancelEdit"); sc.textContent = "취소"; }
      }
    }
    /* 동의서에서 넘어온 고객 정보 채우기 (판매 수정 모드가 아닐 때만) */
    if (!(EDIT && EDIT.kind === "sale") && (PREFILL.cust || PREFILL.phone || PREFILL.memo || PREFILL.brand)) {
      if (PREFILL.cust) cust.value = PREFILL.cust;
      if (PREFILL.phone) phone.value = K.phone(PREFILL.phone);
      if (PREFILL.memo) el("s_memo").value = PREFILL.memo;
      if (PREFILL.brand) brand.value = PREFILL.brand;
      PREFILL.cust = ""; PREFILL.phone = ""; PREFILL.memo = ""; PREFILL.brand = "";
    }
    if (PREFILL.model) {
      var pm = PREFILL.model;
      PREFILL.model = "";
      model.value = pm;
      var st = invStockOf(pm);
      if (st) {
        brand.value = (st.row && st.row.제조사) || "";
        if (!numOf("s_price") && st.row && K.num(st.row.권장소비자가격)) setMoney("s_price", st.row.권장소비자가격);
        saleSyncMainState();
        saleAutoLocMain(pm, brand.value, size.value);
        recalc(form);
      }
      paintSaleStock(pm);
    }
    /* 판매 상담 앱 → '바로 판매등록' 링크(#/sale?brand=…&model=…)로 들어왔을 때 */
    if (!(EDIT && EDIT.kind === "sale")) {
      var hq = hashParams();
      if (hq && (hq.model || hq.brand || hq.price)) applySaleLink(hq, form);
    }
    bindVisitPanel("sale");
    paintQuickCheck(form);
    /* v78: 왼쪽 아래 '판매 내역' 패널 — 검색 입력은 바로 거른다(110ms 디바운스) */
    var siQ = el("saleInlineQ");
    if (siQ) {
      var siTimer;
      siQ.addEventListener("input", function () {
        clearTimeout(siTimer);
        siTimer = setTimeout(function () { UI.saleInline.q = siQ.value; UI.saleInline.page = 1; refreshSaleInline(); }, 110);
      });
    }
    refreshSaleInline();
  }

  function bindSaleList() {
    var q = el("saleQ");
    if (!q) return;
    /* v120: render 로 다시 그린 화면에서도 입력칸·필터가 검색 상태(UI.sale.*)와 100% 같도록 맞춘다 */
    q.value = UI.sale.q || "";
    paintSearchClear("saleQClear", UI.sale.q);
    setSelectValue(el("saleStatus"), UI.sale.status || "");
    setSelectValue(el("saleBrand"), UI.sale.brand || "");
    var timer;
    q.addEventListener("input", function () {
      paintSearchClear("saleQClear", q.value);
      clearTimeout(timer);
      timer = setTimeout(function () { UI.sale.q = q.value; UI.sale.page = 1; refreshSaleList(); }, 110);
    });
    el("saleStatus").addEventListener("change", function (e) { UI.sale.status = e.target.value; UI.sale.page = 1; refreshSaleList(); });
    el("saleBrand").addEventListener("change", function (e) { UI.sale.brand = e.target.value; UI.sale.page = 1; refreshSaleList(); });
    refreshSaleList();
  }

  function paintSaleStock(label) {
    var hint = el("saleStockHint");
    if (!hint) return;
    var brandVal = (el("s_brand") || {}).value || "";
    var sizeVal = (el("s_size") || {}).value || "";
    if (!label) {
      hint.textContent = "";
      paintSaleSizeChips("main", "", "", "", "");
      return;
    }
    var st = invStockOf(label);
    var variants = saleSizeVariantsFor(label, brandVal);
    paintSaleSizeChips("main", "", label, brandVal, sizeVal);
    if (!st) {
      hint.innerHTML = '<span class="muted">재고 목록에 없는 모델입니다 — 재고 차감 없이 판매만 기록됩니다.</span>';
      return;
    }
    var m = saleSizeMatchFor(label, brandVal, sizeVal);
    var multi = variants.length >= 2;
    if (m) {
      var mp = LOCS.filter(function (l) { return m.byLoc[l]; }).map(function (l) { return l + " " + m.byLoc[l]; });
      hint.innerHTML = "사이즈 <b class='lime'>" + h(m.size) + "</b> · 보유 <b class='lime'>" + m.total + "대</b> " +
        (mp.length ? "· " + mp.join(" · ") : "· 재고 없음") +
        (m.price ? " · 권장가 " + K.won(m.price) : ' · <span class="size-missing">가격 미입력</span>') +
        (multi ? ' · <span class="size-count">사이즈 선택 (' + variants.length + '종)</span>' : "");
      return;
    }
    var parts = LOCS.filter(function (l) { return st.byLoc[l]; }).map(function (l) { return l + " " + st.byLoc[l]; });
    hint.innerHTML = "보유 <b class='lime'>" + st.total + "대</b> " + (parts.length ? "· " + parts.join(" · ") : "· 재고 없음") +
      (st.row && st.row.권장소비자가격 ? " · 권장가 " + K.won(st.row.권장소비자가격) : "") +
      (multi ? ' · <span class="size-count">사이즈 선택 (' + variants.length + '종) — 위에서 고르세요</span>' : "");
  }

  function saveSale(form, f) {
    /* v128: 용품 입력칸에 적고 Enter/추가를 누르지 않은 글도 저장할 때 태그로 합친다 */
    var gInp = el("s_goods");
    if (gInp && String(gInp.value || "").trim()) { addGoodsTags(gInp.value); gInp.value = ""; }
    var model = f.model.value.trim();
    var brandVal = f.brand.value.trim();
    var bikePriceNow = numOf("s_price");
    var hasGoodsNow = saleHasGoodsNow();
    /* v128: 자전거·용품이 둘 다 비었을 때만 막는다 — 용품 단독 판매는 자전거 칸을 비워도 저장된다 */
    if (!hasGoodsNow && !brandVal && !model && !(bikePriceNow > 0)) {
      toast("자전거 또는 용품 중 하나 이상 입력해 주세요.", true);
      f.model.focus();
      return;
    }
    /* v128: 용품이 있으면 모델명·자전거 금액(0원) 필수 해제. 자전거 금액 > 0 인데 모델명이 비었거나
       용품이 없는 일반 자전거 판매는 기존처럼 모델명을 요구한다. */
    if ((!hasGoodsNow || bikePriceNow > 0) && !model) {
      toast("모델명을 골라 주세요", true);
      f.model.focus();
      return;
    }
    var qty = Math.max(1, K.num(el("s_qty").value) || 1);
    /* v102: 수정 저장은 saveSaleEdit 안에서 용품 합계까지 더한 saleBatchPlan 으로 다시 계산한다 */
    if (EDIT && EDIT.kind === "sale") { saveSaleEdit(form, f, model, qty); return; }

    /* v84: 추가 자전거 행 검사 — 값이 있는 행만 저장 대상. 빠진 필수값이 있으면 몇 번 자전거인지 알려 주고 막는다 */
    var extras = [];
    for (var ei = 0; ei < SALE_EXTRA.length; ei++) {
      var xit = SALE_EXTRA[ei];
      if (saleExtraIsEmpty(xit)) continue;
      var xnum = ei + 2;
      if (!String(xit.model || "").trim()) {
        toast(xnum + "번 자전거 모델명을 넣어 주세요", true);
        var xm = el("sx_model_" + xit.id); if (xm && xm.focus) { try { xm.focus(); } catch (e) { } }
        return;
      }
      if (!String(xit.brand || "").trim()) {
        toast(xnum + "번 자전거 수입사·브랜드를 넣어 주세요", true);
        var xb = el("sx_brand_" + xit.id); if (xb && xb.focus) { try { xb.focus(); } catch (e) { } }
        return;
      }
      if (!K.digits(xit.price)) {
        toast(xnum + "번 자전거 판매가를 넣어 주세요", true);
        var xp = el("sx_price_" + xit.id); if (xp && xp.focus) { try { xp.focus(); } catch (e) { } }
        return;
      }
      extras.push({ it: xit, n: xnum });
    }

    /* 공통 정보 + 자전거별 금액 — 1번 자전거(기본 칸) 뒤에 추가 행을 순서대로 */
    /* v128: 용품 단독 판매 — 수입사·브랜드와 모델명이 모두 비면 재고 차감 없이 모델명에 (용품판매) */
    var goodsOnlyRow = hasGoodsNow && !brandVal && !model;
    var mainLoc = (el("s_deductLoc") || {}).value || NO_DEDUCT;
    var items = [{
      key: "main", brand: (goodsOnlyRow ? "" : brandVal), model: (goodsOnlyRow ? SALE_GOODS_MODEL : model), size: (goodsOnlyRow ? "" : f.size.value.trim()),
      qty: qty, price: K.num(el("s_price").value), disc: K.num(el("s_disc").value),
      deduct: goodsOnlyRow ? false : saleLocActive(mainLoc), loc: goodsOnlyRow ? NO_DEDUCT : mainLoc, num: 1, goodsOnly: goodsOnlyRow
    }];
    extras.forEach(function (x) {
      items.push({
        key: x.it.id, id: x.it.id, num: x.n,
        brand: String(x.it.brand || "").trim(), model: String(x.it.model || "").trim(), size: String(x.it.size || "").trim(),
        qty: saleQtyOf(x.it.qty), price: K.num(x.it.price), disc: K.num(x.it.disc),
        deduct: saleLocActive(x.it.loc), loc: x.it.loc || NO_DEDUCT
      });
    });
    /* v128: 자전거 모델이 없는 줄(용품 단독 포함)은 재고를 차감하지 않는다 */
    items.forEach(function (it) { if (!String(it.model || "").trim() || it.model === SALE_GOODS_MODEL) { it.deduct = false; it.loc = NO_DEDUCT; } });
    var n = items.length;
    var paidTotal = numOf("s_paid");
    /* v92: 용품 판매 — 유상 용품 합계(free/FREE 는 0원)는 1번 자전거 줄의 결제총액·판매가에 더한다.
       진행메모에는 '자전거 {1번 자전거 판매가}' + 용품 줄들만 적고, 증정·메모는 비고에만 넣는다. */
    var goodsSum = saleGoodsTotalNow();
    var goodsTags = SALE_GOODS.slice();
    var mainBikePrice = items[0].price;
    var plan = K.saleBatchPlan(items.map(function (it, ix) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: ix === 0 ? goodsSum : 0 }; }), paidTotal);
    var now = Date.now();
    var saleMemo = el("s_memo").value.trim();
    var salePay = el("s_pay").value;
    var saleStatusVal = el("s_status").value || DEF.saleStatus || "계약완료"; /* v78: 상태 미선택(빈 값)이면 기본 상태로 저장 */
    var saleDate = el("s_date").value || K.today();
    var saleDue = el("s_due").value || K.today();
    var saleCust = f.cust.value.trim();
    var salePhone = f.phone.value.trim();
    var recs = [], stockNotes = [];
    for (var i = 0; i < n; i++) {
      var it = items[i], ln = plan.lines[i];
      var rec = {
        id: uid("s"),
        _ts: now - i, /* 1번 자전거가 목록 맨 위(가장 최근) */
        계약일: saleDate,
        예정일: saleDue,
        구분: K.statusToSheet("sale", saleStatusVal),
        수입사: it.brand,
        내용: "판매",
        모델명: it.model + (it.size ? " " + it.size : ""),
        사이즈: it.size,
        수량: it.qty,
        진행메모: K.goodsProgressMemo(mainBikePrice, (i === 0 ? goodsTags : []), SET.goodsPrices, ""),
        고객명: saleCust,
        전화번호: salePhone,
        판매가: it.price + (i === 0 ? goodsSum : 0),
        할인: ln.discount,
        결제총액: ln.total,
        입금액: ln.paid,
        잔금: ln.rest,
        상태: saleStatusVal,
        결제수단: salePay,
        비고: payMemoText(salePay, saleMemo), /* v60: 결제수단 + 메모를 비고 한 칸에 */
        synced: false
      };
      rec.__key = rec.id;
      /* v84: 2건 이상 묶음 저장이면 각 행 메모 끝에 [묶음 i/N] — 같은 주문임을 시트에서 알아보게 */
      if (n > 1) rec.비고 = payMemoText(salePay, K.saleGroupMemo(saleMemo, i, n));
      /* v85: 출고 층이 '차감 안 함'이 아니면 그 층에서 수량만큼 차감 (사이즈 일치 행 우선) */
      var note = "";
      if (it.deduct) note = deductSaleStock(it.model, it.loc, saleCust, n > 1 ? it.num + "번 자전거" : "", it.brand, it.size, it.qty);
      if (note) {
        rec.진행메모 = rec.진행메모 ? rec.진행메모 + "\n" + note : note;
        if (stockNotes.indexOf(note) < 0) stockNotes.push(note);
      }
      recs.push(rec);
    }
    /* 1번 자전거가 앞에 오도록 거꾸로 unshift — 시트에도 1번 → N번 순으로 붙는다 */
    for (var ri = recs.length - 1; ri >= 0; ri--) S.sales.unshift(recs[ri]);
    saveData();
    form.reset();
    SALE_EXTRA = [];
    SALE_GOODS = []; /* v92: 저장하면 고른 용품 태그도 비운다 */
    SALE_MAIN_SIZE = { modelKey: "", rowKey: "", manualLoc: false };
    paintSaleExtra();
    paintGoodsTags();
    recalc(form);
    UI.lastMoney = null;
    paintSaleStock("");
    setCnt("sale", salesAll().length);
    updateSync();
    UI.sale.q = ""; UI.sale.status = ""; UI.sale.brand = ""; UI.sale.page = 1;
    go("sale-list"); /* 저장하면 바로 판매 내역으로 */
    var noteTxt = stockNotes.length ? " · " + stockNotes.join(", ") : "";
    var saveMsg = n > 1
      ? n + "건 판매 저장 완료 · " + K.won(plan.total) + (plan.rest ? " (잔금 " + K.won(plan.rest) + ")" : "") + noteTxt
      : "1건 판매 저장 완료 · " + K.won(recs[0].결제총액) + (recs[0].잔금 ? " (잔금 " + K.won(recs[0].잔금) + ")" : "") + noteTxt;
    autoPushPending(saveMsg);
  }

  function saveSaleEdit(form, f, model, qty) {
    var rec = findRecord("sale", EDIT.key);
    if (!rec) { EDIT = null; toast("수정할 기록을 찾지 못했습니다", true); go("sale-list"); return; }
    var size = f.size.value.trim();
    var memo = el("s_memo").value.trim();
    var status = el("s_status").value || DEF.saleStatus || "계약완료"; /* v78: 상태 미선택(빈 값)이면 기본 상태로 저장 */
    var brandVal = f.brand.value.trim();
    var goodsNow = saleHasGoodsNow();
    /* v128: 용품 단독 판매(수입사·모델명 모두 비움 + 용품 있음)는 모델명에 (용품판매) */
    var goodsOnlyRow = goodsNow && !brandVal && !model;
    var fullModel = goodsOnlyRow ? SALE_GOODS_MODEL : (model + (size ? " " + size : ""));
    var sizeOut = goodsOnlyRow ? "" : size;
    var pay = el("s_pay").value;
    var orig = EDIT.orig || rec;
    var origMemo = String(orig.진행메모 || "").trim();
    var origNote = String(orig.비고 || "").trim();
    /* v102: 수정 저장에서도 용품 판매 합계를 1번 자전거 금액에 더한다 — 새 판매 등록(submitSale)과 같은 규칙.
       결제총액 = 자전거 판매가×수량 − 할인 + 용품 합계, 입금액·잔금도 그 총액 기준(잔금 = 결제총액 − 입금액).
       예: 자전거 390,000 + 헬멧 2개 60,000, 할인 0, 입금 450,000 → 결제총액 450,000 · 입금 450,000 · 잔금 0 */
    var bikePrice = K.num(el("s_price").value);
    var goodsSum = saleGoodsTotalNow();
    var goodsTags = SALE_GOODS.slice();
    var editPlan = K.saleBatchPlan([{ 판매가: bikePrice, 수량: qty, 할인: numOf("s_disc"), 용품: goodsSum }], numOf("s_paid"));
    var editLn = editPlan.lines[0];
    var t = { discount: editLn.discount, total: editLn.total, paid: editLn.paid, rest: editLn.rest, change: editPlan.change };
    /* v102: 원래 진행메모의 용품 블록('자전거 …' + 용품 줄)과 재고 기록('재고 -1 (1층)')을 나눈다.
       용품 줄은 지금 태그로 다시 만들고 재고 기록은 그대로 뒤에 붙인다. */
    var origMemoSplit = K.saleMemoGoodsSplit(orig.진행메모);
    var memoRest = (origMemoSplit.bikePrice !== null ? origMemoSplit.rest : []).join("\n");
    /* 용품 없는 v92 이후 행 — 진행메모에는 재고 기록('재고 -1 (1층)')만 있다 */
    var memoStockOnly = origMemoSplit.bikePrice === null && origMemoSplit.rest.length > 0 && origMemoSplit.rest.every(K.saleStockNoteLine);
    /* v85: 수정 저장에서 상태를 '취소'로 바꿀 때 차감된 재고를 원래 층으로 한 번만 복구 */
    var restoreNote = "";
    if (status === "취소" && saleStatus(orig) !== "취소") {
      restoreNote = restoreSaleStock(orig, "판매 취소 복구");
      if (restoreNote) memo = [memo, restoreNote].filter(Boolean).join(" · ");
    }
    /* v102: 진행메모 — 용품 기록이 있는 행(또는 수정에서 용품을 더한 행)은 '자전거 {판매가}' + 용품 줄 + 재고 기록.
       용품 없는 v92 이후 행은 재고 기록만 유지하고, 용품 없는 옛 행은 지금까지처럼 메모(memo)를 그대로 적는다. */
    var editMemo;
    if (origMemoSplit.bikePrice !== null || goodsTags.length) {
      var tailNotes = [memoRest, restoreNote].filter(Boolean).join("\n");
      editMemo = K.goodsProgressMemo(bikePrice, goodsTags, SET.goodsPrices, tailNotes);
    } else if (memoStockOnly) {
      editMemo = [origMemoSplit.rest.join("\n"), restoreNote].filter(Boolean).join("\n");
    } else {
      editMemo = memo;
    }
    /* v60: 시트의 진행메모와 비고가 서로 달랐던 옛 기록(비고에 따로 적어 둔 메모·결제 정보)은
       그 내용을 lost 하지 않게 덧붙이되, 비고에는 새로 고른 결제수단 + 메모를 항상 합쳐 쓴다.
       비고에 결제수단이 이미 합쳐져 있던(v60) 기록의 메모 부분은 메모 칸 값을 그대로 쓴다. */
    var origSplit = payMemoSplit(origNote);
    var origRest = origSplit.pay ? origSplit.memo : origNote;
    var sameMemo = !origRest || origNote === origMemo || origRest === memo ||
      (memo && memo.indexOf(origRest) >= 0) || (origMemo && origMemo.indexOf(origRest) >= 0);
    var extra = sameMemo ? "" : origRest;
    var noteBody = extra ? (memo ? memo + " · " + extra : extra) : memo;
    var note = payMemoText(pay, noteBody);
    var fields = {
      계약일: el("s_date").value || rec.계약일 || K.today(),
      예정일: el("s_due").value || rec.예정일 || K.today(),
      구분: K.statusToSheet("sale", status),
      수입사: brandVal,
      모델명: fullModel,
      사이즈: sizeOut,
      수량: qty,
      진행메모: editMemo,
      고객명: f.cust.value.trim(),
      전화번호: f.phone.value.trim(),
      판매가: bikePrice + goodsSum,
      할인: t.discount,
      결제총액: t.total,
      입금액: t.paid,
      잔금: t.rest,
      상태: status,
      결제수단: pay,
      비고: note
    };
    var sheetData = {
      구분: K.statusToSheet("sale", status), 수입사: fields.수입사, 모델명: fields.모델명,
      계약일: fields.계약일, 예정일: fields.예정일, 진행메모: fields.진행메모,
      고객명: fields.고객명, 전화번호: fields.전화번호,
      결제총액: fields.결제총액, 입금액: fields.입금액,
      사이즈: fields.사이즈, 수량: fields.수량, 판매가: fields.판매가, 할인: fields.할인,
      비고: fields.비고, 상태: status
    };
    var local = isLocalRecord("sale", rec);
    var expect = EDIT.orig ? K.expectFields("sale", EDIT.orig) : K.expectFields("sale", rec);
    updateRecord(rec, fields);
    var queued = false;
    if (K.rowOf(rec) !== null) {
      if (!local || rec.synced) queued = queueEdit("sale", rec, sheetData, expect);
    } else if (!local) {
      saveLocalPatch("sale", rec, fields);
    }
    saveData();
    SALE_GOODS = []; /* v102: 수정 저장 뒤 용품 태그 초기화 */
    paintGoodsTags();
    var msg = "판매 수정 · " + (fields.고객명 || model || fullModel) + " · " + K.won(t.total);
    finishEdit("sale", form, msg, queued);
  }

  /* ---------------------------------------------------------- 9. 화면: 재고 */
  /* v57: 정렬 선택 — 기본 '종류·이름순'(상품분류 → 제조사 → 모델명 → 색상 → 사이즈) */
  var STOCK_SORT_LABELS = [["kind", "종류·이름순"], ["name", "이름순"], ["stock", "재고순"], ["price", "가격순"]];
  function stockSortOptions() {
    var cur = UI.stock.sort || "kind";
    return STOCK_SORT_LABELS.map(function (o) {
      return '<option value="' + o[0] + '"' + (cur === o[0] ? " selected" : "") + ">" + o[1] + "</option>";
    }).join("");
  }
  /* 상품분류 목록 — 지금 재고에 실제로 있는 분류를 가나다순으로 (필터 드롭다운·추가/수정 입력칸에 씀) */
  function stockCats() {
    var list = K.uniq(invAll().map(function (r) { return String(r.카테고리 || "").trim(); })).filter(Boolean).sort(K.cmpText);
    return list.length ? list : (SUG.categories || []);
  }
  /* v121: 재고 목록의 기본 필터(검색·상품분류·제조사·위치·재고상태)를 한 번에 적용한 목록.
     인치 칩 숫자(stockInches)와 실제 목록 필터가 **같은 이 목록**에서 나오므로,
     칩에 N대라고 적힌 인치는 무엇을 눌러도 그 N대가 그대로 목록에 나온다 (v73의 전체 재고 기준 → 필터 반영 기준으로 수정). */
  /* v122: 제조사 빈 칸 자동 추론 문맥 — 재고 전체를 기준으로 한 번 계산해 둔다 (refreshStockList 가 새로 계산) */
  var STOCK_BCTX = null;
  function stockBrandCtx() {
    if (!STOCK_BCTX) STOCK_BCTX = K.stockBrandInfer(invAll());
    return STOCK_BCTX;
  }
  function stockFilterBase(allInv) {
    var list = K.search(allInv, UI.stock.q, ["모델명", "제조사", "색상", "카테고리", "사이즈", "연식", "비고"]);
    if (UI.stock.cat) list = list.filter(function (r) { return r.카테고리 === UI.stock.cat; });
    /* v122: 제조사 빈 칸을 추론한 줄도 그 제조사로 거를 수 있게 */
    if (UI.stock.brand) list = list.filter(function (r) { return K.stockRowBrand(r, stockBrandCtx()).brand === UI.stock.brand; });
    if (UI.stock.loc) list = list.filter(function (r) { return K.stockOf(r, S.stock[r.__key])[UI.stock.loc] > 0; });
    if (UI.stock.status === "in") list = list.filter(function (r) { return K.stockOf(r, S.stock[r.__key]).총재고 > 0; });
    else if (UI.stock.status === "out") list = list.filter(function (r) { return K.stockOf(r, S.stock[r.__key]).총재고 === 0; });
    return list;
  }
  /* v73: 인치수 칩 — 지금 다른 필터가 적용된 재고 중 보유(총재고>0)인 인치만 큰 → 작은 순서로 셉니다 (v121: 큰 순 · 필터 반영) */
  function stockInches() {
    return K.stockInchSummary(stockFilterBase(invAll()), S.stock);
  }
  function stockInchButtonsHtml() {
    var list = stockInches();
    if (!list.length) return "";
    var all = !UI.stock.inch;
    var out = '<button type="button" class="chip' + (all ? " on" : "") + '" data-act="stockInchFilter" data-inch="" aria-pressed="' + (all ? "true" : "false") + '">전체</button>';
    list.forEach(function (x) {
      var on = UI.stock.inch === x.inch;
      var lab = K.inchLabel(x.inch);
      out += '<button type="button" class="chip' + (on ? " on" : "") + '" data-act="stockInchFilter" data-inch="' + h(x.inch) + '" aria-pressed="' + (on ? "true" : "false") + '" aria-label="' + h(lab + " " + x.units + "대") + '">' +
        h(lab) + ' <b>' + x.units + "</b></button>";
    });
    return out;
  }
  function syncStockInchUi() {
    var host = el("stockInchHost");
    if (host) host.innerHTML = stockInchButtonsHtml();
  }
  function syncStockSortUi() {
    var sel = el("stockSortSel");
    if (sel) sel.value = UI.stock.sort || "kind";
    $$('.sort-btn[data-scope="stock"]').forEach(function (b) {
      b.classList.toggle("on", b.getAttribute("data-v") === (UI.stock.sort || "kind"));
    });
  }
  /* ---------------------------------------------------------- 9-3. 타이어 재고 (v97 · v110 폴드타이어)
     재고조정 상단 `자전거` | `클린쳐타이어` | `폴드타이어` 탭 — 완성차 재고와 완전히 분리된 타이어 목록.
     브랜드 · 규격 · 수량 · 메모 4칸. 부족 기준은 기본 최소 5개 고정(TIRE_MIN_DEFAULT). 이 기기(localStorage)에 바로 저장하고,
     시트 '클린쳐타이어'·'폴드타이어' 탭이 새 Apps Script 로 연결되면 boot/sync 의 tires·foldTires 로 자동으로 주고받는다. */
  var TIRE_SYNC = { unsupported: false, told: false }; /* 예전 Apps Script(타이어 미지원) 감지 */
  var SHOE_SYNC = { unsupported: false, told: false }; /* v112: 예전 Apps Script(슈즈 미지원) 감지 */
  /* v110: 타이어 종류별 저장소 — 지금 보고 있는 서브 탭에 따라 목록·화면 상태를 고른다.
     · tire = 클린쳐타이어: v95~v109 그대로 S.tires / UI.tire (기존 localStorage 키·동작 그대로)
     · fold = 폴드타이어: S.foldTires / UI.foldTire — 데이터·필터·검색·기준·접힘 상태 완전 분리
     · 폴드타이어 레코드는 _fold: 1 로 표시해 시트 대기열에서도 클린쳐타이어와 섞이지 않는다. */
  function tireIsFold() { return UI.stock.tab === "fold"; }
  function tireKind() { return tireIsFold() ? "fold" : "tire"; }
  function tireNoun() { return tireIsFold() ? "폴드타이어" : "클린쳐타이어"; }
  function tireAll() { return (tireIsFold() ? S.foldTires : S.tires) || []; }
  function tireSetAll(list) { if (tireIsFold()) S.foldTires = list; else S.tires = list; }
  function tireUi() { return tireIsFold() ? UI.foldTire : UI.tire; }
  function tireMarkInit() { if (tireIsFold()) S.foldTireInit = true; else S.tireInit = true; }
  function stockTabBarHtml() {
    var tab = UI.stock.tab === "tire" ? "tire" : (UI.stock.tab === "fold" ? "fold" : (UI.stock.tab === "shoes" ? "shoes" : "bike"));
    function tabBtn(v, label) {
      var on = tab === v;
      return '<button type="button" role="tab" class="stock-tab' + (on ? " on" : "") + '" data-act="stockTab" data-v="' + v + '" aria-selected="' + (on ? "true" : "false") + '">' + label + "</button>";
    }
    return '<div class="stock-tabs" role="tablist" aria-label="재고 구분">' + tabBtn("bike", "자전거") + tabBtn("tire", "클린쳐타이어") + tabBtn("fold", "폴드타이어") + tabBtn("shoes", "슈즈") + "</div>";
  }
  function tireList() { return K.tireVisible(tireAll()); }
  function tireFind(key) { return tireAll().filter(function (t) { return t && t.__key === key; })[0] || null; }
  /* v115: 클린쳐타이어 · 폴드타이어 행 클릭 → 상세 모달.
     브랜드(고유 색) · 규격 · 인치 · 현재 수량(−/+ 즉시 조절) · 부족 기준 · 메모 · 하단 [닫기] [삭제] [수정]. */
  function tireDetailHtml(t) {
    var n = K.tireNorm(t);
    var fold = !!(t._fold || tireIsFold());
    var kind = fold ? "fold" : "tire";
    var noun = fold ? "폴드타이어" : "클린쳐타이어";
    var minv = K.tireMinOf(t);
    var low = K.tireIsLow(t);
    var need = K.tireNeed(t);
    var memo = String(n.메모 || "").trim();
    var inch = K.tireGroupLabel(K.tireSizeGroup(n.규격));
    var tone = K.tireBrandTone(n.브랜드);
    var toneAttr = tone ? ' data-tbrand="' + tone + '"' : "";
    var name = K.tireLabel(n, kind) || "규격 없음";
    var key = h(t.__key);
    var conn = sheetConn();
    var linked = !!(conn.url && conn.token);
    return '<h2 class="sheet-title" id="sheetTitle">' + noun + " 상세</h2>" +
      '<p class="sheet-sub">재고조정 · ' + noun + "</p>" +
      '<div class="inv-det tire-det">' +
        '<div class="det-badges">' +
          '<b class="tire-brand det-tire-brand"' + toneAttr + '>' + (n.브랜드 ? h(n.브랜드) : "브랜드 없음") + "</b>" +
          '<span class="badge grey">' + h(inch) + "</span>" +
          '<span class="badge det-short" id="tireDetBadge_' + key + '"' + (low ? "" : " hidden") + '>' + (low ? "부족 · " + need + "개 필요" : "") + "</span>" +
          (t._sync && linked ? '<span class="tire-pend">시트 대기</span>' : "") +
        "</div>" +
        '<div class="det-name">' + h(n.규격 || "규격 없음") + "</div>" +
        '<div class="det-list">' +
          '<div class="det-row"><span class="det-k">규격</span><div class="det-v det-strong">' + (n.규격 ? h(n.규격) : "–") + "</div></div>" +
          '<div class="det-row"><span class="det-k">인치</span><div class="det-v">' + h(inch) + "</div></div>" +
          '<div class="det-row"><span class="det-k">현재 수량</span><div class="det-v"><span class="tire-stepper">' +
            '<button type="button" id="tireDetMinus_' + key + '" class="tire-step minus" data-act="tireStep" data-key="' + key + '" data-d="-1" aria-label="' + h(name) + ' 1개 빼기"' + (n.수량 <= 0 ? " disabled" : "") + '>−</button>' +
            '<input class="inp num tire-qty-inp" id="tireDetQty_' + key + '" data-tire-qty="' + key + '" type="number" min="0" step="1" inputmode="numeric" value="' + n.수량 + '" aria-label="' + h(name) + ' 현재 수량" />' +
            '<button type="button" class="tire-step plus" data-act="tireStep" data-key="' + key + '" data-d="1" aria-label="' + h(name) + ' 1개 더하기">+</button>' +
          '</span><span class="det-unit">개</span></div></div>' +
          '<div class="det-row"><span class="det-k">부족 기준</span><div class="det-v">' + (minv === 0 ? "알림 끔" : "기준 " + minv + "개") + "</div></div>" +
          '<div class="det-row"><span class="det-k">메모</span><div class="det-v det-memo">' + (memo ? h(memo) : "–") + "</div></div>" +
        "</div>" +
      "</div>" +
      '<div class="detail-actions inv-det-actions">' +
        '<button type="button" class="btn ghost" data-close="1">닫기</button>' +
        '<button type="button" class="btn danger" data-act="tireDel" data-key="' + key + '">삭제</button>' +
        '<button type="button" class="btn lime" data-act="tireEdit" data-key="' + key + '">수정</button>' +
      "</div>";
  }
  function openTireDetail(key) {
    var t = tireFind(key);
    if (!t) return;
    tireUi().detail = key;
    setPageTitle(tireNoun() + " 상세");
    openSheet(tireDetailHtml(t), null);
  }
  /* v115: 상세 모달을 열어 둔 채 수량만 바뀌면 모달 안 숫자·부족 배지·− 버튼 상태를 맞춘다 */
  function syncTireDetailQty(key) {
    if (tireUi().detail !== key) return;
    var t = tireFind(key);
    if (!t) return;
    var n = K.tireNorm(t);
    var inp = el("tireDetQty_" + key);
    if (inp) inp.value = n.수량;
    var minus = el("tireDetMinus_" + key);
    if (minus) minus.disabled = n.수량 <= 0;
    var badge = el("tireDetBadge_" + key);
    if (badge) {
      var low = K.tireIsLow(t), need = K.tireNeed(t);
      badge.hidden = !low;
      badge.textContent = low ? "부족 · " + need + "개 필요" : "";
    }
  }
  /* v96: 추가·수정 모달의 빠른 칩 (누르면 그 칸에 채워지고, 한 번 더 누르면 비워진다) */
  function tireChipRow(list, target) {
    return '<div class="chip-row tire-chips">' + list.map(function (v) {
      return '<button type="button" class="chip tap" data-act="tireChip" data-target="' + target + '" data-val="' + h(v) + '">' + h(v) + "</button>";
    }).join("") + "</div>";
  }
  /* v107: 같은 브랜드 묶음 판별용 키 — 앞뒤·연속 공백과 대소문자·전각 무시 */
  function tireBrandKeyOf(t) {
    var b = String(K.tireNorm(t).브랜드 || "");
    if (b.normalize) b = b.normalize("NFKC");
    return b.replace(/\s+/g, " ").trim().toLowerCase();
  }
  /* v107: 행 목록 — 정렬된 순서에서 브랜드가 바뀌는 첫 행에 data-bstart, 같은 브랜드가 이어지면 data-bcont */
  function tireRowsHtml(rows) {
    var prev = null;
    return (rows || []).map(function (t, i) {
      var k = tireBrandKeyOf(t);
      var first = i === 0 || k !== prev;
      prev = k;
      return tireRowHtml(t, first ? "start" : "cont");
    }).join("");
  }
  /* v107: 한 그룹만 남았을 때(is-solo) 좌/우 반으로 가를 자리 — 가능하면 브랜드 묶음 경계에서 자른다 */
  function tireSplitIndex(rows) {
    var half = Math.ceil(rows.length / 2);
    if (rows.length < 2) return 0;
    var best = half, bestDist = Infinity;
    for (var i = 1; i < rows.length; i++) {
      if (tireBrandKeyOf(rows[i]) !== tireBrandKeyOf(rows[i - 1])) {
        var d = Math.abs(i - half);
        if (d < bestDist) { bestDist = d; best = i; }
      }
    }
    return best;
  }
  /* v108: 타이어 3열이 들어가는 넓은 화면인지 — 1200px~ 이고 화면 크기(zoom) 반영 실제 본문 폭이 1600px 이상 */
  function tireWide3() {
    var w = (window && window.innerWidth) || 0;
    if (w < 1200) return false;
    var s = 1;
    try { s = uiScaleFor(w); } catch (e) { s = 1; }
    return (s > 0 ? w / s : w) >= 1600;
  }
  /* v108: 한 그룹만 남았을 때(solo) 넓은 PC(≥1200px · 본문 ≥1600px)에서 6행 이상이면 좌/중/우 3등분, 아니면 기존 반씩 2등분(1행은 나누지 않음) */
  function tireSoloParts(g) {
    var n = g && g.rows ? g.rows.length : 0;
    if (n < 2) return 1;
    if (n >= 6 && tireWide3()) return 3;
    return 2;
  }
  /* v108: solo 3등분 자리 두 곳 — 브랜드 묶음 경계 중에서 세 칸의 행 수가 가장 고르게(n/3) 되는 조합.
     같으면 가장 큰 칸이 작은 쪽, 그래도 같으면 앞 자리 우선. 브랜드가 한 묶음뿐이면 경계가 없으니 n/3 로 나눈다. */
  function tireSplitCuts3(rows) {
    var n = rows.length;
    if (n < 3) return [];
    var bounds = [];
    for (var i = 1; i < n; i++) {
      if (tireBrandKeyOf(rows[i]) !== tireBrandKeyOf(rows[i - 1])) bounds.push(i);
    }
    if (bounds.length < 2) {
      var c1 = Math.ceil(n / 3);
      var c2 = Math.ceil((2 * n) / 3);
      if (c2 <= c1) c2 = c1 + 1;
      if (c2 >= n) c2 = n - 1;
      if (c1 < 1) c1 = 1;
      return [c1, c2];
    }
    var target = n / 3, best = null, bestScore = Infinity, bestMax = Infinity;
    for (var a = 0; a < bounds.length; a++) {
      for (var b = a + 1; b < bounds.length; b++) {
        var x = bounds[a], y = bounds[b];
        var l1 = x, l2 = y - x, l3 = n - y;
        var score = (l1 - target) * (l1 - target) + (l2 - target) * (l2 - target) + (l3 - target) * (l3 - target);
        var mx = Math.max(l1, l2, l3);
        if (score < bestScore - 1e-9 || (Math.abs(score - bestScore) <= 1e-9 && mx < bestMax)) {
          bestScore = score; bestMax = mx; best = [x, y];
        }
      }
    }
    return best || [];
  }
  function tireRowHtml(t, brandPos) {
    var n = K.tireNorm(t);
    var minv = K.tireMinOf(t);
    var low = K.tireIsLow(t);
    var need = K.tireNeed(t);
    var conn = sheetConn();
    var linked = !!(conn.url && conn.token);
    var badge = low ? '<span class="badge tire-short-badge" id="tireBadge_' + h(t.__key) + '">부족 · ' + need + "개 필요</span>" : "";
    var memo = String(n.메모 || "").trim();
    var name = K.tireLabel(n, tireKind()) || "규격 없음";
    /* v100: 행에서 바로 부족 기준을 바꾸는 작은 버튼 — 누르면 인라인 숫자 입력으로 바뀐다 */
    var minCtl;
    if (tireUi().minEdit === t.__key) {
      minCtl = '<span class="tire-min-edit">' +
        '<input class="inp num tire-min-inp" id="tireMinInp_' + h(t.__key) + '" data-tire-min="' + h(t.__key) + '" type="number" min="0" max="999" step="1" inputmode="numeric" value="' + minv + '" aria-label="' + h(name) + ' 부족 기준 개수" />' +
        '<button type="button" class="btn sm lime tire-min-save" data-act="tireMinSave" data-key="' + h(t.__key) + '">저장</button>' +
        '<button type="button" class="btn sm ghost tire-min-cancel" data-act="tireMinCancel">취소</button>' +
        "</span>";
    } else {
      minCtl = '<button type="button" class="tire-min-btn' + (minv === 0 ? " off" : "") + '" data-act="tireMinEdit" data-key="' + h(t.__key) + '" aria-label="' + h(name + " 부족 기준 변경 · " + (minv === 0 ? "알림 끔" : "기준 " + minv + "개")) + '" title="부족 기준 변경">' + (minv === 0 ? "알림 끔" : "기준 " + minv) + "</button>";
    }
    /* v107: 행 한 줄 — 브랜드 | 규격 | 수량(− 숫자 +) | 메모 | 기준 | 관리 · 빈 메모는 완전히 비움 · 브랜드 묶음 경계는 data-bstart/data-bcont */
    var bAttr = brandPos === "cont" ? ' data-bcont="1"' : ' data-bstart="1"';
    /* v109: 4대 브랜드(텐비·켄다·식슬릭·슈발베) 이름에만 색상 키 속성 — 나머지는 속성 없음(기본 어두운 색) */
    var tone = K.tireBrandTone(n.브랜드);
    var toneAttr = tone ? ' data-tbrand="' + tone + '"' : "";
    /* v115: 행 전체(규격·브랜드·메모 등)를 누르면 상세 모달(tireOpen) · 수량 스텝퍼는 stopPropagation 으로 수량만 조절
       · 수정/삭제 버튼은 상세 모달 안으로 이동해 행의 관리 열을 없앴다 */
    return '<article class="tire-row' + (low ? " short" : "") + '" data-tire-row="' + h(t.__key) + '"' + bAttr + ' data-act="tireOpen" data-key="' + h(t.__key) + '">' +
      '<div class="tr-cell tr-brand"><b class="tire-brand"' + toneAttr + '>' + (n.브랜드 ? h(n.브랜드) : '<span class="muted">–</span>') + "</b>" +
        (t._sync && linked ? '<span class="tire-pend">시트 대기</span>' : "") + "</div>" +
      '<div class="tr-cell tr-spec"><b class="tire-spec">' + h(n.규격 || "규격 없음") + "</b></div>" +
      /* v103: 수량 스텝퍼 — 숫자 칸이 주인공, −/+ 는 작은 보조 버튼 (v107: 절제된 컴팩트 스텝퍼 · 부족일 때 숫자칸만 은은한 레드) */
      '<div class="tr-cell tr-qty">' +
        '<span class="tire-stepper">' +
          '<button type="button" class="tire-step minus" data-act="tireStep" data-key="' + h(t.__key) + '" data-d="-1" aria-label="' + h(name) + ' 1개 빼기"' + (n.수량 <= 0 ? " disabled" : "") + '>−</button>' +
          '<input class="inp num tire-qty-inp" id="tireQty_' + h(t.__key) + '" data-tire-qty="' + h(t.__key) + '" type="number" min="0" step="1" inputmode="numeric" value="' + n.수량 + '" aria-label="' + h(name) + ' 현재 수량" />' +
          '<button type="button" class="tire-step plus" data-act="tireStep" data-key="' + h(t.__key) + '" data-d="1" aria-label="' + h(name) + ' 1개 더하기">+</button>' +
        '</span>' +
        badge +
      "</div>" +
      '<div class="tr-cell tr-memo"' + (memo ? ' title="' + h(memo) + '"' : "") + ">" + (memo ? h(memo) : "") + "</div>" +
      '<div class="tr-cell tr-min">' + minCtl + "</div>" +
      "</article>";
  }
  /* v99: 검색어 · 인치 그룹 · 부족만 보기 를 AND 로 걸어 그룹 목록으로 (0종 그룹은 빠짐) */
  function tireShownGroups() {
    var ui = tireUi();
    var all = tireList();
    var group = ui.group || "";
    if (group && !K.tireGroupSummary(all).some(function (g) { return g.group === group; })) {
      ui.group = ""; group = "";
    }
    var rows = K.tireFilter(tireAll(), { q: ui.q || "", group: group, shortOnly: !!ui.shortOnly });
    return K.tireGrouped(rows);
  }
  /* v99: 인치수 빠른 필터 칩 — 전체 55 · 700C 5 · 29 3 … (0종 그룹은 숨김) */
  function tireGroupChipsHtml() {
    var all = tireList();
    var list = K.tireGroupSummary(tireAll());
    var sel = tireUi().group || "";
    var out = '<button type="button" class="chip tire-group-chip' + (sel ? "" : " on") + '" data-act="tireGroupChip" data-group="" aria-pressed="' + (sel ? "false" : "true") + '">전체 <b class="num">' + K.comma(all.length) + "</b></button>";
    list.forEach(function (g) {
      var on = sel === g.group;
      out += '<button type="button" class="chip tire-group-chip' + (on ? " on" : "") + '" data-act="tireGroupChip" data-group="' + h(g.group) + '" aria-pressed="' + (on ? "true" : "false") + '" aria-label="' + h(g.label + " " + g.specs + "종") + '">' +
        h(g.group) + ' <b class="num">' + K.comma(g.specs) + "</b></button>";
    });
    return out;
  }
  /* v99: 인치수 묶음 헤더 — 26인치 · 16종 · 총 95개 · 빨간 부족 13종 (v87 자전거 그룹 머리줄 톤) */
  function tireGroupHeadHtml(g, collapsed) {
    return '<button type="button" class="tire-ghead' + (collapsed ? " collapsed" : "") + '" data-act="tireGroupToggle" data-group="' + h(g.group) + '" aria-expanded="' + (collapsed ? "false" : "true") + '">' +
      '<span class="tg-caret" aria-hidden="true">' + (collapsed ? "▸" : "▾") + "</span>" +
      '<b class="tg-name">' + h(g.label) + "</b>" +
      '<span class="sg-badge sg-kinds">' + K.comma(g.specs) + "종</span>" +
      '<span class="sg-badge sg-total">총 <b class="num">' + K.comma(g.totalQty) + "</b>개</span>" +
      (g.shortCount ? '<span class="sg-badge tg-short">부족 ' + K.comma(g.shortCount) + "종</span>" : "") +
      "</button>";
  }
  /* v106: 그룹 안 행 묶음(.tire-grows). 한 그룹만 남았을 때(solo)는 브랜드 묶음 경계에서
     반씩(2등분) 또는 6행 이상 넓은 PC 에서 셋(3등분 · tireSplitCuts3)으로 잘라 .tire-half 로 나눈다 (v107 · v108) */
  function tireGroupRowsHtml(g, solo) {
    if (!solo) return tireRowsHtml(g.rows);
    var parts = tireSoloParts(g);
    if (parts < 2) return tireRowsHtml(g.rows);
    var cuts = parts === 3 ? tireSplitCuts3(g.rows) : [tireSplitIndex(g.rows)];
    if (!cuts.length) return tireRowsHtml(g.rows);
    var out = "", prev = 0;
    for (var i = 0; i < cuts.length; i++) {
      out += '<div class="tire-half">' + tireRowsHtml(g.rows.slice(prev, cuts[i])) + "</div>";
      prev = cuts[i];
    }
    out += '<div class="tire-half">' + tireRowsHtml(g.rows.slice(prev)) + "</div>";
    return out;
  }
  /* v108: #tireList 클래스 — 한 그룹만 남으면 is-solo, 그 안을 3등분(is-trio)했으면 is-trio */
  function tireListClass(groups) {
    if (!groups || groups.length !== 1) return "tire-rows";
    return "tire-rows is-solo" + (tireSoloParts(groups[0]) === 3 ? " is-trio" : "");
  }
  function tireGroupHtml(g, solo) {
    var collapsed = !!(tireUi().collapsed && tireUi().collapsed[g.group]);
    return '<section class="tire-group' + (collapsed ? " collapsed" : "") + '" data-tgroup="' + h(g.group) + '">' +
      tireGroupHeadHtml(g, collapsed) +
      (collapsed ? "" : '<div class="tire-grows">' + tireGroupRowsHtml(g, solo) + "</div>") +
      "</section>";
  }
  function tireEmptyHtml() {
    var all = tireList();
    var ui = tireUi();
    var noun = tireNoun();
    if (!all.length) {
      if (tireIsFold()) return '<div class="empty"><b>아직 등록된 폴드타이어가 없어요</b>+ 폴드타이어 추가 로 브랜드 · 규격 · 모델명을 넣어 보세요.' +
        '<div class="tire-empty-act"><button type="button" class="btn lime tire-add-btn" data-act="tireAdd">+ 폴드타이어 추가</button></div></div>';
      return '<div class="empty"><b>클린쳐타이어가 없습니다</b>+ 클린쳐타이어 추가 로 브랜드 · 규격을 넣어 보세요.</div>';
    }
    if (ui.shortOnly && !String(ui.q || "").trim() && !ui.group) return '<div class="empty"><b>부족한 ' + noun + '가 없습니다</b>모든 ' + noun + '가 부족 기준 이상 있습니다.</div>';
    return '<div class="empty"><b>조건에 맞는 ' + noun + '가 없습니다</b>검색어나 필터를 바꿔 보세요.</div>';
  }
  function tireListHtml() {
    var groups = tireShownGroups();
    var solo = groups.length === 1;
    return groups.length ? groups.map(function (g) { return tireGroupHtml(g, solo); }).join("") : tireEmptyHtml();
  }
  function tireAllCollapsed(groups) {
    if (!groups || !groups.length) return false;
    return groups.every(function (g) { return !!(tireUi().collapsed && tireUi().collapsed[g.group]); });
  }
  /* v99: 검색어가 바뀔 때 입력칸 포커스를 잃지 않도록 목록 카드만 다시 그린다 */
  function refreshTireList() {
    var groups = tireShownGroups();
    var solo = groups.length === 1;
    var box = el("tireList");
    if (box) {
      box.className = tireListClass(groups);
      box.innerHTML = groups.length ? groups.map(function (g) { return tireGroupHtml(g, solo); }).join("") : tireEmptyHtml();
    }
    var cbtn = el("tireCollapseAll");
    if (cbtn) {
      var allCol = tireAllCollapsed(groups);
      cbtn.textContent = allCol ? "전체 펼치기" : "전체 접기";
      cbtn.setAttribute("aria-pressed", allCol ? "true" : "false");
      if (groups.length) cbtn.removeAttribute("hidden"); else cbtn.setAttribute("hidden", "hidden");
    }
  }
  function viewStockTire() {
    var ui = tireUi();
    var noun = tireNoun();
    var sum = K.tireSummary(tireAll());
    var shortOnly = !!ui.shortOnly;
    var groups = tireShownGroups();
    var allCol = tireAllCollapsed(groups);
    return '<div class="view-head thin stock-head tire-head">' +
        '<div class="tire-head-actions">' +
          '<button type="button" class="btn sm ghost tire-order-btn" data-act="tireCopyOrder">📋 주문 필요 목록 복사</button>' +
          '<button type="button" class="btn sm ghost tire-bulk-btn" data-act="tireBulkOpen">기준 일괄 설정</button>' +
          '<button type="button" class="btn sm lime tire-add-btn" data-act="tireAdd">+ ' + noun + " 추가</button>" +
        "</div></div>" +
      '<section class="card tire-summary" id="tireSummary">' +
        '<div class="tire-sum-cards">' +
          '<div class="tire-sum-card"><span>총 ' + noun + '</span><b class="num" id="tireSumSpecs">' + K.comma(sum.specs) + "</b><small>종</small></div>" +
          '<div class="tire-sum-card"><span>총 재고 수량</span><b class="num" id="tireSumQty">' + K.comma(sum.totalQty) + "</b><small>개</small></div>" +
          '<div class="tire-sum-card' + (sum.shortCount ? " warn" : "") + '"><span>부족 (개별 기준)</span><b class="num" id="tireSumShort">' + K.comma(sum.shortCount) + "</b><small>종</small></div>" +
        "</div>" +
        '<div class="tire-tools">' +
          '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
            '<input id="tireQ" type="search" placeholder="브랜드 · 규격 · 메모 검색" autocomplete="off" value="' + h(ui.q || "") + '" aria-label="' + noun + ' 검색" /></div>' +
          '<button type="button" class="btn sm ghost tire-collapse-all" id="tireCollapseAll" data-act="tireCollapseAll" aria-pressed="' + (allCol ? "true" : "false") + '"' + (groups.length ? "" : " hidden") + '>' + (allCol ? "전체 펼치기" : "전체 접기") + "</button>" +
        "</div>" +
        '<div class="tire-filter-row tire-gchips" role="group" aria-label="인치수로 보기">' +
          tireGroupChipsHtml() +
          '<button type="button" class="chip tire-short-chip' + (shortOnly ? " on" : "") + '" data-act="tireShortOnly" aria-pressed="' + (shortOnly ? "true" : "false") + '">부족만 보기 <b class="num" id="tireShortChipN">' + K.comma(sum.shortCount) + "</b></button>" +
        "</div>" +
      "</section>" +
      '<section class="card tire-list-card">' +
        /* v107: 열 구성 — 브랜드 | 규격 | 수량 | 메모 | 기준 | 관리 (PC 에서는 열 머리줄 숨김) */
        '<div class="tire-thead" aria-hidden="true"><span>브랜드</span><span>규격</span><span>수량</span><span>메모</span><span>기준</span><span></span></div>' +
        '<div id="tireList" class="' + tireListClass(groups) + '">' + tireListHtml() + "</div>" +
      "</section>";
  }
  /* 타이어 — 변경 즉시 이 기기에 저장하고, 시트에 연결돼 있으면 대기열로 올린다 */
  function tireStep(key, d) {
    var t = tireFind(key);
    if (!t || !d) return;
    var before = K.tireNorm(t).수량;
    var next = Math.max(0, before + d);
    if (next === before) return;
    var diff = next - before;
    t.수량 = next;
    if (t._sync === "add" || t._sync === "save") { /* 이미 전체 저장 대기 — 그대로 둔다 */ }
    else {
      t._delta = (Number(t._delta) || 0) + diff;
      if (t._delta === 0) { delete t._sync; delete t._delta; }
      else t._sync = "adjust";
    }
    saveData();
    if (UI.tab === "stock") render();
    syncTireDetailQty(key); /* v115: 상세 모달을 열어 둔 채 −/+ 해도 모달 숫자·부족 배지가 따라온다 */
    autoPushPending(tireNoun() + " · " + K.tireLabel(t, tireKind()) + " " + (d > 0 ? "+1" : "−1") + " → " + next + "개");
  }
  function tireSetQty(key, raw) {
    var t = tireFind(key);
    if (!t) return;
    var before = K.tireNorm(t).수량;
    var next = Math.max(0, Math.floor(K.num(raw)));
    if (next === before) { if (UI.tab === "stock") render(); syncTireDetailQty(key); return; }
    t.수량 = next;
    if (t._sync !== "add") { t._sync = "save"; delete t._delta; }
    saveData();
    if (UI.tab === "stock") render();
    syncTireDetailQty(key); /* v115 */
    autoPushPending(tireNoun() + " · " + K.tireLabel(t, tireKind()) + " 수량 → " + next + "개");
  }
  /* v100: 부족 기준(t.min) 변경 — 이 기기(localStorage)에만 저장하고 즉시 재계산. 시트 4열은 그대로 둔다 */
  function tireSetMin(key, raw) {
    var t = tireFind(key);
    if (!t) return;
    var s = String(raw === null || raw === undefined ? "" : raw).trim();
    var n = K.tireMinNum(s);
    if (n === null) {
      toast("부족 기준은 0 ~ 999 사이 숫자로 적어 주세요", true);
      var inp = el("tireMinInp_" + key);
      if (inp && inp.focus) inp.focus();
      return;
    }
    t.min = n;
    tireUi().minEdit = "";
    saveData();
    if (UI.tab === "stock") render();
    toast(K.tireLabel(t, tireKind()) + " · " + (n === 0 ? "부족 알림 끔" : "부족 기준 " + n + "개"));
  }
  /* v101: 부족 기준 일괄 설정 — 검색 · 인치 · 부족만 보기 필터에 걸린 목록 또는 전체에 한 번에 적용 */
  function tireBulkOpts() {
    var ui = tireUi();
    return { q: ui.q || "", group: ui.group || "", shortOnly: !!ui.shortOnly };
  }
  function tireBulkCounts() {
    return { all: tireList().length, shown: K.tireFilter(tireAll(), tireBulkOpts()).length };
  }
  function tireBulkHasFilter() {
    var ui = tireUi();
    return !!(String(ui.q || "").trim() || ui.group || ui.shortOnly);
  }
  function tireBulkFormHtml() {
    var c = tireBulkCounts();
    var noun = tireNoun();
    var ui = tireUi();
    var target = ui.bulkTarget === "shown" ? "shown" : "all";
    var val = (ui.bulkMin === null || ui.bulkMin === undefined) ? "" : String(ui.bulkMin);
    function segBtn(id, v, label, n) {
      var on = target === v;
      return '<button type="button" id="' + id + '" class="tbm-opt' + (on ? " on" : "") + '" role="radio" data-act="tireBulkTarget" data-v="' + v + '" aria-checked="' + (on ? "true" : "false") + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        label + ' <b class="num">' + K.comma(n) + "종</b></button>";
    }
    var chips = [["0", "0 (알림 끔)"], ["2", "2"], ["3", "3"], ["5", "5"], ["10", "10"]].map(function (x) {
      var on = val !== "" && String(val).trim() === x[0];
      return '<button type="button" class="chip tbm-chip' + (on ? " on" : "") + '" data-act="tireBulkQuick" data-v="' + x[0] + '" aria-pressed="' + (on ? "true" : "false") + '">' + x[1] + "</button>";
    }).join("");
    return '<h2 class="sheet-title" id="sheetTitle">부족 기준 일괄 설정</h2>' +
      '<p class="sheet-sub">대상 ' + noun + '의 부족 기준(최소 수량)을 한 번에 바꿉니다 · 이 기기에만 저장 · 시트 수량 칸은 그대로</p>' +
      '<form id="formTireBulkMin" class="sf-form tbm-form" autocomplete="off">' +
        '<div class="tbm-seg" role="radiogroup" aria-label="적용 대상">' +
          segBtn("tbmSegAll", "all", "전체 " + noun, c.all) +
          segBtn("tbmSegShown", "shown", "현재 보이는 목록만", c.shown) +
        "</div>" +
        '<label class="tbm-lab" for="tbm_min">새 부족 기준 (개)</label>' +
        '<input class="inp num tbm-inp" id="tbm_min" type="number" min="0" max="999" step="1" inputmode="numeric" placeholder="5" value="' + h(val) + '" aria-label="새 부족 기준 개수" />' +
        '<p class="tbm-hint">0 = 알림 끔 · 0 ~ 999 사이 숫자로 적어 주세요</p>' +
        '<div class="chip-row tbm-chips" role="group" aria-label="빠른 부족 기준">' + chips + "</div>" +
        '<div class="sheet-actions">' +
          '<button class="btn lime" type="submit" id="tbmApply">적용</button>' +
          '<button class="btn ghost" type="button" data-close="1">취소</button>' +
        "</div>" +
      "</form>";
  }
  function bindTireBulkForm() {
    var form = el("formTireBulkMin");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      if (e && e.preventDefault) e.preventDefault();
      tireBulkApply();
    });
    var inp = el("tbm_min");
    if (inp && inp.focus) { try { inp.focus(); } catch (eBulkF) { } }
  }
  function openTireBulk() {
    var c = tireBulkCounts();
    if (!c.all) { toast("먼저 " + tireNoun() + "를 추가해 주세요", true); return; }
    var ui = tireUi();
    ui.minEdit = "";
    ui.bulkOpen = true;
    ui.bulkTarget = tireBulkHasFilter() ? "shown" : "all";
    ui.bulkMin = "";
    setPageTitle("부족 기준 일괄 설정");
    openSheet(tireBulkFormHtml(), bindTireBulkForm);
  }
  function tireBulkApply() {
    var inp = el("tbm_min");
    var s = inp ? String(inp.value === null || inp.value === undefined ? "" : inp.value).trim() : "";
    var n = K.tireMinNum(s);
    if (n === null) {
      toast("부족 기준은 0 ~ 999 사이 숫자로 적어 주세요", true);
      if (inp && inp.focus) { try { inp.focus(); } catch (eBulkA) { } }
      return;
    }
    var ui = tireUi();
    var target = ui.bulkTarget === "shown" ? "shown" : "all";
    var targets = K.tireBulkTargets(tireAll(), tireBulkOpts(), target);
    if (!targets.length) { toast("바꿀 " + tireNoun() + "가 없습니다", true); return; }
    var cnt = K.tireBulkMin(targets, n);
    if (cnt < 0) { toast("부족 기준은 0 ~ 999 사이 숫자로 적어 주세요", true); return; }
    ui.bulkOpen = false;
    ui.bulkTarget = "";
    ui.bulkMin = "";
    ui.minEdit = "";
    saveData();
    closeSheet();
    if (UI.tab === "stock") render();
    toast(cnt + "종 부족 기준을 " + (n === 0 ? "알림 끔으로" : n + "개로") + " 바꿨어요");
  }
  function tireFormHtml(mode, t) {
    var isAdd = mode === "add";
    var n = K.tireNorm(t || {});
    var noun = tireNoun();
    var chips = tireIsFold() ? K.FOLD_BRAND_CHIPS : K.TIRE_BRAND_CHIPS;
    return '<h2 class="sheet-title">' + (isAdd ? noun + " 추가" : noun + " 수정") + "</h2>" +
      '<p class="sheet-sub">' + (isAdd ? "브랜드 · 규격 · 수량 · 메모와 부족 기준을 적으면 됩니다. 규격은 꼭 적어 주세요. 부족 기준은 기본 5개이고 0이면 알림을 끕니다." : "브랜드 · 규격 · 수량 · 메모 · 부족 기준을 고칩니다.") + "</p>" +
      '<form id="formTireEdit" class="sf-form" data-mode="' + mode + '" data-key="' + h((t && t.__key) || "") + '" autocomplete="off">' +
        '<div class="sf-grid">' +
          field({ id: "tf_brand", label: "브랜드", value: n.브랜드, ph: "예: 슈발베 · 켄다 · CST", after: tireChipRow(chips, "tf_brand") }) +
          field({ id: "tf_size", label: "규격", req: true, value: n.규격, ph: "예: 26 · 27.5 · 700×25C" }) +
          field({ id: "tf_qty", label: "수량", type: "number", inputmode: "numeric", value: String(isAdd ? 0 : n.수량), ph: "0" }) +
          field({ id: "tf_min", label: "부족 기준 (개)", type: "number", inputmode: "numeric", value: String(K.tireMinOf(t || {})), ph: "5", min: 0, max: 999, step: 1, hint: "0 = 알림 끔 · 기본 5" }) +
          field({ id: "tf_memo", label: "메모", value: n.메모, ph: "예: 진열 위치 · 사이즈 세부", wide: true }) +
        "</div>" +
        '<div class="sheet-actions">' +
          '<button class="btn lime" type="submit" id="tfSave">' + (isAdd ? noun + " 추가 저장" : "수정 저장") + "</button>" +
          '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
        "</div>" +
      "</form>";
  }
  function bindTireForm(mode, key) {
    var form = el("formTireEdit");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      if (e && e.preventDefault) e.preventDefault();
      if (mode === "add") tireSaveNew();
      else tireSaveEdit(key);
    });
    paintRequired(form);
    var s = el("tf_size");
    if (s && s.focus) s.focus();
  }
  function openTireAdd() {
    tireUi().detail = "";
    setPageTitle(tireNoun() + " 추가");
    openSheet(tireFormHtml("add", {}), function () { bindTireForm("add", ""); });
  }
  function openTireEdit(key) {
    var t = tireFind(key);
    if (!t) return;
    tireUi().detail = ""; /* v115: 상세 모달 → 수정 모달로 넘어간다 */
    setPageTitle(tireNoun() + " 수정");
    openSheet(tireFormHtml("edit", t), function () { bindTireForm("edit", key); });
  }
  /* v97: 중복은 브랜드 + 규격 조합으로 가린다 — 같은 27.5 라도 켄다와 슈발베는 따로 */
  function tireDup(v, exceptKey) {
    var kind = tireKind();
    var want = K.tireIdentity(v, kind);
    return tireList().some(function (t) {
      if (t.__key === exceptKey) return false;
      return K.tireIdentity(t, kind) === want;
    });
  }
  function tireFormValues() {
    return K.tireNorm({
      브랜드: el("tf_brand") ? el("tf_brand").value : "",
      규격: el("tf_size") ? el("tf_size").value : "",
      수량: el("tf_qty") ? el("tf_qty").value : 0,
      메모: el("tf_memo") ? el("tf_memo").value : ""
    });
  }
  function tireFormMin() {
    var inp = el("tf_min");
    var s = inp ? String(inp.value === null || inp.value === undefined ? "" : inp.value).trim() : "";
    if (!s) return { ok: true, value: K.TIRE_MIN_DEFAULT };
    var n = K.tireMinNum(s);
    return n === null ? { ok: false, value: null } : { ok: true, value: n };
  }
  function tireSaveNew() {
    var v = tireFormValues();
    if (!v.규격) { toast("규격을 적어 주세요", true); var s = el("tf_size"); if (s && s.focus) s.focus(); return; }
    var mn = tireFormMin();
    if (!mn.ok) { toast("부족 기준은 0 ~ 999 사이 숫자로 적어 주세요", true); var mf = el("tf_min"); if (mf && mf.focus) mf.focus(); return; }
    if (tireDup(v, "")) { toast("이미 있는 " + tireNoun() + "입니다 · " + K.tireLabel(v, tireKind()), true); return; }
    var rec = { __key: uid(tireIsFold() ? "ft" : "tr"), 브랜드: v.브랜드, 규격: v.규격, 수량: v.수량, 메모: v.메모, min: mn.value, _sync: "add" };
    if (tireIsFold()) rec._fold = 1;
    tireAll().push(rec);
    tireMarkInit();
    saveData();
    closeSheet();
    if (UI.tab === "stock") render();
    autoPushPending(tireNoun() + " 추가 · " + K.tireLabel(v, tireKind()) + " (수량 " + v.수량 + "개)");
  }
  function tireSaveEdit(key) {
    var t = tireFind(key);
    if (!t) { closeSheet(); return; }
    var v = tireFormValues();
    if (!v.규격) { toast("규격을 적어 주세요", true); var s = el("tf_size"); if (s && s.focus) s.focus(); return; }
    var mn = tireFormMin();
    if (!mn.ok) { toast("부족 기준은 0 ~ 999 사이 숫자로 적어 주세요", true); var mf = el("tf_min"); if (mf && mf.focus) mf.focus(); return; }
    if (tireDup(v, key)) { toast("이미 있는 " + tireNoun() + "입니다 · " + K.tireLabel(v, tireKind()), true); return; }
    t.브랜드 = v.브랜드; t.규격 = v.규격; t.수량 = v.수량; t.메모 = v.메모; t.min = mn.value;
    if (t._sync !== "add") { t._sync = "save"; delete t._delta; }
    saveData();
    closeSheet();
    if (UI.tab === "stock") render();
    autoPushPending(tireNoun() + " 수정 · " + K.tireLabel(v, tireKind()));
  }
  function tireAskDelete(key) {
    var t = tireFind(key);
    if (!t) return;
    var n = K.tireNorm(t);
    var noun = tireNoun();
    var sheetTab = tireIsFold() ? "폴드타이어" : "클린쳐타이어";
    confirmAction({
      title: noun + " 삭제",
      summary: K.tireLabel(n, tireKind()) + " · 수량 " + n.수량 + "개",
      message: "이 " + noun + "를 " + noun + " 목록에서 지웁니다.",
      note: "되돌릴 수 없습니다." + (t._row ? " 구글 시트 " + sheetTab + " 탭의 그 줄도 함께 지워집니다." : " 이 기기에만 있는 " + noun + "입니다."),
      okText: "삭제",
      sheet: !!t._row
    }).then(function (ok) { if (ok) tireDeleteNow(key); });
  }
  function tireDeleteNow(key) {
    var t = tireFind(key);
    if (!t) return;
    var label = K.tireLabel(t, tireKind());
    var hadDetail = tireUi().detail === key;
    if (t._row) { t._sync = "delete"; delete t._delta; }
    else tireSetAll(tireAll().filter(function (x) { return x.__key !== key; }));
    saveData();
    if (UI.tab === "stock") render();
    if (hadDetail) closeSheet(); /* v115: 상세 모달에서 삭제했으면 모달도 닫는다 */
    autoPushPending(tireNoun() + " 삭제 · " + label);
  }
  function tireOrderFallback(text, why) {
    openSheet(
      '<h2 class="sheet-title">📋 주문 필요 목록</h2>' +
      '<p class="sheet-sub">' + h(why || "클립보드에 바로 복사하지 못했습니다. 아래 글을 길게 눌러 전체 복사하세요.") + "</p>" +
      '<textarea id="tireOrderText" class="inp tire-order-text" rows="10" readonly>' + h(text) + "</textarea>" +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="tireOrderSelect">전체 선택</button>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      "</div>"
    );
  }
  function tireCopyOrder() {
    var noun = tireNoun();
    var res = K.tireOrderList(tireAll(), tireKind());
    if (!res.count) { toast("부족한 " + noun + "가 없습니다 · 주문할 " + noun + "가 없어요"); return; }
    var okMsg = "주문 필요 목록 복사 · " + res.count + "종 · " + res.total + "개";
    var fallback = function () {
      tireOrderFallback(res.text);
      toast("자동 복사가 안 돼 목록을 띄웠습니다 · 글을 길게 눌러 복사하세요", true);
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        var pr = navigator.clipboard.writeText(res.text);
        if (pr && pr.then) { pr.then(function () { toast(okMsg); }, function () { fallback(); }); return; }
        toast(okMsg);
        return;
      }
    } catch (e) { }
    fallback();
  }
  /* ---------------------------------------------------------- 9-4. 슈즈 재고 (v112)
     재고조정 상단 `자전거` | `클린쳐타이어` | `폴드타이어` | `슈즈` — 클릿슈즈 실사 93종 · 96켤레.
     완성차·타이어와 완전히 분리된 저장소(S.shoes / UI.shoe). 브랜드별 카드(SHIMANO · GAERNE · SIDI MTB · SIDI 로드).
     한 행: 모델명 | 사이즈 | 색상 | 수량(− 숫자 +) | 메모 | 관리(수정 · 삭제 확인 모달). */
  var SHOE_BRAND_CHIPS = ["SHIMANO", "GAERNE", "SIDI"];
  var SHOE_DIV_CHIPS = ["MTB", "로드"];
  function shoeAll() { return S.shoes || []; }
  function shoeVis() { return K.shoeVisible(shoeAll()); }
  function shoeFind(key) { return shoeAll().filter(function (t) { return t && t.__key === key; })[0] || null; }
  function shoeShownGroups() {
    var ui = UI.shoe;
    var rows = K.shoeFilter(shoeAll(), { q: ui.q || "", group: ui.group || "" });
    return K.shoeGrouped(rows);
  }
  function shoeChipRow(list, target) {
    return '<div class="chip-row tire-chips">' + list.map(function (v) {
      return '<button type="button" class="chip tap" data-act="shoeChip" data-target="' + target + '" data-val="' + h(v) + '">' + h(v) + "</button>";
    }).join("") + "</div>";
  }
  function shoeGroupChipsHtml() {
    var all = shoeVis();
    var sum = K.shoeSummary(shoeAll());
    var sel = UI.shoe.group || "";
    var out = '<button type="button" class="chip tire-group-chip' + (sel ? "" : " on") + '" data-act="shoeGroupChip" data-group="" aria-pressed="' + (sel ? "false" : "true") + '">전체 <b class="num">' + K.comma(all.length) + "</b></button>";
    K.SHOE_GROUPS.forEach(function (g) {
      var on = sel === g;
      var cnt = sum.byGroup && sum.byGroup[g] ? sum.byGroup[g].kinds : 0;
      out += '<button type="button" class="chip tire-group-chip' + (on ? " on" : "") + '" data-act="shoeGroupChip" data-group="' + h(g) + '" aria-pressed="' + (on ? "true" : "false") + '" aria-label="' + h(g + " " + cnt + "종") + '">' +
        h(g) + ' <b class="num">' + K.comma(cnt) + "</b></button>";
    });
    return out;
  }
  /* v113: 슈즈 색상 칸 — 실제 신발 색 도트 1~3개 나란히 + 선명한 색상 라벨(긴 색상은 말줄임 · title 에 원문) */
  function shoeColorCellHtml(color) {
    var txt = String(color == null ? "" : color).trim();
    if (!txt) return "";
    var chips = K.shoeColorChips(txt);
    if (!chips || !chips.length) return h(txt);
    var dots = chips.map(function (c) {
      return '<i class="shoe-dot" style="background:' + c.color + (c.border ? ";box-shadow:inset 0 0 0 1px " + c.border : "") + '"></i>';
    }).join("");
    return '<span class="shoe-colors"><span class="shoe-dots" aria-hidden="true">' + dots + '</span>' +
      '<span class="shoe-color-txt" style="color:' + chips[0].text + '">' + h(txt) + "</span></span>";
  }
  function shoeRowHtml(t) {
    var n = K.shoeNorm(t);
    var memo = String(n.메모 || "").trim();
    var name = K.shoeLabel(n) || "슈즈";
    var conn = sheetConn();
    var linked = !!(conn.url && conn.token);
    /* v114: 행 색상 통일 — 첫 번째 색 토큰(대표 색)의 글씨 톤을 모델명 · 사이즈 · 색상 라벨에 똑같이 입힌다 */
    var tone = K.shoeRowTone(n.색상);
    var toneStyle = tone ? ' style="color:' + tone.text + '"' : "";
    /* v115: 행 전체(모델명·사이즈·색상·메모·가격 등)를 누르면 상세 모달(shoeOpen) · 수량 스텝퍼는 stopPropagation 으로 수량만 조절
       · 관리(수정/삭제) 버튼 열을 없애고 그 자리에 소비자가를 컴팩트하게(115,000) 둔다 — 미확인은 – */
    var price = n.소비자가;
    var priceHtml = price > 0 ? '<span class="shoe-price" title="소비자가">' + K.comma(price) + '</span>' : '<span class="shoe-price none">–</span>';
    return '<article class="shoe-row" data-shoe-row="' + h(t.__key) + '" data-act="shoeOpen" data-key="' + h(t.__key) + '">' +
      '<div class="sc-cell sc-model"' + (n.모델명 ? ' title="' + h(n.모델명) + '"' : "") + '><b class="shoe-model"' + toneStyle + '>' + h(n.모델명 || "모델명 없음") + "</b>" +
        (t._sync && linked ? '<span class="tire-pend">시트 대기</span>' : "") + "</div>" +
      '<div class="sc-cell sc-size"><b class="shoe-size"' + toneStyle + '>' + (n.사이즈 ? h(n.사이즈) : '<span class="muted">–</span>') + "</b></div>" +
      '<div class="sc-cell sc-color"' + (n.색상 ? ' title="' + h(n.색상) + '"' : "") + ">" + shoeColorCellHtml(n.색상) + "</div>" +
      '<div class="sc-cell sc-qty"><span class="tire-stepper">' +
        '<button type="button" class="tire-step minus" data-act="shoeStep" data-key="' + h(t.__key) + '" data-d="-1" aria-label="' + h(name) + ' 1켤레 빼기"' + (n.수량 <= 0 ? " disabled" : "") + ">−</button>" +
        '<input class="inp num tire-qty-inp" id="shoeQty_' + h(t.__key) + '" data-shoe-qty="' + h(t.__key) + '" type="number" min="0" step="1" inputmode="numeric" value="' + n.수량 + '" aria-label="' + h(name) + ' 수량" />' +
        '<button type="button" class="tire-step plus" data-act="shoeStep" data-key="' + h(t.__key) + '" data-d="1" aria-label="' + h(name) + ' 1켤레 더하기">+</button>' +
      "</span></div>" +
      '<div class="sc-cell sc-memo"' + (memo ? ' title="' + h(memo) + '"' : "") + ">" + (memo ? h(memo) : "") + "</div>" +
      '<div class="sc-cell sc-price">' + priceHtml + "</div>" +
      "</article>";
  }
  /* v115: 슈즈 행 클릭 → 상세 모달.
     브랜드·구분 뱃지 · 모델명 · 사이즈 · 색상(도트+라벨) · 소비자가/가격비고 · 현재 수량(−/+ 즉시 조절) · 메모 · [닫기] [삭제] [수정]. */
  function shoeDetailHtml(t) {
    var n = K.shoeNorm(t);
    var memo = String(n.메모 || "").trim();
    var name = K.shoeLabel(n) || "슈즈";
    var tone = K.shoeRowTone(n.색상);
    var toneStyle = tone ? ' style="color:' + tone.text + '"' : "";
    var price = n.소비자가;
    var note = String(n.가격비고 || "").trim();
    var key = h(t.__key);
    var conn = sheetConn();
    var linked = !!(conn.url && conn.token);
    return '<h2 class="sheet-title" id="sheetTitle">슈즈 상세</h2>' +
      '<p class="sheet-sub">재고조정 · 슈즈</p>' +
      '<div class="inv-det shoe-det">' +
        '<div class="det-badges">' +
          '<span class="badge det-badge"' + toneStyle + '>' + h(n.브랜드 || "브랜드 없음") + "</span>" +
          (n.구분 ? '<span class="badge grey">' + h(n.구분) + "</span>" : "") +
          (t._sync && linked ? '<span class="tire-pend">시트 대기</span>' : "") +
        "</div>" +
        '<div class="det-name"' + toneStyle + '>' + h(n.모델명 || "모델명 없음") + "</div>" +
        '<div class="det-price' + (price > 0 ? "" : " unknown") + '"><span>소비자가</span><b class="num" id="shoeDetPrice_' + key + '">' + (price > 0 ? K.won(price) : "미확인") + "</b></div>" +
        (note ? '<p class="det-note"><b>가격비고</b> ' + h(note) + "</p>" : "") +
        '<div class="det-list">' +
          '<div class="det-row"><span class="det-k">사이즈</span><div class="det-v det-size">' + (n.사이즈 ? h(n.사이즈) : "–") + "</div></div>" +
          '<div class="det-row"><span class="det-k">색상</span><div class="det-v">' + (n.색상 ? shoeColorCellHtml(n.색상) : "–") + "</div></div>" +
          '<div class="det-row"><span class="det-k">현재 수량</span><div class="det-v"><span class="tire-stepper">' +
            '<button type="button" id="shoeDetMinus_' + key + '" class="tire-step minus" data-act="shoeStep" data-key="' + key + '" data-d="-1" aria-label="' + h(name) + ' 1켤레 빼기"' + (n.수량 <= 0 ? " disabled" : "") + '>−</button>' +
            '<input class="inp num tire-qty-inp" id="shoeDetQty_' + key + '" data-shoe-qty="' + key + '" type="number" min="0" step="1" inputmode="numeric" value="' + n.수량 + '" aria-label="' + h(name) + ' 수량" />' +
            '<button type="button" class="tire-step plus" data-act="shoeStep" data-key="' + key + '" data-d="1" aria-label="' + h(name) + ' 1켤레 더하기">+</button>' +
          '</span><span class="det-unit">켤레</span></div></div>' +
          '<div class="det-row"><span class="det-k">메모</span><div class="det-v det-memo">' + (memo ? h(memo) : "–") + "</div></div>" +
        "</div>" +
      "</div>" +
      '<div class="detail-actions inv-det-actions">' +
        '<button type="button" class="btn ghost" data-close="1">닫기</button>' +
        '<button type="button" class="btn danger" data-act="shoeDel" data-key="' + key + '">삭제</button>' +
        '<button type="button" class="btn lime" data-act="shoeEdit" data-key="' + key + '">수정</button>' +
      "</div>";
  }
  function openShoeDetail(key) {
    var t = shoeFind(key);
    if (!t) return;
    UI.shoe.detail = key;
    setPageTitle("슈즈 상세");
    openSheet(shoeDetailHtml(t), null);
  }
  /* v115: 상세 모달을 열어 둔 채 수량만 바뀌면 모달 안 숫자·− 버튼 상태를 맞춘다 */
  function syncShoeDetailQty(key) {
    if (UI.shoe.detail !== key) return;
    var t = shoeFind(key);
    if (!t) return;
    var n = K.shoeNorm(t);
    var inp = el("shoeDetQty_" + key);
    if (inp) inp.value = n.수량;
    var minus = el("shoeDetMinus_" + key);
    if (minus) minus.disabled = n.수량 <= 0;
  }
  function shoeGroupHtml(g) {
    var collapsed = !!(UI.shoe.collapsed && UI.shoe.collapsed[g.group]);
    return '<section class="shoe-group' + (collapsed ? " collapsed" : "") + '" data-sgroup="' + h(g.group) + '">' +
      '<button type="button" class="tire-ghead shoe-ghead' + (collapsed ? " collapsed" : "") + '" data-act="shoeGroupToggle" data-group="' + h(g.group) + '" aria-expanded="' + (collapsed ? "false" : "true") + '">' +
        '<span class="tg-caret" aria-hidden="true">' + (collapsed ? "▸" : "▾") + "</span>" +
        '<b class="tg-name">' + h(g.group) + "</b>" +
        '<span class="sg-badge sg-kinds">' + K.comma(g.kinds) + "종</span>" +
        '<span class="sg-badge sg-total">총 <b class="num">' + K.comma(g.qty) + "</b>켤레</span>" +
      "</button>" +
      (collapsed ? "" : '<div class="shoe-grows">' + g.rows.map(shoeRowHtml).join("") + "</div>") +
      "</section>";
  }
  function shoeEmptyHtml() {
    if (!shoeVis().length) return '<div class="empty"><b>아직 등록된 슈즈가 없어요</b>+ 슈즈 추가 로 브랜드 · 모델명 · 사이즈를 넣어 보세요.' +
      '<div class="tire-empty-act"><button type="button" class="btn lime tire-add-btn" data-act="shoeAdd">+ 슈즈 추가</button></div></div>';
    return '<div class="empty"><b>조건에 맞는 슈즈가 없습니다</b>검색어나 브랜드 칩을 바꿔 보세요.</div>';
  }
  function shoeShown() {
    var ui = UI.shoe;
    if (ui.group && !K.SHOE_GROUPS.some(function (g) { return g === ui.group; })) ui.group = "";
    return shoeShownGroups();
  }
  function shoeAllCollapsed(groups) {
    if (!groups || !groups.length) return false;
    return groups.every(function (g) { return !!(UI.shoe.collapsed && UI.shoe.collapsed[g.group]); });
  }
  function refreshShoeList() {
    var groups = shoeShown();
    var box = el("shoeList");
    /* v114: 브랜드 칩으로 한 브랜드만 볼 때 is-solo — 3열 대신 넓게 펼쳐 풀네임 표시 */
    if (box) {
      box.className = "shoe-rows" + (UI.shoe.group ? " is-solo" : "");
      box.innerHTML = groups.length ? groups.map(shoeGroupHtml).join("") : shoeEmptyHtml();
    }
    var cbtn = el("shoeCollapseAll");
    if (cbtn) {
      var allCol = shoeAllCollapsed(groups);
      cbtn.textContent = allCol ? "전체 펼치기" : "전체 접기";
      cbtn.setAttribute("aria-pressed", allCol ? "true" : "false");
      if (groups.length) cbtn.removeAttribute("hidden"); else cbtn.setAttribute("hidden", "hidden");
    }
  }
  function viewShoes() {
    var ui = UI.shoe;
    var sum = K.shoeSummary(shoeAll());
    var groups = shoeShown();
    var allCol = shoeAllCollapsed(groups);
    return '<div class="view-head thin stock-head tire-head">' +
        '<div class="tire-head-actions">' +
          '<button type="button" class="btn sm lime tire-add-btn" data-act="shoeAdd">+ 슈즈 추가</button>' +
        "</div></div>" +
      '<section class="card tire-summary shoe-summary" id="shoeSummary">' +
        '<div class="tire-sum-cards">' +
          '<div class="tire-sum-card"><span>총 슈즈</span><b class="num" id="shoeSumKinds">' + K.comma(sum.kinds) + "</b><small>종</small></div>" +
          '<div class="tire-sum-card"><span>총 수량</span><b class="num" id="shoeSumQty">' + K.comma(sum.totalQty) + "</b><small>켤레</small></div>" +
          '<div class="tire-sum-card shoe-brand-card"><span>브랜드별</span><b class="shoe-brand-sum" id="shoeSumBrand">' + h(sum.brandText || "–") + "</b></div>" +
        "</div>" +
        '<div class="tire-tools">' +
          '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
            '<input id="shoeQ" type="search" placeholder="모델명·색상·사이즈·메모 검색" autocomplete="off" value="' + h(ui.q || "") + '" aria-label="슈즈 검색" /></div>' +
          '<button type="button" class="btn sm ghost tire-collapse-all" id="shoeCollapseAll" data-act="shoeCollapseAll" aria-pressed="' + (allCol ? "true" : "false") + '"' + (groups.length ? "" : " hidden") + ">" + (allCol ? "전체 펼치기" : "전체 접기") + "</button>" +
        "</div>" +
        '<div class="tire-filter-row tire-gchips" role="group" aria-label="브랜드로 보기">' + shoeGroupChipsHtml() + "</div>" +
      "</section>" +
      '<section class="card shoe-list-card">' +
        '<div id="shoeList" class="shoe-rows' + (ui.group ? " is-solo" : "") + '">' + (groups.length ? groups.map(shoeGroupHtml).join("") : shoeEmptyHtml()) + "</div>" +
      "</section>";
  }
  function shoeStep(key, d) {
    var t = shoeFind(key);
    if (!t || !d) return;
    var before = K.shoeNorm(t).수량;
    var next = Math.max(0, before + d);
    if (next === before) return;
    var diff = next - before;
    t.수량 = next;
    if (t._sync === "add" || t._sync === "save") { /* 이미 전체 저장 대기 — 그대로 둔다 */ }
    else {
      t._delta = (Number(t._delta) || 0) + diff;
      if (t._delta === 0) { delete t._sync; delete t._delta; }
      else t._sync = "adjust";
    }
    saveData();
    if (UI.tab === "stock") render();
    syncShoeDetailQty(key); /* v115: 상세 모달을 열어 둔 채 −/+ 해도 모달 숫자가 따라온다 */
    autoPushPending("슈즈 · " + K.shoeLabel(t) + " " + (d > 0 ? "+1" : "−1") + " → " + next + "켤레");
  }
  function shoeSetQty(key, raw) {
    var t = shoeFind(key);
    if (!t) return;
    var before = K.shoeNorm(t).수량;
    var next = Math.max(0, Math.floor(K.num(raw)));
    if (next === before) { if (UI.tab === "stock") render(); syncShoeDetailQty(key); return; }
    t.수량 = next;
    if (t._sync !== "add") { t._sync = "save"; delete t._delta; }
    saveData();
    if (UI.tab === "stock") render();
    syncShoeDetailQty(key); /* v115 */
    autoPushPending("슈즈 · " + K.shoeLabel(t) + " 수량 → " + next + "켤레");
  }
  function shoeFormHtml(mode, t) {
    var isAdd = mode === "add";
    var n = K.shoeNorm(t || {});
    return '<h2 class="sheet-title" id="sheetTitle">' + (isAdd ? "슈즈 추가" : "슈즈 수정") + "</h2>" +
      '<p class="sheet-sub">' + (isAdd ? "브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량과 소비자가를 적으면 됩니다. 모델명과 사이즈는 꼭 적어 주세요." : "브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량 · 메모 · 소비자가 · 가격비고를 고칩니다.") + "</p>" +
      '<form id="formShoeEdit" class="sf-form" data-mode="' + mode + '" data-key="' + h((t && t.__key) || "") + '" autocomplete="off">' +
        '<div class="sf-grid">' +
          field({ id: "shf_brand", label: "브랜드", req: true, value: n.브랜드, ph: "예: SHIMANO · GAERNE · SIDI", after: shoeChipRow(SHOE_BRAND_CHIPS, "shf_brand") }) +
          field({ id: "shf_div", label: "구분", value: n.구분, ph: "SIDI 만: MTB · 로드", after: shoeChipRow(SHOE_DIV_CHIPS, "shf_div") }) +
          field({ id: "shf_model", label: "모델명", req: true, value: n.모델명, ph: "예: RP3 · EAGLE 7 · G.TRAIL" }) +
          field({ id: "shf_size", label: "사이즈", req: true, value: n.사이즈, ph: "예: 42 · 43" }) +
          field({ id: "shf_color", label: "색상", value: n.색상, ph: "예: BLACK · WHITE/BLACK" }) +
          field({ id: "shf_qty", label: "수량 (켤레)", type: "number", inputmode: "numeric", value: String(isAdd ? 1 : n.수량), ph: "1" }) +
          field({ id: "shf_price", label: "소비자가 (원)", type: "number", inputmode: "numeric", value: (n.소비자가 > 0 ? String(n.소비자가) : ""), ph: "예: 115000 · 모르면 비우기" }) +
          field({ id: "shf_pricenote", label: "가격비고", value: n.가격비고, ph: "예: nnxsports 정가 · 2026 · 해외 €139.90", wide: true }) +
          field({ id: "shf_memo", label: "메모", value: n.메모, ph: "예: 빨간 박스 · 검은 박스", wide: true }) +
        "</div>" +
        '<div class="sheet-actions">' +
          '<button class="btn lime" type="submit" id="shfSave">' + (isAdd ? "슈즈 추가 저장" : "수정 저장") + "</button>" +
          '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
        "</div>" +
      "</form>";
  }
  function bindShoeForm(mode, key) {
    var form = el("formShoeEdit");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      if (e && e.preventDefault) e.preventDefault();
      if (mode === "add") shoeSaveNew();
      else shoeSaveEdit(key);
    });
    paintRequired(form);
    var m = el("shf_model");
    if (m && m.focus) m.focus();
  }
  function openShoeAdd() {
    UI.shoe.detail = "";
    setPageTitle("슈즈 추가");
    openSheet(shoeFormHtml("add", {}), function () { bindShoeForm("add", ""); });
  }
  function openShoeEdit(key) {
    var t = shoeFind(key);
    if (!t) return;
    UI.shoe.detail = ""; /* v115: 상세 모달 → 수정 모달로 넘어간다 */
    setPageTitle("슈즈 수정");
    openSheet(shoeFormHtml("edit", t), function () { bindShoeForm("edit", key); });
  }
  function shoeFormValues() {
    return K.shoeNorm({
      브랜드: el("shf_brand") ? el("shf_brand").value : "",
      구분: el("shf_div") ? el("shf_div").value : "",
      모델명: el("shf_model") ? el("shf_model").value : "",
      사이즈: el("shf_size") ? el("shf_size").value : "",
      색상: el("shf_color") ? el("shf_color").value : "",
      수량: el("shf_qty") ? el("shf_qty").value : 1,
      메모: el("shf_memo") ? el("shf_memo").value : "",
      소비자가: el("shf_price") ? el("shf_price").value : "",
      가격비고: el("shf_pricenote") ? el("shf_pricenote").value : ""
    });
  }
  function shoeDup(v, exceptKey) {
    var want = K.shoeIdentity(v);
    return shoeVis().some(function (t) {
      if (t.__key === exceptKey) return false;
      return K.shoeIdentity(t) === want;
    });
  }
  function shoeSaveNew() {
    var v = shoeFormValues();
    if (!v.브랜드) { toast("브랜드를 적어 주세요", true); var b = el("shf_brand"); if (b && b.focus) b.focus(); return; }
    if (!v.모델명) { toast("모델명을 적어 주세요", true); var m = el("shf_model"); if (m && m.focus) m.focus(); return; }
    if (!v.사이즈) { toast("사이즈를 적어 주세요", true); var s = el("shf_size"); if (s && s.focus) s.focus(); return; }
    if (shoeDup(v, "")) { toast("이미 있는 슈즈입니다 · " + K.shoeLabel(v), true); return; }
    var rec = { __key: uid("sh"), 브랜드: v.브랜드, 구분: v.구분, 모델명: v.모델명, 사이즈: v.사이즈, 색상: v.색상, 수량: v.수량, 메모: v.메모, 소비자가: v.소비자가, 가격비고: v.가격비고, _sync: "add" };
    shoeAll().push(rec);
    S.shoesInit = true;
    saveData();
    closeSheet();
    if (UI.tab === "stock") render();
    autoPushPending("슈즈 추가 · " + K.shoeLabel(v) + " (수량 " + v.수량 + "켤레)");
  }
  function shoeSaveEdit(key) {
    var t = shoeFind(key);
    if (!t) { closeSheet(); return; }
    var v = shoeFormValues();
    if (!v.브랜드) { toast("브랜드를 적어 주세요", true); var b = el("shf_brand"); if (b && b.focus) b.focus(); return; }
    if (!v.모델명) { toast("모델명을 적어 주세요", true); var m = el("shf_model"); if (m && m.focus) m.focus(); return; }
    if (!v.사이즈) { toast("사이즈를 적어 주세요", true); var s = el("shf_size"); if (s && s.focus) s.focus(); return; }
    if (shoeDup(v, key)) { toast("이미 있는 슈즈입니다 · " + K.shoeLabel(v), true); return; }
    t.브랜드 = v.브랜드; t.구분 = v.구분; t.모델명 = v.모델명; t.사이즈 = v.사이즈; t.색상 = v.색상; t.수량 = v.수량; t.메모 = v.메모; t.소비자가 = v.소비자가; t.가격비고 = v.가격비고;
    if (t._sync !== "add") { t._sync = "save"; delete t._delta; }
    saveData();
    closeSheet();
    if (UI.tab === "stock") render();
    autoPushPending("슈즈 수정 · " + K.shoeLabel(v));
  }
  function shoeAskDelete(key) {
    var t = shoeFind(key);
    if (!t) return;
    var n = K.shoeNorm(t);
    confirmAction({
      title: "슈즈 삭제",
      summary: K.shoeLabel(n) + " · 수량 " + n.수량 + "켤레",
      message: "이 슈즈를 슈즈 목록에서 지웁니다.",
      note: "되돌릴 수 없습니다." + (t._row ? " 구글 시트 슈즈 탭의 그 줄도 함께 지워집니다." : " 이 기기에만 있는 슈즈입니다."),
      okText: "삭제",
      sheet: !!t._row
    }).then(function (ok) { if (ok) shoeDeleteNow(key); });
  }
  function shoeDeleteNow(key) {
    var t = shoeFind(key);
    if (!t) return;
    var label = K.shoeLabel(t);
    var hadDetail = UI.shoe.detail === key;
    if (t._row) { t._sync = "delete"; delete t._delta; }
    else S.shoes = shoeAll().filter(function (x) { return x.__key !== key; });
    saveData();
    if (UI.tab === "stock") render();
    if (hadDetail) closeSheet(); /* v115: 상세 모달에서 삭제했으면 모달도 닫는다 */
    autoPushPending("슈즈 삭제 · " + label);
  }

  function viewStock() {
    if (UI.stock.tab === "shoes") return stockTabBarHtml() + viewShoes(); /* v112: 슈즈 */
    if (UI.stock.tab === "tire" || UI.stock.tab === "fold") return stockTabBarHtml() + viewStockTire();
    var st = K.stockSummary(invAll(), S.stock);
    var cats = stockCats();
    var brands = K.uniq(invAll().map(function (r) { return r.제조사; })).filter(Boolean).sort(K.cmpText);
    var locColors = { "1층": "#55cbcd", "복층": "#a2e1db", "2층조립": "#ffdbcc", "4층박스": "#fcb9aa" };
    var tiles = LOCS.map(function (l) {
      var on = UI.stock.loc === l;
      return '<button type="button" class="loc-tile' + (on ? " on" : "") + '" data-act="stockLocFilter" data-loc="' + h(l) + '" aria-pressed="' + (on ? "true" : "false") + '" title="' + h(l) + ' 재고만 보기">' +
        '<span class="lt-label"><i style="background:' + locColors[l] + '"></i>' + l + ' <em class="lt-on">만 보는 중</em></span>' +
        '<span class="lt-value num" data-locsum="' + l + '">' + K.comma(st.byLoc[l]) + "<small>대</small></span></button>";
    }).join("");
    var status = UI.stock.status || "in";
    var statusOpts =
      '<option value="in"' + (status === "in" ? " selected" : "") + '>재고 있는 상품</option>' +
      '<option value="all"' + (status === "all" ? " selected" : "") + '>전체</option>' +
      '<option value="out"' + (status === "out" ? " selected" : "") + '>품절</option>';
    function sortOn(v) { return UI.stock.sort === v ? " on" : ""; }

    return stockTabBarHtml() + '<div class="view-head thin stock-head">' +
        '<div class="stock-head-actions">' +
          '<button type="button" class="btn sm stock-log-btn' + (STOCKLOG.open ? " lime" : " ghost") + '" data-act="toggleStockLog" aria-expanded="' + (STOCKLOG.open ? "true" : "false") + '">📋 변경 이력 <b class="num" id="stockLogCount">' + K.comma(K.mergeStockLogs(S.stockLog || [], STOCKLOG.sheet || []).length) + "</b></button>" +
          '<button type="button" class="btn sm lime stock-add-btn" data-act="stockAdd">+ 상품 추가</button>' +
        "</div></div>" +
      '<section class="card stock-summary">' +
        '<div class="ss-top"><b class="num" id="stockTotal">' + K.comma(st.total) + "</b><span>대 · 모델 <span id=\"stockModels\">" + K.comma(st.models) + "</span>종</span>" +
          '<span style="margin-left:auto" class="muted" id="stockChanged"></span></div>' +
        '<div class="stack" id="stockStack">' + LOCS.map(function (l) {
          return '<i data-stack="' + l + '" style="width:' + (st.total ? (st.byLoc[l] / st.total * 100).toFixed(2) : 0) + "%;background:" + locColors[l] + '"></i>';
        }).join("") + "</div>" +
        '<div class="loc-summary">' + tiles + "</div>" +
      "</section>" +
      stockLogCardHtml() +
      '<div class="card stock-filterbar">' +
        '<div class="search-wrap has-clear"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
          '<input id="stockQ" type="search" placeholder="모델명 · 제조사 · 색상 · 사이즈 검색" autocomplete="off" value="' + h(UI.stock.q) + '" />' +
          searchClearHtml("stockQ", UI.stock.q) + "</div>" +
        '<select class="select-mini" id="stockCat" aria-label="상품분류">' + options(cats, UI.stock.cat, "전체 상품분류") + "</select>" +
        '<select class="select-mini" id="stockBrand" aria-label="제조사">' + options(brands, UI.stock.brand, "전체 제조사") + "</select>" +
        '<select class="select-mini" id="stockStatus" aria-label="재고 상태">' + statusOpts + "</select>" +
        '<select class="select-mini" id="stockLoc" aria-label="위치">' + options(LOCS, UI.stock.loc, "전체 위치") + "</select>" +
        '<select class="select-mini" id="stockSortSel" aria-label="정렬">' + stockSortOptions() + "</select>" +
        '<span class="stock-count">조회 결과 <b id="stockCount"></b></span>' +
        '<div class="stock-inches" id="stockInchHost" role="group" aria-label="인치수로 보기">' + stockInchButtonsHtml() + "</div>" +
      "</div>" +
      '<div class="stock-split" id="stockSplit" data-split-root="stock">' +
        '<section class="card stock-table-pane">' +
          '<div class="stock-thead sorts" id="stockSort">' +
            '<button type="button" class="sort-btn' + sortOn("kind") + '" data-act="sort" data-scope="stock" data-v="kind">모델명 / 제조사</button>' +
            '<span>색상 / 사이즈</span>' +
            '<button type="button" class="sort-btn' + sortOn("stock") + '" data-act="sort" data-scope="stock" data-v="stock">총재고</button>' +
            '<button type="button" class="sort-btn' + sortOn("price") + '" data-act="sort" data-scope="stock" data-v="price">소비자가</button>' +
          "</div>" +
          '<div id="stockList" class="stock-rows"></div>' +
        "</section>" +
        '<div class="pane-split stock-split-sep" id="stockSplitSep" data-split="stock" role="separator" aria-orientation="vertical" aria-label="재고 목록과 상세 패널 너비 조절" aria-valuemin="260" aria-valuemax="640" aria-valuenow="368" tabindex="0" title="좌우 드래그로 너비 조절 · 더블클릭 기본값"><span class="pane-split-grip" aria-hidden="true"></span></div>' +
        '<aside class="card stock-detail" id="stockDetail" aria-live="polite"></aside>' +
      "</div>" +
      '<section class="card stock-mobile-pane">' +
        '<div class="list-head"><div class="sec-head" style="margin:0"><h2>재고 목록</h2></div></div>' +
        '<div id="stockListM"></div>' +
      "</section>";
  }

  function stockRowHtml(r, idx) {
    var s = K.stockOf(r, S.stock[r.__key]);
    var changed = !!(S.stock[r.__key] && Object.keys(S.stock[r.__key]).length);
    var locs = LOCS.map(function (l) {
      return '<div class="loc' + (s[l] ? "" : " none") + '"><span class="loc-n">' + l + "</span>" +
        '<span class="cnt"><button type="button" data-act="stk" data-key="' + h(r.__key) + '" data-loc="' + h(l) + '" data-d="-1" aria-label="' + h(l) + ' 줄이기">−</button>' +
        '<b class="' + (s[l] ? "" : "z") + '">' + s[l] + "</b>" +
        '<button type="button" data-act="stk" data-key="' + h(r.__key) + '" data-loc="' + h(l) + '" data-d="1" aria-label="' + h(l) + ' 늘리기">+</button></span></div>';
    }).join("");
    var rb = K.stockRowBrand(r, stockBrandCtx());
    return '<article class="stock-row" data-row="' + h(r.__key) + '">' +
      '<button class="st-main" type="button" data-act="openStock" data-key="' + h(r.__key) + '">' +
        '<span class="st-name">' + h(K.displayModel(r.모델명) || "이름 없음") + (r.색상 ? " <em>" + h(r.색상) + "</em>" : "") + "</span>" +
        '<span class="st-meta">' + h([rb.brand ? (rb.brand + (rb.inferred ? "(추론)" : "")) : "", r.카테고리, r.연식, K.displaySize(r.사이즈)].filter(Boolean).join(" · ")) + "</span>" +
      "</button>" +
      '<div class="st-total' + (s.총재고 ? "" : " zero") + (changed ? " chg" : "") + '"><b>' + s.총재고 + "</b><small>대</small></div>" +
      '<div class="locs">' + locs + "</div>" +
      "</article>";
  }

  /* v50 · 데스크톱 재고표 한 줄 — 모델명/제조사 · 색상/사이즈 · 총재고 · 소비자가 */
  function stockTableRowHtml(r) {
    var s = K.stockOf(r, S.stock[r.__key]);
    var price = K.num(r.권장소비자가격);
    var sel = UI.stock.sel === r.__key;
    var rb = K.stockRowBrand(r, stockBrandCtx());
    var meta = [rb.brand ? (rb.brand + (rb.inferred ? "(추론)" : "")) : "", r.카테고리, r.연식].filter(Boolean).join(" · ") || "–";
    return '<button type="button" class="stock-tr' + (sel ? " on" : "") + '" data-row="' + h(r.__key) + '" data-act="openStock" data-key="' + h(r.__key) + '">' +
      '<span class="stc-model"><b>' + h(K.displayModel(r.모델명) || "이름 없음") + '</b><small>' + h(meta) + '</small></span>' +
      '<span class="stc-var">' + h([r.색상, K.displaySize(r.사이즈)].filter(Boolean).join(" / ") || "–") + '</span>' +
      '<span class="stc-qty num' + (s.총재고 ? "" : " z") + '">' + s.총재고 + '</span>' +
      '<span class="stc-price num">' + (price ? K.won(price) : "–") + '</span></button>';
  }
  /* v87: 같은 브랜드·모델명 묶음 머리줄 — 브랜드 · 모델명 · 총 N대 · M종(그룹 행 수, 2행 이상) · 층별 요약(0인 층 생략)
     v111: '종' 배지 기준을 모든 그룹에 똑같이 그룹 안 행 수(rows.length)로 통일 — 사이즈가 모두 같아도 3줄이면 3종 */
  function stockGroupHeadHtml(g) {
    var locTxt = K.stockGroupLocText(g.byLoc);
    var kinds = g.rows.length >= 2 ? '<span class="sg-badge sg-kinds">' + g.rows.length + "종</span>" : "";
    return '<div class="stock-ghead" data-group-head="' + h(g.key) + '">' +
      '<div class="sg-title"><b class="sg-name">' + (g.brand ? '<span class="sg-brand">' + h(g.brand) + " · </span>" : "") + h(K.displayModel(g.model) || "이름 없음") + '</b>' +
        '<span class="sg-badge sg-total">총 <b class="num">' + K.comma(g.total) + "</b>대</span>" + kinds + "</div>" +
      (locTxt ? '<div class="sg-locs">' + h(locTxt) + "</div>" : "") +
      "</div>";
  }
  /* v87: 그룹 카드 — 같은 브랜드·모델명이 2행 이상일 때만 머리줄을 달고 묶는다. 1행짜리는 기존 한 줄 그대로 */
  function stockGroupHtml(g, rowFn) {
    if (!g.rows.length) return "";
    if (g.rows.length === 1) return rowFn(g.rows[0]);
    return '<section class="stock-group" data-group="' + h(g.key) + '">' + stockGroupHeadHtml(g) +
      g.rows.map(function (r) { return rowFn(r); }).join("") + "</section>";
  }
  /* 오른쪽 상세 패널 — 선택 상품 금액·사양·층별 재고 조정·최근 입출고 이력 (v50) */
  /* 선택한 상품(한 행)의 이력만 — 이 기기 기록은 행 키로, 시트 기록은 모델명+색상+사이즈가
     모두 같은 줄만 돌려준다. 같은 모델명의 다른 색상·사이즈 이력은 섞지 않는다. */
  function stockLogsForRow(r) {
    if (!r) return [];
    var name = String(r.모델명 || "").trim();
    var color = String(r.색상 || "").trim();
    var size = String(r.사이즈 || "").trim();
    return stockLogAll().filter(function (l) {
      if (l.key && l.key === r.__key) return true;
      if (!name) return false;
      if (String(l.모델명 || "").trim() !== name) return false;
      /* 시트 기록은 새로 쌓인 것(색상·사이즈 포함)만 이 상품으로 인정한다 */
      return String(l.색상 || "").trim() === color && String(l.사이즈 || "").trim() === size;
    });
  }
  function stockDetailLogRow(l) {
    var deltaTxt = String(l.차이 == null ? "" : l.차이).trim();
    if (!deltaTxt) {
      var dd = K.num(l.변경후) - K.num(l.변경전);
      deltaTxt = (dd > 0 ? "+" : "") + dd;
    }
    var plus = deltaTxt.charAt(0) !== "-";
    var when = String(l.일시 || "");
    var short = when.length >= 16 ? when.slice(5, 16) : (when || "–");
    var kind = String(l.비고 || "").trim() || (plus ? "입고" : "출고");
    return '<div class="sd-log-row">' +
      '<span class="sd-log-d num">' + h(short) + '</span>' +
      '<span class="sd-log-k">' + h(kind) + '</span>' +
      '<span class="sd-log-l">' + h(l.위치 || "–") + '</span>' +
      '<span class="sd-log-q num ' + (plus ? "plus" : "minus") + '">' + h(deltaTxt) + '</span></div>';
  }
  function stockDetailHtml() {
    var r = BASE.inventory.filter(function (x) { return x.__key === UI.stock.sel; })[0];
    if (!r) {
      return '<div class="sd-empty"><p class="sd-empty-t">상품을 선택해 주세요</p>' +
        '<p class="sd-empty-s">왼쪽 표에서 행을 누르면 상세 사양과 층별 재고 조정, 최근 입출고 이력이 여기 표시됩니다.</p></div>';
    }
    var s = K.stockOf(r, S.stock[r.__key]);
    var price = K.num(r.권장소비자가격);
    var locs = LOCS.map(function (l, i) {
      return '<div class="sd-loc l' + (i + 1) + '"><span>' + h(l) + '</span>' +
        '<div class="sd-loc-ctl"><button type="button" data-act="stk" data-key="' + h(r.__key) + '" data-loc="' + h(l) + '" data-d="-1" aria-label="' + h(l) + ' 줄이기">−</button>' +
        '<b class="num">' + s[l] + '</b>' +
        '<button type="button" data-act="stk" data-key="' + h(r.__key) + '" data-loc="' + h(l) + '" data-d="1" aria-label="' + h(l) + ' 늘리기">+</button></div></div>';
    }).join("");
    var specs = [["프레임", r.프레임], ["변속", r.변속], ["브레이크", r.브레이크], ["무게", r.무게], ["권장 키", r.권장키], ["비고", r.비고]].map(function (x) {
      var v = String(x[1] || "").trim();
      return '<div class="sd-spec"><span>' + h(x[0]) + '</span><b title="' + h(v) + '">' + h(v || "–") + "</b></div>";
    }).join("");
    var allLogs = stockLogsForRow(r);
    var logs = allLogs.slice(0, 8);
    var rb = K.stockRowBrand(r, stockBrandCtx());
    var dmeta = [rb.brand ? (rb.brand + (rb.inferred ? " (추론)" : "")) : "", r.카테고리, r.연식].filter(Boolean).join(" · ") || "–";
    return '<div class="sd-head">' +
        '<div class="sd-title"><b class="sd-name">' + h(K.displayModel(r.모델명) || "이름 없음") + '</b>' +
          '<span class="sd-meta">' + h(dmeta) + "</span></div>" +
        '<div class="sd-price"><span>소비자가</span><b class="num">' + (price ? K.won(price) : "–") + "</b></div>" +
      "</div>" +
      '<div class="sd-tags">' +
        (r.색상 ? '<span class="badge grey">' + h(r.색상) + "</span>" : "") +
        (r.사이즈 ? '<span class="badge grey">' + h(K.displaySize(r.사이즈)) + "</span>" : "") +
      "</div>" +
      '<div class="sd-toolrow">' +
        '<button type="button" class="btn sm lime sd-edit" data-act="stockEdit" data-key="' + h(r.__key) + '">상품 수정</button>' +
        (K.rowOf(r) !== null ? '<span class="sd-rowno num">시트 ' + K.rowOf(r) + "행</span>" : "") +
      "</div>" +
      '<div class="sd-locs">' + locs +
        '<div class="sd-loc total"><span>총재고</span><b class="num">' + s.총재고 + "</b></div>" +
      "</div>" +
      '<div class="sd-sec-h"><b>상품 상세사양</b></div>' +
      '<div class="sd-specs">' + specs + "</div>" +
      '<div class="sd-sec-h"><b>최근 입출고 이력</b>' +
        '<button type="button" class="sd-refresh" data-act="stockLogRefresh" title="재고이력 새로고침" aria-label="재고이력 새로고침">↻</button></div>' +
      (logs.length
        ? '<div class="sd-log-head"><span>일자</span><span>구분</span><span>위치</span><span>수량</span></div>' + logs.map(stockDetailLogRow).join("")
        : '<p class="sd-log-empty">' + (STOCKLOG.loading ? "불러오는 중…" : "이 상품의 입출고 이력이 없습니다.") + "</p>") +
      (allLogs.length > logs.length ? '<p class="sd-log-more">최근 ' + logs.length + "건 · 전체 " + K.comma(allLogs.length) + "건</p>" : "");
  }
  function paintStockDetail() {
    var box = el("stockDetail");
    if (!box) return;
    box.innerHTML = stockDetailHtml();
  }
  function selectStock(key) {
    UI.stock.sel = key;
    $$(".stock-tr").forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-key") === key); });
    paintStockDetail();
    ensureStockLog();
  }

  function refreshStockList() {
    var allInv = invAll();
    /* v121: 다른 필터(검색·분류·제조사·위치·재고상태)를 먼저 적용한 목록에서 칩과 인치 필터를 함께 계산한다.
       → 칩 숫자(보유 대수)는 반드시 클릭 후 목록의 총재고 합과 같고, 0인 인치는 칩에 아예 나오지 않는다. */
    var base = stockFilterBase(allInv);
    var inches = K.stockInchSummary(base, S.stock);
    /* 지금 필터 기준으로 보유 인치가 사라졌으면 인치 선택도 푼다 */
    if (UI.stock.inch && !inches.some(function (x) { return x.inch === UI.stock.inch; })) UI.stock.inch = "";
    var list = base;
    if (UI.stock.inch) {
      var wmap = K.stockWheelMap(allInv);
      list = base.filter(function (r) {
        var k = (r.__key != null) ? String(r.__key) : String(allInv.indexOf(r));
        return wmap[k] === UI.stock.inch;
      });
    }
    list = K.stockSort(list, UI.stock.sort, S.stock);
    /* v121: 인치·필터를 바꿔 지금 목록에 없는 상품이 선택돼 있으면 선택을 풀어 이전 상세 패널을 닫는다 */
    if (UI.stock.sel && !list.some(function (r) { return r.__key === UI.stock.sel; })) UI.stock.sel = null;
    /* v122: 그룹은 페이지로 자른 목록이 아니라 필터된 전체 목록(list)으로 묶는다 —
       페이지 경계에서 같은 그룹이 잘려 한 줄만 따로 떠 보이는 일(재고순 · 이름순 등)을 없앤다.
       페이지에는 limit 번째 줄이 속한 그룹까지 통째로 보여 준다. */
    STOCK_BCTX = K.stockBrandInfer(allInv);
    var allGroups = K.stockGroups(list, S.stock, STOCK_BCTX);
    /* v57: 방금 추가한 상품이 목록 뒤쪽(다음 페이지)에 있어도 바로 보이게 페이지를 맞춘다.
       v122: 추론으로 합쳐진 그룹이 섞여도 맞도록 원래 목록 위치가 아니라 그룹 순서의 누적 줄 수로 계산한다. */
    if (UI.stock.reveal) {
      var cumR = 0;
      for (var gv = 0; gv < allGroups.length; gv++) {
        if (allGroups[gv].rows.some(function (r) { return r.__key === UI.stock.reveal; })) {
          UI.stock.page = Math.max(UI.stock.page, Math.floor(cumR / 40) + 1);
          UI.stock.reveal = null;
          break;
        }
        cumR += allGroups[gv].rows.length;
      }
    }
    var limit = UI.stock.page * 40;
    var groups = [], shownN = 0, gi;
    for (gi = 0; gi < allGroups.length; gi++) {
      if (shownN >= limit && groups.length) break;
      groups.push(allGroups[gi]);
      shownN += allGroups[gi].rows.length;
    }
    var moreHtml = list.length > shownN
      ? '<div class="more-row"><button type="button" data-act="more" data-scope="stock">' + K.comma(list.length - shownN) + "종 더 보기</button></div>"
      : "";
    var emptyHtml = '<div class="empty"><b>조건에 맞는 재고가 없습니다</b>검색어나 필터를 바꿔 보세요.</div>';
    var box = el("stockList");
    if (box) box.innerHTML = list.length ? groups.map(function (g) { return stockGroupHtml(g, stockTableRowHtml); }).join("") + moreHtml : emptyHtml;
    var boxM = el("stockListM");
    if (boxM) boxM.innerHTML = list.length ? groups.map(function (g) { return stockGroupHtml(g, function (r) { return stockRowHtml(r); }); }).join("") + moreHtml : emptyHtml;
    var cnt = el("stockCount");
    if (cnt) cnt.textContent = K.comma(list.length) + "종" +
      (UI.stock.loc ? " · " + UI.stock.loc + "만" : "") +
      (UI.stock.inch ? " · " + K.inchLabel(UI.stock.inch) + "만" : "");
    syncStockInchUi();
    paintStockDetail();
  }

  /* v70: 층별 위치 버튼·드롭다운 활성 상태 동기화 */
  function syncStockLocUi() {
    var sel = el("stockLoc");
    if (sel) sel.value = UI.stock.loc || "";
    $$('.loc-tile[data-loc]').forEach(function (b) {
      var on = (b.getAttribute("data-loc") || "") === (UI.stock.loc || "");
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function bindStock() {
    /* v99: 타이어 검색창 — 입력하는 대로 목록 카드만 다시 그린다 */
    var tireQ = el("tireQ"), tireQTimer;
    if (tireQ) tireQ.addEventListener("input", function () {
      clearTimeout(tireQTimer);
      tireQTimer = setTimeout(function () { tireUi().q = tireQ.value; refreshTireList(); }, 110);
    });
    /* v112: 슈즈 검색창 — 입력하는 대로 브랜드 카드 목록만 다시 그린다 */
    var shoeQ = el("shoeQ"), shoeQTimer;
    if (shoeQ) shoeQ.addEventListener("input", function () {
      clearTimeout(shoeQTimer);
      shoeQTimer = setTimeout(function () { UI.shoe.q = shoeQ.value; refreshShoeList(); }, 110);
    });
    var q = el("stockQ"), timer;
    if (q) {
      /* v120: render 로 다시 그린 화면에서도 입력칸이 검색 상태(UI.stock.q)와 100% 같도록 맞춘다 */
      q.value = UI.stock.q || "";
      paintSearchClear("stockQClear", UI.stock.q);
      q.addEventListener("input", function () {
        paintSearchClear("stockQClear", q.value);
        clearTimeout(timer);
        timer = setTimeout(function () { UI.stock.q = q.value; UI.stock.page = 1; refreshStockList(); }, 110);
      });
    }
    ["stockCat", "stockBrand", "stockStatus", "stockLoc"].forEach(function (id) {
      var node = el(id);
      if (!node) return;
      node.addEventListener("change", function (e) {
        if (id === "stockCat") UI.stock.cat = e.target.value;
        if (id === "stockBrand") UI.stock.brand = e.target.value;
        if (id === "stockStatus") UI.stock.status = e.target.value || "in";
        if (id === "stockLoc") { UI.stock.loc = e.target.value; syncStockLocUi(); }
        UI.stock.page = 1;
        refreshStockList();
      });
    });
    var sortSel = el("stockSortSel");
    if (sortSel) sortSel.addEventListener("change", function (e) {
      UI.stock.sort = (e.target && e.target.value) || "kind";
      UI.stock.page = 1;
      syncStockSortUi();
      refreshStockList();
    });
    refreshStockList();
    refreshStockSummary();
    syncStockSortUi();
    syncStockLocUi();
    var slq = el("stockLogQ"), slLoc = el("stockLogLoc"), slTimer;
    if (slq) slq.addEventListener("input", function () {
      clearTimeout(slTimer);
      slTimer = setTimeout(function () { STOCKLOG.q = slq.value; refreshStockLogList(); }, 110);
    });
    if (slLoc) slLoc.addEventListener("change", function () { STOCKLOG.loc = slLoc.value; refreshStockLogList(); });
    refreshStockLogList();
    ensureStockLog();
    ensureInventoryFresh(false); /* v53: 시트에서 직접 고친 재고도 재고 탭을 열면 바로 최신으로 */
  }

  /* ---------------------------------------------------------- 9-2. 재고 변경 이력 (v36)
     재고를 조정할 때마다 이 기기에 바로 기록하고, 시트의 '재고이력' 탭에도 함께 남긴다. */
  function stockLogRecord(row, loc, before, after, note) {
    if (!S.stockLog) S.stockLog = [];
    var diff = after - before;
    var rec = {
      id: uid("sl"),
      ts: Date.now(),
      일시: K.dateTime(),
      모델명: row.모델명 || "",
      색상: row.색상 || "",
      사이즈: row.사이즈 || "",
      수입사: row.제조사 || row.수입사 || "",
      위치: loc,
      변경전: before,
      변경후: after,
      차이: (diff > 0 ? "+" : "") + diff,
      담당자: SET.staff || DEF.staff || "고상일",
      비고: note || "",
      key: row.__key,
      synced: false
    };
    S.stockLog.unshift(rec);
    if (S.stockLog.length > 500) S.stockLog.length = 500;
    return rec;
  }
  function stockLogAll() { return K.mergeStockLogs(S.stockLog || [], STOCKLOG.sheet || []); }
  function stockLogCardHtml() {
    var conn = sheetConn();
    return '<section class="card stock-log-card" id="stockLogCard"' + (STOCKLOG.open ? "" : " hidden") + '>' +
      '<div class="sl-head"><div class="sl-title"><strong>📋 재고 변경 이력</strong>' +
        '<small id="stockLogSub">' + (conn.url && conn.token ? "이 기기 + 시트" : "이 기기 기록") + '</small></div>' +
        '<div class="sl-actions"><button type="button" class="btn sm ghost" data-act="stockLogRefresh">↻ 새로고침</button>' +
        '<button type="button" class="btn sm" data-act="toggleStockLog">닫기</button></div></div>' +
      '<div class="sl-tools">' +
        '<div class="search-wrap"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>' +
          '<input id="stockLogQ" type="search" placeholder="모델명 · 담당자 · 비고 검색" autocomplete="off" value="' + h(STOCKLOG.q || "") + '" /></div>' +
        '<select class="select-mini" id="stockLogLoc">' + options(LOCS, STOCKLOG.loc || "", "위치 전체") + "</select>" +
      '</div>' +
      '<p class="hint" id="stockLogHint" style="margin:6px 0 8px"></p>' +
      '<div id="stockLogList" class="sl-list"></div>' +
    "</section>";
  }
  function stockLogRowHtml(l) {
    var deltaTxt = String(l.차이 == null ? "" : l.차이).trim();
    if (!deltaTxt) deltaTxt = (K.num(l.변경후) - K.num(l.변경전) > 0 ? "+" : "") + (K.num(l.변경후) - K.num(l.변경전));
    var plus = deltaTxt.charAt(0) !== "-";
    var when = String(l.일시 || "");
    var short = when.length >= 16 ? when.slice(5, 16) : when;
    return '<div class="sl-row">' +
      '<div class="sl-main">' +
        '<div class="sl-top"><b>' + h(l.모델명 || "모델 미기재") + "</b>" +
          (l.색상 || l.사이즈 ? ' <span class="sl-var">' + h([l.색상, l.사이즈].filter(Boolean).join(" / ")) + "</span>" : "") +
          (l.수입사 ? ' <em>' + h(l.수입사) + "</em>" : "") +
          (l.synced ? "" : ' <span class="badge grey">시트 대기</span>') + "</div>" +
        '<div class="sl-meta"><span class="badge s1">' + h(l.위치 || "–") + '</span>' +
          '<span class="sl-qty num">' + K.num(l.변경전) + " → " + K.num(l.변경후) + "</span>" +
          '<span class="badge ' + (plus ? "s5" : "s4") + '">' + h(deltaTxt) + "</span>" +
          (l.담당자 ? '<span class="sl-who">' + h(l.담당자) + "</span>" : "") +
          (l.비고 ? '<span class="sl-note">' + h(l.비고) + "</span>" : "") + "</div>" +
      "</div>" +
      '<div class="sl-time num" title="' + h(when) + '">' + h(short) + "</div></div>";
  }
  function refreshStockLogList() {
    var all = stockLogAll();
    var cnt = el("stockLogCount");
    if (cnt) cnt.textContent = K.comma(all.length);
    var box = el("stockLogList");
    if (!box) { paintStockDetail(); return; }
    var list = K.filterStockLogs(all, STOCKLOG.q, STOCKLOG.loc);
    var hint = el("stockLogHint");
    var pendingN = (S.stockLog || []).filter(function (l) { return l.synced === false; }).length;
    if (hint) {
      hint.textContent = (STOCKLOG.q || STOCKLOG.loc ? "찾은 이력 " + K.comma(list.length) + "건 · " : "") + "전체 " + K.comma(all.length) + "건" +
        (pendingN ? " · 시트 미반영 " + pendingN + "건" : "") +
        (STOCKLOG.loading ? " · 시트에서 불러오는 중…" : (STOCKLOG.fetchedAt ? " · 시트 최신화 " + new Date(STOCKLOG.fetchedAt).toTimeString().slice(0, 5) : ""));
    }
    var limit = 80;
    var shown = list.slice(0, limit);
    var conn = sheetConn();
    box.innerHTML = shown.length
      ? shown.map(stockLogRowHtml).join("") + (list.length > shown.length
        ? '<div class="more-row"><span class="muted">' + K.comma(list.length - shown.length) + "건 더 있습니다 · 검색이나 위치 필터로 좁혀 보세요</span></div>"
        : "")
      : '<div class="empty"><b>' + (all.length ? "조건에 맞는 이력이 없습니다" : "재고 변경 이력이 없습니다") + "</b>" +
        (all.length ? "검색어나 위치 필터를 바꿔 보세요." : (conn.url && conn.token ? "재고를 + − 로 조정하면 여기에 바로 기록됩니다." : "재고를 + − 로 조정하면 이 기기에 바로 기록됩니다.")) + "</div>";
    paintStockDetail();
  }
  function applyStockLogData(j) {
    var d = (j && (j.data || j.stock_log)) || {};
    var cols = d.cols || [], rows = d.rows || [];
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var o = {};
      for (var c = 0; c < cols.length; c++) o[cols[c]] = rows[i][c];
      out.push(o);
    }
    STOCKLOG.sheet = out;
  }
  function pullStockLog(conn, fresh) {
    if (STOCKLOG.loading) return Promise.resolve(null);
    STOCKLOG.loading = true;
    refreshStockLogList();
    var url = sheetApiUrl(conn, "action=tab&tab=stock_log&compact=1" + (fresh ? "&fresh=1" : ""));
    return fetchJson(url, 15000).then(function (r) {
      STOCKLOG.loading = false;
      STOCKLOG.fetchedAt = Date.now();
      applyStockLogData(r.data);
      refreshStockLogList();
      return r;
    }).catch(function (err) {
      STOCKLOG.loading = false;
      refreshStockLogList();
      if (fresh) toast("재고 이력 새로고침 실패 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true);
      return null;
    });
  }
  function ensureStockLog() {
    var conn = sheetConn();
    if (!conn.url || !conn.token || STOCKLOG.loading) return;
    if (Date.now() - STOCKLOG.fetchedAt < 25000) return;
    pullStockLog(conn, false);
  }
  function refreshStockLogFromSheet(btn) {
    var conn = sheetConn();
    if (!conn.url || !conn.token) { toast("설정에서 시트 주소를 먼저 넣어 주세요", true); return; }
    if (btn) btn.disabled = true;
    var done = function (r) {
      if (btn) btn.disabled = false;
      if (r) toast("재고 변경 이력을 시트에서 불러왔습니다 · " + K.comma(stockLogAll().length) + "건");
    };
    if (pendingCount() > 0) {
      pushChain = pushChain.then(function () { return pushLocal(conn); }).then(function () {
        return pullStockLog(conn, true);
      }).then(done).catch(function () { done(null); });
      return;
    }
    pullStockLog(conn, true).then(done);
  }

  function refreshStockSummary() {
    var st = K.stockSummary(invAll(), S.stock);
    var t = el("stockTotal");
    if (t) t.textContent = K.comma(st.total);
    var sm = el("stockModels"); /* v57: 새로 받은 재고에 행이 늘거나 줄면 모델 수 표시도 함께 갱신 */
    if (sm) sm.textContent = K.comma(st.models);
    LOCS.forEach(function (l) {
      var node = document.querySelector('[data-locsum="' + l + '"]');
      if (node) node.innerHTML = K.comma(st.byLoc[l]) + "<small>대</small>";
      var bar = document.querySelector('[data-stack="' + l + '"]');
      if (bar) bar.style.width = (st.total ? (st.byLoc[l] / st.total * 100).toFixed(2) : 0) + "%";
    });
    var ch = el("stockChanged");
    if (ch) {
      var n = Object.keys(S.stock).length;
      ch.textContent = n ? "조정 " + n + "종" : "";
    }
  }

  function applyStock(key, loc, d) {
    var row = BASE.inventory.filter(function (r) { return r.__key === key; })[0];
    if (!row) return;
    var cur = K.stockOf(row, S.stock[key]);
    var before = cur[loc];
    var next = Math.max(0, cur[loc] + d);
    var delta = next - K.num(row[loc]);
    S.stock[key] = S.stock[key] || {};
    if (delta === 0) delete S.stock[key][loc];
    else S.stock[key][loc] = delta;
    if (!Object.keys(S.stock[key]).length) delete S.stock[key];
    markStockPending(key);
    /* v36: 실제 수량이 바뀐 경우에만 변경 이력을 한 줄 남긴다 (0에서 − 를 눌러 그대로면 기록 안 함) */
    if (next !== before) stockLogRecord(row, loc, before, next, "");
    saveData();
    refreshStockList();
    refreshStockSummary();
    refreshStockLogList();
    updateSync();
    autoPushPending("재고 조정 · " + (row.모델명 || "상품") + (row.색상 ? " " + row.색상 : "") + " " + loc + " " + (d > 0 ? "+1" : "−1") + " → " + next + "대");
  }

  /* ---------------------------------------------------------- 10. 화면: 업무리포트 (시트 '업무리포트' 탭) */
  function taskDone(t) {
    if (S.done[t.__key] !== undefined) return !!S.done[t.__key];
    return String(t.구분 || "").indexOf("3.") === 0 || String(t.구분 || "").indexOf("완료") >= 0;
  }
  function isTaskDone(t) { return taskDone(t); }

  function viewTask() {
    var groups = SUG.taskGroups || ["1. 진행대기", "3. 진행완료"];
    var scopes = SUG.taskScopes || [];
    var editing = !!(EDIT && EDIT.kind === "task");
    var people = [];
    (SUG.staff || []).concat(tasksAll().map(function (t) { return t.담당자; })).forEach(function (v) {
      String(v || "").split(/[,\s·]+/).forEach(function (n) {
        n = n.trim();
        if (n && people.indexOf(n) < 0) people.push(n);
      });
    });
    people = people.slice(0, 8);
    return '<form id="formTask" class="card task-add" autocomplete="off">' +
        '<div class="ta-grid">' +
          /* v69: 업무리포트 본문 — 여러 줄 입력 (Enter 로 줄바꿈, 기본 5줄) */
          field({ id: "t_title", key: "title", label: "업무", ph: "2층 리퍼 재고 매장 구성하기", wide: true, type: "textarea", rows: 5 }) +
          field({ id: "t_who", key: "who", label: "담당자", value: SET.staff || "고상일" }) +
          field({ id: "t_scope", key: "scope", label: "범주", type: "select", options: options(scopes, DEF.taskScope || "", "선택 없음") }) +
          field({ id: "t_start", key: "start", label: "시작", type: "date", value: K.today() }) +
          field({ id: "t_due", key: "due", label: "마감", type: "date", value: K.today() }) +
          (editing ? field({ id: "t_group", key: "group", label: "구분", type: "select", options: options(groups, "") }) : "") +
          (editing ? field({ id: "t_memo", key: "memo", label: "진행 메모", ph: "진행 상황 메모", wide: true, type: "textarea", rows: 3 }) : "") +
          (editing ? field({ id: "t_note", key: "note", label: "비고", ph: "비고", wide: true, type: "textarea", rows: 2 }) : "") +
        "</div>" +
        '<div class="form-actions"><button class="btn lime" type="submit">' + (editing ? "수정 저장" : "업무 추가") + "</button>" +
          (editing ? '<button class="btn ghost" type="button" data-act="cancelEdit">취소</button>' : "") + "</div>" +
      "</form>" +
      '<section class="card">' +
        '<div class="list-head" style="padding-bottom:0"><div class="chip-row" id="taskGroups">' +
          '<button type="button" class="chip' + (UI.task.group ? "" : " on") + '" data-act="taskGroup" data-v="">전체</button>' +
          groups.map(function (g) {
            return '<button type="button" class="chip' + (UI.task.group === g ? " on" : "") + '" data-act="taskGroup" data-v="' + h(g) + '">' + h(g.replace(/^\d+\.\s*/, "")) + "</button>";
          }).join("") + "</div>" +
          '<div class="chip-row" id="taskWho" style="margin-top:6px">' +
          '<button type="button" class="chip' + (UI.task.who ? "" : " on") + '" data-act="taskWho" data-v="">담당자 전체</button>' +
          people.map(function (p) {
            return '<button type="button" class="chip' + (UI.task.who === p ? " on" : "") + '" data-act="taskWho" data-v="' + h(p) + '">' + h(p) + "</button>";
          }).join("") + "</div></div>" +
        "</div>" +
        '<div id="taskList" style="margin-top:10px"></div>' +
      "</section>";
  }

  function taskRow(t) {
    var done = taskDone(t);
    return '<div class="task-row' + (done ? " done" : "") + '">' +
      '<button type="button" class="tick' + (done ? " on" : "") + '" data-act="taskToggle" data-key="' + h(t.__key) + '" aria-label="완료 전환">' + (done ? '<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>' : "") + "</button>" +
      '<button type="button" class="st-main" data-act="openTask" data-key="' + h(t.__key) + '"><div class="tk-title">' + h(t.진행업무) + "</div>" +
        '<div class="tk-meta"><span>' + h(t.담당자 || "담당 미정") + "</span>" +
        (t.범주 ? "<span>· " + h(t.범주) + "</span>" : "") +
        (t.마감일 ? "<span>· " + h(K.shortDate(t.시작일) || "–") + "–" + h(K.shortDate(t.마감일)) + "</span>" : "") + "</div></button>" +
      '<div class="tk-right">' + (done ? '<span class="badge grey">완료</span>' : dueBadge(t.마감일)) + "</div></div>";
  }

  function refreshTaskList() {
    var list = tasksAll().slice();
    if (UI.task.group) list = list.filter(function (t) { return t.구분 === UI.task.group; });
    if (UI.task.who) list = list.filter(function (t) { return String(t.담당자 || "").indexOf(UI.task.who) >= 0; });
    var groups = [];
    list.forEach(function (t) {
      var g = t.구분 || "기타";
      if (groups.indexOf(g) < 0) groups.push(g);
    });
    groups.sort();
    var box = el("taskList");
    if (!box) return;
    if (!list.length) {
      box.innerHTML = '<div class="empty"><b>표시할 업무가 없습니다</b>위에서 새 업무를 추가해 보세요.</div>';
      return;
    }
    box.innerHTML = groups.map(function (g) {
      var items = list.filter(function (t) { return (t.구분 || "기타") === g; });
      /* v70: 진행완료 섹션은 최신순(최신 날짜가 맨 위 → 아래로). 진행대기 등 나머지는 기존 마감일 오름차순 그대로. */
      var doneGroup = g.indexOf("3.") === 0 || g.indexOf("완료") >= 0;
      if (doneGroup) items = K.sortDoneTasks(items);
      else items.sort(function (a, b) { return String(a.마감일 || "9999").localeCompare(String(b.마감일 || "9999")); });
      var open = items.filter(function (t) { return !taskDone(t); }).length;
      return '<div class="group-head">' + h(g) + '<span class="cnt-badge">' + open + "/" + items.length + "</span></div>" +
        items.map(taskRow).join("");
    }).join("");
  }

  function bindTask() {
    var form = el("formTask");
    if (!form) return;
    suggest(el("t_who"), staffList);
    suggest(el("t_title"), function (q) { return K.rank(TASK_TITLES, q, 6); });
    if (EDIT && EDIT.kind === "task") {
      var cur = findRecord("task", EDIT.key);
      if (cur) {
        el("t_title").value = cur.진행업무 || "";
        el("t_who").value = cur.담당자 || SET.staff || "";
        setSelectValue(el("t_scope"), cur.범주 || "");
        el("t_start").value = cur.시작일 || "";
        el("t_due").value = cur.마감일 || "";
        setSelectValue(el("t_group"), cur.구분 || "");
        if (el("t_memo")) el("t_memo").value = cur.진행메모 || "";
        if (el("t_note")) el("t_note").value = cur.비고 || "";
        setPageTitle("업무리포트 수정");
      }
    }
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var title = el("t_title").value.trim();
      if (!title) { toast("업무 내용을 적어 주세요", true); el("t_title").focus(); return; }
      if (EDIT && EDIT.kind === "task") { saveTaskEdit(title); return; }
      var rec = {
        id: uid("t"),
        _ts: Date.now(),
        구분: DEF.taskGroup || "1. 진행대기",
        범주: el("t_scope").value,
        진행업무: title,
        시작일: el("t_start").value || K.today(),
        마감일: el("t_due").value || K.today(),
        진행메모: "",
        담당자: el("t_who").value.trim() || SET.staff || "고상일",
        비고: "",
        synced: false
      };
      rec.__key = rec.id;
      S.tasks.unshift(rec);
      saveData();
      form.reset();
      el("t_who").value = SET.staff || "고상일";
      el("t_start").value = K.today();
      el("t_due").value = K.today();
      refreshTaskList();
      updateSync();
      autoPushPending("업무 추가 · " + title.replace(/\s+/g, " ").slice(0, 18));
    });
    refreshTaskList();
  }

  function saveTaskEdit(title) {
    var rec = findRecord("task", EDIT.key);
    if (!rec) { EDIT = null; toast("수정할 업무를 찾지 못했습니다", true); render(); return; }
    var gsel = el("t_group");
    var fields = {
      구분: gsel ? gsel.value : (rec.구분 || "1. 진행대기"),
      범주: el("t_scope").value,
      진행업무: title,
      시작일: el("t_start").value || rec.시작일 || K.today(),
      마감일: el("t_due").value || rec.마감일 || K.today(),
      진행메모: el("t_memo") ? el("t_memo").value.trim() : (rec.진행메모 || ""),
      담당자: el("t_who").value.trim() || SET.staff || "고상일",
      비고: el("t_note") ? el("t_note").value.trim() : (rec.비고 || "")
    };
    var local = isLocalRecord("task", rec);
    var expect = EDIT.orig ? K.expectFields("task", EDIT.orig) : K.expectFields("task", rec);
    updateRecord(rec, fields);
    /* 완료 체크(S.done)가 남아 있으면 바꾼 구분에 맞춘다 */
    if (S.done && S.done[rec.__key] !== undefined) {
      S.done[rec.__key] = String(fields.구분 || "").indexOf("3.") === 0 || String(fields.구분 || "").indexOf("완료") >= 0;
    }
    var queued = false;
    if (K.rowOf(rec) !== null) {
      if (!local || rec.synced) queued = queueEdit("task", rec, fields, expect);
    } else if (!local) {
      saveLocalPatch("task", rec, fields);
    }
    saveData();
    finishEdit("task", el("formTask"), "업무 수정 · " + title.replace(/\s+/g, " ").slice(0, 18), queued);
  }

  /* ---------------------------------------------------------- 10-2. 삭제·비우기 확인 모달 (v75)
     삭제·초기화·되돌리기처럼 되돌릴 수 없거나 저장된 항목이 사라지는 동작 앞에 한 번 더 묻는다.
     · [취소] 가 기본(포커스) · Esc · 바깥(어두운 배경) 클릭 → 취소
     · 구글 시트에 바로 반영되는 삭제면 "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다." 를 함께 보여 준다 */
  var CONFIRM = { resolve: null, prevFocus: null };
  function confirmIsOpen() { return !!(CONFIRM && CONFIRM.resolve); }
  function confirmClose(ok) {
    var cur = CONFIRM;
    CONFIRM = { resolve: null, prevFocus: null };
    var cf = el("cf");
    if (cf) cf.hidden = true;
    if (cur.prevFocus && cur.prevFocus.focus) { try { cur.prevFocus.focus(); } catch (e) { } }
    if (cur.resolve) { try { cur.resolve(!!ok); } catch (e) { } }
  }
  function confirmAction(opts) {
    opts = opts || {};
    if (confirmIsOpen()) return Promise.resolve(false);
    var cf = el("cf");
    if (!cf) return Promise.resolve(false);
    var title = el("cfTitle"), sum = el("cfSummary"), msg = el("cfMsg");
    var warn = el("cfWarn"), note = el("cfNote"), ok = el("cfOk"), cancel = el("cfCancel");
    if (title) title.textContent = opts.title || "삭제 확인";
    var sumTxt = String(opts.summary == null ? "" : opts.summary).trim();
    if (sum) { sum.textContent = sumTxt; sum.hidden = !sumTxt; }
    if (msg) { msg.textContent = opts.message || ""; msg.hidden = !opts.message; }
    if (warn) {
      warn.textContent = opts.sheet ? "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다." : "";
      warn.hidden = !opts.sheet;
    }
    var noteTxt = String(opts.note == null ? "" : opts.note).trim();
    if (note) { note.textContent = noteTxt; note.hidden = !noteTxt; }
    if (cancel) cancel.textContent = opts.cancelText || "취소";
    if (ok) {
      ok.textContent = opts.okText || "삭제";
      ok.className = opts.danger === false ? "btn lime" : "btn danger-solid";
    }
    cf.hidden = false;
    var prev = document.activeElement || null;
    if (cancel && cancel.focus) { try { cancel.focus(); } catch (e) { } }
    return new Promise(function (resolve) { CONFIRM = { resolve: resolve, prevFocus: prev }; });
  }
  function bindConfirmDialog() {
    var cancel = el("cfCancel"), ok = el("cfOk"), back = el("cfBack");
    function answer(v) { if (confirmIsOpen()) confirmClose(v); }
    if (cancel) cancel.addEventListener("click", function (e) { if (e && e.preventDefault) e.preventDefault(); answer(false); });
    if (ok) ok.addEventListener("click", function (e) { if (e && e.preventDefault) e.preventDefault(); answer(true); });
    if (back) back.addEventListener("click", function (e) { if (e && e.preventDefault) e.preventDefault(); answer(false); });
    document.addEventListener("keydown", function (e) {
      if (!confirmIsOpen()) return;
      if (e.key === "Escape" || e.key === "Esc") {
        if (e.preventDefault) e.preventDefault();
        confirmClose(false);
        return;
      }
      if (e.key === "Tab") {
        var c = el("cfCancel"), o = el("cfOk");
        if (e.shiftKey && document.activeElement === c && o) { if (e.preventDefault) e.preventDefault(); o.focus(); }
        else if (!e.shiftKey && document.activeElement === o && c) { if (e.preventDefault) e.preventDefault(); c.focus(); }
      }
    }, true);
  }

  /* ---------------------------------------------------------- 11. 상세 시트 */
  var PREFILL = { model: "", cust: "", phone: "", memo: "", brand: "" };

  function openSheet(html, onBind) {
    var sheet = el("sheet");
    el("sheetContent").innerHTML = html;
    sheet.hidden = false;
    document.body.style.overflow = "hidden";
    if (onBind) onBind(el("sheetContent"));
  }
  function closeSheet() {
    el("sheet").hidden = true;
    el("sheetContent").innerHTML = "";
    document.body.style.overflow = "";
    PICKER_KIND = "";
    CUST_OPEN_KEY = "";
    /* v101: 타이어 부족 기준 일괄 설정 모달을 닫으면 대상·입력값을 비운다 (v110: 클린쳐·폴드 모두) */
    [UI.tire, UI.foldTire].forEach(function (tu) { if (tu && tu.bulkOpen) { tu.bulkOpen = false; tu.bulkTarget = ""; tu.bulkMin = ""; } });
    /* v115: 타이어·슈즈 상세 모달을 닫으면 상세 상태도 비운다 */
    [UI.tire, UI.foldTire, UI.shoe].forEach(function (tu) { if (tu) tu.detail = ""; });
    /* v123: 발주 기록 상세 모달을 닫으면 상세 상태도 비운다 */
    if (UI.orders) UI.orders.detail = "";
    setPageTitle(pageTitleFor(UI.tab));
  }

  function openRepairDetail(key) {
    var r = repairs().filter(function (x) { return x.__key === key; })[0];
    if (!r) return;
    var st = repStatus(r);
    var statusChips = REPAIR_STATUS.map(function (s) {
      return '<button type="button" class="chip' + (s === st ? " on" : "") + '" data-act="setStatus" data-kind="repair" data-key="' + h(key) + '" data-v="' + h(s) + '">' + h(s) + "</button>";
    }).join("");
    var phone = String(r.전화번호 || "").indexOf("*") >= 0 ? "" : String(r.전화번호 || "").replace(/[^\d]/g, "");
    var local = !!r.id;
    var amt = repairAmount(r), paid = K.num(r.선금), rest = K.repairRestOf(r);
    openSheet(
      '<h2 class="sheet-title">' + h(r.고객명 || "고객 미기재") + " · " + h(r.모델명 || r.수입사 || "정비") + "</h2>" +
      '<p class="sheet-sub">' + h(K.dateText(r.접수일)) + " 접수 · 완료예정 " + h(K.shortDate(r.완료예정일) || "–") + "</p>" +
      '<div class="kv-amt">' +
        '<div class="kv-amt-i main"><span>결제예정</span><b class="num">' + K.won(amt) + "</b></div>" +
        '<div class="kv-amt-i"><span>선금</span><b class="num">' + K.won(paid) + "</b></div>" +
        '<div class="kv-amt-i ' + (rest > 0 ? "warn" : "ok") + '"><span>잔액</span><b class="num">' + K.won(rest) + "</b></div>" +
      "</div>" +
      '<dl class="kv kv-detail">' +
        "<dt>상태</dt><dd>" + badge(st) + "</dd>" +
        (r.타임스탬프 ? "<dt>타임스탬프</dt><dd>" + h(r.타임스탬프) + "</dd>" : "") +
        "<dt>접수내용</dt><dd>" + h(r.접수내용 || "–") + "</dd>" +
        (function () {
          var res = String(r.견적 || r.정비부품 || "").trim();
          return res && res !== r.접수내용 ? "<dt>처리결과</dt><dd>" + h(res) + "</dd>" : "";
        })() +
        (recPayMemoText(r) ? "<dt>결제·비고</dt><dd>" + h(recPayMemoText(r)) + "</dd>" : "") +
        "<dt>연락처</dt><dd>" + h(r.전화번호 || "–") + "</dd>" +
      "</dl>" +
      '<p class="kicker detail-kicker">상태 바꾸기</p><div class="chip-row detail-chips">' + statusChips + "</div>" +
      '<div class="sheet-actions detail-actions">' +
        '<button class="btn lime" type="button" data-act="editRecord" data-kind="repair" data-key="' + h(key) + '">수정</button>' +
        (phone ? '<a class="btn" href="tel:' + h(phone) + '">전화</a><a class="btn" href="sms:' + h(phone) + '">문자</a>' : "") +
        (phone ? '<button class="btn ghost" type="button" data-act="copy" data-v="' + h(r.전화번호) + '">번호 복사</button>' : "") +
        '<button class="btn danger" type="button" data-act="delRecord" data-kind="repair" data-key="' + h(key) + '">삭제</button>' +
      "</div>",
      function (root) { }
    );
  }

  function openSaleDetail(key) {
    var r = salesAll().filter(function (x) { return x.__key === key; })[0];
    if (!r) return;
    var st = saleStatus(r);
    var statusChips = SALE_STATUS.map(function (s) {
      return '<button type="button" class="chip' + (s === st ? " on" : "") + '" data-act="setStatus" data-kind="sale" data-key="' + h(key) + '" data-v="' + h(s) + '">' + h(s) + "</button>";
    }).join("");
    var phone = String(r.전화번호 || "").indexOf("*") >= 0 ? "" : String(r.전화번호 || "").replace(/[^\d]/g, "");
    var local = !!r.id;
    var amt = saleAmount(r), paid = K.num(r.입금액), rest = saleRest(r);
    openSheet(
      '<h2 class="sheet-title">' + h(r.고객명 || "고객 미기재") + " · " + h(r.모델명 || r.내용 || "판매") + "</h2>" +
      '<p class="sheet-sub">' + h(K.dateText(r.계약일)) + " 계약 · 인수예정 " + h(K.shortDate(r.예정일) || "–") + "</p>" +
      '<div class="kv-amt">' +
        '<div class="kv-amt-i main"><span>결제총액</span><b class="num">' + K.won(amt) + "</b></div>" +
        '<div class="kv-amt-i"><span>입금액</span><b class="num">' + K.won(paid) + "</b></div>" +
        '<div class="kv-amt-i ' + (rest > 0 ? "warn" : "ok") + '"><span>잔금</span><b class="num">' + K.won(rest) + "</b></div>" +
      "</div>" +
      '<dl class="kv kv-detail">' +
        "<dt>상태</dt><dd>" + badge(st) + "</dd>" +
        "<dt>모델</dt><dd>" + h([r.수입사, r.모델명].filter(Boolean).join(" ")) + "</dd>" +
        (r.사이즈 ? "<dt>사이즈</dt><dd>" + h(r.사이즈) + "</dd>" : "") +
        (r.판매가 ? "<dt>판매가·할인</dt><dd>" + K.won(r.판매가) + (r.할인 ? " − " + K.won(r.할인) : "") + "</dd>" : "") +
        (recPayMemoText(r) ? "<dt>결제·메모</dt><dd>" + h(recPayMemoText(r)) + "</dd>" : "") +
        "<dt>연락처</dt><dd>" + h(r.전화번호 || "–") + "</dd>" +
      "</dl>" +
      '<p class="kicker detail-kicker">상태 바꾸기</p><div class="chip-row detail-chips">' + statusChips + "</div>" +
      '<div class="sheet-actions detail-actions">' +
        '<button class="btn lime" type="button" data-act="editRecord" data-kind="sale" data-key="' + h(key) + '">수정</button>' +
        (phone ? '<a class="btn" href="tel:' + h(phone) + '">전화</a><a class="btn" href="sms:' + h(phone) + '">문자</a>' : "") +
        '<button class="btn danger" type="button" data-act="delRecord" data-kind="sale" data-key="' + h(key) + '">삭제</button>' +
      "</div>"
    );
  }

  function openStockDetail(key) {
    var r = BASE.inventory.filter(function (x) { return x.__key === key; })[0];
    if (!r) return;
    var s = K.stockOf(r, S.stock[key]);
    openSheet(
      '<h2 class="sheet-title">' + h(K.displayModel(r.모델명) || "이름 없음") + (r.색상 ? " · " + h(r.색상) : "") + "</h2>" +
      '<p class="sheet-sub">' + h([r.카테고리, r.제조사, r.연식, K.displaySize(r.사이즈)].filter(Boolean).join(" · ")) + "</p>" +
      '<dl class="kv">' +
        "<dt>총재고</dt><dd class=\"big\">" + s.총재고 + "대</dd>" +
        "<dt>위치</dt><dd>" + LOCS.map(function (l) { return l + " " + s[l]; }).join(" · ") + "</dd>" +
        "<dt>권장가</dt><dd>" + K.wonOrDash(r.권장소비자가격) + "</dd>" +
        (r.프레임 ? "<dt>프레임</dt><dd>" + h(r.프레임) + "</dd>" : "") +
        (r.변속 ? "<dt>변속</dt><dd>" + h(r.변속) + "</dd>" : "") +
        (r.브레이크 ? "<dt>브레이크</dt><dd>" + h(r.브레이크) + "</dd>" : "") +
        (r.무게 ? "<dt>무게</dt><dd>" + h(r.무게) + "</dd>" : "") +
        (r.권장키 ? "<dt>권장키</dt><dd>" + h(r.권장키) + "</dd>" : "") +
        (r.비고 ? "<dt>비고</dt><dd>" + h(r.비고) + "</dd>" : "") +
      "</dl>" +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="stockEdit" data-key="' + h(r.__key) + '">상품 수정</button>' +
        '<a class="btn" href="#/sale" data-nav="sale" data-model="' + h(r.모델명 || "") + '">이 모델로 판매 등록</a>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button></div>'
    );
  }

  /* ---------------------------------------------------------- 9-3. 상품 추가 · 정보 수정 (v57)
     재고관리표 ver2 시트에 새 상품 줄을 붙이거나(stock_add) 기존 상품 정보만 고친다(stock_edit).
     수량은 기존 − / + 조정(action:"stock")을 그대로 쓰고, 여기서는 상품 정보만 다룬다. */
  function postSheet(conn, body, timeoutMs) {
    var ctl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var timer = null;
    var opts = { method: "POST", headers: { "Content-Type": "text/plain;charset=utf-8" }, body: JSON.stringify(body) };
    if (ctl) {
      opts.signal = ctl.signal;
      timer = setTimeout(function () { try { ctl.abort(); } catch (e) { } }, timeoutMs || 15000);
    }
    var clear = function () { if (timer) { clearTimeout(timer); timer = null; } };
    return fetch(withToken(conn.url, conn.token), opts)
      .then(function (res) { return res.text(); })
      .then(function (txt) {
        clear();
        var j;
        try { j = JSON.parse(txt); } catch (e) { throw new Error("시트 응답을 읽지 못했습니다"); }
        return j || { ok: false, error: "bad_response", message: "시트 응답 오류" };
      })
      .catch(function (err) {
        clear();
        if (err && (err.name === "AbortError" || /aborted/i.test(String(err.message || "")))) throw new Error("응답 시간 초과");
        throw err;
      });
  }
  function stockFormHtml(mode, r) {
    r = r || {};
    var isAdd = mode === "add";
    var cats = stockCats();
    var brands = K.uniq(invAll().map(function (x) { return String(x.제조사 || "").trim(); })).filter(Boolean).sort(K.cmpText);
    function dl(id, list) {
      return '<datalist id="' + id + '">' + list.map(function (v) { return '<option value="' + h(v) + '"></option>'; }).join("") + "</datalist>";
    }
    var priceTxt = K.num(r.권장소비자가격) ? K.comma(K.num(r.권장소비자가격)) : "";
    /* v26: 시트에 데이터 확인(드롭다운) 목록이 있는 열(카테고리·제조사)은 그 목록에서만 고르게 한다 */
    var rl = STOCKRULES.lists || {};
    var catRule = (rl["카테고리"] && rl["카테고리"].length) ? rl["카테고리"] : null;
    var brandRule = (rl["제조사"] && rl["제조사"].length) ? rl["제조사"] : null;
    function selOpts(list, cur, first) {
      var out = first != null ? '<option value="">' + h(first) + "</option>" : "";
      var arr = list.slice();
      if (cur && arr.indexOf(cur) < 0) arr.unshift(cur);
      arr.forEach(function (v) { out += '<option value="' + h(v) + '"' + (String(v) === String(cur || "") ? " selected" : "") + ">" + h(v) + "</option>"; });
      return out;
    }
    var qtyHtml;
    if (isAdd) {
      qtyHtml = '<div class="sf-sec">층별 초기 재고</div>' +
        '<div class="sf-qtygrid">' +
        LOCS.map(function (l, i) {
          return '<label class="sf-qf"><span>' + h(l) + '</span><input class="inp num" id="sf_qty' + i + '" inputmode="numeric" autocomplete="off" placeholder="0" /></label>';
        }).join("") + "</div>";
    } else {
      var s = K.stockOf(r, S.stock[r.__key]);
      qtyHtml = '<p class="sf-qtynow">현재 재고 · ' + LOCS.map(function (l) { return h(l) + " " + s[l]; }).join(" · ") + " — 수량은 − / + 로 조정합니다</p>";
    }
    return '<h2 class="sheet-title">' + (isAdd ? "상품 추가" : "상품 정보 수정") + "</h2>" +
      '<p class="sheet-sub">' + (isAdd ? "재고관리표 ver2 시트 맨 아래에 새 상품 줄이 추가됩니다." : "재고 수량은 그대로 두고, 상품 정보만 시트에 반영합니다.") + "</p>" +
      '<form id="formStockEdit" class="sf-form" data-mode="' + mode + '" data-key="' + h(r.__key || "") + '" autocomplete="off">' +
        '<div class="sf-grid">' +
          field({ id: "sf_model", label: "모델명", req: true, wide: true, value: r.모델명 || "", ph: "예: 스펙트럼 26" }) +
          (catRule ? field({ id: "sf_cat", type: "select", label: "상품분류", options: selOpts(catRule, r.카테고리 || "", "선택 없음") })
                   : field({ id: "sf_cat", label: "상품분류", value: r.카테고리 || "", ph: "MTB · 로드 · 아동용 …", list: "sfCatList" })) +
          (brandRule ? field({ id: "sf_brand", type: "select", label: "제조사", options: selOpts(brandRule, r.제조사 || "", "선택 없음") })
                     : field({ id: "sf_brand", label: "제조사", value: r.제조사 || "", ph: "예: 삼천리", list: "sfBrandList" })) +
          field({ id: "sf_my", label: "연식 (MY)", value: r.연식 || "", ph: "예: 25MY · 24y" }) +
          field({ id: "sf_color", label: "색상", value: r.색상 || "", ph: "예: 블랙" }) +
          field({ id: "sf_size", label: "사이즈", value: r.사이즈 || "", ph: "예: 26 · 380 · M" }) +
          field({ id: "sf_price", label: "소비자가", money: true, inputmode: "numeric", value: priceTxt, ph: "0", unit: "원" }) +
        "</div>" +
        qtyHtml +
        '<div class="sf-sec">상세사양</div>' +
        '<div class="sf-grid">' +
          field({ id: "sf_frame", label: "프레임", value: r.프레임 || "" }) +
          field({ id: "sf_shift", label: "변속", value: r.변속 || "" }) +
          field({ id: "sf_brake", label: "브레이크", value: r.브레이크 || "" }) +
          field({ id: "sf_weight", label: "무게", value: r.무게 || "" }) +
          field({ id: "sf_key", label: "권장 키", value: r.권장키 || "" }) +
          field({ id: "sf_note", label: "비고", value: r.비고 || "", wide: true }) +
        "</div>" +
        (catRule ? "" : dl("sfCatList", cats)) + (brandRule ? "" : dl("sfBrandList", brands)) +
        '<div class="sheet-actions">' +
          '<button class="btn lime" type="submit" id="sfSave">' + (isAdd ? "상품 추가 저장" : "수정 저장") + "</button>" +
          '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
        "</div>" +
      "</form>";
  }
  function bindStockForm(mode, key) {
    var form = el("formStockEdit");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (mode === "add") saveStockAdd();
      else saveStockEdit(key);
    });
    form.addEventListener("input", function () { paintRequired(form); });
    paintRequired(form);
    var m = el("sf_model");
    if (m && m.focus) m.focus();
  }
  function openStockAdd() {
    setPageTitle("상품 추가");
    openSheet(stockFormHtml("add", {}), function () { bindStockForm("add", ""); });
  }
  function openStockEdit(key) {
    var r = BASE.inventory.filter(function (x) { return x.__key === key; })[0];
    if (!r) return;
    if (K.rowOf(r) === null) { toast("시트에 저장된 상품만 수정할 수 있습니다", true); return; }
    setPageTitle("상품 정보 수정");
    openSheet(stockFormHtml("edit", r), function () { bindStockForm("edit", key); });
  }
  function sfVal(id) { var n = el(id); return n ? String(n.value || "").trim() : ""; }
  function stockFormValues() {
    return {
      카테고리: sfVal("sf_cat"), 제조사: sfVal("sf_brand"), 연식: sfVal("sf_my"), 모델명: sfVal("sf_model"),
      색상: sfVal("sf_color"), 사이즈: sfVal("sf_size"), 권장소비자가격: K.num(sfVal("sf_price")),
      프레임: sfVal("sf_frame"), 변속: sfVal("sf_shift"), 브레이크: sfVal("sf_brake"), 무게: sfVal("sf_weight"),
      권장키: sfVal("sf_key"), 비고: sfVal("sf_note")
    };
  }
  function sfQty(id) { var n = el(id); return n ? Math.max(0, K.num(n.value)) : 0; }
  function sfBusy(btn, on, label) { if (btn) { btn.disabled = !!on; btn.textContent = on ? "저장 중…" : label; } }
  function saveStockAdd() {
    var conn = sheetConn();
    if (!conn.url || !conn.token) { toast("시트에 연결해야 상품을 추가할 수 있습니다 · ⚙ 설정", true); return; }
    var rec = stockFormValues();
    if (!rec.모델명) { toast("모델명을 적어 주세요", true); var m = el("sf_model"); if (m && m.focus) m.focus(); return; }
    LOCS.forEach(function (l, i) { rec[l] = sfQty("sf_qty" + i); });
    var dup = null;
    BASE.inventory.forEach(function (r) {
      if (!dup && String(r.모델명 || "").trim() === rec.모델명 && String(r.색상 || "").trim() === rec.색상 && String(r.사이즈 || "").trim() === rec.사이즈) dup = r;
    });
    var addNow = function () {
      var btn = el("sfSave");
      sfBusy(btn, true, "상품 추가 저장");
      postSheet(conn, { action: "stock_add", record: rec, staff: SET.staff || DEF.staff || "고상일", token: conn.token || "" }, 15000).then(function (j) {
        if (!j || j.ok === false || !j.row) throw new Error((j && (j.message || j.error)) || "저장하지 못했습니다");
        sfBusy(btn, false, "상품 추가 저장");
        var row = { _row: Number(j.row) };
        Object.keys(rec).forEach(function (k) { row[k] = rec[k]; });
        if (j.record) Object.keys(j.record).forEach(function (k) { row[k] = j.record[k]; });
        keyed([row], "b"); /* __key = "br" + 시트 행 번호 */
        BASE.inventory = BASE.inventory.filter(function (r) { return r.__key !== row.__key; });
        BASE.inventory.push(row);
        /* 지금 필터로는 새 상품이 가려질 수 있으니 목록을 열어 주고, 정렬 위치 페이지로 맞춘다 */
        UI.stock.q = ""; UI.stock.cat = ""; UI.stock.brand = ""; UI.stock.loc = ""; UI.stock.inch = "";
        if (UI.stock.status !== "all") UI.stock.status = "all";
        UI.stock.page = 1; UI.stock.sel = row.__key; UI.stock.reveal = row.__key;
        invSyncedAt = Date.now();
        saveSheetCache();
        closeSheet();
        if (UI.tab === "stock") render(); else { refreshStockSummary(); refreshStockList(); }
        selectStock(row.__key);
        toast("상품 추가 · " + rec.모델명 + " → 시트 " + j.row + "행에 저장");
        pullStockLog(conn, true); /* 초기 입고 기록이 생겼으면 바로 반영 */
      }).catch(function (err) {
        sfBusy(btn, false, "상품 추가 저장");
        toast("상품 추가 실패 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true);
      });
    };
    if (dup) {
      confirmAction({
        title: "중복 상품 추가",
        summary: [rec.모델명, rec.색상, rec.사이즈].filter(Boolean).join(" · "),
        message: "같은 모델·색상·사이즈가 이미 있습니다 (시트 " + (K.rowOf(dup) === null ? "–" : K.rowOf(dup) + "행") + ").",
        note: "그래도 새 상품으로 추가할까요? 구글 시트에 새 줄로 추가됩니다.",
        okText: "추가",
        danger: false
      }).then(function (ok) { if (ok) addNow(); });
      return;
    }
    addNow();
  }
  function saveStockEdit(key) {
    var conn = sheetConn();
    var r = BASE.inventory.filter(function (x) { return x.__key === key; })[0];
    if (!r) { toast("수정할 상품을 찾지 못했습니다", true); return; }
    if (K.rowOf(r) === null) { toast("시트에 저장된 상품만 수정할 수 있습니다", true); return; }
    if (!conn.url || !conn.token) { toast("시트에 연결해야 상품 정보를 수정할 수 있습니다 · ⚙ 설정", true); return; }
    var next = stockFormValues();
    if (!next.모델명) { toast("모델명을 적어 주세요", true); var m = el("sf_model"); if (m && m.focus) m.focus(); return; }
    var data = {};
    Object.keys(next).forEach(function (k) {
      var a = k === "권장소비자가격" ? K.num(r[k]) : String(r[k] == null ? "" : r[k]).trim();
      var b = k === "권장소비자가격" ? K.num(next[k]) : String(next[k] == null ? "" : next[k]).trim();
      if (a !== b) data[k] = next[k];
    });
    if (!Object.keys(data).length) { closeSheet(); toast("바뀐 내용이 없습니다"); return; }
    var expect = { 모델명: String(r.모델명 || ""), 색상: String(r.색상 || ""), 사이즈: String(r.사이즈 || "") };
    var btn = el("sfSave");
    sfBusy(btn, true, "수정 저장");
    postSheet(conn, { action: "stock_edit", row: K.rowOf(r), expect: expect, data: data, token: conn.token || "" }, 15000).then(function (j) {
      if (!j || j.ok === false) {
        var code = j && j.error;
        var msg = (j && (j.message || j.error)) || "수정하지 못했습니다";
        if (code === "row_mismatch") { ensureInventoryFresh(true); msg = "시트 내용이 바뀌어 수정하지 않았습니다 · 최신 재고를 다시 불러옵니다"; }
        throw new Error(msg);
      }
      sfBusy(btn, false, "수정 저장");
      Object.keys(data).forEach(function (k) { r[k] = k === "권장소비자가격" ? K.num(data[k]) : data[k]; });
      saveSheetCache();
      closeSheet();
      refreshStockSummary();
      UI.stock.reveal = key;
      if (UI.tab === "stock") render(); else refreshStockList();
      selectStock(key);
      toast("상품 정보 수정 · " + (r.모델명 || ""));
    }).catch(function (err) {
      sfBusy(btn, false, "수정 저장");
      toast("상품 수정 실패 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true);
    });
  }

  function openTaskDetail(key) {
    var t = tasksAll().filter(function (x) { return x.__key === key; })[0];
    if (!t) return;
    var done = taskDone(t);
    var local = !!t.id;
    openSheet(
      '<h2 class="sheet-title pre-wrap">' + h(t.진행업무) + "</h2>" +
      '<p class="sheet-sub">' + h(t.구분) + (t.범주 ? " · " + h(t.범주) : "") + "</p>" +
      '<dl class="kv">' +
        "<dt>담당자</dt><dd>" + h(t.담당자 || "–") + "</dd>" +
        "<dt>기간</dt><dd>" + h(K.shortDate(t.시작일) || "–") + " – " + h(K.shortDate(t.마감일) || "–") + " (" + h(K.ddayText(t.마감일)) + ")</dd>" +
        "<dt>상태</dt><dd>" + (done ? "완료" : "진행 중") + "</dd>" +
        (t.진행메모 ? "<dt>메모</dt><dd class=\"pre-wrap\">" + h(t.진행메모) + "</dd>" : "") +
        (t.비고 ? "<dt>비고</dt><dd class=\"pre-wrap\">" + h(t.비고) + "</dd>" : "") +
      "</dl>" +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="editRecord" data-kind="task" data-key="' + h(key) + '">수정</button>' +
        '<button class="btn ' + (done ? "ghost" : "lime") + '" type="button" data-act="taskToggle" data-key="' + h(key) + '">' + (done ? "완료 취소" : "완료로 표시") + "</button>" +
        (local ? '<button class="btn ghost" type="button" data-act="delRecord" data-kind="task" data-key="' + h(key) + '" style="color:var(--red)">삭제</button>' : "") +
      "</div>"
    );
  }

  /* ---------------------------------------------------------- 12. 설정 시트 */
  /* ---------------------------------------------------------- 12-2. 글씨 크기 */
  var FONT_STEPS = [
    { v: 0.9, label: "작게" },
    { v: 1, label: "보통" },
    { v: 1.12, label: "크게" },
    { v: 1.28, label: "아주 크게" }
  ];
  function fontLabel(v) {
    var hit = FONT_STEPS.filter(function (f) { return f.v === Number(v); })[0];
    return hit ? hit.label : "보통";
  }
  function applyFontScale() {
    var v = Number(SET.fontScale) || 1;
    document.documentElement.style.setProperty("--fs", String(v));
  }
  /* v105: 화면 크기 — 자동(기본, 1680px 기준 비례 축소 0.70~1.0) · 수동 70~100% 고정.
     901px 이상 데스크톱 전체에 zoom 으로 적용하고, 선택값은 이 기기(localStorage)에만 저장한다.
     모바일(≤900px)은 항상 1 (기존 모바일 반응형 그대로 · 버튼 숨김). */
  var UI_SCALE_KEY = "ymbike.ops.uiScale.v1";
  var uiScalePref = (function () {
    try { return K.uiScaleParse(localStorage.getItem(UI_SCALE_KEY)); } catch (e) { return "auto"; }
  })();
  function uiScaleFor(w) { return K.uiScaleResolve(w, uiScalePref); }
  function uiScalePctText(s) { return Math.round(Number(s) * 100) + "%"; }
  function uiScaleBtnLabel(s) { return (uiScalePref === "auto" ? "자동 " : "") + uiScalePctText(s); }
  function uiScalePopHtml(s) {
    var pct = Math.round(Number(s) * 100);
    var isAuto = uiScalePref === "auto";
    var opts = '<button type="button" class="usp-opt' + (isAuto ? " on" : "") + '" data-act="uiScaleSet" data-v="auto" aria-pressed="' + (isAuto ? "true" : "false") + '">자동</button>';
    K.UI_SCALE_PRESETS.forEach(function (p) {
      var on = !isAuto && Number(uiScalePref) === p;
      opts += '<button type="button" class="usp-opt' + (on ? " on" : "") + '" data-act="uiScaleSet" data-v="' + p + '" aria-pressed="' + (on ? "true" : "false") + '">' + p + "%</button>";
    });
    return '<div class="usp-head"><b>화면 크기</b><span>' + (isAuto ? "자동" : "고정") + " · 지금 " + pct + "%</span></div>" +
      '<div class="usp-presets">' + opts + "</div>" +
      '<div class="usp-step">' +
        '<button type="button" class="usp-step-btn" data-act="uiScaleStep" data-v="-5" aria-label="5% 작게"' + (pct <= 70 ? " disabled" : "") + ">−</button>" +
        '<span class="usp-val" id="uiScalePopVal">' + pct + "%</span>" +
        '<button type="button" class="usp-step-btn" data-act="uiScaleStep" data-v="5" aria-label="5% 크게"' + (pct >= 100 ? " disabled" : "") + ">+</button>" +
      "</div>" +
      '<p class="usp-note">5%씩 미세 조절 · 이 기기에만 저장</p>';
  }
  function paintUiScaleUi(s) {
    var txt = el("uiScaleBtnTxt");
    if (txt) txt.textContent = uiScaleBtnLabel(s);
    var btn = el("uiScaleBtn");
    if (btn) {
      btn.setAttribute("aria-label", "화면 크기 " + uiScaleBtnLabel(s) + " · 조절");
      btn.setAttribute("title", "화면 크기 조절 · 이 기기에만 저장 (지금 " + uiScalePctText(s) + ")");
    }
    var pop = el("uiScalePop");
    if (pop && !pop.hidden) pop.innerHTML = uiScalePopHtml(s);
  }
  function applyUiScale() {
    var w = (window && window.innerWidth) || 0;
    var h = (window && window.innerHeight) || 0;
    var s = uiScaleFor(w);
    var de = document.documentElement;
    if (de && de.style && de.style.setProperty) {
      de.style.setProperty("--ui-scale", String(Math.round(s * 10000) / 10000));
      de.style.setProperty("--ui-vh", (s < 1 ? Math.round(h / s) : h) + "px");
      de.style.setProperty("--ui-vw", (s < 1 ? Math.round(w / s) : w) + "px");
    }
    /* v108: 수동 100% + 1280~1440px 처럼 zoom 반영 본문 폭이 1600px 미만이면 타이어 목록은 2열로 */
    if (de && de.classList) de.classList.toggle("tire-2col", w >= 1200 && (s > 0 ? w / s : w) < 1600);
    paintUiScaleUi(s);
    return s;
  }
  function setUiScale(v) {
    uiScalePref = K.uiScaleParse(v);
    try { localStorage.setItem(UI_SCALE_KEY, String(uiScalePref)); } catch (e) { }
    var s = applyUiScale();
    if (UI.tab === "stock") refreshTireList(); /* v108: 배율에 따라 solo 3등분/2등분을 다시 그린다 */
    toast("화면 크기 · " + uiScaleBtnLabel(s));
    return s;
  }
  function openUiScalePop() {
    var pop = el("uiScalePop"), btn = el("uiScaleBtn");
    if (!pop) return;
    pop.innerHTML = uiScalePopHtml(uiScaleFor((window && window.innerWidth) || 0));
    pop.hidden = false;
    if (btn) btn.setAttribute("aria-expanded", "true");
  }
  function closeUiScalePop() {
    var pop = el("uiScalePop"), btn = el("uiScaleBtn");
    if (!pop) return;
    pop.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }
  function toggleUiScalePop() {
    var pop = el("uiScalePop");
    if (!pop) return;
    if (pop.hidden) openUiScalePop(); else closeUiScalePop();
  }

  /* ---------------------------------------------------------- v127. 앱 설치 (PWA)
     버튼은 세 곳 — 사이드바 하단 `📲 앱 설치`(#railInstallBtn, 데스크톱) · 모바일 홈 머리글 `앱 설치`(#hmInstallBtn) · 설정 `📲 앱 설치`(#setInstallBtn).
     · beforeinstallprompt 를 잡아 두면 클릭 즉시 브라우저 기본 설치 창(prompt())을 띄운다 (Android Chrome · PC Chrome / Edge)
     · appinstalled 가 오거나 이미 앱으로 실행 중(display-mode: standalone)이면 버튼을 숨긴다
     · beforeinstallprompt 가 없거나 아직 안 온 브라우저(iOS Safari 등)에서 누르면 설치 방법 안내 모달(#instGuide) + 현재 주소 복사 */
  var INSTALL = { evt: null, installed: false, prevFocus: null };
  function installStandalone() {
    try {
      if (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) return true;
    } catch (e) { }
    try { return !!(navigator && navigator.standalone === true); } catch (e2) { return false; }
  }
  function installHidden() { return !!(INSTALL.installed || installStandalone()); }
  function paintInstallButtons() {
    var hide = installHidden();
    var ids = ["railInstallBtn", "hmInstallBtn", "setInstallBtn"];
    for (var i = 0; i < ids.length; i++) {
      var b = el(ids[i]);
      if (b) b.hidden = hide;
    }
  }
  function installGuideOpen() { var g = el("instGuide"); return !!(g && !g.hidden); }
  function installGuideUrl() {
    try { return String(location.href || ""); } catch (e) { return ""; }
  }
  function openInstallGuide() {
    var box = el("instGuide");
    if (!box) return;
    var u = el("instUrl");
    if (u) u.value = installGuideUrl();
    INSTALL.prevFocus = document.activeElement || null;
    box.hidden = false;
    var c = el("instClose");
    if (c && c.focus) { try { c.focus(); } catch (e) { } }
  }
  function closeInstallGuide() {
    var box = el("instGuide");
    if (!box || box.hidden) return;
    box.hidden = true;
    var p = INSTALL.prevFocus;
    INSTALL.prevFocus = null;
    if (p && p.focus) { try { p.focus(); } catch (e) { } }
  }
  function installMarkDone() {
    INSTALL.installed = true;
    INSTALL.evt = null;
    paintInstallButtons();
    if (installGuideOpen()) closeInstallGuide();
  }
  function installAppPrompt() {
    if (installHidden()) { paintInstallButtons(); return false; }
    var evt = INSTALL.evt;
    if (evt && typeof evt.prompt === "function") {
      INSTALL.evt = null; /* 한 번 띄운 설치 창은 다시 못 쓴다 */
      try {
        var choice = evt.userChoice;
        evt.prompt();
        if (choice && choice.then) {
          choice.then(function (c) {
            if (c && c.outcome === "accepted") { installMarkDone(); toast("앱으로 설치를 시작했습니다"); }
            else { toast("설치를 취소했습니다 · 다시 누르면 설치 방법을 안내해 드려요"); }
          }, function () { });
        }
        return true;
      } catch (e) {
        /* prompt() 가 막힌 환경이면 아래 안내 모달로 */
      }
    }
    openInstallGuide();
    return true;
  }
  function installCopyUrl() {
    var v = installGuideUrl();
    var inp = el("instUrl");
    if (inp) inp.value = v;
    function done() { toast("앱 주소를 복사했습니다"); }
    function fallback() {
      if (inp && inp.select) { try { inp.select(); } catch (e) { } }
      try {
        if (document.execCommand && document.execCommand("copy")) { done(); return; }
      } catch (e2) { }
      toast("주소를 복사하지 못했습니다 · 주소를 길게 눌러 복사해 주세요", true);
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        var pr = navigator.clipboard.writeText(v);
        if (pr && pr.then) { pr.then(done, fallback); return true; }
        done(); return true;
      }
    } catch (e3) { }
    fallback();
    return true;
  }
  function bindInstallUi() {
    window.addEventListener("beforeinstallprompt", function (e) {
      if (e && e.preventDefault) e.preventDefault(); /* 브라우저 자체 배너 대신 우리 버튼에서 띄운다 */
      INSTALL.evt = e;
      paintInstallButtons();
    });
    window.addEventListener("appinstalled", function () { installMarkDone(); });
    try {
      if (window.matchMedia) {
        var mq = window.matchMedia("(display-mode: standalone)");
        var onMq = function () { paintInstallButtons(); if (installHidden() && installGuideOpen()) closeInstallGuide(); };
        if (mq && mq.addEventListener) mq.addEventListener("change", onMq);
        else if (mq && mq.addListener) mq.addListener(onMq);
      }
    } catch (e) { }
    var box = el("instGuide");
    if (box) box.hidden = true;
    var close = el("instClose"), back = el("instBack"), copy = el("instCopy");
    if (close) close.addEventListener("click", function (e) { if (e && e.preventDefault) e.preventDefault(); closeInstallGuide(); });
    if (back) back.addEventListener("click", function (e) { if (e && e.preventDefault) e.preventDefault(); closeInstallGuide(); });
    if (copy) copy.addEventListener("click", function (e) { if (e && e.preventDefault) e.preventDefault(); installCopyUrl(); });
    document.addEventListener("keydown", function (e) {
      if (!installGuideOpen()) return;
      if (e && (e.key === "Escape" || e.key === "Esc")) { if (e.preventDefault) e.preventDefault(); closeInstallGuide(); }
    }, true);
    paintInstallButtons();
  }
  /* 홈 편집 화면의 글씨 크기 — ⚙ 설정과 같은 값(SET.fontScale)을 본다 */
  function homeFontBlock() {
    var cur = Number(SET.fontScale) || 1;
    return '<section class="hm-ed-card hm-ed-font">' +
        '<div class="hm-ed-row">' +
          '<span class="hm-ed-num" aria-hidden="true">가</span>' +
          '<div class="hm-ed-info"><b>글씨 크기</b>' +
            '<small>앱 전체 글씨 · 설정과 같은 값</small></div>' +
          '<span class="hm-font-cur">' + h(fontLabel(cur)) + "</span>" +
        "</div>" +
        '<div class="font-seg hm-font-seg">' + FONT_STEPS.map(function (f) {
          return '<button type="button" class="' + (f.v === cur ? "on" : "") + '" data-act="font" data-v="' + f.v + '" aria-pressed="' + (f.v === cur ? "true" : "false") + '">' + h(f.label) + "</button>";
        }).join("") + "</div>" +
      "</section>";
  }

  function fontBlock() {
    var cur = Number(SET.fontScale) || 1;
    return '<div class="set-block"><h3>글씨 크기</h3>' +
      "<p>앱 전체 글씨 크기 · 이 기기에만 저장</p>" +
      '<div class="seg font-seg">' + FONT_STEPS.map(function (f) {
        return '<button type="button" class="' + (f.v === cur ? "on" : "") + '" data-act="font" data-v="' + f.v + '">' + h(f.label) + "</button>";
      }).join("") + "</div>" +
      '<p style="margin-top:8px">지금 <b class="lime">' + h(fontLabel(cur)) + "</b> · 저장됨</p></div>";
  }

  function openSettings() {
    var localCount = S.repairs.length + S.sales.length + S.tasks.length;
    var st = K.stockSummary(invAll(), S.stock);
    var conn = sheetConn();
    setPageTitle("설정");
    openSheet(
      '<h2 class="sheet-title">설정</h2><p class="sheet-sub">v' + h(CFG.version || "1.0") + " · 데이터 " + h(D.meta && D.meta.generated || "") + "</p>" +

      /* v127: 앱 설치 — 설정 메뉴에서도 어느 화면(모바일 포함)에서나 바로 누를 수 있다 */
      '<div class="set-block"><h3>앱 설치</h3>' +
        "<p>휴대폰 홈 화면 · PC 바탕화면에 앱으로 설치하면 일반 앱처럼 한 번에 열립니다</p>" +
        (installHidden()
          ? '<p class="hint">지금 이 기기에서는 이미 앱으로 실행 중입니다.</p>'
          : '<div class="sheet-actions"><button class="btn sm lime block" type="button" id="setInstallBtn" data-act="installApp">📲 앱 설치</button></div>') +
      "</div>" +

      '<div class="set-block"><h3>화면 잠금</h3>' +
        "<p>4자리 PIN · 기본 0000</p>" +
        '<div class="set-row"><input class="inp" id="setPin" inputmode="numeric" maxlength="4" placeholder="4자리 PIN" value="' + h(SET.pin || "") + '" /></div>' +
        '<div class="sheet-actions"><button class="btn sm lime" type="button" data-act="savePin">PIN 저장 · 잠금 켜기</button>' +
        (SET.lock ? '<button class="btn sm ghost" type="button" data-act="lockOff">잠금 끄기</button>' : "") +
        '<button class="btn sm ghost" type="button" data-act="pinDemo">0000으로</button></div>' +
        '<p style="margin-top:8px">지금 잠금 <b class="' + (SET.lock ? "lime" : "") + '">' + (SET.lock ? "켜짐" : "꺼짐") + "</b></p>" +
      "</div>" +

      '<div class="set-block"><h3>구글 시트 연동</h3>' +
        "<p>웹 앱 주소 + <b>?token=…</b> 한 번에 붙여넣기 · 이 기기에만 저장</p>" +
        '<div class="set-row"><input class="inp" id="setUrl" placeholder="https://script.google.com/macros/s/.../exec?token=..." value="' + h(SET.sheetUrl || "") + '" /></div>' +
        "<p style=\"margin-top:6px\">잠금 토큰 " + (conn.token ? '<b class="lime">저장됨</b> · ' + h(maskToken(conn.token)) : "<b>없음</b> · 주소만으로는 시트가 열리지 않습니다") + "</p>" +
        '<div class="sheet-actions"><button class="btn sm lime" type="button" data-act="saveUrl">주소·토큰 저장</button>' +
        '<button class="btn sm" type="button" data-act="syncNow">지금 동기화</button>' +
        '<button class="btn sm" type="button" data-act="connCheck">연결 확인</button>' +
        (conn.token ? '<button class="btn sm ghost" type="button" data-act="clearToken">토큰 지우기</button>' : "") + "</div>" +
        '<p id="setSyncState" style="margin-top:8px">' + h(SYNC_UI.note || syncText()) + "</p>" +
        '<div id="pendListBox">' + pendingInnerHtml() + "</div>" +
      "</div>" +

      '<div class="set-block"><h3>기본값</h3><p>새 업무 기본 담당자</p>' +
        '<div class="set-row"><input class="inp" id="setStaff" value="' + h(SET.staff || "") + '" /><button class="btn sm" type="button" data-act="saveStaff">저장</button></div>' +
      "</div>" +

      '<div class="set-block"><h3>정비동의서 알림</h3><p>새 정비동의서가 접수되면 딩동 소리와 한국어 음성으로 알려 줍니다 · 20%에서 일반 최대, 그 위는 딩동 부스트 · 이 기기에만 저장</p>' +
        '<div class="set-row set-vol-row"><input type="range" class="vol-range" data-vol-range min="0" max="100" step="5" value="' + consentVol + '" aria-label="정비동의서 알림 소리 크기" /><span class="vol-out" data-vol-out>' + h(K.consentVolLabel(consentVol)) + '</span></div>' +
        '<div class="sheet-actions"><button class="ca-btn' + (consentAlertOn ? " on" : "") + '" type="button" data-act="consentAlertToggle" aria-pressed="' + (consentAlertOn ? "true" : "false") + '">' + (consentAlertOn ? "🔊 알림 ON" : "🔇 알림 OFF") + '</button>' +
        '<button class="ca-btn" type="button" data-act="consentAlertTest">테스트</button></div>' +
      "</div>" +

      '<div class="set-block"><h3>부품 단가 수정</h3><p>부품을 고르면 정비 금액에 합산 · 0이면 수기 그대로</p>' +
        '<p class="hint">지금 단가 — ' + h(partPresetList().map(function (p) { return p.label; }).join(" · ")) + "</p>" +
        '<div class="sheet-actions"><button class="btn lime block" type="button" data-act="partPrices">⚙️ 부품 단가 수정</button></div>' +
      "</div>" +

      /* v92: 판매 등록 '용품 판매' 단가 — 부품 단가 수정과 따로 저장 */
      '<div class="set-block"><h3>용품 단가 수정</h3><p>판매등록 용품 판매 칩 단가 · 0이면 입력칸에서 금액 입력 대기</p>' +
        '<p class="hint">지금 단가 — ' + h(goodsPresetList().map(function (p) { return p.label; }).join(" · ")) + "</p>" +
        '<div class="sheet-actions"><button class="btn sm block" type="button" data-act="goodsPrices">⚙️ 용품 단가 수정</button></div>' +
      "</div>" +

      '<div class="set-block"><h3>접수 내용 목록 수정</h3><p>정비접수 접수 내용 미리쓰기 칩 · 순서 변경</p>' +
        '<p class="hint">지금 목록 — ' + h(itemPresetList().join(" · ")) + "</p>" +
        '<div class="sheet-actions"><button class="btn sm block" type="button" data-act="itemPresets">⚙️ 접수 내용 목록 수정</button></div>' +
      "</div>" +

      '<div class="set-block"><h3>금액 버튼 수정</h3><p>정비접수 · 판매등록 금액 버튼과 할인율 칩을 화면별로 따로 바꿉니다</p>' +
        '<p class="hint">정비접수 — ' + h(moneyBtnsSummary("repair")) + "</p>" +
        '<p class="hint">판매등록 — ' + h(moneyBtnsSummary("sale")) + "</p>" +
        '<div class="sheet-actions"><button class="btn sm" type="button" data-act="moneyBtns" data-kind="repair">⚙ 정비접수 버튼 수정</button>' +
        '<button class="btn sm" type="button" data-act="moneyBtns" data-kind="sale">⚙ 판매등록 버튼 수정</button></div>' +
      "</div>" +

      fontBlock() +
      '<div class="set-block"><h3>사이드바 순서</h3><p>왼쪽 메뉴와 모바일 하단 메뉴의 순서를 바꿉니다</p>' +
        '<div class="sheet-actions"><button class="btn sm" type="button" data-act="openNavOrder">⇅ 메뉴 순서 편집</button></div>' +
      "</div>" +
      '<div class="set-block"><h3>이 기기에 저장된 기록</h3>' +
        "<p>새로 입력 " + localCount + "건 · 재고 조정 " + Object.keys(S.stock).length + "종 · 합계 " + K.comma(st.total) + "대</p>" +
        '<div class="sheet-actions"><button class="btn sm" type="button" data-act="export">JSON 내보내기</button>' +
        '<button class="btn sm ghost" type="button" data-act="wipe" style="color:var(--red)">기록 비우기</button></div>' +
      "</div>" +

      '<div class="set-block"><h3>내장 데이터</h3>' +
        "<p>판매 " + K.comma((D.meta.counts || {}).sales || 0) + " · 정비 " + K.comma((D.meta.counts || {}).repair || 0) +
        " · 재고 " + K.comma((D.meta.counts || {}).inventory || 0) + "모델 " + K.comma((D.meta.counts || {}).stock || 0) + "대" +
        " · 주기업무 " + K.comma((D.meta.counts || {}).tasks || 0) + "<br />출처 " + h((D.meta || {}).source || "—") +
        " · 시트 " + h(((D.meta || {}).sheets || []).join(" · ")) + "</p>" +
      "</div>",

      null
    );
  }

  /* ---------------------------------------------------------- 12-3. 부품 단가 설정 */
  /* v125: 각 줄 왼쪽 ⋮⋮ 손잡이를 잡고 끌어 순서를 옮긴다 (Pointer Events · PC 마우스 + 모바일 터치) */
  function partPriceRowHtml(name, price) {
    return '<div class="pp-row sort-item">' +
      '<button type="button" class="dnd-handle" aria-label="순서 손잡이 — 잡고 끌어서 옮기기" title="잡고 끌어서 순서 변경"><span class="dnd-dots" aria-hidden="true">⋮⋮</span></button>' +
      '<input class="inp pp-name" placeholder="부품 이름" value="' + h(name || "") + '" />' +
      '<input class="inp money pp-price" inputmode="numeric" placeholder="0" value="' + (K.num(price) ? h(K.comma(price)) : "") + '" />' +
      '<button type="button" class="pp-del" data-act="ppDel" aria-label="이 줄 지우기">×</button></div>';
  }
  function openPartPrices() {
    var prices = SET.partPrices || {};
    var names = K.partOrderNames(prices, SET.partOrder);
    var rows = names.map(function (n) { return partPriceRowHtml(n, prices[n]); }).join("");
    rows += partPriceRowHtml("", ""); /* 새 부품 단가를 바로 적을 수 있는 빈 줄 */
    openSheet(
      '<h2 class="sheet-title">부품 단가 수정</h2>' +
      '<p class="sheet-sub">단가 0이면 수기 그대로 · ⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 정비접수 <b>처리결과</b> 칩도 그 순서를 따릅니다 · 이 기기에만 저장</p>' +
      '<div class="pp-scroll" id="ppList" data-sortable="pp">' + rows + "</div>" +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="savePartPrices">단가 저장</button>' +
        '<button class="btn ghost" type="button" data-act="ppReset">기본값으로 되돌리기</button>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      "</div>",
      null
    );
  }
  /* v60: 단가가 바뀌면 예전 기본 단가와 같은 금액으로 적혀 있던 부품 칩("브레이크 케이블 8000")도
     새 단가로 바꾼다. 사용자가 직접 적은 다른 금액("타이어 25000")은 그대로 둔다. */
  function repricePartTags(oldPrices, newPrices) {
    var l = tagList("f_part");
    var next = K.repricePartTags(l, oldPrices, newPrices);
    for (var i = 0; i < l.length; i++) l[i] = next[i];
  }
  /* 단가·순서를 바꾼 뒤 정비접수 화면의 칩과 금액 합계를 맞춘다 */
  function applyPartSettingsToRepair(oldPrices) {
    refreshPartPresets();
    var form = el("formRepair");
    if (form) {
      var oldSum = PARTS_SUM;
      PARTS_SUM = partsTotalNow();
      var diff = PARTS_SUM - oldSum;
      if (diff !== 0) { setMoney("f_price", Math.max(0, numOf("f_price") + diff)); recalc(form); }
      paintTags("f_part");
      /* v88: 추가 자전거 카드의 처리결과 태그도 바뀜 단가로 다시 쓰고, 그 차이만큼 카드 정비 금액을 맞춘다 */
      REPAIR_EXTRA.forEach(function (it) {
        var tid = "rx_part_" + it.id;
        var l = tagList(tid), next = K.repricePartTags(l, oldPrices || {}, SET.partPrices);
        for (var i = 0; i < l.length; i++) l[i] = next[i];
        var ns = extraPartsTotal(it);
        var d = ns - K.num(it.partsSum);
        it.partsSum = ns;
        if (d !== 0) {
          var np = Math.max(0, K.num(it.price) + d);
          it.price = np ? String(np) : "";
          var pEl = el("rx_price_" + it.id);
          if (pEl) pEl.value = np ? K.comma(np) : "";
        }
        paintTags(tid);
      });
      if (REPAIR_EXTRA.length) recalc(form);
    }
  }
  function savePartPrices() {
    var box = el("ppList");
    if (!box) return;
    var order = [], next = {};
    $$(".pp-row", box).forEach(function (row) {
      var nEl = $(".pp-name", row), pEl = $(".pp-price", row);
      var name = nEl ? nEl.value.trim() : "";
      if (!name) return;
      if (order.indexOf(name) < 0) order.push(name); /* 화면에 보이는 순서 그대로 */
      next[name] = pEl ? K.num(pEl.value) : 0;
    });
    var oldPrices = SET.partPrices || {};
    var apply = function () {
      SET.partOrder = order;
      SET.partPrices = K.orderPartPrices(next, order);
      saveSettings();
      closeSheet();
      repricePartTags(oldPrices, SET.partPrices);
      applyPartSettingsToRepair(oldPrices);
      toast("부품 단가·순서를 저장했습니다");
    };
    var oldNames = K.partOrderNames(oldPrices, SET.partOrder);
    var removed = oldNames.filter(function (n) { return order.indexOf(n) < 0; });
    if (removed.length) {
      var rmTxt = removed.slice(0, 3).join(", ") + (removed.length > 3 ? " 외 " + (removed.length - 3) + "개" : "");
      confirmAction({
        title: "부품 단가 항목 삭제",
        summary: rmTxt,
        message: "목록에서 뺀 부품을 저장하면 단가 목록에서 사라집니다.",
        note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
        okText: "삭제하고 저장"
      }).then(function (ok) { if (ok) apply(); });
      return;
    }
    apply();
  }
  /* 기본 단가·기본 순서(config.js)로 되돌린다 — 확인 모달 뒤에 실행 */
  function resetPartPrices() {
    confirmAction({
      title: "부품 단가 되돌리기",
      summary: "수정한 부품 단가와 순서",
      message: "부품 단가와 순서를 기본값으로 되돌립니다.",
      note: "이 기기에만 저장되며 정비접수 처리결과 칩도 기본값으로 바뀝니다.",
      okText: "되돌리기"
    }).then(function (ok) {
      if (!ok) return;
      var defPP = CFG.partPrices || {};
      var oldPrices = SET.partPrices || {};
      var order = K.partOrderNames(defPP, []);
      SET.partOrder = order;
      SET.partPrices = K.orderPartPrices(defPP, order);
      saveSettings();
      openPartPrices();
      repricePartTags(oldPrices, SET.partPrices);
      applyPartSettingsToRepair(oldPrices);
      toast("부품 단가·순서를 기본값으로 되돌렸습니다");
    });
  }

  /* ---------------------------------------------------------- 12-4. 접수 내용 목록 수정 (v71) */
  /* 처리결과 '단가 수정' 과 같은 줄 구조(v125 ⋮⋮ 손잡이 · 이름 · ×)에서 가격 칸만 뺐다 */
  function itemPresetRowHtml(name) {
    return '<div class="pp-row ip-row sort-item">' +
      '<button type="button" class="dnd-handle" aria-label="순서 손잡이 — 잡고 끌어서 옮기기" title="잡고 끌어서 순서 변경"><span class="dnd-dots" aria-hidden="true">⋮⋮</span></button>' +
      '<input class="inp pp-name" placeholder="접수 내용" value="' + h(name || "") + '" />' +
      '<button type="button" class="pp-del" data-act="ppDel" aria-label="이 줄 지우기">×</button></div>';
  }
  function openItemPresets() {
    var rows = itemPresetList().map(function (n) { return itemPresetRowHtml(n); }).join("");
    rows += itemPresetRowHtml(""); /* 새 접수 내용을 바로 적을 수 있는 빈 줄 */
    openSheet(
      '<h2 class="sheet-title">접수 내용 목록 수정</h2>' +
      '<p class="sheet-sub">⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 정비접수 <b>접수 내용</b> 칩도 그 순서를 따릅니다 · 이 기기에만 저장</p>' +
      '<div class="pp-scroll" id="ipList" data-sortable="ip">' + rows + "</div>" +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="saveItemPresets">목록 저장</button>' +
        '<button class="btn ghost" type="button" data-act="ipReset">기본값으로 되돌리기</button>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      "</div>",
      null
    );
  }
  /* 접수 내용 목록을 바꾼 뒤 정비접수 화면의 미리쓰기 칩을 새 목록으로 맞춘다 (이미 고른 태그는 그대로) */
  function applyItemSettingsToRepair() {
    refreshItemPresets();
  }
  function saveItemPresets() {
    var box = el("ipList");
    if (!box) return;
    var names = [];
    $$(".pp-row", box).forEach(function (row) {
      var nEl = $(".pp-name", row);
      names.push(nEl ? nEl.value : "");
    });
    var oldNames = itemPresetList();
    var clean = K.cleanNames(names);
    var removed = oldNames.filter(function (n) { return clean.indexOf(n) < 0; });
    var apply = function () {
      SET.itemPresets = K.cleanNames(names); /* 빈 줄 제외 · 중복은 첫 번째만 */
      saveSettings();
      closeSheet();
      applyItemSettingsToRepair();
      toast("접수 내용 목록을 저장했습니다");
    };
    if (removed.length) {
      var rmTxt = removed.slice(0, 3).join(", ") + (removed.length > 3 ? " 외 " + (removed.length - 3) + "개" : "");
      confirmAction({
        title: "접수 내용 항목 삭제",
        summary: rmTxt,
        message: "목록에서 뺀 항목을 저장하면 접수 내용 목록에서 사라집니다.",
        note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
        okText: "삭제하고 저장"
      }).then(function (ok) { if (ok) apply(); });
      return;
    }
    apply();
  }
  function resetItemPresets() {
    confirmAction({
      title: "접수 내용 목록 되돌리기",
      summary: "현재 목록 " + itemPresetList().length + "개 → 기본 목록",
      message: "접수 내용 미리쓰기 목록을 기본값으로 되돌립니다.",
      note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
      okText: "되돌리기"
    }).then(function (ok) {
      if (!ok) return;
      delete SET.itemPresets;
      saveSettings();
      openItemPresets();
      applyItemSettingsToRepair();
      toast("접수 내용 목록을 기본값으로 되돌렸습니다");
    });
  }

  /* ---------------------------------------------------------- 12-5. 금액 버튼 수정 (v79)
     정비접수·판매등록 화면 금액 상자 위쪽 ⚙ 버튼 수정 — 위줄 금액 · 아래줄 큰 금액 · 할인율(%) 칩을
     화면별로 따로 바꿔 이 기기에만 저장한다(SET.moneyBtns[kind]). 기본값은 K.MONEY_BTNS_DEFAULT. */
  var MONEY_GROUP_DEF = [
    { key: "step", listId: "mbStepList", title: "위줄 금액 버튼", opt: "잔돈 조정 · 원 단위", ph: "1000", pct: false },
    { key: "quick", listId: "mbQuickList", title: "아래줄 큰 금액 버튼", opt: "큰 금액 · 원 단위", ph: "300000", pct: false },
    { key: "pct", listId: "mbPctList", title: "할인율(%) 칩", opt: "0~100 정수", ph: "5", pct: true }
  ];
  function moneyBtnRowHtml(value, pct, ph) {
    var v = (value === "" || value == null) ? "" : String(value);
    var prev = "";
    if (v !== "") prev = pct ? (K.digits(v) ? K.num(v) + "%" : "") : (K.moneyAmountParse(v) ? K.moneyBtnLabel(K.moneyAmountParse(v)) : "");
    return '<div class="pp-row mb-row sort-item">' +
      '<button type="button" class="dnd-handle" aria-label="순서 손잡이 — 잡고 끌어서 옮기기" title="잡고 끌어서 순서 변경"><span class="dnd-dots" aria-hidden="true">⋮⋮</span></button>' +
      '<input class="inp pp-name mb-num" inputmode="numeric" placeholder="' + h(ph || "") + '" value="' + h(v) + '" />' +
      '<span class="mb-prev">' + h(prev) + "</span>" +
      '<button type="button" class="pp-del" data-act="ppDel" aria-label="이 줄 지우기">×</button></div>';
  }
  function moneyBtnsModalHtml(kind) {
    var b = moneyBtnsFor(kind);
    var title = kind === "sale" ? "판매등록 버튼 금액 수정" : "정비접수 버튼 금액 수정";
    /* v94: 정비접수 할인은 % 칩이 아니라 위줄 원 단위 버튼을 쓰므로 할인율(%) 그룹은 판매등록에만 보여 준다 */
    var groups = MONEY_GROUP_DEF.filter(function (g) { return kind === "sale" || g.key !== "pct"; }).map(function (g) {
      var list = b[g.key] || [];
      var rows = list.map(function (v) { return moneyBtnRowHtml(v, g.pct, g.ph); }).join("") + moneyBtnRowHtml("", g.pct, g.ph);
      return '<div class="mb-group" data-group="' + g.key + '">' +
        '<div class="mb-group-head"><b>' + h(g.title) + '</b><span>' + h(g.opt) + '</span></div>' +
        '<div class="pp-scroll mb-list" id="' + g.listId + '" data-sortable="mb">' + rows + "</div></div>";
    }).join("");
    return '<h2 class="sheet-title">' + h(title) + '</h2>' +
      '<p class="sheet-sub">금액은 <b>원 단위 숫자</b>(1000 · 300000)로 적으면 <b>+1천 · +30만</b> 처럼 자동 표시됩니다 · ⋮⋮ 손잡이를 잡고 끌어 순서 · 빈 줄은 저장할 때 빠집니다</p>' +
      '<div class="mb-groups" id="moneyBtnsGroups">' + groups + "</div>" +
      '<p class="hint">정비접수·판매등록 따로 저장 · 이 기기에만 저장되며 구글 시트는 바뀌지 않습니다</p>' +
      '<div class="sheet-actions">' +
        '<button class="btn lime" type="button" data-act="saveMoneyBtns" data-kind="' + kind + '">저장</button>' +
        '<button class="btn ghost" type="button" data-act="mbReset" data-kind="' + kind + '">기본값으로 되돌리기</button>' +
        '<button class="btn ghost" type="button" data-close="1">닫기</button>' +
      "</div>";
  }
  /* 줄마다 입력한 금액이 버튼에 어떻게 보이는지(+1천 · +30만 · 5%) 바로 옆에 보여 준다 */
  function refreshMoneyBtnUi() {
    MONEY_GROUP_DEF.forEach(function (g) {
      var box = el(g.listId);
      if (!box) return;
      $$(".pp-row", box).forEach(function (row) {
        var inp = $(".pp-name", row), prev = $(".mb-prev", row);
        if (!inp || !prev) return;
        var raw = String(inp.value || "").trim();
        if (!raw) { prev.textContent = ""; return; }
        prev.textContent = g.pct ? (K.digits(raw) ? K.num(raw) + "%" : "") : (K.moneyAmountParse(raw) ? K.moneyBtnLabel(K.moneyAmountParse(raw)) : "");
      });
    });
  }
  function bindMoneyModal() {
    var box = el("moneyBtnsGroups");
    if (!box) return;
    refreshMoneyBtnUi();
    box.addEventListener("input", function (e) {
      var t = e.target;
      if (t && t.classList && t.classList.contains("mb-num")) refreshMoneyBtnUi();
    });
  }
  function openMoneyBtns(kind) {
    kind = kind === "sale" ? "sale" : "repair";
    openSheet(moneyBtnsModalHtml(kind), function () { bindMoneyModal(); });
  }
  function readMoneyRows(listId) {
    var box = el(listId), vals = [];
    if (!box) return vals;
    $$(".pp-row", box).forEach(function (row) {
      var n = $(".pp-name", row);
      vals.push(n ? String(n.value || "").trim() : "");
    });
    return vals;
  }
  function moneyRowsInvalid(vals, pct) {
    for (var i = 0; i < vals.length; i++) {
      var s = vals[i];
      if (!s) continue;
      if (pct) {
        var d = K.digits(s);
        if (!d || K.num(d) > 100) return true;
      } else if (!(K.moneyAmountParse(s) > 0)) return true;
    }
    return false;
  }
  function saveMoneyBtns(kind) {
    kind = kind === "sale" ? "sale" : "repair";
    var isSale = kind === "sale";
    var stepV = readMoneyRows("mbStepList"), quickV = readMoneyRows("mbQuickList"), pctV = isSale ? readMoneyRows("mbPctList") : null;
    if (moneyRowsInvalid(stepV, false) || moneyRowsInvalid(quickV, false)) { toast("금액 버튼은 0보다 큰 숫자만 넣어 주세요", true); return; }
    if (isSale && moneyRowsInvalid(pctV, true)) { toast("할인율은 0~100 사이 숫자만 넣어 주세요", true); return; }
    var old = moneyBtnsFor(kind);
    /* v94: 정비접수 모달에는 % 그룹이 없으니 저장할 때도 % 목록은 그대로 둔다 */
    var next = { step: K.moneyAmountList(stepV), quick: K.moneyAmountList(quickV), pct: isSale ? K.moneyPctList(pctV) : old.pct.slice() };
    var removed = [];
    (isSale ? ["step", "quick", "pct"] : ["step", "quick"]).forEach(function (g) {
      old[g].forEach(function (v) { if (next[g].indexOf(v) < 0) removed.push(g === "pct" ? v + "%" : K.moneyBtnLabel(v)); });
    });
    var apply = function () {
      SET.moneyBtns = (SET.moneyBtns && typeof SET.moneyBtns === "object") ? SET.moneyBtns : {};
      SET.moneyBtns[kind] = next;
      saveSettings();
      closeSheet();
      applyMoneySettingsToForm(kind);
      toast((kind === "sale" ? "판매등록" : "정비접수") + " 버튼을 저장했습니다");
    };
    if (removed.length) {
      var rmTxt = removed.slice(0, 4).join(", ") + (removed.length > 4 ? " 외 " + (removed.length - 4) + "개" : "");
      confirmAction({
        title: "버튼 항목 삭제",
        summary: rmTxt,
        message: "목록에서 뺀 항목을 저장하면 버튼에서 사라집니다.",
        note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
        okText: "삭제하고 저장"
      }).then(function (ok) { if (ok) apply(); });
      return;
    }
    apply();
  }
  function resetMoneyBtns(kind) {
    kind = kind === "sale" ? "sale" : "repair";
    var isSale = kind === "sale";
    var nm = isSale ? "판매등록" : "정비접수";
    confirmAction({
      title: nm + " 버튼 되돌리기",
      summary: isSale ? "수정한 금액 버튼 · 할인율 칩" : "수정한 금액 버튼",
      message: isSale ? "판매등록 화면의 금액 버튼과 할인율 칩을 기본값으로 되돌립니다." : "정비접수 화면의 금액 버튼을 기본값으로 되돌립니다.",
      note: "이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
      okText: "되돌리기"
    }).then(function (ok) {
      if (!ok) return;
      if (SET.moneyBtns && typeof SET.moneyBtns === "object") delete SET.moneyBtns[kind];
      saveSettings();
      openMoneyBtns(kind);
      applyMoneySettingsToForm(kind);
      toast(nm + " 버튼을 기본값으로 되돌렸습니다");
    });
  }

  /* 확인 뒤 실제로 입력칸을 비우는 함수 (정비·판매) */
  function clearRepairForm() {
    var form = el("formRepair");
    if (!form) return;
    try { form.reset(); } catch (e) { }
    REPAIR_EXTRA = []; /* v87: 추가 자전거 카드도 모두 지우고 1대 기본 상태로 */
    paintRepairExtra();
    recalc(form);
    UI.lastMoney = null;
    resetTags();
    $$(".chip.on", form).forEach(function (c) { c.classList.remove("on"); });
    paintRequired(form);
    refreshVisitPanel("repair");
    toast("입력칸을 비웠습니다");
  }
  function clearSaleForm() {
    var form = el("formSale");
    if (!form) return;
    try { form.reset(); } catch (e) { }
    UI.salePct = null;
    SALE_EXTRA = []; /* v84: 추가 자전거 행도 모두 지우고 1대 기본 상태로 */
    SALE_GOODS = []; /* v92: 용품 판매 태그 목록도 함께 초기화 */
    SALE_MAIN_SIZE = { modelKey: "", rowKey: "", manualLoc: false };
    if (el("s_deductLoc")) el("s_deductLoc").value = NO_DEDUCT;
    paintSaleExtra();
    paintGoodsTags();
    recalc(form);
    UI.lastMoney = null;
    paintSaleStock("");
    refreshVisitPanel("sale");
    toast("입력칸을 비웠습니다");
  }

  /* ---------------------------------------------------------- 13. 잠금 */
  var pinBuf = "";
  function paintDots(err) {
    var dots = $$("#lockDots i");
    dots.forEach(function (d, i) { d.classList.toggle("on", i < pinBuf.length); });
    var box = el("lockDots");
    if (err) {
      box.classList.add("err");
      setTimeout(function () { box.classList.remove("err"); }, 380);
    }
  }
  function checkPin() {
    if (pinBuf === String(SET.pin || "")) {
      el("lock").hidden = true;
      document.body.style.overflow = "";
      pinBuf = "";
      paintDots();
      el("lockSub").textContent = "4자리 PIN을 입력하세요";
      toast("잠금 해제");
      autoSyncFromSheet(false); /* 풀자마자 시트 최신 내용을 받아 온다 */
      ensureConsent(); /* v61: 잠금 상태로 시작했다면 풀린 뒤 초기 동의서 불러오기를 마저 한다 */
    } else {
      el("lockSub").textContent = "PIN이 맞지 않습니다";
      pinBuf = "";
      paintDots(true);
    }
  }
  function padPress(k) {
    if (k === "clear") pinBuf = "";
    else if (k === "del") pinBuf = pinBuf.slice(0, -1);
    else if (pinBuf.length < 4) pinBuf += k;
    paintDots();
    if (pinBuf.length === 4) setTimeout(checkPin, 130);
  }
  function showLock() {
    if (!SET.lock || !SET.pin) return;
    pinBuf = "";
    paintDots();
    var hint = el("lockHint");
    if (hint) {
      var demo = String((CFG.lock || {}).demoPin || "0000");
      hint.textContent = String(SET.pin) === demo
        ? "시험판 기본 PIN · " + demo
        : "PIN을 잊었다면 브라우저 사이트 데이터를 지우면 초기화됩니다";
    }
    el("lock").hidden = false;
    document.body.style.overflow = "hidden";
  }

  /* ---------------------------------------------------------- 14. 시트 동기화 */
  function pendingCount() {
    var n = 0;
    S.repairs.forEach(function (r) { if (!r.synced) n++; });
    S.sales.forEach(function (r) { if (!r.synced) n++; });
    S.tasks.forEach(function (r) { if (!r.synced) n++; });
    if (S.stockPending) Object.keys(S.stockPending).forEach(function (k) { n++; });
    if (S.edits) n += S.edits.length; /* 시트 행 수정 대기 */
    if (!TIRE_SYNC.unsupported && S.tires) S.tires.forEach(function (t) { if (t && t._sync) n++; }); /* v95: 타이어 대기 */
    if (!TIRE_SYNC.unsupported && S.foldTires) S.foldTires.forEach(function (t) { if (t && t._sync) n++; }); /* v110: 폴드타이어 대기 */
    if (!SHOE_SYNC.unsupported && S.shoes) S.shoes.forEach(function (t) { if (t && t._sync) n++; }); /* v112: 슈즈 대기 */
    return n;
  }
  /* 재고 조정을 '아직 시트에 안 올라간 것'으로 표시한다 (값은 조정할 때마다 +1 씩 올라가는 횟수) */
  function markStockPending(key) {
    if (!S.stockPending) S.stockPending = {};
    S.stockPending[key] = (Number(S.stockPending[key]) || 0) + 1;
  }
  /* 시트에 아직 못 보낸 대기 항목 — 설정 화면에서 무엇이 남았는지 보여 주고 비울 수 있게 한다 (v42) */
  function baseByRow(kind, row) {
    var list = kind === "repair" ? BASE.repair : kind === "sale" ? BASE.sales : kind === "task" ? BASE.tasks : [];
    for (var i = 0; i < list.length; i++) if (Number(K.rowOf(list[i])) === Number(row)) return list[i];
    return null;
  }
  function pendingName(o) {
    if (!o) return "";
    var v = o.고객명 || o.모델명 || o.진행업무 || o.접수내용 || o.내용 || "";
    return String(v).slice(0, 24);
  }
  function pendingItems() {
    var items = [];
    (S.repairs || []).forEach(function (r) {
      if (!r.synced) items.push({ kind: "정비", name: pendingName(r) || "이름 없음", sub: "새 정비 접수" });
    });
    (S.sales || []).forEach(function (r) {
      if (!r.synced) items.push({ kind: "판매", name: pendingName(r) || "이름 없음", sub: "새 판매 등록" });
    });
    (S.tasks || []).forEach(function (r) {
      if (!r.synced) items.push({ kind: "업무", name: pendingName(r) || "제목 없음", sub: "새 업무" });
    });
    (S.edits || []).forEach(function (op) {
      var d = op.data || {};
      var rec = baseByRow(op.type, op.row);
      var kn = { repair: "정비", sale: "판매", task: "업무" }[op.type] || "시트";
      var cols = Object.keys(d).filter(function (k) { return k !== "상태"; });
      items.push({
        kind: "수정",
        name: pendingName(d) || pendingName(rec) || ("시트 " + op.row + "행"),
        sub: kn + " · 시트 " + op.row + "행" + (cols.length ? " · " + cols.slice(0, 3).join("·") : "")
      });
    });
    if (S.stockPending) Object.keys(S.stockPending).forEach(function (key) {
      var row = BASE.inventory.filter(function (r) { return r.__key === key; })[0];
      var nm = row ? (row.모델명 || "모델명 없음") : "재고 " + key;
      if (row && (row.색상 || row.사이즈)) nm += " " + [row.색상, row.사이즈].filter(Boolean).join(" ");
      items.push({ kind: "재고조정", name: nm, sub: "조정 " + (Number(S.stockPending[key]) || 1) + "회" });
    });
    return items;
  }
  function pendingInnerHtml() {
    var items = pendingItems();
    if (!items.length) return "";
    var shown = items.slice(0, 12);
    return '<div class="pend-box" id="pendList">' +
      '<div class="pend-head">시트에 못 보낸 대기 ' + items.length + '건</div>' +
      '<ul class="pend-list">' + shown.map(function (it) {
        return '<li><span class="pend-kind">' + h(it.kind) + "</span>" +
          '<span class="pend-main"><b>' + h(it.name) + "</b>" + (it.sub ? "<small>" + h(it.sub) + "</small>" : "") + "</span></li>";
      }).join("") + "</ul>" +
      (items.length > shown.length ? '<p class="hint">…외 ' + (items.length - shown.length) + "건</p>" : "") +
      '<div class="sheet-actions"><button class="btn sm ghost" type="button" data-act="clearPending" style="color:var(--red)">대기 기록 비우기</button></div>' +
      "</div>";
  }
  function paintPendingList() {
    var box = el("pendListBox");
    if (box) box.innerHTML = pendingInnerHtml();
  }
  /* 대기 기록 비우기 — 시트에 못 보낸 수정·재고 조정·새 기록을 이 기기에서 지운다 */
  function clearPending() {
    var n = pendingCount();
    if (!n) { toast("비울 대기 기록이 없습니다"); return; }
    confirmAction({
      title: "대기 기록 비우기",
      summary: "시트에 아직 못 보낸 대기 기록 " + n + "건",
      message: "이 기기에 남은 대기 기록을 모두 지웁니다. 구글 시트에는 반영되지 않습니다.",
      note: "되돌릴 수 없습니다. 이 기기에만 저장된 대기 기록이 사라집니다.",
      okText: "비우기"
    }).then(function (ok) {
      if (!ok) return;
      S.edits = [];
      S.stockPending = {};
      S.stock = {}; /* v53: 대기 중이던 재고 조정도 함께 비운다 — 남겨 두면 시트 값과 화면이 어긋난다 */
      if (S.stockLog) S.stockLog = S.stockLog.filter(function (l) { return l.synced !== false; });
      S.repairs = S.repairs.filter(function (r) { return r.synced; });
      S.sales = S.sales.filter(function (r) { return r.synced; });
      S.tasks = S.tasks.filter(function (r) { return r.synced; });
      saveData();
      updateSync();
      render();
      openSettings();
      toast("대기 기록 " + n + "건을 비웠습니다");
    });
  }
  function syncText() {
    var conn = sheetConn();
    var pend = pendingCount();
    if (!conn.url) return "시트 미연결 · 내장 데이터와 이 기기 기록으로만 동작합니다.";
    if (!conn.token) return "주소만 저장됨 · 잠금 토큰(?token=…)을 함께 넣어야 시트가 열립니다.";
    if (pend) return "연결됨 · 보낼 기록 " + pend + "건" + (SET.lastSync ? " · 최근 " + SET.lastSync : "");
    return "연결됨" + (SET.lastSync ? " · 최근 동기화 " + SET.lastSync : " · 아직 동기화 전");
  }
  /* v84: 시트 연결 버튼(헤더 칩·사이드바·설정)을 누를 때 화면에 남는 상태 문구
     — 연결 중… → ✓ 연결됨 · HH:MM / 연결 실패 · 사유. 통신 방식·주소·토큰은 그대로다. */
  var SYNC_UI = { busy: false, note: "", kind: "", timer: null };
  function setSyncNote(note, kind, holdMs) {
    if (SYNC_UI.timer) { clearTimeout(SYNC_UI.timer); SYNC_UI.timer = null; }
    SYNC_UI.note = note || "";
    SYNC_UI.kind = kind || "";
    if (holdMs) SYNC_UI.timer = setTimeout(function () {
      SYNC_UI.timer = null; SYNC_UI.note = ""; SYNC_UI.kind = "";
      updateSync();
    }, holdMs);
  }
  function updateSync() {
    var conn = sheetConn();
    var linked = !!conn.url && !!conn.token;
    var pend = pendingCount();
    var cls = linked ? (pend ? "warn" : "on") : (conn.url ? "warn" : "");
    var txt = linked ? (pend ? "동기화 " + pend + "건" : "시트 연결") : (conn.url ? "토큰 필요" : "시트 미연결");
    var busy = !!SYNC_UI.busy;
    if (busy) { txt = "연결 중…"; cls = "warn"; }
    else if (SYNC_UI.note) { txt = SYNC_UI.note; cls = SYNC_UI.kind === "fail" ? "warn" : "on"; }
    [
      { chip: el("syncChip"), label: el("syncChipTxt") },
      { chip: el("railSync"), label: el("railSyncTxt") }
    ].forEach(function (pair) {
      if (!pair.chip) return;
      pair.chip.classList.remove("on", "warn", "busy");
      if (busy) pair.chip.classList.add("busy");
      if (cls) pair.chip.classList.add(cls);
      if (pair.label) pair.label.textContent = txt;
      if (pair.chip.setAttribute) pair.chip.setAttribute("aria-busy", busy ? "true" : "false");
      if (String(pair.chip.tagName || "") === "BUTTON") pair.chip.disabled = busy;
    });
    var meta = el("railMeta");
    if (meta) meta.textContent = "v" + (CFG.version || "1.0") + " · 데이터 " + ((D.meta && D.meta.generated) || "—");
  }


  /* 자동 반영 상태 — 앱을 열 때·다시 돌아올 때 조용히 시트를 받아 온다 */
  var AUTO_SYNC_GAP = 25000;      /* 자동 반영은 25초에 한 번만 (탭을 몇 번 오가도 요청이 몰리지 않게) */
  var AUTO_SYNC_ERR_GAP = 120000; /* 실패 토스트도 2분에 한 번만 */
  var autoSyncAt = 0, autoSyncBusy = false, autoSyncErrAt = 0;

  /* 시트에서 받은 마지막 스냅샷을 이 기기 localStorage 에 저장해 둔다.
     앱을 열 때 0ms 만에 그대로 그려 보여 주고, boot/recent 로 최신 행만 덮어 빠르게 맞춘다. */
  function saveSheetCache() {
    try {
      localStorage.setItem(SHEETKEY, JSON.stringify({
        at: Date.now(), fullAt: fullSyncAt,
        repair: BASE.repair, sales: BASE.sales, inventory: BASE.inventory, tasks: BASE.tasks,
        consent: BASE.consent, consentFull: consentFull
      }));
    } catch (e) { /* 용량 부족 등으로 못 써도 앱은 그대로 동작 */ }
  }
  function loadSheetCache() {
    try {
      var raw = localStorage.getItem(SHEETKEY);
      if (!raw) return false;
      var o = JSON.parse(raw);
      if (!o || !o.repair || !o.sales || !o.inventory || !o.tasks) return false;
      if (o.repair.length && K.rowOf(o.repair[0]) === null) return false;
      BASE.repair = keyed(o.repair, "b");
      BASE.sales = keyed(o.sales, "b");
      BASE.inventory = keyed(o.inventory, "b");
      BASE.tasks = keyed(o.tasks, "b");
      BASE.consent = prepConsent(keyed(o.consent || [], "c"));
      consentFull = !!o.consentFull;
      /* 예전 캐시에 남아 있던 출퇴근은 이 기기 원장으로 한 번 옮기고, 이후에는 시트를 읽지 않는다 */
      if (o.att && o.att.length) migrateAttCache(o.att);
      fullSyncAt = Number(o.fullAt) || 0;
      return true;
    } catch (e) { return false; }
  }

  function sheetApiUrl(conn, query) {
    var api = withToken(conn.url, conn.token);
    return api + (api.indexOf("?") >= 0 ? "&" : "?") + query;
  }
  function sheetAllUrl(conn, fresh) {
    return sheetApiUrl(conn, "action=all&compact=1" + (fresh ? "&fresh=1" : ""));
  }
  function sheetBootUrl(conn) { return sheetApiUrl(conn, "action=boot&compact=1"); }
  function sheetRecentUrl(conn) { return sheetApiUrl(conn, "action=recent&compact=1"); }
  function hashStr(s) {
    var h = 5381, i = 0, n = s.length;
    for (; i < n; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0;
    return (h >>> 0).toString(36) + "." + n;
  }
  function fetchJson(url, timeoutMs) {
    var ctl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var timer = null;
    var opts = { cache: "no-store" };
    if (ctl) {
      opts.signal = ctl.signal;
      timer = setTimeout(function () { try { ctl.abort(); } catch (e) { } }, timeoutMs || 15000);
    }
    var clear = function () { if (timer) { clearTimeout(timer); timer = null; } };
    return fetch(url, opts)
      .then(function (res) { return res.text(); })
      .then(function (txt) {
        clear();
        var j;
        try { j = JSON.parse(txt); } catch (e) { throw new Error("시트 응답을 읽지 못했습니다"); }
        if (!j || j.ok === false) throw new Error((j && (j.message || j.error)) || "응답 오류");
        return { data: j, sig: hashStr(txt) };
      })
      .catch(function (err) {
        clear();
        if (err && (err.name === "AbortError" || /aborted/i.test(String(err.message || "")))) throw new Error("응답 시간 초과");
        throw err;
      });
  }
  /* 전체 받기 (action=all) — 오래된 행·재고까지 전부 */
  function pullSheet(conn, fresh) {
    return fetchJson(sheetAllUrl(conn, fresh), 20000).then(function (r) {
      applySheetData(r.data);
      fullSyncAt = Date.now();
      invSyncedAt = Date.now();
      saveSheetCache();
      return r;
    });
  }
  /* v53: 재고 탭을 열 때 — 재고가 낡았으면(30초 이상) 재고 탭만 빠르게 다시 받아
     시트에서 직접 고친 재고도 바로 화면에 반영한다. (boot/recent 응답에는 재고가 없다) */
  var INV_SYNC_GAP = 30000;
  var invSyncedAt = 0, invBusy = false;
  function ensureInventoryFresh(force) {
    var conn = sheetConn();
    if (!conn.url || !conn.token) return;
    if (navigator.onLine === false) return;
    if (invBusy || pushActive > 0) return; /* 올리는 중에 받으면 기준이 엇갈린다 */
    if (!force && invSyncedAt && Date.now() - invSyncedAt < INV_SYNC_GAP) return;
    invBusy = true;
    var url = sheetApiUrl(conn, "action=tab&tab=inventory&compact=1&fresh=1");
    fetchJson(url, 15000).then(function (r) {
      invBusy = false;
      invSyncedAt = Date.now();
      if (pushActive > 0) return; /* 그 사이 조정을 올리기 시작했다 — 기준이 엇갈리지 않게 다음에 다시 받는다 */
      if (r.data && r.data.rules) setStockRules(r.data.rules); /* v26: 재고 드롭다운 목록 */
      var got = fromAny(r.data && r.data.data, COLS.inventory);
      if (!got) return;
      var oldInv = BASE.inventory;
      BASE.inventory = got;
      var changed = reconcileStockAfterPull(oldInv, got);
      saveSheetCache();
      if (changed) saveData();
      if (UI.tab === "stock") {
        refreshStockList();
        refreshStockSummary();
      }
      updateSync();
    }).catch(function () { invBusy = false; });
  }
  /* 앱 시작용 — 최근 정비 50 + 최근 판매 30 + 업무 전체만 (재고 없음) */
  function pullBoot(conn) {
    return fetchJson(sheetBootUrl(conn), 8000).then(function (r) {
      if (r.data && r.data.boot) {
        var m = mergeSheetData(r.data);
        if (m.misaligned) {
          /* 행 번호가 밀렸다(다른 기기에서 등록·정렬 등으로 행이 바뀌었다) → 전체를 받아 맞춘다 */
          return pullSheet(conn, true).then(function (full) {
            return { data: full.data, sig: full.sig, changed: true, fast: false, realigned: true };
          });
        }
        if (m.changed) saveSheetCache();
        r.changed = m.changed; r.fast = true;
      } else {
        /* 옛 서버가 boot 를 모르면 전체 응답이 오므로 그대로 적용 */
        applySheetData(r.data); fullSyncAt = Date.now(); saveSheetCache(); r.fast = false;
      }
      return r;
    });
  }
  /* 다시 돌아올 때 — 최근 정비 80 + 최근 판매 50 + 업무 전체 */
  function pullRecent(conn) {
    return fetchJson(sheetRecentUrl(conn), 10000).then(function (r) {
      if (r.data && r.data.recent) {
        var m = mergeSheetData(r.data);
        if (m.misaligned) {
          return pullSheet(conn, true).then(function (full) {
            return { data: full.data, sig: full.sig, changed: true, fast: false, realigned: true };
          });
        }
        if (m.changed) saveSheetCache();
        r.changed = m.changed; r.fast = true;
      } else {
        applySheetData(r.data); fullSyncAt = Date.now(); saveSheetCache(); r.fast = false;
      }
      return r;
    });
  }

  function syncNow(btn) {
    var conn = sheetConn();
    if (SYNC_UI.busy) return; /* v84: 연결 중… 에는 다시 누르지 않는다 */
    if (!conn.url) {
      /* v84: 실패도 화면에 문구로 남긴다 — 연결 실패 · 사유 */
      setSyncNote("연결 실패 · 시트 주소 없음", "fail", 6000);
      var stNoUrl = el("setSyncState"); if (stNoUrl) stNoUrl.textContent = "연결 실패 · 시트 주소가 없습니다";
      updateSync();
      toast("설정에서 시트 주소를 먼저 넣어 주세요", true);
      return;
    }
    if (!conn.token) {
      setSyncNote("연결 실패 · 잠금 토큰 없음", "fail", 6000);
      var stNoTok = el("setSyncState"); if (stNoTok) stNoTok.textContent = "연결 실패 · 잠금 토큰이 없습니다";
      updateSync();
      toast("잠금 토큰이 없습니다 · 주소 뒤 ?token=… 까지 붙여 주세요", true);
      return;
    }
    var btnLabel = btn ? btn.textContent : "";
    if (btn) { btn.disabled = true; btn.textContent = "연결 중…"; }
    SYNC_UI.busy = true;
    updateSync(); /* 헤더·사이드바 시트 연결 버튼에도 '연결 중…' + disabled */
    var stBusy = el("setSyncState"); if (stBusy) stBusy.textContent = "연결 중… · 구글 시트에 연결하고 있습니다";
    autoSyncAt = Date.now(); /* 수동으로 맞춘 직후 자동 반영이 또 돌지 않게 */
    var finish = function (msg, err, noteTxt, noteKind) {
      SYNC_UI.busy = false;
      if (btn) { btn.disabled = false; btn.textContent = btnLabel || "지금 동기화"; }
      var stamp = new Date().toTimeString().slice(0, 5);
      var note = noteTxt || (err ? "연결 실패" : "✓ 연결됨 · " + stamp);
      setSyncNote(note, noteKind || (err ? "fail" : "ok"), err ? 12000 : 8000);
      var st = el("setSyncState");
      if (st) st.textContent = note;
      updateSync();
      paintPendingList();
      toast(msg, err);
    };
    /* 올릴 것이 없으면 받기 한 번으로 끝낸다. 올릴 것이 있으면 먼저 올리고 받기 한 번 (예전에는 받기·올리기·받기 3회) */
    var pushed = 0, failed = 0;
    var job = pendingCount() > 0
      ? Promise.resolve().then(function () { return pushChain; }) /* 진행 중인 저장 직후 전송이 끝난 뒤에 올린다 */
          .then(function () { return pushLocal(conn); })
          .then(function (res) { pushed = (res && res.ok) || 0; failed = (res && res.failed) || 0; return null; })
      : null;
    Promise.resolve(job)
      .then(function () { return pullSheet(conn, true); })
      .then(function () {
        var dropped = dropSynced();
        SET.lastSync = new Date().toTimeString().slice(0, 5);
        saveSettings();
        render();
        if (failed > 0) {
          /* 받기는 됐지만 못 올린 기록이 남았다 — 맞췄다고 하지 않고 몇 건이 실패했는지 알린다 (v42) */
          finish("시트 수신 완료 · 전송 실패 " + failed + "건 (설정에서 확인/비우기)" + (pushed ? " · " + pushed + "건 전송" : ""), true, "연결됨 · 전송 실패 " + failed + "건", "fail");
        } else {
          finish("시트와 맞췄습니다 · ✓ 연결됨" + (pushed ? " · " + pushed + "건 전송" : "") + (dropped ? " · 이 기기 기록 " + dropped + "건 정리" : ""));
        }
      })
      .catch(function (err) {
        var reason = (err && err.message) ? String(err.message).slice(0, 40) : "주소와 배포 설정을 확인하세요";
        finish("연결 실패 · " + reason, true, "연결 실패 · " + reason, "fail");
      });
  }

  function fromSheet(list, cols, prefix) {
    var items = list || [];
    var rows = items.map(function (o) {
      return cols.map(function (c) { return o[c] == null ? "" : o[c]; });
    });
    if (!rows.length) return null;
    var objs = toObjs(cols, rows);
    items.forEach(function (o, i) { if (o && o._row != null) objs[i]._row = o._row; });
    return keyed(objs, prefix || "b");
  }
  /* 압축 형식 {cols, rows} 또는 예전 형식 [{...}, …] 둘 다 받는다 */
  function fromAny(src, cols, prefix) {
    if (!src) return null;
    if (src.cols && src.rows) {
      return src.rows.length ? keyed(toObjs(src.cols, src.rows), prefix || "b") : null;
    }
    return fromSheet(src, cols, prefix);
  }
  function applySheetData(j) {
    if (j.rules) setStockRules(j.rules); /* v26: 재고 드롭다운 목록 */
    var r = fromAny(j.repair, COLS.repair); if (r) BASE.repair = r;
    var s = fromAny(j.sales, COLS.sales); if (s) BASE.sales = s;
    var v = fromAny(j.inventory, COLS.inventory);
    if (v) {
      var oldInv = BASE.inventory;
      BASE.inventory = v;
      if (reconcileStockAfterPull(oldInv, v)) saveData();
    }
    var t = fromAny(j.tasks, COLS.tasks); if (t) BASE.tasks = t;
    if (j.tires !== undefined) applyTireData(j.tires, "tire"); /* v95: 클린쳐타이어 */
    if (j.foldTires !== undefined) applyTireData(j.foldTires, "fold"); /* v110: 폴드타이어 */
    if (j.shoes !== undefined) applyShoeData(j.shoes); /* v112: 슈즈 */
    if (j.consent) {
      var c = fromAny(j.consent, CONSENT_COLS, "c");
      BASE.consent = prepConsent(c || []);
      consentFull = true;
    }
    applyPendingEdits();
  }
  /* v53: 시트에서 재고를 새로 받은 뒤, 아직 시트에 못 올린 조정(S.stock)을 새 시트 값과 대조해 정리한다.
     (예전에는 조정을 시트에 보낸 뒤에도 지우지 않아, 새 시트 값 위에 또 얹혀 앱·시트가 어긋났다)
     · 시트 값이 이미 조정 결과와 같다 → 반영된 것 → 조정을 비운다 (done)
     · 시트 값이 그대로다 → 아직 못 올라간 조정 → 그대로 둔다 (keep)
     · 시트 값이 전과도 조정 결과와도 다르다 → 시트에서 직접 고쳤거나 다른 기기가 먼저 바꿈
       → 시트 값을 기준으로 되돌리고(조정을 비운다) 알린다 (conflict)
     · 행 번호가 밀려 다른 상품이 됐거나 행이 사라졌다 → 조정을 비운다 */
  function reconcileStockAfterPull(oldInv, newInv) {
    if (!S.stock) return false;
    var oldBy = {}, newBy = {};
    (oldInv || []).forEach(function (r) { if (r && r.__key) oldBy[r.__key] = r; });
    (newInv || []).forEach(function (r) { if (r && r.__key) newBy[r.__key] = r; });
    var keys = Object.keys(S.stock);
    if (!keys.length) return false;
    var changed = false, conflictNames = [];
    keys.forEach(function (key) {
      var oldRow = oldBy[key] || null;
      var newRow = newBy[key] || null;
      var st;
      if (!newRow) st = "gone";
      else if (!oldRow) st = "conflict";
      else if (String(oldRow.모델명 || "") !== String(newRow.모델명 || "") || String(oldRow.색상 || "") !== String(newRow.색상 || "") || String(oldRow.사이즈 || "") !== String(newRow.사이즈 || "")) st = "conflict";
      else st = K.stockDeltaState(oldRow, newRow, S.stock[key]);
      if (st === "keep") return;
      delete S.stock[key];
      if (S.stockPending) delete S.stockPending[key];
      changed = true;
      if (st === "done") {
        (S.stockLog || []).forEach(function (l) { if (l.key === key && l.synced === false) l.synced = true; });
      } else if (st === "conflict") {
        if (S.stockLog) S.stockLog = S.stockLog.filter(function (l) { return !(l.key === key && l.synced === false); });
        conflictNames.push(newRow.모델명 || "상품");
      }
    });
    if (conflictNames.length) toast("시트 재고가 바뀌어 있어 최신 값으로 맞췄습니다 · " + conflictNames.slice(0, 2).join(", ") + (conflictNames.length > 2 ? " 외" : ""), true);
    return changed;
  }
  /* v53: 시트가 재고 조정을 받아 준 뒤 — 시트에 쓴 값을 새 기준으로 삼고, 그 사이 더 눌린 만큼만 조정으로 남긴다 */
  function commitStockPush(p, body) {
    var sent = body.locations || null;
    var hasDelta = !!(S.stock && S.stock[p.key]);
    var res = K.stockAfterPush(p.row, sent, hasDelta ? S.stock[p.key] : null);
    LOCS.forEach(function (l) { p.row[l] = res.row[l]; });
    p.row.총재고 = res.total;
    if (res.delta) S.stock[p.key] = res.delta;
    else delete S.stock[p.key];
    if (S.stockPending && S.stockPending[p.key] === p.rev) delete S.stockPending[p.key];
    saveSheetCache();
  }
  /* boot/recent 의 최근 행들을 _row 기준으로 기존 목록에 합친다.
     시트 행 번호가 밀렸으면(다른 기기 등록·정렬 등) misaligned:true 를 돌려주고 합치지 않는다. */
  function rowSig(r, kind) {
    if (!r) return "";
    if (kind === "repair") return [K.normDate(r.접수일), r.고객명 || "", r.모델명 || "", r.접수내용 || "", r.결제예정총액 == null ? "" : r.결제예정총액].join("|");
    return [K.normDate(r.계약일), r.고객명 || "", r.모델명 || "", r.내용 || "", r.결제총액 == null ? "" : r.결제총액].join("|");
  }
  function mergeAligned(baseList, incList, kind) {
    var by = {};
    (baseList || []).forEach(function (r) { var rn = K.rowOf(r); if (rn !== null) by[rn] = r; });
    var checked = 0, hit = 0;
    (incList || []).forEach(function (r) {
      var rn = K.rowOf(r); if (rn === null) return;
      var b = by[rn]; if (!b) return;
      checked++;
      if (rowSig(b, kind) === rowSig(r, kind)) hit++;
    });
    if (!checked) return true;
    return hit >= Math.ceil(checked / 2);
  }
  function mergeSheetData(j) {
    var chkRep = fromAny(j.repair, COLS.repair);
    var chkSale = fromAny(j.sales, COLS.sales);
    if (chkRep && !mergeAligned(BASE.repair, chkRep, "repair")) return { changed: false, misaligned: true };
    if (chkSale && !mergeAligned(BASE.sales, chkSale, "sale")) return { changed: false, misaligned: true };
    var any = false;
    function mergeOne(key, cols) {
      var src = j[key];
      if (!src) return;
      var inc = fromAny(src, cols);
      if (!inc) return;
      var res = K.mergeByRow(BASE[key], inc);
      if (!res.ok) return;
      BASE[key] = res.list;
      if (res.changed) any = true;
    }
    mergeOne("repair", COLS.repair);
    mergeOne("sales", COLS.sales);
    mergeOne("tasks", COLS.tasks);
    if (j.tires !== undefined) { if (applyTireData(j.tires, "tire")) any = true; } /* v95: 클린쳐타이어 (boot/recent) */
    if (j.foldTires !== undefined) { if (applyTireData(j.foldTires, "fold")) any = true; } /* v110: 폴드타이어 (boot/recent) */
    if (j.shoes !== undefined) { if (applyShoeData(j.shoes)) any = true; } /* v112: 슈즈 (boot/recent) */
    if (j.consent) {
      var cin = fromAny(j.consent, CONSENT_COLS, "c");
      if (cin) {
        var cres = K.mergeByRow(BASE.consent, cin);
        if (cres.ok) {
          BASE.consent = prepConsent(cres.list);
          if (cres.changed) any = true;
        }
      }
    }
    applyPendingEdits();
    return { changed: any, misaligned: false };
  }
  /* 정비동의서 전체(action=tab&tab=consent) — #/consent 나 동의서 검색을 열 때만 불러온다 */
  function pullConsentTab(conn, fresh) {
    var api = withToken(conn.url, conn.token);
    var url = api + (api.indexOf("?") >= 0 ? "&" : "?") + "action=tab&compact=1&tab=consent" + (fresh ? "&fresh=1" : "");
    return fetchJson(url, 12000).then(function (r) {
      var got = r.data && r.data.data;
      var list = fromAny(got, CONSENT_COLS, "c");
      BASE.consent = prepConsent(list || []);
      consentFull = true;
      saveSheetCache();
      return r;
    });
  }
  /* 연결돼 있고 아직 전체 동의서를 안 받았을 때만 조용히 한 번 불러온다 */
  function ensureConsent() {
    if (consentFull || consentBusy) { if (consentFull && !consentBusy) markConsentConsentDone(); return; }
    var conn = sheetConn();
    if (!conn.url || !conn.token || navigator.onLine === false) { paintConsentWidgets(); markConsentConsentDone(); return; }
    consentBusy = true;
    paintConsentWidgets();
    if (UI.tab === "consent") refreshConsentList();
    pullConsentTab(conn, false).then(function () {
      consentBusy = false;
      paintConsentWidgets();
      if (UI.tab === "consent") refreshConsentList();
      var hubN = document.querySelector("[data-consent-hub]");
      if (hubN) hubN.textContent = consentCountText();
      markConsentConsentDone();
    }).catch(function (err) {
      consentBusy = false;
      paintConsentWidgets();
      if (UI.tab === "consent") refreshConsentList();
      markConsentConsentDone();
      toast("정비동의서를 불러오지 못했습니다 · " + (err && err.message ? err.message : "시트 연결을 확인하세요"), true);
    });
  }
  function dropSynced() {
    var n = 0;
    ["repairs", "sales", "tasks"].forEach(function (k) {
      S[k] = S[k].filter(function (r) { if (r.synced) { n++; return false; } return true; });
    });
    if (n) saveData();
    return n;
  }

  /* 재고 행 하나의 현재 위치별 수량을 통째로 보낸다 (ymbike_ops_sync.gs 의 action:"stock" 형식)
     v53: 시트의 정확한 그 행에만 쓰도록 시트 행 번호(_row)와, 앱이 보고 있던 기준값(base)을 함께 보낸다.
     서버는 그 행이 이 상품이 아니거나(row_mismatch) 시트 현재 값이 base 와 다르면(stock_conflict)
     덮어쓰지 않고 이유와 현재 값을 돌려준다. */  function stockBody(row, key, token) {
    var s = K.stockOf(row, S.stock[key]);
    var locs = {}, base = {};
    LOCS.forEach(function (l) { locs[l] = s[l]; base[l] = K.num(row[l]); });
    var body = { action: "stock", model: row.모델명 || "", locations: locs, base: base, token: token || "" };
    if (row._row !== undefined && row._row !== null && row._row !== "") body.row = Number(row._row);
    if (row.색상) body.color = row.색상;
    if (row.사이즈) body.size = row.사이즈;
    return body;
  }

  /* v95: 시트 '클린쳐타이어'(tires) · v110 '폴드타이어'(foldTires) 응답을 이 기기 목록에 반영한다.
     대기 중인 변경(_sync)이 있으면 시트 목록 위에 덮어쓰고, 없으면 시트 목록을 그대로 쓴다.
     kind "fold" 는 S.foldTires, 그 밖에는 기존 그대로 S.tires 를 다룬다. */
  function applyTireData(src, kind) {
    if (!src || src.cols === undefined) return false;
    var fold = kind === "fold";
    var sheetList = K.tireFromCompact(src, fold ? "fold" : "tire") || [];
    var listKey = fold ? "foldTires" : "tires";
    var before = JSON.stringify(S[listKey] || []);
    S[listKey] = K.tireMergeLocal(sheetList, S[listKey] || []);
    if (fold) S.foldTireInit = true; else S.tireInit = true;
    var changed = JSON.stringify(S[listKey]) !== before;
    if (changed) saveData();
    return changed;
  }
  /* v97: 시트에 실려 있는 원래 이름(브랜드 · 규격) — 수정·삭제 대조(expect)에 쓴다.
     v110: 폴드타이어(_fold)는 모델명(메모)까지 대조해야 같은 브랜드·규격의 다른 모델과 안 섞인다. */
  function tireOrig(t) {
    var n = K.tireNorm(t);
    var out = {
      브랜드: t._orig브랜드 !== undefined ? String(t._orig브랜드) : n.브랜드,
      규격: t._orig규격 !== undefined ? String(t._orig규격) : n.규격
    };
    if (t._fold) out.메모 = t._orig메모 !== undefined ? String(t._orig메모) : n.메모;
    return out;
  }
  /* v97: 타이어 대기 항목을 시트로 보낼 본문 — tire_add / tire_save / tire_adjust / tire_delete
     expect 는 브랜드 · 규격 두 값을 모두 대조한다. 같은 규격이라도 켄다 27.5 와 슈발베 27.5 를 안전하게 구분.
     v110: 폴드타이어 레코드(_fold)는 tab:"fold" 를 붙여 Apps Script 가 '폴드타이어' 탭을 쓰게 한다. */
  function tirePayload(t, token) {
    var n = K.tireNorm(t);
    var fold = !!t._fold;
    var rec = { 브랜드: n.브랜드, 규격: n.규격, 수량: n.수량, 메모: n.메모 };
    var og = tireOrig(t);
    if (t._sync === "delete") {
      var bd = { action: "tire_delete", expect: og, token: token || "" };
      if (fold) bd.tab = "fold";
      if (t._row) bd.row = Number(t._row);
      return bd;
    }
    if (t._sync === "adjust") {
      var ba = { action: "tire_adjust", 브랜드: og.브랜드, 규격: og.규격, delta: Number(t._delta) || 0, token: token || "" };
      if (fold) { ba.tab = "fold"; ba.메모 = og.메모; }
      if (t._row) ba.row = Number(t._row);
      return ba;
    }
    if (t._sync === "save" && t._row) {
      var bs = { action: "tire_save", row: Number(t._row), expect: og, record: rec, token: token || "" };
      if (fold) bs.tab = "fold";
      return bs;
    }
    var bn = { action: "tire_add", record: rec, token: token || "" };
    if (fold) bn.tab = "fold";
    return bn;
  }
  /* 시트 대기 항목이 어느 목록에 속하는지 — 폴드타이어는 _fold: 1 */
  function tireListKeyOf(t) { return t && t._fold ? "foldTires" : "tires"; }
  function tireAfterPush(t, j) {
    var key = tireListKeyOf(t);
    var op = t._sync;
    if (op === "delete") {
      S[key] = (S[key] || []).filter(function (x) { return x !== t && x.__key !== t.__key; });
    } else {
      if (j && j.row) t._row = Number(j.row);
      if (op === "adjust" && j && j["수량"] !== undefined && j["수량"] !== null && j["수량"] !== "") t.수량 = K.num(j["수량"]);
      if (t._row) { var n = K.tireNorm(t); t._orig브랜드 = n.브랜드; t._orig규격 = n.규격; if (t._fold) t._orig메모 = n.메모; }
      delete t._delta;
      delete t._sync;
    }
    saveData();
  }
  function tireAfterPushFail(t, j) {
    var code = j && j.error;
    if (code === "row_mismatch" || code === "row_not_found" || code === "duplicate") {
      var key = tireListKeyOf(t);
      if (t._sync === "delete") S[key] = (S[key] || []).filter(function (x) { return x !== t && x.__key !== t.__key; });
      else { delete t._row; t._sync = "add"; delete t._delta; delete t._orig브랜드; delete t._orig규격; delete t._orig메모; }
      saveData();
    }
  }
  function tireUnsupported(j) {
    if (!j) return false;
    if (j.error === "unsupported") return true;
    var msg = String((j.message || "") + " " + (j.error || ""));
    return /알 수 없는|unknown/i.test(msg);
  }
  /* v112: 시트 '슈즈'(shoes) 응답을 이 기기 목록(S.shoes)에 반영한다 (타이어와 같은 규칙) */
  function applyShoeData(src) {
    if (!src || src.cols === undefined) return false;
    var sheetList = K.shoeFromCompact(src) || [];
    var before = JSON.stringify(S.shoes || []);
    S.shoes = K.shoeMergeLocal(sheetList, S.shoes || []);
    K.shoeFillPrices(S.shoes); /* v115: 7열 시트·예전 저장분에도 씨앗 소비자가·가격비고를 채운다 */
    S.shoesInit = true;
    var changed = JSON.stringify(S.shoes) !== before;
    if (changed) saveData();
    return changed;
  }
  /* v112: 시트에 실려 있는 원래 값 — 수정·삭제 대조(expect)에 쓴다 (브랜드·구분·모델명·사이즈·색상) */
  function shoeOrig(t) {
    var n = K.shoeNorm(t);
    return {
      브랜드: t && t._orig브랜드 !== undefined ? String(t._orig브랜드) : n.브랜드,
      구분: t && t._orig구분 !== undefined ? String(t._orig구분) : n.구분,
      모델명: t && t._orig모델명 !== undefined ? String(t._orig모델명) : n.모델명,
      사이즈: t && t._orig사이즈 !== undefined ? String(t._orig사이즈) : n.사이즈,
      색상: t && t._orig색상 !== undefined ? String(t._orig색상) : n.색상
    };
  }
  /* v112: 슈즈 대기 항목을 시트로 보낼 본문 — shoe_add / shoe_save / shoe_adjust / shoe_delete */
  function shoePayload(t, token) {
    var n = K.shoeNorm(t);
    var rec = { 브랜드: n.브랜드, 구분: n.구분, 모델명: n.모델명, 사이즈: n.사이즈, 색상: n.색상, 수량: n.수량, 메모: n.메모, 소비자가: n.소비자가, 가격비고: n.가격비고 }; /* v115: 소비자가·가격비고 포함 */
    var og = shoeOrig(t);
    if (t._sync === "delete") {
      var bd = { action: "shoe_delete", expect: og, token: token || "" };
      if (t._row) bd.row = Number(t._row);
      return bd;
    }
    if (t._sync === "adjust") {
      var ba = { action: "shoe_adjust", expect: og, delta: Number(t._delta) || 0, token: token || "" };
      if (t._row) ba.row = Number(t._row);
      return ba;
    }
    if (t._sync === "save" && t._row) return { action: "shoe_save", row: Number(t._row), expect: og, record: rec, token: token || "" };
    return { action: "shoe_add", record: rec, token: token || "" };
  }
  function shoeAfterPush(t, j) {
    var op = t._sync;
    if (op === "delete") S.shoes = (S.shoes || []).filter(function (x) { return x !== t && x.__key !== t.__key; });
    else {
      if (j && j.row) t._row = Number(j.row);
      if (op === "adjust" && j && j["수량"] !== undefined && j["수량"] !== null && j["수량"] !== "") t.수량 = K.num(j["수량"]);
      if (t._row) { var n = K.shoeNorm(t); t._orig브랜드 = n.브랜드; t._orig구분 = n.구분; t._orig모델명 = n.모델명; t._orig사이즈 = n.사이즈; t._orig색상 = n.색상; }
      delete t._delta;
      delete t._sync;
    }
    saveData();
  }
  function shoeAfterPushFail(t, j) {
    var code = j && j.error;
    if (code === "row_mismatch" || code === "row_not_found" || code === "duplicate") {
      if (t._sync === "delete") S.shoes = (S.shoes || []).filter(function (x) { return x !== t && x.__key !== t.__key; });
      else { delete t._row; t._sync = "add"; delete t._delta; delete t._orig브랜드; delete t._orig구분; delete t._orig모델명; delete t._orig사이즈; delete t._orig색상; }
      saveData();
    }
  }

  /* 대기 중인 기록(시트 행 수정·정비·판매·업무 추가 + 재고 조정)을 시트에 차례로 올린다. 결과 { total, ok, failed } */
  function removeEdit(id) {
    if (!S.edits) return;
    S.edits = S.edits.filter(function (e) { return e.id !== id; });
  }
  function pushLocal(conn) {
    var pend = [];
    if (S.edits) S.edits.forEach(function (op) { pend.push({ edit: true, op: op }); });
    S.repairs.forEach(function (r) { if (!r.synced) pend.push({ type: "repair", record: r }); });
    S.sales.forEach(function (r) { if (!r.synced) pend.push({ type: "sale", record: r }); });
    S.tasks.forEach(function (r) { if (!r.synced) pend.push({ type: "task", record: r }); });
    if (S.stockPending) {
      Object.keys(S.stockPending).forEach(function (key) {
        var row = BASE.inventory.filter(function (r) { return r.__key === key; })[0];
        if (!row) { delete S.stockPending[key]; return; }
        pend.push({ stock: true, key: key, rev: S.stockPending[key], row: row });
      });
    }
    if (!TIRE_SYNC.unsupported && S.tires) S.tires.forEach(function (t) { if (t && t._sync) pend.push({ tire: t }); }); /* v95: 클린쳐타이어 */
    if (!TIRE_SYNC.unsupported && S.foldTires) S.foldTires.forEach(function (t) { if (t && t._sync) pend.push({ tire: t }); }); /* v110: 폴드타이어 */
    if (!SHOE_SYNC.unsupported && S.shoes) S.shoes.forEach(function (t) { if (t && t._sync) pend.push({ shoe: t }); }); /* v112: 슈즈 */
    var postUrl = withToken(conn.url, conn.token); /* 주소에도, 본문에도 토큰을 넣어 둔다 */
    var i = 0, ok = 0, failed = 0, added = 0, needPull = false;
    var tireChanged = false, tireSkipped = false, shoeChanged = false, shoeSkipped = false;
    pushActive++;
    function step() {
      if (i >= pend.length) return Promise.resolve({ total: pend.length, ok: ok, failed: failed, added: added });
      var p = pend[i++];
      if (p.tire && TIRE_SYNC.unsupported) { tireSkipped = true; return step(); } /* 예전 스크립트면 남은 타이어 요청도 건너뛴다 */
      if (p.shoe && SHOE_SYNC.unsupported) { shoeSkipped = true; return step(); }
      var body;
      if (p.edit) {
        body = K.updatePayload(p.op.type, p.op.row, p.op.data, p.op.expect, conn.token || "");
      } else if (p.tire) {
        body = tirePayload(p.tire, conn.token);
      } else if (p.shoe) {
        body = shoePayload(p.shoe, conn.token); /* v112: 슈즈 */
      } else if (p.stock) {
        /* 보내는 사이에 재고를 다시 받았을 수 있어, 지금 기준(Base)의 같은 행으로 다시 찾는다 */
        var liveRow = BASE.inventory.filter(function (r) { return r.__key === p.key; })[0];
        if (!liveRow) { if (S.stockPending) delete S.stockPending[p.key]; failed++; return step(); }
        p.row = liveRow;
        body = stockBody(liveRow, p.key, conn.token);
        /* v36: 이 재고 행에 아직 시트로 못 보낸 변경 이력이 있으면 함께 보낸다 */
        var logs = (S.stockLog || []).filter(function (l) { return l.synced === false && l.key === p.key; });
        if (logs.length) {
          body.logs = logs.map(function (l) {
            return { 일시: l.일시, 모델명: l.모델명, 색상: l.색상 || "", 사이즈: l.사이즈 || "", 수입사: l.수입사, 위치: l.위치, 변경전: l.변경전, 변경후: l.변경후, 차이: l.차이, 담당자: l.담당자, 비고: l.비고 };
          });
        }
      } else {
        body = { action: "add", type: p.type, record: p.record, token: conn.token || "" };
      }
      return fetch(postUrl, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify(body)
      }).then(function (res) { return res.json(); }).then(function (j) {
        var good = !!(j && j.ok !== false);
        if (p.stock && good && j.updated !== undefined && Number(j.updated) <= 0) good = false; /* 시트에서 해당 재고 행을 못 찾음 */
        if (p.tire) {
          if (good) { ok++; tireAfterPush(p.tire, j); tireChanged = true; }
          else if (tireUnsupported(j)) {
            /* v95: 예전 Apps Script — 타이어 지원이 없다. 이 기기에 저장된 값은 그대로 두고 이번 동기화에서는 건너뛴다 */
            TIRE_SYNC.unsupported = true; tireSkipped = true;
          } else { failed++; tireAfterPushFail(p.tire, j); tireChanged = true; }
          saveData();
          return step();
        }
        /* v112: 슈즈 — tire_add/save/adjust/delete 와 같은 방식 · 예전 스크립트(슈즈 미지원)면 이 기기 저장만 */
        if (p.shoe) {
          if (good) { ok++; shoeAfterPush(p.shoe, j); shoeChanged = true; }
          else if (tireUnsupported(j)) {
            SHOE_SYNC.unsupported = true; shoeSkipped = true;
          } else { failed++; shoeAfterPushFail(p.shoe, j); shoeChanged = true; }
          saveData();
          return step();
        }
        if (p.edit) {
          if (good) {
            ok++;
            removeEdit(p.op.id);
          } else {
            failed++;
            /* 다시 보내도 안 되는 오류(행이 바뀜·삭제됨)는 대기열에서 빼고 시트 기준으로 돌아간다 */
            if (j && (j.error === "row_mismatch" || j.error === "row_not_found")) removeEdit(p.op.id);
          }
        } else if (p.stock && !good && j && (j.error === "stock_conflict" || j.error === "row_mismatch" || j.error === "row_not_found" || j.error === "ambiguous_row")) {
          /* v53: 시트 값이 앱이 보고 있던 값과 다르다(시트에서 직접 고쳤거나 다른 기기가 먼저 바꿈, 행이 밀림)
             → 덮어쓰지 않고 시트 기준으로 이 행을 되돌린다. 이 조정으로 생긴 아직 못 보낸 이력도 버린다. */
          failed++;
          needPull = true;
          if (S.stockPending && S.stockPending[p.key] === p.rev) {
            delete S.stockPending[p.key];
            delete S.stock[p.key];
            if (j.current) {
              LOCS.forEach(function (l) { if (j.current[l] !== undefined) p.row[l] = Number(j.current[l]) || 0; });
              p.row.총재고 = LOCS.reduce(function (a, l) { return a + (Number(p.row[l]) || 0); }, 0);
            }
            if (S.stockLog) S.stockLog = S.stockLog.filter(function (l) { return !(l.synced === false && l.key === p.key); });
            saveSheetCache();
            toast("시트 재고가 이미 바뀌어 있어 시트 값으로 맞췄습니다 · " + (p.row.모델명 || "재고"), true);
            if (autoRenderSafe()) render();
          }
        } else if (good) {
          ok++;
          if (p.stock) {
            /* v53: 시트가 받아 준 값(sent)을 새 기준으로 삼는다 — 조정(delta)을 지우고,
               보내는 사이에 더 눌렀으면(rev 가 바뀌면) 새 기준에 맞춘 차이만 남겨 다음 차례에 다시 보낸다 */
            commitStockPush(p, body);
            /* 시트에 반영됐으니 '조정 N종'·행 강조도 미전송 대기 기준으로 바로 맞춘다 */
            if (UI.tab === "stock") { refreshStockSummary(); refreshStockList(); }
            /* 시트가 로그를 실제로 받았다고 알려 줄 때만(logged) 시트 반영으로 표시한다 */
            if (body.logs && body.logs.length && j && j.logged !== undefined && Number(j.logged) >= body.logs.length) {
              (S.stockLog || []).forEach(function (l) { if (l.synced === false && l.key === p.key) l.synced = true; });
            }
          } else {
            p.record.synced = true;
            if (j && j.row) p.record._row = j.row; /* 방금 만든 시트 행 번호 — 이어서 수정해도 같은 행을 고친다 */
            /* 정비·판매는 시트 맨 아래에 붙는다 → 새 행 번호(_row)까지 맞추도록 전체를 다시 받는다 */
            if (p.type === "repair" || p.type === "sale") added++;
          }
        } else {
          failed++;
        }
        saveData();
        if (p.stock && el("stockLogList")) refreshStockLogList();
        return step();
      }).catch(function () { failed++; return step(); });
    }
    return step().then(function (res) {
      pushActive--;
      res.tireChanged = tireChanged;
      res.tireSkipped = tireSkipped;
      res.shoeChanged = shoeChanged;
      res.shoeSkipped = shoeSkipped;
      if (tireSkipped && !TIRE_SYNC.told) {
        TIRE_SYNC.told = true;
        toast("타이어는 이 기기에 저장했습니다 · 시트 클린쳐타이어·폴드타이어 탭은 새 Apps Script 배포 후 반영됩니다", true);
      }
      if (shoeSkipped && !SHOE_SYNC.told) {
        SHOE_SYNC.told = true;
        toast("슈즈는 이 기기에 저장했습니다 · 시트 슈즈 탭은 새 Apps Script 배포 후 반영됩니다", true);
      }
      if (needPull) {
        /* 행 번호가 밀렸거나 시트 값이 달라졌을 수 있다 → 전체를 다시 받아 맞춘다 */
        return pullSheet(conn, true).then(function () {
          dropSynced();
          if (autoRenderSafe()) render();
          updateSync();
          return res;
        }).catch(function () { return res; });
      }
      return res;
    });
  }

  /* 저장 직후 자동 전송 — 시트 연결(주소+토큰)이 있을 때만. 실패하면 synced:false 로 남아 다음 기회에 다시 간다 */
  var pushChain = Promise.resolve();
  var pushActive = 0; /* 올리는 중인지 — 그 사이 재고 탭을 다시 받아 기준이 엇갈리지 않게 */
  function autoPushPending(baseMsg) {
    var conn = sheetConn();
    if (!conn.url || !conn.token) { updateSync(); toast(baseMsg); return; }
    if (navigator.onLine === false) {
      updateSync();
      toast(baseMsg + " · 오프라인 대기", true);
      return;
    }
    pushChain = pushChain.then(function () {
      if (!pendingCount()) { updateSync(); toast(baseMsg + " · 시트 반영 완료"); return null; }
      updateSync();
      return pushLocal(conn).then(function (res) {
        if (res && res.ok > 0) {
          SET.lastSync = new Date().toTimeString().slice(0, 5);
          saveSettings();
          var st = el("setSyncState");
          if (st) st.textContent = syncText();
        }
        updateSync();
        if (res && res.ok > 0 && !res.failed) toast(baseMsg + " · 시트 반영 완료");
        else if (res && res.ok > 0) toast(baseMsg + " · 시트 반영 완료 (대기 " + res.failed + "건)", true);
        else if (res && res.tireSkipped && !res.failed) toast(baseMsg + " · 이 기기에 저장");
        else toast(baseMsg + " · 오프라인 대기", true);
        if (res && res.tireChanged && UI.tab === "stock" && autoRenderSafe()) render();
        if (res && res.shoeChanged && UI.tab === "stock" && autoRenderSafe()) render();
        if (res && res.added > 0) {
          /* 시트에 새 행이 붙었다 → 전체를 다시 받아 _row·순서를 맞춘다 */
          return pullSheet(conn, true).then(function () {
            dropSynced();
            if (autoRenderSafe()) render();
          }).catch(function () { /* 다음 동기화 때 맞춰진다 */ });
        }
      });
    }).catch(function () {
      updateSync();
      toast(baseMsg + " · 오프라인 대기", true);
    });
  }

  /* -------------------------------------------------------- 14-2. 조용한 자동 반영 */
  /* 앱을 열 때와 다시 화면으로 돌아올 때 시트 최신 내용을 받아 온다.
     받는 동안만 칩에 "동기화 중…" 을 보여 주고, 내용이 바뀌었을 때만 "시트 최신 반영 완료" 토스트를 띄운다. */
  function setSyncBusy(on) {
    if (on) {
      [el("syncChipTxt"), el("railSyncTxt")].forEach(function (t) { if (t) t.textContent = "동기화 중…"; });
    } else {
      updateSync();
    }
  }
  /* 입력 중이거나 상세 창이 열려 있으면 화면을 다시 그리지 않는다 (쓰던 값이 날아가지 않게) */
  function autoRenderSafe() {
    var a = document.activeElement;
    if (a) {
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return false;
      if (a.isContentEditable) return false;
    }
    var sh = el("sheet");
    return !(sh && !sh.hidden);
  }
  /* 지금 화면이 보여 주는 데이터의 지문 — 받아 온 뒤와 비교해 "바뀌었을 때만" 다시 그린다 */
  function dataSig() {
    return hashStr(JSON.stringify([BASE.repair, BASE.sales, BASE.inventory, BASE.tasks, BASE.consent, consentFull, S.stock, S.tires, S.foldTires, S.shoes]));
  }
  /* 전체(action=all)는 이 간격으로만 — 그 사이에는 boot/recent 로 빠르게 맞춘다 */
  var FULL_SYNC_GAP = 180000;
  var bgBusy = false;

  function autoSyncFromSheet(force) {
    var conn = sheetConn();
    if (!conn.url || !conn.token) return;
    if (autoSyncBusy) return;
    if (navigator.onLine === false) return;
    var now = Date.now();
    if (!force && autoSyncAt && now - autoSyncAt < AUTO_SYNC_GAP) return;
    autoSyncAt = now;
    autoSyncBusy = true;
    setSyncBusy(true);

    var before = dataSig();
    var pushed = 0, addedTop = 0;
    var canFast = hasRowIndex(); /* 캐시로 받아 둔 시트 행이 있으면 boot/recent 로 합칠 수 있다 */
    /* 앱을 열 때(force)는 boot 를 먼저 받아 1~2초 안에 화면을 맞추고, 밀린 대기 기록은 그 뒤에 올린다 */
    var deferPush = !!force && canFast && pendingCount() > 0;
    var job = (!deferPush && pendingCount() > 0)
      ? Promise.resolve().then(function () { return pushChain; }) /* 저장 직후 전송이 진행 중이면 끝난 뒤에 */
          .then(function () { return pushLocal(conn); })
          .then(function (res) { pushed = (res && res.ok) || 0; addedTop = (res && res.added) || 0; })
      : null;
    Promise.resolve(job)
      .then(function () {
        /* 첫 연결·캐시 없음, 또는 시트에 새 행이 붙었을 때 — 전체 */
        if (!canFast || addedTop > 0) return pullSheet(conn, true);
        return force ? pullBoot(conn) : pullRecent(conn); /* 평소: boot(시작) / recent(복귀) 로 1~2초 */
      })
      .then(function () {
        var dropped = dropSynced();
        markConsentBootDone(); /* v61: 첫 로드가 끝나면 기존 동의서를 알림 baseline 으로 잡는다 */
        SET.lastSync = new Date().toTimeString().slice(0, 5); /* 조용한 반영도 '최근 동기화' 시각을 갱신 */
        saveSettings();
        autoSyncBusy = false;
        setSyncBusy(false);
        var changed = dataSig() !== before;
        var st = el("setSyncState");
        if (st) st.textContent = syncText();
        updateSync();
        if (!changed && !pushed && !dropped) { paintConsentWidgets(); return; }
        var safe = autoRenderSafe();
        if (safe) render();
        if (!safe) paintConsentWidgets();
        if (!safe) return; /* 입력 중이면 화면은 그대로 두고, 다음 화면 이동 때 최신 데이터로 그린다 */
        toast(pushed > 0
          ? "시트 최신 반영 완료 · " + pushed + "건 전송"
          : (changed ? "시트 최신 반영 완료" : "시트 최신 반영 완료 · 이 기기 기록 " + dropped + "건 정리"));
      })
      .then(function () {
        /* 1.5단계: 시작 시 밀린 대기 기록은 boot 뒤에 조용히 올린다 (화면·칩은 이미 맞춘 상태) */
        if (!deferPush) {
          /* v95: 받아 온 뒤 새로 생긴 대기(예: 시트 타이어재고가 비어 있어 기본 규격 10개를 올릴 대상으로 표시)도 이어서 올린다 */
          if (job || pendingCount() <= 0) return;
          return pushLocal(conn).then(function (res) {
            if (res && res.ok > 0) {
              SET.lastSync = new Date().toTimeString().slice(0, 5);
              saveSettings();
            }
            if (res && res.added > 0) {
              return pullSheet(conn, true).then(function () { dropSynced(); if (autoRenderSafe()) render(); updateSync(); })
                .catch(function () { updateSync(); });
            }
            if (res && res.tireChanged && autoRenderSafe()) render();
            updateSync();
          }).catch(function () { updateSync(); });
        }
        pushChain = pushChain.then(function () { return pushLocal(conn); }).then(function (res) {
          if (res && res.ok > 0) {
            SET.lastSync = new Date().toTimeString().slice(0, 5);
            saveSettings();
          }
          if (res && res.added > 0) {
            /* 시트에 새 행이 붙었다 → 전체를 다시 받아 맞춘다 */
            return pullSheet(conn, true).then(function () { dropSynced(); if (autoRenderSafe()) render(); updateSync(); })
              .catch(function () { updateSync(); });
          }
          updateSync();
        }).catch(function () { updateSync(); });
        return pushChain;
      })
      .then(function () {
        /* 2단계: 뒤에서만 — 재고·오래된 행 전체를 조용히 다시 받는다 (표시·동기화 칩은 이미 끝남) */
        if (bgBusy || autoSyncBusy) return;
        if (Date.now() - fullSyncAt < FULL_SYNC_GAP) return;
        bgBusy = true;
        var beforeBg = dataSig();
        /* 뒤에서 도는 전체 동기화는 fresh=1 로 시트를 직접 읽어 최신 재고·오래된 행을 보장 */
        return pullSheet(conn, true).then(function () {
          dropSynced();
          if (dataSig() !== beforeBg) {
            var st2 = el("setSyncState");
            if (st2) st2.textContent = syncText();
            if (autoRenderSafe()) render();
            updateSync();
          }
        }).catch(function () { /* 배경 실패는 조용히 넘어간다 (다음 기회에) */ })
          .then(function () { bgBusy = false; });
      })
      .catch(function (err) {
        autoSyncBusy = false;
        setSyncBusy(false);
        if (Date.now() - autoSyncErrAt < AUTO_SYNC_ERR_GAP) return; /* 실패 토스트는 2분에 한 번만 */
        autoSyncErrAt = Date.now();
        toast("시트 동기화 실패 · " + (err && err.message ? err.message : "설정을 확인하세요"), true);
      });
  }

  /* ---------------------------------------------------------- 15. 내보내기 */
  function exportJson() {
    var payload = { exported: new Date().toISOString(), settings: { staff: SET.staff }, records: S };
    var blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "ymbike-ops-" + K.today() + ".json";
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    toast("JSON 파일로 내보냈습니다");
  }

  /* ---------------------------------------------------------- 16. 이벤트 */
  var VIEWS = {
    home: viewHome,
    repair: viewRepair,
    "repair-list": viewRepairList,
    sale: viewSale,
    "sale-list": viewSaleList,
    stock: viewStock,
    suppliers: viewSuppliers,
    orders: viewOrders,
    hub: viewHub,
    task: viewTask,
    consent: viewConsent,
    revenue: viewRevenue,
    customers: viewCustomers,
    attendance: viewAttendance
  };
  var BINDS = {
    repair: bindRepairForm,
    "repair-list": bindRepairList,
    sale: bindSaleForm,
    "sale-list": bindSaleList,
    stock: bindStock,
    suppliers: bindSuppliers,
    orders: bindOrders,
    task: bindTask,
    consent: bindConsent,
    revenue: bindRevenue,
    customers: bindCustomers,
    attendance: bindAttendance
  };

  function render() {
    var tab = UI.tab;
    var key = navKey(tab);
    setPageTitle(pageTitleFor(tab));
    el("view").innerHTML = (VIEWS[tab] || viewHome)();
    $$("[data-nav]").forEach(function (a) {
      a.classList.toggle("active", a.getAttribute("data-nav") === key);
    });
    /* v62: 모바일 하단 탭이 가로로 넘칠 때 현재 탭이 보이도록 가운데로 */
    var tb = document.querySelector(".tabbar");
    if (tb && tb.scrollWidth > tb.clientWidth && tb.querySelector) {
      var actTab = tb.querySelector(".tab.active");
      if (actTab && actTab.scrollIntoView) { try { actTab.scrollIntoView({ inline: "center", block: "nearest" }); } catch (e) { } }
    }
    if (BINDS[tab]) BINDS[tab]();
    bindEntrySplit(); /* v74: 폼·이력 2단 좌우 드래그 핸들(정비·판매 화면에만 있음) */
    bindSaleInlineSplit(); /* v79: 판매 등록 폼 ↔ 판매 내역 세로 높이 조절 핸들(판매 화면에만 있음) */
    applyPaneSplits(); /* v125: 발주 기록 · 재고조정(·수입사) 2단 좌우 드래그 폭 복원 */
    updateSync();
    paintRailConsent();
    paintConsentAlertUi(); /* v64: 동의서 화면 알림 바·소리 크기 표시를 현재 값으로 맞춘다 */
  }

  function go(tab) {
    if (TABS.indexOf(tab) < 0) tab = "home";
    if (tab !== "home") UI.homeEdit = false;
    if (tab !== "suppliers") UI.sup.edit = null; /* 거래처 수정 폼을 열어 둔 채 다른 탭으로 가면 닫는다 */
    /* v54: 정비 접수로 들어오면 '접수 폼 펼침 + 하단 정비 내역 접힘' 기본 화면으로 */
    if (tab === "repair" && UI.tab !== "repair") { UI.repair.sheet = false; UI.repair.form = true; }
    /* v78: 판매 등록으로 들어오면 아래 '판매 내역' 패널 검색을 초기화.
       v92: 정비 접수와 같이 '판매 등록 폼 펼침 + 판매 내역 접힘' 기본 화면으로 */
    if (tab === "sale" && UI.tab !== "sale") { UI.saleInline.q = ""; UI.saleInline.page = 1; UI.sale.sheet = false; UI.sale.form = true; }
    UI.tab = tab;
    if (location.hash !== "#/" + tab) history.replaceState(null, "", "#/" + tab);
    render();
    window.scrollTo(0, 0);
  }

  /* v61: 앱 안 아무 클릭·키 입력에서나 오디오 잠금을 풀어 둔다 (브라우저 자동재생 정책) */
  document.addEventListener("click", function () { unlockAlertAudio(); }, true);
  document.addEventListener("keydown", function () { unlockAlertAudio(); }, true);

  document.addEventListener("click", function (e) {
    var nav = e.target.closest("[data-nav]");
    if (nav) {
      e.preventDefault();
      var dest = nav.getAttribute("data-nav");
      var dstTab = nav.getAttribute("data-stock-tab");
      if (dest === "stock" && (dstTab === "tire" || dstTab === "fold")) UI.stock.tab = dstTab; /* v97: 홈 재고 부족 → 클린쳐타이어 탭 · v110: 폴드타이어 탭 */
      if (EDIT && dest !== EDIT.kind) EDIT = null; /* 수정 화면을 벗어나면 수정 모드 해제 */
      if (dest !== "home") UI.homeEdit = false; /* 홈을 벗어나면 홈 편집도 닫는다 */
      if (dest === "sale" && nav.getAttribute("data-model")) PREFILL.model = nav.getAttribute("data-model");
      if (!el("sheet").hidden) closeSheet();
      go(dest);
      return;
    }
    if (e.target.closest("[data-close]")) {
      closeSheet();
      return;
    }
    /* v105: 화면 크기 팝오버 바깥을 누르면 닫는다 */
    if (el("uiScalePop") && !el("uiScalePop").hidden && !(e.target.closest && e.target.closest("#uiScaleWrap"))) closeUiScalePop();
    /* v76: 행 안의 결제수단 변경 <select> 는 행 클릭(상세 열기)과 겹치지 않게 막는다 */
    if (e.target.closest && e.target.closest(".pay-edit-sel")) {
      if (e.stopPropagation) e.stopPropagation();
      return;
    }
    /* v115: 재고 행(타이어·슈즈) 안의 수량 스텝퍼(− · 숫자칸 · +)와 인라인 입력칸을 누르면
       행 상세 모달을 열지 않는다 — stopPropagation 으로 행 클릭을 막고 수량만 즉시 조절한다 */
    if (e.target.closest && (e.target.closest(".tire-row") || e.target.closest(".shoe-row"))) {
      var inRow = e.target.closest(".tire-row") || e.target.closest(".shoe-row");
      var tagName = String(e.target.tagName || "").toUpperCase();
      if (e.target.closest(".tire-stepper") || tagName === "INPUT" || tagName === "SELECT" || tagName === "TEXTAREA") {
        if (e.stopPropagation) e.stopPropagation();
        var stBtn = e.target.closest("[data-act]");
        if (stBtn && stBtn !== inRow) {
          var stAct = stBtn.getAttribute("data-act");
          if (stAct === "tireStep") { tireStep(stBtn.getAttribute("data-key"), +stBtn.getAttribute("data-d")); return; }
          if (stAct === "shoeStep") { shoeStep(stBtn.getAttribute("data-key"), +stBtn.getAttribute("data-d")); return; }
        }
        return;
      }
    }
    var btn = e.target.closest("[data-act]");
    if (!btn) return;
    var act = btn.getAttribute("data-act");
    var key = btn.getAttribute("data-key");

    /* v120: 검색창 × 지우기 — 입력칸과 검색 상태(UI.*.q)를 함께 비워 전체 목록으로 되돌린다 */
    if (act === "clearSearch") {
      var cid = btn.getAttribute("data-target") || "";
      var cinp = el(cid);
      if (cinp) cinp.value = "";
      if (cid === "repairQ") { UI.repair.q = ""; UI.repair.page = 1; refreshRepairList(); }
      else if (cid === "saleQ") { UI.sale.q = ""; UI.sale.page = 1; refreshSaleList(); }
      else if (cid === "stockQ") { UI.stock.q = ""; UI.stock.page = 1; refreshStockList(); }
      else if (cid === "consentQ") { UI.consent.q = ""; UI.consent.page = 1; refreshConsentList(); }
      else if (cid === "ordQ") { UI.orders.q = ""; UI.orders.page = 1; refreshOrdersList(); }
      paintSearchClear(cid + "Clear", "");
      if (cinp && cinp.focus) { try { cinp.focus(); } catch (err) { } }
      return;
    }

    if (act === "chart") { UI.chart = btn.getAttribute("data-v"); render(); return; }
    /* v123: 발주 기록 — 기입 폼 · 필터 · 상세 모달(입고 토글 · 수정 · 삭제) · CSV 백업 */
    if (act === "ordOpen") { openOrdersDetail(key); return; }
    if (act === "ordFormType") { UI.orders.form.type = btn.getAttribute("data-v") || ""; render(); return; }
    if (act === "ordFormStatus") { UI.orders.form.status = (UI.orders.form.status === K.ORDER_DONE) ? "발주완료" : K.ORDER_DONE; render(); return; }
    if (act === "ordFormQty") {
      var ocq = K.orderQty(el("ordQty") ? el("ordQty").value : UI.orders.form.qty) || K.orderQty(UI.orders.form.qty) || 1;
      UI.orders.form.qty = Math.max(1, ocq + (Number(btn.getAttribute("data-d")) || 0));
      render();
      return;
    }
    if (act === "ordFilterType") {
      var ofv = btn.getAttribute("data-v") || "";
      UI.orders.type = (!ofv || UI.orders.type === ofv) ? "" : ofv;
      UI.orders.page = 1;
      render();
      return;
    }
    if (act === "ordNotArrived") { UI.orders.notArrived = !UI.orders.notArrived; UI.orders.page = 1; render(); return; }
    if (act === "ordMore") { UI.orders.page = (UI.orders.page || 1) + 1; refreshOrdersList(); return; }
    if (act === "ordCsv") { ordCsvExport(); return; }
    if (act === "ordCancelEdit") { ordCancelEdit(); return; }
    if (act === "ordToggleStatus") { ordToggleStatus(key); return; }
    if (act === "ordDel") { ordAskDelete(key); return; }
    if (act === "ordEdit") { ordBeginEdit(key); return; }
    /* 홈 편집 — 이 기기에만 저장(시트 호출 없음) */
    if (act === "homeEdit") { UI.homeEdit = true; render(); window.scrollTo(0, 0); return; }
    if (act === "homeDone") { UI.homeEdit = false; render(); return; }
    if (act === "homeReset") {
      confirmAction({
        title: "홈 화면 되돌리기",
        summary: "켜고 끈 섹션 · 빠른 실행 순서 · 열 배치 · 접힘 설정",
        message: "홈 편집 내용을 기본 배치로 되돌립니다.",
        note: "이 기기에만 저장된 홈 설정이며 구글 시트는 바뀌지 않습니다.",
        okText: "되돌리기"
      }).then(function (ok) {
        if (!ok) return;
        delete SET.home;
        saveSettings();
        render();
        toast("기본 홈으로 되돌렸습니다");
      });
      return;
    }
    if (act === "homeSecToggle") {
      var hc = homeCfg(), hsid = btn.getAttribute("data-id"), hi = -1;
      for (var hx = 0; hx < hc.sections.length; hx++) if (hc.sections[hx].id === hsid) { hi = hx; break; }
      if (hi < 0) return;
      hc.sections[hi].on = !hc.sections[hi].on;
      saveHomeCfg(hc); render();
      return;
    }
    if (act === "homeScToggle") {
      var hq = homeCfg(), qid = btn.getAttribute("data-id"), qi = -1;
      for (var hy = 0; hy < hq.quick.length; hy++) if (hq.quick[hy].id === qid) { qi = hy; break; }
      if (qi < 0) return;
      hq.quick[qi].on = !hq.quick[qi].on;
      saveHomeCfg(hq); render();
      return;
    }
    if (act === "homeCols") {
      var hcv = +btn.getAttribute("data-v");
      if (hcv === 2 || hcv === 3 || hcv === 4) { var hc2 = homeCfg(); hc2.cols = hcv; saveHomeCfg(hc2); render(); }
      return;
    }
    if (act === "homeCollapse") {
      var hc4 = homeCfg(); hc4.collapsed = !hc4.collapsed; hc4.collapsedManual = true; /* v68: 직접 펼치고 접은 상태는 이 기기에 기억 */
      saveHomeCfg(hc4); render();
      return;
    }
    if (act === "hbTireOpen") { UI.stock.tab = "tire"; go("stock"); return; } /* v97: 홈 재고 부족 항목 → 타이어 탭 */
    /* 매출현황 */
    if (act === "statRange") {
      UI.stats.preset = btn.getAttribute("data-v");
      UI.stats.day = "";
      if (UI.stats.preset !== "custom") { UI.stats.start = ""; UI.stats.end = ""; }
      render();
      return;
    }
    if (act === "statView") { UI.stats.view = btn.getAttribute("data-v"); render(); return; }
    if (act === "statMonth") {
      UI.stats.month = K.monthAdd(UI.stats.month, +btn.getAttribute("data-d"));
      UI.stats.day = "";
      render();
      return;
    }
    if (act === "statDay") { UI.stats.day = btn.getAttribute("data-date"); render(); return; }
    if (act === "statDayClose") { UI.stats.day = ""; render(); return; }
    if (act === "statPayFilter") { UI.stats.payFilter = btn.getAttribute("data-v") || "all"; render(); return; }
    if (act === "payFilter") {
      var pv = btn.getAttribute("data-v") || "all";
      UI.stats.payFilter = (UI.stats.payFilter === pv) ? "all" : pv;
      UI.stats.view = "detail";
      UI.stats.day = "";
      render();
      return;
    }
    if (act === "payAdjOpen") { openPayAdjSheet(); return; }
    if (act === "payAdjSave") { savePayAdj(); return; }
    if (act === "payAdjReset") { resetPayAdj(); return; }
    /* 통합조회 */
    if (act === "openCust") { openCustomerDetail(key); return; }
    if (act === "custFilter") { UI.cust.filter = btn.getAttribute("data-v") || "all"; render(); return; }
    if (act === "custSort") { UI.cust.sort = btn.getAttribute("data-v") || "recent"; render(); return; }
    if (act === "custRefresh") { refreshCustomersFromSheet(btn); return; }
    if (act === "custNewRepair") { prefillCustomer("repair", key); return; }
    if (act === "custNewSale") { prefillCustomer("sale", key); return; }
    if (act === "openCustPicker") { openCustPicker(btn.getAttribute("data-kind") || "repair"); return; }
    if (act === "pickCust") { applyCustomerToForm(btn.getAttribute("data-kind") || "repair", key); return; }
    /* 이전 방문 이력 패널 */
    if (act === "visitToggle") {
      VISIT.open = !VISIT.open;
      refreshVisitPanel(btn.closest("#visitPanel") ? btn.closest("#visitPanel").getAttribute("data-kind") : (UI.tab === "sale" ? "sale" : "repair"), true);
      return;
    }
    if (act === "visitBike") {
      fillBikeFromVisit(btn.getAttribute("data-kind") || (UI.tab === "sale" ? "sale" : "repair"),
        btn.getAttribute("data-brand") || "", btn.getAttribute("data-model") || "", btn.getAttribute("data-size") || "",
        btn.getAttribute("data-phone") || "", btn.getAttribute("data-name") || "");
      return;
    }
    if (act === "visitAll") {
      e.preventDefault();
      UI.cust.q = btn.getAttribute("data-q") || "";
      UI.cust.filter = "all";
      UI.cust.sort = "recent";
      if (!el("sheet").hidden) closeSheet();
      go("customers");
      return;
    }
    /* 출퇴근 */
    if (act === "attPunch") { attPunch(btn.getAttribute("data-v")); return; }
    if (act === "attStaff") { ATT.me = btn.getAttribute("data-v"); render(); return; }
    if (act === "attMonth") { ATT.month = K.monthAdd(ATT.month, +btn.getAttribute("data-d")); render(); return; }
    if (act === "attDay") { openAttendanceDay(btn.getAttribute("data-date")); return; }
    if (act === "attRefresh") {
      render();
      toast("출퇴근 기록은 이 기기에만 저장됩니다");
      return;
    }
    if (act === "attAdd") {
      var adate = btn.getAttribute("data-date");
      var lab = (el("attLabel") || {}).value || "출근";
      var tv = (el("attTime") || {}).value || "";
      if (!tv) { toast("시각을 먼저 고르세요", true); return; }
      var astaff = attTodayStaff();
      var arow = attRowOf(adate, astaff);
      var aev = K.attEvents(arow).map(function (e) { return [e.label, e.time]; });
      aev.push([lab, tv + ":00"]);
      closeSheet();
      attSetEvents(adate, astaff, aev, lab + " " + tv + " 추가 · " + astaff);
      return;
    }
    if (act === "attDel") {
      var ddate = btn.getAttribute("data-date");
      var idx = +btn.getAttribute("data-i");
      var dstaff = attTodayStaff();
      var drow = attRowOf(ddate, dstaff);
      var dlist = K.attEvents(drow);
      var dtarget = dlist[idx];
      if (!dtarget) { toast("삭제할 출퇴근 기록이 없습니다", true); return; }
      confirmAction({
        title: "출퇴근 기록 삭제",
        summary: K.dateText(ddate) + " · " + dstaff + " · " + dtarget.label + " " + dtarget.time.slice(0, 5),
        message: "이 출퇴근 기록을 삭제합니다.",
        note: "출퇴근 기록은 이 기기에만 저장되며 구글 시트는 바뀌지 않습니다.",
        okText: "삭제"
      }).then(function (ok) {
        if (!ok) return;
        var drow2 = attRowOf(ddate, dstaff);
        var dev = K.attEvents(drow2).map(function (e) { return [e.label, e.time]; });
        var removed = dev.splice(idx, 1)[0];
        if (!removed) { toast("삭제할 출퇴근 기록이 없습니다", true); return; }
        closeSheet();
        attSetEvents(ddate, dstaff, dev, removed[0] + " " + removed[1].slice(0, 5) + " 삭제 · " + dstaff);
      });
      return;
    }
    /* v54: 정비 접수 — 하단 정비 내역 펼치기 · 자동 접기 ON/OFF (v83: 수동 버튼은 제거) */
    if (act === "repairSheet") {
      var rpOpen = !UI.repair.sheet;
      UI.repair.sheet = rpOpen;
      if (repairAutoFold()) UI.repair.form = !rpOpen; /* 자동 접기 ON: 펼때 폼을 접고, 다시 접으면 폼을 편다 */
      if (rpOpen) { UI.repair.panelPage = 1; refreshRepairPanel(); }
      applyRepairFold(true);
      if (rpOpen) setTimeout(function () { scrollBoxIntoView(repairFormFolded() ? el("rpFormCard") : el("rpSheet"), 54); }, RP_FOLD_MS + 40);
      else setTimeout(function () { scrollBoxIntoView(el("rpFormCard"), 54); }, 40);
      return;
    }
    if (act === "repairAuto") {
      var rpAuto = !repairAutoFold();
      SET.repairAutoFold = rpAuto;
      saveSettings();
      var ab = el("rpAutoBtn");
      if (ab) {
        ab.classList.toggle("on", rpAuto);
        ab.setAttribute("aria-pressed", rpAuto ? "true" : "false");
        var abt = $("b", ab);
        if (abt) abt.textContent = rpAuto ? "ON" : "OFF";
      }
      if (rpAuto && UI.repair.sheet) { UI.repair.form = false; applyRepairFold(true); }
      else if (!rpAuto) { UI.repair.form = true; applyRepairFold(true); } /* OFF 로 바꾸면 폼을 다시 펴 둔다 */
      toast(rpAuto ? "자동 접기 ON · 정비 내역을 펼치면 접수 폼이 접힙니다" : "자동 접기 OFF · 접수 폼과 정비 내역을 함께 봅니다");
      return;
    }
    if (act === "rpMore") {
      UI.repair.panelPage = (UI.repair.panelPage || 1) + 1;
      refreshRepairPanel();
      return;
    }
    if (act === "listRange") {
      var lscope = btn.getAttribute("data-scope");
      var lval = btn.getAttribute("data-v");
      UI[lscope].range = lval;
      UI[lscope].page = 1;
      if (lscope === "repair") UI.repair.panelPage = 1;
      /* 화면 전체를 다시 그리지 않고 칩 표시만 바꾼다 — 접수 폼에 적던 내용이 지워지지 않게 (v54) */
      $$('[data-act="listRange"][data-scope="' + lscope + '"]').forEach(function (b) {
        var lon = b.getAttribute("data-v") === lval;
        b.classList.toggle("on", lon);
        /* v126: aria-pressed 를 가진 칩(미수금)은 클릭 즉시 눌림 상태도 맞춘다 */
        if (b.hasAttribute && b.hasAttribute("aria-pressed")) b.setAttribute("aria-pressed", lon ? "true" : "false");
      });
      if (lscope === "repair") { refreshRepairList(); refreshRepairPanel(); }
      if (lscope === "sale") refreshSaleList();
      return;
    }
    if (act === "openRepair") { openRepairDetail(key); return; }
    if (act === "openSale") { openSaleDetail(key); return; }
    if (act === "openStock") {
      if (window.innerWidth >= 1024 && UI.tab === "stock") { selectStock(key); return; }
      openStockDetail(key); return;
    }
    if (act === "openTask") { openTaskDetail(key); return; }
    if (act === "openConsent") { openConsentDetail(key); return; }
    if (act === "openConsentPicker") { openConsentPicker(btn.getAttribute("data-kind") || "repair"); return; }
    if (act === "consentRefresh") { refreshConsentFromSheet(btn); return; }
    if (act === "consentAlertToggle") { toggleConsentAlert(); return; }
    if (act === "consentAlertTest") { testConsentAlert(); return; }
    if (act === "pickConsent") {
      var pk = btn.getAttribute("data-kind") || "repair";
      var kr = btn.getAttribute("data-key");
      var rc = (BASE.consent || []).filter(function (x) { return x.__key === kr; })[0];
      if (!rc) return;
      if (!el("sheet").hidden) closeSheet();
      if (pk === "auto") {
        /* 왼쪽 사이드바 동의서 위젯: 정비/판매 화면이면 그 폼에, 다른 화면이면 정비접수로 이동해 채운다 */
        if (UI.tab === "repair" || UI.tab === "sale") applyConsentToForm(UI.tab, rc);
        else setPrefillFromConsent("repair", rc);
        return;
      }
      applyConsentToForm(pk, rc);
      return;
    }
    if (act === "consentToRepair" || act === "consentToSale") {
      var ck = btn.getAttribute("data-key");
      var cr = (BASE.consent || []).filter(function (x) { return x.__key === ck; })[0];
      if (!cr) return;
      setPrefillFromConsent(act === "consentToSale" ? "sale" : "repair", cr);
      return;
    }
    if (act === "openSettings") { openSettings(); return; }
    /* v62: 사이드바 순서 편집 — 이 기기에만 저장하고 레일·하단 탭에 바로 반영 */
    if (act === "openNavOrder") { openNavOrder(); return; }
    /* v125: 사이드바 순서는 ⋮⋮ 손잡이 드래그 앤 드롭이 처리한다 (화살표 버튼 없음) */
    if (act === "navOrderReset") {
      confirmAction({
        title: "사이드바 순서 되돌리기",
        summary: "현재 " + NAV_ORDER.length + "개 메뉴 순서",
        message: "사이드바와 모바일 하단 메뉴 순서를 기본 순서로 되돌립니다.",
        note: "이 기기에만 저장된 메뉴 순서이며 구글 시트는 바뀌지 않습니다.",
        okText: "되돌리기"
      }).then(function (ok) {
        if (!ok) return;
        try { localStorage.removeItem(NAVORDER_KEY); } catch (e) { }
        NAV_ORDER = loadNavOrder();
        applyNavOrder();
        if (btn.closest && btn.closest("#sheet")) openNavOrder();
        toast("사이드바를 기본 순서로 되돌렸습니다");
      });
      return;
    }
    if (act === "navOrderDone") { closeSheet(); toast("사이드바 순서를 저장했습니다"); return; }
    if (act === "setStatus") {
      var stv = btn.getAttribute("data-v");
      var skind = btn.getAttribute("data-kind") || (UI.tab === "sale" ? "sale" : "repair");
      closeSheet();
      applyStatus(skind, key, stv);
      if (UI.tab === "repair") { refreshRepairList(); refreshRepairPanel(); }
      else if (UI.tab === "sale") { refreshSaleList(); refreshPendingPanel(); refreshSaleInline(); }
      else render();
      return;
    }
    if (act === "editRecord") { startEdit(btn.getAttribute("data-kind"), key); return; }
    if (act === "cancelEdit") { cancelEdit(); return; }
    if (act === "delRecord") {
      /* v44: 로컬·시트 기록 모두 실제 삭제 — 시트 기록은 서버 확인 뒤 시트 행까지 지운다 */
      deleteRecord(btn.getAttribute("data-kind"), key);
      return;
    }
    if (act === "delConsent") {
      /* v65: 정비동의서 시트 행 실제 삭제 — 서버가 고객명·전화번호를 대조한 뒤 지운다 */
      deleteConsent(key);
      return;
    }
    if (act === "taskToggle") {
      toggleTask(key);
      if (btn.closest(".sheet")) { closeSheet(); render(); }
      else if (UI.tab === "task") refreshTaskList();
      else render();
      return;
    }
    if (act === "stk") {
      applyStock(key, btn.getAttribute("data-loc"), +btn.getAttribute("data-d"));
      return;
    }
    /* v95: 재고조정 상단 자전거 | 클린쳐타이어 탭 + 타이어 재고 동작 · v110: 폴드타이어 탭 추가 */
    if (act === "stockTab") {
      var stV = btn.getAttribute("data-v");
      UI.stock.tab = (stV === "tire" || stV === "fold" || stV === "shoes") ? stV : "bike";
      render();
      return;
    }
    if (act === "tireChip") {
      /* v97: 타이어 추가·수정 모달의 브랜드 빠른 칩 — 한 개만 채우고, 같은 걸 다시 누르면 비운다 */
      var tcInp = el(btn.getAttribute("data-target"));
      var tcVal = btn.getAttribute("data-val") || "";
      if (!tcInp) return;
      tcInp.value = String(tcInp.value || "").trim() === tcVal ? "" : tcVal;
      try { if (tcInp.focus) tcInp.focus(); } catch (eChip) { }
      return;
    }
    if (act === "tireOpen") { openTireDetail(key); return; } /* v115: 행 클릭 → 상세 모달 */
    if (act === "tireStep") { tireStep(key, +btn.getAttribute("data-d")); return; }
    if (act === "tireMinEdit") {
      if (!key) return;
      tireUi().minEdit = key;
      if (UI.tab === "stock") render();
      var tmInp = el("tireMinInp_" + key);
      if (tmInp) { try { tmInp.focus(); if (tmInp.select) tmInp.select(); } catch (eMin) { } }
      return;
    }
    if (act === "tireMinSave") {
      var tmKey = key || tireUi().minEdit || "";
      var tmEl = el("tireMinInp_" + tmKey);
      tireSetMin(tmKey, tmEl ? tmEl.value : "");
      return;
    }
    if (act === "tireMinCancel") { tireUi().minEdit = ""; if (UI.tab === "stock") render(); return; }
    if (act === "tireShortOnly") { var tuS = tireUi(); tuS.shortOnly = !tuS.shortOnly; render(); return; }
    /* v99: 인치수 빠른 필터 칩 — 같은 칩을 다시 누르면 해제 */
    if (act === "tireGroupChip") {
      var tgv = btn.getAttribute("data-group") || "";
      var tuG = tireUi();
      tuG.group = (tgv && tuG.group === tgv) ? "" : tgv;
      render();
      return;
    }
    /* v99: 인치수 묶음 헤더 접기/펼치기 */
    if (act === "tireGroupToggle") {
      var tgg = btn.getAttribute("data-group") || "";
      if (!tgg) return;
      var tuT = tireUi();
      if (!tuT.collapsed) tuT.collapsed = {};
      if (tuT.collapsed[tgg]) delete tuT.collapsed[tgg];
      else tuT.collapsed[tgg] = true;
      render();
      return;
    }
    /* v99: 전체 접기 / 펼치기 */
    if (act === "tireCollapseAll") {
      var tgs = tireShownGroups();
      var tuC = tireUi();
      if (!tuC.collapsed) tuC.collapsed = {};
      var allCol = tireAllCollapsed(tgs);
      tgs.forEach(function (g) { if (allCol) delete tuC.collapsed[g.group]; else tuC.collapsed[g.group] = true; });
      render();
      return;
    }
    if (act === "tireBulkOpen") { openTireBulk(); return; }
    if (act === "tireBulkTarget") {
      var tuB = tireUi();
      if (!tuB.bulkOpen) return;
      var btInp = el("tbm_min");
      if (btInp) tuB.bulkMin = btInp.value;
      var btV = btn.getAttribute("data-v") === "shown" ? "shown" : "all";
      tuB.bulkTarget = btV;
      ["tbmSegAll", "tbmSegShown"].forEach(function (id) {
        var node = el(id);
        if (!node) return;
        var on = (id === "tbmSegShown") === (btV === "shown");
        if (node.classList) node.classList.toggle("on", on);
        if (node.setAttribute) { node.setAttribute("aria-checked", on ? "true" : "false"); node.setAttribute("aria-pressed", on ? "true" : "false"); }
      });
      return;
    }
    if (act === "tireBulkQuick") {
      var tuQ = tireUi();
      if (!tuQ.bulkOpen) return;
      var bqV = btn.getAttribute("data-v") || "";
      tuQ.bulkMin = bqV;
      var bqInp = el("tbm_min");
      if (bqInp) bqInp.value = bqV;
      if (document.querySelectorAll) {
        var bqChips = document.querySelectorAll(".tbm-chip");
        for (var bqI = 0; bqI < bqChips.length; bqI++) {
          var bqOn = bqChips[bqI].getAttribute("data-v") === bqV;
          if (bqChips[bqI].classList) bqChips[bqI].classList.toggle("on", bqOn);
          if (bqChips[bqI].setAttribute) bqChips[bqI].setAttribute("aria-pressed", bqOn ? "true" : "false");
        }
      }
      if (bqInp) { try { bqInp.focus(); if (bqInp.select) bqInp.select(); } catch (eBulkQ) { } }
      return;
    }
    if (act === "tireAdd") { openTireAdd(); return; }
    if (act === "tireEdit") { openTireEdit(key); return; }
    if (act === "tireDel") { tireAskDelete(key); return; }
    /* v112: 슈즈 재고 — 스텝퍼 · 브랜드 칩 · 그룹 접기 · 추가/수정/삭제 */
    if (act === "shoeChip") {
      var scInp = el(btn.getAttribute("data-target"));
      var scVal = btn.getAttribute("data-val") || "";
      if (!scInp) return;
      scInp.value = String(scInp.value || "").trim() === scVal ? "" : scVal;
      try { if (scInp.focus) scInp.focus(); } catch (eShoeChip) { }
      return;
    }
    if (act === "shoeOpen") { openShoeDetail(key); return; } /* v115: 행 클릭 → 상세 모달 */
    if (act === "shoeStep") { shoeStep(key, +btn.getAttribute("data-d")); return; }
    if (act === "shoeGroupChip") {
      var sgv = btn.getAttribute("data-group") || "";
      UI.shoe.group = (sgv && UI.shoe.group === sgv) ? "" : sgv;
      render();
      return;
    }
    if (act === "shoeGroupToggle") {
      var sgg = btn.getAttribute("data-group") || "";
      if (!sgg) return;
      if (!UI.shoe.collapsed) UI.shoe.collapsed = {};
      if (UI.shoe.collapsed[sgg]) delete UI.shoe.collapsed[sgg];
      else UI.shoe.collapsed[sgg] = true;
      render();
      return;
    }
    if (act === "shoeCollapseAll") {
      var sgs = shoeShown();
      if (!UI.shoe.collapsed) UI.shoe.collapsed = {};
      var sAllCol = shoeAllCollapsed(sgs);
      sgs.forEach(function (g) { if (sAllCol) delete UI.shoe.collapsed[g.group]; else UI.shoe.collapsed[g.group] = true; });
      render();
      return;
    }
    if (act === "shoeAdd") { openShoeAdd(); return; }
    if (act === "shoeEdit") { openShoeEdit(key); return; }
    if (act === "shoeDel") { shoeAskDelete(key); return; }
    if (act === "tireCopyOrder") { tireCopyOrder(); return; }
    if (act === "tireOrderSelect") {
      var tireTa = el("tireOrderText");
      if (tireTa && tireTa.select) { tireTa.select(); toast("전체 선택했습니다 · 길게 눌러 복사하세요"); }
      return;
    }
    if (act === "stockAdd") { openStockAdd(); return; }
    if (act === "stockEdit") { openStockEdit(btn.getAttribute("data-key") || ""); return; }
    if (act === "toggleStockLog") {
      STOCKLOG.open = !STOCKLOG.open;
      render();
      if (STOCKLOG.open) {
        refreshStockLogList();
        ensureStockLog();
      }
      return;
    }
    if (act === "stockLogRefresh") { refreshStockLogFromSheet(btn); return; }
    if (act === "sort") {
      var scope = btn.getAttribute("data-scope");
      UI[scope].sort = btn.getAttribute("data-v");
      UI[scope].page = 1;
      var box = btn.closest(".sorts");
      if (box) $$(".sort-btn", box).forEach(function (b) { b.classList.toggle("on", b === btn); });
      if (scope === "repair") { refreshRepairList(); refreshRepairPanel(); }
      if (scope === "sale") refreshSaleList();
      if (scope === "stock") { syncStockSortUi(); refreshStockList(); }
      if (scope === "consent") refreshConsentList();
      return;
    }
    if (act === "more") {
      var sc = btn.getAttribute("data-scope");
      UI[sc].page += 1;
      if (sc === "repair") refreshRepairList();
      if (sc === "sale") refreshSaleList();
      if (sc === "stock") refreshStockList();
      if (sc === "consent") refreshConsentList();
      return;
    }
    if (act === "addMoney") { addMoney(+btn.getAttribute("data-add"), btn.getAttribute("data-target")); return; }
    /* v84: 판매 등록 — 한 고객 여러 대: 추가 자전거 행 추가·삭제·브랜드 빠른 칩 */
    if (act === "addSaleItem") { saleExtraAdd(); return; }
    if (act === "delSaleItem") { saleExtraAskDelete(btn.getAttribute("data-id")); return; }
    if (act === "extraBrand") { saleExtraSetBrand(btn.getAttribute("data-id"), btn.getAttribute("data-val")); return; }
    /* v87: 정비 접수 — 한 고객 여러 대: 추가 자전거 카드 추가·삭제 */
    if (act === "addRepairItem") { repairExtraAdd(); return; }
    if (act === "delRepairItem") { repairExtraAskDelete(btn.getAttribute("data-id")); return; }
    /* v85: 사이즈·규격 칩 클릭 — 해당 사이즈로 가격·재고 힌트·출고 층을 바로 갱신 */
    if (act === "pickSaleSize") {
      var pScope = btn.getAttribute("data-scope") || "main";
      var pSize = btn.getAttribute("data-size") || "";
      if (pScope === "main") {
        var mSizeEl = el("s_size"); if (mSizeEl) mSizeEl.value = pSize;
        saleApplySizeMain(pSize, {});
      } else {
        var pId = btn.getAttribute("data-id") || "";
        var eSizeEl = el("sx_size_" + pId); if (eSizeEl) eSizeEl.value = pSize;
        saleApplySizeExtra(pId, pSize, {});
      }
      return;
    }
    /* v80: 결제예정총액·결제총액 바로 옆 '선금 반영 →'·'입금 반영 →' — 총액 전액을 선금·입금액 칸에 채운다 */
    if (act === "fillPaid") { fillPaidFromTotal(btn.getAttribute("data-target")); return; }
    /* v78: 판매 내역 패널 더 보기 */
    if (act === "saleInlineMore") { UI.saleInline.page = (UI.saleInline.page || 1) + 1; refreshSaleInline(); return; }
    if (act === "salePct") {
      var saleForm = el("formSale");
      if (!saleForm) return;
      var pct = +btn.getAttribute("data-v");
      /* 같은 % 칩을 다시 누르면 해제 — 그때 계산된 금액은 직접 적은 값으로 남는다 */
      UI.salePct = (salePctOn() && UI.salePct === pct) ? null : pct;
      recalc(saleForm);
      paintSalePct();
      return;
    }
    /* v119: 2번 이상 자전거 카드의 % 칩 — 카드별로 따로 계산 (그 카드 판매가 × % → 할인 금액 · 소계·합계 즉시 반영) */
    if (act === "saleExtraPct") {
      var xForm = el("formSale");
      if (!xForm) return;
      var xIt = saleExtraById(btn.getAttribute("data-id"));
      if (!xIt) return;
      var xPct = +btn.getAttribute("data-v");
      xIt.pct = (xIt.pct !== null && xIt.pct !== undefined && xIt.pct === xPct) ? null : xPct;
      recalc(xForm);
      paintSaleExtraPct(xIt);
      return;
    }
    if (act === "chip") {
      var target = el(btn.getAttribute("data-target"));
      var val = btn.getAttribute("data-val");
      if (!target) return;
      var parts = target.value.split(",").map(function (s) { return s.trim(); }).filter(Boolean);
      var at = parts.indexOf(val);
      if (at >= 0) parts.splice(at, 1);
      else parts.push(val);
      target.value = parts.join(", ");
      btn.classList.toggle("on", at < 0);
      /* v88: 추가 자전거 카드의 브랜드 빠른 칩도 상태에 바로 동기화 */
      if (target.getAttribute && target.getAttribute("data-rx-id")) repairExtraSyncField(target);
      return;
    }
    if (act === "resetRepair") {
      confirmAction({
        title: "정비 접수 입력칸 비우기",
        summary: "접수 폼에 적고 있는 내용 전체",
        message: "입력 중인 내용과 고른 항목을 모두 비웁니다.",
        note: "이미 저장된 기록은 지워지지 않습니다.",
        okText: "비우기"
      }).then(function (ok) { if (ok) clearRepairForm(); });
      return;
    }
    if (act === "resetSale") {
      confirmAction({
        title: "판매 등록 입력칸 비우기",
        summary: "판매 폼에 적고 있는 내용 전체",
        message: "입력 중인 내용을 모두 비웁니다.",
        note: "이미 저장된 기록은 지워지지 않습니다.",
        okText: "비우기"
      }).then(function (ok) { if (ok) clearSaleForm(); });
      return;
    }
    if (act === "taskGroup") { UI.task.group = btn.getAttribute("data-v"); render(); return; }
    if (act === "taskWho") { UI.task.who = btn.getAttribute("data-v"); render(); return; }
    /* v70: 재고조정 층별 버튼 — 해당 위치 재고만 보기. 같은 버튼을 다시 누르면 전체로 복귀 */
    if (act === "stockLocFilter") {
      var locV = btn.getAttribute("data-loc") || "";
      UI.stock.loc = (locV && UI.stock.loc === locV) ? "" : locV;
      UI.stock.page = 1;
      syncStockLocUi();
      refreshStockList();
      return;
    }
    /* v73: 재고조정 인치수 칩 — 해당 인치만 보기. 같은 칩을 다시 누르거나 '전체'를 누르면 해제 */
    if (act === "stockInchFilter") {
      var inchV = btn.getAttribute("data-inch") || "";
      UI.stock.inch = (inchV && UI.stock.inch === inchV) ? "" : inchV;
      UI.stock.page = 1;
      refreshStockList();
      return;
    }
    if (act === "copy") {
      var v = btn.getAttribute("data-v") || "";
      if (navigator.clipboard) navigator.clipboard.writeText(v).then(function () { toast("복사했습니다"); });
      else toast(v);
      return;
    }
    /* v127: 앱 설치 — beforeinstallprompt 가 있으면 기본 설치 창, 없으면 설치 방법 안내 모달 */
    if (act === "installApp") { installAppPrompt(); return; }
    /* 수입사·거래처 (v45 → v48: ★ 주수입사 토글 · 셀프 수정 → v122: 즐겨찾기 두 묶음 · ⇄ 이동) */
    if (act === "supAddToggle") { UI.sup.add = !UI.sup.add; UI.sup.edit = null; render(); return; }
    if (act === "supDel") { removeSupplier(btn.getAttribute("data-id")); return; }
    if (act === "supFav") { toggleSupplierFav(btn.getAttribute("data-id")); return; }
    if (act === "supMove") { moveSupplierFav(btn.getAttribute("data-id")); return; }
    if (act === "supEdit") { startSupplierEdit(btn.getAttribute("data-id")); return; }
    if (act === "supEditCancel") { UI.sup.edit = null; paintSuppliers(); return; }
    if (act === "supReset") {
      var supChanges = (SUP.custom || []).length + (SUP.hidden || []).length + Object.keys(SUP.edits || {}).length;
      confirmAction({
        title: "거래처 목록 되돌리기",
        summary: "이 기기에서 바꾼 거래처 " + supChanges + "곳",
        message: "추가·숨김·수정한 거래처를 모두 지우고 기본 거래처 목록으로 되돌립니다.",
        note: "이 기기에만 저장된 목록이며 구글 시트는 바뀌지 않습니다.",
        okText: "되돌리기"
      }).then(function (ok) {
        if (!ok) return;
        SUP = { custom: [], hidden: [], edits: {} };
        saveSupLocal();
        UI.sup.cat = ""; UI.sup.q = ""; UI.sup.add = false; UI.sup.edit = null;
        render();
        toast("기본 거래처 목록으로 되돌렸습니다");
      });
      return;
    }
    if (act === "savePin") {
      var pin = (el("setPin").value || "").replace(/[^\d]/g, "").slice(0, 4);
      if (pin.length !== 4) { toast("PIN 4자리를 넣어 주세요", true); return; }
      SET.pin = pin;
      SET.lock = true;
      saveSettings();
      closeSheet();
      updateSync();
      toast("PIN 저장 · 잠금 켜짐 (다음에 열 때 물어봅니다)");
      return;
    }
    if (act === "lockOff") {
      SET.lock = false;
      saveSettings();
      openSettings();
      toast("잠금을 껐습니다");
      return;
    }
    if (act === "pinDemo") {
      SET.pin = "0000";
      SET.lock = true;
      saveSettings();
      var inp = el("setPin");
      if (inp) inp.value = "0000";
      toast("PIN을 0000으로 두었습니다");
      return;
    }
    if (act === "saveUrl") {
      var cut = splitSheetUrl(el("setUrl").value || "");
      var applyUrl = function () {
        SET.sheetUrl = cut.url;
        if (cut.token) SET.sheetToken = cut.token;
        if (!cut.url) SET.sheetToken = ""; /* 주소를 비우면 토큰도 같이 비운다 */
        saveSettings();
        updateSync();
        openSettings(); /* 토큰 저장 여부가 화면에 바로 보이게 */
        toast(!cut.url ? "시트 주소를 비웠습니다" : (cut.token ? "시트 주소와 잠금 토큰을 저장했습니다" : "주소만 저장했습니다 · 잠금 토큰이 없습니다"), !!cut.url && !cut.token);
      };
      if (!cut.url && (SET.sheetUrl || SET.sheetToken)) {
        confirmAction({
          title: "시트 연동 지우기",
          summary: "이 기기에 저장된 구글 시트 주소와 잠금 토큰",
          message: "주소를 비우면 저장된 시트 주소와 잠금 토큰이 함께 지워집니다.",
          note: "이 기기에서만 연동이 끊기며 구글 시트의 데이터는 지워지지 않습니다.",
          okText: "지우기"
        }).then(function (ok) { if (ok) applyUrl(); });
        return;
      }
      applyUrl();
      return;
    }
    if (act === "clearToken") {
      confirmAction({
        title: "잠금 토큰 지우기",
        summary: "이 기기에 저장된 시트 잠금 토큰",
        message: "토큰을 지우면 이 기기에서 구글 시트 연동이 끊깁니다.",
        note: "구글 시트의 데이터는 지워지지 않습니다.",
        okText: "지우기"
      }).then(function (ok) {
        if (!ok) return;
        SET.sheetToken = "";
        saveSettings();
        updateSync();
        openSettings();
        toast("이 기기에서 잠금 토큰을 지웠습니다");
      });
      return;
    }
    if (act === "syncNow") { syncNow(btn); return; }
    /* v84: 설정의 '연결 확인' — 지금 동기화와 같은 연결 확인에 연결 중… / 연결됨 / 연결 실패 문구를 보여 준다 */
    if (act === "connCheck") { syncNow(btn); return; }
    if (act === "clearPending") { clearPending(); return; }
    if (act === "saveStaff") {
      SET.staff = (el("setStaff").value || "").trim() || "고상일";
      saveSettings();
      toast("기본 담당자 · " + SET.staff);
      return;
    }
    if (act === "font") {
      SET.fontScale = Number(btn.getAttribute("data-v")) || 1;
      saveSettings();
      applyFontScale();
      if (btn.closest && btn.closest("#sheet")) openSettings();
      else render(); /* 홈 편집에서 바꾼 경우 — 같은 화면을 새 배율로 다시 그린다 */
      toast("글씨 크기 · " + fontLabel(SET.fontScale));
      return;
    }
    /* v105: 화면 크기 — 자동 · 70/80/85/90/100% · −/+ 5% 미세 조절 (이 기기에만 저장) */
    if (act === "uiScaleSet") { setUiScale(btn.getAttribute("data-v") || "auto"); return; }
    if (act === "uiScaleStep") {
      setUiScale(K.uiScaleStep(uiScalePref, Number(btn.getAttribute("data-v")) || 0, (window && window.innerWidth) || 0));
      return;
    }
    if (act === "tagAdd") {
      var tId = btn.getAttribute("data-target");
      var tInp = el(tId);
      /* v92: 판매 용품 판매 — 단가 있는 칩은 '헬멧 50,000' 으로 바로 추가,
         단가 0/미정 칩은 입력칸에 이름만 넣고 금액 입력 대기, 입력칸 글은 Enter 와 같은 규칙으로 추가 */
      if (tId === "s_goods") {
        if (btn.hasAttribute("data-val")) {
          var gv = btn.getAttribute("data-val");
          var gp = K.partPrice(SET.goodsPrices, gv);
          if (gp > 0) addGoodsTags(gv);
          else {
            if (tInp) { tInp.value = gv; try { tInp.focus(); } catch (e) { } }
            toast(gv + " 금액을 적고 Enter 또는 + 추가");
          }
        } else {
          addGoodsTags(tInp ? tInp.value : "");
          if (tInp) { tInp.value = ""; try { tInp.focus(); } catch (e) { } }
        }
        return;
      }
      addTags(tId, btn.hasAttribute("data-val") ? btn.getAttribute("data-val") : (tInp ? tInp.value : ""));
      if (tInp && !btn.hasAttribute("data-val")) {
        tInp.value = ""; tInp.focus();
        if (/^rx_(item|part)_/.test(tId)) repairExtraSyncField(tInp); /* v88: 입력칸 글을 태그로 옮겼으니 초안도 비운다 */
      }
      if (tId === "f_part") onPartsChanged();
      else if (/^rx_part_/.test(tId)) onRepairExtraPartsChanged(tId.slice(8));
      return;
    }
    if (act === "tagDel") {
      var tDel = btn.getAttribute("data-target");
      /* v92: 용품 태그 삭제 → 합제·합산식을 다시 그린다 */
      if (tDel === "s_goods") { delGoodsTag(btn.getAttribute("data-val"), btn.getAttribute("data-idx")); return; }
      delTag(tDel, btn.getAttribute("data-val"), btn.getAttribute("data-idx"));
      if (tDel === "f_part") onPartsChanged();
      else if (/^rx_part_/.test(tDel)) onRepairExtraPartsChanged(tDel.slice(8));
      return;
    }
    if (act === "goodsPrices") { openGoodsPrices(); return; }
    if (act === "saveGoodsPrices") { saveGoodsPrices(); return; }
    if (act === "gpReset") { resetGoodsPrices(); return; }
    /* v92: 판매 등록 — 하단 '판매 내역' 접기/펼치기 · 자동 접기 ON/OFF (정비 내역과 같은 규칙) */
    if (act === "saleSheet") {
      var slOpen = !UI.sale.sheet;
      UI.sale.sheet = slOpen;
      if (saleAutoFold()) UI.sale.form = !slOpen; /* 자동 접기 ON: 펼 때 폼을 접고, 다시 접으면 폼을 편다 */
      if (slOpen) { UI.saleInline.page = 1; refreshSaleInline(); }
      applySaleFold(true);
      if (slOpen) setTimeout(function () { scrollBoxIntoView(saleFormFolded() ? el("saleFormCard") : el("saleInline"), 54); }, RP_FOLD_MS + 40);
      else setTimeout(function () { scrollBoxIntoView(el("saleFormCard"), 54); }, 40);
      return;
    }
    if (act === "saleAuto") {
      var slAuto = !saleAutoFold();
      SET.saleSheetAutoFold = slAuto;
      saveSettings();
      var sab = el("saleAutoBtn");
      if (sab) {
        sab.classList.toggle("on", slAuto);
        sab.setAttribute("aria-pressed", slAuto ? "true" : "false");
        var sabt = $("b", sab);
        if (sabt) sabt.textContent = slAuto ? "ON" : "OFF";
      }
      if (slAuto && UI.sale.sheet) { UI.sale.form = false; applySaleFold(true); }
      else if (!slAuto) { UI.sale.form = true; applySaleFold(true); } /* OFF 로 바꾸면 폼을 다시 펴 둔다 */
      toast(slAuto ? "자동 접기 ON · 판매 내역을 펼치면 판매 등록 폼이 접힙니다" : "자동 접기 OFF · 판매 등록 폼과 판매 내역을 함께 봅니다");
      return;
    }
    if (act === "partPrices") { openPartPrices(); return; }
    if (act === "itemPresets") { openItemPresets(); return; }
    if (act === "moneyBtns") { openMoneyBtns(btn.getAttribute("data-kind")); return; }
    if (act === "saveMoneyBtns") { saveMoneyBtns(btn.getAttribute("data-kind")); return; }
    if (act === "mbReset") { resetMoneyBtns(btn.getAttribute("data-kind")); return; }
    if (act === "ppDel") {
      var prow = btn.closest(".pp-row");
      var pbox = prow ? prow.parentNode : null;
      if (!prow || !pbox) return;
      var listId = pbox.id || "";
      var isItemRow = listId === "ipList";
      var isGoodsRow = listId === "gpList"; /* v92: 판매 용품 단가 줄 */
      var isMoneyPct = listId === "mbPctList";
      var isMoneyRow = listId === "mbStepList" || listId === "mbQuickList" || isMoneyPct;
      var pNameEl = $(".pp-name", prow);
      var pPriceEl = $(".pp-price", prow);
      var pName = pNameEl ? String(pNameEl.value || "").trim() : "";
      if (!pName) { /* 빈 새 줄은 적은 내용이 없으므로 바로 뺀다 */ pbox.removeChild(prow); return; }
      var pPrice = pPriceEl ? String(pPriceEl.value || "").trim() : "";
      var mSummary = pName + (isMoneyPct ? "%" : (K.moneyAmountParse(pName) ? " (" + K.moneyBtnLabel(K.moneyAmountParse(pName)) + ")" : ""));
      var delTitle = isMoneyRow ? (isMoneyPct ? "할인율 칩 줄 삭제" : "금액 버튼 줄 삭제") : (isItemRow ? "접수 내용 줄 삭제" : "부품 단가 줄 삭제");
      var delMsg = isMoneyRow ? "이 항목을 버튼 목록에서 뺍니다." : (isItemRow ? "이 항목을 접수 내용 목록에서 뺍니다." : "이 부품을 단가 목록에서 뺍니다.");
      if (isGoodsRow) { delTitle = "용품 단가 줄 삭제"; delMsg = "이 용품을 용품 단가 목록에서 뺍니다."; } /* v92: 판매 용품 단가 줄 */
      confirmAction({
        title: delTitle,
        summary: isMoneyRow ? mSummary : pName + (pPrice ? " · " + pPrice + (pPrice.indexOf("원") >= 0 ? "" : "원") : ""),
        message: delMsg,
        note: isMoneyRow ? "저장하지 않으면 반영되지 않습니다. '저장'을 눌러야 적용됩니다." : (isItemRow ? "저장하지 않으면 반영되지 않습니다. '목록 저장'을 눌러야 적용됩니다." : "저장하지 않으면 반영되지 않습니다. '단가 저장'을 눌러야 적용됩니다."),
        okText: "삭제"
      }).then(function (ok) {
        if (!ok) return;
        if (!prow.parentNode || prow.parentNode === pbox) { try { pbox.removeChild(prow); } catch (e) { } }
        if (isMoneyRow) refreshMoneyBtnUi();
      });
      return;
    }
    if (act === "savePartPrices") { savePartPrices(); return; }
    if (act === "ppReset") { resetPartPrices(); return; }
    if (act === "saveItemPresets") { saveItemPresets(); return; }
    if (act === "ipReset") { resetItemPresets(); return; }
    if (act === "export") { exportJson(); return; }
    if (act === "wipe") {
      var wipeN = (S.repairs || []).length + (S.sales || []).length + (S.tasks || []).length;
      var wipeS = Object.keys(S.stock || {}).length;
      var wipeE = (S.edits || []).length;
      confirmAction({
        title: "기기에 저장된 기록 비우기",
        summary: "새로 입력 " + wipeN + "건 · 재고 조정 " + wipeS + "종" + (wipeE ? " · 대기 수정 " + wipeE + "건" : ""),
        message: "이 기기에 새로 입력한 기록과 재고 조정을 모두 지웁니다.",
        note: "되돌릴 수 없습니다. 구글 시트에 이미 저장된 기록은 지워지지 않습니다.",
        okText: "비우기"
      }).then(function (ok) {
        if (!ok) return;
        S = { repairs: [], sales: [], tasks: [], stock: {}, stockPending: {}, stockLog: [], status: {}, done: {} };
        saveData();
        closeSheet();
        render();
        toast("이 기기 기록을 비웠습니다");
      });
      return;
    }
  });

  document.addEventListener("keydown", function (e) {
    if (el("lock").hidden) return;
    if (/^[0-9]$/.test(e.key)) padPress(e.key);
    else if (e.key === "Backspace") padPress("del");
    else if (e.key === "Escape") padPress("clear");
  });
  el("pad").addEventListener("click", function (e) {
    var b = e.target.closest("[data-k]");
    if (b) padPress(b.getAttribute("data-k"));
  });

  /* 헤더 */
  el("settingsBtn").addEventListener("click", openSettings);
  /* v105: 화면 크기 버튼 — 팝오버 열기/닫기 (바깥 클릭·Esc 로 닫힘) */
  el("uiScaleBtn").addEventListener("click", function (e) {
    if (e && e.stopPropagation) e.stopPropagation();
    toggleUiScalePop();
  });
  document.addEventListener("keydown", function (e) {
    if (e && e.key === "Escape") closeUiScalePop();
  });
  el("lockBtn").addEventListener("click", function () {
    if (!SET.pin) { toast("설정에서 PIN을 먼저 정해 주세요", true); openSettings(); return; }
    if (!SET.lock) { SET.lock = true; saveSettings(); }
    showLock();
  });
  el("syncChip").addEventListener("click", function () {
    if (!sheetConn().url) openSettings(); else syncNow(null);
  });
  el("railSync").addEventListener("click", function () {
    if (!sheetConn().url) openSettings(); else syncNow(null);
  });

  window.addEventListener("hashchange", function () {
    var t = parseHash();
    if (t !== UI.tab) { UI.tab = t; if (t !== "home") UI.homeEdit = false; render(); }
    window.scrollTo(0, 0); /* v68: 홈(#/home) 등으로 돌아올 때 이전 스크롤이 남지 않게 맨 위로 */
  });

  /* 앱으로 다시 돌아오면(탭 전환·홈 화면에서 복귀) 시트에 고친 내용을 조용히 받아 온다 (25초 쿨다운) */
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") { autoSyncFromSheet(false); if (UI.tab === "stock") ensureInventoryFresh(false); }
  });
  window.addEventListener("focus", function () { autoSyncFromSheet(false); if (UI.tab === "stock") ensureInventoryFresh(false); });
  window.addEventListener("resize", function () {
    if (UI.tab !== "repair" && UI.tab !== "sale") return;
    var body = splitBodyEl();
    if (!body) return;
    var saved = storedSplitSide();
    if (saved != null) setSplitSide(saved); else paintSplitAria();
  });
  window.addEventListener("resize", function () { applyUiScale(); }); /* v105: 화면 크기 (자동 1680px 기준 · 이 기기 저장) */
  window.addEventListener("resize", function () { try { applyPaneSplits(); } catch (e) { } }); /* v125: 2단 분할 폭을 새 화면 폭 안으로 다시 맞춘다 */
  /* v108: 창 폭이 1200px 경계를 넘나들면 solo 타이어 목록의 3등분/2등분을 다시 그린다 */
  window.addEventListener("resize", function () {
    if (UI.tab !== "stock") return;
    var box = el("tireList");
    if (box) refreshTireList();
  });
  window.addEventListener("online", function () { autoSyncFromSheet(true); });
  function parseHash() {
    var m = /^#\/([\w-]+)/.exec(location.hash || "");
    if (!m) return UI.tab;
    var t = m[1];
    if (t === "dash") t = "home"; // 예전 주소
    return TABS.indexOf(t) >= 0 ? t : UI.tab;
  }

  /* ---------------------------------------------------------- 17. 시작 */
  /* v95: 타이어 수량칸 직접 입력(change) · Enter */
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t || !t.getAttribute) return;
    var qk = t.getAttribute("data-tire-qty");
    if (qk) tireSetQty(qk, t.value);
    var skq = t.getAttribute("data-shoe-qty");
    if (skq) shoeSetQty(skq, t.value);
  });
  document.addEventListener("keydown", function (e) {
    var t = e.target;
    if (!e || e.key !== "Enter" || !t || !t.getAttribute) return;
    var qk = t.getAttribute("data-tire-qty");
    if (qk) { if (e.preventDefault) e.preventDefault(); tireSetQty(qk, t.value); }
    var mk = t.getAttribute("data-tire-min");
    if (mk) { if (e.preventDefault) e.preventDefault(); tireSetMin(mk, t.value); }
    var skq = t.getAttribute("data-shoe-qty");
    if (skq) { if (e.preventDefault) e.preventDefault(); shoeSetQty(skq, t.value); }
  });
  bindConfirmDialog(); /* v75: 커스텀 확인 모달 버튼·Esc·바깥 클릭 */
  bindInstallUi(); /* v127: 앱 설치 버튼 · beforeinstallprompt · 설치 안내 모달 */
  UI.tab = parseHash();
  applyFontScale();
  applyUiScale(); /* v105: 화면 크기 (자동 1680px 기준 · 이 기기 저장) */
  applyNavOrder(); /* v62: 저장해 둔 사이드바 순서를 레일·하단 탭에 반영 */
  render();
  window.scrollTo(0, 0); /* v68: 앱을 열 때 이전에 보던 스크롤 위치가 남지 않게 맨 위부터 */
  if (SET.lock && SET.pin) showLock();
  /* 연결돼 있으면 앱을 열 때 시트 최신 내용을 조용히 받아 온다 · 남은 대기 기록도 함께 올린다 (잠금 상태면 풀린 뒤에) */
  if (!(SET.lock && SET.pin)) { autoSyncFromSheet(true); ensureConsent(); }
  paintConsentAlertUi();
  startConsentWatch(); /* v61: 10초마다 새 정비동의서 확인 (화면이 보일 때만) */

  /* 서비스워커 */
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("./sw.js").catch(function () { });
    });
  }
  /* v68: 모바일 브라우저가 새로고침 뒤 예전 스크롤을 되살릴 때도 홈은 맨 위부터 보이게 */
  window.addEventListener("load", function () {
    if (UI.tab === "home" && !UI.homeEdit) window.scrollTo(0, 0);
  });

  /* 테스트용 노출 (화면에는 영향 없음) */
  window.__opsApp = {
    state: function () { return S; },
    settings: function () { return SET; },
    counts: function () {
      return { repairs: repairs().length, sales: salesAll().length, tasks: tasksAll().length, consent: (BASE.consent || []).length, stock: K.stockSummary(invAll(), S.stock).total };
    },
    /* v57: 재고 화면 상태·목록 (화면 조립 스모크 테스트용) */
    stock: function () { return { sort: UI.stock.sort, sel: UI.stock.sel, status: UI.stock.status, loc: UI.stock.loc, inch: UI.stock.inch, page: UI.stock.page, total: invAll().length }; },
    stockTab: function () { return UI.stock.tab; }, /* v95: 자전거 | 타이어 */
    inventory: function () { return BASE.inventory; },
    /* v123: 발주 기록 상태·목록 (스모크 테스트용) */
    orders: function () {
      var f = UI.orders.form;
      return {
        q: UI.orders.q || "", month: UI.orders.month || "", type: UI.orders.type || "", supplier: UI.orders.supplier || "",
        notArrived: !!UI.orders.notArrived, page: UI.orders.page || 1, detail: UI.orders.detail || "",
        form: { date: f.date || "", supplier: f.supplier || "", custom: f.custom || "", type: f.type || "", item: f.item || "", qty: f.qty, price: f.price || "", memo: f.memo || "", status: f.status || "", editId: f.editId || null },
        items: ORD.items.map(function (o) {
          return { id: o.id, 날짜: o.날짜, 수입사: o.수입사, 구분: o.구분, 품목명: o.품목명, 수량: o.수량, 단가: o.단가, 금액: o.금액, 상태: o.상태, 메모: o.메모, at: o.at };
        }),
        learned: (ORD.learned || []).slice(),
        summary: K.orderSummary(ordBaseList())
      };
    },
    orderCandidates: function (q) { return orderItemCandidates(q || ""); },
    orderCsv: function () { return K.orderCsv(K.orderSort(ORD.items)); },
    /* v95: 타이어 재고 상태 목록 (스모크 테스트용) */
    tires: function () {
      return {
        init: !!S.tireInit, shortOnly: !!UI.tire.shortOnly, syncUnsupported: TIRE_SYNC.unsupported,
        q: UI.tire.q || "", group: UI.tire.group || "", collapsed: Object.keys(UI.tire.collapsed || {}).filter(function (k) { return !!UI.tire.collapsed[k]; }),
        minEdit: UI.tire.minEdit || "", detail: UI.tire.detail || "",
        bulkOpen: !!UI.tire.bulkOpen, bulkTarget: UI.tire.bulkTarget || "", bulkMin: UI.tire.bulkMin === null || UI.tire.bulkMin === undefined ? "" : String(UI.tire.bulkMin),
        list: K.tireVisible(S.tires || []).map(function (t) {
          var n = K.tireNorm(t);
          return { __key: t.__key, 브랜드: n.브랜드, 규격: n.규격, 수량: n.수량, 메모: n.메모, min: K.tireMinOf(t), minRaw: (t.min === undefined || t.min === null) ? null : t.min, low: K.tireIsLow(t), need: K.tireNeed(t), row: Number(t._row) || 0, sync: t._sync || "" };
        }),
        all: (S.tires || []).map(function (t) { return { __key: t.__key, 브랜드: t.브랜드, 규격: t.규격, min: t.min === undefined ? null : t.min, 원래크기: t.크기, 원래종류: t.종류, sync: t._sync || "" }; }),
        summary: K.tireSummary(S.tires || []),
        order: K.tireOrderList(S.tires || []),
        groups: K.tireGroupSummary(S.tires || [])
      };
    },
    /* v110: 폴드타이어 상태 목록 (스모크 테스트용) — 클린쳐타이어와 분리된 S.foldTires / UI.foldTire */
    foldTires: function () {
      return {
        init: !!S.foldTireInit, shortOnly: !!UI.foldTire.shortOnly, syncUnsupported: TIRE_SYNC.unsupported,
        q: UI.foldTire.q || "", group: UI.foldTire.group || "", collapsed: Object.keys(UI.foldTire.collapsed || {}).filter(function (k) { return !!UI.foldTire.collapsed[k]; }),
        minEdit: UI.foldTire.minEdit || "", detail: UI.foldTire.detail || "",
        bulkOpen: !!UI.foldTire.bulkOpen, bulkTarget: UI.foldTire.bulkTarget || "", bulkMin: UI.foldTire.bulkMin === null || UI.foldTire.bulkMin === undefined ? "" : String(UI.foldTire.bulkMin),
        list: K.tireVisible(S.foldTires || []).map(function (t) {
          var n = K.tireNorm(t);
          return { __key: t.__key, 브랜드: n.브랜드, 규격: n.규격, 수량: n.수량, 메모: n.메모, min: K.tireMinOf(t), minRaw: (t.min === undefined || t.min === null) ? null : t.min, low: K.tireIsLow(t), need: K.tireNeed(t), row: Number(t._row) || 0, sync: t._sync || "" };
        }),
        all: (S.foldTires || []).map(function (t) { return { __key: t.__key, 브랜드: t.브랜드, 규격: t.규격, 수량: t.수량, 메모: t.메모, min: t.min === undefined ? null : t.min, sync: t._sync || "", fold: !!t._fold }; }),
        summary: K.tireSummary(S.foldTires || []),
        order: K.tireOrderList(S.foldTires || [], "fold"),
        groups: K.tireGroupSummary(S.foldTires || [])
      };
    },
    /* v112: 슈즈 재고 상태 목록 (스모크 테스트용) — 완성차·타이어와 분리된 S.shoes / UI.shoe */
    shoes: function () {
      return {
        init: !!S.shoesInit, q: UI.shoe.q || "", group: UI.shoe.group || "", detail: UI.shoe.detail || "",
        collapsed: Object.keys(UI.shoe.collapsed || {}).filter(function (k) { return !!UI.shoe.collapsed[k]; }),
        syncUnsupported: SHOE_SYNC.unsupported,
        list: K.shoeVisible(S.shoes || []).map(function (t) {
          var n = K.shoeNorm(t);
          return { __key: t.__key, 브랜드: n.브랜드, 구분: n.구분, 모델명: n.모델명, 사이즈: n.사이즈, 색상: n.색상, 수량: n.수량, 메모: n.메모, 소비자가: n.소비자가, 가격비고: n.가격비고, group: K.shoeGroupOf(n), row: Number(t._row) || 0, sync: t._sync || "" };
        }),
        all: (S.shoes || []).map(function (t) { return { __key: t.__key, 브랜드: t.브랜드, 구분: t.구분, 모델명: t.모델명, 사이즈: t.사이즈, 색상: t.색상, 수량: t.수량, 메모: t.메모, 소비자가: t.소비자가, 가격비고: t.가격비고, sync: t._sync || "" }; }),
        summary: K.shoeSummary(S.shoes || []),
        groups: K.shoeGrouped(S.shoes || []).map(function (g) { return { group: g.group, kinds: g.kinds, qty: g.qty }; })
      };
    },
    /* v108: solo 3등분 경계·넓은 화면 판별 (스모크 테스트용) */
    tireSplitCuts3: function (rows) { return tireSplitCuts3(rows || []); },
    tireSoloParts: function (n) { return tireSoloParts({ rows: new Array(Number(n) || 0) }); },
    tireWide3: function () { return tireWide3(); },
    /* v26: 재고 드롭다운 목록 (인자 없으면 보기, 주면 넣기) */
    stockRules: function (rules) { if (rules) setStockRules(rules); return STOCKRULES.lists; },
    consent: function () { return { full: consentFull, busy: consentBusy, rows: (BASE.consent || []).slice(0, 3) }; },
    /* v61: 새 동의서 알림 상태·수동 확인 (스모크 테스트용) */
    consentWatch: function () {
      var keys = consentWatch.baseline ? Object.keys(consentWatch.baseline) : [];
      return { ready: consentWatch.ready, bootDone: consentWatch.bootDone, consentDone: consentWatch.consentDone, busy: consentWatch.busy, known: keys.length, polls: consentWatch.polls, fails: consentWatch.fails, on: consentAlertOn, audioUnlocked: ALERT_AUDIO.unlocked, vol: consentVol, volLabel: K.consentVolLabel(consentVol), ttsVol: K.consentTtsVol(consentVol), chimeGain: K.consentChimeGain(consentVol), limited: !!ALERT_AUDIO.limited };
    },
    consentWatchTick: function () { consentWatchTick(); return !!consentWatch.busy; },
    /* v67: 통합조회 상태 (스모크 테스트용) */
    custState: function () { return { q: UI.cust.q, filter: UI.cust.filter, sort: UI.cust.sort, open: CUST_OPEN_KEY }; },
    /* v120: 목록 검색·필터·정렬 상태 (스모크 테스트용) — 입력칸·필터와 상태가 어긋나지 않는지 검증 */
    searchState: function () {
      return {
        repair: { q: UI.repair.q, status: UI.repair.status, brand: UI.repair.brand, sort: UI.repair.sort, range: UI.repair.range, page: UI.repair.page, unpaid: unpaidRepairCount() },
        sale: { q: UI.sale.q, status: UI.sale.status, brand: UI.sale.brand, sort: UI.sale.sort, range: UI.sale.range, page: UI.sale.page },
        stock: { q: UI.stock.q, cat: UI.stock.cat, brand: UI.stock.brand, status: UI.stock.status, loc: UI.stock.loc, sort: UI.stock.sort, inch: UI.stock.inch, page: UI.stock.page },
        consent: { q: UI.consent.q, filter: UI.consent.filter, sort: UI.consent.sort, page: UI.consent.page }
      };
    },
    /* v68: 홈 미출고·최근 내역 접힘 상태 (스모크 테스트용) */
    homeState: function () { var c = homeCfg(); return { collapsed: !!c.collapsed, collapsedManual: !!c.collapsedManual, tab: c.tab, mobile: homeMobileLayout() }; },
    /* v62: 사이드바 메뉴 순서 (스모크 테스트용) */
    navOrder: function () { return NAV_ORDER.slice(); },
    navKey: function (tab) { return navKey(tab); },
    applyNavOrder: applyNavOrder,
    /* v125: ⋮⋮ 드래그 순서 변경 (스모크 테스트용) — 손을 놓은 뒤와 같은 장부 저장 경로 */
    sortApply: applySortableOrder,
    sortIds: function (sel) { return sortableIdList(typeof sel === "string" ? document.querySelector(sel) : sel); },
    repairTags: function () {
      return { item: TAGS.f_item.slice(), part: TAGS.f_part.slice(), itemValue: tagValue("f_item"), partValue: tagValue("f_part"), partsSum: PARTS_SUM };
    },
    /* v84: 판매 등록 추가 자전거 행 (스모크 테스트용) */
    saleExtra: function () { return SALE_EXTRA.map(function (x) { return { id: x.id, brand: x.brand, model: x.model, size: x.size, qty: x.qty, price: x.price, disc: x.disc, deduct: !!x.deduct, loc: x.loc }; }); },
    /* v92: 판매 등록 용품 판매 태그·단가 목록 (스모크 테스트용) */
    saleGoods: function () {
      return { tags: SALE_GOODS.slice(), total: K.goodsTotal(SALE_GOODS, SET.goodsPrices),
        presets: goodsPresetList().map(function (p) { return p.label; }),
        free: SALE_GOODS.map(function (t) { return K.goodsParse(t, SET.goodsPrices).free; }) };
    },
    goodsPresets: function () { return goodsPresetList(); },
    /* v128: 용품 단독 판매 검증 상태 (스모크 테스트용) */
    saleHasGoods: saleHasGoodsNow,
    saleGoodsOnly: saleGoodsOnlyNow,
    paintGoods: function () { paintGoodsTags(); paintGoodsPresets(); },
    /* v92: 판매 등록 폼·판매 내역 접기 상태 (스모크 테스트용) */
    saleFold: function () { return { sheet: !!UI.sale.sheet, form: UI.sale.form !== false, auto: saleAutoFold() }; },
    /* v87: 정비 접수 추가 자전거 카드 (스모크 테스트용) — v88: 태그 값·단가 합계 포함 */
    repairExtra: function () {
      return REPAIR_EXTRA.map(function (x) {
        return { id: x.id, brand: x.brand, model: x.model, item: x.item, part: x.part, price: x.price, disc: x.disc,
          itemValue: extraItemValue(x), partValue: extraPartSheetValue(x), partsSum: K.num(x.partsSum) };
      });
    },
    /* v88: 추가 카드의 선택 태그 목록 (스모크 테스트용) */
    repairExtraTags: function (id) { return { item: tagList("rx_item_" + id).slice(), part: tagList("rx_part_" + id).slice() }; },
    /* v88: 프리셋 칩 갱신·부품 단가 변경 반영 (스모크 테스트용) */
    refreshPresets: function () { refreshItemPresets(); refreshPartPresets(); },
    applyPartSettingsToRepair: applyPartSettingsToRepair,
    /* v85: 판매등록 사이즈·규격 · 출고 층 상태 (스모크 테스트용) */
    saleSizeState: function () {
      return { modelKey: SALE_MAIN_SIZE.modelKey, rowKey: SALE_MAIN_SIZE.rowKey, manualLoc: !!SALE_MAIN_SIZE.manualLoc, loc: (el("s_deductLoc") || {}).value || "" };
    },
    saleSizeOptions: function (model, brand) {
      return saleSizeVariantsFor(model, brand).map(function (v) { return { size: v.size, price: v.price, total: v.total, byLoc: v.byLoc }; });
    },
    findSale: function (key) {
      var r = findRecord("sale", key);
      return r ? { key: r.__key, 상태: saleStatus(r), 진행메모: r.진행메모 || "", 비고: r.비고 || "", 모델명: r.모델명 || "" } : null;
    },
    go: go,
    /* v75: 삭제 확인 모달 상태·답변 (스모크 테스트용) */
    confirmState: function () {
      var cf = el("cf"), warn = el("cfWarn"), note = el("cfNote"), sum = el("cfSummary"), msg = el("cfMsg"), ok = el("cfOk"), cancel = el("cfCancel");
      return {
        open: confirmIsOpen(),
        title: el("cfTitle") ? el("cfTitle").textContent : "",
        summary: sum ? sum.textContent : "",
        message: msg ? msg.textContent : "",
        warn: warn && !warn.hidden ? warn.textContent : "",
        note: note && !note.hidden ? note.textContent : "",
        okText: ok ? ok.textContent : "",
        okClass: ok ? ok.className : "",
        cancelText: cancel ? cancel.textContent : "",
        shown: !!(cf && !cf.hidden)
      };
    },
    confirmAnswer: function (ok) { if (!confirmIsOpen()) return false; confirmClose(!!ok); return true; },
    /* v127: 앱 설치 상태·동작 (스모크 테스트용) */
    installState: function () {
      var g = el("instGuide"), u = el("instUrl"), r = el("railInstallBtn"), hm = el("hmInstallBtn"), st = el("setInstallBtn");
      return {
        standalone: installStandalone(), installed: !!INSTALL.installed, hasPrompt: !!INSTALL.evt,
        guideOpen: !!(g && !g.hidden), url: u ? u.value : "",
        railHidden: r ? !!r.hidden : null, hmHidden: hm ? !!hm.hidden : null, setHidden: st ? !!st.hidden : null
      };
    },
    installPrompt: installAppPrompt,
    installGuideClose: closeInstallGuide,
    installCopy: installCopyUrl,
    /* v76: 매출현황 결제수단 정산 · 미진행 패널 (스모크 테스트용) */
    statsState: function () {
      return { view: UI.stats.view, preset: UI.stats.preset, payFilter: UI.stats.payFilter, start: UI.stats.start, end: UI.stats.end, day: UI.stats.day };
    },
    payAdjState: function () { return payAdjRead(); },
    quickSetPay: quickSetPay,
    pendingState: function () {
      var viewHtml = (el("view") && el("view").innerHTML) || "";
      var kind = PENDING_KIND || "repair";
      var list = pendingRowsOf(kind);
      var cntEl = el("pendingCount");
      return {
        present: viewHtml.indexOf('id="pendingPanel"') >= 0, kind: kind, count: String(list.length),
        domCount: cntEl && cntEl.textContent ? String(cntEl.textContent) : "",
        rows: list.map(function (x) { return { key: x.r.__key, name: x.r.고객명 || "", st: x.st, date: x.date }; })
      };
    },
    /* v74: 폼·이력 2단 좌우 드래그 상태 (스모크 테스트용) */
    splitReset: resetSplitSide,
    /* v125: PC 2단 분할 스플리터(발주·재고·수입사) 상태·설정 (스모크 테스트용) */
    paneSplit: function (kind) {
      var cfg = PANE_SPLIT[kind];
      if (!cfg) return null;
      var root = paneSplitRoot(kind);
      return {
        key: cfg.key, varName: cfg.varName, saved: paneSplitStored(kind), now: paneSplitNow(kind),
        setWidth: root && root.style && root.style.getPropertyValue ? root.style.getPropertyValue(cfg.varName) : "",
        limits: paneSplitLimits(kind, root && root.clientWidth ? root.clientWidth : 0),
        resizing: !!(document.body && document.body.classList && document.body.classList.contains("is-resizing"))
      };
    },
    paneSplitSet: setPaneSplit,
    paneSplitReset: resetPaneSplit,
    paneSplitApply: applyPaneSplits,
    /* v125: ⋮⋮ 드래그 상태 (스모크 테스트용) */
    dndActive: function () { return !!DND; },
    splitState: function () {
      var b = splitBodyEl(), side = splitSideEl();
      return {
        key: SPLIT_KEY, saved: storedSplitSide(), now: SPLIT_NOW,
        has: !!(b && b.classList && b.classList.contains("has-split")),
        resizing: !!(document.body && document.body.classList && document.body.classList.contains("is-resizing")),
        sideWidth: side && side.getBoundingClientRect ? Math.round(side.getBoundingClientRect().width || 0) : 0,
        limits: K.splitSideLimits(b ? (b.clientWidth || 0) : 0)
      };
    },
    /* v79: 화면별 금액 버튼 설정 · 판매 내역 세로 높이 조절 상태 (스모크 테스트용) */
    uiScale: uiScaleFor,
    applyUiScale: applyUiScale,
    setUiScale: setUiScale,
    uiScalePref: function () { return uiScalePref; },
    uiScaleKey: UI_SCALE_KEY,
    uiScalePopHtml: function () { return uiScalePopHtml(uiScaleFor((window && window.innerWidth) || 0)); },
    uiScaleLabel: function () { return uiScaleBtnLabel(uiScaleFor((window && window.innerWidth) || 0)); },
    openUiScalePop: openUiScalePop,
    closeUiScalePop: closeUiScalePop,
    moneyBtns: function (kind) { return moneyBtnsFor(kind === "sale" ? "sale" : "repair"); },
    saleInlineSplitState: function () {
      var b = saleInlineEl(), sp = el("saleInlineSplit");
      return {
        key: SALE_INLINE_H_KEY, saved: storedSaleInlineH(), now: SALE_INLINE_H_NOW,
        min: K.SALE_INLINE_H_MIN, max: K.SALE_INLINE_H_MAX, def: K.SALE_INLINE_H_DEF,
        has: !!(b && b.classList && b.classList.contains("has-h")),
        dragging: !!(sp && sp.classList && sp.classList.contains("dragging")),
        ariaNow: sp ? sp.getAttribute("aria-valuenow") : null
      };
    },
    saleInlineSplitReset: resetSaleInlineH,
    autoSync: function () { autoSyncFromSheet(true); },
    syncedAt: function () { return autoSyncAt; },
    syncing: function () { return autoSyncBusy; },
    sheetCache: function () {
      try {
        var raw = localStorage.getItem(SHEETKEY);
        if (!raw) return "none";
        var o = JSON.parse(raw);
        return { size: raw.length, repair: (o.repair || []).length, sales: (o.sales || []).length, tasks: (o.tasks || []).length, inv: (o.inventory || []).length, consent: (o.consent || []).length, consentFull: !!o.consentFull, firstRow: o.repair && o.repair[0] && o.repair[0]._row, fullAt: o.fullAt, canFast: hasRowIndex() };
      } catch (e) { return "err:" + e; }
    }
  };
})();
