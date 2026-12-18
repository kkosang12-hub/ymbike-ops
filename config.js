/* ============================================================
   YMBike OPS — config.js
   매장 정보와 연동 설정. 값을 바꾸면 앱 전체에 바로 반영됩니다.
   ============================================================ */

window.YMBIKE_OPS_CONFIG = {
  version: "45",
  stage: "시험판",

  store: {
    name: "유명바이크",
    short: "YMBike OPS",
    subtitle: "직원 업무관리",
    phone: "010-4114-7046",
    address: "전남광주통합특별시 광산구 수등로94번길 8-13 1층 유명바이크"
  },

  /* 구글 시트 연동 (선택)
     --------------------------------------------------------
     1) 업무관리 DB 시트(유명바이크_업무관리_DB)를 구글 시트로 업로드
     2) 확장 프로그램 → Apps Script 에 ymbike_ops_sync.gs 붙여넣고 TOKEN 값을 정하기
     3) 배포 → 새 배포 → 웹 앱 (실행: 나 / 액세스: 링크가 있는 모든 사용자)
     4) 나온 웹 앱 URL 뒤에 ?token=<TOKEN> 을 붙여
        앱 설정 → 구글 시트 연동 에 한 번 붙여넣으면 그 기기에만 저장됩니다.
     여기에 주소를 적지 마세요. 이 파일은 공개 저장소에 올라가므로
     적어 두면 고객 이름·전화번호가 그대로 열립니다. 비워 두면 앱은
     내장 데이터(data.js)로만 동작합니다. */
  sheetApiUrl: "",

  /* 잠금 토큰은 코드에 두지 않습니다. 설정 화면에서 주소와 함께 한 번만 붙여넣습니다. */
  sheetToken: "",

  /* 잠금 — 시험판은 기본 해제. 설정에서 PIN을 정하면 그때부터 잠깁니다. */
  lock: {
    enabled: false,
    demoPin: "0000"
  },

  /* 수입사·거래처 주문 사이트 (v45)
     --------------------------------------------------------
     공개 저장소에 올라가는 목록이므로 업체명 · 취급품목 메모 · 공식 웹사이트 주소만 둡니다.
     아이디 · 비밀번호 · 계좌번호 · 개인 연락처는 절대 적지 마세요.
     사용자가 기기(⚙ 기기 저장)에서 추가한 거래처는 이 파일이 아니라 localStorage 에만 저장됩니다. */
  suppliers: [
    { id: "nnx", name: "나눅스네트웍스", cat: "수입사", memo: "시마노 · PRO · 툴레", url: "https://www.nnxsports.com/" },
    { id: "glnco", name: "지엘엔코", cat: "수입사", memo: "GL&Co · 예거 · 스램", url: "https://www.glnco.co.kr/" },
    { id: "elfama", name: "엘파마", cat: "제조사", memo: "MBS코퍼레이션", url: "https://mbscorp.co.kr/" },
    { id: "alton", name: "알톤스포츠", cat: "제조사", memo: "알톤 · 코렉스 · 인피자", url: "https://www.altonsports.co.kr/" },
    { id: "highland", name: "하이랜드스포츠", cat: "수입사", memo: "토픽 · 아소스 · 맥시스", url: "https://www.hlsc.co.kr/" },
    { id: "vllu", name: "블루레포츠", cat: "제조사", memo: "VLLU · PROBE", url: "https://www.vllu.co.kr/" },
    { id: "sports55", name: "스포츠온55", cat: "수입사", memo: "BMC · AMFLOW · 파크툴", url: "https://www.sports55.co.kr/" },
    { id: "revostar", name: "레보스타", cat: "부품·용품", memo: "아즈텍 · 레보 · 아이시스 · 타이어", url: "https://www.revostar.co.kr/" },
    { id: "dhsports", name: "대한상사", cat: "부품·용품", memo: "디에이치스포츠 · 헬멧·페달·라이트 도매", url: "https://dhsports.kr/" },
    { id: "csbike", name: "칠성바이크", cat: "부품·용품", memo: "타이어 · 튜브 · 전기자전거 부품 도매", url: "https://csbike.co.kr/" },
    { id: "hmsports", name: "한맥스포츠", cat: "부품·용품", memo: "자전거 · 용품 · 부품 도매", url: "https://www.hmsports.co.kr/" },
    { id: "imt", name: "IMT", cat: "부품·용품", memo: "IMT몰 · 스팽크 · iXS · SDG", url: "https://www.imtmall.co.kr/" },
    { id: "sooho", name: "수호스포츠", cat: "부품·용품", memo: "엘리게이터 · KCNC · YBN · KMC", url: "http://www.soohosports.com/" },
    { id: "bikesell", name: "바이크셀", cat: "기타", memo: "자전거 중고시장 · 장터", url: "https://www.bikesell.co.kr/" },
    { id: "twitter", name: "트위터 (X)", cat: "기타", memo: "자전거 브랜드 트위터 · B2B는 루트코리아 확인", url: "https://x.com/" }
  ],

  /* 정비 부품 기본 단가 (원) — 정비 부품을 고르면 이 단가가 정비 금액에 더해집니다.
     설정 · 부품 단가 설정에서 이 기기에서 얼마든 고칠 수 있고, 고친 값은 localStorage 에 저장됩니다. */
  partPrices: {
    "튜브": 15000,
    "타이어": 20000,
    "체인": 35000,
    "브레이크 패드": 20000,
    "변속 케이블": 8000,
    "브레이크 케이블": 8000,
    "바테이프": 20000,
    "디스크 로터": 30000
  },

  /* 새 기록의 기본값 */
  defaults: {
    staff: "고상일",
    repairStatus: "접수중",
    saleStatus: "계약완료",
    taskGroup: "1. 진행대기",
    taskScope: "",
    location: "1층",
    pay: "현금"
  }
};
