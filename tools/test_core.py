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
check("gs 캐시 버전 ymops15", 'var CACHE_VER = "ymops15";' in GS, True)
check("gs 연결 시트 새 ID(1hCmwv6Q…)", 'var BOOK_ID = "1hCmwv6QSTEP6OQeyYXBnT0encOOr36WBHTpW4Ywy15w";' in GS and "1EwW4cT69" not in GS, True)
check("app.js boot 시간제한(8초)", "sheetBootUrl(conn), 8000" in APP, True)
check("sw.js 캐시 v46", 'var VERSION = "ymbike-ops-v46";' in SW, True)
check("index.html 자산 v46", "?v=39" not in IDX and "?v=42" not in IDX and "?v=43" not in IDX and "?v=44" not in IDX and "?v=45" not in IDX and "app.js?v=46" in IDX and "core.js?v=46" in IDX and "styles.css?v=46" in IDX, True)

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
check("홈: 편집 섹션 순서", 'data-act="homeSecUp"' in APP and 'data-act="homeSecDown"' in APP, True)
check("홈: 빠른 실행 버튼 편집", 'data-act="homeScToggle"' in APP and 'data-act="homeScUp"' in APP and 'data-act="homeScDown"' in APP, True)
check("홈: 열 수 선택(2·3·4열)", 'data-act="homeCols"' in APP and '[2, 3, 4]' in APP, True)
check("홈: 기본으로 되돌리기", 'data-act="homeReset"' in APP and '기본 홈으로 되돌렸습니다' in APP, True)
check("홈: 미출고/최근 내역 접기", 'data-act="homeCollapse"' in APP and 'data-act="homeTab"' in APP, True)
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

print("6) v32: 통합조회 탭·취소 상태·최신순 정렬·2행 끼워넣기")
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
check("styles.css 8탭 배치", "repeat(8, minmax(0, 1fr))" in CSS, True)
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
check("칩 누르면 바로 계산·재계산", 'data-act="salePct"' in APP and 'if (act === "salePct")' in APP, True)
check("판매가 고치면 recalc 에서 할인 재계산", APP.count("applySaleDiscPct();") == 1, True)
check("할인 칸 직접 입력하면 % 해제", 'if (t.id === "s_disc" && salePctOn()) { UI.salePct = null; paintSalePct(); }' in APP, True)
check("같은 % 칩 다시 누르면 해제", "UI.salePct = (salePctOn() && UI.salePct === pct) ? null : pct;" in APP, True)
check("화면을 열 때·비우기에서 % 초기화", APP.count("UI.salePct = null;") == 3, True)
check("할인 칸은 직접 입력 그대로 살아 있음", 'id: "s_disc", key: "disc", label: "할인", money: true' in APP, True)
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
check("v35: 정비·판매 두 화면에 패널", APP.count('<div class="entry-body">') == 2 and APP.count('visitPanelHtml("repair")') == 1 and APP.count('visitPanelHtml("sale")') == 1, True)
check("v35: 데스크톱 960px 옆 고정 패널", "@media (min-width: 960px)" in CSS and "grid-template-columns: minmax(0, 1fr) 320px" in CSS and "grid-column: 2; grid-row: 1; order: 0; position: sticky; top: 76px;" in CSS, True)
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
check("gs 재고이력 머리글", 'var STOCK_LOG_HEADERS = ["일시", "모델명", "수입사", "위치", "변경전", "변경후", "차이", "담당자", "비고"];' in GS, True)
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
print("11) v37: 출퇴근 상위 탭 승격 (데스크톱 레일 + 모바일 하단 탭 · v46 기준 8개)")
check("index.html 출퇴근 상위 탭 2곳", IDX.count('data-nav="attendance"') == 2 and IDX.count('href="#/attendance"') == 2, True)
check("index.html 레일 8항목", IDX.count('class="rail-item"') == 8 and IDX.count('class="tab"') == 8, True)
rail_order = ['home', 'repair', 'sale', 'stock', 'suppliers', 'customers', 'attendance', 'hub']
rail = IDX[IDX.index('class="rail-nav"'):IDX.index('class="rail-foot"')]
tabbar = IDX[IDX.index('class="tabbar"'):IDX.index('</nav>', IDX.index('class="tabbar"'))]
check("레일 순서: 홈·정비·판매·재고·거래처·통합조회·출퇴근·내역", all(f'data-nav="{k}"' in rail for k in rail_order) and [rail.index(f'data-nav="{k}"') for k in rail_order] == sorted(rail.index(f'data-nav="{k}"') for k in rail_order), True)
check("하단 탭 순서: 홈·정비·판매·재고·거래처·통합조회·출퇴근·내역", all(f'data-nav="{k}"' in tabbar for k in rail_order) and [tabbar.index(f'data-nav="{k}"') for k in rail_order] == sorted(tabbar.index(f'data-nav="{k}"') for k in rail_order), True)
check("출퇴근 라벨", rail.count('<span>출퇴근</span>') == 1 and tabbar.count('<span>출퇴근</span>') == 1, True)
check("app.js navKey: 출퇴근은 자기 탭", 'if (tab === "task" || tab === "consent" || tab === "revenue") return "hub";' in APP and 'tab === "task" || tab === "consent" || tab === "revenue" || tab === "attendance"' not in APP, True)
check("출퇴근 화면 뒤로가기 링크 제거", "'<div class=\"view-head\">' +\n        '<h1>출퇴근 관리</h1>" in APP, True)
check("v46: 탭바 8열 + 좌우 펴짐 방지", ".tabbar" in CSS and "grid-template-columns: repeat(8, minmax(0, 1fr));" in CSS and ".tab span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }" in CSS, True)
check("v37: 좁은 화면 탭 글씨·아이콘 축소", "@media (max-width: 420px)" in CSS and ".tab { padding: 6px 0 4px; gap: 2px; font-size: 0.5625rem;" in CSS, True)

