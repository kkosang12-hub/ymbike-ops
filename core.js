/* ============================================================
   YMBike OPS — core.js
   화면과 상관없는 순수 계산·정리 로직만 모아 둔다.
   (금액 계산, 날짜, 검색, 정렬, 재고 합계, 월별 집계)
   app.js가 쓰고, tools/test_core.py가 같은 함수를 그대로 검사한다.
   ============================================================ */
(function (g) {
  "use strict";

  var DAY = 86400000;
  var LOCS = ["1층", "복층", "2층조립", "4층박스"];

  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function toISO(d) { return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); }
  function today() { return toISO(new Date()); }
  /* 시트 표시 날짜를 'yyyy-MM-dd' 로 맞춘다.
     "2026-12-16" · "2026. 12. 16." · "2026. 12. 15 오후 6:01:25" · "2026/12/16" · "26. 12. 16" · "2026년 12월 16일" */
  function normDate(v) {
    if (v == null) return "";
    if (Object.prototype.toString.call(v) === "[object Date]") return isNaN(v.getTime()) ? "" : toISO(v);
    var s = String(v).trim();
    if (!s) return "";
    var m = /^(\d{4})\s*[.\-\/]\s*(\d{1,2})\s*[.\-\/]\s*(\d{1,2})/.exec(s);
    if (!m) m = /^(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일?/.exec(s);
    if (!m) {
      var y = /^(\d{2})\s*[.\-\/]\s*(\d{1,2})\s*[.\-\/]\s*(\d{1,2})(?:\s|$)/.exec(s);
      if (y) m = ["", "20" + y[1], y[2], y[3]];
    }
    if (!m) return "";
    var mo = +m[2], d = +m[3];
    if (mo < 1 || mo > 12 || d < 1 || d > 31) return "";
    return m[1] + "-" + pad2(mo) + "-" + pad2(d);
  }
  function fromISO(iso) {
    var n = normDate(iso);
    if (!n) return null;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(n);
    if (!m) return null;
    return new Date(+m[1], +m[2] - 1, +m[3]);
  }
  function addDays(iso, n) {
    var d = fromISO(iso);
    if (!d) return "";
    d.setDate(d.getDate() + n);
    return toISO(d);
  }
  function diffDays(iso, baseISO) {
    var a = fromISO(iso), b = fromISO(baseISO || today());
    if (!a || !b) return null;
    return Math.round((a - b) / DAY);
  }
  function ddayText(iso, baseISO) {
    var n = diffDays(iso, baseISO);
    if (n === null) return "";
    if (n === 0) return "D-DAY";
    return n > 0 ? "D-" + n : "D+" + -n;
  }
  /* 날짜+시각 문자열 "YYYY-MM-DD HH:mm:ss" (일시 없으면 지금) — 재고 변경 이력 타임스탬프 */
  function dateTime(v) {
    var d = (v === undefined || v === null || v === "") ? new Date() : (Object.prototype.toString.call(v) === "[object Date]" ? v : new Date(v));
    if (isNaN(d.getTime())) d = new Date();
    return toISO(d) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds());
  }
  function monthKey(iso) {
    if (/^\d{4}-\d{2}$/.test(String(iso || ""))) return String(iso);
    var n = normDate(iso);
    return n ? n.slice(0, 7) : "";
  }
  function monthLabel(key) {
    var p = String(key || "").split("-");
    return p.length === 2 ? (+p[1]) + "월" : String(key || "");
  }
  function weekday(iso) {
    var d = fromISO(iso);
    return d ? "일월화수목금토".charAt(d.getDay()) : "";
  }
  function dateText(iso) {
    var d = fromISO(iso);
    if (!d) return "";
    return d.getFullYear() + "년 " + (d.getMonth() + 1) + "월 " + d.getDate() + "일 (" + weekday(iso) + ")";
  }
  function shortDate(iso) {
    var d = fromISO(iso);
    return d ? (d.getMonth() + 1) + "/" + d.getDate() : "";
  }
  /* 정비동의서 타임스탬프(시트 표시 문자열) 해석
     "2026. 12. 15 오후 6:01:25" / "2026. 5. 21 오전 9:05" / "2026-12-15 00:00:00" → {date, time, timeFull, ts} */
  function parseStamp(v) {
    var s = String(v == null ? "" : v).trim();
    if (!s) return null;
    var m = /^(\d{4})\s*[.\-\/]\s*(\d{1,2})\s*[.\-\/]\s*(\d{1,2})\.?(?:\s*(오전|오후)?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?)?/.exec(s);
    if (!m) return null;
    var y = +m[1], mo = +m[2], d = +m[3];
    if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    var hh = 0, mi = 0, ss = 0, hasTime = false;
    if (m[5] !== undefined) {
      hasTime = true;
      hh = +m[5]; mi = +m[6] || 0; ss = +m[7] || 0;
      if (m[4] === "오후" && hh < 12) hh += 12;
      if (m[4] === "오전" && hh === 12) hh = 0;
      if (hh > 23 || mi > 59 || ss > 59) return null;
    }
    var date = y + "-" + pad2(mo) + "-" + pad2(d);
    return {
      date: date,
      time: hasTime ? pad2(hh) + ":" + pad2(mi) : "",
      timeFull: hasTime ? pad2(hh) + ":" + pad2(mi) + ":" + pad2(ss) : "",
      ts: new Date(y, mo - 1, d, hh, mi, ss).getTime()
    };
  }
  /* 고객확인란 값이 동의인지 — 빈 칸이나 "미동의"는 아니다 */
  function isAgreed(v) {
    var s = String(v == null ? "" : v).replace(/\s+/g, "");
    return s.indexOf("동의") >= 0 && s.indexOf("미동의") < 0 && s.indexOf("비동의") < 0;
  }

  /* ---------------------------------------------------------- 숫자·금액 */
  function digits(v) { return String(v == null ? "" : v).replace(/[^\d]/g, ""); }
  function num(v) {
    if (typeof v === "number") return isFinite(v) ? Math.round(v) : 0;
    var d = digits(v);
    return d ? parseInt(d, 10) : 0;
  }
  function comma(v) { return String(num(v)).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function won(v) { return comma(v) + "원"; }
  function wonOrDash(v) { return num(v) ? comma(v) + "원" : "–"; }
  function man(v) {
    var n = num(v);
    if (!n) return "0";
    if (Math.abs(n) >= 100000000) return (n / 100000000).toFixed(1).replace(/\.0$/, "") + "억";
    if (Math.abs(n) >= 10000) return comma(Math.round(n / 10000)) + "만";
    return comma(n);
  }
  function phone(v) {
    var d = digits(v).slice(0, 11);
    /* 시트에서 숫자로 저장돼 앞 0이 빠진 휴대폰번호(1050131652)는 010…으로 되돌린다 */
    if (d.length === 10 && d.indexOf("10") === 0) d = "0" + d;
    if (d.length < 4) return d;
    if (d.indexOf("02") === 0) {
      if (d.length <= 9) return d.length < 6 ? d : d.slice(0, 2) + "-" + d.slice(2, 5) + "-" + d.slice(5);
      return d.slice(0, 2) + "-" + d.slice(2, 6) + "-" + d.slice(6);
    }
    if (d.length < 7) return d.slice(0, 3) + "-" + d.slice(3);
    if (d.length < 11) return d.slice(0, 3) + "-" + d.slice(3, 6) + "-" + d.slice(6);
    return d.slice(0, 3) + "-" + d.slice(3, 7) + "-" + d.slice(7);
  }

  /* ---------------------------------------------------------- 돈 계산 */
  function repairTotals(o) {
    o = o || {};
    var base = num(o.공임) + num(o.부품비);
    var disc = Math.min(num(o.할인), base);
    var total = Math.max(0, base - disc);
    var paid = num(o.선금);
    return {
      base: base, discount: disc, total: total, paid: paid,
      rest: Math.max(0, total - paid), change: Math.max(0, paid - total)
    };
  }
  function saleTotals(o) {
    o = o || {};
    var price = num(o.판매가);
    var disc = Math.min(num(o.할인), price);
    var total = Math.max(0, price - disc);
    var paid = num(o.입금);
    return {
      base: price, discount: disc, total: total, paid: paid,
      rest: Math.max(0, total - paid), change: Math.max(0, paid - total)
    };
  }

  /* ---------------------------------------------------------- v84: 판매 다건(한 고객 여러 대)
     한 사람이 두 대·세 대를 사면 판매 등록 화면에서 자전거별로 금액을 넣고 한 번에 저장한다.
     시트에는 자전거별 1행씩 저장하므로 행별 순액·입금 배분을 여기서 계산한다. */
  /* 수량 정규화 — 1대 이상 정수 (빈 값·0·음수는 1대) */
  function saleQtyNorm(v) {
    var n = num(v);
    if (!isFinite(n) || n < 1) return 1;
    return Math.floor(n);
  }
  /* 자전거 한 대의 순액 = 판매가 × 수량 − 할인 (할인은 순액을 넘지 않는다) + v92 용품 합계(용품)
     goods(용품)는 자전거 금액과 따로 더해지고, 그 줄의 결제총액(total)에 포함된다. */
  function saleLineNet(o) {
    o = o || {};
    var base = Math.max(0, num(o.판매가)) * saleQtyNorm(o.수량);
    var disc = Math.min(Math.max(0, num(o.할인)), base);
    var goods = Math.max(0, num(o.용품));
    return { base: base, discount: disc, goods: goods, total: base - disc + goods };
  }
  /* 다건 합계 + 입금액 순차 배분 — 사용자가 넣은 총 입금액을 앞 행(1번 자전거)부터 채우고
     남은 금액을 다음 행에 넘긴다. 줄마다 { base, discount, total(순액), paid(배분된 입금), rest(잔금) }.
     합계 paid·rest 는 각 줄의 합과 항상 같고, 입금이 총액보다 크면 change(거스름돈)가 남는다. */
  function saleBatchPlan(items, paidTotal) {
    items = items || [];
    var lines = [], total = 0, goodsTotal = 0, i, ln;
    for (i = 0; i < items.length; i++) {
      ln = saleLineNet(items[i]);
      total += ln.total;
      goodsTotal += ln.goods;
      lines.push({ base: ln.base, discount: ln.discount, goods: ln.goods, total: ln.total, paid: 0, rest: ln.total });
    }
    var paid = Math.max(0, num(paidTotal));
    var left = paid, restSum = 0;
    for (i = 0; i < lines.length; i++) {
      var alloc = Math.min(lines[i].total, left);
      left -= alloc;
      lines[i].paid = alloc;
      lines[i].rest = lines[i].total - alloc;
      restSum += lines[i].rest;
    }
    return {
      lines: lines, count: lines.length,
      total: total, goodsTotal: goodsTotal, paid: paid, rest: restSum,
      change: Math.max(0, paid - total)
    };
  }
  /* 묶음 저장 메모 — 2건 이상을 한 번에 저장할 때만 각 행 메모 끝에 [묶음 1/N] 을 붙인다 */
  function saleGroupMemo(memo, idx, count) {
    var t = String(memo == null ? "" : memo).trim();
    if (!count || count < 2) return t;
    var tag = "[묶음 " + (idx + 1) + "/" + count + "]";
    return t ? t + " · " + tag : tag;
  }
  /* 다건 합계 보조 안내 — '총 N종 · M대 합산' */
  function saleBatchNote(items) {
    items = items || [];
    var units = 0;
    for (var i = 0; i < items.length; i++) units += saleQtyNorm(items[i] && items[i].수량);
    return "총 " + items.length + "종 · " + units + "대 합산";
  }
  /* ---------------------------------------------------------- v87: 정비 다건(한 고객 여러 대)
     판매 다건(saleBatchPlan)과 같은 방식 — 자전거 한 대의 순액 = 정비 금액 − 할인,
     선금은 1번 자전거부터 순차 배분한다. */
  function repairLineNet(o) {
    o = o || {};
    var base = Math.max(0, num(o.정비금액 != null ? o.정비금액 : o.공임));
    var disc = Math.min(Math.max(0, num(o.할인)), base);
    return { base: base, discount: disc, total: base - disc };
  }
  function repairBatchPlan(items, paidTotal) {
    items = items || [];
    var lines = [], total = 0, i, ln;
    for (i = 0; i < items.length; i++) {
      ln = repairLineNet(items[i]);
      total += ln.total;
      lines.push({ base: ln.base, discount: ln.discount, total: ln.total, paid: 0, rest: ln.total });
    }
    var paid = Math.max(0, num(paidTotal));
    var left = paid, restSum = 0;
    for (i = 0; i < lines.length; i++) {
      var alloc = Math.min(lines[i].total, left);
      left -= alloc;
      lines[i].paid = alloc;
      lines[i].rest = lines[i].total - alloc;
      restSum += lines[i].rest;
    }
    return {
      lines: lines, count: lines.length,
      total: total, paid: paid, rest: restSum,
      change: Math.max(0, paid - total)
    };
  }
  /* 정비 다건 합계 보조 안내 — '총 N대 합산' */
  function repairBatchNote(items) {
    return "총 " + ((items || []).length) + "대 합산";
  }

  /* ---------------------------------------------------------- v85: 판매등록 사이즈·규격 선택
     같은 모델명에 인치수·프레임 사이즈만 다른 재고 행들을 사이즈별로 묶는다.
     모델명(과 입력된 수입사·브랜드)으로 재고관리표 행을 찾고, 사이즈마다 대표 가격·층별 재고를 계산한다. */
  function saleSizeNorm(v) {
    return String(v == null ? "" : v).replace(/\s+/g, " ").trim().toLowerCase();
  }
  /* 모델명(+브랜드 우선)에 맞는 재고 행 — 브랜드가 있으면 그 제조사 행을 먼저, 없으면 모델명만으로 */
  function saleModelRows(rows, model, brand) {
    var mk = saleSizeNorm(model);
    if (!mk) return [];
    var all = rows || [], list = [], i;
    for (i = 0; i < all.length; i++) {
      var r = all[i] || {};
      if (saleSizeNorm(r.모델명) === mk) list.push(r);
    }
    var bk = String(brand == null ? "" : brand).replace(/\s+/g, "").toLowerCase();
    if (bk && list.length) {
      var byBrand = list.filter(function (r) {
        var rb = String(r.제조사 == null ? "" : r.제조사).replace(/\s+/g, "").toLowerCase();
        return !!rb && (rb === bk || rb.indexOf(bk) >= 0 || bk.indexOf(rb) >= 0);
      });
      if (byBrand.length) return byBrand;
    }
    return list;
  }
  /* 사이즈별 묶음 —
     [{ size, key, price(대표 권장가), total, byLoc:{1층…}, row(대표 행), rows:[…] }] 를 재고표 순서대로.
     대표 행은 '재고 있고 가격 있는 행 → 가격 있는 행 → 재고 있는 행 → 첫 행' 순서로 고른다. */
  function saleSizeVariants(rows, deltas, model, brand) {
    var list = saleModelRows(rows, model, brand);
    var map = {}, order = [], i, li;
    for (i = 0; i < list.length; i++) {
      var r = list[i];
      var sz = String(r.사이즈 == null ? "" : r.사이즈).replace(/\s+/g, " ").trim();
      if (!sz) continue;
      var key = saleSizeNorm(sz);
      if (!map[key]) { map[key] = { size: sz, key: key, rows: [], total: 0, byLoc: {}, price: 0, row: null }; order.push(key); }
      var v = map[key];
      v.rows.push(r);
      var s = stockOf(r, deltas && deltas[String(r.__key != null ? r.__key : "")]);
      v.total += s.총재고;
      for (li = 0; li < LOCS.length; li++) { var l = LOCS[li]; v.byLoc[l] = (v.byLoc[l] || 0) + s[l]; }
    }
    var out = [];
    for (var oi = 0; oi < order.length; oi++) {
      var vv = map[order[oi]];
      var rep = null, repWithStock = null, repPrice = null, repPriceStock = null;
      for (i = 0; i < vv.rows.length; i++) {
        var rr = vv.rows[i];
        var rs = stockOf(rr, deltas && deltas[String(rr.__key != null ? rr.__key : "")]);
        var pr = num(rr.권장소비자가격);
        if (!rep) rep = rr;
        if (rs.총재고 > 0 && !repWithStock) repWithStock = rr;
        if (pr > 0 && !repPrice) repPrice = rr;
        if (pr > 0 && rs.총재고 > 0 && !repPriceStock) repPriceStock = rr;
      }
      vv.row = repPriceStock || repPrice || repWithStock || rep;
      vv.price = vv.row ? num(vv.row.권장소비자가격) : 0;
      out.push(vv);
    }
    return out;
  }
  /* 입력한 사이즈·규격 글자에 맞는 사이즈 묶음 — 정확히 같은 것 먼저, 없으면 '사이즈 + 색상'처럼 사이즈로 시작하는 것 */
  function saleSizeMatch(rows, deltas, model, brand, size) {
    var sk = saleSizeNorm(size);
    if (!sk) return null;
    var vs = saleSizeVariants(rows, deltas, model, brand), i;
    for (i = 0; i < vs.length; i++) if (vs[i].key === sk) return vs[i];
    for (i = 0; i < vs.length; i++) if (sk.indexOf(vs[i].key + " ") === 0) return vs[i];
    return null;
  }
  /* 사이즈 묶음 안에서 실제로 차감할 행 — 고른 위치에 재고 있는 행 → 재고 있는 행 → 첫 행 */
  function saleVariantRow(v, deltas, loc) {
    if (!v || !v.rows.length) return null;
    var i, r, s;
    if (loc) {
      for (i = 0; i < v.rows.length; i++) {
        r = v.rows[i]; s = stockOf(r, deltas && deltas[String(r.__key != null ? r.__key : "")]);
        if (s[loc] > 0) return r;
      }
    }
    for (i = 0; i < v.rows.length; i++) {
      r = v.rows[i]; s = stockOf(r, deltas && deltas[String(r.__key != null ? r.__key : "")]);
      if (s.총재고 > 0) return r;
    }
    return v.rows[0];
  }

  /* ---------------------------------------------------------- 검색·정렬 */
  function hay(o, fields) {
    var out = "";
    for (var i = 0; i < fields.length; i++) out += " " + (o[fields[i]] == null ? "" : o[fields[i]]);
    return out.toLowerCase();
  }
  function search(list, q, fields) {
    var tk = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
    if (!tk.length) return list.slice();
    return list.filter(function (o) {
      var h = hay(o, fields);
      for (var i = 0; i < tk.length; i++) if (h.indexOf(tk[i]) < 0) return false;
      return true;
    });
  }
  function cmpText(a, b) {
    return String(a == null ? "" : a).localeCompare(String(b == null ? "" : b), "ko");
  }
  /* 기록 하나의 시각값(ms) — 앱에서 방금 저장한 기록은 _ts, 시트의 타임스탬프는 글자로 들어온다 */
  function stampMs(o) {
    if (!o) return 0;
    if (o._ts) return Number(o._ts) || 0;
    var p = parseStamp(o.타임스탬프);
    return p ? p.ts : 0;
  }
  /* 최신순 비교 — 날짜 내림차순 → 타임스탬프 내림차순 → 시트 맨 아래 행(_row 가 클수록 최근).
     시트는 오름차순(옛날 → 최신)으로 쌓여 새 기록일수록 _row 가 크다(맨 아래에 추가). 이 기기에서 방금 저장한 기록(_row 없음)이 맨 앞. */
  function newestCompare(dateA, recA, dateB, recB) {
    var da = normDate(dateA), db = normDate(dateB);
    if (da !== db) return db.localeCompare(da);
    var sa = stampMs(recA), sb = stampMs(recB);
    if (sa !== sb) return sb - sa;
    var ra = rowOf(recA), rb = rowOf(recB);
    if (ra !== null && rb !== null && ra !== rb) return rb - ra;
    if (ra === null && rb !== null) return -1;
    if (rb === null && ra !== null) return 1;
    return 0;
  }
  function sortList(list, key, f) {
    f = f || {};
    var arr = list.slice();
    var d = function (o) { return normDate(o[f.date]); };
    switch (key) {
      case "old":
        arr.sort(function (a, b) {
          var c = d(a).localeCompare(d(b));
          if (c) return c;
          return stampMs(a) - stampMs(b) || (rowOf(a) || 0) - (rowOf(b) || 0);
        });
        break;
      case "amount":
        arr.sort(function (a, b) { return num(b[f.money]) - num(a[f.money]) || d(b).localeCompare(d(a)); });
        break;
      case "stock":
        arr.sort(function (a, b) { return num(b[f.stock]) - num(a[f.stock]) || cmpText(a[f.name], b[f.name]); });
        break;
      case "price":
        arr.sort(function (a, b) { return num(b[f.money]) - num(a[f.money]) || cmpText(a[f.name], b[f.name]); });
        break;
      case "name":
        arr.sort(function (a, b) { return cmpText(a[f.name], b[f.name]); });
        break;
      case "new":
      default:
        arr.sort(function (a, b) { return newestCompare(a[f.date], a, b[f.date], b); });
    }
    return arr;
  }

  /* ---------------------------------------------------------- 업무리포트 완료 정렬 (v70) */
  /* 진행완료 업무의 기준 날짜 — 완료일이 있으면 완료일, 없으면 마감일 → 시작일 → 날짜 → 등록일 순 */
  function taskSortDate(t) {
    if (!t) return "";
    var keys = ["완료일", "마감일", "시작일", "날짜", "등록일"];
    for (var i = 0; i < keys.length; i++) {
      var d = normDate(t[keys[i]]);
      if (d) return d;
    }
    return "";
  }
  /* 진행완료 업무를 최신순(최신 날짜가 맨 위 → 아래로)으로 정렬한 새 배열을 돌려준다.
     기준 날짜 내림차순 → 날짜가 같거나 비면 타임스탬프 내림차순 → 시트 _row 내림차순(아래 행이 최신)
     → 그래도 같으면 원래 배열의 뒤쪽(최신 행)이 위로. */
  function sortDoneTasks(list) {
    return (list || []).map(function (t, i) { return { t: t, i: i }; }).sort(function (a, b) {
      var da = taskSortDate(a.t), db = taskSortDate(b.t);
      if (da !== db) return db.localeCompare(da);
      var sa = stampMs(a.t), sb = stampMs(b.t);
      if (sa !== sb) return sb - sa;
      var ra = rowOf(a.t), rb = rowOf(b.t);
      if (ra !== null && rb !== null && ra !== rb) return rb - ra;
      if (ra !== null && rb === null) return 1;
      if (rb !== null && ra === null) return -1;
      return b.i - a.i;
    }).map(function (x) { return x.t; });
  }

  /* ---------------------------------------------------------- 재고 */
  function stockOf(row, delta) {
    var o = {}, total = 0;
    for (var i = 0; i < LOCS.length; i++) {
      var l = LOCS[i];
      var v = Math.max(0, num(row[l]) + (delta && delta[l] ? delta[l] : 0));
      o[l] = v;
      total += v;
    }
    o.총재고 = total;
    return o;
  }
  function stockSummary(inv, deltas) {
    var byLoc = {}, byCat = {}, total = 0;
    LOCS.forEach(function (l) { byLoc[l] = 0; });
    for (var i = 0; i < inv.length; i++) {
      var row = inv[i];
      var s = stockOf(row, deltas && deltas[String(row.__key != null ? row.__key : i)]);
      total += s.총재고;
      LOCS.forEach(function (l) { byLoc[l] += s[l]; });
      var c = row.카테고리 || "기타";
      byCat[c] = (byCat[c] || 0) + s.총재고;
    }
    return { total: total, byLoc: byLoc, byCat: byCat, models: inv.length };
  }

  /* v53: 시트가 재고 조정을 받아 준 뒤의 새 기준값과 남은 조정을 계산한다.
     row   = 앱이 보고 있던 재고 행 (아직 시트에 쓰기 전의 값)
     sent  = 방금 시트에 쓴 층별 수량 {1층:…, …}
     delta = 지금 앱에 남아 있는 조정 (보내는 사이에 더 눌렀으면 그 변화까지 들어 있다)
     → 시트에 쓴 sent 를 새 기준으로 삼고, 그보다 더 바뀐 만큼만 delta 로 남긴다.
     (예전에는 쓴 뒤에도 delta 를 그대로 두어, 시트를 새로 받을 때마다 같은 조정이 한 번 더 얹혔다) */
  function stockAfterPush(row, sent, delta) {
    var base = {}, left = {}, hasLeft = false, total = 0;
    var now = delta ? stockOf(row, delta) : null;
    for (var i = 0; i < LOCS.length; i++) {
      var l = LOCS[i];
      var v = (sent && sent[l] !== undefined) ? num(sent[l]) : num(row[l]);
      base[l] = v;
      total += v;
      if (now) {
        var d = now[l] - v;
        if (d) { left[l] = d; hasLeft = true; }
      }
    }
    return { row: base, total: total, delta: hasLeft ? left : null };
  }
  /* v53: 시트에서 재고를 새로 받은 뒤, 아직 시트에 못 올린 조정(delta)을 새 시트 값과 대조한다.
       "done"     = 시트 값이 이미 조정 결과와 같다 → 반영된 것, 조정을 비운다
       "keep"     = 시트 값이 그대로다 → 아직 못 올라간 조정, 그대로 둔다
       "conflict" = 시트 값이 전과도 조정 결과와도 다르다(시트에서 직접 고쳤거나 다른 기기가 먼저 바꿈)
                    → 시트 값을 기준으로 되돌린다(조정을 비운다)
       "gone"     = 새 시트에 그 행이 없다 */
  function stockDeltaState(oldRow, newRow, delta) {
    if (!newRow) return "gone";
    if (!delta || !Object.keys(delta).length) return "done";
    var target = stockOf(oldRow || newRow, delta);
    var sameTarget = true, sameBase = true;
    for (var i = 0; i < LOCS.length; i++) {
      var l = LOCS[i];
      var nv = num(newRow[l]);
      if (nv !== target[l]) sameTarget = false;
      if (oldRow && nv !== num(oldRow[l])) sameBase = false;
    }
    if (sameTarget) return "done";
    if (sameBase) return "keep";
    return "conflict";
  }

  /* v57: 재고조정 표 정렬 — 기본 '종류·이름순'(상품분류 → 제조사 → 모델명 → 색상 → 사이즈),
     그 밖에 '이름순'(모델명 우선) · '재고순'(총재고 많은 순) · '가격순'(소비자가 높은 순).
     색상·사이즈는 글자로, 숫자로만 된 값(380·440·26…)은 숫자 크기로 비교한다. */
  var STOCK_SORTS = ["kind", "name", "stock", "price"];
  function stockTxt(v) { return String(v == null ? "" : v).trim(); }
  function stockVarNum(v) { return /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : null; }
  function stockVarCmp(a, b) {
    var sa = stockTxt(a), sb = stockTxt(b);
    if (sa === sb) return 0;
    var na = stockVarNum(sa), nb = stockVarNum(sb);
    if (na !== null && nb !== null) return na - nb;
    return cmpText(sa, sb);
  }
  /* v111: 자연 숫자 비교 — 자연 정렬용 키(stockNatKey)에서 전각/대소문자/공백을 무시하고,
     숫자 덩어리는 값 크기대로(9 < 18 < 20 · R14 < R16) 비교한다.
     · '700C 아팔란치아 R16' → '700c아팔란치아r16' = '700C 아팔란치아R16' (공백 무시)
     · 숫자와 숫자 사이의 공백('레이다 6 105')은 '|' 로 남겨 6 과 105 가 6105 로 합쳐지지 않게 한다 */
  function stockNatKey(s) {
    var t = String(s == null ? "" : s);
    if (t.normalize) { try { t = t.normalize("NFKC"); } catch (e) { } }
    t = t.toLowerCase();
    t = t.replace(/(\d)\s+(?=\d)/g, "$1|");
    return t.replace(/\s+/g, "");
  }
  function stockNatCmp(a, b) {
    var sa = stockNatKey(a), sb = stockNatKey(b);
    if (sa === sb) return 0;
    var ra = sa.match(/\d+|\D+/g) || [], rb = sb.match(/\d+|\D+/g) || [];
    var n = Math.max(ra.length, rb.length);
    for (var i = 0; i < n; i++) {
      var xa = ra[i], xb = rb[i];
      if (xa === undefined) return -1;
      if (xb === undefined) return 1;
      var da = /^\d/.test(xa), db = /^\d/.test(xb);
      if (da && db) {
        var na = parseFloat(xa), nb = parseFloat(xb);
        if (na !== nb) return na - nb;
        if (xa.length !== xb.length) return xa.length - xb.length;
      } else {
        var tc = cmpText(xa, xb);
        if (tc) return tc;
      }
    }
    return 0;
  }
  /* v111: 같은 모델 안 행 정렬 — 사이즈(숫자 크기 · XS<S<M<L<XL) → 색상 → 연식(자연 숫자) 순.
     'XS 440' · 'L(530)' · '27.5(M)' · '440' 가 모두 같은 규칙으로 정렬된다. */
  var STOCK_SIZE_RANK = { xxs: -2, xs: -1, s: 0, m: 1, l: 2, xl: 3, xxl: 4, xxxl: 5 };
  function stockSizeRank(sz) {
    var s = stockGroupNorm(sz);
    if (!s) return null;
    var m = /^(\d+(?:\.\d+)?)/.exec(s);
    if (m) return { k: 0, v: parseFloat(m[1]) };
    var w = (/^([a-z]+)/.exec(s) || [""])[0];
    if (Object.prototype.hasOwnProperty.call(STOCK_SIZE_RANK, w)) return { k: 1, v: STOCK_SIZE_RANK[w] };
    return { k: 2, s: s };
  }
  function stockSizeCmp(a, b) {
    var ra = stockSizeRank(a), rb = stockSizeRank(b);
    if (!ra && !rb) return 0;
    if (!ra) return 1; /* 빈 사이즈는 뒤로 */
    if (!rb) return -1;
    if (ra.k !== rb.k) return ra.k - rb.k;
    if (ra.k === 2) return stockNatCmp(ra.s, rb.s);
    return ra.v - rb.v;
  }
  function stockYearCmp(a, b) {
    var sa = stockGroupNorm(a), sb = stockGroupNorm(b);
    if (!sa && !sb) return 0;
    if (!sa) return 1; /* 빈 연식은 뒤로 */
    if (!sb) return -1;
    return stockNatCmp(a, b);
  }
  /* 종류(상품분류) → 제조사 → 모델명(자연 숫자) → 사이즈 → 색상 → 연식 — 분류가 빈 상품은 맨 뒤로 */
  function stockKindCmp(a, b) {
    var ca = stockTxt(a.카테고리), cb = stockTxt(b.카테고리);
    if (ca !== cb) {
      if (!ca) return 1;
      if (!cb) return -1;
      var cc = cmpText(ca, cb); if (cc) return cc;
    }
    var c = cmpText(stockGroupNorm(a.제조사), stockGroupNorm(b.제조사)); if (c) return c;
    c = stockNatCmp(a.모델명, b.모델명); if (c) return c;
    c = stockSizeCmp(a.사이즈, b.사이즈); if (c) return c;
    c = cmpText(stockGroupNorm(a.색상), stockGroupNorm(b.색상)); if (c) return c;
    c = stockYearCmp(a.연식, b.연식); if (c) return c;
    var ra = rowOf(a), rb = rowOf(b);
    if (ra !== null && rb !== null && ra !== rb) return ra - rb;
    return cmpText(stockTxt(a.__key), stockTxt(b.__key));
  }
  function stockSort(list, mode, deltas) {
    var arr = (list || []).slice();
    var d = deltas || {};
    function total(o) { return stockOf(o, d[String(o.__key != null ? o.__key : "")]).총재고; }
    if (mode === "name") {
      arr.sort(function (a, b) {
        var c = stockNatCmp(a.모델명, b.모델명); if (c) return c;
        c = stockSizeCmp(a.사이즈, b.사이즈); if (c) return c;
        c = cmpText(stockGroupNorm(a.색상), stockGroupNorm(b.색상)); if (c) return c;
        c = stockYearCmp(a.연식, b.연식); if (c) return c;
        c = cmpText(stockGroupNorm(a.제조사), stockGroupNorm(b.제조사)); if (c) return c;
        return stockKindCmp(a, b);
      });
    } else if (mode === "stock") {
      arr.sort(function (a, b) { return total(b) - total(a) || stockKindCmp(a, b); });
    } else if (mode === "price") {
      arr.sort(function (a, b) { return num(b.권장소비자가격) - num(a.권장소비자가격) || stockKindCmp(a, b); });
    } else {
      arr.sort(stockKindCmp);
    }
    return arr;
  }

  /* v73: 휠 인치수 판별 — 판매상담 앱 v64(GAS v14)의 attachWheels_ 와 같은 규칙.
     1) 사이즈 칸: '27.5(17)' → 27.5 · '29(40)' → 29 · '700c(490)' → 700C · '20"' → 20
        괄호 안 프레임 사이즈(17·440)는 지우고 봅니다. 프레임 사이즈(440·480·M) · 기어 단수(12단·24단) ·
        연식(24년)은 인치가 아닙니다.
     2) 모델명: 숫자 뒤에 " · 인치 · inch 가 붙은 것만 ('700C 아팔란치아R14' → 700C · '벤츄라 29"' → 29)
        R16 · 14D · 자비스 18 같은 모델 번호는 인치가 아닙니다.
     3) 같은 모델의 다른 행에서 확인된 인치 (브랜드+모델 → 모델명만 순서)
     4) 카테고리 기본값: 로드 · 픽시 · 하이브리드 → 700C
     그래도 모르면 빈 값 — 인치 칩에 나오지 않습니다. */
  var WHEEL_ORDER = ["12", "14", "16", "18", "20", "22", "24", "26", "27.5", "29", "650B", "700C"];
  /* v121: 재고조정 인치 칩 순서 — 클린쳐타이어·폴드타이어와 같은 큰 → 작은 순서.
     700C → 29 → 27.5 → (650B) → 26 → 24 → 22 → 20 → 18 → 16 → 14 → 12, 그 밖의 인치는 뒤쪽에 숫자 내림차순 */
  var WHEEL_ORDER_DESC = ["700C", "29", "27.5", "650B", "26", "24", "22", "20", "18", "16", "14", "12"];
  function wheelFromSize(sizeStr) {
    var s = String(sizeStr == null ? "" : sizeStr).toLowerCase().replace(/[″＂]/g, "\"").replace(/\s+/g, " ").trim();
    if (!s) return "";
    if (/700\s*c/.test(s)) return "700C";
    if (/650\s*b/.test(s)) return "650B";
    var t = s.replace(/\([^)]*\)/g, " ");
    if (/(^|[^\d.])27\.5(?![\d])/.test(t)) return "27.5";
    var m = t.match(/(^|[^\d.])(12|14|16|18|20|22|24|26|29)(?![\d.]|\s*(?:단|년))/);
    return m ? m[2] : "";
  }
  function wheelFromModel(modelStr) {
    var s = String(modelStr == null ? "" : modelStr).toLowerCase().replace(/[″＂]/g, "\"");
    if (!s) return "";
    if (/700\s*c/.test(s)) return "700C";
    if (/650\s*b/.test(s)) return "650B";
    if (/(^|[^\d.])27\.5(?![\d])/.test(s)) return "27.5";
    var m = s.match(/(^|[^\d.])(12|14|16|18|20|22|24|26|29)\s*(?:"|인치|inch)/);
    return m ? m[2] : "";
  }
  function wheelDefault(catStr) {
    var c = String(catStr == null ? "" : catStr).trim();
    if (c === "로드" || c === "픽시" || c.indexOf("하이브리") === 0) return "700C";
    return "";
  }
  function wheelInch(row) {
    if (!row) return "";
    return wheelFromSize(row.사이즈) || wheelFromModel(row.모델명) || wheelDefault(row.카테고리);
  }
  function wheelKey(row, i) {
    if (row && row.__key != null) return String(row.__key);
    if (row && row.__i != null) return String(row.__i);
    return i == null ? "" : String(i);
  }
  /* 재고 행 전체의 인치 지도 {행키: 인치} — 같은 모델의 다른 행에서 확인된 인치까지 채운다 */
  function stockWheelMap(rows) {
    var list = rows || [];
    var byBM = {}, byM = {}, out = {}, i;
    function nrm(v) { return String(v == null ? "" : v).toLowerCase().replace(/\s+/g, ""); }
    function bump(map, k, w) {
      if (!k) return;
      if (!map[k]) map[k] = {};
      map[k][w] = (map[k][w] || 0) + 1;
    }
    function top(map, k) {
      var m = map[k];
      if (!m) return "";
      var best = "", n = 0;
      for (var w in m) {
        if (Object.prototype.hasOwnProperty.call(m, w) && m[w] > n) { best = w; n = m[w]; }
      }
      return best;
    }
    for (i = 0; i < list.length; i++) {
      var r = list[i] || {};
      var w = wheelInch(r);
      out[wheelKey(r, i)] = w;
      if (w) {
        bump(byBM, nrm(r.제조사) + "|" + nrm(r.모델명), w);
        bump(byM, nrm(r.모델명), w);
      }
    }
    for (i = 0; i < list.length; i++) {
      var row = list[i] || {};
      var k = wheelKey(row, i);
      if (out[k]) continue;
      out[k] = top(byBM, nrm(row.제조사) + "|" + nrm(row.모델명)) || top(byM, nrm(row.모델명)) || "";
    }
    return out;
  }
  function wheelRank(inch) {
    var i = WHEEL_ORDER.indexOf(String(inch == null ? "" : inch));
    return i < 0 ? WHEEL_ORDER.length : i;
  }
  /* v121: 인치 키를 큰 → 작은 순서(700C → 29 → 27.5 → 650B → 26 … → 14 → 12 → 그 외 숫자 내림차순)로 정렬하고 중복·빈 값을 뺀다 */
  function sortInchKeys(list) {
    return uniq((list || []).map(function (x) { return String(x == null ? "" : x); }))
      .sort(function (a, b) {
        if (a === "") return 1;
        if (b === "") return -1;
        var ia = WHEEL_ORDER_DESC.indexOf(a), ib = WHEEL_ORDER_DESC.indexOf(b);
        if (ia >= 0 || ib >= 0) { if (ia < 0) return 1; if (ib < 0) return -1; return ia - ib; }
        var na = Number(a), nb = Number(b);
        if (a !== "" && b !== "" && isFinite(na) && isFinite(nb)) return nb - na;
        return cmpText(b, a);
      });
  }
  function inchLabel(inch) {
    var w = String(inch == null ? "" : inch);
    if (!w) return "";
    return (w === "700C" || w === "650B") ? w : w + "인치";
  }
  /* v121: 화면 표시용 표기 통일 — 원본 시트 데이터는 건드리지 않고 '보여 줄 때만' 바꾼다.
     · 모델명의 700c → 700C (대소문자 무시 · 숫자/영문에 붙은 1700c 같은 것은 그대로)
     · 사이즈의 단독 소문자 xs/s/m/l/xl/xxs → 대문자 (괄호·슬래시 안 토큰도: 27.5(340xs) → 27.5(340XS))
     · 사이즈 글자 + 공백 + 숫자('XS 440' · 'M 400' · 'L  44') → 'XS(440)' · 'M(400)' · 'L(44)' 로 통일 */
  function displayModel(v) {
    var s = String(v == null ? "" : v);
    if (!s) return "";
    return s.replace(/(^|[^0-9A-Za-z])700\s*c(?![A-Za-z])/gi, function (m, pre) { return pre + "700C"; });
  }
  function displaySize(v) {
    var s = String(v == null ? "" : v);
    if (!s) return "";
    s = displayModel(s);
    s = s.replace(/[A-Za-z]+/g, function (t) {
      var u = t.toUpperCase();
      return (u === "XXS" || u === "XS" || u === "XL" || u === "S" || u === "M" || u === "L") ? u : t;
    });
    s = s.replace(/(^|[^A-Za-z0-9])(XXS|XS|XL|S|M|L)[ \t]+(\d+)(?![0-9])/g, "$1$2($3)");
    return s;
  }
  /* 인치별 보유 현황 — 모델 수(models)와 보유 대수(units, 조정 반영·총재고>0)를 작은 인치부터 */
  function stockInchSummary(rows, deltas) {
    var list = rows || [];
    var map = stockWheelMap(list);
    var acc = {}, i;
    for (i = 0; i < list.length; i++) {
      var r = list[i] || {};
      var k = wheelKey(r, i);
      var w = map[k] || "";
      if (!w) continue;
      var s = stockOf(r, deltas && deltas[k]);
      if (!s.총재고) continue;
      if (!acc[w]) acc[w] = { inch: w, label: inchLabel(w), models: 0, units: 0 };
      acc[w].models += 1;
      acc[w].units += s.총재고;
    }
    return sortInchKeys(Object.keys(acc)).map(function (x) { return acc[x]; });
  }

  /* ---------------------------------------------------------- v87: 재고조정 같은 브랜드·모델명 그룹화
     재고 목록(정렬된 순서)을 같은 제조사(수입사·브랜드) + 모델명끼리 한 묶음으로 모은다.
     v111: 그룹 키는 전각/하이픈 변형을 정규화(NFKC · 대시 통일)하고 모든 공백을 지운 뒤 영문 소문자로 만든다
       → '700C 아팔란치아 R16' = '700C 아팔란치아R16', '700C xrs 14' = '700C XRS14'.
     — 대표 표기(brand·model)는 그룹 안에서 가장 많이 쓴 원래 표기(같으면 더 짧고 먼저 나온 것)를 그대로 보여 준다.
     — 그룹 순서는 정렬 목록에서 처음 나온 자리, 그룹 안 행 순서는 원래 정렬 순서 그대로.
     — 각 그룹: 총 N대(total) · 층별 합산(byLoc) · 사이즈·규격 종류(sizes, sizeCount). */
  function stockGroupNorm(v) {
    var s = String(v == null ? "" : v);
    if (s.normalize) { try { s = s.normalize("NFKC"); } catch (e) { } }
    s = s.replace(/[\u2010-\u2015\u2212\uFE58\uFE63\uFF0D]/g, "-");
    return s.replace(/\s+/g, "").toLowerCase();
  }
  /* v112: 시리즈(패밀리) 묶음 — 세부 모델명(R14·R16·디스크 6 105 …)이 아니라
     앞의 휠사이즈 접두사(700C · 29 · 27.5 · 26 · 24 · 22 · 20 · 18 · 16 · 14 · 12)를 건너뛰고
     첫 번째 한글/영문 모델 시리즈 단어만 뽑는다.
     · '700C 아팔란치아 R14' · '700C 아팔란치아R16' → '아팔란치아'
     · '700C xrs 14' · '700C XRS16' → 'XRS' · '인피자 이노사이클 9' → '인피자'
     · '자비스 14D' → '자비스' · '레이다 디스크 8 울테그라' → '레이다'
     영문 시리즈는 대문자로 보여 주고(키는 stockGroupNorm 이 소문자로 통일), 뽑을 글자가 없으면 첫 토막을 그대로 쓴다. */
  function stockSeriesName(model) {
    var s = String(model == null ? "" : model);
    if (s.normalize) { try { s = s.normalize("NFKC"); } catch (e) { } }
    s = s.replace(/\s+/g, " ").trim();
    if (!s) return "";
    /* v114 ② 괄호 꼬리 제거 — '도피오(J)' · '도피오(m)' · '리즈(L)' · '탑키드 F (J) (폴딩)' → 괄호 안을 뺀 앞 단어로 묶는다. 괄호뿐이면 원문 그대로 쓴다. */
    var noParen = s.replace(/\([^)]*\)/g, " ").replace(/\s+/g, " ").trim();
    if (!noParen) noParen = s.replace(/[()]/g, " ").replace(/\s+/g, " ").trim();
    if (noParen) s = noParen;
    /* v114 ① 한글↔영문·숫자 경계 자동 분리 — '스팅거SF' → '스팅거 SF' · '캡틴GS' → '캡틴 GS' · '태풍GS' → '태풍 GS' · '힐라리스D7' → '힐라리스 D7'
       → 붙여 쓴 등급 꼬리(SF·GS·DX·D·V2000 …)가 떨어져 나가 같은 시리즈로 묶인다. */
    s = s.replace(/([가-힣])([A-Za-z0-9])/g, "$1 $2").replace(/([A-Za-z0-9])([가-힣])/g, "$1 $2");
    var toks = s.split(" "), i = 0;
    var wheelRe = /^(?:700c|650b|29|27\.5|27|26|24|22|20|18|16|14|12)(?:인치|["″]|cm)?(?:\([^)]*\))?$/i;
    while (i < toks.length - 1 && wheelRe.test(toks[i])) i++;
    var tok = String(toks[i] || "").split("(")[0].trim();
    /* 한 토막에 붙은 등급 꼬리(숫자를 포함한 꼬리: R16 · 16 · 14D …)는 떼고 글자 부분만 남긴다 — '아팔란치아R16'→'아팔란치아' · 'XRS16'→'XRS' · '로드A' 는 그대로 */
    var lead = tok.replace(/[A-Za-z]*\d[\dA-Za-z\-]*$/, "");
    if (!lead) lead = tok;
    var word;
    if (/^[가-힣A-Za-z]+$/.test(lead)) word = lead;
    else {
      var m = /^([가-힣]+|[A-Za-z]+)/.exec(lead);
      word = m ? m[1] : ((/[가-힣]+|[A-Za-z]+/.exec(lead) || [lead])[0] || lead);
    }
    if (/^[A-Za-z]+$/.test(word)) return word.toUpperCase();
    return word;
  }
  function stockGroupKey(r, brandCtx) {
    var br = stockRowBrand(r, brandCtx);
    return stockGroupNorm(br.brand) + "|" + stockGroupNorm(stockSeriesName(r && r.모델명));
  }
  /* v122: 제조사 빈 칸 자동 추론 — 재고관리표의 제조사 칸이 비어 있거나 '-'(– · —) 인 줄
     (예: '페이스 P6100 12단 29"' L 440 · 2대)은 같은 시리즈(또는 같은 모델명)를 가진
     다른 줄들의 제조사가 전체 재고에서 딱 1곳일 때만 그 제조사를 빌려 와 같은 그룹으로 묶는다.
     · 2곳 이상이면(수입사가 엇갈리면) 추측하지 않고 빈 제조사 그대로 둔다.
     · 원본 시트·행 값은 절대 건드리지 않고 그룹 키·표시에만 쓴다.
     · 기준이 되는 제조사는 제조사가 적힌 줄들에서만 모은다. */
  function stockBrandBlank(r) {
    if (!r) return true;
    var b = stockTxt(r.제조사);
    return !b || b === "-" || b === "–" || b === "—";
  }
  function stockBrandInfer(rows) {
    var list = rows || [], bySeries = {}, byModel = {}, i;
    function bump(map, k, b) {
      if (!k || !b) return;
      if (!map[k]) map[k] = {};
      map[k][b] = (map[k][b] || 0) + 1;
    }
    function only(m) {
      if (!m) return "";
      var ks = Object.keys(m);
      return ks.length === 1 ? ks[0] : "";
    }
    for (i = 0; i < list.length; i++) {
      var r = list[i] || {};
      if (stockBrandBlank(r)) continue; /* 기준은 제조사가 적힌 줄만 */
      var b = stockTxt(r.제조사).replace(/\s+/g, " ");
      bump(bySeries, stockGroupNorm(stockSeriesName(r.모델명)), b);
      bump(byModel, stockGroupNorm(r.모델명), b);
    }
    var series = {}, model = {};
    Object.keys(bySeries).forEach(function (k) { var b = only(bySeries[k]); if (b) series[k] = b; });
    Object.keys(byModel).forEach(function (k) { var b = only(byModel[k]); if (b) model[k] = b; });
    return { series: series, model: model };
  }
  /* 이 줄의 제조사 — 적혀 있으면 그대로, 비어 있으면 추론값(있을 때만). inferred = 추론임을 표시 */
  function stockRowBrand(r, brandCtx) {
    var raw = stockTxt(r && r.제조사).replace(/\s+/g, " ");
    if (!stockBrandBlank(r)) return { brand: raw, inferred: false };
    if (!brandCtx) return { brand: "", inferred: false };
    var sk = stockGroupNorm(stockSeriesName(r && r.모델명));
    var b = (brandCtx.series && brandCtx.series[sk]) || "";
    if (!b) b = (brandCtx.model && brandCtx.model[stockGroupNorm(r && r.모델명)]) || "";
    return b ? { brand: b, inferred: true } : { brand: "", inferred: false };
  }
  function stockPickDisplay(counts) {
    var best = "", bestN = -1;
    for (var k in counts) {
      if (!Object.prototype.hasOwnProperty.call(counts, k)) continue;
      var n = counts[k];
      if (n > bestN || (n === bestN && k.length < best.length)) { best = k; bestN = n; }
    }
    return best;
  }
  function stockGroups(list, deltas, brandCtx) {
    var rows = list || [], out = [], map = {}, i, li;
    var bctx = brandCtx || stockBrandInfer(rows);
    for (i = 0; i < rows.length; i++) {
      var r = rows[i] || {};
      var k = (r.__key != null) ? String(r.__key) : String(i);
      var gk = stockGroupKey(r, bctx);
      var rb = stockRowBrand(r, bctx);
      var g = map[gk];
      if (!g) {
        g = {
          key: gk, brand: "", model: "", series: "", rows: [],
          total: 0, byLoc: {}, sizes: [], sizeKeys: [], sizeCount: 0, _brands: {}, _series: {}, _pos: i, _inferred: false
        };
        for (li = 0; li < LOCS.length; li++) g.byLoc[LOCS[li]] = 0;
        map[gk] = g; out.push(g);
      }
      g.rows.push(r);
      if (i < g._pos) g._pos = i;
      if (rb.inferred) g._inferred = true;
      var s = stockOf(r, deltas && deltas[k]);
      g.total += s.총재고;
      for (li = 0; li < LOCS.length; li++) g.byLoc[LOCS[li]] += s[LOCS[li]];
      var sz = stockTxt(r.사이즈), sk = stockGroupNorm(sz);
      if (sk && g.sizeKeys.indexOf(sk) < 0) { g.sizeKeys.push(sk); g.sizes.push(sz); }
      var bd = rb.brand, sd = stockSeriesName(r.모델명);
      g._brands[bd] = (g._brands[bd] || 0) + 1;
      g._series[sd] = (g._series[sd] || 0) + 1;
    }
    /* v122: 제조사 빈 칸을 추론해 합친 그룹은 원래 줄이 목록 맨 끝(빈 분류·빈 제조사)에 있어도
       같은 제조사의 다른 줄 자리에 놓이도록 그룹 순서를 첫 등장 위치(_pos 최소)로 정한다. */
    out.sort(function (a, b) { return a._pos - b._pos; });
    function rowCmp(a, b) {
      var c = stockNatCmp(a.모델명, b.모델명); if (c) return c;
      c = stockSizeCmp(a.사이즈, b.사이즈); if (c) return c;
      c = cmpText(stockGroupNorm(a.색상), stockGroupNorm(b.색상)); if (c) return c;
      return stockYearCmp(a.연식, b.연식);
    }
    for (i = 0; i < out.length; i++) {
      var gg = out[i];
      if (gg._inferred) gg.rows.sort(rowCmp); /* 추론해 합친 줄은 같은 그룹 안 모델·사이즈 자리에 정렬 */
      gg.brand = stockPickDisplay(gg._brands);
      gg.series = stockPickDisplay(gg._series);
      gg.model = gg.series;
      delete gg._brands; delete gg._series; delete gg._pos; delete gg._inferred;
      gg.sizeCount = gg.sizes.length || (gg.rows.length ? 1 : 0);
    }
    return out;
  }
  /* 그룹 머리줄 층별 요약 — 0인 층은 뺀다: '1층 3 · 복층 1 · 2층조립 2' */
  function stockGroupLocText(byLoc) {
    var parts = [];
    for (var i = 0; i < LOCS.length; i++) {
      var l = LOCS[i], n = num(byLoc && byLoc[l]);
      if (n) parts.push(l + " " + comma(n));
    }
    return parts.join(" · ");
  }

  /* ---------------------------------------------------------- v97 타이어 재고
     완성차 재고(재고관리표 ver2)와 완전히 분리한 '타이어재고' 목록의 순수 계산.
     브랜드 · 규격 · 수량 · 메모 4칸. 부족 기준은 타이어마다 t.min(0~999)으로 따로 정하고,
     설정하지 않으면 기본 최소 5개(TIRE_MIN_DEFAULT). 0이면 부족 알림을 끈다. */
  var TIRE_MIN_DEFAULT = 5;
  /* v97 까지 쓰던 빈 기본 씨앗 규격 10개 — v98 부터는 시트 실사 55종을 씨앗으로 쓰고,
     이 옛 씨앗만 남은 기기(localStorage)를 새 목록으로 갈아 끼울 때만 알아본다. */
  var TIRE_OLD_SEED_SIZES = ["16", "18", "20", "22", "24", "26", "27.5", "700×25C", "700×28C", "700×38C"];
  /* v97: 자주 쓰는 브랜드 칩 (자유 입력도 그대로 가능) */
  var TIRE_BRAND_CHIPS = ["슈발베", "켄다", "CST", "콘티넨탈", "맥시스"];
  /* v110: 폴드타이어 추가·수정 모달의 빠른 브랜드 칩 (실사 33종에 있는 브랜드 중심) */
  var FOLD_BRAND_CHIPS = ["슈발베", "켄다", "비토리아", "맥시스", "미쉐린"];
  /* v98: 시트 '타이어재고' 실사 55종 · 총 274개 (2026-12-26 · 시트 타이어재고!A2:D56 그대로) — [브랜드, 규격, 수량, 메모] */
  var TIRE_SEED = [
    ["켄다", "700×25", 23, "4층"],
    ["식슬릭", "700×25", 7, ""],
    ["비토리아", "700×25", 5, "자피로"],
    ["텐비", "700×28", 5, ""],
    ["이노바", "700×28", 1, ""],
    ["DSI", "29×2.1", 8, ""],
    ["텐비", "29×2.1", 4, ""],
    ["듀로", "29×2.1", 1, ""],
    ["텐비", "27.5×2.1", 16, ""],
    ["슈발베", "27.5×2.1", 4, "라피드랍"],
    ["표준", "27×1 1/4", 1, "원문: 27 1 4/1"],
    ["DSI", "26×2.1", 8, ""],
    ["미쉐린", "26×2.1", 5, "컨트리레이서"],
    ["에리슨", "26×2.1", 3, "마운틴본즈"],
    ["스윗스킨", "26×2.1", 2, ""],
    ["스윗스킨", "26×2.0", 2, ""],
    ["텐비", "26×1.95", 3, ""],
    ["켄다", "26×1.95", 1, "e (전기자전거)"],
    ["켄다", "26×1.95", 1, ""],
    ["벨로웍스", "26×1.75", 2, ""],
    ["맥시스", "26×1.75", 1, ""],
    ["켄다", "26×1.5", 2, ""],
    ["벨로웍스", "26×1.5", 1, ""],
    ["표준", "26×1 3/8", 2, "원문: 26 1 8/3"],
    ["켄다", "26×1.26", 48, "화이트 (1.25 확인)"],
    ["벨로또", "26×1.25", 4, ""],
    ["켄다", "26×1.25", 3, ""],
    ["켄다", "24×2.125", 2, ""],
    ["차오양", "24×1.95", 17, "원문: 차오향"],
    ["켄다", "24×1.5", 2, ""],
    ["켄다", "24×1 3/8", 6, "휠체어 · 원문: 24 1 8/3"],
    ["켄다", "24×1", 3, ""],
    ["텐비", "22×1.95", 10, ""],
    ["켄다", "20×4.0", 5, ""],
    ["에리슨", "20×4.0", 1, "원문: 애리슨"],
    ["텐비", "20×2.4", 2, ""],
    ["켄다", "20×2.4", 1, ""],
    ["텐비", "20×2.125", 6, ""],
    ["텐비", "20×1.95", 13, ""],
    ["이노바", "20×1.95", 4, ""],
    ["삼천리", "20×1.95", 2, ""],
    ["스왈로", "20×1.95", 2, ""],
    ["텐비", "20×1.75", 7, ""],
    ["켄다", "20×1.5", 4, ""],
    ["벨로또", "20×1.5", 1, ""],
    ["생활차", "20×1 3/8", 5, "원문: 20 1 8/3"],
    ["삼천리", "20×1 3/8", 1, "원문: 20 1 8/3"],
    ["켄다", "20×1.35", 2, ""],
    ["삼천리", "16×2.0", 2, ""],
    ["켄다", "16×1.95", 1, ""],
    ["스왈로", "14×1.75", 3, ""],
    ["CST", "14×2.125", 1, ""],
    ["동양", "14×1.75", 1, ""],
    ["??", "12×1/2×2 1/4", 6, "브랜드 미확인 · 원문: 12 2/1 X 2 4/1"],
    ["CST", "10×2.5", 1, ""]
  ];
  /* v98: 실사 55종 씨앗값 — 시트에서 타이어재고(tires)를 아직 받지 못했을 때 바로 쓰는 목록 */
  function tireSeed() {
    return TIRE_SEED.map(function (r, i) {
      return { __key: "ts" + (i + 1), 브랜드: r[0], 규격: r[1], 수량: r[2], 메모: r[3] };
    });
  }
  /* v110: 시트 '폴드타이어' 실사 33종 · 총 100개 (2026-12-28 · 사용자 실사 31줄을 33행으로 정규화 —
     일반/고급 2건은 각 행으로 분리, 수량 생략 = 1개, 700x25c→700×25 · 2.10→2.1 · 2.80→2.8 · Dsi→DSI · x→×).
     [브랜드, 규격, 수량, 메모] — 700C → 29 → 27.5 → 26 인치 큰 순 · 브랜드 이름순 · 규격 자연 숫자순 · 메모 순. */
  var FOLD_TIRE_SEED = [
    ["비토리아", "700×25", 3, "렐리"],
    ["비토리아", "700×25", 2, "제피로 프로"],
    ["슈발베", "700×25", 2, "프로1"],
    ["에리슨", "700×25", 6, ""],
    ["질러", "700×25", 13, ""],
    ["슈발베", "29×2.1", 5, "레피드롭"],
    ["슈발베", "29×2.1", 7, "로켓론 고급"],
    ["슈발베", "29×2.1", 5, "로켓론 일반"],
    ["슈발베", "29×2.25", 1, "로켓론"],
    ["이노바프로", "29×1.75", 3, ""],
    ["DSI", "29×2.1", 7, ""],
    ["맥시스", "27.5×2.1", 2, "프리플로우"],
    ["미쉐린", "27.5×2.1", 1, "레이서"],
    ["비토리아", "27.5×2.1", 2, "xc-tral"],
    ["슈발베", "27.5×2.1", 7, "레이싱랄프 고급"],
    ["슈발베", "27.5×2.1", 1, "레이싱랄프 일반"],
    ["슈발베", "27.5×2.1", 2, "레피드롭"],
    ["슈발베", "27.5×2.1", 1, "로켓론"],
    ["슈발베", "27.5×2.8", 1, ""],
    ["이노바", "27.5×1.75", 1, ""],
    ["이노바프로", "27.5×1.75", 7, ""],
    ["켄다", "27.5×2.1", 1, "스몰블록"],
    ["켄다", "27.5×2.35", 1, "네베갈"],
    ["맥시스", "26×1.25", 2, "데토네이토르"],
    ["맥시스", "26×1.5", 1, "데토네이토르"],
    ["맥시스", "26×1.95", 2, "라이트310"],
    ["슈발베", "26×2.1", 3, "레이싱랄프"],
    ["차오양", "26×2.1", 1, ""],
    ["켄다", "26×2.35", 1, "네베갈"],
    ["파나소닉", "26×2.1", 1, ""],
    ["허친슨", "26×2.1", 1, "코브라"],
    ["DSI", "26×2.1", 1, ""],
    ["VEE", "26×1.75", 6, ""]
  ];
  /* v110: 폴드타이어 씨앗값 — 시트 '폴드타이어'(foldTires)를 아직 받지 못했을 때 바로 쓰는 33종 · 100개.
     각 레코드에 _fold: 1 을 붙여 클린쳐타이어(S.tires)와 저장·시트 대기열에서 섞이지 않게 한다. */
  function foldTireSeed() {
    return FOLD_TIRE_SEED.map(function (r, i) {
      return { __key: "ft" + (i + 1), 브랜드: r[0], 규격: r[1], 수량: r[2], 메모: r[3], _fold: 1 };
    });
  }
  /* v98: v97 의 빈 기본 씨앗 10줄(브랜드 빈값 · 수량 0 · 메모 빈값 · _sync · _row 없음)만 그대로 남아 있는지.
     사용자가 하나라도 고치거나 추가했거나 시트에서 목록을 받아 온 경우면 false — 절대 덮어쓰지 않는다. */
  function tireIsOldSeed(list) {
    if (!Array.isArray(list) || list.length !== TIRE_OLD_SEED_SIZES.length) return false;
    var seen = {};
    for (var i = 0; i < list.length; i++) {
      var t = list[i];
      if (!t || typeof t !== "object") return false;
      if (t._sync || t._row || t._delta) return false;
      var n = tireNorm(t);
      if (n.브랜드 !== "" || n.수량 !== 0 || n.메모 !== "") return false;
      if (TIRE_OLD_SEED_SIZES.indexOf(n.규격) < 0 || seen[n.규격]) return false;
      seen[n.규격] = true;
    }
    return true;
  }
  /* v97: 브랜드 · 규격 · 수량 · 메모 4칸으로 정리. 옛 크기 · 규격 별칭 · 제조사 · 메이커 도 받아 준다 */
  function tireNorm(t) {
    t = t || {};
    var brandRaw = (t.브랜드 !== undefined && t.브랜드 !== null) ? t.브랜드 : ((t.제조사 !== undefined && t.제조사 !== null) ? t.제조사 : t.메이커);
    var specRaw = (t.규격 !== undefined && t.규격 !== null) ? t.규격 : t.크기;
    return {
      브랜드: String(brandRaw === null || brandRaw === undefined ? "" : brandRaw).trim(),
      규격: String(specRaw === null || specRaw === undefined ? "" : specRaw).trim(),
      수량: Math.max(0, Math.floor(num(t.수량))),
      메모: String(t.메모 === null || t.메모 === undefined ? "" : t.메모).trim()
    };
  }
  /* v100: 부족 기준(t.min) — 0~999 정수만 유효, 0 포함. 없거나 잘못된 값이면 기본 5 */
  function tireMinNum(v) {
    if (v === null || v === undefined) return null;
    var s = String(v).trim();
    if (!/^\d+$/.test(s)) return null;
    var n = Number(s);
    if (!isFinite(n) || n < 0 || n > 999) return null;
    return n;
  }
  function tireMinOf(t) {
    var n = t ? tireMinNum(t.min) : null;
    return n === null ? TIRE_MIN_DEFAULT : n;
  }
  /* v100: 현재 수량 — 실제 타이어 객체의 수량 칸(수량, 호환용 qty) */
  function tireQtyOf(t) {
    if (!t) return 0;
    var q = (t.수량 !== undefined && t.수량 !== null && String(t.수량).trim() !== "") ? t.수량 : t.qty;
    return Math.max(0, Math.floor(num(q)));
  }
  /* v100: 부족 판정 — 기준이 0이면 알림 끔, 기준보다 수량이 적으면 부족 */
  function tireIsLow(t) {
    var m = tireMinOf(t);
    return m > 0 && tireQtyOf(t) < m;
  }
  /* v100: 부족분 개수 — 기준 0이면 0, 아니면 max(0, 기준 − 현재) */
  function tireNeed(t) {
    var m = tireMinOf(t);
    return m > 0 ? Math.max(0, m - tireQtyOf(t)) : 0;
  }
  /* v97: 표시 이름 — 브랜드 + 규격 (빈 칸은 건너뜀). v110: kind "fold" 면 모델명(메모)까지 붙인다 */
  function tireLabel(t, kind) {
    var n = tireNorm(t);
    var parts = [n.브랜드, n.규격];
    if (kind === "fold") parts.push(n.메모);
    return parts.filter(function (s) { return !!s; }).join(" ");
  }
  /* v97: 중복 판정 키 — 브랜드 + 규격 조합 (같은 27.5 라도 켄다와 슈발베는 따로).
     v110: kind "fold" 는 같은 브랜드·규격이라도 모델명(메모)이 다르면 다른 폴드타이어이므로 메모까지 키에 넣는다. */
  function tireIdentity(t, kind) {
    var n = tireNorm(t);
    var parts = [n.브랜드, n.규격];
    if (kind === "fold") parts.push(n.메모);
    return parts.map(function (s) { return String(s).trim().toLowerCase(); }).join("|");
  }
  /* v97: v95/v96 형식(크기 · 종류 · 최소수량 · 가격)을 브랜드 · 규격 · 수량 · 메모 4칸으로 옮긴다.
     브랜드 · 수량 · 메모 값은 하나도 잃지 않고, 크기 → 규격 으로 옮긴다 */
  function tireMigrate(list) {
    var changed = false;
    var out = (list || []).map(function (t) {
      if (!t || typeof t !== "object") return t;
      if (t.규격 === undefined && t.크기 !== undefined) { t.규격 = t.크기; changed = true; }
      if (t.브랜드 === undefined) { t.브랜드 = ""; changed = true; }
      if ("크기" in t) { delete t.크기; changed = true; }
      if ("종류" in t) { delete t.종류; changed = true; }
      if ("유형" in t) { delete t.유형; changed = true; }
      if ("최소수량" in t) { delete t.최소수량; changed = true; }
      if ("가격" in t) { delete t.가격; changed = true; }
      if (t._orig크기 !== undefined) { if (t._orig규격 === undefined) t._orig규격 = t._orig크기; delete t._orig크기; changed = true; }
      if ("_orig종류" in t) { delete t._orig종류; changed = true; }
      return t;
    });
    return { list: out, changed: changed };
  }
  function tireClone(t) {
    var n = tireNorm(t);
    if (t && t.min !== undefined && t.min !== null) { var mn = tireMinNum(t.min); if (mn !== null) n.min = mn; }
    n.__key = t && t.__key ? t.__key : "";
    if (t && t._row) n._row = Number(t._row);
    if (t && t._sync) n._sync = t._sync;
    if (t && t._delta) n._delta = num(t._delta);
    if (t && t._fold) n._fold = 1; /* v110: 폴드타이어 표시 */
    if (t && t._orig브랜드 !== undefined && t._orig브랜드 !== null) n._orig브랜드 = String(t._orig브랜드);
    if (t && t._orig규격 !== undefined && t._orig규격 !== null && t._orig규격 !== "") n._orig규격 = String(t._orig규격);
    if (t && t._orig메모 !== undefined && t._orig메모 !== null) n._orig메모 = String(t._orig메모);
    return n;
  }
  /* 화면에 보이는 목록 — 시트 삭제 대기(_sync:"delete")는 뺀다 */
  function tireVisible(list) {
    return (list || []).filter(function (t) { return t && t._sync !== "delete"; });
  }
  /* 부족 개수 — 타이어별 부족 기준(t.min, 기본 5)보다 적을 때만 (기준 − 현재수량), 기준 0이면 알림 끔 → 0 */
  function tireShort(t) {
    return tireNeed(t);
  }
  function tireShortBadge(t) {
    var need = tireShort(t);
    return need > 0 ? "부족 · " + need + "개 필요" : "";
  }
  /* 상단 요약 — 총 타이어 수 · 총 재고 수량 · 부족(개별 기준 미만) 수 */
  function tireSummary(list) {
    var vis = tireVisible(list);
    var totalQty = 0, shortCount = 0, shortTotal = 0;
    for (var i = 0; i < vis.length; i++) {
      var n = tireNorm(vis[i]);
      totalQty += n.수량;
      var need = tireNeed(vis[i]);
      if (tireIsLow(vis[i])) { shortCount++; shortTotal += need; }
    }
    return { specs: vis.length, totalQty: totalQty, shortCount: shortCount, shortTotal: shortTotal };
  }
  /* 카톡 발주용 문구 — 부족한 타이어(각자 정한 기준 미만)만 추린다
     [유명바이크 클린쳐타이어 발주 요청]
     - 슈발베 27.5: 3개 (현재 2 / 최소 5)
     - 26: 5개 (현재 0 / 최소 5)
     총 2종 · 8개 */
  function tireOrderList(list, kind) {
    var fold = kind === "fold";
    var noun = fold ? "폴드타이어" : "클린쳐타이어";
    var vis = tireVisible(list);
    var lines = [], total = 0;
    for (var i = 0; i < vis.length; i++) {
      var n = tireNorm(vis[i]);
      var m = tireMinOf(vis[i]);
      var need = tireNeed(vis[i]);
      if (tireIsLow(vis[i])) {
        var label = [n.브랜드, n.규격].concat(fold ? [n.메모] : []).filter(function (s) { return !!s; }).join(" ");
        lines.push({ 브랜드: n.브랜드, 규격: n.규격, 메모: n.메모, label: label, need: need, 수량: n.수량, 최소수량: m });
        total += need;
      }
    }
    var rows = lines.map(function (l) {
      return "- " + l.label + ": " + l.need + "개 (현재 " + l.수량 + " / 최소 " + l.최소수량 + ")";
    });
    var body = rows.length ? rows.join("\n") : "- 부족한 " + noun + " 없음";
    var text = "[유명바이크 " + noun + " 발주 요청]\n" + body + "\n총 " + lines.length + "종 · " + total + "개";
    return { lines: lines, total: total, count: lines.length, text: text };
  }
  /* ---------------------------------------------------------- v99 타이어 인치수 그룹
     규격 맨 앞 숫자로 인치 그룹을 판별한다. 큰 인치 → 작은 인치 고정 순서. */
  var TIRE_GROUPS = ["700C", "29", "27.5/27", "26", "24", "22", "20", "16", "14", "12", "10", "기타"];
  function tireSizeGroup(spec) {
    var s = String(spec === null || spec === undefined ? "" : spec)
      .replace(/[０-９]/g, function (c) { return String.fromCharCode(c.charCodeAt(0) - 0xFEE0); })
      .replace(/[．。]/g, ".")
      .replace(/\s+/g, " ")
      .trim();
    if (!s) return "기타";
    var m = /^([0-9]+)(?:[.,]([0-9]+))?/.exec(s);
    if (!m) return "기타";
    var whole = parseInt(m[1], 10);
    var n = whole + (m[2] ? Number("0." + m[2]) : 0);
    if (whole === 700) return "700C";
    if (whole === 29) return "29";
    if (n === 27.5 || whole === 27) return "27.5/27";
    if (whole === 26) return "26";
    if (whole === 24) return "24";
    if (whole === 22) return "22";
    if (whole === 20) return "20";
    if (whole === 16) return "16";
    if (whole === 14) return "14";
    if (whole === 12) return "12";
    if (whole === 10) return "10";
    return "기타";
  }
  function tireGroupLabel(g) {
    if (g === "700C") return "700C";
    if (!g || g === "기타") return "기타";
    return g + "인치";
  }
  /* ---------------------------------------------------------- v107 타이어 그룹 안 정렬
     한 인치 그룹 안에서 "같은 이름끼리 묶어" 브랜드 이름순으로 1차 정렬하고,
     같은 브랜드 안에서는 규격의 숫자를 자연수 순(작은 폭 → 큰 폭)으로 2차 정렬한다.
     · 브랜드 순서: 한글 가나다 → 영문 A-Z(대소문자 무시) → ?? 등 미확인·기호(맨 뒤)
     · 규격 숫자: 대분수(1 3/8 = 1.375) · 분수(1/2 = 0.5) · 소수(1.95) 모두 숫자로 읽는다.
       예) 700×25 → 700×28 · 24×1 → 24×1 3/8 → 24×1.5 → 24×1.95 → 24×2.125 */
  function tireBrandSortKey(brand) {
    return String(brand === null || brand === undefined ? "" : brand).replace(/\s+/g, " ").trim();
  }
  function tireBrandRank(brand) {
    var s = tireBrandSortKey(brand);
    if (!s) return 2;
    if (/^[가-힣]/.test(s)) return 0;
    if (/^[A-Za-z0-9]/.test(s)) return 1;
    return 2;
  }
  function tireBrandCompare(a, b) {
    var ba = tireBrandSortKey(tireNorm(a).브랜드), bb = tireBrandSortKey(tireNorm(b).브랜드);
    var ra = tireBrandRank(ba), rb = tireBrandRank(bb);
    if (ra !== rb) return ra - rb;
    var la = ba.toLowerCase(), lb = bb.toLowerCase();
    /* 같은 글자권 안에서는 한글 가나다·영문 A-Z 모두 유니코드 순서와 같다 — 어느 기기·엔진에서도 같은 결과 */
    if (la !== lb) return la < lb ? -1 : 1;
    if (ba !== bb) return ba < bb ? -1 : 1;
    return 0;
  }
  function tireSpecSortKey(spec) {
    var s = String(spec === null || spec === undefined ? "" : spec)
      .replace(/[０-９]/g, function (c) { return String.fromCharCode(c.charCodeAt(0) - 0xFEE0); })
      .replace(/[．。]/g, ".")
      .replace(/[,，]/g, ".")
      .replace(/\s*[×✕✖]\s*/g, "×")
      .replace(/\s*[xX]\s*/g, "×")
      .replace(/\s+/g, " ")
      .trim();
    var out = [];
    var segs = s ? s.split("×") : [];
    for (var i = 0; i < segs.length; i++) {
      var seg = segs[i].trim();
      var mix = /^(\d+)\s+(\d+)\s*\/\s*(\d+)$/.exec(seg);
      if (mix && Number(mix[3]) > 0) { out.push(Number(mix[1]) + Number(mix[2]) / Number(mix[3])); continue; }
      var fr = /^(\d+)\s*\/\s*(\d+)$/.exec(seg);
      if (fr && Number(fr[2]) > 0) { out.push(Number(fr[1]) / Number(fr[2])); continue; }
      if (/^\d+(?:\.\d+)?$/.test(seg)) { out.push(Number(seg)); continue; }
      var nums = seg.match(/\d+(?:\.\d+)?/g);
      if (nums) for (var j = 0; j < nums.length; j++) out.push(Number(nums[j]));
    }
    return out;
  }
  function tireSpecCompare(a, b) {
    var sa = tireSpecSortKey(tireNorm(a).규격), sb = tireSpecSortKey(tireNorm(b).규격);
    var n = Math.max(sa.length, sb.length);
    for (var i = 0; i < n; i++) {
      if (sa[i] === undefined) return -1;
      if (sb[i] === undefined) return 1;
      if (sa[i] !== sb[i]) return sa[i] - sb[i];
    }
    var qa = String(tireNorm(a).규격).trim(), qb = String(tireNorm(b).규격).trim();
    if (qa !== qb) return qa < qb ? -1 : 1;
    return 0;
  }
  /* v109: 타이어 4대 브랜드 이름 색상 — 텐비(블루) · 켄다(그린) · 식슬릭(퍼플) · 슈발베(오렌지).
     브랜드 문자열에서 전각·공백·대소문자를 무시하고 포함 여부로 찾는다(영문 표기도 함께).
     그 밖의 브랜드는 빈 문자열 → 기존 기본 어두운 색 그대로. */
  var TIRE_BRAND_TONES = [
    { key: "tenbi", label: "텐비", color: "#2563EB", names: ["텐비", "tenbi"] },
    { key: "kenda", label: "켄다", color: "#059669", names: ["켄다", "kenda"] },
    { key: "siclick", label: "식슬릭", color: "#7C3AED", names: ["식슬릭", "siclick"] },
    { key: "schwalbe", label: "슈발베", color: "#EA580C", names: ["슈발베", "schwalbe"] }
  ];
  function tireBrandTone(brand) {
    var s = String(brand === null || brand === undefined ? "" : brand);
    if (s.normalize) s = s.normalize("NFKC");
    s = s.replace(/\s+/g, "").toLowerCase();
    if (!s) return "";
    for (var i = 0; i < TIRE_BRAND_TONES.length; i++) {
      var names = TIRE_BRAND_TONES[i].names;
      for (var j = 0; j < names.length; j++) {
        if (s.indexOf(names[j]) >= 0) return TIRE_BRAND_TONES[i].key;
      }
    }
    return "";
  }
  /* v107: 그룹 안 행 정렬 — 브랜드 이름순 → 규격 자연 숫자순 → 메모 → 원래 순서(안정 정렬) */
  function tireSortRows(rows) {
    var arr = (rows || []).map(function (t, i) { return { t: t, i: i }; });
    arr.sort(function (A, B) {
      var c = tireBrandCompare(A.t, B.t);
      if (c) return c;
      c = tireSpecCompare(A.t, B.t);
      if (c) return c;
      var ma = tireNorm(A.t).메모.toLowerCase(), mb = tireNorm(B.t).메모.toLowerCase();
      if (ma !== mb) return ma < mb ? -1 : 1;
      return A.i - B.i;
    });
    return arr.map(function (x) { return x.t; });
  }
  /* 목록을 인치 그룹으로 묶는다 — 0종인 그룹은 빼고 TIRE_GROUPS 순서대로.
     그룹 안 행은 v107 부터 브랜드 이름순 → 규격 숫자순으로 정렬.
     그룹마다 rows · specs(종) · totalQty(총 개수) · shortCount(부족 종) · shortTotal(부족 합) */
  function tireGrouped(list) {
    var vis = tireVisible(list);
    var buckets = {};
    for (var i = 0; i < TIRE_GROUPS.length; i++) buckets[TIRE_GROUPS[i]] = [];
    for (var j = 0; j < vis.length; j++) {
      var t = vis[j];
      var g = tireSizeGroup(tireNorm(t).규격);
      (buckets[g] || buckets["기타"]).push(t);
    }
    var out = [];
    for (var k = 0; k < TIRE_GROUPS.length; k++) {
      var grp = TIRE_GROUPS[k], rows = tireSortRows(buckets[grp]);
      if (!rows.length) continue;
      var totalQty = 0, shortCount = 0, shortTotal = 0;
      for (var r = 0; r < rows.length; r++) {
        var qty = tireNorm(rows[r]).수량;
        totalQty += qty;
        var need = tireNeed(rows[r]);
        if (tireIsLow(rows[r])) { shortCount++; shortTotal += need; }
      }
      out.push({ group: grp, label: tireGroupLabel(grp), rows: rows, specs: rows.length, totalQty: totalQty, shortCount: shortCount, shortTotal: shortTotal });
    }
    return out;
  }
  /* 칩·요약용 — rows 없이 그룹별 개수만 */
  function tireGroupSummary(list) {
    return tireGrouped(list).map(function (g) {
      return { group: g.group, label: g.label, specs: g.specs, totalQty: g.totalQty, shortCount: g.shortCount, shortTotal: g.shortTotal };
    });
  }
  /* v99: 검색 — 브랜드 · 규격 · 메모 에서 대소문자 무시, 띄어쓰기로 여러 낱말 모두 포함(AND) */
  function tireMatch(t, q) {
    var toks = String(q === null || q === undefined ? "" : q).trim().toLowerCase().split(/\s+/).filter(function (s) { return !!s; });
    if (!toks.length) return true;
    var n = tireNorm(t);
    var hay = [n.브랜드, n.규격, n.메모].join(" ").toLowerCase();
    for (var i = 0; i < toks.length; i++) if (hay.indexOf(toks[i]) < 0) return false;
    return true;
  }
  /* v99: 검색어 · 인치 그룹 · 부족만 보기 를 AND 로 묶어 거른다 */
  function tireFilter(list, opts) {
    opts = opts || {};
    var q = opts.q === null || opts.q === undefined ? "" : opts.q;
    var group = opts.group ? String(opts.group) : "";
    var shortOnly = !!opts.shortOnly;
    return tireVisible(list).filter(function (t) {
      if (shortOnly && !tireIsLow(t)) return false;
      if (group && tireSizeGroup(tireNorm(t).규격) !== group) return false;
      return tireMatch(t, q);
    });
  }
  /* v101: 부족 기준 일괄 적용 대상 — target "shown" 이면 현재 필터(검색 · 인치 그룹 · 부족만 보기) 결과만, "all" 이면 전체 */
  function tireBulkTargets(list, opts, target) {
    if (target === "shown") return tireFilter(list, opts || {});
    return tireVisible(list);
  }
  /* v101: 대상 타이어 전부의 부족 기준(t.min)을 한 번에 바꾼다. 유효하지 않은 값이면 -1(아무것도 안 바꿈), 아니면 바꾼 종 수 */
  function tireBulkMin(targets, value) {
    var n = tireMinNum(value);
    if (n === null) return -1;
    var cnt = 0;
    for (var i = 0; i < (targets || []).length; i++) {
      var t = targets[i];
      if (!t || typeof t !== "object") continue;
      t.min = n;
      cnt++;
    }
    return cnt;
  }
  /* 시트 압축 응답 {cols, rows} → 타이어 목록. cols 가 없으면 null(응답에 tires 자체가 없던 예전 스크립트)
     v110: kind "fold" — 폴드타이어 레코드에 _fold: 1 을 붙이고 수정 대조용 _orig메모 도 남긴다 */
  function tireFromCompact(src, kind) {
    if (!src || !src.cols) return null;
    var cols = src.cols, rows = src.rows || [], out = [];
    var fold = kind === "fold";
    for (var i = 0; i < rows.length; i++) {
      var o = {};
      for (var c = 0; c < cols.length; c++) o[cols[c]] = rows[i][c];
      var rowNo = Number(o._row);
      var n = tireNorm(o);
      n.__key = rowNo ? ((fold ? "ftr" : "tr") + rowNo) : ("trx" + i);
      if (fold) n._fold = 1;
      if (rowNo) { n._row = rowNo; n._orig브랜드 = n.브랜드; n._orig규격 = n.규격; if (fold) n._orig메모 = n.메모; }
      out.push(n);
    }
    return out;
  }
  /* 시트에서 받은 목록 위에 이 기기의 대기 중 변경(_sync)을 다시 얹는다.
     · 대기 없음 + 시트에 규격이 있음 → 시트 목록 그대로
     · 대기 없음 + 시트는 비었는데 이 기기에 규격이 있음 → 아직 안 올라간 것 → 모두 _sync:"add" 로 올릴 대상 표시
     · 대기 없음 + 시트도 이 기기도 빔 → 빈 목록 (사용자가 다 지운 상태를 되살리지 않는다) */
  function tireMergeLocal(sheetList, local) {
    var loc = (local || []).slice();
    var pend = loc.filter(function (t) { return t && t._sync; });
    /* v100: 시트는 4열(브랜드·규격·수량·메모)이라 부족 기준(min)이 없다.
       이 기기에 저장된 min 을 브랜드+규격+메모 키로 맞춰 시트 행 위에 다시 얹는다. */
    function minKey(t) {
      var n = tireNorm(t);
      return JSON.stringify([n.브랜드.toLowerCase(), n.규격.toLowerCase(), n.메모.toLowerCase()]);
    }
    var minByKey = {};
    for (var mi = 0; mi < loc.length; mi++) {
      var lt = loc[mi];
      if (!lt || lt.min === undefined || lt.min === null) continue;
      var mv = tireMinNum(lt.min);
      if (mv !== null) minByKey[minKey(lt)] = mv;
    }
    function carryMin(t) {
      var c = tireClone(t);
      if (c.min === undefined) {
        var k = minKey(c);
        if (Object.prototype.hasOwnProperty.call(minByKey, k)) c.min = minByKey[k];
      }
      return c;
    }
    if (!pend.length) {
      if (sheetList && sheetList.length) return sheetList.map(carryMin);
      if (loc.length) {
        return loc.map(function (t) {
          var c = tireClone(t);
          c._sync = c._sync || "add";
          delete c._row;
          return c;
        });
      }
      return [];
    }
    var out = (sheetList || []).map(carryMin);
    var byRow = {};
    for (var i = 0; i < out.length; i++) if (out[i]._row) byRow[out[i]._row] = out[i];
    pend.forEach(function (p) {
      var c = tireClone(p);
      if (c._sync === "delete") {
        out = out.filter(function (t) { return !(c._row && t._row === c._row) && t.__key !== c.__key; });
        out.push(c); /* 시트에 지우기 요청이 나갈 때까지 숨은 톰스톤으로 둔다 */
        return;
      }
      if (c._row && byRow[c._row]) {
        var at = out.indexOf(byRow[c._row]);
        if (at >= 0) out[at] = c;
        return;
      }
      if (c._row) { delete c._row; c._sync = "add"; delete c._orig브랜드; delete c._orig규격; delete c._orig메모; }
      var hit = -1;
      for (var k = 0; k < out.length; k++) if (out[k].__key === c.__key) { hit = k; break; }
      if (hit >= 0) out[hit] = c; else out.push(c);
    });
    return out;
  }

  /* ---------------------------------------------------------- v112 슈즈 재고
     시트 '슈즈' 탭(gid 1724677372) 확정 실사 93종 · 96켤레 — 완성차·타이어와 완전히 분리한 목록(S.shoes / UI.shoe).
     [브랜드, 구분, 모델명, 사이즈, 색상, 수량, 메모] 7칸 → v115 에서 [소비자가, 가격비고] 2칸을 더한 9칸.
     SHIMANO 28행·29켤레 · GAERNE 31행·31켤레 · SIDI MTB 18행·19켤레(빨간 박스) · SIDI 로드 16행·17켤레(검은 박스). */
  /* v115: 소비자가(정가) · 가격비고 2칸 추가 — 9칸 [브랜드, 구분, 모델명, 사이즈, 색상, 수량, 메모, 소비자가, 가격비고].
     확인된 국내 정가만 숫자(원), 미확인은 0 + 가격비고에 사유·해외 정가 참고.
     가격은 가격 조사 보고서(2026-12-28 · nnxsports · MBS/엘파마 · 에이벡 바이크 · KEVIN) 기준. */
  var SHOES_SEED = [
    ["SHIMANO", "", "RP3", "43", "BLACK", 1, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "RP3 WIDE", "43", "BLACK", 1, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "RP3", "42", "BLACK", 1, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "RP3", "41", "BLACK", 1, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "RP3", "40", "BLACK", 1, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "RP3", "43", "WHITE", 1, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "RP3", "42", "WHITE", 2, "", 135000, "nnxsports 정가 · 135,000"],
    ["SHIMANO", "", "ME5", "44", "BLACK", 1, "", 170000, "nnxsports 정가 · 170,000"],
    ["SHIMANO", "", "ME5", "43", "BLACK", 1, "", 170000, "nnxsports 정가 · 170,000"],
    ["SHIMANO", "", "ME5(SH-ME501)", "43", "BLACK", 1, "", 170000, "nnxsports 정가 · 170,000"],
    ["SHIMANO", "", "ME5", "41", "BLACK", 1, "", 170000, "nnxsports 정가 · 170,000"],
    ["SHIMANO", "", "SH-M163L", "43", "BLACK", 1, "", 168000, "nnxsports SH-M163 정가 · 168,000"],
    ["SHIMANO", "", "SH-M163L", "42", "BLACK", 1, "", 168000, "nnxsports SH-M163 정가 · 168,000"],
    ["SHIMANO", "", "SH-M163L", "41", "BLACK", 1, "", 168000, "nnxsports SH-M163 정가 · 168,000"],
    ["SHIMANO", "", "RP2", "42", "BLACK", 1, "", 105000, "nnxsports SH-RP2 정가 · 105,000 (여성 그레이 95,000)"],
    ["SHIMANO", "", "RP2", "40", "BLACK", 1, "", 105000, "nnxsports SH-RP2 정가 · 105,000 (여성 그레이 95,000)"],
    ["SHIMANO", "", "RP2 WOMEN", "42", "BLACK", 1, "", 105000, "nnxsports SH-RP2 정가 · 105,000 (여성 그레이 95,000)"],
    ["SHIMANO", "", "RP5", "41", "BLACK", 1, "", 170000, "nnxsports SH-RP5 정가 · 170,000 (구 색상 165,000)"],
    ["SHIMANO", "", "RP5", "41", "WHITE", 1, "", 170000, "nnxsports SH-RP5 정가 · 170,000 (구 색상 165,000)"],
    ["SHIMANO", "", "ME2", "43", "BLACK/WHITE", 1, "", 105000, "nnxsports SH-ME2 정가 · 105,000 (여성 그레이 95,000)"],
    ["SHIMANO", "", "SH-XC51N", "43", "BLACK", 1, "", 168000, "nnxsports SH-XC51N 정가 · 168,000"],
    ["SHIMANO", "", "SH-XC30S", "44", "SILVER/BLACK", 1, "", 110000, "2015 썬바이크 소비자가 정가"],
    ["SHIMANO", "", "SH-M064L", "44", "BLACK", 1, "", 95000, "nnxsports SH-M064 정가 · 95,000"],
    ["SHIMANO", "", "SH-XC31W", "40", "WHITE", 1, "", 110000, "nnxsports SH-XC31 정가 · 110,000"],
    ["SHIMANO", "", "SH-XC70LE", "40", "BLACK", 1, "", 280000, "nnxsports SH-XC70 와이드 정가 · 280,000 (단종)"],
    ["SHIMANO", "", "SH-R321L", "42", "BLACK", 1, "", 390000, "nnxsports SH-R321 정가 · 390,000"],
    ["SHIMANO", "", "CT5", "43", "ORANGE", 1, "", 115000, "nnxsports SH-CT5 정가 · 115,000 (이후 색상 130,000 · 단종)"],
    ["SHIMANO", "", "SD5", "43-44", "GREY", 1, "", 115000, "nnxsports SH-SD5 그레이 정가 · 115,000 (후속 SD501 블랙 140,000)"],
    ["GAERNE", "", "CARBON G.KOBRA", "43", "ORANGE", 1, "", 490000, "MBS(국내 수입원) 2012 런칭 정가 · 490,000"],
    ["GAERNE", "", "CARBON G.KOBRA", "43", "YELLOW", 1, "", 490000, "MBS(국내 수입원) 2012 런칭 정가 · 490,000"],
    ["GAERNE", "", "CARBON G.KOBRA", "39", "BLACK", 1, "", 490000, "MBS(국내 수입원) 2012 런칭 정가 · 490,000"],
    ["GAERNE", "", "CARBON G.KOBRA PLUS", "40", "BLACK", 1, "", 430000, "MBS 2017 라인업 정가 · 430,000"],
    ["GAERNE", "", "CARBON G.SINCRO", "43", "BLACK", 1, "", 500000, "MBS 2016 정가 · 500,000 (2017 싱크로+ 520,000)"],
    ["GAERNE", "", "CARBON G.SINCRO", "42", "BLACK", 1, "", 500000, "MBS 2016 정가 · 500,000 (2017 싱크로+ 520,000)"],
    ["GAERNE", "", "CARBON G.SINCRO", "40", "WHITE", 1, "", 500000, "MBS 2016 정가 · 500,000 (2017 싱크로+ 520,000)"],
    ["GAERNE", "", "G.LASER", "44", "ORANGE", 1, "", 150000, "MBS 2016·2017 정가 · 150,000"],
    ["GAERNE", "", "G.LASER", "42", "YELLOW", 1, "", 150000, "MBS 2016·2017 정가 · 150,000"],
    ["GAERNE", "", "G.LASER", "42", "BLACK", 1, "", 150000, "MBS 2016·2017 정가 · 150,000"],
    ["GAERNE", "", "G.LASER", "40", "ORANGE", 1, "", 150000, "MBS 2016·2017 정가 · 150,000"],
    ["GAERNE", "", "G.SPRINT WIDE", "44", "BLACK", 1, "", 270000, "참고 · 2025~26 MBS 할인 전 판매가"],
    ["GAERNE", "", "G.SPRINT WIDE", "43", "BLACK", 1, "", 270000, "참고 · 2025~26 MBS 할인 전 판매가"],
    ["GAERNE", "", "G.SPRINT WIDE", "42", "BLACK", 1, "", 270000, "참고 · 2025~26 MBS 할인 전 판매가"],
    ["GAERNE", "", "CARBON G.HURRICANE", "43", "MATT BLACK", 1, "", 270000, "MBS 2017 정가 · 270,000"],
    ["GAERNE", "", "CARBON G.HURRICANE", "40", "MATT BLACK", 1, "", 270000, "MBS 2017 정가 · 270,000"],
    ["GAERNE", "", "CARBON G.TORNADO", "40", "MATT BLACK", 1, "", 270000, "MBS 2017 정가 · 270,000"],
    ["GAERNE", "", "CARBON G.TORNADO", "42", "MATT WHITE", 1, "", 270000, "MBS 2017 정가 · 270,000"],
    ["GAERNE", "", "G.ICE-STORM MTB GORE-TEX", "42", "BLACK", 1, "", 500000, "2026 소비자가 (구형 22~25 판매 351~435k)"],
    ["GAERNE", "", "G.ICE-STORM MTB GORE-TEX", "41", "BLACK", 1, "", 500000, "2026 소비자가 (구형 22~25 판매 351~435k)"],
    ["GAERNE", "", "G.ICE-STORM MTB 1.0 GORE-TEX", "44", "BLACK", 1, "", 500000, "2026 소비자가 (구형 22~25 판매 351~435k)"],
    ["GAERNE", "", "G.ICE-STORM MTB 1.0 GORE-TEX", "43", "BLACK", 1, "", 500000, "2026 소비자가 (구형 22~25 판매 351~435k)"],
    ["GAERNE", "", "G.TRAIL", "44", "MATT BLACK", 1, "", 180000, "참고 · 2022 정상 판매가 (2026 MBS 270,000)"],
    ["GAERNE", "", "G.TRAIL LADY", "38", "MATT BLACK", 1, "", 250000, "참고 · 2025 할인 전 판매가 (2026 270k)"],
    ["GAERNE", "", "G.TRAIL LADY", "37", "MATT BLACK", 1, "", 250000, "참고 · 2025 할인 전 판매가 (2026 270k)"],
    ["GAERNE", "", "G.TRAIL WIDE", "41", "BLACK", 1, "", 250000, "참고 · 2025 할인 전 판매가 (2026 270k)"],
    ["GAERNE", "", "G.TRAIL WIDE", "40", "BLACK", 1, "", 250000, "참고 · 2025 할인 전 판매가 (2026 270k)"],
    ["GAERNE", "", "G.TASER", "43", "GREY/ORANGE", 1, "", 230000, "2021 엘파마(MBS) 정찰가"],
    ["GAERNE", "", "G.RECORD WIDE", "43", "BLACK", 1, "", 150000, "MBS 2016·2017 G.RECORD 정가 · 150,000 (WIDE 별도가 미확인 · 해외 €109.90)"],
    ["GAERNE", "", "G.FAST PLUS", "42", "BLACK", 1, "A/S 메모", 330000, "2016 라이드매거진 정가"],
    ["GAERNE", "", "CARBON G.VIPER", "44", "WHITE", 1, "", 430000, "MBS 2012 런칭 정가 · 430,000"],
    ["SIDI", "MTB", "BUVEL", "44", "BLACK/BLACK", 1, "빨간 박스", 190000, "2015 출시 정가 (2017년형 185,000)"],
    ["SIDI", "MTB", "BUVEL", "43", "BLACK/BLACK", 1, "빨간 박스", 190000, "2015 출시 정가 (2017년형 185,000)"],
    ["SIDI", "MTB", "CAPE", "42", "BLACK/BLACK", 1, "빨간 박스", 265000, "2015~16 소비자가 정가"],
    ["SIDI", "MTB", "CAPE", "41", "FLUORESCENT YELLOW", 1, "빨간 박스", 265000, "2015~16 소비자가 정가"],
    ["SIDI", "MTB", "TRACE", "43", "BLACK/RED", 1, "빨간 박스", 198000, "2020 펠레스포츠 소비자가 정가 (1세대)"],
    ["SIDI", "MTB", "TRACE", "42", "BLACK/BLACK", 2, "빨간 박스", 198000, "2020 펠레스포츠 소비자가 정가 (1세대)"],
    ["SIDI", "MTB", "TRACE", "42", "WHITE/BLACK/RED", 1, "빨간 박스", 198000, "2020 펠레스포츠 소비자가 정가 (1세대)"],
    ["SIDI", "MTB", "EAGLE 5-FIT", "45", "STEEL/BLACK/BLUE", 1, "빨간 박스", 238000, "공식수입사 정품 소비자가 (매장 229~230k 병기)"],
    ["SIDI", "MTB", "EAGLE 5-FIT", "43", "STEEL/BLACK/BLUE", 1, "빨간 박스 · 로드 레드 43", 238000, "공식수입사 정품 소비자가 (매장 229~230k 병기)"],
    ["SIDI", "MTB", "EAGLE 5-FIT", "41", "BLACK/YELLOW FLUO", 1, "빨간 박스", 238000, "공식수입사 정품 소비자가 (매장 229~230k 병기)"],
    ["SIDI", "MTB", "EAGLE 5-FIT", "40.5", "BLACK/BLACK", 1, "빨간 박스", 238000, "공식수입사 정품 소비자가 (매장 229~230k 병기)"],
    ["SIDI", "MTB", "EAGLE 7", "41", "BLACK/BLACK/RED", 1, "빨간 박스", 239000, "2017~20 소비자가 정가"],
    ["SIDI", "MTB", "EAGLE 7-SR", "44", "WHITE/BLACK/RED", 1, "빨간 박스", 238000, "2020 펠레스포츠 소비자가 정가"],
    ["SIDI", "MTB", "EAGLE 7-SR", "42", "WHITE/BLACK/RED", 1, "빨간 박스", 238000, "2020 펠레스포츠 소비자가 정가"],
    ["SIDI", "MTB", "EAGLE 7-SR", "41", "SHADOW BLACK", 1, "빨간 박스", 238000, "2020 펠레스포츠 소비자가 정가"],
    ["SIDI", "MTB", "LOGO XC", "44", "BLACK/BLACK VERNICE", 1, "빨간 박스", 200000, "2014 소비자가 정가 (2019 21만 병기)"],
    ["SIDI", "MTB", "LOGO XC", "43", "BLACK/BLACK VERNICE", 1, "빨간 박스", 200000, "2014 소비자가 정가 (2019 21만 병기)"],
    ["SIDI", "MTB", "GIAU", "40", "RED/SILVER", 1, "빨간 박스", 215000, "참고 · 2011 정상 판매가 (2014 시세 175k)"],
    ["SIDI", "로드", "GENIUS 5-FIT CARBON", "44", "WHITE/WHITE/RED", 1, "검은 박스", 238000, "MEGA 238,000원 · WOMAN 230,000원"],
    ["SIDI", "로드", "GENIUS 5-FIT CARBON", "42", "WHITE/WHITE/RED", 1, "검은 박스", 238000, "MEGA 238,000원 · WOMAN 230,000원"],
    ["SIDI", "로드", "GENIUS 5-FIT CARBON", "40", "BLACK/BLACK", 1, "검은 박스", 238000, "MEGA 238,000원 · WOMAN 230,000원"],
    ["SIDI", "로드", "GENIUS 5-FIT CARBON", "39", "WHITE/WHITE/RED", 1, "검은 박스", 238000, "MEGA 238,000원 · WOMAN 230,000원"],
    ["SIDI", "로드", "GENIUS 7", "42", "WHITE/BLACK/RED", 1, "검은 박스", 195000, "2020 펠레스포츠 정가 (레귤러 · 우먼·메가 239,000)"],
    ["SIDI", "로드", "GENIUS 7", "41", "BLACK/BLACK/RED", 1, "검은 박스", 195000, "2020 펠레스포츠 정가 (레귤러 · 우먼·메가 239,000)"],
    ["SIDI", "로드", "KAOS", "41", "BLACK/BLACK", 1, "검은 박스", 260000, "에이벡 바이크 정가 · 260,000 · 11번가 261,250"],
    ["SIDI", "로드", "LEVEL", "43", "BLACK/BLACK", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "43", "WHITE/WHITE", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "43", "BLACK/RED/WHITE", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "42", "BLACK/RED/WHITE", 2, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "41", "BLACK/BLACK", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "41", "BLACK/RED/WHITE", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "41", "WHITE/WHITE", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "40", "BLACK/BLACK", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"],
    ["SIDI", "로드", "LEVEL", "39", "ORANGE FLUO/BLACK", 1, "검은 박스", 185000, "에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"]
  ];
  /* v117: v115~v116 씨앗 시절 값 — 구버전 기기 캐시·옛 시트 응답에 이 [브랜드, 구분, 모델명, 가격, 비고] 짝이 그대로 남아 있을 때만
     새 씨앗 값으로 조용히 올린다(사용자가 값을 고쳤으면 짝이 달라 덮어쓰지 않는다). */
  var SHOES_LEGACY = [
    ["SHIMANO", "", "SH-XC30S", 0, "국내 수입사 DB 없음 · 해외(일본 2014) ¥12,320 · 후속 SH-XC31 110,000"],
    ["GAERNE", "", "G.SPRINT WIDE", 0, "국내 가격 출처 없음 · 해외 GAERNE 공식 €139.90"],
    ["GAERNE", "", "G.ICE-STORM MTB GORE-TEX", 0, "국내 가격 출처 없음 · 국내 동계 G.아틱스 260,000 (2016)"],
    ["GAERNE", "", "G.ICE-STORM MTB 1.0 GORE-TEX", 0, "국내 가격 출처 없음 · 해외 GAERNE 공식 €269.90 · 일본 정가 ¥50,600"],
    ["GAERNE", "", "G.TRAIL", 0, "국내 가격 출처 없음 · 해외 GAERNE 공식 €139.90 (G.TRAIL+ 포함)"],
    ["GAERNE", "", "G.TRAIL LADY", 0, "국내 가격 출처 없음 · 해외 GAERNE 공식 €139.90 (G.TRAIL+ 포함)"],
    ["GAERNE", "", "G.TRAIL WIDE", 0, "국내 가격 출처 없음 · 해외 GAERNE 공식 €139.90 (G.TRAIL+ 포함)"],
    ["GAERNE", "", "G.TASER", 0, "국내 가격 출처 없음 · 해외 GAERNE 공식 €159.90 (2020 출시)"],
    ["GAERNE", "", "G.FAST PLUS", 0, "국내 가격 출처 없음"],
    ["SIDI", "MTB", "BUVEL", 0, "국내 소비자가 미확인 · KEVIN 판매가 192,000 (20% Sale)"],
    ["SIDI", "MTB", "CAPE", 0, "국내 소비자가 미확인 · KEVIN 판매가 280,000 (20% Sale) · 2016 미소바이크 133,000"],
    ["SIDI", "MTB", "TRACE", 0, "국내 소비자가 미확인 · 후속 TRACE 2 판매가 192,000 (KEVIN) · 에누리 최저 160,840"],
    ["SIDI", "MTB", "EAGLE 5-FIT", 0, "국내 소비자가 미확인 · KEVIN 판매가 224,000 (20% Sale, 여성용 동일)"],
    ["SIDI", "MTB", "EAGLE 7", 0, "국내 소비자가 미확인 · KEVIN 판매가 228,000 (20% Sale) · 에누리 최저 109,000 (이월)"],
    ["SIDI", "MTB", "EAGLE 7-SR", 0, "국내 소비자가 미확인 · KEVIN 판매가 224,000 (20% Sale)"],
    ["SIDI", "MTB", "LOGO XC", 0, "국내 소비자가 미확인 · KEVIN 로드 LOGO 판매가 200,000 (20% Sale)"],
    ["SIDI", "MTB", "GIAU", 0, "국내 가격 출처 없음"],
    ["SIDI", "로드", "GENIUS 5-FIT CARBON", 230000, "에이벡 바이크 정가 · 230,000 (WOMAN) / 238,000 (MEGA) · KEVIN 판매가 196,000 (30% Sale)"],
    ["SIDI", "로드", "GENIUS 7", 0, "국내 소비자가 미확인 · KEVIN 판매가 199,500 (30% Sale) · MEGA·WOMAN 224,000 (20% Sale) · 에누리 최저 206,100 (이월)"],
  ];
  var SHOES_HEADERS = ["브랜드", "구분", "모델명", "사이즈", "색상", "수량", "메모", "소비자가", "가격비고"];
  /* 브랜드별 카드 순서 — SHIMANO → GAERNE → SIDI MTB → SIDI 로드 */
  var SHOE_GROUPS = ["SHIMANO", "GAERNE", "SIDI MTB", "SIDI 로드"];
  function shoeGroupOf(t) {
    var n = t || {};
    var b = String(n.브랜드 == null ? "" : n.브랜드).trim();
    var d = String(n.구분 == null ? "" : n.구분).trim();
    if (b.toUpperCase() === "SIDI" && d) {
      var du = d.toUpperCase();
      if (du === "MTB") return "SIDI MTB";
      if (du === "로드" || du === "ROAD") return "SIDI 로드";
      return "SIDI " + d;
    }
    return b;
  }
  function shoeGroupRank(g) {
    var i = SHOE_GROUPS.indexOf(String(g == null ? "" : g));
    return i < 0 ? SHOE_GROUPS.length : i;
  }
  /* v112: 슈즈 7칸 정규화 — 브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량 · 메모 */
  function shoeNorm(t) {
    t = t || {};
    return {
      브랜드: String(t.브랜드 == null ? "" : t.브랜드).trim(),
      구분: String(t.구분 == null ? "" : t.구분).trim(),
      모델명: String(t.모델명 == null ? "" : t.모델명).trim(),
      사이즈: String(t.사이즈 == null ? "" : t.사이즈).trim(),
      색상: String(t.색상 == null ? "" : t.색상).trim(),
      수량: Math.max(0, Math.floor(num(t.수량))),
      메모: String(t.메모 == null ? "" : t.메모).trim(),
      소비자가: Math.max(0, Math.floor(num(t.소비자가))), /* v115: 국내 소비자가(정가) — 미확인은 0 */
      가격비고: String(t.가격비고 == null ? "" : t.가격비고).trim() /* v115: 정가 연도·출처·해외 참고·미확인 사유 */
    };
  }
  /* v113: 슈즈 색상 문자열 → 실제 신발 색 도트 칩 목록
     '/' 구분 토큰마다 대소문자·공백 무시 부분문자열 매칭(1~3개 · 같은 색 도트는 한 번만).
     반환: [{ label, key, color(도트 배경), text(글씨 색), border(흰색 도트 테두리) }] */
  var SHOE_COLOR_TONES = [
    { key: "black", re: /VERNICE|SHADOW\s*BLACK|MATT\s*BLACK|BLACK/, color: "#1E293B", text: "#1E293B", border: "" },
    { key: "white", re: /MATT\s*WHITE|WHITE/, color: "#FFFFFF", text: "#64748B", border: "#CBD5E1" },
    { key: "orange", re: /ORANGE/, color: "#EA580C", text: "#C2410C", border: "" },
    { key: "yellow", re: /YELLOW|FLUO/, color: "#EAB308", text: "#A16207", border: "" },
    { key: "red", re: /RED/, color: "#DC2626", text: "#DC2626", border: "" },
    { key: "grey", re: /GREY|GRAY|SILVER|STEEL/, color: "#64748B", text: "#475569", border: "" },
    { key: "blue", re: /BLUE/, color: "#2563EB", text: "#2563EB", border: "" }
  ];
  /* v114: 슈즈 행 대표 색 — 첫 번째 색 토큰의 톤(도트·글씨색).
     행의 모델명 · 사이즈 · 색상 라벨 글씨를 모두 이 톤으로 통일한다(도트는 토큰별 기존 색 그대로 1~3개). */
  function shoeRowTone(color) {
    var chips = shoeColorChips(color);
    return chips.length ? chips[0] : null;
  }
  function shoeColorChips(color) {
    var raw = String(color == null ? "" : color).trim();
    if (!raw) return [];
    var toks = raw.split("/").map(function (s) { return String(s).replace(/\s+/g, " ").trim(); }).filter(function (s) { return !!s; });
    var out = [], seen = {};
    for (var i = 0; i < toks.length; i++) {
      var up = toks[i].toUpperCase();
      var tone = null;
      for (var j = 0; j < SHOE_COLOR_TONES.length; j++) {
        if (SHOE_COLOR_TONES[j].re.test(up)) { tone = SHOE_COLOR_TONES[j]; break; }
      }
      if (!tone) tone = { key: "other", color: "#E2E8F0", text: "#64748B", border: "#CBD5E1" };
      if (seen[tone.color]) continue;
      seen[tone.color] = 1;
      out.push({ label: toks[i], key: tone.key, color: tone.color, text: tone.text, border: tone.border });
    }
    return out;
  }
  /* v112: 시트 '슈즈' 실사 93종 · 96켤레 씨앗값 (v115: 소비자가 · 가격비고 9칸) */
  function shoesSeed() {
    return SHOES_SEED.map(function (r, i) {
      return { __key: "sh" + (i + 1), 브랜드: r[0], 구분: r[1], 모델명: r[2], 사이즈: r[3], 색상: r[4], 수량: r[5], 메모: r[6], 소비자가: r[7], 가격비고: r[8] };
    });
  }
  /* v115: 예전 기기에 저장된 7칸 슈즈(소비자가·가격비고 없음)와 7열 시트 응답에
     씨앗의 소비자가·가격비고를 조용히 채워 넣는다. 같은 이름(브랜드+구분+모델명+사이즈+색상)만,
     비어 있는 칸만 채우고 사용자가 적어 둔 값은 건드리지 않는다. 채운 게 있으면 true.
     v117: v115~v116 씨앗 그대로 남아 있는 구버전 캐시(미확인 0 + 옛 비고, GENIUS 5-FIT CARBON 230,000 + 옛 비고)는
     SHOES_LEGACY 짝과 정확히 같을 때만 새 씨앗 값(238,000 등)으로 올린다. */
  function shoeSeedModelKey(b, d, m) {
    return [b, d, m].map(function (s) { return String(s == null ? "" : s).trim().toLowerCase(); }).join("|");
  }
  function shoeFillPrices(list) {
    var byId = {}, legacy = {};
    for (var i = 0; i < SHOES_SEED.length; i++) {
      var r = SHOES_SEED[i];
      var id = shoeIdentity({ 브랜드: r[0], 구분: r[1], 모델명: r[2], 사이즈: r[3], 색상: r[4] });
      byId[id] = { price: r[7], note: r[8] };
    }
    for (var j = 0; j < SHOES_LEGACY.length; j++) {
      var L = SHOES_LEGACY[j];
      legacy[shoeSeedModelKey(L[0], L[1], L[2])] = { price: L[3], note: L[4] };
    }
    var changed = false;
    (list || []).forEach(function (t) {
      if (!t || typeof t !== "object") return;
      var hit = byId[shoeIdentity(t)];
      if (!hit) return;
      var curPrice = num(t.소비자가);
      var curNote = String(t.가격비고 == null ? "" : t.가격비고).trim();
      var lg = legacy[shoeSeedModelKey(t.브랜드, t.구분, t.모델명)];
      if (lg && curPrice === lg.price && curNote === lg.note) {
        if (curPrice !== hit.price || curNote !== hit.note) {
          t.소비자가 = hit.price; t.가격비고 = hit.note; changed = true;
        }
        return;
      }
      if (curPrice === 0 && hit.price > 0) { t.소비자가 = hit.price; changed = true; }
      if (curNote === "" && hit.note) { t.가격비고 = hit.note; changed = true; }
    });
    return changed;
  }
  function shoeClone(t) {
    var n = shoeNorm(t);
    n.__key = t && t.__key ? t.__key : "";
    if (t && t._row) n._row = Number(t._row);
    if (t && t._sync) n._sync = t._sync;
    if (t && t._orig브랜드 !== undefined && t._orig브랜드 !== null) n._orig브랜드 = String(t._orig브랜드);
    if (t && t._orig구분 !== undefined && t._orig구분 !== null) n._orig구분 = String(t._orig구분);
    if (t && t._orig모델명 !== undefined && t._orig모델명 !== null) n._orig모델명 = String(t._orig모델명);
    if (t && t._orig사이즈 !== undefined && t._orig사이즈 !== null) n._orig사이즈 = String(t._orig사이즈);
    if (t && t._orig색상 !== undefined && t._orig색상 !== null) n._orig색상 = String(t._orig색상);
    return n;
  }
  function shoeVisible(list) {
    return (list || []).filter(function (t) { return t && t._sync !== "delete"; });
  }
  /* 사이즈 숫자 — '43' · '40.5' · '43-44'(범위는 가운데 값) */
  function shoeSizeNum(s) {
    var m = /^(\d+(?:\.\d+)?)(?:\s*[-~]\s*(\d+(?:\.\d+)?))?/.exec(String(s == null ? "" : s).trim());
    if (!m) return null;
    var a = Number(m[1]);
    if (m[2]) return (a + Number(m[2])) / 2;
    return a;
  }
  /* v112: 정렬 — 브랜드 순서(SHIMANO → GAERNE → SIDI MTB → SIDI 로드) → 모델명 자연 정렬 → 사이즈 내림차순 → 색상 */
  function shoeSortRows(rows) {
    var arr = (rows || []).map(function (t, i) { return { t: t, i: i }; });
    arr.sort(function (A, B) {
      var na = shoeNorm(A.t), nb = shoeNorm(B.t);
      var ga = shoeGroupOf(na), gb = shoeGroupOf(nb);
      var c = shoeGroupRank(ga) - shoeGroupRank(gb);
      if (c) return c;
      c = cmpText(ga.toLowerCase(), gb.toLowerCase()); if (c) return c;
      c = stockNatCmp(na.모델명, nb.모델명); if (c) return c;
      var sa = shoeSizeNum(na.사이즈), sb = shoeSizeNum(nb.사이즈);
      if (sa !== null && sb !== null && sa !== sb) return sb - sa; /* 큰 사이즈 먼저 */
      if (sa === null && sb !== null) return 1;
      if (sa !== null && sb === null) return -1;
      c = stockNatCmp(na.색상, nb.색상); if (c) return c;
      return A.i - B.i;
    });
    return arr.map(function (x) { return x.t; });
  }
  /* v112: 검색 — 브랜드·구분·모델명·사이즈·색상·메모 (대소문자 무시, AND) */
  function shoeMatch(t, q) {
    var toks = String(q == null ? "" : q).trim().toLowerCase().split(/\s+/).filter(function (s) { return !!s; });
    if (!toks.length) return true;
    var n = shoeNorm(t);
    var hay = [n.브랜드, n.구분, n.모델명, n.사이즈, n.색상, n.메모].join(" ").toLowerCase();
    for (var i = 0; i < toks.length; i++) if (hay.indexOf(toks[i]) < 0) return false;
    return true;
  }
  /* v112: 한 켤레의 이름 — 브랜드 구분 모델명 사이즈 색상 */
  function shoeLabel(t) {
    var n = shoeNorm(t);
    return [n.브랜드, n.구분, n.모델명, n.사이즈, n.색상].filter(function (s) { return !!s; }).join(" ");
  }
  /* v112: 중복 판정 키 — 브랜드+구분+모델명+사이즈+색상 (메모는 키에 넣지 않는다) */
  function shoeIdentity(t) {
    var n = shoeNorm(t);
    return [n.브랜드, n.구분, n.모델명, n.사이즈, n.색상].map(function (s) { return String(s).trim().toLowerCase(); }).join("|");
  }
  /* v112: 요약 — 총 종수(kinds) · 총 수량(totalQty) · 브랜드별(qty) */
  function shoeSummary(list) {
    var vis = shoeVisible(list);
    var totalQty = 0, byGroup = {}; 
    for (var i = 0; i < vis.length; i++) {
      var n = shoeNorm(vis[i]); totalQty += n.수량;
      var g = shoeGroupOf(n);
      if (!byGroup[g]) byGroup[g] = { group: g, kinds: 0, qty: 0 };
      byGroup[g].kinds++; byGroup[g].qty += n.수량;
    }
    var groups = SHOE_GROUPS.filter(function (g) { return !!byGroup[g]; }).map(function (g) { return byGroup[g]; });
    Object.keys(byGroup).forEach(function (g) { if (SHOE_GROUPS.indexOf(g) < 0) groups.push(byGroup[g]); });
    var brandParts = [];
    var shimano = 0, gaerne = 0, sidi = 0;
    groups.forEach(function (g) {
      if (g.group === "SHIMANO") shimano += g.qty;
      else if (g.group === "GAERNE") gaerne += g.qty;
      else if (g.group.indexOf("SIDI") === 0) sidi += g.qty;
    });
    if (byGroup["SHIMANO"]) brandParts.push("SHIMANO " + shimano);
    if (byGroup["GAERNE"]) brandParts.push("GAERNE " + gaerne);
    if (sidi) brandParts.push("SIDI " + sidi);
    Object.keys(byGroup).forEach(function (g) {
      if (g !== "SHIMANO" && g !== "GAERNE" && g.indexOf("SIDI") !== 0) brandParts.push(g + " " + byGroup[g].qty);
    });
    return { kinds: vis.length, totalQty: totalQty, byGroup: byGroup, groups: groups, brandText: brandParts.join(" · ") };
  }
  /* v112: 검색어 · 브랜드 칩(전체 | SHIMANO | GAERNE | SIDI MTB | SIDI 로드) 으로 거른 목록 */
  function shoeFilter(list, opts) {
    opts = opts || {};
    var q = opts.q == null ? "" : opts.q;
    var group = opts.group ? String(opts.group) : "";
    return shoeVisible(list).filter(function (t) {
      if (group && shoeGroupOf(shoeNorm(t)) !== group) return false;
      return shoeMatch(t, q);
    });
  }
  /* v112: 브랜드별 카드 그룹 — SHOE_GROUPS 순서, 그룹 안은 shoeSortRows */
  function shoeGrouped(list) {
    var vis = shoeVisible(list);
    var buckets = {};
    for (var i = 0; i < vis.length; i++) {
      var g = shoeGroupOf(shoeNorm(vis[i]));
      if (!buckets[g]) buckets[g] = [];
      buckets[g].push(vis[i]);
    }
    var order = SHOE_GROUPS.filter(function (g) { return !!buckets[g]; });
    Object.keys(buckets).forEach(function (g) { if (order.indexOf(g) < 0) order.push(g); });
    return order.map(function (g) {
      var rows = shoeSortRows(buckets[g]);
      var qty = 0;
      for (var r = 0; r < rows.length; r++) qty += shoeNorm(rows[r]).수량;
      return { group: g, rows: rows, kinds: rows.length, qty: qty };
    });
  }
  /* v112: 시트 압축 응답 {cols, rows} → 슈즈 목록. cols 가 없으면 null */
  function shoeFromCompact(src) {
    if (!src || !src.cols) return null;
    var cols = src.cols, rows = src.rows || [], out = [];
    for (var i = 0; i < rows.length; i++) {
      var o = {};
      for (var c = 0; c < cols.length; c++) o[cols[c]] = rows[i][c];
      var rowNo = Number(o._row);
      var n = shoeNorm(o);
      n.__key = rowNo ? ("shr" + rowNo) : ("shx" + i);
      if (rowNo) { n._row = rowNo; n._orig브랜드 = n.브랜드; n._orig구분 = n.구분; n._orig모델명 = n.모델명; n._orig사이즈 = n.사이즈; n._orig색상 = n.색상; }
      out.push(n);
    }
    return out;
  }
  /* v112: 시트에서 받은 목록 위에 이 기기의 대기 중 변경(_sync)을 다시 얹는다 (타이어와 같은 규칙) */
  function shoeMergeLocal(sheetList, local) {
    var loc = (local || []).slice();
    var pend = loc.filter(function (t) { return t && t._sync; });
    if (!pend.length) {
      if (sheetList && sheetList.length) return sheetList.map(shoeClone);
      if (loc.length) {
        return loc.map(function (t) {
          var c = shoeClone(t);
          c._sync = c._sync || "add";
          delete c._row;
          return c;
        });
      }
      return [];
    }
    var out = (sheetList || []).map(shoeClone);
    var byRow = {};
    for (var i = 0; i < out.length; i++) if (out[i]._row) byRow[out[i]._row] = out[i];
    pend.forEach(function (p) {
      var c = shoeClone(p);
      if (c._sync === "delete") {
        out = out.filter(function (t) { return !(c._row && t._row === c._row) && t.__key !== c.__key; });
        out.push(c);
        return;
      }
      if (c._row && byRow[c._row]) {
        var at = out.indexOf(byRow[c._row]);
        if (at >= 0) out[at] = c;
        return;
      }
      if (c._row) { delete c._row; c._sync = "add"; delete c._orig브랜드; delete c._orig구분; delete c._orig모델명; delete c._orig사이즈; delete c._orig색상; }
      var hit = -1;
      for (var k = 0; k < out.length; k++) if (out[k].__key === c.__key) { hit = k; break; }
      if (hit >= 0) out[hit] = c; else out.push(c);
    });
    return out;
  }

  /* ---------------------------------------------------------- 집계 */
  function sumField(list, f) {
    var s = 0;
    for (var i = 0; i < list.length; i++) s += num(list[i][f]);
    return s;
  }
  /* 날짜 칸이 어떤 표시 형식이어도(ISO·점 표시·시각 포함) 같은 날짜만 고른다 */
  function onDate(list, f, iso) {
    var day = normDate(iso);
    if (!day) return [];
    return list.filter(function (o) { return normDate(o[f]) === day; });
  }
  function monthSeries(records, dateField, valueField, months, baseISO) {
    var base = fromISO(baseISO || today()) || new Date();
    var out = [], idx = {};
    for (var i = months - 1; i >= 0; i--) {
      var d = new Date(base.getFullYear(), base.getMonth() - i, 1);
      var key = toISO(d).slice(0, 7);
      var item = { key: key, label: monthLabel(key), value: 0, count: 0 };
      out.push(item);
      idx[key] = item;
    }
    for (var j = 0; j < records.length; j++) {
      var k = monthKey(records[j][dateField]);
      var b = idx[k];
      if (!b) continue;
      b.value += num(records[j][valueField]);
      b.count += 1;
    }
    return out;
  }
  function rank(list, q, limit) {
    limit = limit || 8;
    var s = String(q || "").toLowerCase().replace(/\s+/g, "");
    if (!s) return list.slice(0, limit);
    var starts = [], has = [];
    for (var i = 0; i < list.length; i++) {
      var t = String(list[i]).toLowerCase().replace(/\s+/g, "");
      if (t.indexOf(s) === 0) starts.push(list[i]);
      else if (t.indexOf(s) > 0) has.push(list[i]);
      if (starts.length >= limit && has.length >= limit) break;
    }
    return starts.concat(has).slice(0, limit);
  }
  function uniq(list) {
    var seen = {}, out = [];
    for (var i = 0; i < list.length; i++) {
      var k = String(list[i]);
      if (!k || seen[k]) continue;
      seen[k] = 1;
      out.push(list[i]);
    }
    return out;
  }

  /* ---------------------------------------------------------- 기록 수정·시트 행(_row) */
  /* 태그 문자열("튜브교환, 변속세팅") ↔ 배열 — "25,000"처럼 숫자 사이 콤마는 나누지 않는다 */
  function tagsFrom(v) {
    var s = String(v == null ? "" : v).replace(/(\d),(?=\d)/g, "$1\u0000");
    return s.split(/[,，\n]/).map(function (x) { return x.replace(/\u0000/g, ",").trim(); }).filter(Boolean);
  }
  function tagsJoin(list) {
    return uniq((list || []).map(function (s) { return String(s == null ? "" : s).trim(); }).filter(Boolean)).join(", ");
  }
  /* ---------------------------------------------------------- v60: 결제수단 + 메모(비고) 한 칸 규칙
     시트에는 결제수단 전용 열 없이 '비고' 한 칸에 "카드 · 헬멧 증정" 처럼 합쳐 적는다.
     수정 화면에서는 그 앞의 결제수단을 다시 꺼내 드롭다운에 넣고 나머지를 메모 칸으로 나눈다. */
  var PAY_BASE = ["현금", "카드", "계좌이체", "무상"];
  /* 결제수단 후보를 긴 이름부터 정렬한다 — '현금+카드'·'KB국민카드'가 '현금'·'카드'보다 먼저 맞도록 */
  function payTerms(pays) {
    var src = (pays && pays.length) ? pays : PAY_BASE;
    var out = [];
    for (var i = 0; i < src.length; i++) {
      var p = String(src[i] == null ? "" : src[i]).trim();
      if (p && out.indexOf(p) < 0) out.push(p);
    }
    out.sort(function (a, b) { return b.length - a.length; });
    return out;
  }
  /* "카드 · 헬멧 증정" / "카드" → { pay:"카드", memo:"헬멧 증정" }. 앞에 결제수단이 없으면 pay:"" */
  function splitPayMemo(text, pays) {
    var raw = String(text == null ? "" : text).trim();
    if (!raw) return { pay: "", memo: "" };
    var list = payTerms(pays);
    for (var i = 0; i < list.length; i++) {
      var p = list[i];
      if (raw === p) return { pay: p, memo: "" };
      if (raw.indexOf(p) !== 0) continue;
      var rest = raw.slice(p.length);
      /* 구분자( · , / | : ; - ) 또는 공백 뒤에 메모가 이어지면 결제수단으로 본다.
         "현금1,700,000", "현금결제"처럼 바로 글자가 붙으면 결제수단이 아니라 메모로 둔다. */
      var m = /^\s*[·ㆍ•|/:;,\-–—]\s*/.exec(rest) || /^\s+/.exec(rest);
      if (m) return { pay: p, memo: rest.slice(m[0].length).trim() };
    }
    return { pay: "", memo: raw };
  }
  /* 결제수단 + 메모 → "카드 · 헬멧 증정". 메모가 비면 "카드"만.
     메모 앞에 이미 결제수단이 붙어 있으면 같은 결제수단을 두 번 붙이지 않고 선택한 결제수단으로 맞춘다. */
  function payMemoJoin(pay, memo, pays) {
    pay = String(pay == null ? "" : pay).trim();
    memo = String(memo == null ? "" : memo).trim();
    if (!pay) return memo;
    if (!memo) return pay;
    var sp = splitPayMemo(memo, pays);
    if (sp.pay) return sp.memo ? pay + " · " + sp.memo : pay;
    if (memo.indexOf(pay) === 0) return memo; /* "현금1,700,000 …" 처럼 이미 그 결제수단 글로 시작 */
    return pay + " · " + memo;
  }
  /* 시트 1-based 행 번호 (_row) */
  function rowOf(r) {
    if (!r) return null;
    var v = r._row;
    if (v === null || v === undefined || v === "") return null;
    v = Number(v);
    return isFinite(v) && v > 0 ? v : null;
  }
  /* 최근(action=recent) 행들을 기존 목록에 _row 기준으로 합친다.
     기존 목록에 _row 가 없으면 합칠 수 없다고 알려 준다(그때는 전체를 받아야 한다). */
  function mergeByRow(base, incoming) {
    var list = (base || []).slice();
    var byRow = {}, i;
    for (i = 0; i < list.length; i++) {
      var rr = rowOf(list[i]);
      if (rr === null) return { list: list, changed: false, ok: false };
      byRow[String(rr)] = list[i];
    }
    var changed = false;
    var inc = incoming || [];
    for (i = 0; i < inc.length; i++) {
      var row = inc[i], rn = rowOf(row);
      if (rn === null) continue;
      var hit = byRow[String(rn)];
      if (hit) {
        for (var k in row) {
          if (!row.hasOwnProperty(k) || k === "__key" || k === "__i") continue;
          if (hit[k] !== row[k]) { hit[k] = row[k]; changed = true; }
        }
      } else {
        list.push(row);
        byRow[String(rn)] = row;
        changed = true;
      }
    }
    return { list: list, changed: changed, ok: true };
  }
  /* 대기 중인 수정 내용을 시트 행(_row)에 덮어 적용한다 */
  function applyRowPatch(rows, rowNum, data) {
    var n = 0;
    for (var i = 0; i < (rows || []).length; i++) {
      if (String(rowOf(rows[i])) !== String(rowNum)) continue;
      for (var k in data) if (data.hasOwnProperty(k)) rows[i][k] = data[k];
      n++;
      break;
    }
    return n;
  }
  /* 부품 단가 — 정비 부품 태그 이름으로 단가를 찾고, 고른 부품들의 합계를 낸다 */
  function partPrice(prices, name) {
    var k = String(name == null ? "" : name).trim();
    if (!k || !prices) return 0;
    if (prices.hasOwnProperty(k)) return num(prices[k]);
    var lk = k.toLowerCase();
    for (var key in prices) {
      if (!prices.hasOwnProperty(key)) continue;
      if (String(key).trim().toLowerCase() === lk) return num(prices[key]);
    }
    return 0;
  }
  /* 태그 끝에 직접 적은 금액("타이어 25000", "페달 2.5만원", "타이어25000")을 읽는다.
     앞부분과 공백·가운뎃점(·)·콜론(:)으로 나뉜 금액과, 이름 뒤에 바로 붙여 쓴 금액을 모두 본다.
     - 만/만원/원이 붙으면 금액으로 본다 (3만→30000, 2.5만→25000, 25000원→25000)
     - 접미사 없는 정수·콤마 숫자는 500 이상일 때만 금액 (타이어 25000→25000)
     - 붙여 쓴 금액은 이름이 숫자·점·x 가 아닌 글자(한글·영문 등)로 끝나야 한다 (튜브26→0, 700x28c→0)
     - 소수(27.5)·치수(700x28c)·작은 수(26)는 치수·개수이므로 금액이 아니다
     금액을 못 찾으면 partPrices 의 설정 단가를 쓴다. */
  /* 태그 끝에 직접 적은 금액만 꺼낸다 (단가표는 보지 않는다). 없으면 null.
     "타이어 25000" → { name:"타이어", amount:25000 }, "브레이크 케이블" → null */
  function partInlineMatch(tag) {
    var raw = String(tag == null ? "" : tag).trim();
    if (!raw) return null;
    var amount = "(?:(\\d+(?:\\.\\d+)?)\\s*만\\s*원?|(\\d{1,3}(?:,\\d{3})+|\\d+)\\s*원|(\\d{1,3}(?:,\\d{3})+|\\d+))$";
    var spaced = new RegExp("^(.+?)[\\s·:]+" + amount);
    var unspaced = new RegExp("^(.+?[^\\d.\\s·:xX])" + amount);
    var m = spaced.exec(raw) || unspaced.exec(raw);
    if (!m) return null;
    var v = 0;
    if (m[2] !== undefined) {
      v = Math.round(parseFloat(m[2]) * 10000);
    } else if (m[3] !== undefined) {
      v = num(m[3]);
    } else if (m[4] !== undefined) {
      v = num(m[4]);
      if (v < 500) v = 0;
    }
    if (!(v > 0)) return null;
    return { name: String(m[1] || "").trim(), amount: v };
  }
  function partInlineAmount(tag) {
    var m = partInlineMatch(tag);
    return m ? m.amount : 0;
  }
  function parsePartTagPrice(tag, partPrices) {
    var raw = String(tag == null ? "" : tag).trim();
    if (!raw) return 0;
    var inline = partInlineAmount(raw);
    if (inline > 0) return inline;
    return partPrice(partPrices, raw);
  }
  /* v60: 시트('정비 부품'·'견적 / 처리결과')에 적을 부품 문자열.
     이미 금액이 적힌 태그("타이어 25000")는 그대로 두고, 이름만 있는 태그("브레이크 케이블")에는
     지금 단가표의 금액을 붙여 "브레이크 케이블 8000" 으로 만든다. 단가가 0이면 이름만. */
  function partTagSheetText(tag, prices) {
    var raw = String(tag == null ? "" : tag).trim();
    if (!raw) return "";
    if (partInlineAmount(raw) > 0) return raw;
    var pr = partPrice(prices, raw);
    return pr > 0 ? raw + " " + Math.round(pr) : raw;
  }
  function partsSheetText(tags, prices) {
    return (tags || []).map(function (t) { return partTagSheetText(t, prices); }).filter(Boolean).join(", ");
  }
  /* v60: 단가가 바뀌면 예전 기본 단가와 같은 금액으로 적혀 있던 태그("브레이크 케이블 8000")도 새 단가로 바꾼다.
     사용자가 직접 적은 다른 금액("타이어 25000")은 그대로 둔다. */
  function repricePartTags(tags, oldPrices, newPrices) {
    return (tags || []).map(function (t) {
      var raw = String(t == null ? "" : t).trim();
      var m = partInlineMatch(raw);
      if (!m) return t;
      var oldP = num(oldPrices && oldPrices[m.name]);
      if (!oldP || oldP !== m.amount) return t;
      var np = num(newPrices && newPrices[m.name]);
      return np > 0 ? m.name + " " + np : m.name;
    });
  }
  function partsTotal(prices, tags) {
    var s = 0;
    (tags || []).forEach(function (t) { s += parsePartTagPrice(t, prices); });
    return s;
  }
  /* ---------------------------------------------------------- v92: 판매 등록 '용품 판매' 태그
     - '헬멧 100000' / '헬멧100000' → '헬멧 100,000' (천 단위 콤마 자동, 합산 100,000원)
     - '신지후미등 20000 free' → '신지후미등 20,000 free' (합산 0원)
     - '물병 free' / '물병 FREE' → '물병 FREE' (합산 0원)
     - 금액을 안 적었으면 goodsPrices 의 기본 단가를 붙인다(0이면 이름만). */
  function goodsFreeSplit(raw) {
    var s = String(raw == null ? "" : raw).trim();
    if (!s) return { free: false, body: "" };
    /* 공백 뒤 free/f · 숫자에 붙은 20000f · 한글 이름에 붙은 물병free 를 무료 표시로 본다 */
    var m = /^(.*?)\s+(?:free|f)$/i.exec(s) || /^(.*\d)\s*(?:free|f)$/i.exec(s) || /^(.*[^\x00-\x7f])(?:free|f)$/i.exec(s);
    if (!m) return { free: false, body: s };
    var body = String(m[1] || "").trim();
    if (!body) return { free: false, body: s };
    return { free: true, body: body };
  }
  function goodsParse(tag, goodsPrices) {
    var sp = goodsFreeSplit(tag);
    var body = sp.body;
    if (!body) return { name: "", amount: 0, free: false, total: 0, text: "" };
    var inline = partInlineMatch(body);
    var name = inline ? inline.name : body;
    var amount = inline ? inline.amount : partPrice(goodsPrices, body);
    if (!(amount > 0)) amount = 0;
    if (sp.free) {
      return { name: name, amount: amount, free: true, total: 0,
        text: name + (amount > 0 ? " " + comma(amount) + " free" : " FREE") };
    }
    return { name: name, amount: amount, free: false, total: amount,
      text: name + (amount > 0 ? " " + comma(amount) : "") };
  }
  function goodsText(tag, goodsPrices) {
    return goodsParse(tag, goodsPrices).text;
  }
  function goodsTotal(tags, goodsPrices) {
    var s = 0;
    (tags || []).forEach(function (t) { s += goodsParse(t, goodsPrices).total; });
    return s;
  }
  /* 시트 '진행메모' 에 적을 용품 줄 — 용품이 없으면 빈 배열.
     맨 위 '자전거 {1번 자전거 판매가}' 줄 + 용품 줄들(무료는 '20,000 free' / 'FREE'). */
  function goodsMemoLines(bikePrice, tags, goodsPrices) {
    var list = tags || [];
    if (!list.length) return [];
    var out = ["자전거 " + comma(num(bikePrice))];
    for (var i = 0; i < list.length; i++) {
      var g = goodsParse(list[i], goodsPrices);
      if (g.text) out.push(g.text);
    }
    return out;
  }
  /* 진행메모 = 용품 줄들 + (재고 차감·복구 기록이 있으면 줄바꿈으로 이어 붙임). 증정·메모는 넣지 않는다. */
  function goodsProgressMemo(bikePrice, tags, goodsPrices, stockText) {
    var lines = goodsMemoLines(bikePrice, tags, goodsPrices);
    var rest = String(stockText == null ? "" : stockText).trim();
    if (!lines.length) return rest;
    if (rest) lines.push(rest);
    return lines.join("\n");
  }
  /* v102: 판매 '진행메모' 의 한 줄이 재고 차감·복구 기록인지 — '재고 -1 (1층)' · '재고 +1 복구 (1층)' */
  function saleStockNoteLine(s) {
    return /^재고\s*[-−+]\s*\d+/.test(String(s == null ? "" : s).trim());
  }
  /* v102: 시트 '진행메모' 에서 용품 기록 블록을 읽는다 — 첫 줄 '자전거 {1번 자전거 판매가}' + 이어지는 용품 줄들.
     재고 기록부터는 rest 로 본다(수정 저장 때 그대로 뒤에 다시 붙인다).
     용품 기록이 없는 옛 행(진행메모 = 메모 글)은 bikePrice null · tags [] · rest = 전체 줄. */
  function saleMemoGoodsSplit(text) {
    var lines = String(text == null ? "" : text).split(/\r?\n/).map(function (s) { return String(s).trim(); }).filter(function (s) { return s !== ""; });
    var out = { bikePrice: null, tags: [], rest: [] };
    if (!lines.length) return out;
    var m = /^자전거\s*([0-9][0-9,]*)\s*원?$/.exec(lines[0]);
    if (!m) { out.rest = lines; return out; }
    out.bikePrice = num(m[1]);
    var i = 1;
    for (; i < lines.length; i++) {
      if (saleStockNoteLine(lines[i])) break;
      out.tags.push(lines[i]);
    }
    out.rest = lines.slice(i);
    return out;
  }
  /* 부품 단가 순서 (v49) — partOrder 에 적힌 이름을 먼저 그 순서대로, 빠진 이름은 단가 객체 순서대로 뒤에 붙인다 */
  function partOrderNames(prices, order) {
    var out = [], seen = {};
    var src = (prices && typeof prices === "object") ? prices : {};
    (order || []).forEach(function (n) {
      var k = String(n == null ? "" : n).trim();
      if (k && !seen[k] && Object.prototype.hasOwnProperty.call(src, k)) { seen[k] = true; out.push(k); }
    });
    Object.keys(src).forEach(function (k) {
      if (!seen[k]) { seen[k] = true; out.push(k); }
    });
    return out;
  }
  /* partOrder 순서대로 다시 채운 새 단가 객체 — 저장 순서도 함께 맞춘다 */
  function orderPartPrices(prices, order) {
    var out = {}, src = (prices && typeof prices === "object") ? prices : {};
    partOrderNames(src, order).forEach(function (k) { out[k] = num(src[k]); });
    return out;
  }
  /* 이름 목록 정리 (v71) — 앞뒤 공백을 지우고 빈 줄은 빼며, 중복 이름은 처음 나온 것만 남긴다 */
  function cleanNames(list) {
    var out = [], seen = {};
    (list || []).forEach(function (n) {
      var k = String(n == null ? "" : n).trim();
      if (k && !seen[k]) { seen[k] = true; out.push(k); }
    });
    return out;
  }
  /* 목록의 항목을 위(dir<0)·아래(dir>0)로 한 칸 옮긴다 — 범위를 벗어나면 그대로 둔다 */
  function moveItem(list, i, dir) {
    if (!list) return list;
    var j = i + (dir < 0 ? -1 : 1);
    if (i < 0 || i >= list.length || j < 0 || j >= list.length) return list;
    var t = list[i]; list[i] = list[j]; list[j] = t;
    return list;
  }
  /* v79: 금액 버튼 라벨·파싱·정리와 판매 내역 높이 조절 범위 */
  var MONEY_BTNS_DEFAULT = { step: [1000, 5000, 10000, 50000], quick: [300000, 500000, 700000, 1000000], pct: [0, 5, 10, 15, 20] };
  /* 금액(원) → 버튼 라벨: 1000 → "+1천" · 50000 → "+5만" · 300000 → "+30만" · 25000 → "+2만5천" */
  function moneyBtnLabel(amount) {
    var n = Math.round(Number(amount) || 0);
    if (!(n > 0)) return "";
    var man = Math.floor(n / 10000), rest = n % 10000, out = "";
    if (man) out += man + "만";
    if (rest) out += (rest % 1000 === 0) ? (rest / 1000) + "천" : rest;
    return "+" + out;
  }
  /* 금액 버튼 입력값 파싱 — "10000" · "10,000" · "1만" · "2만5천" · "5000원" → 숫자(원). 비었거나 읽을 수 없으면 0 */
  function moneyAmountParse(v) {
    if (typeof v === "number") return isFinite(v) ? Math.max(0, Math.round(v)) : 0;
    var s = String(v == null ? "" : v).replace(/[,\s]/g, "").replace(/원/g, "");
    if (!s || s.indexOf("-") >= 0) return 0; /* 음수는 금액 버튼으로 쓰지 않는다 */
    var total = 0, hit = false;
    var mm = /(\d+(?:\.\d+)?)만/.exec(s);
    if (mm) { total += parseFloat(mm[1]) * 10000; s = s.replace(mm[0], ""); hit = true; }
    var mt = /(\d+(?:\.\d+)?)천/.exec(s);
    if (mt) { total += parseFloat(mt[1]) * 1000; s = s.replace(mt[0], ""); hit = true; }
    if (hit) {
      var ln = digits(s);
      if (ln) total += parseInt(ln, 10);
      return Math.round(total);
    }
    return num(s);
  }
  /* 금액 버튼 목록 정리 — 0보다 큰 정수만, 중복은 첫 번째만, 순서 유지 (최대 12개) */
  function moneyAmountList(list) {
    var out = [], seen = {};
    (list || []).forEach(function (v) {
      var n = typeof v === "number" ? Math.round(v) : moneyAmountParse(v);
      if (!(n > 0) || seen[n] || out.length >= 12) return;
      seen[n] = true; out.push(n);
    });
    return out;
  }
  /* 할인율(%) 칩 목록 정리 — 0~100 정수만, 중복은 첫 번째만, 순서 유지 (최대 12개) */
  function moneyPctList(list) {
    var out = [], seen = {};
    (list || []).forEach(function (v) {
      var s = String(v == null ? "" : v).replace(/%/g, "").trim();
      if (!s) return;
      var n = Number(s);
      if (!isFinite(n)) return;
      n = Math.round(n);
      if (n < 0 || n > 100 || seen[n] || out.length >= 12) return;
      seen[n] = true; out.push(n);
    });
    return out;
  }
  /* v79: 판매 등록 화면 '판매 내역' 패널 세로 높이 조절 범위 (140 ~ 680, 기본 300) */
  var SALE_INLINE_H_MIN = 140, SALE_INLINE_H_MAX = 680, SALE_INLINE_H_DEF = 300;
  function saleInlineClampH(h) {
    var n = Number(h);
    if (!isFinite(n)) return SALE_INLINE_H_DEF;
    n = Math.round(n);
    if (n < SALE_INLINE_H_MIN) n = SALE_INLINE_H_MIN;
    if (n > SALE_INLINE_H_MAX) n = SALE_INLINE_H_MAX;
    return n;
  }
  function saleInlineStoredH(raw) {
    if (raw === null || raw === undefined || raw === "") return null;
    var n = Number(raw);
    if (!isFinite(n) || n <= 0) return null;
    return saleInlineClampH(n);
  }

  /* v105: 화면 크기(상단 바) — 자동(기본) 은 1680px 기준 비례 축소(0.70~1.0),
     수동은 70~100% 고정. 기기별(localStorage)로 저장하며 모바일(≤900px)은 항상 1. */
  var UI_SCALE_MIN = 0.7, UI_SCALE_MAX = 1, UI_SCALE_DESIGN_W = 1680;
  var UI_SCALE_PRESETS = [70, 80, 85, 90, 100];
  function uiScaleAuto(w) {
    w = Number(w) || 0;
    if (!(w >= 901 && w < UI_SCALE_DESIGN_W)) return 1;
    var s = Math.max(UI_SCALE_MIN, Math.min(UI_SCALE_MAX, w / UI_SCALE_DESIGN_W));
    return Math.round(s * 10000) / 10000;
  }
  function uiScaleParse(v) {
    if (v === "auto" || v === null || v === undefined || v === "") return "auto";
    var n = Number(v);
    if (!isFinite(n)) return "auto";
    n = Math.round(n / 5) * 5;
    if (n < 70) n = 70;
    if (n > 100) n = 100;
    return n;
  }
  function uiScaleResolve(w, pref) {
    w = Number(w) || 0;
    if (w < 901) return 1; /* 모바일은 기존 반응형 그대로 */
    var p = uiScaleParse(pref);
    if (p === "auto") return uiScaleAuto(w);
    return p / 100;
  }
  function uiScaleStep(pref, delta, w) {
    delta = Number(delta) || 0;
    if (!delta) return uiScaleParse(pref);
    var cur;
    if (uiScaleParse(pref) === "auto") {
      var pct = Math.round(uiScaleAuto(w) * 100);
      cur = delta > 0 ? Math.ceil(pct / 5) * 5 : Math.floor(pct / 5) * 5;
      if (cur === pct) cur += delta;
    } else {
      cur = Number(uiScaleParse(pref)) + delta;
    }
    return uiScaleParse(Math.max(70, Math.min(100, Math.round(cur / 5) * 5)));
  }

  /* 앱 상태 → 시트에 실제로 들어가야 하는 표기.
     시트의 작업진행사항·구분 열에는 데이터 확인(드롭다운) 규칙이 있어 그 목록의 값만 들어간다. */
  function statusToSheet(type, status) {
    var s = String(status == null ? "" : status);
    if (type === "repair") {
      if (s === "접수중") return "1.매장보유/발주";
      if (s === "작업중") return "4.정비중";
      if (s === "부품대기") return "4.정비대기";
      if (s === "출고대기") return "6.통보/출고대기";
      if (s === "출고완료") return "7.출고/인수완료";
      if (s === "취소") return "9.취소";
      return s;
    }
    if (type === "sale") {
      if (s === "상담중") return "1.고객내방상담";
      if (s === "계약완료") return "2.담당자발주";
      if (s === "입고대기") return "3.입고대기";
      if (s === "출고대기") return "6.통보/출고대기";
      if (s === "출고완료") return "7.출고/인수완료";
      if (s === "취소") return "9.취소";
      return s;
    }
    return s;
  }
  /* 상태 변경이 시트 어느 열에 들어가는지 (값은 statusToSheet 로 바꿔 보낸다) */
  function statusField(type, status) {
    return { key: type === "repair" ? "작업진행사항" : "구분", value: statusToSheet(type, status) };
  }
  /* 안전 확인용 — 앱이 보고 있던 원래 값 (시트가 그새 바뀌면 수정·삭제를 거부한다)
     v65: 정비동의서(consent)는 고객명(성명)·전화번호(연락처)로 대조한다 */
  function expectFields(type, rec) {
    var keys = type === "task" ? ["진행업무"] : type === "consent" ? ["고객명", "전화번호"] : ["고객명", "모델명"];
    var o = {};
    for (var i = 0; i < keys.length; i++) {
      o[keys[i]] = rec && rec[keys[i]] != null ? String(rec[keys[i]]) : "";
    }
    return o;
  }
  /* action:"update" 로 보낼 본문 */
  function updatePayload(type, row, data, expect, token) {
    var body = { action: "update", type: type, row: Number(row), data: data || {} };
    if (expect) body.expect = expect;
    if (token !== undefined) body.token = token;
    return body;
  }
  /* action:"delete" 로 보낼 본문 (v44) — 서버가 expect 를 확인한 뒤 그 행을 지운다 */
  function deletePayload(type, row, expect, token) {
    var body = { action: "delete", type: type, row: Number(row) };
    if (expect) body.expect = expect;
    if (token !== undefined) body.token = token;
    return body;
  }
  /* 시트에서 한 줄을 지운 뒤의 목록 — 지운 행을 빼고, 그 아래 행들의 _row(와 __key)를 하나씩 당긴다.
     시트는 오름차순으로 쌓여 있고 한 줄이 빠지면 그 아래가 전부 위로 올라오므로,
     이 보정 없이는 다음 수정·삭제가 엉뚱한 행을 가리킨다. (v44)
     반환: { list, removed, shifted } — list 는 새 배열, 행 객체는 그 자리에서 고친다. */
  function afterDeleteRows(list, deletedRow, prefix) {
    var del = Number(deletedRow);
    var out = [], removed = 0, shifted = 0;
    if (!del || del < 2) return { list: (list || []).slice(), removed: 0, shifted: 0 };
    (list || []).forEach(function (r) {
      if (!r) return;
      var rn = rowOf(r);
      if (rn === null) { out.push(r); return; }
      if (rn === del) { removed++; return; }
      if (rn > del) {
        r._row = rn - 1;
        if (prefix) r.__key = prefix + "r" + r._row;
        shifted++;
      }
      out.push(r);
    });
    return { list: out, removed: removed, shifted: shifted };
  }

  /* ============================================================
     매출현황 — 기간·KPI·일별·캘린더·품목 분석
     ============================================================ */
  /* 기간 프리셋 — today | week(월~일) | month | year | custom */
  function monthStart(key) { return String(key || "").slice(0, 7) + "-01"; }
  function monthEnd(key) {
    var p = String(key || "").slice(0, 7).split("-");
    if (p.length !== 2) return "";
    return toISO(new Date(+p[0], +p[1], 0));
  }
  function monthAdd(key, n) {
    var p = String(key || "").split("-");
    if (p.length !== 2) return String(key || "");
    var d = new Date(+p[0], +p[1] - 1 + Number(n || 0), 1);
    return toISO(d).slice(0, 7);
  }
  function rangeOf(preset, baseISO, startISO, endISO) {
    var base = String(baseISO || today()).slice(0, 10);
    var p = String(preset || "month");
    var s, e, label;
    if (p === "custom") {
      s = String(startISO || base).slice(0, 10);
      e = String(endISO || base).slice(0, 10);
      if (s > e) { var t = s; s = e; e = t; }
      label = shortDate(s) + " ~ " + shortDate(e);
    } else if (p === "today") {
      s = base; e = base; label = "오늘";
    } else if (p === "week") {
      var d = fromISO(base) || new Date();
      var wd = (d.getDay() + 6) % 7; /* 월요일이 0 */
      s = addDays(base, -wd); e = addDays(s, 6); label = "이번 주";
    } else if (p === "year") {
      var y = base.slice(0, 4);
      s = y + "-01-01"; e = y + "-12-31"; label = "올해";
    } else {
      p = "month";
      s = monthStart(base); e = monthEnd(base); label = "이번 달";
    }
    return { preset: p, start: s, end: e, label: label, base: base };
  }
  function inRange(iso, r) {
    var d = normDate(iso);
    if (!d || !r) return false;
    var s = normDate(r.start), e = normDate(r.end);
    if (!s || !e) return false;
    return d >= s && d <= e;
  }
  /* 취소·반품 건인지 (기간 집계에서 뺄 때 쓴다) */
  function isCanceled(o) {
    var s = String((o && (o.상태 || o.구분 || o.작업진행사항)) || "");
    return /취소|반품|환불|무효/.test(s);
  }
  /* 빈 칸인지 — "0" 은 빈 칸이 아니다(무상 처리 기록 보호) */
  function isBlankCell(v) { return v === null || v === undefined || String(v).trim() === ""; }
  /* 무료 텍스트(견적/처리결과)에 적어 둔 금액을 읽는다.
     "일체형핸들바로 교체 160000" → 160000 · "튜브교환 15,000" → 15000 · "3만원" → 30000
     금액이 적힌 칸이 비어 있을 때만 쓴다. 모델명(BT-E8020)·날짜(7.16)·수량(13대, 25키로)은 건너뛴다. */
  function amountFromText(v) {
    var s = String(v == null ? "" : v);
    if (!s) return 0;
    var re = /(^|[\s·:\/(=\[])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?(?:\s*(만\s*원?|원))?/g;
    var total = 0, m;
    while ((m = re.exec(s))) {
      var whole = m[2].replace(/,/g, "");
      var frac = m[3] || "";
      var unit = m[4] || "";
      var val;
      if (unit) {
        val = Math.round(parseFloat(whole + (frac ? "." + frac : "")) * (/^만/.test(unit) ? 10000 : 1));
      } else {
        var next = s.charAt(re.lastIndex);
        if (next && /[0-9A-Za-z가-힣.,]/.test(next)) continue;
        val = parseInt(whole, 10) || 0;
        if (val < 500) continue;
      }
      if (val > 0) total += val;
    }
    return total;
  }
  /* 정비 금액 — 결제예정총액 → 정비금액 → 공임/부품비 → 견적 글 안의 금액 */
  function repairAmountOf(o) {
    o = o || {};
    if (!isBlankCell(o.결제예정총액)) return num(o.결제예정총액);
    if (!isBlankCell(o.정비금액)) return num(o.정비금액);
    if (!isBlankCell(o.공임) || !isBlankCell(o.부품비)) return repairTotals(o).total;
    return amountFromText(o.견적);
  }
  /* 판매 금액 — 결제총액 → 판매가-할인 */
  function saleAmountOf(o) {
    o = o || {};
    if (!isBlankCell(o.결제총액)) return num(o.결제총액);
    if (!isBlankCell(o.판매가)) return saleTotals(o).total;
    return 0;
  }
  function saleRestOf(o) {
    if (o && !isBlankCell(o.잔금)) return Math.max(0, num(o.잔금));
    return Math.max(0, saleAmountOf(o) - num(o && o.입금액));
  }
  function repairRestOf(o) {
    if (o && !isBlankCell(o.잔액)) return Math.max(0, num(o.잔액));
    return Math.max(0, repairAmountOf(o) - num(o && o.선금));
  }
  /* 기간 안의 판매·정비 기록만 고른다 */
  function revenueRows(sales, repairs, opts) {
    opts = opts || {};
    var r = opts.range || rangeOf(opts.preset, opts.base, opts.start, opts.end);
    var ex = !!opts.excludeCancel;
    var out = { range: r, sales: [], repairs: [] };
    (sales || []).forEach(function (o) {
      if (!inRange(o && o.계약일, r)) return;
      if (ex && isCanceled(o)) return;
      out.sales.push(o);
    });
    (repairs || []).forEach(function (o) {
      if (!inRange(o && o.접수일, r)) return;
      if (ex && isCanceled(o)) return;
      out.repairs.push(o);
    });
    return out;
  }
  /* KPI 3칸 — 총 매출액 · 수금액 · 미수금 */
  function revenueKpis(sales, repairs, opts) {
    var got = revenueRows(sales, repairs, opts);
    var saleTotal = 0, salePaid = 0, repTotal = 0, repPaid = 0, rest = 0;
    got.sales.forEach(function (o) { saleTotal += saleAmountOf(o); salePaid += num(o.입금액); rest += saleRestOf(o); });
    got.repairs.forEach(function (o) { repTotal += repairAmountOf(o); repPaid += num(o.선금); rest += repairRestOf(o); });
    return {
      range: got.range,
      saleTotal: saleTotal, repTotal: repTotal, total: saleTotal + repTotal,
      salePaid: salePaid, repPaid: repPaid, collected: salePaid + repPaid,
      receivable: rest,
      saleCount: got.sales.length, repCount: got.repairs.length, count: got.sales.length + got.repairs.length,
      sales: got.sales, repairs: got.repairs
    };
  }
  /* ============================================================
     v76 · 결제수단 분류(카드 · 현금 · 계좌이체 · 미분류) · 정산 집계
     v81 · 무상(서비스·보증)을 미분류에서 분리해 별도 정산 버킷으로
     ============================================================ */
  var PAY_CATS = [
    { key: "card", label: "카드" },
    { key: "cash", label: "현금" },
    { key: "transfer", label: "계좌이체" },
    { key: "free", label: "무상" },
    { key: "unknown", label: "미분류" }
  ];
  function payCatKey(label) {
    var s = String(label == null ? "" : label).trim();
    if (s === "카드") return "card";
    if (s === "현금") return "cash";
    if (s === "계좌이체") return "transfer";
    if (s === "무상") return "free";
    return "unknown";
  }
  /* 결제수단 글 하나를 카드/현금/계좌이체/무상으로 본다.
     "현금+카드"·"현금10만원 신한 58만원"처럼 여러 결제수단이 섞였거나
     "현금이체"처럼 애매하면 미분류로 안전하게 둔다. 키워드가 없으면 "".
     v81: 비고·결제수단에 적은 무상교체·무상정비·무상 서비스(보증)·보증기간 같은
     무상 표기는 "무상"으로 분류한다. 판매 메모의 "번호키 FREE" 같은 사은품 표기는
     무상 결제가 아니므로 FREE 는 키워드로 쓰지 않는다. */
  function classifyPayText(v) {
    var t = String(v == null ? "" : v).trim();
    if (!t) return "";
    var card = /카드|비씨|온누리/.test(t) || /(^|[^A-Za-z0-9])(KB|NH|BC)(?![A-Za-z0-9])/i.test(t);
    var cash = /현금/.test(t);
    var transfer = /계좌|이체|무통장/.test(t);
    var free = /무상|무료|보증/.test(t);
    var n = (card ? 1 : 0) + (cash ? 1 : 0) + (transfer ? 1 : 0) + (free ? 1 : 0);
    if (n === 0) return "";
    if (n > 1) return "미분류";
    return card ? "카드" : cash ? "현금" : transfer ? "계좌이체" : "무상";
  }
  /* 기록 하나의 결제수단 분류 — "카드" | "현금" | "계좌이체" | "무상" | "미분류"
     1) 옛 기기 기록의 rec.결제수단 → 2) 비고 앞의 결제수단(splitPayMemo)
     → 3) 비고 안의 결제 키워드 → 4) 판매 기록의 진행메모(보조) → 5) 미분류
     v82: 비고 앞에 명시된 결제수단(sp.pay)이 카드·현금·계좌이체·무상 중 하나로
     확실히 분류되면, 뒤 메모(sp.memo)에 다른 결제 키워드(예: "1월 4일에 온누리 카드로
     변경 예정" 같은 미래·참고 문구)가 있어도 명시된 결제수단을 그대로 확정한다.
     sp.pay 자체가 "현금+카드" 같은 복합이면 기존처럼 미분류. */
  function payCategoryOf(rec, pays) {
    if (!rec) return "미분류";
    var pv = String(rec.결제수단 == null ? "" : rec.결제수단).trim();
    if (pv) return classifyPayText(pv) || "미분류";
    var note = String(rec.비고 == null ? "" : rec.비고).trim();
    if (note) {
      var sp = splitPayMemo(note, pays);
      if (sp.pay) return classifyPayText(sp.pay) || "미분류";
      var byNote = classifyPayText(sp.memo || note);
      if (byNote) return byNote;
    }
    var extra = String(rec.진행메모 == null ? "" : rec.진행메모).trim();
    if (extra) {
      var byMemo = classifyPayText(extra);
      if (byMemo) return byMemo;
    }
    var legacy = String(rec.메모 == null ? "" : rec.메모).trim();
    if (legacy) {
      var sp2 = splitPayMemo(legacy, pays);
      if (sp2.pay) return classifyPayText(sp2.pay) || "미분류";
      var byLegacy = classifyPayText(sp2.memo || legacy);
      if (byLegacy) return byLegacy;
    }
    return "미분류";
  }
  function revPayBucket(key, label) {
    return { key: key, label: label, paid: 0, total: 0, salePaid: 0, repPaid: 0, saleTotal: 0, repTotal: 0, count: 0, saleCount: 0, repCount: 0 };
  }
  /* 기간 매출의 결제수단별 정산 — 수금액(판매 입금액 + 정비 선금)과
     매출 총액(판매 결제총액 + 정비 결제예정총액)을 함께 집계한다.
     반환: { card, cash, transfer, free, unknown, list } — 각 버킷은 revPayBucket 모양
     v81: 무상은 미분류(unknown)가 아닌 별도 free 버킷으로 집계한다. */
  function revenuePayBreakdown(sales, repairs, opts) {
    opts = opts || {};
    var got = opts.rows || revenueRows(sales, repairs, opts);
    var pays = opts.pays;
    var out = { list: [] };
    for (var i = 0; i < PAY_CATS.length; i++) {
      var c = PAY_CATS[i];
      var b = revPayBucket(c.key, c.label);
      out[c.key] = b; out.list.push(b);
    }
    (got.sales || []).forEach(function (o) {
      var b = out[payCatKey(payCategoryOf(o, pays))];
      var tot = saleAmountOf(o), pd = num(o && o.입금액);
      b.count++; b.saleCount++; b.saleTotal += tot; b.salePaid += pd; b.total += tot; b.paid += pd;
    });
    (got.repairs || []).forEach(function (o) {
      var b = out[payCatKey(payCategoryOf(o, pays))];
      var tot = repairAmountOf(o), pd = num(o && o.선금);
      b.count++; b.repCount++; b.repTotal += tot; b.repPaid += pd; b.total += tot; b.paid += pd;
    });
    return out;
  }
  /* 날짜별 합계 — [{date, sale, repair, total, saleN, repN}] (오름차순) */
  function dailySeries(sales, repairs, opts) {
    var got = (opts && opts.rows) || revenueRows(sales, repairs, opts);
    var map = {}, out = [];
    function hit(d) {
      var k = normDate(d);
      if (!k) return null;
      if (!map[k]) { map[k] = { date: k, sale: 0, repair: 0, total: 0, saleN: 0, repN: 0 }; out.push(map[k]); }
      return map[k];
    }
    got.sales.forEach(function (o) { var h = hit(o.계약일); if (h) { h.sale += saleAmountOf(o); h.saleN++; } });
    got.repairs.forEach(function (o) { var h = hit(o.접수일); if (h) { h.repair += repairAmountOf(o); h.repN++; } });
    out.forEach(function (x) { x.total = x.sale + x.repair; });
    out.sort(function (a, b) { return a.date.localeCompare(b.date); });
    return out;
  }
  /* 월별 합계 — [{key, label, sale, repair, total}] (기간에 걸친 달만) */
  function monthlySeries(sales, repairs, opts) {
    var got = (opts && opts.rows) || revenueRows(sales, repairs, opts);
    var map = {}, out = [];
    function hit(d) {
      var k = monthKey(d);
      if (!k) return null;
      if (!map[k]) { map[k] = { key: k, label: monthLabel(k), sale: 0, repair: 0, total: 0 }; out.push(map[k]); }
      return map[k];
    }
    got.sales.forEach(function (o) { var h = hit(o.계약일); if (h) h.sale += saleAmountOf(o); });
    got.repairs.forEach(function (o) { var h = hit(o.접수일); if (h) h.repair += repairAmountOf(o); });
    out.forEach(function (x) { x.total = x.sale + x.repair; });
    out.sort(function (a, b) { return a.key.localeCompare(b.key); });
    return out;
  }
  /* 월 캘린더 격자 — 일요일 시작 6주(42칸) */
  function calendarGrid(month) {
    var p = String(month || "").split("-");
    var y = +p[0], m = +p[1];
    if (!y || !m) { var n = fromISO(today()); y = n.getFullYear(); m = n.getMonth() + 1; }
    var first = new Date(y, m - 1, 1);
    var lead = first.getDay(); /* 0=일 */
    var dim = new Date(y, m, 0).getDate();
    var total = Math.ceil((lead + dim) / 7) * 7; /* 5주 또는 6주 */
    var start = new Date(y, m - 1, 1 - lead);
    var cells = [];
    for (var i = 0; i < total; i++) {
      var d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      cells.push({
        date: toISO(d), day: d.getDate(), weekday: d.getDay(),
        inMonth: d.getMonth() === m - 1
      });
    }
    return { key: yearKey(y, m), year: y, month: m, label: y + "년 " + m + "월", cells: cells };
  }
  function yearKey(y, m) { return String(y) + "-" + (m < 10 ? "0" : "") + m; }
  /* 날짜 셀 표기 — "판 12만 / 정 3만 / 합 15만" */
  function cellLines(day) {
    if (!day || !(day.sale || day.repair)) return [];
    var out = [];
    if (day.sale) out.push({ k: "sale", t: "판 " + man(day.sale) });
    if (day.repair) out.push({ k: "repair", t: "정 " + man(day.repair) });
    out.push({ k: "total", t: "합 " + man(day.total) });
    return out;
  }
  /* 품목별 매출 — 판매는 모델, 정비는 접수내용 첫 항목 기준 */
  function topItems(sales, repairs, opts, limit) {
    var got = (opts && opts.rows) || revenueRows(sales, repairs, opts);
    limit = limit || 8;
    var map = {}, out = [];
    function add(label, amount, count) {
      var k = String(label || "").trim();
      if (!k) return;
      if (!map[k]) { map[k] = { label: k, amount: 0, count: 0 }; out.push(map[k]); }
      map[k].amount += num(amount);
      map[k].count += count || 1;
    }
    got.sales.forEach(function (o) {
      var label = [o.수입사, o.모델명].filter(Boolean).join(" ").trim() || o.내용 || "판매";
      add(label, saleAmountOf(o), 1);
    });
    got.repairs.forEach(function (o) {
      var tags = tagsFrom(o.접수내용);
      var label = tags.length ? tags[0] : "정비";
      add(label, repairAmountOf(o), 1);
    });
    out.sort(function (a, b) { return b.amount - a.amount || b.count - a.count; });
    return out.slice(0, limit);
  }

  /* ============================================================
     고객 통합조회 — 이름 + 전화번호 뒷자리로 묶는다
     ============================================================ */
  function phoneTail(v, n) {
    var d = digits(v);
    return d ? d.slice(-(n || 8)) : "";
  }
  /* v58: 전화번호는 기록마다 키 이름이 다를 수 있다 — 판매·정비는 '전화번호',
     동의서 원본 시트는 '연락처'(서버가 전화번호로도 맞춰 주지만 예전 캐시·다른 원본도 받는다) */
  var TEL_KEYS = ["전화번호", "연락처", "phone", "휴대폰", "전화", "연락처(전화번호)", "tel"];
  function recTel(rec) {
    if (!rec) return "";
    for (var i = 0; i < TEL_KEYS.length; i++) {
      var v = rec[TEL_KEYS[i]];
      if (v !== undefined && v !== null && String(v).trim() !== "") return String(v).trim();
    }
    return "";
  }
  function customerKey(name, tel) {
    var n = String(name == null ? "" : name).replace(/\s+/g, "").trim();
    var t = phoneTail(tel, 8);
    if (!n && !t) return "";
    if (!n) return "tel|" + t;
    return n + "|" + t;
  }
  /* 판매·정비·동의서를 고객별로 묶는다.
     전화번호가 없는 기록은 같은 이름의 고객이 하나뿐일 때 그 고객에 합친다. */
  function customerBook(sales, repairs, consents) {
    var map = {}, out = [], loose = {};
    function group(key) {
      if (!map[key]) { map[key] = { key: key, name: "", tel: "", sales: [], repairs: [], consents: [] }; out.push(map[key]); }
      return map[key];
    }
    function push(kind, rec, dateF) {
      var name = String((rec && rec.고객명) || "").replace(/\s+/g, " ").trim();
      var tel = recTel(rec);
      if (!name && !digits(tel)) return;
      var k = customerKey(name, tel);
      var g;
      if (name && !digits(tel)) {
        /* 전화번호 없는 기록 — 같은 이름 고객이 하나면 거기에 붙인다 */
        var same = out.filter(function (x) { return x.name === name; });
        g = same.length === 1 ? same[0] : group(k);
        if (same.length > 1) g = group(k);
      } else {
        g = group(k);
      }
      if (!g.name && name) g.name = name;
      if (!g.tel && digits(tel)) g.tel = digits(tel);
      g[kind].push({ rec: rec, date: dateF ? normDate(rec[dateF]) : "" });
    }
    (sales || []).forEach(function (r) { push("sales", r, "계약일"); });
    (repairs || []).forEach(function (r) { push("repairs", r, "접수일"); });
    (consents || []).forEach(function (r) {
      var p = parseStamp(r.타임스탬프);
      push("consents", r, "");
      var last = map[customerKey(r.고객명, recTel(r))];
      if (last && p) last.consents[last.consents.length - 1].date = p.date;
    });
    out.forEach(function (g) {
      g.saleN = g.sales.length;
      g.repairN = g.repairs.length;
      g.consentN = g.consents.length;
      var unpaid = 0, saleTotal = 0, repTotal = 0, dates = [], lastSale = null, lastRep = null, cancelN = 0;
      g.sales.forEach(function (x) {
        if (x.date) dates.push(x.date);
        if (!lastSale || x.date >= (lastSale.date || "")) lastSale = x;
        if (isCanceled(x.rec)) { cancelN++; return; }
        unpaid += saleRestOf(x.rec); saleTotal += saleAmountOf(x.rec);
      });
      g.repairs.forEach(function (x) {
        if (x.date) dates.push(x.date);
        if (!lastRep || x.date >= (lastRep.date || "")) lastRep = x;
        if (isCanceled(x.rec)) { cancelN++; return; }
        unpaid += repairRestOf(x.rec); repTotal += repairAmountOf(x.rec);
      });
      g.consents.forEach(function (x) { if (x.date) dates.push(x.date); });
      dates.sort();
      g.unpaid = unpaid;
      g.saleTotal = saleTotal;
      g.repTotal = repTotal;
      g.total = saleTotal + repTotal;
      g.cancelN = cancelN;
      g.count = g.saleN + g.repairN + g.consentN;
      g.firstDate = dates[0] || "";
      g.lastDate = dates[dates.length - 1] || "";
      /* 가장 최근 자전거 — 마지막 정비/판매 기록의 수입사·모델명 */
      var pick = null;
      if (lastSale && lastRep) pick = (lastSale.date >= lastRep.date) ? lastSale.rec : lastRep.rec;
      else pick = (lastSale && lastSale.rec) || (lastRep && lastRep.rec) || null;
      g.brand = pick ? String(pick.수입사 || "") : "";
      g.model = pick ? String(pick.모델명 || "") : "";
      g.phone = g.tel ? phone(g.tel) : "";
    });
    out.sort(function (a, b) { return String(b.lastDate || "").localeCompare(String(a.lastDate || "")) || cmpText(a.name, b.name); });
    return out;
  }
  /* 고객 검색 — 이름 · 전화번호(뒤 4자리 포함) · 브랜드/모델 */
  function findCustomers(groups, q) {
    var list = groups || [];
    var tk = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
    if (!tk.length) return list.slice();
    return list.filter(function (g) {
      var hay = [
        g.name, g.phone, g.tel, g.brand, g.model,
        g.sales.map(function (x) { return [x.rec.수입사, x.rec.모델명].join(" "); }).join(" "),
        g.repairs.map(function (x) { return [x.rec.수입사, x.rec.모델명, x.rec.접수내용].join(" "); }).join(" ")
      ].join(" ").toLowerCase();
      var telHay = String(g.tel || "");
      for (var i = 0; i < tk.length; i++) {
        var t = tk[i].replace(/[^\d]/g, "");
        if (t && telHay.indexOf(t) >= 0) continue; /* 전화번호는 숫자만 비교 */
        if (hay.indexOf(tk[i]) < 0) return false;
      }
      return true;
    });
  }
  /* 고객 목록 필터 — all | unpaid | repair | sale | consent */
  function filterCustomers(groups, filter) {
    var list = groups || [];
    var f = String(filter || "all");
    if (f === "unpaid") return list.filter(function (g) { return g.unpaid > 0; });
    if (f === "repair") return list.filter(function (g) { return g.repairN > 0; });
    if (f === "sale") return list.filter(function (g) { return g.saleN > 0; });
    if (f === "consent") return list.filter(function (g) { return g.consentN > 0; });
    return list.slice();
  }
  /* 고객 목록 정렬 — recent(최근 방문순) | total(총 거래액순) | unpaid(미수금순) | count(건수순) */
  function sortCustomers(groups, key) {
    var arr = (groups || []).slice();
    var k = String(key || "recent");
    arr.sort(function (a, b) {
      var c = 0;
      if (k === "total") c = (b.total || 0) - (a.total || 0);
      else if (k === "unpaid") c = (b.unpaid || 0) - (a.unpaid || 0);
      else if (k === "count") c = (b.count || 0) - (a.count || 0);
      if(!c) c = String(b.lastDate || "").localeCompare(String(a.lastDate || ""));
      return c || cmpText(a.name, b.name);
    });
    return arr;
  }
  /* 고객 한 명의 시간순 이력 (최신 먼저) */
  function customerTimeline(g) {
    var rows = [];
    (g.sales || []).forEach(function (x) {
      rows.push({ kind: "sale", date: x.date, rec: x.rec, title: [x.rec.수입사, x.rec.모델명].filter(Boolean).join(" ") || "판매", amount: saleAmountOf(x.rec), rest: saleRestOf(x.rec), canceled: isCanceled(x.rec) });
    });
    (g.repairs || []).forEach(function (x) {
      rows.push({ kind: "repair", date: x.date, rec: x.rec, title: String(x.rec.접수내용 || "정비"), amount: repairAmountOf(x.rec), rest: repairRestOf(x.rec), canceled: isCanceled(x.rec) });
    });
    (g.consents || []).forEach(function (x) {
      rows.push({ kind: "consent", date: x.date, rec: x.rec, title: "정비동의서", amount: 0, rest: 0, canceled: false });
    });
    rows.sort(function (a, b) { return newestCompare(a.date, a.rec, b.date, b.rec); });
    return rows;
  }

  /* ============================================================
     이전 방문 이력 — 입력한 고객명·전화번호로 지난 고객 찾기 (v35)
     ============================================================ */
  /* 고객명은 공백을 지우고 정확히 같은 이름, 전화번호는 숫자만 비교해 끝자리 일치.
     - 전화번호는 4자리 이상일 때만 쓴다 (뒤 4자리 또는 전체 번호).
     - 이름과 번호가 둘 다 있으면 둘 다 맞는 고객을 먼저 찾고,
       그런 고객이 없으면 이름이 같은 고객을 찾는다 (번호가 바뀌었거나 번호 없는 기록).
     - 번호만 있으면 번호 끝자리로 찾는다. */
  function matchCustomers(groups, name, tel) {
    var list = groups || [];
    var n = String(name == null ? "" : name).replace(/\s+/g, "").toLowerCase();
    var t = digits(tel);
    var useTel = t.length >= 4;
    if (!n && !useTel) return [];
    function nameOk(g) { return String(g.name || "").replace(/\s+/g, "").toLowerCase() === n; }
    function telOf(g) { return digits(g.tel || g.phone || ""); }
    function telOk(g) {
      var d = telOf(g);
      return d.length >= t.length && d.slice(-t.length) === t;
    }
    if (n && useTel) {
      var both = list.filter(function (g) { return nameOk(g) && (telOk(g) || !telOf(g)); });
      if (both.length) return both;
      return list.filter(nameOk);
    }
    if (n) return list.filter(nameOk);
    return list.filter(telOk);
  }
  /* 고객들의 판매·정비 기록을 최신순으로 합친다 (동의서는 거래 방문이 아니므로 뺀다).
     취소된 기록은 취소 표시만 하고 미수금은 0으로 둔다. */
  function visitHistory(groups, limit) {
    var rows = [];
    (groups || []).forEach(function (g) {
      (g.sales || []).forEach(function (x) {
        var canceled = isCanceled(x.rec);
        rows.push({ kind: "sale", group: g, date: x.date, rec: x.rec, amount: saleAmountOf(x.rec), rest: canceled ? 0 : saleRestOf(x.rec), canceled: canceled });
      });
      (g.repairs || []).forEach(function (x) {
        var canceled = isCanceled(x.rec);
        rows.push({ kind: "repair", group: g, date: x.date, rec: x.rec, amount: repairAmountOf(x.rec), rest: canceled ? 0 : repairRestOf(x.rec), canceled: canceled });
      });
    });
    rows.sort(function (a, b) { return newestCompare(a.date, a.rec, b.date, b.rec); });
    return limit > 0 ? rows.slice(0, limit) : rows;
  }
  /* 고객명·전화번호로 찾은 이전 방문 이력 한 묶음 — 화면 패널이 그대로 쓴다 */
  function customerHistory(groups, name, tel, limit) {
    var hits = matchCustomers(groups, name, tel);
    var all = visitHistory(hits);
    var unpaid = 0, total = 0, saleN = 0, repairN = 0;
    hits.forEach(function (g) {
      unpaid += num(g.unpaid);
      total += num(g.total);
      saleN += (g.sales || []).length;
      repairN += (g.repairs || []).length;
    });
    return {
      groups: hits, rows: visitHistory(hits, limit), totalN: all.length,
      saleN: saleN, repairN: repairN, unpaid: unpaid, total: total,
      phone: hits.length ? (phone(hits[0].tel || hits[0].phone) || "") : ""
    };
  }

  /* ============================================================
     재고 변경 이력 (v36) — 기기 기록 + 시트 재고이력 탭을 합친다
     ============================================================ */
  /* 일시 문자열을 비교하기 좋게 맞춘다 — 앞뒤 공백·T 구분 없애고, 초가 빠졌으면 :00 으로.
     (기기 기록과 시트에서 읽은 값의 표시 형식이 조금 달라도 같은 건으로 묶는다) */
  function stockLogTimeKey(v) {
    var s = String(v == null ? "" : v).trim().replace("T", " ").replace(/\s+/g, " ");
    var m = /^(\d{4})[.\-/]\s*(\d{1,2})[.\-/]\s*(\d{1,2})\.?\s+(\d{1,2}):(\d{2})(?::(\d{2}))?/.exec(s);
    if (m) return m[1] + "-" + pad2(m[2]) + "-" + pad2(m[3]) + " " + pad2(m[4]) + ":" + m[5] + ":" + (m[6] || "00");
    return s;
  }
  /* 같은 이력인지 비교하는 키 (일시·모델·색상·사이즈·위치·변경전·변경후·차이) */
  function stockLogKey(l) {
    l = l || {};
    var diff = String(l.차이 == null ? "" : l.차이).trim();
    if (!diff) {
      var dd = num(l.변경후) - num(l.변경전);
      diff = (dd > 0 ? "+" : "") + dd;
    }
    return [
      stockLogTimeKey(l.일시), String(l.모델명 || "").trim(), String(l.색상 || "").trim(), String(l.사이즈 || "").trim(),
      String(l.위치 || "").trim(), num(l.변경전), num(l.변경후), diff
    ].join("|");
  }
  /* 기기(localStorage) 로그와 시트에서 받은 로그를 합친다 — 겹치는 줄은 한 번만, 일시 내림차순 */
  function mergeStockLogs(local, sheet) {
    var seen = {}, out = [];
    function add(l, fromSheet) {
      if (!l) return;
      var k = stockLogKey(l);
      if (seen[k]) return;
      seen[k] = 1;
      var o = {};
      for (var kk in l) if (l.hasOwnProperty(kk)) o[kk] = l[kk];
      o.변경전 = num(l.변경전);
      o.변경후 = num(l.변경후);
      o.synced = fromSheet ? true : (l.synced !== false);
      if (fromSheet) o.fromSheet = true;
      out.push(o);
    }
    (local || []).forEach(function (l) { add(l, false); });
    (sheet || []).forEach(function (l) { add(l, true); });
    out.sort(function (a, b) { return String(b.일시 || "").localeCompare(String(a.일시 || "")); });
    return out;
  }
  /* 검색어(모델명·수입사·위치·담당자·비고) + 위치 필터 */
  function filterStockLogs(rows, q, loc) {
    var tk = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
    return (rows || []).filter(function (l) {
      if (loc && String(l.위치 || "") !== String(loc)) return false;
      if (!tk.length) return true;
      var hay = [l.모델명, l.수입사, l.위치, l.담당자, l.비고, l.일시].join(" ").toLowerCase();
      for (var i = 0; i < tk.length; i++) if (hay.indexOf(tk[i]) < 0) return false;
      return true;
    });
  }

  /* ============================================================
     출퇴근 — 이벤트(출근·외출·복귀·퇴근)에서 상태·근무시간
     ============================================================ */
  var ATT_LABELS = ["출근", "외출", "복귀", "퇴근"];
  function hm(v) {
    var m = /^(\d{1,2}):(\d{2})/.exec(String(v == null ? "" : v).trim());
    if (!m) return null;
    var h = +m[1], mi = +m[2];
    if (h > 23 || mi > 59) return null;
    return h * 60 + mi;
  }
  function hmText(min) {
    var n = Math.max(0, Math.round(Number(min) || 0));
    var h = Math.floor(n / 60), m = n % 60;
    if (!n) return "0분";
    if (!h) return m + "분";
    return h + "시간" + (m ? " " + m + "분" : "");
  }
  /* [{label,time}] 또는 [[label,"HH:MM:SS"]] → [{label, at(분), time}] 시간순 */
  function attEvents(row) {
    var raw = row && row.events;
    if (typeof raw === "string") {
      try { raw = JSON.parse(raw); } catch (e) { raw = null; }
    }
    if (!raw || !raw.length) {
      raw = [];
      ["출근", "외출", "복귀", "퇴근"].forEach(function (k) {
        var t = row && row[k];
        if (t) raw.push([k, t]);
      });
    }
    var out = [];
    for (var i = 0; i < raw.length; i++) {
      var e = raw[i];
      var label = Array.isArray(e) ? e[0] : (e && e.label);
      var time = Array.isArray(e) ? e[1] : (e && e.time);
      if (ATT_LABELS.indexOf(String(label)) < 0) continue;
      var at = hm(time);
      if (at === null) continue;
      out.push({ label: String(label), at: at, time: String(time) });
    }
    out.sort(function (a, b) { return a.at - b.at; });
    return out;
  }
  /* 근무 분 — 출근→외출/퇴근 사이만 센다. 아직 안 끝났으면 nowMin 까지 센다. */
  function attMinutes(row, nowMin) {
    var ev = attEvents(row);
    var worked = 0, outing = 0, open = false, pending = null, inAt = null, outAt = null;
    for (var i = 0; i < ev.length; i++) {
      var e = ev[i];
      if (e.label === "출근") {
        if (pending === null) { pending = e.at; if (inAt === null) inAt = e.at; }
      } else if (e.label === "복귀") {
        if (pending === null) { pending = e.at; inAt = inAt === null ? e.at : inAt; }
      } else if (e.label === "외출") {
        if (pending !== null) { worked += Math.max(0, e.at - pending); pending = null; open = true; }
      } else if (e.label === "퇴근") {
        if (pending !== null) { worked += Math.max(0, e.at - pending); pending = null; }
        outAt = e.at;
        open = false;
      }
    }
    if (pending !== null) {
      open = true;
      var end = (nowMin === null || nowMin === undefined) ? pending : nowMin;
      worked += Math.max(0, end - pending);
    }
    /* 외출 시간 = 외출에서 복귀(또는 퇴근)까지 */
    var out = null;
    for (var j = 0; j < ev.length; j++) {
      if (ev[j].label === "외출" && out === null) out = ev[j].at;
      else if ((ev[j].label === "복귀" || ev[j].label === "퇴근") && out !== null) { outing += Math.max(0, ev[j].at - out); out = null; }
    }
    return {
      net: Math.max(0, Math.round(worked)), outing: Math.max(0, Math.round(outing)),
      /* gross = 출근~퇴근(또는 지금) 전체 — 시트 '근무시간'과 같은 기준 */
      gross: Math.max(0, Math.round((inAt === null ? 0 : ((outAt === null ? ((nowMin === null || nowMin === undefined) ? inAt : nowMin) : outAt) - inAt)))),
      inAt: inAt, outAt: outAt, open: open,
      state: attStateFrom(ev, open),
      count: ev.filter(function (e) { return e.label === "외출"; }).length
    };
  }
  function attStateFrom(ev, open) {
    if (!ev.length) return "출근 전";
    var last = ev[ev.length - 1];
    if (last.label === "퇴근") return "퇴근";
    if (last.label === "외출") return "외출중";
    if (open) return "근무중";
    return "퇴근";
  }
  function attStatus(row, nowMin) { return attMinutes(row, nowMin).state; }
  /* 지금 할 수 있는 동작 — 출근 / 외출 / 복귀 / 퇴근 */
  function attNextActions(row) {
    var st = attStatus(row);
    if (st === "출근 전") return ["출근"];
    if (st === "근무중") return ["외출", "퇴근"];
    if (st === "외출중") return ["복귀", "퇴근"];
    return ["출근"];
  }
  /* 월간 요약 — {days, net, outing, count, avg, byDay} */
  function attSummary(rows, month, nowMin, baseDate) {
    var key = String(month || "").slice(0, 7);
    var t = baseDate || today();
    var byDay = {}, days = 0, net = 0, gross = 0, outing = 0, count = 0;
    (rows || []).forEach(function (r) {
      var d = String((r && r.날짜) || "").slice(0, 10);
      if (!d || (key && d.slice(0, 7) !== key)) return;
      /* 오늘 기록만 '지금까지'로 계산하고, 지난 날의 안 끝난 기록은 그 날 마지막 시각 기준으로 둔다 */
      var m = attMinutes(r, d === t ? nowMin : null);
      byDay[d] = m;
      if (m.net > 0 || m.inAt !== null) days++;
      net += m.net;
      gross += m.gross;
      outing += m.outing;
      count += m.count;
    });
    return { days: days, net: net, gross: gross, outing: outing, count: count, avg: days ? Math.round(gross / days) : 0, byDay: byDay };
  }
  /* 오늘 이벤트에 하나 더한 새 목록 */
  function attAddEvent(row, label, timeText) {
    var ev = attEvents(row).map(function (e) { return [e.label, e.time]; });
    ev.push([String(label), String(timeText)]);
    return ev;
  }

  /* ---------------------------------------------------------- v61: 새 정비동의서 감지 · 알림 */
  /* 동의서 한 행의 키 — __key 가 있으면 그대로, 없으면 _row 로 'cr{행}' */
  function consentKeyOf(r) {
    if (!r) return "";
    if (r.__key) return String(r.__key);
    var rn = rowOf(r);
    return rn !== null ? "cr" + rn : "";
  }
  /* 목록의 동의서 키 집합 — 초기 baseline(이미 있던 동의서) 비교용 */
  function consentKeySet(list) {
    var o = {}, arr = list || [];
    for (var i = 0; i < arr.length; i++) { var k = consentKeyOf(arr[i]); if (k) o[k] = 1; }
    return o;
  }
  /* 알려진 키 집합(known)에 없던 새 동의서만 골라 최신(_row 큰 순)부터 돌려준다 */
  function newConsents(known, list) {
    var arr = (list || []).slice();
    arr.sort(function (a, b) { return (rowOf(b) || 0) - (rowOf(a) || 0) || ((b && b._ts) || 0) - ((a && a._ts) || 0); });
    var out = [];
    for (var i = 0; i < arr.length; i++) {
      var k = consentKeyOf(arr[i]);
      if (!k) continue;
      if (known && known[k]) continue;
      out.push(arr[i]);
    }
    return out;
  }
  /* v66: 음성 안내 문구 — 새 동의서가 한 건 이상이면 고정 문구 하나로 끝낸다
     (고객명·건수 등 뒤 문장 없음) */
  var CONSENT_ALERT_SPEECH = "새 정비동의서가 접수되었습니다";
  function consentAlertSpeech(list) {
    var arr = [], src = list || [];
    for (var i = 0; i < src.length; i++) { if (src[i] && (consentKeyOf(src[i]) || String(src[i].고객명 || "").trim())) arr.push(src[i]); }
    if (!arr.length) return "";
    return CONSENT_ALERT_SPEECH;
  }
  /* 알림 ON/OFF 저장값 해석 — 저장값이 없거나 '0'/'off'/'false' 가 아니면 기본 ON */
  function consentAlertPrefOn(raw) {
    var s = String(raw == null ? "" : raw).trim().toLowerCase();
    return !(s === "0" || s === "off" || s === "false");
  }
  /* v64: 알림 소리 크기 저장값 해석 — 0~100 정수 %, 없거나 잘못된 값이면 기본 100 */
  function consentVolParse(raw) {
    if (raw == null) return 100;
    var s = String(raw).trim();
    if (!s) return 100;
    var n = Number(s);
    if (!isFinite(n)) return 100;
    if (n < 0) n = 0;
    if (n > 100) n = 100;
    return Math.round(n);
  }
  /* v66: 알림 소리 크기 커브 — 0% 무음 · 1~20% 선형 상승 · 20%에서 일반 최대
     20~100% 구간은 음성(TTS)은 1.0 유지(브라우저 상한), 딩동 차임만 1.0 → 5.0 배율로 부스트 */
  var CONSENT_VOL_FULL = 20;    /* 일반 최대 지점 (%) */
  var CONSENT_CHIME_MAX = 5;    /* 100%에서 딩동 차임 게인 배율 */
  /* 음성(TTS) utterance.volume — 0.0~1.0, 20%부터 1.0 최대 */
  function consentTtsVol(pct) {
    var v = consentVolParse(pct);
    return Math.min(1, v / CONSENT_VOL_FULL);
  }
  /* 딩동 차임 게인 — 0% 0, 20% 1.0, 100% 5.0 (20% 위로는 선형 부스트) */
  function consentChimeGain(pct) {
    var v = consentVolParse(pct);
    return Math.min(CONSENT_CHIME_MAX, v / CONSENT_VOL_FULL);
  }
  /* 표시 문구 — 0% 🔇, 1~19% 🔉, 20% 🔊(일반 최대), 20% 초과는 🔊 + 부스트 표시 */
  function consentVolLabel(pct) {
    var v = consentVolParse(pct);
    if (v <= 0) return "🔇 0%";
    if (v < CONSENT_VOL_FULL) return "🔉 " + v + "%";
    return "🔊 " + v + "%" + (v > CONSENT_VOL_FULL ? " 부스트" : "");
  }

  /* v62: 사이드바 메뉴 순서 — 저장값 해석 · 기본 목록과 합치기 · 위/아래 이동 */
  function navOrderParse(raw) {
    if (Array.isArray(raw)) return raw.slice();
    if (typeof raw !== "string" || !raw) return [];
    try {
      var v = JSON.parse(raw);
      return Array.isArray(v) ? v : [];
    } catch (e) { return []; }
  }
  /* 저장된 순서(saved)를 기본 목록(defaults) 기준으로 정리한다.
     모르는 항목·중복은 빼고, 새로 생긴 기본 항목은 맨 뒤에 붙인다. */
  function navOrderMerge(saved, defaults) {
    var def = (defaults || []).slice();
    var out = [];
    (saved || []).forEach(function (id) {
      id = String(id == null ? "" : id);
      if (def.indexOf(id) < 0 || out.indexOf(id) >= 0) return;
      out.push(id);
    });
    def.forEach(function (id) { if (out.indexOf(id) < 0) out.push(id); });
    return out;
  }
  /* id 항목을 dir(-1 위 / +1 아래) 방향으로 한 칸 옮긴 새 목록을 돌려준다 (원본은 그대로) */
  function navOrderMove(list, id, dir) {
    var out = (list || []).slice();
    var i = out.indexOf(id);
    if (i < 0) return out;
    var j = i + (dir < 0 ? -1 : 1);
    if (j < 0 || j >= out.length) return out;
    out[i] = out[j];
    out[j] = id;
    return out;
  }

  /* v74: 정비 접수·판매 등록 2단(왼쪽 폼 · 오른쪽 이력 칸) 좌우 드래그 너비 계산
     · 기본 오른쪽 이력 칸 폭: CSS clamp(340px, 전체 - 1014px, 760px) → 넓은 화면에서 폼 약 1000px
     · 드래그 범위: 오른쪽 이력 260 ~ min(760, 전체의 55%), 왼쪽 폼 520 이상 */
  var SPLIT_GAP = 14, SPLIT_MIN_FORM = 520, SPLIT_MIN_SIDE = 260, SPLIT_MAX_SIDE = 760, SPLIT_MAX_RATIO = 0.55;
  function splitSideLimits(containerW) {
    var w = Number(containerW);
    if (!(w > 0)) return { min: SPLIT_MIN_SIDE, max: SPLIT_MAX_SIDE, gap: SPLIT_GAP };
    var maxByRatio = Math.floor(w * SPLIT_MAX_RATIO);
    var maxSide = Math.min(SPLIT_MAX_SIDE, maxByRatio, w - SPLIT_GAP - SPLIT_MIN_FORM);
    if (maxSide < SPLIT_MIN_SIDE) {
      /* 아주 좁은 2단(약 794px 미만)에서는 폼 최소 폭을 잠시 420px 까지 낮춰 드래그가 살아 있게 */
      maxSide = Math.min(maxByRatio, w - SPLIT_GAP - 420);
    }
    if (maxSide < SPLIT_MIN_SIDE) maxSide = SPLIT_MIN_SIDE;
    var minSide = Math.min(SPLIT_MIN_SIDE, maxSide);
    return { min: minSide, max: maxSide, gap: SPLIT_GAP };
  }
  function splitClampSide(side, containerW) {
    var lim = splitSideLimits(containerW);
    var n = Number(side);
    if (!isFinite(n)) return lim.min;
    n = Math.round(n);
    if (n < lim.min) n = lim.min;
    if (n > lim.max) n = lim.max;
    return n;
  }
  /* localStorage 에 저장해 둔 값 해석 — 비어 있거나 숫자가 아니면 null(기본값 사용) */
  function splitStoredSide(raw) {
    if (raw === null || raw === undefined || raw === "") return null;
    var n = Number(raw);
    if (!isFinite(n) || n <= 0) return null;
    return Math.round(n);
  }

  /* ============================================================
     v123: 발주 기록 (시트 '발주내역' 탭과 1:1 — 9열)
       A 날짜 | B 수입사 | C 구분 | D 품목명 | E 수량 | F 단가 | G 금액 | H 상태(발주완료/입고완료) | I 메모
     · 앱은 이 기기 localStorage 에만 저장하고, 시트 연동은 ymbike_ops_sync.gs v38 코드에만 준비해 둔다.
     · 검색: 공백·대소문자·x/× 무시 + 별명 사전(동의어) 자동 묶기
     · 품목명 자동완성: 기본 용품/부품 후보 + 이전에 한 번 입력한 품목명(자동 학습)
     ============================================================ */
  var ORDER_COLS = ["날짜", "수입사", "구분", "품목명", "수량", "단가", "금액", "상태", "메모"];
  var ORDER_TYPES = ["자전거", "타이어", "튜브", "슈즈", "부품", "용품", "기타"];
  var ORDER_STATUS = ["발주완료", "입고완료"];
  var ORDER_DONE = "입고완료";
  /* 별명 사전 — 같은 물건을 다르게 적어도 검색할 때 한 번에 잡히게 묶는다 */
  var ORDER_SYNONYMS = [
    ["컵홀더", "물통케이지", "보틀케이지"],
    ["후미등", "테일라이트", "리어라이트", "미등"],
    ["전조등", "라이트", "헤드라이트"],
    ["자물쇠", "락", "번호키", "와이어락"],
    ["펌프", "바람넣개", "에어펌프"],
    ["흙받이", "머드가드", "펜더"],
    ["거치대", "스탠드", "폰거치대"],
    ["짐받이", "랙", "리어랙"]
  ];
  /* 기본 품목 후보 — 재고표에 없는 잡자재도 1~2글자로 바로 고르게 */
  var ORDER_ITEM_DEFAULTS = [
    { name: "후미등", type: "용품" }, { name: "전조등", type: "용품" }, { name: "컵홀더", type: "용품" },
    { name: "벨", type: "용품" }, { name: "자물쇠", type: "용품" }, { name: "펌프", type: "용품" },
    { name: "거치대", type: "용품" }, { name: "짐받이", type: "용품" }, { name: "흙받이", type: "용품" },
    { name: "킥스탠드", type: "용품" }, { name: "물통", type: "용품" }, { name: "헬멧", type: "용품" },
    { name: "장갑", type: "용품" }, { name: "유아안장", type: "용품" },
    { name: "튜브 700×25", type: "튜브" }, { name: "튜브 700×28", type: "튜브" }, { name: "튜브 700×23", type: "튜브" },
    { name: "튜브 29\"", type: "튜브" }, { name: "튜브 27.5\"", type: "튜브" }, { name: "튜브 26\"", type: "튜브" }, { name: "튜브 20\"", type: "튜브" },
    { name: "브레이크 패드", type: "부품" }, { name: "체인 11단", type: "부품" }, { name: "체인 10단", type: "부품" }, { name: "체인 9단", type: "부품" },
    { name: "그립", type: "부품" }, { name: "안장", type: "부품" }, { name: "페달", type: "부품" },
    { name: "브레이크 케이블", type: "부품" }, { name: "변속 케이블", type: "부품" }, { name: "디스크 로터", type: "부품" }, { name: "바테이프", type: "부품" }
  ];
  /* 검색용 정규화 — 대소문자·공백·따옴표 무시, ×/✕ → x 로 통일 */
  function orderNormText(v) {
    return String(v == null ? "" : v).toLowerCase()
      .replace(/[\s\u00a0]+/g, "")
      .replace(/[×✕✖]/g, "x")
      .replace(/["'`\u2018\u2019\u201c\u201d]/g, "");
  }
  function orderQty(v) { var n = num(v); return n > 0 ? Math.floor(n) : 0; }
  function orderPrice(v) { var n = num(v); return n > 0 ? Math.floor(n) : 0; }
  function orderAmount(qty, price) { return orderQty(qty) * orderPrice(price); }
  function orderStatusOf(o) {
    return String((o && o.상태) == null ? "" : o.상태).trim() === ORDER_DONE ? ORDER_DONE : "발주완료";
  }
  function orderIsDone(o) { return orderStatusOf(o) === ORDER_DONE; }
  function orderNextStatus(o) { return orderIsDone(o) ? "발주완료" : ORDER_DONE; }
  /* 레코드 정리 — 9열 그대로의 필드만 돌려준다. 금액 = 수량 × 단가 */
  function orderNorm(o) {
    o = o || {};
    var qty = orderQty(o.수량), price = orderPrice(o.단가);
    var rawDate = String(o.날짜 == null ? "" : o.날짜).trim();
    var d = normDate(rawDate);
    var type = String(o.구분 == null ? "" : o.구분).trim();
    return {
      날짜: d || rawDate,
      수입사: String(o.수입사 == null ? "" : o.수입사).trim(),
      구분: type,
      품목명: String(o.품목명 == null ? "" : o.품목명).trim(),
      수량: qty,
      단가: price,
      금액: qty * price,
      상태: orderStatusOf(o),
      메모: String(o.메모 == null ? "" : o.메모).trim()
    };
  }
  /* 검색어가 속한 별명 묶음의 모든 말(정규화)을 돌려준다 */
  function orderSynonymsFor(qn) {
    var out = [];
    if (!qn) return out;
    for (var i = 0; i < ORDER_SYNONYMS.length; i++) {
      var g = ORDER_SYNONYMS[i].map(orderNormText);
      var hit = false;
      for (var j = 0; j < g.length; j++) {
        if (g[j] === qn || (qn.length >= 2 && g[j].indexOf(qn) >= 0)) { hit = true; break; }
      }
      if (!hit) continue;
      for (var k = 0; k < g.length; k++) if (out.indexOf(g[k]) < 0) out.push(g[k]);
    }
    return out;
  }
  /* 발주 한 건이 검색어에 맞는지 — 공백·대소문자·x/× 무시 + 별명 사전(동의어) 묶기.
     예) '물통케이지' → 품목명 '컵홀더' 매칭 · '700x25' → '700×25c' 매칭 */
  function orderSearchMatch(o, q) {
    var qn = orderNormText(q);
    if (!qn) return true;
    var qn2 = (/c$/.test(qn) && qn.length > 2) ? qn.slice(0, -1) : "";
    var fields = [o && o.품목명, o && o.수입사, o && o.구분, o && o.메모, o && o.상태, o && o.날짜];
    for (var i = 0; i < fields.length; i++) {
      var f = orderNormText(fields[i]);
      if (f.indexOf(qn) >= 0) return true;
      if (qn2 && f.indexOf(qn2) >= 0) return true;
    }
    var syn = orderSynonymsFor(qn);
    if (!syn.length) return false;
    var name = orderNormText(o && o.품목명);
    var memo = orderNormText(o && o.메모);
    for (var j = 0; j < syn.length; j++) {
      if (syn[j] === qn) continue;
      if (name.indexOf(syn[j]) >= 0) return true;
      if (memo && memo.indexOf(syn[j]) >= 0) return true;
    }
    return false;
  }
  /* 필터 — 월(YYYY-MM) · 구분 · 수입사 · 검색어 · 미입고만 */
  function orderFilter(list, opts) {
    opts = opts || {};
    var q = opts.q || "", month = opts.month || "", type = opts.type || "", supplier = opts.supplier || "";
    var notArrived = !!opts.notArrived;
    var out = [];
    (list || []).forEach(function (o) {
      if (!o) return;
      if (month && String(o.날짜 || "").slice(0, 7) !== month) return;
      if (type && String(o.구분 || "") !== type) return;
      if (supplier && String(o.수입사 || "") !== supplier) return;
      if (q && !orderSearchMatch(o, q)) return;
      if (notArrived && orderIsDone(o)) return;
      out.push(o);
    });
    return out;
  }
  /* 최신순 — 날짜 내림차순, 같은 날은 나중에 입력한 것(at) 먼저 */
  function orderSort(list) {
    return (list || []).slice().sort(function (a, b) {
      var da = normDate(a && a.날짜) || "", db = normDate(b && b.날짜) || "";
      if (da !== db) return db < da ? -1 : 1;
      var ta = Number(a && a.at) || 0, tb = Number(b && b.at) || 0;
      if (ta !== tb) return tb - ta;
      return 0;
    });
  }
  /* 요약 — 건수 · 총 수량 · 총 금액(단가 입력분) · 미입고 */
  function orderSummary(list) {
    var out = { count: 0, qty: 0, amount: 0, unpaid: 0 };
    (list || []).forEach(function (o) {
      if (!o) return;
      out.count++;
      out.qty += orderQty(o.수량);
      out.amount += orderQty(o.수량) * orderPrice(o.단가);
      if (!orderIsDone(o)) out.unpaid++;
    });
    return out;
  }
  /* 월별 드롭다운 항목 — 전체 · 이번 달 · 지난달 · 기록이 있는 그 밖의 달(최근 순) */
  function orderMonths(list, todayISO) {
    var thisM = monthKey(todayISO || today());
    var prevM = monthAdd(thisM, -1);
    var seen = {};
    seen[thisM] = 1; seen[prevM] = 1;
    var others = [];
    (list || []).forEach(function (o) {
      var k = String((o && o.날짜) || "").slice(0, 7);
      if (!/^\d{4}-\d{2}$/.test(k) || seen[k]) return;
      seen[k] = 1; others.push(k);
    });
    others.sort(function (a, b) { return b < a ? -1 : b > a ? 1 : 0; });
    var out = [
      { value: "", label: "전체 기간" },
      { value: thisM, label: "이번 달 (" + (+thisM.slice(5)) + "월)" },
      { value: prevM, label: "지난달 (" + (+prevM.slice(5)) + "월)" }
    ];
    others.forEach(function (k) { out.push({ value: k, label: k.slice(0, 4) + "년 " + (+k.slice(5)) + "월" }); });
    return out;
  }
  /* 기록에 나온 수입사만 (가나다순) */
  function orderSuppliers(list) {
    var out = [];
    (list || []).forEach(function (o) {
      var s = String((o && o.수입사) || "").trim();
      if (s && out.indexOf(s) < 0) out.push(s);
    });
    return out.sort(cmpText);
  }
  /* 품목명으로 구분을 짐작 — 자동완성에서 골랐을 때 칩을 대신 눌러 준다 */
  function orderTypeGuess(name) {
    var n = orderNormText(name);
    if (!n) return "";
    for (var i = 0; i < ORDER_ITEM_DEFAULTS.length; i++) {
      if (orderNormText(ORDER_ITEM_DEFAULTS[i].name) === n) return ORDER_ITEM_DEFAULTS[i].type;
    }
    if (n.indexOf("튜브") >= 0) return "튜브";
    if (/^\d{2,3}x\d/.test(n) || n.indexOf("타이어") >= 0) return "타이어";
    if (/라이트|후미등|전조등|물통케이지|컵홀더|보틀케이지|자물쇠|번호키|와이어락|벨|펌프|바람넣개|거치대|스탠드|짐받이|랙|흙받이|머드가드|펜더|킥스탠드|헬멧|장갑|물병|물통|유아안장|트레일러/.test(n)) return "용품";
    if (/체인|브레이크패드|그립|안장|페달|케이블|로터|바테이프|변속기|디레일러|크랭크|스포크/.test(n)) return "부품";
    return "";
  }
  /* 품목명 자동완성 순위 — 앞에서부터 일치 → 중간 일치 → 별명 사전 일치 */
  function orderSuggestRank(cands, q, limit) {
    limit = limit || 8;
    var list = cands || [];
    var qn = orderNormText(q);
    if (!qn) return list.slice(0, limit);
    var starts = [], has = [], syn = [];
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      var n = orderNormText(c && c.name);
      if (!n) continue;
      if (n.indexOf(qn) === 0) starts.push(c);
      else if (n.indexOf(qn) > 0) has.push(c);
      else if (orderSearchMatch({ 품목명: c.name }, q)) syn.push(c);
      if (starts.length >= limit && has.length >= limit) break;
    }
    return starts.concat(has, syn).slice(0, limit);
  }
  /* CSV 한 칸 — 쉼표·따옴표·줄바꿈이 있으면 따옴표로 감싼다 */
  function orderCsvCell(v) {
    var s = String(v == null ? "" : v);
    if (/[",\r\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
    return s;
  }
  /* CSV 백업 — 머리글은 시트 '발주내역' 9열과 같은 순서 */
  function orderCsv(rows) {
    var lines = [ORDER_COLS.join(",")];
    (rows || []).forEach(function (o) {
      lines.push(ORDER_COLS.map(function (c) { return orderCsvCell(o ? o[c] : ""); }).join(","));
    });
    return lines.join("\r\n");
  }
  function orderItemDefaults() {
    return ORDER_ITEM_DEFAULTS.map(function (d) { return { name: d.name, type: d.type }; });
  }

  var api = {
    DAY: DAY, LOCS: LOCS,
    pad2: pad2, toISO: toISO, today: today, normDate: normDate, fromISO: fromISO, addDays: addDays,
    dateTime: dateTime,
    diffDays: diffDays, ddayText: ddayText, monthKey: monthKey, monthLabel: monthLabel,
    weekday: weekday, dateText: dateText, shortDate: shortDate, parseStamp: parseStamp, isAgreed: isAgreed,
    digits: digits, num: num, comma: comma, won: won, wonOrDash: wonOrDash, man: man, phone: phone,
    repairTotals: repairTotals, saleTotals: saleTotals,
    /* v84 판매 다건 등록 */
    saleQtyNorm: saleQtyNorm, saleLineNet: saleLineNet, saleBatchPlan: saleBatchPlan,
    saleGroupMemo: saleGroupMemo, saleBatchNote: saleBatchNote,
    /* v87 정비 다건 등록 */
    repairLineNet: repairLineNet, repairBatchPlan: repairBatchPlan, repairBatchNote: repairBatchNote,
    /* v85 판매등록 사이즈·규격 선택 */
    saleSizeNorm: saleSizeNorm, saleModelRows: saleModelRows, saleSizeVariants: saleSizeVariants,
    saleSizeMatch: saleSizeMatch, saleVariantRow: saleVariantRow,
    search: search, sortList: sortList, cmpText: cmpText,
    taskSortDate: taskSortDate, sortDoneTasks: sortDoneTasks,
    stockOf: stockOf, stockSummary: stockSummary,
    stockAfterPush: stockAfterPush, stockDeltaState: stockDeltaState,
    STOCK_SORTS: STOCK_SORTS, stockSort: stockSort, stockKindCmp: stockKindCmp, stockVarCmp: stockVarCmp,
    /* v73 재고조정 인치수 필터 */
    WHEEL_ORDER: WHEEL_ORDER, wheelFromSize: wheelFromSize, wheelFromModel: wheelFromModel, wheelDefault: wheelDefault,
    wheelInch: wheelInch, wheelKey: wheelKey, stockWheelMap: stockWheelMap, wheelRank: wheelRank,
    sortInchKeys: sortInchKeys, inchLabel: inchLabel, stockInchSummary: stockInchSummary,
    WHEEL_ORDER_DESC: WHEEL_ORDER_DESC, displayModel: displayModel, displaySize: displaySize,
    /* v87 재고조정 같은 브랜드·모델명 그룹화 · v111 자연 숫자 정렬·그룹 키 정규화 */
    stockGroupNorm: stockGroupNorm, stockGroupKey: stockGroupKey, stockGroups: stockGroups, stockGroupLocText: stockGroupLocText, stockSeriesName: stockSeriesName,
    /* v122 제조사 빈 칸 자동 추론 */
    stockBrandBlank: stockBrandBlank, stockBrandInfer: stockBrandInfer, stockRowBrand: stockRowBrand,
    stockNatCmp: stockNatCmp, stockNatKey: stockNatKey, stockSizeRank: stockSizeRank, stockSizeCmp: stockSizeCmp, stockYearCmp: stockYearCmp, stockPickDisplay: stockPickDisplay,
    /* v97 타이어 재고 (브랜드 · 규격 · 수량 · 메모) */
    TIRE_MIN_DEFAULT: TIRE_MIN_DEFAULT, TIRE_OLD_SEED_SIZES: TIRE_OLD_SEED_SIZES, TIRE_SEED: TIRE_SEED, tireSeed: tireSeed, tireNorm: tireNorm, tireClone: tireClone,
    FOLD_TIRE_SEED: FOLD_TIRE_SEED, foldTireSeed: foldTireSeed,
    /* v112 슈즈 재고 (브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량 · 메모) */
    SHOES_SEED: SHOES_SEED, SHOES_LEGACY: SHOES_LEGACY, SHOES_HEADERS: SHOES_HEADERS, SHOE_GROUPS: SHOE_GROUPS, shoesSeed: shoesSeed, shoeGroupOf: shoeGroupOf, shoeGroupRank: shoeGroupRank,
    shoeNorm: shoeNorm, shoeClone: shoeClone, shoeVisible: shoeVisible, shoeSizeNum: shoeSizeNum, shoeSortRows: shoeSortRows, shoeMatch: shoeMatch,
    SHOE_COLOR_TONES: SHOE_COLOR_TONES, shoeColorChips: shoeColorChips, shoeRowTone: shoeRowTone,
    shoeLabel: shoeLabel, shoeIdentity: shoeIdentity, shoeSummary: shoeSummary, shoeFilter: shoeFilter, shoeGrouped: shoeGrouped, shoeFromCompact: shoeFromCompact,
    shoeMergeLocal: shoeMergeLocal, shoeFillPrices: shoeFillPrices,
    tireIsOldSeed: tireIsOldSeed, tireMinNum: tireMinNum, tireMinOf: tireMinOf, tireIsLow: tireIsLow, tireNeed: tireNeed, tireQtyOf: tireQtyOf,
    TIRE_BRAND_CHIPS: TIRE_BRAND_CHIPS, FOLD_BRAND_CHIPS: FOLD_BRAND_CHIPS, tireLabel: tireLabel, tireIdentity: tireIdentity, tireMigrate: tireMigrate,
    tireVisible: tireVisible, tireShort: tireShort, tireShortBadge: tireShortBadge, tireSummary: tireSummary,
    tireOrderList: tireOrderList, tireFromCompact: tireFromCompact, tireMergeLocal: tireMergeLocal,
    /* v99 타이어 인치수 그룹 · 검색 · 필터 */
    TIRE_GROUPS: TIRE_GROUPS, tireSizeGroup: tireSizeGroup, tireGroupLabel: tireGroupLabel,
    tireGrouped: tireGrouped, tireGroupSummary: tireGroupSummary, tireMatch: tireMatch, tireFilter: tireFilter,
    /* v107 타이어 그룹 안 정렬 — 같은 브랜드 묶음 → 규격 자연 숫자순 */
    tireBrandSortKey: tireBrandSortKey, tireBrandRank: tireBrandRank, tireBrandCompare: tireBrandCompare,
    tireSpecSortKey: tireSpecSortKey, tireSpecCompare: tireSpecCompare, tireSortRows: tireSortRows,
    /* v109 타이어 4대 브랜드 이름 색상 키 */
    TIRE_BRAND_TONES: TIRE_BRAND_TONES, tireBrandTone: tireBrandTone,
    /* v101 타이어 부족 기준 일괄 설정 */
    tireBulkTargets: tireBulkTargets, tireBulkMin: tireBulkMin,
    sumField: sumField, onDate: onDate, monthSeries: monthSeries, rank: rank, uniq: uniq,
    isBlankCell: isBlankCell, amountFromText: amountFromText, repairAmountOf: repairAmountOf, saleAmountOf: saleAmountOf,
    tagsFrom: tagsFrom, tagsJoin: tagsJoin, rowOf: rowOf, mergeByRow: mergeByRow,
    partPrice: partPrice, parsePartTagPrice: parsePartTagPrice, partsTotal: partsTotal,
    partInlineMatch: partInlineMatch, partInlineAmount: partInlineAmount, partTagSheetText: partTagSheetText, partsSheetText: partsSheetText, repricePartTags: repricePartTags,
    /* v92 판매 용품 판매 태그 */
    goodsFreeSplit: goodsFreeSplit, goodsParse: goodsParse, goodsText: goodsText, goodsTotal: goodsTotal,
    goodsMemoLines: goodsMemoLines, goodsProgressMemo: goodsProgressMemo,
    /* v102 수정 저장 — 진행메모 용품 블록 분리 */
    saleMemoGoodsSplit: saleMemoGoodsSplit, saleStockNoteLine: saleStockNoteLine,
    splitPayMemo: splitPayMemo, payMemoJoin: payMemoJoin, payTerms: payTerms,
    partOrderNames: partOrderNames, orderPartPrices: orderPartPrices, moveItem: moveItem, cleanNames: cleanNames,
    applyRowPatch: applyRowPatch, statusToSheet: statusToSheet, statusField: statusField, expectFields: expectFields,
    updatePayload: updatePayload, deletePayload: deletePayload, afterDeleteRows: afterDeleteRows,
    /* 매출현황 */
    monthStart: monthStart, monthEnd: monthEnd, monthAdd: monthAdd, rangeOf: rangeOf, inRange: inRange,
    isCanceled: isCanceled, saleRestOf: saleRestOf, repairRestOf: repairRestOf,
    revenueRows: revenueRows, revenueKpis: revenueKpis, dailySeries: dailySeries, monthlySeries: monthlySeries,
    /* v76 결제수단 분류 · 카드/현금 정산 */
    PAY_CATS: PAY_CATS, payCatKey: payCatKey, classifyPayText: classifyPayText,
    payCategoryOf: payCategoryOf, revenuePayBreakdown: revenuePayBreakdown,
    calendarGrid: calendarGrid, cellLines: cellLines, topItems: topItems,
    /* 고객 통합조회 */
    phoneTail: phoneTail, customerKey: customerKey, customerBook: customerBook, findCustomers: findCustomers, recTel: recTel,
    filterCustomers: filterCustomers, sortCustomers: sortCustomers,
    customerTimeline: customerTimeline, newestCompare: newestCompare, stampMs: stampMs,
    /* 이전 방문 이력 (v35) */
    matchCustomers: matchCustomers, visitHistory: visitHistory, customerHistory: customerHistory,
    /* 재고 변경 이력 (v36) */
    stockLogKey: stockLogKey, mergeStockLogs: mergeStockLogs, filterStockLogs: filterStockLogs,
    /* 출퇴근 */
    ATT_LABELS: ATT_LABELS, hm: hm, hmText: hmText, attEvents: attEvents, attMinutes: attMinutes,
    attStatus: attStatus, attNextActions: attNextActions, attSummary: attSummary, attAddEvent: attAddEvent,
    /* v61 새 동의서 알림 */
    consentKeyOf: consentKeyOf, consentKeySet: consentKeySet, newConsents: newConsents,
    consentAlertSpeech: consentAlertSpeech, consentAlertPrefOn: consentAlertPrefOn,
    consentVolParse: consentVolParse, consentTtsVol: consentTtsVol, consentChimeGain: consentChimeGain, consentVolLabel: consentVolLabel,
    CONSENT_VOL_FULL: CONSENT_VOL_FULL, CONSENT_CHIME_MAX: CONSENT_CHIME_MAX,
    /* v62 사이드바 메뉴 순서 */
    navOrderParse: navOrderParse, navOrderMerge: navOrderMerge, navOrderMove: navOrderMove,
    /* v74 폼·이력 2단 좌우 드래그 */
    SPLIT_GAP: SPLIT_GAP, splitSideLimits: splitSideLimits, splitClampSide: splitClampSide, splitStoredSide: splitStoredSide,
    /* v79 금액 버튼 수정 · 판매 내역 높이 조절 */
    MONEY_BTNS_DEFAULT: MONEY_BTNS_DEFAULT, moneyBtnLabel: moneyBtnLabel, moneyAmountParse: moneyAmountParse,
    moneyAmountList: moneyAmountList, moneyPctList: moneyPctList,
    SALE_INLINE_H_MIN: SALE_INLINE_H_MIN, SALE_INLINE_H_MAX: SALE_INLINE_H_MAX, SALE_INLINE_H_DEF: SALE_INLINE_H_DEF,
    saleInlineClampH: saleInlineClampH, saleInlineStoredH: saleInlineStoredH,
    /* v105 상단 화면 크기 — 자동(1680px 기준) · 70~100% */
    UI_SCALE_MIN: UI_SCALE_MIN, UI_SCALE_MAX: UI_SCALE_MAX, UI_SCALE_DESIGN_W: UI_SCALE_DESIGN_W,
    UI_SCALE_PRESETS: UI_SCALE_PRESETS, uiScaleAuto: uiScaleAuto, uiScaleParse: uiScaleParse,
    uiScaleResolve: uiScaleResolve, uiScaleStep: uiScaleStep,
    /* v123 발주 기록 (발주내역 9열) */
    ORDER_COLS: ORDER_COLS, ORDER_TYPES: ORDER_TYPES, ORDER_STATUS: ORDER_STATUS, ORDER_DONE: ORDER_DONE,
    ORDER_SYNONYMS: ORDER_SYNONYMS, ORDER_ITEM_DEFAULTS: ORDER_ITEM_DEFAULTS, orderItemDefaults: orderItemDefaults,
    orderNormText: orderNormText, orderQty: orderQty, orderPrice: orderPrice, orderAmount: orderAmount,
    orderStatusOf: orderStatusOf, orderIsDone: orderIsDone, orderNextStatus: orderNextStatus, orderNorm: orderNorm,
    orderSynonymsFor: orderSynonymsFor, orderSearchMatch: orderSearchMatch, orderFilter: orderFilter, orderSort: orderSort,
    orderSummary: orderSummary, orderMonths: orderMonths, orderSuppliers: orderSuppliers,
    orderTypeGuess: orderTypeGuess, orderSuggestRank: orderSuggestRank, orderCsvCell: orderCsvCell, orderCsv: orderCsv
  };

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  g.OpsCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
