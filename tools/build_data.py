#!/usr/bin/env python3
"""유명바이크 업무관리 DB(xlsx) -> data.js 생성기

원본: downloads/유명바이크_업무관리_DB.xlsx
출력: work/ymbike-ops/data.js  (window.YMBIKE_DATA)

4개 시트(판매현황·정비현황·재고관리·주기업무)를 열 순서대로 배열로 압축해 넣고,
자동완성에 쓸 빈도 목록(브랜드/모델/정비내용/부품/고객)을 함께 만든다.
"""
import json
import re
import sys
import datetime
from collections import Counter, OrderedDict

import openpyxl

SRC = "../../../downloads/유명바이크_업무관리_DB.xlsx"
# 공개 저장소(GitHub Pages)로 나가는 빌드는 고객 전화번호를 가린다.
# 실데이터 그대로 만들어야 할 때만: python3 build_data.py --full
PUBLIC = "--full" not in sys.argv
OUT = "../data.js"

SALES_COLS = ["완료일시", "구분", "수입사", "내용", "계약일", "예정일", "모델명",
              "진행메모", "고객명", "전화번호", "결제총액", "입금액", "잔금", "비고"]
REPAIR_COLS = ["완료일시", "작업진행사항", "수입사", "모델명", "접수내용", "접수일",
               "완료예정일", "정비부품", "견적", "고객명", "전화번호",
               "결제예정총액", "선금", "잔액", "비고"]
INV_COLS = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "1층", "복층",
            "2층조립", "4층박스", "총재고", "권장소비자가격", "프레임", "변속",
            "브레이크", "무게", "권장키", "비고", "관련링크"]
TASK_COLS = ["구분", "범주", "진행업무", "시작일", "마감일", "진행메모", "담당자", "비고"]

HEADERS = {
    "sales": SALES_COLS,
    "repair": REPAIR_COLS,
    "inventory": INV_COLS,
    "tasks": TASK_COLS,
}
# xlsx 헤더 -> 내부 키
XLSX_HEADER = {
    "모델명(사이즈/규격)": "모델명",
    "수입사(브랜드)": "수입사",
    "견적/처리결과": "견적",
    "시작(예정일)": "시작일",
    "마감(예정일)": "마감일",
    "담당자": "담당자",
}
MONEY = {"결제총액", "입금액", "잔금", "결제예정총액", "선금", "잔액", "권장소비자가격"}


def s(v):
    if v is None:
        return ""
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def d(v):
    """날짜만 남긴다."""
    t = s(v)
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.match(r"^(\d{4})\.\s?(\d{1,2})\.\s?(\d{1,2})", t)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""


def num(v):
    t = s(v).replace(",", "").replace("원", "").strip()
    if not t:
        return None
    try:
        return int(float(t))
    except ValueError:
        return None


PHONE_RE = re.compile(r"0\d{1,2}[-.\s]?\d{3,4}[-.\s]?\d{4}")
ADDR_RE = re.compile(
    r"(서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)"
    r"[^\s]{0,8}\s*(?:[가-힣]{1,5}(?:시|군|구)\s*){1,3}[^\s]{0,10}?(?:로|길|동|읍|면)[^\s]*"
)
ROAD_RE = re.compile(r"[가-힣]{2,}(?:로|길)\s*\d+(?:-\d+)?")
DONG_RE = re.compile(r"[가-힣A-Za-z]{2,}(?:아파트|빌라|오피스텔|맨션|타워)")
UNIT_RE = re.compile(r"(?<![\d-])\d{1,4}-\d{2,4}(?![\d-])")


def mask_pii(text):
    """메모·견적 등 자유 입력에 섞인 전화번호를 가리고, 주소가 나오면 그 뒤를 자른다."""
    if not text:
        return text
    out = PHONE_RE.sub(lambda m: mask_phone(m.group(0)), text)
    cut = None
    for rx in (ADDR_RE, ROAD_RE, DONG_RE, UNIT_RE):
        m = rx.search(out)
        if m and (cut is None or m.start() < cut):
            cut = m.start()
    if cut is not None:
        out = out[:cut].strip(" ,·-/()") + " …"
    return re.sub(r"\s{2,}", " ", out).strip()


def mask_name(v):
    """고객 이름을 성 + ○○ 로 가린다 (공개 저장소 배포용)."""
    v = s(v)
    if not v or v in ("미상", "고객", "기타"):
        return v
    if not re.search(r"[가-힣]", v):
        return (v[:4] + "***") if len(v) > 4 else v
    return v[0] + ("○" if len(v) <= 2 else "○○")