print()
print("12) v20: 시트 오름차순(옛날→최신)·맨 아래 추가·앱 화면은 최신순")
ctx.eval("var U1=[{날짜:'2026-12-16',고객명:'위',_row:2},{날짜:'2026-12-16',고객명:'아래',_row:5},{날짜:'2026-12-15',고객명:'어제',_row:4}];")
check("같은 날 최신순: _row 큰 쪽(맨 아래) 먼저", js("K.sortList(U1,'new',{date:'날짜'}).map(function(x){return x.고객명}).join(',')"), "아래,위,어제")
check("같은 날 오래된순: _row 작은 쪽 먼저", js("K.sortList(U1,'old',{date:'날짜'}).map(function(x){return x.고객명}).join(',')"), "어제,위,아래")
ctx.eval("var U2=[{날짜:'2026-12-16',고객명:'A',_row:9},{날짜:'2026-12-16',고객명:'B',_row:10,타임스탬프:'2026-12-16 09:00:00'},{날짜:'2026-12-16',고객명:'C',_row:11,타임스탬프:'2026-12-16 18:00:00'}];")
check("같은 날 타임스탬프가 _row 보다 우선", js("K.sortList(U2,'new',{date:'날짜'}).map(function(x){return x.고객명}).join('')"), "CBA")
check("시트에 방금 저장한 기록(_row 없음)이 맨 앞", js("K.newestCompare('2026-12-16',{_row:null},'2026-12-16',{_row:1012}) < 0"), True)
check("gs v21 캐시 버전 ymops15", 'var CACHE_VER = "ymops15";' in GS, True)
check("gs 정비·판매 bottomAdd", GS.count("bottomAdd: true") == 2 and "topAdd" not in GS, True)
check("gs doPost add 맨 아래(nextRow)", "var target = nextRow(sheet, ix, def);" in GS and "sheet.insertRowAfter(1);" not in GS and "target = 2;" not in GS, True)
check("gs 이전 기록 줄 서식 복사", "sheet.getRange(target - 1, 1, 1, fmtCols).copyFormatToRange(sheet, 1, fmtCols, target, target)" in GS, True)
check("gs 새 줄 날짜 형식 yyyy-mm-dd 강제", 'setNumberFormat("yyyy-mm-dd")' in GS and 'setNumberFormat("yyyy-mm-dd hh:mm:ss")' in GS, True)
check("gs boot 정비 50·판매 30 꼬리", "sliceTail(fast.repair, BOOT_REPAIR)" in GS and "sliceTail(fast.sales, BOOT_SALES)" in GS, True)
check("gs getFastCompact 정비·판매 tail", 'readTailCompact("repair", RECENT_REPAIR)' in GS and 'readTailCompact("sales", RECENT_SALES)' in GS, True)
check("gs readTopCompact·sliceHead 제거", "readTopCompact" not in GS and "sliceHead" not in GS, True)
check("gs stock_log 는 boot/fast/all 밖", "stock_log" not in GS[GS.index("function getBootCompact"):GS.index("function getRecentCompact")] and "stock_log" not in GS[GS.index("function getFastCompact"):GS.index("function getBootCompact")] and "stock_log" not in GS[GS.index("function getAllCompact"):GS.index("function getFastCompact")], True)
check("app v46 캐시", 'var VERSION = "ymbike-ops-v46";' in SW and "app.js?v=46" in IDX and "core.js?v=46" in IDX, True)
# 중간에 빈 줄이 있어도 실제 마지막 기록 줄 바로 아래에 붙인다
ctx.eval("function mkSheet(rows){return {getLastRow:function(){return rows.length;},getRange:function(r,c,nr,nc){return {getDisplayValues:function(){var out=[];for(var i=0;i<nr;i++){var row=rows[r-1+i]||[];var seg=[];for(var j=0;j<nc;j++)seg.push(row[c-1+j]==null?'':row[c-1+j]);out.push(seg);}return out;}};}};}")
ctx.eval("var GR=[['h','h','h','모델명','접수내용'],['','','','A','a'],['','','','',''],['','','','B','b'],['','','','',''],['','','','','']];")
check("nextRow: 중간 빈 줄 건너뛰고 마지막 실제 기록 줄 다음", js("nextRow(mkSheet(GR), {모델명:3, 접수내용:4}, TYPES.repair)"), 5)

