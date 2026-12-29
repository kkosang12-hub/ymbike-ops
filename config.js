/* ============================================================
   YMBike OPS — config.js
   매장 정보와 연동 설정. 값을 바꾸면 앱 전체에 바로 반영됩니다.
   ============================================================ */

window.YMBIKE_OPS_CONFIG = {
  version: "122",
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

  /* 수입사·거래처 주문 사이트 (v48 → v122 — 89곳 · ★ 즐겨찾기 13곳 = 자전거 수입사 8 · 부품 · 용품 수입사 5)
     --------------------------------------------------------
     공개 저장소에 올라가는 목록이므로 업체명 · 취급품목 메모 · 공식 웹사이트 주소만 둡니다.
     아이디 · 비밀번호 · 계좌번호 · 개인 연락처는 절대 적지 마세요.
     v122: 즐겨찾기를 두 묶음으로 나눴습니다 — fav: "bike"(★ 자전거 수입사 8곳) · fav: "parts"(★ 부품 · 용품 수입사 5곳).
     즐겨찾기 묶음 이동(⇄)과 거래처 수정은 앱에서 셀프로 바꿀 수 있고, 바꾼 값은 그 기기의 localStorage 에만 저장됩니다.
     사용자가 기기(⚙ 기기 저장)에서 추가한 거래처는 이 파일이 아니라 localStorage 에만 저장됩니다.
     분류: 수입·유통 / 제조·완성차 / 전기·모빌리티 / 부품·도매 / 의류·용품·캐리어 / 기타 */
  suppliers: [
    /* ---------- 수입·유통 (29) ---------- */
    { id: "kevin", name: "경일스포츠 (케빈)", cat: "수입·유통", memo: "CATEYE · MARIN · MINOURA · ZEFAL", url: "https://kevin.co.kr/" },
    { id: "koreacycle", name: "코리아사이클", cat: "수입·유통", memo: "LOOK · CORIMA · MICHE · 이노바 타이어", url: "http://www.koreacycle.com/" },
    { id: "comet", name: "코메트바이시클", cat: "수입·유통", memo: "COMET · 3T BMW · TRIGON · FAR SPORTS · 이모션 딜러", url: "https://cometbicycle.kr/" },
    { id: "glnco", name: "지엘엔코", cat: "수입·유통", memo: "GL&Co · 예거 · 스램", url: "https://www.glnco.co.kr/", fav: "bike" },
    { id: "gsoutdoor", name: "지에스아웃도어", cat: "수입·유통", memo: "GS아웃도어 · LEATT · X-FUSION · FUNN · GRANITE", url: "https://leatt.kr/" },
    { id: "jwings", name: "제이윙스", cat: "수입·유통", memo: "트랜지션 · 앱솔루트 블랙 체인링", url: "https://jwings.co.kr/" },
    { id: "proworks", name: "프로웍스", cat: "수입·유통", memo: "SWIFT 자전거 수입", url: "https://www.proworksbike.com/" },
    { id: "tradelab", name: "트레이드랩", cat: "수입·유통", memo: "SILCA · 3T · FAVERO · KNOG", url: "https://www.tradelab.co.kr/" },
    { id: "exo", name: "이엑스오", cat: "수입·유통", memo: "캐논데일 · 마빅 · 라피에르", url: "https://www.exo.kr/" },
    { id: "emtbkorea", name: "이엠티비코리아", cat: "수입·유통", memo: "e-MTB 수입 · 보쉬·시마노 모터 부품", url: "http://emtbkorea.co.kr/" },
    { id: "citybike", name: "아이엘인터내셔널", cat: "수입·유통", memo: "ORTLIEB · TUBUS · SKS · SQlab", url: "https://www.citybike.co.kr/" },
    { id: "wixx", name: "윅스인터내셔널", cat: "수입·유통", memo: "ARGON 18 · SCOPE · 세라믹스피드", url: "https://wixx-intl.com/" },
    { id: "odbike", name: "오디바이크", cat: "수입·유통", memo: "메리다 · 턴 · 벨듀로 · MET · 셀레이탈리아", url: "https://www.odbike.co.kr/" },
    { id: "athatb", name: "올댓바이크", cat: "수입·유통", memo: "알퐁소 · CASTELLI · SRAM · MAVIC", url: "https://www.athatb.com/" },
    { id: "addix", name: "아딕스 디스트리뷰션", cat: "수입·유통", memo: "프리미엄 액세서리 · 진바이크", url: "http://www.addix.co.kr/" },
    { id: "xmotion", name: "엑스모션스포츠", cat: "수입·유통", memo: "록키마운틴 코리아", url: "https://bikes.co.kr/" },
    { id: "cephas", name: "세파스", cat: "수입·유통", memo: "써벨로 · 포커스 · 오베아 · 피직 (B2B 발주는 로그인)", url: "https://cephas.kr/" },
    { id: "savakorea", name: "사바코리아", cat: "수입·유통", memo: "SAVA · 다혼 · 민트 · 세이프웨이", url: "https://savakorea.com/" },
    { id: "sanbada", name: "산바다스포츠", cat: "수입·유통", memo: "CANNONDALE · BIRDY · SANTA CRUZ", url: "https://sanbadasports.co.kr/" },
    { id: "bicemoto", name: "바이스모토 (바이크모토)", cat: "수입·유통", memo: "MTB 부품 · Industry Nine · e*thirteen", url: "https://www.bicemoto.com/" },
    { id: "buyroad", name: "바이로드", cat: "수입·유통", memo: "XOSS · 싱크라이더 · MUFU · 속도계", url: "https://www.buyroad.co.kr/" },
    { id: "biclo", name: "바이클로", cat: "수입·유통", memo: "LS네트웍스 · KIHU · QICYCLE", url: "https://www.biclo.co.kr/" },
    { id: "nnx", name: "나눅스네트웍스", cat: "수입·유통", memo: "시마노 · PRO · 툴레", url: "https://www.nnxsports.com/", fav: "parts" },
    { id: "neofly", name: "네오플라이", cat: "수입·유통", memo: "피나렐로(PINARELLO) 수입", url: "https://neofly.co.kr/" },
    { id: "djsports", name: "동진임포츠", cat: "수입·유통", memo: "CUBE · LOOK · 라이트웨이트 · 컨티넨탈", url: "https://www.djsports.co.kr/" },
    { id: "daejin", name: "대진인터내셔널", cat: "수입·유통", memo: "비앙키 · 캄파놀로", url: "https://www.daejinkr.com/", fav: "bike" },
    { id: "lab306", name: "LAB306", cat: "수입·유통", memo: "LAB306 DISTRICT · 써벨로 · 팩터 · 캐논데일", url: "https://lab306.co.kr/" },
    { id: "highland", name: "하이랜드스포츠", cat: "수입·유통", memo: "토픽 · 아소스 · 맥시스", url: "https://www.hlsc.co.kr/", fav: "parts" },
    { id: "sports55", name: "스포츠온55", cat: "수입·유통", memo: "BMC · AMFLOW · 파크툴", url: "https://www.sports55.co.kr/" },

    /* ---------- 제조·완성차 (13) ---------- */
    { id: "trek", name: "트렉", cat: "제조·완성차", memo: "트렉바이시클코리아 · BONTRAGER", url: "https://www.trekbikes.com/kr/ko_KR/" },
    { id: "samchuly", name: "삼천리", cat: "제조·완성차", memo: "팬텀 · 아팔란치아 · 레스포", url: "https://www.samchuly.co.kr/", fav: "bike" },
    { id: "smartbike", name: "스마트자전거", cat: "제조·완성차", memo: "스마트 · 대전대원", url: "https://www.smartbike.co.kr/", fav: "bike" },
    { id: "specialized", name: "스페셜라이즈드", cat: "제조·완성차", memo: "스페셜라이즈드 코리아", url: "https://www.specialized.com/kr/ko" },
    { id: "diamante", name: "디아만테사이클", cat: "제조·완성차", memo: "DIAMANTE CYCLE 자전거", url: "https://www.diamantecycle.com/" },
    { id: "routekorea", name: "루트코리아", cat: "제조·완성차", memo: "그루(GROO) · 폴딩 · 전기자전거", url: "http://www.routekorea.com/" },
    { id: "vllu", name: "블루레포츠", cat: "제조·완성차", memo: "VLLU · PROBE", url: "https://www.vllu.co.kr/", fav: "bike" },
    { id: "alton", name: "알톤스포츠", cat: "제조·완성차", memo: "알톤 · 코렉스 · 인피자", url: "https://www.altonsports.co.kr/", fav: "bike" },
    { id: "unknown", name: "언노운바이크", cat: "제조·완성차", memo: "언노운 픽시 · 프레임 · 휠셋", url: "https://www.unknownbikestore.com/" },
    { id: "elfama", name: "엘파마", cat: "제조·완성차", memo: "MBS코퍼레이션 · 판타시아 · 비토리아", url: "https://mbscorp.co.kr/", fav: "bike" },
    { id: "wiawis", name: "위아위스", cat: "제조·완성차", memo: "WIAWIS 카본 자전거", url: "https://www.wiawis.com/bikes/kr/main.do" },
    { id: "bykore", name: "바이코레", cat: "제조·완성차", memo: "고르고타고 · 자체 브랜드", url: "https://www.gorgotago.com/" },
    { id: "cellobike", name: "첼로스포츠", cat: "제조·완성차", memo: "첼로자전거 · 삼천리", url: "https://cellobike.co.kr/" },

    /* ---------- 전기·모빌리티 (8) ---------- */
    { id: "qualisports", name: "퀄리스포츠", cat: "전기·모빌리티", memo: "엑스트론 전기자전거", url: "https://qualisports.kr/" },
    { id: "modoosports", name: "모두스포츠", cat: "전기·모빌리티", memo: "부릉이 전기자전거", url: "https://modoosports.co.kr/" },
    { id: "motovelo", name: "모토벨로", cat: "전기·모빌리티", memo: "전기자전거 · 전동스쿠터", url: "https://www.motovelo.co.kr/" },
    { id: "bosch", name: "보쉬 eBike", cat: "전기·모빌리티", memo: "Bosch eBike Systems", url: "https://www.bosch-ebike.com/kr/" },
    { id: "segway", name: "세그웨이", cat: "전기·모빌리티", memo: "세그웨이 나인봇 코리아 (매드웍스)", url: "https://www.segway-ninebot-korea.com/" },
    { id: "autech", name: "에이유테크", cat: "전기·모빌리티", memo: "AU테크 · 스카닉 · XTRACK", url: "https://aushop.kr/" },
    { id: "ezvation", name: "이지베이션", cat: "전기·모빌리티", memo: "전동킥보드 · 스쿠터 · 전기자전거", url: "http://www.ezv.co.kr" },
    { id: "lycle", name: "라이클", cat: "전기·모빌리티", memo: "전기자전거 렌탈 · 판매 비교", url: "https://www.lycle.kr/" },

    /* ---------- 부품·도매 (23) ---------- */
    { id: "kohosis", name: "코호시스", cat: "부품·도매", memo: "타누스 · TIGHTEND · 바테이프", url: "https://kohosis.co.kr/" },
    { id: "tannus", name: "타누스 타이어", cat: "부품·도매", memo: "에어리스 · 노펑크 타이어 · 인서트", url: "https://tannus.co.kr/" },
    { id: "revostar", name: "레보스타", cat: "부품·도매", memo: "아즈텍 · 레보 · 아이시스 · 타이어", url: "https://www.revostar.co.kr/", fav: "parts" },
    { id: "dhsports", name: "대한상사", cat: "부품·도매", memo: "디에이치스포츠 · 헬멧·페달·라이트 도매", url: "https://dhsports.kr/" },
    { id: "csbike", name: "칠성바이크", cat: "부품·도매", memo: "타이어 · 튜브 · 전기자전거 부품 도소매", url: "https://csbike.co.kr/", fav: "parts" },
    { id: "hmsports", name: "한맥스포츠", cat: "부품·도매", memo: "자전거 · 용품 · 부품 도매", url: "https://www.hmsports.co.kr/" },
    { id: "imt", name: "IMT몰", cat: "부품·도매", memo: "스팽크 · iXS · SDG", url: "https://www.imtmall.co.kr/" },
    { id: "sooho", name: "수호스포츠", cat: "부품·도매", memo: "엘리게이터 · KCNC · YBN · KMC", url: "http://www.soohosports.com/" },
    { id: "roadfree", name: "로드프리 (박스포츠)", cat: "부품·도매", memo: "타이어 · 튜브 · 안장 도매", url: "https://www.roadfree.shop/", fav: "parts" },
    { id: "welltuned", name: "웰튠", cat: "부품·도매", memo: "SCHWALBE 타이어 · 튜브 수입", url: "https://www.welltuned.co.kr/" },
    { id: "farsports", name: "파스포츠", cat: "부품·도매", memo: "FARSPORTS 카본 휠 (코메트)", url: "https://www.farsports.co.kr/" },
    { id: "aviiav", name: "아비아브", cat: "부품·도매", memo: "카본 휠 · 프레임 제조", url: "https://www.aviiav.com/" },
    { id: "outbraker", name: "HS (bikeABS)", cat: "부품·도매", memo: "OUTBRAKER 자전거 ABS", url: "https://outbraker.com/" },
    { id: "sinjie", name: "신지전자", cat: "부품·도매", memo: "자전거 라이트 · 전자혼 · 용품", url: "https://www.sinjie.co.kr/" },
    { id: "bikespoke", name: "바이크스포크", cat: "부품·도매", memo: "스포크 · 니플 · 휠빌딩", url: "https://www.bike-spoke.com/" },
    { id: "bumbike", name: "범바이크", cat: "부품·도매", memo: "미루통상 · 크랭크 · 부품", url: "https://bumbike.com/" },
    { id: "bstarbike", name: "비스타바이크", cat: "부품·도매", memo: "BMX 전문 · BSTARBIKE", url: "https://www.bstarbike.com/" },
    { id: "samchang", name: "삼창기공사", cat: "부품·도매", memo: "삼창로라 사이클 트레이닝 로라", url: "http://samchangroller.com/" },
    { id: "isu", name: "이수기계공구", cat: "부품·도매", memo: "공구 · 산업안전용품 도매", url: "https://isu0982.cafe24.com/" },
    { id: "eobike", name: "이오바이크 (창림상사)", cat: "부품·도매", memo: "생활차 부품 · 용품 도소매", url: "https://www.eobike.co.kr/" },
    { id: "jagang", name: "자강통상", cat: "부품·도매", memo: "크랭크 · 부품 · 용품 도매", url: "http://www.jagang.co.kr/" },
    { id: "hogibike", name: "호기자전거", cat: "부품·도매", memo: "진주 · 자전거 · 용품 도소매", url: "https://hogibike.com/" },
    { id: "senakorea", name: "세나코리아", cat: "부품·도매", memo: "세나 인터콤 · 자전거 통신", url: "https://www.senakorea.kr/" },

    /* ---------- 의류·용품·캐리어 (11) ---------- */
    { id: "nsr", name: "NSR", cat: "의류·용품·캐리어", memo: "자전거 의류 · 라이딩 용품", url: "https://nsrriding.co.kr/" },
    { id: "foxriders", name: "폭스라이더스", cat: "의류·용품·캐리어", memo: "폭스코리아 · 자전거 용품", url: "https://www.foxriders.co.kr/" },
    { id: "santini", name: "산티니", cat: "의류·용품·캐리어", memo: "사이클링 의류 (엔조이바이크)", url: "https://www.santini.kr/" },
    { id: "bikefamily", name: "바이크패밀리 (위라이드)", cat: "의류·용품·캐리어", memo: "위라이드 유아안장 · 자전거 트레일러", url: "https://www.bikefamily.co.kr/" },
    { id: "ardenbike", name: "아덴바이크", cat: "의류·용품·캐리어", memo: "사이클링 의류 · 치즈사이클링", url: "https://ardenbike.com/" },
    { id: "pissei", name: "피세이코리아", cat: "의류·용품·캐리어", memo: "PISSEI 사이클링 의류", url: "https://broucompany.com/" },
    { id: "rackstore", name: "랙스토어", cat: "의류·용품·캐리어", memo: "툴레 공식 대리점 · 자전거 캐리어", url: "https://rackstore.co.kr/" },
    { id: "thule", name: "툴레 (강서 총판)", cat: "의류·용품·캐리어", memo: "툴레 코리아 공식 수입원 나눅스", url: "https://www.tlkor.com/" },
    { id: "youil", name: "유일캐리어", cat: "의류·용품·캐리어", memo: "유일기업 · 루프바 · 자전거 캐리어", url: "https://youilmall.co.kr/" },
    { id: "janchanara", name: "잔차나라", cat: "의류·용품·캐리어", memo: "라이딩 · 러닝 · 수영 용품", url: "https://janchanara.com/" },
    { id: "travelo", name: "아토 (트레벨로)", cat: "의류·용품·캐리어", memo: "자전거 용품 · 라이트 · 공구", url: "https://www.travelo.co.kr/" },

    /* ---------- 기타 (5) ---------- */
    { id: "lucky", name: "럭키자전거", cat: "기타", memo: "대전 · 자전거 · 용품", url: "https://luckysports.kr/" },
    { id: "philshop", name: "필샵", cat: "기타", memo: "분당 자전거샵 · PHILSHOP", url: "http://www.philshop.co.kr/" },
    { id: "navimro", name: "나비엠알오", cat: "기타", memo: "MRO · 공구 · 자전거 용품", url: "https://www.navimro.com/" },
    { id: "bikesell", name: "바이크셀", cat: "기타", memo: "자전거 중고시장 · 장터", url: "https://www.bikesell.co.kr/" },
    { id: "twitter", name: "트위터 (X)", cat: "기타", memo: "자전거 브랜드 트위터 · B2B는 루트코리아 확인", url: "https://x.com/", fav: "bike" }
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

  /* v92: 판매 등록 '용품 판매' 기본 칩 목록과 단가 — 시트 사진에 실제로 쓴 품목 기준.
     단가가 있으면 칩을 눌렀을 때 '헬멧 50,000'처럼 바로 추가되고,
     0(물병·스탠드)이면 입력칸에 이름만 들어가 금액 입력을 기다립니다. 이 기기에서 ⚙️ 단가 수정으로 바꿉니다. */
  goodsPrices: {
    "페달": 42000,
    "라이트": 60000,
    "후미등": 20000,
    "폰거치대": 25000,
    "헬멧": 50000,
    "열쇠": 10000,
    "장갑": 35000,
    "케이지": 15000,
    "물병": 0,
    "스탠드": 0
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