def mask_phone(p):
    d = re.sub(r"[^0-9]", "", p or "")
    if len(d) < 9:
        return p
    return ("02" if d.startswith("02") else d[:3]) + "-****-" + d[-4:]


def phone(v):
    t = re.sub(r"[^0-9]", "", s(v))
    if len(t) == 11:
        return f"{t[:3]}-{t[3:7]}-{t[7:]}"
    if len(t) == 10:
        if t.startswith("02"):
            return f"{t[:2]}-{t[2:6]}-{t[6:]}"
        return f"{t[:3]}-{t[3:6]}-{t[6:]}"
    return s(v)


def clip(t, n=200):
    t = s(t)
    return t if len(t) <= n else t[: n - 1] + "…"


def brand(t):
    """'스마트(SMART)' -> '스마트' : 같은 브랜드의 두 표기를 하나로."""
    t = s(t)
    t2 = re.sub(r"\s*\([^)]*\)\s*$", "", t).strip()
    t2 = re.sub(r"^(거|브랜드)\s+", "", t2).strip()
    # '드 VLLU' · '블루 삼천리' 처럼 앞에 잘린 토막이 붙은 셀을 정리
    parts = t2.split()
    if len(parts) == 2 and parts[0] == parts[1]:
        t2 = parts[0]
    elif len(parts) >= 2 and len(parts[0]) <= 2:
        t2 = " ".join(parts[1:])
    return t2 or t


wb = openpyxl.load_workbook(SRC, data_only=True)


def read_sheet(name):
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    head = [s(c) for c in rows[0]]
    keys = [XLSX_HEADER.get(h, h) for h in head]
    out = []
    for raw in rows[1:]:
        if all(c is None or s(c) == "" for c in raw):
            continue
        rec = {}
        for k, v in zip(keys, raw):
            rec[k] = s(v)
        out.append(rec)
    return out


raw_sales = read_sheet("판매현황")
raw_repair = read_sheet("정비현황")
raw_inv = read_sheet("재고관리")
raw_tasks = read_sheet("주기업무")


def build_sales(rec):
    r = OrderedDict()
    r["완료일시"] = d(rec.get("완료일시"))
    r["구분"] = s(rec.get("구분"))
    r["수입사"] = brand(rec.get("수입사"))
    r["내용"] = mask_pii(clip(rec.get("내용"), 80))
    r["계약일"] = d(rec.get("계약일"))
    r["예정일"] = d(rec.get("예정일"))
    model = s(rec.get("모델명"))
    if PUBLIC and " · " in model:
        model = model.split(" · ")[0]
    r["모델명"] = clip(model, 60 if PUBLIC else 80)
    r["진행메모"] = mask_pii(clip(rec.get("진행메모"), 160))
    r["고객명"] = mask_name(rec.get("고객명")) if PUBLIC else s(rec.get("고객명"))
    r["전화번호"] = phone(rec.get("전화번호"))
    if PUBLIC and r["전화번호"]:
        r["전화번호"] = mask_phone(r["전화번호"])
    r["결제총액"] = num(rec.get("결제총액"))
    r["입금액"] = num(rec.get("입금액"))
    r["잔금"] = num(rec.get("잔금"))
    r["비고"] = mask_pii(clip(rec.get("비고"), 80))
    return r


def build_repair(rec):
    r = OrderedDict()
    r["완료일시"] = d(rec.get("완료일시"))
    r["작업진행사항"] = s(rec.get("작업진행사항"))
    r["수입사"] = brand(rec.get("수입사"))
    model = s(rec.get("모델명"))
    if PUBLIC and " · " in model:
        model = model.split(" · ")[0]
    r["모델명"] = clip(model, 60 if PUBLIC else 80)
    r["접수내용"] = mask_pii(clip(rec.get("접수내용"), 160))
    r["접수일"] = d(rec.get("접수일"))
    r["완료예정일"] = d(rec.get("완료예정일"))
    r["정비부품"] = mask_pii(clip(rec.get("정비부품"), 120))
    r["견적"] = mask_pii(clip(rec.get("견적"), 200))
    r["고객명"] = mask_name(rec.get("고객명")) if PUBLIC else s(rec.get("고객명"))
    r["전화번호"] = phone(rec.get("전화번호"))
    if PUBLIC and r["전화번호"]:
        r["전화번호"] = mask_phone(r["전화번호"])
    r["결제예정총액"] = num(rec.get("결제예정총액"))
    r["선금"] = num(rec.get("선금"))
    r["잔액"] = num(rec.get("잔액"))
    r["비고"] = mask_pii(clip(rec.get("비고"), 80))
    return r


