#!/usr/bin/env python3
"""app.js 화면 조립 스모크 테스트 — 진짜 브라우저 없이 가짜 DOM 으로 render() 를 돌려
   v54 정비 접수 화면(접수 폼 + 하단 정비 내역 패널)이 오류 없이 그려지고,
   버튼(접수 폼 접기 · 정비 내역 펼치기 · 자동 접기)이 상태를 바꾸는지 확인한다.

실행: cd tools && python3 dom_smoke.py
"""
import os
import sys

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
    check("접수 폼 접기 버튼", 'data-act="repairForm"' in html and '접수 폼 접기 ▴' in html, True)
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

    # ④ 접수 폼만 수동으로 접기/펴기
    try:
        ctx.eval('__click("repairForm")')
    except Exception as e:
        print("  ✗ 접수 폼 접기 실패:", e)
        return 1
    check("수동으로 폼 접기", "is-folded" in js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")'), True)
    ctx.eval('__click("repairForm")')
    check("수동으로 폼 펴기", "is-folded" in js('Object.keys(document.getElementById("rpFormCard").__cls).join(",")'), False)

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
        for f in ["f_price", "f_disc", "f_deposit", "f_part", "f_item"]:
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

    print()
    if not ok:
        print("스모크 테스트 실패")
        return 1
    print("스모크 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
