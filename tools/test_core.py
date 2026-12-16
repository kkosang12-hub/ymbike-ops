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
FILES = ["config.js", "data.js", "core.js", "app.js", "sw.js", "ymbike_ops_sync.gs"]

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

# --- 기록 수정 · _row · action:"update"
check("태그 나누기", js("K.tagsFrom('튜브교환, 변속세팅 , 블리딩').length"), 3)
check("태그 나누기: 숫자 콤마 유지", js("K.tagsFrom('타이어 25,000, 튜브')[0]"), "타이어 25,000")
check("태그 나누기: 숫자 콤마 뒤 항목 수", js("K.tagsFrom('타이어 25,000, 튜브').length"), 2)
check("태그 합치기", js("K.tagsJoin(['튜브교환','변속세팅','튜브교환'])"), "튜브교환, 변속세팅")
check("빈 태그", js("K.tagsFrom('').length"), 0)
check("행 번호 읽기", js("K.rowOf({_row: 15})"), 15)
check("행 번호 없음", js("K.rowOf({고객명:'가'})"), None)

# 최근 행 합치기 — _row 가 같은 행은 덮어쓰고, 새 행은 뒤에 붙인다
ctx.eval("var base=[{_row:2,고객명:'가',금액:100,__key:'br2'},{_row:3,고객명:'나',금액:200,__key:'br3'}];")
ctx.eval("var inc=[{_row:3,고객명:'나',금액:999,__key:'br3'},{_row:4,고객명:'다',금액:300,__key:'br4'}];")
ctx.eval("var mg=K.mergeByRow(base, inc);")
check("합치기 성공", js("mg.ok"), True)
check("합치기 변경 표시", js("mg.changed"), True)
check("합치기 길이", js("mg.list.length"), 3)
check("같은 행 덮어쓰기", js("mg.list[1].금액"), 999)
check("새 행 추가", js("mg.list[2].고객명"), "다")
check("키 유지", js("mg.list[1].__key"), "br3")
check("변경 없음", js("K.mergeByRow(mg.list, [{_row:3,고객명:'나',금액:999}]).changed"), False)
check("_row 없는 목록은 전체 필요", js("K.mergeByRow([{고객명:'가'}], inc).ok"), False)

# 대기 중인 수정 덮어 적용
ctx.eval("var patchRows=[{_row:7,고객명:'가',상태:'접수중',__key:'br7'}];")
check("수정 적용 행 수", js("K.applyRowPatch(patchRows, 7, {상태:'작업중',고객명:'나'})"), 1)
check("수정 적용 값", js("patchRows[0].상태 + '/' + patchRows[0].고객명"), "작업중/나")
check("다른 행은 그대로", js("K.applyRowPatch(patchRows, 8, {상태:'출고완료'})"), 0)

# 상태 변경이 들어갈 시트 열
check("정비 상태 열", js("K.statusField('repair','작업중').key"), "작업진행사항")
check("정비 상태 값(시트 표기)", js("K.statusField('repair','작업중').value"), "4.정비중")
check("정비 접수중→시트", js("K.statusToSheet('repair','접수중')"), "1.매장보유/발주")
check("정비 부품대기→시트", js("K.statusToSheet('repair','부품대기')"), "4.정비대기")
check("정비 출고대기→시트", js("K.statusToSheet('repair','출고대기')"), "6.통보/출고대기")
check("정비 출고완료→시트", js("K.statusToSheet('repair','출고완료')"), "7.출고/인수완료")
check("정비 이미 시트 표기면 그대로", js("K.statusToSheet('repair','7.출고/인수완료')"), "7.출고/인수완료")
check("판매 상태 열", js("K.statusField('sale','출고완료').key"), "구분")
check("판매 상담중→시트", js("K.statusToSheet('sale','상담중')"), "1.고객내방상담")
check("판매 계약완료→시트", js("K.statusToSheet('sale','계약완료')"), "2.담당자발주")
check("판매 입고대기→시트", js("K.statusToSheet('sale','입고대기')"), "3.입고대기")
check("판매 출고대기→시트", js("K.statusToSheet('sale','출고대기')"), "6.통보/출고대기")
check("업무 구분은 그대로", js("K.statusToSheet('task','3. 진행완료')"), "3. 진행완료")

# update 본문
ctx.eval("var up=K.updatePayload('repair', 15, {고객명:'홍'}, {고객명:'김', 모델명:'라빈'}, 'tok');")
check("update action", js("up.action"), "update")
check("update type", js("up.type"), "repair")
check("update row 숫자", js("up.row"), 15)
check("update data", js("up.data.고객명"), "홍")
check("update expect", js("up.expect.모델명"), "라빈")
check("update token", js("up.token"), "tok")
check("expect 정비", js("JSON.stringify(K.expectFields('repair',{고객명:'김',모델명:'라빈'}))"), '{"고객명":"김","모델명":"라빈"}')
check("expect 업무", js("K.expectFields('task',{진행업무:'재고 정리'}).진행업무"), "재고 정리")

# --- 부품 단가 · 자동 합산
ctx.eval("var PP={'튜브':15000,'타이어':45000,'브레이크 패드':20000};")
check("부품 단가 찾기", js("K.partPrice(PP,'튜브')"), 15000)
check("부품 단가 공백 무시", js("K.partPrice(PP,' 타이어 ')"), 45000)
check("단가 없는 부품은 0", js("K.partPrice(PP,'기타 부품')"), 0)
check("부품 합계", js("K.partsTotal(PP,['튜브','타이어','기타'])"), 60000)
check("빈 부품 합계", js("K.partsTotal(PP,[])"), 0)
check("단가 0인 부품", js("K.partsTotal({'튜브':0},['튜브'])"), 0)
check("기본 단가에 튜브·타이어 있음", js("K.partPrice(YMBIKE_OPS_CONFIG.partPrices,'튜브')>0 && K.partPrice(YMBIKE_OPS_CONFIG.partPrices,'타이어')>0"), True)
check("기본 단가: 타이어 20,000원", js("YMBIKE_OPS_CONFIG.partPrices['타이어']"), 20000)
check("기본 단가: 튜브 15,000원", js("YMBIKE_OPS_CONFIG.partPrices['튜브']"), 15000)
check("기본 단가 개수", js("Object.keys(YMBIKE_OPS_CONFIG.partPrices).length>=8"), True)