print()
print("13) v42: 대기 동기화 건 확인·비우기 · 전송 실패 안내")
CFGJS = open(os.path.join(ROOT, "config.js"), encoding="utf-8").read()
MAN = open(os.path.join(ROOT, "manifest.json"), encoding="utf-8").read()
check("config CFG.version 46", 'version: "46"' in CFGJS, True)
check("manifest 자산 v46", "icon-192.png?v=46" in MAN and "?v=42" not in MAN and "?v=43" not in MAN and "?v=44" not in MAN and "?v=45" not in MAN, True)
check("대기 목록 함수 있음", "function pendingItems()" in APP and "function pendingInnerHtml()" in APP and "function paintPendingList()" in APP, True)
check("대기 비우기 함수 있음", "function clearPending()" in APP and 'data-act="clearPending"' in APP and "대기 기록 비우기" in APP, True)
check("대기 종류 5가지 표시", all(('kind: "' + k + '"') in APP for k in ["정비", "판매", "업무", "수정", "재고조정"]), True)
check("대기 목록은 설정 시트 연동 카드에", '<div id="pendListBox">' in APP and 'pendingInnerHtml() + "</div>"' in APP, True)
check("비우기: 확인 후 edits·stockPending·미전송 기록 정리", 'if (!confirm("시트에 아직 못 보낸 대기 기록 " + n + "건을' in APP and "S.edits = [];" in APP and "S.stockPending = {};" in APP and "S.repairs = S.repairs.filter(function (r) { return r.synced; });" in APP and "S.sales = S.sales.filter(function (r) { return r.synced; });" in APP and "S.tasks = S.tasks.filter(function (r) { return r.synced; });" in APP, True)
check("비우기 뒤 저장·갱신·렌더", "saveData();\n    updateSync();\n    render();\n    openSettings();" in APP, True)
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
check("필수 입력칸 강조 유지", ".field.req.need .inp { border-color: var(--coral); background: #fff4ee; }" in CSS and ".field.req.ok .inp { border-color: var(--mint); background: #f4fbf9; }" in CSS, True)
check("sw v46", 'var VERSION = "ymbike-ops-v46";' in SW and "?v=42" not in SW and "?v=43" not in SW and "?v=44" not in SW and "?v=45" not in SW, True)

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
check("삭제 확인창에 시트 삭제 안내", "구글 시트에서 이 줄을 완전히 지웁니다. 되돌릴 수 없습니다." in APP, True)

