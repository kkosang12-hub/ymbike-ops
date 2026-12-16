/* ============================================================
   YMBike OPS — config.js
   매장 정보와 연동 설정. 값을 바꾸면 앱 전체에 바로 반영됩니다.
   ============================================================ */

window.YMBIKE_OPS_CONFIG = {
  version: "1.0.0",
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
     2) 확장 프로그램 → Apps Script 에 ymbike_ops_sync.gs 붙여넣기
     3) 배포 → 새 배포 → 웹 앱 (실행: 나 / 액세스: 링크가 있는 모든 사용자)
     4) 나온 웹 앱 URL(https://script.google.com/macros/s/.../exec)을
        아래 sheetApiUrl 에 넣고 저장하면 앱이 시트와 2-way로 붙습니다.
     비워 두면 내장 데이터(data.js)로만 동작합니다. */
  sheetApiUrl: "https://script.google.com/macros/s/AKfycbxiUzc2EynprOq2hufxDZFctVQ0q6tdCobMTC89XLTqRBmV3eTvlSMEhNlLgzhFyi11KA/exec",

  /* 잠금 — 시험판은 기본 해제. 설정에서 PIN을 정하면 그때부터 잠깁니다. */
  lock: {
    enabled: false,
    demoPin: "0000"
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