# --- 태그에 직접 적은 금액 읽기 (parsePartTagPrice)
check("태그 금액: 타이어 25000", js("K.parsePartTagPrice('타이어 25000',PP)"), 25000)
check("태그 금액: 타이어 25,000", js("K.parsePartTagPrice('타이어 25,000',PP)"), 25000)
check("태그 금액: 타이어 25,000원", js("K.parsePartTagPrice('타이어 25,000원',PP)"), 25000)
check("태그 금액: 안장 35000원", js("K.parsePartTagPrice('안장 35000원',PP)"), 35000)
check("태그 금액: 페달 2.5만", js("K.parsePartTagPrice('페달 2.5만',PP)"), 25000)
check("태그 금액: 페달 2.5만원", js("K.parsePartTagPrice('페달 2.5만원',PP)"), 25000)
check("태그 금액: 케이블 3만원", js("K.parsePartTagPrice('케이블 3만원',PP)"), 30000)
check("태그 금액: 공임 3만", js("K.parsePartTagPrice('공임 3만',PP)"), 30000)
check("태그 금액: 케이블 5000", js("K.parsePartTagPrice('케이블 5000',PP)"), 5000)
check("태그 금액: 브레이크 패드 1500", js("K.parsePartTagPrice('브레이크 패드 1500',PP)"), 1500)
check("태그 금액: 가운뎃점 구분(타이어·25000)", js("K.parsePartTagPrice('타이어·25000',PP)"), 25000)
check("태그 금액: 콜론 구분(타이어:25000)", js("K.parsePartTagPrice('타이어:25000',PP)"), 25000)
check("태그 금액 아님: 내부튜브 27.5", js("K.parsePartTagPrice('내부튜브 27.5',PP)"), 0)
check("태그 금액 아님: 타이어 700x28c", js("K.parsePartTagPrice('타이어 700x28c',PP)"), 0)
check("태그 금액 아님: 튜브 26", js("K.parsePartTagPrice('튜브 26',PP)"), 0)
check("태그 금액 없으면 설정 단가: 타이어", js("K.parsePartTagPrice('타이어',PP)"), 45000)
check("태그 금액 없으면 설정 단가: 튜브", js("K.parsePartTagPrice('튜브',PP)"), 15000)
check("태그 금액 섞인 합계", js("K.partsTotal(PP,['타이어 25000','튜브','페달 2.5만','내부튜브 27.5'])"), 65000)
check("붙여쓴 금액: 타이어25000", js("K.parsePartTagPrice('타이어25000',PP)"), 25000)
check("붙여쓴 금액: 안장35000원", js("K.parsePartTagPrice('안장35000원',PP)"), 35000)
check("붙여쓴 금액: 페달2.5만", js("K.parsePartTagPrice('페달2.5만',PP)"), 25000)
check("붙여쓴 금액: 타이어25,000원", js("K.parsePartTagPrice('타이어25,000원',PP)"), 25000)
check("붙여쓴 금액 아님: 튜브26", js("K.parsePartTagPrice('튜브26',PP)"), 0)
check("붙여쓴 금액 아님: 700x28c", js("K.parsePartTagPrice('700x28c',PP)"), 0)
check("붙여쓴 금액 아님: 타이어700x28c", js("K.parsePartTagPrice('타이어700x28c',PP)"), 0)
check("붙여쓴 금액 아님: 내부튜브27.5", js("K.parsePartTagPrice('내부튜브27.5',PP)"), 0)
check("붙여쓴 금액 섞인 합계", js("K.partsTotal(PP,['타이어25000','튜브','페달2.5만'])"), 65000)

# --- 정비동의서 타임스탬프 해석 · 동의 판별
check("동의서 시각: 오후 6시", js("K.parseStamp('2026. 12. 15 오후 6:01:25').timeFull"), "18:01:25")
check("동의서 날짜", js("K.parseStamp('2026. 12. 15 오후 6:01:25').date"), "2026-12-15")
check("동의서 시각: 오전 9시", js("K.parseStamp('2026. 5. 21 오전 9:05').time"), "09:05")
check("동의서 시각: 오전 12시 = 00시", js("K.parseStamp('2026. 5. 21 오전 12:05:00').timeFull"), "00:05:00")
check("동의서 시각: 오후 12시 = 12시", js("K.parseStamp('2026. 5. 21 오후 12:30:00').timeFull"), "12:30:00")
check("동의서 시각: ISO 날짜만", js("K.parseStamp('2026-12-15 00:00:00').date"), "2026-12-15")
check("동의서 시각: 잘못된 값", js("K.parseStamp('')"), None)
check("동의 판별: 동의합니다", js("K.isAgreed('동의합니다')"), True)
check("동의 판별: 빈칸", js("K.isAgreed('')"), False)
check("동의 판별: 미동의", js("K.isAgreed('미동의')"), False)
check("공개 data.js 에 동의서 고객정보 없음", js("!D.consent"), True)

print()
if fails:
    print(f"실패 {len(fails)} / 검사 {checks}")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print(f"전부 통과 · 검사 {checks}건")
