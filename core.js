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
  function fromISO(iso) {
    var m = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(String(iso || ""));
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
  function monthKey(iso) { return /^\d{4}-\d{2}/.test(String(iso || "")) ? String(iso).slice(0, 7) : ""; }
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
  function sortList(list, key, f) {
    f = f || {};
    var arr = list.slice();
    var d = function (o) { return String(o[f.date] || ""); };
    switch (key) {
      case "old":
        arr.sort(function (a, b) { return d(a).localeCompare(d(b)) || (a._ts || 0) - (b._ts || 0); });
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
        arr.sort(function (a, b) { return d(b).localeCompare(d(a)) || (b._ts || 0) - (a._ts || 0); });
    }
    return arr;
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

  /* ---------------------------------------------------------- 집계 */
  function sumField(list, f) {
    var s = 0;
    for (var i = 0; i < list.length; i++) s += num(list[i][f]);
    return s;
  }
  function onDate(list, f, iso) {
    return list.filter(function (o) { return String(o[f] || "").slice(0, 10) === iso; });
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

  var api = {
    DAY: DAY, LOCS: LOCS,
    pad2: pad2, toISO: toISO, today: today, fromISO: fromISO, addDays: addDays,
    diffDays: diffDays, ddayText: ddayText, monthKey: monthKey, monthLabel: monthLabel,
    weekday: weekday, dateText: dateText, shortDate: shortDate,
    digits: digits, num: num, comma: comma, won: won, wonOrDash: wonOrDash, man: man, phone: phone,
    repairTotals: repairTotals, saleTotals: saleTotals,
    search: search, sortList: sortList, cmpText: cmpText,
    stockOf: stockOf, stockSummary: stockSummary,
    sumField: sumField, onDate: onDate, monthSeries: monthSeries, rank: rank, uniq: uniq
  };

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  g.OpsCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
