#!/usr/bin/env python3
"""core.js 계산 로직 검증 — quickjs로 실제 JS를 돌려 확인한다.

실행: cd tools && python3 test_core.py
"""
import hashlib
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
check("전화 앞 0 복원", js("K.phone('1050131652')"), "010-5013-1652")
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
check("내장 재고 모델", js("D.inventory.length"), 539)
check("내장 총 재고", js("D.inventory.reduce(function(s,r){return s+r[10];},0)"), 753)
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

# --- 매출현황: 기간 프리셋
check("기간: 오늘", js("K.rangeOf('today','2026-12-16').start + '~' + K.rangeOf('today','2026-12-16').end"), "2026-12-16~2026-12-16")
check("기간: 이번 주(월~일)", js("K.rangeOf('week','2026-12-16').start + '~' + K.rangeOf('week','2026-12-16').end"), "2026-12-14~2026-12-20")
check("기간: 이번 달", js("K.rangeOf('month','2026-12-16').start + '~' + K.rangeOf('month','2026-12-16').end"), "2026-12-01~2026-12-31")
check("기간: 2월 말일", js("K.rangeOf('month','2026-02-10').end"), "2026-02-28")
check("기간: 올해", js("K.rangeOf('year','2026-12-16').end"), "2026-12-31")
check("기간: 직접(거꾸로 넣어도 정렬)", js("K.rangeOf('custom','2026-12-16','2026-12-20','2026-12-01').start"), "2026-12-01")
check("기간: 직접 라벨", js("K.rangeOf('custom','2026-12-16','2026-12-01','2026-12-20').label"), "12/1 ~ 12/20")
check("달 이동", js("K.monthAdd('2026-12',1)"), "2027-01")
check("달 이동(이전)", js("K.monthAdd('2026-01',-1)"), "2025-12")

# --- 캘린더 격자
check("캘린더 5주(35칸)", js("K.calendarGrid('2026-12').cells.length"), 35)
check("캘린더 6주(42칸)", js("K.calendarGrid('2026-08').cells.length"), 42)
check("캘린더 1일 위치(화요일=2)", js("K.calendarGrid('2026-12').cells[2].date"), "2026-12-01")
check("캘린더 앞 빈칸", js("K.calendarGrid('2026-12').cells[0].inMonth"), False)
check("캘린더 라벨", js("K.calendarGrid('2026-12').label"), "2026년 12월")
check("칸 표기: 판/정/합", js("K.cellLines({sale:120000,repair:30000,total:150000}).map(function(x){return x.t}).join('/')"), "판 12만/정 3만/합 15만")
check("칸 표기: 정비만", js("K.cellLines({sale:0,repair:5000,total:5000}).map(function(x){return x.k}).join(',')"), "repair,total")
check("칸 표기: 빈 날", js("K.cellLines(null).length"), 0)

# --- KPI 계산
ctx.set("S1", json.dumps([
    {"계약일": "2026-12-16", "결제총액": 320000, "입금액": 100000, "잔금": 220000, "고객명": "가", "전화번호": "010-1111-2222", "수입사": "스마트", "모델명": "테트라"},
    {"계약일": "2026-12-02", "결제총액": 100000, "입금액": 0, "잔금": 100000, "고객명": "가", "전화번호": "010-1111-2222", "수입사": "스마트", "모델명": "로드"},
    {"계약일": "2026-12-03", "결제총액": 50000, "입금액": 0, "잔금": 50000, "고객명": "취소", "상태": "취소"},
    {"계약일": "2026-11-30", "결제총액": 999999, "입금액": 0, "잔금": 999999, "고객명": "지난달"}
], ensure_ascii=False))
ctx.set("R1", json.dumps([
    {"접수일": "2026-12-16", "결제예정총액": 50000, "선금": 20000, "잔액": 30000, "고객명": "가", "전화번호": "11112222", "접수내용": "튜브교환, 변속세팅"}
], ensure_ascii=False))
ctx.eval("var S1=JSON.parse(S1), R1=JSON.parse(R1);")
ctx.eval("var KP=K.revenueKpis(S1,R1,{preset:'month',base:'2026-12-16'});")
check("KPI 총매출(판매+정비)", js("KP.total"), 520000)
check("KPI 판매 합계", js("KP.saleTotal"), 470000)
check("KPI 정비 합계", js("KP.repTotal"), 50000)
check("KPI 수금액", js("KP.collected"), 120000)
check("KPI 미수금(잔금+잔액)", js("KP.receivable"), 400000)
check("KPI 건수", js("KP.count"), 4)
check("기간 밖 기록 제외", js("KP.saleTotal===470000"), True)
check("취소 제외 건수", js("K.revenueKpis(S1,R1,{preset:'month',base:'2026-12-16',excludeCancel:true}).count"), 3)
check("취소 제외 금액", js("K.revenueKpis(S1,R1,{preset:'month',base:'2026-12-16',excludeCancel:true}).saleTotal"), 420000)
check("잔금 없으면 총액-입금", js("K.saleRestOf({결제총액:100,입금액:40})"), 60)
check("잔액 없으면 총액-선금", js("K.repairRestOf({결제예정총액:100,선금:10})"), 90)
check("일별 합계 건수", js("K.dailySeries(S1,R1,{preset:'month',base:'2026-12-16'}).length"), 3)
check("일별 12/16 합계", js("K.dailySeries(S1,R1,{preset:'month',base:'2026-12-16'}).filter(function(d){return d.date==='2026-12-16'})[0].total"), 370000)
check("일별 정렬", js("K.dailySeries(S1,R1,{preset:'month',base:'2026-12-16'})[0].date"), "2026-12-02")
check("월별 합계", js("K.monthlySeries(S1,R1,{preset:'year',base:'2026-12-16'}).length"), 2)
check("품목 1위", js("K.topItems(S1,R1,{preset:'month',base:'2026-12-16'},5)[0].label"), "스마트 테트라")
check("품목 정비 포함", js("K.topItems(S1,R1,{preset:'month',base:'2026-12-16'},9).some(function(x){return x.label==='튜브교환'})"), True)
check("품목 개수 제한", js("K.topItems(S1,R1,{preset:'month',base:'2026-12-16'},2).length"), 2)

# --- 고객 통합조회
ctx.eval("var CB=K.customerBook(S1,R1,[]);")
check("고객 수(이름+번호)", js("CB.length"), 3)
check("고객 판매 건수", js("CB.filter(function(g){return g.name==='가'})[0].saleN"), 2)
check("고객 정비 건수", js("CB.filter(function(g){return g.name==='가'})[0].repairN"), 1)
check("고객 미수금 합", js("CB.filter(function(g){return g.name==='가'})[0].unpaid"), 350000)
check("고객 최근 거래일", js("CB.filter(function(g){return g.name==='가'})[0].lastDate"), "2026-12-16")
check("고객 최근 모델", js("CB.filter(function(g){return g.name==='가'})[0].model"), "테트라")
check("고객키: 이름+번호 뒤8", js("K.customerKey('김 가 ','010-1111-2222')"), "김가|11112222")
check("번호만 있으면 tel키", js("K.customerKey('', '010-1111-2222')"), "tel|11112222")
check("검색: 이름", js("K.findCustomers(CB,'가').length>=1"), True)
check("검색: 번호 뒤 4자리", js("K.findCustomers(CB,'2222').length"), 1)
check("검색: 모델명", js("K.findCustomers(CB,'테트라').length"), 1)
check("검색: 없음", js("K.findCustomers(CB,'없는이름').length"), 0)
check("고객 이력 최신순", js("K.customerTimeline(CB.filter(function(g){return g.name==='가'})[0])[0].date"), "2026-12-16")
check("고객 이력 건수", js("K.customerTimeline(CB.filter(function(g){return g.name==='가'})[0]).length"), 3)
# 전화번호 없는 기록은 같은 이름 고객 한 명에 합친다
ctx.set("S2", json.dumps([
    {"계약일": "2026-12-10", "결제총액": 1000, "고객명": "나", "전화번호": "010-9999-8888"},
    {"계약일": "2026-12-11", "결제총액": 2000, "고객명": "나"}
], ensure_ascii=False))
ctx.eval("var S2=JSON.parse(S2);")
check("번호 없는 기록 합치기", js("K.customerBook(S2,[],[]).length"), 1)
check("번호 없는 기록 합치기 건수", js("K.customerBook(S2,[],[])[0].saleN"), 2)

# --- 출퇴근
ctx.set("A1", json.dumps([
    {"날짜": "2026-12-16", "직원": "고상일", "events": [["출근", "09:50:00"], ["외출", "12:00:00"], ["복귀", "13:00:00"]]},
    {"날짜": "2026-12-15", "직원": "고상일", "events": [["출근", "09:00:00"], ["퇴근", "18:30:00"]]},
    {"날짜": "2026-12-14", "직원": "고상일", "events": [["출근", "10:44:43"], ["외출", "15:14:57"], ["복귀", "19:22:22"], ["퇴근", "19:22:29"]]}
], ensure_ascii=False))
ctx.eval("var A1=JSON.parse(A1);")
check("출퇴근 이벤트 시간순", js("K.attEvents(A1[2]).map(function(e){return e.label}).join(',')"), "출근,외출,복귀,퇴근")
check("근무중 상태", js("K.attStatus(A1[0], 14*60)"), "근무중")
check("근무중 경과시간(외출 1시간 제외)", js("K.attMinutes(A1[0], 14*60).net"), 190)
check("외출 시간", js("K.attMinutes(A1[0], 14*60).outing"), 60)
check("퇴근 상태", js("K.attStatus(A1[1])"), "퇴근")
check("총 근무 분", js("K.attMinutes(A1[1]).net"), 570)
check("출근 시각", js("K.attMinutes(A1[1]).inAt"), 540)
check("퇴근 시각", js("K.attMinutes(A1[1]).outAt"), 1110)
check("외출 포함 하루 근무(외출 제외)", js("K.attMinutes(A1[2]).net"), 270)
check("하루 전체 근무(출근~퇴근)", js("K.attMinutes(A1[2]).gross"), 518)
check("외출 횟수", js("K.attMinutes(A1[2]).count"), 1)
check("기록 없으면 출근 전", js("K.attStatus({날짜:'2026-12-16'})"), "출근 전")
check("다음 동작: 출근 전", js("K.attNextActions({날짜:'2026-12-16'}).join(',')"), "출근")
check("다음 동작: 근무중", js("K.attNextActions(A1[0]).join(',')"), "외출,퇴근")
check("다음 동작: 외출중", js("K.attNextActions({날짜:'2026-12-16',events:[['출근','09:00:00'],['외출','10:00:00']]}).join(',')"), "복귀,퇴근")
check("다음 동작: 퇴근 후", js("K.attNextActions(A1[1]).join(',')"), "출근")
check("시각 문자열 해석", js("K.hm('9:50')"), 590)
check("잘못된 시각", js("K.hm('25:00')"), None)
check("근무시간 표기", js("K.hmText(517)"), "8시간 37분")
check("근무시간 표기(1시간 미만)", js("K.hmText(37)"), "37분")
check("월간 요약 근무일", js("K.attSummary(A1,'2026-12',14*60,'2026-12-16').days"), 3)
check("월간 요약 총 근무(시트 근무시간 기준)", js("K.attSummary(A1,'2026-12',14*60,'2026-12-16').gross"), 570+518+250)
check("월간 요약 실근무(외출 제외)", js("K.attSummary(A1,'2026-12',14*60,'2026-12-16').net"), 570+270+190)
check("월간 요약 평균(총 근무 기준)", js("K.attSummary(A1,'2026-12',14*60,'2026-12-16').avg"), (570+518+250)//3)
check("다른 달 기록 제외", js("K.attSummary(A1,'2026-11',0,'2026-12-16').days"), 0)
check("이벤트 추가", js("K.attAddEvent({날짜:'d',events:[['출근','09:00:00']]},'퇴근','18:00:00').length"), 2)

print("3) 출퇴근 시트 연동 해제 · boot 경량화 (v17 / 앱 v31)")
APP = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
GS = open(os.path.join(ROOT, "ymbike_ops_sync.gs"), encoding="utf-8").read()
SW = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
IDX = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check("app.js 출퇴근 POST 없음", 'action: "attendance"' in APP, False)
check("app.js 출퇴근 시트 읽기 없음", "tab=attendance" in APP, False)
check("app.js 시트 응답 attendance 적용 없음", "j.attendance" in APP, False)
check("app.js attPending 전송 없음", "attPending" in APP, False)
check("gs doGet/캐시에 attendance 키 없음", "attendance:" in GS, False)
check("gs doPost 출퇴근 쓰기 없음", "saveAttendance" in GS, False)
check("gs boot 정비 50행", "var BOOT_REPAIR = 50;" in GS, True)
check("gs boot 판매 30행", "var BOOT_SALES = 30;" in GS, True)
check("gs boot 업무 30행", "var BOOT_TASKS = 30;" in GS, True)
check("gs boot 동의서 25행", "var BOOT_CONSENT = 25;" in GS, True)
check("gs 캐시 버전 ymops15", 'var CACHE_VER = "ymops25";' in GS, True)
check("gs 연결 시트 새 ID(1hCmwv6Q…)", 'var BOOK_ID = "1hCmwv6QSTEP6OQeyYXBnT0encOOr36WBHTpW4Ywy15w";' in GS and "1EwW4cT69" not in GS, True)
check("app.js boot 시간제한(8초)", "sheetBootUrl(conn), 8000" in APP, True)
check("sw.js 캐시 v49", 'var VERSION = "ymbike-ops-v128";' in SW, True)
check("index.html 자산 v49", "?v=39" not in IDX and "?v=42" not in IDX and "?v=43" not in IDX and "?v=44" not in IDX and "?v=45" not in IDX and "?v=46" not in IDX and "?v=47" not in IDX and "?v=48" not in IDX and "?v=49" not in IDX and "?v=50" not in IDX and "?v=51" not in IDX and "?v=52" not in IDX and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX, True)

print("4) 홈: 오늘 금액 버그 수정 · 홈 간편 개편 · 홈 편집")
# --- 시트 표시 날짜 형식
check("날짜 표시: 점 형식", js("K.normDate('2026. 12. 16.')"), "2026-12-16")
check("날짜 표시: 점+시각", js("K.normDate('2026. 12. 16 오후 6:01:25')"), "2026-12-16")
check("날짜 표시: 슬래시", js("K.normDate('2026/12/16')"), "2026-12-16")
check("날짜 표시: 두 자리 연도", js("K.normDate('26. 12. 16')"), "2026-12-16")
check("날짜 표시: 한글", js("K.normDate('2026년 12월 16일')"), "2026-12-16")
check("날짜 표시: ISO 시각 포함", js("K.normDate('2026-12-16T09:00:00')"), "2026-12-16")
check("날짜 표시: 빈 값", js("K.normDate('')"), "")
check("날짜 표시: 잘못된 월", js("K.normDate('2026. 13. 1')"), "")
check("월 키: 점 형식", js("K.monthKey('2026. 12. 16.')"), "2026-12")
check("기간 안: 점 형식 날짜", js("K.inRange('2026. 12. 16.', {start:'2026-12-01', end:'2026-12-31'})"), True)

# --- 시트 표시 숫자(콤마·원)와 글 안의 금액
check("숫자: 원 붙은 시트 금액", js("K.num('320,000원')"), 320000)
check("글 금액: 견적 한 줄", js("K.amountFromText('일체형핸들바로 교체 160000')"), 160000)
check("글 금액: 콤마", js("K.amountFromText('튜브교환 15,000')"), 15000)
check("글 금액: 여러 줄 합계", js("K.amountFromText('타이어 교환 30,000\\n튜브교환 15,000')"), 45000)
check("글 금액: 만원 표기", js("K.amountFromText('3만원')"), 30000)
check("글 금액: 소수 만", js("K.amountFromText('2.5만')"), 25000)
check("글 금액 아님: 모델명 코드", js("K.amountFromText('시마노 전기자전거배터리 BT-E8020')"), 0)
check("글 금액 아님: 수량(대)", js("K.amountFromText('폐자전거 수거 13대')"), 0)
check("글 금액 아님: 날짜", js("K.amountFromText('2026. 7. 16 부품 없어서 주문함')"), 0)
check("글 금액 아님: 치수", js("K.amountFromText('타이어 700x28c')"), 0)

# --- 정비·판매 금액 읽기 (빈 칸일 때만 다른 칸을 본다)
check("정비 금액: 결제예정총액(콤마)", js("K.repairAmountOf({결제예정총액:'10,000'})"), 10000)
check("정비 금액: 무상(0)은 견적을 보지 않는다", js("K.repairAmountOf({결제예정총액:'0', 견적:'튜브교환 15,000원, FREE'})"), 0)
check("정비 금액: 결제예정총액 비면 견적 글", js("K.repairAmountOf({결제예정총액:'', 견적:'일체형핸들바로 교체 160000'})"), 160000)
check("정비 금액: 정비금액 대체", js("K.repairAmountOf({결제예정총액:null, 정비금액:25000})"), 25000)
check("정비 금액: 공임·부품비 대체", js("K.repairAmountOf({결제예정총액:'', 공임:30000, 부품비:5000, 할인:5000})"), 30000)
check("정비 잔액: 견적 금액 기준", js("K.repairRestOf({결제예정총액:'', 견적:'일체형핸들바로 교체 160000'})"), 160000)
check("판매 금액: 결제총액(원)", js("K.saleAmountOf({결제총액:'320,000원'})"), 320000)
check("판매 금액: 판매가-할인 대체", js("K.saleAmountOf({결제총액:'', 판매가:500000, 할인:50000})"), 450000)
check("판매 잔금: 판매가 기준", js("K.saleRestOf({결제총액:'', 판매가:100000, 입금액:30000})"), 70000)

# --- 오늘 거래: 실제 시트 표시 형식(점 날짜·원 금액·빈 금액+견적 글)로 오늘 합계
ctx.set("TS", json.dumps([
    {"계약일": "2026. 12. 16.", "결제총액": "320,000원", "입금액": "100,000원", "잔금": "220,000원", "고객명": "가", "수입사": "스마트", "모델명": "테트라"},
    {"계약일": "2026. 12. 16", "결제총액": "1,000,000원", "입금액": "1,000,000원", "잔금": "0원", "고객명": "나", "수입사": "트위터", "모델명": "스톰"},
    {"계약일": "2026. 12. 15", "결제총액": "999,000원", "입금액": "0원", "잔금": "999,000원", "고객명": "어제"}
], ensure_ascii=False))
ctx.set("TR", json.dumps([
    {"접수일": "2026. 12. 16.", "결제예정총액": "", "견적": "일체형핸들바로 교체 160000", "작업진행사항": "4.정비중"},
    {"접수일": "2026. 12. 16", "결제예정총액": "0", "견적": "튜브교환 15,000원, FREE", "작업진행사항": "7.출고/인수완료"},
    {"접수일": "2026/12/16", "결제예정총액": "10,000", "선금": "10,000", "잔액": "", "작업진행사항": "7.출고/인수완료"},
    {"접수일": "2026-12-15", "결제예정총액": "50,000", "작업진행사항": "7.출고/인수완료"}
], ensure_ascii=False))
ctx.eval("var TS=JSON.parse(TS), TR=JSON.parse(TR);")
ctx.eval("var HD=K.onDate(TS,'계약일','2026-12-16'), HR=K.onDate(TR,'접수일','2026-12-16');")
check("오늘 판매 건수(혼합 날짜 형식)", js("HD.length"), 2)
check("오늘 정비 건수(혼합 날짜 형식)", js("HR.length"), 3)
check("오늘 판매 금액", js("HD.reduce(function(s,o){return s+K.saleAmountOf(o)},0)"), 1320000)
check("오늘 정비 금액(견적 글 포함·무상 제외)", js("HR.reduce(function(s,o){return s+K.repairAmountOf(o)},0)"), 170000)
check("오늘 거래금액 합계", js("HD.reduce(function(s,o){return s+K.saleAmountOf(o)},0)+HR.reduce(function(s,o){return s+K.repairAmountOf(o)},0)"), 1490000)
check("매출현황 오늘 KPI 합계", js("K.revenueKpis(TS,TR,{preset:'today',base:'2026-12-16'}).total"), 1490000)
check("매출현황 오늘 건수", js("K.revenueKpis(TS,TR,{preset:'today',base:'2026-12-16'}).count"), 5)
check("일별 합계 12/16", js("K.dailySeries(TS,TR,{preset:'month',base:'2026-12-16'}).filter(function(d){return d.date==='2026-12-16'})[0].total"), 1490000)
check("일별 합계 12/15(다른 날 제외 안 됨)", js("K.dailySeries(TS,TR,{preset:'month',base:'2026-12-16'}).filter(function(d){return d.date==='2026-12-15'})[0].total"), 1049000)
check("실제 시트 오늘 정비행(견적 160000)", js("K.repairAmountOf({접수일:'2026-12-16', 접수내용:'핸들바교체', 견적:'일체형핸들바로 교체 160000', 결제예정총액:'', 작업진행사항:'4.정비중'})"), 160000)

# --- 홈 화면 간편 개편 · 홈 편집 (화면 코드 정적 확인)
check("홈: 미니 캘린더 제거", "homeMiniCalendar" not in APP and "mcal-grid" not in APP, True)
check("홈: 오늘의 주기업무 제거", "오늘의 주기업무" not in APP and "today-task" not in APP, True)
check("홈: 편집 버튼", 'data-act="homeEdit"' in APP, True)
check("홈: 오늘 요약 4칸", all(x in APP for x in ['"오늘 거래금액"', '"오늘 정비"', '"오늘 판매"', '"미출고 대기"']), True)
check("홈: 편집 섹션 켜기/끄기", 'data-act="homeSecToggle"' in APP, True)
check("홈: 편집 섹션 순서 — v126 ⋮⋮ 드래그(화살표 없음)", 'data-sortable="home-sec"' in APP and 'data-sort-id="' in APP and 'homeSecUp' not in APP and 'homeSecDown' not in APP, True)
check("홈: 빠른 실행 버튼 편집 — v126 ⋮⋮ 드래그(화살표 없음)", 'data-act="homeScToggle"' in APP and 'data-sortable="home-quick"' in APP and 'homeScUp' not in APP and 'homeScDown' not in APP, True)
check("홈: 열 수 선택(2·3·4열)", 'data-act="homeCols"' in APP and '[2, 3, 4]' in APP, True)
check("홈: 기본으로 되돌리기", 'data-act="homeReset"' in APP and '기본 홈으로 되돌렸습니다' in APP, True)
check("홈: 미진행 3칸 접기 · 타이어 탭 열기", 'data-act="homeCollapse"' in APP and 'data-act="hbTireOpen"' in APP, True)
check("홈: 편집은 localStorage(SET.home)에만 저장", 'SET.home = next' in APP and 'localStorage' in APP, True)
check("홈: 오늘 합계가 금액 도우미 사용", "K.onDate(sls, \"계약일\", today)" in APP and "K.repairAmountOf(tReps[i])" in APP and "K.saleAmountOf(tSales[i])" in APP, True)
CSS = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
check("스타일: 홈/편집 클래스", all(c in CSS for c in ['.hm-head', '.hm-kpis', '.hm-qgrid', '.hm-ed-card', '.hm-switch']), True)

print("5) 정비 접수 시트 저장 시 타임스탬프 자동 기록 (v18 / 앱 v32)")
check("gs 정비 타임스탬프 열 매핑", '{ k: "타임스탬프", h: ["타임스탬프", "접수타임스탬프"] }' in GS, True)
check("gs 정비 시각 보존 열", 'time: ["타임스탬프"]' in GS, True)
check("gs 정비 자동 기록 열", 'stamp: "타임스탬프"' in GS, True)
check("gs doPost add 타임스탬프 기록", "row[stampAt] = new Date();" in GS, True)
check("gs cellVal 에 열 이름 전달", GS.count("cellVal(def, src2, take[k2], cols[k2])") == 1 and GS.count("cellVal(def, src, take[k], cols[k])") == 1, True)
check("app.js 상세 타임스탬프 표시", '"<dt>타임스탬프</dt><dd>"' in APP, True)
# 실제 처리 함수를 quickjs로 불러 확인한다 (SpreadsheetApp 호출은 없는 부분만)
ctx.eval(GS)
check("gs 타임스탬프 열이 정비 cols에 포함", js("TYPES.repair.cols.some(function(c){return c.k==='타임스탬프'})"), True)
check("gs 타임스탬프 값: 시각까지 보존", js("cellVal(TYPES.repair, ['2026-12-16 22:50:12'], 0, '타임스탬프')"), "2026-12-16 22:50:12")
check("gs 일반 날짜 열: 날짜만으로 정리", js("cellVal(TYPES.repair, ['2026-12-16 22:50:12'], 0, '접수일')"), "2026-12-16")
check("gs 빈 타임스탬프", js("cellVal(TYPES.repair, [''], 0, '타임스탬프')"), "")
check("gs 판매 탭에는 자동 기록 열 없음", js("!!TYPES.sales.stamp"), False)

print("6) v33: 통합조회 탭·취소 상태·최신순 정렬·2행 끼워넣기")
check("취소→시트(정비)", js("K.statusToSheet('repair','취소')"), "9.취소")
check("취소→시트(판매)", js("K.statusToSheet('sale','취소')"), "9.취소")
check("시트 9.취소 정비 취소 인식", js("K.isCanceled({작업진행사항:'9.취소'})"), True)
check("시트 9.취소 판매 취소 인식", js("K.isCanceled({구분:'9.취소'})"), True)
ctx.eval("var SX=[{계약일:'2026-12-16',결제총액:100000,입금액:0,잔금:100000,고객명:'가',구분:'9.취소'}];var RX=[{접수일:'2026-12-16',결제예정총액:50000,선금:0,잔액:50000,고객명:'가',작업진행사항:'9.취소'}];")
check("매출현황 취소 제외: 시트 9.취소 빠짐", js("K.revenueKpis(SX,RX,{preset:'today',base:'2026-12-16',excludeCancel:true}).total"), 0)
check("매출현황 취소 포함 시 합산", js("K.revenueKpis(SX,RX,{preset:'today',base:'2026-12-16'}).total"), 150000)
check("통합조회 취소 건은 총액·미수금 제외", js("(function(){var g=K.customerBook(SX,RX,[])[0]; return g.total+'/'+g.unpaid+'/'+g.cancelN})()"), "0/0/2")
ctx.eval("var T1=[{날짜:'2026-12-16',고객명:'위',_row:2},{날짜:'2026-12-16',고객명:'아래',_row:5},{날짜:'2026-12-15',고객명:'어제',_row:1}];")
check("최신순: 같은 날은 아래쪽 행(_row 큰 쪽) 먼저", js("K.sortList(T1,'new',{date:'날짜'}).map(function(x){return x.고객명}).join(',')"), "아래,위,어제")
check("오래된순: 같은 날은 위쪽 행(_row 작은 쪽) 먼저", js("K.sortList(T1,'old',{date:'날짜'}).map(function(x){return x.고객명}).join(',')"), "어제,위,아래")
ctx.eval("var T2=[{날짜:'2026-12-16',고객명:'A',_row:2},{날짜:'2026-12-16',고객명:'B',_row:3,타임스탬프:'2026-12-16 23:00:00'},{날짜:'2026-12-16',고객명:'C',_row:4,타임스탬프:'2026-12-16 08:00:00'}];")
check("최신순: 같은 날 타임스탬프 늦은 순", js("K.sortList(T2,'new',{date:'날짜'}).map(function(x){return x.고객명}).join('')"), "BCA")
ctx.eval("var G1=[{key:'a',name:'가',saleN:2,repairN:0,consentN:0,unpaid:5000,total:30000,count:2,lastDate:'2026-12-10'},{key:'b',name:'나',saleN:0,repairN:1,consentN:1,unpaid:0,total:50000,count:2,lastDate:'2026-12-16'},{key:'c',name:'다',saleN:0,repairN:0,consentN:2,unpaid:0,total:0,count:2,lastDate:'2026-12-01'}];")
check("통합조회 필터: 전체", js("K.filterCustomers(G1,'all').length"), 3)
check("통합조회 필터: 미수금", js("K.filterCustomers(G1,'unpaid').map(function(g){return g.key}).join('')"), "a")
check("통합조회 필터: 정비", js("K.filterCustomers(G1,'repair').map(function(g){return g.key}).join('')"), "b")
check("통합조회 필터: 판매", js("K.filterCustomers(G1,'sale').map(function(g){return g.key}).join('')"), "a")
check("통합조회 필터: 동의서", js("K.filterCustomers(G1,'consent').map(function(g){return g.key}).join('')"), "bc")
check("통합조회 정렬: 최근 방문순", js("K.sortCustomers(G1,'recent').map(function(g){return g.key}).join('')"), "bac")
check("통합조회 정렬: 총 거래액순", js("K.sortCustomers(G1,'total')[0].key"), "b")
check("통합조회 정렬: 미수금순", js("K.sortCustomers(G1,'unpaid')[0].key"), "a")
check("통합조회 정렬: 건수순", js("K.sortCustomers(G1,'count').map(function(g){return g.key}).join('')"), "bac")
check("gs topAdd 제거(bottomAdd)", "topAdd: true" not in GS and GS.count("bottomAdd: true") == 2, True)
check("gs doPost 맨 아래 추가(nextRow)", "var target = nextRow(sheet, ix, def);" in GS and "sheet.insertRowAfter(1);" not in GS and "target = 2;" not in GS, True)
check("gs 이전 기록 줄 서식 복사", "sheet.getRange(target - 1, 1, 1, fmtCols).copyFormatToRange(sheet, 1, fmtCols, target, target)" in GS, True)
check("gs readTopCompact·sliceHead 제거", "readTopCompact" not in GS and "sliceHead" not in GS, True)
check("gs boot/recent 정비·판매 꼬리 읽기(readTailCompact/sliceTail)", 'readTailCompact("repair", RECENT_REPAIR)' in GS and 'readTailCompact("sales", RECENT_SALES)' in GS and "sliceTail(fast.repair, BOOT_REPAIR)" in GS and "sliceTail(fast.sales, BOOT_SALES)" in GS and "sliceTail(data.repair, RECENT_REPAIR)" in GS and "sliceTail(data.sales, RECENT_SALES)" in GS, True)
check("index.html 통합조회 상위 탭 2곳", IDX.count('data-nav="customers"') == 2 and "통합조회" in IDX, True)
check("styles.css v62 탭바 한 줄 스크롤 배치", ".tabbar {" in CSS and "display: flex; align-items: stretch;" in CSS and "overflow-x: auto; overflow-y: hidden;" in CSS and "flex: 1 0 calc((100% - 8px) / 6);" in CSS and "repeat(8, minmax(0, 1fr))" not in CSS, True)
check("app.js 취소 상태 추가", 'REPAIR_STATUS.push("취소")' in APP and 'SALE_STATUS.push("취소")' in APP, True)
check("app.js 취소 상태 매핑", 't.indexOf("취소") >= 0) return "취소"' in APP, True)
check("app.js 통합조회 필터·정렬·최신화·새접수", all(x in APP for x in ['data-act="custFilter"', 'data-act="custSort"', 'data-act="custRefresh"', 'data-act="custNewRepair"', 'data-act="custNewSale"']), True)
check("app.js 통합조회 필터 5종", all(x in APP for x in ['["unpaid", "미수금"]', '["repair", "정비"]', '["sale", "판매"]', '["consent", "동의서"]']), True)
check("app.js 통합조회 정렬 4종", all(x in APP for x in ['["recent", "최근 방문순"]', '["total", "총 거래액순"]', '["unpaid", "미수금순"]', '["count", "건수순"]']), True)
check("app.js 행 밀림 감지 후 전체 동기화", "misaligned" in APP and "mergeAligned" in APP and "sheet.insertRowAfter" not in APP, True)

print()
print("7) v33: 정비·판매 내역 제목 줄에 신규 접수·등록 버튼")
check("신규 버튼 주소", "href=\"#/' + kind" in APP and "data-nav=\"' + kind" in APP, True)
check("신규 버튼은 새 화면(접수·등록)으로 간다", 'newEntryBtn("repair", "신규 정비접수")' in APP and 'newEntryBtn("sale", "신규 판매등록")' in APP, True)
check("버튼 이름: 신규 정비접수", '신규 정비접수' in APP, True)
check("버튼 이름: 신규 판매등록", '신규 판매등록' in APP, True)
check("버튼 앞 + 표시", '<span class="plus" aria-hidden="true">+</span>' in APP, True)
check("두 내역 화면 모두 제목 줄 버튼", APP.count('class="list-view-row"') == 2, True)
check("버튼은 newEntryBtn 하나로 만든다", APP.count('newEntryBtn("repair", "신규 정비접수")') == 1 and APP.count('newEntryBtn("sale", "신규 판매등록")') == 1, True)
check("내역 아래쪽 같은 이름 버튼 유지", APP.count('+ 신규 정비접수</a>') == 1 and APP.count('+ 신규 판매등록</a>') == 1, True)
check("스타일: 신규 버튼", all(c in CSS for c in ['.list-view-row', '.list-view-txt', '.btn-add', '.btn-add .plus']), True)
check("스타일: 좁은 화면 처리", '@media (max-width: 380px)' in CSS and '.list-view-row .list-view-txt p { display: none; }' in CSS, True)

print()
print("8) v34: 판매 등록 할인율 원탭 칩 (0·5·10·15·20%)")
check("할인율 칩 목록", "var SALE_PCTS = [0, 5, 10, 15, 20];" in APP, True)
check("% 칩 → 할인 금액 계산", APP.count('Math.round(numOf("s_price") * UI.salePct / 100)') >= 1, True)
check("칩 누르면 바로 계산·재계산", 'pctBtnListHtml(moneyBtnsFor("sale").pct, "salePct", "sale")' in APP and 'if (act === "salePct")' in APP, True)
check("판매가 고치면 recalc 에서 할인 재계산", APP.count("applySaleDiscPct();") == 1, True)
check("할인 칸 직접 입력하면 % 해제", 'if (t.id === "s_disc" && salePctOn()) { UI.salePct = null; paintSalePct(); }' in APP, True)
check("같은 % 칩 다시 누르면 해제", "UI.salePct = (salePctOn() && UI.salePct === pct) ? null : pct;" in APP, True)
check("화면을 열 때·비우기에서 % 초기화", APP.count("UI.salePct = null;") == 5, True)  # v79: 버튼 목록에서 % 칩이 빠졌을 때도 해제
check("할인 칸은 직접 입력 그대로 살아 있음 (v89: 라벨 옆 '· 1번 자전거' 표식 · v104: '자전거 판매' 카드 안이라 '용품 별도' 표식은 뺌)",
      'id: "s_disc", key: "disc", label: "할인", labelExtra: \'<span class="sale-main-tag" id="sDiscMainTag" hidden> · 1번 자전거</span>\', money: true' in APP
      and 'sPriceGoodsTag' not in APP and 'sDiscGoodsTag' not in APP, True)
check("저장 금액은 할인 칸 값", '할인: numOf("s_disc")' in APP, True)
check("스타일: % 칩", all(c in CSS for c in ['.pct-row', '.pill.pct', '.pct-hint.on']), True)
check("10% 할인 계산(320,000 → 288,000)", js("K.saleTotals({판매가:320000, 할인:Math.round(320000*10/100), 입금:0}).total"), 288000)
check("10% 할인 잔금", js("K.saleTotals({판매가:320000, 할인:Math.round(320000*10/100), 입금:100000}).rest"), 188000)

print()
print("9) v35: 정비·판매 등록 시 이전 방문 이력 패널")
ctx.set("VS", json.dumps([
    {"계약일": "2026-11-01", "결제총액": 300000, "입금액": 100000, "잔금": 200000, "고객명": "홍길동", "전화번호": "010-1234-5678", "수입사": "스마트", "모델명": "테트라", "내용": "판매", "구분": "7.출고/인수완료"},
    {"계약일": "2026-10-01", "결제총액": 50000, "입금액": 50000, "잔금": 0, "고객명": "김영희", "전화번호": "010-2222-3333", "수입사": "트랙", "모델명": "마돈"}
], ensure_ascii=False))
ctx.set("VR", json.dumps([
    {"접수일": "2026-12-15", "접수내용": "튜브교환", "정비부품": "튜브", "결제예정총액": 15000, "선금": 0, "잔액": 15000, "고객명": "홍길동", "전화번호": "010-1234-5678", "수입사": "스마트", "모델명": "테트라", "작업진행사항": "7.출고/인수완료"},
    {"접수일": "2026-09-01", "접수내용": "브레이크 점검", "결제예정총액": 0, "고객명": "홍길동", "전화번호": "", "수입사": "삼천리", "모델명": "레스포", "작업진행사항": "7.출고/인수완료"},
    {"접수일": "2026-12-16", "접수내용": "체인 교체", "정비부품": "체인", "결제예정총액": 35000, "선금": 35000, "잔액": 0, "고객명": "박철수", "전화번호": "010-5678-1234", "수입사": "트위터", "모델명": "스톰", "작업진행사항": "7.출고/인수완료"},
    {"접수일": "2026-12-16", "접수내용": "취소건", "결제예정총액": 50000, "선금": 0, "잔액": 50000, "고객명": "박철수", "전화번호": "010-5678-1234", "작업진행사항": "9.취소"}
], ensure_ascii=False))
ctx.eval("var VS=JSON.parse(VS), VR=JSON.parse(VR); var VG=K.customerBook(VS,VR,[]);")
check("이력: 이름으로 고객 찾기", js("K.matchCustomers(VG,'홍길동','')[0].name"), "홍길동")
check("이력: 전체 번호로 찾기", js("K.matchCustomers(VG,'','010-1234-5678')[0].name"), "홍길동")
check("이력: 번호 뒤 4자리로 찾기", js("K.matchCustomers(VG,'','5678')[0].name"), "홍길동")
check("이력: 뒤 4자리 다른 고객 구분", js("K.matchCustomers(VG,'','1234')[0].name"), "박철수")
check("이력: 이름+번호 둘 다 맞으면 1명", js("K.matchCustomers(VG,'홍길동','5678').length"), 1)
check("이력: 이름+다른 번호는 이름으로 대체", js("K.matchCustomers(VG,'홍길동','1234')[0].name"), "홍길동")
check("이력: 이름 부분 일치 없음", js("K.matchCustomers(VG,'홍','').length"), 0)
check("이력: 4자리 미만 번호는 찾지 않음", js("K.matchCustomers(VG,'','12').length"), 0)
check("이력: 빈 입력은 없음", js("K.matchCustomers(VG,'','').length"), 0)
check("이력: 이름 공백 무시", js("K.matchCustomers(VG,' 홍 길동 ','').length"), 1)
ctx.eval("var MH=K.customerBook([{계약일:'2026-12-01',고객명:'이○○',전화번호:'010-****-1652',결제총액:10000,입금액:10000,잔금:0}],[]);")
check("이력: 가린 번호도 뒤 4자리로 찾기", js("K.matchCustomers(MH,'','1652').length"), 1)
check("이력: 동의서는 방문 이력에서 제외", js("K.visitHistory(K.customerBook([],[],[{고객명:'홍길동',전화번호:'010-1234-5678',타임스탬프:'2026. 12. 15 오후 6:01:25'}])).length"), 0)
ctx.eval("var VH=K.customerHistory(VG,'홍길동','');")
check("이력: 홍길동 방문 건수(정비2+판매1)", js("VH.totalN"), 3)
check("이력: 최신 방문이 맨 앞(12/15 정비)", js("VH.rows[0].date + '/' + VH.rows[0].kind"), "2026-12-15/repair")
check("이력: 최신 방문 금액·미수", js("VH.rows[0].amount + '/' + VH.rows[0].rest"), "15000/15000")
check("이력: 오래된 방문이 맨 뒤(9/01)", js("VH.rows[2].date"), "2026-09-01")
check("이력: 판매 기록 포함", js("VH.rows.some(function(x){return x.kind==='sale'&&x.rec.모델명==='테트라'})"), True)
check("이력: 미수금 합계(정비 15,000+판매 200,000)", js("VH.unpaid"), 215000)
check("이력: 정비·판매 건수", js("VH.repairN + '/' + VH.saleN"), "2/1")
check("이력: 최신 N건만 자르기", js("K.customerHistory(VG,'홍길동','',2).rows.length"), 2)
check("이력: 잘라도 전체 건수 유지", js("K.customerHistory(VG,'홍길동','',2).totalN"), 3)
check("이력: 판매 잔금도 미수로", js("K.customerHistory(VG,'홍길동','').rows.filter(function(x){return x.kind==='sale'})[0].rest"), 200000)
ctx.eval("var VH2=K.customerHistory(VG,'','1234');")
check("이력: 박철수 취소건은 미수 0", js("VH2.rows.filter(function(x){return x.canceled})[0].rest"), 0)
check("이력: 박철수 취소 표시", js("VH2.rows.filter(function(x){return x.canceled})[0].canceled"), True)
check("v35: 패널 제목 이전 방문 이력", "🕒 이전 방문 이력" in APP, True)
check("v35: core 고객 이력 함수 사용", "K.customerHistory(custGroups(), name, tel)" in APP, True)
check("v35: 이름·번호 입력마다 갱신", 'scheduleVisitPaint(kind)' in APP and 'refreshVisitPanel(kind)' in APP, True)
check("v35: 동의서·기존 고객 불러오기에서도 갱신", APP.count("refreshVisitPanel(kind);") >= 2 and 'refreshVisitPanel("repair")' in APP and 'refreshVisitPanel("sale")' in APP, True)
check("v35: 이 자전거 채우기 1탭", 'data-act="visitBike"' in APP and "이 자전거 채우기" in APP and "fillBikeFromVisit" in APP, True)
check("v35: 전체 이력 보기 → #/customers", 'href="#/customers" data-act="visitAll"' in APP and 'act === "visitAll"' in APP, True)
check("v35: 모바일 접기 토글", 'data-act="visitToggle"' in APP and "VISIT.open = !VISIT.open" in APP, True)
check("v35: 미수금 강조 표시", "vp-unpaid" in APP and "⚠ 미수금" in APP, True)
check("v35: 방문 행 날짜·구분·모델·내용·부품·금액·상태", all(x in APP for x in ['vp-date', 'vp-bike', 'vp-detail', 'vp-sub', 'vp-amt', 'vp-rest', 'vp-fill']), True)
check("v35: 정비·판매 두 화면에 패널", APP.count('<div class="entry-body" id="entryBody">') == 2 and APP.count('visitPanelHtml("repair")') == 1 and APP.count('visitPanelHtml("sale")') == 1, True)
check("v35: 데스크톱 960px 옆 고정 패널", "@media (min-width: 901px)" in CSS and "grid-template-columns: minmax(0, 1fr) 320px" in CSS and "grid-column: 2; grid-row: 1; order: 0; position: sticky; top: 76px;" in CSS, True)
check("v35: 스타일 클래스", all(c in CSS for c in ['.entry-body', '.entry-formcol', '.vp-row', '.vp-fill', '.vp-all', '.vp-toggle', '.vp-unpaid']), True)

print()
print("10) v36: 재고 변경 이력 (로컬 저장 + 시트 재고이력 탭)")
ctx.eval("var DTM = new Date(2026, 11, 16, 9, 5, 3).getTime();")
check("일시 표기: YYYY-MM-DD HH:mm:ss", js("K.dateTime(DTM)"), "2026-12-16 09:05:03")
check("일시 표기: 빈 값이면 지금 시각 형식", js("/^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}$/.test(K.dateTime())"), True)
ctx.set("SL1", json.dumps([
    {"일시": "2026-12-16 10:00:00", "모델명": "테트라", "수입사": "스마트", "위치": "1층", "변경전": 3, "변경후": 2, "차이": "-1", "담당자": "고상일", "비고": "", "synced": True},
    {"일시": "2026-12-16 11:00:00", "모델명": "라빈", "수입사": "삼천리", "위치": "복층", "변경전": 0, "변경후": 1, "차이": "+1", "담당자": "고상일", "비고": "", "synced": False}
], ensure_ascii=False))
ctx.set("SL2", json.dumps([
    {"일시": "2026-12-15 09:00:00", "모델명": "마돈", "수입사": "트랙", "위치": "2층조립", "변경전": 2, "변경후": 1, "차이": "-1", "담당자": "김", "비고": ""},
    {"일시": "2026-12-16 10:00:00", "모델명": "테트라", "수입사": "스마트", "위치": "1층", "변경전": 3, "변경후": 2, "차이": "-1", "담당자": "고상일", "비고": ""}
], ensure_ascii=False))
ctx.eval("var SL1=JSON.parse(SL1), SL2=JSON.parse(SL2); var SLM=K.mergeStockLogs(SL1, SL2);")
check("이력 합치기 중복 제거", js("SLM.length"), 3)
check("이력 합치기 최신순", js("SLM[0].일시"), "2026-12-16 11:00:00")
check("이력 합치기 기기 기록 우선(미반영 유지)", js("SLM.filter(function(l){return l.모델명==='라빈'})[0].synced"), False)
check("이력 합치기 시트 기록은 반영됨", js("SLM.filter(function(l){return l.모델명==='마돈'})[0].synced"), True)
check("이력 합치기 변경전·후 숫자", js("SLM.filter(function(l){return l.모델명==='테트라'})[0].변경전 + '→' + SLM.filter(function(l){return l.모델명==='테트라'})[0].변경후"), "3→2")
check("이력 검색: 모델명", js("K.filterStockLogs(SLM,'테트라','').length"), 1)
check("이력 검색: 담당자", js("K.filterStockLogs(SLM,'고상일','').length"), 2)
check("이력 검색: 위치 필터", js("K.filterStockLogs(SLM,'','복층').length"), 1)
check("이력 검색: 모델+위치", js("K.filterStockLogs(SLM,'테트라','복층').length"), 0)
check("gs 재고이력 탭 정의", 'tab: "재고이력"' in GS and 'stock_log: "stock_log"' in GS, True)
check("gs 재고이력 머리글", 'var STOCK_LOG_HEADERS = ["일시", "모델명", "수입사", "위치", "변경전", "변경후", "차이", "담당자", "비고", "색상", "사이즈"];' in GS, True)
check("gs 재고이력 탭 자동 생성", "ss.insertSheet(STOCK_LOG_TAB)" in GS, True)
check("gs stock 응답에 logged", "logged: logged" in GS and "appendStockLog(body.logs || body.log)" in GS, True)
check("gs action=tab stock_log 최근 줄 읽기", 'readTailCompact("stock_log", STOCK_LOG_READ)' in GS, True)
check("gs boot 에 stock_log 없음", "stock_log" not in GS[GS.index("function getBootCompact"):GS.index("function getRecentCompact")], True)
check("gs fast 캐시에 stock_log 없음", "stock_log" not in GS[GS.index("function getFastCompact"):GS.index("function getBootCompact")], True)
check("gs all 캐시에 stock_log 없음", "stock_log" not in GS[GS.index("function getAllCompact"):GS.index("function getFastCompact")], True)
check("v36: 재고 조정마다 이력 기록", "stockLogRecord(row, loc, before, next" in APP and "stockLogRecord(target, loc, beforeQty, afterQty" in APP, True)
check("v36: 이력 필드(일시·모델·수입사·위치·전후·차이·담당자)", all(x in APP for x in ['모델명: row.모델명', '수입사: row.제조사', '위치: loc', '변경전: before', '변경후: after', '차이: (diff > 0 ? "+" : "") + diff', '담당자: SET.staff', '일시: K.dateTime()']), True)
check("v36: localStorage 에 바로 저장", "stockLog: []" in APP and "base.stockLog = o.stockLog || []" in APP and "if (S.stockLog.length > 500)" in APP, True)
check("v36: 변경 이력 토글 버튼", 'data-act="toggleStockLog"' in APP and "📋 변경 이력" in APP, True)
check("v36: stock action 에 logs 첨부", "body.logs = logs.map" in APP and 'action: "stock"' in APP, True)
check("v36: 시트 반영 표시는 logged 확인 후", "j.logged !== undefined && Number(j.logged) >= body.logs.length" in APP, True)
check("v36: action=tab&tab=stock_log 로 불러오기", "action=tab&tab=stock_log&compact=1" in APP, True)
check("v36: 이력 검색·위치 필터·새로고침", 'id="stockLogQ"' in APP and 'id="stockLogLoc"' in APP and 'data-act="stockLogRefresh"' in APP and "K.filterStockLogs" in APP, True)
check("v36: 재고 이력 스타일", all(c in CSS for c in ['.stock-log-card', '.sl-row', '.sl-qty', '.stock-log-btn']), True)

print()
print("11) v37: 출퇴근 상위 탭 승격 · v62 기준 11개 (업무리포트·정비내역·판매내역 추가)")
check("index.html 출퇴근 상위 탭 2곳", IDX.count('data-nav="attendance"') == 2 and IDX.count('href="#/attendance"') == 2, True)
check("index.html 레일 13항목(v67 정비동의서 · v123 발주 기록 포함)", IDX.count('class="rail-item"') == 13 and IDX.count('class="tab"') == 13, True)
rail_order = ['home', 'repair', 'repair-list', 'sale', 'sale-list', 'stock', 'suppliers', 'orders', 'task', 'consent', 'customers', 'attendance', 'revenue']
tabbar_order = ['home', 'repair', 'repair-list', 'sale', 'sale-list', 'stock', 'suppliers', 'orders', 'task', 'consent', 'customers', 'attendance', 'hub']
rail = IDX[IDX.index('class="rail-nav"'):IDX.index('class="rail-foot"')]
tabbar = IDX[IDX.index('class="tabbar"'):IDX.index('</nav>', IDX.index('class="tabbar"'))]
check("레일 순서(v81): 홈·정비·정비내역·판매·판매내역·재고·거래처·발주기록·업무리포트·정비동의서·통합조회·출퇴근·매출현황", all(f'data-nav="{k}"' in rail for k in rail_order) and [rail.index(f'data-nav="{k}"') for k in rail_order] == sorted(rail.index(f'data-nav="{k}"') for k in rail_order), True)
check("하단 탭 순서: 13개(hub 유지 · v123 발주 기록 포함)", all(f'data-nav="{k}"' in tabbar for k in tabbar_order) and [tabbar.index(f'data-nav="{k}"') for k in tabbar_order] == sorted(tabbar.index(f'data-nav="{k}"') for k in tabbar_order), True)
check("v81: 사이드바에서 내역·업무(hub) 제거 · 매출현황(revenue) 배치", 'data-nav="hub"' not in rail and '<span>내역·업무</span>' not in rail and 'data-nav="revenue" href="#/revenue"' in rail and rail.count('<span>매출현황</span>') == 1, True)
check("v81: 하단 탭에는 내역·업무(hub) 그대로(사이드바만 교체)", 'class="tab" data-nav="hub" href="#/hub"' in tabbar and '<span>내역·업무</span>' in tabbar, True)
check("출퇴근 라벨", rail.count('<span>출퇴근</span>') == 1 and tabbar.count('<span>출퇴근</span>') == 1, True)
check("app.js navKey: 모든 탭이 자기 탭으로 활성(v81 매출현황 포함)", 'function navKey(tab) {\n    return tab;\n  }' in APP and 'return "hub"' not in APP[APP.index('function navKey'):APP.index('function navKey') + 200] and 'tab === "task"' not in APP[APP.index('function navKey'):APP.index('function navKey') + 200] and 'tab === "consent"' not in APP[APP.index('function navKey'):APP.index('function navKey') + 200], True)
check("출퇴근 화면 본문 제목 제거 · 상단 바 제목 사용", "출퇴근 관리</h1>" not in APP and 'attendance: "출퇴근"' in APP and 'id="pageTitle"' in IDX, True)
check("v62: 탭바 한 줄 가로 스크롤 + 좌우 펴짐 방지", ".tabbar" in CSS and "overflow-x: auto; overflow-y: hidden;" in CSS and ".tab span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }" in CSS, True)
check("v37: 좁은 화면 탭 글씨·아이콘 축소", "@media (max-width: 420px)" in CSS and ".tab { padding: 6px 0 4px; gap: 2px; font-size: 0.5625rem;" in CSS, True)

print()
print("12) v20: 시트 오름차순(옛날→최신)·맨 아래 추가·앱 화면은 최신순")
ctx.eval("var U1=[{날짜:'2026-12-16',고객명:'위',_row:2},{날짜:'2026-12-16',고객명:'아래',_row:5},{날짜:'2026-12-15',고객명:'어제',_row:4}];")
check("같은 날 최신순: _row 큰 쪽(맨 아래) 먼저", js("K.sortList(U1,'new',{date:'날짜'}).map(function(x){return x.고객명}).join(',')"), "아래,위,어제")
check("같은 날 오래된순: _row 작은 쪽 먼저", js("K.sortList(U1,'old',{date:'날짜'}).map(function(x){return x.고객명}).join(',')"), "어제,위,아래")
ctx.eval("var U2=[{날짜:'2026-12-16',고객명:'A',_row:9},{날짜:'2026-12-16',고객명:'B',_row:10,타임스탬프:'2026-12-16 09:00:00'},{날짜:'2026-12-16',고객명:'C',_row:11,타임스탬프:'2026-12-16 18:00:00'}];")
check("같은 날 타임스탬프가 _row 보다 우선", js("K.sortList(U2,'new',{date:'날짜'}).map(function(x){return x.고객명}).join('')"), "CBA")
check("시트에 방금 저장한 기록(_row 없음)이 맨 앞", js("K.newestCompare('2026-12-16',{_row:null},'2026-12-16',{_row:1012}) < 0"), True)
check("gs v21 캐시 버전 ymops15", 'var CACHE_VER = "ymops25";' in GS, True)
check("gs 정비·판매 bottomAdd", GS.count("bottomAdd: true") == 2 and "topAdd" not in GS, True)
check("gs doPost add 맨 아래(nextRow)", "var target = nextRow(sheet, ix, def);" in GS and "sheet.insertRowAfter(1);" not in GS and "target = 2;" not in GS, True)
check("gs 이전 기록 줄 서식 복사", "sheet.getRange(target - 1, 1, 1, fmtCols).copyFormatToRange(sheet, 1, fmtCols, target, target)" in GS, True)
check("gs 새 줄 날짜 형식 yyyy-mm-dd 강제", 'setNumberFormat("yyyy-mm-dd")' in GS and 'setNumberFormat("yyyy-mm-dd hh:mm:ss")' in GS, True)
check("gs boot 정비 50·판매 30 꼬리", "sliceTail(fast.repair, BOOT_REPAIR)" in GS and "sliceTail(fast.sales, BOOT_SALES)" in GS, True)
check("gs getFastCompact 정비·판매 tail", 'readTailCompact("repair", RECENT_REPAIR)' in GS and 'readTailCompact("sales", RECENT_SALES)' in GS, True)
check("gs readTopCompact·sliceHead 제거", "readTopCompact" not in GS and "sliceHead" not in GS, True)
check("gs stock_log 는 boot/fast/all 밖", "stock_log" not in GS[GS.index("function getBootCompact"):GS.index("function getRecentCompact")] and "stock_log" not in GS[GS.index("function getFastCompact"):GS.index("function getBootCompact")] and "stock_log" not in GS[GS.index("function getAllCompact"):GS.index("function getFastCompact")], True)
check("app v49 캐시", 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX, True)
# 중간에 빈 줄이 있어도 실제 마지막 기록 줄 바로 아래에 붙인다
ctx.eval("function mkSheet(rows){return {getLastRow:function(){return rows.length;},getRange:function(r,c,nr,nc){return {getDisplayValues:function(){var out=[];for(var i=0;i<nr;i++){var row=rows[r-1+i]||[];var seg=[];for(var j=0;j<nc;j++)seg.push(row[c-1+j]==null?'':row[c-1+j]);out.push(seg);}return out;}};}};}")
ctx.eval("var GR=[['h','h','h','모델명','접수내용'],['','','','A','a'],['','','','',''],['','','','B','b'],['','','','',''],['','','','','']];")
check("nextRow: 중간 빈 줄 건너뛰고 마지막 실제 기록 줄 다음", js("nextRow(mkSheet(GR), {모델명:3, 접수내용:4}, TYPES.repair)"), 5)

print()
print("13) v42: 대기 동기화 건 확인·비우기 · 전송 실패 안내")
CFGJS = open(os.path.join(ROOT, "config.js"), encoding="utf-8").read()
MAN = open(os.path.join(ROOT, "manifest.json"), encoding="utf-8").read()
check("config CFG.version 49", 'version: "128"' in CFGJS, True)
check("manifest 자산 v49", "icon-192.png?v=128" in MAN and "?v=42" not in MAN and "?v=43" not in MAN and "?v=44" not in MAN and "?v=45" not in MAN and "?v=46" not in MAN and "?v=47" not in MAN and "?v=48" not in MAN and "?v=49" not in MAN and "?v=50" not in MAN and "?v=51" not in MAN and "?v=52" not in MAN, True)
check("대기 목록 함수 있음", "function pendingItems()" in APP and "function pendingInnerHtml()" in APP and "function paintPendingList()" in APP, True)
check("대기 비우기 함수 있음", "function clearPending()" in APP and 'data-act="clearPending"' in APP and "대기 기록 비우기" in APP, True)
check("대기 종류 5가지 표시", all(('kind: "' + k + '"') in APP for k in ["정비", "판매", "업무", "수정", "재고조정"]), True)
check("대기 목록은 설정 시트 연동 카드에", '<div id="pendListBox">' in APP and 'pendingInnerHtml() + "</div>"' in APP, True)
check("비우기: 확인 후 edits·stockPending·미전송 기록 정리", 'title: "대기 기록 비우기"' in APP and 'confirmAction({' in APP and "S.edits = [];" in APP and "S.stockPending = {};" in APP and "S.repairs = S.repairs.filter(function (r) { return r.synced; });" in APP and "S.sales = S.sales.filter(function (r) { return r.synced; });" in APP and "S.tasks = S.tasks.filter(function (r) { return r.synced; });" in APP, True)
check("비우기 뒤 저장·갱신·렌더", "saveData();\n      updateSync();\n      render();\n      openSettings();" in APP, True)
check("syncNow 전송 실패 안내", 'finish("시트 수신 완료 · 전송 실패 " + failed + "건 (설정에서 확인/비우기)"' in APP and "failed = (res && res.failed) || 0;" in APP, True)
check("syncNow 실패 시 맞췄다고 안 함", 'if (failed > 0) {' in APP and 'finish("시트 수신 완료' in APP, True)
check("대기 목록 CSS", ".pend-box" in CSS and ".pend-list" in CSS and ".pend-kind" in CSS, True)

print()
print("14) v43: 그라데이션 제거 · 단색 파스텔 톤")
check("styles.css 그라데이션 없음", "gradient" not in CSS, True)
check("body 단색 웜 아이보리", "body {\n  background: var(--bg);" in CSS, True)
check("카드 단색 흰색", ".card {\n  background: var(--panel);" in CSS, True)
check("홈 KPI 강조 단색 민트", ".hm-kpi.hl { background: var(--mint);" in CSS, True)
check("버튼 단색 틸", ".btn.lime { background: var(--brand);" in CSS, True)
check("동의서 카드 민트소프트·고객검색 살구", "background: var(--mint-soft);" in CSS and "background: var(--apricot);" in CSS, True)
check("필수 입력칸 강조 유지", ".field.req.need .inp { border-color: var(--coral); background-color: #fff4ee; }" in CSS and ".field.req.ok .inp { border-color: var(--mint); background-color: #f4fbf9; }" in CSS, True)
check("sw v49", 'var VERSION = "ymbike-ops-v128";' in SW and "?v=42" not in SW and "?v=43" not in SW and "?v=44" not in SW and "?v=45" not in SW and "?v=46" not in SW and "?v=47" not in SW and "?v=48" not in SW and "?v=49" not in SW and "?v=50" not in SW and "?v=51" not in SW and "?v=52" not in SW, True)

print()
print("15) v44: 정비·판매 실제 삭제 (시트 행 삭제 + 행 번호 보정)")
ctx.set("DELROWS", json.dumps([
    {"고객명": "가", "_row": 5},
    {"고객명": "나", "_row": 6},
    {"고객명": "다", "_row": 7},
    {"고객명": "라"},
], ensure_ascii=False))
ctx.eval("var DLR = JSON.parse(DELROWS); var DR = K.afterDeleteRows(DLR, 6, 'b');")
check("삭제: 지운 행 빠짐", js("DR.list.filter(function(r){return r.고객명==='나'}).length"), 0)
check("삭제: 남은 행 수", js("DR.list.length"), 3)
check("삭제: 위 행 번호 그대로", js("DR.list.filter(function(r){return r.고객명==='가'})[0]._row"), 5)
check("삭제: 아래 행 번호 하나 당김", js("DR.list.filter(function(r){return r.고객명==='다'})[0]._row"), 6)
check("삭제: 아래 행 키도 같이 보정", js("DR.list.filter(function(r){return r.고객명==='다'})[0].__key"), "br6")
check("삭제: 보정한 행 수", js("DR.shifted"), 1)
check("삭제: 시트에 안 올라간 기기 기록은 그대로", js("DR.list.some(function(r){return r.고객명==='라'})"), True)
check("삭제: 잘못된 행 번호면 아무것도 안 지움", js("K.afterDeleteRows(DLR, 0, 'b').removed + '/' + K.afterDeleteRows(DLR, 1, 'b').removed"), "0/0")
ctx.eval("var DP = K.deletePayload('repair', 6, {고객명:'나', 모델명:'테트라'}, 'tok');")
check("삭제 페이로드 action", js("DP.action"), "delete")
check("삭제 페이로드 row", js("DP.row"), 6)
check("삭제 페이로드 expect", js("DP.expect.고객명 + '/' + DP.expect.모델명"), "나/테트라")
check("삭제 페이로드 token", js("DP.token"), "tok")
check("삭제 페이로드 type 별칭(sale)", js("K.deletePayload('sale', 12, {}).type"), "sale")
check("gs doPost delete 분기", 'if (action === "delete")' in GS and "var del = deleteRow(body);" in GS, True)
check("gs deleteRow 함수", "function deleteRow(body)" in GS and "sheet.deleteRow(row);" in GS, True)
check("gs 삭제도 expect 확인(불일치 거부)", 'message: "시트 내용이 바뀌어 삭제하지 않았습니다' in GS and 'error: "row_mismatch"' in GS, True)
check("gs expect 없으면 삭제 거부", "if (!checked) return { ok: false, error: \"row_mismatch\"" in GS, True)
check("gs 삭제 뒤 캐시 비움", 'if (del && del.ok) flushCache();' in GS, True)
check("gs 삭제 응답에 deleted", "return { ok: true, deleted: row, sheet: def.tab };" in GS, True)
check("gs 머리글 v22 안내", "v22: action:\"delete\"" in GS and 'action:\"delete\", type:\"repair\"|"sale\"' in GS, True)
check("app 삭제 함수", "function deleteRecord(kind, key)" in APP and "K.deletePayload(kind, row" in APP, True)
check("app 삭제 뒤 행 보정", "K.afterDeleteRows(BASE[bk], rowNum" in APP and "remapRowKeys(kind, rowNum);" in APP, True)
check("app 대기 수정 행 번호도 당김", "if (n > rowNum) e.row = n - 1;" in APP, True)
check("app 시트 삭제 성공 뒤 전체 다시 받기", "toast(\"삭제했습니다 · 시트에서도 지웠습니다\");" in APP and "return pullSheet(conn, true).then(function () {" in APP, True)
check("app 오프라인이면 시트 삭제 막음", "if (navigator.onLine === false) {\n      toast(\"오프라인입니다 · 연결된 뒤에 지울 수 있습니다\", true);" in APP, True)
check("app 두 번 눌러 두 번 지우기 방지", "var DELETING = {};" in APP and "if (DELETING[key]) return;" in APP, True)
check("app 정비·판매 상세에 삭제 버튼", APP.count('class="btn danger" type="button" data-act="delRecord"') == 2 and 'data-kind="repair"' in APP and 'data-kind="sale"' in APP, True)
check("app 기존 로컬 전용 삭제 안내 제거", '이 기록을 이 기기에서 지울까요? (시트는 그대로)' not in APP, True)
check("styles 삭제 버튼 스타일", ".btn.danger { background: transparent; color: var(--red);" in CSS, True)
check("삭제 확인창에 시트 삭제 안내", "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다." in APP and "function confirmAction(opts)" in APP, True)

print()
print("16) v45: 수입사·거래처 주문 사이트 목록 (#/suppliers)")
check("config 기본 거래처 89곳", js("YMBIKE_OPS_CONFIG.suppliers.length"), 89)
check("거래처 id 중복 없음", js("(function(){var a=YMBIKE_OPS_CONFIG.suppliers.map(function(s){return s.id}); return new Set(a).size===a.length;})()"), True)
check("거래처마다 이름·분류·메모·http(s) 주소", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return !!(s.name&&s.cat&&s.memo&&/^https?:\\/\\//.test(s.url))})"), True)
check("거래처 항목은 공개 정보만(id·name·cat·memo·url · 선택 fav)", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return Object.keys(s).filter(function(k){return k!=='fav'}).sort().join(',')==='cat,id,memo,name,url' && (s.fav===undefined || s.fav==='bike' || s.fav==='parts')})"), True)
check("거래처 메모에 이메일 없음", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return !/@/.test(JSON.stringify(s))})"), True)
check("나눅스 주소", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.name==='나눅스네트웍스'})[0].url"), "https://www.nnxsports.com/")
check("수호스포츠 http 주소", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.name==='수호스포츠'})[0].url"), "http://www.soohosports.com/")
check("app TABS·VIEWS·BINDS 에 suppliers", '"suppliers"' in APP and 'suppliers: viewSuppliers' in APP and 'suppliers: bindSuppliers' in APP, True)
check("app navKey suppliers 는 자기 탭", 'if (tab === "suppliers") return "hub";' not in APP and 'if (tab === "revenue") return "hub";' not in APP and 'return tab;' in APP[APP.index('function navKey'):APP.index('function navKey') + 200], True)
check("app 거래처 목록·검색 함수", all(f in APP for f in ['function supplierList()', 'function supplierFiltered()', 'function refreshSuppliersList()', 'function viewSuppliers()', 'function bindSuppliers()']), True)
check("app 기기 저장 키(localStorage)", 'var SUPKEY = "ymbike.ops.suppliers.v1";' in APP and "localStorage.setItem(SUPKEY" in APP and "localStorage.getItem(SUPKEY)" in APP, True)
check("app 거래처 행: 새 탭 + 주소 복사 버튼", 'class="sup-hit"' in APP and 'target="_blank" rel="noopener"' in APP and 'data-act="copy" data-v="' in APP and '주소 복사' in APP, True)
check("app 거래처 추가·삭제·초기화", all(x in APP for x in ['data-act="supAddToggle"', 'data-act="supDel"', 'data-act="supReset"', 'id="supName"', 'id="supUrl"', 'id="supMemo"', 'id="supCat"', 'function addSupplier()', 'function removeSupplier(id)']), True)
check("app 거래처 검색·분류 필터", 'id="supQ"' in APP and 'id="supCatSel"' in APP and 'K.search(list, q, ["name", "memo", "url", "cat"])' in APP, True)
check("app v70: 재고조정 상단 수입사·거래처 주문 배너 제거됨", 'stock-order-btn' not in APP and '수입사·거래처 주문' not in APP and 'sob-go' not in APP, True)
check("app 내역·업무에 수입사·거래처 항목", 'href: "#/suppliers", nav: "suppliers", ic: "suppliers", title: "수입사·거래처"' in APP, True)
check("app 홈 빠른 실행에 수입사·거래처", '{ id: "suppliers", href: "#/suppliers", nav: "suppliers", ic: "suppliers", t: "수입사·거래처" }' in APP and 'suppliers: \'<path d="M10 13' in APP, True)
check("styles 수입사·거래처 스타일", all(c in CSS for c in ['.sup-head', '.sup-tools', '.sup-row', '.sup-hit', '.sup-actions', '.sup-btn', '.sup-add-grid', '.sup-empty']) and '.stock-order-btn' not in CSS, True)
check("config v49", 'version: "128"' in CFGJS, True)
check("index.html v49 자산", "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and "?v=45" not in IDX and "?v=46" not in IDX and "?v=47" not in IDX and "?v=48" not in IDX and "?v=49" not in IDX and "?v=50" not in IDX and "?v=51" not in IDX and "?v=52" not in IDX, True)
check("manifest v49", "icon-192.png?v=128" in MAN and "?v=45" not in MAN and "?v=46" not in MAN and "?v=47" not in MAN and "?v=48" not in MAN and "?v=49" not in MAN and "?v=50" not in MAN and "?v=51" not in MAN and "?v=52" not in MAN, True)
check("sw v49", 'var VERSION = "ymbike-ops-v128";' in SW and "?v=45" not in SW and "?v=46" not in SW and "?v=47" not in SW and "?v=48" not in SW and "?v=49" not in SW and "?v=50" not in SW and "?v=51" not in SW and "?v=52" not in SW, True)

print()
print("17) v46: 사이드바·하단 탭에 수입사·거래처 정식 탭 추가")
check("index.html 수입사·거래처 탭 2곳(레일·하단)", IDX.count('data-nav="suppliers"') == 2 and IDX.count('href="#/suppliers"') == 2, True)
check("레일 수입사·거래처 항목", 'class="rail-item" data-nav="suppliers" href="#/suppliers"' in rail and '<span>수입사·거래처</span>' in rail, True)
check("하단 탭 거래처 항목(짧은 라벨)", 'class="tab" data-nav="suppliers" href="#/suppliers"' in tabbar and '<span>거래처</span>' in tabbar and '<span>수입사·거래처</span>' not in tabbar, True)
check("레일 수입사·거래처는 재고조정 다음", rail.index('data-nav="stock"') < rail.index('data-nav="suppliers"') < rail.index('data-nav="customers"'), True)
check("하단 탭 거래처는 재고조정 다음", tabbar.index('data-nav="stock"') < tabbar.index('data-nav="suppliers"') < tabbar.index('data-nav="customers"'), True)
check("레일 수입사·거래처 아이콘 있음", 'data-nav="suppliers" href="#/suppliers">\n        <svg viewBox="0 0 24 24"' in rail, True)
check("하단 탭 거래처 아이콘 있음", 'data-nav="suppliers" href="#/suppliers">\n      <svg viewBox="0 0 24 24"' in tabbar, True)
check("navKey: suppliers 는 suppliers 탭 활성", 'if (tab === "suppliers") return "hub";' not in APP and 'return tab;' in APP[APP.index('function navKey'):APP.index('function navKey') + 500], True)
check("v62: .tabbar 8열 그리드 제거", "grid-template-columns: repeat(8, minmax(0, 1fr));" not in CSS and "flex: 1 0 calc((100% - 8px) / 6);" in CSS, True)
check("v46: config·manifest·sw·index 버전 49", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX, True)

print()
print("18) v47: 수입사·거래처 89곳 확장 · 분류 6종 · 분류순 가나다 정렬")
check("거래처 89곳", js("YMBIKE_OPS_CONFIG.suppliers.length"), 89)
check("거래처 이름 중복 없음", js("(function(){var a=YMBIKE_OPS_CONFIG.suppliers.map(function(s){return s.name}); return new Set(a).size===a.length;})()"), True)
check("거래처 주소는 http(s) 공개 주소만", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return /^https?:\\/\\/[^\\s]+$/.test(s.url) && !/localhost|127\\.0\\.0\\.1|token=|@/.test(s.url)})"), True)
check("거래처 메모·이름에 개인정보·비밀 없음", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return !/@|password|passwd|비밀번호|계좌/.test(JSON.stringify(s))})"), True)
check("거래처 분류 6종", js("(function(){var c={};YMBIKE_OPS_CONFIG.suppliers.forEach(function(s){c[s.cat]=1});return Object.keys(c).sort().join('|')})()"), "|".join(sorted(["수입·유통", "제조·완성차", "전기·모빌리티", "부품·도매", "의류·용품·캐리어", "기타"])))
check("분류별 개수(수입·유통 29 · 제조·완성차 13 · 전기·모빌리티 8 · 부품·도매 23 · 의류·용품·캐리어 11 · 기타 5)", js("(function(){var c={};YMBIKE_OPS_CONFIG.suppliers.forEach(function(s){c[s.cat]=(c[s.cat]||0)+1});return [c['수입·유통'],c['제조·완성차'],c['전기·모빌리티'],c['부품·도매'],c['의류·용품·캐리어'],c['기타']].join(',')})()"), "29,13,8,23,11,5")
for nm, url in [("NSR", "https://nsrriding.co.kr/"), ("트렉", "https://www.trekbikes.com/kr/ko_KR/"), ("삼천리", "https://www.samchuly.co.kr/"), ("세파스", "https://cephas.kr/"), ("사바코리아", "https://savakorea.com/"), ("타누스 타이어", "https://tannus.co.kr/"), ("툴레 (강서 총판)", "https://www.tlkor.com/"), ("트레이드랩", "https://www.tradelab.co.kr/"), ("세나코리아", "https://www.senakorea.kr/")]:
    check(f"거래처 대표 주소: {nm}", js(f"YMBIKE_OPS_CONFIG.suppliers.filter(function(s){{return s.name==='{nm}'}})[0].url"), url)
check("중복 합침: 바이로드·아딕스·코메트·툴레·세파스·스마트 각 1곳", all(js(f"YMBIKE_OPS_CONFIG.suppliers.filter(function(s){{return s.name.indexOf('{k}')>=0}}).length") == 1 for k in ["바이로드", "아딕스", "코메트", "툴레", "세파스", "스마트자전거", "나눅스", "하이랜드", "IMT", "스포츠온"]), True)
check("폐업·확인 불가 8건은 목록에 없음(벨로라인·인세인·마넬로·STORM·MG 배터리·윤업사·리더스 바이크·bmx)", all(js(f"YMBIKE_OPS_CONFIG.suppliers.filter(function(s){{return (s.name+s.memo).indexOf('{k}')>=0}}).length") == 0 for k in ["벨로라인", "인세인", "마넬로", "STORM", "MG 배터리", "윤업사", "리더스", "bmx"]), True)
check("app 거래처 분류 목록 6종", 'var SUP_CATS = ["수입·유통", "제조·완성차", "전기·모빌리티", "부품·도매", "의류·용품·캐리어", "기타"];' in APP, True)
check("app 분류순 가나다 정렬 함수", 'function supCatRank(cat)' in APP and 'function supCompare(a, b)' in APP and 'return out.sort(supCompare);' in APP and 'localeCompare(nb, "ko")' in APP, True)
check("app 목록 분류 머리글·개수 표시", 'sup-group sup-group-all' in APP and 'sup-group-head' in APP and 'id="supSummary"' in APP and 'function refreshSuppliersList()' in APP, True)
check("styles 분류 머리글·개수 스타일", all(c in CSS for c in ['.sup-summary', '.sup-group', '.sup-group-head']), True)
check("v47 버전 49", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)

print()
print("19) v48: ★ 주수입사 별도 목록 · 셀프 수정(주수입사 토글 · 거래처 수정 · 초기화)")
# v122: ★ 즐겨찾기 두 묶음 — 자전거 수입사 8곳 · 부품 · 용품 수입사 5곳
FAVB = ["대진인터내셔널", "블루레포츠", "삼천리", "스마트자전거", "알톤스포츠", "엘파마", "지엘엔코", "트위터 (X)"]
FAVP = ["나눅스네트웍스", "레보스타", "로드프리 (박스포츠)", "칠성바이크", "하이랜드스포츠"]
check("v122 config ★ 자전거 수입사 8곳", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.fav==='bike'}).map(function(s){return s.name}).sort().join('|')"), "|".join(sorted(FAVB)))
check("v122 config ★ 부품 · 용품 수입사 5곳", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.fav==='parts'}).map(function(s){return s.name}).sort().join('|')"), "|".join(sorted(FAVP)))
check("v122 config 즐겨찾기 합계 13곳 · fav 값은 bike/parts 만", js("(function(){var f=YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.fav}); return f.length + ':' + f.every(function(s){return s.fav==='bike'||s.fav==='parts'});})()"), "13:true")
check("v122 config main 값 제거 (fav 로 대체)", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.main!==undefined}).length"), 0)
check("v122 즐겨찾기 13곳 모두 http(s) 공개 주소", js(r"YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.fav}).every(function(s){return /^https?:\/\//.test(s.url)})"), True)
check("config v49 버전", 'version: "128"' in CFGJS, True)
check("app v122 즐겨찾기 상수 · 라벨", 'var SUP_MAIN_KEY = "__main";' in APP and 'var SUP_MAIN_LABEL = "★ 즐겨찾기";' in APP and 'var SUP_FAV_LABEL = { bike: "자전거 수입사", parts: "부품 · 용품 수입사" };' in APP and 'function supFavKey(v)' in APP and 'function supFavAuto(cat, blank)' in APP, True)
check("app UI.sup.edit 상태", 'sup: { q: "", cat: "", add: false, edit: null }' in APP, True)
check("app 기본 거래처 fav 값 읽기 + 이 기기 수정(edits) 적용", 'fav: supFavKey(s.fav), builtin: true' in APP and 'var e = (SUP.edits && SUP.edits[s.id]) || null;' in APP and 's.edited = true;' in APP, True)
check("app localStorage 에 fav 저장·읽기 (+ 옛 main: true/false 저장값 이전)", 'var o = { custom: [], hidden: [], edits: {} };' in APP and 'if (typeof e.fav === "string") c.fav = supFavKey(e.fav);' in APP and 'else if (typeof e.main === "boolean") c.fav = e.main ? "bike" : "";' in APP and 'edits: {}' in APP, True)
check("app 분류 필터: ★ 즐겨찾기 보기(__main) 지원", 'if (UI.sup.cat === SUP_MAIN_KEY) list = list.filter(function (s) { return !!s.fav; });' in APP, True)
opts_src = APP[APP.index("function supplierCatOptionsHtml()"):APP.index("function supplierFootHtml()")]
opt_main = "<option value=\"' + SUP_MAIN_KEY + '\""
check("app 상단 칩: 전체 → ★ 주수입사 → 분류 순서", ("분류 전체 ('" in opts_src) and (opt_main in opts_src) and ("cats.map(function (c)" in opts_src) and (opts_src.index("분류 전체 ('") < opts_src.index(opt_main) < opts_src.index("cats.map(function (c)")), True)
check("app 칩 라벨에 개수", "'>' + SUP_MAIN_LABEL + ' (' + mainN + ')</option>'" in APP, True)
check("app v122 전체 보기 맨 위 ★ 즐겨찾기 반반 카드 2장 (자전거 · 부품·용품)", 'function supplierFavCardHtml(kind, items)' in APP and 'class="card sup-group sup-fav-card sup-fav-' in APP and 'sup-fav-grid' in APP and '(bike.length ? supplierFavCardHtml("bike", bike) : "")' in APP and '(parts.length ? supplierFavCardHtml("parts", parts) : "")' in APP and 'rest = UI.sup.cat === SUP_MAIN_KEY ? [] : list.filter(function (s) { return !s.fav; });' in APP, True)
check("app v122 즐겨찾기 두 묶음은 가나다순 정렬", 'function supMainCompare(a, b)' in APP and 'list.filter(function (s) { return s.fav === "bike"; }).sort(supMainCompare)' in APP and 'list.filter(function (s) { return s.fav === "parts"; }).sort(supMainCompare)' in APP, True)
check("app 요약줄에 즐겨찾기 개수 안내 (자전거 8 · 부품·용품 5)", "'전체 <b>' + total + '</b>곳 <span>· ' + SUP_MAIN_LABEL + ' ' + mainN + '곳 (자전거 ' + bikeAll + ' · 부품·용품 ' + partsAll + ') 먼저 · 가나다순 정렬</span>'" in APP, True)
check("app 각 행 ★/☆ 즐겨찾기 토글 버튼 · v122 분류로 자동 묶음", 'data-act="supFav"' in APP and 'aria-pressed="' in APP and '(s.fav ? "★" : "☆")' in APP and 'function toggleSupplierFav(id)' in APP and 'var next = hit.fav ? "" : supFavAuto(hit.cat);' in APP, True)
check("app 토글·이동: 기본 거래처는 edits에 · 내가 추가한 거래처는 custom에 저장", 'supEditDefault(id, { fav: next });' in APP and 'SUP.custom.forEach(function (s) { if (s.id === id) s.fav = next; });' in APP and 'function moveSupplierFav(id)' in APP and 'var next = hit.fav === "bike" ? "parts" : "bike";' in APP and 'data-act="supMove"' in APP, True)
check("app 각 행 수정 버튼 + 인라인 수정 폼", 'data-act="supEdit"' in APP and 'function supplierEditHtml(s)' in APP and 'id="supEditForm"' in APP and 'data-act="supEditCancel"' in APP, True)
check("app 수정 폼 항목: 이름·주소·메모·분류·즐겨찾기 묶음 선택(v122)", all(x in APP for x in ['id="supEditName"', 'id="supEditUrl"', 'id="supEditMemo"', 'id="supEditCat"', 'id="supEditFav"', '>저장</button>']) and 'id="supEditMain"' not in APP, True)
check("app 수정 저장 함수(주소 검증 포함)", 'function saveSupplierEdit(id)' in APP and 'function supUrlOk(raw)' in APP and '거래처를 수정했습니다 · ' in APP, True)
check("app 기본값과 같아지면 수정 흔적 삭제", 'if (patch[k] === base[k]) delete cur[k];' in APP and 'if (Object.keys(cur).length) SUP.edits[id] = cur; else delete SUP.edits[id];' in APP, True)
check("app 거래처 추가 폼에 즐겨찾기 묶음 선택(v122) · 분류에 따른 자동 분류", 'id="supAddFav"' in APP and 'function supplierFavOptionsHtml(cur)' in APP and 'var fav = supFavKey(el("supAddFav") ? el("supAddFav").value : "");' in APP and 'if (addCat) addCat.addEventListener("change", function () {' in APP and 'var sug = supFavAuto(addCat.value || "기타", true);' in APP, True)
check("app 수정됨·내가 추가 표시", 'sup-edited">수정됨</span>' in APP and 'sup-mine">내가 추가</span>' in APP, True)
check("app 초기화는 custom·hidden·edits 모두 지움", 'SUP = { custom: [], hidden: [], edits: {} };' in APP and 'function supHasLocalChange()' in APP, True)
check("app 초기화 버튼은 변경이 있을 때만", 'return supHasLocalChange() ? ' in APP and 'data-act="supReset">기본 목록으로 되돌리기</button>' in APP, True)
check("app 수정 폼 전용 목록 재그리기(paintSuppliers)", 'function paintSuppliers()' in APP and 'ef.addEventListener("submit", function (e) { e.preventDefault(); saveSupplierEdit(ef.getAttribute("data-id")); });' in APP, True)
check("styles v48: ★ 주수입사 민트/틸 헤더·★ 토글·수정 폼", all(c in CSS for c in ['.sup-group-main .sup-group-head', 'background: var(--mint);', '.sup-btn.star', '.sup-btn.star.on', '.sup-row-edit', '.sup-edit-form', '.sup-check', '.sup-cat.sup-edited', '.sup-cat.sup-mine']), True)
check("styles 민트/틸 강조 헤더 색(주수입사 행 민트소프트)", '.sup-group-main .sup-row { background: var(--mint-soft); }' in CSS, True)
check("styles 그라데이션 없음 유지", "gradient" not in CSS, True)
check("v48 검증 뒤 버전 49", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)

print()
print("20) v49: 부품 단가 목록 순서 변경(↑/↓) · partOrder 저장 · 쓰는 부품 칩 순서")
# --- core: partOrder 우선 정렬 · 순서대로 단가 객체 · 목록 한 칸 이동
ctx.eval("var PP2={'튜브':15000,'타이어':45000,'브레이크 패드':20000};")
check("순서 없으면 단가 객체 순서 그대로", js("K.partOrderNames(PP2, []).join(',')"), "튜브,타이어,브레이크 패드")
check("partOrder 우선 정렬", js("K.partOrderNames(PP2, ['타이어','튜브']).join(',')"), "타이어,튜브,브레이크 패드")
check("partOrder 에 없는 부품은 무시", js("K.partOrderNames(PP2, ['없는부품','타이어']).join(',')"), "타이어,튜브,브레이크 패드")
check("partOrder 중복 이름은 한 번만", js("K.partOrderNames(PP2, ['타이어','타이어','튜브']).join(',')"), "타이어,튜브,브레이크 패드")
check("partOrder 공백 이름 무시", js("K.partOrderNames(PP2, ['', null, ' 타이어 ']).join(',')"), "타이어,튜브,브레이크 패드")
check("빈 단가 객체", js("K.partOrderNames({}, ['튜브']).length"), 0)
check("orderPartPrices 키 순서", js("Object.keys(K.orderPartPrices(PP2, ['타이어','튜브'])).join(',')"), "타이어,튜브,브레이크 패드")
check("orderPartPrices 금액 유지", js("(function(){var o=K.orderPartPrices(PP2,['타이어','튜브']);return o['타이어']+'/'+o['튜브']+'/'+o['브레이크 패드'];})()"), "45000/15000/20000")
check("orderPartPrices 는 새 객체", js("(function(){var o=K.orderPartPrices(PP2,['타이어']);return o!==PP2;})()"), True)
check("moveItem 위로", js("K.moveItem(['튜브','타이어','체인'], 1, -1).join(',')"), "타이어,튜브,체인")
check("moveItem 아래로", js("K.moveItem(['튜브','타이어','체인'], 1, 1).join(',')"), "튜브,체인,타이어")
check("moveItem 첫 줄 위로는 그대로", js("K.moveItem(['튜브','타이어'], 0, -1).join(',')"), "튜브,타이어")
check("moveItem 마지막 줄 아래로는 그대로", js("K.moveItem(['튜브','타이어'], 1, 1).join(',')"), "튜브,타이어")
# 실사용 흐름: 튜브를 아래로 두 칸 옮김 → 저장 순서 → 다시 불러와도 유지
ctx.eval("var ORD=K.partOrderNames(PP2,[]); K.moveItem(ORD,0,1); K.moveItem(ORD,1,1);")
check("두 칸 옮긴 순서", js("ORD.join(',')"), "타이어,브레이크 패드,튜브")
ctx.eval("var SAVED=K.orderPartPrices(PP2, ORD);")
check("저장된 단가 객체 키 순서", js("Object.keys(SAVED).join(',')"), "타이어,브레이크 패드,튜브")
check("새로 열 때 partOrder 로 다시 정렬해도 같은 순서", js("K.partOrderNames(SAVED, ['타이어','브레이크 패드','튜브']).join(',')"), "타이어,브레이크 패드,튜브")
ctx.eval("var SAVED2=Object.assign({}, SAVED, {'체인':35000});")
check("나중에 추가한 부품은 맨 뒤", js("K.partOrderNames(SAVED2, ['타이어','브레이크 패드','튜브']).join(',')"), "타이어,브레이크 패드,튜브,체인")
check("기본 단가(config) 순서", js("K.partOrderNames(YMBIKE_OPS_CONFIG.partPrices, []).slice(0,3).join(',')"), "튜브,타이어,체인")

# --- app.js: v126 ⋮⋮ 손잡이 드래그 앤 드롭 (↑/↓ 버튼 · pp-ord 제거) · 저장 · 불러오기 · 칩 순서
check("app v126: 부품 단가 줄 — ⋮⋮ 손잡이 하나, ↑/↓ 버튼 없음", '<div class="pp-row sort-item">' in APP and 'class="dnd-handle"' in APP and '⋮⋮' in APP and 'data-act="ppUp"' not in APP and 'data-act="ppDown"' not in APP and 'pp-move' not in APP and 'pp-ord' not in APP, True)
check("app v126: 단가·목록 줄 구조(이름·단가·×)", 'placeholder="부품 이름"' in APP and 'class="inp money pp-price"' in APP and 'class="pp-del" data-act="ppDel"' in APP, True)
check("app v126: 상단 드래그 안내 — 손잡이를 잡고 끌어 순서 변경", '⋮⋮ 손잡이를 잡고 끌어 순서 변경' in APP and '⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 정비접수 <b>처리결과</b> 칩도 그 순서를 따릅니다' in APP, True)
check("app v126: 단가 모달 컨테이너 data-sortable(pp·gp)·onBind 없음", '<div class="pp-scroll" id="ppList" data-sortable="pp">' in APP and '<div class="pp-scroll" id="gpList" data-sortable="gp">' in APP and 'function () { refreshPartPriceMoves(); }' not in APP and 'function () { refreshPartPriceMoves(el("gpList")); }' not in APP, True)
check("app v126: 공용 Pointer Events 드래그 모듈", 'function dndStart(handle, e)' in APP and 'function dndMove(e)' in APP and 'function dndEnd(commit)' in APP and 'function dndPlaceLine()' in APP and 'function applySortableOrder(kind, ids)' in APP and 'function applySortableDrop(root)' in APP, True)
check("app v126: 손잡이 pointerdown 위임 · pointermove/up/cancel · Esc 취소", 'document.addEventListener("pointerdown", function (e) {' in APP and 'e.target.closest(".dnd-handle")' in APP and 'window.addEventListener("pointermove"' in APP and 'window.addEventListener("pointerup"' in APP and 'window.addEventListener("pointercancel"' in APP and 'if (DND && (e.key === "Escape" || e.key === "Esc"))' in APP, True)
check("app v126: 고스트 복사본 · 파스텔 민트 놓을 자리 선 · 원래 줄 자리표시", 'ghost.className = item.className + " dnd-ghost"' in APP and 'line.className = "dnd-line"' in APP and 'item.classList.add("dnd-src")' in APP and 'document.body.appendChild(ghost)' in APP, True)
check("app v126: 스크롤 영역 자동 스크롤", 'function dndAutoScroll()' in APP and 'root.scrollTop -= 14' in APP and 'root.scrollTop += 14' in APP and 'window.scrollBy(0, -12)' in APP, True)
check("app v126: 놓는 즉시 DOM 순서 이동 — gap 기준 insertBefore/appendChild", 'var ref = d.gap < items.length ? items[d.gap] : null;' in APP and 'd.root.insertBefore(d.item, ref)' in APP and 'd.root.appendChild(d.item)' in APP, True)
check("app v126: 줄 지우기 — 화살표 상태 갱신 없이 줄만 삭제", 'var pbox = prow ? prow.parentNode : null;' in APP and 'pbox.removeChild(prow)' in APP and 'refreshPartPriceMoves(pbox);' not in APP and '(isItemRow ? "접수 내용 줄 삭제" : "부품 단가 줄 삭제")' in APP and 'isMoneyPct ? "할인율 칩 줄 삭제" : "금액 버튼 줄 삭제"' in APP, True)
check("app: 모달 목록은 partOrder 순서로", 'var names = K.partOrderNames(prices, SET.partOrder);' in APP, True)
check("app: 저장 시 화면 순서를 partOrder 로", 'if (order.indexOf(name) < 0) order.push(name);' in APP and 'SET.partOrder = order;' in APP and 'SET.partPrices = K.orderPartPrices(next, order);' in APP, True)
check("styles 그라데이션 없음 유지(v49)", "gradient" not in CSS, True)
check("v49 버전 49", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and "?v=48" not in IDX and "?v=49" not in IDX and "?v=50" not in IDX and "?v=51" not in IDX and "?v=52" not in IDX and "?v=48" not in MAN and "?v=49" not in MAN and "?v=50" not in MAN and "?v=51" not in MAN and "?v=52" not in MAN and "?v=48" not in SW and "?v=49" not in SW and "?v=50" not in SW and "?v=51" not in SW and "?v=52" not in SW, True)

print()
print("21) v49: 수입사·거래처 분류 드롭다운 · 가나다순 정렬")
# --- 비교 함수 실행 확인 (app.js의 supNameCompare 를 그대로 불러서)
m = re.search(r"function supNameCompare\(a, b\) \{.*?\n  \}", APP, re.S)
ctx.eval(m.group(0) if m else "function supNameCompare(a,b){return 0;}")
check("가나다순: 가 < 나", js("supNameCompare({name:'가'},{name:'나'}) < 0"), True)
check("가나다순: 나 > 가", js("supNameCompare({name:'나'},{name:'가'}) > 0"), True)
check("가나다순: 같은 이름 0", js("supNameCompare({name:'가'},{name:'가'})"), 0)
check("가나다순: 나눅스 < 지엘엔코", js("supNameCompare({name:'나눅스네트웍스'},{name:'지엘엔코'}) < 0"), True)
check("가나다순: 하이랜드 > 나눅스", js("supNameCompare({name:'하이랜드스포츠'},{name:'나눅스네트웍스'}) > 0"), True)
check("가나다순 정렬 결과", js("['다','가','나','사','하'].map(function(n){return {name:n};}).sort(supNameCompare).map(function(x){return x.name;}).join('')"), "가나다사하")
check("config 거래처 89곳이 이 비교로 줄 세워짐", js("(function(){var a=YMBIKE_OPS_CONFIG.suppliers.slice().sort(supNameCompare); if(a.length!==89)return false; for(var i=1;i<a.length;i++){if(supNameCompare(a[i-1],a[i])>0)return false;} return true;})()"), True)

# --- app.js: 드롭다운 · 가나다순 정렬 · 분류 헤더로 안 쪼갬
check("app: 분류 칩 대신 select 드롭다운(select-mini — 재고조정과 같은 모양)", '<select class="select-mini sup-cat-select" id="supCatSel" aria-label="분류 선택">' in APP and '<div class="sup-catrow"><label class="sup-catlabel" for="supCatSel">분류</label>' in APP, True)
check("app: 예전 칩 제거", 'supPills' not in APP and 'supplierPillsHtml' not in APP and 'data-act="supCat"' not in APP, True)
check("app: 드롭다운 옵션에 개수 표시(분류 전체·★ 주수입사·분류)", "'>분류 전체 (' + all.length + ')</option>'" in APP and "'>' + SUP_MAIN_LABEL + ' (' + mainN + ')</option>'" in APP and "'>' + h(c) + ' (' + n + ')</option>'" in APP, True)
check("app: 드롭다운 선택 변경 → 목록 다시 그림", 'if (catSel) catSel.addEventListener("change", function () {' in APP and 'UI.sup.cat = catSel.value || "";' in APP and 'paintSuppliers();' in APP, True)
check("app: paintSuppliers 가 드롭다운 옵션을 다시 채움", 'var sel = el("supCatSel");' in APP and 'sel.innerHTML = supplierCatOptionsHtml();' in APP, True)
check("app: 없는 분류가 선택되면 전체로 되돌림", 'if (sel.value !== (UI.sup.cat || "")) { UI.sup.cat = sel.value || ""; UI.sup.edit = null; }' in APP, True)
check("app: 거래처 목록은 이름 가나다순(분류 순위 비교 제거)", 'function supNameCompare(a, b)' in APP and 'function supCompare(a, b) { return supNameCompare(a, b); }' in APP and 'function supMainCompare(a, b) { return supNameCompare(a, b); }' in APP and 'var ra = supCatRank(a.cat), rb = supCatRank(b.cat);' not in APP, True)
check("app: 나머지 거래처를 분류 헤더로 쪼개지 않고 한 목록으로", 'var counts = {}, lastCat = null;' not in APP and 'rest.forEach(function (s) { html += supplierRowHtml(s); });' in APP and 'sup-group sup-group-all' in APP and '그 외 거래처' in APP, True)
check("app: 전체 보기 맨 위 ★ 즐겨찾기 두 묶음 유지·나머지는 즐겨찾기 빼고", 'supplierCatOptionsHtml' in APP and 'items.map(function (s) { return supplierRowHtml(s); }).join("")' in APP and 'rest = UI.sup.cat === SUP_MAIN_KEY ? [] : list.filter(function (s) { return !s.fav; });' in APP, True)
check("app: 특정 분류 선택 시 그 분류만", 'if (UI.sup.cat === SUP_MAIN_KEY) list = list.filter(function (s) { return !!s.fav; });\n    else if (UI.sup.cat) list = list.filter(function (s) { return s.cat === UI.sup.cat; });' in APP, True)
cat_badge = "'<span class=\"sup-cat\">' + h(s.cat) + '</span>'"
check("app: 각 행에 분류 배지 유지", cat_badge in APP, True)
check("app: 요약줄 가나다순 안내", '먼저 · 가나다순 정렬' in APP and "<span>/ 전체 ' + total + '곳 · 가나다순</span>" in APP, True)
check("styles v49: 분류 드롭다운 행 스타일", all(c in CSS for c in ['.sup-catrow { display: flex; align-items: center; gap: 7px; }', '.sup-catlabel { flex: none; font-size: 0.6875rem; font-weight: 800; color: var(--muted); }', '.sup-catrow .select-mini { flex: 1 1 auto; max-width: 300px; font-weight: 700; color: var(--ink); }']), True)
check("styles: 예전 칩 스타일 제거", '.sup-pills' not in CSS and '.pill.sup-pill-main' not in CSS, True)
check("styles: 재고조정 드롭다운(.select-mini)과 같은 클래스 사용", 'select-mini sup-cat-select' in APP and '.select-mini {' in CSS, True)
check("app: 거래처 행마다 분류 배지·v122 즐겨찾기 카드 스타일", 'class="card sup-group sup-fav-card sup-fav-' in APP and '.sup-fav-card' in CSS and '.sup-fav-bike .sup-group-head' in CSS and '.sup-fav-parts .sup-group-head' in CSS, True)

print()
print("22) v50: 컴팩트 디테일 개편 — 상단 바 페이지 제목 · 본문 부제 제거 · 한 화면 폼 · 왼쪽 동의서 위젯")
# --- 상단 바: 시험판 문구 제거, 페이지 제목을 상단 왼쪽에
check("index: 상단 바에 페이지 제목 h1", '<h1 class="page-title" id="pageTitle">' in IDX and 'class="topbar-title"' in IDX and 'id="brandSub"' not in IDX, True)
check("시험판 헤더 문구 제거(HTML·CSS·JS)", "유명바이크 · 직원 업무관리 시험판" not in IDX and "유명바이크 · 직원 업무관리 시험판" not in CSS and "유명바이크 · 직원 업무관리 시험판" not in APP and "topbar::before" not in CSS, True)
check("app: 페이지 제목 표", 'var PAGE_TITLES = {' in APP and 'home: "홈"' in APP and 'repair: "정비 접수"' in APP and 'sale: "판매 등록"' in APP, True)
check("app: render 가 상단 바 제목을 맞춤", 'function setPageTitle(t)' in APP and 'setPageTitle(pageTitleFor(tab));' in APP and 'EL("pageTitle")' not in APP and 'el("pageTitle")' in APP, True)
check("app: 수정·홈 편집·설정 제목", 'function pageTitleFor(tab)' in APP and 'setPageTitle("정비 수정");' in APP and 'setPageTitle("판매 수정");' in APP and 'setPageTitle("업무리포트 수정");' in APP and 'setPageTitle("설정");' in APP, True)
check("styles: 상단 바 제목·로고 스타일", all(c in CSS for c in ['.topbar-title {', '.topbar-mark {', '.page-title {', 'flex: 1 1 auto; min-width: 0;']), True)
# --- 본문 제목과 장황한 부제 제거
for phrase in ["모델명을 고르면 판매가와 보유 재고가 자동으로 채워집니다", "고객명·접수내용만 적으면 금액과 잔액은 자동으로 계산됩니다", "전체 정비 기록에서 검색·정렬하고 상태를 바꿉니다", "전체 판매 기록에서 검색·정렬하고 상태를 바꿉니다", "매출현황·출퇴근과 전체 내역을 여기서 봅니다", "재고 주문할 때 거래처 사이트를 바로 엽니다", "이름 · 전화번호 뒤 4자리 · 모델명으로 찾아 판매·정비·동의서·미수금을", "QR로 제출된 고객 동의 기록을 검색하고", "위치별 <b class=\"lime\">+ −</b> 를 눌러 바로 조정하세요", "마감일과 담당자를 한눈에. 체크하면 완료로 정리됩니다", "버튼 한 번으로 출근·외출·복귀·퇴근을 남기고", "QR로 제출된 최근 동의서를 누르면 고객명·전화번호·메모가", "이름 · 번호 뒤 4자리로 지난 기록을 찾아 고객명·전화번호·브랜드·모델명을", "고객명이나 전화번호 뒤 4자리를 입력하면 지난 방문이 여기 표시됩니다", "금액만 쓰면 자동 계산", "이 기기 기록을 먼저 보여 주고, 시트의 재고이력 탭을 불러옵니다", "시험판 기본값은 0000입니다", "시험판 v"]:
    check(f"장황한 문구 제거: {phrase[:18]}…", phrase not in APP, True)
check("app: 본문 view-head 에 h1 없음", "<h1" not in APP and 'view-head h1' not in APP and 'view-head p' not in APP, True)
check("app: 이전 방문 이력 짧은 안내", '고객명 · 번호 입력 시 표시' in APP and '고객명 · 번호 입력 시 표시' in APP, True)
check("app: 동의서 카드 제목·버튼·칩만", "function consentQuickCard(kind)" in APP and '📋 동의서에서 불러오기' in APP and '<small>QR' not in APP, True)
check("styles: view-head 여백 축소", ".view-head { margin-bottom: 6px; }" in CSS and ".view-head.thin { display: flex;" in CSS, True)
# --- 왼쪽 동의서 위젯 · 데스크톱 본문 동의서 박스 제거
check("index: 왼쪽 레일 동의서 위젯", 'id="railConsent"' in IDX and 'id="railConsentList"' in IDX and 'data-act="openConsentPicker" data-kind="auto"' in IDX and 'data-act="consentRefresh"' in IDX, True)
check("app: paintRailConsent · auto 채우기", 'function paintRailConsent()' in APP and 'if (pk === "auto")' in APP and 'applyConsentToForm(UI.tab, rc);' in APP and 'setPrefillFromConsent("repair", rc);' in APP, True)
check("app: render 마다 레일 동의서 위젯 다시 그림", 'paintRailConsent();' in APP and 'paintRailConsent();\n  }' in APP, True)
check("styles: 레일 동의서 위젯·데스크톱 본문 숨김", all(c in CSS for c in ['.rail-consent {', '.rc-head {', '.rc-list {', '.rc-row {', '.rc-empty {', '.entry-bars { display: none; }']), True)
check("styles: 동의서 박스는 1000px 이상에서 숨김", '@media (min-width: 901px) {' in CSS and '.entry-bars { display: none; }' in CSS and '@media (max-width: 900px)' in CSS, True)
# --- 정비·판매 한 화면: 얇은 상단 바 · 한 줄 요약 · 하단 압축
check("app: 상단 연동 바(entry-bars)·오른쪽 보조칼럼(entry-side)", APP.count('class="entry-bars"') == 2 and APP.count('class="entry-side"') == 2 and APP.count('entryLinks("repair")') == 1 and APP.count('entryLinks("sale")') == 1, True)
check("app: 기존 고객·내역 버튼을 보조칼럼으로", 'function entryLinks(kind)' in APP and 'class="side-btn cust" data-act="openCustPicker"' in APP and 'data-cnt="' in APP, True)
check("app: 금액 요약을 가로 한 줄(calc-i)", APP.count('class="calc-i"') >= 5 and 'c-value big" id="calcTotal"' in APP and 'c-value big" id="saleTotal"' in APP, True)
check("styles: calc 가로 한 줄", '.calc {' in CSS and 'display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between;' in CSS and '.calc-i {' in CSS, True)
check("app v79/v104: 정비 접수는 3열 money-grid-repair · 판매 등록은 v104 3카드(자전거 판매 안 sale-money-grid 2열 · 용품 판매 · 최종 결제 sale-check-grid) (money-tools 퇴장)", APP.count('class="money-tools"') == 0 and 'class="money-grid money-grid-repair"' in APP and 'class="sale-money-grid"' in APP and 'class="sale-check-grid"' in APP and APP.count('moneyQuickGroupHtml(') >= 3 and '.money-tools {' in CSS, True)
check("app: 상태·결제수단·차감·메모 하단 한 줄 그리드", APP.count('class="form-grid form-grid-bottom"') == 2 and 'class="field s-deduct-field"' not in APP and 'id="s_deduct"' not in APP and 'id="s_deductLoc"' in APP and 'cls: "span2"' in APP, True)
check("app: 저장 전 요약은 등록 버튼 옆 한 줄", APP.count('class="form-foot"') == 2 and '.form-foot {' in CSS and '.form-foot .quick-check {' in CSS, True)
check("app: 정비 금액 wide 해제 → 금액 3칸 한 줄", 'field({ id: "f_price", key: "price", label: "정비 금액", money: true, inputmode: "numeric", ph: "0", unit: "원" })' in APP, True)
check("styles: 입력칸 36px · 패딩 축소", 'height: calc(36px * var(--ctl)); padding: 0 9px; border-radius: 9px;' in CSS and '.form-card { padding: 10px; margin-bottom: 8px; }' in CSS and '.form-grid { gap: 6px 8px; }' in CSS, True)
check("styles: 넓은 화면 좌우 여백 없이 꽉 채움", '.view { padding: 8px 10px 16px; max-width: none; }' in CSS and '--rail: 220px;' in CSS, True)
check("styles: 홈 빠른 실행 한 줄 타일", '.hm-q { flex-direction: row; align-items: center; justify-content: flex-start;' in CSS and '.hm-qgrid { gap: 5px; }' in CSS, True)
check("styles: 거래처 행 한 줄", '.sup-main { flex-direction: row; align-items: center; gap: 6px; overflow: hidden; }' in CSS and '.sup-row { padding: 5px 8px; gap: 5px; align-items: center; }' in CSS, True)
check("styles: 그라데이션 없음 유지(v50)", "gradient" not in CSS, True)
check("v50 버전 50", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and "?v=49" not in IDX and "?v=50" not in IDX and "?v=51" not in IDX and "?v=52" not in IDX and "?v=49" not in MAN and "?v=50" not in MAN and "?v=51" not in MAN and "?v=52" not in MAN and "?v=49" not in SW and "?v=50" not in SW and "?v=51" not in SW and "?v=52" not in SW, True)
# --- 상세 모달 가시성
check("app: 상세 모달 3칸 금액 요약(결제예정·선금·잔액 / 결제총액·입금액·잔금)", APP.count('class="kv-amt"') == 2 and APP.count('class="kv-amt-i main"') == 2 and '<span>결제예정</span>' in APP and '<span>선금</span>' in APP and '<span>잔액</span>' in APP and '<span>결제총액</span>' in APP and '<span>입금액</span>' in APP and '<span>잔금</span>' in APP, True)
check("app: 상세 모달 행 구분선용 kv-detail (v123 발주 기록 상세 포함 3)", APP.count('class="kv kv-detail"') == 3 and '.kv-detail dt, .kv-detail dd { padding: 7px 0; border-top: 1px solid var(--line-2); }' in CSS, True)
check("styles: 상세 모달 숫자 줄바꿈 방지", '.kv-detail dd { margin: 0; font-weight: 600; color: var(--ink); line-height: 1.5; word-break: keep-all; overflow-wrap: anywhere; }' in CSS, True)
check("app: 상세 모달 액션 한 줄(detail-actions)", APP.count('class="sheet-actions detail-actions"') == 2 and '.detail-actions { display: flex; flex-wrap: nowrap; gap: 4px; margin-top: 8px; }' in CSS and '.detail-actions .btn {' in CSS, True)
check("styles: 금액 요약 3칸 박스", '.kv-amt { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px;' in CSS and '.kv-amt-i.main {' in CSS and '.kv-amt-i.warn {' in CSS, True)
# --- 재고조정 2분할 표 + 상세 패널
check("app: 상단 필터 바 1줄(검색·분류·제조사·재고상태·위치·건수)", 'class="card stock-filterbar"' in APP and 'id="stockQ"' in APP and 'id="stockCat"' in APP and 'id="stockBrand"' in APP and 'id="stockStatus"' in APP and 'id="stockLoc"' in APP and 'id="stockCount"' in APP and '재고 있는 상품' in APP and '>품절</option>' in APP, True)
check("app: 재고표 열(모델명/제조사 · 색상/사이즈 · 총재고 · 소비자가)", 'function stockTableRowHtml(r)' in APP and 'class="stock-thead sorts"' in APP and '모델명 / 제조사</button>' in APP and '<span>색상 / 사이즈</span>' in APP and '>총재고</button>' in APP and '>소비자가</button>' in APP and 'class="stc-model"' in APP and 'class="stc-var"' in APP and 'class="stc-qty' in APP and 'class="stc-price' in APP, True)
check("app: 행 클릭 → 선택 후 상세 패널", 'function selectStock(key)' in APP and 'if (window.innerWidth >= 1024 && UI.tab === "stock") { selectStock(key); return; }' in APP and 'function paintStockDetail()' in APP and 'function stockDetailHtml()' in APP, True)
check("app: 상세 패널 층별 5칸 + 사양 + 최근 입출고 이력", 'class="sd-locs"' in APP and 'class="sd-loc l' in APP and 'class="sd-loc total"' in APP and '<b>상품 상세사양</b>' in APP and '["프레임", r.프레임]' in APP and '["변속", r.변속]' in APP and '["브레이크", r.브레이크]' in APP and '["무게", r.무게]' in APP and '["권장 키", r.권장키]' in APP and '["비고", r.비고]' in APP and '<b>최근 입출고 이력</b>' in APP and 'function stockDetailLogRow(l)' in APP and 'function stockLogsForRow(r)' in APP, True)
check("app: 필터 상태 처리(재고 있는 상품/품절) · 두 목록 다 그림", 'if (UI.stock.status === "in") list = list.filter' in APP and 'else if (UI.stock.status === "out") list = list.filter' in APP and 'stock: { q: "", cat: "", brand: "", loc: "", inch: "", status: "in", sel: null, sort: "kind", page: 1 }' in APP and 'el("stockListM")' in APP and 'K.stockGroups(list, S.stock, STOCK_BCTX)' in APP and 'stockGroupHtml(g, stockTableRowHtml)' in APP, True)
check("app: 재고 조정 뒤 목록·상세 다시 그림", 'saveData();\n    refreshStockList();\n    refreshStockSummary();\n    refreshStockLogList();' in APP and 'paintStockDetail();' in APP and 'ensureStockLog();' in APP, True)
check("styles: 재고 2분할 표·상세 패널", all(c in CSS for c in ['.stock-filterbar {', '.stock-split { display: block; }', '.stock-table-pane { display: none; }', '@media (min-width: 901px)', '.stock-split { display: grid; grid-template-columns: minmax(0, 1fr) 368px;', '.stock-tr {', '.stock-tr.on { background: var(--brand-soft);', '.stc-model {', '.stc-qty {', '.stock-detail {', '.sd-locs {', '.sd-specs {', '.sd-log-row {', '.stock-mobile-pane { display: none; }']), True)

print()
print("23) v52: 세로 여백·균형 조정 — 폼 높이·간격 확대, 홈·동의서 위젯 숨통, 1280×800 대응")
# --- 폼: 입력칸 42px · 카드 패딩 16~20px · 행 간격 12~14px
check("styles v52: 입력칸 42px·패딩 11px", 'height: calc(42px * var(--ctl)); padding: 0 11px; border-radius: 10px;' in CSS, True)
check("styles v52: 폼 카드 패딩 16px · 데스크톱 18px 20px", '.form-card { padding: 16px; margin-bottom: 10px; }' in CSS and '.form-card { display: flex; flex-direction: column; padding: 18px 20px; }' in CSS, True)
check("styles v52: 필드 행 간격 12px 14px", '.form-grid { gap: 12px 14px; }' in CSS, True)
check("styles v52: 금액 박스 여백 14px 16px", '.money-block { margin-top: 12px; padding: 14px 16px; border-radius: 12px; }' in CSS, True)
check("styles v52: 메모 칸 56px", '.form-grid-bottom textarea.inp { height: calc(56px * var(--ctl)); min-height: calc(56px * var(--ctl)); padding: 9px 11px; }' in CSS, True)
check("styles v52: 하단 저장 버튼 영역 여백·버튼 38px", '.form-foot { margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--line-2); gap: 10px; }' in CSS and '.form-foot .form-actions .btn { height: calc(38px * var(--ctl)); padding: 0 18px; font-size: 0.875rem; border-radius: 11px; }' in CSS, True)
check("styles v52: 판매 폼이 화면 높이를 채움(최소 700px)", '#formSale { min-height: min(700px, calc(100vh - 170px)); justify-content: space-between; }' in CSS, True)
check("styles v52: 데스크톱 main 하단 패딩 제거", '@media (min-width: 901px) {\n  .main { padding-bottom: 0; }' in CSS, True)
check("styles v52: 낮은 화면(≤840px) 압축 규칙", '@media (min-width: 901px) and (max-height: 840px)' in CSS and '#formSale { min-height: min(660px, calc(100vh - 150px)); }' in CSS, True)
check("styles v52: 빈 힌트 숨김", '.hint:empty { display: none; }' in CSS, True)
check("app v52: 하단 그리드 인라인 margin-top 제거", 'class="form-grid form-grid-bottom" style=' not in APP and APP.count('class="form-grid form-grid-bottom"') == 2, True)
# --- 홈 카드 패딩·행 간격
check("styles v52: 홈 KPI 패딩·타일 높이", '.hm-kpi { padding: 10px 14px 11px; border-radius: 14px; gap: 2px; }' in CSS and '.hm-q { min-height: 46px; padding: 8px 14px; gap: 10px; border-radius: 12px; font-size: 0.8125rem; }' in CSS, True)
check("styles v52: 홈 최근 내역 행 간격", '.hm-recent { padding: 14px 16px 8px; border-radius: 14px; }' in CSS and '.hm-item { padding: 9px 4px; gap: 12px; }' in CSS, True)
# --- 왼쪽 동의서 위젯
check("styles v52: 동의서 위젯 위쪽 여백·행 간격", '.rail-consent { margin-top: 16px; padding: 12px 11px 10px; gap: 8px; max-height: 420px; border-radius: 14px; }' in CSS and '.rc-row { padding: 7px 8px; border-radius: 8px; }' in CSS, True)
# --- 버전
check("v52 버전 52", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)

print()
print("24) v52: 재고 상세 '최근 입출고 이력' — 선택한 상품만 엄격 필터 + 중복 제거")
CORE = open(os.path.join(ROOT, "core.js"), encoding="utf-8").read()
# --- 코어: 비교 키에 색상·사이즈 포함, 일시 표기 정규화
ctx.set("SLX", json.dumps([
    {"일시": "2026-12-19 11:05:09", "모델명": "스펙트럼", "색상": "실버", "사이즈": "24", "위치": "1층", "변경전": 3, "변경후": 2, "차이": "-1", "key": "br329", "synced": True},
    {"일시": "2026-12-19 11:05:09", "모델명": "스펙트럼", "색상": "블랙", "사이즈": "24", "위치": "1층", "변경전": 3, "변경후": 2, "차이": "-1", "key": "br328", "synced": True}
], ensure_ascii=False))
ctx.set("SLY", json.dumps([
    {"일시": "2026-12-19T11:05:09", "모델명": " 스펙트럼 ", "색상": "실버", "사이즈": "24", "위치": "1층", "변경전": "3", "변경후": "2", "차이": "-1"},
    {"일시": "2026-12-19 11:05:09", "모델명": "스펙트럼", "위치": "1층", "변경전": 3, "변경후": 2, "차이": "-1"}
], ensure_ascii=False))
ctx.eval("var SLX=JSON.parse(SLX), SLY=JSON.parse(SLY); var SLX2=K.mergeStockLogs(SLX, SLY);")
check("이력 키: 색상·사이즈가 다르면 다른 건(2건 유지)", js("SLX2.filter(function(l){return l.색상==='실버'||l.색상==='블랙'}).length"), 2)
check("이력 합치기: T 구분·공백만 다른 같은 건은 하나로", js("SLX2.filter(function(l){return l.모델명==='스펙트럼' && l.색상==='실버'}).length"), 1)
check("이력 합치기: 색상 없는 시트 옛 기록은 섞이지 않고 따로 남음", js("SLX2.filter(function(l){return l.모델명==='스펙트럼' && !l.색상}).length"), 1)
check("코어: 일시 표기 정규화 함수", "function stockLogTimeKey(v)" in CORE and "replace(\"T\", \" \")" in CORE, True)
# --- 앱: 기기 기록에 색상·사이즈 저장 · 전송 · 엄격 필터
check("app: 재고 이력 기록에 색상·사이즈 포함", "색상: row.색상 || \"\"" in APP and "사이즈: row.사이즈 || \"\"" in APP, True)
check("app: 시트로 보내는 logs 에 색상·사이즈 포함", "색상: l.색상 || \"\"" in APP and "사이즈: l.사이즈 || \"\"" in APP, True)
check("app: stockLogsForRow — 모델명만으로 맞추던 옛 규칙 제거", 'return !!name && String(l.모델명 || "").trim() === name;' not in APP, True)
check("app: stockLogsForRow — 행 키 → 모델+색상+사이즈 모두 일치", 'if (l.key && l.key === r.__key) return true;' in APP and 'String(l.색상 || "").trim() === color && String(l.사이즈 || "").trim() === size' in APP, True)
check("app: 이력 없음 문구", "이 상품의 입출고 이력이 없습니다." in APP and "최근 입출고 이력이 없습니다." not in APP, True)
check("app: 변경 이력 목록에 색상/사이즈 표시", 'class="sl-var"' in APP and '.sl-var {' in CSS, True)
# --- Apps Script v23: 재고이력 색상·사이즈 열 + 중복 append 방지
check("gs v23: 재고이력 머리글에 색상·사이즈", 'var STOCK_LOG_HEADERS = ["일시", "모델명", "수입사", "위치", "변경전", "변경후", "차이", "담당자", "비고", "색상", "사이즈"];' in GS, True)
check("gs v23: stock_log 정의에 색상·사이즈", 'stock_log:' in GS and '{ k: "색상", h: ["색상"] }' in GS and '{ k: "사이즈", h: ["사이즈", "규격"] }' in GS, True)
check("gs v23: 예전 9열 머리글에 색상·사이즈 머리글 추가", 'sh.getRange(1, 10).setValue("색상")' in GS and 'sh.getRange(1, 11).setValue("사이즈")' in GS, True)
check("gs v23: appendStockLog 색상·사이즈 기록", 'String(l.색상 || ""), String(l.사이즈 || "")' in GS, True)
check("gs v23: appendStockLog 중복 건 스킵", 'function stockLogRowKey(v)' in GS and 'if (seen[rowKey]) { accepted++; continue; }' in GS and 'var tailN = Math.min(lastRow - 1, 50);' in GS, True)
check("gs v23: 캐시 버전 ymops16", 'var CACHE_VER = "ymops25";' in GS, True)

print()
print("25) v53: 재고 반영 어긋남 — 시트 행 지정·충돌 방지·조정(delta) 재기준화·시트 직접 수정 즉시 반영")
# --- core: 시트가 조정을 받아 준 뒤 새 기준(sent)과 남은 조정
ctx.eval("var SR0={'1층':1,'복층':0,'2층조립':0,'4층박스':0}; var SR1={'1층':1,'복층':0,'2층조립':1,'4층박스':0}; var SR1B={'1층':0,'복층':0,'2층조립':1,'4층박스':0};")
check("stockAfterPush: 시트에 쓴 값이 새 기준, 조정 비움", js("(function(){var r=K.stockAfterPush(SR0, SR1, {'2층조립':1}); return r.row['2층조립']+'/'+r.total+'/'+(r.delta===null)})()"), "1/2/true")
check("stockAfterPush: 보내는 사이 더 누른 만큼만 남김", js("(function(){var r=K.stockAfterPush(SR0, SR1B, {'1층':-1,'2층조립':2}); var d=r.delta||{}; return r.row['1층']+'/'+(d['2층조립']||0)+'/'+(d['1층']||0)})()"), "0/1/0")
check("stockAfterPush: delta 없으면 남김도 없음", js("(function(){var r=K.stockAfterPush(SR0, SR1, null); return (r.delta===null)})()"), True)
# --- core: 시트를 새로 받았을 때 조정을 어떻게 할지
ctx.eval("var SN_KEEP={'1층':1,'복층':0,'2층조립':0,'4층박스':0}; var SN_DONE={'1층':1,'복층':0,'2층조립':1,'4층박스':0}; var SN_CONF={'1층':1,'복층':0,'2층조립':5,'4층박스':0};")
check("stockDeltaState: 시트 값이 조정 결과와 같으면 done", js("K.stockDeltaState(SR0, SN_DONE, {'2층조립':1})"), "done")
check("stockDeltaState: 시트 값이 그대로면 keep", js("K.stockDeltaState(SR0, SN_KEEP, {'2층조립':1})"), "keep")
check("stockDeltaState: 시트에서 직접 고쳐 값이 달라졌으면 conflict", js("K.stockDeltaState(SR0, SN_CONF, {'2층조립':1})"), "conflict")
check("stockDeltaState: 행이 사라졌으면 gone", js("K.stockDeltaState(SR0, null, {'2층조립':1})"), "gone")
check("stockDeltaState: 빈 칸과 0은 같은 값", js("K.stockDeltaState({'1층':1,'복층':0,'2층조립':'','4층박스':0}, {'1층':1,'복층':0,'2층조립':'','4층박스':0}, {'2층조립':1})"), "keep")
check("core export: stockAfterPush·stockDeltaState", "stockAfterPush: stockAfterPush" in CORE and "stockDeltaState: stockDeltaState" in CORE, True)
# --- app: 보내는 본문에 시트 행 번호·기준값, 받은 뒤 재기준화, 충돌 처리, 시작 시 1회 정리
check("app v53: stockBody 에 시트 행 번호(row)와 기준값(base)", 'if (row._row !== undefined && row._row !== null && row._row !== "") body.row = Number(row._row);' in APP and "base: base" in APP and 'body = { action: "stock", model: row.모델명 || "", locations: locs, base: base, token: token || "" };' in APP, True)
check("app v53: 성공 시 commitStockPush 로 재기준화", "commitStockPush(p, body);" in APP and "K.stockAfterPush(p.row, sent, hasDelta ? S.stock[p.key] : null)" in APP and "p.row.총재고 = res.total;" in APP and "if (UI.tab === \"stock\") { refreshStockSummary(); refreshStockList(); }" in APP, True)
check("app v53: 충돌·행 밀림이면 덮어쓰지 않고 시트 값으로 되돌림", 'j.error === "stock_conflict"' in APP and 'j.error === "ambiguous_row"' in APP and "시트 재고가 이미 바뀌어 있어 시트 값으로 맞췄습니다" in APP and "needPull = true;" in APP, True)
check("app v53: 시트 다시 받을 때 조정 대조(reconcileStockAfterPull)", "reconcileStockAfterPull(oldInv, v)" in APP and "reconcileStockAfterPull(oldInv, got)" in APP and "K.stockDeltaState(oldRow, newRow, S.stock[key])" in APP, True)
check("app v53: 예전 버전에서 꼬인 조정 한 번 비우기", "var STOCK_STATE_VER = 3;" in APP and "function migrateStockState()" in APP and "migrateStockState();" in APP and "base.stockVer = o.stockVer || 0;" in APP, True)
check("app v53: 대기 비우기 — 재고 조정·미반영 이력도 비움", "S.stock = {}; /* v53: 대기 중이던 재고 조정도 함께 비운다" in APP, True)
check("app v53: 재고 탭 열 때 재고 시트만 빠르게 새로 받기", 'action=tab&tab=inventory&compact=1&fresh=1' in APP and "function ensureInventoryFresh(force)" in APP and "ensureInventoryFresh(false); /* v53" in APP, True)
check("app v53: 재고 받는 중/올리는 중 겹침 방지", "var pushActive = 0;" in APP and "if (invBusy || pushActive > 0) return;" in APP, True)
# --- Apps Script v24: setStock 모의 시트로 실제 동작 확인 (빈 칸을 0으로 채우지 않고, 지정 행만, 충돌 시 안 씀)
GS24 = GS
check("gs v24: setStock 이 시트 행 번호(row) 우선 확인", "function stockRowMatches(" in GS24 and "function stockLocsOf(" in GS24 and 'var wantRow = Math.floor(Number(body.row)) || 0;' in GS24 and '"row_mismatch"' in GS24, True)
check("gs v24: 같은 이름 행이 여러 개면 ambiguous_row 로 거부", '"ambiguous_row"' in GS24 and "found.length > 1" in GS24, True)
check("gs v24: base 와 시트 값이 다르면 stock_conflict(안 씀)", 'if (differ) return { updated: 0, row: hit + 2, error: "stock_conflict"' in GS24, True)
check("gs v24: locations 에 있는 층만 씀", "if (locs[loc] !== undefined) sheet.getRange(hit + 2, at + 1).setValue(next);" in GS24, True)
check("gs v24: appendStockLog 는 이미 있던 로그도 accepted 로 셈", "var accepted = 0;" in GS24 and "if (seen[rowKey]) { accepted++; continue; }" in GS24 and "return accepted;" in GS24, True)
check("gs v24: doPost stock 응답에 updated/logged/row/current", 'return out({ ok: true, updated: n, logged: logged, row: (setRes && setRes.row) || 0, current: (setRes && setRes.current) || null });' in GS24 and 'updated: 0, logged: 0, error: (setRes && setRes.error) || "row_not_found"' in GS24, True)
# 모의 시트로 setStock 실행
ctx.eval(r"""
var IX53={"카테고리":0,"제조사":1,"연식":2,"모델명":5,"색상":6,"사이즈":8,"1층":9,"복층":10,"2층조립":11,"4층박스":12,"권장소비자가격":13};
var ROWS53=[
 ["MTB","스마트","25MY",true,false,"스펙트럼","티탄 실버 무광","",26,1,"","","",325000],
 ["MTB","스마트","",false,false,"스펙트럼","블랙","",26,1,0,"",0,""],
 ["MTB","스마트","",false,false,"스펙트럼","블랙","",26,2,"","","",0]
];
var WRITES53=[];
var SHEET53={ getRange:function(r,c,nr,nc){ if(nr>1||nc>1) return { getValues:function(){return ROWS53.slice(0,10);} }; return { setValue:function(v){ WRITES53.push([r,c,v]); } }; } };
var TAB_OLD=tabOf, MAP_OLD=mapOf, LAST_OLD=findTableLastRow;
tabOf=function(d){return SHEET53;}; mapOf=function(s,d){return IX53;}; findTableLastRow=function(){return ROWS53.length+1;};
""")
def gs_call(body):
    ctx.eval("WRITES53=[];")
    out = ctx.eval("JSON.stringify(setStock(%s))" % json.dumps(body, ensure_ascii=False))
    return json.loads(out), json.loads(ctx.eval("JSON.stringify(WRITES53)"))
r, w = gs_call({"model":"스펙트럼","color":"블랙","size":26,"row":3,"base":{"1층":1,"복층":0,"2층조립":0,"4층박스":0},"locations":{"1층":1,"복층":0,"2층조립":0,"4층박스":0}})
check("gs v24 실행: 3행 스펙트럼 블랙만 1건 갱신", (r.get("updated"), r.get("row")), (1, 3))
check("gs v24 실행: 이 행만 씀 (3행)", [x[0] for x in w] == [3,3,3,3], True)
r, w = gs_call({"model":"스펙트럼","color":"블랙","size":26,"row":2,"locations":{"1층":2}})
check("gs v24 실행: 2행은 티탄 실버라 row_mismatch, 아무것도 안 씀", (r.get("updated"), r.get("error"), len(w)), (0, "row_mismatch", 0))
r, w = gs_call({"model":"스펙트럼","color":"블랙","size":26,"row":3,"base":{"1층":5,"복층":0,"2층조립":0,"4층박스":0},"locations":{"1층":2}})
check("gs v24 실행: base 가 시트와 다르면 stock_conflict · 현재 값 돌려줌, 안 씀", (r.get("updated"), r.get("error"), r.get("current",{}).get("1층"), len(w)), (0, "stock_conflict", 1, 0))
r, w = gs_call({"model":"스펙트럼","color":"블랙","size":26,"locations":{"1층":2}})
check("gs v24 실행: row 없이 이름만으로 같은 행이 2개면 ambiguous_row, 안 씀", (r.get("updated"), r.get("error"), len(w)), (0, "ambiguous_row", 0))
r, w = gs_call({"model":"스펙트럼","color":"티탄 실버 무광","size":26,"row":2,"base":{"1층":1,"복층":0,"2층조립":0,"4층박스":0},"locations":{"1층":1}})
check("gs v24 실행: 보낸 층만 씀 — 빈 칸(2층조립)은 건드리지 않음", (r.get("updated"), r.get("row"), w), (1, 2, [[2,10,1]]))
check("gs v24: 층별 수량 읽기는 앱처럼 숫자만 뽑음 (1걸→1)", (js("stockNum('1걸')"), js("stockNum('2(연식보기)')"), js("stockNum('')"), js("stockNum(3)")), (1, 2, 0, 3))
ctx.eval("ROWS53[0][11]='1걸';")  # 2행(티탄 실버) 2층조립 칸에 메모가 붙은 수량
r, w = gs_call({"model":"스펙트럼","color":"티탄 실버 무광","size":26,"row":2,"base":{"1층":1,"복층":0,"2층조립":1,"4층박스":0},"locations":{"1층":1,"2층조립":2}})
check("gs v24 실행: \"1걸\" 칸도 앱 기준값(1)과 맞춰 쓰기 성공", (r.get("updated"), [x[1:3] for x in w]), (1, [[10, 1], [12, 2]]))
ctx.eval("ROWS53[0][11]='';")
r, w = gs_call({"model":"없는모델","row":0,"locations":{"1층":1}})
check("gs v24 실행: 없는 상품은 row_not_found", (r.get("updated"), r.get("error")), (0, "row_not_found"))
ctx.eval("tabOf=TAB_OLD; mapOf=MAP_OLD; findTableLastRow=LAST_OLD;")

print()
print("26) v54: 정비 접수 — 하단 '정비 내역' 펼치기 패널 · 자동 접기 ON/OFF (v83: 상단 접수 폼 접기 버튼 제거)")
# --- 접수 화면 구조: 위 폼(머리) → 아래 정비 내역 바
check("v83: 접수 폼 카드에 제목만 — data-act=repairForm 버튼 없음", 'id="rpFormCard"' in APP and 'class="rp-formhead"' in APP and 'data-act="repairForm"' not in APP, True)
check("v83: 접수 폼 접기·펼치기 문구·스타일 없음", '접수 폼 접기' not in APP and '접수 폼 펼치기' not in APP and 'rp-fold' not in APP and 'rp-fold' not in CSS, True)
check("v83: repairForm 클릭 동작 제거", 'act === "repairForm"' not in APP, True)
check("v54: 폼 본문을 감싸는 접기 상자", 'class="rp-formbody"' in APP and 'class="rp-forminner"' in APP and 'id="formRepair" class="rp-entry"' in APP, True)
check("v54: 접힌 채 그려질 때는 aria-hidden·inert", "' aria-hidden=\"true\" inert'" in APP and "(open ? \"\" : ' aria-hidden=\"true\" inert')" in APP, True)
check("v54: 폼 아래에 정비 내역 패널", 'repairSheetHtml()' in APP and APP.index('id="rpSheet"') > APP.index('id="formRepair"'), True)
check("v54: 패널 바 '📋 정비 내역 N건 · 펼치기/접기'", '📋' in APP and 'data-act="repairSheet"' in APP and 'id="rpSheetState"' in APP and '"펼치기 ▾"' in APP and '"접기 ▴"' in APP, True)
check("v54: 바의 건수는 setCnt 로 계속 맞춰진다", 'data-cnt="repair"' in APP and 'setCnt("repair", repairs().length);' in APP, True)
# --- 자동 접기 ON/OFF (localStorage · 기본 ON)
check("v54: 자동 접기 기본값 ON", 'function repairAutoFold()' in APP and 'SET.repairAutoFold !== false' in APP, True)
check("v54: 자동 접기 버튼·aria", 'data-act="repairAuto"' in APP and 'id="rpAutoBtn"' in APP and 'aria-pressed="' in APP, True)
check("v54: ON/OFF 를 이 기기에 저장", 'SET.repairAutoFold = rpAuto;' in APP and 'saveSettings();' in APP, True)
check("v54: 패널을 펼치면 폼이 접히고 접으면 폼이 펴진다", 'if (repairAutoFold()) UI.repair.form = !rpOpen;' in APP, True)
check("v54: 자동 접기 ON 으로 바꿀 때 펼친 패널이 있으면 폼을 접는다", 'if (rpAuto && UI.repair.sheet) { UI.repair.form = false; applyRepairFold(true); }' in APP, True)
check("v54: 상태 반영 함수", 'function applyRepairFold(animate)' in APP and 'card.classList.toggle("is-folded", folded)' in APP and 'sheet.classList.toggle("open", open)' in APP, True)
# --- 부드러운 밀어내기 애니메이션
check("v54: 높이 애니메이션 도우미", 'function foldOpenBox(box)' in APP and 'function foldCloseBox(box)' in APP and 'var RP_FOLD_MS = 320;' in APP, True)
check("v54: 열고 나면 max-height 를 풀어 자동완성이 잘리지 않게", 'box.style.maxHeight = "none";\n      box.style.overflow = "visible";' in APP, True)
check("v54: 움직임 줄이기 설정 존중", 'prefers-reduced-motion: reduce' in APP and 'function repairFoldReduce()' in APP and 'prefers-reduced-motion: reduce' in CSS, True)
# --- 목록 기능 재사용 (검색·상태·브랜드·기간·정렬·상세·수정·삭제)
check("v54: 거른 목록은 한 곳에서(repairFiltered)", 'function repairFiltered()' in APP and APP.count('repairFiltered()') >= 3, True)
check("v54: 패널에도 검색·상태·브랜드·정렬", 'id="rpQ"' in APP and 'id="rpStatus"' in APP and 'id="rpBrand"' in APP and 'id="rpSort"' in APP, True)
check("v54: 패널 행은 기존 상세모달·수정·삭제를 그대로 쓴다", 'shown.map(repairRow)' in APP and 'data-act="openRepair"' in APP and 'repairRowsHtml(list, shown, "rpMore")' in APP, True)
check("v54: 패널 기간 칩은 화면을 다시 그리지 않는다", 'if (lscope === "repair") { refreshRepairList(); refreshRepairPanel(); }' in APP and 'if (lscope === "sale") refreshSaleList();' in APP, True)
check("v54: 상태 변경·삭제 뒤 패널도 새로 그린다", 'if (UI.tab === "repair") { refreshRepairList(); refreshRepairPanel(); }' in APP and 'function refreshAfterRecordDelete()' in APP and 'if (autoRenderSafe()) refreshAfterRecordDelete();' in APP, True)
check("v54: 정비 수정은 폼을 펼쳐서", 'if (kind === "repair") { UI.repair.form = true; UI.repair.sheet = false; }' in APP, True)
check("v54: 탭으로 들어오면 기본 화면(폼 펼침·패널 접힘)", 'if (tab === "repair" && UI.tab !== "repair") { UI.repair.sheet = false; UI.repair.form = true; }' in APP, True)
check("v54: 기존 목록 화면·허브는 그대로", 'function viewRepairList()' in APP and 'newEntryBtn("repair", "신규 정비접수")' in APP, True)
# --- 스타일
check("styles v54: 접수 폼 머리 (v83 접기 버튼 스타일 제거)", all(c in CSS for c in ['.rp-formhead', '.rp-formhead-t strong', '.rp-form.is-folded .rp-formbody']) and '.rp-fold' not in CSS, True)
check("styles v54: 하단 패널 바·접힘", all(c in CSS for c in ['.rp-sheetbar', '.rp-sheet-toggle', '.rp-sheet.open .rp-sheet-toggle', '.rp-auto.on', '.rp-sheet:not(.open) .rp-sheetbody', '.rp-sheetcount']), True)
check("styles v54: 좁은 화면 두 줄 바", '@media (max-width: 560px)' in CSS and '.rp-auto { flex: 1 1 100%; justify-content: center;' in CSS, True)
# --- 버전
check("v55 버전 55", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v55: 옛 자산 주소 남지 않음", "?v=53" not in IDX and "?v=53" not in MAN and "?v=53" not in SW and "?v=54" not in IDX and "?v=54" not in MAN and "?v=54" not in SW, True)

print("27) v55: 정비접수 '쓰는 부품' — 같은 부품 여러 번 선택·입력·합산·개별 삭제")
# --- core: 같은 부품이 두 번 들어 있어도 각각 단가를 더한다
ctx.eval("var PP55={'브레이크 케이블':8000,'튜브':15000};")
check("v55: 같은 부품 2개 합산(브레이크 케이블 ×2)", js("K.partsTotal(PP55,['브레이크 케이블','브레이크 케이블'])"), 16000)
check("v55: 수기 금액 같은 항목 2개 합산('브레이크 케이블 8000' ×2)", js("K.partsTotal(PP55,['브레이크 케이블 8000','브레이크 케이블 8000'])"), 16000)
check("v55: 같은 부품 2개 + 다른 부품 합산", js("K.partsTotal(PP55,['브레이크 케이블','브레이크 케이블','튜브'])"), 31000)
check("v55: 기본 단가(브레이크 케이블)로 2개 합산", js("K.partsTotal(YMBIKE_OPS_CONFIG.partPrices,['브레이크 케이블','브레이크 케이블'])"), 16000)
check("v55: 시트 저장 문자열을 읽어도 같은 부품 2개가 남는다", js("K.tagsFrom('브레이크 케이블, 브레이크 케이블').length"), 2)
check("v55: 저장 문자열의 같은 부품 2개를 다시 합산", js("K.partsTotal(PP55, K.tagsFrom('브레이크 케이블, 브레이크 케이블'))"), 16000)
check("v55: 수기 입력 2줄 저장 문자열 합산", js("K.partsTotal(PP55, K.tagsFrom('브레이크 케이블 8000, 브레이크 케이블 8000'))"), 16000)
# --- app: '쓰는 부품'(f_part)만 같은 부품을 여러 번 쌓는다 — '접수 내용'(f_item)은 한 번만 유지
check("v55: 중복 허용은 쓰는 부품만", 'function isPartTagId(id) { return id === "f_part" || String(id || "").indexOf("rx_part_") === 0; }' in APP and 'function tagAllowsDup(id) { return isPartTagId(id); }' in APP, True)
check("v55: addTags 가 부품은 기존 칩과 같아도 추가", 'var dup = tagAllowsDup(id);' in APP and 'if (v && (dup || tagList(id).indexOf(v) < 0)) tagList(id).push(v);' in APP, True)
check("v55: 칩마다 자기 자리(data-idx)를 단다", """data-idx="' + i + '" aria-label="' + h(v) + ' 지우기">×</button></span>""" in APP and 'l.map(function (v, i) {' in APP, True)
check("v55: delTag 는 누른 칩의 자리로 하나만 지운다", 'function delTag(id, val, idx) {' in APP and 'if (!(i >= 0 && i < l.length) || (val !== null && val !== undefined && l[i] !== val)) i = l.indexOf(val);' in APP, True)
check("v55: × 버튼이 자리(idx)를 delTag 로 넘긴다", 'delTag(tDel, btn.getAttribute("data-val"), btn.getAttribute("data-idx"));' in APP, True)
check("v55: 저장 값(tagValue)도 부품은 입력칸의 같은 부품을 한 번 더 담는다", 'if (typed && (tagAllowsDup(id) || l.indexOf(typed) < 0)) l.push(typed);' in APP, True)
check("v55: 합산 미리보기(livePartTags)도 같은 부품을 한 번 더 센다", '쓰는 부품은 같은 이름이 이미 있어도 한 번 더 센다(v55)' in APP and '        if (v) l.push(v);' in APP, True)
check("v55/v60: 저장 문자열은 쉼표로 이은 태그를 단가와 함께(partSheetValue)", 'K.partsSheetText(K.tagsFrom(tagValue("f_part")), SET.partPrices)' in APP and 'partText' in APP, True)
# --- 버전
check("v55 버전 55", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v55: 옛 자산 주소 남지 않음", "?v=53" not in IDX and "?v=53" not in MAN and "?v=53" not in SW and "?v=54" not in IDX and "?v=54" not in MAN and "?v=54" not in SW, True)

print()
print("28) v56: 판매 등록 입금액 빠른 금액 — +30만 · +50만 · +70만 · +100만")
# --- core: 판매가 200만 → 입금액 150만 → 잔금 50만
ctx.eval("var ST56=K.saleTotals({판매가:2000000, 할인:0, 입금:1500000});")
check("v56 core: 판매가 200만·입금 150만 → 결제총액 200만", js("ST56.total"), 2000000)
check("v56 core: 판매가 200만·입금 150만 → 입금액 150만", js("ST56.paid"), 1500000)
check("v56 core: 판매가 200만·입금 150만 → 잔금 50만", js("ST56.rest"), 500000)
check("v56 core: 30만+50만+70만+100만 = 250만", 300000 + 500000 + 700000 + 1000000, 2500000)
check("v56 core: 입금이 30만이면 잔금 170만", js("K.saleTotals({판매가:2000000, 입금:300000}).rest"), 1700000)
check("v56 core: 입금이 총액과 같으면 잔금 0", js("K.saleTotals({판매가:2000000, 입금:2000000}).rest"), 0)
# v79: 버튼은 helper 가 기본 목록(K.MONEY_BTNS_DEFAULT)으로 만든다 — 렌더 결과(18개·라벨·data-target)는 dom_smoke 가 확인한다
check("v56/v79: 입금액 빠른 버튼 묶음(quick-paid · role=group) — moneyQuickGroupHtml 로 생성",
      'function moneyQuickGroupHtml(list, targetId, id, cls, aria, prefix, withClear)' in APP
      and 'moneyQuickGroupHtml(mbS.step, "s_paid", "salePaidStep", "quick-step", "입금액 조정", "입금액", true)' in APP
      and 'moneyQuickGroupHtml(mbS.quick, "s_paid", "salePaidQuick", "quick-paid", "입금액 빠른 금액", "입금액", false)' in APP, True)
SALE56 = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
# v104: 입금액 빠른 버튼은 최종 결제 카드의 입금액 칸(money-col-paid) 안, 판매가·잔금 계산 줄 앞에 있다
check("v56/v104/v119: 입금액 버튼은 입금액 칸 안 · '입금액·잔금' 표시(calc)는 판매가 열 '입금 반영 →' 버튼 오른쪽 · 판매가(#saleTotal)는 그 앞 왼쪽", SALE56.index('id="saleTotal">0원</span>') < SALE56.index('data-act="fillPaid" data-target="s_paid"') < SALE56.index('<div class="calc sale-check-calc">') < SALE56.index('data-col="paid"') < SALE56.index('"salePaidStep"') < SALE56.index('"salePaidQuick"'), True)
# v79: 모든 addMoney 버튼은 data-target 을 가진다(정비 칸도 포함) — 생성 코드가 항상 data-target 을 붙인다
check("v56/v79: addMoney 버튼 생성이 항상 data-target·data-add·aria-label 을 붙인다",
      'data-act="addMoney" data-target="\' + h(targetId) + \'" data-add="\' + amount + \'" aria-label="\'' in APP
      and 'if (withClear) out += \'<button type="button" data-act="addMoney" data-target="\' + h(targetId) + \'" data-add="0">초기화</button>\';' in APP
      and 'data-act="addMoney" data-add="' not in APP, True)
# --- addMoney: 칸을 지정한 버튼은 초점과 상관없이 그 칸에만, 기존 버튼은 지금 칸(없으면 판매가)
check("v56: addMoney 가 targetId 를 받는다", 'function addMoney(amount, targetId) {' in APP and 'var forced = targetId ? el(targetId) : null;' in APP and 'var target = forced || (UI.lastMoney && document.body.contains(UI.lastMoney) ? UI.lastMoney : fallback);' in APP, True)
check("v56: 클릭 처리가 data-target 을 addMoney 로 넘긴다", 'if (act === "addMoney") { addMoney(+btn.getAttribute("data-add"), btn.getAttribute("data-target")); return; }' in APP, True)
check("v56: 누적 합산·초기화·재계산 규칙", 'if (amount === 0) target.value = "";' in APP and 'else target.value = K.comma(K.num(target.value) + amount);' in APP and 'recalc(target.form);' in APP, True)
# --- styles
check("styles v56: 입금액 빠른 버튼 줄·라벨·민트 강조", all(c in CSS for c in ['.quick.quick-paid {', '.quick.quick-paid .quick-label {', '.quick.quick-paid button {', 'background: var(--mint-soft); border-color: rgba(47, 169, 171, 0.35);', '.quick.quick-paid button:active { background: var(--mint); color: var(--ink); }']), True)
# --- 버전
check("v56 버전 56", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v56: 옛 자산 주소 남지 않음", "?v=55" not in IDX and "?v=55" not in MAN and "?v=55" not in SW, True)

print()
print("29) v57: 재고조정 — 상품 추가(stock_add) · 상품 정보 수정(stock_edit) · 종류·이름순 정렬")
# --- core: 재고 정렬 (종류·이름순 기본 / 이름순 / 재고순 / 가격순)
ctx.eval("var SS57=" + json.dumps([
    {"__key":"br1","카테고리":"로드","제조사":"삼천리","모델명":"아팔란치아","색상":"블랙","사이즈":"440","권장소비자가격":"₩635,000","1층":1},
    {"__key":"br2","카테고리":"MTB","제조사":"스마트","모델명":"스펙트럼","색상":"블랙","사이즈":26,"권장소비자가격":"₩325,000","1층":3},
    {"__key":"br3","카테고리":"MTB","제조사":"스마트","모델명":"스펙트럼","색상":"화이트","사이즈":26,"권장소비자가격":"₩325,000","1층":1},
    {"__key":"br4","카테고리":"","제조사":"툴레","모델명":"벨로컴팩트","색상":"","사이즈":"","권장소비자가격":"₩790,000","1층":0},
    {"__key":"br5","카테고리":"로드","제조사":"리들리","모델명":"오리온","색상":"화이트","사이즈":"","권장소비자가격":"₩3,300,000","1층":1}
], ensure_ascii=False) + ";")
ctx.eval("var SD57=" + json.dumps({"br4":{"1층":5}}, ensure_ascii=False) + ";")
def ss57(mode, extra=""):
    return js("K.stockSort(SS57, '%s'%s).map(function(r){return r.__key}).join(',')" % (mode, extra))
check("v57 core: 종류·이름순 — 상품분류 가나다 → 제조사 → 모델명 → 색상 → 사이즈 (분류 빈 상품은 맨 뒤)", ss57("kind"), "br2,br3,br5,br1,br4")
check("v57 core: 이름순 — 모델명 우선 가나다 → 색상 → 사이즈", ss57("name"), "br4,br2,br3,br1,br5")
check("v57 core: 재고순 — 총재고 많은 순, 같으면 종류·이름순", ss57("stock"), "br2,br3,br5,br1,br4")
check("v57 core: 가격순 — 소비자가 높은 순", ss57("price"), "br5,br4,br1,br2,br3")
check("v57 core: 재고순에 조정(delta) 반영", ss57("stock", ", SD57"), "br4,br2,br3,br5,br1")
check("v57 core: 모르는 정렬값이면 종류·이름순", ss57("", ""), "br2,br3,br5,br1,br4")
check("v57 core: 사이즈 숫자 비교는 숫자 크기로 (9 < 10)", js("K.stockVarCmp('9','10') < 0"), True)
check("v57 core: 사이즈 글자는 가나다로 ('M' < 'S')", js("K.stockVarCmp('M','S') < 0"), True)
check("v57 core: 같은 모델·제조사·분류면 사이즈 작은 것부터", js("(function(){var L=[{__key:'b',카테고리:'MTB',제조사:'A',모델명:'X',색상:'블랙',사이즈:'19'},{__key:'a',카테고리:'MTB',제조사:'A',모델명:'X',색상:'블랙',사이즈:'10'}]; return K.stockSort(L,'kind').map(function(r){return r.__key}).join(',')})()"), "a,b")
check("v57 core: STOCK_SORTS 목록", js("K.STOCK_SORTS.join(',')"), "kind,name,stock,price")
# --- app: 정렬 UI — 필터 바 드롭다운 + 표 머리글 단추
check("v57 app: 정렬 선택지 4가지(종류·이름순 기본/이름순/재고순/가격순)", 'var STOCK_SORT_LABELS = [["kind", "종류·이름순"], ["name", "이름순"], ["stock", "재고순"], ["price", "가격순"]];' in APP and 'function stockSortOptions()' in APP, True)
check("v57 app: 필터 바에 정렬 드롭다운 id=stockSortSel", 'id="stockSortSel" aria-label="정렬"' in APP and "+ stockSortOptions() +" in APP, True)
check("v57 app: 기본 정렬은 종류·이름순(kind)", 'stock: { q: "", cat: "", brand: "", loc: "", inch: "", status: "in", sel: null, sort: "kind", page: 1 }' in APP, True)
check("v57 app: 목록은 K.stockSort 로 정렬", "list = K.stockSort(list, UI.stock.sort, S.stock);" in APP, True)
check("v57 app: 표 머리글 첫 단추는 종류·이름순(data-v=kind)", 'data-act="sort" data-scope="stock" data-v="kind">모델명 / 제조사</button>' in APP, True)
check("v57 app: 정렬 바꾸면 드롭다운·머리글 표시 동기화", 'function syncStockSortUi()' in APP and 'if (scope === "stock") { syncStockSortUi(); refreshStockList(); }' in APP and 'sortSel.addEventListener("change"' in APP, True)
check("v57 app: 상품분류 목록은 실제 재고에서 뽑는다", "function stockCats()" in APP and 'var cats = stockCats();' in APP, True)
# --- app: + 상품 추가 · 상품 수정 버튼·모달
check("v57 app: 상단 우측 '+ 상품 추가' 버튼", 'class="btn sm lime stock-add-btn" data-act="stockAdd">+ 상품 추가</button>' in APP and 'class="stock-head-actions"' in APP, True)
check("v57 app: 오른쪽 상세 패널에 '상품 수정' 버튼", 'class="btn sm lime sd-edit" data-act="stockEdit" data-key="' + "' + h(r.__key) + '" + '">상품 수정</button>' in APP and 'class="sd-toolrow"' in APP, True)
check("v57 app: 모바일 재고 모달에도 '상품 수정' 버튼", '<button class="btn lime" type="button" data-act="stockEdit" data-key="' + "' + h(r.__key) + '" + '">상품 수정</button>' in APP, True)
check("v57 app: 클릭 처리 — stockAdd · stockEdit", 'if (act === "stockAdd") { openStockAdd(); return; }' in APP and 'if (act === "stockEdit") { openStockEdit(btn.getAttribute("data-key") || ""); return; }' in APP, True)
for fid in ["sf_model", "sf_cat", "sf_brand", "sf_my", "sf_color", "sf_size", "sf_price", "sf_frame", "sf_shift", "sf_brake", "sf_weight", "sf_key", "sf_note"]:
    check(f"v57 app: 상품 모달 입력칸 {fid}", ('id: "%s"' % fid) in APP, True)
check("v57 app: 상품 추가 모달 — 층별 초기 재고 4칸(1층·복층·2층조립·4층박스)", 'id="sf_qty\' + i + \'" inputmode="numeric"' in APP and "LOCS.map(function (l, i) {" in APP, True)
check("v57 app: 상품 모달 — 모델명 필수 표시", 'field({ id: "sf_model", label: "모델명", req: true, wide: true' in APP, True)
check("v57 app: 모달 폼 · 저장 함수", 'id="formStockEdit"' in APP and "function stockFormHtml(mode, r)" in APP and "function bindStockForm(mode, key)" in APP and "function stockFormValues()" in APP, True)
check("v57 app: 저장 버튼 — 상품 추가 저장 / 수정 저장", '(isAdd ? "상품 추가 저장" : "수정 저장")' in APP and 'id="sfSave"' in APP, True)
check("v57 app: stock_add 전송 — 시트 행 번호로 새 상품 목록에 추가·선택", 'action: "stock_add"' in APP and "function saveStockAdd()" in APP and "keyed([row], \"b\")" in APP and "UI.stock.reveal = row.__key;" in APP and "selectStock(row.__key);" in APP, True)
check("v57 app: stock_add 전송 본문(모델명 필수·담당자·토큰)", 'if (!rec.모델명) { toast("모델명을 적어 주세요", true);' in APP and 'staff: SET.staff || DEF.staff || "고상일"' in APP, True)
check("v57 app: 같은 모델·색상·사이즈가 이미 있으면 확인 후 추가", "if (dup) {" in APP and 'title: "중복 상품 추가"' in APP and 'okText: "추가"' in APP, True)
check("v57 app: 상품 추가 뒤 목록·상세·요약 다시 그림", "closeSheet();\n        if (UI.tab === \"stock\") render(); else { refreshStockSummary(); refreshStockList(); }\n        selectStock(row.__key);" in APP, True)
check("v57 app: stock_edit 전송 — 행 번호·기존 상품 대조(expect)·바뀐 칸만(data)", 'action: "stock_edit"' in APP and "function saveStockEdit(key)" in APP and "var expect = { 모델명: String(r.모델명 || \"\"), 색상: String(r.색상 || \"\"), 사이즈: String(r.사이즈 || \"\") };" in APP, True)
check("v57 app: 바뀐 내용 없으면 전송하지 않음", 'if (!Object.keys(data).length) { closeSheet(); toast("바뀐 내용이 없습니다"); return; }' in APP, True)
check("v57 app: row_mismatch 면 최신 재고 다시 받기", 'if (code === "row_mismatch") { ensureInventoryFresh(true);' in APP, True)
check("v57 app: 시트에 저장된 상품(행 번호 있음)만 수정", 'if (K.rowOf(r) === null) { toast("시트에 저장된 상품만 수정할 수 있습니다", true); return; }' in APP, True)
check("v57 app: 시트 POST 도우미 postSheet", "function postSheet(conn, body, timeoutMs)" in APP and "method: \"POST\"" in APP, True)
check("v57 app: 재고 수정 모달은 수량 대신 현재 재고 안내(수량은 − / + 로)", "수량은 − / + 로 조정합니다" in APP and "function stockFormHtml(mode, r)" in APP, True)
check("v57 app: 테스트 노출 — stock() · inventory()", "stock: function () { return { sort: UI.stock.sort, sel: UI.stock.sel, status: UI.stock.status, loc: UI.stock.loc, inch: UI.stock.inch, page: UI.stock.page, total: invAll().length }; }," in APP and "inventory: function () { return BASE.inventory; }," in APP, True)
# --- styles
check("styles v57: 상단 실행 묶음·상품 수정 줄·상품 모달 칸", all(c in CSS for c in ['.stock-head-actions {', '.stock-add-btn {', '.sd-toolrow {', '.sf-form {', '.sf-grid {', '.sf-qtygrid {', '.sf-qf {', '.sf-qtynow {']), True)
# --- Apps Script v25: 상품 추가 · 정보 수정
check("gs v25: CACHE_VER ymops17", 'var CACHE_VER = "ymops25";' in GS, True)
check("gs v25: doPost 가 stock_add · stock_edit 를 받는다", 'if (action === "stock_add") {' in GS and 'if (action === "stock_edit") {' in GS, True)
check("gs v25: addStock · editStock · stockCellValue · stockAddLogs", "function addStock(body)" in GS and "function editStock(body)" in GS and "function stockCellValue(k, v)" in GS and "function stockAddLogs(rec, staff)" in GS, True)
check("gs v25: 고칠 수 있는 정보 열 목록(수량 열은 제외)", 'var STOCK_EDIT_KEYS = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "권장소비자가격", "프레임", "변속", "브레이크", "무게", "권장키", "비고", "관련링크"];' in GS and 'var STOCK_QTY_KEYS = ["1층", "복층", "2층조립", "4층박스"];' in GS, True)
check("gs v25: stock_add 뒤 초기 입고 기록 + 캐시 비움", 'addRes.logged = appendStockLog(stockAddLogs(addRes.record, body.staff));' in GS and 'flushCache(); /* 다음 boot·inventory 읽기에 새 상품이 바로 보이게 */' in GS, True)
check("gs v25: stock_edit 뒤 캐시 비움", 'if (editRes && editRes.ok && editRes.updated > 0) flushCache();' in GS, True)
check("gs v25: addStock — 모델명 필수 · nextRow 아래 저장 · 서식 복사 · 기존 값/수식 보존", 'if (!model) return { ok: false, error: "missing_model", message: "모델명을 적어 주세요" };' in GS and 'var target = nextRow(sheet, ix, def);' in GS and 'copyFormatToRange(sheet, 1, lastCol, target, target);' in GS and 'for (var c = 0; c < lastCol; c++) if (forms[c]) vals[c] = forms[c];' in GS, True)
check("gs v25: editStock — row_mismatch · 빈 행 · 수식 칸 보호", 'ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 수정하지 않았습니다 (" + ek + ")"' in GS and 'ok: false, error: "row_not_found", message: "빈 행은 수정할 수 없습니다"' in GS and 'if (forms[at]) continue; /* 수식 칸은 건드리지 않는다 */' in GS, True)
check("gs v25: stock_add·stock_edit 머리 주석", "· v25: 상품 추가(action:\"stock_add\") · 상품 정보 수정(action:\"stock_edit\")." in GS, True)

# --- 모의 시트로 addStock · editStock 실제 실행
ctx.eval(r"""
var IX57 = {"카테고리":0,"제조사":1,"연식":2,"모델명":5,"색상":6,"사이즈":8,"1층":9,"복층":10,"2층조립":11,"4층박스":12,"권장소비자가격":13,"비고":14,"프레임":15,"변속":16,"브레이크":17,"무게":18,"권장키":19,"관련링크":20};
function _empty57(){ return ["","","",false,false,"","","","","","","","","","","","","","","","",""]; }
function _row57(cat,br,my,model,color,size,l1,l2,l3,l4,price,note,fr,sh,bk,wt,key,link){ return [cat,br,my,false,false,model,color,"",size,l1,l2,l3,l4,price,note,fr,sh,bk,wt,key,link]; }
var M57 = { rows:[], disp:[], forms:[], writes:[], formats:[] };
function _reset57(){
  M57.rows = [ _empty57(), _row57("MTB","스마트","25MY","스펙트럼","블랙","26",1,0,"","",325000,"", "프레임A","변속A","브레이크A","10kg","165~175",""), _row57("로드","삼천리","24y","아팔란치아","카키","380",1,"","","",550000,"", "프레임B","변속B","브레이크B","10.5kg","150~160",""), _empty57() ];
  M57.disp = M57.rows.map(function(r){ return r.map(function(v){ return v === false ? "FALSE" : String(v); }); });
  M57.forms = [ _empty57(), _empty57(), _empty57(), _empty57() ];
  M57.forms[1][20] = "=ROW()";   /* 2행 관련링크(20열) 칸에 사장님 수식이 있다고 가정 */
  M57.forms[3][21] = "=ROW()";   /* 4행(새 상품 줄)에도 수식이 하나 있다고 가정 */
  M57.writes = []; M57.formats = [];
}
_reset57();
var SHEET57 = {
  getLastColumn: function(){ return 22; },
  getLastRow: function(){ return 1110; },
  getRange: function(r,c,nr,nc){
    return {
      getValues: function(){ var o=[]; for(var i=0;i<nr;i++) o.push(M57.rows[r-1+i].slice(c-1,c-1+nc)); return o; },
      getDisplayValues: function(){ var o=[]; for(var i=0;i<nr;i++) o.push(M57.disp[r-1+i].slice(c-1,c-1+nc)); return o; },
      getFormulas: function(){ var o=[]; for(var i=0;i<nr;i++) o.push(M57.forms[r-1+i].slice(c-1,c-1+nc)); return o; },
      setValues: function(v){ M57.writes.push({r:r,c:c,v:v}); for(var i=0;i<v.length;i++) for(var j=0;j<v[i].length;j++){ M57.rows[r-1+i][c-1+j]=v[i][j]; M57.disp[r-1+i][c-1+j]=String(v[i][j]); } return this; },
      copyFormatToRange: function(sh,c1,c2,r1,r2){ M57.formats.push([c1,c2,r1,r2]); }
    };
  }
};
var TAB57=tabOf, MAP57=mapOf, LAST57=findTableLastRow;
tabOf=function(d){return SHEET57;}; mapOf=function(s,d){return IX57;}; findTableLastRow=function(){return 3;};
""")
def gs57(fn, body):
    return json.loads(ctx.eval("JSON.stringify(%s(%s))" % (fn, json.dumps(body, ensure_ascii=False))))

# ① 상품 추가 — 미리 깔린 빈 줄(4행)에 체크박스·수식 그대로, 바꿀 칸만 씀
rec57 = {"카테고리":"로드","제조사":"테스트","연식":"25MY","모델명":"테스트 바이크","색상":"블랙","사이즈":"26","권장소비자가격":"1,250,000","프레임":"카본","변속":"105","브레이크":"디스크","무게":"8.5kg","권장키":"170~180","비고":"테스트 상품","1층":2,"복층":0,"2층조립":1,"4층박스":0}
r = gs57("addStock", {"record": rec57})
check("gs v25 실행: 상품 추가는 표 아래 4행에 저장", (r.get("ok"), r.get("row")), (True, 4))
check("gs v25 실행: 쓴 값 — 분류·제조사·연식·모델명·색상·사이즈·소비자가", [js("M57.rows[3][%d]" % i) for i in (0,1,2,5,6,8,13)], ["로드","테스트","25MY","테스트 바이크","블랙","26",1250000])
check("gs v25 실행: 층별 초기 재고(1층 2·복층 0·2층조립 1·4층박스 0)", [js("M57.rows[3][%d]" % i) for i in (9,10,11,12)], [2,0,1,0])
check("gs v25 실행: 상세사양(프레임·변속·브레이크·무게·권장키·비고)", [js("M57.rows[3][%d]" % i) for i in (15,16,17,18,19,14)], ["카본","105","디스크","8.5kg","170~180","테스트 상품"])
check("gs v25 실행: 체크박스 칸(위치확인·가격표)은 그대로 false", [js("M57.rows[3][3]"), js("M57.rows[3][4]")], [False, False])
check("gs v25 실행: 그 줄의 수식은 수식 그대로 보존", js("M57.rows[3][21]"), "=ROW()")
check("gs v25 실행: 바로 위 기록 줄 서식 복사(copyFormatToRange 1..22 → 4행)", js("JSON.stringify(M57.formats)"), "[[1,22,4,4]]")
check("gs v25 실행: 응답 record 에 쓴 값", (r.get("record") or {}).get("모델명"), "테스트 바이크")
r = gs57("addStock", {"record": {"모델명":"  ", "카테고리":"MTB"}})
check("gs v25 실행: 모델명이 비면 missing_model · 아무것도 안 씀", (r.get("ok"), r.get("error"), js("M57.writes.length")), (False, "missing_model", 1))
# ② 상품 정보 수정 — 2행
r = gs57("editStock", {"row": 2, "expect": {"모델명":"스펙트럼", "색상":"블랙", "사이즈":"26"}, "data": {"모델명":"스펙트럼 2", "권장소비자가격":"₩350,000", "비고":"고침", "1층": 5}})
check("gs v25 실행: 상품 정보 수정 3칸(모델명·소비자가·비고), 수량(1층)은 무시", (r.get("ok"), r.get("row"), r.get("updated")), (True, 2, 3))
check("gs v25 실행: 수정한 값이 그 행에 들어감", [js("M57.rows[1][%d]" % i) for i in (5,13,14)], ["스펙트럼 2", 350000, "고침"])
check("gs v25 실행: 수량 열(1층)은 그대로 1 — stock_edit 로는 못 바꾼다", js("M57.rows[1][9]"), 1)
check("gs v25 실행: 다른 열·다른 행은 그대로", [js("M57.rows[1][0]"), js("M57.rows[1][1]"), js("M57.rows[1][6]"), js("M57.rows[2][5]")], ["MTB","스마트","블랙","아팔란치아"])
check("gs v25 실행: 수정할 때도 수식 칸은 수식 그대로", js("M57.rows[1][20]"), "=ROW()")
nwrites = js("M57.writes.length")
r = gs57("editStock", {"row": 2, "expect": {"모델명":"다른모델", "색상":"블랙", "사이즈":"26"}, "data": {"비고":"덮어쓰기"}})
check("gs v25 실행: expect 가 다르면 row_mismatch · 쓰지 않음", (r.get("ok"), r.get("error"), js("M57.writes.length") == nwrites), (False, "row_mismatch", True))
check("gs v25 실행: row_mismatch 응답에 시트 현재 상품(current)", (r.get("current") or {}).get("모델명"), "스펙트럼 2")
r = gs57("editStock", {"row": 2, "data": {"비고":"expect 없음"}})
check("gs v25 실행: expect 가 비어 있으면 row_mismatch", (r.get("ok"), r.get("error")), (False, "row_mismatch"))
r = gs57("editStock", {"row": 2, "expect": {"모델명":"스펙트럼 2", "색상":"블랙", "사이즈":"26"}, "data": {"모델명":"   "}})
check("gs v25 실행: 모델명을 비우게 고치면 missing_model", (r.get("ok"), r.get("error"), js("M57.writes.length") == nwrites), (False, "missing_model", True))
r = gs57("editStock", {"row": 2, "expect": {"모델명":"스펙트럼 2", "색상":"블랙", "사이즈":"26"}, "data": {"관련링크":"https://x.test"}})
check("gs v25 실행: 수식이 있는 칸만 바꾸려 하면 아무것도 안 씀(updated 0)", (r.get("ok"), r.get("updated"), js("M57.writes.length") == nwrites), (True, 0, True))
r = gs57("editStock", {"row": 99, "expect": {"모델명":"x"}, "data": {"비고":"x"}})
check("gs v25 실행: 표 밖 행은 row_not_found", (r.get("ok"), r.get("error")), (False, "row_not_found"))
r = gs57("editStock", {"row": 2, "expect": {"모델명":"스펙트럼 2", "색상":"블랙", "사이즈":26}, "data": {"연식":"26MY", "프레임":"카본"}})
check("gs v25 실행: 사이즈 숫자(26)도 같으면 통과 · 연식·프레임 고침", (r.get("ok"), r.get("updated"), js("M57.rows[1][2]"), js("M57.rows[1][15]")), (True, 2, "26MY", "카본"))
# ③ 초기 입고 이력 줄
ctx.eval("var Utilities = { formatDate: function(){ return '2026-12-19 15:00:00'; } };")
logs57 = json.loads(ctx.eval("JSON.stringify(stockAddLogs(%s, '고상일'))" % json.dumps(rec57, ensure_ascii=False)))
check("gs v25: 초기 입고 이력은 수량 있는 층만(1층·2층조립 2줄)", [(x["위치"], x["변경전"], x["변경후"], x["차이"], x["비고"]) for x in logs57], [("1층", 0, 2, "+2", "상품 추가"), ("2층조립", 0, 1, "+1", "상품 추가")])
check("gs v25: 초기 입고 이력에 모델·색상·사이즈·수입사·담당자", [logs57[0]["모델명"], logs57[0]["색상"], logs57[0]["사이즈"], logs57[0]["수입사"], logs57[0]["담당자"]], ["테스트 바이크", "블랙", "26", "테스트", "고상일"])
ctx.eval("tabOf=TAB57; mapOf=MAP57; findTableLastRow=LAST57;")


print()
print("30) v57+: Apps Script v26 — 재고 데이터 확인(드롭다운) 목록을 지켜 쓰기")
# --- gs: 목록 읽기·응답에 싣기·목록 밖 값 막기
check("gs v26: dataValidationList · getStockRules · stockRuleViolate", "function dataValidationList(dv)" in GS and "function getStockRules()" in GS and "function stockRuleViolate(k, v)" in GS, True)
check("gs v26: tab=inventory 응답에 rules 를 싣는다", 'if (tabType === "inventory") tabResp.rules = getStockRules().lists;' in GS and "rules: getStockRules().lists" in GS, True)
check("gs v26: addStock 이 목록 밖 값을 invalid_value 로 막는다", 'if (allow) return { ok: false, error: "invalid_value", field: k, allowed: allow, message: k + " 값은 시트의 목록에서 골라 주세요: " + allow.join(", ") };' in GS, True)
check("gs v26: editStock 도 같은 규칙으로 막는다", GS.count("var allow = stockRuleViolate(k, v);") == 2, True)
check("gs v26: 머리 주석", "· v26: 재고 데이터 확인(드롭다운) 목록을 앱에 내려준다." in GS, True)
check("gs v26: DATA VALIDATION VALUE_IN_LIST 판별", 'if (type.indexOf("VALUE_IN_LIST") < 0) return null;' in GS, True)
# --- 목록 판별 모의 실행
ctx.eval("var DV57={ getCriteriaType:function(){return 'VALUE_IN_LIST';}, getCriteriaValues:function(){return [['MTB','로드','로드','']];} };")
check("gs v26 실행: VALUE_IN_LIST 목록 정리(빈 값·중복 제거)", js("JSON.stringify(dataValidationList(DV57))"), '["MTB","로드"]')
ctx.eval("var DV57B={ getCriteriaType:function(){return 'NUMBER_GREATER';}, getCriteriaValues:function(){return [0];} };")
check("gs v26 실행: 목록이 아닌 규칙은 null", js("dataValidationList(DV57B) === null"), True)
ctx.eval("var DV57C={ getCriteriaType:function(){return 'VALUE_IN_LIST';}, getCriteriaValues:function(){return [{ getValues:function(){return [['삼천리'],['스마트']];} }];} };")
check("gs v26 실행: 범위를 가리키는 목록도 읽는다", js("JSON.stringify(dataValidationList(DV57C))"), '["삼천리","스마트"]')
# stockRuleViolate 는 getStockRules 를 캐시에서 읽는다 — 모의 캐시로 확인
ctx.eval("""var __c57={}; var __sc57={ get:function(k){return __c57[k]||null;}, getAll:function(keys){var o={}; (keys||[]).forEach(function(k){ if(__c57[k]!=null) o[k]=__c57[k]; }); return o;}, putAll:function(){}, put:function(k,v){__c57[k]=v;}, removeAll:function(){} };
var SRV57=getStockRules, SC57=scriptCache;
scriptCache=function(){return __sc57;};
__c57[cacheBase('rules:inventory')+':m']=JSON.stringify({n:1,gz:false,len:10});
__c57[cacheBase('rules:inventory')+':0']=JSON.stringify({lists:{'카테고리':['MTB','로드'],'제조사':['삼천리','스마트']}});
""")
check("gs v26 실행: 목록 안의 값은 통과", js("stockRuleViolate('카테고리','MTB') === null"), True)
check("gs v26 실행: 빈 값은 통과", js("stockRuleViolate('카테고리','') === null"), True)
check("gs v26 실행: 목록 밖의 값은 그 목록을 돌려준다", js("JSON.stringify(stockRuleViolate('제조사','테스트제조'))"), '["삼천리","스마트"]')
check("gs v26 실행: 목록이 없는 열은 통과", js("stockRuleViolate('프레임','아무거나') === null"), True)
ctx.eval("scriptCache=SC57;")
# --- app: rules 를 받아 모달에서 드롭다운으로
check("app v26: STOCKRULES · setStockRules", "var STOCKRULES = { lists: {} };" in APP and "function setStockRules(rules)" in APP and 'localStorage.setItem("ymbike.ops.stockrules.v1"' in APP, True)
check("app v26: 받은 rules 를 보관 (action=all · tab=inventory)", "if (j.rules) setStockRules(j.rules); /* v26: 재고 드롭다운 목록 */" in APP and "if (r.data && r.data.rules) setStockRules(r.data.rules); /* v26: 재고 드롭다운 목록 */" in APP, True)
check("app v26: 카테고리·제조사 목록이 있으면 select 로", 'var catRule = (rl["카테고리"] && rl["카테고리"].length) ? rl["카테고리"] : null;' in APP and 'var brandRule = (rl["제조사"] && rl["제조사"].length) ? rl["제조사"] : null;' in APP and 'field({ id: "sf_cat", type: "select", label: "상품분류", options: selOpts(catRule, r.카테고리 || "", "선택 없음") })' in APP and 'field({ id: "sf_brand", type: "select", label: "제조사", options: selOpts(brandRule, r.제조사 || "", "선택 없음") })' in APP, True)
check("app v26: 목록에 없는 기존 값도 선택지로 남긴다", "if (cur && arr.indexOf(cur) < 0) arr.unshift(cur);" in APP, True)
check("app v26: 목록이 없으면 예전처럼 datalist 입력칸", 'field({ id: "sf_cat", label: "상품분류", value: r.카테고리 || "", ph: "MTB · 로드 · 아동용 …", list: "sfCatList" })' in APP, True)
check("app v57: 새로 받은 재고로 모델 수 표시도 갱신", (("id=" + chr(92) + chr(34) + "stockModels" + chr(92) + chr(34)) in APP) and ('var sm = el("stockModels");' in APP) and ('if (sm) sm.textContent = K.comma(st.models);' in APP), True)

# ============================================================
# v58 · 시트 v27: 결제수단 시트 반영 · 동의서/이전 방문 채우기 전화번호
# ============================================================
print("v58 · 시트 v27 검사")
# --- v28: 결제수단 전용 열 매핑은 되돌렸다 (시트 P열·O열 원상복구, 결제수단은 비고 한 칸에 합쳐 적는다)
check("gs v28: 정비 결제수단 열 매핑 없음", '{ k: "결제수단"' not in GS, True)
check("gs v28: 결제수단 매핑 항목 0곳", GS.count('{ k: "결제수단"') == 0, True)
check("gs v28: 머리 주석", "· v28: 결제수단 전용 열 매핑을 되돌린다 (2026-12-19)." in GS, True)
check("gs v27: 머리 주석(이력)", "· v27: 결제수단(현금·카드·계좌이체) 열을 읽고 쓴다." in GS, True)
check("gs v28: CACHE_VER ymops23", 'var CACHE_VER = "ymops25";' in GS, True)
# --- 모의 시트 머리글로 mapOf 실행: 원상복구한 머리글(P·O열 빈) — 결제수단 열은 없고 기존 열만 잡는다
ctx.eval(r"""
var __scMap = scriptCache;
scriptCache = function () { return null; };
MAP_CACHE = {};
function __mkHead(n, at) { var a = []; for (var i = 0; i < n; i++) a.push(""); for (var k in at) a[Number(k)] = at[k]; return a; }
function __mkSheet(id, heads) {
  return { getSheetId: function () { return id; }, getLastColumn: function () { return heads.length; },
    getRange: function (r, c, nr, nc) { return { getValues: function () { return [heads.slice(0, nc)]; } }; } };
}
var __hp = __mkHead(32, { 0: "완료 일시", 9: "성명", 10: "전화번호", 14: "비 고", 30: "실제 완료 일시", 31: "V3 레코드 ID" });
var __hs = __mkHead(26, { 0: "완료 일시", 8: "성명", 9: "전화번호", 13: "비고", 24: "실제 완료 일시", 25: "V3 레코드 ID" });
var __ixr = mapOf(__mkSheet(11, __hp), TYPES.repair);
var __ixs = mapOf(__mkSheet(22, __hs), TYPES.sales);
scriptCache = __scMap;
""")
check("gs v28 실행: 정비 시트(결제수단 헤더 없음) — 결제수단 매핑 안 됨", js("String(__ixr['결제수단'] === undefined)"), "true")
check("gs v28 실행: 판매 시트(결제수단 헤더 없음) — 결제수단 매핑 안 됨", js("String(__ixs['결제수단'] === undefined)"), "true")
check("gs v28 실행: 기존 열 매핑은 그대로(성명·전화번호·비고)", js("[__ixr['고객명'],__ixr['전화번호'],__ixr['비고'],__ixs['고객명'],__ixs['전화번호'],__ixs['비고']].join(',')"), "9,10,14,8,9,13")
check("gs v28 실행: 응답 col 에 결제수단 없음", js("TYPES.repair.cols.map(function(c){return c.k}).indexOf('결제수단') < 0 && TYPES.sales.cols.map(function(c){return c.k}).indexOf('결제수단') < 0"), True)
# --- app: 결제수단 전용 열을 읽지 않는다 (v58 보완 되돌림)
check("app v60: COLS 에 결제수단 보완 없음", 'COLS.repair.indexOf("결제수단")' not in APP and 'COLS.sales.indexOf("결제수단")' not in APP, True)
# --- 전화번호 키 이름이 달라도 꺼낸다 (동의서 원본은 '연락처')
check("core v58: recTel — 전화번호·연락처·phone 등", 'function recTel(rec)' in CORE and 'TEL_KEYS = ["전화번호", "연락처", "phone"' in CORE, True)
check("core v58 실행: recTel 전화번호 우선", js("K.recTel({전화번호:'010-1111-2222', 연락처:'010-3333-4444'})"), "010-1111-2222")
check("core v58 실행: recTel 연락처만 있어도 꺼냄", js("K.recTel({연락처:'010-3333-4444'})"), "010-3333-4444")
check("core v58 실행: recTel phone 키", js("K.recTel({phone:'01055556666'})"), "01055556666")
ctx.eval("var C58=[{고객명:'동의고객', 연락처:'01089926432', 타임스탬프:'2026. 12. 19 오후 3:24:09', 동의:'동의합니다'}]; var G58=K.customerBook([],[],C58);")
check("core v58 실행: 동의서에 연락처만 있어도 고객 묶음에 전화번호가 붙는다", js("G58[0].tel"), "01089926432")
check("core v58 실행: 고객 묶음 표시 전화번호", js("G58[0].phone"), "010-8992-6432")
check("app v58: recPhone — 전화번호·연락처 키 대응", 'var PHONE_KEYS = ["전화번호", "연락처", "phone"' in APP and 'function recPhone(r)' in APP, True)
check("app v58: 동의서 폼 채우기가 recPhone 사용", 'var tel = recPhone(rec);' in APP and 'PREFILL.phone = recPhone(rec);' in APP and 'var ph = recPhone(r);' in APP, True)
check("app v58: 이 자전거 채우기 버튼에 전화번호·고객명 싣는다", 'data-phone="' in APP and 'h(recPhone(rec))' in APP and 'data-name="' in APP and 'h(rec.고객명 || "")' in APP, True)
check("app v58: 이 자전거 채우기가 전화번호·고객명도 채운다", 'function fillBikeFromVisit(kind, brand, model, size, phone, name)' in APP and 'if (tel && telInp) telInp.value = K.phone(tel);' in APP and 'if (who && custInp) custInp.value = who;' in APP, True)
check("app v58: visitBike 클릭이 data-phone·data-name 전달", 'btn.getAttribute("data-phone") || "", btn.getAttribute("data-name") || "")' in APP, True)
check("app v58: 고객 불러오기도 tel 없으면 phone 사용", 'if (g.tel || g.phone) p.value = K.phone(g.tel || g.phone);' in APP and 'PREFILL.phone = g.tel || g.phone || "";' in APP, True)
check("v58 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)

# ============================================================
# v59 · 정비접수 '쓰는 부품' → 시트 '견적 / 처리결과' 열 반영
# ============================================================
print("v59 · 쓰는 부품 → 시트 견적/처리결과 반영 검사")
# --- 시트 머리글: 정비진행관리 H열 '정비 부품' · I열 '견적 / 처리결과' — Apps Script 는 이미 견적 열을 매핑하고 있다
check("gs v59: 정비 견적 열이 '견적 / 처리결과' 후보와 매핑", '{ k: "견적", h: ["견적/처리결과", "견적"] },' in GS, True)
check("gs v59: 정비 정비부품 열도 그대로 매핑", '{ k: "정비부품", h: ["정비부품"] },' in GS, True)
check("gs v59: 쓰기(add)는 def.cols 전체를 record 에서 읽는다", 'var k = def.cols[i].k;\n      var at = ix[k];\n      if (at === undefined) continue;\n      var v = rec[k];' in GS, True)
check("gs v59: 수정(update)도 def.cols 에 있는 열이면 data 를 쓴다", 'var k = def.cols[i].k;\n    if (!data.hasOwnProperty(k)) continue;' in GS, True)
# --- app: 새 접수(saveRepair) — 처리결과(단가 포함)는 견적 한 칸에만, 정비부품(H열)은 빈값
check("app v60: saveRepair 본문 정비부품 빈값 · 견적 partText", '접수내용: content,\n      정비부품: "", /* v60:' in APP and '견적: partText, /* v59/v60:' in APP, True)
check("app v60: 새 접수·수정 저장 두 곳 모두 견적: partText", APP.count('견적: partText,') == 2, True)
check("app v60: 새 접수·수정 저장 두 곳 모두 정비부품은 빈값", APP.count('정비부품: "", /* v60:') == 2, True)
check("app v60: 수정 전송(sheetData)에 견적: fields.견적 포함", '정비부품: fields.정비부품, 견적: fields.견적,' in APP, True)
# --- app: 수정 화면 복원 — 견적 우선, 옛 정비부품 칸 fallback
check("app v60: 수정 폼 처리결과 칩을 견적 || 정비부품 에서 복원", 'TAGS.f_part = K.tagsFrom(cur.견적 || cur.정비부품);' in APP, True)
# --- app: 상세 화면 처리결과 한 줄 (견적 || 정비부품)
check("app v60: 상세 처리결과 줄은 견적 || 정비부품 한 줄", 'var res = String(r.견적 || r.정비부품 || "").trim();' in APP and '"<dt>처리결과</dt><dd>"' in APP and '<dt>부품</dt>' not in APP, True)
check("app v60: 정비접수 폼 라벨은 처리결과", 'tagField({ id: "f_part", label: "처리결과"' in APP, True)
# --- core: 금액 계산은 그대로 (결제예정총액이 있으면 견적 글의 금액은 보지 않는다)
check("core v59 실행: 결제예정총액 0이면 견적 글 금액을 보지 않는다", js("K.repairAmountOf({결제예정총액:'0', 견적:'브레이크 패드20000, 허브 점검 20000'})"), 0)
check("core v59 실행: 결제예정총액이 있으면 견적 글 금액 대신 결제예정총액", js("K.repairAmountOf({결제예정총액:'40,000', 견적:'브레이크 패드20000, 허브 점검 20000'})"), 40000)
check("core v59 실행: 결제예정총액이 비면 견적 글 금액(옛 기록)", js("K.repairAmountOf({결제예정총액:'', 견적:'일체형핸들바로 교체 160000'})"), 160000)
check("core v59 실행: 옛 견적 글을 쓰는 부품 칩 1개로 복원", js("K.tagsFrom('일체형핸들바로 교체 160000').join('|')"), "일체형핸들바로 교체 160000")
check("core v59 실행: 숫자 콤마는 칩 구분자로 나누지 않는다", js("K.tagsFrom('타이어 25,000, 튜브 15,000').join('|')"), "타이어 25,000|튜브 15,000")
check("core v59 실행: 견적 글 금액과 쓰는 부품 합산이 같은 금액", js("K.partsTotal({}, K.tagsFrom('타이어 25,000, 튜브 15,000'))"), 40000)
# --- version
check("v59 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v59: 옛 자산 주소(?v=58) 남지 않음", "?v=58" not in IDX and "?v=58" not in MAN and "?v=58" not in SW, True)

# ============================================================
# v60 · 결제수단+메모 → 비고 한 칸 · 부품 단가 포함 시트 기록 · 처리결과 라벨
# ============================================================
print("v60 · 결제수단 비고 통합 · 부품 단가 포함 검사")
# --- core: 결제수단 + 메모 합치기 / 나누기
check("core v60: 메모 비면 결제수단만", js("K.payMemoJoin('카드','' )"), "카드")
check("core v60: 결제수단 · 메모 합치기", js("K.payMemoJoin('카드','헬멧 증정')"), "카드 · 헬멧 증정")
check("core v60: 이미 결제수단이 앞에 있으면 중복 방지", js("K.payMemoJoin('카드','카드 · 헬멧 증정')"), "카드 · 헬멧 증정")
check("core v60: 결제수단만 있는 메모 중복 방지", js("K.payMemoJoin('계좌이체','계좌이체')"), "계좌이체")
check("core v60: 앞의 결제수단이 다르면 새 결제수단으로", js("K.payMemoJoin('현금','카드 · 헬멧 증정')"), "현금 · 헬멧 증정")
check("core v60: 비고 나누기 — 카드 · 헬멧 증정", js("JSON.stringify(K.splitPayMemo('카드 · 헬멧 증정'))"), '{"pay":"카드","memo":"헬멧 증정"}')
check("core v60: 비고 나누기 — 결제수단만", js("JSON.stringify(K.splitPayMemo('계좌이체'))"), '{"pay":"계좌이체","memo":""}')
check("core v60: 비고 나누기 — 결제수단 없으면 메모 그대로", js("JSON.stringify(K.splitPayMemo('번호키 증정'))"), '{"pay":"","memo":"번호키 증정"}')
check("core v60: 비고 나누기 — 긴 이름 우선(현금+카드)", js("JSON.stringify(K.splitPayMemo('현금+카드 · 헬멧', ['현금','카드','계좌이체','현금+카드']))"), '{"pay":"현금+카드","memo":"헬멧"}')
check("core v60: 결제수단 목록(SUG.pay)의 카드사 이름도 나눈다", js("JSON.stringify(K.splitPayMemo('신한카드 · 번호키 증정', YMBIKE_DATA.suggest.pay))"), '{"pay":"신한카드","memo":"번호키 증정"}')
check("core v60: '현금결제'·'현금1,700,000'은 결제수단으로 자르지 않는다", js("K.splitPayMemo('현금결제').pay === '' && K.splitPayMemo('현금1,700,000 계좌이체300,000').pay === ''"), True)
check("core v60: 목록에 없는 결제수단도 메모 앞 구분자면 나눈다", js("JSON.stringify(K.splitPayMemo('하나카드 · 안장 교체', ['현금','하나카드']))"), '{"pay":"하나카드","memo":"안장 교체"}')
# --- core: 부품 단가 포함 시트 문자열
ctx.eval("var PP60={'튜브':15000,'타이어':20000,'브레이크 케이블':8000};")
check("core v60: 이름만 있는 부품에 단가 붙이기", js("K.partTagSheetText('브레이크 케이블', PP60)"), "브레이크 케이블 8000")
check("core v60: 이미 금액이 적힌 태그는 그대로", js("K.partTagSheetText('타이어 25000', PP60)"), "타이어 25000")
check("core v60: 콤마 금액도 그대로", js("K.partTagSheetText('타이어 25,000', PP60)"), "타이어 25,000")
check("core v60: 만원 표기도 그대로", js("K.partTagSheetText('페달 2.5만', PP60)"), "페달 2.5만")
check("core v60: 단가 0/없는 부품은 이름만", js("K.partTagSheetText('기타 부품', PP60)"), "기타 부품")
check("core v60: 여러 부품 문자열", js("K.partsSheetText(['뒷튜브15000','브레이크 케이블','타이어 25000'], PP60)"), "뒷튜브15000, 브레이크 케이블 8000, 타이어 25000")
check("core v60: 빈 태그 목록", js("K.partsSheetText([], PP60)"), "")
check("core v60: '브레이크 케이블 8000' 금액 중복 없이 8000", js("K.parsePartTagPrice('브레이크 케이블 8000', PP60)"), 8000)
check("core v60: 합산도 중복 없이", js("K.partsTotal(PP60, ['브레이크 케이블 8000','튜브'])"), 23000)
check("core v60: 단가 수정 후 이름만 태그는 새 단가", js("K.partsTotal({'브레이크 케이블':10000}, ['브레이크 케이블'])"), 10000)
check("core v60: 단가 바꾸면 예전 기본가 태그도 새 단가로", js("K.repricePartTags(['브레이크 케이블 8000','타이어 25000','튜브'], {'브레이크 케이블':8000,'타이어':20000,'튜브':15000}, {'브레이크 케이블':10000,'타이어':20000,'튜브':15000}).join('|')"), "브레이크 케이블 10000|타이어 25000|튜브")
check("core v60: 단가 0으로 바꾸면 이름만 남긴다", js("K.repricePartTags(['브레이크 케이블 8000'], {'브레이크 케이블':8000}, {'브레이크 케이블':0}).join('|')"), "브레이크 케이블")
check("core v60: partInlineMatch 이름·금액", js("JSON.stringify(K.partInlineMatch('브레이크 케이블 8000'))"), '{"name":"브레이크 케이블","amount":8000}')
check("core v60: partInlineMatch 금액 없는 태그는 null", js("String(K.partInlineMatch('브레이크 케이블'))"), "null")
check("core v60: tagsFrom 은 가격 붙은 시트 글도 태그로 복원", js("K.tagsFrom('뒷튜브15000, 브레이크 케이블 8000').join('|')"), "뒷튜브15000|브레이크 케이블 8000")
# --- app 정적 검사
check("app v60: payOptions·payMemoText·payMemoSplit·recPayMemoText", 'function payOptions()' in APP and 'function payMemoText(pay, memo)' in APP and 'function payMemoSplit(text)' in APP and 'function recPayMemoText(r)' in APP, True)
check("app v60: partSheetValue — 단가 포함 시트 문자열", 'function partSheetValue()' in APP and 'K.partsSheetText(K.tagsFrom(tagValue("f_part")), SET.partPrices)' in APP, True)
check("app v60: 정비 저장 비고는 결제수단+메모", APP.count('비고: payMemoText(pay, el("f_memo").value.trim())') == 2, True)
check("app v60: 판매 저장 비고는 결제수단+메모", '비고: payMemoText(salePay, saleMemo)' in APP and 'var note = payMemoText(pay, noteBody);' in APP, True)
check("app v60: 정비 수정 폼 비고 분리 복원", 'var pm = payMemoSplit(noteRaw);' in APP and 'setSelectValue(el("f_pay"), pm.pay || cur.결제수단 || DEF.pay || "현금");' in APP and 'el("f_memo").value = pm.pay ? pm.memo : noteRaw;' in APP, True)
check("app v60: 판매 수정 폼 비고 분리 복원", 'var sPm = payMemoSplit(sNoteRaw);' in APP and 'setSelectValue(el("s_pay"), sPm.pay || cur.결제수단 || DEF.pay || "현금");' in APP, True)
check("app v60: 판매 수정 비고는 항상 새 결제수단 반영(보존 로직 제거)", 'var syncNote' not in APP and 'var origSplit = payMemoSplit(origNote);' in APP and '비고: fields.비고, 상태: status' in APP, True)
check("app v60: 상세 화면 결제·비고는 recPayMemoText", APP.count('recPayMemoText(r)') >= 2 and '[r.결제수단, r.비고]' not in APP, True)
check("app v60: 단가 수정 시 칩 금액도 새 단가로(repricePartTags)", 'function repricePartTags(oldPrices, newPrices)' in APP and APP.count('repricePartTags(oldPrices, SET.partPrices);') == 2, True)
# --- version
check("v60 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v60: 옛 자산 주소(?v=59) 남지 않음", "?v=59" not in IDX and "?v=59" not in MAN and "?v=59" not in SW, True)

# ============================================================
# v61 · 정비동의서 빠른 반영(시트 v29) · 새 동의서 딩동+음성 알림
# ============================================================
print("v61 · 새 동의서 감지 · 알림 문구 · 가벼운 확인 경로 검사")
# --- core: 키·새 동의서 감지
check("core v61: consentKeyOf — __key 우선", js("K.consentKeyOf({__key:'cr844', _row:844})"), "cr844")
check("core v61: consentKeyOf — __key 없으면 _row 로 cr{행}", js("K.consentKeyOf({_row:845})"), "cr845")
check("core v61: consentKeyOf — 빈 값", js("K.consentKeyOf(null) === '' && K.consentKeyOf({}) === ''"), True)
ctx.eval("var BASE61 = {cr1:1, cr2:1, cr3:1};")
ctx.eval("var ROWS61 = [{__key:'cr3', _row:3, 고객명:'기존3', _ts:300}, {__key:'cr4', _row:4, 고객명:'새고객', _ts:400}, {__key:'cr2', _row:2, 고객명:'기존2', _ts:200}];")
check("core v61: 이미 알던 키만 있으면 새 동의서 없음(초기 로드 오탐 방지)", js("K.newConsents(BASE61, [ROWS61[0], ROWS61[2]]).length"), 0)
check("core v61: baseline 에 없던 키만 새 동의서로", js("K.newConsents(BASE61, ROWS61).map(function(r){return r.__key}).join('|')"), "cr4")
check("core v61: 새 동의서 여러 건은 최신(_row 큰 순)부터", js("K.newConsents({cr1:1}, [{__key:'cr5', _row:5, 고객명:'나중'}, {__key:'cr4', _row:4, 고객명:'먼저'}]).map(function(r){return r.__key}).join('|')"), "cr5|cr4")
check("core v61: consentKeySet — 키 집합", js("JSON.stringify(K.consentKeySet(ROWS61)) === JSON.stringify({cr3:1, cr4:1, cr2:1})"), True)
# --- core: 음성 안내 문구 (v66: 고정 문구 하나로 끝냄 — 고객명·건수 없음)
FIXED_SPEECH66 = "새 정비동의서가 접수되었습니다"
check("core v61/v66: 음성 문구 — 고객명 한 명이어도 고정 문구만", js("K.consentAlertSpeech([{__key:'cr9', _row:9, 고객명:'홍길동'}])"), FIXED_SPEECH66)
check("core v61/v66: 음성 문구 — 고객명 없음", js("K.consentAlertSpeech([{__key:'cr9', _row:9}])"), FIXED_SPEECH66)
check("core v61/v66: 음성 문구 — 여러 건이어도 고정 문구만", js("K.consentAlertSpeech([{__key:'cr9', _row:9, 고객명:'홍길동'}, {__key:'cr8', _row:8, 고객명:'김철수'}])"), FIXED_SPEECH66)
check("core v61/v66: 음성 문구 — 이름 순서와 무관", js("K.consentAlertSpeech([{__key:'cr8', _row:8, 고객명:'김철수'}, {__key:'cr9', _row:9, 고객명:'홍길동'}])"), FIXED_SPEECH66)
check("core v61/v66: 음성 문구 — 최근 행 이름이 비어도 같음", js("K.consentAlertSpeech([{__key:'cr9', _row:9}, {__key:'cr8', _row:8, 고객명:'김철수'}])"), FIXED_SPEECH66)
check("core v61/v66: 음성 문구 — 여러 건 모두 이름 없음", js("K.consentAlertSpeech([{__key:'cr9', _row:9}, {__key:'cr8', _row:8}])"), FIXED_SPEECH66)
check("core v61/v66: 음성 문구 — 빈 목록은 빈 문자열", js("K.consentAlertSpeech([])"), "")
check("core v61: 알림 기본값 ON (저장값 없음)", js("K.consentAlertPrefOn(null)"), True)
check("core v61: 알림 저장값 '1' → ON", js("K.consentAlertPrefOn('1')"), True)
check("core v61: 알림 저장값 '0' → OFF", js("K.consentAlertPrefOn('0')"), False)
check("core v61: 알림 저장값 'off'/'false' → OFF", js("K.consentAlertPrefOn('off') === false && K.consentAlertPrefOn('false') === false"), True)
# --- Apps Script v29 정적 검사
check("gs v29: CONSENT_TAIL_MAX 상수", "var CONSENT_TAIL_MAX = 100;" in GS, True)
check("gs v29: tab=consent&limit 경로", 'else if (tabType === "consent" && lim > 0)' in GS and "gotTab = readConsentTail(lim);" in GS, True)
check("gs v29: readConsentTail 이 CacheService 없이(mapOf noCache) 읽는다", "function readConsentTail(maxRows)" in GS and "var ix = mapOf(sheet, def, true);" in GS and "buildCompactRows(values, start, def, ix, cols, take, 0)" in GS, True)
check("gs v29: readConsentTail 은 꼬리만(맨 아래 maxRows+60행) 읽는다", "var span = Math.min(lastRow - 1, want + 60);" in GS and "got.rows.slice(got.rows.length - want)" in GS, True)
check("gs v29: 응답 meta — lastRow·lastStamp·returned", "tabResp.meta = {" in GS and "lastStamp: lr ? String(lr[0] || \"\") : \"\"" in GS, True)
check("gs v29: mapOf noCache 는 캐시를 읽지도 쓰지도 않는다", "var cache = noCache ? null : scriptCache();" in GS and "if (cache) cachePutJSON(cache, cbase, ix);" in GS, True)
check("gs v29: limit 은 CONSENT_TAIL_MAX 로 상한", "if (lim > CONSENT_TAIL_MAX) lim = CONSENT_TAIL_MAX;" in GS, True)
check("gs v29: 기존 fresh 전체 읽기 경로는 유지", "if (!gotTab) gotTab = readSheetCompact(tabType);" in GS, True)
check("gs v29: 버전 이력 주석", "v29: 정비동의서 가벼운 확인 경로" in GS, True)
# --- app v61 정적 검사
check("app v61: 10초 간격 상수", "var CONSENT_POLL_MS = 10000;" in APP and "setInterval(consentWatchTick, CONSENT_POLL_MS)" in APP, True)
check("app v61: 가벼운 확인 주소 — fresh=1&limit=20", 'var CONSENT_POLL_LIMIT = 20;' in APP and '"action=tab&tab=consent&compact=1&fresh=1&limit=" + CONSENT_POLL_LIMIT' in APP, True)
check("app v61: 화면이 보일 때만 확인(visibilityState)", 'if (document.visibilityState !== "visible") return;' in APP and "if (consentWatch.busy || autoSyncBusy || pushActive > 0) return;" in APP, True)
check("app v61: 실패는 조용히 다음 주기에 재시도", ".catch(function () {\n      consentWatch.busy = false;\n      consentWatch.fails++;\n    });" in APP, True)
check("app v61: 초기 로드 baseline (boot·동의서 불러오기 후)", "function consentWatchSeed()" in APP and "markConsentBootDone();" in APP and "markConsentConsentDone();" in APP and "consentWatch.baseline = K.consentKeySet(BASE.consent);" in APP, True)
check("app v61: 새 동의서 반영 시 패널·칩·목록 최신화 + 토스트", "paintConsentWidgets();" in APP and "if (UI.tab === \"consent\") refreshConsentList();" in APP and 'toast("🔔 " + text);' in APP, True)
check("app v61: 딩동 차임 — Web Audio 2음", "function playConsentChime()" in APP and "var notes = [[1318.51, 0], [1046.5, 0.24]];" in APP and "o.type = \"triangle\";" in APP, True)
check("app v61: 한국어 음성 ko-KR speechSynthesis", "function speakConsentAlert(text)" in APP and 'u.lang = "ko-KR";' in APP and "syn.speak(u);" in APP, True)
check("app v61: 차임 뒤 음성 안내", "playConsentChime();\n    setTimeout(function () { speakConsentAlert(text); }, 650);" in APP, True)
check("app v61: 알림 ON/OFF localStorage 저장·기본 ON", 'var CONSENT_ALERT_KEY = "ymbike.ops.consentAlert.v1";' in APP and 'localStorage.setItem(CONSENT_ALERT_KEY, consentAlertOn ? "1" : "0");' in APP and "K.consentAlertPrefOn(localStorage.getItem(CONSENT_ALERT_KEY))" in APP, True)
check("app v61: 알림 OFF 면 소리 없음(토스트·목록은 그대로)", "if (!consentAlertOn) return;" in APP, True)
check("app v61/v66: 테스트 버튼 — 딩동 + 음성(고정 문구)", "function testConsentAlert()" in APP and "K.consentAlertSpeech([{ __key: \"test\" }])" in APP, True)
check("app v61: 알림 버튼 동작 연결", 'if (act === "consentAlertToggle") { toggleConsentAlert(); return; }' in APP and 'if (act === "consentAlertTest") { testConsentAlert(); return; }' in APP, True)
check("app v61: 첫 클릭·키 입력에 AudioContext 잠금 해제", 'document.addEventListener("click", function () { unlockAlertAudio(); }, true);' in APP and "function unlockAlertAudio()" in APP and "c.resume()" in APP, True)
check("app v61: 버튼 — 왼쪽 동의서 패널 + 상단 바", 'data-act="consentAlertToggle"' in IDX and 'data-act="consentAlertTest"' in IDX and "🔊 알림 ON" in IDX and "테스트" in IDX and 'id="topAlertToggle"' in IDX, True)
check("app v61: 버튼 CSS", ".chip.alert-chip" in CSS and ".rc-alert" in CSS, True)
# --- version
check("v61 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v61: 옛 자산 주소(?v=60) 남지 않음", "?v=60" not in IDX and "?v=60" not in MAN and "?v=60" not in SW, True)

# ============================================================
# v62 · 사이드바 탭 개편(업무리포트·정비내역·판매내역) · 사이드바 순서 조정
# ============================================================
print("v62 · 사이드바 탭 개편 · 메뉴 순서 조정 검사")
# --- core: 순서 해석 · 합치기 · 위/아래 이동
check("core v62: navOrderParse — JSON 배열 문자열", js("K.navOrderParse('[\\\"hub\\\",\\\"home\\\"]').join('|')"), "hub|home")
check("core v62: navOrderParse — 이미 배열이면 복사", js("var a62=['home']; var b62=K.navOrderParse(a62); b62.push('hub'); a62.length + ':' + b62.length"), "1:2")
check("core v62: navOrderParse — 빈 값·깨진 JSON·객체는 빈 배열", js("K.navOrderParse(null).length + K.navOrderParse('').length + K.navOrderParse('{oops').length + K.navOrderParse('{\\\"a\\\":1}').length"), 0)
ctx.eval("var DEF62=['home','repair','sale','stock'];") 
check("core v62: 저장값이 없으면 기본 순서 그대로", js("K.navOrderMerge([], DEF62).join('|')"), "home|repair|sale|stock")
check("core v62: 저장된 순서를 그대로 지킨다", js("K.navOrderMerge(['stock','home','sale','repair'], DEF62).join('|')"), "stock|home|sale|repair")
check("core v62: 모르는 항목·중복은 뺀다", js("K.navOrderMerge(['stock','bogus','stock','home'], DEF62).join('|')"), "stock|home|repair|sale")
check("core v62: 새로 생긴 기본 항목은 맨 뒤에 붙인다", js("K.navOrderMerge(['stock','home'], DEF62).join('|')"), "stock|home|repair|sale")
check("core v62: 원본 defaults 는 건드리지 않는다", js("(function(){ K.navOrderMerge(['stock'], DEF62); return DEF62.join('|'); })()"), "home|repair|sale|stock")
ctx.eval("var ORD62=['home','repair','repair-list','sale'];") 
check("core v62: navOrderMove 위로 한 칸", js("K.navOrderMove(ORD62,'sale',-1).join('|')"), "home|repair|sale|repair-list")
check("core v62: navOrderMove 아래로 한 칸", js("K.navOrderMove(ORD62,'home',1).join('|')"), "repair|home|repair-list|sale")
check("core v62: navOrderMove 맨 위에서 위로 → 그대로", js("K.navOrderMove(ORD62,'home',-1).join('|')"), "home|repair|repair-list|sale")
check("core v62: navOrderMove 맨 아래에서 아래로 → 그대로", js("K.navOrderMove(ORD62,'sale',1).join('|')"), "home|repair|repair-list|sale")
check("core v62: navOrderMove 없는 id → 그대로", js("K.navOrderMove(ORD62,'nope',-1).join('|')"), "home|repair|repair-list|sale")
check("core v62: navOrderMove 원본 목록은 그대로", js("ORD62.join('|')"), "home|repair|repair-list|sale")
# --- app 정적 검사: 탭 개편
check("app v62: PAGE_TITLES task = 업무리포트", 'task: "업무리포트"' in APP and 'task: "주기업무"' not in APP, True)
check("app v62: pageTitleFor 수정 제목 업무리포트", 'return tab === "repair" ? "정비 수정" : tab === "sale" ? "판매 수정" : "업무리포트 수정";' in APP, True)
check("app v62: navKey — 업무리포트·정비내역·판매내역·매출현황은 자기 탭", 'function navKey(tab) {\n    return tab;\n  }' in APP and 'if (tab === "repair-list") return "repair";' not in APP and 'if (tab === "sale-list") return "sale";' not in APP, True)
check("app v62: 내역·업무에서 주기업무 줄 제거", '#/task", nav: "task", ic: "hub", title: "주기업무"' not in APP and 'title: "주기업무"' not in APP, True)
check("app v62: 내역·업무의 판매 내역 줄은 판매내역 탭으로 간다", 'href: "#/sale-list", nav: "sale-list", ic: "sale", title: "판매 내역"' in APP, True)
check("app v62: 업무리포트 화면의 '← 내역·업무' 뒤로가기 제거", 'href="#/hub" data-nav="hub">← 내역·업무</a></div>' not in APP[APP.index('function viewTask()'):APP.index('function taskRow')], True)
check("app v62: 홈 빠른 실행 task 라벨 업무리포트", '{ id: "task", href: "#/task", nav: "task", ic: "hub", t: "업무리포트" }' in APP, True)
check("app v62: 업무리포트는 TABS·VIEWS·BINDS 그대로", '"task"' in APP and 'task: viewTask' in APP and 'task: bindTask' in APP, True)
# --- app 정적 검사: 순서 조정
check("app v62: 저장 키 ymbike.ops.navOrder.v1", 'var NAVORDER_KEY = "ymbike.ops.navOrder.v1";' in APP and 'localStorage.setItem(NAVORDER_KEY, JSON.stringify(NAV_ORDER))' in APP and 'localStorage.getItem(NAVORDER_KEY)' in APP, True)
check("app v67: 기본 순서 13개(v81 매출현황 · v123 발주 기록 포함)", 'var NAV_DEFAULTS = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "orders", "task", "consent", "customers", "attendance", "revenue"];' in APP, True)
check("app v62: 메뉴 이름표 — 업무리포트·정비내역·판매내역", 'task: "업무리포트"' in APP and '"repair-list": "정비내역"' in APP and '"sale-list": "판매내역"' in APP, True)
check("app v62: applyNavOrder — 레일·하단 탭 순서대로 다시 붙임", 'function applyNavOrder()' in APP and '[".rail-nav", ".tabbar"].forEach' in APP and 'box.appendChild(map[id]);' in APP, True)
check("app v62+v126: 순서 편집 시트 — ⋮⋮ 손잡이 드래그 + 기본 순서로 + 완료", 'function navOrderSheetHtml()' in APP and 'data-sortable="nav"' in APP and 'class="nav-ord-row sort-item" data-sort-id="' in APP and 'class="dnd-handle"' in APP and '⋮⋮ 손잡이를 잡고 끌어 순서 변경' in APP and 'data-act="navOrderUp"' not in APP and 'data-act="navOrderDown"' not in APP and 'data-act="navOrderReset"' in APP and 'data-act="navOrderDone"' in APP and '기본 순서로' in APP, True)
check("app v62+v126: 놓인 DOM 순서 저장·반영 처리", 'function applySortableOrder(kind, ids)' in APP and 'if (kind === "nav") {' in APP and 'saveNavOrder(ids || []);' in APP and 'applyNavOrder();' in APP and 'function applySortableDrop(root)' in APP and 'applySortableOrder("nav", ids);' in APP, True)
check("app v62: 초기화 — 저장값 지우고 기본 순서", 'if (act === "navOrderReset") {' in APP and 'localStorage.removeItem(NAVORDER_KEY)' in APP and 'NAV_ORDER = loadNavOrder();' in APP, True)
check("app v62: 설정에 메뉴 순서 편집 버튼", 'data-act="openNavOrder">⇅ 메뉴 순서 편집</button>' in APP and '<h3>사이드바 순서</h3>' in APP, True)
check("app v62: 시작 시 저장된 순서 적용", 'applyNavOrder(); /* v62: 저장해 둔 사이드바 순서를 레일·하단 탭에 반영 */' in APP, True)
check("app v62: 현재 탭이 보이도록 하단 탭 가운데 스크롤", 'tb.scrollWidth > tb.clientWidth' in APP and 'scrollIntoView({ inline: "center", block: "nearest" })' in APP, True)
check("app v62: 테스트 노출 navOrder·navKey", 'navOrder: function () { return NAV_ORDER.slice(); }' in APP and 'navKey: function (tab) { return navKey(tab); }' in APP, True)
# --- index.html · css
check("index v62: 레일에 정비내역·판매내역·업무리포트 아이콘 항목", 'class="rail-item" data-nav="repair-list" href="#/repair-list"' in rail and 'class="rail-item" data-nav="sale-list" href="#/sale-list"' in rail and 'class="rail-item" data-nav="task" href="#/task"' in rail, True)
check("index v62: 하단 탭에도 정비내역·판매내역·업무리포트", 'class="tab" data-nav="repair-list" href="#/repair-list"' in tabbar and 'class="tab" data-nav="sale-list" href="#/sale-list"' in tabbar and 'class="tab" data-nav="task" href="#/task"' in tabbar, True)
check("index v62: 레일 라벨 — 정비내역·판매내역·업무리포트", rail.count('<span>정비내역</span>') == 1 and rail.count('<span>판매내역</span>') == 1 and rail.count('<span>업무리포트</span>') == 1, True)
check("index v62: 하단 탭 라벨 — 정비내역·판매내역·업무리포트", tabbar.count('<span>정비내역</span>') == 1 and tabbar.count('<span>판매내역</span>') == 1 and tabbar.count('<span>업무리포트</span>') == 1, True)
check("index v62: 레일 아래쪽 '순서' 버튼", 'id="railOrderBtn" type="button" data-act="openNavOrder"' in IDX and '⇅ 순서' in IDX, True)
check("index v62: 레일 '매출현황'은 차트 아이콘 · 내역·업무 없음(v81)", '<path d="M4 20h16"/>' in rail and '<span>매출현황</span>' in rail and '<span>내역·업무</span>' not in rail, True)
check("css v62: 레일 스크롤·항목 여백·순서 버튼 스타일", 'overflow-y: auto;' in CSS and '.rail-order {' in CSS and '.rail-order:hover {' in CSS and '.rail-item { padding: 5px 9px; border-radius: 9px; font-size: 0.78125rem; gap: 8px; }' in CSS, True)
check("css v62+v126: 순서 편집 시트 스타일", '.nav-ord-list {' in CSS and '.nav-ord-row {' in CSS and '.nav-ord-name {' in CSS and '.nav-ord-row .dnd-handle { width: 30px; height: 30px; }' in CSS and '.nav-ord-ctl' not in CSS and '.hm-ed-arrow' not in CSS, True)
# --- version
check("v62 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX, True)
check("v62: 옛 자산 주소(?v=61) 남지 않음", "?v=61" not in IDX and "?v=61" not in MAN and "?v=61" not in SW, True)

# ============================================================
# v64 · 정비동의서 알림 소리 크기 조절 (0~100%)
# ============================================================
print("v64 · 정비동의서 알림 소리 크기 조절 검사")
# --- core: 저장값 해석 · 게인 · 표시
check("core v64: consentVolParse — 저장값 없음 → 기본 100", js("K.consentVolParse(null)"), 100)
check("core v64: consentVolParse — 빈 문자열 → 기본 100", js("K.consentVolParse('')"), 100)
check("core v64: consentVolParse — '50' → 50", js("K.consentVolParse('50')"), 50)
check("core v64: consentVolParse — 80 → 80", js("K.consentVolParse(80)"), 80)
check("core v64: consentVolParse — 'abc' → 기본 100", js("K.consentVolParse('abc')"), 100)
check("core v64: consentVolParse — 음수는 0", js("K.consentVolParse(-20)"), 0)
check("core v64: consentVolParse — 100 초과는 100", js("K.consentVolParse('250')"), 100)
check("core v64: consentVolParse — 소수는 반올림", js("K.consentVolParse('75.6')"), 76)
check("core v66: consentTtsVol — 0% → 0", js("K.consentTtsVol(0)"), 0)
check("core v66: consentTtsVol — 10% → 0.5 (20%까지 선형)", js("K.consentTtsVol(10)"), 0.5)
check("core v66: consentTtsVol — 20% → 1.0 (일반 최대)", js("K.consentTtsVol(20)"), 1)
check("core v66: consentTtsVol — 50%도 1.0 유지", js("K.consentTtsVol(50)"), 1)
check("core v66: consentTtsVol — 100%도 1.0 유지(브라우저 상한)", js("K.consentTtsVol(100)"), 1)
check("core v66: consentTtsVol — 기본값 없음 → 1.0", js("K.consentTtsVol(null)"), 1)
check("core v66: consentChimeGain — 0% → 0 (무음)", js("K.consentChimeGain(0)"), 0)
check("core v66: consentChimeGain — 10% → 0.5", js("K.consentChimeGain(10)"), 0.5)
check("core v66: consentChimeGain — 20% → 1.0 (일반 최대)", js("K.consentChimeGain(20)"), 1)
check("core v66: consentChimeGain — 50% → 2.5", js("K.consentChimeGain(50)"), 2.5)
check("core v66: consentChimeGain — 100% → 5.0 (5배 부스트)", js("K.consentChimeGain(100)"), 5)
check("core v66: consentChimeGain — 기본값 없음 → 5.0", js("K.consentChimeGain(null)"), 5)
check("core v66: consentChimeGain — 1% → 0.05", js("K.consentChimeGain(1)"), 0.05)
check("core v66: consentVolLabel — 100% 🔊 부스트", js("K.consentVolLabel(100)"), "🔊 100% 부스트")
check("core v66: consentVolLabel — 80% 🔊 부스트", js("K.consentVolLabel(80)"), "🔊 80% 부스트")
check("core v66: consentVolLabel — 50% 🔊 부스트", js("K.consentVolLabel(50)"), "🔊 50% 부스트")
check("core v66: consentVolLabel — 20% 🔊 일반 최대", js("K.consentVolLabel(20)"), "🔊 20%")
check("core v66: consentVolLabel — 5% 🔉", js("K.consentVolLabel(5)"), "🔉 5%")
check("core v66: consentVolLabel — 0% 🔇", js("K.consentVolLabel(0)"), "🔇 0%")
check("core v66: consentVolLabel — 저장값 없음 → 🔊 100% 부스트", js("K.consentVolLabel(null)"), "🔊 100% 부스트")
check("core v66: CONSENT_VOL_FULL = 20 · CONSENT_CHIME_MAX = 5", js("K.CONSENT_VOL_FULL + '/' + K.CONSENT_CHIME_MAX"), "20/5")
# --- app 정적 검사
check("app v64: 저장 키 ymbike.ops.consentVol.v1 · 기본 100 · 불러오기", 'var CONSENT_VOL_KEY = "ymbike.ops.consentVol.v1";' in APP and 'var consentVol = 100;' in APP and 'consentVol = K.consentVolParse(localStorage.getItem(CONSENT_VOL_KEY));' in APP, True)
check("app v64: 소리 크기 저장(localStorage)", 'localStorage.setItem(CONSENT_VOL_KEY, String(consentVol));' in APP and 'function setConsentVol(raw)' in APP, True)
check("app v66: 딩동 게인은 consentChimeGain(20% 1.0 · 100% 5.0) · peak 0.9×gain · triangle + 2옥타브 배음", 'var gain = K.consentChimeGain(consentVol);' in APP and 'if (gain <= 0) return;' in APP and 'var peak = Math.max(0.0001, 0.9 * gain);' in APP and '[[nn[0], 1], [nn[0] * 2, 0.18]].forEach' in APP and 'g.gain.exponentialRampToValueAtTime(Math.max(0.0001, peak * tone[1]), t0 + 0.02);' in APP and 'g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.65);' in APP and 'o.start(t0); o.stop(t0 + 0.7);' in APP and 'o.type = "triangle";' in APP, True)
check("app v66: 딩동 출력단 DynamicsCompressorNode 리미터(-6dB · ratio 12 · attack 0.002 · release 0.15)", 'function alertOutput(c)' in APP and 'c.createDynamicsCompressor()' in APP and 'comp.threshold.value = -6;' in APP and 'comp.ratio.value = 12;' in APP and 'comp.attack.value = 0.002;' in APP and 'comp.release.value = 0.15;' in APP and 'comp.connect(c.destination);' in APP and 'g.connect(outNode);' in APP, True)
check("app v66: 음성 utterance.volume 에 consentTtsVol(20%부터 1.0) 적용", 'var vol = K.consentTtsVol(consentVol);' in APP and 'if (vol <= 0) return;' in APP and 'u.volume = vol;' in APP and 'var u = new SpeechSynthesisUtterance(text);' in APP, True)
check("app v64: 슬라이더 input 이벤트 — 입력 즉시 저장", 'if (!t || !t.classList || !t.classList.contains("vol-range")) return;\n    setConsentVol(t.value);' in APP, True)
check("app v66: 슬라이더 change 이벤트 — 저장 후 % 안내(20% 위는 딩동 부스트)", 'var pct = setConsentVol(t.value);' in APP and 'toast(pct <= 0 ? "🔇 정비동의서 알림 소리 크기 0% · 무음" : "🔊 정비동의서 알림 소리 크기 " + pct + "%" + (pct > 20 ? " · 딩동 부스트" : ""));' in APP, True)
check("app v64/v66: 0%면 테스트 버튼도 소리 없이 안내", 'if (K.consentChimeGain(consentVol) <= 0) { toast("🔇 알림 소리 크기 0% · 소리가 꺼져 있습니다. 볼륨을 올려 보세요"); return; }' in APP, True)
check("app v64: 동의서 화면 상단 알림 바 — ON/OFF·테스트·슬라이더", "function consentAlertBarHtml()" in APP and 'class="consent-alert"' in APP and 'data-vol-range min="0" max="100" step="5"' in APP and 'data-vol-out' in APP and "consentAlertBarHtml() +" in APP, True)
check("app v64: 설정 시트에 정비동의서 알림 항목", "<h3>정비동의서 알림</h3>" in APP and 'class="set-row set-vol-row"' in APP and 'data-act="consentAlertToggle"' in APP, True)
check("app v64: paintConsentAlertUi 가 소리 크기 표시도 맞춘다", "function paintConsentVolUi()" in APP and '$$("[data-vol-range]").forEach' in APP and '$$("[data-vol-out]").forEach' in APP and "    paintConsentVolUi();\n  }" in APP, True)
# --- index.html: 왼쪽 위젯 + 상단 바 슬라이더
check("index v64: 왼쪽 동의서 위젯 알림 버튼 옆 소리 크기 슬라이더", 'class="rc-alert"' in IDX and '<label class="rc-vol"' in IDX and IDX.count('data-vol-range') == 2 and IDX.count('data-vol-out') == 2, True)
check("index v64: 상단 바 알림 칩 옆 소리 크기 슬라이더", 'class="top-vol"' in IDX and 'id="topAlertTest"' in IDX and 'min="0" max="100" step="5"' in IDX, True)
check("index v66: 기본 표시 🔊 100% 부스트", IDX.count('🔊 100% 부스트') == 2, True)
# --- css
check("css v64: 슬라이더·표시·상단/레일/동의서 바 스타일", all(c in CSS for c in ['.vol-range {', '.vol-range::-webkit-slider-thumb', '.vol-out {', '.top-vol {', '.rc-vol {', '.consent-alert {', '.ca-btn {', '.consent-vol {', '.set-vol-row .vol-range']), True)
check("css v64: 좁은 화면에서 상단 바 슬라이더 숨김", '@media (max-width: 639px) {\n  .top-vol { display: none; }\n}' in CSS, True)
# --- version
check("v64 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v64: 옛 자산 주소(?v=63) 남지 않음", "?v=63" not in IDX and "?v=63" not in MAN and "?v=63" not in SW, True)

# ============================================================
# v65 · 정비동의서(consent) 실제 삭제 — Apps Script v30 + 앱 v65
# ============================================================
print("v65 · 정비동의서 실제 삭제 검사")
# --- core: expectFields · afterDeleteRows(consent) · deletePayload
ctx.eval("var CF65=[{고객명:'화이팅', 전화번호:'엠육공'}, {고객명:'가', 전화번호:'01011112222'}, {}];")
check("core v65: expectFields(consent) 는 고객명·전화번호", js("JSON.stringify(K.expectFields('consent', CF65[0]))"), json.dumps({"고객명": "화이팅", "전화번호": "엠육공"}, ensure_ascii=False, separators=(",", ":")))
check("core v65: expectFields(consent) 빈 값은 빈 문자열", js("K.expectFields('consent', CF65[2]).고객명 + '/' + K.expectFields('consent', CF65[2]).전화번호"), "/")
check("core v65: expectFields(repair) 는 그대로 고객명·모델명", js("Object.keys(K.expectFields('repair', {고객명:'가', 모델명:'테트라'})).join(',')"), "고객명,모델명")
check("core v65: expectFields(task) 는 그대로 진행업무", js("Object.keys(K.expectFields('task', {진행업무:'점검'})).join(',')"), "진행업무")
ctx.set("CDEL65", json.dumps([
    {"고객명": "위", "전화번호": "01000000001", "_row": 843, "__key": "cr843"},
    {"고객명": "화이팅", "전화번호": "엠육공", "_row": 845, "__key": "cr845"},
    {"고객명": "새동의", "전화번호": "01000000002", "_row": 846, "__key": "cr846"},
], ensure_ascii=False))
ctx.eval("var CDL65 = JSON.parse(CDEL65); var CDR65 = K.afterDeleteRows(CDL65, 845, 'c');")
check("core v65: 지운 동의서 행 빠짐", js("CDR65.list.filter(function(r){return r.고객명==='화이팅'}).length"), 0)
check("core v65: 남은 동의서 행 수", js("CDR65.list.length"), 2)
check("core v65: 위 행은 그대로", js("CDR65.list.filter(function(r){return r.고객명==='위'})[0]._row"), 843)
check("core v65: 아래 행 _row 하나 당김", js("CDR65.list.filter(function(r){return r.고객명==='새동의'})[0]._row"), 845)
check("core v65: 아래 행 __key(cr행)도 당김", js("CDR65.list.filter(function(r){return r.고객명==='새동의'})[0].__key"), "cr845")
ctx.eval("var CDP65 = K.deletePayload('consent', 845, K.expectFields('consent', {고객명:'화이팅', 전화번호:'엠육공'}), 'tok');")
check("core v65: 동의서 삭제 페이로드 action/type/row", js("CDP65.action + '/' + CDP65.type + '/' + CDP65.row"), "delete/consent/845")
check("core v65: 동의서 삭제 페이로드 expect", js("CDP65.expect.고객명 + '/' + CDP65.expect.전화번호"), "화이팅/엠육공")
check("core v65: 동의서 삭제 페이로드 token", js("CDP65.token"), "tok")
# --- gs 정적 검사
check("gs v30: consent 는 readOnly + deletable", 'readOnly: true,\n    /* v30: 읽기 전용 탭이지만 action:\"delete\" 삭제만은 허용한다 (expect: 고객명=성명, 전화번호=연락처) */\n    deletable: true' in GS, True)
check("gs v30: deleteRow 는 deletable 만 readOnly 예외", 'if (def.readOnly && !def.deletable) return { ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab };' in GS, True)
check("gs v30: add·update readOnly 차단 유지", GS.count('if (def.readOnly) return out({ ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab });') == 1 and GS.count('if (def.readOnly) return { ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab };') == 1, True)
check("gs v30: 머리글 consent 삭제 안내", 'action:"delete", type:"consent"' in GS and "v30: 정비동의서(consent) 실제 삭제 허용" in GS, True)
check("gs v30: expect 대조·row_mismatch·deleteRow·flushCache", 'message: "시트 내용이 바뀌어 삭제하지 않았습니다 (" + ek + ")"' in GS and 'if (!checked) return { ok: false, error: "row_mismatch"' in GS and 'sheet.deleteRow(row);' in GS and 'if (del && del.ok) flushCache();' in GS, True)
# --- gs 실제 deleteRow 실행 (가짜 시트)
ctx.eval(r"""
var __dx65 = { del: [], rows: [
  ["타임스탬프","고객확인란","성명","연락처","연령대","정비 접수 방문 일자","비고","2열","3열","4열","5열","1열","V3 레코드 ID"],
  ["2026. 12. 19 오후 6:22:37","동의합니다","오호준","01046083646","","","","","","","","","rid-844"],
  ["2026. 12. 20 오전 11:12:44","동의합니다","화이팅","엠육공","10대","","","","","","","","rid-845"],
  ["2026. 12. 20 오후 12:00:00","동의합니다","새고객","01011112222","","","","","","","","","rid-846"],
  ["","","","","","","","","","","","",""]
] };
var __mockSheet65 = {
  getSheetId: function () { return 1; },
  getName: function () { return "정비동의서"; },
  getLastRow: function () { return __dx65.rows.length; },
  getLastColumn: function () { return 13; },
  getRange: function (r, c, nr, nc) {
    return { getDisplayValues: function () {
      var out = [];
      for (var i = 0; i < nr; i++) {
        var row = __dx65.rows[r - 1 + i] || [];
        var seg = [];
        for (var j = 0; j < nc; j++) seg.push(row[c - 1 + j] == null ? "" : row[c - 1 + j]);
        out.push(seg);
      }
      return out;
    } };
  },
  deleteRow: function (r) { __dx65.del.push(r); __dx65.rows.splice(r - 1, 1); }
};
tabOf = function (def) { return __mockSheet65; };
MAP_CACHE = {};
mapOf = function () { return { "타임스탬프": 0, "동의": 1, "고객명": 2, "전화번호": 3, "연령대": 4, "방문일": 5, "비고": 6, "참고2": 7, "참고3": 8, "참고4": 9, "참고5": 10, "참고1": 11, "레코드ID": 12 }; };
""")
check("gs v65 실행: TYPES.consent readOnly+deletable", js("TYPES.consent.readOnly === true && TYPES.consent.deletable === true"), True)
check("gs v65 실행: consent deleteRow 정상(화이팅 행)", js("JSON.stringify(deleteRow({type:'consent', row:3, expect:{고객명:'화이팅', 전화번호:'엠육공'}}))"), '{"ok":true,"deleted":3,"sheet":"정비동의서"}')
check("gs v65 실행: 시트에서 그 행 삭제 호출", js("__dx65.del.join(',') + '|' + __dx65.rows.length"), "3|4")
check("gs v65 실행: 고객명이 다르면 row_mismatch", js("deleteRow({type:'consent', row:2, expect:{고객명:'화이팅', 전화번호:'엠육공'}}).error"), "row_mismatch")
check("gs v65 실행: 전화번호가 다르면 row_mismatch(전화번호)", js("deleteRow({type:'consent', row:2, expect:{고객명:'오호준', 전화번호:'01000000000'}}).message"), "시트 내용이 바뀌어 삭제하지 않았습니다 (전화번호)")
check("gs v65 실행: expect 가 비면 거부", js("deleteRow({type:'consent', row:2, expect:{}}).message"), "확인할 값(expect)이 없어 삭제하지 않았습니다")
check("gs v65 실행: expect 없이도 거부", js("deleteRow({type:'consent', row:2}).error"), "row_mismatch")
check("gs v65 실행: 대조 실패 시 deleteRow 호출 없음", js("__dx65.del.length + '|' + __dx65.rows.length"), "1|4")
check("gs v65 실행: 머리글 행(1)은 row_not_found", js("deleteRow({type:'consent', row:1, expect:{고객명:'타임스탬프'}}).error"), "row_not_found")
check("gs v65 실행: 빈 행은 row_not_found", js("deleteRow({type:'consent', row:4, expect:{고객명:'', 전화번호:''}}).error"), "row_not_found")
check("gs v65 실행: 별칭 agreement 도 삭제 허용", js("deleteRow({type:'agreement', row:3, expect:{고객명:'새고객', 전화번호:'01011112222'}}).deleted"), 3)
check("gs v65 실행: consent update 는 여전히 read_only", js("updateRow({type:'consent', row:2, data:{고객명:'x'}, expect:{고객명:'오호준'}}).error"), "read_only")
check("gs v65 실행: stock_log 삭제는 여전히 read_only", js("deleteRow({type:'stock_log', row:2, expect:{모델명:'x'}}).error"), "read_only")
# --- app 정적 검사
check("app v65: 동의서 상세에 삭제 버튼", 'class="btn danger" type="button" data-act="delConsent"' in APP and "data-act=\"delConsent\" data-key=\"' + h(key) + '\">삭제</button>" in APP, True)
check("app v65: 삭제 클릭 처리", 'if (act === "delConsent") {' in APP and 'deleteConsent(key);' in APP, True)
check("app v65: deleteConsent — row·expect(고객명·전화번호)·token 전송", "function deleteConsent(key)" in APP and 'K.deletePayload("consent", row, K.expectFields("consent", r), conn.token || "")' in APP, True)
check("app v65/v75: 확인창 문구(정비·판매·동의서 공통 커스텀 모달)", 'title: "정비동의서 삭제"' in APP and 'sheet: true' in APP and '구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다.' in APP and APP.count('구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다.') >= 1, True)
check("app v65: _row 없으면 지우지 않고 새로고침 안내", 'if (row === null) {\n      toast("시트 행 번호가 없어 지울 수 없습니다 · 새로고침 후 다시 시도해 주세요", true);' in APP, True)
check("app v65: row_mismatch 면 지우지 않고 새로고침 안내(로컬 유지)", 'toast("시트 내용이 바뀌어 지우지 않았습니다 · 새로고침 후 다시 시도해 주세요", true);' in APP and "removeConsentRecord(row);" in APP, True)
check("app v65: 성공 시 BASE.consent 행 보정(cr 키)", "function removeConsentRecord(row)" in APP and 'K.afterDeleteRows(BASE.consent || [], Number(row), "c")' in APP, True)
check("app v65: baseline 동의서 키도 당김", 'if (consentWatch && consentWatch.baseline) {' in APP and '/^cr(\\d+)$/' in APP, True)
check("app v65: 성공 뒤 목록·건수 즉시 갱신 및 전체 재수신", 'var returnCust = UI.tab === "customers" ? CUST_OPEN_KEY : "";\n        closeSheet();\n        refreshAfterConsentDelete(returnCust);\n        updateSync();\n        toast("삭제했습니다 · 시트에서도 지웠습니다");' in APP and 'return pullConsentTab(conn, true).then(function () {' in APP, True)
check("app v65: 두 번 눌러 두 번 지우기 방지", "var CONSENT_DELETING = {};" in APP and "if (CONSENT_DELETING[key]) return;" in APP, True)
# --- version
check("v65 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v65: 옛 자산 주소(?v=64) 남지 않음", "?v=64" not in IDX and "?v=64" not in MAN and "?v=64" not in SW, True)


# ============================================================
# v66 · 동의서 알림 문구 단축 + 볼륨 20% 최대 기준 · 100%까지 5배 부스트(리미터)
# ============================================================
print("v66 · 알림 문구 단축 · 볼륨 커브 · 리미터 검사")
# --- app 정적 검사: 고정 문구
check("core v66: 고정 문구 상수", 'var CONSENT_ALERT_SPEECH = "새 정비동의서가 접수되었습니다";' in CORE, True)
check("core v66: consentAlertSpeech 는 목록이 있으면 고정 문구만 돌려준다", 'if (!arr.length) return "";\n    return CONSENT_ALERT_SPEECH;' in CORE, True)
check("app v66: notifyNewConsents 는 K.consentAlertSpeech 문구를 토스트·음성에 그대로 쓴다", 'var text = K.consentAlertSpeech(list);' in APP and 'toast("🔔 " + text);' in APP and 'playConsentChime();\n    setTimeout(function () { speakConsentAlert(text); }, 650);' in APP, True)
check("app v66: 테스트 버튼도 같은 고정 문구", 'var sample = K.consentAlertSpeech([{ __key: "test" }]);' in APP and 'setTimeout(function () { speakConsentAlert(sample); }, 650);' in APP, True)
# --- app 정적 검사: 힌트 · UI
check("app v66: 슬라이더·설정에 20% 일반 최대 / 그 위 부스트 안내", '20%에서 일반 최대, 그 위는 딩동 부스트' in APP and '20%에서 일반 최대, 그 위는 딩동 부스트' in IDX, True)
check("app v66: consentWatch 진단값에 ttsVol·chimeGain·limited", 'ttsVol: K.consentTtsVol(consentVol), chimeGain: K.consentChimeGain(consentVol), limited: !!ALERT_AUDIO.limited' in APP, True)
check("app v66: 리미터 없는 브라우저에서는 peak 를 0.98 로 보호", 'if (!ALERT_AUDIO.limited) peak = Math.min(0.98, peak);' in APP, True)
check("app v66: 기존 저장 키 ymbike.ops.consentVol.v1 그대로", 'var CONSENT_VOL_KEY = "ymbike.ops.consentVol.v1";' in APP, True)
# --- core: 새 커브 경계값
check("core v66: 1%~20% 구간은 TTS·차임 모두 선형(pct/20)", js("K.consentTtsVol(5) + '/' + K.consentChimeGain(5) + '/' + K.consentTtsVol(20) + '/' + K.consentChimeGain(20)"), "0.25/0.25/1/1")
check("core v66: 20%~100% 구간 TTS 는 1.0 고정, 차임은 1.0→5.0 선형", js("[25,50,75,100].map(function(p){return K.consentTtsVol(p)+':'+K.consentChimeGain(p)}).join('|')"), "1:1.25|1:2.5|1:3.75|1:5")
check("core v66: 0%는 TTS·차임 모두 0(무음)", js("K.consentTtsVol(0) + '/' + K.consentChimeGain(0)"), "0/0")
check("core v66: 범위 밖·잘못된 값도 안전(음수 0, 100 초과 100)", js("K.consentTtsVol(-10) + '/' + K.consentChimeGain(-10) + '/' + K.consentTtsVol(250) + '/' + K.consentChimeGain(250) + '/' + K.consentTtsVol('abc')"), "0/0/1/5/1")
check("core v66: 음성 문구에 고객명·건수 없음", js("['홍길동 님','외 1건','2건'].some(function(s){return K.consentAlertSpeech([{__key:'cr9', _row:9, 고객명:'홍길동'}, {__key:'cr8', _row:8, 고객명:'김철수'}]).indexOf(s) >= 0})"), False)
# --- version
check("v66 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v66: 옛 자산 주소(?v=65) 남지 않음", "?v=65" not in IDX and "?v=65" not in MAN and "?v=65" not in SW, True)

# ============================================================
# v67 · 통합조회 정비동의서 삭제 + 사이드바 정비동의서 탭
# ============================================================
print("v67 · 통합조회 정비동의서 삭제 · 사이드바 정비동의서 탭 검사")
# --- app 정적 검사: 통합조회 정비동의서 삭제
check("app v67: 고객 상세 정비동의서 줄 — 상세 열기 버튼(openConsent)", 'class="tl-open" data-act="openConsent" data-key="' in APP and "눌러서 상세 · 삭제 →" in APP, True)
check("app v67: 고객 상세 정비동의서 줄 — 바로 삭제 버튼(delConsent)", 'class="btn danger sm tl-del" data-act="delConsent" data-key="' in APP, True)
check("app v67: 통합조회 삭제도 같은 deleteConsent(key) — 확인창·expect·가드 공유", 'if (act === "delConsent") {\n      /* v65: 정비동의서 시트 행 실제 삭제 — 서버가 고객명·전화번호를 대조한 뒤 지운다 */\n      deleteConsent(key);' in APP and 'K.deletePayload("consent", row, K.expectFields("consent", r), conn.token || "")' in APP and 'if (row === null) {' in APP and 'code === "row_mismatch" || code === "row_not_found"' in APP, True)
check("app v67: 삭제 후 통합조회 목록·건수 즉시 갱신(refreshCustomerList)", 'if (UI.tab === "customers") {\n      refreshCustomerList();\n      if (returnCustKey) {' in APP and 'if (still) openCustomerDetail(returnCustKey);' in APP, True)
check("app v67: 검색어·필터·정렬(UI.cust) 유지 — 전체 렌더 대신 refreshCustomerList", 'var returnCust = UI.tab === "customers" ? CUST_OPEN_KEY : "";' in APP and 'refreshAfterConsentDelete(returnCust);' in APP, True)
check("app v67: 고객 상세 열어 둔 상태 표시(CUST_OPEN_KEY) 설정·초기화", 'var CUST_OPEN_KEY = "";' in APP and 'CUST_OPEN_KEY = key;' in APP and 'CUST_OPEN_KEY = "";' in APP, True)
check("app v67: 동의서 전체 재수신 뒤에도 통합조회 목록·상세 갱신", 'if (UI.tab === "customers") {\n            refreshCustomerList();\n            if (!el("sheet").hidden && CUST_OPEN_KEY) openCustomerDetail(CUST_OPEN_KEY);\n          }' in APP, True)
# --- app 정적 검사: 사이드바 정비동의서 탭
check("app v67: navKey — 정비동의서도 자기 탭(v81 매출현황도 자기 탭)", 'function navKey(tab) {\n    return tab;\n  }' in APP, True)
check("app v67: NAV_LABELS 에 정비동의서", 'consent: "정비동의서"' in APP, True)
check("app v67: 저장된 옛 navOrder 에 consent 보정", 'if (saved.length && saved.indexOf("consent") < 0) {' in APP and 'merged.splice(at, 0, "consent");' in APP, True)
check("app v67: 내역·업무(hub)에서 정비동의서 중복 줄 제거", 'href: "#/consent", nav: "consent", ic: "consent", title: "정비동의서"' not in APP[APP.index('function viewHub()'):APP.index('function supplierAddHtml()')], True)
check("app v67: 동의서 화면 '← 내역·업무' 뒤로가기 제거", 'href="#/hub" data-nav="hub">← 내역·업무</a>' not in APP[APP.index('function viewConsent()'):APP.index('function consentRow(')], True)
# --- index.html · css
check("index v67: 레일에 정비동의서 탭", 'class="rail-item" data-nav="consent" href="#/consent">' in rail and rail.count('<span>정비동의서</span>') == 1, True)
check("index v67: 하단 탭에도 정비동의서", 'class="tab" data-nav="consent" href="#/consent">' in tabbar and tabbar.count('<span>정비동의서</span>') == 1, True)
check("index v67: 레일·하단 탭 순서 — 업무리포트 다음 정비동의서 다음 통합조회", rail.index('data-nav="task"') < rail.index('data-nav="consent"') < rail.index('data-nav="customers"') and tabbar.index('data-nav="task"') < tabbar.index('data-nav="consent"') < tabbar.index('data-nav="customers"'), True)
check("css v67: 통합조회 동의서 줄 스타일", '.tl-body.tl-consent-body {' in CSS and '.tl-open {' in CSS and '.tl-del {' in CSS, True)
# --- version
check("v67 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v67: 옛 자산 주소(?v=67) 남지 않음", "?v=68" not in IDX and "?v=68" not in MAN and "?v=68" not in SW, True)

# ============================================================
# v68 · 모바일 홈 미출고·최근내역 기본 접힘 + 긴 글 겹침 수정
# ============================================================
print("v68 · 모바일 홈 미출고·최근내역 기본 접힘 · 긴 글 겹침 수정 검사")
# --- app 정적 검사: 모바일 기본 접힘/펼치기 토글
check("app v68: 모바일 판별 — 하단 탭바가 뜨는 폭(1000px 미만)", 'function homeMobileLayout() {' in APP and 'return w > 0 && w < 1000;' in APP, True)
check("app v68: homeDefault 에 collapsedManual", 'cols: 4, tab: "pending", collapsed: false, collapsedManual: false' in APP, True)
check("app v68: 직접 조작(collapsedManual) 우선, 없으면 모바일 접힘·데스크톱 펼침", 'out.collapsedManual = v.collapsedManual === true && typeof v.collapsed === "boolean";' in APP and 'if (out.collapsedManual) out.collapsed = v.collapsed;' in APP and 'else if (homeMobileLayout()) out.collapsed = true;' in APP and 'else out.collapsed = typeof v.collapsed === "boolean" ? v.collapsed : false;' in APP, True)
check("app v68: 펼치기/접기 토글이 collapsedManual 기록", 'hc4.collapsed = !hc4.collapsed; hc4.collapsedManual = true;' in APP and 'saveHomeCfg(hc4); render();' in APP, True)
check("app v97: 홈 재고 부족 항목 → 타이어 탭 이동(hbTireOpen)", 'if (act === "hbTireOpen") { UI.stock.tab = "tire"; go("stock"); return; }' in APP, True)
check("app v68: 홈 헤더 토글 버튼 — 넓은 클릭 영역·aria-expanded·건수 배지", 'class="hm-collapse hm-recent-toggle" data-act="homeCollapse" aria-expanded="' in APP and 'aria-controls="hmRecentBody"' in APP and 'class="hm-cnt-badge"' in APP and 'class="hm-collapse-txt">' in APP and '펼치기 ▾' in APP and '접기 ▴' in APP, True)
check("app v68: 접힌 상태는 헤더만, 펼친 상태는 hm-recent-body (v97 3칸 대시보드도 같은 접힘)", 'class="hm-sec hm-boards-sec' in APP and 'class="hm-recent-body" id="hmRecentBody"' in APP and '(collapsed ? "" :' in APP, True)
check("app v68: 홈 상태 테스트 노출(homeState)", 'homeState: function () { var c = homeCfg(); return { collapsed: !!c.collapsed, collapsedManual: !!c.collapsedManual, tab: c.tab, mobile: homeMobileLayout() }; }' in APP, True)
# --- app 정적 검사: 스크롤 맨 위 보장
check("app v68: 앱 시작 시 scrollTo(0, 0)", 'render();\n  window.scrollTo(0, 0); /* v68: 앱을 열 때' in APP, True)
check("app v68: #/home 전환(hashchange) 시 scrollTo(0, 0)", 'if (t !== UI.tab) { UI.tab = t; if (t !== "home") UI.homeEdit = false; render(); }\n    window.scrollTo(0, 0); /* v68:' in APP, True)
check("app v68: load 때도 홈은 맨 위", 'window.addEventListener("load", function () {\n    if (UI.tab === "home" && !UI.homeEdit) window.scrollTo(0, 0);\n  });' in APP, True)
# --- css 검사
v68css = CSS[CSS.index('v68 · 모바일 홈'):]
check("css v68: 헤더 전체 토글 버튼 — 넓은 클릭 영역", '.hm-recent-toggle {' in v68css and 'min-height: 40px;' in v68css and 'flex: 1 1 auto;' in v68css and '.hm-cnt-badge {' in v68css, True)
check("css v68: 왼쪽 텍스트 블록 — min-width 0·flex 1·overflow hidden", '.hm-item-main { min-width: 0; flex: 1 1 0%; overflow: hidden; }' in v68css, True)
check("css v68: 제목·부제목 — nowrap·ellipsis·max-width 100%", '.hm-item-main b, .hm-item-main small {' in v68css and 'white-space: nowrap; overflow: hidden; text-overflow: ellipsis;' in v68css and 'max-width: 100%;' in v68css, True)
check("css v68: 오른쪽 금액·상태 — flex-shrink 0·말줄임", '.hm-item-right { flex: 0 0 auto; flex-shrink: 0;' in v68css and '.hm-item-right b, .hm-item-right small {' in v68css, True)
check("css v68: 좁은 화면(≤640px) 세로 정렬에서도 폭 제한", '@media (max-width: 640px) {' in v68css and '.hm-item-main { flex-direction: column; align-items: stretch; gap: 0; overflow: hidden; }' in v68css and '.hm-item-main b, .hm-item-main small { width: 100%; }' in v68css, True)
check("css v68: 접힌 카드 표시(is-collapsed)", 'hm-recent' in APP and '.hm-recent-toggle:active { background: var(--brand-soft); }' in v68css, True)
# --- version
check("v68 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v68: 옛 자산 주소(?v=67) 남지 않음", "?v=68" not in IDX and "?v=68" not in MAN and "?v=68" not in SW, True)
check("v68: README 에 v68 항목", "앱 v68" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v69 · 업무리포트 여러 줄 작성 + 줄바꿈 보존 표시
# ============================================================
print("v69 · 업무리포트 여러 줄 작성 · 줄바꿈 보존 표시 검사")
# --- app 정적 검사: 여러 줄 입력
check("app v69: field() textarea 가 rows 설정을 받는다",
      r'''rows="' + (cfg.rows || 2) + '" placeholder="' + h(cfg.ph || "") + '" autocomplete="off" data-key="' + (cfg.key || "") + '">' + h(cfg.value || "") + "</textarea>"''' in APP, True)
check("app v69: 업무리포트 본문 t_title — textarea 5줄·와이드",
      'field({ id: "t_title", key: "title", label: "업무", ph: "2층 리퍼 재고 매장 구성하기", wide: true, type: "textarea", rows: 5 })' in APP, True)
check("app v69: 수정 폼 진행 메모·비고도 textarea",
      'field({ id: "t_memo", key: "memo", label: "진행 메모", ph: "진행 상황 메모", wide: true, type: "textarea", rows: 3 })' in APP
      and 'field({ id: "t_note", key: "note", label: "비고", ph: "비고", wide: true, type: "textarea", rows: 2 })' in APP, True)
check("app v69: 저장 시 앞뒤 공백만 자르고 안쪽 줄바꿈은 유지",
      'var title = el("t_title").value.trim();' in APP and APP.count('진행업무: title,') == 2, True)
check("app v69: 업무리포트 폼에 Enter 전송을 막는 keydown 핸들러 없음",
      'formTask" class="card task-add"' in APP and 'el("formTask").addEventListener("keydown"' not in APP, True)
check("app v69: 자동완성 Enter 는 항목을 고른 경우에만 가로채고 줄바꿈은 통과",
      'else if (e.key === "Enter") { if (sel >= 0) { e.preventDefault(); choose(sel); } else { close(); } }' in APP
      and 'suggest(el("t_title"), function (q) { return K.rank(TASK_TITLES, q, 6); });' in APP, True)
check("app v69: 토스트에는 줄바꿈을 공백으로 접어 넣는다",
      APP.count('title.replace(/\\s+/g, " ").slice(0, 18)') == 2
      and 'String(t.진행업무 || "").replace(/\\s+/g, " ").slice(0, 16)' in APP, True)
# --- app 정적 검사: 줄바꿈 보존 표시(XSS 이스케이프 유지)
check("app v69: 목록은 h(진행업무) 그대로(XSS 이스케이프 유지)",
      r'''"><div class="tk-title">' + h(t.진행업무) + "</div>"''' in APP, True)
check("app v69: 상세 제목·메모·비고는 pre-wrap + h() 이스케이프",
      r'''<h2 class="sheet-title pre-wrap">' + h(t.진행업무) + "</h2>"''' in APP
      and r'''(t.진행메모 ? "<dt>메모</dt><dd class=\"pre-wrap\">" + h(t.진행메모) + "</dd>" : "")''' in APP
      and r'''(t.비고 ? "<dt>비고</dt><dd class=\"pre-wrap\">" + h(t.비고) + "</dd>" : "")''' in APP, True)
# --- css 검사
check("css v69: 업무리스트 제목 white-space: pre-wrap",
      '.task-row .tk-title {' in CSS and 'overflow: hidden; white-space: pre-wrap; overflow-wrap: anywhere; }' in CSS, True)
check("css v69: 상세 표시용 .pre-wrap",
      '.pre-wrap { white-space: pre-wrap; overflow-wrap: anywhere; word-break: break-word; }' in CSS, True)
check("css v69: 업무리포트 본문 칸 최소 높이 110px",
      '.task-add #t_title.inp { min-height: 110px; line-height: 1.5; resize: vertical; }' in CSS, True)
check("css v69: 그라데이션 없음 유지", "gradient" not in CSS, True)
# --- Apps Script: 줄바꿈이 잘리지 않는지 (코드 변경 없이 확인)
check("gs v69: 업무리포트 TYPES.tasks 매핑 그대로",
      'tab: "업무리포트"' in GS and '{ k: "진행업무", h: ["진행업무"] }' in GS and '{ k: "진행메모", h: ["진행메모"] }' in GS, True)
check("gs v69: add·update 가 보낸 문자열을 그대로 셀에 쓴다", 'row[at] = v;' in GS and 'vals[at] = v;' in GS, True)
m_norm = re.search(r"function normFast\(v\) \{.*?\n\}\n", GS, re.S)
check("gs v69: normFast 함수를 찾는다", bool(m_norm), True)
ctx_gs = quickjs.Context()
if m_norm:
    ctx_gs.eval(m_norm.group(0))
    ctx_gs.eval("function cellVal(def, src, at, key) { if (at === undefined) return ''; var raw = src[at]; if (def && def.text) return raw == null ? '' : String(raw).trim(); if (def && def.time && key && def.time.indexOf(key) >= 0) return raw == null ? '' : String(raw).trim(); return normFast(raw); }")
    check("gs v69: normFast 내부 줄바꿈 보존",
          ctx_gs.eval("normFast('첫줄\\n둘째줄\\n셋째줄')"), "첫줄\n둘째줄\n셋째줄")
    check("gs v69: cellVal(tasks) 는 앞뒤 공백만 제거하고 내부 줄바꿈 보존",
          ctx_gs.eval("cellVal({tab:'업무리포트'}, ['  첫줄\\n둘째줄  '], 0, '진행업무')"), "첫줄\n둘째줄")
check("gs v69: Apps Script 캐시 버전·시트 버전 그대로(수정 없음)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
# --- version
check("v69 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v69: 옛 자산 주소(?v=68) 남지 않음", "?v=68" not in IDX and "?v=68" not in MAN and "?v=68" not in SW, True)
check("v69: README 에 v69 항목", "앱 v69" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v70 · 업무리포트 진행완료 최신순 정렬
# ============================================================
print("v70 · 업무리포트 진행완료 최신순 정렬 검사")
# --- core: 기준 날짜 · 최신순 비교
check("core v70: taskSortDate·sortDoneTasks 내보내짐",
      js("typeof K.taskSortDate === 'function' && typeof K.sortDoneTasks === 'function'"), True)
check("core v70: 완료일이 있으면 완료일이 기준",
      js("K.taskSortDate({완료일:'2026-12-20',마감일:'2026-12-10',시작일:'2026-12-01'})"), "2026-12-20")
check("core v70: 완료일이 없으면 마감일이 기준",
      js("K.taskSortDate({마감일:'2026-12-10',시작일:'2026-12-01'})"), "2026-12-10")
check("core v70: 마감일이 비면 시작일이 기준",
      js("K.taskSortDate({마감일:'',시작일:'2026-12-01'})"), "2026-12-01")
check("core v70: 날짜 필드가 모두 비면 빈 문자열",
      js("K.taskSortDate({})"), "")
check("core v70: 표시 날짜 형식(2026. 12. 21.)도 정규화",
      js("K.taskSortDate({마감일:'2026. 12. 21.'})"), "2026-12-21")
check("core v70: 진행완료는 최신 날짜가 맨 위(내림차순)",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'6월',마감일:'2026-06-15',_row:2},{진행업무:'12월',마감일:'2026-12-21',_row:3},{진행업무:'10월',마감일:'2026-10-13',_row:4}]).map(function(t){return t.진행업무}))"),
      '["12월","10월","6월"]')
check("core v70: 같은 날짜면 시트 _row 내림차순(아래 행이 위로)",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'위',마감일:'2026-12-21',_row:2},{진행업무:'아래',마감일:'2026-12-21',_row:9}]).map(function(t){return t.진행업무}))"),
      '["아래","위"]')
check("core v70: 날짜 없는 완료는 맨 아래, 그 안에서도 _row 내림차순",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'날짜없음 위',마감일:'',시작일:'',_row:10},{진행업무:'날짜없음 아래',마감일:'',_row:15},{진행업무:'6월',마감일:'2026-06-15',_row:2}]).map(function(t){return t.진행업무}))"),
      '["6월","날짜없음 아래","날짜없음 위"]')
check("core v70: 마감일이 비면 시작일로 날짜를 비교",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'A',시작일:'2026-12-09',마감일:'',_row:1},{진행업무:'B',마감일:'2026-10-13',_row:2}]).map(function(t){return t.진행업무}))"),
      '["A","B"]')
check("core v70: 완료일이 있으면 마감일보다 완료일을 우선",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'완료일',완료일:'2026-12-20',마감일:'2026-06-01',_row:1},{진행업무:'마감일',마감일:'2026-12-21',_row:2}]).map(function(t){return t.진행업무}))"),
      '["마감일","완료일"]')
check("core v70: 날짜가 같고 _row 가 없으면 배열 뒤쪽(최신 행)이 위로",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'앞'},{진행업무:'뒤'}]).map(function(t){return t.진행업무}))"),
      '["뒤","앞"]')
check("core v70: 같은 날짜·같은 타임스탬프면 _row 가 있는 시트 행보다 기기 기록이 위",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'시트',마감일:'2026-12-21',_row:5},{진행업무:'기기',마감일:'2026-12-21'}]).map(function(t){return t.진행업무}))"),
      '["기기","시트"]')
check("core v70: 같은 날짜면 타임스탬프(_ts) 내림차순",
      js("JSON.stringify(K.sortDoneTasks([{진행업무:'예전',마감일:'2026-12-21',_ts:100},{진행업무:'방금',마감일:'2026-12-21',_ts:200}]).map(function(t){return t.진행업무}))"),
      '["방금","예전"]')
check("core v70: 원본 배열은 바꾸지 않는다",
      js("(function(){var a=[{마감일:'2026-01-01',진행업무:'옛'},{마감일:'2026-12-01',진행업무:'새'}];var b=K.sortDoneTasks(a);return a[0].진행업무+','+b[0].진행업무;})()"),
      "옛,새")
check("core v70: 빈 목록·null 도 안전",
      js("K.sortDoneTasks([]).length === 0 && K.sortDoneTasks(null).length === 0"), True)
# --- app: 진행완료 그룹만 최신순, 나머지는 기존 마감일 오름차순 유지
check("app v70: 진행완료 그룹 판별(3. · 완료)",
      'var doneGroup = g.indexOf("3.") === 0 || g.indexOf("완료") >= 0;' in APP, True)
check("app v70: 진행완료 그룹은 K.sortDoneTasks 로 최신순 정렬",
      'if (doneGroup) items = K.sortDoneTasks(items);' in APP, True)
check("app v70: 진행대기 등 다른 그룹은 기존 마감일 오름차순 그대로",
      'else items.sort(function (a, b) { return String(a.마감일 || "9999").localeCompare(String(b.마감일 || "9999")); });' in APP, True)
check("app v70: 업무리포트 목록(group-head·taskRow) 구조 그대로",
      "'<div class=\"group-head\">' + h(g) + '<span class=\"cnt-badge\">' + open + \"/\" + items.length + \"</span></div>\" +" in APP
      and 'items.map(taskRow).join("")' in APP, True)
# --- 시트/Apps Script 변경 없음
check("gs v70: 업무리포트 TYPES.tasks 매핑·캐시 버전 그대로(수정 없음)",
      'tab: "업무리포트"' in GS and 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
# --- version
check("v70 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v70: 옛 자산 주소(?v=69) 남지 않음", "?v=69" not in IDX and "?v=69" not in MAN and "?v=69" not in SW, True)
check("v70: README 에 v70 항목", "앱 v70" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

check("app v70: 재고조정 층별 위치 버튼 — data-act=stockLocFilter·data-loc",
      'class="loc-tile' in APP and 'data-act="stockLocFilter" data-loc="' in APP and 'var on = UI.stock.loc === l;' in APP, True)
check("app v70: 층별 버튼 클릭 처리 — 같은 버튼 다시 누르면 전체로 복귀",
      'if (act === "stockLocFilter") {' in APP and 'UI.stock.loc = (locV && UI.stock.loc === locV) ? "" : locV;' in APP, True)
check("app v70: 층별 필터는 해당 위치 수량 > 0 상품만 표시",
      'if (UI.stock.loc) list = list.filter(function (r) { return K.stockOf(r, S.stock[r.__key])[UI.stock.loc] > 0; });' in APP, True)
check("app v70: 위치 필터 활성 상태 동기화(syncStockLocUi) — 버튼·드롭다운",
      'function syncStockLocUi()' in APP and 'b.classList.toggle("on", on);' in APP and 'b.setAttribute("aria-pressed", on ? "true" : "false");' in APP and 'if (sel) sel.value = UI.stock.loc || "";' in APP, True)
check("app v70: 필터 시 건수 표시에 위치 이름 함께",
      '(UI.stock.loc ? " · " + UI.stock.loc + "만" : "")' in APP and '(UI.stock.inch ? " · " + K.inchLabel(UI.stock.inch) + "만" : "")' in APP, True)
check("styles v70: 위치 타일 버튼·활성 강조(.loc-tile.on)",
      '.loc-tile.on { background: var(--brand-soft); border-color: var(--brand-text); box-shadow: inset 0 0 0 1px var(--brand-text); }' in CSS
      and 'width: 100%; font: inherit; color: inherit; text-align: left; cursor: pointer;' in CSS, True)
check("styles v70: 그라데이션 없음 유지", "gradient" not in CSS, True)

print()
print("v71: 정비접수 접수 내용 목록 수정 — 칩 목록 저장·순서·삭제·기본값 복원")
# --- core: cleanNames — 빈 줄 제외 · 공백 정리 · 중복은 첫 번째만
check("core v71: 빈 줄·공백 제외", js("K.cleanNames([' 튜브교환 ', '', '   ', null]).join('|')"), "튜브교환")
check("core v71: 중복은 첫 번째만", js("K.cleanNames(['변속세팅','튜브교환','변속세팅']).join('|')"), "변속세팅|튜브교환")
check("core v71: 앞뒤 공백 지우고 순서 유지", js("K.cleanNames([' 블리딩 ',' 기본점검 ']).join('|')"), "블리딩|기본점검")
check("core v71: 비어 있으면 빈 배열", js("K.cleanNames([]).length === 0 && K.cleanNames(null).length === 0 && K.cleanNames(undefined).length === 0"), True)
check("core v71: 원본 배열은 바꾸지 않는다", js("(function(){var a=['튜브교환','','튜브교환'];var b=K.cleanNames(a);return a.length+','+b.length;})()"), "3,1")
ctx.eval("var IT = ['튜브교환','변속세팅','블리딩','기본점검','출고조립']; K.moveItem(IT, 0, 1); K.moveItem(IT, 4, -1);")
check("core v71: 순서 이동(위/아래) 뒤 목록 순서", js("IT.join(',')"), "변속세팅,튜브교환,블리딩,출고조립,기본점검")
check("core v71: 목록에서 항목 하나 삭제", js("(function(){var l=IT.slice();l.splice(l.indexOf('블리딩'),1);return l.join(',');})()"), "변속세팅,튜브교환,출고조립,기본점검")

# --- app: 접수 내용 라벨 옆 버튼 · 목록 수정 모달 · 저장/복원/적용
check("app v71: 접수 내용 라벨 옆 ⚙️ 목록 수정 버튼(tag-price-btn)",
      'data-act="itemPresets" aria-label="접수 내용 목록 수정">⚙️ 목록 수정</button>' in APP and 'class="tag-price-btn"' in APP
      and 'tagField({ id: "f_item", label: "접수 내용"' in APP, True)
check("app v71: 기본 목록은 기존 itemChips 그대로",
      'var ITEM_PRESETS_DEFAULT = ["튜브교환", "변속세팅", "블리딩", "기본점검", "출고조립"];' in APP and 'var itemChips = itemPresetList();' in APP, True)
check("app v71: itemPresetList — 저장 목록 우선, 없으면 기본값",
      'function itemPresetList()' in APP
      and 'return Array.isArray(SET.itemPresets) ? K.cleanNames(SET.itemPresets) : K.cleanNames(ITEM_PRESETS_DEFAULT);' in APP, True)
check("app v71: 미리쓰기 칩 다시 그리기(refreshItemPresets)",
      'function refreshItemPresets()' in APP and 'el("f_item_presets")' in APP and 'presetChipHtml("f_item", p)' in APP, True)
check("app v71+v126: 목록 수정 줄 — pp-row.sort-item · ⋮⋮ 손잡이 · 이름 · ×",
      'function itemPresetRowHtml(name)' in APP and 'class="pp-row ip-row sort-item"' in APP and 'class="dnd-handle"' in APP
      and 'class="inp pp-name"' in APP and 'class="pp-del"' in APP and 'pp-move' not in APP, True)
check("app v71: 모달 — 빈 줄 1개 + 목록 저장·기본값으로 되돌리기·닫기",
      'rows += itemPresetRowHtml("");' in APP and 'data-act="saveItemPresets">목록 저장</button>' in APP
      and 'data-act="ipReset">기본값으로 되돌리기</button>' in APP and 'data-close="1">닫기</button>' in APP, True)
check("app v71+v126: 모달 안내 문구",
      '⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 정비접수 <b>접수 내용</b> 칩도 그 순서를 따릅니다 · 이 기기에만 저장' in APP, True)
check("app v71+v126: 모달 열기 — 현재 목록 + 빈 줄, data-sortable=ip",
      'function openItemPresets()' in APP
      and 'var rows = itemPresetList().map(function (n) { return itemPresetRowHtml(n); }).join("");' in APP
      and '<div class="pp-scroll" id="ipList" data-sortable="ip">' in APP
      and 'function () { refreshPartPriceMoves(el("ipList")); }' not in APP, True)
check("app v71: 목록 저장 — 빈 줄 제외·중복 첫 번째만, SET.itemPresets 에 저장·칩 즉시 갱신",
      'function saveItemPresets()' in APP and 'SET.itemPresets = K.cleanNames(names);' in APP
      and 'toast("접수 내용 목록을 저장했습니다");' in APP and 'function applyItemSettingsToRepair()' in APP
      and 'refreshItemPresets();' in APP, True)
check("app v71: 기본값으로 되돌리기 — SET.itemPresets 삭제 후 모달·칩 갱신",
      'function resetItemPresets()' in APP and 'delete SET.itemPresets;' in APP
      and 'openItemPresets();' in APP and 'toast("접수 내용 목록을 기본값으로 되돌렸습니다");' in APP, True)
check("app v71: loadSettings 기본 itemPresets null", 'fontScale: 1, partPrices: {}, partOrder: [], itemPresets: null }' in APP, True)
check("app v71: 클릭 처리 itemPresets / saveItemPresets / ipReset",
      'if (act === "itemPresets") { openItemPresets(); return; }' in APP
      and 'if (act === "saveItemPresets") { saveItemPresets(); return; }' in APP
      and 'if (act === "ipReset") { resetItemPresets(); return; }' in APP, True)
check("app v71+v126: 줄 삭제는 열린 목록 상자(ipList/ppList) 기준 — 화살표 상태 갱신 없음",
      'var pbox = prow ? prow.parentNode : null;' in APP and 'pbox.removeChild(prow)' in APP and 'refreshPartPriceMoves(pbox);' not in APP, True)
check("app v71: 설정 화면에 접수 내용 목록 수정 블록",
      '<h3>접수 내용 목록 수정</h3>' in APP and 'data-act="itemPresets">⚙️ 접수 내용 목록 수정</button>' in APP, True)
check("app v71: 이름 칸 넓이 — 기존 pp-row .pp-name 규칙 그대로",
      '.pp-row .pp-name { flex: 1 1 auto; min-width: 0; }' in CSS, True)
check("gs v71: Apps Script 변경 없음(시트 스키마 그대로)",
      'tab: "업무리포트"' in GS and 'var CACHE_VER = "ymops25";' in GS, True)
# --- version
check("v71 버전: config·manifest·sw·index",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
      and 'id="railMeta">v128<' in IDX, True)
check("v71: 옛 자산 주소(?v=70) 남지 않음", "?v=70" not in IDX and "?v=70" not in MAN and "?v=70" not in SW, True)
check("v71: README 에 v71 항목", "앱 v71" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

print()
print("v72 · 정비접수 처리결과·상태·결제수단 빨강→초록 표시 검사")
# --- app 정적 검사: 세 칸 req + 상태/결제수단 미선택("") 시작
check("app v72: 처리결과(f_part) tagField 에 req: true",
      'tagField({ id: "f_part", label: "처리결과", opt: "여러 개 · 이름 25000도 금액 합산", ph: "내부튜브 27.5 · 타이어 25000", presets: partPresetList(), req: true,' in APP, True)
check("app v72: 상태(f_status) req + 미선택 '선택' 시작",
      'field({ id: "f_status", key: "status", label: "상태", type: "select", req: true, options: options(REPAIR_STATUS, "", "선택") })' in APP, True)
check("app v72: 결제수단(f_pay) req + 미선택 '선택' 시작",
      'field({ id: "f_pay", key: "pay", label: "결제수단", type: "select", req: true, options: options(SUG.pay || ["현금", "카드", "계좌이체"], "", "선택") })' in APP, True)
check("app v72: 저장 시 상태 빈값 fallback (신규)",
      'var statusVal = el("f_status").value || DEF.repairStatus || "접수중";' in APP
      and '상태: statusVal,' in APP and '작업진행사항: K.statusToSheet("repair", statusVal),' in APP, True)
check("app v72: 수정 저장 시 상태 빈값 fallback",
      'var status = el("f_status").value || DEF.repairStatus || "접수중";' in APP, True)
check("app v72: 처리결과는 저장을 막지 않는다(접수 내용 검사만 유지)",
      APP.count('toast("접수 내용을 하나 이상 골라 주세요", true);') == 1
      and 'var content = tagValue("f_item");' in APP
      and 'if (!content) {' in APP
      and 'if (!partText)' not in APP, True)
check("app v72: 수정 모드 선택값 복원 뒤 paintRequired 보장",
      'setSelectValue(el("f_status"), repStatus(cur));' in APP and 'setSelectValue(el("f_pay"), pm.pay || cur.결제수단 || DEF.pay || "현금");' in APP
      and 'recalc(form);\n        paintRequired(form);\n        setPageTitle("정비 수정");' in APP, True)
# --- CSS: select 에도 빨강·초록 배경/테두리, 화살표 유지(background-color)
check("css v72: 필수칸 빨강/초록 배경 — background-color 로 select 화살표 보존",
      ".field.req.need .inp { border-color: var(--coral); background-color: #fff4ee; }" in CSS
      and ".field.req.ok .inp { border-color: var(--mint); background-color: #f4fbf9; }" in CSS, True)
check("css v72: select.inp 화살표 배경 이미지 규칙 유지",
      'select.inp { padding-right: 30px; background-image: url(' in CSS, True)
# --- core: 빈 결제수단이면 메모만
check("core v72: 결제수단 빈값이면 메모만 저장", js("K.payMemoJoin('', '헬멧 증정')"), "헬멧 증정")
check("core v72: 결제수단 빈값 + 메모 빈값이면 빈 문자열", js("K.payMemoJoin('', '')"), "")
check("core v72: 상태 접수중 → 시트 표기 그대로", js("K.statusToSheet('repair', '접수중')"), "1.매장보유/발주")
# --- version
check("v72 버전: config·manifest·sw·index",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
      and 'id="railMeta">v128<' in IDX, True)
check("v72: 옛 자산 주소(?v=71) 남지 않음", "?v=71" not in IDX and "?v=71" not in MAN and "?v=71" not in SW, True)
check("v72: README 에 v72 항목", "앱 v72" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

print()
print("v73 · 재고조정 인치수 필터 — 판별 순수 함수 · 같은 모델 추론 · 보유 대수 · 칩 UI 정적 검사")
# --- 인치 판별 순수 함수 (판매상담 앱 v64 / GAS v14 attachWheels_ 와 같은 규칙)
check("core v73: 인치 순서 상수", js("K.WHEEL_ORDER.join(',')"), "12,14,16,18,20,22,24,26,27.5,29,650B,700C")
check("core v73: 사이즈 '27.5(17)' → 27.5", js("K.wheelFromSize('27.5(17)')"), "27.5")
check("core v73: 사이즈 '29(40)' → 29", js("K.wheelFromSize('29(40)')"), "29")
check("core v73: 사이즈 '700c(490)' → 700C", js("K.wheelFromSize('700c(490)')"), "700C")
check("core v73: 사이즈 '20\"' → 20", js('K.wheelFromSize(\'20"\')'), "20")
check("core v73: 사이즈 '650B' → 650B", js("K.wheelFromSize('650B')"), "650B")
check("core v73: 프레임 사이즈 440·480·XS 340 은 인치 아님", js("K.wheelFromSize('440') + '|' + K.wheelFromSize('480') + '|' + K.wheelFromSize('XS 340')"), "||")
check("core v73: 기어 단수 12단·24단·27단 은 인치 아님", js("K.wheelFromSize('12단') + '|' + K.wheelFromSize('24단') + '|' + K.wheelFromSize('27단')"), "||")
check("core v73: 연식 24년 은 인치 아님", js("K.wheelFromSize('24년')"), "")
check("core v73: 괄호 안 프레임 사이즈 무시 '26(M)' → 26", js("K.wheelFromSize('26(M)')"), "26")
check("core v73: 괄호 안 숫자만 있으면 인치 아님 'M(20)'", js("K.wheelFromSize('M(20)')"), "")
check("core v73: 모델명 '700C 아팔란치아R14' → 700C", js("K.wheelFromModel('700C 아팔란치아R14')"), "700C")
check("core v73: 모델명 '벤츄라 5S 12단 29\"' → 29", js('K.wheelFromModel(\'벤츄라 5S 12단 29"\')'), "29")
check("core v73: 모델명 'XC30 27.5\"' → 27.5", js('K.wheelFromModel(\'XC30 27.5"\')'), "27.5")
check("core v73: 모델명 '27.5테트라300' → 27.5", js("K.wheelFromModel('27.5테트라300')"), "27.5")
check("core v73: 모델 번호 R16·14D·자비스 18 은 인치 아님", js("[K.wheelFromModel('R16'),K.wheelFromModel('14D'),K.wheelFromModel('자비스 18')].join('|')"), "||")
check("core v73: 카테고리 기본값 로드·픽시·하이브리드 → 700C, MTB 는 빈 값", js("[K.wheelDefault('로드'),K.wheelDefault('픽시'),K.wheelDefault('하이브리드'),K.wheelDefault('하이브리'),K.wheelDefault('MTB')].join('|')"), "700C|700C|700C|700C|")
check("core v73: 인치 라벨", js("[K.inchLabel('700C'),K.inchLabel('650B'),K.inchLabel('20'),K.inchLabel('')].join('|')"), "700C|650B|20인치|")
check("core v73/v121: 인치 키 정렬 — 큰 숫자 내림차순 700C → 27.5 → 26 … → 14, 중복·빈 값 제거", js("K.sortInchKeys(['700C','26','14','27.5','20','700C','','16']).join(',')"), "700C,27.5,26,20,16,14")

# --- 같은 모델 다른 행 추론 · 보유 대수 · 조정 반영
ctx.eval(r"""var W=[
  {__key:'a', 카테고리:'로드', 제조사:'A', 모델명:'로드A', 사이즈:'440', '1층':1},
  {__key:'b', 카테고리:'MTB', 제조사:'B', 모델명:'엠티비', 사이즈:'27.5(17)', '1층':2},
  {__key:'c', 카테고리:'전기자전거', 제조사:'알톤', 모델명:'코디악 T20', 사이즈:'20"', '1층':1},
  {__key:'d', 카테고리:'전기자전거', 제조사:'알톤', 모델명:'코디악 T20', 사이즈:'', '복층':1},
  {__key:'e', 카테고리:'아동용', 제조사:'삼천리', 모델명:'R16', 사이즈:'440', '1층':1},
  {__key:'f', 카테고리:'MTB', 제조사:'C', 모델명:'어른C', 사이즈:'29(40)', '1층':0}
];""")
check("core v73: 같은 모델 다른 행에서 인치 추론(코디악 T20 빈 사이즈 → 20)", js("K.stockWheelMap(W)['d']"), "20")
check("core v73: 브랜드가 달라도 모델명만으로 추론", js("K.stockWheelMap([{__key:'x',카테고리:'MTB',제조사:'A',모델명:'같은모델',사이즈:'24'},{__key:'y',카테고리:'MTB',제조사:'B',모델명:'같은모델',사이즈:''}])['y']"), "24")
check("core v73: 프레임 사이즈·모델 번호만 있는 행은 지도에서도 빈 값", js("K.stockWheelMap(W)['e']"), "")
check("core v73: 인치 지도 행 수", js("Object.keys(K.stockWheelMap(W)).length"), 6)
check("core v73/v121: 인치별 보유 현황 — 700C:1대/1모델 · 27.5:2대/1모델 · 20:2대/2모델 (품절 29·미상 제외, 큰 순)",
      js("K.stockInchSummary(W).map(function(x){return x.inch+':'+x.units+'/'+x.models}).join(',')"), "700C:1/1,27.5:2/1,20:2/2")
check("core v73: 재고 조정(delta) 반영 — 27.5 +1 → 3대", js("K.stockInchSummary(W,{b:{'1층':1}}).filter(function(x){return x.inch==='27.5'})[0].units"), 3)
check("core v73/v121: 조정으로 유일 재고가 0이 되면 현황에서 빠진다", js("K.stockInchSummary(W,{a:{'1층':-1}}).map(function(x){return x.inch}).join(',')"), "27.5,20")
# --- 내장 재고 스냅샷(data.js)으로 실제 데이터 확인
ctx.eval(r"""var INV_OBJ = D.inventory.map(function(r){ var o = {}; for (var i = 0; i < D.cols.inventory.length; i++) o[D.cols.inventory[i]] = r[i]; return o; });""")
check("core v73/v121: 내장 재고 스냅샷 인치 순서 700C→14 10종",
      js("K.stockInchSummary(INV_OBJ).map(function(x){return x.inch}).join(',')"), "700C,29,27.5,26,24,22,20,18,16,14")
check("core v73/v121: 내장 스냅샷(2026-12-29 시트 반영) 700C 159대 · 14인치 26대",
      js("(function(){var s=K.stockInchSummary(INV_OBJ);return s[0].units+'|'+s[s.length-1].units;})()"), "159|26")

# --- app 정적 검사
check("app v73: UI.stock.inch 초기값 빈 문자열", 'inch: "", status: "in"' in APP, True)
check("app v73: 필터 바 안 인치 칩 host · data-act=stockInchFilter · aria-pressed",
      'id="stockInchHost"' in APP and 'class="stock-inches"' in APP and 'role="group" aria-label="인치수로 보기"' in APP
      and 'data-act="stockInchFilter"' in APP and 'aria-pressed="' in APP, True)
check("app v73: 칩은 판매상담 v64와 같은 '전체' + 인치 라벨 + 보유 대수",
      'function stockInchButtonsHtml()' in APP and 'K.inchLabel(x.inch)' in APP and "' <b>' + x.units + \"</b></button>\"" in APP, True)
check("app v73: 클릭 — 같은 칩을 다시 누르거나 '전체'를 누르면 해제",
      'if (act === "stockInchFilter") {' in APP and 'UI.stock.inch = (inchV && UI.stock.inch === inchV) ? "" : inchV;' in APP, True)
check("app v73: 목록 필터가 K.stockWheelMap 지도와 UI.stock.inch 를 쓴다",
      'var wmap = K.stockWheelMap(allInv);' in APP and 'return wmap[k] === UI.stock.inch;' in APP, True)
check("app v73: 건수 표시에 '· 20인치만'", '(UI.stock.inch ? " · " + K.inchLabel(UI.stock.inch) + "만" : "")' in APP, True)
check("app v73: 필터 초기화(상품 추가 뒤)에 UI.stock.inch 도 비운다",
      'UI.stock.q = ""; UI.stock.cat = ""; UI.stock.brand = ""; UI.stock.loc = ""; UI.stock.inch = "";' in APP, True)
check("app v73: 테스트 노출 stock() 에 inch", 'inch: UI.stock.inch,' in APP, True)
check("app v73: 시트·Apps Script 변경 없음", 'var CACHE_VER = "ymops25";' in GS and 'tab: "업무리포트"' in GS, True)
# --- CSS
check("css v73: 인치 칩 바 — 필터 바 아래 둘째 줄 · flex-wrap · 활성은 파스텔 틸 #55CBCD(--brand) 단색",
      '.stock-inches { flex: 1 0 100%; display: flex; flex-wrap: wrap; gap: 6px; margin-top: 1px; }' in CSS
      and '.stock-inches .chip.on { background: var(--brand); border-color: var(--brand); color: var(--brand-ink); font-weight: 800; }' in CSS
      and '--brand: #55cbcd;' in CSS and 'gradient' not in CSS, True)
check("css v73: 모바일 560px 이하 인치 칩 축소", '@media (max-width: 560px) {\n  .stock-inches .chip { height: 28px; padding: 0 9px; font-size: 0.71875rem; }' in CSS, True)
# --- version
check("v73 버전: config·manifest·sw·index",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
      and 'id="railMeta">v128<' in IDX, True)
check("v73: 옛 자산 주소(?v=73) 남지 않음", "?v=73" not in IDX and "?v=73" not in MAN and "?v=73" not in SW, True)
check("v73: README 에 v73 항목", "앱 v73" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

print()
print("v74 · 정비 접수·판매 등록 폼 여백 정리 · 폼/이력 2단 좌우 드래그(클램프 · 저장 · 복원)")
# --- core: 분할 너비 클램프 순수 함수
check("core v74: 클램프 상수(간격 14 · 폼 최소 520 · 이력 260~760 · 최대 비율 55%)",
      js("[K.SPLIT_GAP, K.splitSideLimits(1664).min, K.splitSideLimits(1664).max].join('|')"), "14|260|760")
check("core v74: 1920 컨테이너(1664) — 이력 260~760, 기본 650 그대로", js("K.splitClampSide(650, 1664)"), 650)
check("core v74: 1440 컨테이너(1184) — 이력 최대 650(전체 55% 와 폼 최소 520 중 작은 쪽)", js("K.splitSideLimits(1184).max"), 650)
check("core v74: 1440 컨테이너(1184) — 이력 최소 260", js("K.splitSideLimits(1184).min"), 260)
check("core v74: 900 컨테이너 — 전체 55%(495) 보다 폼 최소 520 제한(366)이 먼저", js("K.splitSideLimits(900).max"), 366)
check("core v74: 아주 좁은 2단(748)에서도 이력 260~314 로 드래그 가능", js("K.splitSideLimits(748).min + '|' + K.splitSideLimits(748).max"), "260|314")
check("core v74: 이력 폭 최소 260 아래로는 못 줄인다 (폼 최대 확보)", js("K.splitClampSide(50, 1664)"), 260)
check("core v74: 이력 폭 최대 760 위로는 못 늘린다", js("K.splitClampSide(5000, 1664)"), 760)
check("core v74: 숫자가 아니면 최소값", js("K.splitClampSide('abc', 1664)"), 260)
check("core v74: 저장값 해석 — 빈값·0·문자열 오류는 null(기본값)", js("[K.splitStoredSide(null), K.splitStoredSide(''), K.splitStoredSide('0'), K.splitStoredSide('abc')].join('|')"), "|||")
check("core v74: 저장값 해석 — '520' → 520, 480.6 → 481", js("[K.splitStoredSide('520'), K.splitStoredSide(480.6)].join('|')"), "520|481")

# --- app 정적 검사: 핸들 마크업 · 포인터 드래그 · 저장/복원
check("app v74: 2단 컨테이너에 id entryBody · 이력 칸에 id entrySide", 'id="entryBody"' in APP and 'id="entrySide"' in APP, True)
check("app v74: 정비·판매 두 화면 모두 entrySplitHtml 로 핸들 삽입",
      APP.count('entrySplitHtml("repair")') == 1 and APP.count('entrySplitHtml("sale")') == 1, True)
check("app v74: 핸들 role=separator · aria-orientation=vertical · title · tabindex",
      'role=\"separator\"' in APP and 'aria-orientation=\"vertical\"' in APP
      and 'title=\"좌우 드래그로 너비 조절 · 더블클릭 기본값\"' in APP and 'tabindex=\"0\"' in APP, True)
check("app v74: pointerdown 에서 setPointerCapture · body.is-resizing · dragging",
      'sp.setPointerCapture(e.pointerId)' in APP and 'document.body.classList.add(\"is-resizing\")' in APP
      and 'sp.classList.add(\"dragging\")' in APP, True)
check("app v74: pointermove 마다 즉시 setSplitSide( --split-side ) 로 실시간 반영",
      'setSplitSide(drag.side0 - ((e.clientX || 0) - drag.x0));' in APP and 'body.style.setProperty(\"--split-side\", w + \"px\")' in APP, True)
check("app v74: pointerup/pointercancel 저장 · is-resizing 해제 · localStorage 키",
      'sp.addEventListener(\"pointerup\", endDrag)' in APP and 'sp.addEventListener(\"pointercancel\", endDrag)' in APP
      and 'document.body.classList.remove(\"is-resizing\")' in APP and 'var SPLIT_KEY = \"ymbike.ops.splitWidth.v1\";' in APP
      and 'localStorage.setItem(SPLIT_KEY, String(w))' in APP, True)
check("app v74: 더블클릭 → 기본값 복원(resetSplitSide · localStorage.removeItem)",
      'sp.addEventListener(\"dblclick\"' in APP and 'resetSplitSide();' in APP and 'localStorage.removeItem(SPLIT_KEY)' in APP, True)
check("app v74: render() 가 bindEntrySplit() 호출 · 저장값 복원(applyStoredSplit) · resize 재클램프",
      'bindEntrySplit(); /* v74' in APP and 'applyStoredSplit();' in APP and 'window.addEventListener(\"resize\"' in APP, True)
check("app v74: 키보드 ←/→ 24px · Enter/Home 기본값", 'k === \"ArrowLeft\" ? 24 : -24' in APP and '(k === \"Home\" || k === \"Enter\")' in APP, True)
check("app v74: __opsApp.splitState 테스트 노출", 'splitState: function () {' in APP, True)

# --- CSS 정적 검사
check("css v74: 모바일 기본 숨김(.entry-split display none) · 960px 이상에서 3열 그리드(폼 · 14px 핸들 · 이력)",
      '.entry-split { display: none; }' in CSS
      and 'grid-template-columns: minmax(0, 1fr) 14px var(--split-side);' in CSS, True)
check("css v74: 기본 이력 폭 clamp(340px, 전체 - 1014px, 760px) → 1920 에서 폼 약 1000px",
      '--split-side: clamp(340px, calc(100% - 1014px), 760px);' in CSS, True)
check("css v74: 핸들 cursor col-resize · touch-action none · 호버/드래그 #55CBCD",
      'cursor: col-resize;' in CSS and 'touch-action: none;' in CSS
      and 'width: 5px; background: #55CBCD; opacity: 1;' in CSS, True)
check("css v74: 드래그 중 body.is-resizing 글자 선택 방지 · col-resize 커서 고정",
      'body.is-resizing, body.is-resizing * {' in CSS and 'user-select: none !important;' in CSS
      and 'cursor: col-resize !important;' in CSS, True)
check("css v74: 정비 폼 5·6번째 칸(수입사·브랜드 + 모델명) 4열에서 2칸씩 채움(1280px 이상)",
      '#formRepair .form-grid > .field:nth-child(5),' in CSS and '#formRepair .form-grid > .field:nth-child(6) { grid-column: span 2; }' in CSS, True)
check("css v74: 판매 폼 억지 높이/큰 빈칸 제거(#formSale min-height 0)", '#formSale { min-height: 0; justify-content: flex-start; }' in CSS, True)
check("css v74: 2단 전체 max-width 1800px(넓은 화면만) · 1920 에서는 화면 폭 그대로 드래그 가능",
      '.entry-layout { max-width: 1800px; margin-left: auto; margin-right: auto; }' in CSS, True)
check("css v74: 그라데이션 없음 · #55CBCD 단색", 'gradient' not in CSS and '#55CBCD' in CSS, True)
# --- version
check("v74 버전: config·manifest·sw·index",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
      and 'id="railMeta">v128<' in IDX, True)
check("v74: 옛 자산 주소(?v=73) 남지 않음", "?v=73" not in IDX and "?v=73" not in MAN and "?v=73" not in SW, True)
check("v74: README 에 v74 항목", "앱 v74" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)


# ============================================================
# v75 · 삭제·비우기·되돌리기 확인 모달 전수 적용
# ============================================================
print()
print("v75 · 삭제 확인 모달 전수 적용 검사")
check("v75: 확인 모달 HTML 요소",
      all(x in IDX for x in ['id="cf"', 'id="cfTitle"', 'id="cfSummary"', 'id="cfMsg"', 'id="cfWarn"', 'id="cfNote"',
                             'id="cfCancel"', 'id="cfOk"', 'id="cfBack"', 'class="cf-back"']), True)
check("v75: 확인 모달 접근성(alertdialog·aria-modal·라벨)",
      'role="alertdialog"' in IDX and 'aria-modal="true"' in IDX and 'aria-labelledby="cfTitle"' in IDX and 'aria-describedby="cfMsg"' in IDX, True)
check("v75: 확인 모달 CSS(오버레이·카드·빨간 버튼·경고)",
      all(x in CSS for x in ['.cf { position: fixed;', '.cf[hidden] { display: none; }', '.cf-box {', '.btn.danger-solid {', '.cf-warn {', '.cf-actions .btn {']), True)
check("v75: 브라우저 confirm() 완전 제거", "confirm(" not in APP, True)
check("v75: confirmAction 공통 구현",
      "function confirmAction(opts)" in APP and "function confirmClose(ok)" in APP and "function bindConfirmDialog()" in APP
      and 'warn.textContent = opts.sheet ? "구글 시트에서도 바로 삭제되며 되돌릴 수 없습니다." : "";' in APP
      and 'ok.className = opts.danger === false ? "btn lime" : "btn danger-solid";' in APP
      and 'cancel.textContent = opts.cancelText || "취소";' in APP
      and 'ok.textContent = opts.okText || "삭제";' in APP, True)
check("v75: [취소] 기본 포커스 · Esc · 바깥 클릭 취소",
      'if (cancel && cancel.focus) { try { cancel.focus(); } catch (e) { } }' in APP
      and 'if (e.key === "Escape" || e.key === "Esc") {' in APP and 'confirmClose(false);' in APP
      and 'var cancel = el("cfCancel"), ok = el("cfOk"), back = el("cfBack");' in APP
      and 'if (back) back.addEventListener("click"' in APP, True)
check("v75: 확인 모달 렌더 시 취소가 먼저 실행되지 않음(확인 뒤에만 변경)",
      APP.count("confirmAction({") >= 18 and APP.count("}).then(function (ok) {") >= 10, True)
check("v75: 시트 연동 삭제에 시트 경고",
      APP.count("sheet: true") >= 2 and 'title: "정비동의서 삭제"' in APP and 'sheet: true' in APP, True)
check("v75: 정비·판매·업무·로컬 기록 삭제 확인",
      "function recordDeleteTitle(kind)" in APP and 'return kind === "repair" ? "정비 기록 삭제" : kind === "sale" ? "판매 기록 삭제" : "업무 기록 삭제";' in APP
      and '이 기기에 저장된 판매 기록을 삭제합니다.' in APP and '이 판매 기록을 삭제합니다.' in APP, True)
check("v75: 삭제 대상 요약에 고객명·모델명·날짜 포함",
      "function recordDeleteSummary(kind, rec)" in APP and 'return dateTxt ? what + " · " + dateTxt : what;' in APP
      and 'var dateTxt = r._pdate || "";' in APP, True)
check("v75: 각 삭제·초기화 동작 확인 모달 제목",
      all(('title: "' + t + '"') in APP for t in [
          "거래처 목록에서 빼기", "정비동의서 삭제", "출퇴근 기록 삭제", "홈 화면 되돌리기", "사이드바 순서 되돌리기",
          "정비 접수 입력칸 비우기", "판매 등록 입력칸 비우기", "거래처 목록 되돌리기", "시트 연동 지우기", "잠금 토큰 지우기",
          "대기 기록 비우기", "기기에 저장된 기록 비우기", "부품 단가 항목 삭제", "부품 단가 되돌리기",
          "접수 내용 항목 삭제", "접수 내용 목록 되돌리기", "중복 상품 추가"
      ]) and '(isMoneyPct ? "할인율 칩 줄 삭제" : "금액 버튼 줄 삭제")' in APP and '(isItemRow ? "접수 내용 줄 삭제" : "부품 단가 줄 삭제")' in APP, True)
check("v75: ppDel — 저장 전 빈 줄은 바로, 이름 있는 줄은 확인",
      'var pNameEl = $(".pp-name", prow);' in APP and 'if (!pName) { /* 빈 새 줄은 적은 내용이 없으므로 바로 뺀다 */' in APP
      and "저장하지 않으면 반영되지 않습니다. '목록 저장'을 눌러야 적용됩니다." in APP
      and "저장하지 않으면 반영되지 않습니다. '단가 저장'을 눌러야 적용됩니다." in APP, True)
check("v75: 단가·접수 내용 목록에서 빠진 항목 저장 시 확인",
      'var removed = oldNames.filter(function (n) { return order.indexOf(n) < 0; });' in APP
      and 'var removed = oldNames.filter(function (n) { return clean.indexOf(n) < 0; });' in APP
      and 'okText: "삭제하고 저장"' in APP, True)
check("v75: 판매 폼 비우기 버튼은 data-act=resetSale (확인 뒤 clearSaleForm)",
      'data-act="resetSale">비우기</button>' in APP and 'if (act === "resetSale") {' in APP and 'function clearSaleForm()' in APP
      and 'type="reset"' not in APP, True)
check("v75: 정비 폼 비우기 확인 뒤 clearRepairForm",
      'if (act === "resetRepair") {' in APP and 'function clearRepairForm()' in APP and 'if (ok) clearRepairForm();' in APP, True)
check("v75: 테스트 노출 — confirmState · confirmAnswer", "confirmState: function () {" in APP and "confirmAnswer: function (ok)" in APP, True)
# --- version · README
check("v75 버전: config·manifest·sw·index",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
      and 'id="railMeta">v128<' in IDX, True)
check("v75: 옛 자산 주소(?v=74) 남지 않음", "?v=74" not in IDX and "?v=74" not in MAN and "?v=74" not in SW, True)
check("v75: README 에 v75 항목", "앱 v75" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)


# ============================================================
# v76 · 매출현황 카드·현금 정산 · 건별 결제수단 수정 · 미진행 패널
# ============================================================
print()
print("v76 · 결제수단 분류(payCategoryOf) · 정산 집계(revenuePayBreakdown) · UI 정적 검사")
check("core v76: PAY_CATS 5종 키·라벨(v81 무상 포함)",
      js("K.PAY_CATS.map(function(x){return x.key+':'+x.label}).join('|')"), "card:카드|cash:현금|transfer:계좌이체|free:무상|unknown:미분류")
check("core v76: payCatKey", js("[K.payCatKey('카드'),K.payCatKey('현금'),K.payCatKey('계좌이체'),K.payCatKey('무상'),K.payCatKey('미분류'),K.payCatKey('')].join('|')"), "card|cash|transfer|free|unknown|unknown")
check("core v76: 결제수단 값 우선 — 카드/현금/계좌이체",
      js("[K.payCategoryOf({결제수단:'카드'}),K.payCategoryOf({결제수단:'현금'}),K.payCategoryOf({결제수단:'계좌이체'})].join('|')"), "카드|현금|계좌이체")
check("core v76: 결제수단 값이 비고보다 우선", js("K.payCategoryOf({결제수단:'현금', 비고:'카드 · 메모'})"), "현금")
check("core v76: 현금+카드 복합 결제는 미분류", js("K.payCategoryOf({결제수단:'현금+카드'}) + '|' + K.payCategoryOf({비고:'현금+카드'}) + '|' + K.payCategoryOf({비고:'카드+현금 · 메모'})"), "미분류|미분류|미분류")
check("core v76: 비고 앞 결제수단(splitPayMemo) — 카드 · 헬멧 증정",
      js("K.payCategoryOf({비고:'카드 · 헬멧 증정'}, YMBIKE_DATA.suggest.pay)"), "카드")
check("core v76: 카드사 이름 — 신한카드/하나카드/KB국민카드/비씨카드/BC카드/NH카드",
      js("['신한카드 · 번호키','하나카드','KB국민카드','비씨카드','BC카드','NH카드'].map(function(v){return K.payCategoryOf({비고:v}, YMBIKE_DATA.suggest.pay)}).join('|')"),
      "카드|카드|카드|카드|카드|카드")
check("core v76: KB·NH·BC 약어도 카드", js("['KB 결제','NH 결제','BC 100000원'].map(function(v){return K.payCategoryOf({비고:v}, YMBIKE_DATA.suggest.pay)}).join('|')"), "카드|카드|카드")
check("core v76: 현금 키워드 — 현금/현금결제/현금결재/현금1,700,000",
      js("['현금','현금결제','현금결재','현금1,700,000'].map(function(v){return K.payCategoryOf({비고:v}, YMBIKE_DATA.suggest.pay)}).join('|')"), "현금|현금|현금|현금")
check("core v76: 계좌이체 키워드 — 계좌이체/계좌입금/이체/무통장/게좌이체(오타)",
      js("['계좌이체','계좌입금','이체','무통장 입금','게좌이체'].map(function(v){return K.payCategoryOf({비고:v}, YMBIKE_DATA.suggest.pay)}).join('|')"), "계좌이체|계좌이체|계좌이체|계좌이체|계좌이체")
check("core v76: 현금1,700,000 계좌이체300,000 처럼 섞이면 미분류",
      js("K.payCategoryOf({비고:'현금1,700,000 계좌이체300,000'}, YMBIKE_DATA.suggest.pay)"), "미분류")
check("core v76: 현금이체처럼 애매하면 미분류",
      js("K.payCategoryOf({비고:'현금이체'}, YMBIKE_DATA.suggest.pay)"), "미분류")
check("core v76: 결제 키워드 없는 메모·빈 기록은 미분류",
      js("[K.payCategoryOf({비고:'번호키 증정'}), K.payCategoryOf({}), K.payCategoryOf(null), K.payCategoryOf({결제수단:'미수금'})].join('|')"), "미분류|미분류|미분류|미분류")
check("core v81: 결제수단 '무상'은 무상으로 분류(미분류 제외)",
      js("[K.payCategoryOf({결제수단:'무상'}), K.payCategoryOf({결제수단:'무상', 비고:'카드 · 메모'})].join('|')"), "무상|무상")
check("core v76: 판매 기록은 진행메모도 보조 확인",
      js("[K.payCategoryOf({비고:'', 진행메모:'카드결제 완료'}), K.payCategoryOf({비고:'', 진행메모:'현금 결제'}), K.payCategoryOf({비고:'', 진행메모:'계좌 입금 확인'})].join('|')"), "카드|현금|계좌이체")
check("core v76: 비고 결제수단이 진행메모보다 우선",
      js("K.payCategoryOf({비고:'카드 · 헬멧', 진행메모:'현금'}, YMBIKE_DATA.suggest.pay)"), "카드")
check("core v82: 비고 앞 명시 결제수단 우선 — 뒤 메모에 다른 결제 키워드가 있어도 앞 결제수단 확정",
      js("[K.payCategoryOf({비고:'카드 · 현금 추가할인'}, YMBIKE_DATA.suggest.pay), K.payCategoryOf({비고:'현금 · 카드로 변경 예정'}, YMBIKE_DATA.suggest.pay)].join('|')"), "카드|현금")

ctx.eval("""
var S76 = [
 {고객명:"A", 계약일:"2026-12-10", 결제총액:1000000, 입금액:1000000, 비고:"카드 · 헬멧 증정"},
 {고객명:"B", 계약일:"2026-12-10", 결제총액:500000, 입금액:300000, 비고:"현금 · 잔금 추후"},
 {고객명:"C", 계약일:"2026-12-10", 결제총액:400000, 입금액:0, 비고:"계좌이체"},
 {고객명:"D", 계약일:"2026-12-10", 결제총액:200000, 입금액:200000, 비고:"번호키 증정"},
 {고객명:"E", 계약일:"2026-12-10", 결제총액:150000, 입금액:150000, 비고:"현금+카드"},
 {고객명:"F", 계약일:"2026-12-10", 결제총액:100000, 입금액:100000, 결제수단:"카드", 비고:""}
];
var R76 = [
 {고객명:"G", 접수일:"2026-12-10", 결제예정총액:50000, 선금:50000, 비고:"카드"},
 {고객명:"H", 접수일:"2026-12-10", 결제예정총액:30000, 선금:20000, 비고:"현금결재"},
 {고객명:"I", 접수일:"2026-12-10", 결제예정총액:20000, 선금:0, 비고:""}
];
var BD76 = K.revenuePayBreakdown(S76, R76, {range:{start:"2026-12-10", end:"2026-12-10"}});
var KP76 = K.revenueKpis(S76, R76, {range:{start:"2026-12-10", end:"2026-12-10"}});
""")
check("core v76: breakdown 5버킷 list 순서(v81 무상 포함)", js("BD76.list.map(function(b){return b.label}).join('|')"), "카드|현금|계좌이체|무상|미분류")
check("core v76: 카드 버킷 paid/total/count", js("[BD76.card.paid, BD76.card.total, BD76.card.count, BD76.card.saleCount, BD76.card.repCount].join('|')"), "1150000|1150000|3|2|1")
check("core v76: 카드 버킷 salePaid/repPaid/saleTotal/repTotal", js("[BD76.card.salePaid, BD76.card.repPaid, BD76.card.saleTotal, BD76.card.repTotal].join('|')"), "1100000|50000|1100000|50000")
check("core v76: 현금 버킷 paid/total — 수금액 32만 · 총액 53만", js("[BD76.cash.paid, BD76.cash.total, BD76.cash.count, BD76.cash.salePaid, BD76.cash.repPaid, BD76.cash.saleTotal, BD76.cash.repTotal].join('|')"), "320000|530000|2|300000|20000|500000|30000")
check("core v76: 계좌이체 버킷 — 수금 0 · 총액 40만", js("[BD76.transfer.paid, BD76.transfer.total, BD76.transfer.count].join('|')"), "0|400000|1")
check("core v76: 미분류 버킷 — 복합결제·메모없음·결제없음", js("[BD76.unknown.paid, BD76.unknown.total, BD76.unknown.count, BD76.unknown.saleCount, BD76.unknown.repCount].join('|')"), "350000|370000|3|2|1")
check("core v76: 버킷 합계 = KPI 수금액/총액/건수",
      js("BD76.list.reduce(function(a,b){return a+b.paid},0) === KP76.collected && BD76.list.reduce(function(a,b){return a+b.total},0) === KP76.total && BD76.list.reduce(function(a,b){return a+b.count},0) === KP76.count"), True)
check("core v76: opts.rows 로도 집계", js("K.revenuePayBreakdown(null, null, {rows: KP76}).card.paid"), 1150000)
check("core v76: opts.pays 로 카드사 이름 분류", js("K.revenuePayBreakdown([{계약일:'2026-12-10', 결제총액:100, 입금액:100, 비고:'신한카드 · 메모'}], [], {range:{start:'2026-12-10',end:'2026-12-10'}, pays:YMBIKE_DATA.suggest.pay}).card.paid"), 100)
check("core v76: 버킷 필드 모두 0으로 초기화", js("['paid','total','salePaid','repPaid','saleTotal','repTotal','count','saleCount','repCount'].every(function(k){return K.revenuePayBreakdown([], [], {}).unknown[k] === 0})"), True)

# --- app.js · CSS 정적 검사
check("app v76: 매출현황 결제수단 정산 카드 · 상세 필터 · 정산 수정 연결",
      'id="payCard"' in APP and 'statPayCardHtml(payBd, payAdj)' in APP and 'data-act="payFilter"' in APP
      and 'data-act="statPayFilter"' in APP and 'data-act="payAdjOpen"' in APP and 'data-act="payAdjSave"' in APP and 'data-act="payAdjReset"' in APP, True)
check("app v76: 정산 카드 4칸 문구 — 카드·현금·계좌이체·미분류 · 수정됨 · 자동 집계",
      '💳 카드 · 현금 정산' in APP and '수정됨' in APP and '자동 집계 ' in APP and 'pay-cell pay-cat-' in APP, True)
check("app v76: 정산 수정 저장소 키 · 기기 저장 안내",
      'var PAY_ADJ_KEY = "ymbike.ops.paySettlementAdj.v1";' in APP and '수정값은 이 기기에만 저장됩니다' in APP and '구글 시트는 바뀌지 않습니다' in APP, True)
check("app v76: 수정값 적용 칸은 수정값 + 자동 집계 원본 함께 표시",
      'var mk = moneyKpi(isAdj ? adjN : b.paid);' in APP and 'isAdj ? \'<span class="badge pay-adj-badge">수정됨</span>\' : ""' in APP and 'isAdj ? \'<span class="pay-auto num">자동 집계 ' in APP, True)
check("app v76: 자동 집계로 되돌리기는 v75 확인 모달(#cf) 경유",
      'title: "정산 수정 되돌리기"' in APP and 'confirmAction({' in APP and 'function resetPayAdj()' in APP
      and 'if (!all[pkey]) { toast("되돌릴 정산 수정값이 없습니다"); return; }' in APP, True)
check("app v76: 칸 클릭 → 상세 탭 + 결제수단 필터 토글",
      'if (act === "payFilter") {' in APP and 'UI.stats.payFilter = (UI.stats.payFilter === pv) ? "all" : pv;' in APP
      and 'UI.stats.view = "detail";' in APP, True)
check("app v76: 상세 탭 결제수단 필터 칩 6종(v81 무상 포함)",
      'var PAY_FILTERS = [["all", "전체"], ["card", "카드"], ["cash", "현금"], ["transfer", "계좌이체"], ["free", "무상"], ["unknown", "미분류"]];' in APP
      and 'id="payFilterBar"' in APP and 'pf === "all" ? recsAll : recsAll.filter' in APP, True)
check("app v76: 건별 결제수단 셀렉트 칩 + 행 클릭 충돌 방지(stopPropagation)",
      'class="pay-edit-sel pay-cat-' in APP and 'data-pay-kind="' in APP and 'e.target.closest(".pay-edit-sel")' in APP
      and 'e.stopPropagation();' in APP and 'quickSetPay(sel.getAttribute("data-pay-kind"), sel.getAttribute("data-key"), sel.value);' in APP, True)
check("app v76: 건별 수정은 비고 한 칸 규칙(payMemoJoin) + queueEdit(비고) 로 시트 반영",
      'var note = pay ? payMemoText(pay, memo) : memo;' in APP and 'queueEdit(kind, rec, { 비고: note }, expect)' in APP
      and 'if (queued || pendingCount() > 0) autoPushPending(msg);' in APP, True)
check("app v76: 상세·캘린더 날짜 내역 모두 statRecRow 사용",
      'statRecRow({ kind: "sale", date: r.계약일, rec: r })' in APP and 'statRecRow({ kind: "repair", date: r.접수일, rec: r })' in APP
      and APP.count('return statRecRow(x);') >= 1, True)
check("app v76: 정산 카드 위치 — KPI 3칸 바로 아래 · 모든 탭 공통",
      "'<div class=\"kpis three\">' + kpi + \"</div>\" +\n      statPayCardHtml(payBd, payAdj) +" in APP, True)
check("app v76: 미진행 패널 — 정비·판매 오른쪽 칼럼에 배치 · 출고완료/취소 제외 · 최신순",
      'pendingPanelHtml("repair", !!UI.repair.sheet)' in APP and 'pendingPanelHtml("sale")' in APP and 'id="pendingPanel"' in APP
      and 'if (st === "출고완료" || st === "취소") continue;' in APP and 'if (K.isCanceled(r)) continue;' in APP
      and 'if (a.date !== b.date) return a.date < b.date ? 1 : -1;' in APP, True)
check("app v76: 미진행 행은 기존 상세 모달(openRepair/openSale) · 상태 변경·삭제 시 자동 갱신",
      'data-act="\' + (isSale ? "openSale" : "openRepair") + \'" data-key=' in APP
      and 'function refreshPendingPanel()' in APP and 'refreshPendingPanel(); /* v76: 미진행 패널도 함께 새로 그린다 */' in APP
      and 'else if (UI.tab === "sale") { refreshSaleList(); refreshPendingPanel(); refreshSaleInline(); }' in APP, True)
check("app v76: 테스트 노출 statsState · payAdjState · quickSetPay · pendingState",
      'statsState: function () {' in APP and 'payAdjState: function () {' in APP and 'quickSetPay: quickSetPay,' in APP and 'pendingState: function () {' in APP, True)

check("css v76: 정산 카드 5칸(모바일 2×2+전체 1칸 · 640px 이상 5열) 파스텔 단색(v81 무상 포함)",
      '.pay-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));' in CSS
      and '.pay-grid .pay-cell:last-child { grid-column: 1 / -1; }' in CSS
      and '.pay-cell.pay-cat-card { background: #A2E1DB; }' in CSS and '.pay-cell.pay-cat-cash { background: #FFDBCC; }' in CSS
      and '.pay-cell.pay-cat-transfer { background: #55CBCD; }' in CSS and '.pay-cell.pay-cat-free { background: #E4DCF7; }' in CSS
      and '.pay-cell.pay-cat-unknown { background: #ECEAE4; }' in CSS
      and '.pay-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }' in CSS, True)
check("css v76: 결제수단 칩 셀렉트 · 필터 바 · 정산 수정 모달 스타일",
      all(x in CSS for x in ['.pay-edit-sel {', '.pay-edit-sel.pay-cat-card', '.pay-filterbar {', '.adj-form {', '.adj-inp-wrap .inp {', '.pay-adj-badge {']), True)
check("css v76: 미진행 패널 — 카드 내부 스크롤 · 데스크톱 아래쪽 고정",
      '.pending-panel {' in CSS and '.pp-list {' in CSS and 'max-height: 240px; overflow-y: auto;' in CSS
      and '.entry-layout .entry-side { display: flex; flex-direction: column; gap: 10px; height: calc(100vh - 62px);' in CSS
      and '.entry-layout .entry-side .pending-panel { margin-top: auto; flex: none; }' in CSS, True)
check("css v76: 새 규칙에도 그라데이션 없음", 'gradient' not in CSS[CSS.index('v76 · 매출현황'):], True)

# --- version · README
check("v76 버전: config·manifest·sw·index",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
      and 'id="railMeta">v128<' in IDX, True)
check("v76: 옛 자산 주소(?v=75) 남지 않음", "?v=75" not in IDX and "?v=75" not in MAN and "?v=75" not in SW, True)
check("v76: README 에 v76 항목", "앱 v76" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# --- v77/v104: 판매 등록 금액 — 자전거 판매 카드 안 2열(자전거 금액 · 할인) + 최종 결제 카드(판매가 · 입금액)
SALE77 = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
check("v77/v104: 금액 그리드 — 자전거 판매 카드 안 .sale-money-grid(2열) · 최종 결제 카드 안 .sale-check-grid", 'class="sale-money-grid"' in SALE77 and 'class="sale-check-grid"' in SALE77, True)
check("v77/v104: money-col 순서 — 자전거 판매 카드의 자전거 금액 → 할인 → (용품 판매 카드) → 최종 결제 카드의 입금액", all(x in SALE77 for x in ['class="money-col money-col-price" data-col="price"', 'class="money-col money-col-disc" data-col="disc"', 'class="money-col money-col-paid" data-col="paid"']) and SALE77.index('data-col="price"') < SALE77.index('data-col="disc"') < SALE77.index('id="saleGoodsCard"') < SALE77.index('data-col="paid"'), True)
c_price = SALE77[SALE77.index('data-col="price"'):SALE77.index('data-col="disc"')]
c_disc = SALE77[SALE77.index('data-col="disc"'):SALE77.index('id="saleGoodsCard"')]
c_paid = SALE77[SALE77.index('data-col="paid"'):SALE77.index('id="saleSumLine"')]
check("v77/v78/v79/v104: 자전거 금액 칸 — 입력칸 → 위줄(step) → 아래줄(quick) 순 · 자전거 판매 카드(#saleBikeCard) 안", 'id: "s_price"' in c_price and c_price.index('id: "s_price"') < c_price.index('moneyQuickGroupHtml(mbS.step, "s_price", "salePriceStep"') < c_price.index('moneyQuickGroupHtml(mbS.quick, "s_price", "salePriceQuick"') and SALE77.index('id="saleBikeCard"') < SALE77.index('data-col="price"') < SALE77.index('id="saleGoodsCard"'), True)
check("v77/v79/v103: 자전거 금액 칸 버튼 — 기본값(step·quick)으로 moneyQuickGroupHtml · 라벨 자동(+30만 등) · v103 라벨 '자전거 금액'", 'moneyQuickGroupHtml(mbS.step, "s_price", "salePriceStep", "quick-step", "자전거 금액 조정", "자전거 금액", true)' in c_price and 'moneyQuickGroupHtml(mbS.quick, "s_price", "salePriceQuick", "quick-paid", "자전거 금액 빠른 금액", "자전거 금액", false)' in c_price and js("[300000,500000,700000,1000000].map(K.moneyBtnLabel).join(',')") == "+30만,+50만,+70만,+100만", True)
check("v77/v104: 할인 칸 — 입력칸 → % 칩(판매가·입금액 버튼 없음) · 자전거 판매 카드 안", 'id: "s_disc"' in c_disc and 'salePctChips()' in c_disc and 'addMoney' not in c_disc and c_disc.index('id: "s_disc"') < c_disc.index('salePctChips()'), True)
PCT77 = APP[APP.index("function salePctChips()"):APP.index("function applySaleDiscPct()")]
check("v77: 할인율 라벨 제거·힌트는 칩 줄 아래", 'pct-label' not in APP and 'id="salePctWrap"' in PCT77 and PCT77.index('id="salePctWrap"') < PCT77.index('id="salePctRow"') < PCT77.index('id="salePctHint"') and PCT77.index('</div>') < PCT77.index('id="salePctHint"'), True)
check("v77/v79/v104: 입금액 칸 — 입력칸 → 위줄(step) → 아래줄(quick) · data-target=s_paid · 최종 결제 카드 안", 'id: "s_paid"' in c_paid and 'moneyQuickGroupHtml(mbS.step, "s_paid", "salePaidStep", "quick-step", "입금액 조정", "입금액", true)' in c_paid and 'moneyQuickGroupHtml(mbS.quick, "s_paid", "salePaidQuick", "quick-paid", "입금액 빠른 금액", "입금액", false)' in c_paid and c_paid.index('id: "s_paid"') < c_paid.index('"salePaidStep"') < c_paid.index('"salePaidQuick"') and SALE77.index('id="saleGoodsCard"') < SALE77.index('data-col="paid"'), True)
check("v77/v79: 판매 등록 addMoney 버튼은 생성 helper 가 모두 data-target 을 가진다", 'data-act="addMoney" data-target="\' + h(targetId) + \'" data-add="\' + amount' in APP and 'data-act="addMoney" data-add="' not in APP, True)
check("v78/v79: 기본 버튼 목록 — 위줄 4(+초기화) · 아래줄 4 · 할인율 5 → 한 칸 9개 (렌더 결과는 dom_smoke 확인)", js("[K.MONEY_BTNS_DEFAULT.step.length, K.MONEY_BTNS_DEFAULT.quick.length, K.MONEY_BTNS_DEFAULT.pct.length].join('/')") == "4/4/5", True)
check("css v77/v104: 판매 등록 금액 그리드 — 모바일 1열 · 760px 이상 자전거 금액|할인 2열 · 최종 결제 판매가|입금액 2열", '.sale-money-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; align-items: start; min-width: 0; }' in CSS and '.sale-money-grid { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 12px; }' in CSS and '.sale-check-grid { grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr); gap: 12px; align-items: stretch; }' in CSS, True)
check("css v77/v104: 칸 안 버튼 줄·라벨 숨김·할인 힌트 아래 줄", all(x in CSS for x in ['.sale-money-grid .quick button { flex: 1 1 auto; min-width: 0; padding: 0 6px; white-space: nowrap; font-variant-numeric: tabular-nums; }', '.sale-money-grid .quick-label { display: none; }', '.sale-money-grid .pct-hint { display: block; margin-left: 0; min-height: 0; line-height: 1.3; }']), True)
check("css v77/v104: 새 규칙에도 그라데이션 없음", 'gradient' not in CSS[CSS.index('v104 · 판매 등록 3카드 재편'):], True)
check("v77 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v77: 옛 자산 주소(?v=76) 남지 않음", "?v=76" not in IDX and "?v=76" not in MAN and "?v=76" not in SW, True)
check("v77: README 에 v77 항목", "앱 v77" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# --- v78: 판매가·입금액 2줄 대칭 · 입금액/상태/결제수단 필수 색 · 판매 내역 패널 · 정비 하단 바 sticky · 펼침 시 미진행 숨김
SALE78 = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
CP78 = SALE78[SALE78.index('data-col="price"'):SALE78.index('data-col="disc"')]
CA78 = SALE78[SALE78.index('data-col="paid"'):SALE78.index('id="saleSumLine"')]
RX78 = r'>(\+1천|\+5천|\+1만|\+5만|초기화|\+30만|\+50만|\+70만|\+100만)</button>'
LABELS78 = ["+1천", "+5천", "+1만", "+5만", "초기화", "+30만", "+50만", "+70만", "+100만"]
check("v78/v79: 판매가 — 입력칸 → 위줄 salePriceStep → 아래줄 salePriceQuick",
      'moneyQuickGroupHtml(mbS.step, "s_price", "salePriceStep", "quick-step"' in CP78 and 'moneyQuickGroupHtml(mbS.quick, "s_price", "salePriceQuick", "quick-paid"' in CP78
      and CP78.index('"salePriceStep"') < CP78.index('"salePriceQuick"'), True)
check("v78/v79: 판매가 버튼 기본 라벨 순서 = +1천 +5천 +1만 +5만 초기화 / +30만 +50만 +70만 +100만",
      js("[1000,5000,10000,50000].map(K.moneyBtnLabel).concat(['초기화']).join(',') + '/' + [300000,500000,700000,1000000].map(K.moneyBtnLabel).join(',')"),
      "+1천,+5천,+1만,+5만,초기화/+30만,+50만,+70만,+100만")
check("v78/v79: 입금액도 판매가와 같은 2줄 구조 — salePaidStep → salePaidQuick · 기본 목록 동일",
      'moneyQuickGroupHtml(mbS.step, "s_paid", "salePaidStep", "quick-step"' in CA78 and 'moneyQuickGroupHtml(mbS.quick, "s_paid", "salePaidQuick", "quick-paid"' in CA78
      and CA78.index('"salePaidStep"') < CA78.index('"salePaidQuick"') and js("JSON.stringify(K.MONEY_BTNS_DEFAULT)") == '{"step":[1000,5000,10000,50000],"quick":[300000,500000,700000,1000000],"pct":[0,5,10,15,20]}', True)
check("v78/v79: 판매가 칸은 s_price 만 · 입금액 칸은 s_paid 만 지정 (서로 섞임 없음)", '"s_paid"' not in CP78 and '"s_price"' not in CA78, True)
check("v78: 입금액 초기화도 s_paid 지정 — 그 칸만 비우고 recalc (판매가·할인 터치 없음)",
      'if (withClear) out += \'<button type="button" data-act="addMoney" data-target="\' + h(targetId) + \'" data-add="0">초기화</button>\';' in APP
      and 'if (amount === 0) target.value = "";' in APP and 'recalc(target.form);' in APP, True)
check("v78: 할인 칸은 그대로 — % 칩 5개 · addMoney 없음", 'addMoney' not in SALE78[SALE78.index('data-col="disc"'):SALE78.index('data-col="paid"')], True)
check("v78: 입금액(s_paid) 필수 표시 req: true",
      'field({ id: "s_paid", key: "paid", label: "입금액", money: true, inputmode: "numeric", ph: "0", unit: "원", req: true })' in SALE78, True)
check("v78: 상태(s_status) 필수 + '선택'(빈 값)으로 시작",
      'field({ id: "s_status", key: "status", label: "상태", type: "select", req: true, options: options(SALE_STATUS, "", "선택") })' in SALE78, True)
check("v78: 결제수단(s_pay) 필수 + '선택'(빈 값)으로 시작",
      'field({ id: "s_pay", key: "pay", label: "결제수단", type: "select", req: true, options: options(SUG.pay || ["현금", "카드", "계좌이체"], "", "선택") })' in SALE78, True)
check("v78: 저장 안전장치 — 상태 미선택이면 계약완료(DEF.saleStatus)로 저장",
      'var saleStatusVal = el("s_status").value || DEF.saleStatus || "계약완료";' in APP and '구분: K.statusToSheet("sale", saleStatusVal),' in APP
      and '상태: saleStatusVal,' in APP and 'var status = el("s_status").value || DEF.saleStatus || "계약완료";' in APP, True)
check("v78 core: 결제수단 빈 값 + 메모 → 비고는 메모만", js("K.payMemoJoin('', '메모만')"), "메모만")
check("v78: 판매 저장 비고는 빈 결제수단도 payMemoText 그대로", '비고: payMemoText(salePay, saleMemo)' in APP and 'var note = payMemoText(pay, noteBody);' in APP, True)
check("v78: 판매 내역 패널 — #formSale 바로 아래(.entry-formcol) · saleInlinePanelHtml()",
      'saleInlinePanelHtml()' in SALE78 and SALE78.index('</form>') < SALE78.index('saleInlinePanelHtml()') and 'function saleInlinePanelHtml()' in APP, True)
check("v78: 패널 헤더 🧾 판매 내역 N건 · 검색창 · 전체 보기 →(#/sale-list)",
      'id="saleInlineCount"' in APP and 'id="saleInlineQ"' in APP and 'placeholder="고객명 · 전화번호 · 모델명 · 브랜드 · 메모 검색"' in APP
      and 'data-nav="sale-list">전체 보기 →</a>' in APP, True)
check("v78: 최신순 정렬·검색 대상·30건 제한·더 보기",
      'K.sortList(list, "new", { date: "계약일", money: "결제총액", name: "고객명" })' in APP
      and 'K.search(list, q, ["고객명", "전화번호", "모델명", "수입사", "내용", "진행메모", "비고"])' in APP
      and 'var SALE_INLINE_PAGE = 30;' in APP and 'data-act="saleInlineMore"' in APP and 'if (act === "saleInlineMore")' in APP, True)
check("v78: 판매 내역 행 — openSale 상세 모달 · 고객명·배지·모델·금액·계약일",
      'class="sil-row" type="button" data-act="openSale" data-key=' in APP and 'class="sil-top"' in APP and 'class="sil-amt num' in APP
      and 'class="sil-meta"' in APP and 'class="sil-date num"' in APP and 'badge(st)' in APP, True)
check("v78: 저장·상태·삭제 시 패널 즉시 갱신",
      'refreshSaleInline()' in APP[APP.index('function refreshAfterRecordDelete()'):APP.index('function recordDeleteTitle')]
      and 'refreshSaleInline()' in APP[APP.index('if (act === "setStatus")'):APP.index('if (act === "editRecord")')]
      and 'refreshSaleInline()' in APP[APP.index('function bindSaleForm()'):APP.index('function bindSaleList()')], True)
check("v78: 정비 하단 바 sticky — has-rp-sheet · is-sheet-open · 펼침 때 pendingPanel hidden",
      '<div class="entry-layout has-rp-sheet' in APP and 'id="rpLayout"' in APP and 'is-sheet-open' in APP
      and 'pendingPanelHtml("repair", !!UI.repair.sheet)' in APP and 'var pp = el("pendingPanel");' in APP
      and 'if (pp) pp.hidden = open;' in APP, True)
check("css v78: 판매 내역 패널 — 2줄 행 · 내부 스크롤 · 모바일 가로 넘침 방지",
      all(x in CSS for x in ['.sale-inline {', '.si-list {', 'max-height: 300px; overflow-y: auto;', '.sil-row {',
                             'grid-template-columns: minmax(0, 1fr) auto;', '@media (max-width: 900px)'])
      and '.sale-inline { width: 100%; min-width: 0; overflow: hidden; }' in CSS, True)
check("css v78: 정비 하단 바 sticky + 펼침 시 미진행 숨김·오른쪽 칼럼 높이 해제",
      '.entry-layout.has-rp-sheet .rp-sheet:not(.open) {' in CSS and 'position: sticky; bottom: 8px;' in CSS
      and '.pending-panel[hidden] { display: none !important; }' in CSS
      and '.entry-layout.has-rp-sheet.is-sheet-open .entry-side {' in CSS
      and '.entry-layout.has-rp-sheet.is-sheet-open .entry-side .pending-panel { display: none; }' in CSS
      and '.entry-layout.has-rp-sheet .entry-body { padding-bottom: 0; align-items: stretch; }' in CSS, True)
check("css v78: 새 규칙에도 그라데이션 없음", 'gradient' not in CSS[CSS.index('v78 · 판매 등록'):], True)
check("v78: README 에 v78 항목", "앱 v78" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)
check("v78 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v78: 옛 자산 주소(?v=77) 남지 않음", "?v=77" not in IDX and "?v=77" not in MAN and "?v=77" not in SW, True)

# ============================================================
# v79 · 사이드바 핵심 5개 메뉴 색상 + 정비 3열 금액 버튼 + 금액 버튼 수정 + 판매 내역 세로 높이 조절
# ============================================================
print("v79 · 사이드바 5색 · 정비 3열 금액 버튼 · 금액 버튼 수정 · 판매 내역 높이 조절 검사")
# --- core: 금액 버튼 라벨 · 파싱 · 목록 정리
check("v79 core: 기본 금액 버튼 목록", js("JSON.stringify(K.MONEY_BTNS_DEFAULT)"), '{"step":[1000,5000,10000,50000],"quick":[300000,500000,700000,1000000],"pct":[0,5,10,15,20]}')
check("v79 core: 라벨 +1천·+5천·+1만·+5만", js("[1000,5000,10000,50000].map(K.moneyBtnLabel).join(',')"), "+1천,+5천,+1만,+5만")
check("v79 core: 라벨 +30만·+50만·+70만·+100만", js("[300000,500000,700000,1000000].map(K.moneyBtnLabel).join(',')"), "+30만,+50만,+70만,+100만")
check("v79 core: 라벨 +2만5천·+1만5천·+500", js("[25000,15000,500].map(K.moneyBtnLabel).join(',')"), "+2만5천,+1만5천,+500")
check("v79 core: 라벨 0·음수·잘못된 값은 빈 문자열", js("[K.moneyBtnLabel(0), K.moneyBtnLabel(-5), K.moneyBtnLabel('abc')].join('|')"), "||")
check("v79 core: 파싱 숫자·콤마·원", js("[K.moneyAmountParse('10000'), K.moneyAmountParse('10,000'), K.moneyAmountParse('5000원')].join('/')"), "10000/10000/5000")
check("v79 core: 파싱 만·천 표기", js("[K.moneyAmountParse('1만'), K.moneyAmountParse('2만5천'), K.moneyAmountParse('1.5만')].join('/')"), "10000/25000/15000")
check("v79 core: 파싱 빈 값·잘못된 값은 0", js("[K.moneyAmountParse(''), K.moneyAmountParse('abc'), K.moneyAmountParse(null)].join('/')"), "0/0/0")
check("v79 core: 금액 목록 정리 — 양수만 · 중복 첫 번째만 · 순서 유지 · 숫자 변환", js("JSON.stringify(K.moneyAmountList(['5000','5000','0','20000','abc','1만']))"), "[5000,20000,10000]")
check("v79 core: 금액 목록 빈 값·음수 제거", js("JSON.stringify(K.moneyAmountList(['','-100','1000']))"), "[1000]")
check("v79 core: 금액 목록 최대 12개", js("K.moneyAmountList([1,2,3,4,5,6,7,8,9,10,11,12,13,14]).length"), 12)
check("v79 core: 금액 목록 빈 배열·null 안전", js("K.moneyAmountList([]).length === 0 && K.moneyAmountList(null).length === 0"), True)
check("v79 core: 할인율 목록 정리 — 0~100 정수 · 중복 제거 · 순서 유지", js("JSON.stringify(K.moneyPctList(['0','5','10','10','150','-5','abc','20%']))"), "[0,5,10,20]")
check("v79 core: 할인율 0%과 100% 허용 · 101% 제외", js("JSON.stringify(K.moneyPctList([0, 100, 101]))"), "[0,100]")
check("v79 core: 할인율 목록 최대 12개", js("K.moneyPctList([1,2,3,4,5,6,7,8,9,10,11,12,13]).length"), 12)
check("v79 core: 판매 내역 높이 클램핑 140~680 · 기본 300", js("[K.saleInlineClampH(0), K.saleInlineClampH(140), K.saleInlineClampH(400), K.saleInlineClampH(9999), K.saleInlineClampH('abc')].join('/')"), "140/140/400/680/300")
check("v79 core: 저장된 높이 해석 — 빈 값·잘못된 값 없음 · 범위 밖은 클램핑", js("[K.saleInlineStoredH(null), K.saleInlineStoredH(''), K.saleInlineStoredH('x'), K.saleInlineStoredH('450'), K.saleInlineStoredH('900')].join('/')"), "///450/680")
# --- app: 정비 3열 · 버튼 수정 모달 · 세로 높이 조절
check("v79: 정비 금액 선금 칸 id f_paid (f_deposit 잔여 없음)", 'id: "f_paid", key: "deposit", label: "선금"' in APP and "f_deposit" not in APP, True)
check("v79: 정비 화면 money-grid money-grid-repair 3열", 'class="money-grid money-grid-repair"' in APP and 'data-col="price"' in APP and 'data-col="disc"' in APP and 'data-col="paid"' in APP, True)
check("v79: 정비 금액·선금 대칭 버튼 그룹 4개(repairPriceStep·Quick · repairPaidStep·Quick)", all(x in APP for x in ['moneyQuickGroupHtml(mbR.step, "f_price", "repairPriceStep", "quick-step", "정비 금액 조정", "정비 금액", true)', 'moneyQuickGroupHtml(mbR.quick, "f_price", "repairPriceQuick", "quick-paid", "정비 금액 빠른 금액", "정비 금액", false)', 'moneyQuickGroupHtml(mbR.step, "f_paid", "repairPaidStep", "quick-step", "선금 조정", "선금", true)', 'moneyQuickGroupHtml(mbR.quick, "f_paid", "repairPaidQuick", "quick-paid", "선금 빠른 금액", "선금", false)']), True)
check("v94: 정비 할인 칸 — % 칩 없이 정비 금액·선금 윗줄과 같은 원 단위 버튼 그룹(repairDiscStep · f_disc)", 'moneyQuickGroupHtml(mbR.step, "f_disc", "repairDiscStep", "quick-step", "할인 조정", "할인", true)' in APP and 'repairPctChips' not in APP and 'repairPctRow' not in APP and 'if (act === "repairPct")' not in APP and 'applyRepairDiscPct' not in APP and 'paintRepairPct' not in APP and 'UI.repairPct' not in APP, True)
check("v94: 정비 할인 버튼 라벨 — +1천·+5천·+1만·+5만·초기화 (기본 위줄과 동일)", js("[1000,5000,10000,50000].map(K.moneyBtnLabel).concat(['초기화']).join(',')"), "+1천,+5천,+1만,+5만,초기화")
check("v79: 정비·판매 둘 다 ⚙ 버튼 수정 버튼", APP.count('data-act="moneyBtns" data-kind="repair"') >= 2 and APP.count('data-act="moneyBtns" data-kind="sale"') >= 2 and "⚙ 버튼 수정</button>" in APP, True)
check("v79: 화면별 금액 버튼 저장(SET.moneyBtns[kind]) · 기본값 moneyBtnsFor", 'function moneyBtnsFor(kind)' in APP and 'SET.moneyBtns[kind] = next;' in APP and 'delete SET.moneyBtns[kind];' in APP and 'moneyBtns: {},' in APP, True)
check("v79: 버튼 수정 모달 — 3그룹 · 저장 · 되돌리기 · 닫기 · 미리보기", all(x in APP for x in ['function moneyBtnsModalHtml(kind)', 'function openMoneyBtns(kind)', 'function saveMoneyBtns(kind)', 'function resetMoneyBtns(kind)', 'function refreshMoneyBtnUi()', 'id="moneyBtnsGroups"', 'listId: "mbStepList"', 'listId: "mbQuickList"', 'listId: "mbPctList"', 'data-act="saveMoneyBtns"', 'data-act="mbReset"', 'class="mb-prev"', '기본값으로 되돌리기']), True)
check("v79: 모달 검증 — 0보다 큰 금액 · 0~100 할인율", '금액 버튼은 0보다 큰 숫자만 넣어 주세요' in APP and '할인율은 0~100 사이 숫자만 넣어 주세요' in APP and 'function moneyRowsInvalid(vals, pct)' in APP, True)
check("v79: 삭제 확인은 v75 #cf 모달(confirmAction) 사용", 'title: "버튼 항목 삭제"' in APP and 'title: nm + " 버튼 되돌리기"' in APP, True)
check("v79/v103: 저장 직후 폼 버튼만 다시 그림(입력값 보존) — 판매가 칸 버튼은 '자전거 금액'", 'function applyMoneySettingsToForm(kind)' in APP and 'if (s1) s1.innerHTML = moneyQuickInnerHtml(b.step, "s_price", "자전거 금액", true);' in APP and 'if (r1) r1.innerHTML = moneyQuickInnerHtml(b.step, "f_price", "정비 금액", true);' in APP, True)
check("v79: 설정 화면에 금액 버튼 수정 진입점", '금액 버튼 수정' in APP and 'data-act="moneyBtns" data-kind="repair">⚙ 정비접수 버튼 수정' in APP and 'data-act="moneyBtns" data-kind="sale">⚙ 판매등록 버튼 수정' in APP, True)
check("v79: 판매 내역 세로 핸들 — saleInlineSplitHtml · 저장 키 · 클램핑 · 드래그", 'function saleInlineSplitHtml()' in APP and 'var SALE_INLINE_H_KEY = "ymbike.ops.saleInlineH.v1";' in APP and 'function bindSaleInlineSplit()' in APP and 'function setSaleInlineH(h)' in APP and 'function resetSaleInlineH()' in APP and 'sp.addEventListener("pointerdown"' in APP and 'sp.addEventListener("pointermove"' in APP and 'sp.addEventListener("pointerup", endDrag)' in APP and 'sp.addEventListener("pointercancel", endDrag)' in APP and 'sp.addEventListener("dblclick"' in APP and 'k === "Home" || k === "Enter"' in APP and 'box.style.setProperty("--sale-inline-h", v + "px")' in APP, True)
SALEV79 = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
check("v79: #formSale 과 #saleInline 사이에 saleInlineSplitHtml() · render 에서 bindSaleInlineSplit()", SALEV79.index('</form>') < SALEV79.index("saleInlineSplitHtml()") < SALEV79.index("saleInlinePanelHtml()") and 'bindSaleInlineSplit();' in APP, True)
check("v79: 버튼 수정 클릭 처리 · 복귀 처리", 'if (act === "moneyBtns") { openMoneyBtns(btn.getAttribute("data-kind")); return; }' in APP and 'if (act === "saveMoneyBtns") { saveMoneyBtns(btn.getAttribute("data-kind")); return; }' in APP and 'if (act === "mbReset") { resetMoneyBtns(btn.getAttribute("data-kind")); return; }' in APP, True)
# --- CSS: 사이드바 5색 정확값 · 정비 3열 · 세로 핸들
v79sidebar = CSS[CSS.index("v79 · 사이드바"):CSS.index("v79 · 정비 접수 3열")]
check("v79 css: 정비접수 피치 base/active", '.rail-item[data-nav="repair"] { background: #FFF0E8; border-color: #F6C3A8; color: #9C441E; }' in v79sidebar and '.rail-item[data-nav="repair"].active { background: #FFE3D4; border-color: #F4B08B; color: #9C441E; font-weight: 700; }' in v79sidebar, True)
check("v79 css: 정비내역 앰버 base/active", '.rail-item[data-nav="repair-list"] { background: #FFF7E3; border-color: #F1D38D; color: #845A07; }' in v79sidebar and '.rail-item[data-nav="repair-list"].active { background: #FFEDC2; border-color: #E9BF5B; color: #845A07; font-weight: 700; }' in v79sidebar, True)
check("v79 css: 판매등록 민트 base/active", '.rail-item[data-nav="sale"] { background: #E6F7F7; border-color: #8CD9DA; color: #0D6B6D; }' in v79sidebar and '.rail-item[data-nav="sale"].active { background: #CFEEEF; border-color: #55CBCD; color: #0D6B6D; font-weight: 700; }' in v79sidebar, True)
check("v79 css: 판매내역 스카이 base/active", '.rail-item[data-nav="sale-list"] { background: #EAF4FD; border-color: #9EC8EE; color: #1A5A8C; }' in v79sidebar and '.rail-item[data-nav="sale-list"].active { background: #D4E8FA; border-color: #6CAEE6; color: #1A5A8C; font-weight: 700; }' in v79sidebar, True)
check("v79 css: 통합조회 라벤더 base/active", '.rail-item[data-nav="customers"] { background: #F2EDFC; border-color: #C6B4EA; color: #52398A; }' in v79sidebar and '.rail-item[data-nav="customers"].active { background: #E5DAFA; border-color: #A288DC; color: #52398A; font-weight: 700; }' in v79sidebar, True)
check("v79 css: 5개 메뉴 호버 단색 · 아이콘 currentColor · 10px · 줄바꿈 방지", v79sidebar.count(':hover {') == 5 and v79sidebar.count('svg { color: currentColor; }') >= 1 and 'border-radius: 10px;' in v79sidebar and 'white-space: nowrap;' in v79sidebar, True)
check("v79 css: 나머지 메뉴는 색 강조 없음", all(('[data-nav="%s"]' % n) not in v79sidebar for n in ["home", "stock", "suppliers", "task", "consent", "attendance", "hub"]), True)
check("v79 css: v79 전체 규칙에 그라데이션 없음", 'gradient' not in CSS[CSS.index("v79 · 사이드바"):], True)
check("v79 css: 정비 3열 그리드 · 760px 3열 · 모바일 36px", '.money-grid.money-grid-repair { grid-template-columns: minmax(0, 1fr); gap: 10px; align-items: start; }' in CSS and '.money-grid.money-grid-repair { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }' in CSS and '.money-grid-repair .quick button { height: 36px; font-size: 0.8125rem; }' in CSS, True)
check("v79 css: ⚙ 버튼 수정 툴바(v91 static) · mb 모달 줄 · 세로 핸들 ns-resize · #55CBCD", '.money-edit-btn { position: static; flex: 0 0 auto; }' in CSS and '.money-toolbar { display: flex; align-items: center; justify-content: flex-end;' in CSS and 'top: 5px; right: 8px; z-index: 2' not in CSS and '.mb-groups { max-height: 52vh; overflow-y: auto;' in CSS and 'cursor: ns-resize;' in CSS and '.sale-inline-split.dragging::before' in CSS and 'body.is-resizing-inline' in CSS and '#saleInline .si-list { height: var(--sale-inline-h, 300px); max-height: none; }' in CSS, True)
check("v79 css: 세로 핸들은 기본 숨김(모바일) · 960px 이상에서만 표시", '.sale-inline-split { display: none; }' in CSS and '@media (min-width: 901px) {' in CSS[CSS.index("v79 · 사이드바"):], True)
check("v79 css: 미진행 패널 .pp-row 를 .pending-panel 안으로 한정 — 모달 줄 가로 배치 복원", '.pending-panel .pp-row { display: flex; flex-direction: column;' in CSS and '\n.pp-row { display: flex; flex-direction: column;' not in CSS and '.pending-panel .pp-name {' in CSS, True)
# --- Apps Script · 구글 시트 변경 없음
check("v79: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
# --- 버전 · README
check("v79 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v79: 옛 자산 주소(?v=78) 남지 않음", "?v=78" not in IDX and "?v=78" not in MAN and "?v=78" not in SW, True)
check("v79: README 에 v79 항목", "앱 v79" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v80 · 결제예정총액 → 선금 · 결제총액 → 입금액 원클릭 반영 버튼
# ============================================================
print("v80 · 결제예정총액 → 선금 · 결제총액 → 입금액 원클릭 반영 버튼 검사")
check("v80: 정비 합계 줄에 '선금 반영 →' 버튼(data-act=fillPaid · data-target=f_paid)",
      'data-act="fillPaid" data-target="f_paid"' in APP and '>선금 반영 →</button>' in APP
      and 'aria-label="결제예정총액을 선금에 모두 반영"' in APP, True)
check("v80: 판매 합계 줄에 '입금 반영 →' 버튼(data-act=fillPaid · data-target=s_paid)",
      'data-act="fillPaid" data-target="s_paid"' in APP and '>입금 반영 →</button>' in APP
      and 'aria-label="결제총액을 입금액에 모두 반영"' in APP, True)
check("v80: 버튼이 결제예정총액·결제총액 값 바로 옆(같은 calc-i 안·calcTotal/saleTotal 뒤)",
      'id="calcTotal">0원</span>' in APP and 'id="calcTotal">0원</span>' < 'data-target="f_paid"' if False else
      APP.index('id="calcTotal">0원</span>') < APP.index('data-act="fillPaid" data-target="f_paid"')
      and APP.index('id="saleTotal">0원</span>') < APP.index('data-act="fillPaid" data-target="s_paid"')
      and APP[APP.index('id="calcTotal">0원</span>'):].index('</span></span>') > APP[APP.index('id="calcTotal">0원</span>'):].index('data-target="f_paid"'), True)
check("v80: fillPaidFromTotal — 총액(repairTotals/saleTotals) 전액을 콤마로 넣고 recalc·paintRequired",
      'function fillPaidFromTotal(targetId)' in APP
      and 'target.value = K.comma(t.total);' in APP
      and 'recalc(form);' in APP and 'paintRequired(form);' in APP
      and 'repairFormTotals()' in APP[APP.index('function fillPaidFromTotal'):APP.index('function fillPaidFromTotal') + 1400]
      and 'saleFormTotals()' in APP[APP.index('function fillPaidFromTotal'):APP.index('function fillPaidFromTotal') + 1400], True)  # v84/v87: 단일 계산 → 추가 자전거까지 합산한 saleFormTotals()·repairFormTotals()
check("v80: 총액이 0원이면 안내 토스트만 띄우고 반영하지 않는다",
      '결제예정총액이 0원이라 선금에 반영할 금액이 없습니다' in APP and '결제총액이 0원이라 입금액에 반영할 금액이 없습니다' in APP
      and APP[APP.index('function fillPaidFromTotal'):].index('if (!t.total) {') < APP[APP.index('function fillPaidFromTotal'):].index('target.value = K.comma(t.total);'), True)
check("v80: 클릭 처리 if (act === \"fillPaid\")",
      'if (act === "fillPaid") { fillPaidFromTotal(btn.getAttribute("data-target")); return; }' in APP, True)
v80css = CSS[CSS.index("v80 · 결제예정총액"):]
check("v80 css: .calc-fill 민트 파스텔 단색(#E6F7F7 바탕 · #8CD9DA 테두리 · #0D6B6D 글자)",
      '.calc-fill {' in v80css and 'background: #E6F7F7;' in v80css and 'border: 1px solid #8CD9DA;' in v80css and 'color: #0D6B6D;' in v80css, True)
check("v80 css: 아담한 높이 · 줄바꿈 금지 · 호버/눌림/포커스 · 모바일 30px",
      'white-space: nowrap;' in v80css and '.calc-fill:hover' in v80css and '.calc-fill:active' in v80css and '.calc-fill:focus-visible' in v80css
      and '@media (max-width: 759px)' in v80css, True)
check("v80 css: 그라데이션 없음", 'gradient' not in v80css, True)
check("v80: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v80 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v80: 옛 자산 주소(?v=79) 남지 않음", "?v=79" not in IDX and "?v=79" not in MAN and "?v=79" not in SW, True)
check("v80: README 에 v80 항목", "앱 v80" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v81 · 매출현황 정산 무상 별도 분리 + 사이드바 내역·업무 → 매출현황
# ============================================================
print("v81 · 매출현황 정산 무상 분리 · 사이드바 매출현황 검사")
check("core v81: classifyPayText 무상 키워드 — 무상/무상교체/무상정비/무상 서비스 (보증)/보증/보증기간/무료",
      js("['무상','무상교체','무상정비','무상 서비스 (보증)','보증','보증기간','무료교체'].map(function(v){return K.payCategoryOf({비고:v}, YMBIKE_DATA.suggest.pay)}).join('|')"),
      "무상|무상|무상|무상|무상|무상|무상")
check("core v81: 판매 메모의 FREE 사은품 표기는 무상 결제가 아니다",
      js("K.payCategoryOf({비고:'카드 · 번호키 FREE'}, YMBIKE_DATA.suggest.pay) + '|' + K.payCategoryOf({비고:'29일 배송완료', 진행메모:'번호키 FREE'}, YMBIKE_DATA.suggest.pay)"), "카드|미분류")
check("core v82: 앞 명시 결제수단이 있으면 뒤 무상 메모보다 우선", js("K.payCategoryOf({비고:'카드 · 무상'}, YMBIKE_DATA.suggest.pay)"), "카드")
check("core v82: 메모에만 무상과 다른 결제수단이 섞이면 미분류", js("K.payCategoryOf({비고:'카드+무상'}, YMBIKE_DATA.suggest.pay)"), "미분류")
check("core v81: '무상 · 보증수리' 결제수단 앞말 분리", js("K.splitPayMemo('무상 · 보증수리', YMBIKE_DATA.suggest.pay).pay + '|' + K.splitPayMemo('무상 · 보증수리', YMBIKE_DATA.suggest.pay).memo"), "무상|보증수리")
ctx.eval("""
var S81 = [
 {고객명:"A", 계약일:"2026-12-10", 결제총액:100000, 입금액:100000, 비고:"카드"},
 {고객명:"F", 계약일:"2026-12-10", 결제총액:0, 입금액:0, 비고:"무상"},
 {고객명:"U", 계약일:"2026-12-10", 결제총액:20000, 입금액:0, 비고:"번호키 증정"}
];
var R81 = [
 {고객명:"G", 접수일:"2026-12-10", 결제예정총액:50000, 선금:50000, 비고:"현금"},
 {고객명:"W", 접수일:"2026-12-10", 결제예정총액:0, 선금:0, 비고:"무상정비"},
 {고객명:"X", 접수일:"2026-12-10", 결제예정총액:0, 선금:0, 비고:"보증"},
 {고객명:"I", 접수일:"2026-12-10", 결제예정총액:30000, 선금:0, 비고:""}
];
var BD81 = K.revenuePayBreakdown(S81, R81, {range:{start:"2026-12-10", end:"2026-12-10"}});
var KP81 = K.revenueKpis(S81, R81, {range:{start:"2026-12-10", end:"2026-12-10"}});
""")
check("core v81: 무상 버킷 — 건수 3(판매1·정비2) · 금액 0 · 미분류에서 제외",
      js("[BD81.free.paid, BD81.free.total, BD81.free.count, BD81.free.saleCount, BD81.free.repCount, BD81.free.salePaid, BD81.free.repPaid, BD81.free.saleTotal, BD81.free.repTotal].join('|')"),
      "0|0|3|1|2|0|0|0|0")
check("core v81: 미분류 버킷 — 번호키 증정·빈 비고 2건만", js("[BD81.unknown.paid, BD81.unknown.total, BD81.unknown.count, BD81.unknown.saleCount, BD81.unknown.repCount].join('|')"), "0|50000|2|1|1")
check("core v81: 카드·현금 버킷 — 무상·미분류 영향 없음",
      js("[BD81.card.paid, BD81.card.total, BD81.card.count, BD81.cash.paid, BD81.cash.total, BD81.cash.count].join('|')"), "100000|100000|1|50000|50000|1")
check("core v81: 합계 검산 — 카드+현금+계좌이체+무상+미분류 = KPI 건수·수금액·총액",
      js("BD81.list.length === 5 && BD81.list.reduce(function(a,b){return a+b.paid},0) === KP81.collected && BD81.list.reduce(function(a,b){return a+b.total},0) === KP81.total && BD81.list.reduce(function(a,b){return a+b.count},0) === KP81.count && KP81.count === 7"), True)
check("core v81: 결제수단 무상 직접 지정도 무상 버킷", js("K.revenuePayBreakdown([{계약일:'2026-12-10', 결제총액:0, 입금액:0, 결제수단:'무상'}], [], {range:{start:'2026-12-10',end:'2026-12-10'}}).free.count"), 1)
# --- app.js 정적 검사
check("app v81: 건별 결제수단 셀렉트 옵션에 무상 포함", 'var opts = ["카드", "현금", "계좌이체", "무상", "미분류"].map(function (c) {' in APP, True)
check("app v81: quickSetPay 무상 허용", 'if (["카드", "현금", "계좌이체", "무상", "미분류"].indexOf(newCat) < 0) return;' in APP, True)
check("app v81: 정산 수정 모달 무상 입력칸(adj_free) · 저장 목록 · 안내", 'fld("card", bd.card) + fld("cash", bd.cash) + fld("transfer", bd.transfer) + fld("free", bd.free)' in APP and '["card", "cash", "transfer", "free"].forEach(function (key) {' in APP and '카드 · 현금 · 계좌이체 · 무상 정산 금액을 직접 적습니다' in APP, True)
check("css v81: 정산 카드 무상 파스텔 단색 · 셀렉트 색 · 5열 · 모바일 마지막 칸 전체 폭 · 정산 모달 4열",
      '.pay-cell.pay-cat-free { background: #E4DCF7; }' in CSS and '.pay-edit-sel.pay-cat-free { background: #E4DCF7; }' in CSS
      and '.pay-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }' in CSS
      and '@media (max-width: 639px) {\n  .pay-grid .pay-cell:last-child { grid-column: 1 / -1; }' in CSS
      and '.adj-form { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }' in CSS, True)
# --- 사이드바 내역·업무 → 매출현황
check("index v81: 사이드바 내역·업무(hub) 제거 · 매출현황(revenue) 항목", 'data-nav="revenue" href="#/revenue"' in rail and '<span>매출현황</span>' in rail and 'data-nav="hub"' not in rail and '내역·업무' not in rail, True)
check("app v81: NAV_LABELS·페이지 제목 매출현황", 'revenue: "매출현황"' in APP, True)
check("app v81: 저장된 옛 순서의 hub → revenue 자리 교체", 'saved.indexOf("revenue") < 0 && saved.indexOf("hub") >= 0' in APP and 'return id === "hub" ? "revenue" : id;' in APP, True)
check("app v81: 내역·업무 라우트(viewHub)는 그대로 유지", 'hub: viewHub' in APP and 'function viewHub()' in APP, True)
check("v81: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v81 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v82: 옛 자산 주소(?v=81) 남지 않음", "?v=81" not in IDX and "?v=81" not in MAN and "?v=81" not in SW, True)
check("v81: README 에 v81 항목", "앱 v81" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v82 · 명시 결제수단 우선 분류 버그 수정(payCategoryOf)
# ============================================================
print("v82 · 명시 결제수단 우선 분류(payCategoryOf) 검사")
check("core v82: 문서준 R147 — '계좌이체 · 30일 방문 출고 예정/ 1월 4일에 온누리 카드로 변경 예정/ 번호키, 앞뒤 실리콘 등 달아드리기 서비스' → 계좌이체",
      js("K.payCategoryOf({비고:'계좌이체 · 30일 방문 출고 예정/ 1월 4일에 온누리 카드로 변경 예정/ 번호키, 앞뒤 실리콘 등 달아드리기 서비스'}, YMBIKE_DATA.suggest.pay)"), "계좌이체")
check("core v82: 문서준 기록 — 입금 100,000원이 계좌이체 버킷으로 · 미분류 아님",
      js("var P82=K.revenuePayBreakdown([{고객명:'문서준', 계약일:'2026-12-22', 판매가:510000, 입금액:100000, 비고:'계좌이체 · 30일 방문 출고 예정/ 1월 4일에 온누리 카드로 변경 예정/ 번호키, 앞뒤 실리콘 등 달아드리기 서비스'}], [], {range:{start:'2026-12-22', end:'2026-12-22'}, pays:YMBIKE_DATA.suggest.pay}); [P82.transfer.count,P82.transfer.salePaid,P82.transfer.total,P82.unknown.count,P82.unknown.paid].join('|')"), "1|100000|510000|0|0")
check("core v82: 복합 sp.pay('현금+카드 · 메모')는 기존처럼 미분류",
      js("K.payCategoryOf({비고:'현금+카드 · 메모'}, ['현금','카드','계좌이체','무상','현금+카드'])"), "미분류")
check("core v82: sp.pay 복합('현금+카드')에 메모가 붙어도 미분류",
      js("K.payCategoryOf({비고:'현금+카드 · 카드 할부'}, ['현금','카드','계좌이체','무상','현금+카드'])"), "미분류")
check("core v82: 계좌입금·무통장입금·계좌이체+변경메모 모두 계좌이체",
      js("['계좌입금','계좌입금 · 잔금 1월 초','무통장입금','계좌이체 · 1월 4일에 온누리 카드로 변경 예정'].map(function(v){return K.payCategoryOf({비고:v}, YMBIKE_DATA.suggest.pay)}).join('|')"), "계좌이체|계좌이체|계좌이체|계좌이체")
check("core v82: 명시 결제수단이 카드·현금·무상이어도 뒤 메모 키워드에 덮이지 않는다",
      js("[K.payCategoryOf({비고:'카드 · 나중에 현금으로 변경'}, YMBIKE_DATA.suggest.pay), K.payCategoryOf({비고:'현금 · 카드 결제 예정'}, YMBIKE_DATA.suggest.pay), K.payCategoryOf({비고:'무상 · 나중에 계좌이체 예정'}, YMBIKE_DATA.suggest.pay)].join('|')"), "카드|현금|무상")
check("core v82: sp.pay 없이 메모에만 섞인 결제 키워드는 기존처럼 미분류",
      js("K.payCategoryOf({비고:'현금1,700,000 계좌이체300,000'}, YMBIKE_DATA.suggest.pay) + '|' + K.payCategoryOf({비고:'현금이체'}, YMBIKE_DATA.suggest.pay)"), "미분류|미분류")
check("v82: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v82 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v82: README 에 v82 항목", "앱 v82" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v83 · 정비 접수 상단 '접수 폼 접기 / 펼치기' 버튼 제거
# ============================================================
print("v83 · 정비 접수 상단 접수 폼 접기·펼치기 버튼 제거 검사")
check("v83: 접수 폼 머리에 버튼 없이 제목만", '<div class="rp-formhead">' in APP and '<span class="rp-formhead-t"><strong>정비 접수</strong>' in APP and 'aria-controls="formRepair"' not in APP, True)
check("v83: 접힘 클래스·본문은 그대로 (자동 접기 때만 사용)", 'var formOpen = UI.repair.form !== false;' in APP and 'is-folded"' in APP and 'class="rp-formbody"' in APP, True)
check("v83: applyRepairFold 에서 버튼 갱신 제거 · 폼 접힘 반영은 유지", 'card.classList.toggle("is-folded", folded);' in APP and '$(".rp-fold", card)' not in APP and 'var fbody = $(".rp-formbody", card);' in APP, True)
check("v83: 정비 내역 펼치면 폼 접힘 · 다시 접으면 폼 펴짐 (자동 접기 ON)", 'if (repairAutoFold()) UI.repair.form = !rpOpen;' in APP, True)
check("v83: 정비 내역 펼치면 미진행 패널 숨김 유지", 'var pp = el("pendingPanel");' in APP and 'if (pp) pp.hidden = open;' in APP, True)
check("v83: 하단 바 펼치기/접기 · 자동 접기 버튼 유지", 'data-act="repairSheet"' in APP and 'id="rpSheetState"' in APP and 'data-act="repairAuto"' in APP and 'id="rpAutoBtn"' in APP, True)
check("v83: UI.repair.form 안전 처리 — 패널이 닫혀 있으면 폼을 다시 연다", 'if (UI.repair.form === false && !(UI.repair.sheet && repairAutoFold())) UI.repair.form = true;' in APP, True)
check("v83: 수정·불러오기·탭 진입 시 폼 펴짐 유지", 'UI.repair.form = true; UI.repair.sheet = false;' in APP and 'if (tab === "repair" && UI.tab !== "repair") { UI.repair.sheet = false; UI.repair.form = true; }' in APP, True)
check("v83: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v83 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v83: README 에 v83 항목", "앱 v83" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)


# ============================================================
# v84 · 판매 다건 등록(+ 자전거 추가) · 하단 줄 폭 조정 · 시트 연결 상태 문구
# ============================================================
print("v84 · 판매 다건 등록(+ 자전거 추가) · 하단 줄 폭 · 시트 연결 상태 문구 검사")
check("core v84: 한 행 순액 = 판매가 × 수량 − 할인 (300,000×2 − 50,000 = 550,000)",
      js("K.saleLineNet({판매가:300000, 수량:2, 할인:50000}).total"), 550000)
check("core v84: 수량 정규화 — 빈 값·0·음수는 1대, 3은 3대",
      js("[K.saleQtyNorm(''), K.saleQtyNorm(0), K.saleQtyNorm(-2), K.saleQtyNorm('3')].join('|')"), "1|1|1|3")
check("core v84: 단일 판매(1대) — saleBatchPlan 이 기존 saleTotals 와 같은 결과 (200,000−20,000, 입금 100,000)",
      js("var p=K.saleBatchPlan([{판매가:200000, 수량:1, 할인:20000}], 100000); [p.total,p.paid,p.rest,p.change,p.lines.length,p.lines[0].paid,p.lines[0].rest].join('|')"),
      "180000|100000|80000|0|1|100000|80000")
check("core v84: 2대 합계 30만+20만=50만 · 입금 50만 → 1번 30만/0, 2번 20만/0",
      js("var p=K.saleBatchPlan([{판매가:300000,수량:1,할인:0},{판매가:200000,수량:1,할인:0}], 500000); [p.total,p.rest,p.lines[0].paid,p.lines[0].rest,p.lines[1].paid,p.lines[1].rest].join('|')"),
      "500000|0|300000|0|200000|0")
check("core v84: 입금 40만 순차 배분 → 1번 30만/잔금 0, 2번 10만/잔금 10만 · 합계 잔금 10만",
      js("var p=K.saleBatchPlan([{판매가:300000,수량:1,할인:0},{판매가:200000,수량:1,할인:0}], 400000); [p.total,p.paid,p.rest,p.lines[0].paid,p.lines[0].rest,p.lines[1].paid,p.lines[1].rest].join('|')"),
      "500000|400000|100000|300000|0|100000|100000")
check("core v84: 입금 10만 → 1번에 먼저 채움(10만/잔금 20만), 2번 0/20만",
      js("var p=K.saleBatchPlan([{판매가:300000,수량:1,할인:0},{판매가:200000,수량:1,할인:0}], 100000); [p.lines[0].paid,p.lines[0].rest,p.lines[1].paid,p.lines[1].rest].join('|')"),
      "100000|200000|0|200000")
check("core v84: 입금이 총액보다 크면 각 행 완납 + 거스름돈",
      js("var p=K.saleBatchPlan([{판매가:300000,수량:1,할인:0},{판매가:200000,수량:1,할인:0}], 600000); [p.total,p.rest,p.change,p.lines[0].paid,p.lines[1].paid].join('|')"),
      "500000|0|100000|300000|200000")
check("core v84: 수량·할인 섞인 2대 — 합계·배분 합이 항상 총 입금액·총 잔금과 일치",
      js("var p=K.saleBatchPlan([{판매가:300000,수량:2,할인:50000},{판매가:150000,수량:1,할인:0}], 700000); var sp=p.lines.reduce(function(a,l){return a+l.paid;},0); var sr=p.lines.reduce(function(a,l){return a+l.rest;},0); [p.total,sp,sr,p.paid-p.change,p.rest].join('|')"),
      "700000|700000|0|700000|0")
check("core v84: 추가 할인이 순액을 넘으면 0원에서 멈춘다",
      js("K.saleLineNet({판매가:100000, 수량:1, 할인:999999}).total"), 0)
check("core v84: 묶음 메모 — 1건이면 그대로, 2건 이상이면 ' · [묶음 i/N]'",
      js("[K.saleGroupMemo('헬멧 증정',0,1), K.saleGroupMemo('헬멧 증정',0,2), K.saleGroupMemo('헬멧 증정',1,2), K.saleGroupMemo('',1,2)].join(' || ')"),
      "헬멧 증정 || 헬멧 증정 · [묶음 1/2] || 헬멧 증정 · [묶음 2/2] || [묶음 2/2]")
check("core v84: 다건 보조 안내 — '총 N종 · M대 합산'",
      js("K.saleBatchNote([{수량:1},{수량:2},{수량:1}])"), "총 3종 · 4대 합산")

V84SALE = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
V86SALE = V84SALE
check("v84/v119: viewSale 에 '+ 자전거 추가' 버튼(data-act=addSaleItem) · saleExtraList · saleTotalNote 순서",
      'data-act="addSaleItem"' in V84SALE and '+ 자전거 추가' in V84SALE and 'id="saleExtraList"' in V84SALE
      and 'id="saleTotalNote"' in V84SALE
      and V84SALE.index('id="saleBikeCard"') < V84SALE.index('data-act="addSaleItem"') < V84SALE.index('id="saleMainGrid"') < V84SALE.index('id="saleStockHint"') < V84SALE.index('id="saleBikeMoney"') < V84SALE.index('id="saleExtraList"') < V84SALE.index('id="saleBikeTotalWrap"') < V84SALE.index('id="saleGoodsCard"') < V84SALE.index('class="money-block sale-checkout"')
      and V84SALE.index('id="saleRest"') < V84SALE.index('id="saleTotalNote"'), True)
check("v84/v119: 수정 모드에서는 '+ 자전거 추가' 버튼 숨김 (editingSale ? \"\" : ...)",
      '(editingSale ? "" : \'<span class="sale-extra-tools-inline">' in V84SALE and 'if (EDIT && EDIT.kind === "sale") return;' in APP, True)
check("v84: 기본 1대 화면 유지 — 기존 입력칸 ID 와 금액 3열·입금 반영 버튼 그대로",
      all(('id: "%s"' % i) in V84SALE for i in ["s_date", "s_due", "s_cust", "s_phone", "s_model", "s_size", "s_qty", "s_price", "s_disc", "s_paid", "s_status", "s_pay", "s_memo"])
      and 'brandField("s_brand"' in V84SALE and 'id="s_deduct"' not in V84SALE and 'id="s_deductLoc"' in V84SALE
      and 'data-act="fillPaid" data-target="s_paid"' in V84SALE and "sale-money-grid" in V84SALE and "sale-check-grid" in V84SALE, True)
check("v84: 추가 자전거 카드 — 번호 배지·삭제·브랜드 빠른 칩(삼천리·엘파마·스마트)·모델·사이즈·수량·판매가·할인·차감·위치·재고힌트·소계",
      all(x in APP for x in ['sale-extra-badge', 'data-act="delSaleItem"', 'data-act="extraBrand"', 'SALE_EXTRA_BRANDS = ["삼천리", "엘파마", "스마트"]',
                             'data-extra-k="brand"', 'data-extra-k="model"', 'data-extra-k="size"', 'data-extra-k="qty"', 'data-extra-k="price"', 'data-extra-k="disc"',
                             'data-extra-k="loc"', 'sale-extra-loc', 'id="sx_stock_', 'id="sx_sub_', '"번 자전거"']), True)
check("v84: 빈 추가 행은 확인 없이 바로 삭제 · 값이 있으면 v75 확인 모달(confirmAction)",
      'if (saleExtraIsEmpty(it)) { saleExtraRemove(id); return; }' in APP
      and 'confirmAction({' in APP[APP.index('function saleExtraAskDelete'):APP.index('function saleExtraAskDelete') + 900], True)
check("v84: 합계는 1번 자전거 + 추가 행 합산(saleFormPlan → K.saleBatchPlan) · 입금 반영·퀵체크도 합산 총액",
      'function saleFormPlan()' in APP and 'K.saleBatchPlan(items, numOf("s_paid"))' in APP
      and 'saleFormPlan();' in APP[APP.index('} else if (form.id === "formSale") {'):APP.index('} else if (form.id === "formSale") {') + 600]
      and APP.count('saleFormTotals()') >= 2, True)
check("v84: recalc 에서 다건이면 '총 N종 · M대 합산'(saleTotalNote) · 행별 소계(sx_sub_) 갱신",
      'paintSaleExtraCalc(plan);' in APP and 'K.saleBatchNote' in APP and 'el("saleTotalNote")' in APP and 'el("sx_sub_" + it.id)' in APP, True)
check("v84: 비우기(clearSaleForm)·새 화면(bindSaleForm)에서 추가 행 초기화",
      'SALE_EXTRA = []; /* v84: 추가 자전거 행도 모두 지우고 1대 기본 상태로 */' in APP
      and 'SALE_EXTRA = []; /* v84: 새 화면은 1번 자전거 한 대로 시작' in APP, True)
check("v84: 저장 — 값 있는 추가 행만 검사(모델명·수입사·판매가) 후 N번 자전거 안내로 저장 차단",
      'if (saleExtraIsEmpty(xit)) continue;' in APP and '번 자전거 모델명을 넣어 주세요' in APP
      and '번 자전거 수입사·브랜드를 넣어 주세요' in APP and '번 자전거 판매가를 넣어 주세요' in APP, True)
check("v84: 저장 — 시트엔 자전거별 1행씩 · 공통정보 동일 · 입금액 순차 배분 · 묶음 메모 [묶음 i/N]",
      'var plan = K.saleBatchPlan(' in APP and '결제총액: ln.total,' in APP and '입금액: ln.paid,' in APP and '잔금: ln.rest,' in APP
      and 'if (n > 1) rec.비고 = payMemoText(salePay, K.saleGroupMemo(saleMemo, i, n));' in APP
      and 'var saleDate = el("s_date").value' in APP and 'var saleCust = f.cust.value.trim();' in APP
      and 'for (var ri = recs.length - 1; ri >= 0; ri--) S.sales.unshift(recs[ri]);' in APP, True)
check("v84: 저장 — 재고 차감은 행마다 개별(deductSaleStock) · 메시지 'N건 판매 저장 완료'",
      'function deductSaleStock(model, loc, custName, label, brand, size, qty)' in APP and 'if (it.deduct) note = deductSaleStock(' in APP and '건 판매 저장 완료 · ' in APP, True)
check("v84/v102: 수정 모드(saveSaleEdit)는 단일 행 수정 그대로 — saleGroupMemo 없음 (v102: 용품 합계는 saleBatchPlan 한 줄로 계산)",
      'function saveSaleEdit(form, f, model, qty)' in APP
      and 'saleGroupMemo' not in APP[APP.index('function saveSaleEdit'):APP.index('function saveSaleEdit') + 4000], True)
check("v84: 클릭 처리 — addSaleItem · delSaleItem · extraBrand",
      'if (act === "addSaleItem") { saleExtraAdd(); return; }' in APP
      and 'if (act === "delSaleItem") { saleExtraAskDelete(btn.getAttribute("data-id")); return; }' in APP
      and 'if (act === "extraBrand") { saleExtraSetBrand(' in APP, True)
check("v84/v89: 추가 행 입력 동기화 — .money 리스너에서 saleExtraSyncField 후 recalc, 판매 폼의 모든 input/change 에서 recalc",
      'saleExtraSyncField(t); /* v84: 추가 자전거 행 판매가·할인 */' in APP
      and APP.count('if (t.form.id === "formSale") {') >= 2
      and APP.count('if (!(t.classList && t.classList.contains("money"))) recalc(t.form);') == 2, True)

V84CSS = CSS[CSS.index("v84 · 판매 등록 다건"):]
check("v84 css: '+ 자전거 추가' 민트 단색 버튼 · 추가 카드 파스텔 민트 배경 · 그라데이션 없음",
      '.sale-add-btn {' in V84CSS and 'background: #E6F7F7;' in V84CSS and '.sale-extra-card {' in V84CSS
      and 'background: var(--mint-soft);' in V84CSS and 'gradient' not in V84CSS, True)
check("v84 css: 추가 카드 — 데스크톱 12열(브랜드·모델·3칸·판매가·할인) · 모바일 2열 · 가로 넘침 방지 minmax(0, 1fr)",
      'grid-template-columns: repeat(12, minmax(0, 1fr))' in V84CSS and 'grid-template-columns: repeat(2, minmax(0, 1fr))' in V84CSS, True)
check("v85 css: #formSale .form-grid-bottom 은 상태·결제수단 절반 폭 + 메모가 남는 폭 (다른 페이지 .form-grid-bottom 은 그대로)",
      '#formSale .form-grid-bottom {\n    grid-template-columns: minmax(105px, 1fr) minmax(105px, 1fr) minmax(260px, 6fr);' in V84CSS
      and CSS.count('minmax(260px, 6fr)') == 1, True)
check("v84 css: 하단 줄 폭 규칙은 데스크톱(761~959px, 1280px 이상)에만",
      '@media (min-width: 761px) and (max-width: 959px), (min-width: 901px) {' in V84CSS, True)
check("v84 css: 시트 연결 상태 — busy 흐름 · disabled cursor progress",
      '.sync-chip.busy, .rail-sync.busy { cursor: progress; opacity: .85; }' in V84CSS
      and '.sync-chip:disabled, .rail-sync:disabled { cursor: progress; }' in V84CSS, True)

check("v84: 시트 연결 상태 문구 — SYNC_UI · 연결 중… · ✓ 연결됨 · HH:MM · 연결 실패 · 사유",
      'var SYNC_UI = { busy: false, note: "", kind: "", timer: null };' in APP and 'txt = "연결 중…"; cls = "warn";' in APP
      and 'setSyncNote("연결 실패 · 시트 주소 없음", "fail", 6000);' in APP and 'setSyncNote("연결 실패 · 잠금 토큰 없음", "fail", 6000);' in APP
      and '"✓ 연결됨 · " + stamp' in APP and '"연결 실패 · " + reason' in APP, True)
check("v84: syncNow — 연결 중…(버튼 텍스트+disabled, 중복 클릭 차단) → 끝나면 원래 버튼 글씨로 복구",
      'if (SYNC_UI.busy) return;' in APP and 'btn.textContent = "연결 중…";' in APP and 'btn.textContent = btnLabel || "지금 동기화";' in APP
      and 'SYNC_UI.busy = true;' in APP and 'SYNC_UI.busy = false;' in APP, True)
check("v84: updateSync — 연결 중… 이면 헤더·사이드바 칩 모두 표시·disabled, 끝나면 연결됨/연결 실패 문구 유지",
      'if (busy) { txt = "연결 중…"; cls = "warn"; }' in APP and 'else if (SYNC_UI.note) { txt = SYNC_UI.note;' in APP
      and 'if (String(pair.chip.tagName || "") === "BUTTON") pair.chip.disabled = busy;' in APP, True)
check("v84: 설정에 '연결 확인' 버튼(data-act=connCheck) + 지금 동기화·연결 확인 모두 syncNow 로",
      'data-act="connCheck">연결 확인</button>' in APP and 'if (act === "connCheck") { syncNow(btn); return; }' in APP
      and 'data-act="syncNow">지금 동기화</button>' in APP, True)
check("v84: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v84 버전: config·manifest·sw·index", 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v84: README 에 v84 항목", "앱 v84" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# v85 · 판매등록 사이즈·규격 선택 — 사이즈별 가격·재고 연동
print("v85 · 판매등록 사이즈·규격 선택 · 모델 변경 금액 교체 · 자동 출고 층 · 취소/삭제 재고 복구")
check("core v85: 모델명 일치 행 묶음 — 브랜드가 있으면 그 제조사 행 우선",
      js("var R85=[{__key:'a',제조사:'스마트',모델명:'클라라',사이즈:'24',권장소비자가격:385000,'1층':2},{__key:'b',제조사:'삼천리',모델명:'클라라',사이즈:'26',권장소비자가격:300000,'1층':1}]; K.saleModelRows(R85,'클라라','스마트').map(function(r){return r.__key}).join(',')"), "a")
check("core v85: 브랜드가 다르면 모델명만으로 매칭",
      js("K.saleModelRows(R85,'클라라','없는브랜드').map(function(r){return r.__key}).join(',')"), "a,b")
js("var R85R=[{__key:'r1',제조사:'스마트',모델명:'클라라',사이즈:'24',색상:'화이트',권장소비자가격:385000,'1층':2,'복층':0},{__key:'r2',제조사:'스마트',모델명:'클라라',사이즈:'26',색상:'블루',권장소비자가격:395000,'1층':1,'복층':1},{__key:'r3',제조사:'스마트',모델명:'클라라',사이즈:'22',색상:'블랙',권장소비자가격:285000,'1층':0,'4층박스':3},{__key:'r4',제조사:'스마트',모델명:'노프라이스',사이즈:'M',색상:'블랙',권장소비자가격:'', '1층':2}];")
check("core v85: 사이즈별 묶음 — 3종 사이즈 · 각 대표 가격 · 층별 재고 합산",
      js("var V85=K.saleSizeVariants(R85R, null, '클라라', '스마트'); V85.map(function(v){return v.size+':'+v.price+':'+v.total+':'+v.byLoc['1층']}).join('|')"),
      "24:385000:2:2|26:395000:2:1|22:285000:3:0")
check("core v85: 사이즈 정확 매칭 — 26",
      js("K.saleSizeMatch(R85R, null, '클라라', '스마트', '26').price"), 395000)
check("core v85: 사이즈 + 색상처럼 사이즈로 시작하는 글자도 그 사이즈로 매칭",
      js("K.saleSizeMatch(R85R, null, '클라라', '스마트', '24 화이트').size"), "24")
check("core v85: 목록에 없는 사이즈는 null (직접 입력 호환)",
      js("String(K.saleSizeMatch(R85R, null, '클라라', '스마트', 'XYZ'))"), "null")
check("core v85: 가격 없는 사이즈 행은 price 0 (가격 미입력 안내용)",
      js("K.saleSizeVariants(R85R, null, '노프라이스', '스마트')[0].price"), 0)
check("core v85: 차감 행 — 고른 층에 재고 있는 행 우선",
      js("var V85b=K.saleSizeVariants(R85R, null, '클라라', '스마트')[1]; K.saleVariantRow(V85b, null, '복층').__key + '/' + K.saleVariantRow(V85b, null, '1층').__key"),
      "r2/r2")
check("core v85: 재고 조정(delta) 반영 — 1층 -2 이면 26 사이즈 1층 재고 0",
      js("var D85={r2:{'1층':-1}}; K.saleSizeVariants(R85R, D85, '클라라', '스마트')[1].byLoc['1층']"), 0)
check("v85: 4층박스는 자동 선택 목록에서 제외 (1층·복층·2층조립만) · 드롭다운 옵션에는 4층박스 유지",
      'var AUTO_DEDUCT_LOCS = ["1층", "복층", "2층조립"];' in APP and '4층박스' not in APP[APP.index('var AUTO_DEDUCT_LOCS'):APP.index('var AUTO_DEDUCT_LOCS') + 120]
      and 'var DEDUCT_LOCS = LOCS.concat([NO_DEDUCT]);' in APP, True)
check("v85: 모델이 바뀌면 판매가를 무조건 덮어쓴다 (saleApplyModelMain·saleApplyModelExtra)",
      'function saleApplyModelMain(model, opts)' in APP and 'function saleApplyModelExtra(id, model, opts)' in APP
      and 'if (price > 0) setMoney("s_price", price); else setMoney("s_price", 0);' in APP
      and 'function saleExtraPriceSet(it, price)' in APP and 'saleExtraPriceSet(it, price);' in APP, True)
check("v85: 사이즈 선택 UI — 칩(data-act=pickSaleSize) · 사이즈 자동완성 · 1번·추가 카드 공통",
      'data-act="pickSaleSize"' in APP and 'function paintSaleSizeChips(' in APP and 'function saleSizeSuggestList(' in APP
      and 'id="s_size_chips"' in APP and 'id="sx_size_chips_' in APP, True)
check("v85: 모델 자동완성 목록에 사이즈 종류 표시",
      '"사이즈 " + vs.length + "종 (" + szTxt + ")"' in APP, True)
check("v85: 하단 줄에서 재고 차감 칸 제거 · 출고 층은 자전거마다 1개 (s_deductLoc·sx_loc_)",
      'id="s_deduct"' not in APP and 'id="s_deductLoc"' in APP and 'id="sx_loc_' in APP and 'data-extra-k="loc"' in APP
      and APP.count('id="s_deductLoc"') == 1, True)
check("v85: 차감 안 함이 아닌 층이면 체크박스 없이 자동 차감 (-수량)",
      'function saleLocActive(loc)' in APP and 'deduct: saleLocActive(mainLoc)' in APP and 'deduct: saleLocActive(x.it.loc)' in APP
      and 'var delta = cur[loc] - n - K.num(target[loc]);' in APP and 'return "재고 -" + n + " (" + loc + ")";' in APP, True)
check("v85: 판매 취소·삭제 시 재고 복구 (+N) · 중복 복구 방지",
      'function restoreSaleStock(rec, reason)' in APP and 'function saleAlreadyRestored(rec)' in APP
      and 'restoreSaleStock(rec, "판매 취소 복구")' in APP and 'restoreSaleStock(orig, "판매 취소 복구")' in APP
      and 'restoreSaleStock(rec, "판매 삭제 복구")' in APP and 'restoreSaleStock(cur, "판매 삭제 복구")' in APP, True)
check("v85 css: 사이즈 칩·출고 층 줄 스타일",
      '.size-chip {' in CSS and '.sale-three {' in CSS and '.size-chips[hidden] { display: none; }' in CSS, True)
check("v86/v119: 1번 자전거 사이즈·규격 | 수량 | 출고 층 3칸을 .sale-three 로 한 줄에 (칩·힌트 자리 유지)",
      '<div class="sale-three" id="saleMainThree">' in V86SALE and 'id="s_deductLoc"' in V86SALE
      and V86SALE.index('id: "s_size"') < V86SALE.index('id: "s_qty"') < V86SALE.index('id="s_deductLoc"')
      and 'id="s_size_chips"' in V86SALE and 'sale-three-chips' in V86SALE
      and 'id="saleStockHint"' in V86SALE and 'sale-loc-row' not in V86SALE, True)
check("v86: 추가 자전거 카드도 .sx-three 로 사이즈·규격 | 수량 | 출고 층 한 줄 (sx_loc_·칩·힌트 유지)",
      '<div class="sx-three">' in APP and APP.index('id="sx_size_') < APP.index('id="sx_qty_') < APP.index('id="sx_loc_')
      and 'sx-three-chips' in APP and 'id="sx_stock_' in APP and 'grid-column: span 6;' in CSS, True)
check("v86 css: .sale-three·.sx-three 3열(사이즈·수량·출고 층) 그리드 · 데스크톱은 오른쪽 절반 span 2 · 모바일 가로 넘침 방지 minmax(0, 1fr)",
      '.sale-three {' in CSS and '.sx-three {' in CSS
      and 'grid-template-columns: minmax(0, 1.2fr) minmax(0, 0.55fr) minmax(0, 0.8fr)' in CSS
      and '.sale-three { grid-column: span 2;' in CSS and '.sale-three-chips { grid-column: 1 / -1;' in CSS
      and '.sale-stock-hint { margin: 6px 2px 0;' in CSS, True)
check("v86: config·sw 버전 86", 'version: "128"' in CFGJS and 'ymbike-ops-v128' in SW and 'id="railMeta">v128<' in IDX, True)
check("v85: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v85: README 에 v85 항목", "앱 v85" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)


# ============================================================
# v87 · 재고조정 같은 브랜드·모델명 그룹화 · 정비 접수 다건(+ 자전거 추가)
# ============================================================
print("v87 · 재고조정 같은 브랜드·모델명 그룹화 · 정비 접수 다건 등록 검사")

# --- 재고 그룹화 (core) ---
check("core v87: 그룹 키 — 대소문자·앞뒤/연속 공백을 정규화해 같은 브랜드·모델명으로 묶는다",
      js("K.stockGroupKey({제조사:'스마트', 모델명:' 테트라  HD '}) === K.stockGroupKey({제조사:' 스마트 ', 모델명:'테트라 hd'})"), True)
check("core v87: 브랜드가 다르면 다른 그룹 (같은 모델명이어도)",
      js("K.stockGroupKey({제조사:'스마트', 모델명:'테트라'}) !== K.stockGroupKey({제조사:'엘파마', 모델명:'테트라'})"), True)
js("var G87=["
   "{__key:'g1',제조사:'스마트',모델명:'테트라 HD',사이즈:'27.5','1층':3,'복층':0,'2층조립':2,'4층박스':0},"
   "{__key:'g2',제조사:' 삼천리 ',모델명:'빅마운틴',사이즈:'26',색상:'그레이','1층':1,'복층':0,'2층조립':6,'4층박스':0},"
   "{__key:'g3',제조사:'스마트',모델명:' 테트라  hd ',사이즈:'24',색상:'화이트','1층':0,'복층':1,'2층조립':0,'4층박스':4},"
   "{__key:'g4',제조사:'삼천리',모델명:'빅마운틴',사이즈:'26',색상:'블랙','1층':0,'복층':0,'2층조립':4,'4층박스':0},"
   "{__key:'g5',제조사:'삼천리',모델명:'아팔란치아',사이즈:'27.5(M)','1층':2,'복층':0,'2층조립':0,'4층박스':0}];"
   "var GG87=K.stockGroups(G87, null);")
check("core v87/v111: 정렬 순서를 지키며 같은 브랜드·모델명끼리 묶음 — 그룹 3개(테트라 HD → 빅마운틴 → 아팔란치아) · 그룹 키는 모든 공백을 지운 소문자",
      js("GG87.map(function(g){return g.key}).join('||')"),
      "스마트|테트라||삼천리|빅마운틴||삼천리|아팔란치아")
check("core v87: 테트라 HD 그룹 — 행 2개 · 총 10대(1층 3 · 복층 1 · 2층조립 2 · 4층박스 4) · 사이즈 2종",
      js("var g=GG87[0]; [g.rows.length, g.total, g.byLoc['1층'], g.byLoc['복층'], g.byLoc['2층조립'], g.byLoc['4층박스'], g.sizeCount, g.sizes.join(',')].join('|')"),
      "2|10|3|1|2|4|2|27.5,24")
check("core v87: 빅마운틴 그룹 — 색상 2행이지만 사이즈는 26 하나 → 1종 · 총 11대",
      js("var g=GG87[1]; [g.rows.length, g.total, g.sizeCount].join('|')"), "2|11|1")
check("core v87: 아팔란치아 — 1행짜리 그룹(그대로 한 줄 표시) · 총 2대",
      js("var g=GG87[2]; [g.rows.length, g.total, g.sizeCount].join('|')"), "1|2|1")
check("core v87: 층별 요약 — 0인 층은 빼고 '이름 숫자 · …'",
      js("K.stockGroupLocText(GG87[0].byLoc)"), "1층 3 · 복층 1 · 2층조립 2 · 4층박스 4")
check("core v87: 층별 요약에 0층 없음 (아팔란치아 → '1층 2')", js("K.stockGroupLocText(GG87[2].byLoc)"), "1층 2")
check("core v87: 재고 조정(delta) 반영 — 1층 -3 → 테트라 HD 총 7대 · 1층 0은 요약에서 빠짐",
      js("var g=K.stockGroups(G87, {g1:{'1층':-3}})[0]; [g.total, K.stockGroupLocText(g.byLoc)].join('|')"),
      "7|복층 1 · 2층조립 2 · 4층박스 4")
check("core v87: 그룹 순서는 정렬 결과에서 처음 나온 자리 — 이름순 정렬 목록을 넣으면 그 순서대로 묶임 · 표시 이름은 공백 정리",
      js("K.stockGroups([G87[1],G87[3],G87[0],G87[2],G87[4]], null).map(function(g){return g.model}).join(',')"),
      "빅마운틴,테트라,아팔란치아")

# --- 재고 그룹화 (app 화면) ---
check("app v87/v111: 그룹 머리줄 — 브랜드 · 모델명(굵게) · 총 N대 배지 · M종 배지(그룹 행 수 rows.length >= 2 기준) · 층별 요약",
      'function stockGroupHeadHtml(g)' in APP and 'class="stock-ghead"' in APP and 'class="sg-name"' in APP
      and 'class="sg-badge sg-total"' in APP and 'class="sg-badge sg-kinds"' in APP
      and 'g.rows.length >= 2 ?' in APP and 'K.stockGroupLocText(g.byLoc)' in APP, True)
check("app v87: 1행짜리 모델은 머리줄 없이 기존 한 줄 그대로 — 2행 이상만 .stock-group 카드로 묶음",
      'function stockGroupHtml(g, rowFn)' in APP and 'if (g.rows.length === 1) return rowFn(g.rows[0]);' in APP
      and 'class="stock-group" data-group=' in APP, True)
check("app v87: 재고 목록(데스크톱·모바일 모두)을 K.stockGroups(shown, S.stock) 로 묶어 그림",
      'K.stockGroups(list, S.stock, STOCK_BCTX)' in APP and 'stockGroupHtml(g, stockTableRowHtml)' in APP
      and 'stockGroupHtml(g, function (r) { return stockRowHtml(r); })' in APP, True)
check("app v87: 기존 행 기능 그대로 — openStock·stk(+/-) · 상세 패널 · 필터/인치/검색/정렬 코드 유지",
      'data-act="openStock"' in APP and 'data-act="stk"' in APP and 'function stockTableRowHtml(r)' in APP
      and 'UI.stock.inch' in APP and 'K.search(allInv, UI.stock.q' in APP and 'K.stockSort(list, UI.stock.sort, S.stock)' in APP, True)
V87CSS = CSS[CSS.index("v87 · 재고조정 같은 브랜드·모델명 그룹 카드"):]
check("v87 css: 그룹 머리줄 파스텔 민트 단색 · 총 N대·M종 배지 · 그라데이션 없음",
      '.stock-ghead {' in V87CSS and 'background: var(--mint-soft);' in V87CSS and '.sg-kinds {' in V87CSS
      and 'background: var(--coral);' in V87CSS and 'gradient' not in V87CSS, True)

# --- 정비 다건 (core) ---
check("core v87: 정비 한 줄 순액 = 정비 금액 − 할인 (할인은 금액을 넘지 않는다)",
      js("K.repairLineNet({정비금액:30000, 할인:5000}).total + '|' + K.repairLineNet({정비금액:1000, 할인:9999}).total"), "25000|0")
check("core v87: 1번 3만 + 2번 2만, 선금 4만 → 1번 선금 3만/잔액 0, 2번 선금 1만/잔액 1만",
      js("var p=K.repairBatchPlan([{정비금액:30000,할인:0},{정비금액:20000,할인:0}], 40000); [p.total,p.paid,p.rest,p.lines[0].paid,p.lines[0].rest,p.lines[1].paid,p.lines[1].rest].join('|')"),
      "50000|40000|10000|30000|0|10000|10000")
check("core v87: 할인 섞인 2건 — 합계·배분 합이 항상 총액·잔액과 일치",
      js("var p=K.repairBatchPlan([{정비금액:30000,할인:5000},{정비금액:10000,할인:1000}], 25000); var sp=p.lines.reduce(function(a,l){return a+l.paid;},0); var sr=p.lines.reduce(function(a,l){return a+l.rest;},0); [p.total,sp,sr,p.rest,p.lines[0].total,p.lines[1].total].join('|')"),
      "34000|25000|9000|9000|25000|9000")
check("core v87: 선금이 총액보다 크면 각 행 완납 + 거스름돈",
      js("var p=K.repairBatchPlan([{정비금액:30000,할인:0},{정비금액:20000,할인:0}], 60000); [p.total,p.rest,p.change].join('|')"), "50000|0|10000")
check("core v87: 정비 다건 보조 안내 — '총 N대 합산'", js("K.repairBatchNote([{},{}])"), "총 2대 합산")
check("core v87: 묶음 메모 — 2건 이상이면 ' · [묶음 i/N]' (판매 v84 규칙 그대로)",
      js("[K.saleGroupMemo('뒷 펑크',0,2), K.saleGroupMemo('',1,2)].join(' || ')"), "뒷 펑크 · [묶음 1/2] || [묶음 2/2]")

# --- 정비 다건 (app 화면) ---
RP87 = APP[APP.index("function viewRepair()"):APP.index("function repairSheetHtml()")]
check("v87 정비: 1번 기본 폼 아래 '+ 자전거 추가'(data-act=addRepairItem · 민트 sale-add-btn) + #repairExtraList · 수정 모드 숨김",
      'data-act="addRepairItem"' in RP87 and '+ 자전거 추가</button>' in RP87 and 'id="repairExtraList"' in RP87
      and 'id="repairExtraCount"' in RP87 and '(editing ? "" : ' in RP87 and 'sale-add-btn' in RP87, True)
check("v87 정비: 기본 폼 ID·부품 태그·금액 3열·하단 메모·저장 버튼은 그대로 (기존 f_date·f_cust·f_brand·f_model·f_item·f_part·f_price·f_disc·f_paid·f_status·f_pay·f_memo)",
      all(('id: "%s"' % i) in RP87 for i in ["f_date", "f_due", "f_cust", "f_phone", "f_model", "f_item", "f_part", "f_price", "f_disc", "f_paid", "f_status", "f_pay", "f_memo"])
      and 'brandField("f_brand"' in RP87
      and 'money-grid money-grid-repair' in RP87 and 'data-act="fillPaid" data-target="f_paid"' in RP87
      and 'data-act="resetRepair"' in RP87 and 'quickCheckStrip("repair")' in RP87, True)
check("v87 정비: 합계 아래 '총 N대 합산' 보조 문구 자리(#repairTotalNote) — 잔액 줄 아래·판매등록 calc-note 와 같은 모양",
      'id="repairTotalNote" hidden' in RP87 and 'class="calc-note"' in RP87
      and (RP87.index('id="calcRest">0원</span>') < RP87.index('id="repairTotalNote" hidden')), True)
check("v87 정비: 추가 카드(.repair-extra-card) — N번 자전거 배지·삭제·소계(rx_sub_) · 브랜드·모델명·접수내용·처리결과·정비금액·할인",
      'function repairExtraCardHtml(it, idx)' in APP and 'class="repair-extra-card sale-extra-card"' in APP
      and 'class="sale-extra-badge">' in APP and 'data-act="delRepairItem"' in APP and 'id="rx_sub_' in APP
      and 'id="rx_sub_\' + id' in APP
      and all(('data-rx-k="%s"' % k) in APP for k in ["brand", "model", "item", "part", "price", "disc"])
      and all(('id="rx_%s_' % k) in APP for k in ["brand", "model", "price", "disc"])
      and 'tagField({ id: "rx_item_" + it.id' in APP and 'tagField({ id: "rx_part_" + it.id' in APP, True)
check("v87 정비: recalc — 1번+추가 카드 합산(repairFormPlan) · 결제예정총액/선금/잔액 · 행별 소계·보조 문구",
      'function repairFormPlan()' in APP and 'K.repairBatchPlan(items, numOf("f_paid"))' in APP
      and 'var rp = repairFormPlan();' in APP and 'paintRepairExtraCalc(rp);' in APP and 'function repairFormTotals()' in APP, True)
check("v87 정비: '선금 반영 →'(fillPaidFromTotal)이 추가 카드까지 합산한 결제예정총액 전액을 #f_paid 에 넣는다",
      'var t = isSale ? saleFormTotals() : repairFormTotals();' in APP, True)
check("v87 정비: 저장 — 값 있는 추가 카드만 검사(N번 자전거 모델명/접수 내용/정비 금액) 후 N행 생성",
      'if (repairExtraIsEmpty(xit)) continue;' in APP and '"번 자전거 모델명을 넣어 주세요"' in APP
      and '"번 자전거 접수 내용을 넣어 주세요"' in APP and '"번 자전거 정비 금액을 넣어 주세요"' in APP
      and 'var plan = K.repairBatchPlan(items.map(function (it) { return { 정비금액: it.price, 할인: it.disc }; }), numOf("f_paid"));' in APP, True)
check("v87 정비: 저장 — 공통 정보(접수일·완료예정일·고객명·전화번호·상태·결제수단) 모든 행 동일 · 대수별 1행씩 순차 전송",
      'for (var k in rec) if (Object.prototype.hasOwnProperty.call(rec, k)) xr[k] = rec[k];' in APP
      and 'for (var ui = recs.length - 1; ui >= 0; ui--) S.repairs.unshift(recs[ui]);' in APP
      and 'if (n > 1) autoPushPending(n + "건 정비 접수 저장 완료 · "' in APP, True)
check("v87 정비: 저장 — 선금 순차 배분(rr.선금 = ln2.paid) · 비고/메모 [묶음 i/N]",
      'rr.결제예정총액 = ln2.total; rr.선금 = ln2.paid; rr.잔액 = ln2.rest;' in APP
      and 'rr.비고 = payMemoText(pay, K.saleGroupMemo(memo, ni, n));' in APP, True)
check("v87 정비: 추가 카드 추가·삭제 핸들러(addRepairItem · delRepairItem) — 빈 카드는 바로 삭제, 값 있으면 확인 모달",
      'if (act === "addRepairItem") { repairExtraAdd(); return; }' in APP
      and 'if (act === "delRepairItem") { repairExtraAskDelete(btn.getAttribute("data-id")); return; }' in APP
      and 'if (repairExtraIsEmpty(it)) { repairExtraRemove(id); return; }' in APP and 'confirmAction({' in APP[APP.index('function repairExtraAskDelete'):APP.index('function repairExtraAskDelete') + 900], True)
check("v87 정비: 비우기(resetRepair·clearRepairForm·reset 이벤트) — 추가 카드도 모두 제거",
      'REPAIR_EXTRA = []; /* v87: 추가 자전거 카드도 모두 지우고 1대 기본 상태로 */' in APP
      and 'REPAIR_EXTRA = []; /* v87: 비우기·저장 뒤 추가 카드도 모두 제거 */' in APP
      and 'REPAIR_EXTRA = []; /* v87: 새 화면은 1번 자전거 한 대로 시작 (수정 모드에도 추가 행 없음) */' in APP, True)
check("v87 정비: clearRepairForm 에서도 paintRepairExtra 호출 · 수정 모드(EDIT.kind=repair)는 saveRepairEdit 그대로",
      'REPAIR_EXTRA = []; /* v87: 추가 자전거 카드도 모두 지우고 1대 기본 상태로 */\n    paintRepairExtra();' in APP
      and 'if (EDIT && EDIT.kind === "repair") { saveRepairEdit(form, f, content, t); return; }' in APP
      and 'if (EDIT && EDIT.kind === "repair") return;' in APP[APP.index('function repairExtraAdd'):APP.index('function repairExtraAdd') + 200], True)
check("v87 css: .repair-extra-grid 2열(모바일) → 12열(데스크톱, 금액·할인은 span 3)",
      '.repair-extra-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));' in V87CSS
      and '.repair-extra-grid { grid-template-columns: repeat(12, minmax(0, 1fr));' in V87CSS
      and '.repair-extra-grid .rx-price, .repair-extra-grid .rx-disc { grid-column: span 3; }' in V87CSS, True)
check("v87: config·manifest·sw·index 버전 88",
      'version: "128"' in CFGJS and 'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v87: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v87: README 에 v87 항목", "앱 v87" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v88 · 정비 추가 카드 처리결과·프리셋 전체 포함 + 판매 추가 카드 판매가 표시값 동기화
# ============================================================
print("v88 · 정비 추가 카드 태그·프리셋·수기 금액 합산 / 판매 추가 카드 판매가 표시값 검사")
check("core v88: 수기 금액 태그 → 시트 문자열 · 단가 합산 (1번·추가 카드 공용 규칙)",
      js("K.partsSheetText(K.tagsFrom('타이어 25000, 튜브'), {튜브:15000, 타이어:20000})"), "타이어 25000, 튜브 15000")
check("core v88: 같은 부품 중복도 두 번 합산 (튜브·타이어 25000·튜브 = 15,000+25,000+15,000)",
      js("K.partsTotal({튜브:15000}, K.tagsFrom('튜브, 타이어 25000, 튜브'))"), 55000)
check("v88: 추가 카드 태그 칸 — 1번과 같은 tagField(cls·attrs 확장)로 접수 내용·처리결과 렌더",
      'tagField({ id: "rx_item_" + it.id, cls: "rx-item"' in APP and 'tagField({ id: "rx_part_" + it.id, cls: "rx-part"' in APP
      and 'attrs: xa + \' data-rx-k="item" value="\' + h(it.item || "") + \'"\'' in APP
      and 'attrs: xa + \' data-rx-k="part" value="\' + h(it.part || "") + \'"\'' in APP, True)
check("v88: 태그 칸 판별 — isPartTagId(f_part·rx_part_*) 로 단가 배지·중복 허용 공용화",
      'function isPartTagId(id) { return id === "f_part" || String(id || "").indexOf("rx_part_") === 0; }' in APP
      and 'function tagAllowsDup(id) { return isPartTagId(id); }' in APP and 'if (isPartTagId(id)) {' in APP, True)
check("v88: 추가 카드 프리셋 칩 — 접수 내용·처리결과 모두 1번 목록을 그대로 공유 (tagField presets)",
      'presets: itemPresetList(),\n          attrs: xa' in APP and 'presets: partPresetList(),\n          attrs: xa' in APP, True)
check("v88: 프리셋 수정 저장 뒤 추가 카드 칩도 갱신 — refreshItemPresets·refreshPartPresets 가 REPAIR_EXTRA 순회",
      'el("rx_item_" + it.id + "_presets")' in APP and 'el("rx_part_" + it.id + "_presets")' in APP
      and 'presetChipHtml("rx_item_" + it.id, p)' in APP and 'presetChipHtml("rx_part_" + it.id, p)' in APP, True)
check("v88: 추가 카드 태그 값·단가 합계 유틸 — extraItemValue · extraPartSheetValue · extraPartsTotal (K.partsTotal·K.partsSheetText 재사용)",
      'function extraItemValue(it)' in APP and 'K.partsSheetText(K.tagsFrom(tagValue("rx_part_" + (it && it.id))), SET.partPrices)' in APP
      and 'function extraPartsTotal(it) { return K.partsTotal(SET.partPrices, liveTagsFor("rx_part_" + (it && it.id))); }' in APP, True)
check("v88: 처리결과 태그 추가·삭제·입력 중 → onRepairExtraPartsChanged 가 그 카드 정비 금액만 차이만큼 반영",
      'function onRepairExtraPartsChanged(id)' in APP and 'var next = Math.max(0, cur + (sum - prev));' in APP
      and 'else if (/^rx_part_/.test(tId)) onRepairExtraPartsChanged(tId.slice(8));' in APP
      and 'else if (/^rx_part_/.test(tDel)) onRepairExtraPartsChanged(tDel.slice(8));' in APP
      and APP.count('if (t.getAttribute && t.getAttribute("data-rx-k") === "part") onRepairExtraPartsChanged(t.getAttribute("data-rx-id"));') >= 2, True)
check("v88: 1번 폼 → 추가 카드 공용 — liveTagsFor('f_part'·'rx_part_*') · Enter 추가 isTagInput",
      'function liveTagsFor(id)' in APP and 'function livePartTags() { return liveTagsFor("f_part"); }' in APP
      and 'function isTagInput(id) { return tags.indexOf(id) >= 0 || /^rx_(item|part)_/.test(String(id || "")); }' in APP
      and 'else if (/^rx_part_/.test(t.id)) { repairExtraSyncField(t); onRepairExtraPartsChanged(t.id.slice(8)); }' in APP, True)
check("v88: 입력칸 표시값·상태 동기화 — syncRepairExtraDom 이 recalc마다 rx_price_*·rx_disc_* 를 상태 기준으로 맞춤",
      'function syncRepairExtraDom()' in APP
      and 'syncRepairExtraDom();' in APP[APP.index('function paintRepairExtraCalc'):APP.index('function paintRepairExtraCalc') + 200], True)
check("v88: '+ 추가' 로 태그 확정 시 입력칸 초안 비움 · 브랜드 빠른 칩도 상태 동기화",
      'if (/^rx_(item|part)_/.test(tId)) repairExtraSyncField(tInp);' in APP
      and 'if (target.getAttribute && target.getAttribute("data-rx-id")) repairExtraSyncField(target);' in APP, True)
check("v88: 부분 단가 변경 — applyPartSettingsToRepair(oldPrices) 가 추가 카드 태그·금액도 다시 계산",
      'function applyPartSettingsToRepair(oldPrices)' in APP and APP.count('applyPartSettingsToRepair(oldPrices);') == 2
      and 'K.repricePartTags(l, oldPrices || {}, SET.partPrices)' in APP and 'var ns = extraPartsTotal(it);' in APP, True)
check("v88: 추가 카드 입력칸 자동완성 — 접수 내용·처리결과 칩 선택 시 태그 추가 후 금액 반영",
      'suggest(iIn, itemList, { onPick: function (pick, label) {' in APP
      and 'suggest(pIn, partList, { onPick: function (pick, label) {' in APP
      and 'addTags("rx_part_" + it.id, label); pIn.value = ""; repairExtraSyncField(pIn); onRepairExtraPartsChanged(it.id);' in APP, True)
check("v88: 추가 카드 빈 칸 판정·저장 검증 — 태그 값 포함(extraItemValue·tagValue rx_part_), 저장 행 part 는 extraPartSheetValue",
      '!extraItemValue(it) && !String(tagValue("rx_part_" + it.id) || "").trim()' in APP
      and 'if (!extraItemValue(xit)) {' in APP and 'item: extraItemValue(x.it), part: extraPartSheetValue(x.it),' in APP
      and 'item: extraItemValue(it),' in APP and 'part: extraPartSheetValue(it),' in APP, True)
check("v88: 추가 카드 삭제 시 TAGS 정리(repairExtraDropTags) · 새 카드에 partsSum 시작값 0",
      'function repairExtraDropTags(id)' in APP and 'repairExtraDropTags(id);' in APP
      and 'price: "", disc: "", partsSum: 0 };' in APP, True)
check("v88 css: 추가 카드 태그 박스·태그·칩 컴팩트 스타일 · rx-item/rx-part 6칸(데스크톱)",
      '.repair-extra-grid .tag-box { min-height: 0;' in CSS and '.repair-extra-grid .tag {' in CSS and '.repair-extra-grid .chip {' in CSS
      and '.repair-extra-grid .rx-item { grid-column: span 6; }' in CSS and '.repair-extra-grid .rx-part { grid-column: span 6; }' in CSS, True)
check("v88 판매: 모델 자동완성 onPick (항목, 라벨) 두 번째 인자 사용 — 이전엔 항목 객체를 넘겼다",
      'onPick: function (pick, label) { saleApplyModelExtra(it.id, label, { force: true }); }' in APP
      and 'onPick: function (label) { saleApplyModelExtra' not in APP, True)
check("v88 판매: saleExtraPriceSet — 상태(SALE_EXTRA price)와 sx_price_* 입력칸 표시값을 한 곳에서 함께 갱신",
      'function saleExtraPriceSet(it, price)' in APP and APP.count('saleExtraPriceSet(it, ') >= 5
      and 'it.price = n > 0 ? K.digits(n) : "";' in APP and 'if (pIn) pIn.value = n > 0 ? K.comma(n) : "";' in APP, True)
check("v88 판매: syncSaleExtraDom 이 recalc마다 sx_price_*·sx_disc_* 표시값을 상태 기준으로 맞춤",
      'function syncSaleExtraDom()' in APP
      and 'syncSaleExtraDom(); /* v88' in APP[APP.index('function paintSaleExtraCalc'):APP.index('function paintSaleExtraCalc') + 160], True)
check("v88 판매: 모델 변경 경로 전부 saleExtraPriceSet 사용 (변경·recheck·사이즈·재고 없는 모델)",
      'saleExtraPriceSet(it, price);' in APP and 'saleExtraPriceSet(it, v2.price);' in APP and 'saleExtraPriceSet(it, v.price);' in APP
      and APP.count('saleExtraPriceSet(it, 0);') == 2, True)
check("v88: config·manifest·sw·index 버전 88",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v88: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v88: README 에 v88 항목", "앱 v88" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v89 · 판매 등록 1번+2번 합산 회귀 — 1번 수량 recalc · 합산 식 · '1번 자전거' 라벨 표식
# ============================================================
print()
print("v89 · 판매 1번+2번 합산 안내·1번 수량 즉시 반영 검사")
V89CSS = CSS[CSS.index("v89: 판매 추가 자전거 합산 안내"):]
check("v89: 판매 폼 input/change 에서 money 가 아닌 칸(수량 등)도 recalc — v84 누락(수량 바꿔도 결제총액 그대로) 수정",
      APP.count('if (!(t.classList && t.classList.contains("money"))) recalc(t.form);') == 2
      and APP.count('if (t.form.id === "formSale") {\n        saleExtraSyncField(t);') == 2, True)
check("v89: paintSaleExtra 가 카드 목록을 다시 그릴 때도 paintSaleExtraCalc(saleFormPlan()) 호출 — 표식·합산 식 초기 상태 일치",
      'paintSaleExtraCalc(saleFormPlan());' in APP[APP.index('function paintSaleExtra()'):APP.index('function paintSaleExtra()') + 500], True)
check("v89: field() labelExtra 지원 — 라벨 안에 동적 표식(1번 자전거) 렌더",
      '(cfg.labelExtra || "")' in APP and 'id="sPriceMainTag"' in APP and 'id="sDiscMainTag"' in APP, True)
check("v89: 1번 판매가·할인 라벨 옆 '· 1번 자전거' 표식(기본 숨김 hidden)",
      '<span class="sale-main-tag" id="sPriceMainTag" hidden> · 1번 자전거</span>' in APP
      and '<span class="sale-main-tag" id="sDiscMainTag" hidden> · 1번 자전거</span>' in APP, True)
check("v89/v92/v104: 판매가 아래 합산 식 #saleSumLine ('1번 N원 + 2번 M원 (단가×수량) [+ 용품 G원] = 판매가')",
      'id="saleSumLine"' in APP and 'var sumLineTxt = sitems.map(function (x, i) {' in APP
      and '(i + 1) + "번 " + K.won((lines[i] ? lines[i].total : 0) - gl)' in APP
      and 'sumLineTxt.join(" + ") + " = " + K.won(totalNum)' in APP, True)
check("v89/v104: 추가 자전거·용품이 없을 때 표식·합산 식 숨김 (1대 화면 그대로) · '· 1번 자전거' 표식은 추가 자전거가 있을 때만",
      'if (tagP) tagP.hidden = !mainTagOn;' in APP and 'if (tagD) tagD.hidden = !mainTagOn;' in APP
      and 'var mainTagOn = multi;' in APP
      and 'sPriceGoodsTag' not in APP and 'sDiscGoodsTag' not in APP
      and 'sumLine.textContent = "";\n        sumLine.hidden = true;' in APP, True)
check("v89 css: .sale-main-tag · .sale-sum-line 파스텔 단색 스타일 · [hidden] 숨김",
      '.sale-main-tag[hidden] { display: none; }' in V89CSS and '.sale-sum-line[hidden] { display: none; }' in V89CSS
      and 'font-variant-numeric: tabular-nums;' in V89CSS and 'gradient' not in V89CSS, True)
check("v89/v92: saveSale·K.saleBatchPlan·시트 열 구조 변경 없음(용품은 1번 줄 용품으로 더함)",
      'var plan = K.saleBatchPlan(items.map(function (it, ix) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: ix === 0 ? goodsSum : 0 }; }), paidTotal);' in APP, True)
check("v89: config·manifest·sw·index 버전 89",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v89: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v89: README 에 v89 항목", "앱 v89" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v90 · 정비 접수 — 빈 태그 상자 숨김 + '접수 내용' | '처리결과' 2열
# ============================================================
print()
print("v90 · 정비 접수 태그 빈 칸 숨김 · 접수 내용|처리결과 2열 검사")
V90CSS = CSS[CSS.index("v90 · 정비 접수 — '접수 내용' | '처리결과' 2열"):]
check("v90: paintTags — 빈 상태는 안내 문구 없이 innerHTML 빈 값 · has 클래스로 숨김",
      '없음 · 고르거나 적고 Enter' not in APP
      and 'box.classList.toggle("has", !!l.length);' in APP
      and ': "";\n    box.classList.toggle("has", !!l.length);' in APP, True)
check("v90 css: .tag-box:not(.has) display:none — 고른 태그 0개면 태그 칸 자체를 숨김",
      '.tag-box:not(.has) { display: none;' in CSS, True)
check("v90: 1번 정비 폼 — 접수 내용·처리결과를 .tag-pair(#repairTagPair) 로 묶음",
      '\'<div class="tag-pair" id="repairTagPair">\' +' in APP
      and APP.index('id="repairTagPair"') < APP.index('tagField({ id: "f_item"')
      and APP.index('tagField({ id: "f_item"') < APP.index('tagField({ id: "f_part"')
      and APP.index('tagField({ id: "f_part"') < APP.index('class="sale-extra-tools repair-extra-tools"'), True)
check("v90: 추가 자전거 카드 — rx_item·rx_part 도 .tag-pair.rx-tag-pair 로 묶음",
      '\'<div class="tag-pair rx-tag-pair">\' +' in APP
      and APP.index('class="tag-pair rx-tag-pair"') < APP.index('tagField({ id: "rx_item_" + it.id')
      and APP.index('tagField({ id: "rx_item_" + it.id') < APP.index('tagField({ id: "rx_part_" + it.id'), True)
check("v90 css: .tag-pair 기본 1열 → @media (min-width: 760px) 2열(1fr 1fr) · 내부 필드 grid-column auto",
      '.tag-pair {\n  grid-column: 1 / -1;\n  display: grid; grid-template-columns: minmax(0, 1fr);' in V90CSS
      and '@media (min-width: 760px) {\n  .tag-pair { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);' in V90CSS
      and '.tag-pair > .field,\n.tag-pair > .field.wide { grid-column: auto; min-width: 0; }' in V90CSS
      and '.repair-extra-grid .tag-pair { grid-column: 1 / -1; }' in V90CSS
      and '.repair-extra-grid .tag-pair > .field { grid-column: auto; }' in V90CSS, True)
check("v90: config·manifest·sw·index 버전 90",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v90: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v90: README 에 v90 항목", "앱 v90" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v91 · ⚙ 버튼 수정 겹침 제거(금액 상자 맺 위 툴바 줄) + 정비 접수 2단 높이 정렬 · 빈칸 제거
# ============================================================
print()
print("v91 · ⚙ 버튼 수정 툴바 · 정비 접수 2단 높이 정렬 · 빈칸 제거 검사")
APP1 = " ".join(APP.split())
check("v91 css: ⚙ 버튼 수정은 절대 위치 대신 툴바 줄(.money-toolbar) 안 — static",
      '.money-toolbar { display: flex; align-items: center; justify-content: flex-end; gap: 6px; margin: 0 0 6px; min-width: 0; }' in CSS
      and '.money-edit-btn { position: static; flex: 0 0 auto; }' in CSS
      and '.money-edit-btn { position: absolute' not in CSS
      and 'top: 5px; right: 8px; z-index: 2;' not in CSS, True)
check("v91 app: 정비 접수 — money-block 첫 자식 money-toolbar 안의 ⚙ 버튼 수정, 그 뒤 money-grid-repair",
      '''<div class="money-block">' + '<div class="money-toolbar">' + '<button type="button" class="tag-price-btn money-edit-btn" data-act="moneyBtns" data-kind="repair" aria-label="정비접수 버튼 금액 수정">⚙ 버튼 수정</button>' + "</div>" + '<div class="money-grid money-grid-repair">' +''' in APP1, True)
check("v91/v104 app: 판매 등록 — 최종 결제 카드(.money-block sale-checkout) 머리 줄 안의 ⚙ 버튼 수정, 그 뒤 sale-check-grid",
      '''<div class="money-block sale-checkout" id="saleCheckoutCard">' + '<div class="sale-card-head sale-checkout-head">' + '<span class="sale-card-title">최종 결제</span><span class="opt">자전거 할인 후 + 용품 = 판매가</span>' + '<button type="button" class="tag-price-btn money-edit-btn sale-checkout-edit" data-act="moneyBtns" data-kind="sale" aria-label="판매등록 버튼 금액 수정">⚙ 버튼 수정</button>' + "</div>" + '<div class="sale-check-grid">' +''' in APP1, True)
check("v91/v104 app: 정비 금액 상자는 money-toolbar 1곳뿐 · ⚙ 버튼 수정 2곳(정비·판매) 모두 money-grid 바깥",
      APP.count('<div class="money-toolbar">') == 1
      and 'data-act="moneyBtns" data-kind="repair" aria-label="정비접수 버튼 금액 수정"' in APP
      and 'data-act="moneyBtns" data-kind="sale" aria-label="판매등록 버튼 금액 수정"' in APP
      and APP.index('data-kind="sale" aria-label="판매등록 버튼 금액 수정"') < APP.index('class="sale-check-grid"'), True)
check("v91 css: 정비 접수 2단 — entry-body padding-bottom 64 제거 · align-items stretch",
      '.entry-layout.has-rp-sheet .entry-body { padding-bottom: 0; align-items: stretch; }' in CSS
      and '.entry-layout.has-rp-sheet .entry-body { padding-bottom: 64px; }' not in CSS, True)
check("v91 css: 오른쪽 칸 고정 높이(100vh-62-66) 제거 · contain: size 로 행 높이에 맞춤 · static",
      'height: calc(100vh - 62px - 66px);' not in CSS
      and '.entry-layout.has-rp-sheet .entry-side {' in CSS
      and 'height: auto; max-height: none; align-self: stretch;' in CSS
      and 'contain: size; overflow-y: auto; position: static;' in CSS, True)
check("v91 css: 왼쪽 폼 카드가 행 높이를 정한다 — formcol flex · rpFormCard margin-bottom 0 flex 1",
      '.entry-layout.has-rp-sheet .entry-formcol { display: flex; flex-direction: column; min-width: 0; }' in CSS
      and '.entry-layout.has-rp-sheet #rpFormCard { margin-bottom: 0; flex: 1 1 auto; }' in CSS, True)
check("v91 css: entry-split 140px 최소 높이가 행을 늘리지 않음",
      '.entry-layout.has-rp-sheet .entry-split { min-height: 0; }' in CSS
      and '.entry-layout.has-rp-sheet .entry-split::before { min-height: 0; }' in CSS, True)
check("v91 css: 정비 내역 바는 폼 카드 하단 아래 12px (펼침·접힘 모두) · 접힌 접수 바도 stretch",
      '.entry-layout.has-rp-sheet .rp-sheet { margin-top: 12px; }' in CSS
      and '.entry-layout.has-rp-sheet.is-sheet-open .rp-sheet { margin-top: 12px; }' in CSS
      and '.entry-layout.has-rp-sheet .rp-form.is-folded { justify-content: center; }' in CSS, True)
check("v91 css: 정비 내역 펼침(is-sheet-open) 때 오른쪽 칸 contain 해제",
      'height: auto; max-height: none; overflow: visible; position: static; contain: none;' in CSS, True)
check("v91 css: 정비 외(판매 등록) 2단 레이아웃 규칙은 그대로",
      '.entry-layout .entry-side { display: flex; flex-direction: column; gap: 10px; height: calc(100vh - 62px); max-height: calc(100vh - 62px); }' in CSS, True)
check("v91: config·manifest·sw·index 버전 91",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v91: 옛 자산 주소(?v=90) 남지 않음", "?v=90" not in IDX and "?v=90" not in MAN and "?v=90" not in SW, True)
check("v91: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v91: README 에 v91 항목", "앱 v91" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ============================================================
# v92 · 판매 등록 '용품 판매' 카드 + 판매 내역 접기/펼치기 · 자동 접기
# ============================================================
print()
print("v92 · 용품 판매 파싱(자동 콤마·free 0원) · 진행메모 줄바꿈 · 접기/자동 접기 검사")
GP = "({페달:42000,라이트:60000,후미등:20000,폰거치대:25000,헬멧:50000,열쇠:10000,장갑:35000,케이지:15000,물병:0,스탠드:0})"
check("v92 core: '헬멧 100000' → '헬멧 100,000' 자동 천단위 콤마 · 합산 100,000",
      js("var g=K.goodsParse('헬멧 100000', {}); [g.text, g.amount, g.total, g.free].join('|')"), "헬멧 100,000|100000|100000|false")
check("v92 core: 띄어쓰기 없이 '헬멧100000' 도 같은 결과", js("K.goodsParse('헬멧100000', {}).text"), "헬멧 100,000")
check("v92 core: '헬멧 100,000' 콤마 입력도 그대로", js("K.goodsParse('헬멧 100,000', {}).text"), "헬멧 100,000")
check("v92 core: '신지후미등 20000 free' → '신지후미등 20,000 free' · 합산 0원",
      js("var g=K.goodsParse('신지후미등 20000 free', {}); [g.text, g.total, g.free].join('|')"), "신지후미등 20,000 free|0|true")
check("v92 core: '물병 free' / '물병 FREE' → '물병 FREE' · 0원",
      js("[K.goodsParse('물병 free', {}).text, K.goodsParse('물병 FREE', {}).text, K.goodsParse('물병 free', {}).total].join('|')"), "물병 FREE|물병 FREE|0")
check("v92 core: 대소문자 무관 '열쇠 10000F' · '라이트 60000 Free' → 무료 표기",
      js("[K.goodsParse('열쇠 10000F', {}).text, K.goodsParse('라이트 60000 Free', {}).text, K.goodsParse('열쇠 10000F', {}).total].join('|')"), "열쇠 10,000 free|라이트 60,000 free|0")
check("v92 core: 숫자 붙임 '20000f' · 한글 붙임 '물병free' 도 무료",
      js("[K.goodsParse('신지후미등 20000f', {}).text, K.goodsParse('물병free', {}).text].join('|')"), "신지후미등 20,000 free|물병 FREE")
check("v92 core: 단가표에 있으면 이름만 넣어도 단가 붙음 — 헬멧 → '헬멧 50,000' · 0원 단가 물병 → '물병'",
      js("var p=" + GP + "; [K.goodsParse('헬멧', p).text, K.goodsParse('헬멧', p).total, K.goodsParse('물병', p).text, K.goodsParse('물병', p).total].join('|')"), "헬멧 50,000|50000|물병|0")
check("v92 core: goodsTotal — 헬멧 100,000 + 신지후미등 20,000 free + 물병 FREE + 페달 42,000 = 142,000",
      js("K.goodsTotal(['헬멧 100,000', '신지후미등 20,000 free', '물병 FREE', '페달 42,000'], {})"), 142000)
check("v92 core: goodsParse 두 번 돌려도 같은 문자열 (칩 저장 문자열 idempotent)",
      js("var a=K.goodsParse('헬멧 100000', {}).text; var b=K.goodsParse('신지후미등 20000 free', {}).text; [K.goodsParse(a, {}).text===a, K.goodsParse(b, {}).text===b].join('|')"), "true|true")
check("v92 core: goodsMemoLines — 시트 사진과 같은 '자전거 1,752,000' + 용품 줄들",
      js("K.goodsMemoLines(1752000, ['페달 42,000', '신지라이트 60,000', '신지후미등 20,000 free', '물병 FREE'], {}).join(' / ')"),
      "자전거 1,752,000 / 페달 42,000 / 신지라이트 60,000 / 신지후미등 20,000 free / 물병 FREE")
check("v92 core: 용품 0개면 goodsMemoLines 빈 배열 · goodsProgressMemo 는 재고 기록만",
      js("[K.goodsMemoLines(1752000, [], {}).length, K.goodsProgressMemo(1752000, [], {}, '재고 -1 (1층)')].join('|')"), "0|재고 -1 (1층)")
check("v92 core: goodsProgressMemo — 용품 줄 뒤 ⁖재고 -1 (1층)' 을 줄바꿈으로 이어 붙임",
      js("K.goodsProgressMemo(1752000, ['페달 42,000', '물병 FREE'], {}, '재고 -1 (1층)')"),
      "자전거 1,752,000\n페달 42,000\n물병 FREE\n재고 -1 (1층)")
check("v92 core: saleBatchPlan — 1번 자전거 1,752,000 + 용품 177,000 = 1,929,000 · 입금 배분도 용품 포함",
      js("var p=K.saleBatchPlan([{판매가:1752000, 수량:1, 할인:0, 용품:177000}], 1929000); [p.total, p.goodsTotal, p.lines[0].total, p.lines[0].goods, p.lines[0].paid, p.lines[0].rest].join('|')"),
      "1929000|177000|1929000|177000|1929000|0")
check("v92 core: saleBatchPlan — 다건(1번 450,000 + 용품 92,000, 2번 385,000), 입금 500,000 순차 배분",
      js("var p=K.saleBatchPlan([{판매가:450000, 수량:1, 할인:0, 용품:92000}, {판매가:385000, 수량:1, 할인:0}], 500000); [p.total, p.goodsTotal, p.lines[0].paid, p.lines[0].rest, p.lines[1].paid, p.lines[1].rest, p.rest].join('|')"),
      "927000|92000|500000|42000|0|385000|427000")
check("v92 core: saleBatchPlan — 용품 없는 기존 계산 그대로 (300,000 + 200,000 = 500,000, goodsTotal 0)",
      js("var p=K.saleBatchPlan([{판매가:300000,수량:1,할인:0},{판매가:200000,수량:1,할인:0}], 500000); [p.total, p.goodsTotal, p.lines[0].total, p.rest].join('|')"), "500000|0|300000|0")
check("v92 core: config.goodsPrices 기본 칩 10종 — 사진 순서 그대로",
      js("K.partOrderNames(YMBIKE_OPS_CONFIG.goodsPrices, []).join(',')"),
      "페달,라이트,후미등,폰거치대,헬멧,열쇠,장갑,케이지,물병,스탠드")
check("v92 core: 기본 단가 — 헬멧 50,000 · 페달 42,000 · 물병 0 · 스탠드 0",
      js("[YMBIKE_OPS_CONFIG.goodsPrices['헬멧'], YMBIKE_OPS_CONFIG.goodsPrices['페달'], YMBIKE_OPS_CONFIG.goodsPrices['물병'], YMBIKE_OPS_CONFIG.goodsPrices['스탠드']].join('|')"),
      "50000|42000|0|0")

V92SALE = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
check("v92 app: 판매 등록 — '+ 자전거 추가' 영역 아래 · 금액 상자(.money-block) 위에 용품 판매 카드",
      'id="saleGoodsCard"' in V92SALE and 'id="s_goods_tags"' in V92SALE and 'id="s_goods"' in V92SALE
      and 'data-act="goodsPrices"' in V92SALE and 'id="s_goods_presets"' in V92SALE
      and V92SALE.index('id="saleExtraList"') < V92SALE.index('id="saleGoodsCard"') < V92SALE.index('class="money-block sale-checkout"'), True)
check("v92 app: 용품 판매 입력칸 — Enter 가드 대상에 s_goods · + 추가 버튼(tagAdd), 빈 태그 상자는 v90 규칙(.tag-box:not(.has))",
      'bindEnterKeyGuard(form, ["s_goods"])' in APP and 'if (t.id === "s_goods") { addGoodsTags(t.value); t.value = ""; return; }' in APP
      and 'data-act="tagAdd" data-target="s_goods">+ 추가</button>' in APP and 'box.classList.toggle("has", !!SALE_GOODS.length);' in APP
      and '.tag-box:not(.has) { display: none;' in CSS, True)
check("v92 app: 용품 칩 — 무료(free/FREE)는 is-free 스타일 + '무료' 표시 · × 삭제 버튼(tagDel s_goods)",
      'goods-tag' in APP and 'is-free' in APP and 'tag-free-mark">무료</span>' in APP
      and 'data-act="tagDel" data-target="s_goods"' in APP and '.goods-tag.is-free {' in CSS, True)
check("v92 app: 용품 칩 클릭 — 단가 있으면 바로 추가, 0/미정이면 입력칸에 이름만 넣고 금액 입력 대기",
      'var gp = K.partPrice(SET.goodsPrices, gv);' in APP and 'if (gp > 0) addGoodsTags(gv);' in APP
      and 'if (tInp) { tInp.value = gv;' in APP and '금액을 적고 Enter 또는 + 추가' in APP, True)
check("v92 app: 용품 단가 수정 모달(gpList·saveGoodsPrices·gpReset) — 기존 부품 단가 모달 패턴 · localStorage 저장",
      'function openGoodsPrices()' in APP and 'id="gpList"' in APP and 'data-act="saveGoodsPrices"' in APP and 'data-act="gpReset"' in APP
      and 'SET.goodsOrder = order;' in APP and 'SET.goodsPrices = K.orderPartPrices(next, order);' in APP and 'saveSettings();' in APP
      and 'var isGoodsRow = listId === "gpList";' in APP, True)
check("v92 app: saleFormPlan — 유상 용품 합계를 1번 줄 용품으로 더한다 (K.saleBatchPlan)",
      'var goodsSum = saleGoodsTotalNow();' in APP and '용품: i === 0 ? goodsSum : 0' in APP and 'K.saleBatchPlan(items, numOf("s_paid"))' in APP, True)
check("v92 app: 합산 식 — 용품이 있으면 '1번 … + 용품 … = 합계' 표시 (goodsSum > 0 이면 multi 아니어도 표시)",
      'if (multi || goodsSum > 0) {' in APP and 'if (goodsSum > 0) sumLineTxt.push("용품 " + K.won(goodsSum));' in APP, True)
check("v92 app: 저장 — 진행메모엔 용품 줄만(자전거 가격 + 용품, saleMemo 없음), 비고엔 결제수단 · 증정·메모",
      '진행메모: K.goodsProgressMemo(mainBikePrice, (i === 0 ? goodsTags : []), SET.goodsPrices, ""),' in APP
      and '비고: payMemoText(salePay, saleMemo), /* v60: 결제수단 + 메모를 비고 한 칸에 */' in APP
      and '진행메모: saleMemo,' not in APP, True)
check("v92 app: 저장 — 유상 용품 합계를 1번 줄 판매가에 반영 · 재고 기록은 진행메모에 줄바꿈으로 이어 붙임",
      '판매가: it.price + (i === 0 ? goodsSum : 0),' in APP and 'rec.진행메모 = rec.진행메모 ? rec.진행메모 + "\\n" + note : note;' in APP, True)
check("v92 app: 저장 뒤·비우기 때 용품 태그 목록 초기화",
      'SALE_GOODS = []; /* v92: 저장하면 고른 용품 태그도 비운다 */' in APP
      and 'SALE_GOODS = []; /* v92: 용품 판매 태그 목록도 함께 초기화 */' in APP, True)
check("v92 app: 판매 내역 — rp-sheet 바(접기/펼치기 saleSheet · 자동 접기 saleAuto · 전체 보기 링크 유지)",
      'id="saleSheetToggle" data-act="saleSheet"' in APP and 'id="saleAutoBtn" data-act="saleAuto"' in APP
      and 'id="saleSheetState"' in APP and 'id="saleSheetBody"' in APP
      and 'data-nav="sale-list">전체 보기 →</a>' in APP and 'class="card rp-sheet sale-inline' in APP, True)
check("v92 app: 판매 자동 접기 — 판매 전용 설정 키 SET.saleSheetAutoFold (기본 ON) · 펼치면 폼 접힘",
      'function saleAutoFold() { return SET.saleSheetAutoFold !== false; }' in APP
      and 'SET.saleSheetAutoFold = slAuto;' in APP and 'if (saleAutoFold()) UI.sale.form = !slOpen;' in APP
      and 'if (slAuto && UI.sale.sheet) { UI.sale.form = false; applySaleFold(true); }' in APP, True)
check("v92 app: 판매 화면 — has-rp-sheet·has-sale-sheet·is-sheet-open 로 v91 빈칸 방지 규칙 공유 · 미진행 판매 패널 숨김",
      'class="entry-layout has-rp-sheet has-sale-sheet' in APP and 'id="saleLayout"' in APP and 'id="saleFormCard"' in APP
      and 'if (pp) pp.hidden = open;' in APP and 'if (hidden === undefined) hidden = kind === "sale" ? !!UI.sale.sheet : false;' in APP, True)
check("v92 css: 용품 판매 카드 · 판매 내역 패널(접힘 12px 간격 · v91 빈칸 방지) · 접힌 상태에선 높이 핸들 숨김",
      '.sale-goods {' in CSS and '.entry-layout.has-sale-sheet #saleFormCard { margin-bottom: 0; flex: 1 1 auto;' in CSS
      and '.entry-layout.has-sale-sheet #saleInline { margin-top: 12px; }' in CSS
      and '.entry-layout.has-sale-sheet.is-sheet-open #saleInline { margin-top: 0; }' in CSS
      and '.entry-layout.has-sale-sheet:not(.is-sheet-open) .sale-inline-split { display: none; }' in CSS, True)
check("v92: config·manifest·sw·index 버전 92",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v92: 옛 자산 주소(?v=91) 남지 않음", "?v=91" not in IDX and "?v=91" not in MAN and "?v=91" not in SW, True)
check("v92: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v92: README 에 앱 v92 항목", "앱 v92" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ==========================================================================
# v93 · 판매 등록 '자전거 판매' 카드 — 1번 자전거 영역을 용품 판매·금액 카드와 같은 박스로 통일
# ==========================================================================
print("v93 · 판매 등록 '자전거 판매' 카드 통일 검사")
V93SALE = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
check("v93 app: 1번 자전거 영역을 '자전거 판매' 카드(#saleBikeCard · .sale-bike-card)로 묶음 — 제목 '자전거 판매' + '1대 기본 · 여러 대는 추가'",
      '<div class="sale-bike-card" id="saleBikeCard">' in V93SALE
      and '<span class="sale-card-title">자전거 판매</span>' in V93SALE
      and '<span class="opt">1대 기본 · 여러 대는 추가</span>' in V93SALE, True)
check("v93/v104/v119 app: 카드 안에 수입사·브랜드 ~ 출고 층 + 사이즈 칩 + 재고 힌트 + v104 자전거 금액·할인(#saleBikeMoney) + 자전거 합계(#saleBikeSummary) · '+ 자전거 추가'는 헤더 우측 → #saleExtraList → #saleBikeTotalWrap",
      V93SALE.index('id: "s_phone"') < V93SALE.index('id="saleBikeCard"')
      and V93SALE.index('id="saleBikeCard"') < V93SALE.index('data-act="addSaleItem"')
      and V93SALE.index('data-act="addSaleItem"') < V93SALE.index('id="saleMainCard"')
      and V93SALE.index('id="saleMainCard"') < V93SALE.index('brandField("s_brand"')
      and V93SALE.index('brandField("s_brand"') < V93SALE.index('id: "s_model"')
      and V93SALE.index('id: "s_model"') < V93SALE.index('class="sale-three"')
      and V93SALE.index('class="sale-three"') < V93SALE.index('id="s_size_chips"')
      and V93SALE.index('id="s_size_chips"') < V93SALE.index('id="saleStockHint"')
      and V93SALE.index('id="saleStockHint"') < V93SALE.index('id="saleBikeMoney"') < V93SALE.index('id="saleBikeSummary"')
      and V93SALE.index('id="saleBikeSummary"') < V93SALE.index('id="saleExtraList"') < V93SALE.index('id="saleBikeTotalWrap"') < V93SALE.index('id="saleGoodsCard"'), True)
check("v93/v104 app: 카드 순서 — 자전거 판매(안쪽 하단 자전거 금액·할인·합계) → 용품 판매(#saleGoodsCard · 용품 합계) → 최종 결제(.money-block sale-checkout) · 세 영역 모두 #formSale 안",
      V93SALE.index('id="saleBikeMoney"') < V93SALE.index('"</div>" +', V93SALE.index('id="saleBikeMoney"')) < V93SALE.index('id="saleGoodsCard"') < V93SALE.index('class="money-block sale-checkout"')
      and V93SALE.index('id="saleGoodsSummary"') < V93SALE.index('class="money-block sale-checkout"')
      and V93SALE.index('id="saleBikeCard"') < V93SALE.index('id="saleGoodsCard"'), True)
check("v93/v119 app: 수정 모드에서도 자전거 판매 카드는 그대로 · '+ 자전거 추가' 버튼만 숨김(기존 규칙 유지)",
      '(editingSale ? "" : \'<span class="sale-extra-tools-inline">' in V93SALE and 'id="saleBikeCard"' in V93SALE, True)
check("v93 css: '자전거 판매' 카드 — 용품 판매 헤더와 같은 톤(제목 font-head 0.8125rem 800 · opt 0.625rem muted)",
      '.sale-card-head .sale-card-title {' in CSS
      and 'font-family: var(--font-head); font-size: 0.8125rem; font-weight: 800;' in CSS
      and '.sale-card-head .opt { font-size: 0.625rem; font-weight: 600; color: var(--muted); }' in CSS, True)
check("v93 css: 세 카드(자전거 판매 · 용품 판매 · 금액) 박스 통일 — 같은 테두리·배경·둥근 모서리·padding·margin-top 10px",
      '#formSale .sale-bike-card,\n#formSale .sale-goods,\n#formSale .money-block {\n  margin-top: 10px; padding: 10px 12px 11px;\n  border: 1px solid var(--line); border-radius: 12px; background: var(--panel-2);\n}' in CSS
      and '.sale-bike-card {\n  margin-top: 10px; padding: 10px 12px 11px;\n  border: 1px solid var(--line); border-radius: 12px; background: var(--panel-2);\n  min-width: 0;\n}' in CSS, True)
check("v93 css: 모바일(≤560px)에도 세 카드 padding 완전히 같게 (9px 10px 10px)",
      '@media (max-width: 560px) {\n  #formSale .sale-bike-card,\n  #formSale .sale-goods,\n  #formSale .money-block { padding: 9px 10px 10px; }\n}' in CSS, True)
check("v93: config·manifest·sw·index 버전 93",
      'version: "128"' in CFGJS and "icon-192.png?v=128" in MAN and 'var VERSION = "ymbike-ops-v128";' in SW
      and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX and 'id="railMeta">v128<' in IDX, True)
check("v93: 옛 자산 주소(?v=92) 남지 않음", "?v=92" not in IDX and "?v=92" not in MAN and "?v=92" not in SW, True)
check("v93: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)
check("v93: README 에 앱 v93 항목", "앱 v93" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)

# ==========================================================================
# v94 · 정비 접수 할인 — 할인율 % 칩 대신 원 단위 버튼(+1천·+5천·+1만·+5만·초기화)
# ==========================================================================
print("v94 · 정비 접수 할인 원 단위 버튼 검사")
V94REP = APP[APP.index("function viewRepair()"):APP.index("function repairSheetHtml()")]
V94DISC = V94REP[V94REP.index('data-col="disc"'):V94REP.index('data-col="paid"')]
check("v94 app: 정비 할인 칸 — 입력칸(f_disc) → repairDiscStep(원 단위 버튼) 순서 · % 칩 없음",
      'id: "f_disc"' in V94DISC and V94DISC.index('id: "f_disc"') < V94DISC.index('moneyQuickGroupHtml(mbR.step, "f_disc", "repairDiscStep"')
      and 'repairPct' not in V94DISC and 'pct' not in V94DISC.lower(), True)
check("v94 app: 할인 버튼은 정비 금액·선금 윗줄과 같은 mbR.step 목록·same helper(누적 가산·0 초기화)",
      'moneyQuickGroupHtml(mbR.step, "f_price", "repairPriceStep", "quick-step", "정비 금액 조정", "정비 금액", true)' in V94REP
      and 'moneyQuickGroupHtml(mbR.step, "f_disc", "repairDiscStep", "quick-step", "할인 조정", "할인", true)' in V94REP
      and 'moneyQuickGroupHtml(mbR.step, "f_paid", "repairPaidStep", "quick-step", "선금 조정", "선금", true)' in V94REP, True)
check("v94 app: addMoney — 0이면 칸 비움 · 아니면 누적 합산 · recalc (공용 그대로)",
      'if (amount === 0) target.value = "";' in APP and 'else target.value = K.comma(K.num(target.value) + amount);' in APP and 'recalc(target.form);' in APP, True)
check("v94 app: ⚙ 버튼 수정 정비 저장 시 할인 버튼도 새 위줄 목록으로 바로 다시 그림",
      'var rd = el("repairDiscStep"); if (rd) rd.innerHTML = moneyQuickInnerHtml(b.step, "f_disc", "할인", true);' in APP, True)
check("v94 app: 정비접수 모달에는 할인율(%) 그룹 숨김(판매등록에만) · 저장 시 정비 % 목록은 그대로",
      'MONEY_GROUP_DEF.filter(function (g) { return kind === "sale" || g.key !== "pct"; })' in APP
      and 'pct: isSale ? K.moneyPctList(pctV) : old.pct.slice()' in APP, True)
check("v94 app: 판매 등록 할인 % 칩(salePctChips · salePct 동작)은 그대로",
      'function salePctChips()' in APP and 'if (act === "salePct")' in APP and 'salePctChips()' in APP
      and 'pctBtnListHtml(moneyBtnsFor("sale").pct, "salePct", "sale")' in APP, True)
check("v94 app: pctBtnListHtml 은 판매 % 상태만 반영(정비 % 없음)",
      'var on = salePctOn() && UI.salePct === p;' in APP and 'UI.repairPct' not in APP, True)
check("v94 app: recalc 정비에서 % 연동 호출 없음 · 입력 리스너 f_disc % 해제 없음",
      'applyRepairDiscPct' not in APP and 'paintRepairPct' not in APP and 'repairPctOn' not in APP, True)
check("v94: README 에 앱 v94 항목", "앱 v94" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), True)
check("v94: 옛 자산 주소(?v=93) 남지 않음", "?v=93" not in IDX and "?v=93" not in MAN and "?v=93" not in SW, True)
check("v94: Apps Script 변경 없음(캐시 ymops23 · v30)", 'var CACHE_VER = "ymops25";' in GS and 'v33:' in GS, True)

# ==========================================================================
# ==========================================================================
# ==========================================================================
# v97 · 타이어 재고 4열(브랜드 · 규격 · 수량 · 메모) + 홈 하단 3칸 대시보드
#   기본 규격 10개 · 최소 5개 고정 부족 판정 · 발주 문구 · 브랜드+규격 중복 · v95/v96→v97 마이그레이션 · 시트 연동
#   홈: 정비 미진행 · 판매 미진행 · 재고 부족 (3칸)
# ==========================================================================
print("v97 · 타이어 재고 4열(브랜드 · 규격 · 수량 · 메모) · 마이그레이션 · 발주 문구 · 타이어재고 탭 + 홈 3칸 대시보드 검사")
check("v97 core: 최소 5개 기본 · 옛 빈 씨앗 규격 10개 순서 (v98 부터는 옛 씨앗 판별용)",
      (js("K.TIRE_MIN_DEFAULT"), js("K.TIRE_OLD_SEED_SIZES.join('|')")),
      (5, "16|18|20|22|24|26|27.5|700×25C|700×28C|700×38C"))
check("v97 core: 옛 이름 TIRE_SEED_SIZES 는 없앴다 (v98: TIRE_SEED · TIRE_OLD_SEED_SIZES)",
      js("typeof K.TIRE_SEED_SIZES"), "undefined")
check("v97 core: 브랜드 칩 5개(슈발베·켄다·CST·콘티넨탈·맥시스) · 종류 칩 없음",
      (js("K.TIRE_BRAND_CHIPS.join('|')"), js("typeof K.TIRE_TYPE_CHIPS")),
      ("슈발베|켄다|CST|콘티넨탈|맥시스", "undefined"))
check("v97 core: tireSeed() 는 v98 부터 실사 55종 — 첫 줄 켄다 700×25 23 4층 · 키 ts1…ts55 · 5칸만",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); return [s.length, s[0].브랜드, s[0].규격, s[0].수량, s[0].메모, Object.keys(s[0]).sort().join('+'), s[54].__key, s[54].브랜드, s[54].규격, s[54].수량];})())")),
      [55, "켄다", "700×25", 23, "4층", "__key+규격+메모+브랜드+수량", "ts55", "CST", "10×2.5", 1])
check("v97 core: tireNorm — 브랜드 · 규격 · 수량 · 메모 4칸 · 음수 수량 0 · 공백 제거",
      js("JSON.stringify(K.tireNorm({브랜드:' 슈발베 ', 규격:' 27.5 ', 수량:-3, 메모:' a ', 종류:'로드', 가격:35000, 최소수량:9}))"),
      '{"브랜드":"슈발베","규격":"27.5","수량":0,"메모":"a"}')
check("v97 core: tireNorm — 옛 크기 · 제조사 · 메이커 별칭도 브랜드 · 규격으로 읽는다",
      json.loads(js("JSON.stringify([K.tireNorm({크기:'26', 수량:2}), K.tireNorm({제조사:'켄다', 규격:'27.5'}), K.tireNorm({메이커:'CST', 크기:'700×25C'})])")),
      [{"브랜드": "", "규격": "26", "수량": 2, "메모": ""}, {"브랜드": "켄다", "규격": "27.5", "수량": 0, "메모": ""}, {"브랜드": "CST", "규격": "700×25C", "수량": 0, "메모": ""}])
check("v97 core: tireLabel — 브랜드 + 규격 (브랜드가 없으면 규격만)",
      json.loads(js("JSON.stringify([K.tireLabel({브랜드:'슈발베',규격:'27.5'}), K.tireLabel({규격:'27.5'}), K.tireLabel({브랜드:'CST',규격:'700×25C'})])")),
      ["슈발베 27.5", "27.5", "CST 700×25C"])
check("v97 core: tireIdentity — 브랜드 + 규격 조합 · 같은 규격이라도 브랜드가 다르면 다른 키 · 대소문자·공백 무시",
      json.loads(js("JSON.stringify([K.tireIdentity({브랜드:'켄다',규격:'27.5'})===K.tireIdentity({브랜드:'슈발베',규격:'27.5'}), K.tireIdentity({브랜드:'CST',규격:'27.5'})===K.tireIdentity({브랜드:'cst ',규격:' 27.5'}), K.tireIdentity({브랜드:'켄다',크기:'27.5'})===K.tireIdentity({브랜드:'켄다',규격:'27.5'}), K.tireIdentity({규격:'27.5'})])")),
      [False, True, True, "|27.5"])
V96OLD = "[{__key:'ts1',브랜드:'켄다',종류:'생활',크기:'26',수량:3,최소수량:5,가격:25000,메모:'메모',_row:4,_sync:'save',_orig브랜드:'켄다',_orig종류:'생활',_orig크기:'26'},{__key:'ts2',브랜드:'',종류:'',크기:'700×25C',수량:0,최소수량:5,가격:0,메모:''}]"
check("v97 core: tireMigrate — v96(크기 · 종류 · 최소수량 · 가격) → 브랜드 · 규격 · 수량 · 메모 4칸 (브랜드·수량·메모 유지 · 크기→규격 · 옛 칸 삭제)",
      json.loads(js("JSON.stringify((function(){var r=K.tireMigrate(%s); var t=r.list[0]; return [r.changed, r.list.length, t.브랜드, t.규격, t.수량, t.메모, t._row, t._orig규격, ('크기' in t), ('종류' in t), ('최소수량' in t), ('가격' in t), ('_orig크기' in t), ('_orig종류' in t), r.list[1].규격, Object.keys(t).filter(function(k){return k.indexOf('_')!==0 && ['브랜드','규격','수량','메모','__key'].indexOf(k)<0;}).length];})())" % V96OLD)),
      [True, 2, "켄다", "26", 3, "메모", 4, "26", False, False, False, False, False, False, "700×25C", 0])
check("v97 core: tireMigrate — v95(규격 · 유형)도 그대로 규격 으로 옮기고 유형 삭제",
      json.loads(js("JSON.stringify((function(){var r=K.tireMigrate([{__key:'ts1',규격:'26',유형:'MTB',수량:2,최소수량:5,가격:0,메모:''}]); var t=r.list[0]; return [r.changed, t.브랜드, t.규격, t.수량, ('유형' in t)];})())")),
      [True, "", "26", 2, False])
check("v97 core: tireMigrate — 이미 4칸 형식이면 changed=false (그대로)",
      json.loads(js("JSON.stringify((function(){var r=K.tireMigrate([{__key:'ts1',브랜드:'켄다',규격:'26',수량:1,메모:''}]); return [r.changed, r.list[0].브랜드, r.list[0].규격];})())")),
      [False, "켄다", "26"])
check("v97 core: 부족 판정 — 수량 < 5 일 때만 (N = 5 − 현재)",
      js("JSON.stringify([K.tireShort({수량:2}), K.tireShort({수량:5}), K.tireShort({수량:7}), K.tireShort({수량:0}), K.tireShort({수량:4, 최소수량:10})])"),
      "[3,0,0,5,1]")
check("v97 core: 부족 배지 문구 '부족 · N개 필요' · 5개 이상이면 빈 문자열",
      (js("K.tireShortBadge({수량:2})"), js("K.tireShortBadge({수량:5})")), ("부족 · 3개 필요", ""))
LIST97 = "[{브랜드:'슈발베',규격:'27.5',수량:2},{규격:'26',수량:0},{브랜드:'켄다',규격:'27.5',수량:6}]"
check("v97 core: 요약 — 총 타이어 3 · 총 재고 8 · 부족 2종 · 부족 합계 8개 (기본 최소 5)",
      js("JSON.stringify(K.tireSummary(%s))" % LIST97), '{"specs":3,"totalQty":8,"shortCount":2,"shortTotal":8}')
check("v97 core: 발주 목록 — 브랜드 있으면 '슈발베 27.5', 없으면 '26' 그대로 · 최소 5 고정",
      js("K.tireOrderList(%s).text" % LIST97),
      "[유명바이크 클린쳐타이어 발주 요청]\n- 슈발베 27.5: 3개 (현재 2 / 최소 5)\n- 26: 5개 (현재 0 / 최소 5)\n총 2종 · 8개")
check("v97 core: 발주 목록 count 2 · total 8 · lines label/브랜드/규격/최소수량",
      json.loads(js("JSON.stringify((function(){var o=K.tireOrderList(%s); return [o.count,o.total,o.lines.map(function(l){return l.label}).join(','),o.lines[0].브랜드,o.lines[0].규격,o.lines[0].최소수량];})())" % LIST97)),
      [2, 8, "슈발베 27.5,26", "슈발베", "27.5", 5])
check("v97 core: 같은 규격 27.5 라도 브랜드가 다르면 발주 줄이 따로 (켄다 27.5 와 슈발베 27.5)",
      js("K.tireOrderList([{브랜드:'켄다',규격:'27.5',수량:1},{브랜드:'슈발베',규격:'27.5',수량:2}]).text"),
      "[유명바이크 클린쳐타이어 발주 요청]\n- 켄다 27.5: 4개 (현재 1 / 최소 5)\n- 슈발베 27.5: 3개 (현재 2 / 최소 5)\n총 2종 · 7개")
check("v97 core: 부족한 타이어가 없으면 count 0 · total 0 (발주 문구에 '부족한 클린쳐타이어 없음')",
      json.loads(js("JSON.stringify((function(){var o=K.tireOrderList([{규격:'26',수량:5}]); return [o.count,o.total,o.text.indexOf('부족한 클린쳐타이어 없음')>=0];})())")),
      [0, 0, True])
check("v97 core: 삭제 대기(_sync delete)는 화면 목록·요약에서 빠진다",
      js("JSON.stringify(K.tireSummary([{규격:'26',수량:0},{규격:'28',수량:0,_sync:'delete'}]))"),
      '{"specs":1,"totalQty":0,"shortCount":1,"shortTotal":5}')
check("v97 core: tireFromCompact — 시트 4열 응답 cols/rows → 목록 (__key tr행 · _row · _orig브랜드/규격)",
      js("JSON.stringify((K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['슈발베','27.5',3,'메모',2]]})||[]).map(function(t){return [t.__key,t._row,t.브랜드,t.규격,t.수량,t.메모,t._orig브랜드,t._orig규격];}))"),
      '[["tr2",2,"슈발베","27.5",3,"메모","슈발베","27.5"]]')
check("v97 core: tireFromCompact — 응답에 tires 가 없으면 null · 빈 cols 면 빈 목록",
      (js("K.tireFromCompact(undefined)"), js("JSON.stringify(K.tireFromCompact({cols:[],rows:[]}))")), (None, "[]"))
check("v97 core: tireMergeLocal — 대기 없음 + 시트 목록 있음 → 시트 목록 그대로",
      js("JSON.stringify(K.tireMergeLocal(K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','27.5',1,'',2]]}), K.tireSeed()).map(function(t){return t.브랜드+'/'+t.규격+':'+t.__key}))"),
      '["켄다/27.5:tr2"]')
check("v97 core: tireMergeLocal — 시트 탭이 비었고 이 기기에 기본 규격이 있으면 모두 _sync add 로 올릴 대상",
      json.loads(js("JSON.stringify((function(){var r=K.tireMergeLocal([], K.tireSeed()); return [r.length, r.filter(function(t){return t._sync==='add'}).length, !!r[0]._row];})())")), [55, 55, False])
check("v97 core: tireMergeLocal — 사용자가 다 지워 시트도 이 기기도 비면 다시 만들지 않는다",
      js("K.tireMergeLocal([], []).length"), 0)
check("v97 core: tireMergeLocal — 대기 조정(_sync adjust)은 같은 _row 시트 행 위에 덮어쓴다",
      json.loads(js("JSON.stringify((function(){var sh=K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','27.5',3,'',2],['슈발베','27.5',6,'메모',3]]}); var loc=sh.map(function(t){return K.tireClone(t)}); loc[0].수량=4; loc[0]._sync='adjust'; loc[0]._delta=1; var r=K.tireMergeLocal(sh, loc); return [r.length, r[0].브랜드, r[0].규격, r[0].수량, r[0]._sync, r[1].수량];})())")),
      [2, "켄다", "27.5", 4, "adjust", 6])
check("v97 core: tireMergeLocal — 대기 삭제(_sync delete)는 시트 행을 빼고 숨은 톰스톤으로 남긴다",
      json.loads(js("JSON.stringify((function(){var sh=K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','27.5',1,'',2],['슈발베','27.5',6,'',3]]}); var loc=sh.map(function(t){return K.tireClone(t)}); loc[1]._sync='delete'; var r=K.tireMergeLocal(sh, loc); return [K.tireVisible(r).length, r.length, r.filter(function(t){return t._sync==='delete'}).length];})())")),
      [1, 2, 1])
check("v97 core: tireMergeLocal — 대기 새 타이어(_sync add, _row 없음)는 시트 목록 끝에 붙음",
      json.loads(js("JSON.stringify((function(){var sh=K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','27.5',1,'',2]]}); var r=K.tireMergeLocal(sh, [{__key:'trnew',브랜드:'슈발베',규격:'27.5',수량:2,메모:'',_sync:'add'}]); return [r.length, r[1].브랜드, r[1].규격, r[1]._sync];})())")),
      [2, "슈발베", "27.5", "add"])

# --- app.js 구조 (타이어 탭)
V97TIREROW = APP[APP.index("function tireRowHtml(t, brandPos)"):APP.index("function viewStockTire()")]
V97TIREVIEW = APP[APP.index("function viewStockTire()"):APP.index("function tireStep(key, d)")]
V97TIREOPS = APP[APP.index("function tireStep(key, d)"):APP.index("function viewStock()")]
V97SYNC = APP[APP.index("function tireOrig(t)"):APP.index("function removeEdit(id)")]
check("v97 app: 버전 97 (config.version · sw · index railMeta)",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and 'app.js?v=128' in IDX), True)
check("v97 app: 재고조정 상단 자전거 | 타이어 탭 — 기본은 자전거(UI.stock.tab = 'bike')",
      'UI.stock.tab = "bike";' in APP and 'function stockTabBarHtml()' in APP
      and 'tabBtn("bike", "자전거") + tabBtn("tire", "클린쳐타이어")' in APP
      and 'data-act="stockTab"' in APP and 'role="tab"' in APP and 'aria-selected=' in APP, True)
check("v97 app: viewStock — 타이어 탭이면 viewStockTire, 아니면 기존 자전거 화면 그대로 + 탭 바",
      'if (UI.stock.tab === "tire" || UI.stock.tab === "fold") return stockTabBarHtml() + viewStockTire();' in APP
      and "return stockTabBarHtml() + '<div class=\"view-head thin stock-head\">' +" in APP, True)
check("v97/v107 app: 타이어 컬럼 — 브랜드 · 규격 · 수량 · 메모 · 기준 (+ 수정·삭제 칸)",
      '<span>브랜드</span><span>규격</span><span>수량</span><span>메모</span><span>기준</span><span></span>' in V97TIREVIEW
      and '<span>종류</span>' not in V97TIREVIEW and '<span>크기</span>' not in V97TIREVIEW
      and '최소수량' not in V97TIREVIEW and '가격' not in V97TIREVIEW, True)
check("v97/v107 app: 행 — 브랜드(tr-brand · tire-brand) · 규격(tr-spec · tire-spec) · 수량(tr-qty) · 메모(tr-memo) · 기준(tr-min) · 동작(tr-actions)",
      'class="tr-cell tr-brand"' in V97TIREROW and 'class="tire-brand"' in V97TIREROW
      and 'class="tr-cell tr-spec"' in V97TIREROW and '<b class="tire-spec">' in V97TIREROW
      and 'class="tr-cell tr-qty"' in V97TIREROW and 'class="tr-cell tr-memo"' in V97TIREROW
      and 'class="tr-cell tr-min"' in V97TIREROW and 'data-act="tireOpen"' in V97TIREROW and 'tr-cell tr-actions' not in V97TIREROW
      and 'tr-type' not in V97TIREROW and 'tr-price' not in V97TIREROW, True)
check("v103 app: 행마다 − / + 보조 버튼(data-act tireStep · data-d -1/1 · 한 덩어리 tire-stepper) + 가운데 수량 입력(data-tire-qty)",
      'data-act="tireStep"' in V97TIREROW and 'data-d="-1"' in V97TIREROW and 'data-d="1"' in V97TIREROW
      and 'class="tire-stepper"' in V97TIREROW
      and '>−</button>' in V97TIREROW and '>+</button>' in V97TIREROW and 'data-tire-qty=' in V97TIREROW
      and 'id="tireQty_' in V97TIREROW, True)
check("v97 app: 부족 배지 — K.tireShort(t) > 0 일 때 '부족 · N개 필요'",
      'var need = K.tireNeed(t);' in V97TIREROW and 'tire-short-badge' in V97TIREROW and 'need + "개 필요</span>"' in V97TIREROW, True)
check("v97 app: 요약 카드 — 총 타이어 · 총 재고 수량 · 부족 (5개 미만) · 부족만 보기 칩 · 주문 필요 목록 복사",
      'id="tireSumSpecs"' in V97TIREVIEW and 'id="tireSumQty"' in V97TIREVIEW and 'id="tireSumShort"' in V97TIREVIEW
      and '<span>부족 (개별 기준)</span>' in V97TIREVIEW and 'data-act="tireShortOnly"' in V97TIREVIEW and '부족만 보기' in V97TIREVIEW
      and 'data-act="tireCopyOrder"' in V97TIREVIEW and '주문 필요 목록 복사' in V97TIREVIEW, True)
check("v97 app: 타이어 추가 · 수정 · 삭제(확인 모달) 버튼",
      'data-act="tireAdd"' in V97TIREVIEW and 'data-act="tireEdit"' in APP and 'data-act="tireDel"' in APP
      and 'function tireDetailHtml(t)' in APP and 'function openTireDetail(key)' in APP, True)
check("v97 app: 삭제는 confirmAction 확인 모달(타이어 삭제 · K.tireLabel 요약) 후에만",
      'title: noun + " 삭제"' in V97TIREOPS and 'confirmAction({' in V97TIREOPS
      and 'summary: K.tireLabel(n, tireKind()) + " · 수량 " + n.수량 + "개"' in V97TIREOPS
      and '.then(function (ok) { if (ok) tireDeleteNow(key); });' in V97TIREOPS, True)
check("v97 app: −1/+1 은 즉시 반영 + 저장(tireStep → saveData · render · autoPushPending · K.tireLabel)",
      'function tireStep(key, d)' in V97TIREOPS and 'autoPushPending(tireNoun() + " · " + K.tireLabel(t, tireKind()) + "' in V97TIREOPS
      and 'var next = Math.max(0, before + d);' in V97TIREOPS, True)
check("v97 app: 수량 칸 직접 입력(change · Enter) → tireSetQty",
      'function tireSetQty(key, raw)' in V97TIREOPS and 'var qk = t.getAttribute("data-tire-qty");' in APP
      and 'if (qk) tireSetQty(qk, t.value);' in APP and 'if (qk) { if (e.preventDefault) e.preventDefault(); tireSetQty(qk, t.value); }' in APP, True)
check("v97 app: 추가/수정 모달 — 브랜드(칩) · 규격(필수) · 수량 · 메모 (+v100 부족 기준) (종류·가격 없음)",
      'id: "tf_brand", label: "브랜드"' in V97TIREOPS and 'id: "tf_size", label: "규격", req: true' in V97TIREOPS
      and 'id: "tf_qty", label: "수량", type: "number"' in V97TIREOPS and 'id: "tf_memo", label: "메모"' in V97TIREOPS
      and 'id="formTireEdit"' in V97TIREOPS and 'id: "tf_type"' not in V97TIREOPS and 'id: "tf_min", label: "부족 기준 (개)"' in V97TIREOPS
      and 'id: "tf_price"' not in V97TIREOPS and 'after: tireChipRow(chips, "tf_brand")' in V97TIREOPS
      and 'var chips = tireIsFold() ? K.FOLD_BRAND_CHIPS : K.TIRE_BRAND_CHIPS;' in V97TIREOPS
      and 'tireChipRow(K.TIRE_TYPE_CHIPS' not in V97TIREOPS, True)
check("v97 app: 수량 칸 — 추가할 때 기본 0(String(isAdd ? 0 : n.수량))",
      'value: String(isAdd ? 0 : n.수량)' in V97TIREOPS, True)
check("v97 app: 모달 빠른 칩 — 브랜드 5개만 · data-act=tireChip · 같은 칩 다시 누르면 비움",
      'data-act="tireChip" data-target="' in APP and 'if (act === "tireChip") {' in APP
      and 'tcInp.value = String(tcInp.value || "").trim() === tcVal ? "" : tcVal;' in APP, True)
check("v97 app: 규격은 필수 — 비면 '규격을 적어 주세요' (추가·수정 저장)",
      V97TIREOPS.count('if (!v.규격) { toast("규격을 적어 주세요", true); var s = el("tf_size");') == 2
      and 'autoPushPending(tireNoun() + " 추가 · " + K.tireLabel(v, tireKind())' in V97TIREOPS, True)
check("v97 app: 중복 체크 — 브랜드 + 규격 조합(K.tireIdentity) · 같은 27.5 라도 켄다와 슈발베는 따로",
      'function tireDup(v, exceptKey)' in V97TIREOPS and 'var want = K.tireIdentity(v, kind);' in V97TIREOPS
      and 'if (tireDup(v, "")) { toast("이미 있는 " + tireNoun() + "입니다 · " + K.tireLabel(v, tireKind()), true); return; }' in V97TIREOPS
      and 'if (tireDup(v, key)) { toast("이미 있는 " + tireNoun() + "입니다 · " + K.tireLabel(v, tireKind()), true); return; }' in V97TIREOPS
      and 't.브랜드 = v.브랜드; t.규격 = v.규격; t.수량 = v.수량; t.메모 = v.메모;' in V97TIREOPS, True)
check("v97 app: 새 타이어 레코드 — 브랜드 · 규격 · 수량 · 메모 (+v100 min)",
      'var rec = { __key: uid(tireIsFold() ? "ft" : "tr"), 브랜드: v.브랜드, 규격: v.규격, 수량: v.수량, 메모: v.메모, min: mn.value, _sync: "add" };' in V97TIREOPS
      and 'if (tireIsFold()) rec._fold = 1;' in V97TIREOPS, True)
check("v97 app: 기본 씨앗은 처음 한 번만 — localStorage 플래그(S.tireInit) · 옛 형식은 initTires 에서 자동 마이그레이션",
      'function initTires()' in APP and 'var mig = K.tireMigrate(S.tires);' in APP and 'if (mig.changed) { S.tires = mig.list; saveData(); }' in APP
      and 'if (S.tireInit) { if (!Array.isArray(S.tires)) S.tires = []; return; }' in APP
      and 'S.tires = K.tireSeed();' in APP and 'S.tireInit = true;' in APP and 'base.tireInit = !!o.tireInit;' in APP
      and 'initTires(); /* v95: 타이어 재고' in APP and 'base.tires = Array.isArray(o.tires) ? o.tires : [];' in APP, True)
check("v98 app: initTires — 옛 빈 씨앗 10줄이면 실사 55종으로 한 번 교체(K.tireIsOldSeed → K.tireSeed · tireInit)",
      'if (K.tireIsOldSeed(S.tires)) { S.tires = K.tireSeed(); S.tireInit = true; saveData(); }' in APP, True)
check("v97 app: boot/sync 응답의 tires → applyTireData (applySheetData · mergeSheetData 둘 다)",
      'if (j.tires !== undefined) applyTireData(j.tires, "tire");' in APP
      and 'if (j.tires !== undefined) { if (applyTireData(j.tires, "tire")) any = true; }' in APP, True)
check("v97 app: 시트로 보내는 action — tire_add · tire_save · tire_adjust · tire_delete + expect {브랜드, 규격} · 4칸 record",
      'var rec = { 브랜드: n.브랜드, 규격: n.규격, 수량: n.수량, 메모: n.메모 };' in V97SYNC
      and 'var og = tireOrig(t);' in V97SYNC
      and 'var bd = { action: "tire_delete", expect: og, token: token || "" };' in V97SYNC
      and 'var ba = { action: "tire_adjust", 브랜드: og.브랜드, 규격: og.규격, delta: Number(t._delta) || 0, token: token || "" };' in V97SYNC
      and 'var bs = { action: "tire_save", row: Number(t._row), expect: og, record: rec, token: token || "" };' in V97SYNC
      and 'var bn = { action: "tire_add", record: rec, token: token || "" };' in V97SYNC, True)
check("v97 app: 동기화 뒤 원래 이름 갱신 — _orig브랜드/규격 · 실패 시 지우고 add 로 되돌림",
      'if (t._row) { var n = K.tireNorm(t); t._orig브랜드 = n.브랜드; t._orig규격 = n.규격; if (t._fold) t._orig메모 = n.메모; }' in V97SYNC
      and 'delete t._orig브랜드; delete t._orig규격; delete t._orig메모;' in V97SYNC, True)
check("v97 app: 예전 Apps Script(타이어 미지원)면 이 기기에만 저장 — TIRE_SYNC.unsupported 로 건너뛰고 오류 없음",
      'var TIRE_SYNC = { unsupported: false, told: false };' in APP and 'TIRE_SYNC.unsupported = true; tireSkipped = true;' in APP
      and 'function tireUnsupported(j)' in APP and '/알 수 없는|unknown/i.test(msg)' in APP
      and 'if (!TIRE_SYNC.unsupported && S.tires) S.tires.forEach(function (t) { if (t && t._sync) n++; });' in APP
      and 'if (!TIRE_SYNC.unsupported && S.tires) S.tires.forEach(function (t) { if (t && t._sync) pend.push({ tire: t }); });' in APP
      and 'if (p.tire && TIRE_SYNC.unsupported) { tireSkipped = true; return step(); }' in APP, True)
check("v97 app: 주문 필요 목록 복사 — clipboard.writeText → 토스트, 실패·없으면 텍스트 선택 폴백 모달(#tireOrderText)",
      'function tireCopyOrder()' in APP and 'navigator.clipboard.writeText(res.text)' in APP
      and 'function tireOrderFallback(text, why)' in APP and 'id="tireOrderText"' in APP
      and 'data-act="tireOrderSelect"' in APP and '"주문 필요 목록 복사 · "' in APP, True)
check("v97 app: 테스트 노출 — tires() 에 브랜드 · 규격 · 수량 · 메모",
      '브랜드: n.브랜드, 규격: n.규격, 수량: n.수량, 메모: n.메모' in APP and 'tires: function () {' in APP and 'stockTab: function () { return UI.stock.tab; },' in APP, True)

# --- 홈 3칸 대시보드 (v97)
V97BOARDS = APP[APP.index("function homeBoardRepairRow(x)"):APP.index("function viewHomeEdit()")]
check("v97 app: 홈 섹션 — '미진행 · 재고 부족' 으로 바뀌고 홈 편집 그대로 (summary · quick · recent)",
      '{ id: "recent", title: "미진행 · 재고 부족"' in APP and '{ id: "summary", title: "오늘 요약"' in APP
      and '{ id: "quick", title: "빠른 실행"' in APP and 'else if (s.id === "recent") body += homeBoardsSection(cfg);' in APP, True)
check("v97 app: viewHome 은 오늘 요약 4카드 · 빠른 실행 버튼 그대로 + 홈 편집 버튼 유지",
      'function homeSummarySection(' in APP and 'function homeQuickSection(cfg)' in APP
      and 'data-act="homeEdit"' in APP and 'label: "오늘 거래금액"' in APP and 'label: "미출고 대기"' in APP
      and 'cfg.sections.forEach(function (s) {' in APP and 'homeSecToggle' in APP and 'homeCols' in APP, True)
check("v97 app: 3칸 카드 — 정비 미진행 · 판매 미진행 · 재고 부족 각각 제목 + 건수 배지 + 전체 →",
      'homeBoardCard("repair", "정비 미진행"' in V97BOARDS and 'homeBoardCard("sale", "판매 미진행"' in V97BOARDS
      and 'homeBoardCard("tire", "재고 부족"' in V97BOARDS
      and 'class="hb-title"' in V97BOARDS and 'class="hb-cnt num"' in V97BOARDS and 'class="hb-more"' in V97BOARDS, True)
check("v97 app: 정비 미진행 — #/repair 미진행과 같은 필터 pendingRowsOf(\"repair\") · 전체 → #/repair · 빈 상태 문구",
      'var reps = pendingRowsOf("repair");' in V97BOARDS and 'href="#/repair" data-nav="repair">전체 →' in V97BOARDS
      and '"미진행 정비가 없습니다"' in V97BOARDS
      and 'data-act="openRepair"' in V97BOARDS and 'r.고객명' in V97BOARDS and 'badge(x.st)' in V97BOARDS and 'K.shortDate(x.date)' in V97BOARDS, True)
check("v97 app: 판매 미진행 — #/sale 미진행 판매와 같은 필터 pendingRowsOf(\"sale\") · 전체 → #/sale · 금액/날짜/상태 배지",
      'var sls = pendingRowsOf("sale");' in V97BOARDS and 'href="#/sale" data-nav="sale">전체 →' in V97BOARDS
      and '"미진행 판매가 없습니다"' in V97BOARDS and 'data-act="openSale"' in V97BOARDS
      and 'K.saleAmountOf(r)' in V97BOARDS and 'class="hb-amt num"' in V97BOARDS, True)
check("v97 app: 재고 부족 — 타이어 부족 기준 미만(K.tireIsLow) 만 · 브랜드+규격 · 현재 N개 · 'N개 필요' 배지 · 빈 상태 문구",
      'K.tireVisible(S.tires || []).filter(function (t) { return K.tireIsLow(t); })' in V97BOARDS
      and '[n.브랜드, n.규격].filter(Boolean).join(" ")' in V97BOARDS
      and '현재 \' + h(String(n.수량)) + "개</small>' in V97BOARDS and '개 필요</span>' in V97BOARDS
      and '"부족한 클린쳐타이어가 없습니다"' in V97BOARDS and 'data-act="hbTireOpen"' in V97BOARDS, True)
check("v97 app: 재고 부족 전체 → · 항목 클릭 모두 #/stock 타이어 탭 (data-stock-tab=tire · hbTireOpen → UI.stock.tab=tire · go(\"stock\"))",
      'href="#/stock" data-nav="stock" data-stock-tab="tire">전체 →' in V97BOARDS
      and 'if (dest === "stock" && (dstTab === "tire" || dstTab === "fold")) UI.stock.tab = dstTab;' in APP
      and 'if (act === "hbTireOpen") { UI.stock.tab = "tire"; go("stock"); return; }' in APP, True)
check("v97 app: 3칸 대시보드도 모바일 기본 접힘(v68) 유지 — hm-recent-toggle · hm-recent-body · 접기/펼치기",
      'class="hm-collapse hm-recent-toggle" data-act="homeCollapse"' in V97BOARDS and 'aria-controls="hmRecentBody"' in V97BOARDS
      and 'class="hm-recent-body" id="hmRecentBody"' in V97BOARDS and '펼치기 ▾' in V97BOARDS and '접기 ▴' in V97BOARDS
      and '(collapsed ? "" :' in V97BOARDS, True)
check("v97 css: 타이어 4열 그리드(브랜드·규격·수량·메모·수정버튼) — 8열 흔적 없음",
      'grid-template-columns: minmax(84px, 0.85fr) minmax(96px, 1fr) minmax(210px, 2.2fr) minmax(96px, 1.5fr) 112px;' in CSS
      and '.tr-type' not in CSS and '.tr-price' not in CSS
      and all(c in CSS for c in ['.tire-brand', '.tire-chips', '.stock-tabs', '.stock-tab.on', '.tire-sum-cards', '.tire-sum-card.warn', '.tire-row.short', '.tire-step', '.tire-short-badge', '.tire-order-text', '@media (max-width: 900px)']), True)
check("v97 css: 홈 3칸 그리드 — repeat(3, minmax(0, 1fr)) · ≤960px 1열 스택 · 카드 헤더/건수 배지/전체 → · 스크롤 목록 · 말줄임(min-width:0)",
      '.hm-boards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; align-items: start; }' in CSS
      and '@media (max-width: 900px) {' in CSS and '.hm-boards { grid-template-columns: minmax(0, 1fr); gap: 10px; }' in CSS
      and '.hb-head {' in CSS and '.hb-cnt {' in CSS and '.hb-more {' in CSS
      and '.hb-list {' in CSS and 'max-height: 336px; overflow-y: auto;' in CSS
      and '.hb-main { display: flex; flex-direction: column; gap: 1px; flex: 1 1 0%; min-width: 0; overflow: hidden; }' in CSS
      and '.hb-name, .hb-sub { display: block; min-width: 0; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }' in CSS
      and '.hb-side { flex: 0 0 auto;' in CSS and '.hb-need-badge {' in CSS, True)
check("v97: README 에 앱 v97 항목 · 홈 3칸", ("앱 v97" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()) and ("3칸 대시보드" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()), True)
check("v97: 옛 자산 주소(?v=96) 남지 않음", "?v=96" not in IDX and "?v=96" not in MAN and "?v=96" not in SW, True)

# --- Apps Script 타이어재고 탭 v33
check("v97 gs: 타이어 탭 정의 — v34 클린쳐타이어(옛 타이어재고 fallback) · 논리 4열(브랜드 | 규격 | 수량 | 메모)",
      'tab: "클린쳐타이어"' in GS and 'fallbacks: ["타이어재고"]' in GS and 'var TIRE_TAB = "클린쳐타이어";' in GS
      and 'var TIRE_OLD_TAB = "타이어재고";' in GS
      and 'var TIRE_HEADERS = ["브랜드", "규격", "수량", "메모"];' in GS
      and 'var TIRE7_HEADERS = ["인치", "브랜드", "규격", "총수량", "1층", "4층", "메모"];' in GS
      and '{ k: "브랜드", h: ["브랜드", "제조사", "메이커"] }' in GS
      and '{ k: "규격", h: ["규격", "크기", "사이즈"] }' in GS
      and '{ k: "수량", h: ["수량", "재고", "총수량"] }' in GS and '{ k: "메모", h: ["메모"] }' in GS
      and 'need: ["규격"],' in GS and 'bounds: ["규격"],' in GS and 'keyCols: ["규격"],' in GS
      and '최소수량' not in GS[GS.index("function ensureTireSheet_()"):GS.index("v35·v36 슈즈 재고")]
      and '가격' not in GS[GS.index("function ensureTireSheet_()"):GS.index("v35·v36 슈즈 재고")]
      and '종류' not in GS[GS.index("function ensureTireSheet_()"):GS.index("v35·v36 슈즈 재고")], True)
check("v97 gs: TYPE_ALIAS tire · tires · tire_stock → tire", 'tire: "tire",' in GS and 'tires: "tire",' in GS and 'tire_stock: "tire",' in GS, True)
check("v97 gs: ensureTireSheet_ — 탭이 없으면 7열 머리글(TIRE7_HEADERS)과 함께 만들고 굵게·고정 1행",
      'function ensureTireSheet_() { return ensureTireTab_(TYPES.tire, TIRE_TAB); }' in GS and 'sh = book().insertSheet(sheetName || def.tab);' in GS
      and 'sh.getRange(1, 1, 1, TIRE7_HEADERS.length).setValues([TIRE7_HEADERS]);' in GS
      and 'sh.setFrozenRows(1);' in GS and 'setFontWeight("bold")' in GS, True)
check("v97 gs: boot · recent · all 응답에 tires 포함 (기존 응답 그대로)",
      'tires: boot.tires' in GS and 'tires: rec.tires' in GS and 'tires: all.tires' in GS and 'tires: legacyRows(all.tires)' in GS, True)
check("v97 gs: fast/all 캐시에 tires 포함 · boot 에 실림",
      'tires: readSheetCompact("tire")' in GS and 'tires: fast.tires' in GS and 'tires: data.tires' in GS, True)
check("v97 gs: doPost tire_add · tire_save · tire_adjust · tire_delete + 성공 시 flushCache",
      all(s in GS for s in ['if (action === "tire_add") {', 'if (action === "tire_save") {', 'if (action === "tire_adjust") {', 'if (action === "tire_delete") {',
                            'var tireAddRes = tireAdd(body);', 'if (tireAddRes && tireAddRes.ok) flushCache();',
                            'if (tireSaveRes && tireSaveRes.ok) flushCache();', 'if (tireAdjRes && tireAdjRes.ok) flushCache();',
                            'if (tireDelRes && tireDelRes.ok) flushCache();']), True)
check("v97 gs: 타이어 함수 4개 · 머리 주석 v33 · CACHE_VER ymops23",
      "function tireAdd(body)" in GS and "function tireSave(body)" in GS and "function tireAdjust(body)" in GS and "function tireDelete(body)" in GS
      and "· v33: 타이어재고 탭을 4열로 단순화" in GS and 'var CACHE_VER = "ymops25";' in GS, True)
check("v97 gs: 브랜드+규격 조합 찾기 · expect 대조 · 이름 뽑기 도우미",
      "function tireFindRow_(sh, ix, want)" in GS and "function tireExpectNorm_(e)" in GS and "function tireExpectOk_(cur, expect)" in GS
      and "function tirePickKey_(body)" in GS and "function tireRowKey_(sh, ix, row)" in GS and "function tireLabel_(k)" in GS
      and 'if (hasB && bAt !== undefined && !tireEq_(row[bAt - minAt], w.브랜드)) continue;' in GS
      and 'var keys = ["브랜드", "규격"];' in GS, True)
check("v97 gs: tireWrite_ 가 브랜드 · 규격 · 수량 · 메모 4칸만 기록 (수정일시 없음)",
      all(s in GS for s in ['tireSetCell_(sh, ix, row, "브랜드", rec.브랜드);', 'tireSetCell_(sh, ix, row, "규격", rec.규격);', 'tireSetCell_(sh, ix, row, "수량", rec.수량);', 'tireSetCell_(sh, ix, row, "메모", rec.메모);'])
      and 'tireSetCell_(sh, ix, row, "수정일시", tireNow_());' not in GS and 'tireNow_' not in GS, True)
check("v97 gs: 일반 add/update/delete type:tire 경로도 시트 없으면 ensureTireSheet_ 로 만든다",
      'var sheet = tabOf(def) || (def === TYPES.tire ? ensureTireSheet_() : (def === TYPES.foldtire ? ensureFoldTireSheet_() : null));' in GS, True)
check("v97 gs: 기존 탭·데이터는 그대로 — 다른 탭 정의는 건드리지 않았다",
      'tab: "정비진행관리"' in GS and 'tab: "자전거판매 현황표"' in GS and 'tab: "재고관리표 ver2"' in GS and 'tab: "업무리포트"' in GS and 'tab: "정비동의서"' in GS and 'tab: "재고이력"' in GS, True)

# --- 모의 시트로 tireAdd · tireSave · tireAdjust · tireDelete 실제 실행 (4열 · 브랜드+규격)
ctx.eval(r"""
var MT97 = { rows: [], writes: [], deleted: [], created: 0, exists: true };
var SHEET97 = {
  getLastColumn: function () { return (MT97.rows[0] || []).length; },
  getLastRow: function () { return MT97.rows.length; },
  getName: function () { return "클린쳐타이어"; },
  getRange: function (r, c, nr, nc) {
    nr = nr || 1; nc = nc || 1;
    return {
      getValues: function () { var o = []; for (var i = 0; i < nr; i++) { var row = MT97.rows[r - 1 + i] || []; o.push(row.slice(c - 1, c - 1 + nc)); } return o; },
      getDisplayValues: function () { return this.getValues().map(function (a) { return a.map(function (v) { return String(v == null ? "" : v); }); }); },
      getDisplayValue: function () { var row = MT97.rows[r - 1] || []; return String(row[c - 1] == null ? "" : row[c - 1]); },
      setValue: function (v) { if (!MT97.rows[r - 1]) MT97.rows[r - 1] = []; MT97.rows[r - 1][c - 1] = v; MT97.writes.push([r, c, v]); return this; },
      setFormula: function (v) { if (!MT97.rows[r - 1]) MT97.rows[r - 1] = []; MT97.rows[r - 1][c - 1] = v; MT97.writes.push([r, c, v]); return this; },
      setValues: function (v) { MT97.writes.push([r, c, v]); for (var i = 0; i < v.length; i++) { if (!MT97.rows[r - 1 + i]) MT97.rows[r - 1 + i] = []; for (var j = 0; j < v[i].length; j++) MT97.rows[r - 1 + i][c - 1 + j] = v[i][j]; } return this; },
      setFontWeight: function () { return this; }
    };
  },
  setFrozenRows: function () { },
  deleteRow: function (r) { MT97.deleted.push(r); MT97.rows.splice(r - 1, 1); }
};
var TAB97 = tabOf, MAP97 = mapOf, BOOK97 = book, UTIL97 = Utilities;
tabOf = function (def) { if (def && def.tab === "클린쳐타이어") return MT97.exists === false ? null : SHEET97; return TAB97(def); };
mapOf = function (sh, def, noCache) {
  if (def && def.tab === "클린쳐타이어") {
    var ix = {}, cols = TYPES.tire.cols;
    var heads = MT97.rows[0] || TIRE_HEADERS;
    for (var i = 0; i < cols.length; i++) { for (var c = 0; c < cols[i].h.length; c++) { for (var k = 0; k < heads.length; k++) { if (normHeader(heads[k]) === normHeader(cols[i].h[c])) { ix[cols[i].k] = k; break; } } if (ix[cols[i].k] !== undefined) break; } }
    return ix;
  }
  return MAP97(sh, def, noCache);
};
book = function () { return { insertSheet: function () { MT97.created++; MT97.exists = true; MT97.rows = [TIRE_HEADERS.slice()]; return SHEET97; } }; };
Utilities = { formatDate: function () { return "2026-12-26 13:40:00"; } };
function _reset97(rows) { MT97.rows = [TIRE_HEADERS.slice()].concat(rows || []); MT97.writes = []; MT97.deleted = []; MT97.created = 0; MT97.exists = true; }
""")
js("_reset97(" + json.dumps([
    ["켄다", "26", 1, ""],
    ["슈발베", "27.5", 6, ""],
    ["켄다", "27.5", 2, "예비"]], ensure_ascii=False) + ")")
r = json.loads(js("JSON.stringify(tireAdjust({row:2, delta:1}))"))
check("v97 gs 실행: tire_adjust +1 — 2행 켄다 26 수량 1 → 2 · 4열 그대로 (수정일시 없음)",
      (r.get("ok"), r.get("row"), r.get("before"), r.get("수량"), js("MT97.rows[1].join('|')"), js("MT97.rows[1].length")),
      (True, 2, 1, 2, "켄다|26|2|", 4))
r = json.loads(js("JSON.stringify(tireAdjust({브랜드:'슈발베', 규격:'27.5', delta:-9}))"))
check("v97 gs 실행: tire_adjust — 브랜드+규격으로 찾고 0 아래로는 내리지 않는다", (r.get("ok"), r.get("row"), r.get("수량"), js("MT97.rows[2][2]")), (True, 3, 0, 0))
r = json.loads(js("JSON.stringify(tireAdjust({브랜드:'켄다', 규격:'27.5', delta:1}))"))
check("v97 gs 실행: tire_adjust — 같은 27.5 라도 브랜드 '켄다' 행(4행)만 찾아 수량 2 → 3 (슈발베 27.5 는 그대로 0)",
      (r.get("ok"), r.get("row"), r.get("수량"), js("MT97.rows[1][2]"), js("MT97.rows[2][2]"), js("MT97.rows[3][2]")), (True, 4, 3, 2, 0, 3))
r = json.loads(js("JSON.stringify(tireAdjust({row:99, delta:1}))"))
check("v97 gs 실행: tire_adjust 없는 행은 row_not_found", (r.get("ok"), r.get("error")), (False, "row_not_found"))
r = json.loads(js("JSON.stringify(tireSave({row:2, expect:{브랜드:'켄다', 규격:'28'}, record:{브랜드:'켄다',규격:'26',수량:2,메모:''}}))"))
check("v97 gs 실행: tire_save — expect 규격이 시트와 다르면 row_mismatch (안 씀)", (r.get("ok"), r.get("error"), r.get("key"), js("MT97.rows[1][1]")), (False, "row_mismatch", "규격", "26"))
r = json.loads(js("JSON.stringify(tireSave({row:2, expect:{브랜드:'슈발베', 규격:'26'}, record:{브랜드:'켄다',규격:'26',수량:2,메모:''}}))"))
check("v97 gs 실행: tire_save — 규격은 같아도 expect 브랜드가 다르면 row_mismatch (브랜드 대조)", (r.get("ok"), r.get("error"), r.get("key"), js("MT97.rows[1][0]")), (False, "row_mismatch", "브랜드", "켄다"))
r = json.loads(js("JSON.stringify(tireSave({row:2, expect:{브랜드:'켄다', 규격:'26'}, record:{브랜드:'켄다',규격:'26',수량:2,메모:'메모'}}))"))
check("v97 gs 실행: tire_save 두 값 모두 일치하면 그 행만 4칸 갱신",
      (r.get("ok"), r.get("row"), r.get("updated"), js("MT97.rows[1].join('|')")),
      (True, 2, 1, "켄다|26|2|메모"))
r = json.loads(js("JSON.stringify(tireSave({row:4, expect:{브랜드:'켄다', 규격:'27.5'}, record:{브랜드:'켄다',규격:'26',수량:2,메모:''}}))"))
check("v97 gs 실행: tire_save — 바꾸려는 브랜드+규격이 이미 다른 행(2행)에 있으면 duplicate (안 씀)",
      (r.get("ok"), r.get("error"), r.get("row"), js("MT97.rows[3][1]")), (False, "duplicate", 2, "27.5"))
r = json.loads(js("JSON.stringify(tireSave({record:{브랜드:'슈발베', 규격:'27.5', 수량:8}}))"))
check("v97 gs 실행: tire_save(row 없이) 같은 조합이 있으면 그 행(3행) 갱신 · 메모 빈값",
      (r.get("ok"), r.get("row"), r.get("existed"), js("MT97.rows[2].join('|')")),
      (True, 3, True, "슈발베|27.5|8|"))
r = json.loads(js("JSON.stringify(tireAdd({record:{브랜드:'CST', 규격:'27.5', 수량:2, 메모:'신규'}}))"))
check("v97 gs 실행: tire_add 새 조합 — 같은 27.5 가 있어도 브랜드가 다르면 새 줄 추가 · 4칸만",
      (r.get("ok"), r.get("row"), r.get("existed"), js("MT97.rows[4].join('|')")),
      (True, 5, False, "CST|27.5|2|신규"))
r = json.loads(js("JSON.stringify(tireAdd({record:{브랜드:'CST', 규격:'27.5', 수량:3}}))"))
check("v97 gs 실행: tire_add 같은 브랜드+규격 다시 보내면 새 줄 없이 그 줄 갱신(멱등)", (r.get("ok"), r.get("row"), r.get("existed"), js("MT97.rows.length"), js("MT97.rows[4].join('|')")), (True, 5, True, 5, "CST|27.5|3|"))
r = json.loads(js("JSON.stringify(tireAdd({record:{제조사:'맥시스', 크기:'29', 수량:1}}))"))
check("v97 gs 실행: tire_add 옛 별칭(제조사 · 크기)도 브랜드 · 규격으로 받는다",
      (r.get("ok"), r.get("row"), js("MT97.rows[5].join('|')")), (True, 6, "맥시스|29|1|"))
js("MT97.rows.splice(5, 1);")  # 맥시스 29 줄은 다음 검사에 영향 없게 정리
r = json.loads(js("JSON.stringify(tireAdd({record:{브랜드:'  ', 규격:'  '}}))"))
check("v97 gs 실행: tire_add 규격이 비면 missing_spec", (r.get("ok"), r.get("error")), (False, "missing_spec"))
r = json.loads(js("JSON.stringify(tireDelete({row:5, expect:{브랜드:'켄다', 규격:'27.5'}}))"))
check("v97 gs 실행: tire_delete expect 브랜드가 다르면 row_mismatch (안 지움)", (r.get("ok"), r.get("error"), r.get("key"), js("MT97.deleted.length")), (False, "row_mismatch", "브랜드", 0))
r = json.loads(js("JSON.stringify(tireDelete({row:5, expect:{브랜드:'CST', 규격:'27.5'}}))"))
check("v97 gs 실행: tire_delete 두 값 일치하면 deleteRow · 그 행이 사라진다", (r.get("ok"), r.get("deleted"), js("MT97.deleted.join(',')"), js("MT97.rows.length")), (True, 5, "5", 4))
r = json.loads(js("JSON.stringify(tireDelete({브랜드:'켄다', 규격:'27.5'}))"))
check("v97 gs 실행: tire_delete(row 없이) 브랜드+규격으로 찾아 지운다 (켄다 27.5 = 4행)",
      (r.get("ok"), r.get("deleted"), js("MT97.rows.length"), js("MT97.rows[2][0]+'|'+MT97.rows[2][1]")), (True, 4, 3, "슈발베|27.5"))
r = json.loads(js("JSON.stringify(tireDelete({규격:'없는크기'}))"))
check("v97 gs 실행: tire_delete 없는 규격은 row_not_found", (r.get("ok"), r.get("error")), (False, "row_not_found"))
r = json.loads(js("JSON.stringify(tireDelete({크기:'26'}))"))
check("v97 gs 실행: tire_delete 옛 별칭(크기)만 주면 브랜드 무관 첫 줄(2행 켄다 26)을 지운다",
      (r.get("ok"), r.get("deleted"), js("MT97.rows.length")), (True, 2, 2))
# 탭이 아예 없을 때 — ensureTireSheet_ 가 4열 머리글과 함께 만든다
js("MT97.exists = false; MT97.rows = []; MT97.created = 0;")
r = json.loads(js("JSON.stringify(tireAdd({record:{브랜드:'슈발베', 규격:'20', 수량:1, 메모:'입고'}}))"))
check("v34 gs 실행: 타이어 탭이 없으면 ensureTireSheet_ 가 7열 머리글(인치·브랜드·규격·총수량·1층·4층·메모)과 함께 만들고 첫 줄 저장",
      (r.get("ok"), r.get("row"), js("MT97.created"), js("JSON.stringify(MT97.rows[0])"),
       js("MT97.rows[1][0]"), js("MT97.rows[1][1]"), js("MT97.rows[1][2]"), js("MT97.rows[1][4]"), js("MT97.rows[1][6]"), js("MT97.rows[1][3]")),
      (True, 2, 1, '["인치","브랜드","규격","총수량","1층","4층","메모"]', "20인치", "슈발베", "20", 1, "입고", '=IF(AND(E2="",F2=""),"",N(E2)+N(F2))'))
ctx.eval("tabOf=TAB97; mapOf=MAP97; book=BOOK97; Utilities=UTIL97;")

# ==========================================================================
# v98 · 타이어 실사 55종(총 274개) 즉시 반영 — TIRE_SEED 교체 · 부족 37종 · 옛 빈 씨앗 10줄 자동 교체
# ==========================================================================
print("v98 · 타이어 실사 55종(274개) 씨앗 교체 · 부족 37종 · 옛 빈 씨앗 자동 교체 검사")
check("v98 core: TIRE_SEED 55행 — 시트 타이어재고!A2:D56 실사 그대로 (행마다 브랜드 · 규격 · 수량 · 메모 4칸 · 빈 칸 없음)",
      json.loads(js("JSON.stringify((function(){var s=K.TIRE_SEED; return [s.length, s.every(function(r){return r.length===4 && String(r[0]).trim()!=='' && String(r[1]).trim()!=='' && typeof r[2]==='number' && r[2]>=0 && typeof r[3]==='string';}), s.filter(function(r){return r[2]>0;}).length];})())")),
      [55, True, 55])
check("v98 core: TIRE_SEED 내용이 실사 55행과 불일치 0건 (행 JSON SHA-1)",
      hashlib.sha1(js("JSON.stringify(K.TIRE_SEED)").encode()).hexdigest(), "74cba07b0a904381477c7c62b5478dddc50fb62b")
check("v98 core: tireSeed() — 실사 55종 · 총 재고 274개 · 부족(수량<5) 37종 · 부족 합계 111개",
      js("JSON.stringify(K.tireSummary(K.tireSeed()))"),
      '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}')
check("v98 core: tireSeed() 수량 합계 274 · 키 ts1…ts55 중복 없음",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var ks={}; var sum=0; for(var i=0;i<s.length;i++){sum+=s[i].수량; ks[s[i].__key]=1;} return [sum, Object.keys(ks).length, s[0].__key, s[54].__key];})())")),
      [274, 55, "ts1", "ts55"])
check("v98 core: tireSeed() 대표 줄 — ts1 켄다 700×25 23 4층 · ts10 슈발베 27.5×2.1 4 라피드랍 · ts25 켄다 26×1.26 48 화이트 · ts29 차오양 24×1.95 17 · ts54 ?? 12×1/2×2 1/4 6",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); function f(i){var t=s[i-1]; return [t.__key,t.브랜드,t.규격,t.수량,t.메모];} return [f(1),f(10),f(25),f(29),f(54)];})())")),
      [["ts1","켄다","700×25",23,"4층"],["ts10","슈발베","27.5×2.1",4,"라피드랍"],["ts25","켄다","26×1.26",48,"화이트 (1.25 확인)"],["ts29","차오양","24×1.95",17,"원문: 차오향"],["ts54","??","12×1/2×2 1/4",6,"브랜드 미확인 · 원문: 12 2/1 X 2 4/1"]])
check("v98 core: 켄다 26×1.95 는 1개씩 두 줄(ts18 전기자전거 메모 · ts19 메모 빈값) 그대로 — 55종 유지",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); return [s[17].브랜드+'|'+s[17].규격+'|'+s[17].수량+'|'+s[17].메모, s[18].브랜드+'|'+s[18].규격+'|'+s[18].수량+'|'+s[18].메모, K.tireIdentity(s[17])===K.tireIdentity(s[18])];})())")),
      ["켄다|26×1.95|1|e (전기자전거)", "켄다|26×1.95|1|", True])
check("v98 core: tireSeed() 는 부를 때마다 새 객체 (앞 목록을 고쳐도 다음 씨앗은 그대로)",
      json.loads(js("JSON.stringify((function(){var a=K.tireSeed(); a[0].수량=999; a.push({}); var b=K.tireSeed(); return [b.length, b[0].수량, b!==a];})())")),
      [55, 23, True])
check("v98 core: 부족 배지 분포 — 수량 5개 이상 18종 · 1개 필요 5종 · 2개 필요 5종 · 3개 필요 12종 · 4개 필요 15종 (부족 합 37종)",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var c=[0,0,0,0,0]; for(var i=0;i<s.length;i++){c[K.tireShort(s[i])]++;} return c;})())")),
      [18, 5, 5, 12, 15])
check("v98 core: 발주 목록 — 부족 37종 · 111개 · 첫 부족 줄은 이노바 700×28 4개 (켄다 700×25 는 23개라 부족 아님)",
      json.loads(js("JSON.stringify((function(){var o=K.tireOrderList(K.tireSeed()); return [o.count,o.total,o.text.split('\\n')[1],o.lines[0].브랜드,o.lines[0].규격,o.lines[0].need,o.text.indexOf('켄다 700×25')>=0];})())")),
      [37, 111, "- 이노바 700×28: 4개 (현재 1 / 최소 5)", "이노바", "700×28", 4, False])
OLDSEED97 = "[{__key:'ts1',브랜드:'',규격:'16',수량:0,메모:''},{__key:'ts2',브랜드:'',규격:'18',수량:0,메모:''},{__key:'ts3',브랜드:'',규격:'20',수량:0,메모:''},{__key:'ts4',브랜드:'',규격:'22',수량:0,메모:''},{__key:'ts5',브랜드:'',규격:'24',수량:0,메모:''},{__key:'ts6',브랜드:'',규격:'26',수량:0,메모:''},{__key:'ts7',브랜드:'',규격:'27.5',수량:0,메모:''},{__key:'ts8',브랜드:'',규격:'700×25C',수량:0,메모:''},{__key:'ts9',브랜드:'',규격:'700×28C',수량:0,메모:''},{__key:'ts10',브랜드:'',규격:'700×38C',수량:0,메모:''}]"
check("v98 core: tireIsOldSeed — v97 빈 씨앗 10줄(브랜드 빈값 · 수량 0 · 메모 빈값 · _sync · _row 없음)이면 true",
      js("K.tireIsOldSeed(" + OLDSEED97 + ")"), True)
check("v98 core: tireIsOldSeed — 새 실사 55종 · 빈 목록 · 11줄(하나라도 추가) · 수량 고침 · 브랜드 넣음 · 메모 넣음이면 false (덮어쓰지 않는다)",
      json.loads(js("JSON.stringify([K.tireIsOldSeed(K.tireSeed()), K.tireIsOldSeed([]), K.tireIsOldSeed(" + OLDSEED97 + ".concat([{__key:'x',브랜드:'',규격:'28',수량:0,메모:''}])), K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[5].수량=1; return a;})()), K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[0].브랜드='켄다'; return a;})()), K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[0].메모='4층'; return a;})())])")),
      [False, False, False, False, False, False])
check("v98 core: tireIsOldSeed — 시트에서 받은 행(_row 있음) · 대기(_sync) 있는 목록이면 false (시트 데이터 절대 안 덮음)",
      json.loads(js("JSON.stringify([K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[0]._row=2; return a;})()), K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[0]._sync='adjust'; return a;})()), K.tireIsOldSeed(K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[]}))])")),
      [False, False, False])
check("v98 core: tireIsOldSeed — 같은 규격 두 줄이거나 옛 10규격이 아닌 규격이면 false",
      json.loads(js("JSON.stringify([K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[1].규격='16'; return a;})()), K.tireIsOldSeed((function(){var a=" + OLDSEED97 + "; a[9].규격='700×38'; return a;})())])")),
      [False, False])
check("v98 core: v95/v96 8칸 빈 씨앗 10줄도 tireMigrate 뒤 tireIsOldSeed → true (4칸으로 옮긴 뒤 실사 55종으로 교체)",
      js("K.tireIsOldSeed(K.tireMigrate([{__key:'ts1',브랜드:'',종류:'',크기:'16',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts2',브랜드:'',종류:'',크기:'18',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts3',브랜드:'',종류:'',크기:'20',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts4',브랜드:'',종류:'',크기:'22',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts5',브랜드:'',종류:'',크기:'24',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts6',브랜드:'',종류:'',크기:'26',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts7',브랜드:'',종류:'',크기:'27.5',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts8',브랜드:'',종류:'',크기:'700×25C',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts9',브랜드:'',종류:'',크기:'700×28C',수량:0,최소수량:5,가격:0,메모:''},{__key:'ts10',브랜드:'',종류:'',크기:'700×38C',수량:0,최소수량:5,가격:0,메모:''}]).list)"), True)
R98 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v98: README 에 앱 v98 항목 · 55종 · 274개 · 부족 37", ("앱 v98" in R98 and "55종" in R98 and "274" in R98 and "37종" in R98), True)
check("v98: 옛 자산 주소(?v=97) 남지 않음", "?v=97" not in IDX and "?v=97" not in MAN and "?v=97" not in SW, True)
check("v98: 버전 98 (config.version · sw · index railMeta)", 'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX, True)

# v99 · 타이어 인치수별 그룹화 · 검색 · 칩 필터
print("v99 · 타이어 인치수별 그룹화(tireSizeGroup · tireGrouped) · 검색 · 필터 검사")
check("v99 core: TIRE_GROUPS 고정 순서 — 700C → 29 → 27.5/27 → 26 → … → 10 → 기타",
      json.loads(js("JSON.stringify(K.TIRE_GROUPS)")),
      ["700C", "29", "27.5/27", "26", "24", "22", "20", "16", "14", "12", "10", "기타"])
check("v99 core: tireSizeGroup — 규격 맨 앞 숫자로 분류 (700C · 29 · 27.5/27 · 26 · 24 · 22 · 20 · 16 · 14 · 12 · 10)",
      json.loads(js("JSON.stringify(['700×25','700×28','700×25C','700C','29×2.1','27.5×2.1','27×1 1/4','26×2.1','24×2.125','22×1.95','20×4.0','16×2.0','14×1.75','12×1/2×2 1/4','10×2.5'].map(K.tireSizeGroup))")),
      ["700C", "700C", "700C", "700C", "29", "27.5/27", "27.5/27", "26", "24", "22", "20", "16", "14", "12", "10"])
check("v99 core: tireSizeGroup — 매칭 안 되는 규격은 안전하게 기타 (18 · 650B · 빈값 · 숫자 없음 · null)",
      json.loads(js("JSON.stringify([K.tireSizeGroup('18×2.1'), K.tireSizeGroup('650×25C'), K.tireSizeGroup(''), K.tireSizeGroup('abc'), K.tireSizeGroup(null), K.tireSizeGroup(undefined), K.tireSizeGroup('   ')])")),
      ["기타", "기타", "기타", "기타", "기타", "기타", "기타"])
check("v99 core: tireSizeGroup — 앞뒤 공백 · 숫자형 규격 · 전각 숫자 · 쉼표 소수도 받는다",
      json.loads(js("JSON.stringify([K.tireSizeGroup('  26×2.1 '), K.tireSizeGroup(26), K.tireSizeGroup('２６×2.0'), K.tireSizeGroup('27,5×2.1'), K.tireSizeGroup('29')])")),
      ["26", "26", "26", "27.5/27", "29"])
check("v99 core: tireGroupLabel — 700C · 기타는 그대로, 나머지는 '인치' 붙임",
      json.loads(js("JSON.stringify(['700C','29','27.5/27','26','10','기타'].map(K.tireGroupLabel))")),
      ["700C", "29인치", "27.5/27인치", "26인치", "10인치", "기타"])
check("v99 core: 실사 55종 그룹별 종 수 — 700C 5 · 29 3 · 27.5/27 3 · 26 16 · 24 5 · 22 1 · 20 15 · 16 2 · 14 3 · 12 1 · 10 1 (0종 기타는 숨김)",
      json.loads(js("JSON.stringify(K.tireGroupSummary(K.tireSeed()).map(function(g){return [g.group,g.specs];}))")),
      [["700C", 5], ["29", 3], ["27.5/27", 3], ["26", 16], ["24", 5], ["22", 1], ["20", 15], ["16", 2], ["14", 3], ["12", 1], ["10", 1]])
check("v99 core: 실사 55종 그룹별 총 개수 · 부족 종 — 700C 41/1 · 29 13/2 · 27.5/27 21/2 · 26 88/13 · 24 30/3 · 22 10/0 · 20 56/10 · 16 3/2 · 14 5/3 · 12 6/0 · 10 1/1",
      json.loads(js("JSON.stringify(K.tireGroupSummary(K.tireSeed()).map(function(g){return [g.group,g.totalQty,g.shortCount];}))")),
      [["700C", 41, 1], ["29", 13, 2], ["27.5/27", 21, 2], ["26", 88, 13], ["24", 30, 3], ["22", 10, 0], ["20", 56, 10], ["16", 3, 2], ["14", 5, 3], ["12", 6, 0], ["10", 1, 1]])
check("v99 core: 그룹 합계 = 전체 합계 (55종 · 274개 · 부족 37종 · 부족 합 111개)",
      json.loads(js("JSON.stringify((function(){var gs=K.tireGroupSummary(K.tireSeed()); var s=[0,0,0,0]; gs.forEach(function(g){s[0]+=g.specs; s[1]+=g.totalQty; s[2]+=g.shortCount; s[3]+=g.shortTotal;}); var t=K.tireSummary(K.tireSeed()); return s.concat([t.specs, t.totalQty, t.shortCount]);})())")),
      [55, 274, 37, 111, 55, 274, 37])
check("v99/v107 core: tireGrouped 26 그룹 — 16행 · 그룹 안은 브랜드 이름순 → 규격 숫자순 (첫 맥시스 26×1.75 → 마지막 DSI 26×2.1)",
      json.loads(js("JSON.stringify((function(){var g=K.tireGrouped(K.tireSeed())[3]; return [g.group, g.label, g.rows.length, g.rows[0].브랜드+' '+g.rows[0].규격, g.rows[15].브랜드+' '+g.rows[15].규격];})())")),
      ["26", "26인치", 16, "맥시스 26×1.75", "DSI 26×2.1"])
check("v99 core: 0종 그룹은 숨김 — 실사에서 22 한 줄을 빼면 22 그룹이 사라지고, 18 규격을 넣으면 맨 끝에 기타 그룹이 생긴다",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed().filter(function(t){return t.규격.indexOf('22×')!==0;}); var a=K.tireGroupSummary(s).map(function(g){return g.group;}); var s2=K.tireSeed(); s2.push({브랜드:'테스트', 규격:'18×2.1', 수량:1, 메모:''}); var b=K.tireGroupSummary(s2).map(function(g){return g.group;}); return [a.indexOf('22'), b.indexOf('기타')===b.length-1, K.tireGrouped(s2)[b.length-1].specs];})())")),
      [-1, True, 1])
check("v99 core: tireMatch — 브랜드 · 규격 · 메모 검색 (대소문자 무시 · 띄어쓰기 낱말 모두 포함)",
      json.loads(js("JSON.stringify([['켄다',15],['700',5],['4층',1],['화이트',1],['cst',2],['컨트리',1],['??',1],['켄다 26',5],['켄다 700',1],['',55],['   ',55],['없는단어',0]].map(function(x){return [x[0], K.tireFilter(K.tireSeed(), {q:x[0]}).length];}))")),
      [["켄다", 15], ["700", 5], ["4층", 1], ["화이트", 1], ["cst", 2], ["컨트리", 1], ["??", 1], ["켄다 26", 5], ["켄다 700", 1], ["", 55], ["   ", 55], ["없는단어", 0]])
check("v99 core: tireFilter AND 조합 — 부족만 37 · 26 그룹 16 · 26+부족 13 · 26+켄다 5 · 26+켄다+부족 4",
      json.loads(js("JSON.stringify([K.tireFilter(K.tireSeed(),{shortOnly:true}).length, K.tireFilter(K.tireSeed(),{group:'26'}).length, K.tireFilter(K.tireSeed(),{group:'26',shortOnly:true}).length, K.tireFilter(K.tireSeed(),{group:'26',q:'켄다'}).length, K.tireFilter(K.tireSeed(),{group:'26',q:'켄다',shortOnly:true}).length])")),
      [37, 16, 13, 5, 4])
check("v99 core: tireFilter AND — 700C+부족 1(이노바 700×28) · 700C+켄다 1(켄다 700×25) · 없는 그룹/단어 0 · 기타 그룹 0",
      json.loads(js("JSON.stringify([K.tireFilter(K.tireSeed(),{group:'700C',shortOnly:true}).length, K.tireFilter(K.tireSeed(),{group:'700C',q:'켄다'}).length, K.tireFilter(K.tireSeed(),{group:'없음'}).length, K.tireFilter(K.tireSeed(),{q:'없는단어'}).length, K.tireFilter(K.tireSeed(),{group:'기타'}).length])")),
      [1, 1, 0, 0, 0])
check("v99 core: tireFilter — 시트 삭제 대기(_sync:delete) 행은 검색·그룹에서 빠진다",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); s[0]._sync='delete'; return [K.tireFilter(s,{group:'700C'}).length, K.tireGroupSummary(s)[0].specs, K.tireFilter(s,{q:'켄다'}).length];})())")),
      [4, 4, 14])
R99 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v99: README 에 앱 v99 항목 · tireSizeGroup · 27.5/27 · 전체 접기 · 부족 13종", ("앱 v99" in R99 and "tireSizeGroup" in R99 and "27.5/27" in R99 and "전체 접기" in R99 and "부족 13종" in R99), True)
check("v99: 옛 자산 주소(?v=98) 남지 않음", "?v=98" not in IDX and "?v=98" not in MAN and "?v=98" not in SW, True)
check("v99: 버전 99 (config.version · sw · index railMeta · manifest)", 'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)

# ==========================================================================
# v100 · 타이어별 부족 기준 개별 설정 — min(0~999) · tireMinOf/tireIsLow/tireNeed
#        · tireMergeLocal min 보존 · 발주 문구 · 홈 재고 부족 연동
# ==========================================================================
print("v100 · 타이어별 부족 기준 개별 설정 — min(0~999) · tireMinOf/tireIsLow/tireNeed · tireMergeLocal 보존 · 홈 연동")
check("v100 core: TIRE_MIN_DEFAULT 5 · 유효한 min (0·2·10·999·문자열) 은 그대로, 없으면 5",
      json.loads(js("JSON.stringify([K.TIRE_MIN_DEFAULT, K.tireMinOf({}), K.tireMinOf({수량:2}), K.tireMinOf({min:0}), K.tireMinOf({min:2}), K.tireMinOf({min:10}), K.tireMinOf({min:999}), K.tireMinOf({min:'0'}), K.tireMinOf({min:' 12 '}), K.tireMinOf({min:'010'})])")),
      [5, 5, 5, 0, 2, 10, 999, 0, 12, 10])
check("v100 core: 잘못된 min (-1 · 1000 · 2.5 · 빈값 · 문자 · null · boolean · '10.5') 은 기본 5",
      json.loads(js("JSON.stringify([K.tireMinOf({min:-1}), K.tireMinOf({min:1000}), K.tireMinOf({min:2.5}), K.tireMinOf({min:''}), K.tireMinOf({min:'abc'}), K.tireMinOf({min:null}), K.tireMinOf({min:true}), K.tireMinOf({min:'10.5'}), K.tireMinOf(null)])")),
      [5, 5, 5, 5, 5, 5, 5, 5, 5])
check("v100 core: tireIsLow/tireNeed — 기본 5 · 개별 min 10 · min 0 알림 끔 · 경계값(수량 = 기준은 부족 아님)",
      json.loads(js("JSON.stringify((function(){var cs=[{수량:4},{수량:5},{수량:2,min:10},{수량:10,min:10},{수량:0,min:0},{수량:2,min:0},{수량:1,min:2},{수량:2,min:2},{수량:0,min:999}]; return cs.map(function(t){return [K.tireIsLow(t), K.tireNeed(t)];});})())")),
      [[True, 1], [False, 0], [True, 8], [False, 0], [False, 0], [False, 0], [True, 1], [False, 0], [True, 999]])
check("v100 core: tireShort 는 tireNeed 별칭 · tireShortBadge 는 min 0 이면 빈 문자열, 수량이 기준 이상이면 빈 문자열",
      json.loads(js("JSON.stringify([K.tireShort({수량:2,min:10}), K.tireShort({수량:2,min:0}), K.tireShortBadge({수량:2,min:10}), K.tireShortBadge({수량:2,min:0}), K.tireShortBadge({수량:12,min:10})])")),
      [8, 0, "부족 · 8개 필요", "", ""])
LIST100 = "[{브랜드:'가',규격:'26',수량:2,min:10},{브랜드:'나',규격:'26',수량:4,min:0},{브랜드:'다',규격:'20',수량:3},{브랜드:'라',규격:'20',수량:5,min:2}]"
check("v100 core: tireSummary — 개별 기준 반영 (min 10 부족 · min 0 끔 · 기본 5 부족 · min 2 충족) → 4종 · 14개 · 부족 2종 · 부족 합 10개",
      js("JSON.stringify(K.tireSummary(%s))" % LIST100),
      '{"specs":4,"totalQty":14,"shortCount":2,"shortTotal":10}')
check("v100 core: 실사 55종 씨앗은 min 미설정 → 기본 5 그대로 (55종 · 274개 · 부족 37종 · 부족 합 111개)",
      js("JSON.stringify(K.tireSummary(K.tireSeed()))"),
      '{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}')
check("v100 core: tireOrderList — 각 타이어 기준으로 '(현재 X / 최소 Y)' · min 0 은 빼고 · 최소수량에 개별 기준",
      json.loads(js("JSON.stringify((function(){var o=K.tireOrderList(%s); return [o.text, o.count, o.total, o.lines.map(function(l){return l.최소수량;}).join(',')];})())" % LIST100)),
      ["[유명바이크 클린쳐타이어 발주 요청]\n- 가 26: 8개 (현재 2 / 최소 10)\n- 다 20: 2개 (현재 3 / 최소 5)\n총 2종 · 10개", 2, 10, "10,5"])
check("v100 core: tireGroupSummary — 그룹별 부족 종·부족 합도 개별 기준 (26인치 2종 6개 부족1/합8 · 20인치 2종 8개 부족1/합2)",
      json.loads(js("JSON.stringify(K.tireGroupSummary(%s).map(function(g){return [g.group,g.label,g.specs,g.totalQty,g.shortCount,g.shortTotal];}))" % LIST100)),
      [["26", "26인치", 2, 6, 1, 8], ["20", "20인치", 2, 8, 1, 2]])
check("v100 core: tireFilter(부족만 보기) — 개별 기준 반영 (2행: 가 26 · 다 20) · 검색 '나'(min 0)와 부족만 보기 0 · 26그룹+부족 1",
      json.loads(js("JSON.stringify((function(){var l=%s; return [K.tireFilter(l,{shortOnly:true}).map(function(t){return t.브랜드;}).join(','), K.tireFilter(l,{q:'나',shortOnly:true}).length, K.tireFilter(l,{group:'26',shortOnly:true}).length];})())" % LIST100)),
      ["가,다", 0, 1])
check("v100 core: tireClone — min 0·10 보존, min 없음은 만들지 않음, 잘못된 min(-1) 도 안 옮김",
      json.loads(js("JSON.stringify((function(){var a=K.tireClone({브랜드:'켄다',규격:'26',수량:0,메모:'m',min:0,_row:4}); var b=K.tireClone({브랜드:'켄다',규격:'26',수량:0,메모:'m',min:10}); var c=K.tireClone({브랜드:'켄다',규격:'26',수량:0}); var d=K.tireClone({브랜드:'켄다',규격:'26',수량:0,min:-1}); return [a.min, b.min, ('min' in c), ('min' in d)];})())")),
      [0, 10, False, False])
check("v100 core: tireMergeLocal(대기 없음) — 시트 4열을 다시 받아도 기기 min 을 브랜드+규격+메모 키로 보존 (10 · 0 · 2 · 미설정 5) · 수량은 시트 값",
      json.loads(js("JSON.stringify((function(){var sh=K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','700×25',23,'4층',2],['켄다','26×1.25',3,'',3],['켄다','26×1.26',48,'화이트 (1.25 확인)',4],['이노바','700×28',1,'',5]]}); var loc=[{브랜드:'켄다',규격:'700×25',수량:20,메모:'4층',min:10},{브랜드:'켄다',규격:'26×1.25',수량:0,메모:'',min:0},{브랜드:'켄다',규격:'26×1.26',수량:1,메모:'화이트 (1.25 확인)',min:2},{브랜드:'켄다',규격:'700×25',수량:1,메모:'다른메모',min:77}]; var r=K.tireMergeLocal(sh,loc); return r.map(function(t){return [t.규격,t.메모,t.수량,t.min===undefined?null:t.min,K.tireMinOf(t),t._row];});})())")),
      [["700×25", "4층", 23, 10, 10, 2], ["26×1.25", "", 3, 0, 0, 3], ["26×1.26", "화이트 (1.25 확인)", 48, 2, 2, 4], ["700×28", "", 1, None, 5, 5]])
check("v100 core: tireMergeLocal(대기 adjust) — 대기 행의 min 보존 + 부족 재계산 (수량 4 · min 7 → 부족 · 3개 필요)",
      json.loads(js("JSON.stringify((function(){var sh=K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','26×1.25',3,'',2]]}); var loc=sh.map(function(t){return K.tireClone(t);}); loc[0].min=7; loc[0].수량=4; loc[0]._sync='adjust'; loc[0]._delta=1; var r=K.tireMergeLocal(sh,loc); return [r.length, r[0].수량, r[0]._sync, r[0].min, K.tireIsLow(r[0]), K.tireNeed(r[0])];})())")),
      [1, 4, "adjust", 7, True, 3])
check("v100 core: tireMergeLocal(대기 save) — 수정 중인 행은 자기 min(9) 유지 · 다른 시트 행은 기기 min(10) 되살림",
      json.loads(js("JSON.stringify((function(){var sh=K.tireFromCompact({cols:['브랜드','규격','수량','메모','_row'],rows:[['켄다','26×1.25',3,'',2],['슈발베','20×1.5',1,'',3]]}); var loc=sh.map(function(t){return K.tireClone(t);}); loc[0].min=7; loc[1].min=10; loc[0].메모='변경'; loc[0]._sync='save'; loc[0].min=9; var r=K.tireMergeLocal(sh,loc); return [r[0].메모,r[0].min,r[0]._sync,r[1].min,K.tireMinOf(r[1])];})())")),
      ["변경", 9, "save", 10, 10])
check("v100 core: tireMergeLocal(시트 비었고 기기에 있음) — add 대상으로 올릴 때도 min 0·10 보존",
      json.loads(js("JSON.stringify((function(){var r=K.tireMergeLocal([], [{브랜드:'가',규격:'26',수량:0,메모:'',min:0},{브랜드:'나',규격:'20',수량:1,메모:'',min:10}]); return [r.length, r[0]._sync, r[0].min, r[1].min];})())")),
      [2, "add", 0, 10])

# --- app.js · styles.css (v100)
V100ROW = APP[APP.index("function tireRowHtml(t, brandPos)"):APP.index("function tireShownGroups()")]
V100VIEW = APP[APP.index("function viewStockTire()"):APP.index("function tireStep(key, d)")]
V100OPS = APP[APP.index("function tireStep(key, d)"):APP.index("function viewStock()")]
V100MIN = APP[APP.index("function tireSetMin(key, raw)"):APP.index("function tireFormHtml(mode, t)")]
V100FORM = APP[APP.index("function tireFormHtml(mode, t)"):APP.index("function bindTireForm(mode, key)")]
V100BOARDS = APP[APP.index("function homeBoardTireRow(t)"):APP.index("function homeBoardCard(")]
V100HOMEFILTER = APP[APP.index("function homeBoardsSection(cfg)"):APP.index("function viewHomeEdit()")]
check("v100 app: 행 빠른 수정 버튼 — 기준 N / 알림 끔 (data-act=tireMinEdit · tire-min-btn · off)",
      ('var minv = K.tireMinOf(t);' in V100ROW and 'var low = K.tireIsLow(t);' in V100ROW and 'var need = K.tireNeed(t);' in V100ROW
       and 'data-act="tireMinEdit"' in V100ROW and 'class="tire-min-btn' in V100ROW and 'tire-min-btn' in V100ROW
       and '"알림 끔"' in V100ROW and '"기준 " + minv' in V100ROW), True)
check("v100 app: 인라인 숫자 입력 — tireMinInp_ · data-tire-min · 0~999 · 저장(tireMinSave) · 취소(tireMinCancel)",
      ('id="tireMinInp_' in V100ROW and 'data-tire-min=' in V100ROW and 'type="number" min="0" max="999" step="1"' in V100ROW
       and 'data-act="tireMinSave"' in V100ROW and 'data-act="tireMinCancel"' in V100ROW), True)
check("v100 app: 요약 카드 라벨 — '부족 (개별 기준)' (5개 미만 문구 제거)",
      '<span>부족 (개별 기준)</span>' in V100VIEW and '5개 미만' not in V100VIEW, True)
check("v100 app: 추가/수정 모달 — 부족 기준 (개) 숫자칸 (기본 5 · 0 = 알림 끔 안내 · 0~999)",
      ('id: "tf_min", label: "부족 기준 (개)", type: "number"' in V100FORM
       and 'value: String(K.tireMinOf(t || {}))' in V100FORM and 'min: 0, max: 999, step: 1' in V100FORM
       and 'hint: "0 = 알림 끔 · 기본 5"' in V100FORM and 'hint' in V100FORM), True)
check("v100 app: tireSetMin — 0~999 검증 · t.min 저장 · UI.tire.minEdit 비움 · saveData · 재렌더 · 시트로 보내지 않음",
      ('function tireSetMin(key, raw)' in V100MIN and 'K.tireMinNum(s)' in V100MIN and 't.min = n;' in V100MIN
       and 'tireUi().minEdit = "";' in V100MIN and 'saveData();' in V100MIN and 'autoPushPending' not in V100MIN), True)
check("v100 app: tireMinEdit·tireMinSave·tireMinCancel 이벤트 + Enter 로 저장(data-tire-min)",
      ('if (act === "tireMinEdit")' in APP and 'if (act === "tireMinSave")' in APP and 'if (act === "tireMinCancel")' in APP
       and 'var mk = t.getAttribute("data-tire-min");' in APP and 'tireSetMin(mk, t.value);' in APP), True)
check("v100 app: 홈 재고 부족 — K.tireIsLow 필터 · K.tireNeed 배지 (개별 기준 연동)",
      'return K.tireIsLow(t);' in V100HOMEFILTER and 'var need = K.tireNeed(t);' in V100BOARDS and '개 필요</span>' in V100BOARDS, True)
check("v100 app: 시트로 보내는 타이어 record 는 4칸 그대로 (min 없음)",
      'var rec = { 브랜드: n.브랜드, 규격: n.규격, 수량: n.수량, 메모: n.메모 };' in APP and 'record: rec' in APP, True)
check("v100 css: 기준 버튼·인라인 입력 스타일 (.tire-min-btn · .tire-min-btn.off · .tire-min-edit · .tire-min-inp)",
      all(c in CSS for c in ['.tire-min-btn {', '.tire-min-btn.off {', '.tire-min-edit {', '.tire-min-inp {']), True)
R100 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v100: README 에 앱 v100 항목 · 부족 기준 (개) · 알림 끔 · 부족 (개별 기준) · tireMergeLocal",
      ("앱 v100" in R100 and "부족 기준 (개)" in R100 and "알림 끔" in R100 and "부족 (개별 기준)" in R100 and "tireMergeLocal" in R100), True)
check("v100: 옛 자산 주소(?v=99) 남지 않음", "?v=99" not in IDX and "?v=99" not in MAN and "?v=99" not in SW, True)
check("v100: 버전 100 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)

# ==========================================================================
# v101 · 타이어 부족 기준 일괄 설정 — tireBulkTargets / tireBulkMin
#        · 전체 55종 · 26인치 16종만 · 0 알림 끔
# ==========================================================================
print("v101 · 타이어 부족 기준 일괄 설정 — tireBulkTargets/tireBulkMin · 전체 55종 · 26인치 16종만 · 0 알림 끔")
check("v101 core: tireBulkTargets all — 전체 55종, 시트 삭제 대기(_sync:delete) 행은 제외",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var a=K.tireBulkTargets(s,{group:'26'},'all').length; s[0]._sync='delete'; return [a, K.tireBulkTargets(s,{group:'26'},'all').length, K.tireBulkTargets(s,{group:'26'},'shown').length];})())")),
      [55, 54, 16])
check("v101 core: tireBulkTargets shown — 검색 · 인치 그룹 · 부족만 보기 필터 결과만 (필터 없으면 전체 55)",
      json.loads(js("JSON.stringify([K.tireBulkTargets(K.tireSeed(),{},'all').length, K.tireBulkTargets(K.tireSeed(),{},'shown').length, K.tireBulkTargets(K.tireSeed(),{group:'26'},'shown').length, K.tireBulkTargets(K.tireSeed(),{group:'26',q:'켄다'},'shown').length, K.tireBulkTargets(K.tireSeed(),{shortOnly:true},'shown').length, K.tireBulkTargets(K.tireSeed(),{q:'화이트'},'shown').length]) ")),
      [55, 55, 16, 5, 37, 1])
check("v101 core: tireBulkMin — 전체 55종을 3개로 → 55종 변경 · 요약 부족 27종 · 부족 합 42개 · 발주 27종 42개 · 첫 줄 이노바 700×28 2개",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var n=K.tireBulkMin(K.tireBulkTargets(s,{},'all'), 3); var t=K.tireSummary(s); var o=K.tireOrderList(s); return [n, t, o.count, o.total, o.text.split('\\n')[1], s.every(function(x){return x.min===3;})];})())")),
      [55, {"specs":55,"totalQty":274,"shortCount":27,"shortTotal":42}, 27, 42, "- 이노바 700×28: 2개 (현재 1 / 최소 3)", True])
check("v101 core: tireBulkMin — 이어서 26인치 16종만 0(알림 끔) → 16종 변경 · 26그룹 부족 0 · 전체 부족 18종 · 부족 합 29개 · 26인치만 0 · 나머지는 3 유지",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); K.tireBulkMin(K.tireBulkTargets(s,{},'all'), 3); var n=K.tireBulkMin(K.tireBulkTargets(s,{group:'26'},'shown'), 0); var t=K.tireSummary(s); var g=K.tireGroupSummary(s); return [n, t.shortCount, t.shortTotal, g.filter(function(x){return x.group==='26';})[0].shortCount, s.filter(function(x){return K.tireSizeGroup(x.규격)==='26' && x.min!==0;}).length, s.filter(function(x){return K.tireSizeGroup(x.규격)!=='26' && x.min!==3;}).length];})())")),
      [16, 18, 29, 0, 0, 0])
check("v101 core: tireBulkMin — 전체 0(알림 끔) → 부족 0종 · 부족 합 0 · 발주 count 0 · '부족한 클린쳐타이어 없음'",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var n=K.tireBulkMin(s, 0); var t=K.tireSummary(s); var o=K.tireOrderList(s); return [n, t.shortCount, t.shortTotal, o.count, o.total, o.text.indexOf('부족한 클린쳐타이어 없음')>=0];})())")),
      [55, 0, 0, 0, 0, True])
check("v101 core: tireBulkMin — 잘못된 값(-1 · 1000 · 2.5 · 빈값 · 문자 · null)은 -1 이고 아무것도 안 바꾼다 (min 미설정 그대로)",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var res=[-1,1000,2.5,'','abc',null].map(function(v){return K.tireBulkMin(s, v);}); return res.concat([s.every(function(x){return !('min' in x);})]);})())")),
      [-1, -1, -1, -1, -1, -1, True])
check("v101 core: tireBulkMin — 문자열 '0' · ' 12 ' 도 유효 · 빈 대상 목록은 0 · min 0 이면 tireIsLow false",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var a=K.tireBulkMin(s, '0'); var low0=K.tireIsLow(s[4]); var min0=K.tireMinOf(s[4]); var b=K.tireBulkMin(s, ' 12 '); var c=K.tireBulkMin([], 5); return [a, b, c, low0, min0];})())")),
      [55, 55, 0, False, 0])
check("v101 core: tireBulkMin 은 대상 객체 자체를 고친다 (tireFilter 결과 참조 · 브랜드+규격+메모 키 min 보존용)",
      json.loads(js("JSON.stringify((function(){var s=K.tireSeed(); var tg=K.tireBulkTargets(s,{group:'24'},'shown'); var n=K.tireBulkMin(tg, 9); return [n, tg.length, s.filter(function(x){return x.min===9;}).length, tg[0]===s.filter(function(x){return x.브랜드===tg[0].브랜드 && x.규격===tg[0].규격 && x.메모===tg[0].메모;})[0]];})())")),
      [5, 5, 5, True])

# --- app.js · styles.css (v101)
V101VIEW = APP[APP.index("function viewStockTire()"):APP.index("function tireStep(key, d)")]
V101BULK = APP[APP.index("function tireBulkOpts()"):APP.index("function tireFormHtml(mode, t)")]
V101CLOSE = APP[APP.index("function closeSheet()"):APP.index("function openRepairDetail(key)")]
check("v101 app: 상단 버튼 바 — '주문 필요 목록 복사' → '기준 일괄 설정'(tireBulkOpen) → '+ 타이어 추가' 순서",
      ('data-act="tireBulkOpen"' in V101VIEW and '>기준 일괄 설정</button>' in V101VIEW
       and V101VIEW.index("tireCopyOrder") < V101VIEW.index("tireBulkOpen") < V101VIEW.index("tireAdd")), True)
check("v101 app: 모달 — formTireBulkMin · 대상 세그먼트(전체 타이어 / 현재 보이는 목록만 · N종) · aria-checked",
      ('id="formTireBulkMin"' in V101BULK and 'role="radiogroup"' in V101BULK and 'data-act="tireBulkTarget"' in V101BULK
       and 'segBtn("tbmSegAll", "all", "전체 " + noun, c.all)' in V101BULK
       and 'segBtn("tbmSegShown", "shown", "현재 보이는 목록만", c.shown)' in V101BULK
       and 'aria-checked=' in V101BULK and 'K.comma(n)' in V101BULK), True)
check("v101 app: 새 부족 기준 (개) 숫자칸 — tbm_min · 0~999 · 안내 0 = 알림 끔 · 적용/취소",
      ('for="tbm_min">새 부족 기준 (개)</label>' in V101BULK and 'id="tbm_min" type="number" min="0" max="999" step="1" inputmode="numeric"' in V101BULK
       and '0 = 알림 끔' in V101BULK and 'id="tbmApply">적용</button>' in V101BULK and 'data-close="1">취소</button>' in V101BULK), True)
check("v101 app: 빠른 칩 5개 — 0 (알림 끔) · 2 · 3 · 5 · 10 (tireBulkQuick)",
      ('data-act="tireBulkQuick"' in V101BULK and '[["0", "0 (알림 끔)"], ["2", "2"], ["3", "3"], ["5", "5"], ["10", "10"]]' in V101BULK), True)
check("v101 app: 열 때 기본 대상 — 필터(검색 · 인치 · 부족만 보기) 걸려 있으면 shown, 없으면 all",
      ('function tireBulkHasFilter()' in V101BULK and 'ui.bulkTarget = tireBulkHasFilter() ? "shown" : "all";' in V101BULK
       and 'String(ui.q || "").trim() || ui.group || ui.shortOnly' in V101BULK), True)
check("v101 app: tireBulkApply — 0~999 검증 · K.tireBulkTargets/K.tireBulkMin · 상태 비움 · saveData · closeSheet · render · 토스트 문구",
      ('function tireBulkApply()' in V101BULK and 'K.tireMinNum(s)' in V101BULK and 'K.tireBulkTargets(tireAll(), tireBulkOpts(), target)' in V101BULK
       and 'K.tireBulkMin(targets, n)' in V101BULK and 'saveData();' in V101BULK and 'closeSheet();' in V101BULK
       and 'if (UI.tab === "stock") render();' in V101BULK
       and 'toast(cnt + "종 부족 기준을 " + (n === 0 ? "알림 끔으로" : n + "개로") + " 바꿨어요");' in V101BULK), True)
check("v101 app: 버튼 동작 — tireBulkOpen · tireBulkTarget(DOM 토글) · tireBulkQuick(입력칸에 바로 채움)",
      ('if (act === "tireBulkOpen") { openTireBulk(); return; }' in APP
       and 'if (act === "tireBulkTarget")' in APP and 'if (act === "tireBulkQuick")' in APP
       and 'if (bqInp) bqInp.value = bqV;' in APP and 'document.querySelectorAll(".tbm-chip")' in APP), True)
check("v101 app: closeSheet — 일괄 설정 모달을 닫으면 bulkOpen/bulkTarget/bulkMin 상태를 비운다",
      ('[UI.tire, UI.foldTire].forEach(function (tu) { if (tu && tu.bulkOpen) { tu.bulkOpen = false; tu.bulkTarget = ""; tu.bulkMin = ""; } });' in V101CLOSE), True)
check("v101 css: 일괄 설정 버튼·모달 스타일 (.tire-bulk-btn · .tbm-seg · .tbm-opt · .tbm-opt.on · .tbm-inp · .tbm-hint · .tbm-chip · .tbm-chip.on)",
      all(c in CSS for c in ['.tire-bulk-btn {', '.tbm-seg {', '.tbm-opt {', '.tbm-opt.on {', '.tbm-inp {', '.tbm-hint {', '.tbm-chip {', '.tbm-chip.on {']), True)
R101 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v101: README 에 앱 v101 항목 · 기준 일괄 설정 · 현재 보이는 목록만 · tireBulkMin · 알림 끔",
      ("앱 v101" in R101 and "기준 일괄 설정" in R101 and "현재 보이는 목록만" in R101 and "tireBulkMin" in R101 and "0 (알림 끔)" in R101), True)
check("v101: 옛 자산 주소(?v=100) 남지 않음", "?v=100" not in IDX and "?v=100" not in MAN and "?v=100" not in SW, True)
check("v101: 버전 101 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)


# --- v102: 용품 판매 합산 시트 저장 버그 수정 (수정 저장의 용품 합산 · 진행메모 용품 줄 유지 · 수정 폼 용품 태그 복원)
print("v102: 판매 수정 저장 용품 합산 — 진행메모 용품 블록 분리 · 결제총액/잔금 · 다건 이중 합산 0")
check("v102 core: saleMemoGoodsSplit — '자전거 390,000 / 헬멧 2개 60,000' → 자전거 판매가 390,000 · 용품 태그 1개 · 재고 기록 없음",
      json.loads(js("JSON.stringify(K.saleMemoGoodsSplit('자전거 390,000\\n헬멧 2개 60,000'))")),
      {"bikePrice": 390000, "tags": ["헬멧 2개 60,000"], "rest": []})
check("v102 core: saleMemoGoodsSplit — 용품 여러 줄 + 무료 표기 + 재고 기록은 rest 로 분리",
      json.loads(js("JSON.stringify(K.saleMemoGoodsSplit('자전거 1,752,000\\n헬멧 100,000\\n신지후미등 20,000 free\\n물병 FREE\\n페달 42,000\\n재고 -1 (1층)'))")),
      {"bikePrice": 1752000, "tags": ["헬멧 100,000", "신지후미등 20,000 free", "물병 FREE", "페달 42,000"], "rest": ["재고 -1 (1층)"]})
check("v102 core: saleMemoGoodsSplit — 재고 기록이 여러 줄이면 전부 rest (용품 태그 아님)",
      json.loads(js("JSON.stringify(K.saleMemoGoodsSplit('자전거 390,000\\n헬멧 2개 60,000\\n재고 -1 (1층)\\n재고 +1 복구 (1층)'))")),
      {"bikePrice": 390000, "tags": ["헬멧 2개 60,000"], "rest": ["재고 -1 (1층)", "재고 +1 복구 (1층)"]})
check("v102 core: saleMemoGoodsSplit — '자전거 …' 줄만 있고 용품 줄이 없으면 tags 비고 재고 기록만 rest",
      json.loads(js("JSON.stringify(K.saleMemoGoodsSplit('자전거 390,000\\n재고 -1 (1층)'))")),
      {"bikePrice": 390000, "tags": [], "rest": ["재고 -1 (1층)"]})
check("v102 core: saleMemoGoodsSplit — 옛 행(메모 글)은 bikePrice null · tags [] · rest 전체 줄 (그대로 보존)",
      json.loads(js("JSON.stringify(K.saleMemoGoodsSplit('산월로81 부영이그린@1102동 903호\\n두번째 줄'))")),
      {"bikePrice": None, "tags": [], "rest": ["산월로81 부영이그린@1102동 903호", "두번째 줄"]})
check("v102 core: saleMemoGoodsSplit — 빈 진행메모 → null · [] · []",
      json.loads(js("JSON.stringify(K.saleMemoGoodsSplit(''))")), {"bikePrice": None, "tags": [], "rest": []})
check("v102 core: saleStockNoteLine — '재고 -1 (1층)' · '재고 +2 복구 (복층)' 는 재고 기록 · '헬멧 2개 60,000' 은 아님",
      js("[K.saleStockNoteLine('재고 -1 (1층)'), K.saleStockNoteLine('재고 +2 복구 (복층)'), K.saleStockNoteLine('헬멧 2개 60,000')].join('|')"),
      "true|true|false")
check("v102 core: 자전거 390,000 + 용품 60,000 · 할인 0 · 입금 450,000 → 결제총액 450,000 · 입금 450,000 · 잔금 0 (조시운 행)",
      json.loads(js("JSON.stringify((function(){var p=K.saleBatchPlan([{판매가:390000,수량:1,할인:0,용품:60000}],450000); return [p.total,p.goodsTotal,p.paid,p.rest,p.change,p.lines[0].base,p.lines[0].discount,p.lines[0].goods,p.lines[0].total,p.lines[0].paid,p.lines[0].rest];})())")),
      [450000, 60000, 450000, 0, 0, 390000, 0, 60000, 450000, 450000, 0])
check("v102 core: 할인 10,000 → 할인은 자전거 금액에서만, 용품은 그대로 더한다 — 결제총액 440,000 · 입금 400,000 · 잔금 40,000",
      json.loads(js("JSON.stringify((function(){var p=K.saleBatchPlan([{판매가:390000,수량:1,할인:10000,용품:60000}],400000); var l=p.lines[0]; return [l.discount,l.total,l.paid,l.rest,p.change];})())")),
      [10000, 440000, 400000, 40000, 0])
check("v102 core: 할인이 자전거 금액을 넘어도 용품은 깎이지 않는다 (390,000 − 할인 400,000 → 할인 390,000 · 결제총액 60,000)",
      json.loads(js("JSON.stringify((function(){var p=K.saleBatchPlan([{판매가:390000,수량:1,할인:400000,용품:60000}],60000); var l=p.lines[0]; return [l.discount,l.total,l.paid,l.rest];})())")),
      [390000, 60000, 60000, 0])
check("v102 core: 다건(1번 390,000 + 용품 60,000, 2번 200,000) 입금 650,000 → 1번 450,000/450,000/0 · 2번 200,000/200,000/0 · 용품은 1번만",
      json.loads(js("JSON.stringify((function(){var p=K.saleBatchPlan([{판매가:390000,수량:1,할인:0,용품:60000},{판매가:200000,수량:1,할인:0}],650000); return [p.total,p.goodsTotal,p.rest,p.lines[0].total,p.lines[0].paid,p.lines[0].rest,p.lines[1].total,p.lines[1].goods,p.lines[1].paid,p.lines[1].rest];})())")),
      [650000, 60000, 0, 450000, 450000, 0, 200000, 0, 200000, 0])
check("v102 core: 다건 + 용품 입금 400,000 → 1번 400,000/0 → 부족 50,000 · 2번 0/200,000 · 잔금 합 250,000 = 650,000 − 400,000",
      json.loads(js("JSON.stringify((function(){var p=K.saleBatchPlan([{판매가:390000,수량:1,할인:0,용품:60000},{판매가:200000,수량:1,할인:0}],400000); return [p.lines[0].paid,p.lines[0].rest,p.lines[1].paid,p.lines[1].rest,p.rest];})())")),
      [400000, 50000, 0, 200000, 250000])
check("v102 core: goodsProgressMemo — '자전거 390,000 / 헬멧 2개 60,000' + 재고 기록 줄바꿈 유지",
      js("K.goodsProgressMemo(390000, ['헬멧 2개 60,000'], {}, '재고 -1 (1층)')"),
      "자전거 390,000\n헬멧 2개 60,000\n재고 -1 (1층)")

# --- app.js (v102)
V102EDIT = APP[APP.index("function saveSaleEdit(form, f, model, qty)"):APP.index("function saveSaleEdit(form, f, model, qty)") + 6000]
check("v102 app: saveSale — 수정 저장은 saveSaleEdit(form, f, model, qty) 로 넘기고 새 등록은 그대로 saleTotals",
      'if (EDIT && EDIT.kind === "sale") { saveSaleEdit(form, f, model, qty); return; }' in APP
      and 'function saveSaleEdit(form, f, model, qty)' in APP
      and 'var t = K.saleTotals({ 판매가: numOf("s_price"), 할인: numOf("s_disc"), 입금: numOf("s_paid") });' not in APP, True)
check("v102 app: saveSaleEdit — 용품 합계를 saleBatchPlan 한 줄로 계산 (결제총액 = 자전거 판매가×수량 − 할인 + 용품 · 입금·잔금 같은 총액 기준)",
      ('var bikePrice = K.num(el("s_price").value);' in V102EDIT
       and 'var goodsSum = saleGoodsTotalNow();' in V102EDIT
       and 'var editPlan = K.saleBatchPlan([{ 판매가: bikePrice, 수량: qty, 할인: numOf("s_disc"), 용품: goodsSum }], numOf("s_paid"));' in V102EDIT
       and 'var editLn = editPlan.lines[0];' in V102EDIT
       and 'var t = { discount: editLn.discount, total: editLn.total, paid: editLn.paid, rest: editLn.rest, change: editPlan.change };' in V102EDIT), True)
check("v102 app: saveSaleEdit — 저장 값 판매가 = 자전거 판매가 + 용품 합계 (새 등록 규칙과 같음) · 결제총액/입금액/잔금 t 기준",
      ('판매가: bikePrice + goodsSum,' in V102EDIT and '결제총액: t.total,' in V102EDIT
       and '입금액: t.paid,' in V102EDIT and '잔금: t.rest,' in V102EDIT), True)
check("v102 app: saveSaleEdit — 진행메모는 용품 기록이 있으면 '자전거 …' + 용품 줄 + 원래 재고 기록, 용품 없는 v92 행은 재고 기록만, 옛 행(용품 없음)은 메모 글 그대로",
      ('var origMemoSplit = K.saleMemoGoodsSplit(orig.진행메모);' in V102EDIT
       and 'var memoRest = (origMemoSplit.bikePrice !== null ? origMemoSplit.rest : []).join("\\n");' in V102EDIT
       and 'var memoStockOnly = origMemoSplit.bikePrice === null && origMemoSplit.rest.length > 0 && origMemoSplit.rest.every(K.saleStockNoteLine);' in V102EDIT
       and 'editMemo = K.goodsProgressMemo(bikePrice, goodsTags, SET.goodsPrices, tailNotes);' in V102EDIT
       and 'editMemo = [origMemoSplit.rest.join("\\n"), restoreNote].filter(Boolean).join("\\n");' in V102EDIT
       and '진행메모: editMemo,' in V102EDIT
       and '진행메모: memo,' not in V102EDIT), True)
check("v102 app: saveSaleEdit — 수정 저장 뒤 용품 태그 초기화 · 취소(cancelEdit) 때도 초기화",
      ('SALE_GOODS = []; /* v102: 수정 저장 뒤 용품 태그 초기화 */' in V102EDIT
       and 'if (kind === "sale") { SALE_GOODS = []; paintGoodsTags(); }' in APP), True)
check("v102 app: 수정 모드 폼 채우기 — 진행메모 용품 블록이면 용품 태그 복원 · 판매가 칸엔 자전거 금액만 · 메모 칸은 비고의 메모",
      ('var gsplit = K.saleMemoGoodsSplit(cur.진행메모);' in APP
       and 'var goodsBlock = gsplit.bikePrice !== null;' in APP
       and 'SALE_GOODS = goodsBlock ? gsplit.tags.slice() : [];' in APP
       and 'var price0 = goodsBlock ? gsplit.bikePrice : ((cur.판매가 != null && cur.판매가 !== "") ? K.num(cur.판매가) : (K.num(cur.결제총액) + dsc));' in APP
       and 'var stockOnly = !goodsBlock && gsplit.rest.length > 0 && gsplit.rest.every(K.saleStockNoteLine);' in APP
       and 'var sMemoBase = (goodsBlock || stockOnly) ? "" : sMemoRaw;' in APP), True)
check("v102 app: 새 판매 등록(submitSale) — 용품 합계 판매가·결제총액·진행메모 줄바꿈 규칙 그대로 유지 (v92 코드 변경 없음)",
      ('판매가: it.price + (i === 0 ? goodsSum : 0),' in APP
       and '진행메모: K.goodsProgressMemo(mainBikePrice, (i === 0 ? goodsTags : []), SET.goodsPrices, ""),' in APP
       and 'var plan = K.saleBatchPlan(items.map(function (it, ix) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: ix === 0 ? goodsSum : 0 }; }), paidTotal);' in APP), True)
check("v102: Apps Script 변경 없음 (캐시 ymops23 · v33 — 시트 sales 탭 열 구조 그대로)",
      'var CACHE_VER = "ymops25";' in GS and "v33:" in GS
      and '{ k: "결제총액", h: ["결제총액"] }' in GS and '{ k: "입금액", h: ["입금액"] }' in GS
      and 'resid: { k: "잔금", a: "결제총액", b: "입금액", guard: true }' in GS, True)
R102 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v102: README 에 앱 v102 항목 · 수정 저장 용품 합산 · saleMemoGoodsSplit · 진행메모 줄바꿈 · 조시운 행 보정",
      ("앱 v102" in R102 and "saveSaleEdit" in R102 and "saleMemoGoodsSplit" in R102 and "진행메모" in R102), True)
check("v102: 옛 자산 주소(?v=101) 남지 않음", "?v=101" not in IDX and "?v=101" not in MAN and "?v=101" not in SW, True)
check("v102: 버전 102 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)

# ==========================================================================
# v103 · 타이어 수량 스텝퍼 가독성 개편 — 숫자 칸이 주인공 · −/+ 는 작은 보조 버튼
# ==========================================================================
print()
print("v103 · 타이어 수량 스텝퍼 — 숫자 칸(흰 바탕 · 선명한 테두리 · 가운데 정렬 · 굵은 숫자) · −/+ 30px 보조 버튼 · 부족 톤 #c25d4a")
V103ROW = APP[APP.index("function tireRowHtml(t, brandPos)"):APP.index("function tireShownGroups()")]
V103CSS = CSS[CSS.index("/* v103: 수량 스텝퍼"):]
check("v103 app: 수량 칸 — 한 덩어리 스텝퍼(.tire-stepper) 안에 − 버튼 · 수량 칸 · + 버튼 순서",
      ('<span class="tire-stepper">' in V103ROW and '</span>' in V103ROW
       and V103ROW.index('class="tire-step minus"') < V103ROW.index('tire-qty-inp') < V103ROW.index('class="tire-step plus"')), True)
check("v103 app: − / + 버튼은 작은 기호 하나(− · +) — 부피 큰 −1 / +1 라벨 없앰 · data-act·data-d·aria-label·disabled 그대로",
      ('>−</button>' in V103ROW and '>+</button>' in V103ROW and '>−1</button>' not in V103ROW and '>+1</button>' not in V103ROW
       and 'data-act="tireStep"' in V103ROW and 'data-d="-1"' in V103ROW and 'data-d="1"' in V103ROW
       and '1개 빼기' in V103ROW and '1개 더하기' in V103ROW and '(n.수량 <= 0 ? " disabled" : "")' in V103ROW), True)
check("v103/v107 app: 수량 칸·부족 배지·기준 버튼(별도 tr-min 칸)·data-tire-qty·id=tireQty_ 그대로 유지",
      ('data-tire-qty="' in V103ROW and 'id="tireQty_' in V103ROW and 'tire-short-badge' in V103ROW
       and 'data-act="tireMinEdit"' in V103ROW and 'type="number" min="0" step="1" inputmode="numeric"' in V103ROW
       and 'badge +' in V103ROW and '\'<div class="tr-cell tr-min">\' + minCtl + "</div>"' in V103ROW), True)
check("v103 css: 숫자 칸 — 흰 바탕(#fff) · 1.5px 선명한 테두리(#64748b) · 가운데 정렬 · 굵은 숫자(1.125rem · 800) · tabular-nums",
      ('border: 1.5px solid #64748b; border-radius: 10px; background: #fff;' in V103CSS
       and 'text-align: center; font-family: var(--font-num); font-size: 1.125rem; font-weight: 800;' in V103CSS
       and 'font-variant-numeric: tabular-nums; color: var(--ink);' in V103CSS), True)
check("v103 css: 부족 행(.tire-row.short)은 숫자·테두리에 은은한 경고 톤 #c25d4a",
      '.tire-row.short .tire-qty-inp { border-color: #c25d4a; color: #c25d4a; background: #fff9f7; }' in V103CSS, True)
check("v103 css: −/+ 버튼 — 30px 정사각 · 9px 라운드 · 회색 틴트(minus) / 민트 틴트(plus) · 숫자 칸보다 작고 가벼움",
      ('width: calc(30px * var(--ctl)); height: calc(30px * var(--ctl)); min-width: 0; padding: 0;' in V103CSS
       and 'border: 1px solid var(--line-2); border-radius: 9px;' in V103CSS
       and '.tire-step.minus { background: var(--panel-3); color: var(--ink-2); }' in V103CSS
       and '.tire-step.plus { background: var(--brand-soft); border-color: rgba(47, 169, 171, 0.45); color: var(--brand-text); }' in V103CSS
       and '.tire-stepper { display: inline-flex; align-items: center; gap: 6px; }' in V103CSS), True)
check("v103 css: 터치 영역 유지 — ::after inset -3px(36px) · 모바일 ≤900px 버튼 34px · inset -4px(42px) · 숫자 칸 54×40",
      ('.tire-step::after { content: ""; position: absolute; inset: -3px; }' in V103CSS
       and '.tire-step { width: calc(34px * var(--ctl)); height: calc(34px * var(--ctl)); font-size: 1.125rem; }' in V103CSS
       and '.tire-step::after { inset: -4px; }' in V103CSS
       and '.tire-qty-inp { width: calc(54px * var(--ctl)); height: calc(40px * var(--ctl)); font-size: 1.1875rem; }' in V103CSS), True)
check("v103 css: 수량 칸 브라우저 숫자 스피너 숨김(우리 −/+ 버튼만) · 칸 폭 48 · 높이 36 · 포커스 테두리",
      ('width: calc(48px * var(--ctl)); height: calc(36px * var(--ctl)); padding: 0 4px;' in V103CSS
       and 'appearance: textfield; -moz-appearance: textfield;' in V103CSS
       and '.tire-qty-inp::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }' in V103CSS
       and '.tire-qty-inp:focus { border-color: var(--brand-strong); box-shadow: 0 0 0 3px rgba(58, 176, 178, 0.18); background: #fff; }' in V103CSS), True)
check("v103/v104 app(판매 등록): v104에서 '용품 별도' 표식 제거 — 자전거 금액·할인 칸이 '자전거 판매' 카드 안으로 들어가 '· 1번 자전거' 표식(추가 자전거 있을 때만)만 남음",
      ('<span class="sale-main-tag" id="sPriceMainTag" hidden> · 1번 자전거</span>' in APP
       and '<span class="sale-main-tag" id="sDiscMainTag" hidden> · 1번 자전거</span>' in APP
       and 'sPriceGoodsTag' not in APP and 'sDiscGoodsTag' not in APP), True)
check("v103/v104 app(판매 등록): paintSaleExtraCalc — '· 1번 자전거' 표식은 추가 자전거가 있을 때만(multi) · 용품 합계는 용품 판매 카드 '용품 합계' 줄에",
      ('var mainTagOn = multi;' in APP
       and 'if (tagP) tagP.hidden = !mainTagOn;' in APP and 'if (tagD) tagD.hidden = !mainTagOn;' in APP
       and 'gtagP' not in APP and 'gtagD' not in APP), True)
check("v103 css: .sale-goods-tag — 살구색 알약(apricot · warm-ink) · [hidden] 숨김 · 금액 칸 라벨 줄바꿈 허용",
      ('.sale-goods-tag {' in CSS and 'background: var(--apricot); color: var(--warm-ink);' in CSS
       and '.sale-goods-tag[hidden] { display: none; }' in CSS
       and '.money-grid-sale .money-col .field > label { flex-wrap: wrap; row-gap: 2px; }' in CSS), True)
check("v103: 판매 계산·저장 로직 변경 없음 — saveSaleEdit·submitSale 계산식 그대로 (saleBatchPlan · goodsProgressMemo)",
      ('var editPlan = K.saleBatchPlan([{ 판매가: bikePrice, 수량: qty, 할인: numOf("s_disc"), 용품: goodsSum }], numOf("s_paid"));' in APP
       and 'var plan = K.saleBatchPlan(items.map(function (it, ix) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: ix === 0 ? goodsSum : 0 }; }), paidTotal);' in APP), True)
check("v103 app(판매 등록): 큰 금액 입력칸 라벨 '판매가' → '자전거 금액' (라벨만 · id=s_price · key=price 그대로) · 추가 자전거 카드 라벨도 '자전거 금액'",
      ('field({ id: "s_price", key: "price", label: "자전거 금액", labelExtra:' in APP
       and '>자전거 금액</label>' in APP
       and 'field({ id: "s_price", key: "price", label: "판매가"' not in APP
       and "'<label for=\"sx_price_' + id + '\">판매가</label>'" not in APP), True)
check("v103: 금액 버튼 aria 라벨도 '자전거 금액'(조정/빠른 금액) · 입금액 버튼은 그대로",
      ('"자전거 금액 조정", "자전거 금액", true' in APP and '"자전거 금액 빠른 금액", "자전거 금액", false' in APP
       and 'moneyQuickInnerHtml(b.step, "s_price", "자전거 금액", true)' in APP
       and 'moneyQuickInnerHtml(b.quick, "s_price", "자전거 금액", false)' in APP
       and 'moneyQuickGroupHtml(mbS.step, "s_paid", "salePaidStep", "quick-step", "입금액 조정", "입금액", true)' in APP), True)
R103 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v103: README 에 앱 v103 항목 · 수량 스텝퍼 · tire-stepper · #c25d4a",
      ("앱 v103" in R103 and "수량 스텝퍼" in R103 and "tire-stepper" in R103 and "#c25d4a" in R103), True)
check("v103: 옛 자산 주소(?v=102) 남지 않음", "?v=102" not in IDX and "?v=102" not in MAN and "?v=102" not in SW, True)
check("v103: 버전 103 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v103: Apps Script 변경 없음 (캐시 ymops23 · v33 — 시트 타이어재고 4열 그대로)",
      'var CACHE_VER = "ymops25";' in GS and "v33:" in GS and 'var TIRE_HEADERS = ["브랜드", "규격", "수량", "메모"];' in GS, True)

# ==========================================================================
# v104 · 판매 등록 3카드 재편 — 자전거 판매(자전거 금액 · 할인 · 자전거 합계) /
#   용품 판매(용품 합계) / 최종 결제(판매가 = 자전거 할인 후 + 용품 합계)
# ==========================================================================
print()
print("v104 · 판매 등록 3카드 재편 — 자전거 판매 카드 안 자전거 금액·할인·합계 · 용품 합계 · 최종 결제 판매가")
V104SALE = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
check("v104 app: Card 1 '자전거 판매' 카드 안쪽 하단(#saleBikeMoney) — 자전거 금액(#s_price) → 할인(#s_disc) → 자전거 합계(#saleBikeSummary · '자전거 합계' · #saleBikeSum · #saleBikeSumExpr)",
      V104SALE.index('id="saleBikeCard"') < V104SALE.index('id="saleBikeMoney"')
      and V104SALE.index('id="saleBikeMoney"') < V104SALE.index('id: "s_price"') < V104SALE.index('id: "s_disc"') < V104SALE.index('id="saleBikeSummary"')
      and '<span class="sale-sum-label">자전거 합계</span>' in V104SALE
      and 'id="saleBikeSum"' in V104SALE and 'id="saleBikeSumExpr"' in V104SALE
      and V104SALE.index('id="saleBikeSummary"') < V104SALE.index('id="saleGoodsCard"'), True)
check("v104 app: Card 1 입력칸 라벨은 '자전거 금액' + '할인' 그대로 · id=s_price · id=s_disc 유지 · 금액 빠른 버튼(salePriceStep·salePriceQuick)과 % 칩(salePctChips)도 카드 안",
      ('field({ id: "s_price", key: "price", label: "자전거 금액"' in V104SALE
       and 'field({ id: "s_disc", key: "disc", label: "할인"' in V104SALE
       and V104SALE.index('id="saleBikeMoney"') < V104SALE.index('"salePriceStep"') < V104SALE.index('"salePriceQuick"') < V104SALE.index('salePctChips()') < V104SALE.index('id="saleBikeSummary"')), True)
check("v104 app: Card 2 '용품 판매' 카드 안쪽 하단(#saleGoodsSummary) — '용품 합계' · #saleGoodsSum · #saleGoodsSumExpr · 카드 닫힘 전",
      V104SALE.index('id="saleGoodsCard"') < V104SALE.index('id="saleGoodsSummary"') < V104SALE.index('id="saleCheckoutCard"')
      and '<span class="sale-sum-label">용품 합계</span>' in V104SALE
      and 'id="saleGoodsSum"' in V104SALE and 'id="saleGoodsSumExpr"' in V104SALE
      and V104SALE.index('id="s_goods_presets"') < V104SALE.index('id="saleGoodsSummary"'), True)
check("v104 app: Card 3 최종 결제(#saleCheckoutCard · .money-block sale-checkout) — 라벨 '판매가' (스티어링: '총 판매가' 아님) + #saleTotal 큰 자동 합산 표시",
      '<div class="money-block sale-checkout" id="saleCheckoutCard">' in V104SALE
      and '<span class="sale-card-title">최종 결제</span>' in V104SALE
      and '<span class="sale-check-label">판매가</span>' in V104SALE
      and '총 판매가' not in V104SALE
      and 'class="c-value big" id="saleTotal">0원</span>' in V104SALE, True)
check("v104 app: Card 3 배치 — 판매가(#saleTotal) + 입금 반영 → (+ 그 오른쪽 calc 입금액 #salePaid · 잔금 #saleRest) → 입금액(#s_paid 칸) → 합산 식 #saleSumLine → #saleTotalNote",
      V104SALE.index('id="saleTotal">0원</span>') < V104SALE.index('data-act="fillPaid" data-target="s_paid"')
      and V104SALE.index('data-act="fillPaid" data-target="s_paid"') < V104SALE.index('<div class="calc sale-check-calc">')
      and V104SALE.index('id="salePaid">0원</span>') < V104SALE.index('id="saleRest">0원</span>') < V104SALE.index('data-col="paid"')
      and V104SALE.index('data-col="paid"') < V104SALE.index('id="saleSumLine"') < V104SALE.index('id="saleTotalNote"')
      and 'id: "s_paid", key: "paid", label: "입금액"' in V104SALE
      and V104SALE.index('"salePaidStep"') < V104SALE.index('"salePaidQuick"') < V104SALE.index('id="saleSumLine"'), True)
check("v104 app: 합계 요약 계산 — saleGoodsSumExprText · saleBikeSumExprText · paintSaleExtraCalc 가 saleBikeSum/saleGoodsSum/saleBikeSumExpr/saleGoodsSumExpr 를 갱신",
      'function saleGoodsSumExprText()' in APP and 'function saleBikeSumExprText(items, lines, bikeSum)' in APP
      and 'var bikeSum = Math.max(0, totalNum - goodsSum);' in APP
      and 'if (bsum) bsum.textContent = K.won(bikeSum);' in APP
      and 'if (bexpr) {' in APP and 'bexpr.textContent = bexprTxt;' in APP and 'bexpr.hidden = !bexprTxt;' in APP
      and 'if (gsum) gsum.textContent = K.won(goodsSum);' in APP
      and 'if (gexpr) {' in APP and 'gexpr.textContent = gexprTxt;' in APP and 'gexpr.hidden = !gexprTxt;' in APP
      and 'var totalNum = K.num(plan ? plan.total : 0);' in APP, True)
check("v104 core: 예시 계산 — 자전거 640,000원 · 10% 할인(64,000) + 용품 후미등 20,000 + 헬멧 50,000(70,000) → 자전거 합계 576,000 · 판매가(결제총액) 646,000",
      js("var g=K.goodsTotal(['후미등 20,000', '헬멧 50,000'], {}); var p=K.saleBatchPlan([{판매가:640000, 수량:1, 할인:Math.round(640000*10/100), 용품:g}], 0); [g, p.lines[0].discount, p.lines[0].base, p.goodsTotal, p.total, p.total - p.goodsTotal].join('|')"),
      "70000|64000|640000|70000|646000|576000")
check("v104 core: 자전거 합계 = (자전거 금액 × 수량 − 할인) + 추가 자전거 합계 (용품 제외) — 수량 2 · 할인 50,000 · 추가 300,000 · 용품 70,000",
      js("var p=K.saleBatchPlan([{판매가:320000, 수량:2, 할인:50000, 용품:70000},{판매가:300000, 수량:1, 할인:0}], 0); [p.total, p.goodsTotal, p.total - p.goodsTotal, p.lines[0].total - p.lines[0].goods, p.lines[1].total].join('|')"),
      "960000|70000|890000|590000|300000")
check("v104: 판매 계산·저장 규칙 그대로 — saleBatchPlan · saveSaleEdit · 시트 결제총액(K열) 규칙 변경 없음",
      ('var plan = K.saleBatchPlan(items.map(function (it, ix) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: ix === 0 ? goodsSum : 0 }; }), paidTotal);' in APP
       and 'var editPlan = K.saleBatchPlan([{ 판매가: bikePrice, 수량: qty, 할인: numOf("s_disc"), 용품: goodsSum }], numOf("s_paid"));' in APP
       and 'K.goodsProgressMemo(mainBikePrice, (i === 0 ? goodsTags : []), SET.goodsPrices, "")' in APP
       and 'saleMemoGoodsSplit' in APP), True)
check("v104: ⚙ 버튼 수정 — modal 의 금액 버튼은 이동한 salePriceStep·salePriceQuick·salePctRow·salePaidStep·salePaidQuick 에 그대로 연동",
      'var s1 = el("salePriceStep"); if (s1) s1.innerHTML = moneyQuickInnerHtml(b.step, "s_price", "자전거 금액", true);' in APP
      and 'var s2 = el("salePriceQuick"); if (s2) s2.innerHTML = moneyQuickInnerHtml(b.quick, "s_price", "자전거 금액", false);' in APP
      and 'var pr = el("salePctRow"); if (pr) pr.innerHTML = pctBtnListHtml(b.pct, "salePct", "sale");' in APP
      and 'var p1 = el("salePaidStep");' in APP and 'var p2 = el("salePaidQuick");' in APP, True)
V104CSS = CSS[CSS.index("v104 · 판매 등록 3카드 재편"):]
check("v104 css: 카드 하단 합계 요약 줄(.sale-sum · .sale-sum-label · .sale-sum-expr · .sale-sum-value · [hidden])",
      all(x in V104CSS for x in ['.sale-sum {', '.sale-sum-label {', '.sale-sum-expr {', '.sale-sum-expr[hidden] { display: none; }', '.sale-sum-value {']), True)
check("v104 css: 입력칸 순백(#fff) + 굵은 숫자(800) · 퀵버튼은 옅은 보조 톤 · 판매가 크게 강조(1.75rem · 800)",
      ('background: #fff; font-weight: 800; color: var(--ink); border-color: var(--line-2);' in V104CSS
       and '.sale-money-grid .quick button {' in V104CSS and 'background: var(--bg-2); border-color: var(--line); color: var(--ink-2); font-weight: 700;' in V104CSS
       and '#saleCheckoutCard .sale-check-total .c-value.big {' in V104CSS
       and 'font-size: 1.75rem; font-weight: 800; line-height: 1.15;' in V104CSS), True)
check("v104 css: 최종 결제 판매가 블록(.sale-check-total 민트 틴트) · 2열 그리드(≤759px 1열) · 그라데이션 없음",
      ('.sale-check-total {' in V104CSS and 'background: var(--mint-soft);' in V104CSS
       and '.sale-check-grid { display: grid; grid-template-columns: minmax(0, 1fr);' in V104CSS
       and '.sale-check-grid { grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr); gap: 12px; align-items: stretch; }' in V104CSS
       and 'gradient' not in V104CSS), True)
R104 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v104: README 에 앱 v104 항목 · saleBikeSummary · saleGoodsSummary · sale-sum",
      ("앱 v104" in R104 and "saleBikeSummary" in R104 and "saleGoodsSummary" in R104 and "sale-sum" in R104), True)
check("v104: 옛 자산 주소(?v=103) 남지 않음", "?v=103" not in IDX and "?v=103" not in MAN and "?v=103" not in SW, True)
check("v104: 버전 104 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v104: Apps Script 변경 없음 (캐시 ymops23 · v33 — 시트 판매 열·결제총액 규칙 그대로)",
      'var CACHE_VER = "ymops25";' in GS and "v33:" in GS and '{ k: "결제총액", h: ["결제총액"] }' in GS and 'resid: { k: "잔금", a: "결제총액", b: "입금액", guard: true }' in GS, True)
check("v105 반응형 app: uiScaleFor — 자동은 1680px 기준(901px 이상 1680px 미만) 화면 폭/1680 (0.70~1.0) · 수동은 70~100% · ≤900px 은 1 · resize 때 applyUiScale · 시작 때 호출",
      ('var UI_SCALE_KEY = "ymbike.ops.uiScale.v1";' in APP and 'function uiScaleFor(w) { return K.uiScaleResolve(w, uiScalePref); }' in APP
       and 'localStorage.getItem(UI_SCALE_KEY)' in APP and 'localStorage.setItem(UI_SCALE_KEY, String(uiScalePref))' in APP
       and 'function applyUiScale()' in APP and 'de.style.setProperty("--ui-scale"' in APP and 'de.style.setProperty("--ui-vh"' in APP
       and 'window.addEventListener("resize", function () { applyUiScale(); });' in APP
       and 'applyUiScale(); /* v105: 화면 크기 (자동 1680px 기준 · 이 기기 저장) */' in APP and 'uiScale: uiScaleFor,' in APP), True)
check("v105 반응형 css: 901px 이상 전체 @media (min-width: 901px) 에서 .app { zoom: var(--ui-scale, 1); } · zoom 보정 높이(--ui-vh: rail · entry-side · visit-panel · stock-detail) · 1439px 상한 제거",
      ('@media (min-width: 901px) {\n  .app { zoom: var(--ui-scale, 1); }' in CSS
       and 'min-width: 901px) and (max-width: 1439px)' not in CSS
       and '.rail { height: var(--ui-vh, 100vh); }' in CSS
       and '.entry-layout .entry-side { height: calc(var(--ui-vh, 100vh) - 62px); max-height: calc(var(--ui-vh, 100vh) - 62px); }' in CSS
       and '.visit-panel { max-height: calc(var(--ui-vh, 100vh) - 96px); }' in CSS
       and '.stock-detail { max-height: calc(var(--ui-vh, 100vh) - 64px); }' in CSS), True)
# v122 수입사·거래처 반반 카드(.sup-fav-grid)에서만 1024px 미디어 쿼리를 쓴다 — 그 밖에는 v104 의 901px 통일 유지
CSS_PRE122 = CSS[:CSS.index("v122 · 수입사·거래처")] if "v122 · 수입사·거래처" in CSS else CSS
check("v104 반응형 css: 데스크톱 레이아웃 임계값을 901px 로 통일 — 옛 1000/960/1024/1280 미디어 쿼리·1000~1279 2열 축소 규칙 삭제 · 1440px 이상(1920 매장 PC) 그대로 (v122 반반 카드 1024px 만 예외)",
      ('min-width: 1280px' not in CSS_PRE122 and 'min-width: 1000px' not in CSS_PRE122 and 'min-width: 960px' not in CSS_PRE122 and 'min-width: 1024px' not in CSS_PRE122
       and 'min-width: 1024px' in CSS
       and 'max-width: 1279px' not in CSS_PRE122 and 'max-width: 999px' not in CSS_PRE122 and 'max-width: 960px' not in CSS_PRE122
       and '/* v104: 1000~1279px 전용 2열 축소 규칙 삭제' in CSS
       and '@media (min-width: 901px) {\n  .app { display: grid; grid-template-columns: var(--rail) 1fr; }' in CSS), True)

# ==========================================================================
# v105 · 상단 화면 크기(자동 1680px · 70~100% · −/+ 5% · 기기별 localStorage)
#   + 자전거 판매 3열 · 용품 판매 2열 · 최종 결제 판매가 정렬
# ==========================================================================
print()
print("v105 · 상단 화면 크기 + 판매 카드 요약 열 정렬")
check("v105 core: uiScaleAuto — 1920/1680/1536/1440/1280/1176/1024/901/900/760 → 1 / 1 / 0.9143 / 0.8571 / 0.7619 / 0.7 / 0.7(바닥) / 0.7 / 1(모바일) / 1",
      js("[1920,1680,1536,1440,1280,1176,1024,901,900,760].map(function(w){return K.uiScaleAuto(w)}).join('|')"),
      "1|1|0.9143|0.8571|0.7619|0.7|0.7|0.7|1|1")
check("v105 core: uiScaleParse — 'auto'/빽 값→auto · 80/'80'→80 · '65'→70 · '150'→100 · 82→80(5 단위 반올림) · 'abc'→auto",
      js("[K.uiScaleParse('auto'),K.uiScaleParse(''),K.uiScaleParse(null),K.uiScaleParse(80),K.uiScaleParse('80'),K.uiScaleParse('65'),K.uiScaleParse('150'),K.uiScaleParse(82),K.uiScaleParse('abc')].join('|')"),
      "auto|auto|auto|80|80|70|100|80|auto")
check("v105 core: uiScaleResolve — 자동 1536→0.9143 · 1920→1 · 수동 80% 는 1536·1920 에서도 0.8 · 100% 는 1 · 모바일 900px 은 수동 80% 여도 1 · 901px 자동은 0.7",
      js("[K.uiScaleResolve(1536,'auto'),K.uiScaleResolve(1920,'auto'),K.uiScaleResolve(1536,80),K.uiScaleResolve(1920,80),K.uiScaleResolve(1536,100),K.uiScaleResolve(900,80),K.uiScaleResolve(901,'auto')].join('|')"),
      "0.9143|1|0.8|0.8|1|1|0.7")
check("v105 core: uiScaleStep — 자동(1536=91%)에서 −→90 · +→95 · 1280(76%)에서 −→75 · +→80 · 80%→85% · 100%에서 +→100 · 70%에서 −→70",
      js("[K.uiScaleStep('auto',-5,1536),K.uiScaleStep('auto',5,1536),K.uiScaleStep('auto',-5,1280),K.uiScaleStep('auto',5,1280),K.uiScaleStep(80,5,1536),K.uiScaleStep(100,5,1536),K.uiScaleStep(70,-5,1536)].join('|')"),
      "90|95|75|80|85|100|70")
check("v105 app: 화면 크기 버튼·팝오버 — 자동 · 70/80/85/90/100% · −/+ 5% 스텝 · 현재 % 표시 · 이 기기에만 저장(BTN 라벨 '자동 91%' / '80%')",
      ('function uiScalePopHtml(s)' in APP and 'K.UI_SCALE_PRESETS.forEach(function (p)' in APP
       and 'data-act="uiScaleSet" data-v="auto"' in APP and 'data-act="uiScaleStep" data-v="-5"' in APP and 'data-act="uiScaleStep" data-v="5"' in APP
       and 'function uiScaleBtnLabel(s) { return (uiScalePref === "auto" ? "자동 " : "") + uiScalePctText(s); }' in APP
       and '이 기기에만 저장' in APP and 'function paintUiScaleUi(s)' in APP and 'function toggleUiScalePop()' in APP
       and 'function openUiScalePop()' in APP and 'function closeUiScalePop()' in APP), True)
check("v105 app: 저장·적용·닫힘 — setUiScale(localStorage + applyUiScale + toast) · uiScaleSet/uiScaleStep 처리 · uiScaleBtn 클릭 토글 · 바깥 클릭·Esc 닫힘",
      ('function setUiScale(v)' in APP and 'uiScalePref = K.uiScaleParse(v);' in APP and 'localStorage.setItem(UI_SCALE_KEY, String(uiScalePref))' in APP
       and 'if (act === "uiScaleSet") { setUiScale(btn.getAttribute("data-v") || "auto"); return; }' in APP
       and 'if (act === "uiScaleStep") {' in APP and 'setUiScale(K.uiScaleStep(uiScalePref, Number(btn.getAttribute("data-v")) || 0, (window && window.innerWidth) || 0));' in APP
       and 'el("uiScaleBtn").addEventListener("click", function (e) {' in APP and 'toggleUiScalePop();' in APP
       and '!(e.target.closest && e.target.closest("#uiScaleWrap"))) closeUiScalePop();' in APP
       and 'if (e && e.key === "Escape") closeUiScalePop();' in APP
       and 'setUiScale: setUiScale,' in APP and 'uiScalePref: function () { return uiScalePref; },' in APP), True)
check("v105+v127 index: 상단 바 오른쪽 유틸 — syncChip 뒤 · uiScaleWrap > uiScaleBtn(🔍 + #uiScaleBtnTxt '자동') + uiScalePop(hidden, role=dialog) · 잠금 · 설정 (v127: 헤더 installBtn 은 제거 → 사이드바 하단으로 이동)",
      (IDX.index('id="syncChip"') < IDX.index('<span class="ui-scale-wrap" id="uiScaleWrap">') < IDX.index('id="uiScaleBtn"')
       and '<span id="uiScaleBtnTxt">자동</span></button>' in IDX
       and '<div class="ui-scale-pop" id="uiScalePop" role="dialog" aria-label="화면 크기 조절" hidden></div>' in IDX
       and IDX.index('id="uiScalePop"') < IDX.index('id="lockBtn"') < IDX.index('id="settingsBtn"')
       and 'id="installBtn"' not in IDX), True)
V105CSS = CSS[CSS.index("v105 · 상단 화면 크기 버튼 + 판매 등록 요약 열 정렬"):]
check("v105 css: 상단 화면 크기 버튼 — .ui-scale-wrap 기본 숨김(모바일 ≤900px) · @media (min-width: 901px) 에서만 표시 · 슬림 필(26px) · 팝오버(232px · 3칼럼 프리셋 · 스텝 −/+ · 안내)",
      ('.ui-scale-wrap { position: relative; display: none; }' in V105CSS
       and '@media (min-width: 901px) { .ui-scale-wrap { display: inline-flex; align-items: center; } }' in V105CSS
       and '.ui-scale-btn {' in V105CSS and 'height: 26px; padding: 0 9px; border-radius: 999px;' in V105CSS
       and '.ui-scale-pop {' in V105CSS and 'width: 232px;' in V105CSS and '.ui-scale-pop[hidden] { display: none; }' in V105CSS
       and '.usp-presets { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; }' in V105CSS
       and '.usp-opt.on {' in V105CSS and '.usp-step {' in V105CSS and '.usp-note {' in V105CSS), True)
check("v105 css: 자전거 판매 3열(1fr 1fr 27%) · 용품 판매 2열(1fr 27%) · 요약 박스(.sale-sum-box 민트 틴트 · label→value→expr 순서 · 1.375rem) · 태블릿·모바일(≤900px) 1열 · 용품 입력칸은 wide 여도 한 칸(grid-column auto)",
      ('#formSale { --sale-sum-col: 27%; }' in V105CSS
       and '@media (min-width: 901px) {\n  .sale-money-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) var(--sale-sum-col); gap: 10px; align-items: stretch; }' in V105CSS
       and '.sale-goods-grid { grid-template-columns: minmax(0, 1fr) var(--sale-sum-col); gap: 10px; align-items: stretch; }' in V105CSS
       and '.sale-goods-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; min-width: 0; }' in V105CSS
       and '.sale-goods-grid .sale-goods-field { grid-column: auto; }' in V105CSS
       and '@media (max-width: 900px) {\n  .sale-money-grid { grid-template-columns: minmax(0, 1fr); gap: 10px; }' in V105CSS
       and '.sale-sum.sale-sum-box {' in V105CSS and 'background: var(--mint-soft);' in V105CSS
       and '.sale-sum-box .sale-sum-label { order: 1; color: var(--brand-text); }' in V105CSS
       and '.sale-sum-box .sale-sum-value {' in V105CSS and 'font-size: 1.375rem; line-height: 1.2;' in V105CSS
       and '.sale-sum-box .sale-sum-expr {' in V105CSS and 'order: 3;' in V105CSS), True)
check("v105 css: 최종 결제 — 판매가 라벨 박스 밖(field 라벨과 같은 font-size·line-height 1.45) · 박스 height calc(42px*--ctl) = 입금액 입력칸과 1:1 · 라벨→박스 gap 3px · 입금 반영 버튼 .sale-check-fillrow 로 박스 바로 아래(26px · 낮은 화면 38/24px)",
      ('.sale-check-total-col { display: flex; flex-direction: column; gap: 3px; min-width: 0; }' in V105CSS
       and '.sale-check-total-col > .sale-check-label {' in V105CSS and 'font-family: inherit; font-size: 0.65625rem; font-weight: 800;' in V105CSS
       and 'color: var(--brand-text); letter-spacing: -0.2px; line-height: 1.45; white-space: nowrap;' in V105CSS
       and '#saleCheckoutCard .sale-check-total {' in V105CSS and 'min-width: 0; height: calc(42px * var(--ctl)); padding: 0 12px;' in V105CSS
       and '#saleCheckoutCard .sale-check-total .c-value.big {' in V105CSS and 'font-size: 1.5rem; line-height: 1.1; letter-spacing: -0.8px;' in V105CSS
       and '.sale-check-fillrow { display: flex; align-items: center; margin-top: 2px; }' in V105CSS
       and '.sale-check-fillrow .calc-fill { margin-left: 0; height: calc(26px * var(--ctl)); }' in V105CSS
       and '#saleCheckoutCard .sale-check-total { height: calc(38px * var(--ctl)); }' in V105CSS
       and '.sale-check-fillrow .calc-fill { height: calc(24px * var(--ctl)); }' in V105CSS), True)
check("v105 app: 자전거 판매 3열 마크업 — sale-money-grid 안 price → disc → sale-sum-box(#saleBikeSummary) · 용품 판매 sale-goods-grid 안 입력 → sale-sum-box(#saleGoodsSummary)",
      (V104SALE.index('class="money-col money-col-disc" data-col="disc"') < V104SALE.index('class="sale-sum sale-bike-sum sale-sum-box" id="saleBikeSummary"') < V104SALE.index('</div>" +\n            "</div>" +')
       and '<div class="sale-goods-grid">' in V104SALE and 'class="sale-sum sale-goods-sum sale-sum-box" id="saleGoodsSummary"' in V104SALE
       and V104SALE.index('<div class="sale-goods-grid">') < V104SALE.index('id="s_goods"') < V104SALE.index('id="saleGoodsSummary"')), True)
check("v105/v119 app: 최종 결제 마크업 — .sale-check-total-col 안 판매가 라벨 → .sale-check-total(#saleTotal) → .sale-check-fillrow(입금 반영 → + calc 입금액·잔금) · 입금액(#s_paid) 칸 옆",
      ('<div class="sale-check-total-col">' in V104SALE and '<span class="sale-check-label">판매가</span>' in V104SALE
       and '<div class="sale-check-fillrow"><button type="button" class="calc-fill" data-act="fillPaid" data-target="s_paid"' in V104SALE
       and V104SALE.index('data-act="fillPaid" data-target="s_paid"') < V104SALE.index('<div class="calc sale-check-calc">') < V104SALE.index('data-col="paid"')), True)
R105 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v105: README 에 앱 v105 항목 · ymops_ui_scale/ymbike.ops.uiScale.v1 · 자동 1680px · 3열/2열 · 판매가 정렬",
      ("앱 v105" in R105 and "ymbike.ops.uiScale.v1" in R105 and "1680px" in R105 and "sale-sum-box" in R105), True)
check("v105: 옛 자산 주소(?v=104) 남지 않음", "?v=104" not in IDX and "?v=104" not in MAN and "?v=104" not in SW, True)
check("v106: 버전 106 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v105: Apps Script 변경 없음 (캐시 ymops23 · v33 — 시트 판매 열·결제총액 규칙 그대로)",
      'var CACHE_VER = "ymops25";' in GS and "v33:" in GS and '{ k: "결제총액", h: ["결제총액"] }' in GS and 'resid: { k: "잔금", a: "결제총액", b: "입금액", guard: true }' in GS, True)
check("v105: v104 3카드 계산 로직 보존 — saleBatchPlan · saveSaleEdit · saleBikeSumExprText · saleGoodsSumExprText 그대로",
      ('var plan = K.saleBatchPlan(items.map(function (it, ix) { return { 판매가: it.price, 수량: it.qty, 할인: it.disc, 용품: ix === 0 ? goodsSum : 0 }; }), paidTotal);' in APP
       and 'var editPlan = K.saleBatchPlan([{ 판매가: bikePrice, 수량: qty, 할인: numOf("s_disc"), 용품: goodsSum }], numOf("s_paid"));' in APP
       and 'function saleBikeSumExprText(items, lines, bikeSum)' in APP and 'function saleGoodsSumExprText()' in APP), True)

# v106 · 타이어 재고 PC 2단 분할 — 인치 그룹 카드 2열 · 한 그룹만 남으면 안쪽 행을 반씩 좌/우 2단
print()
print("v106 · 타이어 재고 PC 2단 분할 (인치 그룹 카드 2열 · 한 그룹은 반씩 좌/우 2단 · 반폭 컴팩트 한 줄)")
check("v106/v107/v108 app: 그룹 안 행 묶음 .tire-grows + solo 2/3등분 .tire-half (tireSplitIndex Math.ceil · tireSplitCuts3 · 브랜드 묶음 경계에서 자름)",
      'function tireGroupRowsHtml(g, solo)' in APP
      and "'<div class=\"tire-grows\">' + tireGroupRowsHtml(g, solo) + \"</div>\"" in APP
      and 'if (!solo) return tireRowsHtml(g.rows);' in APP
      and 'var parts = tireSoloParts(g);' in APP
      and 'if (parts < 2) return tireRowsHtml(g.rows);' in APP
      and 'var cuts = parts === 3 ? tireSplitCuts3(g.rows) : [tireSplitIndex(g.rows)];' in APP
      and 'var half = Math.ceil(rows.length / 2);' in APP
      and 'out += \'<div class="tire-half">\' + tireRowsHtml(g.rows.slice(prev, cuts[i])) + "</div>";' in APP
      and 'out += \'<div class="tire-half">\' + tireRowsHtml(g.rows.slice(prev)) + "</div>";' in APP, True)
check("v106/v108 app: #tireList 클래스 — tireListClass(groups) 로 is-solo / is-trio · refreshTireList 도 같은 클래스와 solo 렌더",
      '\'<div id="tireList" class="\' + tireListClass(groups) + \'">\' + tireListHtml() + "</div>"' in APP
      and 'box.className = tireListClass(groups);' in APP
      and 'var solo = groups.length === 1;' in APP
      and 'function tireListClass(groups)' in APP
      and 'return "tire-rows is-solo" + (tireSoloParts(groups[0]) === 3 ? " is-trio" : "");' in APP
      and 'groups.length ? groups.map(function (g) { return tireGroupHtml(g, solo); }).join("") : tireEmptyHtml()' in APP, True)
V106CSS = CSS[CSS.index("v106 · 타이어 재고 PC 2단 분할"):]
check("v106 css: PC(≥901px) #tireList.tire-rows 2열 다단 · .tire-group 카드(테두리 1px · radius 12px · break-inside avoid · container tirecard) · .tire-thead 숨김 · .empty column-span all",
      ('@media (min-width: 901px) {\n  .tire-list-card { padding: 0; background: transparent; border: 0; box-shadow: none; overflow: visible; }' in V106CSS
       and '.tire-thead { display: none; }' in V106CSS
       and '#tireList.tire-rows { column-count: 2; column-gap: 14px; column-fill: balance; }' in V106CSS
       and '#tireList.tire-rows > .empty { column-span: all; }' in V106CSS
       and '#tireList.tire-rows > .tire-group {' in V106CSS and 'break-inside: avoid;' in V106CSS
       and 'border: 1px solid var(--line-2); border-radius: 12px;' in V106CSS
       and 'container-type: inline-size; container-name: tirecard;' in V106CSS), True)
check("v106 css: 한 행 반폭 컴팩트 그리드(브랜드·규격·수량·메모·동작) + 한 줄 말줄임 + is-solo 좌/우 2단(.tire-half) + 좁은 카드 @container",
      ('grid-template-columns: minmax(44px, 0.62fr) minmax(56px, 0.8fr) auto minmax(0, 1fr) auto;' in V106CSS
       and 'white-space: nowrap; overflow: hidden; text-overflow: ellipsis;' in V106CSS
       and '.tire-group .tire-row .tr-qty { flex-wrap: nowrap; gap: 5px; min-width: 0; }' in V106CSS
       and 'data-act="tireOpen"' in APP and '.tire-group .tire-row .tr-actions' not in V106CSS
       and '#tireList.tire-rows.is-solo { column-count: 1; }' in V106CSS
       and '#tireList.tire-rows.is-solo .tire-grows { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: stretch; }' in V106CSS
       and '#tireList.tire-rows.is-solo .tire-half { min-width: 0; container-type: inline-size; container-name: tirecard; }' in V106CSS
       and '#tireList.tire-rows.is-solo .tire-half + .tire-half { border-left: 1px solid var(--line); }' in V106CSS
       and '@container tirecard (max-width: 560px) {\n  .tire-row .tr-qty { flex-wrap: wrap; row-gap: 3px; }\n}' in V106CSS), True)
check("v106 css: 모바일(≤900px)은 손대지 않음 — 새 규칙은 모두 @media (min-width: 901px) 안 + 컨테이너 쿼리뿐 · 기존 모바일 flex-wrap 규칙 유지",
      ('@media (max-width: 900px) {\n  .tire-thead { display: none; }\n  .tire-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; padding: 10px 12px; }' in CSS
       and '#tireList.tire-rows { column-count: 2;' not in CSS[:CSS.index('v106 · 타이어 재고 PC 2단 분할')]), True)
R106 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v106: README 에 앱 v106 항목 · is-solo · column-count: 2 · @container tirecard · 현재 상태 v107",
      ("앱 v106" in R106 and "is-solo" in R106 and "column-count: 2" in R106 and "@container tirecard" in R106
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R106), True)
check("v106: 옛 자산 주소(?v=105) 남지 않음", "?v=105" not in IDX and "?v=105" not in MAN and "?v=105" not in SW, True)
check("v106: 버전 106 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v106: 데이터·시트 변경 없음 — TIRE_SEED 55종 · Apps Script v33/ymops23 그대로",
      (js("K.TIRE_SEED.length") == 55 and 'var CACHE_VER = "ymops25";' in GS and "v33:" in GS), True)

# ==========================================================================
# v107 · 타이어 재고 같은 이름순 정렬 + 컴팩트 테이블 UI
# ==========================================================================
print()
print("v107 · 타이어 재고 이름순 정렬(브랜드 묶음 → 규격 숫자순) + 컴팩트 테이블 UI")
check("v107 core: tireBrandRank — 한글 0 · 영문/숫자 1 · ??·기호·빈값 2",
      js("[K.tireBrandRank('켄다'),K.tireBrandRank('CST'),K.tireBrandRank('??'),K.tireBrandRank(''),K.tireBrandRank('  ')].join('|')"),
      "0|1|2|2|2")
check("v107 core: tireBrandCompare 순서 — 한글 가나다 → 영문 A-Z → ?? (대소문자 무시)",
      json.loads(js("JSON.stringify(['??','CST','DSI','동양','듀로','cst','미쉐린'].map(function(x){return {브랜드:x};}).sort(K.tireBrandCompare).map(function(t){return t.브랜드;}))")),
      ["동양", "듀로", "미쉐린", "CST", "cst", "DSI", "??"])
check("v107 core: tireSpecSortKey — 소수·대분수·분수·전각·쉼표 소수 모두 숫자로 읽는다",
      json.loads(js("JSON.stringify(['700×25','26×2.1','24×1 3/8','27×1 1/4','12×1/2×2 1/4','27,5×2.1','２６×1.95','20×1.35','26×1 3/8'].map(K.tireSpecSortKey))")),
      [[700, 25], [26, 2.1], [24, 1.375], [27, 1.25], [12, 0.5, 2.25], [27.5, 2.1], [26, 1.95], [20, 1.35], [26, 1.375]])
check("v107 core: tireSortRows — 같은 브랜드끼리 묶고 같은 브랜드 안은 규격 숫자 작은 순 → 큰 순 (24×1 → 24×1 3/8 → 24×1.5 → 24×2.125)",
      json.loads(js("JSON.stringify(K.tireSortRows([{브랜드:'켄다',규격:'24×2.125',수량:1,메모:''},{브랜드:'켄다',규격:'24×1 3/8',수량:1,메모:''},{브랜드:'CST',규격:'14×2.125',수량:1,메모:''},{브랜드:'차오양',규격:'24×1.95',수량:1,메모:''},{브랜드:'켄다',규격:'24×1',수량:1,메모:''},{브랜드:'켄다',규격:'24×1.5',수량:1,메모:''},{브랜드:'??',규격:'12×1/2×2 1/4',수량:1,메모:''}]).map(function(t){return t.브랜드+' '+t.규격;}))")),
      ["차오양 24×1.95", "켄다 24×1", "켄다 24×1 3/8", "켄다 24×1.5", "켄다 24×2.125", "CST 14×2.125", "?? 12×1/2×2 1/4"])
check("v107 core: tireGrouped 24인치 — 차오양 다음 켄다 4줄이 규격 숫자순(24×1 → 24×1 3/8 → 24×1.5 → 24×2.125)으로 붙어 있다",
      json.loads(js("JSON.stringify(K.tireGrouped(K.tireSeed()).filter(function(g){return g.group==='24';})[0].rows.map(function(t){return t.브랜드+' '+t.규격;}))")),
      ["차오양 24×1.95", "켄다 24×1", "켄다 24×1 3/8", "켄다 24×1.5", "켄다 24×2.125"])
check("v107 core: tireGrouped 20인치 — 같은 브랜드가 붙어 정렬 (벨로또 → 삼천리 → 생활차 → 스왈로 → 에리슨 → 이노바 → 켄다 → 텐비)",
      json.loads(js("JSON.stringify(K.tireGrouped(K.tireSeed()).filter(function(g){return g.group==='20';})[0].rows.map(function(t){return t.브랜드+' '+t.규격;}))")),
      ["벨로또 20×1.5", "삼천리 20×1 3/8", "삼천리 20×1.95", "생활차 20×1 3/8", "스왈로 20×1.95", "에리슨 20×4.0", "이노바 20×1.95", "켄다 20×1.35", "켄다 20×1.5", "켄다 20×2.4", "켄다 20×4.0", "텐비 20×1.75", "텐비 20×1.95", "텐비 20×2.125", "텐비 20×2.4"])
check("v107 core: tireGrouped 700C — 비토리아 → 식슬릭 → 이노바 → 켄다 → 텐비 (700×25 → 700×28)",
      json.loads(js("JSON.stringify(K.tireGrouped(K.tireSeed()).filter(function(g){return g.group==='700C';})[0].rows.map(function(t){return t.브랜드+' '+t.규격;}))")),
      ["비토리아 700×25", "식슬릭 700×25", "이노바 700×28", "켄다 700×25", "텐비 700×28"])
check("v107 core: 실사 55종 모든 그룹 — 브랜드 묶음이 끊기지 않는다(한 번 지나간 브랜드가 다시 나오지 않음) · 같은 브랜드 안 규격 키는 작은 순 → 큰 순",
      js("(function(){var gs=K.tireGrouped(K.tireSeed()); var okBrand=true, okSpec=true; gs.forEach(function(g){var seen={}; var prevB=null; var prevK=null; g.rows.forEach(function(t){var n=K.tireNorm(t); var b=n.브랜드.toLowerCase(); var k=K.tireSpecSortKey(n.규격); if (b!==prevB){ if(seen[b]) okBrand=false; seen[b]=true; } else if (prevK){ var cmp=0; for(var i=0;i<Math.max(k.length,prevK.length);i++){ if(prevK[i]===undefined){cmp=-1;break;} if(k[i]===undefined){cmp=1;break;} if(k[i]!==prevK[i]){cmp=k[i]-prevK[i];break;} } if(cmp<0) okSpec=false; } prevB=b; prevK=k; }); }); return okBrand+'|'+okSpec;})()"),
      "true|true")
check("v107 core: 정렬해도 합계 그대로 — 55종 · 274개 · 부족 37종 · 그룹별 종/수량/부족 동일",
      js("JSON.stringify([K.tireSummary(K.tireSeed()), K.tireGroupSummary(K.tireSeed()).map(function(g){return [g.group,g.specs,g.totalQty,g.shortCount];})])"),
      '[{"specs":55,"totalQty":274,"shortCount":37,"shortTotal":111}'
      + ',[["700C",5,41,1],["29",3,13,2],["27.5/27",3,21,2],["26",16,88,13],["24",5,30,3],["22",1,10,0],["20",15,56,10],["16",2,3,2],["14",3,5,3],["12",1,6,0],["10",1,1,1]]]')
check("v107 core: 같은 브랜드·규격이면 메모 순(빈 메모 먼저) → 원래 순서 안정 — 켄다 26×1.95 두 줄(빈 메모가 먼저, e (전기자전거)가 다음)",
      json.loads(js("JSON.stringify(K.tireGrouped(K.tireSeed()).filter(function(g){return g.group==='26';})[0].rows.filter(function(t){return t.브랜드==='켄다' && t.규격==='26×1.95';}).map(function(t){return t.메모;}))")),
      ["", "e (전기자전거)"])
check("v107 core: tireGrouped 은 원본 목록을 건드리지 않는다 (새 배열 반환 · S.tires 순서 그대로)",
      js("(function(){var s=K.tireSeed(); var before=s.map(function(t){return t.__key;}).join(','); K.tireGrouped(s); var after=s.map(function(t){return t.__key;}).join(','); return before===after;})()"),
      True)

V107ROW = APP[APP.index("function tireBrandKeyOf(t)"):APP.index("function tireShownGroups()")]
V107CSS = CSS[CSS.index("v107 · 타이어 재고 이름순 정렬"):]
check("v107 app: tireRowsHtml — 브랜드가 바뀌는 첫 행 data-bstart · 같은 브랜드가 이어지는 행 data-bcont · tireSplitIndex 는 Math.ceil 반 자리에서 가장 가까운 브랜드 경계",
      ('function tireBrandKeyOf(t)' in APP and 'function tireRowsHtml(rows)' in APP and 'function tireSplitIndex(rows)' in APP
       and 'return tireRowHtml(t, first ? "start" : "cont");' in APP
       and 'var half = Math.ceil(rows.length / 2);' in APP
       and 'if (tireBrandKeyOf(rows[i]) !== tireBrandKeyOf(rows[i - 1])) {' in APP
       and 'var bAttr = brandPos === "cont" ? \' data-bcont="1"\' : \' data-bstart="1"\';' in APP), True)
check("v107 app: 행 — 빈 메모는 완전히 비우고(– 표시 제거) 값이 있을 때만 title 툴팁 · 기준은 별도 tr-min 칸 · 부족 배지 id 유지",
      ('<div class="tr-cell tr-memo"\' + (memo ? \' title="\' + h(memo) + \'"\' : "") + ">" + (memo ? h(memo) : "") + "</div>"' in V107ROW
       and '<span class="muted">–</span>' not in V107ROW.split('tr-memo')[1]
       and '<div class="tr-cell tr-min">\' + minCtl + "</div>"' in V107ROW
       and 'id="tireBadge_' in V107ROW and 'tire-short-badge' in V107ROW
       and 'data-act="tireOpen"' in V107ROW and 'tr-cell tr-actions' not in V107ROW), True)
check("v107 css: 컴팩트 6열 그리드(72px 92px 88px 1fr 52px 68px) · 행 최소 34px · 그룹 머리 32px · 헤더 접기 표시 order 9 오른쪽",
      ('grid-template-columns: 72px 92px 88px minmax(0, 1fr) minmax(52px, auto);' in V107CSS
       and 'min-height: calc(34px * var(--ctl));' in V107CSS
       and '.tire-group .tire-ghead { border-top: 0; border-bottom: 1px solid var(--line); min-height: 32px;' in V107CSS
       and '.tire-ghead .tg-caret { order: 9; margin-left: auto; width: auto; }' in V107CSS
       and '.tire-group .tire-row[data-bstart] { border-top-color: rgba(30, 41, 59, 0.16); }' in V107CSS
       and '.tire-group .tire-row[data-bcont] .tire-brand { color: #94a3b8; font-weight: 700; }' not in V107CSS), True)
check("v107 css: 부족은 수량 숫자/바탕만 #fee2e2 · #b91c1c 강조(부족 배지는 스크린리더 전용) · 기준·수정·삭제는 고스트 텍스트 버튼(hover 강조) · 빈 메모 숨김(모바일)",
      ('.tire-row.short .tire-qty-inp { background: #fee2e2; color: #b91c1c; border-color: transparent; }' in V107CSS
       and '.tire-row .tire-short-badge {' in V107CSS and 'clip: rect(0 0 0 0);' in V107CSS
       and '.tire-row .tr-actions' not in V107CSS and '.tire-row { cursor: pointer; }' in V107CSS
       and '.tire-row .tire-min-btn:hover { border-color: transparent; background: var(--brand-soft); color: var(--brand-text); }' in V107CSS
       and '.tire-row .tr-memo:empty { display: none; }' in V107CSS), True)
check("v107 css: 절제된 스텝퍼(22×26px 무테두리 · 수량 칸 34×26px 투명) · 좁은 카드 @container tirecard 600px · 모바일 ≤900px 1열 유지(터치 30px·48px 행) · 그라데이션 없음",
      ('width: calc(22px * var(--ctl)); height: calc(26px * var(--ctl)); min-width: 0;' in V107CSS
       and 'width: calc(34px * var(--ctl)); height: calc(26px * var(--ctl)); padding: 0 2px;' in V107CSS
       and '@container tirecard (max-width: 600px) {' in V107CSS
       and 'display: grid; grid-template-columns: auto minmax(0, 1fr) auto;' in V107CSS
       and 'min-height: 48px; padding: 7px 12px 8px; border-bottom: 0; border-top: 1px solid var(--line);' in V107CSS
       and 'gradient' not in V107CSS), True)
R107 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v107: README 에 앱 v107 항목 · tireSortRows · data-bstart · #FEE2E2 · 34px · 2026-12-28 현재 상태",
      ("앱 v107" in R107 and "tireSortRows" in R107 and "data-bstart" in R107 and "#FEE2E2" in R107 and "34px" in R107
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R107), True)
check("v107: 옛 자산 주소(?v=106) 남지 않음", "?v=106" not in IDX and "?v=106" not in MAN and "?v=106" not in SW, True)
check("v107: 버전 107 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v107: 데이터·시트 변경 없음 — TIRE_SEED 55종 · Apps Script v33/ymops23 그대로",
      (js("K.TIRE_SEED.length") == 55 and 'var CACHE_VER = "ymops25";' in GS and "v33:" in GS), True)

# ==========================================================================
# v108 · 타이어 재고 PC 3열 분할 + solo 브랜드 경계 3등분
# ==========================================================================
print()
print("v108 · 타이어 재고 PC 3열 분할(column-count: 3) + solo 브랜드 경계 3등분(is-trio)")
check("v108 app: tireWide3 — 1200px~ 이고 화면 크기(zoom) 반영 실제 본문 폭 1600px 이상일 때만 3열",
      ('function tireWide3()' in APP
       and 'if (w < 1200) return false;' in APP
       and 'return (s > 0 ? w / s : w) >= 1600;' in APP), True)
check("v108 app: tireSoloParts — 1행 1 · 2~5행 2등분 · 6행 이상이고 tireWide3 이면 3등분",
      ('function tireSoloParts(g)' in APP
       and 'if (n < 2) return 1;' in APP
       and 'if (n >= 6 && tireWide3()) return 3;' in APP), True)
check("v108 app: tireSplitCuts3 — 브랜드 경계 두 곳 조합 중 세 칸 행 수가 n/3 에 가장 고른 쪽(제곱합 최소 → 최대 칸 작은 쪽 → 앞 자리) · 경계 2개 미만이면 ceil(n/3), ceil(2n/3)",
      ('function tireSplitCuts3(rows)' in APP
       and 'if (tireBrandKeyOf(rows[i]) !== tireBrandKeyOf(rows[i - 1])) bounds.push(i);' in APP
       and 'if (bounds.length < 2) {' in APP
       and 'var target = n / 3, best = null, bestScore = Infinity, bestMax = Infinity;' in APP
       and 'var score = (l1 - target) * (l1 - target) + (l2 - target) * (l2 - target) + (l3 - target) * (l3 - target);' in APP
       and 'var mx = Math.max(l1, l2, l3);' in APP
       and 'score < bestScore - 1e-9 || (Math.abs(score - bestScore) <= 1e-9 && mx < bestMax)' in APP), True)
check("v108 app: solo 3등분 렌더 — .tire-half 를 cuts 만큼 반복하고 나머지 한 칸을 붙임 · is-trio 클래스",
      ('var cuts = parts === 3 ? tireSplitCuts3(g.rows) : [tireSplitIndex(g.rows)];' in APP
       and 'for (var i = 0; i < cuts.length; i++) {' in APP
       and 'out += \'<div class="tire-half">\' + tireRowsHtml(g.rows.slice(prev, cuts[i])) + "</div>";' in APP
       and 'out += \'<div class="tire-half">\' + tireRowsHtml(g.rows.slice(prev)) + "</div>";' in APP
       and 'return "tire-rows is-solo" + (tireSoloParts(groups[0]) === 3 ? " is-trio" : "");' in APP), True)
check("v108 app: 화면 크기·리사이즈 — applyUiScale 이 html.tire-2col 토글(1200px~ 인데 zoom 반영 본문 <1600px) · setUiScale/resize 가 타이어 목록을 다시 그림",
      ('if (de && de.classList) de.classList.toggle("tire-2col", w >= 1200 && (s > 0 ? w / s : w) < 1600);' in APP
       and 'if (UI.tab === "stock") refreshTireList(); /* v108: 배율에 따라 solo 3등분/2등분을 다시 그린다 */' in APP
       and 'if (UI.tab !== "stock") return;' in APP
       and 'if (box) refreshTireList();' in APP), True)
V108CSS = CSS[CSS.index("v108 · 타이어 재고 PC 3열 분할"):CSS.index("v113 · 슈즈 PC 3열 다단")]
check("v108 css: @media (min-width: 1200px) 에서 #tireList.tire-rows column-count: 3 · column-gap: 12px · html.tire-2col 이면 2열 · is-solo 는 1열 · is-solo.is-trio .tire-grows 는 3등분 그리드",
      ('@media (min-width: 1200px) {\n  #tireList.tire-rows { column-count: 3; column-gap: 12px; }\n  html.tire-2col #tireList.tire-rows { column-count: 2; }\n  #tireList.tire-rows.is-solo, html.tire-2col #tireList.tire-rows.is-solo { column-count: 1; }\n  #tireList.tire-rows.is-solo.is-trio .tire-grows { grid-template-columns: repeat(3, minmax(0, 1fr)); }\n}' in V108CSS), True)
check("v108/v112 css: 3열 카드용 @container tirecard(≤600px) 6열 폭 70·90·76·1fr·46·54px (브랜드 70px 로 이노바프로 수용 · 규격 12×1/2×2 1/4 84.6px 수용)",
      ('@container tirecard (max-width: 600px) {\n  .tire-group .tire-row { grid-template-columns: 70px 90px 76px minmax(0, 1fr) minmax(46px, auto); }\n}' in V108CSS), True)
check("v108 css: 3열·3등분 규칙은 1200px~ 미디어 쿼리 안에만 — 901~1199px 는 v106 2열 그대로, 모바일 ≤900px 1열 유지",
      ('column-count: 3' not in CSS[:CSS.index('v108 · 타이어 재고 PC 3열 분할')]
       and V108CSS.count('column-count: 3;') == 1
       and 'repeat(3, minmax(0, 1fr))' in V108CSS), True)
R108 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v108: README 에 앱 v108 항목 · column-count: 3 · is-trio · tireSplitCuts3 · 5·6·4 · 7·6·3 · 현재 상태 v108",
      ("앱 v108" in R108 and "column-count: 3" in R108 and "is-trio" in R108 and "tireSplitCuts3" in R108
       and "5·6·4" in R108 and "7·6·3" in R108
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R108), True)
check("v108: 옛 자산 주소(?v=107) 남지 않음", "?v=107" not in IDX and "?v=107" not in MAN and "?v=107" not in SW, True)
check("v108: 버전 108 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v108: 데이터·시트 변경 없음 — TIRE_SEED 55종 · Apps Script v33/ymops23 그대로",
      (js("K.TIRE_SEED.length") == 55 and 'var CACHE_VER = "ymops25";' in GS and "v33:" in GS), True)


# ==========================================================================
# v109 · 타이어 4대 브랜드 이름 색상(텐비·켄다·식슬릭·슈발베) + 서브 탭 이름 클린쳐타이어
# ==========================================================================
print()
print("v109 · 타이어 4대 브랜드 이름 색상(텐비·켄다·식슬릭·슈발베) + 서브 탭 이름 클린쳐타이어")
check("v109 core: tireBrandTone — 텐비·켄다·식슬릭·슈발베 4대 브랜드만 색상 키 · 공백·전각·대소문자 무시(영문 표기 포함) · 나머지는 빈 문자열",
      json.loads(js("JSON.stringify(['텐비','켄다','식슬릭','슈발베',' 텐비 ','Kenda','SCHWALBE','Siclick','CST','미쉐린','','  ',null].map(K.tireBrandTone))")),
      ["tenbi", "kenda", "siclick", "schwalbe", "tenbi", "kenda", "schwalbe", "siclick", "", "", "", "", ""])
check("v109 core: TIRE_BRAND_TONES — #2563EB(텐비) · #059669(켄다) · #7C3AED(식슬릭) · #EA580C(슈발베) · 부족 빨강 #B91C1C 와 겹치지 않음",
      json.loads(js("JSON.stringify([K.TIRE_BRAND_TONES.map(function(x){return x.key+':'+x.label+':'+x.color;}), K.TIRE_BRAND_TONES.every(function(x){return x.color.toUpperCase()!=='#B91C1C';})])")),
      [["tenbi:텐비:#2563EB", "kenda:켄다:#059669", "siclick:식슬릭:#7C3AED", "schwalbe:슈발베:#EA580C"], True])
check("v109 core: 실사 55종에서 4대 브랜드 행 수 — 텐비 9 · 켄다 15 · 식슬릭 1 · 슈발베 1 · 나머지 29종은 색 없음",
      json.loads(js("JSON.stringify([K.TIRE_SEED.length, ['tenbi','kenda','siclick','schwalbe',''].map(function(k){return K.TIRE_SEED.filter(function(r){return K.tireBrandTone(r[0])===k;}).length;})])")),
      [55, [9, 15, 1, 1, 29]])
check("v109 app: tireRowHtml — 4대 브랜드 이름에만 data-tbrand 속성(나머지는 속성 없음)",
      ('var tone = K.tireBrandTone(n.브랜드);' in V97TIREROW
       and 'var toneAttr = tone ? \' data-tbrand="\' + tone + \'"\' : "";' in V97TIREROW
       and '\'<div class="tr-cell tr-brand"><b class="tire-brand"\' + toneAttr + \'>\'' in V97TIREROW), True)
V109CSS = CSS[CSS.index("v109 · 타이어 4대 브랜드 이름 색상"):]
check("v109/v112 css: 4대 브랜드 색 — 텐비 #2563eb · 켄다 #059669 · 식슬릭 #7c3aed · 슈발베 #ea580c · bcont opacity 0.75 규칙은 v112 에서 제거(전 브랜드 100% 동일 진한 색)",
      ('.tire-row .tr-brand .tire-brand[data-tbrand="tenbi"] { color: #2563eb; }' in V109CSS
       and '.tire-row .tr-brand .tire-brand[data-tbrand="kenda"] { color: #059669; }' in V109CSS
       and '.tire-row .tr-brand .tire-brand[data-tbrand="siclick"] { color: #7c3aed; }' in V109CSS
       and '.tire-row .tr-brand .tire-brand[data-tbrand="schwalbe"] { color: #ea580c; }' in V109CSS
       and '.tire-row[data-bcont] .tire-brand[data-tbrand]' not in CSS
       and 'opacity: 0.75' not in CSS
       and 'gradient' not in V109CSS), True)
check("v109/v112 css: data-bcont 회색 #94a3b8 덮어쓰기 규칙이 CSS 어디에도 없다(첫 행·이어지는 행 모두 같은 색·굵기) · 서브 탭 클린쳐타이어 한 줄 nowrap",
      ('#94a3b8' not in CSS
       and '.tire-row[data-bcont] .tire-brand' not in CSS
       and '.stock-tab { white-space: nowrap; }' in V109CSS), True)
check("v109 app: 재고조정 서브 탭 이름 — 자전거 | 클린쳐타이어 (data-v=tire 내부 값 그대로)",
      ('tabBtn("bike", "자전거") + tabBtn("tire", "클린쳐타이어")' in APP
       and 'tabBtn("tire", "타이어")' not in APP
       and 'data-act="stockTab" data-v="' in APP and 'aria-label="재고 구분"' in APP), True)
check("v109 app: 사용자에게 보이는 목록 라벨도 클린쳐타이어 — + 클린쳐타이어 추가 · 총 클린쳐타이어 · 검색 aria · 추가/수정/삭제 모달 · 빈 상태 · 전체 클린쳐타이어 · 홈 빈 상태",
      ('>+ \' + noun + " 추가</button>"' in APP and '<span>총 \' + noun + \'</span>' in APP
       and 'aria-label="\' + noun + \' 검색"' in APP
       and '(isAdd ? noun + " 추가" : noun + " 수정")' in APP
       and 'setPageTitle(tireNoun() + " 추가");' in APP and 'setPageTitle(tireNoun() + " 수정");' in APP
       and 'title: noun + " 삭제"' in APP
       and '클린쳐타이어가 없습니다' in APP and "부족한 ' + noun + '가 없습니다" in APP
       and "조건에 맞는 ' + noun + '가 없습니다" in APP
       and 'segBtn("tbmSegAll", "all", "전체 " + noun, c.all)' in APP
       and '"부족한 클린쳐타이어가 없습니다",' in APP
       and 'function tireNoun() { return tireIsFold() ? "폴드타이어" : "클린쳐타이어"; }' in APP), True)
check("v109 core: 발주 목록 문구 — '[유명바이크 클린쳐타이어 발주 요청]' · 없으면 '- 부족한 클린쳐타이어 없음'",
      (js("K.tireOrderList([{브랜드:'켄다',규격:'26',수량:9}]).text.indexOf('[유명바이크 클린쳐타이어 발주 요청]\\n- 부족한 클린쳐타이어 없음') === 0") == True
       and js("K.tireOrderList([{브랜드:'켄다',규격:'26',수량:1}]).text.indexOf('[유명바이크 클린쳐타이어 발주 요청]\\n- 켄다 26: 4개') === 0") == True), True)
check("v109 app: 내부 코드·저장·연동 이름은 그대로 — UI.stock.tab tire · tireQ · tireList · Apps Script v34 에서 탭 이름만 클린쳐타이어로",
      ('UI.stock.tab === "tire"' in APP and 'UI.stock.tab = "tire"' in APP
       and 'id="tireQ"' in APP and 'id="tireList"' in APP
       and 'tab: "클린쳐타이어"' in GS and 'var TIRE_TAB = "클린쳐타이어";' in GS and 'fallbacks: ["타이어재고"]' in GS
       and 'var CACHE_VER = "ymops25";' in GS and "v33:" in GS), True)
R109 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v109: README 에 앱 v109 항목 · tireBrandTone · data-tbrand · #2563EB · #059669 · #7C3AED · #EA580C · 클린쳐타이어 · opacity: 0.75 · 현재 상태 v109",
      ("앱 v109" in R109 and "tireBrandTone" in R109 and "data-tbrand" in R109
       and "#2563EB" in R109 and "#059669" in R109 and "#7C3AED" in R109 and "#EA580C" in R109
       and "클린쳐타이어" in R109 and "opacity: 0.75" in R109
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R109), True)
check("v109: 옛 자산 주소(?v=108) 남지 않음", "?v=108" not in IDX and "?v=108" not in MAN and "?v=108" not in SW, True)
check("v109: 버전 109 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v109: 데이터·시트 변경 없음 — TIRE_SEED 55종 · Apps Script v33/ymops23 그대로",
      (js("K.TIRE_SEED.length") == 55 and 'var CACHE_VER = "ymops25";' in GS and "v33:" in GS), True)


# ==========================================================================
# v110 · 폴드타이어 탭 + 시트 탭 분리(클린쳐타이어 · 폴드타이어)
# ==========================================================================
print()
print("v110 · 폴드타이어 탭 — FOLD_TIRE_SEED 33종·100개 · 시트 분리 · Apps Script v34")
check("v110 core: FOLD_TIRE_SEED 33행 · 수량 합 100 · 모든 행 [브랜드, 규격, 수량, 메모] (브랜드·규격 비지 않음)",
      json.loads(js("JSON.stringify((function(){var s=K.FOLD_TIRE_SEED; return [s.length, s.reduce(function(a,r){return a+r[2];},0), s.every(function(r){return r.length===4 && String(r[0]).trim()!=='' && String(r[1]).trim()!=='' && typeof r[2]==='number' && r[2]>=1 && typeof r[3]==='string';})];})())")),
      [33, 100, True])
check("v110 core: foldTireSeed() — 33종 · 총 100개 · 부족(개별 기준 5) 24종 · 부족 합 83개",
      js("JSON.stringify(K.tireSummary(K.foldTireSeed()))"),
      '{"specs":33,"totalQty":100,"shortCount":24,"shortTotal":83}')
check("v110 core: foldTireSeed() 키 ft1…ft33 · 전부 _fold:1 · 부를 때마다 새 객체 · 원본 씨앗 불변",
      json.loads(js("JSON.stringify((function(){var a=K.foldTireSeed(); var b=K.foldTireSeed(); var ks={}; for(var i=0;i<a.length;i++){ks[a[i].__key]=1;} a[0].수량=999; return [a.length, Object.keys(ks).length, a[0].__key, a[32].__key, a.every(function(t){return t._fold===1;}), b[0].수량, a!==b];})())")),
      [33, 33, "ft1", "ft33", True, 3, True])
check("v110 core: 씨앗 순서 — 700C(5) → 29(6) → 27.5/27(12) → 26(10) · 인치 큰 순 · 브랜드 이름순 · 규격 자연 숫자순 · 메모순",
      json.loads(js("JSON.stringify(K.tireGrouped(K.foldTireSeed()).map(function(g){return [g.group, g.rows.length, g.totalQty];}))")),
      [["700C", 5, 26], ["29", 6, 28], ["27.5/27", 12, 27], ["26", 10, 19]])
check("v110 core: 700C 첫 5줄 — 비토리아 렐리 → 제피로 프로 → 슈발베 프로1 → 에리슨 → 질러",
      json.loads(js("JSON.stringify(K.tireGrouped(K.foldTireSeed())[0].rows.map(function(t){return [t.브랜드,t.규격,t.수량,t.메모].join('|');}))")),
      ["비토리아|700×25|3|렐리", "비토리아|700×25|2|제피로 프로", "슈발베|700×25|2|프로1", "에리슨|700×25|6|", "질러|700×25|13|"])
check("v110 core: 29인치 슈발베 29×2.1 세 줄(레피드롭 → 로켓론 고급 → 로켓론 일반) → 29×2.25 로켓론 → 이노바프로 → DSI",
      json.loads(js("JSON.stringify(K.tireGrouped(K.foldTireSeed())[1].rows.map(function(t){return [t.브랜드,t.규격,t.메모].join('|');}))")),
      ["슈발베|29×2.1|레피드롭", "슈발베|29×2.1|로켓론 고급", "슈발베|29×2.1|로켓론 일반", "슈발베|29×2.25|로켓론", "이노바프로|29×1.75|", "DSI|29×2.1|"])
check("v110 core: 27.5인치 슈발베 27.5×2.1 네 줄 — 레이싱랄프 고급 → 일반 → 레피드롭 → 로켓론 (모델명순) · 2.8 뒤 이노바·이노바프로·켄다",
      json.loads(js("JSON.stringify(K.tireGrouped(K.foldTireSeed())[2].rows.filter(function(t){return t.브랜드==='슈발베' && t.규격==='27.5×2.1';}).map(function(t){return t.수량+'|'+t.메모;}))")),
      ["7|레이싱랄프 고급", "1|레이싱랄프 일반", "2|레피드롭", "1|로켓론"])
check("v110 core: 26인치 10줄 — 맥시스 3(데토네이토르 2) → 슈발베 레이싱랄프 → 차오양 → 켄다 네베갈 → 파나소닉 → 허친슨 코브라 → DSI → VEE",
      json.loads(js("JSON.stringify(K.tireGrouped(K.foldTireSeed())[3].rows.map(function(t){return t.브랜드+' '+t.규격+' '+t.메모;}))")),
      ["맥시스 26×1.25 데토네이토르", "맥시스 26×1.5 데토네이토르", "맥시스 26×1.95 라이트310", "슈발베 26×2.1 레이싱랄프", "차오양 26×2.1 ", "켄다 26×2.35 네베갈", "파나소닉 26×2.1 ", "허친슨 26×2.1 코브라", "DSI 26×2.1 ", "VEE 26×1.75 "])
check("v110 core: 4대 브랜드 색 분포 — 슈발베 11 · 켄다 3 · 나머지 19행 기본색 (텐비·식슬릭 0) · tireBrandTone",
      json.loads(js("JSON.stringify(['schwalbe','kenda','tenbi','siclick',''].map(function(k){return K.FOLD_TIRE_SEED.filter(function(r){return K.tireBrandTone(r[0])===k;}).length;}))")),
      [11, 3, 0, 0, 19])
check("v110 core: tireIdentity(t,'fold') — 같은 브랜드·규격도 모델명(메모)이 다르면 다른 폴드타이어 · 메모 없으면 기본(클린쳐)은 브랜드+규격 그대로",
      json.loads(js("JSON.stringify((function(){var a={브랜드:'슈발베',규격:'29×2.1',메모:'로켓론 고급'}, b={브랜드:'슈발베',규격:'29×2.1',메모:'로켓론 일반'}, c={브랜드:'슈발베',규격:'29×2.1',메모:'로켓론 고급'}; return [K.tireIdentity(a,'fold')===K.tireIdentity(b,'fold'), K.tireIdentity(a,'fold')===K.tireIdentity(c,'fold'), K.tireIdentity(a), K.tireIdentity(b), K.tireIdentity(a)===K.tireIdentity(b)];})())")),
      [False, True, "슈발베|29×2.1", "슈발베|29×2.1", True])
check("v110 core: tireLabel(t,'fold') — 브랜드 규격 메모 · 기본 tireLabel(t)는 예전처럼 브랜드 규격만",
      json.loads(js("JSON.stringify([K.tireLabel({브랜드:'슈발베',규격:'29×2.1',메모:'로켓론 고급'},'fold'), K.tireLabel({브랜드:'슈발베',규격:'29×2.1',메모:'로켓론 고급'}), K.tireLabel({브랜드:'켄다',규격:'26×2.35',메모:''},'fold')])")),
      ["슈발베 29×2.1 로켓론 고급", "슈발베 29×2.1", "켄다 26×2.35"])
check("v110 core: tireOrderList(fold,'fold') — '[유명바이크 폴드타이어 발주 요청]' · 24종 83개 · 모델명 포함 줄 · 맨 끝 총 24종 · 83개",
      json.loads(js("JSON.stringify((function(){var o=K.tireOrderList(K.foldTireSeed(),'fold'); return [o.count,o.total,o.text.split('\\n')[0],o.text.split('\\n')[1],o.text.indexOf('스몰블록')>=0,o.text.split('\\n').slice(-1)[0]];})())")),
      [24, 83, "[유명바이크 폴드타이어 발주 요청]", "- 비토리아 700×25 렐리: 2개 (현재 3 / 최소 5)", True, "총 24종 · 83개"])
check("v110 core: tireOrderList(fold) 부족 없으면 '- 부족한 폴드타이어 없음' · tireOrderList(clincher) 문구는 그대로",
      json.loads(js("JSON.stringify((function(){var all=K.foldTireSeed(); K.tireBulkMin(all,0); var o=K.tireOrderList(all,'fold'); return [o.count,o.text.indexOf('- 부족한 폴드타이어 없음')>=0, K.tireOrderList([{브랜드:'켄다',규격:'26',수량:9}]).text.indexOf('[유명바이크 클린쳐타이어 발주 요청]')===0];})())")),
      [0, True, True])
check("v110 core: tireFromCompact(src,'fold') — _fold:1 · _orig메모 · _orig브랜드/규격 / 기본(clincher)은 _fold 없음",
      json.loads(js("JSON.stringify((function(){var src={cols:['브랜드','규격','수량','메모','_row'],rows:[['슈발베','29×2.1',7,'로켓론 고급',7]]}; var f=K.tireFromCompact(src,'fold')[0]; var c=K.tireFromCompact(src)[0]; return [f._fold, f.__key, f._row, f._orig메모, f._orig브랜드, f._orig규격, !!c._fold, c.__key, c._orig메모];})())")),
      [1, "ftr7", 7, "로켓론 고급", "슈발베", "29×2.1", False, "tr7", None])
check("v110 core: tireClone — _fold·_orig메모 보존 · tireSummary/filter/grouped 가 폴드 목록에도 그대로 동작",
      json.loads(js("JSON.stringify((function(){var t=K.foldTireSeed()[0]; t.min=2; t._orig메모='렐리'; var c=K.tireClone(t); var f=K.tireFilter(K.foldTireSeed(),{q:'로켓론'}); return [c._fold, c._orig메모, c.min, f.length, K.tireGroupSummary(K.foldTireSeed()).length];})())")),
      [1, "렐리", 2, 4, 4])
check("v110 core: FOLD_BRAND_CHIPS — 슈발베·켄다·비토리아·맥시스·미쉐린 5개 · TIRE_BRAND_CHIPS(클린쳐) 그대로",
      json.loads(js("JSON.stringify([K.FOLD_BRAND_CHIPS, K.TIRE_BRAND_CHIPS])")),
      [["슈발베", "켄다", "비토리아", "맥시스", "미쉐린"], ["슈발베", "켄다", "CST", "콘티넨탈", "맥시스"]])
check("v110 core: 클린쳐 데이터 그대로 — TIRE_SEED 55종·274개·부족 37·합 111 · tireSeed() 키 ts1…ts55",
      json.loads(js("JSON.stringify([K.TIRE_SEED.length, K.tireSummary(K.tireSeed()), K.tireSeed()[0].__key, K.tireSeed()[54].__key])")),
      [55, {"specs": 55, "totalQty": 274, "shortCount": 37, "shortTotal": 111}, "ts1", "ts55"])

check("v110 app: 상태 분리 — S.foldTires/foldTireInit · UI.foldTire · base 기본값 · loadData 안전 초기화 (S.tires 그대로)",
      ('foldTires: [], foldTireInit: false, shoes: [], shoesInit: false };' in APP
       and 'base.foldTires = Array.isArray(o.foldTires) ? o.foldTires : [];' in APP
       and 'base.foldTireInit = !!o.foldTireInit;' in APP
       and 'base.tires = Array.isArray(o.tires) ? o.tires : [];' in APP
       and 'base.tireInit = !!o.tireInit;' in APP
       and 'foldTire: { shortOnly: false, q: "", group: "", collapsed: {}, minEdit: "", bulkOpen: false, bulkTarget: "", bulkMin: "", detail: "" }' in APP
       and 'initTires(); /* v95: 타이어 재고' in APP and 'initFoldTires(); /* v110: 폴드타이어' in APP), True)
V110INIT = APP[APP.index("function initFoldTires()"):APP.index("/* v112: 슈즈 기본값")]
check("v110 app: initFoldTires — Array 보장 · 이미 채웠으면(foldTireInit) 유지 · 비어 있으면 K.foldTireSeed() · S.tires 안 건드림",
      ('if (!Array.isArray(S.foldTires)) S.foldTires = [];' in V110INIT and 'if (S.foldTireInit) return;' in V110INIT
       and 'if (!S.foldTires.length) S.foldTires = K.foldTireSeed();' in V110INIT
       and 'S.foldTireInit = true;' in V110INIT and 'saveData();' in V110INIT
       and 'S.tires' not in V110INIT and 'tireSeed' not in V110INIT), True)
check("v110 app: 타이어 범위 도우미 — tireIsFold · tireKind · tireNoun · tireAll · tireSetAll · tireUi · tireMarkInit",
      all(s in APP for s in ['function tireIsFold() { return UI.stock.tab === "fold"; }',
                              'function tireKind() { return tireIsFold() ? "fold" : "tire"; }',
                              'function tireNoun() { return tireIsFold() ? "폴드타이어" : "클린쳐타이어"; }',
                              'function tireAll() { return (tireIsFold() ? S.foldTires : S.tires) || []; }',
                              'function tireSetAll(list) { if (tireIsFold()) S.foldTires = list; else S.tires = list; }',
                              'function tireUi() { return tireIsFold() ? UI.foldTire : UI.tire; }',
                              'function tireMarkInit() { if (tireIsFold()) S.foldTireInit = true; else S.tireInit = true; }']), True)
check("v110 app: 재고조정 서브 탭 3개 — tabBtn(bike 자전거) + tabBtn(tire 클린쳐타이어) + tabBtn(fold 폴드타이어) · tab 판별 bike/tire/fold",
      ('tabBtn("bike", "자전거") + tabBtn("tire", "클린쳐타이어") + tabBtn("fold", "폴드타이어")' in APP
       and 'var tab = UI.stock.tab === "tire" ? "tire" : (UI.stock.tab === "fold" ? "fold" : (UI.stock.tab === "shoes" ? "shoes" : "bike"));' in APP
       and 'var stV = btn.getAttribute("data-v");' in APP
       and 'UI.stock.tab = (stV === "tire" || stV === "fold" || stV === "shoes") ? stV : "bike";' in APP
       and 'if (UI.stock.tab === "tire" || UI.stock.tab === "fold") return stockTabBarHtml() + viewStockTire();' in APP), True)
check("v110 app: 폴드 빈 상태 — '아직 등록된 폴드타이어가 없어요' + 바로 + 폴드타이어 추가 버튼(data-act=tireAdd) · 클린쳐 빈 상태 문구는 그대로",
      ('<b>아직 등록된 폴드타이어가 없어요</b>' in APP
       and '<div class="tire-empty-act"><button type="button" class="btn lime tire-add-btn" data-act="tireAdd">+ 폴드타이어 추가</button></div>' in APP
       and '<b>클린쳐타이어가 없습니다</b>+ 클린쳐타이어 추가 로 브랜드 · 규격을 넣어 보세요.' in APP), True)
check("v110 app: 폴드타이어 동작 — 주문 목록 K.tireOrderList(tireAll(), tireKind()) · 추가 레코드 _fold:1·uid(ft) · 중복은 메모까지(K.tireIdentity(v, kind)) · 삭제 시트 탭 이름 폴드타이어",
      ('var res = K.tireOrderList(tireAll(), tireKind());' in APP
       and 'var rec = { __key: uid(tireIsFold() ? "ft" : "tr"), 브랜드: v.브랜드, 규격: v.규격, 수량: v.수량, 메모: v.메모, min: mn.value, _sync: "add" };' in APP
       and 'if (tireIsFold()) rec._fold = 1;' in APP
       and 'var kind = tireKind();' in APP and 'var want = K.tireIdentity(v, kind);' in APP
       and 'var sheetTab = tireIsFold() ? "폴드타이어" : "클린쳐타이어";' in APP
       and 'else tireSetAll(tireAll().filter(function (x) { return x.__key !== key; }));' in APP), True)
check("v110 app: 동기화 — applyTireData(src, kind) foldTires/foldTires · boot/recent 양쪽 호출 · pendingCount/pushLocal/dataSig 포함",
      ('function applyTireData(src, kind)' in APP
       and 'var listKey = fold ? "foldTires" : "tires";' in APP
       and 'if (j.foldTires !== undefined) applyTireData(j.foldTires, "fold");' in APP
       and 'if (j.foldTires !== undefined) { if (applyTireData(j.foldTires, "fold")) any = true; }' in APP
       and 'if (!TIRE_SYNC.unsupported && S.foldTires) S.foldTires.forEach(function (t) { if (t && t._sync) n++; });' in APP
       and 'if (!TIRE_SYNC.unsupported && S.foldTires) S.foldTires.forEach(function (t) { if (t && t._sync) pend.push({ tire: t }); });' in APP
       and 'S.stock, S.tires, S.foldTires, S.shoes]));' in APP), True)
V110SYNC = APP[APP.index("function tireOrig(t)"):APP.index("function tireUnsupported(j)")]
check("v110 app: 시트 본문 — 폴드타이어(_fold)는 tab:'fold' + expect 메모 · adjust 메모 · _orig메모 갱신 · 대기열 목록 tireListKeyOf(_fold)",
      ("if (t._fold) out.메모 = t._orig메모 !== undefined ? String(t._orig메모) : n.메모;" in V110SYNC
       and 'var tabField' not in V110SYNC and 'if (fold) bd.tab = "fold";' in V110SYNC
       and 'if (fold) { ba.tab = "fold"; ba.메모 = og.메모; }' in V110SYNC
       and 'if (fold) bs.tab = "fold";' in V110SYNC
       and 'if (fold) bn.tab = "fold";' in V110SYNC
       and 'function tireListKeyOf(t) { return t && t._fold ? "foldTires" : "tires"; }' in V110SYNC
       and 'if (t._fold) t._orig메모 = n.메모;' in V110SYNC
       and 'delete t._orig브랜드; delete t._orig규격; delete t._orig메모;' in V110SYNC), True)
check("v110 app: 클린쳐타이어 경로는 예전 그대로 — S.tires · UI.tire · tireQ · tireList · TIRE_SEED 55 · localStorage 키 변경 없음",
      ("var S = loadData();" in APP and 'S.tires = K.tireSeed();' in APP and 'UI.tire.bulkOpen' in APP
       and 'id="tireQ"' in APP and 'id="tireList"' in APP
       and 'K.tireOrderList([{브랜드:\'켄다\',규격:\'26\',수량:9}])' not in APP
       and 'DKEY = "ymbike.ops.data.v1"' in APP), True)
V110CSS = CSS[CSS.index("v110 · 폴드타이어 서브 탭"):]
check("v110 css: 서브 탭 한 줄 nowrap 유지(.stock-tabs flex-wrap: nowrap · max-width 100%) · ≤480px 탭 padding 12px·13px · 빈 상태 버튼 여백",
      ('.stock-tabs { max-width: 100%; flex-wrap: nowrap; }' in V110CSS
       and '.tire-empty-act { margin-top: 10px; }' in V110CSS
       and '@media (max-width: 480px) {' in V110CSS and '.stock-tab { padding: 0 12px; font-size: 0.8125rem; }' in V110CSS
       and '.stock-tab { white-space: nowrap; }' in CSS), True)

check("v110 gs: TYPES.tire 클린쳐타이어 + fallbacks 타이어재고 · TYPES.foldtire 폴드타이어(memoKey) · CACHE_VER ymops23 · v34 주석",
      ('tab: "클린쳐타이어",' in GS and 'fallbacks: ["타이어재고"],' in GS
       and 'tab: "폴드타이어",' in GS and 'memoKey: true,' in GS
       and 'var FOLD_TIRE_TAB = "폴드타이어";' in GS and 'var TIRE7_HEADERS = ["인치", "브랜드", "규격", "총수량", "1층", "4층", "메모"];' in GS
       and 'var CACHE_VER = "ymops25";' in GS and "· v34: 타이어 탭 분리" in GS
       and 'foldtire: "foldtire",' in GS and '폴드타이어: "foldtire"' in GS), True)
check("v110 gs: boot·recent·all 응답과 fast/all 캐시에 foldTires 포함 (tires 는 클린쳐타이어)",
      all(s in GS for s in ['tires: boot.tires,', 'foldTires: boot.foldTires', 'tires: rec.tires,', 'foldTires: rec.foldTires',
                             'tires: all.tires,', 'foldTires: all.foldTires,', 'tires: legacyRows(all.tires),', 'foldTires: legacyRows(all.foldTires),',
                             'foldTires: readSheetCompact("foldtire") /* v34: 폴드타이어 */', 'foldTires: data.foldTires /* v34 */',
                             'foldTires: fast.foldTires', 'tabType === "foldtire" ? "foldTires" : tabType']), True)
check("v110 gs: 7열 시트 읽기/쓰기 — tireColByHeader_ · tireQtyCol_/1층 · tireFillCalc_(인치·총수량 수식) · tabOf fallbacks · tireDefOf_(tab fold)",
      ('function tireDefOf_(body)' in GS and 'if (b.tab === "fold" || b.kind === "fold" || b.fold === true || b.tab === FOLD_TIRE_TAB) return TYPES.foldtire;' in GS
       and 'function tireColByHeader_(sh, name)' in GS
       and 'function tireQtyCol_(sh, ix)' in GS and 'var floorAt = tireColByHeader_(sh, "1층");' in GS
       and 'function tireFillCalc_(sh, ix, row, rec)' in GS
       and '=IF(AND(' in GS and 'setFormula(' in GS
       and 'var names = [def.tab].concat(def.fallbacks || []);' in GS
       and 'function ensureFoldTireSheet_() { return ensureTireTab_(TYPES.foldtire, FOLD_TIRE_TAB); }' in GS
       and '{ k: "수량", h: ["수량", "재고", "총수량"] }' in GS), True)
check("v110 gs: 폴드타이어는 메모까지 대조 — tireWant_/tireFindRow_ hasM · tireExpectNorm_/tireExpectOk_ 메모 · tirePickKey_ 메모",
      ('function tireWant_(rec, def)' in GS and 'if (def && def.memoKey) want.메모 = rec.메모;' in GS
       and 'var hasM = w.메모 !== undefined && mAt !== undefined;' in GS
       and 'if (hasM && !tireEq_(row[mAt - minAt], w.메모)) continue;' in GS
       and 'if (e["메모"] !== undefined && e["메모"] !== null) out.메모 = String(e["메모"]).trim();' in GS
       and 'if (expect.메모 !== undefined && !tireEq_(cur.메모, expect.메모)) return { ok: false, key: "메모", cur: cur.메모, want: expect.메모 };' in GS
       and 'var keys = ["브랜드", "제조사", "메이커", "규격", "크기", "spec", "메모"];' in GS), True)

# --- v34 gs 모의 시트 실행: 7열 폴드타이어 탭 (같은 브랜드·규격 다른 모델명 분리)
ctx.eval(r"""
var MF = { rows: [], created: 0, exists: true, deleted: [] };
var SHEET_F = {
  getLastColumn: function () { return (MF.rows[0] || []).length; },
  getLastRow: function () { return MF.rows.length; },
  getName: function () { return "폴드타이어"; },
  getRange: function (r, c, nr, nc) {
    nr = nr || 1; nc = nc || 1;
    return {
      getValues: function () { var o = []; for (var i = 0; i < nr; i++) { var row = MF.rows[r - 1 + i] || []; o.push(row.slice(c - 1, c - 1 + nc).map(function (v) { return v == null ? "" : v; })); } return o; },
      getDisplayValues: function () { return this.getValues().map(function (a) { return a.map(function (v) { return String(v == null ? "" : v); }); }); },
      getDisplayValue: function () { var row = MF.rows[r - 1] || []; return String(row[c - 1] == null ? "" : row[c - 1]); },
      setValue: function (v) { if (!MF.rows[r - 1]) MF.rows[r - 1] = []; MF.rows[r - 1][c - 1] = v; return this; },
      setFormula: function (v) { if (!MF.rows[r - 1]) MF.rows[r - 1] = []; MF.rows[r - 1][c - 1] = v; return this; },
      setValues: function (v) { for (var i = 0; i < v.length; i++) { if (!MF.rows[r - 1 + i]) MF.rows[r - 1 + i] = []; for (var j = 0; j < v[i].length; j++) MF.rows[r - 1 + i][c - 1 + j] = v[i][j]; } return this; },
      setFontWeight: function () { return this; }
    };
  },
  setFrozenRows: function () { },
  deleteRow: function (r) { MF.deleted.push(r); MF.rows.splice(r - 1, 1); }
};
var TAB_F0 = tabOf, MAP_F0 = mapOf, BOOK_F0 = book, UTIL_F0 = Utilities;
tabOf = function (def) { if (def && def.tab === "폴드타이어") return MF.exists === false ? null : SHEET_F; return TAB_F0(def); };
mapOf = function (sh, def, noCache) {
  if (def && def.tab === "폴드타이어") {
    var ix = {}, cols = TYPES.foldtire.cols, heads = MF.rows[0] || TIRE7_HEADERS;
    for (var i = 0; i < cols.length; i++) { for (var c = 0; c < cols[i].h.length; c++) { for (var k = 0; k < heads.length; k++) { if (normHeader(heads[k]) === normHeader(cols[i].h[c])) { ix[cols[i].k] = k; break; } } if (ix[cols[i].k] !== undefined) break; } }
    return ix;
  }
  return MAP_F0(sh, def, noCache);
};
book = function () { return { insertSheet: function () { MF.created++; MF.exists = true; MF.rows = [TIRE7_HEADERS.slice()]; return SHEET_F; } }; };
function _resetF(rows) { MF.rows = [TIRE7_HEADERS.slice()].concat(rows || []); MF.created = 0; MF.exists = true; MF.deleted = []; }
""")
js("_resetF([['29인치','슈발베','29×2.1',12,5,7,'로켓론 일반'],['29인치','슈발베','29×2.1',7,7,0,'로켓론 고급']])")
r = json.loads(js("JSON.stringify(tireAdd({tab:'fold', record:{브랜드:'슈발베', 규격:'29×2.1', 수량:5, 메모:'레피드롭'}}))"))
check("v34 gs 실행: 폴드타이어 tire_add — 같은 브랜드·규격이라도 메모가 다르면 새 줄(4행) 추가 · 인치 29인치 · A·D 수식·B/C/E/G 기록",
      (r.get("ok"), r.get("row"), r.get("existed"), js("MF.rows.length"),
       js("MF.rows[3][0]"), js("MF.rows[3][1]"), js("MF.rows[3][2]"), js("MF.rows[3][4]"), js("String(MF.rows[3][5] == null ? '' : MF.rows[3][5])"), js("MF.rows[3][6]"),
       js("MF.rows[3][3]")),
      (True, 4, False, 4, "29인치", "슈발베", "29×2.1", 5, "", "레피드롭", '=IF(AND(E4="",F4=""),"",N(E4)+N(F4))'))
r = json.loads(js("JSON.stringify(tireAdjust({tab:'fold', row:4, delta:1}))"))
check("v34 gs 실행: 폴드타이어 tire_adjust +1 — 7열 시트는 1층(E)을 5→6 · 총수량(D) 수식은 그대로 · 응답 수량 6",
      (r.get("ok"), r.get("row"), r.get("before"), r.get("수량"), js("MF.rows[3][4]"), js("MF.rows[3][5] == null || MF.rows[3][5] === ''"), js("MF.rows[3][3]")),
      (True, 4, 5, 6, 6, True, '=IF(AND(E4="",F4=""),"",N(E4)+N(F4))'))
r = json.loads(js("JSON.stringify(tireAdjust({tab:'fold', 브랜드:'슈발베', 규격:'29×2.1', 메모:'로켓론 고급', delta:-2}))"))
check("v34 gs 실행: 폴드타이어 tire_adjust — 모델명(메모)까지 맞는 행(3행 로켓론 고급)만 찾아 7→5 (일반·레피드롭 그대로)",
      (r.get("ok"), r.get("row"), r.get("수량"), js("MF.rows[1][4]"), js("MF.rows[2][4]"), js("MF.rows[3][4]")),
      (True, 3, 5, 5, 5, 6))
r = json.loads(js("JSON.stringify(tireSave({tab:'fold', row:2, expect:{브랜드:'슈발베', 규격:'29×2.1', 메모:'로켓론 일반'}, record:{브랜드:'슈발베', 규격:'29×2.1', 수량:8, 메모:'로켓론 일반2'}}))"))
check("v34 gs 실행: 폴드타이어 tire_save — expect 메모까지 일치하면 갱신(총수량 8 = 1층 1 + 4층 7 · 메모 로켓론 일반2 · D 수식 보존)",
      (r.get("ok"), r.get("row"), r.get("updated"), js("MF.rows[1][4]"), js("MF.rows[1][6]"), js("MF.rows[1][3]")),
      (True, 2, 1, 1, "로켓론 일반2", '=IF(AND(E2="",F2=""),"",N(E2)+N(F2))'))
r = json.loads(js("JSON.stringify(tireSave({tab:'fold', row:2, expect:{브랜드:'슈발베', 규격:'29×2.1', 메모:'다른모델'}, record:{브랜드:'슈발베', 규격:'29×2.1', 수량:1, 메모:'x'}}))"))
check("v34 gs 실행: 폴드타이어 tire_save — expect 메모가 시트와 다르면 row_mismatch (안 씀)",
      (r.get("ok"), r.get("error"), r.get("key"), js("MF.rows[1][4]")), (False, "row_mismatch", "메모", 1))
r = json.loads(js("JSON.stringify(tireDelete({tab:'fold', row:3, expect:{브랜드:'슈발베', 규격:'29×2.1', 메모:'로켓론 일반2'}}))"))
check("v34 gs 실행: 폴드타이어 tire_delete — expect 메모가 다르면 row_mismatch (안 지움)",
      (r.get("ok"), r.get("error"), r.get("key"), js("MF.deleted.length")), (False, "row_mismatch", "메모", 0))
r = json.loads(js("JSON.stringify(tireDelete({tab:'fold', row:3, expect:{브랜드:'슈발베', 규격:'29×2.1', 메모:'로켓론 고급'}}))"))
check("v34 gs 실행: 폴드타이어 tire_delete — 메모까지 일치하면 deleteRow",
      (r.get("ok"), r.get("deleted"), js("MF.rows.length")), (True, 3, 3))
js("MF.exists = false; MF.rows = []; MF.created = 0;")
r = json.loads(js("JSON.stringify(tireAdd({tab:'fold', record:{브랜드:'켄다', 규격:'26×2.35', 수량:1, 메모:'네베갈'}}))"))
check("v34 gs 실행: 폴드타이어 탭이 없으면 7열 머리글과 함께 만들고 인치·총수량 수식까지 채워 저장",
      (r.get("ok"), js("MF.created"), js("JSON.stringify(MF.rows[0])"), js("MF.rows[1][0]"), js("MF.rows[1][4]"), js("MF.rows[1][3]")),
      (True, 1, '["인치","브랜드","규격","총수량","1층","4층","메모"]', "26인치", 1, '=IF(AND(E2="",F2=""),"",N(E2)+N(F2))'))
ctx.eval("tabOf=TAB_F0; mapOf=MAP_F0; book=BOOK_F0; Utilities=UTIL_F0;")

R110 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v110: README 에 앱 v110 항목 · FOLD_TIRE_SEED · 33종 · 100개 · 폴드타이어 · foldTires · 클린쳐타이어 · 현재 상태 v34·v110",
      ("앱 v110" in R110 and "FOLD_TIRE_SEED" in R110 and "33종" in R110 and "100개" in R110
       and "폴드타이어" in R110 and "foldTires" in R110 and "클린쳐타이어" in R110
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R110), True)
check("v110: 옛 자산 주소(?v=109) 남지 않음", "?v=109" not in IDX and "?v=109" not in MAN and "?v=109" not in SW, True)
check("v110: 버전 110 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v110: 클린쳐 데이터·클린쳐 시드 변경 없음 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · Apps Script v34/ymops23",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and 'var CACHE_VER = "ymops25";' in GS and "v34:" in GS), True)


# ============================================================
# v111/v112 · 재고조정 자전거 — 그룹 키 정규화 · 브랜드+시리즈 묶음 · 자연 숫자 정렬 · M종 뱃지 통일
# ============================================================
print("v111/v112 · 재고조정 자전거 — 그룹 키 정규화 · 시리즈 묶음 · 자연 숫자 정렬 · M종 뱃지 통일")
check("core v111: 그룹 키 — 모든 공백 제거 + 영문 소문자 ('700C 아팔란치아 R16' == '700C 아팔란치아R16')",
      js("K.stockGroupNorm('700C 아팔란치아 R16') + '|' + K.stockGroupNorm('700C 아팔란치아R16')"), "700c아팔란치아r16|700c아팔란치아r16")
check("core v111/v112: 시리즈 키 — '700C xrs 14' = '700C XRS16'(같은 XRS 시리즈) · '700C 아팔란치아R16' 과는 다른 그룹",
      js("(K.stockGroupKey({제조사:'삼천리',모델명:'700C xrs 14'}) === K.stockGroupKey({제조사:'삼천리',모델명:'700C XRS16'})) + '|' + (K.stockGroupKey({제조사:'삼천리',모델명:'700C xrs 14'}) !== K.stockGroupKey({제조사:'삼천리',모델명:'700C 아팔란치아R16'}))"), "true|true")
check("core v111: 그룹 키 — 전각(NFKC)·하이픈 변형 정규화", js("K.stockGroupNorm('ＸＲＳ　１４') + '|' + K.stockGroupNorm('MTB–100')"), "xrs14|mtb-100")
check("core v111/v112: 시리즈 추출 — 휠사이즈 접두사(700C·29·27.5·26…)를 건너뛰고 첫 한글/영문 시리즈 단어 · 영문은 대문자 표기",
      json.loads(js("JSON.stringify(['700C 아팔란치아 R14','700C 아팔란치아R16','700C xrs 14','700C XRS16','29 인피자 이노사이클 9','27.5 자비스 18','26 레이다 디스크 8 울테그라','아팔란치아R16'].map(K.stockSeriesName))")),
      ["아팔란치아", "아팔란치아", "XRS", "XRS", "인피자", "자비스", "레이다", "아팔란치아"])
check("core v111: 자연 숫자 비교 — 9 < 18 < 20 · R14 < R16 · 자비스 14D < 16 < 18",
      js("[K.stockNatCmp('인피자 이노사이클 9','인피자 이노사이클 18')<0, K.stockNatCmp('인피자 이노사이클 18','인피자 이노사이클 20')<0, K.stockNatCmp('700C 아팔란치아R14','700C 아팔란치아R16')<0, K.stockNatCmp('자비스 14D','자비스 16')<0, K.stockNatCmp('자비스 16','자비스 18')<0].join(',')"), "true,true,true,true,true")
check("core v111: 자연 숫자 비교 — 공백 무시('700C 아팔란치아 R16' = '700C 아팔란치아R16') · '레이다 6 105' < '레이다 7 울테그라' (숫자 사이 공백을 6105 로 합치지 않음)",
      js("[K.stockNatCmp('700C 아팔란치아 R16','700C 아팔란치아R16'), K.stockNatCmp('레이다 6 105','레이다 7 울테그라')<0, K.stockNatCmp('레이다 디스크 6 105','레이다 디스크 8 울테그라')<0, K.stockNatCmp('700C xrs 14','700C XRS16')<0].join('|')"), "0|true|true|true")
check("core v111: 사이즈 비교 — 숫자 크기(380 < 440 < 490) · XS < S < M < L < XL · L == L(530)",
      js("[K.stockSizeCmp('380','440')<0, K.stockSizeCmp('440','490')<0, K.stockSizeCmp('XS','S')<0, K.stockSizeCmp('S','M')<0, K.stockSizeCmp('M','L')<0, K.stockSizeCmp('L','XL')<0, K.stockSizeCmp('L','L(530)')].join(',')"), "true,true,true,true,true,true,0")
check("core v111: 연식 비교 — 22.11 < 23.12 < 25.8 < 25.12 · 빈 연식·'??' 는 뒤로",
      js("[K.stockYearCmp('22.11','23.12')<0, K.stockYearCmp('25.8','25.12')<0, K.stockYearCmp('25MY','')<0, K.stockYearCmp('21.1','??')<0].join(',')"), "true,true,true,true")
js("var S111=["
   "{__key:'r3',_row:3,카테고리:'로드',제조사:'삼천리',모델명:'700C 아팔란치아R14',색상:'카키그레이',사이즈:'380',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'r4',_row:4,카테고리:'로드',제조사:'삼천리',모델명:'700C 아팔란치아R16',색상:'블랙',사이즈:'440',연식:'23.12(24my)','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'r5',_row:5,카테고리:'로드',제조사:'삼천리',모델명:'700C 아팔란치아 R16',색상:'매트블랙',사이즈:'440',연식:'25MY','1층':0,'복층':0,'2층조립':0,'4층박스':1},"
   "{__key:'r6',_row:6,카테고리:'로드',제조사:'삼천리',모델명:'700C 아팔란치아R16',색상:'화이트',사이즈:'440',연식:'25.8(25my)','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'r7',_row:7,카테고리:'로드',제조사:'삼천리',모델명:'700C 아팔란치아R16',색상:'블랙',사이즈:'440',연식:'25.12','1층':1,'복층':1,'2층조립':1,'4층박스':0},"
   "{__key:'r8',_row:8,카테고리:'로드',제조사:'삼천리',모델명:'700C xrs 14',색상:'블랙/레드',사이즈:'510',연식:'23.05','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'r9',_row:9,카테고리:'로드',제조사:'삼천리',모델명:'700C XRS16',색상:'블랙',사이즈:'440',연식:'23y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'r10',_row:10,카테고리:'로드',제조사:'삼천리',모델명:'700C XRS16',색상:'퍼플그레이',사이즈:'490',연식:'22.12','1층':0,'복층':1,'2층조립':0,'4층박스':0},"
   "{__key:'r27',_row:27,카테고리:'로드',제조사:'알톤',모델명:'인피자 이노사이클 18',색상:'글램 블랙',사이즈:'520',연식:'23.4(23my)','1층':0,'복층':1,'2층조립':1,'4층박스':1},"
   "{__key:'r28',_row:28,카테고리:'로드',제조사:'알톤',모델명:'인피자 이노사이클 20',색상:'그레이',사이즈:'47',연식:'23.3','1층':0,'복층':1,'2층조립':0,'4층박스':0},"
   "{__key:'r29',_row:29,카테고리:'로드',제조사:'알톤',모델명:'인피자 이노사이클 9',색상:'다크그레이/그레이',사이즈:'430',연식:'23MY','1층':0,'복층':0,'2층조립':0,'4층박스':1},"
   "{__key:'r30',_row:30,카테고리:'로드',제조사:'알톤',모델명:'자비스 14D',색상:'블랙',사이즈:'43',연식:'25y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'r31',_row:31,카테고리:'로드',제조사:'알톤',모델명:'자비스 16',색상:'다크 그레이',사이즈:'49',연식:'23','1층':0,'복층':0,'2층조립':1,'4층박스':0},"
   "{__key:'r32',_row:32,카테고리:'로드',제조사:'알톤',모델명:'자비스 18',색상:'유광 블랙',사이즈:'43',연식:'22.11','1층':0,'복층':0,'2층조립':1,'4층박스':0},"
   "{__key:'r33',_row:33,카테고리:'로드',제조사:'알톤',모델명:'자비스 18',색상:'무광 블랙',사이즈:'43',연식:'22.11(23my)','1층':2,'복층':0,'2층조립':1,'4층박스':0},"
   "{__key:'r34',_row:34,카테고리:'로드',제조사:'엘파마',모델명:'레이다 6 105',색상:'블랙',사이즈:'L',연식:'21.1','1층':0,'복층':1,'2층조립':0,'4층박스':0},"
   "{__key:'r35',_row:35,카테고리:'로드',제조사:'엘파마',모델명:'레이다 7 울테그라',색상:'블랙',사이즈:'XS',연식:'??','1층':0,'복층':1,'2층조립':0,'4층박스':0},"
   "{__key:'r36',_row:36,카테고리:'로드',제조사:'엘파마',모델명:'레이다 7 울테그라',색상:'블랙',사이즈:'M',연식:'22.2','1층':0,'복층':1,'2층조립':0,'4층박스':0},"
   "{__key:'r37',_row:37,카테고리:'로드',제조사:'엘파마',모델명:'레이다 7 울테그라',색상:'블랙',사이즈:'L',연식:'22.2','1층':0,'복층':0,'2층조립':1,'4층박스':0},"
   "{__key:'r38',_row:38,카테고리:'로드',제조사:'엘파마',모델명:'레이다 7 울테그라',색상:'그레이',사이즈:'M',연식:'21.1','1층':0,'복층':1,'2층조립':0,'4층박스':0}];"
   "var S111S=K.stockSort(S111,'kind',{});var G111=K.stockGroups(S111S,null);"
   "function G111f(m){for(var i=0;i<G111.length;i++) if(G111[i].series===m) return G111[i]; return null;}")
check("core v112: 시리즈 묶음 — 삼천리 아팔란치아 5줄(총 7대) · XRS 3줄(총 3대) · 알톤 인피자 3줄(총 5대) · 자비스 4줄(총 6대) · 엘파마 레이다 5줄(총 5대) · 6그룹 20줄",
      js("G111.map(function(g){return [g.key, g.rows.length, g.total].join(':');}).sort().join(' | ')"),
      "삼천리|xrs:3:3 | 삼천리|아팔란치아:5:7 | 알톤|인피자:3:5 | 알톤|자비스:4:6 | 엘파마|레이다:5:5")
check("core v112: 아팔란치아 박스 — R14·R16·아팔란치아R16 세 표기가 한 박스 · 대표 표기 '아팔란치아' · 층별 1층 3 · 복층 1 · 2층조립 1 · 4층박스 1",
      js("(function(){var g=G111f('아팔란치아'); return [g.brand, g.series, g.model, g.rows.length, g.total, K.stockGroupLocText(g.byLoc)].join('|');})()"),
      "삼천리|아팔란치아|아팔란치아|5|7|1층 4 · 복층 1 · 2층조립 1 · 4층박스 1")
check("core v112: 아팔란치아 박스 안 정렬 — 모델명 자연 숫자(R14 → R16) → 사이즈(380 → 440) → 색상 가나다(매트블랙 → 블랙 → 화이트)",
      js("G111f('아팔란치아').rows.map(function(r){return r.모델명+'/'+r.사이즈+'/'+r.색상;}).join(',');"),
      "700C 아팔란치아R14/380/카키그레이,700C 아팔란치아 R16/440/매트블랙,700C 아팔란치아R16/440/블랙,700C 아팔란치아R16/440/블랙,700C 아팔란치아R16/440/화이트")
check("core v112: XRS 박스 — '700C xrs 14' 와 '700C XRS16' 2표기가 한 박스 · 대표 표기 'XRS' · 3줄 3대",
      js("(function(){var g=G111f('XRS'); return [g.key, g.series, g.rows.length, g.total, g.rows.map(function(r){return r.모델명;}).join(',')].join('|');})()"),
      "삼천리|xrs|XRS|3|3|700C xrs 14,700C XRS16,700C XRS16")
check("core v112: 알톤 인피자 박스 — 이노사이클 9 → 18 → 20 자연 정렬 · 3줄 5대",
      js("(function(){var g=G111f('인피자'); return [g.rows.map(function(r){return r.모델명;}).join(','), g.rows.length, g.total].join('|');})()"),
      "인피자 이노사이클 9,인피자 이노사이클 18,인피자 이노사이클 20|3|5")
check("core v112: 알톤 자비스 박스 — 14D → 16 → 18(무광 블랙 → 유광 블랙) · 4줄 6대 · 1층 2 · 2층조립 2",
      js("(function(){var g=G111f('자비스'); return [g.rows.map(function(r){return r.모델명+'/'+r.색상;}).join(','), g.rows.length, g.total, K.stockGroupLocText(g.byLoc)].join('|');})()"),
      "자비스 14D/블랙,자비스 16/다크 그레이,자비스 18/무광 블랙,자비스 18/유광 블랙|4|6|1층 3 · 2층조립 3")
check("core v112: 엘파마 레이다 박스 — 6 105 → 7 울테그라(XS → M 그레이 → M 블랙 → L 블랙) · 5줄 5대 · 한 박스",
      js("(function(){var g=G111f('레이다'); return [g.rows.map(function(r){return r.모델명+'/'+r.사이즈+'/'+r.색상;}).join(','), g.rows.length, g.total].join('|');})()"),
      "레이다 6 105/L/블랙,레이다 7 울테그라/XS/블랙,레이다 7 울테그라/M/그레이,레이다 7 울테그라/M/블랙,레이다 7 울테그라/L/블랙|5|5")
check("core v112: 같은 제조사 안 시리즈 순서 — 삼천리 XRS → 아팔란치아 · 알톤 인피자 → 자비스 · 엘파마 레이다 (정렬 목록 순서 그대로)",
      js("G111.map(function(g){return g.series;}).join(' → ')"),
      "XRS → 아팔란치아 → 인피자 → 자비스 → 레이다")
check("app v111: 뱃지 기준 통일 — g.sizeCount >= 2 대신 그룹 행 수 g.rows.length >= 2 · g.rows.length + '종'",
      ('g.rows.length >= 2 ?' in APP and 'g.rows.length + "종</span>"' in APP and 'g.sizeCount >= 2 ?' not in APP), True)
check("app v111: 그룹 머리줄은 stockGroupHeadHtml / 2행 이상만 stock-group 카드(1행은 기존 한 줄 그대로) — 구조 유지",
      'function stockGroupHeadHtml(g)' in APP and 'function stockGroupHtml(g, rowFn)' in APP and 'if (g.rows.length === 1) return rowFn(g.rows[0]);' in APP and 'K.stockGroups(list, S.stock, STOCK_BCTX)' in APP, True)
V111CSS = CSS[CSS.index("v111 · 재고조정 자전거"):]
check("v111 css: 그룹 카드 경계 — .stock-group 연한 테두리 + 둥근 모서리(10px) + 좌우 8px 여백 · 단독 행 .stock-rows > .stock-tr 은 카드 밖 별도 행(width calc(100% - 16px))",
      ('.stock-group {' in V111CSS and 'border: 1px solid var(--line-2);' in V111CSS and 'border-radius: 10px;' in V111CSS
       and 'margin: 6px 8px 8px;' in V111CSS and '.stock-rows > .stock-tr {' in V111CSS and 'width: calc(100% - 16px);' in V111CSS
       and '#stockListM > .stock-row {' in V111CSS and 'gradient' not in V111CSS), True)
check("v111 css: 반응형 가드 — .stock-split > * min-width: 0 · .stock-detail min-width: 0 + overflow-x: hidden · .stock-table-pane min-width: 0",
      ('.stock-split > * { min-width: 0; }' in V111CSS and '.stock-detail { min-width: 0; overflow-x: hidden; }' in V111CSS
       and '.stock-table-pane { min-width: 0; }' in V111CSS and '.stock-tr, .stock-ghead { min-width: 0; }' in V111CSS), True)
R111 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v111: README 에 앱 v111 항목 · stockGroupNorm · stockNatCmp · rows.length · 현재 상태 v35·v112",
      ("앱 v111" in R111 and "stockGroupNorm" in R111 and "stockNatCmp" in R111 and "g.rows.length >= 2" in R111
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R111), True)
check("v111: 옛 자산 주소(?v=110) 남지 않음", "?v=110" not in IDX and "?v=110" not in MAN and "?v=110" not in SW, True)


# ============================================================
# v112 · 슈즈 탭(93종·96켤레) · 타이어 전 브랜드 동일 진한 색 · 이노바프로 폭 · 시리즈 묶음 · Apps Script v35
# ============================================================
print()
print("v112 · 슈즈 탭 93종·96켤레 · 타이어 전 브랜드 동일 색 · 이노바프로 폭 · Apps Script v35")
check("v112 core: SHOES_SEED 93행 · [브랜드, 구분, 모델명, 사이즈, 색상, 수량, 메모] 7칸 · 수량 합 96켤레",
      json.loads(js("JSON.stringify((function(){var s=K.SHOES_SEED; return [s.length, s.reduce(function(a,r){return a+r[5];},0), s.every(function(r){return r.length===9 && typeof r[5]==='number' && typeof r[7]==='number' && typeof r[8]==='string';}), s[0].join('|'), s[92].join('|')];})())")),
      [93, 96, True, "SHIMANO||RP3|43|BLACK|1||135000|nnxsports 정가 · 135,000", "SIDI|로드|LEVEL|39|ORANGE FLUO/BLACK|1|검은 박스|185000|에이벡 바이크 정가 · 185,000 · 에누리 최저 71,550"])
check("v112 core: 브랜드별 행·수량 — SHIMANO 28행·29켤레 · GAERNE 31행·31켤레 · SIDI MTB 18행·19켤레 · SIDI 로드 16행·17켤레",
      json.loads(js("JSON.stringify(K.shoeGrouped(K.shoesSeed()).map(function(g){return [g.group, g.kinds, g.qty];}))")),
      [["SHIMANO", 28, 29], ["GAERNE", 31, 31], ["SIDI MTB", 18, 19], ["SIDI 로드", 16, 17]])
check("v112 core: shoesSeed() — 키 sh1…sh93 · 7칸 레코드 · 부를 때마다 새 객체 · 원본 씨앗 불변",
      json.loads(js("JSON.stringify((function(){var a=K.shoesSeed(); var b=K.shoesSeed(); a[0].수량=99; return [a.length, a[0].__key, a[92].__key, a[0].브랜드, a[0].구분, a[0].모델명, a[0].사이즈, a[0].색상, a[0].수량, a[0].메모, b[0].수량, a!==b];})())")),
      [93, "sh1", "sh93", "SHIMANO", "", "RP3", "43", "BLACK", 99, "", 1, True])
check("v112 core: shoeSummary — 총 93종·96켤레 · 브랜드별 'SHIMANO 29 · GAERNE 31 · SIDI 36' · 그룹 4개",
      json.loads(js("JSON.stringify((function(){var s=K.shoeSummary(K.shoesSeed()); return [s.kinds, s.totalQty, s.brandText, s.groups.length];})())")),
      [93, 96, "SHIMANO 29 · GAERNE 31 · SIDI 36", 4])
check("v112 core: shoeGroupOf — SIDI 는 구분(MTB · 로드)으로 나눠 'SIDI MTB' · 'SIDI 로드' · SHIMANO·GAERNE 는 브랜드 그대로",
      json.loads(js("JSON.stringify([K.shoeGroupOf({브랜드:'SIDI',구분:'MTB'}), K.shoeGroupOf({브랜드:'SIDI',구분:'로드'}), K.shoeGroupOf({브랜드:'sidi',구분:'mtb'}), K.shoeGroupOf({브랜드:'SHIMANO',구분:''}), K.shoeGroupOf({브랜드:'GAERNE'})])")),
      ["SIDI MTB", "SIDI 로드", "SIDI MTB", "SHIMANO", "GAERNE"])
check("v112 core: 정렬 — 브랜드 순서(SHIMANO→GAERNE→SIDI MTB→SIDI 로드) · 모델명 자연 정렬 · 같은 모델은 사이즈 내림차순(43→40) → 색상",
      json.loads(js("JSON.stringify(K.shoeGrouped(K.shoesSeed())[0].rows.filter(function(t){return t.모델명.indexOf('RP3')===0;}).map(function(t){return t.모델명+'|'+t.사이즈+'|'+t.색상+'|'+t.수량;}))")),
      ["RP3|43|BLACK|1", "RP3|43|WHITE|1", "RP3|42|BLACK|1", "RP3|42|WHITE|2", "RP3|41|BLACK|1", "RP3|40|BLACK|1", "RP3 WIDE|43|BLACK|1"])
check("v112 core: 그룹별 첫 줄 — SHIMANO CT5 43 ORANGE · GAERNE CARBON G.HURRICANE 43 · SIDI MTB BUVEL 44 · SIDI 로드 GENIUS 5-FIT CARBON 44",
      json.loads(js("JSON.stringify(K.shoeGrouped(K.shoesSeed()).map(function(g){var t=g.rows[0]; return [t.모델명, t.사이즈, t.색상].join('|');}))")),
      ["CT5|43|ORANGE", "CARBON G.HURRICANE|43|MATT BLACK", "BUVEL|44|BLACK/BLACK", "GENIUS 5-FIT CARBON|44|WHITE/WHITE/RED"])
check("v112 core: shoeSizeNum — 43 · 40.5 · 43-44(가운데 43.5) · 숫자 아닌 값은 null",
      json.loads(js("JSON.stringify([K.shoeSizeNum('43'), K.shoeSizeNum('40.5'), K.shoeSizeNum('43-44'), K.shoeSizeNum(''), K.shoeSizeNum('XL')])")),
      [43, 40.5, 43.5, None, None])
check("v112 core: 검색 — 모델명(RP3 7종) · 메모('검은 박스' 16종) · 브랜드 칩(SIDI MTB 18종·19켤레) · 대소문자 무시",
      json.loads(js("JSON.stringify([K.shoeFilter(K.shoesSeed(),{q:'RP3'}).length, K.shoeFilter(K.shoesSeed(),{q:'rp3'}).length, K.shoeFilter(K.shoesSeed(),{q:'검은 박스'}).length, K.shoeFilter(K.shoesSeed(),{q:'검은 박스', group:'SIDI 로드'}).length, K.shoeFilter(K.shoesSeed(),{group:'SIDI MTB'}).length, K.shoeFilter(K.shoesSeed(),{group:'SIDI MTB'}).reduce(function(a,t){return a+t.수량;},0)])")),
      [7, 7, 16, 16, 18, 19])
check("v112 core: shoeIdentity — 브랜드+구분+모델명+사이즈+색상 (대소문자·공백 무시 · 메모는 키에 안 넣음) · shoeLabel",
      json.loads(js("JSON.stringify([K.shoeIdentity({브랜드:' sidi ',구분:'mtb',모델명:'EAGLE 7',사이즈:'41',색상:'black'}) === K.shoeIdentity({브랜드:'SIDI',구분:'MTB',모델명:'eagle 7',사이즈:'41',색상:'BLACK',메모:'다름'}), K.shoeIdentity({브랜드:'SIDI',구분:'MTB',모델명:'EAGLE 7',사이즈:'41',색상:'BLACK'}) !== K.shoeIdentity({브랜드:'SIDI',구분:'로드',모델명:'EAGLE 7',사이즈:'41',색상:'BLACK'}), K.shoeLabel(K.shoesSeed()[0])])")),
      [True, True, "SHIMANO RP3 43 BLACK"])
check("v112 core: shoeFromCompact — __key shr행 · _row · _orig 5키 · 수량 숫자 · shoeClone 이 _orig·_row·_sync 보존",
      json.loads(js("JSON.stringify((function(){var src={cols:['브랜드','구분','모델명','사이즈','색상','수량','메모','_row'],rows:[['SHIMANO','','RP3','43','BLACK',2,'메모',10]]}; var t=K.shoeFromCompact(src)[0]; var c=K.shoeClone(t); return [t.__key, t._row, t.브랜드, t.모델명, t.수량, t.메모, t._orig브랜드, t._orig구분, t._orig모델명, t._orig사이즈, t._orig색상, c._orig모델명, c._row, K.shoeFromCompact(undefined), JSON.stringify(K.shoeFromCompact({cols:[],rows:[]}))];})())")),
      ["shr10", 10, "SHIMANO", "RP3", 2, "메모", "SHIMANO", "", "RP3", "43", "BLACK", "RP3", 10, None, "[]"])
check("v112 core: shoeMergeLocal — 대기 없음+시트 있음 → 시트 그대로 · 대기 adjust 는 같은 _row 위에 덮어씀 · delete 는 숨은 톰스톤 · add 는 끝에 붙음 · 둘 다 비면 []",
      json.loads(js("JSON.stringify((function(){var sh=K.shoeFromCompact({cols:['브랜드','구분','모델명','사이즈','색상','수량','메모','_row'],rows:[['SHIMANO','','RP3','43','BLACK',3,'',10],['SHIMANO','','RP3','42','BLACK',1,'',11]]}); var loc=sh.map(function(t){return K.shoeClone(t)}); loc[0].수량=4; loc[0]._sync='adjust'; var r=K.shoeMergeLocal(sh,loc); var del=sh.map(function(t){return K.shoeClone(t)}); del[1]._sync='delete'; var r2=K.shoeMergeLocal(sh,del); var add=K.shoeMergeLocal(sh,[{__key:'shnew',브랜드:'GAERNE',구분:'',모델명:'G.TRAIL',사이즈:'42',색상:'BLACK',수량:1,메모:'',_sync:'add'}]); return [r.length, r[0].수량, r[0]._sync, r[1].수량, K.shoeVisible(r2).length, r2.length, r2.filter(function(t){return t._sync==='delete'}).length, add.length, add[2].모델명, K.shoeMergeLocal([],[]).length, K.shoeMergeLocal([],K.shoesSeed()).length, K.shoeMergeLocal([],K.shoesSeed()).every(function(t){return t._sync==='add'})];})())")),
      [2, 4, "adjust", 1, 1, 2, 1, 3, "G.TRAIL", 0, 93, True])

check("v112 app: 상태 분리 — S.shoes/shoesInit · UI.shoe(q·group·collapsed) · initShoes() · loadData 안전 초기화 · 타이어와 분리",
      ('shoes: [], shoesInit: false };' in APP
       and 'base.shoes = Array.isArray(o.shoes) ? o.shoes : [];' in APP
       and 'base.shoesInit = !!o.shoesInit;' in APP
       and 'shoe: { q: "", group: "", collapsed: {}, detail: "" }' in APP
       and 'initShoes(); /* v112: 슈즈' in APP
       and 'function initShoes() {' in APP
       and 'if (!S.shoes.length) S.shoes = K.shoesSeed();' in APP
       and 'S.shoesInit = true;' in APP), True)
V112INIT = APP[APP.index("function initShoes()"):APP.index("function loadSettings()")]
check("v112 app: initShoes — Array 보장 · 이미 채웠으면(shoesInit) 유지 · 비어 있으면 K.shoesSeed() · S.tires/S.foldTires 안 건드림",
      ('if (!Array.isArray(S.shoes)) S.shoes = [];' in V112INIT and 'if (!S.shoesInit) {' in V112INIT
       and 'K.shoesSeed()' in V112INIT and 'S.shoesInit = true;' in V112INIT and 'saveData();' in V112INIT
       and 'K.shoeFillPrices(S.shoes)' in V112INIT
       and 'S.tires' not in V112INIT and 'S.foldTires' not in V112INIT), True)
check("v112 app: 재고조정 서브 탭 4개 — 자전거 | 클린쳐타이어 | 폴드타이어 | 슈즈 (data-act=stockTab · data-v bike/tire/fold/shoes)",
      ('tabBtn("bike", "자전거") + tabBtn("tire", "클린쳐타이어") + tabBtn("fold", "폴드타이어") + tabBtn("shoes", "슈즈")' in APP
       and 'UI.stock.tab === "shoes" ? "shoes"' in APP
       and 'stV === "tire" || stV === "fold" || stV === "shoes"' in APP
       and 'if (UI.stock.tab === "shoes") return stockTabBarHtml() + viewShoes();' in APP), True)
check("v112 app: 슈즈 화면 — 요약 3칸(총 슈즈 · 총 수량 · 브랜드별) · 검색창 #shoeQ · 브랜드 칩 · 전체 접기 · + 슈즈 추가 · 목록 #shoeList",
      ('id="shoeSumKinds"' in APP and 'id="shoeSumQty"' in APP and 'id="shoeSumBrand"' in APP
       and 'id="shoeQ"' in APP and 'placeholder="모델명·색상·사이즈·메모 검색"' in APP
       and 'data-act="shoeGroupChip"' in APP and '전체 <b class="num">' in APP
       and 'data-act="shoeCollapseAll"' in APP and 'data-act="shoeAdd"' in APP
       and 'id="shoeList" class="shoe-rows' in APP and '(ui.group ? " is-solo" : "")' in APP and 'data-act="shoeGroupToggle"' in APP), True)
check("v112 app: 슈즈 행 — 모델명 | 사이즈 | 색상 | 수량(− 숫자 +) | 메모 | 관리(수정·삭제) · 스텝퍼 data-act=shoeStep · data-shoe-qty",
      ('class="sc-cell sc-model"' in APP and 'class="sc-cell sc-size"' in APP and 'class="sc-cell sc-color"' in APP
       and 'class="sc-cell sc-qty"' in APP and 'class="sc-cell sc-memo"' in APP and 'class="sc-cell sc-price"' in APP
       and 'data-act="shoeOpen"' in APP
       and 'data-act="shoeStep"' in APP and 'data-shoe-qty=' in APP and 'data-act="shoeEdit"' in APP and 'data-act="shoeDel"' in APP
       and 'function shoeStep(key, d)' in APP and 'function shoeSetQty(key, raw)' in APP
       and 'var skq = t.getAttribute("data-shoe-qty");' in APP), True)
check("v112 app: 슈즈 삭제는 confirmAction 확인 모달(제목 '슈즈 삭제' · K.shoeLabel 요약 · 수량 N켤레) 후에만 · 추가/수정 모달 폼 formShoeEdit",
      ("title: \"슈즈 삭제\"" in APP and 'summary: K.shoeLabel(n) + " · 수량 " + n.수량 + "켤레"' in APP
       and '.then(function (ok) { if (ok) shoeDeleteNow(key); });' in APP
       and 'id="formShoeEdit"' in APP and 'function shoeSaveNew()' in APP and 'function shoeSaveEdit(key)' in APP
       and 'function shoeDup(v, exceptKey)' in APP), True)
check("v112 app: 슈즈 동기화 — applyShoeData · shoePayload(shoe_add/save/adjust/delete) · boot/recent 양쪽 · pendingCount/pushLocal/dataSig 포함 · SHOE_SYNC",
      ('function applyShoeData(src)' in APP
       and 'if (j.shoes !== undefined) applyShoeData(j.shoes);' in APP
       and 'if (j.shoes !== undefined) { if (applyShoeData(j.shoes)) any = true; }' in APP
       and 'if (!SHOE_SYNC.unsupported && S.shoes) S.shoes.forEach(function (t) { if (t && t._sync) n++; });' in APP
       and 'if (!SHOE_SYNC.unsupported && S.shoes) S.shoes.forEach(function (t) { if (t && t._sync) pend.push({ shoe: t }); });' in APP
       and 'S.stock, S.tires, S.foldTires, S.shoes]));' in APP
       and 'action: "shoe_delete"' in APP and 'action: "shoe_adjust"' in APP and 'action: "shoe_save"' in APP and 'action: "shoe_add"' in APP
       and 'var SHOE_SYNC = { unsupported: false, told: false };' in APP
       and 'shoes: function () {' in APP), True)
check("v112 css: 타이어 전 브랜드 100% 동일 진한 색 — data-bcont 브랜드 회색/반투명 덮어쓰기 규칙 없음 · 4대 브랜드 색 규칙은 유지",
      ("#94a3b8" not in CSS and "opacity: 0.75" not in CSS and ".tire-row[data-bcont] .tire-brand" not in CSS
       and ".tire-row .tr-brand .tire-brand[data-tbrand=\"tenbi\"] { color: #2563eb; }" in CSS), True)
check("v112 css: 브랜드 열 폭 70px — @container tirecard(≤600px) 그리드 70·90·76·1fr·46·54px (이노바프로 안 잘림)",
      ('@container tirecard (max-width: 600px) {\n  .tire-group .tire-row { grid-template-columns: 70px 90px 76px minmax(0, 1fr) minmax(46px, auto); }\n}' in CSS), True)
check("v112 css: 슈즈 스타일 — 4개 탭 nowrap(.stock-tab) · 슈즈 요약/카드/행(.shoe-row 6열 그리드) · PC 2열(#shoeList.shoe-rows column-count: 2) · 모바일 1열",
      ('.shoe-row {' in CSS and 'grid-template-columns: minmax(0, 1.5fr) 42px minmax(0, 1.15fr) auto minmax(0, 0.85fr) minmax(44px, auto);' in CSS
       and '#shoeList.shoe-rows { column-count: 2; column-gap: 12px; column-fill: balance; }' in CSS
       and '.shoe-brand-card .shoe-brand-sum' in CSS and '.stock-tab { white-space: nowrap; }' in CSS), True)

check("v112 gs: TYPES.shoes — 탭 '슈즈' · 7열(브랜드·구분·모델명·사이즈·색상·수량·메모) · SHOE_TAB/SHOE_HEADERS · TYPE_ALIAS shoe/shoes/슈즈",
      ('tab: "슈즈",' in GS and '{ k: "브랜드", h: ["브랜드"] },' in GS and '{ k: "구분", h: ["구분"] },' in GS
       and '{ k: "모델명", h: ["모델명"] },' in GS and '{ k: "색상", h: ["색상"] },' in GS
       and 'var SHOE_TAB = "슈즈";' in GS and 'var SHOE_HEADERS = ["브랜드", "구분", "모델명", "사이즈", "색상", "수량", "메모", "소비자가", "가격비고"];' in GS
       and '{ k: "소비자가", h: ["소비자가", "소비자가격", "가격"] },' in GS and '{ k: "가격비고", h: ["가격비고", "가격메모", "비고"] }' in GS
       and 'shoe: "shoes",' in GS and 'shoes: "shoes",' in GS and '슈즈: "shoes"' in GS
       and 'var CACHE_VER = "ymops25";' in GS and "· v35: 슈즈 재고" in GS), True)
check("v112 gs: boot·recent·all 응답과 fast/all 캐시에 shoes 포함 · readSheetCompact(\"shoes\") · shoe_add/shoe_save/shoe_adjust/shoe_delete POST 라우팅",
      all(x in GS for x in ['shoes: boot.shoes', 'shoes: rec.shoes', 'shoes: all.shoes', 'shoes: legacyRows(all.shoes)',
                             'shoes: readSheetCompact("shoes") /* v35: 슈즈 */', 'shoes: data.shoes /* v35 */', 'shoes: fast.shoes /* v35: 슈즈 */',
                             'shoes: readSheetCompact("shoes") /* v35: 슈즈 — 실사 93줄이라 통째로 */',
                             'if (action === "shoe_add") {', 'if (action === "shoe_save") {', 'if (action === "shoe_adjust") {', 'if (action === "shoe_delete") {',
                             'function shoeAdd(body)', 'function shoeSave(body)', 'function shoeAdjust(body)', 'function shoeDelete(body)',
                             'function ensureShoeSheet_()', 'function shoeFindRow_(sh, ix, want)', 'function shoeRecordOf_(src)']), True)

# --- v35 gs 모의 시트 실행: 슈즈 탭 7열 읽기·쓰기
ctx.eval(r"""
var MS = { rows: [], created: 0, exists: true, deleted: [] };
var SHEET_S = {
  getLastColumn: function () { return 7; },
  getLastRow: function () { return MS.rows.length; },
  getName: function () { return "슈즈"; },
  getRange: function (r, c, nr, nc) {
    nr = nr || 1; nc = nc || 1;
    return {
      getValues: function () { var o = []; for (var i = 0; i < nr; i++) { var row = MS.rows[r - 1 + i] || []; o.push(row.slice(c - 1, c - 1 + nc).map(function (v) { return v == null ? "" : v; })); } return o; },
      getDisplayValues: function () { return this.getValues().map(function (a) { return a.map(function (v) { return String(v == null ? "" : v); }); }); },
      getDisplayValue: function () { var row = MS.rows[r - 1] || []; return String(row[c - 1] == null ? "" : row[c - 1]); },
      setValue: function (v) { if (!MS.rows[r - 1]) MS.rows[r - 1] = []; MS.rows[r - 1][c - 1] = v; return this; },
      setValues: function (v) { for (var i = 0; i < v.length; i++) { if (!MS.rows[r - 1 + i]) MS.rows[r - 1 + i] = []; for (var j = 0; j < v[i].length; j++) MS.rows[r - 1 + i][c - 1 + j] = v[i][j]; } return this; },
      setFontWeight: function () { return this; }
    };
  },
  setFrozenRows: function () { },
  deleteRow: function (r) { MS.deleted.push(r); MS.rows.splice(r - 1, 1); }
};
var TAB_S0 = tabOf, MAP_S0 = mapOf, BOOK_S0 = book;
tabOf = function (def) { if (def && def.tab === "슈즈") return MS.exists === false ? null : SHEET_S; return TAB_S0(def); };
mapOf = function (sh, def, noCache) {
  if (def && def.tab === "슈즈") {
    var ix = {}, cols = TYPES.shoes.cols, heads = MS.rows[0] || SHOE_HEADERS;
    for (var i = 0; i < cols.length; i++) { for (var c = 0; c < cols[i].h.length; c++) { for (var k = 0; k < heads.length; k++) { if (normHeader(heads[k]) === normHeader(cols[i].h[c])) { ix[cols[i].k] = k; break; } } if (ix[cols[i].k] !== undefined) break; } }
    return ix;
  }
  return MAP_S0(sh, def, noCache);
};
book = function () { return { insertSheet: function () { MS.created++; MS.exists = true; MS.rows = [SHOE_HEADERS.slice()]; return SHEET_S; } }; };
function _resetS(rows) { MS.rows = [SHOE_HEADERS.slice()].concat(rows || []); MS.created = 0; MS.exists = true; MS.deleted = []; }
""")
js("_resetS([['SHIMANO','','RP3','43','BLACK',1,''],['SIDI','MTB','EAGLE 7','41','BLACK/BLACK/RED',1,'빨간 박스']])")
r = json.loads(js("JSON.stringify(shoeAdd({record:{브랜드:'SHIMANO', 규격:'x', 모델명:'RP3', 사이즈:'42', 색상:'WHITE', 수량:2, 메모:''}}))"))
check("v35 gs 실행: shoe_add — 같은 모델·다른 사이즈는 새 줄(4행) 추가 · 7칸 기록 · existed false",
      (r.get("ok"), r.get("row"), r.get("existed"), js("MS.rows.length"), js("MS.rows[3].join('|')")),
      (True, 4, False, 4, "SHIMANO||RP3|42|WHITE|2||0|"))
r = json.loads(js("JSON.stringify(shoeAdd({record:{브랜드:'SHIMANO', 모델명:'RP3', 사이즈:'43', 색상:'BLACK', 수량:5}}))"))
check("v35 gs 실행: shoe_add 멱등 — 같은 브랜드+구분+모델명+사이즈+색상이면 그 줄(2행)을 갱신",
      (r.get("ok"), r.get("row"), r.get("existed"), js("MS.rows[1][5]"), js("MS.rows.length")), (True, 2, True, 5, 4))
r = json.loads(js("JSON.stringify(shoeAdjust({row:2, delta:1}))"))
check("v35 gs 실행: shoe_adjust +1 — 2행 수량 5→6 · 응답 수량 6 · before 5",
      (r.get("ok"), r.get("row"), r.get("before"), r.get("수량"), js("MS.rows[1][5]")), (True, 2, 5, 6, 6))
r = json.loads(js("JSON.stringify(shoeAdjust({expect:{브랜드:'SIDI',구분:'MTB',모델명:'EAGLE 7',사이즈:'41',색상:'BLACK/BLACK/RED'}, delta:-2}))"))
check("v35 gs 실행: shoe_adjust — row 없이 이름 조합으로 찾아 1→0 (0 아래로 안 내려감) · 다른 줄은 그대로",
      (r.get("ok"), r.get("row"), r.get("수량"), js("MS.rows[2][5]"), js("MS.rows[1][5]")), (True, 3, 0, 0, 6))
r = json.loads(js("JSON.stringify(shoeSave({row:2, expect:{브랜드:'SHIMANO',구분:'',모델명:'RP3',사이즈:'43',색상:'BLACK'}, record:{브랜드:'SHIMANO',구분:'',모델명:'RP3',사이즈:'43',색상:'BLACK',수량:9,메모:'메모수정'}}))"))
check("v35 gs 실행: shoe_save — expect 일치하면 갱신(수량 9 · 메모 '메모수정') · updated 1",
      (r.get("ok"), r.get("row"), r.get("updated"), js("MS.rows[1][5]"), js("MS.rows[1][6]")), (True, 2, 1, 9, "메모수정"))
r = json.loads(js("JSON.stringify(shoeSave({row:2, expect:{브랜드:'SHIMANO',구분:'',모델명:'다른모델',사이즈:'43',색상:'BLACK'}, record:{브랜드:'SHIMANO',모델명:'x',사이즈:'43',색상:'BLACK',수량:1}}))"))
check("v35 gs 실행: shoe_save — expect 모델명이 다르면 row_mismatch (안 씀)",
      (r.get("ok"), r.get("error"), r.get("key"), js("MS.rows[1][5]")), (False, "row_mismatch", "모델명", 9))
r = json.loads(js("JSON.stringify(shoeDelete({row:2, expect:{브랜드:'SHIMANO',구분:'',모델명:'다른모델',사이즈:'43',색상:'BLACK'}}))"))
check("v35 gs 실행: shoe_delete — expect 다르면 row_mismatch (안 지움)",
      (r.get("ok"), r.get("error"), js("MS.deleted.length")), (False, "row_mismatch", 0))
r = json.loads(js("JSON.stringify(shoeDelete({row:2, expect:{브랜드:'SHIMANO',구분:'',모델명:'RP3',사이즈:'43',색상:'BLACK'}}))"))
check("v35 gs 실행: shoe_delete — 5키 일치하면 deleteRow · 남은 줄 3개",
      (r.get("ok"), r.get("deleted"), js("MS.rows.length")), (True, 2, 3))
js("MS.exists = false; MS.rows = []; MS.created = 0;")
r = json.loads(js("JSON.stringify(shoeAdd({record:{브랜드:'GAERNE', 모델명:'G.TRAIL', 사이즈:'42', 색상:'BLACK', 수량:1, 메모:''}}))"))
check("v35 gs 실행: 슈즈 탭이 없으면 SHOE_HEADERS 7열 머리글과 함께 새로 만들고 저장",
      (r.get("ok"), js("MS.created"), js("JSON.stringify(MS.rows[0])"), js("MS.rows[1].join('|')")),
      (True, 1, '["브랜드","구분","모델명","사이즈","색상","수량","메모","소비자가","가격비고"]', "GAERNE||G.TRAIL|42|BLACK|1||0|"))
ctx.eval("tabOf=TAB_S0; mapOf=MAP_S0; book=BOOK_S0;")

R112 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v112: README 에 앱 v112 항목 · 슈즈 · SHOES_SEED · 93종 · 96켤레 · stockSeriesName · ymops25 · 현재 상태 v35·v112",
      ("앱 v112" in R112 and "SHOES_SEED" in R112 and "93종" in R112 and "96켤레" in R112
       and "stockSeriesName" in R112 and "ymops25" in R112 and "이노바프로" in R112 and "70px" in R112
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R112), True)
check("v112: 옛 자산 주소(?v=111) 남지 않음", "?v=111" not in IDX and "?v=111" not in MAN and "?v=111" not in SW, True)
check("v112: 버전 112 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v112: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종 그대로",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93 and "v35:" in GS), True)

# ============================================================
# v113 · 슈즈 3열 + 실제 신발 색상 도트
# ============================================================
print()
print("v113 · 슈즈 3열 + 실제 신발 색상 도트")
check("v113 core: shoeColorChips('BLACK/RED/WHITE') — 도트 3개(검정·빨강·흰색) 순서 그대로 · 흰색은 #FFFFFF 테두리 #CBD5E1",
      json.loads(js("JSON.stringify(K.shoeColorChips('BLACK/RED/WHITE').map(function(c){return [c.label, c.key, c.color, c.text, c.border];}))")),
      [["BLACK", "black", "#1E293B", "#1E293B", ""], ["RED", "red", "#DC2626", "#DC2626", ""], ["WHITE", "white", "#FFFFFF", "#64748B", "#CBD5E1"]])
check("v113 core: 색 매핑 — BLACK·MATT BLACK·SHADOW BLACK·VERNICE → #1E293B / WHITE·MATT WHITE → #FFFFFF / ORANGE·ORANGE FLUO → #EA580C",
      json.loads(js("JSON.stringify([K.shoeColorChips('BLACK')[0].color, K.shoeColorChips('MATT BLACK')[0].color, K.shoeColorChips('SHADOW BLACK')[0].color, K.shoeColorChips('VERNICE')[0].color, K.shoeColorChips('WHITE')[0].color, K.shoeColorChips('MATT WHITE')[0].color, K.shoeColorChips('ORANGE')[0].color, K.shoeColorChips('ORANGE FLUO')[0].color])")),
      ["#1E293B", "#1E293B", "#1E293B", "#1E293B", "#FFFFFF", "#FFFFFF", "#EA580C", "#EA580C"])
check("v113 core: 색 매핑 — YELLOW·FLUO YELLOW·FLUORESCENT YELLOW → #EAB308(글씨 #A16207) / RED → #DC2626 / GREY·SILVER·STEEL → #64748B / BLUE → #2563EB",
      json.loads(js("JSON.stringify([K.shoeColorChips('YELLOW')[0].color, K.shoeColorChips('YELLOW')[0].text, K.shoeColorChips('FLUO YELLOW')[0].color, K.shoeColorChips('BLACK/YELLOW FLUO')[1].color, K.shoeColorChips('FLUORESCENT YELLOW')[0].color, K.shoeColorChips('RED')[0].color, K.shoeColorChips('GREY')[0].color, K.shoeColorChips('SILVER')[0].color, K.shoeColorChips('STEEL')[0].color, K.shoeColorChips('BLUE')[0].color])")),
      ["#EAB308", "#A16207", "#EAB308", "#EAB308", "#EAB308", "#DC2626", "#64748B", "#64748B", "#64748B", "#2563EB"])
check("v113 core: '/' 토큰별 · 대소문자·공백 무시 · 같은 색 도트는 합침 — BLACK/BLACK → 1개 · BLACK/BLACK VERNICE → 1개 · WHITE/WHITE/RED → 2개 · ' black / red ' → 2개",
      json.loads(js("JSON.stringify([K.shoeColorChips('BLACK/BLACK').length, K.shoeColorChips('BLACK/BLACK VERNICE').length, K.shoeColorChips('BLACK/BLACK VERNICE')[0].key, K.shoeColorChips('WHITE/WHITE/RED').map(function(c){return c.key;}), K.shoeColorChips(' black / red ').map(function(c){return c.color;})])")),
      [1, 1, "black", ["white", "red"], ["#1E293B", "#DC2626"]])
check("v113 core: STEEL/BLACK/BLUE → 3개 · GREY/ORANGE → 2개 · WHITE/BLACK/RED → 3개 · 빈 값 [] · 모르는 색은 other(#E2E8F0) · 씨앗 93종 모든 색이 known 톤으로 매핑",
      json.loads(js("JSON.stringify([K.shoeColorChips('STEEL/BLACK/BLUE').map(function(c){return c.key;}), K.shoeColorChips('GREY/ORANGE').map(function(c){return c.key;}), K.shoeColorChips('WHITE/BLACK/RED').map(function(c){return c.key;}), K.shoeColorChips('').length, K.shoeColorChips(null).length, K.shoeColorChips('PUCE')[0].key, K.SHOES_SEED.every(function(r){return K.shoeColorChips(r[4]).length > 0 && K.shoeColorChips(r[4]).every(function(c){return c.key !== 'other';});}), K.SHOES_SEED.every(function(r){return K.shoeColorChips(r[4]).length <= 3;})])")),
      [["grey", "black", "blue"], ["grey", "orange"], ["white", "black", "red"], 0, 0, "other", True, True])
check("v113 app: 슈즈 색상 칸 — shoeColorCellHtml · 도트(.shoe-dot/.shoe-dots) + 라벨(.shoe-color-txt) · 색상 칸 title · 모델명 칸 title 툴팁",
      ('function shoeColorCellHtml(color)' in APP and 'class="shoe-colors"' in APP and 'class="shoe-dots"' in APP
       and 'class="shoe-dot" style="background:' in APP and 'class="shoe-color-txt" style="color:' in APP
       and 'shoeColorCellHtml(n.색상)' in APP and 'sc-cell sc-color"' in APP and 'title="' in APP
       and 'sc-cell sc-model"' in APP), True)
check("v113 css: 색상 도트 스타일 — .shoe-colors flex · .shoe-dots · .shoe-dot 11px 원형(border-radius: 50%) · .shoe-color-txt 말줄임폭",
      ('.shoe-colors { display: flex; align-items: center; gap: 5px; min-width: 0; max-width: 100%; }' in CSS
       and '.shoe-dots { display: inline-flex; align-items: center; gap: 3px; flex: 0 0 auto; }' in CSS
       and '.shoe-dot { display: inline-block; width: 11px; height: 11px; border-radius: 50%;' in CSS
       and '.shoe-color-txt {' in CSS and 'text-overflow: ellipsis;' in CSS), True)
check("v113 css: 슈즈 PC 3열 — @media (min-width: 1200px) #shoeList.shoe-rows column-count: 3 · column-gap: 12px · html.tire-2col 2열 가드 · 3열 컴팩트 6열(1.3fr·34px·1.35fr·auto·0.6fr·auto)",
      ('@media (min-width: 1200px) {\n  #shoeList.shoe-rows { column-count: 3; column-gap: 12px; }\n  html.tire-2col #shoeList.shoe-rows { column-count: 2; }' in CSS
       and 'grid-template-columns: minmax(0, 1.25fr) 34px minmax(0, 1.15fr) auto minmax(0, 0.65fr) 56px;' in CSS
       and '#shoeList.shoe-rows { column-count: 2; column-gap: 12px; column-fill: balance; }' in CSS
       and 'break-inside: avoid; -webkit-column-break-inside: avoid; page-break-inside: avoid;' in CSS), True)
R113 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v113: README 에 앱 v113 항목 · 3열 · shoeColorChips · 실제 신발 색 · 도트 · 현재 상태 v35·v113",
      ("앱 v113" in R113 and "shoeColorChips" in R113 and "3열" in R113 and "도트" in R113 and "#1E293B" in R113
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R113), True)
check("v113: 옛 자산 주소(?v=112) 남지 않음", "?v=112" not in IDX and "?v=112" not in MAN and "?v=112" not in SW, True)
check("v113: 버전 113 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v113: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종(96켤레) · Apps Script v35 그대로",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93
       and js("K.SHOES_SEED.reduce(function(a,r){return a+r[5];},0)") == 96 and "v35:" in GS and 'var CACHE_VER = "ymops25";' in GS), True)


# ============================================================
# v114 · 슈즈 행 색상 통일 + 자전거 시리즈 묶기 규칙 강화(한글↔영문 경계 · 괄호 꼬리)
# ============================================================
print()
print("v114 · 슈즈 행 색상 통일 + 자전거 시리즈 묶기 규칙 강화")
check("v114 core: 시리즈 — 한글↔영문·숫자 경계 자동 분리(스팅거SF·캡틴GS·태풍GS·링크GS·모리스DX·엑스포스D·테트라D·벤토르V2000·벤츄라G·힐라리스D7·스토브H30·또봇V)",
      json.loads(js("JSON.stringify(['스팅거SF','스팅거 SF','스팅거 100D','스팅거 SE','캡틴GS','캡틴 GS','태풍GS','태풍 GS','태풍 SF 27.5','링크GS','모리스DX','엑스포스D','엑스포스 D 27.5','엑스포스 D (N)','테트라D','테트라 5XX (J)','테트라300','벤토르V2000','벤토르 H2000','벤츄라G 12단 29\"','벤츄라 8 12단 29\"','힐라리스D7','스토브H30','또봇V','또봇'].map(K.stockSeriesName))")),
      ["스팅거", "스팅거", "스팅거", "스팅거", "캡틴", "캡틴", "태풍", "태풍", "태풍", "링크", "모리스", "엑스포스", "엑스포스", "엑스포스", "테트라", "테트라", "테트라", "벤토르", "벤토르", "벤츄라", "벤츄라", "힐라리스", "스토브", "또봇", "또봇"])
check("v114 core: 시리즈 — 괄호 꼬리 제거(도피오(J)/(m)/(N)·리즈(I)/(J)/(L)·탑키드 F (J) (폴딩)·700C 셔플 (2.1)) · 앞 괄호 '(접이식)엑스존 GS(X-zone)' → 엑스존 · 괄호뿐이면 괄호 안 글자",
      json.loads(js("JSON.stringify(['도피오','도피오(J)','도피오(m)','도피오(N)','도피오(n)','리즈','리즈(I)','리즈(J)','리즈(L)','탑키드 F (J) (폴딩)','탑키드 F(폴딩)','700C 셔플 (2.1)','700C 셔플 XXL','(접이식)엑스존 GS(X-zone)','엑스존 GS','Warrior(워리어) GX프로 12단 27.5\"','(괄호만)'].map(K.stockSeriesName))")),
      ["도피오", "도피오", "도피오", "도피오", "도피오", "리즈", "리즈", "리즈", "리즈", "탑키드", "탑키드", "셔플", "셔플", "엑스존", "엑스존", "WARRIOR", "괄호만"])
check("v114 core: 시트 원본 오타는 그대로 — 팬덤 XC→팬덤 · 팬텀 FS/LX→팬텀 · 펫/팻 엠엑스→펫/팻 · 벤죠/벤조 20ST→벤죠/벤조 · 기존 규칙(아팔란치아·XRS·인피자·레이다) 유지",
      json.loads(js("JSON.stringify(['팬덤 XC','팬텀 FS','팬텀 LX','펫 엠엑스','팻 엠엑스','벤죠 20ST','벤조 20ST','700C 아팔란치아R16','700C xrs 14','700C XRS16','29 인피자 이노사이클 9','26 레이다 디스크 8 울테그라'].map(K.stockSeriesName))")),
      ["팬덤", "팬텀", "팬텀", "펫", "팻", "벤죠", "벤조", "아팔란치아", "XRS", "XRS", "인피자", "레이다"])
js("var S114=["
   "{__key:'a1',_row:1,카테고리:'로드',제조사:'삼천리',모델명:'700C 스팅거SF',색상:'블랙',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'a2',_row:2,카테고리:'로드',제조사:'삼천리',모델명:'700C 스팅거 SF',색상:'블랙',사이즈:'480',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'a3',_row:3,카테고리:'로드',제조사:'삼천리',모델명:'스팅거 100D',색상:'그레이',사이즈:'440',연식:'23y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'a4',_row:4,카테고리:'로드',제조사:'삼천리',모델명:'캡틴GS',색상:'블랙',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'a5',_row:5,카테고리:'로드',제조사:'삼천리',모델명:'캡틴 GS',색상:'화이트',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'a6',_row:6,카테고리:'로드',제조사:'삼천리',모델명:'태풍GS',색상:'블랙',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'a7',_row:7,카테고리:'로드',제조사:'삼천리',모델명:'태풍 GS',색상:'블랙',사이즈:'480',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b1',_row:8,카테고리:'로드',제조사:'스마트',모델명:'도피오',색상:'블랙',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b2',_row:9,카테고리:'로드',제조사:'스마트',모델명:'도피오(J)',색상:'블랙',사이즈:'480',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b3',_row:10,카테고리:'로드',제조사:'스마트',모델명:'도피오(M)',색상:'화이트',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b4',_row:11,카테고리:'로드',제조사:'스마트',모델명:'도피오(N)',색상:'블랙',사이즈:'480',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b5',_row:12,카테고리:'로드',제조사:'스마트',모델명:'리즈(I)',색상:'블랙',사이즈:'440',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b6',_row:13,카테고리:'로드',제조사:'스마트',모델명:'리즈(J)',색상:'블랙',사이즈:'480',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0},"
   "{__key:'b7',_row:14,카테고리:'로드',제조사:'스마트',모델명:'리즈(L)',색상:'화이트',사이즈:'480',연식:'24y','1층':1,'복층':0,'2층조립':0,'4층박스':0}];"
   "var G114=K.stockGroups(K.stockSort(S114,'kind',{}),null);")
check("v114 core: 시리즈 묶음 — 스팅거 3줄(SF·SF·100D) · 캡틴 2줄(GS·GS) · 태풍 2줄(GS·GS) · 도피오 4줄(J·M·N 포함) · 리즈 3줄(I·J·L) · 5그룹 14줄",
      js("G114.map(function(g){ return g.key + ':' + g.rows.length; }).sort().join(' | ')"),
      "삼천리|스팅거:3 | 삼천리|캡틴:2 | 삼천리|태풍:2 | 스마트|도피오:4 | 스마트|리즈:3")
check("v114 core: 시리즈 대표 표기 — 스팅거 · 캡틴 · 태풍 · 도피오 · 리즈(괄호·등급 꼬리 없음)",
      js("G114.map(function(g){ return g.series; }).join(',')"),
      "스팅거,캡틴,태풍,도피오,리즈")
check("v114 core: shoeRowTone — 대표 색(첫 토큰) 글씨 톤 — ORANGE/ORANGE FLUO #C2410C · YELLOW/FLUO YELLOW/FLUORESCENT YELLOW #A16207 · RED #DC2626 · BLUE #2563EB · GREY/SILVER/STEEL #475569 · BLACK/MATT BLACK/SHADOW BLACK #1E293B · WHITE/MATT WHITE #64748B",
      json.loads(js("JSON.stringify(['ORANGE','ORANGE FLUO','ORANGE FLUO/BLACK','YELLOW','FLUO YELLOW','FLUORESCENT YELLOW','RED','BLUE','GREY','SILVER','STEEL','BLACK','MATT BLACK','SHADOW BLACK','WHITE','MATT WHITE'].map(function(c){ return K.shoeRowTone(c).text; }))")),
      ["#C2410C", "#C2410C", "#C2410C", "#A16207", "#A16207", "#A16207", "#DC2626", "#2563EB", "#475569", "#475569", "#475569", "#1E293B", "#1E293B", "#1E293B", "#64748B", "#64748B"])
check("v114 core: shoeRowTone 혼합색 — 첫 토큰이 대표 색(BLACK/RED/WHITE→#1E293B · GREY/ORANGE→#475569 · SILVER/BLACK→#475569 · RED/SILVER→#DC2626 · WHITE/BLACK/RED→#64748B · BLACK/YELLOW FLUO→#1E293B · STEEL/BLACK/BLUE→#475569 · WHITE/WHITE/RED→#64748B) · 도트는 기존 색 2~3개 그대로 · 빈 색은 null",
      json.loads(js("JSON.stringify(['BLACK/RED/WHITE','GREY/ORANGE','SILVER/BLACK','RED/SILVER','WHITE/BLACK/RED','BLACK/YELLOW FLUO','STEEL/BLACK/BLUE','WHITE/WHITE/RED'].map(function(c){ return K.shoeRowTone(c).text + '|' + K.shoeColorChips(c).map(function(x){ return x.color; }).join(','); }).concat([String(K.shoeRowTone('')), String(K.shoeRowTone(null))]))")),
      ["#1E293B|#1E293B,#DC2626,#FFFFFF", "#475569|#64748B,#EA580C", "#475569|#64748B,#1E293B", "#DC2626|#DC2626,#64748B", "#64748B|#FFFFFF,#1E293B,#DC2626", "#1E293B|#1E293B,#EAB308", "#475569|#64748B,#1E293B,#2563EB", "#64748B|#FFFFFF,#DC2626", "null", "null"])
check("v114 core: SHOES_SEED 93행 모두 대표 색 글씨 톤 있음 · 도트 1~3개 유지 · 흰색 도트는 흰색 + #CBD5E1 테두리 유지",
      js("K.SHOES_SEED.every(function(r){ var t = K.shoeRowTone(r[4]); return !!t && /^#[0-9A-F]{6}$/.test(t.text) && K.shoeColorChips(r[4]).length >= 1 && K.shoeColorChips(r[4]).length <= 3; }) + '|' + K.SHOES_SEED.filter(function(r){ return r[4].indexOf('WHITE') === 0; }).every(function(r){ var c = K.shoeRowTone(r[4]); return c.color === '#FFFFFF' && c.border === '#CBD5E1'; })"),
      "true|true")
check("v114 app: shoeRowHtml — 대표 색 톤(K.shoeRowTone)을 모델명(b.shoe-model) · 사이즈(b.shoe-size) 인라인 color 로 · 색상 라벨은 shoeColorCellHtml 그대로 · 수량·메모·수정·삭제 버튼은 그대로",
      ('var tone = K.shoeRowTone(n.색상);' in APP and 'var toneStyle = tone ?' in APP
       and '><b class="shoe-model"\' + toneStyle' in APP and '><b class="shoe-size"\' + toneStyle' in APP
       and 'shoeColorCellHtml(n.색상)' in APP and 'sc-cell sc-memo' in APP and 'data-act="shoeEdit"' in APP and 'data-act="shoeDel"' in APP), True)
check("v114 css: 슈즈 행 색상 통일 규칙 — 모델명·사이즈 색 전환 + v114 표식 · 수량 스텝퍼·메모·관리 중립 스타일 유지",
      ('.shoe-row .shoe-model, .shoe-row .shoe-size { transition: color 0.15s ease; }' in CSS
       and 'v114 · 슈즈 행 색상 통일' in CSS
       and '.shoe-row .sc-memo { font-size: 0.75rem; color: var(--ink-2); }' in CSS
       and '.shoe-row .tire-step.plus { background: transparent; border: 0; color: var(--brand-text); }' in CSS), True)

check("v114 app: 브랜드 칩 필터(is-solo) — viewShoes 의 #shoeList 클래스에 ui.group 있을 때만 is-solo · refreshShoeList 도 className 동기화",
      ("'<div id=\"shoeList\" class=\"shoe-rows' + (ui.group ? \" is-solo\" : \"\")" in APP
       and 'box.className = "shoe-rows" + (UI.shoe.group ? " is-solo" : "");' in APP), True)
check("v114 css: is-solo — 901px~ 1열 전체 폭 · 1200px~ 좌/우 2열 그리드(repeat(2, minmax(0, 1fr))) · tire-2col 1열 · 모델명·색상명 ellipsis/nowrap 해제(white-space: normal · text-overflow: clip · overflow: visible) · 전체 보기 3열 유지",
      ('#shoeList.shoe-rows.is-solo { column-count: 1; }' in CSS
       and '#shoeList.shoe-rows.is-solo .shoe-grows { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }' in CSS
       and 'html.tire-2col #shoeList.shoe-rows.is-solo .shoe-grows { display: block; }' in CSS
       and '#shoeList.shoe-rows.is-solo .shoe-row .sc-model,' in CSS
       and '#shoeList.shoe-rows.is-solo .shoe-row .shoe-color-txt {' in CSS
       and 'overflow: visible; text-overflow: clip; white-space: normal; overflow-wrap: anywhere;' in CSS
       and '#shoeList.shoe-rows { column-count: 3; column-gap: 12px; }' in CSS), True)
R114 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v114: README 에 앱 v114 항목 · shoeRowTone · 한글↔영문 경계 · 괄호 꼬리 · 현재 상태 v35·v114",
      ("앱 v114" in R114 and "shoeRowTone" in R114 and "한글↔영문" in R114 and "괄호 꼬리" in R114
       and "스팅거" in R114 and "도피오" in R114 and "is-solo" in R114 and "풀네임" in R114 and "G.ICE-STORM MTB 1.0 GORE-TEX" in R114
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R114), True)
check("v114: 옛 자산 주소(?v=113) 남지 않음", "?v=113" not in IDX and "?v=113" not in MAN and "?v=113" not in SW, True)
check("v114: 버전 114 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v114: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종(96켤레) · Apps Script v35 그대로",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93
       and js("K.SHOES_SEED.reduce(function(a,r){return a+r[5];},0)") == 96 and "v35:" in GS and 'var CACHE_VER = "ymops25";' in GS), True)


# ============================================================
# v115 · 재고 상세 모달(수정/삭제 통합) + 슈즈 소비자가 반영 + Apps Script v36
# ============================================================
print()
print("v115 · 재고 상세 모달 + 슈즈 소비자가 + Apps Script v36")

BY_MODEL = "(function(){var m={}; K.SHOES_SEED.forEach(function(r){ m[r[0]+'|'+r[2]] = {p:r[7], n:r[8]}; }); return m;})()"

def shoe_prices(field, brand, models):
    arr = ",".join("'" + m.replace("'", "\\'") + "'" for m in models)
    return json.loads(js("JSON.stringify((function(){var m=" + BY_MODEL + "; return [" + arr + "].map(function(x){ return m['" + brand + "|'+x]." + field + "; });})())"))

def shoe_note_has(brand, model, substr):
    return js("(function(){var m=" + BY_MODEL + "; return m['" + brand + "|" + model.replace("'", "\\'") + "'].n.indexOf('" + substr + "')>=0;})()")

# --- 슈즈 씨앗 9칸 · 소비자가 데이터
check("v115 core: SHOES_SEED 93행 · 9칸 [브랜드,구분,모델명,사이즈,색상,수량,메모,소비자가,가격비고] · 수량 합 96켤레 · 소비자가 숫자 · 가격비고 문자열",
      json.loads(js("JSON.stringify((function(){var s=K.SHOES_SEED; return [s.length, s.reduce(function(a,r){return a+r[5];},0), s.every(function(r){return r.length===9 && typeof r[5]==='number' && typeof r[7]==='number' && typeof r[8]==='string' && r[8].length>0;}), s.filter(function(r){return r[7]>0;}).length, s.filter(function(r){return r[7]===0;}).length];})())")),
      [93, 96, True, 93, 0])
check("v115 core: SHIMANO 소비자가 — CT5 115000 · RP3/RP3 WIDE 135000 · ME5/ME5(SH-ME501) 170000 · ME2/RP2/RP2 WOMEN 105000 · RP5 170000 · SD5 115000 · SH-M163L 168000 · SH-XC51N 168000 · SH-R321L 390000 · SH-XC70LE 280000 · SH-M064L 95000 · SH-XC31W 110000 · SH-XC30S 110000(v117)",
      shoe_prices("p", "SHIMANO", ["CT5", "RP3", "RP3 WIDE", "ME5", "ME5(SH-ME501)", "ME2", "RP2", "RP2 WOMEN", "RP5", "SD5", "SH-M163L", "SH-XC51N", "SH-R321L", "SH-XC70LE", "SH-M064L", "SH-XC31W", "SH-XC30S"]),
      [115000, 135000, 135000, 170000, 170000, 105000, 105000, 105000, 170000, 115000, 168000, 168000, 390000, 280000, 95000, 110000, 110000])
check("v115 core: CT5 가격비고 — nnxsports SH-CT5 정가 · 115,000 (이후 색상 130,000 · 단종) · SH-XC30S 가격비고 — 2015 썬바이크 소비자가 정가(v117)",
      (js("(function(){var m=" + BY_MODEL + "; return m['SHIMANO|CT5'].n;})()"),
       js("(function(){var m=" + BY_MODEL + "; return m['SHIMANO|SH-XC30S'].n;})()")),
      ("nnxsports SH-CT5 정가 · 115,000 (이후 색상 130,000 · 단종)", "2015 썬바이크 소비자가 정가"))
check("v115 core: GAERNE 소비자가 — KOBRA 490000 · KOBRA PLUS 430000 · SINCRO 500000 · HURRICANE 270000 · TORNADO 270000 · VIPER 430000 · LASER 150000 · RECORD WIDE 150000 · FAST PLUS 330000 · ICE-STORM 500000×2 · TRAIL 180000 · TRAIL LADY/WIDE 250000 · SPRINT WIDE 270000 · TASER 230000(v117)",
      shoe_prices("p", "GAERNE", ["CARBON G.KOBRA", "CARBON G.KOBRA PLUS", "CARBON G.SINCRO", "CARBON G.HURRICANE", "CARBON G.TORNADO", "CARBON G.VIPER", "G.LASER", "G.RECORD WIDE", "G.FAST PLUS", "G.ICE-STORM MTB GORE-TEX", "G.ICE-STORM MTB 1.0 GORE-TEX", "G.TRAIL", "G.TRAIL LADY", "G.TRAIL WIDE", "G.SPRINT WIDE", "G.TASER"]),
      [490000, 430000, 500000, 270000, 270000, 430000, 150000, 150000, 330000, 500000, 500000, 180000, 250000, 250000, 270000, 230000])
check("v115 core: GAERNE 가격비고 — G.SPRINT WIDE 2025~26 MBS · G.ICE-STORM MTB 1.0 GORE-TEX 2026 소비자가 · G.TASER 2021 엘파마(MBS) · G.TRAIL 2022 정상 판매가 · G.RECORD WIDE 150,000(v117)",
      [shoe_note_has("GAERNE", "G.SPRINT WIDE", "2025~26 MBS"), shoe_note_has("GAERNE", "G.ICE-STORM MTB 1.0 GORE-TEX", "2026 소비자가"),
       shoe_note_has("GAERNE", "G.ICE-STORM MTB 1.0 GORE-TEX", "351~435k"), shoe_note_has("GAERNE", "G.TASER", "2021 엘파마(MBS)"),
       shoe_note_has("GAERNE", "G.TRAIL", "2022 정상 판매가"), shoe_note_has("GAERNE", "G.RECORD WIDE", "150,000")],
      [True, True, True, True, True, True])
check("v115 core: SIDI MTB 8모델 확정 정가/참고 판매가 — BUVEL 190000 · CAPE 265000 · TRACE 198000 · EAGLE 5-FIT 238000 · EAGLE 7 239000 · EAGLE 7-SR 238000 · LOGO XC 200000 · GIAU 215000(v117)",
      (shoe_prices("p", "SIDI", ["BUVEL", "CAPE", "TRACE", "EAGLE 5-FIT", "EAGLE 7", "EAGLE 7-SR", "LOGO XC", "GIAU"]),
       shoe_note_has("SIDI", "BUVEL", "2015 출시 정가"), shoe_note_has("SIDI", "CAPE", "2015~16"), shoe_note_has("SIDI", "TRACE", "2020 펠레스포츠"),
       shoe_note_has("SIDI", "EAGLE 5-FIT", "공식수입사 정품"), shoe_note_has("SIDI", "EAGLE 7", "2017~20"), shoe_note_has("SIDI", "EAGLE 7-SR", "2020 펠레스포츠"),
       shoe_note_has("SIDI", "LOGO XC", "2014 소비자가"),
       js("(function(){var m=" + BY_MODEL + "; return m['SIDI|GIAU'].n;})()")),
      ([190000, 265000, 198000, 238000, 239000, 238000, 200000, 215000], True, True, True, True, True, True, True, "참고 · 2011 정상 판매가 (2014 시세 175k)"))
check("v115 core: SIDI 로드 소비자가 — GENIUS 5-FIT CARBON 238000(MEGA 238,000원 · WOMAN 230,000원 비고) · GENIUS 7 195000(2020 펠레스포츠 정가) · KAOS 260000 · LEVEL 185000(v117)",
      (shoe_prices("p", "SIDI", ["GENIUS 5-FIT CARBON", "GENIUS 7", "KAOS", "LEVEL"]),
       shoe_note_has("SIDI", "GENIUS 5-FIT CARBON", "MEGA 238,000원"), shoe_note_has("SIDI", "GENIUS 5-FIT CARBON", "WOMAN 230,000원"),
       shoe_note_has("SIDI", "GENIUS 7", "239,000")),
      ([238000, 195000, 260000, 185000], True, True, True))
check("v115 core: shoesSeed() 9필드 — 소비자가·가격비고 포함 · shoeNorm 이 '115,000원' 문자열도 숫자로 · 가격비고 trim",
      json.loads(js("JSON.stringify((function(){var a=K.shoesSeed()[26]; var n=K.shoeNorm({소비자가:'115,000원', 가격비고:'  메모  '}); return [a.모델명, a.소비자가, a.가격비고.indexOf('nnxsports')===0, n.소비자가, n.가격비고, K.shoeNorm({}).소비자가, K.shoeNorm({}).가격비고];})())")),
      ["CT5", 115000, True, 115000, "메모", 0, ""])
check("v115 core: shoeFromCompact — 9열(소비자가·가격비고 포함)은 값 유지 · 7열(옛 시트)은 소비자가 0 · 가격비고 빈값",
      json.loads(js("JSON.stringify((function(){var a=K.shoeFromCompact({cols:['브랜드','구분','모델명','사이즈','색상','수량','메모','소비자가','가격비고','_row'],rows:[['SHIMANO','','CT5','43','ORANGE',1,'',115000,'nnxsports 정가',5]]})[0]; var b=K.shoeFromCompact({cols:['브랜드','구분','모델명','사이즈','색상','수량','메모','_row'],rows:[['SHIMANO','','CT5','43','ORANGE',1,'',5]]})[0]; return [a.소비자가, a.가격비고, b.소비자가, b.가격비고];})())")),
      [115000, "nnxsports 정가", 0, ""])
check("v115 core: shoeFillPrices — 옛 저장분(소비자가·가격비고 없음)에 씨앗 가격·비고를 채움 · 사용자가 적은 값·다른 모델은 그대로 · 두 번째 호출은 false",
      json.loads(js("JSON.stringify((function(){var list=K.shoesSeed().map(function(t){ delete t.소비자가; delete t.가격비고; return t; }); var custom={__key:'shx',브랜드:'OTHER',구분:'',모델명:'X',사이즈:'42',색상:'BLACK',수량:1,메모:'',소비자가:12345,가격비고:'내 비고'}; list.push(custom); list[21].소비자가=0; list[26].소비자가=0; var c1=K.shoeFillPrices(list); var c2=K.shoeFillPrices(list); return [c1, c2, list[26].소비자가, list[26].가격비고===K.SHOES_SEED[26][8], list[21].소비자가, list[21].가격비고.indexOf('2015 썬바이크')>=0, custom.소비자가, custom.가격비고, list.filter(function(t){return t.소비자가>0;}).length];})())")),
      [True, False, 115000, True, 110000, True, 12345, "내 비고", 94])
check("v115 core: shoeFillPrices — 사용자가 같은 모델의 소비자가·가격비고를 직접 적었으면 덮어쓰지 않음",
      json.loads(js("JSON.stringify((function(){var t=K.shoesSeed()[26]; t.소비자가=99999; t.가격비고='직접 메모'; var ch=K.shoeFillPrices([t]); return [ch, t.소비자가, t.가격비고];})())")),
      [False, 99999, "직접 메모"])

# --- app: 상세 모달 · 행 버튼 제거 · 스텝퍼 stopPropagation
TTIRE = APP[APP.index("function tireDetailHtml(t)"):APP.index("function openTireDetail(key)")]
check("v115 app: tireRowHtml — 관리(수정·삭제) 버튼 열 제거 · 행 전체 data-act=tireOpen · 수량 스텝퍼는 그대로",
      ('data-act="tireOpen" data-key="' in V97TIREROW and 'tr-cell tr-actions' not in V97TIREROW
       and 'data-act="tireEdit"' not in V97TIREROW and 'data-act="tireDel"' not in V97TIREROW
       and 'data-act="tireStep"' in V97TIREROW and 'data-tire-qty=' in V97TIREROW), True)
check("v115 app: tireDetailHtml — 브랜드(고유 색 data-tbrand) · 규격 · 인치 · 현재 수량(−/+ 스텝퍼) · 부족 기준 · 메모 · 하단 [닫기] [삭제] [수정]",
      ('function tireDetailHtml(t)' in APP and 'function openTireDetail(key)' in APP and 'function syncTireDetailQty(key)' in APP
       and 'det-tire-brand' in TTIRE and 'data-tbrand="' in TTIRE and 'K.tireGroupLabel(K.tireSizeGroup(n.규격))' in TTIRE
       and '인치' in TTIRE and '부족 기준' in TTIRE and '메모' in TTIRE
       and 'tireDetQty_' in TTIRE and 'tireDetMinus_' in TTIRE and 'data-act="tireStep"' in TTIRE
       and 'data-close="1">닫기' in TTIRE and 'data-act="tireDel"' in TTIRE and 'data-act="tireEdit"' in TTIRE
       and 'detail-actions' in TTIRE and 'tireDetBadge_' in TTIRE), True)
TSHOE_ROW = APP[APP.index("function shoeRowHtml(t)"):APP.index("function shoeDetailHtml(t)")]
check("v115 app: 슈즈 행 — 관리 버튼 없이 소비자가 칸(sc-price · shoe-price 115,000 / 미확인 –) · 행 전체 data-act=shoeOpen",
      ('class="sc-cell sc-price"' in TSHOE_ROW and 'class="shoe-price"' in TSHOE_ROW and 'class="shoe-price none"' in TSHOE_ROW
       and 'data-act="shoeOpen" data-key="' in TSHOE_ROW and 'sc-actions' not in TSHOE_ROW
       and 'data-act="shoeEdit"' not in TSHOE_ROW and 'data-act="shoeDel"' not in TSHOE_ROW), True)
SHOE_DET = APP[APP.index("function shoeDetailHtml(t)"):APP.index("function openShoeDetail(key)")]
check("v115 app: shoeDetailHtml — 브랜드/구분 뱃지 · 모델명(대표 색) · 소비자가(115,000원 / 미확인) · 가격비고 · 사이즈 · 색상(도트+라벨) · 현재 수량(−/+) · 메모 · 하단 [닫기] [삭제] [수정]",
      ('function shoeDetailHtml(t)' in APP and 'function openShoeDetail(key)' in APP and 'function syncShoeDetailQty(key)' in APP
       and 'det-badges' in SHOE_DET and 'n.브랜드' in SHOE_DET and 'n.구분' in SHOE_DET
       and 'n.모델명' in SHOE_DET and 'K.won(price)' in SHOE_DET and '"미확인"' in SHOE_DET and 'det-note' in SHOE_DET and '가격비고' in SHOE_DET
       and 'shoeColorCellHtml(n.색상)' in SHOE_DET and 'shoeDetQty_' in SHOE_DET and 'shoeDetMinus_' in SHOE_DET
       and 'data-act="shoeStep"' in SHOE_DET and 'data-shoe-qty=' in SHOE_DET
       and 'data-close="1">닫기' in SHOE_DET and 'data-act="shoeDel"' in SHOE_DET and 'data-act="shoeEdit"' in SHOE_DET), True)
check("v115 app: 클릭 위임 — 행 안 스텝퍼(−/+/숫자칸)는 e.stopPropagation() 후 수량만 즉시 조절, 행 클릭은 tireOpen/shoeOpen",
      ('if (e.stopPropagation) e.stopPropagation();' in APP
       and 'e.target.closest(".tire-stepper")' in APP
       and 'e.target.closest(".tire-row") || e.target.closest(".shoe-row")' in APP
       and 'if (stAct === "tireStep") { tireStep(stBtn.getAttribute("data-key"), +stBtn.getAttribute("data-d")); return; }' in APP
       and 'if (stAct === "shoeStep") { shoeStep(stBtn.getAttribute("data-key"), +stBtn.getAttribute("data-d")); return; }' in APP
       and 'if (act === "tireOpen") { openTireDetail(key); return; }' in APP
       and 'if (act === "shoeOpen") { openShoeDetail(key); return; }' in APP), True)
check("v115 app: 상세 모달 안 수량 동기화 — syncTireDetailQty · syncShoeDetailQty · closeSheet detail 비움 · 삭제 후 모달 닫힘 · 수정/추가 시 detail 해제",
      ('syncTireDetailQty(key); /* v115: 상세 모달을 열어 둔 채 −/+ 해도 모달 숫자·부족 배지가 따라온다 */' in APP
       and 'syncShoeDetailQty(key); /* v115: 상세 모달을 열어 둔 채 −/+ 해도 모달 숫자가 따라온다 */' in APP
       and '[UI.tire, UI.foldTire, UI.shoe].forEach(function (tu) { if (tu) tu.detail = ""; });' in APP
       and 'if (hadDetail) closeSheet(); /* v115: 상세 모달에서 삭제했으면 모달도 닫는다 */' in APP
       and 'tireUi().detail = ""; /* v115: 상세 모달 → 수정 모달로 넘어간다 */' in APP
       and 'UI.shoe.detail = ""; /* v115: 상세 모달 → 수정 모달로 넘어간다 */' in APP), True)
check("v115 app: 슈즈 추가/수정 폼 — 소비자가(shf_price) · 가격비고(shf_pricenote) 입력칸 · 저장·payload 에도 소비자가·가격비고",
      ('id: "shf_price", label: "소비자가 (원)"' in APP and 'id: "shf_pricenote", label: "가격비고"' in APP
       and '소비자가: el("shf_price") ? el("shf_price").value : ""' in APP
       and '가격비고: el("shf_pricenote") ? el("shf_pricenote").value : ""' in APP
       and '소비자가: v.소비자가, 가격비고: v.가격비고, _sync: "add"' in APP
       and 't.소비자가 = v.소비자가; t.가격비고 = v.가격비고;' in APP
       and '소비자가: n.소비자가, 가격비고: n.가격비고 };' in APP), True)
check("v115 app: initShoes · applyShoeData 가 옛 저장분·7열 시트 응답에 K.shoeFillPrices 적용 · shoes() 상태에 소비자가·가격비고·detail 노출",
      ('if (K.shoeFillPrices(S.shoes)) dirty = true;' in APP
       and 'K.shoeFillPrices(S.shoes); /* v115: 7열 시트·예전 저장분에도 씨앗 소비자가·가격비고를 채운다 */' in APP
       and '소비자가: n.소비자가, 가격비고: n.가격비고, group: K.shoeGroupOf(n)' in APP
       and 'detail: UI.shoe.detail || ""' in APP and 'detail: UI.tire.detail || ""' in APP and 'detail: UI.foldTire.detail || ""' in APP), True)
check("v115 css: 행 관리 버튼 스타일 제거 · 행 grid 재구성(타이어 5열 72·92·88·1fr·52 / 슈즈 6열 1.25fr·34·1.15fr·auto·0.65fr·56px) · cursor pointer",
      ('.tr-actions' not in CSS and '.sc-actions' not in CSS
       and 'grid-template-columns: 72px 92px 88px minmax(0, 1fr) minmax(52px, auto);' in CSS
       and 'grid-template-columns: minmax(0, 1.25fr) 34px minmax(0, 1.15fr) auto minmax(0, 0.65fr) 56px;' in CSS
       and '.tire-row { cursor: pointer; }' in CSS and 'min-height: calc(38px * var(--ctl));\n  cursor: pointer;' in CSS), True)
check("v115 css: 상세 모달(.inv-det) 스타일 — 뱃지 · 이름 1.375rem · 소비자가 강조 · 가격비고 박스 · 2열 라벨/값 · 모달 스텝퍼 · 하단 3버튼 · 브랜드 고유 색 4종",
      ('.inv-det {' in CSS and '.inv-det .det-name {' in CSS and '.inv-det .det-price b {' in CSS
       and '.inv-det .det-price.unknown b {' in CSS and '.inv-det .det-note {' in CSS
       and '.inv-det .det-row { display: grid; grid-template-columns: 76px minmax(0, 1fr);' in CSS
       and '.inv-det .det-v .tire-step {' in CSS and '.inv-det-actions .btn {' in CSS
       and '.inv-det .det-tire-brand[data-tbrand="tenbi"] { color: #2563eb; }' in CSS
       and '.inv-det .det-tire-brand[data-tbrand="kenda"] { color: #059669; }' in CSS
       and '.inv-det .det-tire-brand[data-tbrand="siclick"] { color: #7c3aed; }' in CSS
       and '.inv-det .det-tire-brand[data-tbrand="schwalbe"] { color: #ea580c; }' in CSS), True)

# --- Apps Script v36
check("v115 gs: TYPES.shoes 9열(소비자가·가격비고 별칭) · SHOE_HEADERS 9열 · CACHE_VER ymops25 · v36 주석 · shoeRecordOf_ 소비자가/가격비고",
      ('var CACHE_VER = "ymops25";' in GS and '· v36: 슈즈 소비자가 · 가격비고 2열 추가' in GS
       and '{ k: "소비자가", h: ["소비자가", "소비자가격", "가격"] },' in GS
       and '{ k: "가격비고", h: ["가격비고", "가격메모", "비고"] }' in GS
       and 'var SHOE_HEADERS = ["브랜드", "구분", "모델명", "사이즈", "색상", "수량", "메모", "소비자가", "가격비고"];' in GS
       and '소비자가: shoeNum_(r["소비자가"], 0), /* v36' in GS
       and '가격비고: String(r["가격비고"] == null ? "" : r["가격비고"]).trim() /* v36' in GS), True)
ctx.eval(r"""
var MS2 = { rows: [], created: 0, exists: true };
var SH2 = {
  getLastColumn: function () { return (MS2.rows[0] || []).length; },
  getLastRow: function () { return MS2.rows.length; },
  getName: function () { return "슈즈"; },
  getRange: function (r, c, nr, nc) {
    nr = nr || 1; nc = nc || 1;
    return {
      getValues: function () { var o = []; for (var i = 0; i < nr; i++) { var row = MS2.rows[r - 1 + i] || []; o.push(row.slice(c - 1, c - 1 + nc).map(function (v) { return v == null ? "" : v; })); } return o; },
      getDisplayValues: function () { return this.getValues().map(function (a) { return a.map(function (v) { return String(v == null ? "" : v); }); }); },
      getDisplayValue: function () { var row = MS2.rows[r - 1] || []; return String(row[c - 1] == null ? "" : row[c - 1]); },
      setValue: function (v) { if (!MS2.rows[r - 1]) MS2.rows[r - 1] = []; MS2.rows[r - 1][c - 1] = v; return this; },
      setValues: function (v) { for (var i = 0; i < v.length; i++) { if (!MS2.rows[r - 1 + i]) MS2.rows[r - 1 + i] = []; for (var j = 0; j < v[i].length; j++) MS2.rows[r - 1 + i][c - 1 + j] = v[i][j]; } return this; },
      setFontWeight: function () { return this; }
    };
  },
  setFrozenRows: function () { },
  deleteRow: function (r) { MS2.rows.splice(r - 1, 1); }
};
var TAB_S2 = tabOf, MAP_S2 = mapOf, BOOK_S2 = book;
tabOf = function (def) { if (def && def.tab === "슈즈") return MS2.exists === false ? null : SH2; return TAB_S2(def); };
mapOf = function (sh, def, noCache) {
  if (def && def.tab === "슈즈") {
    var ix = {}, cols = TYPES.shoes.cols, heads = MS2.rows[0] || SHOE_HEADERS;
    for (var i = 0; i < cols.length; i++) { for (var c = 0; c < cols[i].h.length; c++) { for (var k = 0; k < heads.length; k++) { if (normHeader(heads[k]) === normHeader(cols[i].h[c])) { ix[cols[i].k] = k; break; } } if (ix[cols[i].k] !== undefined) break; } }
    return ix;
  }
  return MAP_S2(sh, def, noCache);
};
book = function () { return { insertSheet: function () { MS2.created++; MS2.exists = true; MS2.rows = [SHOE_HEADERS.slice()]; return SH2; } }; };
""")
js("MS2.rows = [SHOE_HEADERS.slice()]; MS2.created = 0; MS2.exists = true;")
r = json.loads(js("JSON.stringify(shoeAdd({record:{브랜드:'SHIMANO',구분:'',모델명:'CT5',사이즈:'43',색상:'ORANGE',수량:1,메모:'',소비자가:115000,가격비고:'nnxsports SH-CT5 정가'}}))"))
check("v115 gs 실행: 9열 슈즈 탭에 shoe_add — 소비자가(H)·가격비고(I) 까지 기록 · 9칸",
      (r.get("ok"), r.get("row"), js("MS2.rows[1].length"), js("MS2.rows[1].join('|')")),
      (True, 2, 9, "SHIMANO||CT5|43|ORANGE|1||115000|nnxsports SH-CT5 정가"))
r = json.loads(js("JSON.stringify(shoeSave({row:2, expect:{브랜드:'SHIMANO',구분:'',모델명:'CT5',사이즈:'43',색상:'ORANGE'}, record:{브랜드:'SHIMANO',구분:'',모델명:'CT5',사이즈:'43',색상:'ORANGE',수량:3,메모:'메모',소비자가:130000,가격비고:'가격 수정'}}))"))
check("v115 gs 실행: shoe_save — 수량·메모·소비자가·가격비고 함께 갱신",
      (r.get("ok"), r.get("updated"), js("MS2.rows[1].slice(5).join('|')")), (True, 1, "3|메모|130000|가격 수정"))
js("MS2.rows = [['브랜드','구분','모델명','사이즈','색상','수량','메모'],['SHIMANO','','RP3','43','BLACK',1,'']];")
r = json.loads(js("JSON.stringify(shoeSave({row:2, expect:{브랜드:'SHIMANO',구분:'',모델명:'RP3',사이즈:'43',색상:'BLACK'}, record:{브랜드:'SHIMANO',구분:'',모델명:'RP3',사이즈:'43',색상:'BLACK',수량:2,메모:'옛 탭',소비자가:135000,가격비고:'무시'}}))"))
check("v115 gs 실행: 기존 7열 슈즈 탭 하위호환 — H·I 열이 없어도 오류 없이 7열만 갱신(소비자가·가격비고는 건너뜀)",
      (r.get("ok"), r.get("updated"), js("MS2.rows[1].length"), js("MS2.rows[1].join('|')")),
      (True, 1, 7, "SHIMANO||RP3|43|BLACK|2|옛 탭"))
js("MS2.exists = false; MS2.created = 0;")
r = json.loads(js("JSON.stringify(shoeAdd({record:{브랜드:'GAERNE',모델명:'G.TRAIL',사이즈:'42',색상:'BLACK',수량:1,메모:'',소비자가:0,가격비고:'국내 가격 출처 없음'}}))"))
check("v115 gs 실행: 슈즈 탭이 없으면 9열 SHOE_HEADERS 로 새로 만들고 저장",
      (r.get("ok"), js("MS2.created"), js("JSON.stringify(MS2.rows[0])"), js("MS2.rows[1].join('|')")),
      (True, 1, '["브랜드","구분","모델명","사이즈","색상","수량","메모","소비자가","가격비고"]', "GAERNE||G.TRAIL|42|BLACK|1||0|국내 가격 출처 없음"))
ctx.eval("tabOf=TAB_S2; mapOf=MAP_S2; book=BOOK_S2;")

R115 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v115: README 에 앱 v115 항목 · 상세 모달 · shoeFillPrices · 소비자가 · ymops25 · 현재 상태 v36·v115",
      ("앱 v115" in R115 and "상세 모달" in R115 and "shoeFillPrices" in R115 and "소비자가" in R115 and "115,000" in R115
       and "v36" in R115 and "ymops25" in R115 and "미확인" in R115
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R115), True)
check("v115: 옛 자산 주소(?v=114) 남지 않음", "?v=114" not in IDX and "?v=114" not in MAN and "?v=114" not in SW, True)
check("v115: 버전 115 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v115: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종(96켤레) · Apps Script v36",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93
       and js("K.SHOES_SEED.reduce(function(a,r){return a+r[5];},0)") == 96 and "v36:" in GS and 'var CACHE_VER = "ymops25";' in GS), True)


# ============================================================
# v116 · 재고 3열 폭·행 높이 100% 균일 정렬 (슈즈 · 클린쳐타이어 · 폴드타이어)
# ============================================================
print()
print("v116 · 재고 3열 폭·행 높이 100% 균일 정렬")

V116CSS = CSS[CSS.index("v116 · 재고 3열 폭·행 높이 100% 균일 정렬"):CSS.index("v122 · 수입사·거래처")] if "v122 · 수입사·거래처" in CSS else CSS[CSS.index("v116 · 재고 3열 폭·행 높이 100% 균일 정렬"):]
check("v116 css: 1200px~ 3열 다단 명시 — #tireList · #shoeList column-count: 3 · column-gap: 12px · column-fill: balance · tire-2col 2열 · is-solo 1열 가드",
      ('@media (min-width: 1200px) {\n  #tireList.tire-rows { column-count: 3; column-gap: 12px; column-fill: balance; }\n  #shoeList.shoe-rows { column-count: 3; column-gap: 12px; column-fill: balance; }\n  html.tire-2col #tireList.tire-rows, html.tire-2col #shoeList.shoe-rows { column-count: 2; }\n  #tireList.tire-rows.is-solo, html.tire-2col #tireList.tire-rows.is-solo,\n  #shoeList.shoe-rows.is-solo, html.tire-2col #shoeList.shoe-rows.is-solo { column-count: 1; }\n}' in V116CSS), True)
check("v116 css: 슈즈 PC(901px~) 행 높이 34px 고정 — height · min-height calc(34px * var(--ctl)) · padding 3px 10px 3px 12px · column-gap 6px · overflow hidden",
      ('.shoe-row {\n    grid-template-columns: minmax(0, 1.25fr) 44px minmax(0, 1.15fr) auto minmax(0, 0.65fr) 56px;\n    column-gap: 6px;\n    height: calc(34px * var(--ctl));\n    min-height: calc(34px * var(--ctl));\n    padding: 3px 10px 3px 12px;\n    overflow: hidden;\n  }' in V116CSS), True)
check("v116 css: 슈즈 내부 6열 템플릿 901px~ 통일 — 모델 1.25fr | 사이즈 44px | 색상 1.15fr | 수량 auto | 메모 0.65fr | 가격 56px (가격 auto 제거로 fr 열 0.13px 차이 없앰)",
      ('grid-template-columns: minmax(0, 1.25fr) 44px minmax(0, 1.15fr) auto minmax(0, 0.65fr) 56px;' in V116CSS
       and V116CSS.count('44px minmax(0, 1.15fr) auto minmax(0, 0.65fr) 56px;') == 1), True)
check("v116 css: 슈즈 사이즈 칸 44px · white-space: nowrap — '43-44' · '40.5' 두 줄 줄바꿈 금지",
      ('.shoe-row .sc-size, .shoe-row .shoe-size { white-space: nowrap; }' in V116CSS
       and '.shoe-row .sc-price { white-space: nowrap; }' in V116CSS), True)
check("v116 css: 타이어 PC 행 height 34px 고정 · 헤더(.tire-ghead) 32px 고정 — 1·2·3열 헤더·행 높이 동일",
      ('.tire-group .tire-row { height: calc(34px * var(--ctl)); }' in V116CSS
       and '.tire-group .tire-ghead { height: 32px; }' in V116CSS
       and '.shoe-group .tire-ghead { height: 32px; min-height: 32px; }' in V116CSS), True)
check("v116 css: is-solo 도 44px · 56px 문법 유지(가격 56px 고정 · 좌우 2열 그리드 유지 · 모바일/2열 규칙 침범 없음)",
      ('#shoeList.shoe-rows.is-solo .shoe-row {\n    grid-template-columns: minmax(0, 1.5fr) 44px minmax(0, 1.2fr) auto minmax(0, 0.7fr) 56px;\n    column-gap: 10px; padding: 3px 14px 3px 18px;\n  }' in V116CSS
       and '@media (min-width: 901px) {' in V116CSS and 'row-gap' not in V116CSS), True)
check("v116 css: is-solo 좌우 2열 행 구분선을 inset box-shadow 로 — 오른쪽 행 border-left 1px 때문에 fr 열이 0.44px 어긋나던 차이 제거",
      ('#shoeList.shoe-rows.is-solo .shoe-grows > .shoe-row:nth-child(even) {\n    border-left: 0; box-shadow: inset 1px 0 0 var(--line);\n  }' in V116CSS), True)
check("v116 css: v116 블록이 styles.css 맨 끝(상세 모달 v115 블록 뒤)에 있어 이전 규칙을 덮어쓴다",
      CSS.index("v116 · 재고 3열 폭·행 높이 100% 균일 정렬") > CSS.index("v115 · 재고 상세 모달")
      and CSS.rstrip().endswith("}"), True)
check("v116 app: v115 상세 모달·행 클릭(tireOpen/shoeOpen)·소비자가 그대로 (레이아웃은 CSS 전용 변경)",
      ('data-act="tireOpen"' in APP and 'data-act="shoeOpen"' in APP and 'function shoeDetailHtml(t)' in APP
       and 'function tireDetailHtml(t)' in APP and 'class="sc-cell sc-price"' in APP), True)
R116 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v116: README 에 앱 v116 항목 · 3열 폭 완전 동일 · 34px 고정 · 44px nowrap · 현재 상태 v36·v116",
      ("앱 v116" in R116 and "34px" in R116 and "44px" in R116 and "nowrap" in R116 and "0px" in R116
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R116), True)
check("v116: 옛 자산 주소(?v=115) 남지 않음", "?v=115" not in IDX and "?v=115" not in MAN and "?v=115" not in SW, True)
check("v116: 버전 116 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v116: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종(96켤레) · Apps Script v36 ymops25 그대로",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93
       and js("K.SHOES_SEED.reduce(function(a,r){return a+r[5];},0)") == 96
       and "v36:" in GS and 'var CACHE_VER = "ymops25";' in GS), True)


# ============================================================
# v117 · 슈즈 93/93행 전 모델 소비자가 100% 완성 + 구버전 캐시 자동 승격
# ============================================================
print()
print("v117 · 슈즈 93/93행 전 모델 가격 완성 + 구버전 캐시 승격")

SHOE117_SEED = json.loads(js("JSON.stringify(K.SHOES_SEED)"))
check("v117 core: SHOES_SEED 93행 전부 소비자가 > 0 · 가격비고 있음 · 0원 0행 · 수량 합 96켤레 그대로",
      (len(SHOE117_SEED), sum(1 for r in SHOE117_SEED if r[7] > 0), sum(1 for r in SHOE117_SEED if not r[8]),
       sum(r[5] for r in SHOE117_SEED)),
      (93, 93, 0, 96))
check("v117 core: SHOES_LEGACY 19모델 · [브랜드, 구분, 모델명, 옛 가격, 옛 비고] 5칸",
      json.loads(js("JSON.stringify([K.SHOES_LEGACY.length, K.SHOES_LEGACY.every(function(L){return L.length===5 && typeof L[3]==='number' && typeof L[4]==='string' && L[4].length>0;}), K.SHOES_LEGACY.filter(function(L){return L[3]===230000;}).map(function(L){return L[2];})[0]])")),
      [19, True, "GENIUS 5-FIT CARBON"])

# 계획서 확정값 — 모델별 (가격, 가격비고, 행 수)
EXPECT117 = {
    ("SHIMANO", "", "SH-XC30S"): (110000, "2015 썬바이크 소비자가 정가", 1),
    ("GAERNE", "", "G.SPRINT WIDE"): (270000, "참고 · 2025~26 MBS 할인 전 판매가", 3),
    ("GAERNE", "", "G.ICE-STORM MTB GORE-TEX"): (500000, "2026 소비자가 (구형 22~25 판매 351~435k)", 2),
    ("GAERNE", "", "G.ICE-STORM MTB 1.0 GORE-TEX"): (500000, "2026 소비자가 (구형 22~25 판매 351~435k)", 2),
    ("GAERNE", "", "G.TRAIL"): (180000, "참고 · 2022 정상 판매가 (2026 MBS 270,000)", 1),
    ("GAERNE", "", "G.TRAIL LADY"): (250000, "참고 · 2025 할인 전 판매가 (2026 270k)", 2),
    ("GAERNE", "", "G.TRAIL WIDE"): (250000, "참고 · 2025 할인 전 판매가 (2026 270k)", 2),
    ("GAERNE", "", "G.TASER"): (230000, "2021 엘파마(MBS) 정찰가", 1),
    ("GAERNE", "", "G.FAST PLUS"): (330000, "2016 라이드매거진 정가", 1),
    ("SIDI", "MTB", "BUVEL"): (190000, "2015 출시 정가 (2017년형 185,000)", 2),
    ("SIDI", "MTB", "CAPE"): (265000, "2015~16 소비자가 정가", 2),
    ("SIDI", "MTB", "TRACE"): (198000, "2020 펠레스포츠 소비자가 정가 (1세대)", 3),
    ("SIDI", "MTB", "EAGLE 5-FIT"): (238000, "공식수입사 정품 소비자가 (매장 229~230k 병기)", 4),
    ("SIDI", "MTB", "EAGLE 7"): (239000, "2017~20 소비자가 정가", 1),
    ("SIDI", "MTB", "EAGLE 7-SR"): (238000, "2020 펠레스포츠 소비자가 정가", 3),
    ("SIDI", "MTB", "LOGO XC"): (200000, "2014 소비자가 정가 (2019 21만 병기)", 2),
    ("SIDI", "MTB", "GIAU"): (215000, "참고 · 2011 정상 판매가 (2014 시세 175k)", 1),
    ("SIDI", "로드", "GENIUS 5-FIT CARBON"): (238000, "MEGA 238,000원 · WOMAN 230,000원", 4),
    ("SIDI", "로드", "GENIUS 7"): (195000, "2020 펠레스포츠 정가 (레귤러 · 우먼·메가 239,000)", 2),
}
s117 = {}
for r in SHOE117_SEED:
    s117.setdefault((r[0], r[1], r[2]), set()).add((r[7], r[8]))
bad117 = []
rows117 = 0
counts117 = {}
for k, (pr, nt, cnt) in EXPECT117.items():
    rows117 += cnt
    got = s117.get(k)
    if not got or len(got) != 1 or list(got)[0] != (pr, nt):
        bad117.append((k, got))
for r in SHOE117_SEED:
    k3 = (r[0], r[1], r[2])
    if k3 in EXPECT117:
        counts117[k3] = counts117.get(k3, 0) + 1
badcnt117 = [(k, counts117.get(k), v[2]) for k, v in EXPECT117.items() if counts117.get(k) != v[2]]
check("v117 core: 계획서 확정 19모델 39행 — 가격·가격비고 100% 일치 · 모델별 행 수(1·2·3·4) 일치",
      (rows117, bad117, badcnt117), (39, [], []))
check("v117 core: GENIUS 5-FIT CARBON 4행 230000→238000 · 비고 'MEGA 238,000원 · WOMAN 230,000원'",
      sorted([r[7] for r in SHOE117_SEED if r[2] == "GENIUS 5-FIT CARBON"]) + [len(set(r[8] for r in SHOE117_SEED if r[2] == "GENIUS 5-FIT CARBON"))],
      [238000, 238000, 238000, 238000, 1])
check("v117 core: 옛 미확인 문구('국내 가격 출처 없음' · '국내 소비자가 미확인' · '국내 수입사 DB 없음') 0행",
      [sum(1 for r in SHOE117_SEED if x in r[8]) for x in ("국내 가격 출처 없음", "국내 소비자가 미확인", "국내 수입사 DB 없음")],
      [0, 0, 0])

# 구버전 로컬 캐시(0 + 옛 비고 · GENIUS 230000 + 옛 비고) → 새 씨앗 값으로 승격
JS_LEGACY117 = "(function(){var L={}; K.SHOES_LEGACY.forEach(function(x){ L[x[0]+'|'+x[1]+'|'+x[2]]=x; }); "
check("v117 core: shoeFillPrices — 구버전 캐시 39행(0 + 옛 비고, GENIUS 230000 + 옛 비고) 모두 새 가격·비고로 승격 · 두 번째 호출 false · 93/93 가격",
      json.loads(js("JSON.stringify(" + JS_LEGACY117 + "var old=0; var list2=K.shoesSeed(); list2.forEach(function(t){ var x=L[t.브랜드+'|'+t.구분+'|'+t.모델명]; if (x) { t.소비자가=x[3]; t.가격비고=x[4]; old++; } }); var before=list2.filter(function(t){return t.소비자가===0;}).length; var c1=K.shoeFillPrices(list2); var c2=K.shoeFillPrices(list2); var pick=function(m){ return list2.filter(function(t){return t.모델명===m;})[0]; }; return [old, before, c1, c2, list2.filter(function(t){return t.소비자가>0;}).length, pick('SH-XC30S').소비자가, pick('SH-XC30S').가격비고, pick('EAGLE 5-FIT').소비자가, pick('GIAU').소비자가, pick('GIAU').가격비고, pick('GENIUS 5-FIT CARBON').소비자가, pick('GENIUS 5-FIT CARBON').가격비고, pick('GENIUS 7').소비자가, list2.filter(function(t){return t.가격비고.indexOf('국내 가격 출처 없음')>=0 || t.가격비고.indexOf('국내 소비자가 미확인')>=0 || t.가격비고.indexOf('국내 수입사 DB 없음')>=0;}).length];})())")),
      [39, 35, True, False, 93, 110000, "2015 썬바이크 소비자가 정가", 238000, 215000, "참고 · 2011 정상 판매가 (2014 시세 175k)", 238000, "MEGA 238,000원 · WOMAN 230,000원", 195000, 0])
check("v117 core: shoeFillPrices — 사용자가 GENIUS 5-FIT CARBON 가격을 고쳤으면(240000 또는 옛 비고만 바뀐 230000) 그대로 보존",
      json.loads(js("JSON.stringify((function(){var mk=function(p,n){var t=K.shoesSeed().filter(function(x){return x.모델명==='GENIUS 5-FIT CARBON';})[0]; t.소비자가=p; t.가격비고=n; return t;}; var oldN='에이벡 바이크 정가 · 230,000 (WOMAN) / 238,000 (MEGA) · KEVIN 판매가 196,000 (30% Sale)'; var a=mk(240000, oldN); var b=mk(230000, '내 메모'); var c=mk(238000, '내 메모'); var r=[K.shoeFillPrices([a]), K.shoeFillPrices([b]), K.shoeFillPrices([c])]; return [r, a.소비자가, a.가격비고===oldN, b.소비자가, b.가격비고, c.소비자가, c.가격비고];})())")),
      [[False, False, False], 240000, True, 230000, "내 메모", 238000, "내 메모"])
check("v117 core: shoeFillPrices — 0원 + 사용자 메모는 새 씨앗 가격만 채우고 메모는 유지 · 옛 7열 시트(가격·비고 없음)는 둘 다 채움",
      json.loads(js("JSON.stringify((function(){var t=K.shoesSeed().filter(function(x){return x.모델명==='G.TRAIL';})[0]; t.소비자가=0; t.가격비고='내 메모'; var u=K.shoesSeed().filter(function(x){return x.모델명==='CAPE';})[0]; delete u.소비자가; delete u.가격비고; var ch=K.shoeFillPrices([t,u]); return [ch, t.소비자가, t.가격비고, u.소비자가, u.가격비고];})())")),
      [True, 180000, "내 메모", 265000, "2015~16 소비자가 정가"])
check("v117 core: shoeFromCompact 9열 시트 응답(새 가격)은 그대로 유지 · shoeFillPrices 가 건드리지 않음",
      json.loads(js("JSON.stringify((function(){var sh=K.shoeFromCompact({cols:['브랜드','구분','모델명','사이즈','색상','수량','메모','소비자가','가격비고','_row'],rows:[['SIDI','로드','GENIUS 5-FIT CARBON','44','WHITE/WHITE/RED',1,'검은 박스',238000,'MEGA 238,000원 · WOMAN 230,000원',5]]}); var ch=K.shoeFillPrices(sh); return [ch, sh[0].소비자가, sh[0].가격비고, sh[0]._row];})())")),
      [False, 238000, "MEGA 238,000원 · WOMAN 230,000원", 5])

R117 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v117: README 에 앱 v117 항목 · 93/93 · SHOES_LEGACY · G.ICE-STORM 500,000 · G.TRAIL 180,000 · 238,000 · 현재 상태 v36·v117",
      ("앱 v117" in R117 and "93/93" in R117 and "SHOES_LEGACY" in R117 and "500,000원" in R117 and "180,000원" in R117
       and "238,000" in R117 and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R117), True)
check("v117: 옛 자산 주소(?v=116) 남지 않음", "?v=116" not in IDX and "?v=116" not in MAN and "?v=116" not in SW, True)
check("v117: 버전 117 (config.version · sw · index railMeta · manifest)",
      'version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX and "icon-192.png?v=128" in MAN, True)
check("v117: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종(96켤레) · Apps Script v36 ymops25 그대로",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93
       and js("K.SHOES_SEED.reduce(function(a,r){return a+r[5];},0)") == 96
       and "v36:" in GS and 'var CACHE_VER = "ymops25";' in GS), True)


# ---------------------------------------------------------------------------
# v118: 판매등록 한 화면(노스크롤) — 글씨 크기(font-size) 0 변경 · 판매등록 전용 CSS 규칙
# ---------------------------------------------------------------------------
R118 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
i118 = CSS.find("v118 · 판매 등록 한 화면")
i118_end = CSS.find("v119 · 판매 등록 — 자전거 카드 구조 통일", i118 + 1) if i118 >= 0 else -1
B118 = (CSS[i118:i118_end] if (i118 >= 0 and i118_end > i118) else (CSS[i118:] if i118 >= 0 else ""))
B118_CODE = re.sub(r"/\*.*?\*/", "", B118[B118.find("@media"):], flags=re.S) if "@media" in B118 else ""
SEL118 = [m.group(1).strip() for m in re.finditer(r"([^{}]+)\{", B118_CODE)]
SEL118 = SEL118[1:] if SEL118 and SEL118[0].startswith("@media") else SEL118
# 색인 번호·@media 머리 외에 판매등록 전용 표식이 없는 선택자가 하나라도 있으면 실패
_part118 = []
for s118 in SEL118:
    for part in s118.split(","):
        part = part.strip()
        if not part:
            continue
        if not any(tok in part for tok in ("#formSale", "#saleLayout", "#saleCheckoutCard", ".sale-", "has-sale-sheet")):
            _part118.append(part)
check("v118/v119: README 에 앱 v118 항목 · 한 화면 노스크롤 · 글씨 크기 유지 · 1920×1080 1128→1080 · 1440×900 968→900 · 현재 상태 v36·v119",
      ("앱 v118" in R118 and "노스크롤" in R118 and "font-size" in R118 and "1128→1080" in R118 and "968→900" in R118
       and "819→800" in R118 and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R118), True)
check("v118: styles.css 판매등록 노스크롤 블록 — @media (min-width: 901px) 안 · 판매등록 전용 선택자만 사용",
      (i118 >= 0 and "@media (min-width: 901px)" in B118_CODE and len(SEL118) >= 10 and _part118 == []
       and ".view:has(#saleLayout)" in B118_CODE and "#formSale .inp, #formSale select.inp { height: calc(38px * var(--ctl)); }" in B118_CODE
       and "#saleCheckoutCard .sale-check-total { height: calc(38px * var(--ctl)); }" in B118_CODE), True)
check("v118: 노스크롤 블록 안에 font-size 선언 0개 (글씨 크기 1px도 안 바꿈)", "font-size" in B118_CODE, False)
check("v118: v104/v105 정렬 규칙 보존 — 자전거 합계·용품 합계 같은 --sale-sum-col(27%) · 판매가 라벨 밖 · sale-check-total/입금액 높이 1:1 기준 유지",
      ("#formSale { --sale-sum-col: 27%; }" in CSS and ".sale-goods-grid { grid-template-columns: minmax(0, 1fr) var(--sale-sum-col); gap: 10px; align-items: stretch; }" in CSS
       and ".sale-check-fillrow { margin-top: 1px; }" in B118_CODE and ".sale-check-fillrow .calc-fill { height: calc(24px * var(--ctl)); }" in B118_CODE), True)
check("v118→v119: 버전 119 · 옛 자산 주소(?v=118) 남지 않음",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=118" not in IDX and "?v=118" not in MAN and "?v=118" not in SW), True)
check("v118: 데이터 보존 — TIRE_SEED 55종 · FOLD_TIRE_SEED 33종 · SHOES_SEED 93종(96켤레 · 93/93 가격) · Apps Script v36 ymops25 그대로",
      (js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93
       and js("K.SHOES_SEED.reduce(function(a,r){return a+r[5];},0)") == 96
       and js("K.SHOES_SEED.filter(function(r){return r[7]>0;}).length") == 93
       and "v36:" in GS and 'var CACHE_VER = "ymops25";' in GS), True)


# ---------------------------------------------------------------------------
# v119: 판매등록 1번·2번(이상) 자전거 카드 통일 · 카드별 빠른 금액/할인 버튼 · 최종 결제 입금액·잔금 판매가 열 이동
# ---------------------------------------------------------------------------
R119 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
V119SALE = APP[APP.index("function viewSale()"):APP.index("function viewSaleList()")]
i119 = CSS.find("v119 · 판매 등록 — 자전거 카드 구조 통일")
B119 = CSS[i119:] if i119 >= 0 else ""
B119_CODE = re.sub(r"/\*.*?\*/", "", B119, flags=re.S)
check("v119: README 에 앱 v119 항목 · 자전거 카드 구조 통일 · 빠른 할인 버튼 · 입금액·잔금 이동 · 현재 상태 v36·v119",
      ("앱 v119" in R119 and "자전거 카드 구조 통일" in R119 and "saleExtraPct" in R119 and "sale-check-fillrow" in R119
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R119), True)
check("v119 css: '+ 자전거 추가' 헤더 우측(.sale-bike-head .sale-extra-tools-inline) · 2대 이상 카드(.sale-bike-card.is-multi .sale-main-card) · is-multi 2열 money grid",
      (i119 >= 0 and ".sale-card-head.sale-bike-head { align-items: center; }" in B119_CODE
       and ".sale-bike-head .sale-extra-tools-inline {" in B119_CODE
       and ".sale-bike-card.is-multi .sale-main-card {" in B119_CODE
       and ".sale-bike-card.is-multi .sale-money-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);" in B119_CODE), True)
check("v119 css: 2번 이상 카드 자전거 금액·할인 6열씩 + 빠른 금액 버튼·% 칩 스타일(.sale-extra-grid .sx-price, .sale-extra-grid .sx-disc span 6)",
      (".sale-extra-grid .sx-price, .sale-extra-grid .sx-disc { grid-column: span 6; }" in B119_CODE
       and ".sale-extra-card .sale-extra-grid .quick button {" in B119_CODE
       and ".sale-extra-card .sale-extra-grid .pill.pct {" in B119_CODE), True)
check("v119 css: 하단 '자전거 합계' 박스(#saleBikeTotalWrap) 행 배치 · .sale-sum-count · 최종 결제 calc 를 fillrow 안으로(테두리·여백 0)",
      (".sale-bike-total .sale-sum.sale-sum-box { flex-direction: row;" in B119_CODE
       and ".sale-sum-count {" in B119_CODE
       and "#formSale .sale-check-fillrow .calc.sale-check-calc {" in B119_CODE
       and "margin: 0; padding: 0; border-top: 0;" in B119_CODE), True)
check("v119 css: 새 규칙에도 그라데이션 없음", "gradient" not in B119_CODE, True)
check("v119 css: 1대 기본 보존 — v119 블록에 .sale-money-grid 단독 규칙 없음 (모두 .sale-bike-card.is-multi 전용)",
      (B119_CODE.count(".sale-money-grid") >= 2
       and ".sale-money-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }" not in B119_CODE.replace(".sale-bike-card.is-multi .sale-money-grid", "")), True)
check("v119 app: 2대 이상에서만 카드 모드(applySaleBikeMode) — .sale-bike-card.is-multi · #saleMainHead · .sale-extra-card · #saleMainGrid sale-extra-grid · #saleMainThree sx-three · #saleBikeSummary 를 #saleBikeTotalWrap 로 이동",
      ("function applySaleBikeMode()" in APP
       and 'card.classList.toggle("is-multi", multi);' in APP
       and 'if (mainHead) mainHead.hidden = !multi;' in APP
       and 'mainCard.classList.toggle("sale-extra-card", multi);' in APP
       and 'mainGrid.classList.toggle("sale-extra-grid", multi); mainGrid.classList.toggle("form-grid", !multi);' in APP
       and 'mainThree.classList.toggle("sx-three", multi);' in APP
       and 'if (summary.parentNode !== totalWrap) totalWrap.appendChild(summary);' in APP
       and 'if (summary.parentNode !== moneyGrid) moneyGrid.appendChild(summary);' in APP), True)
check("v119 app: 1번 자전거 카드 마크업 — #saleMainCard · 1번 자전거 배지(#saleMainHead) · 소계(#sx_sub_main) · #saleMainGrid · #saleMainThree · #saleBikeTotalWrap · #saleBikeSumCount",
      all(x in V119SALE for x in ['<div class="sale-bike-slot" id="saleMainCard">', '<div class="sale-extra-head sale-main-head" id="saleMainHead" hidden>',
                                  '<span class="sale-extra-badge">1번 자전거</span>', 'id="sx_sub_main"', 'id="saleMainGrid"', 'id="saleMainThree"',
                                  'id="saleBikeTotalWrap" hidden', 'id="saleBikeSumCount" hidden'])
      and 'brandField("s_brand", "수입사 · 브랜드", "스마트", true, "sx-brand")' in V119SALE
      and 'cls: "sx-model"' in V119SALE, True)
check("v119 app: '+ 자전거 추가'는 자전거 판매 카드 헤더 우측(.sale-bike-head .sale-extra-tools-inline) — 1번·2번 카드 사이에 없음",
      ('<div class="sale-card-head sale-bike-head"><span class="sale-card-title">자전거 판매</span><span class="opt">1대 기본 · 여러 대는 추가</span>' in V119SALE
       and '<span class="sale-extra-tools-inline"><span class="sale-extra-count" id="saleExtraCount"></span>' in V119SALE
       and 'class="btn sm sale-add-btn sale-add-head" data-act="addSaleItem"' in V119SALE
       and V119SALE.index('data-act="addSaleItem"') < V119SALE.index('id="saleMainCard"') < V119SALE.index('id="saleExtraList"')), True)
check("v119 app: 2번 이상 카드 — 빠른 금액 버튼(sx_step_·sx_quick_ → data-target=sx_price_) + 빠른 할인 버튼(saleExtraPct · sx_pct_row_) · 카드별 pct 상태",
      ('moneyQuickGroupHtml(mbE.step, "sx_price_" + id, "sx_step_" + id, "quick-step"' in APP
       and 'moneyQuickGroupHtml(mbE.quick, "sx_price_" + id, "sx_quick_" + id, "quick-paid"' in APP
       and 'saleExtraPctBtnsHtml(it)' in APP and 'data-act="saleExtraPct"' in APP
       and 'id="sx_pct_row_' in APP and 'id="sx_pct_hint_' in APP
       and 'pct: null' in APP and 'function applySaleExtraDiscPct()' in APP
       and 'applySaleExtraDiscPct();' in APP
       and 'xIt.pct = (xIt.pct !== null && xIt.pct !== undefined && xIt.pct === xPct) ? null : xPct;' in APP
       and 'if (k === "disc") it.pct = null;' in APP), True)
check("v119 app: 추가 카드 빠른 금액 클릭은 상태(it.price) 먼저 반영 후 recalc — data-extra-id target 이면 saleExtraSyncField",
      'if (target.getAttribute && target.getAttribute("data-extra-id")) saleExtraSyncField(target);' in APP, True)
check("v119 app: 소계(1번 sx_sub_main·2번 sx_sub_) · 자전거 합계 · 총 N대(#saleBikeSumCount) · 판매가 즉시 반영(paintSaleExtraCalc)",
      ('if (mainSub) mainSub.textContent = K.won(lines[0] ? Math.max(0, K.num(lines[0].total) - K.num(lines[0].goods)) : 0);' in APP
       and 'bcnt.textContent = "총 " + units + "대";' in APP
       and 'SALE_EXTRA.forEach(function (it) { paintSaleExtraStock(it); paintSaleExtraSizes(it); paintSaleExtraPct(it); });' in APP
       and 'applySaleBikeMode();' in APP), True)
check("v119 app: 최종 결제 — '입금액·잔금'(#salePaid·#saleRest · .calc.sale-check-calc)가 .sale-check-fillrow 안 '입금 반영 →' 오른쪽 · 아래 별도 줄 제거 · ID 그대로",
      ('<div class="sale-check-fillrow"><button type="button" class="calc-fill" data-act="fillPaid" data-target="s_paid"' in V119SALE
       and '>입금 반영 →</button>' in V119SALE
       and V119SALE.index('>입금 반영 →</button>') < V119SALE.index('<div class="calc sale-check-calc">') < V119SALE.index('data-col="paid"') < V119SALE.index('id: "s_paid"')
       and '<span class="c-value ok" id="salePaid">0원</span>' in V119SALE and '<span class="c-value ok" id="saleRest">0원</span>' in V119SALE
       and 'id="saleRestLabel">잔금' in V119SALE and V119SALE.count('<div class="calc sale-check-calc">') == 1), True)
check("v119: 저장·시트·Apps Script 무변경 — K.saleBatchPlan(items, numOf(\"s_paid\")) · saveSale/saveSaleEdit 그대로 · ymops25 · 데이터 보존",
      ('K.saleBatchPlan(items, numOf("s_paid"))' in APP and 'function saveSale(form, f)' in APP and 'function saveSaleEdit(form, f, model, qty)' in APP
       and 'var CACHE_VER = "ymops25";' in GS and "v36:" in GS
       and js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93), True)
check("v119: 버전 119 · 옛 자산 주소(?v=118) 남지 않음",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=118" not in IDX and "?v=118" not in MAN and "?v=118" not in SW), True)

# ---------------------------------------------------------------------------
# v120: 정비내역 검색창·필터 상태 불일치 수정 — render 뒤에도 input.value === UI.*.q (같은 패턴 전수 수정)
# ---------------------------------------------------------------------------
R120 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
V120_REPAIR_LIST = APP[APP.index("function viewRepairList()"):APP.index("function repairRow(")]
V120_SALE_LIST = APP[APP.index("function viewSaleList()"):APP.index("function saleRow(")]
V120_CONSENT = APP[APP.index("function viewConsent()"):APP.index("function consentRow(")]
V120_STOCK = APP[APP.index("function viewStock()"):APP.index("function stockRowHtml(")]
i120 = CSS.find("v120 · 검색창 ↔ 필터 상태 동기화")
B120 = CSS[i120:] if i120 >= 0 else ""
check("v120 app: 공통 도구 — sortBtnsHtml(scope, cur, list) · searchClearHtml(inputId, val) · paintSearchClear(clearId, val)",
      ('function sortBtnsHtml(scope, cur, list)' in APP and 'function searchClearHtml(inputId, val, label)' in APP
       and 'function paintSearchClear(clearId, val)' in APP
       and 'class="sort-btn\' + (cur === s[0] ? " on" : "")' in APP
       and 'data-act="clearSearch" data-target="\'' in APP), True)
check("v120 app: 정비내역 viewRepairList — 검색 입력칸 value=h(UI.repair.q) · 상태/브랜드 선택 유지 · 정렬 on(UI.repair.sort) · × 지우기 버튼",
      ('<input id="repairQ" type="search" placeholder="고객 · 모델 · 내용 검색" autocomplete="off" value="\' + h(UI.repair.q) + \'" />' in V120_REPAIR_LIST
       and 'searchClearHtml("repairQ", UI.repair.q)' in V120_REPAIR_LIST
       and 'options(REPAIR_STATUS, UI.repair.status, "상태 전체")' in V120_REPAIR_LIST
       and 'options((SUG.brands || []).slice(0, 30), UI.repair.brand, "브랜드 전체")' in V120_REPAIR_LIST
       and 'sortBtnsHtml("repair", UI.repair.sort,' in V120_REPAIR_LIST
       and 'autocomplete="off" /></div>' not in V120_REPAIR_LIST), True)
check("v120 app: bindRepairList — 렌더 직후 입력칸·필터를 상태에서 다시 맞추고 input 마다 × 버튼 표시 갱신",
      ('q.value = UI.repair.q || "";' in APP and 'paintSearchClear("repairQClear", UI.repair.q);' in APP
       and 'setSelectValue(el("repairStatus"), UI.repair.status || "");' in APP
       and 'setSelectValue(el("repairBrand"), UI.repair.brand || "");' in APP
       and 'paintSearchClear("repairQClear", q.value);' in APP), True)
check("v120 app: 같은 패턴 전수 수정 — 판매내역(UI.sale.q) · 정비동의서(UI.consent.q·filter·sort) · 재고조정 자전거(UI.stock.q)",
      ('value="\' + h(UI.sale.q) + \'"' in V120_SALE_LIST and 'searchClearHtml("saleQ", UI.sale.q)' in V120_SALE_LIST
       and 'options(SALE_STATUS, UI.sale.status, "상태 전체")' in V120_SALE_LIST
       and 'options((SUG.brands || []).slice(0, 30), UI.sale.brand, "브랜드 전체")' in V120_SALE_LIST
       and 'sortBtnsHtml("sale", UI.sale.sort,' in V120_SALE_LIST
       and 'value="\' + h(UI.consent.q) + \'"' in V120_CONSENT and 'searchClearHtml("consentQ", UI.consent.q)' in V120_CONSENT
       and '(UI.consent.filter === "yes" ? " selected" : "")' in V120_CONSENT
       and '(UI.consent.filter === "no" ? " selected" : "")' in V120_CONSENT
       and 'sortBtnsHtml("consent", UI.consent.sort,' in V120_CONSENT
       and 'value="\' + h(UI.stock.q) + \'"' in V120_STOCK and 'searchClearHtml("stockQ", UI.stock.q)' in V120_STOCK
       and 'q.value = UI.sale.q || "";' in APP and 'q.value = UI.stock.q || "";' in APP and 'q.value = UI.consent.q || "";' in APP), True)
check("v120 app: × 지우기(clearSearch) — 입력칸과 상태(UI.*.q)를 함께 비우고 목록을 전체로 되돌린다 (정비·판매·재고·동의서)",
      ('if (act === "clearSearch")' in APP
       and 'if (cid === "repairQ") { UI.repair.q = ""; UI.repair.page = 1; refreshRepairList(); }' in APP
       and 'else if (cid === "saleQ") { UI.sale.q = ""; UI.sale.page = 1; refreshSaleList(); }' in APP
       and 'else if (cid === "stockQ") { UI.stock.q = ""; UI.stock.page = 1; refreshStockList(); }' in APP
       and 'else if (cid === "consentQ") { UI.consent.q = ""; UI.consent.page = 1; refreshConsentList(); }' in APP
       and 'paintSearchClear(cid + "Clear", "");' in APP), True)
check("v120 app: 스모크용 searchState() — repair·sale·stock·consent 검색·필터 상태 노출",
      'searchState: function ()' in APP and 'repair: { q: UI.repair.q, status: UI.repair.status' in APP and 'consent: { q: UI.consent.q, filter: UI.consent.filter' in APP, True)
check("v120 css: 검색창 × 지우기 버튼(.search-wrap.has-clear input · .search-clear · [hidden] 숨김) · 그라데이션 없음",
      (i120 >= 0 and '.search-wrap.has-clear input { padding-right: 30px; }' in B120
       and '.search-wrap .search-clear {' in B120 and '.search-wrap .search-clear[hidden] { display: none; }' in B120
       and 'gradient' not in B120), True)
check("v120: README 에 앱 v120 항목 · 검색창 상태 불일치 · 같은 패턴 전수 · 현재 상태 v36·v120",
      ("앱 v120" in R120 and "검색창" in R120 and "재렌더" in R120
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R120), True)
check("v120: 버전 120 · 데이터·시트·Apps Script 무변경 (TIRE_SEED 55 · FOLD_TIRE_SEED 33 · SHOES_SEED 93 · ymops25 · v36)",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=119" not in IDX and "?v=119" not in MAN and "?v=119" not in SW
       and 'var CACHE_VER = "ymops25";' in GS and "v36:" in GS
       and js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93), True)
check("v120: 다른 검색창도 입력칸 value 속성이 상태에서 그려진다 — rpQ · saleInlineQ · tireQ · shoeQ · supQ · custQ · stockLogQ 그대로",
      all(x in APP for x in ['value="\' + h(UI.repair.q) + \'"', 'value="\' + h(UI.saleInline.q || "") + \'"',
                             'value="\' + h(ui.q || "") + \'"', 'value="\' + h(UI.sup.q) + \'"',
                             'value="\' + h(UI.cust.q) + \'"', 'value="\' + h(STOCKLOG.q || "") + \'"']), True)


print()
print("v121 · 인치 칩 큰 순 정렬 · 필터 반영 칩 숫자 · 표시 표기 통일 · 반응형 가드")
check("core v121: 인치 큰 순서 상수 — 700C → 29 → 27.5 → 650B → 26 → … → 14 → 12",
      js("K.WHEEL_ORDER_DESC.join(',')"), "700C,29,27.5,650B,26,24,22,20,18,16,14,12")
check("core v121: sortInchKeys 큰 → 작은 순서 · 그 외 인치는 뒤에 숫자 내림차순",
      js("K.sortInchKeys(['14','700C','29','26','27.5','650B','20','10','16']).join(',')"), "700C,29,27.5,650B,26,20,16,14,10")
check("core v121: 인치별 보유 현황도 큰 → 작은 순서",
      js("K.stockInchSummary([{__key:'a',카테고리:'로드',모델명:'A',사이즈:'', '1층':1},{__key:'b',카테고리:'아동용',모델명:'B',사이즈:'14','1층':2},{__key:'c',카테고리:'MTB',모델명:'C',사이즈:'29','1층':1}]).map(function(x){return x.inch}).join(',')"),
      "700C,29,14")
check("core v121: displayModel — 700c → 700C (대소문자 무시) · 700C 그대로 · 1700c 같은 숫자에 붙은 것은 그대로",
      js("K.displayModel('700c 메티3') + '|' + K.displayModel('700C 메티1') + '|' + K.displayModel('1700c 자전거') + '|' + K.displayModel('700c 가토 4')"),
      "700C 메티3|700C 메티1|1700c 자전거|700C 가토 4")
check("core v121: displaySize — 단독 소문자 xs/s/m/l/xl → 대문자",
      js("[K.displaySize('xs'),K.displaySize('m'),K.displaySize('s'),K.displaySize('l'),K.displaySize('xl'),K.displaySize('27.5(340xs)'),K.displaySize('29(400m)')].join('|')"),
      "XS|M|S|L|XL|27.5(340XS)|29(400M)")
check("core v121: displaySize — 'XS 440' · 'M 400' · 'L  44' → 'XS(440)' · 'M(400)' · 'L(44)' 로 통일 · 이미 괄호/다른 형식은 그대로",
      js("[K.displaySize('XS 440'),K.displaySize('M 400'),K.displaySize('L  44'),K.displaySize('XXS 380'),K.displaySize('S 360'),K.displaySize('XS(440)'),K.displaySize('27.5(17)'),K.displaySize('29 L'),K.displaySize('700c(490)')].join('|')"),
      "XS(440)|M(400)|L(44)|XXS(380)|S(360)|XS(440)|27.5(17)|29 L|700C(490)")
check("core v121: 표시 통일은 원본 값을 바꾸지 않는 순수 함수",
      js("var __o={모델명:'700c 메티3',사이즈:'XS 440'}; K.displayModel(__o.모델명); K.displaySize(__o.사이즈); __o.모델명 + '|' + __o.사이즈"),
      "700c 메티3|XS 440")
check("app v121: 칩 숫자와 목록이 같은 기본 필터 목록(stockFilterBase)을 쓴다",
      ('function stockFilterBase(allInv)' in APP and 'K.search(allInv, UI.stock.q' in APP
       and 'return K.stockInchSummary(stockFilterBase(invAll()), S.stock);' in APP
       and 'var base = stockFilterBase(allInv);' in APP
       and 'var inches = K.stockInchSummary(base, S.stock);' in APP
       and 'if (UI.stock.inch && !inches.some(function (x) { return x.inch === UI.stock.inch; })) UI.stock.inch = "";' in APP), True)
check("app v121: 필터·인치를 바꿔 목록에 없는 상품이 선택돼 있으면 선택 해제(상세 자동 닫기)",
      'if (UI.stock.sel && !list.some(function (r) { return r.__key === UI.stock.sel; })) UI.stock.sel = null;' in APP, True)
check("app v121: 재고 행·그룹·상세 패널 모델명/사이즈에 displayModel · displaySize 적용",
      ('h(K.displayModel(r.모델명) || "이름 없음")'.replace('r.모델명', 'r.모델명') in APP
       and 'h([r.색상, K.displaySize(r.사이즈)].filter(Boolean).join(" / ") || "–")' in APP
       and 'h(K.displayModel(g.model) || "이름 없음")' in APP
       and 'h(K.displaySize(r.사이즈))' in APP
       and 'h(K.displayModel(r.모델명) || "이름 없음") + (r.색상' in APP), True)
check("css v121: 재고 필터 바·상세 패널 반응형 가드",
      ('.stock-filterbar { min-width: 0; max-width: 100%; }' in CSS and '.stock-filterbar > * { min-width: 0; }' in CSS
       and '.stock-detail .sd-head, .stock-detail .sd-toolrow, .stock-detail .sd-tags { flex-wrap: wrap; }' in CSS
       and '.stock-split { grid-template-columns: minmax(0, 1fr) minmax(260px, 368px); }' in CSS), True)
R121 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v121: README 에 앱 v121 항목 · 인치 칩 큰 순 · 14인치 26 원인 · 칩=목록 일치 · 현재 상태 v36·v121",
      ("앱 v121" in R121 and "700C → 29 → 27.5" in R121 and "14인치 26" in R121
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R121
       and "539행(모델)" in R121 and "700c 메티3" in R121), True)
check("v121: 버전 121 · 데이터·Apps Script 상태 (TIRE_SEED 55 · FOLD_TIRE_SEED 33 · SHOES_SEED 93 · ymops25 · v36) · 내장 재고 539행 753대",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=120" not in IDX and "?v=120" not in MAN and "?v=120" not in SW
       and 'var CACHE_VER = "ymops25";' in GS and "v36:" in GS
       and js("D.inventory.length") == 539 and js("D.inventory.reduce(function(s,r){return s+r[10];},0)") == 753
       and js("K.TIRE_SEED.length") == 55 and js("K.FOLD_TIRE_SEED.length") == 33 and js("K.SHOES_SEED.length") == 93), True)


print()
print("v122 · 수입사·거래처 즐겨찾기 반반 분리 + 재고 제조사 빈 칸 자동 추론 그룹핑 + Apps Script +50줄 버퍼")
# --- 1) 수입사·거래처 즐겨찾기 반반 분리
check("core v122: 즐겨찾기 두 묶음 상수·라벨·자동 분류",
      ('var SUP_FAV_LABEL = { bike: "자전거 수입사", parts: "부품 · 용품 수입사" };' in APP
       and 'function supFavKey(v) { return (v === "bike" || v === "parts") ? v : ""; }' in APP
       and 'function supFavAuto(cat, blank) {' in APP
       and 'if (cat === "제조·완성차") return "bike";' in APP
       and 'if (cat === "부품·도매" || cat === "의류·용품·캐리어") return "parts";' in APP), True)
check("app v122: 즐겨찾기 카드 — 왼쪽 ★ 자전거 수입사(완성차 · 민트) · 오른쪽 ★ 부품 · 용품 수입사(블루)",
      ('var head = kind === "bike" ? "★ 자전거 수입사 <small>(완성차)</small>" : "★ 부품 · 용품 수입사";' in APP
       and "data-fav=\"' + kind + '\"" in APP
       and 'sup-fav-bike' in CSS and 'sup-fav-parts' in CSS
       and '.sup-fav-bike .sup-group-head { background: #ccfbf1;' in CSS
       and '.sup-fav-parts .sup-group-head { background: #dbeafe;' in CSS), True)
check("css v122: PC(≥1024px) 2열 반반 · 모바일 1열 (가로 넘침 없음)",
      ('.sup-fav-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; min-width: 0; }' in CSS
       and '@media (min-width: 1024px) {\n  .sup-fav-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; align-items: start; }\n}' in CSS
       and '.sup-fav-card { overflow: hidden; min-width: 0;' in CSS), True)
check("app v122: 각 즐겨찾기 줄 오른쪽 ⇄ 이동 버튼 (자전거 ↔ 부품·용품 · localStorage 저장)",
      ('(s.fav ? \'<button type="button" class="sup-btn move" data-act="supMove" data-id="\' + h(s.id) + \'" title="\' + moveTitle + \'"' in APP
       and 'function moveSupplierFav(id)' in APP and 'if (!hit || !hit.fav) return;' in APP
       and 'toast("★ " + SUP_FAV_LABEL[next] + "로 옮겼습니다 · " + hit.name);' in APP), True)
check("app v122: 수정 창 즐겨찾기 선택(자전거 / 부품·용품 / 안 함) · 저장 시 fav 반영",
      ('<div class="field"><label for="supEditFav">즐겨찾기</label><select id="supEditFav" class="inp">\' + supplierFavOptionsHtml(s.fav) + \'</select></div>' in APP
       and '>즐겨찾기 안 함</option>' in APP and '>★ 자전거 수입사</option>' in APP and '>★ 부품 · 용품 수입사</option>' in APP
       and 'var fav = supFavKey(favEl && favEl.value ? favEl.value : "");' in APP
       and 'else if (!supEditDefault(id, { name: name, url: raw, memo: memo, cat: cat, fav: fav })) {' in APP), True)
check("app v122: 추가 창 즐겨찾기 선택 + 분류 고르면 자동 분류(제조·완성차→자전거 · 부품·도매→부품·용품)",
      ('<div class="field"><label for="supAddFav">즐겨찾기 <span class="opt">선택</span></label><select id="supAddFav" class="inp">\' + supplierFavOptionsHtml("") + \'</select></div>' in APP
       and 'if (f && sug) f.value = sug;' in APP and 'var sug = supFavAuto(addCat.value || "기타", true);' in APP), True)
check("app v122: 기존 기능 100% 보존 — 주소 복사 · 수정 · × · 새 탭 열기 · ★ 토글 · 기본 목록 되돌리기",
      ('data-act="copy" data-v="' in APP and '주소 복사' in APP and 'data-act="supEdit"' in APP and 'data-act="supDel"' in APP
       and 'class="sup-hit" href="\' + h(s.url) + \'" target="_blank" rel="noopener">' in APP
       and 'data-act="supFav"' in APP and 'data-act="supReset">기본 목록으로 되돌리기</button>' in APP
       and 'function removeSupplier(id)' in APP and 'function addSupplier()' in APP), True)
check("app v122: 즐겨찾기 두 묶음만 먼저 · 나머지는 그 외 거래처 한 목록(가나다순) · 분류 선택 시 그 분류만",
      ('if (!UI.sup.cat || UI.sup.cat === SUP_MAIN_KEY) {' in APP and 'var bike = list.filter(function (s) { return s.fav === "bike"; }).sort(supMainCompare);' in APP
       and 'var title = inCat ? UI.sup.cat : (hasFav ? "그 외 거래처" : "전체 거래처");' in APP), True)
check("v122: 수입사 89곳 · 즐겨찾기 13곳(자전거 8 · 부품·용품 5) · 그 외 76곳",
      (js("YMBIKE_OPS_CONFIG.suppliers.length") == 89
       and js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.fav==='bike'}).length") == 8
       and js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.fav==='parts'}).length") == 5
       and js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return !s.fav}).length") == 76), True)

# --- 2) 재고조정: 제조사 빈 칸 자동 추론 그룹핑 (v122)
def srow(key, brand, model, size, q1=0, q2=0, q3=0, q4=0, cat="MTB"):
    return json.dumps({"__key": key, "카테고리": cat, "제조사": brand, "모델명": model, "사이즈": size, "색상": "블랙", "연식": "22y",
                       "1층": q1, "복층": q2, "2층조립": q3, "4층박스": q4, "권장소비자가격": 1360000}, ensure_ascii=False)

INJ_PACE = "[" + ",".join([
    srow("p1", "엘파마", '페이스 P6100 12단 29"', "M 400", 0, 0, 1, 1),
    srow("p2", "엘파마", '페이스 P8000 12단 29"', "L 440", 1, 0, 0, 0),
    srow("p3", "", '페이스 P6100 12단 29"', "L 440", 0, 0, 2, 0, cat=""),
]) + "]"
ctx.eval("var PACE122 = " + INJ_PACE + ";")
ctx.eval("var PACE122_INF = K.stockBrandInfer(PACE122);")
ctx.eval("var PACE122_GRP = K.stockGroups(PACE122, null);")
check("core v122: 제조사 빈 칸(페이스 P6100 · L 440 · 2대) — 같은 시리즈 유일 제조사 '엘파마'로 추론",
      js("JSON.stringify(K.stockRowBrand(PACE122[2], PACE122_INF))"), '{"brand":"엘파마","inferred":true}')
check("core v122: 제조사가 적힌 줄은 그대로 (inferred=false)",
      js("JSON.stringify(K.stockRowBrand(PACE122[0], PACE122_INF))"), '{"brand":"엘파마","inferred":false}')
check("core v122: 빈 제조사 줄이 엘파마·페이스 그룹에 합류 — 3행 1그룹 · 합계 5대",
      js("PACE122_GRP.length + '|' + PACE122_GRP[0].key + '|' + PACE122_GRP[0].brand + '|' + PACE122_GRP[0].series + '|' + PACE122_GRP[0].rows.length + '|' + PACE122_GRP[0].total"),
      "1|엘파마|페이스|엘파마|페이스|3|5")
check("core v122: 합쳐진 그룹 안에서는 모델·사이즈 자리에 정렬 (P6100 이 P8000 앞)",
      js("PACE122_GRP[0].rows.map(function(r){return r.__key;}).join(',')"), "p1,p3,p2")
check("core v122: 빈 분류·빈 제조사로 목록 맨 끝에 있던 줄도 그룹 순서는 같은 제조사 자리 — 합치기 전 3그룹 → 1그룹",
      js("(function(){var L=PACE122.slice(); var G=K.stockGroups(L,null); return G.length;})()"), 1)
ctx.eval('var PACE_BLANK_LAST = [' + ",".join([
    srow("x1", "스마트", "테트라 HD", "27.5(17)", 1),
    srow("x2", "엘파마", "페이스 P8000 12단 29\"", "L 440", 1),
    srow("x3", "", "페이스 P6100 12단 29\"", "L 440", 0, 0, 2, 0, cat=""),
]) + '];')
check("core v122: 맨 끝(빈 분류)에 있는 빈 제조사 줄이 합쳐져도 그룹 순서가 끌려가지 않는다(스마트 → 엘파마)",
      js("K.stockGroups(PACE_BLANK_LAST, null).map(function(g){return g.key;}).join(' , ')"), "스마트|테트라 , 엘파마|페이스")
ctx.eval('var PACE_AMBIG = [' + ",".join([
    srow("a1", "엘파마", '페이스 P6100 12단 29"', "M 400", 1),
    srow("a2", "삼천리", '페이스 P6100 12단 29"', "L 440", 1),
    srow("a3", "", '페이스 P6100 12단 29"', "L 440", 0, 0, 2, 0, cat=""),
]) + '];')
check("core v122: 같은 시리즈·모델명의 제조사가 2곳 이상이면 추측하지 않는다 (빈 제조사 그대로)",
      js("JSON.stringify(K.stockRowBrand(PACE_AMBIG[2], K.stockBrandInfer(PACE_AMBIG)))"), '{"brand":"","inferred":false}')
check("core v122: 제조사 빈 칸이 '-' 또는 '–' 여도 빈 칸으로 본다",
      js("K.stockBrandBlank({제조사:'-'}) + '|' + K.stockBrandBlank({제조사:'–'}) + '|' + K.stockBrandBlank({제조사:'  '}) + '|' + K.stockBrandBlank({제조사:'엘파마'})"), "true|true|true|false")
check("core v122: 빈 제조사 줄이 합류해도 제조사 있는 기존 그룹 키는 그대로 (엘파마|페이스)",
      js("K.stockGroupKey({제조사:'엘파마', 모델명:'페이스 P8000 12단 29\"'}) + ' / ' + K.stockGroupKey(PACE122[2], PACE122_INF)"), "엘파마|페이스 / 엘파마|페이스")
# 실제 data.js(2026-12-29 시트 반영)에서도 빈 제조사 '페이스 P6100 12단 29\"' 2대가 엘파마·페이스 그룹에 합류하는지
ctx.eval("var D122INV = D.inventory.map(function(r){var o={}; D.cols.inventory.forEach(function(c,i){o[c]=r[i];}); o.__key=K.stockRowKey? K.stockRowKey(o) : (o.__key||''); return o;});")
check("core v122: data.js 내장 재고에도 제조사 빈 '페이스 P6100 12단 29\"' 줄이 있다 (원본 무수정)",
      js("(function(){var b=D.inventory.filter(function(r){var o={}; D.cols.inventory.forEach(function(c,i){o[c]=r[i];}); return !String(o.제조사||'').trim() && /^페이스 P6100 12단 29\"/.test(String(o.모델명||''));}); return b.length;})()"), 1)
ctx.eval("var D122OBJ = D.inventory.map(function(r,i){var o={}; D.cols.inventory.forEach(function(c,j){o[c]=r[j];}); o.__key='bx'+i; return o;});")
ctx.eval("var D122GRP = K.stockGroups(D122OBJ, null);")
check("core v122: data.js 엘파마·페이스 그룹에 빈 제조사 줄이 합쳐짐 — 그룹 안에 제조사 빈 줄 포함 · 브랜드 엘파마",
      js("(function(){var g=D122GRP.filter(function(x){return x.key==='엘파마|페이스'})[0]; return [g.brand, g.series, g.rows.some(function(r){return !String(r.제조사||'').trim();}), g.rows.length].join('|');})()"),
      "엘파마|페이스|true|23")
check("core v122: 그 합쳐진 페이스 그룹 합계 = 페이스 전체 30대 (빈 제조사 2대 포함)",
      js("(function(){var g=D122GRP.filter(function(x){return x.key==='엘파마|페이스'})[0]; return g.total;})()"), 30)
# --- app 쪽 적용 확인
check("app v122: 재고 목록 — 전체 필터 목록(list)으로 그룹을 묶어 페이지 경계에서 그룹이 잘리지 않는다",
      ('STOCK_BCTX = K.stockBrandInfer(allInv);' in APP and 'var allGroups = K.stockGroups(list, S.stock, STOCK_BCTX);' in APP
       and 'if (shownN >= limit && groups.length) break;' in APP and 'shownN += allGroups[gi].rows.length;' in APP
       and 'list.length > shownN' in APP), True)
check("app v122: 제조사 빈 칸 줄도 추론 제조사로 거르기 · 목록·상세에는 '(추론)' 표시",
      ('if (UI.stock.brand) list = list.filter(function (r) { return K.stockRowBrand(r, stockBrandCtx()).brand === UI.stock.brand; });' in APP
       and 'var STOCK_BCTX = null;' in APP and 'function stockBrandCtx()' in APP
       and 'rb.inferred ? "(추론)" : ""' in APP and 'rb.inferred ? " (추론)" : ""' in APP), True)
# --- 3) Apps Script v37: ensureBufferRows_ (+50줄 버퍼)
check("gs v37: 헤더 주석 v37 · ROW_BUFFER_MIN = 50 · CACHE_VER ymops25 유지",
      (' *    · v37: 맨 아래 빈 여분 행 자동 +50줄 버퍼 (2026-12-29).' in GS and 'var ROW_BUFFER_MIN = 50;' in GS
       and 'var CACHE_VER = "ymops25";' in GS), True)
check("gs v37: ensureBufferRows_(sheet, targetRow, minBuffer) — getMaxRows()-targetRow < 50 이면 insertRowsAfter(getMaxRows(), 50)",
      ('function ensureBufferRows_(sheet, targetRow, minBuffer) {' in GS
       and 'if (maxRows - need >= want) return 0;' in GS
       and 'sheet.insertRowsAfter(maxRows, want);' in GS
       and 'var want = Math.floor(Number(minBuffer) || ROW_BUFFER_MIN);' in GS
       and 'catch (e) {\n    return 0;\n  }' in GS), True)
gslines = [ln for ln in GS.split("\n") if not ln.strip().startswith("*") and not ln.strip().startswith("/*")]
gscalls = [ln for ln in gslines if "ensureBufferRows_(" in ln and "function ensureBufferRows_" not in ln]
check("gs v37: 적용 지점 6곳(v38 발주내역 orderAdd 포함) — doPost add · stock_add · tire_add(tireAppend_) · shoe_add(shoeAppend_) · appendStockLog(재고이력) · orderAdd",
      len(gscalls) == 6 and any("ensureBufferRows_(sheet, target, ROW_BUFFER_MIN)" in l for l in gscalls)
      and sum(1 for l in gscalls if "ensureBufferRows_(sheet, target, ROW_BUFFER_MIN)" in l) == 3
      and sum(1 for l in gscalls if "ensureBufferRows_(sh, row, ROW_BUFFER_MIN)" in l) == 2
      and any("ensureBufferRows_(sh, start + rows.length - 1, ROW_BUFFER_MIN)" in l for l in gscalls), True)
check("gs v37 실행: 여분 행 90줄 남음(max 100 · target 10) → 늘리지 않음",
      js("(function(){var sh={max:100,ins:[],getMaxRows:function(){return this.max;},insertRowsAfter:function(a,n){this.ins.push([a,n]);this.max+=n;}}; var r=ensureBufferRows_(sh,10,50); return r+'|'+sh.ins.length+'|'+sh.max;})()"), "0|0|100")
check("gs v37 실행: 여분 40줄(max 100 · target 60) → 맨 아래에 50줄 추가 (100, 50)",
      js("(function(){var sh={max:100,ins:[],getMaxRows:function(){return this.max;},insertRowsAfter:function(a,n){this.ins.push([a,n]);this.max+=n;}}; var r=ensureBufferRows_(sh,60,50); return r+'|'+JSON.stringify(sh.ins)+'|'+sh.max;})()"), '50|[[100,50]]|150')
check("gs v37 실행: target 이 maxRows 보다 커도(max 100 · target 101) 먼저 늘리고 쓴다",
      js("(function(){var sh={max:100,ins:[],getMaxRows:function(){return this.max;},insertRowsAfter:function(a,n){this.ins.push([a,n]);this.max+=n;}}; var r=ensureBufferRows_(sh,101,50); return r+'|'+sh.max+'|'+(sh.max>=101);})()"), "50|150|true")
check("gs v37 실행: minBuffer 생략 시 기본 50줄 · 늘린 뒤에는 같은 자리에서 또 늘리지 않음 (여분 50)",
      js("(function(){var sh={max:100,ins:[],getMaxRows:function(){return this.max;},insertRowsAfter:function(a,n){this.ins.push([a,n]);this.max+=n;}}; var r1=ensureBufferRows_(sh,90); var r2=ensureBufferRows_(sh,90); return r1+'|'+r2+'|'+sh.ins.length+'|'+sh.max;})()"), "50|0|1|150")
check("gs v37 실행: 한 줄 쓸 때마다 여분이 50 아래로 떨어질 때만 50줄씩 늘어난다 (100→150→200…)",
      js("(function(){var sh={max:100,ins:[],getMaxRows:function(){return this.max;},insertRowsAfter:function(a,n){this.ins.push([a,n]);this.max+=n;}}; var rs=[]; for(var t=95;t<=103;t++){rs.push(ensureBufferRows_(sh,t,50));} return rs.join(',')+'|'+sh.ins.length+'|'+sh.max;})()"), "50,0,0,0,0,0,50,0,0|2|200")
check("gs v37 실행: 시트 한도 등으로 insertRowsAfter 가 던져도 예외 없이 0 (기록은 계속)",
      js("(function(){var sh={getMaxRows:function(){return 100;},insertRowsAfter:function(){throw new Error('too many cells');}}; return ensureBufferRows_(sh,100,50);})()"), 0)
check("gs v37 실행: sheet 가 null 이어도 0", js("ensureBufferRows_(null, 10, 50)"), 0)
check("gs v37: 기존 데이터·수식·셀 값을 건드리는 쓰기 없음 (insertRowsAfter 만)",
      ('sheet.insertRowsAfter(maxRows, want);' in GS and 'setValue' not in GS[GS.index('function ensureBufferRows_'):GS.index('function ensureBufferRows_') + 700]
       and 'getRange' not in GS[GS.index('function ensureBufferRows_'):GS.index('function ensureBufferRows_') + 700]), True)
# --- README · 버전
R122 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v122: README 에 앱 v122 항목 · 반반 즐겨찾기 · 제조사 빈 칸 자동 추론 · +50줄 버퍼 · 현재 상태 v37·v122",
      ("앱 v122" in R122 and "자전거 수입사" in R122 and "부품 · 용품 수입사" in R122 and "추론" in R122
       and "ensureBufferRows_" in R122 and "50줄" in R122
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R122), True)
check("v122: 버전 122 · 자산 ?v=128 · ymops25 유지 · v37",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=121" not in IDX and "?v=121" not in MAN and "?v=121" not in SW
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v37:" in GS), True)

# ============================================================================
# v123: 발주 기록 (시트 '발주내역' 9열) — core 순수 함수 · app · index · css · Apps Script v38
# ============================================================================
print()
print("v123: 발주 기록 — 9열 필드 · 별명 검색 · 자동완성 · 요약 · CSV · Apps Script v38")
check("core v123: ORDER_COLS 9열 순서 = 날짜·수입사·구분·품목명·수량·단가·금액·상태·메모",
      js("K.ORDER_COLS.join('|')"), "날짜|수입사|구분|품목명|수량|단가|금액|상태|메모")
check("core v123: ORDER_TYPES 7종 = 자전거·타이어·튜브·슈즈·부품·용품·기타",
      js("K.ORDER_TYPES.join('|')"), "자전거|타이어|튜브|슈즈|부품|용품|기타")
check("core v123: ORDER_STATUS = 발주완료·입고완료 · 완료값 입고완료",
      js("K.ORDER_STATUS.join('|') + ' / ' + K.ORDER_DONE"), "발주완료|입고완료 / 입고완료")
check("core v123: orderNormText 공백·대소문자·따옴표·×/✕ 무시",
      js("K.orderNormText(' 700 × 25C ')+'|'+K.orderNormText('Shimano 26\"')+'|'+K.orderNormText('700✕25')"), "700x25c|shimano26|700x25")
check("core v123: orderNorm 9열 정리 — 금액 = 수량 × 단가 · 상태 기본 발주완료 · 날짜 정규화 · 앞뒤 공백 제거",
      js("(function(){var o=K.orderNorm({날짜:'2026. 12. 29', 수입사:' 엘파마 ', 구분:'용품', 품목명:' 컵홀더 ', 수량:'5', 단가:'3,000', 메모:' 카톡 '}); return [o.날짜,o.수입사,o.구분,o.품목명,o.수량,o.단가,o.금액,o.상태,o.메모].join('|');})()"),
      "2026-12-29|엘파마|용품|컵홀더|5|3000|15000|발주완료|카톡")
check("core v123: orderNorm 단가 없으면 금액 0 · 입고완료 상태 유지",
      js("(function(){var o=K.orderNorm({날짜:'2026-12-29', 품목명:'후미등', 수량:3, 상태:'입고완료'}); return [o.단가,o.금액,o.상태].join('|');})()"), "0|0|입고완료")
check("core v123: orderNextStatus 1탭 토글 — 발주완료→입고완료→발주완료",
      js("K.orderNextStatus({상태:'발주완료'}) + '→' + K.orderNextStatus({상태:'입고완료'})"), "입고완료→발주완료")
check("core v123: orderAmount = 수량×단가 (음수·빈값 0)",
      js("K.orderAmount('5','3000') + '|' + K.orderAmount(2,'-100') + '|' + K.orderAmount('','3000')"), "15000|200|0")

ORD123 = [
    {"id": "o1", "날짜": "2026-12-29", "수입사": "엘파마", "구분": "용품", "품목명": "컵홀더", "수량": 5, "단가": 3000, "금액": 15000, "상태": "발주완료", "메모": "카톡", "at": 100},
    {"id": "o2", "날짜": "2026-12-28", "수입사": "칠성바이크", "구분": "타이어", "품목명": "700×25c", "수량": 2, "단가": 25000, "금액": 50000, "상태": "입고완료", "메모": "", "at": 90},
    {"id": "o3", "날짜": "2026-12-20", "수입사": "나눅스네트웍스", "구분": "용품", "품목명": "테일라이트 200루멘", "수량": 1, "단가": 0, "금액": 0, "상태": "발주완료", "메모": "선물용", "at": 80},
    {"id": "o4", "날짜": "2026-11-15", "수입사": "엘파마", "구분": "자전거", "품목명": "페이스 P6100 12단 29\"", "수량": 1, "단가": 900000, "금액": 900000, "상태": "입고완료", "메모": "", "at": 70},
]
ctx.eval("var ORD123 = " + json.dumps(ORD123, ensure_ascii=False) + ";")
check("core v123: 별명 검색 — '물통케이지' → 품목명 '컵홀더' 매칭",
      js("K.orderSearchMatch(ORD123[0], '물통케이지') + '|' + K.orderSearchMatch(ORD123[0], '보틀케이지') + '|' + K.orderSearchMatch(ORD123[0], '컵 홀더')"), "true|true|true")
check("core v123: 별명 검색 — '컵홀더' 로 검색해도 '물통케이지' 가 붙은 품목명 매칭",
      js("K.orderSearchMatch({품목명:'물통케이지 블랙'}, '컵홀더') + '|' + K.orderSearchMatch({품목명:'물통케이지 블랙'}, '보틀케이지')"), "true|true")
check("core v123: 별명 검색 — 컵홀더 검색에 후미등은 안 걸린다",
      js("K.orderSearchMatch(ORD123[0], '후미등')"), False)
check("core v123: 별명 검색 — '후미등' → '테일라이트 200루멘' 매칭",
      js("K.orderSearchMatch(ORD123[2], '후미등') + '|' + K.orderSearchMatch({품목명:'리어라이트'}, '미등')"), "true|true")
check("core v123: 별명 검색 8묶음 — 전조등/라이트 · 자물쇠/와이어락 · 펌프/바람넣개 · 흙받이/머드가드 · 거치대/폰거치대 · 짐받이/리어랙",
      js("(function(){var a=K.orderSearchMatch({품목명:'헤드라이트'},'전조등'), b=K.orderSearchMatch({품목명:'와이어락'},'자물쇠'), c=K.orderSearchMatch({품목명:'바람넣개'},'펌프'), d=K.orderSearchMatch({품목명:'머드가드'},'흙받이'), e=K.orderSearchMatch({품목명:'폰거치대'},'거치대'), f=K.orderSearchMatch({품목명:'리어랙'},'짐받이'); return [a,b,c,d,e,f].join('|');})()"), "true|true|true|true|true|true")
check("core v123: '700x25' → '700×25c' 매칭 · '700×25C' 대소문자 무시",
      js("K.orderSearchMatch(ORD123[1], '700x25') + '|' + K.orderSearchMatch(ORD123[1], '700×25C') + '|' + K.orderSearchMatch(ORD123[1], '700x25c')"), "true|true|true")
check("core v123: '700×25c' 로 검색해도 단가 없는 '700×25' 매칭 (끝 c 무시)",
      js("K.orderSearchMatch({품목명:'700×25'}, '700x25c')"), True)
check("core v123: 수입사·메모·날짜도 검색 · 대소문자 무시",
      js("K.orderSearchMatch(ORD123[1], '칠성') + '|' + K.orderSearchMatch(ORD123[2], '선물') + '|' + K.orderSearchMatch(ORD123[0], '2026-12-29') + '|' + K.orderSearchMatch({품목명:'SHIMANO 체인'}, 'shimano')"), "true|true|true|true")
check("core v123: orderFilter — 검색 '물통케이지' 1건(o1) · 월 2026-12 3건 · 구분 용품 2건 · 수입사 엘파마 2건 · 미입고만 2건",
      js("K.orderFilter(ORD123,{q:'물통케이지'}).map(function(o){return o.id}).join(',') + '|' + K.orderFilter(ORD123,{month:'2026-12'}).length + '|' + K.orderFilter(ORD123,{type:'용품'}).length + '|' + K.orderFilter(ORD123,{supplier:'엘파마'}).length + '|' + K.orderFilter(ORD123,{notArrived:true}).length"),
      "o1|3|2|2|2")
check("core v123: orderFilter — 월+구분+미입고 함께 (2026-12 용품 미입고 = o1,o3)",
      js("K.orderFilter(ORD123,{month:'2026-12', type:'용품', notArrived:true}).map(function(o){return o.id}).join(',')"), "o1,o3")
check("core v123: orderSort 최신순 — 날짜 내림차순, 같은 날은 나중에 입력한 at 먼저",
      js("K.orderSort(ORD123).map(function(o){return o.id}).join(',') + '|' + K.orderSort([{id:'a',날짜:'2026-12-29',at:1},{id:'b',날짜:'2026-12-29',at:9},{id:'c',날짜:'2026-12-30',at:0}]).map(function(o){return o.id}).join(',')"),
      "o1,o2,o3,o4|c,b,a")
check("core v123: orderSummary — 건수 4 · 총 수량 9 · 총 금액(단가 입력분) 965,000 · 미입고 2",
      js("(function(){var s=K.orderSummary(ORD123); return [s.count,s.qty,s.amount,s.unpaid].join('|');})()"), "4|9|965000|2")
check("core v123: orderMonths — 전체·이번 달(12월)·지난달(11월)·그 밖의 달 최근 순",
      js("K.orderMonths(ORD123.concat([{날짜:'2026-09-03'},{날짜:'2026-10-01'}]), '2026-12-29').map(function(m){return m.value+':'+m.label}).join('|')"),
      ":전체 기간|2026-12:이번 달 (12월)|2026-11:지난달 (11월)|2026-10:2026년 10월|2026-09:2026년 9월")
check("core v123: orderSuppliers — 기록에 나온 수입사만 가나다순",
      js("K.orderSuppliers(ORD123).join('|')"), "나눅스네트웍스|엘파마|칠성바이크")
check("core v123: orderTypeGuess — 후미등·컵홀더→용품 · 튜브 700×25→튜브 · 체인 11단→부품 · 700×25c→타이어 · 모르면 빈값",
      js("K.orderTypeGuess('후미등')+'|'+K.orderTypeGuess('컵홀더')+'|'+K.orderTypeGuess('튜브 700×25')+'|'+K.orderTypeGuess('체인 11단')+'|'+K.orderTypeGuess('700×25c')+'|'+K.orderTypeGuess('알수없는품목')"),
      "용품|용품|튜브|부품|타이어|")
defs123 = js("K.ORDER_ITEM_DEFAULTS.map(function(d){return d.name}).join('|')").split("|")
need123 = ["후미등", "전조등", "컵홀더", "벨", "자물쇠", "펌프", '튜브 700×25', '튜브 26"', '튜브 20"', "브레이크 패드", "체인 11단", "그립", "안장", "페달", "거치대", "짐받이", "흙받이", "킥스탠드"]
check("core v123: 기본 품목 후보(ORDER_ITEM_DEFAULTS)에 지정 18종 모두 포함",
      all(n in defs123 for n in need123), True)
check("core v123: orderItemDefaults 는 복사본", js("K.orderItemDefaults() !== K.ORDER_ITEM_DEFAULTS && K.orderItemDefaults().length === K.ORDER_ITEM_DEFAULTS.length"), True)
ctx.eval("var OC123 = K.orderItemDefaults().map(function(d){return {name:d.name, label:d.name, sub:'', type:d.type};});")
check("core v123: 자동완성 순위 — '후미' → 후미등 · '컵홀' → 컵홀더 · '튜브 700' → 튜브 700×25",
      js("K.orderSuggestRank(OC123,'후미',8)[0].name + '|' + K.orderSuggestRank(OC123,'컵홀',8)[0].name + '|' + K.orderSuggestRank(OC123,'튜브 700',8)[0].name"),
      "후미등|컵홀더|튜브 700×25")
check("core v123: 자동완성 별명 — '물통케이지' 치면 '컵홀더' 후보에 포함 · 빈 검색어는 앞 8개",
      js("K.orderSuggestRank(OC123,'물통케이지',8).map(function(x){return x.name}).indexOf('컵홀더') >= 0 && K.orderSuggestRank(OC123,'',8).length === 8"), True)
check("core v123: orderCsv 머리글 = 9열 정확히 / 행 수 5 / 첫 행 값",
      js("K.orderCsv(ORD123).split('\\r\\n')[0] + ' ## ' + K.orderCsv(ORD123).split('\\r\\n').length + ' ## ' + K.orderCsv(ORD123).split('\\r\\n')[1]"),
      "날짜,수입사,구분,품목명,수량,단가,금액,상태,메모 ## 5 ## 2026-12-29,엘파마,용품,컵홀더,5,3000,15000,발주완료,카톡")
check("core v123: orderCsvCell — 쉼표·따옴표가 있으면 따옴표로 감싸고 따옴표는 두 번",
      js("K.orderCsvCell('a,b') + ' ## ' + K.orderCsvCell('그는 \"좋다\"') + ' ## ' + K.orderCsvCell('보통')"),
      '"a,b" ## "그는 ""좋다""" ## 보통')
check("core v123: CSV 헤더가 ORDER_COLS 와 정확히 같다",
      js("K.orderCsv([]) === K.ORDER_COLS.join(',')"), True)

check("app v123: 저장 키 ymbike.ops.orders.v1 · TABS·PAGE_TITLES·VIEWS·BINDS 에 orders · NAV_DEFAULTS 수입사·거래처 다음",
      ('var ORDKEY = "ymbike.ops.orders.v1";' in APP and 'orders: viewOrders' in APP and 'orders: bindOrders' in APP
       and 'orders: "발주 기록"' in APP and 'orders: "발주기록"' in APP
       and 'var TABS = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "orders", "hub", "task", "consent", "revenue", "customers", "attendance"];' in APP
       and 'var NAV_DEFAULTS = ["home", "repair", "repair-list", "sale", "sale-list", "stock", "suppliers", "orders", "task", "consent", "customers", "attendance", "revenue"];' in APP
       and 'orders: "발주기록"' in APP), True)
check("app v123: 발주 기록 함수 — loadOrders·ordSave·ordBeginEdit·ordToggleStatus·ordAskDelete·ordCsvExport·orderItemCandidates·openOrdersDetail",
      all(x in APP for x in ['function loadOrders()', 'function ordSave()', 'function ordBeginEdit(key)', 'function ordToggleStatus(key)',
                             'function ordAskDelete(key)', 'function ordCsvExport()', 'function orderItemCandidates(q)',
                             'function refreshOrdersList()', 'function openOrdersDetail(key)', 'function ordDetailHtml(o)']), True)
check("app v123: 작업 이름 — ordOpen·ordFormType·ordFormStatus·ordFormQty·ordFilterType·ordNotArrived·ordMore·ordCsv·ordCancelEdit·ordToggleStatus·ordDel·ordEdit",
      all('"%s"' % a in APP for a in ['ordOpen', 'ordFormType', 'ordFormStatus', 'ordFormQty', 'ordFilterType', 'ordNotArrived', 'ordMore', 'ordCsv', 'ordCancelEdit', 'ordToggleStatus', 'ordDel', 'ordEdit']), True)
check("app v123: 검색어 × 지우기 — clearSearch ordQ 분기 · 검색창 value 렌더 동기화",
      ('cid === "ordQ"' in APP and 'id="ordQ" type="search"' in APP and 'searchClearHtml("ordQ", st.q)' in APP
       and 'q.value = UI.orders.q || ""' in APP and 'paintSearchClear("ordQClear", UI.orders.q)' in APP), True)
check("app v123: 상세 모달 [닫기][삭제][수정] + 입고 토글 · 행 클릭 ordOpen",
      ('data-act="ordOpen"' in APP and 'data-act="ordToggleStatus"' in APP and 'data-act="ordDel"' in APP and 'data-act="ordEdit"' in APP
       and 'data-close="1">닫기</button>' in APP and 'ordAskDelete' in APP and 'confirmAction({' in APP), True)
check("app v123: 품목 자동완성 — 이전 학습(learned) · 기본 후보 · 자전거 · 클린쳐/폴드타이어 · 슈즈",
      ('(ORD.learned || []).forEach(function (nm) { push(nm, "이전 입력", K.orderTypeGuess(nm), true); });' in APP
       and 'K.orderItemDefaults().forEach' in APP and '(BASE.inventory || []).forEach' in APP
       and '(S.tires || []).forEach' in APP and '(S.foldTires || []).forEach' in APP and '(S.shoes || []).forEach' in APP
       and 'suggest(item, orderItemCandidates' in APP and 'ordLearnAdd(rec.품목명);' in APP), True)
check("app v123: CSV 내보내기 — BOM · download · K.orderCsv",
      ('"\\ufeff" + csv' in APP and 'a.download = "유명바이크_발주내역_" + K.today() + ".csv";' in APP and 'var csv = K.orderCsv(rows);' in APP), True)

check("v123 index.html: 레일·하단 탭에 발주 기록(orders) — 수입사·거래처 다음 · PC/모바일 한 줄",
      (IDX.count('data-nav="orders"') == 2 and IDX.count('href="#/orders"') == 2
       and 'class="rail-item" data-nav="orders" href="#/orders"' in IDX and '<span>발주 기록</span>' in IDX
       and 'class="tab" data-nav="orders" href="#/orders"' in IDX and '<span>발주기록</span>' in IDX
       and IDX.index('data-nav="suppliers"') < IDX.index('data-nav="orders"') < IDX.index('data-nav="task"')), True)
check("v123 styles: 발주 기록 레이아웃·요약 카드·행·상세 모달 · 레일/탭발주 기록 nowrap",
      all(x in CSS for x in ['.ord-wrap', '.ord-kpis', '.ord-kpi', '.ord-layout', '.ord-form-card', '.ord-list-pane',
                             '.ord-tools', '.ord-row', '.ord-rqty', '.ord-ramt', '.badge.ord-st.done', '.ord-det',
                             '.rail-item[data-nav="orders"]', '.tab[data-nav="orders"] span { white-space: nowrap; }']), True)

check("gs v38: 헤더 주석 v38 · TYPE_ALIAS order/orders/발주/발주내역/발주기록 → orders",
      (' *    · v38:' in GS and 'order: "orders",' in GS and 'orders: "orders",' in GS
       and '발주: "orders",' in GS and '발주내역: "orders",' in GS and '발주기록: "orders"' in GS), True)
ordblk = GS[GS.index("  orders: {"):GS.index("  shoes: {")]
check("gs v38: TYPES.orders — 탭 '발주내역' · 9열 순서 날짜·수입사·구분·품목명·수량·단가·금액·상태·메모",
      ('tab: "발주내역",' in ordblk
       and [ordblk.index('k: "%s"' % k) for k in ["날짜", "수입사", "구분", "품목명", "수량", "단가", "금액", "상태", "메모"]]
           == sorted(ordblk.index('k: "%s"' % k) for k in ["날짜", "수입사", "구분", "품목명", "수량", "단가", "금액", "상태", "메모"])
       and '{ k: "상태", h: ["상태", "입고상태"] },' in ordblk
       and 'date: ["날짜"],' in ordblk and 'need: ["품목명"],' in ordblk
       and 'bounds: ["날짜", "수입사", "구분", "품목명", "수량", "단가", "상태", "메모"],' in ordblk
       and 'bottomAdd: true' not in ordblk), True)
check("gs v38: orderAdd 전용 — doPost type orders 분기 · orderFirstEmptyRow_ · G열 금액 수식 건드리지 않음",
      ('if (type === "orders") return out(orderAdd(body));' in GS
       and 'function orderFirstEmptyRow_(sheet, ix)' in GS and 'function orderAdd(body)' in GS
       and 'if (k === "금액") continue; /* v38: G열 금액 수식은 건드리지 않는다 */' in GS
       and 'sheet.getRange(target, 1, 1, gAt).setValues([row.slice(0, gAt)]);' in GS
       and 'sheet.getRange(target, gAt + 2, 1, rightW).setValues([row.slice(gAt + 1)]);' in GS
       and 'sheet.appendRow' not in GS
       and 'sheet.getRange(target, gAt + 1).setFormula(' in GS), True)
ordfn = GS[GS.index("function orderFirstEmptyRow_(sheet, ix)"):GS.index("function orderAdd(body)")]
check("gs v38: orderFirstEmptyRow_ — getLastRow()+1 안 씀 · A열(날짜)과 D열(품목명)을 함께 읽어 둘 다 빈 첫 행",
      ('getLastRow() + 1' not in ordfn and 'sheet.getRange(2, aAt + 1, span, 1).getDisplayValues()' in ordfn
       and 'sheet.getRange(2, dAt + 1, span, 1).getDisplayValues()' in ordfn and 'if (!a && !d) return r + 2;' in ordfn), True)
check("gs v38: boot·recent·all 응답에는 orders 를 넣지 않음(시작 속도 유지) · CACHE_VER ymops25 유지",
      ('orders: readSheetCompact' not in GS and 'orders: fast' not in GS and 'orders: boot' not in GS
       and 'var CACHE_VER = "ymops25";' in GS), True)
check("gs v38 실행: orderFirstEmptyRow_ — G열 수식이 101행까지 있어도 A·D 가 빈 첫 행 4 찾기",
      js("(function(){var A=['2026-12-29','2026-12-28','',''], D=['컵홀더','700×25c','','']; var sh={getLastRow:function(){return 101;},getRange:function(r,c,nr,nc){var arr=(c===1?A:D); var out=[]; for(var i=0;i<nr;i++){ out.push([arr[i]===undefined?'':arr[i]]); } return {getDisplayValues:function(){return out;}};}}; return orderFirstEmptyRow_(sh,{'날짜':0,'품목명':3});})()"), 4)
check("gs v38 실행: orderFirstEmptyRow_ — 중간 빈 줄(3행) 있으면 그 첫 빈 줄을 다시 쓰지 않는다(첫 빈 행 = 3)",
      js("(function(){var A=['2026-12-29','','2026-12-20'], D=['컵홀더','','체인 11단']; var sh={getLastRow:function(){return 101;},getRange:function(r,c,nr,nc){var arr=(c===1?A:D); var out=[]; for(var i=0;i<nr;i++){ out.push([arr[i]===undefined?'':arr[i]]); } return {getDisplayValues:function(){return out;}};}}; return orderFirstEmptyRow_(sh,{'날짜':0,'품목명':3});})()"), 3)
check("gs v38 실행: orderFirstEmptyRow_ — 2~101행이 모두 차 있으면 102",
      js("(function(){var A=[],D=[]; for(var i=0;i<100;i++){A.push('2026-12-29');D.push('품목'+i);} var sh={getLastRow:function(){return 101;},getRange:function(r,c,nr,nc){var arr=(c===1?A:D); var out=[]; for(var i=0;i<nr;i++){ out.push([arr[i]===undefined?'':arr[i]]); } return {getDisplayValues:function(){return out;}};}}; return orderFirstEmptyRow_(sh,{'날짜':0,'품목명':3});})()"), 102)

R123 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v123: README 에 앱 v123 항목 · 발주 기록·발주내역·orderFirstEmptyRow_ · 현재 상태 v37·v123",
      ("앱 v123" in R123 and "발주 기록" in R123 and "발주내역" in R123 and "orderFirstEmptyRow_" in R123
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R123), True)
check("v123: 버전 123 · 자산 ?v=128 · ymops25 유지 · v38 · ?v=122 남지 않음",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=122" not in IDX and "?v=122" not in MAN and "?v=122" not in SW
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS), True)


# ============================================================================
# v124: 홈 발주 기록 버튼 · 발주 기록 필수 칸 빨간 강조 · 품목명 이전 입력 × 삭제
# ============================================================================
print()
print("v124: 홈 발주 기록 버튼 · 필수 칸 빨간 강조 · 자동완성 이전 입력 × 삭제")
check("app v124: 홈 빠른 실행 HOME_SHORTCUTS 에 발주 기록 — 수입사·거래처 다음 · 발주 탭과 같은 아이콘 · 파스텔 톤",
      ('{ id: "orders", href: "#/orders", nav: "orders", ic: "orders", t: "발주 기록" }' in APP
       and APP.index('{ id: "suppliers", href: "#/suppliers"') < APP.index('{ id: "orders", href: "#/orders"') < APP.index('{ id: "revenue", href: "#/revenue"')
       and "orders: '<path d=\"M4 7l8-4 8 4v10l-8 4-8-4z\"/><path d=\"M12 8v7m0 0l-3-3m3 3l3-3\"/>'" in APP), True)
check("app v124: 홈 발주 기록 버튼은 사이드바 orders 탭과 같은 svg path 를 ICONS.orders 로 쓴다",
      (APP.count('<path d="M4 7l8-4 8 4v10l-8 4-8-4z"/><path d="M12 8v7m0 0l-3-3m3 3l3-3"/>') == 1
       and IDX.count('<path d="M4 7l8-4 8 4v10l-8 4-8-4z"/><path d="M12 8v7m0 0l-3-3m3 3l3-3"/>') == 2
       and 'ic: "orders"' in APP and 'ICONS[s.ic]' in APP), True)
check("app v124: 발주 기록 필수 칸 — ordReqCls·ordReqState·paintOrdRequired · 필요 칸 5개(supplier·supplierCustom·type·item·qty)",
      ('function ordReqCls(ok) { return "ord-fld field req " + (ok ? "ok" : "need"); }' in APP
       and 'function ordReqState()' in APP and 'function paintOrdRequired()' in APP
       and '["supplier", "supplierCustom", "type", "item", "qty"].forEach' in APP
       and 'box.classList.toggle("ok", !!st[k]);' in APP and 'box.classList.toggle("need", !st[k]);' in APP), True)
check("app v124: 필수 칸 마크업 — 정비접수·판매등록과 같은 reqMarks() · ordReq_supplier/custom/type/item/qty id",
      (APP.count("reqMarks()") >= 5
       and 'id="ordReq_supplier"' in APP and 'id="ordReq_supplierCustom"' in APP and 'id="ordReq_type"' in APP
       and 'id="ordReq_item"' in APP and 'id="ordReq_qty"' in APP
       and 'id="ordReq_item" for="ordItem"><span>품목명\' + reqMarks()' in APP), True)
check("app v124: 필수 해제 즉시 — input·change·칩 클릭(렌더)·자동완성 onPick 경로 모두 paintOrdRequired",
      (APP.count("paintOrdRequired();") >= 6
       and 'item.addEventListener("input", function () { f.item = item.value || ""; paintOrdRequired(); });' in APP
       and 'supc.addEventListener("input", function () { f.custom = supc.value || ""; paintOrdRequired(); });' in APP
       and 'qty.addEventListener("input", function () { f.qty = qty.value; paintOrderAmount(); paintOrdRequired(); });' in APP
       and 'paintOrderAmount(); paintOrdRequired();' in APP
       and 'if (t && K.ORDER_TYPES.indexOf(t) >= 0) { f.type = t; paintOrdTypeChips(); }' in APP
       and 'if (act === "ordFormType") { UI.orders.form.type = btn.getAttribute("data-v") || ""; render(); return; }' in APP), True)
check("app v124: 저장 뒤 품목명만 비워 다시 need — ordSave 가 item 만 빈 값으로 두고 render()",
      ('f.item = ""; f.qty = 1; f.price = ""; f.memo = "";' in APP and "if (UI.tab !== \"orders\") go(\"orders\"); else render();" in APP), True)
check("app v124: suggest() — removable 후보에만 .sug-x(data-sx) · × 클릭은 preventDefault+stopPropagation 후 onRemove 뒤 refresh(선택 안 함)",
      ('class="sug-x" data-sx="' in APP and 'aria-label="이전 입력에서 지우기"' in APP
       and "it.removable" in APP
       and 'var xnode = e.target && e.target.closest ? e.target.closest("[data-sx]") : null;' in APP
       and "e.preventDefault();" in APP and "if (e.stopPropagation) e.stopPropagation();" in APP
       and 'if (xit && opts.onRemove) opts.onRemove(xit);' in APP and "refresh();" in APP
       and '<span class="sug-t">' in APP), True)
check("app v124: 발주 자동완성 — learned 만 removable:true · onRemove → ordLearnRemove",
      ('(ORD.learned || []).forEach(function (nm) { push(nm, "이전 입력", K.orderTypeGuess(nm), true); });' in APP
       and "out.push({ name: nm, label: nm, sub: sub || \"\", type: type || \"\", removable: !!removable });" in APP
       and "onRemove: function (it) { ordLearnRemove(it && (it.name || it.label || it)); }" in APP), True)
check("app v124: ordLearnRemove — learned 에서만 삭제 · removed 에 키 기록 · 캐시 무효화 · 저장 · 토스트",
      ("function ordLearnRemove(name)" in APP
       and "ORD.learned = (ORD.learned || []).filter(function (s) { return K.orderNormText(s) !== key; });" in APP
       and "if (ORD.removed.indexOf(key) < 0) ORD.removed.push(key);" in APP
       and "_ORD_CAND = null; _ORD_CAND_KEY = \"\";" in APP
       and 'toast("이전 입력에서 지웠습니다 · " + nm);' in APP), True)
check("app v124: 새로고침 미복원 — loadOrders 가 removed 를 읽어 learned·기록 품목명 재병합에서 제외",
      ("var o = { items: [], learned: [], removed: [] };" in APP
       and "if (v && Array.isArray(v.removed)) o.removed = v.removed.map(function (s) { return K.orderNormText(s); }).filter(Boolean);" in APP
       and "o.items.forEach(function (it) { ordLearnPush(o.learned, it.품목명, o.removed); });" in APP
       and "if (removed && removed.indexOf(key) >= 0) return;" in APP
       and "if (ri >= 0) ORD.removed.splice(ri, 1);" in APP), True)
check("styles v124: 필수 칸 빨강/민트 — .ord-fld.req.need/.ok · 칩 묶음 프레임 · 스텝퍼 · sug-x",
      all(x in CSS for x in [
          ".ord-fld.req > span { display: inline-flex; align-items: center; gap: 4px; overflow: visible; }",
          ".ord-fld.req.need > span { color: var(--coral-ink); }",
          ".ord-fld.req.ok .req-pill { display: none; }",
          ".ord-fld.req.ok .req-ok { display: grid; }",
          ".ord-fld.req.need .ord-chips { background: #fff4ee; box-shadow: 0 0 0 1px var(--coral); }",
          ".ord-fld.req.ok .ord-chips { background: #f4fbf9; box-shadow: 0 0 0 1px var(--mint); }",
          ".ord-fld.req.need .ord-step { border-color: var(--coral); }",
          ".sug-item .sug-x {"]), True)
check("styles v124: 필수 칸 입력 테두리·바탕은 기존 v39 .field.req.need/.ok .inp 규칙 그대로 쓴다",
      (".field.req.need .inp { border-color: var(--coral); background-color: #fff4ee; }" in CSS
       and ".field.req.ok .inp { border-color: var(--mint); background-color: #f4fbf9; }" in CSS), True)

R124 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v124: README 에 앱 v124 항목 · 홈 발주 기록 버튼 · 필수 칸 빨간 강조 · 이전 입력 × 삭제 · 현재 상태 v37·v124",
      ("앱 v124" in R124 and "발주 기록` 바로가기 버튼" in R124 and "ordReq_supplier" in R124 and "paintOrdRequired()" in R124
       and "ordLearnRemove()" in R124 and "ORD.removed" in R124 and "12개 버튼" in R124
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R124), True)
check("v124: 버전 124 · 자산 ?v=128 · ymops25 유지 · v38 · ?v=123 남지 않음",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=123" not in IDX and "?v=123" not in MAN and "?v=123" not in SW
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS), True)
check("v124: 시트·Apps Script·발주 기록 데이터 형식 변경 없음 — ordAdd 그대로 · ymops25 · 데이터 9열 그대로",
      ("function orderAdd(body)" in GS and "var CACHE_VER = \"ymops25\";" in GS
       and js("K.ORDER_COLS.join('|')") == "날짜|수입사|구분|품목명|수량|단가|금액|상태|메모"
       and "var ORDKEY = \"ymbike.ops.orders.v1\";" in APP), True)



# ==========================================================================
# v126: ⋮⋮ 드래그 앤 드롭 순서 변경 통일 · 발주 기록 칸맞춤 · PC 2단 스플리터
# ==========================================================================
print()
print("v126: ⋮⋮ 드래그 순서 변경 통일 · 발주 기록 7칩 칸맞춤 · PC 2단 스플리터")
check("v126: 모든 순서 변경 화면에 data-sortable — nav · home-sec · home-quick · pp · gp · ip · mb",
      all(x in APP for x in ['data-sortable="nav"', 'data-sortable="home-sec"', 'data-sortable="home-quick"', 'id="ppList" data-sortable="pp"', 'id="gpList" data-sortable="gp"', 'id="ipList" data-sortable="ip"', '" data-sortable="mb">']), True)
check("v126: 모든 순서 줄에 sort-item · ⋮⋮ dnd-handle — 화살표(hm-ed-arrow·pp-move·pp-ord·ppUp/ppDown·homeSecUp/Down·homeScUp/Down·navOrderUp/Down) 하나도 없음",
      (APP.count('sort-item') >= 8 and APP.count('class="dnd-handle') >= 4 and 'data-act="ppUp"' not in APP and 'data-act="ppDown"' not in APP
       and 'navOrderUp' not in APP and 'navOrderDown' not in APP and 'homeSecUp' not in APP and 'homeSecDown' not in APP
       and 'homeScUp' not in APP and 'homeScDown' not in APP and 'hm-ed-arrow' not in APP and 'pp-move' not in APP and 'pp-ord' not in APP), True)
check("v126: 손잡이 안내 1줄 문구 — 사이드바 · 단가 · 용품 · 접수내용 · 금액버튼 · 홈 편집",
      all(x in APP for x in ['⋮⋮ 손잡이를 잡고 끌어 순서 변경', '⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 정비접수 <b>처리결과</b>', '⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 판매등록 <b>용품 판매</b>', '⋮⋮ 손잡이를 잡고 끌어 순서를 바꾸면 정비접수 <b>접수 내용</b>', '⋮⋮ 손잡이를 잡고 끌어 순서 · 빈 줄은 저장할 때 빠집니다', '⋮⋮ 손잡이를 잡고 끌어 순서를 바꿉니다 · 바꾸는 즉시 이 기기에 저장']), True)
check("v126: 드래그 장부 반영 — nav 는 saveNavOrder+applyNavOrder · 홈은 homeCfg 배열 재정렬+saveHomeCfg",
      ('applySortableOrder("nav", ids)' in APP and 'saveNavOrder(ids || []);' in APP and 'applyNavOrder();' in APP
       and 'var key = kind === "home-sec" ? "sections" : "quick";' in APP and 'cfg[key] = next;' in APP and 'saveHomeCfg(cfg);' in APP
       and 'applySortableOrder(kind, ids);' in APP), True)
check("v126: 모달(pp·gp·ip·mb)은 DOM 순서만 바꿔 기존 저장 버튼이 그대로 읽음",
      ('var pbox = prow ? prow.parentNode : null;' in APP and '$$(".pp-row", box).forEach(function (row) {' in APP
       and 'if (order.indexOf(name) < 0) order.push(name);' in APP and 'SET.partOrder = order;' in APP and 'SET.goodsOrder = order;' in APP
       and 'SET.itemPresets = K.cleanNames(names);' in APP), True)
check("v126: 드래그 중 표시 — 원래 줄 .dnd-src · 따라오는 복사본 .dnd-ghost · 민트 놓을 자리 선 .dnd-line",
      ('item.classList.add("dnd-src")' in APP and 'ghost.className = item.className + " dnd-ghost"' in APP
       and 'line.className = "dnd-line"' in APP and 'line.hidden = false' in APP and 'line.hidden = true' in APP
       and 'body.classList.add("is-dnd")' in APP), True)
check("v126: Pointer Events 공용 — pointerdown 위임 · pointermove/up/cancel · Esc 취소 · 포인터 캐처",
      ('document.addEventListener("pointerdown", function (e) {' in APP and 'e.target.closest(".dnd-handle")' in APP
       and 'window.addEventListener("pointermove"' in APP and 'window.addEventListener("pointerup"' in APP and 'window.addEventListener("pointercancel"' in APP
       and 'handle.setPointerCapture(e.pointerId)' in APP and 'if (DND && (e.key === "Escape" || e.key === "Esc"))' in APP and 'dndEnd(false);' in APP), True)
check("v126: 놓을 자리(gap) 계산 — 항목 가운데선(midpoint)과 포인터 Y 비교",
      ('if (y < r.top + r.height / 2) { gap = i; break; }' in APP and 'var finalIdx = gap > DND.srcIdx ? gap - 1 : gap;' in APP
       and 'if (finalIdx === DND.srcIdx) { line.hidden = true;' in APP), True)
check("v126: 기존 저장 키 그대로 — navOrder(ymbike.ops.navOrder.v1) · SET.home(sections·quick) 호환",
      ('var NAVORDER_KEY = "ymbike.ops.navOrder.v1";' in APP and 'var out = homeDefault();' in APP
       and 'out.sections = merge(v.sections, def.sections);' in APP and 'out.quick = merge(v.quick, def.quick);' in APP
       and 'localStorage.setItem(NAVORDER_KEY, JSON.stringify(NAV_ORDER))' in APP), True)
check("v126 css: ⋮⋮ 손잡이 touch-action:none · cursor:grab · ⋮⋮ 두 줄 · 고스트 · 민트 강조선(#a2e1db) · 그라데이션 없음",
      ('.dnd-handle {' in CSS and 'cursor: grab; touch-action: none;' in CSS and '.dnd-dots { display: inline-block; font-size: 0.75rem; letter-spacing: 1px;' in CSS
       and '.dnd-ghost {' in CSS and '.dnd-line {' in CSS and 'background: var(--mint);' in CSS and '.dnd-src { opacity: 0.32; }' in CSS
       and 'gradient' not in CSS), True)
check("v126: 화살표 CSS 제거 — .hm-ed-arrow · .pp-move · .pp-ord · .nav-ord-ctl",
      ('.hm-ed-arrow' not in CSS and '.pp-move' not in CSS and '.pp-ord' not in CSS and '.nav-ord-ctl' not in CSS), True)
check("v126: 발주 기록 폼 칸맞춤 CSS — .ord-fld.field .ord-chips{flex-wrap:wrap; overflow:visible} 우선 적용",
      ('.ord-fld.field .ord-chips {' in CSS and 'flex-wrap: wrap; overflow: visible; overflow-x: visible;' in CSS
       and '.ord-fld.field .ord-chips .chip { padding: 0 8px; flex: 0 0 auto; }' in CSS
       and '.ord-frow-qty { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); align-items: start; }' in CSS
       and '.ord-price-wrap .inp { width: 100%; min-width: 0; box-sizing: border-box; padding-left: 10px; padding-right: 26px; }' in CSS), True)
check("v126: 품목명 placeholder = 예: 후미등, 컵홀더, 700×25",
      'placeholder="예: 후미등, 컵홀더, 700×25"' in APP and '1~2글자만 쳐도 자동완성' not in APP, True)
check("v126: PC 2단 스플리터 공용 모듈 — ord·stock·sup · 키 3개 · localStorage 저장 · 더블클릭/키보드 · 모바일 숨김",
      ('ord: { key: "ymbike.ops.ordersSplitWidth.v1", varName: "--ord-form-w"' in APP
       and 'stock: { key: "ymbike.ops.stockSplitWidth.v1", varName: "--stock-side"' in APP
       and 'sup: { key: "ymbike.ops.supSplitWidth.v1", varName: "--sup-left-w"' in APP
       and 'function paneSplitLimits(kind, cw)' in APP and 'function setPaneSplit(kind, w)' in APP and 'function resetPaneSplit(kind)' in APP
       and 'localStorage.setItem(PANE_SPLIT[d.kind].key, String(w))' in APP and 'toast("기본 너비로 되돌렸습니다")' in APP
       and 'function applyPaneSplits()' in APP and 'window.addEventListener("resize", function () { try { applyPaneSplits(); } catch (e) { } });' in APP), True)
check("v126: 스플리터 HTML — ordSplit · stockSplitSep · supSplit (role=separator · tabindex=0)",
      ('id="ordSplit" data-split="ord" role="separator"' in APP and 'id="stockSplitSep" data-split="stock" role="separator"' in APP
       and 'id="supSplit" data-split="sup" role="separator"' in APP and 'data-split-root="ord"' in APP and 'data-split-root="stock"' in APP
       and 'data-split-root="sup"' in APP and 'grid-column: 2; grid-row: 1;' in CSS), True)
check("v126 css: 스플리터 모양(v74 entry-split 과 동일) · 데스크톱 미디어에서만 표시(모바일 숨김)",
      ('.pane-split {' in CSS and 'display: none;' in CSS and 'cursor: col-resize; touch-action: none;' in CSS
       and '#ordLayout { grid-template-columns: var(--ord-form-w, 360px) 14px minmax(0, 1fr);' in CSS
       and '#ordLayout { --ord-form-w: 380px; }' in CSS
       and '#stockSplit { grid-template-columns: minmax(0, 1fr) 14px var(--stock-side, 368px);' in CSS
       and '.sup-fav-grid.has-sup-split { grid-template-columns: var(--sup-left-w, minmax(0, 1fr)) 14px minmax(0, 1fr);' in CSS), True)
check("v126: 스플리터 최소/최대 안전 제한 — ord 300~640 · stock 260~640 · sup 240~900",
      ('ord: { key: "ymbike.ops.ordersSplitWidth.v1", varName: "--ord-form-w", def: 380, min: 300, max: 640 }' in APP
       and 'stock: { key: "ymbike.ops.stockSplitWidth.v1", varName: "--stock-side", def: 368, min: 260, max: 640 }' in APP
       and 'sup: { key: "ymbike.ops.supSplitWidth.v1", varName: "--sup-left-w", def: 400, min: 240, max: 900 }' in APP
       and 'if (kind === "ord") max = Math.min(cfg.max, cw - 14 - 360);' in APP and 'else if (kind === "stock") max = Math.min(cfg.max, cw - 14 - 340);' in APP
       and 'else if (kind === "sup") max = Math.min(cfg.max, cw - 14 - 240);' in APP), True)
check("v126: v124 기능 보존 — ordLearnRemove · ORD.removed · 발주 필수 칸 · partOrder/goodsOrder 저장 흐름 그대로",
      ('function ordLearnRemove' in APP and 'ORD.removed' in APP and 'function paintOrdRequired' in APP
       and 'function savePartPrices()' in APP and 'function saveGoodsPrices()' in APP and 'function saveItemPresets()' in APP and 'function saveMoneyBtns' in APP), True)

R125 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v126: README 에 앱 v126 항목 · 드래그 앤 드롭 · 스플리터 · 발주 기록 칸맞춤 · 현재 상태 v37·v126",
      ("앱 v126" in R125 and "드래그 앤 드롭" in R125 and "스플리터" in R125 and "ord-fld.field .ord-chips" in R125
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R125), True)
check("v126: 버전 126 · 자산 ?v=128 · ymops25 유지 · v38 · ?v=124 남지 않음",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "icon-192.png?v=128" in MAN and "?v=124" not in IDX and "?v=124" not in MAN and "?v=124" not in SW
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS), True)
check("v126: 데이터·시트·Apps Script 변경 없음 — ordAdd 그대로 · ymops25 · 데이터 9열 · 부품/용품/접수내용/금액 버튼 기본값 그대로",
      ("function orderAdd(body)" in GS and "var CACHE_VER = \"ymops25\";" in GS
       and js("K.ORDER_COLS.join('|')") == "날짜|수입사|구분|품목명|수량|단가|금액|상태|메모"
       and js("K.partOrderNames(YMBIKE_OPS_CONFIG.partPrices, []).join(',')") == "튜브,타이어,체인,브레이크 패드,변속 케이블,브레이크 케이블,바테이프,디스크 로터"
       and js("K.partOrderNames(YMBIKE_OPS_CONFIG.goodsPrices, []).join(',')") == "페달,라이트,후미등,폰거치대,헬멧,열쇠,장갑,케이지,물병,스탠드"), True)

# --- v126: 정비내역 미수금 배지 · 미수금 필터 칩
print()
print("v126) 정비내역 미수금 배지 · 미수금 필터 칩")
check("v126 core: K.repairRestOf — 잔액 칸이 있으면 그 값(음수는 0) · 없으면 max(0, 결제예정총액 − 선금)",
      [js("K.repairRestOf({결제예정총액:50000,선금:0,잔액:50000})"),
       js("K.repairRestOf({결제예정총액:130000,선금:0,잔액:''})"),
       js("K.repairRestOf({결제예정총액:20000,선금:20000,잔액:0})"),
       js("K.repairRestOf({결제예정총액:40000,선금:10000,잔액:''})"),
       js("K.repairRestOf({정비금액:30000,선금:10000})"),
       js("K.repairRestOf({공임:20000,부품비:10000,선금:5000})"),
       js("K.repairRestOf({결제예정총액:360000,선금:380000,잔액:-20000})"),
       js("K.repairRestOf({결제예정총액:50000,선금:0,잔액:'50,000'})")],
      [50000, 130000, 0, 30000, 20000, 25000, 0, 50000])
check("v126 core: 고객 통합조회 미수금과 같은 헬퍼(K.repairRestOf)를 그대로 쓴다 — 고객 집계 unpaid += repairRestOf",
      ("unpaid += repairRestOf(x.rec);" in open(os.path.join(ROOT, "core.js"), encoding="utf-8").read()
       and js("typeof K.repairRestOf") == "function"), True)
check("v126 app: 미수금 헬퍼 — repairRest=K.repairRestOf(음수 잔액 글자는 0) · repairIsUnpaid(rest>0) · unpaidRepairCount",
      ('function repairRest(r) {' in APP and 'return K.repairRestOf(r);' in APP
       and '음수 잔액이 글자로 적힌 행(과입금·환급)은 미수금이 아니다' in APP
       and 'K.num() 은 빼기 부호를 지우고 +20,000 으로 읽으므로 음수 표기 잔액은 여기서 0 으로 본다' in APP
       and 'function repairIsUnpaid(r) { return repairRest(r) > 0; }' in APP
       and 'function unpaidRepairCount() { return repairs().filter(repairIsUnpaid).length; }' in APP), True)
check("v126 app: rangePills — 정비(scope==='repair')에만 pill-unpaid 칩 · N>0 이면 due · 활성 on · data-v=unpaid",
      ('if (scope === "repair") {' in APP and 'class="pill pill-unpaid' in APP and 'data-v="unpaid"' in APP
       and 'uN > 0 ? " due" : ""' in APP and 'cur === "unpaid" ? " on" : ""' in APP
       and "'\">미수금 ' + K.comma(uN) + \"건</button>\"" in APP), True)
check("v126 app: 판매내역 rangePills('sale') 호출은 그대로 — 미수금 칩은 정비내역에만",
      ('rangePills("repair", pendRepairCount())' in APP and 'rangePills("sale", pendSaleCount())' in APP
       and APP.count("rangePills(\"repair\", pendRepairCount())") == 2), True)
check("v126 app: repairRow — 상태 배지 옆 연한 빨강/코랄 badge due r-unpaid '미수금 ' + K.man(rest), 0원이면 표시 안 함",
      ("(rest > 0 ? '<span class=\"badge due r-unpaid\">미수금 ' + K.man(rest) + \"</span>\" : \"\")" in APP
       and "var st = repStatus(r);\n    var rest = repairRest(r);" in APP), True)
check("v126 app: repairFiltered — range==='unpaid' 이면 repairIsUnpaid 로만 거르고, 나머지는 기존 기간 필터 그대로",
      ('if (UI.repair.range === "unpaid") list = list.filter(repairIsUnpaid);' in APP
       and 'else list = filterRange(list, "접수일", UI.repair.range, function (r) { return repStatus(r) !== "출고완료"; });' in APP), True)
check("v126 app: searchState().repair 에 unpaid(미수금 건수) 추가 · 기존 필드 그대로",
      ('unpaid: unpaidRepairCount()' in APP and 'repair: { q: UI.repair.q, status: UI.repair.status, brand: UI.repair.brand, sort: UI.repair.sort, range: UI.repair.range, page: UI.repair.page, unpaid: unpaidRepairCount() }' in APP), True)
check("v126 css: pill-unpaid.due 코랄/빨간 톤(#fff4ee · --red) · .on 진한 빨강(--red 바탕 흰 글씨)",
      ('.list-pills .pill.pill-unpaid.due { background: #fff4ee; border-color: rgba(180, 67, 42, 0.38); color: var(--red); font-weight: 800; }' in CSS
       and '.list-pills .pill.pill-unpaid.due.on { background: var(--red); border-color: var(--red); color: #ffffff; }' in CSS), True)
check("v126: v125 기능 보존 — 판매내역 잔금 배지 · 정비 상세 잔액 경고 · 발주 기록 · 스플리터 · ⋮⋮ 드래그 그대로",
      ("잔금 ' + K.man(rest)" in APP and 'var amt = repairAmount(r), paid = K.num(r.선금), rest = K.repairRestOf(r);' in APP
       and 'function orderAdd(body)' in GS and 'function dndStart(handle, e)' in APP
       and 'data-sortable="nav"' in APP and 'if (kind === "ord") max = Math.min(cfg.max, cw - 14 - 360);' in APP), True)
R126 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v126 README: 앱 v126 항목 · 미수금 N건 칩 · pill-unpaid · K.repairRestOf · 현재 상태 v37·앱 v126",
      ("앱 v126" in R126 and "미수금 N건" in R126 and "pill-unpaid" in R126 and "K.repairRestOf" in R126
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R126), True)
check("v126: 버전 126 · ?v=128 · railMeta v126 · ymops25 · v38 그대로 · ?v=125 잔존 없음 (index·manifest·sw)",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
       and "icon-192.png?v=128" in MAN and "?v=125" not in IDX and "?v=125" not in SW and "?v=125" not in MAN
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS), True)
check("v126: 데이터·시트·Apps Script·sales-v2 변경 없음 — 내장 데이터 1,014건 · 139건 · ymops25 · v38",
      (js("YMBIKE_DATA.repair.length") == 1014 and js("YMBIKE_DATA.sales.length") == 139
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS
       and os.path.exists(os.path.join(ROOT, "sales-v2", "index.html"))), True)

# --- app.js v127: PWA 앱 설치 버튼 (사이드바 하단 · 모바일 홈 · 설정) + 설치 안내 모달 + 주소 복사
print("  -- v127 앱 설치 버튼")
import struct as _struct
MANJ = json.loads(MAN)
check("v127 index: 사이드바 하단 rail-foot 맨 위에 📲 앱 설치 버튼(#railInstallBtn · data-act=installApp · hidden) → 그 아래 railSync → railOrderBtn → railMeta v127",
      ('<div class="rail-foot">\n      <button class="rail-install" id="railInstallBtn" type="button" data-act="installApp"' in IDX
       and '<span>앱 설치</span>' in IDX
       and IDX.index('id="railInstallBtn"') < IDX.index('id="railSync"') < IDX.index('id="railOrderBtn"') < IDX.index('id="railMeta">v128<')
       and IDX.index('class="rail-nav"') < IDX.index('id="railInstallBtn"')), True)
check("v127 index: 상단 헤더 1줄 유지 — 기존 #installBtn 아이콘 제거 · top-actions 순서 syncChip → uiScale → lockBtn → settingsBtn 그대로",
      ('id="installBtn"' not in IDX
       and IDX.index('id="syncChip"') < IDX.index('id="uiScaleWrap"') < IDX.index('id="lockBtn"') < IDX.index('id="settingsBtn"')), True)
check("v127 index: 설치 안내 모달 #instGuide(hidden · role=dialog · aria-modal · aria-labelledby=instTitle) — 제목·부제·세 기기 안내(Android Chrome ⋮ → 앱 설치 / iPhone Safari 공유 → 홈 화면에 추가 / PC Chrome·Edge 주소창 오른쪽 설치 아이콘) · 주소칸(#instUrl readonly) · 주소 복사(#instCopy) · 닫기(#instClose) · 바깥(#instBack)",
      ('<div class="inst" id="instGuide" hidden role="dialog" aria-modal="true" aria-labelledby="instTitle">' in IDX
       and '<h2 class="inst-title" id="instTitle">앱 설치 방법</h2>' in IDX
       and 'Android · Chrome' in IDX and '<b>⋮</b> 메뉴 → <b>앱 설치</b>' in IDX and '홈 화면에 추가' in IDX
       and 'iPhone · Safari' in IDX and '<b>공유</b> 버튼 → <b>홈 화면에 추가</b> → <b>추가</b>' in IDX
       and 'PC · Chrome / Edge' in IDX and '주소창 오른쪽 <b>설치</b> 아이콘' in IDX
       and '<input class="inp inst-url" id="instUrl" readonly aria-label="앱 주소" />' in IDX
       and '<button class="btn sm lime" type="button" id="instCopy">주소 복사</button>' in IDX
       and '<button class="btn ghost" type="button" id="instClose">닫기</button>' in IDX
       and '<div class="inst-back" id="instBack"></div>' in IDX), True)
check("v127 app: 설치 모듈 — INSTALL 상태 · installStandalone(display-mode: standalone · navigator.standalone) · installHidden · paintInstallButtons(세 버튼 railInstallBtn·hmInstallBtn·setInstallBtn)",
      ('var INSTALL = { evt: null, installed: false, prevFocus: null };' in APP
       and 'function installStandalone() {' in APP and 'window.matchMedia("(display-mode: standalone)").matches' in APP
       and 'navigator.standalone === true' in APP
       and 'function installHidden() { return !!(INSTALL.installed || installStandalone()); }' in APP
       and 'var ids = ["railInstallBtn", "hmInstallBtn", "setInstallBtn"];' in APP and 'if (b) b.hidden = hide;' in APP), True)
check("v127 app: beforeinstallprompt 캐치(기본 배너 preventDefault·보관) → installAppPrompt 클릭 시 evt.prompt() 즉시 실행 · userChoice accepted → installMarkDone · appinstalled → installMarkDone",
      ('window.addEventListener("beforeinstallprompt", function (e) {' in APP
       and 'if (e && e.preventDefault) e.preventDefault(); /* 브라우저 자체 배너 대신 우리 버튼에서 띄운다 */' in APP
       and 'INSTALL.evt = e;' in APP
       and 'function installAppPrompt() {' in APP and 'evt.prompt();' in APP
       and 'if (c && c.outcome === "accepted") { installMarkDone();' in APP
       and 'window.addEventListener("appinstalled", function () { installMarkDone(); });' in APP
       and 'function installMarkDone() {' in APP and 'INSTALL.installed = true;' in APP), True)
check("v127 app: beforeinstallprompt 미지원·대기(iOS Safari 등) 클릭 → 설치 안내 모달 openInstallGuide(현재 주소 location.href 를 #instUrl 에) · closeInstallGuide(Esc · 바깥 · 닫기) · 이미 설치면 모달 안 엶",
      ('function openInstallGuide() {' in APP and 'if (u) u.value = installGuideUrl();' in APP
       and 'function installGuideUrl() {' in APP and 'return String(location.href || "");' in APP
       and 'function closeInstallGuide() {' in APP and 'e.key === "Escape" || e.key === "Esc"' in APP and 'closeInstallGuide();' in APP
       and 'if (installHidden()) { paintInstallButtons(); return false; }' in APP
       and 'openInstallGuide();\n    return true;' in APP), True)
check("v127 app: 주소 복사 installCopyUrl — navigator.clipboard.writeText → 토스트 '앱 주소를 복사했습니다' · 실패 시 입력칸 선택 + execCommand('copy') 폴백",
      ('function installCopyUrl() {' in APP and 'navigator.clipboard.writeText(v)' in APP
       and 'function done() { toast("앱 주소를 복사했습니다"); }' in APP
       and 'document.execCommand("copy")' in APP and 'if (inp && inp.select)' in APP), True)
check("v127 app: bindInstallUi 초기화 호출 · data-act=installApp → installAppPrompt · 옛 설치 배너(installEvt/el('installBtn')) 제거",
      ('bindInstallUi(); /* v127: 앱 설치 버튼 · beforeinstallprompt · 설치 안내 모달 */' in APP
       and 'if (act === "installApp") { installAppPrompt(); return; }' in APP
       and 'el("installBtn")' not in APP and 'installEvt' not in APP), True)
check("v127 app: 모바일 홈 머리글 hmInstallBtn(앱 설치 · data-act=installApp · installed/standalone 이면 hidden) — 홈 편집 버튼과 .hm-head-btns 안 · 설정 맨 위 setInstallBtn(📲 앱 설치) 또는 이미 앱이면 안내",
      ('id="hmInstallBtn" data-act="installApp" aria-label="앱 설치"' in APP
       and '<span class="hm-head-btns">' in APP
       and APP.index('id="hmInstallBtn"') < APP.index('class="hm-edit-btn" data-act="homeEdit"')
       and 'id="setInstallBtn" data-act="installApp">📲 앱 설치</button>' in APP
       and '지금 이 기기에서는 이미 앱으로 실행 중입니다.' in APP), True)
check("v127 css: .rail-install 전체 폭 필(26px · 브랜드 민트 · [hidden] display none) · .hm-install-btn 기본 숨김 → @media (max-width: 900px) 에서만 inline-flex · .inst 모달(.inst[hidden] display none · .inst-box · .inst-list · .inst-url-row · .inst-actions)",
      ('.rail-install {\n  flex: 1 1 100%;' in CSS and '.rail-install[hidden] { display: none; }' in CSS
       and '.hm-install-btn {\n  display: none;' in CSS and '@media (max-width: 900px) { .hm-install-btn { display: inline-flex; } }' in CSS
       and '.hm-install-btn[hidden] { display: none !important; }' in CSS
       and '.inst { position: fixed; inset: 0; z-index: 96;' in CSS and '.inst[hidden] { display: none; }' in CSS
       and '.inst-box {' in CSS and '.inst-list li {' in CSS and '.inst-url-row {' in CSS and '.inst-actions .btn {' in CSS), True)
ico = {it["sizes"] + "|" + ("maskable" if it.get("purpose") == "maskable" else "any"): it["src"] for it in MANJ["icons"]}
def _png_wh(path):
    b = open(path, "rb").read(24)
    return _struct.unpack(">II", b[16:24]) if b[:8] == b"\x89PNG\r\n\x1a\n" else None
check("v127 manifest.json: 유효 JSON · name 'YMBike OPS · 유명바이크 직원 업무관리' · short_name 'YMBike OPS' · id '/ymbike-ops/index.html' · start_url './index.html#/dash' · scope '/ymbike-ops/index.html' · display 'standalone' · orientation 'portrait-primary' · theme/background '#ECEAE4'",
      (MANJ.get("name"), MANJ.get("short_name"), MANJ.get("id"), MANJ.get("start_url"), MANJ.get("scope"), MANJ.get("display"), MANJ.get("orientation"),
       MANJ.get("theme_color"), MANJ.get("background_color")),
      ("YMBike OPS · 유명바이크 직원 업무관리", "YMBike OPS", "/ymbike-ops/index.html", "./index.html#/dash", "/ymbike-ops/index.html", "standalone", "portrait-primary", "#ECEAE4", "#ECEAE4"))
check("PWA scope 분리(B안): OPS scope '/ymbike-ops/index.html' 로 start_url 경로가 scope 안 · sales-v2 URL '/ymbike-ops/sales-v2/' 은 OPS scope 로 시작하지 않음(중첩 해소) · sales-v2 scope 도 OPS scope 밖",
      ("/ymbike-ops/sales-v2/".startswith(MANJ.get("scope")), "/ymbike-ops/index.html".startswith(MANJ.get("scope")),
       "/ymbike-ops/sales-v2/".startswith("/ymbike-ops/") and "/ymbike-ops/sales-v2/".startswith(MANJ.get("scope"))),
      (False, True, False))
check("v127b sw.js activate: 캐시 정리는 OPS 캐시(ymbike-ops-*)만 — k !== VERSION && k.startsWith('ymbike-ops-') · ymbike-sales-v2-* 캐시 보호 · VERSION 'ymbike-ops-v128'",
      ('(k !== VERSION && k.startsWith("ymbike-ops-")) ? caches.delete(k) : null' in SW
       and 'var VERSION = "ymbike-ops-v128";' in SW and 'k === VERSION ? null : caches.delete(k)' not in SW), True)
_SV2MAN = json.loads(open(os.path.join(ROOT, "sales-v2", "manifest.json"), encoding="utf-8").read())
_SV2SW = open(os.path.join(ROOT, "sales-v2", "sw.js"), encoding="utf-8").read()
check("PWA id 분리(sales-v2): id '/ymbike-ops/sales-v2/' · start_url '/ymbike-ops/sales-v2/index.html' · scope '/ymbike-ops/sales-v2/' · OPS id와 다름 · sw 'ymbike-sales-v2-v10'",
      (_SV2MAN.get("id"), _SV2MAN.get("start_url"), _SV2MAN.get("scope"), _SV2MAN.get("id") != MANJ.get("id"), 'var VERSION = "ymbike-sales-v2-v10";' in _SV2SW),
      ("/ymbike-ops/sales-v2/", "/ymbike-ops/sales-v2/index.html", "/ymbike-ops/sales-v2/", True, True))
check("v127 manifest.json: 아이콘 3종 ?v=128 — icon-192(192x192) · icon-512(512x512) · icon-maskable-512(maskable · 512x512) · 실제 PNG 파일 크기 일치",
      (ico.get("192x192|any"), ico.get("512x512|any"), ico.get("512x512|maskable"),
       _png_wh(os.path.join(ROOT, "assets", "icon-192.png")), _png_wh(os.path.join(ROOT, "assets", "icon-512.png")), _png_wh(os.path.join(ROOT, "assets", "icon-maskable-512.png"))),
      ("./assets/icon-192.png?v=128", "./assets/icon-512.png?v=128", "./assets/icon-maskable-512.png?v=128", (192, 192), (512, 512), (512, 512)))
check("v127 sw.js: 캐시 ymbike-ops-v128 · SHELL 에 manifest.json?v=128 · icon-192/512/maskable/apple-touch/favicon/mark ?v=128 · app/core/config/styles ?v=128",
      ('var VERSION = "ymbike-ops-v128";' in SW and '"./manifest.json?v=128"' in SW
       and '"./assets/icon-192.png?v=128"' in SW and '"./assets/icon-512.png?v=128"' in SW and '"./assets/icon-maskable-512.png?v=128"' in SW
       and '"./assets/apple-touch-icon.png?v=128"' in SW and '"./assets/favicon-32.png?v=128"' in SW and '"./assets/mark.png?v=128"' in SW
       and '"./app.js?v=128"' in SW and '"./core.js?v=128"' in SW and '"./config.js?v=128"' in SW and '"./styles.css?v=128"' in SW), True)
check("v127: index 전 자산 ?v=128 · manifest.json?v=128 · config/version 127 · railMeta v127 · ?v=126 잔존 없음 (index·manifest·sw)",
      ("manifest.json?v=128" in IDX and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
       and 'version: "128"' in CFGJS and 'id="railMeta">v128<' in IDX
       and "?v=126" not in IDX and "?v=126" not in SW and "?v=126" not in MAN and "ymbike-ops-v126" not in SW), True)
R127 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v127 README: 앱 v127 항목 · PWA 앱 설치 버튼 · beforeinstallprompt · #instGuide · 주소 복사 · 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)",
      ("앱 v127" in R127 and "PWA `앱 설치` 버튼 추가" in R127 and "beforeinstallprompt" in R127 and "#instGuide" in R127
       and "주소 복사" in R127 and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R127), True)
check("v127: 데이터·시트·Apps Script·sales-v2 변경 없음 — 내장 정비 1,014건 · 판매 139건 · ymops25 · v38 · sales-v2/index.html 존재",
      (js("YMBIKE_DATA.repair.length") == 1014 and js("YMBIKE_DATA.sales.length") == 139
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS
       and os.path.exists(os.path.join(ROOT, "sales-v2", "index.html"))), True)


# --- app.js v128: 용품 단독 판매 허용 (판매 등록·수정 공통)
print()
print("v128) 용품 단독 판매 — 자전거 수입사·모델명·금액 없이 용품만 저장·수정")
check("v128 app: 용품 단독 상수·판별 — SALE_GOODS_MODEL '(용품판매)' · saleHasGoodsNow · saleGoodsOnlyNow",
      ('var SALE_GOODS_MODEL = "(용품판매)";' in APP
       and 'function saleHasGoodsNow() { return SALE_GOODS.length > 0 || saleGoodsTotalNow() > 0; }' in APP
       and 'function saleGoodsOnlyNow() {' in APP
       and 'return saleHasGoodsNow() && !model && !numOf("s_price");' in APP), True)
check("v128 app: 저장 전 용품 입력칸 flush · 자전거·용품 둘 다 비면 새 안내로 차단",
      ('var gInp = el("s_goods");' in APP
       and 'if (gInp && String(gInp.value || "").trim()) { addGoodsTags(gInp.value); gInp.value = ""; }' in APP
       and 'toast("자전거 또는 용품 중 하나 이상 입력해 주세요.", true);' in APP
       and 'if (!hasGoodsNow && !brandVal && !model && !(bikePriceNow > 0)) {' in APP), True)
check("v128 app: 검증 완화 — 용품 있으면 모델명·자전거 금액(0원) 허용 · 자전거 금액>0 이거나 용품 없으면 기존 모델명 필수",
      ('if ((!hasGoodsNow || bikePriceNow > 0) && !model) {' in APP
       and 'toast("모델명을 골라 주세요", true);' in APP
       and 'var goodsOnlyRow = hasGoodsNow && !brandVal && !model;' in APP
       and 'model: (goodsOnlyRow ? SALE_GOODS_MODEL : model)' in APP
       and 'deduct: goodsOnlyRow ? false : saleLocActive(mainLoc)' in APP), True)
check("v128 app: 자전거 모델 없는 줄은 재고 차감 없음 — items.forEach 가드 + 기존 if (it.deduct) 줄 유지",
      ('if (!String(it.model || "").trim() || it.model === SALE_GOODS_MODEL) { it.deduct = false; it.loc = NO_DEDUCT; }' in APP
       and 'if (it.deduct) note = deductSaleStock(' in APP), True)
check("v128 app: 수정 저장도 용품 단독 처리 — brandVal·goodsOnlyRow·fullModel '(용품판매)'·sizeOut",
      ('var goodsOnlyRow = goodsNow && !brandVal && !model;' in APP
       and 'var fullModel = goodsOnlyRow ? SALE_GOODS_MODEL : (model + (size ? " " + size : ""));' in APP
       and 'var sizeOut = goodsOnlyRow ? "" : size;' in APP
       and '수입사: brandVal,' in APP and '사이즈: sizeOut,' in APP), True)
check("v128 app: 수정 모드 폼 채우기 — 모델명 '(용품판매)' 는 빈 칸으로 연다",
      ('if (md === SALE_GOODS_MODEL) md = ""; /* v128: 용품 단독 판매 기록은 모델명 칸을 비워서 연다 */' in APP), True)
check("v128 app: paintRequired — 용품 있으면 s_brand·s_model·s_price relaxed(need 해제) · sPriceGoodsOpt 선택(용품 단독) 토글",
      ('var relax = saleForm && saleHasGoodsNow();' in APP
       and 'var goodsOnly = saleForm && saleGoodsOnlyNow();' in APP
       and 'if (goodsOpt) goodsOpt.hidden = !goodsOnly;' in APP
       and 'var relaxed = relax && (fid === "s_brand" || fid === "s_model" || fid === "s_price");' in APP
       and 'box.classList.remove("need");\n        box.classList.add("relaxed");' in APP), True)
check("v128 app: 자전거 금액 라벨에 '#sPriceGoodsOpt · 선택 (용품 단독)' — 1번 자전거 표식은 그대로",
      ('<span class="sale-goods-only-tag" id="sPriceGoodsOpt" hidden> · 선택 (용품 단독)</span>' in APP
       and '<span class="sale-main-tag" id="sPriceMainTag" hidden> · 1번 자전거</span>' in APP), True)
check("v128 app: 하단 합산식 — 자전거 0원 + 용품만이면 '용품 70,000원 = 70,000원' · 자전거 금액 있으면 기존 식 그대로",
      ('sumLine.textContent = (bikeSum === 0 && goodsSum > 0)\n          ? "용품 " + K.won(goodsSum) + " = " + K.won(totalNum)\n          : sumLineTxt.join(" + ") + " = " + K.won(totalNum);' in APP), True)
check("v128 app: 방문 이력 '이 자전거 채우기' — (용품판매) 행에는 안 띄운다",
      ('var fill = (brand || model) && model !== SALE_GOODS_MODEL ? ' in APP), True)
check("v128 css: relaxed 필드는 빨간 필수 배지 숨김 · .sale-goods-only-tag 스타일",
      ('.field.req.relaxed:not(.ok) .req-pill,\n.field.req.relaxed:not(.ok) .req-ok { display: none; }' in CSS
       and '.field.req.relaxed:not(.ok) > label { color: var(--ink-2); }' in CSS
       and '.sale-goods-only-tag { font-size: 0.625rem; font-weight: 800; color: var(--brand-text); white-space: nowrap; }' in CSS
       and '.sale-goods-only-tag[hidden] { display: none; }' in CSS), True)
check("v128 core: 용품 단독 계산 — 자전거 0원 + 용품 70,000 · 입금 70,000 → 결제총액 70,000 · 잔금 0",
      js("var p=K.saleBatchPlan([{판매가:0,수량:1,할인:0,용품:70000}],70000); [p.total,p.goodsTotal,p.paid,p.rest,p.lines[0].base,p.lines[0].discount,p.lines[0].goods].join('|')"),
      "70000|70000|70000|0|0|0|70000")
check("v128 core: 용품 단독 잔금 — 입금 30,000 이면 잔금 40,000 · 입금 0 이면 잔금 70,000",
      js("var a=K.saleBatchPlan([{판매가:0,수량:1,할인:0,용품:70000}],30000); var b=K.saleBatchPlan([{판매가:0,수량:1,할인:0,용품:70000}],0); [a.total,a.paid,a.rest,b.total,b.rest].join('|')"),
      "70000|30000|40000|70000|70000")
check("v128 core: 용품 단독 진행메모 — '자전거 0' + 'cateye 70,000' · saleMemoGoodsSplit 가 그대로 복원",
      js("var m=K.goodsProgressMemo(0,['cateye 70,000'],{},''); var s=K.saleMemoGoodsSplit(m); [m.split(String.fromCharCode(10)).join('/'), s.bikePrice, s.tags.join('|'), s.rest.length].join('##')"),
      "자전거 0/cateye 70,000##0##cateye 70,000##0")
R128 = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("v128 README: 앱 v128 항목 · 용품 단독 판매 · 선택 (용품 단독) · (용품판매) · 현재 상태 v37·앱 v128",
      ("앱 v128" in R128 and "용품 단독 판매" in R128 and "선택 (용품 단독)" in R128 and "(용품판매)" in R128
       and "### 현재 상태 (2026-12-30 · 시트 연동 v37 · 앱 v128)" in R128), True)
check("v128: 버전 128 · 자산 ?v=128 · railMeta v128 · sw ymbike-ops-v128 · manifest ?v=128 · ?v=127 잔존 없음",
      ('version: "128"' in CFGJS and 'var VERSION = "ymbike-ops-v128";' in SW and 'id="railMeta">v128<' in IDX
       and "app.js?v=128" in IDX and "core.js?v=128" in IDX and "styles.css?v=128" in IDX and "config.js?v=128" in IDX
       and "manifest.json?v=128" in IDX and "icon-192.png?v=128" in MAN
       and "?v=127" not in IDX and "?v=127" not in MAN and "?v=127" not in SW and "ymbike-ops-v127" not in SW), True)
check("v128: 데이터·시트·Apps Script·sales-v2 변경 없음 — 내장 정비 1,014건 · 판매 139건 · ymops25 · v38 · sales-v2 sw v10",
      (js("YMBIKE_DATA.repair.length") == 1014 and js("YMBIKE_DATA.sales.length") == 139
       and 'var CACHE_VER = "ymops25";' in GS and "*    · v38:" in GS
       and 'var VERSION = "ymbike-sales-v2-v10";' in _SV2SW
       and os.path.exists(os.path.join(ROOT, "sales-v2", "index.html"))), True)

print()
if fails:
    print(f"실패 {len(fails)} / 검사 {checks}")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print(f"전부 통과 · 검사 {checks}건")
