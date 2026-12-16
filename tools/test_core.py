#!/usr/bin/env python3
"""core.js 계산 로직 검증 — quickjs로 실제 JS를 돌려 확인한다.

실행: cd tools && python3 test_core.py
"""
import json
import os
import re
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
FILES = ["config.js", "data.js", "core.js", "app.js", "sw.js"]

fails = []
checks = 0


def check(name, got, want):
    global checks
    checks += 1
    if got != want:
        fails.append(f"{name}: got {got!r} want {want!r}")
        print(f"  ✗ {name}  got={got!r} want={want!r}")
    else:
        print(f"  ✓ {name}")


print("1) 문법 검사")
ctx = quickjs.Context()
for f in FILES:
    src = open(os.path.join(ROOT, f), encoding="utf-8").read()
    try:
        ctx.eval("(function(){" + src + "\n})")  # 컴파일만 (실행 안 함)
        print(f"  ✓ {f}")
    except Exception as e:
        fails.append(f"syntax {f}: {e}")
        print(f"  ✗ {f}: {e}")

print("1-2) 공개 배포본에 웹 앱 주소·실제 토큰 없음")
LEAK_URL = re.compile(r"macros/s/[A-Za-z0-9_-]{20,}")
LEAK_TOK = re.compile(r"token=[A-Za-z0-9_-]{16,}")
for f in FILES:
    src = open(os.path.join(ROOT, f), encoding="utf-8").read()
    check(f"웹 앱 주소 없음 ({f})", bool(LEAK_URL.search(src)), False)
    check(f"토큰 값 없음 ({f})", bool(LEAK_TOK.search(src)), False)

print("2) core.js 로드 + 계산 검증")
ctx.eval("var window = globalThis;")
for f in ["config.js", "data.js", "core.js"]:
    ctx.eval(open(os.path.join(ROOT, f), encoding="utf-8").read())
ctx.eval("var K = OpsCore;")


def js(expr):
    return ctx.eval(expr)


# --- 금액 계산
check("공임+부품-할인", js("K.repairTotals({공임:10000,부품비:5000,할인:2000}).total"), 13000)
check("선금 잔액", js("K.repairTotals({공임:10000,부품비:5000,할인:2000,선금:3000}).rest"), 10000)
check("선금 초과 거스름돈", js("K.repairTotals({공임:10000,부품비:0,할인:0,선금:15000}).change"), 5000)
check("할인 상한", js("K.repairTotals({공임:1000,부품비:0,할인:9999}).total"), 0)
check("판매 총액", js("K.saleTotals({판매가:320000,할인:20000}).total"), 300000)
check("판매 잔금", js("K.saleTotals({판매가:320000,할인:20000,입금:100000}).rest"), 200000)
check("판매 거스름돈", js("K.saleTotals({판매가:100000,할인:0,입금:120000}).change"), 20000)

# --- 정비 금액 한 칸(공임·부품 구분 없이) 으로도 계산이 맞는지
check("정비 금액 한 칸", js("K.repairTotals({공임:15000,할인:0,선금:0}).total"), 15000)
check("정비 금액 한 칸 + 할인·선금", js("K.repairTotals({공임:30000,할인:5000,선금:10000}).rest"), 15000)
check("정비 금액 천원 단위 합산", js("K.repairTotals({공임:1000,할인:0,선금:0}).total"), 1000)

# --- 숫자·표기
check("콤마", js("K.comma(1234567)"), "1,234,567")
check("원 표기", js("K.won(15000)"), "15,000원")
check("숫자 추출", js("K.num('15,000원')"), 15000)
check("만 단위", js("K.man(21650500)"), "2,165만")
check("전화 포맷", js("K.phone('01028894306')"), "010-2889-4306")
check("전화 포맷(하이픈)", js("K.phone('010-2886-1266')"), "010-2886-1266")

# --- 날짜
check("D-day 0", js("K.ddayText('2026-12-16','2026-12-16')"), "D-DAY")
check("D-3", js("K.ddayText('2026-12-19','2026-12-16')"), "D-3")
check("D+2", js("K.ddayText('2026-12-14','2026-12-16')"), "D+2")
check("날짜 더하기", js("K.addDays('2026-12-31',1)"), "2027-01-01")