print()
print("16) v45: 수입사·거래처 주문 사이트 목록 (#/suppliers)")
check("config 기본 거래처 15곳", js("YMBIKE_OPS_CONFIG.suppliers.length"), 15)
check("거래처 id 중복 없음", js("(function(){var a=YMBIKE_OPS_CONFIG.suppliers.map(function(s){return s.id}); return new Set(a).size===a.length;})()"), True)
check("거래처마다 이름·분류·메모·http(s) 주소", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return !!(s.name&&s.cat&&s.memo&&/^https?:\\/\\//.test(s.url))})"), True)
check("거래처 항목은 공개 정보만(id·name·cat·memo·url)", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return Object.keys(s).sort().join(',')==='cat,id,memo,name,url'})"), True)
check("거래처 메모에 이메일 없음", js("YMBIKE_OPS_CONFIG.suppliers.every(function(s){return !/@/.test(JSON.stringify(s))})"), True)
check("나눅스 주소", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.name==='나눅스네트웍스'})[0].url"), "https://www.nnxsports.com/")
check("수호스포츠 http 주소", js("YMBIKE_OPS_CONFIG.suppliers.filter(function(s){return s.name==='수호스포츠'})[0].url"), "http://www.soohosports.com/")
check("app TABS·VIEWS·BINDS 에 suppliers", '"suppliers"' in APP and 'suppliers: viewSuppliers' in APP and 'suppliers: bindSuppliers' in APP, True)
check("app navKey suppliers 는 자기 탭", 'if (tab === "suppliers") return "hub";' not in APP and 'if (tab === "task" || tab === "consent" || tab === "revenue") return "hub";' in APP, True)
check("app 거래처 목록·검색 함수", all(f in APP for f in ['function supplierList()', 'function supplierFiltered()', 'function refreshSuppliersList()', 'function viewSuppliers()', 'function bindSuppliers()']), True)
check("app 기기 저장 키(localStorage)", 'var SUPKEY = "ymbike.ops.suppliers.v1";' in APP and "localStorage.setItem(SUPKEY" in APP and "localStorage.getItem(SUPKEY)" in APP, True)
check("app 거래처 행: 새 탭 + 주소 복사 버튼", 'class="sup-hit"' in APP and 'target="_blank" rel="noopener"' in APP and 'data-act="copy" data-v="' in APP and '주소 복사' in APP, True)
check("app 거래처 추가·삭제·초기화", all(x in APP for x in ['data-act="supAddToggle"', 'data-act="supDel"', 'data-act="supReset"', 'id="supName"', 'id="supUrl"', 'id="supMemo"', 'id="supCat"', 'function addSupplier()', 'function removeSupplier(id)']), True)
check("app 거래처 검색·분류 필터", 'id="supQ"' in APP and 'data-act="supCat"' in APP and 'K.search(list, q, ["name", "memo", "url", "cat"])' in APP, True)
check("app 재고조정 상단 수입사·거래처 주문 바로가기", 'class="stock-order-btn" href="#/suppliers" data-nav="suppliers"' in APP and '수입사·거래처 주문' in APP and 'sob-go">↗' in APP, True)
check("app 내역·업무에 수입사·거래처 항목", 'href: "#/suppliers", nav: "suppliers", ic: "suppliers", title: "수입사·거래처"' in APP, True)
check("app 홈 빠른 실행에 수입사·거래처", '{ id: "suppliers", href: "#/suppliers", nav: "suppliers", ic: "suppliers", t: "수입사·거래처" }' in APP and 'suppliers: \'<path d="M10 13' in APP, True)
check("styles 수입사·거래처 스타일", all(c in CSS for c in ['.stock-order-btn', '.sup-head', '.sup-tools', '.sup-row', '.sup-hit', '.sup-actions', '.sup-btn', '.sup-add-grid', '.sup-empty']), True)
check("config v46", 'version: "46"' in CFGJS, True)
check("index.html v46 자산", "app.js?v=46" in IDX and "styles.css?v=46" in IDX and "config.js?v=46" in IDX and "?v=45" not in IDX, True)
check("manifest v46", "icon-192.png?v=46" in MAN and "?v=45" not in MAN, True)
check("sw v46", 'var VERSION = "ymbike-ops-v46";' in SW and "?v=45" not in SW, True)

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
check("v46: .tabbar 8열", "grid-template-columns: repeat(8, minmax(0, 1fr));" in CSS and "repeat(7, minmax(0, 1fr))" not in CSS, True)
check("v46: config·manifest·sw·index 버전 46", 'version: "46"' in CFGJS and "icon-192.png?v=46" in MAN and 'var VERSION = "ymbike-ops-v46";' in SW and "app.js?v=46" in IDX, True)

print()
if fails:
    print(f"실패 {len(fails)} / 검사 {checks}")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print(f"전부 통과 · 검사 {checks}건")
