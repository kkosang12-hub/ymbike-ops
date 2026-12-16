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

  /* ---------------------------------------------------------- 기록 수정·시트 행(_row) */
  /* 태그 문자열("튜브교환, 변속세팅") ↔ 배열 — "25,000"처럼 숫자 사이 콤마는 나누지 않는다 */
  function tagsFrom(v) {
    var s = String(v == null ? "" : v).replace(/(\d),(?=\d)/g, "$1\u0000");
    return s.split(/[,，\n]/).map(function (x) { return x.replace(/\u0000/g, ",").trim(); }).filter(Boolean);
  }
  function tagsJoin(list) {
    return uniq((list || []).map(function (s) { return String(s == null ? "" : s).trim(); }).filter(Boolean)).join(", ");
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
  function parsePartTagPrice(tag, partPrices) {
    var raw = String(tag == null ? "" : tag).trim();
    if (!raw) return 0;
    var amount = "(?:(\\d+(?:\\.\\d+)?)\\s*만\\s*원?|(\\d{1,3}(?:,\\d{3})+|\\d+)\\s*원|(\\d{1,3}(?:,\\d{3})+|\\d+))$";
    var spaced = new RegExp("^(.+?)[\\s·:]+" + amount);
    var unspaced = new RegExp("^(.+?[^\\d.\\s·:xX])" + amount);
    var m = spaced.exec(raw) || unspaced.exec(raw);
    if (m) {
      var v = 0;
      if (m[2] !== undefined) {
        v = Math.round(parseFloat(m[2]) * 10000);
      } else if (m[3] !== undefined) {
        v = num(m[3]);
      } else if (m[4] !== undefined) {
        v = num(m[4]);
        if (v < 500) v = 0;
      }
      if (v > 0) return v;
    }
    return partPrice(partPrices, raw);
  }
  function partsTotal(prices, tags) {
    var s = 0;
    (tags || []).forEach(function (t) { s += parsePartTagPrice(t, prices); });
    return s;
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
      return s;
    }
    if (type === "sale") {
      if (s === "상담중") return "1.고객내방상담";
      if (s === "계약완료") return "2.담당자발주";
      if (s === "입고대기") return "3.입고대기";
      if (s === "출고대기") return "6.통보/출고대기";
      if (s === "출고완료") return "7.출고/인수완료";
      return s;
    }
    return s;
  }
  /* 상태 변경이 시트 어느 열에 들어가는지 (값은 statusToSheet 로 바꿔 보낸다) */
  function statusField(type, status) {
    return { key: type === "repair" ? "작업진행사항" : "구분", value: statusToSheet(type, status) };
  }
  /* 안전 확인용 — 앱이 보고 있던 원래 값 (시트가 그새 바뀌면 수정을 거부한다) */
  function expectFields(type, rec) {
    var keys = type === "task" ? ["진행업무"] : ["고객명", "모델명"];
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

  var api = {
    DAY: DAY, LOCS: LOCS,
    pad2: pad2, toISO: toISO, today: today, fromISO: fromISO, addDays: addDays,
    diffDays: diffDays, ddayText: ddayText, monthKey: monthKey, monthLabel: monthLabel,
    weekday: weekday, dateText: dateText, shortDate: shortDate, parseStamp: parseStamp, isAgreed: isAgreed,
    digits: digits, num: num, comma: comma, won: won, wonOrDash: wonOrDash, man: man, phone: phone,
    repairTotals: repairTotals, saleTotals: saleTotals,
    search: search, sortList: sortList, cmpText: cmpText,
    stockOf: stockOf, stockSummary: stockSummary,
    sumField: sumField, onDate: onDate, monthSeries: monthSeries, rank: rank, uniq: uniq,
    tagsFrom: tagsFrom, tagsJoin: tagsJoin, rowOf: rowOf, mergeByRow: mergeByRow,
    partPrice: partPrice, parsePartTagPrice: parsePartTagPrice, partsTotal: partsTotal,
    applyRowPatch: applyRowPatch, statusToSheet: statusToSheet, statusField: statusField, expectFields: expectFields,
    updatePayload: updatePayload
  };

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  g.OpsCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
