/* =========================================================================
   YMBike 판매상담 V2 · 설정 (config.js)
   - 초고속 상담형 정적 앱. 이 파일만 고치면 연결/문구/기준이 바뀝니다.
   - 매장 재고: 업무일지 시트 '재고관리표 ver2' 를 판매상담 v1의 읽기 전용(토큰 없는)
     Apps Script /exec 에서 읽습니다. data.js = 실제 매장 재고 스냅샷(즉시 표시),
     열 때마다 백그라운드에서 /exec 라이브를 다시 읽어 최신 수량으로 자동 교체합니다.
   ========================================================================= */

/* ★ 자전거 수입사 (완성차) 즐겨찾기 8곳 — YMBike OPS v122 '★ 자전거 수입사' 기준
   status: "order" (매장 재고 0 · 수입사 주문) 모델은 이 8곳 수입사만 주문 가능으로 취급합니다.
   (목록에 없는 수입사의 주문 모델은 추천에서 제외) */
const BIKE_IMPORTERS = [
  { id: "glnco",      name: "지엘엔코",       brands: ["예거", "GL&Co"] },
  { id: "daejin",     name: "대진인터내셔널", brands: ["비앙키", "캄파놀로"] },
  { id: "samchuly",   name: "삼천리",         brands: ["팬텀", "아팔란치아", "레스포"] },
  { id: "smartbike",  name: "스마트자전거",   brands: ["스마트", "대전대원"] },
  { id: "vllu",       name: "블루레포츠",     brands: ["VLLU", "PROBE"] },
  { id: "alton",      name: "알톤스포츠",     brands: ["알톤", "코렉스", "인피자"] },
  { id: "elfama",     name: "엘파마",         brands: ["판타시아", "MBS"] },
  { id: "twitter",    name: "트위터 (X)",     brands: ["트위터", "루트코리아 B2B"] }
];

window.YMBIKE_V2_CONFIG = {
  /* ── 매장 재고 라이브 동기화 (읽기 전용 · 토큰 없음) ─────────────────
     · action=summary → 갱신 시각·층별 합계·카테고리·인치 목록
     · action=search&inch=…&limit=150 → 인치별 재고 행(위치별 수량 포함)
     · action=search&q=…&limit=30 → 인치가 없어 인치 조회에서 빠진 행 보완
     받은 행의 대수·층별 합계·모델 수가 summary 와 정확히 같을 때만 교체합니다. */
  sheetApiUrl: "https://script.google.com/macros/s/AKfycbzaNAA1a_LJQ2zs5M56MmvE3Lk0VaxtQEBvepOXpcIOsb1HyPKs8yuA25xkGVJw8HRQOQ/exec",
  sheetAction: "summary",
  requestTimeoutMs: 9000,
  stockTimeoutMs: 15000,        /* 인치별·분류별 조회 한 번의 타임아웃 */
  stockSyncConcurrency: 3,      /* 동시에 보내는 /exec 요청 수 */

  /* ── 기본값 ──────────────────────────────────────────────────────── */
  defaultHeight: 170,
  defaultBudget: "all",
  defaultGenre: "all",
  defaultStock: "all",          /* "all"(전체·주문가능 포함) | "stock"(매장 보유만) | "order"(수입사 주문) */
  defaultMode: "owner",         /* "owner"(사장님) | "customer"(손님) */
  topCount: 5,                  /* 예전 상위 카드 수 (레거시) */
  columnTopCount: 5,            /* 각 컬럼(매장 보유 / 수입사 주문)에서 먼저 보여 주는 카드 수 */
  compareLimit: 3,              /* 비교 최대 대수 */

  /* ── 손님 키 슬라이더 범위 · 프리셋 ─────────────────────────────── */
  heightMin: 100,
  heightMax: 200,
  heightPresets: [150, 160, 165, 170, 175, 180, 185],

  /* ── 예산 구간 (판매가 기준, 원) ─────────────────────────────────── */
  budgets: [
    { id: "all",      label: "전체" },
    { id: "under50",  label: "~50만",     max: 500000 },
    { id: "50to100",  label: "50~100만",  min: 500000, max: 1000000 },
    { id: "100to200", label: "100~200만", min: 1000000, max: 2000000 },
    { id: "over200",  label: "200만+",    min: 2000000 }
  ],

  /* ── 장르 ─────────────────────────────────────────────────────────
     ※ '프레임'은 프레임/프레임셋 전용 칩 — 기본('전체') 완성차 목록에서는 빠지고 이 칩을 골랐을 때만 보입니다. */
  genres: ["전체", "로드", "MTB", "하이브리드", "그래블", "미니벨로", "전기", "아동", "프레임"],

  /* ── 재고 범위 3단 ───────────────────────────────────────────────── */
  stockScopes: [
    { id: "all",   label: "전체(주문가능 포함)" },
    { id: "stock", label: "매장 보유만" },
    { id: "order", label: "수입사 주문" }
  ],

  /* ── 점수 기준 (app.js scoreBike) ────────────────────────────────── */
  scoring: {
    official: { inBase: 80, inBonus: 20, outBase: 70, outPerCm: 12 },
    estimated: { inBase: 60, inBonus: 15, outBase: 55, outPerCm: 10 },
    unknownScore: 35,
    wideRangeCm: 20,            /* 권장 범위 폭이 이보다 넓으면 소폭 감점 */
    widePenalty: { official: 8, estimated: 6 }
  }
};

window.BIKE_IMPORTERS = BIKE_IMPORTERS;