def build_inv(rec):
    r = OrderedDict()
    r["카테고리"] = s(rec.get("카테고리"))
    r["제조사"] = brand(rec.get("제조사"))
    r["연식"] = s(rec.get("연식"))
    model = s(rec.get("모델명"))
    if PUBLIC and " · " in model:
        model = model.split(" · ")[0]
    r["모델명"] = clip(model, 60 if PUBLIC else 80)
    r["색상"] = clip(rec.get("색상"), 40)
    r["사이즈"] = clip(rec.get("사이즈"), 30)
    loc = {}
    for k in ("1층", "복층", "2층조립", "4층박스"):
        loc[k] = num(rec.get(k)) or 0
    total = sum(loc.values())
    if total == 0:
        sheet_total = num(rec.get("총재고"))
        if sheet_total:
            loc["1층"] = sheet_total  # 위치 미상분은 1층으로 둔다
            total = sheet_total
    r["1층"], r["복층"], r["2층조립"], r["4층박스"] = loc["1층"], loc["복층"], loc["2층조립"], loc["4층박스"]
    r["총재고"] = total
    r["권장소비자가격"] = num(rec.get("권장소비자가격"))
    r["프레임"] = clip(rec.get("프레임"), 90)
    r["변속"] = clip(rec.get("변속"), 90)
    r["브레이크"] = clip(rec.get("브레이크"), 90)
    r["무게"] = s(rec.get("무게"))
    r["권장키"] = s(rec.get("권장키"))
    r["비고"] = mask_pii(clip(rec.get("비고"), 80))
    r["관련링크"] = s(rec.get("관련링크"))
    return r


def build_task(rec):
    r = OrderedDict()
    r["구분"] = s(rec.get("구분"))
    r["범주"] = s(rec.get("범주"))
    r["진행업무"] = clip(rec.get("진행업무"), 200)
    r["시작일"] = d(rec.get("시작일"))
    r["마감일"] = d(rec.get("마감일"))
    r["진행메모"] = mask_pii(clip(rec.get("진행메모"), 160))
    r["담당자"] = s(rec.get("담당자"))
    r["비고"] = mask_pii(clip(rec.get("비고"), 80))
    return r


sales = [build_sales(r) for r in raw_sales if any(s(v) for v in r.values())]
repair = [build_repair(r) for r in raw_repair if any(s(v) for v in r.values())]
inventory = [build_inv(r) for r in raw_inv if any(s(v) for v in r.values())]
tasks = [build_task(r) for r in raw_tasks if any(s(v) for v in r.values())]

sales.sort(key=lambda r: (r["계약일"] or r["예정일"] or "", r["완료일시"] or ""), reverse=True)
repair.sort(key=lambda r: (r["접수일"] or "", r["완료예정일"] or ""), reverse=True)
inventory.sort(key=lambda r: (r["카테고리"], r["제조사"], r["모델명"], r["색상"]))
tasks.sort(key=lambda r: (r["구분"], r["마감일"] or "9999"))

# ---------------------------------------------------------------- 자동완성 사전
PRICEY = re.compile(r"\d{4,}|^\d|원$|\s\d{2,6}$")


def toks(text):
    parts = re.split(r"[,/·、+\n]| 및 | 그리고 |&", s(text))
    out = []
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip(" -")
        if not (2 <= len(p) <= 22):
            continue
        if PRICEY.search(p):          # 가격이 섞인 토막은 자동완성에서 뺀다
            continue
        out.append(p)
    return out


def dedupe_pairs(counter):
    """'뒷 펑크' / '뒷펑크' 처럼 띄어쓰기만 다른 항목을 빈도 높은 표기 하나로 합친다."""
    best = OrderedDict()
    for k, n in counter.most_common():
        key = re.sub(r"\s+", "", k)
        if not key:
            continue
        if key in best:
            best[key] = (best[key][0], best[key][1] + n)
        else:
            best[key] = (k, n)
    ordered = sorted(best.values(), key=lambda x: -x[1])
    return [k for k, _ in ordered]


brand_c = Counter()
model_c = Counter()
item_c = Counter()
part_c = Counter()
note_c = Counter()
staff_c = Counter()
people = OrderedDict()

for r in repair:
    if r["수입사"]:
        brand_c[r["수입사"]] += 1
    if r["모델명"]:
        model_c[r["모델명"]] += 1
    item_c.update(toks(r["접수내용"]))
    part_c.update(toks(r["정비부품"]) or toks(r["견적"]))
    if r["비고"] and len(r["비고"]) <= 12:
        note_c[r["비고"]] += 1
    if r["고객명"]:
        people.setdefault(r["고객명"], r["전화번호"])
        if r["전화번호"] and not people[r["고객명"]]:
            people[r["고객명"]] = r["전화번호"]
