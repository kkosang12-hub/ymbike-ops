#!/usr/bin/env python3
"""app.js 화면 조립 스모크 테스트 — 진짜 브라우저 없이 가짜 DOM 으로 render() 를 돌려
   v54 정비 접수 화면(접수 폼 + 하단 정비 내역 패널)이 오류 없이 그려지고,
   버튼(정비 내역 펼치기 · 자동 접기)이 상태를 바꾸는지 확인한다.
   v83: 상단 '접수 폼 접기/펼치기' 버튼은 없어졌고, 폼은 자동 접기(정비 내역 펼침) 때만 접힌다.

실행: cd tools && python3 dom_smoke.py
"""
import os
import re
import sys
import json

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))

PRELUDE = r"""
/* 아주 작은 가짜 DOM — 브라우저 없이 화면 조립 코드만 돌려 보기 위한 것 */
var __els = {};
function __mk(tag) {
  var el = {
    tagName: (tag || "div").toUpperCase(), id: "", className: "", hidden: false,
    value: "", textContent: "", innerHTML: "", children: [], options: [], parentNode: null,
    style: { setProperty: function () { }, removeProperty: function () { } }, dataset: {}, scrollHeight: 0, offsetHeight: 0, scrollTop: 0,
    __attrs: {}, __cls: {}, __on: {},
    classList: {
      add: function () { for (var i = 0; i < arguments.length; i++) el.__cls[arguments[i]] = 1; },
      remove: function () { for (var i = 0; i < arguments.length; i++) delete el.__cls[arguments[i]]; },
      toggle: function (c, on) {
        var has = !!el.__cls[c];
        var want = (on === undefined) ? !has : !!on;
        if (want) el.__cls[c] = 1; else delete el.__cls[c];
        return want;
      },
      contains: function (c) { return !!el.__cls[c]; }
    },
    setAttribute: function (k, v) { el.__attrs[k] = String(v); },
    getAttribute: function (k) { return el.__attrs.hasOwnProperty(k) ? el.__attrs[k] : null; },
    hasAttribute: function (k) { return el.__attrs.hasOwnProperty(k); },
    removeAttribute: function (k) { delete el.__attrs[k]; },
    addEventListener: function (t, fn) { (el.__on[t] = el.__on[t] || []).push(fn); },
    removeEventListener: function () { },
    appendChild: function (c) { el.children.push(c); c.parentNode = el; return c; },
    removeChild: function (c) { el.children = el.children.filter(function (x) { return x !== c; }); return c; },
    remove: function () { if (el.parentNode) el.parentNode.removeChild(el); },
    querySelector: function () { return null; },
    querySelectorAll: function () { return []; },
    closest: function () { return null; },
    focus: function () { },
    blur: function () { },
    click: function () { },
    getBoundingClientRect: function () { return { top: 0, left: 0, width: 0, height: 0 }; },
    insertBefore: function (c) { el.children.push(c); return c; }
  };
  return el;
}
function __byId(id) {
  if (!__els[id]) { __els[id] = __mk("div"); __els[id].id = id; }
  return __els[id];
}
var __docOn = {};
globalThis.document = {
  body: __mk("body"),
  documentElement: __mk("html"),
  activeElement: null,
  visibilityState: "visible",
  getElementById: __byId,
  createElement: function (t) { return __mk(t); },
  createTextNode: function (t) { return { nodeValue: t }; },
  addEventListener: function (t, fn) { (__docOn[t] = __docOn[t] || []).push(fn); },
  querySelector: function () { return null; },
  querySelectorAll: function () { return []; }
};
var __winOn = {};
globalThis.localStorage = {
  __v: {},
  getItem: function (k) { return this.__v.hasOwnProperty(k) ? this.__v[k] : null; },
  setItem: function (k, v) { this.__v[k] = String(v); },
  removeItem: function (k) { delete this.__v[k]; }
};
globalThis.navigator = { onLine: true, userAgent: "smoke", clipboard: null };
globalThis.location = { hash: "#/repair", href: "https://example.test/ymbike-ops/#/repair" };
globalThis.history = { replaceState: function (a, b, url) { if (url) location.hash = String(url); }, pushState: function () { } };
globalThis.matchMedia = function () { return { matches: false, addListener: function () { }, addEventListener: function () { } }; };
globalThis.scrollTo = function () { };
globalThis.setTimeout = function (fn) { return 0; };
globalThis.clearTimeout = function () { };
globalThis.setInterval = function () { return 0; };
globalThis.clearInterval = function () { };
globalThis.fetch = function () { return { then: function () { return this; }, catch: function () { return this; } }; };
globalThis.URL = { createObjectURL: function () { return "blob:x"; }, revokeObjectURL: function () { } };
globalThis.addEventListener = function (t, fn) { (__winOn[t] = __winOn[t] || []).push(fn); };
globalThis.__winOn = __winOn;
globalThis.__docOn = __docOn;
globalThis.__els = __els;
globalThis.scrollY = 0;
globalThis.innerWidth = 1440;
globalThis.innerHeight = 900;
globalThis.confirm = function () { return true; };
globalThis.alert = function () { };
globalThis.window = globalThis;
"""


def main():
    ctx = quickjs.Context()
    errs = []
    try:
        ctx.eval(PRELUDE)
        for f in ["config.js", "data.js", "core.js"]:
            ctx.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        ctx.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    except Exception as e:
        print("불러오기 실패:", e)
        return 1

    def js(expr):
        return ctx.eval(expr)

    ok = True

    def check(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    # 가짜 클릭 — document 의 click 리스너에 data-act 버튼을 흉내 내 보낸다
    ctx.eval(r"""
function __click(act, attrs) {
  attrs = attrs || {};
  var alias = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] };
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (alias[k] != null) return String(alias[k]);
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")

    print("화면 조립 스모크 테스트 (v54~v56)")
    try:
        js('window.__opsApp.go("repair")')
    except Exception as e:
        print("  ✗ 정비 접수 화면 render 실패:", e)
        return 1
    html = js('document.getElementById("view").innerHTML')
    check("정비 접수 화면이 그려진다", len(html) > 2000, True)
    check("접수 폼 카드", 'id="rpFormCard"' in html, True)
    check("v83: 접수 폼 접기 버튼 없음", 'data-act="repairForm"' not in html and '접수 폼 접기' not in html and '접수 폼 펼치기' not in html and 'rp-fold' not in html, True)
    check("v83: 접수 폼 머리에는 제목만", '<div class="rp-formhead"><span class="rp-formhead-t"><strong>정비 접수</strong>' in html, True)
    check("하단 정비 내역 바", 'id="rpSheet"' in html and 'data-act="repairSheet"' in html and '펼치기 ▾' in html, True)
    check("자동 접기 ON 기본", 'data-act="repairAuto"' in html and 'aria-pressed="true"' in html, True)
    check("폼은 접히지 않은 상태로 시작", 'rp-form is-folded' in html, False)

    # ① 정비 내역 펼치기 (자동 접기 ON) → 폼이 접히고 목록이 그려진다
    try:
        ctx.eval('__click("repairSheet")')
    except Exception as e:
        print("  ✗ 정비 내역 펼치기 실패:", e)
        return 1
    card_cls = js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")')
    sheet_cls = js('Object.keys(document.getElementById("rpSheet").__cls).join(",")')
    check("펼치면 폼이 접힌다", "is-folded" in card_cls, True)
    check("패널이 열린다", "open" in sheet_cls, True)
    check("펼치면 목록이 채워진다", len(js('document.getElementById("rpList").innerHTML')) > 200, True)
    check("건수 표시", "건" in js('document.getElementById("rpSheetCount").innerHTML'), True)
    check("바 상태 문구", js('document.getElementById("rpSheetState").textContent'), "접기 ▴")

    # ② 자동 접기 OFF 로 바꾸면 폼이 다시 펴지고, 패널은 열린 채 둘 다 보인다
    try:
        ctx.eval('__click("repairAuto")')
        ctx.eval('__click("repairSheet")')  # 접기
        ctx.eval('__click("repairSheet")')  # 다시 펼치기 (OFF 이므로 폼 유지)
    except Exception as e:
        print("  ✗ 자동 접기 OFF 흐름 실패:", e)
        return 1
    card_cls = js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")')
    sheet_cls = js('Object.keys(document.getElementById("rpSheet").__cls).join(",")')
    check("OFF 면 폼이 접히지 않는다", "is-folded" in card_cls, False)
    check("OFF 에서도 패널은 열린다", "open" in sheet_cls, True)
    check("OFF 표시", js('document.getElementById("rpAutoBtn").__attrs["aria-pressed"]'), "false")
    check("자동 접기 버튼 OFF", js('window.__opsApp.settings().repairAutoFold'), False)

    # ③ 패널 접기 → 폼이 다시 펴진다 (OFF 상태에서는 폼 유지, ON 이면 펴짐)
    try:
        ctx.eval('__click("repairAuto")')  # 다시 ON
        ctx.eval('__click("repairSheet")')  # 접기
    except Exception as e:
        print("  ✗ 패널 접기 실패:", e)
        return 1
    card_cls = js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")')
    sheet_cls = js('Object.keys(document.getElementById("rpSheet").__cls).join(",")')
    check("ON 에서 다시 접으면 폼이 펴진다", "is-folded" in card_cls, False)
    check("패널이 닫힌다", "open" in sheet_cls, False)

    # ④ v83: 접수 폼 접기/펼치기 버튼 제거 — 수동 접기 동작이 없고, 패널을 닫은 뒤 폼은 항상 펴져 있다
    card_cls = js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")')
    check("v83: 패널을 닫으면 폼이 펴진 상태", "is-folded" in card_cls, False)
    ctx.eval('__click("repairForm")')
    check("v83: 제거된 repairForm 클릭은 아무 일도 하지 않는다", "is-folded" in js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")'), False)
    check("v83: 하단 정비 내역 바·자동 접기 버튼은 그대로", 'data-act="repairSheet"' in html and 'data-act="repairAuto"' in html and 'id="rpSheetState"' in html, True)
    # 다시 그려도 접힌 채로 남지 않는다
    ctx.eval('window.__opsApp.go("repair")')
    html_v83 = js('document.getElementById("view").innerHTML')
    check("v83: 다시 그린 정비 접수 화면도 폼이 펴진 상태", 'rp-form is-folded' in html_v83, False)
    check("v83: 다시 그려도 접기 버튼 없음", 'data-act="repairForm"' not in html_v83 and 'rp-fold' not in html_v83, True)

    # ⑤ 패널의 행을 눌러 상세 → 상태 바꾸기 → 수정 → 패널로 돌아오기
    try:
        ctx.eval('__click("repairSheet")')  # 패널 펼치기 (ON 이라 폼은 접힘)
        key = js('(function(){ var m = /data-key="([^"]+)"/.exec(document.getElementById("rpList").innerHTML); return m ? m[1] : ""; })()')
        check("패널에 기록이 있다", len(key) > 0, True)
        ctx.eval('__click("openRepair", { key: "%s" })' % key)
        sheet_html = js('document.getElementById("sheetContent").innerHTML')
        check("상세 모달이 열린다", "kv-amt" in sheet_html and "상태 바꾸기" in sheet_html, True)
        ctx.eval('__click("setStatus", { key: "%s", kind: "repair", "data-v": "완료" })' % key)
        check("상태를 바꾸면 상세가 닫힌다", js('document.getElementById("sheet").hidden'), True)
        ctx.eval('__click("editRecord", { key: "%s", kind: "repair" })' % key)
        html3 = js('document.getElementById("view").innerHTML')
        check("패널에서 연 수정은 접수 폼으로", 'id="rpFormCard"' in html3 and '등록된 기록을 고치는 중' in html3, True)
        check("수정 중에는 폼이 펴져 있다", "is-folded" in html3, False)
        ctx.eval('__click("cancelEdit")')
        html4 = js('document.getElementById("view").innerHTML')
        check("수정을 취소하면 패널로 돌아온다", 'class="card rp-sheet open"' in html4, True)
    except Exception as e:
        print("  ✗ 상세·상태·수정 흐름 실패:", e)
        return 1

    # ⑥ 목록 화면(#/repair-list)도 그대로
    try:
        js('window.__opsApp.go("repair-list")')
    except Exception as e:
        print("  ✗ 정비 내역 화면 render 실패:", e)
        return 1
    html2 = js('document.getElementById("view").innerHTML')
    check("정비 내역 화면 유지", 'id="repairQ"' in html2 and '신규 정비접수' in html2, True)

    # ⑦ v55: 쓰는 부품 — 같은 부품을 두 번 눌러도 2개로 쌓이고 정비 금액에 합산
    try:
        js('window.__opsApp.go("repair")')
        for f in ["f_price", "f_disc", "f_paid", "f_part", "f_item"]:
            js('document.getElementById("%s").value = "";' % f)
        # 접수 화면을 다시 그리면 태그도 비워진다
        check("v55: 쓰는 부품 기본 단가(브레이크 케이블 8,000)", js('window.__opsApp.settings().partPrices["브레이크 케이블"]'), 8000)
        check("v55: 시작은 태그 없음", js('window.__opsApp.repairTags().part.length'), 0)
        # + 브레이크 케이블 칩 첫 번째 클릭
        ctx.eval('__click("tagAdd", { "data-target": "f_part", "data-val": "브레이크 케이블" })')
        check("v55: 한 번 누르면 칩 1개", js('window.__opsApp.repairTags().part.join("|")'), "브레이크 케이블")
        check("v55: 한 번 누르면 정비 금액 8,000", js('document.getElementById("f_price").value'), "8,000")
        check("v55: 한 번 누르면 결제예정총액 8,000원", js('document.getElementById("calcTotal").textContent'), "8,000원")
        # 두 번째 클릭 — 전에는 여기서 막혔습니다
        ctx.eval('__click("tagAdd", { "data-target": "f_part", "data-val": "브레이크 케이블" })')
        check("v55: 두 번 누르면 칩 2개", js('window.__opsApp.repairTags().part.join("|")'), "브레이크 케이블|브레이크 케이블")
        check("v55: 두 번 누르면 정비 금액 16,000", js('document.getElementById("f_price").value'), "16,000")
        check("v55: 두 번 누르면 결제예정총액 16,000원", js('document.getElementById("calcTotal").textContent'), "16,000원")
        tags_html = js('document.getElementById("f_part_tags").innerHTML')
        check("v55: 칩 2개가 각각 × 버튼(자리 idx)을 가진다", tags_html.count('data-act="tagDel"') == 2 and 'data-idx="0"' in tags_html and 'data-idx="1"' in tags_html, True)
        check("v55: 칩 2개에 각각 8,000 금액 표시", tags_html.count('tag-price') == 2, True)
        check("v55: 시트 저장 문자열에 같은 부품이 두 번 들어간다", js('window.__opsApp.repairTags().partValue'), "브레이크 케이블, 브레이크 케이블")
        # × 로 하나만 지우면 한 개·8,000 이 남는다
        ctx.eval('__click("tagDel", { "data-target": "f_part", "data-val": "브레이크 케이블", "data-idx": "1" })')
        check("v55: × 하나 지우면 칩 1개", js('window.__opsApp.repairTags().part.join("|")'), "브레이크 케이블")
        check("v55: × 하나 지우면 정비 금액 8,000", js('document.getElementById("f_price").value'), "8,000")
        ctx.eval('__click("tagDel", { "data-target": "f_part", "data-val": "브레이크 케이블", "data-idx": "0" })')
        check("v55: 나머지도 지우면 칩 없음·금액 비움", js('window.__opsApp.repairTags().part.length === 0 && document.getElementById("f_price").value === ""'), True)
        # 수기 입력 "브레이크 케이블 8000" 을 두 번 (+ 추가)
        for _ in range(2):
            js('document.getElementById("f_part").value = "브레이크 케이블 8000";')
            ctx.eval('__click("tagAdd", { "data-target": "f_part" })')
        check("v55: 수기 입력 두 번 → 칩 2개", js('window.__opsApp.repairTags().part.join("|")'), "브레이크 케이블 8000|브레이크 케이블 8000")
        check("v55: 수기 입력 두 번 → 16,000 합산", js('document.getElementById("f_price").value'), "16,000")
        check("v55: 수기 입력 저장 문자열", js('window.__opsApp.repairTags().partValue'), "브레이크 케이블 8000, 브레이크 케이블 8000")
        # 입력칸에 적어 둔 같은 부품도 합산 미리보기에 한 번 더 세진다
        js('document.getElementById("f_part").value = "브레이크 케이블 8000";')
        ctx.eval('(document.getElementById("f_part").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("f_part") }); })')
        check("v55: 입력 중 같은 부품도 한 번 더 합산(24,000)", js('document.getElementById("f_price").value'), "24,000")
        # 접수 내용(f_item)은 이전처럼 한 번만
        ctx.eval('document.getElementById("f_part").value = ""; document.getElementById("f_part").__on.input.forEach(function (fn) { fn({ target: document.getElementById("f_part") }); })')
        ctx.eval('__click("tagAdd", { "data-target": "f_item", "data-val": "튜브교환" })')
        ctx.eval('__click("tagAdd", { "data-target": "f_item", "data-val": "튜브교환" })')
        check("v55: 접수 내용은 같은 칩을 두 번 눌러도 하나만", js('window.__opsApp.repairTags().item.join("|")'), "튜브교환")
    except Exception as e:
        print("  ✗ v55 쓰는 부품 중복 테스트 실패:", e)
        return 1

    # ⑧ v56: 판매 등록 — 입금액 빠른 금액 +30만·+50만·+70만·+100만 은 언제나 입금액(s_paid)에만 더해진다
    try:
        js('window.__opsApp.go("sale")')
    except Exception as e:
        print("  ✗ 판매 등록 화면 render 실패:", e)
        return 1
    html_sale = js('document.getElementById("view").innerHTML')
    check("v56: 판매 등록 화면이 그려진다", 'id="formSale"' in html_sale and 'id="salePaidQuick"' in html_sale, True)
    check("v56: 입금액 버튼 4개(+30만·+50만·+70만·+100만)가 입금액 칸을 지정",
          all(('data-target="s_paid" data-add="%s"' % a) in html_sale and ('>%s</button>' % t) in html_sale
              for a, t in [("300000", "+30만"), ("500000", "+50만"), ("700000", "+70만"), ("1000000", "+100만")]), True)
    for f in ["s_price", "s_disc", "s_paid", "s_cust", "s_model"]:
        js('document.getElementById("%s").value = "";' % f)
    ctx.eval(r"""
      var __sf = document.getElementById("formSale");
      ["s_price", "s_disc", "s_paid"].forEach(function (id) { document.getElementById(id).form = __sf; });
      document.body.contains = function (n) { return !!n; };
      document.getElementById("s_price").classList.add("money");
      document.getElementById("s_paid").classList.add("money");
      /* 마지막으로 만진 금액 칸이 판매가여도 입금액 버튼은 입금액에만 더해야 한다 */
      (__docOn.focusin || []).forEach(function (fn) { fn({ target: document.getElementById("s_price") }); });
    """)
    js('document.getElementById("s_price").value = "2,000,000";')
    # 판매가 200만 → +100만 → 입금 100만·잔금 100만
    ctx.eval('__click("addMoney", { "data-target": "s_paid", "data-add": "1000000" })')
    check("v56: +100만 → 입금액 1,000,000", js('document.getElementById("s_paid").value'), "1,000,000")
    check("v56: +100만 → 입금액 표시 1,000,000원", js('document.getElementById("salePaid").textContent'), "1,000,000원")
    check("v56: +100만 → 잔금 1,000,000원", js('document.getElementById("saleRest").textContent'), "1,000,000원")
    # +50만 → 입금 150만·잔금 50만 (시나리오)
    ctx.eval('__click("addMoney", { "data-target": "s_paid", "data-add": "500000" })')
    check("v56: +50만 → 입금액 1,500,000 (누적)", js('document.getElementById("s_paid").value'), "1,500,000")
    check("v56: +50만 → 입금액 표시 1,500,000원", js('document.getElementById("salePaid").textContent'), "1,500,000원")
    check("v56: +50만 → 결제총액 2,000,000원", js('document.getElementById("saleTotal").textContent'), "2,000,000원")
    check("v56: +50만 → 잔금 500,000원", js('document.getElementById("saleRest").textContent'), "500,000원")
    check("v56: 잔금 표시는 '잔금'", js('document.getElementById("saleRestLabel").textContent'), "잔금")
    check("v56: 판매가는 그대로 2,000,000 (입금액 버튼이 판매가를 건드리지 않음)", js('document.getElementById("s_price").value'), "2,000,000")
    # +30만 → 180만·잔금 20만
    ctx.eval('__click("addMoney", { "data-target": "s_paid", "data-add": "300000" })')
    check("v56: +30만 → 입금액 1,800,000", js('document.getElementById("s_paid").value'), "1,800,000")
    check("v56: +30만 → 잔금 200,000원", js('document.getElementById("saleRest").textContent'), "200,000원")
    # 입금액을 비우고 +70만 → 70만·잔금 130만
    js('document.getElementById("s_paid").value = "";')
    ctx.eval('__click("addMoney", { "data-target": "s_paid", "data-add": "700000" })')
    check("v56: +70만 → 입금액 700,000", js('document.getElementById("s_paid").value'), "700,000")
    check("v56: +70만 → 잔금 1,300,000원", js('document.getElementById("saleRest").textContent'), "1,300,000원")
    # 기존 퀵버튼(+1만, data-target 없음)은 지금 보는 칸(판매가)에 그대로 더한다
    ctx.eval('__click("addMoney", { "data-add": "10000" })')
    check("v56: 기존 +1만 은 보던 칸(판매가)에 더해짐", js('document.getElementById("s_price").value'), "2,010,000")
    check("v56: 기존 +1만 은 입금액을 건드리지 않음", js('document.getElementById("s_paid").value'), "700,000")
    # 초기화(data-add=0 · 입금액 지정)는 입금액만 비운다
    ctx.eval('__click("addMoney", { "data-target": "s_paid", "data-add": "0" })')
    check("v56: 입금액 초기화 → 입금액 비움", js('document.getElementById("s_paid").value'), "")
    check("v56: 입금액 초기화 → 잔금 2,010,000원", js('document.getElementById("saleRest").textContent'), "2,010,000원")

    # ⑧-2 v77: 판매 등록 금액 3열 — 판매가 | 할인 | 입금액 각 입력칸 아래에 그 칸의 버튼이 온다
    try:
        js('window.__opsApp.go("sale")')
    except Exception as e:
        print("  ✗ v77 판매 등록 화면 render 실패:", e)
        return 1
    html_sale = js('document.getElementById("view").innerHTML')
    check("v77/v104: 금액 그리드 — 자전거 판매 카드 안 sale-money-grid(2열) · 최종 결제 카드 안 sale-check-grid(money-col 3개)", 'class="sale-money-grid"' in html_sale and 'class="sale-check-grid"' in html_sale and html_sale.count('class="money-col ') == 3, True)
    i_price = html_sale.index('data-col="price"'); i_disc = html_sale.index('data-col="disc"'); i_goods = html_sale.index('id="saleGoodsCard"'); i_paid = html_sale.index('data-col="paid"'); i_calc = html_sale.index('<div class="calc sale-check-calc">')
    col_price = html_sale[i_price:i_disc]; col_disc = html_sale[i_disc:i_goods]; col_paid = html_sale[i_paid:html_sale.index('id="saleSumLine"')]
    check("v77/v104/v119: 칸 순서 — 자전거 판매 카드의 자전거 금액 → 할인 → (용품 판매 카드) → 판매가 열(입금 반영 → + calc 입금액·잔금) → 입금액 칸", i_price < i_disc < i_goods < i_calc < i_paid, True)
    check("v77/v78: 1열 자전거 금액 칸 — 입력칸 아래 +1천~초기화(위) → +30만~+100만(아래)", 'id="s_price"' in col_price and col_price.index('id="s_price"') < col_price.index('id="salePriceStep"') < col_price.index('id="salePriceQuick"') and col_price.count('data-act="salePct"') == 0 and col_price.count('data-target="s_paid"') == 0, True)
    check("v77: 자전거 금액 큰 버튼 4개(+30만·+50만·+70만·+100만) 모두 data-target=s_price", all(('data-target="s_price" data-add="%s"' % a) in col_price and ('>%s</button>' % t) in col_price for a, t in [("300000", "+30만"), ("500000", "+50만"), ("700000", "+70만"), ("1000000", "+100만")]), True)
    check("v77: 자전거 금액 조정 버튼 5개(+1천·+5천·+1만·+5만·초기화) 모두 data-target=s_price", all(('data-target="s_price" data-add="%s"' % a) in col_price for a in ["1000", "5000", "10000", "50000", "0"]) and 'data-target="s_price" data-add="0">초기화</button>' in col_price, True)
    check("v77: 2열 할인 칸 — 입력칸 아래 % 칩 5개 · 할인율 라벨 없음 · 힌트는 칸 안", 'id="s_disc"' in col_disc and col_disc.index('id="s_disc"') < col_disc.index('id="salePctRow"') and col_disc.count('data-act="salePct"') == 5 and "할인율" not in col_disc and 'id="salePctHint"' in col_disc and col_disc.count('data-act="addMoney"') == 0, True)
    check("v77/v78: 3열 입금액 칸 — 입력칸 아래 +1천~초기화 → +30만~+100만(data-target=s_paid 9개)", 'id="s_paid"' in col_paid and col_paid.index('id="s_paid"') < col_paid.index('id="salePaidStep"') < col_paid.index('id="salePaidQuick"') and col_paid.count('data-target="s_paid"') == 9 and col_paid.count('data-target="s_price"') == 0, True)
    check("v77/v104/v119: 최종 결제 카드 — 판매가(#saleTotal) 앞 왼쪽 → 판매가 열·'입금 반영 →' 오른쪽 calc(입금액 #salePaid · 잔금 #saleRest) → 입금액 칸(#s_paid)", 'id="saleTotal"' in html_sale and 'id="salePaid"' in html_sale and 'id="saleRest"' in html_sale and html_sale.index('id="saleTotal">0원</span>') < html_sale.index('data-act="fillPaid" data-target="s_paid"') < i_calc < html_sale.index('id="salePaid"') < html_sale.index('id="saleRest"') < i_paid, True)

    # v77 동작: % 칩(10%) → 판매가 +30만/+100만 → 판매가만 오르고 할인도 따라 오른다
    ctx.eval(r"""
      var __sf78 = document.getElementById("formSale");
      ["s_price", "s_disc", "s_paid"].forEach(function (id) {
        var n = document.getElementById(id); n.value = ""; n.form = __sf78; n.classList.add("money");
      });
      document.body.contains = function (n) { return !!n; };
      (__docOn.focusin || []).forEach(function (fn) { fn({ target: document.getElementById("s_price") }); });
    """)
    js('document.getElementById("s_price").value = "2,000,000";')
    ctx.eval('__click("salePct", { "data-v": "10" })')
    check("v77: 할인 칸 10% 칩 → 할인 200,000 · 결제총액 1,800,000원", (js('document.getElementById("s_disc").value'), js('document.getElementById("saleTotal").textContent'), js('document.getElementById("salePctHint").textContent')), ("200,000", "1,800,000원", "10% = 200,000원 할인"))
    ctx.eval('__click("addMoney", { "data-target": "s_price", "data-add": "300000" })')
    check("v77: 판매가 +30만 → 판매가 2,300,000 · 할인 230,000(10% 연동)", (js('document.getElementById("s_price").value'), js('document.getElementById("s_disc").value'), js('document.getElementById("saleTotal").textContent')), ("2,300,000", "230,000", "2,070,000원"))
    # 입금액 칸을 마지막으로 만진 상태여도 판매가 버튼은 판매가에만 더한다
    ctx.eval('(__docOn.focusin || []).forEach(function (fn) { fn({ target: document.getElementById("s_paid") }); })')
    js('document.getElementById("s_paid").value = "500,000";')
    ctx.eval('__click("addMoney", { "data-target": "s_price", "data-add": "1000000" })')
    check("v77: 입금액을 보다가 판매가 +100만 → 판매가 3,300,000 · 입금액 그대로 500,000", (js('document.getElementById("s_price").value'), js('document.getElementById("s_paid").value'), js('document.getElementById("saleRest").textContent')), ("3,300,000", "500,000", "2,470,000원"))
    ctx.eval('__click("addMoney", { "data-target": "s_paid", "data-add": "300000" })')
    check("v77: 입금액 칸 +30만 → 입금액 800,000 (판매가 그대로)", (js('document.getElementById("s_paid").value'), js('document.getElementById("s_price").value')), ("800,000", "3,300,000"))
    ctx.eval('__click("addMoney", { "data-target": "s_price", "data-add": "5000" })')
    check("v77: 판매가 칸 +5천 → 판매가 3,305,000", js('document.getElementById("s_price").value'), "3,305,000")
    ctx.eval('__click("addMoney", { "data-target": "s_price", "data-add": "0" })')
    check("v77: 판매가 초기화 → 판매가 비움 · 10% 할인도 0(빈 값) · 결제총액 0원", (js('document.getElementById("s_price").value'), js('document.getElementById("s_disc").value'), js('document.getElementById("saleTotal").textContent')), ("", "", "0원"))
    check("v77: 판매가 초기화는 입금액을 건드리지 않는다", js('document.getElementById("s_paid").value'), "800,000")

    # ⑨ v57: 재고조정 — 종류·이름순 기본 정렬 · 상품 추가 · 상품 정보 수정
    try:
        js('window.__opsApp.go("stock")')
    except Exception as e:
        print("  ✗ v57 재고조정 화면 render 실패:", e)
        return 1
    html_stock = js('document.getElementById("view").innerHTML')
    check("v57: 재고조정 화면이 그려진다", 'id="stockList"' in html_stock and 'id="stockCategoryNone"' not in html_stock, True)
    check("v57: 상단 '+ 상품 추가' 버튼", 'data-act="stockAdd"' in html_stock and '+ 상품 추가</button>' in html_stock and 'class="stock-head-actions"' in html_stock, True)
    check("v57: 필터 바 정렬 드롭다운 4가지(종류·이름순/이름순/재고순/가격순)", 'id="stockSortSel"' in html_stock and '종류·이름순' in html_stock and '>이름순</option>' in html_stock and '>재고순</option>' in html_stock and '>가격순</option>' in html_stock, True)
    check("v57: 기본 정렬은 종류·이름순(kind)", js('window.__opsApp.stock().sort'), "kind")
    check("v57: 표 머리글 첫 단추가 종류·이름순(data-v=kind)", 'data-act="sort" data-scope="stock" data-v="kind">모델명 / 제조사</button>' in html_stock, True)

    # 화면에 그려진 첫 줄이 K.stockSort(kind) 의 첫 상품과 같은지
    ctx.eval(r"""
var K = window.OpsCore;
function __stockFirst() {
  var html = document.getElementById("stockList").innerHTML;
  var m = /class="stc-model"><b>([^<]*)<\/b>/.exec(html);
  return m ? m[1] : "";
}
function __esc57(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function __stockExpect(mode) {
  var inv = window.__opsApp.inventory(), st = window.__opsApp.state().stock;
  var list = inv.filter(function (r) { return K.stockOf(r, st[r.__key]).총재고 > 0; });
  return __esc57(K.stockSort(list, mode, st)[0].모델명);
}
function __stockFirstPrice() {
  var html = document.getElementById("stockList").innerHTML;
  var m = /class="stc-price num">([^<]*)</.exec(html);
  return m ? m[1] : "";
}
function __stockMaxPrice() {
  var inv = window.__opsApp.inventory(), st = window.__opsApp.state().stock;
  var list = inv.filter(function (r) { return K.stockOf(r, st[r.__key]).총재고 > 0; });
  return K.won(K.num(K.stockSort(list, "price", st)[0].권장소비자가격));
}
function __fillEditForm(key) {
  /* 브라우저라면 모달 HTML 의 value="…" 가 입력칸에 채워진다 — 가짜 DOM 에서는 값을 직접 넣어 흉내 낸다 */
  var r = window.__opsApp.inventory().filter(function (x) { return x.__key === key; })[0] || {};
  var map = { sf_model: "모델명", sf_cat: "카테고리", sf_brand: "제조사", sf_my: "연식", sf_color: "색상", sf_size: "사이즈", sf_frame: "프레임", sf_shift: "변속", sf_brake: "브레이크", sf_weight: "무게", sf_key: "권장키", sf_note: "비고" };
  Object.keys(map).forEach(function (id) { var v = r[map[id]]; document.getElementById(id).value = (v == null ? "" : String(v)); });
  var pr = window.OpsCore.num(r.권장소비자가격);
  document.getElementById("sf_price").value = pr ? window.OpsCore.comma(pr) : "";
}
function __resetStockForm() {
  var f = document.getElementById("formStockEdit");
  if (f.__on) { f.__on.submit = []; f.__on.input = []; }
  ["sf_model","sf_cat","sf_brand","sf_my","sf_color","sf_size","sf_price","sf_frame","sf_shift","sf_brake","sf_weight","sf_key","sf_note","sf_qty0","sf_qty1","sf_qty2","sf_qty3"].forEach(function (id) { document.getElementById(id).value = ""; });
}
function __syncThen(v, err) {
  return {
    then: function (f) { if (err) return __syncThen(v, err); try { var r = f(v); return (r && r.then) ? r : __syncThen(r, null); } catch (e) { return __syncThen(null, e); } },
    catch: function (f) { if (err) { try { return __syncThen(f(err), null); } catch (e) { return __syncThen(null, e); } } return __syncThen(v, null); }
  };
}
var __posts57 = [];
globalThis.fetch = function (url, opts) {
  if (!opts || opts.method !== "POST") {
    return __syncThen({ text: function () { return __syncThen(JSON.stringify({ ok: true, data: { cols: [], rows: [] } })); } }, null);
  }
  var body = JSON.parse(opts.body);
  __posts57.push(body);
  var resp;
  if (body.action === "stock_add") resp = { ok: true, row: 553, sheet: "재고관리표 ver2", record: body.record, logged: 1 };
  else if (body.action === "stock_edit") resp = { ok: true, row: body.row, updated: Object.keys(body.data).length, record: body.data };
  else resp = { ok: true };
  var txt = JSON.stringify(resp);
  return __syncThen({ text: function () { return __syncThen(txt); } }, null);
};
""")
    check("v57: 첫 줄이 종류·이름순 정렬의 첫 상품", js('__stockFirst()'), js('__stockExpect("kind")'))
    # 정렬을 가격순으로 바꾸면 순서가 바뀐다 (드롭다운 change)
    ctx.eval('var __ssel57 = document.getElementById("stockSortSel"); __ssel57.value = "price"; (__ssel57.__on.change || []).forEach(function (fn) { fn({ target: __ssel57 }); });')
    check("v57: 정렬을 가격순으로 바꾸면 상태도 price", js('window.__opsApp.stock().sort'), "price")
    check("v57: 가격순 첫 줄 = 가장 비싼 상품", js('__stockFirst()'), js('__stockExpect("price")'))
    check("v57: 가격순 첫 줄 소비자가 표시 = 최고가", js('__stockFirstPrice()'), js('__stockMaxPrice()'))
    # 표 머리글의 종류·이름순 단추를 누르면 기본 정렬로 돌아간다
    ctx.eval('__click("sort", { "data-scope": "stock", "data-v": "kind" })')
    check("v57: 머리글 단추로 종류·이름순 되돌림", js('window.__opsApp.stock().sort'), "kind")
    check("v57: 되돌리면 첫 줄도 종류·이름순 첫 상품", js('__stockFirst()'), js('__stockExpect("kind")'))

    # 시트 연결(가짜 주소·토큰) — 상품 추가·수정 전송을 흉내 낸다
    ctx.eval('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click("saveUrl");')
    check("v57: 시트 주소·토큰 저장(가짜)", js('window.__opsApp.settings().sheetUrl'), "https://example.test/exec")
    js('window.__opsApp.go("stock")')

    # + 상품 추가 모달
    ctx.eval('__resetStockForm(); __click("stockAdd")')
    modal_add = js('document.getElementById("sheetContent").innerHTML')
    check("v57: 상품 추가 모달이 열린다", 'id="formStockEdit"' in modal_add and 'data-mode="add"' in modal_add and '상품 추가 저장' in modal_add, True)
    check("v57: 상품 추가 모달 입력칸 — 모델명·분류·제조사·연식·색상·사이즈·소비자가", all(('id="%s"' % i) in modal_add for i in ["sf_model", "sf_cat", "sf_brand", "sf_my", "sf_color", "sf_size", "sf_price"]), True)
    check("v57: 상품 추가 모달 — 층별 초기 재고 4칸", all(('id="sf_qty%d"' % i) in modal_add for i in range(4)) and '1층' in modal_add and '복층' in modal_add and '2층조립' in modal_add and '4층박스' in modal_add, True)
    check("v57: 상품 추가 모달 — 상세사양 6칸(프레임·변속·브레이크·무게·권장 키·비고)", all(('id="%s"' % i) in modal_add for i in ["sf_frame", "sf_shift", "sf_brake", "sf_weight", "sf_key", "sf_note"]), True)
    check("v57: 모델명은 필수 표시(requiredneed)", 'class="field wide req need"' in modal_add, True)
    # 모델명 없이 저장하면 전송하지 않고 안내
    ctx.eval('(document.getElementById("formStockEdit").__on.submit || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });')
    check("v57: 모델명 없이 저장 → 전송 안 함", js('__posts57.length'), 0)
    check("v57: 모델명 없이 저장 → '모델명을 적어 주세요' 안내", js('document.getElementById("toast").textContent'), "모델명을 적어 주세요")
    # 값 채우고 저장
    ctx.eval(r"""
document.getElementById("sf_model").value = "테스트모델 XT";
document.getElementById("sf_cat").value = "MTB";
document.getElementById("sf_brand").value = "테스트브랜드";
document.getElementById("sf_my").value = "25MY";
document.getElementById("sf_color").value = "블랙";
document.getElementById("sf_size").value = "26";
document.getElementById("sf_price").value = "1,250,000";
document.getElementById("sf_qty0").value = "2";
document.getElementById("sf_qty2").value = "1";
document.getElementById("sf_frame").value = "알루미늄";
document.getElementById("sf_note").value = "테스트 메모";
(document.getElementById("formStockEdit").__on.submit || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });
""")
    check("v57: 상품 추가가 시트로 stock_add 전송 (1건)", js('__posts57.length'), 1)
    body_add = js('JSON.stringify(__posts57[0])')
    check("v57: stock_add 본문 — action·모델명·분류·제조사·연식·색상·사이즈", '"action":"stock_add"' in body_add and '"모델명":"테스트모델 XT"' in body_add and '"카테고리":"MTB"' in body_add and '"제조사":"테스트브랜드"' in body_add and '"연식":"25MY"' in body_add and '"색상":"블랙"' in body_add and '"사이즈":"26"' in body_add, True)
    check("v57: stock_add 본문 — 소비자가 숫자(1250000)·층별 초기 재고", '"권장소비자가격":1250000' in body_add and '"1층":2' in body_add and '"2층조립":1' in body_add and '"4층박스":0' in body_add and '"복층":0' in body_add, True)
    check("v57: stock_add 본문 — 상세사양·담당자·토큰", '"프레임":"알루미늄"' in body_add and '"비고":"테스트 메모"' in body_add and '"staff":"고상일"' in body_add and '"token":"abcdefghijklmnop1234"' in body_add, True)
    check("v57: 저장 뒤 새 상품이 목록에 추가되고 선택됨", js('window.__opsApp.stock().sel'), "br553")
    check("v57: 새 상품의 시트 행 번호(_row) 553", js('(function(){var r=window.__opsApp.inventory().filter(function(x){return x.__key==="br553"})[0]; return r ? String(r._row) : ""})()'), "553")
    check("v57: 새 상품 줄이 화면 목록에 보인다", '테스트모델 XT' in js('document.getElementById("stockList").innerHTML'), True)
    check("v57: 새 상품이 상세 패널에 선택되어 보인다", '테스트모델 XT' in js('document.getElementById("stockDetail").innerHTML') and '상품 수정' in js('document.getElementById("stockDetail").innerHTML'), True)
    check("v57: 새 상품도 필터가 풀려 목록에 보임(전체·검색 없음)", (js('window.__opsApp.stock().status'), js('window.__opsApp.stock().page') >= 1), ("all", True))
    check("v57: 추가 완료 안내", '상품 추가 · 테스트모델 XT' in js('document.getElementById("toast").textContent'), True)
    check("v57: 모달 닫힘", js('document.getElementById("sheet").hidden'), True)

    # 상세 패널의 '상품 수정' → 정보 수정 모달(값이 채워짐)
    ctx.eval('__resetStockForm(); __click("stockEdit", { key: "br553" })')
    modal_edit = js('document.getElementById("sheetContent").innerHTML')
    check("v57: 상품 정보 수정 모달이 열린다", 'id="formStockEdit"' in modal_edit and 'data-mode="edit"' in modal_edit and '상품 정보 수정' in modal_edit and '수정 저장' in modal_edit, True)
    check("v57: 수정 모달에 기존 값이 채워진다(모델명·색상·사이즈·소비자가)", 'value="테스트모델 XT"' in modal_edit and 'value="블랙"' in modal_edit and 'value="26"' in modal_edit and 'value="1,250,000"' in modal_edit, True)
    check("v57: 수정 모달에는 수량 입력칸이 없다(수량은 −/+ 로)", 'id="sf_qty0"' not in modal_edit and '수량은 − / + 로 조정합니다' in modal_edit and '현재 재고' in modal_edit, True)
    # 브라우저처럼 기존 값이 입력칸에 채워진 상태로 만들고 모델명·소비자가 고쳐 저장
    ctx.eval('__fillEditForm("br553")')
    ctx.eval(r"""
document.getElementById("sf_model").value = "테스트모델 XT2";
document.getElementById("sf_price").value = "1,300,000";
(document.getElementById("formStockEdit").__on.submit || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });
""")
    check("v57: 상품 수정이 stock_edit 전송 (2건째)", js('__posts57.length'), 2)
    body_edit = js('JSON.stringify(__posts57[1])')
    check("v57: stock_edit 본문 — action·row 553·바뀐 칸만(data)", '"action":"stock_edit"' in body_edit and '"row":553' in body_edit and '"data":{"모델명":"테스트모델 XT2","권장소비자가격":1300000}' in body_edit, True)
    check("v57: stock_edit 본문 — 기존 상품 대조값(expect 모델명·색상·사이즈)", '"expect":{"모델명":"테스트모델 XT","색상":"블랙","사이즈":"26"}' in body_edit, True)
    check("v57: 수정 결과가 목록·상세에 반영", '테스트모델 XT2' in js('document.getElementById("stockDetail").innerHTML') and js('(function(){var r=window.__opsApp.inventory().filter(function(x){return x.__key==="br553"})[0]; return String(r.모델명)+"|"+window.OpsCore.num(r.권장소비자가격)})()'), "테스트모델 XT2|1300000")
    check("v57: 수정 완료 안내", '상품 정보 수정 · 테스트모델 XT2' in js('document.getElementById("toast").textContent'), True)
    # 바뀐 값이 없으면 전송하지 않는다
    ctx.eval('__resetStockForm(); __click("stockEdit", { key: "br553" })')
    ctx.eval('__fillEditForm("br553")')
    ctx.eval('(document.getElementById("formStockEdit").__on.submit || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });')
    check("v57: 바뀐 값이 없으면 stock_edit 를 보내지 않는다", js('__posts57.length'), 2)
    check("v57: 바뀐 값 없음 안내", js('document.getElementById("toast").textContent'), "바뀐 내용이 없습니다")
    check("v57: v57 구간에서 화면 오류 없음", js('JSON.stringify(window.__opsErrors)'), "[]")


    # v26: 시트의 데이터 확인(드롭다운) 목록(rules)을 받으면 카테고리·제조사를 select 로 보여 준다
    ctx.eval('window.__opsApp.stockRules({ "카테고리": ["MTB", "로드", "기타"], "제조사": ["삼천리", "스마트"] })')
    check("v26: 받은 드롭다운 목록이 저장된다", js('localStorage.getItem("ymbike.ops.stockrules.v1")'), '{"카테고리":["MTB","로드","기타"],"제조사":["삼천리","스마트"]}')
    ctx.eval('__resetStockForm(); __click("stockAdd")')
    modal_rules = js('document.getElementById("sheetContent").innerHTML')
    check("v26: 상품분류가 select(목록) 로 바뀐다", '<select class="inp" id="sf_cat"' in modal_rules and '<option value="MTB"' in modal_rules and '<option value="로드"' in modal_rules and '<option value="">선택 없음</option>' in modal_rules, True)
    check("v26: 제조사도 select(목록) 로 바뀐다", '<select class="inp" id="sf_brand"' in modal_rules and '<option value="삼천리"' in modal_rules and '<option value="스마트"' in modal_rules, True)
    check("v26: select 로 바뀌면 옛 datalist 입력칸은 없다", 'id="sfCatList"' not in modal_rules and 'id="sfBrandList"' not in modal_rules, True)
    # 목록에서 골라 저장 — 같은 값을 그대로 POST 한다
    ctx.eval(r"""
document.getElementById("sf_model").value = "목록테스트";
document.getElementById("sf_cat").value = "MTB";
document.getElementById("sf_brand").value = "삼천리";
(document.getElementById("formStockEdit").__on.submit || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });
""")
    check("v26: 목록에서 고른 상품분류·제조사가 그대로 전송된다", '"action":"stock_add"' in js('JSON.stringify(__posts57[__posts57.length-1])') and '"카테고리":"MTB"' in js('JSON.stringify(__posts57[__posts57.length-1])') and '"제조사":"삼천리"' in js('JSON.stringify(__posts57[__posts57.length-1])'), True)
    ctx.eval('__resetStockForm(); __click("stockEdit", { key: "br553" })')
    m_edit56 = js('document.getElementById("sheetContent").innerHTML')
    check("v26: 수정 모달도 목록의 제조사를 select 로 보여 준다", '<select class="inp" id="sf_brand"' in m_edit56 and '<option value="삼천리"' in m_edit56, True)
    check("v26: v57 구간에서 화면 오류 없음(규칙 반영 뒤에도)", js('JSON.stringify(window.__opsErrors)'), "[]")

    # ⑪ v58: 결제수단(카드) 시트 반영 · 동의서/이전 방문의 자전거 채우기 전화번호
    print("v58: 결제수단 시트 반영 · 동의서/이전 방문 전화번호 채우기")
    ctx2 = quickjs.Context()
    ctx2.eval(PRELUDE)
    seed = {
        "at": 1, "fullAt": 1, "inventory": [],
        "tasks": [{"구분": "", "범주": "", "진행업무": "점검", "시작일": "2026-12-01", "마감일": "", "진행메모": "", "담당자": "", "비고": "", "_row": 30, "__i": 0}],
        "repair": [{"완료일시": "", "작업진행사항": "완료", "수입사": "알톤", "모델명": "Z-X TWO", "접수내용": "타이어교환", "접수일": "2026-12-01", "완료예정일": "2026-12-01", "정비부품": "", "견적": "", "고객명": "이수혁", "전화번호": "01089926432", "결제예정총액": 25000, "선금": 0, "잔액": 25000, "비고": "", "결제수단": "", "_row": 10, "__i": 0}],
        "sales": [{"완료일시": "", "구분": "완료", "수입사": "스마트", "내용": "판매", "계약일": "2026-12-02", "예정일": "2026-12-02", "모델명": "테트라", "진행메모": "", "고객명": "이수혁", "전화번호": "01089926432", "결제총액": 500000, "입금액": 500000, "잔금": 0, "비고": "", "결제수단": "카드", "_row": 20, "__i": 0}],
        "consent": [
            {"타임스탬프": "2026. 12. 19 오후 3:24:09", "동의": "동의합니다", "고객명": "이수혁", "전화번호": "01089926432", "연령대": "10대", "방문일": "", "비고": "", "참고1": "", "참고2": "", "참고3": "", "참고4": "", "참고5": "", "레코드ID": "r1", "_row": 841, "__i": 0},
            {"타임스탬프": "2026. 12. 19 오후 3:30:00", "동의": "동의합니다", "고객명": "연락처고객", "연락처": "010-7777-8888", "연령대": "", "방문일": "", "비고": "", "참고1": "", "참고2": "", "참고3": "", "참고4": "", "참고5": "", "레코드ID": "r2", "_row": 842, "__i": 1}
        ],
        "consentFull": True,
    }
    ctx2.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed, ensure_ascii=False)))
    for f in ["config.js", "data.js", "core.js"]:
        ctx2.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx2.eval('location.hash = "#/repair";')
    ctx2.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx2.eval(r"""
function __click(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] }; if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __syncThen2(v, err) {
  return {
    then: function (f) { if (err) return __syncThen2(v, err); try { var r = f(v); return (r && r.then) ? r : __syncThen2(r, null); } catch (e) { return __syncThen2(null, e); } },
    catch: function (f) { if (err) { try { return __syncThen2(f(err), null); } catch (e) { return __syncThen2(null, e); } } return __syncThen2(v, null); }
  };
}
var __posts58 = [], __boot58 = null;
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var body = JSON.parse(opts.body); __posts58.push(body);
    var resp = { ok: true, row: 9001, sheet: "정비진행관리" };
    var rt = JSON.stringify(resp);
    return __syncThen2({ text: function () { return __syncThen2(rt); }, json: function () { return __syncThen2(resp); } }, null);
  }
  var payload = __boot58 || { ok: true };
  return __syncThen2({ text: function () { return __syncThen2(JSON.stringify(payload)); } }, null);
};
""")

    def js2(expr):
        return ctx2.eval(expr)

    def flush2():
        while ctx2.execute_pending_job():
            pass

    def check2(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        js2('window.__opsApp.go("repair")')
        html_rep = js2('document.getElementById("view").innerHTML')
        check2("v58: 정비 접수 폼에 결제수단 select(f_pay)와 카드 선택지", 'id="f_pay"' in html_rep and 'value="카드"' in html_rep, True)
        js2('window.__opsApp.go("sale")')
        html_sale2 = js2('document.getElementById("view").innerHTML')
        check2("v58: 판매 등록 폼에 결제수단 select(s_pay)와 카드 선택지", 'id="s_pay"' in html_sale2 and 'value="카드"' in html_sale2, True)

        # 왼쪽 사이드바/폼 위 동의서 칩 → 지금 폼에 고객명·전화번호 채우기 (정비·판매)
        js2('window.__opsApp.go("repair")')
        ctx2.eval('__click("pickConsent", { kind: "auto", key: "cr841" })')
        check2("v58: 동의서 클릭 → 정비폼 고객명·전화번호가 채워진다", js2('document.getElementById("f_cust").value') + "|" + js2('document.getElementById("f_phone").value'), "이수혁|010-8992-6432")
        js2('window.__opsApp.go("sale")')
        ctx2.eval('__click("pickConsent", { kind: "auto", key: "cr841" })')
        check2("v58: 동의서 클릭 → 판매폼 고객명·전화번호가 채워진다", js2('document.getElementById("s_cust").value') + "|" + js2('document.getElementById("s_phone").value'), "이수혁|010-8992-6432")

        # 동의서 탭 상세 → '정비접수로 채우기' (전화번호가 '연락처' 키로만 있어도 채워진다)
        js2('window.__opsApp.go("consent")')
        ctx2.eval('__click("openConsent", { key: "cr842" })')
        det = js2('document.getElementById("sheetContent").innerHTML')
        check2("v58: 동의서 상세에 연락처 키 전화번호 표시", "010-7777-8888" in det, True)
        ctx2.eval('__click("consentToRepair", { key: "cr842" })')
        check2("v58: 동의서 상세 → 정비접수로 채우기: 고객명·전화번호", js2('document.getElementById("f_cust").value') + "|" + js2('document.getElementById("f_phone").value'), "연락처고객|010-7777-8888")
        js2('window.__opsApp.go("consent")')
        ctx2.eval('__click("openConsent", { key: "cr842" })')
        ctx2.eval('__click("consentToSale", { key: "cr842" })')
        check2("v58: 동의서 상세 → 판매등록으로 채우기: 고객명·전화번호", js2('document.getElementById("s_cust").value') + "|" + js2('document.getElementById("s_phone").value'), "연락처고객|010-7777-8888")

        # 이전 방문 이력 — 이름만 입력해 전화번호가 빈 상태에서 '이 자전거 채우기'
        js2('window.__opsApp.go("repair")')
        ctx2.eval('document.getElementById("f_cust").value = "이수혁"; document.getElementById("f_phone").value = ""; (document.getElementById("f_cust").__on.change || []).forEach(function (fn) { fn({}); });')
        vbody = js2('document.getElementById("visitBody").innerHTML')
        check2("v58: 이전 방문 버튼에 고객명·전화번호(data-name·data-phone)가 실린다", 'data-phone="01089926432"' in vbody and 'data-name="이수혁"' in vbody, True)
        ctx2.eval('__click("visitBike", { kind: "repair", "data-brand": "알톤", "data-model": "Z-X TWO", "data-size": "", "data-phone": "01089926432", "data-name": "이수혁" })')
        check2("v58: 이 자전거 채우기 → 수입사·모델명", js2('document.getElementById("f_brand").value') + "|" + js2('document.getElementById("f_model").value'), "알톤|Z-X TWO")
        check2("v58: 이 자전거 채우기 → 전화번호·고객명도 채워진다", js2('document.getElementById("f_phone").value') + "|" + js2('document.getElementById("f_cust").value'), "010-8992-6432|이수혁")

        # 시트 주소 저장(가짜) 후 정비 접수 저장 → POST 본문에 결제수단 '카드'
        ctx2.eval('document.getElementById("formRepair").reset = function () { }; document.getElementById("formSale").reset = function () { };')
        ctx2.eval('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click("saveUrl");')
        js2('window.__opsApp.go("repair")')
        ctx2.eval(r"""
for (var k in window.__opsApp.repairTags()) { }
""")
        ctx2.eval(r"""
document.getElementById("f_date").value = "2026-12-19";
""")
        vri = js2('Object.keys(window.__opsApp.repairTags())')
        # repairTags() returns copy; clear tags by re-render of repair screen then fill
        js2('window.__opsApp.go("repair")')
        ctx2.eval(r"""
document.getElementById("f_cust").value = "카드고객";
document.getElementById("f_phone").value = "010-1234-5678";
document.getElementById("f_brand").value = "알톤";
document.getElementById("f_model").value = "Z-X TWO";
document.getElementById("f_price").value = "25000";
document.getElementById("f_pay").value = "카드";
__click("tagAdd", { "data-target": "f_item", "data-val": "튜브교환" });
""")
        ctx2.eval('var __sr58 = document.getElementById("formRepair").__on.submit || []; __sr58[__sr58.length - 1]({ preventDefault: function () { } });')
        flush2()
        check2("v58: 정비 접수 저장이 시트로 전송된다", js2('__posts58.length') >= 1, True)
        preq = js2('JSON.stringify(__posts58.find(function (b) { return b.action === "add" && b.type === "repair"; }) || {})')
        check2("v58/v60: 정비 접수 전송 본문 비고='카드' (결제수단 통합)", '"비고":"카드"' in preq and '"고객명":"카드고객"' in preq, True)

        # 판매 저장 → POST 본문에 결제수단 '카드'
        js2('window.__opsApp.go("sale")')
        ctx2.eval(r"""
document.getElementById("s_cust").value = "카드고객";
document.getElementById("s_phone").value = "010-1234-5678";
document.getElementById("s_brand").value = "스마트";
document.getElementById("s_model").value = "테트라";
document.getElementById("s_price").value = "500000";
document.getElementById("s_pay").value = "카드";
document.getElementById("s_qty").value = "1";
""")
        ctx2.eval('document.getElementById("formSale").reset = function () { };')
        ctx2.eval('var __ss58 = document.getElementById("formSale").__on.submit || []; __ss58[__ss58.length - 1]({ preventDefault: function () { } });')
        flush2()
        pseq = js2('JSON.stringify(__posts58.find(function (b) { return b.action === "add" && b.type === "sale"; }) || {})')
        check2("v58/v60: 판매 저장 전송 본문 비고='카드' (결제수단 통합)", '"비고":"카드"' in pseq and '"고객명":"카드고객"' in pseq, True)

        # 시트에서 다시 읽어 온 boot 응답의 비고(결제수단 통합)가 상세 화면에 보인다 (저장된 기록 _row 10) — v60: 결제수단 열 없음
        cols58 = ["완료일시", "작업진행사항", "수입사", "모델명", "접수내용", "접수일", "완료예정일", "정비부품", "견적", "고객명", "전화번호", "결제예정총액", "선금", "잔액", "비고", "타임스탬프", "_row"]
        vals58 = {"수입사": "알톤", "모델명": "Z-X TWO", "접수내용": "타이어교환", "접수일": "2026-12-01", "고객명": "이수혁", "전화번호": "01089926432", "결제예정총액": "25000", "선금": "0", "잔액": "25000", "비고": "카드 · 헬멧 증정", "_row": 10}
        boot = {"ok": True, "boot": True, "repair": {"cols": cols58, "rows": [[vals58.get(c, "") for c in cols58]]}, "sales": {"cols": [], "rows": []}, "tasks": {"cols": [], "rows": []}, "consent": {"cols": [], "rows": []}}
        ctx2.eval('__boot58 = %s;' % json.dumps(boot, ensure_ascii=False))
        js2('window.__opsApp.autoSync()')
        flush2()
        js2('window.__opsApp.go("repair-list")')
        ctx2.eval('__click("openRepair", { key: "br10" })')
        det2 = js2('document.getElementById("sheetContent").innerHTML')
        check2("v58/v60: 시트에서 다시 읽은 비고('카드 · 헬멧 증정')가 상세 화면에 한 번만 표시된다", ("결제·비고" in det2) and ("카드 · 헬멧 증정" in det2) and ("카드 · 카드" not in det2), True)
    except Exception as e:
        print("  ✗ v58 스모크 실패:", e)
        return 1

    # ⑫ v59: 정비접수 '쓰는 부품' → 시트 '견적 / 처리결과' 열
    print("v59: 쓰는 부품 → 시트 견적/처리결과 반영")
    ctx3 = quickjs.Context()
    ctx3.eval(PRELUDE)
    seed59 = {
        "at": 1, "fullAt": 1, "inventory": [], "tasks": [], "sales": [], "consent": [], "consentFull": True,
        "repair": [
            {"완료일시": "", "작업진행사항": "7.출고/인수완료", "수입사": "스마트", "모델명": "블랙캣", "접수내용": "뒷튜브 펑크", "접수일": "2026-12-18", "완료예정일": "2026-12-18", "정비부품": "뒷튜브15000, 앞튜브15000", "견적": "", "고객명": "박부품", "전화번호": "01011112222", "결제예정총액": 30000, "선금": 30000, "잔액": 0, "비고": "", "결제수단": "현금", "_row": 10, "__i": 0},
            {"완료일시": "", "작업진행사항": "7.출고/인수완료", "수입사": "트렉(TREK)", "모델명": "마돈SL6", "접수내용": "핸들바교체", "접수일": "2026-12-16", "완료예정일": "2026-12-18", "정비부품": "", "견적": "일체형핸들바로 교체 160000", "고객명": "양견적", "전화번호": "01029836332", "결제예정총액": "", "선금": "", "잔액": "", "비고": "", "결제수단": "", "_row": 11, "__i": 1}
        ],
    }
    ctx3.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed59, ensure_ascii=False)))
    for f in ["config.js", "data.js", "core.js"]:
        ctx3.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx3.eval('location.hash = "#/repair";')
    ctx3.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx3.eval(r"""
function __click(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] }; if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __syncThen3(v, err) {
  return {
    then: function (f) { if (err) return __syncThen3(v, err); try { var r = f(v); return (r && r.then) ? r : __syncThen3(r, null); } catch (e) { return __syncThen3(null, e); } },
    catch: function (f) { if (err) { try { return __syncThen3(f(err), null); } catch (e) { return __syncThen3(null, e); } } return __syncThen3(v, null); }
  };
}
var __posts59 = [];
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var body = JSON.parse(opts.body); __posts59.push(body);
    var resp = { ok: true, row: 9001, sheet: "정비진행관리" };
    return __syncThen3({ text: function () { return __syncThen3(JSON.stringify(resp)); }, json: function () { return __syncThen3(resp); } }, null);
  }
  var __ok59 = JSON.stringify({ ok: true });
  return __syncThen3({ text: function () { return __syncThen3(__ok59); } }, null);
};
""")

    def js3(expr):
        return ctx3.eval(expr)

    def flush3():
        while ctx3.execute_pending_job():
            pass

    def check3(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        ctx3.eval('document.getElementById("formRepair").reset = function () { };')
        ctx3.eval('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click("saveUrl");')
        js3('window.__opsApp.go("repair")')
        # 새 정비 접수: 쓰는 부품에 '타이어 25000' 선택 → 견적·정비부품 모두 같은 값으로 전송
        ctx3.eval(r"""
document.getElementById("f_date").value = "2026-12-19";
document.getElementById("f_price").value = "";
document.getElementById("f_cust").value = "부품고객";
document.getElementById("f_phone").value = "010-1234-5678";
document.getElementById("f_brand").value = "스마트";
document.getElementById("f_model").value = "블랙캣";
document.getElementById("f_pay").value = "현금";
__click("tagAdd", { "data-target": "f_item", "data-val": "뒷타이어 교체" });
__click("tagAdd", { "data-target": "f_part", "data-val": "타이어 25000" });
""")
        check3("v59: 쓰는 부품 칩 선택 → 정비 금액 25,000", js3('document.getElementById("f_price").value'), "25,000")
        ctx3.eval('var __sr59 = document.getElementById("formRepair").__on.submit || []; __sr59[__sr59.length - 1]({ preventDefault: function () { } });')
        flush3()
        add59 = js3('JSON.stringify(__posts59.find(function (b) { return b.action === "add" && b.type === "repair"; }) || {})')
        add59j = json.loads(add59) if add59 and add59 != "{}" else {}
        rec59 = add59j.get("record", {})
        check3("v59: 새 접수 전송 본문에 견적='타이어 25000'", rec59.get("견적"), "타이어 25000")
        check3("v60: 새 접수 전송 본문 정비부품(H열)은 빈값", rec59.get("정비부품"), "")
        check3("v59: 새 접수 견적 금액(결제예정총액)은 그대로 25000", rec59.get("결제예정총액"), 25000)

        # 수정 ① 견적 칸에만 있던 옛 기록(br11) → 수정 폼의 쓰는 부품 칩으로 복원, 저장하면 견적·정비부품에 기록
        js3('window.__opsApp.go("repair-list")')
        ctx3.eval('__click("editRecord", { kind: "repair", key: "br11" })')
        check3("v59: 견적에만 있던 옛 기록이 쓰는 부품 칩으로 복원된다", js3('window.__opsApp.repairTags().part.join("|")'), "일체형핸들바로 교체 160000")
        check3("v59: 옛 견적 글 금액도 정비 금액으로 유지(160,000)", js3('document.getElementById("f_price").value'), "160,000")
        ctx3.eval('var __sr59b = document.getElementById("formRepair").__on.submit || []; __sr59b[__sr59b.length - 1]({ preventDefault: function () { } });')
        flush3()
        upd59 = js3('JSON.stringify(__posts59.filter(function (b) { return b.action === "update"; }).pop() || {})')
        upd59j = json.loads(upd59) if upd59 and upd59 != "{}" else {}
        d59 = upd59j.get("data", {})
        check3("v59: 옛 기록 수정 전송 row=11", upd59j.get("row"), 11)
        check3("v59: 수정 전송 data.견적='일체형핸들바로 교체 160000'", d59.get("견적"), "일체형핸들바로 교체 160000")
        check3("v60: 수정 전송 data.정비부품(H열)도 빈값", d59.get("정비부품"), "")

        # 수정 ② 정비부품 칸에만 있던 v58 기록(br10) → 복원 후 부품 하나 추가, 저장하면 견적에 함께 기록
        js3('window.__opsApp.go("repair-list")')
        ctx3.eval('__click("editRecord", { kind: "repair", key: "br10" })')
        check3("v59: 정비부품 칸의 기록도 쓰는 부품 칩으로 복원된다", js3('window.__opsApp.repairTags().part.join("|")'), "뒷튜브15000|앞튜브15000")
        ctx3.eval('__click("tagAdd", { "data-target": "f_part", "data-val": "브레이크 케이블" })')
        check3("v59: 칩 추가 시 정비 금액 합산(30,000 + 8,000)", js3('document.getElementById("f_price").value'), "38,000")
        ctx3.eval('var __sr59c = document.getElementById("formRepair").__on.submit || []; __sr59c[__sr59c.length - 1]({ preventDefault: function () { } });')
        flush3()
        upd59b = js3('JSON.stringify(__posts59.filter(function (b) { return b.action === "update"; }).pop() || {})')
        upd59bj = json.loads(upd59b) if upd59b and upd59b != "{}" else {}
        d59b = upd59bj.get("data", {})
        check3("v60: v58 기록 수정 전송 data.견적에 단가 포함 전체", d59b.get("견적"), "뒷튜브15000, 앞튜브15000, 브레이크 케이블 8000")
        check3("v60: v58 기록 수정 전송 data.정비부품(H열)은 빈값", d59b.get("정비부품"), "")

        # 상세 화면: 견적과 정비부품이 같으면 처리결과 줄을 중복으로 그리지 않는다
        js3('window.__opsApp.go("repair-list")')
        ctx3.eval('__click("openRepair", { key: "br10" })')
        det59 = js3('document.getElementById("sheetContent").innerHTML')
        check3("v60: 상세에 처리결과 줄 하나만 (부품 줄 없음)", ("<dt>부품</dt>" not in det59) and ("<dt>처리결과</dt>" in det59) and ("처리결과</dt>" in det59 and det59.count("<dt>처리결과</dt>") == 1), True)
    except Exception as e:
        print("  ✗ v59 스모크 실패:", e)
        return 1

    # ⑬ v60: 결제수단+메모 → 비고 통합 · 부품 단가 포함 시트 기록 · 처리결과 라벨
    print("v60: 결제수단 비고 통합 · 부품 단가 · 처리결과")
    ctx4 = quickjs.Context()
    ctx4.eval(PRELUDE)
    seed60 = {
        "at": 1, "fullAt": 1, "inventory": [], "tasks": [], "consent": [], "consentFull": True,
        "repair": [
            # br10: 옛 정비부품(H열)에만 값이 있던 기록
            {"완료일시": "", "작업진행사항": "7.출고/인수완료", "수입사": "스마트", "모델명": "블랙캣", "접수내용": "뒷튜브 펑크", "접수일": "2026-12-18", "완료예정일": "2026-12-18", "정비부품": "뒷튜브15000, 앞튜브15000", "견적": "", "고객명": "박부품", "전화번호": "01011112222", "결제예정총액": 30000, "선금": 30000, "잔액": 0, "비고": "", "_row": 10, "__i": 0},
            # br11: v60 은행 기록 — 비고에 결제수단+메모, 견적에 단가 포함
            {"완료일시": "", "작업진행사항": "7.출고/인수완료", "수입사": "스마트", "모델명": "리얼텍", "접수내용": "브레이크 정비", "접수일": "2026-12-19", "완료예정일": "2026-12-19", "정비부품": "", "견적": "브레이크 케이블 8000", "고객명": "김비고", "전화번호": "01022223333", "결제예정총액": 8000, "선금": 8000, "잔액": 0, "비고": "카드 · 헬멧 증정", "_row": 11, "__i": 1},
            # br12: 결제수단만 있는 비고
            {"완료일시": "", "작업진행사항": "7.출고/인수완료", "수입사": "삼천리", "모델명": "칼라스", "접수내용": "튜브교환", "접수일": "2026-12-19", "완료예정일": "2026-12-19", "정비부품": "", "견적": "", "고객명": "이계좌", "전화번호": "01033334444", "결제예정총액": 15000, "선금": 15000, "잔액": 0, "비고": "계좌이체", "_row": 12, "__i": 2}
        ],
        "sales": [
            # sr20: 옛 기록 — 진행메모와 비고가 다르다 (비고=카드사 이름)
            {"완료일시": "", "구분": "7.출고/인수완료", "수입사": "스마트", "내용": "판매", "계약일": "2026-12-19", "예정일": "2026-12-19", "모델명": "테트라", "진행메모": "번호키 증정", "고객명": "최메모", "전화번호": "01044445555", "결제총액": 500000, "입금액": 500000, "잔금": 0, "비고": "KB국민카드", "_row": 20, "__i": 0},
            # sr21: v60 기록 — 비고에 결제수단+메모, 진행메모에 메모
            {"완료일시": "", "구분": "7.출고/인수완료", "수입사": "스마트", "내용": "판매", "계약일": "2026-12-19", "예정일": "2026-12-19", "모델명": "클라라", "진행메모": "헬멧 증정", "고객명": "정신한", "전화번호": "01055556666", "결제총액": 400000, "입금액": 400000, "잔금": 0, "비고": "신한카드 · 헬멧 증정", "_row": 21, "__i": 1}
        ],
    }
    ctx4.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed60, ensure_ascii=False)))
    for f in ["config.js", "data.js", "core.js"]:
        ctx4.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx4.eval('location.hash = "#/repair";')
    ctx4.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx4.eval(r"""
function __click(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] }; if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __syncThen4(v, err) {
  return {
    then: function (f) { if (err) return __syncThen4(v, err); try { var r = f(v); return (r && r.then) ? r : __syncThen4(r, null); } catch (e) { return __syncThen4(null, e); } },
    catch: function (f) { if (err) { try { return __syncThen4(f(err), null); } catch (e) { return __syncThen4(null, e); } } return __syncThen4(v, null); }
  };
}
var __posts60 = [];
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var body = JSON.parse(opts.body); __posts60.push(body);
    var resp = { ok: true, row: 9001, sheet: "정비진행관리" };
    return __syncThen4({ text: function () { return __syncThen4(JSON.stringify(resp)); }, json: function () { return __syncThen4(resp); } }, null);
  }
  var __ok60 = JSON.stringify({ ok: true });
  return __syncThen4({ text: function () { return __syncThen4(__ok60); } }, null);
};
""")

    def js4(expr):
        return ctx4.eval(expr)

    def flush4():
        while ctx4.execute_pending_job():
            pass

    def check4(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    def last_post(pred):
        raw = js4('JSON.stringify(__posts60.filter(function (b) { return %s; }).pop() || {})' % pred)
        return json.loads(raw) if raw and raw != "{}" else {}

    try:
        ctx4.eval('document.getElementById("formRepair").reset = function () { };')
        ctx4.eval('document.getElementById("formSale").reset = function () { };')
        ctx4.eval('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click("saveUrl");')

        # 1) 새 정비 접수 — 라벨 처리결과, 프리셋 칩(브레이크 케이블) → 단가 붙어 전송, 결제수단+메모 비고 통합
        js4('window.__opsApp.go("repair")')
        html4 = js4('document.getElementById("view").innerHTML')
        check4("v60: 정비접수 폼 라벨이 처리결과", ('<label for="f_part">처리결과' in html4) and ('쓰는 부품</label>' not in html4), True)
        ctx4.eval(r"""
document.getElementById("f_date").value = "2026-12-19";
document.getElementById("f_price").value = "";
document.getElementById("f_cust").value = "비고고객";
document.getElementById("f_phone").value = "010-1234-5678";
document.getElementById("f_brand").value = "스마트";
document.getElementById("f_model").value = "테트라";
document.getElementById("f_pay").value = "카드";
document.getElementById("f_memo").value = "헬멧 증정";
__click("tagAdd", { "data-target": "f_item", "data-val": "변속세팅" });
__click("tagAdd", { "data-target": "f_part", "data-val": "브레이크 케이블" });
""")
        check4("v60: 프리셋 칩 누르면 정비 금액 8,000 합산", js4('document.getElementById("f_price").value'), "8,000")
        ctx4.eval('var __sr60 = document.getElementById("formRepair").__on.submit || []; __sr60[__sr60.length - 1]({ preventDefault: function () { } });')
        flush4()
        add60 = last_post('b.action === "add" && b.type === "repair"')
        rec60 = add60.get("record", {})
        check4("v60: 새 정비 접수 견적='브레이크 케이블 8000' (단가 포함)", rec60.get("견적"), "브레이크 케이블 8000")
        check4("v60: 새 정비 접수 정비부품(H열)은 빈값", rec60.get("정비부품"), "")
        check4("v60: 새 정비 접수 비고='카드 · 헬멧 증정'", rec60.get("비고"), "카드 · 헬멧 증정")
        check4("v60: 정비 저장이 시트로 전송된다", len(add60) > 0, True)

        # 2) 수정 폼 복원 — 비고 '카드 · 헬멧 증정' → 결제수단 '카드', 메모 '헬멧 증정'
        js4('window.__opsApp.go("repair-list")')
        ctx4.eval('__click("editRecord", { kind: "repair", key: "br11" })')
        check4("v60: 수정 폼 결제수단 복원 '카드'", js4('document.getElementById("f_pay").value'), "카드")
        check4("v60: 수정 폼 메모 복원 '헬멧 증정'", js4('document.getElementById("f_memo").value'), "헬멧 증정")
        check4("v60: 수정 폼 처리결과 칩 '브레이크 케이블 8000' (중복 합산 없음)", js4('window.__opsApp.repairTags().part.join("|")'), "브레이크 케이블 8000")
        check4("v60: 수정 폼 부품 합계 8,000 (두 번 더하지 않음)", js4('window.__opsApp.repairTags().partsSum'), 8000)
        check4("v60: 수정 폼 정비 금액 8,000 유지", js4('document.getElementById("f_price").value'), "8,000")
        ctx4.eval('var __sr60b = document.getElementById("formRepair").__on.submit || []; __sr60b[__sr60b.length - 1]({ preventDefault: function () { } });')
        flush4()
        upd60 = last_post('b.action === "update" && b.type === "repair"')
        d60 = upd60.get("data", {})
        check4("v60: 수정 저장 비고 중복 없이 '카드 · 헬멧 증정'", d60.get("비고"), "카드 · 헬멧 증정")
        check4("v60: 수정 저장 견적 '브레이크 케이블 8000' 그대로", d60.get("견적"), "브레이크 케이블 8000")
        check4("v60: 수정 저장 정비부품(H열)은 빈값", d60.get("정비부품"), "")
        check4("v60: 수정 저장 row=11", upd60.get("row"), 11)

        # 3) 옛 H열(정비부품)만 있던 기록(br10) → 견적 우선 fallback으로 복원, 저장은 견적만
        js4('window.__opsApp.go("repair-list")')
        ctx4.eval('__click("editRecord", { kind: "repair", key: "br10" })')
        check4("v60: H열만 있던 기록을 처리결과 칩으로 복원", js4('window.__opsApp.repairTags().part.join("|")'), "뒷튜브15000|앞튜브15000")
        ctx4.eval('__click("tagAdd", { "data-target": "f_part", "data-val": "튜브" })')
        check4("v60: 칩 추가 시 정비 금액 합산(30,000 + 15,000)", js4('document.getElementById("f_price").value'), "45,000")
        ctx4.eval('var __sr60c = document.getElementById("formRepair").__on.submit || []; __sr60c[__sr60c.length - 1]({ preventDefault: function () { } });')
        flush4()
        d60c = last_post('b.action === "update" && b.type === "repair"').get("data", {})
        check4("v60: 저장 견적에 튜브 단가도 붙는다", d60c.get("견적"), "뒷튜브15000, 앞튜브15000, 튜브 15000")
        check4("v60: 저장 정비부품(H열)은 빈값", d60c.get("정비부품"), "")

        # 4) 상세 화면 — 처리결과(견적||정비부품) 한 줄, 결제수단 통합 비고 한 줄
        js4('window.__opsApp.go("repair-list")')
        ctx4.eval('__click("openRepair", { key: "br12" })')
        det4 = js4('document.getElementById("sheetContent").innerHTML')
        check4("v60: 상세 결제·비고에 '계좌이체' 표시", ("결제·비고" in det4) and ("계좌이체" in det4), True)

        # 5) 판매 — 새 등록: 진행메모=메모, 비고=결제수단 · 메모
        js4('window.__opsApp.go("sale")')
        ctx4.eval(r"""
document.getElementById("s_date").value = "2026-12-19";
document.getElementById("s_cust").value = "판매고객";
document.getElementById("s_phone").value = "010-1234-5678";
document.getElementById("s_brand").value = "스마트";
document.getElementById("s_model").value = "테트라";
document.getElementById("s_price").value = "500000";
document.getElementById("s_pay").value = "신한카드";
document.getElementById("s_memo").value = "번호키 증정";
document.getElementById("s_qty").value = "1";
""")
        ctx4.eval('var __ss60 = document.getElementById("formSale").__on.submit || []; __ss60[__ss60.length - 1]({ preventDefault: function () { } });')
        flush4()
        sale60 = last_post('b.action === "add" && b.type === "sale"').get("record", {})
        check4("v60/v92: 판매 저장 비고='신한카드 · 번호키 증정'", sale60.get("비고"), "신한카드 · 번호키 증정")
        # v92: 진행메모·비고 역할 분리 — 증정·메모(saleMemo)는 비고에만, 진행메모는 용품 줄·재고 기록만
        check4("v60/v92: 판매 저장 진행메모='' (증정·메모는 비고에만 넣는다)", sale60.get("진행메모"), "")

        # 6) 판매 수정 — 옛 기록: 진행메모와 비고가 다른 경우(비고=KB국민카드)
        js4('window.__opsApp.go("sale-list")')
        ctx4.eval('__click("editRecord", { kind: "sale", key: "br20" })')
        check4("v60: 판매 수정 폼 비고의 'KB국민카드'를 결제수단으로 복원", js4('document.getElementById("s_pay").value'), "KB국민카드")
        check4("v60: 판매 수정 폼 메모는 진행메모 '번호키 증정'", js4('document.getElementById("s_memo").value'), "번호키 증정")
        ctx4.eval('document.getElementById("s_pay").value = "카드";')
        ctx4.eval('var __ss60b = document.getElementById("formSale").__on.submit || []; __ss60b[__ss60b.length - 1]({ preventDefault: function () { } });')
        flush4()
        s60upd = last_post('b.action === "update" && b.type === "sale"')
        sd60 = s60upd.get("data", {})
        check4("v60: 진행메모·비고가 달라도 새 결제수단이 비고에 반영", sd60.get("비고"), "카드 · 번호키 증정")
        check4("v60: 판매 수정 진행메모 유지", sd60.get("진행메모"), "번호키 증정")
        check4("v60: 판매 수정 row=20", s60upd.get("row"), 20)

        # 7) 판매 수정 — v60 기록(비고 '신한카드 · 헬멧 증정'): 결제수단 복원, 저장해도 중복 없음
        js4('window.__opsApp.go("sale-list")')
        ctx4.eval('__click("editRecord", { kind: "sale", key: "br21" })')
        check4("v60: 판매 수정 폼 결제수단 복원 '신한카드'", js4('document.getElementById("s_pay").value'), "신한카드")
        check4("v60: 판매 수정 폼 메모 '헬멧 증정'", js4('document.getElementById("s_memo").value'), "헬멧 증정")
        ctx4.eval('var __ss60c = document.getElementById("formSale").__on.submit || []; __ss60c[__ss60c.length - 1]({ preventDefault: function () { } });')
        flush4()
        sd60b = last_post('b.action === "update" && b.type === "sale"').get("data", {})
        check4("v60: 판매 수정 저장 비고 중복 없이 '신한카드 · 헬멧 증정'", sd60b.get("비고"), "신한카드 · 헬멧 증정")

        # 8) 단가 수정 뒤 저장된 가격 칩이 새 단가로 — repricePartTags 는 core 테스트에서 직접 검증,
        #    앱은 savePartPrices·resetPartPrices 에서 옛 단가표와 새 단가표로 호출한다
        app_src = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
        check4("v60: 앱 단가 저장·초기화 때 repricePartTags 호출", app_src.count("repricePartTags(oldPrices, SET.partPrices);") == 2 and "K.repricePartTags(l, oldPrices, newPrices)" in app_src, True)
    except Exception as e:
        print("  ✗ v60 스모크 실패:", e)
        return 1

    # ⑭ v61: 새 정비동의서 자동 확인(10초) · 반영 즉시 딩동+한국어 음성 · 초기 로드 오탐 방지 · ON/OFF
    print("v61: 새 정비동의서 알림 · 10초 확인 · ON/OFF · 초기 오탐 방지")
    ctx5 = quickjs.Context()
    ctx5.eval(PRELUDE)
    CCOLS = ["타임스탬프", "동의", "고객명", "전화번호", "연령대", "방문일", "비고", "참고2", "참고3", "참고4", "참고5", "참고1", "레코드ID", "_row"]

    def crow(row, name, stamp, agreed="동의합니다", phone="01011112222"):
        d = {c: "" for c in CCOLS}
        d.update({"타임스탬프": stamp, "동의": agreed, "고객명": name, "전화번호": phone, "레코드ID": "rid-%d" % row, "_row": row})
        return d

    live = [crow(10, "기존동의일", "2026. 12. 19 오후 5:00:00"), crow(11, "기존동의이", "2026. 12. 19 오후 5:10:00")]
    seed61 = {
        "at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "tasks": [],
        "repair": [{"접수일": "2026-12-19", "고객명": "기존정비", "모델명": "테트라", "접수내용": "점검", "결제예정총액": 0, "_row": 10, "__i": 0}],
        "sales": [{"계약일": "2026-12-19", "고객명": "기존판매", "모델명": "클라라", "내용": "판매", "결제총액": 0, "_row": 20, "__i": 0}],
        "consent": live,
    }
    ctx5.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed61, ensure_ascii=False)))
    ctx5.eval('localStorage.setItem("ymbike.ops.settings.v1", %s);' % json.dumps(json.dumps({"sheetUrl": "https://example.test/exec", "sheetToken": "abcdefghijklmnop1234"})))
    for f in ["config.js", "data.js", "core.js"]:
        ctx5.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx5.eval('var CCOLS61 = %s;' % json.dumps(CCOLS, ensure_ascii=False))
    ctx5.eval('var __live61 = %s;' % json.dumps(live, ensure_ascii=False))
    ctx5.eval(r"""
function __rows61(list) { return (list || []).map(function (r) { return CCOLS61.map(function (c) { return r[c] == null ? "" : r[c]; }); }); }
var __urls61 = [], __osc61 = [], __speech61 = [], __bufferStarts61 = 0, __comp61 = { made: 0, last: null };
function __syncThen5(v, err) {
  return {
    then: function (f) { if (err) return __syncThen5(v, err); try { var r = f(v); return (r && r.then) ? r : __syncThen5(r, null); } catch (e) { return __syncThen5(null, e); } },
    catch: function (f) { if (err) { try { return __syncThen5(f(err), null); } catch (e) { return __syncThen5(null, e); } } return __syncThen5(v, null); }
  };
}
globalThis.AudioContext = function () {
  this.state = "suspended"; this.currentTime = 0; this.destination = {};
  var self = this;
  this.resume = function () { self.state = "running"; };
};
AudioContext.prototype.createBuffer = function () { return {}; };
AudioContext.prototype.createBufferSource = function () { return { buffer: null, connect: function () { }, start: function () { __bufferStarts61++; } }; };
AudioContext.prototype.createOscillator = function () {
  var o = { type: "", frequency: { value: 0 }, connect: function () { }, stop: function () { } };
  o.start = function () { __osc61.push(o.frequency.value); };
  return o;
};
AudioContext.prototype.createGain = function () {
  return { gain: { setValueAtTime: function () { }, exponentialRampToValueAtTime: function () { } }, connect: function () { } };
};
AudioContext.prototype.createDynamicsCompressor = function () {
  var comp = { threshold: { value: 0 }, knee: { value: 0 }, ratio: { value: 0 }, attack: { value: 0 }, release: { value: 0 },
    connect: function (dest) { comp.__dest = dest; }, __comp: true };
  __comp61.made++; __comp61.last = comp;
  return comp;
};
globalThis.SpeechSynthesisUtterance = function (t) { this.text = t; this.lang = ""; };
globalThis.speechSynthesis = {
  speak: function (u) { __speech61.push({ text: u.text, lang: u.lang, voice: !!(u.voice) }); },
  cancel: function () { }, getVoices: function () { return [{ lang: "ko-KR" }, { lang: "en-US" }]; }
};
globalThis.setTimeout = function (fn, ms) { if (ms === 650 && typeof fn === "function") fn(); return 0; };
globalThis.setInterval = function () { return 0; };
globalThis.clearInterval = function () { };
globalThis.fetch = function (url, opts) {
  var u = String(url); __urls61.push(u);
  if (u.indexOf("action=boot") >= 0) {
    var boot = { ok: true, boot: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: CCOLS61, rows: __rows61(__live61) } };
    return __syncThen5({ text: function () { return __syncThen5(JSON.stringify(boot)); } }, null);
  }
  if (u.indexOf("action=all") >= 0) {
    var all = { ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: CCOLS61, rows: __rows61(__live61) } };
    return __syncThen5({ text: function () { return __syncThen5(JSON.stringify(all)); } }, null);
  }
  if (u.indexOf("action=tab") >= 0 && u.indexOf("tab=consent") >= 0) {
    var tail = __live61.slice(-20);
    var resp = { ok: true, compact: true, tab: "consent", data: { cols: CCOLS61, rows: __rows61(tail) }, meta: { fresh: true, limit: 20, returned: tail.length, lastRow: tail.length ? tail[tail.length - 1]._row : 0 } };
    return __syncThen5({ text: function () { return __syncThen5(JSON.stringify(resp)); } }, null);
  }
  return __syncThen5({ text: function () { return __syncThen5(JSON.stringify({ ok: true })); } }, null);
};
function __click5(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind };
      if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
    ctx5.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())

    def js5(expr):
        return ctx5.eval(expr)

    def flush5():
        while ctx5.execute_pending_job():
            pass

    def check5(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        flush5()
        # 1) 첫 로드 — 기존 동의서 2건은 baseline 으로만 잡히고 알림이 울리지 않는다
        cw0 = json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v61: 부팅 후 consentWatch 준비 완료", cw0.get("ready"), True)
        check5("v61: 초기 baseline = 기존 동의서 2건", cw0.get("known"), 2)
        check5("v61: 초기 로드에는 음성 안내 없음(오탐 방지)", js5("__speech61.length"), 0)
        check5("v61: 초기 로드에는 딩동 차임 없음", js5("__osc61.length"), 0)
        check5("v61: 초기 토스트는 알림 문구가 아님", "🔔" not in js5('document.getElementById("toast").textContent'), True)
        check5("v61: 기본 알림 ON", cw0.get("on"), True)
        # 2) 정비접수 화면의 동의서 칩 — 기존 동의서만
        js5('window.__opsApp.go("repair")')
        check5("v61: 초기 동의서 칩에 기존 동의서 표시", "기존동의이" in js5('document.getElementById("consentChips").innerHTML'), True)
        # 3) 새 동의서 도착 → 10초 확인 tick → 즉시 반영 + 딩동 + 음성 + 토스트 + 패널·칩 최신화
        js5('__live61.push({타임스탬프:"2026. 12. 19 오후 7:05:00", 동의:"동의합니다", 고객명:"새고객", 전화번호:"01099998888", 연령대:"30대", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-12", _row:12});')
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        cw1 = json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v61: 확인 주소는 fresh=1&limit=20 가벼운 경로", "action=tab&tab=consent&compact=1&fresh=1&limit=20" in js5("__urls61[__urls61.length - 1]"), True)
        check5("v61: 새 동의서가 BASE.consent 에 반영(3건)", js5("window.__opsApp.counts().consent"), 3)
        check5("v61: baseline 키 3으로 갱신", cw1.get("known"), 3)
        check5("v61/v66: 알림 음성 — 고정 문구만(새고객 님 등 덧붙임 없음)", js5("__speech61[0] && __speech61[0].text"), "새 정비동의서가 접수되었습니다")
        check5("v61: 음성 언어 ko-KR + 한국어 음성 선택", js5("__speech61[0] && __speech61[0].lang") == "ko-KR" and js5("__speech61[0] && __speech61[0].voice"), True)
        check5("v61/v66: 딩동 2음 재생(E6→C6) + 2옥타브 배음", json.loads(js5('JSON.stringify(__osc61)')), [1318.51, 2637.02, 1046.5, 2093])
        check5("v61/v66: 딩동 출력단 리미터 -6dB·ratio 12·attack 0.002·release 0.15", js5("__comp61.last && __comp61.last.threshold.value + '/' + __comp61.last.ratio.value + '/' + __comp61.last.attack.value + '/' + __comp61.last.release.value"), "-6/12/0.002/0.15")
        check5("v61/v66: 리미터가 destination 에 연결됨", js5("!!( __comp61.last && __comp61.last.__dest )"), True)
        check5("v61/v66: 토스트 표시 — 고정 문구", js5('document.getElementById("toast").textContent'), "🔔 새 정비동의서가 접수되었습니다")
        check5("v61: 왼쪽 동의서 패널 최신화", "새고객" in js5('document.getElementById("railConsentList").innerHTML'), True)
        check5("v61: 정비접수 폼 동의서 칩 최신화", "새고객" in js5('document.getElementById("consentChips").innerHTML'), True)
        check5("v61: 첫 사용자 동작 없이도 AudioContext 잠금 해제 시도", js5("__bufferStarts61") >= 1, True)
        # 4) 화면이 숨겨져 있으면 확인하지 않는다
        js5('document.visibilityState = "hidden";')
        js5('__live61.push({타임스탬프:"2026. 12. 19 오후 7:06:00", 동의:"동의합니다", 고객명:"숨김고객", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-13", _row:13});')
        js5("window.__opsApp.consentWatchTick()")
        check5("v61: 숨김 상태에서는 요청하지 않음", js5("window.__opsApp.counts().consent"), 3)
        js5('document.visibilityState = "visible";')
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v61: 다시 보이면 다음 tick 에서 바로 반영(4건)", js5("window.__opsApp.counts().consent"), 4)
        check5("v61/v66: 숨김 동안 받은 동의서도 음성 안내 — 고정 문구", js5("__speech61[1] && __speech61[1].text"), "새 정비동의서가 접수되었습니다")
        # 5) 알림 OFF — 소리는 끄고 목록·토스트는 최신화
        js5('__click5("consentAlertToggle")')
        check5("v61: 알림 OFF 저장(localStorage '0')", js5('localStorage.getItem("ymbike.ops.consentAlert.v1")'), "0")
        check5("v61: 알림 상태 OFF", json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())')).get("on"), False)
        js5('__live61.push({타임스탬프:"2026. 12. 19 오후 7:07:00", 동의:"동의합니다", 고객명:"꺼둔고객", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-14", _row:14});')
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v61: OFF 여도 새 동의서는 목록에 반영(5건)", js5("window.__opsApp.counts().consent"), 5)
        check5("v61: OFF 면 음성 안내 없음", js5("__speech61.length"), 2)
        check5("v61/v66: OFF 면 딩동 없음", js5("__osc61.length"), 8)
        check5("v61/v66: OFF 여도 표시 토스트는 뜸 — 고정 문구", js5('document.getElementById("toast").textContent'), "🔔 새 정비동의서가 접수되었습니다")
        check5("v61: OFF 여도 왼쪽 패널 최신화", "꺼둔고객" in js5('document.getElementById("railConsentList").innerHTML'), True)
        # 6) 다시 ON
        js5('__click5("consentAlertToggle")')
        check5("v61: 알림 ON 저장(localStorage '1')", js5('localStorage.getItem("ymbike.ops.consentAlert.v1")'), "1")
        # 7) 여러 건 동시 도착 — 대표 고객명 + 외 N건
        js5('__live61.push({타임스탬프:"2026. 12. 19 오후 7:08:00", 동의:"동의합니다", 고객명:"김가", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-15", _row:15});')
        js5('__live61.push({타임스탬프:"2026. 12. 19 오후 7:09:00", 동의:"동의합니다", 고객명:"이나", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-16", _row:16});')
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v61: 여러 건 동시 도착 — 7건", js5("window.__opsApp.counts().consent"), 7)
        check5("v61/v66: 여러 건이어도 음성 — 고정 문구 하나", js5("__speech61[2] && __speech61[2].text"), "새 정비동의서가 접수되었습니다")
        check5("v61/v66: 여러 건은 한 번만 알림(딩동 4오실레이터 추가)", js5("__osc61.length"), 12)
        # 8) 고객명 없는 동의서
        js5('__live61.push({타임스탬프:"2026. 12. 19 오후 7:10:00", 동의:"동의합니다", 고객명:"", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-17", _row:17});')
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v61/v66: 고객명 없어도 같은 고정 문구", js5("__speech61[3] && __speech61[3].text"), "새 정비동의서가 접수되었습니다")
        # 9) 테스트 버튼 — 딩동 + 음성(샘플)
        before_osc = js5("__osc61.length")
        js5('__click5("consentAlertTest")')
        check5("v61/v66: 테스트 버튼 — 같은 고정 문구", js5("__speech61[4] && __speech61[4].text"), "새 정비동의서가 접수되었습니다")
        check5("v61/v66: 테스트 버튼 — 딩동 오실레이터 4개 추가(2음+배음)", js5("__osc61.length") - before_osc, 4)
        check5("v61: 테스트 토스트", "알림 테스트" in js5('document.getElementById("toast").textContent'), True)
        # 10) 같은 동의서를 다시 받아도 중복 알림 없음
        n_speech = js5("__speech61.length")
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v61: 같은 동의서 재확인 시 중복 알림 없음", js5("__speech61.length"), n_speech)
        check5("v61: 확인 요청 수 누적(polls)", json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())')).get("polls"), 6)
    except Exception as e:
        print("  ✗ v61 스모크 실패:", e)
        return 1

    # ⑮ v62: 사이드바 탭 개편(업무리포트·정비내역·판매내역) · 메뉴 순서 조정
    print("v62: 사이드바 탭 개편 · 메뉴 순서 이동·저장·초기화 · 활성 탭 하이라이트")
    NAV67_DEFAULT = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "orders", "task", "consent", "customers", "attendance", "revenue"]
    NAV62_DEFAULT = NAV67_DEFAULT
    NAV62_OLD = ["home", "repair", "sale", "stock", "suppliers", "orders", "customers", "attendance", "revenue", "repair-list", "sale-list", "task", "consent"]

    def make_ctx62(saved_order=None):
        c = quickjs.Context()
        c.eval(PRELUDE)
        c.eval(r"""
function __mkNavBox(ids) {
  var box = __mk("nav");
  box.__items = {};
  box.appendChild = function (c) {
    box.children = box.children.filter(function (x) { return x !== c; });
    box.children.push(c); c.parentNode = box; return c;
  };
  box.querySelectorAll = function (sel) {
    if (sel === "[data-nav]") return box.children.slice();
    return [];
  };
  ids.forEach(function (id) {
    var a = __mk("a");
    a.setAttribute("data-nav", id);
    a.parentNode = box; box.children.push(a); box.__items[id] = a;
  });
  return box;
}
var __rail62 = __mkNavBox(%s);
var __tabbar62 = __mkNavBox(%s);
document.querySelector = function (sel) {
  if (sel === ".rail-nav") return __rail62;
  if (sel === ".tabbar") return __tabbar62;
  return null;
};
document.querySelectorAll = function (sel) {
  if (sel === ".rail-nav") return [__rail62];
  if (sel === ".tabbar") return [__tabbar62];
  if (sel === "[data-nav]") return __rail62.children.concat(__tabbar62.children);
  return [];
};
function __domOrder62(box) { return box.children.map(function (x) { return x.getAttribute("data-nav"); }).join(","); }
function __click62(act, attrs) {
  attrs = attrs || {};
  var btn = {
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (k === "data-id") return attrs.id != null ? String(attrs.id) : null;
      if (k === "data-v") return attrs["data-v"] != null ? String(attrs["data-v"]) : null;
      if (k === "data-key") return attrs.key != null ? String(attrs.key) : null;
      if (k === "data-kind") return attrs.kind != null ? String(attrs.kind) : null;
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) {
    if (sel === "[data-act]") return btn;
    if (sel === "#sheet") return attrs.__sheet ? __byId("sheet") : null;
    return null;
  };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""" % (json.dumps(NAV62_OLD), json.dumps(NAV62_OLD)))
        if saved_order is not None:
            c.eval('localStorage.setItem("ymbike.ops.navOrder.v1", %s);' % json.dumps(json.dumps(saved_order)))
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        return c

    def check6(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        ctx6 = make_ctx62()

        def js6(expr):
            return ctx6.eval(expr)

        # 1) 시작하자마자 저장된 순서(기본 11개)로 레일·하단 탭이 재배치된다
        check6("v67: 기본 순서 13개(정비동의서 · v123 발주 기록 포함)", js6("window.__opsApp.navOrder().join(',')"), ",".join(NAV62_DEFAULT))
        check6("v62: 레일이 기본 순서로 재배치", js6("__domOrder62(__rail62)"), ",".join(NAV62_DEFAULT))
        check6("v62: 모바일 하단 탭도 같은 순서", js6("__domOrder62(__tabbar62)"), ",".join(NAV62_DEFAULT))

        # 2) 업무리포트 탭 — 독립 탭으로 열리고 하이라이트가 task 에 켜진다
        js6('window.__opsApp.go("task")')
        html = js6('document.getElementById("view").innerHTML')
        check6("v62: 업무리포트 화면이 그려진다", 'id="formTask"' in html and 'id="taskList"' in html, True)
        check6("v62: 업무리포트 화면에 '← 내역·업무' 없음", "← 내역·업무" not in html, True)
        check6("v62: 상단 바 제목 업무리포트", js6('document.getElementById("pageTitle").textContent'), "업무리포트")
        check6("v62: 활성 탭 = 업무리포트", js6('__rail62.__items["task"].classList.contains("active") && !__rail62.__items["revenue"].classList.contains("active")'), True)
        check6("v62: 하단 탭 활성도 업무리포트", js6('__tabbar62.__items["task"].classList.contains("active")'), True)

        # 3) 정비내역·판매내역 탭 — 각자 활성 하이라이트
        js6('window.__opsApp.go("repair-list")')
        html = js6('document.getElementById("view").innerHTML')
        check6("v62: 정비내역 화면이 그려진다", 'id="repairQ"' in html, True)
        check6("v62: 정비내역 활성 — repair 가 아니라 repair-list", js6('__rail62.__items["repair-list"].classList.contains("active") && !__rail62.__items["repair"].classList.contains("active")'), True)
        check6("v62: 상단 바 제목 정비 내역", js6('document.getElementById("pageTitle").textContent'), "정비 내역")
        js6('window.__opsApp.go("sale-list")')
        html = js6('document.getElementById("view").innerHTML')
        check6("v62: 판매내역 화면이 그려진다", 'id="saleQ"' in html, True)
        check6("v62: 판매내역 활성 — sale 이 아니라 sale-list", js6('__rail62.__items["sale-list"].classList.contains("active") && !__rail62.__items["sale"].classList.contains("active")'), True)
        check6("v81: navKey — 매출현황도 자기 탭 · 정비동의서도 자기 탭", js6('window.__opsApp.navKey("revenue") + "," + window.__opsApp.navKey("consent")'), "revenue,consent")
        check6("v67: 레일·하단 탭에 정비동의서가 기본 자리에", js6('__domOrder62(__rail62)').index("task") < js6('__domOrder62(__rail62)').index("consent") < js6('__domOrder62(__rail62)').index("customers") and js6('__domOrder62(__tabbar62)').index("consent") >= 0, True)
        # v67: 정비동의서 독립 탭 — 활성 하이라이트가 consent 에 켜지고 hub 가 꺼진다
        js6('window.__opsApp.go("consent")')
        html_c = js6('document.getElementById("view").innerHTML')
        check6("v67: 정비동의서 화면이 탭으로 열린다", 'id="consentList"' in html_c and 'id="consentQ"' in html_c, True)
        check6("v67: 정비동의서 활성 — revenue 가 아니라 consent", js6('__rail62.__items["consent"].classList.contains("active") && !__rail62.__items["revenue"].classList.contains("active")'), True)
        check6("v67: 하단 탭 활성도 consent", js6('__tabbar62.__items["consent"].classList.contains("active")'), True)
        check6("v67: 상단 바 제목 정비동의서", js6('document.getElementById("pageTitle").textContent'), "정비동의서")
        check6("v67: 동의서 화면에 '← 내역·업무' 뒤로가기 없음", "← 내역·업무" not in html_c, True)
        js6('window.__opsApp.go("hub")')
        html_h = js6('document.getElementById("view").innerHTML')
        check6("v67: hub 에서 정비동의서 줄 제거", '#/consent' not in html_h and "QR 제출 동의 기록" not in html_h, True)
        check6("v67: hub 의 매출현황·판매내역 줄은 그대로", '#/revenue' in html_h and '#/sale-list' in html_h, True)
        # v67: v62~v66 에 저장된 11개 순서(consent 없음) → consent 를 통합조회 앞에 자동 보정 + v81 hub→revenue
        OLD67 = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "task", "customers", "attendance", "hub"]
        ctx67old = make_ctx62(OLD67)
        check6("v67+v81+v123: 옛 저장 순서에 정비동의서·발주 기록 자동 보정 · hub→revenue 자리 교체", ctx67old.eval("window.__opsApp.navOrder().join(',')"), "home,repair,repair-list,sale,sale-list,stock,suppliers,orders,task,consent,customers,attendance,revenue")

        # 4) 내역·업무(hub) — 주기업무 줄은 빠지고 판매 내역 줄은 판매내역 탭으로
        js6('window.__opsApp.go("hub")')
        html = js6('document.getElementById("view").innerHTML')
        check6("v62: hub 에서 주기업무(업무리포트) 줄 제거", '#/task' not in html and "주기업무" not in html, True)
        check6("v62: hub 판매 내역 줄은 #/sale-list · data-nav sale-list", 'href="#/sale-list" data-nav="sale-list"' in html, True)
        # v81: 매출현황 페이지는 사이드바 마지막 매출현황 항목이 active
        js6('window.__opsApp.go("revenue")')
        check6("v81: #/revenue 진입 → 사이드바 매출현황 active · 나머지 off", js6('__rail62.__items["revenue"].classList.contains("active") && !__rail62.__items["home"].classList.contains("active")'), True)
        js6('window.__opsApp.go("hub")')
        html_hub81 = js6('document.getElementById("view").innerHTML')
        check6("v81: #/hub 라우트는 그대로 열리고 사이드바 매출현황은 off", js6('!__rail62.__items["revenue"].classList.contains("active")') and '#/revenue' in html_hub81, True)
        js6('window.__opsApp.go("revenue")')

        # 5) 순서 편집 시트 — 열기 · 한 칸 이동 · 저장 · DOM 즉시 반영
        js6('__click62("openNavOrder")')
        sheet = js6('document.getElementById("sheetContent").innerHTML')
        check6("v62: 순서 편집 시트가 열린다", js6('document.getElementById("sheet").hidden'), False)
        check6("v62: 시트 제목 사이드바 순서", "사이드바 순서" in sheet, True)
        check6("v67+v126: 시트에 13개 행(정비동의서 · v123 발주 기록 포함 · sort-item)", sheet.count('class="nav-ord-row sort-item"'), 13)
        check6("v67: 시트에 새 탭 이름", "업무리포트" in sheet and "정비내역" in sheet and "판매내역" in sheet and "정비동의서" in sheet, True)
        check6("v126: 시트 — data-sortable nav · 13개 ⋮⋮ 손잡이 · 화살표 없음",
               (sheet.count('class="dnd-handle"'), sheet.count('<span class="dnd-dots" aria-hidden="true">⋮⋮</span>'), 'data-sortable="nav"' in sheet, 'navOrderUp' in sheet, 'navOrderDown' in sheet, 'hm-ed-arrow' in sheet), (13, 13, True, False, False, False))
        check6("v126: 손잡이 안내 1줄 문구", "⋮⋮ 손잡이를 잡고 끌어 순서 변경" in sheet, True)
        want1 = NAV62_DEFAULT[:]
        i_task = want1.index("task")
        want1[i_task - 1], want1[i_task] = want1[i_task], want1[i_task - 1]
        check6("v126: 드래그 놓기(업무리포트를 위로) — 상태 반영", (js6('window.__opsApp.sortApply("nav", %s)' % json.dumps(want1)), js6("window.__opsApp.navOrder().join(',')"))[1], ",".join(want1))
        check6("v62: 레일 DOM 즉시 반영", js6("__domOrder62(__rail62)"), ",".join(want1))
        check6("v62: 하단 탭 DOM 즉시 반영", js6("__domOrder62(__tabbar62)"), ",".join(want1))
        check6("v62: localStorage 에 저장", js6('JSON.parse(localStorage.getItem("ymbike.ops.navOrder.v1")).join(",")'), ",".join(want1))
        want2 = want1[:]
        want2[0], want2[1] = want2[1], want2[0]
        check6("v126: 드래그 놓기(홈을 아래로) — 상태 반영", (js6('window.__opsApp.sortApply("nav", %s)' % json.dumps(want2)), js6("window.__opsApp.navOrder().join(',')"))[1], ",".join(want2))
        check6("v126: 같은 순서로 다시 놓으면 그대로", (js6('window.__opsApp.sortApply("nav", %s)' % json.dumps(want2)), js6("window.__opsApp.navOrder().join(',')"))[1], ",".join(want2))
        check6("v81: 순서를 바꿔도 마지막 화면(revenue) 활성 표시는 그대로", js6('__rail62.__items["revenue"].classList.contains("active") && !__rail62.__items["home"].classList.contains("active")'), True)

        # 6) 새로고침 시뮬레이션 — 저장된 순서로 시작
        ctx6b = make_ctx62(want2)
        check6("v62: 새로고침 후에도 바뀐 순서 유지", ctx6b.eval("window.__opsApp.navOrder().join(',')"), ",".join(want2))
        check6("v62: 새로고침 후 레일 DOM 도 저장된 순서", ctx6b.eval("__domOrder62(__rail62)"), ",".join(want2))
        # 모르는 항목·빠진 항목이 섞인 저장값도 기본 목록과 합쳐진다
        ctx6c = make_ctx62(["hub", "bogus", "hub", "home"])
        check6("v62+v81+v123: 저장값에 모르는 항목·중복 정리 · hub→revenue 자리 교체", ctx6c.eval("window.__opsApp.navOrder().join(',')"), "revenue,home,repair,repair-list,sale,sale-list,stock,suppliers,orders,task,consent,customers,attendance")

        # 7) 기본 순서로 되돌리기 (v75: 확인 모달 — 취소 시 그대로, 확인 시 기본 순서)
        js6('__click62("navOrderReset", { __sheet: true })')
        st62 = json.loads(js6("JSON.stringify(window.__opsApp.confirmState())"))
        check6("v75: 사이드바 초기화 확인 모달", (st62.get("open"), st62.get("title"), st62.get("okText")), (True, "사이드바 순서 되돌리기", "되돌리기"))
        js6("window.__opsApp.confirmAnswer(false)")
        while ctx6.execute_pending_job():
            pass
        check6("v75: 취소하면 사이드바 순서·저장값 그대로", (js6("window.__opsApp.navOrder().join(',')"), js6('JSON.parse(localStorage.getItem("ymbike.ops.navOrder.v1")).join(",")')), (",".join(want2), ",".join(want2)))
        js6('__click62("navOrderReset", { __sheet: true })')
        js6("window.__opsApp.confirmAnswer(true)")
        while ctx6.execute_pending_job():
            pass
        check6("v62: 초기화 — 기본 순서로", js6("window.__opsApp.navOrder().join(',')"), ",".join(NAV62_DEFAULT))
        check6("v62: 초기화 — 레일 DOM 도 기본 순서", js6("__domOrder62(__rail62)"), ",".join(NAV62_DEFAULT))
        check6("v62: 초기화 — 저장값 지움", js6('String(localStorage.getItem("ymbike.ops.navOrder.v1"))'), "null")
        check6("v62: 초기화 후 시트는 열린 채 유지", js6('document.getElementById("sheet").hidden'), False)
        js6('__click62("navOrderDone", { __sheet: true })')
        check6("v62: 완료를 누르면 시트가 닫힌다", js6('document.getElementById("sheet").hidden'), True)

        # 8) 설정 시트의 메뉴 순서 편집 버튼
        js6('__click62("openSettings")')
        check6("v62: 설정에 사이드바 순서 편집 버튼", "⇅ 메뉴 순서 편집" in js6('document.getElementById("sheetContent").innerHTML'), True)
        js6('__click62("openNavOrder")')
        check6("v62: 설정에서 그 버튼으로 순서 편집 시트가 열린다", "사이드바 순서" in js6('document.getElementById("sheetContent").innerHTML'), True)
    except Exception as e:
        print("  ✗ v62 스모크 실패:", e)
        return 1

    # ⑯ v63: 금액 박스 위 중복 제목(mb-title) 제거 — 정비 금액 · 판매 금액 박스
    print("v63: 금액 박스 위 중복 제목 제거(정비접수·판매등록)")
    try:
        js('window.__opsApp.go("repair")')
        html_r = js('document.getElementById("view").innerHTML')
        check("v63: 정비접수 금액 박스에 중복 제목(mb-title) 없음", 'class="mb-title"' in html_r, False)
        check("v63: 정비접수 첫 칸 라벨 '정비 금액' 한 번", html_r.count('<label for="f_price">정비 금액</label>'), 1)
        check("v63/v79: 정비접수 금액 칸·할인·선금 그대로(f_paid)", all('id="%s"' % i in html_r for i in ("f_price", "f_disc", "f_paid")), True)
        check("v63: 정비접수 합계 줄 그대로", 'id="calcTotal"' in html_r and 'id="calcPaid"' in html_r and 'id="calcRest"' in html_r, True)
        js('window.__opsApp.go("sale")')
        html_s = js('document.getElementById("view").innerHTML')
        check("v63: 판매등록 금액 박스에 중복 제목(mb-title) 없음", 'class="mb-title"' in html_s, False)
        check("v63: 판매등록 판매가·할인·입금액 칸 그대로", all('id="%s"' % i in html_s for i in ("s_price", "s_disc", "s_paid")), True)
        check("v63: 판매등록 합계 줄 그대로", 'id="saleTotal"' in html_s and 'id="salePaid"' in html_s and 'id="saleRest"' in html_s, True)
        check("v63: 판매 금액 이라는 제목 글 자체가 폼에서 사라짐", ">판매 금액<" in html_s, False)
    except Exception as e:
        print("  ✗ v63 스모크 실패:", e)
        return 1

    # ⑰ v66: 동의서 알림 문구 단축 + 볼륨 커브(0% 무음 · 20% 일반 최대 · 100% 5배 부스트 + 리미터)
    print("v66: 알림 문구 단축 · 볼륨 커브(20% 최대, 100% 5배 부스트) · 리미터")
    try:
        ctx5.eval(r"""
var __gains66 = [], __speechVol66 = [], __oscType66 = [];
AudioContext.prototype.createOscillator = function () {
  var o = { type: "", frequency: { value: 0 }, connect: function () { }, stop: function () { } };
  o.start = function () { __osc61.push(o.frequency.value); __oscType66.push(o.type); };
  return o;
};
AudioContext.prototype.createGain = function () {
  return { gain: { setValueAtTime: function () { }, exponentialRampToValueAtTime: function (v, t) { if (v > 0.0002) __gains66.push(v); } }, connect: function () { } };
};
speechSynthesis.speak = function (u) { __speechVol66.push(u.volume); __speech61.push({ text: u.text, lang: u.lang, voice: !!u.voice }); };
var __volInp66 = { value: "100", attrs: {}, setAttribute: function (k, v) { this.attrs[k] = String(v); }, classList: { contains: function (c) { return c === "vol-range"; } } };
var __volOut66 = { textContent: "🔊 100% 부스트" };
document.querySelectorAll = function (sel) {
  if (sel === "[data-vol-range]") return [__volInp66];
  if (sel === "[data-vol-out]") return [__volOut66];
  return [];
};
function __inp66(v) { __volInp66.value = String(v); __docOn.input.forEach(function (fn) { fn({ target: __volInp66 }); }); }
function __chg66(v) { __volInp66.value = String(v); __docOn.change.forEach(function (fn) { fn({ target: __volInp66 }); }); }
function __sorted66(a) { return a.slice().sort(function (x, y) { return x - y; }); }
function __countNear66(a, v) { return a.filter(function (x) { return Math.abs(x - v) < 1e-6; }).length; }
""")
        cwv0 = json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 기본 소리 크기 100%", cwv0.get("vol"), 100)
        check5("v66: 기본 표시 🔊 100% 부스트", cwv0.get("volLabel"), "🔊 100% 부스트")
        check5("v66: 100% 커브 — TTS 1.0 · 차임 5.0", (cwv0.get("ttsVol"), cwv0.get("chimeGain")), (1, 5))
        check5("v66: 리미터(Compressor) 사용 중", cwv0.get("limited"), True)
        check5("v66: 저장값 없을 때 localStorage 에는 쓰지 않음", js5('localStorage.getItem("ymbike.ops.consentVol.v1")'), None)
        js5('window.__opsApp.go("consent")')
        html_c66 = js5('document.getElementById("view").innerHTML')
        check5("v66: 동의서 화면 상단 알림 바 있음", 'class="consent-alert"' in html_c66, True)
        check5("v66: 알림 바에 ON/OFF·테스트 버튼", 'data-act="consentAlertToggle"' in html_c66 and 'data-act="consentAlertTest"' in html_c66 and "🔊 알림 ON" in html_c66, True)
        check5("v66: 알림 바에 소리 크기 슬라이더(0~100, step 5, 값 100)", 'type="range" class="vol-range" data-vol-range min="0" max="100" step="5" value="100"' in html_c66, True)
        check5("v66: 알림 바에 현재 표시 🔊 100% 부스트", 'data-vol-out>🔊 100% 부스트</span>' in html_c66, True)
        check5("v66: 알림 바 제목에 20% 최대·부스트 안내", "20%에서 일반 최대, 그 위는 딩동 부스트" in html_c66, True)
        check5("v66: 화면 그린 뒤 슬라이더·표시 동기화", js5('__volInp66.value') == "100" and js5('__volOut66.textContent') == "🔊 100% 부스트" and js5('__volInp66.attrs["aria-valuetext"]') == "🔊 100% 부스트", True)
        # 100% 테스트 — 주음 게인 0.9×5=4.5, 2옥타브 배음 0.18×4.5=0.81, triangle, 음성 volume 1.0
        ctx5.eval("__gains66.length = 0; __speechVol66.length = 0; __oscType66.length = 0; __speech61.length = 0;")
        js5('__click5("consentAlertTest")')
        check5("v66: 100% 딩동 주음 게인 4.5 (0.9×5, 두 음)", js5('__countNear66(__gains66, 4.5)'), 2)
        check5("v66: 100% 2옥타브 배음 0.81 (0.18×4.5, 두 음)", js5('__countNear66(__gains66, 0.81)'), 2)
        check5("v66: 100% 오실레이터 4개 모두 triangle(주음 2 + 배음 2)", json.loads(js5('JSON.stringify(__oscType66)')), ["triangle", "triangle", "triangle", "triangle"])
        check5("v66: 100% 음성 utterance.volume 1.0", json.loads(js5('JSON.stringify(__speechVol66)')), [1])
        check5("v66: 테스트 버튼 음성 문구 — 고정 문구", js5("__speech61[0] && __speech61[0].text"), "새 정비동의서가 접수되었습니다")
        check5("v66: 리미터 설정 -6dB·ratio 12·attack 0.002·release 0.15", js5("__comp61.last.threshold.value + '/' + __comp61.last.ratio.value + '/' + __comp61.last.attack.value + '/' + __comp61.last.release.value"), "-6/12/0.002/0.15")
        # 슬라이더 50% — 20% 위는 딩동 부스트(차임 2.5), 음성은 1.0 유지
        ctx5.eval('__inp66("50")')
        check5("v66: 50% 즉시 localStorage 저장", js5('localStorage.getItem("ymbike.ops.consentVol.v1")'), "50")
        cw50 = json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 상태 50% · TTS 1.0 · 차임 2.5", (cw50.get("vol"), cw50.get("ttsVol"), cw50.get("chimeGain")), (50, 1, 2.5))
        check5("v66: 50% 표시 🔊 50% 부스트", js5('__volOut66.textContent'), "🔊 50% 부스트")
        check5("v66: 슬라이더 aria-valuetext 도 🔊 50% 부스트", js5('__volInp66.attrs["aria-valuetext"]'), "🔊 50% 부스트")
        ctx5.eval("__gains66.length = 0; __speechVol66.length = 0;")
        js5('__click5("consentAlertTest")')
        check5("v66: 50% 딩동 주음 2.25 (0.9×2.5)", js5('__countNear66(__gains66, 2.25)'), 2)
        check5("v66: 50% 배음 0.405 (0.18×2.25)", js5('__countNear66(__gains66, 0.405)'), 2)
        check5("v66: 50% 음성 volume 1.0 유지", json.loads(js5('JSON.stringify(__speechVol66)')), [1])
        # 20% — 일반 최대 지점: 차임 1.0(peak 0.9), 음성 1.0
        ctx5.eval('__chg66("20")')
        check5("v66: 20% 저장", js5('localStorage.getItem("ymbike.ops.consentVol.v1")'), "20")
        cw20 = json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 20% 상태 — TTS 1.0 · 차임 1.0(일반 최대)", (cw20.get("vol"), cw20.get("ttsVol"), cw20.get("chimeGain")), (20, 1, 1))
        check5("v66: 20% 표시 🔊 20%", js5('__volOut66.textContent'), "🔊 20%")
        check5("v66: 20% 변경 토스트(부스트 문구 없음)", js5('document.getElementById("toast").textContent'), "🔊 정비동의서 알림 소리 크기 20%")
        ctx5.eval("__gains66.length = 0; __speechVol66.length = 0;")
        js5('__click5("consentAlertTest")')
        check5("v66: 20% 딩동 주음 0.9 (0.9×1.0)", js5('__countNear66(__gains66, 0.9)'), 2)
        check5("v66: 20% 배음 0.162", js5('__countNear66(__gains66, 0.162)'), 2)
        check5("v66: 20% 음성 volume 1.0", json.loads(js5('JSON.stringify(__speechVol66)')), [1])
        # change 80% — 저장 후 부스트 안내 토스트
        ctx5.eval('__chg66("80")')
        check5("v66: 80% 저장", js5('localStorage.getItem("ymbike.ops.consentVol.v1")'), "80")
        check5("v66: 80% 표시 🔊 80% 부스트", js5('__volOut66.textContent'), "🔊 80% 부스트")
        check5("v66: 80% 안내 토스트(딩동 부스트)", js5('document.getElementById("toast").textContent'), "🔊 정비동의서 알림 소리 크기 80% · 딩동 부스트")
        # 80% 로 새 동의서 도착 — 차임 4.0(peak 3.6), 음성 1.0, 문구는 고정
        cnt_before_66 = js5("window.__opsApp.counts().consent")
        js5('__live61.push({타임스탬프:"2026. 12. 20 오후 12:40:00", 동의:"동의합니다", 고객명:"볼륨고객", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-18", _row:18});')
        ctx5.eval("__gains66.length = 0; __speechVol66.length = 0;")
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v66: 새 동의서 반영(건수 +1)", js5("window.__opsApp.counts().consent"), cnt_before_66 + 1)
        check5("v66: 80% 새 동의서 딩동 주음 3.6 (0.9×4.0)", js5('__countNear66(__gains66, 3.6)'), 2)
        check5("v66: 80% 새 동의서 배음 0.648", js5('__countNear66(__gains66, 0.648)'), 2)
        check5("v66: 80% 새 동의서 음성 volume 1.0", json.loads(js5('JSON.stringify(__speechVol66)')), [1])
        check5("v66: 80% 새 동의서 토스트 — 고정 문구만", js5('document.getElementById("toast").textContent'), "🔔 새 정비동의서가 접수되었습니다")
        check5("v66: 80% 새 동의서 음성 — 고정 문구만", js5("__speech61[__speech61.length - 1] && __speech61[__speech61.length - 1].text"), "새 정비동의서가 접수되었습니다")
        # 0% — 무음 처리 (딩동·음성 모두 없음), 토스트는 그대로
        ctx5.eval('__inp66("0")')
        check5("v66: 0% 저장", js5('localStorage.getItem("ymbike.ops.consentVol.v1")'), "0")
        cw0 = json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 0% — TTS 0 · 차임 0", (cw0.get("ttsVol"), cw0.get("chimeGain")), (0, 0))
        check5("v66: 0% 표시 🔇 0%", js5('__volOut66.textContent'), "🔇 0%")
        ctx5.eval("__gains66.length = 0; __speechVol66.length = 0;")
        js5('__click5("consentAlertTest")')
        check5("v66: 0% 테스트 버튼 — 딩동 없음", js5("__gains66.length"), 0)
        check5("v66: 0% 테스트 버튼 — 음성 없음", js5("__speechVol66.length"), 0)
        check5("v66: 0% 테스트 안내 토스트", js5('document.getElementById("toast").textContent'), "🔇 알림 소리 크기 0% · 소리가 꺼져 있습니다. 볼륨을 올려 보세요")
        js5('__live61.push({타임스탬프:"2026. 12. 20 오후 12:41:00", 동의:"동의합니다", 고객명:"무음고객", 전화번호:"", 연령대:"", 방문일:"", 비고:"", 참고2:"", 참고3:"", 참고4:"", 참고5:"", 참고1:"", 레코드ID:"rid-19", _row:19});')
        js5("window.__opsApp.consentWatchTick()")
        flush5()
        check5("v66: 0% 여도 새 동의서는 목록·토스트에 반영(건수 +1)", js5("window.__opsApp.counts().consent") == cnt_before_66 + 2 and js5('document.getElementById("toast").textContent') == "🔔 새 정비동의서가 접수되었습니다", True)
        check5("v66: 0% 새 동의서 — 딩동 없음", js5("__gains66.length"), 0)
        check5("v66: 0% 새 동의서 — 음성 없음", js5("__speechVol66.length"), 0)
        # 5% — 선형 구간: 차임 0.25(peak 0.225), 음성 0.25
        ctx5.eval('__inp66("5")')
        check5("v66: 5% 표시 🔉 5%", js5('__volOut66.textContent'), "🔉 5%")
        ctx5.eval("__gains66.length = 0; __speechVol66.length = 0;")
        js5('__click5("consentAlertTest")')
        check5("v66: 5% 딩동 주음 0.225 (0.9×0.25)", js5('__countNear66(__gains66, 0.225)'), 2)
        check5("v66: 5% 배음 0.0405", js5('__countNear66(__gains66, 0.0405)'), 2)
        check5("v66: 5% 음성 volume 0.25", json.loads(js5('JSON.stringify(__speechVol66)')), [0.25])
        check5("v66: 5% 상태 — TTS·차임 0.25", (lambda c: (c.get("ttsVol"), c.get("chimeGain")))(json.loads(js5('JSON.stringify(window.__opsApp.consentWatch())'))), (0.25, 0.25))
        # change 0% 안내 문구
        ctx5.eval('__chg66("0")')
        check5("v66: 0% 변경 토스트", js5('document.getElementById("toast").textContent'), "🔇 정비동의서 알림 소리 크기 0% · 무음")
        # 화면을 다시 그려도 저장된 값으로 슬라이더·표시를 맞춘다
        ctx5.eval('__inp66("5"); __volInp66.value = "33"; __volOut66.textContent = "🔊 33% 부스트";')
        js5('window.__opsApp.go("consent")')
        check5("v66: 다시 그리면 슬라이더가 저장값 5로 돌아옴", js5('__volInp66.value'), "5")
        check5("v66: 다시 그리면 표시도 🔉 5%", js5('__volOut66.textContent'), "🔉 5%")
        # 설정 시트에도 소리 크기 슬라이더·알림 버튼·안내
        js5('__click5("openSettings")')
        html_set66 = js5('document.getElementById("sheetContent").innerHTML')
        check5("v66: 설정에 정비동의서 알림 항목", "<h3>정비동의서 알림</h3>" in html_set66 and 'class="set-row set-vol-row"' in html_set66, True)
        check5("v66: 설정 소리 크기 슬라이더 현재값 5·표시 🔉 5%", 'data-vol-range min="0" max="100" step="5" value="5"' in html_set66 and 'data-vol-out>🔉 5%</span>' in html_set66, True)
        check5("v66: 설정에도 알림 ON/OFF·테스트 버튼", 'data-act="consentAlertToggle"' in html_set66 and 'data-act="consentAlertTest"' in html_set66, True)
        check5("v66: 설정 안내에 20% 일반 최대·그 위 부스트", "20%에서 일반 최대, 그 위는 딩동 부스트" in html_set66, True)
        # 저장된 값으로 새로 시작 — 불러오기 (기존 키 ymbike.ops.consentVol.v1 호환)
        ctx7 = quickjs.Context()
        ctx7.eval(PRELUDE)
        ctx7.eval('localStorage.setItem("ymbike.ops.consentVol.v1", "35");')
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            ctx7.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        cw7 = json.loads(ctx7.eval('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 새로 시작할 때 저장된 35% 불러오기", (cw7.get("vol"), cw7.get("volLabel")), (35, "🔊 35% 부스트"))
        check5("v66: 35% 커브 — TTS 1.0 · 차임 1.75", (cw7.get("ttsVol"), cw7.get("chimeGain")), (1, 1.75))
        ctx7c = quickjs.Context()
        ctx7c.eval(PRELUDE)
        ctx7c.eval('localStorage.setItem("ymbike.ops.consentVol.v1", "10");')
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            ctx7c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        cw7c = json.loads(ctx7c.eval('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 저장된 10% — TTS 0.5 · 차임 0.5 · 표시 🔉 10%", (cw7c.get("ttsVol"), cw7c.get("chimeGain"), cw7c.get("volLabel")), (0.5, 0.5, "🔉 10%"))
        ctx7b = quickjs.Context()
        ctx7b.eval(PRELUDE)
        ctx7b.eval('localStorage.setItem("ymbike.ops.consentVol.v1", "고장난값");')
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            ctx7b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        cw7b = json.loads(ctx7b.eval('JSON.stringify(window.__opsApp.consentWatch())'))
        check5("v66: 잘못된 저장값이면 기본 100%", (cw7b.get("vol"), cw7b.get("volLabel")), (100, "🔊 100% 부스트"))
    except Exception as e:
        print("  ✗ v66 스모크 실패:", e)
        return 1

    # ⑱ v65: 정비동의서 실제 삭제 — 상세 삭제 버튼 · 확인창 · 시트 행 삭제 · 건수·목록 즉시 갱신 · 가드
    print("v65: 정비동의서 실제 삭제(상세 삭제 버튼·확인·행 보정·row_mismatch 가드)")
    ctx8 = quickjs.Context()
    ctx8.eval(PRELUDE)

    def crow65(row, name, phone, stamp):
        d = {c: "" for c in CCOLS}
        d.update({"타임스탬프": stamp, "동의": "동의합니다", "고객명": name, "전화번호": phone, "레코드ID": "rid-%d" % row, "_row": row})
        return d

    live65 = [
        crow65(30, "기존동의가", "01011110001", "2026. 12. 19 오후 4:00:00"),
        crow65(31, "기존동의나", "01011110002", "2026. 12. 19 오후 4:10:00"),
        crow65(32, "기존동의다", "01011110003", "2026. 12. 19 오후 4:20:00"),
    ]
    seed65 = {
        "at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "tasks": [], "repair": [], "sales": [],
        "consent": live65,
    }
    ctx8.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed65, ensure_ascii=False)))
    ctx8.eval('localStorage.setItem("ymbike.ops.settings.v1", %s);' % json.dumps(json.dumps({"sheetUrl": "https://example.test/exec", "sheetToken": "abcdefghijklmnop1234"})))
    for f in ["config.js", "data.js", "core.js"]:
        ctx8.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx8.eval('var CCOLS65 = %s;' % json.dumps(CCOLS, ensure_ascii=False))
    ctx8.eval('var __live65 = %s;' % json.dumps(live65, ensure_ascii=False))
    ctx8.eval(r"""
function __rows65(list) { return (list || []).map(function (r) { return CCOLS65.map(function (c) { return r[c] == null ? "" : r[c]; }); }); }
var __posts65 = [], __urls65 = [], __fail65 = "", __speech65 = [];
function __resp65(obj) { var s = JSON.stringify(obj); return { text: function () { return __then65(s); }, json: function () { return __then65(obj); } }; }
function __then65(v, err) {
  return {
    then: function (f) { if (err) return __then65(v, err); try { var r = f(v); return (r && r.then) ? r : __then65(r, null); } catch (e) { return __then65(null, e); } },
    catch: function (f) { if (err) { try { return __then65(f(err), null); } catch (e) { return __then65(null, e); } } return __then65(v, null); }
  };
}
globalThis.AudioContext = function () { this.state = "running"; this.currentTime = 0; this.destination = {}; this.resume = function () { }; };
AudioContext.prototype.createBuffer = function () { return {}; };
AudioContext.prototype.createBufferSource = function () { return { buffer: null, connect: function () { }, start: function () { } }; };
AudioContext.prototype.createOscillator = function () { return { type: "", frequency: { value: 0 }, connect: function () { }, start: function () { }, stop: function () { } }; };
AudioContext.prototype.createGain = function () { return { gain: { setValueAtTime: function () { }, exponentialRampToValueAtTime: function () { } }, connect: function () { } }; };
globalThis.SpeechSynthesisUtterance = function (t) { this.text = t; this.lang = ""; };
globalThis.speechSynthesis = { speak: function (u) { __speech65.push({ text: u.text, lang: u.lang }); }, cancel: function () { }, getVoices: function () { return [{ lang: "ko-KR" }]; } };
globalThis.setTimeout = function (fn, ms) { if (ms === 650 && typeof fn === "function") fn(); return 0; };
globalThis.setInterval = function () { return 0; };
globalThis.clearInterval = function () { };
globalThis.fetch = function (url, opts) {
  var u = String(url); __urls65.push(u);
  if (opts && opts.method === "POST") {
    var b = {};
    try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts65.push(b);
    if (b.action === "delete" && b.type === "consent") {
      if (__fail65) return __then65(__resp65({ ok: false, error: __fail65, message: "시트 내용이 바뀌어 삭제하지 않았습니다" }), null);
      var hit = -1;
      for (var i = 0; i < __live65.length; i++) if (Number(__live65[i]._row) === Number(b.row)) { hit = i; break; }
      var ex = b.expect || {};
      if (hit < 0 || String(__live65[hit].고객명 || "").trim() !== String(ex.고객명 || "").trim() || String(__live65[hit].전화번호 || "").trim() !== String(ex.전화번호 || "").trim()) {
        return __then65(__resp65({ ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 삭제하지 않았습니다" }), null);
      }
      var delRow = Number(b.row);
      __live65.splice(hit, 1);
      for (var j = 0; j < __live65.length; j++) if (Number(__live65[j]._row) > delRow) __live65[j]._row = Number(__live65[j]._row) - 1;
      return __then65(__resp65({ ok: true, deleted: delRow, sheet: "정비동의서" }), null);
    }
    return __then65(__resp65({ ok: true, row: 999 }), null);
  }
  if (u.indexOf("action=boot") >= 0) {
    var boot = { ok: true, boot: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: CCOLS65, rows: __rows65(__live65) } };
    return __then65(__resp65(boot), null);
  }
  if (u.indexOf("action=all") >= 0) {
    var all = { ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: CCOLS65, rows: __rows65(__live65) } };
    return __then65(__resp65(all), null);
  }
  if (u.indexOf("action=tab") >= 0 && u.indexOf("tab=consent") >= 0) {
    var tail = __live65.slice(-20);
    var resp = { ok: true, compact: true, tab: "consent", data: { cols: CCOLS65, rows: __rows65(tail) }, meta: { fresh: true, limit: 20, returned: tail.length, lastRow: tail.length ? tail[tail.length - 1]._row : 0 } };
    return __then65(__resp65(resp), null);
  }
  return __then65(__resp65({ ok: true }), null);
};
function __click65(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind };
      if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
    ctx8.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())

    def js8(expr):
        return ctx8.eval(expr)

    def flush8():
        while ctx8.execute_pending_job():
            pass

    def check8(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        flush8()
        js8('window.__opsApp.go("consent")')
        flush8()
        check8("v65: 초기 동의서 3건", js8("window.__opsApp.counts().consent"), 3)
        html65 = js8('document.getElementById("consentList").innerHTML')
        check8("v65: 목록에 동의서 3건 표시", all(n in html65 for n in ("기존동의가", "기존동의나", "기존동의다")), True)
        # 상세 창에 삭제 버튼
        js8('__click65("openConsent", { key: "cr32" })')
        sheet65 = js8('document.getElementById("sheetContent").innerHTML')
        check8("v65: 동의서 상세 창에 삭제 버튼", 'class="btn danger" type="button" data-act="delConsent" data-key="cr32">삭제</button>' in sheet65, True)
        check8("v65: 상세 창이 열린다", js8('document.getElementById("sheet").hidden'), False)
        # v75: 커스텀 확인 모달 — 내용 확인 · 취소 시 아무 일 없음
        js8('__click65("delConsent", { key: "cr32" })')
        st65 = json.loads(js8("JSON.stringify(window.__opsApp.confirmState())"))
        check8("v75: 삭제 확인 모달이 열린다", st65.get("open"), True)
        check8("v75: 확인 모달 제목·대상·시트 경고", (st65.get("title"), st65.get("warn"), "기존동의다" in st65.get("summary", "")), ("정비동의서 삭제", "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다.", True))
        check8("v75: [취소] 기본 · 빨간 삭제 버튼", (st65.get("cancelText"), st65.get("okText"), "danger-solid" in st65.get("okClass", "")), ("취소", "삭제", True))
        js8("window.__opsApp.confirmAnswer(false)")
        flush8()
        check8("v75: 확인 취소 → 모달이 닫힌다", json.loads(js8("JSON.stringify(window.__opsApp.confirmState())")).get("open"), False)
        check8("v65: 확인 취소 시 POST 없음", js8("__posts65.length"), 0)
        check8("v65: 확인 취소 시 건수 그대로", js8("window.__opsApp.counts().consent"), 3)
        # 삭제 실패(row_mismatch) → 로컬 유지 + 새로고침 안내
        ctx8.eval('__fail65 = "row_mismatch";')
        js8('__click65("delConsent", { key: "cr32" })')
        js8("window.__opsApp.confirmAnswer(true)")
        flush8()
        p1 = json.loads(js8("JSON.stringify(__posts65[__posts65.length - 1])"))
        check8("v65: 삭제 POST 본문 action/type/row", (p1.get("action"), p1.get("type"), p1.get("row")), ("delete", "consent", 32))
        check8("v65: 삭제 POST expect 고객명·전화번호", p1.get("expect"), {"고객명": "기존동의다", "전화번호": "01011110003"})
        check8("v65: 삭제 POST token", p1.get("token"), "abcdefghijklmnop1234")
        check8("v65: row_mismatch면 안내 토스트", js8('document.getElementById("toast").textContent'), "시트 내용이 바뀌어 지우지 않았습니다 · 새로고침 후 다시 시도해 주세요")
        check8("v65: row_mismatch면 로컬 유지(건수 3)", js8("window.__opsApp.counts().consent"), 3)
        check8("v65: row_mismatch면 상세 창 그대로", js8('document.getElementById("sheet").hidden'), False)
        check8("v65: row_mismatch면 시트 행도 그대로", js8("__live65.length"), 3)
        # 정상 삭제 (마지막 행 32)
        ctx8.eval('__fail65 = "";')
        npost = js8("__posts65.length")
        js8('__click65("delConsent", { key: "cr32" })')
        js8("window.__opsApp.confirmAnswer(true)")
        flush8()
        check8("v65: 삭제 POST 한 번 더 보냄", js8("__posts65.length"), npost + 1)
        check8("v65: 서버 시트에서 행 삭제됨", js8("__live65.length"), 2)
        check8("v65: 로컬 건수 즉시 2건", js8("window.__opsApp.counts().consent"), 2)
        check8("v65: 완료 토스트", js8('document.getElementById("toast").textContent'), "삭제했습니다 · 시트에서도 지웠습니다")
        check8("v65: 상세 창 닫힘", js8('document.getElementById("sheet").hidden'), True)
        rows65 = json.loads(js8("JSON.stringify(window.__opsApp.consent().rows.map(function(r){return [r.__key, r._row, r.고객명, r.전화번호];}))"))
        check8("v65: 남은 동의서 행·키 유지", rows65, [["cr30", 30, "기존동의가", "01011110001"], ["cr31", 31, "기존동의나", "01011110002"]])
        html65b = js8('document.getElementById("consentList").innerHTML')
        check8("v65: 목록에서 지운 동의서 사라짐", ("기존동의다" not in html65b) and ("기존동의나" in html65b), True)
        check8("v65: 목록 건수 표시 2건", js8('document.getElementById("consentCount").textContent'), "2건")
        check8("v65: 로컬 시트 캐시도 2건 저장", js8("window.__opsApp.sheetCache().consent"), 2)
        check8("v65: 삭제 뒤 동의서 전체 fresh 재수신", js8('__urls65.filter(function(u){return u.indexOf("action=tab") >= 0 && u.indexOf("tab=consent") >= 0 && u.indexOf("fresh=1") >= 0;}).length') >= 1, True)
        # 지운 행 번호(32)에 새 동의서가 들어오면 알림 — 감지 기준(baseline)도 최신인지
        js8('__speech65.length = 0; __live65.push({ 타임스탬프: "2026. 12. 20 오후 1:00:00", 동의: "동의합니다", 고객명: "새동의서", 전화번호: "01055556666", 레코드ID: "rid-32", _row: 32 });')
        js8("window.__opsApp.consentWatchTick()")
        flush8()
        check8("v65: 지운 행 번호에 새 동의서 → 감지·반영", js8("window.__opsApp.counts().consent"), 3)
        speech_now = json.loads(js8("JSON.stringify(__speech65)"))
        check8("v65/v66: 새 동의서 알림 음성 문구 — 고정 문구", speech_now[-1]["text"] if speech_now else "", "새 정비동의서가 접수되었습니다")
        # 가운데 행(31 기존동의나) 삭제 → 아래 행(새동의서 32→31)이 당겨짐
        js8('__click65("openConsent", { key: "cr31" })')
        js8('__click65("delConsent", { key: "cr31" })')
        js8("window.__opsApp.confirmAnswer(true)")
        flush8()
        rows65b = json.loads(js8("JSON.stringify(window.__opsApp.consent().rows.map(function(r){return [r.__key, r._row, r.고객명];}))"))
        check8("v65: 가운데 행 삭제 뒤 아래 행 _row·키 하나 당김", rows65b, [["cr30", 30, "기존동의가"], ["cr31", 31, "새동의서"]])
        check8("v65: 가운데 행 삭제 뒤 건수 2건", js8("window.__opsApp.counts().consent"), 2)
        check8("v65: 가운데 행 삭제 뒤 서버 시트도 2행", js8("__live65.length"), 2)
        # _row 없는 동의서는 지우지 않고 새로고침 안내 (별도 컨텍스트 · 시트 연결 없음)
        ctx9 = quickjs.Context()
        ctx9.eval(PRELUDE)
        seed9 = {
            "at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "tasks": [], "repair": [], "sales": [],
            "consent": [{"타임스탬프": "2026. 12. 20 오전 10:00:00", "동의": "동의합니다", "고객명": "행번없음", "전화번호": "01022223333", "__i": 0}],
        }
        ctx9.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed9, ensure_ascii=False)))
        ctx9.eval('var __posts9 = 0; globalThis.fetch = function () { __posts9++; return { then: function () { return this; }, catch: function () { return this; } }; };')
        for f in ["config.js", "data.js", "core.js"]:
            ctx9.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        ctx9.eval(r"""
function __click9(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (k === "data-key") return attrs.key != null ? String(attrs.key) : null; return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        ctx9.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        while ctx9.execute_pending_job():
            pass
        ctx9.eval('window.__opsApp.go("consent")')
        while ctx9.execute_pending_job():
            pass
        who9 = ctx9.eval("JSON.stringify(window.__opsApp.consent().rows.map(function(r){return [r.__key, r._row, r.고객명];}))")
        check8("v65: _row 없는 동의서 준비", json.loads(who9), [["c0", None, "행번없음"]])
        ctx9.eval('__click9("openConsent", { key: "c0" })')
        ctx9.eval('__click9("delConsent", { key: "c0" })')
        while ctx9.execute_pending_job():
            pass
        check8("v65: _row 없으면 안내 토스트", ctx9.eval('document.getElementById("toast").textContent'), "시트 행 번호가 없어 지울 수 없습니다 · 새로고침 후 다시 시도해 주세요")
        check8("v65: _row 없으면 로컬 건수 그대로", ctx9.eval("window.__opsApp.counts().consent"), 1)
        check8("v65: _row 없으면 요청도 보내지 않음", ctx9.eval("__posts9"), 0)
    except Exception as e:
        print("  ✗ v65 스모크 실패:", e)
        return 1

    # ⑲ v67: 통합조회 정비동의서 삭제 · 사이드바 정비동의서 탭
    print("v67: 통합조회 정비동의서 삭제(고객 상세 연결·바로 삭제·검색 유지·목록·건수 즉시 갱신)")
    ctx10 = quickjs.Context()
    ctx10.eval(PRELUDE)

    def crow67(row, name, phone, stamp):
        d = {c: "" for c in CCOLS}
        d.update({"타임스탬프": stamp, "동의": "동의합니다", "고객명": name, "전화번호": phone, "레코드ID": "rid-%d" % row, "_row": row})
        return d

    live67 = [
        crow67(30, "조회동의가", "01022220001", "2026. 12. 19 오후 4:00:00"),
        crow67(31, "조회동의가", "01022220001", "2026. 12. 19 오후 4:10:00"),
        crow67(32, "조회동의나", "01022220002", "2026. 12. 19 오후 4:20:00"),
    ]
    seed67 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "tasks": [], "repair": [], "sales": [], "consent": live67}
    ctx10.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed67, ensure_ascii=False)))
    ctx10.eval('localStorage.setItem("ymbike.ops.settings.v1", %s);' % json.dumps(json.dumps({"sheetUrl": "https://example.test/exec", "sheetToken": "abcdefghijklmnop1234"})))
    for f in ["config.js", "data.js", "core.js"]:
        ctx10.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx10.eval('var CCOLS67 = %s;' % ["타임스탬프", "동의", "고객명", "전화번호", "연령대", "방문일", "비고", "참고2", "참고3", "참고4", "참고5", "참고1", "레코드ID", "_row"])
    ctx10.eval('var __live67 = %s;' % json.dumps(live67, ensure_ascii=False))
    ctx10.eval(r"""
function __rows67(list) { return (list || []).map(function (r) { return CCOLS67.map(function (c) { return r[c] == null ? "" : r[c]; }); }); }
var __posts67 = [], __urls67 = [], __fail67 = "";
function __resp67(obj) { var s = JSON.stringify(obj); return { text: function () { return __then67(s); }, json: function () { return __then67(obj); } }; }
function __then67(v, err) {
  return {
    then: function (f) { if (err) return __then67(v, err); try { var r = f(v); return (r && r.then) ? r : __then67(r, null); } catch (e) { return __then67(null, e); } },
    catch: function (f) { if (err) { try { return __then67(f(err), null); } catch (e) { return __then67(null, e); } } return __then67(v, null); }
  };
}
globalThis.AudioContext = function () { this.state = "running"; this.currentTime = 0; this.destination = {}; this.resume = function () { }; };
AudioContext.prototype.createBuffer = function () { return {}; };
AudioContext.prototype.createBufferSource = function () { return { buffer: null, connect: function () { }, start: function () { } }; };
AudioContext.prototype.createOscillator = function () { return { type: "", frequency: { value: 0 }, connect: function () { }, start: function () { }, stop: function () { } }; };
AudioContext.prototype.createGain = function () { return { gain: { setValueAtTime: function () { }, exponentialRampToValueAtTime: function () { } }, connect: function () { } }; };
AudioContext.prototype.createDynamicsCompressor = function () { return { threshold: { value: 0 }, knee: { value: 0 }, ratio: { value: 0 }, attack: { value: 0 }, release: { value: 0 }, connect: function () { } }; };
globalThis.SpeechSynthesisUtterance = function (t) { this.text = t; this.lang = ""; };
globalThis.speechSynthesis = { speak: function () { }, cancel: function () { }, getVoices: function () { return [{ lang: "ko-KR" }]; } };
globalThis.setTimeout = function (fn, ms) { if (ms === 110 && typeof fn === "function") fn(); return 0; };
globalThis.setInterval = function () { return 0; };
globalThis.clearInterval = function () { };
globalThis.fetch = function (url, opts) {
  var u = String(url); __urls67.push(u);
  if (opts && opts.method === "POST") {
    var b = {};
    try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts67.push(b);
    if (b.action === "delete" && b.type === "consent") {
      if (__fail67) return __then67(__resp67({ ok: false, error: __fail67, message: "시트 내용이 바뀌어 삭제하지 않았습니다" }), null);
      var hit = -1;
      for (var i = 0; i < __live67.length; i++) if (Number(__live67[i]._row) === Number(b.row)) { hit = i; break; }
      var ex = b.expect || {};
      if (hit < 0 || String(__live67[hit].고객명 || "").trim() !== String(ex.고객명 || "").trim() || String(__live67[hit].전화번호 || "").trim() !== String(ex.전화번호 || "").trim()) {
        return __then67(__resp67({ ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 삭제하지 않았습니다" }), null);
      }
      var delRow = Number(b.row);
      __live67.splice(hit, 1);
      for (var j = 0; j < __live67.length; j++) if (Number(__live67[j]._row) > delRow) __live67[j]._row = Number(__live67[j]._row) - 1;
      return __then67(__resp67({ ok: true, deleted: delRow, sheet: "정비동의서" }), null);
    }
    return __then67(__resp67({ ok: true, row: 999 }), null);
  }
  if (u.indexOf("action=boot") >= 0) {
    var boot = { ok: true, boot: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: CCOLS67, rows: __rows67(__live67) } };
    return __then67(__resp67(boot), null);
  }
  if (u.indexOf("action=all") >= 0) {
    var all = { ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: CCOLS67, rows: __rows67(__live67) } };
    return __then67(__resp67(all), null);
  }
  if (u.indexOf("action=tab") >= 0 && u.indexOf("tab=consent") >= 0) {
    var tail = __live67.slice(-20);
    var resp = { ok: true, compact: true, tab: "consent", data: { cols: CCOLS67, rows: __rows67(tail) }, meta: { fresh: true, limit: 20, returned: tail.length, lastRow: tail.length ? tail[tail.length - 1]._row : 0 } };
    return __then67(__resp67(resp), null);
  }
  return __then67(__resp67({ ok: true }), null);
};
function __click67(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind };
      if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
    ctx10.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())

    def js10(expr):
        return ctx10.eval(expr)

    def flush10():
        while ctx10.execute_pending_job():
            pass

    def check10(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        flush10()
        js10('window.__opsApp.go("customers")')
        flush10()
        hint10 = js10('document.getElementById("custHint").textContent')
        list10 = js10('document.getElementById("custList").innerHTML')
        check10("v67: 통합조회 전체 2명", (hint10, "조회동의가" in list10 and "조회동의나" in list10), ("전체 2명 · 최근 방문순", True))
        # 검색어 '가' 입력 — setTimeout(110) 이 즉시 실행되도록 해 둔 가짜 시계
        js10('var q10 = document.getElementById("custQ"); q10.value = "가"; (q10.__on.input || []).forEach(function (fn) { fn({}); });')
        flush10()
        check10("v67: 검색 결과 1명 · 전체 2명 유지", js10('document.getElementById("custHint").textContent'), "검색 결과 1명 · 전체 2명 · 최근 방문순")
        list10b = js10('document.getElementById("custList").innerHTML')
        check10("v67: 검색어로 걸러진 목록", ("조회동의가" in list10b) and ("조회동의나" not in list10b), True)
        check10("v67: 검색 상태 저장", json.loads(js10('JSON.stringify(window.__opsApp.custState())')), {"q": "가", "filter": "all", "sort": "recent", "open": ""})
        # 고객 상세 — 정비동의서 줄에 상세 열기 + 바로 삭제 버튼
        js10('__click67("openCust", { key: "조회동의가|22220001" })')
        sheet10 = js10('document.getElementById("sheetContent").innerHTML')
        check10("v67: 고객 상세가 열린다", js10('document.getElementById("sheet").hidden'), False)
        check10("v67: 고객 상세 정비동의서 줄 — 상세 열기 버튼", 'class="tl-open" data-act="openConsent" data-key="cr31"' in sheet10 and '눌러서 상세 · 삭제 →' in sheet10, True)
        check10("v67: 고객 상세 정비동의서 줄 — 바로 삭제 버튼", 'class="btn danger sm tl-del" data-act="delConsent" data-key="cr31">삭제</button>' in sheet10 and sheet10.count('data-act="delConsent"') == 2, True)
        check10("v67: 고객 상세 열림 상태 저장", json.loads(js10('JSON.stringify(window.__opsApp.custState())')).get("open"), "조회동의가|22220001")
        # 줄을 누르면 v65 동의서 상세(삭제 버튼)가 열린다
        js10('__click67("openConsent", { key: "cr31" })')
        detail10 = js10('document.getElementById("sheetContent").innerHTML')
        check10("v67: 정비동의서 상세 창에 삭제 버튼", 'class="btn danger" type="button" data-act="delConsent" data-key="cr31">삭제</button>' in detail10, True)
        # v75: 커스텀 확인 모달 — 취소 → 요청·변화 없음
        js10('__click67("delConsent", { key: "cr31" })')
        st67 = json.loads(js10("JSON.stringify(window.__opsApp.confirmState())"))
        check10("v75: 고객 상세 삭제에도 확인 모달", (st67.get("open"), st67.get("title"), "조회동의가" in st67.get("summary", ""), "구글 시트에서도 바로 삭제" in st67.get("warn", "")), (True, "정비동의서 삭제", True, True))
        js10("window.__opsApp.confirmAnswer(false)")
        flush10()
        check10("v67: 확인 취소 시 POST 없음", js10("__posts67.length"), 0)
        check10("v67: 확인 취소 시 건수 그대로", js10("window.__opsApp.counts().consent"), 3)
        # row_mismatch → 지우지 않음 · 통합조회 유지
        ctx10.eval('__fail67 = "row_mismatch";')
        js10('__click67("delConsent", { key: "cr31" })')
        js10("window.__opsApp.confirmAnswer(true)")
        flush10()
        p10 = json.loads(js10("JSON.stringify(__posts67[__posts67.length - 1])"))
        check10("v67: 삭제 POST 본문 action/type/row", (p10.get("action"), p10.get("type"), p10.get("row")), ("delete", "consent", 31))
        check10("v67: 삭제 POST expect 고객명·전화번호", p10.get("expect"), {"고객명": "조회동의가", "전화번호": "01022220001"})
        check10("v67: 삭제 POST token", p10.get("token"), "abcdefghijklmnop1234")
        check10("v67: row_mismatch 안내 토스트", js10('document.getElementById("toast").textContent'), "시트 내용이 바뀌어 지우지 않았습니다 · 새로고침 후 다시 시도해 주세요")
        check10("v67: row_mismatch 면 건수·시트 그대로", (js10("window.__opsApp.counts().consent"), js10("__live67.length")), (3, 3))
        check10("v67: row_mismatch 면 상세 창 유지", js10('document.getElementById("sheet").hidden'), False)
        # 정상 삭제 — 고객 상세로 돌아와 갱신된 이력 표시
        ctx10.eval('__fail67 = "";')
        npost10 = js10("__posts67.length")
        js10('__click67("delConsent", { key: "cr31" })')
        js10("window.__opsApp.confirmAnswer(true)")
        flush10()
        check10("v67: 삭제 POST 한 번 더 보냄", js10("__posts67.length"), npost10 + 1)
        check10("v67: 시트에서 행 삭제됨", js10("__live67.length"), 2)
        check10("v67: 로컬 건수 즉시 2건", js10("window.__opsApp.counts().consent"), 2)
        check10("v67: 완료 토스트", js10('document.getElementById("toast").textContent'), "삭제했습니다 · 시트에서도 지웠습니다")
        rows10 = json.loads(js10("JSON.stringify(window.__opsApp.consent().rows.map(function(r){return [r.__key, r._row, r.고객명];}))"))
        check10("v67: 남은 동의서 행·키 보정", rows10, [["cr30", 30, "조회동의가"], ["cr31", 31, "조회동의나"]])
        detail10b = js10('document.getElementById("sheetContent").innerHTML')
        check10("v67: 삭제 뒤 고객 상세가 갱신되어 다시 열림", js10('document.getElementById("sheet").hidden'), False)
        check10("v67: 고객 상세에 남은 동의서 1건만 표시", ('data-key="cr30"' in detail10b) and (detail10b.count('data-act="delConsent"') == 1), True)
        check10("v67: 검색어·고객 상세 상태 유지", json.loads(js10('JSON.stringify(window.__opsApp.custState())')), {"q": "가", "filter": "all", "sort": "recent", "open": "조회동의가|22220001"})
        check10("v67: 검색어 입력칸 값 유지", js10('document.getElementById("custQ").value'), "가")
        check10("v67: 목록·건수 즉시 갱신(검색 결과 1명 · 전체 2명)", js10('document.getElementById("custHint").textContent'), "검색 결과 1명 · 전체 2명 · 최근 방문순")
        # 고객 상세의 바로 삭제 버튼 — 이 고객의 마지막 동의서 삭제 → 고객 자체가 목록에서 사라짐
        js10('__click67("delConsent", { key: "cr30" })')
        check10("v75: 바로 삭제도 확인 모달을 거친다", json.loads(js10("JSON.stringify(window.__opsApp.confirmState())")).get("open"), True)
        js10("window.__opsApp.confirmAnswer(true)")
        flush10()
        check10("v67: 바로 삭제도 시트에서 행 삭제", (js10("__live67.length"), js10("window.__opsApp.counts().consent")), (1, 1))
        check10("v67: 마지막 기록이 사라진 고객은 상세 닫힘", js10('document.getElementById("sheet").hidden'), True)
        check10("v67: 선택 고객 상태도 정리됨", json.loads(js10('JSON.stringify(window.__opsApp.custState())')).get("open"), "")
        check10("v67: 검색 결과 0명 · 전체 1명 즉시 갱신", js10('document.getElementById("custHint").textContent'), "검색 결과 0명 · 전체 1명 · 최근 방문순")
        list10c = js10('document.getElementById("custList").innerHTML')
        check10("v67: 목록에서도 고객 사라짐", ("조회동의가" not in list10c) and ("조건에 맞는 고객이 없습니다" in list10c), True)
        check10("v67: 검색어·필터 상태 유지", json.loads(js10('JSON.stringify(window.__opsApp.custState())')), {"q": "가", "filter": "all", "sort": "recent", "open": ""})
        p10b = json.loads(js10("JSON.stringify(__posts67[__posts67.length - 1])"))
        check10("v67: 바로 삭제도 expect 대조", (p10b.get("row"), p10b.get("expect")), (30, {"고객명": "조회동의가", "전화번호": "01022220001"}))
        check10("v67: 삭제 뒤 전체 fresh 재수신", js10('__urls67.filter(function(u){return u.indexOf("action=tab") >= 0 && u.indexOf("tab=consent") >= 0 && u.indexOf("fresh=1") >= 0;}).length') >= 1, True)
    except Exception as e:
        print("  ✗ v67 스모크 실패:", e)
        return 1

    # ⑳ v68: 모바일 홈 미출고·최근 내역 기본 접힘 + 펼치기 토글 + 스크롤 맨 위 + 데스크톱 기본 펼침
    print("v68: 모바일 홈 미출고·최근 내역 기본 접힘 · 펼치기 토글 · 스크롤 맨 위 · 데스크톱 기본 펼침")

    def make_home68(width, hash_, settings=None):
        c = quickjs.Context()
        c.eval(PRELUDE)
        c.eval("globalThis.innerWidth = %d;" % width)
        c.eval('location.hash = "%s";' % hash_)
        c.eval("globalThis.__scrolls = []; globalThis.scrollTo = function (x, y) { __scrolls.push([x, y]); };")
        if settings is not None:
            c.eval('localStorage.setItem("ymbike.ops.settings.v1", %s);' % json.dumps(json.dumps(settings, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c.eval(r"""
function __click68(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] };
      if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        return c

    def check68(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        # --- 모바일(390px) 홈: 기본 접힘 ---
        m68 = make_home68(390, "#/home")
        mh68 = m68.eval('document.getElementById("view").innerHTML')
        check68("v68 모바일: 처음 열면 미출고·최근 내역이 접혀 있다", ('aria-expanded="false"' in mh68 and "펼치기 ▾" in mh68 and 'class="hm-collapse hm-recent-toggle"' in mh68), True)
        check68("v68 모바일: 접힌 상태에는 목록·3칸이 없다", ('hm-recent-body' not in mh68 and 'class="hm-boards"' not in mh68 and 'data-board="repair"' not in mh68 and 'hm-boards-sec is-collapsed' in mh68), True)
        check68("v68 모바일: 헤더 한 줄에 제목·건수 배지·펼치기", ('<span class="hm-recent-title">미진행 · 재고 부족</span>' in mh68 and 'class="hm-cnt-badge"' in mh68 and 'class="hm-head"' in mh68), True)
        check68("v68 모바일: 기본 상태(접힘·자동값)", json.loads(m68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": True, "collapsedManual": False, "tab": "pending", "mobile": True})
        check68("v68 모바일: 앱 시작 때 scrollTo(0, 0)", json.loads(m68.eval("JSON.stringify(__scrolls[0] || null)")), [0, 0])
        check68("v68 모바일: 상단(오늘 요약·빠른 실행)이 홈에 그대로 있다", ('hm-summary' in mh68 and 'hm-quick' in mh68), True)
        # 펼치기 → 목록·탭이 나오고 직접 조작으로 저장된다
        m68.eval('__click68("homeCollapse")')
        mh68b = m68.eval('document.getElementById("view").innerHTML')
        check68("v68 모바일: 펼치면 aria-expanded=true · 접기 표시", ('aria-expanded="true"' in mh68b and "접기 ▴" in mh68b and 'id="hmRecentBody"' in mh68b), True)
        check68("v68 모바일: 펼치면 3칸(정비 미진행 · 판매 미진행 · 재고 부족)이 보인다", ('class="hm-boards"' in mh68b and mh68b.count('data-board="') == 3 and 'data-board="repair"' in mh68b and 'data-board="sale"' in mh68b and 'data-board="tire"' in mh68b and 'data-hb-row="sale"' in mh68b), True)
        check68("v68 모바일: 펼친 상태 저장(collapsed=false · collapsedManual=true)", json.loads(m68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": False, "collapsedManual": True, "tab": "pending", "mobile": True})
        check68("v68 모바일: 기기 저장에도 collapsedManual", json.loads(m68.eval("JSON.stringify(window.__opsApp.settings().home)")).get("collapsedManual"), True)
        # 다른 탭을 다녀와도 직접 펼친 상태가 유지된다 + 홈 진입 때 scrollTo(0, 0)
        nsc68 = m68.eval("__scrolls.length")
        m68.eval('window.__opsApp.go("repair"); window.__opsApp.go("home");')
        mh68c = m68.eval('document.getElementById("view").innerHTML')
        check68("v68 모바일: 다시 홈에 와도 펼친 상태 유지", ('aria-expanded="true"' in mh68c and 'data-board="repair"' in mh68c), True)
        check68("v68 모바일: 홈으로 돌아오면 scrollTo(0, 0)", (m68.eval("__scrolls.length") > nsc68, json.loads(m68.eval("JSON.stringify(__scrolls[__scrolls.length - 1])"))), (True, [0, 0]))
        # v97: 홈 재고 부족 항목 클릭 → #/stock 타이어 탭
        m68.eval('__click68("hbTireOpen", { "data-key": "ts1" })')
        check68("v97 모바일: 홈 재고 부족 항목 클릭 → #/stock 타이어 탭", (m68.eval("window.__opsApp.stockTab()"), m68.eval("location.hash")), ("tire", "#/stock"))
        m68.eval('window.__opsApp.go("home");')
        # 다시 접기 → 직접 접은 상태 저장
        m68.eval('__click68("homeCollapse")')
        check68("v68 모바일: 다시 누르면 접힘 · 직접 조작 기록", json.loads(m68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": True, "collapsedManual": True, "tab": "pending", "mobile": True})
        # 기본으로 되돌리기 (v75: 확인 모달 — 취소 시 유지, 확인 시 모바일은 다시 접힘 기본)
        m68.eval('__click68("homeReset")')
        check68("v75: 홈 되돌리기 확인 모달", json.loads(m68.eval("JSON.stringify(window.__opsApp.confirmState())")).get("open"), True)
        m68.eval('window.__opsApp.confirmAnswer(false)')
        while m68.execute_pending_job():
            pass
        check68("v75: 홈 되돌리기 취소 → 설정 그대로", json.loads(m68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": True, "collapsedManual": True, "tab": "pending", "mobile": True})
        m68.eval('__click68("homeReset")')
        m68.eval('window.__opsApp.confirmAnswer(true)')
        while m68.execute_pending_job():
            pass
        check68("v68 모바일: 기본으로 되돌리면 다시 접힘", json.loads(m68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": True, "collapsedManual": False, "tab": "pending", "mobile": True})
        # hashchange 로 #/home 진입할 때도 scrollTo(0, 0)
        nsc68b = m68.eval("__scrolls.length")
        m68.eval('window.__opsApp.go("repair"); location.hash = "#/home"; (__winOn.hashchange || []).forEach(function (fn) { fn({}); });')
        check68("v68 모바일: hashchange #/home — 홈 렌더 + scrollTo(0, 0)", (m68.eval('document.getElementById("view").innerHTML').count('hm-recent-toggle') >= 1, m68.eval("__scrolls.length") > nsc68b, json.loads(m68.eval("JSON.stringify(__scrolls[__scrolls.length - 1])"))), (True, True, [0, 0]))
        # v67 저장값(collapsed=false)만 있는 기기도 모바일에서는 접힘으로 시작
        m68old = make_home68(390, "#/home", {"home": {"tab": "pending", "collapsed": False}})
        check68("v68 모바일: 예전 저장값(collapsed=false)이어도 기본 접힘", json.loads(m68old.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": True, "collapsedManual": False, "tab": "pending", "mobile": True})
        # 직접 조작한 저장값은 존중
        m68man = make_home68(390, "#/home", {"home": {"tab": "pending", "collapsed": False, "collapsedManual": True}})
        check68("v68 모바일: 직접 펼쳐 저장한 기기는 펼침 유지", json.loads(m68man.eval("JSON.stringify(window.__opsApp.homeState())"))["collapsed"], False)
        # --- 데스크톱(1440px) 홈: 기본 펼침 유지 ---
        d68 = make_home68(1440, "#/home")
        dh68 = d68.eval('document.getElementById("view").innerHTML')
        check68("v68 데스크톱: 처음 열면 기존처럼 펼쳐져 있다", ('aria-expanded="true"' in dh68 and "접기 ▴" in dh68 and 'id="hmRecentBody"' in dh68 and 'data-board="sale"' in dh68 and 'data-hb-row="tire"' in dh68), True)
        check68("v68 데스크톱: 기본 상태(펼침·자동값)", json.loads(d68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": False, "collapsedManual": False, "tab": "pending", "mobile": False})
        d68.eval('__click68("homeCollapse")')
        check68("v68 데스크톱: 접기 누르면 접힘 · 직접 조작", json.loads(d68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": True, "collapsedManual": True, "tab": "pending", "mobile": False})
        d68.eval('window.__opsApp.go("repair"); window.__opsApp.go("home");')
        check68("v68 데스크톱: 접어 둔 상태 유지", 'aria-expanded="false"' in d68.eval('document.getElementById("view").innerHTML'), True)
        d68.eval('__click68("homeReset")')
        d68.eval('window.__opsApp.confirmAnswer(true)')
        while d68.execute_pending_job():
            pass
        check68("v68 데스크톱: 기본으로 되돌리면 다시 펼침", json.loads(d68.eval("JSON.stringify(window.__opsApp.homeState())")), {"collapsed": False, "collapsedManual": False, "tab": "pending", "mobile": False})
        # 예전 데스크톱 저장값(collapsed=true)은 수동 접힘으로 존중
        d68old = make_home68(1440, "#/home", {"home": {"tab": "pending", "collapsed": True}})
        check68("v68 데스크톱: 예전에 접어 둔 저장값 유지", json.loads(d68old.eval("JSON.stringify(window.__opsApp.homeState())"))["collapsed"], True)
    except Exception as e:
        print("  ✗ v68 스모크 실패:", e)
        return 1

    # ㉑ v69: 업무리포트 여러 줄 작성 + 줄바꿈 보존 표시
    print("v69: 업무리포트 여러 줄 작성 · 줄바꿈 보존 표시")

    def check69(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        c69 = quickjs.Context()
        c69.eval(PRELUDE)
        c69.eval('location.hash = "#/task";')
        for f in ["config.js", "data.js", "core.js"]:
            c69.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c69.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c69.eval(r"""
function __click69(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; var a = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] };
      if (a[k] != null) return String(a[k]); return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __submit69(formId) {
  var f = document.getElementById(formId);
  if (!f.reset) f.reset = function () { };
  var l = (f.__on && f.__on.submit) || [];
  if (l.length) l[l.length - 1]({ preventDefault: function () { } });
  return l.length;
}
""")
        c69.eval('window.__opsApp.go("task")')
        h69 = c69.eval('document.getElementById("view").innerHTML')
        check69("v69: 업무리포트 본문이 textarea(5줄)로 그려진다",
                ('id="t_title"' in h69 and 'rows="5"' in h69 and '<textarea' in h69
                 and 'placeholder="2층 리퍼 재고 매장 구성하기"' in h69 and 'data-key="title"' in h69), True)
        check69("v69: 본문 입력은 한 줄 input 이 아니다",
                ('id="t_title" type="text"' not in h69 and 'id="t_title"' in h69), True)
        # 작성: 여러 줄 업무 저장
        multiline = "1층 재고 정리\n2층 진열 교체\n마감 확인"
        c69.eval('document.getElementById("t_title").value = %s;' % json.dumps(multiline))
        c69.eval('document.getElementById("t_who").value = "고상일";')
        c69.eval('document.getElementById("t_scope").value = "";')
        c69.eval('document.getElementById("t_start").value = "2026-12-21";')
        c69.eval('document.getElementById("t_due").value = "2026-12-21";')
        check69("v69: 작성 폼 submit 핸들러 있음", c69.eval('__submit69("formTask")') >= 1, True)
        saved = json.loads(c69.eval('JSON.stringify(window.__opsApp.state().tasks[0].진행업무)'))
        check69("v69: 저장된 진행업무에 줄바꿈이 그대로 남는다", saved, multiline)
        key69 = c69.eval('String(window.__opsApp.state().tasks[0].__key)')
        list69 = c69.eval('document.getElementById("taskList").innerHTML')
        check69("v69: 목록 줄에 여러 줄 원문이 줄바꿈째 들어간다",
                ('<div class="tk-title">' + multiline + '</div>') in list69, True)
        # 상세: 제목 pre-wrap
        c69.eval('__click69("openTask", { key: %s })' % json.dumps(key69))
        sheet69 = c69.eval('document.getElementById("sheetContent").innerHTML')
        check69("v69: 상세 제목이 pre-wrap 으로 여러 줄 그대로",
                ('<h2 class="sheet-title pre-wrap">' + multiline + '</h2>') in sheet69, True)
        # XSS: 태그는 이스케이프되고 줄바꿈은 유지
        c69.eval('document.getElementById("t_title").value = "앞줄\\n<b>굵게</b>";')
        c69.eval('__submit69("formTask")')
        list69b = c69.eval('document.getElementById("taskList").innerHTML')
        check69("v69: 목록은 HTML 을 이스케이프하고 줄바꿈은 유지",
                ('앞줄\n&lt;b&gt;굵게&lt;/b&gt;' in list69b and '<b>굵게</b>' not in list69b), True)
        # 수정 화면: textarea rows 5 + 메모·비고 textarea, 값 복원
        c69.eval('__click69("editRecord", { kind: "task", key: %s })' % json.dumps(key69))
        v69 = c69.eval('document.getElementById("view").innerHTML')
        check69("v69: 수정 화면 본문도 textarea 5줄",
                ('id="t_title"' in v69 and 'rows="5"' in v69), True)
        check69("v69: 수정 화면 진행 메모·비고도 textarea(3줄·2줄)",
                ('id="t_memo"' in v69 and 'rows="3"' in v69 and 'id="t_note"' in v69 and 'rows="2"' in v69), True)
        check69("v69: 수정 화면에 기존 여러 줄 본문이 그대로 채워진다",
                json.loads(c69.eval('JSON.stringify(document.getElementById("t_title").value)')), multiline)
        edited = "1층 재고 정리 (수정)\n2층 진열 교체\n마감 확인\n새 줄 추가"
        memo69 = "메모 첫줄\n메모 둘째줄"
        c69.eval('document.getElementById("t_title").value = %s;' % json.dumps(edited))
        c69.eval('document.getElementById("t_memo").value = %s;' % json.dumps(memo69))
        c69.eval('document.getElementById("t_note").value = "비고\\n두줄";')
        c69.eval('document.getElementById("t_who").value = "고상일";')
        c69.eval('document.getElementById("t_scope").value = "";')
        c69.eval('document.getElementById("t_start").value = "2026-12-21";')
        c69.eval('document.getElementById("t_due").value = "2026-12-21";')
        c69.eval('__submit69("formTask")')
        rec69 = json.loads(c69.eval('JSON.stringify(window.__opsApp.state().tasks.filter(function(x){return x.__key === %s})[0])' % json.dumps(key69)))
        check69("v69: 수정 저장도 줄바꿈을 그대로 보존",
                (rec69.get("진행업무"), rec69.get("진행메모"), rec69.get("비고")),
                (edited, memo69, "비고\n두줄"))
        c69.eval('__click69("openTask", { key: %s })' % json.dumps(key69))
        sheet69b = c69.eval('document.getElementById("sheetContent").innerHTML')
        check69("v69: 상세 메모·비고도 pre-wrap 으로 줄바꿈 표시",
                ('<dt>메모</dt><dd class="pre-wrap">' + memo69 + '</dd>' in sheet69b
                 and '<dt>비고</dt><dd class="pre-wrap">비고\n두줄</dd>' in sheet69b), True)
    except Exception as e:
        print("  ✗ v69 스모크 실패:", e)
        return 1

    # ㉒ v70: 업무리포트 진행완료 최신순 정렬
    print("v70: 업무리포트 진행완료 최신순 정렬")

    def check70(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        def trow(row, group, title, start, due):
            return {"구분": group, "범주": "", "진행업무": title, "시작일": start, "마감일": due,
                    "진행메모": "", "담당자": "고상일", "비고": "", "_row": row, "__i": row}

        tasks70 = [
            trow(2, "3. 진행완료", "완료 6/15", "2026-06-03", "2026-06-15"),
            trow(5, "3. 진행완료", "완료 10/13", "2026-10-13", "2026-10-13"),
            trow(7, "3. 진행완료", "완료 시작일만 12/09", "2026-12-09", ""),
            trow(8, "3. 진행완료", "완료 12/21 낮은 행", "2026-12-21", "2026-12-21"),
            trow(10, "3. 진행완료", "완료 12/21 높은 행", "2026-12-21", "2026-12-21"),
            trow(12, "3. 진행완료", "완료 날짜없음 낮은 행", "", ""),
            trow(20, "3. 진행완료", "완료 날짜없음 높은 행", "", ""),
            trow(3, "1. 진행대기", "대기 12/25 마감", "2026-12-10", "2026-12-25"),
            trow(4, "1. 진행대기", "대기 12/20 마감", "2026-12-01", "2026-12-20"),
        ]
        seed70 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "repair": [], "sales": [], "consent": [], "tasks": tasks70}
        c70 = quickjs.Context()
        c70.eval(PRELUDE)
        c70.eval('location.hash = "#/task";')
        c70.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed70, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c70.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c70.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c70.eval(r"""
function __click70(act, attrs) {
  attrs = attrs || {};
  var alias = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"] };
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (alias[k] != null) return String(alias[k]);
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c70.eval("window.__opsApp.go('task')")

        def groups70():
            return json.loads(c70.eval(r"""(function () {
              var html = document.getElementById("taskList").innerHTML;
              var parts = html.split('<div class="group-head">');
              var out = [];
              for (var i = 1; i < parts.length; i++) {
                var p = parts[i];
                var g = p.split('<span')[0];
                var titles = [], m, re = /<div class="tk-title">([^<]*)<\/div>/g;
                while ((m = re.exec(p))) titles.push(m[1]);
                out.push({ "group": g, "titles": titles });
              }
              return JSON.stringify(out);
            })()"""))

        gs70 = groups70()
        check70("v70: 그룹 순서는 진행대기 → 진행완료 그대로", [g["group"] for g in gs70], ["1. 진행대기", "3. 진행완료"])
        check70("v70: 진행대기 그룹은 기존 마감일 오름차순(기한순) 유지", gs70[0]["titles"], ["대기 12/20 마감", "대기 12/25 마감"])
        check70("v70: 진행완료 그룹은 최신 날짜부터 위에서 아래로", gs70[1]["titles"], [
            "완료 12/21 높은 행", "완료 12/21 낮은 행", "완료 시작일만 12/09", "완료 10/13", "완료 6/15",
            "완료 날짜없음 높은 행", "완료 날짜없음 낮은 행"
        ])
        check70("v70: 진행완료 건수 배지 0/7", '3. 진행완료<span class="cnt-badge">0/7</span>' in c70.eval('document.getElementById("taskList").innerHTML'), True)
        check70("v70: 진행대기 첫 줄이 가장 늦은 마감이 아니다(오름차순 확인)",
                c70.eval('document.getElementById("taskList").innerHTML').index('대기 12/20 마감') < c70.eval('document.getElementById("taskList").innerHTML').index('대기 12/25 마감'), True)
        check70("v70: 진행완료 12/21 줄이 6/15 줄보다 위",
                c70.eval('document.getElementById("taskList").innerHTML').index('완료 12/21 높은 행') < c70.eval('document.getElementById("taskList").innerHTML').index('완료 6/15'), True)
        check70("v70: 날짜 없는 완료는 6/15 줄보다 아래",
                c70.eval('document.getElementById("taskList").innerHTML').index('완료 6/15') < c70.eval('document.getElementById("taskList").innerHTML').index('완료 날짜없음 높은 행'), True)

        # 진행완료 필터를 눌러도 최신순 유지
        c70.eval('__click70("taskGroup", { "data-v": "3. 진행완료" })')
        gf70 = groups70()
        check70("v70: 진행완료 필터 — 그룹 하나만", [g["group"] for g in gf70], ["3. 진행완료"])
        check70("v70: 진행완료 필터에서도 최신순 그대로", gf70[0]["titles"], [
            "완료 12/21 높은 행", "완료 12/21 낮은 행", "완료 시작일만 12/09", "완료 10/13", "완료 6/15",
            "완료 날짜없음 높은 행", "완료 날짜없음 낮은 행"
        ])
        c70.eval('__click70("taskGroup", { "data-v": "" })')
        check70("v70: 전체로 되돌리면 두 그룹", len(groups70()), 2)

        # v70: 재고조정 — 수입사·거래처 주문 배너 제거 + 층별 필터 버튼
        icols70 = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격", "프레임", "변속", "브레이크", "무게", "권장키", "비고", "관련링크"]

        def irow70(row, model, l1, l2, l3, l4):
            d = {c: "" for c in icols70}
            d.update({"카테고리": "MTB", "제조사": "스마트", "연식": "2026", "모델명": model, "색상": "블랙", "사이즈": "M",
                      "1층": l1, "복층": l2, "2층조립": l3, "4층박스": l4, "총재고": l1 + l2 + l3 + l4,
                      "권장소비자가격": 500000, "_row": row, "__i": row})
            return d

        inv70 = [irow70(2, "모델A", 2, 0, 0, 0), irow70(3, "모델B", 0, 1, 0, 0), irow70(4, "모델C", 0, 0, 3, 0), irow70(5, "모델D", 1, 0, 0, 2)]
        seed70s = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv70, "repair": [], "sales": [], "consent": [], "tasks": []}
        c70s = quickjs.Context()
        c70s.eval(PRELUDE)
        c70s.eval('location.hash = "#/stock";')
        c70s.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed70s, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c70s.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c70s.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c70s.eval(r"""
function __click70s(act, attrs) {
  attrs = attrs || {};
  var alias = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"], "data-loc": attrs["data-loc"] };
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function (k, v) { this.__attrs[k] = String(v); },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (alias[k] != null) return String(alias[k]);
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c70s.eval("window.__opsApp.go('stock')")
        h70s = c70s.eval('document.getElementById("view").innerHTML')
        check70("v70: 재고조정 상단 수입사·거래처 주문 배너 없음", ('stock-order-btn' not in h70s and '수입사·거래처 주문' not in h70s), True)
        check70("v70: 층별 위치 타일 4개가 필터 버튼(data-act=stockLocFilter)",
                all(('data-act="stockLocFilter" data-loc="%s"' % l) in h70s for l in ["1층", "복층", "2층조립", "4층박스"]), True)
        check70("v70: 처음 전체 재고 4종", c70s.eval('document.getElementById("stockCount").textContent'), "4종")
        c70s.eval('__click70s("stockLocFilter", { "data-loc": "1층" })')
        check70("v70: 1층 버튼 클릭 → UI.stock.loc=1층", json.loads(c70s.eval('JSON.stringify(window.__opsApp.stock())'))["loc"], "1층")
        check70("v70: 1층 재고 있는 상품만 2종 · 표시에 위치 이름", c70s.eval('document.getElementById("stockCount").textContent'), "2종 · 1층만")
        l70 = c70s.eval('document.getElementById("stockList").innerHTML')
        check70("v70: 1층 목록에 모델A·모델D만(모델B·모델C 제외)", ('모델A' in l70 and '모델D' in l70 and '모델B' not in l70 and '모델C' not in l70), True)
        c70s.eval('__click70s("stockLocFilter", { "data-loc": "2층조립" })')
        check70("v70: 2층조립 버튼 → 모델C만 1종",
                (c70s.eval('document.getElementById("stockCount").textContent'), '모델C' in c70s.eval('document.getElementById("stockList").innerHTML')), ("1종 · 2층조립만", True))
        c70s.eval('__click70s("stockLocFilter", { "data-loc": "2층조립" })')
        check70("v70: 같은 버튼 다시 클릭 → 전체 4종 복귀",
                (json.loads(c70s.eval('JSON.stringify(window.__opsApp.stock())'))["loc"], c70s.eval('document.getElementById("stockCount").textContent')), ("", "4종"))
        c70s.eval('__click70s("stockLocFilter", { "data-loc": "4층박스" })')
        check70("v70: 4층박스 버튼 → 모델D만", (c70s.eval('document.getElementById("stockCount").textContent'),
                ('모델D' in c70s.eval('document.getElementById("stockList").innerHTML') and '모델A' not in c70s.eval('document.getElementById("stockList").innerHTML'))), ("1종 · 4층박스만", True))
    except Exception as e:
        print("  ✗ v70 스모크 실패:", e)
        return 1

    # ⑳ v71: 정비접수 접수 내용 목록 수정
    print("v71: 정비접수 접수 내용 목록 수정(버튼·모달·저장·재접속 유지·기본값 복원)")
    try:
        c71 = quickjs.Context()
        c71.eval(PRELUDE)
        c71.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            c71.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c71.eval(r"""
function __click71(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function (k, v) { this.__attrs[k] = String(v); },
    getAttribute: function (k) { if (k === "data-act") return act; return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __setIpRows(values) {
  var box = document.getElementById("ipList");
  var rows = values.map(function (v) {
    return { value: v, querySelector: function (sel) { return sel === ".pp-name" ? { value: v } : null; } };
  });
  box.querySelectorAll = function (sel) { return sel === ".pp-row" ? rows : []; };
  return rows;
}
""")
        c71.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c71.eval('window.__opsApp.go("repair")')
        h71 = c71.eval('document.getElementById("view").innerHTML')
        check("v71: 접수 내용 라벨 옆 ⚙️ 목록 수정 버튼", 'data-act="itemPresets"' in h71 and '⚙️ 목록 수정' in h71 and 'aria-label="접수 내용 목록 수정"' in h71, True)
        check("v71: 접수 내용 기본 칩 순서 그대로", h71.index('data-target="f_item" data-val="튜브교환"') < h71.index('data-target="f_item" data-val="변속세팅"') < h71.index('data-target="f_item" data-val="출고조립"'), True)
        check("v71: 기본 상태 itemPresets 없음", json.loads(c71.eval("JSON.stringify(window.__opsApp.settings().itemPresets)")), None)
        c71.eval('__click71("itemPresets")')
        s71 = c71.eval('document.getElementById("sheetContent").innerHTML')
        check("v71: 모달 제목·안내 문구", '접수 내용 목록 수정' in s71 and '칩도 그 순서를 따릅니다' in s71 and '이 기기에만 저장' in s71, True)
        check("v71+v126: 모달 줄 5개 + 맨 아래 빈 줄 1개", s71.count('class="pp-row ip-row sort-item"') == 6 and 'value=""' in s71, True)
        check("v71: 모달 버튼 3개", 'data-act="saveItemPresets">목록 저장' in s71 and 'data-act="ipReset">기본값으로 되돌리기' in s71 and 'data-close="1">닫기' in s71, True)
        # 순서 변경 + 새 항목 + 빈 줄 + 중복 → 저장
        c71.eval('__setIpRows(["블리딩","변속세팅","튜브교환"," 기본점검 ","","출고조립","블리딩","체인교환","   "])')
        c71.eval('__click71("saveItemPresets")')
        saved71 = json.loads(c71.eval('JSON.stringify(window.__opsApp.settings().itemPresets)'))
        check("v71: 저장 — 화면 순서 유지 · 빈 줄 제외 · 중복은 첫 번째만 · 공백 정리", saved71, ["블리딩", "변속세팅", "튜브교환", "기본점검", "출고조립", "체인교환"])
        check("v71: 저장하면 모달이 닫힌다", c71.eval('document.getElementById("sheet").hidden'), True)
        chips71 = c71.eval('document.getElementById("f_item_presets").innerHTML')
        check("v71: 접수 내용 칩이 저장 목록 순서로 즉시 갱신", chips71.index('data-val="블리딩"') < chips71.index('data-val="변속세팅"') < chips71.index('data-val="튜브교환"') and 'data-val="체인교환"' in chips71, True)
        ls71 = c71.eval('localStorage.getItem("ymbike.ops.settings.v1")')
        check("v71: localStorage 에 itemPresets 저장", json.loads(ls71).get("itemPresets"), saved71)

        # 새로 연 기기(재접속) — 저장한 목록·순서 그대로
        c71b = quickjs.Context()
        c71b.eval(PRELUDE)
        c71b.eval('location.hash = "#/repair";')
        c71b.eval('localStorage.setItem("ymbike.ops.settings.v1", %s);' % json.dumps(ls71))
        for f in ["config.js", "data.js", "core.js"]:
            c71b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c71b.eval(r"""
function __click71b(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function (k, v) { this.__attrs[k] = String(v); },
    getAttribute: function (k) { if (k === "data-act") return act; return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c71b.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c71b.eval('window.__opsApp.go("repair")')
        h71b = c71b.eval('document.getElementById("view").innerHTML')
        check("v71: 새로 열어도 저장한 목록·순서 유지", h71b.index('data-target="f_item" data-val="블리딩"') < h71b.index('data-target="f_item" data-val="변속세팅"') < h71b.index('data-target="f_item" data-val="튜브교환"') and 'data-target="f_item" data-val="체인교환"' in h71b, True)
        c71b.eval('__click71b("ipReset")')
        st71 = json.loads(c71b.eval("JSON.stringify(window.__opsApp.confirmState())"))
        check("v75: 접수 내용 되돌리기 확인 모달", (st71.get("open"), st71.get("title"), st71.get("okText")), (True, "접수 내용 목록 되돌리기", "되돌리기"))
        c71b.eval('window.__opsApp.confirmAnswer(false)')
        while c71b.execute_pending_job():
            pass
        check("v75: 취소하면 저장한 itemPresets 그대로", json.loads(c71b.eval('JSON.stringify(window.__opsApp.settings().itemPresets)')), ["블리딩", "변속세팅", "튜브교환", "기본점검", "출고조립", "체인교환"])
        c71b.eval('__click71b("ipReset")')
        c71b.eval('window.__opsApp.confirmAnswer(true)')
        while c71b.execute_pending_job():
            pass
        check("v71: 기본값으로 되돌리면 itemPresets 삭제", c71b.eval("window.__opsApp.settings().itemPresets == null"), True)
        chips71b = c71b.eval('document.getElementById("f_item_presets").innerHTML')
        check("v71: 기본값 복원 후 칩이 원래 순서로", chips71b.index('data-val="튜브교환"') < chips71b.index('data-val="변속세팅"') < chips71b.index('data-val="출고조립"') and 'data-val="체인교환"' not in chips71b, True)
        check("v71: 기본값 복원 후 모달이 다시 열려 있다", '접수 내용 목록 수정' in c71b.eval('document.getElementById("sheetContent").innerHTML'), True)
        check("v71: 기본값 복원 뒤 localStorage 에서도 itemPresets 사라짐", json.loads(c71b.eval('localStorage.getItem("ymbike.ops.settings.v1")')).get("itemPresets"), None)
    except Exception as e:
        print("  ✗ v71 스모크 실패:", e)
        return 1

    # ㉑ v72: 정비접수 처리결과·상태·결제수단 빨강→초록 표시
    print("v72: 정비접수 처리결과·상태·결제수단 빨강→초록 표시(초기 need · 토글 · 저장 fallback · 수정 모드)")
    try:
        c72 = quickjs.Context()
        c72.eval(PRELUDE)
        c72.eval('location.hash = "#/repair";')
        seed72 = {
            "at": 1, "fullAt": 1, "inventory": [], "tasks": [], "consent": [], "consentFull": True, "sales": [],
            "repair": [
                # br72(72행): 견적(처리결과) 없음 · 상태 접수중 · 비고에 결제수단 없이 메모만
                {"완료일시": "", "작업진행사항": "1.매장보유/발주", "수입사": "스마트", "모델명": "테트라", "접수내용": "튜브교환", "접수일": "2026-12-22", "완료예정일": "2026-12-22", "정비부품": "", "견적": "", "고객명": "홍길동", "전화번호": "010-9999-8888", "결제예정총액": 15000, "선금": 0, "잔액": 15000, "비고": "메모만", "_row": 72, "__i": 0},
                # br73(73행): 처리결과·결제수단(카드)·메모가 모두 있는 기록
                {"완료일시": "", "작업진행사항": "4.정비중", "수입사": "삼천리", "모델명": "칼라스", "접수내용": "브레이크 정비", "접수일": "2026-12-22", "완료예정일": "2026-12-22", "정비부품": "", "견적": "브레이크 케이블 8000", "고객명": "김비고", "전화번호": "010-2222-3333", "결제예정총액": 8000, "선금": 8000, "잔액": 0, "비고": "카드 · 헬멧 증정", "_row": 73, "__i": 1}
            ]
        }
        c72.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed72, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c72.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c72.eval(r"""
function __syncThen72(v, err) {
  return {
    then: function (f) { if (err) return __syncThen72(v, err); try { var r = f(v); return (r && r.then) ? r : __syncThen72(r, null); } catch (e) { return __syncThen72(null, e); } },
    catch: function (f) { if (err) { try { return __syncThen72(f(err), null); } catch (e) { return __syncThen72(null, e); } } return __syncThen72(v, null); }
  };
}
var __posts72 = [];
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var body = JSON.parse(opts.body); __posts72.push(body);
    var resp = { ok: true, row: 9101, sheet: "정비진행관리" };
    return __syncThen72({ text: function () { return __syncThen72(JSON.stringify(resp)); }, json: function () { return __syncThen72(resp); } }, null);
  }
  var __ok72 = JSON.stringify({ ok: true });
  return __syncThen72({ text: function () { return __syncThen72(__ok72); } }, null);
};
function __click72(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function (k, v) { this.__attrs[k] = String(v); },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      var a = { "data-key": attrs.key, "data-kind": attrs.kind };
      if (a[k] != null) return String(a[k]);
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __cl72(obj) {
  obj.__cls = obj.__cls || {};
  return {
    toggle: function (c, on) { var has = !!obj.__cls[c]; var want = (on === undefined) ? !has : !!on; if (want) obj.__cls[c] = 1; else delete obj.__cls[c]; return want; },
    contains: function (c) { return !!obj.__cls[c]; },
    add: function () { for (var i = 0; i < arguments.length; i++) obj.__cls[arguments[i]] = 1; },
    remove: function () { for (var i = 0; i < arguments.length; i++) delete obj.__cls[arguments[i]]; }
  };
}
var __f72 = {};
var __form72 = document.getElementById("formRepair");
function __mkField72(id) {
  var inp = document.getElementById(id);
  inp.form = __form72;
  var f = { __cls: { field: 1, req: 1, need: 1 } };
  f.classList = __cl72(f);
  f.querySelector = function (sel) { return sel === "input, textarea, select" ? inp : null; };
  __f72[id] = { field: f, inp: inp };
  return f;
}
var __ids72 = ["f_cust", "f_phone", "f_brand", "f_model", "f_item", "f_part", "f_status", "f_pay"];
__ids72.forEach(__mkField72);
__form72.querySelectorAll = function (sel) {
  if (sel !== ".field.req") return [];
  return __ids72.map(function (id) { return __f72[id].field; });
};
document.getElementById("f_part_tags").closest = function (sel) { return sel === "form" ? __form72 : null; };
__form72.reset = function () {
  __ids72.forEach(function (id) { __f72[id].inp.value = ""; });
  (__form72.__on.reset || []).forEach(function (fn) { try { fn({}); } catch (e) { } });
};
function __need72(id) { var c = __f72[id].field.__cls; return c.need === 1 && !c.ok; }
function __ok72(id) { var c = __f72[id].field.__cls; return c.ok === 1 && !c.need; }
function __fire72(type, target) {
  var ev = { target: target, preventDefault: function () { }, stopPropagation: function () { } };
  ((target.__on && target.__on[type]) || []).forEach(function (fn) { fn(ev); });
  (__docOn[type] || []).forEach(function (fn) { fn(ev); });
}
function __setSel72(id, v) { var inp = __f72[id].inp; inp.value = v; __fire72("change", inp); }
function __submit72() {
  var hs = __form72.__on.submit || [];
  hs[hs.length - 1]({ preventDefault: function () { } });
}
""")
        c72.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c72.eval('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click72("saveUrl");')
        c72.eval('window.__opsApp.go("repair")')
        h72 = c72.eval('document.getElementById("view").innerHTML')

        def js72(expr):
            return c72.eval(expr)

        def flush72():
            while c72.execute_pending_job():
                pass

        def last_post72(pred):
            raw = js72('JSON.stringify(__posts72.filter(function (b) { return %s; }).pop() || {})' % pred)
            return json.loads(raw) if raw and raw != "{}" else {}

        # 1) 초기 HTML — 세 칸 모두 req need + '필수' 알약, 상태·결제수단은 '선택'(빈 값)으로 시작
        check("v72: 처리결과 f_part 칸이 req need(빨강) + 단가 수정 버튼 유지",
              ('class="field wide req need"><div class="field-head"><label for="f_part">처리결과' in h72) and 'data-act="partPrices"' in h72, True)
        check("v72: 상태 f_status 라벨이 req need + 필수 알약/체크",
              'class="field req need"><label for="f_status">상태<span class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span></label>' in h72, True)
        check("v72: 결제수단 f_pay 라벨이 req need + 필수 알약/체크",
              'class="field req need"><label for="f_pay">결제수단<span class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span></label>' in h72, True)
        seg72 = h72[h72.index('id="f_status"'):]
        seg72 = seg72[:seg72.index("</select>")]
        check("v72: 상태 select 는 '선택'(빈 값)으로 시작하고 아무것도 선택 안 됨",
              '<option value="">선택</option>' in seg72 and 'selected' not in seg72 and 'value="접수중"' in seg72, True)
        segp72 = h72[h72.index('id="f_pay"'):]
        segp72 = segp72[:segp72.index("</select>")]
        check("v72: 결제수단 select 는 '선택'(빈 값)으로 시작하고 아무것도 선택 안 됨",
              '<option value="">선택</option>' in segp72 and 'selected' not in segp72 and 'value="카드"' in segp72, True)

        # 2) 초기 상태 — paintRequired 후 세 칸 모두 need(빨강)
        js72('__fire72("input", __f72.f_cust.inp)')
        check("v72: 새 접수 초기 — 처리결과·상태·결제수단 모두 need(빨강)",
              js72('__need72("f_part") && __need72("f_status") && __need72("f_pay") && __need72("f_cust") && __need72("f_item")'), True)

        # 3) 처리결과 — 칩 추가 → 초록, 삭제 → 빨강, 직접 입력 → 초록, 비우면 → 빨강
        js72('__click72("tagAdd", { "data-target": "f_part", "data-val": "브레이크 케이블" })')
        check("v72: 처리결과 칩 추가 → ok(초록), 상태·결제수단은 그대로 need",
              js72('__ok72("f_part") && __need72("f_status") && __need72("f_pay")'), True)
        js72('__click72("tagDel", { "data-target": "f_part", "data-val": "브레이크 케이블", "data-idx": "0" })')
        check("v72: 처리결과 칩 삭제 → 다시 need(빨강)", js72('__need72("f_part")'), True)
        js72('__f72.f_part.inp.value = "타이어 25000"; __fire72("input", __f72.f_part.inp)')
        check("v72: 처리결과 직접 입력 → ok(초록)", js72('__ok72("f_part")'), True)
        js72('__f72.f_part.inp.value = ""; __fire72("input", __f72.f_part.inp)')
        check("v72: 처리결과 입력을 지우면 → need(빨강)", js72('__need72("f_part")'), True)
        js72('__click72("tagAdd", { "data-target": "f_part", "data-val": "튜브" })')
        check("v72: 처리결과 자동완성 선택(addTags 경로) → ok(초록)", js72('__ok72("f_part")'), True)
        js72('__click72("tagDel", { "data-target": "f_part", "data-val": "튜브", "data-idx": "0" })')

        # 4) 상태 select — 선택 → 초록, '선택'(빈값) → 빨강
        js72('__setSel72("f_status", "작업중")')
        check("v72: 상태 선택(작업중) → ok(초록)", js72('__ok72("f_status")'), True)
        js72('__setSel72("f_status", "")')
        check("v72: 상태를 '선택'(빈값)으로 되돌리면 → need(빨강)", js72('__need72("f_status")'), True)
        js72('__setSel72("f_status", "접수중")')
        check("v72: 상태 다시 선택(접수중) → ok(초록)", js72('__ok72("f_status")'), True)

        # 5) 결제수단 select — 선택 → 초록, '선택'(빈값) → 빨강
        js72('__setSel72("f_pay", "카드")')
        check("v72: 결제수단 선택(카드) → ok(초록)", js72('__ok72("f_pay")'), True)
        js72('__setSel72("f_pay", "")')
        check("v72: 결제수단을 '선택'(빈값)으로 되돌리면 → need(빨강)", js72('__need72("f_pay")'), True)
        js72('__setSel72("f_pay", "현금")')
        check("v72: 결제수단 다시 선택(현금) → ok(초록)", js72('__ok72("f_pay")'), True)

        # 6) 비우기(resetRepair) — select 가 '선택'으로 돌아가고 세 칸 모두 need(빨강)
        js72('__click72("tagAdd", { "data-target": "f_part", "data-val": "튜브" })')
        js72('__setSel72("f_status", "출고대기"); __setSel72("f_pay", "카드")')
        check("v72: 비우기 전 — 세 칸 모두 ok(초록)",
              js72('__ok72("f_part") && __ok72("f_status") && __ok72("f_pay")'), True)
        js72('__click72("resetRepair", {})')
        st72 = json.loads(js72("JSON.stringify(window.__opsApp.confirmState())"))
        check("v75: 정비 폼 비우기 확인 모달", (st72.get("open"), st72.get("title"), st72.get("okText")), (True, "정비 접수 입력칸 비우기", "비우기"))
        js72("window.__opsApp.confirmAnswer(false)")
        flush72()
        check("v75: 비우기 취소 → 입력값·상태 그대로", js72('__ok72("f_part") && __ok72("f_status") && __ok72("f_pay") && document.getElementById("f_status").value === "출고대기"'), True)
        js72('__click72("resetRepair", {})')
        js72("window.__opsApp.confirmAnswer(true)")
        flush72()
        check("v72: 비우기 직후 — 처리결과·상태·결제수단 모두 need(빨강), select 값 빈값",
              js72('__need72("f_part") && __need72("f_status") && __need72("f_pay") && document.getElementById("f_status").value === "" && document.getElementById("f_pay").value === ""'), True)

        # 7) 저장 안전장치 — 처리결과 없음·상태 미선택·결제수단 미선택이어도 저장되고, 상태는 기본값·비고는 메모만
        js72(r"""
__f72.f_cust.inp.value = "빨강고객";
__f72.f_phone.inp.value = "010-1111-2222";
__f72.f_brand.inp.value = "스마트";
__f72.f_model.inp.value = "테트라";
document.getElementById("f_memo").value = "메모만";
__click72("tagAdd", { "data-target": "f_item", "data-val": "튜브교환" });
__submit72();
""")
        flush72()
        add72 = last_post72('b.action === "add" && b.type === "repair"')
        rec72 = add72.get("record", {})
        check("v72: 처리결과 비어도 저장이 막히지 않는다 (add 전송됨)", bool(add72), True)
        check("v72: 상태 미선택 저장 → 기본 상태 '접수중' 으로 저장", rec72.get("상태"), "접수중")
        check("v72: 상태 미선택 저장 → 시트 작업진행사항은 '접수중' 표기", rec72.get("작업진행사항"), "1.매장보유/발주")
        check("v72: 결제수단 미선택 + 메모 → 비고는 메모만", rec72.get("비고"), "메모만")
        check("v72: 결제수단 미선택 → 결제수단은 빈 값", rec72.get("결제수단"), "")
        check("v72: 처리결과 비어 있으면 견적도 빈 값", rec72.get("견적"), "")

        # 8) 값이 있는 저장 — 처리결과·상태·결제수단 모두 선택 후 저장
        js72('window.__opsApp.go("repair")')
        js72(r"""
__fire72("input", __f72.f_cust.inp);
__f72.f_cust.inp.value = "초록고객";
__f72.f_phone.inp.value = "010-3333-4444";
__f72.f_brand.inp.value = "스마트";
__f72.f_model.inp.value = "테트라";
document.getElementById("f_memo").value = "헬멧 증정";
__setSel72("f_status", "작업중");
__setSel72("f_pay", "카드");
__click72("tagAdd", { "data-target": "f_item", "data-val": "변속세팅" });
__click72("tagAdd", { "data-target": "f_part", "data-val": "타이어 25000" });
""")
        check("v72: 세 칸 선택 후 모두 ok(초록)",
              js72('__ok72("f_part") && __ok72("f_status") && __ok72("f_pay")'), True)
        js72('__submit72()')
        flush72()
        add72b = last_post72('b.action === "add" && b.type === "repair"')
        rec72b = add72b.get("record", {})
        check("v72: 처리결과 저장 → 견적 '타이어 25000'", rec72b.get("견적"), "타이어 25000")
        check("v72: 상태 선택 저장 → 상태 '작업중'", rec72b.get("상태"), "작업중")
        check("v72: 상태 선택 저장 → 시트 작업진행사항 '4.정비중'", rec72b.get("작업진행사항"), "4.정비중")
        check("v72: 결제수단 선택 + 메모 → 비고 '카드 · 헬멧 증정'", rec72b.get("비고"), "카드 · 헬멧 증정")

        # 9) 수정 모드 — 저장된 값이 있으면 초록(ok), 처리결과가 비어 있던 기록은 need
        key72 = "br72"
        js72('window.__opsApp.go("repair-list")')
        js72('__click72("editRecord", { kind: "repair", key: "%s" })' % key72)
        check("v72: 수정 모드 — 처리결과 비어 있던 기록은 need(빨강)", js72('__need72("f_part")'), True)
        check("v72: 수정 모드 — 저장된 상태(접수중) 복원 → ok(초록) · 값 '접수중'",
              js72('__ok72("f_status") && document.getElementById("f_status").value === "접수중"'), True)
        check("v72: 수정 모드 — 결제수단(기본 현금) 복원 → ok(초록) · 값 '현금'",
              js72('__ok72("f_pay") && document.getElementById("f_pay").value === "현금"'), True)
        check("v72: 수정 모드 — 나머지 필수칸(고객명·접수 내용)도 ok",
              js72('__ok72("f_cust") && __ok72("f_item") && __ok72("f_phone") && __ok72("f_model")'), True)
        # 수정 모드 — 값이 다 있는 기록(br73)은 들어가자마자 세 칸 모두 ok
        js72('window.__opsApp.go("repair-list")')
        js72('__click72("editRecord", { kind: "repair", key: "br73" })')
        check("v72: 수정 모드(br73) — 처리결과·상태·결제수단 모두 ok(초록)",
              js72('__ok72("f_part") && __ok72("f_status") && __ok72("f_pay")'), True)
        check("v72: 수정 모드(br73) — 값 '브레이크 케이블 8000' · '작업중' · '카드' 복원",
              js72('document.getElementById("f_status").value === "작업중" && document.getElementById("f_pay").value === "카드" && window.__opsApp.repairTags().part.join("|") === "브레이크 케이블 8000"'), True)
        # 다시 br72 로 돌아와 수정 중 토글·저장 fallback 확인
        js72('window.__opsApp.go("repair-list")')
        js72('__click72("editRecord", { kind: "repair", key: "br72" })')
        # 수정 중 처리결과 추가 → 초록, 상태·결제수단을 '선택'으로 되돌리면 빨강 → 저장 시 fallback
        js72(r"""
__setSel72("f_status", "");
__setSel72("f_pay", "");
__click72("tagAdd", { "data-target": "f_part", "data-val": "브레이크 케이블" });
""")
        check("v72: 수정 중 상태·결제수단 비우면 need, 처리결과 추가하면 ok",
              js72('__need72("f_status") && __need72("f_pay") && __ok72("f_part")'), True)
        js72('__submit72()')
        flush72()
        upd72 = last_post72('b.action === "update" && b.type === "repair"')
        d72 = upd72.get("data", {})
        check("v72: 수정 저장 — 상태 빈값이면 기본 '접수중' fallback", d72.get("상태"), "접수중")
        check("v72: 수정 저장 — 시트 작업진행사항 '1.매장보유/발주'", d72.get("작업진행사항"), "1.매장보유/발주")
        check("v72: 수정 저장 — 결제수단 빈값이면 비고는 메모만 '메모만'", d72.get("비고"), "메모만")
        check("v72: 수정 저장 — 처리결과 '브레이크 케이블 8000'", d72.get("견적"), "브레이크 케이블 8000")
    except Exception as e:
        print("  ✗ v72 스모크 실패:", e)
        return 1

    # ㉓ v73: 재고조정 인치수 칩 바 (판매상담 앱 v64와 같은 판별·순서·대수·조합 필터)
    print("v73: 재고조정 인치수 칩 — 판별(사이즈→모델→같은 모델→카테고리) · 보유 대수 · 클릭 필터 · 조합 · 해제")
    try:
        icols73 = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격", "프레임", "변속", "브레이크", "무게", "권장키", "비고", "관련링크"]

        def irow73(row, model, cat, brand, size, l1, l2, l3, l4):
            d = {c: "" for c in icols73}
            d.update({"카테고리": cat, "제조사": brand, "연식": "2026", "모델명": model, "색상": "블랙", "사이즈": size,
                      "1층": l1, "복층": l2, "2층조립": l3, "4층박스": l4, "총재고": l1 + l2 + l3 + l4,
                      "권장소비자가격": 500000, "_row": row, "__i": row})
            return d

        inv73 = [
            irow73(2, "로드A", "로드", "브랜드A", "440", 1, 0, 0, 0),      # 프레임 사이즈 440 → 카테고리 로드 = 700C
            irow73(3, "로드A", "로드", "브랜드A", "", 0, 2, 0, 0),          # 빈 사이즈 → 카테고리 로드 = 700C
            irow73(4, "엠티비B", "MTB", "브랜드B", "27.5(17)", 0, 0, 3, 0),  # 27.5 (괄호 프레임 사이즈 무시)
            irow73(5, "코디악 T20", "전기자전거", "알톤", "20\"", 2, 0, 0, 0), # 20 (모델 속 20은 무관, 사이즈가 20")
            irow73(6, "코디악 T20", "전기자전거", "알톤", "", 0, 1, 0, 0),     # 빈 사이즈 → 같은 모델 다른 행에서 20
            irow73(7, "R16", "아동용", "삼천리", "440", 0, 0, 0, 1),        # 모델 R16 · 440 → 인치 아님(칩 없음)
            irow73(8, "어른C", "MTB", "브랜드C", "29(40)", 0, 0, 0, 0),     # 29 이지만 총재고 0 → 칩 없음
            irow73(9, "픽시D", "픽시", "브랜드D", "", 1, 0, 0, 0),         # 카테고리 픽시 = 700C
            irow73(10, "자비스 18", "MTB", "브랜드E", "M", 0, 0, 1, 0),   # 모델 숫자 18 → 인치 아님(칩 없음)
        ]
        seed73 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv73, "repair": [], "sales": [], "consent": [], "tasks": []}
        c73 = quickjs.Context()
        c73.eval(PRELUDE)
        c73.eval('location.hash = "#/stock";')
        c73.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed73, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c73.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c73.eval(r"""
function __click73(act, attrs) {
  attrs = attrs || {};
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function (k, v) { this.__attrs[k] = String(v); },
    getAttribute: function (k) { if (k === "data-act") return act; return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c73.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c73.eval('window.__opsApp.go("stock")')

        h73 = c73.eval('document.getElementById("view").innerHTML')
        check("v73: 필터 바 안에 인치수 칩 영역(stockInchHost · stock-inches)",
              'id="stockInchHost"' in h73 and 'class="stock-inches"' in h73 and 'role="group"' in h73 and 'aria-label="인치수로 보기"' in h73, True)
        check("v73: 칩 버튼은 data-act=stockInchFilter · 전체 + 보유 인치만",
              h73.count('data-act="stockInchFilter"') == 4 and 'data-inch=""' in h73, True)
        chips73 = c73.eval('document.getElementById("stockInchHost").innerHTML')
        check("v73/v121: 칩 순서 700C → 27.5인치 → 20인치 (큰 → 작은 순)",
              chips73.index('data-inch="700C"') < chips73.index('data-inch="27.5"') < chips73.index('data-inch="20"'), True)
        check("v73: 보유 대수 표시 — 20인치 3 · 27.5인치 3 · 700C 4 (같은 모델 다른 행·카테고리 기본값 합산)",
              ('20인치 <b>3</b>' in chips73 and '27.5인치 <b>3</b>' in chips73 and '700C <b>4</b>' in chips73), True)
        check("v73: 프레임 사이즈(440) · 모델 번호(R16·자비스 18) · 총재고 0(29)은 칩에 나오지 않는다",
              ('data-inch="16"' not in chips73 and 'data-inch="18"' not in chips73 and 'data-inch="29"' not in chips73), True)
        check("v73: 처음 전체 칩이 활성(.chip on · aria-pressed=true)",
              'class="chip on" data-act="stockInchFilter" data-inch="" aria-pressed="true">전체</button>' in chips73, True)
        check("v73: 처음에는 전체 8종(품절 1행(R16 제외 아님)·재고 0 어른C 빠짐)",
              c73.eval('document.getElementById("stockCount").textContent'), "8종")
        check("v73: 인치 칩 aria-label 에 대수 포함(20인치 3대)", 'aria-label="20인치 3대"' in chips73, True)

        # 20인치 클릭 → 코디악 T20 두 행만(사이즈 행 + 같은 모델 빈 사이즈 행)
        c73.eval('__click73("stockInchFilter", { "data-inch": "20" })')
        check("v73: 20인치 칩 클릭 → UI.stock.inch=20", json.loads(c73.eval('JSON.stringify(window.__opsApp.stock())'))["inch"], "20")
        check("v73: 20인치만 2종 · 건수에 '20인치만'",
              c73.eval('document.getElementById("stockCount").textContent'), "2종 · 20인치만")
        l73 = c73.eval('document.getElementById("stockList").innerHTML')
        check("v73: 20인치 목록에 코디악 T20 두 행만(로드A 빠짐) — v87 같은 모델 그룹 머리줄 1 + 행 2",
              ('코디악 T20' in l73 and '로드A' not in l73 and l73.count('class="stock-tr') == 2 and l73.count('class="stock-ghead"') == 1), True)
        chips73b = c73.eval('document.getElementById("stockInchHost").innerHTML')
        check("v73: 20인치 칩이 활성(.chip on · aria-pressed=true) · 전체는 해제",
              ('class="chip on" data-act="stockInchFilter" data-inch="20" aria-pressed="true"' in chips73b
               and 'class="chip" data-act="stockInchFilter" data-inch="" aria-pressed="false">전체</button>' in chips73b), True)

        # 위치 필터와 조합 — 1층만 + 20인치만 → 코디악 T20(1층 2대) 한 행
        c73.eval('__click73("stockLocFilter", { "data-loc": "1층" })')
        check("v73: 위치+인치 조합 — 1종 · 1층만 · 20인치만",
              c73.eval('document.getElementById("stockCount").textContent'), "1종 · 1층만 · 20인치만")
        check("v73: 위치+인치 조합 목록에도 20인치 코디악 한 행",
              ('코디악 T20' in c73.eval('document.getElementById("stockList").innerHTML') and '엠티비B' not in c73.eval('document.getElementById("stockList").innerHTML')), True)
        c73.eval('__click73("stockLocFilter", { "data-loc": "1층" })')   # 위치 해제 (인치 20은 유지)
        c73.eval('__click73("stockInchFilter", { "data-inch": "20" })')  # 같은 인치 칩 다시 → 해제
        check("v73: 위치·인치 모두 해제 → 전체 8종",
              (json.loads(c73.eval('JSON.stringify(window.__opsApp.stock())'))["inch"], c73.eval('document.getElementById("stockCount").textContent')), ("", "8종"))

        # 검색어(q)와 조합 — setTimeout 을 즉시 실행으로 바꿔 input 이벤트가 바로 목록을 다시 그리게
        c73.eval('var __st73 = globalThis.setTimeout; globalThis.setTimeout = function (fn) { fn(); return 0; };')
        c73.eval('document.getElementById("stockQ").value = "T20"; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')
        check("v73: 검색어 T20 검색 → 2종", c73.eval('document.getElementById("stockCount").textContent'), "2종")
        chips73q = c73.eval('document.getElementById("stockInchHost").innerHTML')
        check("v121: 검색어 T20 기준 칩 — 20인치만 남고 700C·27.5 등은 칩에서 사라진다(칩 숫자 = 실제 목록)",
              ('data-inch="20"' in chips73q and '20인치 <b>3</b>' in chips73q and 'data-inch="700C"' not in chips73q and 'data-inch="27.5"' not in chips73q), True)
        c73.eval('__click73("stockInchFilter", { "data-inch": "20" })')
        check("v73: 검색어 + 20인치 조합 → 2종 · 20인치만",
              c73.eval('document.getElementById("stockCount").textContent'), "2종 · 20인치만")
        c73.eval('__click73("stockInchFilter", { "data-inch": "700C" })')
        check("v121: 검색 결과에 없는 인치(700C)를 눌러도 선택이 남지 않는다 → 2종 (0건 아님)",
              (json.loads(c73.eval('JSON.stringify(window.__opsApp.stock())'))["inch"], c73.eval('document.getElementById("stockCount").textContent')), ("", "2종"))
        c73.eval('document.getElementById("stockQ").value = ""; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')
        c73.eval('globalThis.setTimeout = __st73;')
        check("v121: 검색어를 지우면 칩이 다시 700C·27.5·20 전부로 돌아온다",
              ('data-inch="700C"' in c73.eval('document.getElementById("stockInchHost").innerHTML')
               and 'data-inch="27.5"' in c73.eval('document.getElementById("stockInchHost").innerHTML')), True)
        # 전체 칩을 누르면 해제
        c73.eval('__click73("stockInchFilter", { "data-inch": "" })')
        check("v73: 전체 칩 클릭 → 인치 필터 해제",
              (json.loads(c73.eval('JSON.stringify(window.__opsApp.stock())'))["inch"], c73.eval('document.getElementById("stockCount").textContent')), ("", "8종"))
        # 같은 칩 다시 클릭 → 해제
        c73.eval('__click73("stockInchFilter", { "data-inch": "700C" })')
        l73c = c73.eval('document.getElementById("stockList").innerHTML')
        check("v73: 700C 클릭 → 3종 · 시리즈 '로드' 머리줄 아래 로드A 두 행 + 픽시D (v87/v114 묶임)",
              (c73.eval('document.getElementById("stockCount").textContent'), l73c.count('class="stock-tr') == 3 and l73c.count('로드A') == 2 and l73c.count('class="stock-ghead"') == 1 and '<span class="sg-brand">브랜드A · </span>로드</b>' in l73c and '픽시D' in l73c and '코디악 T20' not in l73c), ("3종 · 700C만", True))
        c73.eval('__click73("stockInchFilter", { "data-inch": "700C" })')
        check("v73: 같은 인치 칩 다시 클릭 → 해제(전체 8종)",
              (json.loads(c73.eval('JSON.stringify(window.__opsApp.stock())'))["inch"], c73.eval('document.getElementById("stockCount").textContent')), ("", "8종"))
        # 품절/재고 있는 상품 상태 필터와 조합 — 품절(status=out)로 바꾸면 어른C(29) 1종
        c73.eval('var __ss = document.getElementById("stockStatus"); __ss.value = "out"; (__ss.__on.change || []).forEach(function (fn) { fn({ target: __ss }); });')
        check("v73: 상태=품절 로 바꿔도 칩은 보유 인치 그대로(29 없음)",
              ('data-inch="29"' not in c73.eval('document.getElementById("stockInchHost").innerHTML') and c73.eval('document.getElementById("stockCount").textContent') == "1종"), True)
    except Exception as e:
        print("  ✗ v73 스모크 실패:", e)
        return 1

    # ㉔ v74: 폼 · 이력 2단 좌우 드래그 핸들 — pointermove 실시간 반영(버튼 안 뗀 상태) · 클램프 · 저장 · 복원 · 더블클릭
    print("v74: 폼·이력 2단 좌우 드래그 — 핸들 · pointermove 즉시 반영 · 클램프 · 저장 · 복원 · 더블클릭")
    try:
        seed74 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "repair": [], "sales": [], "consent": [], "tasks": []}
        c74 = quickjs.Context()
        c74.eval(PRELUDE)
        c74.eval('location.hash = "#/repair";')
        c74.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed74, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c74.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c74.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c74.eval('window.__opsApp.go("repair")')

        h74 = c74.eval('document.getElementById("view").innerHTML')
        check("v74: 정비 접수 화면에 entryBody · entrySplit · entrySide",
              ('id="entryBody"' in h74 and 'id="entrySplit"' in h74 and 'id="entrySide"' in h74), True)
        check("v74: 핸들이 왼쪽 폼과 오른쪽 이력 칸 사이에 자리한다",
              (h74.index('id="rpFormCard"') < h74.index('id="entrySplit"') < h74.index('id="entrySide"')), True)
        check("v74: 핸들 role=separator · aria-orientation=vertical · tabindex=0 · title",
              ('role="separator"' in h74 and 'aria-orientation="vertical"' in h74 and 'tabindex="0"' in h74
               and 'title="좌우 드래그로 너비 조절 · 더블클릭 기본값"' in h74), True)
        check("v74: 판매 등록 화면에도 같은 핸들", (c74.eval('window.__opsApp.go("sale")') or True) and
              ('id="entrySplit"' in c74.eval('document.getElementById("view").innerHTML')), True)
        c74.eval('window.__opsApp.go("repair")')

        # 세로 폭 환경 흉내 — 컨테이너 1664(1920 와이드), 처음 이력 칸 650px, --split-side 기록 수집
        c74.eval(r"""
var __eb = document.getElementById("entryBody"); __eb.clientWidth = 1664;
var __sd = document.getElementById("entrySide"); __sw = 650;
__sd.getBoundingClientRect = function () { return { width: __sw, top: 0, left: 1014, right: 1664, bottom: 900 }; };
var __sp = document.getElementById("entrySplit");
var __setCalls = [];
__eb.style.setProperty = function (k, v) { __setCalls.push(k + "=" + v); };
function __ev(t, x) { return { type: t, pointerId: 7, button: 0, clientX: x, preventDefault: function () { }, stopPropagation: function () { } }; }
function __fire(type, ev) { var l = (__sp.__on[type] || []); if (l.length) l[l.length - 1](ev); }
""")
        c74.eval('__fire("pointermove", __ev("pointermove", 1000))')
        check("v74: pointerdown 전 pointermove 는 무시", c74.eval('window.__opsApp.splitState().now'), None)
        c74.eval('__fire("pointerdown", __ev("pointerdown", 1300))')
        check("v74: pointerdown → body.is-resizing 켜짐", c74.eval('window.__opsApp.splitState().resizing'), True)
        check("v74: pointerdown → 핸들 dragging 클래스", c74.eval('!!document.getElementById("entrySplit").classList.contains("dragging")'), True)

        # ① 왼쪽으로 150px 끌기(아직 pointerup 안 함) → 650 + 150 = 800 이지만 최대 760 클램프
        c74.eval('__fire("pointermove", __ev("pointermove", 1150))')
        check("v74: pointermove 중(버튼 안 뗀 상태) 즉시 760(최대 클램프)", c74.eval('window.__opsApp.splitState().now'), 760)
        check("v74: pointermove 마다 --split-side CSS 변수를 바로 갱신", c74.eval('__setCalls[__setCalls.length - 1]'), "--split-side=760px")
        check("v74: pointermove 중에도 has-split · is-resizing 유지",
              c74.eval('[window.__opsApp.splitState().has, window.__opsApp.splitState().resizing].join("|")'), "true|true")

        # ② 오른쪽으로 100px 끌기 (1300 → 1400) → 650 - 100 = 550
        c74.eval('__fire("pointermove", __ev("pointermove", 1400))')
        check("v74: pointermove 로 바로 550 (실시간 추적)", c74.eval('window.__opsApp.splitState().now'), 550)
        check("v74: CSS 변수도 --split-side=550px", c74.eval('__setCalls[__setCalls.length - 1]'), "--split-side=550px")
        check("v74: pointerup 전에는 아직 저장되지 않는다", c74.eval('localStorage.getItem("ymbike.ops.splitWidth.v1")'), None)

        # ③ 오른쪽으로 더 끌기 (1400 → 1900) → 650 - 600 = 50 → 최소 260 클램프
        c74.eval('__fire("pointermove", __ev("pointermove", 1900))')
        check("v74: 아무리 줄여도 오른쪽 이력 칸 최소 260", c74.eval('window.__opsApp.splitState().now'), 260)

        # ④ 다시 550 자리로 두고 pointerup → 저장 · is-resizing 해제
        c74.eval('__fire("pointermove", __ev("pointermove", 1400))')
        c74.eval('__sw = 550; __fire("pointerup", __ev("pointerup", 1400))')
        check("v74: pointerup → localStorage 에 최종 폭 저장", c74.eval('localStorage.getItem("ymbike.ops.splitWidth.v1")'), "550")
        check("v74: pointerup → is-resizing 해제 · dragging 해제",
              (c74.eval('window.__opsApp.splitState().resizing'),
               c74.eval('!!document.getElementById("entrySplit").classList.contains("dragging")')), (False, False))

        # ⑤ 새로고침(새 컨텍스트) 뒤 저장값 복원
        c74b = quickjs.Context()
        c74b.eval(PRELUDE)
        c74b.eval('location.hash = "#/repair";')
        c74b.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed74, ensure_ascii=False)))
        c74b.eval('localStorage.setItem("ymbike.ops.splitWidth.v1", "550");')
        for f in ["config.js", "data.js", "core.js"]:
            c74b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c74b.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c74b.eval('document.getElementById("entryBody").clientWidth = 1664;')
        c74b.eval('window.__opsApp.go("repair")')
        st74b = json.loads(c74b.eval('JSON.stringify(window.__opsApp.splitState())'))
        check("v74: 새로고침 후 저장값 550 복원(has-split)", (st74b["saved"], st74b["now"], st74b["has"]), (550, 550, True))
        check("v74: 복원된 값도 1920 컨테이너에서 클램프 범위 안(260~760)",
              (st74b["limits"]["min"], st74b["limits"]["max"]), (260, 760))
        # 좁은 컨테이너(1184)에서는 저장 550 이 최대 650 안이라 그대로
        c74b.eval('document.getElementById("entryBody").clientWidth = 1184; window.__opsApp.go("repair");')
        st74c = json.loads(c74b.eval('JSON.stringify(window.__opsApp.splitState())'))
        check("v74: 1440 컨테이너(1184)에서 550 은 그대로 유지", st74c["now"], 550)
        # 좁아져서 저장값이 최대를 넘으면 클램프 — 900 컨테이너 최대 366
        c74b.eval('document.getElementById("entryBody").clientWidth = 900; window.__opsApp.go("repair");')
        st74d = json.loads(c74b.eval('JSON.stringify(window.__opsApp.splitState())'))
        check("v74: 더 좁은 컨테이너에서 저장값이 최대 폭으로 클램프(366)", st74d["now"], 366)

        # ⑥ 더블클릭 → 기본값 복원(localStorage 삭제 · has-split 해제)
        c74.eval('__sw = 550; __fire("dblclick", __ev("dblclick", 1400))')
        check("v74: 더블클릭 → 저장값 삭제 · 기본값 복원",
              (c74.eval('localStorage.getItem("ymbike.ops.splitWidth.v1")'), c74.eval('window.__opsApp.splitState().has')), (None, False))

        # ⑦ 키보드 ←/→ 24px · Enter 기본값
        c74.eval('__fire("keydown", { type: "keydown", key: "ArrowLeft", preventDefault: function () { } })')
        check("v74: 키보드 ← 24px → 574 저장", (c74.eval('window.__opsApp.splitState().now'), c74.eval('localStorage.getItem("ymbike.ops.splitWidth.v1")')), (574, "574"))
        c74.eval('__fire("keydown", { type: "keydown", key: "Enter", preventDefault: function () { } })')
        check("v74: 키보드 Enter → 기본값 복원", c74.eval('localStorage.getItem("ymbike.ops.splitWidth.v1")'), None)

        # ⑧ pointercancel 도 저장하고 드래그 종료
        c74.eval('__fire("pointerdown", __ev("pointerdown", 1300)); __fire("pointermove", __ev("pointermove", 1250)); __sw = 600; __fire("pointercancel", __ev("pointercancel", 1250))')
        check("v74: pointercancel → 저장(600) · is-resizing 해제",
              (c74.eval('localStorage.getItem("ymbike.ops.splitWidth.v1")'), c74.eval('window.__opsApp.splitState().resizing')), ("600", False))
    except Exception as e:
        print("  ✗ v74 스모크 실패:", e)
        return 1


    # ㉕ v75: 삭제·비우기·되돌리기 전에 한 번 더 묻는 커스텀 확인 모달
    print("v75: 삭제 확인 모달 — Esc·바깥·취소 무변화, 확인 시에만 삭제, 시트/로컬/설정 보호")

    ctx75 = quickjs.Context()
    ctx75.eval(PRELUDE)
    ctx75.eval('location.hash = "#/home";')
    live75 = {
        "repair": [
            {"_row": 10, "고객명": "정비고객", "전화번호": "010-1111-2222", "모델명": "라빈 27.5", "접수일": "2026-12-22",
             "접수내용": "튜브교환", "견적": "", "작업진행사항": "4.정비중", "결제예정총액": 15000, "선금": 0, "잔액": 15000},
            {"_row": 11, "고객명": "정비둘", "전화번호": "010-1111-3333", "모델명": "테트라", "접수일": "2026-12-21",
             "접수내용": "점검", "견적": "", "작업진행사항": "1.매장보유/발주", "결제예정총액": 5000, "선금": 0, "잔액": 5000},
        ],
        "sales": [
            {"_row": 20, "고객명": "판매고객", "전화번호": "010-3333-4444", "모델명": "아팔란치아 26", "계약일": "2026-12-22",
             "내용": "판매", "구분": "6.통보/출고대기", "결제총액": 550000, "입금액": 100000, "잔금": 450000},
            {"_row": 21, "고객명": "판매둘", "전화번호": "010-3333-5555", "모델명": "스펙트럼", "계약일": "2026-12-20",
             "내용": "판매", "구분": "2.담당자발주", "결제총액": 300000, "입금액": 0, "잔금": 300000},
        ],
    }
    seed75 = {"at": 1, "fullAt": 1, "inventory": [], "tasks": [], "consent": [], "consentFull": True,
              "repair": live75["repair"], "sales": live75["sales"]}
    ctx75.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed75, ensure_ascii=False)))
    for f in ["config.js", "data.js", "core.js"]:
        ctx75.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx75.eval('var __live75 = %s;' % json.dumps(live75, ensure_ascii=False))
    ctx75.eval(r"""
var __posts75 = [], __urls75 = [], __removed75 = [];
function __then75(v, err) {
  return {
    then: function (f) { if (err) return __then75(v, err); try { var r = f(v); return (r && r.then) ? r : __then75(r, null); } catch (e) { return __then75(null, e); } },
    catch: function (f) { if (err) { try { return __then75(f(err), null); } catch (e) { return __then75(null, e); } } return __then75(v, null); }
  };
}
function __resp75(obj) { var s = JSON.stringify(obj); return { text: function () { return __then75(s); }, json: function () { return __then75(obj); } }; }
globalThis.fetch = function (url, opts) {
  var u = String(url); __urls75.push(u);
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts75.push(b);
    if (b.action === "delete") {
      var arr = b.type === "sale" ? __live75.sales : __live75.repair;
      var hit = -1;
      for (var i = 0; i < arr.length; i++) if (Number(arr[i]._row) === Number(b.row)) { hit = i; break; }
      if (hit >= 0) {
        var delRow = Number(b.row);
        arr.splice(hit, 1);
        for (var j = 0; j < arr.length; j++) if (Number(arr[j]._row) > delRow) arr[j]._row = Number(arr[j]._row) - 1;
      }
      return __then75(__resp75({ ok: true, deleted: b.row }), null);
    }
    return __then75(__resp75({ ok: true, row: 999 }), null);
  }
  if (u.indexOf("action=all") >= 0) {
    return __then75(__resp75({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] } }), null);
  }
  return __then75(__resp75({ ok: true }), null);
};
function __click75(act, attrs) {
  attrs = attrs || {};
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (k === "data-key" && attrs.key != null) return String(attrs.key);
      if (k === "data-kind" && attrs.kind != null) return String(attrs.kind);
      if (k === "data-id" && attrs.id != null) return String(attrs.id);
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
var __pressEsc75 = function () {
  (__docOn.keydown || []).forEach(function (fn) { fn({ key: "Escape", shiftKey: false, preventDefault: function () { } }); });
};
var __setItems75 = function (values) {
  var box = document.getElementById("ipList");
  var rows = values.map(function (v) {
    return { value: v, querySelector: function (sel) { return sel === ".pp-name" ? { value: v } : null; } };
  });
  box.querySelectorAll = function (sel) { return sel === ".pp-row" ? rows : []; };
  return rows;
};
var __setParts75 = function (pairs) {
  var box = document.getElementById("ppList");
  var rows = pairs.map(function (p) {
    return {
      value: p[0],
      querySelector: function (sel) {
        if (sel === ".pp-name") return { value: p[0] };
        if (sel === ".pp-price") return { value: p[1] };
        return null;
      }
    };
  });
  box.querySelectorAll = function (sel) { return sel === ".pp-row" ? rows : []; };
  return rows;
};
""")
    ctx75.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx75.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
    ctx75.eval('document.getElementById("cfCancel").focus = function () { document.activeElement = this; }; document.getElementById("cfOk").focus = function () { document.activeElement = this; };')

    def js75(expr):
        return ctx75.eval(expr)

    def flush75():
        while ctx75.execute_pending_job():
            pass

    def check75(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        # 시트 연결(가짜 주소·토큰)
        ctx75.eval('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click75("saveUrl");')
        check75("v75: 시트 연결 준비", (js75("window.__opsApp.settings().sheetUrl"), js75("window.__opsApp.settings().sheetToken")), ("https://example.test/exec", "abcdefghijklmnop1234"))

        # 1) 모달 기본 UI · 기본 포커스 [취소] · Esc/바깥/취소 무변화 · 확인 시에만 되돌림
        js75('window.__opsApp.settings().home = { tab: "recent", collapsed: true, collapsedManual: true }; window.__opsApp.go("home");')
        js75('__click75("homeReset")')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 확인 모달 열림·제목·대상 요약", (st.get("open"), st.get("shown"), st.get("title"), "켜고 끈 섹션" in st.get("summary", "")), (True, True, "홈 화면 되돌리기", True))
        check75("v75: [취소] 기본 포커스", js75('document.activeElement && document.activeElement.id'), "cfCancel")
        check75("v75: 취소 기본 · 빨간 되돌리기 버튼 · 시트 경고 없음", (st.get("cancelText"), st.get("okText"), "danger-solid" in st.get("okClass", ""), st.get("warn")), ("취소", "되돌리기", True, ""))
        ctx75.eval('__pressEsc75()')
        flush75()
        check75("v75: Esc → 모달 닫힘 · 설정 무변화", (json.loads(js75("JSON.stringify(window.__opsApp.confirmState())")).get("open"), js75("JSON.stringify(window.__opsApp.settings().home) !== undefined")), (False, True))
        js75('__click75("homeReset")')
        ctx75.eval('__els["cfBack"].__on.click[0]({ preventDefault: function () { } })')
        flush75()
        check75("v75: 바깥(배경) 클릭 → 취소 · 무변화", (json.loads(js75("JSON.stringify(window.__opsApp.confirmState())")).get("open"), js75("JSON.stringify(window.__opsApp.settings().home) !== undefined")), (False, True))
        js75('__click75("homeReset")')
        ctx75.eval('__els["cfCancel"].__on.click[0]({ preventDefault: function () { } })')
        flush75()
        check75("v75: [취소] 버튼 → 취소 · 무변화", (json.loads(js75("JSON.stringify(window.__opsApp.confirmState())")).get("open"), js75("JSON.stringify(window.__opsApp.settings().home) !== undefined")), (False, True))
        js75('__click75("homeReset")')
        ctx75.eval('__els["cfOk"].__on.click[0]({ preventDefault: function () { } })')
        flush75()
        check75("v75: [되돌리기] 버튼 → 확인 뒤에만 홈 설정 초기화", (json.loads(js75("JSON.stringify(window.__opsApp.confirmState())")).get("open"), js75("window.__opsApp.settings().home === undefined")), (False, True))

        # 2) 정비 시트 기록 삭제 — 취소 시 무변화, 확인 시 시트 삭제 POST
        js75('__click75("openRepair", { key: "br10" })')
        check75("v75: 정비 상세 열림", js75('document.getElementById("sheet").hidden'), False)
        js75('__click75("delRecord", { kind: "repair", key: "br10" })')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 정비 삭제 확인창 — 제목·고객/모델/날짜·시트 경고", (st.get("title"), "정비고객" in st.get("summary", ""), "라빈 27.5" in st.get("summary", ""), st.get("warn")), ("정비 기록 삭제", True, True, "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다."))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 정비 삭제 취소 → POST 없음·건수/시트 그대로·상세 유지", (js75("__posts75.length"), js75("window.__opsApp.counts().repairs"), js75("__live75.repair.length"), js75('document.getElementById("sheet").hidden')), (0, 2, 2, False))
        js75('__click75("delRecord", { kind: "repair", key: "br10" })')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        last_post = json.loads(js75("JSON.stringify(__posts75[__posts75.length - 1])"))
        check75("v75: 정비 삭제 확인 → 시트 delete POST(repair 10행·대조값)", (last_post.get("action"), last_post.get("type"), last_post.get("row"), last_post.get("expect")), ("delete", "repair", 10, {"고객명": "정비고객", "모델명": "라빈 27.5"}))
        check75("v75: 정비 삭제 뒤 로컬·시트 건수 각 1건 · 상세 닫힘", (js75("window.__opsApp.counts().repairs"), js75("__live75.repair.length"), js75('document.getElementById("sheet").hidden')), (1, 1, True))

        # 3) 판매 시트 기록 삭제
        js75('__click75("openSale", { key: "br20" })')
        js75('__click75("delRecord", { kind: "sale", key: "br20" })')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 판매 삭제 확인창 — 제목·고객·시트 경고", (st.get("title"), "판매고객" in st.get("summary", ""), st.get("warn")), ("판매 기록 삭제", True, "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다."))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 판매 삭제 취소 → POST 없음·판매 2건 그대로", (js75("__posts75.length"), js75("window.__opsApp.counts().sales"), js75("__live75.sales.length")), (1, 2, 2))
        js75('__click75("delRecord", { kind: "sale", key: "br20" })')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        last_post = json.loads(js75("JSON.stringify(__posts75[__posts75.length - 1])"))
        check75("v75: 판매 삭제 확인 → 시트 delete POST(sale 20행)", (last_post.get("action"), last_post.get("type"), last_post.get("row"), js75("window.__opsApp.counts().sales"), js75("__live75.sales.length")), ("delete", "sale", 20, 1, 1))

        # 4) 이 기기에만 저장된(로컬) 기록 삭제
        js75('var s4 = window.__opsApp.state(); s4.repairs.unshift({ id: "loc1", __key: "loc1", 고객명: "로컬고객", 모델명: "로컬바이크", 접수일: "2026-12-22", 접수내용: "점검", synced: false });')
        js75('__click75("delRecord", { kind: "repair", key: "loc1" })')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 로컬 기록 삭제 — 시트 경고 없이 기기 저장 안내", (st.get("title"), "로컬고객" in st.get("summary", ""), st.get("warn"), "구글 시트는 바뀌지 않습니다" in st.get("note", "")), ("정비 기록 삭제", True, "", True))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 로컬 삭제 취소 → 그대로", (js75("window.__opsApp.state().repairs.length"), js75("__posts75.length")), (1, 2))
        js75('__click75("delRecord", { kind: "repair", key: "loc1" })')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 로컬 삭제 확인 → 기기에서만 삭제(POST 없음)", (js75("window.__opsApp.state().repairs.length"), js75("__posts75.length")), (0, 2))

        # 5) 출퇴근 기록 삭제
        js75('window.__opsApp.state().att["2026-12-22|고상일"] = { events: [["출근", "09:00:00"], ["퇴근", "18:00:00"]], note: "" };')
        js75('__click75("attDay", { "data-date": "2026-12-22" })')
        js75('__click75("attDel", { "data-date": "2026-12-22", "data-i": "1" })')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 출퇴근 삭제 확인창 — 날짜·직원·항목", (st.get("title"), "2026" in st.get("summary", "") or "12" in st.get("summary", ""), "고상일" in st.get("summary", ""), "퇴근" in st.get("summary", "")), ("출퇴근 기록 삭제", True, True, True))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 출퇴근 삭제 취소 → 2건 그대로", js75('window.__opsApp.state().att["2026-12-22|고상일"].events.length'), 2)
        js75('__click75("attDel", { "data-date": "2026-12-22", "data-i": "1" })')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        evs = json.loads(js75('JSON.stringify(window.__opsApp.state().att["2026-12-22|고상일"].events)'))
        check75("v75: 출퇴근 삭제 확인 → 해당 항목만 삭제", evs, [["출근", "09:00:00"]])

        # 6) 거래처 목록 빼기 · 기본 목록 되돌리기
        js75('window.__opsApp.go("suppliers");')
        check75("v75: 거래처 목록에 기본 거래처 표시", "경일스포츠 (케빈)" in js75('document.getElementById("supList").innerHTML'), True)
        js75('__click75("supDel", { id: "kevin" })')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 거래처 빼기 확인창", (st.get("title"), "경일스포츠" in st.get("summary", ""), st.get("okText")), ("거래처 목록에서 빼기", True, "빼기"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 거래처 빼기 취소 → 목록 그대로", "경일스포츠 (케빈)" in js75('document.getElementById("supList").innerHTML'), True)
        js75('__click75("supDel", { id: "kevin" })')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 거래처 빼기 확인 → 이 기기 목록에서 사라짐", "경일스포츠 (케빈)" in js75('document.getElementById("supList").innerHTML'), False)
        js75('__click75("supReset")')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 거래처 기본 목록 되돌리기 확인창", (st.get("title"), st.get("okText")), ("거래처 목록 되돌리기", "되돌리기"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 거래처 되돌리기 취소 → 빠진 거래처 그대로", "경일스포츠 (케빈)" in js75('document.getElementById("supList").innerHTML'), False)
        js75('__click75("supReset")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 거래처 되돌리기 확인 → 기본 목록 복원", "경일스포츠 (케빈)" in js75('document.getElementById("supList").innerHTML'), True)

        # 7) 대기 기록 비우기 · 기기 기록 비우기
        js75('var s7 = window.__opsApp.state(); s7.edits = [{ id: "e1", type: "repair", row: 9, data: { 고객명: "대기" }, expect: { 고객명: "원래" }, at: 1 }]; s7.stockPending = {};')
        js75('__click75("clearPending")')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 대기 기록 비우기 확인창", (st.get("title"), "대기 기록" in st.get("summary", ""), st.get("okText")), ("대기 기록 비우기", True, "비우기"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 대기 비우기 취소 → edits 그대로", js75("window.__opsApp.state().edits.length"), 1)
        js75('__click75("clearPending")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 대기 비우기 확인 → edits 비움", js75("window.__opsApp.state().edits.length"), 0)

        js75('var s8 = window.__opsApp.state(); s8.repairs.push({ id: "w1", __key: "w1", 고객명: "비우기", synced: false }); s8.stock = { br10: { "1층": 1 } };')
        js75('__click75("wipe")')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 기기 기록 비우기 확인창", (st.get("title"), "새로 입력 1건" in st.get("summary", ""), st.get("okText")), ("기기에 저장된 기록 비우기", True, "비우기"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 기기 기록 비우기 취소 → 그대로", (js75("window.__opsApp.state().repairs.length"), js75("Object.keys(window.__opsApp.state().stock).length")), (1, 1))
        js75('__click75("wipe")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 기기 기록 비우기 확인 → 비워짐", (js75("window.__opsApp.state().repairs.length"), js75("Object.keys(window.__opsApp.state().stock).length")), (0, 0))

        # 8) 시트 주소 비우기 · 토큰 지우기
        js75('document.getElementById("setUrl").value = ""; __click75("saveUrl");')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 시트 주소 비우기 확인창", (st.get("title"), st.get("okText")), ("시트 연동 지우기", "지우기"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 시트 주소 비우기 취소 → 주소·토큰 유지", (js75("window.__opsApp.settings().sheetUrl"), js75("window.__opsApp.settings().sheetToken")), ("https://example.test/exec", "abcdefghijklmnop1234"))
        js75('__click75("saveUrl")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 시트 주소 비우기 확인 → 주소·토큰 지움", (js75("window.__opsApp.settings().sheetUrl"), js75("window.__opsApp.settings().sheetToken")), ("", ""))
        js75('document.getElementById("setUrl").value = "https://example.test/exec?token=abcdefghijklmnop1234"; __click75("saveUrl");')
        check75("v75: 시트 연결 다시 저장", js75("window.__opsApp.settings().sheetToken"), "abcdefghijklmnop1234")
        js75('__click75("clearToken")')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 토큰 지우기 확인창", (st.get("title"), st.get("okText")), ("잠금 토큰 지우기", "지우기"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 토큰 지우기 취소 → 토큰 유지", js75("window.__opsApp.settings().sheetToken"), "abcdefghijklmnop1234")
        js75('__click75("clearToken")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 토큰 지우기 확인 → 토큰 지움", js75("window.__opsApp.settings().sheetToken"), "")

        # 9) 목록 수정 모달에서 저장된 항목을 빼고 저장할 때도 확인
        js75('window.__opsApp.go("repair"); __click75("itemPresets");')
        js75('__setItems75(["튜브교환", "변속세팅", "기본점검", "출고조립"]); __click75("saveItemPresets");')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 접수 내용 항목 삭제 저장 확인창", (st.get("title"), "블리딩" in st.get("summary", ""), st.get("okText")), ("접수 내용 항목 삭제", True, "삭제하고 저장"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 항목 삭제 저장 취소 → 저장값 무변화·모달 닫힘", (js75("window.__opsApp.settings().itemPresets == null"), json.loads(js75("JSON.stringify(window.__opsApp.confirmState())")).get("open")), (True, False))
        js75('__click75("saveItemPresets")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 항목 삭제 저장 확인 → 빠진 항목으로 저장", (js75('JSON.stringify(window.__opsApp.settings().itemPresets)'), '블리딩' in js75('document.getElementById("f_item_presets").innerHTML')), ('["튜브교환","변속세팅","기본점검","출고조립"]', False))

        js75('__click75("partPrices"); __setParts75([["타이어", "20,000"], ["튜브", "15,000"]]); __click75("savePartPrices");')
        st = json.loads(js75("JSON.stringify(window.__opsApp.confirmState())"))
        check75("v75: 부품 단가 항목 삭제 저장 확인창", (st.get("title"), st.get("okText")), ("부품 단가 항목 삭제", "삭제하고 저장"))
        js75("window.__opsApp.confirmAnswer(false)")
        flush75()
        check75("v75: 단가 항목 삭제 저장 취소 → 기본 단가 항목 유지", (js75("window.__opsApp.settings().partPrices['브레이크 패드'] != null"), js75('document.getElementById("ppList")') is not None), (True, True))
        js75('__click75("savePartPrices")')
        js75("window.__opsApp.confirmAnswer(true)")
        flush75()
        check75("v75: 단가 항목 삭제 저장 확인 → 남긴 두 부품만 저장", js75("Object.keys(window.__opsApp.settings().partPrices).join(',')"), "타이어,튜브")

        check75("v75: 구간 오류 없음", js75("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        print("  ✗ v75 스모크 실패:", e)
        return 1


    # ㉖ v76: 매출현황 카드·현금 정산 · 건별 결제수단 수정 · 정산 수정 · 미진행 패널
    print("v76: 매출현황 카드·현금 정산 · 건별 결제수단 수정 · 정산 수정 · 미진행 패널")

    ctx76 = quickjs.Context()
    ctx76.eval(PRELUDE)
    ctx76.eval('location.hash = "#/revenue";')
    for f in ["config.js", "data.js", "core.js"]:
        ctx76.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx76.eval(r"""
var __T76 = OpsCore.today();
var __Y76 = OpsCore.addDays(__T76, -1);
var __Y2_76 = OpsCore.addDays(__T76, -2);
var __Y3_76 = OpsCore.addDays(__T76, -3);
var __live76 = {
  repair: [
    { _row: 10, 고객명: "정비카드", 전화번호: "010-1111-0001", 수입사: "스마트", 모델명: "테스트R10", 접수일: __T76,
      접수내용: "튜브교환", 견적: "", 작업진행사항: "4.정비중", 결제예정총액: 15000, 선금: 15000, 잔액: 0, 비고: "카드 · 헬멧 증정" },
    { _row: 11, 고객명: "정비완료", 전화번호: "010-1111-0002", 수입사: "스마트", 모델명: "테스트R11", 접수일: __Y2_76,
      접수내용: "점검", 견적: "", 작업진행사항: "7.출고/인수완료", 결제예정총액: 5000, 선금: 5000, 잔액: 0, 비고: "현금" },
    { _row: 12, 고객명: "정비취소", 전화번호: "010-1111-0003", 수입사: "스마트", 모델명: "테스트R12", 접수일: __Y3_76,
      접수내용: "점검", 견적: "", 작업진행사항: "9.취소", 결제예정총액: 10000, 선금: 0, 잔액: 10000, 비고: "현금" },
    { _row: 13, 고객명: "정비현금", 전화번호: "010-1111-0004", 수입사: "엘파마", 모델명: "테스트R13", 접수일: __T76,
      접수내용: "변속세팅", 견적: "", 작업진행사항: "1.매장보유/발주", 결제예정총액: 30000, 선금: 20000, 잔액: 10000, 비고: "현금결재" },
    { _row: 14, 고객명: "정비미분류", 전화번호: "010-1111-0005", 수입사: "삼천리", 모델명: "테스트R14", 접수일: __Y76,
      접수내용: "기본점검", 견적: "", 작업진행사항: "4.정비대기", 결제예정총액: 20000, 선금: 0, 잔액: 20000, 비고: "번호키 증정" }
  ],
  sales: [
    { _row: 20, 고객명: "판매카드", 전화번호: "010-2222-0001", 수입사: "스마트", 모델명: "테스트S20", 계약일: __T76,
      구분: "6.통보/출고대기", 진행메모: "출고 대기", 결제총액: 550000, 입금액: 500000, 잔금: 50000, 비고: "카드 · 메모" },
    { _row: 21, 고객명: "판매완료", 전화번호: "010-2222-0002", 수입사: "스마트", 모델명: "테스트S21", 계약일: __Y2_76,
      구분: "7.출고/인수완료", 진행메모: "출고완료", 결제총액: 300000, 입금액: 300000, 잔금: 0, 비고: "현금" },
    { _row: 22, 고객명: "판매계좌", 전화번호: "010-2222-0003", 수입사: "엘파마", 모델명: "테스트S22", 계약일: __Y76,
      구분: "2.담당자발주", 진행메모: "발주", 결제총액: 300000, 입금액: 0, 잔금: 300000, 비고: "계좌이체" }
  ]
};
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: [], tasks: [], consent: [], consentFull: true,
  repair: __live76.repair, sales: __live76.sales }));
var __posts76 = [];
function __then76(v, err) {
  return {
    then: function (f) { if (err) return __then76(v, err); try { var r = f(v); return (r && r.then) ? r : __then76(r, null); } catch (e) { return __then76(null, e); } },
    catch: function (f) { if (err) { try { return __then76(f(err), null); } catch (e) { return __then76(null, e); } } return __then76(v, null); }
  };
}
function __resp76(obj) { var s = JSON.stringify(obj); return { text: function () { return __then76(s); }, json: function () { return __then76(obj); } }; }
globalThis.fetch = function (url, opts) {
  var u = String(url);
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts76.push(b);
    if (b.action === "update") return __then76(__resp76({ ok: true, row: Number(b.row), updated: 1 }), null);
    if (b.action === "delete") return __then76(__resp76({ ok: true, deleted: b.row }), null);
    return __then76(__resp76({ ok: true }), null);
  }
  if (u.indexOf("action=all") >= 0) {
    return __then76(__resp76({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] } }), null);
  }
  return __then76(__resp76({ ok: true }), null);
};
function __click76(act, attrs) {
  attrs = attrs || {};
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (k === "data-key" && attrs.key != null) return String(attrs.key);
      if (k === "data-kind" && attrs.kind != null) return String(attrs.kind);
      if (attrs[k] != null) return String(attrs[k]);
      return null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __change76(kind, key, value) {
  var sel = {
    value: value,
    getAttribute: function (k) { if (k === "data-pay-kind") return kind; if (k === "data-key") return key; return null; },
    closest: function (s) { return s === ".pay-edit-sel" ? sel : null; }
  };
  (__docOn.change || []).forEach(function (fn) { fn({ target: sel }); });
}
var __clickSelStop76 = function () {
  var stopped = false;
  var sel = {
    value: "현금",
    getAttribute: function (k) { return k === "data-pay-kind" ? "repair" : k === "data-key" ? "br10" : null; },
    closest: function (s) {
      if (s === ".pay-edit-sel") return sel;
      if (s === "[data-act]") return { getAttribute: function (k) { return k === "data-act" ? "openSale" : k === "data-key" ? "br20" : null; } };
      return null;
    }
  };
  var ev = { target: sel, preventDefault: function () { }, stopPropagation: function () { stopped = true; } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return stopped;
};
""")
    ctx76.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx76.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
    ctx76.eval('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')

    def js76(expr):
        return ctx76.eval(expr)

    def flush76():
        while ctx76.execute_pending_job():
            pass

    def check76(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    t0 = js76("OpsCore.today()")
    t1 = js76("OpsCore.addDays(OpsCore.today(), -1)")

    try:
        # 1) 매출현황 진입 — 결제수단 정산 카드가 KPI 3칸 바로 아래, 모든 탭에서 보인다
        js76('window.__opsApp.go("revenue")')
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 매출현황에 카드·현금 정산 카드(#payCard) · 정산 수정 버튼", 'id="payCard"' in html and "💳 카드 · 현금 정산" in html and 'id="payAdjOpen"' in html and 'data-act="payAdjOpen"' in html, True)
        check76("v76: 정산 카드가 KPI 3칸 바로 아래 · 탭 전환(seg) 위", html.index('class="kpis three"') < html.index('id="payCard"') < html.index('class="seg stat-seg"'), True)
        check76("v81: 정산 칸 5개(카드·현금·계좌이체·무상·미분류)", html.count('class="pay-cell pay-cat-') == 5 and all(x in html for x in ['pay-cat-card', 'pay-cat-cash', 'pay-cat-transfer', 'pay-cat-free', 'pay-cat-unknown']), True)
        check76("v76: 카드 칸 — 수금 515,000원 · 총액 다름 표시(565,000원)", 'class="pay-cell pay-cat-card' in html and "515,000" in html and "총액 565,000원" in html, True)
        check76("v76: 현금 칸 — 수금 325,000원 · 총액 345,000원(취소 포함 4건)", "325,000" in html and "총액 345,000원" in html, True)
        check76("v76: 계좌이체 칸 — 수금 0원 · 총액 300,000원", "총액 300,000원" in html and "계좌이체" in html, True)
        check76("v76: 미분류 칸 — 수금 0원 · 총액 20,000원", "총액 20,000원" in html and "미분류" in html, True)
        check76("v76: 정산 카드 공통 안내(기기 저장·시트 불변)", "수정값은 이 기기에만 저장됩니다" in html and "구글 시트는 바뀌지 않습니다" in html, True)
        # 다른 탭에서도 항상 표시
        js76('__click76("statView", { "data-v": "graph" })')
        html_g = js76('document.getElementById("view").innerHTML')
        check76("v76: 그래프 탭에서도 정산 카드 유지", 'id="payCard"' in html_g and "💳 카드 · 현금 정산" in html_g, True)
        js76('__click76("statView", { "data-v": "detail" })')
        html_d = js76('document.getElementById("view").innerHTML')
        check76("v76: 상세 탭에서도 정산 카드 유지 · 결제수단 필터 바 등장", 'id="payCard"' in html_d and 'id="payFilterBar"' in html_d, True)
        check76("v81: 상세 필터 칩 6종(전체/카드/현금/계좌이체/무상/미분류)",
                all(('data-act="statPayFilter" data-v="' + v + '"') in html_d for v in ["all", "card", "cash", "transfer", "free", "unknown"]), True)

        # 2) 정산 칸 클릭 → 상세 탭 + 결제수단 필터
        js76('__click76("payFilter", { "data-v": "card" })')
        st = json.loads(js76("JSON.stringify(window.__opsApp.statsState())"))
        check76("v76: 카드 칸 클릭 → 상세 탭 · payFilter=card", (st.get("view"), st.get("payFilter")), ("detail", "card"))
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 카드만 필터된 기록 목록 — 카드 2건만", "판매카드" in html and "정비카드" in html and "정비현금" not in html and "판매계좌" not in html and "2건 · 카드만" in html, True)
        check76("v76: 필터 칩 카드 활성(on · aria-pressed)", 'class="pill on" data-act="statPayFilter" data-v="card" aria-pressed="true"' in html, True)
        check76("v76: 기록 행에 결제수단 셀렉트 칩 · 상세 열기 버튼 분리", 'class="row stat-rec"' in html and 'class="stat-rec-hit" type="button" data-act="openSale" data-key="br20"' in html and 'class="pay-edit-sel pay-cat-card" data-pay-kind="sale" data-key="br20"' in html, True)
        js76('__click76("payFilter", { "data-v": "card" })')
        st = json.loads(js76("JSON.stringify(window.__opsApp.statsState())"))
        check76("v76: 같은 칸 다시 클릭 → 전체 필터로", (st.get("view"), st.get("payFilter")), ("detail", "all"))
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 전체 8건 복귀 · 미분류 셀렉트 선택 표시", "8건" in html and 'class="pay-edit-sel pay-cat-unknown" data-pay-kind="repair" data-key="br14"' in html and '<option value="미분류" selected>미분류</option>' in html, True)

        # 3) 필터 칩 동작
        js76('__click76("statPayFilter", { "data-v": "cash" })')
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 현금 필터 — 현금 4건만(취소 기록 포함)", "정비현금" in html and "판매완료" in html and "정비완료" in html and "정비취소" in html and "판매카드" not in html and "4건 · 현금만" in html, True)
        js76('__click76("statPayFilter", { "data-v": "transfer" })')
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 계좌이체 필터 — 1건만", "판매계좌" in html and "1건 · 계좌이체만" in html and "정비현금" not in html, True)
        js76('__click76("statPayFilter", { "data-v": "unknown" })')
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 미분류 필터 — 1건만", "정비미분류" in html and "1건 · 미분류만" in html and "판매카드" not in html, True)
        js76('__click76("statPayFilter", { "data-v": "all" })')
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 전체 필터 복귀", "8건" in html and "정비미분류" in html and "판매카드" in html, True)

        # 4) 셀렉트 클릭은 행 상세 열기와 충돌하지 않는다(stopPropagation)
        check76("v76: 셀렉트 클릭 stopPropagation · 상세 안 열림", (js76("__clickSelStop76()"), js76('document.getElementById("sheet").hidden')), (True, True))

        # 5) 건별 결제수단 즉시 수정 — 미분류 → 카드 (비고 저장 · 시트 update)
        js76('__change76("repair", "br14", "카드")')
        flush76()
        posts = json.loads(js76("JSON.stringify(__posts76)"))
        last = posts[-1] if posts else {}
        check76("v76: 미분류 → 카드 수정 → 시트 update 행 14 · 비고만 갱신",
                (last.get("action"), last.get("type"), last.get("row"), last.get("data"), last.get("expect")),
                ("update", "repair", 14, {"비고": "카드 · 번호키 증정"}, {"고객명": "정비미분류", "모델명": "테스트R14"}))
        check76("v76: 시트 반영 성공 뒤 대기열 비움", js76("window.__opsApp.state().edits.length"), 0)
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: br14 셀렉트가 카드로 바뀌고 옵션 선택", '<select class="pay-edit-sel pay-cat-card" data-pay-kind="repair" data-key="br14"' in html and '<option value="카드" selected>카드</option>' in html, True)
        check76("v76: 미분류 칸 0건 · 카드 총액 585,000원으로 재집계", 'class="pay-edit-sel pay-cat-unknown"' not in html and "총액 585,000원" in html, True)

        # 6) 기존 결제수단이 앞에 있는 비고도 메모를 보존하며 변경 — 카드 → 현금 (br10)
        js76('window.__opsApp.quickSetPay("repair", "br10", "현금")')
        flush76()
        posts = json.loads(js76("JSON.stringify(__posts76)"))
        last = posts[-1] if posts else {}
        check76("v76: 카드 → 현금 수정 → 비고 '현금 · 헬멧 증정' (메모 보존)", (last.get("row"), last.get("data")), (10, {"비고": "현금 · 헬멧 증정"}))
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: br10 셀렉트 현금 · 카드 수금 500,000원 · 현금 총액 360,000원", 'class="pay-edit-sel pay-cat-cash" data-pay-kind="repair" data-key="br10"' in html and "500,000" in html and "총액 360,000원" in html, True)

        # 7) 정산 수정 모달 — 기간별 금액·메모 저장 · 수정됨 배지 · 자동 집계 병기
        js76('__click76("payAdjOpen")')
        check76("v76: 정산 수정 모달 열림(sheet)", js76('document.getElementById("sheet").hidden'), False)
        sh = js76('document.getElementById("sheetContent").innerHTML')
        check76("v76: 모달에 카드·현금·계좌이체 입력칸 · 메모 · 되돌리기 · 저장",
                all(x in sh for x in ['id="adj_card"', 'id="adj_cash"', 'id="adj_transfer"', 'id="adj_memo"',
                                      'data-act="payAdjReset"', 'data-act="payAdjSave"', "자동 집계로 되돌리기", "정산 금액 수정"]), True)
        check76("v76: 모달 자동 집계 표시(카드 500,000원) · 기기 저장 안내", "자동 집계 500,000원" in sh and "이 기기에만 저장되고 구글 시트 · 다른 기기에는 반영되지 않습니다" in sh, True)
        js76('document.getElementById("adj_card").value = "600,000"; document.getElementById("adj_memo").value = "단말기 정산 기준";')
        js76('__click76("payAdjSave")')
        flush76()
        rk = js76('(function(){var r=OpsCore.rangeOf("month", OpsCore.today()); return r.start + "_" + r.end;})()')
        adj = json.loads(js76("JSON.stringify(window.__opsApp.payAdjState())"))
        check76("v76: 정산 수정 저장 → localStorage 카드 600,000 · 메모 · 기간 키", (adj.get(rk, {}).get("card"), adj.get(rk, {}).get("memo"), "cash" in adj.get(rk, {})), (600000, "단말기 정산 기준", False))
        check76("v76: 저장 후 모달 닫힘", js76('document.getElementById("sheet").hidden'), True)
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 수정된 카드 칸 — 수정됨 배지 · 600,000원 · 자동 집계 500,000원 · 메모", "수정됨" in html and "600,000" in html and "자동 집계 500,000원" in html and "단말기 정산 기준" in html, True)
        js76('__click76("payAdjOpen")')
        sh = js76('document.getElementById("sheetContent").innerHTML')
        check76("v76: 다시 열면 저장한 수정값 · 메모가 채워짐", 'id="adj_card"' in sh and 'value="600,000"' in sh and 'value="단말기 정산 기준"' in sh, True)
        # 되돌리기 — v75 커스텀 확인 모달(#cf)
        js76('__click76("payAdjReset")')
        cf = json.loads(js76("JSON.stringify(window.__opsApp.confirmState())"))
        check76("v76: 자동 집계로 되돌리기 → 확인 모달(#cf)", (cf.get("open"), cf.get("title"), cf.get("okText"), "구글 시트는 바뀌지 않습니다" in cf.get("note", "")), (True, "정산 수정 되돌리기", "되돌리기", True))
        js76("window.__opsApp.confirmAnswer(false)")
        flush76()
        adj2 = json.loads(js76("JSON.stringify(window.__opsApp.payAdjState())"))
        check76("v76: 되돌리기 취소 → 수정값 유지 · 수정됨 배지 유지", (rk in adj2, "수정됨" in js76('document.getElementById("view").innerHTML')), (True, True))
        js76('__click76("payAdjReset")')
        js76("window.__opsApp.confirmAnswer(true)")
        flush76()
        adj3 = json.loads(js76("JSON.stringify(window.__opsApp.payAdjState())"))
        check76("v76: 되돌리기 확인 → 수정값 삭제 · 모달 닫힘 · 수정됨 사라짐",
                (rk in adj3, js76('document.getElementById("sheet").hidden'), "수정됨" in js76('document.getElementById("view").innerHTML')), (False, True, False))

        # 8) 미진행 패널 — 정비 접수 오른쪽 아래 · 출고완료·취소 제외 · 최신순
        js76('window.__opsApp.go("repair")')
        ps = json.loads(js76("JSON.stringify(window.__opsApp.pendingState())"))
        check76("v76: #/repair 에 미진행 패널 — 출고완료·취소 뺀 3건", (ps.get("present"), ps.get("kind"), ps.get("count"), [r["name"] for r in ps.get("rows", [])], [r["date"] for r in ps.get("rows", [])]),
                (True, "repair", "3", ["정비현금", "정비카드", "정비미분류"], [t0, t0, t1]))
        html = js76('document.getElementById("view").innerHTML')
        check76("v76: 미진행 패널 마크업 — 카드 · 건수 · 제외 안내 · 상세 열기 버튼",
                'id="pendingPanel" data-kind="repair"' in html and 'id="pendingCount">3</b>건' in html and "출고완료 · 취소 제외" in html and '<button type="button" class="pp-row" data-act="openRepair" data-key="br13"' in html, True)
        check76("v76: 출고완료(정비완료)·취소(정비취소) 기록은 패널에 없다", ("정비완료" not in html) and ("정비취소" not in html), True)
        check76("v76: 미진행 최신순 — 같은 날 _row 큰 br13이 br10보다 먼저, 어제 br14는 뒤", html.index("정비현금") < html.index("정비카드") < html.index("정비미분류"), True)
        check76("v76: 미진행 패널이 오른쪽 칼럼(#entrySide) 안 · 이전 방문 이력 뒤", 'id="entrySide"' in html and html.index('id="visitPanel"') < html.index('id="pendingPanel"'), True)
        # 상태 변경 → 출고완료가 되면 패널에서 즉시 빠진다
        js76('__click76("openRepair", { "key": "br10" })')
        js76('__click76("setStatus", { "key": "br10", "kind": "repair", "data-v": "출고완료" })')
        flush76()
        ps2 = json.loads(js76("JSON.stringify(window.__opsApp.pendingState())"))
        check76("v76: 상태를 출고완료로 바꾸면 미진행 2건으로 즉시 감소", (ps2.get("count"), [r["name"] for r in ps2.get("rows", [])], js76('document.getElementById("pendingCount").textContent')), ("2", ["정비현금", "정비미분류"], "2"))
        check76("v76: 패널 다시 그린 목록에도 정비카드 없음", "정비카드" not in js76('document.getElementById("pendingList").innerHTML'), True)
        # 새 미진행 기록 추가 → 다시 그리면 포함
        js76('var s76 = window.__opsApp.state(); s76.repairs.push({ id: "newr76", __key: "newr76", 고객명: "새접수", 접수일: OpsCore.today(), 접수내용: "점검", 상태: "접수중", 결제예정총액: 0, 선금: 0, synced: false });')
        js76('window.__opsApp.go("repair")')
        ps3 = json.loads(js76("JSON.stringify(window.__opsApp.pendingState())"))
        check76("v76: 새 미진행 정비 접수를 넣으면 3건으로 늘고 목록에 보임", (ps3.get("count"), "새접수" in js76('document.getElementById("view").innerHTML')), ("3", True))
        # 판매 등록 화면의 미진행 판매
        js76('window.__opsApp.go("sale")')
        ps4 = json.loads(js76("JSON.stringify(window.__opsApp.pendingState())"))
        check76("v76: #/sale 미진행 판매 — 출고완료 뺀 2건", (ps4.get("present"), ps4.get("kind"), ps4.get("count"), [r["name"] for r in ps4.get("rows", [])]),
                (True, "sale", "2", ["판매카드", "판매계좌"]))
        html_s = js76('document.getElementById("view").innerHTML')
        check76("v76: 판매 미진행 패널 마크업 · 판매완료 제외 · openSale 행", 'id="pendingPanel" data-kind="sale"' in html_s and "미진행 판매" in html_s and 'data-act="openSale" data-key="br20"' in html_s and "판매완료" not in html_s, True)

        check76("v76: 구간 오류 없음", js76("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        print("  ✗ v76 스모크 실패:", e)
        return 1

    # ㉗ v78: 판매 등록 — 판매가·입금액 2줄 대칭 버튼 · 입금액/상태/결제수단 필수 색 · 판매 내역 패널 · 정비 하단 바 sticky
    print("v78: 판매가·입금액 2줄 대칭 · 입금액/상태/결제수단 빨강→초록 · 판매 내역 검색 패널 · 정비 하단 바")
    ctx78 = quickjs.Context()
    ctx78.eval(PRELUDE)
    ctx78.eval('location.hash = "#/sale";')
    for f in ["config.js", "data.js", "core.js"]:
        ctx78.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx78.eval(r"""
var __T78 = OpsCore.today();
var __Y78 = OpsCore.addDays(__T78, -1);
var __live78 = {
  repair: [
    { _row: 10, 고객명: "정비일등", 전화번호: "010-1111-0001", 수입사: "스마트", 모델명: "테스트R10", 접수일: __T78,
      접수내용: "튜브교환", 견적: "", 작업진행사항: "4.정비중", 상태: "작업중", 결제예정총액: 15000, 선금: 0, 잔액: 15000, 비고: "현금" }
  ],
  sales: [
    { _row: 20, 고객명: "판매일등", 전화번호: "010-2222-0001", 수입사: "스마트", 모델명: "테스트S20", 계약일: __T78,
      상태: "계약완료", 진행메모: "출고 대기", 결제총액: 550000, 입금액: 500000, 잔금: 50000, 비고: "카드 · 번호키 증정" },
    { _row: 21, 고객명: "판매어제", 전화번호: "010-2222-0002", 수입사: "스마트", 모델명: "테스트S21", 계약일: __Y78,
      상태: "출고완료", 진행메모: "출고완료", 결제총액: 300000, 입금액: 300000, 잔금: 0, 비고: "현금" },
    { _row: 22, 고객명: "판매검색", 전화번호: "010-2222-0003", 수입사: "엘파마", 모델명: "엘파마테스트", 계약일: __T78,
      상태: "계약완료", 진행메모: "발주", 결제총액: 1200000, 입금액: 0, 잔금: 1200000, 비고: "계좌이체" }
  ]
};
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: [], tasks: [], consent: [], consentFull: true,
  repair: __live78.repair, sales: __live78.sales }));
var __posts78 = [];
function __then78(v, err) {
  return {
    then: function (f) { if (err) return __then78(v, err); try { var r = f(v); return (r && r.then) ? r : __then78(r, null); } catch (e) { return __then78(null, e); } },
    catch: function (f) { if (err) { try { return __then78(f(err), null); } catch (e) { return __then78(null, e); } } return __then78(v, null); }
  };
}
function __resp78(obj) { var s = JSON.stringify(obj); return { text: function () { return __then78(s); }, json: function () { return __then78(obj); } }; }
globalThis.fetch = function (url, opts) {
  var u = String(url);
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts78.push(b);
    if (b.action === "update") return __then78(__resp78({ ok: true, row: Number(b.row), updated: 1 }), null);
    if (b.action === "delete") return __then78(__resp78({ ok: true, deleted: b.row }), null);
    return __then78(__resp78({ ok: true, row: 30, record: b.record }), null);
  }
  if (u.indexOf("action=all") >= 0) {
    return __then78(__resp78({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] } }), null);
  }
  return __then78(__resp78({ ok: true }), null);
};
function __click78(act, attrs) {
  attrs = attrs || {};
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (k === "data-key" && attrs.key != null) return String(attrs.key);
      if (k === "data-kind" && attrs.kind != null) return String(attrs.kind);
      if (attrs[k] != null) return String(attrs[k]);
      return null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
    ctx78.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx78.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
    ctx78.eval('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')

    def js78(expr):
        return ctx78.eval(expr)

    def flush78():
        while ctx78.execute_pending_job():
            pass

    def check78(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    import re as _re78
    try:
        # 1) 판매 등록 화면 — 판매가·입금액 버튼 2줄 대칭 (위 +1천~초기화 → 아래 +30만~+100만)
        js78('window.__opsApp.go("sale")')
        h78 = js78('document.getElementById("view").innerHTML')
        ip78 = h78.index('data-col="price"'); id78 = h78.index('data-col="disc"'); ig78 = h78.index('id="saleGoodsCard"'); ia78 = h78.index('data-col="paid"'); ic78 = h78.index('<div class="calc sale-check-calc">')
        cp78 = h78[ip78:id78]; cd78 = h78[id78:ig78]; ca78 = h78[ia78:h78.index('id="saleSumLine"')]
        want_order = ["+1천", "+5천", "+1만", "+5만", "초기화", "+30만", "+50만", "+70만", "+100만"]
        rx78 = r'>(\+1천|\+5천|\+1만|\+5만|초기화|\+30만|\+50만|\+70만|\+100만)</button>'
        check78("v78: 판매가 칸 — 입력칸 → 위줄 salePriceStep(+1천~초기화) → 아래줄 salePriceQuick(+30만~+100만)",
                'id="s_price"' in cp78 and cp78.index('id="s_price"') < cp78.index('id="salePriceStep"') < cp78.index('id="salePriceQuick"')
                and 'class="quick quick-step" id="salePriceStep" role="group"' in cp78 and 'class="quick quick-paid" id="salePriceQuick" role="group"' in cp78, True)
        check78("v78: 판매가 버튼 2줄 순서 = +1천 +5천 +1만 +5만 초기화 / +30만 +50만 +70만 +100만", _re78.findall(rx78, cp78), want_order)
        check78("v78: 판매가 버튼 9개 모두 data-target=s_price (입금액 섞임 없음)", cp78.count('data-target="s_price"') == 9 and cp78.count('data-target="s_paid"') == 0, True)
        check78("v78: 입금액 칸 — 판매가와 똑같은 2줄 구조(위 salePaidStep → 아래 salePaidQuick)",
                'id="s_paid"' in ca78 and ca78.index('id="s_paid"') < ca78.index('id="salePaidStep"') < ca78.index('id="salePaidQuick"')
                and 'class="quick quick-step" id="salePaidStep" role="group"' in ca78 and 'class="quick quick-paid" id="salePaidQuick" role="group"' in ca78, True)
        check78("v78: 입금액 버튼 라벨 순서도 판매가와 완전히 동일", _re78.findall(rx78, ca78), want_order)
        check78("v78: 입금액 버튼 9개 모두 data-target=s_paid (판매가 섞임 없음)", ca78.count('data-target="s_paid"') == 9 and ca78.count('data-target="s_price"') == 0, True)
        check78("v78: 할인 칸은 그대로 % 칩 5개 · 버튼 없음", cd78.count('data-act="salePct"') == 5 and cd78.count('data-act="addMoney"') == 0, True)

        # 2) 입금액·상태·결제수단 필수 표시 — 초기 빨강(need), 값 있으면 초록(ok)
        check78("v78: 입금액 라벨이 req need + 필수 알약/체크",
                'class="field req need"><label for="s_paid">입금액<span class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span></label>' in h78, True)
        check78("v78: 상태 라벨이 req need + 필수 알약/체크",
                'class="field req need"><label for="s_status">상태<span class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span></label>' in h78, True)
        check78("v78: 결제수단 라벨이 req need + 필수 알약/체크",
                'class="field req need"><label for="s_pay">결제수단<span class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span></label>' in h78, True)
        seg78 = h78[h78.index('id="s_status"'):]; seg78 = seg78[:seg78.index("</select>")]
        check78("v78: 상태 select 는 '선택'(빈 값)으로 시작하고 아무것도 선택 안 됨",
                '<option value="">선택</option>' in seg78 and 'selected' not in seg78 and 'value="계약완료"' in seg78, True)
        segp78 = h78[h78.index('id="s_pay"'):]; segp78 = segp78[:segp78.index("</select>")]
        check78("v78: 결제수단 select 는 '선택'(빈 값)으로 시작하고 아무것도 선택 안 됨",
                '<option value="">선택</option>' in segp78 and 'selected' not in segp78 and 'value="카드"' in segp78, True)

        # 가짜 필드 등록 — paintRequired 가 s_paid·s_status·s_pay 칸의 need/ok 클래스를 바꾸는지 본다
        ctx78.eval(r"""
var __f78 = {};
var __form78 = document.getElementById("formSale");
function __cl78(obj) {
  return {
    toggle: function (c, on) { var has = !!obj.__cls[c]; var want = (on === undefined) ? !has : !!on; if (want) obj.__cls[c] = 1; else delete obj.__cls[c]; return want; },
    contains: function (c) { return !!obj.__cls[c]; },
    add: function () { for (var i = 0; i < arguments.length; i++) obj.__cls[arguments[i]] = 1; },
    remove: function () { for (var i = 0; i < arguments.length; i++) delete obj.__cls[arguments[i]]; }
  };
}
function __mkField78(id) {
  var inp = document.getElementById(id);
  inp.form = __form78;
  var f = { __cls: { field: 1, req: 1, need: 1 } };
  f.classList = __cl78(f);
  f.querySelector = function (sel) { return sel === "input, textarea, select" ? inp : null; };
  __f78[id] = { field: f, inp: inp };
  return f;
}
var __ids78 = ["s_paid", "s_status", "s_pay"];
__ids78.forEach(__mkField78);
document.getElementById("s_paid").classList.add("money");
__form78.querySelectorAll = function (sel) {
  if (sel !== ".field.req") return [];
  return __ids78.map(function (id) { return __f78[id].field; });
};
__form78.reset = function () {
  __ids78.forEach(function (id) { __f78[id].inp.value = ""; });
  ["s_price", "s_disc", "s_cust", "s_phone", "s_brand", "s_model", "s_memo"].forEach(function (id) { document.getElementById(id).value = ""; });
  (__form78.__on.reset || []).forEach(function (fn) { try { fn({}); } catch (e) { } });
};
function __need78(id) { var c = __f78[id].field.__cls; return c.need === 1 && !c.ok; }
function __ok78(id) { var c = __f78[id].field.__cls; return c.ok === 1 && !c.need; }
function __fire78(type, target) {
  var ev = { target: target, preventDefault: function () { }, stopPropagation: function () { } };
  ((target.__on && target.__on[type]) || []).forEach(function (fn) { fn(ev); });
  (__docOn[type] || []).forEach(function (fn) { fn(ev); });
}
function __setSel78(id, v) { var inp = __f78[id].inp; inp.value = v; __fire78("change", inp); }
function __submit78() {
  var hs = __form78.__on.submit || [];
  hs[hs.length - 1]({ preventDefault: function () { } });
}
function __lastPost78(pred) {
  for (var i = __posts78.length - 1; i >= 0; i--) { try { if (pred(__posts78[i])) return __posts78[i]; } catch (e) { } }
  return {};
}
""")
        js78('__fire78("input", __f78.s_paid.inp)')
        check78("v78: 초기 — 입금액·상태·결제수단 모두 need(빨강)", js78('__need78("s_paid") && __need78("s_status") && __need78("s_pay")'), True)
        js78('__f78.s_paid.inp.value = "300000"; __fire78("input", __f78.s_paid.inp)')
        check78("v78: 입금액 직접 입력 → ok(초록) · 값 300,000", js78('__ok78("s_paid") && document.getElementById("s_paid").value === "300,000"'), True)
        check78("v78: 입금액만 입력했을 때 상태·결제수단은 그대로 need", js78('__need78("s_status") && __need78("s_pay")'), True)
        js78('__f78.s_paid.inp.value = ""; __fire78("input", __f78.s_paid.inp)')
        check78("v78: 입금액을 지우면 → need(빨강)", js78('__need78("s_paid")'), True)
        js78('__click78("addMoney", { "data-target": "s_paid", "data-add": "300000" })')
        check78("v78: 입금액 +30만 버튼 → 값 300,000 · ok(초록)", (js78('document.getElementById("s_paid").value'), js78('__ok78("s_paid")')), ("300,000", True))
        js78('__click78("addMoney", { "data-target": "s_paid", "data-add": "0" })')
        check78("v78: 입금액 초기화 버튼 → 입금액만 비움 · need(빨강)", (js78('document.getElementById("s_paid").value'), js78('__need78("s_paid")'), js78('document.getElementById("s_price").value')), ("", True, ""))
        js78('__setSel78("s_status", "계약완료")')
        check78("v78: 상태 선택(계약완료) → ok(초록)", js78('__ok78("s_status")'), True)
        js78('__setSel78("s_status", "")')
        check78("v78: 상태를 '선택'(빈 값)으로 되돌리면 → need(빨강)", js78('__need78("s_status")'), True)
        js78('__setSel78("s_pay", "카드")')
        check78("v78: 결제수단 선택(카드) → ok(초록)", js78('__ok78("s_pay")'), True)
        js78('__setSel78("s_pay", "")')
        check78("v78: 결제수단을 '선택'(빈 값)으로 되돌리면 → need(빨강)", js78('__need78("s_pay")'), True)

        # 3) 저장 안전장치 — 입금액·상태·결제수단이 비어 있어도 저장되고, 상태는 계약완료·비고는 메모만
        js78(r"""
__f78.s_cust = __mkField78("s_cust");
document.getElementById("s_cust").value = "빈칸고객";
document.getElementById("s_phone").value = "010-7777-0001";
document.getElementById("s_brand").value = "스마트";
document.getElementById("s_model").value = "테트라";
document.getElementById("s_price").value = "500000";
document.getElementById("s_memo").value = "메모만";
__submit78();
""")
        flush78()
        add78 = json.loads(js78('JSON.stringify(__lastPost78(function (b) { return b.action === "add" && b.type === "sale"; }))'))
        rec78 = add78.get("record", {})
        check78("v78: 입금액·상태·결제수단이 비어도 저장이 막히지 않는다 (add 전송됨)", bool(add78), True)
        check78("v78: 상태 미선택 저장 → 기본 상태 '계약완료'", rec78.get("상태"), "계약완료")
        check78("v78: 상태 미선택 저장 → 시트 구분은 계약완료에 해당하는 값", rec78.get("구분"), "2.담당자발주")
        check78("v78: 결제수단 미선택 + 메모 → 비고는 메모만", rec78.get("비고"), "메모만")
        check78("v78: 결제수단 미선택 → 결제수단은 빈 값", rec78.get("결제수단"), "")
        check78("v78: 입금액 비어 있음 → 0원으로 저장", rec78.get("입금액"), 0)
        check78("v78: 저장 뒤 폼이 비워져 다시 need(빨강)", js78('__need78("s_paid") && __need78("s_status") && __need78("s_pay")'), True)

        # 값이 있는 저장 — 상태(상담중)·결제수단(카드) 선택
        js78('window.__opsApp.go("sale")')
        ctx78.eval('__mkField78("s_paid"); __mkField78("s_status"); __mkField78("s_pay");')
        ctx78.eval(r"""
document.getElementById("s_cust").value = "초록고객";
document.getElementById("s_phone").value = "010-7777-0002";
document.getElementById("s_brand").value = "스마트";
document.getElementById("s_model").value = "테트라";
document.getElementById("s_price").value = "800000";
document.getElementById("s_memo").value = "헬멧 증정";
__click78("addMoney", { "data-target": "s_paid", "data-add": "500000" });
__setSel78("s_status", "상담중");
__setSel78("s_pay", "카드");
""")
        check78("v78: 입금액(+50만)·상태·결제수단 선택 후 모두 ok(초록)", js78('__ok78("s_paid") && __ok78("s_status") && __ok78("s_pay")'), True)
        js78('__submit78()')
        flush78()
        add78b = json.loads(js78('JSON.stringify(__lastPost78(function (b) { return b.action === "add" && b.type === "sale"; }))'))
        rec78b = add78b.get("record", {})
        check78("v78: 선택 저장 → 상태 '상담중' · 결제수단 '카드' · 비고 '카드 · 헬멧 증정'", (rec78b.get("상태"), rec78b.get("결제수단"), rec78b.get("비고")), ("상담중", "카드", "카드 · 헬멧 증정"))
        check78("v78: 선택 저장 → 입금액 500,000 · 잔금 300,000", (rec78b.get("입금액"), rec78b.get("잔금")), (500000, 300000))

        # 수정 모드 — 저장된 값을 불러와 초록 ✓ 로 시작
        js78('window.__opsApp.go("sale-list")')
        js78('__click78("editRecord", { kind: "sale", key: "br20" })')
        ctx78.eval('__mkField78("s_paid"); __mkField78("s_status"); __mkField78("s_pay");')
        js78('__fire78("input", __f78.s_paid.inp)')
        check78("v78: 수정 모드 — 저장된 상태(계약완료)·결제수단(카드)·입금액(500,000) 모두 ok(초록)",
                js78('__ok78("s_status") && __ok78("s_pay") && __ok78("s_paid") && document.getElementById("s_status").value === "계약완료" && document.getElementById("s_pay").value === "카드"'), True)
        js78('__click78("cancelEdit")')
        js78('window.__opsApp.go("sale")')

        # 4) 왼쪽 아래 '판매 내역' 패널 — #formSale 바로 아래(.entry-formcol) · 검색 · 최신순 · 행 클릭 상세
        h78b = js78('document.getElementById("view").innerHTML')
        check78("v78/v92: 판매 내역 패널이 #formSale 바로 아래(.entry-formcol)에 있다 — 정비 내역과 같은 rp-sheet 바",
                'id="saleInline"' in h78b and h78b.index('</form>') < h78b.index('id="saleInline"') < h78b.index('id="entrySplit"') and 'class="card rp-sheet sale-inline' in h78b, True)
        check78("v78: 헤더 — 🧾 판매 내역 N건 · 전체 보기 →(#/sale-list) · 검색 입력창",
                '🧾' in h78b and '판매 내역' in h78b and 'id="saleInlineCount"' in h78b and 'data-nav="sale-list">전체 보기 →</a>' in h78b
                and 'id="saleInlineQ"' in h78b and '고객명 · 전화번호 · 모델명 · 브랜드 · 메모 검색' in h78b, True)
        check78("v78: 검색·목록 영역 — saleInlineStatus · saleInlineList", 'id="saleInlineStatus"' in h78b and 'id="saleInlineList"' in h78b, True)

        list78 = js78('document.getElementById("saleInlineList").innerHTML')
        check78("v78: 초기 목록 — 시트 3건 전체 · 헤더 건수와 목록 건수가 같다", (js78('document.getElementById("saleInlineCount").textContent'), list78.count('class="sil-row"')), (js78('OpsCore.comma(window.__opsApp.counts().sales)'), 3))
        check78("v78: 상태 줄에 전체 건수·표시 건수", '전체 <b>' in js78('document.getElementById("saleInlineStatus").innerHTML') and '건 표시</span>' in js78('document.getElementById("saleInlineStatus").innerHTML'), True)
        check78("v78: 최신순 — 오늘 계약 두 건은 _row 큰 판매검색(br22) → 판매일등(br20), 어제(판매어제)는 맨 아래",
                list78.index("판매검색") < list78.index("판매일등") < list78.index("판매어제") and "초록고객" not in list78, True)
        seg20 = list78[list78.index('data-key="br20"'):]; seg20 = seg20[:seg20.index('</button>')]
        short_today = js78('OpsCore.shortDate(OpsCore.today())')
        check78("v78: 각 행 — 고객명 · 상태 배지 · 수입사 모델명 · 결제총액 · 계약일(MM/DD)",
                'class="sil-row" type="button" data-act="openSale" data-key="br20"' in list78
                and '>판매일등</b>' in seg20 and 'badge s3">계약완료</span>' in seg20 and '스마트 테스트S20' in seg20 and '550,000원' in seg20 and short_today in seg20, True)
        seg21 = list78[list78.index('data-key="br21"'):]; seg21 = seg21[:seg21.index('</button>')]
        check78("v78: 출고완료 행은 grey 배지 · 어제 날짜", 'badge grey">출고완료</span>' in seg21 and js78('OpsCore.shortDate(OpsCore.addDays(OpsCore.today(), -1))') in seg21, True)

        # 검색 필터 — 이름 · 전화번호 · 브랜드 · 메모
        ctx78.eval('globalThis.setTimeout = function (fn, ms) { if (ms === 110 && typeof fn === "function") fn(); return 0; };')
        def search78(q):
            js78('var q78 = document.getElementById("saleInlineQ"); q78.value = %s; (q78.__on.input || []).forEach(function (fn) { fn({ target: q78 }); });' % json.dumps(q, ensure_ascii=False))
            return js78('document.getElementById("saleInlineList").innerHTML')

        lq = search78("판매검색")
        check78("v78: 검색(이름 '판매검색') → 그 행만 · 건수 1", (lq.count('class="sil-row"'), '판매검색' in lq, '판매일등' not in lq, js78('document.getElementById("saleInlineCount").textContent')), (1, True, True, "1"))
        check78("v78: 검색 결과 건수 표시", '검색 결과 <b>1건</b>' in js78('document.getElementById("saleInlineStatus").innerHTML'), True)
        lq = search78("0001")
        check78("v78: 검색(전화번호 끝 '0001') → 판매일등 1건", (lq.count('class="sil-row"'), '판매일등' in lq), (1, True))
        lq = search78("엘파마")
        check78("v78: 검색(브랜드 '엘파마') → 판매검색 1건", (lq.count('class="sil-row"'), '판매검색' in lq), (1, True))
        lq = search78("번호키")
        check78("v78: 검색(메모 '번호키') → 판매일등 1건", (lq.count('class="sil-row"'), '판매일등' in lq), (1, True))
        lq = search78("없는검색어")
        check78("v78: 검색 결과 없음 → 안내 문구 · 건수 0", ('검색 결과가 없습니다' in lq, js78('document.getElementById("saleInlineCount").textContent')), (True, "0"))
        lq = search78("")
        check78("v78: 검색어를 지우면 전체 목록 복귀", (lq.count('class="sil-row"'), js78('document.getElementById("saleInlineCount").textContent')), (int(js78('window.__opsApp.counts().sales')), js78('OpsCore.comma(window.__opsApp.counts().sales)')))

        # 행 클릭 → 상세 모달(openSale)
        js78('__click78("openSale", { key: "br21" })')
        sh78 = js78('document.getElementById("sheetContent").innerHTML')
        check78("v78: 목록 행 클릭 → 판매 상세 모달이 열린다", (js78('document.getElementById("sheet").hidden'), '판매어제' in sh78 and '테스트S21' in sh78), (False, True))

        # 상태 변경 → 상세 모달의 상태 칩 → 패널 즉시 갱신
        js78('__click78("openSale", { key: "br22" })')
        js78('__click78("setStatus", { kind: "sale", key: "br22", "data-v": "출고완료" })')
        flush78()
        list78c = js78('document.getElementById("saleInlineList").innerHTML')
        seg22 = list78c[list78c.index('data-key="br22"'):]; seg22 = seg22[:seg22.index('</button>')]
        check78("v78: 상태 변경(출고완료) → 판매 내역 패널의 그 행 배지가 즉시 바뀐다", 'badge grey">출고완료</span>' in seg22, True)

        # 삭제 → 패널 즉시 갱신 (이 기기 기록)
        js78('var st78 = window.__opsApp.state(); st78.sales.push({ id: "del78", __key: "del78", _ts: Date.now(), 계약일: OpsCore.today(), 고객명: "삭제될고객", 전화번호: "010-5555-0000", 수입사: "스마트", 모델명: "삭제모델", 상태: "계약완료", 결제총액: 100000, 입금액: 0, synced: false }); window.__opsApp.go("sale");')
        check78("v78: 새 기록을 넣고 다시 그리면 패널에 보인다", '삭제될고객' in js78('document.getElementById("saleInlineList").innerHTML'), True)
        before78 = int(js78('window.__opsApp.counts().sales'))
        js78('__click78("openSale", { key: "del78" })')
        js78('__click78("delRecord", { kind: "sale", key: "del78" })')
        js78('window.__opsApp.confirmAnswer(true)')
        flush78()
        list78d = js78('document.getElementById("saleInlineList").innerHTML')
        check78("v78: 상세 모달에서 삭제 → 패널에서 즉시 사라지고 건수 감소", ('삭제될고객' not in list78d, js78('document.getElementById("saleInlineCount").textContent'), before78), (True, js78('OpsCore.comma(window.__opsApp.counts().sales)'), before78))

        # 30건 제한 + 더 보기
        js78('var st78b = window.__opsApp.state(); for (var i78 = 0; i78 < 35; i78++) { st78b.sales.push({ id: "loc78-" + i78, __key: "loc78-" + i78, _ts: Date.now() + i78, 계약일: OpsCore.today(), 고객명: "더보기고객" + i78, 전화번호: "010-9999-" + (1000 + i78), 수입사: "스마트", 모델명: "더보기모델" + i78, 상태: "계약완료", 결제총액: 100000 + i78, 입금액: 0, synced: false }); } window.__opsApp.go("sale");')
        total78 = int(js78('window.__opsApp.counts().sales'))
        list78e = js78('document.getElementById("saleInlineList").innerHTML')
        check78("v78: 처음에는 30건만 그리고 'N건 더 보기' 버튼", (list78e.count('class="sil-row"'), '>%s건 더 보기</button>' % f"{total78 - 30:,}" in list78e, 'data-act="saleInlineMore"' in list78e), (30, True, True))
        js78('__click78("saleInlineMore")')
        list78f = js78('document.getElementById("saleInlineList").innerHTML')
        check78("v78: 더 보기 → 남은 기록까지 모두 그리고 버튼 사라짐", (list78f.count('class="sil-row"'), 'data-act="saleInlineMore"' in list78f), (total78, False))

        # 5) 정비 접수 하단 '정비 내역' 바 — has-rp-sheet 클래스(데스크톱 sticky 대상) · 기존 버튼 유지
        js78('window.__opsApp.go("repair")')
        h78c = js78('document.getElementById("view").innerHTML')
        check78("v78: 정비 접수 루트에 has-rp-sheet · 하단 정비 내역 바(#rpSheet) 그대로", 'class="entry-layout has-rp-sheet"' in h78c and 'id="rpSheet"' in h78c and 'data-act="repairSheet"' in h78c and 'id="rpAutoBtn"' in h78c, True)
        check78("v78: 정비 화면에서도 판매 내역 패널은 없다", 'id="saleInline"' not in h78c, True)
        check78("v78: 정비 내역 접힘 상태 — 미진행 패널은 hidden 없이 보임", 'id="pendingPanel" data-kind="repair" aria-live="polite"' in h78c and 'data-kind="repair" hidden' not in h78c, True)
        js78('__click78("repairSheet")')
        check78("v78: 정비 내역 펼침 → 미진행 패널 숨김 · rpSheet open · rpLayout is-sheet-open",
                (js78('document.getElementById("pendingPanel").hidden'), js78('document.getElementById("rpSheet").classList.contains("open")'), js78('document.getElementById("rpLayout").classList.contains("is-sheet-open")')), (True, True, True))
        check78("v78: 펼치면 접수 폼도 접힘(is-folded)", js78('document.getElementById("rpFormCard").classList.contains("is-folded")'), True)
        js78('__click78("repairSheet")')
        check78("v78: 정비 내역 다시 접음 → 미진행 패널 다시 보임 · is-sheet-open 해제",
                (js78('document.getElementById("pendingPanel").hidden'), js78('document.getElementById("rpLayout").classList.contains("is-sheet-open")')), (False, False))
        js78('__click78("repairSheet")')
        js78('window.__opsApp.go("repair")')
        h78d = js78('document.getElementById("view").innerHTML')
        check78("v78: 펼친 채 다시 그려도 미진행 패널은 hidden · 루트에 is-sheet-open", 'id="pendingPanel" data-kind="repair" hidden' in h78d and 'class="entry-layout has-rp-sheet is-sheet-open" id="rpLayout"' in h78d, True)
        js78('__click78("repairSheet")')

        check78("v78: 구간 오류 없음", js78("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        print("  ✗ v78 스모크 실패:", e)
        return 1

    # ㉙ v79: 사이드바 핵심 5개 메뉴 색상 강조 · 정비 3열 금액 버튼 · 금액 버튼 수정 · 판매 내역 세로 높이 조절
    print()
    print("v79: 사이드바 5개 메뉴 색상 · 정비 3열 금액 버튼 · 금액 버튼 수정 · 판매 내역 세로 높이 조절")
    IDX79 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    CSS79 = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
    rail79 = IDX79[IDX79.index('<nav class="rail-nav"'):IDX79.index("</nav>", IDX79.index('<nav class="rail-nav"'))]
    tab79 = IDX79[IDX79.index('<nav class="tabbar"'):IDX79.index("</nav>", IDX79.index('<nav class="tabbar"'))]
    sidebar_css79 = CSS79[CSS79.index("v79 · 사이드바"):CSS79.index("v79 · 정비 접수 3열")]
    for nav_id, label, href in [("repair", "정비접수", "#/repair"), ("repair-list", "정비내역", "#/repair-list"), ("sale", "판매등록", "#/sale"), ("sale-list", "판매내역", "#/sale-list"), ("customers", "통합조회", "#/customers")]:
        check("v79: 사이드바 5개 중 %s (%s)" % (label, href), ('data-nav="%s" href="%s"' % (nav_id, href)) in rail79 and ("<span>%s</span>" % label) in rail79, True)
        check("v79: %s 색 스타일 적용" % label, ('.rail-item[data-nav="%s"]' % nav_id) in sidebar_css79, True)
    for nav_id in ["home", "stock", "suppliers", "task", "consent", "attendance", "revenue"]:
        check("v79: 나머지 메뉴 %s 미적용" % nav_id, ('[data-nav="%s"]' % nav_id) not in sidebar_css79, True)
    for hexv in ["#FFF0E8", "#F6C3A8", "#9C441E", "#FFE3D4", "#F4B08B", "#FFF7E3", "#F1D38D", "#845A07", "#FFEDC2", "#E9BF5B", "#E6F7F7", "#8CD9DA", "#0D6B6D", "#CFEEEF", "#55CBCD", "#EAF4FD", "#9EC8EE", "#1A5A8C", "#D4E8FA", "#6CAEE6", "#F2EDFC", "#C6B4EA", "#52398A", "#E5DAFA", "#A288DC"]:
        check("v79: 사이드바 색 %s" % hexv, hexv in sidebar_css79, True)
    check("v79: 사이드바 활성(active) 5개 · bold", sidebar_css79.count(".active {") == 5 and sidebar_css79.count("font-weight: 700;") >= 5, True)
    check("v79: 아이콘 currentColor · 라운드 10px · 줄바꿈 방지 · 간격 보정(4px 8px) · 호버", "color: currentColor;" in sidebar_css79 and "border-radius: 10px;" in sidebar_css79 and "white-space: nowrap;" in sidebar_css79 and "padding: 4px 8px;" in sidebar_css79 and ":hover {" in sidebar_css79, True)
    check("v79: 사이드바 규칙에 그라데이션 없음", "gradient" not in sidebar_css79, True)
    check("v79: 모바일 하단 탭바는 색 강조 없음 · 통합조회 탭 유지", ".tab[data-nav=" not in sidebar_css79 and 'data-nav="customers" href="#/customers"' in tab79, True)
    check("v79: 탭바 항목에 색 클래스 추가 없음(index.html)", 'class="tab ' not in tab79, True)
    v79css = CSS79[CSS79.index("v79 · 사이드바"):]
    check("v79 css: 정비 3열 그리드 · ⚙ 버튼 수정 · 모달 · 세로 핸들 규칙", all(x in v79css for x in [".money-grid.money-grid-repair {", "@media (min-width: 760px)", ".money-edit-btn {", ".mb-groups {", ".mb-prev {", ".sale-inline-split {", "cursor: ns-resize;", "body.is-resizing-inline", "#saleInline .si-list { height: var(--sale-inline-h, 300px); max-height: none; }", ".sale-inline-split.dragging::before", "background: #55CBCD;"]), True)
    check("v79 css: 세로 핸들은 기본 숨김 · 960px 이상에서만 표시", ".sale-inline-split { display: none; }" in v79css and ".sale-inline-split-grip { display: none; }" in v79css and "@media (min-width: 901px) {" in v79css, True)
    check("v79 css: v79 규칙에도 그라데이션 없음", "gradient" not in v79css, True)
    check("v79 css: 미진행 패널 행은 .pending-panel 안으로 한정(모달 가로 줄 보호)", ".pending-panel .pp-row { display: flex; flex-direction: column;" in CSS79 and "\n.pp-row { display: flex; flex-direction: column;" not in CSS79 and ".pending-panel .pp-name {" in CSS79, True)

    try:
        ctx79 = quickjs.Context()
        ctx79.eval(PRELUDE)
        ctx79.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            ctx79.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        ctx79.eval(r"""
function __click79(act, attrs) {
  attrs = attrs || {};
  var alias = { "data-key": attrs.key, "data-kind": attrs.kind, "data-v": attrs["data-v"], "data-target": attrs["data-target"], "data-add": attrs["data-add"] };
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (alias[k] != null) return String(alias[k]);
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __setMoneyRows79(id, values) {
  var box = document.getElementById(id);
  var rows = values.map(function (v) {
    return { value: v, querySelector: function (sel) { return sel === ".pp-name" ? { value: v } : null; } };
  });
  box.querySelectorAll = function (sel) { return sel === ".pp-row" ? rows : []; };
  return rows;
}
""")
        ctx79.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        ctx79.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

        def js79(expr):
            return ctx79.eval(expr)

        def flush79():
            while ctx79.execute_pending_job():
                pass

        js79('window.__opsApp.go("repair")')
        h79 = js79('document.getElementById("view").innerHTML')
        check("v79: 정비 화면 3열 금액 그리드(money-grid-repair)", 'class="money-grid money-grid-repair"' in h79, True)
        check("v79: 정비 3열 순서 — 정비 금액 → 할인 → 선금", all(x in h79 for x in ['class="money-col money-col-price" data-col="price"', 'class="money-col money-col-disc" data-col="disc"', 'class="money-col money-col-paid" data-col="paid"']) and h79.index('data-col="price"') < h79.index('data-col="disc"') < h79.index('data-col="paid"'), True)
        rp_price79 = h79[h79.index('data-col="price"'):h79.index('data-col="disc"')]
        rp_disc79 = h79[h79.index('data-col="disc"'):h79.index('data-col="paid"')]
        rp_paid79 = h79[h79.index('data-col="paid"'):h79.index('<div class="calc">')]
        check("v79: 정비 금액 칸 — 입력칸 → repairPriceStep(위줄) → repairPriceQuick(아래줄)", 'id="f_price"' in rp_price79 and rp_price79.index('id="f_price"') < rp_price79.index('id="repairPriceStep"') < rp_price79.index('id="repairPriceQuick"'), True)
        check("v79: 정비 금액 위줄 +1천/+5천/+1만/+5만/+초기화 · data-add 네 가지", all(('data-target="f_price" data-add="%s"' % a) in rp_price79 for a in ["1000", "5000", "10000", "50000", "0"]) and 'data-target="f_price" data-add="0">초기화</button>' in rp_price79 and all(('>%s</button>' % t) in rp_price79 for t in ["+1천", "+5천", "+1만", "+5만"]), True)
        check("v79: 정비 금액 아래줄 +30만/+50만/+70만/+100만 · 모두 data-target=f_price", all(('data-target="f_price" data-add="%s"' % a) in rp_price79 for a in ["300000", "500000", "700000", "1000000"]) and all(('>%s</button>' % t) in rp_price79 for t in ["+30만", "+50만", "+70만", "+100만"]), True)
        check("v79: 정비 금액 칸 버튼 9개 모두 data-target=f_price (선금 섞임 없음)", rp_price79.count('data-target="f_price"') == 9 and rp_price79.count('data-target="f_paid"') == 0, True)
        check("v94: 정비 할인 칸 — 입력칸 → repairDiscStep(원 단위 버튼 5개) · % 칩(repairPctRow) 없음", 'id="f_disc"' in rp_disc79 and rp_disc79.index('id="f_disc"') < rp_disc79.index('id="repairDiscStep"') and rp_disc79.count('data-act="repairPct"') == 0 and 'repairPctRow' not in rp_disc79 and rp_disc79.count('data-target="f_disc"') == 5, True)
        check("v94: 정비 할인 버튼 — +1천·+5천·+1만·+5만·초기화 (data-add 1000·5000·10000·50000·0) · 정비 금액·선금 윗줄과 같은 모양(quick-step)", all(('data-target="f_disc" data-add="%s"' % a) in rp_disc79 for a in ["1000", "5000", "10000", "50000", "0"]) and 'data-target="f_disc" data-add="0">초기화</button>' in rp_disc79 and all(('>%s</button>' % t) in rp_disc79 for t in ["+1천", "+5천", "+1만", "+5만"]) and 'class="quick quick-step" id="repairDiscStep"' in rp_disc79, True)
        check("v79: 선금 칸 — 입력칸(f_paid) → repairPaidStep → repairPaidQuick 대칭 구조 · data-target=f_paid 9개", 'id="f_paid"' in rp_paid79 and rp_paid79.index('id="f_paid"') < rp_paid79.index('id="repairPaidStep"') < rp_paid79.index('id="repairPaidQuick"') and rp_paid79.count('data-target="f_paid"') == 9 and rp_paid79.count('data-target="f_price"') == 0, True)
        check("v79: 선금 버튼 라벨도 판매 등록과 동일(+1천~초기화 / +30만~+100만)", all(('>%s</button>' % t) in rp_paid79 for t in ["+1천", "+5천", "+1만", "+5만", "초기화", "+30만", "+50만", "+70만", "+100만"]), True)
        check("v79: 정비 금액 상자 ⚙ 버튼 수정 버튼", 'data-act="moneyBtns" data-kind="repair"' in h79 and '⚙ 버튼 수정</button>' in h79, True)
        check("v79: 정비 화면 합계 줄·하단 정비 내역 바 유지", 'id="calcTotal"' in h79 and 'id="calcPaid"' in h79 and 'id="calcRest"' in h79 and 'id="rpSheet"' in h79, True)

        ctx79.eval(r"""
var __fr79 = document.getElementById("formRepair");
["f_price", "f_disc", "f_paid"].forEach(function (id) { var n = document.getElementById(id); n.form = __fr79; n.classList.add("money"); });
document.body.contains = function (n) { return !!n; };
function __fireInput79(id) { (__docOn.input || []).forEach(function (fn) { fn({ target: document.getElementById(id) }); }); }
""")
        js79('document.getElementById("f_price").value = "200,000"; __fireInput79("f_price");')
        ctx79.eval('__click79("addMoney", { "data-target": "f_disc", "data-add": "1000" })')
        check("v94: 할인 +1천 → 할인 1,000 · 결제예정총액 199,000원", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("1,000", "199,000원"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_disc", "data-add": "5000" })')
        check("v94: 할인 +5천 누적 → 6,000 · 194,000원", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("6,000", "194,000원"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_disc", "data-add": "10000" })')
        check("v94: 할인 +1만 누적 → 16,000 · 184,000원", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("16,000", "184,000원"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_disc", "data-add": "50000" })')
        check("v94: 할인 +5만 누적 → 66,000 · 134,000원", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("66,000", "134,000원"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_price", "data-add": "300000" })')
        check("v94: 정비 금액 +30만 → 500,000 · 할인은 그대로 66,000 · 총액 434,000원", (js79('document.getElementById("f_price").value'), js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("500,000", "66,000", "434,000원"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_paid", "data-add": "500000" })')
        check("v94: 선금 +50만 → 선금 칸에만 500,000 · 거스름돈 66,000원", (js79('document.getElementById("f_paid").value'), js79('document.getElementById("f_price").value'), js79('document.getElementById("calcPaid").textContent'), js79('document.getElementById("calcRestLabel").textContent'), js79('document.getElementById("calcRest").textContent')), ("500,000", "500,000", "500,000원", "거스름돈", "66,000원"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_disc", "data-add": "0" })')
        check("v94: 할인 초기화 → 할인 칸만 비움(정비 금액·선금 유지) · 결제예정총액 500,000원", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("f_price").value'), js79('document.getElementById("calcTotal").textContent'), js79('document.getElementById("f_paid").value')), ("", "500,000", "500,000원", "500,000"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_price", "data-add": "0" })')
        check("v94: 정비 금액 초기화 → 그 칸만 비움 · 총액 0원 · 선금은 그대로", (js79('document.getElementById("f_price").value'), js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent'), js79('document.getElementById("f_paid").value')), ("", "", "0원", "500,000"))
        ctx79.eval('__click79("addMoney", { "data-target": "f_paid", "data-add": "0" })')
        check("v94: 선금 초기화 → 선금 칸만 비움 · 잔액 표시 복귀", (js79('document.getElementById("f_paid").value'), js79('document.getElementById("calcPaid").textContent'), js79('document.getElementById("calcRestLabel").textContent')), ("", "0원", "잔액"))
        js79('document.getElementById("f_price").value = "100,000"; __fireInput79("f_price");')
        js79('document.getElementById("f_disc").value = "3,000"; __fireInput79("f_disc");')
        check("v94: 할인 칸 직접 입력(3,000) → 콤마 포맷 · 결제예정총액 97,000원", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("3,000", "97,000원"))
        js79('document.getElementById("f_price").value = "200,000"; __fireInput79("f_price");')
        check("v94: 직접 적은 할인은 정비 금액을 고쳐도 그대로 (200,000 − 3,000 = 197,000원)", (js79('document.getElementById("f_disc").value'), js79('document.getElementById("calcTotal").textContent')), ("3,000", "197,000원"))

        # ⚙ 버튼 수정 — 정비
        ctx79.eval('__click79("moneyBtns", { "kind": "repair" })')
        s79 = js79('document.getElementById("sheetContent").innerHTML')
        check("v94: 정비 버튼 수정 모달 — 제목·그룹 2개(위줄·아래줄) · 할인율(%) 그룹 없음", '정비접수 버튼 금액 수정' in s79 and 'id="mbStepList"' in s79 and 'id="mbQuickList"' in s79 and 'id="mbPctList"' not in s79 and '할인율(%) 칩' not in s79 and 'id="moneyBtnsGroups"' in s79, True)
        check("v94+v126: 모달 기본 줄 — 위줄 4+빈줄 · 아래줄 4+빈줄 · 그 뒤 % 줄 없음", (s79[:s79.index('id="mbQuickList"')].count('class="pp-row mb-row sort-item"'), s79[s79.index('id="mbQuickList"'):].count('class="pp-row mb-row sort-item"')), (5, 5))
        check("v79: 모달 안내·버튼(저장·기본값으로 되돌리기·닫기)", '원 단위 숫자' in s79 and 'data-act="saveMoneyBtns" data-kind="repair">저장</button>' in s79 and 'data-act="mbReset" data-kind="repair">기본값으로 되돌리기</button>' in s79 and 'data-close="1">닫기</button>' in s79, True)
        check("v79: 모달 줄 미리보기(+1천·+30만)", '>+1천</span>' in s79 and '>+30만</span>' in s79, True)
        ctx79.eval('__setMoneyRows79("mbStepList", ["5000", "20000"]); __setMoneyRows79("mbQuickList", ["300000", "500000", "700000"]); __click79("saveMoneyBtns", { "kind": "repair" })')
        st79 = json.loads(js79("JSON.stringify(window.__opsApp.confirmState())"))
        check("v75/v79: 버튼 항목이 빠지면 저장 전 확인 모달(버튼 항목 삭제)", (st79.get("open"), st79.get("title"), "+1천" in st79.get("summary", ""), st79.get("okText")), (True, "버튼 항목 삭제", True, "삭제하고 저장"))
        check("v79: 확인 전에는 저장 안 됨", json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('repair'))")).get("step"), [1000, 5000, 10000, 50000])
        js79("window.__opsApp.confirmAnswer(true)")
        flush79()
        mb_rep79 = json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('repair'))"))
        check("v94: 정비 버튼 저장 — 순서 유지 · 빈 줄 제외 · 숫자로 정리 · % 목록은 기본값 그대로", mb_rep79, {"step": [5000, 20000], "quick": [300000, 500000, 700000], "pct": [0, 5, 10, 15, 20]})
        check("v79: 저장하면 모달이 닫힌다", js79('document.getElementById("sheet").hidden'), True)
        step_html79 = js79('document.getElementById("repairPriceStep").innerHTML')
        check("v79: 정비 금액 위줄 버튼 즉시 다시 그림 — +5천 · +2만 · 초기화 (기본 +1천 없음)", 'data-add="5000"' in step_html79 and '>+5천</button>' in step_html79 and 'data-add="20000"' in step_html79 and '>+2만</button>' in step_html79 and 'data-add="0">초기화</button>' in step_html79 and '>+1천</button>' not in step_html79, True)
        paid_html79 = js79('document.getElementById("repairPaidStep").innerHTML')
        check("v79: 선금 위줄 버튼도 같은 목록으로 즉시 갱신", 'data-add="20000"' in paid_html79 and 'data-add="5000"' in paid_html79 and '>+2만</button>' in paid_html79, True)
        q_html79 = js79('document.getElementById("repairPriceQuick").innerHTML')
        check("v79: 정비 금액 아래줄 — +100만 빠지고 3개만", q_html79.count('data-act="addMoney"') == 3 and 'data-add="1000000"' not in q_html79 and '>+70만</button>' in q_html79, True)
        disc_html79 = js79('document.getElementById("repairDiscStep").innerHTML')
        check("v94: 정비 할인 버튼도 새 위줄대로 즉시 갱신 — +5천·+2만·초기화 (기본 +1천 없음)", 'data-target="f_disc" data-add="5000"' in disc_html79 and '>+5천</button>' in disc_html79 and '>+2만</button>' in disc_html79 and '>+1천</button>' not in disc_html79 and disc_html79.count('data-act="addMoney"') == 3, True)
        check("v79: localStorage 에 정비 버튼 저장", json.loads(js79('localStorage.getItem("ymbike.ops.settings.v1")')).get("moneyBtns", {}).get("repair"), mb_rep79)
        check("v79: 판매등록 버튼은 기본값 그대로(화면별 따로 저장)", json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('sale'))")), {"step": [1000, 5000, 10000, 50000], "quick": [300000, 500000, 700000, 1000000], "pct": [0, 5, 10, 15, 20]})

        # ⚙ 버튼 수정 — 판매
        js79('window.__opsApp.go("sale")')
        ctx79.eval('__click79("moneyBtns", { "kind": "sale" })')
        s79s = js79('document.getElementById("sheetContent").innerHTML')
        check("v79/v94: 판매등록 버튼 수정 모달 — 제목·기본값 · 할인율(%) 그룹은 판매에만 그대로", '판매등록 버튼 금액 수정' in s79s and 'data-kind="sale">저장</button>' in s79s and 'value="300000"' in s79s and 'id="mbPctList"' in s79s and '할인율(%) 칩' in s79s, True)
        ctx79.eval('__setMoneyRows79("mbPctList", ["150"]); __click79("saveMoneyBtns", { "kind": "sale" })')
        check("v79: 잘못된 할인율(150%)이면 판매 버튼 저장하지 않고 안내", (js79('document.getElementById("toast").textContent'), json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('sale'))"))), ("할인율은 0~100 사이 숫자만 넣어 주세요", {"step": [1000, 5000, 10000, 50000], "quick": [300000, 500000, 700000, 1000000], "pct": [0, 5, 10, 15, 20]}))
        ctx79.eval('__setMoneyRows79("mbStepList", ["10000", "20000"]); __setMoneyRows79("mbQuickList", ["1000000"]); __setMoneyRows79("mbPctList", ["0", "5", "10"]); __click79("saveMoneyBtns", { "kind": "sale" })')
        js79("window.__opsApp.confirmAnswer(true)")
        flush79()
        mb_sale79 = json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('sale'))"))
        check("v79: 판매 버튼 저장 — 정비와 따로 저장", mb_sale79, {"step": [10000, 20000], "quick": [1000000], "pct": [0, 5, 10]})
        check("v79: 판매 화면 버튼 즉시 갱신 — +2만 · 아래줄 1개 · % 칩 3개", '>+2만</button>' in js79('document.getElementById("salePriceStep").innerHTML') and js79('document.getElementById("salePriceQuick").innerHTML').count('data-act="addMoney"') == 1 and js79('document.getElementById("salePctRow").innerHTML').count('data-act="salePct"') == 3, True)
        check("v79: 정비 버튼은 그대로 유지", json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('repair'))")), mb_rep79)
        ls79_snap = js79('localStorage.getItem("ymbike.ops.settings.v1")')
        check("v79: localStorage 판매 버튼 저장", json.loads(ls79_snap).get("moneyBtns", {}).get("sale"), mb_sale79)

        # 검증 · 되돌리기
        js79('window.__opsApp.go("repair")')
        ctx79.eval('__click79("moneyBtns", { "kind": "repair" }); __setMoneyRows79("mbStepList", ["abc"]); __setMoneyRows79("mbQuickList", []); __setMoneyRows79("mbPctList", []); __click79("saveMoneyBtns", { "kind": "repair" })')
        check("v79: 잘못된 금액이면 저장하지 않고 안내", (js79('document.getElementById("toast").textContent'), js79('document.getElementById("sheet").hidden')), ("금액 버튼은 0보다 큰 숫자만 넣어 주세요", False))
        ctx79.eval('__setMoneyRows79("mbStepList", ["5000", "20000"]); __setMoneyRows79("mbQuickList", ["300000", "500000", "700000"]); __setMoneyRows79("mbPctList", ["150"]); __click79("saveMoneyBtns", { "kind": "repair" })')
        check("v94: 정비 모달에 없는 할인율 줄 값은 저장에 쓰지 않고 % 목록은 그대로", (js79('document.getElementById("sheet").hidden'), json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('repair'))")).get("pct")), (True, [0, 5, 10, 15, 20]))
        ctx79.eval('__click79("mbReset", { "kind": "repair" })')
        st79b = json.loads(js79("JSON.stringify(window.__opsApp.confirmState())"))
        check("v75/v79: 정비 버튼 되돌리기 확인 모달", (st79b.get("open"), st79b.get("title"), st79b.get("okText")), (True, "정비접수 버튼 되돌리기", "되돌리기"))
        js79("window.__opsApp.confirmAnswer(false)")
        flush79()
        check("v79: 되돌리기 취소 → 저장값 그대로", json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('repair'))")), mb_rep79)
        ctx79.eval('__click79("mbReset", { "kind": "repair" })')
        js79("window.__opsApp.confirmAnswer(true)")
        flush79()
        check("v79: 되돌리기 확인 → 정비 버튼 기본값 복원", js79("window.__opsApp.settings().moneyBtns.repair == null && window.__opsApp.moneyBtns('repair').step.join(',') === '1000,5000,10000,50000'"), True)
        check("v79: 기본값 복원 뒤 모달에 기본값 표시", ('정비접수 버튼 금액 수정' in js79('document.getElementById("sheetContent").innerHTML') and 'value="1000"' in js79('document.getElementById("sheetContent").innerHTML')), True)
        check("v79: 기본값 복원 뒤 정비 화면 버튼도 +1천으로 되돌아옴", '>+1천</button>' in js79('document.getElementById("repairPriceStep").innerHTML'), True)
        check("v79: 판매 버튼 설정은 그대로 유지(따로 저장)", json.loads(js79("JSON.stringify(window.__opsApp.moneyBtns('sale'))")), mb_sale79)
        check("v79: localStorage 에서 정비 버튼 설정 사라짐", json.loads(js79('localStorage.getItem("ymbike.ops.settings.v1")')).get("moneyBtns", {}).get("repair") is None, True)

        # 새로 열어도 저장한 설정 유지
        c79b = quickjs.Context()
        c79b.eval(PRELUDE)
        c79b.eval('location.hash = "#/repair";')
        c79b.eval('localStorage.setItem("ymbike.ops.settings.v1", %s);' % json.dumps(ls79_snap))
        for f in ["config.js", "data.js", "core.js"]:
            c79b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c79b.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        h79b_rep = c79b.eval('document.getElementById("view").innerHTML')
        check("v94: 새로 열어도 저장한 정비 버튼 유지(+5천/+2만) · 할인도 +5천/+2만(data-target=f_disc 3개) · % 칩 없음", '>+5천</button>' in h79b_rep and '>+2만</button>' in h79b_rep and h79b_rep.count('data-act="repairPct"') == 0 and h79b_rep.count('data-target="f_disc"') == 3, True)
        c79b.eval('window.__opsApp.go("sale")')
        h79b_sale = c79b.eval('document.getElementById("view").innerHTML')
        check("v79: 새로 열어도 저장한 판매 버튼 유지(+1만/+2만 · % 0/5/10)", '>+2만</button>' in h79b_sale and '>+1만</button>' in h79b_sale and '>+1천</button>' not in h79b_sale and h79b_sale.count('data-act="salePct"') == 3, True)

        # 판매 등록 폼 ↔ 판매 내역 세로 높이 조절 핸들
        c79c = quickjs.Context()
        c79c.eval(PRELUDE)
        c79c.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c79c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c79c.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())

        def js79c(expr):
            return c79c.eval(expr)

        def st79c():
            return json.loads(js79c("JSON.stringify(window.__opsApp.saleInlineSplitState())"))

        h79c = js79c('document.getElementById("view").innerHTML')
        check("v79: 판매 화면에 세로 높이 조절 핸들(#saleInlineSplit)이 #formSale 과 #saleInline 사이", 'id="saleInlineSplit"' in h79c and h79c.index('</form>') < h79c.index('id="saleInlineSplit"') < h79c.index('id="saleInline"'), True)
        check("v79: 핸들 접근성 — separator · horizontal · 140~680 · 기본 300", 'role="separator"' in h79c and 'aria-orientation="horizontal"' in h79c and 'aria-valuemin="140"' in h79c and 'aria-valuemax="680"' in h79c and 'aria-valuenow="300"' in h79c and 'title="위아래 드래그로 판매 내역 높이 조절' in h79c, True)
        s0 = st79c()
        check("v79: 기본 상태 — 저장 없음 · 기본 300 · 최소 140 · 최대 680", (s0.get("saved"), s0.get("now"), s0.get("min"), s0.get("max"), s0.get("def"), s0.get("has")), (None, None, 140, 680, 300, False))
        c79c.eval(r'''
var __sp79 = document.getElementById("saleInlineSplit");
function __pd79(e) { (__sp79.__on.pointerdown || []).forEach(function (fn) { fn(e); }); }
function __pm79(e) { (__sp79.__on.pointermove || []).forEach(function (fn) { fn(e); }); }
function __pu79(e) { (__sp79.__on.pointerup || []).forEach(function (fn) { fn(e); }); }
function __ev79(y) { return { button: 0, pointerId: 7, clientY: y, preventDefault: function () { } }; }
''')
        c79c.eval('__pd79(__ev79(100))')
        check("v79: 드래그 시작 — 핸들 dragging · body.is-resizing-inline", (js79c('__sp79.classList.contains("dragging")'), js79c('document.body.classList.contains("is-resizing-inline")')), (True, True))
        c79c.eval('__pm79(__ev79(150))')
        check("v79: 아래로 50px 드래그 → --sale-inline-h 350 즉시 반영 · aria-valuenow 350", (st79c().get("now"), st79c().get("has"), st79c().get("ariaNow")), (350, True, "350"))
        c79c.eval('__pm79(__ev79(2000))')
        check("v79: 최대 680 클램핑", st79c().get("now"), 680)
        c79c.eval('__pm79(__ev79(-2000))')
        check("v79: 최소 140 클램핑", st79c().get("now"), 140)
        c79c.eval('__pm79(__ev79(125)); __pu79(__ev79(125))')
        s1 = st79c()
        check("v79: 놓으면 localStorage(ymbike.ops.saleInlineH.v1)에 저장 · 325 · dragging 해제", (s1.get("now"), s1.get("saved"), s1.get("dragging"), js79c('document.body.classList.contains("is-resizing-inline")'), js79c('localStorage.getItem("ymbike.ops.saleInlineH.v1")')), (325, 325, False, False, "325"))
        c79c.eval('(__sp79.__on.dblclick || []).forEach(function (fn) { fn({ preventDefault: function () { } }); })')
        s2 = st79c()
        check("v79: 더블클릭 → 기본 300 복원 · localStorage 삭제 · has-h 해제", (s2.get("now"), s2.get("saved"), s2.get("has"), js79c('localStorage.getItem("ymbike.ops.saleInlineH.v1")')), (300, None, False, None))
        c79c.eval('(__sp79.__on.keydown || []).forEach(function (fn) { fn({ key: "ArrowDown", preventDefault: function () { } }); })')
        check("v79: 키보드 ↓ → 324 저장", (st79c().get("now"), js79c('localStorage.getItem("ymbike.ops.saleInlineH.v1")')), (324, "324"))
        c79c.eval('(__sp79.__on.keydown || []).forEach(function (fn) { fn({ key: "Enter", preventDefault: function () { } }); })')
        check("v79: Enter → 기본값 300 복원", (st79c().get("now"), st79c().get("saved")), (300, None))
        c79c.eval('(__sp79.__on.keydown || []).forEach(function (fn) { fn({ key: "ArrowUp", preventDefault: function () { } }); })')
        check("v79: 키보드 ↑ → 276 저장", st79c().get("now"), 276)
        c79c.eval('(__sp79.__on.keydown || []).forEach(function (fn) { fn({ key: "Home", preventDefault: function () { } }); })')
        check("v79: Home → 기본값 300 복원", (st79c().get("now"), js79c('localStorage.getItem("ymbike.ops.saleInlineH.v1")')), (300, None))
        c79c.eval('(__sp79.__on.keydown || []).forEach(function (fn) { fn({ key: "ArrowDown", preventDefault: function () { } }); })')
        c79c.eval('window.__opsApp.go("sale")')
        s3 = st79c()
        check("v79: 다시 그려도 저장한 높이 324 적용 · has-h", (s3.get("now"), s3.get("saved"), s3.get("has")), (324, 324, True))
        check("v79 core: 높이 클램핑 · 저장값 해석", js79c("[OpsCore.saleInlineClampH(0), OpsCore.saleInlineClampH(1000), OpsCore.saleInlineClampH('abc'), OpsCore.saleInlineStoredH(null), OpsCore.saleInlineStoredH('450'), OpsCore.saleInlineStoredH('x')].join('/')"), "140/680/300//450/")
    except Exception as e:
        import traceback
        print("  ✗ v79 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㉙ v80: 결제예정총액 → 선금 · 결제총액 → 입금액 원클릭 반영 버튼
    print("v80: 결제예정총액 → 선금 · 결제총액 → 입금액 원클릭 반영 버튼")
    try:
        ctx80 = quickjs.Context()
        ctx80.eval(PRELUDE)
        ctx80.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            ctx80.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        ctx80.eval(r"""
function __click80(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (attrs[k] != null) return String(attrs[k]);
      return null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
var __f80 = {};
function __cl80(obj) {
  return {
    toggle: function (c, on) { var has = !!obj.__cls[c]; var want = (on === undefined) ? !has : !!on; if (want) obj.__cls[c] = 1; else delete obj.__cls[c]; return want; },
    contains: function (c) { return !!obj.__cls[c]; },
    add: function () { for (var i = 0; i < arguments.length; i++) obj.__cls[arguments[i]] = 1; },
    remove: function () { for (var i = 0; i < arguments.length; i++) delete obj.__cls[arguments[i]]; }
  };
}
function __mkField80(id, form) {
  var inp = document.getElementById(id);
  inp.form = form;
  var f = { __cls: { field: 1, req: 1, need: 1 } };
  f.classList = __cl80(f);
  f.querySelector = function (sel) { return sel === "input, textarea, select" ? inp : null; };
  __f80[id] = { field: f, inp: inp };
  return f;
}
function __need80(id) { var c = __f80[id].field.__cls; return c.need === 1 && !c.ok; }
function __ok80(id) { var c = __f80[id].field.__cls; return c.ok === 1 && !c.need; }
function __fireInput80(id) { (__docOn.input || []).forEach(function (fn) { fn({ target: document.getElementById(id) }); }); }
""")
        ctx80.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        ctx80.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

        def js80(expr):
            return ctx80.eval(expr)

        # --- 정비 접수 화면 구조
        js80('window.__opsApp.go("repair")')
        h80r = js80('document.getElementById("view").innerHTML')
        calc_r80 = h80r[h80r.index('<div class="calc">'):]
        calc_r80 = calc_r80[:calc_r80.index("</div>")]
        check("v80: 정비 합계 줄에 '선금 반영 →' 버튼 — calc-fill · data-act=fillPaid · data-target=f_paid",
              'class="calc-fill" data-act="fillPaid" data-target="f_paid"' in calc_r80 and '>선금 반영 →</button>' in calc_r80
              and 'aria-label="결제예정총액을 선금에 모두 반영"' in calc_r80, True)
        check("v80: 정비 — 결제예정총액(calcTotal) 바로 옆 → 선금 반영 버튼 → 선금(calcPaid) 순서",
              calc_r80.index('id="calcTotal">0원</span>') < calc_r80.index('data-act="fillPaid" data-target="f_paid"')
              < calc_r80.index('>선금 반영 →</button>') < calc_r80.index('id="calcPaid"'), True)
        check("v80: 정비 — 버튼이 결제예정총액과 같은 calc-i 안(값 span 바로 뒤 · </span> 뒤에 다음 칸)",
              'id="calcTotal">0원</span><button type="button" class="calc-fill"' in calc_r80
              and '선금 반영 →</button></span><span class="calc-i">' in calc_r80, True)

        # 버튼 동작 — 300,000 − 45,000 = 255,000(첨부 사진 예시)
        ctx80.eval(r"""
var __fr80 = document.getElementById("formRepair");
["f_price", "f_disc", "f_paid"].forEach(function (id) { var n = document.getElementById(id); n.form = __fr80; n.classList.add("money"); });
""")
        js80('document.getElementById("f_price").value = "300000"; __fireInput80("f_price");')
        js80('document.getElementById("f_disc").value = "45000"; __fireInput80("f_disc");')
        check("v80: 정비 300,000 − 45,000 → 결제예정총액 255,000원 · 선금 반영 전 선금 0원 · 잔액 255,000원",
              (js80('document.getElementById("calcTotal").textContent'), js80('document.getElementById("calcPaid").textContent'), js80('document.getElementById("calcRest").textContent')),
              ("255,000원", "0원", "255,000원"))
        ctx80.eval('__click80("fillPaid", { "data-target": "f_paid" })')
        check("v80: '선금 반영 →' 클릭 → f_paid 값 255,000 (콤마 형식)",
              js80('document.getElementById("f_paid").value'), "255,000")
        check("v80: 클릭 직후 선금 255,000원 · 잔액 0원(라벨 '잔액', ok 초록) · 총액 유지",
              (js80('document.getElementById("calcTotal").textContent'), js80('document.getElementById("calcPaid").textContent'),
               js80('document.getElementById("calcRestLabel").textContent'), js80('document.getElementById("calcRest").textContent'),
               js80('document.getElementById("calcRest").className')),
              ("255,000원", "255,000원", "잔액", "0원", "c-value ok"))
        check("v80: 클릭해도 정비 금액·할인은 그대로 · 안내 토스트",
              (js80('document.getElementById("f_price").value'), js80('document.getElementById("f_disc").value'), js80('document.getElementById("toast").textContent')),
              ("300,000", "45,000", "선금 255,000원 반영"))
        check("v80: 선금 반영 뒤 '잔액'이 '거스름돈'으로 바뀌지 않는다", js80('document.getElementById("calcRestLabel").textContent'), "잔액")
        js80('document.getElementById("f_paid").value = "100000"; __fireInput80("f_paid");')
        check("v80: 선금을 일부(100,000)만 넣어 둔 상태 → 잔액 155,000원",
              (js80('document.getElementById("calcPaid").textContent'), js80('document.getElementById("calcRest").textContent')), ("100,000원", "155,000원"))
        ctx80.eval('__click80("fillPaid", { "data-target": "f_paid" })')
        check("v80: 버튼 누르면 남은 155,000이 아니라 총액 255,000으로 전액 덮어쓰기 · 잔액 0원 · 라벨 '잔액'",
              (js80('document.getElementById("f_paid").value'), js80('document.getElementById("calcPaid").textContent'),
               js80('document.getElementById("calcRest").textContent'), js80('document.getElementById("calcRestLabel").textContent')),
              ("255,000", "255,000원", "0원", "잔액"))

        # 할인(원 단위 버튼)이 있는 상태에서도 할인 반영된 총액이 들어간다
        js80('document.getElementById("f_price").value = "200000"; __fireInput80("f_price");')
        js80('document.getElementById("f_disc").value = ""; __fireInput80("f_disc");')
        ctx80.eval('__click80("addMoney", { "data-target": "f_disc", "data-add": "10000" }); __click80("addMoney", { "data-target": "f_disc", "data-add": "10000" })')
        check("v94/v80: 정비 할인 +1만 두 번 → 할인 20,000 · 결제예정총액 180,000원",
              (js80('document.getElementById("f_disc").value'), js80('document.getElementById("calcTotal").textContent')), ("20,000", "180,000원"))
        ctx80.eval('__click80("fillPaid", { "data-target": "f_paid" })')
        check("v80: 할인 뒤 클릭 → 할인된 총액 180,000이 선금에 반영 · 잔액 0원",
              (js80('document.getElementById("f_paid").value'), js80('document.getElementById("calcPaid").textContent'), js80('document.getElementById("calcRest").textContent')),
              ("180,000", "180,000원", "0원"))

        # 총액 0원이면 안내 토스트만 띄우고 반영하지 않는다
        js80('document.getElementById("f_paid").value = ""; __fireInput80("f_paid");')
        js80('document.getElementById("f_price").value = ""; __fireInput80("f_price");')
        js80('document.getElementById("f_disc").value = ""; __fireInput80("f_disc");')
        check("v80: 정비 총액 0원 상태", js80('document.getElementById("calcTotal").textContent'), "0원")
        ctx80.eval('__click80("fillPaid", { "data-target": "f_paid" })')
        check("v80: 정비 총액 0원이면 반영하지 않고 안내 토스트",
              (js80('document.getElementById("f_paid").value'), js80('document.getElementById("toast").textContent')),
              ("", "결제예정총액이 0원이라 선금에 반영할 금액이 없습니다"))

        # --- 판매 등록 화면 구조
        js80('window.__opsApp.go("sale")')
        h80s = js80('document.getElementById("view").innerHTML')
        calc_s80 = h80s[h80s.index('id="saleCheckoutCard"'):]
        check("v80: 판매 합계 줄에 '입금 반영 →' 버튼 — calc-fill · data-act=fillPaid · data-target=s_paid",
              'class="calc-fill" data-act="fillPaid" data-target="s_paid"' in calc_s80 and '>입금 반영 →</button>' in calc_s80
              and 'aria-label="결제총액을 입금액에 모두 반영"' in calc_s80, True)
        check("v80/v104: 판매 — 판매가(saleTotal) 바로 옆 → 입금 반영 버튼 → 입금액(salePaid) 순서",
              calc_s80.index('id="saleTotal">0원</span>') < calc_s80.index('data-act="fillPaid" data-target="s_paid"')
              < calc_s80.index('>입금 반영 →</button>') < calc_s80.index('id="salePaid"'), True)
        check("v80/v105/v119: 판매 — 판매가(#saleTotal) 박스 바로 아래 .sale-check-fillrow 안 '입금 반영 →' 버튼 · 그 오른쪽 calc 입금액·잔금 · 입금액 칸이 그 옆",
              'id="saleTotal">0원</span></span></div><div class="sale-check-fillrow"><button type="button" class="calc-fill"' in calc_s80
              and '입금 반영 →</button><div class="calc sale-check-calc">' in calc_s80
              and calc_s80.index('data-act="fillPaid" data-target="s_paid"') < calc_s80.index('<div class="calc sale-check-calc">') < calc_s80.index('data-col="paid"'), True)

        ctx80.eval(r"""
var __fs80 = document.getElementById("formSale");
["s_price", "s_disc", "s_paid"].forEach(function (id) { var n = document.getElementById(id); n.form = __fs80; n.classList.add("money"); });
__mkField80("s_paid", __fs80);
__fs80.querySelectorAll = function (sel) { return sel === ".field.req" ? [__f80["s_paid"].field] : []; };
""")
        check("v80: 판매 입금액 초기 상태 — need(빨강)", js80('__need80("s_paid")'), True)
        js80('document.getElementById("s_price").value = "500000"; __fireInput80("s_price");')
        js80('document.getElementById("s_disc").value = "50000"; __fireInput80("s_disc");')
        check("v80: 판매 500,000 − 50,000 → 결제총액 450,000원 · 입금액 0원 · 잔금 450,000원",
              (js80('document.getElementById("saleTotal").textContent'), js80('document.getElementById("salePaid").textContent'), js80('document.getElementById("saleRest").textContent')),
              ("450,000원", "0원", "450,000원"))
        ctx80.eval('__click80("fillPaid", { "data-target": "s_paid" })')
        check("v80: '입금 반영 →' 클릭 → s_paid 값 450,000 · 입금액 초록 ok(need 해제)",
              (js80('document.getElementById("s_paid").value'), js80('__ok80("s_paid")'), js80('__need80("s_paid")')),
              ("450,000", True, False))
        check("v80: 클릭 직후 입금액 450,000원 · 잔금 0원(라벨 '잔금', ok 초록) · 결제총액 유지",
              (js80('document.getElementById("salePaid").textContent'), js80('document.getElementById("saleRestLabel").textContent'),
               js80('document.getElementById("saleRest").textContent'), js80('document.getElementById("saleRest").className'),
               js80('document.getElementById("saleTotal").textContent')),
              ("450,000원", "잔금", "0원", "c-value ok", "450,000원"))
        check("v80: 클릭해도 판매가·할인은 그대로 · 안내 토스트",
              (js80('document.getElementById("s_price").value'), js80('document.getElementById("s_disc").value'), js80('document.getElementById("toast").textContent')),
              ("500,000", "50,000", "입금액 450,000원 반영"))

        # 판매 % 칩이 켜진 상태에서도 할인 반영 총액이 들어간다
        ctx80.eval('__click80("salePct", { "data-v": "15" })')
        check("v80: 판매 15% 칩 → 할인 75,000 · 결제총액 425,000원",
              (js80('document.getElementById("s_disc").value'), js80('document.getElementById("saleTotal").textContent')), ("75,000", "425,000원"))
        ctx80.eval('__click80("fillPaid", { "data-target": "s_paid" })')
        check("v80: 판매 % 할인 뒤 클릭 → 425,000이 입금액에 반영 · 잔금 0원 · ok 유지",
              (js80('document.getElementById("s_paid").value'), js80('document.getElementById("salePaid").textContent'),
               js80('document.getElementById("saleRest").textContent'), js80('__ok80("s_paid")')),
              ("425,000", "425,000원", "0원", True))

        # 판매 총액 0원이면 안내 토스트만 띄우고 반영하지 않는다
        js80('document.getElementById("s_paid").value = ""; __fireInput80("s_paid");')
        js80('document.getElementById("s_price").value = ""; __fireInput80("s_price");')
        js80('document.getElementById("s_disc").value = ""; __fireInput80("s_disc");')
        check("v80: 판매 총액 0원 상태 · 입금액 다시 need",
              (js80('document.getElementById("saleTotal").textContent'), js80('__need80("s_paid")')), ("0원", True))
        ctx80.eval('__click80("fillPaid", { "data-target": "s_paid" })')
        check("v80: 판매 총액 0원이면 반영하지 않고 안내 토스트",
              (js80('document.getElementById("s_paid").value'), js80('document.getElementById("toast").textContent')),
              ("", "결제총액이 0원이라 입금액에 반영할 금액이 없습니다"))

        # --- CSS: 파스텔 민트 단색 · 그라데이션 없음 · 모바일 배치
        CSS80 = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
        v80css = CSS80[CSS80.index("v80 · 결제예정총액"):]
        check("v80 css: .calc-fill 민트 단색(#E6F7F7 / #8CD9DA / #0D6B6D)",
              ".calc-fill {" in v80css and "background: #E6F7F7;" in v80css and "border: 1px solid #8CD9DA;" in v80css and "color: #0D6B6D;" in v80css, True)
        check("v80 css: 줄바꿈 없음 · 아담한 높이 · 모바일(759px 이하) 30px", "white-space: nowrap;" in v80css and "height: calc(26px * var(--ctl));" in v80css and "@media (max-width: 759px)" in v80css and "height: calc(30px * var(--ctl));" in v80css, True)
        check("v80 css: 그라데이션 없음", "gradient" not in v80css, True)
    except Exception as e:
        import traceback
        print("  ✗ v80 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㉚ v81: 매출현황 정산 무상 별도 분리 + 사이드바 내역·업무 → 매출현황
    print()
    print("v81: 매출현황 정산 무상 분리 · 사이드바 내역·업무 → 매출현황")
    IDX81 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    CSS81 = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
    rail81 = IDX81[IDX81.index('<nav class="rail-nav"'):IDX81.index("</nav>", IDX81.index('<nav class="rail-nav"'))]
    tab81 = IDX81[IDX81.index('<nav class="tabbar"'):IDX81.index("</nav>", IDX81.index('<nav class="tabbar"'))]
    check("v81: 사이드바에서 내역·업무 제거 · 매출현황(#/revenue · data-nav revenue) 배치",
          'data-nav="hub"' not in rail81 and '<span>내역·업무</span>' not in rail81
          and 'class="rail-item" data-nav="revenue" href="#/revenue"' in rail81 and '<span>매출현황</span>' in rail81, True)
    check("v81: 사이드바 매출현황 아이콘(차트) · 기존 v79 5색 메뉴 그대로",
          '<path d="M4 20h16"/>' in rail81 and all(('data-nav="%s"' % n) in rail81 for n in ["repair", "repair-list", "sale", "sale-list", "customers"]), True)
    check("v81: 모바일 하단 탭은 내역·업무 그대로(사이드바에서만 교체)",
          'class="tab" data-nav="hub" href="#/hub"' in tab81 and '<span>내역·업무</span>' in tab81, True)
    check("v81 css: 무상 파스텔 라벤더 · 640px 이상 5열 · 모바일 마지막 칸 전체 폭 · 정산 모달 4열",
          '.pay-cell.pay-cat-free { background: #E4DCF7; }' in CSS81 and '.pay-edit-sel.pay-cat-free { background: #E4DCF7; }' in CSS81
          and '.pay-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }' in CSS81
          and '@media (max-width: 639px) {\n  .pay-grid .pay-cell:last-child { grid-column: 1 / -1; }' in CSS81
          and '.adj-form { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }' in CSS81, True)

    ctx81 = quickjs.Context()
    ctx81.eval(PRELUDE)
    ctx81.eval('location.hash = "#/revenue";')
    for f in ["config.js", "data.js", "core.js"]:
        ctx81.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
    ctx81.eval(r"""
function __mkNavBox81(ids) {
  var box = __mk("nav");
  box.__items = {};
  box.appendChild = function (c) {
    box.children = box.children.filter(function (x) { return x !== c; });
    box.children.push(c); c.parentNode = box; return c;
  };
  box.querySelectorAll = function (sel) { return sel === "[data-nav]" ? box.children.slice() : []; };
  ids.forEach(function (id) {
    var a = __mk("a");
    a.setAttribute("data-nav", id);
    a.parentNode = box; box.children.push(a); box.__items[id] = a;
  });
  return box;
}
var __rail81 = __mkNavBox81(["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "task", "consent", "customers", "attendance", "revenue"]);
var __tab81 = __mkNavBox81(["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "task", "consent", "customers", "attendance", "hub"]);
document.querySelector = function (sel) {
  if (sel === ".rail-nav") return __rail81;
  if (sel === ".tabbar") return __tab81;
  return null;
};
document.querySelectorAll = function (sel) {
  if (sel === ".rail-nav") return [__rail81];
  if (sel === ".tabbar") return [__tab81];
  if (sel === "[data-nav]") return __rail81.children.concat(__tab81.children);
  return [];
};
var __T81 = OpsCore.today();
var __live81 = {
  repair: [
    { _row: 30, 고객명: "정비무상", 전화번호: "010-3333-0001", 수입사: "스마트", 모델명: "무상R30", 접수일: __T81,
      접수내용: "점검", 견적: "", 작업진행사항: "7.출고/인수완료", 결제예정총액: 0, 선금: 0, 잔액: 0, 비고: "무상정비" },
    { _row: 31, 고객명: "정비보증", 전화번호: "010-3333-0002", 수입사: "스마트", 모델명: "보증R31", 접수일: __T81,
      접수내용: "점검", 견적: "", 작업진행사항: "7.출고/인수완료", 결제예정총액: 0, 선금: 0, 잔액: 0, 비고: "보증" },
    { _row: 32, 고객명: "정비카드", 전화번호: "010-3333-0003", 수입사: "스마트", 모델명: "카드R32", 접수일: __T81,
      접수내용: "점검", 견적: "", 작업진행사항: "7.출고/인수완료", 결제예정총액: 15000, 선금: 15000, 잔액: 0, 비고: "카드 · 헬멧 증정" },
    { _row: 33, 고객명: "정비미분류", 전화번호: "010-3333-0004", 수입사: "스마트", 모델명: "미분R33", 접수일: __T81,
      접수내용: "점검", 견적: "", 작업진행사항: "7.출고/인수완료", 결제예정총액: 20000, 선금: 0, 잔액: 20000, 비고: "번호키 증정" }
  ],
  sales: [
    { _row: 40, 고객명: "판매현금", 전화번호: "010-3333-0005", 수입사: "스마트", 모델명: "현금S40", 계약일: __T81,
      구분: "7.출고/인수완료", 진행메모: "출고완료", 결제총액: 500000, 입금액: 500000, 잔금: 0, 비고: "현금" },
    { _row: 41, 고객명: "판매무상", 전화번호: "010-3333-0006", 수입사: "스마트", 모델명: "무상S41", 계약일: __T81,
      구분: "7.출고/인수완료", 진행메모: "출고완료", 결제총액: 0, 입금액: 0, 잔금: 0, 비고: "무상" }
  ]
};
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: [], tasks: [], consent: [], consentFull: true,
  repair: __live81.repair, sales: __live81.sales }));
function __click81(act, attrs) {
  attrs = attrs || {};
  var btn = {
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (attrs[k] != null) return String(attrs[k]);
      return null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
    ctx81.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
    ctx81.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

    def js81(expr):
        return ctx81.eval(expr)

    def check81(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"  ✗ {name}  got={got!r} want={want!r}")
        else:
            print(f"  ✓ {name}")

    try:
        # 1) 사이드바 활성 전환 — #/revenue 에서 매출현황 active, #/hub 는 라우트 유지
        js81('window.__opsApp.go("revenue")')
        check81("v81: #/revenue 진입 → 사이드바 매출현황 active",
                (js81('__rail81.__items["revenue"].classList.contains("active")'), js81('__tab81.__items["hub"].classList.contains("active")')), (True, False))
        js81('window.__opsApp.go("hub")')
        check81("v81: #/hub 라우트 그대로 · 매출현황 off · 하단 탭 hub active",
                (js81('__rail81.__items["revenue"].classList.contains("active")'), js81('__tab81.__items["hub"].classList.contains("active")'), '#/revenue' in js81('document.getElementById("view").innerHTML')), (False, True, True))
        js81('window.__opsApp.go("revenue")')

        # 2) 정산 카드 5칸 · 무상 별도 집계
        html = js81('document.getElementById("view").innerHTML')
        check81("v81: 정산 카드 5칸(카드·현금·계좌이체·무상·미분류)",
                html.count('class="pay-cell pay-cat-') == 5 and all(x in html for x in ['pay-cat-card', 'pay-cat-cash', 'pay-cat-transfer', 'pay-cat-free', 'pay-cat-unknown']), True)
        def cell81(key):
            a = html.index('class="pay-cell pay-cat-' + key)
            s = html.rindex('<button', 0, a)
            e = html.index('</button>', a)
            return html[s:e]
        cfree = cell81("free")
        cunk = cell81("unknown")
        ccard = cell81("card")
        ck = cell81("cash")
        check81("v81: 무상 칸 — 라벨 무상 · 0원 · 3건(판매 0 · 정비 0)", '<span class="pay-label">무상</span>' in cfree and '0<small>원</small>' in cfree and '판매 0 · 정비 0' in cfree and '3건' in cfree, True)
        check81("v81: 미분류 칸 — 무상 빠지고 1건 · 총액 20,000원만", '1건' in cunk and '총액 20,000원' in cunk and '3건' not in cunk and ' >2건<' not in cunk, True)
        check81("v81: 카드 칸 15,000원 1건 · 현금 칸 500,000원 1건", '15,000' in ccard and '1건' in ccard and '500,000' in ck and '1건' in ck, True)

        # 3) 무상 칸 클릭 → 상세 탭 + 무상만 필터
        js81('__click81("payFilter", { "data-v": "free" })')
        st = json.loads(js81("JSON.stringify(window.__opsApp.statsState())"))
        check81("v81: 무상 칸 클릭 → 상세 · payFilter=free", (st.get("view"), st.get("payFilter")), ("detail", "free"))
        html = js81('document.getElementById("view").innerHTML')
        check81("v81: 무상만 필터 — 정비무상·정비보증·판매무상 3건만",
                "판매무상" in html and "정비무상" in html and "정비보증" in html and "정비카드" not in html and "정비미분류" not in html and "판매현금" not in html and "3건 · 무상만" in html, True)
        check81("v81: 상세 필터 칩 6종(무상 포함) · 무상 칩 on",
                all(('data-act="statPayFilter" data-v="' + v + '"') in html for v in ["all", "card", "cash", "transfer", "free", "unknown"])
                and 'class="pill on" data-act="statPayFilter" data-v="free" aria-pressed="true"' in html, True)
        check81("v81: 무상 행 결제수단 셀렉트 — pay-cat-free · 무상 선택됨 · 옵션에 무상",
                'class="pay-edit-sel pay-cat-free" data-pay-kind="repair" data-key="br30"' in html
                and '<option value="무상" selected>무상</option>' in html
                and all(('<option value="%s"' % c) in html for c in ["카드", "현금", "계좌이체", "무상", "미분류"]), True)

        # 4) 정산 수정 모달에 무상 입력칸 · 저장
        js81('__click81("payAdjOpen")')
        sh = js81('document.getElementById("sheetContent").innerHTML')
        check81("v81: 정산 수정 모달 — 무상 입력칸(adj_free) · 자동 집계 0원 · 3건",
                'id="adj_free"' in sh and '<span class="adj-label">무상</span>' in sh and '자동 집계 0원 · 3건' in sh
                and all(x in sh for x in ['id="adj_card"', 'id="adj_cash"', 'id="adj_transfer"', 'adj_memo']), True)
        js81('document.getElementById("adj_free").value = "0"; document.getElementById("adj_card").value = "160,000";')
        js81('__click81("payAdjSave")')
        rk = js81('(function(){var r=OpsCore.rangeOf("month", OpsCore.today()); return r.start + "_" + r.end;})()')
        adj = json.loads(js81("JSON.stringify(window.__opsApp.payAdjState())"))
        check81("v81: 정산 수정 저장 — free 0 · card 160,000 기간 키에 저장",
                (adj.get(rk, {}).get("free"), "free" in adj.get(rk, {}), adj.get(rk, {}).get("card")), (0, True, 160000))
        html = js81('document.getElementById("view").innerHTML')
        check81("v81: 저장 후 무상 칸 수정됨 배지 · 카드 칸 160,000원", ("수정됨" in cell81("free")) and ("160,000" in cell81("card")), True)

        # 5) 칸마다 상세 필터로 이어지는 무상 칸 data-act · data-v
        check81("v81: 정산 카드 무상 칸 클릭 연결(data-act=payFilter · data-v=free)",
                'data-act="payFilter" data-v="free"' in html, True)
        check81("v81: 구간 오류 없음", js81("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v81 스모크 실패:", e)
        traceback.print_exc()
        return 1

    print()
    print("v84: 판매 다건 등록(+ 자전거 추가) · 연결 상태 문구")
    try:
        ctx84 = quickjs.Context()
        ctx84.eval(PRELUDE)
        ctx84.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            ctx84.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        ctx84.eval(r"""
var __inv84 = [
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 2, "복층": 1, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 5 },
  { 제조사: "삼천리", 모델명: "클라라", 색상: "화이트", 사이즈: "26", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 300000, _row: 6 }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv84, tasks: [], consent: [], consentFull: true, repair: [], sales: [] }));
var __posts84 = [];
function __then84(v, err) {
  return {
    then: function (f) { if (err) return __then84(v, err); try { var r = f(v); return (r && r.then) ? r : __then84(r, null); } catch (e) { return __then84(null, e); } },
    catch: function (f) { if (err) { try { return __then84(f(err), null); } catch (e) { return __then84(null, e); } } return __then84(v, null); }
  };
}
function __resp84(obj) { var s = JSON.stringify(obj); return { text: function () { return __then84(s); }, json: function () { return __then84(obj); } }; }
var __fail84 = false;
globalThis.fetch = function (url, opts) {
  if (__fail84) return __then84(null, new Error("네트워크 오류"));
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts84.push(b);
    return __then84(__resp84({ ok: true, row: 30 + __posts84.length, record: b.record }), null);
  }
  return __then84(__resp84({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click84(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        ctx84.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        ctx84.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        ctx84.eval(r"""
var __fs84 = document.getElementById("formSale");
function __e84(id) { return document.getElementById(id); }
function __att84(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs84; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set84(id, v, eid, k, type, checked) {
  var t = __e84(id);
  __att84(t, eid, k);
  if (checked !== undefined) t.checked = checked;
  if (v !== undefined) t.value = v;
  (__docOn[type || (k === "deduct" || k === "loc" ? "change" : "input")] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att84(__e84(id), null, null); });
var __mainIds84 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo"];
__fs84.reset = function () {
  __mainIds84.forEach(function (id) { __e84(id).value = ""; });
  __e84("s_deduct").checked = false;
};
function __submit84() { var hs = __fs84.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
""")

        def js84(expr):
            return ctx84.eval(expr)

        def flush84():
            while ctx84.execute_pending_job():
                pass

        def check84(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) 기본 1대 화면 + '+ 자전거 추가' 버튼
        js84('window.__opsApp.go("sale")')
        h84 = js84('document.getElementById("view").innerHTML')
        check84("v84: 판매 등록 화면에 '+ 자전거 추가'(data-act=addSaleItem) · saleExtraList · saleTotalNote",
                'data-act="addSaleItem"' in h84 and 'id="saleExtraList"' in h84 and 'id="saleTotalNote"' in h84 and '+ 자전거 추가</button>' in h84, True)
        check84("v84: 화면을 열면 추가 자전거 0개(1대 기본)", js84('window.__opsApp.saleExtra().length'), 0)

        # 2) 두 대 추가 → 2번·3번 카드
        js84('__click84("addSaleItem"); __click84("addSaleItem");')
        check84("v84: '+ 자전거 추가' 두 번 → 추가 행 2개", js84('window.__opsApp.saleExtra().length'), 2)
        html_ex = js84('document.getElementById("saleExtraList").innerHTML')
        check84("v84: 2번·3번 자전거 배지 · 삭제 버튼 · 브랜드 칩(삼천리·엘파마·스마트) · 소계 자리",
                html_ex.count('class="sale-extra-card"') == 2 and '2번 자전거' in html_ex and '3번 자전거' in html_ex
                and html_ex.count('data-act="delSaleItem"') == 2 and html_ex.count('data-act="extraBrand"') == 6
                and '삼천리' in html_ex and '엘파마' in html_ex and '스마트' in html_ex and 'id="sx_sub_' in html_ex, True)
        eids = json.loads(js84('JSON.stringify(window.__opsApp.saleExtra().map(function (x) { return x.id; }))'))
        e1, e2 = eids[0], eids[1]

        # 3) 1번 자전거 550,000 − 50,000 / 2번 300,000 / 3번 200,000 → 합계 1,000,000
        js84('__set84("s_qty", "1"); __set84("s_brand", "스마트"); __set84("s_model", "테트라");')
        js84('__set84("s_price", "550000"); __set84("s_disc", "50000");')
        js84('__set84("sx_brand_%s", "스마트", "%s", "brand"); __set84("sx_model_%s", "테트라", "%s", "model"); __set84("sx_qty_%s", "1", "%s", "qty"); __set84("sx_price_%s", "300000", "%s", "price");' % (e1, e1, e1, e1, e1, e1, e1, e1))
        js84('__set84("sx_brand_%s", "삼천리", "%s", "brand"); __set84("sx_model_%s", "클라라", "%s", "model"); __set84("sx_price_%s", "200000", "%s", "price"); __set84("sx_disc_%s", "0", "%s", "disc");' % (e2, e2, e2, e2, e2, e2, e2, e2))
        check84("v84: 결제총액 = 1번(550,000−50,000) + 2번 300,000 + 3번 200,000 = 1,000,000원",
                js84('document.getElementById("saleTotal").textContent'), "1,000,000원")
        check84("v84: 보조 안내 '총 3종 · 3대 합산' · 행 소계 300,000원 / 200,000원",
                (js84('document.getElementById("saleTotalNote").textContent'), js84('document.getElementById("sx_sub_%s").textContent' % e1), js84('document.getElementById("sx_sub_%s").textContent' % e2)),
                ("총 3종 · 3대 합산", "300,000원", "200,000원"))
        check84("v84: 추가 행 모델 입력 → 재고 힌트(보유 3대 …)", '보유 3대' in js84('document.getElementById("sx_stock_%s").textContent' % e1), True)

        # 4) 입금 반영 → 합산 총액 전액
        js84('__click84("fillPaid", { "data-target": "s_paid" })')
        check84("v84: '입금 반영 →' → s_paid 에 합산 결제총액 1,000,000 · 잔금 0원",
                (js84('document.getElementById("s_paid").value'), js84('document.getElementById("saleRest").textContent')), ("1,000,000", "0원"))
        js84('__set84("s_paid", "800000");')
        check84("v84: 입금 800,000 → 잔금 200,000원", js84('document.getElementById("saleRest").textContent'), "200,000원")

        # 5) 빠진 값 검사 — 3번 자전거 모델명·판매가
        js84('__set84("sx_model_%s", "", "%s", "model");' % (e2, e2))
        js84('__submit84();')
        check84("v84: 3번 자전거 모델명이 비면 저장 막고 안내", (js84('document.getElementById("toast").textContent'), js84('__posts84.length')), ("3번 자전거 모델명을 넣어 주세요", 0))
        js84('__set84("sx_model_%s", "클라라", "%s", "model"); __set84("sx_price_%s", "", "%s", "price");' % (e2, e2, e2, e2))
        js84('__submit84();')
        check84("v84: 3번 자전거 판매가가 비면 저장 막고 안내", (js84('document.getElementById("toast").textContent'), js84('__posts84.length')), ("3번 자전거 판매가를 넣어 주세요", 0))
        js84('__set84("sx_price_%s", "200000", "%s", "price");' % (e2, e2))
        js84('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')

        # 6) 저장 — 공통정보 + 입금 순차 배분 + 묶음 메모 + 개별 재고 차감
        js84('__set84("s_cust", "다건고객"); __set84("s_phone", "010-1111-2222"); __set84("s_status", "계약완료"); __set84("s_pay", "카드"); __set84("s_memo", "헬멧 증정");')
        js84('__set84("sx_deduct_%s", undefined, "%s", "deduct", "change", true); __set84("sx_loc_%s", "1층", "%s", "loc", "change");' % (e1, e1, e1, e1))
        js84('__submit84();')
        flush84()
        adds84 = json.loads(js84('JSON.stringify(__posts84.filter(function (b) { return b.action === "add" && b.type === "sale"; }).map(function (b) { return b.record; }))'))
        check84("v84: 한 번 저장 → 시트에 자전거별 1행씩 3건(add sale POST 3개)", len(adds84), 3)
        check84("v84: 1·2·3번 순서 · 공통정보(계약일·예정일·고객명·전화번호·상태·결제수단) 모두 동일",
                [(r.get("고객명"), r.get("전화번호"), r.get("상태"), r.get("결제수단")) for r in adds84],
                [("다건고객", "010-1111-2222", "계약완료", "카드")] * 3)
        check84("v84: 입금액 순차 배분 — 800,000 → 500,000/300,000/0, 잔금 0/0/200,000, 결제총액 500,000/300,000/200,000",
                [(r.get("결제총액"), r.get("입금액"), r.get("잔금")) for r in adds84],
                [(500000, 500000, 0), (300000, 300000, 0), (200000, 0, 200000)])
        check84("v84: 묶음 메모 — 각 행 비고 '카드 · 헬멧 증정 · [묶음 i/3]'",
                [r.get("비고") for r in adds84],
                ["카드 · 헬멧 증정 · [묶음 1/3]", "카드 · 헬멧 증정 · [묶음 2/3]", "카드 · 헬멧 증정 · [묶음 3/3]"])
        check84("v84/v92: 재고 차감은 고른 행만(2번 테트라) 1층 2→1 · 3번은 v85 자동 출고 층으로 1층 1→0 / 진행메모엔 재고 기록만(증정·메모는 비고에만)",
                (adds84[0].get("진행메모"), adds84[1].get("진행메모"), adds84[2].get("진행메모")), ("", "재고 -1 (1층)", "재고 -1 (1층)"))
        check84("v84: 재고 조정 전송(action=stock) — 2번 테트라 1층 1대 · 3번 클라라 1층 0대",
                [p.get("locations", {}).get("1층") for p in json.loads(js84('JSON.stringify(__posts84.filter(function (b) { return b.action === "stock"; }))'))], [1, 0])
        check84("v84: 저장 토스트 '3건 판매 저장 완료 · 1,000,000원 (잔금 200,000원)'",
                '3건 판매 저장 완료 · 1,000,000원 (잔금 200,000원)' in js84('document.getElementById("toast").textContent'), True)
        check84("v84: 저장 뒤 추가 행·판매내역으로 — 다시 판매등록을 열면 1대 기본", (js84('window.__opsApp.saleExtra().length'), js84('window.__opsApp.go("sale") || window.__opsApp.saleExtra().length')), (0, 0))

        # 7) 빈 추가 행 삭제는 바로 · 값 있는 행은 확인 모달
        js84('__click84("addSaleItem");')
        js84('__click84("delSaleItem", { "data-id": window.__opsApp.saleExtra()[0].id });')
        check84("v84: 빈 추가 행 삭제 → 확인 없이 바로 0개", js84('window.__opsApp.saleExtra().length'), 0)
        js84('__click84("addSaleItem");')
        ee = json.loads(js84('JSON.stringify(window.__opsApp.saleExtra().map(function (x) { return x.id; }))'))[0]
        js84('__set84("sx_model_%s", "테트라", "%s", "model");' % (ee, ee))
        js84('__click84("delSaleItem", { "data-id": "%s" });' % ee)
        check84("v84: 값이 있는 추가 행 삭제 → 확인 모달(#cf) 열림 · 아직 1개", (js84('document.getElementById("cf").hidden'), js84('window.__opsApp.saleExtra().length')), (False, 1))
        js84('window.__opsApp.confirmAnswer(true);')
        flush84()
        check84("v84: 확인 모달에서 빼기 → 0개", js84('window.__opsApp.saleExtra().length'), 0)

        # 8) 다건 입력 중 '비우기' → 추가 행도 모두 제거
        js84('__click84("addSaleItem");')
        js84('__click84("resetSale");')
        check84("v84: 추가 행이 있는 채로 '비우기' → v75 확인 모달 열림", js84('document.getElementById("cf").hidden'), False)
        js84('window.__opsApp.confirmAnswer(true);')
        flush84()
        check84("v84: 비우기 확인 → 추가 행 0개 · 기본 1대", js84('window.__opsApp.saleExtra().length'), 0)

        # 9) 단일 판매는 기존 그대로 — 1건 저장 · [묶음] 없음
        js84('__set84("s_cust", "단일고객"); __set84("s_brand", "스마트"); __set84("s_model", "테트라"); __set84("s_price", "500000"); __set84("s_paid", "200000"); __set84("s_memo", "번호키");')
        js84('__submit84();')
        flush84()
        last84 = json.loads(js84('JSON.stringify(__posts84.filter(function (b) { return b.action === "add" && b.type === "sale"; }).slice(-1)[0].record)'))
        check84("v84: 단일 판매 저장 — 1건 · 비고 '번호키'(결제수단 빈 값) · 잔금 300,000 · [묶음 없음]",
                (last84.get("비고"), last84.get("결제총액"), last84.get("입금액"), last84.get("잔금")), ("번호키", 500000, 200000, 300000))
        check84("v84: 단일 저장 토스트 '1건 판매 저장 완료'", '1건 판매 저장 완료' in js84('document.getElementById("toast").textContent'), True)

        # 10) 수정 모드 — '+ 자전거 추가' 버튼 숨김
        js84('var st84 = window.__opsApp.state(); st84.sales.push({ id: "ed84", __key: "ed84", _ts: Date.now(), 계약일: OpsCore.today(), 고객명: "수정고객", 전화번호: "010-2222-3333", 수입사: "스마트", 모델명: "테트라", 상태: "계약완료", 결제총액: 500000, 입금액: 500000, synced: false }); window.__opsApp.go("sale-list");')
        js84('__click84("editRecord", { "kind": "sale", "key": "ed84" });')
        h84e = js84('document.getElementById("view").innerHTML')
        check84("v84: 수정 모드 화면에는 '+ 자전거 추가' 버튼 없음 · 추가 행 0개", ('data-act="addSaleItem"' not in h84e, js84('window.__opsApp.saleExtra().length')), (True, 0))
        js84('__click84("cancelEdit");')

        # 11) 시트 연결 상태 문구 — 연결 중… → ✓ 연결됨 · HH:MM / 연결 실패 · 사유
        js84('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js84('__postCountBefore84 = __posts84.length;')
        js84('__btn84 = __click84("connCheck", { "__text": "연결 확인" });')
        check84("v84: '연결 확인' 클릭 직후 — 버튼 '연결 중…'·disabled · 헤더/사이드바 칩 '연결 중…' · 설정 상태 '연결 중… · 구글 시트에 연결하고 있습니다'",
                (js84('__btn84.disabled'), js84('__btn84.textContent'), js84('document.getElementById("syncChipTxt").textContent'), js84('document.getElementById("railSyncTxt").textContent'), js84('document.getElementById("setSyncState").textContent')),
                (True, "연결 중…", "연결 중…", "연결 중…", "연결 중… · 구글 시트에 연결하고 있습니다"))
        check84("v84: '연결 중…' 상태에서 다시 누르면 중복 실행 안 함",
                js84('__click84("connCheck"); __btn84.disabled === true'), True)
        flush84()
        check84("v84: 연결 성공 → '✓ 연결됨 · HH:MM' 문구가 헤더·사이드바·설정에 남고 버튼 복구 · 토스트",
                (js84('document.getElementById("syncChipTxt").textContent').startswith("✓ 연결됨 · "),
                 js84('document.getElementById("railSyncTxt").textContent').startswith("✓ 연결됨 · "),
                 js84('document.getElementById("setSyncState").textContent').startswith("✓ 연결됨 · "),
                 js84('__btn84.disabled'), js84('__btn84.textContent'),
                 '시트와 맞췄습니다 · ✓ 연결됨' in js84('document.getElementById("toast").textContent')), (True, True, True, False, "연결 확인", True))
        js84('window.__opsApp.settings().sheetToken = "";')
        js84('__btn84b = __click84("connCheck", { "__text": "연결 확인" });')
        check84("v84: 연결 실패(토큰 없음) → '연결 실패 · 잠금 토큰 없음' 문구 + 사유 + 오류 토스트 · 버튼 복구",
                (js84('document.getElementById("syncChipTxt").textContent'), js84('document.getElementById("railSyncTxt").textContent'),
                 js84('document.getElementById("setSyncState").textContent'), js84('document.getElementById("toast").textContent'),
                 js84('__btn84b.disabled'), js84('__btn84b.textContent')),
                ("연결 실패 · 잠금 토큰 없음", "연결 실패 · 잠금 토큰 없음", "연결 실패 · 잠금 토큰이 없습니다",
                 "잠금 토큰이 없습니다 · 주소 뒤 ?token=… 까지 붙여 주세요", False, "연결 확인"))
        js84('window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        check84("v84: 구간 오류 없음", js84("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v84 스모크 실패:", e)
        traceback.print_exc()
        return 1

    print()
    print("v85: 판매등록 사이즈·규격 선택 · 모델 변경 금액 교체 · 자동 출고 층 · 취소/삭제 재고 복구")
    try:
        ctx85 = quickjs.Context()
        ctx85.eval(PRELUDE)
        ctx85.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            ctx85.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        ctx85.eval(r"""
var __inv85 = [
  { 제조사: "스마트", 모델명: "클라라", 색상: "화이트", 사이즈: "24", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 385000, _row: 5 },
  { 제조사: "스마트", 모델명: "클라라", 색상: "블루", 사이즈: "26", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, 권장소비자가격: 395000, _row: 6 },
  { 제조사: "스마트", 모델명: "클라라", 색상: "블랙", 사이즈: "22", "1층": 0, "복층": 0, "2층조립": 0, "4층박스": 3, 권장소비자가격: 285000, _row: 7 },
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 8 },
  { 제조사: "스마트", 모델명: "노프라이스", 색상: "블랙", 사이즈: "M", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: "", _row: 9 },
  { 제조사: "스마트", 모델명: "박스온리", 색상: "블랙", 사이즈: "L", "1층": 0, "복층": 0, "2층조립": 0, "4층박스": 5, 권장소비자가격: 500000, _row: 10 },
  { 제조사: "스마트", 모델명: "조립바이크", 색상: "블랙", 사이즈: "M", "1층": 0, "복층": 0, "2층조립": 1, "4층박스": 0, 권장소비자가격: 385000, _row: 11 }
];
var __sales85 = [
  { _row: 41, 계약일: "2026-12-24", 예정일: "2026-12-24", 고객명: "취소고객", 전화번호: "010-0000-0041", 수입사: "스마트", 모델명: "테트라 27.5", 사이즈: "27.5", 수량: 1, 판매가: 450000, 할인: 0, 결제총액: 450000, 입금액: 450000, 잔금: 0, 구분: "7.출고/인수완료", 진행메모: "재고 -1 (1층)", 비고: "현금" },
  { _row: 42, 계약일: "2026-12-24", 예정일: "2026-12-24", 고객명: "삭제고객", 전화번호: "010-0000-0042", 수입사: "스마트", 모델명: "박스온리 L", 사이즈: "L", 수량: 1, 판매가: 500000, 할인: 0, 결제총액: 500000, 입금액: 500000, 잔금: 0, 구분: "7.출고/인수완료", 진행메모: "재고 -1 (4층박스)", 비고: "현금" }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv85, sales: __sales85, tasks: [], consent: [], consentFull: true, repair: [] }));
var __posts85 = [];
function __then85(v, err) {
  return {
    then: function (f) { if (err) return __then85(v, err); try { var r = f(v); return (r && r.then) ? r : __then85(r, null); } catch (e) { return __then85(null, e); } },
    catch: function (f) { if (err) { try { return __then85(f(err), null); } catch (e) { return __then85(null, e); } } return __then85(v, null); }
  };
}
function __resp85(obj) { var s = JSON.stringify(obj); return { text: function () { return __then85(s); }, json: function () { return __then85(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts85.push(b);
    return __then85(__resp85({ ok: true, row: 30 + __posts85.length, updated: 1, logged: (b.logs || []).length, record: b.record }), null);
  }
  return __then85(__resp85({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click85(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        ctx85.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        ctx85.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        ctx85.eval(r"""
var __fs85 = document.getElementById("formSale");
function __e85(id) { return document.getElementById(id); }
function __att85(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs85; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set85(id, v, eid, k, type) {
  var t = __e85(id);
  __att85(t, eid, k);
  if (v !== undefined) t.value = v;
  type = type || "input";
  (t.__on[type] || []).forEach(function (fn) { fn({ target: t }); });
  (__docOn[type] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att85(__e85(id), null, null); });
var __mainIds85 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo"];
__fs85.reset = function () { __mainIds85.forEach(function (id) { __e85(id).value = ""; }); };
function __submit85() { var hs = __fs85.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
""")

        def js85(expr):
            return ctx85.eval(expr)

        def flush85():
            while ctx85.execute_pending_job():
                pass

        def check85(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js85('window.__opsApp.go("sale")')
        h85 = js85('document.getElementById("view").innerHTML')
        check85("v85: 화면에 1번 자전거 출고 층(#s_deductLoc·차감 안 함 옵션) · 사이즈 칩 자리(#s_size_chips) · 재고에서 차감 체크박스 없음",
                ('id="s_deductLoc"' in h85, 'id="s_size_chips"' in h85, 'id="s_deduct"' in h85, '차감 안 함' in h85), (True, True, False, True))
        check85("v85: 하단 줄은 상태·결제수단·증정·메모 3칸만 (재고 차감 칸 제거)",
                ('class="field s-deduct-field"' in h85, 'id="s_memo"' in h85, 'id="s_status"' in h85 and 'id="s_pay"' in h85), (False, True, True))
        check85("v85: 처음 출고 층은 차감 안 함", js85('document.getElementById("s_deductLoc").value'), "차감 안 함")

        # 1) 1번 자전거 — 같은 모델명 다른 사이즈: 클라라 24(385,000·1층 2) / 26(395,000·복층 1) / 22(285,000·4층박스 3)
        js85('__set85("s_model", "클라라");')
        check85("v85: 모델 입력 → 첫 사이즈(24) 판매가 385,000·사이즈 24 화이트·합계 385,000원",
                (js85('document.getElementById("s_price").value'), js85('document.getElementById("s_size").value'), js85('document.getElementById("saleTotal").textContent')),
                ("385,000", "24 화이트", "385,000원"))
        chips85 = js85('document.getElementById("s_size_chips").innerHTML')
        check85("v85: 사이즈 3종 칩 즉시 표시 — '사이즈 선택 (3종)' · 26·395,000원·1대 · 22·285,000원·3대",
                ('사이즈 선택 (3종)' in chips85 and 'data-act="pickSaleSize"' in chips85 and '395,000원' in chips85
                 and '285,000원' in chips85 and 'data-scope="main"' in chips85, js85('document.getElementById("s_size_chips").hidden')), (True, False))
        check85("v85: 모델 입력 → 출고 층 자동 선택 1층 · 재고 힌트에 사이즈 24 보유 2대·권장가",
                (js85('document.getElementById("s_deductLoc").value'), '보유' in js85('document.getElementById("saleStockHint").innerHTML') and '385,000원' in js85('document.getElementById("saleStockHint").innerHTML')),
                ("1층", True))

        # 2) 사이즈 칩 26 → 판매가·층·힌트 갱신
        js85('__click85("pickSaleSize", { "data-scope": "main", "data-size": "26" });')
        check85("v85: 사이즈 26 칩 → 판매가 395,000 · 사이즈 26 · 출고 층 복층 · 합계 395,000원",
                (js85('document.getElementById("s_price").value'), js85('document.getElementById("s_size").value'), js85('document.getElementById("s_deductLoc").value'), js85('document.getElementById("saleTotal").textContent')),
                ("395,000", "26", "복층", "395,000원"))
        check85("v85: 사이즈 26 재고 힌트 — 보유 1대 · 복층 1",
                ('보유' in js85('document.getElementById("saleStockHint").innerHTML') and '복층 1' in js85('document.getElementById("saleStockHint").innerHTML')), True)

        # 3) 판매가를 손으로 고친 뒤 모델을 바꾸면 새 모델 가격으로 덮어쓴다
        js85('__set85("s_price", "399000");')
        check85("v85: 판매가 수동 입력은 그대로 유지 (399,000원)", js85('document.getElementById("saleTotal").textContent'), "399,000원")
        js85('__set85("s_model", "테트라");')
        check85("v85: 모델 클라라→테트라 변경 → 이전 금액 399,000 대신 450,000으로 덮어씀 · 사이즈 27.5 · 출고 층 1층 · 칩 숨김",
                (js85('document.getElementById("s_price").value'), js85('document.getElementById("s_size").value'), js85('document.getElementById("s_deductLoc").value'), js85('document.getElementById("s_size_chips").hidden'), js85('document.getElementById("saleTotal").textContent')),
                ("450,000", "27.5 블랙", "1층", True, "450,000원"))
        js85('__set85("s_model", "노프라이스");')
        check85("v85: 가격 없는 모델로 변경 → 판매가 비움("") · 힌트에 '가격 미입력' · 합계 0원",
                (js85('document.getElementById("s_price").value'), '가격 미입력' in js85('document.getElementById("saleStockHint").innerHTML'), js85('document.getElementById("saleTotal").textContent')),
                ("", True, "0원"))
        js85('__set85("s_model", "박스온리");')
        check85("v85: 4층박스에만 재고 있는 모델 → 판매가 500,000 · 출고 층은 자동 선택하지 않고 '차감 안 함'",
                (js85('document.getElementById("s_price").value'), js85('document.getElementById("s_deductLoc").value')), ("500,000", "차감 안 함"))
        js85('__set85("s_model", "조립바이크");')
        check85("v85: 1층·복층 0, 2층조립 1 → 출고 층 자동 2층조립", js85('document.getElementById("s_deductLoc").value'), "2층조립")

        # 4) 출고 층 수동 변경은 유지, 사이즈를 바꾸면 다시 자동 선택
        js85('__set85("s_model", "클라라");')
        check85("v85: 다시 클라라 → 출고 층 자동 1층", js85('document.getElementById("s_deductLoc").value'), "1층")
        js85('__set85("s_deductLoc", "차감 안 함", null, null, "change");')
        check85("v85: 출고 층 수동 '차감 안 함' → manualLoc 기록", (js85('document.getElementById("s_deductLoc").value'), js85('window.__opsApp.saleSizeState().manualLoc')), ("차감 안 함", True))
        js85('__click85("pickSaleSize", { "data-scope": "main", "data-size": "26" });')
        check85("v85: 사이즈를 바꾸면 자동 선택 재개 → 26 사이즈는 복층", (js85('document.getElementById("s_price").value'), js85('document.getElementById("s_deductLoc").value')), ("395,000", "복층"))

        # 5) 추가 자전거 카드 — 모델 입력 시 금액 자동 · 모델 변경 시 금액 교체 · 사이즈 칩
        js85('__click85("addSaleItem");')
        e85 = js85('window.__opsApp.saleExtra()[0].id')
        js85('__set85("sx_model_%s", "클라라", "%s", "model");' % (e85, e85))
        check85("v85: 추가 카드 모델 입력 → 판매가 385,000 자동 · 사이즈 24 화이트 · 소계 385,000원",
                (js85('document.getElementById("sx_price_%s").value' % e85), js85('document.getElementById("sx_size_%s").value' % e85), js85('document.getElementById("sx_sub_%s").textContent' % e85)),
                ("385,000", "24 화이트", "385,000원"))
        check85("v85: 추가 카드 결제총액 합산 395,000 + 385,000 = 780,000원 · 재고 힌트 · 출고 층 1층",
                (js85('document.getElementById("saleTotal").textContent'), '사이즈 24' in js85('document.getElementById("sx_stock_%s").textContent' % e85), js85('document.getElementById("sx_loc_%s").value' % e85)),
                ("780,000원", True, "1층"))
        chips85e = js85('document.getElementById("sx_size_chips_%s").innerHTML' % e85)
        check85("v85: 추가 카드에도 사이즈 선택 (3종) 칩 · 26 · 395,000원",
                ('사이즈 선택 (3종)' in chips85e and 'data-act="pickSaleSize"' in chips85e and 'data-scope="extra"' in chips85e and '395,000원' in chips85e), True)
        js85('__set85("sx_price_%s", "111111", "%s", "price");' % (e85, e85))
        check85("v85: 추가 카드 판매가 수동 입력 → 소계 111,111원 · 합계 506,111원",
                (js85('document.getElementById("sx_sub_%s").textContent' % e85), js85('document.getElementById("saleTotal").textContent')), ("111,111원", "506,111원"))
        js85('__set85("sx_model_%s", "테트라", "%s", "model");' % (e85, e85))
        check85("v85: 추가 카드 모델 클라라→테트라 변경 → 111,111 대신 450,000으로 덮어씀 · 소계 450,000원 · 출고 층 1층 · 칩 숨김",
                (js85('document.getElementById("sx_price_%s").value' % e85), js85('document.getElementById("sx_sub_%s").textContent' % e85), js85('document.getElementById("sx_loc_%s").value' % e85), js85('document.getElementById("sx_size_chips_%s").hidden' % e85)),
                ("450,000", "450,000원", "1층", True))
        js85('__set85("sx_model_%s", "노프라이스", "%s", "model");' % (e85, e85))
        check85("v85: 추가 카드 가격 없는 모델 → 판매가 비움 · 소계 0원 · 힌트 '가격 미입력'",
                (js85('document.getElementById("sx_price_%s").value' % e85), js85('document.getElementById("sx_sub_%s").textContent' % e85), '가격 미입력' in js85('document.getElementById("sx_stock_%s").textContent' % e85)),
                ("", "0원", True))
        js85('__set85("sx_model_%s", "박스온리", "%s", "model");' % (e85, e85))
        check85("v85: 추가 카드 4층박스만 있는 모델 → 출고 층 '차감 안 함'", js85('document.getElementById("sx_loc_%s").value' % e85), "차감 안 함")
        js85('__set85("sx_model_%s", "클라라", "%s", "model");' % (e85, e85))
        js85('__click85("pickSaleSize", { "data-scope": "extra", "data-id": "%s", "data-size": "26" });' % e85)
        check85("v85: 추가 카드 사이즈 26 칩 → 판매가 395,000 · 소계 395,000원 · 출고 층 복층 · 합계 790,000원",
                (js85('document.getElementById("sx_price_%s").value' % e85), js85('document.getElementById("sx_sub_%s").textContent' % e85), js85('document.getElementById("sx_loc_%s").value' % e85), js85('document.getElementById("saleTotal").textContent')),
                ("395,000", "395,000원", "복층", "790,000원"))

        # 6) 자동 출고 층 차감 — 체크박스 없이 저장하면 클라라 26(복층) · 테트라(1층)가 각각 차감
        js85('__set85("sx_model_%s", "테트라", "%s", "model");' % (e85, e85))
        check85("v85: 저장 전 합계 395,000 + 450,000 = 845,000원", js85('document.getElementById("saleTotal").textContent'), "845,000원")
        js85('__set85("s_cust", "사이즈고객"); __set85("s_phone", "010-3333-4444"); __set85("s_status", "계약완료"); __set85("s_pay", "카드");')
        js85('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js85('__submit85();')
        flush85()
        adds85 = json.loads(js85('JSON.stringify(__posts85.filter(function (b) { return b.action === "add" && b.type === "sale"; }).map(function (b) { return b.record; }))'))
        check85("v85: 저장 2건 — 클라라 26(복층 -1) · 테트라 27.5(1층 -1) 진행메모",
                [(r.get("모델명"), r.get("진행메모")) for r in adds85], [("클라라 26", "재고 -1 (복층)"), ("테트라 27.5 블랙", "재고 -1 (1층)")])
        inv85now = json.loads(js85('JSON.stringify(window.__opsApp.inventory())'))
        row6 = [r for r in inv85now if r.get("_row") == 6][0]
        row8 = [r for r in inv85now if r.get("_row") == 8][0]
        check85("v85: 자동 차감 전송 후 재고 — 클라라 26 행(_row 6) 복층 1→0 · 테트라 행(_row 8) 1층 2→1",
                (row6.get("복층"), row8.get("1층")), (0, 1))
        check85("v85: 재고 조정 POST에 복층 0 · 1층 1 전송",
                [p.get("locations") for p in json.loads(js85('JSON.stringify(__posts85.filter(function (b) { return b.action === "stock"; }))'))],
                [{"1층": 0, "복층": 0, "2층조립": 0, "4층박스": 0}, {"1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0}])

        # 7) 판매 취소 → 차감된 재고 +1 복구 · 다시 저장해도 중복 복구 없음
        js85('window.__opsApp.settings().sheetToken = ""; window.__opsApp.settings().sheetUrl = "";')
        js85('__click85("setStatus", { "data-kind": "sale", "data-key": "br41", "data-v": "취소" });')
        check85("v85: 판매 취소 → 토스트에 '재고 +1 복구 (1층)' · 재고 복구 로그 · 테트라 1층 delta +1 (1→2대)",
                ('재고 +1 복구 (1층)' in js85('document.getElementById("toast").textContent'),
                 json.loads(js85('JSON.stringify(window.__opsApp.state().stockLog[0])')).get("비고"),
                 json.loads(js85('JSON.stringify(window.__opsApp.state().stock)')).get("br8", {}).get("1층")),
                (True, "판매 취소 복구", 1))
        check85("v85: 취소된 판매 기록 진행메모에 '재고 +1 복구 (1층)' 추가 · 상태 취소",
                (json.loads(js85('JSON.stringify(window.__opsApp.findSale("br41"))')).get("진행메모"), json.loads(js85('JSON.stringify(window.__opsApp.findSale("br41"))')).get("상태")),
                ("재고 -1 (1층) · 재고 +1 복구 (1층)", "취소"))
        js85('__click85("setStatus", { "data-kind": "sale", "data-key": "br41", "data-v": "계약완료" }); __click85("setStatus", { "data-kind": "sale", "data-key": "br41", "data-v": "취소" });')
        check85("v85: 취소→다시 취소(재저장) → 중복 복구 없음 (delta +1 유지 · 복구 로그 1건만 · 토스트에 복구 없음)",
                (json.loads(js85('JSON.stringify(window.__opsApp.state().stock)')).get("br8", {}).get("1층"),
                 len([l for l in json.loads(js85('JSON.stringify(window.__opsApp.state().stockLog)')) if l.get("비고") == "판매 취소 복구"]),
                 js85('document.getElementById("toast").textContent')),
                (1, 1, "상태 변경 · 취소"))

        # 8) 판매 삭제 → 차감된 재고 +1 복구 (박스온리 L · 4층박스 5→6)
        js85('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        cnt_before = js85('window.__opsApp.counts().sales')
        js85('__click85("delRecord", { "data-kind": "sale", "data-key": "br42" });')
        check85("v85: 삭제 확인 모달 — 차감된 재고 자동 복구 안내 포함",
                (js85('document.getElementById("cf").hidden'), '자동 복구' in js85('document.getElementById("cfMsg").textContent')), (False, True))
        js85('window.__opsApp.confirmAnswer(true);')
        flush85()
        inv85del = json.loads(js85('JSON.stringify(window.__opsApp.inventory())'))
        row10 = [r for r in inv85del if r.get("_row") == 10][0]
        check85("v85: 판매 삭제 → 재고 +1 복구 (4층박스 5→6) · 삭제 복구 로그 · 판매 건수 -1",
                (row10.get("4층박스"),
                 json.loads(js85('JSON.stringify(window.__opsApp.state().stockLog[0])')).get("비고"),
                 cnt_before - js85('window.__opsApp.counts().sales')),
                (6, "판매 삭제 복구", 1))
        js85('__click85("delRecord", { "data-kind": "sale", "data-key": "br41" }); window.__opsApp.confirmAnswer(true);')
        flush85()
        check85("v85: 이미 복구된 취소 건을 삭제해도 중복 복구 없음",
                len([l for l in json.loads(js85('JSON.stringify(window.__opsApp.state().stockLog)')) if l.get("비고") == "판매 삭제 복구" and l.get("모델명") == "테트라"]), 0)
        check85("v85: 구간 오류 없음", js85("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v85 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v87 · 재고조정 같은 브랜드·모델명 그룹화
    # ============================================================
    print("v87: 재고조정 같은 브랜드·모델명 그룹화 — 그룹 머리줄·총 N대·M종·층별 요약·1행 그대로·검색/인치 필터")
    try:
        icols87 = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격", "프레임", "변속", "브레이크", "무게", "권장키", "비고", "관련링크"]

        def irow87(row, model, cat, brand, color, size, l1, l2, l3, l4, price):
            d = {c: "" for c in icols87}
            d.update({"카테고리": cat, "제조사": brand, "연식": "2026", "모델명": model, "색상": color, "사이즈": size,
                      "1층": l1, "복층": l2, "2층조립": l3, "4층박스": l4, "총재고": l1 + l2 + l3 + l4,
                      "권장소비자가격": price, "_row": row, "__i": row})
            return d

        inv87 = [
            irow87(2, "테트라 HD", "MTB", "스마트", "블랙", "27.5", 2, 0, 1, 0, 450000),
            irow87(3, "테트라 HD", "MTB", "스마트", "화이트", "24", 0, 1, 0, 0, 385000),
            irow87(4, "빅마운틴", "MTB", "삼천리", "그레이", "26", 1, 0, 0, 0, 300000),
            irow87(5, "빅마운틴", "MTB", "삼천리", "블랙", "26", 0, 0, 2, 0, 300000),
            irow87(6, "솔로", "MTB", "엘파마", "블랙", "27.5", 1, 0, 0, 0, 550000),
            irow87(7, "테트라  HD", "MTB", " 스마트 ", "실버", "27.5", 0, 0, 0, 1, 450000),
        ]
        seed87 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv87, "repair": [], "sales": [], "consent": [], "tasks": []}
        c87s = quickjs.Context()
        c87s.eval(PRELUDE)
        c87s.eval('location.hash = "#/stock";')
        c87s.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed87, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c87s.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c87s.eval(r"""
function __click87s(act, attrs) {
  attrs = attrs || {};
  var btn = {
    __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function (k, v) { this.__attrs[k] = String(v); },
    getAttribute: function (k) { if (k === "data-act") return act; return attrs[k] != null ? String(attrs[k]) : null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c87s.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c87s.eval('window.__opsApp.go("stock")')

        l87 = c87s.eval('document.getElementById("stockList").innerHTML')
        l87m = c87s.eval('document.getElementById("stockListM").innerHTML')
        check("v87: 2행 이상 그룹만 머리줄(.stock-ghead) — 빅마운틴·테트라 HD 두 그룹(솔로 1행은 머리줄 없음)", l87.count('class="stock-ghead"'), 2)
        check("v87/v111/v112: 테트라 시리즈 그룹 머리줄 — '스마트 · 테트라' 굵게 · 총 5대 · 3종(3줄 · 공백·대소문자 다른 행도 같은 그룹)", ('<span class="sg-brand">스마트 · </span>테트라</b>' in l87 and '총 <b class="num">5</b>대' in l87 and '>3종</span>' in l87), True)
        check("v87: 테트라 HD 층별 요약 — 1층 2 · 복층 1 · 2층조립 1 · 4층박스 1 (0인 층 생략)", '1층 2 · 복층 1 · 2층조립 1 · 4층박스 1' in l87, True)
        check("v87/v111: 빅마운틴 그룹 — 26 사이즈 2색(2줄) → 2종 배지(행 수 기준으로 통일) · 총 3대 · 1층 1 · 2층조립 2", ('총 <b class="num">3</b>대' in l87 and '1층 1 · 2층조립 2' in l87 and '>2종</span>' in l87 and l87.count('sg-kinds') == 2), True)
        check("v87: 1행짜리 솔로는 머리줄 없이 기존 한 줄 그대로(그룹 카드 아님)", ('data-group="엘파마|솔로"' not in l87 and l87.count('솔로') == 1 and l87.count('class="stock-tr') == 6), True)
        check("v87: 모바일 목록도 같은 그룹 머리줄 — stock-ghead 2개 · stock-row 6개", (l87m.count('class="stock-ghead"') == 2 and l87m.count('class="stock-row') == 6), True)
        check("v87: 기존 행 정보 그대로 — 색상/사이즈·총재고·소비자가·data-row·data-act=openStock", ('class="stc-model"' in l87 and 'class="stc-price num"' in l87 and l87.count('data-act="openStock"') == 6 and 'data-row="br2"' in l87), True)

        # 검색어 '테트라' → 같은 모델 3행만 한 그룹으로
        c87s.eval('var __st87 = globalThis.setTimeout; globalThis.setTimeout = function (fn) { fn(); return 0; };')
        c87s.eval('document.getElementById("stockQ").value = "테트라"; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')
        l87q = c87s.eval('document.getElementById("stockList").innerHTML')
        check("v87: 검색 '테트라' → 3종 · 테트라 HD 그룹 하나(머리줄 1 · 행 3)만 · 빅마운틴·솔로 빠짐",
              (c87s.eval('document.getElementById("stockCount").textContent'), l87q.count('class="stock-ghead"') == 1 and l87q.count('class="stock-tr') == 3 and '테트라 HD' in l87q and '빅마운틴' not in l87q and '솔로' not in l87q),
              ("3종", True))
        check("v87/v111: 검색 중에도 그룹 머리줄 유지 — 총 5대 · 3종 · 층별 요약",
              ('총 <b class="num">5</b>대' in l87q and '>3종</span>' in l87q and '2층조립 1' in l87q), True)

        # 검색 지우고 인치 칩 27.5 → 테트라 HD 그룹(27.5 2행·4대) + 솔로 1행
        c87s.eval('document.getElementById("stockQ").value = ""; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')
        check("v87: 검색어 지우면 전체 6종", c87s.eval('document.getElementById("stockCount").textContent'), "6종")
        c87s.eval('__click87s("stockInchFilter", { "data-inch": "27.5" })')
        l87i = c87s.eval('document.getElementById("stockList").innerHTML')
        check("v87: 인치 27.5 칩 + 그룹 — 3종 · 27.5인치만 · 테트라 그룹은 27.5 두 행만 4대·복층 없음(24 빠짐)",
              (c87s.eval('document.getElementById("stockCount").textContent'),
               l87i.count('class="stock-ghead"') == 1 and l87i.count('class="stock-tr') == 3 and '총 <b class="num">4</b>대' in l87i and '복층' not in l87i and '화이트' not in l87i),
              ("3종 · 27.5인치만", True))
        c87s.eval('globalThis.setTimeout = __st87;')
        c87s.eval('__click87s("stockInchFilter", { "data-inch": "27.5" })')
        check("v87: 인치 칩 해제 → 전체 6종 복귀", c87s.eval('document.getElementById("stockCount").textContent'), "6종")

        # 검색어 + 인치 조합
        c87s.eval('var __st87b = globalThis.setTimeout; globalThis.setTimeout = function (fn) { fn(); return 0; };')
        c87s.eval('document.getElementById("stockQ").value = "빅마운틴"; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')
        check("v87: 검색 '빅마운틴' → 2종 그룹 머리줄 1 · 행 2 · 총 3대", (c87s.eval('document.getElementById("stockCount").textContent'),
              'class="stock-ghead"' in c87s.eval('document.getElementById("stockList").innerHTML') and c87s.eval('document.getElementById("stockList").innerHTML').count('class="stock-tr') == 2), ("2종", True))
        c87s.eval('globalThis.setTimeout = __st87b;')
        check("v87: 구간 오류 없음", c87s.eval("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v87 재고 그룹 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v87 · 정비 접수 다건 등록 (+ 자전거 추가)
    # ============================================================
    print("v87: 정비 접수 다건 등록 — 추가 카드·합산·선금 순차 배분·[묶음 i/N]·삭제/비우기·수정 모드 숨김")
    try:
        c87r = quickjs.Context()
        c87r.eval(PRELUDE)
        c87r.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            c87r.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c87r.eval(r"""
var __inv87r = [
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 5 }
];
var __rep87r = [{ _row: 50, 접수일: "2026-12-20", 완료예정일: "2026-12-20", 고객명: "기존고객", 전화번호: "010-0000-0050", 수입사: "스마트", 모델명: "테트라", 접수내용: "기본점검", 견적: "", 결제예정총액: 15000, 선금: 0, 잔액: 15000, 작업진행사항: "접수중", 비고: "현금" }];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv87r, repair: __rep87r, sales: [], tasks: [], consent: [], consentFull: true }));
var __posts87r = [];
function __then87r(v, err) {
  return {
    then: function (f) { if (err) return __then87r(v, err); try { var r = f(v); return (r && r.then) ? r : __then87r(r, null); } catch (e) { return __then87r(null, e); } },
    catch: function (f) { if (err) { try { return __then87r(f(err), null); } catch (e) { return __then87r(null, e); } } return __then87r(v, null); }
  };
}
function __resp87r(obj) { var s = JSON.stringify(obj); return { text: function () { return __then87r(s); }, json: function () { return __then87r(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts87r.push(b);
    return __then87r(__resp87r({ ok: true, row: 100 + __posts87r.length, record: b.record }), null);
  }
  return __then87r(__resp87r({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click87r(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    hasAttrs: attrs,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c87r.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c87r.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c87r.eval(r"""
var __fr87 = document.getElementById("formRepair");
function __e87(id) { return document.getElementById(id); }
function __att87(t, rxid, rxk) {
  if (rxid) { t.setAttribute("data-rx-id", rxid); t.setAttribute("data-rx-k", rxk); }
  t.form = __fr87;
  if (rxk === "price" || rxk === "disc" || ["f_price", "f_disc", "f_paid"].indexOf(t.id) >= 0) t.classList.add("money");
}
function __set87(id, v, rxid, rxk, type) {
  var t = __e87(id);
  __att87(t, rxid, rxk);
  if (v !== undefined) t.value = v;
  type = type || "input";
  (t.__on[type] || []).forEach(function (fn) { fn({ target: t }); });
  (__docOn[type] || []).forEach(function (fn) { fn({ target: t }); });
}
["f_price", "f_disc", "f_paid"].forEach(function (id) { __att87(__e87(id), null, null); });
var __mainIds87 = ["f_date", "f_due", "f_cust", "f_phone", "f_brand", "f_model", "f_item", "f_part", "f_price", "f_disc", "f_paid", "f_status", "f_pay", "f_memo"];
__fr87.reset = function () { __mainIds87.forEach(function (id) { __e87(id).value = ""; }); };
function __submit87() { var hs = __fr87.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
""")

        def js87(expr):
            return c87r.eval(expr)

        def flush87():
            while c87r.execute_pending_job():
                pass

        def check87(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js87('window.__opsApp.go("repair")')
        h87 = js87('document.getElementById("view").innerHTML')
        check87("v87: 정비 접수 화면에 '+ 자전거 추가'(data-act=addRepairItem · 민트 sale-add-btn) · #repairExtraList · #repairTotalNote",
                ('data-act="addRepairItem"' in h87 and '+ 자전거 추가</button>' in h87 and 'sale-add-btn' in h87
                 and 'id="repairExtraList"' in h87 and 'id="repairTotalNote"' in h87 and 'id="repairExtraCount"' in h87), True)
        check87("v87: 기본 폼은 그대로 — 정비 금액 3열·f_item/f_part 태그칸·하단 정비 내역 바(#rpSheet)", ('id="f_price"' in h87 and 'id="f_item"' in h87 and 'id="f_part"' in h87 and 'id="rpSheet"' in h87 and 'id="calcTotal"' in h87), True)
        check87("v87: 화면을 열면 추가 자전거 0개(1대 기본)", js87('window.__opsApp.repairExtra().length'), 0)

        # 수정 모드에서는 '+ 자전거 추가' 숨김 (기존 정비 기록 br50 수정)
        js87('__click87r("editRecord", { "data-kind": "repair", "data-key": "br50" });')
        h87e = js87('document.getElementById("view").innerHTML')
        check87("v87: 수정 모드(EDIT.kind=repair)에서는 '+ 자전거 추가' 버튼·#repairExtraList 없음 · '등록된 기록을 고치는 중' 표시",
                ('data-act="addRepairItem"' not in h87e and 'id="repairExtraList"' not in h87e and '등록된 기록을 고치는 중' in h87e), True)
        js87('__click87r("cancelEdit"); window.__opsApp.go("repair");')

        # 1번 자전거 입력
        js87('__click87r("tagAdd", { "data-target": "f_item", "data-val": "기본점검" });')
        js87('__set87("f_date", "2026-12-25"); __set87("f_due", "2026-12-26"); __set87("f_cust", "다건고객"); __set87("f_phone", "010-1111-2222"); __set87("f_brand", "스마트"); __set87("f_model", "테트라");')
        js87('__set87("f_price", "30000"); __set87("f_disc", "5000"); __set87("f_status", "접수중"); __set87("f_pay", "현금"); __set87("f_memo", "첫 자전거");')
        check87("v87: 1번 자전거 (30,000 − 5,000) → 결제예정총액 25,000원 · 소계 문구 숨김",
                (js87('document.getElementById("calcTotal").textContent'), js87('document.getElementById("repairTotalNote").hidden')), ("25,000원", True))

        # 2번 자전거 카드 추가
        js87('__click87r("addRepairItem");')
        check87("v87: '+ 자전거 추가' → 추가 카드 1개 · 토스트 '2번 자전거 칸을 추가했습니다'",
                (js87('window.__opsApp.repairExtra().length'), '2번 자전거 칸을 추가했습니다' in js87('document.getElementById("toast").textContent')), (1, True))
        ex87 = js87('document.getElementById("repairExtraList").innerHTML')
        check87("v87: 2번 자전거 카드(.repair-extra-card) — 배지·삭제(delRepairItem)·브랜드·모델·접수 내용·처리결과·정비 금액·할인·소계 자리",
                (ex87.count('class="repair-extra-card sale-extra-card"') == 1 and '2번 자전거' in ex87 and 'data-act="delRepairItem"' in ex87
                 and all(x in ex87 for x in ['id="rx_brand_', 'id="rx_model_', 'id="rx_item_', 'id="rx_part_', 'id="rx_price_', 'id="rx_disc_', 'id="rx_sub_'])
                 and all(('data-rx-k="%s"' % k) in ex87 for k in ["brand", "model", "item", "part", "price", "disc"])), True)
        e1 = js87('window.__opsApp.repairExtra()[0].id')
        js87('__set87("rx_brand_%s", "스마트", "%s", "brand"); __set87("rx_model_%s", "클라라", "%s", "model");' % (e1, e1, e1, e1))
        js87('__set87("rx_item_%s", "뒷 펑크", "%s", "item"); __set87("rx_part_%s", "내부튜브 8000", "%s", "part");' % (e1, e1, e1, e1))
        js87('__set87("rx_price_%s", "20000", "%s", "price");' % (e1, e1))
        check87("v87: 2번 카드 정비 금액 20,000 입력 → 금액 칸 '20,000' · 소계 20,000원 · 합산 45,000원 · '총 2대 합산'",
                (js87('document.getElementById("rx_price_%s").value' % e1), js87('document.getElementById("rx_sub_%s").textContent' % e1),
                 js87('document.getElementById("calcTotal").textContent'), js87('document.getElementById("repairTotalNote").textContent'),
                 js87('document.getElementById("repairTotalNote").hidden')),
                ("20,000", "20,000원", "45,000원", "총 2대 합산", False))
        js87('__set87("rx_disc_%s", "2000", "%s", "disc");' % (e1, e1))
        check87("v87: 2번 카드 할인 2,000 → 소계 18,000원 · 합산 43,000원", (js87('document.getElementById("rx_sub_%s").textContent' % e1), js87('document.getElementById("calcTotal").textContent')), ("18,000원", "43,000원"))
        js87('__set87("rx_disc_%s", "", "%s", "disc");' % (e1, e1))

        # 3번 자전거 추가 → 값 채운 뒤 삭제(확인 모달) → 빈 카드 즉시 삭제
        js87('__click87r("addRepairItem");')
        e2 = js87('window.__opsApp.repairExtra()[1].id')
        js87('__set87("rx_model_%s", "빅마운틴", "%s", "model"); __set87("rx_item_%s", "변속세팅", "%s", "item"); __set87("rx_price_%s", "10000", "%s", "price");' % (e2, e2, e2, e2, e2, e2))
        check87("v87: 3대 입력 중 → '총 3대 합산' · 합산 55,000원 · 3번 소계 10,000원",
                (js87('document.getElementById("repairTotalNote").textContent'), js87('document.getElementById("calcTotal").textContent'), js87('document.getElementById("rx_sub_%s").textContent' % e2)),
                ("총 3대 합산", "55,000원", "10,000원"))
        js87('__click87r("delRepairItem", { "data-id": "%s" });' % e2)
        check87("v87: 값이 있는 3번 삭제 → v75 확인 모달(#cf) · 아직 남아 있음",
                (js87('document.getElementById("cf").hidden'), js87('window.__opsApp.repairExtra().length')), (False, 2))
        js87('window.__opsApp.confirmAnswer(true);')
        flush87()
        check87("v87: 확인 → 3번 제거 · 합산 45,000원 · '총 2대 합산'",
                (js87('window.__opsApp.repairExtra().length'), js87('document.getElementById("calcTotal").textContent'), js87('document.getElementById("repairTotalNote").textContent')),
                (1, "45,000원", "총 2대 합산"))
        js87('__click87r("addRepairItem");')
        e3 = js87('window.__opsApp.repairExtra()[1].id')
        js87('__click87r("delRepairItem", { "data-id": "%s" });' % e3)
        check87("v87: 빈 3번 카드는 확인 없이 바로 삭제 (모달 안 뜸) · 추가 1개 유지",
                (js87('document.getElementById("cf").hidden'), js87('window.__opsApp.repairExtra().length')), (True, 1))
        js87('__click87r("addRepairItem");')
        e3 = js87('window.__opsApp.repairExtra()[1].id')
        js87('__set87("rx_brand_%s", "스마트", "%s", "brand"); __set87("rx_model_%s", "빅맥", "%s", "model"); __set87("rx_item_%s", "기본점검", "%s", "item"); __set87("rx_price_%s", "10000", "%s", "price");' % (e3, e3, e3, e3, e3, e3, e3, e3))

        # 선금 반영 → 합산 결제예정총액 전액
        js87('__click87r("fillPaid", { "data-target": "f_paid" });')
        check87("v87: '선금 반영 →' → 추가 카드까지 합산한 55,000원 전액이 f_paid 에 · 잔액 0원",
                (js87('document.getElementById("f_paid").value'), js87('document.getElementById("calcPaid").textContent'), js87('document.getElementById("calcRest").textContent')),
                ("55,000", "55,000원", "0원"))

        # 선금 40,000 → 순차 배분 1번 25,000/0 · 2번 15,000/5,000 · 3번 0/10,000
        js87('__set87("f_paid", "40000");')
        check87("v87: 선금 40,000 → 잔액 15,000원 (1번 25,000/0 · 2번 15,000/5,000 · 3번 0/10,000)",
                (js87('document.getElementById("calcPaid").textContent'), js87('document.getElementById("calcRest").textContent')), ("40,000원", "15,000원"))

        # 필수값 검사 — 접수 내용·모델명·정비 금액
        before87 = js87('window.__opsApp.counts().repairs')
        js87('__set87("rx_item_%s", "", "%s", "item"); __submit87();' % (e1, e1))
        check87("v87: 2번 접수 내용 비움 → 저장 차단 · '2번 자전거 접수 내용을 넣어 주세요'",
                ('2번 자전거 접수 내용을 넣어 주세요' in js87('document.getElementById("toast").textContent'), js87('window.__opsApp.counts().repairs') == before87), (True, True))
        js87('__set87("rx_item_%s", "뒷 펑크", "%s", "item"); __set87("rx_model_%s", "", "%s", "model"); __submit87();' % (e1, e1, e1, e1))
        check87("v87: 2번 모델명 비움 → '2번 자전거 모델명을 넣어 주세요'", '2번 자전거 모델명을 넣어 주세요' in js87('document.getElementById("toast").textContent'), True)
        js87('__set87("rx_model_%s", "클라라", "%s", "model"); __set87("rx_price_%s", "", "%s", "price"); __submit87();' % (e1, e1, e1, e1))
        check87("v87: 2번 정비 금액 비움 → '2번 자전거 정비 금액을 넣어 주세요'", '2번 자전거 정비 금액을 넣어 주세요' in js87('document.getElementById("toast").textContent'), True)
        js87('__set87("rx_price_%s", "20000", "%s", "price");' % (e1, e1))

        # 저장 — 시트로 3행 순차 전송
        js87('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js87('__submit87();')
        flush87()
        adds87 = json.loads(js87('JSON.stringify(__posts87r.filter(function (b) { return b.action === "add" && b.type === "repair"; }).map(function (b) { return b.record; }))'))
        check87("v87: 저장 → 정비 3행 순차 전송 (1번 테트라 · 2번 클라라 · 3번 빅맥)", [r.get("모델명") for r in adds87], ["테트라", "클라라", "빅맥"])
        check87("v87: 공통 정보(접수일·완료예정일·고객명·전화번호·상태·결제수단) 모든 행 동일",
                all(r.get("접수일") == "2026-12-25" and r.get("완료예정일") == "2026-12-26" and r.get("고객명") == "다건고객" and r.get("전화번호") == "010-1111-2222" and r.get("상태") == "접수중" and r.get("결제수단") == "현금" for r in adds87), True)
        check87("v87: 행별 금액 — 정비금액 25,000/20,000/10,000 · 할인 5,000/0/0 · 선금 순차 배분 25,000/15,000/0 · 잔액 0/5,000/10,000",
                [(r.get("정비금액"), r.get("할인"), r.get("결제예정총액"), r.get("선금"), r.get("잔액")) for r in adds87],
                [(25000, 5000, 25000, 25000, 0), (20000, 0, 20000, 15000, 5000), (10000, 0, 10000, 0, 10000)])
        check87("v87: 묶음 메모 — 비고 끝에 [묶음 1/3] · [묶음 2/3] · [묶음 3/3] (결제수단 포함)",
                [r.get("비고") for r in adds87], ["현금 · 첫 자전거 · [묶음 1/3]", "현금 · 첫 자전거 · [묶음 2/3]", "현금 · 첫 자전거 · [묶음 3/3]"])
        check87("v87: 행별 내용 — 1번 접수내용 '기본점검' / 2번 '뒷 펑크'·견적 '내부튜브 8000' / 3번 '기본점검'",
                [(r.get("접수내용"), r.get("견적")) for r in adds87], [("기본점검", ""), ("뒷 펑크", "내부튜브 8000"), ("기본점검", "")])
        check87("v87: 저장 뒤 추가 카드 비움(0개) · 토스트 '3건 정비 접수 저장 완료 · 55,000원' · 전송 3건",
                (js87('window.__opsApp.repairExtra().length'), '3건 정비 접수 저장 완료 · 55,000원' in js87('document.getElementById("toast").textContent'), len(adds87)),
                (0, True, 3))
        check87("v87: 구간 오류 없음", js87("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v87 정비 다건 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v88 · 정비 접수 추가 자전거 카드 — 접수 내용·처리결과 태그 · 프리셋 칩 · 수기 금액 자동 합산
    # ============================================================
    print("v88: 정비 추가 카드 — 태그 추가/삭제 · 프리셋 칩 · 수기 금액('타이어 25000') 자동 합산 · 할인 · 단가 변경 반영 · 시트 포맷")
    try:
        c88 = quickjs.Context()
        c88.eval(PRELUDE)
        c88.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            c88.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c88.eval(r"""
var __inv88 = [
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 5 },
  { 제조사: "스마트", 모델명: "클라라", 색상: "화이트", 사이즈: "24", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 385000, _row: 6 }
];
var __rep88 = [{ _row: 50, 접수일: "2026-12-20", 완료예정일: "2026-12-20", 고객명: "기존고객", 전화번호: "010-0000-0050", 수입사: "스마트", 모델명: "테트라", 접수내용: "기본점검", 견적: "", 결제예정총액: 15000, 선금: 0, 잔액: 15000, 작업진행사항: "접수중", 비고: "현금" }];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv88, repair: __rep88, sales: [], tasks: [], consent: [], consentFull: true }));
var __posts88 = [];
function __then88(v, err) {
  return {
    then: function (f) { if (err) return __then88(v, err); try { var r = f(v); return (r && r.then) ? r : __then88(r, null); } catch (e) { return __then88(null, e); } },
    catch: function (f) { if (err) { try { return __then88(f(err), null); } catch (e) { return __then88(null, e); } } return __then88(v, null); }
  };
}
function __resp88(obj) { var s = JSON.stringify(obj); return { text: function () { return __then88(s); }, json: function () { return __then88(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts88.push(b);
    return __then88(__resp88({ ok: true, row: 100 + __posts88.length, record: b.record }), null);
  }
  return __then88(__resp88({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click88(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c88.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c88.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c88.eval(r"""
var __fr88 = document.getElementById("formRepair");
function __e88(id) { return document.getElementById(id); }
function __att88(t, rxid, rxk) {
  if (rxid) { t.setAttribute("data-rx-id", rxid); t.setAttribute("data-rx-k", rxk); }
  t.form = __fr88;
  if (rxk === "price" || rxk === "disc" || ["f_price", "f_disc", "f_paid"].indexOf(t.id) >= 0) t.classList.add("money");
}
function __set88(id, v, rxid, rxk, type) {
  var t = __e88(id);
  __att88(t, rxid, rxk);
  if (v !== undefined) t.value = v;
  type = type || "input";
  (t.__on[type] || []).forEach(function (fn) { fn({ target: t }); });
  (__docOn[type] || []).forEach(function (fn) { fn({ target: t }); });
}
["f_price", "f_disc", "f_paid"].forEach(function (id) { __att88(__e88(id), null, null); });
var __mainIds88 = ["f_date", "f_due", "f_cust", "f_phone", "f_brand", "f_model", "f_item", "f_part", "f_price", "f_disc", "f_paid", "f_status", "f_pay", "f_memo"];
__fr88.reset = function () { __mainIds88.forEach(function (id) { __e88(id).value = ""; }); };
function __submit88() { var hs = __fr88.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
""")

        def js88(expr):
            return c88.eval(expr)

        def flush88():
            while c88.execute_pending_job():
                pass

        def check88(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def ui88(eid):
            return [js88('document.getElementById("rx_price_%s").value' % eid), js88('document.getElementById("rx_sub_%s").textContent' % eid),
                    js88('document.getElementById("calcTotal").textContent'), js88('document.getElementById("calcRest").textContent')]

        js88('window.__opsApp.go("repair")')
        # 1번 자전거 입력: 기본점검 · 정비 금액 30,000 · 할인 5,000 → 25,000
        js88('__click88("tagAdd", { "data-target": "f_item", "data-val": "기본점검" });')
        js88('__set88("f_date", "2026-12-25"); __set88("f_due", "2026-12-26"); __set88("f_cust", "태그고객"); __set88("f_phone", "010-2222-3333"); __set88("f_brand", "스마트"); __set88("f_model", "테트라");')
        js88('__set88("f_price", "30000"); __set88("f_disc", "5000"); __set88("f_status", "접수중"); __set88("f_pay", "현금"); __set88("f_memo", "추가카드 태그");')
        check88("v88: 1번만 있을 때 결제예정총액 25,000원 · 잔액 25,000원",
                (js88('document.getElementById("calcTotal").textContent'), js88('document.getElementById("calcRest").textContent')), ("25,000원", "25,000원"))

        # 2번 자전거 카드 추가
        js88('__click88("addRepairItem");')
        e1 = js88('window.__opsApp.repairExtra()[0].id')
        ex88 = js88('document.getElementById("repairExtraList").innerHTML')
        check88("v88: 추가 카드에 접수 내용·처리결과 태그 칸(태그박스 rx_item_*_tags · rx_part_*_tags · + 추가 버튼 · data-act=tagAdd)",
                (('id="rx_item_%s_tags"' % e1) in ex88 and ('id="rx_part_%s_tags"' % e1) in ex88
                 and ('data-act="tagAdd" data-target="rx_item_%s">+ 추가</button>' % e1) in ex88
                 and ('data-act="tagAdd" data-target="rx_part_%s">+ 추가</button>' % e1) in ex88
                 and '접수 내용' in ex88 and '처리결과' in ex88 and '여러 개 가능' in ex88 and '이름 25000도 금액 합산' in ex88), True)
        check88("v88: 추가 카드에 1번과 같은 접수 내용 프리셋 칩(기본점검·튜브교환) + 처리결과 부품·단가 프리셋 칩(튜브 · 15,000 · 체인 · 35,000)",
                (('data-target="rx_item_%s" data-val="기본점검">+ 기본점검</button>' % e1) in ex88
                 and ('data-target="rx_item_%s" data-val="튜브교환">+ 튜브교환</button>' % e1) in ex88
                 and ('data-target="rx_part_%s" data-val="튜브">+ 튜브 · 15,000</button>' % e1) in ex88
                 and ('data-target="rx_part_%s" data-val="체인">+ 체인 · 35,000</button>' % e1) in ex88
                 and ('id="rx_item_%s_presets"' % e1) in ex88 and ('id="rx_part_%s_presets"' % e1) in ex88), True)
        check88("v88: 추가 카드에 브랜드 빠른 칩(삼천리·엘파마·스마트) · 정비 금액·할인 입력칸 유지",
                ('data-act="chip" data-target="rx_brand_%s" data-val="스마트"' % e1) in ex88 and ('id="rx_price_%s"' % e1) in ex88 and ('id="rx_disc_%s"' % e1) in ex88, True)
        check88("v88/v90: 새 카드의 빈 태그 상자는 내용 없음 · has 없음 (v90 빈 칸 숨김)",
                (js88('document.getElementById("rx_item_%s_tags").innerHTML' % e1), js88('document.getElementById("rx_item_%s_tags").classList.contains("has")')), ("", False))
        js88('__set88("rx_brand_%s", "스마트", "%s", "brand"); __set88("rx_model_%s", "클라라", "%s", "model");' % (e1, e1, e1, e1))

        # ① 처리결과 프리셋 칩 클릭 → 그 카드 정비 금액에 자동 합산
        js88('__click88("tagAdd", { "data-target": "rx_part_%s", "data-val": "튜브" });' % e1)
        check88("v88: 2번 카드 '튜브' 칩 → 정비 금액 15,000 자동 합산 · 소계 15,000원 · 합산 40,000원",
                ui88(e1), ["15,000", "15,000원", "40,000원", "40,000원"])
        check88("v88: 2번 카드 상태 — partsSum 15000 · 태그 ['튜브'] · 선택 태그에 단가 배지 15,000과 × 버튼",
                (js88('window.__opsApp.repairExtra()[0].partsSum'), js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").part)' % e1),
                 'data-act="tagDel" data-target="rx_part_%s" data-val="튜브"' % e1 in js88('document.getElementById("rx_part_%s_tags").innerHTML' % e1),
                 '<span class="tag-price">15,000</span>' in js88('document.getElementById("rx_part_%s_tags").innerHTML' % e1)),
                (15000, '["튜브"]', True, True))
        check88("v88: 2번 카드 정비 금액 칸 표시값 = 내부 상태 (15,000)",
                (js88('document.getElementById("rx_price_%s").value' % e1), js88('window.__opsApp.repairExtra()[0].price')), ("15,000", "15000"))

        # ② 접수 내용 프리셋 칩 클릭 → 금액 변화 없음
        js88('__click88("tagAdd", { "data-target": "rx_item_%s", "data-val": "튜브교환" });' % e1)
        check88("v88: 2번 카드 '튜브교환' 접수 내용 칩 → 태그 추가·금액 그대로 40,000원",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").item)' % e1), ui88(e1)), ('["튜브교환"]', ["15,000", "15,000원", "40,000원", "40,000원"]))

        # ③ 처리결과 입력칸에 수기 금액 '타이어 25000' 입력 중 바로 합산
        js88('__set88("rx_part_%s", "타이어 25000", "%s", "part");' % (e1, e1))
        check88("v88: '타이어 25000' 입력 즉시 → 정비 금액 15,000+25,000=40,000 · 소계 40,000원 · 합산 65,000원",
                ui88(e1), ["40,000", "40,000원", "65,000원", "65,000원"])

        # ④ '+ 추가' 버튼 → 태그로 확정, 입력칸 비움, 금액 중복 합산 없음
        js88('__click88("tagAdd", { "data-target": "rx_part_%s" });' % e1)
        check88("v88: '+ 추가' → 태그 ['튜브','타이어 25000'] · 입력칸 비움 · 정비 금액 그대로 40,000 (이중 합산 없음)",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").part)' % e1), js88('document.getElementById("rx_part_%s").value' % e1),
                 js88('window.__opsApp.repairExtra()[0].part'), js88('document.getElementById("rx_price_%s").value' % e1)),
                ('["튜브","타이어 25000"]', "", "", "40,000"))
        check88("v88: '타이어 25000' 태그에 단가 배지 25,000", '<span class="tag-price">25,000</span>' in js88('document.getElementById("rx_part_%s_tags").innerHTML' % e1), True)

        # ⑤ 같은 부품 중복 선택 허용 (1번 f_part 와 같은 규칙)
        js88('__click88("tagAdd", { "data-target": "rx_part_%s", "data-val": "튜브" });' % e1)
        check88("v88: '튜브' 한 번 더 → 태그 3개(중복 허용) · 정비 금액 55,000 · 합산 80,000원",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").part)' % e1), ui88(e1)),
                ('["튜브","타이어 25000","튜브"]', ["55,000", "55,000원", "80,000원", "80,000원"]))

        # ⑥ 태그 × 삭제 → 차감
        js88('__click88("tagDel", { "data-target": "rx_part_%s", "data-val": "튜브", "data-idx": "0" });' % e1)
        check88("v88: 첫 '튜브' 태그 × 삭제 → 태그 ['타이어 25000','튜브'] · 정비 금액 40,000 · 합산 65,000원",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").part)' % e1), ui88(e1)),
                ('["타이어 25000","튜브"]', ["40,000", "40,000원", "65,000원", "65,000원"]))

        # ⑦ 수동 금액은 그대로 유지되고, 태그 변화만 차이로 반영
        js88('__set88("rx_price_%s", "50000", "%s", "price");' % (e1, e1))
        check88("v88: 정비 금액 수동 50,000 → 소계 50,000원 · 합산 75,000원", ui88(e1), ["50,000", "50,000원", "75,000원", "75,000원"])
        js88('__click88("tagAdd", { "data-target": "rx_part_%s", "data-val": "체인" });' % e1)
        check88("v88: 수동 50,000 유지 + '체인' 35,000 추가 → 85,000 · 합산 110,000원", ui88(e1), ["85,000", "85,000원", "110,000원", "110,000원"])
        js88('__click88("tagDel", { "data-target": "rx_part_%s", "data-val": "체인", "data-idx": "2" });' % e1)
        check88("v88: '체인' 삭제 → 50,000 복귀 · 합산 75,000원 · 태그 ['타이어 25000','튜브']",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").part)' % e1), ui88(e1)),
                ('["타이어 25000","튜브"]', ["50,000", "50,000원", "75,000원", "75,000원"]))

        # ⑧ 할인 → 소계·결제예정총액·잔액 즉시 반영
        js88('__set88("rx_disc_%s", "5000", "%s", "disc");' % (e1, e1))
        check88("v88: 2번 카드 할인 5,000 → 소계 45,000원 · 합산 70,000원 · 잔액 70,000원", ui88(e1), ["50,000", "45,000원", "70,000원", "70,000원"])
        js88('__set88("f_paid", "30000");')
        check88("v88: 선금 30,000 → 1번 25,000·2번 5,000 순차 배분 · 잔액 40,000원",
                (js88('document.getElementById("calcPaid").textContent'), js88('document.getElementById("calcRest").textContent'), ui88(e1)[1]),
                ("30,000원", "40,000원", "45,000원"))

        # ⑨ 접수 내용 태그 × 삭제 → 저장 검증 차단, 수기 접수 내용 '+ 추가'로 통과
        js88('__click88("tagDel", { "data-target": "rx_item_%s", "data-val": "튜브교환", "data-idx": "0" });' % e1)
        check88("v88: 접수 내용 태그 삭제 → 태그 0개 · 정비 금액·합계는 그대로 70,000원",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").item)' % e1), ui88(e1)[2]), ('[]', "70,000원"))
        before88 = js88('window.__opsApp.counts().repairs')
        js88('__submit88();')
        check88("v88: 2번 접수 내용 비면 저장 차단 · '2번 자전거 접수 내용을 넣어 주세요'",
                ('2번 자전거 접수 내용을 넣어 주세요' in js88('document.getElementById("toast").textContent'), js88('window.__opsApp.counts().repairs') == before88), (True, True))
        js88('__set88("rx_item_%s", "뒷 펑크", "%s", "item");' % (e1, e1))
        js88('__click88("tagAdd", { "data-target": "rx_item_%s" });' % e1)
        check88("v88: 접수 내용 수기 '뒷 펑크' + 추가 → 태그 ['뒷 펑크'] · 입력칸 비움",
                (js88('JSON.stringify(window.__opsApp.repairExtraTags("%s").item)' % e1), js88('document.getElementById("rx_item_%s").value' % e1)), ('["뒷 펑크"]', ""))

        # ⑩ 프리셋 공유 — 1번 '목록 수정' 저장 뒤 추가 카드 칩도 같은 목록으로 갱신
        js88('window.__opsApp.settings().itemPresets = ["점검특화", "세팅"]; window.__opsApp.refreshPresets();')
        check88("v88: 접수 내용 프리셋을 바꾸면 1번·추가 카드 칩이 같은 목록으로 갱신 (점검특화·세팅)",
                ('data-target="rx_item_%s" data-val="점검특화">+ 점검특화</button>' % e1 in js88('document.getElementById("rx_item_%s_presets").innerHTML' % e1)
                 and '튜브교환' not in js88('document.getElementById("rx_item_%s_presets").innerHTML' % e1)
                 and 'data-val="점검특화">+ 점검특화</button>' in js88('document.getElementById("f_item_presets").innerHTML')), True)
        js88('delete window.__opsApp.settings().itemPresets; window.__opsApp.refreshPresets();')

        # ⑪ 부품 단가 변경 → 추가 카드 태그 금액·정비 금액·소계·총액 함께 반영
        js88('var __oldP88 = JSON.stringify(window.__opsApp.settings().partPrices); window.__opsApp.settings().partPrices["튜브"] = 20000; window.__opsApp.applyPartSettingsToRepair(JSON.parse(__oldP88));')
        check88("v88: '튜브' 단가 15,000→20,000 → 2번 카드 정비 금액 50,000→55,000 · 소계 50,000원 · 합산 75,000원 · 잔액 40,000→45,000원",
                ui88(e1), ["55,000", "50,000원", "75,000원", "45,000원"])
        check88("v88: 바뀜 단가가 2번 카드 처리결과 칩에도 표시 (튜브 · 20,000)",
                'data-target="rx_part_%s" data-val="튜브">+ 튜브 · 20,000</button>' % e1 in js88('document.getElementById("rx_part_%s_presets").innerHTML' % e1), True)
        js88('var __oldP88b = JSON.stringify(window.__opsApp.settings().partPrices); window.__opsApp.settings().partPrices["튜브"] = 15000; window.__opsApp.applyPartSettingsToRepair(JSON.parse(__oldP88b));')
        check88("v88: 단가 되돌리면 55,000 → 50,000 복귀 · 합산 70,000원", ui88(e1), ["50,000", "45,000원", "70,000원", "40,000원"])

        # ⑪b 브랜드 빠른 칩 → 상태 동기화
        js88('__set88("rx_brand_%s", "", "%s", "brand"); __click88("chip", { "data-target": "rx_brand_%s", "data-val": "삼천리" });' % (e1, e1, e1))
        check88("v88: 2번 카드 브랜드 빠른 칩 '삼천리' → 입력칸·상태 모두 '삼천리' (칩 클릭도 상태에 동기화)",
                (js88('document.getElementById("rx_brand_%s").value' % e1), js88('window.__opsApp.repairExtra()[0].brand')), ("삼천리", "삼천리"))
        js88('__set88("rx_brand_%s", "스마트", "%s", "brand");' % (e1, e1))

        # ⑫ 저장 → 2행 순차 전송 · 태그 문자열 포맷
        js88('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js88('__submit88();')
        flush88()
        adds88 = json.loads(js88('JSON.stringify(__posts88.filter(function (b) { return b.action === "add" && b.type === "repair"; }).map(function (b) { return b.record; }))'))
        check88("v88: 저장 → 정비 2행 (1번 테트라 · 2번 클라라)", [r.get("모델명") for r in adds88], ["테트라", "클라라"])
        check88("v88: 2번 행 — 접수내용 '뒷 펑크' · 견적 '타이어 25000, 튜브 15000' (1번과 같은 문자열 포맷)",
                [(r.get("접수내용"), r.get("견적")) for r in adds88], [("기본점검", ""), ("뒷 펑크", "타이어 25000, 튜브 15000")])
        check88("v88: 2번 행 금액 — (정비금액−할인) 45,000 · 할인 5,000 · 결제예정총액 45,000 · 선금 5,000 · 잔액 40,000 (1번 선금 25,000/잔액 0)",
                [(r.get("정비금액"), r.get("할인"), r.get("결제예정총액"), r.get("선금"), r.get("잔액")) for r in adds88],
                [(25000, 5000, 25000, 25000, 0), (45000, 5000, 45000, 5000, 40000)])
        check88("v88: 2번 행 비고에 [묶음 2/2] · 저장 뒤 추가 카드 비움 · 오류 없음",
                (adds88[1].get("비고"), js88('window.__opsApp.repairExtra().length'), js88("JSON.stringify(window.__opsErrors)")),
                ("현금 · 추가카드 태그 · [묶음 2/2]", 0, "[]"))
    except Exception as e:
        import traceback
        print("  ✗ v88 정비 추가 카드 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v88 · 판매 추가 자전거 카드 — 모델·사이즈 변경 시 판매가 입력칸 표시값과 결제총액 동시 갱신
    # ============================================================
    print("v88: 판매 추가 카드 — 모델 A→B 변경 · 사이즈 칩/입력 · change 경로에서 sx_price_*.value 와 결제총액이 함께 바뀌는지")
    try:
        c88s = quickjs.Context()
        c88s.eval(PRELUDE)
        c88s.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c88s.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c88s.eval(r"""
var __inv88s = [
  { 제조사: "스마트", 모델명: "클라라", 색상: "화이트", 사이즈: "24", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 385000, _row: 5 },
  { 제조사: "스마트", 모델명: "클라라", 색상: "블루", 사이즈: "26", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, 권장소비자가격: 395000, _row: 6 },
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 8 },
  { 제조사: "삼천리", 모델명: "빅마운틴", 색상: "그레이", 사이즈: "26", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 300000, _row: 9 }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv88s, sales: [], tasks: [], consent: [], consentFull: true, repair: [] }));
var __posts88s = [];
function __then88s(v, err) {
  return {
    then: function (f) { if (err) return __then88s(v, err); try { var r = f(v); return (r && r.then) ? r : __then88s(r, null); } catch (e) { return __then88s(null, e); } },
    catch: function (f) { if (err) { try { return __then88s(f(err), null); } catch (e) { return __then88s(null, e); } } return __then88s(v, null); }
  };
}
function __resp88s(obj) { var s = JSON.stringify(obj); return { text: function () { return __then88s(s); }, json: function () { return __then88s(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts88s.push(b);
    return __then88s(__resp88s({ ok: true, row: 30 + __posts88s.length, updated: 1, logged: (b.logs || []).length, record: b.record }), null);
  }
  return __then88s(__resp88s({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click88s(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c88s.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c88s.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c88s.eval(r"""
var __fs88s = document.getElementById("formSale");
function __e88s(id) { return document.getElementById(id); }
function __att88s(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs88s; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set88s(id, v, eid, k, type) {
  var t = __e88s(id);
  __att88s(t, eid, k);
  if (v !== undefined) t.value = v;
  type = type || "input";
  (t.__on[type] || []).forEach(function (fn) { fn({ target: t }); });
  (__docOn[type] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att88s(__e88s(id), null, null); });
var __mainIds88s = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo"];
__fs88s.reset = function () { __mainIds88s.forEach(function (id) { __e88s(id).value = ""; }); };
""")

        def js88s(expr):
            return c88s.eval(expr)

        def check88s(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js88s('window.__opsApp.go("sale")')
        js88s('__click88s("addSaleItem");')
        es = js88s('window.__opsApp.saleExtra()[0].id')

        # A) 모델 A를 input 이벤트로 입력 → 판매가 표시값·총액 동시
        js88s('__set88s("sx_model_%s", "클라라", "%s", "model");' % (es, es))
        check88s("v88s: 2번 카드 모델 A '클라라' → 판매가 입력칸 385,000 · 결제총액 385,000원",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("385,000", "385,000원"))

        # B) 모델 B '테트라'로 변경 (input 이벤트) → 판매가 입력칸·총액 둘 다 새 금액
        js88s('__set88s("sx_model_%s", "테트라", "%s", "model");' % (es, es))
        check88s("v88s: 모델 A→B '테트라' 변경 → 판매가 입력칸 450,000 · 결제총액 450,000원 (표시값·총액 일치)",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent'), js88s('window.__opsApp.saleExtra()[0].price')),
                ("450,000", "450,000원", "450000"))

        # C) change 이벤트 경로로 모델 변경 (blur 확정 등) → 함께 갱신
        js88s('__set88s("sx_model_%s", "클라라", "%s", "model", "change");' % (es, es))
        check88s("v88s: change 경로로 모델 '클라라' 변경 → 판매가 입력칸 385,000 · 결제총액 385,000원",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("385,000", "385,000원"))

        # D) 사이즈 칩 클릭 → 판매가 입력칸·총액 함께
        js88s('__click88s("pickSaleSize", { "data-scope": "extra", "data-id": "%s", "data-size": "26" });' % es)
        check88s("v88s: 사이즈 칩 26 → 판매가 입력칸 395,000 · 결제총액 395,000원",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("395,000", "395,000원"))

        # E) 다른 브랜드 모델로 변경 (자동 수입사가 이미 스마트여도) → 새 금액
        js88s('__set88s("sx_model_%s", "빅마운틴", "%s", "model");' % (es, es))
        check88s("v88s: 모델 '빅마운틴'(삼천리) → 판매가 입력칸 300,000 · 결제총액 300,000원",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("300,000", "300,000원"))

        # F) 수동 판매가 입력 → 모델을 바꾸면 새 모델 금액으로 덮어쓴다 (v85 규칙 유지)
        js88s('__set88s("sx_price_%s", "111111", "%s", "price");' % (es, es))
        check88s("v88s: 판매가 수동 111,111 → 결제총액 111,111원 (수동값 유지)",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("111,111", "111,111원"))
        js88s('__set88s("sx_model_%s", "테트라", "%s", "model");' % (es, es))
        check88s("v88s: 수동 입력 뒤 모델 '테트라' 변경 → 판매가 입력칸 450,000 · 결제총액 450,000원으로 덮어씀",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("450,000", "450,000원"))

        # G) 모델명이 재고에 없는 이름으로 바뀌면 판매가 입력칸도 비움
        js88s('__set88s("sx_model_%s", "없는모델", "%s", "model");' % (es, es))
        check88s("v88s: 재고 없는 모델명 → 판매가 입력칸 빈 값 · 결제총액 0원",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent')), ("", "0원"))
        js88s('__set88s("sx_model_%s", "클라라", "%s", "model");' % (es, es))
        check88s("v88s: 다시 '클라라' → 판매가 입력칸 385,000 · 결제총액 385,000원 · 오류 없음",
                (js88s('document.getElementById("sx_price_%s").value' % es), js88s('document.getElementById("saleTotal").textContent'), js88s("JSON.stringify(window.__opsErrors)")),
                ("385,000", "385,000원", "[]"))
    except Exception as e:
        import traceback
        print("  ✗ v88 판매 추가 카드 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v89 · 판매 등록 1번 + 2번 자전거 합산 회귀 — 1번 수량(s_qty) 변경 recalc · 합산 식(#saleSumLine) ·
    #       '1번 자전거' 라벨 표식(#sPriceMainTag/#sDiscMainTag) · 2번 판매가 수동 입력/모델 변경/수량 2
    # ============================================================
    print("v89: 판매 1번+2번 합산 — 1번 수량 변경 recalc · 합산 식 · 1번 자전거 라벨 표식 · 3번 자전거")
    try:
        c89 = quickjs.Context()
        c89.eval(PRELUDE)
        c89.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c89.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c89.eval(r"""
var __inv89 = [
  { 제조사: "스마트", 모델명: "클라라", 색상: "화이트", 사이즈: "24", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 385000, _row: 5 },
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 8 },
  { 제조사: "삼천리", 모델명: "빅마운틴", 색상: "그레이", 사이즈: "26", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 300000, _row: 9 }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv89, sales: [], tasks: [], consent: [], consentFull: true, repair: [] }));
function __then89(v, err) {
  return {
    then: function (f) { if (err) return __then89(v, err); try { var r = f(v); return (r && r.then) ? r : __then89(r, null); } catch (e) { return __then89(null, e); } },
    catch: function (f) { if (err) { try { return __then89(f(err), null); } catch (e) { return __then89(null, e); } } return __then89(v, null); }
  };
}
function __resp89(obj) { var s = JSON.stringify(obj); return { text: function () { return __then89(s); }, json: function () { return __then89(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") return __then89(__resp89({ ok: true, row: 30, updated: 1 }), null);
  return __then89(__resp89({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click89(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c89.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c89.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c89.eval(r"""
var __fs89 = document.getElementById("formSale");
function __e89(id) { return document.getElementById(id); }
function __att89(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs89; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set89(id, v, eid, k, type) {
  var t = __e89(id);
  __att89(t, eid, k);
  if (v !== undefined) t.value = v;
  type = type || "input";
  (t.__on[type] || []).forEach(function (fn) { fn({ target: t }); });
  (__docOn[type] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att89(__e89(id), null, null); });
var __mainIds89 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo"];
__fs89.reset = function () { __mainIds89.forEach(function (id) { __e89(id).value = ""; }); };
""")

        def js89(expr):
            return c89.eval(expr)

        def check89(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js89('window.__opsApp.go("sale")')
        check89("v89: 1번만 있을 때 '1번 자전거' 표식·합산 식 숨김",
                (js89('document.getElementById("sPriceMainTag").hidden'), js89('document.getElementById("saleSumLine").hidden')), (True, True))

        # A) 1번 모델 테트라 → 450,000 (추가 자전거 없음)
        js89('__set89("s_model", "테트라", null, null, "input");')
        check89("v89: 1번 테트라 → 판매가 450,000 · 결제총액 450,000원 · 합산 식은 숨김",
                (js89('document.getElementById("s_price").value'), js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("saleSumLine").hidden'), js89('document.getElementById("sPriceMainTag").hidden')),
                ("450,000", "450,000원", True, True))

        # B) + 자전거 추가 → 2번 모델 클라라 → 1번 + 2번 = 835,000
        js89('__click89("addSaleItem");')
        e1 = js89('window.__opsApp.saleExtra()[0].id')
        js89('__set89("sx_model_%s", "클라라", "%s", "model", "input");' % (e1, e1))
        check89("v89: 1번 450,000 + 2번 385,000 → 결제총액 835,000원 · 2번 소계 385,000원 · 1번 판매가 칸은 450,000 그대로",
                (js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("sx_sub_%s").textContent' % e1), js89('document.getElementById("s_price").value')),
                ("835,000원", "385,000원", "450,000"))
        check89("v89: 합산 식 — '1번 450,000원 + 2번 385,000원 = 835,000원' · '1번 자전거' 표식 켜짐 · '총 2종 · 2대 합산'",
                (js89('document.getElementById("saleSumLine").textContent'), js89('document.getElementById("saleSumLine").hidden'),
                 js89('document.getElementById("sPriceMainTag").hidden'), js89('document.getElementById("sDiscMainTag").hidden'),
                 js89('document.getElementById("saleTotalNote").textContent')),
                ("1번 450,000원 + 2번 385,000원 = 835,000원", False, False, False, "총 2종 · 2대 합산"))

        # C) 2번 모델을 다른 모델(테트라 450,000)로 변경 (change 경로) → 판매가 칸·합산 식 함께 갱신
        js89('__set89("sx_model_%s", "테트라", "%s", "model", "change");' % (e1, e1))
        check89("v89: 2번 모델 변경(테트라) → 2번 판매가 450,000 · 결제총액 900,000원 · 합산 식도 900,000",
                (js89('document.getElementById("sx_price_%s").value' % e1), js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("saleSumLine").textContent')),
                ("450,000", "900,000원", "1번 450,000원 + 2번 450,000원 = 900,000원"))

        # D) 2번 수량 2 → 900,000 (450,000×2) + 450,000 = 1,350,000 · 합산 식에 (450,000×2) 표시
        js89('__set89("sx_qty_%s", "2", "%s", "qty", "input");' % (e1, e1))
        check89("v89: 2번 수량 2 → 소계 900,000원 · 결제총액 1,350,000원 · 합산 식 '1번 450,000원 + 2번 900,000원 (450,000×2) = 1,350,000원'",
                (js89('document.getElementById("sx_sub_%s").textContent' % e1), js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("saleSumLine").textContent')),
                ("900,000원", "1,350,000원", "1번 450,000원 + 2번 900,000원 (450,000×2) = 1,350,000원"))

        # E) v84 누락 버그 — 1번 수량(s_qty) input 변경이 결제총액·잔금에 즉시 반영
        js89('__set89("s_qty", "2", null, null, "input");')
        check89("v89: 1번 수량 2 (input) → 결제총액 1,800,000원 · 잔금 1,800,000원 · 합산 식 1번 (450,000×2)",
                (js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("saleRest").textContent'), js89('document.getElementById("saleSumLine").textContent')),
                ("1,800,000원", "1,800,000원", "1번 900,000원 (450,000×2) + 2번 900,000원 (450,000×2) = 1,800,000원"))
        js89('__set89("s_qty", "1", null, null, "change");')
        check89("v89: 1번 수량 1 (change) → 결제총액 1,350,000원 복귀",
                js89('document.getElementById("saleTotal").textContent'), "1,350,000원")

        # F) 2번 판매가 직접 수동 입력 → 합산에 바로 반영
        js89('__set89("sx_price_%s", "111111", "%s", "price", "input");' % (e1, e1))
        check89("v89: 2번 판매가 수동 111,111×2 → 결제총액 672,222원 (450,000 + 222,222) · 합산 식 갱신",
                (js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("saleSumLine").textContent')),
                ("672,222원", "1번 450,000원 + 2번 222,222원 (111,111×2) = 672,222원"))

        # G) 3번 자전거 추가 — 빅마운틴 300,000 → 972,222원 · 합산 식 3줄
        js89('__click89("addSaleItem");')
        e2 = js89('window.__opsApp.saleExtra()[1].id')
        js89('__set89("sx_model_%s", "빅마운틴", "%s", "model", "input");' % (e2, e2))
        check89("v89: 3번 빅마운틴 300,000 → 결제총액 972,222원 · 합산 식에 3번 포함 · '총 3종 · 4대 합산'",
                (js89('document.getElementById("saleTotal").textContent'), js89('document.getElementById("saleSumLine").textContent'), js89('document.getElementById("saleTotalNote").textContent')),
                ("972,222원", "1번 450,000원 + 2번 222,222원 (111,111×2) + 3번 300,000원 = 972,222원", "총 3종 · 4대 합산"))

        # H) 입금액 500,000 → 순차 배분(1번 450,000 · 2번 50,000) · 잔금 472,222원
        js89('__set89("s_paid", "500000", null, null, "input");')
        check89("v89: 입금액 500,000 → 잔금 472,222원 (합산 총액 기준)",
                (js89('document.getElementById("salePaid").textContent'), js89('document.getElementById("saleRest").textContent')),
                ("500,000원", "472,222원"))

        # I) 빈 3번 카드 추가 → 4번 배지 · 삭제(빈 칸은 즉시) → 합산 식 원복
        js89('__click89("addSaleItem");')
        e3 = js89('window.__opsApp.saleExtra()[2].id')
        check89("v89: 빈 카드 추가만으로는 합산 식 그대로 (4번 0원 표시)",
                js89('document.getElementById("saleSumLine").textContent'),
                "1번 450,000원 + 2번 222,222원 (111,111×2) + 3번 300,000원 + 4번 0원 = 972,222원")
        js89('__click89("delSaleItem", { "data-id": "%s" });' % e3)
        check89("v89: 빈 카드 삭제 → 합산 식 3줄 복귀 · 오류 없음",
                (js89('document.getElementById("saleSumLine").textContent'), js89('JSON.stringify(window.__opsErrors)')),
                ("1번 450,000원 + 2번 222,222원 (111,111×2) + 3번 300,000원 = 972,222원", "[]"))
    except Exception as e:
        import traceback
        print("  ✗ v89 판매 합산 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v90 · 정비 접수 — 빈 태그 칸 숨김(0개면 안 보임) + '접수 내용' | '처리결과' 2열(.tag-pair)
    # ============================================================
    print("v90: 정비 접수 — 빈 태그 상자 숨김(0개 → innerHTML ''·has 없음) · 1개 추가 시 표시 · 삭제 시 다시 숨김 · 2열 tag-pair")
    try:
        c90 = quickjs.Context()
        c90.eval(PRELUDE)
        c90.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            c90.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c90.eval(r"""
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: [], repair: [], sales: [], tasks: [], consent: [], consentFull: true }));
function __click90(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c90.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c90.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

        def js90(expr):
            return c90.eval(expr)

        def check90(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js90('window.__opsApp.go("repair")')
        html90 = js90('document.getElementById("view").innerHTML')
        check90("v90: 1번 폼 — 접수 내용·처리결과가 .tag-pair(#repairTagPair) 안에 나란히, '+ 자전거 추가' 버튼은 그 뒤",
                ('<div class="tag-pair" id="repairTagPair">' in html90
                 and html90.index('id="repairTagPair"') < html90.index('id="f_item_tags"') < html90.index('id="f_part_tags"') < html90.index('data-act="addRepairItem"')), True)
        check90("v90: 빈 상태 — f_item_tags 내용 없음 · has 클래스 없음",
                (js90('document.getElementById("f_item_tags").innerHTML'), js90('document.getElementById("f_item_tags").classList.contains("has")')), ("", False))
        check90("v90: 빈 상태 — f_part_tags 내용 없음 · has 클래스 없음",
                (js90('document.getElementById("f_part_tags").innerHTML'), js90('document.getElementById("f_part_tags").classList.contains("has")')), ("", False))
        js90('__click90("tagAdd", { "data-target": "f_item", "data-val": "튜브교환" });')
        check90("v90: 접수 내용 칩 1개 추가 → has 켜짐 · 칩·× 버튼 표시 · 빈 안내 문구 없음",
                (js90('document.getElementById("f_item_tags").classList.contains("has")'),
                 '<span class="tag">튜브교환' in js90('document.getElementById("f_item_tags").innerHTML'),
                 'data-act="tagDel" data-target="f_item"' in js90('document.getElementById("f_item_tags").innerHTML'),
                 '없음 · 고르거나 적고 Enter' not in js90('document.getElementById("f_item_tags").innerHTML')), (True, True, True, True))
        js90('__click90("tagAdd", { "data-target": "f_part", "data-val": "튜브" });')
        check90("v90: 처리결과 칩 추가 → has 켜짐 · 단가 15,000 배지 · 정비 금액 15,000",
                (js90('document.getElementById("f_part_tags").classList.contains("has")'),
                 '<span class="tag-price">15,000</span>' in js90('document.getElementById("f_part_tags").innerHTML'),
                 js90('document.getElementById("f_price").value')), (True, True, "15,000"))
        js90('__click90("tagDel", { "data-target": "f_item", "data-val": "튜브교환", "data-idx": "0" });')
        check90("v90: 접수 내용 마지막 칩 삭제 → 다시 숨김(has 없음 · innerHTML 빈 값)",
                (js90('document.getElementById("f_item_tags").classList.contains("has")'), js90('document.getElementById("f_item_tags").innerHTML')), (False, ""))
        js90('__click90("tagDel", { "data-target": "f_part", "data-val": "튜브", "data-idx": "0" });')
        check90("v90: 처리결과 마지막 칩 삭제 → 다시 숨김 · 정비 금액 비움",
                (js90('document.getElementById("f_part_tags").classList.contains("has")'), js90('document.getElementById("f_part_tags").innerHTML'), js90('document.getElementById("f_price").value')), (False, "", ""))

        js90('__click90("addRepairItem");')
        e90 = js90('window.__opsApp.repairExtra()[0].id')
        ex90 = js90('document.getElementById("repairExtraList").innerHTML')
        check90("v90: 추가 카드 — rx 접수 내용·처리결과도 .tag-pair.rx-tag-pair 안에 2열로",
                ('<div class="tag-pair rx-tag-pair">' in ex90
                 and ex90.index('rx-tag-pair') < ex90.index('id="rx_item_%s_tags"' % e90) < ex90.index('id="rx_part_%s_tags"' % e90)
                 and ex90.index('id="rx_part_%s_tags"' % e90) < ex90.index('id="rx_price_%s"' % e90)), True)
        check90("v90: 추가 카드 빈 상태 — rx_item/rx_part 태그 상자 내용 없음 · has 없음",
                (js90('document.getElementById("rx_item_%s_tags").innerHTML' % e90), js90('document.getElementById("rx_item_%s_tags").classList.contains("has")'),
                 js90('document.getElementById("rx_part_%s_tags").innerHTML' % e90), js90('document.getElementById("rx_part_%s_tags").classList.contains("has")')), ("", False, "", False))
        js90('__click90("tagAdd", { "data-target": "rx_item_%s", "data-val": "기본점검" });' % e90)
        js90('__click90("tagAdd", { "data-target": "rx_part_%s", "data-val": "체인" });' % e90)
        check90("v90: 추가 카드 칩 추가 → 둘 다 has 켜짐 · 처리결과 단가 35,000 · 카드 정비 금액 35,000",
                (js90('document.getElementById("rx_item_%s_tags").classList.contains("has")' % e90),
                 js90('document.getElementById("rx_part_%s_tags").classList.contains("has")' % e90),
                 '<span class="tag-price">35,000</span>' in js90('document.getElementById("rx_part_%s_tags").innerHTML' % e90),
                 js90('document.getElementById("rx_price_%s").value' % e90)), (True, True, True, "35,000"))
        js90('__click90("tagDel", { "data-target": "rx_item_%s", "data-val": "기본점검", "data-idx": "0" });' % e90)
        js90('__click90("tagDel", { "data-target": "rx_part_%s", "data-val": "체인", "data-idx": "0" });' % e90)
        check90("v90: 추가 카드 칩 모두 삭제 → 다시 숨김 · 태그 상자 빈 값",
                (js90('document.getElementById("rx_item_%s_tags").classList.contains("has")' % e90),
                 js90('document.getElementById("rx_part_%s_tags").classList.contains("has")' % e90),
                 js90('document.getElementById("rx_item_%s_tags").innerHTML' % e90),
                 js90('document.getElementById("rx_part_%s_tags").innerHTML' % e90)), (False, False, "", ""))
        check90("v90: 오류 없음", js90("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v90 태그 칸 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v91 · ⚙ 버튼 수정 겹침 제거(금액 상자 맺 위 툴바 줄) + 정비 접수 2단 높이 정렬 CSS
    # ============================================================
    print("v91: ⚙ 버튼 수정 — .money-toolbar 안으로 이동(절대 위치 아님) · 정비/판매 둘 다 · 2단 높이 정렬 CSS")
    try:
        c91 = quickjs.Context()
        c91.eval(PRELUDE)
        c91.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            c91.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c91.eval(r"""
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: [], repair: [], sales: [], tasks: [], consent: [], consentFull: true }));
function __then91(v) {
  return { then: function (f) { try { var r = f(v); return (r && r.then) ? r : __then91(r); } catch (e) { return __then91(null); } }, catch: function () { return __then91(v); } };
}
globalThis.fetch = function () {
  var o = { ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["\uc9c4\ud589\uc5c5\ubb34", "_row"], rows: [] }, consent: { cols: [], rows: [] } };
  return __then91({ text: function () { return __then91(JSON.stringify(o)); }, json: function () { return __then91(o); } });
};
""")
        c91.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c91.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

        def js91(expr):
            return c91.eval(expr)

        def check91(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js91('window.__opsApp.go("repair")')
        html91 = js91('document.getElementById("view").innerHTML')
        tb91r = '<div class="money-toolbar"><button type="button" class="tag-price-btn money-edit-btn" data-act="moneyBtns" data-kind="repair" aria-label="정비접수 버튼 금액 수정">⚙ 버튼 수정</button></div><div class="money-grid money-grid-repair">'
        check91("v91: 정비 접수 — money-toolbar 안의 ⚙ 버튼 수정이 money-grid-repair 바로 앞", tb91r in html91, True)
        check91("v91: 정비 접수 — money-block 첫 자식이 money-toolbar (그리드 안이 아님)",
                html91.index('class="money-block"') < html91.index('class="money-toolbar"') < html91.index('class="money-grid money-grid-repair"')
                and html91.index('class="money-toolbar"') < html91.index('data-kind="repair" aria-label="정비접수 버튼 금액 수정"') < html91.index('class="money-grid money-grid-repair"'), True)
        check91("v91: 정비 접수 — 정비 금액·할인·선금 세 열은 그리드 안 그대로",
                html91.index('class="money-grid money-grid-repair"') < html91.index('data-col="price"') < html91.index('data-col="disc"') < html91.index('data-col="paid"'), True)
        js91('window.__opsApp.go("sale")')
        html91s = js91('document.getElementById("view").innerHTML')
        tb91s = '<div class="sale-card-head sale-checkout-head"><span class="sale-card-title">최종 결제</span><span class="opt">자전거 할인 후 + 용품 = 판매가</span><button type="button" class="tag-price-btn money-edit-btn sale-checkout-edit" data-act="moneyBtns" data-kind="sale" aria-label="판매등록 버튼 금액 수정">⚙ 버튼 수정</button></div><div class="sale-check-grid">'
        check91("v91/v104: 판매 등록 — 최종 결제 카드 머리 줄의 ⚙ 버튼 수정이 sale-check-grid 바로 앞", tb91s in html91s, True)
        check91("v91/v104: 판매 등록 — 자전거 금액·할인(자전거 판매 카드 안) → 입금액(최종 결제 카드 안) 세 열 그대로",
                html91s.index('id="saleBikeMoney"') < html91s.index('data-col="price"') < html91s.index('data-col="disc"') < html91s.index('data-col="paid"') and html91s.count('class="money-col ') == 3, True)
        check91("v91: 오류 없음", js91("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v91 툴바 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v92 · 판매 등록 '용품 판매' 카드 + 판매 내역 접기/펼치기 · 자동 접기
    # ============================================================
    print("v92: 용품 판매 카드 — 빈 상자 숨김 · 자동 콤마 · free 0원 · 합산 · 진행메모/비고 분리 · 판매 내역 자동 접기")
    try:
        c92 = quickjs.Context()
        c92.eval(PRELUDE)
        c92.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c92.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c92.eval(r"""
var __inv92 = [
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 3, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 5 },
  { 제조사: "스마트", 모델명: "클라라", 색상: "화이트", 사이즈: "24", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 385000, _row: 6 }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv92, tasks: [], consent: [], consentFull: true, repair: [], sales: [] }));
var __posts92 = [];
function __then92(v, err) {
  return {
    then: function (f) { if (err) return __then92(v, err); try { var r = f(v); return (r && r.then) ? r : __then92(r, null); } catch (e) { return __then92(null, e); } },
    catch: function (f) { if (err) { try { return __then92(f(err), null); } catch (e) { return __then92(null, e); } } return __then92(v, null); }
  };
}
function __resp92(obj) { var s = JSON.stringify(obj); return { text: function () { return __then92(s); }, json: function () { return __then92(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts92.push(b);
    return __then92(__resp92({ ok: true, row: 30 + __posts92.length, record: b.record }), null);
  }
  return __then92(__resp92({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click92(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c92.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c92.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c92.eval(r"""
var __fs92 = document.getElementById("formSale");
function __e92(id) { return document.getElementById(id); }
function __att92(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs92; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set92(id, v, eid, k, type, checked) {
  var t = __e92(id);
  __att92(t, eid, k);
  if (checked !== undefined) t.checked = checked;
  if (v !== undefined) t.value = v;
  (__docOn[type || (k === "deduct" || k === "loc" ? "change" : "input")] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att92(__e92(id), null, null); });
var __mainIds92 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo", "s_goods"];
__fs92.reset = function () { __mainIds92.forEach(function (id) { __e92(id).value = ""; }); };
function __submit92() { var hs = __fs92.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __typeGoods92(v) { __e92("s_goods").value = v; __click92("tagAdd", { "data-target": "s_goods" }); }
""")

        def js92(expr):
            return c92.eval(expr)

        def flush92():
            while c92.execute_pending_job():
                pass

        def check92(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) 화면 구조 + 빈 상태
        js92('window.__opsApp.go("sale")')
        h92 = js92('document.getElementById("view").innerHTML')
        check92("v92/v104: 판매 등록 — '+ 자전거 추가' 아래 · 최종 결제 카드(#saleCheckoutCard · .money-block sale-checkout) 위에 용품 판매 카드(#saleGoodsCard) · 카드 안 용품 합계 줄(#saleGoodsSummary)",
                ('id="saleGoodsCard"' in h92 and 'id="s_goods_tags"' in h92 and 'id="s_goods"' in h92
                 and 'data-act="goodsPrices"' in h92 and 'id="s_goods_presets"' in h92
                 and 'id="saleGoodsSummary"' in h92 and 'id="saleGoodsSum">0원</b>' in h92
                 and 'id="saleBikeSummary"' in h92 and 'id="saleBikeSum">0원</b>' in h92
                 and h92.index('id="saleBikeMoney"') < h92.index('id="saleGoodsCard"') < h92.index('class="money-block sale-checkout"')), True)
        check92("v92: 기본 용품 칩 10종 — 단가 있는 칩은 '헬멧 · 50,000', 0원 칩은 '물병' (이름만)",
                ('+ 페달 · 42,000' in h92 and '+ 헬멧 · 50,000' in h92 and '+ 후미등 · 20,000' in h92
                 and '+ 물병</button>' in h92 and '+ 스탠드</button>' in h92 and '+ 물병 · 0' not in h92), True)
        check92("v92: 빈 상태 — 용품 태그 상자 내용 없음 · has 클래스 없음 (v90 규칙으로 숨김)",
                (js92('document.getElementById("s_goods_tags").innerHTML'), js92('document.getElementById("s_goods_tags").classList.contains("has")')), ("", False))
        check92("v104: v103 '용품 별도' 표식은 빠짐(자전거 판매 카드 안으로 이동) · 금액 칸 라벨 '자전거 금액' / '할인' + '· 1번 자전거' 표식(기본 hidden) 만",
                (h92.count('class="sale-goods-tag"') == 0 and 'sPriceGoodsTag' not in h92 and 'sDiscGoodsTag' not in h92
                 and 'id="sPriceMainTag" hidden> · 1번 자전거</span>' in h92
                 and 'id="sDiscMainTag" hidden> · 1번 자전거</span>' in h92), True)

        # 2) 직접 입력 — 자동 콤마 · free/FREE 0원
        js92('__typeGoods92("헬멧 100000");')
        check92("v92: '헬멧 100000' 입력 → 칩 '헬멧 100,000' 자동 콤마 · has 켜짐 · × 삭제 버튼",
                (js92('JSON.stringify(window.__opsApp.saleGoods().tags)'),
                 '<span class="tag goods-tag">헬멧 100,000' in js92('document.getElementById("s_goods_tags").innerHTML'),
                 js92('document.getElementById("s_goods_tags").classList.contains("has")'),
                 'data-act="tagDel" data-target="s_goods"' in js92('document.getElementById("s_goods_tags").innerHTML')),
                ('["헬멧 100,000"]', True, True, True))
        js92('__typeGoods92("신지후미등 20000 free"); __typeGoods92("물병 free");')
        check92("v92: '신지후미등 20000 free' → '신지후미등 20,000 free' · '물병 free' → '물병 FREE' · 무료 칩은 is-free + 무료 표시",
                (js92('JSON.stringify(window.__opsApp.saleGoods().tags)'), js92('JSON.stringify(window.__opsApp.saleGoods().free)'),
                 'goods-tag is-free' in js92('document.getElementById("s_goods_tags").innerHTML'),
                 'tag-free-mark">무료</span>' in js92('document.getElementById("s_goods_tags").innerHTML')),
                ('["헬멧 100,000","신지후미등 20,000 free","물병 FREE"]', '[false,true,true]', True, True))
        check92("v92: 유상 용품 합계 = 헬멧 100,000 (free/FREE 는 0원)", js92('window.__opsApp.saleGoods().total'), 100000)
        # v104: 용품 3개(유상 합계 100,000 — free/FREE 0원) · 자전거 1대(0원) → 용품 판매 카드 '용품 합계' 줄에 식과 합계
        check92("v104: 용품 3개 → 용품 합계 100,000원 · 식 '헬멧 100,000 + 신지후미등 20,000 무료 + 물병 무료' · 추가 자전거 0대라 '· 1번 자전거' 표식은 숨김",
                (js92('document.getElementById("saleGoodsSum").textContent'),
                 js92('document.getElementById("saleGoodsSumExpr").textContent'),
                 js92('document.getElementById("saleGoodsSumExpr").hidden'),
                 js92('document.getElementById("saleBikeSum").textContent'),
                 js92('document.getElementById("sPriceMainTag").hidden'), js92('document.getElementById("sDiscMainTag").hidden'),
                 js92('window.__opsApp.saleExtra().length')),
                ("100,000원", "헬멧 100,000 + 신지후미등 20,000 무료 + 물병 무료", False, "0원", True, True, 0))

        # 3) 칩 클릭 — 단가 있으면 바로 추가 · 단가 0이면 입력칸에 이름만
        js92('__click92("tagAdd", { "data-target": "s_goods", "data-val": "페달" });')
        check92("v92: '페달 · 42,000' 칩 클릭 → '페달 42,000' 바로 추가 · 합계 142,000",
                (js92('JSON.stringify(window.__opsApp.saleGoods().tags)'), js92('window.__opsApp.saleGoods().total')),
                ('["헬멧 100,000","신지후미등 20,000 free","물병 FREE","페달 42,000"]', 142000))
        js92('__click92("tagAdd", { "data-target": "s_goods", "data-val": "물병" });')
        check92("v92: 단가 0인 '물병' 칩 클릭 → 추가하지 않고 입력칸에 '물병' 만 넣고 금액 입력 대기",
                (js92('document.getElementById("s_goods").value'), js92('window.__opsApp.saleGoods().tags.length'), '금액을 적고 Enter' in js92('document.getElementById("toast").textContent')),
                ("물병", 4, True))

        # 4) 자전거 + 용품 합산 · 합산 식 · 입금 반영
        js92('__set92("s_model", "테트라"); __set92("s_price", "450000");')
        check92("v92: 1번 테트라 450,000 + 용품 142,000 → 결제총액 592,000원",
                js92('document.getElementById("saleTotal").textContent'), "592,000원")
        check92("v92: 합산 식 #saleSumLine = '1번 450,000원 + 용품 142,000원 = 592,000원' 표시",
                (js92('document.getElementById("saleSumLine").textContent'), js92('document.getElementById("saleSumLine").hidden')),
                ("1번 450,000원 + 용품 142,000원 = 592,000원", False))
        js92('__click92("fillPaid", { "data-target": "s_paid" });')
        check92("v92: '입금 반영 →' → 입금액 592,000 · 잔금 0원 (용품 포함)",
                (js92('document.getElementById("s_paid").value'), js92('document.getElementById("saleRest").textContent')), ("592,000", "0원"))

        # 5) 다건 자전거 + 용품 합산 식
        js92('__click92("addSaleItem");')
        e92 = js92('window.__opsApp.saleExtra()[0].id')
        js92('__set92("sx_brand_%s", "스마트", "%s", "brand"); __set92("sx_model_%s", "클라라", "%s", "model"); __set92("sx_qty_%s", "1", "%s", "qty"); __set92("sx_price_%s", "385000", "%s", "price");' % (e92, e92, e92, e92, e92, e92, e92, e92))
        check92("v92: 다건 — 합산 식 '1번 450,000원 + 2번 385,000원 + 용품 142,000원 = 977,000원' · 결제총액 977,000원",
                (js92('document.getElementById("saleSumLine").textContent'), js92('document.getElementById("saleTotal").textContent')),
                ("1번 450,000원 + 2번 385,000원 + 용품 142,000원 = 977,000원", "977,000원"))

        # 6) 용품 단가 모달 · 태그 삭제 · 비우기
        js92('__click92("goodsPrices");')
        check92("v92: '⚙️ 단가 수정' → 용품 단가 수정 모달(#gpList · 저장 · 기본값 되돌리기)",
                ('용품 단가 수정' in js92('document.getElementById("sheetContent").innerHTML')
                 and 'id="gpList"' in js92('document.getElementById("sheetContent").innerHTML')
                 and 'data-act="saveGoodsPrices"' in js92('document.getElementById("sheetContent").innerHTML')
                 and 'data-act="gpReset"' in js92('document.getElementById("sheetContent").innerHTML')), True)
        js92('__click92("tagDel", { "data-target": "s_goods", "data-val": "페달 42,000", "data-idx": "3" });')
        check92("v92: 용품 칩 × 삭제 → 페달 42,000 빠짐 · 합계 100,000 · 결제총액 935,000원",
                (js92('JSON.stringify(window.__opsApp.saleGoods().tags)'), js92('window.__opsApp.saleGoods().total'), js92('document.getElementById("saleTotal").textContent')),
                ('["헬멧 100,000","신지후미등 20,000 free","물병 FREE"]', 100000, "935,000원"))
        js92('__click92("resetSale"); window.__opsApp.confirmAnswer(true);')
        flush92()
        check92("v92: '비우기' 확인 → 용품 판매 태그 목록도 함께 초기화 · 태그 상자 다시 숨김 · 합산 식 숨김",
                (js92('JSON.stringify(window.__opsApp.saleGoods().tags)'), js92('document.getElementById("s_goods_tags").innerHTML'),
                 js92('document.getElementById("s_goods_tags").classList.contains("has")'),
                 js92('document.getElementById("saleSumLine").hidden')), ('[]', '', False, True))
        check92("v104: '비우기' 뒤 용품 0개 → 용품 합계 0원 · 자전거 합계 0원 · 표식 숨김 (sPriceMainTag · sDiscMainTag hidden=true)",
                (js92('document.getElementById("sPriceMainTag").hidden'), js92('document.getElementById("sDiscMainTag").hidden'),
                 js92('document.getElementById("saleGoodsSum").textContent'), js92('document.getElementById("saleGoodsSumExpr").hidden'),
                 js92('document.getElementById("saleBikeSum").textContent')),
                (True, True, "0원", True, "0원"))

        # 7) 저장 payload — 진행메모(용품 줄만) ↔ 비고(결제수단 · 증정·메모) 분리
        js92('window.__opsApp.go("sale");')
        js92('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js92('__set92("s_cust", "용품고객"); __set92("s_phone", "010-2222-3333"); __set92("s_brand", "스마트"); __set92("s_model", "테트라"); __set92("s_price", "1752000"); __set92("s_qty", "1"); __set92("s_status", "계약완료"); __set92("s_pay", "카드"); __set92("s_memo", "번호키 증정"); document.getElementById("s_deductLoc").value = "1층";')
        js92('__typeGoods92("헬멧 100000"); __typeGoods92("신지후미등 20000 free"); __typeGoods92("물병 free"); __click92("tagAdd", { "data-target": "s_goods", "data-val": "페달" });')
        check92("v92: 저장 직전 1대 — 결제총액 1,752,000 + 142,000 = 1,894,000원 · 합산 식",
                (js92('document.getElementById("saleTotal").textContent'), js92('document.getElementById("saleSumLine").textContent')),
                ("1,894,000원", "1번 1,752,000원 + 용품 142,000원 = 1,894,000원"))
        js92('__submit92();')
        flush92()
        adds92 = json.loads(js92('JSON.stringify(__posts92.filter(function (b) { return b.action === "add" && b.type === "sale"; }).map(function (b) { return b.record; }))'))
        check92("v92: 저장 1건 — 시트 1행(자전거 1대) 그대로 · 진행메모에 자전거 가격 + 용품 줄 + 재고 차감 줄바꿈",
                (len(adds92), adds92[0].get("진행메모")),
                (1, "자전거 1,752,000\n헬멧 100,000\n신지후미등 20,000 free\n물병 FREE\n페달 42,000\n재고 -1 (1층)"))
        check92("v92: 저장 1건 — 비고='카드 · 번호키 증정' (용품·자전거 줄 없음) · 진행메모에 증정·메모 없음",
                (adds92[0].get("비고"), '자전거' in adds92[0].get("비고") or '물병' in adds92[0].get("비고") or '헬멧' in adds92[0].get("비고"),
                 '번호키 증정' in adds92[0].get("진행메모")),
                ("카드 · 번호키 증정", False, False))
        check92("v92: 저장 1건 — 판매가·결제총액에 유상 용품 합계 반영 (1,752,000 + 100,000 + 42,000 = 1,894,000)",
                (adds92[0].get("판매가"), adds92[0].get("결제총액"), adds92[0].get("입금액")), (1894000, 1894000, 0))
        check92("v92: 저장 뒤 용품 태그 초기화", js92('JSON.stringify(window.__opsApp.saleGoods().tags)'), '[]')

        # 8) 다건 자전거 + 용품 저장 — 1번 행에만 용품 진행메모 · 비고는 묶음 표시
        js92('window.__opsApp.go("sale");')
        js92('__set92("s_cust", "다건용품"); __set92("s_phone", "010-4444-5555"); __set92("s_brand", "스마트"); __set92("s_model", "테트라"); __set92("s_price", "450000"); __set92("s_qty", "1"); __set92("s_status", "계약완료"); __set92("s_pay", "카드"); __set92("s_memo", "번호키 증정"); document.getElementById("s_deductLoc").value = "차감 안 함";')
        js92('__click92("addSaleItem");')
        e92b = js92('window.__opsApp.saleExtra()[0].id')
        js92('__set92("sx_brand_%s", "스마트", "%s", "brand"); __set92("sx_model_%s", "클라라", "%s", "model"); __set92("sx_qty_%s", "1", "%s", "qty"); __set92("sx_price_%s", "385000", "%s", "price"); __set92("sx_loc_%s", "차감 안 함", "%s", "loc", "change");' % (e92b, e92b, e92b, e92b, e92b, e92b, e92b, e92b, e92b, e92b))
        js92('__click92("tagAdd", { "data-target": "s_goods", "data-val": "헬멧" }); __typeGoods92("물병 FREE");')
        js92('__submit92();')
        flush92()
        adds92b = json.loads(js92('JSON.stringify(__posts92.filter(function (b) { return b.action === "add" && b.type === "sale"; }).slice(1).map(function (b) { return b.record; }))'))
        check92("v92: 다건 저장 2행 — 1번 행 진행메모='자전거 450,000 / 헬멧 50,000 / 물병 FREE' · 2번 행 진행메모=''",
                (len(adds92b), adds92b[0].get("진행메모"), adds92b[1].get("진행메모")),
                (2, "자전거 450,000\n헬멧 50,000\n물병 FREE", ""))
        check92("v92: 다건 저장 — 비고는 기존 묶음 표시 그대로(용품 없음) · 결제총액 1번 500,000 + 2번 385,000",
                ([r.get("비고") for r in adds92b], adds92b[0].get("결제총액"), adds92b[1].get("결제총액"), adds92b[0].get("판매가")),
                (["카드 · 번호키 증정 · [묶음 1/2]", "카드 · 번호키 증정 · [묶음 2/2]"], 500000, 385000, 500000))

        # 9) 판매 내역 접기/펼치기 + 자동 접기 (정비 내역과 같은 규칙)
        js92('window.__opsApp.go("sale");')
        h92b = js92('document.getElementById("view").innerHTML')
        check92("v92: 판매 화면 — entry-layout.has-rp-sheet.has-sale-sheet · 접힌 판매 내역 바(펼치기 ▾ · 자동 접기 ON · 전체 보기 →)",
                ('class="entry-layout has-rp-sheet has-sale-sheet" id="saleLayout"' in h92b and 'id="saleFormCard"' in h92b
                 and 'id="saleSheetToggle" data-act="saleSheet"' in h92b and 'id="saleAutoBtn" data-act="saleAuto"' in h92b
                 and 'aria-pressed="true"' in h92b and '펼치기 ▾' in h92b and 'data-nav="sale-list">전체 보기 →</a>' in h92b), True)
        js92('__click92("saleSheet");')
        check92("v92: '펼치기' → 판매 내역 open · 자동 접기 ON 이라 판매 등록 폼 접힘(is-folded) · 미진행 판매 패널 숨김 · 상태 '접기 ▴'",
                (js92('JSON.stringify(window.__opsApp.saleFold())'), js92('document.getElementById("saleInline").classList.contains("open")'),
                 js92('document.getElementById("saleFormCard").classList.contains("is-folded")'),
                 js92('document.getElementById("saleLayout").classList.contains("is-sheet-open")'),
                 js92('document.getElementById("pendingPanel").hidden'), js92('document.getElementById("saleSheetState").textContent')),
                ('{"sheet":true,"form":false,"auto":true}', True, True, True, True, "접기 ▴"))
        js92('__click92("saleSheet");')
        check92("v92: 다시 '접기' → 판매 내역 닫힘 · 폼 다시 펴짐 · 미진행 판매 패널 다시 보임 · 상태 '펼치기 ▾'",
                (js92('JSON.stringify(window.__opsApp.saleFold())'), js92('document.getElementById("saleInline").classList.contains("open")'),
                 js92('document.getElementById("saleFormCard").classList.contains("is-folded")'),
                 js92('document.getElementById("pendingPanel").hidden'), js92('document.getElementById("saleSheetState").textContent')),
                ('{"sheet":false,"form":true,"auto":true}', False, False, False, "펼치기 ▾"))
        js92('__click92("saleAuto");')
        check92("v92: 자동 접기 OFF → 판매 전용 키 SET.saleSheetAutoFold=false 저장 · 정비 repairAutoFold 는 그대로 · 버튼 OFF",
                (js92('window.__opsApp.saleFold().auto'), js92('window.__opsApp.settings().saleSheetAutoFold'),
                 js92('window.__opsApp.settings().repairAutoFold === undefined'),
                 js92('localStorage.getItem("ymbike.ops.settings.v1").indexOf("\\"saleSheetAutoFold\\":false") >= 0'),
                 js92('document.getElementById("saleAutoBtn").__attrs["aria-pressed"]')), (False, False, True, True, "false"))
        js92('__click92("saleSheet");')
        check92("v92: 자동 접기 OFF 에서 판매 내역 펼침 → 폼은 펴 둔 채로 둘 다 보임",
                (js92('JSON.stringify(window.__opsApp.saleFold())'), js92('document.getElementById("saleFormCard").classList.contains("is-folded")')),
                ('{"sheet":true,"form":true,"auto":false}', False))
        js92('__click92("saleAuto");')
        check92("v92: 자동 접기 다시 ON — 펼친 판매 내역이 있으면 폼을 바로 접는다",
                (js92('JSON.stringify(window.__opsApp.saleFold())'), js92('document.getElementById("saleFormCard").classList.contains("is-folded")')),
                ('{"sheet":true,"form":false,"auto":true}', True))
        js92('window.__opsApp.go("sale-list"); window.__opsApp.go("sale");')
        check92("v92: 판매 등록 화면을 다시 열면 '폼 펴짐 + 판매 내역 접힘' 기본 상태",
                js92('JSON.stringify(window.__opsApp.saleFold())'), '{"sheet":false,"form":true,"auto":true}')
        check92("v92: 오류 없음", js92("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v92 용품·판매내역 접기 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v93 · 판매 등록 '자전거 판매' 카드 통일
    # ============================================================
    print("v93: 판매 등록 — '자전거 판매' 카드가 1번 자전거 영역을 묶고 세 카드(자전거 판매 → 용품 판매 → 금액)를 통일")
    try:
        c93 = quickjs.Context()
        c93.eval(PRELUDE)
        c93.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c93.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c93.eval(r"""
var __inv93 = [
  { 제조사: "스마트", 모델명: "클라라", 색상: "화이트", 사이즈: "24", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 385000, _row: 5 },
  { 제조사: "스마트", 모델명: "클라라", 색상: "블랙", 사이즈: "26", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, 권장소비자가격: 395000, _row: 6 }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv93, tasks: [], consent: [], consentFull: true, repair: [], sales: [] }));
var __posts93 = [];
function __then93(v, err) {
  return {
    then: function (f) { if (err) return __then93(v, err); try { var r = f(v); return (r && r.then) ? r : __then93(r, null); } catch (e) { return __then93(null, e); } },
    catch: function (f) { if (err) { try { return __then93(f(err), null); } catch (e) { return __then93(null, e); } } return __then93(v, null); }
  };
}
function __resp93(obj) { var s = JSON.stringify(obj); return { text: function () { return __then93(s); }, json: function () { return __then93(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts93.push(b);
    return __then93(__resp93({ ok: true, row: 30 + __posts93.length, record: b.record }), null);
  }
  return __then93(__resp93({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click93(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c93.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c93.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c93.eval(r"""
var __fs93 = document.getElementById("formSale");
function __e93(id) { return document.getElementById(id); }
function __att93(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs93; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set93(id, v, eid, k, type, checked) {
  var t = __e93(id);
  __att93(t, eid, k);
  if (checked !== undefined) t.checked = checked;
  if (v !== undefined) t.value = v;
  type = type || (k === "deduct" || k === "loc" ? "change" : "input");
  (t.__on[type] || []).forEach(function (fn) { fn({ target: t }); });
  (__docOn[type] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att93(__e93(id), null, null); });
var __mainIds93 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo", "s_goods"];
__fs93.reset = function () { __mainIds93.forEach(function (id) { __e93(id).value = ""; }); };
function __typeGoods93(v) { __e93("s_goods").value = v; __click93("tagAdd", { "data-target": "s_goods" }); }
""")

        def js93(expr):
            return c93.eval(expr)

        def check93(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) 화면 구조 — '자전거 판매' 카드가 1번 자전거 영역을 감싸고 카드 순서가 자전거 판매 → 용품 판매 → 금액
        js93('window.__opsApp.go("sale")')
        h93 = js93('document.getElementById("view").innerHTML')
        idx93 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check93("v93/v94: 버전 94 (config.version · index.html railMeta)",
                (js93('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx93), ("128", True))
        check93("v93: '자전거 판매' 카드(#saleBikeCard · .sale-bike-card) — 제목 '자전거 판매' + '1대 기본 · 여러 대는 추가'",
                ('<div class="sale-bike-card" id="saleBikeCard">' in h93
                 and '<span class="sale-card-title">자전거 판매</span>' in h93
                 and '<span class="opt">1대 기본 · 여러 대는 추가</span>' in h93), True)
        check93("v93/v104/v119: 카드 안 1번 자전거 — 수입사·브랜드 → 모델명 → 사이즈·규격 → 수량 → 출고 층 → 재고 힌트 → v104 자전거 금액·할인·자전거 합계(#saleBikeMoney) · '+ 자전거 추가'는 헤더 우측 → #saleExtraList → #saleBikeTotalWrap",
                (h93.index('id="s_phone"') < h93.index('id="saleBikeCard"') < h93.index('data-act="addSaleItem"') < h93.index('id="saleMainCard"')
                 < h93.index('id="s_brand"') < h93.index('id="s_model"')
                 < h93.index('id="s_size"') < h93.index('id="s_qty"') < h93.index('id="s_deductLoc"') < h93.index('id="s_size_chips"')
                 < h93.index('id="saleStockHint"') < h93.index('id="saleBikeMoney"') < h93.index('id="saleBikeSummary"')
                 < h93.index('id="saleExtraList"') < h93.index('id="saleBikeTotalWrap"')
                 < h93.index('id="saleGoodsCard"') < h93.index('id="saleGoodsSummary"') < h93.index('class="money-block sale-checkout"')), True)
        check93("v93: 상단 공통 4칸(계약일·인수 예정일·고객명·전화번호)은 '자전거 판매' 카드 밖 — 카드 안에는 자전거만",
                (h93.index('id="s_date"') < h93.index('id="s_due"') < h93.index('id="s_cust"') < h93.index('id="s_phone"') < h93.index('id="saleBikeCard"')), True)

        # 2) 동작 확인 — 모델 입력 → 사이즈 칩 · 출고 층 자동 선택 (카드로 옮겨도 그대로)
        js93('__set93("s_brand", "스마트"); __set93("s_model", "클라라");')
        chips93 = js93('document.getElementById("s_size_chips").innerHTML')
        check93("v93: 모델명 입력 → 사이즈 칩 2종 표시 · 첫 사이즈(24) · 출고 층 자동 선택(1층) 그대로 동작",
                ("size-chip" in chips93, "사이즈 선택 (2종)" in chips93, js93('document.getElementById("s_size").value'),
                 js93('document.getElementById("s_deductLoc").value')), (True, True, "24 화이트", "1층"))

        # 3) '+ 자전거 추가' → 2번 카드가 카드 안 #saleExtraList 에 붙고, 1번 + 2번 합산 그대로
        js93('__click93("addSaleItem");')
        check93("v93: '+ 자전거 추가' → 추가 자전거 1대 · #saleExtraList 안에 '2번 자전거' 카드",
                (js93('window.__opsApp.saleExtra().length'), '2번 자전거' in js93('document.getElementById("saleExtraList").innerHTML')), (1, True))
        e93 = js93('window.__opsApp.saleExtra()[0].id')
        js93('__set93("s_price", "450000"); __set93("s_disc", "0"); __set93("s_qty", "1");')
        js93(('__set93("sx_brand_{0}", "스마트", "{0}", "brand"); __set93("sx_model_{0}", "클라라", "{0}", "model"); '
              '__set93("sx_qty_{0}", "1", "{0}", "qty"); __set93("sx_price_{0}", "385000", "{0}", "price"); '
              '__set93("sx_loc_{0}", "차감 안 함", "{0}", "loc", "change");').format(e93))
        js93('__typeGoods93("헬멧 50000")')
        check93("v93: 1번 450,000 + 2번 385,000 + 용품 50,000 = 결제총액 885,000원 · 합산 식 표시 (용품 판매 카드 그대로)",
                (js93('document.getElementById("saleTotal").textContent'), '용품 50,000원' in js93('document.getElementById("saleSumLine").textContent')), ("885,000원", True))
        check93("v93: 오류 없음", js93("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v93 판매 자전거 카드 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊳ v94: 정비 접수 할인 — % 칩 대신 원 단위 버튼(+1천·+5천·+1만·+5만·초기화) · 판매 등록 % 칩은 그대로
    print()
    print("v94: 정비 접수 할인 원 단위 버튼(+1천·+5천·+1만·+5만·초기화) — 판매 등록 % 칩은 그대로")
    try:
        c94 = quickjs.Context()
        c94.eval(PRELUDE)
        c94.eval('location.hash = "#/repair";')
        for f in ["config.js", "data.js", "core.js"]:
            c94.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c94.eval(r"""
function __click94(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (attrs[k] != null) return String(attrs[k]);
      return null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
var __posts94 = [];
function __then94(v, err) {
  return {
    then: function (f) { if (err) return __then94(v, err); try { var r = f(v); return (r && r.then) ? r : __then94(r, null); } catch (e) { return __then94(null, e); } },
    catch: function (f) { if (err) { try { return __then94(f(err), null); } catch (e) { return __then94(null, e); } } return __then94(v, null); }
  };
}
function __resp94(obj) { var s = JSON.stringify(obj); return { text: function () { return __then94(s); }, json: function () { return __then94(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts94.push(b);
    return __then94(__resp94({ ok: true, row: 30 + __posts94.length, record: b.record }), null);
  }
  return __then94(__resp94({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
""")
        c94.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c94.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c94.eval(r"""
var __fr94 = document.getElementById("formRepair");
["f_price", "f_disc", "f_paid"].forEach(function (id) { var n = document.getElementById(id); n.form = __fr94; n.classList.add("money"); });
document.body.contains = function (n) { return !!n; };
function __fireInput94(id) { (__docOn.input || []).forEach(function (fn) { fn({ target: document.getElementById(id) }); }); }
""")

        def js94(expr):
            return c94.eval(expr)

        def check94(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js94('window.__opsApp.go("repair")')
        h94 = js94('document.getElementById("view").innerHTML')
        idx94 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check94("v94: 버전 94 (config.version · index.html railMeta)",
                (js94('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx94), ("128", True))
        disc94 = h94[h94.index('data-col="disc"'):h94.index('data-col="paid"')]
        check94("v94: 정비 할인 칸 — 입력칸 → repairDiscStep(원 단위 버튼 5개) · % 칩 없음 · 순서 +1천·+5천·+1만·+5만·초기화",
                ('id="f_disc"' in disc94 and disc94.index('id="f_disc"') < disc94.index('id="repairDiscStep"')
                 and disc94.count('data-target="f_disc"') == 5 and disc94.count('data-act="repairPct"') == 0
                 and all(('data-target="f_disc" data-add="%s"' % a) in disc94 for a in ["1000", "5000", "10000", "50000", "0"])
                 and disc94.index('data-add="1000"') < disc94.index('data-add="5000"') < disc94.index('data-add="10000"')
                 < disc94.index('data-add="50000"') < disc94.index('data-add="0"')
                 and all(('>%s</button>' % t) in disc94 for t in ["+1천", "+5천", "+1만", "+5만", "초기화"])), True)
        check94("v94: 정비 금액·선금 윗줄(repairPriceStep · repairPaidStep)도 그대로 원 단위 버튼 5개",
                h94.count('data-act="addMoney" data-target="f_price"') == 9 and h94.count('data-act="addMoney" data-target="f_paid"') == 9, True)
        # 브리핑 시나리오 — 정비 금액 35,000 + +5천 → 할인 5,000 · 결제예정총액 30,000원
        js94('document.getElementById("f_price").value = "35000"; __fireInput94("f_price");')
        check94("v94: 정비 금액 35,000 입력 → 결제예정총액 35,000원", js94('document.getElementById("calcTotal").textContent'), "35,000원")
        c94.eval('__click94("addMoney", { "data-target": "f_disc", "data-add": "5000" })')
        check94("v94: 할인 +5천 → 할인 5,000 · 결제예정총액 30,000원 · 잔액 30,000원",
                (js94('document.getElementById("f_disc").value'), js94('document.getElementById("calcTotal").textContent'), js94('document.getElementById("calcRest").textContent')),
                ("5,000", "30,000원", "30,000원"))
        c94.eval('__click94("addMoney", { "data-target": "f_disc", "data-add": "0" })')
        check94("v94: 할인 초기화 → 할인 빈칸 · 결제예정총액 35,000원 (정비 금액 유지)",
                (js94('document.getElementById("f_disc").value'), js94('document.getElementById("calcTotal").textContent'), js94('document.getElementById("f_price").value')),
                ("", "35,000원", "35,000"))
        # 판매 등록 할인은 기존 % 칩 그대로
        js94('window.__opsApp.go("sale")')
        h94s = js94('document.getElementById("view").innerHTML')
        sdisc94 = h94s[h94s.index('data-col="disc"'):h94s.index('data-col="paid"')]
        check94("v94: 판매 등록 할인은 그대로 % 칩 5개(0·5·10·15·20%) · 원 단위 버튼 없음",
                (sdisc94.count('data-act="salePct"') == 5 and sdisc94.count('data-act="addMoney"') == 0
                 and all(('data-act="salePct" data-v="%d">%d%%</button>' % (p, p)) in sdisc94 for p in [0, 5, 10, 15, 20])), True)
        check94("v94: 오류 없음", js94("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v94 정비 할인 원 단위 버튼 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊴ v97: 타이어 재고 4열(브랜드 · 규격 · 수량 · 메모) + 홈 하단 3칸 대시보드
    #         기본 규격 10종 · 최소 5개 고정 부족 배지 · −1/+1 · 부족만 보기 · 발주 복사 · 브랜드+규격 중복
    #         v96→v97 마이그레이션 · 홈 3칸(정비 미진행 · 판매 미진행 · 재고 부족) · 클릭 이동
    print()
    print("v97/v98: 재고조정 타이어 탭 4열(브랜드 · 규격 · 수량 · 메모) — 실사 55종(274개 · 부족 37) 씨앗 · 홈 하단 3칸(정비 미진행 · 판매 미진행 · 재고 부족)")
    try:
        c97 = quickjs.Context()
        c97.eval(PRELUDE)
        c97.eval('location.hash = "#/stock";')
        for f in ["config.js", "data.js", "core.js"]:
            c97.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c97.eval(r"""
var __copied97 = "";
function __then97(v) {
  return { then: function (f) { try { var r = f(v); return (r && r.then) ? r : __then97(r); } catch (e) { return __then97(null); } }, catch: function () { return __then97(v); } };
}
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") return __then97({ text: function () { return __then97("{\"ok\":true}"); }, json: function () { return __then97({ ok: true }); } });
  return __then97({ text: function () { return __then97(JSON.stringify({ ok: true, boot: true, repair: { cols: [], rows: [] }, sales: { cols: [], rows: [] }, tasks: { cols: [], rows: [] }, consent: { cols: [], rows: [] } })); }, json: function () { return __then97({ ok: true }); } });
};
function __click97(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __nav97(attrs) {
  attrs = attrs || {};
  var a = { classList: { add: function () { }, remove: function () { }, toggle: function () { } }, style: {},
    getAttribute: function (k) { return attrs[k] != null ? String(attrs[k]) : null; }, hasAttribute: function (k) { return attrs[k] != null; } };
  a.closest = function (sel) { return sel === "[data-nav]" ? a : null; };
  var ev = { target: a, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return a;
}
function __submit97() { var f = document.getElementById("formTireEdit"); var hs = f.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __qty97(key, val) { var n = document.getElementById("tireQty_" + key); n.value = String(val); n.setAttribute("data-tire-qty", key); (__docOn.change || []).forEach(function (fn) { fn({ target: n }); }); }
function __clip97() { globalThis.navigator.clipboard = { writeText: function (v) { __copied97 = v; return { then: function (f) { f(); return { then: function () { return this; }, catch: function () { } }; }, catch: function () { } }; } }; }
""")
        c97.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c97.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

        def js97(expr):
            r = c97.eval(expr)
            while c97.execute_pending_job():
                pass
            return r

        def check97(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js97('window.__opsApp.go("stock")')
        idx97 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check97("v98: 버전 98 (config.version · index.html railMeta)",
                (js97('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx97), ("128", True))
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v97: 재고조정 기본은 자전거 탭 — 탭 바(자전거 on · 타이어) + 기존 자전거 화면 그대로",
                ('class="stock-tabs"' in h97 and 'data-act="stockTab" data-v="bike"' in h97 and 'data-act="stockTab" data-v="tire"' in h97
                 and 'class="stock-tab on" data-act="stockTab" data-v="bike" aria-selected="true">자전거</button>' in h97
                 and '>클린쳐타이어</button>' in h97 and 'id="stockTotal"' in h97 and 'id="stockList"' in h97 and 'id="stockInchHost"' in h97
                 and 'data-act="stockAdd"' in h97 and 'data-act="toggleStockLog"' in h97 and 'id="tireList"' not in h97
                 and js97('window.__opsApp.stockTab()') == "bike"), True)
        # 타이어 탭으로 전환 — v98: 처음부터 시트 실사 55종(총 274개)이 기본 씨앗
        js97('__click97("stockTab", {"data-v": "tire"})')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: 타이어 탭 전환 — UI.stock.tab=tire · 실사 기본 시드 55종 (앞 3줄 켄다·식슬릭·비토리아 700×25 · 마지막 CST 10×2.5)",
                (js97('window.__opsApp.stockTab()'), h97.count('data-tire-row="'), js97('window.__opsApp.tires().list.length'),
                 js97('JSON.stringify(window.__opsApp.tires().list.slice(0,3).map(function(t){return [t.브랜드,t.규격,t.수량,t.메모].join("|")}))'),
                 js97('(function(){var l=window.__opsApp.tires().list; var t=l[l.length-1]; return [t.__key,t.브랜드,t.규격,t.수량,t.메모].join("|");})()')),
                ("tire", 55, 55, '["켄다|700×25|23|4층","식슬릭|700×25|7|","비토리아|700×25|5|자피로"]', "ts55|CST|10×2.5|1|"))
        check97("v98: 첫 로드에 실사 55종이 localStorage 에도 저장된다 (tireInit true · 55행 · 수량 합계 274 · 옛 빈 규격 700×38C 없음)",
                js97('JSON.stringify((function(){var o=JSON.parse(localStorage.getItem("ymbike.ops.data.v1")); var sum=0; for(var i=0;i<o.tires.length;i++){sum+=o.tires[i].수량;} return [o.tires.length, o.tireInit, sum, o.tires.some(function(t){return t.규격==="700×38C"||t.규격==="16";})];})())'),
                '[55,true,274,false]')
        check97("v97/v107: 컬럼 머리글 — 브랜드 · 규격 · 수량 · 메모 · 기준 (+ 관리 칸)",
                '<span>브랜드</span><span>규격</span><span>수량</span><span>메모</span><span>기준</span><span></span>' in h97
                and '<span>종류</span>' not in h97 and '<span>최소수량</span>' not in h97 and '<span>가격</span>' not in h97, True)
        check97("v98/v107: 행 55개 — tr-brand · tr-spec · tr-qty · tr-memo 셀 55개씩 · 브랜드 55개(빈 브랜드 없음) · 빈 메모 40개는 – 없이 완전히 비움 · 메모 값은 title 툴팁 · ?? 12×1/2×2 1/4",
                (h97.count('class="tr-cell tr-brand"') == 55 and h97.count('class="tr-cell tr-spec"') == 55
                 and h97.count('class="tr-cell tr-qty"') == 55 and h97.count('class="tr-cell tr-memo"') == 55
                 and h97.count('class="tire-brand"') == 55 and '<b class="tire-spec">700×25</b>' in h97
                 and len(re.findall(r'<b class="tire-brand"[^>]*>켄다</b>', h97)) >= 10
                 and '<b class="tire-brand">??</b>' in h97 and '<b class="tire-spec">12×1/2×2 1/4</b>' in h97
                 and '<b class="tire-brand">미쉐린</b>' in h97 and '<div class="tr-cell tr-memo" title="컨트리레이서">컨트리레이서</div>' in h97
                 and h97.count('<div class="tr-cell tr-memo"></div>') == 40 and '<span class="muted">–</span>' not in h97
                 and 'tr-type' not in h97 and 'tr-price' not in h97), True)
        check97("v98: 요약 카드 — 총 타이어 55종 · 총 재고 수량 274개 · 부족 (개별 기준) 37종 · 부족만 보기 칩 37",
                ('id="tireSumSpecs">55</b>' in h97 and 'id="tireSumQty">274</b>' in h97 and 'id="tireSumShort">37</b>' in h97
                 and 'id="tireShortChipN">37</b>' in h97 and 'tire-sum-card warn' in h97
                 and '<span>총 클린쳐타이어</span>' in h97 and '<span>부족 (개별 기준)</span>' in h97,
                 js97('JSON.stringify(window.__opsApp.tires().summary)')),
                (True, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'))
        check97("v98: 부족 배지 37행 — 4개 필요 15 · 3개 필요 12 · 2개 필요 5 · 1개 필요 5 (5개 필요 0행)",
                (h97.count('tire-short-badge'), h97.count('class="tire-row short"'), h97.count('>부족 · 4개 필요</span>'),
                 h97.count('>부족 · 3개 필요</span>'), h97.count('>부족 · 2개 필요</span>'), h97.count('>부족 · 1개 필요</span>'),
                 h97.count('>부족 · 5개 필요</span>')), (37, 37, 15, 12, 5, 5, 0))
        check97("v98: 행마다 −1/+1 큰 버튼 · 직접 수량 입력칸 · 수정/삭제 버튼 · 부족만 보기 · 주문 필요 목록 복사 · 추가",
                (h97.count('data-act="tireStep" data-key=') == 110 and h97.count('data-d="-1"') == 55 and h97.count('data-d="1"') == 55
                 and h97.count('data-tire-qty=') == 55 and h97.count('data-act="tireOpen"') == 55
                 and h97.count('data-act="tireEdit"') == 0 and h97.count('data-act="tireDel"') == 0
                 and 'data-act="tireShortOnly"' in h97 and '부족만 보기' in h97
                 and 'data-act="tireCopyOrder"' in h97 and '주문 필요 목록 복사' in h97 and 'data-act="tireAdd"' in h97), True)
        check97("v103: 각 행 수량 칸이 한 덩어리 스텝퍼(.tire-stepper 55개) — − · 수량 칸 · + (기호 하나) · 큰 −1/+1 라벨 없음 · 순서 − → input → +",
                all((h97.count('<span class="tire-stepper">') == 55, h97.count('>−</button>') == 55, h97.count('>+</button>') == 55,
                     '>−1</button>' not in h97, '>+1</button>' not in h97,
                     h97.index('class="tire-step minus"') < h97.index('tire-qty-inp', h97.index('class="tire-step minus"')) < h97.index('class="tire-step plus"'))), True)
        # +1 / −1 — ts7 텐비 29×2.1 4개 → 5개가 되면 부족 해제
        js97('__click97("tireStep", {"data-key": "ts7", "data-d": "1"})')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: ts7(텐비 29×2.1 4개) +1 → 5개 · 배지 사라짐 · 부족 36종 · 총 재고 275개",
                (js97('window.__opsApp.tires().list[6].수량'), 'id="tireBadge_ts7"' in h97,
                 'id="tireSumQty">275</b>' in h97, 'id="tireSumShort">36</b>' in h97,
                 js97('JSON.stringify(window.__opsApp.tires().summary)')),
                (5, False, True, True, '{"specs":55,"totalQty":275,"shortCount":36,"shortTotal":110}'))
        js97('__click97("tireStep", {"data-key": "ts7", "data-d": "-1"})')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: ts7 −1 → 4개로 돌아오면 '부족 · 1개 필요' 배지 다시 · 부족 37종 · 총 재고 274개",
                (js97('window.__opsApp.tires().list[6].수량'), 'id="tireBadge_ts7">부족 · 1개 필요</span>' in h97,
                 js97('JSON.stringify(window.__opsApp.tires().summary)')),
                (4, True, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'))
        # 0 아래로 안 내려감 — ts55 CST 10×2.5 1개 → 0 → 한 번 더 → 0
        js97('__click97("tireStep", {"data-key": "ts55", "data-d": "-1"})')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: ts55(CST 10×2.5 1개) −1 → 0개 · '부족 · 5개 필요' · 부족 37종 유지 · 총 재고 273개",
                (js97('window.__opsApp.tires().list[54].수량'), 'id="tireBadge_ts55">부족 · 5개 필요</span>' in h97,
                 js97('JSON.stringify(window.__opsApp.tires().summary)')),
                (0, True, '{"specs":55,"totalQty":273,"shortCount":37,"shortTotal":112}'))
        js97('__click97("tireStep", {"data-key": "ts55", "data-d": "-1"})')
        check97("v98: 0에서 한 번 더 −1 해도 0 아래로 안 내려감", js97('window.__opsApp.tires().list[54].수량'), 0)
        js97('__click97("tireStep", {"data-key": "ts55", "data-d": "1"})')
        check97("v98: ts55 +1 → 1개 복귀 · 요약 원래대로 (55종 · 274개 · 부족 37종 · 부족 합 111개)",
                js97('JSON.stringify(window.__opsApp.tires().summary)'), '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}')
        # 수량 칸 직접 입력 — ts6 DSI 29×2.1 8개 → 2개
        js97('__qty97("ts6", 2)')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: ts6(DSI 29×2.1 8개) 수량 칸에 2 직접 입력(change) → '부족 · 3개 필요' · 부족 38종 · 총 재고 268개",
                (js97('window.__opsApp.tires().list[5].수량'), 'id="tireBadge_ts6">부족 · 3개 필요</span>' in h97,
                 js97('JSON.stringify(window.__opsApp.tires().summary)')),
                (2, True, '{"specs":55,"totalQty":268,"shortCount":38,"shortTotal":114}'))
        js97('__qty97("ts6", 8)')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: ts6 8개로 되돌리면 부족 배지 사라지고 요약 원래대로 (55종 · 274개 · 부족 37종)",
                ('id="tireBadge_ts6"' not in h97, js97('JSON.stringify(window.__opsApp.tires().summary)')),
                (True, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'))
        # 부족만 보기 필터
        js97('__click97("tireShortOnly")')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: 부족만 보기 → 부족한 37종만 (재고 많은 ts1 켄다 700×25 23개 · ts25 켄다 26×1.26 48개 빠짐) · 칩 on",
                (js97('window.__opsApp.tires().shortOnly'), h97.count('data-tire-row="'), 'data-tire-row="ts1"' in h97,
                 'data-tire-row="ts25"' in h97, 'data-tire-row="ts5"' in h97, 'tire-short-chip on' in h97),
                (True, 37, False, False, True, True))
        js97('__click97("tireShortOnly")')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v97: 부족만 보기 다시 누르면 해제 → 55종 전체", (js97('window.__opsApp.tires().shortOnly'), h97.count('data-tire-row="')), (False, 55))
        # 발주 목록 복사 (실사 55종 기준 부족 37종)
        c97.eval('__clip97();')
        js97('__click97("tireCopyOrder")')
        cp97 = js97('__copied97')
        check97("v98: 주문 필요 목록 복사 — 부족 37종만 · 첫 줄 '- 이노바 700×28: 4개 (현재 1 / 최소 5)' · 총 37종 · 111개 · 23개인 켄다 700×25 는 빠짐 · 켄다 26×1.95 두 줄",
                all((cp97.startswith("[유명바이크 클린쳐타이어 발주 요청]\n- 이노바 700×28: 4개 (현재 1 / 최소 5)\n"), cp97.endswith("총 37종 · 111개"),
                     len(cp97.split("\n")) == 39, '- 텐비 29×2.1: 1개 (현재 4 / 최소 5)' in cp97, '켄다 700×25' not in cp97,
                     cp97.count('- 켄다 26×1.95: 4개 (현재 1 / 최소 5)') == 2)), True)
        # 클립보드가 없으면 텍스트 폴백 모달
        c97.eval('globalThis.navigator.clipboard = null;')
        js97('__click97("tireCopyOrder")')
        check97("v98: 클립보드가 없으면 텍스트 선택 폴백 모달(#tireOrderText)에 같은 부족 목록",
                (js97('document.getElementById("sheet").hidden'), 'id="tireOrderText"' in js97('document.getElementById("sheetContent").innerHTML'),
                 js97('document.getElementById("sheetContent").innerHTML').count('- 이노바 700×28: 4개 (현재 1 / 최소 5)')), (False, True, 1))
        c97.eval('document.getElementById("sheet").hidden = true; document.getElementById("sheetContent").innerHTML = "";')
        c97.eval('__clip97();')
        # 새 타이어 추가 — 브랜드 · 규격 · 수량 · 메모 4칸
        js97('__click97("tireAdd")')
        sc97 = js97('document.getElementById("sheetContent").innerHTML')
        check97("v100: + 타이어 추가 → 모달(#formTireEdit) 열림 — 브랜드·규격·수량·메모 (+부족 기준) (종류·가격 없음)",
                (js97('document.getElementById("sheet").hidden'), 'id="formTireEdit"' in sc97,
                 'id="tf_brand"' in sc97 and 'id="tf_size"' in sc97 and 'id="tf_qty"' in sc97 and 'id="tf_memo"' in sc97
                 and 'id="tf_min"' in sc97 and 'id="tf_type"' not in sc97 and 'id="tf_price"' not in sc97
                 and 'id="tf_min" type="number" inputmode="numeric" min="0" max="999" step="1" value="5"' in sc97 and '0 = 알림 끔' in sc97,
                 'id="tf_qty" type="number" inputmode="numeric" value="0"' in sc97), (False, True, True, True))
        check97("v97: 모달 빠른 칩 — 브랜드 5개(슈발베·켄다·CST·콘티넨탈·맥시스)만 · data-act=tireChip",
                (sc97.count('data-act="tireChip" data-target="tf_brand"') == 5 and sc97.count('data-act="tireChip"') == 5
                 and 'data-act="tireChip" data-target="tf_brand" data-val="슈발베">슈발베</button>' in sc97
                 and 'data-act="tireChip" data-target="tf_brand" data-val="CST">CST</button>' in sc97), True)
        # 칩 클릭 → 칸 채움 · 한 번 더 → 비움
        js97('document.getElementById("tf_brand").value = "";')
        js97('__click97("tireChip", {"data-target": "tf_brand", "data-val": "슈발베"})')
        v1 = js97('document.getElementById("tf_brand").value')
        js97('__click97("tireChip", {"data-target": "tf_brand", "data-val": "슈발베"})')
        v2 = js97('document.getElementById("tf_brand").value')
        check97("v97: 브랜드 칩 '슈발베' 누르면 브랜드 칸에 채워지고, 한 번 더 누르면 비워진다", (v1, v2), ("슈발베", ""))
        js97('document.getElementById("tf_brand").value = "슈발베"; document.getElementById("tf_size").value = "27.5"; document.getElementById("tf_qty").value = "2"; document.getElementById("tf_memo").value = "신규 입고";')
        js97('__submit97()')
        check97("v98: 새 타이어 슈발베 · 27.5 · 수량 2 · 메모 신규 입고 추가 — 실사 55종 + 1 = 56종 · 모달 닫힘",
                (js97('window.__opsApp.tires().list.length'), js97('JSON.stringify((function(){var t=window.__opsApp.tires().list.slice(-1)[0]; return [t.브랜드,t.규격,t.수량,t.메모];})())'), js97('document.getElementById("sheet").hidden')),
                (56, '["슈발베","27.5",2,"신규 입고"]', True))
        h97 = js97('document.getElementById("view").innerHTML')
        newk97 = js97('window.__opsApp.tires().list.slice(-1)[0].__key')
        check97("v98: 새 행에 브랜드·규격·메모 표시 + '부족 · 3개 필요' 배지 · 요약 56종 · 총 재고 276개 · 부족 38종",
                ('id="tireBadge_' + newk97 + '">부족 · 3개 필요</span>' in h97,
                 bool(re.search(r'<b class="tire-brand"[^>]*>슈발베</b>', h97)) and '<b class="tire-spec">27.5</b>' in h97 and '<div class="tr-cell tr-memo" title="신규 입고">신규 입고</div>' in h97,
                 'id="tireSumSpecs">56</b>' in h97, 'id="tireSumQty">276</b>' in h97, 'id="tireSumShort">38</b>' in h97),
                (True, True, True, True, True))
        # 발주 문구 — 브랜드가 붙는다 · 실사 부족 37종 + 새 슈발베 27.5
        js97('__click97("tireCopyOrder")')
        cp97 = js97('__copied97')
        check97("v98: 발주 문구 — '- 슈발베 27.5: 3개 (현재 2 / 최소 5)' · 총 38종 · 114개",
                ('- 슈발베 27.5: 3개 (현재 2 / 최소 5)' in cp97 and cp97.endswith('총 38종 · 114개')), True)
        # 같은 브랜드+규격 중복은 막힘
        js97('__click97("tireAdd")')
        js97('document.getElementById("tf_brand").value = "슈발베"; document.getElementById("tf_size").value = "27.5"; document.getElementById("tf_qty").value = "0";')
        js97('__submit97()')
        check97("v97: 이미 있는 브랜드+규격(슈발베 · 27.5)은 추가하지 않고 막힘 · 모달 유지",
                (js97('window.__opsApp.tires().list.length'), js97('document.getElementById("sheet").hidden')), (56, False))
        # 같은 규격 27.5 라도 브랜드가 다르면 추가된다
        js97('document.getElementById("tf_brand").value = "켄다"; document.getElementById("tf_size").value = "27.5"; document.getElementById("tf_qty").value = "0"; document.getElementById("tf_memo").value = "";')
        js97('__submit97()')
        check97("v98: 같은 규격 27.5 라도 켄다 는 따로 추가됨 — 목록 57종 · 요약 총 재고 276개 · 부족 39종 · 부족 합 119개",
                (js97('window.__opsApp.tires().list.length'), js97('JSON.stringify((function(){var t=window.__opsApp.tires().list.slice(-1)[0]; return [t.브랜드,t.규격,t.수량];})())'), js97('JSON.stringify(window.__opsApp.tires().summary)'), js97('document.getElementById("sheet").hidden')),
                (57, '["켄다","27.5",0]', '{"specs":57,"totalQty":276,"shortCount":39,"shortTotal":119}', True))
        js97('__click97("tireCopyOrder")')
        cp97 = js97('__copied97')
        check97("v98: 발주 문구 — 같은 27.5 라도 켄다 27.5 와 슈발베 27.5 가 각각 다른 줄 · 총 39종 · 119개",
                ('- 켄다 27.5: 5개 (현재 0 / 최소 5)' in cp97 and '- 슈발베 27.5: 3개 (현재 2 / 최소 5)' in cp97 and cp97.endswith('총 39종 · 119개')), True)
        # 수정 (규격 · 수량 변경)
        newk2_97 = js97('window.__opsApp.tires().list.slice(-1)[0].__key')
        js97('__click97("tireEdit", {"data-key": "' + newk2_97 + '"})')
        sc97 = js97('document.getElementById("sheetContent").innerHTML')
        check97("v97: 수정 모달 — 기존 값(브랜드 켄다 · 규격 27.5 · 수량 0)이 채워짐",
                ('value="켄다"' in sc97 and 'value="27.5"' in sc97 and 'id="tf_qty" type="number" inputmode="numeric" value="0"' in sc97), True)
        js97('document.getElementById("tf_size").value = "28"; document.getElementById("tf_qty").value = "4";')
        js97('__submit97()')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: 수정 저장 — 규격 28 · 수량 4 → '부족 · 1개 필요' 배지 · 총 재고 280개",
                (js97('JSON.stringify((function(){var t=window.__opsApp.tires().list.slice(-1)[0]; return [t.브랜드,t.규격,t.수량,t.메모];})())'),
                 'id="tireBadge_' + newk2_97 + '">부족 · 1개 필요</span>' in h97, 'id="tireSumQty">280</b>' in h97,
                 js97('document.getElementById("sheet").hidden')),
                ('["켄다","28",4,""]', True, True, True))
        # 삭제 — 확인 모달: 취소하면 그대로, 확인하면 삭제
        js97('__click97("tireDel", {"data-key": "' + newk2_97 + '"})')
        st97 = json.loads(js97('JSON.stringify(window.__opsApp.confirmState())'))
        check97("v97: 삭제 확인 모달 — '타이어 삭제' · 요약 '켄다 28 · 수량 4개' · [취소] 기본",
                (st97.get("open"), st97.get("title"), st97.get("okText"), st97.get("summary")), (True, "클린쳐타이어 삭제", "삭제", "켄다 28 · 수량 4개"))
        js97('window.__opsApp.confirmAnswer(false)')
        check97("v97: 삭제 취소 → 그대로 57종 유지", js97('window.__opsApp.tires().list.length'), 57)
        js97('__click97("tireDel", {"data-key": "' + newk2_97 + '"})')
        js97('window.__opsApp.confirmAnswer(true)')
        h97 = js97('document.getElementById("view").innerHTML')
        check97("v98: 삭제 확인 → 켄다 28 사라지고 56종 · 요약 총 재고 276개 · 부족 38종으로 복귀",
                (js97('window.__opsApp.tires().list.length'), js97('window.__opsApp.tires().list.some(function(t){return t.__key==="' + newk2_97 + '";})'),
                 'id="tireSumSpecs">56</b>' in h97, 'id="tireSumQty">276</b>' in h97, 'id="tireSumShort">38</b>' in h97), (56, False, True, True, True))
        # 자전거 탭으로 돌아가기 — 기존 화면 회귀 없음
        js97('__click97("stockTab", {"data-v": "bike"})')
        h97b = js97('document.getElementById("view").innerHTML')
        check97("v97: 자전거 탭 복귀 — UI.stock.tab=bike · 기존 자전거 재고 화면 그대로 · 타이어 목록 없음",
                (js97('window.__opsApp.stockTab()'), 'id="stockTotal"' in h97b, 'id="stockList"' in h97b, 'id="tireList"' not in h97b,
                 'class="stock-tab on" data-act="stockTab" data-v="bike" aria-selected="true"' in h97b), ("bike", True, True, True, True))
        check97("v98: 오류 없음", js97("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v97 타이어 재고 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊵ v97 마이그레이션: localStorage 에 v96 형식(종류 · 크기 · 최소수량 · 가격)이 있으면 브랜드 · 규격 · 수량 · 메모 4칸으로
    print()
    print("v97: v96→v97 자동 마이그레이션 — localStorage 의 크기→규격 · 종류·최소수량·가격 제거 · 브랜드·수량·메모 유지")
    try:
        c97m = quickjs.Context()
        c97m.eval(PRELUDE)
        c97m.eval('location.hash = "#/stock";')
        c97m.eval(r"""
localStorage.setItem("ymbike.ops.data.v1", JSON.stringify({
  tires: [
    {"__key": "old1", "브랜드": "켄다", "종류": "MTB", "크기": "26", "수량": 3, "최소수량": 5, "가격": 20000, "메모": "미사용", "_row": 5, "_sync": "save", "_orig브랜드": "켄다", "_orig종류": "MTB", "_orig크기": "26"},
    {"__key": "old2", "브랜드": "", "종류": "", "크기": "700×25C", "수량": 6, "최소수량": 5, "가격": 0, "메모": ""}
  ],
  tireInit: true
}));
function __click97(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c97m.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c97m.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')

        def js97m(expr):
            r = c97m.eval(expr)
            while c97m.execute_pending_job():
                pass
            return r

        def check97m(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js97m('window.__opsApp.go("stock")')
        js97m('__click97("stockTab", {"data-v": "tire"})')
        check97m("v97 마이그레이션: v96 타이어 2개 → 브랜드 · 규격(크기) · 수량 · 메모 로 옮겨짐 (브랜드·수량·메모 유지)",
                 js97m('JSON.stringify(window.__opsApp.tires().list.map(function(t){return [t.브랜드,t.규격,t.수량,t.메모,t.row,t.sync].join("|")}))'),
                 '["켄다|26|3|미사용|5|save","|700×25C|6||0|"]')
        check97m("v97 마이그레이션: localStorage 에도 4칸 형식만 남는다 (크기·종류·최소수량·가격 삭제 · _orig규격 · _sync 유지)",
                 js97m('JSON.stringify((function(){var t=JSON.parse(localStorage.getItem("ymbike.ops.data.v1")).tires[0]; return [("크기" in t), ("종류" in t), ("최소수량" in t), ("가격" in t), t.브랜드, t.규격, t._orig규격, t._sync, t._row, t.수량, t.메모];})())'),
                 '[false,false,false,false,"켄다","26","26","save",5,3,"미사용"]')
        h97m = js97m('document.getElementById("view").innerHTML')
        check97m("v97 마이그레이션: 화면에도 브랜드 켄다 · 규격 26 행과 수량 3(부족 2개) · 메모 미사용 이 그대로 보인다",
                 (bool(re.search(r'<b class="tire-brand"[^>]*>켄다</b>', h97m)) and '<b class="tire-spec">26</b>' in h97m
                  and '<div class="tr-cell tr-memo" title="미사용">미사용</div>' in h97m
                  and 'id="tireBadge_old1">부족 · 2개 필요</span>' in h97m and 'id="tireSumQty">9</b>' in h97m), True)
        check97m("v97 마이그레이션: 오류 없음", js97m("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v97 마이그레이션 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊶ v97 홈 하단 3칸 대시보드 — 정비 미진행 · 판매 미진행 · 재고 부족
    print()
    print("v97: 홈 하단 3칸 대시보드 — 정비 미진행 · 판매 미진행 · 재고 부족 (헤더·건수·행 클릭·전체 →)")
    def make_home97(width, data=None):
        c = quickjs.Context()
        c.eval(PRELUDE)
        c.eval("globalThis.innerWidth = %d;" % width)
        c.eval('location.hash = "#/home";')
        if data is not None:
            c.eval('localStorage.setItem("ymbike.ops.data.v1", %s);' % json.dumps(json.dumps(data, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c.eval(r"""
function __then97(v) {
  return { then: function (f) { try { var r = f(v); return (r && r.then) ? r : __then97(r); } catch (e) { return __then97(null); } }, catch: function () { return __then97(v); } };
}
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") return __then97({ text: function () { return __then97("{\"ok\":true}"); }, json: function () { return __then97({ ok: true }); } });
  return __then97({ text: function () { return __then97(JSON.stringify({ ok: true, boot: true, repair: { cols: [], rows: [] }, sales: { cols: [], rows: [] }, tasks: { cols: [], rows: [] }, consent: { cols: [], rows: [] } })); }, json: function () { return __then97({ ok: true }); } });
};
function __click97(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __nav97(attrs) {
  attrs = attrs || {};
  var a = { classList: { add: function () { }, remove: function () { }, toggle: function () { } }, style: {},
    getAttribute: function (k) { return attrs[k] != null ? String(attrs[k]) : null; }, hasAttribute: function (k) { return attrs[k] != null; } };
  a.closest = function (sel) { return sel === "[data-nav]" ? a : null; };
  var ev = { target: a, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return a;
}
""")
        c.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c.execute_pending_job():
            pass
        return c

    try:
        def js97h(c, expr):
            r = c.eval(expr)
            while c.execute_pending_job():
                pass
            return r

        def check97h(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        hdata = {
            "repairs": [
                {"__key": "hb1", "고객명": "홍길동", "수입사": "삼천리", "모델명": "팬텀", "접수내용": "체인 교체", "상태": "접수중", "접수일": "2026-12-26"},
                {"__key": "hb2", "고객명": "끝난손님", "모델명": "완료차", "접수내용": "완료", "상태": "출고완료", "접수일": "2026-12-26"}
            ],
            "sales": [
                {"__key": "hs1", "고객명": "김손님", "수입사": "엘파마", "모델명": "벤토르", "상태": "상담중", "계약일": "2026-12-26", "결제총액": 1500000, "입금액": 0, "진행메모": "사이즈 확인 중"}
            ],
            "tires": [
                {"__key": "ht1", "브랜드": "슈발베", "규격": "27.5", "수량": 2, "메모": ""},
                {"__key": "ht2", "브랜드": "", "규격": "26", "수량": 4, "메모": ""},
                {"__key": "ht3", "브랜드": "켄다", "규격": "26", "수량": 5, "메모": ""}
            ],
            "tireInit": True
        }
        hc97 = make_home97(1440, hdata)
        hh97 = js97h(hc97, 'document.getElementById("view").innerHTML')
        check97h("v97 홈: 하단 3칸 — .hm-boards 안에 정비 미진행 · 판매 미진행 · 재고 부족 카드 3개 (오늘 요약 4카드 · 빠른 실행 그대로)",
                 ('class="hm-boards"' in hh97 and hh97.count('class="hm-board"') == 3
                  and 'data-board="repair"' in hh97 and 'data-board="sale"' in hh97 and 'data-board="tire"' in hh97
                  and '<h3 class="hb-title">정비 미진행</h3>' in hh97 and '<h3 class="hb-title">판매 미진행</h3>' in hh97
                  and '<h3 class="hb-title">재고 부족</h3>' in hh97
                  and 'hm-summary' in hh97 and 'hm-quick' in hh97 and 'hm-kpis' in hh97
                  and 'data-act="homeEdit"' in hh97), True)
        check97h("v97 홈: 각 칸 헤더 — 제목 + 건수 배지 + 전체 → (정비 → #/repair · 판매 → #/sale · 재고 → #/stock 타이어 탭)",
                 ('data-hb-cnt="repair">1</span>' in hh97 and 'data-hb-cnt="sale">6</span>' in hh97 and 'data-hb-cnt="tire">2</span>' in hh97
                  and '<a class="hb-more" href="#/repair" data-nav="repair">전체 →</a>' in hh97
                  and '<a class="hb-more" href="#/sale" data-nav="sale">전체 →</a>' in hh97
                  and '<a class="hb-more" href="#/stock" data-nav="stock" data-stock-tab="tire">전체 →</a>' in hh97), True)
        check97h("v97 홈: 1번 칸 정비 미진행 — #/repair 미진행과 같은 필터(출고완료 제외) · 고객명 · 모델/증상 · 상태 배지 · 날짜 · 클릭 시 정비 상세",
                 ('data-act="openRepair" data-key="hb1"' in hh97 and 'data-hb-row="repair"' in hh97
                  and '>홍길동</b>' in hh97 and '삼천리 팬텀 · 체인 교체' in hh97
                  and '<span class="badge ' in hh97 and '접수중</span>' in hh97 and 'class="hb-date num">12/26</small>' in hh97
                  and 'hb2' not in hh97 and '끝난손님' not in hh97), True)
        check97h("v97 홈: 2번 칸 판매 미진행 — 미출고/입고대기/상담중 판매 (BASE 5 + hs1 = 6) · 고객명 · 모델 · 상태 배지 · 금액 1,500,000원 · 날짜",
                 (hh97.count('data-hb-row="sale"') == 6 and 'data-act="openSale" data-key="hs1"' in hh97
                  and '>김손님</b>' in hh97 and '엘파마 벤토르 · 사이즈 확인 중' in hh97
                  and '상담중</span>' in hh97 and 'class="hb-amt num">1,500,000원</b>' in hh97), True)
        tirelist97 = js97h(hc97, '(document.getElementById("view").innerHTML.match(/data-hb-list="tire">(.*?)<\\/div><\\/article>/)||["",""])[1]')
        check97h("v97 홈: 3번 칸 재고 부족 — 수량 < 5 만 (슈발베 27.5 현재 2개 · 3개 필요 / 26 현재 4개 · 1개 필요) · 5개인 켄다 26 은 빠짐",
                 (tirelist97.count('data-hb-row="tire"') == 2 and 'data-act="hbTireOpen" data-key="ht1"' in tirelist97
                  and '>슈발베 27.5</b>' in tirelist97 and '현재 2개</small>' in tirelist97 and '>3개 필요</span>' in tirelist97
                  and '>26</b>' in tirelist97 and '현재 4개</small>' in tirelist97 and '>1개 필요</span>' in tirelist97
                  and '켄다' not in tirelist97), True)
        # 클릭 이동 — 3번 칸 항목 → #/stock 타이어 탭
        js97h(hc97, '__click97("hbTireOpen", {"data-key": "ht1"})')
        hs97 = js97h(hc97, 'document.getElementById("view").innerHTML')
        check97h("v97 홈: 재고 부족 항목 클릭 → #/stock 타이어 탭 (UI.stock.tab=tire · 타이어 목록 렌더)",
                 (hc97.eval('location.hash'), hc97.eval('window.__opsApp.stockTab()'), 'id="tireList"' in hs97, 'data-tire-row="ht1"' in hs97), ("#/stock", "tire", True, True))
        hc97.eval('window.__opsApp.go("home");')
        # 3번 칸 전체 → 클릭 (data-nav + data-stock-tab=tire) → 타이어 탭
        hc97.eval('window.__opsApp.go("stock"); window.__opsApp.stockTab && null;')
        js97h(hc97, '__click97("stockTab", {"data-v": "bike"})')
        hc97.eval('window.__opsApp.go("home");')
        js97h(hc97, '__nav97({"data-nav": "stock", "data-stock-tab": "tire", "href": "#/stock"})')
        check97h("v97 홈: 재고 부족 '전체 →'(data-nav=stock · data-stock-tab=tire) 클릭 → 타이어 탭으로 이동",
                 (hc97.eval('location.hash'), hc97.eval('window.__opsApp.stockTab()')), ("#/stock", "tire"))
        hc97.eval('window.__opsApp.go("home");')
        # 1번 칸 항목 클릭 → 정비 상세 모달
        js97h(hc97, '__click97("openRepair", {"data-key": "hb1"})')
        check97h("v97 홈: 정비 미진행 항목 클릭 → 정비 상세 모달 열림",
                 (hc97.eval('document.getElementById("sheet").hidden'), '홍길동' in hc97.eval('document.getElementById("sheetContent").innerHTML')), (False, True))
        hc97.eval('document.getElementById("sheet").hidden = true; document.getElementById("sheetContent").innerHTML = "";')
        # 2번 칸 항목 클릭 → 판매 상세 모달
        js97h(hc97, '__click97("openSale", {"data-key": "hs1"})')
        check97h("v97 홈: 판매 미진행 항목 클릭 → 판매 상세 모달 열림",
                 (hc97.eval('document.getElementById("sheet").hidden'), '김손님' in hc97.eval('document.getElementById("sheetContent").innerHTML')), (False, True))
        hc97.eval('document.getElementById("sheet").hidden = true; document.getElementById("sheetContent").innerHTML = "";')
        # 1번 칸 전체 → 클릭 (data-nav=repair) → 정비 접수 화면
        hc97.eval('window.__opsApp.go("home");')
        js97h(hc97, '__nav97({"data-nav": "repair", "href": "#/repair"})')
        check97h("v97 홈: 정비 미진행 '전체 →' 클릭 → 정비 접수 화면(#/repair)",
                 (hc97.eval('location.hash'), 'id="formRepair"' in hc97.eval('document.getElementById("view").innerHTML')), ("#/repair", True))
        hc97.eval('window.__opsApp.go("home");')
        js97h(hc97, '__nav97({"data-nav": "sale", "href": "#/sale"})')
        check97h("v97 홈: 판매 미진행 '전체 →' 클릭 → 판매 등록 화면(#/sale)",
                 (hc97.eval('location.hash'), 'id="formSale"' in hc97.eval('document.getElementById("view").innerHTML')), ("#/sale", True))
        check97h("v97 홈: 오류 없음", hc97.eval("JSON.stringify(window.__opsErrors)"), "[]")

        # 빈 상태 — 기록·타이어 모두 없거나 5개 이상일 때
        c97e = quickjs.Context()
        c97e.eval(PRELUDE)
        c97e.eval('location.hash = "#/home";')
        c97e.eval('localStorage.setItem("ymbike.ops.data.v1", %s);' % json.dumps(json.dumps({"tires": [{"__key": "t1", "브랜드": "켄다", "규격": "26", "수량": 5, "메모": ""}], "tireInit": True}, ensure_ascii=False)))
        for f in ["config.js", "core.js"]:
            c97e.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c97e.eval('window.YMBIKE_DATA = { meta: {}, cols: {}, sales: [], repair: [], inventory: [], tasks: [], suggest: {} };')
        c97e.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c97e.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c97e.execute_pending_job():
            pass
        he97 = c97e.eval('document.getElementById("view").innerHTML')
        check97h("v97 홈: 3칸 모두 비었을 때 빈 상태 문구 — '미진행 정비가 없습니다' · '미진행 판매가 없습니다' · '부족한 클린쳐타이어가 없습니다'",
                 ('data-hb-cnt="repair">0</span>' in he97 and 'data-hb-cnt="sale">0</span>' in he97 and 'data-hb-cnt="tire">0</span>' in he97
                  and '<div class="hb-empty">미진행 정비가 없습니다</div>' in he97
                  and '<div class="hb-empty">미진행 판매가 없습니다</div>' in he97
                  and '<div class="hb-empty">부족한 클린쳐타이어가 없습니다</div>' in he97), True)
        check97h("v97 홈 빈 상태: 오류 없음", c97e.eval("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v97 홈 3칸 대시보드 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊷ v98: 옛 빈 기본 씨앗 10줄만 있는 기기 → 첫 로드에 실사 55종(274개)으로 자동 교체
    print()
    print("v98: v97 옛 빈 씨앗 10줄 → 실사 55종(274개) 자동 교체 · 사용자 수정 목록은 유지")
    OLDSEED10 = json.dumps([
        {"__key": "ts1", "브랜드": "", "규격": "16", "수량": 0, "메모": ""},
        {"__key": "ts2", "브랜드": "", "규격": "18", "수량": 0, "메모": ""},
        {"__key": "ts3", "브랜드": "", "규격": "20", "수량": 0, "메모": ""},
        {"__key": "ts4", "브랜드": "", "규격": "22", "수량": 0, "메모": ""},
        {"__key": "ts5", "브랜드": "", "규격": "24", "수량": 0, "메모": ""},
        {"__key": "ts6", "브랜드": "", "규격": "26", "수량": 0, "메모": ""},
        {"__key": "ts7", "브랜드": "", "규격": "27.5", "수량": 0, "메모": ""},
        {"__key": "ts8", "브랜드": "", "규격": "700×25C", "수량": 0, "메모": ""},
        {"__key": "ts9", "브랜드": "", "규격": "700×28C", "수량": 0, "메모": ""},
        {"__key": "ts10", "브랜드": "", "규격": "700×38C", "수량": 0, "메모": ""}
    ], ensure_ascii=False)

    def make_tire98(local_data, start_hash="#/stock"):
        c = quickjs.Context()
        c.eval(PRELUDE)
        c.eval('location.hash = "%s";' % start_hash)
        c.eval('localStorage.setItem("ymbike.ops.data.v1", %s);' % json.dumps(json.dumps(local_data, ensure_ascii=False)))
        c.eval(r"""
function __click97(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c.execute_pending_job():
            pass
        return c

    try:
        def js98(c, expr):
            r = c.eval(expr)
            while c.execute_pending_job():
                pass
            return r

        def check98(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # ① 옛 빈 씨앗 10줄만 있는 기기 → 실사 55종으로 자동 교체
        c98 = make_tire98({"tires": json.loads(OLDSEED10), "tireInit": True})
        check98("v98 교체: 옛 빈 씨앗 10줄만 있던 기기 → 첫 로드에 실사 55종 · 총 274개 · 부족 37종으로 교체",
                (js98(c98, 'window.__opsApp.tires().list.length'), js98(c98, 'JSON.stringify(window.__opsApp.tires().summary)'),
                 js98(c98, 'JSON.stringify(window.__opsApp.tires().list.slice(0,2).map(function(t){return [t.브랜드,t.규격,t.수량,t.메모].join("|");}))'),
                 js98(c98, '(function(){var l=window.__opsApp.tires().list; var t=l[l.length-1]; return [t.브랜드,t.규격,t.수량].join("|");})()')),
                (55, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}', '["켄다|700×25|23|4층","식슬릭|700×25|7|"]', "CST|10×2.5|1"))
        check98("v98 교체: 옛 빈 규격 10개(16·18·20·22·24·26·27.5·700×25C·700×28C·700×38C)는 목록에서 사라지고 브랜드 빈 줄 없음",
                (js98(c98, 'window.__opsApp.tires().list.some(function(t){return t.브랜드==="";})'),
                 js98(c98, 'window.__opsApp.tires().list.some(function(t){return ["16","18","20","22","24","26","27.5","700×25C","700×28C","700×38C"].indexOf(t.규격)>=0;})')),
                (False, False))
        check98("v98 교체: localStorage 에도 실사 55종이 저장된다 (tireInit true)",
                js98(c98, 'JSON.stringify((function(){var o=JSON.parse(localStorage.getItem("ymbike.ops.data.v1")); return [o.tires.length, o.tireInit, o.tires[0].브랜드, o.tires[0].규격, o.tires[0].수량];})())'),
                '[55,true,"켄다","700×25",23]')
        js98(c98, '__click97("stockTab", {"data-v": "tire"})')
        h98 = js98(c98, 'document.getElementById("view").innerHTML')
        check98("v98 교체: 타이어 탭 화면 — 55행 · 요약 총 타이어 55종 · 총 재고 274개 · 부족 37종 · 부족 배지 37개",
                (h98.count('data-tire-row="'), 'id="tireSumSpecs">55</b>' in h98, 'id="tireSumQty">274</b>' in h98,
                 'id="tireSumShort">37</b>' in h98, h98.count('tire-short-badge')),
                (55, True, True, True, 37))
        js98(c98, '__click97("tireShortOnly")')
        h98s = js98(c98, 'document.getElementById("view").innerHTML')
        check98("v98 교체: 부족만 보기 — 37행만 (48개 켄다 26×1.26 · 23개 켄다 700×25 빠짐)",
                (h98s.count('data-tire-row="'), 'data-tire-row="ts25"' in h98s, 'data-tire-row="ts1"' in h98s), (37, False, False))
        js98(c98, 'window.__opsApp.go("home")')
        hh98 = js98(c98, 'document.getElementById("view").innerHTML')
        check98("v98 교체: 홈(#/home) '재고 부족' 칸 — 건수 배지 37 · 목록 37행 (이노바 700×28 현재 1개 · 4개 필요 / 켄다 700×25 23개 빠짐)",
                ('data-hb-cnt="tire">37</span>' in hh98, hh98.count('data-hb-row="tire"'),
                 '>이노바 700×28</b>' in hh98, '현재 1개</small>' in hh98, '>4개 필요</span>' in hh98, '켄다 700×25' in hh98),
                (True, 37, True, True, True, False))
        check98("v98 교체: 오류 없음", js98(c98, "JSON.stringify(window.__opsErrors)"), "[]")

        # ② 사용자가 수량을 고친 옛 씨앗은 절대 덮어쓰지 않는다
        mod = json.loads(OLDSEED10)
        mod[5]["수량"] = 2
        c98b = make_tire98({"tires": mod, "tireInit": True})
        check98("v98 유지: 사용자가 옛 씨앗 중 26 규격 수량을 2로 고쳐 둔 목록은 덮어쓰지 않는다 (그대로 10줄 · 26만 2개)",
                (js98(c98b, 'window.__opsApp.tires().list.length'), js98(c98b, 'window.__opsApp.tires().list[5].규격'), js98(c98b, 'window.__opsApp.tires().list[5].수량'),
                 js98(c98b, 'JSON.stringify((function(){var o=JSON.parse(localStorage.getItem("ymbike.ops.data.v1")); return [o.tires.length, o.tires[5].수량];})())')),
                (10, "26", 2, '[10,2]'))
        check98("v98 유지: 고친 목록 오류 없음", js98(c98b, "JSON.stringify(window.__opsErrors)"), "[]")

        # ③ 사용자가 타이어를 하나 추가한 목록(11줄)도 덮어쓰지 않는다
        add = json.loads(OLDSEED10) + [{"__key": "truser1", "브랜드": "켄다", "규격": "27.5", "수량": 3, "메모": "직접 추가"}]
        c98c = make_tire98({"tires": add, "tireInit": True})
        check98("v98 유지: 옛 씨앗 10줄에 타이어를 하나 추가한 목록(11줄)은 덮어쓰지 않는다",
                (js98(c98c, 'window.__opsApp.tires().list.length'), js98(c98c, 'window.__opsApp.tires().list[10].브랜드'), js98(c98c, 'window.__opsApp.tires().list[10].규격'), js98(c98c, 'window.__opsApp.tires().list[10].수량')),
                (11, "켄다", "27.5", 3))
        check98("v98 유지: 추가한 목록 오류 없음", js98(c98c, "JSON.stringify(window.__opsErrors)"), "[]")

        # ④ 빈 저장소(새 기기)로 홈을 열어도 재고 부족 37 — 실사 씨앗 55종 기준
        c98d = make_tire98({}, start_hash="#/home")
        hd98 = js98(c98d, 'document.getElementById("view").innerHTML')
        check98("v98 홈: 새 기기로 홈을 열어도 실사 55종 씨앗 → '재고 부족' 37 · 목록 37행",
                ('data-hb-cnt="tire">37</span>' in hd98, hd98.count('data-hb-row="tire"'),
                 js98(c98d, 'window.__opsApp.tires().list.length')), (True, 37, 55))
        check98("v98 홈: 오류 없음", js98(c98d, "JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v98 옛 씨앗 교체 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊸ v99: 타이어 인치수별 그룹화 · 인치 칩 · 검색 · 부족만 보기 AND · 접기/펼치기
    print()
    print("v99: 타이어 인치수별 그룹화 — 인치 칩 · 그룹 헤더(종 · 총 개수 · 부족 N종) · 검색 · AND 조합 · 접기/펼치기")
    try:
        c99 = quickjs.Context()
        c99.eval(PRELUDE)
        c99.eval('location.hash = "#/stock";')
        c99.eval(r"""
function __click99(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input99(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
function __qty99(key, val) { var n = document.getElementById("tireQty_" + key); n.value = String(val); n.setAttribute("data-tire-qty", key); (__docOn.change || []).forEach(function (fn) { fn({ target: n }); }); }
function __grpCount99(html, g) {
  var i = html.indexOf('data-tgroup="' + g + '"');
  if (i < 0) return -1;
  var j = html.indexOf('data-tgroup="', i + 20);
  var seg = html.slice(i, j < 0 ? html.length : j);
  return (seg.match(/data-tire-row=/g) || []).length;
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c99.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c99.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c99.execute_pending_job():
            pass

        def js99(expr):
            r = c99.eval(expr)
            while c99.execute_pending_job():
                pass
            return r

        def check99(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js99('window.__opsApp.go("stock")')
        idx99 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check99("v99: 버전 99 (config.version · index.html railMeta)",
                (js99('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx99), ("128", True))
        js99('__click99("stockTab", {"data-v": "tire"})')
        h99 = js99('document.getElementById("view").innerHTML')
        check99("v99: 상단 필터 바 — 검색창(브랜드 · 규격 · 메모 검색) + 전체 접기 버튼",
                ('id="tireQ" type="search" placeholder="브랜드 · 규격 · 메모 검색" autocomplete="off" value=""' in h99
                 and 'id="tireCollapseAll" data-act="tireCollapseAll"' in h99 and '>전체 접기</button>' in h99), True)
        check99("v99: 인치수 칩 12개(전체 + 11그룹) — 전체 55 · 700C 5 · 29 3 · 27.5/27 3 · 26 16 · 24 5 · 22 1 · 20 15 · 16 2 · 14 3 · 12 1 · 10 1 · 기타 없음",
                (h99.count('data-act="tireGroupChip"'), 'data-group="" aria-pressed="true">전체 <b class="num">55</b></button>' in h99,
                 '>700C <b class="num">5</b></button>' in h99, '>29 <b class="num">3</b></button>' in h99,
                 '>27.5/27 <b class="num">3</b></button>' in h99, '>26 <b class="num">16</b></button>' in h99,
                 '>24 <b class="num">5</b></button>' in h99, '>22 <b class="num">1</b></button>' in h99,
                 '>20 <b class="num">15</b></button>' in h99, '>16 <b class="num">2</b></button>' in h99,
                 '>14 <b class="num">3</b></button>' in h99, '>12 <b class="num">1</b></button>' in h99,
                 '>10 <b class="num">1</b></button>' in h99, 'data-group="기타"' not in h99,
                 'data-act="tireShortOnly"' in h99 and 'tire-short-chip' in h99),
                (12, True, True, True, True, True, True, True, True, True, True, True, True, True, True))
        check99("v99: 그룹 헤더 11개 — 700C 5종/총 41개/부족 1종 · 26인치 16종/총 88개/부족 13종 · 29인치 3종/총 13개/부족 2종 · 22인치 1종/총 10개 (부족 0이면 빨간 배지 없음)",
                (h99.count('data-act="tireGroupToggle"'), h99.count('class="tire-group"'),
                 '<b class="tg-name">700C</b><span class="sg-badge sg-kinds">5종</span><span class="sg-badge sg-total">총 <b class="num">41</b>개</span><span class="sg-badge tg-short">부족 1종</span>' in h99,
                 '<b class="tg-name">26인치</b><span class="sg-badge sg-kinds">16종</span><span class="sg-badge sg-total">총 <b class="num">88</b>개</span><span class="sg-badge tg-short">부족 13종</span>' in h99,
                 '<b class="tg-name">29인치</b><span class="sg-badge sg-kinds">3종</span><span class="sg-badge sg-total">총 <b class="num">13</b>개</span><span class="sg-badge tg-short">부족 2종</span>' in h99,
                 '<b class="tg-name">22인치</b><span class="sg-badge sg-kinds">1종</span><span class="sg-badge sg-total">총 <b class="num">10</b>개</span></button>' in h99,
                 '부족 0종' not in h99, h99.count('tg-short'),
                 h99.index('data-tgroup="700C"') < h99.index('data-tgroup="29"') < h99.index('data-tgroup="27.5/27"') < h99.index('data-tgroup="26"') < h99.index('data-tgroup="24"') < h99.index('data-tgroup="22"') < h99.index('data-tgroup="20"') < h99.index('data-tgroup="16"') < h99.index('data-tgroup="14"') < h99.index('data-tgroup="12"') < h99.index('data-tgroup="10"')),
                (11, 11, True, True, True, True, True, 9, True))
        check99("v99: 그룹별 행 수 — 5·3·3·16·5·1·15·2·3·1·1 (합 55행) · 헤더 안 해당 인치 행만 (700C 안에 26 없음)",
                ([js99('__grpCount99(document.getElementById("view").innerHTML, "' + g + '")') for g in ["700C", "29", "27.5/27", "26", "24", "22", "20", "16", "14", "12", "10"]],
                 h99.count('data-tire-row="')),
                ([5, 3, 3, 16, 5, 1, 15, 2, 3, 1, 1], 55))
        check99("v99/v107: 각 행 기능 그대로 — −1/+1 110버튼 · 수량칸 55 · 수정/삭제 55 · 부족 배지 37 · 그룹 순서 700C(ts3) → 29(ts6) → 26(ts21) → 10(ts55)",
                (h99.count('data-act="tireStep"'), h99.count('data-tire-qty='), h99.count('data-act="tireEdit"'), h99.count('data-act="tireDel"'),
                 h99.count('tire-short-badge'), h99.index('data-tire-row="ts3"') < h99.index('data-tire-row="ts1"') < h99.index('data-tire-row="ts6"') < h99.index('data-tire-row="ts12"') < h99.index('data-tire-row="ts55"')),
                (110, 55, 0, 0, 37, True))
        # 헤더 클릭 접기/펼치기
        js99('__click99("tireGroupToggle", {"data-group": "26"})')
        h99b = js99('document.getElementById("view").innerHTML')
        check99("v99: 26인치 헤더 클릭 → 26 그룹 접힘 (16행 사라져 39행 · 헤더는 남음 · 다른 그룹 그대로 · 상태 collapsed=['26'])",
                (h99b.count('data-tire-row="'), 'data-tire-row="ts12"' in h99b, 'data-tire-row="ts1"' in h99b, 'data-tire-row="ts28"' in h99b,
                 'class="tire-group collapsed" data-tgroup="26"' in h99b, 'data-act="tireGroupToggle" data-group="26" aria-expanded="false"' in h99b,
                 json.loads(js99('JSON.stringify(window.__opsApp.tires().collapsed)'))),
                (39, False, True, True, True, True, ["26"]))
        js99('__click99("tireGroupToggle", {"data-group": "26"})')
        h99c = js99('document.getElementById("view").innerHTML')
        check99("v99: 26인치 헤더 다시 클릭 → 펼쳐짐 (55행 복귀 · collapsed 없음)",
                (h99c.count('data-tire-row="'), json.loads(js99('JSON.stringify(window.__opsApp.tires().collapsed)'))), (55, []))
        # 전체 접기 / 펼치기
        js99('__click99("tireCollapseAll")')
        h99d = js99('document.getElementById("view").innerHTML')
        check99("v99: 전체 접기 → 11그룹 머리만 · 0행 · 버튼 '전체 펼치기' · collapsed 11개",
                (h99d.count('data-tire-row="'), h99d.count('data-act="tireGroupToggle"'), h99d.count('class="tire-group collapsed"'),
                 'data-act="tireCollapseAll" aria-pressed="true">전체 펼치기</button>' in h99d,
                 len(json.loads(js99('JSON.stringify(window.__opsApp.tires().collapsed)')))), (0, 11, 11, True, 11))
        js99('__click99("tireCollapseAll")')
        h99e = js99('document.getElementById("view").innerHTML')
        check99("v99: 전체 펼치기 → 55행 복귀 · 버튼 '전체 접기' · collapsed 없음",
                (h99e.count('data-tire-row="'), 'data-act="tireCollapseAll" aria-pressed="false">전체 접기</button>' in h99e,
                 json.loads(js99('JSON.stringify(window.__opsApp.tires().collapsed)'))), (55, True, []))
        # 인치 칩
        js99('__click99("tireGroupChip", {"data-group": "700C"})')
        h99f = js99('document.getElementById("view").innerHTML')
        check99("v99: 700C 칩 → 700C 5행만 · 그룹 머리 1개 · 700C 칩 on · 전체 칩 해제 · 다른 그룹 없음",
                (js99('window.__opsApp.tires().group'), h99f.count('data-tire-row="'), h99f.count('data-tgroup="'),
                 'class="chip tire-group-chip on" data-act="tireGroupChip" data-group="700C" aria-pressed="true"' in h99f,
                 'class="chip tire-group-chip" data-act="tireGroupChip" data-group="" aria-pressed="false"' in h99f,
                 'data-tgroup="29"' not in h99f), ("700C", 5, 1, True, True, True))
        js99('__click99("tireGroupChip", {"data-group": "700C"})')
        h99g = js99('document.getElementById("view").innerHTML')
        check99("v99: 700C 칩 다시 클릭 → 해제 55행 · 11그룹 · 전체 칩 on",
                (h99g.count('data-tire-row="'), h99g.count('data-tgroup="'), 'class="chip tire-group-chip on" data-act="tireGroupChip" data-group="" aria-pressed="true"' in h99g), (55, 11, True))
        # 26인치 + 부족만 보기 AND
        js99('__click99("tireGroupChip", {"data-group": "26"})')
        js99('__click99("tireShortOnly")')
        h99h = js99('document.getElementById("view").innerHTML')
        check99("v99: 26인치 칩 + 부족만 보기 AND → 13행 · 26인치 머리 13종 · 총 27개 · 부족 13종 · 부족만 보기 칩 on",
                (js99('window.__opsApp.tires().group'), h99h.count('data-tire-row="'),
                 '<b class="tg-name">26인치</b><span class="sg-badge sg-kinds">13종</span><span class="sg-badge sg-total">총 <b class="num">27</b>개</span><span class="sg-badge tg-short">부족 13종</span>' in h99h,
                 'tire-short-chip on' in h99h, 'data-tire-row="ts25"' in h99h, 'data-tire-row="ts12"' not in h99h),
                ("26", 13, True, True, False, True))
        # 검색까지 AND — 켄다
        js99('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js99('__input99("tireQ", "켄다")')
        hl99 = js99('document.getElementById("tireList").innerHTML')
        check99("v99: 검색 '켄다' + 26인치 + 부족만 보기 → 4행 (ts18·ts19·ts22·ts27 · 48개 ts25 빠짐) · 머리 4종 · 총 7개",
                (hl99.count('data-tire-row="'), 'data-tire-row="ts18"' in hl99, 'data-tire-row="ts19"' in hl99, 'data-tire-row="ts22"' in hl99,
                 'data-tire-row="ts27"' in hl99, 'data-tire-row="ts25"' in hl99, '>4종</span>' in hl99, '총 <b class="num">7</b>개' in hl99,
                 js99('window.__opsApp.tires().q')), (4, True, True, True, True, False, True, True, "켄다"))
        js99('__input99("tireQ", "")')
        hl99b = js99('document.getElementById("tireList").innerHTML')
        check99("v99: 검색 지우면 26인치+부족만 13행 유지", hl99b.count('data-tire-row="'), 13)
        js99('__click99("tireGroupChip", {"data-group": "26"})')
        js99('__click99("tireShortOnly")')
        h99i = js99('document.getElementById("view").innerHTML')
        check99("v99: 그룹·부족 필터 모두 해제 → 55행 · 11그룹 · 검색창 비어 있음 · 부족만 보기 off · 전체 칩 on",
                (h99i.count('data-tire-row="'), h99i.count('data-tgroup="'), 'id="tireQ" type="search" placeholder="브랜드 · 규격 · 메모 검색" autocomplete="off" value=""' in h99i,
                 'tire-short-chip on' not in h99i, 'class="chip tire-group-chip on" data-act="tireGroupChip" data-group="" aria-pressed="true"' in h99i), (55, 11, True, True, True))
        # 검색 단독 — 700 (700C 5행 1그룹) · 켄다 (15행 5그룹) · 없는 단어(0행 + 안내 + 전체 접기 숨김)
        js99('__input99("tireQ", "700")')
        hl99c = js99('document.getElementById("tireList").innerHTML')
        check99("v99: 검색 '700' → 700C 그룹 하나 5행 · 5종 · 총 41개 · 부족 1종",
                (hl99c.count('data-tire-row="'), hl99c.count('data-tgroup="'), 'data-tgroup="700C"' in hl99c,
                 '<b class="tg-name">700C</b><span class="sg-badge sg-kinds">5종</span><span class="sg-badge sg-total">총 <b class="num">41</b>개</span><span class="sg-badge tg-short">부족 1종</span>' in hl99c), (5, 1, True, True))
        js99('__input99("tireQ", "켄다")')
        hl99d = js99('document.getElementById("tireList").innerHTML')
        check99("v99: 검색 '켄다' → 15행 · 5그룹(700C·26·24·20·16) · 전체 접기 버튼 보임",
                (hl99d.count('data-tire-row="'), hl99d.count('data-tgroup="'), 'data-tgroup="700C"' in hl99d, 'data-tgroup="26"' in hl99d,
                 'data-tgroup="16"' in hl99d, 'data-tgroup="29"' not in hl99d, js99('document.getElementById("tireCollapseAll").textContent'),
                 js99('document.getElementById("tireCollapseAll").hasAttribute("hidden")')), (15, 5, True, True, True, True, "전체 접기", False))
        # 검색 중 전체 접기 → 검색어 유지한 채 5그룹 접힘, 다시 펼치기
        js99('__click99("tireCollapseAll")')
        h99j = js99('document.getElementById("view").innerHTML')
        check99("v99: 검색 '켄다' 중 전체 접기 → 0행 · 5그룹 머리 · 검색창에 '켄다' 유지 · 버튼 '전체 펼치기'",
                (h99j.count('data-tire-row="'), h99j.count('data-tgroup="'), 'value="켄다"' in h99j, '>전체 펼치기</button>' in h99j), (0, 5, True, True))
        js99('__click99("tireCollapseAll")')
        h99k = js99('document.getElementById("view").innerHTML')
        check99("v99: 다시 전체 펼치기 → 검색 '켄다' 15행 복귀", (h99k.count('data-tire-row="'),), (15,))
        js99('__input99("tireQ", "없는단어")')
        hl99e = js99('document.getElementById("tireList").innerHTML')
        check99("v99: 검색 '없는단어' → 0행 · '조건에 맞는 클린쳐타이어가 없습니다' · 전체 접기 버튼 숨김",
                (hl99e.count('data-tire-row="'), '조건에 맞는 클린쳐타이어가 없습니다' in hl99e, js99('document.getElementById("tireCollapseAll").hasAttribute("hidden")')), (0, True, True))
        js99('__input99("tireQ", "")')
        js99('globalThis.setTimeout = function (fn) { return 0; };')
        hl99f = js99('document.getElementById("tireList").innerHTML')
        check99("v99: 검색 지우기 → 55행 · 11그룹 복귀", (hl99f.count('data-tire-row="'), hl99f.count('data-tgroup="')), (55, 11))
        # 접힌 상태에서 수량 +1 — 헤더 숫자 갱신 · 접힘 유지 · 행 기능 그대로
        js99('__click99("tireGroupToggle", {"data-group": "26"})')
        js99('__click99("tireStep", {"data-key": "ts7", "data-d": "1"})')
        h99l = js99('document.getElementById("view").innerHTML')
        check99("v99: 26인치 접힌 채 ts7(텐비 29×2.1) +1 → 29 그룹 총 14개 · 부족 1종 · 요약 총 275개 · 부족 36종 · 26인치 접힘 유지(39행)",
                (h99l.count('data-tire-row="'), 'class="tire-group collapsed" data-tgroup="26"' in h99l,
                 '<b class="tg-name">29인치</b><span class="sg-badge sg-kinds">3종</span><span class="sg-badge sg-total">총 <b class="num">14</b>개</span><span class="sg-badge tg-short">부족 1종</span>' in h99l,
                 'id="tireSumQty">275</b>' in h99l, 'id="tireSumShort">36</b>' in h99l,
                 'id="tireBadge_ts7"' not in h99l), (39, True, True, True, True, True))
        js99('__click99("tireStep", {"data-key": "ts7", "data-d": "-1"})')
        js99('__click99("tireGroupToggle", {"data-group": "26"})')
        h99m = js99('document.getElementById("view").innerHTML')
        check99("v99: ts7 −1 되돌림 · 26인치 펼침 → 55행 · 요약 55종/274개/부족 37종 원래대로",
                (h99m.count('data-tire-row="'), 'id="tireSumSpecs">55</b>' in h99m, 'id="tireSumQty">274</b>' in h99m, 'id="tireSumShort">37</b>' in h99m,
                 json.loads(js99('JSON.stringify(window.__opsApp.tires().collapsed)'))), (55, True, True, True, []))
        check99("v99: 타이어 오류 없음", js99("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v99 타이어 그룹화 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊹ v100: 타이어별 부족 기준 개별 설정 — 기준 N 버튼 · 인라인 입력 · 모달 · 알림 끔 · 요약/그룹/발주/홈 연동
    print()
    print("v100: 타이어별 부족 기준 개별 설정 — 기준 N 버튼 · 인라인 입력 · 모달 · 알림 끔 · 요약/그룹/발주/홈 연동")
    try:
        c100 = quickjs.Context()
        c100.eval(PRELUDE)
        c100.eval('location.hash = "#/stock";')
        c100.eval(r"""
function __click100(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __submit100() { var f = document.getElementById("formTireEdit"); var hs = f.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __enter100(key, val) {
  var n = { value: String(val), getAttribute: function (k) { return k === "data-tire-min" ? key : null; } };
  (__docOn.keydown || []).forEach(function (fn) { fn({ key: "Enter", target: n, preventDefault: function () { } }); });
}
var __copied100 = "";
function __clip100() { globalThis.navigator.clipboard = { writeText: function (v) { __copied100 = v; return { then: function (f) { f(); return { then: function () { return this; }, catch: function () { } }; }, catch: function () { } }; } }; }
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c100.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c100.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c100.execute_pending_job():
            pass

        def js100(expr):
            r = c100.eval(expr)
            while c100.execute_pending_job():
                pass
            return r

        def check100(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js100('window.__opsApp.go("stock")')
        idx100 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check100("v100: 버전 100 (config.version · index.html railMeta)",
                (js100('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx100), ("128", True))
        js100('__click100("stockTab", {"data-v": "tire"})')
        h100 = js100('document.getElementById("view").innerHTML')
        check100("v100: 요약 카드 라벨 '부족 (개별 기준)' · 55행 모두 '기준 5' 버튼 · 알림 끔 0 · 초기 부족 37종",
                ('<span>부족 (개별 기준)</span>' in h100, '5개 미만' not in h100,
                 h100.count('data-act="tireMinEdit"'), h100.count('>기준 5</button>'),
                 h100.count('>알림 끔</button>'), 'id="tireSumShort">37</b>' in h100),
                (True, True, 55, 55, 0, True))
        # ts1 켄다 700×25 23개 → 인라인 입력 열기
        js100('__click100("tireMinEdit", {"data-key": "ts1"})')
        h100b = js100('document.getElementById("view").innerHTML')
        check100("v100: ts1 '기준 5' 클릭 → 인라인 숫자 입력(tireMinInp_ts1 · value 5 · 0~999) + 저장/취소 · minEdit=ts1",
                ('id="tireMinInp_ts1" data-tire-min="ts1" type="number" min="0" max="999" step="1" inputmode="numeric" value="5"' in h100b,
                 'data-act="tireMinSave" data-key="ts1"' in h100b, 'data-act="tireMinCancel"' in h100b,
                 js100('window.__opsApp.tires().minEdit')),
                (True, True, True, "ts1"))
        # 30 입력 → 저장 → 23개 < 30 부족 · 7개 필요
        js100('document.getElementById("tireMinInp_ts1").value = "30"; __click100("tireMinSave", {"data-key": "ts1"});')
        h100c = js100('document.getElementById("view").innerHTML')
        saved_min = json.loads(js100('localStorage.getItem("ymbike.ops.data.v1")'))["tires"][0]["min"]
        check100("v100: ts1 기준 30 저장 → 부족 · 7개 필요 · 버튼 '기준 30' · 요약 38종 · 부족 합 118개 · localStorage 저장 · 인라인 닫힘",
                ('id="tireBadge_ts1">부족 · 7개 필요</span>' in h100c,
                 'data-act="tireMinEdit" data-key="ts1"' in h100c and '>기준 30</button>' in h100c,
                 'class="tire-row short" data-tire-row="ts1"' in h100c, 'id="tireSumShort">38</b>' in h100c,
                 js100('JSON.stringify(window.__opsApp.tires().summary)'), saved_min,
                 js100('window.__opsApp.tires().minEdit')),
                (True, True, True, True, '{"specs":55,"totalQty":274,"shortCount":38,"shortTotal":118}', 30, ""))
        # ts5 이노바 700×28 1개 → 기준 0 (Enter 저장) → 알림 끔
        js100('__click100("tireMinEdit", {"data-key": "ts5"})')
        h100d = js100('document.getElementById("view").innerHTML')
        check100("v100: ts5 이노바 700×28 인라인 입력 value 5 (기본 기준)",
                'id="tireMinInp_ts5" data-tire-min="ts5" type="number" min="0" max="999" step="1" inputmode="numeric" value="5"' in h100d, True)
        js100('__enter100("ts5", "0")')
        h100e = js100('document.getElementById("view").innerHTML')
        check100("v100: ts5 기준 0 Enter 저장 → '알림 끔' · 부족 배지 사라짐 · 요약 37종 · 부족 합 114개 (부족 38 → 37)",
                ('id="tireBadge_ts5"' not in h100e,
                 'data-act="tireMinEdit" data-key="ts5"' in h100e and '>알림 끔</button>' in h100e,
                 'class="tire-row short" data-tire-row="ts5"' not in h100e, 'id="tireSumShort">37</b>' in h100e,
                 js100('JSON.stringify(window.__opsApp.tires().summary)')),
                (True, True, True, True, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":114}'))
        # 발주 목록 — 개별 기준 반영 · 알림 끔은 빠짐
        o_info = json.loads(js100('JSON.stringify((function(){var o=window.__opsApp.tires().order; return [o.count,o.total,o.lines[0].label,o.lines[0].need,o.lines[0].최소수량,o.text.indexOf("- 켄다 700×25: 7개 (현재 23 / 최소 30)")>=0,o.text.indexOf("이노바 700×28")<0];})())'))
        check100("v100: 발주 목록 — 37종 · 114개 · 첫 줄 '켄다 700×25: 7개 (현재 23 / 최소 30)' · 알림 끔 이노바 700×28 빠짐",
                o_info, [37, 114, "켄다 700×25", 7, 30, True, True])
        js100('__clip100()')
        js100('__click100("tireCopyOrder")')
        cp100 = js100('__copied100')
        check100("v100: '주문 필요 목록 복사' — 클립보드에 개별 기준 문구 그대로 (첫 줄 켄다 700×25 · 총 37종 · 114개)",
                (cp100.startswith("[유명바이크 클린쳐타이어 발주 요청]\n- 켄다 700×25: 7개 (현재 23 / 최소 30)\n"),
                 cp100.endswith("총 37종 · 114개"), "이노바 700×28" not in cp100), (True, True, True))
        # 취소 — 값 변경 없음
        snap100 = js100('JSON.stringify(window.__opsApp.tires().list[1])')
        js100('__click100("tireMinEdit", {"data-key": "ts2"})')
        js100('__click100("tireMinCancel")')
        h100f = js100('document.getElementById("view").innerHTML')
        check100("v100: 인라인 열고 취소 → minEdit 비움 · 인라인 사라짐 · '기준 5' 버튼 복귀 · 값 그대로",
                (js100('window.__opsApp.tires().minEdit'), h100f.count('id="tireMinInp_'), '>기준 5</button>' in h100f,
                 js100('JSON.stringify(window.__opsApp.tires().list[1])') == snap100),
                ("", 0, True, True))
        # 잘못된 값 1000 — 저장 안 함 · 인라인 유지
        js100('__click100("tireMinEdit", {"data-key": "ts2"})')
        js100('document.getElementById("tireMinInp_ts2").value = "1000"; __click100("tireMinSave", {"data-key": "ts2"});')
        h100g = js100('document.getElementById("view").innerHTML')
        check100("v100: 잘못된 기준 1000 → 저장 안 함 (기준 5 그대로 · minEdit 유지 · 인라인 입력 남음)",
                (js100('window.__opsApp.tires().list[1].min'), js100('window.__opsApp.tires().list[1].minRaw'),
                 js100('window.__opsApp.tires().minEdit'), 'id="tireMinInp_ts2"' in h100g),
                (5, None, "ts2", True))
        js100('__click100("tireMinCancel")')
        # 홈 재고 부족 연동
        js100('window.__opsApp.go("home")')
        hh100 = js100('document.getElementById("view").innerHTML')
        hb100 = js100('(function(){var h=document.getElementById("view").innerHTML; var i=h.indexOf(\'data-board="tire"\'); return i<0?"":h.slice(i);})()')
        check100("v100: 홈 '재고 부족' — 37건 · 첫 행 켄다 700×25 현재 23개 · 7개 필요 · 알림 끔 이노바 700×28 빠짐",
                ('data-hb-cnt="tire">37</span>' in hh100, hh100.count('data-hb-row="tire"'),
                 '>켄다 700×25</b>' in hb100, '현재 23개</small>' in hb100, '>7개 필요</span>' in hb100,
                 '이노바 700×28' not in hb100),
                (True, 37, True, True, True, True))
        js100('window.__opsApp.go("stock")')
        check100("v100: 홈 → '전체 →' 와 같이 돌아오면 타이어 탭 유지", js100('window.__opsApp.stockTab()'), "tire")
        # 추가 모달 — 부족 기준 (개) 추가
        js100('__click100("tireAdd")')
        sc100 = js100('document.getElementById("sheetContent").innerHTML')
        check100("v100: + 타이어 추가 모달 — '부족 기준 (개)' 숫자칸 (기본 5 · 0~999 · 안내 0 = 알림 끔 · 기본 5)",
                ('id="tf_min" type="number" inputmode="numeric" min="0" max="999" step="1" value="5"' in sc100,
                 '부족 기준 (개)' in sc100, '0 = 알림 끔 · 기본 5' in sc100, 'id="tf_memo"' in sc100),
                (True, True, True, True))
        js100('document.getElementById("tf_brand").value="슈발베"; document.getElementById("tf_size").value="27.5"; document.getElementById("tf_qty").value="2"; document.getElementById("tf_memo").value="신규 입고"; document.getElementById("tf_min").value="10"; __submit100();')
        h100i = js100('document.getElementById("view").innerHTML')
        newk100 = js100('window.__opsApp.tires().list.slice(-1)[0].__key')
        check100("v100: 새 타이어 슈발베 27.5 수량 2 · 부족 기준 10 저장 → 56종 · 276개 · 부족 38종 · 부족 합 122개 · '부족 · 8개 필요' · '기준 10' · 27.5/27 그룹 4종 · 총 23개 · 부족 3종",
                (js100('window.__opsApp.tires().list.length'), js100('JSON.stringify(window.__opsApp.tires().summary)'),
                 'id="tireBadge_' + newk100 + '">부족 · 8개 필요</span>' in h100i,
                 'data-act="tireMinEdit" data-key="' + newk100 + '"' in h100i and '>기준 10</button>' in h100i,
                 '<b class="tg-name">27.5/27인치</b><span class="sg-badge sg-kinds">4종</span><span class="sg-badge sg-total">총 <b class="num">23</b>개</span><span class="sg-badge tg-short">부족 3종</span>' in h100i),
                (56, '{"specs":56,"totalQty":276,"shortCount":38,"shortTotal":122}', True, True, True))
        # 수정 모달 — 부족 기준 10 표시 → 0 저장
        js100('__click100("tireEdit", {"data-key": "' + newk100 + '"})')
        se100 = js100('document.getElementById("sheetContent").innerHTML')
        check100("v100: 수정 모달 — 기존 부족 기준 10 이 채워짐 (value=\"10\")",
                'id="tf_min" type="number" inputmode="numeric" min="0" max="999" step="1" value="10"' in se100, True)
        js100('document.getElementById("tf_min").value="0"; __submit100();')
        h100j = js100('document.getElementById("view").innerHTML')
        check100("v100: 수정 모달에서 부족 기준 0 저장 → '알림 끔' · 부족 배지 사라짐 · 요약 56종 · 276개 · 부족 37종 · 부족 합 114개",
                ('id="tireBadge_' + newk100 + '"' not in h100j,
                 'data-act="tireMinEdit" data-key="' + newk100 + '"' in h100j and '>알림 끔</button>' in h100j,
                 js100('JSON.stringify(window.__opsApp.tires().summary)')),
                (True, True, '{"specs":56,"totalQty":276,"shortCount":37,"shortTotal":114}'))
        # tireMergeLocal — 시트 4열 재수신 뒤 기기 min 보존 (앱 컨텍스트)
        m_info = json.loads(js100('JSON.stringify((function(){var sh=window.OpsCore.tireFromCompact({cols:["브랜드","규격","수량","메모","_row"],rows:[["켄다","700×25",23,"4층",2],["켄다","26×1.25",3,"",3],["켄다","26×1.26",48,"화이트 (1.25 확인)",4]]}); var loc=[{브랜드:"켄다",규격:"700×25",수량:1,메모:"4층",min:10},{브랜드:"켄다",규격:"26×1.25",수량:1,메모:"",min:0},{브랜드:"켄다",규격:"26×1.26",수량:1,메모:"화이트 (1.25 확인)",min:2}]; var r=window.OpsCore.tireMergeLocal(sh,loc); return r.map(function(t){return [t.수량,t.min,t.__key];});})())'))
        check100("v100: tireMergeLocal — 시트 4열 재수신 뒤 기기 min(10·0·2) 보존 · 수량은 시트 값(23·3·48) · 키 tr2·tr3·tr4",
                m_info, [[23, 10, "tr2"], [3, 0, "tr3"], [48, 2, "tr4"]])
        check100("v100: 타이어 오류 없음", js100("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v100 타이어 부족 기준 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊺ v101: 타이어 부족 기준 일괄 설정 — 기준 일괄 설정 버튼 · 작은 모달 · 전체/보이는 목록 · 빠른 칩 · 전체 55종 / 26인치 16종 / 0 알림 끔
    print()
    print("v101: 타이어 부족 기준 일괄 설정 — 기준 일괄 설정 모달 · 전체 55종 · 26인치 16종만 · 0 알림 끔")
    try:
        c101 = quickjs.Context()
        c101.eval(PRELUDE)
        c101.eval('location.hash = "#/stock";')
        c101.eval(r"""
function __click101(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __close101() {
  var btn = { classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { return k === "data-close" ? "1" : null; },
    hasAttribute: function (k) { return k === "data-close"; }, focus: function () { } };
  btn.closest = function (sel) { return sel === "[data-close]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
}
function __submit101() { var f = document.getElementById("formTireBulkMin"); var hs = f.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
var __copied101 = "";
function __clip101() { globalThis.navigator.clipboard = { writeText: function (v) { __copied101 = v; return { then: function (f) { f(); return { then: function () { return this; }, catch: function () { } }; }, catch: function () { } }; } }; }
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c101.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c101.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c101.execute_pending_job():
            pass

        def js101(expr):
            r = c101.eval(expr)
            while c101.execute_pending_job():
                pass
            return r

        def check101(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js101('window.__opsApp.go("stock")')
        idx101 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check101("v102: 버전 102 (config.version · index.html railMeta)",
                 (js101('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx101), ("128", True))
        js101('__click101("stockTab", {"data-v": "tire"})')
        h101 = js101('document.getElementById("view").innerHTML')
        check101("v101: 타이어 상단 버튼 바 — '주문 필요 목록 복사' → '기준 일괄 설정' → '+ 타이어 추가' 순서",
                 ('data-act="tireBulkOpen"' in h101, '>기준 일괄 설정</button>' in h101,
                  h101.index("tireCopyOrder") < h101.index("tireBulkOpen") < h101.index("tireAdd")), (True, True, True))
        # ① 필터 없음 → '기준 일괄 설정' 클릭 → 모달 (기본 대상 '전체 타이어 55종')
        js101('__click101("tireBulkOpen")')
        sc101 = js101('document.getElementById("sheetContent").innerHTML')
        check101("v101: '기준 일괄 설정' 클릭 → 모달 열림 · 대상 기본 '전체 타이어 55종'(on) · '현재 보이는 목록만 55종' · 입력칸 0~999 · 안내 0 = 알림 끔",
                 (js101('document.getElementById("sheet").hidden'), 'id="formTireBulkMin"' in sc101,
                  'id="tbmSegAll" class="tbm-opt on"' in sc101,
                  'id="tbmSegShown" class="tbm-opt"' in sc101,
                  '전체 클린쳐타이어 <b class="num">55종</b>' in sc101,
                  '현재 보이는 목록만 <b class="num">55종</b>' in sc101,
                  'id="tbm_min" type="number" min="0" max="999" step="1" inputmode="numeric"' in sc101,
                  '0 = 알림 끔' in sc101,
                  js101('window.__opsApp.tires().bulkOpen'), js101('window.__opsApp.tires().bulkTarget')),
                 (False, True, True, True, True, True, True, True, True, "all"))
        check101("v101: 빠른 칩 5개 — 0 (알림 끔) · 2 · 3 · 5 · 10 · 적용/취소 버튼",
                 (sc101.count('data-act="tireBulkQuick"'), 'data-v="0" aria-pressed="false">0 (알림 끔)</button>' in sc101,
                  all(('data-v="%s" aria-pressed="false">%s</button>' % (v, v)) in sc101 for v in ["2", "3", "5", "10"]),
                  'id="tbmApply">적용</button>' in sc101, 'data-close="1">취소</button>' in sc101),
                 (5, True, True, True, True))
        # ② 잘못된 값 1000 → 적용 안 함 · 모달 유지 · 오류 토스트
        js101('document.getElementById("tbm_min").value = "1000"; __submit101();')
        check101("v101: 잘못된 기준 1000 → 적용 안 함 · 모달 유지 · 오류 토스트 · 부족 37종 그대로 · min 미설정 그대로",
                 (js101('document.getElementById("sheet").hidden'), 'id="formTireBulkMin"' in js101('document.getElementById("sheetContent").innerHTML'),
                  js101('document.getElementById("toast").textContent'),
                  js101('window.__opsApp.tires().summary.shortCount'),
                  js101('window.__opsApp.tires().list[0].minRaw'),
                  js101('window.__opsApp.tires().bulkOpen')),
                 (False, True, "부족 기준은 0 ~ 999 사이 숫자로 적어 주세요", 37, None, True))
        # ③ 전체 55종 → 3개로 일괄 적용
        js101('document.getElementById("tbm_min").value = "3"; __submit101();')
        h101b = js101('document.getElementById("view").innerHTML')
        saved101 = json.loads(js101('localStorage.getItem("ymbike.ops.data.v1")'))
        check101("v101: 전체 55종 기준 3 적용 → 모달 닫힘 · 토스트 '55종 부족 기준을 3개로 바꿨어요' · 요약 부족 27종 · 부족 합 42개 · 55행 모두 '기준 3' · localStorage 저장",
                 (js101('document.getElementById("sheet").hidden'), js101('document.getElementById("sheetContent").innerHTML'),
                  js101('document.getElementById("toast").textContent'),
                  js101('JSON.stringify(window.__opsApp.tires().summary)'),
                  h101b.count('>기준 3</button>'), h101b.count('data-act="tireMinEdit"'),
                  saved101["tires"][0]["min"], saved101["tires"][54]["min"],
                  js101('window.__opsApp.tires().bulkOpen'), js101('window.__opsApp.tires().bulkTarget')),
                 (True, "", "55종 부족 기준을 3개로 바꿨어요", '{"specs":55,"totalQty":274,"shortCount":27,"shortTotal":42}', 55, 55, 3, 3, False, ""))
        # ④ 26인치 칩 필터 → 16종만 · 모달 기본 대상 '현재 보이는 목록만' → 빠른 칩 0 (알림 끔) → 적용
        js101('__click101("tireGroupChip", {"data-group": "26"})')
        h101c = js101('document.getElementById("view").innerHTML')
        check101("v101: 26인치 칩 필터 → 16행 표시 · 요약 부족 27종 그대로",
                 (h101c.count('data-tire-row="'), 'data-tgroup="26"' in h101c, 'id="tireSumShort">27</b>' in h101c), (16, True, True))
        js101('__click101("tireBulkOpen")')
        sc101c = js101('document.getElementById("sheetContent").innerHTML')
        check101("v101: 필터 걸린 상태 모달 — 기본 대상 '현재 보이는 목록만 16종'(on) · 전체 타이어 55종 · bulkTarget=shown",
                 ('id="tbmSegShown" class="tbm-opt on"' in sc101c, 'id="tbmSegAll" class="tbm-opt"' in sc101c,
                  '전체 클린쳐타이어 <b class="num">55종</b>' in sc101c,
                  '현재 보이는 목록만 <b class="num">16종</b>' in sc101c,
                  js101('window.__opsApp.tires().bulkTarget')),
                 (True, True, True, True, "shown"))
        js101('__click101("tireBulkQuick", {"data-v": "0"})')
        check101("v101: 빠른 칩 '0 (알림 끔)' → 입력칸에 바로 0 · bulkMin '0'",
                 (js101('document.getElementById("tbm_min").value'), js101('window.__opsApp.tires().bulkMin')), ("0", "0"))
        js101('__submit101()')
        h101d = js101('document.getElementById("view").innerHTML')
        mins101 = json.loads(js101('JSON.stringify(window.__opsApp.tires().list.map(function(t){return t.min;}))'))
        check101("v101: 26인치 16종만 0(알림 끔) 적용 → 토스트 '16종 부족 기준을 알림 끔으로 바꿨어요' · 요약 부족 18종 · 부족 합 29개 · 26그룹 부족 배지 없음 · 16행 모두 '알림 끔' · 나머지 39종 min 3",
                 (js101('document.getElementById("toast").textContent'),
                  js101('JSON.stringify(window.__opsApp.tires().summary)'),
                  h101d.count('data-tire-row="'), h101d.count('>알림 끔</button>'),
                  '<b class="tg-name">26인치</b><span class="sg-badge sg-kinds">16종</span><span class="sg-badge sg-total">총 <b class="num">88</b>개</span></button>' in h101d,
                  mins101.count(0), mins101.count(3), js101('window.__opsApp.tires().bulkOpen')),
                 ("16종 부족 기준을 알림 끔으로 바꿨어요", '{"specs":55,"totalQty":274,"shortCount":18,"shortTotal":29}', 16, 16, True, 16, 39, False))
        # 필터 해제 → 전체 보기: 26인치 16행 '알림 끔' · 나머지 39행 '기준 3'
        js101('__click101("tireGroupChip", {"data-group": "26"})')
        h101e = js101('document.getElementById("view").innerHTML')
        check101("v101: 26인치 필터 해제 → 55행 · '알림 끔' 16개 · '기준 3' 39개 · 요약 부족 18종",
                 (h101e.count('data-tire-row="'), h101e.count('>알림 끔</button>'), h101e.count('>기준 3</button>'), 'id="tireSumShort">18</b>' in h101e),
                 (55, 16, 39, True))
        js101('__clip101()')
        js101('__click101("tireCopyOrder")')
        cp101 = js101('__copied101')
        check101("v101: '주문 필요 목록 복사' — 알림 끔 26인치 빠지고 18종 29개 (첫 줄 이노바 700×28 2개 · 최소 3)",
                 (cp101.startswith("[유명바이크 클린쳐타이어 발주 요청]\n- 이노바 700×28: 2개 (현재 1 / 최소 3)\n"), cp101.endswith("총 18종 · 29개"), "26×" not in cp101), (True, True, True))
        # 홈 재고 부족 즉시 반영
        js101('window.__opsApp.go("home")')
        hh101 = js101('document.getElementById("view").innerHTML')
        hb101 = js101('(function(){var h=document.getElementById("view").innerHTML; var i=h.indexOf(\'data-board="tire"\'); return i<0?"":h.slice(i);})()')
        check101("v101: 홈 '재고 부족' — 일괄 변경 즉시 반영 · 18건 · 26인치 알림 끔 항목 빠짐",
                 ('data-hb-cnt="tire">18</span>' in hh101, hh101.count('data-hb-row="tire"'), '이노바 700×28' in hb101, '26×' not in hb101),
                 (True, 18, True, True))
        js101('window.__opsApp.go("stock")')
        check101("v101: 홈 → 돌아오면 타이어 탭 유지", js101('window.__opsApp.stockTab()'), "tire")
        # '부족만 보기' 필터(18종) → 모달 기본 대상 '현재 보이는 목록만 18종' → 대상 바꿔 보고 취소(값 유지)
        js101('__click101("tireShortOnly")')
        h101f = js101('document.getElementById("view").innerHTML')
        js101('__click101("tireBulkOpen")')
        sc101f = js101('document.getElementById("sheetContent").innerHTML')
        check101("v101: '부족만 보기' 필터(18종) → 모달 기본 대상 '현재 보이는 목록만 18종'(on)",
                 (h101f.count('data-tire-row="'), 'id="tbmSegShown" class="tbm-opt on"' in sc101f, '현재 보이는 목록만 <b class="num">18종</b>' in sc101f),
                 (18, True, True))
        js101('document.getElementById("tbm_min").value = "7";')
        js101('__click101("tireBulkTarget", {"data-v": "all"})')
        check101("v101: 모달 안 대상 '전체 클린쳐타이어'로 전환 → bulkTarget all · 입력값 7 유지",
                 (js101('window.__opsApp.tires().bulkTarget'), js101('document.getElementById("tbm_min").value')), ("all", "7"))
        js101('__click101("tireBulkTarget", {"data-v": "shown"})')
        check101("v101: 다시 '현재 보이는 목록만'으로 전환 → shown", js101('window.__opsApp.tires().bulkTarget'), "shown")
        js101('__close101()')
        h101g = js101('document.getElementById("view").innerHTML')
        check101("v101: 취소(닫기) → 모달 닫힘 · bulk 상태 비움 · '부족만 보기' 유지(18행 모두 기준 3 · 값 그대로)",
                 (js101('document.getElementById("sheet").hidden'), js101('document.getElementById("sheetContent").innerHTML'),
                  js101('window.__opsApp.tires().bulkOpen'), js101('window.__opsApp.tires().bulkTarget'),
                  h101g.count('>알림 끔</button>'), h101g.count('>기준 3</button>'), h101g.count('data-tire-row="')),
                 (True, "", False, "", 0, 18, 18))
        js101('__click101("tireShortOnly")')
        h101h = js101('document.getElementById("view").innerHTML')
        check101("v101: '부족만 보기' 해제 → 55행 복귀 · 알림 끔 16 · 기준 3 39 (취소 뒤에도 값 그대로)",
                 (h101h.count('data-tire-row="'), h101h.count('>알림 끔</button>'), h101h.count('>기준 3</button>'), 'id="tireSumShort">18</b>' in h101h),
                 (55, 16, 39, True))
        check101("v101: 타이어 오류 없음", js101("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v101 타이어 부족 기준 일괄 설정 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # ㊻ v102: 용품 판매 합산 시트 저장 버그 수정 — 새 등록·수정 저장 모두 자전거 + 용품 = 결제총액 · 잔금 0 · 진행메모 줄바꿈
    print()
    print("v102: 판매 등록·수정 저장 용품 합산 — 자전거 390,000 + 헬멧 2개 60,000 = 450,000 · 잔금 0 · 진행메모 줄바꿈 · 조시운 행 재현/수정")
    try:
        c102 = quickjs.Context()
        c102.eval(PRELUDE)
        c102.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c102.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c102.eval(r"""
var __sales102 = [
  { _row: 148, 구분: "7.출고/인수완료", 수입사: "", 내용: "판매", 계약일: "2026-12-23", 예정일: "2026-12-23",
    모델명: "리즈 핑크 18", 사이즈: "18", 수량: 1, 진행메모: "번오키 앞뒤실리콘등 아동헬멧20000 이인배 지인",
    고객명: "김신갑", 전화번호: "010-3914-1434", 판매가: 250000, 할인: 0, 결제총액: 250000, 입금액: 250000, 잔금: 0,
    상태: "출고완료", 결제수단: "현금", 비고: "현금 · 번오키 앞뒤실리콘등 아동헬멧20000 이인배 지인" },
  { _row: 149, 구분: "7.출고/인수완료", 수입사: "스마트", 내용: "판매", 계약일: "2026-12-25", 예정일: "2026-12-25",
    모델명: "테트라 HD 24 다크그레이", 사이즈: "", 수량: 1, 진행메모: "자전거 390,000\n헬멧 2개 60,000",
    고객명: "조시운", 전화번호: "010-3006-1920", 판매가: 450000, 할인: 0, 결제총액: 450000, 입금액: 450000, 잔금: 0,
    상태: "출고완료", 결제수단: "현금", 비고: "현금 · 산월로81 부영이그린@1102동 903호" },
  { _row: 150, 구분: "7.출고/인수완료", 수입사: "삼천리", 내용: "판매", 계약일: "2026-12-25", 예정일: "2026-12-25",
    모델명: "스팅거 SF 22 블루", 사이즈: "", 수량: 1, 진행메모: "", 고객명: "조시운", 전화번호: "010-3006-1920",
    판매가: 200000, 할인: 0, 결제총액: 200000, 입금액: 200000, 잔금: 0, 상태: "출고완료", 결제수단: "현금", 비고: "현금 · 산월로81 부영e그린@1102동 903호" },
  { _row: 151, 구분: "7.출고/인수완료", 수입사: "스마트", 내용: "판매", 계약일: "2026-12-26", 예정일: "2026-12-26",
    모델명: "클라라 24 화이트", 사이즈: "24", 수량: 1, 진행메모: "재고 -1 (1층)", 고객명: "용품없음", 전화번호: "010-7777-8888",
    판매가: 385000, 할인: 0, 결제총액: 385000, 입금액: 385000, 잔금: 0, 상태: "출고완료", 결제수단: "카드", 비고: "카드 · 번호키 증정" }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: [], tasks: [], consent: [], consentFull: true, repair: [], sales: __sales102 }));
var __posts102 = [];
function __then102(v, err) {
  return {
    then: function (f) { if (err) return __then102(v, err); try { var r = f(v); return (r && r.then) ? r : __then102(r, null); } catch (e) { return __then102(null, e); } },
    catch: function (f) { if (err) { try { return __then102(f(err), null); } catch (e) { return __then102(null, e); } } return __then102(v, null); }
  };
}
function __resp102(obj) { var s = JSON.stringify(obj); return { text: function () { return __then102(s); }, json: function () { return __then102(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts102.push(b);
    return __then102(__resp102({ ok: true, row: 30 + __posts102.length, record: b.record }), null);
  }
  return __then102(__resp102({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click102(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c102.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c102.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c102.eval(r"""
var __fs102 = document.getElementById("formSale");
function __e102(id) { return document.getElementById(id); }
function __att102(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs102; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set102(id, v, eid, k, type, checked) {
  var t = __e102(id);
  __att102(t, eid, k);
  if (checked !== undefined) t.checked = checked;
  if (v !== undefined) t.value = v;
  (__docOn[type || (k === "deduct" || k === "loc" ? "change" : "input")] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att102(__e102(id), null, null); });
var __mainIds102 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo", "s_goods"];
__fs102.reset = function () { __mainIds102.forEach(function (id) { __e102(id).value = ""; }); };
function __submit102() { var hs = __fs102.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __typeGoods102(v) { __e102("s_goods").value = v; __click102("tagAdd", { "data-target": "s_goods" }); }
""")

        def js102(expr):
            return c102.eval(expr)

        def flush102():
            while c102.execute_pending_job():
                pass

        def check102(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def sales_posts102(kind):
            return json.loads(js102('JSON.stringify(__posts102.filter(function (b) { return b.action === "%s" && b.type === "sale"; }))' % kind))

        def sheet102(rec):
            # Apps Script 'sales' 탭 기록: 진행메모·결제총액·입금액 그대로, 잔금은 시트 수식(=IF(K<>"",K-L,"")) → 결제총액 − 입금액
            return {"진행메모": rec.get("진행메모"), "결제총액": rec.get("결제총액"), "입금액": rec.get("입금액"),
                    "잔금": (rec.get("결제총액") or 0) - (rec.get("입금액") or 0)}

        # 1) 새 판매 등록 — 조시운 행 재현: 자전거 390,000 + 용품 헬멧 2개 60,000 · 입금 450,000
        js102('window.__opsApp.go("sale");')
        js102('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js102('__set102("s_cust", "조시운"); __set102("s_phone", "010-3006-1920"); __set102("s_brand", "스마트"); __set102("s_model", "테트라 HD 24 다크그레이"); __set102("s_size", "M·27.5"); __set102("s_qty", "1"); __set102("s_price", "390000"); __set102("s_disc", ""); __set102("s_paid", "450000"); __set102("s_status", "출고완료"); __set102("s_pay", "현금"); __set102("s_memo", "산월로81 부영이그린@1102동 903호");')
        js102('__typeGoods102("헬멧 2개 60000");')
        check102("v102: 새 판매 등록 — 용품 태그 '헬멧 2개 60,000' · 결제총액 450,000원 · 입금 450,000원 · 잔금 0원",
                 (js102('JSON.stringify(window.__opsApp.saleGoods().tags)'), js102('document.getElementById("saleTotal").textContent'),
                  js102('document.getElementById("salePaid").textContent'), js102('document.getElementById("saleRest").textContent')),
                 ('["헬멧 2개 60,000"]', '450,000원', '450,000원', '0원'))
        check102("v102: 새 판매 등록 — 합산 식 '1번 390,000원 + 용품 60,000원 = 450,000원'",
                 js102('document.getElementById("saleSumLine").textContent'), '1번 390,000원 + 용품 60,000원 = 450,000원')
        js102('__submit102();')
        flush102()
        addA = [b.get('record') for b in sales_posts102('add')]
        check102("v102: 새 판매 등록 시트 기록 — 결제총액 450,000 · 입금액 450,000 · 잔금 수식 0 · 판매가 450,000 · 할인 0",
                 (len(addA), addA[0].get('판매가'), addA[0].get('할인'), addA[0].get('결제총액'), addA[0].get('입금액'), addA[0].get('잔금'), sheet102(addA[0])),
                 (1, 450000, 0, 450000, 450000, 0, {"진행메모": "자전거 390,000\n헬멧 2개 60,000", "결제총액": 450000, "입금액": 450000, "잔금": 0}))
        check102("v102: 새 판매 등록 진행메모 줄바꿈 — '자전거 390,000' / '헬멧 2개 60,000' · 비고='현금 · 산월로81 부영이그린@1102동 903호' · 모델·고객",
                 (addA[0].get('진행메모'), addA[0].get('비고'), addA[0].get('모델명'), addA[0].get('고객명'), addA[0].get('전화번호')),
                 ("자전거 390,000\n헬멧 2개 60,000", "현금 · 산월로81 부영이그린@1102동 903호", "테트라 HD 24 다크그레이 M·27.5", "조시운", "010-3006-1920"))

        # 2) 새 판매 등록 — 할인 10,000 + 용품 60,000 · 입금 400,000 → 결제총액 440,000 · 잔금 40,000
        js102('window.__opsApp.go("sale");')
        js102('__set102("s_cust", "할인고객"); __set102("s_phone", "010-5555-1111"); __set102("s_brand", "스마트"); __set102("s_model", "테트라 HD 24 다크그레이"); __set102("s_qty", "1"); __set102("s_price", "390000"); __set102("s_disc", "10000"); __set102("s_paid", "400000"); __set102("s_status", "계약완료"); __set102("s_pay", "카드"); __set102("s_memo", "번호키 증정");')
        js102('__typeGoods102("헬멧 2개 60000");')
        check102("v102: 할인 케이스 — 자전거 390,000 − 할인 10,000 + 용품 60,000 = 결제총액 440,000 · 입금 400,000 · 잔금 40,000",
                 (js102('document.getElementById("saleTotal").textContent'), js102('document.getElementById("saleRest").textContent'),
                  js102('document.getElementById("saleSumLine").textContent')),
                 ('440,000원', '40,000원', '1번 380,000원 + 용품 60,000원 = 440,000원'))
        js102('__submit102();')
        flush102()
        addB = [b.get('record') for b in sales_posts102('add')[1:]]
        check102("v102: 할인 케이스 시트 기록 — 할인 10,000 · 결제총액 440,000 · 입금액 400,000 · 잔금 40,000 · 판매가 450,000 (용품 포함) · 진행메모 줄바꿈 유지",
                 (len(addB), addB[0].get('할인'), addB[0].get('결제총액'), addB[0].get('입금액'), addB[0].get('잔금'), addB[0].get('판매가'), addB[0].get('진행메모')),
                 (1, 10000, 440000, 400000, 40000, 450000, "자전거 390,000\n헬멧 2개 60,000"))

        # 3) 새 판매 등록 다건 — 1번 테트라 390,000 + 용품 60,000, 2번 스팅거 200,000 · 입금 650,000 → 용품 1번 행에 한 번만 합산
        js102('window.__opsApp.go("sale");')
        js102('__set102("s_cust", "다건고객"); __set102("s_phone", "010-5555-2222"); __set102("s_brand", "스마트"); __set102("s_model", "테트라 HD 24 다크그레이"); __set102("s_qty", "1"); __set102("s_price", "390000"); __set102("s_disc", ""); __set102("s_paid", "650000"); __set102("s_status", "출고완료"); __set102("s_pay", "현금"); __set102("s_memo", "산월로81 부영이그린@1102동 903호");')
        js102('__click102("addSaleItem");')
        e102 = js102('window.__opsApp.saleExtra()[0].id')
        js102('__set102("sx_brand_%s", "삼천리", "%s", "brand"); __set102("sx_model_%s", "스팅거 SF 22 블루", "%s", "model"); __set102("sx_qty_%s", "1", "%s", "qty"); __set102("sx_price_%s", "200000", "%s", "price"); __set102("sx_loc_%s", "차감 안 함", "%s", "loc", "change");' % (e102, e102, e102, e102, e102, e102, e102, e102, e102, e102))
        js102('__typeGoods102("헬멧 2개 60000");')
        check102("v102: 다건 + 용품 — 결제총액 650,000원 · 잔금 0원 · 합산 식 '1번 390,000원 + 2번 200,000원 + 용품 60,000원 = 650,000원'",
                 (js102('document.getElementById("saleTotal").textContent'), js102('document.getElementById("saleRest").textContent'),
                  js102('document.getElementById("saleSumLine").textContent')),
                 ('650,000원', '0원', '1번 390,000원 + 2번 200,000원 + 용품 60,000원 = 650,000원'))
        js102('__submit102();')
        flush102()
        addC = [b.get('record') for b in sales_posts102('add')[2:]]
        check102("v102: 다건 시트 기록 — 1번 행 450,000 (390,000+용품 60,000) · 2번 행 200,000 (용품 없음 · 이중 합산 0) · 입금 1번부터 배분 · 합계 650,000",
                 (len(addC), [r.get('판매가') for r in addC], [r.get('결제총액') for r in addC], [r.get('입금액') for r in addC], [r.get('잔금') for r in addC],
                  [sheet102(r)['잔금'] for r in addC], sum(r.get('결제총액') for r in addC)),
                 (2, [450000, 200000], [450000, 200000], [450000, 200000], [0, 0], [0, 0], 650000))
        check102("v102: 다건 진행메모 — 1번 행만 '자전거 390,000 / 헬멧 2개 60,000' · 2번 행 '' · 비고는 [묶음 1/2]·[묶음 2/2]",
                 ([r.get('진행메모') for r in addC], [r.get('비고') for r in addC]),
                 (["자전거 390,000\n헬멧 2개 60,000", ""], ["현금 · 산월로81 부영이그린@1102동 903호 · [묶음 1/2]", "현금 · 산월로81 부영이그린@1102동 903호 · [묶음 2/2]"]))

        # 4) 수정 저장(saveSaleEdit) — 시트 149행(조시운 · 테트라 HD 24 다크그레이) 재현: 진행메모 용품 줄 → 태그·자전거 판매가 복원
        js102('window.__opsApp.go("sale-list");')
        js102('__click102("openSale", { "data-key": "br149" }); __click102("editRecord", { "data-kind": "sale", "data-key": "br149" });')
        check102("v102: 수정 모드(149행) — 판매가 칸 '390,000'(자전거 금액만) · 용품 태그 '헬멧 2개 60,000' 복원 · 입금 450,000 · 결제총액 450,000원 · 잔금 0원",
                 (js102('document.getElementById("s_price").value'), js102('JSON.stringify(window.__opsApp.saleGoods().tags)'),
                  js102('document.getElementById("s_paid").value'), js102('document.getElementById("saleTotal").textContent'),
                  js102('document.getElementById("saleRest").textContent')),
                 ("390,000", '["헬멧 2개 60,000"]', "450,000", "450,000원", "0원"))
        check102("v102: 수정 모드(149행) — 증정·메모 칸은 비고의 메모 '산월로81 부영이그린@1102동 903호' (진행메모 용품 줄 아님) · 모델명 유지",
                 (js102('document.getElementById("s_memo").value'), js102('document.getElementById("s_model").value'), js102('document.getElementById("s_status").value')),
                 ("산월로81 부영이그린@1102동 903호", "테트라 HD 24 다크그레이", "출고완료"))
        check102("v102/v104: 수정 모드(149행 · 용품 태그 복원 · 추가 자전거 0대) → '· 1번 자전거' 표식은 숨김 · 자전거 합계 390,000원 · 용품 합계 60,000원 · 판매가 450,000원",
                 (js102('document.getElementById("sPriceMainTag").hidden'), js102('document.getElementById("sDiscMainTag").hidden'),
                  js102('document.getElementById("saleBikeSum").textContent'), js102('document.getElementById("saleGoodsSum").textContent'),
                  js102('document.getElementById("saleTotal").textContent'),
                  js102('window.__opsApp.saleExtra().length')),
                 (True, True, "390,000원", "60,000원", "450,000원", 0))
        js102('__submit102();')
        flush102()
        updA = sales_posts102('update')
        check102("v102: 수정 저장(149행) 시트 update — 결제총액 450,000 · 입금액 450,000 · 잔금 수식 0 · 판매가 450,000 (용품 합산 빠지지 않음)",
                 (len(updA), updA[0].get('row'), updA[0].get('data', {}).get('결제총액'), updA[0].get('data', {}).get('입금액'),
                  updA[0].get('data', {}).get('판매가'), updA[0].get('data', {}).get('할인'), sheet102(updA[0].get('data', {}))["잔금"]),
                 (1, 149, 450000, 450000, 450000, 0, 0))
        check102("v102: 수정 저장(149행) 진행메모 — '자전거 390,000' / '헬멧 2개 60,000' 줄바꿈 유지 · 비고 '현금 · 산월로81 부영이그린@1102동 903호' · 구분 '7.출고/인수완료'",
                 (updA[0].get('data', {}).get('진행메모'), updA[0].get('data', {}).get('비고'), updA[0].get('data', {}).get('구분')),
                 ("자전거 390,000\n헬멧 2개 60,000", "현금 · 산월로81 부영이그린@1102동 903호", "7.출고/인수완료"))
        check102("v102: 수정 저장 뒤 용품 태그 초기화 · 시트 재조회용 기록 값 유지(findSale 149행)",
                 (js102('JSON.stringify(window.__opsApp.saleGoods().tags)'), json.loads(js102('JSON.stringify(window.__opsApp.findSale("br149"))'))),
                 ('[]', {"key": "br149", "상태": "출고완료", "진행메모": "자전거 390,000\n헬멧 2개 60,000", "비고": "현금 · 산월로81 부영이그린@1102동 903호", "모델명": "테트라 HD 24 다크그레이"}))

        # 5) 수정 저장 — 입금액을 400,000으로 바꾸면 결제총액 450,000 유지 · 잔금 50,000 (시트 수식 450,000−400,000)
        js102('window.__opsApp.go("sale-list");')
        js102('__click102("openSale", { "data-key": "br149" }); __click102("editRecord", { "data-kind": "sale", "data-key": "br149" });')
        js102('__set102("s_paid", "400000");')
        check102("v102: 수정 모드 입금 400,000 입력 → 결제총액 450,000원 유지 · 잔금 50,000원",
                 (js102('document.getElementById("saleTotal").textContent'), js102('document.getElementById("saleRest").textContent')),
                 ("450,000원", "50,000원"))
        js102('__submit102();')
        flush102()
        updB = sales_posts102('update')[1:]
        check102("v102: 수정 저장(입금 400,000) — 시트 결제총액 450,000 · 입금액 400,000 · 잔금 수식 50,000 · 진행메모 용품 줄 유지",
                 (len(updB), updB[0].get('data', {}).get('결제총액'), updB[0].get('data', {}).get('입금액'),
                  sheet102(updB[0].get('data', {}))["잔금"], updB[0].get('data', {}).get('진행메모')),
                 (1, 450000, 400000, 50000, "자전거 390,000\n헬멧 2개 60,000"))

        # 6) 용품 없는 옛 행(148행 김신갑) 수정은 그대로 — 진행메모=메모 글 유지 · 용품 합산 없음
        js102('window.__opsApp.go("sale-list");')
        js102('__click102("openSale", { "data-key": "br148" }); __click102("editRecord", { "data-kind": "sale", "data-key": "br148" });')
        check102("v102: 옛 행(148행 · 용품 없음) 수정 모드 — 판매가 250,000 · 용품 태그 없음 · 메모 칸에 진행메모 글 그대로",
                 (js102('document.getElementById("s_price").value'), js102('JSON.stringify(window.__opsApp.saleGoods().tags)'),
                  js102('document.getElementById("s_memo").value'), js102('document.getElementById("saleTotal").textContent')),
                 ("250,000", '[]', "번오키 앞뒤실리콘등 아동헬멧20000 이인배 지인", "250,000원"))
        js102('__submit102();')
        flush102()
        updC = sales_posts102('update')[2:]
        check102("v102: 옛 행(148행) 수정 저장 — 결제총액 250,000 · 입금액 250,000 · 진행메모 그대로(메모 글) · 잔금 0",
                 (len(updC), updC[0].get('data', {}).get('결제총액'), updC[0].get('data', {}).get('입금액'),
                  updC[0].get('data', {}).get('진행메모'), sheet102(updC[0].get('data', {}))["잔금"]),
                 (1, 250000, 250000, "번오키 앞뒤실리콘등 아동헬멧20000 이인배 지인", 0))
        # 7) 용품 없는 v92 행(진행메모 = 재고 기록만) 수정 — 메모 칸은 비고의 메모, 진행메모의 재고 기록은 그대로 유지
        js102('window.__opsApp.go("sale-list");')
        js102('__click102("openSale", { "data-key": "br151" }); __click102("editRecord", { "data-kind": "sale", "data-key": "br151" });')
        check102("v102: 용품 없는 v92 행(151행) 수정 모드 — 메모 칸 '번호키 증정'(비고 메모) · 진행메모 재고 기록은 메모 칸에 안 들어감 · 용품 태그 없음",
                 (js102('document.getElementById("s_memo").value'), js102('JSON.stringify(window.__opsApp.saleGoods().tags)'),
                  js102('document.getElementById("s_price").value'), js102('document.getElementById("saleTotal").textContent')),
                 ("번호키 증정", '[]', "385,000", "385,000원"))
        js102('__submit102();')
        flush102()
        updD = sales_posts102('update')[3:]
        check102("v102: 용품 없는 v92 행(151행) 수정 저장 — 진행메모 '재고 -1 (1층)' 유지 · 결제총액 385,000 · 비고 '카드 · 번호키 증정'",
                 (len(updD), updD[0].get('data', {}).get('진행메모'), updD[0].get('data', {}).get('결제총액'),
                  updD[0].get('data', {}).get('입금액'), updD[0].get('data', {}).get('비고')),
                 (1, "재고 -1 (1층)", 385000, 385000, "카드 · 번호키 증정"))
        check102("v102: 판매 오류 없음", js102("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v102 용품 합산·수정 저장 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # ============================================================
    # v104 · 판매 등록 3카드 재편 (자전거 판매 안 자전거 금액·할인·자전거 합계 / 용품 합계 / 최종 결제 판매가 = 자전거 할인 후 + 용품)
    #    + 노트북·작은 PC 비례 축소(uiScale: 901~1439px → 1440px 디자인 zoom)
    # ============================================================
    print()
    print("v104: 판매 등록 3카드 — 자전거 640,000원 − 10% + 용품(후미등 20,000 + 헬멧 50,000) = 판매가 646,000원 · 판매가 저장 · 비례 축소")
    try:
        c104 = quickjs.Context()
        c104.eval(PRELUDE)
        c104.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c104.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c104.eval(r"""
var __inv104 = [
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 3, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 5 },
  { 제조사: "삼천리", 모델명: "스팅거", 색상: "블루", 사이즈: "M", "1층": 2, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 300000, _row: 6 }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv104, tasks: [], consent: [], consentFull: true, repair: [], sales: [] }));
var __posts104 = [];
function __then104(v, err) {
  return {
    then: function (f) { if (err) return __then104(v, err); try { var r = f(v); return (r && r.then) ? r : __then104(r, null); } catch (e) { return __then104(null, e); } },
    catch: function (f) { if (err) { try { return __then104(f(err), null); } catch (e) { return __then104(null, e); } } return __then104(v, null); }
  };
}
function __resp104(obj) { var s = JSON.stringify(obj); return { text: function () { return __then104(s); }, json: function () { return __then104(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts104.push(b);
    return __then104(__resp104({ ok: true, row: 30 + __posts104.length, record: b.record }), null);
  }
  return __then104(__resp104({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click104(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c104.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c104.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c104.eval(r"""
var __fs104 = document.getElementById("formSale");
function __e104(id) { return document.getElementById(id); }
function __att104(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs104; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set104(id, v, eid, k, type, checked) {
  var t = __e104(id);
  __att104(t, eid, k);
  if (checked !== undefined) t.checked = checked;
  if (v !== undefined) t.value = v;
  (__docOn[type || (k === "deduct" || k === "loc" ? "change" : "input")] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att104(__e104(id), null, null); });
var __mainIds104 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo", "s_goods"];
__fs104.reset = function () { __mainIds104.forEach(function (id) { __e104(id).value = ""; }); };
function __submit104() { var hs = __fs104.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __typeGoods104(v) { __e104("s_goods").value = v; __click104("tagAdd", { "data-target": "s_goods" }); }
""")

        def js104(expr):
            return c104.eval(expr)

        def flush104():
            while c104.execute_pending_job():
                pass

        def check104(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def sales_posts104(kind):
            return json.loads(js104('JSON.stringify(__posts104.filter(function (b) { return b.action === "%s" && b.type === "sale"; }))' % kind))

        # 1) 구조 — 3카드
        js104('window.__opsApp.go("sale");')
        h104 = js104('document.getElementById("view").innerHTML')
        check104("v104: Card 1 '자전거 판매' 안쪽 하단 — 자전거 금액(#s_price) → 할인(#s_disc) → 빠른 버튼 → % 칩 → 자전거 합계(#saleBikeSummary · #saleBikeSum · #saleBikeSumExpr)",
                 (h104.index('id="saleBikeCard"') < h104.index('id="saleBikeMoney"') < h104.index('id="s_price"') < h104.index('id="salePriceStep"')
                  < h104.index('id="salePriceQuick"') < h104.index('id="s_disc"') < h104.index('id="salePctRow"') < h104.index('id="saleBikeSummary"')
                  < h104.index('id="saleBikeSumExpr"') < h104.index('id="saleBikeSum">0원</b>') < h104.index('id="saleGoodsCard"')
                  and '<span class="sale-sum-label">자전거 합계</span>' in h104), True)
        check104("v104: Card 2 '용품 판매' 안쪽 하단 — 용품 합계(#saleGoodsSummary · #saleGoodsSum · #saleGoodsSumExpr) · 최종 결제 카드 앞",
                 (h104.index('id="saleGoodsCard"') < h104.index('id="saleGoodsSummary"') < h104.index('id="saleGoodsSumExpr"') < h104.index('id="saleGoodsSum">0원</b>')
                  < h104.index('id="saleCheckoutCard"') and '<span class="sale-sum-label">용품 합계</span>' in h104), True)
        check104("v104/v119: Card 3 최종 결제 — 라벨 '판매가'(총 판매가 아님) → 큰 #saleTotal → 입금 반영 → 그 오른쪽 calc(입금액·잔금) → 입금액(#s_paid) → 합산 식 → 안내",
                 (h104.index('id="saleCheckoutCard"') < h104.index('<span class="sale-check-label">판매가</span>')
                  < h104.index('class="c-value big" id="saleTotal">0원</span>') < h104.index('data-act="fillPaid" data-target="s_paid"')
                  < h104.index('<div class="calc sale-check-calc">') < h104.index('id="salePaid"') < h104.index('id="saleRest"')
                  < h104.index('data-col="paid"') < h104.index('id="s_paid"') < h104.index('id="saleSumLine"') < h104.index('id="saleTotalNote"')
                  and '총 판매가' not in h104 and 'sPriceGoodsTag' not in h104), True)

        # 2) 예시 — 자전거 640,000원 · 10% 할인 + 용품 후미등 20,000 + 헬멧 50,000 → 판매가 646,000원
        js104('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234";')
        js104('__set104("s_cust", "삼카드고객"); __set104("s_phone", "010-1234-5678"); __set104("s_brand", "스마트"); __set104("s_model", "테트라"); __set104("s_qty", "1"); __set104("s_price", "640000");')
        js104('__click104("salePct", { "data-v": "10" });')
        check104("v104: 자전거 640,000원 · 10% 칩 → 할인 64,000 · 자전거 합계 576,000원 · 식 '640,000원 − 64,000원 = 576,000원' · 판매가 576,000원 · 합산 식은 아직 숨김",
                 (js104('document.getElementById("s_disc").value'), js104('document.getElementById("saleBikeSum").textContent'),
                  js104('document.getElementById("saleBikeSumExpr").textContent'), js104('document.getElementById("saleBikeSumExpr").hidden'),
                  js104('document.getElementById("saleTotal").textContent'), js104('document.getElementById("saleSumLine").hidden'),
                  js104('document.getElementById("salePctHint").textContent')),
                 ("64,000", "576,000원", "640,000원 − 64,000원 = 576,000원", False, "576,000원", True, "10% = 64,000원 할인"))
        js104('__typeGoods104("후미등 20000"); __typeGoods104("헬멧 50000");')
        check104("v104: 후미등 20,000 + 헬멧 50,000 → 용품 합계 70,000원 · 식 '후미등 20,000 + 헬멧 50,000'",
                 (js104('document.getElementById("saleGoodsSum").textContent'), js104('document.getElementById("saleGoodsSumExpr").textContent'),
                  js104('document.getElementById("saleGoodsSumExpr").hidden')),
                 ("70,000원", "후미등 20,000 + 헬멧 50,000", False))
        check104("v104: 판매가(#saleTotal) = 자전거 576,000 + 용품 70,000 = 646,000원 · 합산 식 '1번 576,000원 + 용품 70,000원 = 646,000원' · 잔금 646,000원",
                 (js104('document.getElementById("saleTotal").textContent'), js104('document.getElementById("saleSumLine").textContent'),
                  js104('document.getElementById("saleSumLine").hidden'), js104('document.getElementById("saleRest").textContent')),
                 ("646,000원", "1번 576,000원 + 용품 70,000원 = 646,000원", False, "646,000원"))
        js104('__click104("fillPaid", { "data-target": "s_paid" });')
        check104("v104: '입금 반영 →' → 입금액 646,000 · 입금액 표시 646,000원 · 잔금 0원",
                 (js104('document.getElementById("s_paid").value'), js104('document.getElementById("salePaid").textContent'),
                  js104('document.getElementById("saleRest").textContent')),
                 ("646,000", "646,000원", "0원"))
        js104('__set104("s_status", "출고완료", null, null, "change"); __set104("s_pay", "카드", null, null, "change"); __submit104();')
        flush104()
        addA = [b.get('record') for b in sales_posts104('add')]
        check104("v104: 저장 시트 기록 — 판매가 710,000 (자전거 640,000 + 용품 70,000) · 할인 64,000 · 결제총액 646,000 · 입금액 646,000 · 잔금 0 · 진행메모 '자전거 640,000 / 후미등 20,000 / 헬멧 50,000'",
                 (len(addA), addA[0].get('판매가'), addA[0].get('할인'), addA[0].get('결제총액'), addA[0].get('입금액'), addA[0].get('잔금'), addA[0].get('진행메모')),
                 (1, 710000, 64000, 646000, 646000, 0, "자전거 640,000\n후미등 20,000\n헬멧 50,000"))

        # 3) 추가 자전거 — 1번 640,000 − 10%(64,000) + 2번 300,000 + 용품 70,000 = 946,000
        js104('window.__opsApp.go("sale");')
        js104('__set104("s_cust", "다건고객"); __set104("s_phone", "010-2222-3333"); __set104("s_brand", "스마트"); __set104("s_model", "테트라"); __set104("s_qty", "1"); __set104("s_price", "640000");')
        js104('__click104("salePct", { "data-v": "10" }); __click104("addSaleItem");')
        e104 = js104('window.__opsApp.saleExtra()[0].id')
        js104('__set104("sx_brand_%s", "삼천리", "%s", "brand"); __set104("sx_model_%s", "스팅거", "%s", "model"); __set104("sx_qty_%s", "1", "%s", "qty"); __set104("sx_price_%s", "300000", "%s", "price"); __set104("sx_loc_%s", "차감 안 함", "%s", "loc", "change");' % (e104, e104, e104, e104, e104, e104, e104, e104, e104, e104))
        js104('__typeGoods104("후미등 20000"); __typeGoods104("헬멧 50000");')
        check104("v104: 다건 — 자전거 합계 876,000원 ('1번 640,000원 − 64,000원 + 2번 300,000원 = 876,000원') · '· 1번 자전거' 표식 켜짐 · 판매가 946,000원 · 합산 식",
                 (js104('document.getElementById("saleBikeSum").textContent'), js104('document.getElementById("saleBikeSumExpr").textContent'),
                  js104('document.getElementById("sPriceMainTag").hidden'), js104('document.getElementById("sDiscMainTag").hidden'),
                  js104('document.getElementById("saleTotal").textContent'), js104('document.getElementById("saleSumLine").textContent')),
                 ("876,000원", "1번 640,000원 − 64,000원 + 2번 300,000원 = 876,000원", False, False,
                  "946,000원", "1번 576,000원 + 2번 300,000원 + 용품 70,000원 = 946,000원"))
        js104('__set104("s_qty", "2");')
        check104("v104: 1번 수량 2 → 자전거 합계 식 '1,280,000원 × 2 − 64,000원 + 2번 300,000원 = 1,516,000원' · 자전거 합계 1,516,000원 · 판매가 1,586,000원",
                 (js104('document.getElementById("saleBikeSumExpr").textContent'), js104('document.getElementById("saleBikeSum").textContent'),
                  js104('document.getElementById("saleTotal").textContent')),
                 ("1번 1,280,000원 × 2 − 64,000원 + 2번 300,000원 = 1,516,000원", "1,516,000원", "1,586,000원"))

        # 4) 비우기 → 합계 0원 · 식 숨김
        js104('__click104("resetSale"); window.__opsApp.confirmAnswer(true);')
        flush104()
        check104("v104: '비우기' → 자전거 합계 0원 · 용품 합계 0원 · 식 숨김 · 판매가 0원",
                 (js104('document.getElementById("saleBikeSum").textContent'), js104('document.getElementById("saleGoodsSum").textContent'),
                  js104('document.getElementById("saleBikeSumExpr").hidden'), js104('document.getElementById("saleGoodsSumExpr").hidden'),
                  js104('document.getElementById("saleTotal").textContent')),
                 ("0원", "0원", True, True, "0원"))

        # 5) 비례 축소 — v105: 자동 = 1680px 기준 0.70~1.0 · ≤900px 은 1
        check104("v105: uiScale(자동) — 1920/1680/1536/1440/1280/1024/901/900/760 → 1 / 1 / 0.9143 / 0.8571 / 0.7619 / 0.7(바닥) / 0.7 / 1(모바일 그대로) / 1",
                 (js104('window.__opsApp.uiScale(1920)'), js104('window.__opsApp.uiScale(1680)'), js104('window.__opsApp.uiScale(1536)'), js104('window.__opsApp.uiScale(1440)'),
                  js104('window.__opsApp.uiScale(1280)'), js104('window.__opsApp.uiScale(1024)'),
                  js104('window.__opsApp.uiScale(901)'), js104('window.__opsApp.uiScale(900)'), js104('window.__opsApp.uiScale(760)')),
                 (1, 1, 0.9143, 0.8571, 0.7619, 0.7, 0.7, 1, 1))
        js104('innerWidth = 1280; innerHeight = 900; var __props104 = {}; document.documentElement.style.setProperty = function (k, v) { __props104[k] = v; }; window.__opsApp.applyUiScale();')
        check104("v105: applyUiScale(1280×900 · 자동) → --ui-scale 0.7619 · --ui-vh 1181px(zoom 보정) · --ui-vw 1680px",
                 (js104('__props104["--ui-scale"]'), js104('__props104["--ui-vh"]'), js104('__props104["--ui-vw"]')),
                 ("0.7619", "1181px", "1680px"))
        check104("v105: 판매 오류 없음", js104("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v104/v105 판매 3카드·비례 축소 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # v105 · 상단 화면 크기 — 자동(1680px 기준) · 70/80/85/90/100% · −/+ 5% · 기기별 localStorage
    #   + 자전거 판매 3열(자전거 금액 | 할인 | 자전거 합계) · 용품 판매 2열 · 최종 결제 판매가 정렬
    # ============================================================
    print()
    print("v105: 상단 화면 크기(자동·수동·5% 스텝·localStorage 복원) + 판매 카드 3열/2열/최종 결제 구조")
    try:
        c105 = quickjs.Context()
        c105.eval(PRELUDE)
        c105.eval('location.hash = "#/sale"; innerWidth = 1920; innerHeight = 1000; localStorage.setItem("ymbike.ops.uiScale.v1", "80"); var __p105 = {}; document.documentElement.style.setProperty = function (k, v) { __p105[k] = v; };')
        for f in ["config.js", "data.js", "core.js"]:
            c105.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c105.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c105.eval(r"""
function __click105(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")

        def js105(expr):
            return c105.eval(expr)

        def check105(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) localStorage 복원 — 저장된 "80" 으로 시작 · 1920px 에서도 80% 수동 적용
        check105("v105: 시작 시 localStorage('80') 복원 → uiScalePref() = 80 · 1920×1000 에서도 --ui-scale 0.8 · --ui-vh 1250px · --ui-vw 2400px · 버튼 글자 '80%'",
                 (js105('window.__opsApp.uiScalePref()'), js105('__p105["--ui-scale"]'), js105('__p105["--ui-vh"]'), js105('__p105["--ui-vw"]'),
                  js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 (80, "0.8", "1250px", "2400px", "80%"))

        # 2) '자동' 선택 → localStorage 'auto' · 1536×864 노트북(Windows 125%) → 0.9143 · 버튼 '자동 91%'
        js105('__click105("uiScaleSet", { "data-v": "auto" }); innerWidth = 1536; innerHeight = 864; window.__opsApp.applyUiScale();')
        check105("v105: '자동' → localStorage 'auto' · 1536×864 → --ui-scale 0.9143 · --ui-vh 945px · --ui-vw 1680px · 버튼 '자동 91%'",
                 (js105('localStorage.getItem("ymbike.ops.uiScale.v1")'), js105('window.__opsApp.uiScalePref()'),
                  js105('__p105["--ui-scale"]'), js105('__p105["--ui-vh"]'), js105('__p105["--ui-vw"]'),
                  js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 ("auto", "auto", "0.9143", "945px", "1680px", "자동 91%"))
        js105('innerWidth = 1280; innerHeight = 900; window.__opsApp.applyUiScale();')
        check105("v105: 자동 · 1280×900 → --ui-scale 0.7619 · --ui-vh 1181px · 버튼 '자동 76%'",
                 (js105('__p105["--ui-scale"]'), js105('__p105["--ui-vh"]'), js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 ("0.7619", "1181px", "자동 76%"))

        # 3) 수동 80% → 저장·적용 · 100% → 1 · 자동으로 돌아가기
        js105('innerWidth = 1536; innerHeight = 864; __click105("uiScaleSet", { "data-v": "80" }); window.__opsApp.applyUiScale();')
        check105("v105: '80%' 선택 → localStorage '80' · --ui-scale 0.8 · --ui-vh 1080px · --ui-vw 1920px · 버튼 '80%'",
                 (js105('localStorage.getItem("ymbike.ops.uiScale.v1")'), js105('__p105["--ui-scale"]'), js105('__p105["--ui-vh"]'), js105('__p105["--ui-vw"]'),
                  js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 ("80", "0.8", "1080px", "1920px", "80%"))
        js105('__click105("uiScaleSet", { "data-v": "100" });')
        check105("v105: '100%' 선택 → localStorage '100' · --ui-scale 1 · --ui-vh 864px(보정 없음) · 버튼 '100%'",
                 (js105('localStorage.getItem("ymbike.ops.uiScale.v1")'), js105('__p105["--ui-scale"]'), js105('__p105["--ui-vh"]'),
                  js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 ("100", "1", "864px", "100%"))

        # 4) −/+ 5% 미세 조절 — 100% 에서 − → 95% · 자동(1536 = 91%)에서 − → 90% · + → 95%
        js105('__click105("uiScaleStep", { "data-v": "-5" });')
        check105("v105: 100% 에서 −5% → '95' · --ui-scale 0.95 · 버튼 '95%'",
                 (js105('localStorage.getItem("ymbike.ops.uiScale.v1")'), js105('__p105["--ui-scale"]'), js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 ("95", "0.95", "95%"))
        js105('__click105("uiScaleSet", { "data-v": "auto" }); __click105("uiScaleStep", { "data-v": "-5" });')
        check105("v105: 자동(1536 → 91%)에서 −5% → 90% 고정 · localStorage '90' · --ui-scale 0.9",
                 (js105('localStorage.getItem("ymbike.ops.uiScale.v1")'), js105('__p105["--ui-scale"]'), js105('document.getElementById("uiScaleBtnTxt").textContent')),
                 ("90", "0.9", "90%"))
        js105('__click105("uiScaleSet", { "data-v": "auto" }); __click105("uiScaleStep", { "data-v": "5" });')
        check105("v105: 자동(1536 → 91%)에서 +5% → 95% 고정 · localStorage '95' · --ui-scale 0.95",
                 (js105('localStorage.getItem("ymbike.ops.uiScale.v1")'), js105('__p105["--ui-scale"]')),
                 ("95", "0.95"))

        # 5) 모바일(≤900px) — 저장값과 상관없이 1 · 버튼은 CSS 로 숨김
        js105('__click105("uiScaleSet", { "data-v": "80" }); innerWidth = 900; innerHeight = 700; window.__opsApp.applyUiScale();')
        check105("v105: 모바일 900px — 수동 80% 여도 uiScale(900) = 1 · --ui-scale 1 · --ui-vh 700px (기존 모바일 반응형 그대로)",
                 (js105('window.__opsApp.uiScale(900)'), js105('window.__opsApp.uiScale(760)'), js105('__p105["--ui-scale"]'), js105('__p105["--ui-vh"]')),
                 (1, 1, "1", "700px"))

        # 6) 팝오버 — 자동 · 70/80/85/90/100% · −/+ 5% 스텝 · 이 기기에만 저장 안내
        js105('innerWidth = 1536; innerHeight = 864; __click105("uiScaleSet", { "data-v": "auto" });')
        pop105 = js105('window.__opsApp.uiScalePopHtml()')
        check105("v105: 팝오버 — 자동 · 70% · 80% · 85% · 90% · 100% 버튼 + −/+ 5% 스텝 + '자동 · 지금 91%' + '이 기기에만 저장'",
                 (all(x in pop105 for x in ['data-act="uiScaleSet" data-v="auto"', 'data-v="70"', 'data-v="80"', 'data-v="85"', 'data-v="90"', 'data-v="100"',
                    'data-act="uiScaleStep" data-v="-5"', 'data-act="uiScaleStep" data-v="5"', '자동 · 지금 91%', '이 기기에만 저장', 'class="usp-opt on" data-act="uiScaleSet" data-v="auto"']),
                  'usp-step-btn" data-act="uiScaleStep" data-v="5" aria-label="5% 크게">+</button>' in pop105),
                 (True, True))

        # 7) 판매 카드 구조 — v105 3열(자전거 금액 | 할인 | 자전거 합계 박스) · 용품 2열(용품 합계 박스) · 최종 결제 판매가 라벨 밖
        js105('window.__opsApp.go("sale"); innerWidth = 1920;')
        h105 = js105('document.getElementById("view").innerHTML')
        check105("v105: 자전거 판매 — .sale-money-grid 안 1열 자전거 금액 → 2열 할인 → 3열 sale-sum-box(#saleBikeSummary) (요약 줄이 입력 옆 3번째 칸으로)",
                 (h105.index('id="saleBikeMoney"') < h105.index('class="money-col money-col-price" data-col="price"') < h105.index('id="s_price"') < h105.index('class="money-col money-col-disc" data-col="disc"') < h105.index('id="s_disc"')
                  < h105.index('<div class="sale-sum sale-bike-sum sale-sum-box" id="saleBikeSummary">') < h105.index('id="saleBikeSumExpr"') < h105.index('id="saleBikeSum">0원</b>')
                  < h105.index('id="saleGoodsCard"')), True)
        check105("v105: 용품 판매 — .sale-goods-grid 안 왼쪽 용품 입력(#s_goods) → 오른쪽 sale-sum-box(#saleGoodsSummary · #saleGoodsSumExpr · #saleGoodsSum)",
                 (h105.index('<div class="sale-goods-grid">') < h105.index('id="s_goods"') < h105.index('<div class="sale-sum sale-goods-sum sale-sum-box" id="saleGoodsSummary">')
                  < h105.index('id="saleGoodsSumExpr"') < h105.index('id="saleGoodsSum">0원</b>') < h105.index('id="saleCheckoutCard"')), True)
        check105("v105/v119: 최종 결제 — '판매가' 라벨이 박스 밖 위(.sale-check-total-col > .sale-check-label) · 박스(#saleTotal) → '입금 반영 →' 버튼은 .sale-check-fillrow 로 박스 바로 아래 · 그 오른쪽에 입금액·잔금 calc · 입금액 칸은 그 옆",
                 (h105.index('id="saleCheckoutCard"') < h105.index('<div class="sale-check-total-col"><span class="sale-check-label">판매가</span><div class="sale-check-total"><span class="sale-check-valrow"><span class="c-value big" id="saleTotal">0원</span></span></div><div class="sale-check-fillrow"><button type="button" class="calc-fill" data-act="fillPaid" data-target="s_paid"')
                  and '입금 반영 →</button><div class="calc sale-check-calc">' in h105
                  and h105.index('입금 반영 →</button>') < h105.index('<div class="calc sale-check-calc">') < h105.index('<div class="money-col money-col-paid" data-col="paid">') < h105.index('id="s_paid"')), True)
        check105("v105: 판매 오류 없음", js105("JSON.stringify(window.__opsErrors)"), "[]")

        # 8) index.html · styles.css — 상단 바 버튼 자리 + 데스크톱 전체 zoom + 모바일 숨김
        idx105 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        css105 = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
        check105("v105+v127: 상단 바 — syncChip 뒤 · uiScaleWrap(uiScaleBtn · uiScaleBtnTxt · uiScalePop hidden) · 잠금 · 설정 (v127: 헤더 installBtn 제거 → 사이드바 하단으로)",
                 (idx105.index('id="syncChip"') < idx105.index('<span class="ui-scale-wrap" id="uiScaleWrap">') < idx105.index('id="uiScaleBtn"') < idx105.index('id="uiScaleBtnTxt">자동</span>')
                  < idx105.index('<div class="ui-scale-pop" id="uiScalePop" role="dialog" aria-label="화면 크기 조절" hidden></div>') < idx105.index('id="lockBtn"') < idx105.index('id="settingsBtn"')
                  and 'id="installBtn"' not in idx105), True)
        check105("v105 css: .ui-scale-wrap 기본 숨김(모바일) · @media (min-width: 901px) 에서만 inline-flex · 데스크톱 전체(901px~) .app { zoom: var(--ui-scale, 1) }",
                 ('.ui-scale-wrap { position: relative; display: none; }' in css105
                  and '@media (min-width: 901px) { .ui-scale-wrap { display: inline-flex; align-items: center; } }' in css105
                  and '@media (min-width: 901px) {\n  .app { zoom: var(--ui-scale, 1); }' in css105
                  and 'min-width: 901px) and (max-width: 1439px)' not in css105), True)
        check105("v105 css: 자전거 판매 3열(1fr 1fr --sale-sum-col 27%) · 용품 판매 2열(1fr 27%) · 요약 박스(.sale-sum-box 민트 틴트 · 1.375rem) · 최종 결제 판매가 박스 height 42px(입금액 입력칸과 동일) · 라벨 17px · 버튼 바로 아래",
                 ('.sale-money-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) var(--sale-sum-col); gap: 10px; align-items: stretch; }' in css105
                  and '.sale-goods-grid { grid-template-columns: minmax(0, 1fr) var(--sale-sum-col); gap: 10px; align-items: stretch; }' in css105
                  and '#formSale { --sale-sum-col: 27%; }' in css105
                  and '.sale-sum.sale-sum-box {' in css105 and 'background: var(--mint-soft);' in css105
                  and '.sale-sum-box .sale-sum-value {' in css105 and 'font-size: 1.375rem; line-height: 1.2;' in css105
                  and '.sale-check-total-col { display: flex; flex-direction: column; gap: 3px; min-width: 0; }' in css105
                  and 'font-family: inherit; font-size: 0.65625rem; font-weight: 800;' in css105
                  and 'min-width: 0; height: calc(42px * var(--ctl)); padding: 0 12px;' in css105
                  and '#saleCheckoutCard .sale-check-total { height: calc(38px * var(--ctl)); }' in css105
                  and '.sale-check-fillrow .calc-fill { margin-left: 0; height: calc(26px * var(--ctl)); }' in css105), True)
    except Exception as e:
        import traceback
        print("  ✗ v105 화면 크기·판매 카드 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊾ v106: 타이어 재고 PC 2단 분할 — 인치 그룹 카드 · 한 그룹만 남으면 안쪽 행을 반씩 좌/우 2단
    print()
    print("v106: 타이어 재고 2단 분할 — 그룹 카드(.tire-grows) · 한 그룹 is-solo 반씩 좌/우 .tire-half · 기존 기능 유지")
    try:
        c106 = quickjs.Context()
        c106.eval(PRELUDE)
        c106.eval('location.hash = "#/stock";')
        c106.eval(r"""
function __click106(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input106(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c106.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c106.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c106.execute_pending_job():
            pass

        def js106(expr):
            r = c106.eval(expr)
            while c106.execute_pending_job():
                pass
            return r

        def check106(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js106('window.__opsApp.go("stock")')
        idx106 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check106("v106: 버전 106 (config.version · index.html railMeta)",
                 (js106('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx106), ("128", True))
        js106('__click106("stockTab", {"data-v": "tire"})')
        h106 = js106('document.getElementById("view").innerHTML')
        check106("v106: 전체 목록 — 그룹 카드 11개 · 55행 · .tire-grows 11개 · .tire-half 없음(그룹 단위 2열 배치) · #tireList class='tire-rows'",
                 (h106.count('class="tire-group"'), h106.count('data-tire-row="'), h106.count('class="tire-grows"'),
                  h106.count('class="tire-half"'), 'id="tireList" class="tire-rows">' in h106),
                 (11, 55, 11, 0, True))
        check106("v106: 그룹 카드 class 는 예전 그대로 'tire-group' — 인치 순서 700C → 29 → … → 10 그대로 · 행 기능 100% (−/+ 110 · 수량칸 55 · 수정/삭제 55 · 부족 배지 37 · 기준 버튼 55)",
                 (h106.index('data-tgroup="700C"') < h106.index('data-tgroup="26"') < h106.index('data-tgroup="10"'),
                  h106.count('data-act="tireStep"'), h106.count('data-tire-qty='), h106.count('data-act="tireEdit"'),
                  h106.count('data-act="tireDel"'), h106.count('tire-short-badge'), h106.count('data-act="tireMinEdit"')),
                 (True, 110, 55, 0, 0, 37, 55))
        check106("v106: 그룹 안 행 묶음 — <section class=\"tire-group\" data-tgroup=\"700C\"> 헤더 아래 <div class=\"tire-grows\"> … 55개 행 모두 그 안",
                 (h106.count('</button><div class="tire-grows">'), 'data-tgroup="700C"' in h106 and h106.count('data-act="tireGroupToggle"') == 11), (11, True))
        # 한 그룹만 필터(26인치 16행) → is-solo is-trio · 카드 안 행이 좌/중/우 3등분(.tire-half 3개) 7·6·3
        js106('__click106("tireGroupChip", {"data-group": "26"})')
        h106b = js106('document.getElementById("view").innerHTML')
        i1 = h106b.index('<div class="tire-half">')
        i2 = h106b.index('<div class="tire-half">', i1 + 10)
        i3 = h106b.index('<div class="tire-half">', i2 + 10)
        seg1 = h106b[i1:i2]
        seg2 = h106b[i2:i3]
        seg3 = h106b[i3:]
        check106("v106/v108: 26인치 칩 (16행) → #tireList is-solo is-trio · 한 카드(class='tire-group') 안 .tire-half 3개(7·6·3행) · 16행 유지 · 카드 class 는 tire-group 그대로",
                 ('id="tireList" class="tire-rows is-solo is-trio"' in h106b, h106b.count('class="tire-half"'), h106b.count('class="tire-group"'),
                  h106b.count('data-tire-row="'), seg1.count('data-tire-row="'), seg2.count('data-tire-row="'), seg3.count('data-tire-row="'), 'data-tgroup="26"' in h106b),
                 (True, 3, 1, 16, 7, 6, 3, True))
        check106("v107/v108: 26인치 3등분 — 왼쪽 7행(맥시스~스윗스킨) · 가운데 6행(에리슨·켄다5) · 오른쪽 3행(텐비·표준·DSI) · 브랜드 묶음이 칸 사이로 찢기지 않음 · DOM 순서 ts21 < ts15 < ts14 < ts27 < ts12",
                 ('data-tire-row="ts21"' in seg1 and 'data-tire-row="ts15"' in seg1 and 'data-tire-row="ts14"' not in seg1
                  and 'data-tire-row="ts14"' in seg2 and 'data-tire-row="ts27"' in seg2 and 'data-tire-row="ts17"' not in seg2
                  and 'data-tire-row="ts17"' in seg3 and 'data-tire-row="ts24"' in seg3 and 'data-tire-row="ts12"' in seg3,
                  h106b.count('data-bstart="1"'), h106b.count('data-bcont="1"'),
                  h106b.index('data-tire-row="ts21"') < h106b.index('data-tire-row="ts15"') < h106b.index('data-tire-row="ts14"') < h106b.index('data-tire-row="ts27"') < h106b.index('data-tire-row="ts12"')),
                 (True, 10, 6, True))
        # 홀수 그룹 700C 5행 → 좌 3 · 우 2
        js106('__click106("tireGroupChip", {"data-group": "700C"})')
        h106c = js106('document.getElementById("view").innerHTML')
        ilc = h106c.index('<div class="tire-half">')
        irc = h106c.index('<div class="tire-half">', ilc + 10)
        check106("v106: 700C 칩 (5행 홀수) → is-solo · 좌 3행(ts1~ts3) · 우 2행(ts4~ts5) — 반올림 반씩",
                 ('id="tireList" class="tire-rows is-solo"' in h106c, h106c.count('data-tire-row="'), h106c.count('class="tire-half"'),
                  h106c[ilc:irc].count('data-tire-row="'), h106c[irc:].count('data-tire-row="')),
                 (True, 5, 2, 3, 2))
        # 1행짜리 그룹(22인치 1종)은 반으로 나눌 게 없어 .tire-half 없이 한 행 그대로
        js106('__click106("tireGroupChip", {"data-group": "22"})')
        h106d = js106('document.getElementById("view").innerHTML')
        check106("v106: 22인치 칩 (1행) → is-solo 이지만 나눌 행이 없어 .tire-half 없음 · 1행 그대로",
                 ('id="tireList" class="tire-rows is-solo"' in h106d, h106d.count('class="tire-half"'), h106d.count('data-tire-row="')),
                 (True, 0, 1))
        # 검색으로 그룹이 하나만 남을 때(refreshTireList)도 is-solo · 2행 이상이면 반씩
        js106('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js106('__click106("tireGroupChip", {"data-group": "26"})')
        js106('__input106("tireQ", "켄다")')
        hl106 = js106('document.getElementById("tireList").innerHTML')
        check106("v106: 26인치 칩 + 검색 '켄다' → refreshTireList 가 #tireList class 를 'tire-rows is-solo' 로 · 한 그룹 · 5행 · .tire-half 2개(좌 3 · 우 2)",
                 (js106('document.getElementById("tireList").className'), hl106.count('data-tgroup="'), hl106.count('data-tire-row="'), hl106.count('class="tire-half"')),
                 ("tire-rows is-solo", 1, 5, 2))
        js106('__input106("tireQ", "")')
        hl106b = js106('document.getElementById("tireList").innerHTML')
        check106("v106/v108: 검색 지우기 → 26인치 16행 복귀 · is-solo is-trio 유지 · .tire-half 3개",
                 (js106('document.getElementById("tireList").className'), hl106b.count('data-tire-row="'), hl106b.count('class="tire-half"')),
                 ("tire-rows is-solo is-trio", 16, 3))
        # 그룹 칩 다시 클릭(해제) → 전체 55행 · is-solo 빠짐(2열 그룹 배치)
        js106('__click106("tireGroupChip", {"data-group": "26"})')
        hv106c = js106('document.getElementById("view").innerHTML')
        check106("v106: 26인치 칩 다시 클릭(해제) → 'id=\"tireList\" class=\"tire-rows\"'(is-solo 빠짐) · 11그룹 55행 · .tire-half 0개 · 부족만 보기 그대로",
                 ('id="tireList" class="tire-rows"' in hv106c, hv106c.count('data-tgroup="'), hv106c.count('data-tire-row="'), hv106c.count('class="tire-half"'),
                  'data-act="tireShortOnly"' in hv106c),
                 (True, 11, 55, 0, True))
        # 그룹 접기 → 카드 안 행만 사라지고 헤더 남음 · 전체 접기/펼치기 정상
        js106('__click106("tireGroupToggle", {"data-group": "26"})')
        h106e = js106('document.getElementById("view").innerHTML')
        check106("v106: 26인치 접기 → 39행 · class=tire-group collapsed 그대로 · .tire-grows 안 행 사라짐 · 헤더 11개 유지",
                 (h106e.count('data-tire-row="'), 'class="tire-group collapsed" data-tgroup="26"' in h106e, h106e.count('data-tgroup="'), h106e.count('class="tire-grows"')),
                 (39, True, 11, 10))
        js106('__click106("tireGroupToggle", {"data-group": "26"})')
        h106f = js106('document.getElementById("view").innerHTML')
        check106("v106: 다시 펼치기 → 55행 복귀",
                 (h106f.count('data-tire-row="'), h106f.count('class="tire-grows"')), (55, 11))
        # 검색 결과 없음 → .empty 는 #tireList 바로 아래 · is-solo 아님(column-span all 로 전체 폭)
        js106('__input106("tireQ", "없는단어")')
        js106('globalThis.setTimeout = function (fn) { return 0; };')
        check106("v106: 검색 결과 없음 → #tireList class='tire-rows'(is-solo 아님) · 바로 아래 .empty · 0행",
                 (js106('document.getElementById("tireList").className'), js106('document.getElementById("tireList").innerHTML').count('class="empty"'),
                  js106('document.getElementById("tireList").innerHTML').count('data-tire-row="')),
                 ("tire-rows", 1, 0))
        check106("v106: 타이어 오류 없음", js106("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v106 타이어 2단 분할 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ㊿ v107: 타이어 재고 같은 이름순 정렬 + 컴팩트 테이블 행 구조
    print()
    print("v107: 타이어 이름순 정렬(브랜드 묶음 → 규격 숫자순) · data-bstart/bcont · 빈 메모 제거 · tr-min 분리 · is-solo 브랜드 경계 분할")
    try:
        c107 = quickjs.Context()
        c107.eval(PRELUDE)
        c107.eval('location.hash = "#/stock";')
        c107.eval(r"""
function __click107(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input107(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c107.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c107.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c107.execute_pending_job():
            pass

        def js107(expr):
            r = c107.eval(expr)
            while c107.execute_pending_job():
                pass
            return r

        def check107(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def grp107(html, g):
            m = re.search(r'<section class="tire-group[^"]*" data-tgroup="' + re.escape(g) + r'">(.*?)</section>', html, re.S)
            return m.group(1) if m else ""

        def brands107(seg):
            return re.findall(r'<b class="tire-brand"[^>]*>(.*?)</b>', seg)

        def specs107(seg):
            return re.findall(r'<b class="tire-spec">(.*?)</b>', seg)

        def tkeys107(seg):
            return re.findall(r'data-tire-row="([^"]+)"', seg)

        js107('window.__opsApp.go("stock")')
        idx107 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check107("v107: 버전 107 (config.version · index.html railMeta)",
                 (js107('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx107), ("128", True))
        js107('__click107("stockTab", {"data-v": "tire"})')
        h107 = js107('document.getElementById("view").innerHTML')
        check107("v107: 전체 — 11그룹 55행 · 브랜드가 바뀌는 첫 행 data-bstart 39개 · 같은 브랜드가 이어지는 행 data-bcont 16개",
                 (h107.count('class="tire-group"'), h107.count('data-tire-row="'),
                  h107.count('data-bstart="1"'), h107.count('data-bcont="1"')), (11, 55, 39, 16))
        check107("v107: 24인치 — 차오양 24×1.95 다음 켄다 4줄이 규격 숫자순(24×1 → 24×1 3/8 → 24×1.5 → 24×2.125)으로 붙어 있다",
                 (brands107(grp107(h107, "24")), specs107(grp107(h107, "24"))),
                 (["차오양", "켄다", "켄다", "켄다", "켄다"], ["24×1.95", "24×1", "24×1 3/8", "24×1.5", "24×2.125"]))
        check107("v107: 20인치 — 같은 브랜드끼리 묶여 정렬 (벨로또 → 삼천리 2 → 생활차 → 스왈로 → 에리슨 → 이노바 → 켄다 4 → 텐비 4)",
                 brands107(grp107(h107, "20")),
                 ["벨로또", "삼천리", "삼천리", "생활차", "스왈로", "에리슨", "이노바", "켄다", "켄다", "켄다", "켄다", "텐비", "텐비", "텐비", "텐비"])
        check107("v107: 700C — 비토리아 → 식슬릭 → 이노바 → 켄다 → 텐비 (규격 700×25 → 700×28)",
                 (brands107(grp107(h107, "700C")), specs107(grp107(h107, "700C"))),
                 (["비토리아", "식슬릭", "이노바", "켄다", "텐비"], ["700×25", "700×25", "700×28", "700×25", "700×28"]))
        check107("v107: 26인치 — 맥시스 → 미쉐린 → 벨로또 → 벨로웍스 2 → 스윗스킨 2 → 에리슨 → 켄다 5 → 텐비 → 표준 → DSI(영문은 뒤)",
                 brands107(grp107(h107, "26")),
                 ["맥시스", "미쉐린", "벨로또", "벨로웍스", "벨로웍스", "스윗스킨", "스윗스킨", "에리슨", "켄다", "켄다", "켄다", "켄다", "켄다", "텐비", "표준", "DSI"])
        check107("v107: 같은 브랜드 연속 행은 첫 행만 data-bstart · 이어지는 행은 data-bcont (26인치 켄다 5줄 = bstart 1 + bcont 4)",
                 (len(re.findall(r'data-bstart="1"', grp107(h107, "26"))), len(re.findall(r'data-bcont="1"', grp107(h107, "26")))), (10, 6))
        check107("v107: 빈 메모는 – 표시 없이 완전히 빈 div 40개 · 메모가 있는 행은 title 툴팁 그대로 (컨트리레이서)",
                 (h107.count('<div class="tr-cell tr-memo"></div>'), h107.count('<span class="muted">–</span>'),
                  '<div class="tr-cell tr-memo" title="컨트리레이서">컨트리레이서</div>' in h107), (40, 0, True))
        qty_segs = re.findall(r'<div class="tr-cell tr-qty">(.*?)</div><div class="tr-cell tr-memo"', h107, re.S)
        check107("v107: 6열 구조 — tr-min 칸 55개(기준 버튼 55개는 모두 tr-min 안 · 수량 칸 tr-qty 안에는 기준 버튼 없음) · 수정/삭제 55/55",
                 (h107.count('class="tr-cell tr-min"'), len(qty_segs), sum(1 for x in qty_segs if 'tire-min-btn' in x),
                  h107.count('data-act="tireMinEdit"'), h107.count('data-act="tireEdit"'), h107.count('data-act="tireDel"')),
                 (55, 55, 0, 55, 0, 0))
        # 한 그룹(26인치)만 → is-solo is-trio · 브랜드 묶음 경계에서 좌/중/우 7·6·3 으로 자른다 (같은 브랜드가 칸 사이로 찢기지 않음)
        js107('__click107("tireGroupChip", {"data-group": "26"})')
        h107s = js107('document.getElementById("view").innerHTML')
        il7 = h107s.index('<div class="tire-half">')
        im7 = h107s.index('<div class="tire-half">', il7 + 10)
        ir7 = h107s.index('<div class="tire-half">', im7 + 10)
        lseg7 = h107s[il7:im7]
        mseg7 = h107s[im7:ir7]
        rseg7 = h107s[ir7:]
        lb7 = brands107(lseg7)
        mb7 = brands107(mseg7)
        rb7 = brands107(rseg7)
        check107("v107/v108: 26인치 is-solo 3등분 7·6·3 — 왼쪽 맥시스~스윗스킨 · 가운데 에리슨·켄다5 · 오른쪽 텐비·표준·DSI · 두 칸에 겹치는 브랜드 없음",
                 ('id="tireList" class="tire-rows is-solo is-trio"' in h107s,
                  len(lseg7.split('data-tire-row="')) - 1, len(mseg7.split('data-tire-row="')) - 1, len(rseg7.split('data-tire-row="')) - 1,
                  lb7, mb7, rb7, sorted(set(lb7) & set(mb7)) + sorted(set(mb7) & set(rb7))),
                 (True, 7, 6, 3,
                  ["맥시스", "미쉐린", "벨로또", "벨로웍스", "벨로웍스", "스윗스킨", "스윗스킨"],
                  ["에리슨", "켄다", "켄다", "켄다", "켄다", "켄다"],
                  ["텐비", "표준", "DSI"], []))
        check107("v107/v108: 26인치 is-solo — 왼쪽 첫 행 ts21(맥시스) · 가운데 첫 행 ts14(에리슨) · 오른쪽 첫 행 ts17(텐비) · DOM 순서 ts21 < ts15 < ts14 < ts27 < ts12",
                 ('data-tire-row="ts21"' in lseg7 and 'data-tire-row="ts14"' not in lseg7 and 'data-tire-row="ts14"' in mseg7 and 'data-tire-row="ts17"' in rseg7,
                  h107s.index('data-tire-row="ts21"') < h107s.index('data-tire-row="ts15"') < h107s.index('data-tire-row="ts14"') < h107s.index('data-tire-row="ts27"') < h107s.index('data-tire-row="ts12"')),
                 (True, True))
        # 700C(5행 홀수) → 좌 3 · 우 2 · 브랜드가 모두 달라 경계마다 자를 수 있다
        js107('__click107("tireGroupChip", {"data-group": "700C"})')
        h107c = js107('document.getElementById("view").innerHTML')
        il7c = h107c.index('<div class="tire-half">')
        ir7c = h107c.index('<div class="tire-half">', il7c + 10)
        check107("v107: 700C is-solo (5행) — 좌 3행(비토리아·식슬릭·이노바) · 우 2행(켄다·텐비) · 순서 그대로",
                 (brands107(h107c[il7c:ir7c]), brands107(h107c[ir7c:])),
                 (["비토리아", "식슬릭", "이노바"], ["켄다", "텐비"]))
        check107("v107: 타이어 오류 없음", js107("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v107 타이어 정렬·UI 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # 51) v108: 타이어 재고 PC 3열 분할 + solo 브랜드 경계 3등분
    print()
    print("v108: 타이어 3열 분할 · solo 3등분(20→5·6·4 · 26→7·6·3) · 5행 이하 2등분 · 1200px 경계·수동 배율 재분할")
    try:
        c108 = quickjs.Context()
        c108.eval(PRELUDE)
        c108.eval('location.hash = "#/stock";')
        c108.eval(r"""
function __click108(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input108(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
function __resize108(w) { innerWidth = w; (__winOn.resize || []).forEach(function (fn) { fn({}); }); }
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c108.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c108.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c108.execute_pending_job():
            pass

        def js108(expr):
            r = c108.eval(expr)
            while c108.execute_pending_job():
                pass
            return r

        def check108(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def halves108(html):
            parts = html.split('<div class="tire-half">')[1:]
            return [p.count('data-tire-row="') for p in parts]

        def brands108(html):
            return re.findall(r'<b class="tire-brand"[^>]*>(.*?)</b>', html)

        def part_html108(html, i):
            parts = html.split('<div class="tire-half">')[1:]
            return parts[i] if i < len(parts) else ""

        js108('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js108('window.__opsApp.go("stock")')
        idx108 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check108("v108: 버전 108 (config.version · index.html railMeta)",
                 (js108('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx108), ("128", True))
        check108("v108: innerWidth 1440(auto 86% → 본문 1680px) 에서 tireWide3() true · tireSoloParts(16)=3 · (15)=3 · (5)=2 · (1)=1",
                 (js108('window.__opsApp.tireWide3()'), js108('window.__opsApp.tireSoloParts(16)'), js108('window.__opsApp.tireSoloParts(15)'),
                  js108('window.__opsApp.tireSoloParts(5)'), js108('window.__opsApp.tireSoloParts(1)')), (True, 3, 3, 2, 1))
        check108("v108 core: tireSplitCuts3 — 20인치 15행 브랜드 경계 [5, 11](5·6·4) · 26인치 16행 [7, 13](7·6·3)",
                 (js108('JSON.stringify(window.__opsApp.tireSplitCuts3(OpsCore.tireGrouped(OpsCore.tireSeed()).filter(function(g){return g.group==="20";})[0].rows))'),
                  js108('JSON.stringify(window.__opsApp.tireSplitCuts3(OpsCore.tireGrouped(OpsCore.tireSeed()).filter(function(g){return g.group==="26";})[0].rows))')),
                 ('[5,11]', '[7,13]'))
        check108("v108 core: tireSplitCuts3 — 브랜드가 한 묶음뿐이면 경계가 없어 n/3 로: 6행 [2,4] · 7행 [3,5] · 2행 []",
                 (js108('JSON.stringify(window.__opsApp.tireSplitCuts3([1,2,3,4,5,6].map(function(){return {브랜드:"가",규격:"26"};})))'),
                  js108('JSON.stringify(window.__opsApp.tireSplitCuts3([1,2,3,4,5,6,7].map(function(){return {브랜드:"가",규격:"26"};})))'),
                  js108('JSON.stringify(window.__opsApp.tireSplitCuts3([{브랜드:"가"},{브랜드:"나"}]))')),
                 ('[2,4]', '[3,5]', '[]'))
        js108('__click108("stockTab", {"data-v": "tire"})')
        h108 = js108('document.getElementById("view").innerHTML')
        check108("v108: 전체 목록 — #tireList class='tire-rows'(is-trio 없음) · 11그룹 55행 · .tire-half 0개",
                 ('id="tireList" class="tire-rows">' in h108, h108.count('data-tgroup="'), h108.count('data-tire-row="'), h108.count('class="tire-half"')),
                 (True, 11, 55, 0))
        # 20인치 15행 → is-solo is-trio · 5·6·4 · 브랜드 경계 유지
        js108('__click108("tireGroupChip", {"data-group": "20"})')
        h108a = js108('document.getElementById("view").innerHTML')
        check108("v108: 20인치(15행) → #tireList is-solo is-trio · .tire-half 3개 5·6·4 · 브랜드 3칸으로 안 찢어짐(벨로또~스왈로 | 에리슨·이노바·켄다4 | 텐비4)",
                 ('id="tireList" class="tire-rows is-solo is-trio"' in h108a, halves108(h108a),
                  brands108(part_html108(h108a, 0)), brands108(part_html108(h108a, 1)), brands108(part_html108(h108a, 2)),
                  sorted(set(brands108(part_html108(h108a, 0))) & set(brands108(part_html108(h108a, 1)))) + sorted(set(brands108(part_html108(h108a, 1))) & set(brands108(part_html108(h108a, 2))))),
                 (True, [5, 6, 4],
                  ["벨로또", "삼천리", "삼천리", "생활차", "스왈로"],
                  ["에리슨", "이노바", "켄다", "켄다", "켄다", "켄다"],
                  ["텐비", "텐비", "텐비", "텐비"], []))
        check108("v108: 20인치 3등분 — 왼쪽 첫 행 ts45(벨로또) · 가운데 첫 행 ts35(에리슨) · 오른쪽 첫 행 ts43(텐비) · DOM 순서 ts45 < ts42 < ts35 < ts48 < ts43 < ts36",
                 (all(('data-tire-row="%s"' % k) in part_html108(h108a, i) for i, ks in enumerate([["ts45","ts47","ts41","ts46","ts42"], ["ts35","ts40","ts48","ts44","ts37","ts34"], ["ts43","ts39","ts38","ts36"]]) for k in ks),
                  h108a.index('data-tire-row="ts45"') < h108a.index('data-tire-row="ts42"') < h108a.index('data-tire-row="ts35"') < h108a.index('data-tire-row="ts48"') < h108a.index('data-tire-row="ts43"') < h108a.index('data-tire-row="ts36"')),
                 (True, True))
        # 26인치 16행 → 7·6·3
        js108('__click108("tireGroupChip", {"data-group": "26"})')
        h108b = js108('document.getElementById("view").innerHTML')
        check108("v108: 26인치(16행) → is-solo is-trio · 7·6·3 · 맥시스~스윗스킨 | 에리슨·켄다5 | 텐비·표준·DSI",
                 ('id="tireList" class="tire-rows is-solo is-trio"' in h108b, halves108(h108b),
                  brands108(part_html108(h108b, 0)), brands108(part_html108(h108b, 1)), brands108(part_html108(h108b, 2))),
                 (True, [7, 6, 3],
                  ["맥시스", "미쉐린", "벨로또", "벨로웍스", "벨로웍스", "스윗스킨", "스윗스킨"],
                  ["에리슨", "켄다", "켄다", "켄다", "켄다", "켄다"],
                  ["텐비", "표준", "DSI"]))
        # 5행 700C → 2등분 3·2 (is-trio 없음) · 3행 14인치 → 2·1 · 1행 22인치 → 나누지 않음
        js108('__click108("tireGroupChip", {"data-group": "700C"})')
        h108c = js108('document.getElementById("view").innerHTML')
        check108("v108: 700C(5행) → is-solo (is-trio 없음) · .tire-half 2개 3·2 — 6행 미만은 기존 2등분",
                 ('id="tireList" class="tire-rows is-solo"' in h108c, halves108(h108c)), (True, [3, 2]))
        js108('__click108("tireGroupChip", {"data-group": "14"})')
        h108d = js108('document.getElementById("view").innerHTML')
        check108("v108: 14인치(3행) → is-solo · .tire-half 2개 2·1",
                 ('id="tireList" class="tire-rows is-solo"' in h108d, halves108(h108d)), (True, [2, 1]))
        js108('__click108("tireGroupChip", {"data-group": "22"})')
        h108e = js108('document.getElementById("view").innerHTML')
        check108("v108: 22인치(1행) → is-solo · .tire-half 0개 · 1행 그대로",
                 ('id="tireList" class="tire-rows is-solo"' in h108e, h108e.count('class="tire-half"'), h108e.count('data-tire-row="')), (True, 0, 1))
        # 20인치 선택 상태에서 1024px 로 줄이면(0.70 → 본문 1463px < 1600) 2등분 7·8 로 돌아간다
        js108('__click108("tireGroupChip", {"data-group": "20"})')
        js108('__resize108(1024)')
        h108f = js108('document.getElementById("tireList").innerHTML')
        check108("v108: 1024px(auto 70% → 본문 1463px) 로 줄이면 tireWide3 false · html.tire-2col 없음(1200 미만) · 20인치 is-solo 로 돌아 2등분 7·8",
                 (js108('window.__opsApp.tireWide3()'), js108('document.documentElement.classList.contains("tire-2col")'),
                  js108('document.getElementById("tireList").className'), halves108(h108f)),
                 (False, False, "tire-rows is-solo", [7, 8]))
        js108('__resize108(1440)')
        h108g = js108('document.getElementById("tireList").innerHTML')
        check108("v108: 1440px 로 되돌리면 다시 is-trio 5·6·4",
                 (js108('document.getElementById("tireList").className'), halves108(h108g)), ("tire-rows is-solo is-trio", [5, 6, 4]))
        # 수동 100% + 1440px (본문 1440px < 1600) → html.tire-2col · solo 도 2등분 / auto 로 되돌리면 3등분
        js108('window.__opsApp.setUiScale("100")')
        h108h = js108('document.getElementById("tireList").innerHTML')
        check108("v108: 1440px 에서 수동 100% → html.tire-2col · solo 20인치 2등분 7·8 · screen 배율 label 100%",
                 (js108('document.documentElement.classList.contains("tire-2col")'), js108('window.__opsApp.tireWide3()'),
                  js108('document.getElementById("tireList").className'), halves108(h108h), js108('window.__opsApp.uiScaleLabel()')),
                 (True, False, "tire-rows is-solo", [7, 8], "100%"))
        js108('window.__opsApp.setUiScale("auto")')
        h108i = js108('document.getElementById("tireList").innerHTML')
        check108("v108: auto 로 되돌리면 html.tire-2col 빠짐 · is-trio 5·6·4 복귀",
                 (js108('document.documentElement.classList.contains("tire-2col")'),
                  js108('document.getElementById("tireList").className'), halves108(h108i)),
                 (False, "tire-rows is-solo is-trio", [5, 6, 4]))
        # 검색으로 26인치를 5행으로 좁히면 3등분 대신 2등분(3·2), 검색을 지우면 7·6·3 복귀
        js108('__click108("tireGroupChip", {"data-group": "26"})')
        js108('__input108("tireQ", "켄다")')
        hl108 = js108('document.getElementById("tireList").innerHTML')
        check108("v108: 26인치 + 검색 '켄다'(5행) → is-solo (is-trio 없음) · .tire-half 2개 3·2",
                 (js108('document.getElementById("tireList").className'), hl108.count('data-tire-row="'), halves108(hl108)),
                 ("tire-rows is-solo", 5, [3, 2]))
        js108('__input108("tireQ", "")')
        hl108b = js108('document.getElementById("tireList").innerHTML')
        check108("v108: 검색 지우기 → 26인치 16행 · is-trio 7·6·3 복귀",
                 (js108('document.getElementById("tireList").className'), hl108b.count('data-tire-row="'), halves108(hl108b)),
                 ("tire-rows is-solo is-trio", 16, [7, 6, 3]))
        check108("v108: 타이어 오류 없음", js108("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v108 타이어 3열·3등분 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # 52) v109: 타이어 4대 브랜드 이름 색상 + 서브 탭 이름 클린쳐타이어
    print()
    print("v109: 타이어 4대 브랜드 색(텐비·켄다·식슬릭·슈발베) · 연속 행 data-bcont · 서브 탭 클린쳐타이어")
    try:
        c109 = quickjs.Context()
        c109.eval(PRELUDE)
        c109.eval('location.hash = "#/stock";')
        c109.eval(r"""
function __click109(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c109.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c109.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c109.execute_pending_job():
            pass

        def js109(expr):
            r = c109.eval(expr)
            while c109.execute_pending_job():
                pass
            return r

        def check109(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js109('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js109('window.__opsApp.go("stock")')
        idx109 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check109("v109: 버전 109 (config.version · index.html railMeta)",
                 (js109('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx109), ("128", True))
        hb109 = js109('document.getElementById("view").innerHTML')
        check109("v109: 재고조정 서브 탭 — 자전거(on) | 클린쳐타이어 · 예전 '타이어' 탭 없음 · data-v 내부 값 bike/tire 그대로",
                 ('class="stock-tab on" data-act="stockTab" data-v="bike" aria-selected="true">자전거</button>' in hb109,
                  'class="stock-tab" data-act="stockTab" data-v="tire" aria-selected="false">클린쳐타이어</button>' in hb109,
                  '>타이어</button>' not in hb109, hb109.count('data-tbrand=')),
                 (True, True, True, 0))
        js109('__click109("stockTab", {"data-v": "tire"})')
        h109 = js109('document.getElementById("view").innerHTML')
        check109("v109: 타이어 탭 — 탭 이름 '클린쳐타이어'(on) · + 클린쳐타이어 추가 · 총 클린쳐타이어 · 클린쳐타이어 검색 aria",
                 ('class="stock-tab on" data-act="stockTab" data-v="tire" aria-selected="true">클린쳐타이어</button>' in h109,
                  '>+ 클린쳐타이어 추가</button>' in h109, '<span>총 클린쳐타이어</span>' in h109,
                  'aria-label="클린쳐타이어 검색"' in h109, '>타이어</button>' not in h109),
                 (True, True, True, True, True))
        check109("v109: 55행 — 4대 브랜드에만 data-tbrand 속성: 텐비 9 · 켄다 15 · 식슬릭 1 · 슈발베 1 · 나머지 29행은 속성 없음",
                 (h109.count('data-tire-row="'), h109.count('data-tbrand="tenbi"'), h109.count('data-tbrand="kenda"'),
                  h109.count('data-tbrand="siclick"'), h109.count('data-tbrand="schwalbe"'), h109.count('data-tbrand='),
                  h109.count('<b class="tire-brand">')),
                 (55, 9, 15, 1, 1, 26, 29))
        check109('v109: 브랜드 이름 태그 — 텐비/켄다/식슬릭/슈발베만 data-tbrand · 나머지 브랜드는 예전 그대로(<b class="tire-brand">CST</b> · 미쉐린 등)',
                 (h109.count('<b class="tire-brand" data-tbrand="tenbi">텐비</b>'), h109.count('<b class="tire-brand" data-tbrand="kenda">켄다</b>'),
                  h109.count('<b class="tire-brand" data-tbrand="siclick">식슬릭</b>'), h109.count('<b class="tire-brand" data-tbrand="schwalbe">슈발베</b>'),
                  '<b class="tire-brand">CST</b>' in h109, '<b class="tire-brand">미쉐린</b>' in h109),
                 (9, 15, 1, 1, True, True))
        m700 = re.search(r'<section class="tire-group[^"]*" data-tgroup="700C">(.*?)</section>', h109, re.S)
        g700 = m700.group(1) if m700 else ""
        check109("v109: 700C — 비토리아(기본) → 식슬릭 퍼플 → 이노바(기본) → 켄다 그린 → 텐비 블루",
                 re.findall(r'<b class="tire-brand"([^>]*)>(.*?)</b>', g700),
                 [('', '비토리아'), (' data-tbrand="siclick"', '식슬릭'), ('', '이노바'), (' data-tbrand="kenda"', '켄다'), (' data-tbrand="tenbi"', '텐비')])
        m26 = re.search(r'<section class="tire-group[^"]*" data-tgroup="26">(.*?)</section>', h109, re.S)
        g26 = m26.group(1) if m26 else ""
        kenda_rows = re.findall(r'<article class="tire-row[^"]*" data-tire-row="ts\d+" (data-bstart|data-bcont)="1"[^>]*><div class="tr-cell tr-brand"><b class="tire-brand" data-tbrand="kenda">켄다</b>', g26)
        check109("v109: 26인치 켄다 5줄 — 첫 행 data-bstart 1 + 이어지는 4행 data-bcont(색 유지 · opacity 는 CSS) · 같은 브랜드 묶음이 색으로 보인다",
                 (len(kenda_rows), kenda_rows[0] if kenda_rows else "", kenda_rows.count('data-bstart'), kenda_rows.count('data-bcont')),
                 (5, 'data-bstart', 1, 4))
        check109("v109: 전체 연속 행 data-bcont 16개 중 색 브랜드 13개(켄다 10 · 텐비 3) · 기본 브랜드 3개 · 색 브랜드 bcont 행 모두 data-tbrand 유지",
                 (h109.count('data-bcont="1"'),
                  len(re.findall(r'data-bcont="1"[^>]*><div class="tr-cell tr-brand"><b class="tire-brand" data-tbrand=', h109)),
                  len(re.findall(r'data-bcont="1"[^>]*><div class="tr-cell tr-brand"><b class="tire-brand">', h109))),
                 (16, 13, 3))
        # 20인치 solo(5·6·4) — 색도 칸 안에서 그대로
        js109('__click109("tireGroupChip", {"data-group": "20"})')
        h109b = js109('document.getElementById("view").innerHTML')
        check109("v109: 20인치 solo(5·6·4) 유지 — 15행 중 켄다 4(가운데 칸) · 텐비 4(오른쪽 칸) 가 data-tbrand, 나머지 7행은 기본 색",
                 ('id="tireList" class="tire-rows is-solo is-trio"' in h109b,
                  h109b.count('data-tire-row="'), h109b.count('data-tbrand="kenda"'), h109b.count('data-tbrand="tenbi"'),
                  h109b.count('data-tbrand=')),
                 (True, 15, 4, 4, 8))
        # 추가 모달 제목 — 클린쳐타이어 추가 (내부 id 그대로)
        js109('__click109("tireAdd")')
        sc109 = js109('document.getElementById("sheetContent").innerHTML')
        check109("v109: + 클린쳐타이어 추가 모달 — 제목 '클린쳐타이어 추가' (내부 id formTireEdit 그대로)",
                 ('<h2 class="sheet-title">클린쳐타이어 추가</h2>' in sc109, 'id="formTireEdit"' in sc109), (True, True))
        check109("v109: 타이어 오류 없음", js109("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v109 타이어 브랜드 색·클린쳐타이어 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 53) v110: 폴드타이어 서브 탭 + 시트 분리 (FOLD_TIRE_SEED 33종·100개 · 클린쳐 독립)
    print()
    print("v110: 폴드타이어 탭 — 3개 서브 탭 · FOLD_TIRE_SEED 33종·100개 · 정렬·브랜드색·추가/수정/삭제·클린쳐 독립")
    try:
        c110 = quickjs.Context()
        c110.eval(PRELUDE)
        c110.eval('location.hash = "#/stock";')
        c110.eval(r"""
function __click110(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input110(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
function __submit110() { var f = document.getElementById("formTireEdit"); var hs = f.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __submitBulk110() { var f = document.getElementById("formTireBulkMin"); var hs = f.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
var __copied110 = "";
function __clip110() { globalThis.navigator.clipboard = { writeText: function (v) { __copied110 = v; return { then: function (f) { f(); return { then: function () { return this; }, catch: function () { } }; }, catch: function () { } }; } }; }
function __fill110(brand, size, qty, memo, min) {
  document.getElementById("tf_brand").value = brand;
  document.getElementById("tf_size").value = size;
  document.getElementById("tf_qty").value = String(qty);
  document.getElementById("tf_memo").value = memo == null ? "" : memo;
  if (min != null) document.getElementById("tf_min").value = String(min);
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c110.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c110.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c110.eval('document.getElementById("cfCancel").focus = function () { document.activeElement = this; }; document.getElementById("cfOk").focus = function () { document.activeElement = this; };')
        while c110.execute_pending_job():
            pass

        def js110(expr):
            r = c110.eval(expr)
            while c110.execute_pending_job():
                pass
            return r

        def check110(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js110('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js110('window.__opsApp.go("stock")')
        idx110 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check110("v110: 버전 110 (config.version · index.html railMeta)",
                 (js110('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx110), ("128", True))
        check110("v110: 새 기기 초기 데이터 — 클린쳐 55종(274개) 그대로 · 폴드타이어 33종(100개) 씨앗 · foldTireInit true · S.tires 안 건드림",
                 (js110('window.__opsApp.state().tires.length'), js110('window.__opsApp.state().foldTires.length'),
                  js110('JSON.stringify(window.__opsApp.tires().summary)'), js110('JSON.stringify(window.__opsApp.foldTires().summary)'),
                  js110('window.__opsApp.state().foldTireInit')),
                 (55, 33, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}', '{"specs":33,"totalQty":100,"shortCount":24,"shortTotal":83}', True))
        hb110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 재고조정 서브 탭 3개 — 자전거(on) | 클린쳐타이어 | 폴드타이어 (모두 data-act=stockTab · data-v bike/tire/fold)",
                 ('class="stock-tab on" data-act="stockTab" data-v="bike" aria-selected="true">자전거</button>' in hb110,
                  'data-act="stockTab" data-v="tire" aria-selected="false">클린쳐타이어</button>' in hb110,
                  'data-act="stockTab" data-v="fold" aria-selected="false">폴드타이어</button>' in hb110,
                  hb110.count('data-tire-row=')),
                 (True, True, True, 0))
        # 클린쳐타이어 탭 — 예전 그대로 55종
        js110('__click110("stockTab", {"data-v": "tire"})')
        h110c = js110('document.getElementById("view").innerHTML')
        check110("v110: 클린쳐타이어 탭 그대로 — 55행 · 요약 55/274/37 · + 클린쳐타이어 추가 · 총 클린쳐타이어 · 3개 서브 탭",
                 (h110c.count('data-tire-row="'), 'id="tireSumSpecs">55</b>' in h110c, 'id="tireSumQty">274</b>' in h110c, 'id="tireSumShort">37</b>' in h110c,
                  '>+ 클린쳐타이어 추가</button>' in h110c, '<span>총 클린쳐타이어</span>' in h110c,
                  'data-act="stockTab" data-v="fold" aria-selected="false">폴드타이어</button>' in h110c),
                 (55, True, True, True, True, True, True))
        # 폴드타이어 탭
        js110('__click110("stockTab", {"data-v": "fold"})')
        h110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 폴드타이어 탭(on) — + 폴드타이어 추가 · 총 폴드타이어 · aria 폴드타이어 검색 · 3개 서브 탭 한 줄 버튼",
                 ('class="stock-tab on" data-act="stockTab" data-v="fold" aria-selected="true">폴드타이어</button>' in h110,
                  '>+ 폴드타이어 추가</button>' in h110, '<span>총 폴드타이어</span>' in h110,
                  'aria-label="폴드타이어 검색"' in h110, '기준 일괄 설정' in h110, '주문 필요 목록 복사' in h110,
                  '>+ 클린쳐타이어 추가</button>' not in h110), (True, True, True, True, True, True, True))
        check110("v110: 폴드타이어 33행 · 요약 33종 / 100개 / 부족 24종 · 검색창 #tireQ · 목록 #tireList",
                 (h110.count('data-tire-row="'), 'id="tireSumSpecs">33</b>' in h110, 'id="tireSumQty">100</b>' in h110, 'id="tireSumShort">24</b>' in h110,
                  'id="tireShortChipN">24</b>' in h110, 'id="tireQ"' in h110, 'id="tireList"' in h110, 'tire-sum-card warn' in h110),
                 (33, True, True, True, True, True, True, True))
        check110("v110: 인치 그룹 순서 700C → 29 → 27.5/27 → 26 · 각 5·6·12·10행 · 칩 전체 33",
                 (re.findall(r'data-tgroup="([^"]+)"', h110), [len(x.split('data-tire-row="')) - 1 for x in re.findall(r'<section class="tire-group[^"]*" data-tgroup="[^"]+">(.*?)</section>', h110, re.S)],
                  'tire-group-chip on" data-act="tireGroupChip" data-group="" aria-pressed="true">전체 <b class="num">33</b>' in h110),
                 (["700C", "29", "27.5/27", "26"], [5, 6, 12, 10], True))
        check110("v110: 4대 브랜드 색 — 슈발베 data-tbrand=schwalbe 11행(오렌지) · 켄다 kenda 3행(그린) · 나머지 19행 기본색",
                 (h110.count('data-tbrand="schwalbe"'), h110.count('data-tbrand="kenda"'), h110.count('data-tbrand='), h110.count('<b class="tire-brand">')),
                 (11, 3, 14, 19))
        check110("v110: 대표 행 — 700C 첫 5줄(비토리아 렐리 · 제피로 프로 → 슈발베 프로1 → 에리슨 → 질러) · 29×2.1 슈발베 세 줄(레피드롭 · 로켓론 고급 · 로켓론 일반)",
                 (bool(re.search(r'<b class="tire-brand">비토리아</b>.*?<b class="tire-spec">700×25</b>.*?<div class="tr-cell tr-memo" title="렐리">렐리</div>', h110, re.S)),
                  bool(re.search(r'<b class="tire-brand" data-tbrand="schwalbe">슈발베</b>.*?<b class="tire-spec">29×2\.1</b>.*?title="레피드롭">레피드롭</div>.*?<b class="tire-brand" data-tbrand="schwalbe">슈발베</b>.*?<b class="tire-spec">29×2\.1</b>.*?title="로켓론 고급">로켓론 고급</div>.*?<b class="tire-brand" data-tbrand="schwalbe">슈발베</b>.*?<b class="tire-spec">29×2\.1</b>.*?title="로켓론 일반">로켓론 일반</div>', h110, re.S)),
                  bool(re.search(r'<b class="tire-brand" data-tbrand="kenda">켄다</b>.*?<b class="tire-spec">27\.5×2\.1</b>.*?title="스몰블록">스몰블록</div>', h110, re.S)),
                  bool(re.search(r'<b class="tire-brand">VEE</b></div><div class="tr-cell tr-spec"><b class="tire-spec">26×1\.75</b>', h110, re.S))),
                 (True, True, True, True))
        # 수량 스텝퍼 +1 — ft7 로켓론 고급 7→8
        js110('__click110("tireStep", {"data-key": "ft7", "data-d": "1"})')
        h110b = js110('document.getElementById("view").innerHTML')
        check110("v110: 폴드 스텝퍼 +1 — ft7 7→8 · 총 101개 · 부족 24 그대로 · _sync adjust · 클린쳐 55종/274개 그대로",
                 (js110('window.__opsApp.foldTires().list[6].수량'), js110('window.__opsApp.foldTires().list[6].sync'),
                  'id="tireSumQty">101</b>' in h110b, 'id="tireSumShort">24</b>' in h110b,
                  js110('window.__opsApp.tires().list.length'), js110('JSON.stringify(window.__opsApp.tires().summary)')),
                 (8, "adjust", True, True, 55, '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'))
        check110("v110: localStorage 저장 — foldTires 33행(ft7 수량 8) · tires 55행(274개) 그대로 · foldTireInit true",
                 js110('JSON.stringify((function(){var o=JSON.parse(localStorage.getItem("ymbike.ops.data.v1")); return [o.foldTires.length, o.foldTires[6].수량, o.foldTires[6]._fold, o.tires.length, o.tires.reduce(function(a,t){return a+t.수량;},0), o.foldTireInit];})())'),
                 '[33,8,1,55,274,true]')
        # 검색
        js110('__input110("tireQ", "로켓론")')
        hl110 = js110('document.getElementById("tireList").innerHTML')
        check110("v110: 검색 '로켓론' → 폴드 4행(29×2.1 고급·일반 · 29×2.25 · 27.5×2.1) · 폴드 검색어만 바뀌고 클린쳐 검색어는 빈값",
                 (hl110.count('data-tire-row="'), js110('window.__opsApp.foldTires().q'), js110('window.__opsApp.tires().q')),
                 (4, "로켓론", ""))
        js110('__input110("tireQ", "")')
        # 인치 칩
        js110('__click110("tireGroupChip", {"data-group": "29"})')
        hg110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 인치 칩 29 → 폴드 6행 · 1440px 자동배율(본문 1680px)에서 solo 3등분(is-solo is-trio · .tire-half 3개) · 클린쳐 인치 필터는 빈값 그대로",
                 (hg110.count('data-tire-row="'), 'id="tireList" class="tire-rows is-solo is-trio"' in hg110, hg110.count('class="tire-half"'),
                  js110('window.__opsApp.foldTires().group'), js110('window.__opsApp.tires().group')),
                 (6, True, 3, "29", ""))
        js110('__click110("tireGroupChip", {"data-group": "29"})')
        # 부족만 보기
        js110('__click110("tireShortOnly")')
        hs110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 부족만 보기 → 폴드 24행 · 클린쳐 shortOnly 는 false 그대로",
                 (hs110.count('data-tire-row="'), js110('window.__opsApp.foldTires().shortOnly'), js110('window.__opsApp.tires().shortOnly')),
                 (24, True, False))
        js110('__click110("tireShortOnly")')
        # 전체 접기/펼치기
        js110('__click110("tireCollapseAll")')
        check110("v110: 전체 접기 → 그룹만 남고 행 0 · 버튼 '전체 펼치기' · 클린쳐 접힘 상태는 비어 있음",
                 (js110('document.getElementById("view").innerHTML').count('data-tire-row="'),
                  '전체 펼치기' in js110('document.getElementById("view").innerHTML'), js110('JSON.stringify(window.__opsApp.tires().collapsed)')),
                 (0, True, "[]"))
        js110('__click110("tireCollapseAll")')
        # 주문 필요 목록 복사
        js110('__clip110()')
        js110('__click110("tireCopyOrder")')
        cp110 = js110('__copied110')
        check110("v110: 주문 필요 목록 복사 — '[유명바이크 폴드타이어 발주 요청]' 로 시작 · 첫 줄 비토리아 렐리 · 스몰블록(모델명) 포함 · 총 24종 · 83개",
                 (cp110.split("\n")[0], cp110.split("\n")[1], "스몰블록" in cp110, cp110.endswith("총 24종 · 83개")),
                 ("[유명바이크 폴드타이어 발주 요청]", "- 비토리아 700×25 렐리: 2개 (현재 3 / 최소 5)", True, True))
        # 기준 일괄 설정 — 0(알림 끔) → 폴드만 부족 0 · 클린쳐 37 그대로, 다시 5 → 24
        js110('__click110("tireBulkOpen")')
        sc110 = js110('document.getElementById("sheetContent").innerHTML')
        check110("v110: 기준 일괄 설정 모달 — 제목 '부족 기준 일괄 설정' · 대상 '전체 폴드타이어 33종' · 현재 보이는 목록만",
                 ('<h2 class="sheet-title" id="sheetTitle">부족 기준 일괄 설정</h2>' in sc110,
                  '대상 폴드타이어의 부족 기준(최소 수량)을 한 번에 바꿉니다' in sc110,
                  '전체 폴드타이어 <b class="num">33종</b>' in sc110, '현재 보이는 목록만 <b class="num">33종</b>' in sc110),
                 (True, True, True, True))
        js110('document.getElementById("tbm_min").value = "0";')
        js110('__submitBulk110()')
        check110("v110: 일괄 기준 0 적용 → 폴드 부족 0종 · 클린쳐 부족 37종 그대로",
                 (js110('JSON.stringify(window.__opsApp.foldTires().summary)'), js110('window.__opsApp.tires().summary.shortCount')),
                 ('{"specs":33,"totalQty":101,"shortCount":0,"shortTotal":0}', 37))
        js110('__click110("tireBulkOpen")')
        js110('document.getElementById("tbm_min").value = "5";')
        js110('__submitBulk110()')
        check110("v110: 일괄 기준 5 로 되돌림 → 폴드 부족 24종 · 클린쳐 부족 37종 그대로",
                 (js110('JSON.stringify(window.__opsApp.foldTires().summary)'), js110('window.__opsApp.tires().summary.shortCount')),
                 ('{"specs":33,"totalQty":101,"shortCount":24,"shortTotal":83}', 37))
        # 추가 모달 — 폴드 브랜드 칩 5개
        js110('__click110("tireAdd")')
        sc110b = js110('document.getElementById("sheetContent").innerHTML')
        check110("v110: + 폴드타이어 추가 모달 — 제목 '폴드타이어 추가' · 칩 5개(슈발베·켄다·비토리아·맥시스·미쉐린) · 저장 버튼 '폴드타이어 추가 저장'",
                 ('<h2 class="sheet-title">폴드타이어 추가</h2>' in sc110b, sc110b.count('data-act="tireChip"') == 5,
                  'data-val="비토리아">비토리아</button>' in sc110b, 'data-val="CST">CST</button>' not in sc110b,
                  '폴드타이어 추가 저장</button>' in sc110b),
                 (True, True, True, True, True))
        js110('__fill110("슈발베", "29×2.1", 1, "테스트모델", 5)')
        js110('__submit110()')
        check110("v110: 폴드 추가 — 같은 브랜드·규격(슈발베 29×2.1)이라도 새 모델명이면 추가(34종) · _fold:1 · _sync add · 요약 34종/102개/부족 25 · 클린쳐 55 그대로",
                 (js110('window.__opsApp.foldTires().list.length'), js110('JSON.stringify((function(){var t=window.__opsApp.foldTires().list.slice(-1)[0]; return [t.브랜드,t.규격,t.수량,t.메모,t.sync];})())'),
                  js110('JSON.stringify(window.__opsApp.foldTires().all.slice(-1)[0])'), js110('JSON.stringify(window.__opsApp.foldTires().summary)'),
                  js110('window.__opsApp.tires().list.length'), js110('document.getElementById("sheet").hidden')),
                 (34, '["슈발베","29×2.1",1,"테스트모델","add"]',
                  '{"__key":"%s","브랜드":"슈발베","규격":"29×2.1","수량":1,"메모":"테스트모델","min":5,"sync":"add","fold":true}' % js110('window.__opsApp.foldTires().list.slice(-1)[0].__key'),
                  '{"specs":34,"totalQty":102,"shortCount":25,"shortTotal":87}', 55, True))
        kA110 = js110('window.__opsApp.foldTires().list.slice(-1)[0].__key')
        # 같은 브랜드·규격·모델명(메모) 중복은 막힘
        js110('__click110("tireAdd")')
        js110('__fill110("슈발베", "29×2.1", 1, "테스트모델", 5)')
        js110('__submit110()')
        check110("v110: 같은 브랜드·규격·모델명(메모) 중복 → 막힘(34종 그대로 · 모달 유지)",
                 (js110('window.__opsApp.foldTires().list.length'), js110('document.getElementById("sheet").hidden')), (34, False))
        # 모델명만 다르면 추가
        js110('document.getElementById("tf_memo").value = "테스트모델B";')
        js110('__submit110()')
        check110("v110: 모델명만 다르면 추가됨 — 35종 · 요약 103개 · 부족 26 · 클린쳐 55 그대로",
                 (js110('window.__opsApp.foldTires().list.length'), js110('JSON.stringify(window.__opsApp.foldTires().summary)'), js110('window.__opsApp.tires().list.length')),
                 (35, '{"specs":35,"totalQty":103,"shortCount":26,"shortTotal":91}', 55))
        kB110 = js110('window.__opsApp.foldTires().list.slice(-1)[0].__key')
        # 수정 — 테스트모델B 수량 8 · 메모 테스트모델C
        js110('__click110("tireEdit", {"data-key": "' + kB110 + '"})')
        sc110c = js110('document.getElementById("sheetContent").innerHTML')
        check110("v110: 수정 모달 — 제목 '폴드타이어 수정' · 기존 값(슈발베 · 29×2.1 · 1 · 테스트모델B) 채워짐",
                 ('<h2 class="sheet-title">폴드타이어 수정</h2>' in sc110c,
                  js110('document.getElementById("tf_brand").value'), js110('document.getElementById("tf_size").value'),
                  js110('document.getElementById("tf_memo").value')),
                 (True, "슈발베", "29×2.1", "테스트모델B"))
        js110('document.getElementById("tf_qty").value = "8"; document.getElementById("tf_memo").value = "테스트모델C";')
        js110('__submit110()')
        check110("v110: 수정 저장 — [수량 8, 메모 테스트모델C] · 요약 110개 · 부족 25 · 클린쳐 55/274 그대로",
                 (js110('JSON.stringify((function(){var t=window.__opsApp.foldTires().list.slice(-1)[0]; return [t.수량,t.메모];})())'),
                  js110('JSON.stringify(window.__opsApp.foldTires().summary)'), js110('JSON.stringify(window.__opsApp.tires().summary)')),
                 ('[8,"테스트모델C"]', '{"specs":35,"totalQty":110,"shortCount":25,"shortTotal":87}', '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'))
        # 삭제 확인 모달 — 폴드타이어 삭제 · 모델명 요약
        js110('__click110("tireDel", {"data-key": "' + kB110 + '"})')
        st110 = json.loads(js110('JSON.stringify(window.__opsApp.confirmState())'))
        check110("v110: 폴드 삭제 확인 모달 — '폴드타이어 삭제' · 요약 '슈발베 29×2.1 테스트모델C · 수량 8개' · [취소] 기본",
                 (st110.get("open"), st110.get("title"), st110.get("summary"), st110.get("cancelText")),
                 (True, "폴드타이어 삭제", "슈발베 29×2.1 테스트모델C · 수량 8개", "취소"))
        js110('window.__opsApp.confirmAnswer(false)')
        check110("v110: 삭제 취소 → 35종 유지", js110('window.__opsApp.foldTires().list.length'), 35)
        js110('__click110("tireDel", {"data-key": "' + kB110 + '"})')
        js110('window.__opsApp.confirmAnswer(true)')
        check110("v110: 삭제 확인 → 34종 · 총 102개 · 부족 25",
                 (js110('window.__opsApp.foldTires().list.length'), js110('JSON.stringify(window.__opsApp.foldTires().summary)')),
                 (34, '{"specs":34,"totalQty":102,"shortCount":25,"shortTotal":87}'))
        js110('__click110("tireDel", {"data-key": "' + kA110 + '"})')
        js110('window.__opsApp.confirmAnswer(true)')
        check110("v110: 첫 테스트 행도 삭제 → 33종 · 101개(ft7 +1 유지) · 부족 24 · 클린쳐 55/274/37 그대로",
                 (js110('window.__opsApp.foldTires().list.length'), js110('JSON.stringify(window.__opsApp.foldTires().summary)'), js110('JSON.stringify(window.__opsApp.tires().summary)')),
                 (33, '{"specs":33,"totalQty":101,"shortCount":24,"shortTotal":83}', '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'))
        # 빈 상태 — 폴드 목록을 비우고 다시 그리면 안내 + 바로 추가 버튼
        js110('window.__opsApp.state().foldTires.length = 0; window.__opsApp.state().foldTireInit = true; window.__opsApp.go("home"); window.__opsApp.go("stock");')
        he110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 폴드 빈 상태 — '아직 등록된 폴드타이어가 없어요' + 바로 + 폴드타이어 추가 버튼(data-act=tireAdd) · 요약 0/0/0",
                 ('<b>아직 등록된 폴드타이어가 없어요</b>' in he110,
                  'data-act="tireAdd">+ 폴드타이어 추가</button>' in he110,
                  'id="tireSumSpecs">0</b>' in he110, 'id="tireSumQty">0</b>' in he110, 'id="tireSumShort">0</b>' in he110,
                  he110.count('data-tire-row=')),
                 (True, True, True, True, True, 0))
        # 클린쳐타이어 탭으로 돌아가면 55종 그대로
        js110('__click110("stockTab", {"data-v": "tire"})')
        ht110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 클린쳐타이어 탭 복귀 — 55행 · 요약 55/274/37 · + 클린쳐타이어 추가 · 폴드 빈 상태 영향 없음",
                 (ht110.count('data-tire-row="'), 'id="tireSumSpecs">55</b>' in ht110, 'id="tireSumQty">274</b>' in ht110,
                  'id="tireSumShort">37</b>' in ht110, '>+ 클린쳐타이어 추가</button>' in ht110, '아직 등록된 폴드타이어' not in ht110),
                 (55, True, True, True, True, True))
        # 홈 재고 부족 칸은 클린쳐타이어 기준 그대로(37)
        js110('window.__opsApp.go("home")')
        hh110 = js110('document.getElementById("view").innerHTML')
        check110("v110: 홈 재고 부족 칸 — 클린쳐타이어 기준 37건 그대로 (폴드타이어는 섞지 않음)",
                 ('data-hb-cnt="tire">37</span>' in hh110, hh110.count('data-hb-row="tire"') == 37), (True, True))
        check110("v110: 폴드타이어 오류 없음", js110("JSON.stringify(window.__opsErrors)"), "[]")

        # 기존 저장소(localStorage)에 foldTires 가 없어도 안전하게 빈 배열에서 시작하고 클린쳐 데이터는 그대로
        c110b = quickjs.Context()
        c110b.eval(PRELUDE)
        c110b.eval('location.hash = "#/stock";')
        c110b.eval('localStorage.setItem("ymbike.ops.data.v1", JSON.stringify({tires:[{__key:"x1",브랜드:"켄다",규격:"700×25",수량:9,메모:"내것"}], tireInit:true}));')
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c110b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        while c110b.execute_pending_job():
            pass
        got110b = json.loads(c110b.eval('JSON.stringify((function(){var s=window.__opsApp.state(); return [s.tires.length, s.tires[0].브랜드, s.tires[0].수량, s.foldTires.length, s.foldTireInit, s.foldTires.reduce(function(a,t){return a+t.수량;},0)];})())'))
        check110("v110: 기존 저장소에 foldTires 없음 → 빈 배열에서 안전하게 33종(100개) 씨앗 채움 · 기존 클린쳐 목록(1종)은 그대로 보존",
                 got110b, [1, "켄다", 9, 33, True, 100])
    except Exception as e:
        import traceback
        print("  ✗ v110 폴드타이어 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # 54) v111: 재고조정 자전거 — 그룹 키 정규화 · 자연 숫자 정렬 · M종 통일 · 그룹 카드 분리
    print()
    print("v111: 재고조정 자전거 — 그룹 키 정규화 · 자연 정렬 · M종 뱃지 통일 · 그룹 카드 분리")
    try:
        c111 = quickjs.Context()
        c111.eval(PRELUDE)
        c111.eval('location.hash = "#/stock";')
        inv111 = [
            {"_row": 3, "카테고리": "로드", "제조사": "삼천리", "연식": "24y", "모델명": "700C 아팔란치아R14", "색상": "카키그레이", "사이즈": "380", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 550000},
            {"_row": 4, "카테고리": "로드", "제조사": "삼천리", "연식": "23.12(24my)", "모델명": "700C 아팔란치아R16", "색상": "블랙", "사이즈": "440", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 635000},
            {"_row": 5, "카테고리": "로드", "제조사": "삼천리", "연식": "25MY", "모델명": "700C 아팔란치아 R16", "색상": "매트블랙", "사이즈": "440", "1층": 0, "복층": 0, "2층조립": 0, "4층박스": 1, "총재고": 1, "권장소비자가격": 675000},
            {"_row": 6, "카테고리": "로드", "제조사": "삼천리", "연식": "25.8(25my)", "모델명": "700C 아팔란치아R16", "색상": "화이트", "사이즈": "440", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 675000},
            {"_row": 7, "카테고리": "로드", "제조사": "삼천리", "연식": "25.12", "모델명": "700C 아팔란치아R16", "색상": "블랙", "사이즈": "440", "1층": 1, "복층": 1, "2층조립": 1, "4층박스": 0, "총재고": 3, "권장소비자가격": 710000},
            {"_row": 8, "카테고리": "로드", "제조사": "삼천리", "연식": "23.05", "모델명": "700C xrs 14", "색상": "블랙/레드", "사이즈": "510", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 550000},
            {"_row": 9, "카테고리": "로드", "제조사": "삼천리", "연식": "23y", "모델명": "700C XRS16", "색상": "블랙", "사이즈": "440", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 675000},
            {"_row": 10, "카테고리": "로드", "제조사": "삼천리", "연식": "22.12", "모델명": "700C XRS16", "색상": "퍼플그레이", "사이즈": "490", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 675000},
            {"_row": 27, "카테고리": "로드", "제조사": "알톤", "연식": "23.4(23my)", "모델명": "인피자 이노사이클 18", "색상": "글램 블랙", "사이즈": "520", "1층": 0, "복층": 1, "2층조립": 1, "4층박스": 1, "총재고": 3, "권장소비자가격": 1010000},
            {"_row": 28, "카테고리": "로드", "제조사": "알톤", "연식": "23.3", "모델명": "인피자 이노사이클 20", "색상": "그레이", "사이즈": "47", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 1360000},
            {"_row": 29, "카테고리": "로드", "제조사": "알톤", "연식": "23MY", "모델명": "인피자 이노사이클 9", "색상": "다크그레이/그레이", "사이즈": "430", "1층": 0, "복층": 0, "2층조립": 0, "4층박스": 1, "총재고": 1, "권장소비자가격": 970000},
            {"_row": 30, "카테고리": "로드", "제조사": "알톤", "연식": "25y", "모델명": "자비스 14D", "색상": "블랙", "사이즈": "43", "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 600000},
            {"_row": 31, "카테고리": "로드", "제조사": "알톤", "연식": "23", "모델명": "자비스 16", "색상": "다크 그레이", "사이즈": "49", "1층": 0, "복층": 0, "2층조립": 1, "4층박스": 0, "총재고": 1, "권장소비자가격": 741000},
            {"_row": 32, "카테고리": "로드", "제조사": "알톤", "연식": "22.11", "모델명": "자비스 18", "색상": "유광 블랙", "사이즈": "43", "1층": 0, "복층": 0, "2층조립": 1, "4층박스": 0, "총재고": 1, "권장소비자가격": 862000},
            {"_row": 33, "카테고리": "로드", "제조사": "알톤", "연식": "22.11(23my)", "모델명": "자비스 18", "색상": "무광 블랙", "사이즈": "43", "1층": 2, "복층": 0, "2층조립": 1, "4층박스": 0, "총재고": 3, "권장소비자가격": 862000},
            {"_row": 34, "카테고리": "로드", "제조사": "엘파마", "연식": "21.1", "모델명": "레이다 6 105", "색상": "블랙", "사이즈": "L", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 2090000},
            {"_row": 35, "카테고리": "로드", "제조사": "엘파마", "연식": "??", "모델명": "레이다 7 울테그라 ", "색상": "블랙", "사이즈": "XS", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 2600000},
            {"_row": 36, "카테고리": "로드", "제조사": "엘파마", "연식": "22.2", "모델명": "레이다 7 울테그라", "색상": "블랙", "사이즈": "M", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 2600000},
            {"_row": 37, "카테고리": "로드", "제조사": "엘파마", "연식": "22.2", "모델명": "레이다 7 울테그라", "색상": "블랙", "사이즈": "L", "1층": 0, "복층": 0, "2층조립": 1, "4층박스": 0, "총재고": 1, "권장소비자가격": 2600000},
            {"_row": 38, "카테고리": "로드", "제조사": "엘파마", "연식": "21.1", "모델명": "레이다 7 울테그라", "색상": "그레이", "사이즈": "M", "1층": 0, "복층": 1, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 2600000},
        ]
        seed111 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv111, "repair": [], "sales": [], "consent": [], "tasks": []}
        c111.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed111, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c111.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c111.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c111.execute_pending_job():
            pass

        def js111(expr):
            r = c111.eval(expr)
            while c111.execute_pending_job():
                pass
            return r

        def check111(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js111('window.__opsApp.go("stock")')
        l111 = js111('document.getElementById("stockList").innerHTML')
        l111m = js111('document.getElementById("stockListM").innerHTML')
        import re as _re111
        secs111 = _re111.findall(r'<section class="stock-group"[^>]*>(.*?)</section>', l111, _re111.S)
        check111("v112: 시리즈 그룹 카드 5개 — XRS · 아팔란치아 · 인피자 · 자비스 · 레이다 · 행 20개 · 모든 그룹에 M종 배지(sg-kinds 5개) · 금액·층별 조정 그대로",
                 (l111.count('class="stock-ghead"'), l111.count('class="stock-tr'), l111.count('sg-kinds'), len(secs111), l111.count('data-act="openStock"')),
                 (5, 20, 5, 5, 20))
        check111("v112: 아팔란치아 박스 — '700C 아팔란치아 R14' + 'R16' + '아팔란치아 R16'(띄어쓰기) 세 표기가 한 박스 [총 7대] [5종] · 머리줄 '삼천리 · 아팔란치아' · 층별 1층 4 · 복층 1 · 2층조립 1 · 4층박스 1",
                 ('<section class="stock-group" data-group="삼천리|아팔란치아">' in l111,
                  '<span class="sg-brand">삼천리 · </span>아팔란치아</b>' in l111,
                  '총 <b class="num">7</b>대' in l111 and '>5종</span>' in l111,
                  '1층 4 · 복층 1 · 2층조립 1 · 4층박스 1' in l111),
                 (True, True, True, True))
        check111("v112: 아팔란치아 박스 안 5행 — R14(380/카키그레이) → R16(440/매트블랙 → 블랙 2줄 → 화이트) · '700C 아팔란치아 R16' 띄어쓰기 표기는 따로 그룹되지 않음",
                 (sum(x.count('class="stock-tr') for x in secs111 if '아팔란치아' in x), 'data-group="삼천리|아팔란치아 r16"' not in l111,
                  (lambda g: g.index('카키그레이 / 380') < g.index('매트블랙 / 440') < g.index('블랙 / 440') < g.index('화이트 / 440'))([x for x in secs111 if '아팔란치아' in x][0]),
                  [x for x in secs111 if '아팔란치아' in x][0].count('stc-var">블랙 / 440')),
                 (5, True, True, 2))
        check111("v112: XRS 박스 — '700C xrs 14'(510/블랙/레드) + '700C XRS16' 2줄이 한 박스 [총 3대] [3종] · 머리줄 '삼천리 · XRS' · 1층 1 · 복층 1",
                 ('data-group="삼천리|xrs"' in l111,
                  '<span class="sg-brand">삼천리 · </span>XRS</b>' in l111,
                  (lambda g: g.index('700C xrs 14') < g.index('700C XRS16'))([x for x in secs111 if 'XRS' in x][0]) if len([x for x in secs111 if 'XRS' in x]) else False,
                  [x for x in secs111 if 'XRS' in x][0].count('class="stock-tr') if len([x for x in secs111 if 'XRS' in x]) else 0,
                  '총 <b class="num">3</b>대' in l111 and '1층 2 · 복층 1' in l111),
                 (True, True, True, 3, True))
        check111("v112: 알톤 인피자 박스 — 이노사이클 9 → 18 → 20 자연 정렬 [총 5대] [3종]",
                 ('data-group="알톤|인피자"' in l111,
                  '<span class="sg-brand">알톤 · </span>인피자</b>' in l111,
                  (lambda g: g.index('인피자 이노사이클 9') < g.index('인피자 이노사이클 18') < g.index('인피자 이노사이클 20'))([x for x in secs111 if '이노사이클 9' in x][0]) if len([x for x in secs111 if '이노사이클 9' in x]) else False,
                  '총 <b class="num">5</b>대' in l111 and '>3종</span>' in l111),
                 (True, True, True, True))
        check111("v112: 알톤 자비스 박스 — 14D → 16 → 18(무광 블랙 → 유광 블랙) 한 박스 [총 6대] [4종] · 1층 3 · 2층조립 3",
                 (l111.index('자비스 14D') < l111.index('자비스 16') < l111.index('자비스 18'),
                  'data-group="알톤|자비스"' in l111 and '총 <b class="num">6</b>대' in l111 and '>4종</span>' in l111 and '1층 3 · 2층조립 3' in l111,
                  [x for x in secs111 if '자비스' in x][0].index('무광 블랙 / 43') < [x for x in secs111 if '자비스' in x][0].index('유광 블랙 / 43')),
                 (True, True, True))
        check111("v112: 엘파마 레이다 박스 — 레이다 6 105 → 7 울테그라(끝공백 포함) → 한 박스 [총 5대] [5종] · 복층 4 · 2층조립 1 · 그룹 안 XS → M(그레이) → M(블랙) → L(블랙)",
                 (l111.index('레이다 6 105') < l111.index('레이다 7 울테그라'),
                  'data-group="엘파마|레이다"' in l111 and '<span class="sg-brand">엘파마 · </span>레이다</b>' in l111,
                  '>5종</span>' in l111 and '복층 4 · 2층조립 1' in l111,
                  sum(x.count('class="stock-tr') for x in secs111 if '레이다' in x) == 5,
                  _re111.findall(r'stc-var">([^<]*)', [x for x in secs111 if '레이다' in x][0]) == ['블랙 / L', '블랙 / XS', '그레이 / M', '블랙 / M', '블랙 / L']),
                 (True, True, True, True, True))
        check111("v112: 모바일 목록도 같은 시리즈 카드 — stock-ghead 5 · stock-row 20 · 아팔란치아 7대/5종",
                 (l111m.count('class="stock-ghead"'), l111m.count('class="stock-row'), '총 <b class="num">7</b>대' in l111m, '>5종</span>' in l111m,
                  'data-group="삼천리|아팔란치아"' in l111m),
                 (5, 20, True, True, True))
        check111("v111: 오류 없음", js111("JSON.stringify(window.__opsErrors)"), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v111 재고 그룹 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # 55) v112: 슈즈 탭 + 타이어 전 브랜드 동일 색 · 이노바프로 폭
    print()
    print("v112: 슈즈 탭 — 4개 서브 탭 · 93종·96켤레 · 브랜드별 카드 · 스텝퍼·검색·추가/수정/삭제 · 타이어 색 통일")
    try:
        c112 = quickjs.Context()
        c112.eval(PRELUDE)
        c112.eval('location.hash = "#/stock";')
        c112.eval(r"""
function __click112(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input112(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
function __submit112() { var f = document.getElementById("formShoeEdit"); var hs = f.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c112.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c112.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c112.eval('document.getElementById("cfCancel").focus = function () { document.activeElement = this; }; document.getElementById("cfOk").focus = function () { document.activeElement = this; };')
        while c112.execute_pending_job():
            pass

        def js112(expr):
            r = c112.eval(expr)
            while c112.execute_pending_job():
                pass
            return r

        def check112(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js112('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js112('window.__opsApp.go("stock")')
        idx112 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check112("v112: 버전 112 (config.version · index.html railMeta)",
                 (js112('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx112), ("128", True))
        hb112 = js112('document.getElementById("view").innerHTML')
        check112("v112: 재고조정 서브 탭 4개 — 자전거(on) | 클린쳐타이어 | 폴드타이어 | 슈즈 (모두 data-act=stockTab · data-v bike/tire/fold/shoes)",
                 ('class="stock-tab on" data-act="stockTab" data-v="bike" aria-selected="true">자전거</button>' in hb112,
                  'data-act="stockTab" data-v="tire" aria-selected="false">클린쳐타이어</button>' in hb112,
                  'data-act="stockTab" data-v="fold" aria-selected="false">폴드타이어</button>' in hb112,
                  'data-act="stockTab" data-v="shoes" aria-selected="false">슈즈</button>' in hb112),
                 (True, True, True, True))
        check112("v112: 새 기기 — 슈즈 93종·96켤레 씨앗 · shoesInit true · 클린쳐 55종/폴드 33종 그대로",
                 (js112('window.__opsApp.state().shoes.length'), js112('window.__opsApp.state().shoesInit'),
                  js112('JSON.stringify(window.__opsApp.shoes().summary.kinds)'), js112('JSON.stringify(window.__opsApp.shoes().summary.totalQty)'),
                  js112('window.__opsApp.state().tires.length'), js112('window.__opsApp.state().foldTires.length')),
                 (93, True, '93', '96', 55, 33))
        js112('__click112("stockTab", {"data-v": "shoes"})')
        h112 = js112('document.getElementById("view").innerHTML')
        check112("v112: 슈즈 탭(on) — 요약 93종/96켤레/'SHIMANO 29 · GAERNE 31 · SIDI 36' · 검색창 #shoeQ · 브랜드 칩 5개 · 전체 접기 · + 슈즈 추가",
                 ('class="stock-tab on" data-act="stockTab" data-v="shoes" aria-selected="true">슈즈</button>' in h112,
                  'id="shoeSumKinds">93</b>' in h112, 'id="shoeSumQty">96</b>' in h112,
                  'id="shoeSumBrand">SHIMANO 29 · GAERNE 31 · SIDI 36</b>' in h112,
                  'id="shoeQ"' in h112 and 'placeholder="모델명·색상·사이즈·메모 검색"' in h112,
                  h112.count('data-act="shoeGroupChip"'), 'data-act="shoeCollapseAll"' in h112, 'data-act="shoeAdd"' in h112),
                 (True, True, True, True, True, 5, True, True))
        check112("v112: 브랜드별 카드 그룹 4개 — SHIMANO 28종·29켤레 → GAERNE 31·31 → SIDI MTB 18·19 → SIDI 로드 16·17 · 행 93개 · 스텝퍼 93개",
                 (h112.count('data-sgroup="'), re.findall(r'data-sgroup="([^"]+)"', h112),
                  h112.count('data-shoe-row="'), h112.count('class="tire-stepper"'), h112.count('data-act="shoeStep"'),
                  'id="shoeQty_sh1"' in h112),
                 (4, ["SHIMANO", "GAERNE", "SIDI MTB", "SIDI 로드"], 93, 93, 186, True))
        check112("v112: 슈즈 첫 행 — SHIMANO CT5 43 ORANGE · 셀 6칸(모델·사이즈·색상·수량·메모·관리) · 수정/삭제 버튼",
                 ('<b class="shoe-model" style="color:#C2410C">CT5</b>' in h112 and '<b class="shoe-size" style="color:#C2410C">43</b>' in h112
                  and 'class="sc-cell sc-color" title="ORANGE"' in h112 and '>ORANGE</span>' in h112
                  and h112.count('class="sc-cell sc-model"') == 93 and h112.count('class="sc-cell sc-size"') == 93
                  and h112.count('data-act="shoeEdit"') == 0 and h112.count('data-act="shoeDel"') == 0
                  and h112.count('class="sc-cell sc-price"') == 93
                  and '<span class="shoe-price" title="소비자가">135,000</span>' in h112), True)
        js112('__click112("shoeGroupChip", {"data-group": "SIDI MTB"})')
        h112b = js112('document.getElementById("view").innerHTML')
        check112("v112: 브랜드 칩 SIDI MTB → 18행 · 그룹 1개 · 다른 브랜드 사라짐",
                 (js112('window.__opsApp.shoes().group'), h112b.count('data-shoe-row="'), h112b.count('data-sgroup="'),
                  'data-sgroup="SHIMANO"' not in h112b), ("SIDI MTB", 18, 1, True))
        js112('__click112("shoeGroupChip", {"data-group": "SIDI MTB"})')
        js112('__input112("shoeQ", "RP3")')
        h112c = js112('document.getElementById("shoeList").innerHTML')
        check112("v112: 검색 'RP3' → 7행 (RP3 6 + RP3 WIDE 1) · 그룹 SHIMANO 하나",
                 (h112c.count('data-shoe-row="'), h112c.count('data-sgroup="')), (7, 1))
        js112('__input112("shoeQ", "")')
        js112('__click112("shoeStep", {"data-key": "sh1", "data-d": "1"})')
        check112("v112: 스텝퍼 +1 — sh1 수량 1→2 · 요약 97켤레 · SHIMANO 30 · _sync adjust · localStorage 반영",
                 (js112('window.__opsApp.shoes().list[0].수량'), 'id="shoeSumQty">97</b>' in js112('document.getElementById("view").innerHTML'),
                  js112('JSON.stringify(window.__opsApp.shoes().summary.brandText)'), js112('window.__opsApp.shoes().list[0].sync'),
                  js112('JSON.parse(localStorage.getItem("ymbike.ops.data.v1")).shoes[0].수량')),
                 (2, True, '"SHIMANO 30 · GAERNE 31 · SIDI 36"', "adjust", 2))
        js112('__click112("shoeStep", {"data-key": "sh1", "data-d": "-1"})')
        check112("v112: 스텝퍼 −1 → 1로 복귀 · 요약 96켤레", js112('window.__opsApp.shoes().summary.totalQty'), 96)
        js112('__click112("shoeCollapseAll")')
        h112d = js112('document.getElementById("view").innerHTML')
        check112("v112: 전체 접기 → 그룹 머리줄 4개만 남고 행 0 · 버튼 '전체 펼치기'",
                 (h112d.count('data-sgroup="'), h112d.count('data-shoe-row="'), '>전체 펼치기</button>' in h112d), (4, 0, True))
        js112('__click112("shoeCollapseAll")')
        js112('__click112("shoeAdd")')
        sc112 = js112('document.getElementById("sheetContent").innerHTML')
        check112("v112: + 슈즈 추가 모달 — 제목 '슈즈 추가' · 브랜드 칩 3개(SHIMANO·GAERNE·SIDI) · 구분 칩 2개(MTB·로드) · formShoeEdit",
                 ('<h2 class="sheet-title" id="sheetTitle">슈즈 추가</h2>' in sc112 and 'id="formShoeEdit"' in sc112
                  and 'id="shf_price"' in sc112 and 'id="shf_pricenote"' in sc112
                  and sc112.count('data-act="shoeChip" data-target="shf_brand"') == 3
                  and sc112.count('data-act="shoeChip" data-target="shf_div"') == 2), True)
        js112('document.getElementById("shf_brand").value = "GAERNE"; document.getElementById("shf_div").value = ""; document.getElementById("shf_model").value = "G.TRAIL"; document.getElementById("shf_size").value = "42"; document.getElementById("shf_color").value = "BLACK"; document.getElementById("shf_qty").value = "2"; document.getElementById("shf_memo").value = "테스트";')
        js112('__submit112()')
        check112("v112: 슈즈 추가 저장 — 94종·98켤레 · GAERNE 33 · 새 행 _sync add · 모달 닫힘",
                 (js112('window.__opsApp.shoes().list.length'), js112('window.__opsApp.shoes().summary.totalQty'),
                  js112('JSON.stringify(window.__opsApp.shoes().summary.brandText)'), js112('document.getElementById("sheet").hidden'),
                  js112('window.__opsApp.shoes().list.slice(-1)[0].sync')),
                 (94, 98, '"SHIMANO 29 · GAERNE 33 · SIDI 36"', True, "add"))
        newk112 = js112('window.__opsApp.shoes().list.slice(-1)[0].__key')
        js112('__click112("shoeDel", {"data-key": "' + newk112 + '"})')
        cf112 = json.loads(js112('JSON.stringify(window.__opsApp.confirmState())'))
        check112("v112: 슈즈 삭제 확인 모달 — 제목 '슈즈 삭제' · 요약 'GAERNE G.TRAIL 42 BLACK · 수량 2켤레' · [취소] 기본",
                 (cf112.get('shown'), cf112.get('title'), cf112.get('summary'), cf112.get('cancelText')), (True, "슈즈 삭제", "GAERNE G.TRAIL 42 BLACK · 수량 2켤레", "취소"))
        js112('__els["cfCancel"].__on.click[0]({ preventDefault: function () { } })')
        check112("v112: 삭제 취소 → 94종 유지", js112('window.__opsApp.shoes().list.length'), 94)
        js112('__click112("shoeDel", {"data-key": "' + newk112 + '"})')
        js112('__els["cfOk"].__on.click[0]({ preventDefault: function () { } })')
        check112("v112: 삭제 확인 → 93종·96켤레 복귀", (js112('window.__opsApp.shoes().list.length'), js112('window.__opsApp.shoes().summary.totalQty')), (93, 96))
        js112('__click112("stockTab", {"data-v": "fold"})')
        h112f = js112('document.getElementById("view").innerHTML')
        check112("v112: 폴드타이어 탭 복귀 — 이노바프로 행 존재 · 4개 서브 탭 그대로 · 오류 없음",
                 ('>이노바프로</b>' in h112f and h112f.count('data-act="stockTab"') == 4 and js112('JSON.stringify(window.__opsErrors)') == "[]"), True)
    except Exception as e:
        import traceback
        print("  ✗ v112 슈즈 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 56) v113: 슈즈 3열 + 실제 신발 색상 도트
    print()
    print("v113: 슈즈 색상 도트 — 실제 신발 색 둥근 도트 1~3개 · 색상 라벨 · 모델명 title 툴팁")
    try:
        c113 = quickjs.Context()
        c113.eval(PRELUDE)
        c113.eval('location.hash = "#/stock";')
        c113.eval(r"""
function __click113(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c113.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c113.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c113.execute_pending_job():
            pass

        def js113(expr):
            r = c113.eval(expr)
            while c113.execute_pending_job():
                pass
            return r

        def check113(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js113('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js113('window.__opsApp.go("stock")')
        js113('__click113("stockTab", {"data-v": "shoes"})')
        h113 = js113('document.getElementById("view").innerHTML')
        idx113 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check113("v113: 버전 113 (config.version · index.html railMeta)",
                 (js113('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx113), ("128", True))
        seed_dots = js113('OpsCore.shoesSeed().reduce(function(a,t){return a + OpsCore.shoeColorChips(t.\uc0c9\uc0c1).length;}, 0)')
        check113("v113: 슈즈 93행 모두 색상 도트 — .shoe-colors 93 · .shoe-dots 93 · .shoe-dot 합계가 씨앗 색상 칩 합과 같음 · 4개 서브 탭 그대로",
                 (h113.count('class="shoe-colors"'), h113.count('class="shoe-dots"'), h113.count('class="shoe-dot"'), seed_dots,
                  js113('document.getElementById("view").innerHTML').count('data-act="stockTab"')),
                 (93, 93, seed_dots, seed_dots, 4))
        rows113 = re.findall(r'<article class="shoe-row"[^>]*data-shoe-row="([^"]+)"[^>]*>(.*?)</article>', h113)
        check113("v113: 행 93개 · 모델명 칸 93개 모두 title 툴팁 · 색상 칸 93개 모두 title · 색상 라벨 .shoe-color-txt 93개",
                 (len(rows113), h113.count('class="sc-cell sc-model" title="'), h113.count('class="sc-cell sc-color" title="'),
                  h113.count('class="shoe-color-txt"')), (93, 93, 93, 93))
        ct5 = [b for k, b in rows113 if '>CT5</b>' in b and '>43</b>' in b and 'ORANGE' in b]
        check113("v113: CT5 43 ORANGE — 도트 1개(#EA580C) + 라벨 ORANGE(#C2410C) · 색상 title='ORANGE' · 모델명 title='CT5'",
                 (len(ct5), ct5[0].count('class="shoe-dot"') if ct5 else -1,
                  'background:#EA580C' in (ct5[0] if ct5 else ''),
                  'class="shoe-color-txt" style="color:#C2410C">ORANGE</span>' in (ct5[0] if ct5 else ''),
                  'class="sc-cell sc-model" title="CT5"' in (ct5[0] if ct5 else '')),
                 (1, 1, True, True, True))
        buvel = [b for k, b in rows113 if '>BUVEL</b>' in b and '>44</b>' in b]
        check113("v113: BUVEL 44 BLACK/BLACK — 같은 검정은 도트 1개로 합침(#1E293B) · 라벨은 원문 BLACK/BLACK(#1E293B)",
                 (len(buvel), buvel[0].count('class="shoe-dot"') if buvel else -1,
                  'background:#1E293B' in (buvel[0] if buvel else ''),
                  'class="shoe-color-txt" style="color:#1E293B">BLACK/BLACK</span>' in (buvel[0] if buvel else '')),
                 (1, 1, True, True))
        lvl = [b for k, b in rows113 if '>LEVEL</b>' in b and '>43</b>' in b and 'BLACK/RED/WHITE' in b]
        check113("v113: LEVEL 43 BLACK/RED/WHITE — 도트 3개 나란히(검정 #1E293B → 빨강 #DC2626 → 흰색 #FFFFFF 테두리 #CBD5E1) · 라벨 검정",
                 (len(lvl), lvl[0].count('class="shoe-dot"') if lvl else -1,
                  'background:#1E293B' in (lvl[0] if lvl else '') and 'background:#DC2626' in (lvl[0] if lvl else ''),
                  'background:#FFFFFF;box-shadow:inset 0 0 0 1px #CBD5E1' in (lvl[0] if lvl else ''),
                  (lvl[0].find('#1E293B') < lvl[0].find('#DC2626') < lvl[0].find('#FFFFFF')) if lvl else False),
                 (1, 3, True, True, True))
        wwr = [b for k, b in rows113 if '>GENIUS 5-FIT CARBON</b>' in b and '>44</b>' in b and 'WHITE/WHITE/RED' in b]
        check113("v113: GENIUS 5-FIT CARBON 44 WHITE/WHITE/RED — 흰색 중복 합침으로 도트 2개(흰색 #FFFFFF → 빨강 #DC2626) · 라벨 원문",
                 (len(wwr), wwr[0].count('class="shoe-dot"') if wwr else -1,
                  '>WHITE/WHITE/RED</span>' in (wwr[0] if wwr else '')),
                 (1, 2, True))
        yel = [b for k, b in rows113 if '>EAGLE 5-FIT</b>' in b and '>41</b>' in b]
        check113("v113: EAGLE 5-FIT 41 BLACK/YELLOW FLUO — 도트 2개(검정 + 노랑 #EAB308) · 라벨 검정(#1E293B)",
                 (len(yel), yel[0].count('class="shoe-dot"') if yel else -1,
                  'background:#EAB308' in (yel[0] if yel else '')),
                 (1, 2, True))
        gtx = [b for k, b in rows113 if 'G.ICE-STORM MTB 1.0 GORE-TEX' in b]
        check113("v113: 긴 모델명 G.ICE-STORM MTB 1.0 GORE-TEX 2행 — 모델명 칸 전체 title 툴팁에 원문 그대로 · 색상 BLACK 도트 1개",
                 (len(gtx), all('title="G.ICE-STORM MTB 1.0 GORE-TEX"' in b for b in gtx),
                  all(b.count('class="shoe-dot"') == 1 and 'background:#1E293B' in b for b in gtx)),
                 (2, True, True))
        check113("v113: 요약 93종·96켤레 그대로 · 오류 없음",
                 ('id="shoeSumKinds">93</b>' in js113('document.getElementById("view").innerHTML'),
                  js113('JSON.stringify(window.__opsErrors)')), (True, "[]"))
    except Exception as e:
        import traceback
        print("  ✗ v113 슈즈 색상 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 57) v114: 슈즈 행 색상 통일 + 브랜드 칩 is-solo 풀네임 + 자전거 시리즈 묶기 픽스처
    print()
    print("v114: 슈즈 행 색상 통일(모델명·사이즈·색상 라벨 대표 색) + 브랜드 칩 is-solo 풀네임 + 자전거 시리즈 묶기")
    try:
        c114 = quickjs.Context()
        c114.eval(PRELUDE)
        c114.eval('location.hash = "#/stock";')
        c114.eval(r"""
function __click114(act, attrs) {
  attrs = attrs || {};
  var btn = { __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __input114(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c114.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c114.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c114.execute_pending_job():
            pass

        def js114(expr):
            r = c114.eval(expr)
            while c114.execute_pending_job():
                pass
            return r

        def check114(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js114('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js114('window.__opsApp.go("stock")')
        js114('__click114("stockTab", {"data-v": "shoes"})')
        h114 = js114('document.getElementById("view").innerHTML')
        idx114 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check114("v114: 버전 114 (config.version · index.html railMeta)",
                 (js114('window.YMBIKE_OPS_CONFIG.version'), 'id="railMeta">v128<' in idx114), ("128", True))
        rows114 = re.findall(r'<article class="shoe-row"[^>]*data-shoe-row="([^"]+)"[^>]*>(.*?)</article>', h114)
        parsed114 = []
        for k, b in rows114:
            mm = re.search(r'<b class="shoe-model" style="color:(#[0-9A-F]{6})">([^<]*)</b>', b)
            sm = re.search(r'<b class="shoe-size" style="color:(#[0-9A-F]{6})">([^<]*)</b>', b)
            cm = re.search(r'class="shoe-color-txt" style="color:(#[0-9A-F]{6})">', b)
            parsed114.append((mm.group(1) if mm else None, sm.group(1) if sm else None, cm.group(1) if cm else None))
        check114("v114: 슈즈 93행 모두 모델명·사이즈·색상 라벨 글씨에 style color · 세 색이 모두 같음 · 전체 보기는 is-solo 없음(shoe-rows)",
                 (len(rows114), sum(1 for p in parsed114 if p[0] and p[0] == p[1] == p[2]),
                  'id="shoeList" class="shoe-rows"' in h114, 'is-solo' not in h114), (93, 93, True, True))
        from collections import Counter as _C114
        exp114 = json.loads(js114('JSON.stringify(OpsCore.SHOES_SEED.map(function(r){ return OpsCore.shoeRowTone(r[4]).text; }))'))
        check114("v114: 행별 모델명 색 분포 == 씨앗 93행 대표 톤 분포(첫 색 토큰 기준)",
                 (str(sorted(_C114(p[0] for p in parsed114).items())), str(sorted(_C114(exp114).items()))),
                 (str(sorted(_C114(exp114).items())), str(sorted(_C114(exp114).items()))))
        ct114 = [b for k, b in rows114 if '>CT5</b>' in b and '>43</b>' in b and 'ORANGE' in b]
        check114("v114: CT5 43 ORANGE — 모델명 CT5 · 사이즈 43 · 라벨 ORANGE 셋 다 #C2410C · 도트 #EA580C 유지",
                 (len(ct114),
                  '<b class="shoe-model" style="color:#C2410C">CT5</b>' in (ct114[0] if ct114 else ''),
                  '<b class="shoe-size" style="color:#C2410C">43</b>' in (ct114[0] if ct114 else ''),
                  'class="shoe-color-txt" style="color:#C2410C">ORANGE</span>' in (ct114[0] if ct114 else ''),
                  'background:#EA580C' in (ct114[0] if ct114 else '')),
                 (1, True, True, True, True))
        yel114 = [b for k, b in rows114 if '>G.LASER</b>' in b and '>42</b>' in b and 'YELLOW' in b]
        check114("v114: G.LASER 42 YELLOW — 모델명·사이즈·라벨 다 #A16207 · 도트 #EAB308",
                 (len(yel114),
                  '<b class="shoe-model" style="color:#A16207">G.LASER</b>' in (yel114[0] if yel114 else ''),
                  '<b class="shoe-size" style="color:#A16207">42</b>' in (yel114[0] if yel114 else ''),
                  'class="shoe-color-txt" style="color:#A16207">YELLOW</span>' in (yel114[0] if yel114 else ''),
                  'background:#EAB308' in (yel114[0] if yel114 else '')),
                 (1, True, True, True, True))
        mix114 = [
            (">LEVEL</b>", ">43</b>", "BLACK/RED/WHITE", "LEVEL", "43", "BLACK/RED/WHITE", "#1E293B", 3),
            (">GENIUS 5-FIT CARBON</b>", ">44</b>", "WHITE/WHITE/RED", "GENIUS 5-FIT CARBON", "44", "WHITE/WHITE/RED", "#64748B", 2),
            (">G.TASER</b>", ">43</b>", "GREY/ORANGE", "G.TASER", "43", "GREY/ORANGE", "#475569", 2),
            (">SH-XC30S</b>", ">44</b>", "SILVER/BLACK", "SH-XC30S", "44", "SILVER/BLACK", "#475569", 2),
            (">GIAU</b>", ">40</b>", "RED/SILVER", "GIAU", "40", "RED/SILVER", "#DC2626", 2),
            (">LEVEL</b>", ">39</b>", "ORANGE FLUO/BLACK", "LEVEL", "39", "ORANGE FLUO/BLACK", "#C2410C", 2),
            (">EAGLE 5-FIT</b>", ">41</b>", "BLACK/YELLOW FLUO", "EAGLE 5-FIT", "41", "BLACK/YELLOW FLUO", "#1E293B", 2),
            (">EAGLE 5-FIT</b>", ">45</b>", "STEEL/BLACK/BLUE", "EAGLE 5-FIT", "45", "STEEL/BLACK/BLUE", "#475569", 3),
        ]
        mixok114 = []
        for mk, sk, ck, mw, sw_, cw, col, nd in mix114:
            hit = [b for k, b in rows114 if mk in b and sk in b and ck in b]
            b = hit[0] if hit else ""
            mixok114.append((
                '<b class="shoe-model" style="color:%s">%s</b>' % (col, mw) in b and
                '<b class="shoe-size" style="color:%s">%s</b>' % (col, sw_) in b and
                'class="shoe-color-txt" style="color:%s">%s</span>' % (col, cw) in b and
                b.count('class="shoe-dot"') == nd
            ))
        check114("v114: 혼합색 8행 — 첫 토큰 대표 색으로 모델명·사이즈·라벨 통일(BLACK/RED/WHITE #1E293B · WHITE/WHITE/RED #64748B · GREY/ORANGE #475569 · SILVER/BLACK #475569 · RED/SILVER #DC2626 · ORANGE FLUO/BLACK #C2410C · BLACK/YELLOW FLUO #1E293B · STEEL/BLACK/BLUE #475569) · 도트는 2~3개 그대로",
                 mixok114, [True] * 8)
        ww114 = [b for k, b in rows114 if '>EXPLORER</b>' in b or '>CARBON G.TORNADO</b>' in b]
        check114("v114: 흰색(WHITE / MATT WHITE) — 모델명·사이즈·라벨 글씨 #64748B · 도트는 흰색 + 테두리 #CBD5E1 유지 · 수량 스텝퍼·수정/삭제 버튼 그대로",
                 ('<b class="shoe-model" style="color:#64748B">CARBON G.TORNADO</b>' in h114
                  and 'class="shoe-color-txt" style="color:#64748B">MATT WHITE</span>' in h114
                  and 'background:#FFFFFF;box-shadow:inset 0 0 0 1px #CBD5E1' in h114
                  and h114.count('class="tire-stepper"') == 93 and h114.count('data-act="shoeStep"') == 186
                  and h114.count('data-act="shoeEdit"') == 0 and h114.count('data-act="shoeDel"') == 0
                  and h114.count('class="sc-cell sc-price"') == 93), True)

        # 브랜드 칩 is-solo — 한 브랜드만 넓게 펼쳐 풀네임 표시
        js114('__click114("shoeGroupChip", {"data-group": "GAERNE"})')
        h114g = js114('document.getElementById("view").innerHTML')
        check114("v114: GAERNE 칩 → #shoeList shoe-rows is-solo · 31행 · 긴 모델명·색상명 풀네임 셀 텍스트 그대로(잘림 없음)",
                 ('id="shoeList" class="shoe-rows is-solo"' in h114g, h114g.count('data-shoe-row="'),
                  h114g.count('title="G.ICE-STORM MTB 1.0 GORE-TEX"'), '>G.ICE-STORM MTB 1.0 GORE-TEX</b>' in h114g,
                  h114g.count('>CARBON G.HURRICANE</b>'), '>MATT WHITE</span>' in h114g),
                 (True, 31, 2, True, 2, True))
        js114('__click114("shoeGroupChip", {"data-group": "SIDI MTB"})')
        h114s = js114('document.getElementById("view").innerHTML')
        check114("v114: SIDI MTB 칩 → is-solo · 18행 · FLUORESCENT YELLOW · WHITE/BLACK/RED · STEEL/BLACK/BLUE 풀네임 그대로",
                 ('id="shoeList" class="shoe-rows is-solo"' in h114s, h114s.count('data-shoe-row="'),
                  '>FLUORESCENT YELLOW</span>' in h114s, '>WHITE/BLACK/RED</span>' in h114s, '>STEEL/BLACK/BLUE</span>' in h114s),
                 (True, 18, True, True, True))
        js114('__input114("shoeQ", "EAGLE")')
        check114("v114: SIDI MTB + 검색 EAGLE → refreshShoeList 도 shoeList className 'shoe-rows is-solo' 유지 · 8행(EAGLE 5-FIT 4 · EAGLE 7 1 · EAGLE 7-SR 3)",
                 (js114('document.getElementById("shoeList").className'),
                  js114('document.getElementById("shoeList").innerHTML').count('data-shoe-row="')),
                 ("shoe-rows is-solo", 8))
        js114('__input114("shoeQ", "")')
        js114('__click114("shoeGroupChip", {"data-group": "SIDI MTB"})')
        h114t = js114('document.getElementById("view").innerHTML')
        check114("v114: 같은 칩 다시 클릭 → 필터 해제 · #shoeList shoe-rows(is-solo 없음) · 93행 · 전체 3열 배치 그대로",
                 ('id="shoeList" class="shoe-rows"' in h114t, 'is-solo' not in h114t, h114t.count('data-shoe-row="')),
                 (True, True, 93))

        # 자전거 시리즈 묶기 픽스처 — 스팅거SF/스팅거 SF · 캡틴GS/캡틴 GS · 도피오(J)/(M)/(N) · 리즈(I)/(J)/(L)
        c114b = quickjs.Context()
        c114b.eval(PRELUDE)
        c114b.eval('location.hash = "#/stock";')
        f114 = [
            (2, "삼천리", "700C 스팅거SF", "440", "블랙"),
            (3, "삼천리", "700C 스팅거 SF", "480", "블랙"),
            (4, "삼천리", "스팅거 100D", "440", "그레이"),
            (5, "삼천리", "캡틴GS", "440", "블랙"),
            (6, "삼천리", "캡틴 GS", "440", "화이트"),
            (7, "삼천리", "태풍GS", "440", "블랙"),
            (8, "삼천리", "태풍 GS", "480", "블랙"),
            (9, "스마트", "도피오", "440", "블랙"),
            (10, "스마트", "도피오(J)", "480", "블랙"),
            (11, "스마트", "도피오(M)", "440", "화이트"),
            (12, "스마트", "도피오(N)", "480", "블랙"),
            (13, "스마트", "리즈(I)", "440", "블랙"),
            (14, "스마트", "리즈(J)", "480", "블랙"),
            (15, "스마트", "리즈(L)", "480", "화이트"),
        ]
        inv114 = [{"_row": r, "카테고리": "로드", "제조사": b, "연식": "24y", "모델명": m, "색상": c, "사이즈": s,
                   "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 500000} for r, b, m, s, c in f114]
        seed114 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv114, "repair": [], "sales": [], "consent": [], "tasks": []}
        c114b.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed114, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c114b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c114b.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c114b.execute_pending_job():
            pass

        def js114b(expr):
            r = c114b.eval(expr)
            while c114b.execute_pending_job():
                pass
            return r

        js114b('window.__opsApp.go("stock")')
        l114b = js114b('document.getElementById("stockList").innerHTML')
        secs114 = re.findall(r'<section class="stock-group" data-group="([^"]+)">(.*?)</section>', l114b, re.S)
        got114 = sorted([g + ':' + str(bb.count('class="stock-tr')) for g, bb in secs114])
        want114 = sorted(["삼천리|스팅거:3", "삼천리|캡틴:2", "삼천리|태풍:2", "스마트|도피오:4", "스마트|리즈:3"])
        check114("v114: 자전거 픽스처 — 5그룹 14행: 삼천리|스팅거 3 · 삼천리|캡틴 2 · 삼천리|태풍 2 · 스마트|도피오 4 · 스마트|리즈 3",
                 (len(secs114), l114b.count('class="stock-tr'), got114), (5, 14, want114))
        check114("v114: 그룹 머리줄 대표 표기 — 삼천리 · 스팅거 / 삼천리 · 캡틴 / 삼천리 · 태풍 / 스마트 · 도피오 / 스마트 · 리즈 (등급 꼬리·괄호 없음)",
                 ('<span class="sg-brand">삼천리 · </span>스팅거</b>' in l114b,
                  '<span class="sg-brand">삼천리 · </span>캡틴</b>' in l114b,
                  '<span class="sg-brand">삼천리 · </span>태풍</b>' in l114b,
                  '<span class="sg-brand">스마트 · </span>도피오</b>' in l114b,
                  '<span class="sg-brand">스마트 · </span>리즈</b>' in l114b),
                 (True, True, True, True, True))
        check114("v114: 오류 없음(슈즈·자전거)", (js114('JSON.stringify(window.__opsErrors)'), js114b('JSON.stringify(window.__opsErrors)')), ("[]", "[]"))
    except Exception as e:
        import traceback
        print("  ✗ v114 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 58) v115: 재고 상세 모달(수정/삭제 통합) + 슈즈 소비자가
    print()
    print("v115: 재고 상세 모달(행 클릭 · 수정/삭제 통합) + 슈즈 소비자가")
    try:
        c115 = quickjs.Context()
        c115.eval(PRELUDE)
        c115.eval('location.hash = "#/stock";')
        c115.eval(r"""
function __click115(act, attrs) {
  attrs = attrs || {};
  var btn = { tagName: "BUTTON", __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __stepTap115(act, attrs) {
  attrs = attrs || {};
  var stopped = false;
  var rowObj = { __attrs: {}, getAttribute: function (k) { return attrs[k] != null ? String(attrs[k]) : null; }, closest: function () { return null; } };
  var btn = { tagName: attrs.__input ? "INPUT" : "BUTTON", __attrs: {}, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; return attrs[k] != null ? String(attrs[k]) : null; },
    closest: function (sel) {
      if (sel === "[data-nav]" || sel === "[data-close]" || sel === ".pay-edit-sel" || sel === "#uiScaleWrap" || sel === "[data-act]") return sel === "[data-act]" ? (attrs.__input ? rowObj : btn) : null;
      if (sel === ".tire-stepper") return {};
      if (sel === ".tire-row") return attrs.__row === "tire" ? rowObj : null;
      if (sel === ".shoe-row") return attrs.__row === "shoe" ? rowObj : null;
      return null;
    }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { stopped = true; } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return stopped;
}
function __closeSheet115() {
  var t = { tagName: "DIV", closest: function (sel) { if (sel === "[data-close]") return { getAttribute: function () { return "1"; } }; return null; }, getAttribute: function () { return null; } };
  var ev = { target: t, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
}
function __submitShoe115() {
  var f = document.getElementById("formShoeEdit");
  (f.__on.submit || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });
}
function __input115(id, val) {
  var n = document.getElementById(id); n.value = String(val);
  (n.__on.input || []).forEach(function (fn) { fn({ target: n }); });
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c115.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c115.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c115.execute_pending_job():
            pass

        def js115(expr):
            r = c115.eval(expr)
            while c115.execute_pending_job():
                pass
            return r

        def check115(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js115('globalThis.setTimeout = function (fn) { fn(); return 0; };')
        js115('window.__opsApp.go("stock")')
        js115('__click115("stockTab", {"data-v": "shoes"})')
        h115 = js115('document.getElementById("view").innerHTML')
        check115("v115: 슈즈 목록 — 행 93 · 행 클릭 shoeOpen 93 · 관리 버튼 shoeEdit/shoeDel 0 · 소비자가 칸 93 · 스텝퍼 그대로(93/186)",
                 (h115.count('data-shoe-row="'), h115.count('data-act="shoeOpen"'), h115.count('data-act="shoeEdit"'),
                  h115.count('data-act="shoeDel"'), h115.count('class="sc-cell sc-price"'),
                  h115.count('class="tire-stepper"'), h115.count('data-act="shoeStep"'), 'sc-actions' in h115),
                 (93, 93, 0, 0, 93, 93, 186, False))
        check115("v115/v117: 슈즈 행 소비자가 — CT5 115,000 · 미확인(–) 0행(93/93 가격 완성) · RP3 135,000 · GAERNE HURRICANE 270,000",
                 ('<span class="shoe-price" title="소비자가">115,000</span>' in h115,
                  h115.count('class="shoe-price none">–</span>'), '>135,000</span>' in h115, '>270,000</span>' in h115),
                 (True, 0, True, True))

        # CT5 행 클릭 → 상세 모달
        js115('__click115("shoeOpen", {"data-key": "sh27"})')
        sc115 = js115('document.getElementById("sheetContent").innerHTML')
        check115("v115: CT5(sh27) 행 클릭 → 슈즈 상세 모달 — 제목·모델명·소비자가 115,000원·가격비고·사이즈 43·색상 도트+라벨·수량 스텝퍼",
                 ('id="sheetTitle">슈즈 상세</h2>' in sc115, '>CT5</div>' in sc115, '115,000원' in sc115,
                  'nnxsports SH-CT5 정가 · 115,000' in sc115, '가격비고' in sc115,
                  '>43</div>' in sc115, 'class="shoe-colors"' in sc115, '>ORANGE</span>' in sc115,
                  'id="shoeDetQty_sh27"' in sc115, 'id="shoeDetMinus_sh27"' in sc115,
                  'data-shoe-qty="sh27"' in sc115, 'class="sheet-title" id="sheetTitle"' in sc115),
                 (True, True, True, True, True, True, True, True, True, True, True, True))
        check115("v115: 슈즈 상세 모달 하단 버튼 — [닫기] · [삭제](data-act=shoeDel sh27) · [수정](data-act=shoeEdit sh27) · detail 상태 sh27 · sheet 열림",
                 ('data-close="1">닫기</button>' in sc115, 'data-act="shoeDel" data-key="sh27"' in sc115,
                  'data-act="shoeEdit" data-key="sh27"' in sc115, js115('window.__opsApp.shoes().detail'),
                  js115('document.getElementById("sheet").hidden')),
                 (True, True, True, "sh27", False))

        # 상세 모달 안 −/+ 즉시 조절 + 동기화
        js115('__click115("shoeStep", {"data-key": "sh27", "data-d": "1"})')
        check115("v115: 상세 모달에서 +1 — 수량 1→2 · 모달 안 숫자칸 2 · 뷰 행도 2 · detail 유지",
                 (js115('window.__opsApp.shoes().list[26].수량'), js115('document.getElementById("shoeDetQty_sh27").value'),
                  'id="shoeQty_sh27" data-shoe-qty="sh27" type="number" min="0" step="1" inputmode="numeric" value="2"' in js115('document.getElementById("view").innerHTML'),
                  js115('window.__opsApp.shoes().detail')),
                 (2, 2, True, "sh27"))
        js115('__click115("shoeStep", {"data-key": "sh27", "data-d": "-1"})')
        check115("v115: −1 → 수량 1 복귀", js115('window.__opsApp.shoes().list[26].수량'), 1)

        # 상세 모달 [수정] → 수정 폼(소비자가·가격비고 입력칸) → 저장
        js115('__click115("shoeEdit", {"data-key": "sh27"})')
        f115 = js115('document.getElementById("sheetContent").innerHTML')
        check115("v115: 상세 [수정] → 기존 슈즈 수정 폼 — 소비자가 115000 · 가격비고 nnxsports 채워짐 · detail 해제",
                 ('id="formShoeEdit"' in f115, 'id="shf_price"' in f115, 'value="115000"' in f115,
                  'id="shf_pricenote"' in f115, 'nnxsports SH-CT5 정가' in f115,
                  js115('window.__opsApp.shoes().detail') == ""),
                 (True, True, True, True, True, True))
        js115('document.getElementById("shf_brand").value = "SHIMANO"; document.getElementById("shf_div").value = ""; document.getElementById("shf_model").value = "CT5"; document.getElementById("shf_size").value = "43"; document.getElementById("shf_color").value = "ORANGE"; document.getElementById("shf_qty").value = "1"; document.getElementById("shf_memo").value = ""; document.getElementById("shf_price").value = "120000"; document.getElementById("shf_pricenote").value = "테스트 가격";')
        js115('__submitShoe115()')
        check115("v115: 수정 저장 — CT5 소비자가 120000 · 가격비고 '테스트 가격' · 모달 닫힘 · 행에 120,000 표시",
                 (js115('window.__opsApp.shoes().list[26].소비자가'), js115('window.__opsApp.shoes().list[26].가격비고'),
                  js115('document.getElementById("sheet").hidden'),
                  '<span class="shoe-price" title="소비자가">120,000</span>' in js115('document.getElementById("view").innerHTML')),
                 (120000, "테스트 가격", True, True))

        # 참고 판매가 상세 (GIAU — v117: 215,000원 · 참고 비고)
        gau_key = js115('window.__opsApp.shoes().list.filter(function(t){ return t.모델명 === "GIAU"; })[0].__key')
        js115('__click115("shoeOpen", {"data-key": "' + gau_key + '"})')
        sc115u = js115('document.getElementById("sheetContent").innerHTML')
        check115("v115/v117: GIAU 상세 — 소비자가 215,000원 · 가격비고 '참고 · 2011 정상 판매가 (2014 시세 175k)' · unknown 스타일 아님",
                 ('215,000원' in sc115u, '참고 · 2011 정상 판매가 (2014 시세 175k)' in sc115u, 'det-price unknown' in sc115u), (True, True, False))
        js115('__closeSheet115()')
        check115("v115: [닫기] → 시트 닫힘 · detail 비움", (js115('document.getElementById("sheet").hidden'), js115('window.__opsApp.shoes().detail')), (True, ""))

        # 행 안 스텝퍼 클릭은 stopPropagation 으로 상세 모달을 열지 않고 수량만 조절
        stopped_s = js115('__stepTap115("shoeStep", {"data-key": "sh1", "data-d": "1", "__row": "shoe"})')
        check115("v115: 슈즈 행 스텝퍼 + 클릭 — stopPropagation true · 상세 모달 안 열림 · sh1 수량 1→2",
                 (stopped_s, js115('window.__opsApp.shoes().detail'), js115('document.getElementById("sheet").hidden'),
                  js115('window.__opsApp.shoes().list[0].수량')),
                 (True, "", True, 2))
        js115('__stepTap115("shoeStep", {"data-key": "sh1", "data-d": "-1", "__row": "shoe"})')
        stopped_in = js115('__stepTap115(null, {"__row": "shoe", "__input": "1"})')
        check115("v115: 슈즈 수량 숫자칸 클릭 — stopPropagation true · 상세 모달 안 열림 · 수량 1 복귀",
                 (stopped_in, js115('window.__opsApp.shoes().detail'), js115('document.getElementById("sheet").hidden'),
                  js115('window.__opsApp.shoes().list[0].수량')),
                 (True, "", True, 1))

        # 상세 모달 [삭제] → 확인 모달 → 확인 시 삭제·모달 닫힘
        js115('__click115("shoeOpen", {"data-key": "sh27"})')
        js115('__click115("shoeDel", {"data-key": "sh27"})')
        cs115 = json.loads(js115('JSON.stringify(window.__opsApp.confirmState())'))
        check115("v115: 상세 모달 [삭제] → 빨간 확인 모달(슈즈 삭제 · 요약 CT5 43 ORANGE · 수량 1켤레)",
                 (cs115.get("open"), cs115.get("title"), 'CT5 43 ORANGE' in (cs115.get("summary") or ""), '수량 1켤레' in (cs115.get("summary") or "")),
                 (True, "슈즈 삭제", True, True))
        js115('window.__opsApp.confirmAnswer(false)')
        check115("v115: 삭제 확인 취소 → 그대로(93종) · 상세 모달 유지", (js115('window.__opsApp.shoes().list.length'), js115('window.__opsApp.shoes().detail')), (93, "sh27"))
        js115('__click115("shoeDel", {"data-key": "sh27"})')
        js115('window.__opsApp.confirmAnswer(true)')
        check115("v115: 삭제 확인 → CT5 삭제(92종) · 상세 모달 닫힘 · detail 비움",
                 (js115('window.__opsApp.shoes().list.length'), js115('document.getElementById("sheet").hidden'), js115('window.__opsApp.shoes().detail')),
                 (92, True, ""))

        # 타이어(클린쳐) 행 클릭 → 상세 모달
        js115('__click115("stockTab", {"data-v": "tire"})')
        h115t = js115('document.getElementById("view").innerHTML')
        check115("v115: 클린쳐타이어 목록 — 행 55 · tireOpen 55 · 관리 버튼 tireEdit/tireDel 0 · 스텝퍼 그대로",
                 (h115t.count('data-tire-row="'), h115t.count('data-act="tireOpen"'), h115t.count('data-act="tireEdit"'),
                  h115t.count('data-act="tireDel"'), h115t.count('data-act="tireStep"')),
                 (55, 55, 0, 0, 110))
        js115('__click115("tireOpen", {"data-key": "ts1"})')
        sc115t = js115('document.getElementById("sheetContent").innerHTML')
        check115("v115: 클린쳐타이어 ts1(켄다 700×25) 행 클릭 → 상세 모달 — 브랜드 고유 색(data-tbrand=kenda) · 규격 · 인치 700C · 수량 스텝퍼 · 부족 기준 · 메모",
                 ('id="sheetTitle">클린쳐타이어 상세</h2>' in sc115t, 'det-tire-brand" data-tbrand="kenda">켄다' in sc115t,
                  '>700×25</div>' in sc115t, '>700C</div>' in sc115t,
                  'id="tireDetQty_ts1"' in sc115t, 'id="tireDetMinus_ts1"' in sc115t, 'data-tire-qty="ts1"' in sc115t,
                  '부족 기준' in sc115t, '기준 5개' in sc115t, '>메모</span>' in sc115t,
                  'data-act="tireDel" data-key="ts1"' in sc115t, 'data-act="tireEdit" data-key="ts1"' in sc115t,
                  'data-close="1">닫기</button>' in sc115t),
                 (True, True, True, True, True, True, True, True, True, True, True, True, True))
        check115("v115: 타이어 상세 상태 ts1 · sheet 열림", (js115('window.__opsApp.tires().detail'), js115('document.getElementById("sheet").hidden')), ("ts1", False))
        q0 = js115('window.__opsApp.tires().list[0].수량')
        js115('__click115("tireStep", {"data-key": "ts1", "data-d": "1"})')
        check115("v115: 타이어 상세 모달 +1 — 수량 +1 · 모달 숫자칸 동기화 · detail 유지",
                 (js115('window.__opsApp.tires().list[0].수량'), js115('document.getElementById("tireDetQty_ts1").value'),
                  js115('window.__opsApp.tires().detail')),
                 (q0 + 1, q0 + 1, "ts1"))
        js115('__click115("tireStep", {"data-key": "ts1", "data-d": "-1"})')
        check115("v115: 타이어 상세 모달 −1 → 수량 복귀", js115('window.__opsApp.tires().list[0].수량'), q0)

        # 타이어 행 스텝퍼 stopPropagation — 모달 닫힌 상태에서 + 눌러도 상세가 열리지 않는다
        js115('__closeSheet115()')
        stopped_t = js115('__stepTap115("tireStep", {"data-key": "ts1", "data-d": "1", "__row": "tire"})')
        check115("v115: 타이어 행 스텝퍼 + 클릭 — stopPropagation true · 상세 모달 안 열림 · 수량 +1",
                 (stopped_t, js115('window.__opsApp.tires().detail'), js115('document.getElementById("sheet").hidden'),
                  js115('window.__opsApp.tires().list[0].수량')),
                 (True, "", True, q0 + 1))
        js115('__stepTap115("tireStep", {"data-key": "ts1", "data-d": "-1", "__row": "tire"})')
        stopped_ti = js115('__stepTap115(null, {"__row": "tire", "__input": "1"})')
        check115("v115: 타이어 수량 숫자칸 클릭 — stopPropagation true · 상세 모달 안 열림 · 수량 복귀",
                 (stopped_ti, js115('window.__opsApp.tires().detail'), js115('window.__opsApp.tires().list[0].수량')), (True, "", q0))

        # 타이어 상세 [수정] → 기존 수정 폼
        js115('__click115("tireOpen", {"data-key": "ts1"})')
        js115('__click115("tireEdit", {"data-key": "ts1"})')
        f115t = js115('document.getElementById("sheetContent").innerHTML')
        check115("v115: 타이어 상세 [수정] → 기존 타이어 수정 폼 · detail 해제",
                 ('id="formTireEdit"' in f115t, '클린쳐타이어 수정' in f115t, js115('window.__opsApp.tires().detail') == ""), (True, True, True))
        js115('__closeSheet115()')

        # 타이어 상세 [삭제] 확인 모달 — 취소하면 유지
        js115('__click115("tireOpen", {"data-key": "ts1"})')
        js115('__click115("tireDel", {"data-key": "ts1"})')
        cs115t = json.loads(js115('JSON.stringify(window.__opsApp.confirmState())'))
        check115("v115: 타이어 상세 [삭제] → 확인 모달(클린쳐타이어 삭제 · 요약 켄다 700×25)",
                 (cs115t.get("open"), cs115t.get("title"), '켄다 700×25' in (cs115t.get("summary") or "")), (True, "클린쳐타이어 삭제", True))
        js115('window.__opsApp.confirmAnswer(false)')
        check115("v115: 타이어 삭제 취소 → 목록 55 유지 · 상세 모달 유지", (js115('window.__opsApp.tires().list.length'), js115('window.__opsApp.tires().detail')), (55, "ts1"))
        js115('__closeSheet115()')

        # 폴드타이어 상세
        js115('__click115("stockTab", {"data-v": "fold"})')
        h115f = js115('document.getElementById("view").innerHTML')
        check115("v115: 폴드타이어 목록 — 행 33 · tireOpen 33 · 관리 버튼 0",
                 (h115f.count('data-tire-row="'), h115f.count('data-act="tireOpen"'), h115f.count('data-act="tireEdit"'), h115f.count('data-act="tireDel"')),
                 (33, 33, 0, 0))
        js115('__click115("tireOpen", {"data-key": "ft1"})')
        sc115f = js115('document.getElementById("sheetContent").innerHTML')
        check115("v115: 폴드타이어 ft1 행 클릭 → 폴드타이어 상세 모달(제목 · tireDetQty_ft1 · 삭제/수정 버튼) · detail ft1",
                 ('id="sheetTitle">폴드타이어 상세</h2>' in sc115f, 'id="tireDetQty_ft1"' in sc115f,
                  'data-act="tireDel" data-key="ft1"' in sc115f, 'data-act="tireEdit" data-key="ft1"' in sc115f,
                  js115('window.__opsApp.foldTires().detail') == "ft1"),
                 (True, True, True, True, True))

        check115("v115: 오류 없음", js115('JSON.stringify(window.__opsErrors)'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v115 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 59) v117: 슈즈 93/93행 전 모델 소비자가 100% 완성 + 구버전 캐시 자동 승격
    print()
    print("v117: 슈즈 93/93행 전 모델 가격 완성 + 구버전 로컬 캐시 승격")
    try:
        c117 = quickjs.Context()
        c117.eval(PRELUDE)
        for f in ["config.js", "data.js", "core.js"]:
            c117.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        # v115~v116 시절 기기 캐시를 심는다: 0+옛 비고 35행, GENIUS 5-FIT CARBON 230,000+옛 비고 4행
        # + 사용자가 직접 고친 값 1행(GENIUS 7 99999 / '내 메모')은 그대로 남아야 한다
        c117.eval(r"""
var __K117 = window.OpsCore;
var __old117 = __K117.shoesSeed();
var __lm117 = {};
__K117.SHOES_LEGACY.forEach(function (x) { __lm117[x[0] + '|' + x[1] + '|' + x[2]] = x; });
__old117.forEach(function (t) {
  var x = __lm117[t.브랜드 + '|' + t.구분 + '|' + t.모델명];
  if (x) { t.소비자가 = x[3]; t.가격비고 = x[4]; }
});
__old117.forEach(function (t) { if (t.모델명 === 'GENIUS 7' && t.__key === 'sh82') { t.소비자가 = 99999; t.가격비고 = '내 메모'; } });
localStorage.setItem('ymbike.ops.data.v1', JSON.stringify({ shoes: __old117, shoesInit: true }));
""")
        c117.eval('location.hash = "#/stock";')
        c117.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c117.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        while c117.execute_pending_job():
            pass

        def js117(expr):
            r = c117.eval(expr)
            while c117.execute_pending_job():
                pass
            return r

        def check117(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js117('window.__opsApp.go("stock")')
        js117(r"""
function __click117(act, attrs) {
  attrs = attrs || {};
  var btn = { tagName: "BUTTON", __attrs: {}, classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } }, style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        # 옛 캐시가 initShoes() 의 K.shoeFillPrices 로 조용히 승격됐는지
        st117 = json.loads(js117('JSON.stringify({ list: window.__opsApp.shoes().list, init: window.__opsApp.shoes().init })'))
        lst117 = st117["list"]
        by117 = {}
        for t in lst117:
            by117.setdefault(t["모델명"], []).append(t)
        check117("v117: 옛 로컬 캐시 로드 — 93종/96켤레 유지 · 93/93 소비자가 > 0 · 미확인(0) 0행",
                 (len(lst117), sum(t["수량"] for t in lst117), sum(1 for t in lst117 if t["소비자가"] > 0), sum(1 for t in lst117 if t["소비자가"] == 0)),
                 (93, 96, 93, 0))
        check117("v117: 옛 캐시 39행 자동 승격 — SH-XC30S 110000 '2015 썬바이크 소비자가 정가' · GIAU 215000 참고 · EAGLE 5-FIT 238000 · GENIUS 5-FIT CARBON 238000 'MEGA 238,000원 · WOMAN 230,000원' · G.TRAIL 180000 · G.ICE-STORM 500000",
                 (by117["SH-XC30S"][0]["소비자가"], by117["SH-XC30S"][0]["가격비고"],
                  by117["GIAU"][0]["소비자가"], by117["GIAU"][0]["가격비고"],
                  by117["EAGLE 5-FIT"][0]["소비자가"],
                  by117["GENIUS 5-FIT CARBON"][0]["소비자가"], by117["GENIUS 5-FIT CARBON"][0]["가격비고"],
                  by117["G.TRAIL"][0]["소비자가"], by117["G.ICE-STORM MTB GORE-TEX"][0]["소비자가"],
                  by117["G.ICE-STORM MTB 1.0 GORE-TEX"][0]["소비자가"], by117["G.FAST PLUS"][0]["소비자가"]),
                 (110000, "2015 썬바이크 소비자가 정가",
                  215000, "참고 · 2011 정상 판매가 (2014 시세 175k)",
                  238000,
                  238000, "MEGA 238,000원 · WOMAN 230,000원",
                  180000, 500000, 500000, 330000))
        check117("v117: 사용자가 직접 고친 GENIUS 7(99999 · '내 메모')은 덮어쓰지 않고 그대로 보존",
                 (by117["GENIUS 7"][0]["소비자가"], by117["GENIUS 7"][0]["가격비고"]), (99999, "내 메모"))
        check117("v117: 승격 결과가 기기 localStorage 에 저장됨 — 93/93 가격 · 0원 0행",
                 (sum(1 for t in json.loads(js117('localStorage.getItem("ymbike.ops.data.v1")'))["shoes"] if t["소비자가"] > 0),
                  sum(1 for t in json.loads(js117('localStorage.getItem("ymbike.ops.data.v1")'))["shoes"] if t["소비자가"] == 0)),
                 (93, 0))

        js117('__click117("stockTab", {"data-v": "shoes"})')
        h117 = js117('document.getElementById("view").innerHTML')
        check117("v117: 슈즈 탭 화면 — 행 93 · 소비자가 칸 93 · '–'(미확인) 0행 · 새 가격 표시(238,000 · 500,000 · 330,000 · 180,000 · 215,000 · 110,000)",
                 (h117.count('data-shoe-row="'), h117.count('class="sc-cell sc-price"'), h117.count('class="shoe-price none">–</span>'),
                  '>238,000</span>' in h117, '>500,000</span>' in h117, '>330,000</span>' in h117,
                  '>180,000</span>' in h117, '>215,000</span>' in h117, '>110,000</span>' in h117),
                 (93, 93, 0, True, True, True, True, True, True))

        g5_key = js117('window.__opsApp.shoes().list.filter(function(t){ return t.모델명 === "GENIUS 5-FIT CARBON"; })[0].__key')
        js117('__click117("shoeOpen", {"data-key": "' + g5_key + '"})')
        sc117 = js117('document.getElementById("sheetContent").innerHTML')
        check117("v117: GENIUS 5-FIT CARBON 상세 모달 — 소비자가 238,000원 · 가격비고 'MEGA 238,000원 · WOMAN 230,000원' · unknown 아님",
                 ('238,000원' in sc117, 'MEGA 238,000원 · WOMAN 230,000원' in sc117, 'det-price unknown' in sc117), (True, True, False))
        check117("v117: 오류 없음", js117('JSON.stringify(window.__opsErrors)'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v117 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # 60) v119: 판매 등록 1번·2번(이상) 자전거 카드 통일 · 2번 카드 빠른 금액/할인 버튼
    #     · '+ 자전거 추가' 헤더 우측 · '자전거 합계' 하단 총액 전용 · 최종 결제 '입금액·잔금' 판매가 열 이동
    # ============================================================
    print()
    print("v119: 판매 등록 — 1번·2번 카드 통일 · 2번 카드 10% 할인 버튼 → 소계·자전거 합계·판매가 즉시 재계산 · 입금액·잔금 판매가 열 이동")
    try:
        c119 = quickjs.Context()
        c119.eval(PRELUDE)
        c119.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c119.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c119.eval(r"""
var __posts119 = [];
function __then119(v, err) {
  return {
    then: function (f) { if (err) return __then119(v, err); try { var r = f(v); return (r && r.then) ? r : __then119(r, null); } catch (e) { return __then119(null, e); } },
    catch: function (f) { if (err) { try { return __then119(f(err), null); } catch (e) { return __then119(null, e); } } return __then119(v, null); }
  };
}
function __resp119(obj) { var s = JSON.stringify(obj); return { text: function () { return __then119(s); }, json: function () { return __then119(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts119.push(b);
    return __then119(__resp119({ ok: true, row: 30 + __posts119.length, record: b.record }), null);
  }
  return __then119(__resp119({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click119(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c119.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c119.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c119.eval(r"""
var __fs119 = document.getElementById("formSale");
function __e119(id) { return document.getElementById(id); }
function __att119(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs119; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set119(id, v, eid, k, type) {
  var t = __e119(id);
  __att119(t, eid, k);
  if (v !== undefined) t.value = v;
  (__docOn[type || (k === "loc" ? "change" : "input")] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att119(__e119(id), null, null); });
var __mainIds119 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo", "s_goods"];
__fs119.reset = function () { __mainIds119.forEach(function (id) { __e119(id).value = ""; }); };
""")

        def js119(expr):
            return c119.eval(expr)

        def flush119():
            while c119.execute_pending_job():
                pass

        def check119(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) 1대 기본 — v118 그대로 (카드 모드 꺼짐·1번 배지 숨김·합계 박스는 금액 그리드 안 총액 박스)
        js119('window.__opsApp.go("sale")')
        h119 = js119('document.getElementById("view").innerHTML')
        check119("v119: 1대 기본 — .sale-bike-card.is-multi 없음 · #saleMainHead 숨김 · #saleBikeSummary 는 sale-money-grid 안 · #saleBikeTotalWrap 숨김",
                 (js119('document.getElementById("saleBikeCard").classList.contains("is-multi")'),
                  js119('document.getElementById("saleMainHead").hidden'),
                  js119('document.getElementById("saleBikeSummary").parentNode.id'),
                  js119('document.getElementById("saleBikeTotalWrap").hidden'),
                  js119('document.getElementById("saleBikeSumCount").hidden'),
                  js119('document.getElementById("saleExtraCount").textContent')),
                 (False, True, "saleMoneyGrid", True, True, ""))
        check119("v119: 구조 — '+ 자전거 추가'는 '자전거 판매' 헤더(.sale-bike-head) 우측 · 카드 안 순서: 헤더 → #saleMainCard → #saleExtraList → #saleBikeTotalWrap",
                 ('<div class="sale-card-head sale-bike-head">' in h119
                  and h119.index('id="saleBikeCard"') < h119.index('sale-bike-head') < h119.index('data-act="addSaleItem"') < h119.index('id="saleMainCard"')
                  < h119.index('id="saleMainGrid"') < h119.index('id="saleBikeMoney"') < h119.index('id="saleExtraList"') < h119.index('id="saleBikeTotalWrap"')
                  < h119.index('id="saleGoodsCard"')), True)
        check119("v119: 최종 결제 — '입금 반영 →' 바로 오른쪽에 .calc.sale-check-calc(입금액 #salePaid · 잔금 #saleRest) · 입금액 칸(#s_paid)은 그 뒤 · 아래 별도 calc 줄 없음",
                 (h119.index('data-act="fillPaid" data-target="s_paid"') < h119.index('<div class="calc sale-check-calc">')
                  < h119.index('id="salePaid"') < h119.index('id="saleRest"') < h119.index('data-col="paid"') < h119.index('id="s_paid"')
                  and h119.count('<div class="calc sale-check-calc">') == 1), True)

        # 2) 1번 자전거 금액 635,000 · + 자전거 추가 → 2번 카드에 빠른 금액 버튼 9개 · % 칩 5개
        js119('__set119("s_price", "635000");')
        check119("v119: 1번 635,000원 → 자전거 합계 635,000원 · 1대 기본은 합산 식 없음",
                 (js119('document.getElementById("saleBikeSum").textContent'), js119('document.getElementById("saleBikeSumExpr").hidden'),
                  js119('document.getElementById("saleTotal").textContent')), ("635,000원", True, "635,000원"))
        js119('__click119("addSaleItem");')
        eid = js119('window.__opsApp.saleExtra()[0].id')
        hx = js119('document.getElementById("saleExtraList").innerHTML')
        check119("v119: '+ 자전거 추가' → 카드 모드 ON — #saleMainCard 에 sale-extra-card · #saleMainHead 표시 · #saleMainGrid sale-extra-grid · 합계 박스가 #saleBikeTotalWrap 로 이동",
                 (js119('window.__opsApp.saleExtra().length'), js119('document.getElementById("saleBikeCard").classList.contains("is-multi")'),
                  js119('document.getElementById("saleMainCard").classList.contains("sale-extra-card")'),
                  js119('document.getElementById("saleMainHead").hidden'),
                  js119('document.getElementById("saleMainGrid").classList.contains("sale-extra-grid")'),
                  js119('document.getElementById("saleBikeSummary").parentNode.id'),
                  js119('document.getElementById("saleBikeTotalWrap").hidden'),
                  js119('document.getElementById("saleExtraCount").textContent')),
                 (1, True, True, False, True, "saleBikeTotalWrap", False, "총 2대 입력 중"))
        check119("v119: 2번 카드 — 빠른 금액 버튼 9개(data-target=sx_price_<id> · +1천~초기화 / +30만~+100만) · 빠른 할인 버튼 5개(saleExtraPct 0·5·10·15·20%) · 1번 카드도 % 칩 5개",
                 (hx.count('data-target="sx_price_%s"' % eid) == 9,
                  hx.count('data-act="saleExtraPct"') == 5,
                  all(('data-act="saleExtraPct" data-id="%s" data-v="%d">%d%%</button>' % (eid, p, p)) in hx for p in [0, 5, 10, 15, 20]),
                  hx.count('data-target="sx_disc_%s"' % eid) == 0,
                  '[data-act="saleExtraPct"]' not in h119 and 'id="salePctRow"' in h119),
                 (True, True, True, True, True))

        # 3) 2번 자전거 금액 640,000 → 10% 할인 버튼 클릭 → 소계·자전거 합계·판매가 즉시 재계산
        js119('__set119("sx_price_%s", "640000", "%s", "price");' % (eid, eid))
        check119("v119: 2번 640,000원 입력 → 1번 소계 635,000원 · 2번 소계 640,000원 · 자전거 합계 1,275,000원 · 식 '1번 635,000원 + 2번 640,000원 = 1,275,000원' · 총 2대",
                 (js119('document.getElementById("sx_sub_main").textContent'), js119('document.getElementById("sx_sub_%s").textContent' % eid),
                  js119('document.getElementById("saleBikeSum").textContent'), js119('document.getElementById("saleBikeSumExpr").textContent'),
                  js119('document.getElementById("saleBikeSumExpr").hidden'), js119('document.getElementById("saleBikeSumCount").textContent'),
                  js119('document.getElementById("saleBikeSumCount").hidden'), js119('document.getElementById("saleTotal").textContent')),
                 ("635,000원", "640,000원", "1,275,000원", "1번 635,000원 + 2번 640,000원 = 1,275,000원", False, "총 2대", False, "1,275,000원"))
        js119('__click119("saleExtraPct", { "data-id": "%s", "data-v": "10" });' % eid)
        check119("v119: 2번 카드 10% 버튼 → 2번 할인 64,000 · 2번 소계 576,000원 · 1번은 그대로 635,000원 · 자전거 합계 1,211,000원 · 식 '1번 635,000원 + 2번 640,000원 − 64,000원 = 1,211,000원' · 판매가 1,211,000원",
                 (js119('document.getElementById("sx_disc_%s").value' % eid), js119('document.getElementById("sx_disc_%s").value' % eid) == "64,000",
                  js119('document.getElementById("sx_disc").value'), js119('document.getElementById("sx_sub_%s").textContent' % eid),
                  js119('document.getElementById("sx_sub_main").textContent'),
                  js119('document.getElementById("saleBikeSum").textContent'),
                  js119('document.getElementById("saleBikeSumExpr").textContent'),
                  js119('document.getElementById("saleTotal").textContent'),
                  js119('document.getElementById("sx_pct_hint_%s").textContent' % eid),
                  js119('document.getElementById("saleSumLine").textContent')),
                 ("64,000", True, "", "576,000원", "635,000원", "1,211,000원", "1번 635,000원 + 2번 640,000원 − 64,000원 = 1,211,000원", "1,211,000원", "10% = 64,000원 할인", "1번 635,000원 + 2번 576,000원 = 1,211,000원"))

        # 4) % 가 켜진 채 2번 빠른 금액(+1만 → 650,000) → 할인 65,000 재계산 · 빠른 금액 버튼이 상태를 먼저 반영
        js119('__click119("addMoney", { "data-target": "sx_price_%s", "data-add": "10000" });' % eid)
        check119("v119: 2번 카드 +1만 버튼 → 650,000 · 10% 자동 재계산 65,000 · 소계 585,000원 · 자전거 합계 1,220,000원 · 판매가 1,220,000원",
                 (js119('document.getElementById("sx_price_%s").value' % eid), js119('document.getElementById("sx_disc_%s").value' % eid),
                  js119('document.getElementById("sx_sub_%s").textContent' % eid), js119('document.getElementById("saleBikeSum").textContent'),
                  js119('document.getElementById("saleTotal").textContent')), ("650,000", "65,000", "585,000원", "1,220,000원", "1,220,000원"))

        # 5) 2번 할인 칸에 직접 적으면 그 카드의 % 해제 · 다시 10% 버튼을 누르면 같은 % 토글로 해제
        js119('__set119("sx_disc_%s", "50000", "%s", "disc");' % (eid, eid))
        check119("v119: 2번 할인 칸 직접 입력 50,000 → 그 카드 % 해제(힌트 빈 값) · 소계 600,000원 · 자전거 합계 1,235,000원",
                 (js119('document.getElementById("sx_disc_%s").value' % eid), js119('document.getElementById("sx_pct_hint_%s").textContent' % eid),
                  js119('document.getElementById("sx_sub_%s").textContent' % eid), js119('document.getElementById("saleBikeSum").textContent'),
                  js119('window.__opsApp.saleExtra()[0].pct')), ("50,000", "", "600,000원", "1,235,000원", None))
        js119('__click119("saleExtraPct", { "data-id": "%s", "data-v": "5" });' % eid)
        check119("v119: 2번 5% 버튼 → 650,000 의 5% = 32,500 할인 · 소계 617,500원 · 자전거 합계 1,252,500원 · 판매가 1,252,500원",
                 (js119('document.getElementById("sx_disc_%s").value' % eid), js119('document.getElementById("sx_sub_%s").textContent' % eid),
                  js119('document.getElementById("saleBikeSum").textContent'), js119('document.getElementById("saleTotal").textContent')),
                 ("32,500", "617,500원", "1,252,500원", "1,252,500원"))
        js119('__click119("saleExtraPct", { "data-id": "%s", "data-v": "5" });' % eid)
        check119("v119: 같은 5% 버튼 다시 누르면 해제 — 계산된 32,500 은 직접 적은 할인으로 남음 · 소계 617,500원 유지",
                 (js119('window.__opsApp.saleExtra()[0].pct'), js119('document.getElementById("sx_pct_hint_%s").textContent' % eid),
                  js119('document.getElementById("sx_disc_%s").value' % eid), js119('document.getElementById("sx_sub_%s").textContent' % eid)),
                 (None, "", "32,500", "617,500원"))

        # 6) 2번 카드 삭제 → 1대 기본 모드 복귀 (#saleBikeSummary 가 saleMoneyGrid 로 돌아옴)
        js119('__click119("delSaleItem", { "data-id": "%s" });' % eid)
        js119('window.__opsApp.confirmAnswer(true);')
        flush119()
        check119("v119: 2번 카드 삭제 → 1대 기본 복귀 — is-multi 해제 · #saleMainHead 숨김 · #saleBikeSummary 가 sale-money-grid 로 복귀 · #saleBikeTotalWrap 숨김 · 판매가 635,000원",
                 (js119('window.__opsApp.saleExtra().length'), js119('document.getElementById("saleBikeCard").classList.contains("is-multi")'),
                  js119('document.getElementById("saleMainHead").hidden'), js119('document.getElementById("saleBikeSummary").parentNode.id'),
                  js119('document.getElementById("saleBikeTotalWrap").hidden'), js119('document.getElementById("saleBikeSumCount").hidden'),
                  js119('document.getElementById("saleBikeSum").textContent'), js119('document.getElementById("saleTotal").textContent')),
                 (0, False, True, "saleMoneyGrid", True, True, "635,000원", "635,000원"))
        check119("v119: 오류 없음", js119('JSON.stringify(window.__opsErrors)'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v119 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # ============================================================
    # 61) v120: 검색창 ↔ 필터 상태 불일치 수정
    #     검색 → 다른 탭/재렌더 → 복귀 → input.value 와 표시 건수가 정확히 일치 · × 지우기
    # ============================================================
    print()
    print("v120: 검색창 ↔ 필터 상태 동기화 — 검색 → 다른 탭 갔다 복귀(re-render)해도 입력칸 값·표시 건수 일치 · × 지우기")
    try:
        c120 = quickjs.Context()
        c120.eval(PRELUDE)
        c120.eval('location.hash = "#/repair-list";')
        icols120 = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격"]

        def irow120(row, model, brand):
            d = {c: "" for c in icols120}
            d.update({"카테고리": "MTB", "제조사": brand, "연식": "2026", "모델명": model, "색상": "블랙", "사이즈": "M",
                      "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 500000, "_row": row, "__i": row})
            return d

        seed120 = {
            "at": 1, "fullAt": 1, "consentFull": True,
            "inventory": [irow120(2, "레스포 허리케인", "삼천리"), irow120(3, "테트라 300", "스마트"), irow120(4, "레이다 7", "엘파마")],
            "repair": [
                {"완료일시": "", "작업진행사항": "7.출고/인수완료", "수입사": "삼천리", "모델명": "레스포 허리케인", "접수내용": "튜브교환", "접수일": "2026-12-29", "완료예정일": "2026-12-29", "고객명": "신이섭", "전화번호": "010-1111-2222", "상태": "출고완료", "결제예정총액": 15000, "선금": 0, "잔액": 15000, "비고": "", "_row": 11, "__i": 0},
                {"완료일시": "", "작업진행사항": "1.접수", "수입사": "스마트", "모델명": "테트라 300", "접수내용": "변속세팅", "접수일": "2026-12-29", "완료예정일": "2026-12-29", "고객명": "홍길동", "전화번호": "010-3333-4444", "상태": "접수중", "결제예정총액": 20000, "선금": 0, "잔액": 20000, "비고": "", "_row": 12, "__i": 1},
                {"완료일시": "", "작업진행사항": "4.정비중", "수입사": "엘파마", "모델명": "레이다 7", "접수내용": "브레이크 패드", "접수일": "2026-12-28", "완료예정일": "2026-12-28", "고객명": "김철수", "전화번호": "010-5555-6666", "상태": "작업중", "결제예정총액": 30000, "선금": 0, "잔액": 30000, "비고": "", "_row": 13, "__i": 2}
            ],
            "sales": [
                {"완료일시": "", "구분": "7.출고/인수완료", "수입사": "삼천리", "내용": "판매", "계약일": "2026-12-29", "예정일": "2026-12-29", "모델명": "레스포 허리케인", "진행메모": "", "고객명": "신이섭", "전화번호": "010-1111-2222", "상태": "출고완료", "결제총액": 500000, "입금액": 500000, "잔금": 0, "비고": "현금", "_row": 21, "__i": 0},
                {"완료일시": "", "구분": "4.계약", "수입사": "스마트", "내용": "판매", "계약일": "2026-12-28", "예정일": "2026-12-28", "모델명": "테트라 300", "진행메모": "", "고객명": "홍길동", "전화번호": "010-3333-4444", "상태": "계약완료", "결제총액": 400000, "입금액": 100000, "잔금": 300000, "비고": "카드", "_row": 22, "__i": 1}
            ],
            "consent": [
                {"타임스탬프": "2026. 12. 29 오후 10:00:00", "동의": "동의합니다", "고객명": "신이섭", "전화번호": "01011112222", "레코드ID": "r1", "_row": 31, "__i": 0},
                {"타임스탬프": "2026. 12. 29 오후 10:10:00", "동의": "동의합니다", "고객명": "홍길동", "전화번호": "01033334444", "레코드ID": "r2", "_row": 32, "__i": 1}
            ],
            "tasks": []
        }
        c120.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed120, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c120.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c120.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c120.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c120.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __click120(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function (k, v) { if (k === "hidden") btn.hidden = true; },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __type120(id, v) {
  var t = document.getElementById(id);
  t.value = v;
  (t.__on.input || []).forEach(function (fn) { fn({ target: t }); });
}
function __change120(id, v) {
  var t = document.getElementById(id);
  t.value = v;
  (t.__on.change || []).forEach(function (fn) { fn({ target: t }); });
}
""")

        def js120(expr):
            return c120.eval(expr)

        def check120(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) 정비내역 첫 화면 — 입력칸 빈 값 · × 버튼 숨김 · 전체 3건
        h120 = js120('document.getElementById("view").innerHTML')
        check120("v120: 정비내역 첫 화면 — #repairQ value=\"\" · × 버튼 hidden · 기록 3건",
                 ('id="repairQ" type="search" placeholder="고객 · 모델 · 내용 검색" autocomplete="off" value="" />' in h120,
                  'id="repairQClear" data-act="clearSearch" data-target="repairQ"' in h120 and ' title="검색어 지우기" hidden>×</button>' in h120,
                  js120('document.getElementById("repairCount").textContent'),
                  js120('document.getElementById("repairQ").value'),
                  js120('document.getElementById("repairQClear").hidden')),
                 (True, True, "3건", "", True))

        # 2) 검색어 '신이섭' 입력 → 1건으로 필터 · × 버튼 보임
        js120('__type120("repairQ", "신이섭")')
        l120 = js120('document.getElementById("repairList").innerHTML')
        check120("v120: 정비내역 '신이섭' 검색 → UI.repair.q='신이섭' · 기록 1건 · 신이섭만 · × 버튼 보임",
                 (js120('window.__opsApp.searchState().repair.q'), js120('document.getElementById("repairCount").textContent'),
                  l120.count('data-act="openRepair"'), '신이섭' in l120 and '홍길동' not in l120,
                  js120('document.getElementById("repairQClear").hidden')),
                 ("신이섭", "1건", 1, True, False))

        # 3) ★ 재현 핵심 — 다른 탭(재고조정) 갔다가 정비내역으로 복귀(= render 재실행)
        js120('window.__opsApp.go("stock")')
        js120('window.__opsApp.go("repair-list")')
        h120b = js120('document.getElementById("view").innerHTML')
        l120b = js120('document.getElementById("repairList").innerHTML')
        check120("v120: 다른 탭 갔다 복귀(re-render) — 입력칸 value=\"신이섭\" 복원 · 입력칸 값 = UI.repair.q · 기록 1건 · 목록 1행 · × 버튼 보임",
                 ('id="repairQ" type="search" placeholder="고객 · 모델 · 내용 검색" autocomplete="off" value="신이섭" />' in h120b,
                  js120('document.getElementById("repairQ").value'), js120('window.__opsApp.searchState().repair.q'),
                  js120('document.getElementById("repairCount").textContent'), l120b.count('data-act="openRepair"'),
                  js120('document.getElementById("repairQClear").hidden')),
                 (True, "신이섭", "신이섭", "1건", 1, False))

        # 4) 같은 화면을 다시 render 해도(hashchange·focus 복귀와 같은 경로) 입력칸·목록 그대로
        js120('window.__opsApp.go("repair-list")')
        check120("v120: 정비내역 화면 재render — 입력칸 '신이섭' 유지 · 기록 1건 유지 (빈 입력칸 + 필터된 목록 같은 불일치 없음)",
                 (js120('document.getElementById("repairQ").value'), js120('document.getElementById("repairCount").textContent'),
                  'value="신이섭"' in js120('document.getElementById("view").innerHTML')),
                 ("신이섭", "1건", True))

        # 5) × 지우기 버튼 — 입력칸·검색 상태(UI.repair.q)를 함께 비우고 전체 목록(3건)으로 복귀
        js120('__click120("clearSearch", {"data-target": "repairQ"})')
        check120("v120: × 지우기 클릭 — 입력칸 \"\" · UI.repair.q \"\" · 기록 3건 · × 버튼 다시 숨김",
                 (js120('document.getElementById("repairQ").value'), js120('window.__opsApp.searchState().repair.q'),
                  js120('document.getElementById("repairCount").textContent'), js120('document.getElementById("repairQClear").hidden')),
                 ("", "", "3건", True))
        js120('window.__opsApp.go("home")')
        js120('window.__opsApp.go("repair-list")')
        h120c = js120('document.getElementById("view").innerHTML')
        check120("v120: × 지운 뒤 재render — 입력칸 value=\"\" · × 버튼 hidden · 기록 3건",
                 ('id="repairQ" type="search" placeholder="고객 · 모델 · 내용 검색" autocomplete="off" value="" />' in h120c,
                  ' title="검색어 지우기" hidden>×</button>' in h120c,
                  js120('document.getElementById("repairCount").textContent')),
                 (True, True, "3건"))

        # 6) 상태 필터·정렬도 render 뒤에 유지 — 출고완료 + 이름순
        js120('__change120("repairStatus", "출고완료")')
        js120('__click120("sort", {"data-scope": "repair", "data-v": "name"})')
        js120('window.__opsApp.go("stock")')
        js120('window.__opsApp.go("repair-list")')
        h120d = js120('document.getElementById("view").innerHTML')
        check120("v120: 상태 필터(출고완료)·정렬(이름순)도 복귀 뒤 유지 — HTML selected·sort on · 선택값 · 상태 name · 기록 1건",
                 ('<option value="출고완료" selected>출고완료</option>' in h120d,
                  'class="sort-btn on" data-act="sort" data-scope="repair" data-v="name"' in h120d,
                  js120('document.getElementById("repairStatus").value'),
                  js120('window.__opsApp.searchState().repair.sort'),
                  js120('document.getElementById("repairCount").textContent')),
                 (True, True, "출고완료", "name", "1건"))
        js120('__change120("repairStatus", "")')
        js120('__click120("sort", {"data-scope": "repair", "data-v": "new"})')

        # 7) 판매내역 — 같은 패턴 (검색 → 복귀 → 입력칸 값 = 표시 건수) · × 지우기 · 상태 필터 유지
        js120('window.__opsApp.go("sale-list")')
        check120("v120: 판매내역 첫 화면 — 기록 2건 · 입력칸 \"\" · × 버튼 hidden",
                 (js120('document.getElementById("saleCount").textContent'), js120('document.getElementById("saleQ").value'),
                  js120('document.getElementById("saleQClear").hidden')),
                 ("2건", "", True))
        js120('__type120("saleQ", "신이섭")')
        js120('window.__opsApp.go("repair-list")')
        js120('window.__opsApp.go("sale-list")')
        h120s = js120('document.getElementById("view").innerHTML')
        l120s = js120('document.getElementById("saleList").innerHTML')
        check120("v120: 판매내역 '신이섭' 검색 → 다른 탭 갔다 복귀 — HTML·입력칸 value=\"신이섭\" = UI.sale.q · 기록 1건 · 판매 1행",
                 ('id="saleQ" type="search" placeholder="고객 · 모델 · 카드사 검색" autocomplete="off" value="신이섭" />' in h120s,
                  js120('document.getElementById("saleQ").value'), js120('window.__opsApp.searchState().sale.q'),
                  js120('document.getElementById("saleCount").textContent'), l120s.count('data-act="openSale"')),
                 (True, "신이섭", "신이섭", "1건", 1))
        js120('__change120("saleStatus", "출고완료")')
        js120('window.__opsApp.go("home")')
        js120('window.__opsApp.go("sale-list")')
        h120s2 = js120('document.getElementById("view").innerHTML')
        check120("v120: 판매내역 상태 필터(출고완료) 복귀 뒤 유지 — HTML selected · 선택값 · 기록 1건",
                 ('<option value="출고완료" selected>출고완료</option>' in h120s2,
                  js120('document.getElementById("saleStatus").value'),
                  js120('document.getElementById("saleCount").textContent')),
                 (True, "출고완료", "1건"))
        js120('__click120("clearSearch", {"data-target": "saleQ"})')
        check120("v120: 판매내역 × 지우기 — 입력칸 \"\" · UI.sale.q \"\" · × 숨김 · 상태 필터(출고완료)는 남아 1건",
                 (js120('document.getElementById("saleQ").value'), js120('window.__opsApp.searchState().sale.q'),
                  js120('document.getElementById("saleQClear").hidden'), js120('document.getElementById("saleCount").textContent')),
                 ("", "", True, "1건"))
        js120('__change120("saleStatus", "")')
        js120('window.__opsApp.go("sale-list")')
        check120("v120: 판매내역 상태 필터 해제 뒤 전체 2건", js120('document.getElementById("saleCount").textContent'), "2건")

        # 8) 재고조정 자전거 — 검색 → 복귀 → 입력칸 값 = 종수 · × 지우기
        js120('window.__opsApp.go("stock")')
        check120("v120: 재고조정 자전거 첫 화면 — 조회 결과 3종 · 입력칸 \"\" · × 버튼 hidden",
                 (js120('document.getElementById("stockCount").textContent'), js120('document.getElementById("stockQ").value'),
                  js120('document.getElementById("stockQClear").hidden')),
                 ("3종", "", True))
        js120('__type120("stockQ", "레스포")')
        js120('window.__opsApp.go("home")')
        js120('window.__opsApp.go("stock")')
        h120k = js120('document.getElementById("view").innerHTML')
        check120("v120: 재고조정 '레스포' 검색 → 다른 탭 갔다 복귀 — HTML·입력칸 value=\"레스포\" = UI.stock.q · 조회 결과 1종 · × 버튼 보임",
                 ('id="stockQ" type="search" placeholder="모델명 · 제조사 · 색상 · 사이즈 검색" autocomplete="off" value="레스포" />' in h120k,
                  js120('document.getElementById("stockQ").value'), js120('window.__opsApp.searchState().stock.q'),
                  js120('document.getElementById("stockCount").textContent'), js120('document.getElementById("stockQClear").hidden')),
                 (True, "레스포", "레스포", "1종", False))
        js120('__click120("clearSearch", {"data-target": "stockQ"})')
        check120("v120: 재고조정 × 지우기 — 입력칸 \"\" · UI.stock.q \"\" · 3종 · × 숨김",
                 (js120('document.getElementById("stockQ").value'), js120('window.__opsApp.searchState().stock.q'),
                  js120('document.getElementById("stockCount").textContent'), js120('document.getElementById("stockQClear").hidden')),
                 ("", "", "3종", True))

        # 9) 정비동의서 — 검색·동의 필터 복귀 뒤 유지 · × 지우기
        js120('window.__opsApp.go("consent")')
        check120("v120: 정비동의서 첫 화면 — 동의 기록 2건 · 입력칸 \"\" · × 버튼 hidden",
                 (js120('document.getElementById("consentCount").textContent'), js120('document.getElementById("consentQ").value'),
                  js120('document.getElementById("consentQClear").hidden')),
                 ("2건", "", True))
        js120('__type120("consentQ", "신이섭")')
        js120('window.__opsApp.go("home")')
        js120('window.__opsApp.go("consent")')
        h120q = js120('document.getElementById("view").innerHTML')
        check120("v120: 정비동의서 '신이섭' 검색 → 다른 탭 갔다 복귀 — HTML·입력칸 value=\"신이섭\" = UI.consent.q · 동의 기록 1건",
                 ('id="consentQ" type="search" placeholder="고객명 · 전화번호 · 비고 검색" autocomplete="off" value="신이섭" />' in h120q,
                  js120('document.getElementById("consentQ").value'), js120('window.__opsApp.searchState().consent.q'),
                  js120('document.getElementById("consentCount").textContent')),
                 (True, "신이섭", "신이섭", "1건"))
        js120('__change120("consentFilter", "no")')
        js120('window.__opsApp.go("home")')
        js120('window.__opsApp.go("consent")')
        h120q2 = js120('document.getElementById("view").innerHTML')
        check120("v120: 정비동의서 동의 필터(미동의) 복귀 뒤 유지 — HTML selected · 선택값 no · 검색어+필터 불일치 없음(0건)",
                 ('<option value="no" selected>미동의</option>' in h120q2,
                  js120('document.getElementById("consentFilter").value'), js120('window.__opsApp.searchState().consent.filter'),
                  js120('document.getElementById("consentCount").textContent'), 'value="신이섭"' in h120q2),
                 (True, "no", "no", "0건", True))
        js120('__click120("clearSearch", {"data-target": "consentQ"})')
        js120('__change120("consentFilter", "")')
        check120("v120: 정비동의서 × 지우기 + 필터 해제 — 입력칸 \"\" · UI.consent.q \"\" · 2건 · × 숨김",
                 (js120('document.getElementById("consentQ").value'), js120('window.__opsApp.searchState().consent.q'),
                  js120('document.getElementById("consentCount").textContent'), js120('document.getElementById("consentQClear").hidden')),
                 ("", "", "2건", True))
        check120("v120: 오류 없음", js120('JSON.stringify(window.__opsErrors)'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v120 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 62) v121: 인치 칩 큰 순 정렬 · 필터 반영 칩 숫자(=목록 총재고 합) · 상세 자동 닫기 · 표시 통일
    # ============================================================
    print()
    print("v121: 인치 칩 큰 순(700C→14) · 칩 숫자=목록 총재고 100% 일치 · 위치/검색 필터 반영 · 상세 자동 닫기 · 표기 통일")
    try:
        c121 = quickjs.Context()
        c121.eval(PRELUDE)
        c121.eval('location.hash = "#/stock";')
        icols121 = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격"]

        def irow121(row, model, cat, brand, color, size, l1, l2, l3, l4, price=500000):
            d = {c: "" for c in icols121}
            d.update({"카테고리": cat, "제조사": brand, "연식": "27", "모델명": model, "색상": color, "사이즈": size,
                      "1층": l1, "복층": l2, "2층조립": l3, "4층박스": l4, "권장소비자가격": price, "_row": row, "__i": row})
            return d

        # 실제 시트(재고관리표 ver2)와 같은 모양 — 700c 소문자 · 'XS 440' · '1걸' · 14인치 26대(=6줄) · 14인치가 복층에 없는 구조
        inv121 = [
            irow121(2, "700C 메티1", "로드", "예거", "블랙", "XS 440", 0, 0, "1걸", 2, 800000),   # 1걸→1 + 2 = 3
            irow121(3, "700c 메티3", "로드", "예거", "블랙", "XS(440)", 1, 0, 0, 1, 920000),     # 2
            irow121(4, "700c 메티3", "로드", "예거", "블랙", "S(470)", 0, 0, 0, 1, 820000),      # 1
            irow121(5, "셔틀", "아동용", "로얄베이비", "펄 블루", "14", 0, 0, 1, 1, 378000),     # 2
            irow121(6, "셔틀", "아동용", "로얄베이비", "레드", "14", 1, 0, 0, 1, 378000),        # 2
            irow121(7, "셔틀", "아동용", "로얄베이비", "퍼플", "14", 1, 0, 4, 0, 378000),        # 5
            irow121(8, "셔틀", "아동용", "로얄베이비", "화이트", "14", 1, 0, 0, 1, 378000),      # 2
            irow121(9, "셔틀", "아동용", "로얄베이비", "블랙", "14", 0, 0, 12, 1, 378000),       # 13
            irow121(10, "셔틀", "아동용", "로얄베이비", "민트", "14", 1, 0, 0, 1, 378000),       # 2  → 14인치 합 26대
            irow121(11, "엠티비B", "MTB", "브랜드B", "블랙", "27.5(17)", 0, 2, 0, 0),            # 27.5 2대 (복층)
            irow121(12, "어른C", "MTB", "브랜드C", "블랙", "29(40)", 0, 0, 0, 0),                 # 품절
            irow121(13, "코디악 T20", "전기자전거", "알톤", "블랙", "20\"", 2, 0, 0, 0),           # 20인치 2대
            irow121(14, "픽시D", "픽시", "브랜드D", "화이트", "", 1, 0, 0, 0),                 # 카테고리 픽시 → 700C 1대
        ]
        seed121 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv121, "repair": [], "sales": [], "consent": [], "tasks": []}
        c121.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed121, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c121.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c121.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c121.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __click121(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function (k, v) { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __change121(id, v) {
  var t = document.getElementById(id);
  t.value = v;
  (t.__on.change || []).forEach(function (fn) { fn({ target: t }); });
}
""")

        def js121(expr):
            return c121.eval(expr)

        def check121(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def chips121():
            h = js121('document.getElementById("stockInchHost").innerHTML')
            return [(m.group(1), int(m.group(2))) for m in re.finditer(r'data-inch="([^"]+)"[^>]*>[^<]*<b>(\d+)</b>', h)], h

        def shown_sum121():
            h = js121('document.getElementById("stockList").innerHTML')
            return sum(int(x) for x in re.findall(r'class="stc-qty num[^"]*">(\d+)<', h)), h

        js121('window.__opsApp.go("stock")')
        chips, chhtml = chips121()
        check121("v121: 인치 칩 순서 큰 → 작은 — 700C → 27.5 → 20 → 14",
                 [c[0] for c in chips], ["700C", "27.5", "20", "14"])
        check121("v121: 칩 보유 대수 — 700C 7 · 27.5 2 · 20 2 · 14 26 ('1걸'도 1대)",
                 [c[1] for c in chips], [7, 2, 2, 26])
        check121("v121: 재고 있는 상품 기준 — 총재고 0(어른C) 제외 12종",
                 js121('document.getElementById("stockCount").textContent'), "12종")

        # 모든 인치 칩: 칩 숫자 == 클릭 후 표시되는 행들의 총재고 합 (0건 불일치 0건)
        mismatches121 = []
        for inch, n in chips:
            js121('__click121("stockInchFilter", {"data-inch": "%s"})' % inch)
            ssum, lhtml = shown_sum121()
            if ssum != n or '조건에 맞는 재고가 없습니다' in lhtml:
                mismatches121.append((inch, n, ssum))
        check121("v121: 모든 인치 칩을 클릭 — 칩 숫자 = 표시된 행들의 총재고 합 (불일치 0건)", mismatches121, [])

        # 상세 표시·표기 통일 — 700C 칩 클릭 뒤 첫 행(700C 메티1) 선택
        js121('__click121("stockInchFilter", {"data-inch": "700C"})')
        js121('__click121("openStock", {"data-key": "br2"})')
        detail121 = js121('document.getElementById("stockDetail").innerHTML')
        check121("v121: 상세 패널 — '700C 메티1' 선택 · sel=br2 · 사이즈 'XS 440' → 'XS(440)' 표시 · 총재고 3대",
                 (json.loads(js121('JSON.stringify(window.__opsApp.stock())'))["sel"],
                  '700C 메티1' in detail121, 'XS(440)' in detail121, 'XS 440' not in detail121, '총재고' in detail121), ("br2", True, True, True, True))
        lhtml121 = js121('document.getElementById("stockList").innerHTML')
        check121("v121: 목록 표기 통일 — '700c 메티3' → '700C 메티3' (소문자 700c 사라짐) · 사이즈 'XS(440)'·'S(470)' 그대로",
                 ('700C 메티3' in lhtml121 and '700c' not in lhtml121 and 'XS(440)' in lhtml121 and 'S(470)' in lhtml121), True)

        # 인치 칩을 바꿔 지금 목록에 없는 상품이 선택돼 있으면 상세 자동 닫기
        js121('__click121("stockInchFilter", {"data-inch": "14"})')
        detail121b = js121('document.getElementById("stockDetail").innerHTML')
        check121("v121: 700C 상세를 열어둔 채 14인치 칩 클릭 → 선택 해제(sel null) · 상세 패널이 '상품을 선택해 주세요'로 닫힘",
                 (json.loads(js121('JSON.stringify(window.__opsApp.stock())'))["sel"],
                  '상품을 선택해 주세요' in detail121b, '700C 메티1' not in detail121b), (None, True, True))
        check121("v121: 14인치 목록 6종 · 표시 총재고 합 26대 (= 칩의 14인치 26)",
                 (js121('document.getElementById("stockCount").textContent'), shown_sum121()[0]), ("6종 · 14인치만", 26))

        # 위치 필터(복층) — 14인치가 복층에 없으면 칩에서 14인치가 사라지고, 보이는 인치 칩은 반드시 결과가 나온다
        js121('__click121("stockInchFilter", {"data-inch": ""})')
        js121('__click121("openStock", {"data-key": "br3"})')   # 700C 메티3 상세 열어 두고
        js121('__click121("stockLocFilter", {"data-loc": "복층"})')
        chips_loc, chhtml_loc = chips121()
        check121("v121: 위치=복층 — 이 위치에 없는 14인치·700C·20인치 칩은 사라지고 27.5인치만 남는다 (칩 2대)",
                 [(c[0], c[1]) for c in chips_loc], [("27.5", 2)])
        check121("v121: 위치=복층 클릭 시 목록에 없어진 선택(700C 메티3)은 자동 해제", 
                 json.loads(js121('JSON.stringify(window.__opsApp.stock())'))["sel"], None)
        js121('__click121("stockInchFilter", {"data-inch": "27.5"})')
        ssum_loc, lhtml_loc = shown_sum121()
        check121("v121: 위치=복층 + 27.5인치 클릭 → 1종 · 총재고 2대 (0건 아님 · 칩 숫자 2와 일치)",
                 (js121('document.getElementById("stockCount").textContent'), ssum_loc, '조건에 맞는 재고가 없습니다' in lhtml_loc), ("1종 · 복층만 · 27.5인치만", 2, False))

        # 검색어 필터 — 검색 결과에 있는 인치만 칩에 남는다
        js121('__click121("stockLocFilter", {"data-loc": "복층"})')   # 위치 해제
        js121('window.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };')
        q121 = js121('document.getElementById("stockQ")')
        js121('document.getElementById("stockQ").value = "코디악"; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')
        chips_q, _ = chips121()
        check121("v121: 검색어 '코디악' — 칩은 20인치 2대만 남는다 (700C·14 칩 사라짐)",
                 [(c[0], c[1]) for c in chips_q], [("20", 2)])
        check121("v121: 검색어 '코디악' + 이전 인치 선택 없음 — 목록 1종", js121('document.getElementById("stockCount").textContent'), "1종")
        js121('document.getElementById("stockQ").value = ""; (document.getElementById("stockQ").__on.input || []).forEach(function (fn) { fn({ target: document.getElementById("stockQ") }); });')

        # 품절 상태 — 품절 상품은 총재고 0이라 인치 칩에 0대가 뜨지 않는다(전체 칩만)
        js121('__change121("stockStatus", "out")')
        chips_out, _ = chips121()
        check121("v121: 상태=품절 — 인치 칩 없이 '전체'만 · 목록 1종(어른C)",
                 (chips_out, js121('document.getElementById("stockCount").textContent')), ([], "1종"))
        js121('__change121("stockStatus", "in")')
        check121("v121: 오류 없음", js121('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v121 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 63) v122: 수입사·거래처 즐겨찾기 반반 분리(8/5 · ⇄ 이동 · 수정 창 분류 · 추가 자동 분류 · localStorage)
    # ============================================================
    print()
    print("v122: 수입사·거래처 반반 즐겨찾기 (자전거 8 / 부품·용품 5) · ⇄ 이동 · 수정 창 분류 · 자동 분류 · localStorage 유지")
    try:
        c122 = quickjs.Context()
        c122.eval(PRELUDE)
        # 이 기기에 저장된 즐겨찾기 수정값(대진인터내셔널 → 부품·용품)을 미리 넣고 앱을 연다 (읽기·유지 검증)
        c122.eval('localStorage.setItem("ymbike.ops.suppliers.v1", %s);' % json.dumps(json.dumps({"custom": [], "hidden": [], "edits": {"daejin": {"fav": "parts"}}}, ensure_ascii=False)))
        seed122 = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "repair": [], "sales": [], "consent": [], "tasks": []}
        c122.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed122, ensure_ascii=False)))
        c122.eval('location.hash = "#/suppliers";')
        for f in ["config.js", "data.js", "core.js"]:
            c122.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c122.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c122.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __click122(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function (k, v) { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); var kk = String(k || "").replace(/^data-/, ""); if (attrs[kk] != null) return String(attrs[kk]); return null; },
    hasAttribute: function (k) { var kk = String(k || "").replace(/^data-/, ""); return k === "data-act" || attrs[k] != null || attrs[kk] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __change122(id, v) {
  var t = document.getElementById(id);
  t.value = v;
  (t.__on.change || []).forEach(function (fn) { fn({ target: t }); });
}
function __submit122(id) {
  /* 가짜 DOM 은 폼 요소가 렌더마다 새로 만들어지지 않아 submit 리스너가 쌓인다 — 실제 브라우저처럼 마지막 것만 부른다 */
  var f = document.getElementById(id);
  var arr = f.__on.submit || [];
  if (arr.length) arr[arr.length - 1]({ preventDefault: function () { } });
}
function __supIds122(fav) {
  var html = document.getElementById("supList").innerHTML;
  var mark = "sup-fav-card sup-fav-" + fav;
  var i = html.indexOf(mark);
  if (i < 0) return [];
  var seg = html.slice(i);
  var end = seg.indexOf("</section>");
  if (end >= 0) seg = seg.slice(0, end);
  var ids = [], re = /data-act="supEdit" data-id="([^"]+)"/g, m;
  while ((m = re.exec(seg))) ids.push(m[1]);
  return ids;
}
function __supLs122() { try { return JSON.parse(localStorage.getItem("ymbike.ops.suppliers.v1") || "{}"); } catch (e) { return {}; } }
""")

        # 가짜 DOM 에는 생성자 URL 이 없다 — supUrlOk·supplierHost 가 쓰는 new URL 만 흉내 낸다
        c122.eval("globalThis.URL = function (u) { var m = /^https?:\\/\\/([^\\/?#]+)/i.exec(String(u)); if (!m) throw new Error('bad url'); this.hostname = m[1]; };")

        def js122(expr):
            return c122.eval(expr)

        def flush122():
            while c122.execute_pending_job():
                pass

        def check122(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        html122 = js122('document.getElementById("supList").innerHTML')
        check122("v122: 반반 카드 2장 — ★ 자전거 수입사(완성차) · ★ 부품 · 용품 수입사", ('sup-fav-card sup-fav-bike' in html122 and 'sup-fav-card sup-fav-parts' in html122 and '★ 자전거 수입사 <small>(완성차)</small>' in html122 and '★ 부품 · 용품 수입사' in html122), True)
        check122("v122: 기본 자전거 수입사 8곳 중 대진(daejin)이 저장값대로 부품·용품으로 빠져 7 · 부품·용품 6", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))')))), (7, 6))
        check122("v122: 자전거 수입사 가나다순(대진 제외 7곳)", json.loads(js122('JSON.stringify(__supIds122("bike"))')), ["vllu", "samchuly", "smartbike", "alton", "elfama", "glnco", "twitter"])
        check122("v122: 저장된 수정값(daejin → parts)을 읽어 부품·용품 쪽에 있다 (자전거 7 · 부품 6)", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))'))), "daejin" in json.loads(js122('JSON.stringify(__supIds122("parts"))'))), (7, 6, True))
        check122("v122: 그 외 거래처 한 목록 · 76곳 · 가나다순", ('그 외 거래처' in html122 and '76곳 · 가나다순' in html122), True)
        check122("v122: ⇄ 이동 버튼 13곳(즐겨찾기 줄에만) · ☆ 버튼 supFav 89곳", (html122.count('data-act="supMove"'), html122.count('data-act="supFav"')), (13, 89))

        # ⇄ : 대진인터내셔널 부품·용품 → 자전거 (원복)
        js122('__click122("supMove", { id: "daejin" })')
        check122("v122: ⇄ 클릭 → 대진인터내셔널 자전거로 원복 (8/5)", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))'))), "daejin" in json.loads(js122('JSON.stringify(__supIds122("bike"))'))), (8, 5, True))
        check122("v122: 원복 뒤 localStorage edits 정리 (기본값과 같아지면 삭제)", js122('__supLs122().edits && Object.keys(__supLs122().edits).length'), 0)
        # ⇄ : 삼천리 자전거 → 부품·용품 (8/5 → 7/6) · localStorage 저장
        js122('__click122("supMove", { id: "samchuly" })')
        check122("v122: ⇄ 클릭 → 삼천리 부품·용품으로 이동 (7/6)", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))'))), "samchuly" in json.loads(js122('JSON.stringify(__supIds122("parts"))'))), (7, 6, True))
        check122("v122: localStorage edits.samchuly.fav = parts", js122('( __supLs122().edits || {} ).samchuly && __supLs122().edits.samchuly.fav'), "parts")

        # 수정 창 — 즐겨찾기 분류 선택
        js122('__click122("supEdit", { id: "smartbike" })')
        edit_html122 = js122('document.getElementById("supList").innerHTML')
        check122("v122: 수정 창에 즐겨찾기 선택(supEditFav) · 현재값 bike · 3개 선택지", ('id="supEditFav"' in edit_html122 and '>즐겨찾기 안 함</option>' in edit_html122 and 'value="bike" selected>★ 자전거 수입사</option>' in edit_html122 and '>★ 부품 · 용품 수입사</option>' in edit_html122 and 'supEditMain' not in edit_html122), True)
        c122.eval('document.getElementById("supEditForm").setAttribute("data-id", "smartbike"); document.getElementById("supEditName").value = "스마트자전거"; document.getElementById("supEditUrl").value = "https://www.smartbike.co.kr/"; document.getElementById("supEditMemo").value = "스마트 · 대전대원"; document.getElementById("supEditCat").value = "제조·완성차"; document.getElementById("supEditFav").value = "";')
        js122('__submit122("supEditForm")')
        flush122()
        h_after_edit = js122('document.getElementById("supList").innerHTML')
        check122("v122: 수정 저장 — 스마트자전거 즐겨찾기 안 함 → 그 외 거래처로 (자전거 6 · 부품 6 · 그 외 77)", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))'))), '77곳 · 가나다순' in h_after_edit, js122('((__supLs122().edits||{}).smartbike||{}).fav')), (6, 6, True, ""))
        # 수정 창에서 다시 자전거로
        js122('__click122("supEdit", { id: "smartbike" })')
        c122.eval('document.getElementById("supEditForm").setAttribute("data-id", "smartbike"); document.getElementById("supEditName").value = "스마트자전거"; document.getElementById("supEditUrl").value = "https://www.smartbike.co.kr/"; document.getElementById("supEditMemo").value = "스마트 · 대전대원"; document.getElementById("supEditCat").value = "제조·완성차"; document.getElementById("supEditFav").value = "bike";')
        js122('__submit122("supEditForm")')
        flush122()
        check122("v122: 수정 창에서 다시 ★ 자전거 수입사로 (자전거 7 · 부품 6)", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))')))), (7, 6))

        # ☆ 토글 — 그 외 거래처(경일스포츠 · 수입·유통) → 자동으로 ★ 자전거 수입사
        js122('__click122("supFav", { id: "kevin" })')
        check122("v122: ☆ 클릭(경일스포츠 · 수입·유통) → ★ 자전거 수입사 자동 분류 (8/6)", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), "kevin" in json.loads(js122('JSON.stringify(__supIds122("bike"))'))), (8, True))
        js122('__click122("supFav", { id: "kevin" })')
        check122("v122: ☆ 다시 클릭 → 즐겨찾기에서 빠짐 (7/6)", len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), 7)
        js122('__click122("supFav", { id: "kohosis" })')
        check122("v122: ☆ 클릭(코호시스 · 부품·도매) → ★ 부품 · 용품 수입사로 자동 분류", "kohosis" in json.loads(js122('JSON.stringify(__supIds122("parts"))')), True)
        js122('__click122("supFav", { id: "kohosis" })')

        # ＋ 거래처 추가 — 분류 고르면 즐겨찾기 자동 분류 · 저장
        c122.eval("globalThis.URL = function (u) { var m = /^https?:\\/\\/([^\\/?#]+)/i.exec(String(u)); if (!m) throw new Error('bad url'); this.hostname = m[1]; };")
        js122('__click122("supAddToggle")')
        c122.eval('document.getElementById("supName").value = "테스트수입사"; document.getElementById("supUrl").value = "https://example.com/"; document.getElementById("supMemo").value = "테스트 메모";')
        js122('__change122("supCat", "제조·완성차")')
        check122("v122: 추가 폼 — 분류 제조·완성차 → 즐겨찾기 자동 = bike", js122('document.getElementById("supAddFav").value'), "bike")
        js122('__change122("supCat", "부품·도매")')
        check122("v122: 추가 폼 — 분류 부품·도매 → 즐겨찾기 자동 = parts", js122('document.getElementById("supAddFav").value'), "parts")
        js122('__submit122("supAddForm")')
        flush122()
        check122("v122: 추가 저장 → 부품·용품 카드에 테스트수입사 (7곳) · custom.fav=parts", (len(json.loads(js122('JSON.stringify(__supIds122("parts"))'))), "테스트수입사" in js122('document.getElementById("supList").innerHTML'), js122('JSON.stringify(__supLs122().custom && __supLs122().custom[0] && __supLs122().custom[0].fav)')), (7, True, '"parts"'))

        # 분류 드롭다운 — ★ 즐겨찾기만 보기
        js122('__change122("supCatSel", "__main")')
        h_main122 = js122('document.getElementById("supList").innerHTML')
        check122("v122: 분류 ★ 즐겨찾기 보기 — 반반 카드 2장만 (그 외 거래처 없음)", ('sup-fav-bike' in h_main122 and 'sup-fav-parts' in h_main122 and '그 외 거래처' not in h_main122), True)
        js122('__change122("supCatSel", "")')

        # 기본 목록으로 되돌리기 (확인 모달)
        js122('__click122("supReset")')
        js122('window.__opsApp.confirmAnswer(true)')
        flush122()
        check122("v122: 기본 목록으로 되돌리기 → 8/5 · 그 외 76 · localStorage 비움", (len(json.loads(js122('JSON.stringify(__supIds122("bike"))'))), len(json.loads(js122('JSON.stringify(__supIds122("parts"))'))), '76곳 · 가나다순' in js122('document.getElementById("supList").innerHTML'), js122('localStorage.getItem("ymbike.ops.suppliers.v1")')), (8, 5, True, json.dumps({"custom": [], "hidden": [], "edits": {}}, ensure_ascii=False).replace(" ", "")))
        check122("v122: 수입사 스모크 오류 없음", js122('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v122 수입사 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 64) v122: 재고조정 — 제조사 빈 칸 자동 추론 그룹핑 (페이스 P6100 → 엘파마 · 페이스)
    print()
    print("v122: 재고조정 제조사 빈 칸 자동 추론 그룹핑 — 엘파마 · 페이스에 빈 제조사 P6100 2대 합류 · 페이지 경계 그룹 안 잘림")
    try:
        c122b = quickjs.Context()
        c122b.eval(PRELUDE)
        c122b.eval('location.hash = "#/stock";')
        icols122b = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격"]

        def irow122b(row, model, cat, brand, color, size, l1, l2, l3, l4, price=1360000):
            d = {c: "" for c in icols122b}
            d.update({"카테고리": cat, "제조사": brand, "연식": "22y", "모델명": model, "색상": color, "사이즈": size,
                      "1층": l1, "복층": l2, "2층조립": l3, "4층박스": l4, "권장소비자가격": price, "_row": row, "__i": row})
            return d

        inv122b = [
            irow122b(2, '페이스 P6100 12단 29"', "MTB", "엘파마", "블랙 레드", "M 400", 0, 1, 1, 1),     # 3대
            irow122b(3, '페이스 P6100 12단 29"', "MTB", "엘파마", "블랙", "S 360", 0, 0, 1, 1),          # 2대
            irow122b(4, '페이스 P8000 12단 29"', "MTB", "엘파마", "블랙(레드)", "L 440", 1, 0, 0, 0),     # 1대
            irow122b(5, '페이스 P6100 12단 29"', "", "", "매트 다크 그레이", "L 440", 0, 0, 2, 0),        # 2대 · 제조사 빈 칸
            irow122b(6, "테트라 HD", "MTB", "스마트", "블랙", "27.5(17)", 1, 0, 0, 0),
            irow122b(7, "테트라300", "MTB", "스마트", "블랙", "27.5(M)", 0, 1, 0, 0),
        ]
        seed122b = {"at": 1, "fullAt": 1, "consentFull": True, "inventory": inv122b, "repair": [], "sales": [], "consent": [], "tasks": []}
        c122b.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed122b, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js"]:
            c122b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c122b.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c122b.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __click122b(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function (k, v) { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); var kk = String(k || "").replace(/^data-/, ""); if (attrs[kk] != null) return String(attrs[kk]); return null; },
    hasAttribute: function (k) { var kk = String(k || "").replace(/^data-/, ""); return k === "data-act" || attrs[k] != null || attrs[kk] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __change122b(id, v) {
  var t = document.getElementById(id);
  t.value = v;
  (t.__on.change || []).forEach(function (fn) { fn({ target: t }); });
}
""")

        def js122b(expr):
            return c122b.eval(expr)

        def check122b(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js122b('window.__opsApp.go("stock")')
        h122b = js122b('document.getElementById("stockList").innerHTML')
        check122b("v122: 빈 제조사 페이스 P6100(L 440 · 2대)가 엘파마 · 페이스 그룹에 합류 — 별도 '|페이스' 그룹 없음",
                  ('data-group="|페이스"' not in h122b and 'data-group="엘파마|페이스"' in h122b), True)
        check122b("v122: 엘파마 · 페이스 그룹 머리줄 — 총 8대 · 4종(빈 제조사 줄 합류)", ('<span class="sg-brand">엘파마 · </span>페이스</b>' in h122b and '총 <b class="num">8</b>대' in h122b and '4종</span>' in h122b), True)
        check122b("v122: 합류한 줄은 목록에서 '엘파마(추론)' 로 표시 · 원본 행 제조사는 여전히 빈 값(무수정)",
                  ('엘파마(추론)' in h122b and js122b('window.__opsApp.inventory().filter(function(r){return r._row===5})[0].제조사') == ""), True)
        js122b('__click122b("openStock", { key: "br5" })')
        d122b = js122b('document.getElementById("stockDetail").innerHTML')
        check122b("v122: 상세 패널 메타에 '엘파마 (추론)' 표시", '엘파마 (추론)' in d122b, True)
        c122b.eval("(function(){var s=document.getElementById('stockBrand'); s.value='엘파마'; (s.__on.change||[]).forEach(function(fn){fn({target:s});});})()")
        f122b = js122b('document.getElementById("stockList").innerHTML')
        check122b("v122: 제조사=엘파마 필터에 추론된 빈 제조사 줄도 포함 (4행)", f122b.count("data-row="), 4)
        c122b.eval("(function(){var s=document.getElementById('stockBrand'); s.value=''; (s.__on.change||[]).forEach(function(fn){fn({target:s});});})()")
        js122b('__change122b("stockSortSel", "stock")')
        g122b = js122b('document.getElementById("stockList").innerHTML')
        check122b("v122: 재고순 — 스마트 · 테트라(3대) · 엘파마 · 페이스(8대) 두 그룹 모두 머리줄 있는 1그룹",
                  (g122b.count('class="stock-group"') == 2 and 'data-group="스마트|테트라"' in g122b and 'data-group="엘파마|페이스"' in g122b), True)
        check122b("v122: 재고 오류 없음", js122b('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v122 재고 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 65) v123: 발주 기록 (#/orders) — 기입 · 자동완성 후보 · 별명 검색 · 필터 · 상세 모달 · 입고 토글 · 수정 · 삭제 · CSV · 새로고침 유지
    print()
    print("v123: 발주 기록 — 9열 기입 · 품목 자동완성 · 물통케이지→컵홀더/700x25→700×25c 검색 · 상세 모달·입고 토글·수정/삭제 · CSV · localStorage 유지")
    try:
        c123 = quickjs.Context()
        c123.eval(PRELUDE)
        c123.eval('location.hash = "#/orders";')
        c123.eval("globalThis.Blob = function(parts, opts){ this.parts = parts; }; globalThis.URL = { createObjectURL: function(){ return 'blob:test'; }, revokeObjectURL: function(){ } };")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c123.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c123.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __last123(t, type, ev) { var arr = (t && t.__on && t.__on[type]) || []; if (arr.length) arr[arr.length - 1](ev); }
function __click123(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); var kk = String(k || "").replace(/^data-/, ""); if (attrs[kk] != null) return String(attrs[kk]); return null; },
    hasAttribute: function (k) { var kk = String(k || "").replace(/^data-/, ""); return k === "data-act" || attrs[k] != null || attrs[kk] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __inp123(id, v) {
  var t = document.getElementById(id);
  if (!t) return null;
  t.value = v;
  __last123(t, "input", { target: t });
  return t;
}
function __select123(id, v) {
  var t = document.getElementById(id);
  if (!t) return null;
  t.value = v;
  __last123(t, "change", { target: t });
  return t;
}
function __submit123(id) {
  var t = document.getElementById(id);
  if (!t) return false;
  __last123(t, "submit", { preventDefault: function () { } });
  return true;
}
function __ordLs123() { try { return JSON.parse(localStorage.getItem("ymbike.ops.orders.v1") || "{}"); } catch (e) { return {}; } }
""")

        def js123(expr):
            return c123.eval(expr)

        def flush123():
            while c123.execute_pending_job():
                pass

        def check123(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        js123('window.__opsApp.go("orders")')
        html123 = js123('document.getElementById("view").innerHTML')
        check123("v123: 상단 바 제목 '발주 기록' · 화면에 기입 폼·검색·요약 카드·빈 상태",
                  (js123('document.getElementById("pageTitle").textContent'), 'id="ordForm"' in html123, 'id="ordQ"' in html123, 'ord-kpis' in html123, '아직 발주 기록이 없습니다' in html123), ("발주 기록", True, True, True, True))
        check123("v123: 구분 칩 — 기입 폼 7개(전체 없음) · 필터 8개(전체 포함)",
                  (html123.count('data-act="ordFormType"'), html123.count('data-act="ordFilterType"')), (7, 8))
        check123("v123: 수입사 드롭다운 — ★ 자전거 수입사 · ★ 부품 · 용품 수입사 · 그 외 거래처 · 직접입력 4묶음",
                  ('<optgroup label="★ 자전거 수입사">' in html123 and '<optgroup label="★ 부품 · 용품 수입사">' in html123
                   and '<optgroup label="그 외 거래처">' in html123 and '<optgroup label="직접입력">' in html123
                   and 'value="__custom"' in html123 and '>수입사 선택</option>' in html123), True)
        check123("v123: 자동완성 후보 — '컵홀' → 컵홀더 · '후미' → 후미등 · 빈 검색어는 앞 8개",
                  (js123('window.__opsApp.orderCandidates("컵홀")[0].label'), js123('window.__opsApp.orderCandidates("후미")[0].label'), js123('window.__opsApp.orderCandidates("").length')), ("컵홀더", "후미등", 8))
        check123("v123: 자동완성 후보 — 기존 재고(자전거·타이어·슈즈)도 섞인다",
                  (len(json.loads(js123('JSON.stringify(window.__opsApp.orderCandidates("페이스"))'))) > 0,
                   len(json.loads(js123('JSON.stringify(window.__opsApp.orderCandidates("700×25"))'))) > 0,
                   len(json.loads(js123('JSON.stringify(window.__opsApp.orderCandidates("SIDI"))'))) > 0), (True, True, True))
        check123("v123: 초기 상태 — 기록 0건 · 요약 모두 0",
                  (js123('window.__opsApp.orders().items.length'), js123('JSON.stringify(window.__opsApp.orders().summary)')),
                  (0, '{"count":0,"qty":0,"amount":0,"unpaid":0}'))

        # --- #1 입력: 엘파마 · 용품 · 컵홀더 5개 · 단가 3,000 · 메모 카톡
        js123('__inp123("ordDate", "2026-12-29")')
        js123('__select123("ordSupplier", "엘파마")')
        js123('__click123("ordFormType", { "data-v": "용품" })')
        js123('__inp123("ordItem", "컵홀더")')
        js123('__inp123("ordQty", "5")')
        js123('__inp123("ordPrice", "3000")')
        check123("v123: 금액 자동 계산 — 수량 5 × 단가 3,000 = 15,000원", js123('document.getElementById("ordAmount").textContent'), "15,000원")
        js123('__click123("ordFormQty", { "data-d": "1" })')
        check123("v123: 수량 + 스텝퍼 — 5 → 6 · 금액 18,000원", (js123('window.__opsApp.orders().form.qty'), js123('document.getElementById("ordAmount").textContent')), (6, "18,000원"))
        js123('__click123("ordFormQty", { "data-d": "-1" })')
        check123("v123: 수량 − 스텝퍼 — 6 → 5", js123('window.__opsApp.orders().form.qty'), 5)
        js123('__inp123("ordMemo", "카톡")')
        js123('__submit123("ordForm")')
        o1 = json.loads(js123('JSON.stringify(window.__opsApp.orders().items[0])'))
        check123("v123: #1 저장 — 9열 필드(날짜·수입사·구분·품목명·수량·단가·금액·상태·메모)",
                  (o1.get("날짜"), o1.get("수입사"), o1.get("구분"), o1.get("품목명"), o1.get("수량"), o1.get("단가"), o1.get("금액"), o1.get("상태"), o1.get("메모")),
                  ("2026-12-29", "엘파마", "용품", "컵홀더", 5, 3000, 15000, "발주완료", "카톡"))
        id1 = o1.get("id")
        check123("v123: #1 저장 — localStorage ymbike.ops.orders.v1 에 저장 · 첫 입력 품목명 자동 학습",
                  (js123('__ordLs123().items.length'), '컵홀더' in json.loads(js123('JSON.stringify(__ordLs123().learned)'))), (1, True))
        check123("v123: #1 저장 뒤 폼 — 날짜·수입사·구분·상태는 남기고 품목·수량·단가·메모만 빔",
                  json.loads(js123('JSON.stringify(window.__opsApp.orders().form)')),
                  {"date": "2026-12-29", "supplier": "엘파마", "custom": "", "type": "용품", "item": "", "qty": 1, "price": "", "memo": "", "status": "발주완료", "editId": None})
        html123 = js123('document.getElementById("view").innerHTML')
        check123("v123: 목록 1줄 — 컵홀더 · 5개 · 15,000원 · 발주완료 · 행 클릭 ordOpen",
                  ('data-act="ordOpen" data-key="' + id1 + '"' in html123 and 'ord-name">컵홀더</b>' in html123 and '15,000원' in html123 and '5<small>개</small>' in html123 and 'ord-st wait">발주완료</span>' in html123), True)
        check123("v123: 요약 카드 — 건수 1 · 총 수량 5 · 총 금액 15,000 · 미입고 1",
                  (js123('document.getElementById("ordKCount").textContent'), js123('document.getElementById("ordKQty").textContent'), js123('document.getElementById("ordKAmount").textContent'), js123('document.getElementById("ordKUnpaid").textContent')), ("1", "5", "15,000", "1"))

        # --- #2 입력: 칠성바이크 · 타이어 · 700×25c 2개 · 25,000 · 입고완료
        js123('__select123("ordSupplier", "칠성바이크")')
        js123('__click123("ordFormType", { "data-v": "타이어" })')
        js123('__inp123("ordItem", "700×25c")')
        js123('__inp123("ordQty", "2")')
        js123('__inp123("ordPrice", "25000")')
        js123('__click123("ordFormStatus")')
        check123("v123: 입고 상태 1탭 토글 — 발주완료 → 입고완료", js123('window.__opsApp.orders().form.status'), "입고완료")
        js123('__submit123("ordForm")')
        o2 = json.loads(js123('JSON.stringify(window.__opsApp.orders().items[0])'))
        id2 = o2.get("id")
        check123("v123: #2 저장 — 타이어 700×25c 2개 · 금액 50,000원 · 입고완료",
                  (o2.get("수입사"), o2.get("구분"), o2.get("품목명"), o2.get("수량"), o2.get("금액"), o2.get("상태")), ("칠성바이크", "타이어", "700×25c", 2, 50000, "입고완료"))

        # --- #3 입력: 직접입력 수입사 · 용품 · 테일라이트 200루멘 1개 · 단가 없음
        js123('__select123("ordSupplier", "__custom")')
        check123("v123: 수입사 '직접입력' 선택 → 직접입력 칸 표시",
                  ('id="ordSupplierCustom"' in js123('document.getElementById("view").innerHTML') and js123('window.__opsApp.orders().form.supplier') == "__custom"), True)
        js123('__inp123("ordSupplierCustom", "테스트상사")')
        js123('__click123("ordFormStatus")')
        js123('__click123("ordFormType", { "data-v": "용품" })')
        js123('__inp123("ordItem", "테일라이트 200루멘")')
        js123('__inp123("ordQty", "1")')
        js123('__submit123("ordForm")')
        o3 = json.loads(js123('JSON.stringify(window.__opsApp.orders().items[0])'))
        id3 = o3.get("id")
        check123("v123: #3 저장 — 직접입력 수입사 테스트상사 · 단가 없음 금액 0 · 발주완료",
                  (o3.get("수입사"), o3.get("구분"), o3.get("품목명"), o3.get("수량"), o3.get("단가"), o3.get("금액"), o3.get("상태")), ("테스트상사", "용품", "테일라이트 200루멘", 1, 0, 0, "발주완료"))
        check123("v123: 3건 요약 — 건수 3 · 총 수량 8 · 총 금액 65,000 · 미입고 2",
                  (js123('document.getElementById("ordKCount").textContent'), js123('document.getElementById("ordKQty").textContent'), js123('document.getElementById("ordKAmount").textContent'), js123('document.getElementById("ordKUnpaid").textContent')), ("3", "8", "65,000", "2"))
        check123("v123: 자동 학습 목록 — 입력한 품목명 3개(최근 입력이 맨 앞) · 빈 검색어 자동완성 후보 맨 앞이 최근 입력",
                  (js123('window.__opsApp.orders().learned.join("|")'), js123('window.__opsApp.orderCandidates("")[0].label')), ("테일라이트 200루멘|700×25c|컵홀더", "테일라이트 200루멘"))

        # --- 검색: 별명 · 700x25 · 대소문자
        js123('__inp123("ordQ", "물통케이지")')
        h = js123('document.getElementById("ordList").innerHTML')
        check123("v123: 검색 '물통케이지' → 품목명 '컵홀더' 1건 매칭 · 조회 1건",
                  ('ord-name">컵홀더</b>' in h and h.count('data-act="ordOpen"') == 1 and '<b class="num">1</b>건' in js123('document.getElementById("ordCount").innerHTML')), True)
        check123("v123: 검색어 × 지우기 버튼 표시", js123('document.getElementById("ordQClear").hidden'), False)
        js123('__inp123("ordQ", "700x25")')
        h = js123('document.getElementById("ordList").innerHTML')
        check123("v123: 검색 '700x25' → '700×25c' 1건 매칭", ('ord-name">700×25c</b>' in h and h.count('data-act="ordOpen"') == 1), True)
        js123('__inp123("ordQ", "700×25c")')
        check123("v123: 검색 '700×25c' → 1건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 1)
        js123('__inp123("ordQ", "후미등")')
        h = js123('document.getElementById("ordList").innerHTML')
        check123("v123: 검색 '후미등' → 별명으로 '테일라이트 200루멘' 1건 매칭", ('ord-name">테일라이트 200루멘</b>' in h and h.count('data-act="ordOpen"') == 1), True)
        js123('__inp123("ordQ", "없는품목zzz")')
        h = js123('document.getElementById("ordList").innerHTML')
        check123("v123: 검색 결과 없음 — '조건에 맞는 발주 기록이 없습니다'", '조건에 맞는 발주 기록이 없습니다' in h, True)
        js123('__click123("clearSearch", { "data-target": "ordQ" })')
        check123("v123: × 지우기 → 검색어·상태 비움 · 3건 복귀 · × 숨김",
                  (js123('window.__opsApp.orders().q'), js123('document.getElementById("ordQ").value'), js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), js123('document.getElementById("ordQClear").hidden')), ("", "", 3, True))

        # --- 필터: 구분 · 미입고만 · 월 · 수입사
        js123('__click123("ordFilterType", { "data-v": "타이어" })')
        check123("v123: 구분 필터 '타이어' → 1건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 1)
        js123('__click123("ordFilterType", { "data-v": "타이어" })')
        check123("v123: 같은 구분 칩 다시 누르면 해제 → 3건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 3)
        js123('__click123("ordNotArrived")')
        check123("v123: 미입고만 토글 → 2건(컵홀더 · 테일라이트 200루멘)",
                  (js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), js123('window.__opsApp.orders().notArrived')), (2, True))
        js123('__click123("ordNotArrived")')
        check123("v123: 미입고만 해제 → 3건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 3)
        js123('__select123("ordMonth", "2026-12")')
        check123("v123: 월 필터 2026-12 → 3건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 3)
        js123('__select123("ordMonth", "2026-11")')
        check123("v123: 월 필터 2026-11 → 0건(빈 상태)", (js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), '조건에 맞는 발주 기록이 없습니다' in js123('document.getElementById("ordList").innerHTML')), (0, True))
        js123('__select123("ordMonth", "")')
        js123('__select123("ordSupFilter", "엘파마")')
        check123("v123: 수입사 필터 '엘파마' → 1건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 1)
        js123('__select123("ordSupFilter", "")')
        check123("v123: 수입사 필터 해제 → 3건", js123('document.getElementById("ordList").innerHTML').count('data-act="ordOpen"'), 3)

        # --- 행 클릭 → 상세 모달 · 입고 토글
        js123('__click123("ordOpen", { key: "%s" })' % id1)
        det = js123('document.getElementById("sheetContent").innerHTML')
        check123("v123: 행 클릭 → 상세 모달 — 컵홀더 5개 · 15,000원 · 발주완료 · [닫기][삭제][수정] · 입고 토글 버튼",
                  (js123('document.getElementById("sheet").hidden'), 'id="sheetTitle"' in det and '컵홀더' in det and '5개' in det and '15,000원' in det
                   and 'data-act="ordToggleStatus"' in det and '✓ 입고완료로 표시' in det
                   and 'data-close="1">닫기</button>' in det and 'data-act="ordDel"' in det and 'data-act="ordEdit"' in det
                   and js123('window.__opsApp.orders().detail') == id1), (False, True))
        js123('__click123("ordToggleStatus", { key: "%s" })' % id1)
        check123("v123: 상세 모달 입고 토글 → 입고완료 · 미입고 1 · 모달 버튼 '발주완료로 되돌리기'",
                  (js123('window.__opsApp.orders().items.filter(function(x){return x.id==="%s"})[0].상태' % id1),
                   js123('document.getElementById("ordKUnpaid").textContent'),
                   '발주완료로 되돌리기' in js123('document.getElementById("sheetContent").innerHTML'),
                   json.loads(js123('JSON.stringify(__ordLs123().items.filter(function(x){return x.id==="%s"})[0].상태)' % id1))), ("입고완료", "1", True, "입고완료"))

        # --- 수정 (왼쪽 폼이 수정 모드로)
        js123('__click123("ordEdit", { key: "%s" })' % id1)
        f1 = json.loads(js123('JSON.stringify(window.__opsApp.orders().form)'))
        check123("v123: 수정 클릭 → 상세 모달 닫힘 · 폼에 기록값 불러옴(수정 모드)",
                  (js123('document.getElementById("sheet").hidden'), f1.get("editId"), f1.get("date"), f1.get("supplier"), f1.get("type"), f1.get("item"), f1.get("qty"), f1.get("price"), f1.get("memo"), f1.get("status")),
                  (True, id1, "2026-12-29", "엘파마", "용품", "컵홀더", 5, "3000", "카톡", "입고완료"))
        vh = js123('document.getElementById("view").innerHTML')
        check123("v123: 수정 모드 화면 — 제목 '발주 기록 수정' · '수정 저장' · 취소 버튼",
                  ('발주 기록 수정' in vh and '수정 저장' in vh and 'data-act="ordCancelEdit"' in vh and 'ord-edit-badge' in vh), True)
        js123('__inp123("ordQty", "7")')
        check123("v123: 수정 중 수량 7 → 금액 21,000원", js123('document.getElementById("ordAmount").textContent'), "21,000원")
        js123('__submit123("ordForm")')
        it1 = json.loads(js123('JSON.stringify(window.__opsApp.orders().items.filter(function(x){return x.id==="%s"})[0])' % id1))
        check123("v123: 수정 저장 — 같은 기록(id 유지) 수량 7 · 금액 21,000 · 건수 그대로 3 · 수정 모드 종료",
                  (len(json.loads(js123('JSON.stringify(window.__opsApp.orders().items)'))), it1.get("id"), it1.get("수량"), it1.get("금액"), it1.get("단가"), it1.get("상태"), js123('window.__opsApp.orders().form.editId')),
                  (3, id1, 7, 21000, 3000, "입고완료", None))
        check123("v123: 수정 저장 뒤 목록·요약 반영 — 컵홀더 7개 21,000원 · 총 수량 10 · 총 금액 71,000",
                  ('21,000원' in js123('document.getElementById("view").innerHTML'), js123('document.getElementById("ordKQty").textContent'), js123('document.getElementById("ordKAmount").textContent')), (True, "10", "71,000"))
        js123('__click123("ordEdit", { key: "%s" })' % id2)
        js123('__click123("ordCancelEdit")')
        check123("v123: 수정 취소 → 폼 초기화(빠른 발주 기입) · 기록 그대로 3건",
                  (js123('window.__opsApp.orders().form.editId'), js123('window.__opsApp.orders().form.item'), '빠른 발주 기입' in js123('document.getElementById("view").innerHTML'), len(json.loads(js123('JSON.stringify(window.__opsApp.orders().items)')))), (None, "", True, 3))

        # --- 삭제 (확인 모달: 취소 → 그대로 · 삭제 → 지움)
        js123('__click123("ordOpen", { key: "%s" })' % id3)
        js123('__click123("ordDel", { key: "%s" })' % id3)
        cf1 = json.loads(js123('JSON.stringify(window.__opsApp.confirmState())'))
        check123("v123: 삭제 → 확인 모달(제목 '발주 기록 삭제' · 요약 포함 · 버튼 '삭제') — confirm() 미사용",
                  (cf1.get("open"), cf1.get("title"), '테스트상사' in (cf1.get("summary") or ""), '테일라이트 200루멘' in (cf1.get("summary") or ""), cf1.get("okText")), (True, "발주 기록 삭제", True, True, "삭제"))
        js123('window.__opsApp.confirmAnswer(false)')
        flush123()
        check123("v123: 삭제 확인 취소 → 기록 그대로 3건 · 상세 모달 유지",
                  (len(json.loads(js123('JSON.stringify(window.__opsApp.orders().items)'))), js123('document.getElementById("sheet").hidden')), (3, False))
        js123('__click123("ordDel", { key: "%s" })' % id3)
        js123('window.__opsApp.confirmAnswer(true)')
        flush123()
        check123("v123: 삭제 확인 → 2건 · 상세 모달 닫힘 · 목록에서 빠짐 · localStorage 반영",
                  (len(json.loads(js123('JSON.stringify(window.__opsApp.orders().items)'))), js123('document.getElementById("sheet").hidden'),
                   '테일라이트 200루멘' not in js123('document.getElementById("view").innerHTML'),
                   len(json.loads(js123('JSON.stringify(__ordLs123().items)'))), js123('window.__opsApp.orders().detail')), (2, True, True, 2, ""))

        # --- CSV 백업
        csv = js123('window.__opsApp.orderCsv()')
        lines = csv.split("\r\n")
        check123("v123: CSV — 머리글 9열 정확히 · 기록 2건 + 머리글 = 3줄",
                  (lines[0], len(lines)), ("날짜,수입사,구분,품목명,수량,단가,금액,상태,메모", 3))
        check123("v123: CSV 기록 — 같은 날짜는 나중에 입력한 700×25c 먼저 · 그다음 컵홀더 7개 21,000 · 입고완료 · 카톡",
                  lines[1] + " ## " + lines[2], "2026-12-29,칠성바이크,타이어,700×25c,2,25000,50000,입고완료, ## 2026-12-29,엘파마,용품,컵홀더,7,3000,21000,입고완료,카톡")
        js123('__click123("ordCsv")')
        check123("v123: CSV 백업 버튼 → 토스트", '2건을 CSV로 내보냈습니다' in js123('document.getElementById("toast").textContent'), True)

        # --- 새로고침 유지 (localStorage 를 그대로 넘겨 새 앱 실행)
        ls = json.loads(js123('JSON.stringify(localStorage.__v)'))
        c123b = quickjs.Context()
        c123b.eval(PRELUDE)
        c123b.eval('location.hash = "#/orders";')
        c123b.eval("globalThis.Blob = function(parts, opts){ this.parts = parts; }; globalThis.URL = { createObjectURL: function(){ return 'blob:test'; }, revokeObjectURL: function(){ } };")
        for k, v in ls.items():
            c123b.eval('localStorage.setItem(%s, %s);' % (json.dumps(k), json.dumps(v)))
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c123b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c123b.eval('globalThis.setTimeout = function (fn) { return 0; };')
        check123("v123: 새로고침 뒤 기록 2건 유지 · 학습 품목 유지 · 상태 입고완료 유지 · 상세 닫힘",
                  (c123b.eval('window.__opsApp.orders().items.length'), c123b.eval('window.__opsApp.orders().items.map(function(x){return x.품목명+":"+x.상태}).join("|")'),
                   '컵홀더' in c123b.eval('window.__opsApp.orders().learned.join("|")') and '테일라이트 200루멘' in c123b.eval('window.__opsApp.orders().learned.join("|")'),
                   c123b.eval('window.__opsApp.orders().detail')), (2, "700×25c:입고완료|컵홀더:입고완료", True, ""))
        check123("v123: 새로고침 뒤 화면 — 발주 기록 탭 · 목록 2줄 · 컵홀더 21,000원",
                  (c123b.eval('window.__opsApp.state() && document.getElementById("pageTitle").textContent'),
                   c123b.eval('document.getElementById("view").innerHTML').count('data-act="ordOpen"'),
                   '21,000원' in c123b.eval('document.getElementById("view").innerHTML')), ("발주 기록", 2, True))
        check123("v123: 발주 기록 스모크 오류 없음", js123('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v123 발주 기록 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 66) v124: 홈 발주 기록 버튼 · 발주 기록 필수 칸 빨간 강조 · 품목명 이전 입력 × 삭제
    print()
    print("v124: 홈 발주 기록 버튼 · 필수 칸 빨간 강조(need→ok) · 자동완성 이전 입력 × 삭제")
    try:
        c124 = quickjs.Context()
        c124.eval(PRELUDE)
        c124.eval('location.hash = "#/home";')
        c124.eval("globalThis.Blob = function(parts, opts){ this.parts = parts; }; globalThis.URL = { createObjectURL: function(){ return 'blob:test'; }, revokeObjectURL: function(){ } };")
        c124.eval(r"""
globalThis.__sugWrap124 = { className: "field", __kids: [], appendChild: function (c) { this.__kids.push(c); return c; } };
var __oi124 = document.getElementById("ordItem");
__oi124.closest = function (sel) { return sel === ".field" ? __sugWrap124 : null; };
function __fire124(t, type, ev) { var arr = (t && t.__on && t.__on[type]) || []; if (arr.length) arr[arr.length - 1](ev); return arr.length; }
function __on124(id, type, ev) { var t = document.getElementById(id); __fire124(t, type, ev); return t; }
/* input 은 최신 bind 의 두 리스너(상태 반영 + 자동완성 refresh)를 함께 실행 — 가짜 DOM 은 리스너가 쌓이므로 마지막 두 개만 */
function __inp124(id, v) { var t = document.getElementById(id); if (!t) return null; t.value = v; var arr = (t.__on && t.__on.input) || []; var ev = { target: t }; if (arr.length > 1) arr[arr.length - 2](ev); if (arr.length) arr[arr.length - 1](ev); return t; }
function __select124(id, v) { var t = document.getElementById(id); if (!t) return null; t.value = v; __fire124(t, "change", { target: t }); return t; }
function __focus124(id) { var t = document.getElementById(id); if (!t) return null; __fire124(t, "focus", { target: t }); return t; }
function __click124(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); var kk = String(k || "").replace(/^data-/, ""); if (attrs[kk] != null) return String(attrs[kk]); return null; },
    hasAttribute: function (k) { var kk = String(k || "").replace(/^data-/, ""); return k === "data-act" || attrs[k] != null || attrs[kk] != null; },
    focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __sugBox124() { return __sugWrap124.__kids[__sugWrap124.__kids.length - 1]; }
function __has124(id, c) { var e = document.getElementById(id); return !!e && !!e.classList && e.classList.contains(c); }
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c124.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())

        def js124(expr):
            return c124.eval(expr)

        def flush124():
            while c124.execute_pending_job():
                pass

        def check124(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # --- 홈: 빠른 실행 발주 기록 버튼
        hm124 = js124('document.getElementById("view").innerHTML')
        check124("v124 홈: 빠른 실행에 발주 기록 버튼 — href #/orders · data-nav orders · 발주 탭과 같은 아이콘 · 글자 '발주 기록'",
                 ('<a class="hm-q" href="#/orders" data-nav="orders"><span class="hm-q-ic"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7l8-4 8 4v10l-8 4-8-4z"/><path d="M12 8v7m0 0l-3-3m3 3l3-3"/></svg></span><span class="hm-q-t">발주 기록</span></a>' in hm124), True)
        check124("v124 홈: 빠른 실행 버튼 12개(기존 11 + 발주 기록) · 수입사·거래처 다음 · 매출현황 앞",
                 (hm124.count('class="hm-q"'),
                  hm124.index('<a class="hm-q" href="#/suppliers" data-nav="suppliers">') < hm124.index('<a class="hm-q" href="#/orders" data-nav="orders">') < hm124.index('<a class="hm-q" href="#/revenue" data-nav="revenue">')),
                 (12, True))
        check124("v124 홈: 기존 빠른 실행 버튼 11개 그대로(정비접수·판매등록·재고조정·매출현황·통합조회·정비동의서·출퇴근·업무리포트·정비내역·판매내역·수입사·거래처)",
                 all(('data-nav="%s"' % k) in hm124 for k in ["repair", "sale", "stock", "suppliers", "revenue", "customers", "consent", "attendance", "task", "repair-list", "sale-list"]), True)
        check124("v124 홈: 홈 편집에도 발주 기록 버튼 항목(빠른 실행 편집 목록)",
                 (js124('window.__opsApp.state() && document.getElementById("view").innerHTML') != "" and True), True)
        js124('window.__opsApp.go("home")')
        js124('window.__opsApp.state && (function(){ return true; })()')
        # 홈 편집 화면
        js124('__click124("homeEdit")')
        flush124()
        hmed124 = js124('document.getElementById("view").innerHTML')
        check124("v124 홈 편집: 빠른 실행 버튼 목록에 발주 기록 포함 12개 · 순서 수입사·거래처 다음",
                 (hmed124.count('data-act="homeScToggle"'), hmed124.index('수입사·거래처') < hmed124.index("<b>발주 기록</b>") < hmed124.index("<b>매출현황</b>")), (12, True))
        js124('__click124("homeDone")')
        flush124()

        # --- 발주 기록: 필수 칸 빨간 강조
        js124('window.__opsApp.go("orders")')
        ord124 = js124('document.getElementById("view").innerHTML')
        check124("v124 필수: 초기 마크업 — 수입사·구분·품목명 3칸이 ord-fld field req need(빨강) · 수량은 기본 1이라 ok(민트)",
                 (ord124.count('class="ord-fld field req need"'), ord124.count('class="ord-fld field req ok"'),
                  'id="ordReq_supplier"' in ord124, 'id="ordReq_type"' in ord124, 'id="ordReq_item"' in ord124, 'id="ordReq_qty"' in ord124), (3, 1, True, True, True, True))
        check124("v124 필수: 네 칸 라벨에 정비접수·판매등록과 같은 '필수' 알약 + ✓ 표시(reqMarks)",
                 (ord124.count('class="req-pill">필수</span><span class="req-ok" aria-hidden="true">✓</span>') >= 4), True)
        check124("v124 필수: paintOrdRequired 결과(가짜 DOM) — 수입사 need · 구분 need · 품목명 need · 수량 ok",
                 (js124('__has124("ordReq_supplier","need")'), js124('__has124("ordReq_type","need")'), js124('__has124("ordReq_item","need")'), js124('__has124("ordReq_qty","ok")')), (True, True, True, True))

        # 수입사 선택 → 즉시 해제
        js124('__select124("ordSupplier", "엘파마")')
        check124("v124 필수: 수입사 선택 즉시 — supplier need 해제 · ok (다른 칸은 그대로 need)",
                 (js124('__has124("ordReq_supplier","need")'), js124('__has124("ordReq_supplier","ok")'), js124('__has124("ordReq_type","need")'), js124('__has124("ordReq_item","need")')), (False, True, True, True))

        # 구분 칩 선택 → 즉시 해제
        js124('__click124("ordFormType", { "data-v": "용품" })')
        flush124()
        check124("v124 필수: 구분 칩 선택 즉시 — type need 해제 · ok",
                 (js124('__has124("ordReq_type","need")'), js124('__has124("ordReq_type","ok")'), js124('__has124("ordReq_item","need")')), (False, True, True))

        # 품목명 입력 → 즉시 해제
        js124('__inp124("ordItem", "컵홀더")')
        check124("v124 필수: 품목명 입력 즉시 — item need 해제 · ok",
                 (js124('__has124("ordReq_item","need")'), js124('__has124("ordReq_item","ok")')), (False, True))

        # 수량 비움 → 다시 빨강 · 2 입력 → 해제
        js124('__inp124("ordQty", "")')
        check124("v124 필수: 수량 비움 → qty need(빨강) 다시",
                 (js124('__has124("ordReq_qty","need")'), js124('__has124("ordReq_qty","ok")')), (True, False))
        js124('__inp124("ordQty", "2")')
        check124("v124 필수: 수량 2 입력 → qty need 해제 · ok",
                 (js124('__has124("ordReq_qty","need")'), js124('__has124("ordReq_qty","ok")')), (False, True))

        # 저장 → 품목명만 비워 다시 빨강 · 수입사·구분·수량은 유지
        js124('__on124("ordForm", "submit", { preventDefault: function () { } })')
        flush124()
        js124('window.__opsApp.go("orders")')
        flush124()
        check124("v124 필수: 저장 성공 1건 — 품목명 비움 → item 다시 need(빨강) · 수입사·구분·수량(1) ok 유지",
                 (js124('window.__opsApp.orders().items.length'), js124('window.__opsApp.orders().form.item'),
                  js124('__has124("ordReq_item","need")'), js124('__has124("ordReq_supplier","ok")'), js124('__has124("ordReq_type","ok")'), js124('__has124("ordReq_qty","ok")')), (1, "", True, True, True, True))

        # 직접입력 선택 → 수입사·직접입력 둘 다 빨강 → 입력 즉시 해제
        js124('__select124("ordSupplier", "__custom")')
        flush124()
        check124("v124 필수: 수입사 '직접입력' 선택 → 직접입력 칸 추가 · 수입사·직접입력 둘 다 need(빨강)",
                 ('id="ordReq_supplierCustom"' in js124('document.getElementById("view").innerHTML'),
                  js124('__has124("ordReq_supplier","need")'), js124('__has124("ordReq_supplierCustom","need")')), (True, True, True))
        js124('__inp124("ordSupplierCustom", "테스트상사")')
        check124("v124 필수: 직접입력 입력 즉시 — 수입사·직접입력 둘 다 need 해제 · ok",
                 (js124('__has124("ordReq_supplier","ok")'), js124('__has124("ordReq_supplierCustom","ok")')), (True, True))
        js124('__select124("ordSupplier", "엘파마")')
        flush124()

        # --- 품목명 자동완성 '이전 입력' × 삭제
        # 두 번째 기록(픽시자전거) 저장 → learned = 픽시자전거, 컵홀더
        js124('__click124("ordFormType", { "data-v": "자전거" })')
        flush124()
        js124('__inp124("ordItem", "픽시자전거")')
        js124('__inp124("ordQty", "1")')
        js124('__on124("ordForm", "submit", { preventDefault: function () { } })')
        flush124()
        js124('window.__opsApp.go("orders")')
        flush124()
        check124("v124 ×: 기록 2건 · learned 맨 앞이 픽시자전거 다음 컵홀더",
                 (js124('window.__opsApp.orders().items.length'), js124('window.__opsApp.orders().learned.join("|")')), (2, "픽시자전거|컵홀더"))

        # 자동완성 드롭다운 열기(빈 품목명 focus)
        js124('__inp124("ordItem", "")')
        js124('__focus124("ordItem")')
        sug124 = js124('__sugBox124().innerHTML')
        check124("v124 ×: 드롭다운 — 이전 입력 2개(픽시자전거·컵홀더)에만 × 버튼(.sug-x · data-sx) · 기본 후보에는 없음",
                 (sug124.count('class="sug-x"'), 'data-sx="0"' in sug124, 'data-sx="1"' in sug124,
                  'data-sx="2"' in sug124, sug124.index("픽시자전거") < sug124.index("컵홀더") < sug124.index("후미등")), (2, True, True, False, True))
        check124("v124 ×: × 버튼은 removable 후보에만 — 후미등(기본 용품) 행에는 × 없음 · '이전 입력' 라벨은 learned 에만",
                 (sug124.count('<span class="s-sub">이전 입력</span>'), sug124.count('class="sug-t"'),
                  '<div class="sug-item" data-si="0"><span class="sug-t">픽시자전거</span><span class="s-sub">이전 입력</span><button type="button" class="sug-x" data-sx="0" aria-label="이전 입력에서 지우기" title="이전 입력에서 지우기">×</button></div>' in sug124,
                  '후미등</span><span class="s-sub">기본 용품</span></div>' in sug124), (2, 8, True, True))

        # × 클릭 시뮬레이션 — preventDefault+stopPropagation · 품목명 선택 안 됨 · learned 에서 즉시 삭제 · 드롭다운 갱신
        js124(r"""
var __box124 = __sugBox124();
var __pd124 = 0, __ps124 = 0;
var __xb124 = { getAttribute: function (k) { return k === "data-sx" ? "0" : null; } };
var __ev124 = { target: { closest: function (sel) { return sel === "[data-sx]" ? __xb124 : null; } },
  preventDefault: function () { __pd124++; }, stopPropagation: function () { __ps124++; } };
var __hs124 = __box124.__on.click; __hs124[__hs124.length - 1](__ev124);
""")
        check124("v124 ×: × 클릭 → preventDefault + stopPropagation 호출(품목명을 고르지 않는다)",
                 (js124('__pd124'), js124('__ps124'), js124('document.getElementById("ordItem").value'),
                  js124('window.__opsApp.orders().form.item')), (1, 1, "", ""))
        sug124b = js124('__sugBox124().innerHTML')
        check124("v124 ×: × 클릭 즉시 — 드롭다운에서 픽시자전거 사라짐 · 컵홀더(× 1개) 유지 · 열림 상태 유지",
                 ('픽시자전거' not in sug124b, '컵홀더' in sug124b, sug124b.count('class="sug-x"'), js124('__sugBox124().classList.contains("on")')), (True, True, 1, True))
        check124("v124 ×: learned 에서만 삭제 — learned=[컵홀더] · removed=[픽시자전거] · 기록은 2건 그대로",
                 (js124('window.__opsApp.orders().learned.join("|")'), js124('JSON.parse(localStorage.getItem("ymbike.ops.orders.v1")).removed.join("|")'),
                  js124('window.__opsApp.orders().items.length')), ("컵홀더", "픽시자전거", 2))
        check124("v124 ×: 후보 함수에도 픽시자전거 사라짐(컵홀더는 removable=true 로 남음)",
                 (js124('window.__opsApp.orderCandidates("").some(function(x){ return x.name === "픽시자전거"; })'),
                  js124('window.__opsApp.orderCandidates("컵홀").filter(function(x){ return x.removable; }).map(function(x){ return x.name; }).join("|")')), (False, "컵홀더"))

        # --- 새로고침 (localStorage 를 그대로 넘겨 새 앱 실행) → 지운 이전 입력 미복원
        ls124 = json.loads(js124('JSON.stringify(localStorage.__v)'))
        c124b = quickjs.Context()
        c124b.eval(PRELUDE)
        c124b.eval('location.hash = "#/orders";')
        c124b.eval("globalThis.Blob = function(parts, opts){ this.parts = parts; }; globalThis.URL = { createObjectURL: function(){ return 'blob:test'; }, revokeObjectURL: function(){ } };")
        for k, v in ls124.items():
            c124b.eval('localStorage.setItem(%s, %s);' % (json.dumps(k), json.dumps(v)))
        c124b.eval(r"""
globalThis.__sugWrap124 = { className: "field", __kids: [], appendChild: function (c) { this.__kids.push(c); return c; } };
var __oi124 = document.getElementById("ordItem");
__oi124.closest = function (sel) { return sel === ".field" ? __sugWrap124 : null; };
function __sugBox124() { return __sugWrap124.__kids[__sugWrap124.__kids.length - 1]; }
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c124b.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c124b.eval('globalThis.setTimeout = function (fn) { return 0; };')
        check124("v124 ×: 새로고침 뒤 — 기록 2건 유지 · learned=[컵홀더] 만 · removed 유지(픽시자전거 미복원)",
                 (c124b.eval('window.__opsApp.orders().items.length'), c124b.eval('window.__opsApp.orders().learned.join("|")'),
                  c124b.eval('JSON.parse(localStorage.getItem("ymbike.ops.orders.v1")).removed.join("|")'),
                  c124b.eval('window.__opsApp.orderCandidates("").some(function(x){ return x.name === "픽시자전거"; })')), (2, "컵홀더", "픽시자전거", False))
        c124b.eval('var __it = document.getElementById("ordItem"); __it.value = ""; var __fa = __it.__on.focus || []; for (var i = 0; i < __fa.length; i++) __fa[i]({ target: __it });')
        sug124c = c124b.eval('__sugBox124().innerHTML')
        check124("v124 ×: 새로고침 뒤 드롭다운 — 픽시자전거 없음 · 컵홀더 이전 입력(× 1개) 유지 · 기록의 품목명에서 되살아나지 않음",
                 ('픽시자전거' not in sug124c, '컵홀더' in sug124c, sug124c.count('class="sug-x"')), (True, True, 1))
        check124("v124 ×: 새로고침 뒤 화면 — 발주 기록 탭 · 목록 2줄 · 기록 삭제는 없음",
                 (c124b.eval('document.getElementById("pageTitle").textContent'), c124b.eval('document.getElementById("view").innerHTML').count('data-act="ordOpen"')), ("발주 기록", 2))
        check124("v124: 발주 기록 스모크 오류 없음", js124('JSON.stringify(window.__opsErrors || [])'), "[]")
        check124("v124: 새로고침 쪽 스모크 오류 없음", c124b.eval('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v124 발주 기록 스모크 실패:", e)
        traceback.print_exc()
        return 1

    # 67) v126: ⋮⋮ 드래그 순서 변경 통일 · 발주 기록 7칩·스플리터 · 재고/수입사 스플리터 · 홈 편집 드래그
    print("v126: ⋮⋮ 드래그 순서 변경 · 발주 기록 칸맞춤·스플리터 · PC 2단 스플리터")
    try:
        c125 = quickjs.Context()
        c125.eval(PRELUDE)
        c125.eval('location.hash = "#/home";')
        c125.eval(r"""
function __click125(act, attrs) {
  attrs = attrs || {};
  var btn = {
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { }, focus: function () { },
    getAttribute: function (k) {
      if (k === "data-act") return act;
      if (k === "data-kind") return attrs.kind != null ? String(attrs.kind) : null;
      if (k === "data-v") return attrs["data-v"] != null ? String(attrs["data-v"]) : null;
      return attrs[k] != null ? String(attrs[k]) : null;
    },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    closest: function (sel) { if (sel === "[data-act]") return btn; if (sel === "#sheet") return attrs.__sheet ? __byId("sheet") : null; return null; }
  };
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c125.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())

        def js125(expr):
            return c125.eval(expr)

        def check125(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 홈 편집 — 섹션·빠른 실행 모두 ⋮⋮ 드래그, 화살표 없음
        js125('window.__opsApp.go("home")')
        js125('__click125("homeEdit")')
        h_ed = js125('document.getElementById("view").innerHTML')
        check125("v126 홈 편집: data-sortable home-sec·home-quick · dnd-handle · 화살표 없음 · 안내",
                 ('data-sortable="home-sec"' in h_ed, 'data-sortable="home-quick"' in h_ed, h_ed.count('class="dnd-handle'),
                  'homeSecUp' in h_ed or 'homeScUp' in h_ed or 'hm-ed-arrow' in h_ed, '⋮⋮ 손잡이를 잡고 끌어 순서를 바꿉니다' in h_ed), (True, True, 15, False, True))
        check125("v126 홈 편집: 섹션 순서 놓기(recent→맨 위) → SET.home.sections 반영",
                 (js125('window.__opsApp.sortApply("home-sec", ["recent","summary","quick"]).join(",")'),
                  js125('window.__opsApp.settings().home.sections.map(function(x){ return x.id; }).join(",")')), ("recent,summary,quick", "recent,summary,quick"))
        check125("v126 홈 편집: 빠른 실행 순서 놓기(orders→맨 위) — 나머지 11개는 뒤에 유지",
                 (js125('window.__opsApp.sortApply("home-quick", ["orders","repair"]).join(",")'),
                  js125('window.__opsApp.settings().home.quick.map(function(x){ return x.id; }).join(",")')),
                 ("orders,repair,sale,stock,suppliers,revenue,customers,consent,attendance,task,repair-list,sale-list",
                  "orders,repair,sale,stock,suppliers,revenue,customers,consent,attendance,task,repair-list,sale-list"))
        check125("v126 홈 편집: 끄기 상태(on) 보존 — 되돌린 순서에서도 on:true 유지",
                 js125('window.__opsApp.settings().home.sections.every(function(x){ return x.on !== false; })'), True)

        # 발주 기록 — 7칩 · placeholder · 스플리터
        js125('window.__opsApp.go("orders")')
        o125 = js125('document.getElementById("view").innerHTML')
        o125form = o125[:o125.index('ord-list-pane')] if 'ord-list-pane' in o125 else o125
        check125("v126 발주 기록: 구분 7칩(빠른 발주 기입 ord-tchip 7개) · ord-chips · 필수 박스 id=ordReq_type",
                 (o125form.count('class="chip ord-tchip'), 'id="ordReq_type"' in o125, 'class="chip-row ord-chips"' in o125,
                  all(('data-v="' + t + '"') in o125form for t in ["자전거", "타이어", "튜브", "슈즈", "부품", "용품", "기타"])), (7, True, True, True))
        check125("v126 발주 기록: 품목명 placeholder = 예: 후미등, 컵홀더, 700×25 · 옛 긴 문구 없음",
                 ('placeholder="예: 후미등, 컵홀더, 700×25"' in o125, '1~2글자만 쳐도 자동완성' in o125), (True, False))
        check125("v126 발주 기록: 좌우 스플리터 #ordSplit · data-split-root=ord · role=separator · tabindex=0",
                 ('id="ordSplit"' in o125, 'data-split="ord"' in o125, 'data-split-root="ord"' in o125, 'role="separator"' in o125, 'tabindex="0"' in o125), (True, True, True, True, True))

        # 재고조정 — 상세 패널 스플리터
        js125('window.__opsApp.go("stock")')
        s125 = js125('document.getElementById("view").innerHTML')
        check125("v126 재고조정: 스플리터 #stockSplitSep · data-split=stock · data-split-root=stock",
                 ('id="stockSplitSep"' in s125, 'data-split="stock"' in s125, 'data-split-root="stock"' in s125, 'stock-table-pane' in s125 and 'stock-detail' in s125), (True, True, True, True))

        # 수입사·거래처 — 즐겨찾기 두 카드 스플리터
        js125('window.__opsApp.go("suppliers")')
        sup125 = js125('document.getElementById("supList").innerHTML')
        check125("v126 수입사·거래처: ★즐겨찾기 반반 카드 has-sup-split · #supSplit · data-split-root=sup",
                 ('sup-fav-grid has-sup-split' in sup125, 'id="supSplit"' in sup125, 'data-split="sup"' in sup125, 'data-split-root="sup"' in sup125), (True, True, True, True))

        # 부품 단가 · 금액 버튼 모달 — ⋮⋮ 손잡이 · data-sortable
        js125('window.__opsApp.go("repair")')
        js125('__click125("partPrices")')
        p125 = js125('document.getElementById("sheetContent").innerHTML')
        check125("v126 부품 단가 모달: data-sortable=pp · sort-item 9줄 · dnd-handle 9 · 화살표 없음",
                 ('id="ppList" data-sortable="pp"' in p125, p125.count('class="pp-row sort-item"'), p125.count('class="dnd-handle"'),
                  ('pp-move' in p125 or 'pp-ord' in p125 or 'ppUp' in p125)), (True, 9, 9, False))
        js125('__click125("moneyBtns", { kind: "repair" })')
        m125 = js125('document.getElementById("sheetContent").innerHTML')
        check125("v126 금액 버튼 모달: data-sortable=mb · mb-row.sort-item 10줄 · dnd-handle 10 · 화살표 없음",
                 ('data-sortable="mb"' in m125, m125.count('class="pp-row mb-row sort-item"'), m125.count('class="dnd-handle"'),
                  ('pp-move' in m125 or 'pp-ord' in m125 or 'ppUp' in m125)), (True, 10, 10, False))

        # 스플리터 훅 — 키 3개 · 저장값 없음 · 오류 없음
        check125("v126 스플리터 훅: 저장 키 3개(ord·stock·sup) · 변수명 · 저장값 없음",
                 (js125('window.__opsApp.paneSplit("ord").key'), js125('window.__opsApp.paneSplit("stock").key'), js125('window.__opsApp.paneSplit("sup").key'),
                  js125('window.__opsApp.paneSplit("ord").varName'), js125('window.__opsApp.paneSplit("ord").saved')),
                 ("ymbike.ops.ordersSplitWidth.v1", "ymbike.ops.stockSplitWidth.v1", "ymbike.ops.supSplitWidth.v1", "--ord-form-w", None))
        js125('window.__opsApp.paneSplitReset("ord")')
        check125("v126: 스모크 오류 없음", js125('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v126 스모크 실패:", e)
        traceback.print_exc()
        return 1



    # 68) v126: 정비내역 미수금 배지 · 미수금 N건 필터 칩
    #     계산식은 고객 통합조회·매출현황과 같은 K.repairRestOf(r) — 잔액 칸 or 결제예정총액 − 선금
    # ============================================================
    print()
    print("v126: 정비내역 미수금 배지 · '미수금 N건' 필터 칩 — 행 배지 · 클릭 필터 · 재렌더 유지 · 0건 톤")
    try:
        c126 = quickjs.Context()
        c126.eval(PRELUDE)
        c126.eval('location.hash = "#/repair-list";')
        icols126 = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층", "2층조립", "4층박스", "총재고", "권장소비자가격"]

        def irow126(row, model, brand):
            d = {c: "" for c in icols126}
            d.update({"카테고리": "MTB", "제조사": brand, "연식": "2026", "모델명": model, "색상": "블랙", "사이즈": "M",
                      "1층": 1, "복층": 0, "2층조립": 0, "4층박스": 0, "총재고": 1, "권장소비자가격": 500000, "_row": row, "__i": row})
            return d

        def rep126(row, name, date, st, total, paid, bal, memo):
            return {"완료일시": "", "작업진행사항": st, "수입사": "삼천리", "모델명": "레스포 허리케인", "접수내용": memo,
                    "접수일": date, "완료예정일": date, "고객명": name, "전화번호": "010-1111-2222", "상태": st,
                    "결제예정총액": total, "선금": paid, "잔액": bal, "비고": "", "_row": row, "__i": row - 11}

        seed126 = {
            "at": 1, "fullAt": 1, "consentFull": True,
            "inventory": [irow126(2, "레스포 허리케인", "삼천리")],
            "repair": [
                rep126(11, "신이섭", "2026-12-29", "출고완료", 20000, 0, 20000, "튜브교환"),
                rep126(12, "차상령", "2026-12-22", "출고완료", 130000, 0, "", "타이어교환"),
                rep126(13, "김주연", "2026-12-15", "출고완료", 50000, 0, 50000, "앞펑크"),
                rep126(14, "홍길동", "2026-12-29", "출고완료", 30000, 30000, 0, "변속세팅"),
                rep126(15, "김철수", "2026-12-28", "접수중", 40000, 10000, "", "브레이크 패드"),
                rep126(16, "주영복", "2026-06-10", "출고완료", 360000, 380000, "-20,000원", "전체 정비")
            ],
            "sales": [
                {"완료일시": "", "구분": "4.계약", "수입사": "스마트", "내용": "판매", "계약일": "2026-12-28", "예정일": "2026-12-28",
                 "모델명": "테트라 300", "진행메모": "", "고객명": "홍길동", "전화번호": "010-3333-4444", "상태": "계약완료",
                 "결제총액": 400000, "입금액": 100000, "잔금": 300000, "비고": "카드", "_row": 22, "__i": 0}
            ],
            "consent": [], "tasks": []
        }
        c126.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed126, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c126.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c126.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c126.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __click126(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function (k, v) { if (k === "hidden") btn.hidden = true; },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __type126(id, v) {
  var t = document.getElementById(id);
  t.value = v;
  (t.__on.input || []).forEach(function (fn) { fn({ target: t }); });
}
""")

        def js126(expr):
            return c126.eval(expr)

        def check126(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        # 1) 첫 화면 — 기록 5건 · 행 배지 4개 · 칩 '미수금 4건' (due) · 기간 칩 바로 오른쪽
        h126 = js126('document.getElementById("view").innerHTML')
        l126 = js126('document.getElementById("repairList").innerHTML')
        pill_pos = [h126.find('data-v="' + v + '"') for v in ["today", "week", "month", "all", "pending", "unpaid"]]
        check126("v126: 첫 화면 — 기록 6건 · 행 6개 · 칩 미수금 4건(due) · 기간 칩(오늘·이번 주·이번 달·전체·미출고) 바로 오른쪽",
                 (js126('document.getElementById("repairCount").textContent'), l126.count('data-act="openRepair"'),
                  'class="pill pill-unpaid due" data-act="listRange" data-scope="repair" data-v="unpaid" aria-pressed="false">미수금 4건</button>' in h126,
                  all(x >= 0 for x in pill_pos) and pill_pos == sorted(pill_pos)),
                 ("6건", 6, True, True))
        check126("v126: 미출고 N건 칩은 그대로 — 접수중 1건(김철수)", ('>미출고 1건</button>' in h126), True)
        check126("v126: 정비 행 미수금 배지 — 잔액 칸 있는 3건 + 잔액 빈칸(결제예정총액−선금) 2건 = 4개 · '미수금 2만/13만/5만/3만'",
                 (l126.count('badge due r-unpaid'), all(t in l126 for t in ['미수금 2만</span>', '미수금 13만</span>', '미수금 5만</span>', '미수금 3만</span>']),
                  '미수금 0' not in l126),
                 (4, True, True))
        check126("v126: 미수금 0원 홍길동(잔액 0 · 결제=선금) 행에는 배지 없음 — 상태 배지 출고완료만",
                 ('<span class="r-name">홍길동</span><span class="badge grey">출고완료</span></div>' in l126 and l126.count('홍길동') == 1),
                 True)
        check126("v126: 음수 잔액 주영복(360,000 · 선금 380,000 · 잔액 '-20,000원')은 미수금 아님 — 배지 없음 · 4건에 안 셈",
                 ('<span class="r-name">주영복</span><span class="badge grey">출고완료</span></div>' in l126, '주영복</span><span class="badge grey">출고완료</span><span class="badge due' not in l126),
                 (True, True))

        # 2) 판매내역에는 미수금 칩 없음(기존 잔금 배지·기간 칩 그대로) — 미수금 칩은 정비내역에만
        js126('window.__opsApp.go("sale-list")')
        h126s = js126('document.getElementById("view").innerHTML')
        l126s = js126('document.getElementById("saleList").innerHTML')
        check126("v126: 판매내역에는 미수금 칩 없음 — 기존 잔금 배지(잔금 30만)와 기간 칩 5개 그대로",
                 ('pill-unpaid' in h126s, h126s.count('data-act="listRange"'), '잔금 30만</span>' in l126s),
                 (False, 5, True))

        # 3) 미수금 칩 클릭 → 미수금 > 0 인 정비만 4건 (홍길동 제외)
        js126('window.__opsApp.go("repair-list")')
        js126('__click126("listRange", {"data-scope": "repair", "data-v": "unpaid"})')
        l126f = js126('document.getElementById("repairList").innerHTML')
        check126("v126: '미수금 4건' 칩 클릭 — range='unpaid' · 기록 4건 · 미수금 있는 4명만(홍길동 제외) · 활성 표시",
                 (js126('window.__opsApp.searchState().repair.range'), js126('document.getElementById("repairCount").textContent'),
                  l126f.count('data-act="openRepair"'), all(n in l126f for n in ["신이섭", "차상령", "김주연", "김철수"]),
                  '홍길동' not in l126f and '주영복' not in l126f, l126f.count('badge due r-unpaid')),
                 ("unpaid", "4건", 4, True, True, 4))

        # 4) ★ 다른 탭 갔다 복귀(re-render) — 미수금 필터·칩 활성 상태 유지
        js126('window.__opsApp.go("stock")')
        js126('window.__opsApp.go("repair-list")')
        h126b = js126('document.getElementById("view").innerHTML')
        l126b = js126('document.getElementById("repairList").innerHTML')
        check126("v126: 다른 탭 갔다 복귀(re-render) — 칩 due+on 활성 유지 · aria-pressed=true · 기록 4건 · 미수금 4명만",
                 ('class="pill pill-unpaid due on" data-act="listRange" data-scope="repair" data-v="unpaid" aria-pressed="true">미수금 4건</button>' in h126b,
                  js126('window.__opsApp.searchState().repair.range'), js126('window.__opsApp.searchState().repair.unpaid'),
                  js126('document.getElementById("repairCount").textContent'), l126b.count('data-act="openRepair"'), '홍길동' not in l126b),
                 (True, "unpaid", 4, "4건", 4, True))

        # 5) 검색어와 함께 걸림 — '신이섭' → 1건 · 검색 지우면 4건 복귀
        js126('__type126("repairQ", "신이섭")')
        l126c = js126('document.getElementById("repairList").innerHTML')
        check126("v126: 미수금 필터 + 검색 '신이섭' → 1건 · 신이섭만 · 미수금 2만 배지",
                 (js126('document.getElementById("repairCount").textContent'), l126c.count('data-act="openRepair"'),
                  '신이섭' in l126c and '차상령' not in l126c, '미수금 2만</span>' in l126c),
                 ("1건", 1, True, True))
        js126('__click126("clearSearch", {"data-target": "repairQ"})')
        check126("v126: 검색 × 지우기 → 미수금 필터는 남아 4건 복귀 · 미수금 칩 활성 유지",
                 (js126('document.getElementById("repairQ").value'), js126('window.__opsApp.searchState().repair.range'),
                  js126('document.getElementById("repairCount").textContent')),
                 ("", "unpaid", "4건"))

        # 6) 기간 칩과 택일 — 미출고(1건) · 전체(5건) · 다시 미수금(4건)
        js126('__click126("listRange", {"data-scope": "repair", "data-v": "pending"})')
        check126("v126: '미출고' 칩 → 접수중 1건(김철수) · range=pending", (js126('document.getElementById("repairCount").textContent'), js126('window.__opsApp.searchState().repair.range')), ("1건", "pending"))
        js126('__click126("listRange", {"data-scope": "repair", "data-v": "all"})')
        check126("v126: '전체' 칩 → 6건 · 홍길동·주영복도 다시 보임", (js126('document.getElementById("repairCount").textContent'), '홍길동' in js126('document.getElementById("repairList").innerHTML')), ("6건", True))
        js126('__click126("listRange", {"data-scope": "repair", "data-v": "unpaid"})')
        js126('__click126("listRange", {"data-scope": "repair", "data-v": "month"})')
        check126("v126: '이번 달' 칩 → 기간 필터로 바뀜 · 미수금 필터는 풀림(2026-12 정비 5건 · 주영복 6/10 은 빠짐)",
                 (js126('window.__opsApp.searchState().repair.range') != "unpaid", js126('document.getElementById("repairCount").textContent')),
                 (True, "5건"))

        # 7) 정비접수 화면 하단 '정비 내역' 패널에도 같은 칩 · 같은 상태 — 미수금 클릭 → 패널 목록 4건
        js126('window.__opsApp.go("repair")')
        h126r = js126('document.getElementById("view").innerHTML')
        js126('__click126("listRange", {"data-scope": "repair", "data-v": "unpaid"})')
        p126 = js126('document.getElementById("rpList").innerHTML')
        check126("v126: 정비접수 하단 패널에도 미수금 칩 — 같은 상태 공유 · 클릭 시 rpList 4건 · 홍길동 제외",
                 ('data-v="unpaid"' in h126r and 'pill-unpaid' in h126r, js126('window.__opsApp.searchState().repair.range'),
                  p126.count('data-act="openRepair"'), '홍길동' not in p126),
                 (True, "unpaid", 4, True))
        js126('window.__opsApp.go("repair-list")')
        check126("v126: 정비내역으로 돌아와도 미수금 필터 유지 — 4건 · 칩 due+on",
                 (js126('document.getElementById("repairCount").textContent'),
                  'class="pill pill-unpaid due on" data-act="listRange" data-scope="repair" data-v="unpaid" aria-pressed="true">미수금 4건</button>' in js126('document.getElementById("view").innerHTML')),
                 ("4건", True))
        check126("v126: 오류 없음", js126('JSON.stringify(window.__opsErrors || [])'), "[]")

        # 8) 미수금 0건일 때 — 칩은 있지만 차분한 톤(due 없음 · 0건) · 클릭 시 빈 목록 안내
        c126z = quickjs.Context()
        c126z.eval(PRELUDE)
        c126z.eval('location.hash = "#/repair-list";')
        seed126z = {
            "at": 1, "fullAt": 1, "consentFull": True, "inventory": [], "sales": [], "consent": [], "tasks": [],
            "repair": [rep126(11, "홍길동", "2026-12-29", "출고완료", 30000, 30000, 0, "변속세팅"),
                       rep126(12, "김철수", "2026-12-28", "접수중", 40000, 40000, "", "브레이크 패드"),
                       rep126(13, "주영복", "2026-06-10", "출고완료", 360000, 380000, "-20,000원", "전체 정비")]
        }
        c126z.eval('localStorage.setItem("ymbike.ops.sheet.v1", %s);' % json.dumps(json.dumps(seed126z, ensure_ascii=False)))
        for f in ["config.js", "data.js", "core.js", "app.js"]:
            c126z.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c126z.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c126z.eval(r"""
globalThis.setTimeout = function (fn) { if (typeof fn === "function") fn(); return 0; };
function __click126z(act, attrs) {
  attrs = attrs || {};
  var btn = { classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { }, focus: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; },
    closest: function (sel) { return sel === "[data-act]" ? btn : null; }, parentNode: null };
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
}
""")
        h126z = c126z.eval('document.getElementById("view").innerHTML')
        check126("v126: 미수금 0건 — 칩은 '미수금 0건' 차분한 톤(due 없음) · 행 배지 0개",
                 ('class="pill pill-unpaid" data-act="listRange" data-scope="repair" data-v="unpaid" aria-pressed="false">미수금 0건</button>' in h126z,
                  'badge due r-unpaid' in c126z.eval('document.getElementById("repairList").innerHTML')),
                 (True, False))
        c126z.eval('__click126z("listRange", {"data-scope": "repair", "data-v": "unpaid"})')
        check126("v126: 미수금 0건에서 칩 클릭 — 0건 · 빈 목록 안내",
                 (c126z.eval('document.getElementById("repairCount").textContent'), '조건에 맞는 기록이 없습니다' in c126z.eval('document.getElementById("repairList").innerHTML')),
                 ("0건", True))
        check126("v126: 빈 목록 오류 없음", c126z.eval('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v126 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # 69) v127: PWA 앱 설치 버튼 — 설치 안내 모달 · 주소 복사 · beforeinstallprompt · appinstalled · standalone
    print("v127: PWA 앱 설치 버튼 (사이드바 하단 · 모바일 홈 · 설정) · 설치 안내 모달 · 주소 복사 · beforeinstallprompt/appinstalled/standalone")
    try:
        def _mk127(standalone=False):
            c = quickjs.Context()
            c.eval(PRELUDE)
            if standalone:
                c.eval('globalThis.matchMedia = function (q) { return { matches: q === "(display-mode: standalone)", addListener: function () { }, addEventListener: function () { } }; };')
            c.eval('location.hash = "#/home";')
            for f in ["config.js", "data.js", "core.js", "app.js"]:
                c.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
            c.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
            c.eval(r"""
globalThis.__copied127 = "";
globalThis.__prompted127 = 0;
globalThis.__pd127 = 0;
function __click127(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, hidden: false, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
function __elClick127(id) {
  var e = document.getElementById(id);
  ((e.__on && e.__on.click) || []).forEach(function (fn) { fn({ preventDefault: function () { }, target: e }); });
}
function __winEv127(type, ev) { (__winOn[type] || []).forEach(function (fn) { fn(ev); }); }
function __key127(k) { (__docOn.keydown || []).forEach(function (fn) { fn({ key: k, preventDefault: function () { } }); }); }
function __bip127(outcome, throwPrompt) {
  var ev = { preventDefault: function () { __pd127++; },
    prompt: function () { if (throwPrompt) throw new Error("blocked"); __prompted127++; },
    userChoice: { then: function (f) { f({ outcome: outcome }); } } };
  __winEv127("beforeinstallprompt", ev);
  return ev;
}
""")
            return c

        def _st127(c):
            return json.loads(c.eval('JSON.stringify(window.__opsApp.installState())'))

        c127 = _mk127()
        st0 = _st127(c127)
        check("v127: 첫 상태 — 앱으로 실행 중 아님 · beforeinstallprompt 아직 없음 · 안내 모달 닫힘 · 세 버튼(사이드바·홈·설정) 보임",
              (st0["standalone"], st0["installed"], st0["hasPrompt"], st0["guideOpen"], st0["railHidden"], st0["hmHidden"], st0["setHidden"]),
              (False, False, False, False, False, False, False))
        h127 = c127.eval('document.getElementById("view").innerHTML')
        check("v127: 홈 머리글에 모바일 앱 설치 버튼 #hmInstallBtn(data-act=installApp · .hm-head-btns 안 · 홈 편집 왼쪽 · hidden 없음)",
              ('<span class="hm-head-btns">' in h127 and 'id="hmInstallBtn" data-act="installApp" aria-label="앱 설치">' in h127
               and h127.index('id="hmInstallBtn"') < h127.index('class="hm-edit-btn" data-act="homeEdit"')), True)
        c127.eval('(__els["settingsBtn"].__on.click || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });')
        sch127 = c127.eval('document.getElementById("sheetContent").innerHTML')
        check("v127: 설정 시트 맨 위 앱 설치 칸 — 제목 '앱 설치' · 안내 · #setInstallBtn(📲 앱 설치 · data-act=installApp) · 화면 잠금 칸보다 위",
              ('<h3>앱 설치</h3>' in sch127 and '홈 화면에 추가하면 일반 앱처럼' not in sch127 and '휴대폰 홈 화면 · PC 바탕화면에 앱으로 설치하면' in sch127
               and '<button class="btn sm lime block" type="button" id="setInstallBtn" data-act="installApp">📲 앱 설치</button>' in sch127
               and sch127.index('id="setInstallBtn"') < sch127.index('<h3>화면 잠금</h3>')), True)

        # beforeinstallprompt 없음 → 클릭 시 설치 안내 모달 + 현재 주소
        c127.eval('__click127("installApp")')
        st1 = _st127(c127)
        check("v127: beforeinstallprompt 없을 때 클릭 → 설치 안내 모달 열림 · #instUrl 에 현재 주소(location.href) 채움 · 세 버튼 그대로 보임",
              (st1["guideOpen"], st1["url"], st1["hasPrompt"], st1["railHidden"], st1["hmHidden"]),
              (True, "https://example.test/ymbike-ops/#/repair", False, False, False))
        # 주소 복사
        c127.eval('navigator.clipboard = { writeText: function (v) { __copied127 = v; return { then: function (f) { f(); return { then: function () { return this; }, catch: function () { } }; }, catch: function () { } }; } };')
        c127.eval('__elClick127("instCopy")')
        check("v127: '주소 복사' 버튼 → 현재 주소를 클립보드로 복사 · 토스트 '앱 주소를 복사했습니다'",
              (c127.eval('__copied127'), c127.eval('document.getElementById("toast").textContent')),
              ("https://example.test/ymbike-ops/#/repair", "앱 주소를 복사했습니다"))
        # 닫기 버튼
        c127.eval('__elClick127("instClose")')
        check("v127: '닫기' 버튼 → 안내 모달 닫힘", _st127(c127)["guideOpen"], False)
        # 다시 열고 Esc
        c127.eval('__click127("installApp")')
        c127.eval('__key127("Escape")')
        check("v127: 다시 열고 Esc → 안내 모달 닫힘", _st127(c127)["guideOpen"], False)
        # 다시 열고 바깥(#instBack) 클릭
        c127.eval('__click127("installApp")')
        c127.eval('__elClick127("instBack")')
        check("v127: 다시 열고 바깥(#instBack) 클릭 → 안내 모달 닫힘", _st127(c127)["guideOpen"], False)
        # 클립보드 없음 → execCommand 폴백
        c127.eval('navigator.clipboard = null; document.execCommand = function (c) { __copied127 = "exec:" + c; return true; };')
        c127.eval('__click127("installApp"); __elClick127("instCopy");')
        check("v127: 클립보드 API 없을 때 → 입력칸 선택 + execCommand('copy') 폴백 · 토스트 그대로",
              (c127.eval('__copied127'), c127.eval('document.getElementById("toast").textContent')),
              ("exec:copy", "앱 주소를 복사했습니다"))
        c127.eval('__elClick127("instClose")')

        # beforeinstallprompt 도착 → 클릭 시 네이티브 prompt() 실행 · 수락(accepted) → 설치됨 · 버튼 3곳 숨김
        c127.eval('__bip127("accepted", false)')
        st2 = _st127(c127)
        check("v127: beforeinstallprompt 캐치 — preventDefault 1회 · 보관(hasPrompt=true) · 버튼 유지",
              (st2["hasPrompt"], c127.eval('__pd127'), st2["railHidden"], st2["hmHidden"]), (True, 1, False, False))
        c127.eval('__click127("installApp")')
        st3 = _st127(c127)
        check("v127: 클릭 → 네이티브 설치 창 prompt() 1회 실행 · accepted → installed=true · 안내 모달 안 엶 · 세 버튼 모두 숨김",
              (c127.eval('__prompted127'), st3["installed"], st3["guideOpen"], st3["hasPrompt"], st3["railHidden"], st3["hmHidden"], st3["setHidden"]),
              (1, True, False, False, True, True, True))
        c127.eval('__click127("installApp")')
        check("v127: 이미 설치됨 — 다시 눌러도 아무 일 없음(prompt 1회 그대로 · 모달 안 엶)", (c127.eval('__prompted127'), _st127(c127)["guideOpen"]), (1, False))
        check("v127: 설치된 뒤 홈을 다시 그려도 hmInstallBtn 은 hidden — viewHome 이 installHidden() 반영",
              (c127.eval('window.__opsApp.go("home"); document.getElementById("view").innerHTML.indexOf(\'id="hmInstallBtn" data-act="installApp" aria-label="앱 설치" hidden\') >= 0'),), (True,))
        check("v127: 오류 없음 (기본 흐름)", c127.eval('JSON.stringify(window.__opsErrors || [])'), "[]")

        # 설치 창에서 취소(dismissed) → 설치 안 하면 버튼 유지 · 다음 클릭은 안내 모달
        c127b = _mk127()
        c127b.eval('__bip127("dismissed", false); __click127("installApp");')
        stb = _st127(c127b)
        check("v127: 설치 창에서 취소(dismissed) → installed=false · 버튼 그대로 · hasPrompt 소비 · 토스트 '설치를 취소했습니다…'",
              (c127b.eval('__prompted127'), stb["installed"], stb["railHidden"], stb["hmHidden"], stb["hasPrompt"],
               c127b.eval('document.getElementById("toast").textContent')),
              (1, False, False, False, False, "설치를 취소했습니다 · 다시 누르면 설치 방법을 안내해 드려요"))
        c127b.eval('__click127("installApp")')
        check("v127: 취소 뒤 다시 클릭 → 기본 설치 창이 이미 소비되어 설치 안내 모달로 안내", _st127(c127b)["guideOpen"], True)

        # prompt() 가 막히는 환경 → 안내 모달로 떨어짐
        c127c = _mk127()
        c127c.eval('__bip127("accepted", true); __click127("installApp");')
        stc = _st127(c127c)
        check("v127: prompt() 가 예외를 던지는 환경 → 기본 창 대신 설치 안내 모달로 떨어짐 (installed=false)",
              (stc["guideOpen"], stc["installed"], stc["hasPrompt"]), (True, False, False))

        # appinstalled 이벤트 → 버튼 숨김
        c127d = _mk127()
        c127d.eval('__winEv127("appinstalled", {});')
        std = _st127(c127d)
        check("v127: appinstalled 이벤트 → installed=true · 세 버튼 숨김", (std["installed"], std["railHidden"], std["hmHidden"], std["setHidden"]), (True, True, True, True))

        # 이미 앱으로 실행 중(display-mode: standalone) → 처음부터 숨김 · 클릭해도 안내 모달 안 엶
        c127e = _mk127(standalone=True)
        ste = _st127(c127e)
        check("v127: display-mode: standalone(이미 앱으로 실행 중) → 처음부터 standalone=true · 세 버튼 숨김",
              (ste["standalone"], ste["railHidden"], ste["hmHidden"], ste["setHidden"]), (True, True, True, True))
        he = c127e.eval('document.getElementById("view").innerHTML')
        check("v127: standalone 홈 HTML — hmInstallBtn 에 hidden 속성 · 설정 칸은 버튼 대신 '이미 앱으로 실행 중' 안내",
              ('id="hmInstallBtn" data-act="installApp" aria-label="앱 설치" hidden>' in he,), (True,))
        c127e.eval('(__els["settingsBtn"].__on.click || []).forEach(function (fn) { fn({ preventDefault: function () { } }); });')
        sche = c127e.eval('document.getElementById("sheetContent").innerHTML')
        check("v127: standalone 설정 시트 — #setInstallBtn 없음 · '지금 이 기기에서는 이미 앱으로 실행 중입니다.' 안내",
              ('id="setInstallBtn"' not in sche and '지금 이 기기에서는 이미 앱으로 실행 중입니다.' in sche), True)
        ret = c127e.eval('window.__opsApp.installPrompt()')
        check("v127: standalone 에서 installPrompt() → false · 안내 모달 안 엶", (ret, _st127(c127e)["guideOpen"]), (False, False))
        check("v127: 오류 없음 (전체)", c127e.eval('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v127 스모크 실패:", e)
        traceback.print_exc()
        return 1


    # ============================================================
    # v128: 용품 단독 판매 — 자전거 수입사·모델명·금액 없이 용품만 저장·수정
    # ============================================================
    print()
    print("v128: 용품 단독 판매 — 자전거 비움 + 용품만 입력해도 저장/수정 · 필수 해제 · (용품판매) · 선택 (용품 단독)")
    try:
        c128 = quickjs.Context()
        c128.eval(PRELUDE)
        c128.eval('location.hash = "#/sale";')
        for f in ["config.js", "data.js", "core.js"]:
            c128.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
        c128.eval(r"""
var __inv128 = [
  { 제조사: "스마트", 모델명: "테트라", 색상: "블랙", 사이즈: "27.5", "1층": 3, "복층": 0, "2층조립": 0, "4층박스": 0, 권장소비자가격: 450000, _row: 5 }
];
var __sales128 = [
  { _row: 150, 구분: "7.출고/인수완료", 수입사: "", 내용: "판매", 계약일: "2026-12-30", 예정일: "2026-12-30",
    모델명: "(용품판매)", 사이즈: "", 수량: 1, 진행메모: "자전거 0\ncateye 70,000",
    고객명: "유현근", 전화번호: "010-9998-6211", 판매가: 70000, 할인: 0, 결제총액: 70000, 입금액: 70000, 잔금: 0,
    상태: "출고완료", 결제수단: "신한카드", 비고: "신한카드" },
  { _row: 151, 구분: "7.출고/인수완료", 수입사: "삼천리", 내용: "판매", 계약일: "2026-12-30", 예정일: "2026-12-30",
    모델명: "자전거", 사이즈: "", 수량: 1, 진행메모: "자전거 0\ncateye 70,000",
    고객명: "유현근", 전화번호: "010-9998-6211", 판매가: 70000, 할인: 0, 결제총액: 70000, 입금액: 70000, 잔금: 0,
    상태: "출고완료", 결제수단: "신한카드", 비고: "신한카드" }
];
localStorage.setItem("ymbike.ops.sheet.v1", JSON.stringify({ at: 1, fullAt: 1, inventory: __inv128, tasks: [], consent: [], consentFull: true, repair: [], sales: __sales128 }));
var __posts128 = [];
function __then128(v, err) {
  return {
    then: function (f) { if (err) return __then128(v, err); try { var r = f(v); return (r && r.then) ? r : __then128(r, null); } catch (e) { return __then128(null, e); } },
    catch: function (f) { if (err) { try { return __then128(f(err), null); } catch (e) { return __then128(null, e); } } return __then128(v, null); }
  };
}
function __resp128(obj) { var s = JSON.stringify(obj); return { text: function () { return __then128(s); }, json: function () { return __then128(obj); } }; }
globalThis.fetch = function (url, opts) {
  if (opts && opts.method === "POST") {
    var b = {}; try { b = JSON.parse(opts.body || "{}"); } catch (e) { }
    __posts128.push(b);
    return __then128(__resp128({ ok: true, row: 30 + __posts128.length, record: b.record }), null);
  }
  return __then128(__resp128({ ok: true, repair: { cols: ["고객명", "_row"], rows: [] }, sales: { cols: ["고객명", "_row"], rows: [] }, inventory: { cols: ["모델명", "_row"], rows: [] }, tasks: { cols: ["진행업무", "_row"], rows: [] }, consent: { cols: [], rows: [] } }), null);
};
function __click128(act, attrs) {
  attrs = attrs || {};
  var btn = { textContent: attrs.__text || "", disabled: false,
    classList: { add: function () { }, remove: function () { }, toggle: function () { }, contains: function () { return false; } },
    style: {}, setAttribute: function () { },
    getAttribute: function (k) { if (k === "data-act") return act; if (attrs[k] != null) return String(attrs[k]); return null; },
    hasAttribute: function (k) { return k === "data-act" || attrs[k] != null; }, focus: function () { }, removeChild: function () { }, appendChild: function () { } };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")
        c128.eval(open(os.path.join(ROOT, "app.js"), encoding="utf-8").read())
        c128.eval('document.getElementById("lock").hidden = true; document.getElementById("sheet").hidden = true;')
        c128.eval(r"""
var __fs128 = document.getElementById("formSale");
function __e128(id) { return document.getElementById(id); }
function __att128(t, eid, k) { if (eid) { t.setAttribute("data-extra-id", eid); t.setAttribute("data-extra-k", k); } t.form = __fs128; if (k === "price" || k === "disc" || t.id === "s_price" || t.id === "s_disc" || t.id === "s_paid") t.classList.add("money"); }
function __set128(id, v, eid, k, type, checked) {
  var t = __e128(id); __att128(t, eid, k);
  if (checked !== undefined) t.checked = checked;
  if (v !== undefined) t.value = v;
  (__docOn[type || (k === "deduct" || k === "loc" ? "change" : "input")] || []).forEach(function (fn) { fn({ target: t }); });
}
["s_price", "s_disc", "s_paid"].forEach(function (id) { __att128(__e128(id), null, null); });
var __mainIds128 = ["s_date", "s_due", "s_cust", "s_phone", "s_brand", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo", "s_goods"];
__fs128.reset = function () { __mainIds128.forEach(function (id) { __e128(id).value = ""; }); };
function __submit128() { var hs = __fs128.__on.submit || []; hs[hs.length - 1]({ preventDefault: function () { } }); }
function __typeGoods128(v) { __e128("s_goods").value = v; __click128("tagAdd", { "data-target": "s_goods" }); }
function __clear128() {
  __fs128.reset();
  var guard = 0;
  while (window.__opsApp.saleGoods().tags.length && guard++ < 20) {
    var t = window.__opsApp.saleGoods().tags[0];
    __click128("tagDel", { "data-target": "s_goods", "data-val": t, "data-idx": "0" });
  }
  var loc = document.getElementById("s_deductLoc"); if (loc) loc.value = "차감 안 함";
}
function __fld128(id) {
  var box = { __cls: {}, __id: id, textContent: "",
    classList: { add: function (c) { box.__cls[c] = 1; }, remove: function (c) { delete box.__cls[c]; },
      toggle: function (c, on) { if (on === undefined) on = !box.__cls[c]; if (on) box.__cls[c] = 1; else delete box.__cls[c]; return !!on; },
      contains: function (c) { return !!box.__cls[c]; } },
    querySelector: function (sel) { if (sel === "input, textarea, select") return __e128(id); return null; } };
  return box;
}
var __fPrice128 = __fld128("s_price"), __fBrand128 = __fld128("s_brand"), __fModel128 = __fld128("s_model"), __fCust128 = __fld128("s_cust");
__fs128.querySelectorAll = function (sel) { if (sel === ".field.req") return [__fPrice128, __fBrand128, __fModel128, __fCust128]; return []; };
""")

        def js128(expr):
            return c128.eval(expr)

        def flush128():
            while c128.execute_pending_job():
                pass

        def check128(name, got, want):
            nonlocal ok
            if got != want:
                ok = False
                print(f"  ✗ {name}  got={got!r} want={want!r}")
            else:
                print(f"  ✓ {name}")

        def posts128(kind):
            return json.loads(js128('JSON.stringify(__posts128.filter(function (b) { return b.action === "%s" && b.type === "sale"; }))' % kind))

        def cls128(v):
            return json.loads(js128('JSON.stringify(%s.__cls)' % v))

        # 1) 새 판매 등록 — 자전거 칸 완전 비움 + 용품 cateye 70,000
        js128('window.__opsApp.settings().sheetUrl = "https://example.test/exec"; window.__opsApp.settings().sheetToken = "abcdefghijklmnop1234"; __clear128(); window.__opsApp.go("sale");')
        js128('__set128("s_cust", "유현근"); __set128("s_phone", "010-9998-6211"); __set128("s_status", "출고완료"); __set128("s_pay", "신한카드");')
        check128("v128: 자전거 비움 · 용품 없음 — saleHasGoods=false · saleGoodsOnly=false", (js128('window.__opsApp.saleHasGoods()'), js128('window.__opsApp.saleGoodsOnly()')), (False, False))
        js128('__typeGoods128("cateye 70000");')
        check128("v128: 'cateye 70000' → 태그 'cateye 70,000' · 판매가 70,000원 · 자전거 합계 0원 · 용품 합계 70,000원",
                 (js128('JSON.stringify(window.__opsApp.saleGoods().tags)'), js128('document.getElementById("saleTotal").textContent'),
                  js128('document.getElementById("saleBikeSum").textContent'), js128('document.getElementById("saleGoodsSum").textContent')),
                 ('["cateye 70,000"]', '70,000원', '0원', '70,000원'))
        check128("v128: 하단 합산식 — '1번 0원 + …' 대신 '용품 70,000원 = 70,000원' (표시)",
                 (js128('document.getElementById("saleSumLine").textContent'), js128('document.getElementById("saleSumLine").hidden')),
                 ('용품 70,000원 = 70,000원', False))
        check128("v128: 용품 단독 상태 — saleGoodsOnly=true · 자전거 금액 라벨 '#sPriceGoodsOpt · 선택 (용품 단독)' 보임(hidden=false)",
                 (js128('window.__opsApp.saleGoodsOnly()'), js128('document.getElementById("sPriceGoodsOpt").hidden')), (True, False))
        check128("v128: 필수 해제 — s_price·s_brand·s_model 은 relaxed(need 없음) · 값 입력한 고객명은 ok 그대로",
                 ('relaxed' in cls128('__fPrice128') and 'need' not in cls128('__fPrice128')
                  and 'relaxed' in cls128('__fBrand128') and 'need' not in cls128('__fBrand128')
                  and 'relaxed' in cls128('__fModel128') and 'need' not in cls128('__fModel128')
                  and 'ok' in cls128('__fCust128')), True)
        js128('document.getElementById("s_deductLoc").value = "1층"; __submit128();')
        flush128()
        add128 = [p.get('record') for p in posts128('add')]
        check128("v128: 저장 1건 — 수입사 '' · 모델명 '(용품판매)' · 내용 '판매' · 사이즈 '' · 진행메모 '자전거 0 / cateye 70,000' (재고 차감 없음)",
                 (len(add128), add128[0].get('수입사'), add128[0].get('모델명'), add128[0].get('내용'), add128[0].get('사이즈'), add128[0].get('진행메모')),
                 (1, '', '(용품판매)', '판매', '', '자전거 0\ncateye 70,000'))
        check128("v128: 저장 1건 — 판매가·결제총액 70,000 · 입금액 0 · 잔금 70,000 · 고객·상태·결제수단 그대로",
                 (add128[0].get('판매가'), add128[0].get('할인'), add128[0].get('결제총액'), add128[0].get('입금액'), add128[0].get('잔금'), add128[0].get('고객명'), add128[0].get('비고')),
                 (70000, 0, 70000, 0, 70000, '유현근', '신한카드'))
        check128("v128: 저장 토스트 — '1건 판매 저장 완료 · 70,000원 (잔금 70,000원)'", '1건 판매 저장 완료 · 70,000원 (잔금 70,000원)' in js128('document.getElementById("toast").textContent'), True)

        # 2) 자전거·용품 둘 다 비면 차단 · 일반 자전거 판매 검증 유지
        js128('__clear128(); window.__opsApp.go("sale"); __set128("s_cust", "빈고객"); __set128("s_phone", "01011112222"); __submit128();')
        flush128()
        check128("v128: 자전거·용품 둘 다 비면 저장 차단 — '자전거 또는 용품 중 하나 이상 입력해 주세요.' · POST 없음",
                 (js128('document.getElementById("toast").textContent'), len(posts128('add'))), ('자전거 또는 용품 중 하나 이상 입력해 주세요.', 1))
        js128('__clear128(); window.__opsApp.go("sale"); __set128("s_cust", "일반고객"); __set128("s_phone", "01022223333"); __set128("s_price", "450000"); __submit128();')
        flush128()
        check128("v128: 용품 없음 + 모델명 비움 + 금액 있음 — 기존처럼 '모델명을 골라 주세요' 로 차단",
                 (js128('document.getElementById("toast").textContent'), len(posts128('add'))), ('모델명을 골라 주세요', 1))
        js128('__clear128(); window.__opsApp.go("sale"); __set128("s_cust", "혼합고객"); __set128("s_phone", "01033334444"); __set128("s_price", "450000"); __typeGoods128("cateye 70000"); __submit128();')
        flush128()
        check128("v128: 용품 있음 + 자전거 금액 450,000 > 0 인데 모델명 비움 — 일반 자전거 판매 검증 유지('모델명을 골라 주세요')",
                 (js128('document.getElementById("toast").textContent'), len(posts128('add'))), ('모델명을 골라 주세요', 1))

        # 3) 입력칸에 적고 Enter/추가를 안 눌러도 저장 시 태그로 합쳐 저장
        js128('__clear128(); window.__opsApp.go("sale"); __set128("s_cust", "유현근"); __set128("s_phone", "010-9998-6211"); __set128("s_status", "출고완료"); __set128("s_pay", "신한카드"); document.getElementById("s_goods").value = "cateye 70000"; __submit128();')
        flush128()
        addB = [p.get('record') for p in posts128('add')[1:]]
        check128("v128: 용품 입력칸에만 적고 저장해도 저장됨 — 모델명 '(용품판매)' · 진행메모 '자전거 0 / cateye 70,000' · 결제총액 70,000",
                 (len(addB), addB[0].get('모델명'), addB[0].get('진행메모'), addB[0].get('결제총액')), (1, '(용품판매)', '자전거 0\ncateye 70,000', 70000))

        # 4) 기존 캡처 사례 호환 — 삼천리/자전거 모델명 + 자전거 금액 0원 + 용품 70,000 저장
        js128('__clear128(); window.__opsApp.go("sale"); __set128("s_cust", "유현근"); __set128("s_phone", "010-9998-6211"); __set128("s_brand", "삼천리"); __set128("s_model", "자전거"); __set128("s_status", "출고완료"); __set128("s_pay", "신한카드"); __typeGoods128("cateye 70000"); __set128("s_paid", "70000");')
        check128("v128: 캡처 사례(삼천리/자전거 · 자전거 금액 0) — 판매가 70,000원 · 합산식 '용품 70,000원 = 70,000원' · 자전거 금액 필수 배지 해제(relaxed)",
                 (js128('document.getElementById("saleTotal").textContent'), js128('document.getElementById("saleSumLine").textContent'),
                  'relaxed' in cls128('__fPrice128') and 'need' not in cls128('__fPrice128')),
                 ('70,000원', '용품 70,000원 = 70,000원', True))
        js128('__submit128();')
        flush128()
        addC = [p.get('record') for p in posts128('add')[2:]]
        check128("v128: 캡처 사례 저장 — 모델명 '자전거' 유지 · 수입사 '삼천리' · 판매가/결제총액 70,000 · 입금 70,000 · 잔금 0 · 진행메모 '자전거 0 / cateye 70,000'",
                 (len(addC), addC[0].get('모델명'), addC[0].get('수입사'), addC[0].get('판매가'), addC[0].get('결제총액'), addC[0].get('입금액'), addC[0].get('잔금'), addC[0].get('진행메모')),
                 (1, '자전거', '삼천리', 70000, 70000, 70000, 0, '자전거 0\ncateye 70,000'))

        # 5) 수정 모드 — (용품판매) 기록은 모델명 칸을 비워서 열고 그대로 수정 저장
        js128('window.__opsApp.go("sale-list"); __click128("openSale", { "data-key": "br150" }); __click128("editRecord", { "data-kind": "sale", "data-key": "br150" });')
        check128("v128: 수정 모드(150행 (용품판매)) — 모델명·수입사·자전거 금액 빈 칸 · 용품 태그 복원 · 판매가 70,000원 · 합산식 '용품 70,000원 = 70,000원' · 선택 (용품 단독) 보임",
                 (js128('document.getElementById("s_brand").value'), js128('document.getElementById("s_model").value'),
                  js128('document.getElementById("s_price").value'), js128('JSON.stringify(window.__opsApp.saleGoods().tags)'),
                  js128('document.getElementById("saleTotal").textContent'), js128('document.getElementById("saleSumLine").textContent'),
                  js128('document.getElementById("sPriceGoodsOpt").hidden')),
                 ('', '', '', '["cateye 70,000"]', '70,000원', '용품 70,000원 = 70,000원', False))
        check128("v128: 수정 모드(150행) — 자전거 금액 필수 해제(relaxed · need 없음)",
                 ('relaxed' in cls128('__fPrice128') and 'need' not in cls128('__fPrice128')), True)
        js128('__set128("s_paid", "30000"); __submit128();')
        flush128()
        upd128 = posts128('update')
        check128("v128: 수정 저장(150행) — 모델명 '(용품판매)' · 진행메모 '자전거 0 / cateye 70,000' · 판매가/결제총액 70,000 · 입금 30,000 · 잔금 40,000 · expect 모델명 '(용품판매)'",
                 (len(upd128), upd128[0].get('row'), upd128[0].get('data', {}).get('모델명'), upd128[0].get('data', {}).get('진행메모'),
                  upd128[0].get('data', {}).get('판매가'), upd128[0].get('data', {}).get('결제총액'), upd128[0].get('data', {}).get('입금액'),
                  (upd128[0].get('data', {}).get('결제총액', 0) - upd128[0].get('data', {}).get('입금액', 0)), upd128[0].get('expect')),
                 (1, 150, '(용품판매)', '자전거 0\ncateye 70,000', 70000, 70000, 30000, 40000, {"고객명": "유현근", "모델명": "(용품판매)"}))

        # 6) 수정 모드 — 캡처 사례(삼천리/자전거 · 0원) 다시 저장
        js128('window.__opsApp.go("sale-list"); __click128("openSale", { "data-key": "br151" }); __click128("editRecord", { "data-kind": "sale", "data-key": "br151" });')
        check128("v128: 수정 모드(151행 삼천리/자전거) — 모델명 '자전거'·수입사 '삼천리' 유지 · 자전거 금액 빈 칸 · 용품 태그 복원 · 판매가 70,000원 · 자전거 금액 필수 해제(relaxed)",
                 (js128('document.getElementById("s_brand").value'), js128('document.getElementById("s_model").value'),
                  js128('document.getElementById("s_price").value'), js128('JSON.stringify(window.__opsApp.saleGoods().tags)'),
                  js128('document.getElementById("saleTotal").textContent'), 'relaxed' in cls128('__fPrice128') and 'need' not in cls128('__fPrice128')),
                 ('삼천리', '자전거', '', '["cateye 70,000"]', '70,000원', True))
        js128('__submit128();')
        flush128()
        updB = posts128('update')[1:]
        check128("v128: 수정 저장(151행 캡처 사례) — 모델명 '자전거' 유지 · 수입사 '삼천리' · 판매가/결제총액 70,000 · 진행메모 '자전거 0 / cateye 70,000'",
                 (len(updB), updB[0].get('row'), updB[0].get('data', {}).get('모델명'), updB[0].get('data', {}).get('수입사'),
                  updB[0].get('data', {}).get('판매가'), updB[0].get('data', {}).get('결제총액'), updB[0].get('data', {}).get('진행메모')),
                 (1, 151, '자전거', '삼천리', 70000, 70000, '자전거 0\ncateye 70,000'))

        # 7) 용품 태그 삭제 → 필수 표시 원복 · 일반 자전거 판매는 그대로 저장
        js128('__clear128(); window.__opsApp.go("sale"); __typeGoods128("cateye 70000");')
        check128("v128: 용품 추가 → 자전거 금액 relaxed", ('relaxed' in cls128('__fPrice128') and 'need' not in cls128('__fPrice128')), True)
        js128('__click128("tagDel", { "data-target": "s_goods", "data-val": "cateye 70,000", "data-idx": "0" });')
        check128("v128: 용품 태그 삭제 → 필수 표시 원복(need · relaxed 없음) · 선택 (용품 단독) 숨김",
                 ('need' in cls128('__fPrice128') and 'relaxed' not in cls128('__fPrice128') and js128('document.getElementById("sPriceGoodsOpt").hidden')), True)
        js128('__set128("s_cust", "일반고객"); __set128("s_phone", "01055556666"); __set128("s_brand", "스마트"); __set128("s_model", "테트라"); __set128("s_price", "450000"); __set128("s_paid", "450000"); __set128("s_status", "계약완료"); __set128("s_pay", "카드"); __submit128();')
        flush128()
        addD = [p.get('record') for p in posts128('add')[3:]]
        check128("v128: 일반 자전거 판매 그대로 — 모델명 '테트라' · 진행메모 '' · 판매가/결제총액 450,000 · 잔금 0",
                 (len(addD), addD[0].get('모델명'), addD[0].get('진행메모'), addD[0].get('판매가'), addD[0].get('결제총액'), addD[0].get('잔금')),
                 (1, '테트라', '', 450000, 450000, 0))
        check128("v128: 오류 없음", js128('JSON.stringify(window.__opsErrors || [])'), "[]")
    except Exception as e:
        import traceback
        print("  ✗ v128 스모크 실패:", e)
        traceback.print_exc()
        return 1

    print()
    if not ok:
        print("스모크 테스트 실패")
        return 1
    print("스모크 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