# --- 검색 / 정렬
rows = [
    {"이름": "나", "금액": 1000, "날짜": "2026-12-01", "재고": 2},
    {"이름": "가", "금액": 5000, "날짜": "2026-12-15", "재고": 9},
    {"이름": "다", "금액": 3000, "날짜": "2026-11-20", "재고": 0},
]
ctx.set("rows", json.dumps(rows, ensure_ascii=False))
ctx.eval("var R = JSON.parse(rows);")
check("검색(이름)", js("K.search(R,'다',['이름']).length"), 1)
check("검색(다중어)", js("K.search(R,'가 5000',['이름','금액']).length"), 1)
check("검색(빈어)", js("K.search(R,'',['이름']).length"), 3)
check("최신순", js("K.sortList(R,'new',{date:'날짜'})[0].이름"), "가")
check("오래된순", js("K.sortList(R,'old',{date:'날짜'})[0].이름"), "다")
check("금액높은순", js("K.sortList(R,'amount',{money:'금액',date:'날짜'})[0].이름"), "가")
check("재고많은순", js("K.sortList(R,'stock',{stock:'재고',name:'이름'})[0].이름"), "가")
check("이름순", js("K.sortList(R,'name',{name:'이름'})[0].이름"), "가")

# --- 재고
ctx.eval("var inv=[{__key:'b0','1층':1,'복층':2,'2층조립':0,'4층박스':3,카테고리:'로드'}];")
check("재고 합계", js("K.stockOf(inv[0]).총재고"), 6)
check("재고 음수 방지", js("K.stockOf(inv[0],{'1층':-5})['1층']"), 0)
check("재고 조정 반영", js("K.stockOf(inv[0],{'1층':2}).총재고"), 8)
check("재고 요약", js("K.stockSummary(inv,{'b0':{'복층':-1}}).total"), 5)
check("위치별 요약", js("K.stockSummary(inv,{}).byLoc['4층박스']"), 3)

# --- 월별 집계
ctx.eval("var recs=[{d:'2026-10-05',v:1000},{d:'2026-10-20',v:2000},{d:'2026-12-01',v:500}];")
check("6개월 시리즈 길이", js("K.monthSeries(recs,'d','v',6,'2026-12-16').length"), 6)
check("10월 합계", js("K.monthSeries(recs,'d','v',6,'2026-12-16').filter(function(x){return x.key==='2026-10'})[0].value"), 3000)
check("건수", js("K.monthSeries(recs,'d','v',6,'2026-12-16').filter(function(x){return x.key==='2026-10'})[0].count"), 2)

# --- 자동완성 순위
ctx.eval("var L=['튜브교환','뒷 튜브 교체','변속세팅','블리딩'];")
check("앞글자 우선", js("K.rank(L,'튜브',3)[0]"), "튜브교환")
check("공백 무시", js("K.rank(L,'뒷튜브',3)[0]"), "뒷 튜브 교체")
check("결과 수 제한", js("K.rank(L,'',2).length"), 2)

# --- 실제 내장 데이터로 확인
ctx.eval("var D=YMBIKE_DATA;")
check("내장 정비 건수", js("D.repair.length"), 1014)
check("내장 판매 건수", js("D.sales.length"), 139)
check("내장 재고 모델", js("D.inventory.length"), 514)
check("내장 총 재고", js("D.inventory.reduce(function(s,r){return s+r[10];},0)"), 980)
check("전화번호 가림 확인", js("D.repair.some(function(r){return /01\\d-\\*\\*\\*\\*-/.test(r[10]);})"), True)
check("원본 전화번호 노출 없음", js("/01[016789]-?\\d{3,4}-?\\d{4}/.test(JSON.stringify(D))"), False)

print()
if fails:
    print(f"실패 {len(fails)} / 검사 {checks}")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print(f"전부 통과 · 검사 {checks}건")