for r in sales:
    if r["수입사"]:
        brand_c[r["수입사"]] += 2
    if r["모델명"]:
        model_c[r["모델명"]] += 2
    if r["고객명"]:
        people.setdefault(r["고객명"], r["전화번호"])
        if r["전화번호"] and not people[r["고객명"]]:
            people[r["고객명"]] = r["전화번호"]
    if r["비고"] and len(r["비고"]) <= 12:
        note_c[r["비고"]] += 1
for r in inventory:
    if r["제조사"]:
        brand_c[r["제조사"]] += 3
    if r["모델명"]:
        model_c[r["모델명"]] += 1
    if r["카테고리"]:
        item_c[r["카테고리"]] += 0
for r in tasks:
    for p in toks(r["담당자"].replace(" ", ",")):
        staff_c[p] += 1

STATIC_ITEMS = ["튜브교환", "변속세팅", "블리딩", "기본점검", "출고조립", "체인교환",
                "브레이크 패드 교체", "휠 정렬", "안장 교체", "핸들그립 교환",
                "뒷 펑크", "앞 펑크", "완전 분해 정비", "세차", "디레일러 행어 교정"]
STATIC_PARTS = ["내부튜브", "타이어", "체인", "브레이크 패드", "로터", "변속 케이블",
                "브레이크 오일", "그립", "안장", "페달", "베어링", "스포크"]
STATIC_PAY = ["현금", "카드", "계좌이체", "현금+카드", "카드+현금", "미수금", "무상", "포인트"]

for t in STATIC_ITEMS:
    item_c[t] += 6
for t in STATIC_PARTS:
    part_c[t] += 6

# 브랜드는 한글/영문 표기가 섞여 있으므로 그대로 빈도순.
suggest = {
    "brands": [k for k, _ in brand_c.most_common(80) if k and k not in ("?", "미상", "기타", "-")][:60],
    "models": [k for k in dedupe_pairs(model_c) if k not in ("?", "미상", "없음", "-")][:600],
    "items": dedupe_pairs(item_c)[:140],
    "parts": dedupe_pairs(part_c)[:120],
    "notes": [k for k, _ in note_c.most_common(24) if k],
    "staff": [k for k, _ in staff_c.most_common(8) if k] or ["고상일"],
    "pay": STATIC_PAY + [k for k, _ in note_c.most_common(10) if k not in STATIC_PAY],
    "customers": [{"n": n, "p": p} for n, p in list(people.items())[:600] if n],
    "categories": sorted({r["카테고리"] for r in inventory if r["카테고리"]}),
    "statuses": ["접수중", "작업중", "부품대기", "출고대기", "출고완료"],
    "saleStatuses": ["상담중", "계약완료", "입고대기", "출고대기", "출고완료"],
    "taskGroups": sorted({r["구분"] for r in tasks if r["구분"]}) or ["1. 진행대기", "2. 진행중", "3. 진행완료"],
    "taskScopes": sorted({r["범주"] for r in tasks if r["범주"]}) or ["오프라인", "온라인"],
}

if PUBLIC:
    # 공개 빌드: 고객 이름·번호는 자동완성에도 싣지 않는다.
    suggest["customers"] = []

meta = {
    "source": "유명바이크_업무관리_DB.xlsx",
    "sheets": ["판매현황", "정비현황", "재고관리", "주기업무"],
    "generated": datetime.date.today().isoformat(),
    "counts": {"sales": len(sales), "repair": len(repair), "inventory": len(inventory),
               "tasks": len(tasks),
               "stock": sum(r["총재고"] for r in inventory)},
}

payload = {
    "meta": meta,
    "cols": {"sales": SALES_COLS, "repair": REPAIR_COLS, "inventory": INV_COLS, "tasks": TASK_COLS},
    "sales": [[r[c] for c in SALES_COLS] for r in sales],
    "repair": [[r[c] for c in REPAIR_COLS] for r in repair],
    "inventory": [[r[c] for c in INV_COLS] for r in inventory],
    "tasks": [[r[c] for c in TASK_COLS] for r in tasks],
    "suggest": suggest,
}

body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
with open(OUT, "w", encoding="utf-8") as f:
    f.write("/* 유명바이크 업무관리 시험판 내장 데이터 — %s 기준 · %s */\n" % (meta["generated"], meta["source"]))
    f.write("window.YMBIKE_DATA=%s;\n" % body)

print(json.dumps(meta, ensure_ascii=False, indent=1))
print("suggest sizes:", {k: len(v) for k, v in suggest.items()})
