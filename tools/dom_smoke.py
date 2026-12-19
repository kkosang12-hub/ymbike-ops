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
    hasAttribute: function (k) { return k === "data-act"; }, focus: function () { }, removeChild: function () { }, appendChild: function () { }
  };
  btn.closest = function (sel) { return sel === "[data-act]" ? btn : null; };
  btn.parentNode = null;
  var ev = { target: btn, preventDefault: function () { }, stopPropagation: function () { } };
  (__docOn.click || []).forEach(function (fn) { fn(ev); });
  return btn;
}
""")

    print("v54 화면 조립 스모크 테스트")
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

    print()
    if not ok:
        print("스모크 테스트 실패")
        return 1
    print("스모크 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
